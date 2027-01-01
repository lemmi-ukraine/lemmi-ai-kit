"""The `lint` and `audit-skills` subcommands: behaviour, exit codes, and portability.

Both subcommands are a **published API** the moment a skill or a CI job scripts against
them, so this file pins three things deliberately, not incidentally:

**The flag and exit-code surface.** Removing or renaming any of it later is a breaking
change with no telemetry to size the impact, so the tests name the contract explicitly:
`lint` exits 0 clean / 1 on findings / 2 on misuse or, under `--resolve-anchors`, when git
cannot answer; `audit-skills` exits 0 unless `--fail-on` says otherwise.

**Cross-platform behaviour.** The originals only ever ran on one platform. A BOM, CRLF
line endings, a case-insensitive filesystem and a legacy code-page console are all
first-class cases here, because they are what an adopter on a different machine actually
hits.

**The vocabularies, against the skills that teach them.** A taxonomy documented in a
SKILL.md and re-typed into Python is two copies of one fact. The pinning tests below fail
in both directions, which is the whole point: a refresh that adds a category the lint
rejects would otherwise turn every conforming entry into a false positive.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from typing import NoReturn

import pytest
from test_clone_facts import closed
from test_content_safety import (
    _INTERNAL_IDS,  # pyright: ignore[reportPrivateUsage]
)
from upstream_sync import (
    ENV_VAR,
    SyncRecordError,
    UpstreamUnavailable,
    load_sync_record,
    read_upstream_file,
    resolve_upstream,
)

import lemmi_ai_kit.manifest as manifest_module
from lemmi_ai_kit import checks, scaffold
from lemmi_ai_kit.cli import (
    _build_parser,  # pyright: ignore[reportPrivateUsage]
    main,
)
from lemmi_ai_kit.manifest import assets_root, shipped_skill_dirs

# --- fixtures -----------------------------------------------------------------------------

# A machine-specific path, assembled at runtime so this file never contains the literal it
# needs as a fixture. The publication hygiene contract bans the shape in every tracked file,
# and a test fixture is not an exception worth carving out.
_SEP = "\\"
_DRIVE_PATH = "C:" + _SEP + "Users" + _SEP + "someone" + _SEP + "scratch.md"
_POSIX_HOME = "/" + "Users" + "/someone/scratch.md"

_GOOD_CHANGELOG = """# AI Infrastructure Changelog

---

## 2026-08-22

### SKILL-ADDED: a real entry
- **What:** added a thing
- **Why:** it was needed
- **Files:** `a.md`
- **Affected workflows:** none
"""

_GOOD_LEARNINGS = """# Project Learnings

---

## Common Pitfalls

### [2026-08-22] A thing that bites
- **Context**: doing the task
- **Finding**: it bites
- **Impact**: do not do that
- **Category**: pitfall
"""

_GOOD_HYPOTHESES = """# AI Infrastructure Improvement Hypotheses

---

## 2026-08-22

### [SKILL-ADDED] a real entry
- **Category:** Quality
- **Hypothesis:** By doing X, we expect Y because Z.
- **Signal:** fewer findings next month
- **Status:** PENDING
- **Changelog ref:** 2026-08-22 - SKILL-ADDED: a real entry
"""

_GOOD_HANDOFF = """# Hand-off

## Scope
The one slice. Not the rest.

## Durable anchors
- branch `feature/thing`
- charter `tasks/TECH-thing.md`

## Preconditions
- `git status --short` -> clean tree

## Verification
- `pytest -q` -> 0 failed

## Status
in-progress. The second half is not done.
"""

# Placeholders in both command sections, a bullet that wraps (its arrow is on the second
# line), and one bullet with no command at all -- the listing has to cope with each.
_COMMANDS_HANDOFF = """# Hand-off

## Scope
The one slice. Not the rest.

## Durable anchors
- branch `feature/thing`

## Preconditions
- `git status --short` -> clean tree
- `git ls-tree <TREE>` against the tree the build
  printed -> lists d/

## Verification
- `pytest -q` -> 0 failed
- `git diff <LOWER>..<UPPER>` -> empty
- the diff reads well

## Status
in-progress. The second half is not done.
"""


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _project(tmp_path: Path, **files: str) -> Path:
    """A project root whose `.ai/` holds the named data files (`changelog=...`)."""
    names = {
        "learnings": "learnings.md",
        "changelog": "ai-changelog.md",
        "hypotheses": "improvement-hypotheses.md",
    }
    for key, text in files.items():
        _write(tmp_path / ".ai" / names[key], text)
    (tmp_path / ".ai").mkdir(exist_ok=True)
    return tmp_path


_EM = "—"
_TERMINAL_CYCLE = ("CONFIRMED", "REFUTED", "INCONCLUSIVE", "SUPERSEDED")


def _ledger(
    terminal: int = 0,
    pending: int = 0,
    marker: str | None = None,
    header_extra: str = "",
) -> str:
    """A conforming hypotheses ledger: `terminal` resolved entries, `pending` open ones.

    The resolved entries cycle through all four terminal statuses, so one fixture also
    shows that every terminal status counts.
    """
    head = "# AI Infrastructure Improvement Hypotheses\n\n"
    if marker is not None:
        head += marker + "\n\n"
    head += header_extra
    head += "---\n\n## 2026-08-22\n\n"
    statuses = [_TERMINAL_CYCLE[i % len(_TERMINAL_CYCLE)] for i in range(terminal)]
    statuses += ["PENDING"] * pending
    entries = [
        f"### [SKILL-ADDED] entry {index}\n"
        "- **Category:** Quality\n"
        "- **Hypothesis:** By doing X, we expect Y because Z.\n"
        "- **Signal:** fewer findings next month\n"
        f"- **Status:** {status}\n"
        f"- **Changelog ref:** 2026-08-22 - SKILL-ADDED: entry {index}\n"
        for index, status in enumerate(statuses)
    ]
    return head + "\n".join(entries)


def _git(repo: Path, *args: str) -> str:
    """Run git in a fixture repository and return its stdout; fail loudly if it fails."""
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"git {args}: {done.stderr}"
    return done.stdout.strip()


def _git_repo(path: Path) -> Path:
    """`path` as an initialised repository with a local identity, so commits are hermetic."""
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q")
    _git(path, "config", "user.name", "fixture")
    _git(path, "config", "user.email", "fixture@example.invalid")
    return path


def _skill(
    skills_dir: Path,
    name: str,
    *,
    frontmatter: str | None = None,
    body: str = "# Body\n",
    filename: str = "SKILL.md",
) -> Path:
    """One skill directory. `frontmatter=None` writes a valid minimal block."""
    block = (
        frontmatter
        if frontmatter is not None
        else f"---\nname: {name}\ndescription: Does a thing.\nmetadata:\n  type: task\n---\n"
    )
    _write(skills_dir / name / filename, block + "\n" + body)
    return skills_dir / name


def _severities(findings: list[checks.AuditFinding]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for finding in findings:
        out.setdefault(finding.severity, []).append(
            f"{finding.skill}: {finding.message}"
        )
    return out


# --- shared helpers: portability ----------------------------------------------------------


def test_project_root_prefers_the_ai_directory_over_the_checkout(
    tmp_path: Path,
) -> None:
    """In a monorepo the checkout root can sit above the project owning the pipeline."""
    (tmp_path / ".git").mkdir()
    inner = tmp_path / "packages" / "thing"
    (inner / ".ai").mkdir(parents=True)
    deep = inner / "src" / "nested"
    deep.mkdir(parents=True)

    assert checks.find_project_root(deep) == inner.resolve()


# --- discovery that finds no project stops the run ---------------------------------------
#
# The marker rule is restated here rather than imported, so the skip check below does not
# lean on the code it guards; `test_the_restated_marker_rule_is_the_module_rule` keeps the
# two copies equal.
_MARKERS = (".ai", ".git")

# Every subcommand that finds its project by discovery, in the forms a session runs.
_DISCOVERING_RUNS = {
    "lint-all": ["lint"],
    "lint-one-file": ["lint", "changelog"],
    "lint-list-commands": ["lint", "handoffs", "--list-commands"],
    "audit-skills": ["audit-skills"],
    "audit-skills-gate": ["audit-skills", "--fail-on", "major"],
}


def _skip_if_a_marker_is_above(start: Path) -> None:
    """Skip when `start` or a folder above it holds a marker, naming the one found.

    The no-project tests need a folder with nothing above it. A machine whose temporary
    folder sits under a marker (a home directory kept in git, say) cannot give them one,
    so they skip rather than pass for the wrong reason or fail for an environmental one.
    """
    base = start.resolve()
    for marker in _MARKERS:
        for candidate in (base, *base.parents):
            entry = candidate / marker
            # Restated, not imported: a folder, or a `.git` file (a worktree or submodule).
            if entry.is_dir() or (marker == ".git" and entry.is_file()):
                pytest.skip(f"a project marker sits above the test folder: {entry}")


def test_the_restated_marker_rule_is_the_module_rule() -> None:
    """Two copies of one fact: the skip check must look for what discovery looks for."""
    assert checks.PROJECT_MARKERS == _MARKERS


@pytest.mark.parametrize("marker", _MARKERS)
def test_the_skip_check_fires_at_a_planted_marker(tmp_path: Path, marker: str) -> None:
    """The skip check fires at a marker and only there: one that always fired would turn
    the tests below into silent skips."""
    nested = tmp_path / "planted" / "below"
    nested.mkdir(parents=True)
    _skip_if_a_marker_is_above(nested)  # the near miss: nothing planted yet

    (tmp_path / "planted" / marker).mkdir()
    with pytest.raises(pytest.skip.Exception, match="planted"):
        _skip_if_a_marker_is_above(nested)


def test_the_skip_check_fires_at_a_planted_git_file(tmp_path: Path) -> None:
    """Discovery takes a `.git` file (a worktree or submodule root), so the skip check must
    too, or a machine with one above its temporary folder fails the no-project tests."""
    nested = tmp_path / "planted" / "below"
    nested.mkdir(parents=True)
    _skip_if_a_marker_is_above(nested)

    (tmp_path / "planted" / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    with pytest.raises(pytest.skip.Exception, match="planted"):
        _skip_if_a_marker_is_above(nested)


def test_project_root_is_none_when_no_folder_holds_a_marker(tmp_path: Path) -> None:
    """No marker anywhere is no project. Answering with the start folder made a plugin's
    own folder look like a project, and `lint all` passed there having checked nothing."""
    bare = tmp_path / "nowhere"
    bare.mkdir()
    _skip_if_a_marker_is_above(bare)

    assert checks.find_project_root(bare) is None


@pytest.mark.parametrize("marker", _MARKERS)
def test_project_root_counts_a_marker_in_the_start_folder_itself(
    tmp_path: Path, marker: str
) -> None:
    """The near miss: a marker in the start folder is found, not stepped over."""
    _skip_if_a_marker_is_above(tmp_path)  # an outer .ai/ outranks a .git/ planted here
    start = tmp_path / "project"
    (start / marker).mkdir(parents=True)

    assert checks.find_project_root(start) == start.resolve()


def test_a_git_file_marks_a_worktree_or_submodule_root_and_an_ai_file_does_not(
    tmp_path: Path,
) -> None:
    """A linked worktree or a submodule has a `.git` FILE, and its root is a project. An
    `.ai` file is not the `.ai/` folder the checks read, so it marks nothing."""
    _skip_if_a_marker_is_above(tmp_path)
    worktree = tmp_path / "worktree"
    (worktree / "src").mkdir(parents=True)
    (worktree / ".git").write_text(
        "gitdir: /elsewhere/.git/worktrees/w\n", encoding="utf-8"
    )
    assert checks.find_project_root(worktree / "src") == worktree.resolve()

    lookalike = tmp_path / "lookalike"
    lookalike.mkdir()
    (lookalike / ".ai").write_text("not a folder\n", encoding="utf-8")
    assert checks.find_project_root(lookalike) is None


@pytest.mark.parametrize(
    "argv", list(_DISCOVERING_RUNS.values()), ids=list(_DISCOVERING_RUNS)
)
def test_a_run_with_no_project_above_it_stops_with_exit_2(
    argv: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Measuring the working directory instead checks the wrong folder, and can pass:
    `lint all` and `audit-skills --fail-on major` both exited 0 over an empty folder."""
    bare = tmp_path / "nowhere"
    bare.mkdir()
    _skip_if_a_marker_is_above(bare)
    monkeypatch.chdir(bare)

    assert main(argv) == 2
    out = capsys.readouterr().out
    assert out.isascii(), out
    # One line and nothing before it: the run measured nothing before it stopped.
    assert len(out.splitlines()) == 1, out
    assert out.startswith("error: no project found"), out
    for marker in _MARKERS:
        assert f"{marker}/" in out, f"the message does not say it looked for {marker}/"
    assert checks.ascii_safe(str(bare.resolve())) in out, "nor where it looked from"
    assert "--project <path>" in out, "nor how to name the project"


@pytest.mark.parametrize("marker", _MARKERS)
def test_a_run_below_a_marker_still_finds_the_project(
    marker: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The near miss: discovery that finds a marker is unchanged, however deep it starts.

    The skill sits only in the project, so its finding proves the audit measured the
    project and not the folder the run started in.
    """
    _skip_if_a_marker_is_above(tmp_path)  # an outer .ai/ outranks a .git/ planted here
    project = tmp_path / "project"
    (project / marker).mkdir(parents=True)
    _skill(project / ".claude" / "skills", "demo", frontmatter="")
    (project / "AGENTS.md").write_text("# AGENTS.md\n", encoding="utf-8")
    nested = project / "src" / "deeper"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)

    assert main(["audit-skills", "--fail-on", "major"]) == 1
    out = capsys.readouterr().out
    assert "skill fleet audit: .claude/skills" in out
    assert "demo: frontmatter unparseable" in out

    assert main(["lint"]) == 0
    assert "LINT PASSED" in capsys.readouterr().out


def test_read_text_strips_a_byte_order_mark(tmp_path: Path) -> None:
    """A BOM left in place breaks the very first line's heading match."""
    path = tmp_path / "bom.md"
    path.write_bytes(b"\xef\xbb\xbf## 2026-08-22\n")
    text = checks.read_text(path)

    assert text.startswith("## ")
    assert checks.DATE_HEADING_RE.match(text.splitlines()[0]) is not None


def test_a_bom_does_not_silently_swallow_the_whole_file(tmp_path: Path) -> None:
    """The dangerous shape, not just the visible one.

    A BOM on a line the parser must match makes that `## ` heading unrecognisable, and
    every entry beneath an unrecognised heading is collected into no block at all -- so the
    lint reports ZERO findings on a file full of broken entries. Silent under-reporting is
    the failure worth a test; a BOM on a prose title line would pass either way.
    """
    broken_entry = (
        "## 2026-08-22\n\n### SKILL-ADDED: missing everything\n- **What:** x\n"
    )
    path = tmp_path / "ai-changelog.md"
    path.write_bytes(b"\xef\xbb\xbf" + broken_entry.encode("utf-8"))

    messages = [
        f.message for f in checks.lint_changelog(checks.read_text(path), "x.md")
    ]
    assert sorted(messages) == [
        "entry missing required field 'Affected workflows'",
        "entry missing required field 'Files'",
        "entry missing required field 'Why'",
    ]


def test_crlf_endings_produce_identical_findings_and_line_numbers() -> None:
    """A file authored on Windows must report the same lines as one authored on Linux."""
    broken = _GOOD_CHANGELOG.replace("- **Files:** `a.md`\n", "")
    lf = checks.lint_changelog(broken, "x.md")
    crlf = checks.lint_changelog(broken.replace("\n", "\r\n"), "x.md")

    assert lf == crlf
    assert [f.message for f in lf] == ["entry missing required field 'Files'"]


def test_ascii_safe_survives_content_a_legacy_console_cannot_encode() -> None:
    text = "an em-dash — an arrow → and 日本語"
    safe = checks.ascii_safe(text)

    safe.encode("cp1252")  # the crash this exists to prevent
    assert safe.isascii()


def test_every_emitted_line_is_ascii_even_when_the_file_is_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Findings quote entry titles, so non-ASCII input must not reach the console raw."""
    contaminated = _GOOD_CHANGELOG.replace(
        "a real entry", "an em-dash — entry"
    ).replace("- **Files:** `a.md`\n", "")
    root = _project(tmp_path, changelog=contaminated)

    assert main(["lint", "changelog", "--project", str(root)]) == 1
    out = capsys.readouterr().out
    assert out.isascii(), f"non-ASCII reached stdout: {out!r}"
    assert "entry" in out


def test_no_absolute_path_is_ever_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """This output gets pasted into hand-offs; an absolute path there is machine-specific."""
    root = _project(
        tmp_path, changelog=_GOOD_CHANGELOG.replace("- **Files:** `a.md`\n", "")
    )
    _write(root / ".ai" / "handoffs" / "2026-08-22-x.md", _GOOD_HANDOFF)

    assert main(["lint", "--project", str(root)]) == 1
    out = capsys.readouterr().out
    assert str(root) not in out
    assert str(tmp_path) not in out
    assert ".ai/ai-changelog.md:" in out


# --- vocabulary pinning -------------------------------------------------------------------
#
# Each of these reads the shipped skill and compares both directions. A one-sided check is
# not enough: a taxonomy value the skill documents but the lint rejects turns every
# conforming entry into a false positive, and a value the lint accepts but the skill does
# not document is a rule nobody was told about.


def _shipped_skill(name: str, *parts: str) -> Path:
    """One shipped skill's file, resolved by NAME rather than by a hardcoded tree path.

    The pack split moved the skills tree from `assets/skills/` to `plugins/<pack>/skills/`,
    and these pins broke on the path even though no taxonomy had drifted -- a red test that
    means nothing about the thing it guards. `shipped_skill_dirs()` answers "where does this
    skill live" across every pack, so the pins survive the next move too, and a skill that
    changes pack does not read as a vocabulary change.
    """
    return shipped_skill_dirs()[name].joinpath(*parts)


_TABLE_CODE_RE = re.compile(r"^\|\s*`([A-Z][A-Z-]+)`\s*\|", re.MULTILINE)
_TABLE_BOLD_RE = re.compile(r"^\|\s*\*\*([A-Z][^*|]+?)\*\*\s*\|", re.MULTILINE)
_LEARNINGS_ROW_RE = re.compile(
    r"^\|\s*([A-Z][^|]*?)\s*\|\s*`([a-z-]+)`\s*\|", re.MULTILINE
)

# Upstream states the hand-off contract in prose and in one table row, so these parse it on
# its own terms. Both must be able to yield a member `checks.py` lacks -- see the fidelity
# section at the bottom of this file for why that property is the whole point.
_UPSTREAM_HANDOFF_SECTION_RE = re.compile(r"`## ([A-Z][^`]*)`")
_LIFECYCLE_RE = re.compile(r"Status lifecycle:\*\*(.+)$", re.MULTILINE)
_STATUS_TOKEN_RE = re.compile(r"\b([A-Z]{4,})\b")
_UPSTREAM_HANDOFF_STATUS_ROW_RE = re.compile(
    r"^\|\s*`## Status`\s*\|(.+)$", re.MULTILINE
)
_BACKTICKED_SLUG_RE = re.compile(r"`([a-z][a-z-]+)`")


def _pin_message(kind: str, source: str) -> str:
    return (
        f"the {kind} in checks.py no longer matches {source}. A refresh changed the "
        "taxonomy: update the constant (and any entry-format assumption it carries) so "
        "the lint accepts exactly what the skill documents."
    )


def test_changelog_types_match_the_shipped_skill() -> None:
    text = _shipped_skill("ai-changelog", "SKILL.md").read_text(encoding="utf-8")
    documented = set(_TABLE_CODE_RE.findall(text))

    assert documented, "no change-type table found in ai-changelog/SKILL.md"
    assert documented == set(checks.CHANGELOG_TYPES), _pin_message(
        "changelog taxonomy", "ai-changelog/SKILL.md"
    )


def test_learnings_sections_and_slugs_match_the_shipped_skill() -> None:
    # The canonical set lives in the reference doc, not SKILL.md: it is shared with
    # `learning-consolidator`, and a table duplicated in both drifts silently.
    ref = "task-learnings/references/learnings-format.md"
    text = (
        _shipped_skill("task-learnings", "references", "learnings-format.md")
    ).read_text(encoding="utf-8")
    # Two groups per row, so this pins the header-to-slug PAIRING, not just the
    # header set -- a mismatched slug is the failure that actually breaks the lint.
    documented_pairs = set(_LEARNINGS_ROW_RE.findall(text))

    assert documented_pairs, f"no category table found in {ref}"
    assert documented_pairs == set(checks.LEARNINGS_SECTIONS.items()), _pin_message(
        "learnings sections", ref
    )

    # The slug list is the one the entry format tells an author to write.
    slug_line = re.search(r"^- \*\*Category\*\*: (.+\|.+)$", text, re.MULTILINE)
    assert slug_line is not None, f"no Category slug line found in {ref}"
    documented_slugs = {part.strip() for part in slug_line.group(1).split("|")}
    assert documented_slugs == set(checks.LEARNINGS_SECTIONS.values()), _pin_message(
        "learnings category slugs", ref
    )


def test_hypothesis_categories_match_the_shipped_skill() -> None:
    text = _shipped_skill("ai-improvement-tracker", "SKILL.md").read_text(
        encoding="utf-8"
    )
    documented = set(_TABLE_BOLD_RE.findall(text))

    assert documented, "no category table found in ai-improvement-tracker/SKILL.md"
    assert documented == set(checks.HYPOTHESIS_CATEGORIES), _pin_message(
        "hypothesis categories", "ai-improvement-tracker/SKILL.md"
    )


def test_hypothesis_statuses_match_the_shipped_seed_file() -> None:
    """The seed file states the lifecycle, so it is the stable source for the status set."""
    text = (assets_root() / "ai" / "improvement-hypotheses.md").read_text(
        encoding="utf-8"
    )
    lifecycle = _LIFECYCLE_RE.search(text)

    assert lifecycle is not None, (
        "no status lifecycle line in improvement-hypotheses.md"
    )
    documented = set(_STATUS_TOKEN_RE.findall(lifecycle.group(1)))
    assert documented == set(checks.HYPOTHESIS_STATUSES), _pin_message(
        "hypothesis statuses", "the improvement-hypotheses.md seed"
    )


# The tracker states the threshold as "(>=10 unsynthesized terminal verdicts" and wraps the
# line inside it, so the gap is any whitespace.
_THRESHOLD_RE = re.compile(r"(?:≥|>=)\s*(\d+)\s+unsynthesized\s+terminal\s+verdicts")


def _documented_threshold(text: str) -> int | None:
    match = _THRESHOLD_RE.search(text)
    return int(match.group(1)) if match else None


def test_the_meta_synthesis_threshold_matches_the_tracker_skill() -> None:
    """The number the lint fires at and the number the skill tells people it fires at are
    one fact stated twice; this is what stops them drifting apart."""
    # The reader can see a number other than the code's, and can see none at all -- so a
    # green result below means it read the skill, not that it read nothing.
    assert (
        _documented_threshold("the NOTE (≥12\nunsynthesized terminal verdicts)") == 12
    )
    assert _documented_threshold("no threshold is stated in this text") is None

    text = _shipped_skill("ai-improvement-tracker", "SKILL.md").read_text(
        encoding="utf-8"
    )
    documented = _documented_threshold(text)

    assert documented is not None, (
        "ai-improvement-tracker/SKILL.md no longer states the threshold in the form "
        "'>=N unsynthesized terminal verdicts', so the pin cannot read it"
    )
    assert documented == checks.META_SYNTHESIS_DUE_AT, (
        f"the tracker skill says the due NOTE fires at {documented}, checks.py at "
        f"{checks.META_SYNTHESIS_DUE_AT}: change one so they agree"
    )


def test_handoff_contract_sections_match_the_shipped_skill() -> None:
    """`parallel-session-safety` defines the contract this lint enforces."""
    text = _shipped_skill("parallel-session-safety", "SKILL.md").read_text(
        encoding="utf-8"
    )

    for section in checks.HANDOFF_REQUIRED_SECTIONS:
        assert f"`## {section}`" in text, _pin_message(
            f"hand-off section '{section}'", "parallel-session-safety/SKILL.md"
        )
    for status in checks.HANDOFF_STATUSES:
        assert status in text, _pin_message(
            f"hand-off status '{status}'", "parallel-session-safety/SKILL.md"
        )


# The one printed form of a support-CLI command in a skill of a pack OTHER than core, which
# finds core through its kit-setup skill. Nothing precedes the command and `--project` is
# last: without it, `uv --directory` moves the working directory into the plugin and the
# project cannot be discovered, so the command exits 2.
_CANONICAL_PREFIX = (
    'uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" '
    "python -B -m lemmi_ai_kit "
)
_CANONICAL_SUFFIX = ' --project "${KIT_PROJECT_ROOT}"'


def _printed_cli_lines(text: str) -> list[str]:
    """Every line of `text` that names the support package's module."""
    return [line.strip() for line in text.splitlines() if "lemmi_ai_kit" in line]


def _is_canonical_cli_line(line: str) -> bool:
    return line.startswith(_CANONICAL_PREFIX) and line.endswith(_CANONICAL_SUFFIX)


def _section_nine(skill_text: str) -> str:
    match = re.search(
        r"^## [^\n]*The hand-off artifact contract\n(.*?)(?=^## )",
        skill_text,
        re.MULTILINE | re.DOTALL,
    )
    assert match is not None, "parallel-session-safety has no hand-off contract section"
    return match.group(1)


def test_parallel_session_safety_prints_the_cli_in_the_canonical_form() -> None:
    text = _shipped_skill("parallel-session-safety", "SKILL.md").read_text(
        encoding="utf-8"
    )
    printed = _printed_cli_lines(text)

    assert len(printed) >= 2, f"the scan saw {len(printed)} line(s) naming the module"
    assert [line for line in printed if not _is_canonical_cli_line(line)] == []

    # The check can fail: each form the skill used to print is exactly what it refuses.
    assert not _is_canonical_cli_line("python -m lemmi_ai_kit lint handoffs")
    assert not _is_canonical_cli_line(
        'PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" python -m lemmi_ai_kit lint'
    )
    assert not _is_canonical_cli_line(
        'uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" '
        "python -B -m lemmi_ai_kit lint handoffs x.md"
    )


def test_section_nine_names_list_commands_and_its_printed_lines_parse() -> None:
    text = _shipped_skill("parallel-session-safety", "SKILL.md").read_text(
        encoding="utf-8"
    )
    section = _section_nine(text)
    printed = _printed_cli_lines(section)

    assert "`--list-commands`" in section
    assert any("--list-commands" in line for line in printed)
    assert any(
        "lint handoffs <file>" in line and "--list-commands" not in line
        for line in printed
    )

    parser = _build_parser()
    for line in printed:
        words = shlex.split(line)
        argv = [
            re.sub(r"<[^>]+>", "x.md", word)
            for word in words[words.index("lemmi_ai_kit") + 1 :]
        ]
        args = parser.parse_args(argv)
        assert (args.command, args.target) == ("lint", "handoffs"), line
        assert args.list_commands is ("--list-commands" in line), line

    # The parse can fail: a flag the parser does not know is refused, not ignored.
    with pytest.raises(SystemExit):
        parser.parse_args(["lint", "handoffs", "x.md", "--no-such-flag"])


def test_section_nine_states_every_clause_of_its_listing_rule() -> None:
    """`--list-commands` is one clause of section 9's rule; the others are what make the
    listing worth running. Each clause is asserted on its own, so a deleted one names
    itself, and line breaks are folded first, so re-wrapping the paragraph is no change."""
    text = _shipped_skill("parallel-session-safety", "SKILL.md").read_text(
        encoding="utf-8"
    )
    flat = " ".join(_section_nine(text).split())

    for clause in (
        "give each `<placeholder>` a stand-in (`--stand-in NAME=VALUE`)",
        "run each that neither writes nor bills in the shell the receiver will use",
        "name in `## Status` any not run and why",
    ):
        assert clause in flat, f"section 9 lost the clause: {clause}"

    # The flag the section names is a flag the parser takes.
    args = _build_parser().parse_args(
        ["lint", "handoffs", "x.md", "--list-commands", "--stand-in", "NAME=VALUE"]
    )
    assert args.stand_in == ["NAME=VALUE"]


def test_the_shipped_seed_files_lint_clean() -> None:
    """The kit's own corpus must pass: a validator whose fixtures fail trains people to
    ignore it, and these three files are what every adopter starts from."""
    root = assets_root() / "ai"
    assert checks.lint_learnings(checks.read_text(root / "learnings.md"), "x") == []
    assert checks.lint_changelog(checks.read_text(root / "ai-changelog.md"), "x") == []
    assert (
        checks.lint_hypotheses(
            checks.read_text(root / "improvement-hypotheses.md"), "x"
        )
        == []
    )


# --- changelog lint -----------------------------------------------------------------------


def test_changelog_accepts_a_conforming_entry() -> None:
    assert checks.lint_changelog(_GOOD_CHANGELOG, "x.md") == []


def test_changelog_rejects_an_off_taxonomy_type() -> None:
    text = _GOOD_CHANGELOG.replace("SKILL-ADDED:", "BOGUS-TYPE:")
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert any("BOGUS-TYPE" in m and "locked taxonomy" in m for m in messages)


def test_changelog_rejects_an_entry_with_no_type_prefix() -> None:
    text = _GOOD_CHANGELOG.replace("### SKILL-ADDED: a real entry", "### a real entry")
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert any("no 'TYPE:' prefix" in m for m in messages)


def test_changelog_reports_every_missing_required_field() -> None:
    text = "# c\n\n## 2026-08-22\n\n### SKILL-ADDED: bare\n- **What:** only this\n"
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert sorted(messages) == [
        "entry missing required field 'Affected workflows'",
        "entry missing required field 'Files'",
        "entry missing required field 'Why'",
    ]


def test_date_headings_must_be_reverse_chronological_and_unique() -> None:
    text = "# c\n\n## 2026-08-20\n\n## 2026-08-22\n\n## 2026-08-22\n"
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert any("reverse-chronological order violated" in m for m in messages)
    assert any("duplicate date heading" in m for m in messages)


def test_a_heading_that_is_not_a_date_is_reported() -> None:
    text = "# c\n\n## Not A Date\n"
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert any("is not a YYYY-MM-DD date" in m for m in messages)


def test_an_impossible_calendar_date_is_reported() -> None:
    text = "# c\n\n## 2026-02-30\n"
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert any("not a real calendar date" in m for m in messages)


# --- structural checks: append and merge damage -------------------------------------------


def test_a_heading_spliced_into_a_field_line_is_caught() -> None:
    """The swallowed entry is invisible to every heading-based check, so this is the only
    thing that sees it."""
    text = (
        "# c\n\n## 2026-08-22\n\n### SKILL-ADDED: first\n"
        "- **What:** a thing### SKILL-ADDED: second swallowed\n"
        "- **Why:** y\n- **Files:** f\n- **Affected workflows:** none\n"
    )
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert any("spliced into a field line" in m for m in messages)


def test_a_heading_quoted_inside_a_code_span_is_not_a_splice() -> None:
    """Entries legitimately quote the format they follow; a lint people learn to ignore is
    worse than the corruption it catches."""
    text = (
        "# c\n\n## 2026-08-22\n\n### SKILL-ADDED: first\n"
        "- **What:** the format is `### SKILL-ADDED: title`\n"
        "- **Why:** y\n- **Files:** f\n- **Affected workflows:** none\n"
    )
    assert checks.lint_changelog(text, "x.md") == []


def test_a_duplicated_field_block_is_caught() -> None:
    """`fields_of` keeps the first value, so a double append is otherwise silent."""
    text = (
        "# c\n\n## 2026-08-22\n\n### SKILL-ADDED: first\n"
        "- **What:** a\n- **Why:** b\n- **Files:** f\n- **Affected workflows:** none\n"
        "- **What:** a\n- **Why:** b\n- **Files:** f\n- **Affected workflows:** none\n"
    )
    messages = [f.message for f in checks.lint_changelog(text, "x.md")]

    assert len([m for m in messages if "duplicate field block" in m]) == 4


def test_structural_checks_ignore_the_since_cutoff() -> None:
    """Merge damage predates no policy: a grandfathered entry corrupts as easily as a new
    one, so only the per-entry FORMAT checks are gated."""
    text = "# c\n\n## 2026-01-05\n\n## 2026-08-22\n\n### BOGUS: x\n"
    messages = [
        f.message for f in checks.lint_changelog(text, "x.md", since=date(2027, 1, 1))
    ]

    assert any("reverse-chronological order violated" in m for m in messages)
    assert not any("BOGUS" in m for m in messages)


def test_since_admits_entries_on_the_boundary_date() -> None:
    """The cutoff is inclusive, so an entry dated exactly on it is still checked."""
    text = "# c\n\n## 2026-08-22\n\n### BOGUS: x\n"
    messages = [
        f.message for f in checks.lint_changelog(text, "x.md", since=date(2026, 8, 22))
    ]

    assert any("BOGUS" in m for m in messages)


# --- hypotheses lint ----------------------------------------------------------------------


def test_hypotheses_accepts_a_conforming_entry() -> None:
    assert checks.lint_hypotheses(_GOOD_HYPOTHESES, "x.md") == []


def test_a_compound_category_is_rejected() -> None:
    text = _GOOD_HYPOTHESES.replace(
        "Category:** Quality", "Category:** Quality / Speed"
    )
    messages = [f.message for f in checks.lint_hypotheses(text, "x.md")]

    assert any("compound category" in m for m in messages)


def test_an_off_vocabulary_category_names_its_synonym() -> None:
    """The hint is what turns a rejected entry into a fixed one."""
    text = _GOOD_HYPOTHESES.replace("Category:** Quality", "Category:** Reliability")
    messages = [f.message for f in checks.lint_hypotheses(text, "x.md")]

    assert any("Reliability" in m and "use 'Quality'" in m for m in messages)


def test_an_unknown_category_without_a_synonym_is_still_rejected() -> None:
    text = _GOOD_HYPOTHESES.replace("Category:** Quality", "Category:** Vibes")
    messages = [f.message for f in checks.lint_hypotheses(text, "x.md")]

    assert any("Vibes" in m and "closed 7" in m for m in messages)


def test_a_narrative_status_is_rejected() -> None:
    text = _GOOD_HYPOTHESES.replace("Status:** PENDING", "Status:** mostly confirmed")
    messages = [f.message for f in checks.lint_hypotheses(text, "x.md")]

    assert any("Validation notes:" in m for m in messages)


def test_a_hypothesis_filed_under_an_older_heading_than_its_ref_is_caught() -> None:
    text = _GOOD_HYPOTHESES.replace("## 2026-08-22", "## 2026-08-01")
    messages = [f.message for f in checks.lint_hypotheses(text, "x.md")]

    assert any("misfiled under older heading" in m for m in messages)


def test_an_untagged_hypothesis_entry_is_reported() -> None:
    text = _GOOD_HYPOTHESES.replace("### [SKILL-ADDED] ", "### ")
    messages = [f.message for f in checks.lint_hypotheses(text, "x.md")]

    assert any("no '[TYPE]' tag" in m for m in messages)


# --- hypotheses lint: the ledger-growth NOTE ----------------------------------------------
#
# The validator and the tracker both tell an author that the lint prints a `meta-synthesis
# due` NOTE once enough terminal verdicts have piled up unsynthesized. For a long time the
# lint printed nothing of the kind, so a ledger could grow while nothing closed and no check
# said so. A NOTE never fails a run -- it schedules work -- so every shape below that is not
# "due" must also produce no FAILING finding.


def test_the_due_note_fires_at_ten_unmarked_verdicts_and_not_at_nine() -> None:
    findings = checks.lint_hypotheses(_ledger(terminal=10), "x.md")

    assert [f for f in findings if not f.note] == []
    notes = [f for f in findings if f.note]
    assert len(notes) == 1
    message = notes[0].message
    assert message.startswith("NOTE: meta-synthesis due")
    assert message.isascii()
    assert "10 terminal verdicts" in message and "0 covered" in message

    # One fewer is below the threshold, and entries still open never count towards it.
    # A MISSING marker alone must stay silent: the kit's own seed ledgers have none.
    assert checks.lint_hypotheses(_ledger(terminal=9), "x.md") == []
    assert checks.lint_hypotheses(_ledger(terminal=9, pending=5), "x.md") == []
    assert checks.lint_hypotheses(_ledger(pending=12), "x.md") == []


def test_the_due_count_is_file_wide_and_ignores_since() -> None:
    """The cutoff gates per-entry FORMAT checks; the ledger's growth is not a format."""
    findings = checks.lint_hypotheses(
        _ledger(terminal=10), "x.md", since=date(2030, 1, 1)
    )

    assert [f.message[:24] for f in findings] == ["NOTE: meta-synthesis due"]


def test_a_marker_discounts_the_verdicts_it_covers() -> None:
    """Fourteen resolved entries are due or not depending only on what the marker covers."""
    covered = "**Last meta-synthesis:** 2026-08-02 - {n} terminal verdicts covered"

    five = checks.lint_hypotheses(
        _ledger(terminal=14, marker=covered.format(n=5)), "x.md"
    )
    four = checks.lint_hypotheses(
        _ledger(terminal=14, marker=covered.format(n=4)), "x.md"
    )

    assert five == [], "14 - 5 = 9 unsynthesized is below the threshold"
    assert len(four) == 1 and four[0].note
    assert "14 terminal verdicts, 4 covered" in four[0].message


@pytest.mark.parametrize(
    ("marker", "covered"),
    [
        pytest.param(
            f"> **Last meta-synthesis:** none {_EM} 0 terminal verdicts covered",
            0,
            id="seed-shape",
        ),
        pytest.param(
            "**Last meta-synthesis:** 2026-08-02 - 4 terminal verdicts covered",
            4,
            id="date-hyphen-no-blockquote",
        ),
        pytest.param(
            f"> **Last meta-synthesis:** 2026-08-02 {_EM} 4 terminal verdicts covered "
            "(13 CONFIRMED / 3 REFUTED / 6 INCONCLUSIVE)",
            4,
            id="blockquote-em-dash-trailing-text",
        ),
        pytest.param(
            "**Last meta-synthesis**: 4 terminal verdicts covered",
            4,
            id="colon-outside-the-bold",
        ),
    ],
)
def test_the_marker_shapes_the_reader_accepts(marker: str, covered: int) -> None:
    findings = checks.lint_hypotheses(_ledger(terminal=14, marker=marker), "x.md")

    assert [f.note for f in findings] == [True]
    assert f"14 terminal verdicts, {covered} covered" in findings[0].message


def test_a_marker_above_the_count_is_a_note_and_never_a_failure() -> None:
    """A marker that covers MORE verdicts than the ledger holds is stale or mistyped; the
    operator's ruling is that it is reported, not failed."""
    marker = (
        f"> **Last meta-synthesis:** 2026-08-02 {_EM} 22 terminal verdicts covered "
        "(13 CONFIRMED / 3 REFUTED / 6 INCONCLUSIVE)"
    )
    findings = checks.lint_hypotheses(_ledger(terminal=1, marker=marker), "x.md")

    assert [f.note for f in findings] == [True]
    message = findings[0].message
    assert "22" in message and "holds 1" in message
    assert "meta-synthesis due" not in message, (
        "it is not due, it is ahead of the ledger"
    )
    assert message.isascii()


def test_an_unreadable_marker_is_a_note_and_never_a_failure() -> None:
    marker = "**Last meta-synthesis:** sometime last week"
    findings = checks.lint_hypotheses(_ledger(terminal=3, marker=marker), "x.md")

    assert [f.note for f in findings] == [True]
    assert "unreadable" in findings[0].message
    assert findings[0].message.isascii()


def test_a_fenced_marker_is_example_text_not_the_marker() -> None:
    """These files document their own format, so a fenced example is not the marker."""
    example = (
        "```markdown\n"
        "**Last meta-synthesis:** 2026-08-02 - 9 terminal verdicts covered\n"
        "```\n\n"
    )
    findings = checks.lint_hypotheses(
        _ledger(terminal=10, header_extra=example), "x.md"
    )

    assert [f.note for f in findings] == [True]
    assert "10 terminal verdicts, 0 covered" in findings[0].message


def test_the_seed_ships_the_marker_and_still_lints_clean() -> None:
    """The scaffold skips an existing seed, so only a NEW project gets this line; the
    validator text carries it to everyone else. It must not look like an entry or hold a
    date, because the seed is pinned as an empty ledger."""
    text = (assets_root() / "ai" / "improvement-hypotheses.md").read_text(
        encoding="utf-8"
    )
    expected = f"> **Last meta-synthesis:** none {_EM} 0 terminal verdicts covered"

    assert [ln for ln in text.splitlines() if "Last meta-synthesis" in ln] == [expected]
    marker = checks.read_meta_synthesis_marker(text)
    assert marker is not None and marker.covered == 0
    assert checks.lint_hypotheses(text, "x") == []


def test_lint_hypotheses_on_a_due_ledger_exits_zero_and_prints_the_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, hypotheses=_ledger(terminal=10))

    assert main(["lint", "hypotheses", "--project", str(root)]) == 0
    out = capsys.readouterr().out
    assert "NOTE: meta-synthesis due" in out
    assert "--- hypotheses: 0 finding(s) ---" in out
    assert "LINT PASSED (0 finding(s))" in out
    assert out.isascii()


