"""The places a team project has for its tasks and docs, and what it lacks of them.

The places are the docs home with its four folders, `tasks/`, and `CONTRIBUTING.md`, the page for a
member without the kit. `new_folders` and `contributing_page` say what a project still needs, so the
scaffold writes exactly what the dry run of `service-index` offers. A docs home or a `tasks/` that is
there gets nothing: its structure is the team's.

It is a module of its own because the scaffold and `service-index` both read it, and the scaffold
cannot import `service-index`.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from lemmi_ai_kit import workspace
from lemmi_ai_kit.manifest import assets_root
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_files import TASKS

CONTRIBUTING = "CONTRIBUTING.md"
# What a new docs home gets: how something runs, what a user goes through, what to look up, and
# what was decided.
DOCS_FOLDERS = ("flows", "journeys", "reference", "decisions")
# git holds no empty folder.
HOLDER = ".gitkeep"
# Where a git host reads a contribution page, the project's top folder first.
_PAGE_FOLDERS = ("", ".github", "docs")


def _there(project: Path, folder: str) -> bool:
    """Whether the project has the folder `folder`. Could not measure when something else sits there,
    when a link there leads out or to nothing, and when a folder on the way is there in other letter
    case: a Mac or Windows takes the two for one folder, and git and Linux do not."""
    parts = PurePosixPath(folder).parts
    for depth in range(1, len(parts) + 1):
        spelled = workspace.case_spelling(project, parts[:depth])
        if spelled is not None:
            raise CouldNotMeasure(
                project.joinpath(*parts[:depth]),
                None,
                f"there is a folder {spelled}, in other letter case; give the two one spelling",
            )
    return not workspace.missing_folder(project, project / folder)


def contributing_page(project: Path) -> str | None:
    """The contribution page the project has, wherever a git host reads one and in any letter case;
    None when there is none."""
    for folder in _PAGE_FOLDERS:
        try:
            names = sorted(os.listdir(project / folder))
        except OSError:  # no such folder
            continue
        pages = [name for name in names if name.casefold() == CONTRIBUTING.casefold()]
        if pages:
            page = CONTRIBUTING if CONTRIBUTING in pages else pages[0]
            return (PurePosixPath(folder) / page).as_posix()
    return None


def contributing_text() -> bytes:
    return (assets_root() / "team" / CONTRIBUTING).read_bytes()


def new_folders(project: Path, home: str) -> list[str]:
    """The folders the project still needs, `home` its docs home: the four of a docs home that is not
    there yet, and `tasks`. Could not measure as `_there` is."""
    new = [] if _there(project, home) else [f"{home}/{name}" for name in DOCS_FOLDERS]
    return new if _there(project, TASKS) else [*new, TASKS]
