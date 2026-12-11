"""Every tracked Python file is type-checked, kept out by an `exclude` entry, or exempt by name.

basedpyright checks only what `[tool.basedpyright]` in `pyproject.toml` lets it read: the folders
`include` names, less the paths `exclude` names. A Python file outside them is not checked, and
nothing says so, so a new script could join that silent set unnoticed. This census puts every file
git tracks with a `.py` or `.pyi` suffix in exactly one class:

- checked: basedpyright reports the type error planted in its copy, and the lists name it (it lies
  under an `include` root, and no `exclude` entry names it);
- excluded: basedpyright does not check it, and an `exclude` entry names it;
- exempt: `EXEMPT` below names it with the reason it stays out, and it is in neither other class.

A file in no class fails the census, and so does an `EXEMPT` entry that names a file now checked,
excluded or no longer tracked, so a reason cannot outlive its file.

TWO INSTRUMENTS. The first reads `include` and `exclude` as written. The second is basedpyright
itself: every tracked Python path is written into a temporary folder, each copy holding one planted
type error, beside a copy of `pyproject.toml`, and the environment's basedpyright runs there once.
A file whose plant it reports is a file it checks, and every file it analysed must show its plant.
The two must agree on "checked" both ways. basedpyright skips every folder whose name starts with a
dot, whatever `include` says; a reading of the lists alone would not show that, so the census
measures the skip instead of modelling it. The copy holds tracked paths only, so an untracked file
in a checkout moves no count.

THE SURFACE IS ASSERTED, NOT ASSUMED. The tracked files are listed twice, by a git pathspec and by
a suffix filter over every tracked file, and the two listings must agree and be non-empty. The
census's numbers (tracked, checked, excluded, exempt, and the files in no class) are in its failure
message, and the checked, excluded and exempt files must add up to the tracked ones.

THE PLANTED CONTROL. The same basedpyright run also holds three synthetic plants at paths no
tracked file takes: one outside every `include` root, one in a dot-folder under the `tests` root,
and a control beside them. The census test reads the control before its verdict, so a run that
could not see a plant never passes it, and the plant test shows both failure classes firing: the
first two land in no class, the dotted one also as named in the lists but skipped by basedpyright,
and the control is checked. That re-probes the dot-folder skip at whatever basedpyright version
`uv.lock` pins.
"""

import json
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import cast

import pytest

pytestmark = pytest.mark.whole_surface

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
PYTHON_SUFFIXES = (".py", ".pyi")

# A tracked Python file that basedpyright does not check and no `exclude` entry names, by its path
# from the repository root, with the reason it stays out. An entry whose file is now checked,
# excluded or untracked fails the census, so the mapping holds only files that need it.
EXEMPT: dict[str, str] = {
    "hatch_build.py": (
        "the wheel build hook imports hatchling, the build backend, which the dev environment "
        "does not install, so every error basedpyright finds in it follows from that unresolved "
        "import; installing hatchling would change uv.lock. tests/test_wheel_build.py runs the "
        "hook, and ruff lints it"
    ),
}

# The type error planted in every copy: one line that the repository's strict settings report
# in a `.py` and a `.pyi` file alike, under one rule.
PLANT = 'PLANTED: int = "planted"\n'
PLANT_RULE = "reportAssignmentType"

# The synthetic plants of the same run, at paths no tracked file takes.
PLANT_OUTSIDE = "synthetic_outside_every_root/planted_outside.py"
PLANT_DOTTED = "tests/.synthetic_dotted/planted_dotted.py"
PLANT_CONTROL = "tests/synthetic_control/planted_control.py"
SYNTHETIC_PLANTS = (PLANT_OUTSIDE, PLANT_DOTTED, PLANT_CONTROL)


def member(value: object, key: str) -> object:
    """`value[key]` for a parsed TOML table or JSON object, and None for anything else."""
    if isinstance(value, dict):
        return cast("dict[str, object]", value).get(key)
    return None


def entry_names(entry: str, path: str) -> bool:
    """Whether a list entry names `path`, as the entry is written: read as a glob (`*` and `?`
    within one part of a path, `**` for any number of parts), it matches the path itself or a
    folder above it."""
    return _parts_match(PurePosixPath(entry).parts, PurePosixPath(path).parts)


def _parts_match(pattern: tuple[str, ...], parts: tuple[str, ...]) -> bool:
    if not pattern:
        return True
    head, rest = pattern[0], pattern[1:]
    if head == "**":
        return any(_parts_match(rest, parts[at:]) for at in range(len(parts) + 1))
    return bool(parts) and fnmatchcase(parts[0], head) and _parts_match(rest, parts[1:])


