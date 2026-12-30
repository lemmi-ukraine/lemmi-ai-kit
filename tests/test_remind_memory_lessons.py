"""The memory-lesson hook adds one line after a memory-note write, and otherwise nothing.

`plugins/core/hooks/remind_memory_lessons.py` runs after a successful Write, Edit or MultiEdit. It
is off until a project holds `.ai/memory-lesson-hook.json` with `{"enabled": true}`. Switched on, it
prints one reply when the written file is a memory note: a file directly inside the `memory` folder
of one per-project folder of the host's configuration directory, and not the index. The reply holds
one fixed line that asks for a reusable lesson to be recorded through task-learnings as well.

The hook is registered for every adopter of Core and runs after every file write, so what these
tests pin is mostly silence: a path that is no note, a tool that is not one of the three, no switch
file, a switch that says false, a payload it cannot use. Each silent case sits beside a note write
that prints in the same test, so the probe is shown able to see what it reports as absent.

What only a reviewer can judge, the wording of the line, is not pinned. Its properties are: at most
200 ASCII characters on one line, no path and no file name, and a step number that resolves to the
section of task-learnings that holds the entry format.

Nothing of a note reaches the output: two notes that differ in name and content get byte-identical
replies, a marker planted in a note or in an unusable switch file is in neither stream, and the
script changes no file. The Windows spellings of a note path are built from pieces, so they run on
any system and no line of this file holds a machine path.
"""

