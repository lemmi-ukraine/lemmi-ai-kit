"""The log resolver, run the way a maintainer runs it: on one file a real merge left conflicted.

`tests/resolve_logs_by_date.py` resolves ONE conflict in an append-at-top dated log
(`CHANGELOG.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`) by keeping both
sides, or refuses and leaves the file as it was. Every case here builds a throwaway
repository in `tmp_path`, makes the conflict with a real `git merge` (or `git rebase`),
runs the tool as a child process and reads the file back. Nothing is mocked: what the
tool reads is what git writes, markers, line endings and index stages included, and a
stand-in for git would test the stand-in. The one exception is TC-02d, which calls the
line-count check as a function, because no input file can reach it: the merge keeps every
line by construction, so the check is proven with a planted merged list.

What a green case means:

* **A resolved case counts lines itself.** Each resolved fixture is read back and every
  non-blank line is counted against the two parents of the merge and their merge base
  (a line is held as often as ours and theirs hold it, less the base, and a date heading
  once), independently of the tool, because losing a line silently is the one thing the
  tool must never do. Most resolved cases also compare the whole file with the log a person
  would have written.
* **A refused case checks the reason, the exit status and the bytes.** The tool prints
  `REFUSE <code>: ...` on stderr; the codes are spelled out here, not imported, so the
  tests state the contract. A crash also exits 1, and without the code a case would pass
  for the wrong reason. The file must be byte-identical afterwards.
* **Isolation.** Each case runs git with every `GIT_*` variable of the outer process
  removed, with the global and system configuration pointed at an empty file (a Windows
  install's system file sets `core.autocrlf`, which would rewrite the fixtures), and with a
  ceiling above the repository, so a temporary folder inside another checkout is never
  taken for a repository. Files are written as bytes, so line endings are the same on every
  platform.
"""

import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from resolve_logs_by_date import Refusal, check_lines

_TOOL = Path(__file__).resolve().with_name("resolve_logs_by_date.py")
_NAME = "CHANGELOG.md"
_AWKWARD = "docs/my logs/change log [1].md"
_TIMEOUT_SECONDS = 120

_MARKER = re.compile(r"^(<<<<<<<|=======|>>>>>>>|\|\|\|\|\|\|\|)( |$)", re.MULTILINE)
_HEADING = re.compile(r"^## (\d{4}-\d{2}-\d{2})[ \t]*$", re.MULTILINE)
_BARE_LF = re.compile(rb"(?<!\r)\n")

_PREAMBLE = "# Test log\n\nNewest first.\n\n---\n\n"

# The base, ours and theirs versions of one log.
_Texts = tuple[str, str, str]
# The same, where the base may hold no log (an add/add conflict).
_Versions = tuple[str | None, str, str]


@dataclass(frozen=True)
class _Result:
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class _Repo:
    path: Path
    env: Mapping[str, str]


@dataclass(frozen=True)
class _Merge:
    """A repository stopped at a conflict, and the three commits it came from."""

    repo: _Repo
    name: str
    base: str
    ours: str
    theirs: str
    base_holds_the_log: bool = True

    @property
    def file(self) -> Path:
        return self.repo.path / self.name


def _isolated_env(folder: Path) -> dict[str, str]:
    """The environment every subprocess runs in; see the module docstring."""
    empty = folder / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("GIT_") and name != "VIRTUAL_ENV"
    }
    env.update(
        GIT_CONFIG_GLOBAL=str(empty),
        GIT_CONFIG_SYSTEM=str(empty),
        GIT_CEILING_DIRECTORIES=str(folder),
        PYTHONDONTWRITEBYTECODE="1",
    )
    return env


def _run(
    argv: Sequence[str], *, cwd: Path, env: Mapping[str, str], stdin: str = ""
) -> _Result:
    done = subprocess.run(
        list(argv),
        cwd=cwd,
        env=dict(env),
        input=stdin.encode("utf-8"),
        capture_output=True,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    return _Result(
        done.returncode,
        done.stdout.decode("utf-8", errors="replace"),
        done.stderr.decode("utf-8", errors="replace"),
    )


def _git(repo: _Repo, *argv: str) -> _Result:
    return _run(["git", *argv], cwd=repo.path, env=repo.env)


def _git_ok(repo: _Repo, *argv: str) -> str:
    result = _git(repo, *argv)
    if result.returncode != 0:  # pragma: no cover - fixture setup failure
        pytest.fail(
            f"fixture `git {' '.join(argv)}` exited {result.returncode}: {result.stderr}"
        )
    return result.stdout


def _tool(arguments: Sequence[str], *, cwd: Path, env: Mapping[str, str]) -> _Result:
    return _run([sys.executable, "-B", str(_TOOL), *arguments], cwd=cwd, env=env)


def _write(repo: _Repo, name: str, text: str, eol: str = "\n") -> None:
    target = repo.path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.replace("\n", eol).encode("utf-8"))


def _head(repo: _Repo) -> str:
    return _git_ok(repo, "rev-parse", "HEAD").strip()


def _commit(repo: _Repo, message: str) -> str:
    _git_ok(repo, "add", "-A", "--", ".")
    _git_ok(repo, "commit", "-q", "-m", message)
    return _head(repo)