# --- learnings lint -----------------------------------------------------------------------


def test_learnings_accepts_a_conforming_entry() -> None:
    assert checks.lint_learnings(_GOOD_LEARNINGS, "x.md") == []


def test_a_slug_that_contradicts_its_section_is_caught() -> None:
    text = _GOOD_LEARNINGS.replace("- **Category**: pitfall", "- **Category**: pattern")
    messages = [f.message for f in checks.lint_learnings(text, "x.md")]

    assert any(
        "does not match its section" in m and "expected 'pitfall'" in m
        for m in messages
    )


def test_an_off_vocabulary_slug_reports_a_derived_count() -> None:
    """The count is derived from the section map -- a literal is what breaks on the day a
    seventh category is added."""
    text = _GOOD_LEARNINGS.replace(
        "- **Category**: pitfall", "- **Category**: nonsense"
    )
    messages = [f.message for f in checks.lint_learnings(text, "x.md")]

    expected = f"canonical {len(checks.LEARNINGS_SECTIONS)}"
    assert any(expected in m for m in messages)


def test_a_malformed_learnings_title_is_reported() -> None:
    text = _GOOD_LEARNINGS.replace("### [2026-08-22] A thing", "### A thing")
    messages = [f.message for f in checks.lint_learnings(text, "x.md")]

    assert any("not '[YYYY-MM-DD] title'" in m for m in messages)


def test_a_non_canonical_section_is_a_note_not_a_failure() -> None:
    """Sections drain over time; an intake buffer mid-drain must not fail its own lint."""
    text = _GOOD_LEARNINGS.replace("## Common Pitfalls", "## Some Other Bucket")
    findings = checks.lint_learnings(text, "x.md")

    notes = [f for f in findings if f.note]
    assert len(notes) == 1
    assert "tolerated until drained" in notes[0].message
    assert not [f for f in findings if not f.note]


# A synthetic session id, built from pieces so that no line of this file holds a token of that
# shape: a UUID whose third group opens with a version digit and whose fourth opens with a
# variant digit. Never a fragment of a real id.
_SESSION_ID_PARTS = ("12345678", "1234", "4abc", "8abc", "123456789abc")
_PLANTED_SESSION_ID = "-".join(_SESSION_ID_PARTS)
_NO_ID = "an earlier session"


def test_the_lint_reads_the_session_id_shape_the_payload_scan_reads() -> None:
    """Two copies of one fact: the shape the payload scan forbids in shipped files and the shape
    the lint notes in an entry. The package cannot import the tests, so it holds its own copy."""
    scanned = {why: pattern for pattern, why in _INTERNAL_IDS}["a host session id"]

    assert checks.SESSION_ID_SHAPE_RE.pattern == scanned.pattern
    assert checks.SESSION_ID_SHAPE_RE.flags == scanned.flags
    assert scanned.search(f"recorded by {_PLANTED_SESSION_ID}")


def _learnings_with(*contexts: str, title: str = "A second thing") -> str:
    """An intake of well-formed entries in one canonical section, one entry per Context given.
    The last entry carries `title`; the others are numbered."""
    entries = [
        f"### [2026-08-22] {title if number == len(contexts) else f'Entry {number}'}\n"
        f"- **Context**: {context}\n"
        "- **Finding**: it bites\n"
        "- **Impact**: do not do that\n"
        "- **Category**: pitfall\n"
        for number, context in enumerate(contexts, start=1)
    ]
    return "# Project Learnings\n\n---\n\n## Common Pitfalls\n\n" + "\n".join(entries)


def _planted_entry_without_its_impact(text: str) -> str:
    """The intake with the Impact field taken out of the entry that holds the planted id, and
    out of no other entry."""
    kept = f"seen in {_PLANTED_SESSION_ID}\n- **Finding**: it bites\n"
    assert text.count(kept + "- **Impact**: do not do that\n") == 1
    broken = text.replace(kept + "- **Impact**: do not do that\n", kept)
    assert broken.count("- **Impact**") == text.count("- **Impact**") - 1
    return broken


def _entry_line(text: str, number: int) -> int:
    """The line of the `number`th entry heading of an intake."""
    headings = [
        index
        for index, line in enumerate(text.splitlines(), start=1)
        if line.startswith("### ")
    ]
    return headings[number - 1]


@pytest.mark.parametrize(
    "place",
    [
        "the body",
        "the body in upper case",
        "the title",
        "the body twice and the title",
        "a fenced line",
    ],
)
def test_an_entry_that_holds_a_session_id_shape_draws_one_note_with_its_line(
    place: str,
) -> None:
    """Two well-formed entries: the second holds the planted id and draws one note with its own
    line, the first draws none, and the same text without the id draws nothing at all."""
    planted = {
        "the body": _learnings_with("plain", f"seen in {_PLANTED_SESSION_ID} once"),
        "the body in upper case": _learnings_with(
            "plain", f"seen in {_PLANTED_SESSION_ID.upper()} once"
        ),
        "the title": _learnings_with(
            "plain", "plain too", title=f"Found in {_PLANTED_SESSION_ID}"
        ),
        "the body twice and the title": _learnings_with(
            "plain",
            f"{_PLANTED_SESSION_ID} and {_PLANTED_SESSION_ID.upper()}",
            title=f"Found in {_PLANTED_SESSION_ID}",
        ),
        "a fenced line": _learnings_with("plain", "plain too")
        + f"\n```text\nresume {_PLANTED_SESSION_ID}\n```\n",
    }[place]
    assert _PLANTED_SESSION_ID in planted.lower()
    assert checks.lint_learnings(_learnings_with("plain", "plain too"), "x.md") == []

    findings = checks.lint_learnings(planted, "x.md")

    assert [(f.line, f.note) for f in findings] == [(_entry_line(planted, 2), True)]
    assert _PLANTED_SESSION_ID.lower() not in findings[0].message.lower(), (
        "the note repeats the token it reports"
    )
    without = planted.replace(_PLANTED_SESSION_ID.upper(), _NO_ID).replace(
        _PLANTED_SESSION_ID, _NO_ID
    )
    assert checks.lint_learnings(without, "x.md") == []


@pytest.mark.parametrize(
    "near_miss",
    [
        "0123456789abcdef" * 2 + "01234567",
        "2026-08-22",
        "2026-08-22T10:15:30",
        "-".join(("12345678", "1234", "0abc", "8abc", "123456789abc")),
        "-".join(("12345678", "1234", "9abc", "8abc", "123456789abc")),
        "-".join(("12345678", "1234", "4abc", "7abc", "123456789abc")),
        "-".join(("12345678", "1234", "4abc", "cabc", "123456789abc")),
        _PLANTED_SESSION_ID + "0",
        "0" + _PLANTED_SESSION_ID,
    ],
    ids=[
        "a 40-character commit id",
        "a date",
        "a date and time",
        "a UUID-like token with version digit 0",
        "a UUID-like token with version digit 9",
        "a UUID-like token with variant digit 7",
        "a UUID-like token with variant digit c",
        "the id with one more digit after it",
        "the id with one more digit before it",
    ],
)
def test_a_token_near_the_session_id_shape_draws_no_note(near_miss: str) -> None:
    """The planted id fires in the same text, in the second entry, so the third entry's silence
    is the token's and not the check's."""
    text = _learnings_with(
        "plain", f"seen in {_PLANTED_SESSION_ID}", f"seen in {near_miss} once"
    )

    findings = checks.lint_learnings(text, "x.md")

    assert [(f.line, f.note) for f in findings] == [(_entry_line(text, 2), True)]


def test_the_session_id_note_neither_hides_nor_replaces_a_finding_the_lint_already_reports() -> (
    None
):
    """The planted entry also lacks a required field. What fails the run is exactly what fails it
    for the same text without the id, and the note is there as well."""
    broken = _planted_entry_without_its_impact(
        _learnings_with("plain", f"seen in {_PLANTED_SESSION_ID}")
    )

    with_id = checks.lint_learnings(broken, "x.md")
    without_id = checks.lint_learnings(
        broken.replace(_PLANTED_SESSION_ID, _NO_ID), "x.md"
    )

    assert without_id and not [f for f in without_id if f.note]
    assert [f for f in with_id if not f.note] == without_id
    assert [(f.line, f.note) for f in with_id if f.note] == [
        (_entry_line(broken, 2), True)
    ]


def test_lint_learnings_prints_the_session_id_note_and_keeps_its_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Through the command: the note alone leaves the exit code at 0; beside a missing field the
    exit code is 1 as it is today, the missing-field line is printed and the note is too."""
    sound = _learnings_with("plain", f"seen in {_PLANTED_SESSION_ID}")
    broken = _planted_entry_without_its_impact(sound)
    line = _entry_line(sound, 2)

    def lines_of(root: Path) -> list[str]:
        """The printed lines that name the planted entry's line, without their location."""
        where = checks.display_path(checks.target_path("learnings", root), root)
        prefix = f"{where}:{line}: "
        printed = capsys.readouterr().out.splitlines()
        assert _PLANTED_SESSION_ID not in "\n".join(printed)
        return [
            text.removeprefix(prefix) for text in printed if text.startswith(prefix)
        ]

    first = _project(tmp_path / "sound", learnings=sound)
    assert main(["lint", "learnings", "--project", str(first)]) == 0
    notes = lines_of(first)
    assert len(notes) == 1 and not notes[0].startswith("ERROR ")

    second = _project(tmp_path / "broken", learnings=broken)
    assert main(["lint", "learnings", "--project", str(second)]) == 1
    printed = lines_of(second)
    assert sorted(printed) == sorted(
        ["ERROR entry missing required field 'Impact'", notes[0]]
    )


# --- hand-offs ----------------------------------------------------------------------------


def test_a_conforming_handoff_passes() -> None:
    assert checks.lint_handoff(_GOOD_HANDOFF, "h.md") == []


def test_a_wrapped_bullet_keeps_the_expected_result_on_its_second_line() -> None:
    """A long command wraps, so its `-> result` sits on the CONTINUATION line.

    Reading only the first line of each bullet reports "no expected result" against an
    entry that has one. That punishes wrapping, which trains authors either to write
    unreadably long lines or to stop reading the linter.
    """
    text = _GOOD_HANDOFF.replace(
        "- `git status --short` -> clean tree",
        "- `git status --short --untracked-files=no` against a tree no peer"
        + chr(10)
        + "  session is writing -> clean tree",
    )

    assert checks.lint_handoff(text, "h.md") == []


def test_joining_a_wrapped_bullet_does_not_blind_the_missing_result_check() -> None:
    """The negative control for the join: a bullet with NO arrow anywhere still fails.

    A fix that only silences findings is worse than the defect it replaced.
    """
    text = _GOOD_HANDOFF.replace(
        "- `git status --short` -> clean tree",
        "- `git status --short --untracked-files=no` against a tree no peer"
        + chr(10)
        + "  session is writing, with no expected result stated at all",
    )

    messages = [f.message for f in checks.lint_handoff(text, "h.md")]
    assert any("no expected result" in m for m in messages)


def test_a_blank_line_closes_a_bullet_so_a_later_paragraph_is_not_absorbed() -> None:
    """Absorption must stop at the blank line, or an unrelated paragraph can supply
    the arrow a bullet is missing and the check passes on someone else's text."""
    text = _GOOD_HANDOFF.replace(
        "- `git status --short` -> clean tree",
        "- `git status --short`"
        + chr(10) * 2
        + "  an unrelated paragraph that happens to contain -> an arrow",
    )

    messages = [f.message for f in checks.lint_handoff(text, "h.md")]
    assert any("no expected result" in m for m in messages)


def test_a_handoff_missing_a_required_section_is_reported() -> None:
    text = _GOOD_HANDOFF.replace(
        "## Status\nin-progress. The second half is not done.\n", ""
    )
    messages = [f.message for f in checks.lint_handoff(text, "h.md")]

    assert "missing required section '## Status'" in messages


def test_a_duplicated_handoff_section_is_reported() -> None:
    """The second `## Status` would otherwise hide the first from every check."""
    messages = [
        f.message
        for f in checks.lint_handoff(_GOOD_HANDOFF + "\n## Status\nblocked\n", "h.md")
    ]

    assert any("duplicate section '## Status'" in m for m in messages)


def test_a_prose_precondition_is_rejected() -> None:
    """Prose state claims are the unreliable brief this contract exists to stop."""
    text = _GOOD_HANDOFF.replace(
        "- `git status --short` -> clean tree", "- make sure the tree is clean"
    )
    messages = [f.message for f in checks.lint_handoff(text, "h.md")]

    assert any("prose, not a runnable command" in m for m in messages)


def test_a_command_without_an_expected_result_is_rejected() -> None:
    text = _GOOD_HANDOFF.replace("- `pytest -q` -> 0 failed", "- `pytest -q`")
    messages = [f.message for f in checks.lint_handoff(text, "h.md")]

    assert any("no expected result" in m for m in messages)


def test_a_handoff_with_no_git_resolvable_anchor_is_rejected() -> None:
    """A hand-off is normally gitignored, so facts held only there lose the work."""
    text = _GOOD_HANDOFF.replace(
        "- branch `feature/thing`\n- charter `tasks/TECH-thing.md`",
        "It is all in my head.",
    )
    messages = [f.message for f in checks.lint_handoff(text, "h.md")]

    assert any("no git-resolvable reference" in m for m in messages)


def test_a_status_outside_the_vocabulary_is_rejected() -> None:
    text = _GOOD_HANDOFF.replace(
        "in-progress. The second half is not done.", "mostly fine"
    )
    messages = [f.message for f in checks.lint_handoff(text, "h.md")]

    assert any("must state one of" in m for m in messages)


_STATUS_WORDS = "'## Status' must state one of"


def _with_status(body: str) -> str:
    """`_GOOD_HANDOFF` with `body` as the text of its `## Status`, its last section."""
    text = _GOOD_HANDOFF.replace("in-progress. The second half is not done.\n", body)
    assert text != _GOOD_HANDOFF, "the plant must change the status"
    return text


def _status_findings_of(text: str) -> list[checks.LintFinding]:
    return [f for f in checks.lint_handoff(text, "h.md") if _STATUS_WORDS in f.message]


def test_a_status_word_lower_in_the_section_does_not_pass_its_first_line() -> None:
    first = "**Status:** done - shipped"
    text = _with_status(f"{first}\n\nThe build is green and building is not blocked.\n")

    found = _status_findings_of(text)

    assert [f.line for f in found] == [text.splitlines().index(first) + 1]
    assert not found[0].note
    assert found[0].message.endswith(", found 'done'"), found[0].message


@pytest.mark.parametrize("after", ["", " - the rest of the line", ".", ":", ","])
@pytest.mark.parametrize("label", ["", "**Status:** ", "**Status:**"])
@pytest.mark.parametrize("word", ["in-progress", "blocked", "ready-for-review"])
def test_each_status_word_opens_the_section_with_or_without_its_label(
    word: str, label: str, after: str
) -> None:
    assert _status_findings_of(_with_status(f"{label}{word}{after}\n")) == []


@pytest.mark.parametrize(
    ("first", "found"),
    [
        ("in-progressive", "'in-progressive'"),
        ("**Status:** in-progressive work", "'in-progressive'"),
        ("**Status:**", "nothing"),
        ("x" * 50, repr("x" * 40)),
        ("**done**", "'done'"),
    ],
)
def test_a_first_line_that_does_not_open_with_a_status_word_fails_at_that_line(
    first: str, found: str
) -> None:
    text = _with_status(f"\n{first}\nblocked\n")

    found_at = [
        (f.line, f.message.endswith(f", found {found}"))
        for f in _status_findings_of(text)
    ]

    assert found_at == [(text.splitlines().index(first) + 1, True)]


@pytest.mark.parametrize(
    "first",
    ["**ready-for-review.**", "**blocked**", "**Status:** **in-progress** - the rest"],
)
def test_a_status_word_wrapped_in_bold_is_read_as_the_word(first: str) -> None:
    assert _status_findings_of(_with_status(f"{first}\n")) == []


def test_a_no_break_space_after_a_status_word_ends_the_word() -> None:
    assert (
        _status_findings_of(_with_status("**Status:** in-progress\u00a0- the rest\n"))
        == []
    )


def _reason_notes(text: str) -> list[checks.LintFinding]:
    return [f for f in checks.lint_handoff(text, "h.md") if "no reason" in f.message]


@pytest.mark.parametrize(
    "body",
    [
        "blocked",
        "**Status:** blocked",
        "**blocked.**",
        "**Status:** blocked -",
        "blocked: <what it waits for>",
        "blocked: <owner: what it waits for>",
        "**Status:** blocked\n\n- Gates: `pytest -q` done\n- **Not done:** the review",
        "**Status:** blocked\n- Gates: `pytest -q` done",
        "**Status:** blocked\n**Not done:** the review",
        "**Status:** blocked\n1. Gates: `pytest -q` done",
        "**Status:** blocked\n  - Gates: `pytest -q` done",
        "**Status:** blocked\n### Gates\n`pytest -q` done",
        "**Status:** blocked\n\n- Blocked on: <a decision or an event, if any,\n  and its step>",
        "**Status:** blocked\n\n- Blocked on:\n- **Not done:** the review",
        "**Status:** blocked\n\n- Blocked on: <a decision, if any>\n- **Not done:** the review",
        "**Status:** blocked\n\n  - Blocked on:\n  - Gates: `pytest -q` done",
        "**Status:** blocked\n\n- Blocked on:\n- Gates:\n  - `pytest -q` done",
        "**Status:** blocked\n\n- **Blocked on:**\n1. Gates: `pytest -q` done",
        "**Status:** blocked\n\n- Blocked on:\n### Gates\n`pytest -q` done",
        "**Status:** blocked\n\n- Blocked on:\n\nThe tests are green.",
        "**Status:** blocked\n\n**Blocked on:**\n**Not done:** the review",
        "**Status:** blocked\n\n### Blocked on\n\n### Gates\n`pytest -q` done",
        "**Status:** blocked\nBlocked on:",
        "blocked\n\nThe build is not blocked on anything we know.",
    ],
)
def test_a_blocked_status_with_no_reason_behind_it_draws_one_note(body: str) -> None:
    """The next reader learns that the work stopped and not what would lift it. It is a note at
    the status line, never a finding, and the status word passes as before."""
    text = _with_status(f"\n{body}\n")

    (note,) = _reason_notes(text)

    assert note.note
    assert note.line == text.splitlines().index(body.splitlines()[0]) + 1
    assert _status_findings_of(text) == []


@pytest.mark.parametrize(
    "body",
    [
        "blocked - the owner has not chosen the base",
        "**Status:** blocked: no sign-in on this machine",
        "**blocked** (waits for the review)",
        "**Status:** blocked\nThe owner has not chosen the base.",
        "**Status:** blocked\n#12 has to merge first.",
        "**Status:** blocked\n\n- Blocked on: the owner's answer",
        "**Status:** blocked\n\n- **Blocked on:**\n  - the owner's answer",
        "**Status:** blocked\n\n- blocked on: the owner's answer",
        "**Status:** blocked\n\n1. Blocked on: the owner's answer",
        "**Status:** blocked\n\n- **Blocked on:**\nthe owner's answer",
        "**Status:** blocked\n\n- Blocked on:\n\n  the owner's answer",
        "**Status:** blocked\n\n- Blocked on:\n  **the owner** has to choose the base",
        "**Status:** blocked\n\n  - Blocked on:\n\t- the owner's answer",
        "**Status:** blocked\n\n**Blocked on:**\n\n- the owner's answer",
        "**Status:** blocked\n\n### Blocked on\nThe owner's answer.",
        "**Status:** blocked\n\n- Blocked on:\n- Gates: done\n- Blocked on:\n  the owner",
        "**Status:** blocked: <https://example.com/org/repo/issues/12>",
        "**Status:** blocked\n\n- Blocked on: <owner@example.com>",
        "in-progress",
        "ready-for-review",
        "in-progress - blocked",
        "stuck",
    ],
)
def test_a_reason_or_another_status_draws_no_note_on_the_reason(body: str) -> None:
    """The reason stands behind the word, in its paragraph, or on the template's `Blocked on:`
    line with the lines that belong to it, be it an item of a list or a label."""
    assert _reason_notes(_with_status(f"{body}\n")) == []


def test_the_lint_prints_the_missing_reason_as_a_note_and_still_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    where = ".ai/handoffs/2026-08-22-thing.md"
    text = _with_status("**Status:** blocked\n")
    _write(root / where, text)

    for named in ((), (where,)):
        code, out = _lint_lines(capsys, root, "handoffs", *named)

        line = _line_of(text, "**Status:** blocked")
        (note,) = [entry for entry in out if entry.startswith(f"{where}:{line}: ")]
        assert note.startswith(f"{where}:{line}: NOTE: ") and "no reason" in note
        assert (code, out[-1]) == (0, "LINT PASSED (0 finding(s))")


def test_a_status_section_with_no_line_fails_at_line_one() -> None:
    found_at = [
        (f.line, f.message.endswith(", found nothing"))
        for f in _status_findings_of(_with_status("\n"))
    ]

    assert found_at == [(1, True)]


def test_handoff_examples_inside_html_comments_are_ignored() -> None:
    """Comments hold deliberately-bad teaching examples, but line numbers must stay true."""
    text = _GOOD_HANDOFF.replace(
        "## Scope", "<!--\n## Status\nnot a real section\n-->\n\n## Scope"
    )
    assert checks.lint_handoff(text, "h.md") == []


# What the comment blanker must return, as the pattern it replaced read it: the oracle of the tests
# below. It runs on short texts only, because its time grows with the square of the openers that
# follow the last closer.
_COMMENT_ORACLE_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def _blanked_by_the_pattern(text: str) -> str:
    return _COMMENT_ORACLE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


# Each case is one edge of what a comment is; the same list is kept beside the session extractor's
# own copy of the blanker.
_COMMENT_EDGE_CASES = (
    pytest.param("", id="empty text"),
    pytest.param("plain text\nwith no comment\n", id="no comment"),
    pytest.param("a <!-- b --> c\n", id="one comment"),
    pytest.param("a <!--\nb\r\nc\n--> d\ne\n", id="newlines and a CRLF in a comment"),
    pytest.param("a <!--> b\n", id="an opener whose dashes end in a bracket"),
    pytest.param("a <!---> b\n", id="an opener and three dashes"),
    pytest.param("a <!----> b\n", id="the shortest comment"),
    pytest.param("a <!-- b <!-- c --> d -->\n", id="an opener inside a comment"),
    pytest.param("<!-- a --> b <!-- c --> d\n", id="two comments on one line"),
    pytest.param("a <!-- b\nc <!-- d --> e\n", id="an opener before a closed comment"),
    pytest.param("a <!-- b --> c <!-- d\ne\n", id="an opener with no closer after one"),
    pytest.param("a --> b\n", id="a closer with no opener"),
)


