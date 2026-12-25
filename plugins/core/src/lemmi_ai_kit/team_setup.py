"""The places a team project has for its tasks and docs, and what it lacks of them.

The places are the docs home with its four folders, `tasks/`, and `CONTRIBUTING.md`, the page for a
member without the kit. `new_folders` and `contributing_pages` say what a project still needs, so the
scaffold writes exactly what the dry run of `service-index` offers. A docs home or a `tasks/` that is
there gets nothing: its structure is the team's. The one exception is a docs home that holds nothing
but some of the kit's folders, empty, while there is no `tasks/`: a set-up makes that last, so this
one was cut off, and gets the rest.

`offers` is what that dry run says of a team project: the places it lacks, each place that git
ignores, the question which folder is the docs home, and a contribution page of the team's own. It is
an offer: nothing here writes to the project, and nothing stops the run. A line for `.gitignore` names
one folder or one file, so what another rule hides in that folder stays hidden, and it is given only
after git, asked in a temporary folder with that line added, ignored the place no more. Where no such
line helps, the rule is named instead.

It is a module of its own because the scaffold and `service-index` both read it, and the scaffold
cannot import `service-index`.
"""

from __future__ import annotations

import os
import re
import tempfile
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from lemmi_ai_kit import progress_page, team_project, workspace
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
# Where a git host reads a contribution page, the project's top folder first, and its name, letter
# case folded. Another ending is a copy that an editor left.
_PAGE_FOLDERS = ("", ".github", "docs")
_PAGE_STEM = "contributing"
_PAGE_ENDINGS = ("", ".md", ".markdown", ".rst", ".txt", ".adoc")
_IGNORE_FILE = ".gitignore"
_MY_IGNORE_FILE = "core.excludesFile"
# In an ignore file these are signs of a pattern, and a backslash before one makes it the sign itself.
_SIGNS_RE = re.compile(r"[\\*?\[]")
_ESCAPED = r"\\\g<0>"
# Stands in a printed line for a name that is not ASCII.
_NAME = "<name>"
# A file somebody will add to a folder. Only its name is used, to ask git about it.
_NEW_FILE = "KIT-a-new-file.md"


def _there(project: Path, folder: str) -> bool:
    """Whether the project has the folder `folder`. Could not measure when something else sits there,
    when it is a repository of its own or the team map has a service of that name in `tasks`, when a
    link there leads out or to nothing, and when a folder on the way is there in other letter case: a
    Mac or Windows takes the two for one folder, and git and Linux do not."""
    parts = PurePosixPath(folder).parts
    for depth in range(1, len(parts) + 1):
        spelled = workspace.case_spelling(project, parts[:depth])
        if spelled is not None:
            raise CouldNotMeasure(
                project.joinpath(*parts[:depth]),
                None,
                f"there is a folder {spelled}, in other letter case; give the two one spelling",
            )
    if folder == TASKS and folder in _services_in(project):
        raise CouldNotMeasure(project / folder, None, "it is a service of the team map")
    if workspace.missing_folder(project, project / folder):
        return False
    if workspace.present(project / folder / workspace.GIT_ENTRY):
        raise CouldNotMeasure(
            project / folder, None, "it is a repository of its own, such as a service"
        )
    return True


def _services_in(project: Path) -> set[str]:
    """The names, letter case folded, of the services that lie in the team project, as its map gives
    them; none without a map. Could not measure when the map cannot be read."""
    block = team_project.own_team_map(project)
    if block is None:
        return set()
    if not workspace.same_path(team_project.services_folder(block), project):
        return set()
    return {name.casefold() for name in team_project.map_services(block)}


