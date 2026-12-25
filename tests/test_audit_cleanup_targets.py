"""initiative-cleanup's audit script reads every file type and the ref it is told to.

The reference sweep opened a fixed list of suffixes, so a C# comment that cites a spec folder
was never listed. The evidence gate counted a hit as code by suffix alone and always searched
HEAD, so a symbol that exists only in a language it does not know, or only on the branch under
review, read as documentation or as absent, and spec folders that are not tracked could never
make a symbol SHARED. These tests run the script the way an adopter does: copied out of this
repository, inside a temporary git repository, over files of the shapes that failed.

The evidence gate also handed the symbol to `git grep` as a pattern and ignored git's own
failures, so a dotted symbol matched a different word, while a bracketed one, or one that
begins with dashes, made git fail and read as ABSENT.

The kinds gate named four of the eight files the spec pipeline writes into a spec folder, so a
folder that held its overview, its test plan, its test cases or a ticket checklist failed the
gate until a manifest declared them. The second kinds test is the control: it passes on the old
script as well, because what it shows is that the gate still refuses a file no rule names.

The census read a git listing that failed as an empty one, so a folder git could not list passed as
empty and a tracked file was called permanent to delete. An option given twice was judged by its
last value alone. A folder that holds its own repository is asked itself, and still fails: its history
is deleted with it.

Each assertion fails on the script it replaced, but that control and those of the census that name
themselves one. The last tests fire the text scan at planted text before its silence on the real
skill files is trusted.
"""

import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from lemmi_ai_kit.manifest import shipped_skill_dirs

_SKILL = shipped_skill_dirs()["initiative-cleanup"]
_TIMEOUT_SECONDS = 60
_SYMBOL = "WidgetFactory"
_BRANCH = "feature"
_SUFFIX_FILTER = "--include='*.md'"


@dataclass(frozen=True)
class Consumer:
    """The skill's script as an installed copy, and the repository it should read."""

    script: Path
    repo: Path


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=_TIMEOUT_SECONDS,
    )
    return result.stdout


def _write(repo: Path, relative: str, text: str) -> None:
    target = repo / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "--", ".")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-q", "-m", message)


@pytest.fixture
def consumer(tmp_path: Path) -> Consumer:
    """A copied-out skill beside a repository whose branch `feature` alone holds a symbol.

    The copy sits outside this repository because the script looks for a `.git` above itself
    and falls back to the working directory, which is the temporary repository here.
    """
    installed = (
        tmp_path / "plugin cache" / "orchestration" / "skills" / "initiative-cleanup"
    )
    shutil.copytree(_SKILL, installed, ignore=shutil.ignore_patterns("__pycache__"))
    enclosing = [p for p in installed.parents if (p / ".git").exists()]
    assert not enclosing, (
        f"the temporary directory sits inside a git checkout ({enclosing[0]}), so the "
        "script would measure that checkout; run pytest with --basetemp outside any repository"
    )
    repo = tmp_path / "consumer repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    for key, value in (
        ("user.name", "Fixture"),
        ("user.email", "fixture@example.invalid"),
        ("core.autocrlf", "false"),
        ("commit.gpgsign", "false"),
    ):
        _git(repo, "config", "--local", key, value)
    _write(repo, "README.md", "base\n")
    _commit(repo, "base")
    base = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    _git(repo, "checkout", "-q", "-b", _BRANCH)
    _write(repo, "src/Widget.cs", f"public class {_SYMBOL} {{ }}\n")
    _write(repo, "docs/widget.md", f"{_SYMBOL} builds widgets.\n")
    _commit(repo, "the symbol exists only on this branch")
    _git(repo, "checkout", "-q", base)
    return Consumer(installed / "scripts" / "audit_cleanup_targets.py", repo)


def _audit(
    consumer: Consumer, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(consumer.script), *args],
        cwd=consumer.repo,
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )


def _both(result: subprocess.CompletedProcess[str]) -> str:
    return result.stdout + result.stderr


_LISTED = re.compile(r"^ {4}(?P<path>[^:\n]+):\d+: ", re.MULTILINE)


def _listed(stdout: str) -> set[str]:
    """The files a `refs` run names, from its indented `path:line: text` rows."""
    return {match.group("path") for match in _LISTED.finditer(stdout)}


# --- refs: no suffix list ----------------------------------------------------------------


def test_refs_lists_a_c_sharp_line_that_cites_an_untracked_spec(
    consumer: Consumer,
) -> None:
    repo = consumer.repo
    _write(repo, "src/Billing.cs", "// Rationale: .specs/a/design.md\n")
    _commit(repo, "a source file cites the spec")
    _write(repo, ".specs/a/design.md", "the spec\n")
    _write(repo, ".specs/b/design.md", "another spec nobody cites\n")
    assert _git(repo, "ls-files", "--", ".specs").strip() == "", (
        "the specs must stay untracked"
    )

    cited = _audit(consumer, "refs", "--target", ".specs/a")
    assert cited.returncode == 1, _both(cited)
    assert "src/Billing.cs:1:" in cited.stdout, _both(cited)

    uncited = _audit(consumer, "refs", "--target", ".specs/b")
    assert uncited.returncode == 0, _both(uncited)
    assert _listed(uncited.stdout) == set(), _both(uncited)


