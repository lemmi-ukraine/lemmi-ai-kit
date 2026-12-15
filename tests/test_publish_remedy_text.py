"""`publish-check` must never tell the person to discard files.

The guard runs in a real checkout, and several sessions can share one. A dirty tracked
file or an untracked one may be a peer's uncommitted work, which nothing recovers once a
remedy line has had it restored or deleted. So the remedy text of the two probes that
name such files may offer keeping, committing or moving a file, and leaving the checkout
alone, but never a command or an instruction that destroys it.

These tests pin the forbidden class, not a sentence: the remedy can be reworded freely as
long as it stays out of that class. The ignored-files remedy is outside this scope, since
`git clean -X` removes only what git already ignores.

Each test builds a real git repository and runs the real command through the entry point,
and neither fakes nor patches anything.
"""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from lemmi_ai_kit.cli import main

# core is listed only to Claude, python only to Codex: the payload is both packs.
_CLAUDE_MARKETPLACE: dict[str, Any] = {
    "name": "fixture",
    "plugins": [{"name": "fixture-core", "source": "./plugins/core"}],
}
_CODEX_MARKETPLACE: dict[str, Any] = {
    "name": "fixture",
    "plugins": [
        {
            "name": "fixture-python",
            "source": {"source": "local", "path": "./plugins/python"},
        }
    ],
}
_STAMP = "0.2.0+codex.20260101000000"
_HOST_MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json")

_TRACKED = "plugins/core/a.md"
_UNTRACKED = "plugins/core/b.md"

# A command that discards work, or words that tell the person to. `git clean -X` is the
# one form that stays allowed: it removes only files git already ignores.
_DISCARD_COMMAND = re.compile(
    r"git restore|git checkout --|git clean(?!\s+-X)|git reset|git stash"
)
_DISCARD_WORDS = re.compile(r"delete it|discard it", re.IGNORECASE)

# What ends one probe's printed block: the next probe's header, or the closing paragraph.
_BLOCK_END = re.compile(r"^(BLOCKED |ok     |PUBLISH )")


# pyright cannot see that pytest collects an autouse fixture, so it reads as dead code.
@pytest.fixture(autouse=True)
def _isolated_git(  # pyright: ignore[reportUnusedFunction]
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neutralise ambient git config and supply a committer identity."""
    empty = tmp_path / "gitconfig-empty"
    empty.write_text("", encoding="utf-8")
    for name, value in (
        ("GIT_CONFIG_GLOBAL", str(empty)),
        ("GIT_CONFIG_SYSTEM", str(empty)),
        ("GIT_AUTHOR_NAME", "fixture"),
        ("GIT_AUTHOR_EMAIL", "fixture@example.invalid"),
        ("GIT_COMMITTER_NAME", "fixture"),
        ("GIT_COMMITTER_EMAIL", "fixture@example.invalid"),
    ):
        monkeypatch.setenv(name, value)


def _git(repo: Path, *argv: str) -> None:
    completed = subprocess.run(
        ("git", *argv), cwd=repo, capture_output=True, check=False
    )
    if completed.returncode != 0:  # pragma: no cover - fixture setup failure
        pytest.fail(
            f"fixture git {' '.join(argv)} failed: "
            + completed.stderr.decode("utf-8", "replace")
        )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_manifests(pack: Path) -> None:
    data = {"name": pack.name, "version": _STAMP}
    for host in _HOST_MANIFESTS:
        _write(pack / host, json.dumps(data, indent=2) + "\n")


def _committed_repo(tmp_path: Path) -> Path:
    """A clean, committed checkout with two packs and one tracked file in the payload."""
    repo = tmp_path / "checkout"
    repo.mkdir()
    _write(
        repo / ".claude-plugin" / "marketplace.json",
        json.dumps(_CLAUDE_MARKETPLACE, indent=2),
    )
    _write(
        repo / ".agents" / "plugins" / "marketplace.json",
        json.dumps(_CODEX_MARKETPLACE),
    )
    _write(repo / "plugins" / "core" / "skills" / "demo" / "SKILL.md", "# demo\n")
    _write(repo / "plugins" / "python" / "skills" / "demo-py" / "SKILL.md", "# py\n")
    _write(repo / _TRACKED, "committed\n")
    _write_manifests(repo / "plugins" / "core")
    _write_manifests(repo / "plugins" / "python")
    _write(repo / ".gitignore", "__pycache__/\n")

    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")
    return repo


def _block(out: str, header: str) -> list[str]:
    """The lines a probe printed under `header`, up to the next probe or the closing paragraph."""
    lines = out.splitlines()
    assert header in lines, f"no line {header!r} in the output:\n{out}"
    block: list[str] = []
    for line in lines[lines.index(header) + 1 :]:
        if _BLOCK_END.match(line):
            break
        block.append(line)
    while block and not block[-1].strip():
        block.pop()
    return block


def _discarding_lines(block: list[str]) -> list[str]:
    return [
        line
        for line in block
        if _DISCARD_COMMAND.search(line) or _DISCARD_WORDS.search(line)
    ]


def _assert_a_real_remedy_naming(block: list[str], path: str) -> None:
    """Structure only, so a block emptied of its remedy cannot pass as 'forbids nothing'."""
    assert block, "the probe printed nothing under its header"
    assert any(line.strip() == "to clear it:" for line in block), block
    assert any(path in line for line in block), f"{path} is not listed in {block}"


def test_the_working_tree_remedy_never_tells_the_person_to_discard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-01: a modified tracked file may be a peer's edit; its remedy must not destroy it."""
    repo = _committed_repo(tmp_path)
    assert main(["publish-check", "--repo", str(repo)]) == 0
    capsys.readouterr()

    _write(repo / _TRACKED, "edited by someone else\n")
    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out

    block = _block(out, "BLOCKED working tree (1)")
    _assert_a_real_remedy_naming(block, _TRACKED)
    offending = _discarding_lines(block)
    assert not offending, f"the remedy tells the person to discard files: {offending}"


def test_the_untracked_remedy_never_tells_the_person_to_delete(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-02: an untracked file may be a peer's new work; its remedy must not destroy it."""
    repo = _committed_repo(tmp_path)
    assert main(["publish-check", "--repo", str(repo)]) == 0
    capsys.readouterr()

    _write(repo / _UNTRACKED, "someone else's new file\n")
    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out

    block = _block(out, "BLOCKED untracked in the payload (1)")
    _assert_a_real_remedy_naming(block, _UNTRACKED)
    offending = _discarding_lines(block)
    assert not offending, f"the remedy tells the person to discard files: {offending}"
