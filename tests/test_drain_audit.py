"""The drain landing audit's exit codes and its sound mode, run the way the harness runs it.

`plugins/learning/skills/learning-consolidator/scripts/drain_audit.py` answers the question
the removal check of Phase 5 cannot: did every entry that left the learnings buffer land in
a promotion target. Four defects were fixed together, and the tests below that name them
are red without their fix:

* `main` read `sys.argv` by hand, so `-h` became the snapshot path and exited 2.
* It ended in `return 0` even after listing `[LOSS?]` rows, so a caller that gates on the
  exit code read a drain that had lost entries as clean. Now 0 is clean, 1 is rows to
  adjudicate, and 2 is a usage error or a run that could not measure.
* With no base ref it silently scanned the CURRENT contents of the targets, where a token
  that predates the drain counts as a landing. The ref is now mandatory and that scan is
  the explicit `--current-contents` flag.
* Sound mode handed the target globs to `git diff` as plain pathspecs. A plain
  `docs/**/*.md` matches only files inside a subfolder of `docs/` (`**/` is not special and
  `*` crosses `/`), so a promotion written to `docs/x.md` read as lost, while `tasks/*.md`
  matched `tasks/a/b.md`, which the fallback's `Path.glob` never does.

A later gap needed an option: the default globs are one layout's homes, so a promotion
that lands outside all of them (a `notes/` or `lib/` file) read as a false `[LOSS?]`, and
nothing could add the home. `--surface` adds a glob and never replaces a default, one parse
hands the same globs to both scans, so the two-instruments table runs with it too, and a
value in a shape the two scans are known to read differently is refused with exit 2.

A surface may reach `.ai/`, where the snapshot lives, and the snapshot holds every entry's
tokens: with `--surface '.ai/*.md'` two entries that landed nowhere read as landed, exit 0, in
either scan. Only the fallback left anything out (a file named `learnings.md`). Now one rule,
applied by both scans, says no file that holds the entries is a landing site: the buffer, the
snapshot under audit whatever its name, and every byte copy (`learnings-pre-drain-*.md`).

A drain also leaves records. The changelog's CONSOLIDATION entry and the hypotheses ledger quote
the entries a drain removed, so a surface that reached `.ai/` landed an entry in the record of
its own removal. Both ledgers are now left out by name, as the buffer is. The report prints the
globs it scanned beside the counts, so a home outside them shows before a `[LOSS?]` row is read as
lost. And the docstring and `--help` describe the pre-drain snapshot the way the drain procedure
now does: the buffer as committed at the restore point, read through a scratch file, with the
operator's byte copy kept until the audit is clean. The files named `learnings-pre-drain-*.md`
are those byte copies, and the script's own texts call them that and not snapshots.

Two more gaps: the report cut each title at 105 characters, so two entries that share an opening
printed as the same row; and the sound scan reads `git diff`, which lists no untracked file, so a
home that was untracked or ignored read as a loss with nothing naming it. Titles now print whole,
and the report names such files on its `untracked` and `ignored` lines while counting none of them
as a landing, because the commit will not carry them.

Lessons now also live in a store of one file per task, `.ai/learnings/<slug>.md`, beside the legacy
buffer. The snapshot becomes a directory: the store and the buffer exported from the restore point
with `git archive`, by the commands the script's docstring prints, which the tests below run as
written. No file under that directory and no file of the live store folder is a landing site, for
the two scans and the untracked listing alike, and an entry is counted as the lint reads one: a
`### [` heading outside a code fence. The one-file snapshot still works for a project with only the
legacy buffer, and every test above runs it.

Three gaps of that change were closed with it. A fence hid the entries it read as fenced text, so a
run that lost a lesson exited 0, and two fences left open in one file pair their markers up: every
heading a fence hides is now audited for a landing as an entry is, one with no landing is a
`[FENCE?]` row with its line, exit 1, and a file whose fence never closes lists every heading it
hides. The export commands went on past a failed `mkdir` and past a path `git archive` left out
for `export-ignore`, exiting 0; they now stop and check the folder against the commit, reading the
names unquoted. And a one-file snapshot in a project with a store audited the buffer alone; it now
exits 2 and names the directory form. Each entry is probed on its own text, to the next `### [`
line fenced or not, so an entry that opens a fence never lands on the lessons it hides; and every
file is read as the lint reads it, a byte-order mark dropped and lines split on the newline alone,
so the count and every row's line are the lint's (the tests below hold them to the lint's own
functions).

Phase 2b routes a lesson for one folder to a place-scoped home: a `.claude/rules/` file whose
`paths` match the folder, the consolidator's `rule:<path>` target. Those files are now among the
default globs, at any depth, so a lesson promoted there lands with no `--surface`; before, it read
as a `[LOSS?]` row.

The script finds its project from its OWN file (`repo_root` walks up looking for `.ai/`
beside `.git`), so every test copies it into a throwaway repository: run in place it would
audit the kit checkout, run as a copy it audits the temporary one. It runs as a subprocess
from another working directory, so a crash, a stray line or a wrong exit code is seen as the
caller sees it. Nothing here imports the script from its place in the plugin tree: an import
would write bytecode into the payload, and `publish-check` refuses a payload that holds any.

Tests that were green before the fix are controls, and say so: they stop a fix that works by
making every run exit 1, or by breaking a path that already worked.
"""

import argparse
import ast
import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest

from lemmi_ai_kit import checks

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = (
    _REPO_ROOT
    / "plugins"
    / "learning"
    / "skills"
    / "learning-consolidator"
    / "scripts"
    / "drain_audit.py"
)

# The one token the throwaway repository holds BEFORE any promotion. An entry whose only
# probe token is this one was not promoted by the drain, whatever the target files say.
_PREEXISTING_TOKEN = "preexisting_token"

_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class _Repo:
    root: Path
    script: Path
    base: str  # the commit before any promotion


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert done.returncode == 0, f"git {' '.join(args)} failed: {done.stderr}"
    return done.stdout.strip()


def _make_repo(parent: Path) -> _Repo:
    """A repository with one commit, `.ai/` beside `.git`, and a COPY of the script in it."""
    root = parent / "project"
    (root / ".ai").mkdir(parents=True)
    (root / "scripts").mkdir()
    script = root / "scripts" / "drain_audit.py"
    shutil.copyfile(_SCRIPT, script)
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    _git(root, "config", "core.autocrlf", "false")
    (root / "AGENTS.md").write_text(
        f"# Rules\n\nAn old rule that mentions `{_PREEXISTING_TOKEN}`.\n",
        encoding="utf-8",
    )
    _git(root, "add", "AGENTS.md")
    _git(root, "commit", "-q", "-m", "base")
    return _Repo(root=root, script=script, base=_git(root, "rev-parse", "HEAD"))


@pytest.fixture
def repo(tmp_path: Path) -> _Repo:
    return _make_repo(tmp_path)