def _init_repo(folder: Path) -> _Repo:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "repo"
    path.mkdir()
    repo = _Repo(path, _isolated_env(folder))
    _git_ok(repo, "init", "-q", "--initial-branch=main")
    _git_ok(repo, "config", "user.name", "log test")
    _git_ok(repo, "config", "user.email", "log-test@example.invalid")
    return repo


def _conflict(
    folder: Path,
    texts: _Versions,
    *,
    name: str = _NAME,
    eol: str = "\n",
    rebase: bool = False,
    git_options: Sequence[str] = (),
) -> _Merge:
    """Commit the base, then theirs on a side branch and ours on main, and stop at the
    conflict that `git merge side` (or, with `rebase`, `git rebase main` on the side
    branch) leaves. In a rebase the main side is `HEAD`, the branch's own commit the
    other side."""
    base, ours, theirs = texts
    repo = _init_repo(folder)
    _write(repo, name if base is not None else "README.md", base or "a readme\n", eol)
    base_sha = _commit(repo, "base")
    _git_ok(repo, "switch", "-q", "-c", "side")
    _write(repo, name, theirs, eol)
    theirs_sha = _commit(repo, "theirs")
    _git_ok(repo, "switch", "-q", "main")
    _write(repo, name, ours, eol)
    ours_sha = _commit(repo, "ours")
    if rebase:
        _git_ok(repo, "switch", "-q", "side")
        stopped = _git(repo, *git_options, "rebase", "main")
    else:
        stopped = _git(repo, *git_options, "merge", "--no-edit", "side")
    if stopped.returncode != 1:  # pragma: no cover - fixture setup failure
        pytest.fail(f"the fixture did not conflict: {stopped.stdout} {stopped.stderr}")
    return _Merge(repo, name, base_sha, ours_sha, theirs_sha, base is not None)


def _run_tool(merge: _Merge) -> _Result:
    return _tool([merge.name], cwd=merge.repo.path, env=merge.repo.env)


# The logs: a preamble, then dated sections, newest first.


def _entry(title: str, *lines: str) -> str:
    return f"### {title}\n" + "".join(f"- {line}\n" for line in lines) + "\n"


def _day(date: str, *entries: str) -> str:
    return f"## {date}\n\n" + "".join(entries)


def _log(*days: str) -> str:
    return (_PREAMBLE + "".join(days)).rstrip("\n") + "\n"


_BASE_ENTRY = _entry("Base entry", "base line")
_OURS_ENTRY = _entry("Ours entry", "ours line")
_THEIRS_ENTRY = _entry("Theirs entry", "theirs line")
_NEWEST_ENTRY = _entry("Newest entry", "newest line")
_OLDER_DAY = _day("2026-12-09", _entry("Older entry", "older line"))
_OLDEST_DAY = _day("2026-12-08", _entry("Oldest entry", "oldest line"))


def _same_date_fixture() -> _Texts:
    """Both sides add an entry under the newest date, so git keeps that date's heading
    above the conflict and each side starts with an entry."""
    return (
        _log(_day("2026-12-10", _BASE_ENTRY), _OLDER_DAY),
        _log(_day("2026-12-10", _OURS_ENTRY, _BASE_ENTRY), _OLDER_DAY),
        _log(_day("2026-12-10", _THEIRS_ENTRY, _BASE_ENTRY), _OLDER_DAY),
    )


def _by_date_fixture() -> _Texts:
    """Ours adds one dated section; theirs adds a newer one and a section of the same
    date as ours, so each side starts with a date heading and they share a date."""
    return (
        _log(_OLDEST_DAY),
        _log(_day("2026-12-10", _OURS_ENTRY), _OLDEST_DAY),
        _log(
            _day("2026-12-13", _NEWEST_ENTRY),
            _day("2026-12-10", _THEIRS_ENTRY),
            _OLDEST_DAY,
        ),
    )


_FIXTURES = [_same_date_fixture, _by_date_fixture]


# What a resolved file must be, read independently of the tool.


def _count(lines: Sequence[str]) -> Counter[str]:
    return Counter(line for line in lines if line.strip())


def _show(merge: _Merge, revision: str) -> list[str]:
    if revision == merge.base and not merge.base_holds_the_log:
        return []
    text = _git_ok(merge.repo, "show", f"{revision}:{merge.name}")
    return text.replace("\r\n", "\n").split("\n")


def _expected_counts(merge: _Merge) -> Counter[str]:
    """Every non-blank line as often as ours and theirs hold it, less the base, and a
    date heading once however many sides hold it."""
    base, ours, theirs = (
        _count(_show(merge, revision))
        for revision in (merge.base, merge.ours, merge.theirs)
    )
    expected: Counter[str] = Counter()
    for line in set(base) | set(ours) | set(theirs):
        if _HEADING.fullmatch(line):
            expected[line] = 1
        elif ours[line] + theirs[line] - base[line] > 0:
            expected[line] = ours[line] + theirs[line] - base[line]
    return expected


def _assert_resolved(
    merge: _Merge,
    result: _Result,
    *,
    expected: str | None = None,
    eol: str = "\n",
    dates_in_order: bool = True,
) -> str:
    assert result.returncode == 0, result.stderr
    data = merge.file.read_bytes()
    if eol == "\r\n":
        assert b"\r\n" in data
        assert not _BARE_LF.search(data)
    else:
        assert b"\r" not in data
    text = data.decode("utf-8").replace("\r\n", "\n")
    assert not _MARKER.search(text)
    dates = _HEADING.findall(text)
    if dates_in_order:
        assert dates == sorted(set(dates), reverse=True), dates
    assert _count(text.split("\n")) == _expected_counts(merge)
    if expected is not None:
        assert text == expected
    return text


