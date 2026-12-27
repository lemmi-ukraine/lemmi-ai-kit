"""Each patch to an upstream-origin skill is followed by a dated note in the sync record.

A skill whose row in `docs/upstream-sync.toml` says `direction = "upstream-origin"` came
from the upstream project. A commit that changes a file in its folder needs a dated entry
in that row's `note`: a `Local override, <date>:` entry for a kit patch, or a
`Carried <date>: <upstream ref>` entry for upstream text carried by hand while the pin
stays put (docs/working-on-the-kit.md, "Syncing from upstream"; docs/syncing-from-upstream.md,
section 6).

The rule is judged by ancestry, not by log order. A commit that changes a skill's folder (a
*skill commit*) is covered when a commit that changes the skill's row (a *row change*) is
that commit or one of its descendants. Log order gives false alarms after merges: a note
written on a branch that forked before a fix lands later in time but never saw the fix.

A row change is a commit whose row differs from the row in every parent, so a merge that
keeps one side's record changes nothing. Rows are compared after two steps: the note is
normalised (a string, or a list of strings joined by one space, whitespace runs collapsed),
so a change of form alone is no row change; and an empty or absent `base` is read as the
`[sync]` pin, so a sync that moves the pin changes every row that has no base of its own.

A commit that only moves a skill's folder from another `skills/` folder, every file
unchanged, is not a patch and is dropped; the dropped moves stay in the result, so a test can
tell "seen and dropped" from "never seen".

What the check cannot see: whether the later entry describes the change (an entry about
another change covers it too); uncommitted work; history before a folder took its current
path; whether a skill commit was a kit patch or a carry, so the message names both remedies;
and a row change on a side branch whose merge kept the other side's record, which can only
cause a false alarm.

It needs the full history. A shallow clone, or a folder git cannot read, raises
`HistoryUnavailable`, which fails the test and is never turned into a skip: a check that
cannot see its subject must not pass.
"""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest
from upstream_sync import RECORD_PATH, SkillRow, load_sync_record

from lemmi_ai_kit.manifest import shipped_skill_dirs

_REPO_ROOT = Path(__file__).resolve().parents[1]

# The record's path inside any repository, the kit's or a synthetic one, derived once.
_RECORD = RECORD_PATH.relative_to(_REPO_ROOT).as_posix()


class HistoryUnavailable(RuntimeError):
    """The history cannot be read: a shallow clone, no repository, or a failed git call."""


@dataclass(frozen=True)
class Gap:
    """A skill commit that no later row change of the same skill covers."""

    skill: str
    commit: str
    short: str
    date: str
    subject: str


@dataclass(frozen=True)
class NoteGaps:
    """What the check found, and what it looked at."""

    gaps: tuple[Gap, ...]
    skill_commits: Mapping[str, int]
    """Each judged skill and the number of its skill commits."""
    record_versions: int
    """The distinct versions of the record read."""
    dropped_moves: Mapping[str, tuple[str, ...]]
    """Per skill, the uncovered commits dropped as pure moves of its folder."""


_SHALLOW = (
    "the check needs the full history and this clone is shallow: fetch the whole history"
    " (`git fetch --unshallow`), and give a CI checkout `fetch-depth: 0`, as every job of"
    " .github/workflows/ci.yaml that runs the suite does"
)

# A table header on a line of its own: `[sync]`, `[[skills]]`, `[[unported]]`. A version
# is split at these lines, with no whole-file parse.
_HEADER = re.compile(r"^(?:\[\[[^\[\]\r\n]+\]\]|\[[^\[\]\r\n]+\])\r?$", re.MULTILINE)
_NAME_LINE = re.compile(r'^name\s*=\s*"([^"]*)"', re.MULTILINE)
_PIN_LINE = re.compile(r'^upstream_commit\s*=\s*"([^"]*)"', re.MULTILINE)
_WHITESPACE = re.compile(r"\s+")

# One version of the record: the `[sync]` pin, and each `[[skills]]` block by its name.
_Version = tuple[str, dict[str, str]]


def _run(repo: Path, args: Sequence[str], stdin: bytes | None = None) -> bytes:
    """Run one git command; any failure is history the check cannot read."""
    shown = " ".join(args)
    if len(shown) > 120:
        shown = f"{shown[:117]}..."
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            input=stdin,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise HistoryUnavailable(f"`git {shown}` could not start: {error}") from error
    if result.returncode != 0:
        lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
        first = lines[0] if lines else "no error output"
        raise HistoryUnavailable(f"`git {shown}` exited {result.returncode}: {first}")
    return result.stdout


def _resolve(repo: Path, ref: str) -> str:
    """The ref's commit id, once: other sessions commit in a shared checkout, so `HEAD` can
    move during a run, and every later call uses this id."""
    printed = (
        _run(repo, ["rev-parse", "--is-shallow-repository", f"{ref}^{{commit}}"])
        .decode()
        .split()
    )
    if len(printed) != 2 or printed[0] not in ("true", "false"):
        raise HistoryUnavailable(
            f"`git rev-parse` printed {printed!r}, not the shallow flag and a commit id"
        )
    if printed[0] == "true":
        raise HistoryUnavailable(_SHALLOW)
    return printed[1]