@pytest.mark.parametrize("text", _COMMENT_EDGE_CASES)
def test_the_comment_blanker_reads_each_edge_case_as_the_pattern_did(text: str) -> None:
    blanked = checks.blank_html_comments(text)

    assert blanked == _blanked_by_the_pattern(text)
    assert blanked.count("\n") == text.count("\n"), "a line number moved"


def test_the_comment_blanker_equals_the_pattern_on_every_short_text() -> None:
    """Every text of 0 to 7 characters over the four characters of a comment's marks and a
    newline, compared with the pattern one by one."""
    alphabet = "<!->\n"
    texts = [""]
    longest = [""]
    for _ in range(7):
        longest = [text + mark for text in longest for mark in alphabet]
        texts.extend(longest)
    assert len(texts) == (len(alphabet) ** 8 - 1) // (len(alphabet) - 1)

    differ = [
        text
        for text in texts
        if checks.blank_html_comments(text) != _blanked_by_the_pattern(text)
    ]

    assert differ == [], differ[:5]


def test_a_note_of_many_unclosed_comment_openers_is_read_in_linear_time() -> None:
    """A valid ledger, one closed comment holding a ledger line that must not be read, then
    20,000 openers with no closer. The pattern this replaced took about 3 s on it."""
    text = (
        "# Hand-off: example-task\n\n<!--\nTask: commented-out\n-->\n"
        "Task: example-task\nSessions: example-session-id\n"
        + "<!--" * 20_000
        + "\n\n## Scope\nThe one slice.\n"
    )

    started = time.perf_counter()
    ledger = checks.parse_handoff_ledger(text)
    took = time.perf_counter() - started

    assert ledger["Task"] == "example-task"
    assert ledger["Sessions"] == "example-session-id"
    assert took < 1.0, f"{took:.1f} s for 20,000 openers with no closer"


def test_a_missing_handoff_directory_is_a_no_op(tmp_path: Path) -> None:
    """A project with no hand-offs yet must not fail its lint."""
    findings, scanned = checks.lint_handoff_dir(_project(tmp_path))

    assert findings == []
    assert scanned == 0


def test_a_readme_in_the_handoff_directory_is_not_linted(tmp_path: Path) -> None:
    """A directory note is not a hand-off."""
    root = _project(tmp_path)
    _write(root / ".ai" / "handoffs" / "README.md", "# What lives here\n")
    _write(root / ".ai" / "handoffs" / "2026-08-22-x.md", _GOOD_HANDOFF)

    findings, scanned = checks.lint_handoff_dir(root)
    assert findings == []
    assert scanned == 1


def test_anchor_resolution_is_off_unless_requested(tmp_path: Path) -> None:
    """It shells out per anchor, so the caller opts in; and it only ever adds notes."""
    root = _project(tmp_path)
    text = _GOOD_HANDOFF.replace("`feature/thing`", "`deadbee`")
    _write(root / ".ai" / "handoffs" / "2026-08-22-x.md", text)

    assert checks.lint_handoff_dir(root)[0] == []

    findings, _ = checks.lint_handoff_dir(root, resolve_anchors=True)
    assert all(f.note for f in findings), "anchor resolution must never fail a run"


def test_anchor_resolution_accepts_any_object_git_has_and_tests_head_for_real(
    tmp_path: Path,
) -> None:
    """A tree id, a blob id and `<rev>:<path>` are objects git has, and a committed file
    that was deleted from disk is still in HEAD -- all four used to draw a "does not
    resolve" note because only the disk and the commit test were consulted. `deadbee` and
    a path that exists nowhere are the negative controls: they prove the probe still runs
    and still says no."""
    repo = _git_repo(tmp_path / "repo")
    _write(repo / "d" / "a.md", "a\n")
    _write(repo / "d" / "b.md", "b\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")
    tree = _git(repo, "rev-parse", "HEAD:d")
    blob = _git(repo, "rev-parse", "HEAD:d/a.md")
    (repo / "d" / "b.md").unlink()

    resolving = [tree, blob, "HEAD:d/a.md", "d/b.md"]
    dead = ["deadbee", "d/absent.md"]
    anchors = "\n".join(f"- `{token}`" for token in [*resolving, *dead])
    text = _GOOD_HANDOFF.replace(
        "- branch `feature/thing`\n- charter `tasks/TECH-thing.md`", anchors
    )

    findings = checks.lint_handoff(text, "h.md", repo)

    assert [f for f in findings if not f.note] == []
    notes = [f.message for f in findings if f.note]
    for token in resolving:
        assert not any(f"anchor {token!r} " in m for m in notes), (token, notes)
    for token in dead:
        assert any(f"anchor {token!r} " in m for m in notes), (token, notes)


def test_anchor_resolution_costs_at_most_four_git_calls_and_only_when_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The probe shells out per anchor, so its cost is part of the contract: one more call
    than before at most, none unless the caller opted in -- and the token goes after `--`,
    so an anchor that starts with a dash is an object name and never a git option. No real
    token tells those two forms apart, which is why the recorded argv is what is checked."""
    calls: list[list[str]] = []

    def fake_run(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        is_repo_check = args[1:3] == ["rev-parse", "--git-dir"]
        return subprocess.CompletedProcess(args, 0 if is_repo_check else 1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    text = _GOOD_HANDOFF.replace(
        "- branch `feature/thing`\n- charter `tasks/TECH-thing.md`", "- `-x/y`"
    )

    assert checks.lint_handoff(text, "h.md") == [], "no root, so nothing is resolved"
    assert calls == []

    findings = checks.lint_handoff(text, "h.md", tmp_path)

    assert [f.note for f in findings] == [True], "nothing resolved, so one note"
    assert len(calls) == 4, [" ".join(call[1:]) for call in calls]
    probes = [call for call in calls if call[1] == "cat-file"]
    assert [call[-2:] for call in probes] == [["--", "-x/y"], ["--", "HEAD:-x/y"]]


# --- the citation grammar, and the anchor probe that reads through it ---------------------

# citation-resolver#TC-16: one look-alike a row, each held in the sentence the control is
# held in, so a quiet row is quiet because of what it holds, not because nothing is read.
_HOLDING = "The run saw {} and went on."
_CONTROL_CITATION = "docs/a.md:3"
_NOT_CITATIONS = (
    "localhost:8080",
    "127.0.0.1:8080",
    "18:03",
    "python:3.11",
    "OO:src/x.rs#L4-L26",
    "spec.md#risk-assessment",
    "AC-07",
    "Makefile:12",
    "4be65a6:plugins/x.py",
    "sha256:" + "0123456789abcdef" * 4,
)

# citation-resolver#TC-35 and #TC-36: the anchors of two hand-offs, `<A>` standing for the
# commit that holds `docs/a.md`. The fourth names a file with no extension, which the
# grammar does not read: it resolves only while such a token still loses a trailing `:N`.
_ANCHORS_OF_EXISTING_FILES = (
    "docs/a.md:2-4",
    "<A>:docs/a.md:2-4",
    "wt:notes/u.md:3",
    "scripts/run:12",
)
_ANCHORS_OF_MISSING_FILES = ("docs/b.md:2-4", "<A>:docs/b.md:2-4", "wt:notes/x.md:3")
_DEAD_ANCHOR = "deadbee"


@pytest.mark.parametrize("lookalike", _NOT_CITATIONS)
def test_prose_that_only_looks_like_a_citation_is_not_read_as_one(
    lookalike: str,
) -> None:
    """A host and port, an address, a time, a version, an alias a document defines for
    itself, a section link, an id, a file name with no extension, a commit and path with
    no line, and a digest: a grammar that read any of them would draw a finding wherever
    one is mentioned."""
    assert checks.scan_citations(_HOLDING.format(lookalike)) == []


def test_the_control_in_the_same_sentence_is_read_as_one_plain_citation() -> None:
    """The rows above prove nothing until the scan is seen to read: the same sentence
    around a real citation gives it back, with its parts and the place it sits at."""
    sentence = _HOLDING.format(_CONTROL_CITATION)

    found = checks.scan_citations(sentence)

    assert len(found) == 1, found
    citation = found[0]
    assert citation.form is checks.CitationForm.PLAIN
    assert citation.text == _CONTROL_CITATION
    assert sentence[citation.start : citation.end] == _CONTROL_CITATION
    assert (citation.path, citation.first_line, citation.last_line) == (
        "docs/a.md",
        3,
        3,
    )


# citation-resolver#TC-42, the real-data trial of 2026-12-03: a path written with a placeholder
# (`<name>`) or a glob star names no file the grammar reads, and the part after the placeholder
# or the star surfaced as a path of its own. A tail that is only an extension read as a citation
# of a file named `.md`: 13 false `missing-file` findings over three real documents. The names
# here are synthetic.
_PATH_PATTERNS = (
    "notes/2026-01-01-from-<author>.md:168-188",
    "wt:tmp/sessions/<session-id>.md:590-590",
    "notes/2026-01-01-*.md:10",
)
# The same marks around a real path leave it a citation, and so does a dotfile: only a bare
# extension that follows a star or a placeholder a path holds is dropped.
_MARKS_AROUND_A_CITATION = (
    ("**docs/a.md:3**", "docs/a.md:3"),
    ("*docs/a.md:3*", "docs/a.md:3"),
    ("<code>docs/a.md:3</code>", "docs/a.md:3"),
    ("first line<br>docs/a.md:3", "docs/a.md:3"),
    ("**.gitignore:5**", ".gitignore:5"),
    (".gitignore:5", ".gitignore:5"),
)


@pytest.mark.parametrize("pattern", _PATH_PATTERNS)
def test_the_tail_of_a_path_pattern_is_not_read_as_a_citation(pattern: str) -> None:
    """Each pattern is held in the sentence the control is held in, beside the control, so the
    scan is seen to read: it gives back the control and nothing of the pattern."""
    sentence = _HOLDING.format(f"{pattern} and {_CONTROL_CITATION}")

    assert [c.text for c in checks.scan_citations(sentence)] == [_CONTROL_CITATION]


@pytest.mark.parametrize(("wrapped", "expected"), _MARKS_AROUND_A_CITATION)
def test_marks_around_a_real_path_leave_it_a_citation(
    wrapped: str, expected: str
) -> None:
    """The rule is about a bare extension after a star or a placeholder, not about the marks:
    bold, emphasis, a tag or a line break before a path are all read, and so is a dotfile after
    bold, which a star that no path character precedes does not turn into a pattern."""
    found = checks.scan_citations(_HOLDING.format(wrapped))

    assert [c.text for c in found] == [expected]


# Emphasis written with underscores. `_` is a letter to a regular expression, so a mark after the
# lines hid the citation: it was neither read nor counted, and a document with a dead line in it
# passed. With one before it too, no text says whether that one is a mark or the name's.
_COMMIT_ID = "0123456789abcdef" * 2 + "01234567"
_DIRECTLY_IN_UNDERSCORES = (
    ("_docs/a.md:3_", "_docs/a.md:3"),
    ("__docs/a.md:3__", "__docs/a.md:3"),
    ("(_docs/a.md:2-10_).", "_docs/a.md:2-10"),
    ("..._docs/a.md:3_", "..._docs/a.md:3"),
    ("__Decided: see _docs/a.md:3___", "_docs/a.md:3"),
    ("_see __docs/a.md:3___", "__docs/a.md:3"),
    ("___docs/a.md:3_ holds it__", "___docs/a.md:3"),
    ("__config.yml:3_", "__config.yml:3"),
    ("_see _config.yml:3_", "_config.yml:3"),
    ("_see \\_config.yml:3_", "\\_config.yml:3"),
    ("_see __init__.py:3_", "__init__.py:3"),
    ("_4be65a6:docs/a.md:3_", "_4be65a6:docs/a.md:3"),
    ("4be65a6:_docs/a.md:3_", "4be65a6:_docs/a.md:3"),
    ("_wt:docs/a.md:3_", "_wt:docs/a.md:3"),
    ("_main:docs/a.md:3_", "_main:docs/a.md:3"),
    ("_@docs/a.md:3_", "_@docs/a.md:3"),
    ("_:3_", "_:3"),
    ("_deploy@box:docs/a.md:99_", "_deploy@box:docs/a.md:99"),
    (
        f"_https://github.com/o/r/blob/{_COMMIT_ID}/docs/a.md#L3C5-L4C2_",
        f"https://github.com/o/r/blob/{_COMMIT_ID}/docs/a.md#L3C5-L4C2",
    ),
    (
        "__https://gitlab.example/x/y/-/blob/main/a.md#L3__",
        "https://gitlab.example/x/y/-/blob/main/a.md#L3",
    ),
)
# With an underscore on one side only, or with one inside the path, there is nothing to guess.
_NOT_DIRECTLY_IN_UNDERSCORES = (
    ("_see docs/a.md:3_", ["docs/a.md:3"]),
    ("__see docs/a.md:3-10__", ["docs/a.md:3-10"]),
    ("_see docs/_config.yml:3_", ["docs/_config.yml:3"]),
    ("_see a__b.md:3_", ["a__b.md:3"]),
    ("_see :3_", [":3"]),
    ("_see deploy@box:docs/a.md:99_", ["deploy@box:docs/a.md:99"]),
    (
        "__see https://gitlab.example/x/y/-/blob/main/a.md#L3__",
        ["https://gitlab.example/x/y/-/blob/main/a.md#L3"],
    ),
    ("_docs/a.md:3 and docs/b.md:4_", ["_docs/a.md:3", "docs/b.md:4"]),
    ("_config.yml:3", ["_config.yml:3"]),
    ("_`_config.yml:3`_", ["_config.yml:3"]),
    ("__init__.py:3", ["__init__.py:3"]),
    ("_docs/a.md:name_", ["_docs/a.md:name_"]),
)


@pytest.mark.parametrize(("written", "text"), _DIRECTLY_IN_UNDERSCORES)
def test_a_citation_directly_in_underscore_emphasis_carries_no_part(
    written: str, text: str
) -> None:
    """It is found, so it can be counted, and it names no path, commit or line to check."""
    sentence = _HOLDING.format(written)

    (citation,) = checks.scan_citations(sentence)

    parts = (citation.path, citation.first_line, citation.commit, citation.ref)
    assert (citation.text, *parts) == (text, None, None, None, None)
    assert sentence[citation.start : citation.end] == text
    assert citation.form is checks.CitationForm.IN_EMPHASIS


@pytest.mark.parametrize(("written", "expected"), _NOT_DIRECTLY_IN_UNDERSCORES)
def test_a_citation_that_underscores_do_not_stand_directly_around_is_read(
    written: str, expected: list[str]
) -> None:
    sentence = _HOLDING.format(written)

    found = checks.scan_citations(sentence)

    assert [c.text for c in found] == expected
    assert [sentence[c.start : c.end] for c in found] == expected
    assert all(c.first_line or c.name for c in found)


@pytest.mark.parametrize("written", ["docs/a.md:3_x", "docs/a.md:12_000", "_:3_x"])
def test_a_number_that_goes_on_after_an_underscore_is_no_line(written: str) -> None:
    assert checks.scan_citations(_HOLDING.format(written)) == []


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param("_" * 100000 + ":", id="a run of underscores"),
        pytest.param("a.md:3" + "_" * 100000 + "x", id="a line and a run of them"),
        pytest.param("_a.md:3_ " * 20000, id="many tokens in emphasis"),
        pytest.param("_a.md:3_x" * 12000, id="many tokens that go on"),
        pytest.param("__a" * 30000 + ".md:3_", id="a name of many parts"),
    ],
)
def test_a_hostile_run_of_underscores_is_scanned_in_linear_time(hostile: str) -> None:
    """The rows end in no citation, or in many. The one after the run is the control that the scan
    did read."""
    started = time.perf_counter()
    found = checks.scan_citations(f"{hostile} docs/a.md:3")
    elapsed = time.perf_counter() - started

    assert found[-1].text == "docs/a.md:3"
    assert elapsed < 1.0, f"{elapsed:.1f} seconds"


# citation-resolver#CH-04, R2-1: a path written with backslashes is ONE token, the whole path. `\` joins the segments of a path as `/` does, and a path may start from
# a root or a drive of either kind. Read as the grammar used to read it, only the part after the
# last backslash was a citation, a plain one relative to the project root: a document that cited
# a file outside the project, written the way Windows prints it, was read as a citation of
# whatever file at the root bore the last segment's name, and passed. Each row is written with
# `/` and made a Windows form here, so that no source line holds a drive-letter path.


def _windows_form(path: str) -> str:
    return path.replace("/", _SEP)


_BACKSLASH_PATHS = (
    pytest.param(_windows_form("C:/work/x/a.md"), id="a drive"),
    pytest.param(_windows_form("../x.md"), id="a parent segment"),
    pytest.param(_windows_form("./docs/a.md"), id="the current folder"),
    pytest.param(_windows_form("//server/share/x.md"), id="a share"),
    pytest.param(_windows_form("docs/a.md"), id="a relative path"),
    pytest.param(_windows_form("/x.md"), id="a root"),
    pytest.param(_windows_form("C://work//x//a.md"), id="doubled backslashes"),
    pytest.param("docs" + _SEP + "sub/a.md", id="both separators"),
)


@pytest.mark.parametrize("path", _BACKSLASH_PATHS)
def test_a_path_written_with_backslashes_is_one_citation_of_the_whole_path(
    path: str,
) -> None:
    """Held in the sentence the control is held in: one citation, its text the whole token, its
    path the whole path, and the anchor probe's reading (`read_citation`, which takes a token
    only when the grammar reads all of it) the same."""
    token = f"{path}:3"
    sentence = _HOLDING.format(token)

    found = checks.scan_citations(sentence)

    assert [c.text for c in found] == [token]
    (citation,) = found
    assert citation.form is checks.CitationForm.PLAIN
    assert sentence[citation.start : citation.end] == token
    assert (citation.path, citation.first_line, citation.last_line) == (path, 3, 3)
    whole = checks.read_citation(token)
    assert whole is not None and whole.path == path


@pytest.mark.parametrize(
    ("pin", "form"),
    [
        ("4be65a6", checks.CitationForm.COMMIT_PINNED),
        ("wt", checks.CitationForm.WORKING_TREE),
        ("main", checks.CitationForm.MOVING_REF),
    ],
)
def test_a_pin_in_front_of_a_backslash_path_leaves_the_path_whole(
    pin: str, form: checks.CitationForm
) -> None:
    path = _windows_form("docs/a.md")
    token = f"{pin}:{path}:3"

    found = checks.scan_citations(_HOLDING.format(token))

    assert [(c.text, c.form, c.path) for c in found] == [(token, form, path)]


@pytest.mark.parametrize(
    ("written", "read"),
    [
        pytest.param(
            "%USERPROFILE%" + _windows_form("/x.md"),
            _windows_form("/x.md"),
            id="after an environment variable",
        ),
        pytest.param(
            _windows_form("C:/a(1)/x.md"),
            _windows_form("/x.md"),
            id="after a character the grammar does not read",
        ),
    ],
)
def test_a_windows_path_a_foreign_character_interrupts_is_read_from_its_last_backslash(
    written: str, read: str
) -> None:
    """The part a `%` or a `(` breaks off is no citation of its own, and what follows it keeps the
    backslash in front of it: the path is `\\x.md`, which the resolver refuses for the backslash,
    and never `x.md`, a file that the project root may hold."""
    found = checks.scan_citations(_HOLDING.format(f"{written}:3"))

    assert [(c.text, c.path) for c in found] == [(f"{read}:3", read)]


@pytest.mark.parametrize(
    "path", ["C:/x/a.md", "../x.md", "docs/a.md", "/x.md"], ids=str
)
def test_the_control_a_path_written_with_slashes_is_read_whole_as_before(
    path: str,
) -> None:
    """The rows above prove nothing until the scan is seen to read: the same four paths written
    with `/` come back whole, so the backslash rows are quiet about nothing else."""
    found = checks.scan_citations(_HOLDING.format(f"{path}:3"))

    assert [(c.text, c.path) for c in found] == [(f"{path}:3", path)]


def test_a_pinned_url_path_is_joined_by_slashes_only() -> None:
    """A URL's path is no Windows path: a backslash in it is not a separator the grammar reads,
    so the URL stays what it was, a line URL of another shape that is left to the reader, and
    the same URL written with `/` is still the pinned URL it is."""
    base = "https://github.com/o/r/blob/4be65a6"

    slashed = checks.scan_citations(f"{base}/docs/a.md#L3")
    backslashed = checks.scan_citations(f"{base}/docs{_SEP}a.md#L3")

    assert [c.form for c in slashed] == [checks.CitationForm.PINNED_URL]
    assert [c.form for c in backslashed] == [checks.CitationForm.OTHER_LINE_URL]


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param(("a" + _SEP) * 8000 + ":", id="single-letter segments"),
        pytest.param(_SEP * 10000 + ":", id="a run of backslashes"),
        pytest.param(("a" + _SEP * 2) * 4000 + ":", id="doubled backslashes"),
    ],
)
def test_a_hostile_run_of_backslashes_is_scanned_in_linear_time(hostile: str) -> None:
    """A path may start only where no path character precedes it, and `\\` is one: a token that
    could start after each backslash of a run is tried at every one of them, and the scan of a
    run of n of them is quadratic. Measured on 2026-12-03 (Windows 11, Python 3.11) over these
    three runs: 9.1, 9.2 and 6.6 seconds with that guard taken out of the pattern, and a few
    milliseconds each with it, so a limit of one second is one that no machine's speed crosses
    by accident. A citation after the run is the control that the scan did read."""
    started = time.perf_counter()
    found = checks.scan_citations(f"{hostile} docs/a.md:3")
    elapsed = time.perf_counter() - started

    assert [c.text for c in found] == ["docs/a.md:3"]
    assert elapsed < 1.0, f"{elapsed:.1f} seconds"


# citation-resolver#CH-05, R2-5: a range written with a typographic dash. A word processor, a
# rendered page and a copied table put an en dash (U+2013), an em dash (U+2014) or a minus sign
# (U+2212) between two line numbers, and each is the range dash. Read as the grammar used to read
# them, only the first number was the citation, so the end of a range was never checked and a
# dead range passed. The text of the citation keeps the dash it was written with. The escapes
# keep this file ASCII.
_RANGE_DASHES = (
    pytest.param("-", id="a hyphen, the control"),
    pytest.param("\u2013", id="an en dash"),
    pytest.param("\u2014", id="an em dash"),
    pytest.param("\u2212", id="a minus sign"),
)


@pytest.mark.parametrize("dash", _RANGE_DASHES)
def test_a_range_written_with_a_typographic_dash_is_read_as_a_range(dash: str) -> None:
    """Held in the sentence the control is held in: one citation whose text is the token as
    written, the dash included, and whose two lines are both read, the anchor probe's reading
    (`read_citation`) the same. The hyphen row is the control: it was read as a range before, so
    the dash rows are quiet about nothing else."""
    token = f"docs/a.md:3{dash}99"
    sentence = _HOLDING.format(token)

    found = checks.scan_citations(sentence)

    assert [c.text for c in found] == [token]
    (citation,) = found
    assert citation.form is checks.CitationForm.PLAIN
    assert sentence[citation.start : citation.end] == token
    assert (citation.path, citation.first_line, citation.last_line) == (
        "docs/a.md",
        3,
        99,
    )
    whole = checks.read_citation(token)
    assert whole is not None and (whole.first_line, whole.last_line) == (3, 99)


@pytest.mark.parametrize(
    ("prefix", "form"),
    [
        ("", checks.CitationForm.PLAIN),
        ("4be65a6:", checks.CitationForm.COMMIT_PINNED),
        ("wt:", checks.CitationForm.WORKING_TREE),
        ("main:", checks.CitationForm.MOVING_REF),
    ],
    ids=["plain", "commit-pinned", "working-tree", "moving ref"],
)
def test_the_typographic_dash_is_the_range_dash_in_every_form_that_holds_lines(
    prefix: str, form: checks.CitationForm
) -> None:
    token = f"{prefix}docs/a.md:3\u201399"

    (citation,) = checks.scan_citations(_HOLDING.format(token))

    assert (citation.text, citation.form) == (token, form)
    assert (citation.first_line, citation.last_line) == (3, 99)


def test_the_typographic_dash_is_the_range_dash_of_a_bare_line() -> None:
    (citation,) = checks.scan_citations(_HOLDING.format(":22\u201324"))

    assert citation.form is checks.CitationForm.BARE_LINE
    assert (citation.text, citation.first_line, citation.last_line) == (
        ":22\u201324",
        22,
        24,
    )


@pytest.mark.parametrize(
    "tail",
    ["\u2013", "\u2014 and on", "\u2212x", " \u2013 99", "\u2013\u2013 99"],
    ids=[
        "a dash alone",
        "a dash, then words",
        "a dash, then a letter",
        "spaced",
        "two dashes",
    ],
)
def test_a_dash_that_is_not_between_two_line_numbers_is_no_part_of_the_citation(
    tail: str,
) -> None:
    """The control of the rows above: a dash with no line number straight after it ends the
    citation where it ended, so only a range written as `N`, a dash, `M` reads as one."""
    found = checks.scan_citations(_HOLDING.format(f"docs/a.md:3{tail}"))

    assert [(c.text, c.last_line) for c in found] == [("docs/a.md:3", 3)]


def test_a_line_number_with_a_thousands_separator_is_read_as_its_first_group() -> None:
    """A limit `--help` and a task file's title paragraph name: `1,234` is line 1, and what
    follows the comma is prose. Pinned here so that the grammar and the two statements of the
    limit cannot drift apart."""
    (citation,) = checks.scan_citations(_HOLDING.format("docs/a.md:1,234"))

    assert (citation.text, citation.first_line, citation.last_line) == (
        "docs/a.md:1",
        1,
        1,
    )


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param("a\u2013" * 20000 + ":", id="dashes between letters"),
        pytest.param("3\u2013" * 20000 + ":", id="dashes between numbers"),
        pytest.param(":" + "3\u2014" * 20000, id="a colon, then dashed numbers"),
    ],
)
def test_a_hostile_run_of_typographic_dashes_is_scanned_in_linear_time(
    hostile: str,
) -> None:
    """The dashes joined the characters a token may hold, so a run of them is one run to scan.
    A citation after it is the control that the scan did read."""
    started = time.perf_counter()
    found = checks.scan_citations(f"{hostile} docs/a.md:3")
    elapsed = time.perf_counter() - started

    assert [c.text for c in found][-1] == "docs/a.md:3"
    assert elapsed < 1.0, f"{elapsed:.1f} seconds"


# citation-resolver#CH-05, R2-11: the `@` of an editor mention and of an SSH remote. Claude Code's
# file mention `@docs/a.md:3` was read as a citation of a path named `@docs/a.md`, a file that is
# missing wherever `docs/a.md` is there. An SSH remote written the scp way, as
# `git@github.com:owner/repo.git`, was read as the symbol anchor `git@github.com:owner`, counted as
# left to the reader and handed on as a reading task.
_MENTIONS = (
    pytest.param("@docs/a.md:3", "docs/a.md:3", ("docs/a.md", 3, 3), id="a line"),
    pytest.param("@docs/a.md:3-5", "docs/a.md:3-5", ("docs/a.md", 3, 5), id="a range"),
    pytest.param(
        "@./docs/a.md:3", "./docs/a.md:3", ("./docs/a.md", 3, 3), id="from this folder"
    ),
    pytest.param("@a.md:3", "a.md:3", ("a.md", 3, 3), id="a file at the root"),
    pytest.param("@/x.md:3", "/x.md:3", ("/x.md", 3, 3), id="a rooted path"),
)
# An `@` that does not begin the token is part of the path: a scope after a folder, an `@` inside a
# name, and a rooted path whose first segment is a scope.
_AT_INSIDE_A_PATH = (
    "node_modules/@scope/pkg/index.js",
    "packages/@scope/pkg/src/a.ts",
    "./@scope/a.md",
    "docs/@a.md",
    "foo@v2/notes.md",
    "icon@2x.png",
    "/@scope/x.js",
)
_SSH_REMOTES = (
    "git@github.com:owner/repo.git",
    "user@host.example:path/x.md",
    "deploy@host.example:releases/v1.2.md",
)
# A remote that ends in a line number is another host's line: counted as left to the reader, as a
# line URL of another host is, and given a reading task. (citation-resolver#CH-06, X3; the first row
# is the shape that was one of `_SSH_REMOTES` and was counted nowhere.)
_REMOTES_WITH_A_LINE = (
    pytest.param("user@host.example:path/x.md:3", (3, 3), id="a path and a line"),
    pytest.param("deploy@box:docs/a.md:99", (99, 99), id="a host with no dot"),
    pytest.param(
        "me@example.com:docs/a.md:3", (3, 3), id="a citation glued to an address"
    ),
    pytest.param("deploy@host.example:releases/v1.2.md:3-9", (3, 9), id="a range"),
)
_AROUND_A_REMOTE = ("{}", "`{}`", "({})", "{},", "{}.")


@pytest.mark.parametrize(("written", "text", "parts"), _MENTIONS)
def test_an_editor_mention_is_the_citation_of_the_path_it_mentions(
    written: str, text: str, parts: tuple[str, int, int]
) -> None:
    """The `@` of a mention is no part of the path: the citation is the one without it, its span
    leaves the `@` out, and a rooted path stays rooted, so the resolver still refuses it."""
    sentence = _HOLDING.format(written)

    found = checks.scan_citations(sentence)

    assert [c.text for c in found] == [text]
    (citation,) = found
    assert citation.form is checks.CitationForm.PLAIN
    assert sentence[citation.start : citation.end] == text
    assert (citation.path, citation.first_line, citation.last_line) == parts


@pytest.mark.parametrize("path", _AT_INSIDE_A_PATH)
def test_an_at_sign_that_does_not_begin_the_token_stays_in_the_path(path: str) -> None:
    """The control of the mention rows: only an `@` that begins the token is a mention, so each of
    these is one citation of the whole path, as it was read before."""
    token = f"{path}:3"

    found = checks.scan_citations(_HOLDING.format(token))

    assert [(c.text, c.path) for c in found] == [(token, path)]


def test_a_pin_in_front_of_a_path_that_begins_with_an_at_sign_keeps_the_path() -> None:
    """A pin says the rest is a path, so the rule is about the token that starts with `@`, not
    about the path after a pin: read without the `@`, this would be a plain citation of another
    file, at the working tree instead of at the commit."""
    token = "4be65a6:@types/x/index.d.ts:3"

    (citation,) = checks.scan_citations(_HOLDING.format(token))

    assert (citation.text, citation.form, citation.path) == (
        token,
        checks.CitationForm.COMMIT_PINNED,
        "@types/x/index.d.ts",
    )


@pytest.mark.parametrize("around", _AROUND_A_REMOTE)
@pytest.mark.parametrize("remote", _SSH_REMOTES)
def test_an_ssh_remote_is_no_citation_of_any_form(remote: str, around: str) -> None:
    """Neither a symbol anchor nor a plain citation. Each is held in the sentence the control is
    held in, beside the control, so the scan is seen to read: it gives back the control and
    nothing of the remote."""
    sentence = _HOLDING.format(f"{around.format(remote)} and {_CONTROL_CITATION}")

    assert [c.text for c in checks.scan_citations(sentence)] == [_CONTROL_CITATION]


@pytest.mark.parametrize("around", ["{} and more", "`{}`", "({})", "{},", "{}."])
@pytest.mark.parametrize(("remote", "lines"), _REMOTES_WITH_A_LINE)
def test_a_remote_that_ends_in_a_line_number_is_left_to_the_reader(
    remote: str, lines: tuple[int, int], around: str
) -> None:
    """One citation of the form another host's line URL has, its text the remote as far as its
    lines, which the mark around it is not part of, and no path: nothing of it is read, so no file
    is looked for. The control beside it is read, so the scan is seen to read."""
    sentence = _HOLDING.format(f"{around.format(remote)} and {_CONTROL_CITATION}")

    found = checks.scan_citations(sentence)

    assert [(c.text, c.form) for c in found] == [
        (remote, checks.CitationForm.OTHER_LINE_URL),
        (_CONTROL_CITATION, checks.CitationForm.PLAIN),
    ]
    remote_citation = found[0]
    assert sentence[remote_citation.start : remote_citation.end] == remote
    assert (remote_citation.first_line, remote_citation.last_line) == lines
    assert remote_citation.path is None


def test_a_citation_straight_after_an_ssh_remote_is_still_read() -> None:
    """The text a remote covers ends where its path ends: a comma, and a citation after it is
    read."""
    found = checks.scan_citations(
        "Clone git@github.com:owner/repo.git,docs/a.md:3 now."
    )

    assert [c.text for c in found] == ["docs/a.md:3"]


@pytest.mark.parametrize("token", ["icon@2x.png:3", "me@docs.md:3-5"])
def test_a_file_name_with_an_at_sign_and_a_line_is_not_an_ssh_remote(
    token: str,
) -> None:
    """The control of the remote rows: a line number straight after the colon makes it a file
    name that holds an `@`, which was a plain citation and stays one."""
    (citation,) = checks.scan_citations(_HOLDING.format(token))

    assert (citation.text, citation.form) == (token, checks.CitationForm.PLAIN)


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param("@" * 12000 + ":", id="a run of at signs"),
        pytest.param("a" * 100000 + "@x", id="a long word and an at sign"),
        pytest.param("u@" + "a" * 100000 + ":", id="a user and a long host"),
        pytest.param("a." * 50000 + "@h", id="dotted words and an at sign"),
        pytest.param("u@h:" * 20000, id="remotes in a chain"),
    ],
)
def test_a_hostile_run_around_an_at_sign_is_scanned_in_linear_time(
    hostile: str,
) -> None:
    """The guard on a token's first character and the pattern that matches a remote each look at
    runs of `@`. Measured on 2026-12-03 (Windows 11, Python 3.11): the first row took 3.7 seconds
    before the guard (28 on a run of 32,000), because each `@` was a place a token could start and
    fail only after the run. The other rows were linear before the remote's pattern existed, and
    guard it: with its look-behind taken out, the long-word row took 0.4, 1.6 and 6.0 seconds on
    10,000, 20,000 and 40,000 characters, so its 100,000 take about 37. A citation after the run
    is the control that the scan did read. A run of `a@` or `a+` pairs before a colon, quadratic in
    the main pattern until citation-resolver#CH-06, is guarded by the rows below."""
    started = time.perf_counter()
    found = checks.scan_citations(f"{hostile} docs/a.md:3")
    elapsed = time.perf_counter() - started

    assert [c.text for c in found][-1] == "docs/a.md:3"
    assert elapsed < 1.0, f"{elapsed:.1f} seconds"