def _assert_refused(result: _Result, reason: str, file: Path, before: bytes) -> None:
    assert result.returncode == 1, result.stderr
    assert result.stderr.startswith(f"REFUSE {reason}:"), result.stderr
    assert file.read_bytes() == before


def _refuse(merge: _Merge, reason: str) -> None:
    before = merge.file.read_bytes()
    _assert_refused(_run_tool(merge), reason, merge.file, before)


def _hunks(merge: _Merge) -> int:
    text = merge.file.read_text(encoding="utf-8")
    return len(re.findall(r"^<<<<<<< ", text, re.MULTILINE))


# AC-01: two logs conflicted by a real merge, each resolved.


def test_tc_01a_both_sides_add_entries_under_the_same_newest_date(
    tmp_path: Path,
) -> None:
    merge = _conflict(tmp_path, _same_date_fixture())
    # The fixture is the shape under test: one conflict, its date heading above it.
    assert _hunks(merge) == 1
    assert "## 2026-12-10\n\n<<<<<<< " in merge.file.read_text(encoding="utf-8")
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-10", _OURS_ENTRY, _THEIRS_ENTRY, _BASE_ENTRY), _OLDER_DAY
        ),
    )


def test_tc_01b_sides_of_different_dates_that_share_a_date_are_merged_by_date(
    tmp_path: Path,
) -> None:
    merge = _conflict(tmp_path, _by_date_fixture())
    assert _hunks(merge) == 1
    assert "---\n\n<<<<<<< " in merge.file.read_text(encoding="utf-8")
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-13", _NEWEST_ENTRY),
            _day("2026-12-10", _OURS_ENTRY, _THEIRS_ENTRY),
            _OLDEST_DAY,
        ),
    )


# AC-02: refusals, each leaving the file byte-identical.


def test_tc_02a_two_conflict_hunks_are_refused(tmp_path: Path) -> None:
    def older(second_line: str) -> str:
        return _day("2026-12-09", _entry("Older entry", "older line", second_line))

    merge = _conflict(
        tmp_path,
        (
            _log(_day("2026-12-10", _BASE_ENTRY), older("second line")),
            _log(
                _day("2026-12-10", _OURS_ENTRY, _BASE_ENTRY), older("second line, ours")
            ),
            _log(
                _day("2026-12-10", _THEIRS_ENTRY, _BASE_ENTRY),
                older("second line, theirs"),
            ),
        ),
    )
    assert _hunks(merge) == 2
    _refuse(merge, "not-one-hunk")


def test_tc_02b_a_hunk_of_neither_shape_is_refused(tmp_path: Path) -> None:
    base = _log(_day("2026-12-10", _BASE_ENTRY))
    merge = _conflict(
        tmp_path,
        (
            base,
            base.replace("Newest first.", "Newest first, ours."),
            base.replace("Newest first.", "Newest first, theirs."),
        ),
    )
    assert _hunks(merge) == 1
    _refuse(merge, "no-shape")


def _sides(bad_side: str, bad: str, good: str) -> _Texts:
    """The base, and the two sides with `bad` on the named one."""
    base = _log(_OLDEST_DAY)
    return (base, bad, good) if bad_side == "ours" else (base, good, bad)


@pytest.mark.parametrize("bad_side", ["ours", "theirs"])
def test_tc_02c_a_side_whose_dates_ascend_is_refused(
    tmp_path: Path, bad_side: str
) -> None:
    ascending = _log(
        _day("2026-12-09", _entry("Nine entry", "nine line")),
        _day("2026-12-10", _OURS_ENTRY),
        _OLDEST_DAY,
    )
    other = _log(_day("2026-12-11", _THEIRS_ENTRY), _OLDEST_DAY)
    merge = _conflict(tmp_path, _sides(bad_side, ascending, other))
    assert _hunks(merge) == 1
    _refuse(merge, "dates-not-descending")


def test_tc_02c_control_the_same_sides_with_the_dates_descending_resolve(
    tmp_path: Path,
) -> None:
    descending = _log(
        _day("2026-12-10", _OURS_ENTRY),
        _day("2026-12-09", _entry("Nine entry", "nine line")),
        _OLDEST_DAY,
    )
    theirs = _log(_day("2026-12-11", _THEIRS_ENTRY), _OLDEST_DAY)
    merge = _conflict(tmp_path, (_log(_OLDEST_DAY), descending, theirs))
    assert _hunks(merge) == 1
    _assert_resolved(merge, _run_tool(merge))


def test_tc_02d_the_line_count_check_refuses_a_lost_and_a_doubled_line() -> None:
    ours = ["## 2026-12-10", "", "### Ours entry", "- ours line"]
    theirs = ["## 2026-12-10", "", "### Theirs entry", "- theirs line"]
    kept = [
        "## 2026-12-10",
        "",
        "### Ours entry",
        "- ours line",
        "",
        "### Theirs entry",
        "- theirs line",
    ]
    shared = ["## 2026-12-10"]
    check_lines(kept, ours, theirs, shared)  # the control: a faithful merge passes
    lost = [line for line in kept if line != "- theirs line"]
    doubled = [*kept, "- theirs line"]
    heading_twice = [*kept, "## 2026-12-10"]
    for planted in (lost, doubled, heading_twice):
        with pytest.raises(Refusal) as refusal:
            check_lines(planted, ours, theirs, shared)
        assert refusal.value.reason.value == "lines-lost"


