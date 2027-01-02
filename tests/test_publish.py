"""The pre-publish guard: what blocks, and what must never be mistaken for clean.

Every test but the last builds its own throwaway checkout. This repo's own working tree
is written by several sessions at once and has been dirty at every measurement taken, so
a test that asserted anything about *its* cleanliness would be red or green by accident.
The one test that does touch the real checkout asserts only that the guard can measure
it -- never that the answer is clean.

`_isolated_git` points git's global and system config at an empty file for the duration
of each test, so a developer's `core.excludesFile` cannot quietly ignore a fixture file
and turn a blocking probe green.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from lemmi_ai_kit import publish
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import PACKS

_REPO_ROOT = Path(__file__).resolve().parents[1]

# core is listed only to Claude, python only to Codex, and in the two different source
# syntaxes. A pack listed to one host still ships to that host, so the guard must union
# the manifests rather than read whichever it finds first.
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


# pyright cannot see that pytest collects an autouse fixture, so it reads as dead code.
@pytest.fixture(autouse=True)
def _isolated_git(  # pyright: ignore[reportUnusedFunction]
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neutralise ambient git config and supply a committer identity.

    Applied to `os.environ`, not just to the fixture-building calls, because
    `publish._git` reads the real environment -- which is the point: the isolation has
    to cover the code under test, not only the scaffolding around it.
    """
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


# The kit's own stamp shape, `<release>+codex.<UTC timestamp>`, and the two host manifests
# every pack carries. Spelled out here rather than imported, so the tests state the
# contract instead of echoing the module under test.
_STAMP = "0.2.0+codex.20260101000000"
_MID_STAMP = "0.2.0+codex.20260101120000"
_RESTAMP = "0.2.0+codex.20260102000000"
_HOST_MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json")


def _write_manifests(pack: Path, version: str, *hosts: str, **fields: object) -> None:
    """Both host manifests at `version`, or only the `hosts` named, with extra `fields`."""
    data: dict[str, object] = {"name": pack.name, "version": version, **fields}
    for host in hosts or _HOST_MANIFESTS:
        _write(pack / host, json.dumps(data, indent=2) + "\n")


def _fixture_repo(
    tmp_path: Path,
    *,
    claude: dict[str, Any] | None = None,
    codex: dict[str, Any] | None = None,
) -> Path:
    """A committed checkout shaped like this one: two packs, two marketplaces, clean."""
    repo = tmp_path / "checkout"
    repo.mkdir()
    if claude is not None:
        _write(
            repo / ".claude-plugin" / "marketplace.json", json.dumps(claude, indent=2)
        )
    if codex is not None:
        _write(repo / ".agents" / "plugins" / "marketplace.json", json.dumps(codex))
    _write(repo / "plugins" / "core" / "skills" / "demo" / "SKILL.md", "# demo\n")
    _write(repo / "plugins" / "python" / "skills" / "demo-py" / "SKILL.md", "# py\n")
    # Each pack's version lives in its host manifests, and the drift probe cannot measure
    # a pack without one -- so the fixture carries them, committed with the payload.
    _write_manifests(repo / "plugins" / "core", _STAMP)
    _write_manifests(repo / "plugins" / "python", _STAMP)
    # A tracked file OUTSIDE the payload, so "dirty anywhere blocks" is testable.
    _write(repo / "README.md", "fixture\n")
    _write(repo / ".gitignore", "__pycache__/\n")

    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")
    return repo


def _both(tmp_path: Path) -> Path:
    return _fixture_repo(tmp_path, claude=_CLAUDE_MARKETPLACE, codex=_CODEX_MARKETPLACE)


# --- the three probes ---------------------------------------------------------------


def test_a_clean_checkout_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _both(tmp_path)
    assert main(["publish-check", "--repo", str(repo)]) == 0
    out = capsys.readouterr().out
    assert "PUBLISH CHECK PASSED" in out
    # The payload is unioned across both manifests and both source syntaxes.
    assert "payload: plugins/core, plugins/python" in out


def test_an_untracked_payload_file_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _both(tmp_path)
    _write(repo / "plugins" / "core" / "skills" / "demo" / "DRAFT.md", "wip\n")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "PUBLISH BLOCKED" in out
    assert "untracked in the payload (1)" in out
    assert "plugins/core/skills/demo/DRAFT.md" in out


def test_a_gitignored_payload_file_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The surprising one. Ignored by git is not excluded by the copy.

    Six `.pyc` files reached V-1's measured payload this way, and `git status` says
    nothing about them -- so a guard built on `status` alone would have called that
    tree clean.
    """
    repo = _both(tmp_path)
    _write(repo / "plugins" / "core" / "__pycache__" / "demo.cpython-311.pyc", "x")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "gitignored in the payload (1)" in out
    assert "demo.cpython-311.pyc" in out
    # It is invisible to the working-tree probe, which is why the third probe exists.
    assert "working tree (0)" in out


def test_a_dirty_file_outside_the_payload_still_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """'Empty' means empty, not 'only my files'. README ships in no pack and still blocks."""
    repo = _both(tmp_path)
    _write(repo / "README.md", "edited\n")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "working tree (1)" in out
    assert "README.md" in out
    assert "untracked in the payload (0)" in out


def test_the_shipped_file_count_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """V-1's arithmetic, restated for whoever is about to publish: tracked + extra."""
    repo = _both(tmp_path)
    _write(repo / "plugins" / "core" / "skills" / "demo" / "DRAFT.md", "wip\n")
    _write(repo / "plugins" / "python" / "__pycache__" / "x.cpython-311.pyc", "x")

    report = publish.check(repo)
    assert report.tracked == 6, "one SKILL.md and two host manifests per pack"
    assert report.extra == 2, "one untracked plus one ignored"

    assert main(["publish-check", "--repo", str(repo)]) == 1
    assert "would copy 8 file(s) out of the payload" in capsys.readouterr().out


# --- counting: a guard about what ships cannot undercount what ships -------------------


