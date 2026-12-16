"""The scaffold's report names each file it writes, under what happened to it, and `--diff`
shows what `--force` or `--reseed` replaces (scaffold-report-names-files).

After the counts line the report prints up to four action blocks, each only when it lists a
file: new kit-managed files, new project-owned files, kit-managed files overwritten with the
kit's copy, and project-owned files overwritten with it. A seed that `--reseed` replaces is
`overwritten`, no longer `seeded`. A run with nothing to write prints the report it printed
before, byte for byte. `--diff` goes with `--force` or `--reseed` only; it prints, after
every block of the report, a unified diff of each overwritten file, as UTF-8, with line
endings not compared and each character that does not print shown as its escape.

Each case plants synthetic files in `tmp_path` and drives the real command, in-process with
`main` or, where the output's encoding is the point, in a real process. Expected names and
bytes come from `scaffold.plan`, never from the run's output. The headings are the code's
constants, read when a case runs, so a case judges which block lists a file, never a
sentence's wording; one case ties each heading to its action and its owner, because the
others could not see two headings swapped. A symlink case skips where the system refuses
to make one, and a skip is counted, never read as a pass.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import pytest

from lemmi_ai_kit import __version__, cli, scaffold, usage_ledger
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import load_manifest

AGENTS = "AGENTS.md"
CLAUDE = "CLAUDE.md"
DESIGN = ".ai/templates/design.md"
HANDOFF = ".ai/templates/handoff.md"
DRY_RUN = "--dry-run"
DRY_PREFIX = "[dry-run] "

ADOPTER = b"# Our own instructions\n\nWritten by the project, not the kit.\n"

# The pattern `tests/test_cli.py` reads an absolute path with: a drive letter or a leading
# slash that does not continue a word or a relative path.
_ABSOLUTE_PATH_RE = re.compile(r"(?<![\w.])(?:[A-Za-z]:[\\/]|/)")
_COUNTS_RE = re.compile(
    r"written: (\d+)  seeded: (\d+)  overwritten: (\d+)  unchanged: (\d+)"
)

WRITTEN = "written"
SEEDED = "seeded"
OVERWRITTEN_MANAGED = "overwritten kit-managed"
OVERWRITTEN_OWNED = "overwritten project-owned"


def _headings() -> dict[str, str]:
    """Each action block's heading, the code's own constant, read when a case runs."""
    return {
        WRITTEN: cli.WRITTEN_HEADING,
        SEEDED: cli.SEEDED_HEADING,
        OVERWRITTEN_MANAGED: cli.OVERWRITTEN_MANAGED_HEADING,
        OVERWRITTEN_OWNED: cli.OVERWRITTEN_OWNED_HEADING,
    }


def _planned() -> dict[str, scaffold.PlannedFile]:
    """Every file the scaffold plans, in plan order."""
    return {item.relative: item for item in scaffold.plan(load_manifest())}


def _plant(root: Path, relative: str, content: bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _snapshot(root: Path) -> dict[str, tuple[bool, bytes]]:
    """Each path under `root` that is a file or a link, with whether it is a link and its bytes."""
    found: dict[str, tuple[bool, bytes]] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            found[path.relative_to(root).as_posix()] = (
                True,
                os.readlink(path).encode(),
            )
        elif path.is_file():
            found[path.relative_to(root).as_posix()] = (False, path.read_bytes())
    return found


def _run(
    root: Path, capsys: pytest.CaptureFixture[str], *flags: str
) -> tuple[int, str]:
    """The command's exit code and everything it printed, standard error after standard output."""
    try:
        code = main(["scaffold", str(root), *flags])
    except SystemExit as exc:  # argparse refuses a flag it does not know
        code = exc.code if isinstance(exc.code, int) else 2
    captured = capsys.readouterr()
    return code, captured.out + captured.err


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project the kit scaffolded once."""
    root = tmp_path / "project"
    root.mkdir()
    scaffold.scaffold(root, load_manifest())
    return root


def _diff_heading_at(lines: list[str], prefix: str) -> int | None:
    """The index of the line that opens `--diff`'s part, or None when there is none."""
    pattern = re.escape(prefix + cli.OVERWRITE_DIFF_HEADING).replace(
        re.escape("{count}"), r"\d+"
    )
    for number, line in enumerate(lines):
        if re.fullmatch(pattern, line):
            return number
    return None