def test_tc_02e_a_date_with_a_heading_outside_the_hunk_is_refused(
    tmp_path: Path,
) -> None:
    """Ours adds a second section of 2026-12-10 above the one already in the log."""
    base = _log(_day("2026-12-10", _BASE_ENTRY), _OLDER_DAY)
    ours = _log(
        _day("2026-12-12", _OURS_ENTRY),
        _day("2026-12-10", _entry("Second ten entry", "second ten line")),
        _day("2026-12-10", _BASE_ENTRY),
        _OLDER_DAY,
    )
    theirs = _log(
        _day("2026-12-11", _THEIRS_ENTRY), _day("2026-12-10", _BASE_ENTRY), _OLDER_DAY
    )
    merge = _conflict(tmp_path, (base, ours, theirs))
    assert _hunks(merge) == 1
    _refuse(merge, "date-twice")


# AC-03: a file with no conflict marker.


def test_tc_03_a_file_without_conflict_markers_is_refused(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write(repo, _NAME, _log(_day("2026-12-10", _BASE_ENTRY), _OLDER_DAY))
    _commit(repo, "a clean log")
    file = repo.path / _NAME
    before = file.read_bytes()
    result = _tool([_NAME], cwd=repo.path, env=repo.env)
    _assert_refused(result, "no-conflict", file, before)


def test_a_second_run_on_a_resolved_file_finds_nothing_to_resolve(
    tmp_path: Path,
) -> None:
    merge = _conflict(tmp_path, _same_date_fixture())
    _assert_resolved(merge, _run_tool(merge))
    _refuse(merge, "no-conflict")


# Beyond the plan's cases: what the stages show, what git writes, what a person may run
# the tool on and from.


def test_the_stage_proof_refuses_a_base_line_one_side_changed_in_place(
    tmp_path: Path,
) -> None:
    """Theirs renamed the entry under the date while adding its own above it, so the hunk
    holds the old heading on ours' side and the new one on theirs': keeping both would
    bring back a line theirs removed, which only the index stages show."""
    base, ours, _ = _same_date_fixture()
    renamed = _BASE_ENTRY.replace("Base entry", "Base entry, renamed")
    theirs = _log(_day("2026-12-10", _THEIRS_ENTRY, renamed), _OLDER_DAY)
    merge = _conflict(tmp_path, (base, ours, theirs))
    assert _hunks(merge) == 1
    _refuse(merge, "stages-disagree")


@pytest.mark.parametrize("fixture", _FIXTURES)
def test_a_crlf_file_resolves_and_stays_crlf(
    tmp_path: Path, fixture: Callable[[], _Texts]
) -> None:
    merge = _conflict(tmp_path, fixture(), eol="\r\n")
    assert b"<<<<<<< " in merge.file.read_bytes()
    _assert_resolved(merge, _run_tool(merge), eol="\r\n")


@pytest.mark.parametrize("fixture", _FIXTURES)
def test_a_file_without_a_last_newline_resolves_and_still_has_none(
    tmp_path: Path, fixture: Callable[[], _Texts]
) -> None:
    base, ours, theirs = (text.rstrip("\n") for text in fixture())
    merge = _conflict(tmp_path, (base, ours, theirs))
    assert not merge.file.read_bytes().endswith(b"\n")
    text = _assert_resolved(merge, _run_tool(merge))
    assert not text.endswith("\n")


@pytest.mark.parametrize("style", ["diff3", "zdiff3"])
def test_a_diff3_style_conflict_is_refused(tmp_path: Path, style: str) -> None:
    merge = _conflict(
        tmp_path,
        _same_date_fixture(),
        git_options=("-c", f"merge.conflictStyle={style}"),
    )
    assert "\n|||||||" in merge.file.read_text(encoding="utf-8")
    _refuse(merge, "diff3-style")


@pytest.mark.parametrize("deleted_by", ["theirs", "ours"])
def test_a_side_that_is_empty_is_refused(tmp_path: Path, deleted_by: str) -> None:
    """One side deleted the entry that the other edited: keeping both sides would undo a
    deletion."""
    base = _log(_day("2026-12-10", _BASE_ENTRY), _OLDER_DAY)
    edited = _log(
        _day("2026-12-10", _BASE_ENTRY.replace("base line", "base line, edited")),
        _OLDER_DAY,
    )
    deleted = _log(_day("2026-12-10"), _OLDER_DAY)
    texts = (
        (base, edited, deleted) if deleted_by == "theirs" else (base, deleted, edited)
    )
    merge = _conflict(tmp_path, texts)
    assert _hunks(merge) == 1
    _refuse(merge, "no-shape")


def test_a_section_of_ours_is_still_followed_by_a_blank_line_before_one_of_theirs(
    tmp_path: Path,
) -> None:
    """The blank line the two sides share stays below the hunk, so ours' section ends on
    text and the next section is theirs: the resolved log must still separate them."""
    ours = _log(_day("2026-12-13", _OURS_ENTRY), _OLDEST_DAY)
    theirs = _log(_day("2026-12-12", _THEIRS_ENTRY), _OLDEST_DAY)
    merge = _conflict(tmp_path, (_log(_OLDEST_DAY), ours, theirs))
    assert _hunks(merge) == 1
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-13", _OURS_ENTRY),
            _day("2026-12-12", _THEIRS_ENTRY),
            _OLDEST_DAY,
        ),
    )


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_a_date_heading_quoted_in_a_code_fence_starts_no_section(
    tmp_path: Path, fence: str
) -> None:
    """The quoted heading is older than a section of theirs; read as a heading it would
    cut ours' entry in two around that section."""
    quoted = (
        f"### Format entry\n  {fence}markdown\n## 2026-01-01\n  {fence}\n"
        "- fenced line\n\n"
    )
    after = _day("2026-12-09", _entry("Nine entry", "nine line"))
    ours = _log(_day("2026-12-12", quoted), after, _OLDEST_DAY)
    theirs = _log(_day("2026-12-10", _THEIRS_ENTRY), _OLDEST_DAY)
    merge = _conflict(tmp_path, (_log(_OLDEST_DAY), ours, theirs))
    assert _hunks(merge) == 1
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-12", quoted),
            _day("2026-12-10", _THEIRS_ENTRY),
            after,
            _OLDEST_DAY,
        ),
        dates_in_order=False,
    )


