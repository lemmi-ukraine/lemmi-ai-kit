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
last value alone. A folder that belongs to another repository, or is a worktree or a submodule, fails
as it always did, and the reason says where to look before it is deleted.

Each assertion fails on the script it replaced, but that control and those of the census that name
themselves one. The last tests fire the text scan at planted text before its silence on the real
skill files is trusted.
"""

import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pytest
from stand_in import stand_in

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


def _init(folder: Path) -> None:
    """A repository that takes nothing from the settings of the machine: git may know no author there,
    or ignore folders that a test fills."""
    _git(folder, "init", "-q")
    for key, value in (
        ("user.name", "Fixture"),
        ("user.email", "fixture@example.invalid"),
        ("core.autocrlf", "false"),
        ("commit.gpgsign", "false"),
        ("core.excludesFile", ""),
    ):
        _git(folder, "config", "--local", key, value)


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "--", ".")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-q", "-m", message)


@pytest.fixture
def consumer(tmp_path: Path) -> Consumer:
    """A copied-out skill beside a repository whose branch `feature` alone holds a symbol.

    The copy sits outside any repository, as an installed plugin does. The script reads paths from the
    working folder, but from the top of a repository that holds both that folder and the script.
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
    _init(repo)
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
    consumer: Consumer,
    *args: str,
    env: dict[str, str] | None = None,
    start: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", *start, str(consumer.script), *args],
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
        ".specs/журнал.log": ["0", "0", "1", "NO GIT HISTORY - deletion is permanent"],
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


# --- census: a folder of another repository, and a listing that failed --------------------


def _repository(folder: Path) -> Path:
    """A second repository, with a tracked, an untracked and an ignored file in `.specs`."""
    folder.mkdir(parents=True)
    _init(folder)
    _write(folder, ".gitignore", "*.log\n")
    _write(folder, ".specs/kept.md", "tracked\n")
    _commit(folder, "a tracked spec")
    _write(folder, ".specs/draft.md", "untracked\n")
    _write(folder, ".specs/run.log", "ignored\n")
    return folder


def _assert_not_measured(result: subprocess.CompletedProcess[str], why: str) -> None:
    """The run stopped before it judged one file: exit 2, the reason, and no count or verdict."""
    out = _both(result)
    assert result.returncode == 2, out
    assert "FAIL  could not measure" in result.stdout and why in result.stdout, out
    assert "CENSUS" not in out and "NO GIT HISTORY" not in out, out


def _other(consumer: Consumer, tmp_path: Path, case: str) -> tuple[str, str]:
    """Make the folder `case` names. Returns the target and the end of the path of what holds it."""
    repo, own = consumer.repo, consumer.repo / "own"
    if case.startswith("worktree"):
        # Placed in the repository it belongs to, as most are.
        _git(repo, "branch", "side")
        kind = ["side"] if case == "worktree on a branch" else ["--detach"]
        _git(repo, "worktree", "add", "-q", str(own), kind[0])
        if case == "worktree whose commit no ref holds":
            _write(own, "only-here.md", "work\n")
            _commit(own, "only here")
            head = _git(own, "rev-parse", "HEAD").strip()
            assert not _git(repo, "for-each-ref", "--contains", head)
    elif case == "submodule":
        source = _repository(tmp_path / "source")
        allowed = ("-c", "protocol.file.allow=always")
        _git(repo, *allowed, "submodule", "--quiet", "add", str(source), "own")
    elif case == "two levels down, ignored":
        _write(repo, ".gitignore", "deep/\n")
        _repository(repo / "deep" / "own")
        return "deep/own/.specs", "deep/own"
    elif case == "in an archive":
        _repository(repo / "backups" / "own")
        return "backups/own", "backups/own"
    elif case == "outside":
        return _repository(tmp_path / "copy").as_posix(), "copy"
    elif case == "outside, by a relative path":
        _repository(tmp_path / "backups" / "copy")
        return "../backups/copy", "backups/copy"
    elif case == "behind a link":
        _repository(tmp_path / "copy")
        (repo / "link").symlink_to(tmp_path / "copy", target_is_directory=True)
        return "link", "copy"
    else:
        _repository(own)
        _commit(own, "the rest")
        if case == "own repository, its files tracked outside too":
            (own / ".git").rename(tmp_path / "aside")
            _commit(repo, "the same files")
            (tmp_path / "aside").rename(own / ".git")
        elif case == "own repository, no file checked out":
            shutil.rmtree(own / ".specs")
            (own / ".gitignore").unlink()
    return "own", "own"


@pytest.mark.parametrize(
    "case",
    [
        "worktree whose commit no ref holds",
        "worktree, detached",
        "worktree on a branch",
        "submodule",
        "own repository",
        "own repository, its files tracked outside too",
        "own repository, no file checked out",
        "two levels down, ignored",
        "in an archive",
        "outside",
        "outside, by a relative path",
        pytest.param(
            "behind a link",
            marks=pytest.mark.skipif(os.name == "nt", reason="needs a right to link"),
        ),
    ],
)
def test_census_fails_a_folder_of_another_repository(
    consumer: Consumer, tmp_path: Path, case: str
) -> None:
    """A form of this gate asked such a folder's own repository, where its files count as tracked, and
    passed a worktree whose commit no branch or tag holds: git drops the commit once the worktree is
    gone. One repository is asked, here that of the working folder, and the message names both."""
    target, holder = _other(consumer, tmp_path, case)

    result = _audit(consumer, "census", "--root", target)

    out = _both(result)
    assert result.returncode == 1, out
    assert "PASS" not in out and "CENSUS" not in out, out
    line = next(iter(result.stdout.splitlines()), "")
    assert line.startswith(f"FAIL  {target} belongs to "), out
    assert f"/{holder}, a repository, worktree or submodule of its own" in line, out
    assert f"asks only the repository {consumer.repo.as_posix()}." in out, out
    assert "commits that are not pushed or that no branch or tag holds" in out, out


_NOT_CLAIMED = "git claims no file behind a link or in another repository."


def test_census_fails_a_worktree_it_is_run_from(consumer: Consumer) -> None:
    """No partition claims the `.git` file of a worktree. It failed before too, with no reason."""
    tree = consumer.repo / "own"
    _git(consumer.repo, "worktree", "add", "-q", "--detach", str(tree))

    result = _audit(Consumer(consumer.script, tree), "census", "--root", ".")

    out = _both(result)
    assert result.returncode == 1, out
    assert "FAIL  1 file(s) claimed by NO partition" in result.stdout, out
    assert "        .git\n" in result.stdout and _NOT_CLAIMED in result.stdout, out


@pytest.mark.parametrize("where", ["repository", "worktree"])
def test_census_judges_a_folder_of_the_repository_it_is_run_from(
    consumer: Consumer, where: str
) -> None:
    """The way to the folder does not change its rows; by its full path all of them were one."""
    repo = consumer.repo
    if where == "worktree":
        repo = consumer.repo / "own"
        _git(consumer.repo, "worktree", "add", "-q", "--detach", str(repo))
    _write(repo, ".specs/fix/kept.md", "tracked\n")
    _commit(repo, "a tracked spec")
    _write(repo, ".specs/fix/draft.md", "untracked\n")
    _write(repo, ".specs/new/draft.md", "untracked\n")

    for target in (".specs", "./.specs", (repo / ".specs").as_posix()):
        result = _audit(Consumer(consumer.script, repo), "census", "--root", target)

        out = _both(result)
        assert result.returncode == 0, out
        rows = [
            line.partition(f"  {target}/")[2] for line in result.stdout.splitlines()
        ]
        assert [row.split(maxsplit=4) for row in rows if row] == [
            ["fix", "1", "1", "0", "MIXED - dir-level checks lie here"],
            ["new", "0", "1", "0", "NO GIT HISTORY - deletion is permanent"],
        ], out


def test_census_fails_a_folder_above_another_repository(consumer: Consumer) -> None:
    """The repository around both claims none of the inner files. It failed before too, with no reason."""
    _repository(consumer.repo / "up" / "own")

    result = _audit(consumer, "census", "--root", "up")

    assert result.returncode == 1, _both(result)
    assert "FAIL  4 file(s) claimed by NO partition" in result.stdout, _both(result)
    assert _NOT_CLAIMED in result.stdout, _both(result)


@pytest.mark.parametrize(
    ("fault", "target", "why"),
    [
        ("no repository", "inner/.specs", "git rev-parse in"),
        ("broken index", ".specs", "git ls-files in"),
        ("damaged repository", "inner/.specs", "git rev-parse in"),
        ("damaged repository", ".", "git rev-parse in"),
        ("bare repository", "bare", "git rev-parse in"),
        ("no git", "inner/.specs", "'git'"),
        ("not a folder", "README.md", "git rev-parse in"),
    ],
)
def test_census_does_not_judge_a_target_whose_listing_failed(
    consumer: Consumer, tmp_path: Path, fault: str, target: str, why: str
) -> None:
    """Read as empty, a failed listing let a folder pass. git also takes a folder whose `.git` it
    cannot use for a plain one of the repository around it, and calls each file in it untracked."""
    inner = _repository(consumer.repo / "inner") / ".git"
    (consumer.repo / ".specs").mkdir()
    env = None
    if fault == "no repository":
        inner.rename(tmp_path / "inner.git")
        (consumer.repo / ".git").rename(tmp_path / "outer.git")
    elif fault == "broken index":
        (consumer.repo / ".git" / "index").write_bytes(b"no index")
    elif fault == "damaged repository":
        (inner / "HEAD").unlink()
    elif fault == "bare repository":
        _git(consumer.repo, "init", "-q", "--bare", "bare")
    elif fault == "no git":
        env = {"PATH": str(tmp_path / "plugin cache")}

    _assert_not_measured(_audit(consumer, "census", "--root", target, env=env), why)


@pytest.mark.parametrize(
    "listing", ["ls-files -z -- ", "--exclude-standard -- ", "--ignored -- "]
)
@pytest.mark.parametrize(
    ("end", "why"),
    [
        pytest.param(
            "print('fatal: stopped', file=sys.stderr); sys.exit(128)",
            "exit 128: fatal: stopped",
            id="exit 128",
        ),
        pytest.param(
            "os.kill(os.getpid(), 9)",
            "exit -9: no message",
            id="killed",
            marks=pytest.mark.skipif(
                os.name == "nt", reason="Windows ends no program by a signal"
            ),
        ),
    ],
)
def test_census_does_not_judge_by_a_listing_that_stopped(
    consumer: Consumer, tmp_path: Path, listing: str, end: str, why: str
) -> None:
    """Each of the three listings counts: git may print names and then fail, or be ended by a signal,
    which is a negative exit code and leaves no text."""
    _write(consumer.repo, ".specs/draft.md", "untracked\n")
    lists_and_stops = (
        "import os, subprocess, sys\n"
        f"done = subprocess.run([{shutil.which('git')!r}, *sys.argv[1:]], check=False)\n"
        "if done.returncode:\n    sys.exit(done.returncode)\n"
        f"if {listing!r} in ' '.join(sys.argv[1:]):\n    {end}\n"
    )
    in_front = stand_in(tmp_path / "bin", "git", lists_and_stops)
    env = {"PATH": f"{in_front.parent}{os.pathsep}{os.environ['PATH']}"}

    result = _audit(consumer, "census", "--root", ".specs", env=env)

    _assert_not_measured(result, why)


def test_census_prints_the_remedy_git_names(consumer: Consumer) -> None:
    """git names it at the end of its text, which was cut before it. The first setting is git's own
    way to act out a repository of another user."""
    env = {
        "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1",
        "GIT_CONFIG_NOSYSTEM": "1",  # a machine's own settings may trust every folder
        "GIT_CONFIG_GLOBAL": os.devnull,
    }

    result = _audit(consumer, "census", "--root", ".", env=env)

    _assert_not_measured(result, "git config --global --add safe.directory")
    assert len(result.stdout.splitlines()) == 1, _both(result)


@pytest.mark.parametrize(
    "name", ["GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"]
)
def test_census_stops_when_the_environment_names_a_repository(
    consumer: Consumer, name: str
) -> None:
    """git then answers for what the variable names: a file only this folder holds passed as tracked
    when the other repository had one of the same name."""
    other = _repository(consumer.repo.parent / "other")
    _write(consumer.repo, ".specs/kept.md", "only here\n")
    value = {"GIT_WORK_TREE": other, "GIT_INDEX_FILE": other / ".git" / "index"}

    result = _audit(
        consumer,
        "census",
        "--root",
        ".specs",
        env={name: str(value.get(name, other / ".git"))},
    )

    _assert_not_measured(result, f"{name} is set")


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


_modes_hold = pytest.mark.skipif(
    os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="no folder can be locked by its mode for this user",
)


@_modes_hold
@pytest.mark.parametrize("name", ["locked", "backups", "node_modules"])
def test_census_passes_over_a_folder_it_cannot_read_only_in_a_cache(
    consumer: Consumer, name: str
) -> None:
    """git warns about such a folder and exits 0, and the walk over the disk said nothing. The cache
    is a control: the old script passed it as well."""
    _write(consumer.repo, ".specs/draft.md", "counted\n")
    _write(consumer.repo, f".specs/{name}/deep/page.md", "out of reach\n")
    locked = consumer.repo / ".specs" / name
    locked.chmod(0)
    try:
        result = _audit(consumer, "census", "--root", ".specs")
    finally:
        locked.chmod(0o755)

    if name != "node_modules":
        _assert_not_measured(result, "Permission denied")
    else:
        assert result.returncode == 0, _both(result)
        assert "(1 entries, 1 files on disk)" in result.stdout, _both(result)


# From Python 3.14 on, Path.is_file() is os.path.isfile(), which says False where it raised before.
# On an older Python the script's own look at each entry is shown to be needed only with that answer.
_NEW_IS_FILE = (
    "import os, pathlib, runpy, sys; del sys.argv[0]; pathlib.Path.is_file = os.path.isfile; "
    "runpy.run_path(sys.argv[0], run_name='__main__')"
)


@_modes_hold
@pytest.mark.parametrize("start", [(), ("-c", _NEW_IS_FILE)], ids=["", "3.14"])
@pytest.mark.parametrize("name", ["locked", "backups"])
def test_census_stops_at_a_folder_it_can_list_and_not_enter(
    consumer: Consumer, name: str, start: tuple[str, ...]
) -> None:
    """The old script ended in a traceback here, an exit of 1, in an archive too; from Python 3.14 on
    it passed, with no file counted."""
    _write(consumer.repo, f".specs/{name}/deep/page.md", "out of reach\n")
    locked = consumer.repo / ".specs" / name
    locked.chmod(0o444)
    try:
        result = _audit(consumer, "census", "--root", ".specs", start=start)
    finally:
        locked.chmod(0o755)

    _assert_not_measured(result, "Permission denied")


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


# --- the target's own name: gone, misspelt, and its neighbours -----------------------------

_SWEEPS = ["refs", "fundep"]
_READS_RATES = 'RATES = open(".specs/billing/rates.json")\n'
_NOT_ON_DISK = "  NOTE  not on the disk: git holds it in "


def _billing(consumer: Consumer) -> Path:
    """The repository with a committed `.specs/billing` whose rates a program reads."""
    _write(consumer.repo, ".specs/billing/rates.json", "{}\n")
    _write(consumer.repo, ".specs/billing/spec.md", "the spec\n")
    _write(consumer.repo, "src/run.py", _READS_RATES)
    _commit(consumer.repo, "a program reads the rates")
    return consumer.repo


@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize(
    ("target", "stand_in"),
    [
        (".specs/bilings", "."),
        (".specs/billing/rate.json", "."),
        (".specs/[b]illing", "."),
        (".specs/bill*", "."),
        ("billing", "."),
        ("../.specs/billing", "."),
        ("README.md/billing", "."),
    ],
)
def test_a_sweep_does_not_pass_a_target_that_does_not_exist(
    consumer: Consumer, sweep: str, target: str, stand_in: str
) -> None:
    """Nothing reads a name that nothing has, so a typing mistake read as "nobody uses this": 0
    references and exit 0."""
    root = _billing(consumer) / stand_in

    result = _audit(Consumer(consumer.script, root), sweep, "--target", target)

    out = _both(result)
    assert result.returncode == 2, out
    assert result.stdout.startswith(f"FAIL  could not measure {target}: "), out
    assert "PASS" not in out and "references" not in out, out
    assert f"{_SEARCHED}{root.resolve().as_posix()}\n" in result.stdout, out


@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize(
    ("gone", "holder"),
    [
        ("removed from the disk alone", "the index"),
        ("removed, not committed", "the history of HEAD"),
        ("removed and committed", "the history of HEAD"),
        ("moved", "the history of HEAD"),
        ("staged and never committed", "the index"),
        ("in a .specs of its own", "the history of HEAD"),
    ],
)
def test_a_sweep_measures_a_target_that_is_gone_on_purpose(
    consumer: Consumer, sweep: str, gone: str, holder: str
) -> None:
    """Step 4b sweeps again once the file is removed: what still names it then is a dead reference."""
    repo = _billing(consumer)
    held = repo
    if gone == "removed from the disk alone":
        shutil.rmtree(repo / ".specs" / "billing")
    elif gone == "moved":
        _git(repo, "mv", ".specs/billing", ".specs/kept")
    elif gone == "staged and never committed":
        _git(repo, "rm", "-q", "-r", "--", ".specs/billing")
        _git(repo, "commit", "-q", "--amend", "-m", "never held it")
        _write(repo, ".specs/billing/rates.json", "{}\n")
        _git(repo, "add", "--", ".specs/billing")
        shutil.rmtree(repo / ".specs" / "billing")
        assert not _git(repo, "log", "--oneline", "--", ".specs/billing")
    else:
        if gone == "in a .specs of its own":
            _git(repo, "rm", "-q", "-r", "--", ".specs")
            _git(repo, "commit", "-q", "--amend", "-m", "no specs here")
            assert not _git(repo, "log", "--oneline", "--", ".specs")
            held = _repository(repo / ".specs")
            _write(held, "billing/rates.json", "{}\n")
            _commit(held, "the rates")
            _write(repo, ".git/info/exclude", ".specs/\n")
        _git(held, "rm", "-q", "-r", "--", "billing" if held != repo else ".specs")
        if gone != "removed, not committed":
            _commit(held, "retired")

    first = _audit(consumer, sweep, "--target", ".specs/billing")
    _write(repo, "src/run.py", "RATES = {}\n")
    then = _audit(consumer, sweep, "--target", ".specs/billing/")

    assert (first.returncode, then.returncode) == (1, 0), _both(first) + _both(then)
    for result in (first, then):
        assert f"{_NOT_ON_DISK}{holder}. " in result.stdout, _both(result)
    assert _listed(first.stdout) == {"src/run.py"}, _both(first)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_does_not_pass_a_removed_target_git_never_held(
    consumer: Consumer, sweep: str
) -> None:
    """Without a copy in git, a folder that was removed and one that never was look alike."""
    repo = _billing(consumer)
    _write(repo, ".specs/draft/plan.md", "untracked\n")
    before = _audit(consumer, sweep, "--target", ".specs/draft")
    shutil.rmtree(repo / ".specs" / "draft")
    after = _audit(consumer, sweep, "--target", ".specs/draft")

    assert before.returncode == 0 and _NOT_ON_DISK not in before.stdout, _both(before)
    assert after.returncode == 2, _both(after)
    assert "git holds none" in after.stdout, _both(after)


@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize(
    ("target", "neighbour"),
    [
        (".specs/billing", ".specs/billing-v2/run.py"),
        (".specs/billing", ".specs/billing.py"),
        (".specs/billing", ".specs/billing v2/run.py"),
        (".specs/billing", ".specs/billingé/run.py"),
        (".specs/billing/", ".specs/billing_old/deep/run.py"),
        (".specs/billing/rates.json", ".specs/billing/rates.json.py"),
    ],
)
def test_a_sweep_reads_a_neighbour_whose_name_begins_with_the_targets(
    consumer: Consumer, sweep: str, target: str, neighbour: str
) -> None:
    """The neighbour was skipped as a part of the target, whose own files die with it."""
    repo = _billing(consumer)
    _write(repo, "src/run.py", "RATES = {}\n")
    _write(repo, ".specs/billing/own.py", _READS_RATES)
    if target.endswith("rates.json"):
        (repo / ".specs/billing/own.py").unlink()
    _write(repo, neighbour, f'ITSELF = "{neighbour}"\n{_READS_RATES}')

    result = _audit(consumer, sweep, "--target", target)

    assert result.returncode == 1, _both(result)
    assert re.findall(r"^ {4}(\S.*?:\d+): ", result.stdout, re.M) == [
        f"{neighbour}:2"
    ], _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_neighbour_that_names_only_itself_does_not_stop_a_sweep(
    consumer: Consumer, sweep: str
) -> None:
    """A control, green before too: its own paths hold the target's name and are no reference to it."""
    repo = _billing(consumer)
    _write(repo, "src/run.py", "RATES = {}\n")
    _write(repo, ".specs/billing-v2/run.py", 'A = open(".specs/billing-v2/a.json")\n')

    result = _audit(consumer, sweep, "--target", ".specs/billing")

    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_target_that_is_one_file_may_name_itself(
    consumer: Consumer, sweep: str
) -> None:
    """A control, green before too: what a file says of itself dies with it."""
    own = ".specs/billing/run.py"
    _write(consumer.repo, own, f'ITSELF = "{own}"\n')

    result = _audit(consumer, sweep, "--target", own)

    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_finds_a_name_whose_accent_is_a_character_of_its_own(
    consumer: Consumer, sweep: str
) -> None:
    """A disk may list `é` in one Unicode form, and an editor write the other one in the program."""
    name = ".specs/e\u0301te\u0301"
    _write(consumer.repo, f"{name}/rates.json", "{}\n")
    _write(consumer.repo, "src/run.py", f'RATES = open("{name}/rates.json")\n')

    result = _audit(consumer, sweep, "--target", name)

    assert result.returncode == 1, _both(result)

    composed = unicodedata.normalize("NFC", name)
    assert composed != name
    _write(consumer.repo, "src/run.py", f'RATES = open("{composed}/rates.json")\n')
    other = _audit(consumer, sweep, "--target", name)

    assert other.returncode == 1, _both(other)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_finds_a_name_that_holds_both_forms_of_an_accent(
    consumer: Consumer, sweep: str
) -> None:
    """Such a name, put together from two sources, is neither of its two Unicode forms."""
    name = ".specs/caf\u00e9-cafe\u0301"
    assert name not in {unicodedata.normalize(form, name) for form in ("NFC", "NFD")}
    _write(consumer.repo, f"{name}/rates.json", "{}\n")
    _write(consumer.repo, "src/run.py", f'RATES = open("{name}/rates.json")\n')

    result = _audit(consumer, sweep, "--target", name)

    assert result.returncode == 1, _both(result)


