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

import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CHANGELOG = _REPO_ROOT / "CHANGELOG.md"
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


def test_every_version_tag_has_its_release_entry() -> None:
    tags, shallow = _read_tags(_REPO_ROOT)
    changelog = _CHANGELOG.read_text(encoding="utf-8")
    missing = _missing_release_entries(changelog, tags, shallow=shallow)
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