def contributing_pages(project: Path) -> list[str]:
    """The team's contribution pages, wherever a git host reads one, in any letter case and with any
    of `_PAGE_ENDINGS`, the top folder's first. A folder that is a service or a repository of its own, or that a
    link leads out of the project, is not looked into. Could not measure when a page is no plain
    file, which is never opened, and when the team map cannot be read."""
    services = _services_in(project)
    pages: list[str] = []
    for folder in _PAGE_FOLDERS:
        inside = workspace.guard(project, folder).path is not None
        own_repository = folder and workspace.present(
            project / folder / workspace.GIT_ENTRY
        )
        if not inside or own_repository or folder in services:
            continue
        try:
            names = sorted(os.listdir(project / folder))
        except OSError:  # no such folder
            continue
        for name in names:
            page = project / folder / name
            stem, ending = os.path.splitext(name.casefold())
            if stem != _PAGE_STEM or ending not in _PAGE_ENDINGS:
                continue
            if page.is_dir() and name.casefold() != CONTRIBUTING.casefold():
                continue  # a folder about contributing
            if not page.is_file():
                raise CouldNotMeasure(
                    page, None, "it is no plain file; move it or take it away"
                )
            pages.append((PurePosixPath(folder) / name).as_posix())
    return pages


def _lines_of(project: Path, page: str) -> list[str]:
    opened = workspace.guard(project, page).path
    try:
        text = "" if opened is None else opened.read_text("utf-8-sig", errors="replace")
    except OSError:
        return []
    return [line.strip() for line in text.splitlines()]


def is_the_kits(project: Path, page: str) -> bool:
    """Whether the contribution page `page` is the one the kit made: its first line is the mark. Below
    a text of the team's own, the mark says only that the kit's rules are there."""
    return _lines_of(project, page)[:1] == [MARK]


def contributing_text() -> bytes:
    return (assets_root() / "team" / CONTRIBUTING).read_bytes()


def _only_kits_folders(home: Path) -> bool:
    """Whether nobody added anything to the docs home `home` that a set-up made: it holds some of the
    kit's folders, with nothing but the kit's `.gitkeep` in them, and nothing else."""
    try:
        return bool(os.listdir(home)) and all(
            folder.name in DOCS_FOLDERS
            and not workspace.is_link(folder)
            and set(os.listdir(folder)) <= {HOLDER}
            for folder in home.iterdir()
        )
    except OSError:  # a file, or a folder that cannot be listed
        return False


def _new_kinds(project: Path, home: str) -> list[str]:
    """The folders the scaffold makes in the docs home `home`: all four when it is not there, the
    rest of them when a run was cut off, which made no `tasks` yet, none in a folder of the team's own
    or in one from which the team took some away. Could not measure as `_there` is."""
    if not _there(project, home):
        return list(DOCS_FOLDERS)
    if workspace.present(project / TASKS) or not _only_kits_folders(project / home):
        return []
    return [
        name for name in DOCS_FOLDERS if not (project / home / name / HOLDER).exists()
    ]


def new_folders(project: Path, home: str) -> list[str]:
    """The folders the project still needs: those of its docs home `home`, and `tasks`. Could not
    measure as `_there` is."""
    new = [f"{home}/{name}" for name in _new_kinds(project, home)]
    return new if _there(project, TASKS) else [*new, TASKS]