_FORMS = {
    "./.specs/billing": ".",
    ".specs//billing": ".",
    ".specs/./billing/": ".",
    "src/../.specs/billing": ".",
    "<root>/.specs/billing": ".",
    "<root>/.specs/billing/": "src",
    "<link>/.specs/billing": ".",
    "../.specs/billing": "src",
    ".specs/billing": ".specs",
    "billing": ".specs",
}


@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize("form", _FORMS)
def test_a_sweep_knows_the_target_by_each_name_it_has(
    consumer: Consumer, tmp_path: Path, sweep: str, form: str
) -> None:
    """The sweeps compare text: `./.specs/billing` stands in no line that names `.specs/billing`."""
    repo = _billing(consumer)
    if "<link>" in form:
        if os.name == "nt":
            pytest.skip("needs a right to link")
        (tmp_path / "way").symlink_to(repo, target_is_directory=True)
    target = form.replace("<root>", repo.as_posix()).replace(
        "<link>", (tmp_path / "way").as_posix()
    )
    inside = Consumer(consumer.script, repo / _FORMS[form])

    read = _audit(inside, sweep, "--target", target)
    _write(repo, "src/run.py", "NONE = {}\n")
    free = _audit(inside, sweep, "--target", target)

    assert (read.returncode, free.returncode) == (1, 0), _both(read) + _both(free)
    assert len(_listed(read.stdout)) == 1, _both(read)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_does_not_pass_another_letter_case(
    consumer: Consumer, sweep: str
) -> None:
    """A disk that ignores letter case finds the target, and no line holds it as it was typed."""
    repo = _billing(consumer)
    there = (repo / ".specs" / "Billing").exists()

    result = _audit(consumer, sweep, "--target", ".specs/Billing")

    assert result.returncode == (1 if there else 2), _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize("target", [".", "", "/", "..", "../outside"])
def test_a_sweep_refuses_a_target_whose_readers_lie_elsewhere(
    consumer: Consumer, tmp_path: Path, sweep: str, target: str
) -> None:
    """The working folder itself, one around it, and one that no repository holds."""
    _billing(consumer)
    _write(tmp_path, "outside/a.md", "a\n")

    result = _audit(consumer, sweep, "--target", target)

    assert result.returncode == 2, _both(result)
    assert result.stdout.startswith(f"FAIL  could not measure {target}: "), _both(
        result
    )


def test_a_file_is_no_other_home_of_its_own_reasoning(consumer: Consumer) -> None:
    """The file itself is left out of the records, however its path is written."""
    own = ".specs/a/roadmap.md"
    _write(consumer.repo, own, f"{own} holds the plan.\n")

    for form in (own, f"./{own}", f"{own}/", (consumer.repo / own).as_posix()):
        result = _audit(consumer, "extraction", "--target", form)
        assert result.returncode == 1 and "NOT SPENT" in result.stdout, _both(result)


@pytest.mark.parametrize(
    ("line", "spent"),
    [
        ("Settled in `.specs/a/briefs/run.md`.", True),
        ("Settled in briefs/run.md, see there.", True),
        ("Settled in _the brief briefs/run.md_.", True),
        ("Settled in `.specs/a/briefs/run.md.bak`.", False),
        ("Settled in briefs/run.md.old/notes.", False),
        ("Settled in `.specs/a/briefs/run.md-2`.", False),
    ],
)
def test_a_record_that_cites_a_neighbour_is_no_home(
    consumer: Consumer, line: str, spent: bool
) -> None:
    _write(consumer.repo, ".specs/a/briefs/run.md", "the brief\n")
    _write(consumer.repo, ".specs/a/roadmap.md", f"{line}\n")

    result = _audit(consumer, "extraction", "--target", ".specs/a/briefs/run.md")

    assert result.returncode == (0 if spent else 1), _both(result)


_SAME_NAME = {
    "one project": (".", ".specs/auth/topology.md", "briefs/T1.md"),
    "one project, from its root": ("t", "roadmap.md", "b/.specs/billing/briefs/T1.md"),
    "a service of a monorepo": (
        "services/a",
        "services/b/.specs/auth/topology.md",
        "briefs/T1.md",
    ),
    "a service of a monorepo, by its path": (
        "services/a",
        "services/b/roadmap.md",
        ".specs/billing/briefs/T1.md",
    ),
    "a project without git in a home folder": (
        "work/shop",
        "other/.specs/billing/topology.md",
        "briefs/T1.md",
    ),
}


@pytest.mark.parametrize("case", _SAME_NAME)
def test_a_record_of_another_brief_of_that_name_settles_nothing(
    consumer: Consumer, case: str
) -> None:
    """Each folder names its briefs alike, and a record writes the path from its own folder."""
    folder, record, name = _SAME_NAME[case]
    repo = consumer.repo
    _write(repo, ".claude/audit.py", _script_text(consumer))
    _write(repo, f"{folder}/.specs/billing/briefs/T1.md", "the brief\n")
    _write(repo, record, f"`{name}` is settled.\n")
    _commit(repo, "a project")
    inside = Consumer(repo / ".claude/audit.py", repo / folder)
    call = ("extraction", "--target", ".specs/billing/briefs/T1.md")

    other = _audit(inside, *call)
    full = (repo.resolve() / folder / ".specs/billing/briefs/T1.md").as_posix()
    own = [
        (f"{folder}/.specs/billing/topology.md", "briefs/T1.md"),
        (f"{folder}/.specs/billing/briefs/roadmap.md", "T1.md"),
        (f"{folder}/.specs/mail/topology.md", "billing/briefs/T1.md"),
        (f"{folder}/docs/roadmap.md", ".specs/billing/briefs/T1.md"),
        (".specs/plan/roadmap.md", Path(folder, call[2]).as_posix()),
        ("docs/roadmap.md", full),
    ]
    spent: list[subprocess.CompletedProcess[str]] = []
    for place, written in own:
        _write(repo, place, f"`{written}` is settled.\n")
        spent.append(_audit(inside, *call))
        (repo / place).unlink()

    assert other.returncode == 1 and "NOT SPENT" in other.stdout, _both(other)
    assert [one.returncode for one in spent] == [0] * len(own), "".join(
        _both(one) for one in spent
    )


def test_an_open_line_about_a_neighbour_still_keeps_the_file(
    consumer: Consumer,
) -> None:
    """A control: green before too. Only what frees the file is read more strictly."""
    _write(consumer.repo, ".specs/a/briefs/run.md", "the brief\n")
    _write(
        consumer.repo,
        ".specs/a/roadmap.md",
        "Settled in briefs/run.md.\nbriefs/run.md.v2 is pending.\n",
    )

    result = _audit(consumer, "extraction", "--target", ".specs/a/briefs/run.md")

    assert result.returncode == 1 and "STOP" in result.stdout, _both(result)


# --- which folder a run reads ---------------------------------------------------------------

_GATES = {
    "census": ["census", "--root", ".specs"],
    "kinds": ["kinds", "--root", ".specs/billing"],
    "coverage": ["coverage", "--root", ".specs", "--plan", "PLAN.md"],
    "refs": ["refs", "--target", ".specs/billing"],
    "fundep": ["fundep", "--target", ".specs/billing"],
    "extraction": ["extraction", "--target", ".specs/billing/spec.md"],
    "evidence": ["evidence", "--symbol", "RATES"],
}
_SEARCHED = "  searched in : "
_HOLDS_THE_SCRIPT = "it holds this script, the working folder lies elsewhere"
_BESIDE = "a repository beside the searched folders"


def _project(consumer: Consumer) -> dict[str, int]:
    """`_billing` with a plan and a record. Returns the right exit code of each gate."""
    repo = _billing(consumer)
    _write(repo, "PLAN.md", "`billing` goes\n")
    _write(repo, "roadmap.md", "Settled in .specs/billing/spec.md.\n")
    _commit(repo, "a plan and a record")
    return {gate: int(gate in _SWEEPS) for gate in _GATES}


@pytest.mark.parametrize("held", ["the plugin's folder", "the folder around both"])
@pytest.mark.parametrize("gate", _GATES)
def test_a_plugin_whose_folder_is_under_git_reads_the_project(
    consumer: Consumer, tmp_path: Path, gate: str, held: str
) -> None:
    """With `~/.claude` under git the sweeps searched that, and passed a file that a program reads."""
    right = _project(consumer)[gate]
    before = _audit(consumer, *_GATES[gate])
    _init(tmp_path if held.endswith("both") else tmp_path / "plugin cache")

    after = _audit(consumer, *_GATES[gate])

    assert before.returncode == after.returncode == right, _both(before) + _both(after)
    place = tmp_path.resolve().as_posix()
    around = f"{' ' * len(_SEARCHED)}{place}\n"
    aside = f"  not searched: {place}/plugin cache ({_HOLDS_THE_SCRIPT})\n"
    # The folder around both lies beside those of other tests.
    same = re.sub(rf".* \({_BESIDE}\)\n", "", after.stdout)
    same = same.replace(around, "").replace(aside, "")
    assert same == before.stdout, _both(before) + _both(after)


@pytest.mark.parametrize("gate", _GATES)
@pytest.mark.parametrize("found", [True, False])
def test_a_gate_names_the_folder_it_searched(
    consumer: Consumer, gate: str, found: bool
) -> None:
    _project(consumer)
    args = _GATES[gate]
    if not found:
        args = [*args[:-1], "--ref=none" if gate == "evidence" else "nothing/here"]
        args = [args[0], "--symbol", "RATES", args[-1]] if gate == "evidence" else args

    result = _audit(consumer, *args)

    where = consumer.repo.resolve().as_posix()
    assert f"{_SEARCHED}{where}\n" in result.stdout, _both(result)
    if not found:
        assert result.returncode == (1 if gate == "census" else 2), _both(result)


@pytest.mark.parametrize("mode", [[], ["--per-file"]])
def test_coverage_does_not_pass_a_folder_that_does_not_exist(
    consumer: Consumer, mode: list[str]
) -> None:
    """It covers no file, and with `--per-file` that read as "every entry is dispositioned"."""
    _project(consumer)

    result = _audit(
        consumer, "coverage", "--root", ".specs/bilings", "--plan", "PLAN.md", *mode
    )

    assert result.returncode == 2, _both(result)
    assert "target is no folder: .specs/bilings" in result.stdout, _both(result)


@pytest.mark.parametrize("script", ["a plugin", "a copy in the project"])
def test_from_a_specs_repository_a_sweep_reads_the_project_around_it(
    consumer: Consumer, script: str
) -> None:
    """The census is sent into such a `.specs`. No program, record or code of the project lies there, so
    a gate that looks for them reads the project, also for a name that begins in `.specs`."""
    right = _project(consumer)
    repo = consumer.repo
    _git(repo, "rm", "-q", "-r", "--cached", "--", ".specs")
    _write(repo, ".gitignore", ".specs/\n")
    _write(repo, "tools/audit.py", consumer.script.read_text(encoding="utf-8"))
    _commit(repo, "the specs have a repository of their own")
    specs = repo / ".specs"
    _init(specs)
    _git(specs, "add", "--", ".")
    inside = Consumer(
        consumer.script if script == "a plugin" else repo / "tools/audit.py", specs
    )

    census = _audit(inside, "census", "--root", "billing")
    assert census.returncode == 0 and "CENSUS  billing " in census.stdout, _both(census)
    for gate in ("refs", "fundep", "extraction", "evidence"):
        result = _audit(inside, *_GATES[gate])
        assert result.returncode == right[gate], _both(result)
        assert f" {repo.resolve().as_posix()}\n" in result.stdout, gate
    for sweep in _SWEEPS:
        result = _audit(inside, sweep, "--target", "billing")
        assert result.returncode == 1, _both(result)
        reader = (repo.resolve() / "src/run.py").as_posix()
        assert f"    {reader}:1: " in result.stdout, _both(result)


@pytest.mark.parametrize("where", ["worktree beside", "worktree inside", "submodule"])
def test_a_copy_in_the_project_reads_the_tree_it_is_started_in(
    consumer: Consumer, tmp_path: Path, where: str
) -> None:
    """There the working folder's own files are asked about, and the project's say nothing of them."""
    repo = _billing(consumer)
    _write(repo, "tools/audit.py", consumer.script.read_text(encoding="utf-8"))
    tree = tmp_path / "tree" if where.endswith("beside") else repo / "tree"
    if where == "submodule":
        source = _repository(tmp_path / "source")
        allowed = ("-c", "protocol.file.allow=always")
        _git(repo, *allowed, "submodule", "--quiet", "add", str(source), "tree")
    else:
        _git(repo, "worktree", "add", "-q", "--detach", str(tree))
    _write(tree, ".specs/tariffs/a.json", "{}\n")
    _write(tree, "src/here.py", 'A = open(".specs/tariffs/a.json")\n')

    inside = Consumer(repo / "tools/audit.py", tree)
    census = _audit(inside, "census", "--root", ".specs")
    sweeps = [_audit(inside, sweep, "--target", ".specs/tariffs") for sweep in _SWEEPS]

    assert census.returncode == 0 and ".specs/tariffs " in census.stdout, _both(census)
    for result in sweeps:
        assert result.returncode == 1, _both(result)
        assert _listed(result.stdout) == {"src/here.py"}, _both(result)


@pytest.mark.parametrize("start", ["a folder of the project", "one with an empty .git"])
def test_a_copy_in_the_project_reads_all_of_it(consumer: Consumer, start: str) -> None:
    """A control, green before too."""
    repo = _billing(consumer)
    _write(repo, "tools/audit.py", consumer.script.read_text(encoding="utf-8"))
    folder = repo / "docs"
    _write(folder, "kept.md", "x\n")
    _commit(repo, "a folder that git knows")
    if start.endswith(".git"):
        (folder / ".git").mkdir()

    inside = Consumer(repo / "tools/audit.py", folder)
    result = _audit(inside, "refs", "--target", ".specs/billing")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"src/run.py"}, _both(result)


# --- readers in the folders around the working folder ----------------------------------------

_BETWEEN = {
    "a service of a workspace": ("services/a", True, "services/a"),
    "a service of a monorepo": ("services/a", False, "services/a"),
    "the top of a monorepo": ("services/a", False, "."),
    "the top of a workspace": ("services/a", True, "."),
    "a project without git in a home folder under git": (
        "work/shop",
        False,
        "work/shop",
    ),
}


def _nested(consumer: Consumer, layout: str) -> tuple[Path, Path]:
    """The outer repository, whose service or project has a `.specs/billing`, and where a run starts."""
    service, own, start = _BETWEEN[layout]
    outer = consumer.repo
    _write(outer, f"{service}/.specs/billing/design.md", "the design\n")
    if own:
        _init(outer / service)
    return outer / service, outer / start


@pytest.mark.parametrize("script", ["a plugin", "a copy in the outer repository"])
@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize("layout", _BETWEEN)
def test_a_sweep_finds_a_reader_in_each_repository_around(
    consumer: Consumer, layout: str, sweep: str, script: str
) -> None:
    """A run in the inner folder read that alone, and passed what a program around it reads. A file in
    the service writes the short name, and a run at the top looked for the long one."""
    service, start = _nested(consumer, layout)
    place = consumer.script
    if script != "a plugin":
        place = consumer.repo / ".claude" / "audit.py"
        _write(consumer.repo, ".claude/audit.py", _script_text(consumer))
    inside = Consumer(place, start)
    target = (service / ".specs/billing").relative_to(start).as_posix()
    long = (service / ".specs/billing/design.md").relative_to(consumer.repo).as_posix()

    for reader, name in (
        (consumer.repo / "tools/run.sh", long),
        (service / "run.sh", ".specs/billing/design.md"),
        (service / ".specs/other/run.sh", "billing/design.md"),
    ):
        for typed in (target, (service / ".specs/billing").as_posix()):
            _write(reader.parent, reader.name, f"cat {name}\n")
            found = _audit(inside, sweep, "--target", typed)
            reader.unlink()
            free = _audit(inside, sweep, "--target", typed)
            assert (found.returncode, free.returncode) == (1, 0), (
                f"{name}: {_both(found)}{_both(free)}"
            )
            assert "references : 1" in found.stdout, _both(found)  # read once


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_project_that_lies_in_an_archive_folder_is_read(
    consumer: Consumer, sweep: str
) -> None:
    """Seen from the repository around it, the whole project is a backup, and none of it was read."""
    project = consumer.repo / "backups" / "shop"
    _write(project, ".specs/billing/design.md", "x\n")
    _write(project, "run.sh", "cat .specs/billing/design.md\n")
    _init(project)
    _write(consumer.repo, "backups/old/run.sh", "cat .specs/billing/design.md\n")
    _write(consumer.repo, "tools/audit.py", _script_text(consumer))
    inside = Consumer(consumer.repo / "tools/audit.py", project)

    result = _audit(inside, sweep, "--target", ".specs/billing")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"run.sh"}, _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_project_without_git_around_a_specs_repository_is_read(
    consumer: Consumer, tmp_path: Path, sweep: str
) -> None:
    """Only the `.specs` is a repository there, so none lies around it that names the project."""
    project = tmp_path / "no git here"
    _write(project, ".specs/billing/design.md", "x\n")
    _init(project / ".specs")
    _write(project, "run.sh", "cat .specs/billing/design.md\n")

    result = _audit(
        Consumer(consumer.script, project / ".specs"), sweep, "--target", "billing"
    )

    assert result.returncode == 1 and "run.sh:1: " in result.stdout, _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_reads_the_repository_of_a_target_beside_the_project(
    consumer: Consumer, tmp_path: Path, sweep: str
) -> None:
    """No repository around the working folder holds that target, nor the file that reads it."""
    beside = _repository(tmp_path / "beside")
    _write(beside, ".specs/billing/design.md", "x\n")
    _write(beside, "run.sh", "cat .specs/billing/design.md\n")
    target = os.path.relpath(beside / ".specs/billing", consumer.repo)

    result = _audit(consumer, sweep, "--target", target)

    assert result.returncode == 1 and "run.sh:1: " in result.stdout, _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_of_two_targets_with_one_path_the_nearest_is_meant(
    consumer: Consumer, sweep: str
) -> None:
    """The one around the project is another target, so what it holds may read this one."""
    service, start = _nested(consumer, "a service of a monorepo")
    reader = "services/a/.specs/billing/design.md"
    _write(consumer.repo, ".specs/billing/run.sh", f"cat {reader}\n")
    _write(service, ".specs/billing/run.sh", "cat .specs/billing/design.md\n")

    result = _audit(
        Consumer(consumer.script, start), sweep, "--target", ".specs/billing"
    )

    assert result.returncode == 1 and "references : 1" in result.stdout, _both(result)
    assert reader in result.stdout, _both(result)


def _script_text(consumer: Consumer) -> str:
    return consumer.script.read_text(encoding="utf-8")


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
@pytest.mark.parametrize("behind", ["a repository", "a plain folder"])
@pytest.mark.parametrize("known", ["by the shell", "by a copy in the project"])
@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_finds_the_project_around_a_linked_specs_folder(
    consumer: Consumer, tmp_path: Path, sweep: str, known: str, behind: str
) -> None:
    """Started behind the link, the real folder has another name and no project around it."""
    store = tmp_path / "store" / "shop-specs"
    _write(store, "billing/design.md", "the design\n")
    if behind == "a repository":
        _init(store)
    repo = consumer.repo
    (repo / ".specs").symlink_to(store, target_is_directory=True)
    _write(repo, "run.sh", "cat .specs/billing/design.md\n")
    script, env = consumer.script, {"PWD": (repo / ".specs").as_posix()}
    if known != "by the shell":
        _write(repo, "tools/audit.py", _script_text(consumer))
        script, env = repo / "tools/audit.py", {"PWD": "/"}

    found = _audit(
        Consumer(script, repo / ".specs"), sweep, "--target", "billing", env=env
    )
    _write(store, "other/run.sh", "cat billing/design.md\n")
    (repo / "run.sh").unlink()
    beside = _audit(consumer, sweep, "--target", ".specs/billing")

    assert found.returncode == 1 and "run.sh:1: " in found.stdout, _both(found)
    assert beside.returncode == 1 and "other/run.sh:1: " in beside.stdout, _both(beside)


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_file_behind_a_linked_specs_folder_writes_paths_from_the_project(
    consumer: Consumer, tmp_path: Path, sweep: str
) -> None:
    """The real folder of that file lies outside the project whose path it writes."""
    store = tmp_path / "store" / "shop-specs"
    _write(store, "billing/design.md", "the design\n")
    _write(store, "other/run.sh", "cat .specs/billing/design.md\n")
    (consumer.repo / ".specs").symlink_to(store, target_is_directory=True)
    target = (consumer.repo / ".specs/billing").as_posix()

    result = _audit(consumer, sweep, "--target", target)

    assert result.returncode == 1 and "other/run.sh:1: " in result.stdout, _both(result)


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
def test_a_record_behind_a_linked_specs_folder_settles_by_the_path_from_the_project(
    consumer: Consumer, tmp_path: Path
) -> None:
    store = tmp_path / "store" / "shop-specs"
    _write(store, "billing/run.md", "the brief\n")
    _write(store, "roadmap.md", "Settled in .specs/billing/run.md.\n")
    (consumer.repo / ".specs").symlink_to(store, target_is_directory=True)
    inside = Consumer(consumer.script, consumer.repo / ".specs")
    env = {"PWD": inside.repo.as_posix()}

    result = _audit(inside, "extraction", "--target", "billing/run.md", env=env)

    assert result.returncode == 0 and "SPENT" in result.stdout, _both(result)


def test_refs_finds_the_bare_name_of_a_file_at_the_top_of_specs(
    consumer: Consumer,
) -> None:
    """Such a name is the path from there. No slash follows it, as one does after a folder's name."""
    repo = consumer.repo
    _write(repo, ".specs/notes.md", "x\n")
    _write(repo, ".specs/billing/design.md", "The reason is in notes.md.\n")
    _write(repo, ".specs/other/design.md", "See release-notes.md and old/notes.md.\n")

    result = _audit(consumer, "refs", "--target", ".specs/notes.md")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {".specs/billing/design.md"}, _both(result)


def test_refs_takes_a_folders_name_for_a_path_only_before_a_slash(
    consumer: Consumer,
) -> None:
    """`.specs/billing` is `billing` in a file of `.specs`, and most lines there mean the topic."""
    _write(consumer.repo, ".specs/billing/design.md", "x\n")
    word = "echo and/or billing, see old/billing/a.md\n"
    _write(consumer.repo, ".specs/other/run.sh", word)

    free = _audit(consumer, "refs", "--target", ".specs/billing")
    _write(consumer.repo, ".specs/other/run.sh", f"{word}cat ./billing/design.md\n")
    found = _audit(consumer, "refs", "--target", ".specs/billing")

    assert free.returncode == 0, _both(free)
    assert found.returncode == 1 and "references : 1" in found.stdout, _both(found)