def _report(out: str, prefix: str = "") -> str:
    """The report: what the run printed before `--diff`'s part, or all of it."""
    lines = out.split("\n")
    start = _diff_heading_at(lines, prefix)
    if start is None:
        return out
    return "\n".join(lines[:start]).rstrip("\n") + "\n"


def _diff_lines(out: str, prefix: str = "") -> list[str]:
    """The lines of `--diff`'s part after its heading; an empty list when there is none."""
    lines = out.rstrip("\n").split("\n")
    start = _diff_heading_at(lines, prefix)
    return [] if start is None else lines[start + 1 :]


def _diffs(out: str, prefix: str = "") -> dict[str, list[str]]:
    """Each file's diff, by the name in its `--- <path> (before)` header, in the order printed:
    the lines after that header, the `+++` header first."""
    parts: dict[str, list[str]] = {}
    name: str | None = None
    for line in _diff_lines(out, prefix):
        header = re.fullmatch(r"--- (.+) \(before\)", line)
        if header is not None:
            name = header.group(1)
            parts[name] = []
        elif name is not None:
            parts[name].append(line)
    return parts


def _action_blocks(out: str, prefix: str = "") -> list[tuple[str, list[str]]]:
    """The report's action blocks in the order printed: (which block, the files it lists)."""
    found: list[tuple[str, list[str]]] = []
    for block in _report(out, prefix).split("\n\n")[1:]:
        heading, *items = block.rstrip("\n").splitlines()
        for which, text in _headings().items():
            if heading == prefix + text.format(count=len(items)):
                assert all(item.startswith("  - ") for item in items), block
                found.append((which, [item.removeprefix("  - ") for item in items]))
    return found


def _counts(out: str) -> tuple[int, int, int, int]:
    found = _COUNTS_RE.search(out)
    assert found is not None, out
    written, seeded, overwritten, unchanged = (int(group) for group in found.groups())
    return written, seeded, overwritten, unchanged


# --- C-1: each written file is named once, under its action ----------------------------------


