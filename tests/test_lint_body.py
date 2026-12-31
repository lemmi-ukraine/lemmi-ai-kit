"""`lint body FILE` reads a pull request's text before it is posted, and is report-only.

It runs the real CLI over body files in `tmp_path`, against a real `git init` repository whose git
folder holds (or lacks) the clone's body deny list, `info/pr-body-deny-list`. What it reports, by
class id: `literal-newline` (a backslash and an `n` outside code: a fence, an indented block or an
inline code span), `name` (a line of the deny list found in the body), `role-word` (a role or
relationship word beside a feedback verb, on its line or in its sentence) and `attribution` (an
attribution line, only with `--no-attribution`). Each case reads the class id and the line
number, never a sentence: the report's wording is not pinned.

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
_READ_RE = re.compile(
    r"^read: (\d+) lines?, (\d+) inside code fences?(?:, (\d+) in indented code)?"
    r"(?:, (\d+) inline code spans?)?$"
)
_BOM = b"\xef\xbb\xbf"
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
_FEEDBACK_FORMS = (
    "review",
    "reviews",
    "reviewed",
    "reviewing",
    _join("revie|wer"),
    _join("revie|wers"),
    "suggest",
    "suggests",
    "suggested",
    "suggesting",
    "suggestion",
    "suggestions",
    "report",
    "reports",
    "reported",
    "reporting",
    "ask",
    "asks",
    "asked",
    "asking",
    "feedback",
)
_TRAILER = _join("Co-Auth|ored-By: A Person <person@example.invalid>")
_GENERATED = _join(
    "\N{ROBOT FACE} Gener|ated with [Cla|ude Code](https://example.invalid/tool)"
)
_CODEX_TRAILER = _join("co-auth|ored-by: Cod|ex <noreply@example.invalid>")
_WIDER_ATTRIBUTION = (
    _join("Gener|ated with: Cla|ude"),
    _join("Gener|ated using Cla|ude"),
    _join("Gener|ated using: Cod|ex Cli"),
    _join("Co-auth|ored-by Cla|ude"),
    _join("Co-auth|ored-by Cla|ude <noreply@example.invalid>"),
    _join("Co-auth|ored by: Cla|ude"),
    _join("Co-auth|ored by Cla|ude"),
)
_TWO_WORDS = (_join("Qor|van"), _join("Tes|sel"))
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


def _result_line(out: list[str]) -> str:
    found = [line for line in out if line.startswith("result:")]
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
    under_item = _body(
        tmp_path,
        "- An item",
        "   ```sh",
        f"   inside{_NEWLINE}the item",
        "   ```",
        f"after{_NEWLINE}it",
    )
    run = _lint(capsys, repo, under_item)
    assert _findings(run.out) == {5: ["literal-newline"]}, run.out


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
    _write_list(
        repo, "", "# consumer names", "   ", f"  {_NAME}  ", "  # indented comment"
    )
    body = _body(
        tmp_path,
        "A consumer names line.",
        "# consumer names",
        f"x {_NAME}",
        "three   spaces",
        "# indented comment",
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


def test_the_list_is_the_given_clones_whatever_repository_git_dir_names(
    capsys: pytest.CaptureFixture[str],
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Git sets `GIT_DIR` for a hook, and it wins over the folder git runs in: a hook of another
    repository read that one's list, so a body with a name of this clone's list was clean."""
    stranger = tmp_path / "stranger"
    stranger.mkdir()
    _git(stranger, "init", "-q")
    _write_list(stranger, _OTHER_NAME)
    _write_list(repo, _NAME)
    body = _body(tmp_path, f"x {_NAME}", f"x {_OTHER_NAME}")
    alone = _lint(capsys, repo, body)

    monkeypatch.setenv("GIT_DIR", str(stranger / ".git"))
    run = _lint(capsys, repo, body)

    assert _findings(run.out) == {1: ["name"]}, run.out
    assert run == alone