@pytest.mark.parametrize(
    ("target", "reader", "line", "exits"),
    [
        ("services/a/tasks/fix.md", "services/a/README.md", "see tasks/fix.md", 1),
        ("services/a/tasks/fix.md", "services/a/README.md", "[x](./tasks/fix.md)", 1),
        ("services/a/tasks/fix.md", "services/a/docs/b.md", "_../tasks/fix.md_", 1),
        ("services/a/tasks/fix.md", "services/run.sh", "cat a/tasks/fix.md", 1),
        ("services/a/.specs/billing", "services/run.sh", "ls a/.specs/billing/x", 1),
        (".specs/billing", ".specs/mail/spec.md", "[x](../billing/design.md)", 1),
        (".specs/billing", ".specs/mail/spec.md", "[x](../billing), ./new", 1),
        (".specs/billing", ".specs/mail/spec.md", "[x](../billing-v2), or billing", 0),
        ("services/a/tasks/fix.md", "services/b/run.sh", "cat ../a/tasks/fix.md", 1),
        ("services/a/.specs/billing", "services/b/x.sh", "ls ../a/.specs/billing/x", 1),
        ("services/a/tasks/fix.md", "services/b/README.md", "see tasks/fix.md", 0),
        ("services/a/tasks/fix.md", "services/a/x.md", "../b/tasks/fix.md", 0),
        ("services/a/tasks/fix.md", "services/a/x.md", "old/tasks/fix.md", 0),
        ("services/a/tasks/fix.md", "services/a/x.md", "tasks/fix.md.bak", 0),
        ("services/a/tasks/fix.md", "services/a/x.md", "subtasks/fix.md", 0),
    ],
)
def test_a_sweep_counts_the_path_from_each_folder_that_holds_the_reader(
    consumer: Consumer, target: str, reader: str, line: str, exits: int
) -> None:
    """A service of a monorepo writes the path from its own folder, and that means its own file."""
    _write(consumer.repo, f"{target}/x" if "billing" in target else target, "x\n")
    _write(consumer.repo, reader, f"{line}\n")

    for sweep in _SWEEPS if reader.endswith(".sh") else ("refs",):
        result = _audit(consumer, sweep, "--target", target)

        assert result.returncode == exits, _both(result)
        assert _listed(result.stdout) == ({reader} if exits else set()), _both(result)


@pytest.mark.parametrize(
    ("record", "name"),
    [
        ("services/b/roadmap.md", ".specs/billing/briefs/T1.md"),
        (".specs/billing/part/topology.md", "briefs/T1.md"),
    ],
)
def test_a_record_settles_the_brief_that_lies_nearest_to_it(
    consumer: Consumer, record: str, name: str
) -> None:
    """From the record's folder the path leads to a brief of its own, from further up to the target."""
    target = ".specs/billing/briefs/T1.md"
    nearest = (Path(record).parent / name).as_posix()
    for brief in (target, nearest):
        _write(consumer.repo, brief, "the brief\n")
    _write(consumer.repo, record, f"`{name}` is settled.\n")

    other = _audit(consumer, "extraction", "--target", target)
    own = _audit(consumer, "extraction", "--target", nearest)

    assert other.returncode == 1 and "NOT SPENT" in other.stdout, _both(other)
    assert own.returncode == 0 and "SPENT" in own.stdout, _both(own)


@pytest.mark.parametrize("gate", [*_SWEEPS, "extraction"])
def test_an_answer_names_the_target_in_full(consumer: Consumer, gate: str) -> None:
    """A copy of the script in a monorepo reads a path from the top, where one of that name may lie."""
    repo = consumer.repo
    target = ".specs/billing/briefs/T1.md"
    _write(repo, ".claude/audit.py", _script_text(consumer))
    for folder in (repo, repo / "services/a"):
        _write(folder, target, "x\n")
    _commit(repo, "a monorepo")

    inside = Consumer(repo / ".claude/audit.py", repo / "services/a")
    result = _audit(inside, gate, "--target", target)

    assert _rows_of(result.stdout, "target") == [(repo.resolve() / target).as_posix()]


def test_refs_reads_a_long_file_to_its_end(consumer: Consumer) -> None:
    """Only its first 8,000 bytes say whether it is binary."""
    _write(consumer.repo, ".specs/billing/design.md", "x\n")
    _write(consumer.repo, "long.md", "a line\n" * 2000 + "see .specs/billing/\n")

    result = _audit(consumer, "refs", "--target", ".specs/billing")

    assert result.returncode == 1 and "long.md:2001: " in result.stdout, _both(result)


@pytest.mark.parametrize("gate", _GATES)
def test_the_plugins_repository_says_nothing_of_a_project_without_git(
    consumer: Consumer, tmp_path: Path, gate: str
) -> None:
    """Started there, every gate read the plugin's folder: a census passed its files, and a symbol was
    implemented by its code."""
    plugins = tmp_path / "plugin cache"
    _write(plugins, ".specs/billing/spec.md", "RATES\n")
    _write(plugins, "PLAN.md", "`billing` goes\n")
    _write(plugins, "roadmap.md", "Settled in .specs/billing/spec.md.\n")
    _write(plugins, "src/run.py", _READS_RATES)
    _init(plugins)
    _commit(plugins, "a plugin that looks like a project")
    bare = tmp_path / "no git here"
    _write(bare, ".specs/billing/odd.zzz", "of no kind\n")
    _write(bare, ".specs/billing/spec.md", "x\n")
    _write(bare, "PLAN.md", "nothing\n")

    result = _audit(Consumer(consumer.script, bare), *_GATES[gate])

    right = {"census": 2, "evidence": 2, "refs": 0, "fundep": 0}.get(gate, 1)
    assert result.returncode == right, _both(result)
    place = plugins.resolve().as_posix()
    said = result.stdout.replace(f"{place} ({_HOLDS_THE_SCRIPT})", "")
    assert place not in said, _both(result)


def test_what_allows_a_delete_counts_only_in_the_project(consumer: Consumer) -> None:
    """The same record around the project, or code of another repository, shows nothing of its work."""
    service, _ = _nested(consumer, "a service of a workspace")
    _write(service, ".specs/billing/run.md", "the brief\n")
    inside = Consumer(consumer.script, service)
    extraction = ("extraction", "--target", ".specs/billing/run.md")
    record = "services/a/.specs/billing/run.md"
    _write(service, "readme.md", "x\n")
    _commit(service, "a service")
    _write(consumer.repo, "src/rates.py", "RATES = {}\n")
    _commit(consumer.repo, "code around the service")

    _write(consumer.repo, "roadmap.md", f"Settled in {record}.\n")
    around = _audit(inside, *extraction)
    _write(service, "roadmap.md", "Settled in .specs/billing/run.md.\n")
    settled = _audit(inside, *extraction)
    _write(consumer.repo, "roadmap.md", f"{record} is still open.\n")
    still_open = _audit(inside, *extraction)
    evidence = _audit(inside, "evidence", "--symbol", "RATES")

    assert [r.returncode for r in (around, settled, still_open)] == [1, 0, 1], (
        _both(around) + _both(settled) + _both(still_open)
    )
    assert "NOT SPENT" in around.stdout and "STOP" in still_open.stdout
    assert evidence.returncode == 1 and "ABSENT" in evidence.stdout, _both(evidence)


def test_a_symbol_shared_around_the_project_proves_nothing(consumer: Consumer) -> None:
    service, _ = _nested(consumer, "a service of a workspace")
    _write(service, "src/rates.py", "RATES = {}\n")
    _commit(service, "the code")
    inside = Consumer(consumer.script, service)

    alone = _audit(inside, "evidence", "--symbol", "RATES")
    for folder in ("one", "two"):
        _write(consumer.repo, f".specs/{folder}/spec.md", "RATES\n")
    shared = _audit(inside, "evidence", "--symbol", "RATES")

    assert (alone.returncode, shared.returncode) == (0, 1), _both(alone) + _both(shared)
    assert "it is SHARED" in shared.stdout, _both(shared)


# Reads 5 files around the working folder instead of 100,000.
_FEW = "import re, runpy, sys; sys.argv.pop(0); s = open(sys.argv[0], encoding='utf-8').read(); n = {'__name__': '__main__', '__file__': sys.argv[0]}; exec(compile(re.sub(r'(?m)^FILES_AROUND = .*$', 'FILES_AROUND = 5', s), sys.argv[0], 'exec'), n)"


@pytest.mark.parametrize("sweep", [*_SWEEPS, "extraction"])
def test_a_large_folder_around_the_project_is_no_pass(
    consumer: Consumer, sweep: str
) -> None:
    """A home folder under git may hold a million files. The answer names two ways on, and they work."""
    service, _ = _nested(consumer, "a service of a workspace")
    _write(service, "roadmap.md", "Settled in .specs/billing/design.md.\n")
    for number in range(9):
        _write(consumer.repo, f"photos/{number}.txt", "x\n")
        _write(service, f"src/{number}.txt", "x\n")
    _write(consumer.repo, "node_modules/lib/index.js", "x\n")
    target = ".specs/billing" + "/design.md" * (sweep == "extraction")
    if sweep == "refs":
        (service / "roadmap.md").unlink()
    inside = Consumer(consumer.script, service)

    def run(*more: str) -> subprocess.CompletedProcess[str]:
        return _audit(inside, sweep, "--target", target, *more, start=("-c", _FEW))

    stopped = run()
    ways = re.findall(r"^ +--within ('[^']+'|\S+) ", stopped.stdout, re.M)
    found = [run("--within", shlex.split(way)[0]) for way in ways]
    _write(consumer.repo, "zoo/run.sh", "cat services/a/.specs/billing/design.md\n")
    _write(consumer.repo, "zoo/roadmap.md", f"services/a/{target} is still open\n")
    late = [run("--within", shlex.split(way)[0]) for way in ways]

    assert stopped.returncode == 2 and "over 5 more files" in stopped.stdout, _both(
        stopped
    )
    assert "PASS" not in stopped.stdout and "SPENT" not in stopped.stdout
    here, outer = (one.resolve().as_posix() for one in (service, consumer.repo))
    assert [shlex.split(way)[0] for way in ways] == [outer, here], _both(stopped)
    assert f"a reader elsewhere in {outer} is then not seen" in stopped.stdout
    assert _passed_over(stopped.stdout).keys() == {outer}, _both(stopped)
    assert _passed_over(late[0].stdout).keys() == set(), _both(late[0])
    assert _passed_over(late[1].stdout).keys() == {outer}, _both(late[1])
    assert [r.returncode for r in found] == [0, 0], _both(found[0]) + _both(found[1])
    assert [r.returncode for r in late] == [1, 0], _both(late[0]) + _both(late[1])


def _passed_over(stdout: str) -> dict[str, str]:
    """What an answer says that it did not read, each with its reason."""
    block = re.search(r"^  not searched: (.*(?:\n {16}.*)*)", stdout, re.M)
    rows: dict[str, str] = {}
    for line in block[1].splitlines() if block else []:
        place, reason = line.strip().removesuffix(")").rsplit(" (", 1)
        rows[place] = reason
    return rows


@pytest.mark.parametrize("sweep", [*_SWEEPS, "extraction"])
def test_a_search_that_was_cut_says_so_when_it_found_something(
    consumer: Consumer, sweep: str
) -> None:
    """What it found may be nothing, and the call that leaves it out would lead past the real reader."""
    service, _ = _nested(consumer, "a service of a workspace")
    outer = consumer.repo
    _write(outer, "run.sh", "cat .specs/billing/design.md\n")
    _write(outer, "roadmap.md", ".specs/billing/design.md is still open\n")
    for number in range(9):
        _write(outer, f"photos/{number}.txt", "x\n")
    _write(outer, "photos/more/run.sh", "cat services/a/.specs/billing/design.md\n")
    target = ".specs/billing" + "/design.md" * (sweep == "extraction")
    inside = Consumer(consumer.script, service)

    cut = _audit(inside, sweep, "--target", target, start=("-c", _FEW))
    whole = _audit(inside, sweep, "--target", target)

    place = outer.resolve().as_posix()
    assert (cut.returncode, whole.returncode) == (1, 1), _both(cut) + _both(whole)
    assert "NOT ALL WAS READ" in cut.stdout and "NOT ALL" not in whole.stdout
    assert re.findall(r"--within (.*?)(?: reads|$)", cut.stdout, re.M) == [
        shlex.quote(place)
    ], _both(cut)
    assert _passed_over(cut.stdout).keys() == {place}, _both(cut)
    assert place not in _rows_of(cut.stdout, "searched in"), _both(cut)
    assert _passed_over(whole.stdout) == {}, _both(whole)


def test_a_brief_that_has_not_run_still_says_that_the_search_was_cut(
    consumer: Consumer,
) -> None:
    service, _ = _nested(consumer, "a service of a workspace")
    _write(service, ".specs/billing/run.md", "DO NOT RUN THIS YET\n")
    for number in range(9):
        _write(consumer.repo, f"photos/{number}.txt", "x\n")
    call = ("extraction", "--target", ".specs/billing/run.md")

    result = _audit(Consumer(consumer.script, service), *call, start=("-c", _FEW))

    assert result.returncode == 1 and "OWN TEXT" in result.stdout, _both(result)
    assert "NOT ALL WAS READ" in result.stdout, _both(result)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_search_cut_in_a_workspace_did_not_reach_the_folder_around_it(
    consumer: Consumer, sweep: str
) -> None:
    """The call that reads the workspace whole would leave out a reader further out without a word."""
    outer, workspace = consumer.repo, consumer.repo / "ws"
    service = workspace / "api"
    _write(service, ".specs/billing/design.md", "x\n")
    for number in range(9):
        _write(workspace, f"photos/{number}.txt", "x\n")
    _write(outer, "run.sh", "cat ws/api/.specs/billing/design.md\n")
    for folder in (service, workspace):
        _init(folder)
    inside = Consumer(consumer.script, service)

    cut = _audit(inside, sweep, "--target", ".specs/billing", start=("-c", _FEW))
    way = re.search(r"--within ('[^']+'|\S+) reads them all", cut.stdout)
    assert cut.returncode == 2 and way is not None, _both(cut)
    limit = shlex.split(way[1])[0]
    whole = _audit(inside, sweep, "--target", ".specs/billing", "--within", limit)

    outside = outer.resolve().as_posix()
    assert _passed_over(cut.stdout) == {
        workspace.resolve().as_posix(): "only a part of it: too many files",
        outside: "not reached",
    }, _both(cut)
    assert f"a reader elsewhere in {outside} is then not seen" in cut.stdout
    assert whole.returncode == 1 and "/run.sh:1: " in whole.stdout, _both(whole)


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_large_repository_of_the_target_is_read_after_the_project(
    consumer: Consumer, tmp_path: Path, sweep: str
) -> None:
    """Only the files around the project have a limit, so its own are read whatever lies elsewhere."""
    beside = tmp_path / "libs" / "a" / "b"
    _write(beside, ".specs/billing/design.md", "x\n")
    for number in range(9):
        _write(beside, f"photos/{number}.txt", "x\n")
    _init(beside)
    target = Path(os.path.relpath(beside / ".specs/billing", consumer.repo)).as_posix()
    _write(consumer.repo, "run.sh", f"cat {target}/design.md\n")

    cut = _audit(consumer, sweep, "--target", target, start=("-c", _FEW))

    assert cut.returncode == 1 and "run.sh:1: " in cut.stdout, _both(cut)
    assert _passed_over(cut.stdout).keys() == {beside.resolve().as_posix()}


def _rows_of(stdout: str, label: str) -> list[str]:
    block = re.search(rf"^  {label:<12}: (.*(?:\n {{16}}.*)*)", stdout, re.M)
    return [line.strip() for line in block[1].splitlines()] if block else []


@pytest.mark.parametrize("sweep", _SWEEPS)
def test_the_call_that_leaves_hits_out_stands_after_each_file_that_holds_one(
    consumer: Consumer, sweep: str
) -> None:
    """A real reader stood behind "+12 more", and the printed call passed it."""
    service, _ = _nested(consumer, "a service of a workspace")
    for number in range(40):
        _write(consumer.repo, f"b/{number}.sh", "cat .specs/billing/design.md\n" * 2)
    reader = "cd services/a && cat .specs/billing/design.md\n"
    _write(consumer.repo, "zoo/run.sh", reader)
    inside = Consumer(consumer.script, service)

    result = _audit(inside, sweep, "--target", ".specs/billing")
    before, call, _ = result.stdout.partition("\n  --within ")
    _write(service, "run.sh", "cat .specs/billing-v2\n")
    own = _audit(inside, sweep, "--target", ".specs/billing")

    assert result.returncode == 1 and call, _both(result)
    outer = consumer.repo.resolve().as_posix()
    named = [f"b/{number}.sh" for number in range(40)] + ["zoo/run.sh"]
    assert [one for one in named if f" {outer}/{one}" not in before] == []
    assert own.returncode == 1 and "--within" not in own.stdout, _both(own)


@pytest.mark.parametrize("within", ["src", "nowhere", "../elsewhere"])
def test_a_sweep_refuses_a_limit_that_leaves_out_the_target(
    consumer: Consumer, within: str
) -> None:
    _billing(consumer)

    result = _audit(consumer, "refs", "--target", ".specs/billing", "--within", within)

    assert result.returncode == 2 and "--within" in result.stdout, _both(result)


def test_a_sweep_reads_a_workspace_that_is_no_repository_when_told_to(
    consumer: Consumer, tmp_path: Path
) -> None:
    _write(consumer.repo, ".specs/billing/design.md", "x\n")
    _write(tmp_path, "run.sh", "cat 'consumer repo/.specs/billing/design.md'\n")

    told = _audit(
        consumer, "refs", "--target", ".specs/billing", "--within", str(tmp_path)
    )

    assert told.returncode == 1 and "run.sh:1: " in told.stdout, _both(told)


def test_a_hit_that_lies_around_the_project_shows_how_to_leave_it_out(
    consumer: Consumer,
) -> None:
    """Another service may have a target of the same path, and a worktree lies in its main checkout."""
    service, _ = _nested(consumer, "a service of a workspace")
    _write(consumer.repo, "services/b/readme.md", "see .specs/billing/design.md\n")
    inside = Consumer(consumer.script, service)

    result = _audit(inside, "refs", "--target", ".specs/billing")
    printed = re.search(r"^  --within (.*)$", result.stdout, re.M)
    assert result.returncode == 1 and printed is not None, _both(result)
    limit = shlex.split(printed[1])[0]
    limited = _audit(inside, "refs", "--target", ".specs/billing", "--within", limit)

    assert limited.returncode == 0, _both(limited)
    outer = consumer.repo.resolve().as_posix()
    assert _passed_over(limited.stdout) == {outer: "--within leaves it out"}


@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize("form", ["from the repository around", "in full"])
def test_a_hit_that_can_only_mean_this_target_shows_no_way_to_leave_it_out(
    consumer: Consumer, sweep: str, form: str
) -> None:
    service, _ = _nested(consumer, "a service of a workspace")
    path = "services/a/.specs/billing/design.md"
    if form == "in full":
        path = (consumer.repo.resolve() / path).as_posix()
    _write(consumer.repo, "a.sh", "cat .specs/billing/design.md\n")
    inside = Consumer(consumer.script, service)

    unsure = _audit(inside, sweep, "--target", ".specs/billing")
    _write(consumer.repo, "b.sh", f"cat '{path}'\n")
    sure = _audit(inside, sweep, "--target", ".specs/billing")

    assert (unsure.returncode, sure.returncode) == (1, 1), _both(unsure) + _both(sure)
    assert "\n  --within " in unsure.stdout, _both(unsure)
    assert "/b.sh:1: " in sure.stdout and "--within" not in sure.stdout, _both(sure)


@pytest.mark.parametrize("gate", [*_SWEEPS, "extraction", "evidence"])
def test_a_repository_that_only_holds_the_script_is_named_and_not_searched(
    consumer: Consumer, tmp_path: Path, gate: str
) -> None:
    """With `~/.claude` under git its transcripts name every target. One that lies around the project,
    or in it, is searched as any other."""
    aside = tmp_path / "script aside"
    _write(aside, "run.sh", "cat .specs/billing/spec.md\n")
    _write(aside, "tools/audit.py", _script_text(consumer))
    _init(aside)
    _project(consumer)
    _write(consumer.repo, "vendor/audit.py", _script_text(consumer))
    _init(consumer.repo / "vendor")

    apart, inside, none = (
        _audit(Consumer(script, consumer.repo), *_GATES[gate])
        for script in (
            aside / "tools/audit.py",
            consumer.repo / "vendor/audit.py",
            consumer.script,
        )
    )

    place = aside.resolve().as_posix()
    assert _passed_over(apart.stdout) == {place: _HOLDS_THE_SCRIPT}
    assert "script aside/run.sh" not in apart.stdout, _both(apart)
    beside = {} if gate == "evidence" else {place: _BESIDE}
    assert _passed_over(inside.stdout) == _passed_over(none.stdout) == beside


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_names_a_link_that_it_does_not_follow(
    consumer: Consumer, tmp_path: Path, sweep: str
) -> None:
    repo = consumer.repo
    _write(repo, "tasks/fix.md", "x\n")
    _write(tmp_path, "store/run.sh", "cat tasks/fix.md\n")
    (repo / ".specs").symlink_to(tmp_path / "store", target_is_directory=True)
    (repo / "same").symlink_to(repo / "tasks", target_is_directory=True)
    (repo / "gone").symlink_to(tmp_path / "nowhere")

    result = _audit(consumer, sweep, "--target", "tasks/fix.md")

    assert _passed_over(result.stdout) == {".specs": "a link to a folder elsewhere"}


@pytest.mark.skipif(
    os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs a file that cannot be opened",
)
@pytest.mark.parametrize("sweep", _SWEEPS)
def test_a_sweep_names_what_it_cannot_open(consumer: Consumer, sweep: str) -> None:
    repo = consumer.repo
    _write(repo, "tasks/fix.md", "x\n")
    for number in range(7):
        _write(repo, f"shut/{number}.sh", "cat tasks/fix.md\n")
        (repo / f"shut/{number}.sh").chmod(0)
    _write(repo, "dark/run.sh", "cat tasks/fix.md\n")
    _write(repo, "listed/run.sh", "cat tasks/fix.md\n")
    (repo / "dark").chmod(0)
    (repo / "listed").chmod(0o444)
    try:
        result = _audit(consumer, sweep, "--target", "tasks/fix.md")
        _write(repo, "open.sh", "cat tasks/fix.md\n")
        found = _audit(consumer, sweep, "--target", "tasks/fix.md")
    finally:
        (repo / "dark").chmod(0o755)
        (repo / "listed").chmod(0o755)

    rows = _passed_over(result.stdout)
    assert result.returncode == 2 and len(rows) == 6, _both(result)
    assert "... +4 more" in rows and set(rows.values()) == {"it cannot be opened"}
    assert "could not measure tasks/fix.md: 9 file(s)" in result.stdout, _both(result)
    assert "PASS" not in result.stdout, _both(result)
    assert found.returncode == 1 and _listed(found.stdout) == {"open.sh"}, _both(found)


