"""The scaffold never writes through a link or to a path that resolves outside the project.

A write the scaffold would make (written, overwritten, seeded, kept-kit-new) to a path that
is a symbolic link, a dangling one included, that is a hard link, or that resolves outside the
project through a parent folder that is a link, is not made: the file is listed in the
report's skipped-link block with its reason instead. So is one under a parent link that leads to
no folder, and the CLAUDE.md that AGENTS.md is a link to, whose import would name itself. A path the run would not write is not
checked, so a plain run over a CLAUDE.md that links to AGENTS.md keeps the base's report
(`tests/test_scaffold_foreign_seeds.py`), and a parent link that stays inside the project is
followed. Every write goes to a temporary file beside its destination and then replaces it,
so a failed write leaves the old bytes and no temporary file.

Each case plants its links in pytest's temporary folders, asserts the plant before the run,
and drives the real `scaffold` function or the real command in-process. Expected bytes come
from `scaffold.plan`, never from the run's output. The block's heading and its reason texts
are the code's constants, read when a case runs, so a case judges which file the block lists
and with which reason, never a sentence's wording. A symlink case skips where the system
refuses to make one; a permission case skips as root, which ignores mode bits, and on
Windows, whose permission model differs.
"""

from __future__ import annotations

import errno
import os
import re
import stat
import sys
from pathlib import Path

import pytest

from lemmi_ai_kit import cli, scaffold
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import load_manifest

AGENTS = "AGENTS.md"
CLAUDE = "CLAUDE.md"
DESIGN = ".ai/templates/design.md"
MANAGED = ".ai/tmp/.gitignore"
REQUIREMENTS = ".ai/templates/requirements.md"
HANDOFF = ".ai/templates/handoff.md"
HANDOFF_KIT_NEW = ".ai/templates/handoff.md.kit-new"
CHANGELOG = ".ai/ai-changelog.md"
TEMPLATES = ".ai/templates"
DRY_RUN = "--dry-run"
DRY_PREFIX = "[dry-run] "
TEMPORARY_SUFFIX = ".lemmi-tmp"

ADOPTER = b"# Our own instructions\n\nWritten by the project, not the kit.\n"
OUTSIDE_BYTES = b"a file outside the project, which no run may change\n"
EDIT = b"\n## Our own section\n"

SYMBOLIC: scaffold.LinkReason = "symbolic link"
HARD: scaffold.LinkReason = "hard link"
OUTSIDE: scaffold.LinkReason = "outside the project"
LOOP: scaffold.LinkReason = "link loop"
BROKEN: scaffold.LinkReason = "broken link"
READ_AS_AGENTS: scaffold.LinkReason = "read as AGENTS.md"

# The pattern `tests/test_cli.py` reads an absolute path with: a drive letter or a leading
# slash that does not continue a word or a relative path.
_ABSOLUTE_PATH_RE = re.compile(r"(?<![\w.])(?:[A-Za-z]:[\\/]|/)")
_COUNTS_RE = re.compile(
    r"written: (\d+)  seeded: (\d+)  overwritten: (\d+)  unchanged: (\d+)"
)


def _planned() -> dict[str, bytes]:
    """Every file the scaffold plans, in plan order, with the bytes it would write."""
    return {item.relative: item.content for item in scaffold.plan(load_manifest())}


def _planned_ai() -> list[str]:
    """The planned files under `.ai/`, in plan order; never empty, or the cases prove nothing."""
    planned = [relative for relative in _planned() if relative.startswith(".ai/")]
    assert planned, "the plan holds no .ai/ file"
    return planned


def _symlink(target: str | Path, link: Path, *, folder: bool = False) -> None:
    """Make `link` a symbolic link to `target`; skip where the system refuses one."""
    try:
        os.symlink(target, link, target_is_directory=folder)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"this system refuses to create a symlink: {exc}")