def _run(
    repo: _Repo, *args: str, stdin: int | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the copied script from a DIFFERENT working directory, as a subprocess."""
    return subprocess.run(
        [sys.executable, "-B", str(repo.script), *args],
        cwd=repo.root.parent,
        stdin=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )


def _title(name: str) -> str:
    """The title the script derives from a heading: everything after `### `."""
    return f"[{name}] Entry {name}"


def _entry(name: str, body: str) -> str:
    """One snapshot entry, headed the way the script's splitter reads (`### [`)."""
    return f"### {_title(name)}\n- Finding: {body}\n- Impact: none.\n"


def _snapshot(repo: _Repo, *entries: str) -> Path:
    path = repo.root / ".ai" / "snapshot.md"
    path.write_text("# Buffer\n\n" + "\n".join(entries), encoding="utf-8")
    return path


def _stage(repo: _Repo, relative: str, text: str) -> None:
    """Write `text` to a path (appending when it exists) and stage it, as a session would."""
    target = repo.root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text(existing + text, encoding="utf-8")
    _git(repo.root, "add", relative)


def _counts(output: str) -> dict[str, int]:
    """The four numbers the script prints, parsed rather than substring-matched."""
    counts: dict[str, int] = {}
    for label in (
        "entries scanned",
        "landed (>=1 tok)",
        "no probe tokens",
        "CANDIDATE LOSS",
    ):
        match = re.search(rf"^{re.escape(label)}\s*:\s*(\d+)\s*$", output, re.MULTILINE)
        assert match is not None, f"the report has no {label!r} line:\n{output}"
        counts[label] = int(match.group(1))
    return counts


def _lost_titles(output: str) -> set[str]:
    return {
        match.group(1).strip()
        for match in re.finditer(r"^\s*\[LOSS\?\]\s+(.*)$", output, re.MULTILINE)
    }


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_help_exits_zero_and_documents_the_flag_and_the_exit_codes(repo: _Repo) -> None:
    """Red before the fix: `-h` was read as the snapshot path, which does not exist, exit 2."""
    done = _run(repo, "-h")
    assert done.returncode == 0, done.stdout + done.stderr
    flat = _flat(done.stdout)
    for needle in (
        "--current-contents",
        "exit 1 means rows to adjudicate",
        "under --current-contents an exit 0 is an upper bound",
    ):
        assert needle in flat, f"--help does not say {needle!r}:\n{done.stdout}"


def test_no_ref_exits_two_and_names_the_flag_that_asks_for_the_other_scan(
    repo: _Repo,
) -> None:
    """Red before the fix: no ref fell back to the unsound scan and exited 0."""
    snapshot = _snapshot(repo, _entry("a", "about `alpha_token`"))
    done = _run(repo, str(snapshot))
    assert done.returncode == 2, done.stdout + done.stderr
    assert "--current-contents" in done.stdout + done.stderr


def test_a_ref_and_the_current_contents_flag_together_exit_two(repo: _Repo) -> None:
    """The two asks contradict (a scan of added lines, a scan of current contents)."""
    snapshot = _snapshot(repo, _entry("a", "about `alpha_token`"))
    done = _run(repo, str(snapshot), repo.base, "--current-contents")
    assert done.returncode == 2, done.stdout + done.stderr
    assert "contradict" in done.stdout + done.stderr


def test_a_token_added_only_to_a_top_level_docs_file_lands(repo: _Repo) -> None:
    """Red before the fix: plain pathspec `docs/**/*.md` skipped `docs/x.md`, a false loss."""
    _stage(repo, "docs/x.md", "The new rule names `zeta_widget_token` once.\n")
    snapshot = _snapshot(
        repo, _entry("zeta", "the lesson is about `zeta_widget_token`")
    )
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["landed (>=1 tok)"] == 1, done.stdout
    assert counts["CANDIDATE LOSS"] == 0, done.stdout


@pytest.mark.parametrize("setting", ["diff.external", "diff.x.textconv"])
def test_a_landed_token_is_found_whatever_the_user_set_for_reading_diffs(
    repo: _Repo, setting: str
) -> None:
    """Red before the fix: the added lines were those of the user's tool, a false loss."""
    _stage(repo, "docs/x.md", "The new rule names `zeta_widget_token` once.\n")
    snapshot = _snapshot(
        repo, _entry("zeta", "the lesson is about `zeta_widget_token`")
    )
    _git(repo.root, "config", setting, "echo same; :")
    (repo.root / ".git" / "info").mkdir(exist_ok=True)
    (repo.root / ".git" / "info" / "attributes").write_text("*.md diff=x\n", "utf-8")
    assert "zeta" not in _git(repo.root, "diff", repo.base), "control: the tool is used"
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 0, done.stdout + done.stderr
    assert _counts(done.stdout)["landed (>=1 tok)"] == 1, done.stdout


# The `--surface` globs the table also runs with, both outside the defaults: one that
# leans on `**/` and one on `*`, given as two options to show that the option repeats.
_SURFACES: tuple[str, ...] = ("notes/**/*.md", "lib/*.py")

# (path, seen by the defaults, seen with `_SURFACES` added), one unique token per path.
# The expectations are the meaning of each glob to `Path.glob`, which the fallback uses:
# `**/` matches zero or more directories, and `*` never crosses `/`. A surface adds a glob
# and never replaces one, so every path the defaults see stays seen with the surfaces.
# `.claude/rules/` is a home at any depth, as Claude Code finds its rule files, and only its
# Markdown files are: a file beside the folder or of another kind is no rule. An editor's rule
# folder is no home until a run names it, since a project may keep an old one that nobody reads.
_PATHS: tuple[tuple[str, bool, bool], ...] = (
    ("AGENTS.md", True, True),
    ("CLAUDE.md", True, True),
    ("docs/x.md", True, True),
    ("docs/a/y.md", True, True),
    ("docs/a/b/z.md", True, True),
    (".claude/skills/s/SKILL.md", True, True),
    (".claude/rules/area.md", True, True),
    (".claude/rules/backend/api.md", True, True),
    (".claude/rules/area.txt", False, False),
    (".claude/area.md", False, False),
    (".cursor/rules/r.md", False, False),
    (".cursor/rules/r.mdc", False, False),
    (".kiro/steering/k.md", False, False),
    (".kiro/steering/sub/k.md", False, False),
    ("tasks/t.md", True, True),
    ("tasks/sub/u.md", False, False),
    ("src/top.py", True, True),
    ("src/pkg/m.py", True, True),
    ("src/pkg/README.md", True, True),
    ("notes/n.md", False, True),
    ("notes/a/m.md", False, True),
    ("notes/n.txt", False, False),
    ("lib/l.py", False, True),
    ("lib/sub/k.py", False, False),
    ("README.md", False, False),
)


def _audit_table(
    repo: _Repo, *, before: tuple[str, ...], after: tuple[str, ...]
) -> tuple[set[str], str]:
    """Which of `_PATHS` the audit reports as landed, read off the entries it lists as lost,
    and the report it printed."""
    for index, (path, *_) in enumerate(_PATHS):
        _stage(repo, path, f"A promotion that names `tok_{index}_here` for {path}.\n")
    entries = [
        _entry(f"p{index}", f"the lesson is about `tok_{index}_here` ({path})")
        for index, (path, *_) in enumerate(_PATHS)
    ]
    snapshot = _snapshot(repo, *entries)
    done = _run(repo, *before, str(snapshot), *after)
    assert done.returncode in (0, 1), done.stdout + done.stderr
    assert _counts(done.stdout)["entries scanned"] == len(_PATHS), done.stdout
    lost = _lost_titles(done.stdout)
    landed = {
        path
        for index, (path, *_) in enumerate(_PATHS)
        if _title(f"p{index}") not in lost
    }
    return landed, done.stdout


def _landed_paths(
    repo: _Repo, *, before: tuple[str, ...], after: tuple[str, ...]
) -> set[str]:
    """Which of `_PATHS` the audit reports as landed."""
    return _audit_table(repo, before=before, after=after)[0]


@pytest.mark.parametrize(
    "surfaces", [(), _SURFACES], ids=["the-defaults", "with-two-surfaces"]
)
def test_sound_mode_and_the_current_contents_scan_agree_on_what_a_target_is(
    tmp_path: Path, surfaces: tuple[str, ...]
) -> None:
    """Two instruments, one table: a pathspec must mean in `git diff` what a glob means in
    `Path.glob`. Red before the fix on `docs/x.md`, `src/top.py` and `tasks/sub/u.md`.

    With `--surface` the same must hold for the globs a run adds, which reach both scans
    through one parse. That case was red before the option existed (exit 2), and it is red
    if git reads a surface as a plain pathspec (`notes/n.md` lost, `lib/sub/k.py` seen), if
    one scan never receives the surfaces, or if a surface replaces the defaults."""
    expected = {
        path
        for path, by_default, with_surfaces in _PATHS
        if (with_surfaces if surfaces else by_default)
    }
    options = tuple(word for glob in surfaces for word in ("--surface", glob))

    sound_repo = _make_repo(tmp_path / "sound")
    sound = _landed_paths(sound_repo, before=options, after=(sound_repo.base,))
    assert sound == expected, (
        f"sound mode saw {sorted(sound)}; the table says {sorted(expected)}"
    )

    fallback_repo = _make_repo(tmp_path / "fallback")
    fallback = _landed_paths(
        fallback_repo, before=("--current-contents", *options), after=()
    )
    assert fallback == expected, (
        f"the current-contents scan saw {sorted(fallback)}; the table says {sorted(expected)}"
    )


# The two scans: the arguments before and after the snapshot that select each one.
_MODES = ("sound", "current-contents")


def _scan(repo: _Repo, mode: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if mode == "current-contents":
        return ("--current-contents",), ()
    return (), (repo.base,)


def _promoted_outside_the_defaults(repo: _Repo) -> Path:
    """A promotion written only to `notes/n.md`, outside all the default globs (the table
    above marks it not seen), and the snapshot entry it promotes."""
    _stage(repo, "notes/n.md", "The new rule names `eta_widget_token` once.\n")
    return _snapshot(repo, _entry("eta", "the lesson is about `eta_widget_token`"))


@pytest.mark.parametrize("mode", _MODES)
def test_a_token_added_only_outside_the_default_globs_reads_as_a_loss(
    repo: _Repo, mode: str
) -> None:
    """The known positive, green before the option and after it: with no `--surface` the
    home is invisible, so its promotion reads as lost and the run exits 1."""
    snapshot = _promoted_outside_the_defaults(repo)
    before, after = _scan(repo, mode)
    done = _run(repo, *before, str(snapshot), *after)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _lost_titles(done.stdout) == {_title("eta")}, done.stdout


@pytest.mark.parametrize("mode", _MODES)
def test_a_surface_naming_that_glob_lands_the_promotion_and_exits_zero(
    repo: _Repo, mode: str
) -> None:
    """Red before the option existed (exit 2, an unrecognized argument): the same fixture
    with `--surface notes/*.md` lands in either scan."""
    snapshot = _promoted_outside_the_defaults(repo)
    before, after = _scan(repo, mode)
    done = _run(repo, *before, "--surface", "notes/*.md", str(snapshot), *after)
    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["landed (>=1 tok)"] == 1, done.stdout
    assert counts["CANDIDATE LOSS"] == 0, done.stdout


# A place-scoped rule as Claude Code reads one: `paths` in YAML frontmatter, the lesson below it.
_AREA_RULE = (
    '---\npaths:\n  - "src/area/**/*"\n---\n\n# Area\n\n'
    "- Every writer in this folder goes through `kappa_rule_token`.\n"
)


@pytest.mark.parametrize("mode", _MODES)
def test_a_token_added_only_to_a_claude_rules_file_lands_with_no_surface(
    repo: _Repo, mode: str
) -> None:
    """learnings-storage-and-sharing#TC-301: a lesson the drain routes to a place-scoped rule,
    `rule:.claude/rules/area.md`, lands in either scan with no `--surface`. Red before phase 2b,
    whose default globs did not reach `.claude/rules/`: the entry was a `[LOSS?]` row, exit 1."""
    _stage(repo, ".claude/rules/area.md", _AREA_RULE)
    snapshot = _snapshot(
        repo, _entry("kappa", "writers in src/area go through `kappa_rule_token`")
    )
    before, after = _scan(repo, mode)
    done = _run(repo, *before, str(snapshot), *after)
    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["landed (>=1 tok)"] == 1, done.stdout
    assert counts["CANDIDATE LOSS"] == 0, done.stdout
    assert _lost_titles(done.stdout) == set(), done.stdout


def test_help_names_the_surface_option_and_says_it_only_adds(repo: _Repo) -> None:
    """Red before the option existed: `--help` named no way to add a surface."""
    done = _run(repo, "-h")
    assert done.returncode == 0, done.stdout + done.stderr
    flat = _flat(done.stdout)
    for needle in (
        "--surface GLOB",
        "never replaces a default",
        "in the tree's own letter case",
    ):
        assert needle in flat, f"--help does not say {needle!r}:\n{done.stdout}"


# Values git and the current-contents scan would read differently, each with words of the
# reason the parse gives. Each was measured: git reads '' as the whole tree where `Path.glob`
# raises (a traceback, exit 1), an absolute path or a `..` leaves the project, a backslash
# escapes to git and separates on Windows, `:(...)` is pathspec magic `Path.glob` reads as
# a name, and a trailing `/` or `**` takes every file below to git and none to `Path.glob`.
# The backslash and the drive are built from fragments: each is an argument value under
# test, not a path this test reads, and it runs the same on every platform.
_REFUSED: tuple[tuple[str, str, str], ...] = (
    ("empty", "", "is empty"),
    ("backslash", "notes" + chr(0x5C) + "*.md", "backslash"),
    ("absolute", "/notes/*.md", "not a glob relative to the project root"),
    ("drive", "C" + ":/notes/*.md", "not a glob relative to the project root"),
    ("pathspec-magic", ":(glob)notes/*.md", "not a glob relative to the project root"),
    ("parent", "../notes/*.md", "climbs out of the project"),
    ("trailing-slash", "notes/", "names a directory"),
    ("trailing-double-star", "notes/**", "names a directory"),
)


@pytest.mark.parametrize(
    ("value", "reason"),
    [(value, reason) for _, value, reason in _REFUSED],
    ids=[name for name, _, _ in _REFUSED],
)
@pytest.mark.parametrize("mode", _MODES)
def test_a_surface_the_two_scans_would_read_differently_exits_two(
    repo: _Repo, mode: str, value: str, reason: str
) -> None:
    """Red before the option existed: argparse refused the unknown option, never the value.
    Exit 2 is a run that could not measure; it must never be exit 1, which means rows."""
    snapshot = _promoted_outside_the_defaults(repo)
    before, after = _scan(repo, mode)
    done = _run(repo, *before, "--surface", value, str(snapshot), *after)
    assert done.returncode == 2, done.stdout + done.stderr
    flat = _flat(done.stderr)
    assert reason in flat and "would not read it alike" in flat, done.stderr
    assert "Traceback" not in done.stderr, done.stderr


@pytest.mark.parametrize("mode", _MODES)
def test_a_surface_naming_a_directory_exits_two_and_one_naming_a_file_lands(
    repo: _Repo, mode: str
) -> None:
    """Red before the option existed. Git reads a wildcard-free directory as every file below
    it and `Path.glob` as no file at all, so `notes` is refused; `notes/n.md` names a file,
    which both read alike, and it lands (the near-miss)."""
    snapshot = _promoted_outside_the_defaults(repo)
    before, after = _scan(repo, mode)
    folder = _run(repo, *before, "--surface", "notes", str(snapshot), *after)
    assert folder.returncode == 2, folder.stdout + folder.stderr
    assert "names a directory" in _flat(folder.stdout), folder.stdout
    file = _run(repo, *before, "--surface", "notes/n.md", str(snapshot), *after)
    assert file.returncode == 0, file.stdout + file.stderr


# Two entries whose tokens no promotion carries: only a file that holds the entries can land
# them. Phase 5 commits the snapshot with the drain, so each file below is STAGED, and its
# lines are lines added since the base: sound mode sees them as well as the fallback.
_NEVER_LANDED: tuple[tuple[str, str], ...] = (
    ("lost1", "lost_one_token"),
    ("lost2", "lost_two_token"),
)


def _stage_the_entries(repo: _Repo, relative: str) -> Path:
    """Write the two entries to `relative` as a snapshot or buffer holds them, and stage it."""
    entries = (
        _entry(name, f"the lesson is about `{token}`") for name, token in _NEVER_LANDED
    )
    _stage(repo, relative, "# Buffer\n\n" + "\n".join(entries))
    return repo.root / relative


def _a_loss_row_each(done: subprocess.CompletedProcess[str]) -> None:
    assert done.returncode == 1, done.stdout + done.stderr
    assert _lost_titles(done.stdout) == {_title(name) for name, _ in _NEVER_LANDED}, (
        done.stdout
    )


@pytest.mark.parametrize(
    "snapshot_path",
    [".ai/learnings-pre-drain-2026-01-02.md", ".ai/snapshot.md"],
    ids=["phase-5-name", "any-name"],
)
@pytest.mark.parametrize("mode", _MODES)
def test_a_surface_over_the_snapshot_s_folder_lands_none_of_its_entries(
    repo: _Repo, mode: str, snapshot_path: str
) -> None:
    """Red before the fix: `--surface '.ai/*.md'` reached the snapshot itself, so two entries
    that landed nowhere read as `landed 2`, exit 0, in either scan. The snapshot under audit is
    left out by its path, whatever its name: `any-name` is one no name rule covers."""
    snapshot = _stage_the_entries(repo, snapshot_path)
    before, after = _scan(repo, mode)
    _a_loss_row_each(
        _run(repo, *before, "--surface", ".ai/*.md", str(snapshot), *after)
    )


@pytest.mark.parametrize(
    "holder",
    [".ai/learnings-pre-drain-2025-12-01.md", ".ai/learnings.md"],
    ids=["older-snapshot", "buffer"],
)
@pytest.mark.parametrize("mode", _MODES)
def test_an_older_snapshot_or_the_buffer_lands_none_of_the_entries_it_holds(
    repo: _Repo, mode: str, holder: str
) -> None:
    """The twin: the snapshot under audit sits outside the surface, so only `holder` can land
    the entries. Red before the fix for an older snapshot (it still holds the KEEP entries that
    dwelt through earlier drains) in either scan, and for the buffer in sound mode. The buffer
    under the current-contents scan was green before the fix, the one case the old rule (a
    file named `learnings.md`, skipped by the fallback alone) covered."""
    _stage_the_entries(repo, holder)
    snapshot = _stage_the_entries(repo, "scratch/snapshot.md")
    before, after = _scan(repo, mode)
    _a_loss_row_each(
        _run(repo, *before, "--surface", ".ai/*.md", str(snapshot), *after)
    )


@pytest.mark.parametrize("mode", _MODES)
def test_a_home_under_the_ai_folder_still_lands_beside_the_snapshot(
    repo: _Repo, mode: str
) -> None:
    """Control, green before the fix and after: the rule leaves out files that hold the
    entries, not a folder and not a name prefix. A promotion written to
    `.ai/templates/learnings-format.md` (its name starts like the buffer's) lands under the
    same surface, with the snapshot that holds its entry beside it."""
    _stage(
        repo,
        ".ai/templates/learnings-format.md",
        "The new rule names `theta_widget_token` once.\n",
    )
    _stage(
        repo,
        ".ai/learnings-pre-drain-2026-01-02.md",
        "# Buffer\n\n" + _entry("theta", "the lesson is about `theta_widget_token`"),
    )
    snapshot = repo.root / ".ai" / "learnings-pre-drain-2026-01-02.md"
    before, after = _scan(repo, mode)
    done = _run(
        repo,
        *before,
        "--surface",
        ".ai/*.md",
        "--surface",
        ".ai/templates/*.md",
        str(snapshot),
        *after,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["landed (>=1 tok)"] == 1, done.stdout
    assert counts["CANDIDATE LOSS"] == 0, done.stdout


def test_help_names_the_files_that_are_never_a_landing_site(repo: _Repo) -> None:
    """Red before the fix: `--help` named no file the scans leave out, so nothing told a
    reader that a surface over `.ai/` cannot land an entry in its own copy."""
    done = _run(repo, "-h")
    assert done.returncode == 0, done.stdout + done.stderr
    flat = _flat(done.stdout)
    for needle in (
        "never a landing site, in either scan",
        "the buffer (any learnings.md)",
        "the snapshot under audit (whatever its name)",
        "every byte copy (learnings-pre-drain-*.md)",
    ):
        assert needle in flat, f"--help does not say {needle!r}:\n{done.stdout}"


def test_a_loss_row_exits_one_and_says_what_one_means(repo: _Repo) -> None:
    """Red before the fix: the script returned 0 after listing a `[LOSS?]` row."""
    snapshot = _snapshot(repo, _entry("lost", "the lesson is about `nowhere_token`"))
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "[LOSS?]" in done.stdout, done.stdout
    assert "exit 1 means rows to adjudicate" in _flat(done.stdout), done.stdout


def test_a_row_with_no_probe_tokens_exits_one(repo: _Repo) -> None:
    """Red before the fix. A row the script cannot speak to is not a clean row."""
    snapshot = _snapshot(repo, _entry("bare", "a lesson that names no identifier"))
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout)["no probe tokens"] == 1, done.stdout


def test_the_report_is_the_same_under_every_hash_seed(repo: _Repo) -> None:
    """Red before the fix: with more than six tokens of one length, the six that were searched for
    came out of a set in hash order, so one entry landed in some runs and was a loss in others."""
    names = [f"token_{letter}" for letter in "abcdefghijkl"]
    _stage(repo, "docs/sub/y.md", f"The rule names `{names[0]}`.\n")
    body = "about " + ", ".join(f"`{name}`" for name in names)
    snapshot = _snapshot(repo, _entry("ties", body))
    reports = {
        subprocess.run(
            [sys.executable, "-B", str(repo.script), str(snapshot), repo.base],
            cwd=repo.root.parent,
            env={**os.environ, "PYTHONHASHSEED": str(seed)},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=_TIMEOUT_SECONDS,
        ).stdout
        for seed in range(12)
    }
    assert len(reports) == 1, f"{len(reports)} different reports of one input"
    assert _counts(reports.pop())["landed (>=1 tok)"] == 1


def test_a_mixed_snapshot_counts_each_class_once_and_exits_one(repo: _Repo) -> None:
    """Red before the fix (it exited 0). One landed, one lost and one no-probe entry."""
    _stage(repo, "docs/sub/y.md", "The rule names `landed_token`.\n")
    snapshot = _snapshot(
        repo,
        _entry("hit", "about `landed_token`"),
        _entry("miss", "about `absent_token`"),
        _entry("bare", "names nothing"),
    )
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout) == {
        "entries scanned": 3,
        "landed (>=1 tok)": 1,
        "no probe tokens": 1,
        "CANDIDATE LOSS": 1,
    }


def test_a_token_that_predates_the_drain_lands_only_in_the_unsound_scan(
    repo: _Repo,
) -> None:
    """The reason the ref is mandatory, as a known-positive. `AGENTS.md` held the token
    before any promotion: sound mode reads the entry as lost, the current-contents scan
    reads it as landed and says out loud that its answer is an upper bound."""
    snapshot = _snapshot(
        repo, _entry("old", f"the lesson is about `{_PREEXISTING_TOKEN}`")
    )
    sound = _run(repo, str(snapshot), repo.base)
    assert sound.returncode == 1, sound.stdout + sound.stderr
    assert _counts(sound.stdout)["CANDIDATE LOSS"] == 1, sound.stdout

    unsound = _run(repo, "--current-contents", str(snapshot))
    assert unsound.returncode == 0, unsound.stdout + unsound.stderr
    assert _counts(unsound.stdout)["landed (>=1 tok)"] == 1, unsound.stdout
    assert "UPPER BOUND" in unsound.stdout, unsound.stdout


def test_both_ref_cases_of_the_reference_work_and_head_after_a_commit_reads_as_a_loss(
    repo: _Repo,
) -> None:
    """Control (the loss half is red before the fix, the landing half is green).

    Uncommitted promotions: HEAD is the pre-promotion state. Committed promotions: the
    commit before the promotion commit, never HEAD, which would leave nothing added.
    """
    _stage(repo, "docs/sub/y.md", "The rule names `committed_token`.\n")
    snapshot = _snapshot(repo, _entry("c", "about `committed_token`"))

    uncommitted = _run(repo, str(snapshot), "HEAD")
    assert uncommitted.returncode == 0, uncommitted.stdout + uncommitted.stderr

    _git(repo.root, "commit", "-q", "-m", "promote")
    committed = _run(repo, str(snapshot), "HEAD~1")
    assert committed.returncode == 0, committed.stdout + committed.stderr

    wrong = _run(repo, str(snapshot), "HEAD")
    assert wrong.returncode == 1, wrong.stdout + wrong.stderr
    assert _counts(wrong.stdout)["CANDIDATE LOSS"] == 1, wrong.stdout


def test_errors_exit_two_never_one(repo: _Repo) -> None:
    """Control for the contract's other half: a run that could not measure is not 'rows'."""
    missing = _run(repo, str(repo.root / ".ai" / "no-such-snapshot.md"), repo.base)
    assert missing.returncode == 2, missing.stdout + missing.stderr

    snapshot = _snapshot(repo, _entry("a", "about `alpha_token`"))
    bad_ref = _run(repo, str(snapshot), "no-such-ref-anywhere")
    assert bad_ref.returncode == 2, bad_ref.stdout + bad_ref.stderr


def test_a_snapshot_with_no_entries_exits_two(repo: _Repo) -> None:
    """Red before the fix. Cannot-measure is never a pass: a file with no `### [` heading
    holds nothing to audit, and 'entries scanned: 0' with exit 0 would read as clean."""
    snapshot = repo.root / ".ai" / "snapshot.md"
    snapshot.write_text(
        "# Buffer\n\n### 2026-01-01 An entry in a heading form the splitter cannot see\n",
        encoding="utf-8",
    )
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 2, done.stdout + done.stderr


def test_a_snapshot_that_is_not_utf8_exits_two_and_says_so(repo: _Repo) -> None:
    """Red before the fix, and red against a `main` that catches `OSError` alone: the decode
    error then escapes as a traceback with exit 1, the code reserved for rows to adjudicate.
    A copy written as UTF-16 opens with the bytes ff fe, which UTF-8 rejects, so the run
    could not read its subject and must exit 2."""
    snapshot = repo.root / ".ai" / "snapshot.md"
    text = "# Buffer\n\n" + _entry("u", "about `utf16_token`")
    snapshot.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 2, done.stdout + done.stderr
    assert "could not read the snapshot" in done.stdout, done.stdout
    assert "Traceback" not in done.stderr, done.stderr


def _load(script: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("drain_audit_under_test", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_parser_can_be_built_and_enforces_the_ref_rule(
    repo: _Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Red before the fix: there was no `build_parser`. A later test parses every printed
    command line with it, so the parser itself must refuse a line that names no ref."""
    parser = cast(argparse.ArgumentParser, _load(repo.script).build_parser())

    for argv in (["snap.md", "HEAD"], ["snap.md", "abc1234~1"]):
        parsed = vars(parser.parse_args(argv))
        assert parsed["base_ref"] == argv[1]
        assert parsed["current_contents"] is False

    flagged = vars(parser.parse_args(["--current-contents", "snap.md"]))
    assert flagged["current_contents"] is True
    assert flagged["base_ref"] is None

    with pytest.raises(SystemExit) as no_ref:
        parser.parse_args(["snap.md"])
    assert no_ref.value.code == 2
    assert "--current-contents" in capsys.readouterr().err

    with pytest.raises(SystemExit) as helped:
        parser.parse_args(["-h"])
    assert helped.value.code == 0


# --- ledgers are never a landing site -------------------------------------------------------

# The two ledgers a drain writes. The changelog's CONSOLIDATION entry names what the drain
# removed and a hypothesis may quote the entry it grew from, so each holds the tokens of entries
# that landed nowhere: a token found in one proves nothing, as in the buffer.
_LEDGERS: tuple[str, ...] = (".ai/ai-changelog.md", ".ai/improvement-hypotheses.md")
_LEDGER_IDS = ["changelog", "hypotheses"]

_QUOTED = " and ".join(f"`{token}`" for _, token in _NEVER_LANDED)


def _quote_the_entries(repo: _Repo, relative: str) -> None:
    """Stage `relative` holding a record that quotes the tokens of `_NEVER_LANDED`."""
    _stage(repo, relative, f"## 2026-01-02 CONSOLIDATION\n- Drained: {_QUOTED}\n")


# (id, the ledger, the surface that reaches it): the ledger by its literal path and by its
# folder's glob, and a file of the same name in another folder, which the by-name rule refuses
# as it refuses any `learnings.md`.
_LEDGER_ONLY: tuple[tuple[str, str, str], ...] = (
    ("changelog-by-path", ".ai/ai-changelog.md", ".ai/ai-changelog.md"),
    ("changelog-by-folder", ".ai/ai-changelog.md", ".ai/*.md"),
    (
        "hypotheses-by-path",
        ".ai/improvement-hypotheses.md",
        ".ai/improvement-hypotheses.md",
    ),
    ("hypotheses-by-folder", ".ai/improvement-hypotheses.md", ".ai/*.md"),
    ("same-name-elsewhere", "notes/ai-changelog.md", "notes/*.md"),
)


@pytest.mark.parametrize(
    ("ledger", "surface"),
    [(ledger, surface) for _, ledger, surface in _LEDGER_ONLY],
    ids=[name for name, _, _ in _LEDGER_ONLY],
)
@pytest.mark.parametrize("mode", _MODES)
def test_a_surface_holding_only_a_ledger_lands_none_of_the_entries_it_quotes(
    repo: _Repo, mode: str, ledger: str, surface: str
) -> None:
    """Red before the fix: the ledger quotes both tokens and nothing else holds them, yet each
    entry read as landed (exit 0, either scan). The snapshot under audit sits outside the
    surface, so the ledger is the only file that can land anything."""
    _quote_the_entries(repo, ledger)
    snapshot = _stage_the_entries(repo, "scratch/snapshot.md")
    before, after = _scan(repo, mode)
    _a_loss_row_each(_run(repo, *before, "--surface", surface, str(snapshot), *after))


@pytest.mark.parametrize("ledger", _LEDGERS, ids=_LEDGER_IDS)
@pytest.mark.parametrize("mode", _MODES)
def test_a_real_home_lands_the_entries_a_ledger_also_quotes(
    repo: _Repo, mode: str, ledger: str
) -> None:
    """Control, green before the fix and after: the rule leaves out the ledger, not the surface
    around it. `notes/n.md` is a home that holds both tokens, so both entries land beside the
    ledger that quotes them and the run is clean."""
    _quote_the_entries(repo, ledger)
    _stage(repo, "notes/n.md", f"The new rule names {_QUOTED}.\n")
    snapshot = _stage_the_entries(repo, "scratch/snapshot.md")
    before, after = _scan(repo, mode)
    surfaces = ("--surface", ".ai/*.md", "--surface", "notes/*.md")
    done = _run(repo, *before, *surfaces, str(snapshot), *after)
    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["landed (>=1 tok)"] == len(_NEVER_LANDED), done.stdout
    assert counts["CANDIDATE LOSS"] == 0, done.stdout


@pytest.mark.parametrize("ledger", _LEDGERS, ids=_LEDGER_IDS)
@pytest.mark.parametrize("mode", _MODES)
def test_a_ledger_lands_nothing_the_real_home_left_out(
    repo: _Repo, mode: str, ledger: str
) -> None:
    """Red before the fix: the ledger quotes both tokens and the home holds only the second, so
    the first entry read as landed through the ledger (exit 0). The rule is per entry: the one
    the home carries lands, the one only the ledger quotes is a loss row."""
    (first, _), (_, second_token) = _NEVER_LANDED
    _quote_the_entries(repo, ledger)
    _stage(repo, "notes/n.md", f"The new rule names `{second_token}`.\n")
    snapshot = _stage_the_entries(repo, "scratch/snapshot.md")
    before, after = _scan(repo, mode)
    surfaces = ("--surface", ".ai/*.md", "--surface", "notes/*.md")
    done = _run(repo, *before, *surfaces, str(snapshot), *after)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _lost_titles(done.stdout) == {_title(first)}, done.stdout
    landed = _counts(done.stdout)["landed (>=1 tok)"]
    assert landed == len(_NEVER_LANDED) - 1, done.stdout


# Names near a ledger's that are not a ledger's. The rule is the whole file name, not a prefix,
# a suffix or a family of names, for either ledger, and each of these holds a real promotion
# that must still land.
_NEAR_MISSES: tuple[tuple[str, str], ...] = (
    ("suffix", "docs/ai-changelog-guide.md"),
    ("prefix", "docs/my-ai-changelog.md"),
    ("family", "docs/changelog.md"),
    ("other-ledger-suffix", "docs/improvement-hypotheses-guide.md"),
    ("other-ledger-prefix", "docs/my-improvement-hypotheses.md"),
    ("other-ledger-family", "docs/hypotheses.md"),
    ("under-the-ledger-folder", ".ai/templates/ai-changelog-format.md"),
)


@pytest.mark.parametrize(
    "home",
    [home for _, home in _NEAR_MISSES],
    ids=[name for name, _ in _NEAR_MISSES],
)
@pytest.mark.parametrize("mode", _MODES)
def test_a_file_with_a_name_near_a_ledger_s_still_lands_the_entry(
    repo: _Repo, mode: str, home: str
) -> None:
    """Control, green before the fix and after: a refusal that matched a prefix, a suffix or a
    part of the name would send these real homes to the loss list."""
    _stage(repo, home, "The new rule names `iota_widget_token` once.\n")
    snapshot = _snapshot(
        repo, _entry("iota", "the lesson is about `iota_widget_token`")
    )
    before, after = _scan(repo, mode)
    done = _run(repo, *before, "--surface", ".ai/templates/*.md", str(snapshot), *after)
    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["landed (>=1 tok)"] == 1, done.stdout
    assert counts["CANDIDATE LOSS"] == 0, done.stdout


# --- the report prints the globs it scanned, beside the counts ------------------------------


@dataclass(frozen=True)
class _PrintedSurface:
    total: int
    default: int
    added: int
    globs: list[str]


_SURFACE_LINE = re.compile(
    r"^scan surface\s*:\s*(\d+) globs \((\d+) default \+ (\d+) --surface\): (.+)$",
    re.MULTILINE,
)


def _printed_surface(output: str) -> _PrintedSurface:
    """The `scan surface` line parsed; a report with no such line fails with the report shown."""
    match = _SURFACE_LINE.search(output)
    assert match is not None, f"the report has no 'scan surface' line:\n{output}"
    return _PrintedSurface(
        total=int(match.group(1)),
        default=int(match.group(2)),
        added=int(match.group(3)),
        globs=match.group(4).split(", "),
    )


def _surface_gaps(
    printed: _PrintedSurface, scanned: Sequence[str], added: int
) -> list[str]:
    """How the printed surface differs from `scanned`, the globs the run was handed in order."""
    gaps: list[str] = []
    if printed.globs != list(scanned):
        gaps.append(f"globs: printed {printed.globs}, scanned {list(scanned)}")
    if printed.total != len(scanned):
        gaps.append(f"total: printed {printed.total}, scanned {len(scanned)}")
    if printed.added != added:
        gaps.append(f"--surface count: printed {printed.added}, given {added}")
    if printed.default != len(scanned) - added:
        gaps.append(
            f"default count: printed {printed.default}, scanned {len(scanned) - added}"
        )
    return gaps


def _options(surfaces: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(word for glob in surfaces for word in ("--surface", glob))


def _reached_by(root: Path, globs: Sequence[str]) -> set[str]:
    """The files under `root` that `Path.glob` reaches with any of `globs`, as relative paths."""
    return {
        found.relative_to(root).as_posix()
        for glob in globs
        for found in root.glob(glob)
        if found.is_file()
    }


@pytest.mark.parametrize(
    "surfaces",
    [(), ("notes/*.md",), _SURFACES],
    ids=["no-surface", "one-surface", "two-surfaces"],
)
@pytest.mark.parametrize("mode", _MODES)
def test_the_report_prints_the_globs_it_scanned_beside_the_counts(
    repo: _Repo, mode: str, surfaces: tuple[str, ...]
) -> None:
    """Red before the fix: the report said how many entries matched and not what they were
    matched against. The expected globs come from the script's own `TARGET_GLOBS` and from the
    options this test passed, so no count or glob is retyped here."""
    snapshot = _snapshot(repo, _entry("a", "about `alpha_token`"))
    before, after = _scan(repo, mode)
    done = _run(repo, *before, *_options(surfaces), str(snapshot), *after)
    assert done.returncode == 1, done.stdout + done.stderr
    _counts(done.stdout)
    defaults = cast(tuple[str, ...], _load(repo.script).TARGET_GLOBS)
    printed = _printed_surface(done.stdout)
    assert _surface_gaps(printed, (*defaults, *surfaces), len(surfaces)) == []
    lines = done.stdout.splitlines()
    last_count = next(
        index for index, line in enumerate(lines) if line.startswith("CANDIDATE LOSS")
    )
    assert lines[last_count + 1].startswith("scan surface"), (
        f"the surface line is not beside the counts:\n{done.stdout}"
    )


@pytest.mark.parametrize(
    "surfaces",
    [(), _SURFACES],
    ids=["the-defaults", "with-two-surfaces"],
)
@pytest.mark.parametrize("mode", _MODES)
def test_the_printed_globs_reach_exactly_the_files_the_audit_landed(
    tmp_path: Path, mode: str, surfaces: tuple[str, ...]
) -> None:
    """Two instruments for one surface: the files the PRINTED globs reach under `Path.glob`, and
    the files the audit really treated as homes (the table of `_PATHS`). They must agree, so a
    printed line that drifts from what the scans received is red. Red before the fix: there were
    no printed globs to read."""
    repo = _make_repo(tmp_path)
    before, after = _scan(repo, mode)
    landed, output = _audit_table(
        repo, before=(*before, *_options(surfaces)), after=after
    )
    printed = _printed_surface(output)
    staged = {path for path, *_ in _PATHS}
    assert landed, "the table landed nothing, so the comparison would prove nothing"
    assert staged & _reached_by(repo.root, printed.globs) == landed


def test_the_surface_checks_see_their_planted_positives() -> None:
    """A guard never shown to fail has not been shown to work: the parse and the comparison are
    fired at the old report, at four planted defects and at a near-miss that must pass."""
    stand_in = ("AGENTS.md", "docs/**/*.md", "src/**/*.py")
    scanned = (*stand_in, "notes/*.md")
    report = (
        "CANDIDATE LOSS   : 0\n"
        "scan surface     : 4 globs (3 default + 1 --surface): "
        "AGENTS.md, docs/**/*.md, src/**/*.py, notes/*.md\n\n"
    )
    assert _surface_gaps(_printed_surface(report), scanned, 1) == []

    with pytest.raises(AssertionError, match="no 'scan surface' line"):
        _printed_surface("entries scanned  : 1\nCANDIDATE LOSS   : 0\n\n")

    planted = {
        "a surface left out of the line": report.replace(", notes/*.md", "").replace(
            "4 globs (3 default + 1", "3 globs (3 default + 0"
        ),
        "a glob that differs by one character": report.replace(
            "docs/**/*.md", "docs/*/*.md"
        ),
        "a total that is not the count": report.replace("4 globs", "5 globs"),
        "a default miscounted as a surface": report.replace(
            "(3 default + 1", "(2 default + 2"
        ),
    }
    for name, variant in planted.items():
        gaps = _surface_gaps(_printed_surface(variant), scanned, 1)
        assert gaps, f"the comparison missed {name}"

    # Each defect above breaks a glob or two counts at once, so deleting one count comparison
    # would still be seen. These break one count only: the line is caught by that comparison
    # alone, and the gap says which.
    one_count = {
        "a --surface count that is not the number given": (
            "(3 default + 2",
            "--surface count",
        ),
        "a default count that is not the number of defaults": (
            "(2 default + 1",
            "default count",
        ),
    }
    for name, (wrong, label) in one_count.items():
        variant = report.replace("(3 default + 1", wrong)
        gaps = _surface_gaps(_printed_surface(variant), scanned, 1)
        assert [gap.split(":")[0] for gap in gaps] == [label], (
            f"the comparison missed {name}: {gaps}"
        )

    spaced = report.replace("scan surface     :", "scan surface:")
    assert _surface_gaps(_printed_surface(spaced), scanned, 1) == [], (
        "the padding after the label is not part of the surface"
    )


# --- the docstring and --help say what the drain procedure now says -------------------------

_SNAPSHOT_DEFINITION = (
    "the buffer as committed at the restore point, read through a scratch file"
)

# One clause each, matched in the whitespace-folded text of the docstring and of `--help`. The
# definition above is the one-file form, kept for a project with only the legacy buffer; the
# script now takes the store's directory as well, and still never a commit.
_RESTORE_POINT_CLAUSES: tuple[str, ...] = (
    _SNAPSHOT_DEFINITION,
    "takes a directory or a file, not a commit",
    "byte copy",
    "never committed",
    "until the audit is clean",
)

# What the old docstring, the old help and the old closing line of the report said.
_OLD_WORDING: dict[str, str] = {
    "before deleting the snapshot": (
        r"\bbefore\s+deleting\s+the\s+(?:pre-drain\s+)?snapshot\b"
    ),
    "a copy made before any deletion": r"\ba\s+copy\s+made\s+before\s+any\s+deletion\b",
}


def _old_wording(text: str) -> list[str]:
    """The labels of the old phrases found in `text`."""
    return [
        label
        for label, pattern in _OLD_WORDING.items()
        if re.search(pattern, text, re.IGNORECASE)
    ]


def _docstring() -> str:
    """The module docstring of the script, read from the source so nothing is imported."""
    tree = ast.parse(_SCRIPT.read_text(encoding="utf-8"))
    return _flat(ast.get_docstring(tree) or "")


def _help_flat(repo: _Repo) -> str:
    """`--help` whitespace-folded. It runs wide: argparse breaks a hyphenated word at a line end
    when it wraps, and the clauses below hold such words."""
    done = subprocess.run(
        [sys.executable, "-B", str(repo.script), "-h"],
        cwd=repo.root.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
        env={**os.environ, "COLUMNS": "400"},
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return _flat(done.stdout)


def _between(text: str, start: str, end: str) -> str:
    assert start in text and end in text, (
        f"the help has no {start!r} or {end!r}:\n{text}"
    )
    return text.split(start, 1)[1].split(end, 1)[0]


def test_the_docstring_describes_the_snapshot_the_way_the_drain_procedure_does() -> (
    None
):
    """Red before the fix: the docstring said to run BEFORE deleting the pre-drain snapshot,
    which the drain procedure no longer deletes, and named neither the restore point, the
    scratch file nor the byte copy."""
    docstring = _docstring()
    missing = [clause for clause in _RESTORE_POINT_CLAUSES if clause not in docstring]
    assert not missing, f"the module docstring does not say {missing}"
    assert _old_wording(docstring) == [], "the module docstring keeps the old wording"


def test_help_describes_the_snapshot_the_way_the_drain_procedure_does(
    repo: _Repo,
) -> None:
    """Red before the fix: the snapshot argument was described as a copy made before any
    deletion, and `--help` named neither the restore point, the scratch file nor the byte copy."""
    helped = _help_flat(repo)
    missing = [clause for clause in _RESTORE_POINT_CLAUSES if clause not in helped]
    assert not missing, f"--help does not say {missing}"
    positional = _between(helped, "positional arguments:", "options:")
    assert _SNAPSHOT_DEFINITION in positional, (
        f"the snapshot argument is not described as {_SNAPSHOT_DEFINITION!r}: {positional}"
    )
    assert _old_wording(helped) == [], "--help keeps the old wording"


def test_the_closing_line_of_a_report_with_rows_names_the_byte_copy(
    repo: _Repo,
) -> None:
    """Red before the fix: it said to adjudicate before deleting the snapshot, which is now a
    scratch file that is rebuilt from the restore point; the file to keep is the byte copy."""
    snapshot = _snapshot(repo, _entry("lost", "the lesson is about `nowhere_token`"))
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    report = _flat(done.stdout)
    assert "Adjudicate every row above before deleting the byte copy." in report, report
    assert _old_wording(report) == [], "the closing line keeps the old wording"


def test_the_old_wording_check_sees_its_planted_positives() -> None:
    """The three old sentences, as they stood, are found; wording close to them is not."""
    for old in (
        "Usage (run BEFORE deleting the pre-drain snapshot):",
        "the pre-drain snapshot of the buffer: a copy made before any deletion",
        "Adjudicate every row above before deleting the snapshot. Expected-clean rows:",
    ):
        assert _old_wording(_flat(old)), f"the check missed {old!r}"
    for near in (
        "Adjudicate every row above before deleting the byte copy.",
        "keep the byte copy until the audit is clean",
        "a copy of the buffer that is never committed",
        "before any deletion the operator commits the buffer",
    ):
        assert _old_wording(near) == [], f"the check flagged {near!r}"


def test_the_docstring_and_help_name_every_file_name_the_audit_refuses(
    repo: _Repo,
) -> None:
    """The refusal list is data in the script (`NEVER_A_LANDING_SITE`). Both texts list each
    name, so a name added to the data and not to the text is red, and the two ledgers the row
    names are asserted to be in the data. Red before the fix for those two names."""
    refused = cast(tuple[str, ...], _load(repo.script).NEVER_A_LANDING_SITE)
    ledger_names = {Path(ledger).name for ledger in _LEDGERS}
    assert ledger_names <= set(refused), (
        f"{ledger_names - set(refused)} are not refused"
    )
    docstring, helped = _docstring(), _help_flat(repo)
    for name in refused:
        assert name in docstring, f"the module docstring does not name {name!r}"
        assert name in helped, f"--help does not name {name!r}"


# The clause both texts use for the report line that prints the globs: the docstring says "on
# the `scan surface` line beside them" and `--help` says "on its `scan surface` line, beside
# the counts".
_SCAN_SURFACE_CLAUSES: tuple[str, ...] = ("`scan surface` line",)


def test_the_docstring_and_help_document_the_scan_surface_line(repo: _Repo) -> None:
    """Pins prose the report line came with and no test held: green on the tree it was written
    against, red when the docstring paragraph or the `--help` line that tells a reader the
    report prints the globs it scanned is deleted."""
    for where, text in (
        ("the module docstring", _docstring()),
        ("--help", _help_flat(repo)),
    ):
        missing = [clause for clause in _SCAN_SURFACE_CLAUSES if clause not in text]
        assert not missing, f"{where} does not say {missing}"


# --- the files named learnings-pre-drain-*.md are byte copies, not snapshots -----------------

# The pre-drain snapshot is now the scratch file read from the restore point, and the copy the
# operator keeps is a byte copy. The files named `learnings-pre-drain-*.md` are those copies, so
# a text that calls them snapshots contradicts the definition it gives two paragraphs earlier.
_STALE_SNAPSHOT_NAMES: dict[str, str] = {
    "every (other) pre-drain snapshot": r"\bevery\s+(?:other\s+)?pre-drain\s+snapshot\b",
    "pre-drain snapshots": r"\bpre-drain\s+snapshots\b",
}

# The new shape: the file-name pattern introduced as a byte copy, in `--help` and the docstring.
_BYTE_COPY_NAMES = re.compile(
    r"\bbyte cop(?:y|ies)\b[^.()]{0,40}\(`?learnings-pre-drain-\*\.md`?\)"
)


def _stale_snapshot_names(text: str) -> list[str]:
    """The labels of the stale shapes found in `text`."""
    return [
        label
        for label, pattern in _STALE_SNAPSHOT_NAMES.items()
        if re.search(pattern, text, re.IGNORECASE)
    ]


def test_the_pre_drain_file_names_are_called_byte_copies_not_snapshots(
    repo: _Repo,
) -> None:
    """Red before the fix: the module docstring, `--help`, a comment and a function docstring
    called the files named `learnings-pre-drain-*.md` pre-drain snapshots, in the same texts that
    define the pre-drain snapshot as the scratch file and call the copy kept until the audit is
    clean a byte copy. The scan reads the whole script, comments included, with `#` folded away,
    and the second half asserts the new shape is present, so a scan that sees nothing is red."""
    source = _flat(_SCRIPT.read_text(encoding="utf-8").replace("#", " "))
    assert _stale_snapshot_names(source) == [], (
        "the script still calls the byte copies snapshots"
    )
    for where, text in (
        ("the module docstring", _docstring()),
        ("--help", _help_flat(repo)),
    ):
        assert _BYTE_COPY_NAMES.search(text), (
            f"{where} does not introduce learnings-pre-drain-*.md as a byte copy"
        )


def test_the_stale_snapshot_name_check_sees_its_planted_positives() -> None:
    """The shapes the stale wording took (the docstring and `--help` sentence, the comment, the
    function docstring) and a plural variant are found, wording close to it is not, and the
    byte-copy shape is accepted only when the file-name pattern follows the term."""
    for stale in (
        "under audit (the path given), every other pre-drain snapshot (`learnings-pre-drain-*.md`) and",
        "# proves nothing: the buffer, every pre-drain snapshot (an older one still holds the KEEP",
        "is found: the buffer, every pre-drain snapshot and the ledgers, by name",
        "older pre-drain snapshots keep the entries that dwelt through earlier drains",
    ):
        flat = _flat(stale.replace("#", " "))
        assert _stale_snapshot_names(flat), f"the check missed {stale!r}"
    for near in (
        "The pre-drain snapshot is the buffer as committed at the restore point",
        "did every entry of the pre-drain snapshot land in a promotion target",
        "every byte copy (`learnings-pre-drain-*.md`) and the ledgers",
        "pre-drain snapshot (first argument): the buffer as committed at the restore point",
    ):
        assert _stale_snapshot_names(_flat(near)) == [], f"the check flagged {near!r}"
    for shaped in (
        "every byte copy (`learnings-pre-drain-*.md`) and the ledgers",
        "every byte copy (learnings-pre-drain-*.md) and the ledgers",
        "every byte copy of the buffer (`learnings-pre-drain-*.md`)",
    ):
        assert _BYTE_COPY_NAMES.search(shaped), f"the shape check missed {shaped!r}"
    for unshaped in (
        "every other pre-drain snapshot (`learnings-pre-drain-*.md`) and the ledgers",
        "keep the byte copy until the audit is clean",
    ):
        assert not _BYTE_COPY_NAMES.search(unshaped), (
            f"the shape check took {unshaped!r}"
        )


# --- titles print whole, and a home the diff cannot see is named -----------------------------

# Two titles agree on an opening longer than the 105 characters the report once cut each row to,
# and differ only after it.
_LONG_OPENING = "[2026-01-01] " + "a shared opening that runs on past the old cut " * 3


def _weak_titles(output: str) -> set[str]:
    """The titles the report lists under its no-probe-tokens heading."""
    return {
        match.group(1).strip()
        for match in re.finditer(r"^   - (.*)$", output, re.MULTILINE)
    }


def _leave_untracked(repo: _Repo, relative: str, text: str) -> None:
    """Write `text` to a path and leave it out of the index, as an untracked home is."""
    target = repo.root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _outside(output: str, label: str) -> list[str] | None:
    """The files a report names on its `untracked` or `ignored` line, or None with no such line.

    The line reads `<label>, counted nowhere: N`, and each of the N lines after it is indented and
    names one file."""
    lines = output.splitlines()
    for index, line in enumerate(lines):
        match = re.fullmatch(rf"{label}, counted nowhere: (\d+)", line.strip())
        if match is None:
            continue
        named = lines[index + 1 : index + 1 + int(match.group(1))]
        assert len(named) == int(match.group(1)), output
        assert all(name.startswith("    ") for name in named), output
        return [name.strip() for name in named]
    return None


def test_two_titles_that_share_their_first_105_characters_print_whole(
    repo: _Repo,
) -> None:
    """Red before the fix: both kinds of row printed a title's first 105 characters, so two entries
    that share that opening printed the same row, and a reader joining the rows to the buffer had
    to match on a prefix. Each row now prints its whole title."""
    lost = (
        _LONG_OPENING + "and lands one way",
        _LONG_OPENING + "and lands another way",
    )
    bare = (_LONG_OPENING + "and names one thing", _LONG_OPENING + "and names another")
    assert all(
        len(title) > 105 and title[:105] == lost[0][:105] for title in (*lost, *bare)
    )
    entries = [
        f"### {title}\n- Finding: about `long_lost_{index}`\n"
        for index, title in enumerate(lost)
    ]
    entries += [f"### {title}\n- Finding: names no identifier.\n" for title in bare]
    done = _run(repo, str(_snapshot(repo, *entries)), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _lost_titles(done.stdout) == set(lost), done.stdout
    assert _weak_titles(done.stdout) == set(bare), done.stdout


def test_an_untracked_home_is_listed_and_counted_nowhere(repo: _Repo) -> None:
    """Red before the fix: the sound scan reads `git diff`, which lists no untracked file, so a
    promotion whose only home was untracked read as a loss and no line of the report named the
    file. The home is now named on the `untracked` line and still counted nowhere, because the
    commit will not carry it. The control: staged, the same file lands the entry and the line
    reads 0."""
    _leave_untracked(
        repo, "docs/new-home.md", "The new rule names `kappa_widget_token` once.\n"
    )
    snapshot = _snapshot(
        repo, _entry("kappa", "the lesson is about `kappa_widget_token`")
    )
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert (counts["landed (>=1 tok)"], counts["CANDIDATE LOSS"]) == (0, 1), done.stdout
    assert _outside(done.stdout, "untracked") == ["docs/new-home.md"], done.stdout

    _git(repo.root, "add", "docs/new-home.md")
    staged = _run(repo, str(snapshot), repo.base)
    assert staged.returncode == 0, staged.stdout + staged.stderr
    assert _counts(staged.stdout)["landed (>=1 tok)"] == 1, staged.stdout
    assert _outside(staged.stdout, "untracked") == [], staged.stdout


def _with_each_kind_of_home(repo: _Repo) -> tuple[str, str]:
    """A one-file snapshot and the ref to audit it against, in a project where every git call of a
    run has an answer to get wrong: one home staged, one untracked, and no store at the ref."""
    _stage(repo, "docs/home.md", "The new rule names `omicron_widget_token` once.\n")
    _leave_untracked(repo, "docs/new-home.md", "Names `rho_widget_token` once.\n")
    snapshot = _snapshot(
        repo,
        _entry("omicron", "the lesson is about `omicron_widget_token`"),
        _entry("rho", "the lesson is about `rho_widget_token`"),
    )
    return str(snapshot), repo.base


def _stranger(parent: Path) -> Path:
    """Another repository, with one commit and no file in common with the project."""
    root = parent / "stranger"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    (root / "theirs.txt").write_text("one\n", encoding="utf-8")
    _git(root, "add", "theirs.txt")
    _git(root, "commit", "-q", "-m", "theirs")
    return root


def _hook(parent: Path, said: Path, repo: _Repo, *arguments: str) -> str:
    """A pre-commit hook that runs the audit of `repo` into `said`, as the git setting that turns
    it on. It ends with exit 0, so the commit goes on."""
    hook = parent / "hooks" / "pre-commit"
    hook.parent.mkdir()
    command = [Path(sys.executable).as_posix(), "-B", repo.script.as_posix()]
    hook.write_text(
        "#!/bin/sh\n"
        f"{shlex.join([*command, *arguments])} > {shlex.quote(said.as_posix())}\n"
        f'echo "exit $? in a hook" >> {shlex.quote(said.as_posix())}\n',
        encoding="utf-8",
    )
    hook.chmod(0o755)
    return f"core.hooksPath={hook.parent.as_posix()}"


@pytest.mark.parametrize("form", ["plain", "all", "path", "linked-worktree"])
def test_a_commit_hook_of_another_repository_changes_no_line_of_the_report(
    repo: _Repo, tmp_path: Path, form: str
) -> None:
    """Git hands a hook the committing repository's own index, and in a linked worktree its git
    folder, and both win over the folder git is told to run in. Red before the fix but for
    `plain`, the control, whose index is given as a relative path: with another repository's index
    every staged home read as a `[LOSS?]` row and as an untracked file, and with its git folder the
    run exited 2. Each form is a real commit that runs a real hook."""
    arguments = _with_each_kind_of_home(repo)
    alone = _run(repo, *arguments)
    assert alone.returncode == 1, alone.stdout + alone.stderr
    assert _lost_titles(alone.stdout) == {_title("rho")}, alone.stdout
    assert _outside(alone.stdout, "untracked") == ["docs/new-home.md"], alone.stdout

    stranger = _stranger(tmp_path)
    if form == "linked-worktree":
        linked = tmp_path / "linked"
        _git(stranger, "worktree", "add", "-q", "-b", "linked", str(linked))
        stranger = linked
    (stranger / "theirs.txt").write_text("two\n", encoding="utf-8")
    if form == "plain":
        _git(stranger, "add", "theirs.txt")
    said = tmp_path / "said.txt"
    hooks = _hook(tmp_path, said, repo, *arguments)
    what = {"plain": (), "path": ("--", "theirs.txt")}.get(form, ("-a",))
    _git(stranger, "-c", hooks, "commit", "-q", "-m", "run the hook", *what)

    assert said.read_text(encoding="utf-8") == f"{alone.stdout}exit 1 in a hook\n"


def _linked(repo: _Repo, parent: Path) -> _Repo:
    """A second working tree of the project, with the script and an `.ai/` of its own."""
    _git(repo.root, "add", "scripts")
    _git(repo.root, "commit", "-q", "-m", "the script")
    root = parent / "linked"
    _git(repo.root, "worktree", "add", "-q", "-b", "linked", str(root))
    (root / ".ai").mkdir()
    script = root / "scripts" / "drain_audit.py"
    return _Repo(root, script, _git(root, "rev-parse", "HEAD"))


def _stage_a_new_home(repo: _Repo) -> Path:
    """Stage a new file that holds the entry's token, and a line of another file. Returns the
    snapshot."""
    _stage(repo, "docs/home.md", "The new rule names `omicron_widget_token` once.\n")
    _stage(repo, "AGENTS.md", "One more line.\n")
    return _snapshot(repo, _entry("omicron", "it is about `omicron_widget_token`"))


@pytest.mark.parametrize("place", ["main-folder", "linked-worktree"])
@pytest.mark.parametrize(
    ("named", "lost"),
    [((), set[str]()), (("-a",), set[str]()), (("--", "AGENTS.md"), {"omicron"})],
    ids=["staged", "all", "path"],
)
def test_a_commit_hook_of_the_project_itself_reads_what_that_commit_carries(
    tmp_path: Path, repo: _Repo, place: str, named: tuple[str, ...], lost: set[str]
) -> None:
    """A commit that names its paths builds an index of its own, without a new home that is staged
    and not named: the removal would land and the home would not, so the entry is a loss. The two
    other forms, the controls, carry the home. Red with the project's own index left out as well:
    the commit that leaves the home behind read as a clean audit."""
    here = _linked(repo, tmp_path) if place == "linked-worktree" else repo
    snapshot = _stage_a_new_home(here)
    said = tmp_path / "said.txt"
    hooks = _hook(tmp_path, said, here, str(snapshot), here.base)

    _git(here.root, "-c", hooks, "commit", "-q", "-m", "run the hook", *named)

    report = said.read_text(encoding="utf-8")
    assert _lost_titles(report) == {_title(name) for name in lost}, report
    assert report.endswith(f"exit {len(lost)} in a hook\n"), report


@pytest.mark.parametrize("committing", ["main-folder", "linked-worktree"])
def test_a_commit_hook_of_the_projects_other_working_tree_is_not_read(
    tmp_path: Path, repo: _Repo, committing: str
) -> None:
    """Two working trees of one project share its history and not its index, so the index of a
    commit in one says nothing of a home that is staged in the other."""
    linked = _linked(repo, tmp_path)
    audited, other = repo, linked
    if committing == "main-folder":
        audited, other = linked, repo
    snapshot = _stage_a_new_home(audited)
    said = tmp_path / "said.txt"
    hooks = _hook(tmp_path, said, audited, str(snapshot), audited.base)
    _stage(other, "AGENTS.md", "A line of the other one.\n")

    _git(other.root, "-c", hooks, "commit", "-qm", "run the hook", "--", "AGENTS.md")

    report = said.read_text(encoding="utf-8")
    assert _lost_titles(report) == set(), report
    assert report.endswith("exit 0 in a hook\n"), report


def _own_index(repo: _Repo, named: str) -> Path:
    """An index of the caller's own, which `GIT_INDEX_FILE` names as `named`: it holds the removal
    of a lesson and lacks the new home that is staged in the project's ordinary index. A commit
    made with it takes some files and leaves the staged ones alone."""
    env = {**os.environ, "GIT_INDEX_FILE": named}
    for arguments in (["read-tree", "HEAD"], ["add", "AGENTS.md"]):
        command = ["git", "-C", str(repo.root), *arguments]
        subprocess.run(command, env=env, check=True, capture_output=True)
    return repo.root / named


_NOT_USED = "NOTE: GIT_INDEX_FILE is set and is not used"


@pytest.mark.parametrize(
    "started", ["by-hand", "beside-a-file-named-HEAD", "in-a-hook"]
)
def test_an_index_of_the_callers_own_is_read_wherever_it_lies(
    tmp_path: Path, repo: _Repo, monkeypatch: pytest.MonkeyPatch, started: str
) -> None:
    """The commit that such an index makes carries the removal and not the new home, so the lesson
    is a loss. Red before the fix, each: an index outside the git folder was left out without a
    word, the ordinary index holds the home, and the lost lesson read as landed with exit 0."""
    snapshot = _stage_a_new_home(repo)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    if started == "beside-a-file-named-HEAD":
        (elsewhere / "HEAD").write_text("no git folder\n", encoding="utf-8")
    index = _own_index(repo, str(elsewhere / "own.index"))
    said = tmp_path / "said.txt"
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    if started == "in-a-hook":
        hooks = _hook(tmp_path, said, repo, str(snapshot), repo.base)
        _git(repo.root, "-c", hooks, "commit", "-q", "-m", "run the hook")
        report = said.read_text(encoding="utf-8")
        assert report.endswith("exit 1 in a hook\n"), report
    else:
        done = _run(repo, str(snapshot), repo.base)
        report = done.stdout
        assert (done.returncode, done.stderr) == (1, ""), report + done.stderr

    assert _lost_titles(report) == {_title("omicron")}, report
    assert _outside(report, "untracked") == ["docs/home.md"], report


@pytest.mark.parametrize("folder", [".", "docs"])
def test_a_relative_index_is_read_from_the_projects_top_folder(
    repo: _Repo, folder: str
) -> None:
    """Git reads a relative `GIT_INDEX_FILE` from the top of the working tree, whatever folder it
    was started in, so the audit hands the value on as it stands. Red before the fix, both."""
    snapshot = _stage_a_new_home(repo)
    _own_index(repo, "own.index")
    done = subprocess.run(
        [sys.executable, "-B", str(repo.script), str(snapshot), repo.base],
        cwd=repo.root / folder,
        env={**os.environ, "GIT_INDEX_FILE": "own.index"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )

    assert (done.returncode, done.stderr) == (1, ""), done.stdout + done.stderr
    assert _lost_titles(done.stdout) == {_title("omicron")}, done.stdout


def test_an_index_in_a_folder_that_does_not_exist_is_an_empty_one(
    tmp_path: Path, repo: _Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """To git an index that is not there is empty, so a commit made with it carries no home. Red
    before the fix: the ordinary index was read in its place, and the lesson read as landed."""
    snapshot = _stage_a_new_home(repo)
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "none" / "own.index"))
    done = _run(repo, str(snapshot), repo.base)

    assert (done.returncode, done.stderr) == (1, ""), done.stdout + done.stderr
    assert _lost_titles(done.stdout) == {_title("omicron")}, done.stdout


@pytest.mark.parametrize("whose", ["another-repository", "other-working-tree"])
def test_an_index_that_is_not_used_is_named_on_one_line(
    tmp_path: Path, repo: _Repo, whose: str
) -> None:
    """A commit elsewhere hands its hook an index that says nothing of the audited project. The
    report leaves it out and says so, on a line of standard error, which git shows to the person
    who commits. Red before the fix, both: it was left out without a word."""
    other = _stranger(tmp_path)
    if whose == "other-working-tree":
        other = _linked(repo, tmp_path).root
    snapshot = _stage_a_new_home(repo)
    (other / "theirs.txt").write_text("two\n", encoding="utf-8")
    _git(other, "add", "theirs.txt")
    said = tmp_path / "said.txt"
    hooks = _hook(tmp_path, said, repo, str(snapshot), repo.base)
    command = ["git", "-C", str(other), "-c", hooks, "commit", "-aqm", "run the hook"]
    done = subprocess.run(command, check=True, capture_output=True, text=True)

    lines = [line for line in done.stderr.splitlines() if "GIT_INDEX_FILE" in line]
    assert [line[: len(_NOT_USED)] for line in lines] == [_NOT_USED], done.stderr
    report = said.read_text(encoding="utf-8")
    assert _lost_titles(report) == set(), report
    assert report.endswith("exit 0 in a hook\n"), report


@pytest.mark.parametrize(
    ("variable", "named"),
    [
        ("GIT_DIR", ".git"),
        ("GIT_COMMON_DIR", ".git"),
        ("GIT_WORK_TREE", "."),
        ("GIT_INDEX_FILE", ".git/index"),
    ],
)
def test_no_variable_that_names_another_repository_changes_the_report(
    repo: _Repo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
    named: str,
) -> None:
    """Each variable alone, because a hook sets only some of them. Red before the fix, each."""
    arguments = _with_each_kind_of_home(repo)
    stranger = _stranger(tmp_path)
    alone = _run(repo, *arguments)
    assert alone.returncode == 1, alone.stdout + alone.stderr

    monkeypatch.setenv(variable, str(stranger / named))
    done = _run(repo, *arguments)

    assert (done.returncode, done.stdout) == (1, alone.stdout), done.stderr


def test_an_ignored_home_is_named_on_its_own_line_and_counted_nowhere(
    repo: _Repo,
) -> None:
    """Red before the fix, the ignored half: the untracked listing leaves ignored files out, so a
    home in a folder the repository ignores (`tasks/`, in its own exclude file) gets a line of its
    own and is counted nowhere either."""
    exclude = repo.root / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    exclude.write_text("tasks/\n", encoding="utf-8")
    _leave_untracked(repo, "tasks/t.md", "The new rule names `mu_widget_token` once.\n")
    snapshot = _snapshot(repo, _entry("mu", "the lesson is about `mu_widget_token`"))
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout)["CANDIDATE LOSS"] == 1, done.stdout
    assert _outside(done.stdout, "ignored") == ["tasks/t.md"], done.stdout
    assert _outside(done.stdout, "untracked") == [], done.stdout


def test_the_listing_never_names_a_file_that_holds_the_entries(repo: _Repo) -> None:
    """The listing applies the landing-site rule, fired both ways: with a surface over `.ai/`, the
    untracked snapshot under audit and an untracked buffer are never named, while an untracked
    home beside them is (the planted positive)."""
    entry = _entry("nu", "the lesson is about `nu_widget_token`")
    snapshot = _snapshot(repo, entry)
    _leave_untracked(repo, ".ai/learnings.md", "# Buffer\n\n" + entry)
    _leave_untracked(
        repo, ".ai/notes.md", "The new rule names `nu_widget_token` once.\n"
    )
    done = _run(repo, "--surface", ".ai/*.md", str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _outside(done.stdout, "untracked") == [".ai/notes.md"], done.stdout


def test_the_listing_says_when_git_could_not_answer(
    repo: _Repo, tmp_path: Path
) -> None:
    """Cannot-measure is never a pass: in a folder git cannot open, `git ls-files` exits 128 and the
    listing returns None, which the report prints as a line of its own and never as a count of 0.
    The control is the repository itself, where the same call returns an empty list."""
    module = _load(repo.script)
    snapshot = _snapshot(repo, _entry("xi", "about `xi_widget_token`"))
    missing = tmp_path / "no-such-folder"
    assert cast("list[str] | None", module.untracked_matches(missing, snapshot)) is None
    assert cast("list[str] | None", module.untracked_matches(repo.root, snapshot)) == []
    cannot = cast("list[str]", module.outside_lines("untracked", None))
    empty = cast("list[str]", module.outside_lines("untracked", []))
    assert cannot != empty, cannot
    assert not any(line.rstrip().endswith(": 0") for line in cannot), cannot


# --- a directory snapshot: the store and the legacy buffer, exported with git archive ---------

# The lesson that S10's beta-topic file repeats, and the token both entries carry.
_GATE_TITLE = "[2026-12-01] Gate: appends stay unmatched"
_GATE_TOKEN = "gate_append_token"
_REPEATS_GATE = (
    "- **Repeats**: .ai/learnings/alpha-task.md: Gate: appends stay unmatched\n"
)

_LEGACY = ".ai/learnings.md"
_STORE = ".ai/learnings"


@dataclass(frozen=True)
class _Lesson:
    path: str  # the legacy buffer or the store file the entry sits in
    title: str  # the heading's text after `### `, which the report prints
    token: str  # its one backticked identifier, the probe the audit greps for
    extra: str = ""  # field lines after its Finding


# S10, the mixed store of test-cases.md: 3 legacy entries in two sections and 7 in three store
# files, in the store's listing order (the legacy buffer, then the store files sorted by name, a
# part file before its default file). `README.md` and `notes.txt` hold three more `### [` headings
# that no reader counts, so a reader that counts either gives 12 or 11, never 10.
_S10: tuple[_Lesson, ...] = (
    _Lesson(_LEGACY, "[2026-11-01] Legacy hook order", "legacy_hook_token"),
    _Lesson(_LEGACY, "[2026-11-02] Legacy lint exit", "legacy_lint_token"),
    # The drain's plan sends this one to `rule:.claude/rules/missing.md`, a file it never creates.
    _Lesson(_LEGACY, "[2026-11-03] Legacy rule never written", "legacy_rule_token"),
    _Lesson(
        f"{_STORE}/2026-12-01-beta-topic.md", "[2026-12-01] Beta one", "beta_one_token"
    ),
    _Lesson(
        f"{_STORE}/2026-12-01-beta-topic.md",
        "[2026-12-01] Beta repeats the gate lesson",
        _GATE_TOKEN,
        _REPEATS_GATE,
    ),
    _Lesson(
        f"{_STORE}/alpha-task--2.md", "[2026-12-01] Alpha part two", "alpha_part_token"
    ),
    _Lesson(f"{_STORE}/alpha-task.md", _GATE_TITLE, _GATE_TOKEN),
    _Lesson(
        f"{_STORE}/alpha-task.md", "[2026-12-01] Alpha second", "alpha_second_token"
    ),
    _Lesson(f"{_STORE}/alpha-task.md", "[2026-12-01] Alpha third", "alpha_third_token"),
    _Lesson(
        f"{_STORE}/alpha-task.md", "[2026-12-01] Alpha fourth", "alpha_fourth_token"
    ),
)
# S10-legacy, S10 without the store folder, and S10-store, S10 without the legacy buffer.
_S10_LEGACY = tuple(lesson for lesson in _S10 if lesson.path == _LEGACY)
_S10_STORE = tuple(lesson for lesson in _S10 if lesson.path != _LEGACY)

# The two the drain of learnings-storage-and-sharing#TC-137 and #TC-138 promotes: a legacy entry
# to `AGENTS.md`, and a store entry other than the gate lesson to `docs/x.md`.
_PROMOTED: tuple[tuple[str, str], ...] = (
    ("AGENTS.md", "legacy_hook_token"),
    ("docs/x.md", "alpha_second_token"),
)

_README = (
    "# The lesson store\n\nOne file per task. An entry looks like this:\n\n"
    "### [YYYY-MM-DD] A short title\n- **Finding**: names `readme_example_token`.\n\n"
    "### [YYYY-MM-DD] Another short title\n- **Finding**: names `readme_other_token`.\n"
)
_NOTES_TXT = "### [2026-12-01] A notes entry\n- **Finding**: about `notes_txt_token`.\n"


def _lesson_text(lesson: _Lesson) -> str:
    return (
        f"### {lesson.title}\n- **Context**: alpha-task: building the store.\n"
        f"- **Finding**: the lesson is about `{lesson.token}`.\n{lesson.extra}\n"
    )


def _file_texts(lessons: Sequence[_Lesson]) -> dict[str, str]:
    """Each file's text: the legacy buffer in two `## ` sections, a store file its entries."""
    texts: dict[str, str] = {}
    for index, lesson in enumerate(lessons):
        if lesson.path not in texts:
            texts[lesson.path] = "# Learnings\n\n" if lesson.path == _LEGACY else ""
        if lesson.path == _LEGACY and index in (0, 2):
            texts[lesson.path] += f"## Section {index}\n\n"
        texts[lesson.path] += _lesson_text(lesson)
    return texts


def _write_tree(root: Path, files: dict[str, str]) -> None:
    for relative, text in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _commit_store(repo: _Repo, lessons: Sequence[_Lesson]) -> str:
    """Write a store and commit it as the restore point; its commit id."""
    files = _file_texts(lessons)
    if any(lesson.path != _LEGACY for lesson in lessons):
        files[f"{_STORE}/README.md"] = _README
        files[f"{_STORE}/notes.txt"] = _NOTES_TXT
    _write_tree(repo.root, files)
    _git(repo.root, "add", "--", *files)
    _git(repo.root, "commit", "-q", "-m", "restore point")
    return _git(repo.root, "rev-parse", "HEAD")


def _snapshot_commands() -> str:
    """The commands the script's docstring prints for making the snapshot directory, as written:
    the one indented block, its lines up to the blank one after it, that holds
    `mkdir <snapshot-dir>`."""
    source = ast.get_docstring(ast.parse(_SCRIPT.read_text(encoding="utf-8"))) or ""
    blocks = [
        block
        for block in re.findall(r"(?:^ +\S.*(?:\n|$))+", source, re.MULTILINE)
        if "mkdir <snapshot-dir>" in block
    ]
    assert len(blocks) == 1, (
        f"the docstring prints no one block of snapshot commands:\n{source}"
    )
    return "\n".join(line.strip() for line in blocks[0].splitlines()) + "\n"


# How the shell meets the commands: as a script of their own, where `set -e` holds, or on the left
# of `||`, where every shell ignores `set -e`, as it does in an `if` condition or in a tool that
# wraps the command it runs; there each command must stop the block on its own.
_ERREXIT = ("set-e-holds", "set-e-ignored")


def _run_snapshot_commands(
    repo: _Repo,
    restore: str,
    snapshot: Path,
    errexit: str = "set-e-holds",
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the docstring's commands from the project root, as a drain does, in a POSIX shell."""
    shell = shutil.which("bash") or shutil.which("sh")
    assert shell is not None, (
        "the snapshot commands run in a POSIX shell, and none was found"
    )
    script = (
        _snapshot_commands()
        .replace("<restore-commit>", restore)
        .replace("<snapshot-dir>", shlex.quote(snapshot.as_posix()))
    )
    if errexit == "set-e-ignored":
        script = f"(\n{script}) || exit 3\n"
    return subprocess.run(
        [shell, "-c", script],
        cwd=repo.root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )


def _export_snapshot(
    repo: _Repo, restore: str, snapshot: Path, errexit: str = "set-e-holds"
) -> Path:
    """The docstring's commands run as a drain runs them, and they succeed."""
    done = _run_snapshot_commands(repo, restore, snapshot, errexit)
    assert done.returncode == 0, (
        f"the snapshot commands failed: {done.stdout}{done.stderr}"
    )
    return snapshot


def _drain(repo: _Repo, *, keep_beta_repeat: bool = False) -> None:
    """Stage a drain: promote `_PROMOTED`, empty the legacy buffer to its header and remove every
    store entry, or every one but beta-topic's repeating entry."""
    for relative, token in _PROMOTED:
        _stage(repo, relative, f"A promoted rule names `{token}`.\n")
    _write_tree(repo.root, {_LEGACY: "# Learnings\n"})
    _git(repo.root, "add", _LEGACY)
    removed = {lesson.path for lesson in _S10 if lesson.path != _LEGACY}
    if keep_beta_repeat:
        beta = f"{_STORE}/2026-12-01-beta-topic.md"
        removed.discard(beta)
        kept = next(lesson for lesson in _S10 if lesson.extra and lesson.path == beta)
        _write_tree(repo.root, {beta: _lesson_text(kept)})
        _git(repo.root, "add", beta)
    _git(repo.root, "rm", "-q", "--", *sorted(removed))


def _loss_rows(output: str) -> list[tuple[str, str | None]]:
    """Each `[LOSS?]` row's title and the file the report names under it (None when it names
    none)."""
    lines = output.splitlines()
    rows: list[tuple[str, str | None]] = []
    for index, line in enumerate(lines):
        match = re.fullmatch(r"\s*\[LOSS\?\]\s+(.*)", line)
        if match is None:
            continue
        follow = lines[index + 1] if index + 1 < len(lines) else ""
        named = re.fullmatch(r"\s+file\s*:\s*(.+)", follow)
        rows.append((match.group(1).strip(), named.group(1).strip() if named else None))
    return rows


def _titles(lessons: Sequence[_Lesson]) -> set[str]:
    return {lesson.title for lesson in lessons}


def _not_promoted() -> tuple[_Lesson, ...]:
    promoted = {token for _, token in _PROMOTED}
    return tuple(lesson for lesson in _S10 if lesson.token not in promoted)


def test_a_directory_snapshot_audits_every_entry_of_both_formats(
    repo: _Repo, tmp_path: Path
) -> None:
    """learnings-storage-and-sharing#TC-137. S10 is the restore point and the docstring's
    commands export it to a folder outside the project; the drain promotes one legacy entry to
    `AGENTS.md` and one store entry to `docs/x.md`, and removes all 10. Every entry is audited: 10
    scanned, the two promoted landed, the other 8 rows to adjudicate, each row naming the file it
    came from, store files among them, and the entry planned for a rule file the drain never wrote
    among the losses. Red before the fix: a directory was `snapshot not found`, exit 2."""
    restore = _commit_store(repo, _S10)
    snapshot = _export_snapshot(repo, restore, tmp_path / "snapshot")
    _drain(repo)
    done = _run(repo, str(snapshot), restore)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout) == {
        "entries scanned": 10,
        "landed (>=1 tok)": 2,
        "no probe tokens": 0,
        "CANDIDATE LOSS": 8,
    }, done.stdout
    expected = {(lesson.title, lesson.path) for lesson in _not_promoted()}
    assert set(_loss_rows(done.stdout)) == expected, done.stdout
    assert any(path != _LEGACY for _, path in expected), "no loss row from a store file"
    assert not (repo.root / ".claude" / "rules" / "missing.md").exists()
    assert "[2026-11-03] Legacy rule never written" in _lost_titles(done.stdout)


@pytest.mark.parametrize("mode", _MODES)
def test_no_store_file_and_no_snapshot_file_is_a_landing_site(
    repo: _Repo, mode: str
) -> None:
    """learnings-storage-and-sharing#TC-138, the adversarial row. As #TC-137, with beta-topic's
    repeating entry kept in the store, and three more holders of the gate lesson's token: the
    snapshot directory inside the project and staged, a peer's entry appended to beta-topic during
    the drain (staged, so its lines are added), and a peer's new store file left untracked. The
    surfaces reach the store's files and the snapshot's. Still no entry lands but the two
    promoted, the gate lesson stays a row, and the untracked listing names no store or snapshot
    file while it names a real home beside them (the planted positive). Red before the fix: a
    directory was `snapshot not found`, exit 2; and with the directory read but the old rule, the
    snapshot's store files and the live store land every entry they hold."""
    restore = _commit_store(repo, _S10)
    (repo.root / "scratch").mkdir()
    _export_snapshot(repo, restore, repo.root / "scratch" / "snapshot")
    _git(repo.root, "add", "scratch")
    _drain(repo, keep_beta_repeat=True)
    peer = _Lesson(
        f"{_STORE}/2026-12-01-beta-topic.md",
        "[2026-12-02] A peer repeats the gate lesson again",
        _GATE_TOKEN,
        _REPEATS_GATE,
    )
    _stage(repo, peer.path, _lesson_text(peer))
    _leave_untracked(repo, f"{_STORE}/2026-12-02-peer-topic.md", _lesson_text(peer))
    _leave_untracked(repo, "docs/untracked-home.md", "A note that names no lesson.\n")
    before, after = _scan(repo, mode)
    surfaces = ("--surface", f"{_STORE}/*.md", "--surface", "scratch/**/*.md")
    snapshot = repo.root / "scratch" / "snapshot"
    done = _run(repo, *before, *surfaces, str(snapshot), *after)
    assert done.returncode == 1, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert (counts["entries scanned"], counts["landed (>=1 tok)"]) == (10, 2), (
        done.stdout
    )
    assert _lost_titles(done.stdout) == _titles(_not_promoted()), done.stdout
    assert _GATE_TITLE in _lost_titles(done.stdout), done.stdout
    if mode == "sound":
        assert _outside(done.stdout, "untracked") == ["docs/untracked-home.md"], (
            done.stdout
        )


def _no_entry_tree(snapshot: Path) -> None:
    """A snapshot directory whose every `### ` heading is one the lint does not read as an entry:
    the buffer's header alone, the store README's examples, a fenced heading and one without `[`
    in a store file, an entry in a subfolder file and one in a `.txt` file."""
    fenced = (
        "```markdown\n### [2026-12-01] Inside a fence\n- names `fenced_token`.\n```\n"
    )
    _write_tree(
        snapshot,
        {
            _LEGACY: "# Learnings\n\nNothing yet.\n",
            f"{_STORE}/README.md": _README,
            f"{_STORE}/alpha-task.md": fenced
            + "### Not an entry\n- names `bare_token`.\n",
            f"{_STORE}/sub/x.md": _lesson_text(_S10[0]),
            f"{_STORE}/notes.txt": _NOTES_TXT,
        },
    )


@pytest.mark.parametrize("shape", ["empty", "no-entry-heading"])
def test_a_snapshot_directory_holding_no_entry_exits_two(
    repo: _Repo, tmp_path: Path, shape: str
) -> None:
    """learnings-storage-and-sharing#TC-139 (a). A folder with nothing in it, and one whose
    headings are none of them an entry (G-4, G-5): nothing was measured, so exit 2 and the output
    says the snapshot holds no entry, never a usage error and never exit 0. Red before the fix:
    `snapshot not found`."""
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    if shape == "no-entry-heading":
        _no_entry_tree(snapshot)
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 2, done.stdout + done.stderr
    assert "no entries found" in done.stdout, done.stdout
    assert "usage:" not in done.stderr and "Traceback" not in done.stderr, done.stderr


# (id, the path inside the snapshot that cannot be read, the lessons readable beside it): HELD,
# a directory at a store file's path; a directory at the legacy buffer's path; and a file where the
# store folder should be (G-3, CH-35).
_UNREADABLE: tuple[tuple[str, str, tuple[_Lesson, ...]], ...] = (
    ("held", f"{_STORE}/held.md", _S10),
    ("buffer-is-a-folder", _LEGACY, _S10_STORE),
    ("store-is-a-file", _STORE, _S10_LEGACY),
)


@pytest.mark.parametrize(
    ("unreadable", "readable"),
    [(path, lessons) for _, path, lessons in _UNREADABLE],
    ids=[name for name, _, _ in _UNREADABLE],
)
def test_a_snapshot_directory_with_a_part_it_cannot_read_exits_two(
    repo: _Repo, tmp_path: Path, unreadable: str, readable: tuple[_Lesson, ...]
) -> None:
    """learnings-storage-and-sharing#TC-139 (b). A part of the snapshot that cannot be read is
    never skipped: exit 2, the output says the snapshot could not be read and names the part, and
    no count is printed, since counts of the readable rest would read as a whole audit. Red before
    the fix: `snapshot not found`."""
    snapshot = tmp_path / "snapshot"
    _write_tree(snapshot, _file_texts(readable))
    if unreadable == _STORE:
        (snapshot / _STORE).write_text("not a folder\n", encoding="utf-8")
    else:
        (snapshot / unreadable).mkdir(parents=True)
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 2, done.stdout + done.stderr
    assert "could not read the snapshot" in done.stdout, done.stdout
    assert unreadable in done.stdout.replace("\\", "/"), done.stdout
    # A folder says so in the system's own words, never in those for a pipe or a device.
    assert "not a regular file" not in done.stdout, done.stdout
    assert "entries scanned" not in done.stdout, done.stdout
    assert "usage:" not in done.stderr and "Traceback" not in done.stderr, done.stderr


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("part", [_LEGACY, f"{_STORE}/held.md"])
def test_a_snapshot_part_that_is_no_regular_file_is_never_waited_on(
    repo: _Repo, tmp_path: Path, part: str
) -> None:
    """`git archive` writes a link to `/dev/stdin` into the snapshot as the project holds it, and a
    run that opened one read its own input, for ever where the caller holds it open; a named pipe
    waits for a writer. The controls are a link to a regular file, whose entry is audited, and one
    to the null device, which holds none."""
    snapshot = tmp_path / "snapshot"
    _write_tree(snapshot, _file_texts([_S10_LEGACY[0], _S10_STORE[0]]))
    lesson = tmp_path / "lesson.md"
    lesson.write_text(_entry("omega", "about `omega_token`"), encoding="utf-8")
    (snapshot / part).unlink(missing_ok=True)
    (snapshot / part).symlink_to(lesson)
    linked = _run(repo, str(snapshot), repo.base)
    assert _title("omega") in _lost_titles(linked.stdout), linked.stdout
    (snapshot / part).unlink()
    (snapshot / part).symlink_to(os.devnull)
    empty = _run(repo, str(snapshot), repo.base)
    assert empty.returncode == 1, empty.stdout + empty.stderr
    assert _title("omega") not in _lost_titles(empty.stdout), empty.stdout

    held_open, writer = os.pipe()
    try:
        for shape in ("a named pipe", "a link to the input"):
            (snapshot / part).unlink()
            if shape == "a named pipe":
                os.mkfifo(snapshot / part)
            else:
                (snapshot / part).symlink_to("/dev/stdin")
            done = _run(repo, str(snapshot), repo.base, stdin=held_open)
            assert done.returncode == 2, done.stdout + done.stderr
            said = f"could not read the snapshot {snapshot / part}: "
            assert said in done.stdout and "not a regular file" in done.stdout, shape
    finally:
        os.close(held_open)
        os.close(writer)


def test_a_fenced_heading_and_a_heading_without_a_bracket_are_not_entries(
    repo: _Repo,
) -> None:
    """T4's G-5 criterion on the one-file snapshot: an entry is a `### [` heading outside a code
    fence, as the lint reads one. A fenced `### [` heading inside the one entry and a `### `
    heading without `[` after it are not entries, so 1 is scanned. Red before the fix: the
    splitter took the fenced heading as a second entry, 2 scanned."""
    text = (
        "# Learnings\n\n"
        "### [2026-12-01] The one entry\n- **Finding**: about `one_entry_token`.\n"
        "```markdown\n### [2026-12-01] Inside a fence\n- names `fenced_token`.\n```\n\n"
        "### Not an entry\n- names `bare_token`.\n"
    )
    snapshot = repo.root / ".ai" / "snapshot.md"
    snapshot.write_text(text, encoding="utf-8")
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout)["entries scanned"] == 1, done.stdout
    assert _lost_titles(done.stdout) == {"[2026-12-01] The one entry"}, done.stdout


# (id, the fixture's lessons, its count): S10, S10-legacy (no store folder) and S10-store (no
# legacy buffer). `git archive` fails on a path the commit lacks, so the last two show that the
# commands export a project that holds only one of the two paths.
_FIXTURES: tuple[tuple[str, tuple[_Lesson, ...], int], ...] = (
    ("S10", _S10, 10),
    ("S10-legacy", _S10_LEGACY, 3),
    ("S10-store", _S10_STORE, 7),
    # A store file whose name git quotes by default (`core.quotePath`): the commands' check that
    # every committed file reached the folder must read the name as the folder holds it.
    (
        "non-ascii-name",
        (
            _Lesson(
                f"{_STORE}/2026-12-01-café-topic.md",
                "[2026-12-01] Café topic",
                "cafe_topic_token",
            ),
        ),
        1,
    ),
    # A store file whose name `core.quotePath=false` still quotes: a quote, a backslash and two
    # control characters, a tab and a newline. The check must read the names unquoted, NUL
    # separated, since a newline ends a name for a reader of lines.
    (
        "quoted-name",
        (
            _Lesson(
                f'{_STORE}/2026-12-01-a"b\\c\td\ne-topic.md',
                "[2026-12-01] Quoted topic",
                "quoted_topic_token",
            ),
        ),
        1,
    ),
)
# The characters Windows refuses in a file name, which only the quoted-name fixture holds.
_NAME_CHARS_WINDOWS_REFUSES = '"\\\t\n'


@pytest.mark.parametrize("errexit", _ERREXIT)
@pytest.mark.parametrize(
    ("lessons", "count"),
    [(lessons, count) for _, lessons, count in _FIXTURES],
    ids=[name for name, _, _ in _FIXTURES],
)
def test_the_docstring_s_commands_export_a_snapshot_of_either_path_or_both(
    repo: _Repo,
    tmp_path: Path,
    lessons: tuple[_Lesson, ...],
    count: int,
    errexit: str,
) -> None:
    """The interface a drain and the consolidation critic cite: the docstring's commands export the
    restore point to a folder that the audit reads whole, with both paths, the buffer alone or the
    store alone, whether the shell keeps their `set -e` or ignores it (the control for the failure
    cases below: the wrapper that ignores it does not fail a sound export). Red before the fix: the
    docstring printed no such commands, and a directory was `snapshot not found`. The one-file form
    still reads a buffer-only project, with the same count as its directory (T4: the single-file
    snapshot still works). Red before the round-4 fix for the quoted name: the check read the name
    git quoted, found no such file and exited 1, `not exported (export-ignore?)`."""
    if os.name == "nt" and any(
        char in lesson.path
        for lesson in lessons
        for char in _NAME_CHARS_WINDOWS_REFUSES
    ):
        pytest.skip("Windows refuses this file name: counted, never a pass")
    restore = _commit_store(repo, lessons)
    snapshot = _export_snapshot(repo, restore, tmp_path / "snapshot", errexit)
    done = _run(repo, str(snapshot), restore)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout)["entries scanned"] == count, done.stdout
    if all(lesson.path == _LEGACY for lesson in lessons):
        assert not (snapshot / _STORE).exists()
        one_file = tmp_path / "pre-drain-snapshot.md"
        one_file.write_text(
            _git(repo.root, "show", f"{restore}:{_LEGACY}") + "\n", encoding="utf-8"
        )
        single = _run(repo, str(one_file), restore)
        assert single.returncode == 1, single.stdout + single.stderr
        assert _counts(single.stdout)["entries scanned"] == count, single.stdout


def _commit_attributes(repo: _Repo, line: str) -> None:
    """Commit a `.gitattributes` holding `line`, as a project that keeps a folder out of its
    release archives does."""
    _write_tree(repo.root, {".gitattributes": f"{line}\n"})
    _git(repo.root, "add", ".gitattributes")
    _git(repo.root, "commit", "-q", "-m", "attributes")


# (id, what the run meets): a committed `export-ignore` on the store folder, which `git archive`
# leaves out with no error; the same on `.ai/`, which leaves the folder empty; a snapshot folder
# that already exists, holding a stale file from an earlier drain; a restore commit that is no
# commit at all, which the per-path guard would read as a commit holding neither path; and a `tar`
# that writes every file and then fails, as on a write error at close, which the closing check
# cannot see because every file is there.
_EXPORT_FAILURES = (
    "store-export-ignore",
    "ai-export-ignore",
    "folder-exists",
    "not-a-commit",
    "tar-fails",
)
_PLANTED_TAR_FAILURE = "tar: a planted failure after every file was written"


def _failing_tar(folder: Path) -> dict[str, str]:
    """An environment whose `tar` runs the real one and then exits 1. A PATH shim, only to fire the
    export line's own guard: the real `tar` never fails on demand."""
    real = shutil.which("tar")
    assert real is not None, "the snapshot commands need tar, and none was found"
    folder.mkdir()
    shim = folder / "tar"
    shim.write_text(
        f'#!/bin/sh\n{shlex.quote(real)} "$@" || exit\n'
        f"echo {shlex.quote(_PLANTED_TAR_FAILURE)} >&2\nexit 1\n",
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"}


@pytest.mark.parametrize("errexit", _ERREXIT)
@pytest.mark.parametrize("failure", _EXPORT_FAILURES)
def test_the_docstring_s_commands_fail_when_the_folder_would_not_be_the_restore_point(
    repo: _Repo, tmp_path: Path, failure: str, errexit: str
) -> None:
    """The commands stop with a non-zero exit, never with a folder that silently differs from the
    restore point: the audit only reads the folder, so a store file the export left out, or a stale
    file it left in, would never show. They stop so where the shell ignores their `set -e` as well,
    as on the left of `||`. Red before the round-2 fix: each of the four exited 0 (the
    export-ignore cases with the store, or every file, missing from the folder; an existing folder
    extracted over; a mistyped commit an empty folder). Red before the round-3 fix where `set -e` is
    ignored: the existing folder was extracted over, the mistyped commit made an empty folder, and
    a failed `tar` went on to the check, which every file passed, all exit 0."""
    if failure == "store-export-ignore":
        _commit_attributes(repo, f"/{_STORE} export-ignore")
    elif failure == "ai-export-ignore":
        _commit_attributes(repo, "/.ai export-ignore")
    restore = _commit_store(repo, _S10)
    snapshot = tmp_path / "snapshot"
    if failure == "folder-exists":
        _write_tree(snapshot, {f"{_STORE}/old-task.md": _lesson_text(_S10[3])})
    if failure == "not-a-commit":
        restore = "no-such-restore-commit"
    env = None
    if failure == "tar-fails":
        if os.name == "nt":
            pytest.skip(
                "a PATH shim for tar needs a POSIX system: counted, never a pass"
            )
        env = _failing_tar(tmp_path / "bin")
    done = _run_snapshot_commands(repo, restore, snapshot, errexit, env)
    assert done.returncode != 0, (
        f"the commands exited 0 on {failure}: {done.stdout}{done.stderr}"
    )
    if failure.endswith("export-ignore"):
        committed = {lesson.path for lesson in _S10} | {f"{_STORE}/README.md"}
        assert any(path in done.stderr for path in committed), (
            f"the failure names no file the export left out: {done.stderr}"
        )
    if failure == "folder-exists":
        assert not (snapshot / _LEGACY).exists(), (
            "the export went on into the old folder"
        )
    if failure == "not-a-commit":
        assert not snapshot.exists(), (
            "a folder was made for a commit that does not exist"
        )
    if failure == "tar-fails":
        assert _PLANTED_TAR_FAILURE in done.stderr, (
            f"the shim did not run: {done.stderr}"
        )
        assert (snapshot / _LEGACY).is_file(), "the shim wrote no file"


_FENCE_OPENER = "[2026-12-01] Opens a fence that never closes"
_FENCE_HIDDEN = "[2026-12-01] Hidden after the fence"
# An entry whose own token was promoted and whose example opens a fence it never closes, then an
# entry that landed nowhere: the lint reads the second heading as fenced text, so G-5 counts one
# entry here, and the second is hidden from the audit.
_FENCE_TEXT = (
    f"### {_FENCE_OPENER}\n- **Finding**: about `fence_opener_token`, shown below.\n\n"
    "```text\nan example its author never closed\n\n"
    f"### {_FENCE_HIDDEN}\n- **Finding**: about `fence_hidden_token`, promoted nowhere.\n"
)
_FENCE_PAST = "[2026-12-01] Hidden past a closed block"
# The same, then a code block its author closed, then one more entry that landed nowhere. Under the
# lint's toggle the block's first marker closes the open fence and its last marker opens a new one,
# so both later headings are fenced text, one before the block and one after it: no single marker
# hides them, and a row that counts only the headings after the last marker loses the first.
_FENCE_PAST_TEXT = (
    _FENCE_TEXT
    + "\n```python\nclosed_block = 1\n```\n\n"
    + f"### {_FENCE_PAST}\n- **Finding**: about `fence_past_token`, promoted nowhere.\n"
)
# (id, the fenced file's text, the titles the fence reading hides in it)
_FENCE_SHAPES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("fence-only", _FENCE_TEXT, (_FENCE_HIDDEN,)),
    ("past-a-closed-block", _FENCE_PAST_TEXT, (_FENCE_HIDDEN, _FENCE_PAST)),
)
_FENCE_LANDED = _Lesson(
    _LEGACY, "[2026-12-01] Landed before the fence", "fence_landed_token"
)
_FENCE_BETA = _Lesson(
    f"{_STORE}/beta-task.md",
    "[2026-12-01] Beta after the fenced file",
    "fence_beta_token",
)


@dataclass(frozen=True)
class _FenceRow:
    file: str | None  # the file the row names
    hides: int | None  # the count on its `hides` line
    listed: tuple[tuple[int, str], ...]  # each heading it lists: its line and its title


@dataclass(frozen=True)
class _HiddenRow:
    title: str  # the hidden heading's title, as the row's own line gives it
    file: str | None  # the file the row names
    line: int | None  # the heading's own line in that file


def _fence_rows(output: str) -> list[_FenceRow]:
    """Each `[FENCE?]` row of a file whose fence never closes: the file it names, the count it says
    the fence reading hides, and the headings it lists under that count, one `line N: title` line
    each."""
    lines = output.splitlines()
    rows: list[_FenceRow] = []
    for index, line in enumerate(lines):
        if (
            re.fullmatch(r"\s*\[FENCE\?\] a code fence that never closes.*", line)
            is None
        ):
            continue
        follow = "\n".join(lines[index + 1 : index + 3])
        named = re.search(r"^\s+file\s*:\s*(.+)$", follow, re.MULTILINE)
        hides = re.search(r"^\s+hides\s*:\s*(\d+)\b", follow, re.MULTILINE)
        listed: list[tuple[int, str]] = []
        for later in lines[index + 3 :]:
            heading = re.fullmatch(r"\s+line (\d+): (.+)", later)
            if heading is None:
                break
            listed.append((int(heading.group(1)), heading.group(2).strip()))
        rows.append(
            _FenceRow(
                named.group(1).strip() if named else None,
                int(hides.group(1)) if hides else None,
                tuple(listed),
            )
        )
    return rows


def _hidden_rows(output: str) -> list[_HiddenRow]:
    """Each `[FENCE?]` row of one hidden heading that landed nowhere: its title (a `### [` heading's,
    so it starts with `[`), and the file and the line the two lines under it name."""
    lines = output.splitlines()
    rows: list[_HiddenRow] = []
    for index, line in enumerate(lines):
        match = re.fullmatch(r"\s*\[FENCE\?\] (\[.*)", line)
        if match is None:
            continue
        follow = "\n".join(lines[index + 1 : index + 3])
        named = re.search(r"^\s+file\s*:\s*(.+)$", follow, re.MULTILINE)
        number = re.search(r"^\s+line\s*:\s*(\d+)\b", follow, re.MULTILINE)
        rows.append(
            _HiddenRow(
                match.group(1).strip(),
                named.group(1).strip() if named else None,
                int(number.group(1)) if number else None,
            )
        )
    return rows


@pytest.mark.parametrize(
    ("fenced_text", "hidden"),
    [(text, hidden) for _, text, hidden in _FENCE_SHAPES],
    ids=[name for name, _, _ in _FENCE_SHAPES],
)
@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_a_code_fence_that_never_closes_is_a_row_and_never_a_clean_audit(
    repo: _Repo,
    tmp_path: Path,
    form: str,
    fenced_text: str,
    hidden: tuple[str, ...],
) -> None:
    """G-5's count is kept, and a fence that never closes is reported, never passed over: a landed
    entry, then one that opens a fence with its own promoted token, then an entry that landed
    nowhere, and in the second shape a closed code block and one more such entry. The lint reads
    those later headings as fenced text, so they are no entries of the count; the run names the
    file, lists every `### [` heading the fence reading hides in it with its line and title, gives
    each hidden heading that landed nowhere a row of its own with its line, and exits 1, rows to
    adjudicate. In the directory form a later store file is read whole, since a fence ends with its
    file. Red before the round-2 fix: every counted entry landed and the run exited 0, a clean
    audit with a lesson lost. Red before the round-3 fix in the second shape: the row counted only
    the headings after the last marker, `hides : 1`, and the entry between the open fence and the
    closed block was named nowhere. Red before the round-4 fix: no hidden heading had a row of its
    own."""
    head = "# Learnings\n\n" + _lesson_text(_FENCE_LANDED)
    if form == "one-file":
        snapshot = repo.root / ".ai" / "snapshot.md"
        fenced_file, named = snapshot, str(snapshot)
        fenced_text = head + fenced_text
        snapshot.write_text(fenced_text, encoding="utf-8")
        promoted, scanned = (_FENCE_LANDED.token, "fence_opener_token"), 2
    else:
        snapshot = tmp_path / "snapshot"
        _write_tree(
            snapshot,
            {
                _LEGACY: head,
                f"{_STORE}/alpha-task.md": fenced_text,
                _FENCE_BETA.path: _lesson_text(_FENCE_BETA),
            },
        )
        fenced_file = snapshot / _STORE / "alpha-task.md"
        named = f"{_STORE}/alpha-task.md"
        promoted = (_FENCE_LANDED.token, "fence_opener_token", _FENCE_BETA.token)
        scanned = 3
    assert fenced_file.read_text(encoding="utf-8") == fenced_text
    # Each hidden heading's line, found by its text and counted from 1 as an editor counts.
    expected = tuple(
        (fenced_text.splitlines().index(f"### {title}") + 1, title) for title in hidden
    )
    for token in promoted:
        _stage(repo, "AGENTS.md", f"A promoted rule names `{token}`.\n")
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout) == {
        "entries scanned": scanned,
        "landed (>=1 tok)": scanned,
        "no probe tokens": 0,
        "CANDIDATE LOSS": 0,
    }, done.stdout
    assert _fence_rows(done.stdout) == [_FenceRow(named, len(hidden), expected)], (
        done.stdout
    )
    assert _hidden_rows(done.stdout) == [
        _HiddenRow(title, named, number) for number, title in expected
    ], done.stdout


# Two entries of one file each open a fence and never close it (round 2's second reader, N1).
# Under the lint's toggle the second opener closes the first, so the markers pair up, and every
# `### [` heading between them is fenced text: no entry of the count, and no file with an odd count
# of markers to name. The opener's own token was promoted, so its chunk, which runs over the
# hidden text, lands; the two hidden lessons landed nowhere.
_PAIRED_OPENER = "[2026-12-01] Opens a fence it never closes"
_PAIRED_HIDDEN = "[2026-12-01] Hidden lesson"
_PAIRED_SECOND = "[2026-12-01] Second author also forgets"
_PAIRED_TEXT = (
    f"### {_PAIRED_OPENER}\n- **Finding**: about `paired_opener_token`, shown below.\n\n"
    "```text\nan example its author never closed\n\n"
    f"### {_PAIRED_HIDDEN}\n- **Finding**: about `paired_hidden_token`, promoted nowhere.\n\n"
    f"### {_PAIRED_SECOND}\n- **Finding**: about `paired_second_token`, promoted nowhere.\n\n"
    "```python\nanother_example_never_closed = 1\n"
)


def _fenced_snapshot(
    repo: _Repo, tmp_path: Path, form: str, fenced_text: str
) -> tuple[Path, str, str, int]:
    """A snapshot whose fenced file follows a landed legacy entry: in the one-file form the buffer
    alone, in the directory form a store file between the buffer and a later store file. The
    snapshot, the fenced file's text, the name a row gives that file, and the entries it holds
    beside those of `fenced_text`."""
    head = "# Learnings\n\n" + _lesson_text(_FENCE_LANDED)
    if form == "one-file":
        snapshot = repo.root / ".ai" / "snapshot.md"
        snapshot.write_text(head + fenced_text, encoding="utf-8")
        return snapshot, head + fenced_text, str(snapshot), 1
    snapshot = tmp_path / "snapshot"
    _write_tree(
        snapshot,
        {
            _LEGACY: head,
            f"{_STORE}/alpha-task.md": fenced_text,
            _FENCE_BETA.path: _lesson_text(_FENCE_BETA),
        },
    )
    return snapshot, fenced_text, f"{_STORE}/alpha-task.md", 2


def _line_of(text: str, title: str) -> int:
    """The line of a title's heading in a file's text, counted from 1 as an editor counts."""
    return text.splitlines().index(f"### {title}") + 1


@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_two_fences_left_open_in_one_file_never_hide_a_lesson_behind_a_clean_audit(
    repo: _Repo, tmp_path: Path, form: str
) -> None:
    """G-5's count is kept, and a heading the fence reading hides is audited for a landing as an
    entry is, whether the file's markers pair up or not. Two entries each leave a fence open, so
    the markers pair up and the two lessons between them are fenced text: the entries counted all
    land, and each hidden lesson with no landing is a `[FENCE?]` row naming its own line and title,
    exit 1. No row says a fence never closes, since the count of markers is even. Red before the
    round-4 fix: no row at all and exit 0, a clean audit with two lessons lost (the base gave both
    as `[LOSS?]` rows, exit 1)."""
    snapshot, fenced_text, named, others = _fenced_snapshot(
        repo, tmp_path, form, _PAIRED_TEXT
    )
    scanned = others + 1  # the opener: the two lessons after it are fenced text
    for token in (_FENCE_LANDED.token, "paired_opener_token", _FENCE_BETA.token):
        _stage(repo, "AGENTS.md", f"A promoted rule names `{token}`.\n")
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout) == {
        "entries scanned": scanned,
        "landed (>=1 tok)": scanned,
        "no probe tokens": 0,
        "CANDIDATE LOSS": 0,
    }, done.stdout
    assert _hidden_rows(done.stdout) == [
        _HiddenRow(title, named, _line_of(fenced_text, title))
        for title in (_PAIRED_HIDDEN, _PAIRED_SECOND)
    ], done.stdout
    assert _fence_rows(done.stdout) == [], done.stdout