def _parent_map(repo: Path, head: str) -> dict[str, tuple[str, ...]]:
    parents: dict[str, tuple[str, ...]] = {}
    for line in _run(repo, ["rev-list", "--parents", head]).decode().splitlines():
        commit, *rest = line.split()
        parents[commit] = tuple(rest)
    return parents


def _split_version(text: str) -> _Version:
    starts = [found.start() for found in _HEADER.finditer(text)]
    pin = ""
    blocks: dict[str, str] = {}
    for start, end in zip(starts, [*starts[1:], len(text)], strict=True):
        block = text[start:end]
        header = block.split("\n", 1)[0].strip()
        if header == "[sync]":
            found = _PIN_LINE.search(block)
            pin = found.group(1) if found else ""
        elif header == "[[skills]]":
            found = _NAME_LINE.search(block)
            if found:
                blocks[found.group(1)] = block
    return pin, blocks


def _record_versions(
    repo: Path, head: str, parents: Mapping[str, tuple[str, ...]]
) -> tuple[list[str], dict[str, str | None], dict[str, _Version]]:
    """The commits that change the record, the record's blob at each of them and at each
    of their parents (None where it is missing), and each distinct blob read once."""
    touching = _run(repo, ["rev-list", head, "--", _RECORD]).decode().split()
    needed = sorted({*touching, *(p for c in touching for p in parents[c])})
    blob_of: dict[str, str | None] = {}
    if needed:
        query = "".join(f"{commit}:{_RECORD}\n" for commit in needed).encode()
        lines = _run(repo, ["cat-file", "--batch-check"], query).decode().splitlines()
        if len(lines) != len(needed):
            raise HistoryUnavailable(
                f"`git cat-file --batch-check` answered {len(lines)} of {len(needed)} lines"
            )
        for commit, line in zip(needed, lines, strict=True):
            blob_of[commit] = None if line.endswith(" missing") else line.split()[0]
    blobs = sorted({blob for blob in blob_of.values() if blob})
    versions: dict[str, _Version] = {}
    if blobs:
        raw = _run(
            repo, ["cat-file", "--batch"], "".join(f"{b}\n" for b in blobs).encode()
        )
        pos = 0
        for blob in blobs:
            end = raw.index(b"\n", pos)
            header = raw[pos:end].decode().split()
            if len(header) != 3 or header[0] != blob:
                raise HistoryUnavailable(
                    f"`git cat-file --batch` answered {header!r} for {blob}"
                )
            size = int(header[2])
            versions[blob] = _split_version(
                raw[end + 1 : end + 1 + size].decode("utf-8")
            )
            pos = end + 1 + size + 1
    return touching, blob_of, versions


def _normalised_note(value: object) -> str:
    """A note as one string: a list is joined by one space, whitespace runs collapse."""
    if value is None:
        return ""
    if isinstance(value, list):
        text = " ".join(str(item) for item in cast(list[object], value))
    else:
        text = str(value)
    return _WHITESPACE.sub(" ", text).strip()


class _Rows:
    """Compares one skill's rows across versions of the record.

    Equal pin and block text are the same row, with no parse. Otherwise each block is parsed
    alone, a TOML document of one table, and compared in canonical form: every key but
    `name`, the note normalised, and an empty or absent `base` read as the pin. A block that
    does not parse is compared by its text alone, so that one broken commit a branch later
    fixed cannot leave main red forever.
    """

    def __init__(
        self, blob_of: Mapping[str, str | None], versions: Mapping[str, _Version]
    ):
        self._blob_of = blob_of
        self._versions = versions
        self._canonical: dict[tuple[str, str], str | None] = {}

    def at(self, commit: str, skill: str) -> tuple[str, str] | None:
        blob = self._blob_of.get(commit)
        if blob is None:
            return None
        pin, blocks = self._versions[blob]
        block = blocks.get(skill)
        return None if block is None else (pin, block)

    def differ(
        self, one: tuple[str, str] | None, other: tuple[str, str] | None
    ) -> bool:
        if one is None or other is None:
            return (one is None) != (other is None)
        if one == other:
            return False
        first, second = self._canonical_of(one), self._canonical_of(other)
        if first is None or second is None:
            return one[1] != other[1]
        return first != second

    def _canonical_of(self, row: tuple[str, str]) -> str | None:
        if row not in self._canonical:
            self._canonical[row] = _canonical(*row)
        return self._canonical[row]