def test_three_dates_on_one_side_merge_into_one_list_of_dates(tmp_path: Path) -> None:
    oldest = _day("2026-12-05", _entry("Fifth entry", "fifth line"))
    ours = _log(
        _day("2026-12-12", _entry("Twelve ours", "twelve ours line")),
        _day("2026-12-10", _OURS_ENTRY),
        _day("2026-12-08", _entry("Eight ours", "eight ours line")),
        oldest,
    )
    theirs = _log(
        _day("2026-12-11", _entry("Eleven theirs", "eleven theirs line")),
        _day("2026-12-10", _THEIRS_ENTRY),
        _day("2026-12-09", _entry("Nine theirs", "nine theirs line")),
        oldest,
    )
    merge = _conflict(tmp_path, (_log(oldest), ours, theirs))
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-12", _entry("Twelve ours", "twelve ours line")),
            _day("2026-12-11", _entry("Eleven theirs", "eleven theirs line")),
            _day("2026-12-10", _OURS_ENTRY, _THEIRS_ENTRY),
            _day("2026-12-09", _entry("Nine theirs", "nine theirs line")),
            _day("2026-12-08", _entry("Eight ours", "eight ours line")),
            oldest,
        ),
    )


def test_the_same_entry_on_both_sides_is_kept_twice(tmp_path: Path) -> None:
    """The tool keeps both sides and removes nothing: an entry both sides hold stays
    twice, and a person deletes the copy."""
    same = _entry("Same entry", "same line")
    base, _, _ = _same_date_fixture()
    ours = _log(_day("2026-12-10", same, _OURS_ENTRY, _BASE_ENTRY), _OLDER_DAY)
    theirs = _log(_day("2026-12-10", _THEIRS_ENTRY, same, _BASE_ENTRY), _OLDER_DAY)
    merge = _conflict(tmp_path, (base, ours, theirs))
    assert _hunks(merge) == 1
    text = _assert_resolved(merge, _run_tool(merge))
    assert text.count("### Same entry") == 2
    assert text.count("- same line") == 2


@pytest.mark.parametrize("where", ["in the hunk", "below the hunk"])
def test_a_marker_like_line_in_an_entry_is_refused(tmp_path: Path, where: str) -> None:
    underlined = "### Setext\n=======\n- underlined line\n\n"
    quoted = "### Quoted\n>>>>>>> a marker, quoted\n- quoted line\n\n"
    older = _OLDER_DAY if where == "in the hunk" else _day("2026-12-09", quoted)
    ours_entry = underlined if where == "in the hunk" else _OURS_ENTRY
    merge = _conflict(
        tmp_path,
        (
            _log(_day("2026-12-10", _BASE_ENTRY), older),
            _log(_day("2026-12-10", ours_entry, _BASE_ENTRY), older),
            _log(_day("2026-12-10", _THEIRS_ENTRY, _BASE_ENTRY), older),
        ),
    )
    _refuse(merge, "not-one-hunk")


def test_markers_in_the_wrong_order_are_refused(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    wrong = "## 2026-12-10\n\n>>>>>>> side\n### A\n=======\n### B\n<<<<<<< HEAD\n"
    _write(repo, _NAME, wrong)
    file = repo.path / _NAME
    _assert_refused(
        _tool([_NAME], cwd=repo.path, env=repo.env),
        "not-one-hunk",
        file,
        wrong.encode("utf-8"),
    )


def test_a_hunk_whose_dates_do_not_fit_under_the_heading_above_it_is_refused(
    tmp_path: Path,
) -> None:
    twelfth = _day("2026-12-12", _entry("Twelfth entry", "twelfth line"))
    merge = _conflict(
        tmp_path,
        (
            _log(twelfth, _OLDEST_DAY),
            _log(twelfth, _day("2026-12-13", _OURS_ENTRY), _OLDEST_DAY),
            _log(twelfth, _day("2026-12-10", _THEIRS_ENTRY), _OLDEST_DAY),
        ),
    )
    assert "twelfth line\n\n<<<<<<< " in merge.file.read_text(encoding="utf-8")
    _refuse(merge, "dates-out-of-order")


def test_the_old_text_below_a_resolved_hunk_is_untouched(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _same_date_fixture())
    below = merge.file.read_bytes().split(b">>>>>>> side\n", 1)[1]
    assert below.startswith(b"\n### Base entry")
    assert _run_tool(merge).returncode == 0
    assert merge.file.read_bytes().endswith(below)


def test_a_same_date_conflict_outside_a_merge_is_refused(tmp_path: Path) -> None:
    """Without index stages the same-date rule cannot prove its result, so it refuses:
    in a folder that is no repository, and in a repository with no merge in progress."""
    merge = _conflict(tmp_path / "merged", _same_date_fixture())
    conflicted = merge.file.read_bytes()
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / _NAME).write_bytes(conflicted)
    _assert_refused(
        _tool([_NAME], cwd=plain, env=merge.repo.env),
        "no-stages",
        plain / _NAME,
        conflicted,
    )
    committed = _init_repo(tmp_path / "committed")
    _write(committed, _NAME, conflicted.decode("utf-8"))
    _commit(committed, "a file that holds markers, with no merge in progress")
    _assert_refused(
        _tool([_NAME], cwd=committed.path, env=committed.env),
        "no-stages",
        committed.path / _NAME,
        conflicted,
    )


