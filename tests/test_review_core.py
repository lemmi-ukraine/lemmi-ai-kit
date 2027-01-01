"""`review_core` prints the review's mechanical checks, so a session reads them instead of retyping them.

The review's Step 0 list, its stat, its line-ending check, its lint scope and its documentation lookup
were each a command a session had to remember and get right. A plain `git grep` and `git diff HEAD`
cannot see a file the task created, `--stat` rescales its bars, and a zero printed with no count of what
was searched reads as clean. Each test builds a scratch repository in which one fact is planted (a
reader that exists only as an untracked file, a file whose endings changed, a symbol whose signature
changed), runs the script as a process the way a session does, and checks that the planted fact is
printed. A control beside each one shows that the plain command misses it, so the fixture is a real
positive and not a case every instrument passes.
"""

import itertools
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

import pytest

from lemmi_ai_kit import checks

_ROOT = Path(__file__).resolve().parents[1]
_SKILL = _ROOT / "plugins" / "core" / "skills" / "post-task-review"
_SCRIPT = _SKILL / "scripts" / "review_core.py"

# The reader of `alpha` that exists only as an untracked file, with a class and two names the
# derivation must skip by rule (a dunder method and a test function).
_NEW_FEATURE = (
    "from app import alpha\n"
    "\n"
    "RESULT = alpha(2, 3)\n"
    "\n"
    "\n"
    "class Widget:\n"
    "    def __repr__(self):\n"
    '        return "w"\n'
    "\n"
    "\n"
    "def test_new_thing():\n"
    "    return alpha(0, 0)\n"
)

_MATRIX = (
    "| Code Path Changed | Check These Docs |\n"
    "|---|---|\n"
    "| `src/{pkg}.py` (any file) | `docs/guide.md` |\n"
    "| `.ai/` | `AGENTS.md` |\n"
    "| New feature created | create a README |\n"
)

# A peer's untracked code file in a shared checkout: one definition more than the default
# --max-symbols (150), so read whole the tree crosses the cap on the peer's names alone. The test's
# control run shows the crossing, so a changed default fails the control rather than passing.
_PEER_BULK = "".join(f"def peer_name_{n:03d}(): return {n}\n" for n in range(151))
_DELIVERABLE = "# kept out of git\n"
_NOT_LISTED = "(not listed; run without --plan to list them)"


class _Run(NamedTuple):
    repo: Path
    result: "subprocess.CompletedProcess[str]"

    @property
    def lines(self) -> list[str]:
        return self.result.stdout.splitlines()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _base_repo(repo: Path) -> Path:
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    for key, value in (
        ("user.name", "t"),
        ("user.email", "t@example.com"),
        ("commit.gpgsign", "false"),
        ("core.autocrlf", "false"),
    ):
        _git(repo, "config", key, value)
    _write(repo / ".gitignore", "ignored.txt\n")
    _write(
        repo / "AGENTS.md",
        "# Agents\n\n## Commands\n\n```bash\nuv run ruff check .\nuv run pytest -q\n```\n",
    )
    _write(
        repo / "src" / "app.py",
        "def alpha(x):\n    return x\n\n\ndef beta():\n    return 1\n",
    )
    # `gamma` is read here before the task adds it, and `alphabet` is not a reader of `alpha`.
    _write(
        repo / "src" / "user.py",
        "from app import alpha, gamma\n\nVALUE = alpha(1)\nalphabet = 2\n",
    )
    _write(repo / "docs" / "guide.md", "# Guide\n\nCall alpha first.\n")
    for name in ("keep.cfg", "legacy.cfg", "mixed.txt"):
        (repo / name).write_bytes(b"one\r\ntwo\r\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


def _do_task(repo: Path) -> None:
    _write(
        repo / "src" / "app.py",
        "def alpha(x, y):\n    return x + y\n\n\ndef gamma():\n    return 2\n",
    )
    _write(repo / "src" / "new_feature.py", _NEW_FEATURE)
    _write(repo / "ignored.txt", "alpha\n")
    (repo / "keep.cfg").write_bytes(b"one\r\ntwo\r\nthree\r\n")
    (repo / "legacy.cfg").write_bytes(b"one\ntwo\n")
    (repo / "mixed.txt").write_bytes(b"one\r\ntwo\r\nthree\n")
    (repo / "blob.bin").write_bytes(b"\x00\x01\x02")


def _run(cwd: Path, *args: str, ceiling: Path | None = None) -> _Run:
    env = dict(os.environ)
    if ceiling is not None:
        env["GIT_CEILING_DIRECTORIES"] = str(ceiling)
    result = subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
        env=env,
    )
    return _Run(cwd, result)


def _section(run: _Run, number: int) -> list[str]:
    inside = False
    kept: list[str] = []
    for line in run.lines:
        if line.startswith("== "):
            inside = line.startswith(f"== {number}. ")
        elif inside:
            kept.append(line)
    return kept


def _plan_file(folder: Path, *entries: str) -> Path:
    plan = folder / "plan.txt"
    plan.write_text("".join(f"{entry}\n" for entry in entries), encoding="utf-8")
    return plan


@pytest.fixture(scope="module")
def tasked(tmp_path_factory: pytest.TempPathFactory) -> _Run:
    repo = _base_repo(tmp_path_factory.mktemp("core") / "repo")
    _do_task(repo)
    return _run(repo)


def test_untracked_files_are_listed_and_ignored_files_are_not(tasked: _Run) -> None:
    assert "src/new_feature.py" not in _git(
        tasked.repo, "diff", "--name-only", "HEAD"
    ), (
        "control: the plain form must miss the untracked file, or this fixture proves nothing"
    )
    lines = _section(tasked, 1)
    assert "?\tsrc/new_feature.py" in lines
    assert "?\tblob.bin" in lines
    assert "M\tsrc/app.py" in lines
    assert not any("ignored.txt" in line for line in tasked.lines)
    assert (
        "changed: 6 (4 tracked, 2 untracked) of 8 tracked and 2 untracked files"
        in lines
    )


def test_a_clean_tree_prints_its_denominator_and_points_at_base(tmp_path: Path) -> None:
    run = _run(_base_repo(tmp_path / "repo"))
    lines = _section(run, 1)
    assert (
        "changed: 0 (0 tracked, 0 untracked) of 8 tracked and 0 untracked files"
        in lines
    )
    assert any("--base" in line for line in lines)
    assert run.result.returncode == 2


def test_numstat_counts_match_git_and_untracked_files_count_their_lines(
    tasked: _Run,
) -> None:
    printed = {
        line.split("\t")[1]: line.split("\t")[0]
        for line in _section(tasked, 2)
        if "\t" in line
    }
    for row in _git(tasked.repo, "diff", "--numstat", "HEAD").splitlines():
        added, deleted, path = row.split("\t")
        assert printed[path] == f"+{added} -{deleted}", path
    assert printed["src/new_feature.py"] == f"+{len(_NEW_FEATURE.splitlines())} -0"
    assert printed["blob.bin"] == "binary"


def test_plan_comparison_reports_both_directions(tasked: _Run, tmp_path: Path) -> None:
    plan = tmp_path / "plan.txt"
    plan.write_text(
        "# files\n- `src/app.py` change alpha\nsrc/user.py\ndocs/\n", encoding="utf-8"
    )
    run = _run(tasked.repo, "--plan", str(plan))
    lines = _section(run, 2)
    assert "plan: 3 path(s) in plan.txt" in lines
    assert f"changed, not in plan: 5 {_NOT_LISTED}" in lines
    assert "in plan, not changed (2): docs/, src/user.py" in lines
    assert run.result.returncode == 0


def test_no_plan_is_skipped_and_an_unreadable_plan_is_not_checked(
    tasked: _Run, tmp_path: Path
) -> None:
    assert any(
        line.startswith("SKIPPED (not asked): plan comparison")
        for line in _section(tasked, 2)
    )
    run = _run(tasked.repo, "--plan", str(tmp_path / "missing.txt"))
    assert run.result.returncode == 2
    assert any(line.startswith("NOT CHECKED: plan") for line in run.lines)
    assert any(line.startswith("== 4. ") for line in run.lines), (
        "the other sections still ran"
    )


def test_a_plan_limits_every_section_to_its_paths_and_counts_the_rest(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / "notes" / "peer-only-name.md", "a peer's draft\n")
    _write(repo / "peer" / "bulk.py", _PEER_BULK)
    whole = _run(repo)
    assert "?\tnotes/peer-only-name.md" in _section(whole, 1)
    assert any(
        line.startswith("NOT CHECKED: dependents: ") and "not searched" in line
        for line in whole.lines
    )
    assert whole.result.returncode == 2, (
        "control: read whole, the tree crosses the cap on the peer's names, or this proves nothing"
    )

    run = _run(repo, "--plan", str(_plan_file(tmp_path, "src/app.py")))
    assert run.result.returncode == 0, run.result.stdout
    assert "peer-only-name" not in run.result.stdout
    assert "peer_name_" not in run.result.stdout
    for number, column in ((1, 1), (2, 1), (4, 0), (6, 0)):
        rows = [line.split("\t") for line in _section(run, number) if "\t" in line]
        assert rows and {row[column] for row in rows} == {"src/app.py"}, (number, rows)
    assert [line for line in _section(run, 5) if "\t" in line] == [
        ".py\t1 file(s)\truff"
    ]
    dependents = _section(run, 3)
    assert any(line.startswith("gamma (added): ") for line in dependents)
    assert not any("Widget" in line for line in dependents)
    diffed = _git(repo, "diff", "--no-renames", "--name-only", "HEAD").splitlines()
    untracked = _git(repo, "ls-files", "-o", "--exclude-standard").splitlines()
    outside = len(set(diffed) | set(untracked)) - 1
    assert (
        "changed: 1 in the plan (1 tracked, 0 untracked, 0 git-ignored); "
        f"outside the plan: {outside} changed path(s), not listed (run without --plan to list them)"
    ) in _section(run, 1)
    assert f"changed, not in plan: {outside} {_NOT_LISTED}" in _section(run, 2)
    assert run.lines[-1].startswith(
        f"review_core: 1 changed file(s) in the plan, {outside} outside it (not listed); "
    )


def test_a_git_ignored_plan_file_is_listed_as_ignored_not_as_unchanged(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / ".git" / "info" / "exclude", "scratch/\n")
    _write(repo / "scratch" / "deliverable.md", _DELIVERABLE)
    assert "scratch/deliverable.md" not in _git(
        repo, "ls-files", "-o", "--exclude-standard"
    ), "control: git leaves the excluded file out of its untracked list"
    plan = _plan_file(tmp_path, "src/app.py", "scratch/deliverable.md")
    run = _run(repo, "--plan", str(plan))
    assert run.result.returncode == 0, run.result.stdout
    files = _section(run, 1)
    assert "!\tscratch/deliverable.md\tignored (not diffed)" in files
    assert any(
        line.startswith(
            "changed: 2 in the plan (1 tracked, 0 untracked, 1 git-ignored); "
        )
        for line in files
    )
    assert not any(
        line.startswith("in plan, not changed") and "scratch/deliverable.md" in line
        for line in run.lines
    )
    stat = f"+{len(_DELIVERABLE.splitlines())} -0\tscratch/deliverable.md"
    assert stat in _section(run, 2)
    assert "scratch/deliverable.md\tlf" in _section(run, 4), (
        "every section reads the ignored plan file as a new file"
    )
    assert "ignored.txt" not in run.result.stdout, (
        "an ignored file the plan does not name stays out"
    )


def test_a_plan_keeps_the_names_its_files_define_under_a_mnemonic_diff_prefix(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _git(repo, "config", "diff.mnemonicPrefix", "true")
    assert "+++ w/src/app.py" in _git(repo, "diff", "HEAD", "--", "src/app.py"), (
        "control: the configured diff names the work tree w/, not b/"
    )
    lines = _section(_run(repo, "--plan", str(_plan_file(tmp_path, "src/app.py"))), 3)
    assert any(line.startswith("alpha (signature changed): ") for line in lines)
    assert any(line.startswith("gamma (added): ") for line in lines)


def test_derived_symbols_are_labelled_and_skipped_names_are_counted(
    tasked: _Run,
) -> None:
    text = "\n".join(_section(tasked, 3))
    assert re.search(r"^alpha \(signature changed\): ", text, re.MULTILINE)
    assert re.search(r"^beta \(removed\): ", text, re.MULTILINE)
    assert re.search(r"^gamma \(added\): ", text, re.MULTILINE)
    assert re.search(r"^Widget \(added\): ", text, re.MULTILINE)
    assert "__repr__" not in text
    assert "test_new_thing" not in text
    assert "skipped by rule: 2" in text


def test_dependents_list_every_reader_including_untracked_and_never_ignored(
    tasked: _Run,
) -> None:
    expected = 0
    for path in (p for p in tasked.repo.rglob("*.py") if p.is_file()):
        relative = path.relative_to(tasked.repo).as_posix()
        if relative.startswith(".git/"):
            continue
        expected += sum(
            1
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
            if re.search(r"\balpha\b", line)
        )
    tracked_only = _git(tasked.repo, "grep", "-n", "-w", "alpha", "--", "*.py").count(
        "\n"
    )
    assert expected - tracked_only == _NEW_FEATURE.count("alpha"), (
        "control: the plain form misses exactly the untracked file's hits"
    )
    lines = _section(tasked, 3)
    header = next(line for line in lines if line.startswith("alpha ("))
    assert f": {expected} hits in 3 files; 1 outside the changed set" in header
    assert not any("new_feature" in line for line in lines), (
        "files already in the diff are not listed"
    )
    assert any(
        re.fullmatch(r"\s+UNKNOWN\s+src/user\.py\s+2 hit\(s\)", x) for x in lines
    )
    assert not any("guide.md" in line for line in lines), (
        "a derived name is searched in code files only; the guide is Step 7's question"
    )


def test_given_symbols_print_the_surface_beside_a_zero(tasked: _Run) -> None:
    run = _run(
        tasked.repo,
        *("--symbol", "VALUE", "--symbol", "zzz_absent_symbol", "--symbol", "alpha"),
    )
    in_scope = len(
        _git(tasked.repo, "ls-files", "-c", "-o", "--exclude-standard").splitlines()
    )
    code_scope = len(
        _git(
            tasked.repo, "ls-files", "-c", "-o", "--exclude-standard", "--", "*.py"
        ).splitlines()
    )
    lines = _section(run, 3)
    assert (
        "alpha (signature changed): 8 hits in 4 files; 2 outside the changed set"
        in lines
    ), (
        "a given name is a fixed string in every file: it reaches the guide and counts `alphabet`"
    )
    assert any(
        re.fullmatch(r"\s+UNKNOWN\s+docs/guide\.md\s+1 hit\(s\)", x) for x in lines
    )
    assert "beta (removed): 0 hits in 0 files; 0 outside the changed set" in lines
    assert f"  none found over {code_scope} files in scope" in lines
    assert "VALUE (given): 1 hits in 1 files; 1 outside the changed set" in lines
    assert (
        "zzz_absent_symbol (given): 0 hits in 0 files; 0 outside the changed set"
        in lines
    )
    assert f"  none found over {in_scope} files in scope" in lines


def test_roots_limit_both_the_search_and_the_scan_surface_it_prints(
    tasked: _Run,
) -> None:
    run = _run(tasked.repo, "--roots", "docs", "--symbol", "alpha")
    in_docs = _git(
        tasked.repo, "ls-files", "-c", "-o", "--exclude-standard", "--", "docs"
    )
    lines = _section(run, 3)
    assert (
        "scan: git grep -n --untracked -I -F; derived names over 0 code files, "
        f"given names over {len(in_docs.splitlines())} files (roots: docs)"
    ) in lines
    assert (
        "alpha (signature changed): 1 hits in 1 files; 1 outside the changed set"
        in lines
    )
    assert any(
        re.fullmatch(r"\s+UNKNOWN\s+docs/guide\.md\s+1 hit\(s\)", x) for x in lines
    )
    assert not any("src/" in x for x in lines), (
        "readers outside the roots are not searched"
    )


def _unread_folders(tmp_path: Path) -> Path:
    """One folder of each shape that holds the name `alpha` where git shows it to no search, beside
    `docs/` and `src/`, which are read. `gone` was moved away and is still in the index."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".git" / "info" / "exclude", "ignored/\n")
    _write(repo / "ignored" / "reader.py", "alpha(1)\n")
    _write(repo / "gone" / "reader.py", "alpha(1)\n")
    if sys.platform != "win32":
        (repo / "linked").symlink_to("src")
        (repo / "holds_a_link").mkdir()
        (repo / "holds_a_link" / "reader.py").symlink_to("../src/user.py")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "folders")
    (repo / "gone").rename(tmp_path / "moved")
    (repo / "empty").mkdir()
    return repo


def _not_checked(run: _Run) -> list[str]:
    return [line for line in run.lines if line.startswith("NOT CHECKED: ")]


_needs_links = pytest.mark.skipif(
    sys.platform == "win32", reason="making a link needs a right on Windows"
)
_UNREAD = ["absent", "ignored", "empty", pytest.param("linked", marks=_needs_links)]
_HOLDS_A_LINK = pytest.param("holds_a_link", marks=_needs_links)


@pytest.mark.parametrize("folder", [*_UNREAD, _HOLDS_A_LINK, "gone"])
def test_a_root_with_no_file_to_search_is_not_checked_and_named(
    tmp_path: Path, folder: str
) -> None:
    """Alone or beside a folder that is read: `0 hits` there says nothing about who reads a name."""
    repo = _unread_folders(tmp_path)
    for roots in ([folder], ["docs", folder]):
        run = _run(repo, "--roots", *roots, "--symbol", "alpha")
        assert run.result.returncode == 2, (roots, run.lines, run.result.stderr)
        told = _not_checked(run)
        assert len(told) == 1 and told[0] in _section(run, 3), (roots, told)
        assert f" --roots {folder} " in told[0], (roots, told)


@pytest.mark.parametrize(
    "roots", [[], ["."], ["docs"], ["docs/", "src"], ["src/app.py"]]
)
def test_a_root_that_holds_a_file_is_searched_and_fails_nothing(
    tmp_path: Path, roots: list[str]
) -> None:
    run = _run(_unread_folders(tmp_path), *(["--roots", *roots] if roots else []))
    assert (run.result.returncode, _not_checked(run)) == (0, []), run.lines


@pytest.mark.parametrize(
    ("roots", "readers", "code_files"),
    [
        (["."], ["pages/[id]/view.ts", "src/user.py"], 3),
        (["src"], ["src/user.py"], 2),
        (["src/user.py"], ["src/user.py"], 1),
        (["src/*.py"], ["src/user.py"], 2),
        (["src/*"], ["src/user.py"], 2),
        (["pages/[id]"], ["pages/[id]/view.ts"], 1),
        (["docs", "src/user.py"], ["src/user.py"], 1),
        ([":!src"], ["pages/[id]/view.ts"], 1),
        (["docs/guide.md"], [], 0),
    ],
)
def test_a_changed_name_is_searched_in_the_code_files_of_any_root(
    tmp_path: Path, roots: list[str], readers: list[str], code_files: int
) -> None:
    """A file, a pattern, a folder whose name holds brackets and an exclusion reach the same readers
    as a plain folder. The guide names `alpha` too and is no code file, so it is never listed."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "pages" / "[id]" / "view.ts", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "page")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    run = _run(repo, "--roots", *roots)
    assert (run.result.returncode, _not_checked(run)) == (0, []), run.lines
    lines = _section(run, 3)
    listed = [x.split("\t")[1] for x in lines if x.startswith("  UNKNOWN\t")]
    assert listed == readers, lines
    assert any(f"derived names over {code_files} code files" in x for x in lines), lines


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows takes none of these characters in a name"
)
@pytest.mark.parametrize("name", ['a"b.py', "a\\b.py", "a\tb.py", "a:b.py"])
def test_a_reader_whose_name_git_would_quote_is_listed(
    tmp_path: Path, name: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / name, "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "odd name")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    lines = _section(_run(repo), 3)
    shown = name.replace("\t", r"\t")
    assert f"  UNKNOWN\tsrc/{shown}\t1 hit(s)" in lines, lines


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows takes no line break in a name"
)
def test_a_reader_whose_name_holds_a_line_break_is_not_taken_for_another_file(
    tmp_path: Path,
) -> None:
    """The second line of its name is the path of the changed file, which is no outside reader."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "x\nsrc" / "app.py", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "odd name")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    said = "\n".join(_section(_run(repo), 3))
    assert (
        "alpha (signature changed): 4 hits in 3 files; 2 outside the changed set"
        in said
    )
    assert "  UNKNOWN\tsrc/x\\nsrc/app.py\t1 hit(s)" in said, said


def test_a_reader_is_found_when_git_is_set_to_colour_everything(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    _git(repo, "config", "color.ui", "always")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    listed = [x for x in _section(_run(repo), 3) if x.startswith("  UNKNOWN\t")]
    assert listed == ["  UNKNOWN\tsrc/user.py\t2 hit(s)"]


@pytest.mark.parametrize(
    "setting", ["diff.external", "diff.x.command", "diff.x.textconv"]
)
def test_a_diff_tool_of_the_users_own_hides_no_changed_name(
    tmp_path: Path, setting: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / "tests" / "test_app.py", "def test_a():\n    assert alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "task")
    _write(repo / "src" / "app.py", "def alpha(z):\n    return z\n")
    _write(repo / "tests" / "test_app.py", "def test_a():\n    assert alpha(2)\n")
    plain = _run(repo).result
    assert "\nalpha (signature changed): " in plain.stdout, plain.stdout
    _git(repo, "config", setting, "echo")
    _write(repo / ".git" / "info" / "attributes", "*.py diff=x\n")
    assert "+def alpha" not in _git(repo, "diff", "HEAD"), "control: the tool is used"
    set_up = _run(repo).result
    assert (set_up.returncode, set_up.stdout) == (plain.returncode, plain.stdout)


_GENERATED_BASE = "def removed_helper():\n    return 1\n\n\ndef build(\n    first,\n):\n    return first\n"
_GENERATED_TASK = "def added_helper():\n    return 1\n\n\ndef build(\n    first,\n    second,\n):\n    return first\n"


@pytest.mark.parametrize(
    ("attribute", "config"),
    [
        ("-diff", ()),
        ("binary", ()),
        ("diff=blob", (("diff.blob.binary", "true"),)),
    ],
    ids=["-diff", "the binary macro", "a binary diff driver"],
)
def test_a_code_file_git_shows_as_binary_still_gives_its_changed_names(
    tmp_path: Path, attribute: str, config: tuple[tuple[str, str], ...]
) -> None:
    """Generated code is often marked so. Its names have readers in code written by hand, and
    without them section 3 reported 0 derived names for a change it had not read."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".gitattributes", f"*_gen.py {attribute}\n")
    for key, value in config:
        _git(repo, "config", key, value)
    _write(repo / "src" / "schema_gen.py", _GENERATED_BASE)
    _write(repo / "src" / "reader.py", "from schema_gen import removed_helper\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "generated")
    _write(repo / "src" / "schema_gen.py", _GENERATED_TASK)
    assert "Binary files" in _git(repo, "diff", "HEAD"), "control: git shows no hunk"
    run = _run(repo)
    lines = _section(run, 3)
    text = "\n".join(lines)
    for header in (
        "added_helper (added): ",
        "build (signature changed): ",
        "removed_helper (removed): ",
    ):
        assert re.search(f"^{re.escape(header)}", text, re.MULTILINE), text
    assert any(
        re.fullmatch(r"\s+UNKNOWN\s+src/reader\.py\s+1 hit\(s\)", x) for x in lines
    ), text


def test_a_binary_file_with_a_code_extension_does_not_stop_the_diff_being_read(
    tmp_path: Path,
) -> None:
    """A video named `.ts` is such a file. The diff of the code files is asked for as text, so its
    bytes are lines of it: only a line feed may end one, as in git, or the bytes after a form feed
    or a lone carriage return are read as a hunk header of their own. In a text file, too, a form
    feed ends no line: a definition behind one keeps its name."""
    repo = _base_repo(tmp_path / "repo")
    (repo / "src" / "clip.ts").write_bytes(b"\x00one\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a clip")
    (repo / "src" / "clip.ts").write_bytes(
        b"\x00two\x0c@@ a\r@@ b\r+def ghost_name():\n"
    )
    paged = "def alpha(x, y):\n    return x\n\x0cdef paged_helper():\n    return 2\n"
    _write(repo / "src" / "app.py", paged)
    run = _run(repo)
    assert "the diff could not be read" not in run.result.stdout, run.result.stdout
    text = "\n".join(_section(run, 3))
    assert re.search(r"^alpha \(signature changed\): ", text, re.MULTILINE), text
    assert re.search(r"^paged_helper \(added\): ", text, re.MULTILINE), text
    assert "ghost_name" not in text, (
        "bytes behind a carriage return are no line of their own"
    )


def test_a_name_from_a_file_git_shows_as_binary_pushes_no_other_past_the_cap(
    tmp_path: Path,
) -> None:
    """A regenerated file can hold thousands of names. They are searched after the names of the
    files git shows as text, so the cap drops none that was searched before such a file was read."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".gitattributes", "*_gen.py -diff\n")
    _write(
        repo / "src" / "schema_gen.py",
        "def aaa_build(\n    first,\n):\n    return first\n",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "generated")
    _write(
        repo / "src" / "schema_gen.py",
        "def aaa_build(\n    first,\n    second,\n):\n    return first\n\n\ndef aaa_made():\n    return 1\n",
    )
    _write(
        repo / "src" / "app.py",
        "def alpha(x, y):\n    return x\n\n\ndef beta():\n    return 1\n",
    )
    run = _run(repo, "--max-symbols", "1")
    text = "\n".join(_section(run, 3))
    assert re.search(r"^alpha \(signature changed\): ", text, re.MULTILINE), text
    assert (
        "NOT CHECKED: dependents: 2 symbol(s) not searched (over --max-symbols 1): "
        "aaa_build, aaa_made" in run.result.stdout
    ), run.result.stdout


@pytest.mark.parametrize("setting", ["diff.interHunkContext", "GIT_DIFF_OPTS"])
def test_context_lines_that_the_user_asks_for_hide_no_changed_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(
        repo / "src" / "app.py",
        "def alpha(\n    x,\n    y,\n):\n    return x\n\n\nBETA = 1\n",
    )
    _write(repo / "src" / "user.py", "alpha(1, BETA)\n")
    checks = "def test_a():\n    assert alpha(1)\n    x = 1\n    assert BETA\n"
    _write(repo / "tests" / "test_app.py", checks)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "long signature")
    _write(repo / "tests" / "test_app.py", checks.replace("assert", "assert not"))
    _write(
        repo / "src" / "app.py",
        "def alpha(\n    x,\n    z,\n):\n    return x\n\n\nBETA = 2\n",
    )
    plain = _run(repo).result
    for said in (
        "\nalpha (signature changed): ",
        "\nBETA (body or value changed): ",
        "\nrows: 2 ",
    ):
        assert said in plain.stdout, plain.stdout
    if setting.startswith("GIT_"):
        monkeypatch.setenv(setting, "-u5")
    else:
        _git(repo, "config", setting, "9")
    assert "\n return x" in _git(repo, "diff", "-U0", "HEAD").replace("     ", " "), (
        "control"
    )
    set_up = _run(repo).result
    assert (set_up.returncode, set_up.stdout) == (plain.returncode, plain.stdout)


def test_a_reader_in_a_file_with_an_upper_case_extension_is_listed(
    tmp_path: Path,
) -> None:
    """With the default roots as with the folder named, where git was asked for no glob."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "OLD.PY", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "upper case")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    for roots in ([], ["--roots", "src"]):
        listed = [x for x in _section(_run(repo, *roots), 3) if "  UNKNOWN\t" in x]
        assert [x.split("\t")[1] for x in listed] == ["src/OLD.PY", "src/user.py"]


@pytest.mark.parametrize("outside", ["../elsewhere", "ABSOLUTE"])
def test_a_root_outside_the_repository_is_not_checked_and_named(
    tmp_path: Path, outside: str
) -> None:
    """Git refuses it. Alone it leaves nothing to search, which is not the whole tree; beside a
    folder of the repository that folder is still searched."""
    repo = _unread_folders(tmp_path)
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    outside = outside.replace("ABSOLUTE", str(tmp_path / "moved"))
    for roots, hits in (
        ([outside], "0 hits in 0 files; 0"),
        (["docs", outside], "1 hits in 1 files; 1"),
    ):
        run = _run(repo, "--roots", *roots, "--symbol", "alpha")
        assert run.result.returncode == 2, (roots, run.result.stderr)
        told = _not_checked(run)
        assert len(told) == 1 and told[0] in _section(run, 3), (roots, told)
        assert f" --roots {outside} (" in told[0], (roots, told)
        found = f"alpha (signature changed): {hits} outside the changed set"
        assert found in _section(run, 3), (roots, run.lines)


@pytest.mark.parametrize("folder", [*_UNREAD, "."])
def test_a_tests_entry_that_matches_no_file_is_not_checked_and_named(
    tmp_path: Path, folder: str
) -> None:
    repo = _unread_folders(tmp_path)
    for entries in ([f"{folder}/"], ["docs/", f"{folder}/"]):
        run = _run(repo, "--tests", *entries)
        assert run.result.returncode == 2, (entries, run.lines, run.result.stderr)
        told = _not_checked(run)
        assert len(told) == 1 and told[0] in _section(run, 7), (entries, told)
        assert f" --tests {folder}/ " in told[0], (entries, told)


@pytest.mark.parametrize(
    ("entry", "deleted"),
    [
        ("docs/", 0),
        ("docs/*.md", 0),
        ("gone/", 1),
        pytest.param("holds_a_link/", 0, marks=_needs_links),
    ],
)
def test_a_tests_entry_that_matches_a_file_or_a_deleted_one_fails_nothing(
    tmp_path: Path, entry: str, deleted: int
) -> None:
    """The deleted file is part of the change, so the section did read what the entry names, also
    when a plan leaves the deletion out. A link to a file counts as a test path, as it does in the
    census line."""
    repo = _unread_folders(tmp_path)
    run = _run(repo, "--tests", entry)
    assert (run.result.returncode, _not_checked(run)) == (0, []), run.lines
    census = next(x for x in _section(run, 7) if x.startswith("census: "))
    assert f" {deleted} deleted; " in census, census
    _write(repo / "docs" / "more.md", "more\n")
    run = _run(repo, "--tests", entry, "--plan", str(_plan_file(tmp_path, "docs/")))
    assert (run.result.returncode, _not_checked(run)) == (0, []), run.lines


_needs_a_closed_path = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="needs a folder this account may not enter",
)