@_modes_hold
def test_a_brief_is_not_spent_beside_a_record_that_nobody_can_open(
    consumer: Consumer,
) -> None:
    """The record in the shut folder calls the brief open, and the answer was SPENT."""
    repo = _lay(
        consumer, {_BRIEF: "do it", ".specs/mail/roadmap.md": f"{_BRIEF}: OPEN"}
    )
    _write(repo, ".specs/billing/topology.md", "- briefs/run.md: D-3\n")
    call = ("extraction", "--target", _BRIEF)

    seen = _audit(consumer, *call)
    (repo / ".specs/mail").chmod(0)
    try:
        shut = _audit(consumer, *call)
    finally:
        (repo / ".specs/mail").chmod(0o755)
    _write(repo, ".specs/mail/roadmap.md", "nothing\n")
    free = _audit(consumer, *call)

    assert seen.returncode == 1 and "STOP" in seen.stdout, _both(seen)
    assert shut.returncode == 2 and "could not measure" in shut.stdout, _both(shut)
    assert "SPENT" not in shut.stdout, _both(shut)
    assert free.returncode == 0 and "  SPENT  " in free.stdout, _both(free)


@_modes_hold
@pytest.mark.parametrize("sweep", _SWEEPS)
def test_what_cannot_be_opened_stands_before_what_is_never_read(
    consumer: Consumer, tmp_path: Path, sweep: str
) -> None:
    """It stood behind the rows of other checkouts, which are there on every run."""
    repo = consumer.repo
    _write(repo, "tasks/fix.md", "x\n")
    _write(repo, "shut.sh", "cat tasks/fix.md\n")
    _repository(tmp_path / "clone")
    (repo / "shut.sh").chmod(0)

    result = _audit(consumer, sweep, "--target", "tasks/fix.md")

    rows = {"shut.sh": "it cannot be opened"}
    rows[(tmp_path / "clone").resolve().as_posix()] = _BESIDE
    assert list(_passed_over(result.stdout).items()) == list(rows.items())


@pytest.mark.parametrize("known", ["ignored", "untracked"])
def test_a_home_folder_under_git_that_holds_the_plugin_allows_nothing(
    consumer: Consumer, known: str
) -> None:
    """The project below it has no git, and its repository holds the plugin alone: the plugin's code
    and records said that the project's work is done, and a gate read the home's folder of that name."""
    home, project = consumer.repo, consumer.repo / "work" / "shop"
    _write(home, ".claude/tools/audit.py", _script_text(consumer))
    _write(home, ".claude/rates.py", "RATES = {}\n")
    _write(home, ".claude/roadmap.md", "Settled in .specs/billing/run.md.\n")
    if known == "ignored":
        _write(home, ".gitignore", "*\n!/.gitignore\n!/.claude/\n!/.claude/**\n")
    _git(home, "add", "-A")
    _commit(home, "the plugin")
    _write(home, ".specs/billing/notes.md", "x\n")
    _write(project, ".specs/billing/run.md", "RATES\n")
    _write(project, ".specs/billing/odd.zzz", "of no kind\n")
    inside = Consumer(home / ".claude/tools/audit.py", project)

    code = _audit(inside, "evidence", "--symbol", "RATES")
    record = _audit(inside, "extraction", "--target", ".specs/billing/run.md")
    kinds = _audit(inside, "kinds", "--root", ".specs/billing")
    census = _audit(inside, "census", "--root", ".specs/billing")
    _write(home, "notes.md", "see .specs/billing/run.md\n")
    reader = _audit(inside, "refs", "--target", ".specs/billing")

    assert code.returncode == 1 and "ABSENT" in code.stdout, _both(code)
    assert record.returncode == 1 and "NOT SPENT" in record.stdout, _both(record)
    assert kinds.returncode == 1 and "odd.zzz" in kinds.stdout, _both(kinds)
    assert "odd.zzz" in census.stdout and "notes.md" not in census.stdout
    assert reader.returncode == 1 and "/notes.md:1: " in reader.stdout, _both(reader)
    assert f"\n  --within {shlex.quote(project.resolve().as_posix())}" in reader.stdout


def test_a_project_that_ignores_its_specs_still_holds_them(consumer: Consumer) -> None:
    """Started in there by a copy in the project, its code and records count as from the top."""
    repo = consumer.repo
    _write(repo, ".gitignore", "/.specs/\n")
    _write(repo, "tools/audit.py", _script_text(consumer))
    _write(repo, "src/rates.py", "RATES = {}\n")
    _commit(repo, "a project")
    _write(repo, ".specs/billing/spec.md", "RATES\n")

    inside = Consumer(repo / "tools/audit.py", repo / ".specs")
    result = _audit(inside, "evidence", "--symbol", "RATES")

    assert result.returncode == 0 and "IMPLEMENTED" in result.stdout, _both(result)


def test_a_sweep_knows_a_file_that_a_side_branch_added_and_took_away(
    consumer: Consumer,
) -> None:
    """Git leaves such a branch out of a path's history, unless it is asked for the full one."""
    repo = consumer.repo
    _write(repo, "readme.md", "x\n")
    _commit(repo, "a start")
    start = _git(repo, "rev-parse", "HEAD").strip()
    _git(repo, "checkout", "-q", "-b", "side")
    _write(repo, ".specs/draft/plan.md", "x\n")
    _commit(repo, "a draft")
    _git(repo, "rm", "-q", "-r", "--", ".specs/draft")
    _commit(repo, "no draft")
    _git(repo, "checkout", "-q", "--detach", start)
    _git(repo, "merge", "-q", "--no-ff", "-m", "the side branch", "side")

    result = _audit(consumer, "refs", "--target", ".specs/draft")

    assert result.returncode == 0, _both(result)
    assert f"{_NOT_ON_DISK}the history of HEAD. " in result.stdout, _both(result)


def test_a_name_that_only_git_still_has_is_no_answer_about_the_new_one(
    consumer: Consumer,
) -> None:
    """After a move, the old name has no reader and passes. The note says that nothing is there."""
    repo = _billing(consumer)
    _git(repo, "mv", ".specs/billing", ".specs/invoices")
    _write(repo, "src/run.py", 'A = open(".specs/invoices/rates.json")\n')

    old = _audit(consumer, "fundep", "--target", ".specs/billing")
    new = _audit(consumer, "fundep", "--target", ".specs/invoices")

    assert (old.returncode, new.returncode) == (0, 1), _both(old) + _both(new)
    assert "Nothing of that name is there to delete" in old.stdout, _both(old)


# --- where the path in a file leads ----------------------------------------------------------

_RATES = ".specs/billing/rates.json"
_BRIEF = ".specs/billing/briefs/run.md"
_PLAN = ".specs/billing/cleanup-plan.md"
_PLAN_CALL = ("coverage", "--root", ".specs/billing", "--per-file", "--plan", "plan.md")


def _lay(consumer: Consumer, files: dict[str, str]) -> Path:
    """The repository with these files, committed."""
    for name, text in files.items():
        _write(consumer.repo, name, f"{text}\n")
    _commit(consumer.repo, "the files of a case")
    return consumer.repo


# How a program may write the path of `.specs/billing/rates.json`: the program, and what it holds.
_PROGRAMS = {
    "beside it": (".specs/billing/m.sh", "python m.py ./rates.json"),
    "from a folder below": (".specs/billing/tools/m.sh", "cat ../rates.json"),
    "behind a variable": (".specs/billing/m.sh", 'cat "$HERE/rates.json"'),
    "behind a call": (".specs/billing/m.sh", 'cat "$(dirname "$0")/rates.json"'),
    "behind a call, one up": (
        ".specs/billing/tools/m.sh",
        'cat "$(dirname "$0")/../rates.json"',
    ),
    "in an f-string": (".specs/billing/m.py", 'open(f"{HERE}/rates.json")'),
    "its bare name beside it": (".specs/billing/m.py", 'open("rates.json")'),
    "the folder in a variable": (
        "tools/m.sh",
        'SPEC=.specs/billing\ncat "$SPEC/rates.json"',
    ),
    "the folder and the name apart": (
        "tools/m.py",
        'SPEC = ".specs/billing"\nopen(os.path.join(SPEC, "rates.json"))',
    ),
    "after a change of folder": ("tools/m.sh", "cd .specs/billing\ncat rates.json"),
    "in parts": (
        "tools/m.py",
        'open(os.path.join(".specs", "billing", "rates.json"))',
    ),
    "with backslashes": ("tools/m.ps1", "Get-Content .specs\\billing\\rates.json"),
    "in a Makefile": ("Makefile", "x:\n\tcat .specs/billing/rates.json"),
    "in package.json": (
        "package.json",
        '{"scripts": {"x": "cat .specs/billing/rates.json"}}',
    ),
    "in a module": ("tools/m.mjs", 'read(".specs/billing/rates.json")'),
    "in a script without an ending": (
        "bin/m",
        "#!/bin/sh\ncat .specs/billing/rates.json",
    ),
    "after a change of folder, with ./": (
        "Makefile",
        "x:\n\tcd .specs/billing && cat ./rates.json",
    ),
    "in a working directory": (
        ".github/workflows/a.yml",
        "- working-directory: .specs/billing\n  run: cat ./rates.json",
    ),
    "in a format": (".specs/billing/m.py", "open('%s/rates.json' % HERE)"),
    "in a printf": (".specs/billing/m.sh", "printf '%s/rates.json' \"$HERE\""),
    "behind the folder of a batch file": (
        ".specs/billing/m.cmd",
        "type %~dp0rates.json",
    ),
    "as a module": (".specs/billing/m.js", "const rates = require('./rates')"),
}


@pytest.mark.parametrize("way", _PROGRAMS)
def test_fundep_sees_each_way_a_program_writes_the_path(
    consumer: Consumer, way: str
) -> None:
    """Each of them passed, and the file that the program reads could go."""
    program, text = _PROGRAMS[way]
    _lay(consumer, {_RATES: "{}", program: text})

    result = _audit(consumer, "fundep", "--target", _RATES)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {program}, _both(result)


@pytest.mark.parametrize(
    "line", ['Path(ROOT) / ".specs" / "billing"', '(".specs", "billing")']
)
def test_fundep_sees_a_folder_that_a_program_writes_in_parts(
    consumer: Consumer, line: str
) -> None:
    _lay(consumer, {_RATES: "{}", "tools/m.py": f"read({line})"})

    result = _audit(consumer, "fundep", "--target", ".specs/billing")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"tools/m.py"}, _both(result)


@pytest.mark.parametrize(
    ("program", "text"),
    [
        (".specs/orders/m.sh", 'cat "$HERE/rates.json"'),
        (".specs/orders/m.sh", "cat ./rates.json"),
        (".specs/billing/m.sh", "cat ./old-rates.json ./rates.json.bak"),
        (".specs/billing/m.sh", "# ./rates.json is written by hand"),
        ("bin/notes", "no script: .specs/billing/rates.json"),
        ("Makefile", "x:\n\tcd tools && cat ./rates.json"),
        (".specs/orders/m.js", "const rates = require('./rates')"),
    ],
)
def test_fundep_does_not_take_another_file_for_the_target(
    consumer: Consumer, program: str, text: str
) -> None:
    """A control: green before too. A program with a file of that name beside it reads that one."""
    _lay(consumer, {_RATES: "{}", ".specs/orders/rates.json": "{}", program: text})

    result = _audit(consumer, "fundep", "--target", _RATES)

    assert result.returncode == 0, _both(result)


# A module, a program that imports it, and its line.
_IMPORTS = [
    ("tools/util.py", "tools/m.py", "from util import a"),
    ("tools/util.py", "tools/m.py", "    import os, util as u"),
    ("tools/util.py", "tools/m.py", "from .util import a"),
    ("tools/util.py", "tools/m.py", "from . import util"),
    ("tools/util.py", "tools/m.py", "from util import *"),
    ("tools/util.py", "tools/m.py", "from util import (\n    a,\n)"),
    ("tools/util.py", "tools/sub/m.py", "from ..util import a"),
    ("tools/util.py", "tests/m.py", "from tools import paths, util"),
    ("tools/util.py", "tests/m.py", "import tools.util"),
    ("tools/util.ts", "tools/m.ts", 'import { a } from "./util"'),
    ("tools/util.ts", "tools/m.ts", "export * from './util.js'"),
    ("tools/util.js", "tools/sub/m.js", "const a = require('../util')"),
    ("tools/util.js", "tools/m.mjs", "const a = await import('./util')"),
    ("tools/util.js", "tools/m.mjs", "import './util'"),
]


@pytest.mark.parametrize(("module", "program", "line"), _IMPORTS)
def test_fundep_sees_a_program_that_imports_the_file(
    consumer: Consumer, module: str, program: str, line: str
) -> None:
    """An import names the file without its ending, so no text of the line was the file's name."""
    _lay(consumer, {module: "a", program: line})

    result = _audit(consumer, "fundep", "--target", module)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {program}, _both(result)


@pytest.mark.parametrize(
    ("program", "line"),
    [
        ("src/m.py", "from util import a"),
        ("src/m.py", "from src.util import a"),
        ("tools/m.py", "import utility, util_two"),
        ("tools/m.py", "from util_two import util"),
        ("src/m.js", "const a = require('./util')"),
    ],
)
def test_fundep_does_not_take_another_module_for_the_target(
    consumer: Consumer, program: str, line: str
) -> None:
    """A control: green before too. An import is followed on the disk, as any path is."""
    ending = Path(program).suffix
    files = {f"{folder}/util{ending}": "a" for folder in ("src", "tools")}
    _lay(consumer, {**files, program: line})

    result = _audit(consumer, "fundep", "--target", f"tools/util{ending}")

    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize(
    ("program", "text", "exits"),
    [
        ("src/a.ts", 'import { auth } from "./lib"', 0),
        ("src/a.ts", "const user = auth.user; // the user", 0),
        ("src/a.ts", 'const bold = "<b>auth</b>"', 0),
        ("src/a.ts", "import { authGuard } from '@x/y'", 0),
        ("src/a.ts", 'router.push("/auth")', 0),
        ("src/a.ts", 'import { auth } from "./auth/client"', 0),
        ("package.json", '{"auth": "github:acme/auth"}', 0),
        ("Makefile", "auth: src/a.c\n\tcc src/a.c", 0),
        ("src/a.ts", "import { a } from './auth' // see .specs/mail/a.md", 0),
        # What reads the folder still stops.
        ("src/a.ts", 'read(path.join(SPECS, "auth", "spec.md"))', 1),
        ("src/a.ts", "read(`${SPECS}/auth/spec.md`)", 1),
        ("src/a.ts", 'const S = ".specs"\nread(S + "/" + "auth")', 1),
        ("Makefile", "x:\n\tfor d in auth mail; do cat .specs/$$d/spec.md; done", 1),
        ("m.sh", "for d in auth mail; do cat /specs/$d/spec.md; done", 1),
    ],
)
def test_fundep_does_not_take_a_word_of_a_program_for_a_folder(
    consumer: Consumer, program: str, text: str, exits: int
) -> None:
    """In a TypeScript project every import line has a slash, so each spec with an ordinary name stopped.
    A folder's bare name counts there only in a program that names the folder around it."""
    _lay(consumer, {".specs/auth/spec.md": "x", program: text})

    result = _audit(consumer, "fundep", "--target", ".specs/auth")

    assert result.returncode == exits, _both(result)


# A file, the target, the file that names it, and its line. The last two are controls: green before too.
_LEADS_THERE = {
    "up and into a folder that is no .specs": (
        "specs/billing/design.md",
        "specs/billing",
        "specs/mail/design.md",
        "see [billing](../billing/design.md)",
    ),
    "up from a folder below": (
        ".specs/billing/design.md",
        ".specs/billing/design.md",
        ".specs/billing/briefs/a.md",
        "read ../design.md first",
    ),
    "beside it": ("adr/1-x.md", "adr/1-x.md", "adr/2-y.md", "after [one](./1-x.md)"),
    "beside it, the bare name": (
        "adr/1-x.md",
        "adr/1-x.md",
        "adr/2-y.md",
        "after [one](1-x.md)",
    ),
    "a folder, from the one that holds it": (
        ".specs/billing/briefs/a.md",
        ".specs/billing/briefs",
        ".specs/billing/design.md",
        "see briefs/a.md",
    ),
    "down and up again": (
        ".specs/billing/design.md",
        ".specs/billing/design.md",
        "docs/a.md",
        "see .specs/mail/../billing/design.md",
    ),
    "a blank as a link writes it": (
        "docs/my notes.md",
        "docs/my notes.md",
        "docs/a.md",
        "see [n](./my%20notes.md)",
    ),
    "the blank alone encoded": (
        "docs/\u00fc notes.md",
        "docs/\u00fc notes.md",
        "docs/a.md",
        "see [n](./\u00fc%20notes.md)",
    ),
    "every byte encoded": (
        "docs/\u00fc notes.md",
        "docs/\u00fc notes.md",
        "docs/a.md",
        "see [n](./%C3%BC%20notes.md)",
    ),
    "a blank in a folder above it": (
        "docs/old notes/a/plan.md",
        "docs/old notes/a/plan.md",
        "docs/b/a.md",
        "see [n](../old%20notes/a/plan.md)",
    ),
    "from the folder of the specs, in a file elsewhere": (
        ".specs/billing/design.md",
        ".specs/billing/design.md",
        "docs/a.md",
        "see billing/design.md",
    ),
    "a folder from there, by what it holds": (
        ".specs/billing/design.md",
        ".specs/billing",
        "docs/a.md",
        "see `billing/design.md`",
    ),
    "a folder below an initiative": (
        ".specs/billing/eval/W4/a.md",
        ".specs/billing/eval",
        "tasks/a.md",
        "see billing/eval/W4",
    ),
    "after a change of folder": (
        ".specs/billing/run.sh",
        ".specs/billing/run.sh",
        "README.md",
        "cd .specs/billing && ./run.sh",
    ),
    "after a change of folder, the bare name": (
        ".specs/billing/run.sh",
        ".specs/billing/run.sh",
        "docs/a.md",
        "`cd .specs/billing`, then `bash run.sh`",
    ),
    "after a change of folder, a path below it": (
        ".specs/billing/scripts/m.py",
        ".specs/billing/scripts/m.py",
        "README.md",
        "cd .specs/billing && python3 scripts/m.py",
    ),
    "after a change of folder behind a variable": (
        ".specs/billing/run.sh",
        ".specs/billing/run.sh",
        "README.md",
        'cd "$ROOT/.specs/billing" && bash run.sh',
    ),
    "after a change of folder behind a call": (
        ".specs/billing/run.sh",
        ".specs/billing/run.sh",
        "README.md",
        'cd "$(git rev-parse --show-toplevel)/.specs/billing" && bash run.sh',
    ),
    "a folder below an initiative that the file names": (
        ".specs/billing/evidence/a.md",
        ".specs/billing/evidence",
        "docs/a.md",
        "billing\n\nsee evidence/a.md",
    ),
    "beside words that are no folder": (
        ".specs/billing/design.md",
        ".specs/billing",
        "docs/a.md",
        "read .specs/billing--and/or ask",
    ),
    "copied from elsewhere, it leads nowhere": (
        ".specs/billing/design.md",
        ".specs/billing",
        ".specs/mail/briefs/a.md",
        "see ../billing/design.md",
    ),
}


@pytest.mark.parametrize("case", _LEADS_THERE)
def test_refs_follows_a_path_from_the_file_that_holds_it(
    consumer: Consumer, case: str
) -> None:
    held, target, reader, line = _LEADS_THERE[case]
    _lay(consumer, {held: "x", ".specs/mail/spec.md": "x", reader: line})

    result = _audit(consumer, "refs", "--target", target)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {reader}, _both(result)


@pytest.mark.parametrize(
    ("target", "reader", "line"),
    [
        (".specs/billing/evidence", ".specs/mail/notes.md", "see evidence/a.md"),
        (".specs/billing/evidence", "docs/a.md", "see evidence/a.md of our own"),
        (".specs/billing/run.sh", "docs/a.md", "cd .specs/mail && bash run.sh"),
        (".specs/billing/run.sh", "docs/a.md", "abcd .specs/billing && bash run.sh"),
    ],
)
def test_refs_does_not_take_the_file_of_another_initiative_for_the_target(
    consumer: Consumer, target: str, reader: str, line: str
) -> None:
    """Many initiatives have an `evidence` folder: 80 lines of others stood before the true ones."""
    held = {".specs/billing/evidence/a.md": "x", ".specs/billing/run.sh": "x"}
    _lay(consumer, {**held, ".specs/mail/run.sh": "x", reader: line})

    result = _audit(consumer, "refs", "--target", target)

    assert result.returncode == 0, _both(result)


_T4 = ".specs/billing/briefs/T4.md"
_SPEC = "Spec: `.specs/billing/`\n\n"

# A page elsewhere that names the initiative, and the file by its path from there: the page and its text.
_TOLD = {
    "a hand-off": (".ai/handoffs/2026-01-02-next.md", f"{_SPEC}Run `briefs/T4.md`"),
    "a task page": ("tasks/BUG-late-refund.md", f"{_SPEC}Next: run briefs/T4.md first"),
    "a page of another initiative": (
        ".specs/mail/overview.md",
        "after billing: briefs/T4.md",
    ),
    "a task page of its name": ("tasks/FEATURE-billing.md", "run `briefs/T4.md`"),
    "a hand-off of its name": (
        ".ai/handoffs/2026-01-02-billing--close.md",
        "run `briefs/T4.md`",
    ),
    "a page of its name": ("docs/billing.md", "run `briefs/T4.md`"),
    "in a folder of its name": ("docs/billing/a.md", "run `briefs/T4.md`"),
    "as a link": ("docs/a.md", f"{_SPEC}see [the brief](briefs/T4.md)"),
    "at the end of a sentence": ("docs/a.md", f"{_SPEC}Then run briefs/T4.md."),
    "with a line number": ("docs/a.md", f"{_SPEC}see briefs/T4.md:12"),
    "with a line number, quoted": ("docs/a.md", f"{_SPEC}see `briefs/T4.md:12`"),
    "with an anchor": ("docs/a.md", f"{_SPEC}see [it](briefs/T4.md#scope)"),
    "with ./": ("docs/a.md", f"{_SPEC}bash ./briefs/T4.md"),
    "with a backslash": ("docs/a.md", f"{_SPEC}run briefs\\T4.md"),
    "in bold": ("docs/a.md", f"{_SPEC}run **briefs/T4.md**"),
    "in a table": ("docs/a.md", "| billing |briefs/T4.md|"),
    "behind a letter": ("docs/a.md", "S = .specs/billing\n\nRun `S/briefs/T4.md`"),
    "behind a word": ("docs/a.md", "PLAN: .specs/billing\n\n[T4](PLAN/briefs/T4.md)"),
    "behind a letter, Windows": ("docs/a.md", f"{_SPEC}run S\\briefs\\T4.md"),
    "behind a letter and a digit": ("docs/a.md", f"{_SPEC}Run `S1/briefs/T4.md`"),
    "behind two words": ("docs/a.md", f"{_SPEC}Run `SPEC_DIR/briefs/T4.md`"),
    "behind brackets": ("docs/a.md", f"{_SPEC}Run <spec folder>/briefs/T4.md"),
    "behind a letter, at home": (".specs/billing/a.md", "Run `S/briefs/T4.md`"),
    "in underscores": ("docs/a.md", f"{_SPEC}run __briefs/T4.md__ first"),
    "behind a long dash": ("docs/a.md", f"{_SPEC}the brief\u2014briefs/T4.md"),
    "behind an arrow": ("docs/a.md", f"{_SPEC}next \u2192briefs/T4.md"),
    "behind a plus": ("docs/a.md", f"{_SPEC}T3 +briefs/T4.md"),
    "behind a bullet": ("docs/a.md", f"{_SPEC}\u2022briefs/T4.md"),
    "behind a hyphen": ("docs/a.md", f"{_SPEC}-briefs/T4.md"),
    "a letter behind a long dash": ("docs/a.md", f"{_SPEC}read\u2014S/briefs/T4.md"),
    "a letter in underscores": ("docs/a.md", f"{_SPEC}run _S/briefs/T4.md_"),
    "behind two letters": ("docs/a.md", f"{_SPEC}run S/L/briefs/T4.md"),
    "behind a letter and two slashes": ("docs/a.md", f"{_SPEC}run S//briefs/T4.md"),
}


