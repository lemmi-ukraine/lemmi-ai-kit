"""Tests for the memory-routing join: what it counts, what it lists, when it says NOT CHECKED, and
that nothing of a note or of a session reaches its output.

Every test runs the script as a process, in a project and a configuration directory made for
that test in a temporary folder: the working directory and `CLAUDE_CONFIG_DIR` are handed to
the process, so no test reads a real memory folder or a real transcript, and none changes its
own working directory. The folder is a short one on purpose: the host names a project's folder
after the project's whole path, so a path in these tests is about twice as long as the folder
it hangs from, and under a deep tmp_path it passes the Windows limit. The transcripts are JSON Lines written here, in the record
shapes the script's docstring names. The real format is the host's and is not documented, so
these tests show what the script does with those shapes, not that the host still writes them.

Each silence sits beside a fixture that prints: a NOT CHECKED cause beside a run that exits 0, a
write that is not counted beside one that is. The session id planted as a transcript's file name
is synthetic and built from pieces, never a fragment of a real one.

Pure stdlib, no network. Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_memory_routing_join.py"
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parent / "memory_routing_join.py"


def _load():
    """Import the script BY PATH, for the one constant a fixture needs: the line's marker."""
    spec = importlib.util.spec_from_file_location(
        "memory_routing_join_under_test", _SCRIPT
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


join = _load()

# The folder the host's plugin cache gives the pack that carries the hook: written out here, not
# read from the script, so a wrong name in the script cannot agree with itself.
_CORE_PLUGIN = "lemmi-ai-kit-core"
_SINCE = "2026-03-01"
_HOOK_STAMP = "20260301120000"
_HOOK_BUILD = "0.2.0-codex." + _HOOK_STAMP
_OLDER_BUILD = "0.2.0-codex.20260201120000"
_LATER_BUILD = "0.2.0-codex.20260310120000"
# Record times a day inside the window and well before it, whatever the local time zone.
_INSIDE = "2026-03-02T10:{:02d}:{:02d}.000Z"
_BEFORE = "2026-02-20T10:{:02d}:{:02d}.000Z"
_OLD_FILE_TIME = datetime(2026, 2, 1, 12, 0, 0).timestamp()

_LINE = f"A lesson in this note? Also record it via {join.LINE_MARKERS[0]} 5."
_OTHER_CONTEXT = "Another hook's context on the same call, which is not the line."
_WITH = "written with the line"
_WITHOUT = "written without the line"
_NO_CALL = "changed by no recorded call"

_NAME_MARKER = "NAMEMARKERQZX"
_TEXT_MARKER = "TEXTMARKERWVU"
# A synthetic session id in the host's shape, built from pieces so this file holds no such token.
_SESSION = "-".join(("12345678", "1234", "4abc", "8abc", "123456789abc"))


@pytest.fixture
def short_tmp():
    folder = Path(tempfile.mkdtemp(prefix="k")).resolve()
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class _World:
    """A configuration directory and a project made for one test, and the records to plant."""

    def __init__(self, root: Path) -> None:
        self.config = root / "config"
        self.project = root / "project"
        self.project.mkdir(parents=True)
        # The folder name the host derives from the project's path, written out here on purpose:
        # every slash, backslash and colon becomes a hyphen.
        self.folder = (
            self.config / "projects" / re.sub(r"[/\\:]", "-", str(self.project))
        )
        self.memory = self.folder / "memory"
        self.memory.mkdir(parents=True)
        self.intake_file = self.project / "notes" / "intake.md"
        self.intake_dir = self.project / "notes" / "store"
        self._records = 0

    # -- files ---------------------------------------------------------------------------

    def note(self, name: str, text: str = "a note\n", *, old: bool = False) -> Path:
        """A note on disk, changed now, or before the window when `old`."""
        path = self.memory / name
        path.write_text(text, encoding="utf-8")
        if old:
            os.utime(path, (_OLD_FILE_TIME, _OLD_FILE_TIME))
        return path

    def transcript(self, name: str, records: list) -> Path:
        """A transcript file: one JSON record per line, a string written as it is."""
        path = self.folder / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            item if isinstance(item, str) else json.dumps(item) for item in records
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    # -- records -------------------------------------------------------------------------

    def _record(self, kind: str, stamp: str, **fields) -> dict:
        self._records += 1
        when = stamp.format(self._records // 60, self._records % 60)
        return {
            "type": kind,
            "uuid": f"record-{self._records}",
            "timestamp": when,
            **fields,
        }

    def cite(
        self, version: str, stamp: str = _INSIDE, *, plugin: str = _CORE_PLUGIN
    ) -> dict:
        """A record that cites a build of `plugin`, by default Core, in a plugin cache path, as a
        skill load does."""
        cache = self.config / "plugins" / "cache" / "some-marketplace" / plugin
        text = f"Base directory for this skill: {cache / version / 'skills' / 'some-skill'}"
        return self._record("user", stamp, message={"role": "user", "content": text})

    def write(
        self, tool: str, path: Path, call_id: str, stamp: str = _INSIDE, **more
    ) -> dict:
        """A file-tool call on `path`."""
        block = {
            "type": "tool_use",
            "id": call_id,
            "name": tool,
            "input": {"file_path": str(path), **more},
        }
        return self._record(
            "assistant", stamp, message={"role": "assistant", "content": [block]}
        )

    def result(
        self, call_id: str, stamp: str = _INSIDE, *, error: bool = False
    ) -> dict:
        block = {"type": "tool_result", "tool_use_id": call_id, "content": "done"}
        if error:
            block["is_error"] = True
        return self._record("user", stamp, message={"role": "user", "content": [block]})

    def context(self, call_id: str, text: str = _LINE, stamp: str = _INSIDE) -> dict:
        """The record the host writes for a hook's added context on one call."""
        attachment = {
            "type": "hook_additional_context",
            "content": [text],
            "hookName": "PostToolUse:Write",
            "toolUseID": call_id,
            "hookEvent": "PostToolUse",
        }
        return self._record("attachment", stamp, attachment=attachment)

    def note_write(
        self, path: Path, call_id: str, *, line: bool, tool: str = "Write"
    ) -> list:
        """A successful note write, with the hook's line when `line`."""
        records = [self.write(tool, path, call_id), self.result(call_id)]
        return records + ([self.context(call_id)] if line else [])

    # -- the run ---------------------------------------------------------------------------

    def run(self, *extra: str, since: str = _SINCE, intake: bool = True):
        """The script as a process, started in the project with this configuration directory."""
        env = {
            key: value
            for key, value in os.environ.items()
            if key != "CLAUDE_CONFIG_DIR"
        }
        env["CLAUDE_CONFIG_DIR"] = str(self.config)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        command = [sys.executable, "-B", str(_SCRIPT), "--since", since]
        command += ["--hook-build", _HOOK_STAMP]
        if (
            intake
        ):  # relative to the working directory, as a project's own command names them
            command += [
                "--intake-file",
                "notes/intake.md",
                "--intake-dir",
                "notes/store",
            ]
        return subprocess.run(
            [*command, *extra],
            cwd=self.project,
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )


def _counts(stdout: str) -> dict:
    """The printed `label: value` lines, by label."""
    found = {}
    for line in stdout.splitlines():
        label, separator, value = line.strip().partition(": ")
        if separator:
            found[label] = value
    return found


def _listing(root: Path) -> dict:
    """Every file under `root` with its size and hash, and every folder, by relative path."""
    found = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_file():
            data = path.read_bytes()
            found[relative] = (len(data), hashlib.sha256(data).hexdigest())
        else:
            found[relative + "/"] = (0, "")
    return found


def _list_rows(path: Path) -> dict:
    """The note list as {name: (row number, state)}; the first line is its header."""
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines and lines[0].startswith("row\t"), lines[:1]
    rows = {}
    for line in lines[1:]:
        cells = line.split("\t")
        rows[cells[-1]] = (int(cells[0]), cells[1])
    return rows


def _measured(root: Path) -> _World:
    """A world the script can measure: one session on the hook's build with one note write."""
    world = _World(root)
    records = [world.cite(_HOOK_BUILD)]
    records += world.note_write(world.note("alpha.md"), "call-alpha", line=True)
    world.transcript("session-one", records)
    return world


# ------------------------------------------------------------------------- what it counts


def test_it_counts_sessions_by_build_and_note_writes_lines_and_intake_writes(
    short_tmp: Path,
) -> None:
    world = _World(short_tmp)
    one, two, three = (
        world.note(f"note-{name}.md") for name in ("one", "two", "three")
    )
    first = world.write("Write", one, "call-a1")
    world.transcript(
        "session-a",
        [
            world.cite(_HOOK_BUILD),
            first,
            world.result("call-a1"),
            world.context("call-a1"),
            world.write("Edit", world.intake_file, "call-a2"),
            world.result("call-a2"),
            *world.note_write(two, "call-a3", line=True, tool="Edit"),
            world.write("Write", world.intake_dir / "some-task.md", "call-a4"),
            world.result("call-a4"),
            world.write("MultiEdit", three, "call-a5"),
            world.result("call-a5"),
            world.context("call-a5", _OTHER_CONTEXT),
            world.write("Write", world.intake_dir / "README.md", "call-a6"),
            world.write("Write", world.memory / "MEMORY.md", "call-a7"),
            world.write("Write", world.project / "src" / "module.py", "call-a8"),
            first,  # one repeated record
            "this line is not JSON",
        ],
    )
    world.transcript(
        "session-b",
        [world.cite(_OLDER_BUILD), world.write("Write", world.note("b.md"), "call-b1")],
    )
    # No Core build: the path it cites is another plugin's, stamped like a build with the hook.
    world.transcript(
        "session-c",
        [
            world.cite(_LATER_BUILD, plugin="another-plugin"),
            world.write("Write", world.note("c.md"), "call-c1"),
        ],
    )
    # A transcript below the top level, a sub-agent's, is not read.
    world.transcript(
        "session-a/subagents/agent-one",
        [
            world.cite(_HOOK_BUILD),
            world.write("Write", world.note("d.md"), "call-d1"),
        ],
    )

    done = world.run()

    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["transcripts read"] == "3"
    assert counts["transcripts in the window"] == "3"
    assert counts["sessions on a build that carries the hook"] == "1"
    assert counts["sessions on an older build"] == "1"
    assert counts["sessions citing no build"] == "1"
    assert counts["note-write calls"] == "3"
    assert counts["with the line"] == "2"
    assert counts["without the line"] == "1"
    assert counts["followed by an intake write"] == "2"
    assert counts["lines skipped as not a JSON record"] == "1"
    assert counts["repeated records left out, of those that hold a count"] == "1"
    assert counts["note-write calls in the window, all sessions"] == "5"
    assert counts["index writes in the window, all sessions"] == "1"
    assert counts["failed note-write calls, in no count above"] == "0"
    assert counts["lines delivered in a session not counted on such a build"] == "0"


def test_a_later_build_carries_the_hook_and_the_build_cited_most_decides(
    short_tmp: Path,
) -> None:
    """A session on a build stamped after the hook's counts. A session that cites the older build
    in most records is on the older build, though it names the hook's build once: so a session
    that only looked at a newer build's folder is not counted on it."""
    world = _World(short_tmp)
    world.transcript(
        "session-later",
        [
            world.cite(_LATER_BUILD),
            *world.note_write(world.note("later.md"), "call-1", line=True),
        ],
    )
    world.transcript(
        "session-mostly-older",
        [
            world.cite(_OLDER_BUILD),
            world.cite(_OLDER_BUILD),
            world.cite(_HOOK_BUILD),
            *world.note_write(world.note("older.md"), "call-2", line=False),
        ],
    )

    counts = _counts(world.run().stdout)

    assert counts["sessions on a build that carries the hook"] == "1"
    assert counts["sessions on an older build"] == "1"
    assert (counts["note-write calls"], counts["with the line"]) == ("1", "1")
    assert counts["without the line"] == "0"
    assert counts["note-write calls in the window, all sessions"] == "2"


def test_a_failed_call_and_a_call_before_the_window_are_not_note_writes(
    short_tmp: Path,
) -> None:
    """Beside one counted note write: a note write whose result is an error, which ran no hook,
    and one made before the window opened. The failed calls are printed where they were set apart:
    on the hook's build, and over all sessions for note writes and for index writes, so a count
    of calls made by another instrument can be reconciled with these."""
    world = _World(short_tmp)
    index = world.memory / "MEMORY.md"
    world.transcript(
        "session-one",
        [
            world.cite(_HOOK_BUILD, _BEFORE),
            world.write("Write", world.note("early.md"), "call-early", _BEFORE),
            world.result("call-early", _BEFORE),
            world.cite(_HOOK_BUILD),
            *world.note_write(world.note("counted.md"), "call-counted", line=True),
            world.write("Edit", world.note("failed.md"), "call-failed"),
            world.result("call-failed", error=True),
            world.write("Write", index, "call-index"),
            world.result("call-index"),
            world.write("Edit", index, "call-index-failed"),
            world.result("call-index-failed", error=True),
        ],
    )
    # A session on an older build, whose one note write failed: in the all-session count only.
    world.transcript(
        "session-two",
        [
            world.cite(_OLDER_BUILD),
            world.write("Edit", world.note("older.md"), "call-older-failed"),
            world.result("call-older-failed", error=True),
        ],
    )

    counts = _counts(world.run().stdout)

    assert counts["note-write calls"] == "1"
    assert (counts["with the line"], counts["without the line"]) == ("1", "0")
    assert counts["failed note-write calls, in no count above"] == "1"
    assert counts["note-write calls in the window, all sessions"] == "1"
    assert counts["index writes in the window, all sessions"] == "1"
    assert (
        counts["failed note-write calls in the window, all sessions, set apart"] == "2"
    )
    assert counts["failed index writes in the window, all sessions, set apart"] == "1"


def test_a_record_a_resumed_session_copied_counts_once_in_the_session_that_wrote_it(
    short_tmp: Path,
) -> None:
    """The second transcript opens with a copy of the first one's records, as a resumed session
    does, then cites the hook's build and writes its own note. The copied note write stays with
    the older session, and is not a write without the line on the hook's build."""
    world = _World(short_tmp)
    copied = [
        world.cite(_OLDER_BUILD),
        *world.note_write(world.note("first.md"), "call-first", line=False),
    ]
    world.transcript("session-one", copied)
    # The same call once more under a record id of its own, as a copy that was given new ids.
    renamed = {**copied[1], "uuid": "record-renamed"}
    world.transcript(
        "session-two",
        [
            *copied,
            renamed,
            world.cite(_HOOK_BUILD),
            *world.note_write(world.note("second.md"), "call-second", line=True),
        ],
    )

    counts = _counts(world.run().stdout)

    # Of the copied records, the tool result holds nothing this script counts; the renamed
    # record is left out by its call's id.
    assert counts["repeated records left out, of those that hold a count"] == str(
        len(copied) - 1 + 1
    )
    assert counts["sessions on a build that carries the hook"] == "1"
    assert counts["sessions on an older build"] == "1"
    assert (counts["note-write calls"], counts["without the line"]) == ("1", "0")
    assert counts["note-write calls in the window, all sessions"] == "2"


def test_an_intake_write_is_credited_to_the_latest_note_write_before_it(
    short_tmp: Path,
) -> None:
    world = _World(short_tmp)
    world.transcript(
        "session-one",
        [
            world.cite(_HOOK_BUILD),
            world.write("Write", world.intake_file, "call-before-any-note"),
            *world.note_write(world.note("one.md"), "call-1", line=True),
            *world.note_write(world.note("two.md"), "call-2", line=True),
            world.write("Edit", world.intake_file, "call-intake"),
            world.write("Edit", world.intake_file, "call-intake-again"),
            *world.note_write(world.note("three.md"), "call-3", line=True),
        ],
    )

    counted = _counts(world.run().stdout)
    not_named = _counts(world.run(intake=False).stdout)

    assert counted["note-write calls"] == "3"
    assert counted["followed by an intake write"] == "1"
    assert not_named["note-write calls"] == "3"
    assert not_named["followed by an intake write"].startswith("not counted")


# --------------------------------------------------------------------------- the note list


def test_the_note_list_gives_each_changed_note_a_row_and_a_state_and_nothing_is_changed(
    short_tmp: Path,
) -> None:
    world = _World(short_tmp)
    alpha, bravo = world.note("alpha.md"), world.note("bravo.md")
    world.note("charlie.md")
    delta = world.note("delta.md", old=True)
    echo = world.note("echo.md")
    world.note("MEMORY.md")
    records = [world.cite(_HOOK_BUILD)]
    records += world.note_write(alpha, "call-alpha", line=True)
    records += world.note_write(bravo, "call-bravo", line=False)
    records += [world.write("Write", delta, "call-delta", _BEFORE)]
    # Written twice, once with the line and once without it: a write of it lacked the line.
    records += world.note_write(echo, "call-echo-1", line=True)
    records += world.note_write(echo, "call-echo-2", line=False, tool="Edit")
    world.transcript("session-one", records)
    out = short_tmp / "out"
    out.mkdir()
    list_file = out / "note-list.tsv"
    before = (_listing(world.config), _listing(world.project))
    assert len(before[0]) >= 8, (
        "the listing of the configuration directory reads too little"
    )

    done = world.run("--list", str(list_file))

    assert done.returncode == 0, done.stdout + done.stderr
    assert _list_rows(list_file) == {
        "alpha.md": (1, _WITH),
        "bravo.md": (2, _WITHOUT),
        "charlie.md": (3, _NO_CALL),
        "echo.md": (4, _WITHOUT),
    }
    counts = _counts(done.stdout)
    assert counts["notes changed since the window opened"] == "4"
    assert [counts[f"row {number}"] for number in (1, 2, 3, 4)] == [
        _WITH,
        _WITHOUT,
        _NO_CALL,
        _WITHOUT,
    ]
    assert (_listing(world.config), _listing(world.project)) == before


def _list_cells(path: Path) -> dict:
    """The note list as {name: its tab-separated cells}; the first line is its header."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return {line.split("\t")[-1]: line.split("\t") for line in lines[1:]}


@pytest.mark.parametrize("build", ["hook", "older", "none"])
@pytest.mark.parametrize("line", [True, False])
def test_a_note_state_follows_the_lines_delivery_whatever_build_its_session_cited(
    build: str, line: bool, short_tmp: Path
) -> None:
    """The state says whether the line came back with every recorded write of the note. It is not
    the session's build that decides it: a line that arrived in a session which cited no build is
    a line that arrived. The list file keeps the calls apart by build."""
    world = _World(short_tmp)
    anchor, probe = world.note("anchor.md"), world.note("probe.md")
    # One session on the hook's build and a note it wrote with the line, so that the script can
    # measure at all (a window with no such session is NOT CHECKED).
    world.transcript(
        "session-anchor",
        [world.cite(_HOOK_BUILD), *world.note_write(anchor, "call-anchor", line=True)],
    )
    cited = {
        "hook": [world.cite(_HOOK_BUILD)],
        "older": [world.cite(_OLDER_BUILD)],
        "none": [],
    }[build]
    world.transcript(
        "session-probe",
        [*cited, *world.note_write(probe, "call-probe", line=line)],
    )
    out = short_tmp / "out"
    out.mkdir()
    list_file = out / "note-list.tsv"

    done = world.run("--list", str(list_file))

    assert done.returncode == 0, done.stdout + done.stderr
    assert _list_rows(list_file) == {
        "anchor.md": (1, _WITH),
        "probe.md": (2, _WITH if line else _WITHOUT),
    }
    # The counts are unchanged by it: only a session on the hook's build is counted on that build,
    # and a line that arrived anywhere else is printed apart.
    counted = build == "hook"
    counts = _counts(done.stdout)
    assert counts["note-write calls"] == ("2" if counted else "1")
    assert counts["with the line"] == str(1 + int(line and counted))
    assert counts["without the line"] == str(int(counted and not line))
    assert counts["lines delivered in a session not counted on such a build"] == str(
        int(line and not counted)
    )
    # The list file splits the note's calls by build: on the hook's build, and in other sessions.
    cells = _list_cells(list_file)["probe.md"]
    assert cells[2:6] == (
        ["1", str(int(line)), "0", "0"] if counted else ["0", "0", "1", str(int(line))]
    )


def test_a_note_written_in_two_sessions_is_with_the_line_only_when_every_write_carried_it(
    short_tmp: Path,
) -> None:
    world = _World(short_tmp)
    all_with = world.note("all-with.md")
    early_miss = world.note("early-miss.md")
    late_miss = world.note("late-miss.md")
    world.transcript(
        "session-hook",
        [
            world.cite(_HOOK_BUILD),
            *world.note_write(all_with, "call-h1", line=True),
            *world.note_write(early_miss, "call-h2", line=False),
            *world.note_write(late_miss, "call-h3", line=True),
        ],
    )
    world.transcript(
        "session-older",
        [
            world.cite(_OLDER_BUILD),
            *world.note_write(late_miss, "call-o1", line=False),
        ],
    )
    world.transcript(
        "session-none",
        [
            *world.note_write(all_with, "call-n1", line=True),
            *world.note_write(early_miss, "call-n2", line=True),
        ],
    )
    out = short_tmp / "out"
    out.mkdir()
    list_file = out / "note-list.tsv"

    done = world.run("--list", str(list_file))

    assert done.returncode == 0, done.stdout + done.stderr
    assert _list_rows(list_file) == {
        "all-with.md": (1, _WITH),
        "early-miss.md": (2, _WITHOUT),
        "late-miss.md": (3, _WITHOUT),
    }
    cells = _list_cells(list_file)
    assert cells["all-with.md"][2:6] == ["1", "1", "1", "1"]
    assert cells["early-miss.md"][2:6] == ["1", "0", "1", "1"]
    assert cells["late-miss.md"][2:6] == ["1", "1", "1", "0"]


def test_without_a_list_file_no_list_is_written(short_tmp: Path) -> None:
    world = _measured(short_tmp)
    before = _listing(short_tmp)

    done = world.run()

    assert done.returncode == 0
    assert _counts(done.stdout)["note list"].startswith("not written")
    assert _listing(short_tmp) == before


# ------------------------------------------------------------------- when it cannot see


def test_it_says_not_checked_with_the_cause_and_exits_2_when_it_cannot_see(
    short_tmp: Path,
) -> None:
    """Each cause in turn, beside a world that is measured and exits 0."""
    assert _measured(short_tmp / "measured").run().returncode == 0

    no_folder = _measured(short_tmp / "no-folder")
    shutil.rmtree(no_folder.folder)
    none_in_window = _World(short_tmp / "none-in-window")
    none_in_window.transcript(
        "session-one",
        [
            none_in_window.cite(_HOOK_BUILD, _BEFORE),
            none_in_window.write(
                "Write", none_in_window.note("n.md"), "call-1", _BEFORE
            ),
        ],
    )
    none_on_the_build = _World(short_tmp / "none-on-the-build")
    none_on_the_build.transcript(
        "session-one",
        [
            none_on_the_build.cite(_OLDER_BUILD),
            *none_on_the_build.note_write(
                none_on_the_build.note("n.md"), "call-1", line=False
            ),
        ],
    )
    none_on_the_build.transcript(
        "session-two",
        [none_on_the_build.write("Write", none_on_the_build.note("m.md"), "call-2")],
    )

    # Each cause is named by what was missing, so one cause cannot stand in for another.
    expected = (
        (no_folder, "no projects folder"),
        (none_in_window, "inside the window"),
        (none_on_the_build, "carries the hook"),
    )
    for world, cause in expected:
        done = world.run()
        assert done.returncode == 2, done.stdout + done.stderr
        assert done.stdout.startswith("NOT CHECKED: "), done.stdout
        assert cause in done.stdout, done.stdout
        others = [text for _world, text in expected if text != cause]
        assert not any(text in done.stdout for text in others), done.stdout
        assert "note-write calls" not in done.stdout, (
            "counts were printed beside NOT CHECKED"
        )


def test_a_project_whose_path_holds_a_dot_is_found_in_the_folder_the_host_names(
    short_tmp: Path,
) -> None:
    """The host names the folder of a path that holds a dot with each dot replaced by a hyphen
    too, and the script reads it once one of its transcripts records the project as the
    directory it started in: until then the folder may be another directory's, and it is NOT
    CHECKED. The name with the dot kept, which the fixture writes, is still tried first: where
    both folders exist, that one is read."""
    world = _World(short_tmp / "dotted.v2")
    kept = world.folder
    dashed = kept.with_name(re.sub(r"[^A-Za-z0-9]", "-", kept.name))
    kept.rename(dashed)
    world.folder, world.memory = dashed, dashed / "memory"
    records = [
        world.cite(_HOOK_BUILD),
        *world.note_write(world.note("alpha.md"), "call-alpha", line=True),
    ]
    world.transcript("session-one", records)

    unproven = world.run()

    assert unproven.returncode == 2, unproven.stdout + unproven.stderr
    assert "holds no readable session that records the directory" in unproven.stdout, (
        unproven.stdout
    )
    started = {**records[0], "cwd": str(world.project)}
    world.transcript("session-one", [started, *records[1:]])

    done = world.run()

    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["note-write calls in the window, all sessions"] == "1", done.stdout

    world.folder, world.memory = kept, kept / "memory"
    world.memory.mkdir(parents=True)
    world.transcript(
        "session-two",
        [
            world.cite(_HOOK_BUILD),
            *world.note_write(world.note("beta.md"), "call-beta", line=True),
            *world.note_write(world.note("gamma.md"), "call-gamma", line=True),
        ],
    )

    done = world.run()

    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["note-write calls in the window, all sessions"] == "2", done.stdout


def test_a_dotted_twin_is_not_checked_when_its_dashed_name_finds_another_directorys_folder(
    short_tmp: Path,
) -> None:
    """A directory the host never ran in whose path, each dot replaced, names another
    directory's folder is NOT CHECKED: that folder's transcripts record the other directory as
    the one they started in. Here the twin has a dot where its neighbour has a hyphen; the home
    directory's folder is the same case, as this script has no rule of its own for the home
    directory. The neighbour's folder, named as the host names it, is read from the neighbour."""
    world = _World(short_tmp / "x.y" / "a-b")
    named = world.folder.with_name(re.sub(r"[^A-Za-z0-9]", "-", world.folder.name))
    world.folder.rename(named)
    world.folder, world.memory = named, named / "memory"
    world.transcript(
        "session-one",
        [
            {**world.cite(_HOOK_BUILD), "cwd": str(world.project)},
            *world.note_write(world.note("alpha.md"), "call-alpha", line=True),
        ],
    )
    # The folder is read from the directory its sessions started in.
    assert world.run().returncode == 0
    world.project = short_tmp / "x.y" / "a.b" / "project"
    world.project.mkdir(parents=True)

    done = world.run()

    assert done.returncode == 2, done.stdout + done.stderr
    assert done.stdout.startswith("NOT CHECKED: "), done.stdout
    assert "those that record one started in another one" in done.stdout, done.stdout
    assert "note-write calls" not in done.stdout, done.stdout


def _named_as_the_host_names_it(world: _World) -> _World:
    """`world` with its folder renamed as the host names a path that holds a dot."""
    named = world.folder.with_name(re.sub(r"[^A-Za-z0-9]", "-", world.folder.name))
    world.folder.rename(named)
    world.folder, world.memory = named, named / "memory"
    return world


def _started(world: _World, directory: object) -> dict:
    """A record on the hook's build that carries `directory` as its working directory."""
    return {**world.cite(_HOOK_BUILD), "cwd": str(directory)}


def test_a_path_with_a_space_an_underscore_and_an_accent_is_found_as_the_host_names_it(
    short_tmp: Path,
) -> None:
    """The host names such a path's folder with a "-" for each of them, as for a dot. The folder is
    read when a session in it started here, and NOT CHECKED when each started elsewhere."""
    world = _named_as_the_host_names_it(_World(short_tmp / "a b_c \u00e9.d"))
    assert "-a-b-c---d-" in world.folder.name
    write = world.note_write(world.note("alpha.md"), "call-alpha", line=True)
    world.transcript("session-one", [_started(world, world.project), *write])

    done = world.run()

    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert counts["note-write calls in the window, all sessions"] == "1", done.stdout

    world.transcript("session-one", [_started(world, short_tmp / "a-b-c---d"), *write])

    done = world.run()

    assert done.returncode == 2, done.stdout + done.stderr
    assert "started in another one" in done.stdout, done.stdout


def test_a_dotted_folder_is_asked_through_each_main_session_where_it_started(
    short_tmp: Path,
) -> None:
    """Only a main-session transcript counts, by the first directory it records, and any one of
    them is enough: a session that started in the twin and later moved here, and a sub-agent that
    started here, do not make the folder this project's; a later main session that started here
    does."""
    world = _named_as_the_host_names_it(_World(short_tmp / "w" / "a.b"))
    twin = short_tmp / "w" / "a-b" / "project"
    twin.mkdir(parents=True)
    world.transcript(
        "session-one",
        [
            _started(world, twin),
            *world.note_write(world.note("alpha.md"), "call-alpha", line=True),
            _started(world, world.project),
        ],
    )
    world.transcript(
        "session-one/subagents/agent-one", [_started(world, world.project)]
    )

    refused = world.run()

    assert refused.returncode == 2, refused.stdout + refused.stderr
    assert "started in another" in refused.stdout, refused.stdout

    world.transcript(
        "session-two",
        [world.cite(_HOOK_BUILD), _started(world, world.project)],
    )
    world.transcript("session-zed", [_started(world, twin)])

    done = world.run()

    assert done.returncode == 0, done.stdout + done.stderr


def test_a_recorded_directory_that_cannot_be_a_path_does_not_hide_the_folder(
    short_tmp: Path,
) -> None:
    """A transcript whose first `cwd` holds a NUL character, read before the project's own
    session, names no directory: the folder is still read."""
    world = _named_as_the_host_names_it(_World(short_tmp / "dotted.v2"))
    world.transcript("session-one", [{"type": "user", "cwd": "/x\u0000y"}])

    assert "started in another" in world.run().stdout

    world.transcript(
        "session-two",
        [
            _started(world, world.project),
            *world.note_write(world.note("alpha.md"), "call-alpha", line=True),
        ],
    )

    done = world.run()

    assert done.returncode == 0, done.stdout + done.stderr


def test_a_byte_that_is_not_utf_8_does_not_hide_the_recorded_directory(
    short_tmp: Path,
) -> None:
    """The line that carries the `cwd` of the only transcript holds one byte that is not UTF-8:
    the directory is still read from it, as the extractor reads it, and so is the folder."""
    world = _named_as_the_host_names_it(_World(short_tmp / "dotted.v2"))
    path = world.transcript(
        "session-one",
        [
            {"type": "user", "cwd": str(world.project), "note": "BADBYTE"},
            world.cite(_HOOK_BUILD),
            *world.note_write(world.note("alpha.md"), "call-alpha", line=True),
        ],
    )
    path.write_bytes(path.read_bytes().replace(b"BADBYTE", b"\xff"))

    done = world.run()

    assert done.returncode == 0, done.stdout + done.stderr


def test_the_advice_to_run_elsewhere_is_given_only_for_a_session_started_elsewhere(
    short_tmp: Path,
) -> None:
    """With no recorded directory, nothing shows that another folder is the right one, so the
    advice is not printed; it is when a session that was read started in another one."""
    world = _named_as_the_host_names_it(_World(short_tmp / "dotted.v2"))
    records = [
        world.cite(_HOOK_BUILD),
        *world.note_write(world.note("alpha.md"), "call-alpha", line=True),
    ]
    world.transcript("session-one", records)

    silent = world.run()

    assert silent.returncode == 2, silent.stdout + silent.stderr
    assert "run from the folder" not in silent.stdout, silent.stdout

    world.transcript("session-one", [_started(world, short_tmp), *records])

    advised = world.run()

    assert advised.returncode == 2, advised.stdout + advised.stderr
    assert "run from the folder" in advised.stdout, advised.stdout


def test_a_missing_memory_folder_or_an_undecodable_transcript_is_not_checked_and_names_nothing(
    short_tmp: Path,
) -> None:
    world = _measured(short_tmp)
    assert world.run().returncode == 0  # the fixture is measured before it is broken

    kept = short_tmp / "memory-kept"
    shutil.move(str(world.memory), str(kept))
    no_memory = world.run()
    shutil.move(str(kept), str(world.memory))
    assert world.run().returncode == 0  # and again once the folder is back

    (world.folder / f"{_SESSION}.jsonl").write_bytes(
        b"\xff\xfe\xfd no transcript \xff\n"
    )
    undecodable = world.run()

    for done, cause in ((no_memory, "memory folder"), (undecodable, "read or decoded")):
        assert done.returncode == 2, done.stdout + done.stderr
        assert done.stdout.startswith("NOT CHECKED: "), done.stdout
        assert cause in done.stdout, done.stdout
        for stream in (done.stdout, done.stderr):
            assert _SESSION not in stream and "alpha" not in stream


def test_a_failure_inside_the_script_is_not_checked_and_prints_no_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    def raises(_args):
        raise RuntimeError(f"planted {_SESSION}")

    # The measuring function is replaced to prove the guard bites: the entry point must turn a
    # failure it did not expect into NOT CHECKED, and print neither its message nor a traceback,
    # either of which could carry a path, a note's name or a session id.
    monkeypatch.setattr(join, "measure", raises)

    code = join.main(["--since", _SINCE, "--hook-build", _HOOK_STAMP])

    printed = capsys.readouterr()
    assert code == 2 and printed.out.startswith("NOT CHECKED: ")
    assert _SESSION not in printed.out + printed.err
    assert "Traceback" not in printed.out + printed.err


# ------------------------------------------------- nothing private in the output, and the list


def _private_world(root: Path) -> _World:
    """A measured world with a marker in a note's name, another in its text, on disk and in the
    Write call that wrote it, and a synthetic session id as the transcript's name and in every
    record."""
    world = _World(root)
    body = f"a lesson about {_TEXT_MARKER}\n"
    note = world.note(f"note-{_NAME_MARKER}.md", body)
    records = [world.cite(_HOOK_BUILD)]
    records += [world.write("Write", note, "call-marked", content=body)]
    records += [world.result("call-marked"), world.context("call-marked")]
    records += world.note_write(world.note("plain.md"), "call-plain", line=False)
    world.transcript(
        _SESSION, [{**record, "sessionId": _SESSION} for record in records]
    )
    return world


def test_the_output_holds_counts_and_rows_and_the_names_go_only_to_the_list_file(
    short_tmp: Path,
) -> None:
    world = _private_world(short_tmp)
    out = short_tmp / "out"
    out.mkdir()
    list_file = out / "note-list.tsv"

    done = world.run("--list", str(list_file))

    assert done.returncode == 0, done.stdout + done.stderr
    counts = _counts(done.stdout)
    assert (counts["note-write calls"], counts["with the line"]) == ("2", "1")
    assert {counts["row 1"], counts["row 2"]} == {_WITH, _WITHOUT}
    for stream in (done.stdout, done.stderr):
        for private in (
            _NAME_MARKER,
            _TEXT_MARKER,
            _SESSION,
            "plain.md",
            str(short_tmp),
        ):
            assert private not in stream, private
    listed = list_file.read_text(encoding="utf-8")
    assert _list_rows(list_file) == {
        f"note-{_NAME_MARKER}.md": (1, _WITH),
        "plain.md": (2, _WITHOUT),
    }
    assert _TEXT_MARKER not in listed and _SESSION not in listed


def test_a_list_path_inside_the_configuration_directory_is_refused(
    short_tmp: Path,
) -> None:
    world = _private_world(short_tmp)
    inside = world.memory / "note-list.tsv"
    before = _listing(world.config)

    done = world.run("--list", str(inside))

    assert done.returncode == 2 and done.stdout.startswith("NOT CHECKED: ")
    assert _listing(world.config) == before


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_as_the_list_is_refused_and_never_waited_on(
    short_tmp: Path,
) -> None:
    """Opening a named pipe for writing waits for a reader: a run that does ends at the timeout."""
    world = _private_world(short_tmp)
    pipe = short_tmp / "note-list.tsv"
    os.mkfifo(pipe)

    done = world.run("--list", str(pipe))

    assert done.returncode == 2, done.stdout + done.stderr
    assert "the list path is not a regular file; nothing was written" in done.stdout


def test_a_list_path_inside_a_repository_is_refused_unless_git_ignores_it(
    short_tmp: Path,
) -> None:
    git = shutil.which("git")
    if git is None:
        pytest.skip(
            "git is not on this machine: the refusal inside a repository was not run"
        )
    world = _private_world(short_tmp)
    repository = short_tmp / "repository"
    subprocess.run([git, "init", "--quiet", str(repository)], check=True)
    inside = repository / "note-list.tsv"

    refused = world.run("--list", str(inside))

    assert refused.returncode == 2, refused.stdout + refused.stderr
    assert refused.stdout.startswith("NOT CHECKED: ")
    assert not inside.exists(), "a refused list was written"
    for stream in (refused.stdout, refused.stderr):
        assert _NAME_MARKER not in stream and _SESSION not in stream

    # The control: the same path once the repository ignores it.
    (repository / ".gitignore").write_text("note-list.tsv\n", encoding="utf-8")
    accepted = world.run("--list", str(inside))
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
    assert _NAME_MARKER in inside.read_text(encoding="utf-8")