@_needs_a_closed_path
def test_a_folder_the_account_may_not_enter_ends_no_run(tmp_path: Path) -> None:
    """One tracked file in a closed folder, as a container leaves behind: the run goes on, and one
    line names the folder, wherever the roots lead. Git reports the file as deleted, which nobody can
    know. A plan and roots that both lead elsewhere are the control."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "closed" / "test_it.py", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "closed")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    (repo / "closed").chmod(0)
    try:
        plain = _run(repo)
        searched = _run(repo, "--roots", "closed")
        counted = _run(repo, "--tests", "closed")
        narrowed = _run(repo, "--roots", "src")
        plan = str(_plan_file(tmp_path, "docs/"))
        _write(repo / "docs" / "more.md", "more\n")
        elsewhere = _run(repo, "--plan", plan, "--roots", "src")
    finally:
        (repo / "closed").chmod(0o755)
    for run in (plain, searched, counted, narrowed):
        assert run.result.returncode == 2, (run.lines, run.result.stderr)
        assert "6 of 7 sections ran" in run.lines[-1], run.lines[-1]
        told = _not_checked(run)
        assert len(told) == 1 and told[0].endswith(": closed/"), run.lines
        assert "D\tclosed/test_it.py" not in run.lines, run.lines
    assert (elsewhere.result.returncode, _not_checked(elsewhere)) == (0, [])


@_needs_a_closed_path
def test_twelve_closed_folders_are_named_and_all_are_counted(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    folders = [f"shut{n:02d}" for n in range(14)]
    for folder in folders:
        _write(repo / folder / "x.py", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "folders")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    named = ", ".join(f"{folder}/" for folder in folders[:12])
    for count, rest in ((12, ""), (13, ", ..."), (14, ", ...")):
        for folder in folders[:count]:
            (repo / folder).chmod(0)
        try:
            run = _run(repo)
        finally:
            for folder in folders:
                (repo / folder).chmod(0o755)
        told = _not_checked(run)
        assert (run.result.returncode, len(told)) == (2, 1), run.lines
        assert f" may not open {count} path(s), " in told[0], told
        assert told[0].endswith(f" in them: {named}{rest}"), told


@_needs_a_closed_path
def test_an_absolute_root_in_a_closed_folder_is_told_as_the_relative_one(
    tmp_path: Path,
) -> None:
    """The closed folder is named, once, and the root is not called missing or empty."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "closed" / "deep" / "x.py", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "closed")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    plan = str(_plan_file(tmp_path, "src/app.py"))
    (repo / "closed").chmod(0)
    try:
        runs = [
            _run(repo, "--plan", plan, "--roots", "src", root)
            for root in ("closed/deep", f"{top}/closed/deep")
        ]
    finally:
        (repo / "closed").chmod(0o755)
    for run in runs:
        assert run.result.returncode == 2, (run.lines, run.result.stderr)
        told = _not_checked(run)
        assert len(told) == 1 and told[0].endswith(": closed/"), run.lines


@_needs_a_closed_path
@pytest.mark.parametrize(
    ("root", "hidden"),
    [
        ("lib", True),
        ("src/../lib", True),
        ("src/../lib/shut", True),
        ("src/../docs/../lib/", True),
        ("src/..", True),
        ("missing/../li*", True),
        ("ROOT/lib/deep/../shut", True),
        ("lib/shut/../../src", True),
        ("lib/../src", False),
        ("ROOT/lib/../src", False),
    ],
)
def test_a_root_with_two_dots_names_the_closed_folder_it_leads_to(
    tmp_path: Path, root: str, hidden: bool
) -> None:
    """Git lists nothing in the untracked `lib/shut` and exits 0, and the plan leads elsewhere, so
    only the root can say that a reader may be in there. `lib` alone is a control, and so is the way
    through the closed folder: a link may stand there, so it stays not checked."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "lib" / "use.py", "beta()\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "lib")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    _write(repo / "lib" / "shut" / "x.py", "alpha(1)\n")
    top = _git(repo, "rev-parse", "--show-toplevel").strip()
    plan = str(_plan_file(tmp_path, "src/app.py"))
    (repo / "lib" / "shut").chmod(0)
    try:
        run = _run(repo, "--plan", plan, "--roots", root.replace("ROOT", top))
    finally:
        (repo / "lib" / "shut").chmod(0o755)
    told = _not_checked(run)
    assert (run.result.returncode, len(told)) == ((2, 1) if hidden else (0, 0)), told
    assert all(line.endswith(": lib/shut/") for line in told), told


@_needs_links
@pytest.mark.parametrize("typed", ["way/../src", "ROOT/way/../src"])
@pytest.mark.parametrize(
    ("target", "differ"),
    [("docs/deep", True), ("../other/deep", True), ("docs", False)],
)
def test_a_root_that_a_link_leads_elsewhere_than_git_is_not_checked(
    tmp_path: Path, typed: str, target: str, differ: bool
) -> None:
    """Git takes `way/..` out of the path by its text. On disk `..` is the folder above the link's
    target. What git reads is searched as before, and one line says that it may be the wrong place."""
    repo = _base_repo(tmp_path / "repo")
    (repo / "docs" / "deep").mkdir()
    (tmp_path / "other" / "deep").mkdir(parents=True)
    (repo / "way").symlink_to(target)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "link")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    typed = typed.replace("ROOT", _git(repo, "rev-parse", "--show-toplevel").strip())
    run = _run(repo, "--roots", typed)
    lines = _section(run, 3)
    told = _not_checked(run)
    assert (run.result.returncode, len(told)) == ((2, 1) if differ else (0, 0)), told
    assert "  UNKNOWN\tsrc/user.py\t2 hit(s)" in lines, lines
    for line in told:
        assert line in lines and f" --roots {typed} " in line and "`src`" in line, line


@_needs_a_closed_path
@pytest.mark.parametrize("beside", [[], ["src"], ["closed"]])
def test_a_root_git_refuses_ends_no_run_when_a_folder_is_closed(
    tmp_path: Path, beside: list[str]
) -> None:
    """Such a root may lead anywhere, the closed folder too, and git is asked for it all the same."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "closed" / "x.py", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "closed")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    (repo / "closed").chmod(0)
    try:
        run = _run(repo, "--roots", *beside, ":(bad)src")
    finally:
        (repo / "closed").chmod(0o755)
    assert (run.result.returncode, run.result.stderr) == (2, ""), run.lines
    told = _not_checked(run)
    assert len(told) == 2 and told[0].endswith(": closed/"), told
    assert told[1] in _section(run, 3) and " --roots :(bad)src (" in told[1], told
    assert ("  UNKNOWN\tsrc/user.py\t2 hit(s)" in run.lines) == (beside == ["src"])


@_needs_a_closed_path
@pytest.mark.parametrize("base", ["HEAD", "HEAD~1"])
@pytest.mark.parametrize(
    "entries",
    [
        ["closed/"],
        ["closed/new.py", "closed/old.py"],
        ["closed/old.py"],
        ["Files NOT to modify: closed/old.py"],
    ],
)
@pytest.mark.parametrize("mode", [0, 0o400])
def test_a_plan_that_names_a_closed_folder_with_a_tracked_file_is_not_checked(
    tmp_path: Path, base: str, entries: list[str], mode: int
) -> None:
    """With the roots elsewhere the search never meets the folder. Neither the tracked file nor the
    new one beside it is told as a fact. Git shows the tracked file as deleted from HEAD, and not at
    all from the base that did not have it yet."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "closed" / "old.py", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "closed")
    _do_task(repo)
    _write(repo / "closed" / "new.py", "alpha(2)\n")
    plan = str(_plan_file(tmp_path, "src/app.py", *entries))
    (repo / "closed").chmod(mode)
    try:
        run = _run(repo, "--base", base, "--plan", plan, "--roots", "src")
    finally:
        (repo / "closed").chmod(0o755)
    assert run.result.returncode == 2, (run.lines, run.result.stderr)
    told = _not_checked(run)
    assert len(told) == 1 and told[0].endswith(": closed/"), run.lines
    assert _listed(run) == {"src/app.py"}, run.lines
    assert "in plan, not changed (0): none" in _section(run, 2), run.lines


@_needs_a_closed_path
@pytest.mark.parametrize(
    ("entry", "leads"),
    [
        ("tests/shut/test_a.py", True),
        ("tests/*/test_a.py", True),
        ("tests/sh*", True),
        ("*.md", True),
        (":(glob)tests/**/*.py", True),
        ("docs/*", False),
        ("tests/open/*.py", False),
    ],
)
def test_a_pattern_leads_to_a_closed_folder_unless_its_first_text_rules_it_out(
    tmp_path: Path, entry: str, leads: bool
) -> None:
    """In the plan and as a root alike. Whether it matches a file there is not known, so neither
    comparison lists it as not changed; one that cannot match there still is listed. The folder in
    the closed one is not named beside it."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "tests" / "shut" / "test_a.py", "assert alpha(1)\n")
    _write(repo / "tests" / "shut" / "deep" / "test_c.py", "assert alpha(1)\n")
    _write(repo / "tests" / "open" / "test_b.py", "assert alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "tests")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    given = str(_plan_file(tmp_path, "src/app.py", entry))
    other = tmp_path / "other.txt"
    other.write_text("src/app.py\n", encoding="utf-8")
    (repo / "tests" / "shut").chmod(0)
    try:
        planned = _run(repo, "--plan", given, "--roots", "src")
        searched = _run(repo, "--plan", str(other), "--roots", entry)
    finally:
        (repo / "tests" / "shut").chmod(0o755)
    for run in (planned, searched):
        told = _not_checked(run)
        assert run.result.returncode == (2 if leads else 0), (run.lines, told)
        assert [x.rsplit(": ", 1)[1] for x in told] == ["tests/shut/"] * leads, told
    idle = "(0): none" if leads else f"(1): {entry}"
    assert f"in plan, not changed {idle}" in _section(planned, 2), planned.lines
    if entry.startswith("tests/"):
        line = f"planned test paths not changed {idle}"
        assert line in _section(planned, 7), planned.lines


@pytest.mark.parametrize("entry", ["src/gone/new.py", "src/gone/", "src/app.py/new.py"])
def test_a_planned_path_in_a_folder_that_is_not_there_is_not_called_closed(
    tmp_path: Path, entry: str
) -> None:
    """Git could not open that folder either, and says so in the words it has for a closed one."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    if sys.platform != "win32":  # not known of the git there
        given = [
            "git",
            "ls-files",
            "--others",
            "--ignored",
            "--exclude-standard",
            entry,
        ]
        env = {**os.environ, "LC_ALL": "C"}
        said = subprocess.run(given, cwd=repo, env=env, capture_output=True, check=True)
        assert b"could not open directory" in said.stderr, "control: git warns of it"
    run = _run(repo, "--plan", str(_plan_file(tmp_path, entry)))
    assert (run.result.returncode, _not_checked(run)) == (0, []), run.lines
    assert f"in plan, not changed (1): {entry}" in _section(run, 2), run.lines


@_needs_a_closed_path
def test_nothing_differs_is_said_only_of_what_the_account_may_open(
    tmp_path: Path,
) -> None:
    """The line on `--base` stays, and claims nothing about the closed folder. A plan that names only
    that folder is told of it once, not that its paths may be wrong. The open tree is the control. A
    second closed folder, whose name the first one's name starts, is named as well: git shows its file
    as deleted, so beside the plan something does differ and the run goes on."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "docsets" / "more.md", "more\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "docsets")
    plan = str(_plan_file(tmp_path, "docs/guide.md"))
    nothing = "NOT CHECKED: nothing to compare: nothing differs from HEAD"
    before = _run(repo)
    assert any(x.startswith(f"{nothing}; if") for x in before.lines)
    for folder in ("docs", "docsets"):
        (repo / folder).chmod(0)
    try:
        whole = _run(repo)
        planned = _run(repo, "--plan", plan)
    finally:
        for folder in ("docs", "docsets"):
            (repo / folder).chmod(0o755)
    seen = " in what this account may open; if the work is already"
    shut, told = _not_checked(whole)
    assert shut.endswith(": docs/, docsets/"), whole.lines
    assert told.startswith(f"{nothing}{seen}"), told
    assert [x.endswith(": docs/, docsets/") for x in _not_checked(planned)] == [True]
    notes = [x for x in planned.lines if x.startswith("NOTE: nothing ")]
    assert len(notes) == 1 and f"differs from HEAD{seen}" in notes[0], notes


