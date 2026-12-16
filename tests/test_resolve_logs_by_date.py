"""The log resolver, run as a maintainer runs it: on one file a real merge left conflicted.

Every case commits three versions of a log in a throwaway repository, stops at the conflict a
real `git merge` (or `git rebase`) leaves, runs `tests/resolve_logs_by_date.py` as a child
process and reads the file back, so markers, line endings and index stages are git's own. The
one exception is TC-02d: no input file can trigger the line-count check, so it is called with
planted lists.

* **A resolved case** compares the whole file with the log a person would have written, and
  counts every (date, entry, line) place against ours plus theirs less the base (`_differences`), with
  code of its own, so that neither the tool nor a wrong expectation is trusted alone.
* **A refused case** checks the exit status, the code after `REFUSE` (a crash exits 1 too) and
  that the file is byte-identical. The codes are written out here, not imported: they are the
  contract. If the tool resolves such a case, the failure shows the pairs and the file.
* **Isolation.** git and the tool run with no `GIT_*` variable of the outer process, a global
  configuration that empties the user's attributes and excludes files, an empty system
  configuration, and a ceiling above the repository.
"""

import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from resolve_logs_by_date import Refusal, check_lines

_TOOL = Path(__file__).resolve().with_name("resolve_logs_by_date.py")
_NAME = "CHANGELOG.md"
_TIMEOUT_SECONDS = 120
_PREAMBLE = "# Test log\n\nNewest first.\n\n---\n\n"
_POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="needs a POSIX shell or mode")

_Place = tuple[str, str, str]  # a date heading, an entry's heading and a line
# The base (None: the file is new on both sides), ours and theirs.
_Versions = tuple[str | None, str, str]


@dataclass(frozen=True)
class _Result:
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class _Merge:
    """A repository stopped at a conflict in the log `name`."""

    repo: Path
    env: dict[str, str]
    name: str
    versions: _Versions

    @property
    def file(self) -> Path:
        return self.repo / self.name