_EXAMPLE_TITLE = "[2026-12-01] An example of the entry format"
_EXAMPLE_PARENT = "[2026-12-01] Shows an example entry"
# An entry that shows an example entry in a fence its author closed, then an entry that landed: the
# lint reads the example's heading as fenced text, no entry, and the example's own text, up to the
# next `### [` line, holds one token, `example_inner_token`, never the next entry's.
_EXAMPLE_TEXT = (
    f"### {_EXAMPLE_PARENT}\n"
    "- **Finding**: about `example_parent_token`, with an example:\n\n"
    "```markdown\n"
    f"### {_EXAMPLE_TITLE}\n- **Finding**: names `example_inner_token`.\n"
    "```\n\n"
    "### [2026-12-01] After the example\n- **Finding**: about `example_after_token`.\n"
)


@pytest.mark.parametrize("home", ["in-a-home", "in-no-home"])
@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_a_fenced_example_heading_is_a_row_only_when_its_text_landed_nowhere(
    repo: _Repo, tmp_path: Path, form: str, home: str
) -> None:
    """A properly fenced example heading is audited as an entry is and is no entry of the count.
    When the drain promoted its text with its entry, it gets no row and the audit is clean, exit 0:
    a fenced example costs no row once it has a home (the control, green before the round-4 fix
    too, which stops a fix that makes every fenced heading a row). When only its entry was
    promoted, the example is a `[FENCE?]` row naming its line and title, exit 1 (the planted
    positive, red before the round-4 fix: no row and exit 0), though the entry after it landed:
    the example is probed on its own text."""
    snapshot, fenced_text, named, others = _fenced_snapshot(
        repo, tmp_path, form, _EXAMPLE_TEXT
    )
    scanned = others + 2  # the entry that shows the example, and the one after it
    promoted = [
        _FENCE_LANDED.token,
        "example_parent_token",
        "example_after_token",
        _FENCE_BETA.token,
    ]
    if home == "in-a-home":
        promoted.append("example_inner_token")
    for token in promoted:
        _stage(repo, "AGENTS.md", f"A promoted rule names `{token}`.\n")
    done = _run(repo, str(snapshot), repo.base)
    assert _counts(done.stdout) == {
        "entries scanned": scanned,
        "landed (>=1 tok)": scanned,
        "no probe tokens": 0,
        "CANDIDATE LOSS": 0,
    }, done.stdout
    assert _fence_rows(done.stdout) == [], done.stdout
    if home == "in-a-home":
        assert done.returncode == 0, done.stdout + done.stderr
        assert "[FENCE?]" not in done.stdout, done.stdout
    else:
        assert done.returncode == 1, done.stdout + done.stderr
        assert _hidden_rows(done.stdout) == [
            _HiddenRow(_EXAMPLE_TITLE, named, _line_of(fenced_text, _EXAMPLE_TITLE))
        ], done.stdout