def _canonical(pin: str, block: str) -> str | None:
    try:
        table = tomllib.loads(block)
    except tomllib.TOMLDecodeError:
        return None
    skills = cast(object, table.get("skills"))
    if not isinstance(skills, list):
        return None
    entries = cast(list[object], skills)
    if len(entries) != 1 or not isinstance(entries[0], dict):
        return None
    fields = {
        key: value
        for key, value in cast(dict[str, object], entries[0]).items()
        if key != "name"
    }
    fields["note"] = _normalised_note(fields.get("note"))
    fields["base"] = fields.get("base") or pin
    return json.dumps(fields, sort_keys=True, default=str)


def _row_changes(
    skill: str,
    touching: Sequence[str],
    parents: Mapping[str, tuple[str, ...]],
    rows: _Rows,
) -> list[str]:
    """The commits whose row of `skill` differs from its row in every parent; a root
    commit counts when the row exists in it."""
    changes: list[str] = []
    for commit in touching:
        row = rows.at(commit, skill)
        before = parents[commit]
        if (not before and row is not None) or (
            before and all(rows.differ(row, rows.at(p, skill)) for p in before)
        ):
            changes.append(commit)
    return changes


def _ancestors_or_self(
    starts: Iterable[str], parents: Mapping[str, tuple[str, ...]]
) -> set[str]:
    seen: set[str] = set()
    stack = list(starts)
    while stack:
        commit = stack.pop()
        if commit not in seen:
            seen.add(commit)
            stack.extend(parents[commit])
    return seen


def _folder_path(repo: Path, folder: Path | str) -> str:
    """A skill's folder as a repository-relative POSIX path, the form git takes."""
    path = Path(folder)
    if path.is_absolute():
        path = path.resolve().relative_to(repo.resolve())
    return path.as_posix().rstrip("/")


def _is_pure_move(repo: Path, parent: str, commit: str, folder: str) -> bool:
    """Every entry under the folder is an exact rename from another `skills/<skill>/`."""
    skill = folder.rsplit("/", 1)[-1]
    prefix = f"{folder}/"
    fields = (
        _run(
            repo,
            [
                "diff-tree",
                "-r",
                "-z",
                "--find-renames=100%",
                "--name-status",
                parent,
                commit,
            ],
        )
        .decode("utf-8", "replace")
        .split("\0")
    )
    under = 0
    index = 0
    while index < len(fields) and fields[index]:
        status = fields[index]
        if status[:1] in ("R", "C"):
            old, new = fields[index + 1], fields[index + 2]
            index += 3
        else:
            old = new = fields[index + 1]
            index += 2
        if not (old.startswith(prefix) or new.startswith(prefix)):
            continue
        under += 1
        rel = new.removeprefix(prefix)
        if (
            status != "R100"
            or not new.startswith(prefix)
            or old.startswith(prefix)
            or not old.endswith(f"/skills/{skill}/{rel}")
        ):
            return False
    return under > 0


def _describe(repo: Path, commits: Sequence[str]) -> dict[str, tuple[str, str, str]]:
    out = _run(
        repo, ["show", "-s", "--date=short", "--format=%H%x00%h%x00%ad%x00%s", *commits]
    ).decode("utf-8", "replace")
    described: dict[str, tuple[str, str, str]] = {}
    for line in out.splitlines():
        full, short, date, subject = line.split("\0", 3)
        described[full] = (short, date, subject)
    return described


def note_gaps(repo: Path, ref: str, folders: Mapping[str, Path | str]) -> NoteGaps:
    """Judge every skill in `folders` (name to folder) in the history of `ref`.

    At most 6 git processes, plus one per skill, plus one per uncovered commit, whatever
    the history's length. Every git call after the first uses the resolved commit id.
    """
    head = _resolve(repo, ref)
    parents = _parent_map(repo, head)
    touching, blob_of, versions = _record_versions(repo, head, parents)
    rows = _Rows(blob_of, versions)
    counts: dict[str, int] = {}
    dropped: dict[str, tuple[str, ...]] = {}
    uncovered: list[tuple[str, str]] = []
    for skill in sorted(folders):
        folder = _folder_path(repo, folders[skill])
        skill_commits = (
            _run(repo, ["rev-list", head, "--", f"{folder}/"]).decode().split()
        )
        counts[skill] = len(skill_commits)
        covered = _ancestors_or_self(
            _row_changes(skill, touching, parents, rows), parents
        )
        moves: list[str] = []
        for commit in skill_commits:
            if commit in covered:
                continue
            before = parents[commit]
            if len(before) == 1 and _is_pure_move(repo, before[0], commit, folder):
                moves.append(commit)
            else:
                uncovered.append((skill, commit))
        if moves:
            dropped[skill] = tuple(moves)
    described = _describe(repo, sorted({c for _, c in uncovered})) if uncovered else {}
    gaps = tuple(Gap(skill, commit, *described[commit]) for skill, commit in uncovered)
    return NoteGaps(
        gaps=gaps,
        skill_commits=counts,
        record_versions=len(versions),
        dropped_moves=dropped,
    )


def judged_folders(
    rows: Iterable[SkillRow], shipped: Mapping[str, Path]
) -> dict[str, Path]:
    """The `upstream-origin` rows, the rule's scope, each with its shipped folder."""
    return {
        row.name: shipped[row.name]
        for row in rows
        if row.direction == "upstream-origin" and row.name in shipped
    }