def test_a_by_date_conflict_needs_no_merge_in_progress(tmp_path: Path) -> None:
    merge = _conflict(tmp_path / "merged", _by_date_fixture())
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / _NAME).write_bytes(merge.file.read_bytes())
    result = _tool([_NAME], cwd=plain, env=merge.repo.env)
    assert result.returncode == 0, result.stderr
    resolved = (plain / _NAME).read_text(encoding="utf-8")
    assert not _MARKER.search(resolved)
    assert resolved.index("ours line") < resolved.index("theirs line")


def test_without_git_on_the_path_one_rule_refuses_and_the_other_runs(
    tmp_path: Path,
) -> None:
    no_git = tmp_path / "no-git"
    no_git.mkdir()
    same = _conflict(tmp_path / "same", _same_date_fixture())
    before = same.file.read_bytes()
    env = {**same.repo.env, "PATH": str(no_git)}
    _assert_refused(
        _tool([_NAME], cwd=same.repo.path, env=env), "no-stages", same.file, before
    )
    by_date = _conflict(tmp_path / "by-date", _by_date_fixture())
    env = {**by_date.repo.env, "PATH": str(no_git)}
    result = _tool([_NAME], cwd=by_date.repo.path, env=env)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("cwd", "argument"),
    [
        ("", _AWKWARD),
        ("docs/my logs", "change log [1].md"),
        ("docs", "../docs/my logs/change log [1].md"),
        ("", "ABSOLUTE"),
    ],
)
def test_a_name_with_a_space_resolves_from_the_root_a_subfolder_or_an_absolute_path(
    tmp_path: Path, cwd: str, argument: str
) -> None:
    merge = _conflict(tmp_path, _same_date_fixture(), name=_AWKWARD)
    target = str(merge.file) if argument == "ABSOLUTE" else argument
    folder = tmp_path if argument == "ABSOLUTE" else merge.repo.path / cwd
    _assert_resolved(merge, _tool([target], cwd=folder, env=merge.repo.env))


@pytest.mark.parametrize("trailing", ["", "  "])
def test_both_sides_starting_a_new_date_share_its_heading_above_the_hunk(
    tmp_path: Path, trailing: str
) -> None:
    """The usual case: the date is new in both sides, so its heading is on both sides of
    the index stages but not in the base, and it must count once. A heading may end in
    spaces."""

    def dated(entry: str) -> str:
        return _log(_day("2026-12-10", entry), _OLDER_DAY).replace(
            "## 2026-12-10\n", f"## 2026-12-10{trailing}\n"
        )

    merge = _conflict(
        tmp_path, (_log(_OLDER_DAY), dated(_OURS_ENTRY), dated(_THEIRS_ENTRY))
    )
    assert _hunks(merge) == 1
    assert f"## 2026-12-10{trailing}\n\n<<<<<<< " in merge.file.read_text(
        encoding="utf-8"
    )
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=dated(_OURS_ENTRY + _THEIRS_ENTRY),
    )


def test_extra_blank_lines_at_the_end_of_ours_do_not_double_the_gap(
    tmp_path: Path,
) -> None:
    base, _, theirs = _same_date_fixture()
    ours = _log(_day("2026-12-10", _OURS_ENTRY + "\n", _BASE_ENTRY), _OLDER_DAY)
    merge = _conflict(tmp_path, (base, ours, theirs))
    assert "- ours line\n\n=======" in merge.file.read_text(encoding="utf-8")
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-10", _OURS_ENTRY, _THEIRS_ENTRY, _BASE_ENTRY), _OLDER_DAY
        ),
    )


def test_longer_runs_of_marker_characters_are_not_markers(tmp_path: Path) -> None:
    underlined = (
        "### Underlined entry\nTitle\n========\n>>>>>>>> not a marker\n"
        "<<<<<<<< nor this\n- plain line\n\n"
    )
    base, _, theirs = _same_date_fixture()
    ours = _log(_day("2026-12-10", underlined, _BASE_ENTRY), _OLDER_DAY)
    merge = _conflict(tmp_path, (base, ours, theirs))
    assert _hunks(merge) == 1
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-10", underlined, _THEIRS_ENTRY, _BASE_ENTRY), _OLDER_DAY
        ),
    )