# --- each entry is probed on its own text, and every file is read as the lint reads it ---------


def _lint_listing(snapshot: Path) -> list[tuple[str, int, str]]:
    """Each entry the lint lists in a snapshot, as `(file, line, title)`: a directory through the
    lint's own store reader (the snapshot is laid out as the project is), one file through the
    lint's own reading of a file. The audit's count and lines are held to this."""
    if snapshot.is_dir():
        store = checks.read_learnings_store(snapshot)
        assert not store.unreadable, store.unreadable
        texts = list(store.texts)
    else:
        texts = [(str(snapshot), checks.read_text(snapshot))]
    return [
        (where, line, title.strip())
        for where, text in texts
        for line, title in checks.learning_entries(text)
    ]


def _lint_line(path: Path, title: str) -> int:
    """The line of a title's heading in a file, numbered as the lint numbers lines: the file read
    as the lint reads it, split on the newline alone, counted from 1."""
    return checks.newline_lines(checks.read_text(path)).index(f"### {title}") + 1


def _loss_probes(output: str) -> dict[str, list[str]]:
    """Each `[LOSS?]` row's title and the probes the row prints under it."""
    lines = output.splitlines()
    rows: dict[str, list[str]] = {}
    for index, line in enumerate(lines):
        match = re.fullmatch(r"\s*\[LOSS\?\]\s+(.*)", line)
        if match is None:
            continue
        for later in lines[index + 1 : index + 3]:
            probes = re.fullmatch(r"\s+probes\s*:\s*(\[.*\])", later)
            if probes is not None:
                rows[match.group(1).strip()] = cast(
                    list[str], ast.literal_eval(probes.group(1))
                )
                break
    return rows