import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest
from test_hook_registration import (
    _readme_section,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit import checks

_REPO_ROOT = Path(__file__).resolve().parents[1]
_HOOK = _REPO_ROOT / "plugins" / "core" / "hooks" / "remind_memory_lessons.py"
_SKILLS = _REPO_ROOT / "plugins" / "core" / "skills"
_TASK_LEARNINGS = _SKILLS / "task-learnings" / "SKILL.md"
_JOIN = (
    _REPO_ROOT
    / "plugins"
    / "learning"
    / "skills"
    / "session-retrospective"
    / "scripts"
    / "memory_routing_join.py"
)

_SWITCH_NAME = "memory-lesson-hook.json"
_ON = '{"enabled": true}'
_TOOLS = ("Write", "Edit", "MultiEdit")
_MARKER = "PLANTED-MARKER-QZX"
_OTHER_MARKER = "SECOND-MARKER-WVU"
_LIMIT = 200
_SEP = chr(92)  # a backslash, so that no line of this file holds a Windows path


@cache
def _hook() -> ModuleType:
    """The hook, loaded once from its file (it is a script, not a package)."""
    assert _HOOK.is_file(), f"the hook script does not exist: {_HOOK}"
    spec = importlib.util.spec_from_file_location("remind_memory_lessons", _HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _line() -> str:
    return cast(str, _hook().LINE)


def _decide(raw: bytes, environ: Mapping[str, str]) -> str:
    """The deciding function, called in this process: a failure in it raises here."""
    decide = cast(Callable[[bytes, Mapping[str, str]], str], _hook().decide)
    return decide(raw, environ)


def _is_note(file_path: str, config_dir: str) -> bool:
    return cast(Callable[[str, str], bool], _hook().is_memory_note)(
        file_path, config_dir
    )


# ------------------------------------------------------------------------------ the fixtures


def _project(
    root: Path, switch: str | bytes | None = _ON, name: str = "project"
) -> Path:
    """A project folder, with the switch file holding `switch` (none when it is None)."""
    project = root / name
    (project / ".ai").mkdir(parents=True)
    if switch is not None:
        data = switch if isinstance(switch, bytes) else switch.encode("utf-8")
        (project / ".ai" / _SWITCH_NAME).write_bytes(data)
    return project


def _config(root: Path, name: str = "config") -> Path:
    """A configuration directory that holds one per-project folder with a memory folder."""
    config = root / name
    (config / "projects" / "some-project" / "memory").mkdir(parents=True)
    return config


def _note(config: Path, name: str = "note.md") -> Path:
    return config / "projects" / "some-project" / "memory" / name


def _env(config: Path, project: Path) -> dict[str, str]:
    return {"CLAUDE_CONFIG_DIR": str(config), "CLAUDE_PROJECT_DIR": str(project)}


def _payload(
    tool: str, file_path: object, project: Path | None, **tool_input: object
) -> bytes:
    """What the host hands a PostToolUse hook on stdin, with the fields its hooks reference names."""
    data: dict[str, object] = {
        "session_id": "synthetic-session",
        "hook_event_name": "PostToolUse",
        "tool_name": tool,
        "tool_input": {"file_path": file_path, **tool_input},
        "tool_response": {"filePath": file_path, "type": "create"},
        "tool_use_id": "synthetic-tool-use",
    }
    if project is not None:
        data["cwd"] = str(project)
    return json.dumps(data).encode("utf-8")


def _windows(*parts: str, drive: str = "C") -> str:
    """A Windows path built from pieces: a drive letter, a colon, and backslashes between parts."""
    return drive + ":" + _SEP + _SEP.join(parts)


def _context(out: str) -> str:
    """The line a reply carries. The reply must be the one shape the host reads a context from."""
    reply = cast(dict[str, Any], json.loads(out))
    assert set(reply) == {"hookSpecificOutput"}, reply
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {"hookEventName", "additionalContext"}, inner
    assert inner["hookEventName"] == "PostToolUse"
    assert isinstance(inner["additionalContext"], str)
    return inner["additionalContext"]


def _run_as_script(
    stdin: bytes, environ: Mapping[str, str], cwd: Path, timeout: float = 60
) -> "subprocess.CompletedProcess[bytes]":
    """The real contract, as the host runs it: a process that reads stdin and prints JSON."""
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR")
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(environ)
    return subprocess.run(
        [sys.executable, "-B", str(_HOOK)],
        input=stdin,
        capture_output=True,
        env=env,
        cwd=cwd,
        timeout=timeout,
        check=False,
    )


def _listing(root: Path) -> dict[str, tuple[int, str]]:
    """Every file under `root` with its size and hash, and every folder, by relative path."""
    found: dict[str, tuple[int, str]] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_file():
            data = path.read_bytes()
            found[relative] = (len(data), hashlib.sha256(data).hexdigest())
        else:
            found[relative + "/"] = (0, "")
    return found


# ------------------------------------------------- a note write gets the line, nothing else does


@pytest.mark.parametrize("tool", _TOOLS)
def test_a_note_write_gets_the_line_under_each_of_the_tools_that_write_a_file(
    tool: str, tmp_path: Path
) -> None:
    config, project = _config(tmp_path), _project(tmp_path)

    out = _decide(_payload(tool, str(_note(config)), project), _env(config, project))

    assert _context(out) == _line()


def test_a_windows_note_path_is_recognised_in_every_spelling_on_any_system(
    tmp_path: Path,
) -> None:
    """The path test is a function of strings, so the Windows forms run wherever this test does:
    backslashes, forward slashes, and the drive letter in the other case than the configuration
    directory's, each way."""
    project = _project(tmp_path)
    upper = _windows("Users", "someone", ".claude")
    lower = _windows("Users", "someone", ".claude", drive="c")
    tail = ("projects", "some-project", "memory", "note.md")
    spellings = {
        "backslashes": (upper, _SEP.join((upper, *tail))),
        "forward slashes": (upper, "/".join((upper.replace(_SEP, "/"), *tail))),
        "a lower-case drive letter, the configuration directory's in upper case": (
            upper,
            _SEP.join((lower, *tail)),
        ),
        "an upper-case drive letter, the configuration directory's in lower case": (
            lower,
            _SEP.join((upper, *tail)),
        ),
        "a configuration directory spelled with forward slashes and a trailing one": (
            upper.replace(_SEP, "/") + "/",
            _SEP.join((upper, *tail)),
        ),
    }

    for label, (config_dir, path) in spellings.items():
        assert _is_note(path, config_dir), label
        environ = {"CLAUDE_CONFIG_DIR": config_dir, "CLAUDE_PROJECT_DIR": str(project)}
        assert _context(_decide(_payload("Edit", path, project), environ)) == _line(), (
            label
        )
    # The control: the same spellings are no note under another configuration directory.
    elsewhere = _windows("Users", "another", ".claude")
    for label, (_config_dir, path) in spellings.items():
        assert not _is_note(path, elsewhere), label


def test_a_path_that_is_no_note_and_a_tool_that_writes_no_file_are_silent(
    tmp_path: Path,
) -> None:
    """Through the deciding function, so a failure raises and cannot read as silence. The note
    prints first: the fixture can produce the line, so each silence below is the path's."""
    config, project = _config(tmp_path), _project(tmp_path)
    environ = _env(config, project)
    memory = _note(config).parent
    assert _context(_decide(_payload("Write", str(_note(config)), project), environ))

    silent = {
        "the index": memory / "MEMORY.md",
        "a file in a subfolder of the memory folder": memory / "topics" / "note.md",
        "a memory folder inside the project": project / "memory" / "note.md",
        "the same shape outside the configuration directory": tmp_path
        / "elsewhere"
        / "projects"
        / "some-project"
        / "memory"
        / "note.md",
        "a sub-agent's memory folder in the configuration directory": config
        / "agent-memory"
        / "some-agent"
        / "note.md",
        "a sub-agent's memory folder in the project": project
        / ".claude"
        / "agent-memory"
        / "some-agent"
        / "note.md",
        "an ordinary file": project / "src" / "module.py",
        # Two near-misses beyond the seven shapes above.
        "a folder whose name only starts like the configuration directory's": tmp_path
        / "config-copy"
        / "projects"
        / "some-project"
        / "memory"
        / "note.md",
        "a file beside the memory folder": memory.parent / "note.md",
    }
    for label, path in silent.items():
        for tool in _TOOLS:
            assert _decide(_payload(tool, str(path), project), environ) == "", label

    for tool in ("Read", "NotebookEdit", "Bash", ""):
        raw = _payload(tool, str(_note(config)), project)
        assert _decide(raw, environ) == "", f"a note path under the tool {tool!r}"


def test_the_switch_file_is_not_read_for_a_path_that_is_no_note(tmp_path: Path) -> None:
    """An unusable switch file gives a warning for a note write, the control, and nothing for any
    other write: so the file is read only after a note is recognised."""
    config = _config(tmp_path)
    project = _project(tmp_path, switch="not json at all")
    environ = _env(config, project)

    warned = _decide(_payload("Write", str(_note(config)), project), environ)
    other = _decide(
        _payload("Write", str(project / "src" / "module.py"), project), environ
    )

    assert set(cast(dict[str, Any], json.loads(warned))) == {"systemMessage"}
    assert other == ""


def test_without_the_variable_the_configuration_directory_is_dot_claude_in_the_home_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    in_home = _note(_config(home, ".claude"))
    named = _config(tmp_path, "named")
    project = _project(tmp_path)
    # Process state the hook reads: the home folder, under the name each system gives it.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    no_variable = {"CLAUDE_PROJECT_DIR": str(project)}
    with_variable = {**no_variable, "CLAUDE_CONFIG_DIR": str(named)}

    assert (
        _context(_decide(_payload("Write", str(in_home), project), no_variable))
        == _line()
    )
    assert _decide(_payload("Write", str(in_home), project), with_variable) == ""
    assert (
        _context(_decide(_payload("Write", str(_note(named)), project), with_variable))
        == _line()
    )


# --------------------------------------------------------- the switch decides, and is off by default


@pytest.mark.parametrize(
    "switch",
    [None, '{"enabled": false}', "{}"],
    ids=["no switch file", "enabled is false", "an empty object"],
)
def test_the_hook_is_silent_until_the_switch_says_true_and_reads_it_at_every_write(
    switch: str | None, tmp_path: Path
) -> None:
    config = _config(tmp_path)
    project = _project(tmp_path, switch)
    raw = _payload("Write", str(_note(config)), project)
    environ = _env(config, project)
    file = project / ".ai" / _SWITCH_NAME

    assert _decide(raw, environ) == ""
    file.write_text(_ON, encoding="utf-8")
    assert _context(_decide(raw, environ)) == _line()  # the same payload, switched on
    file.unlink()
    assert _decide(raw, environ) == ""  # and off again at the next write


def _unusable(marker: str) -> dict[str, bytes]:
    """Five switch files the hook cannot use, each holding `marker`."""
    return {
        "not JSON": f"{marker} is not json".encode(),
        "not UTF-8": b"\xff\xfe\xfd " + marker.encode("ascii"),
        "a JSON list": json.dumps([marker]).encode("utf-8"),
        "an unknown key": json.dumps({"enabled": True, marker: 1}).encode("utf-8"),
        "enabled is no boolean": json.dumps({"enabled": marker}).encode("utf-8"),
    }


@pytest.mark.parametrize("kind", sorted(_unusable(_MARKER)))
def test_an_unusable_switch_gives_one_warning_and_no_line_and_echoes_nothing(
    kind: str, tmp_path: Path
) -> None:
    """Never silent, because silence is what an absent switch gives; and never the line."""
    config = _config(tmp_path)
    project = _project(tmp_path, switch=_unusable(_MARKER)[kind])

    done = _run_as_script(
        _payload("Write", str(_note(config)), project), _env(config, project), project
    )

    assert (done.returncode, done.stderr) == (0, b"")
    reply = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert set(reply) == {"systemMessage"}, reply
    assert isinstance(reply["systemMessage"], str) and reply["systemMessage"]
    assert b"additionalContext" not in done.stdout
    assert _MARKER.encode("ascii") not in done.stdout + done.stderr


def test_a_warning_names_the_kind_of_problem_and_is_fixed_text(tmp_path: Path) -> None:
    """Each kind of unusable file gets its own warning, and the same kind holding another marker
    gets the same bytes: so the kind is named and nothing of the file is in the warning."""
    config = _config(tmp_path)
    warnings: dict[str, str] = {}
    for index, kind in enumerate(sorted(_unusable(_MARKER))):
        replies: list[str] = []
        for marker in (_MARKER, _OTHER_MARKER):
            project = _project(
                tmp_path, switch=_unusable(marker)[kind], name=f"{marker}-{index}"
            )
            raw = _payload("Write", str(_note(config)), project)
            replies.append(_decide(raw, _env(config, project)))
        assert replies[0] == replies[1], kind
        warnings[kind] = replies[0]

    assert len(set(warnings.values())) == len(warnings) == 5, warnings


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_in_place_of_the_switch_file_does_not_hold_the_write(
    tmp_path: Path,
) -> None:
    """A hook that waits for the pipe's writer holds the session after every note until the host
    kills it, 10 seconds later. The pipe gets the warning a folder in its place gets. The control
    is a regular file, read whole whatever its size."""
    config = _config(tmp_path)
    project = _project(tmp_path, switch=_ON + " " * 100_000)
    switch = project / ".ai" / _SWITCH_NAME
    raw, environ = _payload("Write", str(_note(config)), project), _env(config, project)
    assert _context(_decide(raw, environ)) == _line()
    switch.unlink()
    switch.mkdir()
    folder = _decide(raw, environ)
    assert set(json.loads(folder)) == {"systemMessage"}
    switch.rmdir()
    os.mkfifo(switch)

    done = _run_as_script(raw, environ, project, timeout=10)

    assert (done.returncode, done.stderr) == (0, b"")
    assert done.stdout.decode("ascii") == folder


def test_the_project_folder_comes_from_the_variable_then_from_the_payload(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path)
    on = _project(tmp_path, name="switched-on")
    off = _project(tmp_path, switch=None, name="no-switch")
    note = str(_note(config))
    only_config = {"CLAUDE_CONFIG_DIR": str(config)}

    assert _context(_decide(_payload("Write", note, off), _env(config, on))) == _line()
    assert _context(_decide(_payload("Write", note, on), only_config)) == _line()
    assert _decide(_payload("Write", note, None), only_config) == ""
    # The variable wins in the other direction too: it names the project with no switch.
    assert _decide(_payload("Write", note, on), _env(config, off)) == ""


# ------------------------------------------------- the reply's shape and the line's properties


def test_the_reply_is_one_ascii_json_object_that_carries_only_the_context(
    tmp_path: Path,
) -> None:
    config, project = _config(tmp_path), _project(tmp_path)

    done = _run_as_script(
        _payload("Write", str(_note(config)), project), _env(config, project), project
    )

    assert (done.returncode, done.stderr) == (0, b"")
    text = done.stdout.decode("ascii")  # bytes that are not ASCII raise here
    reply = cast(dict[str, Any], json.loads(text))
    assert set(reply) == {"hookSpecificOutput"}, (
        "no decision, no block, nothing misplaced"
    )
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {"hookEventName", "additionalContext"}
    assert inner["hookEventName"] == "PostToolUse"
    assert inner["additionalContext"] == _line()


def _line_problems(text: str) -> list[str]:
    """What keeps a text from being the hook's line: each rule the line must meet, by name."""
    problems: list[str] = []
    if len(text) > _LIMIT:
        problems.append("longer than the limit")
    if "\n" in text or "\r" in text:
        problems.append("more than one line")
    if not text.isascii():
        problems.append("not ASCII")
    if "/" in text or _SEP in text:
        problems.append("holds a path separator")
    if re.search(r"\w\.md\b", text):
        problems.append("names a Markdown file")
    return problems


def test_the_line_is_one_short_ascii_line_that_names_no_path_and_no_file() -> None:
    """The checker is fired at one planted string per rule first, then at the longest string it
    must accept, then at the line."""
    planted = {
        "longer than the limit": "x" * (_LIMIT + 1),
        "more than one line": "a first line\na second line",
        "not ASCII": "a caf" + chr(0xE9) + " in the line",
        "holds a path separator": "record it in docs" + "/" + "notes",
        "names a Markdown file": "record it in NOTES" + ".md" + " today",
    }
    for rule, text in planted.items():
        assert _line_problems(text) == [rule], text
    assert _line_problems("x" * _LIMIT) == []

    assert _line_problems(_line()) == []


def _sections(text: str) -> dict[int, str]:
    """Each `Step N` section of a skill: the lines under its heading, up to the next heading of
    the same or a higher level. A heading inside a code fence is example text, not a heading."""
    lines = text.split("\n")
    headings: list[tuple[int, int, int | None]] = []  # line index, level, step number
    inside = False
    for index, line in enumerate(lines):
        if re.match(r"\s*(?:```|~~~)", line):
            inside = not inside
            continue
        if inside:
            continue
        heading = re.match(r"(#{1,6}) (?:Step (\d+)\b)?", line)
        if heading is not None:
            step = int(heading.group(2)) if heading.group(2) else None
            headings.append((index, len(heading.group(1)), step))
    found: dict[int, str] = {}
    for position, (index, level, step) in enumerate(headings):
        if step is None:
            continue
        end = next(
            (
                later
                for later, later_level, _step in headings[position + 1 :]
                if later_level <= level
            ),
            len(lines),
        )
        found[step] = "\n".join(lines[index + 1 : end])
    return found


def _missing_entry_fields(skill_text: str, step: int) -> list[str]:
    """The required entry fields the step's section does not hold: all of them when the skill has
    no such step."""
    section = _sections(skill_text).get(step, "")
    return [
        field
        for field in checks.LEARNINGS_REQUIRED_FIELDS
        if f"**{field}**" not in section
    ]


def test_the_step_the_line_names_is_the_one_that_holds_the_entry_format() -> None:
    """The line sends a session to a numbered step of task-learnings. The number is read from the
    line and resolved in the shipped skill: that step's section must hold the entry format, with
    every field the lint requires. A copy whose steps are renumbered fails the same check."""
    named = re.search(r"task-learnings Step (\d+)\b", _line())
    assert named is not None, "the line names no step of task-learnings"
    step = int(named.group(1))
    shipped = _TASK_LEARNINGS.read_text(encoding="utf-8")

    assert checks.LEARNINGS_REQUIRED_FIELDS, (
        "the lint requires no field: nothing to find"
    )
    assert _missing_entry_fields(shipped, step) == []

    renumbered = re.sub(
        r"^(#{1,6} Step )(\d+)\b",
        lambda found: found.group(1) + str(int(found.group(2)) + 1),
        shipped,
        flags=re.MULTILINE,
    )
    assert renumbered != shipped
    assert _missing_entry_fields(renumbered, step) == list(
        checks.LEARNINGS_REQUIRED_FIELDS
    )
    assert _missing_entry_fields(shipped, 99) == list(checks.LEARNINGS_REQUIRED_FIELDS)


def _quotes_once(text: str, phrase: str) -> bool:
    """Whether `text` holds `phrase` exactly once, whitespace folded (a quoted line may wrap)."""
    return " ".join(text.split()).count(" ".join(phrase.split())) == 1


def test_the_readme_and_the_docstring_quote_the_line_the_hook_prints() -> None:
    """Two copies of one fact, twice: the README's section on this hook and the hook's own
    docstring each quote the line and name the switch file. Both are read back from the hook's
    constants, so a line reworded in the code and not in the prose is reported."""
    line = _line()
    assert _quotes_once(f"before {line} after", line)
    assert not _quotes_once(f"{line} and again {line}", line)
    assert not _quotes_once(f"before {line[:-1]}! after", line)

    section = _readme_section("### The memory-lesson hook")
    docstring = _hook().__doc__
    assert docstring is not None, "the hook has no docstring"
    switch = "/".join(cast(tuple[str, ...], _hook().CONFIG_PARTS))
    assert switch.endswith(_SWITCH_NAME)
    for text in (section, docstring):
        assert _quotes_once(text, line)
        assert f"`{switch}`" in text


@cache
def _join() -> ModuleType:
    """The script that counts this hook's line in the transcripts, loaded from its file. It is
    registered by name while it loads, because its data classes look their module up."""
    assert _JOIN.is_file(), f"the join script does not exist: {_JOIN}"
    spec = importlib.util.spec_from_file_location("memory_routing_join", _JOIN)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[spec.name]
    return module


def test_the_join_script_judges_a_path_as_the_hook_does_and_knows_its_line() -> None:
    """Two copies of one rule: the script that counts memory-note writes in the transcripts holds
    its own copy of the hook's path test, because both run as stand-alone files. A table of
    spellings, notes and near-misses is put to both, and the answers must agree. The script finds
    the hook's line by a marker, which the line must hold."""
    join_is_note = cast(Callable[[str, str], bool], _join().is_memory_note)
    upper = _windows("Users", "someone", ".claude")
    lower = _windows("Users", "someone", ".claude", drive="c")
    posix = "/".join(("", "srv", "someone", ".claude"))
    bases = (upper, lower, upper.replace(_SEP, "/"), posix, posix + "-copy")
    tails = (
        ("projects", "some-project", "memory", "note.md"),
        ("projects", "some-project", "memory", "MEMORY.md"),
        ("projects", "some-project", "memory", "topics", "note.md"),
        ("projects", "some-project", "memory", ""),
        ("projects", "some-project", "note.md"),
        ("projects", "..", "memory", "note.md"),
        ("projects", "memory", "note.md"),
        ("agent-memory", "some-agent", "note.md"),
        ("memory", "note.md"),
    )
    paths = [
        separator.join((base, *tail))
        for base in bases
        for tail in tails
        for separator in (_SEP, "/")
    ]
    configs = (upper, lower, upper.replace(_SEP, "/") + "/", posix, "")

    answers = [
        (_is_note(path, config), join_is_note(path, config))
        for config in configs
        for path in paths
    ]

    assert all(hook == join for hook, join in answers)
    notes = sum(1 for hook, _join_answer in answers if hook)
    assert 0 < notes < len(answers), "the table holds only one answer"
    markers = cast(tuple[str, ...], _join().LINE_MARKERS)
    assert markers and any(marker in _line() for marker in markers)


# ------------------------------------------------ nothing of a note is echoed, nothing is written


def _three_note_writes(config: Path, project: Path) -> list[bytes]:
    """Two Writes to different notes with different content, and one Edit. A marker is in each
    note's file name, in its content and in the edited strings; the notes are on disk."""
    first = _note(config, f"first-{_MARKER}.md")
    second = _note(config, f"second-{_OTHER_MARKER}-{_MARKER}.md")
    first.write_text(f"{_MARKER} first body\n", encoding="utf-8")
    second.write_text(f"a different, longer body {_MARKER}\n" * 3, encoding="utf-8")
    return [
        _payload("Write", str(first), project, content=f"{_MARKER} first body\n"),
        _payload(
            "Write",
            str(second),
            project,
            content=f"a different, longer body {_MARKER}\n" * 3,
        ),
        _payload(
            "Edit",
            str(first),
            project,
            old_string=f"{_MARKER} first",
            new_string=f"{_MARKER} changed",
            replace_all=False,
        ),
    ]


def test_different_notes_get_byte_identical_replies_that_hold_nothing_of_a_note(
    tmp_path: Path,
) -> None:
    config, project = _config(tmp_path), _project(tmp_path)
    environ = _env(config, project)

    runs = [
        _run_as_script(raw, environ, project)
        for raw in _three_note_writes(config, project)
    ]

    assert [run.returncode for run in runs] == [0, 0, 0]
    assert len({run.stdout for run in runs}) == 1, "the replies differ"
    assert _context(runs[0].stdout.decode("ascii")) == _line()
    for run in runs:
        assert _MARKER.encode("ascii") not in run.stdout + run.stderr
        assert _OTHER_MARKER.encode("ascii") not in run.stdout + run.stderr


def test_the_script_changes_no_file_in_the_project_or_the_memory_folder(
    tmp_path: Path,
) -> None:
    config, project = _config(tmp_path), _project(tmp_path)
    environ = _env(config, project)
    payloads = _three_note_writes(config, project)
    before = (_listing(project), _listing(config))
    assert len(before[0]) >= 2 and len(before[1]) >= 5, "the listings read too little"

    for raw in payloads:
        done = _run_as_script(raw, environ, project)
        assert _context(done.stdout.decode("ascii")) == _line()

    assert (_listing(project), _listing(config)) == before


# --------------------------------------------------------------------------- the hook fails open


def _main_out(
    raw: bytes,
    environ: Mapping[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> str:
    """What the entry point prints for `raw` on stdin, run in this process."""
    # Process state the entry point reads: its standard input and its environment.
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
    for key, value in environ.items():
        monkeypatch.setenv(key, value)
    cast(Callable[[], None], _hook().main)()
    return capsys.readouterr().out


def test_a_payload_the_hook_cannot_use_is_silence_and_never_an_error(
    tmp_path: Path,
) -> None:
    config, project = _config(tmp_path), _project(tmp_path)
    environ = _env(config, project)
    note = str(_note(config))
    usable = cast(dict[str, Any], json.loads(_payload("Write", note, project)))
    assert _context(_decide(json.dumps(usable).encode("utf-8"), environ)) == _line()

    def without(key: str) -> dict[str, Any]:
        return {name: value for name, value in usable.items() if name != key}

    unusable: dict[str, object] = {
        "a list": [usable],
        "no tool_input": without("tool_input"),
        "a tool_input that is no object": {**usable, "tool_input": note},
        "no file_path": {**usable, "tool_input": {"content": "body"}},
        "a file_path that is a number": {**usable, "tool_input": {"file_path": 7}},
        "an empty file_path": {**usable, "tool_input": {"file_path": ""}},
        "a file_path that holds a NUL": {
            **usable,
            "tool_input": {"file_path": note + "\x00"},
        },
    }
    for label, payload in unusable.items():
        assert _decide(json.dumps(payload).encode("utf-8"), environ) == "", label


def test_a_payload_that_is_valid_json_but_for_one_byte_that_is_not_utf_8_is_silence(
    tmp_path: Path,
) -> None:
    """Not UTF-8 is an unusable payload even when everything else in it is a note's write: the
    one byte is the only difference from a payload that prints the line, so a lenient decode
    (replacing it and reading on) would print the line here."""
    config, project = _config(tmp_path), _project(tmp_path)
    environ = _env(config, project)
    mark = _MARKER.encode("ascii")
    whole = _payload("Write", str(_note(config)), project, content=_MARKER)
    # The control: the whole payload prints the line, and the marker is in its bytes once.
    assert whole.count(mark) == 1
    assert _context(_decide(whole, environ)) == _line()
    # One byte of the marker becomes a byte no UTF-8 text holds. What is left is still JSON.
    broken = whole.replace(mark, b"\xff" + mark[1:])
    assert broken != whole and b"\xff" in broken
    assert json.loads(broken.decode("utf-8", errors="replace"))["tool_name"] == "Write"
    assert _decide(broken, environ) == ""
    # The same through the real contract: a process that reads stdin, and exits 0 with no output.
    done = _run_as_script(broken, environ, tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    assert _context(_run_as_script(whole, environ, tmp_path).stdout.decode()) == _line()


def test_a_failure_inside_the_hook_is_a_message_and_not_a_crash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config, project = _config(tmp_path), _project(tmp_path)
    environ = {**_env(config, project), "TMPDIR": str(tmp_path)}  # for the mark
    raw = _payload("Write", str(_note(config)), project)

    def raises(_raw: bytes, _environ: Mapping[str, str]) -> str:
        raise RuntimeError("planted")

    # The control: the entry point prints the reply for this payload.
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()
    # The deciding function is replaced to prove the guard bites: the entry point must swallow a
    # failure it did not expect, and nothing else in the hook can be made to raise on demand.
    monkeypatch.setattr(_hook(), "decide", raises)
    said = json.loads(_main_out(raw, environ, monkeypatch, capsys))
    assert set(said) == {"systemMessage"}
