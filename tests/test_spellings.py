"""`spellings`: the other names under which this system knows a folder."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from spellings import (
    A_LINK,
    A_LINK_ABOVE,
    ITS_SHORT_NAME,
    OTHER_LETTERS,
    link_to,
    other_names,
)


def _ignores_letter_case(folder: Path) -> bool:
    (folder / "Case-Probe").mkdir()
    return (folder / "cASE-pROBE").is_dir()


def test_each_other_name_leads_to_the_folder_and_is_written_in_another_way(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "The Work Tree" / "Some Project"
    folder.mkdir(parents=True)
    (folder / "file.txt").write_text("here", encoding="utf-8")

    names = other_names(folder, tmp_path / "names")

    wanted = {A_LINK, A_LINK_ABOVE}
    if _ignores_letter_case(tmp_path):
        wanted.add(OTHER_LETTERS)
    # Only Windows has short names, and there they can be switched off for a disk.
    assert wanted <= set(names) <= wanted | {ITS_SHORT_NAME}
    for kind, other in names.items():
        assert str(other) != str(folder), kind
        assert os.path.samefile(other, folder), kind
        assert (other / "file.txt").read_text(encoding="utf-8") == "here", kind
    assert len({str(other) for other in names.values()}) == len(names)


def test_a_name_without_letters_has_no_other_letters(tmp_path: Path) -> None:
    (tmp_path / "2031").mkdir()

    names = other_names(tmp_path / "2031", tmp_path / "names")

    assert OTHER_LETTERS not in names
    assert {A_LINK, A_LINK_ABOVE} <= set(names)


def test_a_folder_reached_through_a_link_is_not_called_by_the_name_it_was_given(
    tmp_path: Path,
) -> None:
    """The folder may be given under a name of its own kind: each answer differs from that one too."""
    (tmp_path / "real" / "inner").mkdir(parents=True)
    link_to(tmp_path / "way", tmp_path / "real")
    given = tmp_path / "way" / "inner"

    names = other_names(given, tmp_path / "names")

    assert {A_LINK, A_LINK_ABOVE} <= set(names)
    assert all(os.path.samefile(other, given) for other in names.values())
    assert str(given) not in {str(other) for other in names.values()}


def test_taking_the_links_away_leaves_the_folder_whole(tmp_path: Path) -> None:
    """A test's folder is removed after it, the links with it: on Windows they are junctions."""
    folder = tmp_path / "kept"
    folder.mkdir()
    (folder / "file.txt").write_text("here", encoding="utf-8")
    beside = tmp_path / "names"
    assert other_names(folder, beside)

    shutil.rmtree(beside)

    assert not beside.exists()
    assert (folder / "file.txt").read_text(encoding="utf-8") == "here"