@pytest.mark.parametrize(
    "first", ["Intro paragraph.", "#### Subheading", "- A bullet."]
)
def test_text_under_a_date_heading_is_not_an_entry(tmp_path: Path, first: str) -> None:
    def dated(opening: str) -> str:
        return _log(_day("2026-12-10", opening + "\n\n", _BASE_ENTRY), _OLDER_DAY)

    merge = _conflict(
        tmp_path, (dated(first), dated(f"{first} Ours."), dated(f"{first} Theirs."))
    )
    assert _hunks(merge) == 1
    assert "## 2026-12-10\n\n<<<<<<< " in merge.file.read_text(encoding="utf-8")
    _refuse(merge, "no-shape")


def test_entries_above_the_first_date_heading_are_refused(tmp_path: Path) -> None:
    def top(entry: str) -> str:
        return _log(entry, _day("2026-12-10", _BASE_ENTRY), _OLDER_DAY)

    merge = _conflict(
        tmp_path,
        (
            _log(_day("2026-12-10", _BASE_ENTRY), _OLDER_DAY),
            top(_OURS_ENTRY),
            top(_THEIRS_ENTRY),
        ),
    )
    assert "---\n\n<<<<<<< " in merge.file.read_text(encoding="utf-8")
    _refuse(merge, "no-shape")


@pytest.mark.parametrize("bad_side", ["ours", "theirs"])
def test_a_side_that_holds_one_date_twice_is_refused(
    tmp_path: Path, bad_side: str
) -> None:
    twice = _log(
        _day("2026-12-10", _OURS_ENTRY),
        _day("2026-12-10", _entry("Second ten entry", "second ten line")),
        _OLDEST_DAY,
    )
    other = _log(_day("2026-12-11", _THEIRS_ENTRY), _OLDEST_DAY)
    merge = _conflict(tmp_path, _sides(bad_side, twice, other))
    assert _hunks(merge) == 1
    _refuse(merge, "dates-not-descending")


@pytest.mark.parametrize(
    ("lines", "edited_line"),
    [
        (["alpha", "beta", "gamma", "delta"], 0),
        (["alpha", "beta", "gamma", "delta"], 1),
        (["", "alpha", "beta", "gamma"], 1),
    ],
)
def test_a_hunk_at_the_top_of_the_file_is_refused(
    tmp_path: Path, lines: list[str], edited_line: int
) -> None:
    """With no line, or one line (even a blank one), above the hunk there is no date
    heading above it."""

    def edited(suffix: str) -> str:
        changed = [*lines]
        changed[edited_line] += suffix
        return "\n".join(changed) + "\n"

    merge = _conflict(
        tmp_path, ("\n".join(lines) + "\n", edited(", ours"), edited(", theirs"))
    )
    assert _hunks(merge) == 1
    _refuse(merge, "no-shape")


def test_a_line_deleted_by_hand_before_the_run_is_caught_by_the_stage_proof(
    tmp_path: Path,
) -> None:
    merge = _conflict(tmp_path, _same_date_fixture())
    merge.file.write_text(
        merge.file.read_text(encoding="utf-8").replace("- older line\n", ""),
        encoding="utf-8",
    )
    _refuse(merge, "stages-disagree")


def _stages(merge: _Merge) -> list[str]:
    listed = _git_ok(merge.repo, "ls-files", "--unmerged", "--", merge.name)
    return [line.split()[2] for line in listed.splitlines()]


def test_a_date_heading_added_by_hand_is_caught_by_the_stage_proof(
    tmp_path: Path,
) -> None:
    """A new heading, older than every other, keeps the dates in order and adds no entry
    line: only the stage proof sees that neither side holds it."""
    merge = _conflict(tmp_path, _same_date_fixture())
    with merge.file.open("a", encoding="utf-8", newline="") as handle:
        handle.write("\n## 2026-12-01\n")
    _refuse(merge, "stages-disagree")


def test_an_index_with_no_theirs_version_is_refused(tmp_path: Path) -> None:
    """No merge leaves markers in a file whose index holds no theirs stage; a person can
    make that state, and the tool must not read the missing stage as an empty one."""
    merge = _conflict(tmp_path, _same_date_fixture())
    listed = _git_ok(merge.repo, "ls-files", "--unmerged", "--", merge.name)
    kept = [line for line in listed.splitlines() if line.split()[2] != "3"]
    removal = f"0 {'0' * 40}\t{merge.name}\n"
    done = _run(
        ["git", "update-index", "--index-info"],
        cwd=merge.repo.path,
        env=merge.repo.env,
        stdin=removal + "".join(f"{line}\n" for line in kept),
    )
    assert done.returncode == 0, done.stderr
    assert _stages(merge) == ["1", "2"]
    _refuse(merge, "no-stages")


def test_an_add_add_conflict_has_no_base_stage_and_still_resolves(
    tmp_path: Path,
) -> None:
    ours = _day("2026-12-10", _OURS_ENTRY).rstrip("\n") + "\n"
    theirs = _day("2026-12-10", _THEIRS_ENTRY).rstrip("\n") + "\n"
    merge = _conflict(tmp_path, (None, ours, theirs))
    assert _stages(merge) == ["2", "3"]
    assert _hunks(merge) == 1
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_day("2026-12-10", _OURS_ENTRY, _THEIRS_ENTRY).rstrip("\n") + "\n",
    )