@pytest.mark.parametrize("removed", [False, True])
@pytest.mark.parametrize("case", _TOLD)
def test_refs_sees_a_file_by_its_path_from_an_initiative_that_the_page_names(
    consumer: Consumer, case: str, removed: bool
) -> None:
    """A hand-off sends the next session to it, and the answer was that nobody names it."""
    reader, text = _TOLD[case]
    repo = _lay(consumer, {_T4: "x", ".specs/mail/spec.md": "x", reader: text})
    if removed:
        _git(repo, "rm", "-q", "--", _T4)
        _commit(repo, "the brief goes")

    result = _audit(consumer, "refs", "--target", _T4)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {reader}, _both(result)


_ACCENT = "bri\u00e9fs/T4.md"
_INNER = "fix/.specs/billing/briefs/T4.md"


@pytest.mark.parametrize(
    ("target", "text"),
    [
        (f".specs/mail/{_INNER}", f"mail: run {_INNER}"),
        (f".specs/billing/{_ACCENT}", _SPEC + unicodedata.normalize("NFD", _ACCENT)),
    ],
    ids=["from the outer of two spec folders", "in the other Unicode form"],
)
def test_refs_sees_such_a_path_in_each_form(
    consumer: Consumer, target: str, text: str
) -> None:
    _lay(consumer, {target: "x", "docs/a.md": text})

    result = _audit(consumer, "refs", "--target", target)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
def test_refs_sees_a_file_of_an_initiative_that_is_a_link(consumer: Consumer) -> None:
    page = f"{_SPEC}Run `briefs/T4.md`"
    repo = _lay(consumer, {"store/billing/briefs/T4.md": "x", "docs/a.md": page})
    (repo / ".specs").mkdir(exist_ok=True)
    (repo / ".specs/billing").symlink_to("../store/billing", target_is_directory=True)

    result = _audit(consumer, "refs", "--target", _T4)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


def test_refs_sees_a_file_two_folders_below_an_initiative_that_the_page_names(
    consumer: Consumer,
) -> None:
    """Its whole path from the initiative names it, and no shorter one."""
    held = {".specs/billing/eval/W4/a.md": "x"}
    pages = {"docs/a.md": "eval/W4/a.md", "docs/b.md": "W4/a.md", "docs/c.md": "a.md"}
    _lay(consumer, {**held, **{one: _SPEC + line for one, line in pages.items()}})

    result = _audit(consumer, "refs", "--target", ".specs/billing/eval/W4/a.md")

    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


# A mark that belongs to the name, and no mark at all: the files of a case and the line of the page.
_NOT_GLUED: dict[str, tuple[list[str], str]] = {
    "a folder of just that name": (["_briefs/T4.md"], "run _briefs/T4.md"),
    "a file nearer to the page": (["briefs/T4.md"], "run +briefs/T4.md"),
    "a longer name with _": ([], "run my_briefs/T4.md"),
    "a longer name with -": ([], "run old-briefs/T4.md"),
    "a longer name with +": ([], "run old+briefs/T4.md"),
    "a letter in a longer name": ([], "run my_S/briefs/T4.md"),
}


@pytest.mark.parametrize("case", _NOT_GLUED)
def test_refs_keeps_a_mark_that_belongs_to_a_name(
    consumer: Consumer, case: str
) -> None:
    held, line = _NOT_GLUED[case]
    files = {one: "x" for one in (_T4, *held)}
    _lay(consumer, {**files, "docs/a.md": f"{_SPEC}{line}"})

    result = _audit(consumer, "refs", "--target", _T4)

    assert _listed(result.stdout) == set(), _both(result)
    assert result.returncode == 0, _both(result)


# A folder of the initiative whose name holds a mark that may also be glued before a path.
_MARKED = ["_drafts", "__eval__", "-old", "+new", "a\u2014b", "a\u2192b"]


@pytest.mark.parametrize("behind", ["", "S/", "_"], ids=["bare", "a letter", "glued"])
@pytest.mark.parametrize("folder", _MARKED)
def test_refs_still_counts_a_folder_whose_name_holds_such_a_mark(
    consumer: Consumer, folder: str, behind: str
) -> None:
    """Read without its mark alone, the line named nothing and the file got a pass."""
    target = f".specs/billing/{folder}/x.md"
    _lay(consumer, {target: "x", "docs/a.md": f"{_SPEC}run {behind}{folder}/x.md"})

    result = _audit(consumer, "refs", "--target", target)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


def test_refs_cuts_no_word_of_a_folder_whose_name_holds_a_dash(
    consumer: Consumer,
) -> None:
    target = ".specs/billing/a\u2014b/x.md"
    _lay(consumer, {target: "x", "docs/a.md": f"{_SPEC}run za\u2014b/x.md"})

    result = _audit(consumer, "refs", "--target", target)

    assert _listed(result.stdout) == set(), _both(result)
    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize("behind", ["S/", "S/L/"], ids=["one letter", "two letters"])
def test_refs_still_sees_a_folder_in_capitals_behind_a_stand_in(
    consumer: Consumer, behind: str
) -> None:
    """`W4/` is a folder of the initiative and reads like a stand-in: taken for one, the line named nothing."""
    target = ".specs/billing/W4/a.md"
    _lay(consumer, {target: "x", "docs/a.md": f"{_SPEC}run {behind}W4/a.md"})

    result = _audit(consumer, "refs", "--target", target)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


# Runs the script and says how often it listed a folder: an audit hook sees each call and changes none.
_LISTINGS = """
import atexit, runpy, sys
asked = []
sys.addaudithook(lambda event, args: asked.append(1) if event == "os.listdir" else None)
atexit.register(lambda: print("LISTINGS", len(asked), file=sys.stderr))
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def test_the_disk_behind_a_name_is_looked_at_once_for_the_run(
    consumer: Consumer,
) -> None:
    """Each line with `CI/` beside a folder `CI` listed every folder down to it again: a log of 10,000
    such lines took 43 s."""
    _lay(consumer, {_T4: "x", "CI/a.yaml": "x"})
    listed: list[str] = []
    for lines in (1, 20):
        page = _SPEC + "\n".join(["CI/a step: read S/briefs/T4.md"] * lines)
        _lay(consumer, {"docs/log.md": page})

        result = _audit(consumer, "refs", "--target", _T4, start=("-c", _LISTINGS))

        assert f"live inbound references : {lines} " in result.stdout, _both(result)
        listed += re.findall(r"^LISTINGS (\d+)$", result.stderr, re.MULTILINE)

    assert len(listed) == 2 and int(listed[0]) > 0, listed
    assert listed[0] == listed[1], listed


@_modes_hold
def test_refs_asks_no_specs_folder_that_may_not_be_listed_for_another_file(
    consumer: Consumer,
) -> None:
    """The note below a line looks into the `.specs` of each folder around the page."""
    page = f"{_SPEC}run briefs/T4.md"
    files = {_T4: "x", "sub/docs/a.md": page, "sub/.specs/mail/briefs/T4.md": "x"}
    shut = _lay(consumer, files) / "sub" / ".specs"
    shut.chmod(0)
    try:
        result = _audit(consumer, "refs", "--target", _T4)
    finally:
        shut.chmod(0o755)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"sub/docs/a.md"}, _both(result)


@_modes_hold
@pytest.mark.parametrize("command", _SWEEPS)
@pytest.mark.parametrize("leads_to", ["in/t.md", "in"], ids=["file", "folder"])
def test_a_sweep_does_not_pass_a_link_into_a_folder_it_may_not_open(
    consumer: Consumer, tmp_path: Path, leads_to: str, command: str
) -> None:
    """Nobody names the link here, so nothing looked at what it leads to, and the answer was a pass."""
    shut = tmp_path / "outside"
    _write(shut, "in/t.md", "x\n")
    repo = _lay(consumer, {"keep.md": "nothing"})
    (repo / "lnk").symlink_to(shut / leads_to)
    shut.chmod(0)
    try:
        result = _audit(consumer, command, "--target", "lnk")
    finally:
        shut.chmod(0o755)

    _assert_not_measured(result, "Permission denied")


@pytest.mark.parametrize("gone", ["unlinked", "staged", "committed"])
def test_refs_still_sees_a_removed_file_without_an_ending_from_its_initiative(
    consumer: Consumer, gone: str
) -> None:
    """Without its ending a removed file was read as a folder, and the sweep after the delete passed."""
    target = ".specs/billing/scripts/run"
    repo = _lay(consumer, {target: "x", "docs/a.md": f"{_SPEC}bash scripts/run"})
    if gone == "unlinked":
        (repo / target).unlink()
    else:
        _git(repo, "rm", "-q", "--", target)
    if gone == "committed":
        _commit(repo, "the script goes")

    result = _audit(consumer, "refs", "--target", target)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


@pytest.mark.parametrize("command", ["refs", "fundep", "extraction"])
def test_a_control_character_of_a_page_is_written_out(
    consumer: Consumer, command: str
) -> None:
    """A terminal acts on one: a log with colour codes wrote over the answer around its line."""
    rates = ".specs/billing/rates.json"
    line = f"\x1b[31mred\x07 {rates} \x9b2J\x7f\tend"
    files = {rates: "{}", "docs/a.md": line, "m.sh": f"cat {line}"}
    files[".specs/mail/roadmap.md"] = f"D-1 decided: {line}"
    _lay(consumer, files)
    records = ["--records", "roadmap.md"] if command == "extraction" else []

    result = _audit(consumer, command, "--target", rates, *records)

    assert "\\x1b[31mred\\x07" in result.stdout, _both(result)
    assert "\\x9b2J\\x7f\tend" in result.stdout, _both(result)
    assert not [
        one
        for one in result.stdout
        if unicodedata.category(one) == "Cc" and one not in "\n\t"
    ], _both(result)


def test_a_folder_in_capitals_of_the_initiative_is_no_sign(consumer: Consumer) -> None:
    """Read as a sign for a folder, `CI/` would go, and with it the only way to the file."""
    held = {".specs/billing/CI/run.md": "x"}
    _lay(consumer, {**held, "docs/a.md": f"{_SPEC}see CI/run.md"})

    result = _audit(consumer, "refs", "--target", ".specs/billing/CI/run.md")

    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


def test_refs_gives_a_path_to_the_initiative_that_the_page_names(
    consumer: Consumer,
) -> None:
    """Two initiatives hold a file of that path."""
    held = {_T4: "x", ".specs/mail/briefs/T4.md": "x"}
    _lay(consumer, {**held, "docs/a.md": "Spec: `.specs/mail/`\n\nRun `briefs/T4.md`"})

    meant = _audit(consumer, "refs", "--target", ".specs/mail/briefs/T4.md")
    other = _audit(consumer, "refs", "--target", _T4)

    assert meant.returncode == 1, _both(meant)
    assert _listed(meant.stdout) == {"docs/a.md"}, _both(meant)
    assert other.returncode == 0, _both(other)


_OR = re.compile(r"^ {8}\[the page may mean (.+) too\]$", re.MULTILINE)
_ONE = "instead: it names that initiative"
_SOME = "instead: it names those initiatives"
_MAIL = f".specs/mail/briefs/T4.md {_ONE}"


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("billing and mail: run briefs/T4.md", [_MAIL]),
        (
            "billing, mail: briefs/T4.md\nand S/briefs/T4.md again",
            [_MAIL, _MAIL],
        ),
        (
            "billing, mail and a1: run briefs/T4.md",
            [f".specs/a1/briefs/T4.md, .specs/mail/briefs/T4.md {_SOME}"],
        ),
        ("billing: run briefs/T4.md", []),
        ("billing and mail: run .specs/billing/briefs/T4.md", []),
        ("billing and docs: run briefs/T4.md", []),
        (
            "billing, mail, a1, a2 and a3: run briefs/T4.md",
            [
                ".specs/a1/briefs/T4.md, .specs/a2/briefs/T4.md, .specs/a3/briefs/T4.md"
                f" and 1 more {_SOME}"
            ],
        ),
    ],
)
def test_refs_says_which_other_file_a_line_may_mean(
    consumer: Consumer, text: str, said: list[str]
) -> None:
    """The page names two initiatives that hold a file of that path: each stops, and a person reads the line."""
    twins = {f".specs/{one}/briefs/T4.md": "x" for one in ("mail", "a1", "a2", "a3")}
    _lay(consumer, {_T4: "x", ".specs/docs/spec.md": "x", **twins, "notes.md": text})

    result = _audit(consumer, "refs", "--target", _T4)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"notes.md"}, _both(result)
    assert _OR.findall(result.stdout) == said, _both(result)


@pytest.mark.parametrize(
    ("copy", "reader", "said"),
    [
        (_T4, "b/docs/a.md", [f"b/{_T4} {_ONE}"]),
        # Controls: no copy of that path lies there, or it lies in no folder around the page.
        (".specs/billing/T4.md", "b/docs/a.md", []),
        (_T4, "docs/a.md", []),
    ],
)
def test_refs_says_which_copy_in_a_spec_folder_around_the_page_a_line_may_mean(
    consumer: Consumer, copy: str, reader: str, said: list[str]
) -> None:
    """Two services have an initiative of one name: without the note nobody saw that the page means its own."""
    held = {f"a/{_T4}": "x", f"b/{copy}": "x"}
    _lay(consumer, {**held, reader: f"{_SPEC}Run briefs/T4.md"})

    result = _audit(consumer, "refs", "--target", f"a/{_T4}")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {reader}, _both(result)
    assert _OR.findall(result.stdout) == said, _both(result)


@pytest.mark.parametrize("behind", ["  ", "\n        "])
def test_a_page_that_holds_such_a_note_is_not_taken_for_the_answer(
    consumer: Consumer, behind: str
) -> None:
    """A saved answer of `refs`: a person would write the line off. Mail holds no such file."""
    note = f"[the page may mean {_MAIL} too]"
    saved = f"{_SPEC}    docs/a.md:3: Run briefs/T4.md{behind}{note}"
    _lay(consumer, {_T4: "x", ".specs/mail/spec.md": "x", "saved.md": saved})

    result = _audit(consumer, "refs", "--target", _T4)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"saved.md"}, _both(result)
    assert _OR.findall(result.stdout) == [], _both(result)


@pytest.mark.parametrize("held", ["spec/a.rb", ".specs/spec/a.md"])
def test_a_folder_in_other_letter_case_does_not_hide_a_sign(
    consumer: Consumer, held: str
) -> None:
    """A Mac finds `spec` for `SPEC`, and the answer was that nobody names the file."""
    _lay(consumer, {_T4: "x", held: "x", "a.md": f"{_SPEC}Run SPEC/briefs/T4.md"})

    result = _audit(consumer, "refs", "--target", _T4)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"a.md"}, _both(result)


# A page beside a nearer file of that path, its line, and the note below the line where `refs` counts it.
_NEARER: dict[str, tuple[str, str, list[str] | None]] = {
    "a letter": (".specs/mail/a.md", "Run S/briefs/T4.md", [_MAIL]),
    "brackets": (".specs/mail/a.md", "Run <spec folder>/briefs/T4.md", [_MAIL]),
    "a page at the root": ("a.md", "Run S/briefs/T4.md", []),
    "both forms": (".specs/mail/a.md", "briefs/T4.md and S/briefs/T4.md", [_MAIL]),
    # Controls: 0 before too.
    "the plain path": (".specs/mail/a.md", "Run briefs/T4.md", None),
    "beside a sign": (".specs/mail/a.md", "briefs/T4.md and S/briefs/T5.md", None),
    "a folder that is there": (".specs/mail/a.md", "Run CI/briefs/T4.md", None),
}


@pytest.mark.parametrize("case", _NEARER)
def test_a_file_nearer_to_the_page_is_not_meant_behind_a_sign(
    consumer: Consumer, case: str
) -> None:
    """`S/` stands for the folder of billing: that mail or the root has a `briefs/T4.md` too says nothing."""
    reader, line, said = _NEARER[case]
    held = {one: "x" for one in (_T4, ".specs/mail/briefs/T4.md", "briefs/T4.md")}
    _lay(consumer, {**held, "CI/a.yaml": "x", reader: f"{_SPEC}{line}"})

    result = _audit(consumer, "refs", "--target", _T4)

    assert result.returncode == (0 if said is None else 1), _both(result)
    assert _listed(result.stdout) == (set() if said is None else {reader}), _both(
        result
    )
    assert _OR.findall(result.stdout) == (said or []), _both(result)


def test_what_the_plan_says_of_such_a_line_decides_about_no_other_file(
    consumer: Consumer,
) -> None:
    """The words that the page gives for the row, in a plan: with a name in them `coverage` took the other file, or
    the page that names it, for decided, and nobody had decided. The last plan is the control."""
    page = (_SKILL / "SKILL.md").read_text(encoding="utf-8")
    given = re.findall(r"write `(expected[^`]*)`", page)
    words = [one for one in given if "goes too" not in one]
    other, reader = ".specs/mail/briefs/T4.md", ".specs/log/notes.md"
    fill = {"<n>": "1", "<file>": other, "<page>": reader}
    said = [re.sub("<[^>]+>", lambda it: fill[it[0]], one) for one in words]
    assert said, given
    _lay(consumer, {_T4: "x", other: "x", reader: "billing, mail: briefs/T4.md"})

    def missed(row: str, *roots: str) -> set[str]:
        _write(consumer.repo, "plan.md", f"- {_T4}: delete; {row}\n")
        plan = ("--per-file", "--plan", "plan.md")
        runs = [_audit(consumer, "coverage", "--root", one, *plan) for one in roots]
        return {one for one in (other, reader) for run in runs if one in run.stdout}

    for one in said:
        assert missed(one, ".specs/mail", ".specs/log") == {other, reader}, one
    assert missed(f"expected, means {other}", ".specs/mail", ".specs/log") == {reader}


# A page that does not name the file `.specs/billing/briefs/T4.md`, and why.
_NOT_TOLD = {
    "it names no initiative": ("docs/a.md", "run `briefs/T4.md`"),
    "it names a longer name": (
        "docs/a.md",
        "Spec: `.specs/billing-v2/`\n\nRun `briefs/T4.md`",
    ),
    "its path holds a longer name": ("tasks/FEATURE-billing-v2.md", "`briefs/T4.md`"),
    "its path ends in the name": ("tasks/BUG-old-billing.md", "`briefs/T4.md`"),
    "it names another file": ("docs/a.md", f"{_SPEC}Run `briefs/T5.md`"),
    "it names a longer file": ("docs/a.md", f"{_SPEC}Run `briefs/T4.md.bak`"),
    "the bare name": ("docs/a.md", f"{_SPEC}Run `T4.md`"),
    "a longer path": ("docs/a.md", f"{_SPEC}Run `old-briefs/T4.md`"),
    "a path below another folder": ("docs/a.md", f"{_SPEC}Run `old/briefs/T4.md`"),
    "a path behind a variable": ("docs/a.md", f'{_SPEC}cat "$briefs/T4.md"'),
    "a path from the folder above": ("docs/a.md", f"{_SPEC}Run `../briefs/T4.md`"),
    "a file that is there": ("lib/a.md", f"{_SPEC}Run `briefs/T4.md`"),
    "a file that is there, one up": ("lib/api/a.md", f"{_SPEC}Run `briefs/T4.md`"),
    "a file of the page's own initiative": (
        ".specs/mail/spec.md",
        "after billing: `briefs/T4.md`",
    ),
    "the file itself": (_T4, f"{_SPEC}This is `briefs/T4.md`"),
    "a letter, no initiative": ("docs/a.md", "Run `S/briefs/T4.md`"),
    "a letter and a folder": ("docs/a.md", f"{_SPEC}Run `S/old/briefs/T4.md`"),
    "a letter in the path": ("docs/a.md", f"{_SPEC}Run `briefs/S/T4.md`"),
    "a letter behind a variable": ("docs/a.md", f"{_SPEC}cat $S/briefs/T4.md"),
    "a letter from the folder above": ("docs/a.md", f"{_SPEC}Run ../S/briefs/T4.md"),
    "a folder in capitals": ("docs/a.md", f"{_SPEC}Run `CI/briefs/T4.md`"),
    "another initiative in brackets": ("docs/a.md", f"{_SPEC}<mail>/briefs/T4.md"),
    "every initiative": ("docs/a.md", f"{_SPEC}Read each .specs/<name>/briefs/T4.md"),
}


@pytest.mark.parametrize("case", _NOT_TOLD)
def test_refs_passes_over_a_page_that_does_not_name_the_file(
    consumer: Consumer, case: str
) -> None:
    reader, text = _NOT_TOLD[case]
    held = {_T4: "x", ".specs/mail/briefs/T4.md": "x", "lib/briefs/T4.md": "x"}
    _lay(consumer, {**held, "CI/a.yaml": "x", reader: text})

    result = _audit(consumer, "refs", "--target", _T4)

    assert result.returncode == 0, _both(result)
    assert not _listed(result.stdout), _both(result)


def test_the_folders_above_a_project_name_no_initiative(consumer: Consumer) -> None:
    """A project may lie in a folder that is called as one of its initiatives."""
    inner = Consumer(consumer.script, consumer.repo.parent / "billing" / "app")
    inner.repo.mkdir(parents=True)
    _init(inner.repo)
    _lay(inner, {_T4: "x", "docs/a.md": "run briefs/T4.md"})

    result = _audit(inner, "refs", "--target", _T4)

    assert result.returncode == 0, _both(result)


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
def test_refs_follows_a_path_through_a_link_in_the_project(consumer: Consumer) -> None:
    repo = _lay(consumer, {".specs/billing/design.md": "x", "docs/a.md": "x"})
    (repo / "docs/specs").symlink_to("../.specs", target_is_directory=True)
    _write(repo, "README.md", "see docs/specs/billing/design.md\n")

    result = _audit(consumer, "refs", "--target", ".specs/billing/design.md")

    assert _listed(result.stdout) == {"README.md"}, _both(result)


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
@pytest.mark.parametrize("removed", [False, True])
@pytest.mark.parametrize("target", [".specs/billing/design.md", ".specs/billing"])
def test_refs_counts_a_link_to_the_target(
    consumer: Consumer, target: str, removed: bool
) -> None:
    """No line names it, and it hangs once the target is gone."""
    repo = _lay(consumer, {".specs/billing/design.md": "x", "docs/a.md": "x"})
    (repo / "docs/plan.md").symlink_to("../.specs/billing/design.md")
    if removed:
        _git(repo, "rm", "-q", "-r", "--", target)
    (repo / "docs/other.md").symlink_to("a.md")

    result = _audit(consumer, "refs", "--target", target)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/plan.md"}, _both(result)


_ASKED = """
import os, runpy, sys
def noting(ask):
    def asks(place, *more, **named):
        text = os.fspath(place) if isinstance(place, (str, os.PathLike)) else ""
        if str(text).startswith("//") or chr(92) * 2 in str(text):
            print("ASKED", os.fspath(place), file=sys.stderr)
        return ask(place, *more, **named)
    return asks
