"""The scaffold's report names a kept AGENTS.md or CLAUDE.md that lacks what kit-setup needs.

Another tool may write either file before kit-setup runs. The scaffold keeps it, as it
keeps every seed that differs from the kit's bytes, and the hint under the kept-seeds
line, `--reseed`, would overwrite it. So a kept AGENTS.md that holds none of the kit's
sections and a kept CLAUDE.md that does not import AGENTS.md are listed in a block of
their own, after the kept-seeds block, and a file that is not UTF-8 is listed as not
read, never as holding a section. Every other project's report is the one
scaffold-report-names-files#NFR-01 gives, byte for byte: the base's, with the action blocks
that name each file the run writes after the counts line; and no file, exit code or action
changes.

Each case plants synthetic files in `tmp_path` and drives the real command in-process
with `main`, reading the report a person reads. Two things are written out by hand and
never read back from the code under test: the three anchors the diagnosis looks for,
and the base's own wording of the kept-seeds line. The heading of the new block and the
four diagnosis texts are the code's constants, imported, so a case judges which block
lists a file and which diagnosis the file carries, never the wording of a sentence. One
case ties each text to the facts it is about, because the others read a text back from
the table the report prints from and could not see two texts swapped.

An import is read as Claude Code reads one: a token `@AGENTS.md` or `@./AGENTS.md` that
starts its line or follows whitespace and ends at whitespace or the line's end, outside
fenced code blocks, HTML comments and code spans. A CLAUDE.md that is a link to AGENTS.md,
a symlink or a hard link, is the one file read once, so it gets no diagnosis. The marker
anchor is the begin marker of one of kit-setup's own Step 3 blocks and no other: workspace
mode's blocks, which a parent folder's AGENTS.md holds without any of the kit's rules, are
not the kit's sections.

A project that must get no diagnosis is compared with the WHOLE report, its action blocks
built from the plan and the code's heading constants (scaffold-report-names-files#NFR-01),
and each such case turns red the moment a file leaves the kept-seeds line for a diagnosis
it should not get. Most of them pass on the unchanged source by design. The cases that
need the new code are the ones the base answered otherwise: a diagnosis it did not give,
or one it gave to a file that does import AGENTS.md. A near miss the base already
diagnosed guards the new, wider rule against reading too much into a line.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import get_args

import pytest
from reader_timing import measure_doubling, report_doubling

from lemmi_ai_kit import __version__, cli, scaffold
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import load_manifest

AGENTS = "AGENTS.md"
CLAUDE = "CLAUDE.md"
CHANGELOG = ".ai/ai-changelog.md"
DRY_RUN = "--dry-run"
DRY_PREFIX = "[dry-run] "
BOM = b"\xef\xbb\xbf"

# The anchors the diagnosis looks for, written out here and not read from the code: a
# test that took them from the code would plant whatever the code looked for and pass.
HEADING = "### Project rules"
MARKER = "<!-- lemmi-ai-kit:begin"
STUB = "TODO(project)"
IMPORT = "@AGENTS.md"

# The ids of kit-setup's Step 3 blocks, those that each replace a stub in the template and
# then `project-rules`, which appends under its heading; and the ids of the blocks workspace
# mode writes into a parent folder's AGENTS.md, which hold none of the kit's rules, and of the
# team block it writes into that folder's CLAUDE.md. Written out here, not read from the code,
# like the anchors.
STEP_3_STUB_BLOCK_IDS = ("commands", "conventions", "restart")
STEP_3_BLOCK_IDS = (*STEP_3_STUB_BLOCK_IDS, "project-rules")
WORKSPACE_BLOCK_IDS = ("team-map", "workspace-overview", "team-block")

NO_SECTIONS: scaffold.SeedDiagnosis = "agents-md-no-kit-sections"
NO_IMPORT: scaffold.SeedDiagnosis = "claude-md-no-agents-import"
AGENTS_NOT_READ: scaffold.SeedDiagnosis = "agents-md-not-read"
CLAUDE_NOT_READ: scaffold.SeedDiagnosis = "claude-md-not-read"

_TITLE = "## Stand-in section"
_BODY = (
    "Stand-in text, written by the test.",
    "It names no tool and holds none of the anchors.",
    "Third line of the stand-in section.",
    "Fourth line of the stand-in section.",
    "Fifth line of the stand-in section.",
)


def _stand_in(*extra: str, newline: str = "\n") -> bytes:
    """A heading and five lines of neutral text, with the `extra` lines among them."""
    lines = [_TITLE, *extra, *_BODY]
    return (newline.join(lines) + newline).encode()


def _block_begin(block_id: str, tail: str = " (written by the test) -->") -> str:
    """A begin marker in kit-setup's syntax; `tail` is what follows the id on its line."""
    return f"{MARKER} {block_id}{tail}"


def _plant(root: Path, relative: str, content: bytes) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _prefix(flags: tuple[str, ...]) -> str:
    return DRY_PREFIX if DRY_RUN in flags else ""


