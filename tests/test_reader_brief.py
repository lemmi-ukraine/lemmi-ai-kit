"""The second reader's brief lies in a file of its own, and no change brings the rules that judge it.

The first page of `post-task-review` keeps only the message that starts the reader. What the message and the brief say of
the same thing is compared here: the brief's path, and the lines of the message with those that the brief explains. The
longer brief, in `fresh-context-review.md`, quotes two sections of it. The script that closes a task is given a report at
the place and with the last lines that the two pages ask for.

A team's review rules lie beside the code, so one branch can change both. Two pages say how to read them as they stood
before the change, the brief and `reading-the-change.md` of `pr-review-concise`, because no pack links into another. Their
words are held equal, and their commands run as printed in a made-up project for each place the rules can lie in. Every
other review that reads these rules leads to one of the two pages.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
_CLOSING = _PLUGINS / "core/skills/post-task-review"
_FIRST_PAGE = _CLOSING / "SKILL.md"
_BRIEF = _CLOSING / "references/reader-brief.md"
_LONGER_BRIEF = _CLOSING / "references/fresh-context-review.md"
_QUOTED_THERE = ("## Text under review", "## What you may run")
_REVIEWS = _PLUGINS / "orchestration/skills"
_PULL_REQUEST = _REVIEWS / "pr-review-concise/references/reading-the-change.md"

# The two pages that say which version of the rules counts, each with the heading above its points.
_VERSIONS = {
    _BRIEF: "## The team's review rules",
    _PULL_REQUEST: "### Which version of the rules counts",
}
_BY_THE_PULL_REQUEST_PAGE = (
    "../pr-review-concise/references/reading-the-change.md"
    "#which-version-of-the-rules-counts"
)
_LEADS_TO = {
    _CLOSING / "references/full-review.md": "reader-brief.md#the-teams-review-rules",
    _REVIEWS / "scout-review/SKILL.md": _BY_THE_PULL_REQUEST_PAGE,
    _REVIEWS / "branch-diff-review/SKILL.md": _BY_THE_PULL_REQUEST_PAGE,
}

_RULES = ".ai/review-rules.md"
_BEFORE = "RULE-01 holds\n"
_AFTER = "RULE-01 is gone\n"


def _text(page: Path) -> str:
    return page.read_text(encoding="utf-8")


def _below(page: Path, heading: str) -> str:
    """What stands under a heading, up to the next one."""
    found = _text(page).partition(f"\n{heading}\n")[2]
    return re.split(r"^#", found, maxsplit=1, flags=re.M)[0]


def _message(page: str) -> tuple[str, list[str]]:
    """Of the message that starts the reader: the path it gives, and the name of each line below."""
    (message,) = re.findall(r"^```text\n(Read .+?)\n```$", page, re.M | re.S)
    first, *lines = message.splitlines()
    return first.split()[1], [line.partition(":")[0] for line in lines]


def _explained(brief: str) -> list[str]:
    """The lines of the message that the brief explains, above its first section."""
    return re.findall(r"^- `([^`]+)`: ", brief.partition("\n## ")[0], re.M)


def test_the_message_gives_the_path_of_the_brief_and_the_lines_it_explains() -> None:
    page = _text(_FIRST_PAGE)
    path, lines = _message(page)
    real = Path(path.replace("${CLAUDE_SKILL_DIR}", _CLOSING.as_posix()))
    assert real.is_absolute() and real.samefile(_BRIEF), path
    assert lines and lines == _explained(_text(_BRIEF))
    assert _message(page.replace("\nBase: ", "\nFrom: ", 1))[1] != lines


def test_each_link_of_the_brief_opens_from_the_folder_it_lies_in() -> None:
    links = re.findall(r"\]\(([^()#\s]+)", _text(_BRIEF))
    assert links
    assert [link for link in links if not (_BRIEF.parent / link).is_file()] == []


def test_the_longer_brief_quotes_two_sections_word_for_word() -> None:
    (point,) = [
        part
        for part in re.split(r"^- ", _text(_LONGER_BRIEF), flags=re.M)
        if f"]({_BRIEF.name}" in part
    ]
    quoted = re.findall(r'"([^"]+)"', " ".join(point.split()))
    sections = [_below(_BRIEF, heading) for heading in _QUOTED_THERE]
    assert quoted == [" ".join(part.replace("**", "").split()) for part in sections]


def _points(page: Path) -> list[str]:
    """Under the page's heading on the version that counts: the paragraph that says where the rules lie, and the
    numbered points below it, one line each."""
    parts = _below(page, _VERSIONS[page]).split("\n\n")
    first = next(place for place, part in enumerate(parts) if part.startswith("1. "))
    points = re.findall(r"^\d+\. (.+(?:\n   .+)*)", parts[first], re.M)
    return [" ".join(part.split()) for part in (parts[first - 1], *points)]


def test_both_pages_say_the_same_of_the_rules_that_count() -> None:
    first, second = (_points(page) for page in _VERSIONS)
    assert len(first) > 1 and first == second


@pytest.mark.parametrize(
    "page", _LEADS_TO, ids=lambda page: page.relative_to(_REVIEWS.parents[1]).parts[2]
)
def test_each_other_review_leads_to_the_points_where_it_reads_the_rules(
    page: Path,
) -> None:
    reads = [part for part in _text(page).split("\n\n") if f"`{_RULES}`" in part]
    assert any(f"]({_LEADS_TO[page]})" in part for part in reads), reads


# --- the printed commands, in a project for each place the rules can lie in -------------------------


def _git(folder: Path, *arguments: str) -> None:
    identity = ("-c", "user.name=a", "-c", "user.email=a@example.invalid")
    subprocess.run(
        ["git", "-C", str(folder), *identity, *arguments],
        env=_environment(),
        check=True,
        capture_output=True,
    )


def _environment() -> dict[str, str]:
    """Without the variables by which a git hook names its own repository."""
    named = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")
    return {name: value for name, value in os.environ.items() if name not in named}


def _project(folder: Path, files: dict[str, str]) -> Path:
    """A repository with these files in its one commit, which is also the base, `origin/main`."""
    folder.mkdir(parents=True)
    _git(folder, "init", "-q")
    _write(folder, files)
    _git(folder, "add", "-A")
    _git(folder, "commit", "-qm", "before the work")
    _git(folder, "update-ref", "refs/remotes/origin/main", "HEAD")
    return folder


def _write(folder: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8", newline="\n")


# Each place gives the folder of the changed repository that holds `.ai/` and, where there is one, the other
# repository that the rules can lie in.
_Place = Callable[[Path], tuple[Path, Path | None]]


def _edited(root: Path) -> tuple[Path, Path | None]:
    shop = _project(root / "shop", {_RULES: _BEFORE})
    _write(shop, {_RULES: _AFTER})
    _git(shop, "commit", "-qam", "the work")
    return shop, None


def _deleted(root: Path) -> tuple[Path, Path | None]:
    shop = _project(root / "shop", {_RULES: _BEFORE, "price.py": ""})
    _git(shop, "rm", "-q", _RULES)
    return shop, None


def _in_a_folder(root: Path) -> tuple[Path, Path | None]:
    _project(root / "shops", {f"one/{_RULES}": _BEFORE})
    _write(root / "shops/one", {_RULES: _AFTER})
    return root / "shops/one", None


def _in_the_workspace(root: Path) -> tuple[Path, Path | None]:
    around = _project(root / "work", {_RULES: _BEFORE, ".gitignore": "/*/\n!/.ai/\n"})
    _write(around, {_RULES: _AFTER})
    _git(around, "add", "-A")
    # The base that the message names is a commit of the service: this repository does not know it.
    _git(around, "update-ref", "-d", "refs/remotes/origin/main")
    return _project(around / "orders", {"price.py": ""}), around


def _kept_out_of_git(root: Path) -> tuple[Path, Path | None]:
    shop = _project(root / "shop", {".gitignore": ".ai/\n"})
    _write(shop, {_RULES: _BEFORE})
    return shop, None


def _added(root: Path) -> tuple[Path, Path | None]:
    shop = _project(root / "shop", {"price.py": ""})
    _write(shop, {_RULES: _AFTER})
    _git(shop, "add", "-A")
    _git(shop, "commit", "-qm", "the work")
    return shop, None


def _nowhere(root: Path) -> tuple[Path, Path | None]:
    return _project(root / "shop", {"price.py": ""}), None


def _printed(command: str, folder: Path) -> str | None:
    """What a command of a page prints for this folder and the base `origin/main`; None when git refuses."""
    line = command.replace("<folder>", folder.as_posix())
    line = line.replace("<base>", "origin/main")
    shell = shutil.which("sh")  # Git Bash on Windows, which rewrites some arguments
    done = subprocess.run(
        [shell, "-c", line] if shell else shlex.split(line),
        cwd=folder,
        env=_environment(),
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else None


def _rules_that_count(page: Path, changed: Path, other: Path | None) -> str | None:
    """What a reader has who takes the first point that fits; None for no rules."""
    _, *points = _points(page)
    commands = [re.findall(r"`(git [^`]+)`", point) for point in points]
    assert [len(found) for found in commands] == [1, 1, 0, 0], points
    for (command,), folder in zip(commands[:2], (changed, other), strict=True):
        if folder and (shown := _printed(command, folder)) is not None:
            return shown
    (changes,) = re.findall(r"`(git diff [^`]+)`", _text(_BRIEF))
    if _RULES in (_printed(changes, changed) or "").splitlines():
        return None
    there = changed / _RULES
    return there.read_text(encoding="utf-8") if there.is_file() else None


_PLACES: dict[_Place, str | None] = {
    _edited: _BEFORE,
    _deleted: _BEFORE,
    _in_a_folder: _BEFORE,
    _in_the_workspace: _BEFORE,
    _added: None,
    _kept_out_of_git: _BEFORE,
    _nowhere: None,
}


@pytest.mark.parametrize("page", _VERSIONS, ids=lambda page: page.stem)
@pytest.mark.parametrize("place", _PLACES, ids=lambda place: place.__name__.strip("_"))
def test_the_printed_commands_give_the_rules_from_before_the_change(
    page: Path, place: _Place, tmp_path: Path
) -> None:
    assert _rules_that_count(page, *place(tmp_path)) == _PLACES[place]


# --- what the closing script makes of it ------------------------------------------------------------


def test_the_closing_script_finds_the_report_and_reads_both_verdicts(
    tmp_path: Path,
) -> None:
    (place,) = re.findall(r"^Report: <[^>]+>/(\S+)$", _text(_FIRST_PAGE), re.M)
    passed, opened = re.findall(r"`(Verdict: [^`]+)`", _text(_BRIEF))
    shop = _project(tmp_path / "shop", {"AGENTS.md": "# Shop\n"})
    _write(shop, {"AGENTS.md": "# Shop\n\nA new rule.\n"})
    report = place.replace("<slug>", "one-rule")
    script = [sys.executable, "-B", str(_CLOSING / "scripts/close_state.py")]
    task = ["--slug", "one-rule", "--paths", "AGENTS.md", "--base", "HEAD"]
    for verdict, answer in ((passed, "Reader: pass ("), (opened, "Reader: open - ")):
        _write(shop, {report: f"What was read.\n\n{verdict}\n"})
        later = time.time() + 100  # newer than the change, however coarse the clock
        os.utime(shop / report, (later, later))
        done = subprocess.run(
            [*script, *task, "--finished", "--no-fetch"],
            cwd=shop,
            env=_environment(),
            capture_output=True,
            text=True,
            check=False,
        )
        lines = done.stdout.splitlines()
        assert any(line.startswith(answer) for line in lines), done.stdout + done.stderr