def test_an_add_add_conflict_with_shared_text_is_refused_by_the_stage_proof(
    tmp_path: Path,
) -> None:
    """Both sides added the preamble, which git keeps once outside the hunk; the stage
    proof counts it for both sides, so it refuses: the safe direction."""
    ours = _log(_day("2026-12-10", _OURS_ENTRY))
    theirs = _log(_day("2026-12-10", _THEIRS_ENTRY))
    merge = _conflict(tmp_path, (None, ours, theirs))
    assert _stages(merge) == ["2", "3"]
    assert _hunks(merge) == 1
    _refuse(merge, "stages-disagree")


@pytest.mark.skipif(os.name == "nt", reason="the plant is a POSIX shell script")
def test_git_is_started_from_the_path_and_never_from_the_current_folder(
    tmp_path: Path,
) -> None:
    """An empty PATH entry makes a bare `git` start the file beside the log, the hazard
    `find_program` exists for: a `git` planted there must not run."""
    merge = _conflict(tmp_path, _same_date_fixture())
    plant = merge.repo.path / "git"
    plant.write_text(
        "#!/bin/sh\necho ran > planted-git-ran\nexit 1\n", encoding="utf-8"
    )
    plant.chmod(0o755)
    env = {**merge.repo.env, "PATH": os.pathsep + merge.repo.env["PATH"]}
    result = _tool([_NAME], cwd=merge.repo.path, env=env)
    assert result.returncode == 0, result.stderr
    assert not (merge.repo.path / "planted-git-ran").exists()


def test_a_hunk_after_a_line_of_text_under_a_date_heading_is_refused(
    tmp_path: Path,
) -> None:
    def day(*entries: str) -> str:
        return "## 2026-12-10\nIntro line\n" + "".join(entries)

    base = _log(day(_BASE_ENTRY), _OLDER_DAY)
    ours = _log(day(_OURS_ENTRY, _BASE_ENTRY), _OLDER_DAY)
    theirs = _log(day(_THEIRS_ENTRY, _BASE_ENTRY), _OLDER_DAY)
    merge = _conflict(tmp_path, (base, ours, theirs))
    assert "Intro line\n<<<<<<< " in merge.file.read_text(encoding="utf-8")
    _refuse(merge, "no-shape")


def test_a_heading_of_theirs_followed_at_once_by_an_entry_still_gets_a_blank_line(
    tmp_path: Path,
) -> None:
    ours = _log(_day("2026-12-10", _OURS_ENTRY), _OLDEST_DAY)
    theirs = _log(
        _day("2026-12-13", _NEWEST_ENTRY),
        _day("2026-12-10", _THEIRS_ENTRY).replace(
            "## 2026-12-10\n\n", "## 2026-12-10\n"
        ),
        _OLDEST_DAY,
    )
    merge = _conflict(tmp_path, (_log(_OLDEST_DAY), ours, theirs))
    assert _hunks(merge) == 1
    _assert_resolved(
        merge,
        _run_tool(merge),
        expected=_log(
            _day("2026-12-13", _NEWEST_ENTRY),
            _day("2026-12-10", _OURS_ENTRY, _THEIRS_ENTRY),
            _OLDEST_DAY,
        ),
    )


@pytest.mark.parametrize("dated_side", ["ours", "theirs"])
def test_one_side_of_dated_sections_and_one_of_undated_entries_is_refused(
    tmp_path: Path, dated_side: str
) -> None:
    dated = _log(_day("2026-12-11", _THEIRS_ENTRY), _OLDEST_DAY)
    undated = _log(_OURS_ENTRY, _OLDEST_DAY)
    texts = (
        (_log(_OLDEST_DAY), dated, undated)
        if dated_side == "ours"
        else (_log(_OLDEST_DAY), undated, dated)
    )
    merge = _conflict(tmp_path, texts)
    assert _hunks(merge) == 1
    _refuse(merge, "no-shape")


def test_in_a_rebase_the_branch_rebased_onto_comes_first(tmp_path: Path) -> None:
    """Git calls the branch being rebased onto `ours` (the `HEAD` side), so the tool puts
    its entries first: rebasing a layer onto the layer below puts the layer below's
    entries above the layer's own, the opposite of a merge of the layer below into it."""
    merge = _conflict(tmp_path, _same_date_fixture(), rebase=True)
    text = _assert_resolved(merge, _run_tool(merge))
    assert text.index("ours line") < text.index("theirs line")


def test_a_file_that_is_not_utf8_is_refused(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _same_date_fixture())
    merge.file.write_bytes(merge.file.read_bytes() + b"\xff\xfe\n")
    _refuse(merge, "not-text")


def test_a_file_with_both_line_endings_is_refused(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _same_date_fixture())
    merge.file.write_bytes(merge.file.read_bytes().replace(b"\n", b"\r\n", 1))
    _refuse(merge, "mixed-line-endings")


def test_a_wrong_number_of_arguments_or_a_missing_file_exits_2(tmp_path: Path) -> None:
    env = _isolated_env(tmp_path)
    (tmp_path / "one.md").write_text("no marker here\n", encoding="utf-8")
    for arguments in ([], ["one.md", "two.md"], ["missing.md"]):
        result = _tool(arguments, cwd=tmp_path, env=env)
        assert result.returncode == 2, result.stderr
        assert result.stderr
        assert not result.stderr.startswith("REFUSE")