def test_refs_reads_files_of_every_type_but_skips_binary_and_archived_ones(
    consumer: Consumer,
) -> None:
    repo = consumer.repo
    needle = ".specs/a"
    for relative in ("src/Billing.cs", "scripts/deploy.ps1", "Makefile"):
        _write(repo, relative, f"cites {needle}/design.md\n")
    _write(repo, ".gitignore", "hand/\n")
    _commit(repo, "tracked files of three kinds")
    _write(repo, "hand/handoff.log", f"an ignored hand-off cites {needle}\n")
    _write(repo, ".specs/a/design.md", f"the target names itself: {needle}/design.md\n")
    (repo / "data").mkdir()
    (repo / "data" / "blob.bin").write_bytes(b"\0" + needle.encode() + b"\0\n")
    _write(repo, ".ai/tmp/scratch.md", f"scratch cites {needle}\n")
    for skipped in ("data/blob.bin", ".ai/tmp/scratch.md", ".specs/a/design.md"):
        assert needle.encode() in (repo / skipped).read_bytes(), (
            f"{skipped} must hold the needle, or its absence from the listing proves nothing"
        )

    result = _audit(consumer, "refs", "--target", needle)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {
        "Makefile",
        "hand/handoff.log",
        "scripts/deploy.ps1",
        "src/Billing.cs",
    }, _both(result)


# --- evidence: the ref, the code suffixes, the verdict that names what it did not count --


@pytest.mark.parametrize(
    ("args", "returncode", "must_hold", "must_not_hold"),
    [
        pytest.param(
            ("--ref", _BRANCH, "--code-suffix", ".cs"),
            0,
            ("IMPLEMENTED", f"ref={_BRANCH}"),
            ("NO VERDICT", "ABSENT"),
            id="ref-and-suffix-together",
        ),
        pytest.param(
            ("--ref", _BRANCH),
            1,
            ("NO VERDICT: hits in uncounted file types (.cs); see --code-suffix",),
            ("DOC-ONLY", "IMPLEMENTED"),
            id="no-suffix-names-the-uncounted-type",
        ),
        pytest.param(
            ("--code-suffix", ".cs"),
            1,
            ("ABSENT",),
            ("IMPLEMENTED",),
            id="suffix-without-the-ref-searches-head",
        ),
        pytest.param(
            (),
            1,
            ("ABSENT",),
            ("IMPLEMENTED",),
            id="neither-option",
        ),
        pytest.param(
            ("--ref", _BRANCH, "--code-suffix", ".cs", "--code-suffix", ".csproj"),
            0,
            ("IMPLEMENTED",),
            ("NO VERDICT",),
            id="repeated-suffix-first-one-counts",
        ),
        pytest.param(
            ("--ref", _BRANCH, "--code-suffix", ".csproj", "--code-suffix", ".cs"),
            0,
            ("IMPLEMENTED",),
            ("NO VERDICT",),
            id="repeated-suffix-last-one-counts",
        ),
    ],
)
def test_evidence_for_a_symbol_that_exists_only_on_a_branch(
    consumer: Consumer,
    args: tuple[str, ...],
    returncode: int,
    must_hold: tuple[str, ...],
    must_not_hold: tuple[str, ...],
) -> None:
    result = _audit(consumer, "evidence", "--symbol", _SYMBOL, *args)
    out = _both(result)
    assert result.returncode == returncode, out
    for text in must_hold:
        assert text in out, f"missing {text!r}:\n{out}"
    for text in must_not_hold:
        assert text not in out, f"unexpected {text!r}:\n{out}"


def test_evidence_does_not_count_data_files_as_code_and_keeps_the_doc_verdict(
    consumer: Consumer,
) -> None:
    repo = consumer.repo
    _write(repo, "data/payload.json", '{"shape": "PayloadShape"}\n')
    _write(repo, "docs/only.md", "OnlyDocSymbol is described here\n")
    _commit(repo, "a data file and a document")

    data = _audit(consumer, "evidence", "--symbol", "PayloadShape")
    assert data.returncode == 1, _both(data)
    assert "NO VERDICT: hits in uncounted file types (.json)" in data.stdout, _both(
        data
    )
    assert "IMPLEMENTED" not in data.stdout, _both(data)

    doc = _audit(consumer, "evidence", "--symbol", "OnlyDocSymbol")
    assert doc.returncode == 1, _both(doc)
    assert "DOC-ONLY" in doc.stdout, _both(doc)


@pytest.mark.parametrize("ref", ["no-such-branch", "HEAD^{tree}"])
def test_an_unresolvable_ref_exits_two_instead_of_reading_as_absent(
    consumer: Consumer, ref: str
) -> None:
    result = _audit(consumer, "evidence", "--symbol", _SYMBOL, "--ref", ref)
    out = _both(result)
    assert result.returncode == 2, out
    assert "does not resolve" in out, out
    assert "ABSENT" not in out, out


