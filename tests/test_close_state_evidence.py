"""A close that says yes, and the pieces that it rests on taken away: each has words of its own in the answer.

One finished task is built once, with everything that a close looks at: two commits, a reader's report, a
list of faults, a recorded check, a lesson, the push. Each case takes pieces out of a copy and runs the
closing command. On 2027-01-01 89 pieces were taken away, one at a time. Two that a reader of the answer has
to know of went without a word, and both have cases here: all that a second reader wrote beside the verdict,
and a changed file that the call does not name. Of the others one of each kind is here, those with independent
words in one close, because each close costs about two seconds.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest
from test_gate_run import end, started
from test_settings import CLOSE_STATE, git, write

SLUG = "mean-of-rows"  # the one that the helpers of test_gate_run.py record for
READER = f".ai/tmp/readers/{SLUG}.md"
FAULTS = f".ai/tmp/faults/{SLUG}.md"
LESSONS = f".ai/learnings/{SLUG}.md"
CHECK = "python -m pytest tests/"
HOOK = ".githooks/pre-commit"
TASK = ("src/mean.py", "tests/test_mean.py", HOOK)
WHEN = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d")
PASSED = f"Reader: pass ({READER})"
NAMES_NONE = f"{PASSED}, but the report names none of the changed files: what was read?"


def surroundings(folder: Path, patch: pytest.MonkeyPatch) -> None:
    """An empty home folder, a name for the commits, and no repository looked for above `folder`."""
    (folder / "home").mkdir(exist_ok=True)
    for name in ("HOME", "USERPROFILE"):
        patch.setenv(name, str(folder / "home"))
    for role in ("AUTHOR", "COMMITTER"):
        patch.setenv(f"GIT_{role}_NAME", "fixture")
        patch.setenv(f"GIT_{role}_EMAIL", "fixture@example.invalid")
    patch.setenv("GIT_CEILING_DIRECTORIES", str(folder))


def commit(root: Path, message: str) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return git(root, "rev-parse", "HEAD").strip()


def push(root: Path) -> None:
    """What a push leaves on this computer."""
    git(root, "update-ref", "refs/remotes/origin/fix/mean", "HEAD")


def build(root: Path) -> None:
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    for path, text in {
        "AGENTS.md": f"# Rules\n\n## Commands\n\n```bash\n# tests\n{CHECK}\n```\n\nOpen faults: hold\n"
        "Prompt folders: texts/\n",
        ".ai/README.md": "kit files\n",
        ".gitignore": ".ai/tmp/\n",
        "src/mean.py": "def mean(rows):\n    return sum(rows) / len(rows)\n",
        "src/other.py": "b = 1\n",
        "texts/help.txt": "Answer.\n",
        "tests/test_mean.py": "def test_mean():\n    assert True\n",
    }.items():
        write(root / path, text)
    commit(root, "start")
    remote = "refs/remotes/origin/"
    git(root, "update-ref", f"{remote}main", "HEAD")
    git(root, "symbolic-ref", f"{remote}HEAD", f"{remote}main")
    git(root, "switch", "-q", "-c", "fix/mean")
    write(
        root / "src/mean.py",
        "def mean(rows):\n    return sum(rows) / len(rows) if rows else 0\n",
    )
    write(root / "tests/test_mean.py", "def test_no_rows():\n    assert True\n")
    write(root / HOOK, "#!/bin/sh\nexec python -m pytest\n")
    work = commit(root, "no rows give 0")
    write(
        root / LESSONS,
        "## Common Pitfalls\n\n### [2027-01-01] A mean of no rows stops the report\n"
        f"- **Context**: {SLUG}\n",
    )
    lesson = commit(root, "a lesson")
    push(root)
    output = root.parent / "output.txt"
    started(root, output, CHECK)
    write(output, "1 passed\n")
    assert end(root, output).returncode == 0
    write(
        root / FAULTS,
        "Searched: the plan, the reader's report\n"
        f"Read by: {work[:12]} the reader, {lesson[:12]} the reader\n"
        f"- fixed {work[:12]} | an empty table stopped the report\n",
    )
    write(
        root / READER,
        "src/mean.py: run with no rows, one row and a text. The hook and the test: read.\n\nVerdict: pass\n",
    )
    later = (root / HOOK).stat().st_mtime + 60
    os.utime(root / READER, (later, later))


@pytest.fixture(scope="module")
def finished(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The folder that holds the finished task. Nobody writes into it: each case takes a copy."""
    folder = tmp_path_factory.mktemp("finished")
    with pytest.MonkeyPatch.context() as patch:
        surroundings(folder, patch)
        build(folder / "work")
    yield folder