# citation-resolver#CH-06, Q: a token may not start right after an `@` or a `+` that sits inside a
# word. A path holds both, so a run of words joined by them is one long path to the pattern, and a
# token that could start after each of them fails only at the run's end: the scan of n pairs before a
# colon is quadratic. The sizes below make the old pattern take seconds on a machine that is far
# faster than the one that measured them.
_JOINED_RUNS = (
    pytest.param("a@" * 8000 + ":", id="words joined by at signs"),
    pytest.param("a+" * 8000 + ":", id="words joined by plus signs"),
    pytest.param("+" * 12000 + ":", id="a run of plus signs"),
    pytest.param("+a" * 8000 + ":", id="plus signs before words"),
    pytest.param("a.@" * 5000 + ":", id="dotted words and at signs"),
    pytest.param("a-@" * 5000 + ":", id="hyphenated words and at signs"),
    pytest.param("a_@" * 5000 + ":", id="underscored words and at signs"),
    pytest.param(("a" + _SEP + "@") * 5000 + ":", id="backslashes and at signs"),
)


@pytest.mark.parametrize("hostile", _JOINED_RUNS)
def test_a_run_of_words_joined_by_at_signs_or_plus_signs_is_scanned_in_linear_time(
    hostile: str,
) -> None:
    """Measured on 2026-12-04 (Windows 11, Python 3.11) with the guard taken out of the pattern:
    2.5 to 4.6 seconds a row, x4 on every doubling, and 28 seconds at 20,000 pairs of the first,
    against 3 to 7 milliseconds with it, so a limit of one second is one that no machine's speed
    crosses by accident. Each row is fired by taking the guard out, the `@` rows by taking out the
    `@` it holds, the `+` rows by taking out its `+`, the backslash row its backslash, and the run
    of plus signs the `+` of its first set. A citation after the run is the control that the scan
    did read."""
    started = time.perf_counter()
    found = checks.scan_citations(f"{hostile} docs/a.md:3")
    elapsed = time.perf_counter() - started

    assert [c.text for c in found][-1] == "docs/a.md:3"
    assert elapsed < 1.0, f"{elapsed:.1f} seconds"


@pytest.mark.parametrize(
    ("written", "text", "form"),
    [
        pytest.param(
            "+4be65a6:docs/a.md:3",
            "4be65a6:docs/a.md:3",
            checks.CitationForm.COMMIT_PINNED,
            id="a pin after a leading plus sign",
        ),
        pytest.param(
            "+wt:docs/a.md:3",
            "wt:docs/a.md:3",
            checks.CitationForm.WORKING_TREE,
            id="a working-tree pin after a leading plus sign",
        ),
        pytest.param(
            "@main:docs/a.md:3",
            "main:docs/a.md:3",
            checks.CitationForm.MOVING_REF,
            id="a ref after a leading at sign",
        ),
        pytest.param(
            "+docs/a.md:3",
            "+docs/a.md:3",
            checks.CitationForm.PLAIN,
            id="a plus sign that is the first character of the path",
        ),
    ],
)
def test_a_mark_that_begins_the_token_is_still_stepped_over(
    written: str, text: str, form: checks.CitationForm
) -> None:
    """The controls of the rows above: only a start right after an `@` or a `+` that sits inside a
    word is given up. A mention or a diff mark that begins the token is still stepped over, as it
    was. The mention rows (`_MENTIONS`) and the rows that keep an `@` inside a path
    (`_AT_INSIDE_A_PATH`) are the same controls for the other half of the rule."""
    (citation,) = checks.scan_citations(_HOLDING.format(written))

    assert (citation.text, citation.form) == (text, form)


# citation-resolver#CH-06, X4 and X5: when the grammar cannot read what stands before a colon, the
# tail after it was read as a plain citation of the working tree, and a plain citation can pass.
# A pin written right after a backslash lost its start, and git's own ways to write a revision
# (`HEAD^`, `HEAD~`, `HEAD@{1}`, `main^{commit}`) were no REF. A REF now carries backslashes as a PATH
# does, and the revision suffixes, so each reads whole as the moving ref it is and is refused; a HEX
# with a suffix is a moving ref, never the commit it starts with.
_REVISIONS = (
    pytest.param("HEAD^", id="the first parent"),
    pytest.param("HEAD^2", id="the second parent"),
    pytest.param("HEAD^^", id="a parent's parent"),
    pytest.param("HEAD~", id="the first ancestor"),
    pytest.param("HEAD~1", id="an ancestor"),
    pytest.param("HEAD~12", id="an ancestor of two digits"),
    pytest.param("HEAD~2^", id="an ancestor's parent"),
    pytest.param("HEAD@{1}", id="a reflog entry"),
    pytest.param("HEAD@{-1}", id="the branch before"),
    pytest.param("main@{yesterday}", id="a reflog date"),
    pytest.param("main@{upstream}", id="an upstream"),
    pytest.param("main^{commit}", id="a peeled name"),
    pytest.param("v1.0^{}", id="a peeled tag"),
    pytest.param("v1.0^{/fix}", id="a search of the messages"),
    pytest.param("feature/x^", id="a branch with a slash"),
    pytest.param("abc1234^", id="the parent of a pinned commit"),
    pytest.param("abc1234~3", id="an ancestor of a pinned commit"),
    pytest.param("wt^", id="the parent of the working-tree pin"),
)


@pytest.mark.parametrize("revision", _REVISIONS)
def test_a_git_revision_in_front_of_a_path_is_read_whole_as_a_moving_ref(
    revision: str,
) -> None:
    """Held in the sentence the control is held in: one citation whose text is the whole token,
    whose ref is the whole revision and whose path is the path after it, the anchor probe's
    reading (`read_citation`, which takes a token only when the grammar reads all of it) the same.
    Read as the grammar used to read them, each was a plain citation of `docs/a.md:3`."""
    token = f"{revision}:docs/a.md:3"
    sentence = _HOLDING.format(token)

    found = checks.scan_citations(sentence)

    assert [(c.text, c.form, c.ref, c.path) for c in found] == [
        (token, checks.CitationForm.MOVING_REF, revision, "docs/a.md")
    ]
    assert sentence[found[0].start : found[0].end] == token
    assert (found[0].first_line, found[0].last_line) == (3, 3)
    whole = checks.read_citation(token)
    assert whole is not None and whole.ref == revision


@pytest.mark.parametrize(
    ("pin", "form"),
    [
        ("HEAD", checks.CitationForm.MOVING_REF),
        ("abc1234", checks.CitationForm.COMMIT_PINNED),
        ("wt", checks.CitationForm.WORKING_TREE),
        ("v1.0", checks.CitationForm.MOVING_REF),
        ("feature/x", checks.CitationForm.MOVING_REF),
    ],
)
def test_a_pin_with_no_revision_suffix_reads_as_it_did(
    pin: str, form: checks.CitationForm
) -> None:
    """The control of the rows above: the same pins with nothing after them are the forms they
    were, so the suffix rows are quiet about nothing else."""
    (citation,) = checks.scan_citations(_HOLDING.format(f"{pin}:docs/a.md:3"))

    assert (citation.text, citation.form) == (f"{pin}:docs/a.md:3", form)


@pytest.mark.parametrize(
    "ref",
    [
        pytest.param(
            "moved." + _SEP + "ndeadbeef01", id="after a word and a backslash"
        ),
        pytest.param("x" + _SEP + "4be65a6", id="a commit id after a backslash"),
        pytest.param("x" + _SEP + "wt", id="a working-tree pin after a backslash"),
        pytest.param(_SEP + "4be65a6", id="a commit id after a lone backslash"),
        pytest.param("x" + _SEP * 2 + "4be65a6", id="after doubled backslashes"),
        pytest.param("a" + _SEP + "b/c", id="a ref joined by both separators"),
    ],
)
def test_a_pin_written_right_after_a_backslash_is_not_dropped(ref: str) -> None:
    """A token may not start right after a backslash, so a pin that did could not start at its own
    first character, and the scan went on after its colon with a plain citation. The pin now
    reaches left across the backslash: the whole token is one moving ref, which is refused, and
    never a plain citation of the working tree that a file there lets pass."""
    token = f"{ref}:docs/a.md:3"

    found = checks.scan_citations(_HOLDING.format(token))

    assert [(c.text, c.form, c.ref) for c in found] == [
        (token, checks.CitationForm.MOVING_REF, ref)
    ]


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param("HEAD" + "~1" * 20000 + ":", id="a chain of ancestors"),
        pytest.param("HEAD" + "^2" * 20000 + ":", id="a chain of second parents"),
        pytest.param("HEAD@{1}" + "~1" * 15000 + ":", id="ancestors of a reflog entry"),
        pytest.param("a@{1}" * 10000 + ":", id="reflog entries"),
        pytest.param(_SEP * 20000 + "a:", id="a run of backslashes, a word, a colon"),
    ],
)
def test_a_hostile_run_of_revision_suffixes_is_scanned_in_linear_time(
    hostile: str,
) -> None:
    """The suffixes and the backslashes joined the pin and the characters a token may hold. A
    ref that can start at each `~1` of a chain and run along it to its end is quadratic: the
    first form of the pattern took 23.5 seconds on the first row, and this row found it. Each
    row is fired by a change of the pattern, made in a child process and not on disk: with the
    bound on the suffixes taken out the three chains fail, and a bound of a thousand fails them
    too (about 2 seconds each), so what is guarded is a small bound; with a name allowed to
    follow a suffix, the reflog entries fail as well; with the backslash out of the first
    look-behind, the run of backslashes. A citation after the run is the control that the scan
    did read."""
    started = time.perf_counter()
    found = checks.scan_citations(f"{hostile} docs/a.md:3")
    elapsed = time.perf_counter() - started

    assert [c.text for c in found][-1] == "docs/a.md:3"
    assert elapsed < 1.0, f"{elapsed:.1f} seconds"


def test_a_chain_of_suffixes_longer_than_the_bound_is_still_a_moving_ref() -> None:
    """The bound on the suffixes gives up reading a chain from its first name, not reading it: a
    ref can start at any `1` of `HEAD~1~1...`, so a chain that is too long reads as the moving
    ref that begins at the first `1` with the bound's number of suffixes after it, and is refused.
    It is never the plain citation of the working tree that a file there lets pass."""
    chain = "HEAD" + "~1" * 40

    found = checks.scan_citations(_HOLDING.format(f"{chain}:docs/a.md:3"))

    assert [(c.form, c.path) for c in found] == [
        (checks.CitationForm.MOVING_REF, "docs/a.md")
    ]
    assert found[0].ref is not None and found[0].ref.startswith("1~1")


# citation-resolver#CH-06, X9: HEX is 7 to 40 lowercase digits, or exactly 64, the full id of a
# commit in a repository that hashes with SHA-256. Read as 7 to 40 alone, the one form that can
# never be ambiguous was a ref that moves, and was refused.
_HEX_DIGITS = "0123456789abcdef" * 5


@pytest.mark.parametrize(
    ("length", "form"),
    [
        (6, checks.CitationForm.MOVING_REF),
        (7, checks.CitationForm.COMMIT_PINNED),
        (12, checks.CitationForm.COMMIT_PINNED),
        (40, checks.CitationForm.COMMIT_PINNED),
        (41, checks.CitationForm.MOVING_REF),
        (63, checks.CitationForm.MOVING_REF),
        (64, checks.CitationForm.COMMIT_PINNED),
        (65, checks.CitationForm.MOVING_REF),
    ],
)
def test_a_pin_is_a_commit_at_seven_to_forty_digits_or_exactly_sixty_four(
    length: int, form: checks.CitationForm
) -> None:
    """Each length in its own row, the neighbours of both ends beside it: the rows that stay
    moving refs are the controls that the grammar still tells a commit from a name."""
    digits = _HEX_DIGITS[:length]
    token = f"{digits}:docs/a.md:3"

    (citation,) = checks.scan_citations(_HOLDING.format(token))

    assert (citation.text, citation.form) == (token, form)
    pinned = form is checks.CitationForm.COMMIT_PINNED
    assert citation.commit == (digits if pinned else None)
    assert citation.ref == (None if pinned else digits)


@pytest.mark.parametrize(
    ("length", "form"),
    [
        (40, checks.CitationForm.PINNED_URL),
        (64, checks.CitationForm.PINNED_URL),
        (41, checks.CitationForm.MOVING_REF),
        (65, checks.CitationForm.MOVING_REF),
    ],
)
def test_a_github_url_is_pinned_at_the_same_lengths(
    length: int, form: checks.CitationForm
) -> None:
    digits = _HEX_DIGITS[:length]
    url = f"https://github.com/o/r/blob/{digits}/docs/a.md#L3"

    (citation,) = checks.scan_citations(_HOLDING.format(url))

    assert (citation.text, citation.form) == (url, form)
    assert citation.commit == (
        digits if form is checks.CitationForm.PINNED_URL else None
    )


@pytest.mark.parametrize(
    ("fragment", "lines"),
    [
        ("#L3C5-L4C2", (3, 4)),
        ("#L3C5-L3C9", (3, 3)),
        ("#L3C5", (3, 3)),
        ("#L3-L4C2", (3, 4)),
        ("#L3-L4", (3, 4)),
    ],
)
@pytest.mark.parametrize(
    ("base", "form"),
    [
        (
            f"https://github.com/o/r/blob/{_HEX_DIGITS[:40]}/docs/a.md",
            checks.CitationForm.PINNED_URL,
        ),
        (
            "https://github.com/o/r/blob/main/docs/a.md",
            checks.CitationForm.MOVING_REF,
        ),
        (
            f"https://github.com/o/r/blob/{_HEX_DIGITS[:40]}/docs/a.md?plain=1",
            checks.CitationForm.PINNED_URL,
        ),
        (
            "https://github.com/o/r/blob/main/docs/a.md?plain=1",
            checks.CitationForm.MOVING_REF,
        ),
        (
            f"https://github.com/o/r/blob/{_HEX_DIGITS[:40]}/docs/a.md?plain=1&w=1",
            checks.CitationForm.OTHER_LINE_URL,
        ),
    ],
)
def test_a_url_that_marks_columns_cites_its_lines(
    base: str, form: checks.CitationForm, fragment: str, lines: tuple[int, int]
) -> None:
    """GitHub writes a selection inside a line as `#L3C5-L4C2`. Read as no citation, the link was
    neither checked nor counted. The last fragment, with no column, is the control. In a link to
    lines of a Markdown file GitHub puts `?plain=1` before the `#`, and with it a pinned link was
    left to the reader, as one with any other query still is."""
    (citation,) = checks.scan_citations(_HOLDING.format(base + fragment))

    assert (citation.text, citation.form) == (base + fragment, form)
    assert (citation.first_line, citation.last_line) == lines


@pytest.fixture(scope="module")
def anchor_form_notes(tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[str]]:
    """For each anchor of the two hand-offs, the notes that name it, anchors resolved.

    One repository serves every row, since the lint only reads it: `docs/a.md` (ten lines)
    at commit A, an extensionless `scripts/run` committed after it, and an untracked
    `notes/u.md`. The first hand-off also holds an anchor that nothing resolves, the
    control of its rows.
    """
    repo = _git_repo(tmp_path_factory.mktemp("anchor-forms") / "repo")
    _git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    _write(repo / "docs" / "a.md", "".join(f"l{n}\n" for n in range(1, 11)))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "A")
    commit = _git(repo, "rev-parse", "HEAD")
    _write(repo / "scripts" / "run", "echo run\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "an extensionless file")
    _write(repo / "notes" / "u.md", "".join(f"u{n}\n" for n in range(1, 6)))

    notes: dict[str, list[str]] = {}
    for anchors in (
        (*_ANCHORS_OF_EXISTING_FILES, _DEAD_ANCHOR),
        _ANCHORS_OF_MISSING_FILES,
    ):
        tokens = {anchor: anchor.replace("<A>", commit) for anchor in anchors}
        text = _GOOD_HANDOFF.replace(
            "- branch `feature/thing`\n- charter `tasks/TECH-thing.md`",
            "\n".join(f"- `{token}`" for token in tokens.values()),
        )
        findings = checks.lint_handoff(text, "h.md", repo)
        assert [f for f in findings if not f.note] == [], findings
        for anchor, token in tokens.items():
            notes[anchor] = [
                f.message for f in findings if f"anchor {token!r} " in f.message
            ]
    return notes


@pytest.mark.parametrize("anchor", _ANCHORS_OF_EXISTING_FILES)
def test_a_line_citation_anchor_that_names_an_existing_file_draws_no_note(
    anchor: str, anchor_form_notes: dict[str, list[str]]
) -> None:
    """A range, a range at a commit and a working-tree line each name a file that is there,
    and each used to draw a "does not resolve" note, because only a trailing `:N` was
    dropped before git was asked. The fourth row, a name with no extension, drew none and
    must still draw none: the grammar does not read it, so the old drop is what resolves
    it. The dead anchor in the same section draws its note, so the probe ran."""
    assert anchor_form_notes[anchor] == []
    assert len(anchor_form_notes[_DEAD_ANCHOR]) == 1, anchor_form_notes[_DEAD_ANCHOR]


@pytest.mark.parametrize("anchor", _ANCHORS_OF_MISSING_FILES)
def test_a_line_citation_anchor_that_names_a_missing_file_still_draws_its_note(
    anchor: str, anchor_form_notes: dict[str, list[str]]
) -> None:
    """Reading an anchor through the grammar must not quiet a dead one: the same three forms
    over a file that is nowhere each keep their note, and it names the anchor as written."""
    assert len(anchor_form_notes[anchor]) == 1, anchor_form_notes[anchor]


# --- lint CLI surface ---------------------------------------------------------------------


def test_lint_exits_zero_and_says_passed_on_a_clean_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Skills key on the PASSED/FAILED line, so it is part of the contract."""
    root = _project(
        tmp_path,
        learnings=_GOOD_LEARNINGS,
        changelog=_GOOD_CHANGELOG,
        hypotheses=_GOOD_HYPOTHESES,
    )
    assert main(["lint", "--project", str(root)]) == 0
    assert "LINT PASSED (0 finding(s))" in capsys.readouterr().out


def test_lint_exits_one_and_says_failed_on_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(
        tmp_path, changelog=_GOOD_CHANGELOG.replace("SKILL-ADDED:", "NOPE:")
    )

    assert main(["lint", "changelog", "--project", str(root)]) == 1
    assert "LINT FAILED (1 finding(s))" in capsys.readouterr().out


def test_the_changelog_lint_names_the_file_it_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A project keeps two logs, and a pass must not read as if it had covered both. The
    `CHANGELOG.md` planted here would fail this lint, and the run over the good log passes."""
    root = _project(tmp_path, changelog=_GOOD_CHANGELOG)
    _write(root / "CHANGELOG.md", _GOOD_CHANGELOG.replace("SKILL-ADDED:", "NOPE:"))

    assert main(["lint", "changelog", "--project", str(root)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        ".ai/ai-changelog.md:1: this lint reads .ai/ai-changelog.md only; a separate "
        "CHANGELOG.md is not read",
        "--- changelog: 0 finding(s) ---",
        "LINT PASSED (0 finding(s))",
    ]


def test_the_changelog_lint_does_not_deny_the_file_a_link_leads_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With one log for both names the lint does read `CHANGELOG.md`, through the link."""
    root = _project(tmp_path)
    _write(root / "CHANGELOG.md", _GOOD_CHANGELOG)
    try:
        (root / ".ai" / "ai-changelog.md").symlink_to(root / "CHANGELOG.md")
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")

    assert main(["lint", "changelog", "--project", str(root)]) == 0
    assert capsys.readouterr().out.splitlines()[0] == (
        "CHANGELOG.md:1: this lint reads .ai/ai-changelog.md only; a separate "
        "CHANGELOG.md is not read"
    )


def test_lint_all_skips_a_missing_file_without_failing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A project that has not scaffolded every log yet has nothing to lint, not a failure.

    The learnings store is not found only when neither the legacy buffer nor its folder is
    there, so its line names both."""
    root = _project(tmp_path, changelog=_GOOD_CHANGELOG)

    assert main(["lint", "--project", str(root)]) == 0
    out = capsys.readouterr().out
    assert ".ai/learnings.md and .ai/learnings/: not found, skipped" in out
    assert "LINT PASSED" in out


@pytest.mark.parametrize(
    "path",
    ["", ".ai/", ".ai/learnings/", ".ai/learnings/.gitkeep", ".ai/handoffs/"],
    ids=["empty", "empty-ai", "empty-store", "only-a-gitkeep", "empty-handoffs"],
)
def test_lint_all_that_finds_no_file_to_check_is_not_a_pass(
    path: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The wrong folder looks like this, and `LINT PASSED` over it says that a project was read."""
    root = tmp_path / "project"
    root.mkdir()
    if path.endswith("/"):
        (root / path).mkdir(parents=True)
    elif path:
        _write(root / path, "")

    assert main(["lint", "all", "--project", str(root)]) == 2
    last = capsys.readouterr().out.splitlines()[-1]
    assert last.startswith("LINT NOT CHECKED (0 finding(s)): no file to check in "), (
        last
    )
    assert last.endswith(checks.ascii_safe(str(root.resolve()))), last

    # What was asked for by name, or as a list, is told by its own lines and stays as it was.
    assert main(["lint", "handoffs", "--project", str(root)]) == 0
    assert "--- handoffs: 0 finding(s), 0 file(s), " in capsys.readouterr().out
    assert main(["lint", "all", "--list-entries", "--project", str(root)]) == 0


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("AGENTS.md", "# AGENTS.md\n"),
        (".ai/handoffs/2026-08-22-thing.md", _GOOD_HANDOFF),
        (".ai/learnings.md", _GOOD_LEARNINGS),
        (".ai/ai-changelog.md", _GOOD_CHANGELOG),
        (".ai/improvement-hypotheses.md", _GOOD_HYPOTHESES),
    ],
)
def test_lint_all_with_one_file_of_any_target_has_checked_something(
    path: str, text: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "project"
    _write(root / path, text)

    assert main(["lint", "all", "--project", str(root)]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "LINT PASSED (0 finding(s))"


# A day, or a topic, that holds the example of an entry and no entry.
_ONLY_AN_EXAMPLE = """# A log

---

## {heading}

```markdown
### [2026-08-22] SKILL-ADDED: the form of an entry
```
"""
# For each target of `.ai/`: a file that holds nothing to check, one that holds an entry (or is a
# note), and what the last line of a run says was not there.
_NOTHING_AND_ONE = {
    "learnings": (
        (".ai/learnings/one-task.md", ""),
        (".ai/learnings/one-task.md", _GOOD_LEARNINGS),
        "no entry found in .ai/learnings.md or .ai/learnings/",
    ),
    "changelog": (
        (".ai/ai-changelog.md", _ONLY_AN_EXAMPLE.format(heading="2026-08-22")),
        (".ai/ai-changelog.md", _GOOD_CHANGELOG),
        "no entry found in .ai/ai-changelog.md",
    ),
    "hypotheses": (
        (
            ".ai/improvement-hypotheses.md",
            _ONLY_AN_EXAMPLE.format(heading="2026-08-22"),
        ),
        (".ai/improvement-hypotheses.md", _GOOD_HYPOTHESES),
        "no entry found in .ai/improvement-hypotheses.md",
    ),
    "handoffs": (
        (".ai/handoffs/README.md", "# What lives here\n"),
        (".ai/handoffs/2026-08-22-thing.md", _GOOD_HANDOFF),
        "no hand-off note found in .ai/handoffs/",
    ),
}


def _lint_lines(
    capsys: pytest.CaptureFixture[str], root: Path, *args: str
) -> tuple[int, list[str]]:
    code = main(["lint", *args, "--project", str(root)])
    return code, capsys.readouterr().out.splitlines()


@pytest.mark.parametrize(
    ("target", "path", "text"),
    [
        *(
            pytest.param(target, *nothing, id=target)
            for target, (nothing, _, _) in _NOTHING_AND_ONE.items()
        ),
        pytest.param("handoffs", ".ai/.keep", "", id="handoffs-no-folder"),
        pytest.param("changelog", ".ai/ai-changelog.md", "", id="changelog-no-text"),
        pytest.param("learnings", ".ai/learnings/.gitkeep", "", id="learnings-no-file"),
        pytest.param(
            "learnings",
            ".ai/learnings.md",
            _ONLY_AN_EXAMPLE.format(heading="Common Pitfalls"),
            id="learnings-the-old-file",
        ),
    ],
)
def test_a_lint_with_nothing_to_check_says_so_and_never_passed(
    target: str,
    path: str,
    text: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`LINT PASSED` over a log without an entry, or over no hand-off, read as a clean one. The
    exit stays 0, because a project may be empty. The control is the same command once there is
    one entry, or one note."""
    root = _project(tmp_path)
    _write(root / path, text)
    _, (good, entry), missing = _NOTHING_AND_ONE[target]

    code, out = _lint_lines(capsys, root, target)
    assert (code, out[-1]) == (0, f"NOTHING TO CHECK: {missing}")
    assert "PASSED" not in "\n".join(out)
    if target != "handoffs":  # the inventory of an empty file has no verdict, as before
        _, listed = _lint_lines(capsys, root, target, "--list-entries")
        assert "NOTHING TO CHECK" not in "\n".join(listed)

    _write(root / good, entry)
    code, out = _lint_lines(capsys, root, target)
    assert (code, out[-1]) == (0, "LINT PASSED (0 finding(s))")
    assert "nothing to check" not in "\n".join(out).lower()


def test_a_named_store_file_without_an_entry_is_nothing_to_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A session lints the file it was given for its lessons: when the lesson is not in it, an
    entry in another file of the store makes no pass of the run."""
    root = _project(tmp_path, learnings=_GOOD_LEARNINGS)
    _write(root / ".ai" / "learnings" / "one-task.md", "")

    code, out = _lint_lines(capsys, root, "learnings", ".ai/learnings/one-task.md")

    assert code == 0
    assert out[-1] == "NOTHING TO CHECK: no entry found in .ai/learnings/one-task.md"
    assert _lint_lines(capsys, root, "learnings")[1][-1] == "LINT PASSED (0 finding(s))"


def _last_two(capsys: pytest.CaptureFixture[str], root: Path, *args: str) -> list[str]:
    return _lint_lines(capsys, root, "learnings", *args)[1][-2:]


def test_the_last_line_over_a_store_file_says_what_its_count_of_entries_says(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The line above the last one counts the entries. A heading without a date is none: the run
    fails on it and does not call the file empty, and with `--since`, which passes over it, there
    was nothing to check. The last file holds one entry that is counted, though the checks take it
    for the text of a fence: that run read an entry."""
    root = _project(tmp_path)
    where = ".ai/learnings/one-task.md"
    read = f"read in {where}, Repeats looked up in 1 file(s) ---"

    _write(root / where, _GOOD_LEARNINGS.replace("### [2026-08-22] ", "### "))
    assert _last_two(capsys, root, where) == [
        f"--- learnings: 1 finding(s), 0 entries {read}",
        "LINT FAILED (1 finding(s))",
    ]
    assert _last_two(capsys, root, where, "--since", "2026-01-01") == [
        f"--- learnings: 0 finding(s), 0 entries {read}",
        f"NOTHING TO CHECK: no entry found in {where}",
    ]
    _write(root / where, _GOOD_LEARNINGS.replace("### [", "a page\f```\n\n### ["))
    assert _last_two(capsys, root, where) == [
        f"--- learnings: 0 finding(s), 1 entries {read}",
        "LINT PASSED (0 finding(s))",
    ]


_UNLISTED = "NOTHING TO CHECK: .ai/handoffs/ could not be listed"


def test_a_file_in_the_place_of_the_hand_off_folder_is_not_called_an_empty_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The last line says that the run could not look. The exit stays that of an empty folder."""
    root = _project(tmp_path)
    _write(root / ".ai" / "handoffs", "not a folder\n")

    code, out = _lint_lines(capsys, root, "handoffs")

    assert (code, out[-1]) == (0, f"{_UNLISTED} (NotADirectoryError)")


def test_a_hand_off_folder_that_is_closed_to_the_account_is_not_called_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It holds a note, which the same command reads once the folder can be listed."""
    root = _project(tmp_path)
    folder = root / ".ai" / "handoffs"
    _write(folder / "2026-08-22-thing.md", _GOOD_HANDOFF)

    with closed(folder):
        code, out = _lint_lines(capsys, root, "handoffs")

    assert (code, out[-1]) == (0, f"{_UNLISTED} (PermissionError)")
    code, out = _lint_lines(capsys, root, "handoffs")
    assert (code, out[-1]) == (0, "LINT PASSED (0 finding(s))")


@pytest.mark.parametrize(
    "empty",
    [
        (),
        ("learnings",),
        ("changelog", "handoffs"),
        ("learnings", "changelog", "hypotheses"),
        tuple(_NOTHING_AND_ONE),
    ],
    ids=lambda empty: "-".join(empty) or "none",
)
def test_lint_all_names_each_part_with_nothing_to_check_and_counts_none_as_passed(
    empty: tuple[str, ...], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The run over all prints what the run of each part prints, then the parts with nothing to
    check on a line of their own above the verdict, or in its place when every part is one. With
    an entry in every part no line is added."""
    root = _project(tmp_path)
    for target, (nothing, one, _) in _NOTHING_AND_ONE.items():
        path, text = nothing if target in empty else one
        _write(root / path, text)
    expected: list[str] = []
    for target in _NOTHING_AND_ONE:
        expected += _lint_lines(capsys, root, target)[1][:-1]
    expected.append("AGENTS.md: not found, skipped")
    missing = "; ".join(_NOTHING_AND_ONE[target][2] for target in empty)
    if len(empty) == len(_NOTHING_AND_ONE):
        expected.append(f"NOTHING TO CHECK: {missing}")
    else:
        if empty:
            expected.append(f"nothing to check, not counted as passed: {missing}")
        expected.append("LINT PASSED (0 finding(s))")

    assert _lint_lines(capsys, root, "all") == (0, expected)


def test_a_finding_and_a_file_that_cannot_be_read_outrank_nothing_to_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A log without an entry can fail on its headings, and a store whose other file cannot be
    read may hold an entry there: neither ends as nothing to check, and in the run over all the
    parts with nothing to check are named all the same."""
    root = _project(tmp_path, changelog="# A log\n\n## someday\n")
    _write(root / ".ai" / "learnings" / "one-task.md", "")
    named = "nothing to check, not counted as passed: "
    learnings, handoffs = (
        _NOTHING_AND_ONE[part][2] for part in ("learnings", "handoffs")
    )

    code, out = _lint_lines(capsys, root, "changelog")
    assert (code, out[-1]) == (1, "LINT FAILED (1 finding(s))")
    code, out = _lint_lines(capsys, root, "all")
    assert (code, out[-1]) == (1, "LINT FAILED (1 finding(s))")
    assert out[-2] == f"{named}{learnings}; {handoffs}"

    (root / ".ai" / "learnings" / "held.md").mkdir()
    code, out = _lint_lines(capsys, root, "learnings")
    assert code == 2
    assert out[-1].startswith("LINT NOT CHECKED (0 finding(s)): "), out
    _write(root / ".ai" / "ai-changelog.md", "")
    code, out = _lint_lines(capsys, root, "all")
    assert code == 2
    assert out[-1].startswith("LINT NOT CHECKED (0 finding(s)): "), out
    assert out[-2] == f"{named}{_NOTHING_AND_ONE['changelog'][2]}; {handoffs}"


def test_naming_a_missing_file_explicitly_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, changelog=_GOOD_CHANGELOG)

    assert main(["lint", "learnings", "--project", str(root)]) == 2
    assert "no such file" in capsys.readouterr().out


def test_lint_rejects_a_malformed_since(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, changelog=_GOOD_CHANGELOG)

    assert (
        main(["lint", "changelog", "--project", str(root), "--since", "08/22/26"]) == 2
    )
    assert "--since must be YYYY-MM-DD" in capsys.readouterr().out


def test_lint_rejects_a_project_that_is_not_a_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["lint", "--project", str(tmp_path / "nope")]) == 2
    assert "not a directory" in capsys.readouterr().out


def test_list_entries_prints_the_inventory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, learnings=_GOOD_LEARNINGS)

    assert main(["lint", "learnings", "--project", str(root), "--list-entries"]) == 0
    out = capsys.readouterr().out
    assert "entries=1  sections=1" in out
    assert "## Common Pitfalls" in out
    assert "--- ENTRIES ---" in out
    assert "[2026-08-22] A thing that bites" in out
    assert "LINT" not in out, "inventory mode reports, it does not lint"


def test_list_entries_is_rejected_for_the_handoff_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)

    assert main(["lint", "handoffs", "--project", str(root), "--list-entries"]) == 2
    assert "needs a data file target" in capsys.readouterr().out