def test_a_symbol_named_by_two_untracked_spec_folders_is_shared(
    consumer: Consumer,
) -> None:
    repo = consumer.repo
    args = ("evidence", "--symbol", _SYMBOL, "--ref", _BRANCH, "--code-suffix", ".cs")
    _write(repo, ".specs/a/spec.md", f"{_SYMBOL} is the deliverable\n")
    assert _git(repo, "ls-files", "--", ".specs").strip() == "", (
        "the specs must stay untracked"
    )

    alone = _audit(consumer, *args)
    assert alone.returncode == 0, _both(alone)
    assert "IMPLEMENTED" in alone.stdout and "SHARED" not in alone.stdout, _both(alone)

    _write(repo, ".specs/b/spec.md", f"{_SYMBOL} again, in a second spec\n")
    shared = _audit(consumer, *args)
    assert shared.returncode == 1, _both(shared)
    assert "SHARED" in shared.stdout, _both(shared)
    assert ".specs/a" in shared.stdout and ".specs/b" in shared.stdout, _both(shared)


def test_a_symbol_named_twice_inside_one_spec_folder_is_not_shared(
    consumer: Consumer,
) -> None:
    repo = consumer.repo
    _write(repo, ".specs/a/spec.md", f"{_SYMBOL} is the deliverable\n")
    _write(repo, ".specs/a/design.md", f"{_SYMBOL} is designed here\n")

    result = _audit(
        consumer,
        "evidence",
        "--symbol",
        _SYMBOL,
        "--ref",
        _BRANCH,
        "--code-suffix",
        ".cs",
    )

    assert result.returncode == 0, _both(result)
    assert "IMPLEMENTED" in result.stdout and "SHARED" not in result.stdout, _both(
        result
    )


@pytest.mark.parametrize(
    ("second_copy", "shared"),
    [
        pytest.param(
            ".specs/b/backups/spec.md", False, id="copy-under-a-backups-folder"
        ),
        pytest.param(".specs/b/.ai/tmp/spec.md", False, id="copy-under-scratch"),
        pytest.param(".specs/b/spec.md", True, id="same-text-in-a-live-folder"),
    ],
)
def test_a_copy_in_an_archive_folder_does_not_make_a_symbol_shared(
    consumer: Consumer, second_copy: str, shared: bool
) -> None:
    repo = consumer.repo
    _write(repo, ".specs/a/spec.md", f"{_SYMBOL} is the deliverable\n")
    _write(repo, second_copy, f"{_SYMBOL} again, in a second place\n")

    result = _audit(
        consumer,
        "evidence",
        "--symbol",
        _SYMBOL,
        "--ref",
        _BRANCH,
        "--code-suffix",
        ".cs",
    )

    out = _both(result)
    if shared:
        assert result.returncode == 1, out
        assert "SHARED" in result.stdout, out
    else:
        assert result.returncode == 0, out
        assert "IMPLEMENTED" in result.stdout and "SHARED" not in result.stdout, out


# --- evidence: the symbol is text, and a search that did not run is not a verdict -------------


@pytest.mark.parametrize(
    ("symbol", "different_word"),
    [
        pytest.param("Foo.Bar", "FooXBar", id="dot-is-not-any-character"),
        pytest.param("a*b", "aab", id="star-is-not-a-repeat"),
    ],
)
def test_a_symbol_with_a_pattern_character_does_not_match_a_different_word(
    consumer: Consumer, symbol: str, different_word: str
) -> None:
    repo = consumer.repo
    _write(repo, "src/decoy.py", f"value = {different_word!r}\n")
    _commit(repo, "a word the symbol would match if it were a pattern")

    decoyed = _audit(consumer, "evidence", f"--symbol={symbol}")
    out = _both(decoyed)
    assert decoyed.returncode == 1, out
    assert "ABSENT" in decoyed.stdout and "IMPLEMENTED" not in decoyed.stdout, out
    assert "src/decoy.py" not in decoyed.stdout, out

    _write(repo, "src/real.py", f"value = {symbol!r}\n")
    _commit(repo, "the symbol itself")
    found = _audit(consumer, "evidence", f"--symbol={symbol}")
    out = _both(found)
    assert found.returncode == 0, out
    assert "IMPLEMENTED" in found.stdout and "src/real.py" in found.stdout, out
    assert "src/decoy.py" not in found.stdout, out


@pytest.mark.parametrize(
    ("symbol", "line"),
    [
        pytest.param("byte[]", "payload: byte[] = []", id="empty-brackets"),
        pytest.param("List[int]", "rows: List[int] = []", id="brackets-around-a-word"),
        pytest.param(
            "--dry-run", 'parser.add_argument("--dry-run")', id="leading-dashes"
        ),
    ],
)
def test_a_symbol_made_of_pattern_or_option_syntax_is_found_as_text(
    consumer: Consumer, symbol: str, line: str
) -> None:
    repo = consumer.repo
    _write(repo, "src/code.py", f"{line}\n")
    _commit(repo, "code that holds the symbol")

    result = _audit(consumer, "evidence", f"--symbol={symbol}")

    out = _both(result)
    assert result.returncode == 0, out
    assert "IMPLEMENTED" in result.stdout and "src/code.py" in result.stdout, out
    assert "ABSENT" not in out, out