def test_an_untracked_directory_is_counted_file_by_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The `-uall` regression. Without it git collapses the drop to a single entry.

    Measured before the fix: six files under a pack reported as `working tree (1)`.
    A guard whose subject is "what actually ships" reporting six as one is the same
    class of defect as the leak it exists to catch.
    """
    repo = _both(tmp_path)
    for index in range(6):
        _write(repo / "plugins" / "core" / "drop" / f"f{index}.md", "x\n")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "working tree (6)" in out
    assert "untracked in the payload (6)" in out
    assert "at least" not in out, "every file here is countable; do not hedge"

    report = publish.check(repo)
    assert report.extra == 6
    assert not report.undercounts


def test_a_nested_repository_blocks_and_its_count_is_marked_a_floor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The limit `-uall` cannot fix, so it is disclosed instead of being wrong quietly.

    Git will not look inside another repository: a vendored clone or someone's scratch
    checkout under a pack is ONE entry however many files it holds. It still blocks --
    that is the part that matters -- but the arithmetic derived from it is a floor, and
    an unmarked directory entry in that list reads as a single file.
    """
    repo = _both(tmp_path)
    nested = repo / "plugins" / "core" / "skills" / "vendored"
    nested.mkdir(parents=True)
    for index in range(3):
        _write(nested / f"s{index}.md", "s\n")
    _git(nested, "init", "-q")
    _git(nested, "add", "-A")
    _git(nested, "commit", "-q", "-m", "inner")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "plugins/core/skills/vendored/" in out
    assert "a whole directory git cannot look inside" in out
    assert "at least" in out, "the total is unknowable, so it must not print as exact"

    report = publish.check(repo)
    assert report.undercounts
    assert report.extra == 1, "one entry standing for three files -- hence the floor"


# --- the refusal carries its remedy ---------------------------------------------------
#
# Half a control otherwise. A publisher told only "no", at the moment they are trying to
# ship, is the publisher who goes looking for a --force -- so the remedy is part of the
# refusal, and these pin it rather than leaving it to drift out of the output.


def test_every_refusal_names_a_remedy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _both(tmp_path)
    _write(repo / "README.md", "edited\n")
    _write(repo / "plugins" / "core" / "skills" / "demo" / "DRAFT.md", "wip\n")
    _write(repo / "plugins" / "core" / "__pycache__" / "x.cpython-311.pyc", "x")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out

    assert out.count("to clear it:") == 3, "every blocking probe, not just the first"
    assert "git add -- <path> && git commit -- <path>" in out
    # The destructive one is named exactly, scoped to the payload, preview before delete.
    assert "git clean -Xdn -- plugins/core plugins/python" in out
    assert "git clean -Xdf -- plugins/core plugins/python" in out


def test_a_passing_run_prints_no_remedy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing to clear, so nothing to say. Advice on a green run is noise that gets skimmed."""
    repo = _both(tmp_path)
    assert main(["publish-check", "--repo", str(repo)]) == 0
    assert "to clear it:" not in capsys.readouterr().out


def test_the_gitignore_trap_is_stated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The remedy a reader would otherwise invent, and it does not work.

    Ignoring an untracked payload file moves it from probe 2 to probe 3; it does not
    stop the copy. Left unsaid, the obvious response to probe 2 is the wrong one.
    """
    repo = _both(tmp_path)
    _write(repo / "plugins" / "core" / "skills" / "demo" / "DRAFT.md", "wip\n")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert ".gitignore does NOT stop it shipping" in out


def test_the_guard_changes_nothing(tmp_path: Path) -> None:
    """It names fixes and applies none. A check with side effects is not a measurement."""
    repo = _both(tmp_path)
    draft = repo / "plugins" / "core" / "skills" / "demo" / "DRAFT.md"
    _write(draft, "wip\n")
    pyc = repo / "plugins" / "core" / "__pycache__" / "x.cpython-311.pyc"
    _write(pyc, "x")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    assert draft.is_file(), "the guard deleted an untracked file"
    assert pyc.is_file(), "the guard ran its own clean command"
    # And it did not stage anything on the publisher's behalf either.
    staged = subprocess.run(
        ("git", "diff", "--cached", "--name-only"),
        cwd=repo,
        capture_output=True,
        check=False,
    )
    assert staged.stdout == b""


# --- the guard must not dirty its own subject -----------------------------------------
#
# Found by `lemmi-ai-kit-c2` against a genuinely empty tree, and confirmed here on a
# clean clone: from zero .pyc, a plain `python -m lemmi_ai_kit publish-check` reports
# `gitignored in the payload (7)` and exits 1, having written all seven itself. Under
# `-B` the same invocation exits 0. The gate was unpassable by construction.
#
# Nothing above could have caught it. Every other test builds a throwaway repo that does
# not contain this package, and the one test that touches the real checkout deliberately
# asserts only measurability, never the verdict.


def test_the_guard_knows_when_it_writes_bytecode_into_its_own_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = tuple(sorted(f"plugins/{pack}" for pack in PACKS))

    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    assert publish.writes_bytecode_into_payload(_REPO_ROOT, payload), (
        "this package lives inside the payload, so importing it dirties what it measures"
    )

    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    assert not publish.writes_bytecode_into_payload(_REPO_ROOT, payload), (
        "-B / PYTHONDONTWRITEBYTECODE is the invocation that makes the gate passable"
    )