@_needs_a_closed_path
@pytest.mark.parametrize("mode", [0, 0o400])
def test_a_closed_submodule_is_not_checked_and_named(tmp_path: Path, mode: int) -> None:
    """Git reports no change there and warns of nothing. The open one, which git shows as changed, is
    one control, and a plan and roots that lead elsewhere are the other."""
    root = _base_repo(tmp_path / "workspace")
    lib = _base_repo(tmp_path / "lib")
    _git(root, "-c", "protocol.file.allow=always", "submodule", "add", str(lib), "sub")
    _git(root, "commit", "-q", "-m", "submodule")
    _write(root / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    _write(root / "sub" / "src" / "app.py", "x = 1\n")
    both = str(_plan_file(tmp_path, "src/app.py", "sub/src/app.py"))
    inner, other = tmp_path / "inner.txt", tmp_path / "other.txt"
    inner.write_text("sub/\n", encoding="utf-8")
    other.write_text("src/app.py\n", encoding="utf-8")
    opened = _run(root)
    assert _told(opened) == ["NOT CHECKED sub/"], opened.lines
    (root / "sub").chmod(mode)
    try:
        runs = [
            _run(root),
            _run(root, "--plan", both, "--roots", "src"),
            _run(root, "--plan", str(inner)),
            _run(root, "--plan", str(other), "--roots", "sub/src"),
        ]
        elsewhere = _run(root, "--plan", str(other), "--roots", "src")
    finally:
        (root / "sub").chmod(0o755)
    for run in runs:
        assert run.result.returncode == 2, (run.lines, run.result.stderr)
        told = _not_checked(run)
        assert len(told) == 1 and told[0].endswith(": sub/"), run.lines
        assert told[0] in _section(run, 1) and "may not open" in told[0], told
        assert not any(x.startswith("in plan, not changed (1)") for x in run.lines)
    assert (elsewhere.result.returncode, _not_checked(elsewhere)) == (0, [])


@_needs_a_closed_path
def test_a_planned_file_in_a_closed_git_ignored_folder_is_not_checked_and_named(
    tmp_path: Path,
) -> None:
    """Git warns of it in the listing of ignored files alone. The open folder is one control, and a
    plan that does not lead there is the other."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".git" / "info" / "exclude", "private/\n")
    _write(repo / "private" / "note.py", "alpha(1)\n")
    _do_task(repo)
    plan = str(_plan_file(tmp_path, "src/app.py", "private/note.py"))
    other = tmp_path / "other.txt"
    other.write_text("src/app.py\n", encoding="utf-8")
    opened = _run(repo, "--plan", plan)
    assert "!\tprivate/note.py\tignored (not diffed)" in _section(opened, 1)
    assert opened.result.returncode == 0, opened.lines
    (repo / "private").chmod(0)
    try:
        run = _run(repo, "--plan", plan)
        elsewhere = _run(repo, "--plan", str(other))
    finally:
        (repo / "private").chmod(0o755)
    assert run.result.returncode == 2, (run.lines, run.result.stderr)
    told = _not_checked(run)
    assert len(told) == 1 and told[0].endswith(": private/"), run.lines
    assert "in plan, not changed (0): none" in _section(run, 2), run.lines
    assert (elsewhere.result.returncode, _not_checked(elsewhere)) == (0, [])


@_needs_a_closed_path
def test_a_closed_folder_is_named_when_git_speaks_another_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Several of git's translations put the folder's name in quotes of their own. A git without
    translations is common, so one on PATH words the warning in Ukrainian, but for a caller
    that asks for the C locale, as the real one does. Its own answer is the control."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / "shut" / "new.py", "alpha(1)\n")
    real = shutil.which("git")
    assert real is not None
    folder = tmp_path / "bin"
    folder.mkdir()
    program = folder / "git"
    program.write_text(
        f"""#!/bin/sh
[ "$LC_ALL" = C ] && exec '{real}' "$@"
LC_ALL=C '{real}' "$@" 2> '{folder}/said'
code=$?
sed -e "s/could not open directory '/не вдалося відкрити директорію «/" -e "s,/': ,/»: ," '{folder}/said' >&2
exit $code
""",
        encoding="utf-8",
    )
    program.chmod(0o755)
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    (repo / "shut").chmod(0)
    try:
        said = subprocess.run(
            ["git", "ls-files", "--others"], cwd=repo, capture_output=True, check=True
        ).stderr.decode("utf-8")
        run = _run(repo)
    finally:
        (repo / "shut").chmod(0o755)
    assert "директорію «shut/»: " in said and "'" not in said, said
    assert run.result.returncode == 2, (run.lines, run.result.stderr)
    told = _not_checked(run)
    assert len(told) == 1 and told[0].endswith(": shut/"), run.lines


@_needs_a_closed_path
@pytest.mark.parametrize("name", ["AGENTS.md", "CLAUDE.md"])
def test_a_commands_file_this_account_may_not_open_is_not_checked_and_ends_no_run(
    tmp_path: Path, name: str
) -> None:
    """Untracked, as git ends the run by itself over a changed tracked one."""
    repo = _base_repo(tmp_path / "repo")
    _git(repo, "rm", "-q", "--cached", "AGENTS.md")
    _git(repo, "commit", "-q", "-m", "untracked")
    (repo / "AGENTS.md").rename(repo / name)
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    (repo / name).chmod(0)
    try:
        run = _run(repo)
    finally:
        (repo / name).chmod(0o644)
    assert run.result.returncode == 2, (run.lines, run.result.stderr)
    assert "5 of 7 sections ran" in run.lines[-1], run.lines[-1]
    changed, lint = _not_checked(run)
    assert changed.endswith(f": {name}") and changed in _section(run, 1), changed
    assert f" ({name} unreadable (" in lint and lint in _section(run, 5), lint


@_needs_a_closed_path
@pytest.mark.parametrize(
    ("closed", "mode", "named"),
    [
        # Git lists the file, which nothing can open.
        ("it's shut", 0o400, "it's shut/new.py"),
        ("it's shut/new.py", 0, "it's shut/new.py"),
        # Git lists nothing in the folder, and says so on stderr alone.
        ("it's shut", 0, "it's shut/"),
        ("it's shut", 0o100, "it's shut/"),
    ],
)
def test_an_untracked_file_this_account_may_not_open_is_not_checked_and_named(
    tmp_path: Path, closed: str, mode: int, named: str
) -> None:
    """In one line, whether the plan or the roots lead to it, and not as a file that did not change.
    A pattern that cannot match the one file git lists still is told as not changed. A plan and roots
    that lead elsewhere are the control. The folder's name holds an apostrophe, the character git's
    message puts around it."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / "it's shut" / "new.py", "alpha(1)\n")
    pattern = "it's shut/*.md"
    planned = _plan_file(tmp_path, "src/app.py", "`it's shut/new.py`", f"`{pattern}`")
    other = tmp_path / "other.txt"
    other.write_text("src/app.py\n", encoding="utf-8")
    (repo / closed).chmod(mode)
    try:
        runs = [
            _run(repo),
            _run(repo, "--roots", "it's shut"),
            _run(repo, "--plan", str(planned), "--roots", "src"),
        ]
        searched = _run(repo, "--plan", str(other), "--roots", str(repo))
        control = _run(repo, "--plan", str(other), "--roots", "src")
    finally:
        (repo / closed).chmod(0o755)
    for run in runs:
        assert run.result.returncode == 2, (run.lines, run.result.stderr)
        told = _not_checked(run)
        assert len(told) == 1 and told[0] in _section(run, 1), run.lines
        assert told[0].endswith(f": {named}"), told
    idle = "(0): none" if named.endswith("/") else f"(1): {pattern}"
    assert f"in plan, not changed {idle}" in _section(runs[-1], 2), runs[-1].lines
    assert len(_not_checked(searched)) == 1, "a reader there is missed under this root"
    assert named in _not_checked(searched)[0], searched.lines
    assert (control.result.returncode, _not_checked(control)) == (0, [])


@_needs_a_closed_path
def test_a_changed_link_into_a_closed_folder_is_read_as_its_text(
    tmp_path: Path,
) -> None:
    """Following it ends in a PermissionError. The one line is about the folder itself."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "closed" / "test_it.py", "alpha(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "closed")
    (repo / "into.py").symlink_to("closed/test_it.py")
    (repo / "folder").symlink_to("closed")
    (repo / "closed").chmod(0)
    try:
        run = _run(repo)
    finally:
        (repo / "closed").chmod(0o755)
    assert run.result.returncode == 2, (run.lines, run.result.stderr)
    for name in ("into.py", "folder"):
        assert f"+1 -0\t{name}" in _section(run, 2), run.lines
    told = _not_checked(run)
    assert len(told) == 1 and told[0].endswith(": closed/"), told


@pytest.mark.parametrize(
    ("option", "values"),
    [
        ("--base", ["HEAD", "HEAD"]),
        ("--plan", ["a.txt", "b.txt"]),
        ("--roots", ["src", "docs"]),
        ("--matrix", ["a.md", "b.md"]),
        ("--max-symbols", ["30", "5"]),  # the first is the default, and is still given
        ("--max-files", ["1", "2"]),
        ("--tests", ["src/", "docs/"]),
        ("--max-rows", ["1", "2"]),
    ],
)
def test_an_option_given_twice_is_refused_before_anything_is_read(
    tasked: _Run, option: str, values: list[str]
) -> None:
    """The first value would be dropped without a word. The two options that add up are the control."""
    run = _run(tasked.repo, *(part for value in values for part in (option, value)))
    assert (run.result.returncode, run.lines) == (2, []), run.lines
    assert f"error: argument {option}: given twice" in run.result.stderr
    both = ["--symbol", "alpha", "--symbol", "Call"]
    both += ["--assertion", "check(", "--assertion", "verify("]
    lines = _section(_run(tasked.repo, *both), 3)
    assert any(x.startswith("Call (given): 1 hits") for x in lines), lines


@pytest.mark.parametrize("option", ["--roots", "--tests"])
@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_path_is_refused_before_anything_is_read(
    tasked: _Run, option: str, blank: str
) -> None:
    for given in ([blank], ["docs", blank]):
        run = _run(tasked.repo, option, *given)
        assert run.result.returncode == 2, (given, run.lines, run.result.stderr)
        assert run.lines == [], (given, run.lines)
        assert f"error: argument {option}: " in run.result.stderr, run.result.stderr
        assert "blank" in run.result.stderr, run.result.stderr


def test_an_added_name_prints_counts_only_and_a_given_one_lists_its_readers(
    tasked: _Run,
) -> None:
    lines = _section(tasked, 3)
    at = next(i for i, x in enumerate(lines) if x.startswith("gamma (added): "))
    assert lines[at] == "gamma (added): 2 hits in 2 files; 1 outside the changed set"
    assert not lines[at + 1].startswith("  UNKNOWN"), (
        "nothing written earlier can have read an added name, so its outside hits are not listed"
    )
    listed = _section(_run(tasked.repo, "--symbol", "gamma"), 3)
    assert any(
        re.fullmatch(r"\s+UNKNOWN\s+src/user\.py\s+1 hit\(s\)", x) for x in listed
    ), "--symbol lists the readers of an added name on request"


def test_symbols_beyond_the_cap_are_not_checked_and_named(tasked: _Run) -> None:
    run = _run(tasked.repo, "--max-symbols", "1")
    assert run.result.returncode == 2
    assert any(
        line.startswith("NOT CHECKED: ") and "not searched" in line
        for line in run.lines
    ), run.result.stdout


def test_given_symbols_are_searched_before_the_derived_names_fill_the_cap(
    tasked: _Run,
) -> None:
    run = _run(tasked.repo, "--max-symbols", "1", "--symbol", "zzz_given_name")
    assert run.result.returncode == 2
    assert (
        "zzz_given_name (given): 0 hits in 0 files; 0 outside the changed set"
        in _section(run, 3)
    )
    again = _run(tasked.repo, "--max-symbols", "1", "--symbol", "gamma")
    assert any(line.startswith("gamma (added): ") for line in _section(again, 3)), (
        "a given name that the diff also derives is searched first as well"
    )


def test_readers_beyond_the_file_cap_are_counted_not_dropped(tasked: _Run) -> None:
    run = _run(tasked.repo, "--max-files", "1", "--symbol", "alpha")
    assert run.result.returncode == 2
    lines = _section(run, 3)
    assert (
        sum(1 for x in lines if re.fullmatch(r"\s+UNKNOWN\s+\S+\s+\d+ hit\(s\)", x))
        >= 1
    )
    assert (
        "NOT CHECKED: dependents: alpha: 1 more outside file(s) not listed (--max-files 1)"
        in lines
    )


def test_line_endings_flag_mixed_and_converted_files_and_skip_binary(
    tasked: _Run,
) -> None:
    rows = {
        line.split("\t")[0]: line.split("\t")[1:]
        for line in _section(tasked, 4)
        if "\t" in line
    }
    assert rows["src/app.py"] == ["lf"]
    assert rows["keep.cfg"] == ["crlf"], (
        "control: a CRLF file edited in CRLF is not flagged"
    )
    assert rows["mixed.txt"][0] == "mixed (lf=1 crlf=2)"
    assert rows["mixed.txt"][1] == "MIXED"
    assert rows["legacy.cfg"][0] == "lf"
    assert rows["legacy.cfg"][1].startswith("CHANGED stored crlf, now lf")
    assert rows["blob.bin"] == ["binary (skipped)"]
    assert "endings: lf 3, crlf 1, mixed 1, binary 1; flagged 2 of 6" in _section(
        tasked, 4
    )


# What a program leaves that reads UTF-8 as Windows-1252 and writes it back: an accented letter, an
# apostrophe, a degree sign, an emoji, a Polish and a Cyrillic letter and a byte-order mark, each as two
# to four other letters.
_GARBLED = {
    letter: letter.encode().decode("cp1252")
    for letter in (
        "\u00e9",
        "\u2019",
        "\u00b0",
        "\U0001f600",
        "\u0142",
        "\u041f",
        "\ufeff",
    )
}
# Right text whose letters stand as closely: a German and a French quotation's end, a cut-off word, and
# words in capitals before a no-break space, a dash and a letter with a caron.
_RIGHT = (
    "\u201eSpa\u00df\u201c, \u00abcaf\u00e9\u2026\u201d, 20 \u00b0C, \u00c0\u2026, it\u2019s\n"
    "LIBERT\u00c9\u00a0: QUALIT\u00c9\u2014PRIX, B\u00d6\u2013K\u00d6LN, K\u0158\u00cd\u017d B\u00cd\u0160\n"
)


def test_letter_pairs_of_a_wrong_encoding_are_counted_against_the_base(
    tmp_path: Path,
) -> None:
    """A pair that stood at the base is told apart from the same pair new beside it, right text of
    the same letters is the control, a file with fewer pairs than before is not named, and the files
    that nothing was looked for in are counted. The count is a report: it leaves the exit code and the
    count of the line ends alone."""
    accent, quote = _GARBLED["\u00e9"], _GARBLED["\u2019"]
    repo = _cup_repo(
        tmp_path / "repo",
        {
            "old.md": f"caf{accent}\n".encode(),
            "both.md": f"caf{accent}\n".encode(),
            "fewer.md": f"caf{accent}\ncaf{accent}\n".encode(),
            "right.md": b"cup\n",
            "was-latin.md": "caf\u00e9\n".encode("latin-1"),
        },
    )
    (repo / "old.md").write_bytes(f"caf{accent}\nlid\n".encode())
    (repo / "both.md").write_bytes(f"caf{accent}\nlid\ncaf{accent}\n".encode())
    (repo / "fewer.md").write_bytes(f"caf{accent}\nlid\n".encode())
    (repo / "right.md").write_bytes(_RIGHT.encode())
    (repo / "was-latin.md").write_bytes(f"caf{accent}\n".encode())
    # Read as Latin-1, the apostrophe leaves other letters than read as Windows-1252.
    garbled = [*_GARBLED.values(), "\u2019".encode().decode("latin-1")]
    (repo / "new.md").write_bytes("".join(f"{x}\n" for x in garbled).encode())
    (repo / "blob.bin").write_bytes(b"\x00" + quote.encode())
    (repo / "latin.md").write_bytes("caf\u00e9\n".encode("latin-1"))

    run = _run(repo)

    assert run.result.returncode == 0, run.result.stdout
    section = _section(run, 4)
    told = [line for line in section if line.startswith("wrong encoding: ")]
    assert told == [
        "wrong encoding: both.md: 2 letter pair(s), 1 at the base; lines 1, 3",
        "wrong encoding: new.md: 8 letter pair(s), 0 at the base; lines 1, 2, 3, 4, 5, ...",
        "wrong encoding: was-latin.md: 1 letter pair(s), 0 at the base; lines 1",
        "wrong encoding: 10 more letter pair(s) than at the base, in 3 of 6 text file(s) read; "
        "not read: 1 binary, 1 not UTF-8",
    ]
    assert _ends(run)[1] == "endings: lf 7, binary 1; flagged 0 of 8"


def test_the_letter_pairs_of_a_whole_garbled_file_are_counted_in_linear_time(
    tmp_path: Path,
) -> None:
    """A file with a pair for nearly every letter is the case that the count is for. The bound is
    seconds for the whole script, against more than a minute when the line of each pair is counted from
    the start of the file."""
    repo = _cup_repo(tmp_path / "repo", {"cup.md": b"cup\n"})
    line = "\u041f\u0440\u0438\u0432\u0456\u0442 \u0441\u0432\u0456\u0442\n"
    times = 24_000
    (repo / "cup.md").write_bytes((line.encode().decode("latin-1") * times).encode())

    started = time.perf_counter()
    run = _run(repo)
    took = time.perf_counter() - started

    assert took < 20, f"{took:.1f} s"
    pairs = times * len(line.replace(" ", "").strip())
    assert (
        f"wrong encoding: cup.md: {pairs} letter pair(s), 0 at the base; lines 1, 1, 1, 1, 1, ..."
        in _section(run, 4)
    )


def test_no_letter_pair_prints_the_count_of_files_read(tasked: _Run) -> None:
    """A zero says how much was read."""
    zero = "wrong encoding: 0 more letter pair(s) than at the base, in 0 of {} text file(s) read"
    assert zero.format(5) + "; not read: 1 binary, 0 not UTF-8" in _section(tasked, 4)


def _cup_repo(repo: Path, committed: dict[str, bytes]) -> Path:
    """A repository that holds the given files as committed, byte for byte."""
    _base_repo(repo)
    for name, data in committed.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(data)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "cups")
    return repo


def _ends(run: _Run) -> tuple[dict[str, list[str]], str, str]:
    """Section 4's rows by path, its count line and its LIMIT line."""
    section = _section(run, 4)
    rows = {x.split("\t")[0]: x.split("\t")[1:] for x in section if "\t" in x}
    return rows, section[-2], section[-1]


_LF, _CRLF = b"CUP = 1\nLID = 2\n", b"CUP = 1\r\nLID = 2\r\n"
_LF_CUPS = {"lib/cups.py": _LF, "lib/lids.py": _LF, "lib/__init__.py": b""}


@pytest.mark.parametrize(
    ("path", "against"),
    [
        ("lib/trays.py", "the 2 .py file(s) of its folder are stored lf"),
        # No file of its ending in its folder, so the repository's: the two above, and src/.
        ("tools/trays.py", "the 4 .py file(s) of the repository are stored lf"),
        # A folder whose name is a pattern to git.
        ("lib/[id]/trays.py", "the 1 .py file(s) of its folder are stored lf"),
        # An ending in other letters, and a name without one.
        ("lib/trays.Kettle", "the 1 .Kettle file(s) of its folder are stored lf"),
        ("lib/Trayfile", "the 1 such file(s) of its folder are stored lf"),
    ],
)
def test_a_new_file_with_other_line_ends_than_its_neighbours_is_flagged(
    tmp_path: Path, path: str, against: str
) -> None:
    """Nothing is stored for a new file, so nothing was compared, and its row read as clean."""
    beside = {"lib/cups.KETTLE": _LF, "lib/Cupfile": _LF}
    beside |= {"lib/[id]/cups.py": _LF} if "[" in path else {}
    repo = _cup_repo(tmp_path / "repo", _LF_CUPS | beside)
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_bytes(_CRLF)

    rows, count, limit = _ends(_run(repo))

    assert rows[path] == ["crlf", f"NEW, git would store crlf; {against}"]
    assert count == "endings: crlf 1; flagged 1 of 1"
    assert limit.endswith("not judged: none")


def test_new_folders_ask_git_once_for_the_line_ends_of_the_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its answer is the same for every folder that holds no file of the ending, and in a large
    repository it is the dearest question of the section."""
    repo = _cup_repo(tmp_path / "repo", _LF_CUPS)
    folders = ("amber", "brass", "cobalt")
    for folder in folders:
        (repo / folder).mkdir()
        (repo / folder / "trays.py").write_bytes(_CRLF)
    trace = tmp_path / "git-trace.txt"
    monkeypatch.setenv("GIT_TRACE", str(trace))

    rows, count, _ = _ends(_run(repo))

    against = (
        "NEW, git would store crlf; the 4 .py file(s) of the repository are stored lf"
    )
    assert rows == {f"{folder}/trays.py": ["crlf", against] for folder in folders}
    assert count == "endings: crlf 3; flagged 3 of 3"
    asked = [
        line
        for line in trace.read_text(encoding="utf-8").splitlines()
        if ":(icase,glob)**/*.py" in line
    ]
    assert len(asked) == 1, asked


def test_a_new_file_that_git_cannot_store_is_not_checked_and_ends_no_run(
    tmp_path: Path,
) -> None:
    """A clean filter that fails, as a missing large-file program does: git gives no id for the file."""
    repo = _cup_repo(tmp_path / "repo", {"lib/cups.kettle": _LF})
    _git(repo, "config", "filter.steep.clean", "false")
    _git(repo, "config", "filter.steep.required", "true")
    _write(repo / ".git" / "info" / "attributes", "trays.kettle filter=steep\n")
    (repo / "lib" / "trays.kettle").write_bytes(_CRLF)
    (repo / "lib" / "trays.py").write_bytes(_LF)

    run = _run(repo)

    rows, count, _ = _ends(run)
    told = [x for x in _section(run, 4) if x.startswith("NOT CHECKED: line endings: ")]
    assert len(told) == 1 and "git could not compare lib/trays.kettle (" in told[0], (
        _section(run, 4)
    )
    assert rows["lib/trays.py"] == ["lf"]
    assert count == "endings: lf 1, crlf 1; flagged 0 of 2"
    assert run.result.returncode == 2


def test_two_new_files_do_not_vouch_for_each_other(tmp_path: Path) -> None:
    """Both are staged, so git tracks them. With a plan that covers one of them, the other one is
    no neighbour either."""
    repo = _cup_repo(tmp_path / "repo", _LF_CUPS)
    for name in ("jugs", "trays"):
        (repo / "lib" / f"{name}.py").write_bytes(_CRLF)
    _git(repo, "add", "-A")
    against = "NEW, git would store crlf; the 2 .py file(s) of its folder are stored lf"

    rows, count, _ = _ends(_run(repo))
    planned = _run(repo, "--plan", str(_plan_file(tmp_path, "lib/trays.py")))

    assert rows == dict.fromkeys(["lib/jugs.py", "lib/trays.py"], ["crlf", against])
    assert count == "endings: crlf 2; flagged 2 of 2"
    assert _ends(planned)[0] == {"lib/trays.py": ["crlf", against]}


@pytest.mark.parametrize(
    ("committed", "name", "new", "setting", "judged"),
    [
        pytest.param(_LF_CUPS, "lib/trays.py", _LF, None, True, id="the-same-ends"),
        pytest.param(
            {**_LF_CUPS, "lib/lids.py": _CRLF},
            "lib/trays.py",
            _CRLF,
            None,
            False,
            id="both-forms",
        ),
        pytest.param(
            {"lib/cups.txt": _LF},
            "lib/trays.kettle",
            _CRLF,
            None,
            False,
            id="no-file-of-its-ending",
        ),
        # Names without an ending have nothing in common but that, so another folder's say nothing.
        pytest.param(
            {"lib/Cupfile": _LF, "tools/cups.txt": _LF},
            "tools/Trayfile",
            _CRLF,
            None,
            False,
            id="no-ending-and-none-like-it-in-its-folder",
        ),
        pytest.param(
            _LF_CUPS, "lib/trays.py", _CRLF, "true", True, id="git-converts-it"
        ),
    ],
)
def test_a_new_file_with_sound_line_ends_is_not_flagged(
    tmp_path: Path,
    committed: dict[str, bytes],
    name: str,
    new: bytes,
    setting: str | None,
    judged: bool,
) -> None:
    """The controls. Where nothing says which form is right, the LIMIT line names the file."""
    repo = _cup_repo(tmp_path / "repo", committed)
    if setting is not None:
        _git(repo, "config", "core.autocrlf", setting)
    (repo / name).write_bytes(new)

    run = _run(repo)
    rows, count, limit = _ends(run)

    form = "lf" if new == _LF else "crlf"
    assert rows[name] == [form]
    assert count == f"endings: {form} 1; flagged 0 of 1"
    assert limit.endswith("not judged: none") is judged
    assert (f"not judged: 1 ({name})" in limit) is not judged
    assert run.result.returncode == 0


def test_lint_scope_names_the_tool_and_lists_what_nothing_covers(tasked: _Run) -> None:
    rows = {
        line.split("\t")[0]: line.split("\t")[1:]
        for line in _section(tasked, 5)
        if "\t" in line
    }
    assert rows[".py"] == ["2 file(s)", "ruff"]
    assert rows[".cfg"] == ["2 file(s)", "NO TOOL named in the commands covers it"]
    assert rows[".bin"][1].startswith("NO TOOL")
    assert (
        "lint scope: 2 of 6 changed file(s) have a named tool; 4 have none"
        in _section(tasked, 5)
    )


def test_lint_scope_without_a_commands_section_is_not_checked(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    (repo / "AGENTS.md").unlink()
    run = _run(repo)
    assert run.result.returncode == 2
    assert any(line.startswith("NOT CHECKED: lint scope") for line in _section(run, 5))


def _run_with_commands(tmp_path: Path, section: str, claude: str = "") -> _Run:
    repo = _base_repo(tmp_path / "repo")
    _write(
        repo / "AGENTS.md", f"# Agents\n\n## Commands\n\n{section}\n## Style\n\nruff\n"
    )
    if claude:
        _write(repo / "CLAUDE.md", f"# Claude\n\n## Commands\n\n{claude}\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "commands")
    _do_task(repo)
    return _run(repo)


@pytest.mark.parametrize(
    "words",
    [
        pytest.param(
            "This folder has no build of its own.\n\n### Services\n\nEach `AGENTS.md` below names its own.\n",
            id="sentences",
        ),
        pytest.param(
            "<!-- each service runs\nits own ruff -->\nNo command here.\n<!-- a --> See each service.\n",
            id="a-comment-over-two-lines-says-nothing",
        ),
    ],
)
def test_a_commands_section_in_plain_words_is_named_as_such_and_passes(
    tmp_path: Path, words: str
) -> None:
    """A folder that holds several services has no command of its own and says so in a sentence.
    That read as a missing section, a red line that nobody could mend."""
    run = _run_with_commands(tmp_path, words)
    section = _section(run, 5)
    assert not any(line.startswith("NOT CHECKED") for line in section), section
    assert run.result.returncode == 0
    assert (
        'commands: AGENTS.md section "Commands" is in plain words (2 line(s), no code block); '
        "tools named: none"
    ) in section
    assert (
        "lint scope: 0 of 6 changed file(s) have a named tool; 6 have none" in section
    )


@pytest.mark.parametrize(
    ("section", "why"),
    [
        pytest.param(
            "Run `ruff check` and prettier before each commit.\n",
            "AGENTS.md names prettier, ruff in its Commands section outside a code block; "
            "put each command into one, or leave the tool's name out where it is no command",
            id="a-tool-in-a-sentence",
        ),
        pytest.param(
            "Run ruff before each commit.\n\n```bash\nuv run pytest -q\n```\n",
            None,
            id="a-tool-beside-a-code-block",
        ),
        pytest.param(
            "```bash\n# TODO(project): name the test command\n```\n",
            "no AGENTS.md or CLAUDE.md with a command in its Commands section",
            id="a-code-block-without-a-command",
        ),
        pytest.param(
            "The commands of this folder:\n\n```bash\n# TODO(project): name them\n```\n",
            "no AGENTS.md or CLAUDE.md with a command in its Commands section",
            id="a-sentence-above-such-a-block",
        ),
        pytest.param(
            "TODO(project): lint not found\n> TODO: name the tests\n- TODO: the type check\n",
            "no AGENTS.md or CLAUDE.md with a command in its Commands section",
            id="stubs-that-mark-a-gap",
        ),
        pytest.param(
            "<!-- write the commands\nof this project here -->\n",
            "no AGENTS.md or CLAUDE.md with a command in its Commands section",
            id="a-comment-over-two-lines",
        ),
        pytest.param(
            "\n",
            "no AGENTS.md or CLAUDE.md with a command in its Commands section",
            id="an-empty-section",
        ),
        pytest.param(
            "<!-- lemmi-ai-kit:begin commands -->\n<!-- lemmi-ai-kit:end commands -->\n",
            "no AGENTS.md or CLAUDE.md with a command in its Commands section",
            id="the-markers-of-an-empty-block",
        ),
    ],
)
def test_a_commands_section_that_leaves_a_question_does_not_pass_as_plain_words(
    tmp_path: Path, section: str, why: str | None
) -> None:
    """The second case is as before: the commands are those of the block."""
    run = _run_with_commands(tmp_path, section)
    lines = _section(run, 5)
    if why is None:
        assert (
            'commands: AGENTS.md section "Commands" (1 line(s)); tools named: none'
            in lines
        )
        return
    assert lines == [f"NOT CHECKED: lint scope ({why})"]
    assert run.result.returncode == 2


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_a_code_block_in_the_other_file_is_read_before_plain_words(
    tmp_path: Path, fence: str
) -> None:
    run = _run_with_commands(
        tmp_path,
        "The commands stand in the other file.\n",
        f"{fence}bash\nuv run ruff check .\n{fence}\n",
    )
    assert (
        'commands: CLAUDE.md section "Commands" (1 line(s)); tools named: ruff'
        in _section(run, 5)
    )
    assert run.result.returncode == 0


def test_an_extensionless_shell_script_gets_its_own_row_and_no_tool(
    tmp_path: Path,
) -> None:
    # The commands name shellcheck by a `*.sh` glob, which never reads a hook with no extension, so
    # no script here is credited to it. The others are the control, and keep the plain `(none)` row:
    # another program (once with a shell as an `env` assignment's value), a longer name, a shell line
    # that does not open the file, and an `env` line that stalls a pattern with two ways to read `a==`.
    shells = (
        "#!/bin/sh",
        "#!/bin/zsh",
        "#!/bin/ksh",
        "#! /bin/dash",
        "#!/usr/bin/env bash",
        "#!/usr/bin/env /bin/bash",
        "#!/usr/bin/env -i -S bash -e",
        "#!/usr/bin/env -S /bin/bash -e",
        "#!/usr/bin/env -S A=1 B= bash",
    )
    others = (
        "#!/usr/bin/env python3 sh",
        "#!/usr/bin/env -S SHELL=/bin/bash python3",
        "#!/usr/bin/fish",
        "#!/bin/shfoo",
        "#!/opt/sh-wrapper",
        "echo '#!/bin/sh -e'",
        f"#!/usr/bin/env {'a== ' * 40}python3",
    )
    repo = _base_repo(tmp_path / "repo")
    _write(
        repo / "AGENTS.md",
        "# Agents\n\n## Commands\n\n```bash\nshellcheck scripts/*.sh\n```\n",
    )
    _git(repo, "commit", "-q", "-am", "commands")
    for index, line in enumerate(shells + others):
        _write(repo / "bin" / f"tool{index}", f"{line}\nexit 0\n")
    _write(repo / "bin" / "notes.txt", "#!/bin/sh\n")
    _write(repo / "scripts" / "run.sh", "echo run\n")
    section = _section(_run(repo), 5)
    rows = {
        line.split("\t")[0]: line.split("\t")[1:] for line in section if "\t" in line
    }
    plain = "NO TOOL named in the commands covers it"
    count, hint = rows["(none: shell script)"]
    assert count == f"{len(shells)} file(s)"
    assert hint.startswith("NO TOOL") and hint != plain
    assert rows["(none)"] == [f"{len(others)} file(s)", plain]
    assert rows[".txt"] == ["1 file(s)", plain]
    assert rows[".sh"] == ["1 file(s)", "shellcheck"]
    total = len(shells) + len(others) + 2
    assert (
        f"lint scope: 1 of {total} changed file(s) have a named tool; {total - 1} have none"
        in section
    )


def test_matrix_rows_match_paths_and_an_unmatched_file_reads_unknown(
    tasked: _Run, tmp_path: Path
) -> None:
    matrix = tmp_path / "matrix.md"
    matrix.write_text(_MATRIX, encoding="utf-8")
    lines = _section(_run(tasked.repo, "--matrix", str(matrix)), 6)
    assert "matrix: matrix.md (2 path row(s), 1 event row(s) judged by hand)" in lines
    assert any(x.startswith("src/app.py\t") and "docs/guide.md" in x for x in lines)
    assert any(
        x.startswith("src/new_feature.py\t") and "docs/guide.md" in x for x in lines
    )
    assert any(x.startswith("legacy.cfg\tNO MATRIX ROW") for x in lines)
    assert "matrix: 2 of 6 changed file(s) matched a row; 4 have no row" in lines


def test_the_default_matrix_is_the_labelled_sample_and_a_missing_one_is_not_checked(
    tasked: _Run, tmp_path: Path
) -> None:
    assert any(line.startswith("matrix: SAMPLE ") for line in _section(tasked, 6))
    run = _run(tasked.repo, "--matrix", str(tmp_path / "missing.md"))
    assert run.result.returncode == 2
    assert any(
        line.startswith("NOT CHECKED: documentation matrix") for line in run.lines
    )


def test_base_reviews_committed_work_and_without_it_nothing_differs(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "task")
    assert "changed: 0 (0 tracked, 0 untracked)" in "\n".join(_section(_run(repo), 1))
    run = _run(repo, "--base", "HEAD~1")
    lines = _section(run, 1)
    assert "A\tsrc/new_feature.py" in lines
    assert "M\tsrc/app.py" in lines
    assert (
        "changed: 6 (6 tracked, 0 untracked) of 10 tracked and 0 untracked files"
        in lines
    )
    assert run.lines[0].startswith("review_core: base=HEAD~1 (")


def test_an_unresolvable_base_and_a_non_repository_are_not_checked(
    tasked: _Run, tmp_path: Path
) -> None:
    bad = _run(tasked.repo, "--base", "no-such-ref")
    assert bad.result.returncode == 2
    assert any("no-such-ref" in x and x.startswith("NOT CHECKED:") for x in bad.lines)
    plain = tmp_path / "plain"
    plain.mkdir()
    outside = _run(plain, ceiling=tmp_path)
    assert outside.result.returncode == 2
    assert any(
        x.startswith("NOT CHECKED: not inside a git work tree") for x in outside.lines
    )


def test_the_summary_line_counts_sections_not_checked_and_skipped(tasked: _Run) -> None:
    assert tasked.result.returncode == 0, tasked.result.stderr
    assert tasked.lines[0].startswith("review_core: base=HEAD (")
    assert tasked.lines[-1] == (
        "review_core: 6 changed file(s); 7 of 7 sections ran; 0 NOT CHECKED; 1 skipped (not asked)"
    )


def test_the_skill_points_at_the_script_in_at_most_three_added_lines() -> None:
    full_review = _SKILL / "references" / "full-review.md"
    pointer = [
        line
        for line in full_review.read_text(encoding="utf-8").splitlines()
        if "${CLAUDE_SKILL_DIR}/scripts/review_core.py" in line
    ]
    assert pointer, "full-review.md must name the script by its skill-relative path"
    assert _SCRIPT.is_file()
    lines = (_SKILL / "SKILL.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= checks.MAX_SKILL_LINES, (
        f"{checks.MAX_SKILL_LINES} lines by `wc -l` is the most the skill audit allows"
    )


def _listed(run: _Run) -> set[str]:
    """The paths section 1 lists, tracked and untracked alike."""
    return {line.split("\t")[1] for line in _section(run, 1) if "\t" in line}


@pytest.mark.parametrize(
    ("plan_bytes", "shape"),
    [
        ("﻿src/app.py\n".encode(), "a UTF-8 plan that opens with a byte-order mark"),
        (b"src\n", "a directory named without its trailing slash"),
    ],
    ids=["bom", "bare-directory"],
)
def test_a_plan_in_a_common_shape_still_covers_the_tasks_own_file(
    tmp_path: Path, plan_bytes: bytes, shape: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    plan = tmp_path / "plan.txt"
    plan.write_bytes(plan_bytes)
    run = _run(repo, "--plan", str(plan))
    assert "src/app.py" in _listed(run), (shape, run.result.stdout)


@pytest.mark.parametrize("entry", ["src/app.py", "src/", "src/*.py"])
@pytest.mark.parametrize("through", ["root", "link"])
def test_an_absolute_plan_path_is_read_as_the_relative_one(
    tmp_path: Path, entry: str, through: str
) -> None:
    """The whole output is the same, also when the path is typed through a link to the root, and
    with no backticks where the root's own path has a space."""
    repo = _base_repo(tmp_path / "my own repo")
    _do_task(repo)
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip())
    if through == "link":
        if sys.platform == "win32":
            pytest.skip("making a link needs a right the user may lack")
        top = tmp_path / "a link"
        top.symlink_to(repo)
    relative = _run(repo, "--plan", str(_plan_file(tmp_path, entry, "docs/")))
    assert "src/app.py" in _listed(relative), "control: the entry covers the change"
    plan = _plan_file(
        tmp_path, f"- {top.as_posix()}/{entry} (the module)", f"{top.as_posix()}/docs/"
    )
    assert _run(repo, "--plan", str(plan)).lines == relative.lines


def _covers_none(run: _Run) -> bool:
    return any(
        line.startswith("NOT CHECKED: plan") and "covers none of the changed" in line
        for line in run.lines
    )


@pytest.mark.parametrize(
    ("entry", "relative_exit"),
    [
        ("src/gone.py", 0),
        ("nodir/", 0),
        ("nodir/*.py", 0),
        ("SRC/GONE.PY", 0),
        ("ignored.txt", 0),
        ("src/user.py", 2),
        pytest.param("linked/gone.py", 0, marks=_needs_links),
    ],
)
@pytest.mark.parametrize("through", ["root", pytest.param("link", marks=_needs_links)])
def test_a_plan_of_absolute_paths_alone_that_covers_no_change_is_not_checked(
    tmp_path: Path, entry: str, relative_exit: int, through: str
) -> None:
    """A mistyped or renamed path passed with nothing of the plan reviewed. The relative form is the
    control: a missing or git-ignored path typed so is a plan for what is not there yet."""
    repo = _base_repo(tmp_path / "my own repo")
    _do_task(repo)
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip())
    if entry.startswith("linked/"):
        (repo / "linked").symlink_to("src")
    if through == "link":
        top = tmp_path / "a link"
        top.symlink_to(repo)
    relative = _run(repo, "--plan", str(_plan_file(tmp_path, entry)))
    assert relative.result.returncode == relative_exit, relative.lines
    typed = f"- {top.as_posix()}/{entry} (the module)"
    run = _run(repo, "--plan", str(_plan_file(tmp_path, typed)))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
    hint = f"(first correct a mistyped one; only if the file is git-ignored or not there yet, write the path relative to the repository's root, as `{entry}`)"
    assert (hint in _not_checked(run)[0]) == (relative_exit == 0), run.lines
    assert _listed(run) == _listed(relative), run.lines