def test_a_git_grep_that_fails_exits_two_instead_of_reading_as_absent(
    consumer: Consumer,
) -> None:
    repo = consumer.repo
    tree = _git(repo, "rev-parse", "HEAD^{tree}").strip()
    loose = repo / ".git" / "objects" / tree[:2] / tree[2:]
    assert loose.is_file(), (
        "the tree must be a loose object, or deleting it proves nothing"
    )
    loose.chmod(stat.S_IREAD | stat.S_IWRITE)
    loose.unlink()
    # The fixture is what it claims: HEAD still names a commit, and git itself cannot search it.
    still_a_commit = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", "HEAD^{commit}"],
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    search = subprocess.run(
        ["git", "grep", "-l", "-I", "-F", "-e", _SYMBOL, "HEAD", "--"],
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert still_a_commit.returncode == 0
    assert search.returncode > 1, "git grep must fail here, or the script is not tested"

    result = _audit(consumer, "evidence", "--symbol", _SYMBOL)

    out = _both(result)
    assert result.returncode == 2, out
    assert "git grep failed" in out, out
    assert "ABSENT" not in out and "IMPLEMENTED" not in out, out


# --- kinds: the files the spec pipeline writes are slice specs --------------------------------

_SLICE_SPEC = "slice-spec"
_SPEC_FILE_NAMES = (
    "requirements.md",
    "design.md",
    "tasks.md",
    "spec.md",
    "overview.md",
    "test-plan.md",
    "test-cases.md",
    "checklist.md",
)
_KIND_ROW = re.compile(r"^ {2}(?P<kind>[a-z][a-z-]*) +\d+ {3}ends when: ")
_FILE_ROW = re.compile(r"^ {8}(?P<path>\S.*)$")


def _kind_members(stdout: str) -> dict[str, list[str]]:
    """The files a `kinds --list` run prints under each kind row.

    A file row belongs to the kind row above it and any other line ends the block, so the
    rows a failed run prints under its FAIL line are never read as members of the last kind.
    """
    members: dict[str, list[str]] = {}
    rows: list[str] | None = None
    for line in stdout.splitlines():
        kind_row = _KIND_ROW.match(line)
        file_row = _FILE_ROW.match(line)
        if kind_row is not None:
            rows = members.setdefault(kind_row.group("kind"), [])
        elif rows is not None and file_row is not None:
            rows.append(file_row.group("path"))
        else:
            rows = None
    return members


def _unclassified(stdout: str) -> list[str]:
    """The files a failed `kinds` run names under its FAIL line, and none without that line."""
    _, _, after_fail = stdout.partition("\nFAIL  ")
    rows = (_FILE_ROW.match(line) for line in after_fail.splitlines())
    return [row.group("path") for row in rows if row is not None]


def test_kinds_counts_every_file_the_spec_pipeline_writes_as_a_slice_spec(
    consumer: Consumer,
) -> None:
    repo = consumer.repo
    for name in _SPEC_FILE_NAMES:
        _write(repo, f".specs/shipped-work/{name}", f"{name} of the shipped work\n")

    result = _audit(consumer, "kinds", "--root", ".specs/shipped-work", "--list")

    out = _both(result)
    assert result.returncode == 0, out
    listed = _kind_members(result.stdout)
    assert sorted(listed.get(_SLICE_SPEC, [])) == sorted(_SPEC_FILE_NAMES), out
    assert sum(map(len, listed.values())) == len(_SPEC_FILE_NAMES), (
        f"a file is listed under a second kind, or twice:\n{out}"
    )


def test_kinds_still_fails_on_a_markdown_file_no_rule_names(
    consumer: Consumer,
) -> None:
    """The control for the test above: it passes before and after the four added names."""
    repo = consumer.repo
    # It shares a word with a named file, so a rule widened to a glob would claim it.
    unnamed = "overview-notes.md"
    _write(repo, ".specs/second/spec.md", "a file the rules name\n")
    _write(repo, f".specs/second/{unnamed}", "a file no rule names\n")

    result = _audit(consumer, "kinds", "--root", ".specs/second", "--list")

    out = _both(result)
    assert result.returncode == 1, out
    assert _unclassified(result.stdout) == [f".specs/second/{unnamed}"], out
    assert _kind_members(result.stdout).get(_SLICE_SPEC) == ["spec.md"], out


# --- census: names beyond ASCII -----------------------------------------------------------


def test_census_claims_files_whose_names_are_not_ascii(consumer: Consumer) -> None:
    """git prints such a name in quotes and with octal codes unless `core.quotePath` is false, so no
    listing named the file on disk: the folder never passed, and an untracked file in it showed no
    warning that deleting it is permanent."""
    repo = consumer.repo
    _write(repo, ".gitignore", "*.log\n")
    _write(repo, ".specs/план.md", "tracked\n")
    _commit(repo, "a spec with a name beyond ASCII")
    _write(repo, ".specs/заметка.md", "untracked\n")
    _write(repo, ".specs/журнал.log", "ignored\n")

    result = _audit(consumer, "census", "--root", ".specs")

    out = _both(result)
    rows = {
        cells[0]: cells[1:]
        for cells in (line.split(maxsplit=4) for line in result.stdout.splitlines())
        if cells and cells[0].startswith(".specs/")
    }
    assert result.returncode == 0, out
    assert rows == {
        ".specs/план.md": ["1", "0", "0"],
        ".specs/заметка.md": ["0", "1", "0", "NO GIT HISTORY - deletion is permanent"],
        ".specs/журнал.log": ["0", "0", "1"],
    }, out


@pytest.mark.skipif(os.name == "nt", reason="Windows allows none of these names")
def test_census_claims_files_whose_names_git_quotes(consumer: Consumer) -> None:
    """git quotes a name that holds a quote, a tab, a backslash or a line break whatever
    `core.quotePath` says, and only `-z` prints it as it is on the disk."""
    repo = consumer.repo
    _write(repo, '.specs/a "quoted" plan.md', "tracked\n")
    _write(repo, ".specs/tab\tplan.md", "tracked\n")
    _write(repo, ".specs/return\rplan.md", "tracked\n")
    _commit(repo, "specs with names git quotes")
    _write(repo, ".specs/back\\slash.md", "untracked\n")
    _write(repo, ".specs/line\nbreak.md", "untracked\n")

    result = _audit(consumer, "census", "--root", ".specs")

    out = _both(result)
    assert result.returncode == 0, out
    assert "claimed by NO partition" not in out, out
    assert out.count("NO GIT HISTORY - deletion is permanent") == 2, out


def test_evidence_reads_the_type_of_a_file_whose_name_is_not_ascii(
    consumer: Consumer,
) -> None:
    """In quotes, the name ended in `.py"`, a type on no list, so the verdict was NO VERDICT."""
    _write(consumer.repo, "src/модуль.py", "NamedBeyondAscii = 1\n")
    _commit(consumer.repo, "a module with a name beyond ASCII")

    result = _audit(consumer, "evidence", "--symbol", "NamedBeyondAscii")

    out = _both(result)
    assert result.returncode == 0, out
    assert "IMPLEMENTED" in result.stdout, out
    assert "src/модуль.py" in result.stdout, out


# --- census: the repository that holds the target, and a listing that failed ----------------


def _repository(folder: Path) -> Path:
    """A second repository, with a tracked, an untracked and an ignored file in `.specs`."""
    folder.mkdir(parents=True)
    _git(folder, "init", "-q")
    _git(folder, "config", "--local", "user.name", "Fixture")
    _git(folder, "config", "--local", "user.email", "fixture@example.invalid")
    _write(folder, ".gitignore", "*.log\n")
    _write(folder, ".specs/kept.md", "tracked\n")
    _commit(folder, "a tracked spec")
    _write(folder, ".specs/draft.md", "untracked\n")
    _write(folder, ".specs/run.log", "ignored\n")
    return folder


_HELD = "FAIL  the history of {target} lies inside it and is deleted with it"


def _assert_not_measured(result: subprocess.CompletedProcess[str], why: str) -> None:
    """The run stopped before it judged one file: exit 2, the reason, and no count or verdict."""
    out = _both(result)
    assert result.returncode == 2, out
    assert "FAIL  could not measure" in result.stdout and why in result.stdout, out
    assert "CENSUS" not in out and "NO GIT HISTORY" not in out, out


@pytest.mark.parametrize(
    "where",
    [
        "nested",
        "worktree",
        "outside",
        "outside, by a relative path",
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
    ],
)
def test_census_asks_the_repository_that_holds_the_target(
    consumer: Consumer, tmp_path: Path, where: str
) -> None:
    """The working folder's repository names one inside it as a whole, so its files had no owner. A
    target outside ended in a traceback, or passed as empty when its path from here named an
    archive folder. A setting git reads from the environment sent it to another repository."""
    target, env = "inner", None
    if where == "nested":
        _repository(consumer.repo / "inner")
    elif where == "worktree":
        owner = _repository(tmp_path / "owner")
        tree = consumer.repo / "inner"
        _git(owner, "worktree", "add", "-q", "--detach", str(tree))
        _write(tree, ".specs/draft.md", "untracked\n")
        _write(tree, ".specs/run.log", "ignored\n")
    elif where == "outside":
        target = _repository(tmp_path / "backups" / "copy").as_posix()
    elif where == "outside, by a relative path":
        _repository(tmp_path / "backups" / "copy")
        target = "../backups/copy"
    else:
        _repository(consumer.repo / "inner")
        env = {where: str(tmp_path / "none")}

    result = _audit(consumer, "census", "--root", target, env=env)

    out = _both(result)
    # Counted right is not safe to delete: only the worktree keeps its history elsewhere.
    assert result.returncode == (0 if where == "worktree" else 1), out
    assert (_HELD.format(target=target) in result.stdout) == (where != "worktree"), out
    assert "claimed by NO partition" not in result.stdout, out
    rows = [line.split(maxsplit=4) for line in result.stdout.splitlines()]
    assert [cells for cells in rows if cells and cells[0].startswith(target)] == [
        [f"{target}/.gitignore", "1", "0", "0"],
        [f"{target}/.specs", "1", "1", "1", "MIXED - dir-level checks lie here"],
    ], out


@pytest.mark.parametrize(
    ("case", "target", "held"),
    [
        ("committed", "own", True),
        ("uncommitted", "own", True),
        ("without a commit", "own", True),
        ("git folder kept beside the files", "own", True),
        ("worktree", "own", False),
        ("submodule", "own", False),
        ("a folder below the top", "own/.specs", False),
        ("the working root", ".", False),
        ("the working root, by its full path", "", False),
    ],
)
def test_census_fails_a_folder_whose_history_goes_with_it(
    consumer: Consumer, tmp_path: Path, case: str, target: str, held: bool
) -> None:
    """Such a folder counted as tracked in its own repository and passed, though nothing is left to
    recover it from. The last five are controls: their history lies elsewhere, or the target is the
    root the run works from."""
    own = consumer.repo / "own"
    if case == "worktree":
        owner = _repository(tmp_path / "owner")
        _git(owner, "worktree", "add", "-q", "--detach", str(own))
    elif case == "submodule":
        source = _repository(tmp_path / "source")
        allowed = ("-c", "protocol.file.allow=always")
        _git(consumer.repo, *allowed, "submodule", "--quiet", "add", str(source), "own")
    elif case == "without a commit":
        _write(own, "page.md", "no commit yet\n")
        _git(own, "init", "-q")
    elif not case.startswith("the working root"):
        _repository(own)
        if case != "uncommitted":
            _commit(own, "the rest")
        if case.startswith("git folder"):
            (own / ".git").rename(own / "store")
            _write(own, ".git", "gitdir: store\n")
            _write(own, "store/info/exclude", "/store/\n")

    target = target or consumer.repo.as_posix()
    result = _audit(consumer, "census", "--root", target)

    out = _both(result)
    assert result.returncode == (1 if held else 0), out
    assert (_HELD.format(target=target) in result.stdout) == held, out
    assert ("PASS  every file on disk" in result.stdout) == (not held), out
    assert "claimed by NO partition" not in result.stdout, out


def test_census_fails_a_folder_above_one_that_holds_its_history(
    consumer: Consumer,
) -> None:
    """A control: the repository around both claims none of the inner files."""
    _repository(consumer.repo / "up" / "own")

    result = _audit(consumer, "census", "--root", "up")

    assert result.returncode == 1, _both(result)
    assert "FAIL  4 file(s) claimed by NO partition" in result.stdout, _both(result)


@pytest.mark.parametrize(
    ("fault", "target", "why"),
    [
        ("no repository", "inner/.specs", "git ls-files in"),
        ("broken index", "inner/.specs", "git ls-files in"),
        ("damaged repository", "inner/.specs", "git rev-parse in"),
        ("damaged repository", ".", "git rev-parse in"),
        ("no git", "inner/.specs", "'git'"),
        ("not a folder", "inner/.specs/kept.md", "git ls-files in"),
    ],
)
def test_census_does_not_judge_a_target_whose_listing_failed(
    consumer: Consumer, tmp_path: Path, fault: str, target: str, why: str
) -> None:
    """Read as empty, a failed listing let a folder pass. git also takes a folder whose `.git` it
    cannot use for a plain one of the repository around it, and calls each file in it untracked."""
    inner = _repository(consumer.repo / "inner") / ".git"
    env = None
    if fault == "no repository":
        inner.rename(tmp_path / "inner.git")
        (consumer.repo / ".git").rename(tmp_path / "outer.git")
    elif fault == "broken index":
        (inner / "index").write_bytes(b"no index")
    elif fault == "damaged repository":
        (inner / "HEAD").unlink()
    elif fault == "no git":
        env = {"PATH": str(tmp_path / "plugin cache")}

    _assert_not_measured(_audit(consumer, "census", "--root", target, env=env), why)


@pytest.mark.parametrize("bare", ["false", "true"])
def test_census_counts_beside_a_healthy_repository_below_the_target(
    consumer: Consumer, bare: str
) -> None:
    """A control: git names such a repository as a whole, so its files have no owner, and the rest
    of the target is still counted. One marked bare is healthy too: it has worktrees elsewhere."""
    _git(_repository(consumer.repo / "inner"), "config", "core.bare", bare)

    result = _audit(consumer, "census", "--root", ".")

    out = _both(result)
    assert result.returncode == 1, out
    assert "FAIL  4 file(s) claimed by NO partition" in result.stdout, out
    assert "./README.md" in result.stdout, out


@pytest.mark.parametrize("target", [".specs", ".specs/fix"])
def test_census_takes_an_empty_git_folder_for_no_repository(
    consumer: Consumer, target: str
) -> None:
    """A control: such a folder holds no history, and the repository around it tracks the files."""
    (consumer.repo / ".specs/fix/.git").mkdir(parents=True)
    _write(consumer.repo, ".specs/fix/page.md", "tracked\n")
    _commit(consumer.repo, "a page beside an empty .git folder")

    result = _audit(consumer, "census", "--root", target)

    assert result.returncode == 0, _both(result)
    assert "(1 entries, 1 files on disk)" in result.stdout, _both(result)
    assert "NO GIT HISTORY" not in result.stdout, _both(result)


@pytest.mark.skipif(
    os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="no folder can be locked by its mode for this user",
)
@pytest.mark.parametrize("name", ["locked", "backups"])
def test_census_passes_over_a_folder_it_cannot_read_only_in_an_archive(
    consumer: Consumer, name: str
) -> None:
    """git warns about such a folder and exits 0, and the walk over the disk said nothing. The
    archive is a control: the old script passed it as well."""
    _write(consumer.repo, ".specs/draft.md", "counted\n")
    _write(consumer.repo, ".specs/node_modules/page.md", "in an archive: left out\n")
    _write(consumer.repo, f".specs/{name}/deep/page.md", "out of reach\n")
    locked = consumer.repo / ".specs" / name
    locked.chmod(0)
    try:
        result = _audit(consumer, "census", "--root", ".specs")
    finally:
        locked.chmod(0o755)

    if name == "locked":
        _assert_not_measured(result, "Permission denied")
    else:
        assert result.returncode == 0, _both(result)
        assert "(1 entries, 1 files on disk)" in result.stdout, _both(result)


# --- an option that names what is judged is taken once ----------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        "census --root a --root b",
        "kinds --root a --root b",
        "kinds --root a --manifest b --manifest c",
        "extraction --target a --target b",
        "extraction --target a --records b --records c",
        "fundep --target a --target b",
        "refs --target a --target b",
        "evidence --symbol a --symbol b",
        "evidence --symbol a --ref b --ref c",
        "evidence --symbol a --spec-root b --spec-root c",
        "coverage --plan a --root b --root c",
        "coverage --plan a --plan b",
    ],
)
def test_an_option_given_twice_is_refused(consumer: Consumer, args: str) -> None:
    result = _audit(consumer, *args.split())

    assert result.returncode == 2, _both(result)
    assert f"{args.split()[-2]} is given twice" in result.stderr, _both(result)