def names_docs_home(project: Path) -> bool:
    """Whether the team kit file, which reads, has a line for the docs home."""
    try:
        text = (project / TEAM_KIT_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    return DOCS_HOME_KEY in tomllib.loads(text)


def other_docs_home(project: Path, home: str) -> str:
    """Why the team kit file, as it is, does not go with the docs home `home`: it cannot be read, or
    names another; empty when it goes with it."""
    kit = team_project.read_team_kit(project)
    if kit.problem and workspace.present(project / TEAM_KIT_FILE):
        return f"{TEAM_KIT_FILE}: {kit.problem}"
    if not names_docs_home(project) or kit.docs_home == home:
        return ""
    if kit.docs_home is None:
        return f"{TEAM_KIT_FILE}: {kit.docs_home_problem}"
    return (
        f"{TEAM_KIT_FILE} names {kit.docs_home} as the docs home, and --docs-home names {home}; "
        "give the same folder, or change that line first"
    )


# --- what the dry run says --------------------------------------------------------------------


@dataclass(frozen=True)
class Offers:
    lines: tuple[str, ...] = ()
    page: tuple[str, ...] = ()  # the kit's page, when the team has one of its own


def _asks_for_docs_home(project: Path) -> bool:
    """Whether nobody said yet that the folder `docs`, which is there, is the docs home: the team kit
    file has no line for it, and the folder is not the kit's, whole or in part."""
    docs = project / DOCS_HOME
    whole = all((docs / name).is_dir() for name in DOCS_FOLDERS)
    kits = whole or _only_kits_folders(docs)
    return docs.is_dir() and not kits and not names_docs_home(project)


def _ignored_by(
    tree: Path, paths: Sequence[str], options: Sequence[str] = (), *, held: bool = True
) -> tuple[str, str]:
    """The file and the rule by which git ignores one of `paths`, as `<file>:<line>` and the rule's
    text; two empty texts when it ignores none. A path git holds already is not ignored; without
    `held` that is not looked at, because git takes a folder with one such file for held."""
    feed = b"".join(os.fsencode(path) + b"\0" for path in paths)
    asked = ["check-ignore", "-v", "-z", "--stdin", *([] if held else ["--no-index"])]
    try:
        said = os.fsdecode(_git(tree, *options, *asked, feed=feed)).split("\0")
    except _GitFailed as failed:
        # With this exit code git says that it ignores none, whatever it warned of.
        if failed.code == 1:
            return "", ""
        raise
    for source, line, rule in zip(said[::4], said[1::4], said[2::4], strict=False):
        if not rule.startswith("!"):
            return f"{source}:{line}", rule
    return "", ""


@dataclass(frozen=True)
class _Place:
    """A place git must not ignore, as paths from the project's top; a folder ends in `/`."""

    name: str
    folders: tuple[str, ...]  # those in it that git must show too
    keepers: tuple[str, ...]  # the `.gitkeep` of each folder git takes nothing else of
    new: tuple[str, ...]  # what somebody will add to it

    def files(self) -> tuple[str, ...]:
        """The files to ask git about."""
        return (*self.new, *self.keepers)

    def around(self) -> list[str]:
        """The folders the place lies in, the outermost first."""
        parts = PurePosixPath(self.name).parts
        return [f"{'/'.join(parts[:depth])}/" for depth in range(1, len(parts))]


@dataclass(frozen=True)
class _Line:
    """A line for `.gitignore` that shows `path`, a folder or a file, and what hides it now."""

    path: str
    where: str
    rule: str

    def text(self) -> str:
        return f"!/{_SIGNS_RE.sub(_ESCAPED, self.path)}"

    def printed(self) -> str:
        """The line as the run prints it, which is in ASCII only: `_NAME` for any other name."""
        parts = self.text().split("/")
        return "/".join(part if part.isascii() else _NAME for part in parts)


def _lines_that_help(
    project: Path, place: _Place
) -> tuple[list[_Line], tuple[str, str]]:
    """The lines at the end of `.gitignore` with which git shows `place`; or none, and the rule that
    is left. A line is for one folder or one file that git ignores by its name, from the outermost
    folder in, and never for all that lies in a folder: what the team ignores there by a rule of its
    own stays ignored. Tried in a temporary folder with the repository's own ignore files, so the
    project is only read."""
    store = os.fsdecode(_git(project, "rev-parse", "--absolute-git-dir")).rstrip("\n")
    setting = ("config", "--path", "--default", "", "--get", _MY_IGNORE_FILE)
    mine = os.fsdecode(_git(project, *setting)).rstrip("\n")
    lines: list[_Line] = []
    with tempfile.TemporaryDirectory() as scratch:
        tree = Path(scratch)
        for folder in {
            parent for path in place.files() for parent in Path(path).parents
        }:
            (tree / folder).mkdir(parents=True, exist_ok=True)
            source = project / folder / _IGNORE_FILE
            if source.is_file():
                (tree / folder / _IGNORE_FILE).write_bytes(source.read_bytes())
        options = [f"--git-dir={store}", f"--work-tree={tree}"]
        if mine:  # it may be a path from the project's top
            options += ["-c", f"{_MY_IGNORE_FILE}={project / mine}"]
        for path in (*place.around(), place.name, *place.folders, *place.keepers):
            held = path in place.keepers
            found = _ignored_by(tree, [path.rstrip("/")], options, held=held)
            if found != ("", ""):
                lines.append(_Line(path, *found))
                with (tree / _IGNORE_FILE).open("ab") as ignore:
                    ignore.write(os.fsencode(f"\n{lines[-1].text()}"))
        left = _ignored_by(tree, place.files(), options)
    return ([] if left != ("", "") else lines), left


def _shown_place(project: Path, root: Path, path: str) -> str:
    return shown(project / path, root) + ("/" if path.endswith("/") else "")


def _named(where: str) -> str:
    """The ignore file and line `where`; a file of this machine alone goes by its name, but for the
    one in git's own folder, which everybody has."""
    if not os.path.isabs(where):
        return where
    folder, name = Path(where).parts[-2:]
    if folder == "info" and name.startswith("exclude:"):
        return f"{workspace.GIT_ENTRY}/info/{name}"
    return f"{name} on this machine"


def _hidden(project: Path, root: Path, place: _Place) -> dict[str, str]:
    """What the dry run says when git ignores a file of `place`: a sentence for each line that undoes
    it, by the line, or one with the rule, by the place, when no line does."""
    name = _shown_place(project, root, place.name)
    try:
        found = _ignored_by(project, place.files())
        if found == ("", ""):
            return {}
        lines, left = _lines_that_help(project, place)
    except (_GitFailed, OSError) as failed:
        why = type(failed).__name__
        if isinstance(failed, _GitFailed):
            why = failed.line.split(": ", 1)[-1]
        said = f"{name}: could not ask git whether it ignores this place ({why})"
        return {name: said}
    ignore = shown(project / _IGNORE_FILE, root)
    if not lines:
        where, rule = left if left != ("", "") else found
        return {
            name: f"{name}: git ignores {'files in it' if name.endswith('/') else 'it'} by "
            f"{_named(where)} ({rule}), and no line for {ignore} undoes that and shows nothing "
            "else; take the rule out or make it narrower"
        }
    said_by_line: dict[str, str] = {}
    for line in lines:
        path = _shown_place(project, root, line.path)
        said = (
            f"{ignore}: the line {line.printed()}, because git ignores {path} by "
            f"{_named(line.where)} ({line.rule})"
        )
        if line.path in place.around():
            said += f"; it shows git the rest of {path} too"
        elif _has_files(project / line.path):
            said += "; it shows git what is in it"
        if line.printed() != line.text():
            said += f"; {_NAME} is the folder's name, as you type it"
        said_by_line[line.text()] = said
    return said_by_line


def _places(project: Path, home: str | None, pages: Sequence[str]) -> Iterator[_Place]:
    """Each place git must not ignore, `home` the docs home and `pages` the contribution pages, None
    or none for what is not to be asked. A folder is taken where its files are, links followed; one
    that cannot be used is left out, since `offers` names it."""
    for folder in (home, TASKS):
        if folder is None:
            continue
        try:
            new = not _there(project, folder)
            made = _new_kinds(project, folder) if folder == home else []
        except CouldNotMeasure:
            continue
        inside = (project / folder).resolve().relative_to(project.resolve()).as_posix()
        kinds = [f"{inside}/{name}" for name in DOCS_FOLDERS] if folder == home else []
        empty = [f"{inside}/{name}" for name in made] or ([inside] if new else [])
        empty += [at for at in kinds or [inside] if _only_kept(project, at)]
        yield _Place(
            f"{inside}/",
            tuple(f"{kind}/" for kind in kinds),
            tuple(f"{at}/{HOLDER}" for at in empty),
            tuple(f"{at}/{_NEW_FILE}" for at in (inside, *kinds)),
        )
    for page in (progress_page.PAGE, *pages[:1]):
        yield _Place(page, (), (), (page,))


def _has_files(folder: Path) -> bool:
    """Whether `folder` holds a file, at any depth, beside those that keep a folder in git."""
    return any(name != HOLDER for _, _, names in os.walk(folder) for name in names)


def _only_kept(project: Path, folder: str) -> bool:
    """Whether `folder` holds the file that keeps it in git, and beside it only what git ignores,
    such as the file a file manager leaves in each folder it shows."""
    try:
        names = os.listdir(project / folder)
    except OSError:  # no such folder
        return False
    others = [name for name in names if name != HOLDER]
    if not others or HOLDER not in names:
        return HOLDER in names
    feed = b"".join(os.fsencode(f"{folder}/{name}") + b"\0" for name in others)
    try:
        ignored = _git(project, "check-ignore", "-z", "--stdin", feed=feed)
    except _GitFailed:  # it ignores none, or could not be asked, which `_hidden` says
        return False
    return ignored.count(b"\0") == len(others)


def offers(project: Path, root: Path, kit: TeamKit) -> Offers:
    """What the dry run says of the team project `project`, whose team kit file reads `kit`: a line
    for each place it lacks and each it hides, paths as seen from `root`, and the kit's page to show
    beside one of the team's own. One place that cannot be made stops the scaffold, so the offer of
    each other one says what it waits for."""
    home = kit.docs_home
    kit_file = shown(project / TEAM_KIT_FILE, root)
    said: dict[str, str] = {}
    makes: list[str] = []
    stops: list[str] = []
    asks = home is not None and _asks_for_docs_home(project)
    if home is None:
        stops.append(kit_file)
        said[kit_file] = f"no docs home: {kit.docs_home_problem}"
    for folder in (home, TASKS):
        if folder is None:
            continue
        name = f"{shown(project / folder, root)}/"
        try:
            there = _there(project, folder)
            kinds = _new_kinds(project, folder) if folder == home else []
        except CouldNotMeasure as problem:
            stops.append(name)
            said[name] = f"scaffold cannot make it: {problem.what}"
            continue
        if asks and folder == home:
            said[name] = (
                "the team's own folder; ask which folder is the docs home, and "
                + (
                    f'write the answer as a line {DOCS_HOME_KEY} = "<folder>" into {kit_file}'
                    if workspace.present(project / TEAM_KIT_FILE)
                    else "give the answer to scaffold --team-pack <pack> --docs-home <folder>, which "
                    f"writes it into {kit_file}"
                )
            )
        elif kinds or not there:
            makes.append(name)
            said[name] = (
                "only some of the kit's folders are here; scaffold --docs-home makes the rest"
                if there
                else "none yet; scaffold --docs-home makes it"
            ) + (f": {', '.join(kinds)}" if kinds else "")
    pages: list[str] = []
    own = False
    page = shown(project / CONTRIBUTING, root)
    try:
        pages = contributing_pages(project)
    except CouldNotMeasure as problem:
        stops.append(shown(problem.path, root))
        said[stops[-1]] = f"scaffold stops at it: {problem.what}"
    else:
        own = bool(pages) and not any(
            MARK in _lines_of(project, page) for page in pages
        )
        if own:
            said[shown(project / pages[0], root)] = (
                "the team's own page, kept as it is; the kit's text is below. Add what helps a "
                "member without the kit below your own text, with its first line, which ends this "
                "note"
            )
        elif not pages:
            pages = [CONTRIBUTING]
            makes.append(page)
            said[page] = (
                "none yet; scaffold --docs-home makes it, the page for a member without the kit"
            )
    for name in makes if stops else ():
        said[name] += f"; it waits for {', '.join(stops)}"
    if asks:
        home = None  # until the answer is there, no line shows git what the team keeps in it
    hidden: dict[str, str] = {}
    for place in _places(project, home, pages):
        if asks and place.name.startswith(f"{DOCS_HOME}/"):
            continue
        for line, sentence in _hidden(project, root, place).items():
            hidden.setdefault(line, sentence)
    text = contributing_text().decode("utf-8").splitlines()
    return Offers(
        (*(f"{name}: {what}" for name, what in said.items()), *hidden.values()),
        tuple(text) if own else (),
    )
