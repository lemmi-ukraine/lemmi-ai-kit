"""Every reader of the learnings store gives the same count on one store, and the store is published.

The store is the legacy buffer `.ai/learnings.md` when present, then every top-level `*.md` of
`.ai/learnings/` except `README.md`, that exact name, sorted by path; an entry is a `### [` heading
outside a fenced block. Each reader keeps its own enumerator, because the hooks and the skill
scripts run outside the package: `lint learnings --list-entries`, `buffer_table.py`, the
`entries scanned` line of `drain_audit.py` on a snapshot made by the commands its docstring prints,
the drain gate's per-file count, the drain nudge's drain line, and the number of entries
`usage lessons` records into a fresh ledger. Two more readers count one task's part of the store
or look titles up in it: `close_state.py`'s lessons note and the hand-off lint's `Lessons:` check.
Each copy of the enumerator can drift from the others, so this module holds them to one count:
the testing model's "two copies of one fact" (the spec's R-01).

WHAT KEEPS IT HONEST. Every expected value comes from the fixture's construction (S10 of the spec's
test cases, built by `test_lint_learnings_store`, and the shapes added here), never from a reader's
output. Each fixture's count is positive but one, and each wrong enumeration gives a count no other
gives: the legacy buffer alone 3, the folder alone 7, `notes.txt` as well 11, the README as well
12, each of the three S10-shapes one more, `UPPER.MD` as well 11. The fixture that counts 0, a
file standing at `.ai` itself, is judged by what each reader says beside its count: the parts it
names as unreadable.

THE SHAPES THE COORDINATOR RULED ON (2026-12-14). A hidden top-level `.x.md` and a lower-case
`readme.md` are store files for every reader, because only the exact name `README.md` is left out.
The `readme.md` fixture holds no `README.md`: a file system that ignores letter case keeps one of
the two names, so the fixture writes the one it tests.

RULING A (2026-12-14). A file standing at `.ai` itself is a store that cannot be read, for every
reader, as G-3 says as written: "cannot be read" means an `OSError`, and a file at `.ai` makes
reading `.ai/learnings.md` and listing `.ai/learnings/` raise `NotADirectoryError` (on POSIX). It
reverses the earlier ruling, taken from the close-state task's fix, that such a file held no store
and counted 0. Each reader says so in its own form: the lint, the inventory and `buffer_table.py`
name both parts and exit 2; the gate denies the Write over the legacy buffer as a file it cannot
count; `usage lessons` counts 2 unreadable sources; the nudge's counter gives its could-not-count
answer, naming the buffer; `close_state.py` says the lesson count is unknown, naming the buffer.
Two readers cannot reach the store there, and neither gives a count that passes: the nudge stays
off, since its switch, `.ai/drain-nudge-hook.json`, cannot stand under a file; `drain_audit.py`
reads a snapshot exported from the commit, in which a file at `.ai` holds no path to export, and
refuses the empty snapshot with exit 2. A project with no `.ai` at all is still no store.

RULING B (2026-12-14). The drain gate matches a store file's `.md` suffix in any letter case, on
purpose: a guard may cover more than the counters count, and a case-insensitive file system
resolves another case to a store file. So a top-level `UPPER.MD` holding one entry is guarded by
the gate, which denies an empty Write over it as a removal of that entry, and left out by every
counter, each of which reads the spec's `*.md` as the exact suffix `.md`. That pair is an
expectation of the construction, not a disagreement.

No pair of fixture and reader is marked as an expected failure: a reader that disagrees with the
construction fails the run, and its own task fixes it.

The scripts run as copies, as subprocesses, from their own working directory: `drain_audit.py`
finds its project from its own file, and an import from the plugin tree would write bytecode into
the payload. The hooks run in place under `python -B`, as their own tests run them.
"""

