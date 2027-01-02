#!/usr/bin/env python3
"""Plant mutants in a copy of a project, run its pytest tests, and report
verdicts that cannot read as proof.

WHY THIS EXISTS
---------------
A reviewer proves a new test by planting a mutant, a change that breaks the
behaviour the test guards, and checking that the test then fails. Loops
written task by task gave false verdicts: a fixture error counted as a kill, a
replaced text that matched three sites, a stopped run's mutant taken for the
baseline, a copy that was not what the tests imported. This script takes the
mutants as data and refuses each of those shapes. It runs pytest only, in a
copy of the project, and never writes the project.

USAGE
-----
    uv tool run --python "~=3.11" python -B -E \\
        "${CLAUDE_SKILL_DIR}/scripts/mutant_run.py" \\
        --defs <mutants.toml> [--project <dir>] [--python <interpreter>] \\
        [--work <dir>] [--keep] [--timeout <s>] [--json <file>]

`--project` defaults to the current folder. `--python` is the interpreter
that runs pytest in the copy; without it, a copy that holds `uv.lock` gets its
own environment from `uv` (the copy's own `.venv`: the caller's
UV_PROJECT_ENVIRONMENT and VIRTUAL_ENV are not passed on, and an interpreter
that `uv` prints outside the copy is refused), and any other copy needs
`--python`. `--work` is a folder that is empty or holds a runner's
`manifest.json`, and is never removed; it keeps its snapshot, so before any
run a reused folder is compared with the project, and a file added, removed or
changed, or another project, refuses the run (exit 2, up to 10 paths named):
a project that changed needs a new folder. Without it the runner makes a
temporary folder and removes it, unless `--keep`. `--timeout` limits each
pytest run, 600 seconds by default. `--json` writes the report lines, the exit
code and the `error:` line (null when there is none) as JSON, at a path
outside the project that is not the definitions file: an earlier report there
is removed first (no other file is), and the file is written on every exit but
`--help`'s, a refusal of an argument included (a `--json` path that is itself
refused is left as it was). An option the runner does not know, or a value it
cannot read, is such a refusal: one `error:` line, exit 2. `--help` prints
this text and exits 0.

THE DEFINITIONS FILE (TOML)
---------------------------
    [run]       tests (node ids, required), new_tests (the round's new and
                changed tests), import_roots (folders of the copy put first on
                PYTHONPATH), probe_module (a module that must import from
                inside the copy)
    [[mutant]]  id, file (relative, no ".."), old, new, reason (required);
                commit, in place of `old`, `new` and `count`: the file comes
                back as it stood at that commit (`HEAD~1`, an id), which is
                the fault that really happened; count (how often `old`
                occurs, default 1); kind ("plant" on exactly one table,
                "harmless" on a version that is right too and must leave
                every test green); expect_tests (tests that must fail) and
                expect_message (a text one of their failures must contain)

The old file comes out of the project's own repository before any run, with the
line ends that git stores. Nothing is fetched: a commit that is not there (a
shallow clone lacks the older ones), one that holds no such file, a file that a
clone made with `--filter` lacks, and one that is the same as today's refuse
the run, and the line says what to do.

A key outside these, a missing required key, `old == new`, no plant or two, no
mutant besides the plant, `expect_message` on the plant (only `expect_tests`
judges a plant), either of the two on a harmless version, a harmless version
of another file than the plant's, `commit` beside what it replaces, a `file`
that is absolute or holds "..", a `file` that is a
test file (the file part, before "::", of an entry of `tests` or
`new_tests`, or a file named as pytest's defaults name them: `test_*.py`,
`*_test.py`, `conftest.py`), or an entry of `tests`, `new_tests` or
`expect_tests` that starts with "-" or "@" (pytest's options and argument
files) or whose file part is absolute or holds ".." refuses the file before
any run. A node id that names a file or a class selects every test under it;
after the baseline, an entry of `tests`, `new_tests` or `expect_tests` that
selects no test of it is refused. pytest's report names a test by the file
that defines it, so a test that a class inherits from another file is listed
under that base file, and an id that names it by the file that inherits it
selects nothing: name it by its base file.

WHAT IT DOES
------------
It copies the project's files (git's list when the project is a work tree,
else a walk) with a pristine snapshot beside the copy, runs the named tests
unchanged (the baseline), then the plant, which must fail every test of the
baseline that was not skipped (or its `expect_tests`), then each other mutant,
restoring the file after each, and last the unchanged tests once more (the
closing run). Each run is, in the copy,

    python -B -m pytest -q -p no:cacheprovider -o junit_family=xunit1
        --junitxml=<work>/junit/<label>.xml --basetemp=<work>/bt/<label>
        --rootdir=<copy> --confcutdir=<copy> <tests>

where `python` is the test interpreter, with PYTEST_ADDOPTS removed; the
folder that holds the basetemp is made first, and the last two options keep a
`conftest.py` above the work folder from running and keep node ids relative to
the copy (pytest still reads an ini file above the work folder when the copy
holds none, so keep the work folder outside such a tree). Before each run (the
baseline included) the files of the copy that the manifest does not list are
removed, so no run finds in the copy what an earlier run left; the copy's
top-level `.venv` and what the test interpreter's own set-up made are kept
(the manifest records them, so a reused work folder keeps them too). A path
that still differs from the copy the baseline started from (its bytes, its
mode, a link) makes the mutant unusable: it is not run. So does a mutant after
which a file that the test interpreter read no longer reads (a `.py` file
compiled, a `.json` file parsed, a `.toml` file parsed where it has
`tomllib`), or a `.py` file compiles with a warning it did not give: a
project's warning filters can make that warning an error, so such a mutant is
unusable even where they do not. A run stops before it starts, exit 2, when
the work folder's `copy`, `junit`, `logs` or `bt` folder became a link.

Verdicts come from the JUnit report, never from the exit code alone: pytest
9.1.1 exits 1 for a fixture error as for a failure, and exits 4, not 2, for a
node id whose module fails to import. `expect_message` is matched against the
JUnit `message` attribute and the lines of the failure text that start with
"E " (pytest's error lines), never against the test's own quoted source. A
kill not for its reason is counted with the survivors in the summary. `old` is
matched as the TOML file holds it, with line feeds, so a multi-line `old` is
found 0 times in a file with CRLF line endings and the mutant is unusable.
SIGTERM or SIGHUP (on POSIX) or Ctrl-C stops the pytest run, removes the lock
and a temporary work folder, prints `error: interrupted` and exits 2; from
the first of these signals on, all three are ignored, so a Ctrl-C while it
cleans up does nothing.

A fault from a commit is judged more strictly while it has no
`expect_message`. Only a test that failed at an assertion counts (its message
begins with `assert`, `AssertionError` or `Failed:`), because an old file often
lacks a name that today's tests use. And where `new_tests` is given, a failed
test outside it is an older one, and nothing counts: most often the old file
does not fit today's code any more. A test that was red before the fix too, or
that the fix changed, belongs into `new_tests`. Whether the first message is the
bug's own, only a person can say.

THE REPORT
----------
Stdout carries every line but `error:`, which goes to stderr. A character of a
test id, a path or a message that a terminal acts on is printed as its escape
(`\\x1b`, `\\n`); the `--json` file holds the character itself, as JSON writes it.

    restored: <path>
        a file put back from the snapshot (a stopped run's, or one that a
        run or the interpreter's set-up rewrote)
    removed: <path>
        a file a run left in the copy, removed before the next run
    old version <id>: <file> as in commit <id of the commit>
        one line for each `commit` in the definitions file
    provenance: <module> imported from <path>
        ends ", outside the copy" when it is, and no run follows
    logs: <folder>
        one <label>.txt per run, with all that pytest printed
    judged: commit <id>[ and <n> file(s) that differ from it: <path>[, ...]]
        | no commit known (<why>)
        the code that the verdicts are about; up to 10 paths, new files too
    run <label>: exit <code>, <n> tests, <s> s: <the pytest command line>
        exit 124: stopped at the limit
    baseline: green (<n> tests) | red: <node id>[, ...]
        | collected no test (pytest exit code <code>)
    to come: <n> runs, about <time> in all
        reckoned from the time of the baseline, with the closing run
    plant <id>: killed by <node id>[, ...] | not killed by <node id>[, ...]
        | unusable: <reason>
    mutant <id>: killed by <node id>[, ...] | survived
        | killed, not for its reason (failed: <node id>[, ...])
    first message under <id>: <text>
        behind the verdict on a fault from a commit under which a test
        failed: the message's first line and, where that does not say it,
        " / " and what was compared, or the two lines behind it; each up to
        200 characters
    not counted under <id>, failed at no assertion: <node id>[, ...]
        behind that line
    older tests fail under <id> too, so the old file does not fit today's code,
        or the fix changed these tests or made them green: <node id>[, ...]
        the same
    harmless <id>: green | unusable: <reason> | red, so a test depends on how
        the code is written, or this version is not harmless: <node id>[, ...]
    mutant <id>: unusable: <reason>
        collection error | errors, not failures | old text found <found>
        times, expected <declared> | timed out after <limit> s | run
        stopped early (<n> of <m> tests) | only tests failed that were not
        green in the baseline: <node id>[, ...] | the copy changed:
        <path>[, ...] | the mutated file is no longer valid Python (or
        JSON, TOML) | the mutated file gives a new warning: <warning>
    plant P: unusable: run stopped early (1 of 2 tests)
        the plant's own run stopped at a first failure
    closing: not green again, so no kill above stands: <why>
        the closing run; a "killed by" line above it then does not count
    new tests no mutant failed: <node id>[, ...]
        new_tests that no mutant but the plant failed
    summary: <k> killed, <s> survived, <u> unusable, exit <code>
        with harmless versions "<g> of <n> harmless green, " before the exit
    error: <message>
        a refused file, work folder, option or argument, an unexpected
        error, or `interrupted`

An unusable plant, or a blind one, stops the run before any other mutant.

EXIT CODES
    0  every mutant was killed, every harmless version left the tests green,
       and the closing run was green
    1  a mutant survived, or was killed not for its reason, or a harmless
       version turned a test red
    2  not measured: a refused file or option, a red or empty baseline, a
       plant that was blind or unusable, a module imported from outside the
       copy, any unusable mutant, a closing run that was not green, a stop
       by a signal, an unexpected error (one `error:` line with the last
       line of its traceback); 2 wins over 1

Exit 0 checks a reason only where `expect_tests` or `expect_message` names one,
or the fault comes from a commit, and it can come with a `new tests no mutant
failed` line. It can still be wrong when tests depend on their order, on chance
or on file times, on state outside the copy that the closing run misses (a
service, a `--python` environment, a process that left its session), or on the
length of their temporary folder, whose path ends in the mutant's id. It can
also be wrong when the mutant changes test code the runner does not know as
such (a helper or data only the tests read), or leaves a file that no longer
reads in a kind the runner does not read (any but `.py`, `.json` and `.toml`,
and `.toml` where the test interpreter has no `tomllib`). A plant whose
`expect_tests` were all skipped is accepted. A test with a skipped subtest
counts as skipped: its kill is dropped. The tests can write wherever you can:
pytest writes a run's JUnit report through a link that a test of that run left
in place of the `junit` folder or of the report, the `--json` file goes through
a link left in place of a folder above it, and when a test moves the work
folder away, the lock stays in it.

An old file that does not know a new option can fail a test's assertion on the
exit code, and an `assert` of the program itself reads as one of the test: so
read the first message. A harmless version has to stand in the plant's file, or
a file that no test loads would be green; it is green too when no test runs the
lines that it changes, so put the plant there.

Python 3.11 or later, standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import json
import ntpath
import os
import posixpath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import FrameType
from typing import BinaryIO, NoReturn, cast

# uv may pick an older interpreter than the kit's minimum, and `tomllib` needs 3.11.
if sys.version_info < (3, 11):  # noqa: UP036
    sys.stderr.write("error: Python 3.11 or later is required (tomllib)\n")
    raise SystemExit(2)

import tomllib  # noqa: E402

USAGE = (
    'uv tool run --python "~=3.11" python -B -E \\\n'
    '         "${CLAUDE_SKILL_DIR}/scripts/mutant_run.py" \\\n'
    "         --defs <mutants.toml> [--project <dir>] [--python <interpreter>] \\\n"
    "         [--work <dir>] [--keep] [--timeout <s>] [--json <file>]"
)
GIT_SECONDS = 60
KILL_WAIT_SECONDS = 5
DEFAULT_LIMIT_SECONDS = 600.0
TIMED_OUT_CODE = 124
EXIT_MEASURED_OK = 0
EXIT_SURVIVOR = 1
EXIT_NOT_MEASURED = 2
SIGNAL_EXIT_BASE = 128
NO_TEST_CODES = (4, 5)
PYTEST_STOP_CODES = (3, 4, 5)
BASELINE = "baseline"
KILLED = "killed"
SURVIVED = "survived"
UNUSABLE = "unusable"
WEAK = "killed, not for its reason"
PLANT_KIND = "plant"
HARMLESS_KIND = "harmless"
GREEN = "green"
RED = "red"
# What a table with `commit` does without: the whole file comes back.
REPLACED = ("old", "new", "count")
# How pytest's report begins the message of a failed assertion, whatever the style of its tracebacks: an
# `assert`, an AssertionError, a check of pytest's own. Any other message begins with its error's name.
ASSERTIONS = ("assert ", "AssertionError", "Failed: ")
SHOWN_OF_A_LINE = 200
# A git hook sets these, and git then answers for the repository that they name.
ANOTHER_REPOSITORY = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")
COLLECTION_FAILURE = "collection failure"
NOT_GREEN = "only tests failed that were not green in the baseline"
GIT = "git"
UV = "uv"
UV_ENVIRONMENT = "UV_PROJECT_ENVIRONMENT"
VIRTUAL_ENVIRONMENT = "VIRTUAL_ENV"
VENV = ".venv"
NAMED_PATHS = 10
NO_SELECTION = (
    "selects no test of the baseline (pytest names a test by the file that defines it, "
    "so an inherited test is listed under its base file)"
)
STOP_SIGNALS = ("SIGTERM", "SIGHUP", "SIGINT")
LOCK = ".lock"
MANIFEST = "manifest.json"
SKIPPED_FOLDERS = frozenset(
    {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules"}
)
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
TOP_KEYS = frozenset({"run", "mutant"})
RUN_KEYS = frozenset({"tests", "new_tests", "import_roots", "probe_module"})
MUTANT_REQUIRED = ("id", "file", "old", "new", "reason")
MUTANT_KEYS = frozenset(
    {*MUTANT_REQUIRED, "commit", "count", "kind", "expect_tests", "expect_message"}
)
PROVENANCE_CODE = (
    "import importlib, sys; print(importlib.import_module(sys.argv[1]).__file__)"
)
UV_PYTHON_CODE = "import sys; print(sys.executable)"
# The files the check below reads; pytest's default test files, which no mutant may change.
PARSED = (".py", ".json", ".toml")
TEST_FILES = ("test_*.py", "*_test.py", "conftest.py")
# Run by the test interpreter: exits with the reason when the first file parses and the second does
# not, or gives a warning the first does not give (a project's filters can make it an error).
# Written as one block with real line ends: a block line's end written `:\n` reads to the kit's
# shipped-file check as a Windows drive-letter path.
BROKEN_CODE = """\
import json, sys, warnings
def said(path):
    data = open(path, 'rb').read()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        try:
            if path.endswith('.json'): json.loads(data)
            elif not path.endswith('.toml'): compile(data, path, 'exec', dont_inherit=True)
            elif sys.version_info >= (3, 11): __import__('tomllib').loads(data.decode())
        except (SyntaxError, ValueError): return None
    return {f'{w.category.__name__}: {w.message}' for w in caught}