def _run(
    root: Path, capsys: pytest.CaptureFixture[str], *flags: str
) -> tuple[int, str]:
    code = main(["scaffold", str(root), *flags])
    return code, capsys.readouterr().out


def _first_run(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Scaffold `root` once and drop that run's report: the project the kit seeded."""
    assert main(["scaffold", str(root)]) == 0
    capsys.readouterr()


def _plan_counts() -> tuple[int, int]:
    """(files, seeds) the scaffold plans: what a first run places in an empty project."""
    plan = scaffold.plan(load_manifest())
    return len(plan), sum(1 for item in plan if item.kind == "seed")


def _action_headings() -> tuple[str, str, str]:
    """The headings of the action blocks a case here can print, the code's constants:
    written, seeded and overwritten project-owned (scaffold-report-names-files#NFR-01)."""
    return (cli.WRITTEN_HEADING, cli.SEEDED_HEADING, cli.OVERWRITTEN_OWNED_HEADING)


def _is_action_heading(heading: str) -> bool:
    text = re.sub(r"\d+", "{count}", heading.removeprefix(DRY_PREFIX), count=1)
    return text in (*_action_headings(), cli.OVERWRITTEN_MANAGED_HEADING)


def _action_block(heading: str, files: list[str], prefix: str) -> list[str]:
    """One action block's lines, a blank line first, or none for no file."""
    if not files:
        return []
    return [
        "",
        f"{prefix}{heading.format(count=len(files))}",
        *(f"  - {relative}" for relative in files),
    ]


def _lists(out: str) -> list[tuple[str, list[str]]]:
    """The lists the report prints after its two header lines: (heading, items), in order,
    less the action blocks, which name the files the run writes
    (scaffold-report-names-files#NFR-01); the cases that compare whole reports hold them.

    Every item must carry the two-space bullet and the whole text after the header lines
    must be ASCII, as every line of this report is; a report that breaks either fails
    here, in whichever case read it.
    """
    lists: list[tuple[str, list[str]]] = []
    for block in out.split("\n\n")[1:]:
        assert block.isascii(), f"non-ASCII in the report: {block!r}"
        heading, *items = block.splitlines()
        assert all(item.startswith("  - ") for item in items), block
        if _is_action_heading(heading):
            continue
        lists.append((heading, [item.removeprefix("  - ") for item in items]))
    return lists


def _kept_heading(count: int, prefix: str = "") -> str:
    # The base's wording, written out by hand: instruction-file-coexistence#NFR-01 says this line does not change.
    return (
        f"{prefix}kept {count} project-owned seed file(s) (use --reseed to overwrite):"
    )


def _diagnosed_heading(count: int, prefix: str = "") -> str:
    return f"{prefix}{cli.DIAGNOSED_SEEDS_HEADING.format(count=count)}"


def _diagnosed_item(relative: str, diagnosis: scaffold.SeedDiagnosis) -> str:
    return f"{relative}: {cli.DIAGNOSIS_TEXTS[diagnosis]}"


def _base_report(
    root: Path,
    *,
    prefix: str = "",
    written: list[str] | None = None,
    seeded: list[str] | None = None,
    replaced: tuple[str, ...] = (),
    unchanged: int = 0,
    kept: tuple[str, ...] = (),
) -> str:
    """The whole report, built here from scaffold-report-names-files#NFR-01: the base's two
    header lines and its kept-seeds block (instruction-file-coexistence#NFR-01), with the
    action blocks for the files named in `written`, `seeded` and `replaced` after the counts
    line. With none of those, it is the base's report, byte for byte."""
    new_files, new_seeds = written or [], seeded or []
    lines = [
        f"{prefix}lemmi-ai-kit {__version__} scaffold -> {root.resolve()}",
        f"{prefix}written: {len(new_files)}  seeded: {len(new_seeds)}  "
        f"overwritten: {len(replaced)}  unchanged: {unchanged}",
    ]
    written_heading, seeded_heading, replaced_heading = _action_headings()
    lines += _action_block(written_heading, new_files, prefix)
    lines += _action_block(seeded_heading, new_seeds, prefix)
    lines += _action_block(replaced_heading, list(replaced), prefix)
    if kept:
        lines += ["", _kept_heading(len(kept), prefix)]
        lines += [f"  - {relative}" for relative in kept]
    return "\n".join(lines) + "\n"


def _first_run_report(
    root: Path,
    *,
    prefix: str = "",
    kept: tuple[str, ...] = (),
    replaced: tuple[str, ...] = (),
) -> str:
    """The report of a first run in which the seeds named in `kept` already existed, kept,
    and those named in `replaced` already existed, overwritten. The names are the plan's."""
    plan = scaffold.plan(load_manifest())
    return _base_report(
        root,
        prefix=prefix,
        written=[item.relative for item in plan if item.kind != "seed"],
        seeded=[
            item.relative
            for item in plan
            if item.kind == "seed" and item.relative not in (*kept, *replaced)
        ],
        replaced=replaced,
        kept=kept,
    )


def _after_step_3(kit_agents: bytes) -> bytes:
    """The kit's AGENTS.md as kit-setup's Step 3 leaves it: each stub line becomes a marked block.

    Each block gets the id Step 3 gives it, in the template's order. The `### Project rules`
    heading stays, as Step 3 keeps it. The preconditions are asserted so that a template
    that stopped carrying the stubs or the heading fails here and does not turn this case
    into a project nobody has.
    """
    kit_text = kit_agents.decode("utf-8")
    assert sum(STUB in line for line in kit_text.splitlines()) == len(
        STEP_3_STUB_BLOCK_IDS
    )
    block_ids = iter(STEP_3_STUB_BLOCK_IDS)
    lines: list[str] = []
    for line in kit_text.splitlines(keepends=True):
        if STUB in line:
            block_id = next(block_ids)
            lines.append(
                f"{_block_begin(block_id)}\nfilled in\n"
                f"<!-- lemmi-ai-kit:end {block_id} -->\n"
            )
        else:
            lines.append(line)
    text = "".join(lines)
    assert STUB not in text
    assert MARKER in text
    assert HEADING in text.splitlines()
    return text.encode("utf-8")


# --- the stand-in text and the diagnosis constants --------------------------------------


def test_the_stand_in_text_holds_none_of_the_anchors() -> None:
    text = _stand_in().decode()

    assert HEADING not in text
    assert MARKER not in text
    assert STUB not in text
    assert IMPORT not in text
    assert len(text.splitlines()) == 1 + len(_BODY)


def test_every_diagnosis_has_its_own_ascii_text_and_the_heading_takes_a_count() -> None:
    texts = cli.DIAGNOSIS_TEXTS

    assert set(texts) == set(get_args(scaffold.SeedDiagnosis))
    # Distinct, or "which diagnosis a file carries" could not be told from the report.
    assert len(set(texts.values())) == len(texts)
    for text in (cli.DIAGNOSED_SEEDS_HEADING, *texts.values()):
        assert text.isascii(), text
    assert cli.DIAGNOSED_SEEDS_HEADING.format(count=1) != (
        cli.DIAGNOSED_SEEDS_HEADING.format(count=2)
    )


def test_each_diagnosis_text_names_what_its_file_is_checked_for() -> None:
    """The report says what was looked for, so each text must name it.

    The cases below read a text back from the same table the report prints from, so they
    cannot see two texts that swapped places. This one ties each text to facts written out
    above: the three anchors, the import line, and the one noun that tells the files apart
    (AGENTS.md is checked for sections, CLAUDE.md for an import).
    """
    texts = cli.DIAGNOSIS_TEXTS

    for anchor in (HEADING, MARKER.removeprefix("<!-- "), STUB):
        assert anchor in texts[NO_SECTIONS], anchor
    assert IMPORT in texts[NO_IMPORT]
    for diagnosis in (NO_SECTIONS, AGENTS_NOT_READ):
        assert "sections" in texts[diagnosis], diagnosis
        assert "import" not in texts[diagnosis], diagnosis
    for diagnosis in (NO_IMPORT, CLAUDE_NOT_READ):
        assert "import" in texts[diagnosis], diagnosis
        assert "sections" not in texts[diagnosis], diagnosis
    for diagnosis in (AGENTS_NOT_READ, CLAUDE_NOT_READ):
        assert "UTF-8" in texts[diagnosis], diagnosis
    # The block's heading heads the not-read lines too, so it must say that a file is
    # listed also for want of being read, not only for lacking something.
    assert re.search(r"\bread\b", cli.DIAGNOSED_SEEDS_HEADING)


# --- instruction-file-coexistence#TC-01, instruction-file-coexistence#TC-01b: AGENTS.md that holds none of the kit's sections ---


@pytest.mark.parametrize(
    "flags",
    [(), ("--force",), (DRY_RUN,)],
    ids=["plain", "force", "dry-run"],
)
def test_a_kept_agents_md_with_none_of_the_kits_sections_is_listed_in_its_own_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """instruction-file-coexistence#TC-01. `--force` keeps a seed too, so the diagnosis still prints; a dry run reads and writes nothing."""
    foreign = _stand_in()
    _plant(tmp_path, AGENTS, foreign)
    before = _snapshot(tmp_path)

    code, out = _run(tmp_path, capsys, *flags)

    assert code == 0
    # One block, and no kept-seeds block beside it: nothing else was kept.
    assert _lists(out) == [
        (
            _diagnosed_heading(1, _prefix(flags)),
            [_diagnosed_item(AGENTS, NO_SECTIONS)],
        )
    ]
    assert (tmp_path / AGENTS).read_bytes() == foreign
    if DRY_RUN in flags:
        assert _snapshot(tmp_path) == before


_NOT_THE_KITS_SECTIONS = {
    "h2-heading": _stand_in("## Project rules"),
    "h4-heading": _stand_in("#### Project rules"),
    "heading-with-a-suffix": _stand_in("### Project rules (draft)"),
    "indented-heading": _stand_in("  ### Project rules"),
    "empty-file": b"",
}


@pytest.mark.parametrize(
    "content",
    list(_NOT_THE_KITS_SECTIONS.values()),
    ids=list(_NOT_THE_KITS_SECTIONS),
)
def test_a_line_that_is_not_the_kits_heading_does_not_count_as_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes
) -> None:
    """instruction-file-coexistence#TC-01b. The heading is matched as a whole line, so a near miss is still a diagnosis."""
    _plant(tmp_path, AGENTS, content)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [
        (_diagnosed_heading(1), [_diagnosed_item(AGENTS, NO_SECTIONS)])
    ]