def _plant(root: Path, relative: str, content: bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _first_run(root: Path) -> None:
    """Scaffold `root` once: the project the kit seeded."""
    root.mkdir(parents=True, exist_ok=True)
    scaffold.scaffold(root, load_manifest())


def _run(
    root: Path, capsys: pytest.CaptureFixture[str], *flags: str
) -> tuple[int, str]:
    code = main(["scaffold", str(root), *flags])
    return code, capsys.readouterr().out


def _result(report: scaffold.Report, relative: str) -> scaffold.FileResult:
    found = [result for result in report.results if result.relative == relative]
    assert len(found) == 1, f"{relative}: {found}"
    return found[0]


def _skipped_link_block(out: str, prefix: str = "") -> list[str] | None:
    """The skipped-link block's lines, heading first, or None when the report prints none.

    The block is the one whose heading is the code's heading for its own count of items, and
    it must be the report's last: it is printed after every other block (spec, Technical
    Approach 5), so every earlier block keeps its place.
    """
    blocks = out.split("\n\n")[1:]
    for number, block in enumerate(blocks):
        heading, *items = block.splitlines()
        if heading != prefix + cli.SKIPPED_LINKS_HEADING.format(count=len(items)):
            continue
        assert number == len(blocks) - 1, f"the skipped-link block is not last:\n{out}"
        return block.splitlines()
    return None


def _skipped_links(out: str, prefix: str = "") -> list[str] | None:
    """The skipped-link block's items, as printed after the bullet, or None with no block."""
    lines = _skipped_link_block(out, prefix)
    if lines is None:
        return None
    items = lines[1:]
    assert all(item.startswith("  - ") for item in items), lines
    return [item.removeprefix("  - ") for item in items]


def _item(relative: str, reason: scaffold.LinkReason) -> str:
    return f"{relative}: {cli.LINK_REASON_TEXTS[reason]}"


def _tree(root: Path) -> dict[str, tuple[str, bytes]]:
    """Every entry under `root`, links not followed: a link's target, a file's bytes."""
    entries: dict[str, tuple[str, bytes]] = {}
    for folder, names, files in os.walk(root):
        for name in [*names, *files]:
            path = Path(folder) / name
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                entries[relative] = ("link", os.fsencode(os.readlink(path)))
            elif path.is_dir():
                entries[relative] = ("folder", b"")
            else:
                entries[relative] = ("file", path.read_bytes())
    return entries


def _temporary_files(root: Path) -> list[str]:
    """Every file under `root` named as the scaffold names a temporary file, links not followed."""
    return sorted(
        (Path(folder) / name).relative_to(root).as_posix()
        for folder, _names, files in os.walk(root)
        for name in files
        if name.endswith(TEMPORARY_SUFFIX)
    )


def _ignores_mode_bits() -> bool:
    """Root ignores a file's mode bits, and Windows has another permission model."""
    if sys.platform == "win32":
        return True
    return os.geteuid() == 0


_MODE_BITS = pytest.mark.skipif(
    _ignores_mode_bits(),
    reason="root ignores mode bits, and Windows has another permission model",
)


def _linked_pair(root: Path) -> None:
    """AGENTS.md holds the adopter's text and CLAUDE.md is a symlink to it, as `ln -s` makes."""
    _plant(root, AGENTS, ADOPTER)
    _symlink(AGENTS, root / CLAUDE)
    assert os.path.islink(root / CLAUDE)
    assert os.readlink(root / CLAUDE) == AGENTS
    assert not os.path.islink(root / AGENTS)


# --- a seed reached through a symlink ---------------------------------------------------------


def test_reseed_writes_agents_md_and_skips_the_claude_md_symlink_to_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-01. The base wrote AGENTS.md, then CLAUDE.md's bytes through the link into it."""
    _linked_pair(tmp_path)

    code, out = _run(tmp_path, capsys, "--reseed")

    assert (tmp_path / AGENTS).read_bytes() == _planned()[AGENTS]
    assert os.path.islink(tmp_path / CLAUDE)
    assert os.readlink(tmp_path / CLAUDE) == AGENTS
    assert code == 0
    assert _skipped_links(out) == [_item(CLAUDE, SYMBOLIC)], out


def test_a_dry_run_lists_the_symlink_it_would_skip_and_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-07. The base's dry run said nothing of the link its real run writes through."""
    _linked_pair(tmp_path)
    before = _tree(tmp_path)
    assert {AGENTS, CLAUDE} <= set(before)

    code, out = _run(tmp_path, capsys, DRY_RUN, "--reseed")

    assert _tree(tmp_path) == before
    assert code == 0
    assert _skipped_links(out, DRY_PREFIX) == [_item(CLAUDE, SYMBOLIC)], out


def test_reseed_does_not_write_through_an_agents_md_symlink_that_leaves_the_project(
    tmp_path: Path,
) -> None:
    """scaffold-link-safe-writes#TC-14. A seed symlinked to a file outside: the outside file keeps its bytes."""
    root = tmp_path / "project"
    outside = _plant(tmp_path, "outside/AGENTS.md", OUTSIDE_BYTES)
    root.mkdir()
    _symlink(outside, root / AGENTS)
    assert os.path.islink(root / AGENTS)

    report = scaffold.scaffold(root, load_manifest(), reseed=True)

    assert outside.read_bytes() == OUTSIDE_BYTES
    assert os.path.islink(root / AGENTS)
    result = _result(report, AGENTS)
    assert (result.action, result.link_reason) == ("skipped-link", SYMBOLIC)


# --- AGENTS.md is the link, CLAUDE.md the file -------------------------------------------------


@pytest.mark.parametrize("absolute", [False, True])
@pytest.mark.parametrize("held", ["the project's own text", "the kit's AGENTS.md"])
def test_reseed_keeps_the_claude_md_that_agents_md_is_a_link_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], held: str, absolute: bool
) -> None:
    """The base wrote `@AGENTS.md` into CLAUDE.md, so the AGENTS.md that links to it held only an
    import of itself and the project's instructions were gone. With the kit's own AGENTS.md in the
    file, AGENTS.md counts as unchanged, and the import would still replace it."""
    kits = held == "the kit's AGENTS.md"
    text = _planned()[AGENTS] if kits else ADOPTER
    _plant(tmp_path, CLAUDE, text)
    _symlink(tmp_path / CLAUDE if absolute else CLAUDE, tmp_path / AGENTS)
    assert os.path.samefile(tmp_path / AGENTS, tmp_path / CLAUDE)

    code, out = _run(tmp_path, capsys, "--reseed")

    assert (tmp_path / CLAUDE).read_bytes() == text
    assert os.path.islink(tmp_path / AGENTS)
    expected = [] if kits else [_item(AGENTS, SYMBOLIC)]
    expected.append(_item(CLAUDE, READ_AS_AGENTS))
    assert (code, _skipped_links(out)) == (0, expected), out
    code, out = _run(tmp_path, capsys, "--reseed", DRY_RUN)
    assert (code, _skipped_links(out, DRY_PREFIX)) == (0, expected), out