def test_a_dry_run_of_reseed_names_the_adopters_agents_md_it_would_replace(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-01 (AC-01). At the base the report named no file and said `overwritten: 0`."""
    _plant(project, AGENTS, ADOPTER)
    before = _snapshot(project)

    code, out = _run(project, capsys, DRY_RUN, "--reseed")

    assert code == 0, out
    assert _action_blocks(out, DRY_PREFIX) == [(OVERWRITTEN_OWNED, [AGENTS])], out
    assert "seeded: 0  overwritten: 1" in out, out
    assert _snapshot(project) == before


def test_a_first_run_names_every_planned_file_under_its_action(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-02 (AC-02, NFR-04)."""
    planned = list(_planned().values())
    kit_managed = [item.relative for item in planned if item.kind != "seed"]
    seeds = [item.relative for item in planned if item.kind == "seed"]
    assert kit_managed and seeds

    code, out = _run(tmp_path, capsys)

    assert code == 0, out
    assert _action_blocks(out) == [(WRITTEN, kit_managed), (SEEDED, seeds)], out


def test_reseed_names_a_new_seed_apart_from_a_replaced_one(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-03 (AC-03)."""
    _plant(project, AGENTS, ADOPTER)
    (project / CLAUDE).unlink()

    code, out = _run(project, capsys, "--reseed")

    assert code == 0, out
    assert _action_blocks(out) == [
        (SEEDED, [CLAUDE]),
        (OVERWRITTEN_OWNED, [AGENTS]),
    ], out
    assert (project / AGENTS).read_bytes() == _planned()[AGENTS].content


def test_force_names_the_kit_managed_file_it_replaces(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-04 (AC-04)."""
    _plant(project, DESIGN, b"ours\n")

    code, out = _run(project, capsys, "--force")

    assert code == 0, out
    assert _action_blocks(out) == [(OVERWRITTEN_MANAGED, [DESIGN])], out


def test_the_hand_off_template_is_project_owned_when_reseed_replaces_it(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-19. `--force` keeps it and writes `.kit-new` beside it:
    no action block and no diff then, and the report names the `.kit-new` copy."""
    handoff = project / HANDOFF
    handoff.write_bytes(handoff.read_bytes() + b"\n## Ours\n")

    code, out = _run(project, capsys, DRY_RUN, "--reseed")

    assert code == 0, out
    assert _action_blocks(out, DRY_PREFIX) == [(OVERWRITTEN_OWNED, [HANDOFF])], out

    code, out = _run(project, capsys, "--force", "--diff")

    assert code == 0, out
    assert scaffold.kit_new_relative(HANDOFF) in out, out
    assert _action_blocks(out) == [], out
    assert _diff_lines(out) == [] and "(before)" not in out, out


def test_all_four_blocks_in_order_counted_and_ascii(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-17 (NFR-03, NFR-04): each block's size equals its
    count, and every line after the first is ASCII and holds no absolute path."""
    absent = next(
        relative
        for relative, item in _planned().items()
        if item.kind == "managed"
        and relative.startswith(".ai/templates/")
        and relative != DESIGN
    )
    _plant(project, DESIGN, b"ours\n")
    (project / absent).unlink()
    _plant(project, AGENTS, "# Ours — our own\n".encode())
    (project / CLAUDE).unlink()

    code, out = _run(project, capsys, "--force", "--reseed")

    assert code == 0, out
    blocks = _action_blocks(out)
    assert blocks == [
        (WRITTEN, [absent]),
        (SEEDED, [CLAUDE]),
        (OVERWRITTEN_MANAGED, [DESIGN]),
        (OVERWRITTEN_OWNED, [AGENTS]),
    ], out
    sizes = {which: len(files) for which, files in blocks}
    written, seeded, overwritten, _ = _counts(out)
    assert (written, seeded) == (sizes[WRITTEN], sizes[SEEDED])
    assert overwritten == sizes[OVERWRITTEN_MANAGED] + sizes[OVERWRITTEN_OWNED]
    body = out.split("\n", 1)[1]
    assert body.isascii(), body
    assert str(project) not in body and not _ABSOLUTE_PATH_RE.search(body), body


def test_each_heading_names_its_action_and_its_owner() -> None:
    """scaffold-report-names-files#TC-17, the headings: two swapped would pass every other case."""
    words = {
        WRITTEN: ("written", "kit-managed"),
        SEEDED: ("seeded", "project-owned"),
        OVERWRITTEN_MANAGED: ("overwritten", "kit-managed"),
        OVERWRITTEN_OWNED: ("overwritten", "project-owned"),
    }
    for which, heading in _headings().items():
        action, owner = words[which]
        assert heading.startswith(f"{action} {{count}} "), heading
        assert owner in heading and heading.endswith(":"), heading
        assert heading.isascii() and heading.count("{") == 1, heading


# --- C-2: a run with nothing to write keeps its report ---------------------------------------


def test_a_run_with_nothing_to_write_prints_the_two_lines_it_printed_before(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-05 (AC-05, NFR-01). Green at the base: the control."""
    code, out = _run(project, capsys)

    assert code == 0
    assert out == (
        f"lemmi-ai-kit {__version__} scaffold -> {project.resolve()}\n"
        f"written: 0  seeded: 0  overwritten: 0  unchanged: {len(_planned())}\n"
    )


def test_diff_where_nothing_is_overwritten_adds_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-20."""
    code, plain = _run(project, capsys, "--force")
    assert code == 0 and "overwritten: 0" in plain, plain

    code, out = _run(project, capsys, "--force", "--diff")

    assert code == 0, out
    assert out == plain


# --- C-3: the diff shows what an overwrite replaces ------------------------------------------


def test_a_dry_run_diff_shows_the_adopters_lines_as_removed(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-06 (AC-06)."""
    _plant(project, AGENTS, b"# Our own instructions\nour own rule\n")
    before = _snapshot(project)
    kit_lines = _planned()[AGENTS].content.decode("utf-8").splitlines()

    code, out = _run(project, capsys, DRY_RUN, "--reseed", "--diff")

    assert code == 0, out
    diffs = _diffs(out, DRY_PREFIX)
    assert list(diffs) == [AGENTS], out
    assert diffs[AGENTS][0] == f"+++ {AGENTS} (after)", out
    for line in ("# Our own instructions", "our own rule"):
        assert line not in kit_lines
        assert f"-{line}" in diffs[AGENTS], out
    assert _snapshot(project) == before


def test_a_real_run_diff_shows_the_text_it_replaced(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-07 (AC-07)."""
    _plant(project, DESIGN, b"our own design\n")

    code, out = _run(project, capsys, "--force", "--diff")

    assert code == 0, out
    assert "-our own design" in _diffs(out)[DESIGN], out
    assert (project / DESIGN).read_bytes() == _planned()[DESIGN].content


def test_a_linked_file_is_in_the_skipped_link_block_only(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-14 (AC-13). At the base it is red only as argparse's
    exit 2 for `--diff`; the mutant that reads the bytes before the link check shows it bites."""
    _plant(project, AGENTS, ADOPTER)
    (project / CLAUDE).unlink()
    try:
        os.symlink(AGENTS, project / CLAUDE)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"this system refuses to create a symlink: {exc}")
    assert (project / CLAUDE).is_symlink()

    code, out = _run(project, capsys, "--reseed", "--diff")

    assert code == 0, out
    assert _action_blocks(out) == [(OVERWRITTEN_OWNED, [AGENTS])], out
    assert list(_diffs(out)) == [AGENTS], out
    # `_report` ends where `--diff`'s part begins, so the block stands before the diff.
    linked = f"\n  - {CLAUDE}: {cli.LINK_REASON_TEXTS['symbolic link']}\n"
    assert linked in _report(out), out
    assert (project / CLAUDE).is_symlink()


# --- C-4: --diff where nothing can be overwritten --------------------------------------------


@pytest.mark.parametrize(
    "flags",
    [("--diff",), ("--diff", DRY_RUN), ("--diff", "--print-skills-index")],
    ids=["alone", "dry-run", "print-skills-index"],
)
def test_diff_without_force_or_reseed_is_refused(
    project: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """scaffold-report-names-files#TC-08 (AC-08). The base said "unrecognized arguments"."""
    _plant(project, DESIGN, b"ours\n")
    before = _snapshot(project)

    code, out = _run(project, capsys, *flags)

    assert code == 2, out
    assert "--force" in out and "--reseed" in out, out
    assert "unrecognized arguments" not in out, out
    assert _snapshot(project) == before


# --- C-5: text the diff must carry or explain ------------------------------------------------


def test_a_line_outside_ascii_arrives_as_its_own_utf8_bytes_under_cp1252(
    project: Path,
) -> None:
    """scaffold-report-names-files#TC-09 (AC-09, NFR-03). capsys captures in UTF-8, so only a
    real process whose output encoding is cp1252 can show it."""
    line = "# Правила — наші"
    _plant(project, AGENTS, line.encode("utf-8") + b"\n")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONDONTWRITEBYTECODE": "1"}

    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", "scaffold", str(project)]
        + [DRY_RUN, "--reseed", "--diff"],
        capture_output=True,
        cwd=project,
        env=env,
        check=False,
        timeout=120,
    )

    assert done.returncode == 0, done.stdout + done.stderr
    lines = done.stdout.split(b"\n")
    assert b"-" + line.encode("utf-8") in lines, done.stdout
    heading = (DRY_PREFIX + cli.OVERWRITE_DIFF_HEADING.format(count=1)).encode()
    report = done.stdout.split(b"\n" + heading + b"\n")[0]
    assert report != done.stdout, done.stdout
    after_first = report.split(b"\n", 1)[1]
    assert after_first.isascii() and AGENTS.encode() in after_first, report


def test_a_file_that_is_not_utf8_gets_one_line_with_both_sizes(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-10 (AC-10)."""
    planted = b"\xff\xfe" + "ours".encode("utf-16-le")
    _plant(project, AGENTS, planted)
    kit = _planned()[AGENTS].content

    code, out = _run(project, capsys, "--reseed", "--diff")

    assert code == 0, out
    naming = [line for line in _diff_lines(out) if AGENTS in line]
    assert len(naming) == 1, out
    assert str(len(planted)) in naming[0] and str(len(kit)) in naming[0], naming
    assert "@@" not in "\n".join(_diff_lines(out)), out
    assert (project / AGENTS).read_bytes() == kit


@pytest.mark.parametrize("change", ["crlf", "byte-order-mark", "no-last-newline"])
def test_a_file_whose_text_is_equal_gets_one_line_and_no_hunk(
    project: Path, capsys: pytest.CaptureFixture[str], change: str
) -> None:
    """scaffold-report-names-files#TC-11 (AC-11)."""
    kit = _planned()[DESIGN].content
    changed = {
        "crlf": kit.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"),
        "byte-order-mark": b"\xef\xbb\xbf" + kit,
        "no-last-newline": kit.removesuffix(b"\n"),
    }[change]
    assert changed != kit
    _plant(project, DESIGN, changed)

    code, out = _run(project, capsys, DRY_RUN, "--force", "--diff")

    assert code == 0, out
    assert _action_blocks(out, DRY_PREFIX) == [(OVERWRITTEN_MANAGED, [DESIGN])], out
    diff = _diff_lines(out, DRY_PREFIX)
    assert len([line for line in diff if DESIGN in line]) == 1, out
    assert not any(line.startswith("@@ ") for line in diff), out


def test_control_characters_are_shown_as_their_escapes(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-12 (AC-12): an escape character and a no-break space
    escaped, a tab as it is."""
    _plant(project, DESIGN, "a\x1b[2Jb\tc d\n".encode())

    code, out = _run(project, capsys, DRY_RUN, "--force", "--diff")

    assert code == 0, out
    assert "-a\\x1b[2Jb\tc\\xa0d" in _diffs(out, DRY_PREFIX)[DESIGN], out
    assert "\x1b" not in out and " " not in out


# --- C-6: the diff is whole, for each file, and cheap ----------------------------------------


def test_two_diffs_each_whole_in_plan_order_and_in_time(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-report-names-files#TC-13 (NFR-04, NFR-05, D-06). The kit's AGENTS.md 80 times
    over, beside a second file: the planted lines, less the removed ones, plus the added
    ones, are the kit's lines, so a cut diff, or one left out for a later or a large file,
    fails here."""
    kit = _planned()[AGENTS].content
    planted = kit * 80
    _plant(project, AGENTS, planted)
    _plant(project, DESIGN, b"our own design\n")

    start = time.perf_counter()
    code, out = _run(project, capsys, DRY_RUN, "--force", "--reseed", "--diff")
    elapsed = time.perf_counter() - start

    assert code == 0, out[:2000]
    assert elapsed < 5.0, f"{elapsed:.2f} s"
    diffs = _diffs(out, DRY_PREFIX)
    assert list(diffs) == [DESIGN, AGENTS]
    body = diffs[AGENTS][1:]
    removed = Counter(line[1:] for line in body if line.startswith("-"))
    added = Counter(line[1:] for line in body if line.startswith("+"))
    theirs = Counter(planted.decode("utf-8").split("\n")[:-1])
    ours = Counter(kit.decode("utf-8").split("\n")[:-1])
    assert not removed - theirs
    assert theirs - removed + added == ours


# --- the usage command's help names the scaffold's file (CH-01) -------------------------------


def test_the_usage_help_names_the_self_ignoring_file_the_scaffold_plans(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """scaffold-report-names-files#CH-01. The ledger's refusal names the scaffold's file for
    `.ai/usage/`, while the help named only the line to add to .gitignore; it names that
    file now too. The path is the plan's, so a help that names another file, or none, fails."""
    planned = [
        relative
        for relative in _planned()
        if relative == f"{usage_ledger.IGNORE_LINE}.gitignore"
    ]
    assert len(planned) == 1, list(_planned())

    with pytest.raises(SystemExit) as exited:
        main(["usage", "--help"])

    assert exited.value.code == 0
    assert planned[0] in capsys.readouterr().out