# A parent folder's AGENTS.md as workspace mode leaves it: a title and the two blocks it
# writes, none of the kit's rules. Without the rules it is a file the kit would append them
# to, and `--reseed` would overwrite the team map, so it must be diagnosed.
_WORKSPACE_MODE_BLOCKS = "\n".join(
    [
        "# AGENTS.md",
        "",
        _block_begin(WORKSPACE_BLOCK_IDS[0]),
        "| Service | Owner |",
        "|---|---|",
        "| billing | team-a |",
        f"<!-- lemmi-ai-kit:end {WORKSPACE_BLOCK_IDS[0]} -->",
        "",
        _block_begin(WORKSPACE_BLOCK_IDS[1]),
        "One service, one owner.",
        f"<!-- lemmi-ai-kit:end {WORKSPACE_BLOCK_IDS[1]} -->",
        "",
    ]
).encode()

_NOT_A_KIT_BLOCK = {
    "workspace-mode-blocks-only": _WORKSPACE_MODE_BLOCKS,
    "the-team-block": _stand_in(
        _block_begin(WORKSPACE_BLOCK_IDS[2]),
        "## Team map",
        f"<!-- lemmi-ai-kit:end {WORKSPACE_BLOCK_IDS[2]} -->",
    ),
    "no-id": _stand_in(f"{MARKER} -->"),
    "an-id-the-kit-does-not-fill-in": _stand_in(_block_begin("notes")),
    "an-id-that-only-starts-like-one": _stand_in(_block_begin("commands-extra")),
}


