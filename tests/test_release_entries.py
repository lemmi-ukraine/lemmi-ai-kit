"""Every version tag has its own `RELEASE` entry in CHANGELOG.md.

CHANGELOG.md says that releases are marked by git tags, each named in its own `RELEASE`
entry, and nothing checked it: by 2026-12-15 three of the kit's five version tags (1.0.0,
1.1.0 and 1.2.0) had none, so a reader of the changelog could not find where those
releases begin. This module reads the version tags git holds and fails on each tag that
has no heading line starting ``### RELEASE: `<tag>` `` (text after the closing backtick is
allowed, as the preview's " — first tagged preview").

**Which tags.** `git tag --list --merged HEAD '[0-9]*' 'v[0-9]*'`: the two patterns
`docs/working-on-the-kit.md` uses for release tags, so a `backup/` tag is never read, and
only tags whose commit is in the checked-out history, so a branch cut before a release is
not held to that release's entry.

**Cannot measure is never a pass.** Without git, in a shallow clone (which keeps only the
tags on its own commits), or with no version tag at all (a clone made with `--no-tags`),
the check fails with "could not measure" and says what to fetch. CI checks out the full
history with every tag.
"""

import importlib.util
import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_TAG_PATTERNS = ("[0-9]*", "v[0-9]*")
_RELEASE_HEADING = re.compile(r"^### RELEASE: `(?P<tag>[^`]+)`", re.MULTILINE)


