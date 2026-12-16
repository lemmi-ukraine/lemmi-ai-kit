"""`lint body FILE` reads a pull request's text before it is posted, and is report-only.

It runs the real CLI over body files in `tmp_path`, against a real `git init` repository whose git
folder holds (or lacks) the clone's body deny list, `info/pr-body-deny-list`. What it reports, by
class id: `literal-newline` (a backslash and an `n` outside a code fence), `name` (a line of the
deny list found in the body), `role-word` (a role or relationship word on a line that also holds a
feedback verb) and `attribution` (an attribution line, only with `--no-attribution`). Each case
reads the class id and the line number, never a sentence: the report's wording is not pinned.

WHAT KEEPS IT HONEST. Every class is fired at a body that holds it and then at the same body with
the class removed, which must be clean; a missing list reads NOT CHECKED, never a clean pass; and
each stop that is exit 2 is read by what it names, because argparse's own refusal of an unknown
target is exit 2 too and would pass a bare exit-code check on the tree before the target existed.

PRIVATE TEXT. A test of this check needs the texts it forbids. None is written whole in this file:
the names are synthetic words joined at run time, the role words and the attribution lines are
built from fragments (`|` marks a cut that `_join` removes), and the report must never quote a
name or a body line, which the name case asserts.
"""

import re
import subprocess
from pathlib import Path
from typing import NamedTuple

import pytest

from lemmi_ai_kit.cli import main

_LIST = Path("info") / "pr-body-deny-list"
_FINDING_RE = re.compile(r"^line (\d+): ([a-z-]+)\b")
_READ_RE = re.compile(r"^read: (\d+) lines?, (\d+) inside code fences?$")
_NAMES_RE = re.compile(r"^names: (NOT CHECKED|checked (\d+) names?)\b")


def _join(text: str) -> str:
    return text.replace("|", "")


_NAME = _join("zq|vexil")
_OTHER_NAME = _join("plor|bax")
_ROLE_WORDS = tuple(
    _join(word)
    for word in (
        "col|league",
        "man|ager",
        "team|mate",
        "cli|ent",
        "cus|tomer",
        "consul|tant",
        "fri|end",
        "for|mer",
    )
)
_FEEDBACK_VERBS = ("reviewed", "suggested", "reported", "asked", "feedback")
_TRAILER = _join("Co-Auth|ored-By: A Person <person@example.invalid>")
_GENERATED = _join("🤖 Gener|ated with [Cla|ude Code](https://example.invalid/tool)")
_CODEX_TRAILER = _join("co-auth|ored-by: Cod|ex <noreply@example.invalid>")
_NEWLINE = "\\" + "n"


class Run(NamedTuple):
    code: int
    out: list[str]