@pytest.mark.parametrize(
    "content",
    list(_NOT_A_KIT_BLOCK.values()),
    ids=list(_NOT_A_KIT_BLOCK),
)
def test_a_begin_marker_of_another_block_does_not_count_as_one_of_the_kits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes
) -> None:
    """The marker anchor is the begin marker of one of kit-setup's own Step 3 blocks, followed by a space, `-->` or the end of its line; any other id is a near miss, beside instruction-file-coexistence#TC-01b."""
    _plant(tmp_path, AGENTS, content)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [
        (_diagnosed_heading(1), [_diagnosed_item(AGENTS, NO_SECTIONS)])
    ]
    assert (tmp_path / AGENTS).read_bytes() == content


# --- instruction-file-coexistence#TC-02, instruction-file-coexistence#TC-02b: CLAUDE.md that does not import AGENTS.md ---


@pytest.mark.parametrize("flags", [(), (DRY_RUN,)], ids=["plain", "dry-run"])
def test_a_kept_claude_md_without_the_import_is_listed_in_its_own_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """instruction-file-coexistence#TC-02. AGENTS.md is absent here, so the kit seeds it and only CLAUDE.md is diagnosed."""
    foreign = _stand_in()
    _plant(tmp_path, CLAUDE, foreign)
    before = _snapshot(tmp_path)

    code, out = _run(tmp_path, capsys, *flags)

    assert code == 0
    assert _lists(out) == [
        (
            _diagnosed_heading(1, _prefix(flags)),
            [_diagnosed_item(CLAUDE, NO_IMPORT)],
        )
    ]
    assert (tmp_path / CLAUDE).read_bytes() == foreign
    if DRY_RUN in flags:
        assert _snapshot(tmp_path) == before


_NOT_THE_IMPORT = {
    "longer-file-name": _stand_in("@AGENTS.md.bak"),
    "after-an-address": _stand_in("email@AGENTS.md"),
    "in-quotes": _stand_in('@"AGENTS.md"'),
    "inside-a-comment": _stand_in("<!-- @AGENTS.md -->"),
    "inside-a-comment-across-lines": _stand_in("<!--", "@AGENTS.md", "-->"),
    "inside-a-code-span": _stand_in("`@AGENTS.md`"),
    # With a space either side of the token inside the span, only the span hides it, and a
    # span runs to the next backtick run of its own length.
    "inside-a-code-span-with-spaces": _stand_in(
        "Use `the rules in @AGENTS.md here` first"
    ),
    "inside-a-double-backtick-code-span": _stand_in("`` @AGENTS.md ``"),
    "inside-a-double-backtick-code-span-holding-a-backtick": _stand_in(
        "``a`b` @AGENTS.md c``"
    ),
    "inside-a-backtick-fence": _stand_in("```", "@AGENTS.md", "```"),
    "inside-a-tilde-fence": _stand_in("~~~", "@AGENTS.md", "~~~"),
    "inside-a-fence-with-an-info-string": _stand_in("```markdown", "@AGENTS.md", "```"),
    "inside-a-fence-indented-three-spaces": _stand_in("   ```", "@AGENTS.md", "   ```"),
    # A fence that never closes hides everything after it.
    "inside-a-fence-that-never-closes": _stand_in(
        "```text", "an example that goes on", "@AGENTS.md"
    ),
    "inside-a-fence-a-tilde-line-does-not-close": _stand_in(
        "```", "~~~", "@AGENTS.md", "```"
    ),
    "inside-a-longer-fence-a-shorter-line-does-not-close": _stand_in(
        "````", "```", "@AGENTS.md", "````"
    ),
    # The token's `@` follows whitespace and its end meets whitespace, on the line itself:
    # a hidden stretch beside it is no whitespace.
    "straight-after-a-code-span": _stand_in("`a`@AGENTS.md"),
    "straight-before-a-comment": _stand_in("@AGENTS.md<!-- a note -->"),
    "straight-after-the-end-of-a-comment-across-lines": _stand_in(
        "<!-- a note", "-->@AGENTS.md"
    ),
    "empty-file": b"",
}


