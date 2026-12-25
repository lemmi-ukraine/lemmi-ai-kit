"""The places a team project has for its tasks and docs, and what it lacks of them.

The places are the docs home with its four folders, `tasks/`, and `CONTRIBUTING.md`, the page for a
member without the kit. `new_folders` and `contributing_pages` say what a project still needs, so the
scaffold writes exactly what the dry run of `service-index` offers. A docs home or a `tasks/` that is
there gets nothing: its structure is the team's.

`offers` is what that dry run says of a team project: the places it lacks, each place that git
ignores with the line that undoes it, the question which folder is the docs home, and a contribution
page of the team's own. It is an offer: nothing here writes to the project, and nothing stops the
run. A line for `.gitignore` is given only after git, asked in a temporary folder with that line
added, ignored the place no more; it is never worked out from the rule.

It is a module of its own because the scaffold and `service-index` both read it, and the scaffold
cannot import `service-index`.
"""

from __future__ import annotations

import os
import tempfile
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from lemmi_ai_kit import progress_page, workspace
from lemmi_ai_kit.git_objects import (
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.manifest import assets_root
from lemmi_ai_kit.spec_tables import CouldNotMeasure, shown
from lemmi_ai_kit.task_files import TASKS
from lemmi_ai_kit.team_project import (
    DOCS_HOME,
    DOCS_HOME_KEY,
    TEAM_KIT_FILE,
    TeamKit,
)

CONTRIBUTING = "CONTRIBUTING.md"
# The first line of the kit's page. A page that holds it, wherever it stands, has the kit's rules.
MARK = "<!-- lemmi-ai-kit:contributing -->"
# What a new docs home gets: how something runs, what a user goes through, what to look up, and
# what was decided.
DOCS_FOLDERS = ("flows", "journeys", "reference", "decisions")
# git holds no empty folder.
HOLDER = ".gitkeep"
# Where a git host reads a contribution page, the project's top folder first.
_PAGE_FOLDERS = ("", ".github", "docs")
_IGNORE_FILE = ".gitignore"
# A file somebody will add to a folder. Only its name is used, to ask git about it.
_NEW_FILE = "KIT-a-new-file.md"


def _there(project: Path, folder: str) -> bool:
    """Whether the project has the folder `folder`. Could not measure when something else sits there,
    when it is a repository of its own, when a link there leads out or to nothing, and when a folder
    on the way is there in other letter case: a Mac or Windows takes the two for one folder, and git
    and Linux do not."""
    parts = PurePosixPath(folder).parts
    for depth in range(1, len(parts) + 1):
        spelled = workspace.case_spelling(project, parts[:depth])
        if spelled is not None:
            raise CouldNotMeasure(
                project.joinpath(*parts[:depth]),
                None,
                f"there is a folder {spelled}, in other letter case; give the two one spelling",
            )
    if workspace.missing_folder(project, project / folder):
        return False
    if workspace.present(project / folder / workspace.GIT_ENTRY):
        raise CouldNotMeasure(
            project / folder, None, "it is a repository of its own, such as a service"
        )
    return True


def contributing_pages(project: Path) -> list[str]:
    """The contribution pages the project has, wherever a git host reads one and in any letter case,
    the top folder's first."""
    pages: list[str] = []
    for folder in _PAGE_FOLDERS:
        try:
            names = sorted(os.listdir(project / folder))
        except OSError:  # no such folder
            continue
        pages += [
            (PurePosixPath(folder) / name).as_posix()
            for name in names
            if name.casefold() == CONTRIBUTING.casefold()
        ]
    return pages


def contributing_text() -> bytes:
    return (assets_root() / "team" / CONTRIBUTING).read_bytes()


def new_folders(project: Path, home: str) -> list[str]:
    """The folders the project still needs, `home` its docs home: the four of a docs home that is not
    there yet, and `tasks`. Could not measure as `_there` is."""
    new = [] if _there(project, home) else [f"{home}/{name}" for name in DOCS_FOLDERS]
    return new if _there(project, TASKS) else [*new, TASKS]


# --- what the dry run says --------------------------------------------------------------------


@dataclass(frozen=True)
class Offers:
    lines: tuple[str, ...] = ()
    page: tuple[str, ...] = ()  # the kit's page, when the team has one of its own


def _asks_for_docs_home(project: Path, home: str | None) -> bool:
    """Whether nobody said yet that the folder `docs`, which is there, is the docs home: the team kit
    file has no line for it, and the folder does not hold the kit's four."""
    try:
        kit = tomllib.loads((project / TEAM_KIT_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        kit = {}
    return (
        home is not None
        and DOCS_HOME_KEY not in kit
        and (project / DOCS_HOME).is_dir()
        and not all((project / DOCS_HOME / name).is_dir() for name in DOCS_FOLDERS)
    )


def _has_mark(project: Path, page: str) -> bool:
    opened = workspace.guard(project, page).path
    try:
        text = "" if opened is None else opened.read_text("utf-8-sig", errors="replace")
    except OSError:
        return False
    return any(line.strip() == MARK for line in text.splitlines())


def _ignored_by(tree: Path, paths: Sequence[str], *options: str) -> tuple[str, str]:
    """The file and the rule by which git ignores one of `paths`, as `<file>:<line>` and the rule's
    text; two empty texts when it ignores none. A path git holds already is not ignored. No hook of
    the repository runs."""
    feed = b"".join(os.fsencode(path) + b"\0" for path in paths)
    asked = ("-c", "core.fsmonitor=false", "check-ignore", "-v", "-z", "--stdin")
    try:
        said = os.fsdecode(_git(tree, *options, *asked, feed=feed)).split("\0")
    except _GitFailed as failed:
        # With this exit code and not a word, git says that it ignores none.
        if failed.line.endswith(": exit 1"):
            return "", ""
        raise
    for source, line, rule in zip(said[::4], said[1::4], said[2::4], strict=False):
        if not rule.startswith("!"):
            return f"{source}:{line}", rule
    return "", ""


def _lines_that_help(project: Path, place: str, paths: Sequence[str]) -> list[str]:
    """The fewest lines at the end of `.gitignore` with which git ignores none of `paths`, which are
    the file `place` or lie in the folder `place`; none when no line there helps, as against a rule
    of a `.gitignore` further down. Tried in a temporary folder with the repository's own ignore
    files, so the project is only read."""
    folder = paths != [place]
    parts = PurePosixPath(place).parts
    ways = range(1, len(parts) + folder)
    lines = [f"!/{'/'.join(parts[:depth])}/" for depth in ways]
    lines.append(f"!/{place}/**" if folder else f"!/{place}")
    store = os.fsdecode(_git(project, "rev-parse", "--absolute-git-dir")).rstrip("\n")
    below = {parent.as_posix() for path in paths for parent in Path(path).parents}
    with tempfile.TemporaryDirectory() as scratch:
        tree = Path(scratch)
        held: dict[str, bytes] = {}
        for name in below:
            source = project / name / _IGNORE_FILE
            if source.is_file():
                held[name] = source.read_bytes()
                (tree / name).mkdir(parents=True, exist_ok=True)
                (tree / name / _IGNORE_FILE).write_bytes(held[name])
        own = held.get(".", b"")
        for tried in (*([line] for line in lines), lines):
            added = "".join(f"\n{line}" for line in tried)
            (tree / _IGNORE_FILE).write_bytes(own + os.fsencode(added))
            options = (f"--git-dir={store}", f"--work-tree={tree}")
            if _ignored_by(tree, paths, *options) == ("", ""):
                return tried
    return []


def _hidden(project: Path, root: Path, place: str, paths: Sequence[str]) -> list[str]:
    """What the dry run says when git ignores one of `paths`: each line that undoes it, or the rule
    when no line does."""
    name = shown(project / place, root) + ("/" if paths != [place] else "")
    try:
        where, rule = _ignored_by(project, paths)
        if not where:
            return []
        lines = _lines_that_help(project, place, paths)
    except (_GitFailed, OSError) as failed:
        why = failed.line if isinstance(failed, _GitFailed) else type(failed).__name__
        return [f"{name}: could not ask git whether it ignores this place ({why})"]
    if os.path.isabs(where):
        where = f"{os.path.basename(where)} on this machine"
    if not lines:
        return [
            f"{name}: git ignores it by {where} ({rule}), and no line in the team project's "
            f"{_IGNORE_FILE} undoes that; take the rule out"
        ]
    ignore = shown(project / _IGNORE_FILE, root)
    # The dry run prints ASCII only, and this line is meant to be copied.
    unprinted = "" if place.isascii() else " (each ? is a letter of the folder's name)"
    return [
        f"{ignore}: the line {line}, because git ignores {name} by {where} ({rule}){unprinted}"
        for line in lines
    ]


def _places(project: Path, home: str | None) -> Iterator[tuple[str, list[str]]]:
    """Each place git must not ignore, with the files to ask about: those the scaffold makes and new
    ones. A folder is taken where its files are, links followed; one that cannot be used is left
    out, since `offers` names it."""
    for folder in (home, TASKS):
        if folder is None:
            continue
        try:
            new = not _there(project, folder)
        except CouldNotMeasure:
            continue
        inside = (project / folder).resolve().relative_to(project.resolve()).as_posix()
        kinds = [f"{inside}/{name}" for name in DOCS_FOLDERS] if folder == home else []
        yield (
            inside,
            [
                *(f"{at}/{_NEW_FILE}" for at in (inside, *kinds)),
                *(f"{at}/{HOLDER}" for at in kinds or [inside] if new),
            ],
        )
    pages = contributing_pages(project) or [CONTRIBUTING]
    for page in (progress_page.PAGE, pages[0]):
        yield page, [page]


def offers(project: Path, root: Path, kit: TeamKit) -> Offers:
    """What the dry run says of the team project `project`, whose team kit file reads `kit`: a line
    for each place it lacks and each it hides, paths as seen from `root`, and the kit's page to show
    beside one of the team's own."""
    lines: list[str] = []
    home = kit.docs_home
    kit_file = shown(project / TEAM_KIT_FILE, root)
    if home is None:
        lines.append(f"{kit_file}: no docs home: {kit.docs_home_problem}")
    if _asks_for_docs_home(project, home):
        lines.append(
            f"{shown(project / DOCS_HOME, root)}/: the team's own folder; ask which folder is the "
            f'docs home, and write the answer as a line {DOCS_HOME_KEY} = "<folder>" into '
            f"{kit_file}"
        )
    for folder in (home, TASKS):
        if folder is None:
            continue
        name = f"{shown(project / folder, root)}/"
        try:
            if not _there(project, folder):
                kinds = f", with {', '.join(DOCS_FOLDERS)}" if folder == home else ""
                lines.append(f"{name}: none yet; scaffold --docs-home makes it{kinds}")
        except CouldNotMeasure as problem:
            lines.append(f"{name}: scaffold cannot make it: {problem.what}")
    pages = contributing_pages(project)
    marked = any(_has_mark(project, page) for page in pages)
    if not pages:
        page = shown(project / CONTRIBUTING, root)
        lines.append(
            f"{page}: none yet; scaffold --docs-home makes it, the page for a member without the "
            "kit"
        )
    elif not marked:
        lines.append(
            f"{shown(project / pages[0], root)}: the team's own page, kept as it is; the kit's text "
            "is below. Add what helps a member without the kit, with its first line, which ends "
            "this note"
        )
    for place, paths in _places(project, home):
        lines += _hidden(project, root, place, paths)
    text = contributing_text().decode("utf-8").splitlines()
    return Offers(
        tuple(dict.fromkeys(lines)), tuple(text) if pages and not marked else ()
    )