@dataclass(frozen=True)
class _BorrowCase:
    text: str  # the fenced file's text, which follows a landed legacy entry
    counted: int  # the entries of the text that G-5 counts
    tokens: tuple[str, ...]  # every backticked token of the text
    unpromoted: str  # the one token the drain promoted nowhere
    lost: tuple[str, ...]  # each `[LOSS?]` row's title, probed on `unpromoted` alone
    hidden: tuple[str, ...]  # the title of each hidden heading that landed nowhere


_PAIRED_TOKENS = ("paired_opener_token", "paired_hidden_token", "paired_second_token")
_EXAMPLE_TOKENS = ("example_parent_token", "example_inner_token", "example_after_token")
_BORROW_CASES: dict[str, _BorrowCase] = {
    # The opener's own lesson landed nowhere, and both lessons its fence hides landed.
    "opener-lost": _BorrowCase(
        _PAIRED_TEXT, 1, _PAIRED_TOKENS, "paired_opener_token", (_PAIRED_OPENER,), ()
    ),
    # The opener landed, and one of the lessons its fence hides landed nowhere.
    "hidden-lost": _BorrowCase(
        _PAIRED_TEXT, 1, _PAIRED_TOKENS, "paired_second_token", (), (_PAIRED_SECOND,)
    ),
    # The entry that shows a closed example landed nowhere, and the example's text landed.
    "example-parent-lost": _BorrowCase(
        _EXAMPLE_TEXT,
        2,
        _EXAMPLE_TOKENS,
        "example_parent_token",
        (_EXAMPLE_PARENT,),
        (),
    ),
}


