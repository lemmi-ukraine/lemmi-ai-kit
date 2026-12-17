"""The kit has one version, read from Core's own Claude Code manifest.

An install copies `plugins/core/` only, with no `pyproject.toml` and no installed package,
so the version a copy reports must come from a file inside that folder: Core's
`.claude-plugin/plugin.json`, which the tests of `test_plugin.py` hold equal to the Codex
manifest and, in its release part, to `pyproject.toml`. The string has the form
`<MAJOR>.<MINOR>.<PATCH>+codex.<YYYYMMDDHHMMSS>`; a copy that cannot read it reports
`0.0.0+unknown` and exits 0.

The release part may be ahead of the newest release tag (the state between the merge
that moves the number and the tag) and never behind it. The tags are read with the lookup
of `test_release_entries.py`, so the same command and the same "could not measure"
refusals hold here: git missing or failing, a shallow clone, no release tag.
"""

import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
from test_release_entries import _read_tags  # pyright: ignore[reportPrivateUsage]

import lemmi_ai_kit
from lemmi_ai_kit import usage_ledger

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CORE = _REPO_ROOT / "plugins" / "core"
_UNKNOWN = "0.0.0+unknown"
# Rule 1 of the version contract (.specs/kit-version-source/spec.md): release, then a UTC stamp.
_FORM = re.compile(r"(\d+)\.(\d+)\.(\d+)\+codex\.(\d{14})")
_RELEASE_TAG = re.compile(r"(\d+)\.(\d+)\.(\d+)")
# Nested past the JSON parser's limit on every Python measured: on some Pythons (3.14 and 3.15)
# that limit is the stack, and a text 100,000 levels deep reaches its end and fails with JSONDecodeError.
_TOO_DEEP = b"[" * 1_000_000