def test_reseed_keeps_the_claude_md_that_agents_md_links_to_in_other_letter_case(
    tmp_path: Path,
) -> None:
    """On a disk that ignores letter case, a link to `claude.md` leads to CLAUDE.md."""
    if not _ignores_letter_case(tmp_path):
        pytest.skip("this disk tells letter case apart, so the layout cannot be made")
    _plant(tmp_path, CLAUDE, ADOPTER)
    _symlink(CLAUDE.lower(), tmp_path / AGENTS)

    report = scaffold.scaffold(tmp_path, load_manifest(), reseed=True)

    assert (tmp_path / CLAUDE).read_bytes() == ADOPTER
    assert _result(report, CLAUDE).link_reason == READ_AS_AGENTS


@pytest.mark.parametrize(
    "folder_too", [False, True], ids=["the name", "the folder and the name"]
)
def test_a_first_run_makes_no_claude_md_that_agents_md_links_to_in_other_letters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder_too: bool
) -> None:
    """AGENTS.md links to `claude.md`, which is not there yet, on a disk that ignores letter case:
    the CLAUDE.md of a first run would be that very file, and import itself."""
    root = tmp_path / "project"
    root.mkdir()
    if not _ignores_letter_case(tmp_path):
        pytest.skip("this disk tells letter case apart, so the layout cannot be made")
    end = str(tmp_path / "PROJECT" / "claude.md") if folder_too else CLAUDE.lower()
    _symlink(end, root / AGENTS)

    code, out = _run(root, capsys)

    assert not os.path.lexists(root / CLAUDE)
    assert code == 0
    assert _skipped_links(out) == [
        _item(AGENTS, SYMBOLIC),
        _item(CLAUDE, READ_AS_AGENTS),
    ], out


def test_a_first_run_makes_no_claude_md_that_agents_md_already_links_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AGENTS.md links to a CLAUDE.md that is not there yet: the base made it, and AGENTS.md then
    held an import of itself."""
    _symlink(CLAUDE, tmp_path / AGENTS)

    code, out = _run(tmp_path, capsys)

    assert not os.path.lexists(tmp_path / CLAUDE)
    assert code == 0
    assert _skipped_links(out) == [
        _item(AGENTS, SYMBOLIC),
        _item(CLAUDE, READ_AS_AGENTS),
    ], out


def test_reseed_writes_claude_md_where_agents_md_links_to_another_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control: AGENTS.md is a link, but not to CLAUDE.md, so the import names another file."""
    _plant(tmp_path, "docs/rules.md", ADOPTER)
    _symlink(os.path.join("docs", "rules.md"), tmp_path / AGENTS)
    _plant(tmp_path, CLAUDE, ADOPTER)

    code, out = _run(tmp_path, capsys, "--reseed")

    assert (tmp_path / CLAUDE).read_bytes() == _planned()[CLAUDE]
    assert (tmp_path / "docs" / "rules.md").read_bytes() == ADOPTER
    assert (code, _skipped_links(out)) == (0, [_item(AGENTS, SYMBOLIC)]), out


# --- a hard-linked pair ----------------------------------------------------------------------