# --- lint handoffs: one file, and the command listing --------------------------------------


def _line_of(text: str, needle: str) -> int:
    """1-based number of the first line of `text` that contains `needle`."""
    return next(i for i, line in enumerate(text.splitlines(), 1) if needle in line)


def _handoff_project(tmp_path: Path) -> Path:
    """A git-backed project holding a README, a conforming hand-off and a broken one.

    Git-backed so `--resolve-anchors` has a repository to ask: outside one, anchors are
    undecidable and the lint reports no note (the CLI says NOT CHECKED and exits 2), which
    would leave the notes half of these comparisons empty.
    """
    root = _project(_git_repo(tmp_path / "project"))
    handoffs = root / ".ai" / "handoffs"
    _write(handoffs / "README.md", "# What lives here\n")
    _write(handoffs / "2026-08-22-good.md", _GOOD_HANDOFF)
    _write(
        handoffs / "2026-08-22-bad.md",
        _GOOD_HANDOFF.replace("- `pytest -q` -> 0 failed", "- `pytest -q`"),
    )
    return root


def test_one_file_mode_reports_what_the_directory_run_reports_for_that_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The whole-directory run takes minutes on a large directory, so one file must be
    checkable alone -- and it has to be the SAME check, or the shortcut reports a
    different truth than the full run does."""
    root = _handoff_project(tmp_path)
    where = ".ai/handoffs/2026-08-22-bad.md"

    dir_findings, scanned = checks.lint_handoff_dir(root, resolve_anchors=True)
    expected = [f for f in dir_findings if f.where == where]
    assert scanned == 2, "the directory run skips the README"
    assert any(f.note for f in expected) and any(not f.note for f in expected), (
        "the comparison must cover a failing finding AND a note"
    )
    assert (
        checks.lint_handoff_file(root / where, root, resolve_anchors=True) == expected
    )

    assert main(["lint", "handoffs", "--resolve-anchors", "--project", str(root)]) == 1
    dir_lines = [
        ln for ln in capsys.readouterr().out.splitlines() if ln.startswith(where + ":")
    ]
    argv = ["lint", "handoffs", where, "--project", str(root), "--resolve-anchors"]
    assert main(argv) == 1
    one_run = capsys.readouterr().out
    one_lines = [ln for ln in one_run.splitlines() if ln.startswith(where + ":")]

    assert one_lines == dir_lines
    assert len(one_lines) == len(expected)
    assert "2026-08-22-good.md" not in one_run
    assert "--- handoffs: 1 finding(s), 1 file(s), " in one_run
    assert "LINT FAILED (1 finding(s))" in one_run


def test_a_relative_file_resolves_against_the_project_root_not_the_working_directory(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The printed command runs with the working directory inside the plugin, so a
    relative FILE anchored on the working directory would never find the hand-off."""
    root = _handoff_project(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    _write(elsewhere / "only-here.md", _GOOD_HANDOFF)
    monkeypatch.chdir(elsewhere)
    relative = ".ai/handoffs/2026-08-22-good.md"
    assert not (elsewhere / relative).exists()

    assert main(["lint", "handoffs", relative, "--project", str(root)]) == 0
    assert "--- handoffs: 0 finding(s), 1 file(s), " in capsys.readouterr().out

    absolute = str(root / relative)
    assert main(["lint", "handoffs", absolute, "--project", str(root)]) == 0
    capsys.readouterr()

    assert main(["lint", "handoffs", "only-here.md", "--project", str(root)]) == 2
    assert "only-here.md" in capsys.readouterr().out


def test_a_named_readme_is_linted_though_the_directory_run_skips_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _handoff_project(tmp_path)
    readme = ".ai/handoffs/README.md"

    assert main(["lint", "handoffs", "--project", str(root)]) == 1
    assert "README.md" not in capsys.readouterr().out

    assert main(["lint", "--project", str(root), "handoffs", readme]) == 1
    out = capsys.readouterr().out
    assert f"{readme}:1: ERROR missing required section '## Scope'" in out


def test_a_file_with_a_target_that_takes_none_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(
        tmp_path,
        learnings=_GOOD_LEARNINGS,
        changelog=_GOOD_CHANGELOG,
        hypotheses=_GOOD_HYPOTHESES,
    )
    for target in ("changelog", "hypotheses", "all"):
        assert main(["lint", target, "x.md", "--project", str(root)]) == 2, target
        out = capsys.readouterr().out
        told = "FILE is only valid with the 'handoffs' and 'learnings' targets"
        assert f"{told}, not '{target}'" in out


def test_a_named_hand_off_that_does_not_exist_is_a_usage_error_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _handoff_project(tmp_path)
    argv = ["lint", "handoffs", ".ai/handoffs/nope.md", "--project", str(root)]

    assert main(argv) == 2
    out = capsys.readouterr().out
    assert "no such hand-off file: .ai/handoffs/nope.md" in out
    assert str(tmp_path) not in out, "paths are printed relative to the project root"


def test_list_commands_prints_every_precondition_and_verification_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    where = ".ai/handoffs/2026-08-22-x.md"
    _write(root / where, _COMMANDS_HANDOFF)
    text = _COMMANDS_HANDOFF

    assert main(["lint", "handoffs", "--list-commands", "--project", str(root)]) == 0
    out = capsys.readouterr().out

    status = _line_of(text, "git status --short")
    tree = _line_of(text, "git ls-tree")
    pytest_at = _line_of(text, "pytest -q")
    diff = _line_of(text, "git diff")
    assert f"{where}:{status}: Preconditions: `git status --short` -> clean tree" in out
    # The wrapped bullet is reported at the line it starts on, with the arrow's text.
    assert (
        f"{where}:{tree}: Preconditions: UNRESOLVED <TREE> `git ls-tree <TREE>` "
        "-> lists d/"
    ) in out
    assert f"{where}:{pytest_at}: Verification: `pytest -q` -> 0 failed" in out
    assert (
        f"{where}:{diff}: Verification: UNRESOLVED <LOWER> <UPPER> "
        "`git diff <LOWER>..<UPPER>` -> empty"
    ) in out
    assert "the diff reads well" not in out, "a bullet with no command is not a command"
    assert "--- commands: 4 listed, 2 unresolved, 1 file(s) ---" in out
    assert "LINT" not in out, "a listing reports, it does not lint"


def test_a_stand_in_fills_its_placeholder_and_an_unfilled_one_is_marked_unresolved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    where = ".ai/handoffs/2026-08-22-x.md"
    _write(root / where, _COMMANDS_HANDOFF)
    tree = _line_of(_COMMANDS_HANDOFF, "git ls-tree")
    base = ["lint", "handoffs", where, "--list-commands", "--project", str(root)]

    assert main([*base, "--stand-in", "TREE=abc1234"]) == 0
    out = capsys.readouterr().out
    assert f"{where}:{tree}: Preconditions: `git ls-tree abc1234` -> lists d/" in out
    assert "UNRESOLVED <TREE>" not in out
    assert "UNRESOLVED <LOWER> <UPPER>" in out, "no stand-in was given for these"

    both = [*base, "--stand-in", "LOWER=v1", "--stand-in", "UPPER=v2"]
    assert main([*both, "--stand-in", "TREE=abc1234"]) == 0
    out = capsys.readouterr().out
    assert "`git diff v1..v2` -> empty" in out
    assert "UNRESOLVED" not in out
    assert "--- commands: 4 listed, 0 unresolved, 1 file(s) ---" in out


def test_list_commands_starts_no_subprocess(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running another session's text needs a shell, and the content-safety suite pins
    `shell=True` to one site that is not this one. So the listing builds no process at all
    -- shown by making every process start fail the test."""
    root = _project(tmp_path)
    _write(root / ".ai" / "handoffs" / "2026-08-22-x.md", _COMMANDS_HANDOFF)

    def refuse(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("the listing must not start a process")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)

    # The instrument can see: a git probe made under the same patch trips it.
    probe = _GOOD_HANDOFF.replace("`feature/thing`", "`deadbee`")
    with pytest.raises(AssertionError, match="must not start a process"):
        checks.lint_handoff(probe, "h.md", root)

    argv = ["lint", "handoffs", "--list-commands", "--resolve-anchors"]
    assert main([*argv, "--project", str(root)]) == 0
    assert "`git status --short` -> clean tree" in capsys.readouterr().out


def test_list_commands_and_stand_in_misuse_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _handoff_project(tmp_path)
    where = ".ai/handoffs/2026-08-22-good.md"
    needs_target = "--list-commands needs the 'handoffs' target"
    shape = "--stand-in must be NAME=VALUE"
    cases = [
        (["lint", "all", "--list-commands"], needs_target),
        (["lint", "learnings", "--list-commands"], needs_target),
        (
            ["lint", "handoffs", where, "--stand-in", "TREE=abc"],
            "needs --list-commands",
        ),
        (["lint", "handoffs", where, "--list-commands", "--stand-in", "TREE"], shape),
        (["lint", "handoffs", where, "--list-commands", "--stand-in", "=abc"], shape),
        (
            ["lint", "handoffs", where, "--list-commands", "--stand-in", "<TREE>=a"],
            shape,
        ),
        (["lint", "handoffs", where, "--list-commands", "--stand-in", "TREE="], shape),
    ]
    for argv, fragment in cases:
        assert main([*argv, "--project", str(root)]) == 2, argv
        assert fragment in capsys.readouterr().out, argv


def test_list_commands_with_a_file_lists_that_file_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Section 9 prints `lint handoffs <file> --list-commands`, so naming a file has to
    narrow the listing to it -- shown against a second hand-off that the whole-directory
    listing does print."""
    root = _project(tmp_path)
    named = ".ai/handoffs/2026-08-22-named.md"
    other = ".ai/handoffs/2026-08-22-other.md"
    _write(root / named, _COMMANDS_HANDOFF)
    _write(root / other, _GOOD_HANDOFF.replace("`pytest -q`", "`make other`"))

    assert main(["lint", "handoffs", "--list-commands", "--project", str(root)]) == 0
    everything = capsys.readouterr().out
    assert "`make other` -> 0 failed" in everything
    assert "--- commands: 6 listed, 2 unresolved, 2 file(s) ---" in everything

    argv = ["lint", "handoffs", named, "--list-commands", "--project", str(root)]
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert f"FILE: {named}  commands=4  unresolved=2" in out
    assert other not in out
    assert "make other" not in out
    assert "--- commands: 4 listed, 2 unresolved, 1 file(s) ---" in out


def test_a_bullet_with_no_command_before_its_arrow_is_prose_to_the_lint_and_the_listing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Section 9: preconditions and verification are commands, never prose. A bullet that
    states a claim and backticks only its result names nothing to run, so the lint reports
    it as it reports any prose entry and the listing finds nothing in it to list -- where
    it used to print the RESULT as the command."""
    claim = "- check the log -> `ERROR` absent"
    text = _GOOD_HANDOFF.replace("- `pytest -q` -> 0 failed", claim)

    findings = checks.lint_handoff(text, "h.md")
    assert [(f.line, f.note) for f in findings] == [(_line_of(text, claim), False)]
    assert "'## Verification' entry is prose, not a runnable command" in (
        findings[0].message
    )

    root = _project(tmp_path)
    _write(root / ".ai" / "handoffs" / "2026-08-22-x.md", text)
    assert main(["lint", "handoffs", "--list-commands", "--project", str(root)]) == 0
    out = capsys.readouterr().out
    assert "ERROR" not in out, "the expected result was listed as a command"
    assert "--- commands: 1 listed, 0 unresolved, 1 file(s) ---" in out

    # The same claim with its command before the arrow is a command again.
    command_first = text.replace(
        claim, "- `grep -c ERROR app.log` -> 0: `ERROR` absent"
    )
    assert checks.lint_handoff(command_first, "h.md") == []


def test_an_arrow_inside_a_command_belongs_to_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only an arrow outside the backticks ends a command: a jq path or a format string
    may hold `->` itself, and splitting there lists half a command and a wrong result."""
    command = "jq '.a -> .b' f.json"
    text = _GOOD_HANDOFF.replace(
        "- `pytest -q` -> 0 failed", f"- `{command}` -> prints x"
    )
    assert checks.lint_handoff(text, "h.md") == []

    root = _project(tmp_path)
    where = ".ai/handoffs/2026-08-22-x.md"
    _write(root / where, text)
    assert main(["lint", "handoffs", "--list-commands", "--project", str(root)]) == 0
    out = capsys.readouterr().out
    line = _line_of(text, command)
    assert f"{where}:{line}: Verification: `{command}` -> prints x" in out
    assert "--- commands: 2 listed, 0 unresolved, 1 file(s) ---" in out


def test_a_placeholder_with_a_space_is_marked_and_a_stand_in_fills_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Section 9: give each `<placeholder>` a stand-in; an unfilled one is marked. The kit
    spells its own placeholder `<project root>`, with a space, which a name grammar with
    no spaces neither marked nor let a stand-in fill. The name must sit right inside the
    brackets, so a redirect with spaces around its file is still a plain command."""
    root = _project(tmp_path)
    where = ".ai/handoffs/2026-08-22-x.md"
    text = _GOOD_HANDOFF.replace(
        "- `pytest -q` -> 0 failed",
        "- `cat <project root>/x` -> ok\n- `sort < in.txt > out.txt` -> sorted",
    )
    _write(root / where, text)
    cat = _line_of(text, "cat <project root>")
    sort = _line_of(text, "sort < in.txt")
    base = ["lint", "handoffs", where, "--list-commands", "--project", str(root)]

    assert main(base) == 0
    out = capsys.readouterr().out
    assert (
        f"{where}:{cat}: Verification: UNRESOLVED <project root> "
        "`cat <project root>/x` -> ok"
    ) in out
    assert f"{where}:{sort}: Verification: `sort < in.txt > out.txt` -> sorted" in out
    assert "--- commands: 3 listed, 1 unresolved, 1 file(s) ---" in out

    assert main([*base, "--stand-in", "project root=/srv/app"]) == 0
    out = capsys.readouterr().out
    assert f"{where}:{cat}: Verification: `cat /srv/app/x` -> ok" in out
    assert "UNRESOLVED" not in out


def test_a_stand_in_fills_the_expected_result_as_well(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A result may name a placeholder too (`-> prints <SHA>`); left unfilled, the reader
    would compare real output with the literal `<SHA>`."""
    root = _project(tmp_path)
    where = ".ai/handoffs/2026-08-22-x.md"
    text = _GOOD_HANDOFF.replace(
        "- `pytest -q` -> 0 failed", "- `git rev-parse HEAD` -> prints <SHA>"
    )
    _write(root / where, text)
    argv = ["lint", "handoffs", where, "--list-commands", "--project", str(root)]

    assert main([*argv, "--stand-in", "SHA=abc1234"]) == 0
    out = capsys.readouterr().out
    assert "`git rev-parse HEAD` -> prints abc1234" in out
    assert "<SHA>" not in out


def test_a_refused_file_position_names_where_file_goes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """FILE is read directly after the target. Python 3.11 stops reading positionals at
    the first option, so `lint handoffs --project DIR FILE` is refused there and read from
    3.12 on. How arguments are read is unchanged; what this pins is that refusing a stray
    `lint` argument says where FILE goes."""
    root = _handoff_project(tmp_path)
    where = ".ai/handoffs/2026-08-22-good.md"
    hint = "write FILE directly after the target"

    # Refused on every Python version: there is one FILE.
    with pytest.raises(SystemExit) as two_files:
        main(["lint", "handoffs", where, where, "--project", str(root)])
    assert two_files.value.code == 2
    assert hint in capsys.readouterr().err

    # The order the hint exists for.
    argv = ["lint", "handoffs", "--project", str(root), where]
    reads_file_after_an_option = sys.version_info >= (3, 12)
    if reads_file_after_an_option:
        assert main(argv) == 0
    else:
        with pytest.raises(SystemExit) as option_first:
            main(argv)
        assert option_first.value.code == 2
        assert hint in capsys.readouterr().err

    # Only a stray positional under `lint` gets the hint, not every refusal.
    for other in (["list", "extra"], ["lint", "handoffs", "--no-such-flag"]):
        with pytest.raises(SystemExit):
            main(other)
        err = capsys.readouterr().err
        assert "unrecognized arguments" in err, other
        assert hint not in err, other


def test_every_lint_target_is_reachable_from_the_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Guard the surface itself: a target in LINT_TARGETS the parser rejects is dead API.
    `instructions` reads the root's AGENTS.md and the global file in `CODEX_HOME`, an input of
    the run: an empty folder keeps the machine's own global file out of it."""
    root = _project(
        tmp_path / "project",
        learnings=_GOOD_LEARNINGS,
        changelog=_GOOD_CHANGELOG,
        hypotheses=_GOOD_HYPOTHESES,
    )
    _write(root / "AGENTS.md", "# AGENTS.md\n")
    (tmp_path / "codex-home").mkdir()
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    for target in checks.LINT_TARGETS:
        assert main(["lint", target, "--project", str(root)]) == 0, target


# --- audit-skills -------------------------------------------------------------------------


def test_a_conforming_skill_produces_nothing_above_info(tmp_path: Path) -> None:
    _skill(tmp_path, "good-skill")
    findings = checks.audit_skills(tmp_path)

    assert _severities(findings).keys() == {"INFO"}


def test_a_missing_skill_md_is_a_blocker(tmp_path: Path) -> None:
    (tmp_path / "empty-skill").mkdir()
    findings = checks.audit_skills(tmp_path)

    assert any(
        "SKILL.md missing" in f.message for f in findings if f.severity == "BLOCKER"
    )


def test_a_lowercase_skill_md_is_a_blocker_on_a_case_insensitive_filesystem(
    tmp_path: Path,
) -> None:
    """`(dir / "SKILL.md").exists()` answers True for `skill.md` on Windows and on a
    default macOS volume, and the runtime will not load it. The directory listing is the
    only case-exact test that behaves the same on all three platforms."""
    _skill(tmp_path, "wrong-case", filename="skill.md")
    findings = checks.audit_skills(tmp_path)

    assert any(
        "SKILL.md missing" in f.message for f in findings if f.severity == "BLOCKER"
    )


def test_unparseable_frontmatter_is_a_blocker(tmp_path: Path) -> None:
    _skill(tmp_path, "no-close", frontmatter="---\nname: no-close\ndescription: x\n")
    findings = checks.audit_skills(tmp_path)

    assert any("frontmatter unparseable" in f.message for f in findings)


def test_a_frontmatter_name_that_disagrees_with_the_directory_is_a_blocker(
    tmp_path: Path,
) -> None:
    _skill(
        tmp_path,
        "dir-name",
        frontmatter="---\nname: other-name\ndescription: x\nmetadata:\n  type: task\n---\n",
    )
    findings = checks.audit_skills(tmp_path)

    assert any("does not match the directory name" in f.message for f in findings)


def test_both_invocation_flags_set_is_a_blocker(tmp_path: Path) -> None:
    """The one genuinely broken combination: nobody can reach the skill."""
    _skill(
        tmp_path,
        "unreachable",
        frontmatter=(
            "---\nname: unreachable\ndescription: x\ndisable-model-invocation: true\n"
            "user-invocable: false\nmetadata:\n  type: task\n---\n"
        ),
    )
    findings = checks.audit_skills(tmp_path)

    assert any(
        "unreachable by anyone" in f.message
        for f in findings
        if f.severity == "BLOCKER"
    )


def test_a_missing_description_is_a_major(tmp_path: Path) -> None:
    _skill(
        tmp_path,
        "no-desc",
        frontmatter="---\nname: no-desc\nmetadata:\n  type: task\n---\n",
    )
    findings = checks.audit_skills(tmp_path)

    assert any("description missing" in f.message for f in findings)


def test_an_oversized_description_reports_the_spec_cap(tmp_path: Path) -> None:
    _skill(
        tmp_path,
        "long-desc",
        frontmatter=(
            f"---\nname: long-desc\ndescription: {'x' * (checks.SPEC_DESCRIPTION_MAX + 1)}\n"
            "metadata:\n  type: task\n---\n"
        ),
    )
    findings = checks.audit_skills(tmp_path)

    assert any(f"> {checks.SPEC_DESCRIPTION_MAX}" in f.message for f in findings)


def test_description_plus_when_to_use_over_the_listing_cap_is_reported(
    tmp_path: Path,
) -> None:
    half = "y" * (checks.LISTING_CAP // 2 + 10)
    _skill(
        tmp_path,
        "long-pair",
        frontmatter=(
            f"---\nname: long-pair\ndescription: {half}\nwhen_to_use: {half}\n"
            "metadata:\n  type: task\n---\n"
        ),
    )
    findings = checks.audit_skills(tmp_path)

    assert any("listing cap" in f.message for f in findings)


def test_a_missing_or_off_vocabulary_type_is_a_major(tmp_path: Path) -> None:
    _skill(tmp_path, "no-type", frontmatter="---\nname: no-type\ndescription: x\n---\n")
    _skill(
        tmp_path,
        "odd-type",
        frontmatter="---\nname: odd-type\ndescription: x\nmetadata:\n  type: vibes\n---\n",
    )
    messages = [f.message for f in checks.audit_skills(tmp_path)]

    assert any("metadata.type missing" in m for m in messages)
    assert any("off-vocabulary" in m for m in messages)


def _skill_of_length(
    skills_dir: Path, name: str, wc_l: int, *, terminated: bool = True
) -> None:
    """A valid SKILL.md whose bytes hold exactly `wc_l` newlines, which is what `wc -l`
    prints. `terminated=False` adds a last line with no newline, which `wc -l` skips."""
    head = (
        f"---\nname: {name}\ndescription: Does a thing.\nmetadata:\n  type: task\n---\n"
    )
    text = head + "filler\n" * (wc_l - head.count("\n")) + ("" if terminated else "end")
    path = skills_dir / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    assert path.read_bytes().count(b"\n") == wc_l


@pytest.mark.parametrize(
    ("over_the_cap", "terminated"),
    [(0, True), (1, True), (0, False), (1, False)],
)
def test_the_skill_md_cap_counts_lines_as_wc_l_does(
    tmp_path: Path, over_the_cap: int, terminated: bool
) -> None:
    """The cap itself passes and one line more fails, both as `wc -l` counts them, and
    the finding prints the `wc -l` figure rather than one more."""
    wc_l = checks.MAX_SKILL_LINES + over_the_cap
    _skill_of_length(tmp_path, "sized", wc_l, terminated=terminated)
    majors = [f for f in checks.audit_skills(tmp_path) if f.severity == "MAJOR"]

    if not over_the_cap:
        assert majors == []
        return
    assert len(majors) == 1, majors
    assert f" {wc_l} lines" in majors[0].message
    assert str(checks.MAX_SKILL_LINES) in majors[0].message


def _sizes(skills_dir: Path) -> dict[str, list[str]]:
    """The INFO lines of each skill itself: the fleet's own INFO line is not one."""
    sizes: dict[str, list[str]] = {}
    for finding in checks.audit_skills(skills_dir):
        if finding.severity == "INFO" and finding.skill != "(fleet)":
            sizes.setdefault(finding.skill, []).append(finding.message)
    return sizes


def test_every_skill_md_gets_its_lines_and_characters_as_information(
    tmp_path: Path,
) -> None:
    """Lines as `wc -l` counts them, so the unterminated last line is none, and characters,
    not bytes: the page holds letters of two and three bytes. A page over the line cap gets
    its figures too, and so does one whose frontmatter does not parse. A folder with no
    SKILL.md has no page to measure."""
    page = (
        "---\nname: sized\ndescription: Does a thing.\nmetadata:\n  type: task\n---\n"
        "caf\u00e9 \u2192 done\nunterminated"
    )
    over = "filler\n" * (checks.MAX_SKILL_LINES + 1)
    pages = {"sized": page, "over": over, "no-header": "# Body\n"}
    for name, text in pages.items():
        (tmp_path / name).mkdir()
        (tmp_path / name / "SKILL.md").write_bytes(text.encode("utf-8"))
    (tmp_path / "no-page").mkdir()
    assert len(page.encode("utf-8")) > len(page), "the plant must tell bytes apart"

    assert _sizes(tmp_path) == {
        name: [
            f"SKILL.md: {text.count(chr(10))} lines by wc -l, {len(text)} characters"
        ]
        for name, text in pages.items()
    }


def test_a_skill_md_has_one_size_whatever_its_line_endings(tmp_path: Path) -> None:
    """A byte-order mark and the CR of a CRLF checkout are not counted, so one page gives
    one figure on every machine."""
    text = "---\nname: crlf\ndescription: x\nmetadata:\n  type: task\n---\nBody.\n"
    (tmp_path / "crlf").mkdir()
    (tmp_path / "crlf" / "SKILL.md").write_bytes(
        b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8")
    )

    assert _sizes(tmp_path) == {
        "crlf": [f"SKILL.md: 7 lines by wc -l, {len(text)} characters"]
    }


def test_a_readme_in_a_skill_directory_is_a_minor(tmp_path: Path) -> None:
    _skill(tmp_path, "with-readme")
    _write(tmp_path / "with-readme" / "README.md", "# nope\n")
    findings = checks.audit_skills(tmp_path)

    assert any(
        "entrypoint confusion" in f.message for f in findings if f.severity == "MINOR"
    )


@pytest.mark.parametrize("machine_path", [_DRIVE_PATH, _POSIX_HOME, "projects/c--x-y"])
def test_a_machine_specific_path_is_a_major(tmp_path: Path, machine_path: str) -> None:
    """All three shapes, so a fix to one pattern cannot silently drop the others."""
    _skill(tmp_path, "leaky", body=f"Read the notes at {machine_path} first.\n")
    findings = checks.audit_skills(tmp_path)

    assert any("hardcoded absolute path shape" in f.message for f in findings), (
        machine_path
    )


def test_a_path_shape_near_a_rule_marker_is_allowed(tmp_path: Path) -> None:
    """A line documenting the rule, and a redaction fixture next to its call, are the
    allowed matches -- the marker is searched in a window, not only on the matching line."""
    _skill(
        tmp_path,
        "documents-the-rule",
        body=f"Never hardcode a machine-specific path.\n\nLike {_DRIVE_PATH}.\n",
    )
    findings = checks.audit_skills(tmp_path)

    assert not any("hardcoded absolute path" in f.message for f in findings)


def _plant_path_script(skills: Path, name: str, function: str) -> None:
    """A skill whose script holds a drive-letter path on line 4, three lines under the
    definition of `function`."""
    _skill(skills, name)
    _write(
        skills / name / "scripts" / "tool.py",
        f"def {function}(text):\n    return text\n\nHOME = {_DRIVE_PATH!r}\n",
    )


def test_a_path_the_marker_window_allows_is_named_in_a_note(tmp_path: Path) -> None:
    """A skill that redacts paths carries the marker word throughout, so a path the window
    allows is listed where a reader sees it. The same line with no marker near it is still
    a MAJOR, and a skill with no path shape gets no NOTE."""
    _plant_path_script(tmp_path, "redacts", "redact")
    _plant_path_script(tmp_path, "tidies", "tidy")
    _skill(tmp_path, "clean")
    findings = checks.audit_skills(tmp_path)

    def of(name: str) -> list[checks.AuditFinding]:
        # INFO is left out: every skill has its size line there.
        return [f for f in findings if f.skill == name and f.severity != "INFO"]

    assert [f.severity for f in of("redacts")] == ["NOTE"]
    assert "scripts/tool.py:4" in of("redacts")[0].message
    assert "hardcoded absolute path" not in of("redacts")[0].message
    assert [f.severity for f in of("tidies")] == ["MAJOR"]
    assert of("clean") == []


def test_the_allowed_path_note_names_a_few_and_counts_the_rest(tmp_path: Path) -> None:
    total = checks.PATH_ALLOWED_LISTED + 2
    _skill(tmp_path, "redacts")
    _write(
        tmp_path / "redacts" / "scripts" / "tool.py",
        f"HOME = {_DRIVE_PATH!r}  # a redact fixture\n" * total,
    )
    [note] = [f for f in checks.audit_skills(tmp_path) if f.severity == "NOTE"]

    assert note.message.startswith(f"{total} ")
    assert note.message.count("scripts/tool.py:") == checks.PATH_ALLOWED_LISTED
    assert "(and 2 more)" in note.message


def test_an_allowed_path_below_a_files_first_major_is_still_counted(
    tmp_path: Path,
) -> None:
    """A file reports one MAJOR, its first unmarked path, and the scan reads on for allowed
    lines, so the NOTE counts every allowed line, not only those above the MAJOR. The second
    unmarked path is the control that one MAJOR per file still holds."""
    gap = [""] * (checks.PATH_ALLOW_WINDOW + 1)
    fixture = f"FIXTURE = {_DRIVE_PATH!r}  # a redact fixture"
    lines = [f"HOME = {_DRIVE_PATH!r}", *gap, fixture, *gap, f"OTHER = {_DRIVE_PATH!r}"]
    _skill(tmp_path, "mixed")
    _write(tmp_path / "mixed" / "scripts" / "tool.py", "\n".join(lines) + "\n")
    findings = checks.audit_skills(tmp_path)
    # INFO is left out: every skill has its size line there.
    found = [f for f in findings if f.skill == "mixed" and f.severity != "INFO"]

    assert [f.severity for f in found] == ["MAJOR", "NOTE"]
    assert "scripts/tool.py:1 " in found[0].message
    assert found[1].message.startswith("1 ")
    assert f"scripts/tool.py:{lines.index(fixture) + 1}" in found[1].message


def test_the_allowed_path_note_moves_no_count_and_no_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    skills = tmp_path / ".claude" / "skills"
    _plant_path_script(skills, "redacts", "redact")

    assert main(["audit-skills", "--project", str(tmp_path), "--fail-on", "minor"]) == 0
    out = capsys.readouterr().out
    assert "scripts/tool.py:4" in out
    assert "\n0 finding(s)." in out


def test_a_broken_relative_link_is_a_major(tmp_path: Path) -> None:
    _skill(tmp_path, "bad-link", body="See [the detail](references/gone.md).\n")
    findings = checks.audit_skills(tmp_path)

    assert any("links to a missing file" in f.message for f in findings)


def _audit_lines(
    root: Path, capsys: pytest.CaptureFixture[str], *flags: str
) -> tuple[int, dict[str, list[str]]]:
    """The command's exit code, and each severity's lines as it prints them."""
    code = main(["audit-skills", "--project", str(root), "--fail-on", "major", *flags])
    found: dict[str, list[str]] = {}
    severity = ""
    for line in capsys.readouterr().out.splitlines():
        if heading := re.fullmatch(r"([A-Z]+) \(\d+\)", line):
            severity = heading.group(1)
        elif line.startswith("  - "):
            found.setdefault(severity, []).append(line[4:])
    return code, found


_UNTYPED = "---\nname: {0}\ndescription: Does a thing.\n---\n"


def test_the_audit_names_what_is_broken_and_calls_nothing_sound_broken(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One project with four faults, each beside a sound twin: a dead link on a second page, a
    dead path in backticks, skills inside a category folder, and a list of skills that stands
    in the AGENTS.md that CLAUDE.md imports. None of its skills has a type. Notes, but for the
    category folder: none of its skills loads, so a gate stays red."""
    skills = tmp_path / ".claude" / "skills"
    page = (
        "See [this](other.md), [that](gone.md#part) and `[an example](nowhere.md)`.\n"
    )
    alpha = _skill(
        skills,
        "alpha",
        frontmatter=_UNTYPED.format("alpha"),
        body="Read [more](references/more.md). Run `scripts/run.py`, then `scripts/lost.py`.\n",
    )
    _write(alpha / "references" / "more.md", page)
    _write(alpha / "references" / "other.md", "Sound: `references/more.md`.\n")
    _write(alpha / "scripts" / "run.py", "")
    _skill(skills, "beta", frontmatter=_UNTYPED.format("beta"))
    _skill(skills / "group", "inner")
    _write(tmp_path / "CLAUDE.md", "# Project\n\n@AGENTS.md\n")
    _write(
        tmp_path / "AGENTS.md",
        "# Rules\n\n## Skills\n\n- alpha: first\n- `beta`: second\n",
    )

    code, found = _audit_lines(tmp_path, capsys)

    assert code == 1 and found.keys() == {"MAJOR", "NOTE", "INFO"}, found
    links, paths, types = sorted(
        found["NOTE"], key=lambda n: ("link(s)" not in n, "path(s)" not in n)
    )
    (group,) = found["MAJOR"]
    assert "references/more.md:1 -> gone.md#part" in links and "1 link(s)" in links
    assert "SKILL.md:6 -> scripts/lost.py" in paths and "1 path(s)" in paths
    assert group.startswith("group: ") and "inner" in group
    assert "or give the folder a SKILL.md of its own" in group
    assert types.startswith("(fleet): no skill has a type")

    # Without the category folder the gate is green, until the imported list misses a skill.
    (skills / "group").rename(tmp_path / "group")
    assert _audit_lines(tmp_path, capsys)[0] == 0
    _skill(skills, "gamma", frontmatter=_UNTYPED.format("gamma"))
    code, found = _audit_lines(tmp_path, capsys)
    assert code == 1
    assert [line.split(":")[0] for line in found["MAJOR"]] == ["gamma"]
    assert "NOT listed in AGENTS.md" in found["MAJOR"][0]


_NO_HEADING = "name a heading that is not on the page"
_NOT_JUDGED = "name a heading that could not be judged"


@pytest.mark.parametrize(
    ("target", "note"),
    [
        ("other.md#gone", _NO_HEADING),
        ('other.md#gone "A title"', _NO_HEADING),
        ("other.md#gone 'A title'", _NO_HEADING),
        ("other.md?plain=1#gone", _NO_HEADING),
        ("a%20b.md#gone", _NO_HEADING),
        ("UPPER.MD#gone", _NO_HEADING),
        ("other.md#twice-2", _NO_HEADING),
        ("../SKILL.md#gone", _NO_HEADING),
        ("other.md#in-a-block", _NO_HEADING),
        ("other.md#first-part", ""),
        ('other.md#first-part "A title"', ""),
        ("other.md#first-part 'A title'", ""),
        ("other.md#first-part (A title)", ""),
        ('other.md#first-part\t"A title"', ""),
        ("other.md 'A title'", ""),
        ("other.md?plain=1", ""),
        ("a%20b.md#plain", ""),
        (r"other.md#a\_b-c", ""),
        ("other.md#<section>", ""),
        ("other.md#{section}", ""),
        ("other.md#$SECTION", ""),
        ("other.md#twice", ""),
        ("other.md#twice-1", ""),
        ("other.md#by-hand", ""),
        ("other.md#caf%C3%A9", ""),
        ("other.md#First-Part", ""),
        ("other.md#L3", ""),
        ("other.md#top", ""),
        ("other.md#TOP", ""),
        ("other.md", ""),
        ("#gone", ""),
        ("run.py#gone", ""),
        ("unsure.md#plain", ""),
        ("unsure.md#gone", _NOT_JUDGED),
        ("open.md#gone", _NOT_JUDGED),
        ("gone.md#gone", "lead to a missing file"),
    ],
)
def test_the_audit_follows_a_link_to_the_heading_it_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], target: str, note: str
) -> None:
    """One link on a page below SKILL.md, and the one note it gets, or none. A page that has a
    heading whose address each host builds in its own way, or that cannot be read as Markdown, is
    said to be not judged, never to lack the heading."""
    alpha = _skill(tmp_path / ".claude" / "skills", "alpha")
    pages = alpha / "references"
    _write(pages / "page.md", f"See [it]({target}).\n")
    _write(
        pages / "other.md",
        "# Other\n\n## First part\n\n## Twice\n\n## Twice\n\n## Caf\u00e9\n\n"
        "## A_b c\n\n"
        '<a id="by-hand"></a>\n\n```\n## In a block\n```\n',
    )
    _write(pages / "a b.md", "# Plain\n")
    _write(pages / "UPPER.MD", "# Plain\n")
    _write(pages / "unsure.md", "# Plain\n\n## Go :rocket:\n")
    _write(pages / "open.md", "# Open\n\n```\nnever closed\n")
    _write(pages / "run.py", "")

    _, found = _audit_lines(tmp_path, capsys)

    notes = [line for line in found.get("NOTE", []) if "link(s)" in line]
    want = f"alpha: 1 link(s) below SKILL.md {note}: references/page.md:1 -> {target}"
    assert notes == ([want] if note else [])


def test_the_audit_asks_each_page_for_its_own_headings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Links to two pages, a live and a dead heading on each; the dead one stands on the other."""
    pages = _skill(tmp_path / ".claude" / "skills", "alpha") / "references"
    _write(pages / "one.md", "# One\n\n## Red\n")
    _write(pages / "two.md", "# Two\n\n## Blue\n")
    _write(
        pages / "page.md",
        "[a](one.md#red)\n[b](two.md#blue)\n[c](one.md#blue)\n[d](two.md#red)\n",
    )

    _, found = _audit_lines(tmp_path, capsys)

    notes = [line for line in found.get("NOTE", []) if "link(s)" in line]
    assert notes == [
        f"alpha: 2 link(s) below SKILL.md {_NO_HEADING}: "
        "references/page.md:3 -> one.md#blue, references/page.md:4 -> two.md#red"
    ]


@pytest.mark.parametrize(
    ("claude", "named"),
    [
        ("# Project\n\n@AGENTS.md\n", "ghost"),
        ("# Project\n", "alpha"),
        ("# Project\n\n@AGENTS.md\n\n## Skills\n\n- `alpha`: a\n", ""),
    ],
    ids=["imported", "not-imported", "own-list-first"],
)
def test_the_list_in_agents_md_counts_only_when_claude_md_imports_it_and_has_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], claude: str, named: str
) -> None:
    """AGENTS.md lists `alpha`, which is there, and `ghost`, which is not: the gate turns red on
    the ghost where that list is read, and on the unlisted `alpha` where no list is."""
    _skill(tmp_path / ".claude" / "skills", "alpha")
    _write(tmp_path / "CLAUDE.md", claude)
    _write(tmp_path / "AGENTS.md", "## Skills\n\n- `alpha`: a\n- `ghost`: g\n")

    code, found = _audit_lines(tmp_path, capsys)
    majors = " ".join(found.get("MAJOR", []))
    assert code == bool(named)
    assert [name for name in ("alpha", "ghost") if name in majors] == named.split()


def _missing_paths(
    root: Path, capsys: pytest.CaptureFixture[str], body: str
) -> list[str]:
    """The audit's note on paths in backticks for a skill `alpha` with this body, beside `beta`."""
    skills = root / ".claude" / "skills"
    _skill(skills, "alpha", body=body)
    _skill(skills, "beta")
    _claude_md(root, "alpha", "beta")
    _, found = _audit_lines(root, capsys)
    return [line for line in found.get("NOTE", []) if "name no file" in line]


def test_a_path_the_page_gave_to_another_skill_is_that_skills_on_every_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = (
        "Follow `references/map.md` in the `beta` skill.\n\nMore text.\n\n"
        "Then see `references/map.md` again, and `references/lost.md`.\n"
    )
    (note,) = _missing_paths(tmp_path, capsys, body)
    assert "1 path(s)" in note and "references/lost.md" in note


@pytest.mark.parametrize(
    ("words", "named"),
    [
        ("Then test it with", True),
        ("Run `npm test` before", True),
        ("Run `scripts/test/run.py`, then", True),
        ("The `test` page has", False),
        ("After /test comes", False),
        ("After `/pack:test` comes", False),
        ("The **test** skill has", False),
        ("The skill test has", False),
        ("As test-planner's page says, in", False),
    ],
)
def test_a_neighbours_name_that_is_an_ordinary_word_hides_no_dead_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], words: str, named: bool
) -> None:
    alpha = _skill(
        tmp_path / ".claude" / "skills", "alpha", body=f"{words} `scripts/lost.py`.\n"
    )
    _write(alpha / "scripts" / "test" / "run.py", "")
    _skill(alpha.parent, "test")
    _, found = _audit_lines(tmp_path, capsys)
    assert any("scripts/lost.py" in line for line in found["NOTE"]) == named, found