@pytest.mark.parametrize("case", list(_BORROW_CASES))
@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_an_entry_is_probed_on_its_own_text_never_on_a_heading_a_fence_hides(
    repo: _Repo, tmp_path: Path, form: str, case: str
) -> None:
    """Each entry is probed on its own text, from its heading to the next `### [` line, fenced or
    not, as each hidden heading is; G-5's count stays the lint's. An entry that opens a fence (or
    shows a closed example) and landed nowhere is a `[LOSS?]` row probed on its own token alone,
    though the lessons its fence hides landed: exit 1. Red before the fix (`opener-lost`,
    `example-parent-lost`): the entry's probe ran to the next counted heading, took in the hidden
    lessons' tokens and landed on them, so the run exited 0, a clean audit with a lesson lost. The
    `hidden-lost` control, green before the fix too, keeps a lost hidden lesson reported while its
    opener landed."""
    borrow = _BORROW_CASES[case]
    snapshot, fenced_text, named, others = _fenced_snapshot(
        repo, tmp_path, form, borrow.text
    )
    promoted = [
        _FENCE_LANDED.token,
        _FENCE_BETA.token,
        *(token for token in borrow.tokens if token != borrow.unpromoted),
    ]
    for token in promoted:
        _stage(repo, "AGENTS.md", f"A promoted rule names `{token}`.\n")
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    scanned = others + borrow.counted
    assert len(_lint_listing(snapshot)) == scanned
    assert _counts(done.stdout) == {
        "entries scanned": scanned,
        "landed (>=1 tok)": scanned - len(borrow.lost),
        "no probe tokens": 0,
        "CANDIDATE LOSS": len(borrow.lost),
    }, done.stdout
    source = None if form == "one-file" else named
    assert _loss_rows(done.stdout) == [(title, source) for title in borrow.lost], (
        done.stdout
    )
    assert _loss_probes(done.stdout) == {
        title: [borrow.unpromoted] for title in borrow.lost
    }, done.stdout
    assert _hidden_rows(done.stdout) == [
        _HiddenRow(title, named, _line_of(fenced_text, title))
        for title in borrow.hidden
    ], done.stdout
    assert _fence_rows(done.stdout) == [], done.stdout