@pytest.mark.parametrize(
    "content",
    list(_NOT_THE_IMPORT.values()),
    ids=list(_NOT_THE_IMPORT),
)
def test_a_line_that_is_not_the_import_does_not_count_as_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes
) -> None:
    """instruction-file-coexistence#TC-02b. The import is a token outside fenced blocks, comments and code spans, so a near miss is still a diagnosis."""
    _plant(tmp_path, CLAUDE, content)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [
        (_diagnosed_heading(1), [_diagnosed_item(CLAUDE, NO_IMPORT)])
    ]


# --- instruction-file-coexistence#TC-03, instruction-file-coexistence#TC-03b, instruction-file-coexistence#TC-04: the kit's own files are never reported ---


def test_the_kits_own_seeds_get_no_diagnosis_on_either_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """instruction-file-coexistence#TC-03, and the empty-project and second-run rows of instruction-file-coexistence#TC-08.

    On the second run the base reports AGENTS.md and CLAUDE.md as `unchanged`, equal to
    the kit's bytes, so they are never under the kept-seeds line, and instruction-file-coexistence#NFR-01 keeps that.
    """
    files, _ = _plan_counts()

    code, first = _run(tmp_path, capsys)
    assert code == 0
    assert first == _first_run_report(tmp_path)

    code, second = _run(tmp_path, capsys)
    assert code == 0
    assert second == _base_report(tmp_path, unchanged=files)