@pytest.fixture
def root(
    finished: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    surroundings(tmp_path, monkeypatch)
    shutil.copytree(finished / "work", tmp_path / "work")
    yield tmp_path / "work"


def close(root: Path, *flags: str) -> list[str]:
    """Every line of a finished close, each time of day written as <when>."""
    command = [sys.executable, "-B", str(CLOSE_STATE), "--slug", SLUG, "--no-fetch"]
    done = subprocess.run(
        [*command, *(flags or ("--paths", *TASK)), "--finished"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    return [WHEN.sub("<when>", line) for line in done.stdout.splitlines()]


def rewrite(path: Path, change: Callable[[str], str]) -> None:
    """A new text with the old time: what is tried is the missing piece and not the file's age."""
    was = path.stat()
    old = path.read_text("utf-8")
    new = change(old)
    assert new != old, path
    write(path, new)
    os.utime(path, ns=(was.st_atime_ns, was.st_mtime_ns))


def cut(path: str, piece: str) -> Callable[[Path], None]:
    """Takes the lines of a file that hold `piece` away."""

    def change(root: Path) -> None:
        rewrite(
            root / path,
            lambda text: "".join(
                line for line in text.splitlines(keepends=True) if piece not in line
            ),
        )

    return change


def record(root: Path) -> Path:
    return next((root / ".ai/tmp/checks" / SLUG).glob("*.json"))


def drop_exit(root: Path) -> None:
    def change(text: str) -> str:
        held = json.loads(text)
        del held["exit"]
        return json.dumps(held)

    rewrite(record(root), change)


def unpush(root: Path) -> None:
    git(root, "update-ref", "-d", "refs/remotes/origin/fix/mean")


def drop_the_commit_of_a_fault(root: Path) -> None:
    rewrite(
        root / FAULTS, lambda text: re.sub(r"- fixed [0-9a-f]{12}", "- fixed", text)
    )


def test_the_whole_evidence_gives_a_yes_and_no_question(root: Path) -> None:
    lines = close(root)
    assert lines[:4] == [
        f"Checks: passed: {CHECK} (1 passed; <when>)",
        "Checks: every check that AGENTS.md marks stands above (1 of its 1 commands; "
        "the records are the session's own)",
        PASSED,
        "Faults: none open, 1 ended",
    ]
    assert lines[4].startswith("Read by: ")
    assert lines[5:] == [
        f"Safe to close: yes - finished; pushed (cached, not fetched); 1 lesson(s) for {SLUG} "
        "in .ai/learnings.md and .ai/learnings/"
    ]


# The pieces of one close, and the words that each has in its answer.
TAKEN: dict[str, tuple[list[Callable[[Path], object]], list[str]]] = {
    "the verdict, a fault's commit and the commit of an edit": (
        [
            cut(READER, "Verdict"),
            drop_the_commit_of_a_fault,
            lambda root: write(root / "src/mean.py", "mean = None\n"),
        ],
        [
            f"Reader: no verdict in {READER}",
            "Faults: 1 open: fixed | an empty table",
            "Safe to close: no - the fresh reader's pass is missing; 1 open fault; "
            "1 uncommitted task path(s): src/mean.py; ",
        ],
    ),
    "the report and the list of faults": (
        [lambda root: (root / READER).unlink(), lambda root: (root / FAULTS).unlink()],
        [
            f"Reader: owed (hooks: {HOOK}) by a fresh agent, no report at {READER}",
            f"Faults: no list at {FAULTS}: ",
            "Safe to close: no - the fresh reader's pass is missing; no list of open faults; ",
        ],
    ),
    "how the check ended, the lesson and the push": (
        [drop_exit, cut(LESSONS, "### ["), unpush],
        [
            f"Checks: no result: {CHECK} ",
            "Safe to close: yes - finished; a recorded check failed or has no result; "
            f"fix/mean has no upstream, not pushed (cached, not fetched); 0 lesson(s) for {SLUG} ",
        ],
    ),
    "the record of the check, and all that stands beside the verdict": (
        [lambda root: record(root).unlink(), cut(READER, "mean.py")],
        [f"Checks: no record of {CHECK} ", NAMES_NONE, "Safe to close: yes - "],
    ),
}


@pytest.mark.parametrize("pieces", TAKEN)
def test_each_piece_that_is_gone_has_words_of_its_own(root: Path, pieces: str) -> None:
    take, words = TAKEN[pieces]
    for each in take:
        each(root)
    lines = close(root)
    for said in words:
        assert any(line.startswith(said) for line in lines), (said, lines)


@pytest.fixture(scope="module")
def close_state() -> Iterator[ModuleType]:
    """The script as a module, for the function that reads a report and asks no git."""
    name = "close_state_for_its_evidence"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            sys, "path", [str(CLOSE_STATE.parent), *sys.path]
        )  # its neighbours
        spec = importlib.util.spec_from_file_location(name, CLOSE_STATE)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        patch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        yield module


@pytest.mark.parametrize(
    ("said", "line"),
    [
        ("src/mean.py: read.\n\nVerdict: pass\n", PASSED),
        ("SRC\\MEAN.PY: read.\n\nVerdict: pass\n", PASSED),
        ("The changed test_mean.py was read.\n\nVerdict: pass\n", PASSED),
        ("Verdict: pass\n", NAMES_NONE),
        ("src/other.py: read.\n\nVerdict: pass\n", NAMES_NONE),
        (
            'I had no time.\n\nWaived: "ship it" (2027-01-01)\n',
            'Reader: waived by a person: "ship it" (2027-01-01)',
        ),
    ],
)
def test_a_pass_says_so_when_its_report_names_no_changed_file(
    close_state: ModuleType, tmp_path: Path, said: str, line: str
) -> None:
    changed = [(name, write(tmp_path / name, "1\n")) for name in TASK[:2]]
    report = write(tmp_path / "report.md", said)
    os.utime(report, (2**31, 2**31))
    finish = close_state.Finished([], changed=changed)
    answer = [line], None, "finished"
    assert close_state.reader_state(finish, report, READER) == answer


def test_a_pass_over_no_known_file_is_a_plain_pass(
    close_state: ModuleType, tmp_path: Path
) -> None:
    """Where every task path is a lesson, the close knows of no changed file."""
    report = write(tmp_path / "report.md", "Verdict: pass\n")
    finish = close_state.Finished([])
    assert close_state.reader_state(finish, report, READER)[0] == [PASSED]


def question(root: Path, *flags: str) -> str | None:
    """The line on changed files that no task path names, without the commit; the answer stays yes."""
    lines = close(root, *flags)
    asked = [line for line in lines if "Not in --paths" in line]
    assert len(asked) <= 1, lines
    assert lines[-1].startswith("Safe to close: yes - "), lines[-1]
    if not asked:
        return None
    reader = next(
        at for at, line in enumerate(lines) if line.startswith(("Reader", "Faults"))
    )
    assert lines.index(asked[0]) < reader, lines
    return re.sub(r"changed since [0-9a-f]{8}:", "changed since <base>:", asked[0])


WITHOUT_THE_HOOK = ("--paths", "src/mean.py", "tests/test_mean.py")
ONE = "Whose is it? If it is this task's, name it and run this again"
MORE = "Whose are they? If they are this task's, name them and run this again"
EARLIER = "; for earlier work give --base <commit before this task>"
SINCE = "Not in --paths, changed since <base>: "


def test_a_changed_file_that_calls_for_a_reader_and_is_in_no_task_path_is_asked_about(
    root: Path,
) -> None:
    assert question(root, *WITHOUT_THE_HOOK) == f"{SINCE}{HOOK} (hooks). {ONE}{EARLIER}"
    base = git(root, "rev-parse", "HEAD~2").strip()
    assert (
        question(root, *WITHOUT_THE_HOOK, "--base", base)
        == f"{SINCE}{HOOK} (hooks). {ONE}"
    )


def test_an_ordinary_file_and_one_below_a_named_folder_are_not_asked_about(
    root: Path,
) -> None:
    write(root / "src/other.py", "b = 2\n")
    write(root / "src/new.py", "c = 3\n")
    write(root / "tests/fixtures/package.json", "{}\n")
    assert question(root, *WITHOUT_THE_HOOK, ".githooks") is None


def test_an_edit_that_nobody_committed_is_asked_about_and_gets_no_word_on_the_base(
    root: Path,
) -> None:
    with (root / "AGENTS.md").open("a", encoding="utf-8", newline="\n") as rules:
        rules.write("\nA rule of another session.\n")
    assert question(root) == f"{SINCE}AGENTS.md (text that agents follow). {ONE}"


def test_a_deleted_file_a_prompt_and_a_new_file_are_asked_about_too(root: Path) -> None:
    (root / HOOK).unlink()
    write(root / "texts/help.txt", "Answer in two sentences.\n")
    write(root / "Dockerfile", "FROM scratch\n")
    assert question(root, *WITHOUT_THE_HOOK) == (
        f"{SINCE}{HOOK} (hooks), texts/help.txt (text that agents follow), "
        f"Dockerfile (pipeline and deploy). {MORE}{EARLIER}"
    )


def test_on_a_long_branch_the_forgotten_file_stands_first_and_a_base_by_hand_leaves_the_rest_out(
    root: Path,
) -> None:
    """An earlier task brought three files of weightier kinds. In an order by kind they stood there at each
    later close, and the hook that this task forgot was only counted."""
    for path in ("src/login.py", "billing/prices.py", "migrations/1.sql"):
        write(root / path, "1\n")
    before = commit(root, "an earlier task")
    write(root / "src/other.py", "b = 2\n")
    write(root / ".husky/pre-push", "echo pushed\n")
    commit(root, "this task")
    push(root)
    os.utime(root / READER, (2**31, 2**31))
    asked = question(root, "--paths", "src/other.py")
    assert asked == (
        f"{SINCE}.husky/pre-push (hooks), billing/prices.py (money), migrations/1.sql "
        f"(a change of already stored data) and 2 more. {MORE}{EARLIER}"
    )
    asked = question(root, "--paths", "src/other.py", "--base", before)
    assert asked == f"{SINCE}.husky/pre-push (hooks). {ONE}"


def test_three_are_named_the_tasks_own_commit_first_then_what_nobody_committed_and_the_rest_counted(
    root: Path,
) -> None:
    write(root / "tests/conftest.py", "collect_ignore = ['test_mean.py']\n")
    write(root / "billing/on\x7fsave.py", "price = 1\n")
    write(root / "hooks/on-save", "echo saved\n")
    commit(root, "three more")
    push(root)
    with (root / "AGENTS.md").open("a", encoding="utf-8", newline="\n") as rules:
        rules.write("\nA rule of another session.\n")
    assert question(root, *WITHOUT_THE_HOOK) == (
        f"{SINCE}{HOOK} (hooks), AGENTS.md (text that agents follow), billing/on\\x7fsave.py "
        f"(money) and 2 more. {MORE}{EARLIER}"
    )


def test_each_repository_of_a_close_has_its_own_question(root: Path) -> None:
    """One that lies below the first. What is named is its file, and never the hook that was deleted in the
    folder `hooks`, which a task path names. So too where the first repository cannot be measured."""
    web = root / "web"
    web.mkdir()
    git(web, "init", "-q", "-b", "main")
    write(web / "page.js", "1\n")
    write(web / "hooks/on-save", "echo saved\n")
    commit(web, "start")
    remote = "refs/remotes/origin/"
    git(web, "update-ref", f"{remote}main", "HEAD")
    git(web, "symbolic-ref", f"{remote}HEAD", f"{remote}main")
    write(web / "page.js", "2\n")
    (web / "hooks/on-save").unlink()
    write(web / ".github/workflows/ci.yml", "on: push\n")
    commit(web, "a page and its check")
    git(web, "update-ref", f"{remote}fix/page", "HEAD")
    os.utime(root / READER, (2**31, 2**31))
    asked = question(root, "--paths", *TASK, "web/page.js", "web/hooks")
    named = "web/.github/workflows/ci.yml (pipeline and deploy)"
    assert asked == f"{SINCE}{named}. {ONE}{EARLIER}"
    git(root, "symbolic-ref", "--delete", f"{remote}HEAD")
    groups = ("--repo", str(root), "--paths", *TASK, "--repo", str(web), "--paths")
    assert question(root, *groups, "page.js", "hooks") == asked


def test_without_a_base_or_with_a_spec_nothing_is_asked(root: Path) -> None:
    git(root, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
    assert question(root, *WITHOUT_THE_HOOK) is None
    git(
        root,
        "symbolic-ref",
        "refs/remotes/origin/HEAD",
        "refs/remotes/origin/main",
    )
    write(root / ".specs" / SLUG / "spec.md", "# A spec\n")
    assert question(root, *WITHOUT_THE_HOOK) is None