def format_gaps(gaps: Sequence[Gap]) -> str:
    """The failure text: one line per gap, then both remedies."""
    if not gaps:
        return ""
    return "\n".join(
        [
            "Commits that changed an upstream-origin skill with no later change to its row"
            f" in {_RECORD}:",
            *(f"  {gap.skill}  {gap.short}  {gap.date}  {gap.subject}" for gap in gaps),
            "",
            f"For each, add one dated entry to that skill's `note` in {_RECORD}:",
            "- a kit patch: `Local override, <date>: <what changed>. Re-apply on the next"
            " sync.`, in a commit that comes after the listed one (docs/working-on-the-kit.md,"
            ' "Syncing from upstream");',
            "- a carry that held the pin (newer upstream text copied by hand, `upstream_commit`"
            " left as it was): `Carried <date>: <upstream ref>`, in the carry commit when it is"
            " not yet landed, else in a later one (docs/syncing-from-upstream.md, section 6). A"
            " `Local override` entry there would record upstream's own text as a kit patch.",
            "A branch that forked before main's later note for that skill reports it until the"
            " branch is joined with main.",
        ]
    )


# --------------------------------------------------------------------------------------
# The kit's own history
# --------------------------------------------------------------------------------------


def _surface(result: NoteGaps) -> str:
    counts = ", ".join(
        f"{skill} {n}" for skill, n in sorted(result.skill_commits.items())
    )
    moves = ", ".join(
        f"{skill} {' '.join(c[:12] for c in commits)}"
        for skill, commits in sorted(result.dropped_moves.items())
    )
    return (
        f"rows judged: {len(result.skill_commits)}; record versions read:"
        f" {result.record_versions}; skill commits: {counts}; dropped as pure moves:"
        f" {moves or 'none'}"
    )


def test_the_kits_history_has_a_note_after_every_patch_to_an_upstream_origin_skill() -> (
    None
):
    """The real path, at `HEAD`, with its scan surface asserted in numbers.

    It needs the full history, as CI's checkout has it (`fetch-depth: 0`). On a pull
    request CI checks out the merge with the base, so a gap main has already closed does not
    show there; a branch's own head reports its old base's gaps until it is joined with main.
    """
    record = load_sync_record()
    judged = sorted(
        row.name for row in record.skills if row.direction == "upstream-origin"
    )
    assert judged, (
        "the record has no upstream-origin row, so the check would judge nothing"
    )
    folders = judged_folders(record.skills, shipped_skill_dirs())
    assert sorted(folders) == judged, (
        f"judged rows with no shipped folder: {sorted(set(judged) - set(folders))}"
    )
    result = note_gaps(_REPO_ROOT, "HEAD", folders)
    print(_surface(result))
    assert sorted(result.skill_commits) == judged
    assert [s for s, n in result.skill_commits.items() if n < 1] == [], _surface(result)
    assert result.record_versions >= 1, _surface(result)
    assert result.gaps == (), format_gaps(result.gaps)


# --------------------------------------------------------------------------------------
# Synthetic histories
# --------------------------------------------------------------------------------------

_PIN = "1" * 40
_MOVED_PIN = "2" * 40
_OWN_BASE = "4" * 40
_UPSTREAM_REF = "5" * 40

_ALPHA = "plugins/core/skills/alpha"
_BETA = "plugins/core/skills/beta"
_FOLDERS: dict[str, Path | str] = {"alpha": _ALPHA, "beta": _BETA}

_FIRST = "Local override, 2026-01-01: the first step names its file."
_SECOND = "Local override, 2026-01-02: the second step names its command."


def _git(repo: Path, *args: str) -> str:
    # Identity and signing are forced so that the fixture is hermetic: a maintainer with
    # commit signing configured globally would otherwise fail these tests.
    result = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "init.defaultBranch=main",
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"git {' '.join(args)}: {result.stderr}"
    return result.stdout.strip()


@dataclass(frozen=True)
class _Row:
    name: str
    note: str | tuple[str, ...] = _FIRST
    direction: str = "upstream-origin"
    base: str = ""


def _record_text(rows: Sequence[_Row], pin: str = _PIN) -> str:
    """A minimal record: the pin and one block per row, a list note one entry a line."""
    lines = ["[sync]", f'upstream_commit = "{pin}"', ""]
    for row in rows:
        lines += [
            "[[skills]]",
            f'name = "{row.name}"',
            f'upstream = "{row.name}"',
            f'direction = "{row.direction}"',
        ]
        if row.base:
            lines.append(f'base = "{row.base}"')
        if isinstance(row.note, str):
            lines.append(f"note = {json.dumps(row.note)}")
        else:
            lines.append("note = [")
            lines += [f"    {json.dumps(entry)}," for entry in row.note]
            lines.append("]")
        lines.append("")
    return "\n".join(lines)