def test_reseed_skips_both_names_of_a_hard_linked_pair(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-02. Neither name is the real one, and a replace would split the pair."""
    _plant(tmp_path, AGENTS, ADOPTER)
    os.link(tmp_path / AGENTS, tmp_path / CLAUDE)
    assert os.stat(tmp_path / AGENTS).st_nlink == 2
    assert os.stat(tmp_path / CLAUDE).st_nlink == 2

    code, out = _run(tmp_path, capsys, "--reseed")

    assert os.path.samefile(tmp_path / AGENTS, tmp_path / CLAUDE)
    assert (tmp_path / AGENTS).read_bytes() == ADOPTER
    assert code == 0
    assert _skipped_links(out) == [_item(AGENTS, HARD), _item(CLAUDE, HARD)], out


# --- a dangling symlink at a planned path -----------------------------------------------------


def test_a_dangling_symlink_at_a_planned_path_creates_nothing_at_its_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-03. The base created the link's target wherever it pointed."""
    root = tmp_path / "project"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    absent = elsewhere / "design.md"
    (root / TEMPLATES).mkdir(parents=True)
    _symlink(absent, root / DESIGN)
    assert os.path.lexists(root / DESIGN)
    assert not os.path.exists(root / DESIGN)

    code, out = _run(root, capsys)

    assert not os.path.lexists(absent)
    assert code == 0
    assert _skipped_links(out) == [_item(DESIGN, SYMBOLIC)], out


# --- `.ai` linked outside the project, every writing mode ------------------------------------


def _ai_linked_outside(tmp_path: Path) -> tuple[Path, Path]:
    """A project whose `.ai` is a symlink to an empty folder outside it: (project, outside)."""
    root = tmp_path / "project"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    _symlink(outside, root / ".ai", folder=True)
    assert os.path.islink(root / ".ai")
    assert list(outside.iterdir()) == []
    return root, outside


@pytest.mark.parametrize("flags", [(), ("--force",), ("--reseed",)])
def test_no_file_is_written_into_an_ai_folder_linked_outside_the_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """scaffold-link-safe-writes#TC-04. The base wrote every absent .ai/ file into the outside folder."""
    root, outside = _ai_linked_outside(tmp_path)

    code, out = _run(root, capsys, *flags)

    assert list(outside.iterdir()) == []
    assert code == 0
    assert _skipped_links(out) == [
        _item(relative, OUTSIDE) for relative in _planned_ai()
    ], out


def test_the_skipped_link_block_is_ascii_and_prints_no_absolute_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-13: every line of the block, which follows the report's first line."""
    root, outside = _ai_linked_outside(tmp_path)

    _code, out = _run(root, capsys)

    lines = _skipped_link_block(out)
    assert lines is not None and len(lines) > 1, out
    for line in lines:
        assert line.isascii(), line
        assert str(outside) not in line and str(outside.resolve()) not in line, line
        assert str(root) not in line and str(root.resolve()) not in line, line
        assert not _ABSOLUTE_PATH_RE.search(line), line


def test_a_skipped_file_is_in_no_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-21. The counts line counts only what the run wrote or left
    unchanged: with every .ai/ file skipped, it counts the files outside .ai/ and nothing more."""
    root, _outside = _ai_linked_outside(tmp_path)
    elsewhere = [
        item
        for item in scaffold.plan(load_manifest())
        if not item.relative.startswith(".ai/")
    ]
    expected = (
        sum(1 for item in elsewhere if item.kind != "seed"),
        sum(1 for item in elsewhere if item.kind == "seed"),
        0,
        0,
    )

    code, out = _run(root, capsys)

    assert code == 0
    counts = _COUNTS_RE.search(out)
    assert counts is not None, out
    assert tuple(int(number) for number in counts.groups()) == expected, out
    assert len(_skipped_links(out) or []) == len(_planned_ai()), out


# --- a parent link that loops -----------------------------------------------------------------


def test_a_parent_link_that_loops_is_named_as_a_loop(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-23. `.ai/templates` links to itself: each file under it is
    listed as under a link that loops, not as outside the project, and every other file is written."""
    (tmp_path / ".ai").mkdir()
    _symlink("templates", tmp_path / TEMPLATES, folder=True)
    assert os.path.islink(tmp_path / TEMPLATES)
    with pytest.raises(OSError):
        os.stat(tmp_path / TEMPLATES)
    looped = [
        relative for relative in _planned() if relative.startswith(f"{TEMPLATES}/")
    ]
    assert looped, "the plan holds no file under .ai/templates/"

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _skipped_links(out) == [_item(relative, LOOP) for relative in looped], out
    assert os.path.islink(tmp_path / TEMPLATES)
    others = [relative for relative in _planned() if relative not in looped]
    assert [
        relative for relative in others if not (tmp_path / relative).is_file()
    ] == []


def test_a_chain_of_parent_links_too_deep_to_follow_is_skipped_as_a_loop_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The system gives a chain of links that is only too long the same error as a loop, so the two
    share one reason. 41 links are one more than Linux follows and nine more than macOS does; where a
    system follows them all, such as Windows, the chain is no such case."""
    (tmp_path / "ai").mkdir()
    before = "ai"
    for number in range(40):
        _symlink(before, tmp_path / f"link-{number}", folder=True)
        before = f"link-{number}"
    _symlink(before, tmp_path / ".ai", folder=True)
    if (tmp_path / ".ai").exists():
        pytest.skip("this system follows a chain of 41 links")

    code, out = _run(tmp_path, capsys)

    assert code == 0
    assert _skipped_links(out) == [_item(name, LOOP) for name in _planned_ai()], out
    assert list((tmp_path / "ai").iterdir()) == []


class _LoopOnWindows(OSError):
    """What Windows raises for a link that loops: no `ELOOP`, but a number of its own."""

    winerror = 1921


def test_a_parent_link_that_loops_is_named_as_a_loop_where_windows_says_so(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / ".ai").mkdir()
    _symlink("templates", tmp_path / TEMPLATES, folder=True)
    real = os.stat

    def as_windows(path: str | Path, **options: bool) -> os.stat_result:
        try:
            return real(path, **options)
        except OSError as error:
            if error.errno != errno.ELOOP:
                raise
            raise _LoopOnWindows(errno.EINVAL, "cannot be resolved") from None

    # Replaces code, as a stand-in for a system that is not here: only the error of a loop differs.
    monkeypatch.setattr(os, "stat", as_windows)
    code, out = _run(tmp_path, capsys)

    looped = [name for name in _planned() if name.startswith(f"{TEMPLATES}/")]
    assert code == 0 and looped, out
    assert _skipped_links(out) == [_item(name, LOOP) for name in looped], out


# --- a parent link that leads to no folder ------------------------------------------------------


@pytest.mark.parametrize("linked", [".ai", TEMPLATES])
def test_a_folders_link_to_a_file_is_reported_where_windows_does_not_resolve_it(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    linked: str,
) -> None:
    """Windows resolves no path through a link of the folder kind that leads to a file. The base
    ended there with the system's error, which names no link."""
    end = tmp_path / "moved"
    end.write_bytes(ADOPTER)
    (tmp_path / linked).parent.mkdir(exist_ok=True)
    _symlink(end, tmp_path / linked, folder=True)
    real = os.path.realpath

    def as_windows(path: str | Path, *, strict: bool = False) -> str:
        if (tmp_path / linked) in Path(path).parents:
            raise NotADirectoryError(errno.ENOTDIR, "The directory name is invalid")
        return real(path, strict=strict)

    # Replaces code, as a stand-in for a system that is not here: only such a path raises.
    monkeypatch.setattr(os.path, "realpath", as_windows)
    code, out = _run(tmp_path, capsys)

    under = [name for name in _planned() if name.startswith(f"{linked}/")]
    assert code == 0 and under, out
    assert _skipped_links(out) == [_item(name, BROKEN) for name in under], out
    assert end.read_bytes() == ADOPTER


@pytest.mark.parametrize("linked", [".ai", TEMPLATES])
@pytest.mark.parametrize("target", ["nothing", "a file"])
def test_a_parent_link_that_leads_to_no_folder_is_reported_and_the_run_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], linked: str, target: str
) -> None:
    """The base ended with the bare system error `File exists`, for `.ai/templates` after a part of
    the files was written, and its dry run promised to write all of them."""
    end = tmp_path / "moved"
    if target == "a file":
        end.write_bytes(ADOPTER)
    (tmp_path / linked).parent.mkdir(exist_ok=True)
    _symlink(end, tmp_path / linked, folder=True)
    assert os.path.islink(tmp_path / linked) and not os.path.isdir(tmp_path / linked)
    under = [name for name in _planned() if name.startswith(f"{linked}/")]
    assert under, f"the plan holds no file under {linked}/"

    code, out = _run(tmp_path, capsys)

    assert code == 0, out
    if target == "a file":
        assert end.read_bytes() == ADOPTER
    else:
        assert not os.path.lexists(end)
    written = {name for name in _planned() if (tmp_path / name).is_file()}
    assert written == set(_planned()) - set(under)
    expected = [_item(name, BROKEN) for name in under]
    assert _skipped_links(out) == expected, out
    code, out = _run(tmp_path, capsys, DRY_RUN)
    assert (code, _skipped_links(out, DRY_PREFIX)) == (0, expected), out


