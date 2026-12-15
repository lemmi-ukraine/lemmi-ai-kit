"""No shipped file tells a session to append to the legacy learnings buffer.

learnings-storage-and-sharing#TC-117 (that spec's R-03 and UC-04 step 2). Lessons go to the
learnings store, one file per task under `.ai/learnings/`, whose path the `learnings-file`
subcommand prints; the legacy buffer `.ai/learnings.md` only drains. A shipped line that still
sends a lesson to the buffer puts it where two sessions write one file again.

The scan reads every file git tracks under `plugins/`, and the kit's own AGENTS.md, by surface: it
fails on what any one file holds, whatever the file is about. A line fails when it names the
legacy buffer's path and holds a word of the `append` family. The detector is
`checks.legacy_buffer_append_lines`, the one `lint learnings` uses for its note on a project's
AGENTS.md (TC-116), imported rather than copied, so the note and this scan cannot disagree. A file
with a NUL byte in its first 8,000 bytes is binary, as git judges one, and is counted and left out:
no session reads an instruction there. A file that is not binary and not UTF-8 fails the scan; it
is never skipped.

The scan is fired first at a planted repository: the AGENTS.md template's checklist line 2 at the
spec's commit `923267c` (line 106), which tells a session to append to the buffer, is found, and
its "Learnings system" bullet (line 111), which names the buffer and asks for no append, is not.

Limits. The detector reads one line at a time, as the lint's note does. A sentence that puts the
path on one line and the append word on the next is not found; a line that names the buffer as
legacy beside a word such as `append-only` is found, so the kit's lines keep the two apart.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from lemmi_ai_kit import checks

pytestmark = pytest.mark.whole_surface

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SURFACE = ("plugins", "AGENTS.md")
# Where git looks for a NUL byte when it decides that a file is binary.
_BINARY_PROBE_BYTES = 8000

# The kit's AGENTS.md template at 923267c, lines 106 and 111, copied as literal text. Line 106 tells
# a session to append to the legacy buffer; line 111 names it and tells no one to append.
_TEMPLATE_106 = (
    "2. **Learnings extraction** (all tasks) — Extract project-level findings and append "
    "to `.ai/learnings.md`. See the `task-learnings` skill."
)
_TEMPLATE_111 = (
    "- `.ai/learnings.md` is a **lean intake buffer**, not the knowledge store. Before a task, "
    "draw on: the always-loaded `AGENTS.md` rules; the relevant skills (plugin or "
    "project-local); and — **when working in a subsystem, that subsystem's code-adjacent "
    "module/feature `README.md`**, where its specific conventions and gotchas live. Skim "
    "`.ai/learnings.md` itself only for not-yet-promoted intake entries."
)


@dataclass(frozen=True)
class Scan:
    """What one scan of a surface found, and how much of it was read."""

    findings: tuple[str, ...]
    text_files: int
    binary_files: int


def _git(root: Path, *args: str) -> bytes:
    try:
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, check=False
        )
    except OSError as error:
        pytest.fail(
            f"git could not run, so the tracked files cannot be listed: {error}"
        )
    if done.returncode != 0:
        pytest.fail(
            f"`git {' '.join(args)}` exited {done.returncode}, so the tracked files cannot be "
            f"listed: {done.stderr.decode('utf-8', 'replace').strip()}"
        )
    return done.stdout


def _tracked(root: Path) -> list[str]:
    """The files git tracks under the surface's paths at `root` that exist on disk."""
    listed = _git(root, "ls-files", "-z", "--", *_SURFACE).decode("utf-8").split("\0")
    return sorted(path for path in listed if path and (root / path).is_file())


def _scan(root: Path) -> Scan:
    """Every line of the surface's tracked files that sends a lesson to the legacy buffer, as
    `<path>:<line>: <text>`."""
    findings: list[str] = []
    text_files = binary_files = 0
    for relative in _tracked(root):
        data = (root / relative).read_bytes()
        if b"\0" in data[:_BINARY_PROBE_BYTES]:
            binary_files += 1
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            findings.append(
                f"{relative}: not binary and not UTF-8, so not read ({error})"
            )
            continue
        text_files += 1
        lines = checks.newline_lines(text)
        findings.extend(
            f"{relative}:{number}: {lines[number - 1].strip()}"
            for number in checks.legacy_buffer_append_lines(text)
        )
    return Scan(tuple(findings), text_files, binary_files)


def _planted_repository(root: Path) -> Path:
    """A repository whose surface holds the template's two lines, a binary file and a file
    git does not track; only the tracked files are added to its index."""
    skill = root / "plugins" / "pack" / "skills" / "planted" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes(f"# Planted\n\n{_TEMPLATE_106}\n\n{_TEMPLATE_111}\n".encode())
    (root / "AGENTS.md").write_bytes(f"# AGENTS.md\n{_TEMPLATE_111}\n".encode())
    binary = root / "plugins" / "pack" / "vendor" / "tool"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"\x7fELF\0\0" + _TEMPLATE_106.encode())
    _git(root, "init", "-q")
    _git(root, "add", "--", "plugins", "AGENTS.md")
    # Written after the index was filled: a draft in a working checkout is no shipped file.
    (root / "plugins" / "pack" / "draft.md").write_bytes(f"{_TEMPLATE_106}\n".encode())
    return root


def test_the_scan_finds_the_planted_append_line_and_not_the_planted_mention(
    tmp_path: Path,
) -> None:
    root = _planted_repository(tmp_path)

    scan = _scan(root)

    assert scan.findings == (
        f"plugins/pack/skills/planted/SKILL.md:3: {_TEMPLATE_106}",
    )
    assert (scan.text_files, scan.binary_files) == (2, 1)
    # The detector itself, on the two lines alone: line 106's text is found, line 111's is not.
    assert checks.legacy_buffer_append_lines(f"{_TEMPLATE_106}\n{_TEMPLATE_111}") == [1]


def test_a_tracked_file_that_is_neither_binary_nor_utf8_fails_the_scan(
    tmp_path: Path,
) -> None:
    root = _planted_repository(tmp_path)
    latin = root / "plugins" / "pack" / "latin.md"
    latin.write_bytes("café\n".encode("latin-1"))
    _git(root, "add", "--", str(latin.relative_to(root)))

    scan = _scan(root)

    assert [line.split(":", 1)[0] for line in scan.findings] == [
        "plugins/pack/latin.md",
        "plugins/pack/skills/planted/SKILL.md",
    ]
    assert "not binary and not UTF-8" in scan.findings[0]


def test_no_tracked_file_under_plugins_tells_a_session_to_append_to_the_legacy_buffer() -> (
    None
):
    scan = _scan(_REPO_ROOT)

    print(
        f"scanned {scan.text_files} text file(s) under plugins/ and AGENTS.md, "
        f"left out {scan.binary_files} binary file(s)"
    )
    assert scan.text_files > 0, "the scan read no file, so it proves nothing"
    assert scan.findings == (), "\n".join(
        [
            "these lines send a lesson to the legacy buffer; name the store instead, the file "
            "`learnings-file` prints:",
            *scan.findings,
        ]
    )