@pytest.mark.parametrize(
    ("beside", "exit_code"),
    [
        ("src/app.py", 0),
        ("ROOT/src/app.py", 0),
        ("src/user.py", 2),
        ("ROOT/src/user.py", 2),
        ("ROOT/docs/gone.md", 2),
        ("- `ROOT/docs/gone.md` and `docs/gone.md`", 2),
        ("- docs/gone.md: `ROOT/docs/gone.md`", 2),
        ("ROOT/", 2),
        ("ROOT copy/src/app.py", 2),
        ("../src/app.py", 2),
        ("# src/gone.py", 2),
        (":!docs", 2),
        (":!src", 2),
        ("src/gone.py", 0),
        ("nodir/gone.py", 0),
        ("ignored.txt", 0),
    ],
)
def test_a_missing_absolute_plan_path_beside_another_entry_is_listed(
    tmp_path: Path, beside: str, exit_code: int
) -> None:
    """The entry beside it decides, in either order: a covered change, or a relative path that names
    no tracked file, is read as it is alone. Git reads `:!docs` as "all but docs", and takes that
    folder away from what every other path of the same call finds."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    entries = [f"{top}/src/gone.py", beside.replace("ROOT", top)]
    for lines in (entries, entries[::-1]):
        run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
        found = (run.result.returncode, _covers_none(run))
        assert found == (exit_code, exit_code == 2), run.lines
        idle = [x for x in _section(run, 2) if x.startswith("in plan, not changed ")]
        assert len(idle) == 1 and "src/gone.py" in idle[0], run.lines


def test_absolute_and_relative_plan_paths_are_looked_up_alike(tmp_path: Path) -> None:
    """Git is asked for the two kinds in two calls. A tracked file that an absolute path names and
    the task left unchanged is told as for a relative one, and git-ignored files are listed of both."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / ".git" / "info" / "exclude", "scratch/\n")
    _write(repo / "scratch" / "plan.md", _DELIVERABLE)
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    unchanged = _plan_file(tmp_path, "src/gone.py", f"{top}/src/user.py")
    run = _run(repo, "--plan", str(unchanged))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
    for entries in (("ignored.txt", "scratch/"), ("scratch/", "ignored.txt")):
        relative, absolute = entries
        plan = _plan_file(tmp_path, relative, f"{top}/{absolute}")
        both = _run(repo, "--plan", str(plan))
        assert both.result.returncode == 0, both.lines
        assert _listed(both) == {"ignored.txt", "scratch/plan.md"}, both.lines


@pytest.mark.parametrize("entry", [".", ". (the whole repository)", "- . all of it"])
def test_a_plan_entry_that_is_the_root_itself_ends_at_the_space(
    tmp_path: Path, entry: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, entry)))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
    assert "in plan, not changed (1): ." in _section(run, 2), run.lines


def test_an_absolute_plan_path_in_a_folder_named_after_the_root_is_outside(
    tmp_path: Path,
) -> None:
    """`<root> copy/...`, as a file manager names a copy: cut at the space it is the root itself."""
    repo = _base_repo(tmp_path / "w")
    _write(tmp_path / "w copy" / "src" / "user.py", "alpha(1)\n")
    _do_task(repo)
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    entry = f"{top} copy/src/user.py"
    run = _run(repo, "--plan", str(_plan_file(tmp_path, entry, "src/app.py")))
    assert _listed(run) == {"src/app.py"}, run.lines
    note = f"NOTE: plan entry outside the work tree, not looked up in it: {entry}"
    assert note in _section(run, 1), run.lines
    assert f"in plan, not changed (1): {entry}" in _section(run, 2), run.lines


def test_an_absolute_tests_entry_is_read_as_the_relative_one(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x\n")
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    relative = _run(repo, "--tests", "src/", "docs/*.md")
    assert any("census: 1 of 1 " in x for x in relative.lines), relative.lines
    absolute = _run(repo, "--tests", f"{top}/src/", f"{top}/docs/*.md")
    assert absolute.lines == relative.lines


def test_a_plan_entry_with_brackets_covers_its_literal_path(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "app" / "[id]" / "page.py", "def page():\n    return 1\n")
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "app/[id]/page.py")))
    assert "app/[id]/page.py" in _listed(run), run.result.stdout


def test_a_plan_in_another_encoding_is_not_checked_and_does_not_crash(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    plan = tmp_path / "plan.txt"
    # Windows PowerShell 5.1's `>` writes UTF-16 with a byte-order mark.
    plan.write_bytes("src/app.py\n".encode("utf-16"))
    run = _run(repo, "--plan", str(plan))
    assert "Traceback" not in run.result.stderr, run.result.stderr
    assert run.result.returncode == 2, run.result.stdout
    assert any(line.startswith("NOT CHECKED: plan") for line in run.lines)


def test_a_plan_entry_outside_the_work_tree_is_noted_and_does_not_fail_the_run(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    plan = _plan_file(tmp_path, "src/app.py", "../elsewhere/notes.md", "./")
    run = _run(repo, "--plan", str(plan))
    assert run.result.returncode == 0, run.result.stdout
    assert "src/app.py" in _listed(run)
    assert any(
        "outside the work tree" in line and "../elsewhere/notes.md" in line
        for line in run.lines
    ), run.result.stdout


@pytest.mark.parametrize(
    "entries",
    [("src/not_changed.py", "docs/"), ()],
    ids=["paths-that-did-not-change", "a-plan-with-no-path"],
)
def test_a_plan_that_covers_no_changed_path_is_not_checked(
    tmp_path: Path, entries: tuple[str, ...]
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    covered = _run(repo, "--plan", str(_plan_file(tmp_path, "src/app.py")))
    assert covered.result.returncode == 0, (
        "control: the same tree with a plan that covers a changed path must pass, "
        f"or this proves nothing\n{covered.result.stdout}"
    )
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *entries)))
    assert run.result.returncode == 2, run.result.stdout
    assert any(
        line.startswith("NOT CHECKED: plan")
        and "covers none of the changed paths" in line
        for line in run.lines
    ), run.result.stdout


def test_committed_work_under_its_plan_without_base_is_not_checked(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "task")
    plan = str(_plan_file(tmp_path, "src/app.py"))
    run = _run(repo, "--plan", plan)
    assert run.result.returncode == 2, run.result.stdout
    assert any(
        line.startswith("NOT CHECKED: nothing to compare") and "--base" in line
        for line in run.lines
    ), run.result.stdout
    based = _run(repo, "--plan", plan, "--base", "HEAD~1")
    assert based.result.returncode == 0, based.result.stdout
    assert "src/app.py" in _listed(based)


@pytest.mark.parametrize(
    ("entries", "ignored_file"),
    [
        (("src/",), "src/__pycache__/app.cpython-311.pyc"),
        (("src/app.py", "tasks/FEATURE-x.md"), "tasks/FEATURE-x.md"),
    ],
    ids=[
        "a-folder-that-holds-an-ignored-file",
        "a-plan-that-also-lists-an-ignored-task-doc",
    ],
)
def test_an_ignored_file_under_the_plan_does_not_hide_committed_work(
    tmp_path: Path, entries: tuple[str, ...], ignored_file: str
) -> None:
    """A git-ignored file under a plan entry is listed whether or not it changed, so it must
    not count as the plan's work: committed code with no --base still measured nothing."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "task")
    _write(repo / ".git" / "info" / "exclude", "__pycache__/\ntasks/\n")
    _write(repo / ignored_file, "x\n")
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *entries)))
    assert f"!\t{ignored_file}\tignored (not diffed)" in _section(run, 1), (
        f"control: the ignored file is read as part of the plan\n{run.result.stdout}"
    )
    assert run.result.returncode == 2, run.result.stdout
    assert any(
        line.startswith("NOT CHECKED: plan")
        and "covers none of the changed paths" in line
        for line in run.lines
    ), run.result.stdout


def test_a_plan_that_names_only_ignored_files_is_read_as_it_is(tmp_path: Path) -> None:
    """The near miss: a planning task's plan names only git-ignored files, and no tracked
    file it names went unchanged, so the run lists them and is not stopped."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".git" / "info" / "exclude", "scratch/\n")
    _write(repo / "scratch" / "deliverable.md", _DELIVERABLE)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "scratch/")))
    assert "!\tscratch/deliverable.md\tignored (not diffed)" in _section(run, 1)
    assert run.result.returncode == 0, run.result.stdout


_BOTH = ("src/app.py", "src/new_feature.py")


@pytest.mark.parametrize(
    ("line", "read"),
    [
        ("1. src/app.py", _BOTH[:1]),
        ("2) src/app.py the module", _BOTH[:1]),
        ("- [x] src/app.py", _BOTH[:1]),
        ("* [ ] `src/app.py` the module", _BOTH[:1]),
        ("3. [X] src/app.py", _BOTH[:1]),
        ("| src/app.py | new argument |", _BOTH[:1]),
        ("| 1 | alpha | `src/app.py` | docs |", _BOTH[:1]),
        ("| src/app.py | src/new_feature.py |", _BOTH),
        ("src/app.py: a new argument", _BOTH[:1]),
        ("- src/app.py: `alpha` takes `y`", _BOTH[:1]),
        ("- `alpha` takes `y` in `src/app.py`", _BOTH[:1]),
        ("- `feature/x` changes `src/app.py`", _BOTH[:1]),
        ("- src/app.py:1-2", _BOTH[:1]),
        ("- src/app.py, src/new_feature.py", _BOTH),
        ("- (`src/app.py`) (alpha, gamma), and `src/new_feature.py`", _BOTH),
        ("- src/app.py (called by src/new_feature.py)", _BOTH[:1]),
        ("- src/app.py, see `src/*_feature.py`", _BOTH[1:]),
        ("*_feature*", _BOTH[1:]),
    ],
)
@pytest.mark.parametrize("top", ["", "ROOT/"])
def test_a_plan_line_is_read_as_the_paths_it_names(
    tmp_path: Path, line: str, read: tuple[str, ...], top: str
) -> None:
    """A numbered, ticked or table line was read as the path `1.`, `[x]` or `|`, which counted as a
    file that is not there yet, so the run passed with none of the plan's files in it."""
    repo = _base_repo(tmp_path / "my own repo")
    _do_task(repo)
    if top:
        top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix() + "/"
        line = line.replace("src/", f"{top}src/")
    run = _run(repo, "--plan", str(_plan_file(tmp_path, line)))
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == set(read), run.lines
    assert f"plan: {len(read)} path(s) in plan.txt" in run.lines, run.lines
    assert "in plan, not changed (0): none" in run.lines, run.lines


@pytest.mark.parametrize(
    "line",
    [
        "Files to change:",
        "- [ ] Update the module",
        "1. The new argument",
        "| File | Change |",
        "- `alpha` takes `y`",
        "- `alpha` finds `**` in `src`",
        "`uv run pytest tests/test_app.py` is green",
        "| 1 | n/a | 16/16 | v1.2 |",
        "E.g. the new module",
        "- `feature/new-argument`, not merged",
        "https://example.com/a.py, the page",
        "- `-B.md`, the second half of a name",
        "docs: the guide",
        "- [the module](src/app.py)",
        "- (src/app.py and its test)",
        "`:12`, the line",
    ],
)
def test_a_plan_line_that_names_no_path_excuses_no_empty_plan(
    tmp_path: Path, line: str
) -> None:
    """Such a line counted as a file that is not there yet, alone and beside a mistyped path."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    for lines in ((line,), (line, f"- {top}/src/gone.py")):
        run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
        assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
        told = [x for x in _section(run, 2) if x.startswith("plan: 1 line(s) name no ")]
        assert len(told) == 1 and f'1 "{line}"' in told[0], run.lines
    beside = _run(repo, "--plan", str(_plan_file(tmp_path, line, "- src/app.py")))
    assert beside.result.returncode == 0, beside.lines
    assert _listed(beside) == {"src/app.py"}, beside.lines


@pytest.mark.parametrize(
    ("line", "entry"),
    [
        ("1. src/gone.py", "src/gone.py"),
        ("- [ ] `src/my new file.py`", "src/my new file.py"),
        ("| src/gone.py | docs | n/a |", "src/gone.py"),
        ("- Makefile", "Makefile"),
        ("- ./newtool", "newtool"),
        ("- newdir/", "newdir/"),
        ("- newdir/*", "newdir/*"),
        ("- src/newtool", "src/newtool"),
        ("- .editorconfig", ".editorconfig"),
        ("- ignored.txt, kept out of git", None),
        ("- local", None),
    ],
)
def test_a_plan_for_what_is_not_there_yet_is_read_as_it_is(
    tmp_path: Path, line: str, entry: str | None
) -> None:
    """The near miss: a heading beside a new file's path, or a git-ignored one's, refuses no plan."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / ".git" / "info" / "exclude", "local/\n")
    _write(repo / "local" / "notes.md", "a note\n")
    plan = _plan_file(tmp_path, "Files to change:", "", "---", line)
    run = _run(repo, "--plan", str(plan))
    assert run.result.returncode == 0, run.lines
    idle = (
        f"in plan, not changed (1): {entry}"
        if entry
        else "in plan, not changed (0): none"
    )
    assert idle in run.lines, run.lines


@pytest.mark.parametrize(
    "line",
    ["1. src/user.py", "- [x] src/user.py", "| T1 | src/user.py |", ":(top)docs"],
)
def test_a_plan_line_of_any_form_that_names_an_unchanged_file_is_not_checked(
    tmp_path: Path, line: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, line, "src/gone.py")))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines


_FORBIDDEN = "changed, though the plan says not to modify: "
_TOLD = (
    "NOTE: plan: a line, or a label above it, may say that a changed file is not to be modified; "
    "check it: "
)


def _line_of(lines: list[str], above: int = 0) -> int:
    """The number of the last of these lines that names src/app.py, with some lines above them."""
    return above + max(at for at, x in enumerate(lines, 1) if "src/app.py" in x)


@pytest.mark.parametrize(
    "lines",
    [
        ["- **Files NOT to modify**: `src/user.py`, `src/app.py`"],
        ["**Not to modify, and why:** `src/app.py`"],
        ["Files not to touch: src/app.py"],
        ["__Files not to change:__ __init__.py, src/app.py"],
        ["3. [x] Do not edit: `src/app.py`"],
        ["Do not modify these files:", "- src/app.py"],
        ["## Do not touch", "- src/app.py"],
        ["Do not touch the following files: src/app.py"],
        ["- Don't touch:", "- `src/user.py`", "- `src/app.py`"],
        ["**Files to NOT modify:** `src/app.py`"],
        ["Files NOT to modify in this task - shared:", "", "- src/app.py"],
        [
            "**Files NOT to modify**",
            "",
            "| File | Why |",
            "|---|---|",
            "| `src/app.py` | - |",
        ],
        ["Files NOT to modify:", "- src/user.py: its API stays", "- src/app.py"],
        ["Do not edit:", "src/app.py"],
        ["## Files NOT to change (every task)", "", "- src/app.py"],
        ["| Files NOT to modify | Why |", "|---|---|", "| src/app.py | - |"],
        [
            "| Files to modify | Files NOT to modify |",
            "|---|---|",
            "| src/user.py | src/app.py |",
        ],
        ["Files NOT to modify:", "- Makefile: CI reads it", "- src/app.py: it stays"],
        ["- Don't touch:", "- Makefile: CI reads it", "- src/app.py: it stays"],
        ["Files NOT to modify:", "Makefile: CI reads it", "src/app.py: it stays"],
        ["Files **NOT** to modify: `src/app.py`"],
        ["Files **NOT** to modify:", "- src/app.py: it stays"],
        ["### Files **not** to modify", "- src/app.py"],
        ["Files _not_ to modify: src/app.py"],
        ["**Files** __NOT__ **to modify:**", "- src/app.py"],
        ["__Files to NOT modify__: src/app.py"],
        ["Do *not* modify these *files*:", "- src/app.py"],
        ["| Files **NOT** to modify | Why |", "|---|---|", "| src/app.py | - |"],
        ["\U0001f6ab Files NOT to modify:", "- src/app.py: it stays"],
        ["**Do not touch**", "- src/app.py: CI reads it"],
        ["Do not touch", "", "- src/app.py: CI reads it"],
        ["Do not modify these files", "- [ ] src/app.py"],
        ["## Do not touch ##", "- src/app.py: CI reads it"],
        ["Files that must NOT be modified:", "- src/app.py: CI reads it"],
        ["Files NOT to be modified:", "- src/app.py: CI reads it"],
        ["Files we do not touch:", "- src/app.py: CI reads it"],
        ["Files that we won't change:", "- src/app.py: CI reads it"],
        ["Please do not touch:", "- src/app.py: CI reads it"],
        ["Do not touch any of these files:", "- src/app.py: CI reads it"],
        ["Do not modify or delete:", "- src/app.py: CI reads it"],
        ["Shared files NOT to modify:", "- src/app.py: CI reads it"],
        ["Must not change:", "- src/app.py: CI reads it"],
        ['"Files NOT to modify":', "- src/app.py: CI reads it"],
        ["Files NOT to modify:", "", "Makefile: CI reads it", "src/app.py: it stays"],
        [
            "Files NOT to modify:",
            "- src/user.py: CI",
            "",
            "  It reads the name.",
            "",
            "- src/app.py: CI",
        ],
        ["- Do not touch:", "", "  - src/user.py", "", "  - src/app.py: CI"],
        ["Files NOT to modify:", "- src/user.py", "- src/app.py"],
        ["Files NOT to modify:", "  - src/user.py", "- src/app.py"],
        ["Files NOT to modify: src/user.py and src/app.py"],
        ["- **Files NOT to modify**: `src/app.py`", "- **Dependencies**: None"],
        ["**Files NOT to modify:** `src/app.py` \u2014 CI reads it"],
        [
            "### Files NOT to Modify",
            "",
            "| File | Why |",
            "|---|---|",
            "| `src/app.py` | `src/user.py` reads it |",
            "",
            "## Approach",
        ],
        ["Files NOT to modify:", "- [ ] `src/user.py`", "- [x] `src/app.py`"],
        # A list for the whole plan, then one of a task's own.
        [
            "Do not touch:",
            "- src/user.py",
            "",
            "**Task 1**",
            "- Never edit:",
            "  - src/app.py",
        ],
        [
            "### Files NOT to Modify",
            "",
            "<!-- They are shared. -->",
            "",
            "| File |",
            "|---|",
            "| src/app.py |",
        ],
        ["Do not touch:", "<!-- Files not to modify: shared -->", "- src/app.py"],
        ["**Files NOT to modify:** src/user.py and `src/app.py`"],
        ["Do not touch: src/app.py, `src/user.py`"],
        # An item's reason, in a second line or in a sub-bullet, is no label that ends the list.
        [
            "**Files NOT to modify:**",
            "- `src/user.py`: shared, the public",
            "  code must stay unchanged",
            "- `src/app.py`",
        ],
        [
            "Files NOT to modify:",
            "1. src/user.py: we only call it, the code itself stays",
            "   unchanged.",
            "2. src/app.py: shared",
        ],
        [
            "Files NOT to modify:",
            "- src/user.py: CI",
            "- the code of the reader stays as is",
            "- src/app.py: CI",
        ],
        [
            "Files NOT to modify:",
            "- src/user.py: shared, please",
            "  do not change",
            "- src/app.py",
        ],
        ["Do not touch:", "- src/user.py", "  - the file is frozen", "- src/app.py"],
        [
            "Files NOT to modify:",
            "- src/user.py: shared, please",
            "  do not change: `docs/guide.md` describes it",
            "- src/app.py",
        ],
        ["Do not touch:", "- src/user.py", "  **do not change**", "- src/app.py"],
        [
            "- **Files NOT to modify:**",
            "  - `src/user.py`",
            "    - must not be changed: CI reads it",
            "    - Read-only",
            "",
            "  - `src/app.py`",
        ],
        [
            "Do not touch:",
            "- src/user.py",
            "- **Task 1**",
            "  **Files NOT to modify**",
            "  - src/app.py",
        ],
    ],
)
def test_a_changed_file_that_the_plan_says_not_to_modify_is_reviewed_and_named(
    tmp_path: Path, lines: list[str]
) -> None:
    """A label of its own, and right behind it the path, or directly below it the items. The file counted
    as the plan's own work, so the very change that the plan forbids passed."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    alone = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    assert (alone.result.returncode, _covers_none(alone)) == (2, True), alone.lines
    assert "reword the line that forbids one" in _not_checked(alone)[0], alone.lines
    beside = _run(
        repo, "--plan", str(_plan_file(tmp_path, "- src/new_feature.py", "", *lines))
    )
    planned_too = _run(
        repo, "--plan", str(_plan_file(tmp_path, "- `src/app.py`", "", *lines))
    )
    assert beside.result.returncode == planned_too.result.returncode == 0
    assert _listed(beside) == set(_BOTH), beside.lines
    for run, above in ((alone, 0), (beside, 2), (planned_too, 2)):
        assert "src/app.py" in _listed(run), run.lines
        named = f"{_FORBIDDEN}src/app.py (line {_line_of(lines, above)})"
        assert named in _section(run, 2), run.lines
        assert not [x for x in run.lines if x.startswith(_TOLD)], run.lines


@pytest.mark.parametrize(
    "lines",
    [
        ["Do not touch \u2014", "", "- src/app.py: CI reads it"],
        ["Files NOT to modify \u2014", "", "- src/app.py: CI reads it"],
        ["## Files NOT to modify", "**Tests:**", "- src/app.py: CI reads it"],
        ["- **Files NOT to modify**: `src/user.py`", "- `src/app.py`"],
        ["- Files NOT to modify:", "  - src/user.py", "- src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "Files to modify:", "- src/app.py"],
        ["**Files NOT to modify:** `src/user.py`", "**Tests:** `src/app.py`"],
        ["### Files NOT to modify", "- src/user.py", "### Files", "- src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "## Files to modify", "- src/app.py"],
        ["| Files NOT to modify |", "| src/user.py |", "", "| src/app.py |"],
        [
            "| Files NOT to modify | Files to modify |",
            "|---|---|",
            "| `src/user.py` | `src/app.py` |",
        ],
        ["# DO NOT EDIT", "src/app.py"],
        ["## Files NOT to modify", "- src/user.py", "## Files", "- src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "- Files to modify: `src/app.py`"],
        ["Files NOT to modify:", "- src/user.py", "- **New files:**", "- src/app.py"],
        ["- Do not touch:", "- src/user.py", "- Change:", "- src/app.py"],
        ["**Files NOT to modify:**", "- src/user.py", "**Tests:**", "- src/app.py"],
        ["Do not touch:", "- Never edit: src/user.py", "**Tests:**", "- src/app.py"],
        [
            "Files NOT to modify:",
            "These are shared.",
            "- src/user.py",
            "Tests: the whole file",
            "- src/app.py",
        ],
        ["Files NOT to modify:", "src/user.py", "Files to modify:", "src/app.py"],
        ["Files NOT to modify:", "src/user.py", "", "Tests:", "src/app.py"],
        ["- Do not touch:", "  - src/user.py", "- **Tests:**", "  - src/app.py"],
        ["- **Files NOT to modify:** \u2014", "- **Tests:** `src/app.py`"],
        [
            "\U0001f6ab Files **NOT** to modify:",
            "src/user.py",
            "\u2705 Files to modify:",
            "src/app.py",
        ],
        ["**Files NOT to modify:** \u2014", "", "**Tests:**", "- src/app.py"],
        ["**Files NOT to modify:** -", "", "**Files:**", "- src/app.py"],
        ["**Files NOT to modify:**", "", "**Tests:**", "- src/app.py"],
        ["Do not touch: \u2013", "", "Steps:", "1. `src/app.py`: a name"],
        ["Files NOT to modify: \u2014", "", "- src/app.py"],
        ["**Files NOT to modify** none", "", "**Tests:**", "- src/app.py"],
        ["**Files NOT to modify** (none)", "", "- src/app.py"],
        ["**Files NOT to modify** \u2014 none", "", "**Tests:**", "- src/app.py"],
        ["**Files NOT to modify** src/user.py", "", "**Tests:**", "- src/app.py"],
        ["Files NOT to modify: none", "- src/app.py"],
        ["Files NOT to modify:", "- none", "", "- src/app.py"],
        ["- **Files NOT to modify:**", "  - None.", "  - src/app.py"],
        ["Files NOT to modify:", "", "n/a", "src/app.py"],
        ["- **Files NOT to modify:**", "- **Tests:** `src/app.py`"],
        [
            "## Do not touch",
            "- src/user.py",
            "",
            "**Files to modify:**",
            "- src/app.py",
        ],
        ["## Files NOT to modify", "- src/user.py", "### New files", "- src/app.py"],
        ["## Files NOT to modify", "none", "- Files to modify:", "  - src/app.py"],
        ["## Files NOT to modify", "- src/user.py", "Files changed: `src/app.py`"],
        [
            "## Files NOT to modify",
            "- src/user.py",
            "**Files to modify**",
            "- src/app.py",
        ],
        ["Do not touch:", "- src/user.py", "**Files to modify**", "- src/app.py"],
        ["Do not touch:", "src/user.py", "Files to modify", "src/app.py"],
        ["Files NOT to modify:", "src/user.py", "**Tests:**", "src/app.py"],
        ["Files NOT to modify:", "src/user.py", "Modified files:", "src/app.py"],
        ["Do not touch:", "```", "src/user.py", "```", "Changes:", "- src/app.py"],
        ["Do not touch:", "- src/user.py", "Files to create/modify:", "- src/app.py"],
        ["Do not touch:", "src/user.py", "**Tests (unit):**", "- src/app.py"],
        ["Do not touch:", "src/user.py", "files to modify:", "- src/app.py"],
        ["Do not touch:", "- src/user.py", "# Files to modify", "- src/app.py"],
        ["Files to modify (the API does not change):", "- src/app.py"],
        ["**Refactor, behaviour must not change:**", "- src/app.py"],
        ["## Move the reader, do not change its output", "- src/app.py"],
        ["<!-- do not edit -->", "- src/app.py"],
        ["Files that do not change their API:", "- src/app.py"],
        ["1. Read the page", "   Do not touch: `src/user.py`", "2. Edit `src/app.py`"],
        [
            "- Read the page",
            "  Files NOT to modify:",
            "  - `src/user.py`",
            "- Edit `src/app.py`",
        ],
        ["**Files NOT to modify:**", "**Files**", "- src/app.py"],
        ["- Do not touch: src/user.py", "- src/app.py: add the flag"],
        [
            "- **Files NOT to modify**:",
            "- **Dependencies**: None",
            "- **Criteria**:",
            "  - `src/app.py` works",
        ],
        ["- **Files NOT to modify**:", "  - src/user.py", "", "1. src/app.py"],
        ["- `src/app.py`: used by CI", "- `src/user.py`: read-only"],
        ["## Files NOT to modify: none", "- src/app.py"],
        ["**Files to modify (tests unchanged):**", "- src/app.py"],
        [
            "Do not touch:",
            "- src/user.py",
            "- **Task 1**",
            "  - Do not touch: src/user.py",
            "  - Files to modify: `src/app.py`",
        ],
    ],
)
def test_a_changed_file_that_no_word_of_the_plan_forbids_is_its_work(
    tmp_path: Path, lines: list[str]
) -> None:
    """Some of these plans were stopped, though they name what they change under a heading, under a label
    such as `Tests:` or in the next step."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == {"src/app.py"}, run.lines
    assert not [x for x in run.lines if x.startswith((_FORBIDDEN, _TOLD))], run.lines