import ast
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pytest
from test_lint_learnings_store import (
    commit_all,
    s10_shapes_texts,
    s10_texts,
    s10_titles,
    write_files,
)
from test_publication_hygiene import (
    _forbidden_pattern_violations,  # pyright: ignore[reportPrivateUsage]
    _tracked_text_files,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit import checks, scaffold
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import load_manifest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CORE = _REPO_ROOT / "plugins" / "core"
_GATE = _CORE / "hooks" / "gate_learnings_drain.py"
_NUDGE = _CORE / "hooks" / "nudge_learnings_drain.py"
_CONSOLIDATOR_SCRIPTS = _CORE / "skills" / "learning-consolidator" / "scripts"
_BUFFER_TABLE = _CONSOLIDATOR_SCRIPTS / "buffer_table.py"
_DRAIN_AUDIT = _CONSOLIDATOR_SCRIPTS / "drain_audit.py"
_CLOSE_STATE = _CORE / "skills" / "post-task-review" / "scripts" / "close_state.py"

_TIMEOUT_SECONDS = 120

_DAY = "2026-12-01"
_LEGACY = ".ai/learnings.md"
_STORE = ".ai/learnings"
_ALPHA = f"{_STORE}/alpha-task.md"
_PART = f"{_STORE}/alpha-task--2.md"
_BETA = f"{_STORE}/2026-12-01-beta-topic.md"
_EXTRA = f"{_STORE}/alpha-task-extra.md"
_NEW_TASK = f"{_STORE}/beta-task.md"
_HIDDEN = f"{_STORE}/.x.md"
_LOWER_README = f"{_STORE}/readme.md"
_UPPER_SUFFIX = f"{_STORE}/UPPER.MD"
_README = f"{_STORE}/README.md"
_HELD = f"{_STORE}/held.md"
_SLUG = "alpha-task"
_GATE_TITLE = f"[{_DAY}] Gate: appends stay unmatched"
_IN_NO_FILE = "[2026-12-02] A title in no file"

# Beside the store in every fixture: `.ai/usage/` ignored, so `usage lessons` may write its ledger
# in the repository (it refuses a ledger git would track), and a committed task file for
# `close_state.py --paths`.
_PROJECT_FILES = {".gitignore": ".ai/usage/\n", "task.py": "TASK = 1\n"}

_PITFALLS = "## Common Pitfalls\n\n"


def _entry(title: str, context: str) -> str:
    """One conforming entry, in the shape S10's entries have."""
    return (
        f"### [{_DAY}] {title}\n- **Context**: {context}\n- **Finding**: what was found\n"
        "- **Impact**: what to do next time\n- **Category**: pitfall\n\n"
    )


def _titled(*titles: str) -> tuple[str, ...]:
    return tuple(f"[{_DAY}] {title}" for title in titles)


# --- the fixtures ------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Reading:
    """What one reader says of one store: the entries it counted, and the parts it names as
    unreadable. A reader that says there is no store counts 0 and names none."""

    count: int
    unreadable: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Store:
    """One fixture: the files it writes, and what its construction gives every reader.

    `listing` holds each store file with its entries' bracketed titles, in the listing order
    every reader uses; `alpha` is the close-state count for `alpha-task`: the legacy entries
    whose Context opens with the slug, and every entry of the task's own files. `guarded` holds
    each file the drain gate guards and no counter lists, with its entries' titles (ruling B).
    `held` gives, by reader, the parts that reader names as unreadable, in its own form (ruling
    A); a reader it does not name names none.
    """

    id: str
    texts: Callable[[], dict[str, str]]
    listing: tuple[tuple[str, tuple[str, ...]], ...]
    alpha: int
    guarded: tuple[tuple[str, tuple[str, ...]], ...] = ()
    held: tuple[tuple[str, tuple[str, ...]], ...] = ()

    @property
    def count(self) -> int:
        return sum(len(titles) for _, titles in self.listing)

    def reading(self, reader: str) -> _Reading:
        """What `reader` says of this store, from the construction alone: the gate counts what
        it guards as well, and each reader names the parts `held` gives it."""
        guarded = (
            sum(len(titles) for _, titles in self.guarded) if reader == "gate" else 0
        )
        return _Reading(self.count + guarded, dict(self.held).get(reader, ()))

    def pairs(self) -> list[tuple[str, str]]:
        return [(path, title) for path, titles in self.listing for title in titles]

    def build(self, root: Path) -> Path:
        root.mkdir(parents=True, exist_ok=True)
        return commit_all(write_files(root, {**_PROJECT_FILES, **self.texts()}))


def _s10_listing(*paths: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    return tuple((path, s10_titles(path)) for path in paths)


def _without(texts: dict[str, str], *paths: str) -> dict[str, str]:
    return {path: text for path, text in texts.items() if path not in paths}


def _s10_legacy() -> dict[str, str]:
    """S10 without `.ai/learnings/`."""
    return {
        path: text
        for path, text in s10_texts().items()
        if not path.startswith(f"{_STORE}/")
    }


def _s10_store() -> dict[str, str]:
    """S10 without the legacy buffer."""
    return _without(s10_texts(), _LEGACY)


def _s10_hidden() -> dict[str, str]:
    """S10 plus a top-level store file whose name opens with a dot."""
    return {
        **s10_texts(),
        _HIDDEN: _PITFALLS
        + _entry("Hidden file lesson", "zeta-task: a name that opens with a dot"),
    }


def _s10_lower_readme() -> dict[str, str]:
    """S10 with a lower-case `readme.md` holding one entry, and no `README.md` beside it."""
    return {
        **_without(s10_texts(), _README),
        _LOWER_README: _PITFALLS
        + _entry("Lower-case readme lesson", "zeta-task: only README.md is left out"),
    }


def _s10_upper_suffix() -> dict[str, str]:
    """S10 plus a top-level `UPPER.MD` holding one entry: a suffix in another letter case."""
    return {
        **s10_texts(),
        _UPPER_SUFFIX: _PITFALLS
        + _entry("Upper-case suffix lesson", "zeta-task: the suffix is not .md"),
    }


def _ai_is_a_file() -> dict[str, str]:
    """A file standing at `.ai` itself: nothing can stand under it."""
    return {".ai": "a file stands where the folder .ai would be\n"}


_S10_ORDER = (_LEGACY, _BETA, _PART, _ALPHA)

# Ruling B: the gate guards `UPPER.MD`, and no counter lists it.
_UPPER_GUARDED = ((_UPPER_SUFFIX, _titled("Upper-case suffix lesson")),)
# Ruling A: what each reader names as unreadable under a file at `.ai`, in its own form. The
# nudge (off, its switch cannot stand there) and `drain_audit.py` (an empty snapshot, refused
# with exit 2) cannot reach the store there and name nothing; see the module docstring.
_AI_FILE_HELD = (
    ("lint", (_LEGACY, f"{_STORE}/")),
    ("buffer_table", (_LEGACY, f"{_STORE}/")),
    ("gate", (_LEGACY,)),
    ("usage_lessons", ("2 source(s)",)),
    ("count_store", (_LEGACY,)),
    ("close_state", (_LEGACY,)),
)

_S10 = _Store("S10", s10_texts, _s10_listing(*_S10_ORDER), alpha=6)
_STORES: tuple[_Store, ...] = (
    _S10,
    _Store("S10-legacy", _s10_legacy, _s10_listing(_LEGACY), alpha=1),
    _Store("S10-store", _s10_store, _s10_listing(_BETA, _PART, _ALPHA), alpha=5),
    _Store("S10-shapes", s10_shapes_texts, _s10_listing(*_S10_ORDER), alpha=6),
    _Store(
        "hidden-dot-md",
        _s10_hidden,
        (
            (_LEGACY, s10_titles(_LEGACY)),
            (_HIDDEN, _titled("Hidden file lesson")),
            *_s10_listing(_BETA, _PART, _ALPHA),
        ),
        alpha=6,
    ),
    _Store(
        "lower-case-readme",
        _s10_lower_readme,
        (
            *_s10_listing(*_S10_ORDER),
            (_LOWER_README, _titled("Lower-case readme lesson")),
        ),
        alpha=6,
    ),
    _Store(
        "upper-case-suffix",
        _s10_upper_suffix,
        _s10_listing(*_S10_ORDER),
        alpha=6,
        guarded=_UPPER_GUARDED,
    ),
    _Store("ai-is-a-file", _ai_is_a_file, (), alpha=0, held=_AI_FILE_HELD),
)


def _s10_close(shapes: bool = False) -> dict[str, str]:
    """S10-close: S10 (or S10-shapes) plus `alpha-task-extra.md`, a slug that shares the task's
    prefix, holding 1 entry whose Context opens with its own slug."""
    texts = s10_shapes_texts() if shapes else s10_texts()
    texts[_EXTRA] = _PITFALLS + _entry(
        "Extra task lesson", "alpha-task-extra: a task whose slug shares the prefix"
    )
    return texts


_S10_CLOSE_LISTING = (
    *_s10_listing(_LEGACY, _BETA, _PART),
    (_EXTRA, _titled("Extra task lesson")),
    (_ALPHA, s10_titles(_ALPHA)),
)
_S10_CLOSE = _Store("S10-close", _s10_close, _S10_CLOSE_LISTING, alpha=6)
_S10_CLOSE_SHAPES = _Store(
    "S10-close-shapes", lambda: _s10_close(shapes=True), _S10_CLOSE_LISTING, alpha=6
)
# The legacy entries S10's buffer gives `alpha-task`: the first one's Context opens with the slug.
# Every fixture here that holds the legacy buffer holds S10's, S10-close among them.
_S10_LEGACY_ALPHA = 1


# --- running the readers -----------------------------------------------------------------------


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert done.returncode == 0, f"git {' '.join(args)} failed: {done.stderr}"
    return done.stdout


def _python(
    script: Path, *args: str, cwd: Path, stdin: str = "", project: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """`script` under `python -B`, as a subprocess, with `CLAUDE_PROJECT_DIR` set to `project`."""
    env = {
        key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if project is not None:
        env["CLAUDE_PROJECT_DIR"] = str(project)
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        cwd=cwd,
        input=stdin,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )


def _copy(script: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / script.name
    shutil.copyfile(script, target)
    return target


@dataclass(frozen=True)
class _Ctx:
    """What a reader needs beside the project: a folder of its own and the captured output."""

    scratch: Path
    capsys: pytest.CaptureFixture[str]


def _lint(ctx: _Ctx, root: Path, *argv: str) -> tuple[int, list[str]]:
    code = main(["lint", *argv, "--project", str(root)])
    return code, ctx.capsys.readouterr().out.splitlines()


def _listed(out: list[str]) -> list[tuple[str, str]]:
    """The inventory's entries as (path, title): each row under the `FILE:` line it follows."""
    pairs: list[tuple[str, str]] = []
    where = None
    in_rows = False
    for line in out:
        if line.startswith("FILE: "):
            where = line.removeprefix("FILE: ").split("  ", 1)[0]
            in_rows = False
        elif line == "--- ENTRIES ---":
            in_rows = True
        elif in_rows and re.fullmatch(r"\d+\t.*", line):
            assert where is not None
            pairs.append((where, line.split("\t", 1)[1]))
        else:
            in_rows = False
    return pairs


_INVENTORY_TOTAL = re.compile(r"--- learnings: (\d+) entries in \d+ file\(s\) ---")
_NOT_CHECKED = re.compile(r"NOT CHECKED: (\S+) cannot be read \(")
_NO_STORE = "error: no such file: .ai/learnings.md, and no .ai/learnings/ folder"


def _inventory(ctx: _Ctx, root: Path) -> tuple[_Reading, list[tuple[str, str]]]:
    """`lint learnings --list-entries`: the total line, and the rows it lists as (path, title),
    one row for each entry the total counts."""
    code, out = _lint(ctx, root, "learnings", "--list-entries")
    unreadable = tuple(m.group(1) for line in out if (m := _NOT_CHECKED.match(line)))
    totals = [m for line in out if (m := _INVENTORY_TOTAL.fullmatch(line))]
    if totals:
        count = int(totals[-1].group(1))
        listed = _listed(out)
        assert len(listed) == count, out
        assert code == (2 if unreadable else 0), (code, out)
        return _Reading(count, unreadable), listed
    assert code == 2 and len(out) == 1 and out[0].startswith(_NO_STORE), (code, out)
    return _Reading(0), []


def _read_by_lint(ctx: _Ctx, root: Path) -> _Reading:
    """`lint learnings --list-entries`: the total line, beside the rows it lists."""
    return _inventory(ctx, root)[0]


_TABLE_ENTRIES = re.compile(r"entries: (\d+)")
_TABLE_UNREADABLE = re.compile(r"ERROR: cannot read the store at (\S+): ")
_TABLE_EMPTY = ("ERROR: no store: ", "ERROR: no entry in the store")


def _table_rows(out: list[str]) -> list[list[str]]:
    """The table's rows, each a list of its cells, the header and the rule left out."""
    rows = [line for line in out if line.startswith("| ")]
    assert not rows or rows[0].startswith("| key | path |"), rows
    return [row[2:-2].split(" | ") for row in rows[1:]]


def _run_table(ctx: _Ctx, root: Path) -> subprocess.CompletedProcess[str]:
    script = _copy(_BUFFER_TABLE, ctx.scratch / "tools")
    return _python(script, "--project", str(root), cwd=ctx.scratch)


def _read_by_buffer_table(ctx: _Ctx, root: Path) -> _Reading:
    """`buffer_table.py`: its `entries:` line, beside the rows of its table."""
    done = _run_table(ctx, root)
    out = done.stdout.splitlines()
    if done.returncode == 0:
        (count,) = [
            int(m.group(1)) for line in out if (m := _TABLE_ENTRIES.fullmatch(line))
        ]
        assert len(_table_rows(out)) == count, out
        return _Reading(count)
    assert done.returncode == 2, (done.returncode, out, done.stderr)
    assert not _table_rows(out), out
    unreadable = tuple(
        m.group(1) for line in out if (m := _TABLE_UNREADABLE.match(line))
    )
    if unreadable:
        return _Reading(0, unreadable)
    assert len([line for line in out if line.startswith(_TABLE_EMPTY)]) == 1, out
    return _Reading(0)


def _snapshot_commands() -> str:
    """The commands `drain_audit.py`'s docstring prints for making the snapshot directory: the
    one indented block that holds `mkdir <snapshot-dir>`, as written."""
    source = (
        ast.get_docstring(ast.parse(_DRAIN_AUDIT.read_text(encoding="utf-8"))) or ""
    )
    blocks = [
        block
        for block in re.findall(r"(?:^ +\S.*(?:\n|$))+", source, re.MULTILINE)
        if "mkdir <snapshot-dir>" in block
    ]
    assert len(blocks) == 1, f"no one block of snapshot commands in:\n{source}"
    return "\n".join(line.strip() for line in blocks[0].splitlines()) + "\n"


def _export_snapshot(root: Path, snapshot: Path) -> None:
    """The docstring's commands, run from the project root on HEAD, its two placeholders filled
    in shell-quoted."""
    shell = shutil.which("bash") or shutil.which("sh")
    assert shell is not None, (
        "the snapshot commands run in a POSIX shell, and none was found"
    )
    head = _git(root, "rev-parse", "HEAD").strip()
    script = (
        _snapshot_commands()
        .replace("<restore-commit>", shlex.quote(head))
        .replace("<snapshot-dir>", shlex.quote(snapshot.as_posix()))
    )
    done = subprocess.run(
        [shell, "-c", script],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert done.returncode == 0, (
        f"the snapshot commands failed: {done.stdout}{done.stderr}"
    )


_AUDIT_SCANNED = re.compile(r"entries scanned  : (\d+)")
_AUDIT_UNREADABLE = re.compile(r"ERROR: could not read the snapshot (\S+)")


def _read_by_drain_audit(ctx: _Ctx, root: Path) -> _Reading:
    """`drain_audit.py` on the snapshot exported from HEAD: its `entries scanned` line. The copy
    sits in the project, since the script finds its project from its own file."""
    snapshot = ctx.scratch / "snapshot"
    _export_snapshot(root, snapshot)
    script = _copy(_DRAIN_AUDIT, root / "scripts")
    done = _python(script, str(snapshot), "HEAD", cwd=root)
    out = done.stdout.splitlines()
    scanned = [int(m.group(1)) for line in out if (m := _AUDIT_SCANNED.fullmatch(line))]
    if scanned:
        assert done.returncode in (0, 1), (done.returncode, out, done.stderr)
        return _Reading(scanned[0])
    assert done.returncode == 2, (done.returncode, out, done.stderr)
    unreadable = tuple(
        Path(m.group(1)).relative_to(snapshot).as_posix()
        for line in out
        if (m := _AUDIT_UNREADABLE.match(line))
    )
    if unreadable:
        return _Reading(0, unreadable)
    assert len(out) == 1 and out[0].startswith("ERROR: no entries found in"), out
    return _Reading(0)


def _gate_write(root: Path, relative: str) -> str:
    """The gate's reason for a Write of empty content over `relative`, with no gate record;
    "" when it lets the call through."""
    payload = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(root / relative), "content": ""},
    }
    done = _python(_GATE, cwd=root, stdin=json.dumps(payload), project=root)
    assert done.returncode == 0 and done.stderr == "", (done.returncode, done.stderr)
    if not done.stdout:
        return ""
    inner = json.loads(done.stdout)["hookSpecificOutput"]
    assert inner["permissionDecision"] == "deny", inner
    return str(inner["permissionDecisionReason"])


_GATE_REMOVES = re.compile(r"would remove (\d+) entr")
_GATE_UNREADABLE = re.compile(r"would rewrite (\S+), which cannot be read")


def _read_by_gate(ctx: _Ctx, root: Path) -> _Reading:
    """The gate's count, summed: an empty Write over the legacy buffer's path and over every file
    at any depth under `.ai/learnings/`, each a removal of every entry the gate counts in it. A
    file the gate does not judge passes, and so adds nothing."""
    store = root / ".ai" / "learnings"
    paths = [_LEGACY]
    if store.is_dir():
        paths += sorted(
            path.relative_to(root).as_posix()
            for path in store.rglob("*")
            if path.is_file()
        )
    count = 0
    unreadable: list[str] = []
    for relative in paths:
        reason = _gate_write(root, relative)
        if not reason:
            continue
        if (removes := _GATE_REMOVES.search(reason)) is not None:
            count += int(removes.group(1))
        elif (held := _GATE_UNREADABLE.search(reason)) is not None:
            unreadable.append(held.group(1))
        else:
            raise AssertionError(reason)
    return _Reading(count, tuple(unreadable))


_ROUTE = "run /lemmi-ai-kit-core:learning-consolidator"
_RETRO_NONE = (
    "no retrospective recorded -> run /lemmi-ai-kit-core:session-retrospective"
)
_DRAIN_LINE = re.compile(
    r"intake at (\d+) entries, last drain \d+ days ago -> " + re.escape(_ROUTE)
)
_NOT_COUNTED = re.compile(r"intake not counted: (\S+) cannot be read")


def _changelog(day: str) -> str:
    return (
        f"# AI Infrastructure Changelog\n\n## {day}\n\n### CONSOLIDATION: a drain\n"
        "- **What:** w\n- **Drained:** 4 entries\n- **Why:** y\n- **Files:** f\n"
        "- **Affected workflows:** none\n"
    )


def _report_day_file(root: Path, day: date) -> Path:
    return root / ".ai" / "retrospectives" / f"{day.isoformat()}-retrospective.md"


def _switch_on(root: Path, *, drained: int = 30, report: bool = True) -> None:
    """The nudge switched on, the last drain `drained` days before today and, with `report`, a
    retrospective report of today, so the retrospective arm says nothing."""
    ai = root / ".ai"
    (ai / "drain-nudge-hook.json").write_text('{"enabled": true}', encoding="utf-8")
    day = (date.today() - timedelta(days=drained)).isoformat()
    (ai / "ai-changelog.md").write_text(_changelog(day), encoding="utf-8")
    if report:
        path = _report_day_file(root, date.today())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# A retrospective\n", encoding="utf-8")


def _nudge(root: Path) -> list[str]:
    """The lines the nudge puts into a session that starts in `root`; none when it is silent."""
    payload = {
        "hook_event_name": "SessionStart",
        "source": "startup",
        "session_id": "s",
        "cwd": str(root),
    }
    done = _python(_NUDGE, cwd=root, stdin=json.dumps(payload), project=root)
    assert done.returncode == 0 and done.stderr == "", (done.returncode, done.stderr)
    if not done.stdout:
        return []
    reply = json.loads(done.stdout)
    assert set(reply) == {"hookSpecificOutput"}, reply
    return str(reply["hookSpecificOutput"]["additionalContext"]).split("\n")


def _read_by_nudge(ctx: _Ctx, root: Path) -> _Reading:
    """The nudge's drain line, with the last drain 30 days old, so any entry makes it due. With
    a file at `.ai` the switch cannot be written, and the nudge is off."""
    if (root / ".ai").is_dir():
        _switch_on(root)
    lines = _nudge(root)
    if not lines:
        return _Reading(0)
    assert len(lines) == 1, lines
    if (counted := _DRAIN_LINE.fullmatch(lines[0])) is not None:
        return _Reading(int(counted.group(1)))
    held = _NOT_COUNTED.fullmatch(lines[0])
    assert held is not None, lines
    return _Reading(0, (held.group(1),))


_RECORDED = re.compile(r"usage lessons: recorded (\d+), already recorded (\d+)")
_UNREADABLE_SOURCES = re.compile(r"usage lessons: skipped (\d+) unreadable source\(s\)")


def _read_by_usage_lessons(ctx: _Ctx, root: Path) -> _Reading:
    """`usage lessons` into a fresh ledger: the entries it records, beside the ledger's lesson
    records, and the sources it says it could not read."""
    code = main(["usage", "lessons", "--project", str(root)])
    captured = ctx.capsys.readouterr()
    assert code == 0 and captured.err == "", (code, captured)
    out = captured.out.splitlines()
    if out == ["usage lessons: no learnings buffer or store"]:
        return _Reading(0)
    recorded = _RECORDED.fullmatch(out[0])
    assert recorded is not None, out
    assert recorded.group(2) == "0", out  # a fresh ledger holds nothing yet
    unreadable = tuple(
        f"{m.group(1)} source(s)"
        for line in out[1:]
        if (m := _UNREADABLE_SOURCES.fullmatch(line))
    )
    # No other line: no entry was skipped as one the ledger cannot take.
    assert len(out) == 1 + len(unreadable), out
    ledger = root / ".ai" / "usage" / "ledger.jsonl"
    records = (
        ledger.read_text(encoding="utf-8").splitlines() if ledger.is_file() else []
    )
    lessons = [line for line in records if json.loads(line).get("type") == "lesson"]
    assert len(lessons) == int(recorded.group(1)), records
    return _Reading(int(recorded.group(1)), unreadable)


_READERS: dict[str, Callable[[_Ctx, Path], _Reading]] = {
    "lint": _read_by_lint,
    "buffer_table": _read_by_buffer_table,
    "drain_audit": _read_by_drain_audit,
    "gate": _read_by_gate,
    "nudge": _read_by_nudge,
    "usage_lessons": _read_by_usage_lessons,
}


def _close_state(ctx: _Ctx, root: Path, slug: str = _SLUG) -> str:
    """`close_state.py --slug <slug> --paths task.py --no-fetch`: its lessons note."""
    script = _copy(_CLOSE_STATE, ctx.scratch / "tools")
    done = _python(script, "--slug", slug, "--paths", "task.py", "--no-fetch", cwd=root)
    assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
    (line,) = done.stdout.splitlines()
    assert line.startswith("Safe to close: "), line
    (note,) = [part for part in line.split("; ") if f"for {slug}" in part]
    return note


_CLOSE_COUNT = re.compile(
    rf"(\d+) lesson\(s\) for {_SLUG} in \.ai/learnings\.md and \.ai/learnings/"
)


# The hand-off note: a version-3 note whose ledger draws no finding but on its `Lessons:` line.
# The session ids are made up in the shape of one, never a real one.
_EARLIER = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
_WRITER = "11111111-2222-4333-8444-555555555555"
_NOTE_SECTIONS = """## Scope
The one slice. Not the rest.

## Durable anchors
- branch `feature/thing`

## Preconditions
- `git status --short` -> clean tree

## Verification
- `pytest -q` -> 0 failed

## Status
in-progress. The second half is not done.

## Continue
Paste into a new session: `Read the note and follow it.`
Next step: one sentence.

## Orchestrator summary
Done: one thing. Open: one thing.
"""


def _handoff_findings(root: Path, *titles: str) -> list[checks.LintFinding]:
    """The hand-off lint's findings on a note whose `Lessons:` names `titles`, or `none`."""
    header = {
        "Task": "example-task",
        "Sessions": f"{_EARLIER}, {_WRITER}",
        "Written": f"2026-11-10 14:05 by {_WRITER}",
        "Lessons": "; ".join(titles) if titles else "none",
        "Delegation": "none, because judgment is the work",
        "Safe to close": "no - pytest still running",
    }
    text = (
        "<!-- handoff-contract: v3 -->\n# Hand-off: example-task\n\n"
        + "".join(f"{key}: {value}\n" for key, value in header.items())
        + "\n"
        + _NOTE_SECTIONS
    )
    path = root / ".ai" / "handoffs" / "2026-11-10-example-task.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return checks.lint_handoff_file(path, root)


def _lessons_errors(found: list[checks.LintFinding]) -> list[str]:
    return [f.message for f in found if not f.note and "'Lessons:'" in f.message]


@pytest.fixture
def ctx(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> _Ctx:
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    return _Ctx(scratch, capsys)


# --- TC-101, TC-154 and the coordinator's shapes: every reader, one count -----------------------


@pytest.mark.parametrize(
    ("store", "reader"),
    [
        pytest.param(store, reader, id=f"{store.id}-{reader}")
        for store in _STORES
        for reader in _READERS
    ],
)
def test_every_counting_reader_gives_the_constructions_count(
    tmp_path: Path, ctx: _Ctx, store: _Store, reader: str
) -> None:
    """TC-101 (S10, S10-legacy, S10-store: 10, 3, 7), TC-154 (S10-shapes: 10, never 11, 12 or 13)
    and the shapes the coordinator ruled on: a hidden `.x.md` and a lower-case `readme.md` are
    store files (11 each). A top-level `UPPER.MD` is no store file for any counter (10, never
    11), as the spec's `*.md` reads, and the gate guards it (its 10 and that file's 1: ruling
    B). A file at `.ai` is a store that cannot be read (0, each reader naming in its own form
    the parts it could not read: ruling A)."""
    root = store.build(tmp_path / "project")

    assert _READERS[reader](ctx, root) == store.reading(reader)


def test_the_gate_guards_an_upper_case_suffix_that_no_counter_lists(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """Ruling B, file by file, where the agreement case sees only the gate's sum: the gate denies
    an empty Write over `UPPER.MD` as a removal of its 1 entry, and lets one over `notes.txt`
    (1 entry, no `.md` suffix in any case) through, the positive that it guards by the suffix;
    the inventory lists no `UPPER.MD`."""
    store = _STORES[6]
    assert store.id == "upper-case-suffix"
    root = store.build(tmp_path / "project")

    reason = _gate_write(root, _UPPER_SUFFIX)
    removes = _GATE_REMOVES.search(reason)
    assert removes is not None and removes.group(1) == "1", reason
    assert _gate_write(root, f"{_STORE}/notes.txt") == ""
    reading, listed = _inventory(ctx, root)
    assert reading == _Reading(store.count)
    assert _UPPER_SUFFIX not in {path for path, _ in listed}, listed


def _nudge_count_store(root: Path) -> tuple[int, str | None]:
    """The nudge's own counter, `count_store`, run in a subprocess from the hook's file under
    `python -B` (`runpy` leaves its `main` unrun), so no bytecode is written beside the hook."""
    code = (
        "import json, runpy, sys\n"
        "hook = runpy.run_path(sys.argv[1])\n"
        "print(json.dumps(hook['count_store'](sys.argv[2])))\n"
    )
    done = subprocess.run(
        [sys.executable, "-B", "-c", code, str(_NUDGE), str(root)],
        cwd=root.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert done.returncode == 0 and done.stderr == "", (done.returncode, done.stderr)
    count, unreadable = json.loads(done.stdout)
    return int(count), None if unreadable is None else str(unreadable)


@pytest.mark.parametrize("store", _STORES, ids=[store.id for store in _STORES])
def test_the_nudges_counter_gives_the_constructions_count(
    tmp_path: Path, store: _Store
) -> None:
    """The nudge's counter on every fixture of the agreement case, beside the hook's drain line:
    the agreement case cannot reach it under a file at `.ai`, where the switch cannot be on, and
    there the counter gives its could-not-count answer, naming the legacy buffer (ruling A)."""
    root = store.build(tmp_path / "project")

    count, unreadable = _nudge_count_store(root)

    held = () if unreadable is None else (unreadable,)
    assert _Reading(count, held) == store.reading("count_store")


# --- TC-102: one listing order --------------------------------------------------------------------


def test_the_inventory_and_the_table_list_s10_in_one_order_one_for_one(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """TC-102: both list S10's entries in the listing order, the legacy buffer first, and each
    table row's path and title are the inventory entry's, one for one. A part file comes before
    its default file (`-` sorts before `.`)."""
    root = _S10.build(tmp_path / "project")
    expected = _S10.pairs()

    code, out = _lint(ctx, root, "learnings", "--list-entries")
    assert code == 0, out
    listed = _listed(out)

    done = _run_table(ctx, root)
    assert done.returncode == 0, done.stdout
    rows = [(cells[1], cells[-1]) for cells in _table_rows(done.stdout.splitlines())]

    assert listed == expected
    assert rows == expected
    paths = [path for path, _ in listed]
    assert paths.index(_PART) < paths.index(_ALPHA)
    assert paths[0] == _LEGACY


# --- TC-154: the subfolder file draws the lint's note ---------------------------------------------


def test_the_lint_notes_the_file_in_a_subfolder_of_the_store(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """TC-154: on S10-shapes `lint learnings` names `.ai/learnings/sub/x.md` in one NOTE; the count
    is held by the agreement case. The lint still checks every `### ` block, so the heading
    without `[` draws its ERRORs, each on that heading's line and on no other."""
    store = _STORES[3]
    assert store.id == "S10-shapes"
    root = store.build(tmp_path / "project")
    loose = store.texts()[_ALPHA].split("\n").index("### Not an entry") + 1

    code, out = _lint(ctx, root, "learnings")

    notes = [line for line in out if ".ai/learnings/sub/x.md" in line]
    assert len(notes) == 1, out
    assert (
        notes[0].startswith(".ai/learnings/sub/x.md:") and ": ERROR " not in notes[0]
    ), notes
    errors = [line for line in out if ": ERROR " in line]
    assert errors and all(
        line.startswith(f"{_ALPHA}:{loose}: ERROR ") for line in errors
    ), out
    assert code == 1, out


# --- the close-state line and the hand-off check against the inventory (TC-172 and every store) ---


@pytest.mark.parametrize("store", _STORES, ids=[store.id for store in _STORES])
def test_the_close_state_count_is_the_tasks_entries_the_inventory_lists(
    tmp_path: Path, ctx: _Ctx, store: _Store
) -> None:
    """On every fixture of the agreement case, the close-state count for `alpha-task` is the
    inventory's entries under the task's own files plus the legacy entries whose Context opens
    with the slug, and both are the construction's. The inventory is shown to list the
    construction's entries first. Under a file at `.ai` the inventory names the parts it could
    not read and the count is unknown, naming the legacy buffer, with no number (ruling A)."""
    root = store.build(tmp_path / "project")
    reading, listed = _inventory(ctx, root)
    assert reading == store.reading("lint")
    assert listed == store.pairs()
    legacy = _S10_LEGACY_ALPHA if _LEGACY in store.texts() else 0

    note = _close_state(ctx, root)

    held = store.reading("close_state").unreadable
    if held:
        assert note.startswith(f"lesson count for {_SLUG} unknown: "), note
        assert all(f"{part} " in note for part in held), note
        assert _CLOSE_COUNT.search(note) is None, note
        return
    counted = _CLOSE_COUNT.fullmatch(note)
    assert counted is not None, note
    task_entries = sum(1 for path, _ in listed if path in (_ALPHA, _PART))
    assert int(counted.group(1)) == task_entries + legacy == store.alpha


@pytest.mark.parametrize(
    "store",
    [store for store in _STORES if store.listing],
    ids=[store.id for store in _STORES if store.listing],
)
def test_every_title_the_inventory_lists_passes_the_handoff_check(
    tmp_path: Path, ctx: _Ctx, store: _Store
) -> None:
    """The note names the construction's titles, after the inventory is shown to list exactly
    those; it draws no finding, while a note naming one title in no file draws one, the positive
    that shows the check runs. (A file at `.ai` lists no title and can hold no note.)"""
    root = store.build(tmp_path / "project")
    code, out = _lint(ctx, root, "learnings", "--list-entries")
    assert code == 0, out
    assert _listed(out) == store.pairs()
    titles = [title for _, title in store.pairs()]
    assert _handoff_findings(root) == []

    assert _handoff_findings(root, *titles) == []

    found = _handoff_findings(root, *titles, _IN_NO_FILE)
    errors = _lessons_errors(found)
    assert len(found) == 1 and len(errors) == 1, found
    assert _IN_NO_FILE in errors[0]


@pytest.mark.parametrize(
    "store", [_S10_CLOSE, _S10_CLOSE_SHAPES], ids=["a-S10-close", "b-with-the-shapes"]
)
def test_the_close_state_count_and_the_handoff_check_agree_with_the_inventory(
    tmp_path: Path, ctx: _Ctx, store: _Store
) -> None:
    """TC-172: the inventory lists the construction's 11 titles, asserted before the note is
    built. The close-state count is the inventory's entries under `alpha-task.md` and
    `alpha-task--2.md` plus the 1 legacy entry S10-close gives the slug: 6, never 7 or more (the
    fenced heading, the heading without `[` or the task files' Context lines counted), 2 or 3 or
    4 or 5 (counting by Context in every file). The note naming every title draws no finding;
    one naming a title the inventory does not list draws one."""
    root = store.build(tmp_path / "project")
    assert not (root / ".ai" / "ai-changelog.md").exists()

    code, out = _lint(ctx, root, "learnings", "--list-entries")
    assert code == 0, out
    listed = _listed(out)
    assert listed == store.pairs()
    assert len(listed) == 11

    note = _close_state(ctx, root)
    counted = _CLOSE_COUNT.fullmatch(note)
    assert counted is not None, note
    task_entries = sum(1 for path, _ in listed if path in (_ALPHA, _PART))
    assert int(counted.group(1)) == task_entries + _S10_LEGACY_ALPHA == store.alpha == 6

    titles = [title for _, title in store.pairs()]
    assert _handoff_findings(root, *titles) == []
    errors = _lessons_errors(_handoff_findings(root, *titles, _IN_NO_FILE))
    assert len(errors) == 1 and _IN_NO_FILE in errors[0], errors


# --- TC-163: two clones' lessons merge with no conflict -------------------------------------------


def _clone(origin: Path, target: Path) -> Path:
    _git(origin.parent, "clone", "-q", str(origin), str(target))
    _git(target, "config", "user.name", "fixture")
    _git(target, "config", "user.email", "fixture@example.invalid")
    _git(target, "config", "core.autocrlf", "false")
    return target


def _learnings_file(capsys: pytest.CaptureFixture[str], root: Path, slug: str) -> str:
    code = main(["learnings-file", "--task", slug, "--project", str(root)])
    out = capsys.readouterr().out.splitlines()
    assert code == 0 and len(out) == 1, (code, out)
    return out[0]


def test_two_clones_lessons_merge_with_no_conflict_and_every_reader_counts_both(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """TC-163: on a base holding S10, clone A appends a lesson to `alpha-task.md` and clone B
    records one for `beta-task`, each through the file `learnings-file` picks, each committed.
    B merges into A with no conflict, no heading is duplicated, the lint gives no finding, and
    every reader counts 12: S10's 10 and the two."""
    origin = _S10.build(tmp_path / "origin")
    a = _clone(origin, tmp_path / "a")
    b = _clone(origin, tmp_path / "b")

    picked = _learnings_file(ctx.capsys, a, "alpha-task")
    assert picked == _ALPHA
    with (a / picked).open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(_entry("Clone A lesson", "alpha-task: appended in clone A"))
    _git(a, "add", "-A")
    _git(a, "commit", "-q", "-m", "clone A records a lesson")

    picked = _learnings_file(ctx.capsys, b, "beta-task")
    assert picked == _NEW_TASK
    assert (b / picked).read_bytes() == b""
    (b / picked).write_text(
        _PITFALLS + _entry("Clone B lesson", "beta-task: recorded in clone B"),
        encoding="utf-8",
        newline="\n",
    )
    _git(b, "add", "-A")
    _git(b, "commit", "-q", "-m", "clone B records a lesson")

    _git(a, "fetch", "-q", str(b), "HEAD")
    _git(a, "merge", "-q", "--no-edit", "FETCH_HEAD")

    merged = _Store(
        "merged",
        s10_texts,
        (
            *_s10_listing(_LEGACY, _BETA, _PART),
            (_ALPHA, (*s10_titles(_ALPHA), *_titled("Clone A lesson"))),
            (_NEW_TASK, _titled("Clone B lesson")),
        ),
        alpha=7,
    )
    code, out = _lint(ctx, a, "learnings")
    assert (code, out) == (
        0,
        ["--- learnings: 0 finding(s) ---", "LINT PASSED (0 finding(s))"],
    )
    code, out = _lint(ctx, a, "learnings", "--list-entries")
    assert code == 0, out
    assert _listed(out) == merged.pairs()
    for path in (_ALPHA, _NEW_TASK):
        assert (a / path).read_text(encoding="utf-8").count(_PITFALLS.strip()) == 1, (
            path
        )
    for reader in (
        "lint",
        "buffer_table",
        "drain_audit",
        "gate",
        "usage_lessons",
        "nudge",
    ):
        scratch = ctx.scratch / reader
        scratch.mkdir()
        assert _READERS[reader](_Ctx(scratch, ctx.capsys), a) == _Reading(12), reader


# --- TC-103 to TC-106: no store, an empty store, a store with a part that cannot be read ---------

# A conforming AGENTS.md of 1,000 bytes, so no other `lint all` target can fail or go unmeasured.
_AGENTS = (
    "# Rules\n\n"
    + "A rule a project keeps, and its reason.\n" * 24
    + "A last rule, kept with reason.\n"
)


def _project(root: Path, texts: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / ".ai").mkdir(exist_ok=True)
    write_files(root, {"AGENTS.md": _AGENTS, **texts})
    assert len((root / "AGENTS.md").read_bytes()) == 1000
    return root


def test_with_no_store_the_nudge_keeps_its_retrospective_arm_and_the_readers_say_not_found(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """TC-103: neither the legacy buffer nor the folder. The nudge's whole reply is the
    retrospective line; with a report added it is silent; with S10-legacy added it is the drain
    line, the positive that the nudge runs, then the retrospective line. `lint all` says the store
    is not found and passes, `lint learnings` is the missing-file usage error, and
    `buffer_table.py` exits 2."""
    root = _project(tmp_path / "project", {})
    _switch_on(root, report=False)

    assert _nudge(root) == [_RETRO_NONE]

    code, out = _lint(ctx, root, "all")
    assert code == 0, out
    assert ".ai/learnings.md and .ai/learnings/: not found, skipped" in out
    assert not [
        line
        for line in out
        if "learnings" in line and ("ERROR" in line or "NOT CHECKED" in line)
    ]

    code, out = _lint(ctx, root, "learnings")
    assert code == 2 and len(out) == 1 and out[0].startswith(_NO_STORE), (code, out)

    done = _run_table(ctx, root)
    assert done.returncode == 2 and done.stdout.startswith("ERROR: no store: "), (
        done.stdout
    )

    report = _report_day_file(root, date.today())
    report.parent.mkdir(parents=True)
    report.write_text("# A retrospective\n", encoding="utf-8")
    assert _nudge(root) == []
    report.unlink()

    write_files(root, _s10_legacy())
    lines = _nudge(root)
    assert len(lines) == 2, lines
    counted = _DRAIN_LINE.fullmatch(lines[0])
    assert counted is not None and counted.group(1) == "3", lines
    assert lines[1] == _RETRO_NONE


def test_a_folder_holding_only_its_readme_is_a_store_of_no_entry(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """TC-104: the lint finds the store and passes, so the missing drain line is 0 entries and not
    no store; the nudge's whole reply is the retrospective line; `buffer_table.py` exits 2."""
    root = _project(tmp_path / "project", {_README: s10_texts()[_README]})
    _switch_on(root, report=False)

    code, out = _lint(ctx, root, "learnings")
    assert (code, out) == (
        0,
        ["--- learnings: 0 finding(s) ---", "LINT PASSED (0 finding(s))"],
    )
    assert _nudge(root) == [_RETRO_NONE]
    done = _run_table(ctx, root)
    assert done.returncode == 2 and "ERROR: no entry in the store" in done.stdout, (
        done.stdout
    )


def _s30(missing_impact: bool) -> dict[str, str]:
    """S30: three store files of 10 conforming entries each, no legacy buffer; with
    `missing_impact`, the first entry of the first file lacks its Impact."""
    texts: dict[str, str] = {}
    for name in ("first-task", "second-task", "third-task"):
        body = "".join(
            _entry(f"{name} lesson {number}", f"{name}: lesson {number}")
            for number in range(10)
        )
        texts[f"{_STORE}/{name}.md"] = _PITFALLS + body
    if missing_impact:
        first = f"{_STORE}/first-task.md"
        texts[first] = texts[first].replace(
            "- **Impact**: what to do next time\n", "", 1
        )
    return texts


@pytest.mark.parametrize("held", ["S30", "README"])
def test_a_store_file_that_cannot_be_read_is_never_counted_as_empty(
    tmp_path: Path, ctx: _Ctx, held: str
) -> None:
    """TC-105 (a) S30 with one entry missing its Impact, and (b) S10's README, each beside HELD, a
    folder at `.ai/learnings/held.md`. The lint says NOT CHECKED for HELD and still lints the
    rest: in (a) the missing field's ERROR, exit 1; in (b) exit 2. The nudge's whole reply is the
    could-not-count line, never the drain line (30 > 25) nor silence. `buffer_table.py` exits 2
    naming HELD."""
    texts = (
        _s30(missing_impact=True) if held == "S30" else {_README: s10_texts()[_README]}
    )
    root = _project(tmp_path / "project", texts)
    (root / ".ai" / "learnings" / "held.md").mkdir()
    _switch_on(root, drained=1)

    code, out = _lint(ctx, root, "learnings")
    assert [m.group(1) for line in out if (m := _NOT_CHECKED.match(line))] == [_HELD], (
        out
    )
    if held == "S30":
        errors = [line for line in out if ": ERROR " in line]
        assert len(errors) == 1 and "'Impact'" in errors[0], out
        assert errors[0].startswith(f"{_STORE}/first-task.md:"), errors
        assert code == 1, out
    else:
        assert code == 2, out

    assert _nudge(root) == [f"intake not counted: {_HELD} cannot be read"]

    done = _run_table(ctx, root)
    assert done.returncode == 2, done.stdout
    assert f"ERROR: cannot read the store at {_HELD}: " in done.stdout
    assert not _table_rows(done.stdout.splitlines())


def test_an_unreadable_store_file_does_not_silence_the_retrospective_arm(
    tmp_path: Path,
) -> None:
    """TC-105 (c): (b) with no `.ai/retrospectives/` folder: the could-not-count line, then the
    retrospective line, never the could-not-count line alone."""
    root = _project(tmp_path / "project", {_README: s10_texts()[_README]})
    (root / ".ai" / "learnings" / "held.md").mkdir()
    _switch_on(root, drained=1, report=False)

    assert _nudge(root) == [f"intake not counted: {_HELD} cannot be read", _RETRO_NONE]


def test_lint_all_with_a_store_file_it_cannot_read_never_exits_0(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """TC-106: S10 with HELD, a conforming AGENTS.md and no other finding: `lint all` exits 2
    with the NOT CHECKED line for HELD."""
    root = _project(tmp_path / "project", s10_texts())
    (root / ".ai" / "learnings" / "held.md").mkdir()

    code, out = _lint(ctx, root, "all")

    assert code == 2, out
    assert [m.group(1) for line in out if (m := _NOT_CHECKED.match(line))] == [_HELD], (
        out
    )
    assert not [line for line in out if ": ERROR " in line], out
    assert out[-1].startswith("LINT NOT CHECKED (0 finding(s)): "), out


# --- TC-174 and TC-175: a part of the store that cannot be read, for every reader ---------------


def test_a_folder_at_the_legacy_buffers_path_is_a_part_that_cannot_be_read(
    tmp_path: Path, ctx: _Ctx
) -> None:
    """TC-174: S10-store, then a folder made at `.ai/learnings.md`. The lint and the inventory say
    NOT CHECKED for it and exit 2, the inventory still listing S10-store's 7 entries;
    `buffer_table.py` exits 2 naming it and prints no table; the nudge's whole reply is the
    could-not-count line; the hand-off check gives one error naming it for a note naming a
    title, and none for a note naming none. Never the 7 entries alone, nor the missing-file
    usage error, which reads the folder as no legacy buffer."""
    store = _STORES[2]
    assert store.id == "S10-store"
    root = store.build(tmp_path / "project")
    (root / ".ai" / "learnings.md").mkdir()
    _switch_on(root)

    code, out = _lint(ctx, root, "learnings")
    assert code == 2, out
    assert [m.group(1) for line in out if (m := _NOT_CHECKED.match(line))] == [
        _LEGACY
    ], out
    assert not [line for line in out if line.startswith("error: ")], out

    code, out = _lint(ctx, root, "learnings", "--list-entries")
    assert code == 2, out
    assert [m.group(1) for line in out if (m := _NOT_CHECKED.match(line))] == [
        _LEGACY
    ], out
    assert _listed(out) == store.pairs()

    done = _run_table(ctx, root)
    assert done.returncode == 2, done.stdout
    assert f"ERROR: cannot read the store at {_LEGACY}: " in done.stdout
    assert not _table_rows(done.stdout.splitlines())

    assert _nudge(root) == [f"intake not counted: {_LEGACY} cannot be read"]

    found = _handoff_findings(root, _GATE_TITLE)
    assert len(found) == 1 and not found[0].note, found
    assert "'Lessons:'" in found[0].message
    assert f"{_LEGACY} cannot be read" in found[0].message
    assert _GATE_TITLE not in found[0].message
    assert _handoff_findings(root) == []


def _folder_cannot_be_listed(root: Path) -> None:
    """Mode 000 on `.ai/learnings/`, after the positive precondition that it bites."""
    if sys.platform == "win32" or os.geteuid() == 0:
        pytest.skip("mode 000 does not bite on Windows or under root: parked, not run")
    folder = root / ".ai" / "learnings"
    folder.chmod(0)
    with pytest.raises(PermissionError):
        os.listdir(folder)


def _file_where_the_folder_should_be(root: Path) -> None:
    folder = root / ".ai" / "learnings"
    shutil.rmtree(folder)
    folder.write_text("a file where the store folder should be\n", encoding="utf-8")
    assert folder.is_file()


@pytest.mark.parametrize(
    ("part", "make"),
    [
        (".ai/learnings/", _folder_cannot_be_listed),
        (".ai/learnings", _file_where_the_folder_should_be),
    ],
    ids=["a-mode-000", "b-a-file-at-the-folders-path"],
)
def test_a_store_folder_that_cannot_be_read_is_never_read_as_no_store(
    tmp_path: Path, ctx: _Ctx, part: str, make: Callable[[Path], None]
) -> None:
    """TC-175: S10-close, then (a) the folder cannot be listed or (b) a file stands where it
    should be. The lint and the inventory say NOT CHECKED for it and exit 2, the inventory still
    listing the legacy buffer's 3 entries; `buffer_table.py` exits 2 naming it with no table; the
    nudge's whole reply is the could-not-count line; the hand-off check gives one error naming it
    for a note naming a legacy title and none for `none`; the close-state line is printed and its
    lessons note says the count is unknown, with no number. Never the 3 legacy entries alone,
    nor 1 lesson for the task, which skipping the folder gives."""
    root = _S10_CLOSE.build(tmp_path / "project")
    _switch_on(root)
    folder = root / ".ai" / "learnings"
    try:
        make(root)

        code, out = _lint(ctx, root, "learnings")
        assert code == 2, out
        assert [m.group(1) for line in out if (m := _NOT_CHECKED.match(line))] == [
            part
        ], out

        code, out = _lint(ctx, root, "learnings", "--list-entries")
        assert code == 2, out
        assert [m.group(1) for line in out if (m := _NOT_CHECKED.match(line))] == [
            part
        ], out
        assert _listed(out) == [(_LEGACY, title) for title in s10_titles(_LEGACY)]

        done = _run_table(ctx, root)
        assert done.returncode == 2, done.stdout
        assert f"ERROR: cannot read the store at {part}: " in done.stdout
        assert not _table_rows(done.stdout.splitlines())

        assert _nudge(root) == [f"intake not counted: {part} cannot be read"]

        legacy_title = s10_titles(_LEGACY)[0]
        found = _handoff_findings(root, legacy_title)
        assert len(found) == 1 and not found[0].note, found
        assert f"{part} cannot be read" in found[0].message
        assert legacy_title not in found[0].message
        assert _handoff_findings(root) == []

        note = _close_state(ctx, root)
        assert note.startswith(f"lesson count for {_SLUG} unknown: "), note
        assert f"{part} " in note, note
        assert _CLOSE_COUNT.search(note) is None, note
    finally:
        if folder.is_dir():
            folder.chmod(0o755)


# --- TC-147: the store is inside the publication-hygiene scan's surface (NFR-02) ---------------


@pytest.fixture
def plain_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Git with the machine's own ignore rules kept out (process state only), so a global
    excludes file can neither hide a lesson file nor ignore one on the scan's behalf."""
    empty = tmp_path / "git-empty"
    empty.write_text("", encoding="utf-8")
    global_config = tmp_path / "gitconfig-global"
    global_config.write_text(
        f'[core]\n\texcludesFile = "{empty.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))


# A machine path, synthetic, built in pieces so this file holds no such literal itself.
_PLANTED_PATH = "/" + "Users" + "/fixture-user/project/notes.md"


@pytest.mark.usefixtures("plain_git")
def test_a_lesson_file_is_listed_and_scanned_by_the_hygiene_check(
    tmp_path: Path,
) -> None:
    """TC-147 (a): in a repository with this repository's `.gitignore`, the hygiene module's own
    listing holds `.ai/learnings/alpha-task.md`, and its scan reports the planted machine path
    with the file and the line. A file under `.ai/usage/`, which that `.gitignore` ignores,
    holds the same path and is neither listed nor reported: the positive that the listing can
    leave a file out."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    shutil.copyfile(_REPO_ROOT / ".gitignore", root / ".gitignore")
    lesson = _PITFALLS + _entry(
        "A lesson with a path", f"alpha-task: read {_PLANTED_PATH}"
    )
    planted_line = (
        lesson.split("\n").index(f"- **Context**: alpha-task: read {_PLANTED_PATH}") + 1
    )
    write_files(root, {_ALPHA: lesson, ".ai/usage/ledger.md": f"{_PLANTED_PATH}\n"})

    listed = _tracked_text_files(root)
    violations = _forbidden_pattern_violations(root)

    assert _ALPHA in listed
    assert ".ai/usage/ledger.md" not in listed
    assert [v for v in violations if v.startswith(f"{_ALPHA}:")] == [
        f"{_ALPHA}:{planted_line}: absolute macOS home path ('/" + "Users/')"
    ]
    assert not [v for v in violations if v.startswith(".ai/usage/")]


@pytest.mark.usefixtures("plain_git")
def test_a_lesson_file_in_a_scaffolded_project_is_not_ignored(tmp_path: Path) -> None:
    """TC-147 (b): after the scaffold, a lesson file is listed by
    `git ls-files --others --exclude-standard`; a note in `.ai/tmp/`, which the scaffold ignores,
    is not, the positive that the listing leaves out what is ignored."""
    root = tmp_path / "adopter"
    root.mkdir()
    _git(root, "init", "-q")
    scaffold.scaffold(root, load_manifest())
    write_files(
        root,
        {
            _ALPHA: _PITFALLS + _entry("A lesson", "alpha-task: a lesson"),
            ".ai/tmp/note.md": "x\n",
        },
    )

    listed = _git(root, "ls-files", "--others", "--exclude-standard").splitlines()

    assert _ALPHA in listed
    assert ".ai/tmp/note.md" not in listed


# --- TC-148: the two consolidator scripts import only the standard library (NFR-04) ------------


def _imports_outside_the_standard_library(source: str) -> list[str]:
    """Every module a source imports that is not in `sys.stdlib_module_names`, and every relative
    import, which a script run outside a package cannot make."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                found.add("." * node.level + (node.module or ""))
            elif node.module is not None:
                found.add(node.module.split(".")[0])
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    return sorted(name for name in found if name not in allowed)


@pytest.mark.parametrize(
    "script", [_BUFFER_TABLE, _DRAIN_AUDIT], ids=lambda path: path.name
)
def test_a_consolidator_script_imports_only_the_standard_library(script: Path) -> None:
    """TC-148: a planted copy that imports the kit is reported; the shipped script is not."""
    source = script.read_text(encoding="utf-8")
    planted = source + "\nfrom lemmi_ai_kit import checks\nimport lemmi_ai_kit.cli\n"

    assert _imports_outside_the_standard_library(planted) == ["lemmi_ai_kit"]
    assert _imports_outside_the_standard_library(source) == []