def test_the_kits_own_seeds_in_the_other_line_ending_are_kept_without_a_diagnosis(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """instruction-file-coexistence#TC-03b. Rewritten with CRLF they differ from the kit's bytes, so they are kept and read."""
    _first_run(tmp_path, capsys)
    for name in (AGENTS, CLAUDE):
        kit = (tmp_path / name).read_bytes()
        rewritten = kit.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        assert rewritten != kit, f"{name} already has the line ending this case plants"
        (tmp_path / name).write_bytes(rewritten)
    files, _ = _plan_counts()

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert out == _base_report(tmp_path, unchanged=files - 2, kept=(AGENTS, CLAUDE))


@pytest.mark.parametrize("flags", [(), (DRY_RUN,)], ids=["plain", "dry-run"])
def test_the_seed_after_step_3_is_kept_without_a_diagnosis(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """instruction-file-coexistence#TC-04, and the after-Step-3 row of instruction-file-coexistence#TC-08.

    A project that has run the kit also keeps notes in `.ai/ai-changelog.md`, so the base's
    kept-seeds block lists two files here, in plan order, and prints as the base prints it.
    """
    _first_run(tmp_path, capsys)
    kit = (tmp_path / AGENTS).read_bytes()
    (tmp_path / AGENTS).write_bytes(_after_step_3(kit))
    changelog = tmp_path / CHANGELOG
    changelog.write_bytes(changelog.read_bytes() + b"\nA note the project added.\n")
    files, _ = _plan_counts()

    code, out = _run(tmp_path, capsys, *flags)

    assert code == 0
    assert out == _base_report(
        tmp_path, prefix=_prefix(flags), unchanged=files - 2, kept=(CHANGELOG, AGENTS)
    )


# --- instruction-file-coexistence#TC-05: each anchor alone keeps AGENTS.md undiagnosed -----------

_ONE_ANCHOR = {
    "heading": _stand_in(HEADING),
    "heading-with-trailing-whitespace-and-crlf": _stand_in(
        f"{HEADING} \t", newline="\r\n"
    ),
    "stub-inside-a-line": _stand_in(f"Fill in the commands. {STUB} and then more."),
    **{
        f"marker-{block_id}": _stand_in(_block_begin(block_id))
        for block_id in STEP_3_BLOCK_IDS
    },
    "marker-closed-straight-after-the-id": _stand_in(_block_begin("commands", "-->")),
    "marker-ending-its-line-in-crlf": _stand_in(
        _block_begin("commands", ""), newline="\r\n"
    ),
    "heading-on-the-first-line-after-a-byte-order-mark": BOM
    + f"{HEADING}\n".encode()
    + "\n".join(_BODY).encode(),
}


@pytest.mark.parametrize(
    "content",
    list(_ONE_ANCHOR.values()),
    ids=list(_ONE_ANCHOR),
)
def test_each_anchor_alone_keeps_agents_md_undiagnosed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes
) -> None:
    _plant(tmp_path, AGENTS, content)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert out == _first_run_report(tmp_path, kept=(AGENTS,))


# --- instruction-file-coexistence#TC-06: each form of the import keeps CLAUDE.md undiagnosed -----

_IMPORT_FORMS = {
    "plain-on-the-second-line": f"# CLAUDE.md\n{IMPORT}\n".encode(),
    "dot-slash-with-leading-spaces": b"   @./AGENTS.md\n",
    "surrounded-by-tab-spaces-and-crlf": b"\t@AGENTS.md  \r\n",
    "first-line-after-a-byte-order-mark": BOM + b"@AGENTS.md\n",
    "inside-a-sentence": b"See @AGENTS.md for the shared rules.\n",
    "dot-slash-inside-a-sentence": b"The shared rules are in @./AGENTS.md and apply here.\n",
    "in-a-list-item": b"- Shared rules: @AGENTS.md\n",
    # What a fence, a comment or a code span hides ends where it ends.
    "after-a-closed-fence": _stand_in("```", "an example", "```", "@AGENTS.md"),
    "after-a-fence-closed-by-a-longer-run": _stand_in(
        "```", "an example", "````", "@AGENTS.md"
    ),
    "after-an-indented-line-that-is-no-fence": _stand_in("    ```", "@AGENTS.md"),
    "after-a-line-of-two-backticks-that-is-no-fence": _stand_in("``", "@AGENTS.md"),
    "after-a-closed-comment": _stand_in("<!-- a note -->", "@AGENTS.md"),
    "after-a-comment-closed-across-lines": _stand_in(
        "<!-- a note", "that goes on -->", "@AGENTS.md"
    ),
    "after-a-comment-on-its-line": b"<!-- a note --> @AGENTS.md\n",
    "between-two-code-spans": _stand_in("Use `a` and @AGENTS.md or `b`"),
    # A backtick with no matching run is a backtick, and a comment opener with no `-->` after
    # it is text: neither hides what follows.
    "after-a-lone-backtick": _stand_in("A stray ` before @AGENTS.md"),
    "after-a-comment-opener-that-never-closes": _stand_in(
        "A note <!-- that never ends", "@AGENTS.md"
    ),
    "after-an-opener-whose-closer-is-before-it": _stand_in(
        "A stray --> and then <!-- an opener nothing closes", "@AGENTS.md"
    ),
}


@pytest.mark.parametrize(
    "content",
    list(_IMPORT_FORMS.values()),
    ids=list(_IMPORT_FORMS),
)
def test_each_form_of_the_import_keeps_claude_md_undiagnosed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes
) -> None:
    _plant(tmp_path, CLAUDE, content)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert out == _first_run_report(tmp_path, kept=(CLAUDE,))


# --- instruction-file-coexistence#TC-07: a diagnosed file is not under the --reseed line ---------


def test_a_diagnosed_file_is_listed_apart_from_the_reseed_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """instruction-file-coexistence#TC-07. The seeded `.ai/ai-changelog.md` stays under the kept-seeds line, which prints first."""
    _plant(tmp_path, AGENTS, _stand_in())
    _plant(tmp_path, CHANGELOG, b"# Notes the project wrote\n")

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [
        (_kept_heading(1), [CHANGELOG]),
        (_diagnosed_heading(1), [_diagnosed_item(AGENTS, NO_SECTIONS)]),
    ]


