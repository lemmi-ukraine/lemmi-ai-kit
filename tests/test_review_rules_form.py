"""The example in the seeded form for review rules holds together.

A team copies the block in `.ai/review-rules.md` for its first rule. Its `Check:` is a command that the author of a change
runs before the review, so here it runs as printed over the block's own `Bad:` and `Good:` line.
"""

import re
import shlex
import subprocess
from pathlib import Path

_FORM = (
    Path(__file__).resolve().parents[1]
    / "plugins/core/src/lemmi_ai_kit/assets/ai/review-rules.md"
)


def _example(field: str) -> str:
    """The code that stands first in a field of the example block."""
    block = _FORM.read_text(encoding="utf-8").partition("<!--")[2]
    found = re.findall(rf"^- \*\*{field}:\*\* `([^`\n]+)`", block, re.M)
    assert len(found) == 1, f"the example block has {len(found)} fields {field!r}"
    return found[0]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, encoding="utf-8", timeout=60
    )


def test_the_printed_check_finds_the_bad_example_and_not_the_good_one(
    tmp_path: Path,
) -> None:
    program, *arguments = shlex.split(_example("Check"))
    assert program == "git"
    assert _git(tmp_path, "init", "-q").returncode == 0
    for name in ("Bad", "Good"):
        (tmp_path / f"{name}.py").write_text(_example(name) + "\n", encoding="utf-8")
    assert _git(tmp_path, "add", "-A").returncode == 0

    found = _git(tmp_path, *arguments)

    assert found.stdout.splitlines() == [f"Bad.py:1:{_example('Bad')}"], found.stderr
