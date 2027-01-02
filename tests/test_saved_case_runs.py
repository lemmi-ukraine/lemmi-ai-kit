"""The commands that a page prints for a run of a skill's saved test cases, which costs the person money.

No test starts such a run. What code can hold is held here. The block that copies a project's skills, run as printed,
keeps the old text when the project's own file changes, also where the skills folder is a link, and it makes the folders
that the run's lines name. Filled in for both sides, those lines run both copies, and no result lands in a plugin or on
top of another: the runner writes over an old one without a word. Each line that a page prints names a folder for its
results, keeps its report on this computer, and has a cap on the price unless it is one run of one case.
"""

import json
import re
import shlex
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest
from spellings import link_to

_ROOT = Path(__file__).resolve().parents[1]
_PAGE = "plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md"
_FENCE = re.compile(r"^ *```(?:bash|sh)\n(.*?)^ *```$", re.MULTILINE | re.DOTALL)
_RUNNER = "claude plugin eval "


def _blocks(page: str) -> list[str]:
    text = (_ROOT / page).read_text(encoding="utf-8")
    return [textwrap.dedent(block) for block in _FENCE.findall(text)]


def _runs(page: str) -> list[list[str]]:
    """The words of each line in the page's blocks that starts the runner."""
    lines = (line for block in _blocks(page) for line in block.splitlines())
    return [shlex.split(line) for line in lines if line.startswith(_RUNNER)]


def _after(option: str, words: list[str]) -> str | None:
    return words[words.index(option) + 1] if option in words else None


def _lacks(words: list[str]) -> list[str]:
    needed = ["--output-dir", "--no-publish"]
    case = _after("--case", words)
    if case is None or set(case) & set("*?[{") or _after("--runs", words) != "1":
        needed.append("--max-cost-usd")
    return [option for option in needed if option not in words]


def test_the_printed_copy_keeps_the_old_text_and_makes_the_folders_of_the_run(
    tmp_path: Path,
) -> None:
    shell = shutil.which("sh")  # no `bash`: on Windows that can be the one of WSL
    if shell is None:
        pytest.skip("needs a POSIX shell")
    copies = [block for block in _blocks(_PAGE) if "plugin.json" in block]
    assert len(copies) == 1, f"{len(copies)} blocks write a plugin.json"

    project = tmp_path / "shop app"
    skill = project / ".agents" / "skills" / "release-notes" / "SKILL.md"
    case = project / ".claude" / "evals" / "what-is-new" / "prompt.md"
    for folder in (skill.parent, case.parent):
        folder.mkdir(parents=True)
    case.write_text("What is new?\n", encoding="utf-8")
    link_to(project / ".claude" / "skills", project / ".agents" / "skills")

    work = tmp_path / "before and after"
    sides = ("old", "new")
    for side in sides:
        skill.write_text(side, encoding="utf-8")
        block = copies[0].replace("<work>", work.as_posix()).replace("<side>", side)
        subprocess.run([shell, "-e", "-c", block], cwd=project, check=True)

    taken: dict[Path, tuple[int, Path]] = {}
    for side in sides:
        plugin = work / side
        copied = plugin / "skills" / "release-notes" / "SKILL.md"
        assert copied.read_text(encoding="utf-8") == side, f"the copy `{side}`"
        assert (plugin / "evals" / "what-is-new" / "prompt.md").is_file()
        manifest = (plugin / ".claude-plugin" / "plugin.json").read_text("utf-8")
        assert json.loads(manifest)["name"]
        for number, words in enumerate(_runs(_PAGE)):
            folders: list[Path] = []
            for named in (words[3], _after("--output-dir", words)):
                assert named is not None
                filled = named.replace("<work>", str(work)).replace("<side>", side)
                assert Path(filled).is_dir(), f"a line names {named}, never made"
                folders.append(Path(filled))
            tried, results = folders
            assert not results.is_relative_to(tried), "results inside the plugin"
            first = taken.setdefault(results, (number, tried))
            assert first == (number, tried), f"two results in one folder: {results}"
    assert {tried for _, tried in taken.values()} == {work / side for side in sides}


@pytest.mark.whole_surface
def test_every_printed_run_has_a_folder_for_its_results_and_a_cap() -> None:
    """Red before: the one line for users had neither."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "plugins/*.md", "docs/*.md"],
        cwd=_ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    pages = [
        page
        for page in listed.split("\0")
        if page and not page.startswith("docs/research/") and (_ROOT / page).is_file()
    ]
    printed = [(page, words) for page in pages for words in _runs(page)]
    assert {page for page, _ in printed} >= {_PAGE, "docs/working-on-the-kit.md"}
    wrong = [
        f"{page}: {shlex.join(words)}: lacks {', '.join(_lacks(words))}"
        for page, words in printed
        if _lacks(words)
    ]
    assert not wrong, "\n".join(wrong)

    planted = 'claude plugin eval "<folder>" --ablation none --runs 1 --no-publish'
    assert _lacks(shlex.split(planted)) == ["--output-dir", "--max-cost-usd"]