_BOM_FIRST = _Lesson(
    f"{_STORE}/alpha-task.md", "[2026-12-01] First after the mark", "bom_first_token"
)
_BOM_SECOND = _Lesson(
    f"{_STORE}/alpha-task.md", "[2026-12-01] Second after the mark", "bom_second_token"
)


@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_a_byte_order_mark_never_hides_the_first_entry_of_a_file(
    repo: _Repo, tmp_path: Path, form: str
) -> None:
    """A file a Windows editor saved can start with a byte-order mark, and a store file starts
    with its first entry. The lint reads every learnings file with `utf-8-sig`, so the heading
    after the mark is an entry; the audit counts it as the lint does and audits it, and one that
    landed nowhere is a `[LOSS?]` row, exit 1. Red before the fix: the mark stayed on the first
    line, so that entry was neither counted nor audited, and the run exited 0, a clean audit with
    a lesson lost."""
    text = "\ufeff" + _lesson_text(_BOM_FIRST) + _lesson_text(_BOM_SECOND)
    if form == "one-file":
        snapshot = repo.root / ".ai" / "snapshot.md"
        snapshot.write_bytes(text.encode("utf-8"))
        named, others = None, 0
    else:
        snapshot = tmp_path / "snapshot"
        _write_tree(
            snapshot, {_LEGACY: "# Learnings\n\n" + _lesson_text(_FENCE_LANDED)}
        )
        (snapshot / _STORE).mkdir()
        (snapshot / _BOM_FIRST.path).write_bytes(text.encode("utf-8"))
        named, others = _BOM_FIRST.path, 1
    for token in (_FENCE_LANDED.token, _BOM_SECOND.token):
        _stage(repo, "AGENTS.md", f"A promoted rule names `{token}`.\n")
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 1, done.stdout + done.stderr
    scanned = others + 2
    assert len(_lint_listing(snapshot)) == scanned
    assert _counts(done.stdout) == {
        "entries scanned": scanned,
        "landed (>=1 tok)": scanned - 1,
        "no probe tokens": 0,
        "CANDIDATE LOSS": 1,
    }, done.stdout
    assert _loss_rows(done.stdout) == [(_BOM_FIRST.title, named)], done.stdout