os.stat, os.lstat = noting(os.stat), noting(os.lstat)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


@pytest.mark.parametrize("gate", [*_SWEEPS, "extraction"])
def test_a_web_address_in_a_file_is_no_place_on_the_disk(
    consumer: Consumer, gate: str
) -> None:
    """On Windows `//host/a` is a folder of another machine: a gate would ask each host that a document
    names, and may offer it the user's sign-in."""
    address = "https://example.org/acme/repo"
    lines = [
        f"done: {address}/blob/{_BRIEF}",
        f'cat "//example.org/acme/{_BRIEF}" "$U//example.org/{_BRIEF}"',
        f"done: {address} and briefs/run.md, \\\\host\\share\\old briefs/run.md",
        f'"///example.org/{_BRIEF}" billing///example.org/briefs/run.md',
        "cd //example.org/acme && cat briefs/run.md",
        "cd $U///example.org/acme && cat briefs/run.md, cd \\\\host\\share && cat run.md",
    ]
    text = "\n".join(lines)
    _lay(consumer, {_BRIEF: "x", ".specs/billing/roadmap.md": text, "m.sh": text})

    result = _audit(consumer, gate, "--target", _BRIEF, start=("-c", _ASKED))

    assert "ASKED" not in result.stderr, _both(result)
    assert result.returncode == (0 if gate == "extraction" else 1), _both(result)


@pytest.mark.parametrize(
    ("other", "reader", "line"),
    [
        ("billing/invoice.py", ".specs/mail/a.md", "out of `billing/invoice.py`"),
        (".specs/billing-v2/plan.md", "docs/a.md", "see .specs/billing-v2/plan.md"),
        ("src/billing/design.md", "src/a.md", "see billing/design.md"),
        ("src/a.py", "docs/a.md", "see billing/other.md"),
    ],
)
def test_refs_passes_over_a_path_that_leads_to_something_else(
    consumer: Consumer, other: str, reader: str, line: str
) -> None:
    """Each stopped the row of a folder that nobody names."""
    _lay(consumer, {".specs/billing/design.md": "x", other: "x", reader: line})

    result = _audit(consumer, "refs", "--target", ".specs/billing")

    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize(
    ("reader", "line"),
    [
        # A script without blanks sets its words right behind a path.
        ("a.md", "\u624b\u9806\u306f billing/briefs\u3092\u53c2\u7167"),
        ("a.md", "\u53c2\u89c1 billing/briefs\u4e2d\u7684\u8bf4\u660e"),
        # What a run writes there is not on the disk yet, and a disk may tell letter case apart.
        ("a.md", "the nightly run writes to billing/briefs/nightly"),
        ("m.sh", "ls billing/briefs/nightly"),
        ("a.md", "agreed in billing/Design, section 2"),
        # These name something else. No text shows that, so a person reads the line.
        ("a.md", "the billing/search teams agree"),
        ("a.md", "see ../../billing/a.py"),
        ("a.md", "see ./billing"),
        ("b/a.md", "see ../billing/x.md"),
        ("b/m.sh", "cat ../billing/x.md"),
    ],
)
def test_refs_counts_a_path_whose_end_it_does_not_know(
    consumer: Consumer, reader: str, line: str
) -> None:
    held = {".specs/billing/briefs/run.md": "x", ".specs/billing/design.md": "x"}
    others = {"billing/a.py": "", ".specs/mail/billing/x.md": "x"}
    _lay(consumer, {**held, **others, f".specs/mail/{reader}": line})

    result = _audit(consumer, "refs", "--target", ".specs/billing")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {f".specs/mail/{reader}"}, _both(result)


@pytest.mark.parametrize(
    "name", ["billing v2", "billing (old)", "#12-pay", "@pay", "(auth)", "[id]", "a&b"]
)
def test_refs_sees_a_path_through_a_folder_with_a_sign_in_its_name(
    consumer: Consumer, name: str
) -> None:
    """The path was cut at the sign, and what stood before it led to another folder that is there."""
    held = {".specs/billing/x.md": "x", f".specs/{name}/x.md": "x"}
    line = f"[plan](<../.specs/{name}/plan.md>)"
    _lay(consumer, {**held, f".specs/{name}/plan.md": "x", "docs/a.md": line})

    read = _audit(consumer, "refs", "--target", f".specs/{name}/plan.md")
    free = _audit(consumer, "refs", "--target", f".specs/{name}/x.md")

    assert read.returncode == 1, _both(read)
    assert _listed(read.stdout) == {"docs/a.md"}, _both(read)
    assert free.returncode == 0, _both(free)


@pytest.mark.parametrize("sweep", _SWEEPS)
@pytest.mark.parametrize(
    ("line", "exits"),
    [
        ("cp -r $ROOT/.specs/billing v2/old", 1),
        ("cat $ROOT/.specs/billing;v2/run.sh", 1),
        ("cp -r $ROOT/.specs/billing-v2/old x", 0),
    ],
)
def test_a_neighbour_with_a_blank_in_its_name_excuses_no_line(
    consumer: Consumer, sweep: str, line: str, exits: int
) -> None:
    """The blank ends the path in a program: the line copies `billing` into a folder `v2`."""
    names = ("billing", "billing v2", "billing;v2", "billing-v2")
    held = {
        f".specs/{name}/old": "x"
        for name in names
        if os.name != "nt" or ";" not in name
    }
    _lay(consumer, {**held, "tools/m.sh": line})

    result = _audit(consumer, sweep, "--target", ".specs/billing")

    assert result.returncode == exits, _both(result)


def test_a_neighbour_of_a_name_with_a_blank_excuses_no_line(consumer: Consumer) -> None:
    held = {".specs/billing v2/plan.md": "x", ".specs/billing v2.md": "x"}
    _lay(consumer, {**held, "docs/a.md": "see [x](<../.specs/billing v2.md>)"})

    result = _audit(consumer, "refs", "--target", ".specs/billing v2")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


def test_refs_sees_a_path_below_a_change_of_folder_beside_a_twin(
    consumer: Consumer,
) -> None:
    """Read from the file's own folder it leads to the twin, and the line above says to read it elsewhere."""
    text = "cd ../..\nbash ./tools/run.sh\n"
    _lay(consumer, {"tools/run.sh": "", "a/b/tools/run.sh": "", "a/b/x.md": text})

    result = _audit(consumer, "refs", "--target", "tools/run.sh")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"a/b/x.md"}, _both(result)


def test_a_path_too_long_for_the_disk_stops_no_gate(consumer: Consumer) -> None:
    line = f"billing ./{'a' * 300}/billing/x.md ../{'b' * 300}"
    _lay(consumer, {"tasks/billing/x.md": "x", "docs/a.md": line})

    result = _audit(consumer, "refs", "--target", "tasks/billing")

    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize(
    ("line", "exits"),
    [
        ("cat ../../billing/a.py ../billing/design.md", 1),
        ("cat billing/a.py", 1),
        ("cat .specs/billing-v2/plan.md", 0),
    ],
)
def test_fundep_follows_no_path_that_may_start_elsewhere(
    consumer: Consumer, line: str, exits: int
) -> None:
    """A program reads a path from the folder where it is started, which its text does not show."""
    files = {".specs/billing/design.md": "x", ".specs/billing-v2/plan.md": "x"}
    _lay(consumer, {**files, "billing/a.py": "", ".specs/mail/m.sh": line})

    result = _audit(consumer, "fundep", "--target", ".specs/billing")

    assert result.returncode == exits, _both(result)


@pytest.mark.parametrize("command", ["refs", "fundep"])
def test_a_removed_file_is_still_found_by_the_path_that_leads_to_its_place(
    consumer: Consumer, command: str
) -> None:
    repo = _lay(
        consumer, {_RATES: "{}", ".specs/billing/sub/m.sh": "cat ../rates.json"}
    )
    _git(repo, "rm", "-q", "--", _RATES)
    _commit(repo, "the rates go")

    result = _audit(consumer, command, "--target", _RATES)

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {".specs/billing/sub/m.sh"}, _both(result)


@pytest.mark.parametrize(
    ("command", "reader", "line", "exits"),
    [
        ("refs", "docs/a.md", "see billing/design.md", 1),
        ("refs", "docs/a.md", "see billing/eval/W4", 1),
        ("fundep", "tools/m.js", "read('billing/design.md')", 1),
        ("refs", "docs/a.md", "see old/billing/design.md", 0),
    ],
)
def test_a_removed_folder_is_still_found_by_the_path_of_a_file_in_it(
    consumer: Consumer, command: str, reader: str, line: str, exits: int
) -> None:
    """The sweep after the removal passed over a line that the one before it had listed."""
    held = {".specs/billing/design.md": "x", ".specs/billing/eval/W4/a.md": "x"}
    repo = _lay(consumer, {**held, reader: line})
    before = _audit(consumer, command, "--target", ".specs/billing")
    _git(repo, "rm", "-q", "-r", "--", ".specs/billing")
    _commit(repo, "the initiative goes")

    after = _audit(consumer, command, "--target", ".specs/billing")

    assert before.returncode == exits, _both(before)
    assert after.returncode == exits, _both(after)
    assert _listed(after.stdout) == ({reader} if exits else set()), _both(after)


def test_a_removed_folder_counts_a_path_that_nothing_answers_any_more(
    consumer: Consumer,
) -> None:
    """Git cannot say what a folder held that was never committed, so a word below it counts too."""
    repo = _lay(
        consumer,
        {".specs/billing/a.md": "x", "docs/a.md": "the billing/search teams agree"},
    )
    _git(repo, "rm", "-q", "-r", "--", ".specs/billing")
    _commit(repo, "the initiative goes")

    result = _audit(consumer, "refs", "--target", ".specs/billing")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {"docs/a.md"}, _both(result)


_SETTLED = {".specs/billing/topology.md": "- briefs/run.md: D-3"}


@pytest.mark.parametrize(
    ("record", "line"),
    [
        (".specs/billing/roadmap.md", "[run](./briefs/run.md) | OPEN, blocks the gate"),
        (".specs/billing/research/roadmap.md", "../briefs/run.md is OPEN"),
        ("docs/roadmap.md", "../.specs/billing/briefs/run.md is OPEN"),
    ],
)
def test_an_open_line_counts_with_a_path_from_the_records_own_folder(
    consumer: Consumer, record: str, line: str
) -> None:
    """Beside a record that settles the brief it read SPENT."""
    _lay(consumer, {_BRIEF: "do it", **_SETTLED, record: line})

    result = _audit(consumer, "extraction", "--target", _BRIEF)

    assert result.returncode == 1 and "STOP" in result.stdout, _both(result)
    assert f"OPEN     {record}:1: " in result.stdout, _both(result)


@pytest.mark.parametrize(
    "words",
    ["planned", "queued", "to run", "not done", "starts after T3", "next session"],
)
def test_a_line_that_says_the_work_is_to_come_settles_nothing(
    consumer: Consumer, words: str
) -> None:
    _lay(
        consumer,
        {_BRIEF: "do it", ".specs/billing/roadmap.md": f"| briefs/run.md | {words} |"},
    )

    result = _audit(consumer, "extraction", "--target", _BRIEF)

    assert result.returncode == 1 and "STOP" in result.stdout, _both(result)


def test_an_open_line_counts_with_a_path_that_a_link_encodes(
    consumer: Consumer,
) -> None:
    brief = ".specs/billing/briefs/my run.md"
    records = {
        ".specs/billing/topology.md": "- briefs/my run.md: D-3",
        ".specs/billing/roadmap.md": "[run](briefs/my%20run.md) is OPEN",
    }
    _lay(consumer, {brief: "do it", **records})

    result = _audit(consumer, "extraction", "--target", brief)

    assert result.returncode == 1 and "STOP" in result.stdout, _both(result)


@pytest.mark.parametrize(
    ("record", "line", "other", "spent"),
    [
        (".specs/billing/topology.md", "- ./briefs/run.md: D-3", "", True),
        ("docs/roadmap.md", "- ../.specs/billing/briefs/run.md: D-3", "", True),
        # Another file of that path lies beside the record, or none does.
        (".specs/mail/topology.md", "- ./briefs/run.md: D-3", "mail/briefs", False),
        (
            ".specs/mail/topology.md",
            "- briefs/run.md, at ./briefs/run.md: D-3",
            "mail/briefs",
            False,
        ),
        ("docs/roadmap.md", "- ./briefs/run.md: D-3", "", False),
        # The line leaves the record's folder first.
        (
            ".specs/billing/briefs/topology.md",
            "- `cd .. && cat ./run.md`: D-3",
            "billing",
            False,
        ),
        # A folder whose name holds a blank, and a path as Windows writes it.
        (
            ".specs/billing/topology.md",
            "- `old briefs/run.md`: D-3",
            "billing/old briefs",
            False,
        ),
        (
            ".specs/billing/briefs/topology.md",
            "- old\\run.md: D-3",
            "billing/briefs/old",
            False,
        ),
    ],
)
def test_a_record_settles_the_brief_that_its_path_leads_to(
    consumer: Consumer, record: str, line: str, other: str, spent: bool
) -> None:
    files = {f".specs/{other}/run.md": "another brief"} if other else {}
    _lay(consumer, {_BRIEF: "do it", **files, record: line})

    result = _audit(consumer, "extraction", "--target", _BRIEF)

    assert result.returncode == (0 if spent else 1), _both(result)
    assert ("NOT SPENT" in result.stdout) is not spent, _both(result)


@pytest.mark.parametrize(
    "command",
    [
        "cd .. && cat ./run.md",
        'cd "$WORK" && cat ./run.md',
        "cd ${WORK}; cat ./run.md",
        "cd && cat ./run.md",
        "cd - && cat ./run.md",
        "pushd ../../mail && cat ./run.md",
        "CD ..\\mail & type ./run.md",
        "Set-Location $work; cat ./run.md",
        "git -C ../../mail show ./run.md",
    ],
)
def test_a_record_settles_no_brief_by_a_path_from_another_folder(
    consumer: Consumer, command: str
) -> None:
    """Where the line changes the folder first, `./run.md` is no path from the record's own folder."""
    record = ".specs/billing/briefs/topology.md"
    _lay(consumer, {_BRIEF: "do it", record: f"- `{command}`: D-3"})

    result = _audit(consumer, "extraction", "--target", _BRIEF)

    assert result.returncode == 1 and "NOT SPENT" in result.stdout, _both(result)
    why = "not in a line that changes the folder (`cd`, `pushd`, `git -C`)."
    assert why in _fold(result.stdout), _both(result)

    _write(consumer.repo, record, "- `cat ./run.md`: D-3, after the CI/CD run\n")
    control = _audit(consumer, "extraction", "--target", _BRIEF)

    assert control.returncode == 0, _both(control)


# --- what an answer counts, and what it says that it did not read ------------------------------


@pytest.mark.parametrize(
    ("place", "code", "verdict"),
    [
        (".specs/billing/openapi.yaml", "", "SPEC-ONLY"),
        ("services/a/.specs/billing/x.sql", "", "SPEC-ONLY"),
        ("docs/specs/billing/x.sql", "", "SPEC-ONLY"),
        (".specs/billing/openapi.yaml", "src/routes.py", "IMPLEMENTED"),
    ],
)
def test_a_sketch_in_a_spec_folder_is_no_code(
    consumer: Consumer, place: str, code: str, verdict: str
) -> None:
    """Of a spec that nobody built, its own `openapi.yaml` read IMPLEMENTED."""
    built = {code: "class InvoiceRouter: ..."} if code else {}
    _lay(consumer, {place: "InvoiceRouter", **built})
    root = ("--spec-root", "docs/specs") if place.startswith("docs") else ()

    result = _audit(consumer, "evidence", "--symbol", "InvoiceRouter", *root)

    assert result.returncode == (0 if code else 1), _both(result)
    assert f"  verdict : {verdict}" in result.stdout, _both(result)


@pytest.mark.parametrize(
    "typed", ["{repo}/docs/specs", "Docs/Specs", "docs/x/../specs/"]
)
def test_a_sketch_is_no_code_however_the_spec_root_is_typed(
    consumer: Consumer, typed: str
) -> None:
    repo = _lay(consumer, {"docs/specs/billing/x.sql": "RATES", "docs/x/a.md": "x"})
    root = typed.format(repo=repo.resolve().as_posix())
    if not (repo / root).is_dir():
        pytest.skip("this disk tells letter case apart")

    result = _audit(consumer, "evidence", "--symbol", "RATES", "--spec-root", root)

    assert "  verdict : SPEC-ONLY" in result.stdout, _both(result)


@pytest.mark.parametrize(
    ("specs", "start", "typed"),
    [
        (".specs", ".specs", ".specs"),
        (".specs", ".specs/billing", ".specs"),
        ("services/a/.specs", "services/a/.specs/billing", ".specs"),
        ("docs/specs", "docs/specs/billing", "docs/specs"),
        ("docs/specs", "docs/specs/billing", ".."),
    ],
)
def test_a_sketch_is_no_code_from_inside_its_spec_folder(
    consumer: Consumer, specs: str, start: str, typed: str
) -> None:
    """A shell stays in the folder that it changed to, and git names a path from there."""
    repo = _lay(consumer, {f"{specs}/billing/x.sql": "RATES"})
    inside = Consumer(consumer.script, repo / start)

    result = _audit(inside, "evidence", "--symbol", "RATES", "--spec-root", typed)

    assert result.returncode == 1, _both(result)
    assert "  verdict : SPEC-ONLY" in result.stdout, _both(result)


def test_code_counts_from_a_folder_below_the_project(consumer: Consumer) -> None:
    """Also where the project itself lies in the spec folder of another one."""
    repo = consumer.repo / ".specs/billing/clone"
    repo.mkdir(parents=True)
    _init(repo)
    _write(repo, "services/a/rates.py", "RATES = {}")
    _commit(repo, "the code")

    result = _audit(
        Consumer(consumer.script, repo / "services"), "evidence", "--symbol", "RATES"
    )

    assert result.returncode == 0, _both(result)


def test_code_counts_for_a_copy_in_the_project_started_in_a_spec_folder(
    consumer: Consumer,
) -> None:
    """That copy reads the project from its top, so the start folder is no part of a path."""
    repo = _lay(consumer, {".specs/billing/spec.md": "x", "src/a.py": "RATES = {}"})
    script = repo / ".claude/audit.py"
    script.parent.mkdir()
    shutil.copy(consumer.script, script)

    result = _audit(
        Consumer(script, repo / ".specs/billing"), "evidence", "--symbol", "RATES"
    )

    assert result.returncode == 0, _both(result)


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
def test_a_sketch_is_no_code_behind_a_link_to_the_spec_folder(
    consumer: Consumer, tmp_path: Path
) -> None:
    """The project's `.specs` is a link into a repository that keeps the specs of several."""
    store = _repository(tmp_path / "store")
    _write(store, "all/billing/x.sql", "RATES")
    _commit(store, "the specs")
    (consumer.repo / ".specs").symlink_to(store / "all", target_is_directory=True)
    inside = consumer.repo / ".specs/billing"

    result = _audit(
        Consumer(consumer.script, inside),
        "evidence",
        "--symbol",
        "RATES",
        env={"PWD": inside.as_posix()},
    )

    assert "  verdict : SPEC-ONLY" in result.stdout, _both(result)


def test_two_specs_in_two_folders_of_a_monorepo_share_a_symbol(
    consumer: Consumer,
) -> None:
    """Each `.specs` was asked alone, and holds one spec of that symbol. One spec of one name in both,
    as in two checkouts, is no second one."""
    files = {".specs/mail/spec.md": "RATES", "services/a/src/a.py": "RATES = {}"}
    repo = _lay(consumer, {**files, "services/a/.specs/billing/spec.md": "RATES"})
    service = Consumer(consumer.script, repo / "services/a")

    shared = _audit(service, "evidence", "--symbol", "RATES")
    alone = _audit(service, "evidence", "--symbol", "RATES", "--within", ".")
    (repo / ".specs/mail").rename(repo / ".specs/billing")
    twin = _audit(service, "evidence", "--symbol", "RATES")

    assert shared.returncode == 1 and "it is SHARED" in shared.stdout, _both(shared)
    assert alone.returncode == 0, _both(alone)
    left = {repo.resolve().as_posix(): "--within leaves it out"}
    assert _passed_over(alone.stdout) == left, _both(alone)
    assert twin.returncode == 0 and "SHARED" not in twin.stdout, _both(twin)


def test_evidence_says_that_nobody_looked_for_a_shared_symbol(
    consumer: Consumer,
) -> None:
    """The project keeps its specs in `docs/specs`: both hold the symbol, and the answer was silent."""
    specs = {f"docs/specs/{name}/spec.md": "RATES" for name in ("billing", "mail")}
    _lay(consumer, {**specs, "src/a.py": "RATES = {}"})
    call = ("evidence", "--symbol", "RATES")

    silent = _audit(consumer, *call)
    told = _audit(consumer, *call, "--spec-root", "docs/specs")

    assert silent.returncode == 0 and "NOTE  there is no folder .specs" in silent.stdout
    assert "a sketch in it counts as code" in silent.stdout, _both(silent)
    assert told.returncode == 1 and "it is SHARED" in told.stdout, _both(told)
    assert "NOTE" not in told.stdout, _both(told)