def _manifest_version(core: Path) -> str:
    data = json.loads((core / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    return str(data["version"])


def _payload(tmp_path: Path) -> Path:
    """Core's folder as an install lays it out, with only the parts the version needs:
    the package under `src/` and the manifest under `.claude-plugin/`. Nothing above or
    inside it holds a `pyproject.toml`."""
    copy = tmp_path / "cache" / "core"
    for part in ("src", ".claude-plugin"):
        shutil.copytree(
            _CORE / part, copy / part, ignore=shutil.ignore_patterns("__pycache__")
        )
    return copy


def _version_command(core: Path) -> "subprocess.CompletedProcess[str]":
    # -S leaves site-packages out, so the checkout's own installed package cannot answer
    # for the copy; -E ignores PYTHONPATH; -B writes no bytecode into the copy.
    return subprocess.run(
        [sys.executable, "-E", "-S", "-B", "-m", "lemmi_ai_kit", "--version"],
        cwd=core / "src",
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


# --- C-1: the copy names its own build (AC-01, AC-02, AC-03) --------------------------


def test_tc_01_a_payload_without_pyproject_reports_its_manifest_version(
    tmp_path: Path,
) -> None:
    core = _payload(tmp_path)
    assert not (core / "pyproject.toml").exists()
    done = _version_command(core)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split()[-1] == _manifest_version(_CORE), done.stdout


def test_tc_02_a_checkout_reports_the_same_version() -> None:
    assert lemmi_ai_kit.__version__ == _manifest_version(_CORE)


@pytest.mark.parametrize(
    "content",
    [
        None,
        b"{",
        b"\xff\xfe{}",
        b"[]",
        b"{}",
        b'{"version": 14}',
        b'{"version": ""}',
        _TOO_DEEP,
    ],
    ids=[
        "missing",
        "not-json",
        "not-utf8",
        "a-list",
        "no-version",
        "number",
        "empty",
        "nested-too-deep",
    ],
)
def test_tc_03_a_source_it_cannot_read_gives_unknown(
    tmp_path: Path, content: bytes | None
) -> None:
    core = _payload(tmp_path)
    manifest = core / ".claude-plugin" / "plugin.json"
    manifest.unlink()
    if content is not None:
        manifest.write_bytes(content)
        if content == _TOO_DEEP:
            # The case guards the read's RecursionError handler only while this Python's
            # parser refuses the text with that error.
            with pytest.raises(RecursionError):
                json.loads(content)
    done = _version_command(core)
    assert (done.returncode, done.stdout.split()[-1:]) == (0, [_UNKNOWN]), done


# --- C-2: the form readers compare (NFR-01) --------------------------------------------


def _has_the_contract_form(version: str) -> bool:
    """Rule 1's form, a stamp that is a real time, and short enough for the ledger."""
    found = _FORM.fullmatch(version)
    if found is None:
        return False
    try:
        datetime.strptime(found[4], "%Y%m%d%H%M%S")
    except ValueError:
        return False
    # The usage ledger's `kit` field takes a name of at most 64 characters.
    return usage_ledger._NAME_RE.fullmatch(version) is not None  # pyright: ignore[reportPrivateUsage]


def test_tc_04_cores_version_has_the_form_readers_compare() -> None:
    version = _manifest_version(_CORE)
    assert _has_the_contract_form(version), version
    assert len(version) <= 64


@pytest.mark.parametrize(
    "version",
    [
        "1.4.0",
        "1.4.0-codex.20261216101500",
        "1.4.0+codex.2026121610",
        "1.4.0+codex.20261316101500",
        # Rule 1's form with a real stamp, 70 characters: only the 64-character limit refuses it.
        f"{'1' * 45}.4.0+codex.20261216101500",
        _UNKNOWN,
    ],
    ids=["no-stamp", "dash", "short-stamp", "month-13", "too-long", "unknown"],
)
def test_tc_04_a_string_of_another_form_is_refused(version: str) -> None:
    assert not _has_the_contract_form(version)


# --- C-3: the number against the tags (AC-04) ------------------------------------------


def _release(version: str) -> tuple[int, int, int]:
    found = _RELEASE_TAG.fullmatch(version.partition("+")[0])
    assert found is not None, f"cannot read the release of {version!r}"
    return int(found[1]), int(found[2]), int(found[3])


def _newest_release_tag(tags: list[str], *, shallow: bool) -> str:
    """The highest `X.Y.Z` tag, compared as numbers; "could not measure" when none is read."""
    if shallow:
        raise ValueError(
            "could not measure: the clone is shallow, so the tags on older commits are "
            "missing; fetch them with `git fetch --unshallow --tags`"
        )
    releases = [tag for tag in tags if _RELEASE_TAG.fullmatch(tag)]
    if not releases:
        raise ValueError(
            f"could not measure: no `X.Y.Z` release tag among {tags}; fetch the tags "
            "with `git fetch --tags`"
        )
    return max(releases, key=_release)


def _behind_the_newest_tag(version: str, tags: list[str], *, shallow: bool) -> str:
    """Empty when the release part is not lower than the newest tag, else why it is."""
    newest = _newest_release_tag(tags, shallow=shallow)
    if _release(version) >= _release(newest):
        return ""
    return (
        f"Core's release {version.partition('+')[0]} is behind the release tag {newest}"
    )


def test_tc_05_the_release_number_is_not_behind_the_newest_tag() -> None:
    tags, shallow = _read_tags(_REPO_ROOT)
    behind = _behind_the_newest_tag(_manifest_version(_CORE), tags, shallow=shallow)
    assert not behind, (
        f"{behind}: move the number in pyproject.toml, uv.lock and every pack's two "
        "manifests (docs/working-on-the-kit.md, Versioning and releasing)"
    )


@pytest.mark.parametrize(
    ("version", "tags", "behind"),
    [
        ("0.2.0+codex.20261217002539", ["1.0.0", "1.3.0"], ("0.2.0", "1.3.0")),
        ("1.4.0+codex.20261216101500", ["1.10.0", "1.2.0"], ("1.4.0", "1.10.0")),
        ("1.4.0+codex.20261216101500", ["1.2.0", "1.3.0"], None),
        ("1.4.0+codex.20261216101500", ["1.3.0", "1.4.0", "backup/1.9.0"], None),
    ],
    ids=["behind", "compared-as-numbers", "ahead", "equal"],
)
def test_tc_06_a_number_behind_the_newest_tag_is_caught(
    version: str, tags: list[str], behind: tuple[str, str] | None
) -> None:
    expected = (
        f"Core's release {behind[0]} is behind the release tag {behind[1]}"
        if behind
        else ""
    )
    assert _behind_the_newest_tag(version, tags, shallow=False) == expected


@pytest.mark.parametrize(
    ("tags", "shallow"),
    [(["backup/1.4.0", "v0.1.0-preview.1"], False), ([], False), (["1.3.0"], True)],
    ids=["no-release-tag", "no-tag", "shallow-clone"],
)
def test_tc_06_no_release_tag_could_not_measure(tags: list[str], shallow: bool) -> None:
    with pytest.raises(ValueError, match="could not measure"):
        _behind_the_newest_tag("1.4.0+codex.20261216101500", tags, shallow=shallow)
