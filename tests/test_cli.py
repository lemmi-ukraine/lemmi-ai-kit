"""CLI surface: exit codes and human-readable output."""

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any, cast

import pytest

from lemmi_ai_kit import checks, cli, publish, scaffold
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root, load_manifest, plugin_root


def test_list_prints_full_catalog(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "commit-message" in out
    assert "analyze-logs" in out
    assert "kit-setup" in out
    # Derived, not literal: the CLI's own count must agree with the manifest it renders.
    expected = len(load_manifest().skills)
    assert f"{expected} skill(s)" in out


def test_scaffold_and_rerun_roundtrip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["scaffold", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "seeded: " in out
    assert (tmp_path / "AGENTS.md").is_file()
    assert not (tmp_path / ".claude").exists()

    # a second run is a no-op, not an error
    assert main(["scaffold", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "seeded: 0" in out


def test_scaffold_rejects_missing_target(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scaffold", "/nonexistent/definitely-not-here"]) == 2
    assert "not a directory" in capsys.readouterr().out


# --- scaffold: an edited hand-off template is kept, and the report says what to do ------
#
# A project writes its hand-offs from its own `.ai/templates/handoff.md`, so a forced
# scaffold keeps an edited copy and writes the kit's current copy beside it. These tests
# read the report a person reads: which files it names, what it tells them to do, and
# whether it promises an overwrite that will not happen.

# Written out by hand: the expectation must not be read back from the code under test.
_HANDOFF = ".ai/templates/handoff.md"
_KIT_NEW = ".ai/templates/handoff.md.kit-new"
_MANAGED = ".ai/tmp/.gitignore"


def _kit_handoff() -> bytes:
    return (assets_root() / "ai" / "templates" / "handoff.md").read_bytes()


def _edited_handoff_project(root: Path, capsys: pytest.CaptureFixture[str]) -> bytes:
    """Scaffold `root`, give its hand-off template a project edit, return the edit."""
    assert main(["scaffold", str(root)]) == 0
    capsys.readouterr()  # drop the first run's report
    edited = _kit_handoff() + b"\n## Our own section\n"
    (root / _HANDOFF).write_bytes(edited)
    return edited


def _after_the_target_line(out: str) -> str:
    """The report without its first line, which prints the target as the caller gave it."""
    return "\n".join(out.splitlines()[1:])


def test_scaffold_force_keeps_an_edited_hand_off_template_and_names_both_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edited = _edited_handoff_project(tmp_path, capsys)

    assert main(["scaffold", str(tmp_path), "--force"]) == 0
    body = _after_the_target_line(capsys.readouterr().out)

    assert (tmp_path / _HANDOFF).read_bytes() == edited
    assert (tmp_path / _KIT_NEW).read_bytes() == _kit_handoff()
    # The project's file is named on its own, not only as the prefix of the kit's copy.
    assert re.search(re.escape(_HANDOFF) + r"(?!\.kit-new)", body), body
    assert _KIT_NEW in body
    for word in ("compare", "merge", "replace"):
        assert word in body.lower(), f"the report does not say to {word}:\n{body}"
    assert "overwritten: 0" in body  # kept is not overwritten
    assert body.isascii(), f"non-ASCII in the report: {body!r}"
    # Paths are relative to the project root: neither the target nor any other absolute
    # path (a drive letter, or a leading slash) may appear in what the report adds.
    assert str(tmp_path) not in body, "the report prints the target's absolute path"
    assert not re.search(r"(?<![\w.])(?:[A-Za-z]:[\\/]|/)", body), (
        f"the report prints an absolute path:\n{body}"
    )


def test_scaffold_force_prints_no_hand_off_block_for_a_copy_that_matches_the_kit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["scaffold", str(tmp_path)]) == 0
    capsys.readouterr()

    assert main(["scaffold", str(tmp_path), "--force"]) == 0
    out = capsys.readouterr().out

    assert ".kit-new" not in out
    assert not (tmp_path / _KIT_NEW).exists()


def test_scaffold_without_force_does_not_promise_an_overwrite_of_the_hand_off_template(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edited = _edited_handoff_project(tmp_path, capsys)
    # A plain managed file edited too: the near miss, which keeps today's wording.
    managed = tmp_path / _MANAGED
    managed.write_bytes(managed.read_bytes() + b"locally edited\n")

    assert main(["scaffold", str(tmp_path)]) == 0
    body = _after_the_target_line(capsys.readouterr().out)

    assert (tmp_path / _HANDOFF).read_bytes() == edited
    assert not (tmp_path / _KIT_NEW).exists()
    blocks = body.split("\n\n")
    plain = [b for b in blocks if "locally modified managed file" in b]
    assert len(plain) == 1, body
    assert _MANAGED in plain[0] and _HANDOFF not in plain[0], plain[0]
    assert "use --force to overwrite" in plain[0]
    own = [b for b in blocks if _HANDOFF in b]
    assert len(own) == 1, body
    for option in ("--force", ".kit-new", "--reseed"):
        assert option in own[0], (
            f"the hand-off block does not mention {option}:\n{own[0]}"
        )


def test_scaffold_reseed_overwrites_an_edited_hand_off_template(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edited_handoff_project(tmp_path, capsys)

    assert main(["scaffold", str(tmp_path), "--reseed"]) == 0
    out = capsys.readouterr().out

    assert "overwritten: 1" in out
    assert (tmp_path / _HANDOFF).read_bytes() == _kit_handoff()
    assert not (tmp_path / _KIT_NEW).exists()


def test_scaffold_dry_run_with_force_names_both_files_and_writes_neither(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edited = _edited_handoff_project(tmp_path, capsys)

    assert main(["scaffold", str(tmp_path), "--force", "--dry-run"]) == 0
    out = capsys.readouterr().out

    assert out.startswith("[dry-run] ")
    assert _KIT_NEW in out
    assert (tmp_path / _HANDOFF).read_bytes() == edited
    assert not (tmp_path / _KIT_NEW).exists()


def test_a_kit_new_file_with_other_text_is_named_before_it_is_replaced(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Somebody merged in the `.kit-new` file, which the next forced run writes again. One that
    holds the kit's text, or differs in CRLF alone, is not named."""
    _edited_handoff_project(tmp_path, capsys)
    kit_new = tmp_path / _KIT_NEW
    named = (
        "replacing 1 .kit-new file(s) that differ from the kit's text (an older kit copy, or "
        f"one that somebody changed):\n  - {_KIT_NEW}\n"
    )

    assert main(["scaffold", str(tmp_path), "--force"]) == 0
    out = capsys.readouterr().out
    assert "replacing" not in out
    assert "not into the .kit-new file: the next --force writes that one again" in out

    kit_new.write_bytes(_kit_handoff().replace(b"\n", b"\r\n"))
    assert main(["scaffold", str(tmp_path), "--force", "--dry-run"]) == 0
    assert "replacing" not in capsys.readouterr().out

    notes = _kit_handoff() + b"half a merge\n"
    kit_new.write_bytes(notes)
    assert main(["scaffold", str(tmp_path)]) == 0  # writes none, so replaces none
    assert "replacing" not in capsys.readouterr().out
    assert main(["scaffold", str(tmp_path), "--force", "--dry-run"]) == 0
    assert "[dry-run] " + named in capsys.readouterr().out
    assert kit_new.read_bytes() == notes

    class Seen(io.StringIO):
        """What the file held at the moment its name was printed."""

        held: bytes = b""

        def write(self, text: str, /) -> int:
            if "replacing 1" in text:
                self.held = kit_new.read_bytes()
            return super().write(text)

    with contextlib.redirect_stdout(Seen()) as seen:
        assert main(["scaffold", str(tmp_path), "--force"]) == 0
    assert named in seen.getvalue() and seen.held == notes
    assert kit_new.read_bytes() == _kit_handoff()


# --- audit-skills: the gate must never pass by scanning nothing --------------------
#
# This repo has no `.claude/skills/`, so `audit-skills --fail-on major` used to print
# "nothing to audit" and exit 0 -- a gate that cannot fail, which is worse than no gate
# because it gets trusted. The tests below pin both directions of the fallback, and
# that a gate which found no skill to audit exits 2 (could not measure), never 0,
# unless a finding at the threshold already exits 1.

_REPO_ROOT = Path(__file__).resolve().parents[1]
_NOTHING_TO_AUDIT = "nothing to audit"


def test_audit_skills_falls_back_to_the_bundled_fleet(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """With no .claude/skills/, auditing this repo must still scan the shipped fleet."""
    exit_code = main(["audit-skills", "--project", str(_REPO_ROOT)])
    out = capsys.readouterr().out

    assert _NOTHING_TO_AUDIT not in out, (
        "the audit scanned nothing, so --fail-on cannot fail:\n" + out
    )
    # Derived, not literal: adding or dropping a skill must not need an edit here.
    manifest = load_manifest()
    for pack in ("core", "python"):
        expected = sum(1 for entry in manifest.skills if entry.pack == pack)
        assert f"{expected} skills;" in out
    assert exit_code == 0


def test_audit_skills_does_not_hijack_an_adopter_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An adopter with only plugin skills keeps the note -- we must not audit OUR fleet."""
    exit_code = main(["audit-skills", "--project", str(tmp_path)])
    out = capsys.readouterr().out

    assert _NOTHING_TO_AUDIT in out
    # The fleet's own INFO line would appear if we had silently changed target.
    assert "skills; description+when_to_use" not in out
    assert exit_code == 0


def test_audit_skills_without_the_fallback_would_scan_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The regression this guards: disable the fallback and the gate scans nothing,
    which must read as could not measure (exit 2), never as a clean audit."""

    def no_bundled_tree(_root: Path) -> tuple[Path, ...]:
        return ()

    monkeypatch.setattr(cli, "_bundled_skills_dirs", no_bundled_tree)

    exit_code = main(
        ["audit-skills", "--project", str(_REPO_ROOT), "--fail-on", "major"]
    )
    out = capsys.readouterr().out

    assert _NOTHING_TO_AUDIT in out
    assert exit_code == 2, "a gate that scanned nothing must exit 2, never 0"


def test_audit_skills_prints_each_page_size_and_never_gates_on_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The size line is information: under the strictest --fail-on a clean skill still
    exits 0 with no finding counted."""
    text = "---\nname: tidy\ndescription: x\nmetadata:\n  type: task\n---\n"
    page = tmp_path / ".claude" / "skills" / "tidy" / "SKILL.md"
    page.parent.mkdir(parents=True)
    page.write_bytes(text.encode("utf-8"))

    exit_code = main(["audit-skills", "--project", str(tmp_path), "--fail-on", "minor"])
    out = capsys.readouterr().out

    assert f"  - tidy: SKILL.md: 6 lines by wc -l, {len(text)} characters" in out
    assert "\n0 finding(s)." in out
    assert exit_code == 0


def test_audit_skills_gate_exits_2_only_when_it_found_no_skill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Under --fail-on, an empty .claude/skills/ exits 2: the gate measured nothing. The
    controls: without --fail-on the same run is report-only and exits 0, and one planted
    skill folder (without its SKILL.md, a BLOCKER finding) makes the gate measure again."""
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    report_only = ["audit-skills", "--project", str(tmp_path)]
    gate = [*report_only, "--fail-on", "major"]

    assert main(report_only) == 0
    capsys.readouterr()

    assert main(gate) == 2
    assert "exit 2 (--fail-on major)" in capsys.readouterr().out

    (skills / "planted").mkdir()
    assert main(gate) == 1


def test_audit_skills_gate_exits_1_on_a_finding_with_no_skill_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A finding at the threshold exits 1 before an empty scan can exit 2. The plant: an
    empty .claude/skills/ and a CLAUDE.md index listing a skill that is neither on disk
    nor shipped, a ghost listing (MAJOR) the registration check measures with no skill
    folder present. The control: under --fail-on blocker that MAJOR is below the
    threshold, no skill folder was found, and the run exits 2."""
    ghost = "ghost-skill-never-written"
    shipped = checks.shipped_skill_names()
    assert shipped is not None, "the bundled catalog must be readable to plant a ghost"
    assert ghost not in shipped
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text(
        f"# CLAUDE.md\n\n## Skills\n\n- `{ghost}` -- listed, never written\n",
        encoding="utf-8",
    )
    planted = checks.audit_skills(skills, claude_md=claude_md, shipped=shipped)
    counted = [
        (finding.severity, finding.skill)
        for finding in planted
        if finding.severity not in ("NOTE", "INFO")
    ]
    assert counted == [("MAJOR", ghost)], "the plant must be one MAJOR and no more"
    gate = ["audit-skills", "--project", str(tmp_path), "--fail-on"]

    assert main([*gate, "major"]) == 1
    assert "exit 1 (--fail-on major)" in capsys.readouterr().out

    assert main([*gate, "blocker"]) == 2
    assert "exit 2 (--fail-on blocker)" in capsys.readouterr().out


def test_audit_skills_gate_exits_2_on_a_ghost_listing_with_no_skills_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no .claude/skills/ directory the registration check does not run, so a ghost
    listing goes unmeasured and the gate exits 2: it could not measure the fleet. The
    plant: a CLAUDE.md index listing a skill that is neither on disk nor shipped, and no
    skill folder. The control: the same project with an EMPTY .claude/skills/ measures
    the listing as a MAJOR and exits 1, which shows the plant can fire. A missing folder
    that started exiting 1 (the check running with nothing to scan) fails this test."""
    ghost = "ghost-skill-never-written"
    shipped = checks.shipped_skill_names()
    assert shipped is not None, "the bundled catalog must be readable to plant a ghost"
    assert ghost not in shipped
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text(
        f"# CLAUDE.md\n\n## Skills\n\n- `{ghost}` -- listed, never written\n",
        encoding="utf-8",
    )
    skills = tmp_path / ".claude" / "skills"
    assert not skills.exists()
    gate = ["audit-skills", "--project", str(tmp_path), "--fail-on", "major"]

    assert main(gate) == 2
    out = capsys.readouterr().out
    assert "exit 2 (--fail-on major)" in out
    assert ghost not in out, "a missing skill folder must not report the ghost listing"

    skills.mkdir(parents=True)
    assert main(gate) == 1
    out = capsys.readouterr().out
    assert "exit 1 (--fail-on major)" in out
    assert ghost in out, "the control must report the ghost listing the plant carries"


def test_an_installed_core_does_not_call_another_packs_listed_skill_a_ghost(
    tmp_path: Path,
) -> None:
    """The native cache keeps each pack in its own folder, so an installed Core never sees
    the others, installed or not. The project's index lists the whole catalog, as a seed made
    from a clone does, plus its own skill. Run from a copy of Core alone, the audit names
    every other pack's skill in one NOTE, which is no finding and does not fail the gate. The
    plants stay ghosts: a name that exists nowhere, a renamed skill's old name and a retired
    skill, both written into the copy's catalog because the shipped one holds neither."""
    core = tmp_path / "install" / "core"
    for part in (".claude-plugin", "skills", "src"):
        shutil.copytree(
            _REPO_ROOT / "plugins" / "core" / part,
            core / part,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    catalog = core / "src" / "lemmi_ai_kit" / "assets" / "manifest.toml"
    renamed, count = re.subn(
        r'(name = "orchestrate"\nid = "[^"]+"\naliases = )\[\]',
        r'\1["old-orchestrate"]',
        catalog.read_text(encoding="utf-8"),
    )
    assert count == 1, "the alias must be planted once"
    retired = (
        '\n[[retired]]\nid = "LAK-S999"\nname = "retired-skill"\nkind = "skill"\n'
        'retired = "2026-01-01"\n'
    )
    catalog.write_text(renamed + retired, encoding="utf-8")
    project = tmp_path / "project"
    skill = project / ".claude" / "skills" / "own-skill" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        "---\nname: own-skill\ndescription: x\nmetadata:\n  type: task\n---\n",
        encoding="utf-8",
    )
    index = scaffold.render_skills_index(load_manifest()) + "\n- own-skill\n"
    claude_md = project / "CLAUDE.md"

    def gate() -> tuple[int, str]:
        done = subprocess.run(
            [sys.executable, "-B", "-m", "lemmi_ai_kit", "audit-skills"]
            + ["--project", str(project), "--fail-on", "major"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONPATH": str(core / "src")},
        )
        return done.returncode, done.stdout + done.stderr

    planted = ["ghost-never-written", "old-orchestrate", "retired-skill"]
    lines = "".join(f"- {name}\n" for name in [*planted, "/acme-tools:retired-skill"])
    claude_md.write_text(index + lines, encoding="utf-8")
    code, out = gate()
    ghosts = re.findall(r"^  - (\S+): .*ghost listing", out, re.MULTILINE)
    assert (code, ghosts) == (1, planted), out

    claude_md.write_text(index, encoding="utf-8")
    code, out = gate()
    assert code == 0 and "\n0 finding(s)." in out, out
    others = sorted(s.name for s in load_manifest().skills if s.pack != "core")
    assert others, "the catalog must hold another pack's skill to plant one"
    notes = [line for line in out.splitlines() if "does not hold" in line]
    assert len(notes) == 1, out
    assert notes[0].rpartition(": ")[2].split(", ") == others


def test_audit_skills_counts_the_folders_the_audit_walks(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The gate's count of skill folders and the audit's walk are one function, so a
    folder the audit skips is never counted as scanned. The control: a lone `.hidden/`
    folder is a skill with no SKILL.md, a BLOCKER, and exits 1. Then the walk skips dot
    folders, as a later audit rule might: nothing is audited, so nothing may be counted,
    and the run exits 2. Two walks would count the folder the audit never read and exit
    0 on an audit of nothing."""
    (tmp_path / ".claude" / "skills" / ".hidden").mkdir(parents=True)
    gate = ["audit-skills", "--project", str(tmp_path), "--fail-on", "major"]

    assert main(gate) == 1
    capsys.readouterr()

    walk = checks.skill_folders

    def skip_dot_folders(skills_dir: Path) -> list[Path]:
        return [
            folder for folder in walk(skills_dir) if not folder.name.startswith(".")
        ]

    # Replaced to prove the guard bites: a folder the walk skips must be skipped by
    # the audit and by the count alike.
    monkeypatch.setattr(checks, "skill_folders", skip_dot_folders)
    assert main(gate) == 2
    assert "exit 2 (--fail-on major)" in capsys.readouterr().out


def test_an_unexpected_exception_exits_2_never_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A crash is could not measure (exit 2), never findings (exit 1). The control: the same
    command exits 0 before the plant."""
    assert main(["list"]) == 0
    capsys.readouterr()

    def crash() -> int:
        raise RuntimeError("planted crash")

    # Replaces code, to prove the guard bites: no input makes a kit command crash on purpose.
    monkeypatch.setattr(cli, "_cmd_list", crash)
    assert main(["list"]) == 2
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        "error: could not measure: unexpected RuntimeError, traceback on stderr"
    ]
    assert "RuntimeError: planted crash" in captured.err


def test_an_exit_or_an_interrupt_still_passes_through_main(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only an Exception is could not measure: a SystemExit keeps its own code and an
    interrupt still interrupts, as they did before the crash handler."""

    def exits() -> int:
        raise SystemExit(3)

    def interrupted() -> int:
        raise KeyboardInterrupt

    # Replaces code, to prove the guard bites only on an Exception: no input makes a kit
    # command exit or be interrupted on purpose.
    monkeypatch.setattr(cli, "_cmd_list", exits)
    with pytest.raises(SystemExit) as raised:
        main(["list"])
    assert raised.value.code == 3
    monkeypatch.setattr(cli, "_cmd_list", interrupted)
    with pytest.raises(KeyboardInterrupt):
        main(["list"])


@pytest.mark.parametrize("host", ["codex", "claude", None])
def test_audit_registration_uses_native_manifests_or_project_index(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], host: str | None
) -> None:
    """Optional plugins need no Core-index entry; local skills still need one."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "CLAUDE.md").write_text(
        "# Project\n\n## Skills\n- /lemmi-ai-kit-core:commit-message\n",
        encoding="utf-8",
    )
    plugin_root = tmp_path / "installed-research" if host else project / ".claude"
    skills_dir = plugin_root / "skills"
    shutil.copytree(_REPO_ROOT / "plugins/research/skills", skills_dir)
    if host:
        manifest = plugin_root / f".{host}-plugin/plugin.json"
        manifest.parent.mkdir()
        shutil.copy2(
            _REPO_ROOT / f"plugins/research/.{host}-plugin/plugin.json", manifest
        )

    arguments = [
        "audit-skills",
        "--project",
        str(project),
        "--skills-dir",
        str(skills_dir),
        "--fail-on",
        "major",
    ]
    assert main(arguments) == (0 if host else 1)
    output = capsys.readouterr().out
    assert "3 skills;" in output
    assert ("registration drift" in output) is (host is None)

    # Native registration must not disable the actual payload audit.
    invalid = skills_dir / "invalid"
    invalid.mkdir()
    (invalid / "SKILL.md").write_text("# No frontmatter\n", encoding="utf-8")
    assert main(arguments) == 1
    assert "frontmatter" in capsys.readouterr().out


# --- `new-pack` -----------------------------------------------------------------------
#
# The acceptance test for D15 is a ROUND TRIP: generate a pack, then hold it to the same
# contract `tests/test_plugin.py` applies to `core` and `python`. Those assertions are
# restated here rather than imported, because that module reads a module-level
# `_REPO_ROOT` and cannot be pointed at a generated tree -- so each block below cites the
# test it mirrors, and the citation is what keeps the two from drifting apart silently.
#
# Every fixture copies the REAL `plugins/_template`, never a hand-written stand-in. A
# fixture template would let the shipped one rot while these stayed green, which is the
# failure this file exists to prevent, not to have.

_TEMPLATE = _REPO_ROOT / cli.PACK_TEMPLATE
_PLUGIN_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")


def _fixture_checkout(root: Path) -> Path:
    """A throwaway checkout holding exactly what `new-pack` reads."""
    shutil.copytree(_TEMPLATE, root / cli.PACK_TEMPLATE)
    shutil.copy2(_REPO_ROOT / "pyproject.toml", root / "pyproject.toml")
    for relative in publish.MARKETPLACE_MANIFESTS:
        source = _REPO_ROOT / relative
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    return root


def _json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _project(repo: Path) -> dict[str, Any]:
    text = (repo / "pyproject.toml").read_text(encoding="utf-8")
    return cast(dict[str, Any], tomllib.loads(text)["project"])


def test_new_pack_round_trip_produces_a_pack_the_plugin_contract_accepts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The discriminator for this command: does what it writes pass the pack contract?"""
    repo = _fixture_checkout(tmp_path)
    assert (
        main(["new-pack", "demo", "--skill", "demo-conventions", "--repo", str(repo)])
        == 0
    )
    capsys.readouterr()

    pack_root = repo / "plugins" / "demo"
    claude = _json(pack_root / ".claude-plugin" / "plugin.json")
    codex = _json(pack_root / ".codex-plugin" / "plugin.json")
    project = _project(repo)

    # test_plugin.py::_assert_plugin_identity, plus the license claim that
    # test_license.py::test_every_license_declaration_matches_the_license_file makes.
    for host, data in (("claude", claude), ("codex", codex)):
        assert data["name"] == "lemmi-ai-kit-demo", host
        assert _PLUGIN_NAME_RE.fullmatch(cast(str, data["name"])), host
        assert data["version"] == project["version"], host
        assert data["repository"] == project["urls"]["Repository"], host
        assert data["license"] == project["license"], host

    # test_plugin.py::test_claude_and_codex_pack_manifests_share_identity_and_skills
    assert claude["name"] == codex["name"]
    assert claude["version"] == codex["version"]
    assert claude["repository"] == codex["repository"]
    assert cast(list[str], claude["skills"]) == [codex["skills"]]

    # test_plugin.py::_assert_skills_path_resolves
    for rel in cast(list[str], claude["skills"]):
        assert rel.startswith("./")
        assert ".." not in rel
        skills = pack_root / rel
        assert skills.is_dir(), f"plugin skills path missing: {rel}"
        assert (skills / "demo-conventions").is_dir()

    # test_plugin.py::test_pack_plugin_json_paths_resolve, the Codex half
    interface = cast(dict[str, Any], codex["interface"])
    assert interface["displayName"]
    assert interface["category"]

    # test_assets.py::test_every_skill_has_valid_frontmatter
    text = (pack_root / "skills" / "demo-conventions" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    block = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    assert block, "generated SKILL.md has no frontmatter"
    assert re.search(r"^name:\s*demo-conventions\s*$", block.group(1), re.MULTILINE)
    assert re.search(r"^description:", block.group(1), re.MULTILINE)

    # Nothing unsubstituted anywhere in the tree. A literal `{{KEY}}` in a plugin.json
    # is what a marketplace would render, and no other assertion here would see it.
    for path in sorted(p for p in pack_root.rglob("*") if p.is_file()):
        assert "{{" not in path.read_text(encoding="utf-8"), (
            f"{path.relative_to(pack_root).as_posix()} still holds a placeholder"
        )


def test_the_generated_pack_passes_the_audit_that_gates_this_repo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`audit-skills --fail-on major` runs over every pack, so a template that seeds a
    finding would break the gate for whoever authors from it -- one commit later, in
    somebody else's diff."""
    repo = _fixture_checkout(tmp_path)
    assert main(["new-pack", "demo", "--repo", str(repo)]) == 0
    capsys.readouterr()

    findings = checks.audit_skills(repo / "plugins" / "demo" / "skills")
    blocking = [f for f in findings if f.severity in ("BLOCKER", "MAJOR")]
    assert not blocking, "generated pack fails the fleet audit:\n" + "\n".join(
        f"  {f.severity} {f.skill}: {f.message}" for f in blocking
    )


def test_new_pack_can_credit_an_author_who_is_not_this_repo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CONTRIBUTING.md makes `author` a provenance label, not metadata: a pack this
    repo's owner did not write must carry its own author in BOTH manifests. Derived
    defaults would quietly claim otherwise on the path of least resistance."""
    repo = _fixture_checkout(tmp_path)
    assert (
        main(
            [
                "new-pack",
                "demo",
                "--repo",
                str(repo),
                "--plugin-name",
                "someone-else-demo",
                "--author",
                "someone-else",
                "--author-url",
                "https://example.invalid/someone-else",
            ]
        )
        == 0
    )
    capsys.readouterr()

    pack_root = repo / "plugins" / "demo"
    project = _project(repo)
    for host in (".claude-plugin", ".codex-plugin"):
        data = _json(pack_root / host / "plugin.json")
        assert data["name"] == "someone-else-demo"
        author = cast(dict[str, Any], data["author"])
        assert author["name"] == "someone-else"
        assert author["url"] == "https://example.invalid/someone-else"
        # ...while the claims the suite derives are still derived.
        assert data["version"] == project["version"]
        assert data["license"] == project["license"]


def test_new_pack_defaults_the_author_to_this_package(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _fixture_checkout(tmp_path)
    assert main(["new-pack", "demo", "--repo", str(repo)]) == 0
    capsys.readouterr()

    expected = cast(list[dict[str, str]], _project(repo)["authors"])[0]["name"]
    data = _json(repo / "plugins" / "demo" / ".claude-plugin" / "plugin.json")
    assert cast(dict[str, Any], data["author"])["name"] == expected


def test_new_pack_names_every_registration_chokepoint(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command registers nothing, so the checklist IS the deliverable.

    Both marketplace paths are asserted from `publish.MARKETPLACE_MANIFESTS` rather than
    written out: a manifest added there must appear in this output without anyone
    remembering to edit the checklist.
    """
    repo = _fixture_checkout(tmp_path)
    assert main(["new-pack", "demo", "--repo", str(repo)]) == 0
    out = capsys.readouterr().out

    for relative in publish.MARKETPLACE_MANIFESTS:
        assert relative in out
    assert "manifest.py" in out
    assert "manifest.toml" in out
    assert "docs/upstream-sync.toml" in out
    assert "README.md" in out
    assert "tests/test_upstream_sync.py" in out
    assert "tests/test_plugin.py" in out
    assert "docs/authoring-a-pack.md" in out

    # ...and it must not have edited any of them.
    for relative in publish.MARKETPLACE_MANIFESTS:
        assert (repo / relative).read_bytes() == (_REPO_ROOT / relative).read_bytes()


# A repository path a step names: under `tests/`, `docs/` or `plugins/`, ending in a file
# suffix the kit's registration files use.
_STEP_PATH_RE = re.compile(r"(?:tests|docs|plugins)/[\w./-]+\.(?:py|toml|json|md)")
# A test function, not a test file: `tests/test_x.py` and a bare `test_x.py` are paths.
_STEP_TEST_RE = re.compile(r"(?<![/\w])test_\w+\b(?!\.py)")


def test_the_registration_steps_name_files_and_tests_that_exist() -> None:
    """Every file a step sends the author to, and every test it names, is really there.

    Run on this repository with a pack that does not exist, so it writes nothing and runs
    no command: `_registration_steps` only builds the list. Three claims the printed text
    makes and a rename would break silently: each path outside the new pack resolves to a
    file, each test function a step names is defined in the file named beside it, and the
    list reaches Core's two manifests, which the registration changes the payload of. It
    resolves paths and symbols and pins no wording.
    """
    pack = "zz-probe"
    assert not (_REPO_ROOT / "plugins" / pack).exists(), "the probe pack must not exist"
    steps = cli._registration_steps(  # pyright: ignore[reportPrivateUsage]
        _REPO_ROOT, pack, f"lemmi-ai-kit-{pack}"
    )

    paths: set[str] = set()
    named_tests: list[tuple[str, list[str]]] = []  # (function, the .py files beside it)
    for where, what in steps:
        beside = [part.strip() for part in where.split(" and ")]
        paths.update(beside)
        paths.update(_STEP_PATH_RE.findall(what))
        python_files = [path for path in beside if path.endswith(".py")]
        named_tests += [
            (function, python_files) for function in _STEP_TEST_RE.findall(what)
        ]

    outside = sorted(path for path in paths if not path.startswith(f"plugins/{pack}/"))
    assert outside, "no step names a path outside the new pack, so nothing was resolved"
    missing = [path for path in outside if not (_REPO_ROOT / path).is_file()]
    assert not missing, f"steps name files that are not in the repository: {missing}"

    assert named_tests, "no step names a test function, so no symbol was resolved"
    for function, python_files in named_tests:
        assert any(
            f"def {function}(" in (_REPO_ROOT / path).read_text(encoding="utf-8")
            for path in python_files
        ), f"{function} is not defined in the file named beside it: {python_files}"

    core = plugin_root("core").resolve().relative_to(_REPO_ROOT).as_posix()
    for host in (".claude-plugin", ".codex-plugin"):
        assert f"{core}/{host}/plugin.json" in paths, (
            f"no step names Core's {host}/plugin.json, so the restamp is missing"
        )


def test_new_pack_writes_the_packs_readme(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The suite requires a README in every pack, so the command writes one.

    The template's own README documents the template and is never copied; the pack's comes
    from a second template file under another name. The dry run lists it, the written file
    holds the pack's own display name with no placeholder left, and it is not a copy of the
    template's README.
    """
    repo = _fixture_checkout(tmp_path)
    arguments = ["new-pack", "demo", "--repo", str(repo)]
    assert main([*arguments, "--dry-run"]) == 0
    assert "plugins/demo/README.md" in capsys.readouterr().out
    assert not (repo / "plugins" / "demo").exists()

    assert main([*arguments, "--display-name", "Demo Pack Probe"]) == 0
    capsys.readouterr()

    readme = repo / "plugins" / "demo" / "README.md"
    assert readme.is_file(), "new-pack wrote no README for the pack"
    text = readme.read_text(encoding="utf-8")
    assert "{{" not in text
    assert "Demo Pack Probe" in text
    assert text != (_TEMPLATE / "README.md").read_text(encoding="utf-8")


def test_new_pack_dry_run_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _fixture_checkout(tmp_path)
    assert main(["new-pack", "demo", "--repo", str(repo), "--dry-run"]) == 0
    out = capsys.readouterr().out

    assert "[dry-run]" in out
    assert "plugins/demo/.claude-plugin/plugin.json" in out
    assert not (repo / "plugins" / "demo").exists()


def test_new_pack_refuses_to_write_over_an_existing_pack(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _fixture_checkout(tmp_path)
    (repo / "plugins" / "demo" / "skills").mkdir(parents=True)
    marker = repo / "plugins" / "demo" / "skills" / "keep-me.md"
    marker.write_text("mine\n", encoding="utf-8")

    assert main(["new-pack", "demo", "--repo", str(repo)]) == 2
    assert "already exists" in capsys.readouterr().out
    assert marker.read_text(encoding="utf-8") == "mine\n"


# The tail is parametrized rather than the whole argv, because `--repo` has to come
# BEFORE the `--` that lets a leading-hyphen name reach the validator at all. Passed the
# other way round argparse claims it as an option and the case never reaches the code
# under test -- which is how it first passed for the wrong reason.
@pytest.mark.parametrize(
    "tail",
    [
        ["Demo"],
        ["demo_pack"],
        ["demo.pack"],
        ["--", "-demo"],
        ["demo", "--skill", "Demo_Skill"],
        ["demo", "--plugin-name", "Lemmi_Demo"],
    ],
    ids=["uppercase", "underscore", "dot", "leading-hyphen", "skill", "plugin-name"],
)
def test_new_pack_rejects_names_the_suite_would_reject_later(
    tail: list[str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refused at the argument, not at test time: the later failure names the generated
    manifest, which is two steps from the typo that caused it."""
    repo = _fixture_checkout(tmp_path)
    assert main(["new-pack", "--repo", str(repo), *tail]) == 2
    assert "must match" in capsys.readouterr().out
    # The template is the only thing that was ever under `plugins/` here, so anything
    # else means the refusal came after a write rather than before one.
    assert [p.name for p in (repo / "plugins").iterdir()] == ["_template"]


def test_new_pack_needs_a_checkout_with_the_template(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An adopter's project is not a place this command can work, and must say so."""
    assert main(["new-pack", "demo", "--repo", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert cli.PACK_TEMPLATE in out
    assert "checkout of the kit" in out


def test_the_placeholder_guard_refuses_an_unfilled_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Positive control: a guard nobody has watched refuse is an assumption.

    Also pins render-before-write. The refusal must leave NO pack on disk -- a
    half-written one is worse than none, because the retry then trips the
    already-exists refusal and the author is stuck between two errors.
    """
    repo = _fixture_checkout(tmp_path)
    skill_md = (
        repo
        / cli.PACK_TEMPLATE
        / "skills"
        / cli._TEMPLATE_SKILL_DIR  # pyright: ignore[reportPrivateUsage]
        / "SKILL.md"
    )
    skill_md.write_text(
        skill_md.read_text(encoding="utf-8") + "\n{{NOT_A_REAL_KEY}}\n",
        encoding="utf-8",
    )

    assert main(["new-pack", "demo", "--repo", str(repo)]) == 2
    out = capsys.readouterr().out
    assert "NOT_A_REAL_KEY" in out
    assert not (repo / "plugins" / "demo").exists(), (
        "the refusal left a partial pack behind"
    )


def test_a_template_that_cannot_produce_a_valid_pack_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Positive control for the template guard: break the skeleton, not the argument.

    Without this the same breakage surfaces as a `test_plugin.py` failure naming the
    generated manifest -- which is the wrong file, in the wrong pack, one commit later.
    """
    repo = _fixture_checkout(tmp_path)
    (repo / cli.PACK_TEMPLATE / ".codex-plugin" / "plugin.json").unlink()

    assert main(["new-pack", "demo", "--repo", str(repo)]) == 2
    out = capsys.readouterr().out
    assert ".codex-plugin/plugin.json" in out
    assert not (repo / "plugins" / "demo").exists()


def test_the_shipped_template_is_the_one_the_round_trip_exercises() -> None:
    """Guard the guard: every fixture above copies `_TEMPLATE`, so if that path stopped
    resolving the copies would be empty and each round trip would pass vacuously."""
    assert _TEMPLATE.is_dir(), f"{cli.PACK_TEMPLATE} is missing"
    files = sorted(
        p.relative_to(_TEMPLATE).as_posix() for p in _TEMPLATE.rglob("*") if p.is_file()
    )
    assert ".claude-plugin/plugin.json" in files
    assert ".codex-plugin/plugin.json" in files
    assert f"skills/{cli._TEMPLATE_SKILL_DIR}/SKILL.md" in files  # pyright: ignore[reportPrivateUsage]


def test_the_template_is_invisible_to_every_pack_enumeration() -> None:
    """The trap this layout was chosen to avoid: `load_manifest()` raises on a skill
    directory under a pack with no manifest entry, and the template ships one. It is
    safe only because every enumeration iterates the `PACKS` literal rather than globbing
    `plugins/*` -- an invariant with no other test, and one a single `glob` would end."""
    from lemmi_ai_kit.manifest import PACKS, available_packs, shipped_skill_dirs

    assert "_template" not in PACKS
    assert "_template" not in available_packs()
    shipped = shipped_skill_dirs()
    assert cli._TEMPLATE_SKILL_DIR not in shipped  # pyright: ignore[reportPrivateUsage]
    assert not any("_template" in path.parts for path in shipped.values())
    # And the manifest still loads, which is the assertion that would have gone red.
    assert load_manifest().skills


# --- an option given twice, and a scaffold target in a .ai folder ------------------------------
# cli-repeated-option-refusal. argparse keeps the last value of a repeated option and drops the
# first without a word. The options are derived from the parser, so one added later is covered
# by existing, not by someone remembering.

_DATE = "2027-01-04"  # taken by every option with no choices; `usage sweep --since` reads a date


def _commands(
    parser: argparse.ArgumentParser, words: tuple[str, ...] = ()
) -> list[tuple[tuple[str, ...], argparse.ArgumentParser]]:
    """Each subcommand's parser with the words that name it, the nested `usage` ones included."""
    found: list[tuple[tuple[str, ...], argparse.ArgumentParser]] = []
    for action in parser._actions:  # pyright: ignore[reportPrivateUsage]
        if not isinstance(action, argparse._SubParsersAction):  # pyright: ignore[reportPrivateUsage]
            continue
        children = cast("dict[str, argparse.ArgumentParser]", action.choices)
        for name, child in children.items():
            found.append(((*words, name), child))
            found.extend(_commands(child, (*words, name)))
    return found


def _single_value_options() -> list[tuple[tuple[str, ...], argparse.Action]]:
    """Each option that stores one value: `nargs` unset, and not an option meant to repeat
    (`action="append"`). A flag takes no value (`nargs` 0)."""
    found: list[tuple[tuple[str, ...], argparse.Action]] = []
    for words, command in _commands(cli._build_parser()):  # pyright: ignore[reportPrivateUsage]
        for action in command._actions:  # pyright: ignore[reportPrivateUsage]
            repeats = isinstance(action, argparse._AppendAction)  # pyright: ignore[reportPrivateUsage]
            if action.option_strings and action.nargs is None and not repeats:
                found.append((words, action))
    return found


_SINGLE_VALUE = _single_value_options()
_SINGLE_VALUE_IDS = [
    f"{' '.join(words)} {action.option_strings[0]}" for words, action in _SINGLE_VALUE
]


def _value(action: argparse.Action) -> str:
    """A value the option takes: its last choice (so never `audit-skills --fail-on`'s
    default), else `_DATE`."""
    choices = [str(choice) for choice in action.choices or ()]
    return choices[-1] if choices else _DATE


def _required_words(words: tuple[str, ...], skip: argparse.Action) -> list[str]:
    """What the command `words` requires besides `skip`: a value for each required positional,
    then each required option with a value, then the first option of each group that requires one
    (`team-project` takes `--project` or `--from`)."""
    command = dict(_commands(cli._build_parser()))[words]  # pyright: ignore[reportPrivateUsage]
    found: list[str] = []
    for action in command._actions:  # pyright: ignore[reportPrivateUsage]
        if action.dest == skip.dest:
            continue
        if not action.option_strings and action.nargs in (None, "+"):
            found.append(_value(action))
        elif action.option_strings and action.required:
            found += [action.option_strings[0], _value(action)]
    for group in command._mutually_exclusive_groups:  # pyright: ignore[reportPrivateUsage]
        members = group._group_actions  # pyright: ignore[reportPrivateUsage]
        if group.required and all(member.dest != skip.dest for member in members):
            found += [members[0].option_strings[0], _value(members[0])]
    return found


@pytest.mark.parametrize(("words", "action"), _SINGLE_VALUE, ids=_SINGLE_VALUE_IDS)
def test_an_option_given_twice_is_refused_before_the_command_runs(
    words: tuple[str, ...],
    action: argparse.Action,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """cli-repeated-option-refusal#AC-01: exit 2, the error line names the option, and nothing
    is written. Red at the base, where argparse took the repeat and the command either ran or
    stopped on its missing required arguments; neither is this refusal. The working directory
    is set to an empty folder (process state, not code), so a run at the base that finds its
    project from there reads and writes nothing of this checkout."""
    monkeypatch.chdir(tmp_path)
    option = action.option_strings[0]
    with pytest.raises(SystemExit) as refused:
        main([*words, option, _value(action), option, _value(action)])
    assert refused.value.code == 2
    error = capsys.readouterr().err.strip().splitlines()[-1]
    assert f"argument {'/'.join(action.option_strings)}:" in error, error
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "argv",
    [
        ["lint", "--proj", "A", "--project", "B"],
        ["lint", "--project=A", "--project=B"],
        ["lint", "--project=", "--project=B"],
    ],
    ids=["abbreviated", "joined-value", "empty-first-value"],
)
def test_a_second_use_in_another_spelling_is_refused_too(
    argv: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """cli-repeated-option-refusal#AC-01: argparse reads `--proj` and `--project=A` as the one
    option, so the guard sees both uses, where a check of the command line's words before
    parsing would not. Red at the base."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as refused:
        main(argv)
    assert refused.value.code == 2
    error = capsys.readouterr().err.strip().splitlines()[-1]
    assert "argument --project:" in error, error


@pytest.mark.parametrize(("words", "action"), _SINGLE_VALUE, ids=_SINGLE_VALUE_IDS)
def test_an_option_given_once_is_stored(
    words: tuple[str, ...], action: argparse.Action
) -> None:
    """cli-repeated-option-refusal#AC-02, the control for AC-01: given once, beside what its
    command requires, every option parses and keeps its value. `audit-skills --fail-on` has a
    default, `none`: a guard that read "given" from the value (`is not None`, as the skill
    checkers' own `_Once` does) would refuse it here."""
    option, value = action.option_strings[0], _value(action)
    namespace, _ = cli._build_parser().parse_known_args(  # pyright: ignore[reportPrivateUsage]
        [*words, *_required_words(words, action), option, value]
    )
    stored: object = getattr(namespace, action.dest)
    assert stored is not None and stored != action.default, (option, stored)


def test_the_options_read_reach_a_nested_command_and_one_with_a_default() -> None:
    """The scan surface of the two tests above holds an option of a nested command (`usage
    sweep`) and an option with a default, so a walk that stopped at the first level, or a set
    that lost the one case a value-reading guard gets wrong, fails here."""
    ids = _SINGLE_VALUE_IDS
    assert any(len(words) > 1 for words, _ in _SINGLE_VALUE), ids
    assert any(action.default is not None for _, action in _SINGLE_VALUE), ids


@pytest.mark.parametrize(
    ("argv", "named"),
    [
        (["lint", "all", "--project", ""], "--project"),
        (["lint", "all", "--project", "  "], "--project"),
        (["lint", "all", "--project="], "--project"),
        (["audit-skills", "--project="], "--project"),
        (["scaffold", ""], "target"),
    ],
)
def test_a_blank_folder_is_refused_and_the_working_directory_is_left_alone(
    argv: list[str],
    named: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A shell passes a blank for a variable that is not set. The working directory holds a
    project that passes, so a run that takes it in the blank's place ends as a pass over a
    folder nobody named, or writes into it."""
    (tmp_path / "AGENTS.md").write_text("# AGENTS.md\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as refused:
        main(argv)
    assert refused.value.code == 2
    printed = capsys.readouterr()
    error = printed.err.strip().splitlines()[-1]
    assert f"argument {named}: " in error and "blank" in error, error
    assert printed.out == ""
    assert [path.name for path in tmp_path.iterdir()] == ["AGENTS.md"]


def test_every_argument_that_names_the_project_folder_refuses_a_blank(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """What the parser does with a blank, for each `project` option and each `target` that is a
    folder (`lint`'s is one of a list), so one that is added with an action of its own fails here."""
    visited: list[str] = []
    not_refused: list[str] = []
    for words, command in _commands(cli._build_parser()):  # pyright: ignore[reportPrivateUsage]
        for action in command._actions:  # pyright: ignore[reportPrivateUsage]
            if action.dest not in ("project", "target") or action.choices:
                continue
            option = list(action.option_strings[:1])
            name = " ".join([*words, *(option or [action.dest])])
            visited.append(name)
            argv = [*words, *_required_words(words, action), *option, ""]
            code: object = None
            try:
                cli._build_parser().parse_args(argv)  # pyright: ignore[reportPrivateUsage]
            except SystemExit as stop:
                code = stop.code
            if code != 2 or "blank" not in capsys.readouterr().err:
                not_refused.append(f"{name}: {code}")
    assert not_refused == []
    assert len(visited) >= 12, visited


@pytest.mark.parametrize(
    ("target", "flags"),
    [
        (".ai", []),
        (".ai/x", []),
        (".AI", []),
        (".ai", ["--print-skills-index"]),
        (".ai", ["--dry-run"]),
        (".ai", ["--force"]),
    ],
    ids=[
        "the-folder",
        "inside-it",
        "other-letter-case",
        "print-mode",
        "dry-run-mode",
        "force-mode",
    ],
)
def test_scaffold_refuses_a_target_in_a_kit_folder_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], target: str, flags: list[str]
) -> None:
    """cli-repeated-option-refusal#AC-03. Red at the base, where the scaffold wrote AGENTS.md,
    CLAUDE.md and a second .ai/ inside the first, printed the skill index, or listed what a
    dry run would write, with exit 0."""
    folder = tmp_path / target
    folder.mkdir(parents=True)
    assert main(["scaffold", str(folder), *flags]) == 2
    out = capsys.readouterr().out
    assert out.startswith("error: ") and str(folder.resolve()) in out, out
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


def _folder_link(target: Path, link: Path) -> None:
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"this system refuses to create a symlink: {exc}")


def test_scaffold_refuses_dot_run_from_inside_a_kit_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """cli-repeated-option-refusal#AC-03: `.` names no `.ai` as written, and is refused when
    the working directory (process state, not code) is inside one."""
    folder = tmp_path / ".ai"
    folder.mkdir()
    monkeypatch.chdir(folder)
    assert main(["scaffold", "."]) == 2
    assert capsys.readouterr().out.startswith("error: ")
    assert list(folder.iterdir()) == []


def test_scaffold_refuses_a_link_that_leads_into_a_kit_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """cli-repeated-option-refusal#AC-03: the typed path holds no `.ai`; where it leads does, and
    the error names both."""
    folder = tmp_path / ".ai" / "x"
    folder.mkdir(parents=True)
    link = tmp_path / "link"
    _folder_link(folder, link)
    assert main(["scaffold", str(link)]) == 2
    out = capsys.readouterr().out
    assert out.startswith("error: ") and str(link) in out, out
    assert str(folder.resolve()) in out, out
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize(
    ("inside", "flags"),
    [
        ("", ()),
        ("sub", ()),
        ("", ("--dry-run",)),
        ("", ("--reseed",)),
        ("", ("--print-skills-index",)),
    ],
)
def test_scaffold_refuses_a_kit_folder_that_is_a_link(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    inside: str,
    flags: tuple[str, ...],
) -> None:
    """cli-repeated-option-refusal#AC-03: a `.ai` that links to a folder of another name, as
    worktrees that share one do, is refused by the path as typed, which the error names."""
    shared = tmp_path / "shared-kit"
    project = tmp_path / "project"
    (shared / inside).mkdir(parents=True)
    project.mkdir()
    link = project / ".ai"
    _folder_link(shared, link)
    assert main(["scaffold", str(link / inside), *flags]) == 2
    out = capsys.readouterr().out
    assert out.startswith("error: ") and str(link / inside) in out, out
    assert [path for path in shared.rglob("*") if path.is_file()] == []


@pytest.mark.parametrize("target", [(), (".",)], ids=["no-target", "dot"])
def test_scaffold_refuses_a_run_from_inside_a_kit_folder_that_is_a_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    target: tuple[str, ...],
) -> None:
    """cli-repeated-option-refusal#AC-03: on Linux and macOS the system's working directory
    (process state, not code) names the folder the link leads to, and only the shell's `PWD`
    still names the `.ai`. A `PWD` left over from another folder is not read: the run from the
    project root is the control."""
    shared = tmp_path / "shared-kit"
    project = tmp_path / "project"
    shared.mkdir()
    project.mkdir()
    link = project / ".ai"
    _folder_link(shared, link)
    monkeypatch.setenv("PWD", str(link))
    monkeypatch.chdir(link)
    assert main(["scaffold", *target]) == 2
    out = capsys.readouterr().out
    assert out.startswith("error: ") and str(link) in out, out
    assert list(shared.iterdir()) == []
    monkeypatch.chdir(project)
    assert main(["scaffold", *target, "--dry-run"]) == 0, capsys.readouterr().out


def test_scaffold_takes_a_target_that_walks_out_of_a_kit_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """cli-repeated-option-refusal#AC-04: `..` from inside `.ai` (process state, not code) and
    `.ai/..` from the root both name the project root, so both are taken."""
    folder = tmp_path / ".ai"
    folder.mkdir()
    for start, target in ((folder, ".."), (tmp_path, ".ai/..")):
        monkeypatch.chdir(start)
        assert main(["scaffold", target, "--dry-run"]) == 0, capsys.readouterr().out
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


def test_scaffold_takes_a_folder_whose_name_only_contains_ai(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """cli-repeated-option-refusal#AC-04, the control for AC-03: only a path part that is `.ai`,
    in any letter case, is refused; `notes.ai` and `.ai-old` are ordinary project folders."""
    for name in ("notes.ai", ".ai-old"):
        folder = tmp_path / name
        folder.mkdir()
        assert main(["scaffold", str(folder)]) == 0, capsys.readouterr().out
        assert (folder / "AGENTS.md").is_file()
    # A flag given twice is taken: only an option that takes a value is refused.
    assert main(["scaffold", str(folder), "--dry-run", "--dry-run"]) == 0