def test_a_path_in_a_quoted_example_is_not_a_file_of_the_skill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = (
        "An answer:\n\n> - **Files:** `scripts/start.sh`.\n\nRun `scripts/lost.py`.\n"
    )
    (note,) = _missing_paths(tmp_path, capsys, body)
    assert "1 path(s)" in note and "scripts/lost.py" in note


def test_one_folder_of_shared_pages_can_be_left_out_and_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "alpha")
    _write(skills / "shared" / "words.md", "# Words\n")
    _claude_md(tmp_path, "alpha")

    code, found = _audit_lines(tmp_path, capsys)
    assert code == 1 and found["BLOCKER"][0].startswith("shared: ")

    code, found = _audit_lines(tmp_path, capsys, "--leave-out", "shared")
    assert code == 0 and "BLOCKER" not in found
    assert "shared: left out, as asked" in found["NOTE"]

    # A run that leaves out the one folder there is has looked at no skill.
    shutil.rmtree(skills / "alpha")
    _write(tmp_path / "CLAUDE.md", "# Project\n")
    code, _ = _audit_lines(tmp_path, capsys, "--leave-out", "shared")
    assert code == 2


def test_a_link_inside_a_fenced_block_is_an_example_not_a_reference(
    tmp_path: Path,
) -> None:
    _skill(
        tmp_path,
        "teaches-links",
        body="Write it like this:\n\n```markdown\n[detail](references/example.md)\n```\n",
    )
    findings = checks.audit_skills(tmp_path)

    assert not any("links to a missing file" in f.message for f in findings)


def test_an_external_link_is_not_checked(tmp_path: Path) -> None:
    _skill(tmp_path, "links-out", body="See [the spec](https://example.com/spec).\n")
    findings = checks.audit_skills(tmp_path)

    assert not any("links to a missing file" in f.message for f in findings)


def test_a_missing_skills_directory_is_a_note_not_a_crash(tmp_path: Path) -> None:
    findings = checks.audit_skills(tmp_path / "nothing-here")

    assert _severities(findings).keys() == {"NOTE"}


# --- audit-skills: the two deliberately dropped upstream rules ----------------------------


def test_disable_model_invocation_alone_is_not_a_finding(tmp_path: Path) -> None:
    """Upstream reports this outside a name allowlist, which is that project's policy. The
    kit's own taxonomy *encourages* the flag on side-effect skills, so an allowlist here
    would report the skills that follow the documented rule."""
    _skill(
        tmp_path,
        "side-effect",
        frontmatter=(
            "---\nname: side-effect\ndescription: x\ndisable-model-invocation: true\n"
            "metadata:\n  type: task\n---\n"
        ),
    )
    findings = checks.audit_skills(tmp_path)

    assert _severities(findings).keys() == {"INFO"}


def test_a_user_invocable_reference_skill_is_not_a_finding(tmp_path: Path) -> None:
    """The shipped taxonomy makes `user-invocable: false` conditional on being
    workflow-only, so a reference skill a user may invoke directly is legitimate."""
    _skill(
        tmp_path,
        "quirks",
        frontmatter="---\nname: quirks\ndescription: x\nmetadata:\n  type: reference\n---\n",
    )
    findings = checks.audit_skills(tmp_path)

    assert _severities(findings).keys() == {"INFO"}


# --- audit-skills: registration drift -----------------------------------------------------


def _claude_md(root: Path, *lines: str) -> Path:
    body = "# Project\n\n## Skills\n\n" + "".join(f"- {line}\n" for line in lines)
    return _write(root / "CLAUDE.md", body)


def test_a_skill_on_disk_but_not_in_the_index_is_reported(tmp_path: Path) -> None:
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "unlisted")
    findings = checks.audit_skills(
        skills, claude_md=_claude_md(tmp_path), shipped=frozenset()
    )

    assert any("registration drift" in f.message for f in findings)


def test_a_plugin_namespaced_listing_resolves_against_the_catalog(
    tmp_path: Path,
) -> None:
    """A scaffolded index lists plugin skills as `/plugin:name`; checking only the
    directory would report every one of them as a ghost."""
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    claude_md = _claude_md(
        tmp_path, "`/lemmi-ai-kit-core:commit-message` - write a commit message"
    )
    findings = checks.audit_skills(
        skills, claude_md=claude_md, shipped=frozenset({"commit-message"})
    )

    assert not any("ghost listing" in f.message for f in findings)


def test_a_bare_listing_of_a_plugin_skill_also_resolves(tmp_path: Path) -> None:
    """Auto and internal plugin skills are indexed by bare name, not `/plugin:name`."""
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    claude_md = _claude_md(tmp_path, "ai-changelog - record an infra change")
    findings = checks.audit_skills(
        skills, claude_md=claude_md, shipped=frozenset({"ai-changelog"})
    )

    assert not any("ghost listing" in f.message for f in findings)


def test_a_name_in_the_index_that_exists_nowhere_is_a_ghost(tmp_path: Path) -> None:
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    claude_md = _claude_md(tmp_path, "long-gone - deleted last month")
    findings = checks.audit_skills(
        skills, claude_md=claude_md, shipped=frozenset({"commit-message"})
    )

    assert any("ghost listing" in f.message for f in findings)


@pytest.mark.parametrize(
    ("listing", "severity", "says"),
    [
        pytest.param(
            "/lemmi-ai-kit-research:parallel-deep-research",
            "NOTE",
            "share a name with",
            id="another-pack",
        ),
        pytest.param(
            "python-conventions", "NOTE", "share a name with", id="another-pack-bare"
        ),
        pytest.param(
            "/acme-tools:deploy-helper", "NOTE", "not one of the kit's", id="vendor"
        ),
        pytest.param(
            "/acme-tools:orchestrate",
            "NOTE",
            "not one of the kit's",
            id="vendor-skill-with-a-kit-name",
        ),
        pytest.param(
            "/lemmi-ai-kit-core:orchestrate", "MAJOR", "ghost listing", id="wrong-pack"
        ),
        pytest.param(
            "/lemmi-ai-kit:gone-skill",
            "MAJOR",
            "ghost listing",
            id="first-plugin-name-of-the-kit",
        ),
        pytest.param(
            "/lemmi-ai-kit-cor:orchestrate",
            "MAJOR",
            "ghost listing",
            id="misspelled-kit-plugin",
        ),
        pytest.param(
            "$lemmi-ai-kit-core:gone-skill",
            "MAJOR",
            "ghost listing",
            id="codex-mention-form",
        ),
        pytest.param("gone-skill", "MAJOR", "ghost listing", id="no-catalog"),
        pytest.param("audit-skills", "MAJOR", "ghost listing", id="a-subcommand"),
    ],
)
def test_an_installed_core_judges_a_listing_by_the_plugin_it_names(
    tmp_path: Path, listing: str, severity: str, says: str
) -> None:
    """With an empty skills folder and only Core's catalog, as an install has: another pack's
    skill and another vendor's are unchecked, each in its own NOTE. A kit prefix on a skill
    that plugin does not ship names nothing, so it is a ghost, as a name no pack ships is."""
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    catalog = manifest_module.load_manifest().skills
    findings = checks.audit_skills(
        skills,
        claude_md=_claude_md(tmp_path, f"`{listing}` - does a thing"),
        shipped=frozenset(s.name for s in catalog if s.pack == "core"),
    )

    (found,) = [f for f in findings if f.severity != "INFO"]
    assert (found.severity, says in found.message) == (severity, True), found
    if severity == "MAJOR":
        assert found.skill == listing.lstrip("/$")


def test_an_unreadable_registry_leaves_a_ghost_listing_a_ghost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The audit neither stops nor excuses a name when the other packs' names cannot be read."""

    def unreadable() -> NoReturn:
        raise manifest_module.ManifestError("registry broken on purpose")

    # This replaces the registry read to prove the guard bites: the shipped one is readable.
    monkeypatch.setattr(checks, "load_manifest", unreadable)
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    findings = checks.audit_skills(
        skills, claude_md=_claude_md(tmp_path, "orchestrate - x"), shipped=frozenset()
    )

    assert [f.skill for f in findings if "ghost listing" in f.message] == [
        "orchestrate"
    ]


@pytest.mark.parametrize(
    "above",
    [
        pytest.param("~~~\n```\n~~~", id="tilde-block"),
        pytest.param("````\n```\n````", id="four-backtick-block"),
        pytest.param("```make test``` runs the tests", id="inline-code"),
    ],
)
def test_a_block_that_shows_a_fence_line_does_not_hide_the_skills_section(
    tmp_path: Path, above: str
) -> None:
    """A tilde or four-backtick block may show one ``` line and closes on its own fence, and
    a line with ``` around inline code opens no block. The section below is read: the
    project's skill is listed and the ghost is reported."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "own-skill")
    claude_md = _write(
        tmp_path / "CLAUDE.md",
        f"# P\n\n{above}\n\n## Skills\n\n- own-skill\n- long-gone\n",
    )
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=frozenset())

    assert [(f.skill, f.severity) for f in findings if f.severity != "INFO"] == [
        ("long-gone", "MAJOR")
    ]


_OPEN = "```sh\nmake\n"


@pytest.mark.parametrize(
    ("body", "line", "majors"),
    [
        pytest.param(
            f"{_OPEN}\n## Skills\n\n- own-skill\n- long-gone\n", 3, [], id="above"
        ),
        pytest.param(
            f"{_OPEN}\n## Skills\n\n- own-skill\n- long-gone\n\n{_OPEN}```\n",
            3,
            [],
            id="above-and-run-on-to-the-next-block",
        ),
        pytest.param(
            f"{_OPEN}\n## Skills\n\n- long-gone\n\n{_OPEN}```\n\n- own-skill\n",
            3,
            [],
            id="hides-the-heading-of-the-list-below-the-next-block",
        ),
        pytest.param(
            f"## Skills\n\n- own-skill\n\n{_OPEN}\n## Setup\n\n{_OPEN}```\n\n- run it\n",
            7,
            [],
            id="hides-the-heading-that-ends-the-section",
        ),
        pytest.param(
            f"## Skills\n\n- own-skill\n\n{_OPEN}\n# Setup\n\n{_OPEN}```\n\n- run it\n",
            7,
            [],
            id="hides-the-title-that-ends-the-section",
        ),
        pytest.param(
            f"## Skills\n\n- own-skill\n\n{_OPEN}\n## Setup\n\n{_OPEN}```\n\n- run it\n\n"
            "```sh\n# a comment\n```\n\n- try it\n",
            7,
            [],
            id="a-comment-in-a-later-block-ends-nothing",
        ),
        pytest.param(
            f"## Skills\n\n- own-skill\n\n{_OPEN}\n```\nx\n```\n\n## Setup\n\n```\ny\n```\n\n"
            f"{_OPEN}```\n\n- run it\n",
            18,
            [],
            id="an-earlier-block-hides-the-heading",
        ),
        pytest.param(
            f"## Skills\n\n- long-gone\n\n{_OPEN}\n- own-skill\n\n## Notes\n\n- a-note\n",
            7,
            ["long-gone"],
            id="inside",
        ),
        pytest.param(
            f"## Skills\n\n- long-gone\n\n## Notes\n\n{_OPEN}",
            9,
            ["own-skill", "long-gone"],
            id="below",
        ),
    ],
)
def test_nothing_below_a_code_block_that_never_closes_is_judged(
    tmp_path: Path, body: str, line: int, majors: list[str]
) -> None:
    """One NOTE names the block's line. What stands above it is still judged, and so is a
    skill on disk that the file names nowhere; a name below the block is neither a ghost nor
    "NOT listed". A missing closing fence lets the block run on to the next block's: a list
    below that one is not judged either while the heading above it, of level 1 or 2, is
    inside the block or an earlier one. Only a heading outside every block ends that range."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "own-skill")
    claude_md = _write(tmp_path / "CLAUDE.md", f"# P\n\n{body}")
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=frozenset())

    assert [f.skill for f in findings if f.severity == "MAJOR"] == majors
    (note,) = [f for f in findings if f.severity not in ("MAJOR", "INFO")]
    assert (note.severity, note.skill) == ("NOTE", "CLAUDE.md")
    assert f"line {line} " in note.message


@pytest.mark.parametrize(
    ("body", "lines"),
    [
        pytest.param(
            "```text\n```sh\n```\n\n## Skills\n\n- own-skill\n- long-gone\n",
            "3 to 5",
            id="above",
        ),
        pytest.param(
            "~~~text\n~~~sh\n~~~\n\n## Skills\n\n- own-skill\n- long-gone\n",
            "3 to 5",
            id="tildes",
        ),
        pytest.param(
            "## Skills\n\n- own-skill\n\n```text\n```sh\n```\n\n- long-gone\n",
            "7 to 9",
            id="inside",
        ),
        pytest.param(
            "## Skills\n\n- own-skill\n\n```text\n```sh\n# a\n## b\n```\n\n- long-gone\n",
            "7 to 11",
            id="comments-in-the-shown-block",
        ),
        pytest.param(
            "```md\n## Skills\n\n- shown\n```sh\n```\n\n## Skills\n\n- own-skill\n- long-gone\n",
            "3 to 9",
            id="shows-a-skills-section",
        ),
    ],
)
def test_what_stands_below_a_closed_block_that_shows_an_opening_fence_is_judged(
    tmp_path: Path, body: str, lines: str
) -> None:
    """The block closes where Markdown closes it, on the first bare fence, so below it a
    listed skill that exists nowhere is a ghost and a skill on disk with no item is "NOT
    listed". One NOTE names the lines whose items are not judged."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "own-skill")
    _skill(skills, "unlisted")
    claude_md = _write(tmp_path / "CLAUDE.md", f"# P\n\n{body}")
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=frozenset())

    assert [f.skill for f in findings if f.severity == "MAJOR"] == [
        "unlisted",
        "long-gone",
    ]
    (note,) = [f for f in findings if f.severity not in ("MAJOR", "INFO")]
    assert (note.severity, note.skill) == ("NOTE", "CLAUDE.md")
    assert note.message.endswith(f". No list item in lines {lines} is judged")


_SHOWS_A_BLOCK = "```markdown\nRun it:\n```bash\nmake\n```\n```\n"


@pytest.mark.parametrize(
    ("body", "lines", "majors", "unknown"),
    [
        pytest.param(
            f"{_SHOWS_A_BLOCK}\n## Skills\n\n- `own-skill` does x\n\n## Commands\n\n"
            "```\nmake test\n```\n\nNotes.\n",
            "3 to 20",
            ["unlisted"],
            "own-skill",
            id="the-example-hides-the-list",
        ),
        pytest.param(
            f"## Skills\n\n- own-skill\n\n{_SHOWS_A_BLOCK}\nSome words.\n\n"
            "```\n- checkout\n```\n",
            "7 to 18",
            ["unlisted"],
            "",
            id="the-example-turns-a-plain-block-into-text",
        ),
        pytest.param(
            "## Skills\n\n```markdown\n```sh\nmake\n```\n# Title\n\n- own-skill\n- checkout\n",
            "5 to 8",
            ["unlisted"],
            "own-skill",
            id="a-heading-of-the-example-stands-outside-it",
        ),
        pytest.param(
            "## Skills\n\n- own-skill\n\n```\n```sh\nmake\n```\n- checkout\n```\n\n"
            "## Tests\n\n```\n```sh\nmake\n```\n```\n",
            "7 to 20",
            ["unlisted"],
            "",
            id="two-examples",
        ),
        pytest.param(
            "```sh\nrun unlisted\n\n## Skills\n\n- own-skill\n\n## Commands\n\n"
            "```\nmake\n```\n\n```sh\nmake\n```\n",
            "3 to 18",
            ["unlisted"],
            "own-skill",
            id="a-missing-fence-hides-the-list-above-the-doubtful-block",
        ),
        pytest.param(
            "## Skills\n\n- own-skill\n\n```sh\nmake\n\n## Commands\n\n"
            "```\n- checkout\n```\n\n## Notes\n\n```sh\nmake\n```\n",
            "7 to 20",
            ["unlisted"],
            "",
            id="a-missing-fence-turns-a-plain-block-above-it-into-text",
        ),
        pytest.param(
            "## Notes\n\n- own-skill is slow\n\n## Skills\n\n- long-gone\n\n"
            "```sh\nrun unlisted\n",
            "11 to 12",
            ["own-skill", "unlisted", "long-gone"],
            "",
            id="an-item-above-the-heading-lists-nothing",
        ),
        pytest.param(
            "## Setup\n\n```sh\nmake\n\n```\nmake test\n```\n\n## Skills\n\n- own-skill\n\n"
            "````\nRun it:\n\n```sh\nmake\n```\n````\n",
            "19 to 22",
            ["unlisted"],
            "own-skill",
            id="the-block-that-reads-as-open-is-sound",
        ),
    ],
)
def test_a_finding_on_an_index_with_a_doubtful_block_holds_whichever_lines_are_code(
    tmp_path: Path, body: str, lines: str, majors: list[str], unknown: str
) -> None:
    """Behind a block that shows another one inside the same fence, or that lacks its closing
    fence, code reads as text and text as code. `own-skill` is listed in each of these files but
    the last, and `checkout` stands only in code, so neither is reported there; `unlisted`, which
    no item names, always is. One NOTE says which lines are not judged and names each skill on
    disk whose listing is not judged. The block it names can be sound, and mending that one can
    bring a wrong finding back, so it says which fences to check and to start from the top."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "own-skill")
    _skill(skills, "unlisted")
    claude_md = _write(tmp_path / "CLAUDE.md", f"# P\n\n{body}")
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=frozenset())

    assert [f.skill for f in findings if f.severity == "MAJOR"] == majors
    (note,) = [f for f in findings if f.severity not in ("MAJOR", "INFO")]
    assert (note.severity, note.skill) == ("NOTE", "CLAUDE.md")
    says = f". No list item in lines {lines} is judged"
    if unknown:
        says += ", nor is whether these skills on disk are listed, since an item names "
        says += f"each: {unknown}"
    assert note.message.endswith(says), note.message
    where = f"any from line {lines.split()[0]} on, or one above it"
    look = f". The fence at fault can be {where}, so check the fences from the top. "
    assert look in note.message, note.message