def test_a_checkout_that_does_not_contain_this_package_is_not_self_dirtying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The condition is about geography, not about bytecode being on."""
    repo = _both(tmp_path)
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    assert not publish.writes_bytecode_into_payload(repo, ("plugins/core",))


def test_the_bytecode_remedy_appears_only_when_the_guard_caused_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`git clean` alone is not sufficient here, and the printed remedy must say so."""
    ignored = next(
        probe
        for probe in publish._probes(("plugins/core",), self_written=True)  # pyright: ignore[reportPrivateUsage]
        if probe.label == "gitignored in the payload"
    )
    text = "\n".join(ignored.remedy)
    assert "python -B -m lemmi_ai_kit publish-check" in text
    assert "PYTHONDONTWRITEBYTECODE=1" in text
    assert "NOT SUFFICIENT ON ITS OWN HERE" in text
    # Order matters: the destructive command first, then why it is not enough. The
    # reverse invites a clean-and-publish that silently re-dirties the tree.
    assert text.index("git clean -Xdf") < text.index("NOT SUFFICIENT")

    clean = next(
        probe
        for probe in publish._probes(("plugins/core",), self_written=False)  # pyright: ignore[reportPrivateUsage]
        if probe.label == "gitignored in the payload"
    )
    assert not any("-B" in line for line in clean.remedy), (
        "a checkout the guard did not dirty must not be told to work around that"
    )

    # And end to end: a fixture repo does not contain this package, so no -B advice.
    repo = _both(tmp_path)
    _write(repo / "plugins" / "core" / "__pycache__" / "x.cpython-311.pyc", "x")
    assert main(["publish-check", "--repo", str(repo)]) == 1
    assert "PYTHONDONTWRITEBYTECODE" not in capsys.readouterr().out


# --- cannot-measure is never clean ---------------------------------------------------


def test_a_payload_matching_nothing_tracked_cannot_pass(tmp_path: Path) -> None:
    """A gate that scans nothing reports green forever. This one refuses to scan nothing."""
    market: dict[str, Any] = {
        "name": "fixture",
        "plugins": [{"name": "ghost", "source": "./plugins/ghost"}],
    }
    repo = _fixture_repo(tmp_path, claude=market)
    (repo / "plugins" / "ghost").mkdir(parents=True)

    with pytest.raises(publish.PublishCheckError, match="pass vacuously"):
        publish.check(repo)


def test_a_checkout_with_no_marketplace_manifest_cannot_pass(tmp_path: Path) -> None:
    repo = _fixture_repo(tmp_path)
    with pytest.raises(publish.PublishCheckError, match="not a checkout of the kit"):
        publish.check(repo)


