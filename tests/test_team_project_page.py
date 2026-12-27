"""The `git remote` lines of kit-setup's team-project page show no password and no token.

A remote's address can hold one, and what a printed command prints goes into the session's
transcript. So each fenced `git remote` line of the page is run in a repository whose `origin` has
such an address, and the one that shows the address must still show the host and the path.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_REFERENCES = "plugins/core/skills/kit-setup/references"
_PAGE = _ROOT / _REFERENCES / "team-project.md"
# Both halves of a made-up secret, so that a line which cuts it in two is caught as well.
_HALVES = ("leakone", "leaktwo")
_SECRET = "".join(_HALVES)
_HIDDEN = "not shown: it can hold a password"

pytestmark = pytest.mark.skipif(os.name == "nt", reason="needs a POSIX shell and sed")


def _remote_lines(page: str) -> list[str]:
    """The fenced lines of `page` that open with `git remote`."""
    lines: list[str] = []
    fenced = False
    for line in page.splitlines():
        text = line.strip()
        if text.startswith("```"):
            fenced = not fenced
        elif fenced and text.startswith("git remote"):
            lines.append(text)
    return lines


def _shown(folder: Path, address: str, line: str) -> str:
    """What `line` prints in a new repository at `folder` whose `origin` is `address`."""
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    for words in (
        ["git", "init", "-q", str(folder)],
        ["git", "-C", str(folder), "remote", "add", "origin", address],
    ):
        subprocess.run(words, env=env, check=True, capture_output=True)
    done = subprocess.run(
        ["sh", "-c", line],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout + done.stderr


@pytest.mark.parametrize(
    ("address", "shown"),
    [
        (f"https://bob:{_SECRET}@h.test/o/x.git", "https://h.test/o/x.git"),
        (f"https://{_SECRET}@h.test/o/x.git", "https://h.test/o/x.git"),
        (f"https://bob:{'/'.join(_HALVES)}@h.test/o/x.git", "https://h.test/o/x.git"),
        (f"https://bob:{'@'.join(_HALVES)}@h.test/o/x.git", "https://h.test/o/x.git"),
        (f"https://h.test/o/x.git?token={_SECRET}", "https://h.test/o/x.git"),
        (f"https://bob:{'?'.join(_HALVES)}@h.test/o/x.git", _HIDDEN),
        (f"https://h.test/o/x.git?token={'@'.join(_HALVES)}", _HIDDEN),
        (f"ssh://git:{_SECRET}@h.test:22/o/x.git", "ssh://h.test:22/o/x.git"),
        ("git@h.test:o/x.git", "h.test:o/x.git"),
        ("https://h.test/o/x.git", "https://h.test/o/x.git"),
    ],
)
def test_no_remote_line_of_the_page_prints_a_secret(
    tmp_path: Path, address: str, shown: str
) -> None:
    lines = _remote_lines(_PAGE.read_text(encoding="utf-8"))
    printed = [
        _shown(tmp_path / str(at), address, line) for at, line in enumerate(lines)
    ]
    assert not [line for line in printed for half in _HALVES if half in line]
    assert f"{shown}\n" in printed


def test_the_remote_lines_show_a_push_address_that_differs(tmp_path: Path) -> None:
    """`preflight` compares with the address `origin` is fetched from. A push to another repository
    can send older commits that nobody read, so the lead has to see both addresses."""
    fetched, pushed = "https://h.test/o/a.git", "https://h.test/o/b.git"
    shown = ""
    for at, line in enumerate(_remote_lines(_PAGE.read_text(encoding="utf-8"))):
        differs = f"git remote set-url --push origin {pushed} && {line}"
        shown += _shown(tmp_path / str(at), fetched, differs)
    assert [line for line in shown.splitlines() if "/" in line] == [pushed, fetched]


@pytest.mark.parametrize(
    "page",
    [
        f"{_REFERENCES}/team-project.md",
        f"{_REFERENCES}/workspace-mode.md",
        "docs/working-as-a-team.md",
    ],
)
def test_a_branch_name_stands_in_double_quotes_in_every_git_command(page: str) -> None:
    """`a;id` is a valid branch name, and a shell runs what follows the `;` of a bare one."""
    text = (_ROOT / page).read_text(encoding="utf-8")
    fenced = "".join(re.findall(r"^ *```.*?^ *```", text, re.M | re.S))
    commands = re.findall(r"`(git [^`]+)`", text) + re.findall(
        r"^ *(git .+)$", fenced, re.M
    )
    named = [
        (command, command[: found.start()].count('"') % 2 == 1)
        for command in commands
        for found in re.finditer(r"<[^<>]*\bbranch>", command)
    ]
    assert named, (
        "the page names no branch in a git command: is it still the right page?"
    )
    assert not [command for command, quoted in named if not quoted]


def test_the_reader_finds_a_line_that_prints_a_secret(tmp_path: Path) -> None:
    """The control: a planted `git remote -v` is read, and it prints the address whole."""
    [line] = _remote_lines("git remote\n```sh\ngit remote -v\n```\ngit remote\n")
    assert line == "git remote -v"
    address = f"https://bob:{_SECRET}@h.test/o/x.git"
    assert _SECRET in _shown(tmp_path / "r", address, line)