# --- `.ai` linked inside the project, the control ---------------------------------------------


def test_an_ai_folder_linked_inside_the_project_is_followed(tmp_path: Path) -> None:
    """scaffold-link-safe-writes#TC-05. Green at the base too: a team may keep `.ai/` under another folder."""
    (tmp_path / "config" / "ai").mkdir(parents=True)
    _symlink(os.path.join("config", "ai"), tmp_path / ".ai", folder=True)
    assert os.path.islink(tmp_path / ".ai")

    report = scaffold.scaffold(tmp_path, load_manifest())

    planned = _planned_ai()
    placed = [
        relative
        for relative in planned
        if (tmp_path / "config" / "ai" / relative.removeprefix(".ai/")).is_file()
    ]
    assert placed == planned
    assert [r.relative for r in report.results if r.action == "skipped-link"] == []


def _ignores_letter_case(folder: Path) -> bool:
    """Whether the disk under `folder` takes two spellings that differ only in letter case
    for one name, as macOS and Windows disks do by default."""
    probe = folder / "Case-Probe"
    probe.touch()
    try:
        return (folder / "cASE-pROBE").exists()
    finally:
        probe.unlink()


@pytest.mark.parametrize("flags", [(DRY_RUN,), ()])
def test_a_file_in_the_place_of_a_folder_stops_a_run_only_where_the_run_would_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """Behind a link that leaves the project the run writes nothing, whatever is there, so it goes
    on. A link that stays inside is followed, and the same file there stops it."""
    root, outside = tmp_path / "project", tmp_path / "outside"
    for folder in (root / "kept", outside):
        _plant(folder, "templates", OUTSIDE_BYTES)
    _symlink(outside, root / ".ai", folder=True)
    code, out = _run(root, capsys, *flags)
    prefix = DRY_PREFIX if flags else ""
    assert code == 0, out
    assert _skipped_links(out, prefix) == [_item(r, OUTSIDE) for r in _planned_ai()]

    os.unlink(root / ".ai")
    _symlink("kept", root / ".ai", folder=True)
    before = _tree(root)
    code, out = _run(root, capsys, *flags)
    assert code == 2, out
    needed = f"error: could not measure: {TEMPLATES}: a folder is needed here. "
    assert out.startswith(needed), out
    assert _tree(root) == before