@_modes_hold
def test_evidence_names_a_spec_that_it_cannot_open(consumer: Consumer) -> None:
    repo = _lay(
        consumer,
        {
            ".specs/billing/spec.md": "RATES",
            ".specs/mail/spec.md": "RATES",
            ".specs/dark/spec.md": "RATES",
            "src/a.py": "RATES = {}",
        },
    )
    shut = [repo / ".specs/mail/spec.md", repo / ".specs/dark"]
    for one in shut:
        one.chmod(0)
    try:
        result = _audit(consumer, "evidence", "--symbol", "RATES")
    finally:
        for one in shut:
            one.chmod(0o755)

    assert _passed_over(result.stdout) == {
        one.resolve().as_posix(): "it cannot be opened" for one in shut
    }, _both(result)
    assert result.returncode == 2, _both(result)
    assert "could not measure RATES: 2 file(s)" in result.stdout, _both(result)


@_modes_hold
@pytest.mark.parametrize("gate", ["kinds", "coverage"])
def test_a_list_that_cannot_be_opened_is_not_measured(
    consumer: Consumer, gate: str
) -> None:
    """The kinds manifest and the plan: each ended in a traceback, and that reads as a failed gate."""
    manifest = ".specs/billing/cleanup-kinds.txt"
    repo = _lay(
        consumer, {_BRIEF: "do it", manifest: "instrument: *.ts", "plan.md": ""}
    )
    calls = {"kinds": ("kinds", "--root", ".specs/billing"), "coverage": _PLAN_CALL}
    shut = repo / (manifest if gate == "kinds" else "plan.md")
    shut.chmod(0)
    try:
        result = _audit(consumer, *calls[gate])
    finally:
        shut.chmod(0o644)

    assert result.returncode == 2, _both(result)
    assert "could not measure" in result.stdout, _both(result)
    assert shut.name in result.stdout and not result.stderr, _both(result)


@pytest.mark.parametrize("gate", ["kinds", "coverage"])
def test_a_gate_counts_what_lies_in_backups_and_names_a_cache(
    consumer: Consumer, gate: str
) -> None:
    """What someone put in a `backups` folder may exist nowhere else, and was left out unsaid."""
    call = _PLAN_CALL if gate == "coverage" else ("kinds", "--root", ".specs/billing")
    cache = ".specs/billing/tools/__pycache__"
    design = ".specs/billing/design.md"
    _lay(consumer, {design: "x", f"{cache}/m.pyc": "x", "plan.md": design})

    clean = _audit(consumer, *call)
    for name in ("backups/odd.zzz", ".ai/tmp/odd.zzz"):
        _write(consumer.repo, f".specs/billing/{name}", "x\n")
    found = _audit(consumer, *call)

    assert clean.returncode == 0, _both(clean)
    assert _rows_of(clean.stdout, "left out") == ["tools/__pycache__ (a cache)"]
    assert found.returncode == 1, _both(found)
    for name in ("backups/odd.zzz", ".ai/tmp/odd.zzz"):
        assert f"        .specs/billing/{name}\n" in found.stdout, _both(found)


def test_coverage_of_a_scratch_folder_counts_its_files(consumer: Consumer) -> None:
    """It passed with 0 files, since the folder's own path lies in the scratch."""
    _lay(consumer, {".ai/tmp/billing/raw.csv": "1", "plan.md": "nothing"})
    call = ("coverage", "--per-file", "--root", ".ai/tmp/billing", "--plan", "plan.md")

    result = _audit(consumer, *call)

    assert result.returncode == 1 and "raw.csv" in result.stdout, _both(result)


@_modes_hold
@pytest.mark.parametrize("mode", [0, 0o444])
@pytest.mark.parametrize("gate", ["kinds", "coverage"])
def test_a_gate_over_a_folder_that_it_cannot_open_is_not_measured(
    consumer: Consumer, gate: str, mode: int
) -> None:
    design = ".specs/billing/design.md"
    call = _PLAN_CALL if gate == "coverage" else ("kinds", "--root", ".specs/billing")
    repo = _lay(
        consumer,
        {design: "x", "plan.md": design, ".specs/billing/dark/odd.zzz": "x"},
    )
    (repo / ".specs/billing/dark").chmod(mode)
    try:
        result = _audit(consumer, *call)
    finally:
        (repo / ".specs/billing/dark").chmod(0o755)

    assert result.returncode == 2, _both(result)
    assert "could not measure" in result.stdout and "dark" in result.stdout


def test_the_file_of_another_folder_is_no_row_for_the_file_of_the_start_folder(
    consumer: Consumer,
) -> None:
    """Started in the initiative with `--root .`, its files are named by their bare names."""
    files = {".specs/billing/design.md": "x", "plan.md": ".specs/mail/design.md goes"}
    repo = _lay(consumer, files)
    inside = Consumer(consumer.script, repo / ".specs/billing")
    call = ("coverage", "--per-file", "--root", ".", "--plan", "../../plan.md")

    other = _audit(inside, *call)
    _write(repo, "plan.md", "design.md goes\n")
    own = _audit(inside, *call)

    assert other.returncode == 1, _both(other)
    assert own.returncode == 0, _both(own)


def test_coverage_asks_for_no_row_for_the_git_folder(consumer: Consumer) -> None:
    repo = _lay(consumer, {".specs/billing/design.md": "x", "plan.md": "billing goes"})
    _init(repo / ".specs")

    result = _audit(consumer, "coverage", "--root", ".specs", "--plan", "plan.md")

    assert result.returncode == 0, _both(result)


@pytest.mark.skipif(os.name == "nt", reason="needs a right to link")
def test_the_census_and_kinds_give_a_linked_folder_a_row(consumer: Consumer) -> None:
    """The census passed over it, so nobody read that the clean-up removes a way to a folder elsewhere."""
    repo = _lay(consumer, {".specs/billing/design.md": "x", "data/a.csv": "1"})
    (repo / ".specs/billing/data").symlink_to("../../data", target_is_directory=True)

    census = _audit(consumer, "census", "--root", ".specs/billing")
    kinds = _audit(consumer, "kinds", "--root", ".specs/billing")

    assert "(2 entries, 2 files on disk)" in census.stdout, _both(census)
    assert _unclassified(kinds.stdout) == [".specs/billing/data"], _both(kinds)


def test_the_two_files_of_the_clean_up_itself_have_a_kind(consumer: Consumer) -> None:
    names = ("cleanup-plan.md", "cleanup.md")
    _lay(consumer, {f".specs/billing/{name}": "x" for name in names})

    result = _audit(consumer, "kinds", "--root", ".specs/billing", "--list")

    assert result.returncode == 0, _both(result)
    assert sorted(_kind_members(result.stdout)["decision-record"]) == sorted(names)


def test_kinds_lists_the_files_only_when_asked(consumer: Consumer) -> None:
    """A control: green before too."""
    _lay(consumer, {".specs/billing/design.md": "x"})

    result = _audit(consumer, "kinds", "--root", ".specs/billing")

    assert result.returncode == 0 and "design.md" not in result.stdout, _both(result)


# The file that names a brief, its line, and whether `refs` counts that line.
_EXPECTED = {
    "the plan": (".specs/billing/cleanup-plan.md", "`briefs/run.md` goes", 0),
    "the plan, with a note": (_PLAN, "mail has one too: S/briefs/run.md goes", 0),
    "the plan of another": (".specs/mail/cleanup-plan.md", f"{_BRIEF} goes", 1),
    "a record of what comes next": (
        ".specs/billing/forward-plan.md",
        "Next session: run briefs/run.md",
        1,
    ),
    "a row of a roadmap": (
        ".specs/billing/roadmap.md",
        "| T4 | briefs/run.md | starts after T3 |",
        1,
    ),
    "a record of another initiative": (
        ".specs/mail/roadmap.md",
        f"reuse {_BRIEF} for our T1",
        1,
    ),
    "a settled record": (".specs/billing/roadmap.md", "briefs/run.md: done, D-3", 1),
    "a document": (".specs/billing/design.md", "see briefs/run.md", 1),
}


@pytest.mark.parametrize("case", _EXPECTED)
def test_refs_does_not_count_the_plan_and_counts_every_other_line(
    consumer: Consumer, case: str
) -> None:
    """The plan names each file that it removes. A record that names a brief may send the next session to
    it, and a script cannot tell that from a settled one: a person reads the line."""
    reader, line, counted = _EXPECTED[case]
    held = {_BRIEF: "x", ".specs/mail/briefs/run.md": "x"}
    files = {**held, ".specs/billing/cleanup-plan.md": "x", reader: line}
    _lay(consumer, files)
    plan = ("--plan", ".specs/billing/cleanup-plan.md")

    result = _audit(consumer, "refs", "--target", _BRIEF, *plan)

    assert result.returncode == counted, _both(result)
    row = reader if counted else f"expected {reader}"
    assert _listed(result.stdout) == {row}, _both(result)


def test_files_that_go_together_stop_each_other_and_the_page_says_what_to_write(
    consumer: Consumer,
) -> None:
    """The files of one initiative name each other, and the page asked for exit 0 from every gate with no
    word for such a row. A script cannot tell which of the two stays, so the gate goes on stopping."""
    first, second = ".specs/billing/requirements.md", ".specs/billing/design.md"
    plan = f"- {first}: delete; expected, goes too: {second}\n- {second}: delete\n"
    held = {first: "see design.md", second: "see requirements.md", _PLAN: plan}
    data = {
        ".specs/billing/a.json": "{}",
        ".specs/billing/run.sh": 'cat "$HERE/a.json"',
    }
    _lay(consumer, {**held, **data})

    result = _audit(consumer, "refs", "--target", first, "--plan", _PLAN)
    program = _audit(consumer, "fundep", "--target", ".specs/billing/a.json")

    assert result.returncode == 1, _both(result)
    assert _listed(result.stdout) == {second, f"expected {_PLAN}"}, _both(result)
    assert program.returncode == 1, _both(program)
    assert _listed(program.stdout) == {".specs/billing/run.sh"}, _both(program)
    assert "`expected, goes too: <file>`" in _fold(_skill_section("### 5.5a"))


def test_refs_does_not_judge_without_the_plan_it_was_told_to_read(
    consumer: Consumer,
) -> None:
    _lay(consumer, {_BRIEF: "x"})

    result = _audit(consumer, "refs", "--target", _BRIEF, "--plan", "no-plan.md")

    assert result.returncode == 2 and "no-plan.md" in result.stdout, _both(result)


@pytest.mark.parametrize("gate", [*_SWEEPS, "extraction"])
def test_an_answer_names_the_checkouts_beside_the_project(
    consumer: Consumer, tmp_path: Path, gate: str
) -> None:
    """Neither lies in a searched folder, and each may hold a file that reads the target."""
    repo = _lay(consumer, {_BRIEF: "x"})
    _git(repo, "worktree", "add", "-q", "-b", "side", str(tmp_path / "far" / "tree"))
    _repository(tmp_path / "clone")
    _repository(tmp_path / "far" / "unrelated")

    result = _audit(consumer, gate, "--target", _BRIEF)

    top = tmp_path.resolve()
    assert _passed_over(result.stdout) == {
        (top / "far/tree").as_posix(): "another worktree of the repository",
        (top / "clone").as_posix(): _BESIDE,
    }, _both(result)


@_modes_hold
def test_a_worktree_in_a_folder_that_cannot_be_opened_is_named(
    consumer: Consumer, tmp_path: Path
) -> None:
    repo = _lay(consumer, {_BRIEF: "x"})
    _git(repo, "worktree", "add", "-q", "-b", "side", str(tmp_path / "far" / "tree"))
    _git(repo, "worktree", "add", "-q", "-b", "gone", str(tmp_path / "gone"))
    (tmp_path / "gone").rename(tmp_path / "far" / "moved")
    (tmp_path / "far").chmod(0)
    try:
        result = _audit(consumer, "refs", "--target", _BRIEF)
    finally:
        (tmp_path / "far").chmod(0o755)

    assert _passed_over(result.stdout) == {
        (
            tmp_path.resolve() / "far/tree"
        ).as_posix(): "another worktree of the repository"
    }, _both(result)


# Up to Python 3.13 `is_dir()` and its like of a Path raise an error for what lies in a folder that this user may
# not enter; from 3.14 on they say False, as for a path that is not there. Each row: the call, the closed folder with
# its mode, what the answer has to hold, and a link that leads into the folder beside the project.
_DENIED = "[Errno 13] Permission denied"
_UNSEEN = "could not measure RATES: 1 file(s) or folder(s) could not be opened"
_ASIDE = "../aside"
_CLOSED: dict[str, tuple[str, str, int, str, tuple[str, str] | None]] = {
    "census, the root": (
        "census --root .specs/billing",
        ".specs",
        0o444,
        _DENIED,
        None,
    ),
    "census, the root in a shut folder": (
        "census --root .specs/billing",
        ".specs",
        0,
        _DENIED,
        None,
    ),
    "census, a repository below": (
        "census --root .specs",
        _ASIDE,
        0,
        _DENIED,
        (".specs/mail/.git", "clone/.git"),
    ),
    "kinds, the root": ("kinds --root .specs/mail", ".specs", 0o444, _DENIED, None),
    "kinds, a folder below": (
        "kinds --root .specs",
        ".specs/mail",
        0o444,
        _DENIED,
        None,
    ),
    "kinds, its own list": (
        "kinds --root .specs/billing",
        _ASIDE,
        0,
        _DENIED,
        (".specs/billing/cleanup-kinds.txt", "kinds.txt"),
    ),
    "kinds, its own list beside a named one": (
        "kinds --root .specs/billing --manifest kinds.txt",
        _ASIDE,
        0,
        _DENIED,
        (".specs/billing/cleanup-kinds.txt", "kinds.txt"),
    ),
    "coverage, the folders": (
        "coverage --root .specs --plan plan.md",
        ".specs",
        0o444,
        _DENIED,
        None,
    ),
    "coverage, the root": (
        "coverage --root .specs/billing --plan plan.md",
        ".specs",
        0o444,
        _DENIED,
        None,
    ),
    "coverage, the plan": (
        "coverage --root .specs --plan way.md",
        _ASIDE,
        0,
        _DENIED,
        ("way.md", "plan.md"),
    ),
    "coverage by file, a folder below": (
        "coverage --per-file --root .specs --plan plan.md",
        ".specs/mail",
        0o444,
        _DENIED,
        None,
    ),
    "evidence, the specs": (
        "evidence --symbol RATES",
        ".specs",
        0o444,
        _UNSEEN,
        None,
    ),
    "evidence, a spec": (
        "evidence --symbol RATES",
        ".specs/billing/briefs",
        0o444,
        _UNSEEN,
        None,
    ),
    "evidence, a folder in a spec": (
        "evidence --symbol RATES",
        ".specs/mail/deep",
        0o444,
        _UNSEEN,
        None,
    ),
    "evidence, the folder of the specs": (
        "evidence --symbol RATES --spec-root way",
        _ASIDE,
        0,
        _DENIED,
        ("way", "specs"),
    ),
    "refs, a folder below": (
        f"refs --target {_BRIEF}",
        ".specs/mail",
        0o444,
        _DENIED,
        None,
    ),
    "refs, a target in a folder of it": (
        "refs --target .specs/mail/deep/note.md",
        ".specs/mail",
        0,
        f"Git gave no answer: {_DENIED}",
        None,
    ),
    "refs, the plan": (
        f"refs --target {_BRIEF} --plan way.md",
        _ASIDE,
        0,
        _DENIED,
        ("way.md", "plan.md"),
    ),
    "refs, the folder to search": (
        f"refs --target {_BRIEF} --within .specs/mail/deep",
        ".specs/mail",
        0,
        _DENIED,
        None,
    ),
    "extraction, a folder below": (
        f"extraction --target {_BRIEF}",
        ".specs/mail",
        0o444,
        _DENIED,
        None,
    ),
    "extraction, the target": (
        "extraction --target way.md",
        _ASIDE,
        0,
        _DENIED,
        ("way.md", "plan.md"),
    ),
}


def _beside_a_closed_folder(consumer: Consumer) -> Path:
    """A project whose gates pass or find something, and the folder beside it that links lead into."""
    aside = consumer.repo / _ASIDE
    _repository(aside / "clone")
    for name in ("plan.md", "kinds.txt", "specs/mail/spec.md"):
        _write(aside, name, "x\n")
    return _lay(
        consumer,
        {
            _BRIEF: "do it",
            ".specs/billing/topology.md": "- briefs/run.md: D-3",
            ".specs/mail/deep/note.md": "nothing",
            "src/a.py": "RATES = {}",
            "plan.md": ".specs/billing and .specs/mail go",
            "kinds.txt": "result: *.odd",
        },
    )


@_modes_hold
@pytest.mark.parametrize(
    ("call", "closed", "mode", "says", "link"),
    list(_CLOSED.values()),
    ids=list(_CLOSED),
)
def test_a_gate_says_what_it_may_not_look_at(
    consumer: Consumer,
    call: str,
    closed: str,
    mode: int,
    says: str,
    link: tuple[str, str] | None,
) -> None:
    """On Python 3.14 and later most of these passed, or said that a path that is there is not."""
    repo = _beside_a_closed_folder(consumer)
    if link is not None:
        (repo / link[0]).symlink_to((repo / _ASIDE).resolve() / link[1])

    free = _audit(consumer, *call.split())
    (repo / closed).chmod(mode)
    try:
        result = _audit(consumer, *call.split())
    finally:
        (repo / closed).chmod(0o755)

    assert result.returncode == 2 and says in result.stdout, _both(result)
    assert not result.stderr and says not in _both(free), _both(result) + _both(free)


@_modes_hold
def test_a_repository_around_whose_git_folder_is_closed_is_searched(
    consumer: Consumer, tmp_path: Path
) -> None:
    """Its record calls the brief open. On Python 3.14 and later that repository was none, and the
    brief was SPENT."""
    repo = _beside_a_closed_folder(consumer)
    _write(tmp_path, "roadmap.md", f"{repo.name}/{_BRIEF} is still open\n")
    (tmp_path / ".git").symlink_to(tmp_path / "aside/clone/.git")
    (tmp_path / "aside").chmod(0)
    try:
        result = _audit(consumer, "extraction", "--target", _BRIEF)
    finally:
        (tmp_path / "aside").chmod(0o755)

    assert result.returncode == 1 and "STOP" in result.stdout, _both(result)
    assert "roadmap.md:1: " in result.stdout, _both(result)


@_modes_hold
@pytest.mark.parametrize("way", ["the shell's folder", "the project's .specs"])
def test_a_way_to_the_working_folder_that_may_not_be_looked_at_stops_the_gate(
    consumer: Consumer, tmp_path: Path, way: str
) -> None:
    """Such a way may show the project around it. On Python 3.14 and later the gate passed without it."""
    repo = _beside_a_closed_folder(consumer)
    script, env = consumer.script, {"PWD": repo.as_posix()}
    if way == "the shell's folder":
        (tmp_path / "aside/way").symlink_to(repo)
        env = {"PWD": (tmp_path / "aside/way").as_posix()}
    else:
        _write(repo, "tools/audit.py", _script_text(consumer))
        shutil.rmtree(repo / ".specs")
        (repo / ".specs").symlink_to(tmp_path / "aside/specs")
        script = repo / "tools/audit.py"
    (tmp_path / "aside").chmod(0)
    try:
        result = _audit(
            Consumer(script, repo), "evidence", "--symbol", "RATES", env=env
        )
    finally:
        (tmp_path / "aside").chmod(0o755)

    assert result.returncode == 2 and _DENIED in result.stdout, _both(result)


@pytest.mark.skipif(
    os.name == "nt", reason="Windows says of such a name that it is none"
)
def test_a_list_whose_name_is_too_long_is_no_missing_list(consumer: Consumer) -> None:
    """On Python 3.14 and later the gate passed by its own rules, as if no list had been named."""
    _beside_a_closed_folder(consumer)
    call = ("kinds", "--root", ".specs/billing", "--manifest", "n" * 300)

    result = _audit(consumer, *call)

    assert result.returncode == 2 and "could not measure" in result.stdout, _both(
        result
    )


def test_an_answer_says_that_git_gave_no_list_of_worktrees(consumer: Consumer) -> None:
    """Git may refuse a repository that belongs to another user, and the answer named no worktree at all."""
    repo = _lay(consumer, {_BRIEF: "x"})
    call = ("refs", "--target", _BRIEF)

    listed = _audit(consumer, *call)
    (repo / ".git/HEAD").write_text("damaged\n", encoding="utf-8")
    silent = _audit(consumer, *call)

    assert _passed_over(listed.stdout) == {}, _both(listed)
    assert set(_passed_over(silent.stdout).values()) == {
        "its other worktrees: git gave no list of them"
    }, _both(silent)
    assert listed.returncode == silent.returncode == 0, _both(silent)


@pytest.mark.parametrize("gate", ["fundep", "extraction"])
def test_an_answer_lists_what_it_opens_and_what_it_leaves_out(
    consumer: Consumer, gate: str
) -> None:
    """A pass over types that nobody read looked like a pass over all of them."""
    _lay(consumer, {_BRIEF: "x"})

    out = _audit(consumer, gate, "--target", _BRIEF).stdout

    read = " ".join(_rows_of(out, "programs read") + _rows_of(out, "records read"))
    for name in (".ps1", "Makefile") if gate == "fundep" else ("roadmap.md",):
        assert name in read, out
    for name in (".ai/tmp", "backups", "node_modules", "__pycache__"):
        assert name in out, out


def test_a_run_in_a_folder_that_git_ignores_says_where_paths_are_read_from(
    consumer: Consumer,
) -> None:
    """A copy in the project reads paths from its top, but not from a folder of which it holds nothing."""
    repo = _lay(consumer, {"tools/audit.py": _script_text(consumer), "src/a.py": ""})
    _write(repo, "scratch/.specs/billing/design.md", "x\n")
    script = repo / "tools/audit.py"
    call = ("kinds", "--root", ".specs/billing")

    apart = _audit(Consumer(script, repo / "scratch"), *call)
    _write(repo, ".specs/billing/design.md", "x\n")
    known = _audit(Consumer(script, repo / "src"), *call)

    assert (apart.returncode, known.returncode) == (0, 0), _both(apart) + _both(known)
    assert "NOTE  git holds no file of" in apart.stdout, _both(apart)
    assert "NOTE  git holds no file of" not in known.stdout, _both(known)


_NAMES_A_REPOSITORY = {
    "GIT_DIR": ".git",
    "GIT_WORK_TREE": ".",
    "GIT_COMMON_DIR": ".git",
    "GIT_INDEX_FILE": ".git/index",
}