@pytest.mark.parametrize(
    ("body", "lines", "cause", "majors"),
    [
        pytest.param(
            "- own-skill\n  ```\n  run it\n- made-up\n  ```\n  run it\n\n- long-gone\n",
            "6 to 11",
            "has a line indented less than its opening fence",
            ["long-gone"],
            id="two-items-that-each-lack-a-closing-fence",
        ),
        pytest.param(
            "- own-skill\n  ```\n  run it\n- made-up\n```\nrun it\n\n- checkout\n",
            "6 to 12",
            "has a line indented less than its opening fence",
            [],
            id="the-fence-that-seems-to-close-opens-the-next-block",
        ),
        pytest.param(
            "- own-skill\n  ```\n  run it\n```\nwords\n\n```\n- made-up\n```\n\n- checkout\n",
            "6 to 15",
            "has a line indented less than its opening fence",
            [],
            id="the-closing-fence-stands-outside-the-item",
        ),
        pytest.param(
            "- own-skill\n\n<!--\n```\n-->\n\n- made-up\n\n<!--\n```\n-->\n",
            "8 to 15",
            "starts in an HTML comment that ends inside it",
            [],
            id="two-comments-that-each-hold-one-fence",
        ),
        pytest.param(
            "- own-skill\n\n<!-- note\n```text -->\n\n- made-up\n\n```\nrun it\n",
            "8 to 13",
            "starts in an HTML comment that ends inside it",
            [],
            id="the-comment-ends-on-the-line-of-the-fence",
        ),
        pytest.param(
            "- own-skill\n\n<div>\n```\n</div>\n\n- made-up\n\n<div>\n```\n</div>\n",
            "8 to 15",
            "starts in the block of an HTML tag that ends inside it",
            [],
            id="two-html-blocks-that-each-hold-one-fence",
        ),
        pytest.param(
            "- own-skill\n\n<example>\n```\n</example>\n\n- made-up\n\n"
            "<example>\n```\n</example>\n",
            "8 to 15",
            "starts in the block of an HTML tag that ends inside it",
            [],
            id="a-tag-of-any-name-alone-on-its-line",
        ),
        pytest.param(
            "- own-skill\n\n<pre>\n```\n</pre>\n- made-up\n<pre>\n```\n</pre>\n",
            "8 to 13",
            "starts in the block of an HTML tag that ends inside it",
            [],
            id="a-raw-text-block-that-ends-on-its-closing-tag",
        ),
        pytest.param(
            "- own-skill\n\n```\n    ```\n```\nwords\n\n- made-up\n\n    ```\n",
            "7 to 14",
            "has a closing fence indented four or more columns past its opening one",
            [],
            id="a-closing-fence-indented-by-four-closes-nothing",
        ),
        pytest.param(
            "- own-skill\n\n```\n    ```\n```\n- made-up\n```\n",
            "7 to 11",
            "has a closing fence indented four or more columns past its opening one",
            [],
            id="one-such-line-turns-every-fence-below-it",
        ),
        pytest.param(
            "- own-skill\n\n  ```\nx\n      ```\n```\n- made-up\n```\n",
            "7 to 12",
            "has a line indented less than its opening fence",
            [],
            id="such-a-line-in-a-block-named-for-another-cause",
        ),
        pytest.param(
            "- own-skill\n\n<div>\n```\n\n  ```\n```\n- made-up\n```\n",
            "8 to 13",
            "starts in the block of an HTML tag that ends inside it",
            [],
            id="an-indented-fence-below-an-html-block-opens-one-to-the-end",
        ),
    ],
)
def test_a_listed_name_between_two_fences_that_markdown_does_not_pair_is_never_passed_over(
    tmp_path: Path, body: str, lines: str, cause: str, majors: list[str]
) -> None:
    """Markdown ends a code block with the list item that holds it, and a fence in an HTML comment
    opens none. So `made-up` is a listed item here, while the fences around it read as one block. A
    NOTE says so and names the lines that are not judged. Red before the fix, each: the made-up
    name passed without a word."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "own-skill")
    claude_md = _write(tmp_path / "CLAUDE.md", f"# P\n\n## Skills\n\n{body}")
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=frozenset())

    assert [f.skill for f in findings if f.severity == "MAJOR"] == majors
    (note,) = [f for f in findings if f.severity not in ("MAJOR", "INFO")]
    assert (note.severity, note.skill) == ("NOTE", "CLAUDE.md")
    assert cause in note.message, note.message
    assert f". No list item in lines {lines} is judged" in note.message, note.message


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("```\n- made-up\n```\n", id="plain"),
        pytest.param("  ```sh\n\n  - made-up\n  ```\n", id="in-an-item"),
        pytest.param("\t```sh\n    - made-up\n\t```\n", id="in-an-item-with-tabs"),
        pytest.param("<!--\n```\n- made-up\n```\n-->\n", id="whole-in-a-comment"),
        pytest.param("```html\n<!-- x\n-->\n- made-up\n```\n", id="shows-a-comment"),
        pytest.param(
            "Write `<!--` first.\n\n```mermaid\nA --> B\n- made-up\n```\n",
            id="shows-an-arrow-below-a-comment-mark-in-a-sentence",
        ),
        pytest.param("<!-- x -->\n```\nA --> B\n```\n", id="below-a-comment"),
        pytest.param(
            "<div>\n```\n- made-up\n```\n</div>\n", id="whole-in-an-html-block"
        ),
        pytest.param(
            "<details>\n<summary>x</summary>\n\n```\n- made-up\n\n```\n</details>\n",
            id="below-the-blank-line-that-ends-an-html-block",
        ),
        pytest.param(
            "<pre>x</pre>\n```\n- made-up\n\n```\n",
            id="below-a-raw-text-block-of-one-line",
        ),
        pytest.param(
            "Words\n<span>\n```\n- made-up\n\n```\n",
            id="below-a-lone-tag-that-runs-on-from-a-paragraph",
        ),
        pytest.param(
            "<https://example.com>\n```\n- made-up\n\n```\n", id="below-an-autolink"
        ),
        pytest.param(
            "```html\n<div>\n```\n\n```\n- made-up\n\n```\n", id="shows-an-html-tag"
        ),
        pytest.param(
            "- See:\n\n  ```\n  - made-up\n     ```\n",
            id="closing-fence-three-past-the-opening-one-in-a-list-item",
        ),
    ],
)
def test_a_code_block_whose_fences_belong_together_gets_no_finding(
    tmp_path: Path, body: str
) -> None:
    """The counterpart: a name in such a block is an example, and the audit says nothing of it."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "own-skill")
    claude_md = _write(
        tmp_path / "CLAUDE.md", f"# P\n\n## Skills\n\n- own-skill\n{body}"
    )
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=frozenset())

    assert [f for f in findings if f.severity != "INFO"] == []


def test_an_unreadable_catalog_suppresses_the_ghost_check_instead_of_guessing(
    tmp_path: Path,
) -> None:
    """The regression this exists for: treating an unknown catalog as an empty one reports
    every plugin skill in the index as a ghost -- a wrong answer dressed as a finding."""
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    claude_md = _claude_md(
        tmp_path, "`/lemmi-ai-kit-core:commit-message` - write a commit message"
    )
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=None)

    assert not any("ghost listing" in f.message for f in findings)
    assert any(
        "plugin catalog could not be read" in f.message
        for f in findings
        if f.severity == "NOTE"
    )


def test_a_name_only_mentioned_outside_the_skills_section_is_not_a_listing(
    tmp_path: Path,
) -> None:
    """Structural scope, not a whole-file grep: prose that mentions a skill is not an index
    entry, and treating it as one hides real drift."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "on-disk")
    _write(
        tmp_path / "CLAUDE.md",
        "# Project\n\n## Notes\n\n- on-disk is great\n\n## Skills\n\n- (none)\n",
    )
    findings = checks.audit_skills(
        skills, claude_md=tmp_path / "CLAUDE.md", shipped=frozenset()
    )

    assert any("registration drift" in f.message for f in findings)


def test_an_item_in_a_code_block_lists_no_skill(tmp_path: Path) -> None:
    """A closed block under `## Skills` shows an example: a skill on disk that only the example
    names is not listed, and the finding says where the name stands; a name in it that exists
    nowhere is no ghost. The items around the block are read as before."""
    skills = tmp_path / ".claude" / "skills"
    for name in ("own-skill", "shown", "unlisted"):
        _skill(skills, name)
    claude_md = _write(
        tmp_path / "CLAUDE.md",
        "# P\n\n## Skills\n\nOne line for each:\n\n```markdown\n- shown\n- made-up\n```\n\n"
        "- own-skill\n- long-gone\n",
    )
    findings = checks.audit_skills(skills, claude_md=claude_md, shipped=frozenset())

    found = {f.skill: f.message for f in findings if f.severity != "INFO"}
    assert list(found) == ["shown", "unlisted", "long-gone"]
    assert ["code block" in message for message in found.values()] == [
        True,
        False,
        False,
    ]


def test_no_claude_md_is_a_note_not_a_major(tmp_path: Path) -> None:
    """The kit's own repository has no CLAUDE.md, and an adopter may not have scaffolded
    yet -- neither is a defect in their skills."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "fine")
    findings = checks.audit_skills(skills, claude_md=tmp_path / "CLAUDE.md")

    assert not [f for f in findings if f.severity == "MAJOR"]
    assert any("registration is unchecked" in f.message for f in findings)


def _drift_below_the_skills_index(tmp_path: Path, heading: str) -> list[str]:
    """The skills reported as registration drift when CLAUDE.md holds the kit's printed
    `skills-index` block, then `heading`, then one item for the project skill
    `release-notes`, which exists on disk."""
    skills = tmp_path / ".claude" / "skills"
    if not skills.is_dir():
        _skill(skills, "release-notes")
    block = scaffold.render_skills_index(manifest_module.load_manifest())
    item = "- `/release-notes` - draft release notes from merged pull requests\n"
    claude_md = _write(
        tmp_path / "CLAUDE.md", f"# CLAUDE.md\n\n{block}\n{heading}\n{item}"
    )
    findings = checks.audit_skills(
        skills, claude_md=claude_md, shipped=checks.shipped_skill_names()
    )
    return [f.skill for f in findings if "registration drift" in f.message]


def test_a_project_item_carried_below_the_skills_index_block_is_still_listed(
    tmp_path: Path,
) -> None:
    """kit-setup Step 3 carries a project's own items directly below the `skills-index` end
    marker, under `### Project skills`. Neither that heading nor the marker line ends the
    `## Skills` section for the audit, so the item is still listed. The planted control puts
    the same item under a level-2 heading, outside the section, where it is reported, which
    shows the check can fire."""
    assert _drift_below_the_skills_index(tmp_path, "### Project skills") == []
    assert _drift_below_the_skills_index(tmp_path, "## Project skills") == [
        "release-notes"
    ]


def test_a_level_1_heading_ends_the_skills_section_and_a_fenced_comment_does_not(
    tmp_path: Path,
) -> None:
    """An item under a `# ` heading after the index is not a listing, as `scaffold` and
    kit-setup's Step 3 cut the section. A `# ` line inside a code fence is a shell comment,
    not a heading, so the items after it are still listed."""
    assert _drift_below_the_skills_index(tmp_path, "# Team notes") == ["release-notes"]
    fenced = "```sh\n# install it first\n## then run it\n```"
    assert _drift_below_the_skills_index(tmp_path, fenced) == []


# --- audit-skills: a project skill named like a kit skill ---------------------------------


def test_a_project_skill_named_like_a_kit_skill_is_one_note(tmp_path: Path) -> None:
    """A stale copy of a kit skill keeps the bare name on Claude Code, so the audit names
    it, with the plugin name that reaches the kit's own, for every pack's skills, not only
    Core's; a project's skill of its own is left out, and a NOTE fails no `--fail-on`."""
    catalog = manifest_module.load_manifest().registry.skills
    kit_skill = catalog[0]
    other = next(s for s in catalog if s.plugin_name != kit_skill.plugin_name)
    skills = tmp_path / ".claude" / "skills"
    for name in (kit_skill.name, other.name, "own-skill"):
        _skill(skills, name)
    findings = checks.audit_skills(
        skills,
        claude_md=_claude_md(tmp_path, kit_skill.name, other.name, "own-skill"),
        shipped=frozenset(),
    )

    (note,) = [f for f in findings if f.severity != "INFO"]
    assert note.severity == "NOTE"
    assert note.message.startswith("2 ")
    for planted in (kit_skill, other):
        assert f" {planted.plugin_name}:{planted.name})" in note.message
    assert "own-skill" not in note.message


def test_the_kit_name_note_asks_codex_too_before_a_copy_is_deleted(
    tmp_path: Path,
) -> None:
    """Claude Code's plugin list says nothing of Codex, which reads `.agents/skills`: a copy
    deleted on that list alone may be the only one Codex has."""
    kit_skill = manifest_module.load_manifest().registry.skills[0]
    skills = tmp_path / ".agents" / "skills"
    _skill(skills, kit_skill.name)
    findings = checks.audit_skills(
        skills, claude_md=_claude_md(tmp_path, kit_skill.name), shipped=frozenset()
    )

    (note,) = [f for f in findings if f.severity != "INFO"]
    assert (
        "Where Codex uses the copy (`.agents/skills`), `codex plugin list` must say "
        "enabled for each of them too"
    ) in note.message


def test_a_project_with_no_claude_md_is_still_checked_for_kit_names(
    tmp_path: Path,
) -> None:
    """The check reads the skills folder, not the index, so a project with no CLAUDE.md
    still gets it, beside the note that registration is unchecked."""
    kit_skill = manifest_module.load_manifest().registry.skills[0]
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, kit_skill.name)
    findings = checks.audit_skills(
        skills, claude_md=tmp_path / "CLAUDE.md", shipped=frozenset()
    )

    notes = [f.message for f in findings if f.severity == "NOTE"]
    assert any(f" {kit_skill.plugin_name}:{kit_skill.name})" in n for n in notes), notes


def test_a_kit_named_copy_that_does_not_parse_is_still_named(tmp_path: Path) -> None:
    """A broken copy holds the bare name as a sound one does, so the reader learns that it is
    a kit skill's name before repairing it."""
    kit_skill = manifest_module.load_manifest().registry.skills[0]
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, kit_skill.name)
    broken = skills / kit_skill.name / "SKILL.md"
    broken.write_text(f"---\nname: {kit_skill.name}\n", encoding="utf-8")
    findings = checks.audit_skills(
        skills, claude_md=_claude_md(tmp_path, kit_skill.name), shipped=frozenset()
    )

    assert any(f.severity == "BLOCKER" for f in findings), findings
    notes = [f.message for f in findings if f.severity == "NOTE"]
    assert any(f" {kit_skill.plugin_name}:{kit_skill.name})" in n for n in notes), notes


def test_a_project_with_no_kit_named_skill_gets_no_note(tmp_path: Path) -> None:
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "own-skill")
    findings = checks.audit_skills(
        skills, claude_md=_claude_md(tmp_path, "own-skill"), shipped=frozenset()
    )

    assert [f for f in findings if f.severity != "INFO"] == []


def test_a_pack_folder_is_not_checked_for_kit_names(tmp_path: Path) -> None:
    """The kit's own pack folders hold the shipped skills and reach the audit with no
    CLAUDE.md: checking them would name every skill the kit ships in its own CI step."""
    kit_skill = manifest_module.load_manifest().registry.skills[0]
    _skill(tmp_path, kit_skill.name)
    findings = checks.audit_skills(tmp_path, claude_md=None)

    assert [f for f in findings if f.severity != "INFO"] == []


