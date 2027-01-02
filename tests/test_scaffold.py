"""Scaffold behavior: placement, idempotency, force/reseed semantics, rendering."""

import contextlib
import dataclasses
import io
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from lemmi_ai_kit import __version__, cli, scaffold, workspace
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import Manifest, assets_root, load_manifest
from lemmi_ai_kit.whole_file import ChangedMeanwhile


@pytest.fixture(scope="module")
def manifest() -> Manifest:
    return load_manifest()


def test_scaffold_places_project_owned_files_only(
    tmp_path: Path, manifest: Manifest
) -> None:
    report = scaffold.scaffold(tmp_path, manifest)

    assert (tmp_path / ".ai/ai-changelog.md").is_file()
    assert (tmp_path / ".ai/templates/requirements.md").is_file()
    overview = tmp_path / ".ai/templates/overview.md"
    assert overview.is_file(), "the scaffold wrote no overview template"
    kit = (assets_root() / "ai" / "templates" / "overview.md").read_bytes()
    assert overview.read_bytes() == kit
    assert (tmp_path / "AGENTS.md").is_file()
    assert (tmp_path / "CLAUDE.md").is_file()
    # skills come from the plugin, never from the scaffold
    assert not (tmp_path / ".claude").exists()

    claude = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert "{{" not in claude  # all placeholders substituted
    assert report.count("skipped-exists", "skipped-seed") == 0