@pytest.mark.parametrize("name", _NAMES_A_REPOSITORY)
def test_a_setting_that_names_another_repository_changes_no_answer(
    consumer: Consumer, tmp_path: Path, name: str
) -> None:
    """A git hook hands such settings to what it starts. Code that only the hook's repository holds read
    IMPLEMENTED, and for a file that git has removed no gate got an answer. The census stops, as before."""
    other = _repository(tmp_path / "far" / "other")
    _write(other, "src/routes.py", "class InvoiceRouter: ...\n")
    _write(other, ".specs/late.md", "its index holds what this project removed\n")
    _commit(other, "code of another project")
    _project(consumer)
    _write(consumer.repo, ".specs/late.md", "x\n")
    _commit(consumer.repo, "a task")
    _git(consumer.repo, "rm", "-q", "--", ".specs/late.md")
    calls = [call for gate, call in _GATES.items() if gate != "census"]
    calls.append(["evidence", "--symbol", "InvoiceRouter"])
    calls.append(["refs", "--target", ".specs/late.md"])
    env = {name: str(other / _NAMES_A_REPOSITORY[name])}

    for call in calls:
        alone, told = _audit(consumer, *call), _audit(consumer, *call, env=env)

        said = told.stdout.replace("; GIT_DIR is set and is not used", "")
        assert alone.returncode != 2, _both(alone)
        assert (told.returncode, said) == (alone.returncode, alone.stdout), _both(told)
        assert (said != told.stdout) is (name == "GIT_DIR"), _both(told)


# --- coverage: which file a plan names ----------------------------------------------------


def _coverage(
    consumer: Consumer, files: list[str], plan: str, *args: str
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """The run over an initiative that holds `files`, and the paths it calls not named."""
    for name in files:
        _write(consumer.repo, f".specs/a/{name}", "x\n")
    _write(consumer.repo, "plan.md", plan)
    result = _audit(consumer, "coverage", "--plan", "plan.md", *args)
    return result, re.findall(r"^ {8}(\S.*)$", result.stdout, re.M)


_PER_FILE = ("--root", ".specs/a", "--per-file")


@pytest.mark.parametrize(
    ("files", "plan", "missing"),
    [
        (["notes.md", "old/notes.md"], "`notes.md`", ["notes.md", "old/notes.md"]),
        (["notes.md", "old/notes.md"], "notes.md old/notes.md", ["notes.md"]),
        (["new/notes.md", "old/notes.md"], "`old/notes.md`", ["new/notes.md"]),
        (["old/notes.md", "a/old/notes.md"], "a/old/notes.md", ["old/notes.md"]),
        (
            ["b/old/notes.md", "a/old/notes.md"],
            "old/notes.md",
            ["a/old/notes.md", "b/old/notes.md"],
        ),
        (["old/notes.md", "very old/notes.md"], "very old/notes.md", ["old/notes.md"]),
        (
            ["old/notes.md", "x/very old/notes.md"],
            "very old/notes.md",
            ["old/notes.md"],
        ),
        (
            ["old/notes.md", "new/notes.md"],
            "very-old/notes.md new/notes.md",
            ["old/notes.md"],
        ),
        (
            ["old/notes.md", "new/notes.md"],
            "x/old/notes.md new/notes.md",
            ["old/notes.md"],
        ),
        (
            ["old/notes.md", "new/notes.md"],
            "../old/notes.md new/notes.md",
            ["old/notes.md"],
        ),
        (["notes.md", "release-notes.md"], "`release-notes.md`", ["notes.md"]),
        (["notes.md", "notes.md.bak"], "`notes.md.bak`", ["notes.md"]),
        (["notes.md", "my notes.md"], "`my notes.md`", ["notes.md"]),
        (["план.md", "подплан.md"], "`подплан.md`", ["план.md"]),
        (["template.md"], "`_template.md`", ["template.md"]),
        (["notes.md"], "`.specs/b/notes.md`", ["notes.md"]),
        (["notes.md"], "../notes.md, b\\\\notes.md, /srv/notes.md", ["notes.md"]),
        (["old/notes.md"], "`.specs/b/old/notes.md`", ["old/notes.md"]),
    ],
)
def test_coverage_does_not_take_one_files_name_for_another(
    consumer: Consumer, files: list[str], plan: str, missing: list[str]
) -> None:
    """The plan that names one of two files read as the plan for both, and every initiative has a
    `spec.md`, so the plan of one read as that of the next."""
    result, named_not = _coverage(consumer, files, plan, *_PER_FILE)

    assert result.returncode == 1, _both(result)
    assert named_not == [f".specs/a/{name}" for name in missing], _both(result)


@pytest.mark.parametrize(
    "plan",
    [
        "| `.specs/a/notes.md` | keep |\n| `.specs/a/old/notes.md` | delete |\n",
        "|.specs/a/notes.md|keep|\n|.specs/a/old/notes.md|delete|\n",
        "a/notes.md and a/old/notes.md.",
        "- ./notes.md\n- old/notes.md\n",
        "**`./notes.md`**, *old/notes.md*",
        "_a/notes.md_ __a/old/notes.md__",
        "[one](.specs/a/notes.md#top), (old/notes.md:12)",
        "HEAD:.specs/a/notes.md, https://host/x/blob/main/.specs/a/old/notes.md",
        "/srv/project/.specs/a/notes.md '.specs/a/old/notes.md'",
        ".specs\\a\\notes.md .specs\\a\\old\\notes.md",
    ],
)
def test_coverage_reads_a_path_in_every_form_a_plan_writes(
    consumer: Consumer, plan: str
) -> None:
    """A control: each form passed before, and names one of two files that share a name."""
    result, _ = _coverage(consumer, ["notes.md", "old/notes.md"], plan, *_PER_FILE)

    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize(
    "plan",
    [
        "`notes.md`",
        "| notes.md |",
        "notes.md.",
        "_notes.md_",
        "./old/notes.md",
        "old/{plan.md,notes.md}",
        "**notes.md**: keep",
        "old\\notes.md",
    ],
)
def test_coverage_takes_the_bare_name_of_the_only_file_that_has_it(
    consumer: Consumer, plan: str
) -> None:
    """A control: a bare name is enough where no other file has it, as before."""
    result, _ = _coverage(consumer, ["old/notes.md"], plan, *_PER_FILE)

    assert result.returncode == 0, _both(result)


def test_coverage_of_the_whole_project_reads_paths_from_its_root(
    consumer: Consumer,
) -> None:
    for name in ("notes.md", "old/notes.md", "a/old/notes.md"):
        _write(consumer.repo, name, "x\n")
    missing: list[list[str]] = []
    others = "README.md plan.md"
    for plan in ("a/old/notes.md", "./notes.md old/notes.md", "notes.md"):
        _write(consumer.repo, "plan.md", f"{others} {plan}\n")
        args = ("coverage", "--root", ".", "--per-file", "--plan", "plan.md")
        result = _audit(consumer, *args)
        assert result.returncode == 1, _both(result)
        missing.append(re.findall(r"^ {8}(\S.*)$", result.stdout, re.M))

    assert missing == [
        ["./notes.md", "./old/notes.md"],
        ["./a/old/notes.md"],
        ["./a/old/notes.md", "./notes.md", "./old/notes.md"],
    ]


def test_coverage_names_the_paths_to_write(consumer: Consumer) -> None:
    files = ["notes.md", "old/notes.md", "new.md"]
    result, _ = _coverage(consumer, files, "notes.md", *_PER_FILE)

    assert result.returncode == 1, _both(result)
    paths = "".join(f"        .specs/a/{name}\n" for name in sorted(files))
    assert paths in result.stdout, _both(result)
    written, _ = _coverage(consumer, files, paths, *_PER_FILE)
    assert written.returncode == 0, _both(written)


def test_coverage_of_folders_does_not_take_one_name_for_another(
    consumer: Consumer,
) -> None:
    """A plan that names `billing-v2` alone passed for `billing` too."""
    folders = ["billing", "billing-v2", "re-billing", "billing old"]
    files = [f"{folder}/spec.md" for folder in folders]
    plan = "`.specs/a/billing-v2/`, re-billing/ and 'billing old', not .specs/b/billing"
    result, named_not = _coverage(consumer, files, plan, "--root", ".specs/a")
    all_named, _ = _coverage(
        consumer, files, f"{plan}, .specs/a/billing/.", "--root", ".specs/a"
    )

    assert result.returncode == 1 and named_not == [".specs/a/billing"], _both(result)
    assert all_named.returncode == 0, _both(all_named)


# --- census: what an ignored file's row says, and the way on in another repository ---------


def test_census_names_the_call_that_works_where_the_script_lies(
    consumer: Consumer,
) -> None:
    """Below the top of the other repository the call names the folder. It works for a script that lies
    in the project too, also when that is started in a folder of the project."""
    if os.name == "nt":
        pytest.skip("runs the printed line in a POSIX shell")
    own = _repository(consumer.repo / "own specs")
    _write(own, "a b/plan.md", "tracked\n")
    _commit(own, "a plan")
    inside = consumer.repo / "tools" / "audit.py"
    inside.parent.mkdir()
    shutil.copy(consumer.script, inside)
    _git(consumer.repo, "add", "tools")

    for script, start in (
        (consumer.script, consumer.repo),
        (inside, consumer.repo),
        (inside, inside.parent),
    ):
        for target, counted in (
            ("own specs/a b", None),
            ("own specs", "a b"),
        ):
            told = _audit(Consumer(script, start), "census", "--root", target)
            printed = re.search(r"^ {6}(\(cd .*\))$", told.stdout, re.M)
            assert told.returncode == 1 and printed is not None, _both(told)
            call = printed[1].replace(
                "<command>", shlex.join([sys.executable, "-B", str(script)])
            )
            assert ("<initiative>" in call) == (counted is not None), call
            done = subprocess.run(
                ["/bin/sh", "-c", call.replace("<initiative>", "'a b'")],
                cwd=start,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=_TIMEOUT_SECONDS,
            )
            assert done.returncode == 0 and "CENSUS  a b " in done.stdout, _both(done)


_NO_HISTORY = "NO GIT HISTORY - deletion is permanent"


def _rows(
    result: subprocess.CompletedProcess[str], target: str
) -> dict[str, list[str]]:
    """The entries of a census table: name -> tracked, untracked, ignored and the flag."""
    lines = (line.partition(f"  {target}/")[2] for line in result.stdout.splitlines())
    rows = [line.split(maxsplit=4) for line in lines if line]
    return {row[0]: row[1:] for row in rows}


@pytest.mark.parametrize(
    ("case", "where"),
    [
        ("no file left in it", "in"),
        ("cloned with no file", "in"),
        ("its files tracked outside too", "in"),
        ("bare", "in.git"),
        ("bare, ignored", "in.git"),
        ("a .git under another name", "in/dot-git"),
        ("cloned with no file", "backups/in"),
        ("cloned with no file", "node_modules/in"),
    ],
)
def test_census_names_a_repository_below_the_target(
    consumer: Consumer, tmp_path: Path, case: str, where: str
) -> None:
    """The repository around it misses none of its files, so nothing was left over that could fail, and
    the commits in it may be nowhere else."""
    source = _repository(tmp_path / "source")
    _write(consumer.repo, ".specs/kept/spec.md", "tracked\n")
    _write(
        consumer.repo, ".gitignore", "node_modules/\n" + "in.git/\n" * ("ign" in case)
    )
    folder = consumer.repo / ".specs/kept" / where
    if case.startswith("its files"):
        _write(folder, "page.md", "in both\n")
    _commit(consumer.repo, "a spec")
    if case.startswith("its files"):
        _init(folder)
    elif case.startswith("bare"):
        _git(tmp_path, "clone", "-q", "--bare", str(source), str(folder))
    elif case.startswith("a .git"):
        shutil.copytree(source / ".git", folder)
    else:
        _git(tmp_path, "clone", "-q", "--no-checkout", str(source), str(folder))
        if case.startswith("no file left"):
            _git(folder, "checkout", "-q", "HEAD")
            for path in (folder / ".gitignore", folder / ".specs/kept.md"):
                path.unlink()

    for target in (".specs", ".specs/kept"):
        result = _audit(consumer, "census", "--root", target)

        out = _both(result)
        assert result.returncode == 1 and "PASS" not in out, out
        assert "FAIL  1 repositor(ies) below the target." in result.stdout, out
        assert f"\n        .specs/kept/{where}\n" in result.stdout, out
        assert "commits that are not pushed or that no branch or tag holds" in out, out


def test_census_shortens_a_long_list_of_repositories(consumer: Consumer) -> None:
    for number in range(23):
        folder = consumer.repo / f".specs/{number:02}"
        folder.mkdir(parents=True)
        if number:
            shutil.copytree(consumer.repo / ".specs/00/.git", folder / ".git")
        else:
            _init(folder)

    result = _audit(consumer, "census", "--root", ".specs")

    assert result.returncode == 1, _both(result)
    assert "FAIL  23 repositor(ies) below the target." in result.stdout, _both(result)
    assert "        .specs/19\n        ... +3 more\n" in result.stdout, _both(result)


@pytest.mark.parametrize("missing", ["HEAD", "objects", "refs", "nothing"])
def test_census_takes_a_folder_with_the_names_of_git_for_no_repository(
    consumer: Consumer, missing: str
) -> None:
    """A control, green before too: git does not take such a folder for a repository."""
    for name in {"HEAD", "objects/a.md", "refs/a.md"} - {missing, f"{missing}/a.md"}:
        _write(consumer.repo, f".specs/notes/{name}", "a page\n")
    _commit(consumer.repo, "pages")

    result = _audit(consumer, "census", "--root", ".specs")

    assert result.returncode == 0, _both(result)


@pytest.mark.parametrize("folder", ["backups/foo", ".ai/tmp/n", "node_modules"])
def test_census_counts_a_target_that_lies_in_an_archive(
    consumer: Consumer, folder: str
) -> None:
    """It said "0 files on disk" and passed. A cache folder that is itself the target is flagged too."""
    _write(consumer.repo, f"{folder}/note.md", "only here\n")
    _write(consumer.repo, f"{folder}/deep/note.md", "only here\n")

    result = _audit(consumer, "census", "--root", folder)

    assert result.returncode == 0, _both(result)
    assert "(2 entries, 2 files on disk)" in result.stdout, _both(result)
    assert _rows(result, folder) == {
        "note.md": ["0", "1", "0", _NO_HISTORY],
        "deep": ["0", "1", "0", _NO_HISTORY],
    }, _both(result)


def test_census_counts_the_files_of_an_archive_and_flags_no_cache(
    consumer: Consumer,
) -> None:
    """Files in these folders were left out without a word. An ignored file in a folder that a tool fills
    is counted and causes no flag: else each folder whose Python script has run would read MIXED."""
    repo = consumer.repo
    _write(repo, ".gitignore", "node_modules/\n__pycache__/\n*.log\n")
    for name in ("old", "ran", "noted"):
        _write(repo, f".specs/{name}/spec.md", "tracked\n")
    _commit(repo, "three specs")
    _write(repo, ".specs/old/backups/draft.md", "untracked\n")
    _write(repo, ".specs/ran/tools/__pycache__/run.pyc", "x\n")
    _write(repo, ".specs/noted/__pycache__/run.pyc", "x\n")
    _write(repo, ".specs/noted/run.log", "ignored\n")
    for number in range(40):
        _write(repo, f".specs/node_modules/lib{number}/index.js", "x\n")
    _write(repo, ".specs/node_modules/broken/.git", "test data of a package\n")
    _write(repo, ".specs/dist/node_modules/a.js", "x\n")
    _git(repo, "add", "-f", "--", ".specs/dist")

    result = _audit(consumer, "census", "--root", ".specs")

    out = _both(result)
    assert result.returncode == 0, out
    rows = _rows(result, ".specs")
    assert rows.pop("node_modules")[:2] == ["0", "0"], out
    assert rows == {
        "dist": ["1", "0", "0"],
        "noted": ["1", "0", "2", "MIXED - its ignored files have no git history"],
        "old": ["1", "1", "0", "MIXED - dir-level checks lie here"],
        "ran": ["1", "0", "1"],
    }, out
    assert "fully untracked entries : 0\n" in out and "caches alone\n" in out, out
    assert re.search(r"^  cache files, not flagged : 4\d  ", out, re.M), out
    assert len(result.stdout.splitlines()) < 20, out


def test_census_flags_a_cache_folder_that_is_itself_the_target(
    consumer: Consumer,
) -> None:
    """Only a cache below the target flags nothing. Its files here are ignored and nowhere else."""
    _write(consumer.repo, ".gitignore", "node_modules/\n")
    _write(consumer.repo, "node_modules/lib/index.js", "x\n")

    result = _audit(consumer, "census", "--root", "node_modules")

    assert result.returncode == 0, _both(result)
    rows = _rows(result, "node_modules")
    assert rows == {"lib": ["0", "0", "1", _NO_HISTORY]}, _both(result)


def test_census_flags_a_file_in_a_cache_folder_that_git_does_not_ignore(
    consumer: Consumer,
) -> None:
    """Git would show it as new work, so it is no cache."""
    _write(consumer.repo, ".specs/a/spec.md", "tracked\n")
    _commit(consumer.repo, "a spec")
    _write(consumer.repo, ".specs/a/node_modules/lib/patch.js", "by hand\n")

    result = _audit(consumer, "census", "--root", ".specs")

    assert result.returncode == 0, _both(result)
    rows = _rows(result, ".specs")
    assert rows["a"] == ["1", "1", "0", "MIXED - dir-level checks lie here"], _both(
        result
    )
    assert "cache files" not in result.stdout, _both(result)


def test_census_of_a_whole_project_does_not_name_the_project_itself(
    consumer: Consumer,
) -> None:
    """A control, green before too: the project's own `.git` lies at the target, not below it."""
    result = _audit(consumer, "census", "--root", ".")

    assert result.returncode == 0, _both(result)


def test_census_by_a_path_that_goes_up_and_down_claims_no_file(
    consumer: Consumer,
) -> None:
    """A control: git names the files without the way there, so it failed before too, and says so."""
    _write(consumer.repo, ".gitignore", "__pycache__/\n")
    _write(consumer.repo, "src/run.py", "x\n")
    _write(consumer.repo, ".specs/a/__pycache__/run.pyc", "x\n")
    _write(consumer.repo, ".specs/a/spec.md", "x\n")

    result = _audit(consumer, "census", "--root", "src/../.specs")

    assert result.returncode == 1 and not result.stderr, _both(result)
    assert "claimed by NO partition" in result.stdout, _both(result)


def test_a_broken_repository_in_an_archive_is_not_measured(consumer: Consumer) -> None:
    """In `backups` it may be the only copy, and git calls each file in it untracked."""
    inner = _repository(consumer.repo / ".specs/backups/inner")
    (inner / ".git" / "HEAD").unlink()

    result = _audit(consumer, "census", "--root", ".specs")

    _assert_not_measured(result, "git rev-parse in")


def test_census_says_that_an_ignored_file_has_no_history(consumer: Consumer) -> None:
    """An ignored file is in no commit either, and its row had no flag. A cache stays one row, and the
    rows and counts that ignored files alone cause are told from the others."""
    repo = consumer.repo
    _write(repo, ".gitignore", "*.csv\n.cache/\n")
    for name in ("both", "cached", "kept", "mixed"):
        _write(repo, f".specs/{name}/spec.md", "tracked\n")
    _commit(repo, "four specs")
    _write(repo, ".specs/only/data.csv", "1\n")
    _write(repo, ".specs/both/data.csv", "1\n")
    _write(repo, ".specs/mixed/draft.md", "untracked\n")
    _write(repo, ".specs/mixed/data.csv", "1\n")
    _write(repo, ".specs/new/draft.md", "untracked\n")
    for number in range(30):
        _write(repo, f".specs/.cache/{number}", "x\n")
        _write(repo, f".specs/cached/.cache/{number}", "x\n")

    result = _audit(consumer, "census", "--root", ".specs")

    out = _both(result)
    assert result.returncode == 0, out
    rows = [line.partition("  .specs/")[2] for line in result.stdout.splitlines()]
    no_history = "NO GIT HISTORY - deletion is permanent"
    ignored = "MIXED - its ignored files have no git history"
    assert [row.split(maxsplit=4) for row in rows if row] == [
        [".cache", "0", "0", "30", no_history],
        ["both", "1", "0", "1", ignored],
        ["cached", "1", "0", "30", ignored],
        ["kept", "1", "0", "0"],
        ["mixed", "1", "1", "1", "MIXED - dir-level checks lie here"],
        ["new", "0", "1", "0", no_history],
        ["only", "0", "0", "1", no_history],
    ], out
    assert "fully untracked entries : 3  (2 by ignored files alone)\n" in out, out
    assert "mixed entries           : 3  (2 by ignored files alone)\n" in out, out


# --- the skill's own text ----------------------------------------------------------------

_HEADING = re.compile(r"^(#{1,6})\s+\S")
_CONTINUATION = re.compile(r"\\\r?\n[ \t]*")
_EVIDENCE_COMMAND = re.compile(r"\bevidence\b\s+--symbol\b[^\n]*")
_SWEEP = "command grep -rIn --exclude-dir=.git '<basename>' ."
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


_CENSUS_ELSEWHERE = re.compile(r"\(cd \S+ && <command> census --root <initiative>\)")


@pytest.mark.skipif(os.name == "nt", reason="runs the page's line in a POSIX shell")
@pytest.mark.parametrize("where", ["## Step 0", "### 5.5a", "the script's own FAIL"])
def test_the_page_measures_a_specs_repository_and_leaves_the_later_gates_in_the_root(
    consumer: Consumer, where: str
) -> None:
    """A `.specs` that is a repository of its own is measured from inside. The agent's shell keeps
    a folder it was sent to, and from there `refs` measures nothing. A person who comes to one of the
    places alone finds the way on there."""
    page = (_SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert re.search(r"(?<!\()\bcd ", page) is None, "a `cd` that stays in force"

    _write(consumer.repo, ".gitignore", ".specs/\n")
    _write(consumer.repo, "src/run.py", 'BRIEF = ".specs/init1/briefs/run.md"\n')
    _commit(consumer.repo, "a program reads a brief")
    specs = _repository(consumer.repo / ".specs")
    _write(specs, "init1/briefs/run.md", "brief\n")
    _commit(specs, "the brief")
    audit = shlex.join([sys.executable, "-B", str(consumer.script)])
    if where.startswith("#"):
        text = _fold(_skill_section(where))
    else:
        text = _audit(consumer, "census", "--root", ".specs").stdout
    form = _CENSUS_ELSEWHERE.search(text)
    assert form is not None, f"{where} shows no census call for a .specs of its own"
    census = form[0].replace("<command>", audit).replace("<initiative>", "init1")

    done = subprocess.run(
        [
            "/bin/sh",
            "-c",
            f"{audit} census --root .specs; echo from the root: $?\n"
            f"{census}; echo from inside: $?\n"
            f"{audit} refs --target .specs/init1; echo refs: $?\n",
        ],
        cwd=consumer.repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )

    exits = re.findall(r"^(from the root|from inside|refs): (\d+)$", done.stdout, re.M)
    assert exits == [("from the root", "1"), ("from inside", "0"), ("refs", "1")], (
        done.stdout + done.stderr
    )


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