@pytest.mark.parametrize(
    "lines",
    [
        ["- **Files NOT to modify:** the guide; `src/app.py`"],
        [
            "- **Files NOT to modify**: `src/user.py` (read only),",
            "  `src/app.py`, all",
        ],
        ["**Files NOT to modify:** `src/user.py` (read only) and", "`src/app.py`."],
        ["| Do not change | `src/app.py` |"],
        ["- Never edit `src/user.py`, `src/app.py`"],
        ["## Files NOT to modify", "", "### Readers", "", "- src/app.py"],
        ["- Do not edit `src/app.py` by hand, run the generator"],
        ["- **Do not modify:**", "  - the guide;", "  - src/app.py"],
        [
            "### 10.3 Files NOT to Modify",
            "",
            "| `src/user.py` | - |",
            "",
            "and `src/app.py`",
        ],
        ["**Files NOT to modify:**", "- **Reader:** `src/app.py`"],
        ["Files NOT to modify:", "1. src/user.py", "2. NOTE: shared", "3. src/app.py"],
        ["- Do not touch:", "- Never edit: `src/user.py`", "- src/app.py: it stays"],
        ["Files NOT to modify:", "- Shared:", "- src/app.py: it stays"],
        ["Do not touch:", "Never edit: `src/user.py`", "Reader: `src/app.py`"],
        ["Files NOT to modify:", "**Why:** CI reads them", "- src/app.py: it stays"],
        ["Do not touch:", "- src/user.py", "**Note:** CI, too", "- src/app.py: no"],
        ["- Do not touch:", "  - src/user.py", "NOTE: CI, too", "  - src/app.py: no"],
        ["Do **not** touch `src/app.py`"],
        ["- Do not edit:", "  - Do **not** touch: `src/user.py`", "  - src/app.py"],
        ["## Do not touch", "### Files **not** to edit", "### Rest", "- src/app.py"],
        ["- **Do not touch**", "  - src/app.py: CI reads it"],
        ["Do not touch", "------------", "", "- src/app.py: CI reads it"],
        ["## Files NOT to modify", "New files: none", "", "- src/app.py: CI reads it"],
        ["- `src/user.py`, `src/app.py` (read only)"],
        ["1. **src/app.py** \u2014 *unchanged*"],
        ["| `src/app.py` | do not edit |"],
        ["Files NOT to modify:", "- src/user.py", "# readers", "- src/app.py: no"],
        ["Files NOT to modify:", "- New files of the build stay", "- src/app.py: no"],
        ["- **Files NOT to modify**: `src/user.py`", "src/app.py"],
        ["**Files NOT to modify:** `src/user.py`", "", "`src/app.py` takes a name"],
        ["`src/app.py` is not changed by hand, the generator writes it"],
        ["- `src/app.py` keeps its name: do not touch `src/user.py`"],
        ["- src/app.py: do not touch the public API"],
        ["- `src/app.py` (read only the first part, then change it)"],
        ["- `src/app.py`: API unchanged"],
        ["- `src/app.py` (do not touch `src/user.py`)"],
        ["- `src/user.py` (read only), `src/app.py`"],
        ["Do not touch:", "- src/user.py", "", "- **Files:** `src/app.py`"],
        ["- The tests do not touch the disk: `src/app.py`"],
        ["- Never edit the generated file by hand; change `src/app.py`"],
        ["Do not modify existing assertions: add new ones", "- src/app.py"],
        ["Do not modify anything but `src/app.py`"],
        ["Files NOT to modify: any file but the one `src/app.py`"],
        ["- **Files NOT to modify**: everything outside `src/app.py`"],
        ["Do not edit.", "- src/app.py"],
        ["- src/user.py (do not change its API), src/app.py"],
        ["- The new walk must not change `src/app.py` for its callers"],
        ["1. Read the page", "2. Do not touch", "3. src/app.py"],
        ["Must not change the output of the reader", "- src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "", "src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "", "1. src/app.py: a name"],
        ["Files NOT to modify:", "- src/user.py", "", "- [ ] src/app.py: a name"],
        ["Files NOT to modify:", "src/user.py", "", "src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "", "Two steps.", "", "- src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "**Readers:**", "- src/app.py: no"],
        ["Files NOT to modify:", "", "Shared with CI:", "- src/app.py: no"],
        [
            "**Files NOT to modify:**",
            "- `src/user.py`",
            "",
            "**Notes:**",
            "- `src/app.py` gets the flag",
        ],
        [
            "**Files NOT to modify:**",
            "- `src/user.py`",
            "",
            "**Why:** `src/app.py` reads it",
        ],
        ["- `src/app.py`: unchanged, except the import line"],
        [
            "| File | API | Change |",
            "|---|---|---|",
            "| `src/app.py` | unchanged | add the flag |",
        ],
        ["- `src/app.py`: do not change", "  the signature, add a flag"],
        ["Make `src/app.py` read-only."],
        ["`src/app.py:12-40` unchanged, a new helper below it"],
        ["**Files NOT to modify:** shared with CI", "", "1. src/app.py: CI reads it"],
        ["Files NOT to modify:", "- src/user.py", "# Tests", "- src/app.py"],
        ["**Files NOT to modify:**", "", "**Approach:** the flag", "- src/app.py"],
        ["## Files NOT to modify", "- New files: \u2014", "1. src/app.py"],
        ["Do not touch!", "", "1. src/app.py"],
        ["Do not touch: `src/user.py`; `src/app.py` gets the flag"],
        ["Do not touch: src/user.py; src/app.py: add the flag"],
        ["Do not touch: `src/app.py`'s public API"],
        ["Do not touch:", "- src/user.py", "", "- `src/app.py` gets the flag"],
        ["## Out of scope", "", "1. src/app.py"],
        ["Leave alone:", "1. src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "  - src/app.py reads it"],
        ["Files NOT to modify:", "- src/user.py, which `src/app.py` reads"],
        ["Files NOT to modify:", "- all of src/ except `src/app.py`"],
        ["  Files NOT to modify:", "- src/app.py"],
        ["- Do not touch:", "  - src/user.py", "CI reads them:", "  1. src/app.py"],
        ["Files NOT to modify:", "- src/app.py, except its docstring"],
        ["## Files NOT to modify: the shared ones", "- src/app.py"],
        ["Files NOT to modify, except in the tests:", "- src/app.py"],
        ["- **Do not touch:**", "  - **Reader:** `src/app.py`"],
        [
            "Files NOT to modify:",
            "src/user.py",
            "The reader is new.",
            "src/app.py: a name",
        ],
        ["Files NOT to modify:", "- src/user.py", "\t- src/app.py"],
        ["- **Files NOT to modify**", "- src/app.py"],
        ["- **Do not touch**", "", "1. src/user.py", "2. src/app.py: it stays"],
        ["**Existing files NOT to modify:**", "- src/app.py: shared"],
        ["## File NOT to modify", "", "| File |", "|---|", "| src/app.py |"],
        ["- **Files (read-only):**", "- src/app.py"],
        [
            "Do not touch:",
            "- src/user.py",
            "",
            "The rest:",
            "- never edit the page",
            "- src/app.py",
        ],
        ["   Files NOT to modify:", "- src/user.py: CI", "- src/app.py: CI"],
        ["Do not touch:", "- src/user.py", "  - frozen files:", "    - src/app.py"],
        # So is a file behind such a reason, when the list stands below a label that is not clear.
        [
            "## Out of scope",
            "",
            "- src/user.py: shared, the public",
            "  code must stay unchanged",
            "- src/app.py",
        ],
        [
            "**Existing files NOT to modify:**",
            "- src/user.py: we only call it, it stays",
            "  unchanged.",
            "- src/app.py",
        ],
        # A second label that is not clear, and a comment, end a list that has items.
        [
            "- **Files NOT to modify:**",
            "  - src/user.py",
            "- **Reference files (read-only):**",
            "  - src/app.py",
        ],
        [
            "**Files NOT to modify:**",
            "- src/user.py",
            "",
            "**Files (read-only):**",
            "- src/app.py",
        ],
        ["**Files for reference only:**", "- src/app.py"],
        [
            "Do not touch:",
            "- src/user.py",
            "",
            "Existing files NOT to modify:",
            "- src/app.py",
        ],
        ["Do not touch:", "- src/user.py", "", "<!-- The work -->", "- src/app.py"],
        ["Do not touch:", "- src/user.py", "", "<!-- -->", "", "- src/app.py"],
    ],
)
def test_words_that_may_forbid_a_changed_file_decide_nothing_and_are_told(
    tmp_path: Path, lines: list[str]
) -> None:
    """A remark, a sentence, words where the paths should stand, a line behind the list: such a file is
    the plan's work or a forbidden one, and only a person can tell. Read as forbidden, honest plans were
    stopped; read as work without a word, a forbidden change passed unseen."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    assert run.result.returncode == 0, run.lines
    assert "src/app.py" in _listed(run), run.lines
    number = _line_of(lines)
    told = f'{_TOLD}src/app.py (line {number} "{lines[number - 1].strip()[:60]}")'
    assert told in _section(run, 2), run.lines
    assert not [x for x in run.lines if x.startswith(_FORBIDDEN)], run.lines


@pytest.mark.parametrize(
    "settled",
    [
        ["- src/app.py", "", "Files NOT to modify:", "- src/user.py", "", "src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "", "## Work", "src/app.py"],
        ["Files NOT to modify:", "- src/user.py", "", "Changes:", "src/app.py"],
        ["- src/app.py", "- `src/app.py` keeps its name, do not change it"],
    ],
)
def test_a_heading_a_field_or_a_line_that_plans_the_file_leaves_nothing_to_tell(
    tmp_path: Path, settled: list[str]
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *settled)))
    assert run.result.returncode == 0, run.lines
    assert not [x for x in run.lines if x.startswith((_FORBIDDEN, _TOLD))], run.lines


@pytest.mark.parametrize(
    "lines",
    [
        ["- `src/user.py`: do **not touch** it, and never edit `src/app.py`"],
        ["Never edit src/app.py: its API stays"],
        ["- `src/user.py` stays, _do not_ edit `src/app.py`"],
        ["- `src/user.py`: a name, and `src/app.py`: do not touch"],
        ["- `src/user.py` as in `src/app.py` (for reference)"],
        ["- Do **not** touch: the public API, and never edit src/app.py"],
        ["| Files NOT to modify |", "|---|", "| the reader `src/app.py` |"],
        ["**Modules NOT to modify:** src/app.py"],
    ],
)
def test_a_path_that_a_sentence_forbids_is_no_work_and_is_told(
    tmp_path: Path, lines: list[str]
) -> None:
    """No line of such a plan is about the changed file, so the run stops."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
    told = f"{_TOLD}src/app.py (line {_line_of(lines)} "
    assert [x for x in run.lines if x.startswith(told)], run.lines


@pytest.mark.parametrize("sign", ["\u2028", "\x0c", "\x0b", "\x85"])
def test_the_number_of_a_plans_line_is_the_one_an_editor_shows(
    tmp_path: Path, sign: str
) -> None:
    """Python ends a line at such a sign too, so each one made the number too high by one."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    lines = [f"Read the page{sign}- src/user.py", "Do not touch:", "- src/app.py"]
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    assert f"{_FORBIDDEN}src/app.py (line 3)" in run.lines, run.lines
    assert "src/user.py" in "".join(run.lines), run.lines


def test_one_note_tells_each_changed_file_with_its_line(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    lines = ["- `src/` (read only)", "", "`src/app.py` is unchanged"]
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    first = 'line 1 "- `src/` (read only)"'
    told = f"{_TOLD}src/app.py ({first}), src/new_feature.py ({first})"
    assert told in _section(run, 2), run.lines


@pytest.mark.parametrize(
    ("line", "other"),
    [
        ("modify `{0}`, not `{1}`", None),
        ("Change `{0}` as `{1}` says", None),
        ("- `{0}`: a walk like the one in `{1}`", None),
        ("| {0} | mirrors {1} |", "| {0} | {1} |"),
        ("| {0} | mirrors `{1}` |", None),
        ("- `{0}` (files NOT to modify: `{1}`)", None),
        ("- `src/gone.py` in `{0}`, as in `{1}`", "- `{0}`"),
        ("- `newpkg/mod.py`, a copy of `{1}`", "- `{0}`"),
    ],
)
def test_a_path_that_a_line_only_mentions_is_no_sign_of_the_plans_work(
    tmp_path: Path, line: str, other: str | None
) -> None:
    """The run passed when only the file that a line mentions had changed, by another session perhaps."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    lines = [line, *([other] if other else [])]
    plan = _plan_file(tmp_path, *(x.format("src/user.py", "src/app.py") for x in lines))
    run = _run(repo, "--plan", str(plan))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
    if "`{1}`" in line or other == "| {0} | {1} |":
        assert _listed(run) == {"src/app.py"}, run.lines
        assert "but what its lines only mention" in _not_checked(run)[0], run.lines
        assert "put the one a line is about first in it" in _not_checked(run)[0]
    plan = _plan_file(tmp_path, *(x.format("src/app.py", "src/user.py") for x in lines))
    run = _run(repo, "--plan", str(plan))
    assert run.result.returncode == 0, run.lines


@pytest.mark.parametrize(
    ("lines", "code"),
    [
        (["| src/gone.py | mirrors `src/user.py` |"], 2),
        (["- `os.path` in `src/app.py`", "- src/user.py"], 0),
    ],
)
def test_a_name_that_is_no_file_of_the_line_decides_nothing(
    tmp_path: Path, lines: list[str], code: int
) -> None:
    """A file still to come excuses no tracked one in the row's first backticks, which alone were read
    before, and `os.path` does not stand for the file behind it."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    assert run.result.returncode == code, run.lines


def test_a_forbidden_file_in_a_planned_folder_is_named(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    text = "- **Files NOT to modify**: `src/app.py`"
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "- src/", text)))
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == set(_BOTH), run.lines
    assert _FORBIDDEN + "src/app.py (line 2)" in run.lines, run.lines


@pytest.mark.parametrize(
    "item",
    [
        *("- {0}", "- `{0}`", "* {0}", "- **{0}**", "- {0} (shared)", "- {0} - shared"),
        *("- {0}: shared", "- {0}, shared", "- {0}; shared", "- {0}.", "- {0}:12-40"),
        *("1. {0}", "1. {0}: shared", "2) {0}", "- [ ] {0}", "- [x] {0}: shared"),
    ],
)
@pytest.mark.parametrize("label", ["Files NOT to modify:", "- **Do not touch:**"])
def test_a_blank_line_between_two_items_ends_no_list_of_files_not_to_modify(
    tmp_path: Path, label: str, item: str
) -> None:
    """Markdown shows such items as one list. The file behind the blank line counted as the plan's work,
    and no line named it."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    lines = [item.format("src/user.py"), "", item.format("src/app.py")]
    plan = _plan_file(tmp_path, "- src/user.py", "", label, *lines)
    run = _run(repo, "--plan", str(plan))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
    assert _FORBIDDEN + "src/app.py (line 6)" in _section(run, 2), run.lines


def test_a_run_of_wide_spaces_behind_a_sign_is_read_at_once(tmp_path: Path) -> None:
    """No-break spaces pasted from a page: taken for signs as well, each one doubled the time."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    line = "\u26d4" + "\u00a0" * 60 + "src/user.py stays"
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "- src/app.py", line)))
    assert (run.result.returncode, _listed(run)) == (0, {"src/app.py"}), run.lines


def test_a_changed_submodule_that_the_plan_says_not_to_modify_is_named(
    tmp_path: Path,
) -> None:
    """Git tells its change as one path, which no section can read."""
    root = _base_repo(tmp_path / "workspace")
    lib = _base_repo(tmp_path / "lib")
    _git(root, "-c", "protocol.file.allow=always", "submodule", "add", str(lib), "sub")
    _git(root, "commit", "-q", "-m", "submodule")
    plan = str(_plan_file(tmp_path, "- src/app.py", "", "Do not touch:", "- sub"))
    _do_task(root)
    clean = _run(root, "--plan", plan)
    assert not [line for line in clean.lines if line.startswith(_FORBIDDEN)]
    _write(root / "sub" / "src" / "app.py", "x = 1\n")
    run = _run(root, "--plan", plan)
    assert _FORBIDDEN + "sub (line 4)" in _section(run, 2), run.lines


def test_a_file_that_the_plan_says_not_to_modify_excuses_no_empty_plan(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    for lines in (
        ["Files NOT to modify: src/to_come.py"],
        ["- src/to_come.py", "- **Files NOT to modify**: `src/user.py`"],
    ):
        run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
        assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines
        assert not [line for line in run.lines if line.startswith(_FORBIDDEN)]


@pytest.mark.parametrize(
    "line",
    [
        "- **Files to modify:** the reader `src/app.py`, new `src/new_feature.py`",
        "- `src/app.py`, and (T3) `src/new_feature.py`",
        "Move the helper from `src/app.py` to `src/new_feature.py`, see `gone.py`",
        "| `src/app.py` + `src/new_feature.py` | - |",
    ],
)
def test_each_path_in_backticks_that_is_there_is_read(
    tmp_path: Path, line: str
) -> None:
    """Only the first one was, and nothing said that the changed file behind it was not reviewed."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, line)))
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == set(_BOTH), run.lines
    assert "in plan, not changed (0): none" in run.lines, run.lines


@_needs_links
def test_a_plan_path_behind_links_that_lead_to_each_other_is_not_checked(
    tmp_path: Path,
) -> None:
    """Following them ended the run in a traceback on Python 3.11 and 3.12."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    (repo / "one").symlink_to("two")
    (repo / "two").symlink_to("one")
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "- one/a.py", "- src/app.py")))
    told = _not_checked(run)
    assert run.result.returncode == 2, (run.lines, run.result.stderr)
    assert len(told) == 1 and "links that lead to each other" in told[0], told
    assert told[0].endswith(": one/a.py"), told


def test_a_plan_path_in_another_unicode_form_than_gits_is_told(tmp_path: Path) -> None:
    """The two forms look the same, so the line says what differs."""
    repo = _base_repo(tmp_path / "repo")
    composed, decomposed = "src/caf\u00e9.py", "src/cafe\u0301.py"
    _write(repo / composed, "def milk():\n    return 1\n")
    if not (repo / decomposed).exists():
        pytest.skip("this disk tells the two Unicode forms of a name apart")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a name with an accent")
    assert composed in _git(repo, "-c", "core.quotePath=false", "ls-files")
    _do_task(repo)
    plan = str(_plan_file(tmp_path, decomposed, "src/app.py"))
    way_out = f" write `{composed}`, not `{decomposed}` (another Unicode form)"
    unchanged = _run(repo, "--plan", plan)
    assert unchanged.result.returncode == 0, unchanged.lines
    assert [
        x for x in unchanged.lines if x.startswith("NOTE: ") and x.endswith(way_out)
    ]
    _write(repo / composed, "def milk():\n    return 2\n")
    changed = _run(repo, "--plan", plan)
    told = _not_checked(changed)
    assert changed.result.returncode == 2 and len(told) == 1, changed.lines
    assert told[0].endswith(way_out), told


@pytest.mark.parametrize("name", ["Foo.bar", "os.path", "Next.js", "release/1.2.x"])
def test_a_name_that_only_looks_like_a_path_does_not_hide_the_one_behind_it(
    tmp_path: Path, name: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    line = f"- Rename `{name}` in `src/app.py`"
    run = _run(repo, "--plan", str(_plan_file(tmp_path, line)))
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == {"src/app.py"}, run.lines
    assert f"in plan, not changed (1): {name}" in run.lines, run.lines


def test_a_name_that_git_has_is_a_path_whatever_it_looks_like(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _write(repo / "runner", "#!/bin/sh\n")
    for line in ("- `alpha` moves to `runner`", "- src/user.py, runner"):
        run = _run(repo, "--plan", str(_plan_file(tmp_path, line)))
        assert (run.result.returncode, _listed(run)) == (0, {"runner"}), run.lines


def test_a_plan_line_that_names_the_folder_above_stops_no_other_line(
    tmp_path: Path,
) -> None:
    """Cut like the end of a sentence, `..` became an empty path, which git refuses."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(
        repo, "--plan", str(_plan_file(tmp_path, "src/app.py", "- `..` is not read"))
    )
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == {"src/app.py"}, run.lines


def test_an_entry_in_gits_own_form_takes_nothing_from_another_line(
    tmp_path: Path,
) -> None:
    """Asked of git in one call, `:!ignored.txt` took the git-ignored file of the next line away."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(
        repo,
        "--plan",
        str(_plan_file(tmp_path, ":!ignored.txt", "ignored.txt", "src/")),
    )
    assert _listed(run) == {*_BOTH, "ignored.txt"}, run.lines
    assert run.result.returncode == 0, run.lines
    # `:!nodir` names every tracked file but those of one folder, whatever stands beside it.
    run = _run(repo, "--plan", str(_plan_file(tmp_path, ":!nodir", ":(top)nodir")))
    assert (run.result.returncode, _covers_none(run)) == (2, True), run.lines


def test_the_plan_lines_that_name_no_path_are_told_in_one_bounded_line(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    prose = [f"Sentence {n} {'of the plan ' * 40}" for n in range(1, 31)]
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "src/app.py", *prose)))
    told = [x for x in run.lines if "Sentence" in x]
    assert len(told) == 1 and len(told[0]) < 600, told
    assert told[0].startswith("plan: 30 line(s) name no path"), told
    assert '2 "Sentence 1 ' in told[0] and "25 more" in told[0], told
    assert run.result.returncode == 0, run.lines
    # A plan with a heading for each file: the lines that hold the paths are the ones not counted.
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "### `src/app.py`", "- add x")))
    told = [x for x in run.lines if x.startswith("plan: 1 line(s) name no path")]
    assert run.result.returncode == 2 and len(told) == 1, run.lines
    assert "a line that begins with # is neither read nor counted" in told[0], told


@pytest.mark.parametrize(
    ("entry", "git_has"),
    [
        ("Src/App.py", "src/app.py"),
        ("SRC/", "src/"),
        ("Src/App.py/", "src/app.py"),
        ("Src/*.py", "src/*.py"),
        ("Docs/Guide.md", "docs/guide.md"),
        ("Ignored.txt", "ignored.txt"),
        pytest.param("linked/app.py", "src/app.py", marks=_needs_links),
        pytest.param("linked/*.py", "src/*.py", marks=_needs_links),
    ],
)
@pytest.mark.parametrize("beside", [(), ("src/new_feature.py",)])
def test_a_plan_path_in_another_spelling_than_gits_is_not_checked(
    tmp_path: Path, entry: str, git_has: str, beside: tuple[str, ...]
) -> None:
    """The disk opens the file and git lists nothing under that name, so the change in it was read as
    no change, and the run passed. `docs/guide.md` is deleted here: git alone still has it."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    (repo / "docs" / "guide.md").unlink()
    if entry.startswith("linked/"):
        (repo / "linked").symlink_to("src")
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    for typed in (entry, f"{top}/{entry}"):
        run = _run(repo, "--plan", str(_plan_file(tmp_path, typed, *beside)))
        told = [line for line in _not_checked(run) if "another spelling" in line]
        if not entry.startswith("linked/") and not (repo / "SRC").exists():
            assert not told, "a disk that tells letter case apart has nothing there"
            continue
        assert len(told) == 1 and told[0].endswith(
            f" write `{git_has}`, not `{entry}`"
        ), run.lines
        assert run.result.returncode == 2, run.lines
        assert "in plan, not changed (0): none" in run.lines, run.lines


@pytest.mark.parametrize(
    ("entry", "git_has"),
    [
        ("Src/User.py", "src/user.py"),
        ("DOCS/", "docs/"),
        ("Docs/*.md", "docs/*.md"),
        pytest.param("linked/user.py", "src/user.py", marks=_needs_links),
    ],
)
def test_another_spelling_of_an_unchanged_path_is_a_note_and_stops_nothing(
    tmp_path: Path, entry: str, git_has: str
) -> None:
    """Nothing of the plan's work was missed there, and a disk that tells letter case apart passes
    the same plan."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    if entry.startswith("linked/"):
        (repo / "linked").symlink_to("src")
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    for typed, beside, code in (
        (entry, (), 0),
        (f"{top}/{entry}", (), 2),  # an absolute path alone may be a mistyped one
        (f"{top}/{entry}", ("src/app.py",), 0),
    ):
        run = _run(repo, "--plan", str(_plan_file(tmp_path, typed, *beside)))
        assert (run.result.returncode, _covers_none(run)) == (code, code == 2), (
            run.lines
        )
        assert f"in plan, not changed (1): {entry}" in run.lines, run.lines
        told = [line for line in run.lines if "another spelling" in line]
        if not entry.startswith("linked/") and not (repo / "SRC").exists():
            assert not told, "a disk that tells letter case apart has nothing there"
            continue
        assert len(told) == 1 and told[0].startswith("NOTE: plan: 1 path(s)"), run.lines
        assert told[0].endswith(f" write `{git_has}`, not `{entry}`"), run.lines


def test_the_spelling_told_for_a_folder_is_read_where_the_folder_stood(
    tmp_path: Path,
) -> None:
    """Told without its slash, a folder behind the first path of a line was read as no path, and the
    change in it passed unseen."""
    repo = _base_repo(tmp_path / "repo")
    if not (repo / "DOCS").exists():
        pytest.skip("this disk tells letter case apart, so nothing is there")
    _do_task(repo)
    _write(repo / "docs" / "guide.md", "# Guide\n\nCall gamma first.\n")
    line = "- `src/app.py`, `DOCS/`"
    run = _run(repo, "--plan", str(_plan_file(tmp_path, line)))
    told = _not_checked(run)
    assert run.result.returncode == 2 and len(told) == 1, run.lines
    write = told[0].rpartition(" write `")[2].partition("`")[0]
    run = _run(repo, "--plan", str(_plan_file(tmp_path, line.replace("DOCS/", write))))
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == {"src/app.py", "docs/guide.md"}, run.lines


@_needs_links
def test_a_plan_path_that_a_link_leads_out_of_the_repository_says_what_to_do(
    tmp_path: Path,
) -> None:
    """Git lists nothing there. Each of the two ways out that the line prints ends in an answer."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    there = _base_repo(tmp_path / "specs repo")
    _write(there / "docs" / "guide.md", "another guide\n")
    (repo / "specs").symlink_to(there / "docs")
    alone = _run(repo, "--plan", str(_plan_file(tmp_path, "- specs/guide.md")))
    told = [
        x for x in alone.lines if "run this script in that repository, or take" in x
    ]
    assert alone.result.returncode == 2, alone.lines
    assert told == _not_checked(alone) and told[0].endswith(": specs/guide.md")
    beside = _run(
        repo, "--plan", str(_plan_file(tmp_path, "- specs/guide.md", "- src/app.py"))
    )
    assert beside.result.returncode == 0, beside.lines
    assert [
        x.removeprefix("NOTE: ") for x in beside.lines if "that repository" in x
    ] == [x.removeprefix("NOT CHECKED: ") for x in told]
    in_it = _run(there, "--plan", str(_plan_file(tmp_path, "- docs/guide.md")))
    without = _run(repo, "--plan", str(_plan_file(tmp_path, "- src/app.py")))
    assert in_it.result.returncode == without.result.returncode == 0, in_it.lines