# --- the skill's own text ----------------------------------------------------------------

_HEADING = re.compile(r"^(#{1,6})\s+\S")
_CONTINUATION = re.compile(r"\\\r?\n[ \t]*")
_EVIDENCE_COMMAND = re.compile(r"\bevidence\b\s+--symbol\b[^\n]*")
_SWEEP = "grep -rIn --exclude-dir=.git '<basename>' ."
_UNTRACKED_SWEEP = (
    "git grep --untracked --no-exclude-standard -I -n '<basename>' -- ':!.ai/tmp'"
)
_GATE_EXIT_TWO = "exit 2 = a git failure (the ref or git grep), never ABSENT"
_HELP_SENTENCES = (
    "The symbol is searched as a fixed string, never as a pattern.",
    "Exit codes: 0 = gate passed, 1 = gate failed, 2 = usage error, or a search that could not "
    "run (a ref that does not resolve, a `git grep` that failed, a census whose listing failed): "
    "never read a 2 as ABSENT, as untracked or as a pass.",
)


def _skill_files() -> list[Path]:
    """Every file of the skill as it ships: build output is not skill text."""
    return sorted(
        path
        for path in _SKILL.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    )


def _tracked_skill_files() -> list[str]:
    """The same set according to git, as an independent second instrument."""
    result = subprocess.run(
        ["git", "-C", str(_SKILL), "ls-files", "-z", "--", "."],
        capture_output=True,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    if result.returncode != 0:
        pytest.fail(
            "git ls-files failed, so the skill's file set cannot be checked: "
            + result.stderr.decode("utf-8", "replace")
        )
    return sorted(entry for entry in result.stdout.decode("utf-8").split("\0") if entry)


def _files_holding(needle: str, files: list[Path]) -> list[str]:
    return [
        path.name
        for path in files
        if needle in path.read_text(encoding="utf-8", errors="replace")
    ]


def _logical(text: str) -> str:
    """The text with every backslash line continuation joined, so a printed command that is
    re-wrapped over two lines reads as the one line it is."""
    return _CONTINUATION.sub(" ", text)


def _fold(text: str) -> str:
    """The text with continuations joined, blockquote markers dropped and every run of
    whitespace one space, so a re-wrap of prose or of a command changes no match."""
    return " ".join(re.sub(r"(?m)^\s*>+ ?", "", _logical(text)).split())


def _section(text: str, heading: str, where: str) -> str:
    """The text under the first heading line that starts with `heading`.

    It runs to the next heading of the same or a higher level. A `#` line inside a fenced
    block is a comment of the code it holds, not a heading. A missing heading fails with the
    heading named, so a renamed section is a loud failure and never an empty match.
    """
    in_fence = False
    level = 0
    started = False
    found: list[str] = []
    for line in text.split("\n"):
        fence = line.lstrip().startswith("```")
        match = None if in_fence or fence else _HEADING.match(line)
        if not started:
            if match is not None and line.startswith(heading):
                started = True
                level = len(match.group(1))
                found.append(line)
        elif match is not None and len(match.group(1)) <= level:
            break
        else:
            found.append(line)
        if fence:
            in_fence = not in_fence
    if not started:
        raise AssertionError(f"{where}: no heading starting {heading!r}")
    return "\n".join(found)


def _skill_section(heading: str) -> str:
    text = (_SKILL / "SKILL.md").read_text(encoding="utf-8")
    return _section(text, heading, "initiative-cleanup SKILL.md")


def _evidence_commands(section: str) -> list[str]:
    return _EVIDENCE_COMMAND.findall(_logical(section))


def test_the_scan_surface_is_every_tracked_file_of_the_skill() -> None:
    on_disk = sorted(path.relative_to(_SKILL).as_posix() for path in _skill_files())
    tracked = _tracked_skill_files()
    assert on_disk, f"{_SKILL} holds no file, so every scan below would read nothing"
    assert on_disk == tracked, (
        f"the scan reads {len(on_disk)} files and git tracks {len(tracked)}: "
        f"only on disk {sorted(set(on_disk) - set(tracked))}, "
        f"only tracked {sorted(set(tracked) - set(on_disk))}"
    )
    must_read = {
        "SKILL.md",
        "references/output-templates.md",
        "references/retirement-sweep.md",
        "scripts/audit_cleanup_targets.py",
    }
    assert must_read <= set(on_disk), (
        f"the scan of {len(on_disk)} files lost one it must read: {sorted(must_read - set(on_disk))}"
    )


def test_no_skill_file_holds_the_suffix_filtered_sweep() -> None:
    assert _files_holding(_SUFFIX_FILTER, _skill_files()) == []


def test_step_4b_runs_a_suffix_free_sweep_in_both_forms() -> None:
    four_b = _fold(_skill_section("### 4b."))
    assert _SWEEP in four_b
    assert _UNTRACKED_SWEEP in four_b, (
        "Step 4b lost the form that also sees ignored files"
    )
    assert "plain `--untracked` skips ignored files" in four_b


def test_the_completion_report_runs_the_sweep_step_4b_runs() -> None:
    templates = (_SKILL / "references" / "output-templates.md").read_text(
        encoding="utf-8"
    )
    step_7 = _fold(_section(templates, "## Step 7", "output-templates.md"))
    assert _SWEEP in step_7, "the completion report's sweep is not the one Step 4b runs"


@pytest.mark.parametrize(
    "heading",
    [
        pytest.param("## The gates are a script", id="gates-block"),
        pytest.param("### 4a.", id="step-4a"),
        pytest.param("### 5.5a", id="step-5-5a"),
    ],
)
def test_every_evidence_command_passes_the_verified_ref(heading: str) -> None:
    commands = _evidence_commands(_skill_section(heading))
    assert commands, f"the section {heading!r} runs no `evidence --symbol` command"
    unpinned = [command for command in commands if "--ref" not in command]
    assert not unpinned, f"an evidence command does not pass the ref: {unpinned}"


def test_step_4a_says_what_the_ref_and_the_code_suffix_do() -> None:
    four_a = _fold(_skill_section("### 4a."))
    for phrase in (
        "`--ref` is the ref Step 1 verified",
        "default `HEAD` answers about your checkout, not the branch",
        "is NO VERDICT until `--code-suffix .cs` names it",
    ):
        assert phrase in four_a, f"Step 4a does not say {phrase!r}"


def test_the_gates_comment_on_evidence_names_exit_two() -> None:
    """Step 5.5a's comment on the evidence gate said what an exit of 1 means and left out 2, the one
    code the script says must never be read as ABSENT or as a pass."""
    commands = _evidence_commands(_skill_section("### 5.5a"))
    assert len(commands) == 1, (
        f"Step 5.5a runs {len(commands)} evidence commands, not 1"
    )
    assert _GATE_EXIT_TWO in _fold(commands[0]), (
        f"Step 5.5a's evidence comment does not say {_GATE_EXIT_TWO!r}: {commands[0]}"
    )


def _help_text() -> str:
    """The script's --help output, whitespace folded: its module docstring, printed as written."""
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(_SKILL / "scripts" / "audit_cleanup_targets.py"),
            "--help",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert result.returncode == 0, _both(result)
    return " ".join(result.stdout.split())


def test_the_help_says_the_symbol_is_a_fixed_string_and_what_exit_two_means() -> None:
    """The help text is what an adopter reads before running the gates: it says the symbol is text,
    not a pattern, and that an exit of 2 is a search that could not run, never ABSENT or a pass."""
    help_text = _help_text()
    for sentence in _HELP_SENTENCES:
        assert sentence in help_text, f"--help does not say {sentence!r}"


def test_the_text_scan_sees_planted_text(tmp_path: Path) -> None:
    planted = tmp_path / "planted.md"
    planted.write_text(f"run grep -rn x {_SUFFIX_FILTER} .\n", encoding="utf-8")
    clean = tmp_path / "clean.md"
    clean.write_text("run grep -rIn x .\n", encoding="utf-8")
    assert _files_holding(_SUFFIX_FILTER, [planted, clean]) == ["planted.md"]
    assert _files_holding("--no-such-flag", [planted, clean]) == []


def test_the_text_helpers_see_planted_text_and_fail_loudly() -> None:
    planted = "\n".join(
        [
            "### 4b. Repoint",
            "> **A quoted rule,** wrapped",
            "> over two lines.",
            "```bash",
            "# a comment inside a fence is not a heading",
            "python s evidence --symbol A \\",
            "    --ref origin/dev",
            "python s evidence --symbol B",
            "```",
            "### 4c. Next",
            "after the section",
        ]
    )
    four_b = _section(planted, "### 4b.", "planted")
    assert "# a comment inside a fence" in four_b and "after the section" not in four_b
    with pytest.raises(AssertionError, match="no heading"):
        _section(planted, "### 9z.", "planted")
    assert "**A quoted rule,** wrapped over two lines." in _fold(four_b)
    commands = _evidence_commands(four_b)
    assert len(commands) == 2
    assert "--ref" in commands[0] and "--ref" not in commands[1]