def test_an_unreadable_catalog_leaves_kit_names_unchecked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cannot-measure is never a pass: with no catalog the audit says the check did not run
    rather than reporting no shared name. The CLI reads the shipped names from the same
    catalog, so they are None here as they are there, and registration says so as well."""

    def unreadable() -> NoReturn:
        raise manifest_module.ManifestError("registry broken on purpose")

    # This replaces the registry read to prove the guard bites: the shipped one is readable.
    monkeypatch.setattr(checks, "load_manifest", unreadable)
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "orchestrate")
    findings = checks.audit_skills(
        skills,
        claude_md=_claude_md(tmp_path, "orchestrate"),
        shipped=None,
    )

    notes = [f for f in findings if f.severity != "INFO"]
    assert [(n.severity, n.skill) for n in notes] == [("NOTE", "(fleet)")] * 2
    assert not any("orchestrate" in n.message for n in notes)


# --- audit-skills CLI surface -------------------------------------------------------------


def test_audit_exits_zero_by_default_even_with_blockers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Findings are review input, not process failures -- that is the default contract the
    three calling skills rely on."""
    skills = tmp_path / ".claude" / "skills"
    (skills / "broken").mkdir(parents=True)

    assert main(["audit-skills", "--project", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "BLOCKER (1)" in out
    assert "review input, not failures" in out


@pytest.mark.parametrize(
    ("threshold", "expected"),
    [("none", 0), ("blocker", 1), ("major", 1), ("minor", 1)],
)
def test_fail_on_gates_at_the_named_severity(
    tmp_path: Path, threshold: str, expected: int
) -> None:
    skills = tmp_path / ".claude" / "skills"
    (skills / "broken").mkdir(parents=True)  # a BLOCKER: no SKILL.md

    assert (
        main(["audit-skills", "--project", str(tmp_path), "--fail-on", threshold])
        == expected
    )


def test_fail_on_ignores_severities_below_the_threshold(tmp_path: Path) -> None:
    """A MINOR-only fleet must not fail a blocker gate."""
    skills = tmp_path / ".claude" / "skills"
    _skill(skills, "with-readme")
    _write(skills / "with-readme" / "README.md", "# nope\n")

    assert (
        main(["audit-skills", "--project", str(tmp_path), "--fail-on", "blocker"]) == 0
    )
    assert main(["audit-skills", "--project", str(tmp_path), "--fail-on", "minor"]) == 1


def test_skills_dir_override_audits_an_arbitrary_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """How this repository audits its own shipped pack, which lives outside `.claude/`."""
    elsewhere = tmp_path / "packaged" / "skills"
    _skill(elsewhere, "fine")

    assert (
        main(
            ["audit-skills", "--project", str(tmp_path), "--skills-dir", str(elsewhere)]
        )
        == 0
    )
    assert "packaged/skills" in capsys.readouterr().out


def test_the_audit_output_is_ascii_even_for_a_non_ascii_skill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    skills = tmp_path / ".claude" / "skills"
    _skill(
        skills,
        "unicode-name",
        frontmatter="---\nname: unicode-name\ndescription: an em-dash — here\n---\n",
    )

    assert main(["audit-skills", "--project", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.isascii(), f"non-ASCII reached stdout: {out!r}"


def test_worst_severity_orders_by_the_published_scale() -> None:
    findings = [
        checks.AuditFinding("MINOR", "a", "m"),
        checks.AuditFinding("BLOCKER", "b", "m"),
        checks.AuditFinding("MAJOR", "c", "m"),
    ]
    assert checks.worst_severity(findings) == "BLOCKER"
    assert checks.worst_severity([]) is None


# --- frontmatter parser -------------------------------------------------------------------


def test_folded_scalars_and_one_nested_level_parse() -> None:
    """The two shapes every shipped skill uses: a folded description and `metadata.type`."""
    fields, error = checks.parse_frontmatter(
        "---\nname: x\ndescription: >\n  first line\n  second line\n"
        "metadata:\n  type: task\n---\n"
    )

    assert error is None
    assert fields is not None
    assert fields["description"] == "first line second line"
    assert fields["metadata"] == {"type": "task"}


def test_a_missing_opening_delimiter_is_reported() -> None:
    fields, error = checks.parse_frontmatter("# No frontmatter\n")

    assert fields is None
    assert error is not None
    assert "opening" in error


# --- fenced content is documentation, not structure ---------------------------------------
#
# Added after review. These files document their own format, so every fenced example is a
# heading, an entry, or a field bullet. Parsing them as real content reported CONFORMING
# entries as broken -- three separate false-positive classes from one missing fence check,
# and a false positive is the failure mode that teaches people to ignore a lint.


def test_a_fenced_date_heading_does_not_split_the_entry_around_it() -> None:
    """It became a real heading, so every field below the fence left the entry with it."""
    text = (
        "# c\n\n## 2026-08-22\n\n### SKILL-ADDED: teaches the format\n"
        "- **What:** write it like\n\n```markdown\n## 2026-01-01\n```\n\n"
        "- **Why:** y\n- **Files:** f\n- **Affected workflows:** none\n"
    )
    assert checks.lint_changelog(text, "x.md") == []


def test_a_fenced_entry_heading_is_not_a_phantom_entry() -> None:
    text = (
        "# c\n\n## 2026-08-22\n\n### INFRA-MODIFIED: documents the format\n"
        "- **What:** entries look like:\n\n```markdown\n### SKILL-ADDED: title\n```\n\n"
        "- **Why:** y\n- **Files:** f\n- **Affected workflows:** none\n"
    )
    assert checks.lint_changelog(text, "x.md") == []


def test_fenced_field_bullets_are_not_a_duplicate_field_block() -> None:
    """A skill that shows the entry format in a fence is not double-appending it."""
    text = (
        "# c\n\n## 2026-08-22\n\n### INFRA-MODIFIED: documents the format\n"
        "- **What:** a\n- **Why:** b\n- **Files:** f\n- **Affected workflows:** none\n\n"
        "```markdown\n- **What:** a\n- **Why:** b\n- **Files:** f\n"
        "- **Affected workflows:** none\n```\n"
    )
    assert checks.lint_changelog(text, "x.md") == []


def test_a_tilde_fence_counts_as_a_fence_too() -> None:
    text = (
        "# c\n\n## 2026-08-22\n\n### SKILL-ADDED: teaches the format\n"
        "- **What:** like so\n\n~~~markdown\n## 2026-01-01\n~~~\n\n"
        "- **Why:** y\n- **Files:** f\n- **Affected workflows:** none\n"
    )
    assert checks.lint_changelog(text, "x.md") == []


def test_a_fenced_status_example_is_not_a_duplicate_handoff_section() -> None:
    text = _GOOD_HANDOFF + "\nExample:\n```markdown\n## Status\nnot real\n```\n"
    assert checks.lint_handoff(text, "h.md") == []


# --- entries above the first heading ------------------------------------------------------


def test_an_entry_above_the_first_heading_is_reported() -> None:
    """Added after review. Entries are filed under headings, so one that precedes the first
    heading belongs to no block -- invisible to the required-field, taxonomy and date
    checks. The file linted CLEAN while the entry was broken."""
    findings = checks.lint_changelog(
        "# Title\n\n### SKILL-ADDED: orphan\n- **What:** x\n", "x.md"
    )

    assert len(findings) == 1
    assert "above the first '## ' heading" in findings[0].message
    assert findings[0].line == 3


def test_an_orphan_entry_is_reported_in_every_data_file(tmp_path: Path) -> None:
    orphan = "# t\n\n### [2026-08-22] a thing\n- **Context**: x\n"
    for lint in (checks.lint_learnings, checks.lint_changelog, checks.lint_hypotheses):
        findings = [f for f in lint(orphan, "x.md") if "above the first" in f.message]
        assert len(findings) == 1, lint.__name__


def test_a_fenced_entry_before_any_heading_is_not_an_orphan() -> None:
    """A file whose header block shows the entry format has not lost an entry."""
    text = "# t\n\nEntries look like:\n\n```markdown\n### SKILL-ADDED: title\n```\n"
    assert checks.lint_changelog(text, "x.md") == []


def test_the_inventory_attributes_entries_above_the_first_section() -> None:
    """Without the row, the per-section counts silently fail to add up to the total."""
    lines = checks.inventory(
        "# t\n\n### [2026-01-01] orphan\n\n## A\n\n### [2026-01-02] one\n", "x.md"
    )

    assert "  (above the first section)  entries=1" in lines
    assert "entries=2  sections=1" in lines[0]


def test_the_learnings_inventory_lists_a_bracketed_heading_outside_a_fence_and_no_other() -> (
    None
):
    """G-5: an entry of the learnings inventory is a `### [` heading outside a fenced block. A
    fenced one, one without `[`, a deeper or an indented one, and a `## ` section heading inside
    a fence are not listed or counted; the changelog's and the ledger's inventory keep reading
    every `### ` line, since their entries carry no bracket."""
    text = (
        "## Common Pitfalls\n\n"
        "### [2026-01-01] listed\n"
        "```\n### [2026-01-02] fenced\n## Fenced Section\n```\n"
        "### Not an entry\n"
        "#### [2026-01-03] deeper\n"
        "  ### [2026-01-04] indented\n"
        "### [2026-01-05] also listed\n"
    )

    lines = checks.inventory(text, "x.md")

    assert "entries=2  sections=1" in lines[0], lines
    rows = lines[lines.index("--- ENTRIES ---") + 1 :]
    assert rows == ["3\t[2026-01-01] listed", "11\t[2026-01-05] also listed"]
    assert "entries=4  sections=2" in checks.heading_inventory(text, "x.md")[0]


# --- explicit dispatch --------------------------------------------------------------------


def test_an_unknown_lint_target_raises_instead_of_resolving_silently() -> None:
    """Argparse guards the CLI, but these are library functions: the old code mapped any
    unknown name to the hand-off directory and to the hypotheses lint."""
    with pytest.raises(ValueError, match="unknown lint target"):
        checks.target_path("nonsense", Path("root"))
    with pytest.raises(ValueError, match="not a data-file lint target"):
        checks.lint_file("nonsense", "", "x.md", None)


def test_every_file_target_resolves_to_a_distinct_path(tmp_path: Path) -> None:
    """Guard the table itself: two targets sharing a path would lint the same file twice."""
    paths = {t: checks.target_path(t, tmp_path) for t in checks.LINT_TARGETS}
    assert len(set(paths.values())) == len(checks.LINT_TARGETS), paths


# --- upstream fidelity (W-2) --------------------------------------------------------------
#
# The five pins above compare a shipped document to a kit constant. Both operands come from
# this tree, so they measure CONSISTENCY, never fidelity: a refresh that drops a taxonomy
# member from the document AND from `checks.py` leaves every one of them green. That is not
# hypothetical. `EXPERIMENT-REGISTERED` was absent from the shipped table, from
# `CHANGELOG_TYPES`, and from `ai-improvement-tracker` -- zero occurrences in the whole
# package -- while `test_changelog_types_match_the_shipped_skill` passed, because both of its
# operands had lost the member together.
#
# So these add the third operand. They are skipped without an upstream checkout, which is the
# normal case for a contributor and for CI: the upstream repository is private and its
# location is deliberately not recorded in this repo. A skipped fidelity check is honest; a
# check that cannot fail is not.
#
# The assertion is deliberately ONE-SIDED. The kit is allowed to be ahead of upstream, and is
# (`orchestrate` and `agent-delegate` originated here). What it may not be is silently BEHIND:
# a member upstream defines must either ship here or be named below with a reason.

_DECLARED_VOCABULARY_DIVERGENCES: dict[str, dict[str, str]] = {
    # vocabulary -> {member: why the kit deliberately does not carry it}
    #
    # Empty on purpose, and it is the point of the mechanism rather than an oversight: at the
    # 2026-08-23 sync every member upstream defines is carried. Adding an entry here is a
    # CLAIM -- that the member encodes the source project's policy rather than something an
    # adopter agreed to -- and it belongs in review. Two rules were dropped on exactly that
    # ground (see the `checks.py` vocabularies comment); a third, `EXPERIMENT-REGISTERED`, was
    # recorded as a deliberate drop and turned out to be an accident of a bad merge base. So a
    # reason written here needs to survive the question "was this decided, or explained after
    # the fact?"
}


def _upstream_or_skip() -> tuple[Path, str]:
    """The upstream checkout and the pinned revision, or a skip."""
    repo = resolve_upstream(None)
    if repo is None:
        pytest.skip(f"set ${ENV_VAR} to a real upstream checkout to run this")
    try:
        return repo, load_sync_record().upstream_commit
    except (
        SyncRecordError,
        OSError,
    ) as exc:  # pragma: no cover - record is gated elsewhere
        pytest.skip(f"sync record unusable: {exc}")


def _assert_carried(vocabulary: str, upstream_members: set[str], kit: set[str]) -> None:
    assert upstream_members, (
        f"parsed zero {vocabulary} out of upstream -- the document moved or the regex no "
        "longer matches it. A fidelity check that parses nothing passes vacuously, which is "
        "the failure this whole section exists to prevent."
    )
    declared = _DECLARED_VOCABULARY_DIVERGENCES.get(vocabulary, {})
    missing = {m for m in upstream_members - kit if m not in declared}
    assert not missing, (
        f"upstream defines {vocabulary} this pack does not carry: {sorted(missing)}. Either "
        "carry them (re-merge the skill against its own extraction base, not the pin) or add "
        f"each to _DECLARED_VOCABULARY_DIVERGENCES['{vocabulary}'] with the reason it encodes "
        "the source project's policy rather than an adopter's. Dropping a member from the doc "
        "and the constant together is exactly what the pins above cannot see."
    )


def test_upstream_changelog_types_are_all_carried() -> None:
    repo, pin = _upstream_or_skip()
    try:
        text = read_upstream_file(repo, pin, ".claude/skills/ai-changelog/SKILL.md")
    except UpstreamUnavailable as exc:
        pytest.skip(f"upstream checkout unusable: {exc}")
    _assert_carried(
        "changelog types",
        set(_TABLE_CODE_RE.findall(text)),
        set(checks.CHANGELOG_TYPES),
    )


def test_upstream_hypothesis_categories_are_all_carried() -> None:
    repo, pin = _upstream_or_skip()
    try:
        text = read_upstream_file(
            repo, pin, ".claude/skills/ai-improvement-tracker/SKILL.md"
        )
    except UpstreamUnavailable as exc:
        pytest.skip(f"upstream checkout unusable: {exc}")
    _assert_carried(
        "hypothesis categories",
        set(_TABLE_BOLD_RE.findall(text)),
        set(checks.HYPOTHESIS_CATEGORIES),
    )


def test_upstream_learnings_sections_are_all_carried() -> None:
    """Pairs, not headers: a header carried under a changed slug still breaks the lint."""
    repo, pin = _upstream_or_skip()
    try:
        text = read_upstream_file(
            repo, pin, ".claude/skills/task-learnings/references/learnings-format.md"
        )
    except UpstreamUnavailable as exc:
        pytest.skip(f"upstream checkout unusable: {exc}")
    upstream_pairs = {f"{h} -> {s}" for h, s in _LEARNINGS_ROW_RE.findall(text)}
    kit_pairs = {f"{h} -> {s}" for h, s in checks.LEARNINGS_SECTIONS.items()}
    _assert_carried("learnings sections", upstream_pairs, kit_pairs)


def test_upstream_handoff_contract_is_all_carried() -> None:
    """Sections and statuses are parsed OUT of upstream, not filtered against our own set.

    Filtering a candidate list taken from `checks.py` would make this pass by construction
    -- upstream could add a sixth required section and the assertion could never see it.
    That is the defect class this section exists to close, so the parse has to be able to
    return something the kit does not have.
    """
    repo, pin = _upstream_or_skip()
    try:
        text = read_upstream_file(
            repo, pin, ".claude/skills/parallel-session-safety/SKILL.md"
        )
    except UpstreamUnavailable as exc:
        pytest.skip(f"upstream checkout unusable: {exc}")

    _assert_carried(
        "handoff sections",
        set(_UPSTREAM_HANDOFF_SECTION_RE.findall(text)),
        set(checks.HANDOFF_REQUIRED_SECTIONS),
    )

    status_row = _UPSTREAM_HANDOFF_STATUS_ROW_RE.search(text)
    assert status_row is not None, (
        "no `## Status` contract row found in upstream parallel-session-safety/SKILL.md -- "
        "the document moved and this parse needs updating rather than deleting."
    )
    _assert_carried(
        "handoff statuses",
        set(_BACKTICKED_SLUG_RE.findall(status_row.group(1))),
        set(checks.HANDOFF_STATUSES),
    )


def test_upstream_hypothesis_statuses_are_all_carried() -> None:
    """The fifth of the family, and it completes it.

    An earlier draft of the hand-off filed this as owed on the stated grounds that upstream's
    counterpart is a live data file with no clean parse. That was asserted, not checked, and it
    is false: upstream's `.ai/improvement-hypotheses.md` carries the same `Status lifecycle:`
    line the shipped seed does, so the same two patterns read both sides.
    """
    repo, pin = _upstream_or_skip()
    try:
        text = read_upstream_file(repo, pin, ".ai/improvement-hypotheses.md")
    except UpstreamUnavailable as exc:
        pytest.skip(f"upstream checkout unusable: {exc}")

    lifecycle = _LIFECYCLE_RE.search(text)
    assert lifecycle is not None, (
        "no `Status lifecycle:` line in upstream's improvement-hypotheses.md -- the document "
        "moved and this parse needs updating rather than deleting."
    )
    _assert_carried(
        "hypothesis statuses",
        set(_STATUS_TOKEN_RE.findall(lifecycle.group(1))),
        set(checks.HYPOTHESIS_STATUSES),
    )


# --- the continuation hand-off the planner tells a session to write -----------------------
#
# `initiative-planner` and its roadmap template each say what `## Status` a hand-off reads
# when a session stops at the usage window with the review not run. The hand-off lint is the
# only reader of that field, so the sentence is judged by running the lint over what it
# prints: a status the lint rejects is an instruction to write a hand-off that fails it.

_CONTINUATION_MARKER = "post-task-review not run"
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_RETIRED_CONTINUATION_STATUS = "Status: incomplete"
_GOOD_HANDOFF_STATUS = "in-progress. The second half is not done."
_PLANNER_FILES: tuple[tuple[str, ...], ...] = (
    ("SKILL.md",),
    ("references", "roadmap-template.md"),
)
_PLANNER_FILE_IDS = ["skill", "roadmap-template"]


def _continuation_status(text: str) -> str:
    """The status a file's continuation sentence prints.

    It is the last backticked span of the one sentence that names the marker, read with line
    breaks folded so a re-wrap of the paragraph changes nothing.
    """
    folded = " ".join(text.split())
    sentences = [
        s for s in _SENTENCE_BOUNDARY_RE.split(folded) if _CONTINUATION_MARKER in s
    ]
    assert len(sentences) == 1, (
        f"expected one sentence naming {_CONTINUATION_MARKER!r}, found {len(sentences)}"
    )
    spans = _CODE_SPAN_RE.findall(sentences[0])
    assert spans, "the continuation sentence prints its status in no code span"
    return spans[-1]


def _status_findings(status: str) -> list[str]:
    """What the lint says about `_GOOD_HANDOFF` once `status` is its `## Status` body."""
    assert _GOOD_HANDOFF_STATUS in _GOOD_HANDOFF
    handoff = _GOOD_HANDOFF.replace(_GOOD_HANDOFF_STATUS, status)
    return [
        f.message for f in checks.lint_handoff(handoff, "h.md") if "Status" in f.message
    ]


def test_the_continuation_status_reader_sees_a_planted_positive() -> None:
    """The lint rejects the retired wording and accepts the new, and the reader finds the span."""
    retired = f"Status: incomplete {_EM} post-task-review not run"
    accepted = f"in-progress {_EM} post-task-review not run"
    assert _status_findings(accepted) == []
    assert any("'## Status' must state one of" in m for m in _status_findings(retired))

    planted = f"One sentence. Its `## Status` reads `{accepted}`, so a reader knows. Then `x`."
    assert _continuation_status(planted) == accepted
    with pytest.raises(AssertionError, match="expected one sentence"):
        _continuation_status("no marker in this text.")


@pytest.mark.parametrize("parts", _PLANNER_FILES, ids=_PLANNER_FILE_IDS)
def test_the_continuation_status_the_planner_prints_passes_the_handoff_lint(
    parts: tuple[str, ...],
) -> None:
    text = _shipped_skill("initiative-planner", *parts).read_text(encoding="utf-8")
    status = _continuation_status(text)
    assert _status_findings(status) == [], (
        f"initiative-planner {'/'.join(parts)} tells a session to write `## Status` as "
        f"{status!r}, which the hand-off lint rejects"
    )


@pytest.mark.parametrize("parts", _PLANNER_FILES, ids=_PLANNER_FILE_IDS)
def test_the_planner_no_longer_prints_the_retired_continuation_status(
    parts: tuple[str, ...],
) -> None:
    text = _shipped_skill("initiative-planner", *parts).read_text(encoding="utf-8")
    assert _RETIRED_CONTINUATION_STATUS not in text, (
        f"initiative-planner {'/'.join(parts)} still prints {_RETIRED_CONTINUATION_STATUS!r}"
    )


# --- learnings: the Entity check ----------------------------------------------------------
#
# `Entity` is an optional field. Its check is a note and nothing else, so no test here may find a
# failing finding that the same buffer without its Entity lines does not have.

_ENTITY_STRAY_ID = "LAK-S999"
_ENTITY_STRAY_NOTE = f"Entity id '{_ENTITY_STRAY_ID}' is shaped like a kit id but no registry row holds it"
_ENTITY_EMPTY_NOTE = "Entity value is empty"
_ENTITY_GAP_NOTE = "Entity list has an empty item between commas"
_ENTITY_BARE_TOOL_NOTE = "Entity item 'cc:' names no tool, write 'cc:<Tool>'"


def _learnings_with_entity(value: str | None) -> str:
    """`_GOOD_LEARNINGS` with an `Entity` field of this value; `None` leaves the field out."""
    if value is None:
        return _GOOD_LEARNINGS
    return _GOOD_LEARNINGS + f"- **Entity**: {value}".rstrip() + "\n"


def _entity_registry() -> manifest_module.Registry:
    """One live skill with an alias, one live subcommand and one retired skill."""
    data: dict[str, object] = {
        "skills": [
            {
                "name": "kit-a",
                "id": "LAK-S001",
                "aliases": ["old-kit-a"],
                "profile": "core",
                "invocation": "user",
                "summary": "a skill",
            }
        ],
        "commands": [{"name": "lint", "id": "LAK-C001", "aliases": []}],
        "retired": [
            {
                "name": "gone-skill",
                "id": "LAK-S003",
                "kind": "skill",
                "retired": "2026-12-01",
            }
        ],
    }
    return manifest_module.registry_from_data(data)


@pytest.mark.parametrize(
    "value",
    [
        "LAK-S001",
        "LAK-C001",
        "LAK-S003",
        "kit-a",
        "old-kit-a",
        "gone-skill",
        "lint",
        "`LAK-S001`",
        "LAK-S001, cc:Bash, none",
        "my-local-skill",
        "cc:Bash",
        "cc: Bash",
        "none",
        "LAK-skill",
        # A known id with text around it is still a known id.
        "LAK-S001 (the cause)",
        "LAK-S001.",
        "**LAK-S001**",
        "[LAK-S001]",
        "LAK-S001; LAK-C001",
        # Not a token: a name that holds an id-shaped run joined to other word characters or hyphens.
        "LAK-S001-foo",
        "old-LAK-S999",
        "xLAK-S999",
        "LAK-S12abc",
    ],
)
def test_entity_values_that_name_something_known_or_are_plain_names_draw_nothing(
    value: str,
) -> None:
    """kit-usage-analytics#TC-85, function level: a live id of either kind, a retired id, a name, an alias, a retired
    name, a backticked id, a list, a Claude Code tool, `none`, a bare name the registry does not
    list, a known id with text around it, and a name that merely contains an id-shaped run all pass
    with no finding and no note."""
    text = _learnings_with_entity(value)

    assert checks.lint_learnings(text, "x.md", registry=_entity_registry()) == []


@pytest.mark.parametrize(
    ("value", "problems"),
    [
        (_ENTITY_STRAY_ID, (_ENTITY_STRAY_NOTE,)),
        # A held id written in other case is reported as a spelling, not as an id no row holds.
        (
            "lak-s001",
            ("Entity id 'lak-s001' is not written as the registry id LAK-S001",),
        ),
        (
            "Lak-C001",
            ("Entity id 'Lak-C001' is not written as the registry id LAK-C001",),
        ),
        # The control: the same shape, held by no row in any case.
        (
            "lak-s999",
            (
                "Entity id 'lak-s999' is shaped like a kit id but no registry row holds it",
            ),
        ),
        # An id with text around it is still an id: one note, for the token.
        ("LAK-S999 (the cause)", (_ENTITY_STRAY_NOTE,)),
        ("LAK-S999.", (_ENTITY_STRAY_NOTE,)),
        ("**LAK-S999**", (_ENTITY_STRAY_NOTE,)),
        ("[LAK-S999]", (_ENTITY_STRAY_NOTE,)),
        ("LAK-S999; LAK-S001", (_ENTITY_STRAY_NOTE,)),
        ("LAK-S001 (see LAK-S999)", (_ENTITY_STRAY_NOTE,)),
        (
            "LAK-S999 and LAK-S998",
            ("Entity id 'LAK-S999' is", "Entity id 'LAK-S998' is"),
        ),
        ("LAK-X001", ("Entity id 'LAK-X001' is shaped like a kit id",)),
        ("LAK-S12", ("Entity id 'LAK-S12' is shaped like a kit id",)),
        (
            "LAK-S001, LAK-S998, LAK-S999",
            ("Entity id 'LAK-S998' is", "Entity id 'LAK-S999' is"),
        ),
        ("LAK-S999, LAK-S999", (_ENTITY_STRAY_NOTE,)),
        ("", (_ENTITY_EMPTY_NOTE,)),
        ("``", (_ENTITY_EMPTY_NOTE,)),
        ("LAK-S001,", (_ENTITY_GAP_NOTE,)),
        ("LAK-S001, , lint, ,", (_ENTITY_GAP_NOTE,)),
        ("cc:", (_ENTITY_BARE_TOOL_NOTE,)),
        ("cc:  ", (_ENTITY_BARE_TOOL_NOTE,)),
        ("kit-a, cc:, LAK-S999", (_ENTITY_BARE_TOOL_NOTE, _ENTITY_STRAY_NOTE)),
    ],
)
def test_entity_problems_are_notes_one_per_entry_per_problem(
    value: str, problems: tuple[str, ...]
) -> None:
    """kit-usage-analytics#TC-85, function level: an id-shaped token no row holds (any letter, either case, with or
    without text around it), an empty value, an empty item and a bare `cc:` each give ONE note
    naming the entry and its line, however often the problem repeats in the value; none of them is
    a finding."""
    _assert_entity_notes(_learnings_with_entity(value), problems)


def _assert_entity_notes(text: str, problems: tuple[str, ...]) -> None:
    """The first entry of `text` draws exactly these notes, in order, and no finding."""
    findings = checks.lint_learnings(text, "x.md", registry=_entity_registry())

    assert [f for f in findings if not f.note] == []
    assert len(findings) == len(problems)
    for finding, problem in zip(findings, problems, strict=True):
        assert finding.note
        assert problem in finding.message
        assert "[2026-08-22] A thing that bites" in finding.message
        assert finding.line == _entry_line(text, 1)


def test_an_entity_line_inside_a_code_fence_is_an_example_and_is_not_read() -> None:
    """kit-usage-analytics#TC-85, function level: a fenced `- **Entity**:` example in an entry's body is not the
    entry's Entity. The control is the same line unfenced, which gives its note; beside a real
    Entity line, only the real one is read."""
    example = "```\n- **Entity**: LAK-S999\n```\n"

    _assert_entity_notes(_GOOD_LEARNINGS + example, ())
    _assert_entity_notes(
        _GOOD_LEARNINGS + "- **Entity**: LAK-S999\n", (_ENTITY_STRAY_NOTE,)
    )
    _assert_entity_notes(
        _GOOD_LEARNINGS + example + "- **Entity**: LAK-S998\n",
        ("Entity id 'LAK-S998' is",),
    )


@pytest.mark.parametrize(
    ("values", "problems"),
    [
        # A double append: the stray id is on the second line, which `fields_of` would not see.
        (("LAK-S001", "LAK-S999"), (_ENTITY_STRAY_NOTE,)),
        # The controls: on the first line, and nothing wrong on either line.
        (("LAK-S999", "LAK-S001"), (_ENTITY_STRAY_NOTE,)),
        (("LAK-S001", "lint"), ()),
        # The same problem on both lines is one note; different problems are one note each.
        (("LAK-S999", "LAK-S999"), (_ENTITY_STRAY_NOTE,)),
        (("", "LAK-S999"), (_ENTITY_EMPTY_NOTE, _ENTITY_STRAY_NOTE)),
    ],
)
def test_every_entity_line_of_an_entry_is_checked_once_per_distinct_problem(
    values: tuple[str, ...], problems: tuple[str, ...]
) -> None:
    """kit-usage-analytics#TC-85, function level: an entry with several `- **Entity**:` lines (a double append) has
    each of them checked, and a problem that repeats across them gives one note."""
    lines = "".join(f"- **Entity**: {value}".rstrip() + "\n" for value in values)

    _assert_entity_notes(_GOOD_LEARNINGS + lines, problems)


def test_a_retired_id_is_a_known_id_and_an_unlisted_one_is_not() -> None:
    """kit-usage-analytics#TC-98: given a registry that holds one retired id, `LAK-S003`, an entry whose Entity is that
    id draws no note; the control, the same entry with `LAK-S998`, draws exactly one."""
    registry = manifest_module.Registry(
        skills=(),
        commands=(),
        retired=(
            manifest_module.RetiredEntry(
                id="LAK-S003",
                name="gone-skill",
                kind="skill",
                retired="2026-12-01",
                replaced_by=None,
            ),
        ),
    )

    assert (
        checks.lint_learnings(
            _learnings_with_entity("LAK-S003"), "x.md", registry=registry
        )
        == []
    )
    control = checks.lint_learnings(
        _learnings_with_entity("LAK-S998"), "x.md", registry=registry
    )
    assert len(control) == 1
    assert control[0].note
    assert "Entity id 'LAK-S998' is shaped like a kit id" in control[0].message


def test_entity_is_checked_only_for_entries_the_since_policy_keeps() -> None:
    """kit-usage-analytics#TC-85, function level: an entry the `since` policy skips is skipped by the Entity check too;
    the control is the same buffer with an earlier `since`."""
    text = _learnings_with_entity(_ENTITY_STRAY_ID)
    registry = _entity_registry()

    kept = checks.lint_learnings(
        text, "x.md", since=date(2026, 8, 1), registry=registry
    )
    skipped = checks.lint_learnings(
        text, "x.md", since=date(2026, 9, 1), registry=registry
    )

    assert [f.note for f in kept] == [True]
    assert skipped == []


def test_entity_is_checked_in_a_non_canonical_section_too() -> None:
    """kit-usage-analytics#TC-85, function level: an entry under a section that is tolerated until drained is still an
    entry, so its Entity value is checked; the section's own note stays."""
    text = _learnings_with_entity(_ENTITY_STRAY_ID).replace(
        "## Common Pitfalls", "## Some Other Bucket"
    )
    findings = checks.lint_learnings(text, "x.md", registry=_entity_registry())

    assert all(f.note for f in findings)
    assert [("tolerated until drained" in f.message) for f in findings] == [True, False]
    assert _ENTITY_STRAY_NOTE in findings[1].message


_ENTITY_ROWS: list[tuple[str, str | None]] = [
    ("live id", "LAK-S001"),
    ("name", "kit-setup"),
    ("stray id", _ENTITY_STRAY_ID),
    ("tool", "cc:Bash"),
    ("local skill", "my-local-skill"),
    ("nothing", "none"),
    ("malformed", ""),
    ("no entity", None),
]


def _entity_buffer(*, with_a_finding: bool) -> str:
    """An intake with one entry per row of `_ENTITY_ROWS`; with a finding, a last entry also lacks
    its Impact, which fails the run."""
    entries = [
        f"### [2026-08-22] {title}\n"
        "- **Context**: doing the task\n"
        "- **Finding**: it bites\n"
        "- **Impact**: do not do that\n"
        "- **Category**: pitfall\n"
        + (f"- **Entity**: {value}".rstrip() + "\n" if value is not None else "")
        for title, value in _ENTITY_ROWS
    ]
    if with_a_finding:
        entries.append(
            "### [2026-08-22] no impact\n"
            "- **Context**: doing the task\n"
            "- **Finding**: it bites\n"
            "- **Category**: pitfall\n"
        )
    return "# Project Learnings\n\n---\n\n## Common Pitfalls\n\n" + "\n".join(entries)


def _lint_learnings_run(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[int, list[str]]:
    """The exit code of `lint learnings` on a project and the lines it printed."""
    code = main(["lint", "learnings", "--project", str(root)])
    return code, capsys.readouterr().out.splitlines()


def _error_messages(printed: list[str]) -> list[str]:
    """The failing findings among the printed lines, without their `where:line: ERROR ` prefix."""
    return [line.partition(": ERROR ")[2] for line in printed if ": ERROR " in line]


@pytest.mark.parametrize("with_a_finding", [False, True], ids=["passing", "failing"])
def test_lint_learnings_notes_a_stray_entity_id_and_a_malformed_line_and_no_more(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], with_a_finding: bool
) -> None:
    """kit-usage-analytics#TC-85: through the command, a buffer with Entity values of every form prints one note for the
    stray `LAK-S999` and one for the malformed line, naming their entries, and none for the others;
    the exit code, the finding count and the findings are those of the same buffer without its
    Entity lines, on a passing buffer and on a failing one. The shipped registry holds no alias, so
    the alias form of the case is a live name here, and aliases are covered at function level."""
    registry = manifest_module.load_manifest().registry
    assert _ENTITY_STRAY_ID not in {
        row.id for row in (*registry.skills, *registry.commands, *registry.retired)
    }, "the planted stray id must not be a registry id, or this test has no positive"
    text = _entity_buffer(with_a_finding=with_a_finding)
    without = "\n".join(
        line for line in text.splitlines() if not line.startswith("- **Entity**")
    )
    assert without.count("Entity") == 0 and text.count("- **Entity**") == 7

    with_code, with_out = _lint_learnings_run(
        _project(tmp_path / "with", learnings=text), capsys
    )
    without_code, without_out = _lint_learnings_run(
        _project(tmp_path / "without", learnings=without), capsys
    )

    notes = [line for line in with_out if "Entity" in line]
    where = ".ai/learnings.md"
    assert len(notes) == 2
    assert notes[0].startswith(f"{where}:{_entry_line(text, 3)}: ")
    assert "[2026-08-22] stray id" in notes[0]
    assert _ENTITY_STRAY_NOTE in notes[0]
    assert notes[1].startswith(f"{where}:{_entry_line(text, 7)}: ")
    assert "[2026-08-22] malformed" in notes[1]
    assert _ENTITY_EMPTY_NOTE in notes[1]
    assert not [line for line in without_out if "Entity" in line]

    count = 1 if with_a_finding else 0
    verdict = (
        "LINT FAILED (1 finding(s))" if with_a_finding else "LINT PASSED (0 finding(s))"
    )
    assert with_code == without_code == count
    assert (
        with_out[-2:]
        == without_out[-2:]
        == [
            f"--- learnings: {count} finding(s) ---",
            verdict,
        ]
    )
    assert _error_messages(with_out) == _error_messages(without_out)
    assert len(_error_messages(with_out)) == count


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (
            manifest_module.ManifestError("registry broken on purpose"),
            "ManifestError: registry",
        ),
        (
            FileNotFoundError(2, "No such file or directory", "/nowhere/manifest.toml"),
            "(FileNotFoundError);",
        ),
        (ValueError("bad toml (at line 3, column 1)"), "ValueError: bad toml"),
    ],
    ids=["manifest error", "missing file", "bad toml"],
)
def test_an_unreadable_registry_gives_one_note_and_leaves_the_verdict(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    reason: str,
) -> None:
    """kit-usage-analytics#TC-86: with the registry read made to fail, `lint learnings` prints exactly one note that the
    Entity check did not run, with the reason and no path in it, and none of the per-value notes;
    the exit code and the finding count are those of the run that could read it."""
    root = _project(tmp_path, learnings=_entity_buffer(with_a_finding=True))
    readable_code, readable_out = _lint_learnings_run(root, capsys)
    # The control: with a readable registry the same buffer prints its two per-value notes.
    assert len([line for line in readable_out if "Entity" in line]) == 2

    def unreadable() -> NoReturn:
        raise error

    # This replaces the registry read to prove the guard bites: the shipped registry is readable,
    # so only a read that fails can reach the branch under test.
    monkeypatch.setattr(checks, "load_manifest", unreadable)
    code, out = _lint_learnings_run(root, capsys)

    notes = [line for line in out if "Entity" in line]
    assert len(notes) == 1
    assert "Entity check did not run" in notes[0]
    assert reason in notes[0]
    assert "manifest.toml" not in "\n".join(out)
    assert code == readable_code == 1
    assert (
        out[-2:]
        == readable_out[-2:]
        == [
            "--- learnings: 1 finding(s) ---",
            "LINT FAILED (1 finding(s))",
        ]
    )


def test_an_unreadable_registry_is_not_read_for_a_buffer_with_no_entity_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """kit-usage-analytics#TC-86, the other side: a buffer with no Entity value gives nothing to check, so the registry
    is never read and an unreadable one draws no note; the control is a buffer with one."""

    def unreadable() -> NoReturn:
        raise manifest_module.ManifestError("registry broken on purpose")

    # This replaces the registry read to prove the guard bites: a read would raise.
    monkeypatch.setattr(checks, "load_manifest", unreadable)

    assert checks.lint_learnings(_GOOD_LEARNINGS, "x.md") == []
    (note,) = checks.lint_learnings(_learnings_with_entity("none"), "x.md")
    assert note.note
    assert "Entity check did not run" in note.message


# --- a file that is no regular file -------------------------------------------------------------

_NOT_READ = "cannot be read (NotARegularFile)"
# Each file that a lint finds by itself: the target that reads it, the exit code, what the run says.
# The last two are read for a note and for the last drain alone, so the run keeps its verdict.
_FOUND_BY_THE_RUN = {
    ".ai/learnings.md": ("learnings", 2, f"NOT CHECKED: .ai/learnings.md {_NOT_READ}"),
    ".ai/learnings/a-task.md": (
        "learnings",
        2,
        f"NOT CHECKED: .ai/learnings/a-task.md {_NOT_READ}",
    ),
    "AGENTS.md": ("instructions", 2, f"NOT CHECKED: AGENTS.md {_NOT_READ}"),
    ".codex/config.toml": (
        "instructions",
        2,
        f"NOT CHECKED: .codex/config.toml {_NOT_READ}",
    ),
    ".ai/handoffs/2026-08-22-x.md": ("handoffs", 2, "not a regular file: "),
    ".ai/learnings/README.md": ("learnings", 0, "LINT PASSED"),
    ".ai/ai-changelog.md": ("handoffs", 0, "LINT PASSED"),
}


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("shape", ["a link to the input", "a named pipe"])
@pytest.mark.parametrize("place", list(_FOUND_BY_THE_RUN))
def test_a_lint_never_waits_on_a_file_it_finds_by_itself(
    tmp_path: Path, place: str, shape: str
) -> None:
    """Git carries a link to `/dev/stdin` into every clone, and a run that opened one read its own
    input, for ever where the caller holds it open; a named pipe waits for a writer. Guard: a run
    that waits fails at the time limit. The control is a link to a regular file, read as the file."""
    target, exit_code, said = _FOUND_BY_THE_RUN[place]
    root = _project(
        tmp_path / "project", learnings=_GOOD_LEARNINGS, changelog=_GOOD_CHANGELOG
    )
    _write(root / "AGENTS.md", "# Rules\n")
    _write(root / ".codex" / "config.toml", "project_doc_max_bytes = 500\n")
    _write(root / ".ai" / "learnings" / "a-task.md", _GOOD_LEARNINGS)
    _write(root / ".ai" / "learnings" / "README.md", "# The store\n")
    _write(root / ".ai" / "handoffs" / "2026-08-22-x.md", _GOOD_HANDOFF)
    held_open, writer = os.pipe()

    def run() -> tuple[int, str]:
        done = subprocess.run(
            [sys.executable, "-B", "-m", "lemmi_ai_kit", "lint", target]
            + ["--project", str(root)],
            env={**os.environ, "CODEX_HOME": str(tmp_path / "no-codex")},
            stdin=held_open,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=30,
        )
        return done.returncode, done.stdout

    try:
        alone = run()
        moved = (root / place).rename(tmp_path / "moved")
        (root / place).symlink_to(moved)
        linked = run()
        (root / place).unlink()
        if shape == "a named pipe":
            os.mkfifo(root / place)
        else:
            (root / place).symlink_to("/dev/stdin")
        code, out = run()
    finally:
        os.close(held_open)
        os.close(writer)

    assert alone[0] == 0, alone[1]
    assert linked == alone
    assert (code, said in out) == (exit_code, True), out


def test_a_folder_in_a_files_place_keeps_its_own_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reading a folder fails at once and says so: only what can wait is refused before the read."""
    root = _project(tmp_path)
    (root / ".ai" / "learnings.md").mkdir()
    with pytest.raises(OSError) as refused:
        (root / ".ai" / "learnings.md").read_bytes()

    assert main(["lint", "learnings", "--project", str(root)]) == 2
    said = f"cannot be read ({type(refused.value).__name__})"
    assert said in capsys.readouterr().out


_DATA_FILES = {
    "changelog": "ai-changelog.md",
    "hypotheses": "improvement-hypotheses.md",
}


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("target", list(_DATA_FILES))
@pytest.mark.parametrize(
    ("shape", "why"),
    [
        ("a named pipe", "NotARegularFile"),
        ("a link to a pipe", "NotARegularFile"),
        ("a folder", ""),
        ("a link to nothing", "FileNotFoundError"),
        ("in a folder that links to nothing", "FileNotFoundError"),
        ("nothing", None),
        ("nothing in a folder that is a link", None),
    ],
)
def test_only_a_missing_log_is_skipped(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    shape: str,
    why: str | None,
) -> None:
    """The changelog and the hypotheses ledger: one that stands there and cannot be read is a check
    that did not run, by itself, under `all` and in the inventory alike, never a file "not found"
    behind a pass. The control is a missing one: skipped under `all`, a usage error when named."""
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-codex"))
    root = _project(
        tmp_path / "project", changelog=_GOOD_CHANGELOG, hypotheses=_GOOD_HYPOTHESES
    )
    where = f".ai/{_DATA_FILES[target]}"
    whole = ["lint", "all", "--project", str(root)]
    assert main(whole) == 0
    (root / where).unlink()
    if shape == "a named pipe":
        os.mkfifo(root / where)
    elif shape == "a link to a pipe":
        os.mkfifo(tmp_path / "pipe")
        (root / where).symlink_to(tmp_path / "pipe")
    elif shape == "a folder":
        (root / where).mkdir()
    elif shape == "a link to nothing":
        (root / where).symlink_to(tmp_path / "nowhere")
    elif "in a folder that" in shape:
        (root / ".ai").rename(tmp_path / "elsewhere")
        there = "nowhere" if "links to nothing" in shape else "elsewhere"
        (root / ".ai").symlink_to(tmp_path / there)
    capsys.readouterr()

    codes = [main(whole)]
    out = [capsys.readouterr().out]
    for flags in ([], ["--list-entries"]):
        codes.append(main(["lint", target, *flags, "--project", str(root)]))
        out.append(capsys.readouterr().out)

    if why is None:
        assert codes == [0, 2, 2]
        assert f"{_DATA_FILES[target]}: not found, skipped" in out[0]
        assert "NOT CHECKED" not in "".join(out)
        return
    assert codes == [2, 2, 2], out
    for said in out:
        assert f"NOT CHECKED: {where} cannot be read ({why}" in said
        assert f"{where}: not found" not in said
        assert "PASSED" not in said


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no null device to link to")
def test_a_link_to_the_null_device_is_an_empty_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read of the null device ends at once, and it is the usual way to say "nothing here"."""
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-codex"))
    root = _project(tmp_path)
    (root / "AGENTS.md").symlink_to(os.devnull)

    assert main(["lint", "instructions", "--project", str(root)]) == 0
    assert "AGENTS.md: 0 bytes" in capsys.readouterr().out


# --- a changed rules file that no log entry names -------------------------------------------------


_CHANGELOG_LINE = ".ai/ai-changelog.md:1: "


def _rules_history(root: Path, *days: str, file: str = "AGENTS.md") -> None:
    """A commit that adds `file`, then one that changes it at each of `days` (date, time, zone)."""
    if not (root / ".git").exists():
        _git_repo(root)
    for number, when in enumerate(("2026-07-01T09:00:00+00:00", *days)):
        _write(root / file, "rule\n" * (number + 1))
        _git(root, "add", "--", file)
        _git(root, "commit", "-q", "-m", f"rules {number}", "--date", when)


def _changelog_of(*days: str) -> str:
    """A log with one good entry under each of `days`, the newest first."""
    head, entry = _GOOD_CHANGELOG.split("## 2026-08-22\n")
    return head + "\n".join(f"## {day}\n{entry}" for day in days)


def _changelog_notes(root: Path, capsys: pytest.CaptureFixture[str], *more: str) -> str:
    """What `lint changelog` notes on the history: its lines but the one on what it reads."""
    assert main(["lint", "changelog", "--project", str(root), *more]) == 0
    out = capsys.readouterr().out
    assert "--- changelog: 0 finding(s) ---" in out
    lines = [line for line in out.split("\n") if line.startswith(_CHANGELOG_LINE)]
    return "\n".join(line for line in lines if "this lint reads" not in line)


def test_a_day_that_changed_a_rules_file_and_has_no_heading_gets_a_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, changelog=_changelog_of("2026-08-22", "2026-08-10"))
    _rules_history(root, "2026-08-20T12:00:00+00:00", "2026-08-22T12:00:00+00:00")
    _rules_history(root, "2026-08-20T13:00:00+00:00", file="CLAUDE.md")

    notes = _changelog_notes(root, capsys)

    assert notes.count(_CHANGELOG_LINE) == 1
    assert "2026-08-20" in notes and "AGENTS.md and CLAUDE.md" in notes
    assert "fixture" not in notes, "the note names a day and a file, never the author"


def test_the_day_of_a_commit_is_the_day_at_its_author(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """00:30 on the 22nd, two hours east, is still the 21st in UTC: the author's day counts."""
    root = _project(tmp_path, changelog=_changelog_of("2026-08-22", "2026-08-10"))
    _rules_history(root, "2026-08-22T00:30:00+02:00")
    assert _changelog_notes(root, capsys) == ""

    _rules_history(root, "2026-08-20T23:30:00-05:00")
    notes = _changelog_notes(root, capsys)
    assert "2026-08-20" in notes and "2026-08-21" not in notes


def test_the_day_a_commit_was_made_anew_does_as_well(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rebase keeps the author's day and dates the commit anew: the entry of that day covers it."""
    root = _project(tmp_path, changelog=_changelog_of("2026-08-22", "2026-08-10"))
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-08-22T12:00:00+00:00")
    _rules_history(root, "2026-08-20T12:00:00+00:00")
    assert _changelog_notes(root, capsys) == ""


def test_only_the_last_weeks_of_the_log_are_compared_unless_since_says_more(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody writes last spring's entry any more, and a note that comes back at each run is
    read by nobody. What lies before the log's first heading owes it nothing."""
    root = _project(tmp_path, changelog=_changelog_of("2026-08-22", "2026-07-10"))
    _rules_history(root, "2026-07-05T12:00:00+00:00", "2026-07-12T12:00:00+00:00")
    assert _changelog_notes(root, capsys) == ""

    notes = _changelog_notes(root, capsys, "--since", "2026-07-01")
    assert "2026-07-12" in notes and "2026-07-05" not in notes


def test_a_log_without_a_repository_or_without_a_heading_is_not_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = _project(tmp_path / "bare", changelog=_GOOD_CHANGELOG)
    assert _changelog_notes(bare, capsys) == ""
    unborn = _project(tmp_path / "unborn", changelog=_GOOD_CHANGELOG)
    _git_repo(unborn)
    assert _changelog_notes(unborn, capsys) == ""
    new = _project(tmp_path / "new", changelog="# AI Changelog\n")
    _rules_history(new, "2026-08-20T12:00:00+00:00")
    assert _changelog_notes(new, capsys) == ""


def test_a_shallow_clone_says_that_older_days_were_not_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its oldest commit looks as if it had added every file: that is no change of the rules."""
    source = _project(tmp_path / "source", changelog=_changelog_of("2026-08-22"))
    _rules_history(source, "2026-08-23T12:00:00+00:00", "2026-08-24T12:00:00+00:00")
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "--amend", "--no-edit")
    clone = tmp_path / "clone"
    _git(source, "clone", "-q", "--depth", "1", source.as_uri(), str(clone))

    notes = _changelog_notes(clone, capsys)

    assert notes.count(_CHANGELOG_LINE) == 1 and "shallow" in notes
    assert "2026-08-24" not in notes


def test_a_git_that_does_not_answer_is_said_and_fails_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path, changelog=_changelog_of("2026-08-22"))
    _rules_history(root, "2026-08-24T12:00:00+00:00")

    def slow(*_args: object, **_kwargs: object) -> NoReturn:
        raise subprocess.TimeoutExpired("git", 10)

    monkeypatch.setattr(subprocess, "run", slow)
    notes = _changelog_notes(root, capsys)
    assert notes.count(_CHANGELOG_LINE) == 1 and "not compared" in notes