def test_another_spelling_of_a_path_that_the_plan_names_right_too_is_a_note(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    run = _run(repo, "--plan", str(_plan_file(tmp_path, "Src/App.py", "src/app.py")))
    assert run.result.returncode == 0, run.lines
    assert _listed(run) == {"src/app.py"}, run.lines
    if (repo / "SRC").exists():
        assert "in plan, not changed (0): none" in run.lines, run.lines
        assert any(
            line.endswith(" write `src/app.py`, not `Src/App.py`") for line in run.lines
        )


@pytest.mark.parametrize(
    "entry",
    [
        "src/later.py",
        "src/*_feature.py",
        "SRC/LATER.PY",
        "an empty folder/",
        ".git/config",
        "local/Notes.md",
        pytest.param("linked", marks=_needs_links),
        pytest.param("linked/later.py", marks=_needs_links),
        pytest.param("local/linked", marks=_needs_links),
    ],
)
def test_a_plan_path_that_the_disk_spells_so_or_does_not_have_is_no_other_spelling(
    tmp_path: Path, entry: str
) -> None:
    """The near miss: a file to come, one that git lists nowhere, and a link itself."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    (repo / "an empty folder").mkdir()
    _write(repo / ".git" / "info" / "exclude", "local/\n")
    _write(repo / "local" / "Notes.md", "a note\n")
    if "linked" in entry:
        (repo / "linked").symlink_to("src")
        (repo / "local" / "linked").symlink_to("Notes.md")
    run = _run(
        repo, "--plan", str(_plan_file(tmp_path, f"- `{entry}`", "docs/", "gone.py"))
    )
    assert not [line for line in _not_checked(run) if "another spelling" in line], (
        run.lines
    )


def test_a_changed_code_file_with_a_space_in_its_path_has_its_names_derived(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "my mod.py", "def omega():\n    return 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a module whose path has a space")
    _write(
        repo / "src" / "my mod.py",
        "def omega():\n    return 2\n\n\ndef sigma():\n    return 3\n",
    )
    run = _run(repo)
    assert any(line.startswith("sigma (added): ") for line in _section(run, 3)), (
        _section(run, 3)
    )


# Signatures split one parameter per line, as a formatter writes them once they grow long, so a
# parameter added or removed there changes no definition line.
_WIDE = (
    "def wide(\n    first,\n    second,\n):\n    return first + second\n\n\n"
    "class Holder:\n    def method(\n        self,\n        value,\n    ):\n        return value\n"
)
_SERVICE = "export function handle(\n  req: string,\n): string {\n  return req;\n}\n"
_SERVER = "package srv\n\nfunc (s *Server) Handle(\n\tctx string,\n) error {\n\treturn nil\n}\n"
# A body under a multi-line signature, holding a call that spans lines, and a function the change
# removes whole, while it adds another whole: every line of those two signatures changes.
_CALLS = (
    "def outer(\n    first,\n):\n    return build(\n        first,\n        1,\n    )\n\n\n"
    "def gone(\n    first,\n):\n    return first\n"
)
_FRESH = "def fresh(\n    left,\n    right,\n) -> int:\n    return left + right\n"


def test_a_parameter_changed_on_a_continuation_line_changes_that_signature(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "wide.py", _WIDE)
    _write(repo / "src" / "svc.ts", _SERVICE)
    _write(repo / "src" / "srv.go", _SERVER)
    _write(
        repo / "lib" / "use_wide.py", "from wide import wide\n\nVALUE = wide(1, 2)\n"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "multi-line signatures")
    # The control beside the plants: alpha's parameter is added on its definition line.
    _write(
        repo / "src" / "app.py",
        "def alpha(x, y):\n    return x\n\n\ndef beta():\n    return 1\n",
    )
    wide = _WIDE.replace("    second,\n", "    second,\n    third=None,\n")
    _write(
        repo / "src" / "wide.py",
        wide.replace("        value,\n", "        value,\n        extra=None,\n"),
    )
    _write(
        repo / "src" / "svc.ts",
        _SERVICE.replace("  req: string,\n", "  req: string,\n  opts?: object,\n"),
    )
    _write(
        repo / "src" / "srv.go",
        _SERVER.replace("\tctx string,\n", "\tctx string,\n\treq string,\n"),
    )
    diff = _git(
        repo, "diff", "-U0", "HEAD", "--", "src/wide.py", "src/svc.ts", "src/srv.go"
    )
    assert not any(
        line[1:].lstrip().startswith(("def ", "export function ", "func "))
        for line in diff.splitlines()
        if line[:1] in ("+", "-") and not line.startswith(("+++", "---"))
    ), "control: no definition line changed in the three plants, or this proves nothing"
    lines = _section(_run(repo), 3)
    for name in ("alpha", "wide", "method", "handle", "Handle"):
        assert any(
            line.startswith(f"{name} (signature changed): ") for line in lines
        ), (
            name,
            lines,
        )
    assert any(
        re.fullmatch(r"\s+UNKNOWN\s+lib/use_wide\.py\s+2 hit\(s\)", x) for x in lines
    ), "a signature changed on a continuation line lists its readers"


def test_a_body_call_and_a_whole_new_or_removed_function_change_no_signature(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "calls.py", _CALLS)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a call that spans lines")
    kept = _CALLS.replace("        1,\n", "        1,\n        2,\n")
    _write(
        repo / "src" / "calls.py", kept.split("\n\n\ndef gone(")[0] + "\n\n\n" + _FRESH
    )
    lines = _section(_run(repo), 3)
    assert any(
        line.startswith("symbols: 2 derived from definition lines") for line in lines
    ), lines
    assert any(line.startswith("fresh (added): ") for line in lines), lines
    assert any(line.startswith("gone (removed): ") for line in lines), lines
    assert not any(line.startswith("outer ") for line in lines), lines


# Names that no changed definition line holds. The docstring's left edge reads like a definition, one
# value holds an invalid escape and a stray triple quote, and `plain`'s body has a left-edge string line
# and comment. Changed too, and never named: an item, a local value, a function inside `outer`, and
# under `last` a blank line and the last statement.
_INSIDE = (
    '"""Says when a\nclass can fire.\n"""\n\n'
    "LIMIT = 5\nOLD_NAME = 1\nFIRST, SECOND = 1, 2\nLEFT = RIGHT = 3\n"
    "TABLE = {\n    'a': 1,\n}\nQUOTE = '\\d\"\"\"'\nHELD['k'] = 1\nLATE: int = 7\n\n\n"
    "class Shape:\n    def __init__(self):\n        self.side = 1\n\n"
    "    def area(self, w):\n        return w * 2\n\n\n"
    "@wrap(1)\ndef wrapped():\n    return 0.5\n\n\n"
    'def plain(a):\n    text = """\nleft edge\n"""\n# a note\n    return text + a\n\n\n'
    "def outer():\n    def nested():\n        return 4\n\n    return nested\n\n\n"
    "def hush():\n    value = 8\n    return value\n\n\ndef last():\n    return 0\n\n\nprint(last(), 1)\n"
)
_INSIDE_EDITS = (
    ("LIMIT = 5", "LIMIT = 6"),
    ("OLD_NAME = 1\n", ""),
    ("= 1, 2", "= 1, 3"),
    ("= 3\nTABLE", "= 4\nTABLE"),
    ("'a': 1", "'a': 2"),
    ("int = 7", "int = 8"),
    ("self.side = 1", "self.side = 2"),
    ("w * 2", "w * 3"),
    ("wrap(1)", "wrap(2)"),
    ("text + a", "a + text"),
    ("return 4", "return 5"),
    ("value = 8", "value = 9"),
    ("HELD['k'] = 1", "HELD['k'] = 2"),
    ("return 0\n", "return 0\n\n"),
    ("last(), 1", "last(), 2"),
)
_INSIDE_NAMES = sorted(
    ("LIMIT", "OLD_NAME", "FIRST", "SECOND", "LEFT", "RIGHT", "TABLE", "LATE")
    + ("Shape", "area", "wrapped", "plain", "outer")
)
_LABEL = " (body or value changed): "


def _edited(text: str, edits: tuple[tuple[str, str], ...]) -> str:
    for before, after in edits:
        assert text.count(before) == 1, before
        text = text.replace(before, after)
    return text


def _inside_repo(repo: Path, readers: int = 1) -> Path:
    """The edits above made to a committed module; `readers` files hold every name but `hush`."""
    _base_repo(repo)
    _write(repo / "src" / "inside.py", _INSIDE)
    for n in range(readers):
        _write(repo / "lib" / f"reader_{n}.py", "\n".join([*_INSIDE_NAMES, "nested"]))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a module and its readers")
    _write(
        repo / "src" / "inside.py",
        _edited(_INSIDE, _INSIDE_EDITS) + "\n\nNEW_NAME = 1\n",
    )
    return repo


def test_changed_values_and_bodies_are_named_with_their_readers(tmp_path: Path) -> None:
    repo = _inside_repo(tmp_path / "repo")
    changed = [x for x in _git(repo, "diff", "-U0").splitlines() if x[:1] in "+-"]
    assert not any(x[1:].lstrip().startswith(("def ", "class ")) for x in changed), (
        "control: no definition line changed, or this proves nothing"
    )
    run = _run(repo)
    lines = _section(run, 3)
    assert [x.split(" ")[0] for x in lines if _LABEL in x] == _INSIDE_NAMES, lines
    readers = lines.count("  UNKNOWN\tlib/reader_0.py\t1 hit(s)")
    assert readers == len(_INSIDE_NAMES), lines
    also = next(x for x in lines if x.startswith("also changed: "))
    assert also.startswith(f"also changed: {len(_INSIDE_NAMES) + 1} name(s) "), also
    assert also.endswith("no reader outside the changed set: 1 (hush)"), (
        "a name with no reader outside the change takes no line of its own"
    )
    assert not any("does not parse" in x for x in lines), lines
    assert (run.result.returncode, run.result.stderr) == (0, "")


# Read by indentation: two languages, and Python that the running version does not parse. Below `still`
# the script file gains a blank line and changes a statement, and neither is in `still`.
_OTHER_BASE = {
    "web/load.ts": "export const MAX: number = 5;\nexport function load() {\n"
    "  function nested() {\n    return 1;\n  }\n  return nested;\n}\n"
    "function still() {\n  return 9;\n}\ndescribe(() => {\n  run(1);\n});\n",
    "pkg/srv.go": "package srv\n\nvar First, Second = 1, 2\n\n"
    "func (s *Server) Handle(\n\tctx string,\n) error {\n\treturn nil\n}\n",
    "src/shout.py": "def shout(\n    words,\n):\n    print words\n\n\n"
    "class Loud:\n    def cry(self):\n        print 7\n",
}
_OTHER_EDITS = {
    "web/load.ts": (
        ("= 5", "= 6"),
        ("return 1", "return 2"),
        ("9;\n}\n", "9;\n}\n\n"),
        ("run(1)", "run(2)"),
    ),
    "pkg/srv.go": (("= 1, 2", "= 1, 3"), ("nil", "err")),
    "src/shout.py": (("print words", "print words, 1"), ("print 7", "print 8")),
}


def test_other_languages_and_unparsed_python_are_read_by_indentation(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    names = ["First", "Handle", "Loud", "MAX", "Second", "cry", "load", "shout"]
    for path, text in _OTHER_BASE.items():
        _write(repo / path, text)
    _write(repo / "lib" / "reader.rb", "\n".join([*names, "still", "nested"]))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "other languages")
    for path, edits in _OTHER_EDITS.items():
        _write(repo / path, _edited(_OTHER_BASE[path], edits))
    lines = _section(_run(repo), 3)
    assert [x.split(" ")[0] for x in lines if _LABEL in x] == names, lines
    assert [x for x in lines if "does not parse" in x] == [
        f"NOTE: src/shout.py ({version} version) does not parse, so it is read by indentation"
        for version in ("base", "changed")
    ], "the reader is named only for a Python file that did not parse"


# Names whose first letter is outside ASCII: a signature changed on the definition's own line and on a
# line below it, a value and a body. `2026` and Arabic digits after a keyword are no name.
_LETTERS_BASE = {
    "src/words.py": '"""\n(old)\n"""\n\n\ndef über(x):\n    return x\n',
    "web/words.ts": "export const ÄRMEL: number = 5;\nexport class Домик {\n  size = 1;\n}\n"
    "function élan(a) {\n  return 1;\n}\n",
    "pkg/words.go": "package words\n\nvar Ölung, Ñandú = 1, 2\n\n"
    "func (s *Server) Überlauf(\n\tctx string,\n) error {\n\treturn nil\n}\n",
    "lib/words.rs": "pub fn 計算する(a: u8) {}\n",
}
_LETTERS_EDITS = {
    "src/words.py": (
        ("(old)", "type 2026 text\nclass ٢٠٢٦ text"),
        ("über(x)", "über(x, y)"),
    ),
    "web/words.ts": (("= 5", "= 6"), ("size = 1", "size = 2"), ("(a)", "(a, b)")),
    "pkg/words.go": (("= 1, 2", "= 1, 3"), ("\tctx string,\n", "\tctx, req string,\n")),
    "lib/words.rs": (("a: u8", "a: u16"),),
}


def test_a_name_that_starts_with_a_letter_outside_ascii_is_named_with_its_readers(
    tmp_path: Path,
) -> None:
    signatures = ["Überlauf", "élan", "über", "計算する"]
    inside = ["ÄRMEL", "Ñandú", "Ölung", "Домик"]
    repo = _base_repo(tmp_path / "repo")
    for path, text in _LETTERS_BASE.items():
        _write(repo / path, text)
    _write(repo / "lib" / "reader.rb", "\n".join([*signatures, *inside]))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "words")
    for path, edits in _LETTERS_EDITS.items():
        _write(repo / path, _edited(_LETTERS_BASE[path], edits))
    lines = _section(_run(repo), 3)
    changed = [x.split(" ")[0] for x in lines if " (signature changed): " in x]
    assert changed == signatures, lines
    assert [x.split(" ")[0] for x in lines if _LABEL in x] == inside, lines
    readers = lines.count("  UNKNOWN\tlib/reader.rb\t1 hit(s)")
    assert readers == len(signatures) + len(inside), lines
    assert any(x.startswith("symbols: 4 derived from definition lines") for x in lines)


@pytest.mark.parametrize("name", ["$fetch", "cup$"])
def test_a_name_with_a_dollar_sign_lists_its_readers(tmp_path: Path, name: str) -> None:
    """Such a name is searched as it is written: `$` at the front stands for no end of a line, and one
    at the end is a part of the name, though no letter."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "web" / "api.ts", f"export function {name}(url) {{\n}}\n")
    _write(repo / "web" / "page.ts", f'const cups = {name}("/cups");\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a caller")
    _write(repo / "web" / "api.ts", f"export function {name}(url, options) {{\n}}\n")
    lines = _section(_run(repo), 3)
    assert any(x.startswith(f"{name} (signature changed): ") for x in lines), lines
    assert "  UNKNOWN\tweb/page.ts\t1 hit(s)" in lines, lines


def test_each_of_many_removed_names_lists_its_reader(tmp_path: Path) -> None:
    """The names are searched a part at a time, and none may be lost where one part ends, nor behind
    the first parts. There is one name fewer than a run takes, so the last part is not a full one."""
    source = _SCRIPT.read_text(encoding="utf-8")
    (most,) = re.findall(r'"--max-symbols", type=int, default=(\d+)', source)
    (part,) = re.findall(r"^_NAMES_A_SEARCH = (\d+)$", source, re.MULTILINE)
    names = [f"pour_{n:03}" for n in range(int(most) - 1)]
    assert len(names) > 2 * int(part), "control: no two full parts and a rest"
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "cups.py", "".join(f"def {x}(): ...\n" for x in names))
    _write(repo / "lib" / "reader.rb", "\n".join(names))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "many names")
    _write(repo / "src" / "cups.py", "")
    lines = _section(_run(repo), 3)
    found = [
        name.split(" ")[0]
        for name, reader in itertools.pairwise(lines)
        if reader == "  UNKNOWN\tlib/reader.rb\t1 hit(s)"
    ]
    assert found == names, lines


def _read_by_indentation(run: _Run) -> list[str]:
    return [x for x in _section(run, 3) if "so it is read by indentation" in x]


def _body_edit(repo: Path, name: str, head: bytes) -> _Run:
    """A run over a module whose one change is in the body of `far`, below `head`."""
    module = _base_repo(repo) / "src" / name
    body = b"\n\n\n@wrap(1)\ndef far():\n    return 1\n"
    module.write_bytes(head + body)
    _write(repo / "lib" / "reader.py", "far()\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "module")
    module.write_bytes(head + body.replace(b"return 1", b"return 2"))
    return _run(repo)


def test_a_change_below_a_lone_carriage_return_is_named_with_a_note(
    tmp_path: Path,
) -> None:
    """Python ends a line there and git does not, so the two number the lines below it differently.
    The same file with git's line ends is the control, and so is one whose every line has both."""
    lone = _body_edit(tmp_path / "lone", "mod.py", b"# one" + b"\r# more" * 5)
    assert f"far{_LABEL}2 hits in 2 files; 1 outside the changed set" in _section(
        lone, 3
    ), lone.lines
    notes = _read_by_indentation(lone)
    assert len(notes) == 2, "one for each version"
    assert all("src/mod.py" in x and "carriage return" in x for x in notes), notes
    for name, head in (("lf", b"# one\n# two"), ("crlf", b"# one\r\n# two\r\n")):
        control = _body_edit(tmp_path / name, "mod.py", head)
        assert any(x.startswith(f"far{_LABEL}") for x in _section(control, 3)), name
        assert _read_by_indentation(control) == [], name


@pytest.mark.parametrize(
    ("old", "expected"),
    [
        # The whole file is one line to git, which starts with `one`.
        (b"def one():\r    return 1\r\rdef two(a):\r    return 1\r", ["one"]),
        # One stray return, after a comment: git's line starts with no definition.
        (b"def one():\n    return 1\n\n\n# c\rdef two(a):\n    return 1\n", []),
    ],
)
def test_a_definition_after_a_lone_carriage_return_is_told_to_be_left_out(
    tmp_path: Path, old: bytes, expected: list[str]
) -> None:
    """The change is in `two`. `expected` is what the note tells: another name, or none."""
    repo = _base_repo(tmp_path / "repo")
    (repo / "src" / "mac.py").write_bytes(old)
    _write(repo / "lib" / "reader.py", "one()\ntwo(1)\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "module")
    (repo / "src" / "mac.py").write_bytes(old.replace(b"two(a)", b"two(a, b)"))
    lines = _section(_run(repo), 3)
    named = [x.split(" ")[0] for x in lines if x.startswith(("one (", "two ("))]
    assert named == expected, "then the note is out of date"
    told = [x for x in lines if x.startswith("NOTE: src/mac.py (")]
    assert len(told) == 2, told
    for note in told:
        assert "a definition after such a return" in note and "can be missed" in note
        assert note.endswith("put down to another name or to none"), note


def test_a_very_large_python_file_is_read_by_indentation(tmp_path: Path) -> None:
    """Python's parser takes hundreds of bytes of memory for each byte. One comment fills the file,
    so that the control just under the size is quick to parse."""
    for size, count in ((2_000_001, 2), (1_900_000, 0)):
        run = _body_edit(tmp_path / str(size), "big.py", b"#" * size)
        assert any(x.startswith(f"far{_LABEL}") for x in _section(run, 3)), size
        notes = _read_by_indentation(run)
        assert len(notes) == count, (size, notes)
        assert all("src/big.py" in x and " MB, " in x for x in notes), notes


def test_what_a_very_large_python_file_leaves_out_is_told(tmp_path: Path) -> None:
    """Each change here is one the parser names, as it does in the same file under the size. `ÜBER` is
    the control: a plain value, whose first letter is outside ASCII, is read in both."""
    body = (
        b"\n\n@wrap(1)\ndef far():\n    return 1\n\n\n"
        b"def near():\n    a = 1\n# at the left edge\n    return 1\n\n\nTOTAL = 1\n"
        b"TOTAL += [\n    1,\n]\n(LEFT, RIGHT) = (\n    1,\n    2,\n)\n"
        b"HEAD, *REST = 1, 2\nholder.size = SIZE = 1\n"
    ) + "ÜBER = 1\nO\u0308LFARBE = 1\n".encode()
    edits = (
        *(b"@wrap(1)", b"edge\n    return 1", b"    1,\n]", b"    1,\n    2"),
        *(b"*REST = 1", b"SIZE = 1", b"BER = 1", b"FARBE = 1"),
    )
    names = {"far", "near", "TOTAL", "LEFT", "RIGHT", "HEAD", "REST", "SIZE", "ÜBER"}
    names.add(
        "ÖLFARBE"
    )  # the parser puts the letter and its combining mark into one character
    for size, expected in ((2_000_001, {"ÜBER"}), (1_900_000, names)):
        repo = _base_repo(tmp_path / str(size))
        head, new = b"#" * size, body
        (repo / "src" / "big.py").write_bytes(head + body)
        _write(repo / "lib" / "reader.py", "".join(f"{name}\n" for name in names))
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "module")
        for edit in edits:
            assert new.count(edit) == 1, edit
            new = new.replace(edit, edit.replace(b"1", b"3"))
        (repo / "src" / "big.py").write_bytes(head + new)
        lines = _section(_run(repo), 3)
        found = {x.split(" ")[0] for x in lines if _LABEL in x}
        assert found == expected, (size, lines)
        limit = next(x for x in lines if x.startswith("LIMIT of the also changed"))
        told = limit.split(
            "read by indentation (any but Python, and Python with a NOTE "
        )
        assert len(told) == 2, limit
        for kind in (
            "among others",
            "decorator alone changed",
            "`+=`",
            "combining mark",
            "in brackets",
            "beside a starred name or an attribute",
            "left-edge line",
        ):
            assert kind in told[1], (kind, limit)


# Members that no keyword opens, one small file a language. The pattern named one of the five in the first
# file, none in the next two and, in the last, the word `class` of `enum class SteepState`. `label`, a field
# with no modifier, stays unseen, and the LIMIT line says so.
_SHELF_TS = """\
export class KettleShelf {
  private readonly lid: Lid;
  label = "blue";
  fill(cups: number): void {
    if (cups > 3) {
      this.lid.close();
    }
  }
  async pour(): Promise<void> {
    await this.lid.open();
  }
}
export const askForTea: () => void = () => {
  return;
};
"""
_SHELF_CS = """\
internal sealed class KettleShelf
{
    private readonly ILid<Cup> _lid = new Lid<Cup>();
    public string Label { get; private set; }
    public async Task<Dictionary<string, int>> PourAsync(int cups, CancellationToken token)
    {
        const int spare = 1;
        return await _lid.Open(cups + spare, token);
    }
}
public record TeaOrder(string Leaf, int Cups);
"""
_SHELF_JAVA = """\
public record TeaOrder(String leaf, int cups) {
    private static final Map<String, List<Integer>> STEEPING = new HashMap<>();
    public <T extends Leaf> List<T> leavesOf(Class<T> kind) {
        final String name = kind.getName();
        return shelf.find(name);
    }
}
"""
_SHELF_KT = """\
data class TeaOrder(val leaf: String, val cups: Int)
enum class SteepState { DRY, WET }
internal class KettleShelf(private val lid: Lid) {
    override fun pour(cups: Int) {
        val spare = 1
    }
    fun <T : Leaf> List<T>.asLabel(): String = joinToString()
}
"""


def _named(run: _Run) -> dict[str, str]:
    """Each derived name of section 3 with its label."""
    found = (re.match(r"(\S+) \(([^)]+)\): \d+ hits", x) for x in _section(run, 3))
    return {row[1]: row[2] for row in found if row}


@pytest.mark.parametrize(
    ("path", "text", "names"),
    [
        (
            "web/shelf.ts",
            _SHELF_TS,
            {"KettleShelf", "lid", "fill", "pour", "askForTea"},
        ),
        (
            "app/Shelf.cs",
            _SHELF_CS,
            {"KettleShelf", "_lid", "Label", "PourAsync", "TeaOrder"},
        ),
        ("app/TeaOrder.java", _SHELF_JAVA, {"TeaOrder", "STEEPING", "leavesOf"}),
        (
            "app/Shelf.kt",
            _SHELF_KT,
            {"TeaOrder", "SteepState", "KettleShelf", "pour", "asLabel"},
        ),
    ],
    ids=["typescript", "csharp", "java", "kotlin"],
)
def test_members_that_no_keyword_opens_are_named_in_four_languages(
    tmp_path: Path, path: str, text: str, names: set[str]
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / path, text)
    run = _run(repo)
    assert _named(run) == dict.fromkeys(names, "added")
    assert any(
        line.startswith(f"symbols: {len(names)} derived ") for line in _section(run, 3)
    )
    limits = [line for line in _section(run, 3) if line.startswith("LIMIT")]
    assert any("with no modifier" in line for line in limits), limits


# Each further form of a member, one a line, with the name it gives. The types around a name hold arrows,
# commas, brackets and generic arguments of their own.
_FORMS = {
    "web/forms.ts": {
        "  static #poured = 0;": "poured",
        "  readonly leaf?: string;": "leaf",
        "  private handlers: Map<string, () => void> = new Map();": "handlers",
        "  @Input() public label: string;": "label",
        "  protected abstract heat(): Promise<void>;": "heat",
        "  public get total(): number {": "total",
        "  get size() {": "size",
        "  set spare(value) {": "spare",
        "  *leaves() {": "leaves",
        "  async open(": "open",
        "  sort<T extends Leaf>(items: T[]): { first: T } {": "sort",
        "  onPour = (event: Event) => {": "onPour",
        "export const load = async (id: string): Promise<void> => {": "load",
        "export const loadAll = (": "loadAll",
        "const pick = item => item.id;": "pick",
        "const same = <T,>(x: T) => x;": "same",
        "var later = function (cup) {": "later",
        "export const Shelf: React.FC<Props> = ({ cups, lids }) => {": "Shelf",
        "export const enum Leaf {": "Leaf",
        "export declare function boil(cup: Cup): void;": "boil",
        "function* steep() {": "steep",
        "function *rinse() {": "rinse",
        "const cup$ = (id) => id;": "cup$",
    },
    "app/Forms.cs": {
        "    public string Title": "Title",
        "    public string? Subtitle => null;": "Subtitle",
        "    public int[] Sizes { get; }": "Sizes",
        "    public (int Left, int Right) Pair() => (1, 2);": "Pair",
        "    private readonly Func<string, (int, int)> _pick;": "_pick",
        "    public static TOut Map<TIn, TOut>(this TIn cup)": "Map",
        "    [Required] public string Leaf { get; set; }": "Leaf",
        "    required string Origin { get; init; }": "Origin",
        "    public event EventHandler<Args>? Changed;": "Changed",
        "    private const int MaxCups = 5;": "MaxCups",
        "    protected Forms(ILid lid) : base(lid)": "Forms",
        "    public delegate void Poured(int cups);": "Poured",
        "public readonly record struct Cup(int Size);": "Cup",
        "public sealed record class Pot;": "Pot",
        "    static int _poured;": "_poured",
        "    partial void OnPoured();": "OnPoured",
        "    abstract protected void Heat();": "Heat",
        "    [Key] [Required] public int Code { get; set; }": "Code",
    },
    "app/Forms.java": {
        "    private String[] names = {};": "names",
        "    private @Nullable String title;": "title",
        '    @Column(name = "leaf") private String leaf;': "leaf",
        "    @Override public String toString() {": "toString",
        '    @Named("main") @Inject @Lazy private Repo repo;': "repo",
        "    default void rinse() {": "rinse",
        "    protected Forms(Lid lid) {": "Forms",
        "public @interface Poured {": "Poured",
        "public sealed interface Leaf permits Green {": "Leaf",
        "public non-sealed class Green {": "Green",
    },
    "app/Forms.kt": {
        "    private val store by lazy { Store() }": "store",
        "    override val size get() = 1": "size",
        "    private val String.head: Char": "head",
        "    private val <T> List<T>.tail: List<T>": "tail",
        "    lateinit var lid: Lid": "lid",
        "    const val MAX_CUPS = 3": "MAX_CUPS",
        "    suspend fun load(": "load",
        "fun interface Listener {": "Listener",
        "data object Empty : Leaf": "Empty",
        "    companion object Factory {": "Factory",
        "typealias Cups = List<Cup>": "Cups",
    },
}


@pytest.mark.parametrize("path", _FORMS)
def test_each_form_of_a_member_gives_its_name(tmp_path: Path, path: str) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / path, "\n".join(_FORMS[path]) + "\n")
    assert _named(_run(repo)) == dict.fromkeys(_FORMS[path].values(), "added")


# Lines that begin or end as a member does and define nothing: statements, calls with a function as
# their last argument, local values, accessors, constructors of a script class.
_NO_MEMBERS = {
    "web/calls.tsx": """\
  if (ready) {
  while (cups > 3) {
  switch (cup.kind) {
  for (const cup of cups) {
  } catch (error) {
  return pour(cups);
  return (cup: Cup): boolean => {
  pour(cups);
  describe("pour", () => {
  it("pours", async () => {
  useEffect(() => {
  constructor(private lid: Lid) {
  static {
  onPour: () => {
      onClick={() => {
  const total = (cups + spare) * shelf.map((cup) => cup.size).length;
  const [open, setOpen] = useState(false);
  same === (cup) => {
  * private note: nothing
export default class extends Kettle {
""",
    "app/Calls.cs": """\
        if (cups > 3)
        const int spare = 3;
        await PourAsync(1, token);
        new TeaOrder("green", 2),
        new Cup { Size = 1 },
        async cup => await PourAsync(cup),
        async (cup) =>
        get => _size; private set;
        private set;
    public int this[int at] => at;
    public static Cup operator +(Cup left, Cup right) => left;
    public static implicit operator Money(decimal value)
    Task Load(int id);
    [HttpGet("cups")]
""",
    "app/Calls.java": """\
        final String name = cup.name();
        default:
        default -> pour();
    static {
        synchronized (lock) {
        return pour();
        new Kettle() {
import static shelf.Cups.pour;
    @Override
""",
    "app/Calls.kt": """\
        val spare = 3
        private set
    private constructor(
    companion object {
    init {
        when (cups) {
        object : Listener {
        is Leaf -> pour()
    fun `pours tea`() {
""",
}