def test_both_instruction_files_diagnosed_share_one_block_in_plan_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The mixed partition: the heading counts both files, AGENTS.md first."""
    _plant(tmp_path, CLAUDE, _stand_in())
    _plant(tmp_path, AGENTS, _stand_in())
    _plant(tmp_path, CHANGELOG, b"# Notes the project wrote\n")

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [
        (_kept_heading(1), [CHANGELOG]),
        (
            _diagnosed_heading(2),
            [
                _diagnosed_item(AGENTS, NO_SECTIONS),
                _diagnosed_item(CLAUDE, NO_IMPORT),
            ],
        ),
    ]


# --- a CLAUDE.md that is AGENTS.md read through a link --------------------------------------


def _link(kind: str, source: Path, link: Path) -> None:
    """Make `link` another name for `source`, as `ln AGENTS.md CLAUDE.md` or `ln -s` does."""
    if kind == "hard-link":
        os.link(source, link)
        return
    try:
        os.symlink(source.name, link)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"this system refuses to create a symlink: {exc}")


@pytest.mark.parametrize("kind", ["hard-link", "symlink"])
def test_a_claude_md_that_is_a_link_to_agents_md_gets_no_diagnosis(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """Claude Code reads the one file once, so there is no import to lack. `os.link` needs no privilege on Windows; a symlink needs one there, and the case skips where the system refuses it.

    AGENTS.md is still read on its own: it holds none of the kit's sections, so it stands in
    the diagnosed block, and CLAUDE.md, kept like any seed, stays under the kept-seeds line.
    """
    foreign = _stand_in()
    _plant(tmp_path, AGENTS, foreign)
    _link(kind, tmp_path / AGENTS, tmp_path / CLAUDE)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [
        (_kept_heading(1), [CLAUDE]),
        (_diagnosed_heading(1), [_diagnosed_item(AGENTS, NO_SECTIONS)]),
    ]
    # Nothing was written to the pair: one file still, and its bytes the foreign ones.
    assert os.path.samefile(tmp_path / AGENTS, tmp_path / CLAUDE)
    assert (tmp_path / CLAUDE).read_bytes() == foreign


def test_a_claude_md_that_is_a_copy_of_agents_md_is_still_diagnosed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control for the link cases: the same bytes in two files are two files, and the copy imports nothing."""
    foreign = _stand_in()
    _plant(tmp_path, AGENTS, foreign)
    _plant(tmp_path, CLAUDE, foreign)
    assert not os.path.samefile(tmp_path / AGENTS, tmp_path / CLAUDE)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [
        (
            _diagnosed_heading(2),
            [
                _diagnosed_item(AGENTS, NO_SECTIONS),
                _diagnosed_item(CLAUDE, NO_IMPORT),
            ],
        )
    ]


# --- instruction-file-coexistence#TC-11: a file that is not UTF-8 is not read --------------------

_ALL_ANCHORS_ONE_STRAY_BYTE = (
    f"{HEADING}\n{MARKER} notes -->\n{STUB}\n".encode() + b"caf\xe9\n"
)
_UNREADABLE = [
    pytest.param(
        AGENTS,
        b"\xff\xfe" + _stand_in(),
        AGENTS_NOT_READ,
        id="agents-two-bytes-then-text",
    ),
    pytest.param(
        AGENTS,
        f"{HEADING}\n".encode("utf-16"),
        AGENTS_NOT_READ,
        id="agents-utf-16-heading",
    ),
    pytest.param(
        AGENTS,
        _ALL_ANCHORS_ONE_STRAY_BYTE,
        AGENTS_NOT_READ,
        id="agents-all-anchors-and-one-stray-byte",
    ),
    pytest.param(
        CLAUDE,
        b"\xff\xfe" + _stand_in(),
        CLAUDE_NOT_READ,
        id="claude-two-bytes-then-text",
    ),
    pytest.param(
        CLAUDE,
        f"{IMPORT}\n".encode("utf-16"),
        CLAUDE_NOT_READ,
        id="claude-utf-16-import",
    ),
    pytest.param(
        CLAUDE,
        f"{IMPORT}\n".encode() + b"caf\xe9\n",
        CLAUDE_NOT_READ,
        id="claude-import-and-one-stray-byte",
    ),
]


@pytest.mark.parametrize(("name", "content", "diagnosis"), _UNREADABLE)
def test_a_file_that_is_not_utf_8_is_reported_as_not_read(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    content: bytes,
    diagnosis: scaffold.SeedDiagnosis,
) -> None:
    """instruction-file-coexistence#TC-11. Not read is a third answer: never 'holds the sections', never 'imports', never 'none'."""
    _plant(tmp_path, name, content)

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _lists(out) == [(_diagnosed_heading(1), [_diagnosed_item(name, diagnosis)])]
    assert (tmp_path / name).read_bytes() == content


# --- --reseed overwrites the seed, so there is nothing to diagnose ----------------------