# Each character ends a line for `str.splitlines` and for no reader of the lint, which splits on the
# newline alone (`checks.newline_lines`).
_NOT_NEWLINES = {"form-feed": "\x0c", "line-separator": "\u2028"}
_BREAK_EXAMPLE = "[2026-12-01] An example after the break"


def _not_newline_text(shape: str, character: str) -> tuple[str, tuple[str, ...]]:
    """A fenced file's text that holds `character` inside a line, and the tokens promoted. In
    `shifts-a-line` it sits in an entry's body before a closed example whose text landed nowhere,
    so a reader that breaks there puts the example's heading a line below the lint's. In
    `splits-a-fence-marker` it stands before three backticks inside a line, so a reader that
    breaks there reads a fence marker the lint does not, and the fence it opens hides the next
    entry."""
    if shape == "shifts-a-line":
        return (
            "### [2026-12-01] Says it twice\n"
            f"- **Finding**: about `sep_shift_token`,{character}said twice.\n\n"
            "```markdown\n"
            f"### {_BREAK_EXAMPLE}\n- **Finding**: names `sep_example_token`.\n"
            "```\n\n"
            "### [2026-12-01] After the break\n- **Finding**: about `sep_after_token`.\n"
        ), ("sep_shift_token", "sep_after_token")
    return (
        "### [2026-12-01] Names a fence inline\n"
        f"- **Finding**: about `sep_inline_token`, see{character}```text for the shape.\n\n"
        "### [2026-12-01] After the inline marker\n- **Finding**: about `sep_later_token`.\n"
    ), ("sep_inline_token", "sep_later_token")


@pytest.mark.parametrize("shape", ["shifts-a-line", "splits-a-fence-marker"])
@pytest.mark.parametrize(
    "character", list(_NOT_NEWLINES.values()), ids=list(_NOT_NEWLINES)
)
@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_lines_are_split_on_the_newline_alone_as_the_lint_splits_them(
    repo: _Repo, tmp_path: Path, form: str, character: str, shape: str
) -> None:
    """The audit's count and every row's line are the lint's, which splits on the newline alone.
    A form feed or a Unicode line separator inside a line ends no line: the example after it is a
    `[FENCE?]` row at the lint's line, exit 1, and three backticks after it inside a line are no
    fence marker, so both entries are counted and land, exit 0. Red before the fix: the audit split
    with `str.splitlines`, so the row named the line below the lint's, and the inline backticks
    opened a fence that hid the second entry, one entry counted and a fence that never closes."""
    text, promoted = _not_newline_text(shape, character)
    snapshot, _, named, others = _fenced_snapshot(repo, tmp_path, form, text)
    fenced_file = (
        snapshot if form == "one-file" else snapshot / _STORE / "alpha-task.md"
    )
    for token in (_FENCE_LANDED.token, _FENCE_BETA.token, *promoted):
        _stage(repo, "AGENTS.md", f"A promoted rule names `{token}`.\n")
    done = _run(repo, str(snapshot), repo.base)
    scanned = len(_lint_listing(snapshot))
    assert scanned == others + 2
    assert _counts(done.stdout) == {
        "entries scanned": scanned,
        "landed (>=1 tok)": scanned,
        "no probe tokens": 0,
        "CANDIDATE LOSS": 0,
    }, done.stdout
    assert _fence_rows(done.stdout) == [], done.stdout
    if shape == "shifts-a-line":
        assert done.returncode == 1, done.stdout + done.stderr
        assert _hidden_rows(done.stdout) == [
            _HiddenRow(_BREAK_EXAMPLE, named, _lint_line(fenced_file, _BREAK_EXAMPLE))
        ], done.stdout
    else:
        assert done.returncode == 0, done.stdout + done.stderr
        assert "[FENCE?]" not in done.stdout, done.stdout


_ALL_HIDDEN = (
    "[2026-12-01] Example one inside a closed block",
    "[2026-12-01] Example two inside the same block",
)
# Every `### [` heading of the file sits between fence markers that pair up: one example block its
# author closed, holding two example entries.
_ALL_HIDDEN_TEXT = (
    "Two example entries, shown in one closed block:\n\n```markdown\n"
    f"### {_ALL_HIDDEN[0]}\n- **Finding**: names `all_hidden_one_token`.\n\n"
    f"### {_ALL_HIDDEN[1]}\n- **Finding**: names `all_hidden_two_token`.\n"
    "```\n"
)


@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_a_snapshot_whose_every_heading_a_fence_hides_names_each_before_it_exits_two(
    repo: _Repo, tmp_path: Path, form: str
) -> None:
    """When fence markers that pair up hide every `### [` heading of the snapshot, it holds no
    entry, so nothing is measured and the run exits 2, as #TC-139 (a) asks; before the error it
    names each hidden heading on a `[FENCE?]` row with its file and its own line, so the operator
    is not told the snapshot holds nothing. Red before the fix: only the error line, no heading
    named."""
    if form == "one-file":
        snapshot = repo.root / ".ai" / "snapshot.md"
        text = "# Learnings\n\n" + _ALL_HIDDEN_TEXT
        snapshot.write_text(text, encoding="utf-8")
        named = str(snapshot)
    else:
        snapshot = tmp_path / "snapshot"
        text = _ALL_HIDDEN_TEXT
        _write_tree(
            snapshot,
            {_LEGACY: "# Learnings\n\nNothing yet.\n", f"{_STORE}/alpha-task.md": text},
        )
        named = f"{_STORE}/alpha-task.md"
    done = _run(repo, str(snapshot), repo.base)
    assert done.returncode == 2, done.stdout + done.stderr
    assert _lint_listing(snapshot) == []
    assert "ERROR: no entries found" in done.stdout, done.stdout
    before = done.stdout.split("ERROR: no entries found", 1)[0]
    assert _hidden_rows(before) == [
        _HiddenRow(title, named, _line_of(text, title)) for title in _ALL_HIDDEN
    ], done.stdout
    assert "entries scanned" not in done.stdout, done.stdout
    assert _fence_rows(done.stdout) == [], done.stdout


def _one_file_of(repo: _Repo, restore: str, tmp_path: Path) -> Path:
    """The legacy buffer as committed at the restore point, read through a scratch file."""
    one_file = tmp_path / "pre-drain-snapshot.md"
    one_file.write_text(
        _git(repo.root, "show", f"{restore}:{_LEGACY}") + "\n", encoding="utf-8"
    )
    return one_file


# (id, the restore point's lessons, what the live store holds at the audit, the mode, the exit):
# the restore point holds a store and the drain removed every store file, so only the base ref
# shows it; the restore point holds the buffer alone and a store file is live, under
# --current-contents, which has no ref and reads the live folder; the same with a file where the
# live store folder should be (G-3); and the controls: a buffer-only restore point beside a peer's
# new live store file in the sound scan, and a store folder that holds only its `README.md`,
# committed and live, in either scan, whose one-file snapshots are whole and still audit.
_ONE_FILE_CASES: tuple[tuple[str, tuple[_Lesson, ...], str, str, int], ...] = (
    ("drained-store-sound", _S10, "drained", "sound", 2),
    ("live-store-current-contents", _S10_LEGACY, "peer-file", "current-contents", 2),
    (
        "live-store-is-a-file-current-contents",
        _S10_LEGACY,
        "a-file",
        "current-contents",
        2,
    ),
    ("peer-file-sound-control", _S10_LEGACY, "peer-file", "sound", 1),
    ("readme-only-sound-control", _S10_LEGACY, "readme-only", "sound", 1),
    (
        "readme-only-current-contents-control",
        _S10_LEGACY,
        "readme-only",
        "current-contents",
        1,
    ),
)


@pytest.mark.parametrize(
    ("lessons", "live", "mode", "code"),
    [case[1:] for case in _ONE_FILE_CASES],
    ids=[case[0] for case in _ONE_FILE_CASES],
)
def test_a_one_file_snapshot_in_a_project_with_a_store_exits_two(
    repo: _Repo,
    tmp_path: Path,
    lessons: tuple[_Lesson, ...],
    live: str,
    mode: str,
    code: int,
) -> None:
    """The one-file form reads the legacy buffer alone, so in a project with a store it would leave
    every store entry unaudited and could exit 0. It exits 2 and names the directory form instead.
    The sound scan asks the base ref, the commit before the promotions, which a drain that removed
    every store file cannot hide; --current-contents has no ref and asks the live store folder, and
    a folder it cannot read is never no store. Red before the fix: the first three audited the
    buffer alone and exited 1, saying nothing of the store. The controls stay green: a buffer-only
    restore point is whole in one file whatever a peer adds later, and the store's `README.md` is
    no store file."""
    if live == "readme-only":
        _write_tree(repo.root, {f"{_STORE}/README.md": _README})
        _git(repo.root, "add", _STORE)
        _git(repo.root, "commit", "-q", "-m", "the store's README")
    restore = _commit_store(repo, lessons)
    if live == "drained":
        _drain(repo)
        assert not list((repo.root / _STORE).glob("alpha*.md")), (
            "the drain left a store file"
        )
    elif live == "peer-file":
        _leave_untracked(
            repo, f"{_STORE}/2026-12-02-peer-topic.md", _lesson_text(_S10[3])
        )
    elif live == "a-file":
        _leave_untracked(repo, _STORE, "not a folder\n")
    one_file = _one_file_of(repo, restore, tmp_path)
    before, after = (
        ((), (restore,)) if mode == "sound" else (("--current-contents",), ())
    )
    done = _run(repo, *before, str(one_file), *after)
    assert done.returncode == code, done.stdout + done.stderr
    if code == 2:
        assert "one file" in done.stdout and "directory" in done.stdout, done.stdout
        assert "entries scanned" not in done.stdout, done.stdout
        assert "Traceback" not in done.stderr, done.stderr
    else:
        assert _counts(done.stdout)["entries scanned"] == len(lessons), done.stdout


def test_a_ref_whose_store_cannot_be_listed_exits_two_for_a_one_file_snapshot(
    repo: _Repo, tmp_path: Path
) -> None:
    """The guard's other half: when git can diff against the ref but cannot list the store folder
    in it (a range, `A..B`, which `git diff` takes and `git ls-tree` does not), the one-file form
    cannot be shown to be the whole store, so the run exits 2 rather than audit the buffer alone.
    Red before the fix: the buffer alone was audited, exit 1."""
    restore = _commit_store(repo, _S10_LEGACY)
    one_file = _one_file_of(repo, restore, tmp_path)
    done = _run(repo, str(one_file), f"{restore}..{restore}")
    assert done.returncode == 2, done.stdout + done.stderr
    assert "could not list" in done.stdout, done.stdout
    assert "entries scanned" not in done.stdout, done.stdout


_LINK_LESSONS: tuple[_Lesson, ...] = (
    _Lesson(_LEGACY, "[2026-12-01] Promoted to a real home", "link_real_home_token"),
    _Lesson(
        _LEGACY, "[2026-12-01] Promoted to a linked home", "link_linked_home_token"
    ),
    _Lesson(
        f"{_STORE}/alpha-task.md", "[2026-12-01] Kept in the store", "link_kept_token"
    ),
    _Lesson(
        f"{_STORE}/beta-task.md", "[2026-12-01] Drained from beta", "link_beta_token"
    ),
)


def test_a_file_link_into_the_live_store_or_the_snapshot_lands_nothing(
    repo: _Repo, tmp_path: Path
) -> None:
    """Under --current-contents the scan reads every file the globs match from disk, a link among
    them. A link in a target folder to a file of the live store, or to a file of the directory
    snapshot, holds the entries themselves, so it lands none of them; a link to a real home outside
    the globs still lands its entry, the planted positive that shows the rule refuses the holders
    and not every link. Red before the fix: the holders were compared on the link's own path, so
    both links landed the entries they hold, landed 4."""
    real, linked, kept, drained = _LINK_LESSONS
    snapshot = tmp_path / "snapshot"
    _write_tree(snapshot, _file_texts(_LINK_LESSONS))
    _write_tree(
        repo.root,
        {
            kept.path: _lesson_text(kept),
            "docs/real.md": f"A promoted rule names `{real.token}`.\n",
            "notes/home.md": f"A promoted rule names `{linked.token}`.\n",
        },
    )
    links = {
        "docs/home-link.md": repo.root / "notes" / "home.md",
        "docs/store-link.md": repo.root / kept.path,
        "docs/snapshot-link.md": snapshot / drained.path,
    }
    try:
        for relative, target in links.items():
            (repo.root / relative).symlink_to(target)
    except OSError as error:
        pytest.skip(
            f"no file symlinks here ({type(error).__name__}): counted, never a pass"
        )
    done = _run(repo, "--current-contents", str(snapshot))
    assert done.returncode == 1, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert (counts["entries scanned"], counts["landed (>=1 tok)"]) == (4, 2), (
        done.stdout
    )
    assert _lost_titles(done.stdout) == {kept.title, drained.title}, done.stdout


@pytest.mark.parametrize("form", ["one-file", "directory"])
def test_a_one_file_snapshot_under_current_contents_notes_what_the_live_folder_cannot_show(
    repo: _Repo, tmp_path: Path, form: str
) -> None:
    """--current-contents has no ref, so the one-file guard asks the live store folder, and a drain
    that removed every store file leaves nothing there: the buffer alone is audited, a known limit
    of the unsound scan (the sound scan asks the base ref and exits 2). The run says so on a note,
    and the directory form, which holds the store, prints none. Red before the fix: the one-file
    run audited the 3 buffer entries, exit 1, and said nothing of the store."""
    restore = _commit_store(repo, _S10)
    if form == "one-file":
        snapshot, scanned = _one_file_of(repo, restore, tmp_path), len(_S10_LEGACY)
    else:
        snapshot, scanned = _export_snapshot(repo, restore, tmp_path / "snapshot"), 10
    _drain(repo)
    note = str(getattr(_load(repo.script), "ONE_FILE_CURRENT_CONTENTS_NOTE", ""))
    done = _run(repo, "--current-contents", str(snapshot))
    assert done.returncode == 1, done.stdout + done.stderr
    assert _counts(done.stdout)["entries scanned"] == scanned, done.stdout
    printed = bool(note) and _flat(note) in _flat(done.stdout)
    assert printed == (form == "one-file"), f"note {note!r}:\n{done.stdout}"