@pytest.mark.parametrize("path", _NO_MEMBERS)
def test_lines_that_only_look_like_members_give_no_name(
    tmp_path: Path, path: str
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / path, _NO_MEMBERS[path])
    run = _run(repo)
    assert _named(run) == {}
    assert any(
        x.startswith("symbols: 0 derived from definition lines, 0 given; skipped by")
        for x in _section(run, 3)
    )


# Members that the script does not name, one for each part of the sentence that says so.
_UNSEEN = {
    "web/unseen.ts": "  leaf: string;\n  Dry = 1,\n  rinse(\n  boil() { return 1; }\n",
    "app/Unseen.cs": "    string _leaf;\n    Dry,\n    Cup Pour(int cups)\n",
    "app/Unseen.java": "    String leaf;\n    DRY,\n    Cup pour(int cups) {\n",
    "app/Unseen.kt": "    val leaf = 1\n    DRY,\n",
}


def test_the_limits_name_each_kind_of_member_that_the_script_does_not_see(
    tmp_path: Path,
) -> None:
    """A session reads there what it has to pass with --symbol."""
    repo = _base_repo(tmp_path / "repo")
    for path, text in _UNSEEN.items():
        _write(repo / path, text)
    run = _run(repo)
    assert _named(run) == {}
    limits = [line for line in _section(run, 3) if line.startswith("LIMIT")]
    no_modifier = "a field, an enum's member or a method with no modifier"
    assert [no_modifier in line for line in limits] == [True, True], limits
    assert (
        "nor is a script's method whose parameters begin on the next line or whose line goes on "
        "behind its `{`; pass each with --symbol" in limits[1]
    )


def test_a_changed_member_lists_its_readers_as_a_changed_function_does(
    tmp_path: Path,
) -> None:
    """The four ways a member changes: on its own line, on a line of its parameters below it, in its
    body, and by going away. A parameter that is a field too ends no signature."""
    shelf_cs = _SHELF_CS.replace(
        "(int cups, CancellationToken token)",
        "(\n        int cups,\n        CancellationToken token)",
    )
    shelf_kt = _SHELF_KT.replace(
        "KettleShelf(private val lid: Lid)",
        "KettleShelf(\n    private val lid: Lid,\n    private val clock: Clock,\n)",
    )
    repo = _base_repo(tmp_path / "repo")
    base = {
        "app/Shelf.cs": shelf_cs,
        "app/Shelf.kt": shelf_kt,
        "web/shelf.ts": _SHELF_TS,
    }
    edits = {
        "app/Shelf.cs": (
            ("        int cups,\n", "        int cups,\n        int size,\n"),
        ),
        "app/Shelf.kt": (("clock: Clock", "timer: Clock"),),
        "web/shelf.ts": (
            ("cups > 3", "cups > 4"),
            ("  async pour(): Promise<void> {\n    await this.lid.open();\n  }\n", ""),
            ("= () => {", "= async () => {"),
        ),
    }
    for path, text in base.items():
        _write(repo / path, text)
    readers = ("PourAsync", "KettleShelf", "fill", "pour", "askForTea")
    _write(repo / "lib" / "reader.rb", "\n".join(readers))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "shelves")
    for path, changes in edits.items():
        _write(repo / path, _edited(base[path], changes))

    lines = _section(_run(repo), 3)

    assert (
        "PourAsync (signature changed): 2 hits in 2 files; 1 outside the changed set"
        in lines
    )
    assert any(x.startswith("KettleShelf (signature changed): ") for x in lines), lines
    assert any(x.startswith("pour (removed): ") for x in lines), lines
    assert any(x.startswith("askForTea (signature changed): ") for x in lines), lines
    assert f"fill{_LABEL}2 hits in 2 files; 1 outside the changed set" in lines
    assert lines.count("  UNKNOWN\tlib/reader.rb\t1 hit(s)") == len(readers), lines


_COMMON = (
    "dependents: Size: 17 outside file(s) not listed (over --max-files 15): no keyword opens this name, "
    "which can be a common word; --symbol Size with a higher --max-files lists them"
)
_CUT = (
    "NOT CHECKED: dependents: Size: 2 more outside file(s) not listed (--max-files 15)"
)


@pytest.mark.parametrize(
    ("before", "after", "given", "told", "rows", "code"),
    [
        pytest.param("public string Size;", "", (), _COMMON, 0, 0, id="a-property"),
        pytest.param(
            "public int Size(\n    int cups)\n{\n    return 1;\n}",
            "public int Size(\n    int cups)\n{\n    return 2;\n}",
            (),
            _COMMON,
            0,
            0,
            id="the-body-of-a-method",
        ),
        pytest.param(
            "public class Size\n{\n    // one\n}",
            "public class Size\n{\n    // two\n}",
            (),
            _CUT.removeprefix("NOT CHECKED: "),
            15,
            0,
            id="the-body-of-a-class",
        ),
        pytest.param("public class Size { }", "", (), _CUT, 15, 2, id="a-class"),
        pytest.param(
            "public string Size;", "", ("--symbol", "Size"), _CUT, 15, 2, id="asked-for"
        ),
    ],
)
def test_a_name_that_no_keyword_opens_can_be_common_and_is_counted_then(
    tmp_path: Path,
    before: str,
    after: str,
    given: tuple[str, ...],
    told: str,
    rows: int,
    code: int,
) -> None:
    """A property is often a word that half the code holds. A run over such a change passed before the
    script named it, and its first fifteen files are any files. A class of the same reach still ends
    the run with exit 2, and so does a name that the session asked for."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "app" / "Cup.cs", f"{before}\n")
    for n in range(17):
        _write(repo / "lib" / f"reader_{n}.cs", "// Size\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a common word")
    _write(repo / "app" / "Cup.cs", f"{after}\n")

    run = _run(repo, *given)

    lines = _section(run, 3)
    assert told in lines
    assert sum(line.startswith("  UNKNOWN\tlib/reader_") for line in lines) == rows
    assert run.result.returncode == code


def test_a_common_name_is_only_counted_when_its_readers_do_not_fit_the_list(
    tmp_path: Path,
) -> None:
    """Fifteen files fit a list of fifteen, so each of them is named."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "app" / "Cup.cs", "public string Size;\n")
    for n in range(15):
        _write(repo / "lib" / f"reader_{n}.cs", "// Size\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a common word")
    _write(repo / "app" / "Cup.cs", "")
    lines = _section(_run(repo), 3)
    assert sum(line.startswith("  UNKNOWN\tlib/reader_") for line in lines) == 15
    assert not [line for line in lines if "not listed" in line], lines


def test_a_table_at_the_left_edge_is_no_common_name(tmp_path: Path) -> None:
    """A keyword opens it, so of many readers of a table with a changed entry the first are named."""
    repo = _base_repo(tmp_path / "repo")
    table = "export const TIMEOUTS = {\n  open: 1,\n  pour: 2,\n};\n"
    _write(repo / "web" / "times.ts", table)
    for n in range(17):
        _write(repo / "lib" / f"reader_{n}.ts", "wait(TIMEOUTS.pour);\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a table")
    _write(repo / "web" / "times.ts", table.replace("pour: 2", "pour: 3"))
    lines = _section(_run(repo), 3)
    assert sum(line.startswith("  UNKNOWN\tlib/reader_") for line in lines) == 15
    cut = "dependents: TIMEOUTS: 2 more outside file(s) not listed (--max-files 15)"
    assert cut in lines, lines


def test_names_that_a_keyword_opens_are_searched_before_the_other_ones(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(
        repo / "app" / "Shelf.cs",
        "public class Zinc\n{\n    public int Amber;\n    public int Brass;\n}\n",
    )
    run = _run(repo, "--max-symbols", "2")
    assert list(_named(run)) == ["Zinc", "Amber"]
    assert (
        "NOT CHECKED: dependents: 1 symbol(s) not searched (over --max-symbols 2): Brass"
        in _section(run, 3)
    )


def test_names_that_only_test_files_give_are_searched_last_and_fail_no_run(
    tmp_path: Path,
) -> None:
    """In C# a test is a public method with a long name that nothing calls, and a change has many. With
    --tests the project's own entries say which files are tests."""
    repo = _base_repo(tmp_path / "repo")
    _write(
        repo / "app" / "Shelf.cs", "public class Shelf\n{\n    public int Zinc;\n}\n"
    )
    _write(
        repo / "Shelf.Tests" / "ShelfTests.cs",
        "public class ShelfTests\n{\n    public void Amber_is_poured()\n    public void Brass_is_poured()\n}\n",
    )
    rest = "dependents: 2 symbol(s) that only test files give not searched (over --max-symbols 3): "

    run = _run(repo, "--max-symbols", "3")
    assert list(_named(run)) == ["Shelf", "Zinc", "ShelfTests"]
    assert f"{rest}Amber_is_poured, Brass_is_poured" in _section(run, 3)
    assert run.result.returncode == 0

    turned = _run(repo, "--max-symbols", "3", "--tests", "app/")
    assert list(_named(turned)) == ["ShelfTests", "Amber_is_poured", "Brass_is_poured"]
    assert f"{rest}Shelf, Zinc" in _section(turned, 3)


def test_many_fields_with_an_open_bracket_in_their_text_are_read_at_once(
    tmp_path: Path,
) -> None:
    """Such a field opens no parameters. When each was read on to the end of the file, the two files
    took more than a minute."""
    repo = _base_repo(tmp_path / "repo")
    files = {
        "app/Faces.cs": (
            "public class Faces\n{",
            '    public const string Face# = ":(";',
        ),
        "web/faces.ts": (
            "export class Faces {",
            "  static readonly face# = ':(';",
        ),
    }
    for many in (2000, 2001):
        for path, (head, field) in files.items():
            fields = (field.replace("#", str(n)) for n in range(many))
            _write(repo / path, "\n".join((head, *fields, "}\n")))
        if many == 2000:
            _git(repo, "add", "-A")
            _git(repo, "commit", "-q", "-m", "faces")
    start = time.perf_counter()
    run = _run(repo)
    elapsed = time.perf_counter() - start
    assert _named(run) == {"Face2000": "added", "face2000": "added"}
    assert elapsed < 20, f"{elapsed:.1f} s"


def test_a_long_line_of_openers_is_read_at_once(tmp_path: Path) -> None:
    """Each line would take minutes if the time grew with the square of its length."""
    repo = _base_repo(tmp_path / "repo")
    many = 60_000
    for suffix in ("ts", "cs", "java", "kt"):
        lines = (
            "public " * many,
            "  private " + "a<" * many,
            "  pour(" + "(" * many,
            "  pour(" + ") " * many + "{",
            "  const pour = " + "<" * many,
            "  const pour: " + "() => " * many,
            "  private " + "[" * many,
            "[" * many,
            "@a" * many,
            "  private val " + "a." * many,
        )
        _write(repo / "app" / f"long.{suffix}", "\n".join(lines) + "\n")
    start = time.perf_counter()
    run = _run(repo)
    elapsed = time.perf_counter() - start
    assert elapsed < 20, f"{elapsed:.1f} s"
    assert run.result.stderr == ""


def test_a_python_file_with_an_upper_case_extension_is_read_as_python(
    tmp_path: Path,
) -> None:
    """A changed decorator is seen by the parser alone, not by indentation."""
    repo = _base_repo(tmp_path / "repo")
    for value in (1, 2):
        _write(repo / "src" / "OLD.PY", f"@wrap({value})\ndef far():\n    return 1\n")
        _write(repo / "lib" / "reader.py", "far()\n")
        if value == 1:
            _git(repo, "add", "-A")
            _git(repo, "commit", "-q", "-m", "upper case")
    lines = _section(_run(repo), 3)
    assert any(x.startswith(f"far{_LABEL}") for x in lines), lines


def test_a_changed_body_lists_readers_under_a_name_that_another_file_adds(
    tmp_path: Path,
) -> None:
    repo = _inside_repo(tmp_path / "repo")
    _write(repo / "src" / "twin.py", "def plain():\n    return 1\n")
    lines = _section(_run(repo), 3)
    at = next(i for i, x in enumerate(lines) if x.startswith("plain (added): "))
    assert lines[at + 1] == "  UNKNOWN\tlib/reader_0.py\t1 hit(s)", lines


def test_the_names_of_changed_bodies_never_change_the_exit_code(tmp_path: Path) -> None:
    """`alpha` fills --max-symbols, and passing either cap exits 2 for such a name."""
    repo = _inside_repo(tmp_path / "repo", readers=2)
    app = (repo / "src" / "app.py").read_text(encoding="utf-8")
    _write(repo / "src" / "app.py", app.replace("alpha(x)", "alpha(x, y)"))
    _write(repo / "src" / "twin.py", "def test_twin():\n    return 1\n")
    run = _run(repo, "--max-symbols", "1", "--max-files", "1")
    lines = _section(run, 3)
    assert run.result.returncode == 0, lines
    assert any(x.startswith("alpha (signature changed): ") for x in lines), lines
    for name in _INSIDE_NAMES:
        cut = f"dependents: {name}: 1 more outside file(s) not listed (--max-files 1)"
        assert cut in lines, (name, lines)
    given = _run(repo, "--symbol", "LIMIT", "--max-files", "1")
    assert given.result.returncode == 2, "control: a name that was asked for fails"


def test_the_git_ignored_files_the_search_skips_are_counted(
    tasked: _Run, tmp_path: Path
) -> None:
    """With the largest folders by name, at most three: a bare count of a project that keeps a
    virtual environment is above zero in every run, so nobody reads it. `env` ignores itself."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".gitignore", "private/\ncache/\nsmall/\n*.log\n")
    _write(repo / "env" / ".gitignore", "*\n")
    for folder, count in (
        ("env/lib", 4),
        ("private/a", 3),
        ("src/cache", 2),
        ("small", 1),
    ):
        for n in range(count):
            _write(repo / folder / f"note_{n}.py", "alpha\n")
    _write(repo / "run.log", "alpha\n")
    for count, folders, run in (
        (12, "env/ 5, private/ 3, src/cache/ 2", _run(repo)),
        (2, "src/cache/ 2", _run(repo, "--roots", "src")),
        (0, "none", _run(repo, "--roots", "docs")),
        (1, "none", tasked),
    ):
        want = f"not searched: {count} git-ignored file(s) under the roots; largest folders: {folders} ("
        assert any(x.startswith(want) for x in _section(run, 3)), (want, run.lines)


def _workspace(tmp_path: Path) -> Path:
    """A repository that git-ignores `svc-*`, with two services in it, each a repository."""
    root = _base_repo(tmp_path / "workspace")
    _write(root / ".git" / "info" / "exclude", "/svc-*\n/.ai/tmp/\n")
    for name in ("svc-a", "svc-b"):
        _base_repo(root / name)
    return root


def _told(run: _Run) -> list[str]:
    """The lines about a repository inside this one: (NOT CHECKED or NOTE, the folders named)."""
    found = [
        re.match(r"(NOT CHECKED|NOTE): .* section here reads: (.*); run this", line)
        for line in _section(run, 1)
    ]
    return [f"{hit[1]} {hit[2]}" for hit in found if hit]


@pytest.mark.parametrize(
    "flags",
    [
        ["--plan", "PLAN"],
        ["--roots", "src", "./svc-a/src"],
        ["--tests", "svc-a/tests/"],
        ["--roots", "ROOT/svc-a/src"],
        ["--roots", "LINK/svc-a/src/app.py"],
        ["--tests", "LINK/svc-a/tests/"],
    ],
)
def test_a_given_path_inside_another_repository_is_not_checked(
    tmp_path: Path, flags: list[str]
) -> None:
    """Even when the work there is committed, or the path is typed through a link to the root; the
    plan's own paths alone are the control."""
    if sys.platform == "win32" and "LINK" in flags[1]:
        pytest.skip("making a link needs a right the user may lack")
    root = _workspace(tmp_path)
    _do_task(root)
    plan = _plan_file(tmp_path, "src/app.py", "svc-a/src/app.py", "docs/")
    top = _git(root, "rev-parse", "--show-toplevel").strip()
    link = tmp_path / "link"
    if "LINK" in flags[1]:
        link.symlink_to(root)
    flags = [flag.replace("ROOT", top).replace("LINK", str(link)) for flag in flags]
    run = _run(root, *(str(plan) if flag == "PLAN" else flag for flag in flags))
    assert run.result.returncode == 2, run.lines
    assert _told(run)[0] == "NOT CHECKED svc-a/", run.lines
    assert "svc-a/" not in "".join(_told(run)[1:]), "named once"
    assert len(_not_checked(run)) == 1, run.lines
    own = _run(root, "--plan", str(_plan_file(tmp_path, "src/app.py", "docs/")))
    assert (own.result.returncode, _told(own)) == (0, []), "control: its own paths"


def test_a_root_git_cannot_list_under_is_not_checked(tmp_path: Path) -> None:
    """A path with `..` in it is not looked up, and git fails on this one: no traceback, no zero."""
    root = _workspace(tmp_path)
    _do_task(root)
    run = _run(root, "--roots", "src/../svc-a/src/app.py")
    assert run.result.returncode == 2, run.result.stderr
    dependents = "\n".join(_section(run, 3))
    assert "NOT CHECKED: dependents: the git-ignored files" in dependents, run.lines
    assert "not searched: an unknown number of git-ignored" in dependents, run.lines
    assert run.lines[-1].startswith("review_core: "), run.lines


def test_a_repository_in_a_git_ignored_folder_is_named_as_not_read(
    tmp_path: Path,
) -> None:
    """Nothing differs here: the change may be there, committed or not, so a clean exit would be
    false. Something does: a line says so, and it fails nothing. A worktree of this repository and a
    scratch clone are not named."""
    root = _workspace(tmp_path)
    if sys.platform != "win32":  # svc-b behind a link
        (root / "svc-b").rename(tmp_path / "svc-b")
        (root / "svc-b").symlink_to(tmp_path / "svc-b")
    _git(root, "worktree", "add", "-q", "svc-own", "-b", "own")
    _base_repo(root / ".ai" / "tmp" / "scratch")
    _base_repo(root / "svc-in" / "deep")
    empty = _run(root)
    assert empty.result.returncode == 2, empty.lines
    assert _told(empty) == ["NOT CHECKED svc-a/, svc-b/, svc-in/deep/"], empty.lines
    assert len(_not_checked(empty)) == 2, "and that there is nothing to compare"
    given = _run(root, "--roots", "svc-in/deep/src/app.py")
    assert given.result.returncode == 2, given.result.stderr
    held = _run(root, "--plan", str(_plan_file(tmp_path, "svc-a/")))
    assert "(0 tracked, 0 untracked, 0 git-ignored)" in _section(held, 1)[0], held.lines
    _do_task(root)
    run = _run(root)
    assert run.result.returncode == 0, run.lines
    assert _told(run) == ["NOTE svc-a/, svc-b/, svc-in/deep/"], run.lines


def test_a_repository_git_lists_as_one_changed_path_is_not_checked(
    tmp_path: Path,
) -> None:
    """A clone git does not ignore and an edited submodule: a folder has no lines to read."""
    root = _base_repo(tmp_path / "workspace")
    lib = _base_repo(tmp_path / "lib")
    _git(root, "-c", "protocol.file.allow=always", "submodule", "add", str(lib), "sub")
    _git(root, "commit", "-q", "-m", "submodule")
    clean = _run(root)
    assert (clean.result.returncode, _told(clean)) == (2, []), clean.lines
    _write(root / "sub" / "src" / "app.py", "x = 1\n")
    _base_repo(root / "other")
    inner = f"{root.as_posix()}/sub/tests/test_app.py"
    plan = _plan_file(tmp_path, "sub", "other/", "sub/tests/test_app.py", inner)
    for flags in ([], ["--plan", str(plan)]):
        run = _run(root, *flags)
        assert run.result.returncode == 2, run.result.stderr
        assert _told(run) == ["NOT CHECKED other/, sub/"], run.lines
        assert "nothing " not in "".join(_section(run, 1)), "both paths did change"
        assert run.lines[-1].endswith(
            f" 1 NOT CHECKED; {int(not flags)} skipped (not asked)"
        )
    planned = "\n".join([*_section(run, 2), *_section(run, 7)])
    assert "in plan, not changed (0): none" in planned, "not read is not unchanged"
    assert "planned test paths not changed (0): none" in planned, planned


@pytest.mark.skipif(sys.platform == "win32", reason="a link needs a right there")
def test_a_changed_link_is_read_as_the_text_git_stores_for_it(tmp_path: Path) -> None:
    """Opened as a file, a link to a folder, to a clone or to nothing stops the script."""
    root = _base_repo(tmp_path / "workspace")
    (root / "folder").symlink_to("src")
    _git(root, "add", "folder")
    _git(root, "commit", "-q", "-m", "link")
    (root / "clone").symlink_to(_base_repo(tmp_path / "lib"))
    (root / "gone").symlink_to("nowhere")
    (root / "file").symlink_to("src/app.py")
    run = _run(root, "--base", "HEAD~1")
    assert run.result.returncode == 0, run.result.stderr
    for name in ("folder", "clone", "gone", "file"):
        assert f"+1 -0\t{name}" in _section(run, 2), run.lines
        assert f"{name}\tnone" in _section(run, 4), run.lines
    assert _section(run, 5)[1].startswith("(none)\t4 file(s)\t"), run.lines
    assert " 0 NOT CHECKED; " in run.lines[-1], run.lines


@pytest.mark.skipif(sys.platform == "win32", reason="a link needs a right there")
def test_a_link_adds_no_definition_and_no_assertion(tmp_path: Path) -> None:
    """The file it leads to did not change: read through the link, a removed assertion looks moved.
    `held` is defined in that file alone, under a decorator on the line a link's text would be."""
    root = _base_repo(tmp_path / "repo")
    line = "    assert alpha(1) == 1\n"
    _write(root / "tests" / "test_app.py", f"def test_it():\n    pass\n{line}")
    _write(root / "tests" / "test_keep.py", f"@case\ndef held():\n{line}")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "tests")
    _write(root / "tests" / "test_app.py", "def test_it():\n    pass\n")
    new = root / "tests" / "test_link.py"
    new.symlink_to("test_keep.py")
    (root / "src" / "user.py").unlink()
    (root / "src" / "user.py").symlink_to("../tests/test_keep.py")
    run = _run(root)
    assert run.result.returncode == 0, run.result.stderr
    assert "held" not in "\n".join(_section(run, 3)), run.lines
    kinds = [row.split("\t")[0] for row in _section(run, 7) if "\ttests/" in row]
    assert kinds == ["REMOVED"], run.lines
    new.unlink()
    _write(new, f"@case\ndef held():\n{line}")
    copied = _run(root)
    assert "held (added): " in "\n".join(_section(copied, 3)), copied.lines
    kinds = [row.split("\t")[0] for row in _section(copied, 7) if "\ttests/" in row]
    assert kinds == ["MOVED?"], f"control: a copy does add the line: {copied.lines}"


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD").strip()


# --- where the work began, when nobody says it ---------------------------------------------------

_TEST_ALPHA = "from app import alpha\n\n\ndef test_alpha():\n    assert alpha(1) == 1\n"
_TEST_BETA = "\n\ndef test_beta():\n    assert beta() == 1\n"
_NOT_KNOWN = (
    "; where HEAD left the default branch of origin is not known, so committed work is not in this "
    "list: pass --base <commit before the work>"
)


def _clone(source: Path, name: str, *options: str) -> Path:
    """As people have a project: git knows the default branch of `origin`."""
    settings = ("user.name=t", "user.email=t@example.com", "commit.gpgsign=false")
    own = [x for each in (*settings, "core.autocrlf=false") for x in ("-c", each)]
    _git(source.parent, "clone", "-q", *own, *options, source.as_uri(), name)
    return source.parent / name


def _cloned(tmp_path: Path, branch: str = "main") -> Path:
    seed = _base_repo(tmp_path / "seed")
    _write(seed / "tests" / "test_app.py", _TEST_ALPHA + _TEST_BETA)
    _commit(seed, "a test")
    _git(seed, "branch", "-M", branch)
    return _clone(seed, "repo")


@pytest.mark.parametrize("all_committed", [True, False])
def test_committed_and_uncommitted_work_are_read_together(
    tmp_path: Path, all_committed: bool
) -> None:
    """Held against its own last commit, the first was a change of no file and the second one of two:
    the test that went with a commit stood nowhere. What others did on the default branch meanwhile
    is no part of it."""
    repo = _cloned(tmp_path)
    began = _git(repo, "rev-parse", "HEAD").strip()
    _git(repo, "switch", "-q", "-c", "work")
    _write(repo / "tests" / "test_app.py", _TEST_ALPHA)
    _commit(repo, "a test less")
    _write(repo / "src" / "app.py", "def alpha(x):\n    return x + 1\n")
    _write(repo / "src" / "fresh.py", "FRESH = 1\n")
    if all_committed:
        _commit(repo, "the rest")
    _write(tmp_path / "seed" / "src" / "later.py", "LATER = 1\n")
    _commit(tmp_path / "seed", "later on main")
    _git(repo, "fetch", "-q")
    run = _run(repo)
    assert run.result.returncode == 0, run.lines
    since = 2 if all_committed else 1
    assert run.lines[0] == (
        f"review_core: base={began[:7]}, where HEAD left origin/main ({since} commit(s) since)"
    )
    assert _listed(run) == {"tests/test_app.py", "src/app.py", "src/fresh.py"}
    removed = [
        x for x in _section(run, 7) if x.startswith("REMOVED\ttests/test_app.py")
    ]
    assert len(removed) == 1, run.lines


@pytest.mark.parametrize(
    "place", ["linked", "detached", "another name", "the default branch itself"]
)
def test_where_head_left_the_default_branch_is_found(
    tmp_path: Path, place: str
) -> None:
    """In a linked work tree, on no branch at all, where the default branch is not called main, and
    for work on that branch that nobody pushed."""
    branch = "develop" if place == "another name" else "main"
    repo = _cloned(tmp_path, branch)
    began = _git(repo, "rev-parse", "HEAD").strip()
    if place == "linked":
        _git(repo, "worktree", "add", "-q", "../tree", "-b", "work")
        repo = tmp_path / "tree"
    elif place == "detached":
        _git(repo, "switch", "-q", "--detach")
    elif place == "another name":
        _git(repo, "switch", "-q", "-c", "work")
    _write(repo / "src" / "done.py", "DONE = 1\n")
    _commit(repo, "done")
    run = _run(repo)
    assert (run.result.returncode, _listed(run)) == (0, {"src/done.py"}), run.lines
    left = f"where HEAD left origin/{branch} (1 commit(s) since)"
    want = f"review_core: base={began[:7]}, {left}"
    assert run.lines[0] == want


def _start_not_known(tmp_path: Path, why: str) -> Path:
    if why == "no origin":
        return _base_repo(tmp_path / "repo")
    repo = _cloned(tmp_path)
    if why == "no default branch":
        _git(repo, "remote", "set-head", "origin", "-d")
    elif why == "no commit in common":
        _git(repo, "checkout", "-q", "--orphan", "other")
        _commit(repo, "a history of its own")
    else:  # a shallow clone of a branch that left main one commit ago
        seed = tmp_path / "seed"
        _write(seed / "src" / "later.py", "LATER = 1\n")
        _commit(seed, "later on main")
        _git(seed, "switch", "-q", "-c", "side", "HEAD~1")
        _write(seed / "src" / "side.py", "SIDE = 1\n")
        _commit(seed, "side")
        _git(seed, "switch", "-q", "main")
        repo = _clone(seed, "shallow", "--depth", "1", "--no-single-branch")
        _git(repo, "switch", "-q", "side")
    return repo