@pytest.mark.parametrize(
    "flags", [("--reseed",), ("--reseed", DRY_RUN)], ids=["reseed", "reseed-dry-run"]
)
def test_reseed_overwrites_the_seed_and_no_diagnosis_appears(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """A dry run leaves the foreign file on disk, and still must not diagnose a file it would
    replace. The replaced file is named as overwritten (scaffold-report-names-files#AC-01)."""
    foreign = _stand_in()
    _plant(tmp_path, AGENTS, foreign)
    before = _snapshot(tmp_path)

    code, out = _run(tmp_path, capsys, *flags)

    assert code == 0
    assert out == _first_run_report(tmp_path, prefix=_prefix(flags), replaced=(AGENTS,))
    if DRY_RUN in flags:
        assert _snapshot(tmp_path) == before
    else:
        assert (tmp_path / AGENTS).read_bytes() != foreign


# --- instruction-file-coexistence#TC-08: instruction-file-coexistence#NFR-01, nothing but the report's block changes ---


def test_a_dry_run_of_an_empty_project_prints_the_bases_report_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """instruction-file-coexistence#TC-08, the dry-run row; its other rows are in instruction-file-coexistence#TC-03 and instruction-file-coexistence#TC-04."""
    code, out = _run(tmp_path, capsys, DRY_RUN)

    assert code == 0
    assert out == _first_run_report(tmp_path, prefix=DRY_PREFIX)
    assert _snapshot(tmp_path) == {}


def test_a_diagnosis_changes_no_exit_code_file_action_or_byte(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """instruction-file-coexistence#TC-08 on instruction-file-coexistence#TC-01's project: what the base does with it, from the base's rules."""
    foreign = _stand_in()
    _plant(tmp_path, AGENTS, foreign)
    manifest = load_manifest()
    plan = scaffold.plan(manifest)
    # A seed that exists and differs is kept; every other planned file is placed.
    expected = {
        item.relative: (
            "skipped-seed"
            if item.relative == AGENTS
            else "seeded"
            if item.kind == "seed"
            else "written"
        )
        for item in plan
    }
    dry = scaffold.scaffold(tmp_path, manifest, dry_run=True)
    assert {r.relative: r.action for r in dry.results} == expected

    code, out = _run(tmp_path, capsys)

    assert code == 0
    header = out.split("\n\n")[0]
    assert header == _first_run_report(tmp_path, kept=(AGENTS,)).split("\n\n")[0]
    assert (tmp_path / AGENTS).read_bytes() == foreign
    # Exactly the planned files exist: the diagnosis wrote nothing of its own.
    assert set(_snapshot(tmp_path)) == {item.relative for item in plan}


# --- the cost of a hostile line ---------------------------------------------------------------

# 20,000 comment openers on one line, none closed: a reader that rescans the line from each
# opener needs about 14 seconds here (measured at 1.1 s for 5,000, 13.6 s for 20,000 and 50 s
# for 40,000), a linear one well under a tenth of a second, so the bound is wide on purpose.
#
# The growth report at the end of the two tests below sees less on Windows: one read at this size
# takes about 2 ms (measured on macOS), under one step of the Windows processor clock, so there the
# line is expected to say nan, and a reader that became quadratic but still reads within a step
# raises no warning. The Linux and macOS runs see it; `reader_timing` says why n is not raised.
_OPENERS = 20_000
_BOUND_SECONDS = 2.0


def test_a_line_of_comment_openers_that_never_close_is_read_in_linear_time() -> None:
    """A cold read measured the comment pattern quadratic on a line of unclosed openers. With
    no `-->` on the line no comment can close there, so the line is read without it."""
    content = ("# Notes\n\n" + "<!-- " * _OPENERS + "\n").encode()

    start = time.perf_counter()
    diagnosis = scaffold.diagnose_claude_md(content)
    elapsed = time.perf_counter() - start

    assert diagnosis == NO_IMPORT
    assert elapsed < _BOUND_SECONDS, f"read in {elapsed:.1f} s"

    def prepare(size: int) -> Callable[[], object]:
        sized = ("# Notes\n\n" + "<!-- " * size + "\n").encode()
        return lambda: scaffold.diagnose_claude_md(sized)

    report_doubling(
        "scaffold.diagnose_claude_md on unclosed comment openers",
        measure_doubling(prepare, _OPENERS),
        _BOUND_SECONDS,
    )


def test_openers_after_a_lines_last_comment_closer_are_read_in_linear_time() -> None:
    """kit-setup-walkthrough-gaps item 8: a line holding a `-->` tried each opener after it as
    a closed comment, rescanning to the line's end every time. Those openers cannot close, so
    they are read as text, and the line stays linear."""
    content = ("# Notes\n\n<!-- a --> " + "<!-- " * _OPENERS + "\n").encode()

    start = time.perf_counter()
    diagnosis = scaffold.diagnose_claude_md(content)
    elapsed = time.perf_counter() - start

    assert diagnosis == NO_IMPORT
    assert elapsed < _BOUND_SECONDS, f"read in {elapsed:.1f} s"

    def prepare(size: int) -> Callable[[], object]:
        sized = ("# Notes\n\n<!-- a --> " + "<!-- " * size + "\n").encode()
        return lambda: scaffold.diagnose_claude_md(sized)

    report_doubling(
        "scaffold.diagnose_claude_md on openers after a closer",
        measure_doubling(prepare, _OPENERS),
        _BOUND_SECONDS,
    )


def test_a_closer_that_shares_its_dashes_with_a_later_opener_still_closes() -> None:
    """The linear read above changes only the `<` of an opener no closer can follow, so a
    `-->` inside `<!-->` still ends the comment before it and the import it hides stays
    hidden. The control: the same import outside a comment is seen."""
    assert (
        scaffold.diagnose_claude_md(b"# Notes\n\n<!-- @AGENTS.md <!-->\n") == NO_IMPORT
    )
    assert scaffold.diagnose_claude_md(b"# Notes\n\n@AGENTS.md\n") != NO_IMPORT


def test_the_scaffolds_workspace_block_ids_are_the_ones_written_out_here() -> None:
    """team-project-collaboration, design C1 (block ids): the scaffold's list of the blocks
    workspace mode writes holds the team block, and is the list written out above, so the
    diagnosis cases cover every one of them."""
    assert scaffold.WORKSPACE_BLOCK_IDS == WORKSPACE_BLOCK_IDS
    assert WORKSPACE_BLOCK_IDS[2] == scaffold.TEAM_BLOCK