def _git(root: Path, *args: str) -> str:
    git = shutil.which("git")
    if git is None:
        raise ValueError("could not measure: git is not on PATH")
    result = subprocess.run(
        [git, "-C", str(root), *args], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise ValueError(
            f"could not measure: `git {' '.join(args)}` exited {result.returncode}: "
            f"{result.stderr.strip()}"
        )
    return result.stdout


def _read_tags(root: Path) -> tuple[list[str], bool]:
    """The version tags merged into HEAD, and whether the clone is shallow."""
    shallow = _git(root, "rev-parse", "--is-shallow-repository").strip() == "true"
    tags = _git(root, "tag", "--list", "--merged", "HEAD", *_TAG_PATTERNS).split()
    return tags, shallow


def _missing_release_entries(
    changelog: str, tags: Sequence[str], *, shallow: bool
) -> list[str]:
    """Each tag with no `### RELEASE: `<tag>`` heading line, in the order given."""
    if shallow:
        raise ValueError(
            "could not measure: the clone is shallow, so the tags on older commits are "
            "missing; fetch them with `git fetch --unshallow --tags`"
        )
    if not tags:
        raise ValueError(
            "could not measure: git lists no version tag; fetch the tags with "
            "`git fetch --tags`"
        )
    entries = {heading["tag"] for heading in _RELEASE_HEADING.finditer(changelog)}
    return [tag for tag in tags if tag not in entries]


def _check(root: Path) -> tuple[list[str], list[str]]:
    """The version tags read at `root`, and those its CHANGELOG.md has no entry for."""
    tags, shallow = _read_tags(root)
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    return tags, _missing_release_entries(changelog, tags, shallow=shallow)


def test_every_version_tag_has_its_release_entry() -> None:
    tags, missing = _check(_REPO_ROOT)
    assert not missing, (
        f"CHANGELOG.md has no `### RELEASE: `<tag>`` heading for {missing} (read "
        f"{len(tags)} version tags: {tags}). Add each in its tag's dated section, in the "
        "shape of the other RELEASE entries"
    )


# Planted texts: the live pass above means something only if the matcher can fail.
_ENTRY = "### RELEASE: `1.1.0`\n- **What:** the release.\n"
_PREVIEW = "### RELEASE: `v0.1.0-preview.1` — first tagged preview\n"


@pytest.mark.parametrize(
    ("changelog", "tags", "missing"),
    [
        (_ENTRY, ("1.0.0", "1.1.0"), ["1.0.0"]),
        (_PREVIEW, ("v0.1.0-preview.1",), []),
        ("### RELEASE: `1.0.0-rc`\n", ("1.0.0",), ["1.0.0"]),
        ("The release `1.0.0` is tagged.\n", ("1.0.0",), ["1.0.0"]),
        ("## RELEASE: `1.0.0`\n", ("1.0.0",), ["1.0.0"]),
        ("Write ### RELEASE: `1.0.0` here.\n", ("1.0.0",), ["1.0.0"]),
    ],
    ids=[
        "one-missing",
        "text-after-the-tag",
        "a-longer-tag",
        "a-mention-in-prose",
        "the-wrong-heading-level",
        "a-heading-quoted-mid-line",
    ],
)
def test_the_matcher_reports_each_tag_without_its_own_heading(
    changelog: str, tags: tuple[str, ...], missing: list[str]
) -> None:
    assert _missing_release_entries(changelog, tags, shallow=False) == missing


@pytest.mark.parametrize(
    ("tags", "shallow"),
    [((), False), (("1.1.0",), True)],
    ids=["no-version-tag", "shallow-clone"],
)
def test_no_tag_or_a_shallow_clone_could_not_measure(
    tags: tuple[str, ...], shallow: bool
) -> None:
    with pytest.raises(ValueError, match="could not measure"):
        _missing_release_entries(_ENTRY, tags, shallow=shallow)


# The git side: the tags read, a shallow clone seen as one, and the repository root.
@pytest.fixture
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty global git config for the git-side tests, and their process stripped of
    every `GIT_*` variable, so `_read_tags` reads the repository it is given: a git hook
    sets `GIT_DIR`, and `git -C` does not override it. What it shuts out is planted
    first, so the isolation is seen to work: a global config whose `core.hooksPath`
    refuses every commit, and a `GIT_DIR` that names no repository."""
    hooks = tmp_path / "refusing-hooks"
    hooks.mkdir()
    hook = hooks / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text(
        f"[core]\n\thooksPath = {hooks.as_posix()}\n", encoding="utf-8", newline="\n"
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "not-a-repository"))
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    config = tmp_path / "empty-gitconfig"
    config.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return config


def _fixture_git(root: Path, *args: str, config: Path) -> str:
    """Run git to build a fixture, never through `_git`, so a mutant of `_git` cannot
    write in the kit's own repository; for the same reason every `GIT_*` variable is
    dropped (a git hook sets `GIT_DIR`). The global config is the empty file `config`
    and the system config is not read, so a user's `core.hooksPath` or signing rule
    cannot refuse the fixture's commits."""
    env = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    env.update(GIT_CONFIG_GLOBAL=str(config), GIT_CONFIG_NOSYSTEM="1")
    result = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _tagged_repository(tmp_path: Path, config: Path) -> Path:
    """Two commits on HEAD: `v0.9.0` on the first, `1.0.0` and `backup/1.0.0` on the
    second; `1.1.0` sits on a third commit that HEAD does not hold. Its CHANGELOG.md
    has no `RELEASE` entry."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _fixture_git(origin, "init", "-q", config=config)
    _fixture_git(origin, "config", "user.name", "fixture", config=config)
    _fixture_git(
        origin, "config", "user.email", "fixture@example.invalid", config=config
    )
    for number, tags in enumerate((("v0.9.0",), ("1.0.0", "backup/1.0.0"))):
        (origin / "CHANGELOG.md").write_text(
            f"# {number}\n", encoding="utf-8", newline="\n"
        )
        _fixture_git(origin, "add", "--", "CHANGELOG.md", config=config)
        _fixture_git(
            origin,
            "commit",
            "-q",
            "-m",
            f"commit {number}",
            "--",
            "CHANGELOG.md",
            config=config,
        )
        for tag in tags:
            _fixture_git(origin, "tag", tag, config=config)
    tree = _fixture_git(origin, "rev-parse", "HEAD^{tree}", config=config)
    ahead = _fixture_git(
        origin, "commit-tree", tree, "-p", "HEAD", "-m", "not on HEAD", config=config
    )
    _fixture_git(origin, "tag", "1.1.0", ahead, config=config)
    return origin


def test_the_tags_read_are_the_version_tags_head_holds(
    tmp_path: Path, isolated_git: Path
) -> None:
    origin = _tagged_repository(tmp_path, isolated_git)
    tags, shallow = _read_tags(origin)
    assert (sorted(tags), shallow) == (["1.0.0", "v0.9.0"], False)
    _fixture_git(
        tmp_path,
        "clone",
        "-q",
        "--depth",
        "1",
        origin.as_uri(),
        "shallow",
        config=isolated_git,
    )
    assert _read_tags(tmp_path / "shallow")[1] is True


@pytest.mark.parametrize(
    ("flags", "reason"),
    [
        (("--depth", "1"), "the clone is shallow"),
        (("--no-tags",), "git lists no version tag"),
    ],
    ids=["shallow-clone", "clone-without-tags"],
)
def test_a_shallow_or_tagless_clone_could_not_measure(
    tmp_path: Path, isolated_git: Path, flags: tuple[str, ...], reason: str
) -> None:
    origin = _tagged_repository(tmp_path, isolated_git)
    _fixture_git(
        tmp_path, "clone", "-q", *flags, origin.as_uri(), "clone", config=isolated_git
    )
    with pytest.raises(ValueError, match=f"could not measure: {reason}"):
        _check(tmp_path / "clone")


def test_the_repository_root_does_not_depend_on_the_working_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The working folder is process state the module could read by mistake: set it.
    monkeypatch.chdir(tmp_path)
    spec = importlib.util.spec_from_file_location("release_entries_elsewhere", __file__)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root: object = module.__dict__["_REPO_ROOT"]
    assert isinstance(root, Path)
    assert (root / "tests" / Path(__file__).name).is_file()
    assert (root / "tests" / Path(__file__).name).samefile(__file__)