old, new = said(sys.argv[1]), said(sys.argv[2])
kind = {'.json': 'JSON', '.toml': 'TOML'}.get(sys.argv[1][-5:], 'Python')
if old is not None and new is None: sys.exit(f'the mutated file is no longer valid {kind}')
if old is not None and new - old: sys.exit(f'the mutated file gives a new warning: {min(new - old)}')"""
# `-o junit_family=xunit1` makes pytest write each test's file and line, which the node ids need.
PYTEST_FLAGS = (
    *("-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"),
    *("-o", "junit_family=xunit1"),
)


class Refusal(Exception):
    """A definitions file, work folder or option the runner refuses; main prints it as one `error:` line."""


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


# The same function stands in mutant_run.py, probe_checker.py and review_core.py, kept equal by the kit's
# own tests: a skill script is copied alone.
def harmless(text: str) -> str:
    """`text` for one printed line. What a terminal, or the host that shows the output, acts on is
    written out as its escape (`\\x1b`, `\\n`): a control character, a line or paragraph separator, a
    mark that turns the direction of the text, and a byte of a name that is not UTF-8 (a lone
    surrogate). Nothing else changes, so this does not ask `str.isprintable`, which is false for the
    joiners and the wide spaces that other languages are written with. A line break or a tab that the
    caller prints itself is added after this."""
    return re.sub(
        r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]",
        lambda found: ascii(found[0])[1:-1],
        text,
    )


@dataclass(frozen=True)
class Mutant:
    id: str
    file: str
    old: str
    new: str
    reason: str
    count: int
    plant: bool
    expect_tests: tuple[str, ...]
    expect_message: str | None
    commit: str | None
    harmless: bool


@dataclass(frozen=True)
class Definitions:
    tests: tuple[str, ...]
    new_tests: tuple[str, ...]
    import_roots: tuple[str, ...]
    probe_module: str | None
    mutants: tuple[Mutant, ...]


@dataclass(frozen=True)
class Case:
    """One `testcase` element of a JUnit report."""

    node: str
    failed: bool
    errored: bool
    text: str
    skipped: bool
    asserted: bool  # one of its failures is that of an assertion
    told: str  # what a person needs of that failure, else of the first


@dataclass(frozen=True)
class Junit:
    cases: tuple[Case, ...]
    collection_failed: bool


@dataclass(frozen=True)
class Run:
    """What one pytest run left: its exit code (None when it was stopped at the limit) and report."""

    code: int | None
    junit: Junit | None
    last_line: str


@dataclass(frozen=True)
class Verdict:
    kind: str
    text: str
    failed: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()  # lines behind the verdict's own


# ------------------------------------------------------------------------ the definitions file


def blame(path: Path, who: str, name: str, problem: str) -> Refusal:
    return Refusal(f"{path}: {who}: field {name}: {problem}")


def strings(path: Path, who: str, name: str, value: object) -> tuple[str, ...]:
    items = cast("list[object]", value) if isinstance(value, list) else None
    if items is None or not all(isinstance(item, str) and item for item in items):
        raise blame(path, who, name, "must be a list of non-empty strings")
    return tuple(cast("list[str]", items))


def id_list(path: Path, who: str, name: str, value: object) -> tuple[str, ...]:
    """A list of test ids: each entry names a place inside the project, never an option for pytest."""
    entries = strings(path, who, name, value)
    for entry in entries:
        if entry.startswith(("-", "@")) or unsafe_relative(entry.partition("::")[0]):
            problem = (
                f"{entry!r} is not a test id inside the project "
                "(no leading '-' or '@', no absolute path, no '..')"
            )
            raise blame(path, who, name, problem)
    return entries


def text_field(path: Path, who: str, table: dict[str, object], name: str) -> str:
    """A required string field of a table; only `new` may be empty, which deletes the old text."""
    value = table.get(name)
    if name not in table:
        raise blame(path, who, name, "missing")
    if not isinstance(value, str) or (name != "new" and not value):
        raise blame(path, who, name, "must be a non-empty string")
    return value


def unsafe_relative(name: str) -> bool:
    """Whether a path names a place outside the folder it is relative to."""
    return (
        not name
        or PurePosixPath(name).is_absolute()
        or PureWindowsPath(name).anchor != ""
        or ".." in re.split(r"[\\/]", name)
    )


def read_mutant(path: Path, position: int, raw: object) -> Mutant:
    if not isinstance(raw, dict):
        raise Refusal(f"{path}: mutant {position}: must be a table")
    table = cast("dict[str, object]", raw)
    named = table.get("id")
    who = f"mutant {named if isinstance(named, str) else position}"
    for name in table:
        if name not in MUTANT_KEYS:
            raise blame(path, who, name, "unknown key")
    commit = text_field(path, who, table, "commit") if "commit" in table else None
    for name in REPLACED:
        if commit is not None and name in table:
            problem = "does not go with commit, which puts the whole file back"
            raise blame(path, who, name, problem)
    ident, file, old, new, reason = (
        "" if commit and name in REPLACED else text_field(path, who, table, name)
        for name in MUTANT_REQUIRED
    )
    if not ID_PATTERN.fullmatch(ident) or ident == BASELINE:
        raise blame(
            path,
            who,
            "id",
            f"letters, digits, '.', '_' and '-' only, and not {BASELINE!r}",
        )
    if unsafe_relative(file):
        raise blame(path, who, "file", "must be relative to the project, with no '..'")
    if new == old and commit is None:
        raise blame(path, who, "new", "equals old, so the mutant changes nothing")
    count = table.get("count", 1)
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise blame(path, who, "count", "must be an integer of 1 or more")
    kind = table.get("kind")
    if kind not in (None, PLANT_KIND, HARMLESS_KIND):
        problem = f'must be "{PLANT_KIND}", "{HARMLESS_KIND}" or absent'
        raise blame(path, who, "kind", problem)
    for name in ("expect_tests", "expect_message"):
        if kind == HARMLESS_KIND and name in table:
            problem = "a harmless version must leave every test green"
            raise blame(path, who, name, problem)
    message = table.get("expect_message")
    if message is not None and (not isinstance(message, str) or not message):
        raise blame(path, who, "expect_message", "must be a non-empty string")
    if kind == PLANT_KIND and message is not None:
        raise blame(
            path, who, "expect_message", "the plant is judged by expect_tests alone"
        )
    expect = (
        id_list(path, who, "expect_tests", table["expect_tests"])
        if "expect_tests" in table
        else ()
    )
    return Mutant(
        ident,
        PurePosixPath(file).as_posix(),
        old,
        new,
        reason,
        count,
        kind == PLANT_KIND,
        expect,
        message,
        commit,
        kind == HARMLESS_KIND,
    )


def load_definitions(path: Path) -> Definitions:
    """Read and validate the definitions file; every refusal names the file, the mutant and the field."""
    try:
        # `-sig`: Windows PowerShell writes a byte order mark, which TOML does not know.
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise Refusal(f"{path}: cannot be read ({exc.strerror})") from exc
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise Refusal(f"{path}: not valid TOML: {exc}") from exc
    for name in data:
        if name not in TOP_KEYS:
            raise Refusal(f"{path}: unknown table {name!r}")
    run = data.get("run")
    if not isinstance(run, dict):
        raise Refusal(f"{path}: [run]: table missing")
    table = cast("dict[str, object]", run)
    for name in table:
        if name not in RUN_KEYS:
            raise blame(path, "[run]", name, "unknown key")
    if "tests" not in table:
        raise blame(path, "[run]", "tests", "missing")
    roots = strings(path, "[run]", "import_roots", table.get("import_roots", []))
    if any(unsafe_relative(root) for root in roots):
        raise blame(
            path,
            "[run]",
            "import_roots",
            "must be relative to the project, with no '..'",
        )
    module = table.get("probe_module")
    if module is not None and (not isinstance(module, str) or not module):
        raise blame(path, "[run]", "probe_module", "must be a non-empty string")
    raw = data.get("mutant", [])
    if not isinstance(raw, list):
        raise Refusal(f"{path}: mutant: must be an array of tables")
    mutants = tuple(
        read_mutant(path, n, item)
        for n, item in enumerate(cast("list[object]", raw), 1)
    )
    ids = [mutant.id for mutant in mutants]
    for ident in ids:
        if ids.count(ident) > 1:
            raise Refusal(f"{path}: mutant {ident}: field id: used twice")
    plants = [mutant.id for mutant in mutants if mutant.plant]
    if len(plants) != 1:
        raise Refusal(
            f'{path}: field kind: exactly one mutant must have kind = "{PLANT_KIND}", found '
            f"{len(plants)}" + (f": {', '.join(plants)}" if plants else "")
        )
    control = next(mutant.file for mutant in mutants if mutant.plant)
    for mutant in mutants:
        if mutant.harmless and mutant.file != control:
            problem = (
                f"the plant stands in {control}, so nothing shows that a test loads {mutant.file}; "
                "give this version a definitions file of its own, with a plant in the same file"
            )
            raise blame(path, f"mutant {mutant.id}", "file", problem)
    if len(mutants) == 1:
        raise Refusal(
            f"{path}: field mutant: the file holds the plant and no other mutant, so nothing is measured"
        )
    tests = id_list(path, "[run]", "tests", table["tests"])
    if not tests:
        raise blame(path, "[run]", "tests", "must name at least one test")
    new_tests = id_list(path, "[run]", "new_tests", table.get("new_tests", []))
    # A changed test fails, and that would read as a kill of the code it tests.
    named = {PurePosixPath(entry.partition("::")[0]) for entry in (*tests, *new_tests)}
    for mutant in mutants:
        file = PurePosixPath(mutant.file)
        if file in named or any(file.match(pattern) for pattern in TEST_FILES):
            problem = f"{mutant.file} is a test file; mutate the code it tests"
            raise blame(path, f"mutant {mutant.id}", "file", problem)
    return Definitions(tests, new_tests, roots, module, mutants)


# --------------------------------------------------------------------- starting programs


def git_files(project: Path) -> list[str] | None:
    """The files git lists for the project (tracked, and untracked but not ignored), relative to it;
    None when git is not found or the folder is not a work tree, which takes the walk instead. No file
    monitor starts: the project can name any program as one."""
    try:
        done = subprocess.run(
            [
                find_program(GIT),
                "-c",
                "core.fsmonitor=",
                "ls-files",
                "-co",
                "--exclude-standard",
                "-z",
            ],
            cwd=project,
            capture_output=True,
            check=False,
            timeout=GIT_SECONDS,
        )
    except FileNotFoundError:
        return None
    if done.returncode != 0:
        return None
    return [name for name in done.stdout.decode("utf-8").split("\0") if name]


def state_of(project: Path) -> str:
    """The project's last commit and the files that differ from it, new ones too: without them nobody
    can tell later which code a saved "9 killed" is about."""
    said: list[str] = []
    for asked in (
        ("rev-parse", "--short=12", "--verify", "HEAD"),
        ("status", "--porcelain", "-z", "--no-renames", "-uall", "--", "."),
    ):
        try:
            done = subprocess.run(
                [
                    find_program(GIT),
                    "--no-optional-locks",
                    "-c",
                    "core.fsmonitor=",
                    *asked,
                ],
                cwd=project,
                capture_output=True,
                check=False,
                timeout=GIT_SECONDS,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return "no commit known (git gave no answer)"
        if done.returncode != 0:
            return "no commit known (the project is no git repository with a commit)"
        said.append(done.stdout.decode("utf-8", errors="surrogateescape"))
    commit = f"commit {said[0].strip()}"
    changed = [entry[3:] for entry in said[1].split("\0") if entry]
    if not changed:
        return commit
    shown = ", ".join(changed[:NAMED_PATHS])
    more = len(changed) - NAMED_PATHS
    return (
        f"{commit} and {len(changed)} file(s) that differ from it: {shown}"
        f"{f', and {more} more' if more > 0 else ''}"
    )


def from_history(project: Path, commit: str, file: str) -> tuple[str, bytes]:
    """The id of a commit, and a file as it stood there, out of the project's own repository. Nothing is
    fetched: a file that the clone lacks git would get by itself, through a program that the repository's
    settings can name, so the refusal says which command does it."""
    instead = "give the fault as old and new"
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in ANOTHER_REPOSITORY
    }
    # A git before 2.45 does not know the first variable. No git has a transport named `_`.
    env |= {"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"}

    def ask(*asked: str) -> tuple[int, bytes]:
        try:
            done = subprocess.run(
                [
                    find_program(GIT),
                    "-c",
                    "core.fsmonitor=",
                    "-c",
                    "help.autocorrect=0",  # an older git would take a near name for the transport `_`
                    *asked,
                ],
                cwd=project,
                env=env,
                capture_output=True,
                check=False,
                timeout=GIT_SECONDS,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            problem = f"git gave no answer, so nothing says how {file} stood; {instead}"
            raise Refusal(problem) from None
        return done.returncode, done.stdout

    name = f"{commit}^{{commit}}"
    code, said = ask("rev-parse", "--verify", "--quiet", "--end-of-options", name)
    if code != 0:
        code, shallow = ask("rev-parse", "--is-shallow-repository")
        if code != 0:
            raise Refusal(
                "the project is no git repository, or one that git does not read (`git status` says why), "
                f"so nothing says how {file} stood; {instead}"
            )
        way = (
            "the clone is shallow, so fetch more of its history first, as with `git fetch --deepen 100`"
            if shallow.strip() == b"true"
            else "give one that `git log` lists"
        )
        raise Refusal(f"{commit} names no commit that this repository holds; {way}")
    found = said.decode("ascii").strip()
    short = found[:12]
    # `./` makes the name relative to the project, which can lie below the top of its repository.
    code, entry = ask("ls-tree", "-z", found, "--", f"./{file}")
    # Mode 100...: a file. Of a link (120000) git holds the name that it leads to, which is no program.
    if code == 0 and not entry.startswith(b"100"):
        raise Refusal(f"{file} is no file of commit {short}; {instead}")
    if code == 0:
        code, held = ask("cat-file", "blob", f"{found}:./{file}")
        if code == 0:
            return found, held
    fetch = shlex.join(["git", "cat-file", "-e", f"{short}:./{file}"])
    raise Refusal(
        f"this clone lacks {file} of commit {short}, and nothing is fetched here; "
        f"run `{fetch}` in the project to fetch it"
    )


def about(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min"


def uv_python(copy: Path, limit: float) -> str | None:
    """The interpreter of the copy's own environment, which `uv run --frozen` builds in the copy's
    `.venv`: the caller's UV_PROJECT_ENVIRONMENT and VIRTUAL_ENV are dropped, so uv writes nowhere
    else; None when uv is not found or does not print one."""
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in (UV_ENVIRONMENT, VIRTUAL_ENVIRONMENT)
    }
    env[UV_ENVIRONMENT] = str(copy / VENV)
    try:
        done = subprocess.run(
            [
                find_program(UV),
                "run",
                "--frozen",
                "--project",
                str(copy),
                "python",
                "-c",
                UV_PYTHON_CODE,
            ],
            cwd=copy,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=limit,
        )
    except FileNotFoundError:
        return None
    lines = done.stdout.strip().splitlines()
    return lines[-1] if done.returncode == 0 and lines else None


def stop(process: subprocess.Popen[bytes]) -> None:
    """Stop a run and what it started. On POSIX the run has a session of its own, so the whole
    process group is killed; on Windows only the process is, and that path has not been run."""
    if sys.platform == "win32":
        process.kill()
    else:
        # No process of the group is left, or only ended ones (macOS says EPERM for those).
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=KILL_WAIT_SECONDS)


def open_new(path: Path) -> BinaryIO:
    """A new file at `path`: a link that a test left there would be written through."""
    path.unlink(missing_ok=True)
    return path.open("xb")


def run_command(
    command: list[str], cwd: Path, env: dict[str, str], limit: float, log: Path
) -> int | None:
    """Run the test interpreter's command with its output in `log`; its exit code, or None when
    `limit` seconds were not enough and the run was stopped; any other stop of the runner stops
    the run too, and is raised again. The one start whose program the kit's
    census cannot prove: the first word is the interpreter the prober gave or `uv` printed."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with open_new(log) as sink:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=sink,
            stderr=subprocess.STDOUT,
            start_new_session=sys.platform != "win32",
        )
        try:
            return process.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            return None
        finally:
            # On a normal end too: a process the run left could write during the next one.
            stop(process)