@dataclass(frozen=True)
class Lists:
    """basedpyright's `include` and `exclude`, as `pyproject.toml` writes them."""

    include: tuple[str, ...]
    exclude: tuple[str, ...]

    def name_excluded(self, path: str) -> bool:
        return any(entry_names(entry, path) for entry in self.exclude)

    def name_checked(self, path: str) -> bool:
        under_a_root = any(entry_names(entry, path) for entry in self.include)
        return under_a_root and not self.name_excluded(path)


def _string_list(table: object, key: str) -> tuple[str, ...]:
    value = member(table, key)
    if not isinstance(value, list):
        pytest.fail(f"pyproject.toml has no [tool.basedpyright] {key} list to read")
    items = cast("list[object]", value)
    strings = tuple(item for item in items if isinstance(item, str))
    if len(strings) != len(items):
        pytest.fail(f"[tool.basedpyright] {key} holds an entry that is not a string")
    return strings


def read_lists(pyproject: Path) -> Lists:
    with pyproject.open("rb") as handle:
        parsed: object = tomllib.load(handle)
    table = member(member(parsed, "tool"), "basedpyright")
    return Lists(_string_list(table, "include"), _string_list(table, "exclude"))


def git_listing(*arguments: str) -> list[str]:
    """The paths `git ls-files -z` prints at the repository root, given `arguments`."""
    try:
        done = subprocess.run(
            ["git", "ls-files", "-z", *arguments],
            cwd=REPO_ROOT,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        pytest.fail(
            f"git could not run, so the tracked files cannot be listed: {error}"
        )
    if done.returncode != 0:
        pytest.fail(
            f"`git ls-files` exited {done.returncode}, so the tracked files cannot be "
            f"listed: {done.stderr.decode('utf-8', 'replace').strip()}"
        )
    return sorted(raw for raw in done.stdout.decode("utf-8").split("\0") if raw)


def basedpyright() -> str:
    """The basedpyright beside this interpreter, so the version `uv.lock` pins runs; a missing
    one is a census that cannot measure, never a pass."""
    suffix = ".exe" if sys.platform == "win32" else ""
    candidate = Path(sys.executable).parent / f"basedpyright{suffix}"
    if not candidate.is_file():
        pytest.fail(
            f"basedpyright is not installed beside {sys.executable}: run `uv sync --dev`"
        )
    return str(candidate)


@dataclass(frozen=True)
class CensusRun:
    """One basedpyright run over a planted copy of every tracked Python path."""

    root: Path
    tracked: tuple[str, ...] = field(repr=False)
    lists: Lists
    report: object = field(repr=False)


@pytest.fixture(scope="module")
def census_run(tmp_path_factory: pytest.TempPathFactory) -> CensusRun:
    tracked = tuple(git_listing("--", *(f"*{suffix}" for suffix in PYTHON_SUFFIXES)))
    taken = sorted(set(SYNTHETIC_PLANTS) & set(tracked))
    if taken:
        pytest.fail(f"a synthetic plant's path is a tracked file: {taken}")
    root = tmp_path_factory.mktemp("planted-copy")
    for relative in (*tracked, *SYNTHETIC_PLANTS):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(PLANT, encoding="utf-8")
    shutil.copyfile(PYPROJECT, root / "pyproject.toml")
    argv = [
        basedpyright(),
        "--outputjson",
        "--pythonpath",
        sys.executable,
        "--project",
        str(root),
    ]
    done = subprocess.run(
        argv,
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    # 1 is the expected exit: every file it analyses holds an error.
    if done.returncode not in (0, 1):
        pytest.fail(
            f"basedpyright exited {done.returncode} on the planted copy: "
            f"{done.stderr.strip()} {done.stdout[:500]}"
        )
    try:
        report: object = json.loads(done.stdout)
    except json.JSONDecodeError as error:
        pytest.fail(f"basedpyright printed no JSON report on the planted copy: {error}")
    return CensusRun(root, tracked, read_lists(PYPROJECT), report)


def reported_plants(run: CensusRun) -> frozenset[str]:
    """The paths, relative to the planted copy, whose plant basedpyright reported; every file
    it analysed must be one of them, or the run does not measure what the census reads."""
    diagnostics = member(run.report, "generalDiagnostics")
    analysed = member(member(run.report, "summary"), "filesAnalyzed")
    if not isinstance(diagnostics, list) or not isinstance(analysed, int):
        pytest.fail(
            "basedpyright's report has no diagnostics list or no filesAnalyzed count"
        )
    root = run.root.resolve()
    found: set[str] = set()
    for diagnostic in cast("list[object]", diagnostics):
        if member(diagnostic, "rule") != PLANT_RULE:
            continue
        if member(diagnostic, "severity") != "error":
            continue
        reported = member(diagnostic, "file")
        if not isinstance(reported, str):
            pytest.fail(f"a reported plant names no file: {diagnostic}")
        path = Path(reported).resolve()
        if not path.is_relative_to(root):
            pytest.fail(
                f"basedpyright reported a file outside the planted copy: {reported}"
            )
        found.add(path.relative_to(root).as_posix())
    assert analysed == len(found), (
        f"basedpyright analysed {analysed} files and reported the plant in {len(found)}: "
        "a file it checks must show its plant, or the census reads the wrong run"
    )
    return frozenset(found)


@dataclass(frozen=True)
class Census:
    checked: tuple[str, ...]
    excluded: tuple[str, ...]
    exempt: tuple[str, ...]
    in_no_class: tuple[str, ...]
    named_but_skipped: tuple[str, ...]
    checked_but_not_named: tuple[str, ...]
    stale_exempt: tuple[str, ...]


def take_census(
    paths: Collection[str],
    lists: Lists,
    reported: frozenset[str],
    exempt: Mapping[str, str],
) -> Census:
    """Each path in its one class, and every disagreement between the two instruments."""
    checked: list[str] = []
    excluded: list[str] = []
    exempt_found: list[str] = []
    in_no_class: list[str] = []
    named_but_skipped: list[str] = []
    checked_but_not_named: list[str] = []
    stale = [name for name in exempt if name not in paths]
    for path in sorted(paths):
        named = lists.name_checked(path)
        seen = path in reported
        if named and not seen:
            named_but_skipped.append(path)
        if seen and not named:
            checked_but_not_named.append(path)
        if named and seen:
            checked.append(path)
        elif not seen and lists.name_excluded(path):
            excluded.append(path)
        elif path in exempt:
            exempt_found.append(path)
        else:
            in_no_class.append(path)
        if path in exempt and path not in exempt_found:
            stale.append(path)
    return Census(
        tuple(checked),
        tuple(excluded),
        tuple(exempt_found),
        tuple(in_no_class),
        tuple(named_but_skipped),
        tuple(checked_but_not_named),
        tuple(sorted(stale)),
    )


def test_every_tracked_python_file_is_checked_excluded_or_exempt(
    census_run: CensusRun,
) -> None:
    # The scan surface: two listings of the tracked Python files agree, and are not empty.
    by_suffix = [path for path in git_listing() if path.endswith(PYTHON_SUFFIXES)]
    assert list(census_run.tracked) == by_suffix, (
        "two listings of the tracked files disagree"
    )
    assert census_run.tracked, "git lists no tracked Python file: nothing was measured"
    # The planted control, before the verdict: the run reports a plant it was given.
    reported = reported_plants(census_run)
    assert PLANT_CONTROL in reported, "basedpyright did not report the planted control"

    census = take_census(census_run.tracked, census_run.lists, reported, EXEMPT)
    classed = len(census.checked) + len(census.excluded) + len(census.exempt)
    numbers = (
        f"{len(census_run.tracked)} tracked: {len(census.checked)} checked + "
        f"{len(census.excluded)} excluded + {len(census.exempt)} exempt, "
        f"{len(census.in_no_class)} in no class"
    )
    print(f"\n{numbers}")
    problems = {
        "in no class (put it under an include root, name it in exclude, or in EXEMPT)": (
            census.in_no_class
        ),
        "named by the lists but not checked by basedpyright": census.named_but_skipped,
        "checked by basedpyright but not named by the lists": census.checked_but_not_named,
        "EXEMPT entries whose file is checked, excluded or untracked": census.stale_exempt,
    }
    found = {label: paths for label, paths in problems.items() if paths}
    assert not found and classed == len(census_run.tracked), f"{numbers}; {found}"


def test_the_census_reports_a_file_outside_every_root_and_one_in_a_dot_folder(
    census_run: CensusRun,
) -> None:
    reported = reported_plants(census_run)
    paths = (*census_run.tracked, *SYNTHETIC_PLANTS)
    census = take_census(paths, census_run.lists, reported, EXEMPT)

    assert PLANT_CONTROL in census.checked
    assert list(census.in_no_class) == sorted([PLANT_OUTSIDE, PLANT_DOTTED])
    assert list(census.named_but_skipped) == [PLANT_DOTTED]
    assert list(census.checked_but_not_named) == []