def test_a_directory_that_is_not_a_work_tree_cannot_pass(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(publish.PublishCheckError):
        publish.check(plain)


def test_git_being_unavailable_cannot_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The failure mode that would matter most: no measurement must never read as clean."""
    repo = _both(tmp_path)

    def no_git(*_args: object, **_kwargs: object) -> object:
        raise OSError("git not found")

    # Patched on the shared `subprocess` module object, which `publish` imported too --
    # reaching through `publish.subprocess` would be a private re-export.
    monkeypatch.setattr(subprocess, "run", no_git)
    with pytest.raises(publish.PublishCheckError, match="nothing was verified"):
        publish.check(repo)


@pytest.mark.parametrize("variable", ["GIT_DIR", "GIT_INDEX_FILE"])
def test_a_variable_that_names_another_repository_is_not_measured(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
) -> None:
    """Git sets these for a hook, and they win over the folder git runs in. The stranger is the
    same checkout with the draft committed: measured through its `GIT_DIR`, the checkout that
    holds the draft untracked passed."""
    repo = _both(tmp_path)
    stranger = tmp_path / "stranger"
    shutil.copytree(repo, stranger)
    for root in (repo, stranger):
        _write(root / "plugins" / "core" / "skills" / "demo" / "DRAFT.md", "wip\n")
    _git(stranger, "add", "-A")
    _git(stranger, "commit", "-q", "--amend", "-m", "fixture, with the draft")
    alone = main(["publish-check", "--repo", str(repo)]), capsys.readouterr().out
    named = {"GIT_DIR": ".git", "GIT_INDEX_FILE": ".git/index"}[variable]

    monkeypatch.setenv(variable, str(stranger / named))
    code = main(["publish-check", "--repo", str(repo)])
    out = capsys.readouterr().out

    assert code == 1, out
    assert "BLOCKED untracked in the payload (1)" in out
    assert (code, out) == alone


def test_a_refusal_names_a_git_dir_that_is_not_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`GIT_DIR` may be the one way to a checkout's own git folder, which looks like a hook that
    names another repository. The checkout is then none, or a part of the one around it that
    tracks no payload, and both refusals say why. The controls are the same folder without the
    variable, and with a `.git` file that names the git folder."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    repo = _both(tmp_path)
    git_dir = tmp_path / "apart.git"
    (repo / ".git").rename(git_dir)
    said = "; GIT_DIR is set and is not used"

    def refusal(*, git_dir_set: bool) -> str:
        with monkeypatch.context() as hook:
            if git_dir_set:
                hook.setenv("GIT_DIR", str(git_dir))
                hook.setenv("GIT_WORK_TREE", str(repo))
            with pytest.raises(publish.PublishCheckError) as refused:
                publish.check(repo)
        return str(refused.value)

    alone = [refusal(git_dir_set=each) for each in (False, True)]
    _git(tmp_path, "init", "-q")
    inside = [refusal(git_dir_set=each) for each in (False, True)]
    (repo / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(git_dir))

    assert "not a git repository" in alone[0]
    assert "pass vacuously" in inside[0]
    assert [alone[1], inside[1]] == [f"{alone[0]}{said}", f"{inside[0]}{said}"]
    assert publish.check(repo).tracked == 6


def test_a_bare_git_folder_behind_a_git_file_is_refused_and_names_the_git_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git folder kept apart from its work tree is mostly a bare one. With `GIT_DIR` and
    `GIT_WORK_TREE` git took the folder for a work tree; read through a `.git` file alone it is
    none until `core.bare` is false, and the refusal did not say that the variable is not used."""
    repo = _both(tmp_path)
    git_dir = tmp_path / "apart.git"
    (repo / ".git").rename(git_dir)
    (repo / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
    _git(tmp_path, "--git-dir", str(git_dir), "config", "core.bare", "true")

    def refusal() -> str:
        with pytest.raises(publish.PublishCheckError) as refused:
            publish.check(repo)
        return str(refused.value)

    alone = refusal()
    monkeypatch.setenv("GIT_DIR", str(git_dir))
    monkeypatch.setenv("GIT_WORK_TREE", str(repo))

    assert alone == f"not a git work tree: {repo}"
    assert refusal() == f"{alone}; GIT_DIR is set and is not used"
    _git(tmp_path, "--git-dir", str(git_dir), "config", "core.bare", "false")
    assert publish.check(repo).tracked == 6


def test_an_unreadable_marketplace_is_not_silently_skipped(tmp_path: Path) -> None:
    """Under-scoping the payload to whatever the other manifest listed is the same defect."""
    repo = _both(tmp_path)
    (repo / ".agents" / "plugins" / "marketplace.json").write_text(
        "{not json", encoding="utf-8"
    )
    with pytest.raises(publish.PublishCheckError, match="could not be read"):
        publish.payload_roots(repo)


def test_cannot_measure_exits_two_not_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exit 2 is the whole point: a publish script gating on `!= 0` must not proceed."""
    repo = _fixture_repo(tmp_path)
    assert main(["publish-check", "--repo", str(repo)]) == 2
    assert "error:" in capsys.readouterr().out


def test_a_missing_repo_directory_is_a_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["publish-check", "--repo", "/nonexistent/not-here"]) == 2
    assert "not a directory" in capsys.readouterr().out


# --- payload derivation ---------------------------------------------------------------


def test_a_root_source_subsumes_the_pack_paths(tmp_path: Path) -> None:
    """`./` means the whole repo ships; keeping the pack paths too would double-count."""
    market: dict[str, Any] = {
        "name": "fixture",
        "plugins": [
            {"name": "whole", "source": "./"},
            {"name": "part", "source": "./plugins/core"},
        ],
    }
    repo = _fixture_repo(tmp_path, claude=market)
    assert publish.payload_roots(repo) == (".",)


def test_a_source_escaping_the_repository_is_refused(tmp_path: Path) -> None:
    market: dict[str, Any] = {
        "name": "fixture",
        "plugins": [{"name": "escapee", "source": "../elsewhere"}],
    }
    repo = _fixture_repo(tmp_path, claude=market)
    with pytest.raises(publish.PublishCheckError, match="escapes the repository"):
        publish.payload_roots(repo)


def test_a_manifest_listing_no_sources_cannot_pass(tmp_path: Path) -> None:
    market: dict[str, Any] = {"name": "fixture", "plugins": []}
    repo = _fixture_repo(tmp_path, claude=market)
    with pytest.raises(publish.PublishCheckError, match="payload is unknown"):
        publish.payload_roots(repo)


def test_checkout_root_walks_up_to_the_git_directory(tmp_path: Path) -> None:
    repo = _both(tmp_path)
    nested = repo / "plugins" / "core" / "skills"
    assert publish.checkout_root(nested) == repo.resolve()


def test_checkout_root_outside_a_checkout_raises(tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    with pytest.raises(publish.PublishCheckError, match="not inside a git checkout"):
        publish.checkout_root(outside)


# --- version drift: the payload moved, the version string did not ----------------------
#
# Kit content moved from 906622e to 42dc8fb under one unchanged version string, the
# plugin manager answered "already at latest", and a consumer refreshed all five plugin
# caches by hand. Every test here drives real git in a throwaway repo.

_DRIFT = "payload changed since its version was set"
_DEMO_SKILL = "plugins/demo/skills/x/SKILL.md"
_DEMO_MANIFESTS = tuple(f"plugins/demo/{host}" for host in _HOST_MANIFESTS)


def _rev(repo: Path) -> str:
    completed = subprocess.run(
        ("git", "rev-parse", "HEAD"), cwd=repo, capture_output=True, check=True
    )
    return completed.stdout.decode("ascii").strip()


def _commit_all(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _rev(repo)


def _stamped_repo(tmp_path: Path) -> tuple[Path, str]:
    """One pack, `./plugins/demo`, both host manifests at `_STAMP`, in one commit."""
    repo = tmp_path / "stamped"
    market = {
        "name": "fixture",
        "plugins": [{"name": "demo", "source": "./plugins/demo"}],
    }
    _write(repo / ".claude-plugin" / "marketplace.json", json.dumps(market))
    _write_manifests(repo / "plugins" / "demo", _STAMP)
    _write(repo / _DEMO_SKILL, "# x\n")
    _write(repo / "README.md", "fixture\n")
    _git(repo, "init", "-q")
    return repo, _commit_all(repo, "stamp")


def _edit_skill(repo: Path) -> None:
    _write(repo / _DEMO_SKILL, "# x, edited\n")


def _demo_drift(repo: Path) -> "publish.VersionDrift":
    (record,) = publish.check(repo).drift
    assert record.pack == "plugins/demo"
    return record


def test_a_payload_change_under_an_unchanged_version_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, stamped = _stamped_repo(tmp_path)
    _edit_skill(repo)
    _commit_all(repo, "edit the skill, keep the version")

    record = _demo_drift(repo)
    assert record.version == _STAMP
    assert record.set_at == (stamped,)
    assert record.paths == (_DEMO_SKILL,)

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert f"BLOCKED {_DRIFT} (1)" in out
    assert f"- {_DEMO_SKILL}" in out
    assert "restamp both host manifests" in out
    assert out.count("to clear it:") == 1, "the tree is clean; only the drift blocks"


def test_restamping_both_host_manifests_clears_the_drift(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control for the test above: the same edit, then the remedy it prints."""
    repo, _ = _stamped_repo(tmp_path)
    _edit_skill(repo)
    _commit_all(repo, "edit the skill")
    _write_manifests(repo / "plugins" / "demo", _RESTAMP)
    restamped = _commit_all(repo, "restamp both host manifests")

    record = _demo_drift(repo)
    assert record.set_at == (restamped,)
    assert record.paths == ()

    assert main(["publish-check", "--repo", str(repo)]) == 0
    out = capsys.readouterr().out
    assert f"ok      {_DRIFT} (0)" in out
    assert "PUBLISH CHECK PASSED" in out


def test_restamping_one_host_manifest_still_blocks(tmp_path: Path) -> None:
    """Each host reads its own manifest, so a half restamp leaves the other host stale."""
    repo, stamped = _stamped_repo(tmp_path)
    _edit_skill(repo)
    _commit_all(repo, "edit the skill")
    _write_manifests(repo / "plugins" / "demo", _RESTAMP, _HOST_MANIFESTS[0])
    restamped = _commit_all(repo, "restamp the Claude manifest only")

    record = _demo_drift(repo)
    assert set(record.set_at) == {restamped, stamped}
    assert record.paths == (_DEMO_SKILL,)


def test_a_shallow_clone_cannot_measure_the_version_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The commit that set a version can sit below the cut, so a shallow clone is exit 2.

    CI's checkout is shallow unless told otherwise; `fetch-depth: 0` in ci.yaml is what
    keeps its publish-check step measurable.
    """
    repo, _ = _stamped_repo(tmp_path)
    _edit_skill(repo)
    _commit_all(repo, "a second commit, so depth 1 really cuts something")
    clone = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth", "1", repo.as_uri(), str(clone))
    probe = subprocess.run(
        ("git", "rev-parse", "--is-shallow-repository"),
        cwd=clone,
        capture_output=True,
        check=True,
    )
    assert probe.stdout.strip() == b"true", "fixture precondition: the clone is shallow"

    with pytest.raises(publish.PublishCheckError, match="this clone is shallow"):
        publish.check(clone)
    assert main(["publish-check", "--repo", str(clone)]) == 2
    assert "this clone is shallow" in capsys.readouterr().out


def test_a_git_too_old_to_answer_the_shallow_question_cannot_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before git 2.15, `rev-parse` echoes an option it does not know and exits 0.

    `subprocess.run` is replaced to prove the guard bites: no git that old is at hand,
    and only that one question is answered falsely -- every other call runs real git.
    """
    repo, _ = _stamped_repo(tmp_path)
    real_run = subprocess.run

    # The keywords `publish._git` passes, spelled out so the real call stays typed.
    def old_git(
        argv: tuple[str, ...],
        *,
        cwd: Path,
        input: bytes | None,
        capture_output: bool,
        env: dict[str, str],
        timeout: float,
        check: bool,
    ) -> subprocess.CompletedProcess[bytes]:
        if argv[-2:] == ("rev-parse", "--is-shallow-repository"):
            # The echo, minus its newline: the guard strips the answer either way.
            return subprocess.CompletedProcess(argv, 0, b"--is-shallow-repository", b"")
        return real_run(
            argv,
            cwd=cwd,
            input=input,
            capture_output=capture_output,
            env=env,
            timeout=timeout,
            check=check,
        )

    monkeypatch.setattr(subprocess, "run", old_git)
    with pytest.raises(publish.PublishCheckError, match="git 2.15 or newer"):
        publish.check(repo)


def test_an_uncommitted_restamp_is_not_drift(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A new version that is in no commit yet is the remedy in progress, not drift.

    The run still blocks: the restamped manifests are a dirty tree, and that probe says
    so. The drift probe has nothing to add until they are committed.
    """
    repo, _ = _stamped_repo(tmp_path)
    _edit_skill(repo)
    _commit_all(repo, "edit the skill")
    _write_manifests(repo / "plugins" / "demo", _RESTAMP)

    record = _demo_drift(repo)
    assert record.version == _RESTAMP
    assert record.set_at == ()
    assert record.paths == ()

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "working tree (2)" in out
    assert f"ok      {_DRIFT} (0)" in out


def test_an_uncommitted_payload_edit_is_drift_too(tmp_path: Path) -> None:
    """The install gate: `plugin install` copies the working tree, committed or not."""
    repo, stamped = _stamped_repo(tmp_path)
    _edit_skill(repo)

    record = _demo_drift(repo)
    assert record.set_at == (stamped,)
    assert record.paths == (_DEMO_SKILL,)


def test_only_the_pack_that_changed_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Measured per pack: python never changed, so it stays ok while core blocks."""
    repo = _both(tmp_path)
    _write(repo / "plugins" / "core" / "skills" / "demo" / "SKILL.md", "# edited\n")
    _commit_all(repo, "edit core only")

    drift = {record.pack: record for record in publish.check(repo).drift}
    assert set(drift) == {"plugins/core", "plugins/python"}
    assert drift["plugins/core"].paths == ("plugins/core/skills/demo/SKILL.md",)
    assert drift["plugins/python"].paths == ()

    assert main(["publish-check", "--repo", str(repo)]) == 1
    assert f"BLOCKED {_DRIFT} (1)" in capsys.readouterr().out


def test_a_manifest_edit_that_keeps_the_version_does_not_move_the_stamp(
    tmp_path: Path,
) -> None:
    """The version was set where it CHANGED, not at the newest commit touching a manifest.

    The skill edit rides in the same commit as a description added to both manifests.
    Measured from that commit both edits would vanish; measured from the stamp they block.
    """
    repo, stamped = _stamped_repo(tmp_path)
    _write_manifests(repo / "plugins" / "demo", _STAMP, description="now described")
    _edit_skill(repo)
    _commit_all(repo, "describe the pack and edit the skill, keep the version")

    record = _demo_drift(repo)
    assert record.set_at == (stamped,)
    assert record.paths == (*_DEMO_MANIFESTS, _DEMO_SKILL)


@pytest.mark.parametrize("host", _HOST_MANIFESTS)
@pytest.mark.parametrize(
    ("field", "before", "after"),
    [
        pytest.param(
            "hooks",
            {"Stop": [{"hooks": [{"type": "command", "command": "demo-check"}]}]},
            {"Stop": [{"hooks": [{"type": "command", "command": "demo-check -q"}]}]},
            id="hook-registration",
        ),
        pytest.param(
            "mcpServers",
            {"demo": {"command": "demo-server", "args": ["serve"]}},
            {"demo": {"command": "demo-server", "args": ["serve", "--stdio"]}},
            id="server-entry",
        ),
        pytest.param(
            "description", "Does one thing.", "Does two things.", id="description"
        ),
        # Only the pack's own version is left out: this one is a field like any other.
        pytest.param(
            "dependencies",
            [{"name": "other", "version": "^1.0.0"}],
            [{"name": "other", "version": "^2.0.0"}],
            id="version-of-a-dependency",
        ),
        # Python calls these two equal, and a host reading the JSON need not.
        pytest.param("strict", True, 1, id="true-to-1"),
    ],
)
def test_a_change_only_in_a_host_manifest_blocks(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    host: str,
    field: str,
    before: object,
    after: object,
) -> None:
    """A host reads its hooks, servers and description out of the manifest itself.

    So an edit there ships like any payload file, and under an unchanged version it
    reaches no installed copy.
    """
    repo, _ = _stamped_repo(tmp_path)
    pack = repo / "plugins" / "demo"
    _write_manifests(pack, _RESTAMP, **{field: before})
    stamped = _commit_all(repo, "stamp with the field in place")
    assert _demo_drift(repo).paths == (), "precondition: nothing changed yet"

    _write_manifests(pack, _RESTAMP, host, **{field: after})
    _commit_all(repo, "change the field in one manifest, keep the version")

    record = _demo_drift(repo)
    assert record.set_at == (stamped,)
    assert record.paths == (f"plugins/demo/{host}",)

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert f"BLOCKED {_DRIFT} (1)" in out
    assert f"- plugins/demo/{host}" in out

    _write_manifests(pack, _RESTAMP, host, **{field: before})
    _commit_all(repo, "take the change back")
    assert _demo_drift(repo).paths == ()


@pytest.mark.parametrize(
    "restamped",
    [_HOST_MANIFESTS, _HOST_MANIFESTS[:1], _HOST_MANIFESTS[1:]],
    ids=["both", "claude-only", "codex-only"],
)
def test_a_manifest_whose_version_alone_changed_is_not_drift(
    tmp_path: Path, restamped: tuple[str, ...]
) -> None:
    """The control for the test above: a restamp is a change to exactly these files."""
    repo, _ = _stamped_repo(tmp_path)
    _write_manifests(repo / "plugins" / "demo", _RESTAMP, *restamped)
    _commit_all(repo, "restamp, change nothing else")

    assert _demo_drift(repo).paths == ()
    assert main(["publish-check", "--repo", str(repo)]) == 0


def test_a_reformatted_manifest_is_not_drift(tmp_path: Path) -> None:
    """The fields are compared, not the bytes: no host reads indentation or key order.

    The two manifests differ here, as a real pack's do, so each must meet its own history.
    """
    repo, _ = _stamped_repo(tmp_path)
    for host in _HOST_MANIFESTS:
        _write_manifests(repo / "plugins" / "demo", _RESTAMP, host, description=host)
    _commit_all(repo, "restamp, with a description of its own in each manifest")
    for path in _DEMO_MANIFESTS:
        fields = json.loads((repo / path).read_text(encoding="utf-8"))
        _write(repo / path, json.dumps(dict(reversed(fields.items()))))
    _commit_all(repo, "reformat both manifests, keep every value")

    assert _demo_drift(repo).paths == ()


def test_a_host_manifest_is_held_to_its_own_version_only(tmp_path: Path) -> None:
    """Codex keeps its version here, and never reads the manifest that Claude reads.

    The edited manifest carries a new version, so every copy that reads it is updated.
    """
    repo, _ = _stamped_repo(tmp_path)
    _write_manifests(
        repo / "plugins" / "demo", _RESTAMP, _HOST_MANIFESTS[0], description="New."
    )
    _commit_all(repo, "describe and restamp the Claude manifest only")

    assert _demo_drift(repo).paths == ()


def _drop_manifest(tmp_path: Path, host: str, *, late: bool) -> tuple[Path, str]:
    """A repo whose newest commit deletes one host manifest and nothing else.

    `late`: the deleted one joined the pack after the other one's version was set, so no
    commit that set that version holds it. Returns the commit that set it, too.
    """
    repo, stamped = _stamped_repo(tmp_path)
    pack = repo / "plugins" / "demo"
    if late:
        (left,) = (other for other in _HOST_MANIFESTS if other != host)
        (pack / host).unlink()
        _write_manifests(pack, _MID_STAMP, left)
        stamped = _commit_all(repo, "a pack with one host manifest")
        _write_manifests(pack, _MID_STAMP, host)
        _commit_all(repo, "add the second one at the same version")
        assert _demo_drift(repo).paths == (), "precondition: this state can be pushed"
    (pack / host).unlink()
    _commit_all(repo, "drop one host manifest, keep the version in the other")
    return repo, stamped


_WHEN_ADDED = pytest.mark.parametrize(
    "late", [False, True], ids=["added-with-the-version", "added-later"]
)


@_WHEN_ADDED
@pytest.mark.parametrize("host", _HOST_MANIFESTS)
def test_a_deleted_host_manifest_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], host: str, late: bool
) -> None:
    """It takes a host's hooks, servers and description out of the payload with it.

    It has no version of its own left, so it is held to the one in the manifest that
    stays: a copy installed at any commit that carried both must hear of the change.
    """
    repo, stamped = _drop_manifest(tmp_path, host, late=late)

    record = _demo_drift(repo)
    assert record.set_at == (stamped,)
    assert record.paths == (f"plugins/demo/{host}",)

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert f"BLOCKED {_DRIFT} (1)" in out
    assert f"- plugins/demo/{host}" in out
    assert "restamp the one that is left" in out


def test_deleting_a_manifest_without_a_version_blocks_too(
    tmp_path: Path,
) -> None:
    """Such a manifest cannot be measured, and deleting it is not the way past that."""
    repo, _ = _stamped_repo(tmp_path)
    broken = _DEMO_MANIFESTS[1]
    _write_manifests(repo / "plugins" / "demo", _RESTAMP, _HOST_MANIFESTS[0])
    _write(repo / broken, '{"name": "demo"}')
    stamped = _commit_all(repo, "stamp one manifest, the other has no version")
    with pytest.raises(publish.PublishCheckError, match="no readable `version`"):
        publish.check(repo)
    (repo / broken).unlink()
    _commit_all(repo, "drop it")

    record = _demo_drift(repo)
    assert record.set_at == (stamped,)
    assert record.paths == (broken,)


@_WHEN_ADDED
@pytest.mark.parametrize("host", _HOST_MANIFESTS)
@pytest.mark.parametrize("remedy", ["restore", "restamp-the-one-left"])
def test_either_remedy_for_a_deleted_host_manifest_clears_it(
    tmp_path: Path, host: str, remedy: str, late: bool
) -> None:
    """The control for the test above: a pack may keep one manifest, once restamped."""
    repo, _ = _drop_manifest(tmp_path, host, late=late)
    (left,) = (other for other in _HOST_MANIFESTS if other != host)
    pack = repo / "plugins" / "demo"
    if remedy == "restore":
        _write_manifests(pack, _MID_STAMP if late else _STAMP, host)
    else:
        _write_manifests(pack, _RESTAMP, left)
    _commit_all(repo, remedy)

    assert _demo_drift(repo).paths == ()
    assert main(["publish-check", "--repo", str(repo)]) == 0


def test_a_reused_version_string_is_measured_from_every_time_it_was_set(
    tmp_path: Path,
) -> None:
    """Stamp, then edit and restamp, then back to the first stamp: a reverted restamp.

    A copy installed at the first stamp holds the unedited skill and manifests and is
    told it is current, so the drift is measured from every commit that set the string,
    not only from the newest run of it.
    """
    repo, stamped = _stamped_repo(tmp_path)
    _edit_skill(repo)
    _write_manifests(repo / "plugins" / "demo", _RESTAMP, description="New.")
    _commit_all(repo, "edit and restamp")
    _write_manifests(repo / "plugins" / "demo", _STAMP, description="New.")
    reverted = _commit_all(repo, "back to the first stamp")

    record = _demo_drift(repo)
    assert set(record.set_at) == {reverted, stamped}
    assert record.paths == (*_DEMO_MANIFESTS, _DEMO_SKILL)


@pytest.mark.parametrize("merged_on", ["main", "feature"])
def test_a_version_set_on_two_branches_is_measured_from_both(
    tmp_path: Path, merged_on: str
) -> None:
    """Two branches each set one version string, and the merge keeps the feature's text.

    A copy installed from main before the merge holds main's description and no skill edit,
    and is told it is current. By default git's log leaves out the side of a merge that the
    result does not equal, which is main's here, on whichever branch the merge is made.
    """
    repo, _ = _stamped_repo(tmp_path)
    pack = repo / "plugins" / "demo"
    _git(repo, "checkout", "-q", "-B", "main")
    _git(repo, "checkout", "-q", "-b", "feature")
    _write_manifests(pack, _RESTAMP, description="The feature's.")
    _edit_skill(repo)
    on_feature = _commit_all(repo, "edit and stamp on the feature branch")
    _git(repo, "checkout", "-q", "main")
    _write_manifests(pack, _RESTAMP, description="Main's.")
    on_main = _commit_all(repo, "the same stamp on main, other text")

    _git(repo, "checkout", "-q", merged_on)
    other, keep = ("feature", "theirs") if merged_on == "main" else ("main", "ours")
    _git(repo, "merge", "-q", "-X", keep, "-m", "merge", other)

    record = _demo_drift(repo)
    assert set(record.set_at) == {on_feature, on_main}
    assert record.paths == (*_DEMO_MANIFESTS, _DEMO_SKILL)


def test_a_merge_that_brings_a_restamp_in_did_not_set_it(tmp_path: Path) -> None:
    """The control for the test above: one branch set the version, so one commit did."""
    repo, _ = _stamped_repo(tmp_path)
    _git(repo, "checkout", "-q", "-B", "main")
    _git(repo, "checkout", "-q", "-b", "feature")
    _write_manifests(repo / "plugins" / "demo", _RESTAMP, description="New.")
    _edit_skill(repo)
    on_feature = _commit_all(repo, "edit and restamp on the feature branch")
    _git(repo, "checkout", "-q", "main")
    _write(repo / "README.md", "main moved on\n")
    _commit_all(repo, "a change outside the pack")
    _git(repo, "merge", "-q", "-m", "merge", "feature")

    record = _demo_drift(repo)
    assert record.set_at == (on_feature,)
    assert record.paths == ()


def test_a_pack_with_no_host_manifest_cannot_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No version string to hold the payload to is cannot-measure, never a pass."""
    repo, _ = _stamped_repo(tmp_path)
    for host in _HOST_MANIFESTS:
        (repo / "plugins" / "demo" / host).unlink()
    _commit_all(repo, "drop both host manifests")

    with pytest.raises(publish.PublishCheckError, match="no host manifest"):
        publish.check(repo)
    assert main(["publish-check", "--repo", str(repo)]) == 2
    assert "error:" in capsys.readouterr().out


def test_a_long_drift_list_is_capped_and_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The count above the list is what blocks; the list itself stops at a screenful."""
    repo, _ = _stamped_repo(tmp_path)
    for index in range(30):
        _write(
            repo / "plugins" / "demo" / "skills" / f"s{index:02d}" / "SKILL.md", "s\n"
        )
    _commit_all(repo, "thirty new skills, no restamp")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert f"BLOCKED {_DRIFT} (30)" in out
    assert out.count("           - plugins/demo/skills/") == 25
    assert "... and 5 more" in out


def test_a_whole_repository_payload_reads_the_root_manifests(tmp_path: Path) -> None:
    """A `./` source ships the whole repository, so its version lives at the root."""
    repo = tmp_path / "whole"
    market = {"name": "fixture", "plugins": [{"name": "whole", "source": "./"}]}
    _write(repo / ".claude-plugin" / "marketplace.json", json.dumps(market))
    _write_manifests(repo, _STAMP)
    _write(repo / "README.md", "fixture\n")
    _git(repo, "init", "-q")
    stamped = _commit_all(repo, "stamp")
    _write(repo / "README.md", "edited\n")
    _commit_all(repo, "edit the README, keep the version")

    (record,) = publish.check(repo).drift
    assert record.pack == "."
    assert record.set_at == (stamped,)
    assert record.paths == ("README.md",)


def _kit_below_the_top(tmp_path: Path) -> tuple[Path, str]:
    """`_stamped_repo` as a folder of a repository around it, which tracks all of it. The kit's
    own git folder is moved to `apart.git`, so only a `GIT_DIR` leads to it."""
    top = tmp_path / "top"
    kit, _ = _stamped_repo(top)
    (kit / ".git").rename(tmp_path / "apart.git")
    _git(top, "init", "-q")
    return kit, _commit_all(top, "stamp")


@pytest.mark.parametrize("git_dir_set", [False, True])
def test_a_kit_below_the_top_of_its_repository_is_held_to_its_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_dir_set: bool
) -> None:
    """Git counts `<commit>:<path>` from the top of the repository, so no commit seemed to hold
    the manifests of a kit below it, and a changed pack passed under its old version. Each file
    is named from the kit's folder, a manifest and a skill alike. With `GIT_DIR` set to the
    kit's own git folder, the repository around the kit still answers."""
    kit, stamped = _kit_below_the_top(tmp_path)
    if git_dir_set:
        monkeypatch.setenv("GIT_DIR", str(tmp_path / "apart.git"))
    _edit_skill(kit)

    record = _demo_drift(kit)
    assert record.set_at == (stamped,)
    assert record.paths == (_DEMO_SKILL,)

    codex = _HOST_MANIFESTS[1]
    _write_manifests(kit / "plugins" / "demo", _STAMP, codex, description="described")
    assert _demo_drift(kit).paths == (f"plugins/demo/{codex}", _DEMO_SKILL)


