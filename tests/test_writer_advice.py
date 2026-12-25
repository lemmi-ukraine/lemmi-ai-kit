"""The advice `service-index` prints for a held service, taken as a person takes it: each case makes
a team with real clones, runs the command, takes the step the output names and looks at the map
afterwards."""

from __future__ import annotations

import os
import shlex
import stat
from pathlib import Path

import pytest
from test_service_index import (
    held_lines,
    map_of,
    si,
)
from test_shared_branch import (
    FILES,
    git,
    put,
    said,
    service,
    written,
)

from lemmi_ai_kit import provenance, service_index
from lemmi_ai_kit.cli import main

OPENAPI = "openapi.yaml"
API = "openapi: 3.0.3\ninfo:\n  title: {}\n  version: v1\n"


@pytest.fixture(autouse=True)
def no_ambient_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """git reads no configuration of this machine's owner: environment variables only."""
    config = tmp_path / "gitconfig"
    config.write_text("[maintenance]\n\tauto = false\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


# --- a held service ---------------------------------------------------------------------------


def test_the_line_of_a_held_service_sends_a_feature_branch_to_the_lookup_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The member's clone stands on a feature branch. The line with `--accept` names a lookup
    before it, that lookup runs with the flag as printed, and the words the line waits for are the
    ones it prints. A held line that a teammate's push caused leads to the same lookup, which says other
    words there, and the accept then settles the map."""
    made = service(tmp_path, capsys)
    made.feature({OPENAPI: API.format("feature-api")})
    line = held_lines(si(capsys, made.ws))[-1]
    command, *flags = shlex.split(
        line.partition("`")[2].partition(",")[0].replace("`", "")
    )
    assert (command, flags) == ("team-map", ["with", "--service", "billing"])
    assert line.index(command) < line.index("--accept")
    assert main([command, "--workspace", str(made.ws), *flags[1:]]) == 0
    only_clone = provenance.State.ONLY_CLONE.value
    assert only_clone in capsys.readouterr().out
    assert only_clone in line
    # The other cause: the shared branch moved, and the clone stands on it.
    git(made.clone, "switch", "-q", "main")
    made.push({OPENAPI: API.format("orders-api")})
    git(made.clone, "pull", "-q", "origin", "main")
    assert held_lines(si(capsys, made.ws))[-1] == line
    assert only_clone not in said(capsys, made.ws)
    written(capsys, made.ws, *shlex.split(line[line.index("--accept") :]))
    assert held_lines(si(capsys, made.ws)) == []


@pytest.mark.parametrize("what", ["file", "folder"])
def test_a_file_that_cannot_be_read_is_never_called_changed_nor_offered_for_accepting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], what: str
) -> None:
    """The system refuses this member an OpenAPI document that the last write read, or the folder
    it lies in. The held lines name it as unread now, call nothing edited or gone and print no
    `--accept`. With the file readable again nothing is held and the map is the same. Skipped and
    counted where mode 000 refuses nothing: on Windows and as root."""
    made = service(
        tmp_path, capsys, {**FILES, "api/deep/openapi.yaml": API.format("x")}
    )
    before = map_of(made.ws).read_bytes()
    target = made.clone / "api"
    if what == "file":
        target = target / "deep" / OPENAPI
    mode = stat.S_IMODE(target.stat().st_mode)
    target.chmod(0)
    try:
        if os.access(target, os.R_OK):
            pytest.skip("mode 000 refuses nothing here: counted, never a pass")
        run = si(capsys, made.ws)
    finally:
        target.chmod(mode)
    held = "\n".join(held_lines(run))
    assert run.code == 2, run.out
    assert (
        f"billing/{target.relative_to(made.clone).as_posix()} ({service_index.UNREAD_NOW})"
        in held
    )
    changes = [f"({change.value})" for change in provenance.Change]
    assert not [word for word in (*changes, "--accept") if word in held], held
    again = si(capsys, made.ws, "--write")
    assert (again.code, held_lines(again)) == (0, []), again.out
    assert map_of(made.ws).read_bytes() == before


def test_an_edit_beside_an_unread_file_is_named_and_waits_for_that_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One document edited and another one unread now: both are named, each as what it is, and
    no `--accept` is printed. Once the second one can be read, the edit alone is held, with its
    `--accept`."""
    made = service(tmp_path, capsys, {**FILES, "other.openapi.yaml": API.format("x")})
    put(made.clone, {"other.openapi.yaml": API.format("y")})
    target = made.clone / OPENAPI
    mode = stat.S_IMODE(target.stat().st_mode)
    target.chmod(0)
    try:
        if os.access(target, os.R_OK):
            pytest.skip("mode 000 refuses nothing here: counted, never a pass")
        held = held_lines(si(capsys, made.ws))
    finally:
        target.chmod(mode)
    assert "billing/other.openapi.yaml (edited)" in held[0]
    assert f"billing/{OPENAPI} ({service_index.UNREAD_NOW})" in held[0]
    assert "--accept" not in "\n".join(held)
    held = held_lines(si(capsys, made.ws))
    assert service_index.UNREAD_NOW not in held[0] and "--accept" in held[-1]