@pytest.mark.parametrize(
    "why",
    ["no origin", "no default branch", "no commit in common", "a shallow clone"],
)
def test_where_the_start_is_not_known_the_first_line_says_what_is_left_out(
    tmp_path: Path, why: str
) -> None:
    repo = _start_not_known(tmp_path, why)
    _write(repo / "src" / "done.py", "DONE = 1\n")
    head = _commit(repo, "done")
    committed = _run(repo)
    assert committed.lines[0] == f"review_core: base=HEAD ({head[:7]}){_NOT_KNOWN}"
    assert committed.result.returncode == 2, committed.lines
    assert len(_not_checked(committed)) == 1, committed.lines
    _write(repo / "src" / "open.py", "OPEN = 1\n")
    edited = _run(repo)
    assert edited.lines[0] == committed.lines[0]
    assert (edited.result.returncode, _listed(edited)) == (0, {"src/open.py"})


def test_work_on_another_branch_needs_its_start_by_hand(tmp_path: Path) -> None:
    """Without it the list is longer, never shorter, and the first line names the commit it is from."""
    repo = _cloned(tmp_path)
    for branch in ("lower", "upper"):
        _git(repo, "switch", "-q", "-c", branch)
        _write(repo / "src" / f"{branch}.py", f"{branch.upper()} = 1\n")
        _commit(repo, branch)
    whole = _run(repo)
    assert _listed(whole) == {"src/lower.py", "src/upper.py"}
    assert whole.lines[0].endswith("(2 commit(s) since)"), "one of them is not ours"
    lower = _git(repo, "rev-parse", "lower").strip()
    run = _run(repo, "--base", "lower")
    assert _listed(run) == {"src/upper.py"}, run.lines
    assert run.lines[0] == f"review_core: base=lower ({lower[:7]})"


@pytest.mark.parametrize("plan", [[], ["src/app.py"]])
def test_with_nothing_to_compare_the_run_stops_and_says_what_to_give(
    tmp_path: Path, plan: list[str]
) -> None:
    """Seven sections over no file ended with exit 0, which reads as a clean review."""
    repo = _base_repo(tmp_path / "repo")
    flags = ["--plan", str(_plan_file(tmp_path, *plan))] if plan else []
    run = _run(repo, *flags)
    assert run.result.returncode == 2, run.lines
    assert [x for x in run.lines if x.startswith("== ")] == [
        "== 1. Changed files ==",
        "== Summary ==",
    ]
    assert _not_checked(run) == [
        "NOT CHECKED: nothing to compare: nothing differs from HEAD; if the work is already "
        "committed, pass --base <commit before the work>; if it is in a commit this working tree "
        "does not hold (built with a private index, or on a branch not checked out), pass --tip "
        "<that commit> and --base <its parent>; before a change is made, --symbol <name> lists who "
        "reads that name"
    ]
    _write(repo / "src" / "other.py", "OTHER = 1\n")
    after = _run(repo, *flags)
    assert any(x.startswith("== 7. ") for x in after.lines), "control: one file differs"


def test_before_a_change_a_given_name_lists_its_readers(tmp_path: Path) -> None:
    """The review asks for that list before the change is made, when nothing differs yet."""
    run = _run(_base_repo(tmp_path / "repo"), "--symbol", "alpha")
    assert (run.result.returncode, _not_checked(run)) == (0, []), run.lines
    note = [x for x in _section(run, 1) if x.startswith("NOTE: nothing differs from ")]
    assert len(note) == 1 and "--base <commit before the work>" in note[0], run.lines
    lines = _section(run, 3)
    assert any(x.startswith("alpha (given): ") for x in lines), lines
    assert any(x.startswith("  UNKNOWN\tsrc/user.py\t") for x in lines), lines


def test_a_blank_name_is_refused(tmp_path: Path) -> None:
    """An unset variable gives one, and with it a run over nothing ended with exit 0."""
    run = _run(_base_repo(tmp_path / "repo"), "--symbol", "")
    assert run.result.returncode == 2, run.lines
    assert "--symbol: a name cannot be blank" in run.result.stderr


# --- a change that the working tree is not: --tip -----------------------------------------------


def _peer(repo: Path) -> None:
    """Another session's work in the same folder: an edit, and a new file that reads `alpha`."""
    _write(repo / "docs" / "guide.md", "# Guide\n\nHalf a sentence\n")
    _write(repo / "src" / "peer.py", "from app import alpha\n\nPEER = alpha(9)\n")


def _tree_in_a_private_index(repo: Path, index: Path, *paths: str) -> str:
    """HEAD plus `paths` as a tree, built the way a session that does not own the index builds it."""
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    for args in (("read-tree", "HEAD"), ("add", "--", *paths)):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True)
    tree = subprocess.run(
        ["git", "write-tree"],
        cwd=repo,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return tree.stdout.strip()


def _left_out(run: _Run) -> list[str]:
    return [line for line in run.lines if line.startswith("left out")]


def test_a_range_of_commits_is_reviewed_alone_and_the_rest_is_counted(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    base = _git(repo, "rev-parse", "HEAD").strip()
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x + y\n")
    _write(repo / "src" / "ours.py", "from app import alpha\n\nOURS = alpha(1, 2)\n")
    ours = _commit(repo, "ours")
    _write(repo / "src" / "later.py", "LATER = 1\n")
    _commit(repo, "a later commit")
    _peer(repo)

    whole = _run(repo, "--base", base)
    alone = _run(repo, "--base", base, "--tip", ours)

    assert _listed(whole) == {
        "docs/guide.md",
        "src/app.py",
        "src/later.py",
        "src/ours.py",
        "src/peer.py",
    }, "control: against the working tree everybody's work is listed"
    assert _listed(alone) == {"src/app.py", "src/ours.py"}, alone.lines
    assert alone.result.returncode == 0, alone.lines
    readers = "\n".join(_section(alone, 3))
    assert "src/user.py" in readers and "src/peer.py" not in readers
    assert _left_out(alone) == [
        "left out: 2 path(s) with uncommitted work in this folder that the reviewed change does "
        "not hold: docs/guide.md, src/peer.py"
    ]
    assert f"tip={ours} ({ours[:7]})" in alone.lines[0]


def test_a_change_in_a_private_index_is_reviewed_alone_and_the_rest_is_counted(
    tmp_path: Path,
) -> None:
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x + y\n")
    _write(repo / "src" / "ours.py", "OURS = 1\n")
    _peer(repo)
    tree = _tree_in_a_private_index(
        repo, tmp_path / "index", "src/app.py", "src/ours.py"
    )
    before = (repo / ".git" / "index").read_bytes()

    run = _run(repo, "--tip", tree)

    assert _listed(run) == {"src/app.py", "src/ours.py"}, run.lines
    assert run.result.returncode == 0, run.lines
    assert len(_left_out(run)) == 1
    assert _left_out(run)[0].startswith("left out: 2 path(s) ")
    assert (repo / ".git" / "index").read_bytes() == before
    assert _git(repo, "worktree", "list").count("\n") == 1, "nothing registered"
    assert not _git(repo, "diff", "--cached", "--name-only")


def test_a_reviewed_file_that_was_edited_since_is_named(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    base = _git(repo, "rev-parse", "HEAD").strip()
    _write(repo / "src" / "ours.py", "OURS = 1\n")
    _write(repo / "src" / "app.py", "def alpha(x, y):\n    return x + y\n")
    ours = _commit(repo, "ours")
    _write(repo / "src" / "ours.py", "OURS = 2\n")

    run = _run(repo, "--base", base, "--tip", ours)

    edited = [line for line in run.lines if "edited since" in line]
    assert len(edited) == 1, run.lines
    assert "src/ours.py" in edited[0] and "src/app.py" not in edited[0]
    assert _left_out(run)[0].startswith("left out: 0 path(s) ")


def test_an_untracked_file_is_told_from_the_one_that_the_tip_holds_by_its_bytes(
    tmp_path: Path,
) -> None:
    """Work that was built as a tree in a private index lies in the folder as untracked files."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / "src" / "same.py", "SAME = 1\n")
    _write(repo / "src" / "other.py", "OTHER = 1\n")
    tree = _tree_in_a_private_index(
        repo, tmp_path / "index", "src/same.py", "src/other.py"
    )
    _write(repo / "src" / "other.py", "OTHER = 2\n")
    untracked = _git(repo, "ls-files", "--others", "--exclude-standard").split()
    assert untracked == ["src/other.py", "src/same.py"], "control: git tracks neither"

    run = _run(repo, "--tip", tree)

    edited = [line for line in run.lines if "edited since" in line]
    assert len(edited) == 1, run.lines
    assert edited[0].endswith(": src/other.py"), edited
    assert _left_out(run)[0].startswith("left out: 0 path(s) ")


def test_a_base_that_moved_on_adds_nothing_to_a_range(tmp_path: Path) -> None:
    """Held against the base's newest commit, its own later work would be listed as taken away."""
    repo = _base_repo(tmp_path / "repo")
    trunk = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    _git(repo, "switch", "-q", "-c", "ours")
    _write(repo / "src" / "ours.py", "OURS = 1\n")
    _commit(repo, "ours")
    _git(repo, "switch", "-q", trunk)
    _write(repo / "src" / "later.py", "LATER = 1\n")
    _commit(repo, "later on the trunk")

    run = _run(repo, "--base", trunk, "--tip", "ours")

    assert _listed(run) == {"src/ours.py"}, run.lines
    assert "parted" in run.lines[1], run.lines


def test_a_plan_with_a_tip_covers_the_files_of_that_change(tmp_path: Path) -> None:
    repo = _base_repo(tmp_path / "repo")
    base = _git(repo, "rev-parse", "HEAD").strip()
    _write(repo / "src" / "ours.py", "OURS = 1\n")
    _write(repo / "src" / "extra.py", "EXTRA = 1\n")
    ours = _commit(repo, "ours")
    plan = _plan_file(tmp_path, "src/ours.py")

    run = _run(repo, "--base", base, "--tip", ours, "--plan", str(plan))

    assert _listed(run) == {"src/ours.py"}, run.lines
    assert run.result.returncode == 0, run.lines
    assert any("outside the plan: 1 changed path(s)" in x for x in run.lines)


def test_a_tip_alone_starts_at_head_and_an_empty_base_is_none(tmp_path: Path) -> None:
    """Where HEAD left the default branch says nothing about a commit that is not checked out. A base
    that an unset variable left empty is a mistake, not a wish for HEAD."""
    repo = _cloned(tmp_path)
    _git(repo, "switch", "-q", "-c", "work")
    _write(repo / "src" / "ours.py", "OURS = 1\n")
    head = _commit(repo, "ours")

    alone = _run(repo, "--tip", "HEAD")
    empty = _run(repo, "--tip", "HEAD", "--base", "")

    assert alone.result.returncode == 2, alone.lines
    assert alone.lines[0].startswith(f"review_core: base={head} ({head[:7]}) tip=HEAD ")
    assert "nothing to compare" in _not_checked(alone)[0], alone.lines
    assert empty.result.returncode == 2, empty.lines
    assert "base ref '' does not resolve" in _not_checked(empty)[0], empty.lines


@pytest.mark.parametrize("tip", ["no-such-name", "HEAD:src/app.py", ""])
def test_a_tip_that_is_no_commit_and_no_tree_is_not_checked(
    tmp_path: Path, tip: str
) -> None:
    run = _run(_base_repo(tmp_path / "repo"), "--tip", tip)

    assert run.result.returncode == 2, run.lines
    assert any(x.startswith("NOT CHECKED") and "--tip" in x for x in run.lines)


def test_a_tip_leaves_no_folder_behind_and_starts_no_program_of_the_person(
    tmp_path: Path,
) -> None:
    """The hooks and the filter stand in the person's own git settings, which a new repository
    reads too: a hook in the project's git folder never reaches the copy."""
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".gitattributes", "*.py filter=mark\n")
    base = _commit(repo, "a filter for some files")
    _write(repo / "src" / "ours.py", "OURS = 1\n")
    ours = _commit(repo, "ours")
    folder, home, ran = tmp_path / "temp", tmp_path / "home", tmp_path / "ran"
    folder.mkdir()
    ran.mkdir()
    # Each program leaves a file named after the folder it ran in and itself.
    mark = f'echo "$PWD" >> "{ran.as_posix()}'
    for name in ("post-checkout", "post-index-change", "reference-transaction"):
        hook = home / "hooks" / name
        _write(hook, f'#!/bin/sh\n{mark}/{name}"\n')
        hook.chmod(0o755)
    smudge = home / "smudge"
    _write(smudge, f'#!/bin/sh\n{mark}/smudge"\ncat\n')
    smudge.chmod(0o755)
    watch = home / "watch"
    _write(watch, f'#!/bin/sh\n{mark}/watch"\nexit 1\n')
    watch.chmod(0o755)
    settings = home / ".gitconfig"
    for key, value in (
        ("core.hooksPath", (home / "hooks").as_posix()),
        ("filter.mark.smudge", f"sh '{smudge.as_posix()}'"),
        ("core.fsmonitor", watch.as_posix()),
    ):
        _git(repo, "config", "--file", str(settings), key, value)
    env = {
        **{
            key: value
            for key, value in os.environ.items()
            if key != "GIT_CONFIG_GLOBAL"
        },
        **dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(folder)),
        **dict.fromkeys(("HOME", "USERPROFILE"), str(home)),
    }
    subprocess.run(
        ["git", "clone", "-q", str(repo), str(tmp_path / "control")],
        env=env,
        check=True,
        capture_output=True,
    )
    planted = {"post-checkout", "post-index-change", "reference-transaction", "smudge"}
    assert planted <= {path.name for path in ran.iterdir()}, "control: all of them run"
    for path in ran.iterdir():
        path.unlink()

    done = subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), "--base", base, "--tip", ours],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )

    assert done.returncode == 0, done.stdout + done.stderr
    assert list(folder.iterdir()) == []
    # Git's file monitor is off for the project too. The project's own hooks and filters stay on.
    told = {path.name: path.read_text("utf-8") for path in ran.iterdir()}
    assert not {name for name, where in told.items() if "/review-" in where}, told
    assert "watch" not in told, told
    assert str(folder) not in done.stdout, (
        "a path of the copy means nothing to a reader"
    )


# --- what a terminal acts on is written out -----------------------------------------------------

# What stands in each planted name, and in each planted line or argument, of two twins of one repository, and how the
# second one's is printed. The first twin has letters of other alphabets, with a joiner and a wide space among them:
# ordinary text, which has to stay as it is. The marks are as long in both, so that a long line is cut at the same
# place. Every system takes `\x9b`, which opens a sequence as an escape does, in a file's name; Windows takes none of
# the others there.
_LETTERS = (
    "\u0436\u0443\u043a\u0438",
    "\u0645\u06cc\u200c\u062e\u3000\u6771\u4eac",
)
_RAW = ("\x9b31m", "\x1b[1m\x07\tx")
_WRITTEN = (r"\x9b31m", r"\x1b[1m\x07\tx")
# How many characters of a long line are printed: of a test's line, with `...` behind them, and of a plan's.
_TEST_CUT, _PLAN_CUT = 117, 60


def _cut_behind(text: str, begins: str, width: int) -> str:
    """A line that is too long to be printed whole: `width` of its characters are, and `text` is the last of them."""
    return f"{begins.ljust(width - len(text), '.')}{text} and more"


def _marked_files(name: str, text: str) -> tuple[dict[str, str], dict[str, str]]:
    """The files that are committed, and those that the change leaves: a reader outside the change, code that does not
    parse, other line ends, letters of a wrong encoding, a binary file, removed assertions, a test switched off."""
    off, one, two = (
        f"{_cut_behind(text, f'{begins}  # ', _TEST_CUT)}\n"
        for begins in ("@pytest.mark.skip", "assert 1", "assert 2")
    )
    gone = "    assert gone == 2\n"
    committed = {
        f"src/reader{name}.py": "from app import alpha\n\nREAD = alpha(1)\n",
        f"src/body{name}.py": "def body_one(x):\n    return x\n",
        f"src/broken{name}.py": "def broken_one(:\n    return 1\n",
        f"src/kept{name}.py": "KEPT = 1\n",
        f"src/looked{name}.py": "LOOKED = 1\n",
        f"src/idle{name}.py": "IDLE = 1\n",
        f"tests/test_m{name}.py": f"def test_m():\n    {one}    y = 2\n",
        f"tests/test_from{name}.py": f"{off}def test_from():\n{gone}",
        f"tests/test_to{name}.py": "def test_to():\n    assert 1 == 1\n",
        f"tests/test_gone{name}.py": "def test_gone():\n    assert 3 == 3\n",
        f"data/one.t{name}": "1\n",
        f"mixed{name}.cfg": "one\r\ntwo\r\n",
        f"turned{name}.cfg": "one\r\ntwo\r\n",
        f"words{name}.md": "cup\n",
    }
    left = {
        "src/app.py": "def alpha(x, y):\n    return x\n",
        f"src/body{name}.py": "def body_one(x):\n    return x + 1\n",
        f"src/broken{name}.py": "def broken_one(:\n    return 2\n",
        f"src/kept{name}.py": "KEPT = 2\n",
        f"src/looked{name}.py": "LOOKED = 2\n",
        f"src/new{name}.py": "NEW = 1\n",
        f"tests/test_m{name}.py": f"{off}{off}def test_m():\n    {two}",
        f"tests/test_from{name}.py": "def test_from():\n    pass\n",
        f"tests/test_to{name}.py": f"def test_to():\n    assert 1 == 1\n{gone}",
        f"data/two.t{name}": "1\r\n",
        f"mixed{name}.cfg": "one\r\ntwo\r\nthree\n",
        f"turned{name}.cfg": "one\ntwo\n",
        f"words{name}.md": "caf\u00c3\u00a9\n",
        f"blob{name}.bin": "\0",
        f"alone{name}.xyz": "1\n",
        f"cache{name}/note.py": "1\n",
    }
    return committed, left


def _marked_plan(name: str, text: str) -> str:
    """A plan whose lines reach each thing that the script says of a plan."""
    planned = ("src/app.py", f"src/body{name}.py", f"src/broken{name}.py")
    planned += (f"src/new{name}.py", "tests/", f"tests/test_none{name}.py")
    other = (f"cache{name}/", f"../above{name}.py", f"SRC/idle{name}.py")
    linked = (f"in{name}/idle{name}.py", f"out{name}/a.py")
    return "".join(
        f"{line}\n"
        for line in (
            *(f"- `{path}`" for path in (*planned, *other, *linked)),
            _cut_behind(text, "only ", _PLAN_CUT),
            _cut_behind(text, f"- `src/looked{name}.py` (read only) ", _PLAN_CUT),
            "Files NOT to modify:",
            f"- `src/kept{name}.py`",
        )
    )


def _put(repo: Path, files: dict[str, str]) -> None:
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_bytes(text.encode())


def _runs_over_marked_names(folder: Path, name: str, text: str) -> list[_Run]:
    """Over one twin: with nothing changed, over the change, with a plan, and with a tip."""
    repo = _base_repo(folder / "repo")
    committed, left = _marked_files(name, text)
    _put(repo, committed)
    _write(repo / ".git" / "info" / "exclude", "/cache*/\n/svc*/\n")
    _commit(repo, "marked names")
    _git(repo, "tag", f"at{name}")
    plan, matrix = folder / f"plan{name}.txt", folder / f"matrix{name}.md"
    _write(plan, _marked_plan(name, text))
    _write(matrix, f"|---|---|\n| `src/{{x}}.py` a {text} b | c {text} d |\n")
    clean = _run(repo, "--base", f"at{name}")
    _put(repo, left)
    (repo / f"tests/test_gone{name}.py").unlink()
    _git(repo, "init", "-q", f"svc{name}")
    if sys.platform != "win32":  # making a link needs a right there
        _write(folder / "away" / "a.py", "AWAY = 1\n")
        (repo / f"in{name}").symlink_to("src")
        (repo / f"out{name}").symlink_to(folder / "away")
    given = ("--symbol", text, "--roots", ".", text, "--tests", "tests/", text)
    return [
        clean,
        _run(repo, *given, "--matrix", str(matrix)),
        _run(repo, "--plan", str(plan)),
        _run(repo, "--tip", f"at{name}"),
    ]


def test_what_a_terminal_acts_on_is_written_out_and_nothing_else_changes(
    tmp_path: Path,
) -> None:
    """Two repositories differ in the marks alone. What is printed over the one with ordinary letters is, with each mark
    written out, what is printed over the other: no name or line is left raw, a long line is cut before its characters
    are written out, and the script's own tabs and line ends stay."""
    ids = re.compile(r"\([0-9a-f]{7}\)|\b[0-9a-f]{40}\b")
    printed: list[str] = []
    for plain, raw in zip(
        _runs_over_marked_names(tmp_path / "letters", *_LETTERS),
        _runs_over_marked_names(tmp_path / "raw", *_RAW),
        strict=True,
    ):
        expected = ids.sub("ID", plain.result.stdout)
        assert _LETTERS[0] in expected, "control: the run prints a planted name"
        assert "\\" not in expected, "nothing is written out of ordinary text"
        for letters, written in zip(_LETTERS, _WRITTEN, strict=True):
            expected = expected.replace(letters, written)
        assert ids.sub("ID", raw.result.stdout).split("\n") == expected.split("\n")
        assert raw.result.returncode == plain.result.returncode
        printed += plain.lines
    for begins, ends in (
        *((sign, "...") for sign in ("\t@pytest", "- assert 1", "+ assert 2")),
        *((sign, '"') for sign in ('"only', '"- `src/looked')),
    ):
        cut = [x for x in printed if begins in x and f".{_LETTERS[1]}{ends}" in x]
        assert cut, f"control: a line is cut right behind its mark: {begins}"


def test_a_name_with_a_line_break_and_a_tab_prints_no_line_and_no_column_of_its_own(
    tmp_path: Path,
) -> None:
    """Windows takes neither in a file's name, and git holds such a name there too. So the file is one that the last
    commit has and the folder has not, on every system."""
    repo = _base_repo(tmp_path / "repo")
    _git(repo, "config", "core.protectNTFS", "false")  # else git passes over the name
    blob = _git(repo, "rev-parse", "HEAD:src/app.py").strip()
    entry = f"100644 {blob}\ttests/test_\x1b[2J\ty\r\n== Summary ==.py\0"
    index = ["git", "update-index", "-z", "--add", "--index-info"]
    subprocess.run(index, cwd=repo, input=entry.encode(), check=True)
    _git(repo, "commit", "-q", "-m", "a name that no Windows folder holds")
    run = _run(repo)
    shown = r"tests/test_\x1b[2J\ty\r\n== Summary ==.py"
    assert f"D\t{shown}" in _section(run, 1), run.lines
    assert f"+0 -6\t{shown}" in _section(run, 2), run.lines
    told = _not_checked(run)
    assert len(told) == 1 and told[0].endswith(f": {shown}"), told
    assert len([line for line in run.lines if line.startswith("== ")]) == 8, run.lines
    # Copied from there into a plan, it names the file.
    planned = _run(repo, "--plan", str(_plan_file(tmp_path, f"- `{shown}`")))
    assert _listed(planned) == {shown}, planned.lines


def test_a_path_told_with_an_escape_is_read_when_the_plan_is_corrected_so(
    tmp_path: Path,
) -> None:
    """`write A, not B` prints the control characters of A as their escapes. Followed to the end, it has every change
    read: of files in a list with a mark right behind it, of what lies in a folder, of what a pattern matches, and of
    files that git ignores."""
    odd = f"{_LETTERS[0]}\x9b31m\u202e"
    shown = rf"{_LETTERS[0]}\x9b31m\u202e"
    repo = _base_repo(tmp_path / "repo")
    _write(repo / ".git" / "info" / "exclude", "/src/kept*/\n")
    held = [f"src/one{odd}.py", f"src/two{odd}.py", f"src/in{odd}/a.py"]
    held += [f"src/by{odd}/b.py", f"top{odd}/e.py"]
    _put(repo, dict.fromkeys(held, "1\n"))
    _commit(repo, "names with a control character")
    changed = [*held, f"src/kept{odd}/c.py", f"src/kept{odd}/.d.js"]
    _put(repo, dict.fromkeys(changed, "2\n"))
    # In other letters where the disk ignores their case, else through a link.
    there = "SRC" if (repo / "SRC").exists() else "linked"
    if there == "linked":
        (repo / there).symlink_to("src")
    lines = (
        f"- {there}/one{odd}.py, {there}/two{odd}.py: one more line",
        f"- `{there}/in{odd}/`",
        f"- `{there}/by{odd}/*.py`",
        f"- `{there}/kept{odd}/c.py`",
        f"- `{there}/*{odd}/*.js`",
        f"- `top{odd}`",  # as git spells it, so this one is only copied
    )
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    told = re.findall(r"`([^`]+)`, not `([^`]+)`", "".join(_not_checked(run)))
    assert run.result.returncode == 2 and len(told) == 6, run.lines
    corrected = "\n".join(lines).replace(odd, shown)
    for right, wrong in told:
        corrected = corrected.replace(wrong, right)
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).as_posix()
    for start, folder in (("", repo), ("./", repo / "src"), (f"{top}/", repo)):
        plan = corrected.replace("src/", f"{start}src/")
        run = _run(folder, "--plan", str(_plan_file(tmp_path, plan)))
        assert _listed(run) == {path.replace(odd, shown) for path in changed}, run.lines
        assert "in plan, not changed (0): none" in run.lines, run.lines
        assert run.result.returncode == 0, run.lines


def test_a_path_typed_with_backslashes_is_not_taken_for_an_escape(
    tmp_path: Path,
) -> None:
    """`src\\new_feature.py` holds what a line break is printed as, and the second path is, as text, what the name of
    another changed file is printed as. The last three hold an escape that no name in git's list is printed with: of a
    letter, of a NUL and of a lone surrogate."""
    repo = _base_repo(tmp_path / "repo")
    _do_task(repo)
    _put(repo, dict.fromkeys(("src/x9b31m.py", "src\x9b31m.py", "srcA.py"), "1\n"))
    there = (r"- `src\new_feature.py`", r"- src\x9b31m.py: a line")
    absent = (r"src\table.py", r"src\x41.py", r"src\x00/*.py", r"src\ud800/*.py")
    lines = (*there, *(f"- `{path}`" for path in absent))
    run = _run(repo, "--plan", str(_plan_file(tmp_path, *lines)))
    assert _listed(run) == {"src/new_feature.py", "src/x9b31m.py"}, run.lines
    idle = ", ".join(sorted(path.replace("\\", "/") for path in absent))
    assert f"in plan, not changed (4): {idle}" in run.lines, run.lines


def test_an_argument_that_is_refused_has_its_control_characters_written_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTHONUTF8", "1")  # so that the error output takes the letters
    refused = _run(tmp_path, f"src/{_LETTERS[0]}\x1b[2J\nx.py").result
    assert (refused.returncode, refused.stdout) == (2, "")
    said = rf"error: unrecognized arguments: src/{_LETTERS[0]}\x1b[2J\nx.py"
    assert refused.stderr.endswith(f"{said}\n"), refused.stderr


def test_a_message_of_several_lines_that_git_prints_stands_on_one_and_can_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git's own tests ask with this variable for a folder that another user owns. The message ends in a command to
    copy, so its line ends are blanks here and no escapes."""
    repo = _base_repo(tmp_path / "repo")
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    told = _not_checked(_run(repo))
    assert len(told) == 1 and "detected dubious ownership" in told[0], told
    assert " call: git config --global --add safe.directory " in told[0], told
    assert r"\n" not in told[0], told


def test_a_message_of_gits_that_fails_no_run_is_written_out_too(tmp_path: Path) -> None:
    """Only `git grep` reads this setting, and git quotes its value. The one name searched is that of a changed body,
    so the line is a plain one and no NOT CHECKED."""
    repo = _base_repo(tmp_path / "repo")
    _git(repo, "config", "grep.lineNumber", f"{_LETTERS[0]}\x9b2J")
    beta = "def alpha(x):\n    return x\n\n\ndef beta():\n    return 2\n"
    _write(repo / "src" / "app.py", beta)
    run = _run(repo)
    told = [line for line in run.lines if "derived name(s) failed" in line]
    assert len(told) == 1 and told[0].startswith("dependents: "), run.lines
    assert rf"{_LETTERS[0]}\x9b2J" in told[0], told