def test_the_python_section_the_pages_name_is_in_the_seeded_file(
    tmp_path: Path, manifest: Manifest
) -> None:
    """kit-setup takes this section out of a project without Python, by the heading it names."""
    scaffold.scaffold(tmp_path, manifest)
    seeded = (tmp_path / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    root = Path(__file__).resolve().parents[1]
    for page in ("plugins/core/skills/kit-setup/SKILL.md", "docs/adoption-guide.md"):
        text = (root / page).read_text(encoding="utf-8")
        named = re.findall(r"`(#+ Python rules[^`]*)`", text)
        assert named, f"{page} names no such section"
        assert [seeded.count(heading) for heading in named] == [1] * len(named), page


def test_claude_md_lists_full_catalog_with_plugin_namespace(
    manifest: Manifest,
) -> None:
    text = scaffold.render_claude_md(manifest)
    user_section = text.split("### User-Invocable")[1].split("###")[0]
    auto_section = text.split("### Auto-Loaded")[1].split("###")[0]
    internal_section = text.split("### Internal Pipeline Skills")[1]
    assert "`/lemmi-ai-kit-core:kit-setup`" in user_section
    assert "`/lemmi-ai-kit-planning:spec-driven-dev`" in user_section
    assert "`/lemmi-ai-kit-operations:analyze-logs`" in user_section
    assert "vertical-slice" in auto_section
    assert "plan-critic" in internal_section
    assert "{{" not in text


def test_rescaffold_is_idempotent(tmp_path: Path, manifest: Manifest) -> None:
    scaffold.scaffold(tmp_path, manifest)
    report = scaffold.scaffold(tmp_path, manifest)
    assert report.count("unchanged") == len(report.results)


def test_modified_managed_file_requires_force(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    victim = tmp_path / ".ai/tmp/.gitignore"
    victim.write_text("locally customized", encoding="utf-8")

    report = scaffold.scaffold(tmp_path, manifest)
    assert report.by_action("skipped-exists") == [".ai/tmp/.gitignore"]
    assert victim.read_text(encoding="utf-8") == "locally customized"

    report = scaffold.scaffold(tmp_path, manifest, force=True)
    assert report.by_action("overwritten") == [".ai/tmp/.gitignore"]
    assert victim.read_text(encoding="utf-8") != "locally customized"


def test_seeds_survive_force_but_not_reseed(tmp_path: Path, manifest: Manifest) -> None:
    scaffold.scaffold(tmp_path, manifest)
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# project-customized", encoding="utf-8")
    changelog = tmp_path / ".ai/ai-changelog.md"
    changelog.write_text("# accumulated project history", encoding="utf-8")

    report = scaffold.scaffold(tmp_path, manifest, force=True)
    assert set(report.by_action("skipped-seed")) == {"AGENTS.md", ".ai/ai-changelog.md"}
    assert agents.read_text(encoding="utf-8") == "# project-customized"
    assert changelog.read_text(encoding="utf-8") == "# accumulated project history"

    report = scaffold.scaffold(tmp_path, manifest, reseed=True)
    assert set(report.by_action("overwritten")) == {"AGENTS.md", ".ai/ai-changelog.md"}
    assert agents.read_text(encoding="utf-8") != "# project-customized"


def test_dry_run_writes_nothing(tmp_path: Path, manifest: Manifest) -> None:
    report = scaffold.scaffold(tmp_path, manifest, dry_run=True)
    assert report.count("written", "seeded") == len(report.results)
    assert list(tmp_path.iterdir()) == []


def test_agents_md_carries_attribution(tmp_path: Path, manifest: Manifest) -> None:
    scaffold.scaffold(tmp_path, manifest)
    line = scaffold.attribution_line()
    assert line.startswith("*Generated by ")
    agents = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.rstrip().endswith(line)


def test_attribution_link_comes_from_cores_manifest() -> None:
    # The repo link is read from Core's manifest, never hardcoded in assets/code.
    line = scaffold.attribution_line()
    assert "[lemmi-ai-kit](https://" in line


# --- the templates and the stacked-PR page: files a project may keep edited ---------------
#
# The kit tells a project to write its hand-offs from its own `.ai/templates/handoff.md`,
# and which contract version that copy pins is the project's choice, so a copy that
# differs from the kit's can differ on purpose, even by being an older kit version. A
# forced scaffold keeps it and writes the kit's current copy beside it. The spec templates and
# the page on stacked pull requests are kept the same way, because projects adapt them too.

# Written out by hand: the expectation must not be read back from the code under test.
_HANDOFF = ".ai/templates/handoff.md"
_KIT_NEW = ".ai/templates/handoff.md.kit-new"
_STACKED = ".ai/git-stacked-pr-workflow.md"
_FLAG_PAIRS = [(False, False), (True, False), (False, True), (True, True)]


def _kit_copy() -> bytes:
    """The kit's hand-off template, read from the payload and not from `scaffold.plan`."""
    return (assets_root() / "ai" / "templates" / "handoff.md").read_bytes()


def _older_contract() -> bytes:
    """A project copy that pins an older contract version: its line 1 is a v2 label."""
    kit = _kit_copy()
    older = b"<!-- handoff-contract: v2 -->\n" + kit.partition(b"\n")[2]
    assert older != kit, (
        "the plant must differ from the kit's copy, or the test is vacuous"
    )
    return older


def _snapshot(root: Path) -> dict[str, bytes]:
    """Every file under `root` by relative posix path: the surface a tree diff reads."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_plan_marks_every_template_and_the_stacked_page_adaptable_and_no_other_file(
    manifest: Manifest,
) -> None:
    planned = scaffold.plan(manifest)
    templates = [
        f".ai/templates/{path.name}"
        for path in (assets_root() / "ai" / "templates").iterdir()
    ]
    assert _HANDOFF in templates

    adaptable = [p.relative for p in planned if p.kind == "adaptable"]
    assert sorted(adaptable) == sorted([*templates, _STACKED])
    managed = [p.relative for p in planned if p.kind == "managed"]
    assert managed, "no managed file is planned, so nothing is left to compare against"
    assert {Path(relative).name for relative in managed} == {".gitignore"}


def test_a_forced_refresh_keeps_three_edited_files_and_names_the_new_text_beside_each(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Through the command: three edited, and beside them one that differs in CRLF only and
    one that is untouched, which get no copy."""
    assert main(["scaffold", str(tmp_path)]) == 0
    capsys.readouterr()
    fresh = _snapshot(tmp_path)
    edited = [".ai/templates/design.md", ".ai/templates/requirements.md", _STACKED]
    for relative in edited:
        (tmp_path / relative).write_bytes(fresh[relative] + b"our own line\n")
    crlf = fresh[_TASKS].replace(b"\n", b"\r\n")
    (tmp_path / _TASKS).write_bytes(crlf)

    assert main(["scaffold", str(tmp_path), "--force"]) == 0
    out = capsys.readouterr().out

    after = _snapshot(tmp_path)
    for relative in edited:
        assert after[relative] == fresh[relative] + b"our own line\n"
        assert after[f"{relative}.kit-new"] == fresh[relative]
        assert f"{relative}.kit-new" in out
    assert after[_TASKS] == crlf
    assert len(after) == len(fresh) + 3
    assert "kept 3 " in out and "overwritten: 0" in out, out

    assert main(["scaffold", str(tmp_path), "--reseed"]) == 0
    assert all((tmp_path / rel).read_bytes() == fresh[rel] for rel in edited)


def test_each_result_carries_the_kind_of_its_file(
    tmp_path: Path, manifest: Manifest
) -> None:
    report = scaffold.scaffold(tmp_path, manifest)

    kinds = {item.relative: item.kind for item in scaffold.plan(manifest)}
    assert {r.relative: r.kind for r in report.results} == kinds
    assert set(kinds.values()) == {"managed", "seed", "adaptable"}


def test_force_keeps_an_edited_hand_off_template_and_writes_the_kit_copy_beside_it(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    project_copy = _older_contract()
    (tmp_path / _HANDOFF).write_bytes(project_copy)
    before = _snapshot(tmp_path)
    # Two instruments for the surface: the directory walk and the plan name the same files.
    assert set(before) == {item.relative for item in scaffold.plan(manifest)}
    assert len(before) > 0

    report = scaffold.scaffold(tmp_path, manifest, force=True)

    assert report.by_action("kept-kit-new") == [_HANDOFF]
    assert report.by_action("overwritten") == []
    after = _snapshot(tmp_path)
    assert after[_HANDOFF] == project_copy
    assert after[_KIT_NEW] == _kit_copy()
    # Nothing else moved: the one difference from before is the one new file.
    assert set(after) - set(before) == {_KIT_NEW}
    assert {name: data for name, data in after.items() if name != _KIT_NEW} == before


def test_a_forced_run_replaces_a_stale_kit_new_and_a_second_run_changes_nothing(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    (tmp_path / _HANDOFF).write_bytes(_older_contract())
    (tmp_path / _KIT_NEW).write_bytes(b"an earlier kit copy, now stale\n")

    first = scaffold.scaffold(tmp_path, manifest, force=True)
    assert (tmp_path / _KIT_NEW).read_bytes() == _kit_copy()
    settled = _snapshot(tmp_path)

    second = scaffold.scaffold(tmp_path, manifest, force=True)
    assert _snapshot(tmp_path) == settled
    # Only the first run says that it replaced other text; all else in the results is equal.
    stale = [r for r in first.results if r.replaces_other_text]
    assert [r.relative for r in stale] == [_HANDOFF]
    first.results = [
        dataclasses.replace(r, replaces_other_text=False) for r in first.results
    ]
    assert second.results == first.results


@pytest.mark.parametrize(("force", "changed"), [(False, "CLAUDE.md"), (True, _KIT_NEW)])
def test_a_change_after_the_first_look_stops_the_run_before_its_first_write(
    tmp_path: Path, manifest: Manifest, force: bool, changed: str
) -> None:
    """`CLAUDE.md` is the last file of the plan. A stop at it alone would leave the others replaced, and
    the next run would call them unchanged. A kit's copy is replaced only as the first look named it."""
    scaffold.scaffold(tmp_path, manifest)
    for relative in (_HANDOFF, _KIT_NEW, "AGENTS.md", "CLAUDE.md"):
        (tmp_path / relative).write_bytes(b"ours\n")
    first = scaffold.scaffold(
        tmp_path, manifest, force=force, reseed=not force, dry_run=True
    )
    (tmp_path / changed).write_bytes(b"ours, and saved since\n")
    before = _snapshot(tmp_path)

    with pytest.raises(ChangedMeanwhile) as raised:
        scaffold.scaffold(
            tmp_path, manifest, force=force, reseed=not force, first=first
        )

    assert raised.value.path == tmp_path / changed
    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize(("force", "reseed"), _FLAG_PAIRS)
def test_a_hand_off_template_equal_to_the_kit_copy_is_unchanged(
    tmp_path: Path, manifest: Manifest, force: bool, reseed: bool
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    before = _snapshot(tmp_path)
    assert len(before) > 0

    report = scaffold.scaffold(tmp_path, manifest, force=force, reseed=reseed)

    assert _HANDOFF in report.by_action("unchanged")
    assert _snapshot(tmp_path) == before  # and so no .kit-new beside it


@pytest.mark.parametrize(("force", "reseed"), _FLAG_PAIRS)
def test_a_hand_off_template_that_differs_only_by_crlf_is_unchanged(
    tmp_path: Path, manifest: Manifest, force: bool, reseed: bool
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    kit = _kit_copy()
    crlf = kit.replace(b"\n", b"\r\n")
    assert crlf != kit and crlf.replace(b"\r\n", b"\n") == kit
    (tmp_path / _HANDOFF).write_bytes(crlf)
    before = _snapshot(tmp_path)

    report = scaffold.scaffold(tmp_path, manifest, force=force, reseed=reseed)

    assert _HANDOFF in report.by_action("unchanged")
    assert _snapshot(tmp_path) == before  # still CRLF, and no .kit-new beside it


def test_crlf_does_not_hide_a_real_edit_in_the_hand_off_template(
    tmp_path: Path, manifest: Manifest
) -> None:
    kit = _kit_copy()
    plants = [
        kit.replace(b"\n", b"\r\n")
        + b"\r\n## Our own section\r\n",  # CRLF plus an edit
        kit.rstrip(b"\n"),  # the final newline dropped
        kit.replace(b"\n", b"\r"),  # lone carriage returns are not CRLF
    ]
    assert len(plants) > 0
    for number, plant in enumerate(plants):
        assert plant.replace(b"\r\n", b"\n") != kit, f"plant {number} is no edit"
        project = tmp_path / f"project-{number}"
        project.mkdir()
        scaffold.scaffold(project, manifest)
        (project / _HANDOFF).write_bytes(plant)

        report = scaffold.scaffold(project, manifest, force=True)

        assert report.by_action("kept-kit-new") == [_HANDOFF], f"plant {number}"
        assert (project / _HANDOFF).read_bytes() == plant
        assert (project / _KIT_NEW).read_bytes() == kit


@pytest.mark.parametrize("force", [False, True])
def test_an_absent_hand_off_template_is_written(
    tmp_path: Path, manifest: Manifest, force: bool
) -> None:
    report = scaffold.scaffold(tmp_path, manifest, force=force)

    assert _HANDOFF in report.by_action("written")
    assert (tmp_path / _HANDOFF).read_bytes() == _kit_copy()
    assert not (tmp_path / _KIT_NEW).exists()


def test_an_edited_hand_off_template_is_skipped_without_force(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    (tmp_path / _HANDOFF).write_bytes(_older_contract())
    before = _snapshot(tmp_path)

    report = scaffold.scaffold(tmp_path, manifest)

    assert report.by_action("skipped-exists") == [_HANDOFF]
    assert _snapshot(tmp_path) == before  # kept byte for byte, and no .kit-new


@pytest.mark.parametrize("force", [False, True])
def test_reseed_overwrites_an_edited_hand_off_template(
    tmp_path: Path, manifest: Manifest, force: bool
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    (tmp_path / _HANDOFF).write_bytes(_older_contract())

    report = scaffold.scaffold(tmp_path, manifest, force=force, reseed=True)

    assert report.by_action("overwritten") == [_HANDOFF]
    assert (tmp_path / _HANDOFF).read_bytes() == _kit_copy()
    assert not (tmp_path / _KIT_NEW).exists()


def test_a_dry_run_with_force_reports_the_kept_template_and_writes_nothing(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    (tmp_path / _HANDOFF).write_bytes(_older_contract())
    before = _snapshot(tmp_path)

    report = scaffold.scaffold(tmp_path, manifest, force=True, dry_run=True)

    assert report.by_action("kept-kit-new") == [_HANDOFF]
    assert _snapshot(tmp_path) == before


def test_an_edited_managed_file_is_still_overwritten_by_force(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    managed = [item for item in scaffold.plan(manifest) if item.kind == "managed"]
    others = sorted(item.relative for item in managed)
    assert others, "no managed file is planned, so there is nothing to hold constant"
    for item in managed:
        (tmp_path / item.relative).write_bytes(item.content + b"locally edited\n")
    edited = _snapshot(tmp_path)

    plain = scaffold.scaffold(tmp_path, manifest)
    reseeded = scaffold.scaffold(tmp_path, manifest, reseed=True)
    assert sorted(plain.by_action("skipped-exists")) == others
    assert sorted(reseeded.by_action("skipped-exists")) == others
    assert _snapshot(tmp_path) == edited

    forced = scaffold.scaffold(tmp_path, manifest, force=True)
    assert sorted(forced.by_action("overwritten")) == others
    assert forced.by_action("kept-kit-new") == []
    assert [name for name in _snapshot(tmp_path) if name.endswith(".kit-new")] == []


def test_a_crlf_only_difference_in_a_managed_file_is_still_overwritten(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    relative = ".ai/tmp/.gitignore"
    kit = (tmp_path / relative).read_bytes()
    crlf = kit.replace(b"\n", b"\r\n")
    assert crlf != kit
    (tmp_path / relative).write_bytes(crlf)

    report = scaffold.scaffold(tmp_path, manifest, force=True)

    assert report.by_action("overwritten") == [relative]
    assert (tmp_path / relative).read_bytes() == kit


# --- the project registers: seeds that a forced refresh never touches ---------------------
#
# A register holds rows the project fills in: its critical journeys, the traps of its computers,
# the steps of its releases, its review rules. Placed
# as a managed file, a register would be replaced by the kit's empty copy on the next
# `--force`, and the project's rows would be gone.

# Written out by hand: the expectation must not be read back from the code under test.
_REGISTERS = (
    ".ai/critical-journeys.md",
    ".ai/host-rules.md",
    ".ai/release-steps.md",
    ".ai/review-rules.md",
)


@pytest.mark.parametrize("relative", _REGISTERS)
def test_a_filled_register_survives_force_byte_for_byte(
    tmp_path: Path, manifest: Manifest, relative: str
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    register = tmp_path / relative
    seeded = register.read_bytes()
    filled = seeded + b"| a project row the kit never wrote |\n"
    register.write_bytes(filled)

    forced = scaffold.scaffold(tmp_path, manifest, force=True)

    assert forced.by_action("skipped-seed") == [relative]
    assert register.read_bytes() == filled

    reseeded = scaffold.scaffold(tmp_path, manifest, reseed=True)

    assert reseeded.by_action("overwritten") == [relative]
    assert register.read_bytes() == seeded


def test_a_second_set_up_plants_the_list_of_release_steps_once(
    tmp_path: Path, manifest: Manifest
) -> None:
    relative = ".ai/release-steps.md"
    register = tmp_path / relative
    assert relative in scaffold.scaffold(tmp_path, manifest).by_action("seeded")
    empty = register.read_bytes()
    assert scaffold.scaffold(tmp_path, manifest).by_action("seeded") == []
    assert register.read_bytes() == empty
    filled = empty + b"### Empty the queue of old mails\n"
    register.write_bytes(filled)
    scaffold.scaffold(tmp_path, manifest)
    assert register.read_bytes() == filled


def test_set_up_names_the_page_of_host_rules_in_the_projects_rules() -> None:
    """A session without a brief reads the seeded page only when the project's rules name it."""
    root = Path(__file__).resolve().parents[1]
    page = root / "plugins/core/skills/kit-setup/SKILL.md"
    line = "`- Before shell work read .ai/host-rules.md"
    assert line in page.read_text(encoding="utf-8")


# --- a template that shipped after a project was set up -----------------------------------
#
# A project scaffolded by an earlier kit lacks a template that shipped later, such as the
# overview template. A managed file that is missing is written without a flag, so running the
# scaffold again gives the project that file, and a template the project edited is kept.

# Written out by hand: the expectation must not be read back from the code under test.
_OVERVIEW = ".ai/templates/overview.md"
_TASKS = ".ai/templates/tasks.md"


def test_a_second_run_writes_a_missing_overview_template_and_keeps_an_edited_tasks_template(
    tmp_path: Path, manifest: Manifest
) -> None:
    scaffold.scaffold(tmp_path, manifest)
    fresh = _snapshot(tmp_path)
    assert _OVERVIEW in fresh, "the first run wrote no overview template to remove"
    (tmp_path / _OVERVIEW).unlink()
    edited = fresh[_TASKS] + b"a line this project added\n"
    (tmp_path / _TASKS).write_bytes(edited)

    report = scaffold.scaffold(tmp_path, manifest)

    assert report.by_action("written") == [_OVERVIEW]
    assert report.by_action("skipped-exists") == [_TASKS]
    kit = (assets_root() / "ai" / "templates" / "overview.md").read_bytes()
    assert (tmp_path / _OVERVIEW).read_bytes() == kit
    assert (tmp_path / _TASKS).read_bytes() == edited
    # Nothing else moved: the tree is the fresh one with the project's edit in it.
    assert _snapshot(tmp_path) == {**fresh, _TASKS: edited}


# --- learnings-storage-and-sharing#C-16: the store's README is a seed, the old buffer is none ----
#
# Lessons live in one file per task under `.ai/learnings/`. The scaffold seeds that folder's
# README and never writes a lesson file. `.ai/learnings.md`, the legacy buffer, is no seed any
# more (G-8): a new project does not get it, and no mode touches a project's copy, `reseed`
# included, because rewriting it would lose every legacy entry.

# Written out by hand: the expectation must not be read back from the code under test.
_STORE_README = ".ai/learnings/README.md"
_LEGACY_BUFFER = ".ai/learnings.md"
_LESSON_FILES = (".ai/learnings/alpha-task.md", ".ai/learnings/alpha-task--2.md")


def _kit_store_readme() -> bytes:
    """The kit's store README, read from the payload and not from `scaffold.plan`."""
    return (assets_root() / "ai" / "learnings" / "README.md").read_bytes()


def _entries(count: int, first: int = 1) -> bytes:
    """`count` synthetic entries in the legacy buffer's grammar, under one category, with a CRLF
    title line so that a rewrite which only changes line endings is still seen."""
    blocks = "".join(
        f"### [2026-01-{number:02d}] synthetic lesson {number}\r\n\n"
        f"- **Context**: alpha-task, a planted fixture\n"
        f"- **Finding**: lesson {number}\n"
        f"- **Impact**: none\n"
        f"- **Category**: pitfall\n\n"
        for number in range(first, first + count)
    )
    text = f"# Project Learnings\n\n## Common Pitfalls\n\n{blocks}".encode()
    assert text.count(b"\n### [") == count, (
        "the fixture does not hold the entries it says"
    )
    return text


def _plant(root: Path, files: dict[str, bytes]) -> None:
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _on_disk(root: Path, relatives: tuple[str, ...]) -> dict[str, bytes]:
    return {relative: (root / relative).read_bytes() for relative in relatives}


def test_a_new_project_gets_the_store_readme_and_no_legacy_buffer(
    tmp_path: Path, manifest: Manifest
) -> None:
    """learnings-storage-and-sharing#TC-143."""
    report = scaffold.scaffold(tmp_path, manifest)

    assert not (tmp_path / _LEGACY_BUFFER).exists(), (
        "the scaffold seeded the old buffer"
    )
    assert _LEGACY_BUFFER not in {r.relative for r in report.results}
    assert _STORE_README in report.by_action("seeded", "seed")
    assert (tmp_path / _STORE_README).read_bytes() == _kit_store_readme()
    # The README is the only file the scaffold puts in the store: it never writes a lesson.
    store = [name for name in _snapshot(tmp_path) if name.startswith(".ai/learnings")]
    assert store == [_STORE_README]


def test_a_legacy_buffer_stays_byte_identical_while_the_store_readme_is_seeded(
    tmp_path: Path, manifest: Manifest
) -> None:
    """learnings-storage-and-sharing#TC-144: a project from before the store, whose buffer
    holds three entries and which has no `.ai/learnings/` folder."""
    buffer = _entries(3)
    _plant(tmp_path, {_LEGACY_BUFFER: buffer})
    assert not (tmp_path / ".ai/learnings").exists()

    plain = scaffold.scaffold(tmp_path, manifest)

    assert (tmp_path / _LEGACY_BUFFER).read_bytes() == buffer
    assert _LEGACY_BUFFER not in {r.relative for r in plain.results}
    assert _STORE_README in plain.by_action("seeded", "seed")
    assert (tmp_path / _STORE_README).read_bytes() == _kit_store_readme()

    forced = scaffold.scaffold(tmp_path, manifest, force=True)

    assert (tmp_path / _LEGACY_BUFFER).read_bytes() == buffer
    assert _LEGACY_BUFFER not in {r.relative for r in forced.results}


def test_an_edited_store_readme_is_kept_until_reseed_and_no_lesson_file_is_touched(
    tmp_path: Path, manifest: Manifest
) -> None:
    """learnings-storage-and-sharing#TC-145."""
    scaffold.scaffold(tmp_path, manifest)
    edited = _kit_store_readme() + b"\nA rule this project added.\n"
    lessons = dict(zip(_LESSON_FILES, (_entries(2), _entries(1, first=3)), strict=True))
    _plant(tmp_path, {_STORE_README: edited, **lessons})
    store = (_STORE_README, *_LESSON_FILES)
    before = _on_disk(tmp_path, store)

    for force in (False, True):
        report = scaffold.scaffold(tmp_path, manifest, force=force)
        assert report.by_action("skipped-seed") == [_STORE_README], f"force={force}"
        assert _on_disk(tmp_path, store) == before, f"force={force}"

    reseeded = scaffold.scaffold(tmp_path, manifest, reseed=True)

    assert reseeded.by_action("overwritten") == [_STORE_README]
    assert (tmp_path / _STORE_README).read_bytes() == _kit_store_readme()
    assert _on_disk(tmp_path, _LESSON_FILES) == lessons


def test_reseed_leaves_a_legacy_buffer_byte_identical(
    tmp_path: Path, manifest: Manifest
) -> None:
    """learnings-storage-and-sharing#TC-146 (G-8): the buffer is no seed, so `reseed`, which
    rewrites every seed, does not reach it and no legacy entry is lost."""
    buffer = _entries(3)
    _plant(tmp_path, {_LEGACY_BUFFER: buffer})

    report = scaffold.scaffold(tmp_path, manifest, reseed=True)

    assert (tmp_path / _LEGACY_BUFFER).read_bytes() == buffer
    assert _LEGACY_BUFFER not in {r.relative for r in report.results}


# --- kit-setup-walkthrough-gaps: the skill index for a CLAUDE.md the scaffold kept ---------

_INDEX_BEGIN = "<!-- lemmi-ai-kit:begin skills-index "
_INDEX_END = "<!-- lemmi-ai-kit:end skills-index -->"


def _kept_claude_md(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    (project / "CLAUDE.md").write_text("# Notes\n\nOur own text.\n", encoding="utf-8")
    return project


def test_print_skills_index_prints_one_marked_block_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-setup-walkthrough-gaps#TC-01: one begin and one end marker around the rendered
    `## Skills` section, exit 0, and the project folder byte for byte as it was."""
    project = _kept_claude_md(tmp_path)
    before = _snapshot(project)

    exit_code = main(["scaffold", str(project), "--print-skills-index"])
    out = capsys.readouterr().out

    assert exit_code == 0, out
    assert (out.count(_INDEX_BEGIN), out.count(_INDEX_END)) == (1, 1), out
    lines = out.splitlines()
    assert lines[0].startswith(_INDEX_BEGIN)
    assert lines[1] == "## Skills"
    assert lines[-1] == _INDEX_END
    assert _snapshot(project) == before


def test_the_printed_skills_index_is_the_section_a_fresh_scaffold_writes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-setup-walkthrough-gaps#TC-02: the section inside the block equals the `## Skills`
    section of the CLAUDE.md that `scaffold` writes into an empty folder, em dashes and all."""
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    assert main(["scaffold", str(fresh)]) == 0
    written = (fresh / "CLAUDE.md").read_text(encoding="utf-8")
    capsys.readouterr()

    assert main(["scaffold", str(fresh), "--print-skills-index"]) == 0
    printed = capsys.readouterr().out.splitlines()[1:-1]

    lines = written.split("\n")
    start = lines.index("## Skills")
    # The section runs to the next heading of level 1 or 2, else to the end of the file, so a
    # heading added after it is not part of the index. The cut is written here, not taken
    # from `scaffold.skills_section`, so the oracle does not share the code's provenance.
    end = next(
        (
            n
            for n in range(start + 1, len(lines))
            if lines[n].split(" ")[0] in ("#", "##")
        ),
        len(lines),
    )
    section = lines[start:end]
    while section and not section[-1]:
        section.pop()
    assert printed == section
    assert any("\u2014" in line for line in printed), "the index lost its em dashes"


@pytest.mark.parametrize("flag", ["--force", "--reseed", "--dry-run", "--diff"])
def test_print_skills_index_beside_another_scaffold_mode_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    """kit-setup-walkthrough-gaps#TC-03: the print mode writes nothing, so a flag of another
    mode beside it is a bad combination: exit 2, both named, the folder untouched."""
    project = _kept_claude_md(tmp_path)
    before = _snapshot(project)

    exit_code = main(["scaffold", str(project), "--print-skills-index", flag])
    out = capsys.readouterr().out

    assert exit_code == 2, out
    assert "--print-skills-index" in out and flag in out, out
    assert _snapshot(project) == before


@pytest.mark.parametrize("name", ["no-such-folder", "CLAUDE.md"])
def test_print_skills_index_refuses_a_target_that_is_not_a_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """A missing target, or a file, is refused in the print mode as plain `scaffold` refuses
    it: exit 2, the same message, and no block printed, so a mistyped target is no pass."""
    project = _kept_claude_md(tmp_path)
    target = project / name
    before = _snapshot(tmp_path)

    assert main(["scaffold", str(target)]) == 2
    plain = capsys.readouterr().out
    exit_code = main(["scaffold", str(target), "--print-skills-index"])
    out = capsys.readouterr().out

    assert exit_code == 2, out
    assert out == plain
    assert out.startswith("error: target is not a directory: "), out
    assert _INDEX_BEGIN not in out
    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize("next_heading", ["## Other", "# Other"])
def test_the_skills_section_ends_at_the_next_heading_of_its_level_or_higher(
    next_heading: str,
) -> None:
    """The cut keeps a `###` heading and a `# ` comment in a code block inside the section and
    stops at the next `##` or `#` heading. The template's `## Skills` is its last section, so a
    rendered CLAUDE.md never reaches this branch: only a text like this one does."""
    rendered = (
        "# CLAUDE.md\n@AGENTS.md\n\n## Skills\n\nThe index.\n\n### Sub\n- a skill\n\n"
        "~~~\n```\n# a shell comment\n~~~\n\n"
        f"{next_heading}\n\nNot the index.\n"
    )

    assert scaffold.skills_section(rendered) == (
        "## Skills\n\nThe index.\n\n### Sub\n- a skill\n\n"
        "~~~\n```\n# a shell comment\n~~~"
    )


def test_print_skills_index_writes_utf8_bytes_under_a_cp1252_console(
    tmp_path: Path,
) -> None:
    """The block goes out as UTF-8 bytes, not encoded for the console. In a process whose
    stdout encoding is cp1252, as a redirected stdout on Windows has, the em dashes still
    arrive as UTF-8; capsys captures in UTF-8, so only a real process can show it."""
    project = _kept_claude_md(tmp_path)
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONDONTWRITEBYTECODE": "1"}

    done = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "lemmi_ai_kit",
            "scaffold",
            str(project),
            "--print-skills-index",
        ],
        capture_output=True,
        cwd=tmp_path,
        env=env,
        check=False,
        timeout=120,
    )

    out = done.stdout
    assert done.returncode == 0, out + done.stderr
    assert b"\xe2\x80\x94" in out, "the em dashes did not arrive as UTF-8"
    assert out.decode("utf-8").startswith(_INDEX_BEGIN)


def test_scaffold_diff_writes_utf8_bytes_under_a_cp1252_console(tmp_path: Path) -> None:
    """scaffold-report-names-files#TC-09 (AC-09, NFR-03). A line outside ASCII arrives as its
    own UTF-8 bytes in the diff, while the report stays ASCII. capsys captures in UTF-8, so
    only a real process whose output encoding is cp1252 can show it."""
    project = tmp_path / "project"
    project.mkdir()
    scaffold.scaffold(project, load_manifest())
    line = (
        "# \u041f\u0440\u0430\u0432\u0438\u043b\u0430 \u2014 \u043d\u0430\u0448\u0456"
    )
    (project / "AGENTS.md").write_bytes(line.encode("utf-8") + b"\n")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONDONTWRITEBYTECODE": "1"}

    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", "scaffold", str(project)]
        + ["--dry-run", "--reseed", "--diff"],
        capture_output=True,
        cwd=project,
        env=env,
        check=False,
        timeout=120,
    )

    assert done.returncode == 0, done.stdout + done.stderr
    assert b"-" + line.encode("utf-8") in done.stdout.split(b"\n"), done.stdout
    heading = ("[dry-run] " + cli.OVERWRITE_DIFF_HEADING.format(count=1)).encode()
    report = done.stdout.split(b"\n" + heading + b"\n")[0]
    assert report != done.stdout, done.stdout
    after_first = report.split(b"\n", 1)[1]
    assert after_first.isascii() and b"AGENTS.md" in after_first, report


@pytest.mark.parametrize(
    ("under", "options", "code", "first"),
    [
        ("", (), 0, "lemmi-ai-kit {version} scaffold -> {target}"),
        (
            "",
            ("--dry-run",),
            0,
            "[dry-run] lemmi-ai-kit {version} scaffold -> {target}",
        ),
        ("missing", (), 2, "error: target is not a directory: {target}"),
        (".ai", (), 2, "error: target is a .ai folder or inside one: {target}; give"),
    ],
    ids=["written", "dry run", "no folder", "in .ai"],
)
def test_scaffold_prints_a_path_whole_that_a_cp1252_console_cannot_write(
    tmp_path: Path, under: str, options: tuple[str, ...], code: int, first: str
) -> None:
    """Windows gives a piped stdout the encoding cp1252, which has no Cyrillic letter. A folder
    named with some ends no run with a traceback, and its path arrives letter for letter."""
    project = tmp_path.resolve() / "\u041f\u0440\u043e\u0454\u043a\u0442"
    (project / ".ai").mkdir(parents=True)
    target = project / under
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONDONTWRITEBYTECODE": "1"}

    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", "scaffold", str(target), *options],
        capture_output=True,
        cwd=tmp_path,
        env=env,
        check=False,
        timeout=120,
    )

    assert (done.returncode, done.stderr) == (code, b""), done.stdout + done.stderr
    printed = done.stdout.decode("utf-8").splitlines()[0]
    assert printed.startswith(first.format(version=__version__, target=target))


@pytest.mark.parametrize("locale", ["C", "C.UTF-8"])
def test_scaffold_prints_a_path_with_a_byte_that_is_not_utf8(
    tmp_path: Path, locale: str
) -> None:
    """The byte ff reaches a program as a lone surrogate, and it comes out as the byte it is. The
    folder is missing, because macOS makes none of such a name."""
    target = f"{tmp_path.resolve()}{os.sep}orders-\udcff"
    env = {**os.environ, "LC_ALL": locale, "PYTHONDONTWRITEBYTECODE": "1"}
    for name in ("PYTHONIOENCODING", "PYTHONUTF8"):
        env.pop(name, None)

    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", "scaffold", target],
        capture_output=True,
        cwd=tmp_path,
        env=env,
        check=False,
        timeout=120,
    )

    assert (done.returncode, done.stderr) == (2, b""), done.stdout + done.stderr
    said = f"error: target is not a directory: {target}\n"
    assert done.stdout == said.encode(errors="surrogateescape")


def _skip_where_no_mode_holds() -> None:
    if sys.platform == "win32" or os.geteuid() == 0:
        pytest.skip("no file mode keeps this user out: counted, never a pass")


@pytest.mark.parametrize(
    ("command", "under"),
    [(("scaffold",), ""), (("audit-skills", "--project"), "missing")],
    ids=["a folder that cannot be made", "a folder that is not there"],
)
def test_an_error_that_names_a_path_is_printed_whatever_the_console_can_write(
    tmp_path: Path, command: tuple[str, ...], under: str
) -> None:
    """The errors that several commands leave to one place, exit 2: with a traceback the exit code is
    1, which means findings."""
    if command == ("scaffold",):
        _skip_where_no_mode_holds()
    project = tmp_path / "\u041f\u0440\u043e\u0454\u043a\u0442"
    project.mkdir(mode=0o500)
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONDONTWRITEBYTECODE": "1"}

    try:
        done = subprocess.run(
            [sys.executable, "-B", "-m", "lemmi_ai_kit", *command, project / under],
            capture_output=True,
            cwd=tmp_path,
            env=env,
            check=False,
            timeout=120,
        )
    finally:
        project.chmod(0o700)

    assert (done.returncode, done.stderr) == (2, b""), done.stdout + done.stderr
    (line,) = done.stdout.decode("utf-8").splitlines()
    assert line.startswith("error: ") and project.name in line, line


def _a_folder(path: Path) -> None:
    path.mkdir()


def _a_named_pipe(path: Path) -> None:
    if not hasattr(os, "mkfifo"):
        pytest.skip("no named pipes here: counted, never a pass")
    os.mkfifo(path)


def _a_file(path: Path) -> None:
    path.write_bytes(b"mine\n")


def test_a_named_pipe_at_the_kit_copys_name_is_never_opened(
    tmp_path: Path, manifest: Manifest
) -> None:
    """A read of a pipe that nobody writes to does not end, so the run has a limit here."""
    scaffold.scaffold(tmp_path, manifest)
    (tmp_path / _HANDOFF).write_bytes(_older_contract())
    _a_named_pipe(tmp_path / _KIT_NEW)
    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", "scaffold", "--force", "."],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert done.returncode == 2, done.stdout + done.stderr
    assert "handoff.md.kit-new: it is no plain file" in done.stdout
    assert "nothing written" in done.stdout


def _a_file_nobody_may_read(path: Path) -> None:
    _skip_where_no_mode_holds()
    _a_file(path)
    path.chmod(0)


def _a_folder_nobody_may_enter(path: Path) -> None:
    _skip_where_no_mode_holds()
    path.mkdir(mode=0)


# Said of a file in the place of a folder. It gives no advice to move or delete it: where git wrote a
# link as a text file, that would take the link away for everybody once it is committed.
A_FOLDER_IS_NEEDED = (
    "a folder is needed here. Look at this file before you change it, because git writes a link "
    "as a small text file in some clones; nothing written"
)
# What stands in the way of a file the run plans, where it stands, and what the stop says of it.
IN_THE_WAY: dict[str, tuple[str, Callable[[Path], None], str]] = {
    **{
        f"{plant.__name__} at {relative}": (relative, plant, "it is no plain file")
        for relative in ("AGENTS.md", "CLAUDE.md", ".ai/templates/design.md")
        for plant in (_a_named_pipe, _a_folder)
    },
    **{
        f"{plant.__name__} at {folder}": (folder, plant, A_FOLDER_IS_NEEDED)
        for folder in (".ai", ".ai/templates", ".ai/learnings")
        for plant in (_a_named_pipe, _a_file)
    },
    **{
        f"_a_file_nobody_may_read at {relative}": (
            relative,
            _a_file_nobody_may_read,
            "it cannot be read",
        )
        for relative in ("AGENTS.md", "CLAUDE.md", ".ai/templates/design.md")
    },
    **{
        f"_a_folder_nobody_may_enter at {folder}": (
            folder,
            _a_folder_nobody_may_enter,
            "it cannot be read",
        )
        for folder in (".ai", ".ai/templates")
    },
}


@pytest.mark.parametrize("flags", [("--dry-run",), (), ("--force", "--reseed")])
@pytest.mark.parametrize("case", list(IN_THE_WAY))
def test_what_stands_in_the_way_of_a_planned_file_stops_the_run_before_its_first_write(
    tmp_path: Path, case: str, flags: tuple[str, ...]
) -> None:
    """A read of a named pipe with no writer never returns, so the run is a process of its own with a
    limit. At the others the run stopped too, once it had written every file planned before, and the
    dry run said of a file in the place of a folder that all would be written."""
    relative, plant, said = IN_THE_WAY[case]
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    plant(path)
    before = sorted(tmp_path.rglob("*"))

    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", "scaffold", str(tmp_path), *flags],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        check=False,
        timeout=60,
    )

    assert (done.returncode, done.stderr) == (2, ""), done.stdout + done.stderr
    (line,) = done.stdout.splitlines()
    named, _, what = line.removeprefix("error: could not measure: ").partition(": ")
    # In a folder that nobody may enter it is the first file planned there.
    assert named == relative or named.startswith(f"{relative}/"), line
    assert what.startswith(said) and what.endswith("; nothing written"), line
    path.chmod(0o700)
    assert sorted(tmp_path.rglob("*")) == before


@pytest.mark.parametrize("flags", [("--dry-run",), ()])
@pytest.mark.parametrize("folder", [".ai", ".ai/templates"])
def test_a_file_in_the_place_of_a_folder_stops_a_team_setup_too(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    folder: str,
    flags: tuple[str, ...],
) -> None:
    """With `--docs-home` the run asks the team kit file first, which lies in `.ai/`."""
    (tmp_path / folder).parent.mkdir(exist_ok=True)
    _a_file(tmp_path / folder)
    before = sorted(tmp_path.rglob("*"))
    setup = ("--team-pack", "core", "--docs-home", "docs")
    assert main(["scaffold", str(tmp_path), *setup, *flags]) == 2
    (line,) = capsys.readouterr().out.splitlines()
    assert line == f"error: could not measure: {folder}: {A_FOLDER_IS_NEEDED}"
    assert sorted(tmp_path.rglob("*")) == before


@pytest.mark.skipif(
    sys.platform == "win32", reason="there is no POSIX shell to close it"
)
@pytest.mark.parametrize("name", ["\u041f\u0440\u043e\u0454\u043a\u0442", "orders"])
@pytest.mark.parametrize(
    ("command", "code"),
    [(("audit-skills", "--project"), 2), (("scaffold",), 2), (("scaffold", "."), 0)],
    ids=["an error of one place", "an error of its own", "no error"],
)
def test_a_closed_standard_output_changes_no_exit_code(
    tmp_path: Path, command: tuple[str, ...], code: int, name: str
) -> None:
    """Python then has no `sys.stdout` at all, and nobody reads the line, whatever its letters."""
    project = tmp_path / name
    project.mkdir()
    given = command if code == 0 else (*command, str(project / "missing"))
    closed = ["sh", "-c", 'exec "$0" "$@" >&-', sys.executable]

    done = subprocess.run(
        [*closed, "-B", "-m", "lemmi_ai_kit", *given],
        stdin=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        cwd=project,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        check=False,
        timeout=120,
    )

    assert (done.returncode, done.stderr) == (code, b"")


def test_an_error_that_names_a_path_reaches_a_standard_output_of_text_alone(
    tmp_path: Path,
) -> None:
    """A caller in the same process can put a stream there that takes text and has no bytes below."""
    missing = tmp_path / "\u041f\u0440\u043e\u0454\u043a\u0442"
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        assert main(["audit-skills", "--project", str(missing)]) == 2
    assert said.getvalue().startswith("error: ") and missing.name in said.getvalue()


# --- kit-version-source (V2): the stamp of the copy that wrote the text -------------------
#
# The footer of a seeded AGENTS.md and the begin marker of the skills index name the version
# of the Core copy that wrote them, so old kit text can be dated. These cases run the CLI of a
# copy of Core's payload whose manifest the test plants, with no installed package in reach.

# One pattern reads both places: `(version ` up to the next `,` or `)`. Written here, not read
# back from the code under test.
_STAMP = re.compile(r"\(version (?P<version>[0-9A-Za-z.+-]+)(?=[,)])")
_CORE = Path(__file__).resolve().parents[1] / "plugins" / "core"
_UNKNOWN = "0.0.0+unknown"
_FIRST_BUILD = "1.4.0+codex.20260101000000"
_LATER_BUILD = "1.4.0+codex.20260202000000"
_OLD_INDEX_BEGIN = (
    "<!-- lemmi-ai-kit:begin skills-index (generated from the kit's catalog; "
    "kit-setup refresh updates this block) -->"
)


def _repository() -> str:
    """The link Core's manifest names, read by the test itself."""
    data = json.loads((_CORE / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    return str(data["repository"])


def _old_footers() -> tuple[str, str]:
    """The two footers a Core build without the stamp wrote: an install's, which found no
    link, and a checkout's, where package metadata gave one."""
    return (
        "*Generated by lemmi-ai-kit.*",
        f"*Generated by [lemmi-ai-kit]({_repository()}).*",
    )


def _core_copy(tmp_path: Path, version: str | None) -> Path:
    """Core's folder as an install lays it out, with only what the scaffold reads: the package,
    the two manifests and the shipped skill folders (the catalog checks them), not `vendor/`.
    The Claude Code manifest is given `version`, or removed when it is None; the Codex one
    still marks the folder as a plugin root, so the copy can scaffold without it."""
    core = tmp_path / "copies" / (version or "none") / "core"
    for part in ("src", ".claude-plugin", ".codex-plugin", "skills"):
        shutil.copytree(
            _CORE / part, core / part, ignore=shutil.ignore_patterns("__pycache__")
        )
    manifest = core / ".claude-plugin" / "plugin.json"
    if version is None:
        manifest.unlink()
    else:
        data = json.loads(manifest.read_text("utf-8"))
        data["version"] = version
        manifest.write_text(json.dumps(data, indent=2), "utf-8")
    return core


def _scaffold_with(core: Path, *args: str) -> str:
    """The copy's own `scaffold` command. -S leaves site-packages out, so the checkout's
    installed package cannot answer for the copy; -E ignores PYTHONPATH; -B writes no bytecode
    into the copy."""
    done = subprocess.run(
        [sys.executable, "-E", "-S", "-B", "-m", "lemmi_ai_kit", "scaffold", *args],
        cwd=core / "src",
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def _kept(out: str) -> bool:
    """Whether the report lists AGENTS.md, and it alone, among the kept seeds."""
    return f"{cli.KEPT_SEEDS_HEADING.format(count=1)}\n  - AGENTS.md\n" in out


@pytest.mark.parametrize("version", [_FIRST_BUILD, None])
def test_both_stamps_name_the_copy_that_wrote_them(
    tmp_path: Path, version: str | None
) -> None:
    """kit-version-source#TC-11 (AC-07, AC-08) and #TC-12 (AC-10): the last line of a seeded
    AGENTS.md and the begin marker of the printed skills index hold the copy's version, read
    by one pattern; a copy that cannot read its version stamps `0.0.0+unknown`, so a failed
    read is told apart from a file seeded before the stamp existed."""
    core = _core_copy(tmp_path, version)
    project = tmp_path / "project"
    project.mkdir()
    _scaffold_with(core, str(project))
    footer = (project / "AGENTS.md").read_text("utf-8").splitlines()[-1]
    begin = _scaffold_with(core, str(project), "--print-skills-index").splitlines()[0]

    wanted = version or _UNKNOWN
    assert footer.startswith("*Generated by ") and footer.endswith(
        f" (version {wanted}).*"
    ), footer
    assert begin.startswith(_INDEX_BEGIN) and f"(version {wanted}," in begin, begin
    for line in (footer, begin):
        found = _STAMP.search(line)
        assert found is not None and found["version"] == wanted, line
    if version is not None:
        assert f"*Generated by [lemmi-ai-kit]({_repository()}) " in footer, footer


def test_an_installed_core_lists_the_skills_of_the_packs_that_come_with_it(
    tmp_path: Path,
) -> None:
    """The host's cache keeps each pack in a folder of its own, so a copy of Core has no pack beside
    it. The index it prints and the CLAUDE.md of a new project still list the skills of the packs
    that its manifest asks the host to install with it, each command under its full new name, and
    those of no other pack."""
    core = _core_copy(tmp_path, _FIRST_BUILD)
    manifest = json.loads((core / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    wished = manifest["optionalDependencies"]
    assert "lemmi-ai-kit-learning" in wished
    rows = load_manifest().skills
    wanted = {row.name for row in rows if row.plugin_name in wished}
    learning = {
        "- `/lemmi-ai-kit-learning:session-retrospective`",
        "- `/lemmi-ai-kit-learning:learning-consolidator`",
        "- consolidation-critic",
        "- hypothesis-validator",
    }
    others = {row.name for row in rows if row.pack != "core"} - wanted
    assert len(wanted) >= len(learning) and others

    project = tmp_path / "project"
    project.mkdir()
    _scaffold_with(core, str(project))
    written = (project / "CLAUDE.md").read_text("utf-8")
    printed = _scaffold_with(core, str(project), "--print-skills-index")
    for text in (printed, written):
        items = [line.split(" \u2014 ")[0] for line in text.splitlines()]
        named = {
            item.rpartition(":")[2].strip("-` ") for item in items if item[:2] == "- "
        }
        assert learning <= set(items), text
        assert (wanted - named, others & named) == (set(), set()), text


def test_a_stamped_index_block_is_still_found(tmp_path: Path) -> None:
    """kit-version-source#TC-13 (AC-08): in a CLAUDE.md, between other text, the printed
    block, the same block with another build's version in its marker, and a block written
    before the stamp are each one `skills-index` block to the kit's block reader, whose body is
    the text printed now: a refresh that compares the text between the markers sees no
    change."""
    core = _core_copy(tmp_path, _FIRST_BUILD)
    printed = _scaffold_with(core, str(tmp_path), "--print-skills-index")
    begin, *body, end = printed.splitlines()
    assert begin.startswith(_INDEX_BEGIN) and end == _INDEX_END, printed
    before_the_stamp = "\n".join([_OLD_INDEX_BEGIN, *body, end])
    another_build = printed.replace(_FIRST_BUILD, _LATER_BUILD)
    target = tmp_path / "CLAUDE.md"
    for block_text in (printed, another_build, before_the_stamp):
        target.write_text(f"# Notes\n\n{block_text.rstrip()}\n\nOur text.\n", "utf-8")
        (block,) = workspace.marked_blocks(tmp_path, target, "skills-index")
        assert [line.text for line in block.body] == body, block_text[:120]


def test_a_later_build_calls_an_unedited_project_unchanged(tmp_path: Path) -> None:
    """kit-version-source#TC-14 (AC-09): a later build, run with no flag over an AGENTS.md that
    an earlier build wrote, or that holds the kit's text above an older footer, with white space
    after the footer, or with the footer and the blank line above it deleted, reports it
    unchanged and does not write it, nor does `--reseed`; one with a person's text above, below
    or on the footer's line, or with a last line of its own, is kept."""
    first = _core_copy(tmp_path, _FIRST_BUILD)
    later = _core_copy(tmp_path, _LATER_BUILD)
    project = tmp_path / "project"
    project.mkdir()
    _scaffold_with(first, str(project))
    before = _snapshot(project)

    out = _scaffold_with(later, str(project))
    assert f"unchanged: {len(before)}" in out and "AGENTS.md" not in out, out
    assert _snapshot(project) == before

    agents = project / "AGENTS.md"
    text = agents.read_text("utf-8")
    body, footer = text.rstrip("\n").rsplit("\n", 1)
    assert footer.startswith("*Generated by "), footer
    kits_text = [f"{body}\n{kits}\n" for kits in (*_old_footers(), footer)]
    # (h) White space after the footer is ignored. (i) With the footer and the blank line above
    # it deleted, what is left is the kit's text with the footer left out: unchanged, and no
    # build puts the footer back.
    kits_text += [f"{body}\n{footer}  \n\n \t\n", body]
    for kits in kits_text:
        written = kits.encode()
        agents.write_bytes(written)
        for flags in ((), ("--reseed",)):
            out = _scaffold_with(later, str(project), *flags)
            assert "AGENTS.md" not in out, (kits[-70:], flags, out)
            assert agents.read_bytes() == written, (kits[-70:], flags)

    for ours in (
        text.replace("# AGENTS.md", "# Ours", 1),
        f"{text}\n## Our rules\n",
        f"{body}\n{footer} Our rule: never deploy on Friday.\n",
        f"{body}\n{_old_footers()[0]} Our rule: never deploy on Friday.\n",
        f"{body}\n*Generated by our team; never deploy on Friday.*\n",
        text.replace("\n", "\r\n"),
    ):
        assert ours != text
        agents.write_bytes(ours.encode())
        out = _scaffold_with(later, str(project))
        assert _kept(out), (ours[-70:], out)
        assert agents.read_bytes() == ours.encode()
