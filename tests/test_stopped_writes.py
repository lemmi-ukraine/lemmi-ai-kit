"""A write of the kit that stops part way leaves the file as it was, whichever command writes.

Each case is a team in the specs layout, whose `CLAUDE.md` no repository holds, and runs the real
command in a process whose files may not grow past a limit: the write of a larger file then stops
part way, as on a full disk. The limit is a POSIX one, so the cases do not run on Windows.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from lemmi_ai_kit.cli import main

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the limit on a file's size is a POSIX one"
)

HAND_WRITTEN = "- a rule written by hand, which no commit holds\n" * 90
# Larger than each file the kit writes for this team, and smaller than HAND_WRITTEN with it.
LIMIT = 3000
ROW = "| api | - | Python | api/AGENTS.md | `uv run pytest` | - | - | - |"

LIMITED = """\
import resource
import signal
import sys

from lemmi_ai_kit.cli import main

# Process state: no file of this process may grow past the size given, and growing past it is an
# error of the write, not a signal that ends the process.
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
resource.setrlimit(resource.RLIMIT_FSIZE, (int(sys.argv[1]), hard))
sys.exit(main(sys.argv[2:]))
"""


def _team(root: Path) -> tuple[Path, Path]:
    """A workspace folder with one service, `api`, and the team project `specs` beside it."""
    ws, specs = root / "ws", root / "ws" / "specs"
    for folder in (ws / "api", specs):
        folder.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(folder)], check=True, timeout=60)
    (ws / "api" / "AGENTS.md").write_text("# api\n", encoding="utf-8")
    (specs / "AGENTS.md").write_text("# Team rules\n", encoding="utf-8")
    index = ["service-index", "--workspace", str(ws), "--tracked-location", str(specs)]
    assert main([*index, "--write"]) == 0
    return ws, specs


@pytest.mark.parametrize(
    ("command", "cut", "written"),
    [
        ("service-index", "CLAUDE.md", []),
        (
            "service-index",
            "specs/AGENTS.md",
            ["CLAUDE.md", "specs/.ai/team-map.md"],
        ),
        ("parent-claude", "CLAUDE.md", []),
        ("spec-check", "specs/accepted-findings.json", []),
    ],
)
def test_a_write_that_stops_part_way_leaves_the_file_as_it_was(
    tmp_path: Path, command: str, cut: str, written: list[str]
) -> None:
    """`cut` is the file whose new text is over the limit. The run exits 2 and names it, `cut`
    holds every byte it held, the files written before it are the ones the run names as written,
    and no temporary file is left. The same run without the limit then writes `cut`."""
    ws, specs = _team(tmp_path)
    argv = {
        "service-index": ["service-index", "--workspace", str(ws), "--write"],
        "parent-claude": [
            *("team-project", "parent-claude", "--project", str(specs)),
            "--write",
        ],
        "spec-check": ["spec-check", "--workspace", str(ws), "--write-baseline"],
    }[command]
    target = ws / cut
    limit = LIMIT
    if command == "spec-check":
        # A row whose service is gone is a finding, so the file has an entry to hold.
        team_map = specs / ".ai" / "team-map.md"
        text = team_map.read_text(encoding="utf-8")
        assert "| api |" in text
        team_map.write_text(text.replace("| api |", "| gone |"), encoding="utf-8")
        assert main(argv) == 0
        limit = target.stat().st_size // 2
        before = target.read_bytes()
    else:
        # The team's own text, with no block of the kit in it: the write adds the block.
        target.write_text(f"# By hand\n\n{HAND_WRITTEN}", encoding="utf-8")
        before = target.read_bytes()

    done = subprocess.run(
        [sys.executable, "-B", "-c", LIMITED, str(limit), *argv],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert (done.returncode, done.stderr) == (2, ""), done.stdout
    lines = done.stdout.splitlines()
    assert any(line.startswith(f"{cut}: could not measure") for line in lines), lines
    assert target.read_bytes() == before
    named = [line.split(":")[0] for line in lines if "bytes after writing" in line]
    assert named == written, lines
    assert [path.name for path in ws.rglob("*.lemmi-tmp")] == []
    if command != "spec-check":
        assert main(argv) == 0
        assert target.read_bytes() != before