# ----------------------------------------------------------------- JUnit and node ids


def last_line(log: Path) -> str:
    lines = [
        line
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    return lines[-1].strip() if lines else "no output"


def node_id(case: ET.Element) -> str:
    """The node id of a `testcase` element. Measured on pytest 9.1.1 with `-o junit_family=xunit1`:
    `file` is the test file relative to the rootdir, `classname` is that path's dotted module name
    followed by any class chain, and `name` is the test with its `[id]`. A collection failure has
    no class and its `name` is the dotted module."""
    name = case.get("name", "")
    classname = case.get("classname", "")
    file = (case.get("file") or "").replace(os.sep, "/")
    if not file:
        return f"{classname}.{name}" if classname else name
    module = file.removesuffix(".py").replace("/", ".")
    classes = classname.removeprefix(module).strip(".")
    return "::".join([file, *([classes.replace(".", "::")] if classes else []), name])


def failure_text(item: ET.Element) -> str:
    """What a `failure` element says: its `message` attribute and the lines of its text that start
    with "E " (pytest's error lines). The rest of the text quotes the test's own source."""
    marked = [line for line in (item.text or "").splitlines() if line.startswith("E ")]
    return "\n".join([item.get("message") or "", *marked])


def first_message(item: ET.Element) -> str:
    """What a person needs of a `failure` element: the first line of its message and, where that does not say
    it, what was compared, or else the two lines behind the first (`pytest.raises` with `match` says there
    what came). pytest 9.2 cuts a long message, so pytest's own lines ("E ...") are looked at too."""
    first, *rest = (line.strip() for line in (item.get("message") or "").split("\n"))
    marked = [
        line[1:].strip()
        for line in (item.text or "").splitlines()
        if line.startswith("E ")
    ]
    more = [line for line in (*rest, *marked[1:]) if line.startswith("assert ")][-1:]
    if not more and "assert " not in first:
        more = [line for line in rest if line][:2]
    return " / ".join(
        line[:SHOWN_OF_A_LINE] + "..." * (len(line) > SHOWN_OF_A_LINE)
        for line in (first, *more)
    )


def read_junit(path: Path) -> Junit | None:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    cases: list[Case] = []
    collection_failed = False
    for element in root.iter("testcase"):
        failures = element.findall("failure")
        errors = element.findall("error")
        collection = any(error.get("message") == COLLECTION_FAILURE for error in errors)
        collection_failed = collection_failed or collection
        text = "\n".join(failure_text(item) for item in failures)
        # A collection failure names its module: its file is the id, not a test's.
        node = (element.get("file") if collection else None) or node_id(element)
        skipped = bool(element.findall("skipped"))
        # A test with parts (`subTest`, `subtests`) has a failure for each: it asserted where one of them did.
        at = [
            item
            for item in failures
            if (item.get("message") or "").startswith(ASSERTIONS)
        ]
        told = first_message((at or failures)[0]) if failures else ""
        cases.append(
            Case(node, bool(failures), bool(errors), text, skipped, bool(at), told)
        )
    return Junit(tuple(cases), collection_failed)


def selects(entry: str, node: str) -> bool:
    """Whether a given test id covers a node id: the same id, or a file, class, folder or
    parametrized test that holds it."""
    base = entry.rstrip("/")
    return node == base or node.startswith((f"{base}::", f"{base}[", f"{base}/"))


def selected(entries: Sequence[str], nodes: Sequence[str]) -> list[str]:
    return [node for node in nodes if any(selects(entry, node) for entry in entries)]


def judge(
    run: Run, baseline_tests: int, passed: frozenset[str], limit: float
) -> Verdict:
    """Classify one run by the spec's table; the exit code alone never decides. Only a test that
    `passed` in the baseline can kill: one that was skipped there, or was not there, may fail for
    a reason of its own once the mutant turns it on."""
    if run.code is None:
        return Verdict(UNUSABLE, f"timed out after {limit:g} s")
    junit = run.junit
    if junit is None:
        return Verdict(
            UNUSABLE,
            f"no readable JUnit report (pytest exit code {run.code}): {run.last_line}",
        )
    failed = tuple(case.node for case in junit.cases if case.failed)
    if junit.collection_failed and not failed:
        return Verdict(UNUSABLE, "collection error")
    if run.code in PYTEST_STOP_CODES:
        return Verdict(UNUSABLE, f"pytest exit code {run.code}: {run.last_line}")
    if len(junit.cases) < baseline_tests:
        return Verdict(
            UNUSABLE,
            f"run stopped early ({len(junit.cases)} of {baseline_tests} tests)",
        )
    if run.code == 0:
        return Verdict(SURVIVED, SURVIVED)
    if run.code == 1 and failed:
        killers = tuple(node for node in failed if node in passed)
        if not killers:
            return Verdict(UNUSABLE, f"{NOT_GREEN}: {', '.join(failed)}")
        return Verdict(KILLED, f"killed by {', '.join(killers)}", killers)
    if run.code == 1:
        return Verdict(UNUSABLE, "errors, not failures")
    return Verdict(UNUSABLE, f"pytest exit code {run.code}: {run.last_line}")


# ----------------------------------------------------------------------------- the work


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(root: Path) -> dict[str, str]:
    """A folder and every path under it with its mode and what it holds: a file's digest, a link's target."""
    found = {".": f"{root.lstat().st_mode:o}"}
    for folder, names, files in os.walk(root):
        for path in (Path(folder, name) for name in (*names, *files)):
            mode, held = path.lstat().st_mode, ""
            if stat.S_ISLNK(mode):
                held = os.readlink(path)
            elif stat.S_ISREG(mode):
                held = digest(path)
            found[path.relative_to(root).as_posix()] = f"{mode:o} {held}"
    return found


def same_place(path: Path, other: Path) -> bool:
    """Whether two paths name one file or folder, as written or by the disk's own identity: a disk
    that ignores letter case opens `PROJECT` as `project`."""
    return path == other or (path.exists() and other.exists() and path.samefile(other))


def inside(path: Path, folder: Path) -> bool:
    return any(same_place(item, folder) for item in (path, *path.parents))


def walk_files(project: Path) -> list[str]:
    """Every file of the project less the folders no copy needs, when git cannot list them."""
    found: list[str] = []
    for folder, names, files in os.walk(project):
        names[:] = [name for name in names if name not in SKIPPED_FOLDERS]
        found += [
            (Path(folder) / name).relative_to(project).as_posix() for name in files
        ]
    return found


def project_names(project: Path) -> list[str]:
    """The project's files as a copy takes them (git's list, else the walk), relative and sorted."""
    names = git_files(project)
    listed = walk_files(project) if names is None else names
    return sorted(
        PurePosixPath(name).as_posix() for name in listed if (project / name).is_file()
    )


def claim_work(given: str | None, project: Path) -> tuple[Path, bool]:
    """The work folder, locked for this run, and whether the runner made it as a temporary one."""
    temporary = given is None
    if given is None:
        if inside(Path(tempfile.gettempdir()).resolve(), project):
            raise Refusal("the temporary folder lies inside the project; pass --work")
        work = Path(tempfile.mkdtemp(prefix="mutant-run-")).resolve()
    else:
        work = Path(given).resolve()
        if inside(work, project):
            raise Refusal(f"--work {work} lies inside the project")
        if work.exists() and not work.is_dir():
            raise Refusal(f"--work {work} is not a folder")
        if (work / LOCK).exists():
            raise Refusal(lock_message(work))
        if work.exists() and any(work.iterdir()) and not (work / MANIFEST).is_file():
            raise Refusal(
                f"--work {work} holds files that are not a runner's work folder (no {MANIFEST})"
            )
        work.mkdir(parents=True, exist_ok=True)
    try:
        with (work / LOCK).open("x", encoding="utf-8") as handle:
            handle.write(f"{os.getpid()}\n")
    except FileExistsError as exc:
        raise Refusal(lock_message(work)) from exc
    return work, temporary


def lock_message(work: Path) -> str:
    pid = (work / LOCK).read_text(encoding="utf-8").strip()
    return f"work folder {work} is locked by pid {pid}; remove {LOCK} when that run is gone"


# --------------------------------------------------------------------------- the runner


class Runner:
    def __init__(
        self,
        defs: Definitions,
        defs_path: Path,
        work: Path,
        limit: float,
        lines: list[str],
    ) -> None:
        self.defs = defs
        self.defs_path = defs_path
        self.work = work
        self.limit = limit
        self.copy = work / "copy"
        self.pristine = work / "pristine"
        self.manifest: dict[str, str] = {}
        self.python: list[str] = []
        self.env: dict[str, str] = {}
        self.baseline_ids: list[str] = []
        self.skipped_ids: frozenset[str] = frozenset()
        self.project_key = ""
        self.counts = {KILLED: 0, SURVIVED: 0, UNUSABLE: 0, GREEN: 0, RED: 0}
        self.fired: set[str] = set()
        self.kept: frozenset[str] = frozenset()
        self.state: dict[str, str] = {}
        self.seconds = 0.0  # what the last run took
        self.versions: dict[str, bytes] = {}  # the old file of each `commit`
        self.lines = lines

    def say(self, line: str) -> None:
        print(harmless(line), flush=True)
        self.lines.append(line)

    def refuse(self, who: str, name: str, problem: str) -> Refusal:
        return blame(self.defs_path, who, name, problem)

    def prepare(self, project: Path) -> None:
        """Step 2: the copy and its pristine snapshot, or the check of a work folder that exists."""
        record = self.work / MANIFEST
        self.project_key = str(project)
        if record.is_file():
            recorded = cast(
                "dict[str, object]", json.loads(record.read_text(encoding="utf-8"))
            )
            self.manifest = cast("dict[str, str]", recorded["files"])
            self.require_same_project(project, recorded.get("project"))
            # What an earlier session's interpreter set-up made, which `clean` must not remove.
            self.kept = frozenset(cast("list[str]", recorded.get("kept", [])))
        else:
            for name in project_names(project):
                for target in (self.copy, self.pristine):
                    (target / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(project / name, target / name)
                self.manifest[name] = digest(self.copy / name)
            self.write_manifest()
        self.clean()
        self.restore()
        for mutant in self.defs.mutants:
            if mutant.file not in self.manifest:
                problem = f"{mutant.file} is not in the copy"
                raise self.refuse(f"mutant {mutant.id}", "file", problem)
            if mutant.commit is not None:
                self.take_old_version(project, mutant, mutant.commit)
        for root in self.defs.import_roots:
            if not (self.copy / root).is_dir():
                raise self.refuse("[run]", "import_roots", f"{root} is no folder")

    def take_old_version(self, project: Path, mutant: Mutant, commit: str) -> None:
        """One that says the same as today's file is refused: nothing would be put back, and green tests
        would read as tests that do not notice the bug."""
        who = f"mutant {mutant.id}"
        try:
            found, held = from_history(project, commit, mutant.file)
        except Refusal as exc:
            raise self.refuse(who, "commit", str(exc)) from None
        today = (self.pristine / mutant.file).read_bytes()
        if held.replace(b"\r\n", b"\n") == today.replace(b"\r\n", b"\n"):
            problem = (
                f"{mutant.file} is the same in commit {found[:12]}, so nothing would be put back; name the "
                "commit before the change (HEAD while the change is not committed, HEAD~1 right after)"
            )
            raise self.refuse(who, "commit", problem)
        self.versions[mutant.id] = held
        self.say(f"old version {mutant.id}: {mutant.file} as in commit {found[:12]}")

    def write_manifest(self) -> None:
        """The work folder's record: the project, each file's digest, and the paths the test
        interpreter's own set-up made in the copy (`kept`)."""
        record = {
            "project": self.project_key,
            "files": self.manifest,
            "kept": sorted(self.kept),
        }
        (self.work / MANIFEST).write_text(
            json.dumps(record, indent=2), encoding="utf-8"
        )

    def require_same_project(self, project: Path, recorded: object) -> None:
        """A reused work folder keeps its snapshot, so the project must still be what it was copied
        from: the same folder, with the same files, each with the same digest."""
        if recorded != str(project):
            was = recorded if isinstance(recorded, str) else "an unknown project"
            raise Refusal(
                f"work folder {self.work} was made from {was}, not from {project}; use a new --work folder"
            )
        current = {name: digest(project / name) for name in project_names(project)}
        differing = sorted(
            name
            for name in current.keys() | self.manifest.keys()
            if current.get(name) != self.manifest.get(name)
        )
        if differing:
            shown = ", ".join(differing[:NAMED_PATHS])
            more = len(differing) - NAMED_PATHS
            raise Refusal(
                f"work folder {self.work}: the project changed since the copy was made "
                f"({len(differing)} paths differ: {shown}{f', and {more} more' if more > 0 else ''}); "
                "use a new --work folder"
            )

    def strays(self) -> list[str]:
        """The files of the copy that the manifest does not list."""
        found: list[str] = []
        for folder, names, files in os.walk(self.copy):
            here = Path(folder)
            linked = [name for name in names if (here / name).is_symlink()]
            for name in [*files, *linked]:
                relative = (here / name).relative_to(self.copy).as_posix()
                if relative not in self.manifest:
                    found.append(relative)
        return sorted(found)

    def clean(self) -> None:
        """Remove the files that an earlier run left in the copy, and the folders that leaves empty.
        The manifest's files and what the interpreter's set-up made (`kept`, its `.venv` too) stay."""
        # A run deletes and writes in these folders by name, so none of them may be a link a test left.
        # One at a file's own name there is unlinked before the run (`open_new`, `execute`).
        own = [self.work / name for name in ("junit", "logs", "bt")]
        for folder in (self.copy, *own):
            if folder.resolve() != folder:
                raise Refusal(f"{folder} became a link; use a new --work folder")
        for relative in self.strays():
            if relative not in self.kept:
                (self.copy / relative).unlink()
                self.say(f"removed: {relative}")
        folders: list[Path] = []
        for folder, names, _ in os.walk(self.copy):
            here = Path(folder)
            folders += [here / name for name in names if not (here / name).is_symlink()]
        for folder in sorted(folders, key=lambda item: len(item.parts), reverse=True):
            if not any(folder.iterdir()):
                folder.rmdir()

    def restore(self) -> None:
        """Put back, from the pristine snapshot, every file whose digest differs from the manifest."""
        for name, expected in sorted(self.manifest.items()):
            target = self.copy / name
            real = target.is_file() and not target.is_symlink()
            if real and digest(target) == expected:
                continue
            source = self.pristine / name
            if digest(source) != expected:
                raise RuntimeError(f"the snapshot of {name} differs from {MANIFEST}")
            if self.put_back(name):
                self.say(f"restored: {name}")

    def put_back(self, name: str) -> bool:
        """Write one file of the copy anew from the snapshot, never through a link a test left: a link in
        its place is unlinked, and nothing is written when its folder leads out of the copy."""
        target = self.copy / name
        if not target.parent.resolve().is_relative_to(self.copy):
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        shutil.copy2(self.pristine / name, target)
        return True

    def settle(self) -> str:
        """Before each run: put the copy back, then name what still differs from `state`, the whole
        copy as the first call, before the baseline, found it. No run follows a name."""
        self.clean()
        self.restore()
        now = tree(self.copy)
        self.state = self.state or now
        changed = sorted({name for name, _ in now.items() ^ self.state.items()})
        return ", ".join(changed[:NAMED_PATHS])

    def choose_interpreter(self, given: str | None) -> None:
        """Step 3: `--python`, else the copy's own environment from uv, else a refusal."""
        if given is not None:
            if "/" in given or os.sep in given:
                # Absolute, never resolved: a virtual environment's python is a link, and
                # resolving it would run the base interpreter, which lacks the environment.
                self.python = [str(Path(given).absolute())]
            else:
                try:
                    self.python = [find_program(given)]
                except FileNotFoundError as exc:
                    raise Refusal(f"--python {given}: not found in PATH") from exc
        elif (self.copy / "uv.lock").is_file() and (
            found := uv_python(self.copy, self.limit)
        ):
            # Compared as written: a link into a virtual environment must not be resolved.
            if not inside(
                Path(os.path.abspath(found)), Path(os.path.abspath(self.copy))
            ):
                raise Refusal(
                    f"uv printed the test interpreter {found}, which lies outside the copy {self.copy}; pass --python"
                )
            self.python = [found]
        else:
            raise Refusal(
                "no test interpreter: pass --python <interpreter> (the copy has no uv.lock, or uv is missing or failed)"
            )
        self.env = {
            name: value
            for name, value in os.environ.items()
            if name != "PYTEST_ADDOPTS"
        }
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"
        roots = [str(self.copy / root) for root in self.defs.import_roots]
        inherited = self.env.get("PYTHONPATH")
        if roots or inherited:
            self.env["PYTHONPATH"] = os.pathsep.join(
                [*roots, *([inherited] if inherited else [])]
            )
        # What the interpreter's own set-up put in the copy is not a run's leftover: it is kept,
        # with what an earlier session's set-up made, and recorded for a later session.
        self.kept = self.kept | frozenset(self.strays())
        self.write_manifest()

    def provenance(self, module: str) -> bool:
        """Step 4: the module the tests import must come from inside the copy."""
        log = self.work / "logs" / "provenance.txt"
        command = [*self.python, "-B", "-c", PROVENANCE_CODE, module]
        code = run_command(command, self.copy, self.env, self.limit, log)
        where = last_line(log)
        if code != 0:
            self.say(f"provenance: {module} could not be imported: {where}")
            return False
        is_inside = inside(Path(where).resolve(), self.copy.resolve())
        self.say(
            f"provenance: {module} imported from {where}"
            + ("" if is_inside else ", outside the copy")
        )
        return is_inside

    def execute(self, label: str, tests: Sequence[str]) -> Run:
        """One pytest run in the copy, with a line of the report. A stale JUnit file is removed first."""
        junit_file = self.work / "junit" / f"{label}.xml"
        junit_file.parent.mkdir(parents=True, exist_ok=True)
        junit_file.unlink(missing_ok=True)
        basetemp = self.work / "bt" / label
        basetemp.parent.mkdir(parents=True, exist_ok=True)
        command = [
            *self.python,
            *PYTEST_FLAGS,
            f"--junitxml={junit_file}",
            f"--basetemp={basetemp}",
            f"--rootdir={self.copy}",
            f"--confcutdir={self.copy}",
            *tests,
        ]
        log = self.work / "logs" / f"{label}.txt"
        started = time.monotonic()
        code = run_command(command, self.copy, self.env, self.limit, log)
        self.seconds = time.monotonic() - started
        junit = None if code is None else read_junit(junit_file)
        run = Run(code, junit, last_line(log))
        tests_run = len(junit.cases) if junit else 0
        shown = TIMED_OUT_CODE if code is None else code
        self.say(
            f"run {label}: exit {shown}, {tests_run} tests, {self.seconds:.2f} s: {shlex.join(command)}"
        )
        return run

    def baseline(self) -> bool:
        """Step 5: the named tests, unchanged, must all pass and be at least one."""
        self.settle()
        run = self.execute(BASELINE, self.defs.tests)
        junit = run.junit
        if run.code is None:
            self.say(f"baseline: unusable: timed out after {self.limit:g} s")
        elif junit is None:
            self.say(
                f"baseline: unusable: no readable JUnit report (pytest exit code {run.code}): {run.last_line}"
            )
        elif bad := [case.node for case in junit.cases if case.failed or case.errored]:
            self.say(f"baseline: red: {', '.join(bad)}")
        elif not junit.cases or run.code in NO_TEST_CODES:
            self.say(f"baseline: collected no test (pytest exit code {run.code})")
        elif run.code != 0:
            self.say(
                f"baseline: unusable: pytest exit code {run.code}: {run.last_line}"
            )
        else:
            self.baseline_ids = [case.node for case in junit.cases]
            self.skipped_ids = frozenset(
                case.node for case in junit.cases if case.skipped
            )
            self.say(f"baseline: green ({len(junit.cases)} tests)")
            return True
        return False

    def check_selections(self) -> None:
        """Every tests, expect_tests and new_tests entry must select a test the baseline ran."""
        for entry in self.defs.tests:
            if not selected([entry], self.baseline_ids):
                problem = f"{entry} {NO_SELECTION}"
                raise self.refuse("[run]", "tests", problem)
        for mutant in self.defs.mutants:
            for entry in mutant.expect_tests:
                if not selected([entry], self.baseline_ids):
                    problem = f"{entry} {NO_SELECTION}"
                    raise self.refuse(f"mutant {mutant.id}", "expect_tests", problem)
        for entry in self.defs.new_tests:
            if not selected([entry], self.baseline_ids):
                problem = f"{entry} {NO_SELECTION}"
                raise self.refuse("[run]", "new_tests", problem)

    def judged(self, run: Run) -> Verdict:
        passed = frozenset(self.baseline_ids) - self.skipped_ids
        return judge(run, len(self.baseline_ids), passed, self.limit)

    def play(self, mutant: Mutant) -> tuple[Verdict, Run | None]:
        """Step 6 and 7 for one mutant: its old text must occur as declared, then it is applied,
        the named tests run, and the file is put back from the snapshot and checked."""
        if changed := self.settle():
            return Verdict(UNUSABLE, f"unusable: the copy changed: {changed}"), None
        path = self.copy / mutant.file
        planted = self.versions.get(mutant.id)
        if planted is None:
            text = path.read_bytes().decode("utf-8")
            found = text.count(mutant.old)
            if found != mutant.count:
                return Verdict(
                    UNUSABLE,
                    f"unusable: old text found {found} times, expected {mutant.count}",
                ), None
            planted = text.replace(mutant.old, mutant.new).encode("utf-8")
        # A new file first: a hard link a test left would carry the mutant out of the copy.
        if not self.put_back(mutant.file):
            return Verdict(UNUSABLE, "unusable: its folder leads out of the copy"), None
        path.write_bytes(planted)
        try:
            command = [
                *self.python,
                "-B",
                "-I",  # no file of the copy may stand in for `json`
                "-c",
                BROKEN_CODE,
                str(self.pristine / mutant.file),
                str(path),
            ]
            log = self.work / "logs" / f"{mutant.id}.compile.txt"
            broken = (
                path.suffix in PARSED
                and run_command(command, self.copy, self.env, self.limit, log) != 0
            )
            run = self.execute(mutant.id, self.defs.tests)
        finally:
            self.put_back(mutant.file)  # `settle` checks it before the next run
        verdict = self.judged(run)
        if broken and verdict.kind != UNUSABLE:
            verdict = Verdict(UNUSABLE, last_line(log))
        if verdict.kind == UNUSABLE:
            verdict = Verdict(UNUSABLE, f"unusable: {verdict.text}")
        return verdict, run

    def plant(self) -> bool:
        """Step 6: the plant must fail every test of the baseline that ran (or its expect_tests)."""
        mutant = next(item for item in self.defs.mutants if item.plant)
        verdict, _ = self.play(mutant)
        required = (
            selected(mutant.expect_tests, self.baseline_ids)
            if mutant.expect_tests
            else self.baseline_ids
        )
        # A skipped test cannot fail under any mutant, so the plant is not asked to fail it.
        missed = [
            node
            for node in required
            if node not in verdict.failed and node not in self.skipped_ids
        ]
        if missed and verdict.kind != UNUSABLE:
            self.say(f"plant {mutant.id}: not killed by {', '.join(missed)}")
        else:
            self.say(f"plant {mutant.id}: {verdict.text}")
        return verdict.kind == KILLED and not missed

    def judge_old_file(self, mutant: Mutant, failed: Sequence[Case]) -> Verdict:
        """The verdict on a file from a commit under which these tests failed. One counts where it failed at
        an assertion: an old file often lacks a name that today's tests use, and a test that trips over it
        says nothing of the bug. Nothing counts when an older test fails as well: the file passed it in its
        time, so it does not fit today's code. No program can tell either from a crash that was the bug, so
        the lines behind the verdict show the first message."""

        def names(cases: Sequence[Case]) -> str:
            return ", ".join(dict.fromkeys(case.node for case in cases))

        at = [case for case in failed if case.asserted]
        killers = tuple(dict.fromkeys(case.node for case in at))
        off = [case for case in failed if case.node not in killers]
        new = selected(self.defs.new_tests, self.baseline_ids)
        older = [case for case in failed if new and case.node not in new]
        expected = selected(mutant.expect_tests, self.baseline_ids)
        proof = at and not older and all(node in killers for node in expected)
        told = (at if proof else older or off or failed)[0].told
        notes = [f"first message under {mutant.id}: {told}"]
        if off:
            said = f"not counted under {mutant.id}, failed at no assertion"
            notes.append(f"{said}: {names(off)}")
        if older:
            said = (
                f"older tests fail under {mutant.id} too, so the old file does not fit today's code, "
                "or the fix changed these tests or made them green"
            )
            notes.append(f"{said}: {names(older)}")
        if proof:
            return Verdict(KILLED, f"killed by {names(at)}", killers, tuple(notes))
        return Verdict(WEAK, f"{WEAK} (failed: {names(failed)})", (), tuple(notes))

    def other(self, mutant: Mutant) -> None:
        """Step 7: one mutant that is not the plant."""
        verdict, run = self.play(mutant)
        expected = selected(mutant.expect_tests, self.baseline_ids)
        cases = run.junit.cases if run is not None and run.junit is not None else ()
        failed = [case for case in cases if case.node in verdict.failed]
        if failed and mutant.commit is not None and mutant.expect_message is None:
            verdict = self.judge_old_file(mutant, failed)
        elif failed:
            reasoned = [
                case for case in failed if not expected or case.node in expected
            ]
            for_reason = all(node in verdict.failed for node in expected) and (
                mutant.expect_message is None
                or any(mutant.expect_message in case.text for case in reasoned)
            )
            if not for_reason:
                verdict = Verdict(
                    WEAK,
                    f"{WEAK} (failed: {', '.join(verdict.failed)})",
                    verdict.failed,
                )
            if mutant.commit is not None:
                # The person's words decided, and whoever reads the report has to see on what.
                words = mutant.expect_message or ""
                hit = next((case for case in reasoned if words in case.text), failed[0])
                note = f"first message under {mutant.id}: {hit.told}"
                verdict = replace(verdict, notes=(note,))
        if verdict.kind in (KILLED, WEAK):
            self.fired.update(verdict.failed)
        self.counts[SURVIVED if verdict.kind == WEAK else verdict.kind] += 1
        self.say(f"mutant {mutant.id}: {verdict.text}")
        for note in verdict.notes:
            self.say(note)

    def must_stay_green(self, mutant: Mutant) -> None:
        """Step 7 for a version that is right too. A test that fails on it depends on how the code is
        written: no fault was noticed and none was missed, so it is neither a kill nor a survivor."""
        verdict, _ = self.play(mutant)
        kind, said = UNUSABLE, verdict.text
        if verdict.kind == SURVIVED:
            kind = said = GREEN
        elif verdict.kind == KILLED:
            kind = RED
            said = (
                "red, so a test depends on how the code is written, or this version is not harmless: "
                f"{', '.join(verdict.failed)}"
            )
        self.counts[kind] += 1
        self.say(f"harmless {mutant.id}: {said}")

    def measure(self) -> int:
        """Steps 4 to 8, after the copy and the interpreter are settled."""
        if self.defs.probe_module is not None and not self.provenance(
            self.defs.probe_module
        ):
            return self.finish(EXIT_NOT_MEASURED)
        if not self.baseline():
            return self.finish(EXIT_NOT_MEASURED)
        self.check_selections()
        runs = len(self.defs.mutants) + 1  # each mutant, then the unchanged tests again
        self.say(f"to come: {runs} runs, about {about(runs * self.seconds)} in all")
        if not self.plant():
            return self.finish(EXIT_NOT_MEASURED)
        for mutant in self.defs.mutants:
            if mutant.harmless:
                self.must_stay_green(mutant)
            elif not mutant.plant:
                self.other(mutant)
        # The unchanged tests once more, judged as a mutant that changes nothing: it must survive.
        changed = self.settle()
        last = (
            None if changed else self.judged(self.execute("closing", self.defs.tests))
        )
        if last is None or last.kind != SURVIVED:
            why = last.text if last else f"the copy changed: {changed}"
            self.say(f"closing: not green again, so no kill above stands: {why}")
            self.counts[UNUSABLE] += self.counts[KILLED]
            self.counts[KILLED] = 0
            return self.finish(EXIT_NOT_MEASURED)
        new = selected(self.defs.new_tests, self.baseline_ids)
        unfired = [node for node in new if node not in self.fired]
        if unfired:
            self.say(f"new tests no mutant failed: {', '.join(unfired)}")
        if self.counts[UNUSABLE]:
            return self.finish(EXIT_NOT_MEASURED)
        found = self.counts[SURVIVED] + self.counts[RED]
        return self.finish(EXIT_SURVIVOR if found else EXIT_MEASURED_OK)

    def finish(self, code: int) -> int:
        counts = self.counts
        right = sum(mutant.harmless for mutant in self.defs.mutants)
        green = f"{counts[GREEN]} of {right} harmless green, " if right else ""
        self.say(
            f"summary: {counts[KILLED]} killed, {counts[SURVIVED]} survived, {counts[UNUSABLE]} unusable, {green}exit {code}"
        )
        return code


def is_report(path: Path) -> bool:
    """Whether a path is an empty file or a report of this script: all that `--json` may replace."""
    with contextlib.suppress(ValueError, AttributeError):
        held = path.read_bytes() if path.is_file() else b"0"
        return not held or json.loads(held).keys() == {"exit", "lines", "error"}
    return False


def accept_json(given: str | None, project: str, defs: str | None) -> Path | None:
    """The `--json` path, once it is accepted: outside the project and not the definitions file,
    and with no file left at it from an earlier run, so that a run that ends early never leaves
    that run's exit code behind."""
    if given is None:
        return None
    if not given:
        raise Refusal("--json: the file name is empty")
    path = Path(given).resolve()
    if inside(path, Path(project).resolve()):
        raise Refusal(f"--json {path} lies inside the project")
    if defs is not None and same_place(path, Path(defs).resolve()):
        raise Refusal(f"--json {path} is the definitions file")
    if path.exists() and not is_report(path):
        raise Refusal(f"--json {path} exists and is not an earlier report")
    path.unlink(missing_ok=True)
    return path


def run(args: argparse.Namespace, lines: list[str]) -> int:
    defs_path = Path(args.defs)
    defs = load_definitions(defs_path)
    project = Path(args.project).resolve()
    if not project.is_dir():
        raise Refusal(f"--project {project} is not a folder")
    limit = cast("float", args.timeout)
    if not limit > 0:  # `nan` too
        raise Refusal("--timeout must be above 0")
    work, temporary = claim_work(args.work, project)
    try:
        runner = Runner(defs, defs_path, work, limit, lines)
        runner.prepare(project)
        runner.choose_interpreter(args.python)
        gone = " (removed at the end)" if temporary and not args.keep else ""
        runner.say(f"logs: {work / 'logs'}{gone}")
        runner.say(f"judged: {state_of(project)}")
        code = runner.measure()
        if temporary and args.keep:
            print(f"work folder kept: {harmless(str(work))}", flush=True)
        return code
    finally:
        # A test may leave a link in the work folder's place: that lock is not this run's.
        if work.resolve() == work:
            (work / LOCK).unlink(missing_ok=True)
        if temporary and not args.keep:
            shutil.rmtree(work, ignore_errors=True)


def stop_run(signum: int, frame: FrameType | None) -> NoReturn:
    """A SIGTERM, SIGHUP or Ctrl-C ends the run so that every `finally` block runs. From this first
    signal on all three are ignored, so that a second one cannot cut the clean-up short (a child
    left running, a mutated copy): a Ctrl-C while the runner cleans up does nothing."""
    del frame
    for name in STOP_SIGNALS:
        signal.signal(getattr(signal, name), signal.SIG_IGN)
    raise SystemExit(SIGNAL_EXIT_BASE + signum)


class Parser(argparse.ArgumentParser):
    """An argument parser whose refusals take the runner's own path: one `error:` line, exit 2."""

    def error(self, message: str) -> NoReturn:
        raise Refusal(message)


def early_options(given: Sequence[str]) -> argparse.Namespace:
    """The options that decide where `--json` may go, read before the rest so that a refusal of
    any other argument can still be written to that file. An option with no value is left to the
    full parser, which refuses it; here `--project` then reads as its default."""
    early = Parser(add_help=False, allow_abbrev=False)
    early.add_argument("--defs", nargs="?")
    early.add_argument("--project", nargs="?", default=".", const=".")
    early.add_argument("--json", nargs="?")
    return early.parse_known_args(list(given))[0]


def full_options(given: Sequence[str]) -> argparse.Namespace:
    parser = Parser(
        prog="mutant_run.py",
        usage=USAGE,
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("--defs", required=True, help="the definitions file (TOML)")
    parser.add_argument(
        "--project", default=".", help="the project to copy; default the current folder"
    )
    parser.add_argument("--python", help="the interpreter that runs pytest in the copy")
    parser.add_argument("--work", help="a work folder that is never removed")
    parser.add_argument(
        "--keep", action="store_true", help="keep a temporary work folder"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_LIMIT_SECONDS,
        help="seconds each pytest run may take",
    )
    parser.add_argument("--json", help="write the report as JSON, outside the project")
    return parser.parse_args(list(given))


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    # A test's message can hold any letter, and `python -E` passes over PYTHONUTF8.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8", errors="replace")
    if sys.platform != "win32":
        for name in STOP_SIGNALS:
            signal.signal(getattr(signal, name), stop_run)
    lines: list[str] = []
    json_path: Path | None = None
    error: str | None = None
    code = EXIT_NOT_MEASURED
    try:
        early = early_options(given)
        json_path = accept_json(
            cast("str | None", early.json),
            cast("str", early.project),
            cast("str | None", early.defs),
        )
        code = run(full_options(given), lines)
    except Refusal as exc:
        error = f"error: {exc}"
    except (KeyboardInterrupt, SystemExit) as exc:
        if isinstance(exc, SystemExit) and exc.code in (0, None):
            # `--help`: argparse printed the help and exits. Nothing was measured, so no file says 0.
            code, json_path = EXIT_MEASURED_OK, None
        else:
            error = "error: interrupted"
    except Exception:
        said = traceback.format_exc().strip().splitlines()[-1]
        error = f"error: unexpected {said}"
    if error is not None:
        print(harmless(error), file=sys.stderr, flush=True)
        code = EXIT_NOT_MEASURED
    if json_path is not None:
        report = {"exit": code, "lines": lines, "error": error}
        try:
            with open_new(json_path) as sink:
                sink.write((json.dumps(report, indent=2) + "\n").encode("utf-8"))
        except OSError as exc:
            print(
                f"error: --json {harmless(str(json_path))} cannot be written ({exc.strerror})",
                file=sys.stderr,
            )
            code = EXIT_NOT_MEASURED
    return code


if __name__ == "__main__":
    sys.exit(main())