def test_a_list_not_found_names_a_git_dir_that_is_not_used(
    capsys: pytest.CaptureFixture[str],
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`GIT_DIR` may be the one way to a clone's own git folder, which looks like a hook that names
    another repository. The list in that folder is then not read, and the reason says why: in a
    folder that is no clone, and in one inside another clone, which has no list. The control is the
    same folder with a `.git` file that names the git folder."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    _write_list(repo, _NAME)
    git_dir = tmp_path / "apart.git"
    (repo / ".git").rename(git_dir)
    body = _body(tmp_path, f"x {_NAME}")
    said = "; GIT_DIR is set and is not used)"

    def run(*, git_dir_set: bool) -> tuple[int, bool]:
        with monkeypatch.context() as hook:
            if git_dir_set:
                hook.setenv("GIT_DIR", str(git_dir))
                hook.setenv("GIT_WORK_TREE", str(repo))
            done = _lint(capsys, repo, body)
        line = _names_line(done.out)
        assert line.startswith("names: NOT CHECKED ("), done.out
        return done.code, line.endswith(said)

    alone = [run(git_dir_set=each) for each in (False, True)]
    _git(tmp_path, "init", "-q")
    inside = [run(git_dir_set=each) for each in (False, True)]
    (repo / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(git_dir))
    named = _lint(capsys, repo, body)

    assert alone == [(2, False), (2, True)]
    assert inside == [(0, False), (0, True)]
    assert _findings(named.out) == {1: ["name"]}, named.out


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


@pytest.mark.parametrize("verb", _FEEDBACK_FORMS)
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
    assert "report-only" not in _result_line(clean.out), clean.out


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
    assert ".git/info/pr-body-deny-list" in names, names
    assert str(repo.parent) not in names, names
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
        *_WIDER_ATTRIBUTION,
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
        _join("Gener|ated using a script."),
        _join("Co-auth|ored-by the whole team."),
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


# The report is ASCII whatever the names of the folder and of the body file hold: a console of a
# legacy code page must not crash on a name it prints.
def test_the_report_is_ascii_when_the_clone_folder_is_not(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = tmp_path / "klon-\u00e9\u4e2d"
    folder.mkdir()
    _git(folder, "init", "-q")
    named = folder / "t\u00e9lo-\u4e2d.md"
    named.write_text("A clean line.\n", encoding="utf-8")
    run = _lint(capsys, folder.resolve(), named)
    assert run.code == 0, run.out
    assert _names_line(run.out).startswith("names: NOT CHECKED"), run.out
    assert run.out[0].startswith("lint body: t"), run.out
    assert all(line.isascii() for line in run.out), run.out


# --- fix round 1 ---------------------------------------------------------------------------------


# A: a list or a body saved with a UTF-8 byte order mark is read whole. The mark must not become part
# of the first list entry, nor keep a fence on line 1 from opening.
def test_a_list_saved_with_a_byte_order_mark_keeps_its_first_entry(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    path = _list_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_BOM + f"# a note\n{_NAME}\n{_OTHER_NAME}\n".encode())
    body = _body(tmp_path, f"x {_NAME}", f"y {_OTHER_NAME}", "write a note here")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {1: ["name"], 2: ["name"]}, run.out
    assert _names_line(run.out).startswith("names: checked 2 names"), run.out


def test_a_body_saved_with_a_byte_order_mark_still_opens_a_fence_on_line_1(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    path = tmp_path / "bom-body.md"
    path.write_bytes(_BOM + f"```\ninside{_NEWLINE}the fence\n```\n".encode())
    run = _lint(capsys, repo, path)
    assert _findings(run.out) == {}, run.out
    read = [m for line in run.out if (m := _READ_RE.match(line))]
    assert [(m[1], m[2]) for m in read] == [("3", "3")], run.out


# B: a name is found with separators and markup removed (whitespace, `_`, `-`, `*`, `~`, backticks),
# across the lines of one paragraph, and the finding is on the line where the match starts. A name of
# 6 or more letters and digits matches anywhere, a shorter one only at word edges.
def test_a_name_is_found_through_wraps_spaces_markup_and_separators(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    first, second = _TWO_WORDS
    _write_list(repo, f"{first} {second}")
    body = _body(
        tmp_path,
        "Summary",
        "",
        f"Written for {first}",
        f"{second} last week.",
        "",
        f"Double space: {first}  {second}",
        "",
        f"Markup: **{first}** {second}",
        "",
        f"Underscore: {first.lower()}_{second.lower()}",
        "",
        f"Hyphen: {first}-{second}",
        "",
        f"Joined: {first}{second}",
        "",
        f"Backticks: `{first}` `{second}`",
        "",
        f"Strike: ~~{first}~~ {second}",
        "",
        f"Apart: {first} and {second}.",
        "",
        f"One paragraph ends with {first}",
        "",
        f"{second} starts the next one.",
    )
    run = _lint(capsys, repo, body)
    expected = {3, 6, 8, 10, 12, 14, 16, 18}
    assert _findings(run.out) == {line: ["name"] for line in expected}, run.out
    assert "\n".join(run.out).lower().count(first.lower()) == 0, run.out


def test_a_name_inside_a_fenced_line_is_still_found(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _NAME)
    run = _lint(capsys, repo, _body(tmp_path, "```", f"x {_NAME}", "```"))
    assert _findings(run.out) == {2: ["name"]}, run.out


def test_a_name_found_twice_in_one_paragraph_is_reported_on_both_lines(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _NAME)
    run = _lint(capsys, repo, _body(tmp_path, f"x {_NAME}", "between", f"y {_NAME}"))
    assert _findings(run.out) == {1: ["name"], 3: ["name"]}, run.out


def test_a_list_entry_of_separators_only_is_no_name(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, "---", "***", "_ _", _NAME)
    body = _body(tmp_path, "a - b -- c", "***", f"x {_NAME}")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {3: ["name"]}, run.out
    assert _names_line(run.out).startswith("names: checked 1 name "), run.out


def test_a_short_name_is_found_at_word_edges_only(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _join("E|ve"))
    body = _body(
        tmp_path,
        "met Eve today",
        "every day",
        "I believe it",
        "(eve)",
        "Eve's plan",
        "",
        "Eve",
        "",
        "Evening",
        "EVEry",
    )
    run = _lint(capsys, repo, body)
    expected = {1: ["name"], 4: ["name"], 5: ["name"], 7: ["name"]}
    assert _findings(run.out) == expected, run.out


def test_a_name_of_six_letters_and_digits_matches_anywhere_a_shorter_one_does_not(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    six, five, dashed = _join("zor|vex"), _join("ylu|mb"), _join("ka-wo|-p")
    dotted = _join("ki.mo|.q")
    _write_list(repo, six, five, dashed, dotted)
    body = _body(
        tmp_path,
        f"x{six}y",
        f"x{five}y",
        f"x {five} y",
        "xkawopy",
        "x ka-wo-p y",
        "xki.mo.qy",
        "x ki.mo.q y",
    )
    run = _lint(capsys, repo, body)
    expected = {1: ["name"], 3: ["name"], 5: ["name"], 7: ["name"]}
    assert _findings(run.out) == expected, run.out


# C: role words in the plural and verbs in their inflections are found; a role word before or after
# the verb counts.
@pytest.mark.parametrize("word", _ROLE_WORDS)
def test_a_plural_role_word_is_found_beside_a_verb(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path, word: str
) -> None:
    run = _lint(capsys, repo, _body(tmp_path, f"My {word}s reviewed this."))
    assert _findings(run.out) == {1: ["role-word"]}, run.out


def test_inflected_role_words_and_verbs_are_found_in_either_order(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    one, two, three = _ROLE_WORDS[0], _ROLE_WORDS[3], _ROLE_WORDS[2]
    body = _body(
        tmp_path,
        f"My {one}s reviewed this.",
        f"Our {two} reviews it.",
        f"Based on feedback from my {three}s.",
        f"Reviewed by a {one}.",
        f"Suggestions came from the {two}s.",
        f"A {one} will review this.",
        f"My {_ROLE_WORDS[1]} is asking for changes.",
        "Nothing here.",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["role-word"] for n in range(1, 8)}, run.out


def test_a_role_word_after_the_verb_counts(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(tmp_path, f"Reviewed by a {_ROLE_WORDS[0]}.", "Reviewed by someone.")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {1: ["role-word"]}, run.out


# D: the wider attribution forms are in the parametrized case of TC-07 above.


# E: a line of an indented code block (four spaces or a tab, after a blank line or at the top) is
# code, as CommonMark reads it: a literal backslash-n there is not reported. An indented line that
# continues a paragraph is no code.
def test_a_literal_newline_in_an_indented_code_block_is_not_reported(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(
        tmp_path,
        "Summary",
        "",
        f"    code with a{_NEWLINE}b",
        f"\ttab code with a{_NEWLINE}b",
        "",
        f"    still code{_NEWLINE}here",
        "",
        f"after{_NEWLINE}it",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {8: ["literal-newline"]}, run.out
    read = [m for line in run.out if (m := _READ_RE.match(line))]
    assert [(m[1], m[2], m[3]) for m in read] == [("8", "0", "3")], run.out


def test_an_indented_line_that_continues_a_paragraph_is_no_code(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(
        tmp_path,
        "text",
        f"    continued{_NEWLINE}here",
        "- an item",
        f"    nested{_NEWLINE}text",
        "",
        f"    code at the end{_NEWLINE}of the body",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {2: ["literal-newline"], 4: ["literal-newline"]}, (
        run.out
    )
    top = _lint(
        capsys, repo, _body(tmp_path, f"    first{_NEWLINE}line", "", f"x{_NEWLINE}y")
    )
    assert _findings(top.out) == {3: ["literal-newline"]}, top.out


# F: the names line shows the list relative to the project root when it is inside it, else as the
# common git folder, and never the absolute path of the machine.
def test_the_names_line_shows_the_list_relative_or_as_the_common_git_folder(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    inside = ".git/info/pr-body-deny-list"
    outside = "<git common dir>/info/pr-body-deny-list"
    body = _body(tmp_path, f"x {_NAME}")
    missing = _lint(capsys, repo, body)
    assert f"no list at {inside})" in _names_line(missing.out), missing.out
    _write_list(repo, _NAME)
    run = _lint(capsys, repo, body)
    assert _names_line(run.out).endswith(f"from {inside}"), run.out
    sub = repo / "sub"
    sub.mkdir()
    from_sub = _lint(capsys, sub.resolve(), body)
    assert _findings(from_sub.out) == {1: ["name"]}, from_sub.out
    assert _names_line(from_sub.out).endswith(f"from {outside}"), from_sub.out
    _git(repo, "commit", "-q", "--allow-empty", "-m", "Synthetic base")
    worktree = tmp_path / "side"
    _git(repo, "worktree", "add", "-q", str(worktree), "-b", "side")
    from_worktree = _lint(capsys, worktree.resolve(), body)
    assert _names_line(from_worktree.out).endswith(f"from {outside}"), from_worktree.out
    assert str(tmp_path) not in "\n".join(from_worktree.out + from_sub.out + run.out)
    _list_path(repo).unlink()
    gone = _lint(capsys, worktree.resolve(), body)
    assert f"no list at {outside})" in _names_line(gone.out), gone.out


# --- fix round 2 ---------------------------------------------------------------------------------


# A: a short name counts from the start of a word to its end, and an underscore ends a word, as does
# a change from lower to upper case.
def test_a_short_name_counts_between_underscores_and_at_a_case_change(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _join("E|ve"))
    body = _body(
        tmp_path,
        "_Eve_",
        "__Eve__",
        "eve_k",
        "EveClient",
        "eve_ready",
        "ready_eve",
        "ReadyEve",
        "x.eve.y",
        "eve2",
        "2eve",
        "",
        "every",
        "believe",
        "Evening",
        "EVEry",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["name"] for n in range(1, 11)}, run.out


# B: every run of characters that are no letter or digit is a gap, whatever it holds, for a name of
# several words that is long; for a short one the gap must hold what its own gap holds.
def test_a_name_is_found_across_any_gap_and_in_its_decoded_forms(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    first, second = (_join("zo|rv"), _join("plom|bakie"))
    _write_list(repo, f"{first} {second}")
    body = _body(
        tmp_path,
        f"Asked {first}.{second}@example.invalid first.",
        "",
        f"{first.title()}/{second.title()}",
        "",
        f"See https://example.invalid/people/{first}-{second}/profile",
        "",
        f"{first}%20{second}",
        "",
        f"{first}&nbsp;{second}",
        "",
        f"{first}&#32;{second}",
        "",
        f"{first}\\u0020{second}",
        "",
        f"{first}%2F{second}",
        "",
        f"{second}, {first}",
        "",
        f"{first} and {second}",
        "",
        "```",
        f"{first}{_NEWLINE}{second}",
        "```",
        "",
        f"{first.title()}{_NEWLINE}{second.title()} again",
    )
    run = _lint(capsys, repo, body)
    expected = {1, 3, 5, 7, 9, 11, 13, 15, 22, 25}
    found = _findings(run.out)
    assert {n for n, kinds in found.items() if "name" in kinds} == expected, run.out
    assert found[25] == ["literal-newline", "name"], run.out
    assert 17 not in found and 19 not in found, run.out


def test_a_short_name_of_two_words_must_have_its_own_gap(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    """Its own gap, or a single `.` or `/` (pr-body-lint-follow-ups D-03), as the last two lines."""
    _write_list(repo, _join("ka wo"))
    body = _body(
        tmp_path,
        "ka wo",
        "",
        "ka   wo",
        "",
        "ka-wo",
        "",
        "ka_wo",
        "",
        "KaWo",
        "",
        "ka",
        "wo",
        "",
        "> ka",
        "> wo",
        "",
        "ka.wo",
        "",
        "ka/wo",
    )
    run = _lint(capsys, repo, body)
    expected = (1, 3, 5, 7, 9, 11, 14, 17, 19)
    assert _findings(run.out) == {n: ["name"] for n in expected}, run.out


def test_a_name_after_a_backslash_is_found_whether_or_not_the_escape_is_a_blank(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    first, second = _join("nor|vask"), _join("plo|mb")
    _write_list(repo, f"{first} {second}")
    body = _body(tmp_path, "```", f"see dir\\{first}%20{second} there", "```")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {2: ["name"]}, run.out


def test_the_s_of_a_possessive_is_no_word_start(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _join("san|dro"))
    body = _body(
        tmp_path,
        "Pete's andro",
        "",
        "Pete\u2019s andro",
        "",
        "Pete sandro",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {5: ["name"]}, run.out


def test_percent_escapes_of_non_ascii_letters_are_decoded_as_utf_8(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, "zo\u00ebvan")
    body = _body(tmp_path, "see zo%C3%ABvan here", "", "see zo%FFvan and %zz here")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {1: ["name"]}, run.out


def test_a_name_is_compared_in_normal_form_c(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    decomposed, composed = "zoe\u0308van", "zo\u00ebvan"
    _write_list(repo, decomposed)
    run = _lint(capsys, repo, _body(tmp_path, f"for {composed} today"))
    assert _findings(run.out) == {1: ["name"]}, run.out
    _write_list(repo, composed)
    run = _lint(capsys, repo, _body(tmp_path, f"for {decomposed} today"))
    assert _findings(run.out) == {1: ["name"]}, run.out


# D: a match across a gap the entry does not have counts only from the start of a word to the end of
# one, so letters taken from the middle of two words are not a name, and a name split into whole
# words is.
def test_a_match_across_words_the_entry_does_not_span_is_no_name(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    short, long_ = _join("pi|a"), _join("klo|mex")
    _write_list(repo, short, long_)
    body = _body(
        tmp_path,
        "pi a/b test",
        "",
        "sklom exit",
        "",
        "from klom ex",
        "",
        f"{short} and {long_}",
        "",
        f"x{long_}y",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {5: ["name"], 7: ["name"], 9: ["name"]}, run.out


# C: a role word and a feedback verb in one sentence of a paragraph's joined lines count as they do
# on one line; the finding is on the role word's line. A line that holds both counts as before.
def test_a_role_word_and_a_verb_in_one_sentence_across_lines_count(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    one, two, three = _ROLE_WORDS[7], _ROLE_WORDS[0], _ROLE_WORDS[3]
    body = _body(
        tmp_path,
        f"Thanks to my {one} {two} for",
        "reviewing the matcher.",
        "",
        f"The {three} said no.",
        "Reviewed yesterday.",
        "",
        f"A {three} wrote this!",
        "It was reviewed in turn.",
        "",
        f"Our {three} was glad, and",
        "asked for more? Yes.",
        "",
        f"Reviewed by Sam. The {three} was happy.",
        "",
        f"Was the {three} happy?",
        "Reviewed yesterday.",
        "",
        f"Our {three} was glad.",
        "",
        "reviewing the matcher.",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["role-word"] for n in (1, 10, 13)}, run.out


def test_a_role_word_inside_code_is_still_read(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(tmp_path, "```", f"The {_ROLE_WORDS[3]} reviewed it", "```")
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {2: ["role-word"]}, run.out


# --- pr-body-lint-follow-ups ---------------------------------------------------------------------


# pr-body-lint-follow-ups#TC-01 (AC-01): a dot after a single letter (an initial, `i.e.`) or after a
# word of ABBREVIATIONS ends no sentence, so a role word and a verb on either side of it, across a
# line break, are a finding on the role word's line; a real sentence end between them still parts.
def test_an_abbreviations_dot_ends_no_sentence(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    word, surname = _ROLE_WORDS[1], _join("Qvo|rx")
    body = _body(
        tmp_path,
        f"Our {word} found it, i.e.",
        "reviewed the plan.",
        "",
        f"Our {word} and Dr. {surname} then",
        "reviewed it.",
        "",
        f"Our {word} signed it as Q.",
        "and asked for more.",
        "",
        f"Our {word} wrote it. Then",
        "it was reviewed.",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["role-word"] for n in (1, 4, 7)}, run.out


# pr-body-lint-follow-ups#TC-01 (AC-01): an abbreviation counts only as ABBREVIATIONS writes it, a
# title capitalized and Latin shorthand in lower case, so `ms.`, `MR.` and `MS.` end a sentence,
# and a role word before them parts from a verb after them; `Mr.` and `etc.` still end none.
def test_an_abbreviation_counts_only_in_its_own_case(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    word, surname = _ROLE_WORDS[3], _join("Qvo|rx")
    body = _body(
        tmp_path,
        f"The {word} timed out in 40 ms.",
        "Reviewed links are below.",
        "",
        f"The {word} fix went into the last MR.",
        "Reviewed links are below.",
        "",
        f"The {word} build still targets MS.",
        "Reviewed links are below.",
        "",
        f"Our {word} and Mr. {surname} then",
        "reviewed it.",
        "",
        f"Our {word} read the logs, etc.",
        "and asked for more.",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["role-word"] for n in (10, 13)}, run.out


# pr-body-lint-follow-ups#TC-02 (AC-02): a line that opens with a list mark starts a sentence, so a
# role word in one bullet and a verb in the next, neither ended by punctuation, are no finding; one
# bullet that holds both is. (With `1.` the dot before a blank already ends a sentence.)
@pytest.mark.parametrize(
    ("first", "second"),
    [("-", "-"), ("*", "*"), ("+", "+"), ("1.", "2."), ("1)", "2)"), ("-", "  -")],
)
def test_a_list_mark_starts_a_sentence(
    capsys: pytest.CaptureFixture[str],
    repo: Path,
    tmp_path: Path,
    first: str,
    second: str,
) -> None:
    word = _ROLE_WORDS[2]
    body = _body(
        tmp_path,
        "Changes:",
        f"{first} the {word} page",
        f"{second} reviewed links",
        "",
        f"{first} the {word} page, reviewed",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {5: ["role-word"]}, run.out


# pr-body-lint-follow-ups#TC-03 (AC-03): a short entry of two words is found where its gap is
# written as a single `.`, `/` or `@`, the marks an address, a path or a handle joins words with,
# and not where it is a comma, a semicolon, another word or two marks.
def test_a_short_entry_is_found_across_a_dot_a_slash_and_an_at(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    first, second = _join("z|o"), _join("q|up")
    _write_list(repo, f"{first} {second}")
    body = _body(
        tmp_path,
        f"{first}.{second}",
        "",
        f"{first.title()}/{second.title()}",
        "",
        f"{first}@{second}",
        "",
        f"{first}, {second}",
        "",
        f"{first}; {second}",
        "",
        f"{first} and {second}",
        "",
        f"{first}./{second}",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["name"] for n in (1, 3, 5)}, run.out


# pr-body-lint-follow-ups#TC-04 (AC-04): in a run of capitals that a lower-case letter follows, a
# word starts at the run's last capital, so a short entry in capitals glued to a capitalized word is
# found; inside a longer run of capitals it is not, and `EVEry` still reads no `Eve`.
def test_a_short_entry_in_capitals_glued_to_a_word_is_found(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    short = _join("zu|q")
    _write_list(repo, short, _join("E|ve"))
    body = _body(
        tmp_path,
        f"the {short.upper()}Table view",
        "",
        f"the X{short.upper()}Table view",
        "",
        "EVEry",
        "",
        f"the {short.upper()} view",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {1: ["name"], 7: ["name"]}, run.out


# pr-body-lint-follow-ups#TC-04 (AC-04): a lone `s` after a run of capitals is a plural, so the run
# is not split before its last capital and an entry equal to the run less that capital is no finding
# in `ZUQAs`; a longer lower-case tail still splits it, and the entry alone is still found.
def test_a_plural_s_after_capitals_starts_no_word(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    short = _join("zu|q")
    _write_list(repo, short)
    body = _body(
        tmp_path,
        f"close the {short.upper()}As today",
        "",
        f"the {short.upper()}Ask button",
        "",
        f"the {short.upper()} view",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {3: ["name"], 5: ["name"]}, run.out


# pr-body-lint-follow-ups#TC-05 (AC-05): an entry with an HTML tag between its words is found, on the
# line where it starts when the tag crosses a line break; an address in angle brackets is no tag, so
# between two words it still parts them and around an entry it is read as before.
def test_an_entry_with_a_tag_between_its_words_is_found(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    first, second, local = _join("zo|rv"), _join("plom|bakie"), _join("qa|z")
    _write_list(repo, f"{first} {second}")
    body = _body(
        tmp_path,
        f"{first}<br>{second}",
        "",
        f"<b>{first}</b> {second}",
        "",
        f"Ask {first}<span",
        f'class="x">{second} today',
        "",
        f"{first} <{local}@example.invalid> {second}",
        "",
        f"Write to <{first}.{second}@example.invalid>",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["name"] for n in (1, 3, 5, 10)}, run.out


# pr-body-lint-follow-ups#TC-05 (AC-05): a line break inside a tag is kept, so an entry that starts
# after a tag crossing a line break is reported on its own line, not on the tag's first line.
def test_a_name_after_a_tag_across_a_line_break_keeps_its_line(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    first, second = _join("zo|rv"), _join("plom|bakie")
    _write_list(repo, f"{first} {second}")
    body = _body(tmp_path, "Intro <span", f'class="x">{first}<br>{second}')
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {2: ["name"]}, run.out


# pr-body-lint-follow-ups#TC-06 (AC-06): the co-author trailer with no hyphen after its first word,
# and with a blank in place of either hyphen, is an attribution line, only when asked.
_SPELLED_TRAILERS = (
    _join("Coauth|ored-by: Cla|ude <noreply@example.invalid>"),
    _join("Co auth|ored by: Cod|ex"),
    _join("Co auth|ored-by Cla|ude"),
)


@pytest.mark.parametrize("line", _SPELLED_TRAILERS, ids=["joined", "blanks", "first"])
def test_a_trailer_spelled_without_its_hyphens_is_found_only_when_asked(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path, line: str
) -> None:
    body = _body(tmp_path, "Summary", "", line)
    asked = _lint(capsys, repo, body, "--no-attribution")
    assert _findings(asked.out) == {3: ["attribution"]}, asked.out
    default = _lint(capsys, repo, body)
    assert default.code == 0 and _findings(default.out) == {}, default.out


# pr-body-lint-follow-ups#TC-07 (AC-07): a backslash-n inside a closed inline code span is no finding;
# outside the span on the same line, after an unclosed run and between runs of other lengths it is.
# The read line counts the spans skipped on the lines read as text, none of those inside a fence.
def test_a_literal_newline_inside_an_inline_code_span_is_not_reported(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    body = _body(
        tmp_path,
        f"Use `a{_NEWLINE}b` here.",
        f"Use ``a ` {_NEWLINE}b`` here.",
        f"Use `x` then a{_NEWLINE}b.",
        f"An unclosed ` then a{_NEWLINE}b",
        f"A `` run and a ` run: a{_NEWLINE}b",
        "",
        "```",
        "`span` in a fence",
        "```",
    )
    run = _lint(capsys, repo, body)
    assert _findings(run.out) == {n: ["literal-newline"] for n in (3, 4, 5)}, run.out
    read = [m for line in run.out if (m := _READ_RE.match(line))]
    assert [(m[1], m[2], m[3], m[4]) for m in read] == [("9", "3", "0", "3")], run.out


# pr-body-lint-follow-ups#TC-08 (AC-08): a list that cannot be read is exit 2, but a finding under
# --strict makes it exit 1, and both print names: NOT CHECKED.
def test_an_unreadable_list_is_exit_2_unless_strict_and_a_finding_make_it_1(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    path = _list_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xfe\x00 not utf-8\n")
    body = _body(tmp_path, f"a{_NEWLINE}b")
    loose = _lint(capsys, repo, body)
    strict = _lint(capsys, repo, body, "--strict")
    assert (loose.code, strict.code) == (2, 1), (loose.out, strict.out)
    for run in (loose, strict):
        assert _findings(run.out) == {1: ["literal-newline"]}, run.out
        assert _names_line(run.out).startswith("names: NOT CHECKED"), run.out


def _people(tmp_path: Path, *names: str) -> Path:
    """A private folder with one page for each of `names`."""
    folder = tmp_path / "people"
    folder.mkdir()
    for name in names:
        (folder / name).write_text("a private page\n", encoding="utf-8")
    return folder


# The file names of a folder are names to look for: a body that holds one of two fails, the same
# body without it passes, and the report quotes neither name nor folder.
def test_the_file_names_of_a_folder_are_looked_for_like_the_list(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    two = "-".join(_TWO_WORDS).lower()
    folder = _people(tmp_path, f"{two}.md", f"{_NAME}.txt")
    body = _body(tmp_path, "Summary", f"As {' '.join(_TWO_WORDS)} asked, it is blue.")
    flags = ("--strict", "--names-from", str(folder))
    held = _lint(capsys, repo, body, *flags)
    assert held.code == 1 and _findings(held.out) == {2: ["name"]}, held.out
    assert _names_line(held.out).startswith("names: checked 2 names from ")
    text = "\n".join(held.out).lower()
    # the finding says where its name can stand: here no list is there at all
    assert ": name: a name of the deny list or of --names-from " in text
    assert not [word for word in (*_TWO_WORDS, _NAME) if word.lower() in text]
    assert str(tmp_path).lower() not in text, held.out
    clean = _lint(capsys, repo, _body(tmp_path, "Summary", "It is blue."), *flags)
    assert clean.code == 0 and _findings(clean.out) == {}, clean.out


def test_the_folder_adds_to_the_clones_list_and_replaces_none_of_it(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    _write_list(repo, _OTHER_NAME)
    folder = _people(tmp_path, f"{_NAME}.md", f".{_TWO_WORDS[0]}")
    (folder / _TWO_WORDS[1]).mkdir()
    body = _body(tmp_path, _NAME, _OTHER_NAME, *_TWO_WORDS)
    run = _lint(capsys, repo, body, "--names-from", str(folder))
    assert run.code == 0 and _findings(run.out) == {1: ["name"], 2: ["name"]}, run.out
    assert _names_line(run.out).startswith("names: checked 2 names from ")


# A folder that is not there, is a file, or holds no name is "could not check", never a pass, and
# what the clone's list finds is still reported.
@pytest.mark.parametrize("kind", ["absent", "a file", "empty"])
def test_a_folder_that_gives_no_name_is_exit_2(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path, kind: str
) -> None:
    _write_list(repo, _NAME)
    folder = tmp_path / "people"
    if kind == "a file":
        folder.write_text("x\n", encoding="utf-8")
    elif kind == "empty":
        folder.mkdir()
    flags = ("--names-from", str(folder))
    run = _lint(capsys, repo, _body(tmp_path, "Summary", _NAME), *flags)
    assert run.code == 2 and _findings(run.out) == {2: ["name"]}, run.out
    assert _names_line(run.out).startswith("names: NOT CHECKED")
    _stop_names(run.out, "--names-from")
    assert folder.name not in "\n".join(run.out), (
        run.out
    )  # a folder's name can be a person's


def test_an_unreadable_list_stays_unchecked_with_a_folder(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    path = _write_list(repo, _OTHER_NAME)
    path.write_bytes(b"\xff\xfe\x00 not utf-8\n")
    folder = _people(tmp_path, f"{_NAME}.md")
    run = _lint(capsys, repo, _body(tmp_path, _NAME), "--names-from", str(folder))
    assert run.code == 2 and _findings(run.out) == {1: ["name"]}, run.out
    assert _names_line(run.out).startswith("names: NOT CHECKED")


def test_the_folder_option_belongs_to_the_body_target_only(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    code = main(["lint", "all", "--names-from", str(tmp_path), "--project", str(repo)])
    assert code == 2
    assert "--names-from only with the 'body' target" in capsys.readouterr().out