def test_a_restamp_clears_a_kit_below_the_top_of_its_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The exit codes around the remedy: the committed edit blocks, and the restamp passes as a
    version that a commit holds, not as one in no commit yet."""
    kit, _ = _kit_below_the_top(tmp_path)
    _edit_skill(kit)
    _commit_all(kit, "edit the skill, keep the version")
    assert main(["publish-check", "--repo", str(kit)]) == 1
    assert f"BLOCKED {_DRIFT} (1)" in capsys.readouterr().out

    _write_manifests(kit / "plugins" / "demo", _RESTAMP)
    restamped = _commit_all(kit, "restamp both host manifests")
    assert _demo_drift(kit).set_at == (restamped,)
    assert main(["publish-check", "--repo", str(kit)]) == 0
    assert "in no commit yet" not in capsys.readouterr().out


# --- this repository -------------------------------------------------------------------


def test_this_checkout_is_measurable() -> None:
    """Pins the guard against the REAL layout -- but asserts nothing about cleanliness.

    Several sessions write this tree, and CI's own pytest run leaves `__pycache__` under
    `plugins/core/src/`, so both the working-tree and the ignored probe are legitimately
    non-empty here. What must hold is that the payload resolves from the manifests that
    actually ship and that the probes have something real to look at.
    """
    report = publish.check(_REPO_ROOT)

    assert report.payload == tuple(sorted(f"plugins/{pack}" for pack in PACKS))
    assert report.tracked > 50, (
        f"only {report.tracked} tracked file(s) under the payload -- the pathspec is "
        "probably wrong, which would make the untracked and ignored probes vacuous"
    )
    assert len(report.results) == 3
    assert {r.probe.label for r in report.results} == {
        "working tree",
        "untracked in the payload",
        "gitignored in the payload",
    }


def test_the_payload_matches_what_the_marketplaces_declare() -> None:
    """Derived, not written down: adding a pack must not need an edit here.

    `test_plugin.py` pins both manifests to `./plugins/<pack>` for every pack in `PACKS`;
    this asserts the guard reads that same set, so a pack added there comes under the
    guard by that fact alone.
    """
    assert publish.payload_roots(_REPO_ROOT) == tuple(
        sorted(f"plugins/{pack}" for pack in PACKS)
    )


def test_this_checkout_measures_every_pack_version() -> None:
    """The drift probe saw every real pack -- and, as above, nothing about the verdict.

    Run in a shallow clone this raises, and that is correct: the history it needs is not
    there. CI's checkout fetches the full history for this reason.
    """
    report = publish.check(_REPO_ROOT)
    assert tuple(record.pack for record in report.drift) == report.payload
    assert all(record.version for record in report.drift)


# --- decoding -------------------------------------------------------------------------
#
# The separators and the replacement character are built with `bytes([...])` and `chr()`
# rather than written as escapes. Not style: an earlier draft of this file was authored
# through a shell, which ate one level of backslash and put a real NUL into the source.
# These forms have no escape to lose.

_NUL = bytes([0])
_REPLACEMENT = chr(0xFFFD)


def test_a_mis_encoded_path_is_reported_not_fatal() -> None:
    """Decoding is `errors="replace"`, so an undecodable filename still blocks.

    The count is what blocks, and a lossy name still identifies the file. A guard that
    raised here would be a guard that fails open at exactly the wrong moment.
    """
    raw = b"a.md" + _NUL + bytes([0xFF, 0xFE]) + b".md" + _NUL
    assert publish._records(raw) == (  # pyright: ignore[reportPrivateUsage]
        "a.md",
        _REPLACEMENT * 2 + ".md",
    )
    assert publish._records(b"") == ()  # pyright: ignore[reportPrivateUsage]
    # Trailing and repeated separators must not become empty findings: one blank entry
    # would block a publish with a path nobody can act on.
    assert publish._records(_NUL * 3) == ()  # pyright: ignore[reportPrivateUsage]


def test_a_non_ascii_payload_filename_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """End to end, on the console this program has already been burned by twice."""
    repo = _both(tmp_path)
    _write(repo / "plugins" / "core" / "skills" / "demo" / "über.md", "wip\n")

    assert main(["publish-check", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "untracked in the payload (1)" in out
    # Printed through `ascii_safe`, so the name degrades rather than the run being lost.
    assert out.isascii()