def _git(folder: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Body lint",
            "-c",
            "user.email=lint@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=folder,
        check=True,
        capture_output=True,
        timeout=60,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A clone with no body deny list."""
    folder = tmp_path / "clone"
    folder.mkdir()
    _git(folder, "init", "-q")
    return folder.resolve()


def _list_path(repo: Path) -> Path:
    return repo / ".git" / _LIST


def _write_list(repo: Path, *lines: str) -> Path:
    path = _list_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    return path


def _body(tmp_path: Path, *lines: str, newline: str = "\n") -> Path:
    path = tmp_path / "body.md"
    path.write_bytes("".join(line + newline for line in lines).encode("utf-8"))
    return path


def _lint(
    capsys: pytest.CaptureFixture[str], repo: Path, body: Path | str, *flags: str
) -> Run:
    """`lint body`, as the CLI runs it. A parser refusal fails the test with argparse's own text
    instead of returning its exit 2, which would read as a stop this check made."""
    capsys.readouterr()
    try:
        code = main(["lint", "body", str(body), *flags, "--project", str(repo)])
    except SystemExit as stop:
        pytest.fail(
            f"the parser refused the command (exit {stop.code}): "
            f"{capsys.readouterr().err.strip()}"
        )
    return Run(code, capsys.readouterr().out.splitlines())


def _findings(out: list[str]) -> dict[int, list[str]]:
    found: dict[int, list[str]] = {}
    for line in out:
        match = _FINDING_RE.match(line)
        if match:
            found.setdefault(int(match[1]), []).append(match[2])
    return found


def _names_line(out: list[str]) -> str:
    found = [line for line in out if _NAMES_RE.match(line)]
    assert len(found) == 1, out
    return found[0]


def _stop_names(out: list[str], *words: str) -> None:
    """A stop of exit 2 says what it could not read, and is not the parser's refusal."""
    text = "\n".join(out)
    assert text.strip(), (
        "a stop that prints nothing says nothing about what it could not read"
    )
    assert "invalid choice" not in text and "usage:" not in text, out
    for word in words:
        assert word in text, (word, out)


# TC-06a: a literal backslash-n outside a fence is reported, inside one it is not; exit 0.
@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_a_literal_newline_is_found_outside_a_code_fence_only(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path, fence: str
) -> None:
    body = _body(
        tmp_path,
        "Summary",
        f"first{_NEWLINE}second",
        "",
        f"{fence}text",
        f"inside{_NEWLINE}the fence",
        fence,
        f"after{_NEWLINE}the fence",
    )
    run = _lint(capsys, repo, body)
    assert run.code == 0, run.out
    assert _findings(run.out) == {2: ["literal-newline"], 7: ["literal-newline"]}
    read = [m for line in run.out if (m := _READ_RE.match(line))]
    assert [(m[1], m[2]) for m in read] == [("7", "3")], run.out


# TC-06a, the control: the same body with the sequence turned into a real line break is clean.
def test_the_body_without_the_sequence_is_clean(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(
        tmp_path,
        "Summary",
        "first",
        "second",
        "A tab \\t, a lone backslash \\ and a\\b are not the sequence.",
        "```",
        "inside",
        "```",
    )
    run = _lint(capsys, repo, body)
    assert run.code == 0 and _findings(run.out) == {}, run.out


# TC-06a: a fence is closed only by a line of its own character, as long as its opening and with
# nothing after it, and a body with Windows line ends is read line for line.
def test_only_a_matching_closing_line_closes_a_fence(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    lines = (
        "````",
        "```",
        "~~~~",
        f"still{_NEWLINE}inside",
        "```` not a closer",
        f"still{_NEWLINE}here",
        "````",
        f"outside{_NEWLINE}again",
    )
    run = _lint(capsys, repo, _body(tmp_path, *lines))
    assert _findings(run.out) == {8: ["literal-newline"]}, run.out
    crlf = _lint(capsys, repo, _body(tmp_path, *lines, newline="\r\n"))
    assert _findings(crlf.out) == {8: ["literal-newline"]}, crlf.out


# TC-06a: a backtick run that holds a backtick later on its line is a code span, not a fence, and
# a fence nested in a list item, however far it is indented, is one.
def test_what_opens_a_fence_and_what_does_not(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    span = _body(tmp_path, f"```a``` has a{_NEWLINE}b", f"next{_NEWLINE}line")
    run = _lint(capsys, repo, span)
    assert _findings(run.out) == {1: ["literal-newline"], 2: ["literal-newline"]}
    two = _body(tmp_path, "``", f"plain{_NEWLINE}line")
    run = _lint(capsys, repo, two)
    assert _findings(run.out) == {2: ["literal-newline"]}, run.out
    nested = _body(
        tmp_path,
        "1. A step",
        "",
        "      ```sh",
        f"      inside{_NEWLINE}the item",
        "      ```",
        f"after{_NEWLINE}it",
    )
    run = _lint(capsys, repo, nested)
    assert _findings(run.out) == {6: ["literal-newline"]}, run.out


def test_a_fence_that_never_closes_holds_the_rest_and_the_report_says_so(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(tmp_path, f"one{_NEWLINE}two", "```", f"three{_NEWLINE}four", "five")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {1: ["literal-newline"]}, run.out
    read = [m for line in run.out if (m := _READ_RE.match(line))]
    assert [(m[1], m[2]) for m in read] == [("4", "3")], run.out


# TC-06b: a name from the clone's body deny list is reported by line and class, exit 0, and the
# report quotes neither the name nor the line. TC-08's twin: the list is read from the git folder.
def test_a_name_from_the_list_is_reported_and_never_quoted(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _NAME, _OTHER_NAME.title())
    body = _body(
        tmp_path,
        "Summary",
        f"This was written for {_NAME.upper()} last week.",
        "A clean line.",
        f"and {_OTHER_NAME}",
    )
    run = _lint(capsys, repo, body)
    assert run.code == 0, run.out
    assert _findings(run.out) == {2: ["name"], 4: ["name"]}, run.out
    assert re.fullmatch(r"names: checked 2 names from .*", _names_line(run.out))
    text = "\n".join(run.out).lower()
    assert _NAME not in text and _OTHER_NAME not in text, run.out
    assert "last week" not in text, run.out


# TC-06b, the control: the same body with the names taken out is clean, with the list read.
def test_the_body_without_the_names_is_clean_with_the_list_read(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _NAME, _OTHER_NAME)
    run = _lint(capsys, repo, _body(tmp_path, "Summary", "A clean line."))
    assert run.code == 0 and _findings(run.out) == {}, run.out
    assert _names_line(run.out).startswith("names: checked 2 names"), run.out


# TC-06b: a blank line of the list names nothing (a blank literal would match every line), and a
# `#` line is a comment, so a body that only holds the comment's words is clean.
def test_blank_and_comment_lines_of_the_list_name_nothing(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, "", "# consumer names", "   ", f"  {_NAME}  ")
    body = _body(
        tmp_path,
        "A consumer names line.",
        "# consumer names",
        f"x {_NAME}",
        "three   spaces",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {3: ["name"]}, run.out
    assert _names_line(run.out).startswith("names: checked 1 name "), run.out


# TC-06b: the list lives in the common git folder, so a linked worktree reads its main clone's.
def test_a_linked_worktree_reads_the_lists_of_its_main_clone(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _git(repo, "commit", "-q", "--allow-empty", "-m", "Synthetic base")
    worktree = tmp_path / "side"
    _git(repo, "worktree", "add", "-q", str(worktree), "-b", "side")
    body = _body(tmp_path, f"x {_NAME}")
    without = _lint(capsys, worktree.resolve(), body)
    assert _names_line(without.out).startswith("names: NOT CHECKED"), without.out
    _write_list(repo, _NAME)
    run = _lint(capsys, worktree.resolve(), body)
    assert _findings(run.out) == {1: ["name"]}, run.out


# TC-06c: a role or relationship word is found only on a line that also holds a feedback verb,
# each of the words and each of the verbs, as whole words, in any case; exit 0.
@pytest.mark.parametrize("word", _ROLE_WORDS)
def test_each_role_word_is_found_beside_a_feedback_verb_only(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path, word: str
) -> None:
    body = _body(
        tmp_path,
        f"A {word.upper()} reviewed this.",
        f"A {word} wrote this.",
        "Someone reviewed this.",
    )
    run = _lint(capsys, repo, body)
    assert run.code == 0, run.out
    assert _findings(run.out) == {1: ["role-word"]}, run.out


@pytest.mark.parametrize("verb", _FEEDBACK_VERBS)
def test_each_feedback_verb_makes_a_role_word_a_finding(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path, verb: str
) -> None:
    word = _ROLE_WORDS[0]
    body = _body(tmp_path, f"The {word} {verb.capitalize()} it.", f"The {word} did.")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {1: ["role-word"]}, run.out


# TC-06c, the controls: a part of a longer word is no word, and the line without its role word or
# without its verb is clean.
def test_a_role_word_inside_a_longer_word_is_not_a_finding(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    word = _ROLE_WORDS[3]
    body = _body(
        tmp_path,
        f"The {word}ele reviewed it.",
        f"The un{word} reviewed it.",
        f"The {word} unreviewed it.",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {}, run.out


# TC-06d: with --strict the findings of TC-06a, TC-06b and TC-06c exit 1, a clean body exits 0.
def test_strict_turns_a_finding_into_exit_1(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _NAME)
    cases = {
        "literal-newline": f"a{_NEWLINE}b",
        "name": f"x {_NAME}",
        "role-word": f"The {_ROLE_WORDS[0]} asked.",
    }
    for kind, line in cases.items():
        run = _lint(capsys, repo, _body(tmp_path, line), "--strict")
        assert run.code == 1, (kind, run.out)
        assert [classes for classes in _findings(run.out).values()] == [[kind]]
        loose = _lint(capsys, repo, _body(tmp_path, line))
        assert loose.code == 0, (kind, loose.out)
    clean = _lint(capsys, repo, _body(tmp_path, "A clean line."), "--strict")
    assert clean.code == 0 and _findings(clean.out) == {}, clean.out


# TC-06e: no list is NOT CHECKED with its path, exit 0, and exit 2 with --strict when there is no
# finding; a finding still decides exit 1 under --strict, and the other classes still run.
def test_no_list_is_not_checked_and_never_a_clean_pass(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(tmp_path, "A clean line.")
    run = _lint(capsys, repo, body)
    assert run.code == 0, run.out
    names = _names_line(run.out)
    assert names.startswith("names: NOT CHECKED"), run.out
    assert str(_list_path(repo)) in names, names
    strict = _lint(capsys, repo, body, "--strict")
    assert strict.code == 2, strict.out
    assert _names_line(strict.out).startswith("names: NOT CHECKED"), strict.out
    dirty = _body(tmp_path, f"a{_NEWLINE}b")
    found = _lint(capsys, repo, dirty, "--strict")
    assert found.code == 1, found.out
    assert _findings(found.out) == {1: ["literal-newline"]}, found.out
    assert _names_line(found.out).startswith("names: NOT CHECKED"), found.out


# TC-06e, the control: an empty list is a list that names nothing, which is checked and clean.
def test_an_empty_list_is_read_and_names_nothing(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo)
    run = _lint(capsys, repo, _body(tmp_path, f"x {_NAME}"), "--strict")
    assert run.code == 0 and _findings(run.out) == {}, run.out
    assert _names_line(run.out).startswith("names: checked 0 names"), run.out


# TC-07: an attribution line is a finding only with --no-attribution, and the other classes run
# without it. Each form is fired alone; the same body without the line is clean with the option.
_TOOLS = ("claude", "codex", "cursor", "copilot", "chatgpt", "gemini", "grok")


@pytest.mark.parametrize(
    "line",
    [
        _TRAILER,
        _GENERATED,
        _CODEX_TRAILER,
        *(_join(f"Gener|ated by {tool.title()}") for tool in _TOOLS),
    ],
)
def test_an_attribution_line_is_found_only_when_asked(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path, line: str
) -> None:
    body = _body(tmp_path, "Summary", "", line)
    asked = _lint(capsys, repo, body, "--no-attribution")
    assert asked.code == 0, asked.out
    assert _findings(asked.out) == {3: ["attribution"]}, asked.out
    default = _lint(capsys, repo, body)
    assert default.code == 0 and _findings(default.out) == {}, default.out
    strict = _lint(capsys, repo, body, "--strict", "--no-attribution")
    assert strict.code == 1, strict.out
    plain = _lint(capsys, repo, _body(tmp_path, "Summary"), "--no-attribution")
    assert _findings(plain.out) == {}, plain.out


def test_an_attribution_word_in_prose_is_not_an_attribution_line(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(
        tmp_path,
        "The table was generated with the new script.",
        "It reports who co-authored the change in a list.",
        _join("- Gener|ated with care by the author."),
        _join(
            "Note: a line with Co-Auth|ored-By: in it, or Gener|ated with Cla|ude, is no trailer."
        ),
    )
    run = _lint(capsys, repo, body, "--no-attribution")
    assert _findings(run.out) == {}, run.out


# TC-10: a body file that cannot be read is exit 2, naming the file; it is never a pass.
def test_a_missing_body_file_is_exit_2(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    run = _lint(capsys, repo, tmp_path / "no-such-body.md")
    assert run.code == 2, run.out
    _stop_names(run.out, "no-such-body.md")
    assert _findings(run.out) == {}, run.out
    strict = _lint(capsys, repo, tmp_path / "no-such-body.md", "--strict")
    assert strict.code == 2, strict.out


def test_a_folder_and_a_file_that_is_not_text_are_exit_2(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "a-folder"
    folder.mkdir()
    run = _lint(capsys, repo, folder)
    assert run.code == 2, run.out
    _stop_names(run.out, "a-folder")
    binary = tmp_path / "binary.md"
    binary.write_bytes(b"ok\n\xff\xfe\x00 not utf-8\n")
    run = _lint(capsys, repo, binary)
    assert run.code == 2, run.out
    _stop_names(run.out, "binary.md")


def test_an_empty_body_is_read_and_clean(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _NAME)
    path = tmp_path / "empty.md"
    path.write_bytes(b"")
    run = _lint(capsys, repo, path, "--strict", "--no-attribution")
    assert run.code == 0 and _findings(run.out) == {}, run.out
    read = [m for line in run.out if (m := _READ_RE.match(line))]
    assert [(m[1], m[2]) for m in read] == [("0", "0")], run.out


# AC-06: a deny list that cannot be read, and a git that cannot say where its folder is, are
# exit 2 naming what could not be read, with the other classes still reported.
def test_a_list_that_cannot_be_read_is_exit_2(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    path = _list_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xfe\x00 not utf-8\n")
    run = _lint(capsys, repo, _body(tmp_path, f"a{_NEWLINE}b"))
    assert run.code == 2, run.out
    _stop_names(run.out, "pr-body-deny-list")
    assert _findings(run.out) == {1: ["literal-newline"]}, run.out
    assert _names_line(run.out).startswith("names: NOT CHECKED"), run.out
    path.unlink()
    path.mkdir()
    run = _lint(capsys, repo, _body(tmp_path, "A clean line."))
    assert run.code == 2, run.out
    _stop_names(run.out, "pr-body-deny-list")


def test_a_folder_that_is_no_repository_is_exit_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    body = _body(tmp_path, "A clean line.")
    run = _lint(capsys, plain.resolve(), body)
    assert run.code == 2, run.out
    _stop_names(run.out, "git")
    assert _names_line(run.out).startswith("names: NOT CHECKED"), run.out
    dirty = _lint(capsys, plain.resolve(), _body(tmp_path, f"a{_NEWLINE}b"))
    assert dirty.code == 2 and _findings(dirty.out) == {1: ["literal-newline"]}
    strict = _lint(
        capsys, plain.resolve(), _body(tmp_path, f"a{_NEWLINE}b"), "--strict"
    )
    assert strict.code == 1, strict.out


def test_no_git_on_path_is_exit_2(
    capsys: pytest.CaptureFixture[str],
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PATH is an input the check reads: an empty folder stands for a machine without git."""
    empty = tmp_path / "empty-path"
    empty.mkdir()
    body = _body(tmp_path, "A clean line.")
    monkeypatch.setenv("PATH", str(empty))
    run = _lint(capsys, repo, body)
    assert run.code == 2, run.out
    _stop_names(run.out, "git")
    assert _names_line(run.out).startswith("names: NOT CHECKED"), run.out


# The command's own reading: a relative FILE resolves against the project root as `lint handoffs
# FILE` does, and git is asked about the project, not about the folder the command runs in.
def test_a_relative_file_resolves_against_the_project_and_git_asks_the_project(
    capsys: pytest.CaptureFixture[str],
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_list(repo, _NAME)
    (repo / "body.md").write_text(f"x {_NAME}\n", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    run = _lint(capsys, repo, "body.md")
    assert _findings(run.out) == {1: ["name"]}, run.out


# The target and its options belong to `lint body`: another target refuses them, and `lint all`
# does not run it.
@pytest.mark.parametrize("flag", ["--strict", "--no-attribution"])
def test_another_target_refuses_the_body_options(
    capsys: pytest.CaptureFixture[str], repo: Path, flag: str
) -> None:
    capsys.readouterr()
    code = main(["lint", "learnings", flag, "--project", str(repo)])
    out = capsys.readouterr().out
    assert code == 2, out
    assert flag in out and "body" in out, out


def test_lint_body_needs_a_file_and_refuses_the_options_of_other_targets(
    capsys: pytest.CaptureFixture[str], repo: Path
) -> None:
    capsys.readouterr()
    code = main(["lint", "body", "--project", str(repo)])
    out = capsys.readouterr().out
    assert code == 2 and "FILE" in out, out
    capsys.readouterr()
    code = main(
        ["lint", "body", "x.md", "--since", "2026-01-01", "--project", str(repo)]
    )
    out = capsys.readouterr().out
    assert code == 2 and "--since" in out, out


def test_lint_all_does_not_run_the_body_target(
    capsys: pytest.CaptureFixture[str], repo: Path
) -> None:
    capsys.readouterr()
    main(["lint", "all", "--project", str(repo)])
    out = capsys.readouterr().out
    assert not [line for line in out.splitlines() if line.startswith("read: ")], out
    assert "names:" not in out, out


# The report is ASCII whatever the folder's name holds: a console of a legacy code page must not
# crash on the path it prints.
def test_the_report_is_ascii_when_the_clone_folder_is_not(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = tmp_path / "klon-\u00e9\u4e2d"
    folder.mkdir()
    _git(folder, "init", "-q")
    run = _lint(capsys, folder.resolve(), _body(tmp_path, "A clean line."))
    assert run.code == 0, run.out
    assert _names_line(run.out).startswith("names: NOT CHECKED"), run.out
    assert all(line.isascii() for line in run.out), run.out