def _run(
    argv: Sequence[str], *, cwd: Path, env: dict[str, str], stdin: str = ""
) -> _Result:
    done = subprocess.run(
        list(argv),
        cwd=cwd,
        env=env,
        input=stdin.encode(),
        capture_output=True,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    out, err = (text.decode(errors="replace") for text in (done.stdout, done.stderr))
    return _Result(done.returncode, out, err)


def _git(merge: _Merge, *argv: str, stdin: str = "") -> str:
    done = _run(["git", *argv], cwd=merge.repo, env=merge.env, stdin=stdin)
    assert done.returncode == 0, f"fixture `git {argv}`: {done.stderr}"
    return done.stdout


def _tool(
    merge: _Merge, *arguments: str, cwd: Path | None = None, path: str | None = None
) -> _Result:
    """The tool on the log, or on `arguments`, started in `cwd` and with `path` as PATH."""
    return _run(
        [sys.executable, "-B", str(_TOOL), *(arguments or [merge.name])],
        cwd=cwd or merge.repo,
        env=merge.env if path is None else {**merge.env, "PATH": path},
    )


def _conflict(
    folder: Path,
    versions: _Versions,
    *,
    name: str = _NAME,
    eol: str = "\n",
    command: Sequence[str] = ("merge", "side"),
) -> _Merge:
    """Ours is committed on `main`, theirs on `side`; `command` must stop at a conflict. A
    `\\udcff` in a version is the byte ff, which is not UTF-8."""
    empty = folder / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    # An empty GIT_CONFIG_GLOBAL still leaves git's default attributes and excludes files under
    # the user's config home: one `*.md merge=union` line there turned 75 cases red.
    own = folder / "gitconfig-global"
    own.write_text(
        f'[core]\n\tattributesFile = "{empty.as_posix()}"\n'
        f'\texcludesFile = "{empty.as_posix()}"\n',
        encoding="utf-8",
    )
    env = {key: value for key, value in os.environ.items() if key[:4] != "GIT_"}
    env.update(
        GIT_CONFIG_GLOBAL=str(own),
        GIT_CONFIG_SYSTEM=str(empty),
        GIT_CEILING_DIRECTORIES=str(folder),
        PYTHONDONTWRITEBYTECODE="1",
    )
    merge = _Merge(folder / "repo", env, name, versions)
    merge.file.parent.mkdir(parents=True)

    def commit(text: str | None) -> None:
        if text is not None:
            data = text.replace("\n", eol).encode(errors="surrogateescape")
            merge.file.write_bytes(data)
        _git(merge, "add", "-A")
        _git(merge, "commit", "-q", "--allow-empty", "-m", "a version of the log")

    base, ours, theirs = versions
    _git(merge, "init", "-q", "--initial-branch=main")
    _git(merge, "config", "user.name", "log test")
    _git(merge, "config", "user.email", "log-test@example.invalid")
    commit(base)
    _git(merge, "switch", "-q", "-c", "side")
    commit(theirs)
    _git(merge, "switch", "-q", "main")
    commit(ours)
    stopped = _run(["git", *command], cwd=merge.repo, env=env)
    assert stopped.returncode == 1, f"the fixture did not conflict: {stopped}"
    return merge


def _log(days: str) -> str:
    """`"13 Ours Base; 09 Old"` is a log with a section of 2026-12-13, which holds the entries
    `### Ours` and `### Base` of one line each, and a section of 2026-12-09."""
    text = _PREAMBLE
    for day in days.split("; "):
        date, *names = day.split()
        text += f"## 2026-12-{date}\n\n"
        text += "".join(f"### {name}\n- {name} line\n\n" for name in names)
    return text.rstrip("\n") + "\n"


def _logs(base: str, ours: str, theirs: str) -> _Versions:
    return _log(base), _log(ours), _log(theirs)


def _with(old: str, new: str, versions: _Versions) -> _Versions:
    """The versions with `old`, which one of them holds, replaced in each."""
    base, ours, theirs = (text or "" for text in versions)
    assert old in base + ours + theirs
    return base.replace(old, new), ours.replace(old, new), theirs.replace(old, new)


def _pairs(text: str) -> Counter[_Place]:
    """Every line that is not blank with the date heading and the `### ` line it stands under
    ("" above the first), and every date heading with "" for both."""
    top, *rest = re.split(r"^(## \d{4}-\d{2}-\d{2})[ \t]*$", text, flags=re.MULTILINE)
    found: Counter[_Place] = Counter()
    for heading, body in [("", top), *zip(rest[::2], rest[1::2], strict=True)]:
        found[(heading, "", "")] += 1
        entry = ""
        for line in filter(str.strip, body.split("\n")):
            entry = line if line.startswith("### ") else entry
            found[(heading, entry, line)] += 1
    return found


def _differences(merge: _Merge) -> dict[_Place, str]:
    """The pairs the file does not hold as often as ours plus theirs less the base; a date
    that is new on both sides is wanted once."""
    base, ours, theirs = (_pairs(text or "") for text in merge.versions)
    got = _pairs(merge.file.read_bytes().decode().replace("\r\n", "\n"))
    wrong: dict[_Place, str] = {}
    for pair in {*base, *ours, *theirs, *got}:
        want = ours[pair] + theirs[pair] - base[pair]
        if not pair[2]:
            want = min(want, 1)
        if got[pair] != want:
            wrong[pair] = f"held {got[pair]}, want {want}"
    return wrong


def _assert_resolved(
    merge: _Merge, result: _Result, want: str, eol: str = "\n"
) -> None:
    assert result.returncode == 0, result.stderr
    assert _differences(merge) == {}
    assert merge.file.read_bytes().decode() == want.replace("\n", eol)


def _assert_refused(
    merge: _Merge, code: str, *arguments: str, path: str | None = None
) -> None:
    name = arguments[0] if arguments else merge.name
    file = merge.repo / name
    before = file.read_bytes()
    result = _tool(merge, *arguments, path=path)
    if result.returncode == 0:
        pytest.fail(f"{result.stdout}{_differences(merge)}\n{merge.file.read_text()}")
    assert (result.returncode, result.stdout) == (1, ""), result.stderr
    assert result.stderr.startswith(f"REFUSE {code}: {Path(name)}: "), result.stderr
    assert file.read_bytes() == before


_SAME_DATE = _logs("10 Base; 09 Old", "10 Ours Base; 09 Old", "10 Theirs Base; 09 Old")
_SAME_DATE_WANT = _log("10 Ours Theirs Base; 09 Old")
_BY_DATE = _logs("08 Old", "10 Ours; 08 Old", "13 Newest; 10 Theirs; 08 Old")
_BY_DATE_WANT = _log("13 Newest; 10 Ours Theirs; 08 Old")
_NO_MARKERS = "<<<<<<<< a\n======= b\n========\n>>>>>>>> c"


# AC-01: one conflict of a real merge, and the log a person would write.


@pytest.mark.parametrize(
    ("versions", "want", "shared"),
    [
        pytest.param(_SAME_DATE, _SAME_DATE_WANT, 1, id="tc-01a"),
        pytest.param(_BY_DATE, _BY_DATE_WANT, 1, id="tc-01b"),
        pytest.param(
            _logs("08 Old", "13 A; 12 B; 10 C; 08 Old", "13 D; 11 E; 10 F; 08 Old"),
            _log("13 A D; 12 B; 11 E; 10 C F; 08 Old"),
            2,
            id="three-dates-a-side",
        ),
    ],
)
def test_tc_01_a_conflict_is_resolved_by_date(
    tmp_path: Path, versions: _Versions, want: str, shared: int
) -> None:
    merge = _conflict(tmp_path, versions)
    result = _tool(merge)
    _assert_resolved(merge, result, want)
    assert result.stdout == (
        f"resolved {_NAME}: merged by date, ours (HEAD) above theirs (side), "
        f"{shared} shared date(s)\n"
    )


@pytest.mark.parametrize(
    ("versions", "want"),
    [
        pytest.param(
            _logs("09 Old", "13 Ours; 12 Older; 09 Old", "13 Theirs; 09 Old"),
            _log("13 Ours Theirs; 12 Older; 09 Old"),
            id="ours-also-add-an-older-date",
        ),
        pytest.param(
            _logs("09 Old", "13 Ours; 09 Old", "13 Theirs; 12 Older; 09 Old"),
            _log("13 Ours Theirs; 12 Older; 09 Old"),
            id="theirs-also-add-an-older-date",
        ),
        # The blank line both sides end with stays below the conflict, so ours' section ends
        # on text where one of theirs follows it.
        pytest.param(
            _logs("09 Old", "13 Ours; 09 Old", "12 Theirs; 09 Old"),
            _log("13 Ours; 12 Theirs; 09 Old"),
            id="no-shared-date",
        ),
        pytest.param(
            _logs("13 Top; 10 Base", "13 Top; 10 Ours Base", "13 Top; 10 Theirs Base"),
            _log("13 Top; 10 Ours Theirs Base"),
            id="under-the-second-date",
        ),
        # Only ours left a blank line above its section.
        pytest.param(
            _with(
                "\n\n## 2026-12-10",
                "\n## 2026-12-10",
                _logs("13 Top", "13 Top; 11 Ours", "13 Top; 10 Theirs"),
            ),
            _log("13 Top; 11 Ours; 10 Theirs"),
            id="older-sections-at-the-end-of-the-log",
        ),
        pytest.param(
            _logs("10 A; 09 B; 08 C", "12 Ours; 10 A; 09 B; 08 C", "11 D; 10 A; 08 C"),
            _log("12 Ours; 11 D; 10 A; 08 C"),
            id="an-old-section-theirs-removed",
        ),
        pytest.param(
            _logs(
                "10 A; 09 B; 08 C", "11 D; 10 A; 08 C", "12 Theirs; 10 A; 09 B; 08 C"
            ),
            _log("12 Theirs; 11 D; 10 A; 08 C"),
            id="an-old-section-ours-removed",
        ),
        pytest.param(
            _with("12-10\n\n", "12-10 \t\n \n", _SAME_DATE),
            _SAME_DATE_WANT.replace("12-10\n\n", "12-10 \t\n \n").replace(
                "\n\n### Theirs", "\n \n### Theirs"
            ),
            id="blanks-after-the-date-and-on-the-blank-line",
        ),
        pytest.param(
            _with("- Ours line\n", "- Ours line\n\n", _SAME_DATE),
            _SAME_DATE_WANT,
            id="two-blank-lines-under-ours",
        ),
        pytest.param(
            _with("12-10\n\n### Theirs", "12-10\n### Theirs", _BY_DATE),
            _BY_DATE_WANT,
            id="no-blank-line-under-theirs-heading",
        ),
        pytest.param(
            _with("- Ours line", _NO_MARKERS, _SAME_DATE),
            _SAME_DATE_WANT.replace("- Ours line", _NO_MARKERS),
            id="lines-that-only-look-like-markers",
        ),
        pytest.param(
            _logs("10 Base", "10 Same Ours Base", "10 Theirs Same Base"),
            _log("10 Same Ours Theirs Same Base"),
            id="an-entry-both-sides-added-stays-twice",
        ),
        pytest.param(
            (
                None,
                _log("10 Ours").removeprefix(_PREAMBLE),
                _log("10 Theirs").removeprefix(_PREAMBLE),
            ),
            _log("10 Ours Theirs").removeprefix(_PREAMBLE),
            id="a-log-that-is-new-on-both-sides",
        ),
    ],
)
def test_the_resolved_log_is_the_one_a_person_would_write(
    tmp_path: Path, versions: _Versions, want: str
) -> None:
    merge = _conflict(tmp_path, versions)
    _assert_resolved(merge, _tool(merge), want)


@pytest.mark.parametrize(
    "quote",
    [
        pytest.param("  ```markdown\n## 2026-12-10\n  ```", id="backticks"),
        pytest.param("~~~\n## 2026-12-10\n~~~", id="tildes"),
        pytest.param("````\n```\n## 2026-12-10\n```\n````", id="a-longer-fence"),
        pytest.param("```\n~~~\n## 2026-12-10\n```", id="tildes-inside-backticks"),
        pytest.param("```\n```sh\n## 2026-12-10\n```", id="text-after-a-closing-run"),
        pytest.param("```code``` starts this line", id="inline-code"),
        pytest.param("- ```\n  code\n  ```", id="a-fence-that-starts-a-list-item"),
    ],
)
def test_only_a_heading_outside_a_code_fence_starts_a_section(
    tmp_path: Path, quote: str
) -> None:
    """Read as a heading, the quoted line would take theirs' entry into ours' example; a
    fence that is not seen to close would hide ours' second section."""
    versions = _logs("08 Old", "12 Quote; 09 Nine; 08 Old", "10 Theirs; 08 Old")
    merge = _conflict(tmp_path, _with("- Quote line", quote, versions))
    result = _tool(merge)
    assert result.returncode == 0, result.stderr
    want = _log("12 Quote; 10 Theirs; 09 Nine; 08 Old").replace("- Quote line", quote)
    assert merge.file.read_bytes().decode() == want


# AC-02: refusals.


@pytest.mark.parametrize(
    ("code", "versions"),
    [
        pytest.param(
            "not-one-hunk",
            _logs("10 A; 08 Old", "10 Ours A; 08 Edit", "10 Theirs A; 08 Other"),
            id="tc-02a-two-conflicts",
        ),
        pytest.param(
            "not-one-hunk",
            _with("- Ours line", "Title\n=======", _SAME_DATE),
            id="a-line-like-a-marker-in-the-conflict",
        ),
        pytest.param(
            "not-one-hunk",
            _with("- Old line", ">>>>>>> quoted", _SAME_DATE),
            id="a-line-like-a-marker-below-the-conflict",
        ),
        pytest.param(
            "no-shape",
            ("one\ntwo\n", "one, ours\ntwo\n", "one, theirs\ntwo\n"),
            id="tc-02b-no-dated-sections",
        ),
        pytest.param(
            "no-shape",
            _with(
                "## 2026-12-12\n\n", "", _logs("08 Old", "12 A; 08 Old", "11 B; 08 Old")
            ),
            id="ours-above-the-first-date",
        ),
        pytest.param(
            "no-shape",
            _with(
                "## 2026-12-12\n\n", "", _logs("08 Old", "11 B; 08 Old", "12 A; 08 Old")
            ),
            id="theirs-above-the-first-date",
        ),
        pytest.param(
            "no-shape",
            _with("12-10\n\n", "12-10\nIntro\n", _SAME_DATE),
            id="text-between-the-date-and-the-conflict",
        ),
        pytest.param(
            "no-shape",
            _with(
                "### Edit\n",
                "### Base\n",
                _logs("10 Base; 08 Old", "10 Edit; 08 Old", "10; 08 Old"),
            ),
            id="theirs-deleted-what-ours-edited",
        ),
        pytest.param(
            "no-shape",
            _with(
                "### Edit\n",
                "### Base\n",
                _logs("10 Base; 08 Old", "10; 08 Old", "10 Edit; 08 Old"),
            ),
            id="ours-deleted-what-theirs-edited",
        ),
        # Theirs' text would become a part of ours' last entry.
        pytest.param(
            "no-shape",
            _with("### Theirs\n", "Intro.\n\n### Theirs\n", _BY_DATE),
            id="text-above-the-entries-of-a-shared-date",
        ),
        # Theirs' entry would stand under ours' "(evening)".
        pytest.param(
            "no-shape",
            _with(
                "12-11",
                "12-12 (evening)",
                _logs("08 Old", "12 A; 11 B; 08 Old", "12 C; 08 Old"),
            ),
            id="another-heading-in-ours",
        ),
        pytest.param(
            "no-shape",
            _with(
                "## 2026-12-11",
                "# Part two",
                _logs("08 Old", "12 C; 08 Old", "12 A; 11 B; 08 Old"),
            ),
            id="another-heading-in-theirs",
        ),
        pytest.param(
            "no-shape",
            _with(
                "## 2026-12-11",
                "  ## 2026-12-11",
                _logs("08 Old", "12 A; 11 B; 08 Old", "12 C; 08 Old"),
            ),
            id="an-indented-date",
        ),
        pytest.param(
            "no-shape",
            (
                "```\n\n```\n",
                "```\n## 2026-12-12\n\n```\n",
                "```\n## 2026-12-13\n\n```\n",
            ),
            id="a-conflict-inside-a-code-fence",
        ),
        pytest.param(
            "dates-not-descending",
            _logs("08 Old", "09 A; 10 Ours; 08 Old", "11 Theirs; 08 Old"),
            id="tc-02c-ours-ascend",
        ),
        pytest.param(
            "dates-not-descending",
            _logs("08 Old", "11 Ours; 08 Old", "09 A; 10 Theirs; 08 Old"),
            id="tc-02c-theirs-ascend",
        ),
        pytest.param(
            "dates-not-descending",
            _logs("08 Old", "11 Ours; 08 Old", "10 A; 10 Theirs; 08 Old"),
            id="one-date-twice-in-theirs",
        ),
        pytest.param(
            "dates-not-descending",
            _logs("10 Base", "12 Ours; 10 A; 10 Base", "11 Theirs; 10 Base"),
            id="tc-02e-a-date-that-also-stands-below-the-conflict",
        ),
        pytest.param(
            "dates-not-descending",
            _logs("12 Top; 08 Old", "12 Top; 13 Ours; 08 Old", "12 Top; 10 A; 08 Old"),
            id="a-date-newer-than-the-section-above-the-conflict",
        ),
        # Only the index stages show what is wrong from here on.
        pytest.param(
            "stages-disagree",
            _with(
                "- New line",
                "- Base line",
                _logs("10 Base", "10 Ours Base", "10 Theirs New"),
            ),
            id="an-entry-theirs-renamed",
        ),
        pytest.param(
            "stages-disagree",
            _with(
                "Mine line",
                "Base line",
                _with(
                    "Yours line",
                    "Base line",
                    _logs("10 Base", "12 A; 10 Mine", "13 B; 10 Yours"),
                ),
            ),
            id="an-entry-both-sides-renamed",
        ),
        pytest.param(
            "stages-disagree",
            _logs("10 Base; 08 Old", "12 Ours; 08 Old", "13 Theirs; 10 Base; 08 Old"),
            id="a-section-ours-deleted",
        ),
        pytest.param(
            "stages-disagree",
            _logs("10 Base; 08 Old", "12 Ours; 10 Base; 08 Old", "13 Base; 08 Old"),
            id="a-section-theirs-dated-anew",
        ),
        pytest.param(
            "stages-disagree",
            _logs("08 Base", "12 Ours; 08 Base", "10 Theirs; 07 Base"),
            id="a-section-theirs-dated-earlier",
        ),
        pytest.param(
            "stages-disagree",
            _logs("10 Base", "10 Ours; 07 Base", "10 Theirs; 09 Base"),
            id="an-entry-each-side-moved-to-another-date",
        ),
        pytest.param(
            "stages-disagree",
            _with(
                " line\n",
                " line\n- End\n",
                _logs("08 Old", "13 Ours; 08 Old", "12 Theirs; 08 Old"),
            ),
            id="a-last-line-both-sides-share",
        ),
        # The same, and both sides took that line out of an older entry of the date, so the
        # date alone holds it as often as it should.
        pytest.param(
            "stages-disagree",
            (
                _log("10 Old") + "- Same\n",
                _log("10 Ours Old").replace("Ours line", "Ours line\n- Same"),
                _log("10 Theirs Old").replace("Theirs line", "Theirs line\n- Same"),
            ),
            id="a-last-line-both-sides-share-and-took-from-an-older-entry",
        ),
        pytest.param(
            "stages-disagree",
            (_log("10 Base; 09 Old").replace("Old line", "\udcff"), *_SAME_DATE[1:]),
            id="a-base-that-is-not-utf-8",
        ),
        # Git keeps the preamble once, and the proof wants it once for each side.
        pytest.param(
            "stages-disagree",
            (None, _log("10 Ours"), _log("10 Theirs")),
            id="a-preamble-that-is-new-on-both-sides",
        ),
    ],
)
def test_tc_02_a_conflict_the_rule_does_not_fit_is_refused(
    tmp_path: Path, code: str, versions: _Versions
) -> None:
    _assert_refused(_conflict(tmp_path, versions), code)


def test_an_entry_one_side_renamed_and_the_other_changed_is_refused_naming_it(
    tmp_path: Path,
) -> None:
    """Outside the conflict git merges the rename and the new line; the result is right, but
    the proof keys a line by its entry's title, so it refuses and names the entry."""
    base, ours, theirs = _logs("10 Top Old", "10 Ours Top Old", "10 Theirs Top Old")
    merge = _conflict(
        tmp_path,
        (
            base,
            ours.replace("### Old\n", "### Older\n"),
            theirs.replace("- Old line\n", "- Old line\n- Fourth\n"),
        ),
    )
    _assert_refused(merge, "stages-disagree")
    message = _tool(merge).stderr
    assert "entry '### Old'" in message, message
    assert "'- Fourth'" in message, message


def test_the_tests_own_counter_tells_two_entries_of_one_date_apart() -> None:
    """The planted positive for the counter's entry key: the same lines under one date, one of
    them moved to the other entry."""
    kept = "## 2026-12-10\n\n### A\n- x\n\n### B\n- y\n"
    moved = "## 2026-12-10\n\n### A\n\n### B\n- y\n- x\n"
    assert sorted(line for _, _, line in _pairs(kept).elements()) == sorted(
        line for _, _, line in _pairs(moved).elements()
    )
    assert _pairs(kept) != _pairs(moved)


def test_tc_02d_the_line_count_check_refuses_a_lost_and_a_doubled_line() -> None:
    ours = ["## 2026-12-10", "", "### Ours", "- Ours line"]
    theirs = ["## 2026-12-10", "", "### Theirs", "- Theirs line"]
    kept = [*ours, "", *theirs[2:]]
    shared = ["## 2026-12-10"]
    check_lines(kept, ours, theirs, shared)  # the control: a faithful merge passes
    for planted in (kept[:-1], [*kept, "- Theirs line"], [*kept, "## 2026-12-10"]):
        with pytest.raises(Refusal) as refusal:
            check_lines(planted, ours, theirs, shared)
        assert refusal.value.reason.value == "lines-lost"


# AC-03.


def test_tc_03_a_file_with_no_conflict_marker_is_refused(tmp_path: Path) -> None:
    """So a second run on a resolved file changes nothing."""
    merge = _conflict(tmp_path, _SAME_DATE)
    _assert_resolved(merge, _tool(merge), _SAME_DATE_WANT)
    _assert_refused(merge, "no-conflict")


# What git writes.


@pytest.mark.parametrize(
    ("versions", "want"), [(_SAME_DATE, _SAME_DATE_WANT), (_BY_DATE, _BY_DATE_WANT)]
)
def test_crlf_and_a_missing_last_newline_are_kept(
    tmp_path: Path, versions: _Versions, want: str
) -> None:
    base, ours, theirs = ((text or "").removesuffix("\n") for text in versions)
    merge = _conflict(tmp_path, (base, ours, theirs), eol="\r\n")
    _assert_resolved(merge, _tool(merge), want.removesuffix("\n"), eol="\r\n")


@pytest.mark.parametrize("style", ["diff3", "zdiff3"])
def test_a_conflict_with_a_base_part_is_refused_with_the_way_out(
    tmp_path: Path, style: str
) -> None:
    command = ("-c", f"merge.conflictStyle={style}", "merge", "side")
    merge = _conflict(tmp_path, _SAME_DATE, command=command)
    _assert_refused(merge, "diff3-style")
    _git(merge, "checkout", "--conflict=merge", "--", _NAME)  # what the message says
    _assert_resolved(merge, _tool(merge), _SAME_DATE_WANT)


def test_in_a_rebase_the_branch_rebased_onto_comes_first(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _SAME_DATE, command=("rebase", "main", "side"))
    _assert_resolved(merge, _tool(merge), _SAME_DATE_WANT)


# What a person does to the file, and where the tool is run from.


@pytest.mark.parametrize(
    ("code", "old", "new"),
    [
        pytest.param("stages-disagree", b"# Test log\n", b"", id="a-line-deleted"),
        pytest.param(
            "stages-disagree", b"- Old line\n", b"\n## 2026-12-01\n", id="a-date-added"
        ),
        pytest.param("not-one-hunk", b">>>>>>> side\n", b"", id="a-marker-deleted"),
        pytest.param("not-text", b"- Old", b"- \xff", id="not-utf-8"),
        pytest.param("mixed-line-endings", b"log\n", b"log\r\n", id="one-crlf"),
    ],
)
def test_a_file_changed_by_hand_is_refused(
    tmp_path: Path, code: str, old: bytes, new: bytes
) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    before = merge.file.read_bytes()
    assert before.count(old) == 1
    merge.file.write_bytes(before.replace(old, new))
    _assert_refused(merge, code)


def test_markers_in_the_wrong_order_are_refused(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    merge.file.write_text("## 2026-12-10\n>>>>>>> side\n=======\n<<<<<<< HEAD\n")
    _assert_refused(merge, "not-one-hunk")


@pytest.mark.parametrize("started_in", ["the root", "its folder", "another folder"])
def test_a_name_with_spaces_and_brackets_resolves_from_any_folder(
    tmp_path: Path, started_in: str
) -> None:
    merge = _conflict(tmp_path, _SAME_DATE, name="docs/my logs/change log [1].md")
    if started_in == "the root":
        result = _tool(merge)
    elif started_in == "its folder":
        result = _tool(merge, merge.file.name, cwd=merge.file.parent)
    else:
        result = _tool(merge, str(merge.file), cwd=tmp_path)
    _assert_resolved(merge, result, _SAME_DATE_WANT)


def test_without_git_a_repository_or_an_open_merge_it_refuses(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    _assert_refused(merge, "no-stages", path=str(tmp_path / "no-git"))
    outside = tmp_path / _NAME
    outside.write_bytes(merge.file.read_bytes())
    _assert_refused(merge, "no-stages", str(outside))
    _git(merge, "commit", "-q", "-a", "-m", "the markers, committed")
    _assert_refused(merge, "no-stages")


@pytest.mark.parametrize("missing", ["2", "3"])
def test_an_index_without_ours_or_theirs_is_refused(
    tmp_path: Path, missing: str
) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    stages = _git(merge, "ls-files", "--unmerged").splitlines(keepends=True)
    kept = [line for line in stages if line.split()[2] != missing]
    zeros = "0" * len(_git(merge, "rev-parse", "HEAD").strip())  # SHA-1 or SHA-256
    removal = f"0 {zeros}\t{_NAME}\n"
    _git(merge, "update-index", "--index-info", stdin=removal + "".join(kept))
    _assert_refused(merge, "no-stages")


def test_a_stage_git_cannot_read_is_refused(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    blob = _git(merge, "rev-parse", f":1:{_NAME}").strip()
    stored = merge.repo / ".git" / "objects" / blob[:2] / blob[2:]
    stored.chmod(0o644)  # Windows deletes no read-only file
    stored.unlink()
    _assert_refused(merge, "no-stages")


@_POSIX_ONLY
def test_git_is_never_started_from_the_current_folder(tmp_path: Path) -> None:
    """An empty PATH entry makes a bare `git` start the file beside the log."""
    merge = _conflict(tmp_path, _SAME_DATE)
    plant = merge.repo / "git"
    plant.write_text("#!/bin/sh\necho ran > planted-git-ran\nexit 1\n")
    plant.chmod(0o755)
    result = _tool(merge, path=os.pathsep + merge.env["PATH"])
    _assert_resolved(merge, result, _SAME_DATE_WANT)
    assert not (merge.repo / "planted-git-ran").exists()


@_POSIX_ONLY
def test_the_file_keeps_its_mode(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    merge.file.chmod(0o755)
    _assert_resolved(merge, _tool(merge), _SAME_DATE_WANT)
    assert merge.file.stat().st_mode & 0o777 == 0o755


@_POSIX_ONLY
def test_a_failed_write_names_the_command_that_brings_the_conflict_back(
    tmp_path: Path,
) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    no_room = 'ulimit -f 0; exec "$0" -B "$1" "$2"'
    argv = ["sh", "-c", no_room, sys.executable, str(_TOOL), _NAME]
    result = _run(argv, cwd=merge.repo, env=merge.env)
    assert (result.returncode, result.stdout) == (2, "")
    assert merge.file.read_bytes() == b""  # the write failed after the file was opened
    named = re.search(r"`git (checkout -m -- \S+)`", result.stderr)
    assert named, result.stderr
    _git(merge, *named.group(1).split())
    _assert_resolved(merge, _tool(merge), _SAME_DATE_WANT)


def test_a_wrong_call_or_an_unreadable_file_exits_2(tmp_path: Path) -> None:
    merge = _conflict(tmp_path, _SAME_DATE)
    for arguments in ([_NAME, _NAME], ["missing \udcff.md"], ["."]):
        result = _tool(merge, *arguments)
        assert (result.returncode, result.stdout) == (2, ""), result
        assert result.stderr and not result.stderr.startswith(("REFUSE", "Traceback"))