def _two_rows(
    alpha: str | tuple[str, ...] = _FIRST, beta: str = _FIRST, alpha_base: str = ""
) -> tuple[_Row, ...]:
    return (_Row("alpha", note=alpha, base=alpha_base), _Row("beta", note=beta))


def _commit(repo: Path, message: str, files: Mapping[str, str]) -> str:
    for rel, text in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = target.write_text(text, encoding="utf-8", newline="\n")
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _merge(repo: Path, branch: str, files: Mapping[str, str] | None = None) -> str:
    """Merge `branch` into the current branch, always as a merge commit.

    With `files`, the merge stops before its commit, the files are written, and the merge is
    committed with them: a merge that changes the record itself.
    """
    if files is None:
        _ = _git(repo, "merge", "-q", "--no-ff", "-m", f"merge {branch}", branch)
        return _git(repo, "rev-parse", "HEAD")
    _ = _git(repo, "merge", "-q", "--no-ff", "--no-commit", branch)
    return _commit(repo, f"merge {branch}, with a note", files)


def _start(tmp_path: Path, rows: Sequence[_Row] | None = None) -> Path:
    """A repository whose first commit holds both skill folders and the record."""
    repo = tmp_path / "kit"
    repo.mkdir()
    _ = _git(repo, "init", "-q")
    _ = _commit(
        repo,
        "start",
        {
            f"{_ALPHA}/SKILL.md": "alpha v1\n",
            f"{_BETA}/SKILL.md": "beta v1\n",
            _RECORD: _record_text(rows if rows is not None else _two_rows()),
        },
    )
    return repo


def _found(result: NoteGaps) -> list[tuple[str, str]]:
    return [(gap.skill, gap.commit) for gap in result.gaps]


def _assert_seen(result: NoteGaps, *skills: str) -> None:
    """A "no gap" verdict proves nothing unless the check saw the skill and the record."""
    for skill in skills:
        assert result.skill_commits.get(skill, 0) >= 1, (
            f"no skill commit of {skill} was seen: {dict(result.skill_commits)}"
        )
    assert result.record_versions >= 1, "no version of the record was read"


def _pin_at(repo: Path, rev: str) -> str:
    found = re.search(
        r'^upstream_commit = "([0-9a-f]+)"$',
        _git(repo, "show", f"{rev}:{_RECORD}"),
        re.MULTILINE,
    )
    assert found, f"no pin in the record at {rev}"
    return found.group(1)