def test_an_ai_folder_linked_inside_by_other_letter_case_is_followed(
    tmp_path: Path,
) -> None:
    """scaffold-link-safe-writes#TC-24. On a disk that ignores letter case, `.ai` linked by an
    absolute path that spells the project folder in other letters still lands inside it."""
    if not _ignores_letter_case(tmp_path):
        pytest.skip("this disk tells letter case apart, so the layout cannot be made")
    root = tmp_path / "Project"
    (root / "config" / "ai").mkdir(parents=True)
    spelled = tmp_path / "pROJECT" / "config" / "ai"
    assert spelled.name == "ai" and spelled.parent.parent.name != root.name
    assert os.path.samefile(spelled, root / "config" / "ai")
    _symlink(spelled, root / ".ai", folder=True)
    assert os.path.islink(root / ".ai")

    report = scaffold.scaffold(root, load_manifest())

    planned = _planned_ai()
    placed = [
        relative
        for relative in planned
        if (root / "config" / "ai" / relative.removeprefix(".ai/")).is_file()
    ]
    assert placed == planned
    assert [r.relative for r in report.results if r.action == "skipped-link"] == []


# --- the path written is a symlink ------------------------------------------------------------


def _edited_handoff(root: Path) -> None:
    """A scaffolded project whose hand-off template differs from the kit's copy."""
    _first_run(root)
    (root / HANDOFF).write_bytes(_planned()[HANDOFF] + EDIT)


def test_force_does_not_write_the_kits_copy_through_a_kit_new_symlink(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-08. The base wrote the kit's hand-off template into the outside file."""
    twin = tmp_path / "twin"
    _edited_handoff(twin)
    control = scaffold.scaffold(twin, load_manifest(), force=True, dry_run=True)
    assert _result(control, HANDOFF).action == "kept-kit-new"

    root = tmp_path / "project"
    _edited_handoff(root)
    outside = _plant(tmp_path, "outside/handoff.md", OUTSIDE_BYTES)
    _symlink(outside, root / HANDOFF_KIT_NEW)
    assert os.path.islink(root / HANDOFF_KIT_NEW)

    code, out = _run(root, capsys, "--force")

    assert outside.read_bytes() == OUTSIDE_BYTES
    assert os.path.islink(root / HANDOFF_KIT_NEW)
    assert code == 0
    assert _skipped_links(out) == [_item(HANDOFF_KIT_NEW, SYMBOLIC)], out


def test_reseed_does_not_overwrite_a_template_through_a_symlink(
    tmp_path: Path,
) -> None:
    """scaffold-link-safe-writes#TC-16. The base overwrote the outside file the template linked to."""
    twin = tmp_path / "twin"
    _first_run(twin)
    (twin / DESIGN).write_bytes(OUTSIDE_BYTES)
    control = scaffold.scaffold(twin, load_manifest(), reseed=True, dry_run=True)
    assert _result(control, DESIGN).action == "overwritten"

    root = tmp_path / "project"
    _first_run(root)
    outside = _plant(tmp_path, "outside/design.md", OUTSIDE_BYTES)
    (root / DESIGN).unlink()
    _symlink(outside, root / DESIGN)
    assert os.path.islink(root / DESIGN)

    report = scaffold.scaffold(root, load_manifest(), reseed=True)

    assert outside.read_bytes() == OUTSIDE_BYTES
    assert os.path.islink(root / DESIGN)
    result = _result(report, DESIGN)
    assert (result.action, result.link_reason) == ("skipped-link", SYMBOLIC)


# --- the base's report where no link is involved ---------------------------------------------


def _every_block_project(root: Path) -> None:
    """A scaffolded project whose plain run prints each of the base's blocks a plain run can
    print: an edited managed file, two edited templates, an edited seed kept, and
    an AGENTS.md of the adopter's own, kept and diagnosed."""
    _first_run(root)
    (root / MANAGED).write_bytes(_planned()[MANAGED] + EDIT)
    (root / REQUIREMENTS).write_bytes(_planned()[REQUIREMENTS] + EDIT)
    (root / HANDOFF).write_bytes(_planned()[HANDOFF] + EDIT)
    (root / CHANGELOG).write_bytes(_planned()[CHANGELOG] + EDIT)
    (root / AGENTS).write_bytes(ADOPTER)


def test_the_skipped_link_block_comes_after_every_block_the_base_prints(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-19: the blocks before it are the twin's, unmoved.

    The twin writes the design template, which the project's link keeps from being written,
    so the twin's report alone opens with the block of new kit files that names it
    (scaffold-report-names-files#NFR-01, its CH-02); every block after that one is compared.
    """
    twin = tmp_path / "twin"
    _every_block_project(twin)
    (twin / DESIGN).unlink()
    _code, twin_out = _run(twin, capsys)
    twin_blocks = twin_out.rstrip("\n").split("\n\n")[1:]
    assert twin_blocks[0] == f"{cli.WRITTEN_HEADING.format(count=1)}\n  - {DESIGN}"
    twin_blocks = twin_blocks[1:]
    assert len(twin_blocks) >= 4, twin_out

    root = tmp_path / "project"
    _every_block_project(root)
    (root / DESIGN).unlink()
    _symlink(tmp_path / "absent.md", root / DESIGN)
    assert os.path.lexists(root / DESIGN) and not os.path.exists(root / DESIGN)

    code, out = _run(root, capsys)

    assert code == 0
    assert _skipped_links(out) == [_item(DESIGN, SYMBOLIC)], out
    assert out.rstrip("\n").split("\n\n")[1:-1] == twin_blocks, out


def test_force_and_reseed_over_edited_files_print_no_skipped_link_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-10. Files the runs write, and none of them a link."""
    _first_run(tmp_path)
    for relative in (DESIGN, REQUIREMENTS, MANAGED):
        (tmp_path / relative).write_bytes(_planned()[relative] + EDIT)
    (tmp_path / AGENTS).write_bytes(ADOPTER)

    for flag in ("--force", "--reseed"):
        code, out = _run(tmp_path, capsys, flag)
        counts = _COUNTS_RE.search(out)
        assert counts is not None, out
        assert int(counts.group(2)) + int(counts.group(3)) > 0, out
        assert code == 0
        assert _skipped_links(out) is None, out


# --- the atomic write ------------------------------------------------------------------------


def _edited_template(root: Path, relative: str = DESIGN) -> bytes:
    """A scaffolded project with one template edited, which `--reseed` overwrites; returns the edited bytes."""
    _first_run(root)
    edited = _planned()[relative] + EDIT
    (root / relative).write_bytes(edited)
    return edited


@_MODE_BITS
def test_a_folder_that_refuses_new_files_stops_the_write_and_keeps_the_old_bytes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """scaffold-link-safe-writes#TC-09. The base overwrote the template in place; now the write stops."""
    edited = _edited_template(tmp_path)
    (tmp_path / DESIGN).chmod(0o644)
    folder = tmp_path / TEMPLATES
    folder.chmod(0o555)
    try:
        with pytest.raises(PermissionError) as raised:
            scaffold.scaffold(tmp_path, load_manifest(), reseed=True)
        assert Path(str(raised.value.filename)) == tmp_path / DESIGN
        assert (tmp_path / DESIGN).read_bytes() == edited
        assert _temporary_files(folder) == []

        code, out = _run(tmp_path, capsys, "--reseed")

        assert code != 0
        assert Path(DESIGN).name in out and TEMPORARY_SUFFIX not in out, out
        assert (tmp_path / DESIGN).read_bytes() == edited
    finally:
        folder.chmod(0o755)


@_MODE_BITS
def test_an_overwritten_file_keeps_its_mode_and_a_read_only_one_still_stops_the_run(
    tmp_path: Path,
) -> None:
    """scaffold-link-safe-writes#TC-17. The base's refusal of a read-only file is kept, and so is a file's mode."""
    writable = tmp_path / "writable"
    _edited_template(writable)
    (writable / DESIGN).chmod(0o600)

    report = scaffold.scaffold(writable, load_manifest(), reseed=True)

    assert _result(report, DESIGN).action == "overwritten"
    assert (writable / DESIGN).read_bytes() == _planned()[DESIGN]
    assert stat.S_IMODE(os.stat(writable / DESIGN).st_mode) == 0o600

    read_only = tmp_path / "read-only"
    edited = _edited_template(read_only)
    (read_only / DESIGN).chmod(0o444)
    try:
        with pytest.raises(PermissionError):
            scaffold.scaffold(read_only, load_manifest(), reseed=True)
        assert (read_only / DESIGN).read_bytes() == edited
    finally:
        (read_only / DESIGN).chmod(0o644)


def test_a_failed_replace_leaves_the_old_bytes_and_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """scaffold-link-safe-writes#TC-18. The clean-up after a write that fails between the temporary file and the replace."""
    edited = _edited_template(tmp_path)
    seen: list[Path] = []

    def refuse(
        source: str | os.PathLike[str], *_args: object, **_kwargs: object
    ) -> None:
        # Replaces a function to prove a guard bites (AGENTS.md, Testing model): no
        # deterministic setup makes a real replace fail after the temporary file is written.
        # The positive control: the temporary file it was handed exists, and carries the
        # suffix the leftover check below looks for.
        temporary = Path(source)
        assert temporary.is_file(), temporary
        seen.append(temporary)
        raise OSError("the test refuses the replace")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="the test refuses the replace"):
        scaffold.scaffold(tmp_path, load_manifest(), reseed=True)
    monkeypatch.undo()

    assert len(seen) == 1
    assert seen[0].parent == tmp_path / TEMPLATES
    assert seen[0].name.endswith(TEMPORARY_SUFFIX)
    assert not os.path.lexists(seen[0])
    assert (tmp_path / DESIGN).read_bytes() == edited
    assert _temporary_files(tmp_path) == []


def test_an_interrupted_write_leaves_the_old_bytes_and_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """scaffold-link-safe-writes#TC-22. A Ctrl-C between the temporary file and the replace
    removes the temporary file too: its name holds the process id, so no later run would."""
    edited = _edited_template(tmp_path)
    seen: list[Path] = []
    chmod = os.chmod

    def interrupt(path: str | os.PathLike[str], mode: int) -> None:
        # Replaces a function to prove a guard bites (AGENTS.md, Testing model): no
        # deterministic setup delivers a Ctrl-C at this point of a real run. Any other
        # chmod goes through.
        if not str(path).endswith(TEMPORARY_SUFFIX):
            chmod(path, mode)
            return
        assert Path(path).is_file(), path
        seen.append(Path(path))
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "chmod", interrupt)
    with pytest.raises(KeyboardInterrupt):
        scaffold.scaffold(tmp_path, load_manifest(), reseed=True)
    monkeypatch.undo()

    assert len(seen) == 1 and seen[0].parent == tmp_path / TEMPLATES
    assert not os.path.lexists(seen[0])
    assert (tmp_path / DESIGN).read_bytes() == edited
    assert _temporary_files(tmp_path) == []


def test_a_link_at_the_temporary_files_name_is_not_written_through(
    tmp_path: Path,
) -> None:
    """scaffold-link-safe-writes#TC-20: the temporary file is created exclusively, so an
    entry already at its name, a link included, stops the write; it is not removed either,
    because the run did not make it."""
    edited = _edited_template(tmp_path)
    outside = _plant(tmp_path, "outside/held.md", OUTSIDE_BYTES)
    name = f".{Path(DESIGN).name}.{os.getpid()}{TEMPORARY_SUFFIX}"
    planted = tmp_path / TEMPLATES / name
    _symlink(outside, planted)
    assert os.path.islink(planted)

    with pytest.raises(FileExistsError) as raised:
        scaffold.scaffold(tmp_path, load_manifest(), reseed=True)

    assert Path(str(raised.value.filename)) == planted
    assert outside.read_bytes() == OUTSIDE_BYTES
    assert os.path.islink(planted)
    assert (tmp_path / DESIGN).read_bytes() == edited


def test_a_first_scaffold_leaves_no_temporary_file(tmp_path: Path) -> None:
    """scaffold-link-safe-writes#TC-11."""
    report = scaffold.scaffold(tmp_path, load_manifest())

    assert report.count("written", "seeded") > 0
    assert _temporary_files(tmp_path) == []


def test_the_linked_pairs_reseed_leaves_no_temporary_file(tmp_path: Path) -> None:
    """scaffold-link-safe-writes#TC-12. The project of scaffold-link-safe-writes#TC-01 after its run."""
    _linked_pair(tmp_path)

    scaffold.scaffold(tmp_path, load_manifest(), reseed=True)

    assert (tmp_path / AGENTS).read_bytes() == _planned()[AGENTS]
    assert _temporary_files(tmp_path) == []