def test_a_patch_with_its_note_in_the_same_commit_passes(tmp_path: Path) -> None:
    repo = _start(tmp_path)
    _ = _commit(
        repo,
        "patch alpha with its note",
        {
            f"{_ALPHA}/SKILL.md": "alpha v2\n",
            _RECORD: _record_text(_two_rows(alpha=f"{_FIRST} {_SECOND}")),
        },
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha")
    assert result.gaps == ()


def test_a_fix_after_the_note_is_reported(tmp_path: Path) -> None:
    repo = _start(tmp_path)
    note = _commit(
        repo,
        "note alpha",
        {_RECORD: _record_text(_two_rows(alpha=f"{_FIRST} {_SECOND}"))},
    )
    fix = _commit(repo, "tighten the first step", {f"{_ALPHA}/SKILL.md": "alpha v2\n"})
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", fix)]
    assert note not in {gap.commit for gap in result.gaps}


def test_the_message_names_the_commit_its_date_subject_and_the_record(
    tmp_path: Path,
) -> None:
    repo = _start(tmp_path)
    _ = _commit(
        repo,
        "note alpha",
        {_RECORD: _record_text(_two_rows(alpha=f"{_FIRST} {_SECOND}"))},
    )
    fix = _commit(repo, "tighten the first step", {f"{_ALPHA}/SKILL.md": "alpha v2\n"})
    text = format_gaps(note_gaps(repo, "HEAD", _FOLDERS).gaps)
    expected = (
        "alpha",
        _git(repo, "rev-parse", "--short", fix),
        _git(repo, "show", "-s", "--format=%ad", "--date=short", fix),
        "tighten the first step",
        _RECORD,
    )
    assert [value for value in expected if value not in text] == []


@pytest.mark.parametrize("order", [("b1", "b2"), ("b2", "b1")])
def test_two_branches_that_each_carry_their_note_pass_in_either_merge_order(
    tmp_path: Path, order: tuple[str, str]
) -> None:
    repo = _start(tmp_path)
    _ = _git(repo, "switch", "-q", "-c", "b1")
    _ = _commit(
        repo,
        "patch alpha with its note",
        {
            f"{_ALPHA}/SKILL.md": "alpha v2\n",
            _RECORD: _record_text(_two_rows(alpha=f"{_FIRST} {_SECOND}")),
        },
    )
    _ = _git(repo, "switch", "-q", "-c", "b2", "main")
    _ = _commit(
        repo,
        "patch beta with its note",
        {
            f"{_BETA}/SKILL.md": "beta v2\n",
            _RECORD: _record_text(_two_rows(beta=f"{_FIRST} {_SECOND}")),
        },
    )
    _ = _git(repo, "switch", "-q", "main")
    for branch in order:
        _ = _merge(repo, branch)
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha", "beta")
    assert result.gaps == ()


@pytest.mark.parametrize(
    "main_notes_beta",
    [False, True],
    ids=["record-kept-on-main", "record-changed-on-both-sides"],
)
def test_a_note_on_a_side_branch_does_not_cover_a_main_line_fix_it_never_saw(
    tmp_path: Path, main_notes_beta: bool
) -> None:
    repo = _start(tmp_path)
    _ = _git(repo, "switch", "-q", "-c", "side")
    note = _commit(
        repo,
        "note alpha on the side",
        {_RECORD: _record_text(_two_rows(alpha=f"{_FIRST} {_SECOND}"))},
    )
    _ = _git(repo, "switch", "-q", "main")
    fix = _commit(repo, "fix alpha on main", {f"{_ALPHA}/SKILL.md": "alpha v2\n"})
    both = _two_rows(alpha=f"{_FIRST} {_SECOND}", beta=f"{_FIRST} {_SECOND}")
    if main_notes_beta:
        # Main changes the record too, as most merges of the kit's main do, and the merge
        # keeps both notes: its record differs from each parent, so git lists the merge and
        # the check judges it. Alpha's row in it is the side's, a change against the first
        # parent only, which a first-parent rule would read as a note after the fix.
        _ = _commit(
            repo,
            "note beta on main",
            {_RECORD: _record_text(_two_rows(beta=f"{_FIRST} {_SECOND}"))},
        )
        merge = _merge(repo, "side", {_RECORD: _record_text(both)})
    else:
        merge = _merge(repo, "side")
    # Without main's own record change, the merge equals the side on the record, git's
    # history simplification leaves it out, and the every-parent rule is never reached.
    judged = _git(repo, "rev-list", "HEAD", "--", _RECORD).split()
    assert (merge in judged) == main_notes_beta
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", fix)]
    assert note not in {gap.commit for gap in result.gaps}


def test_a_merge_that_writes_the_note_covers_what_it_merges(tmp_path: Path) -> None:
    repo = _start(tmp_path)
    _ = _git(repo, "switch", "-q", "-c", "side")
    _ = _commit(repo, "fix alpha with no note", {f"{_ALPHA}/SKILL.md": "alpha v2\n"})
    _ = _git(repo, "switch", "-q", "main")
    _ = _commit(repo, "an unrelated change on main", {"README.md": "kit\n"})
    _ = _merge(
        repo, "side", {_RECORD: _record_text(_two_rows(alpha=f"{_FIRST} {_SECOND}"))}
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha")
    assert result.gaps == ()


@pytest.mark.parametrize(
    "side_notes_beta", [False, True], ids=["record-kept", "row-kept-record-merged"]
)
def test_a_merge_that_keeps_one_parents_row_covers_nothing(
    tmp_path: Path, side_notes_beta: bool
) -> None:
    repo = _start(tmp_path)
    _ = _git(repo, "switch", "-q", "-c", "side")
    side_files = {f"{_ALPHA}/SKILL.md": "alpha v2\n"}
    if side_notes_beta:
        side_files[_RECORD] = _record_text(_two_rows(beta=f"{_FIRST} {_SECOND}"))
    fix = _commit(repo, "fix alpha with no note", side_files)
    _ = _git(repo, "switch", "-q", "main")
    _ = _commit(
        repo,
        "note alpha on main, before the fix is merged",
        {_RECORD: _record_text(_two_rows(alpha=f"{_FIRST} {_SECOND}"))},
    )
    merge = _merge(repo, "side")

    def record(rev: str) -> str:
        return _git(repo, "show", f"{rev}:{_RECORD}")

    if side_notes_beta:
        # The merge joins both records, so it changes the record against each parent and
        # is read; alpha's row in it is main's, a change against one parent only.
        assert record(merge) not in (record(f"{merge}^1"), record(f"{merge}^2"))
    else:
        assert record(merge) == record(f"{merge}^1")
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", fix)]


def test_a_merge_that_loses_one_sides_note_is_itself_a_gap(tmp_path: Path) -> None:
    """Both sides patch alpha, each with its own note; the merge keeps both patches and
    main's note only. Each side's patch is covered by its own note, so the merge, which is
    never judged as a move, is the one place that shows the side's note was lost."""
    repo = _start(tmp_path)
    _ = _git(repo, "switch", "-q", "-c", "side")
    _ = _commit(
        repo,
        "patch alpha on the side, with a note",
        {
            f"{_ALPHA}/steps.md": "side step\n",
            # Beta's note too, so the merge's record differs from each parent and is read.
            _RECORD: _record_text(_two_rows(alpha=f"{_FIRST} side.", beta=_SECOND)),
        },
    )
    _ = _git(repo, "switch", "-q", "main")
    _ = _commit(
        repo,
        "patch alpha on main, with a note",
        {
            f"{_ALPHA}/SKILL.md": "alpha v2\n",
            _RECORD: _record_text(_two_rows(alpha=f"{_FIRST} main.")),
        },
    )
    _ = _git(repo, "merge", "-q", "--no-ff", "-X", "ours", "-m", "merge side", "side")
    merge = _git(repo, "rev-parse", "HEAD")
    assert _git(repo, "show", f"{merge}:{_ALPHA}/steps.md") == "side step"
    assert _git(repo, "show", f"{merge}:{_ALPHA}/SKILL.md") == "alpha v2"
    record = _git(repo, "show", f"{merge}:{_RECORD}")
    assert "side." not in record and "main." in record and _SECOND in record
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", merge)]


@pytest.mark.parametrize("form", ["string", "list"])
def test_both_note_forms_are_read(tmp_path: Path, form: str) -> None:
    before: str | tuple[str, ...] = _FIRST if form == "string" else (_FIRST,)
    after: str | tuple[str, ...] = (
        f"{_FIRST} {_SECOND}" if form == "string" else (_FIRST, _SECOND)
    )
    repo = _start(tmp_path, _two_rows(alpha=before))
    _ = _commit(
        repo,
        "patch alpha with its note",
        {
            f"{_ALPHA}/SKILL.md": "alpha v2\n",
            _RECORD: _record_text(_two_rows(alpha=after)),
        },
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha")
    assert result.gaps == ()


@pytest.mark.parametrize("space", [" ", "  "], ids=["one-space", "two-spaces"])
def test_a_change_of_the_note_form_alone_hides_no_gap(
    tmp_path: Path, space: str
) -> None:
    repo = _start(tmp_path, _two_rows(alpha=f"{_FIRST}{space}{_SECOND}"))
    fix = _commit(repo, "fix alpha with no note", {f"{_ALPHA}/SKILL.md": "alpha v2\n"})
    _ = _commit(
        repo,
        "the note becomes a list",
        {_RECORD: _record_text(_two_rows(alpha=(_FIRST, _SECOND)))},
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", fix)]


def test_a_change_of_form_that_also_changes_a_word_is_a_row_change(
    tmp_path: Path,
) -> None:
    repo = _start(tmp_path, _two_rows(alpha=f"{_FIRST} {_SECOND}"))
    _ = _commit(repo, "fix alpha", {f"{_ALPHA}/SKILL.md": "alpha v2\n"})
    _ = _commit(
        repo,
        "the note becomes a list, one word changed",
        {
            _RECORD: _record_text(
                _two_rows(alpha=(_FIRST, _SECOND.replace("command", "commands")))
            )
        },
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha")
    assert result.gaps == ()


def test_a_note_written_in_a_block_that_does_not_parse_covers_its_patch(
    tmp_path: Path,
) -> None:
    """A block that does not parse is compared by its text, so a note added while it is
    broken still counts: read as the same row, it would leave the patch a gap for good."""

    def broken(rows: Sequence[_Row]) -> str:
        # An unclosed string on a line of alpha's block: the block no longer parses.
        return _record_text(rows).replace(
            'name = "alpha"\n', 'name = "alpha"\nsource = "skills/alpha\n', 1
        )

    repo = _start(tmp_path)
    _ = _commit(repo, "a typo in alpha's row", {_RECORD: broken(_two_rows())})
    patched = broken(_two_rows(alpha=f"{_FIRST} {_SECOND}"))
    with pytest.raises(tomllib.TOMLDecodeError):
        _ = tomllib.loads(patched)
    _ = _commit(
        repo,
        "patch alpha with its note, the row still broken",
        {f"{_ALPHA}/SKILL.md": "alpha v2\n", _RECORD: patched},
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha")
    assert result.gaps == ()


def test_a_sync_that_moves_the_pin_covers_the_files_it_brings(tmp_path: Path) -> None:
    repo = _start(tmp_path)
    _ = _commit(
        repo,
        "sync from upstream",
        {
            f"{_ALPHA}/SKILL.md": "alpha v2\n",
            _RECORD: _record_text(_two_rows(), pin=_MOVED_PIN),
        },
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha")
    assert result.gaps == ()


def test_a_pin_move_does_not_cover_a_row_with_its_own_base(tmp_path: Path) -> None:
    repo = _start(tmp_path, _two_rows(alpha_base=_OWN_BASE))
    sync = _commit(
        repo,
        "sync from upstream",
        {
            f"{_ALPHA}/SKILL.md": "alpha v2\n",
            _RECORD: _record_text(_two_rows(alpha_base=_OWN_BASE), pin=_MOVED_PIN),
        },
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", sync)]


def test_a_carry_that_holds_the_pin_is_a_gap_without_its_own_entry(
    tmp_path: Path,
) -> None:
    repo = _start(tmp_path)
    carry = _commit(
        repo,
        "carry upstream's newer text by hand",
        {f"{_ALPHA}/SKILL.md": "alpha v2\n"},
    )
    assert _pin_at(repo, carry) == _pin_at(repo, f"{carry}^") == _PIN
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", carry)]


def test_a_carry_with_its_carried_entry_passes(tmp_path: Path) -> None:
    repo = _start(tmp_path)
    carried = f"{_FIRST} Carried 2026-01-03: {_UPSTREAM_REF}."
    carry = _commit(
        repo,
        "carry upstream's newer text by hand",
        {
            f"{_ALPHA}/SKILL.md": "alpha v2\n",
            _RECORD: _record_text(_two_rows(alpha=carried)),
        },
    )
    assert _pin_at(repo, carry) == _pin_at(repo, f"{carry}^") == _PIN
    result = note_gaps(repo, "HEAD", _FOLDERS)
    _assert_seen(result, "alpha")
    assert result.gaps == ()


def _start_with_alpha_in(
    tmp_path: Path, old: str = "plugins/other/skills/alpha"
) -> tuple[Path, str]:
    """A repository whose first commit holds alpha's files in `old`, not in its folder."""
    repo = tmp_path / "kit"
    repo.mkdir()
    _ = _git(repo, "init", "-q")
    _ = _commit(
        repo,
        f"start, alpha in {old}",
        {
            f"{old}/SKILL.md": "alpha v1\n",
            f"{old}/references/steps.md": "steps v1\n",
            f"{_BETA}/SKILL.md": "beta v1\n",
            _RECORD: _record_text(_two_rows()),
        },
    )
    return repo, old


def test_a_pure_move_of_a_skill_folder_is_dropped_and_kept_in_the_result(
    tmp_path: Path,
) -> None:
    repo, old = _start_with_alpha_in(tmp_path)
    _ = _git(repo, "mv", old, _ALPHA)
    _ = _git(repo, "commit", "-q", "-m", "move alpha into core")
    move = _git(repo, "rev-parse", "HEAD")
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert result.gaps == ()
    assert result.dropped_moves == {"alpha": (move,)}


def test_a_move_that_also_edits_a_file_is_a_patch(tmp_path: Path) -> None:
    repo, old = _start_with_alpha_in(tmp_path)
    _ = _git(repo, "mv", old, _ALPHA)
    move = _commit(
        repo, "move alpha into core and edit it", {f"{_ALPHA}/SKILL.md": "alpha v2\n"}
    )
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", move)]
    assert result.dropped_moves == {}


def test_a_move_from_a_folder_that_is_no_skill_folder_is_a_patch(
    tmp_path: Path,
) -> None:
    # Only a move from another `skills/<skill>/` folder brings a skill's own history along;
    # files brought in from anywhere else are new text in the skill.
    repo, old = _start_with_alpha_in(tmp_path, "drafts/alpha")
    _ = _git(repo, "mv", old, _ALPHA)
    _ = _git(repo, "commit", "-q", "-m", "bring a draft in as alpha")
    move = _git(repo, "rev-parse", "HEAD")
    result = note_gaps(repo, "HEAD", _FOLDERS)
    assert _found(result) == [("alpha", move)]
    assert result.dropped_moves == {}


def test_only_upstream_origin_rows_are_judged(tmp_path: Path) -> None:
    rows = tuple(
        SkillRow(
            name=name,
            upstream="" if direction == "kit-origin" else name,
            direction=direction,
            base=_PIN,
            base_is_default=True,
            origin="",
            upstream_adopted="",
            note="a reason",
        )
        for name, direction in (
            ("alpha", "upstream-origin"),
            ("delta", "divergent-both"),
            ("gamma", "kit-origin"),
        )
    )
    shipped = {
        row.name: tmp_path / "plugins" / "core" / "skills" / row.name for row in rows
    }
    assert judged_folders(rows, shipped) == {"alpha": shipped["alpha"]}


def test_a_shallow_clone_raises_and_names_the_full_history_it_needs(
    tmp_path: Path,
) -> None:
    repo = _start(tmp_path)
    _ = _commit(repo, "a second commit", {f"{_ALPHA}/SKILL.md": "alpha v2\n"})
    clone = tmp_path / "shallow"
    # A plain path ignores --depth; the file URI keeps it, on Windows too.
    _ = _git(tmp_path, "clone", "-q", "--depth", "1", repo.as_uri(), str(clone))
    assert _git(clone, "rev-parse", "--is-shallow-repository") == "true"
    with pytest.raises(HistoryUnavailable, match="fetch-depth: 0") as caught:
        _ = note_gaps(clone, "HEAD", _FOLDERS)
    assert ".github/workflows/ci.yaml" in str(caught.value)


def test_a_folder_git_cannot_read_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    # An input git reads, set so that git finds no repository above the folder when the
    # basetemp lies inside a checkout.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    with pytest.raises(HistoryUnavailable) as caught:
        _ = note_gaps(empty, "HEAD", _FOLDERS)
    assert "fetch-depth" not in str(caught.value)
