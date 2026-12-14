"""`learnings-file`: the one store file a session writes its lessons to, picked and created for it.

A session calls `learnings-file --task <slug>` (or `--topic <topic>` with no task) once, at its first
lesson, and writes only to the path it prints. It picks `.ai/learnings/<slug>.md` when that file is
absent, creating it exclusively, or when it holds no uncommitted change (an untracked file is one,
and a file git cannot answer for is held); otherwise it creates the first free part file
`<slug>--2.md` to `<slug>--9.md`, exclusively, and with all eight taken it creates nothing and exits
1. A folder it cannot read or create exits 2, as a usage error does, before anything is written.

WHAT KEEPS IT HONEST. These drive the real command in real temporary folders, real git repositories
among them, and the session's part (appending the lesson) is done by the test as a session does it.
Every row checks the files it must leave alone byte for byte, and every refusal checks that no file
appeared. The two races run real processes started together, in a loop whose round count is
asserted above zero; the end state they assert holds for every interleaving, and the failed
exclusive create they depend on is reached deterministically: for a part file by the row whose part
files 2 to 8 are taken, and for the default file by the row whose peer creates it in the window
before this call's create.
"""

import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from test_lint_learnings_store import commit_all, write_files

from lemmi_ai_kit import cli
from lemmi_ai_kit.cli import main

_SLUG = "alpha-task"
_FOLDER = ".ai/learnings"
_DEFAULT = f"{_FOLDER}/{_SLUG}.md"
_PEER = "## Common Pitfalls\n\n" + (
    "### [2026-12-01] A peer's lesson\n- **Context**: a peer\n- **Finding**: f\n"
    "- **Impact**: i\n- **Category**: pitfall\n\n"
)
_COMMITTED = "## Common Pitfalls\n\n" + (
    "### [2026-11-30] An earlier lesson\n- **Context**: an earlier task\n"
    "- **Finding**: f\n- **Impact**: i\n- **Category**: pitfall\n\n"
)


def _lesson(title: str) -> str:
    return (
        f"### [2026-12-01] {title}\n- **Context**: this session\n- **Finding**: f\n"
        "- **Impact**: i\n- **Category**: pitfall\n\n"
    )


def _part(number: int) -> str:
    return f"{_FOLDER}/{_SLUG}--{number}.md"


def _pick(
    capsys: pytest.CaptureFixture[str], root: Path, *flags: str
) -> tuple[int, str]:
    code = main(["learnings-file", *flags, "--project", str(root)])
    return code, capsys.readouterr().out


def _files(root: Path) -> dict[str, bytes]:
    """Every file under `root` outside `.git`, with its bytes."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def _folders(root: Path) -> set[str]:
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_dir() and ".git" not in path.relative_to(root).parts
    }


def _repo(root: Path, files: dict[str, str]) -> Path:
    """A committed project holding `files`, and a README so the first commit is never empty."""
    return commit_all(write_files(root, {"README.md": "# project\n", **files}))


def _append(root: Path, relative: str, text: str) -> None:
    with root.joinpath(*relative.split("/")).open("a", encoding="utf-8") as file:
        file.write(text)


def _not_a_checkout(root: Path, ceiling: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`root` with no git answering for it. `GIT_CEILING_DIRECTORIES` is an input git reads, set
    as process state: it stops git looking for a checkout above the folder, so the answer does
    not depend on where this machine keeps its temporary files. The premise is asserted."""
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(ceiling))
    probe = subprocess.run(
        ["git", "rev-parse", "--git-dir"], cwd=root, capture_output=True, check=False
    )
    assert probe.returncode != 0, "this folder must not be inside a git checkout"
    return root


# --- TC-118: the default file, absent and committed clean --------------------------------------


def test_an_absent_default_file_is_created_and_a_committed_clean_one_is_appended_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-118, rows 1 and 2."""
    root = _repo(tmp_path / "absent", {})
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_DEFAULT}\n")
    assert _files(root) == {**before, _DEFAULT: b""}, "it creates the one file, empty"
    _append(root, _DEFAULT, "## Common Pitfalls\n\n" + _lesson("Row one"))
    assert set(_files(root)) - set(before) == {_DEFAULT}

    root = _repo(tmp_path / "clean", {_DEFAULT: _COMMITTED})
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_DEFAULT}\n")
    assert _files(root) == before, "a clean default file is used as it is"
    _append(root, _DEFAULT, _lesson("Row two"))
    after = _files(root)[_DEFAULT]
    assert after.startswith(_COMMITTED.encode("utf-8"))
    assert after == (_COMMITTED + _lesson("Row two")).encode("utf-8")


# --- TC-119 and TC-155: a held default file ----------------------------------------------------


@pytest.mark.parametrize(
    "held",
    ["a peer's uncommitted change", "never committed", "ignored", "no git answers"],
)
def test_a_held_default_file_sends_the_lesson_to_the_first_part_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    held: str,
) -> None:
    """TC-119 (rows 3 and 5) and TC-155 (row 8): the default file is left byte-identical, the
    peer's lines kept, and the lesson goes to `<slug>--2.md`. A file git ignores is held too: no
    commit holds its lines, so a peer may be writing them (a detail beyond the design's
    `git status --porcelain -- <file>`, which lists no ignored file)."""
    if held == "a peer's uncommitted change":
        root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED})
        _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    elif held == "never committed":
        root = _repo(tmp_path / "project", {})
        write_files(root, {_DEFAULT: _PEER})
    elif held == "ignored":
        root = _repo(tmp_path / "project", {".gitignore": f"{_FOLDER}/\n"})
        write_files(root, {_DEFAULT: _PEER})
        probe = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "-q", _DEFAULT], check=False
        )
        assert probe.returncode == 0, "the premise: git ignores the default file"
    else:
        root = _not_a_checkout(tmp_path / "project", tmp_path, monkeypatch)
        write_files(root, {_DEFAULT: _COMMITTED})
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(2)}\n")
    assert _files(root) == {**before, _part(2): b""}
    _append(root, _part(2), "## Common Pitfalls\n\n" + _lesson("Mine"))
    assert _files(root)[_DEFAULT] == before[_DEFAULT]


# --- TC-120: the last part file, and none left ---------------------------------------------------


def test_the_ninth_part_file_is_the_last_and_with_none_free_nothing_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-120, rows 6 and 7: with parts 2 to 8 taken it creates `--9`; with 2 to 9 taken it
    creates and changes nothing, names the slug and the taken parts, and exits 1."""
    taken = {_part(number): f"part {number}\n" for number in range(2, 9)}
    root = _repo(tmp_path, {_DEFAULT: _COMMITTED, **taken})
    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(9)}\n")
    assert _files(root) == {**before, _part(9): b""}

    write_files(root, {_part(9): "part 9\n"})
    before = _files(root)
    folders = _folders(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert code == 1, out
    assert _files(root) == before
    assert _folders(root) == folders
    assert out.startswith("no file picked: "), out
    assert f"'{_SLUG}'" in out
    assert "2 to 9" in out and "all taken" in out


_CHANGED = "holds a change no commit holds"


@pytest.mark.parametrize(
    ("default", "reason"),
    [
        ("an uncommitted change", _CHANGED),
        ("a folder", "is no regular file"),
        ("a link that names nothing", "is no regular file"),
        ("git cannot answer", "could not be checked"),
    ],
)
def test_with_every_part_file_taken_the_refusal_says_what_was_checked(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    default: str,
    reason: str,
) -> None:
    """The cold read's Minor F9: with parts 2 to 9 taken, the exit-1 reason names what the run
    found at the default path, as it decided on it: a change no commit holds, something there
    that is no regular file, or a git that could not answer. Must not say "holds a change no
    commit holds" of a folder, a link that names nothing or an unanswered git."""
    parts = {_part(number): f"part {number}\n" for number in range(2, 10)}
    if default == "git cannot answer":
        root = _not_a_checkout(tmp_path / "project", tmp_path, monkeypatch)
        write_files(root, {_DEFAULT: _COMMITTED, **parts})
    else:
        root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED, **parts})
    path = root.joinpath(*_DEFAULT.split("/"))
    if default == "an uncommitted change":
        _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    elif default == "a folder":
        path.unlink()
        path.mkdir()
    elif default == "a link that names nothing":
        path.unlink()
        try:
            path.symlink_to("nowhere.md")
        except (OSError, NotImplementedError) as error:
            pytest.skip(
                f"this platform cannot make a symbolic link ({type(error).__name__})"
            )

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert code == 1, out
    assert out.startswith("no file picked: "), out
    assert f"{_DEFAULT} {reason}" in out, out
    if reason != _CHANGED:
        assert _CHANGED not in out, out


# --- TC-121: asked again, the session's own file is held ----------------------------------------


def test_a_second_call_after_the_session_wrote_its_file_picks_a_part_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-121: why a session calls it once and keeps its path."""
    root = _repo(tmp_path, {})

    code, out = _pick(capsys, root, "--task", _SLUG)
    assert (code, out) == (0, f"{_DEFAULT}\n")
    _append(root, _DEFAULT, "## Common Pitfalls\n\n" + _lesson("First"))
    mine = _files(root)[_DEFAULT]

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(2)}\n")
    assert _files(root)[_DEFAULT] == mine
    assert _files(root)[_part(2)] == b""


# --- TC-122 and TC-123: a legacy-only project, and a session with no task -----------------------


def test_a_legacy_only_project_gets_the_store_folder_and_its_buffer_is_untouched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-122."""
    root = _repo(tmp_path, {".ai/learnings.md": "# Project Learnings\n\n" + _COMMITTED})
    assert not (root / ".ai" / "learnings").exists()
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_DEFAULT}\n")
    assert (root / ".ai" / "learnings").is_dir()
    assert _files(root) == {**before, _DEFAULT: b""}


def test_a_session_with_no_task_gets_a_file_named_for_the_day_and_its_topic(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-123: the run's date D, read before and after the run so a midnight does not fail it."""
    root = _repo(tmp_path, {})
    first = date.today().isoformat()

    code, out = _pick(capsys, root, "--topic", "beta-topic")

    last = date.today().isoformat()
    assert code == 0, out
    assert out in {
        f"{_FOLDER}/{first}-beta-topic.md\n",
        f"{_FOLDER}/{last}-beta-topic.md\n",
    }
    assert (root / out.strip()).is_file()


# --- TC-124: the names the writer makes are the names the lint accepts ---------------------------


def test_every_name_the_command_makes_passes_the_lints_name_rule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-124: the default file, every part file 2 to 9 and a dated topic file, each holding the
    lesson the test writes as a session would, lint with no note and exit 0."""
    root = _repo(tmp_path, {})
    made: list[str] = []
    for _ in range(9):
        code, out = _pick(capsys, root, "--task", _SLUG)
        assert code == 0, out
        made.append(out.strip())
        _append(
            root, made[-1], "## Common Pitfalls\n\n" + _lesson(f"Lesson {len(made)}")
        )
    code, out = _pick(capsys, root, "--topic", "beta-topic")
    assert code == 0, out
    made.append(out.strip())
    _append(root, made[-1], "## Common Pitfalls\n\n" + _lesson("A topic's lesson"))
    assert made[:9] == [_DEFAULT] + [_part(number) for number in range(2, 10)]

    code = main(["lint", "learnings", "--project", str(root)])
    printed = capsys.readouterr().out

    assert code == 0, printed
    assert printed.splitlines() == [
        "--- learnings: 0 finding(s) ---",
        "LINT PASSED (0 finding(s))",
    ]


# --- TC-156 and TC-158: refusals that write nothing ---------------------------------------------


def test_a_file_where_the_store_folder_should_be_exits_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-156 (row 10)."""
    root = _repo(tmp_path, {_FOLDER: "a file, not a folder\n"})
    before = _files(root)
    folders = _folders(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert code == 2, out
    assert _files(root) == before
    assert _folders(root) == folders
    assert _FOLDER in out


@pytest.mark.parametrize(
    ("flags", "why"),
    [
        (("--task", _SLUG, "--topic", "beta-topic"), "exactly one of"),
        ((), "exactly one of"),
        (("--task", "Alpha_Task"), "is not a task slug"),
        (("--topic", "beta"), "is not a slug"),
        (("--task", "2026-12-01-beta-topic"), "a slug holds no date"),
        (("--task", "fix-2026-12-01-bug"), "a slug holds no date"),
    ],
    ids=[
        "both",
        "neither",
        "a malformed slug",
        "a one-word topic",
        "a slug that opens with a date",
        "a slug with a date inside",
    ],
)
def test_a_usage_error_exits_2_and_creates_no_file_or_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...], why: str
) -> None:
    """TC-158: (a) both flags, (b) neither, (c) a malformed slug; and three more values: a topic
    of one word, which the name rule refuses, and two task slugs that hold a date. Each of those
    is slug-shaped, and the one that opens with a date is a session's `<YYYY-MM-DD>-<topic>` name
    the lint accepts, but a slug holds no date (AGENTS.md), so both are refused before anything
    is written, and the refusal says why."""
    root = _repo(tmp_path, {})
    before = _files(root)
    folders = _folders(root)

    code, out = _pick(capsys, root, *flags)

    assert code == 2, out
    assert out.startswith("error: "), out
    assert why in out, out
    assert _files(root) == before
    assert _folders(root) == folders


def test_a_slug_whose_numbers_are_no_date_is_taken(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control for the date rows above: numbers among a slug's words that are not a date's
    three (`<4 digits>-<2>-<2>`) leave the slug as it is."""
    root = _repo(tmp_path, {})

    for slug in ("release-2026-12", "fix-2026-12-1-bug", "x-12026-12-01"):
        code, out = _pick(capsys, root, "--task", slug)
        assert (code, out) == (0, f"{_FOLDER}/{slug}.md\n")


# --- TC-125 and TC-157: two processes at once ----------------------------------------------------

_WRITER = """
import contextlib, io, sys, time
from pathlib import Path
from lemmi_ai_kit.cli import main
root, go, lesson = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
deadline = time.monotonic() + 30
while not go.exists():
    if time.monotonic() > deadline:
        sys.exit(3)
    time.sleep(0.001)
printed = io.StringIO()
with contextlib.redirect_stdout(printed):
    code = main(["learnings-file", "--task", "alpha-task", "--project", str(root)])
if code != 0:
    print(printed.getvalue())
    sys.exit(code)
relative = printed.getvalue().strip()
if len(sys.argv) > 4:
    with (root / relative).open("a", encoding="utf-8") as file:
        file.write(lesson)
print(relative)
"""

_ROUNDS = 5


def _race(root: Path, go: Path, lessons: tuple[str, str], append: bool) -> list[str]:
    """Start two writers, release them together, and return what each printed, in start order."""
    go.unlink(missing_ok=True)
    extra = ["append"] if append else []
    writers = [
        subprocess.Popen(
            [sys.executable, "-B", "-c", _WRITER, str(root), str(go), lesson, *extra],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for lesson in lessons
    ]
    go.write_bytes(b"")
    printed: list[str] = []
    for writer in writers:
        out, err = writer.communicate(timeout=60)
        assert writer.returncode == 0, f"a writer failed: {out}{err}"
        printed.append(out.strip())
    return printed


def test_two_writers_at_once_each_keep_their_lesson_in_their_own_part_file(
    tmp_path: Path,
) -> None:
    """TC-125: with the default file held, every round gives two new part files, each holding
    exactly one of the two lessons; the default file stays byte-identical."""
    root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED})
    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    held = _files(root)[_DEFAULT]
    lessons = (_lesson("Writer one"), _lesson("Writer two"))
    rounds = 0
    for _ in range(_ROUNDS):
        printed = _race(root, tmp_path / "go", lessons, append=True)
        assert sorted(printed) == [_part(2), _part(3)], printed
        held_by = {_files(root)[path].decode("utf-8") for path in printed}
        assert held_by == set(lessons), "each part file holds exactly one lesson"
        assert _files(root)[_DEFAULT] == held
        for path in printed:
            root.joinpath(*path.split("/")).unlink()
        rounds += 1
    print(f"{rounds} rounds")
    assert rounds > 0


def test_two_pickers_at_once_never_get_the_same_default_file(tmp_path: Path) -> None:
    """TC-157: with no default file, one process gets it and the other the first part file,
    and both files exist; picking the default without creating it would print it twice.

    The race is real, so what it catches depends on the interleaving. Picking the default
    without creating it is caught on every run. A create that is not exclusive is caught only on
    a run where both processes pass the existence check before either creates the file (in the
    others the second sees the file, takes it as held and goes to the part file), so the
    default's exclusive create is held by the next test, which reaches that window on every
    run."""
    root = _repo(tmp_path / "project", {f"{_FOLDER}/README.md": "# The store\n"})
    rounds = 0
    for _ in range(_ROUNDS):
        printed = _race(root, tmp_path / "go", ("", ""), append=False)
        assert sorted(printed) == [_part(2), _DEFAULT], printed
        for path in printed:
            target = root.joinpath(*path.split("/"))
            assert target.is_file()
            target.unlink()
        rounds += 1
    print(f"{rounds} rounds")
    assert rounds > 0


def test_a_default_file_a_peer_creates_first_sends_the_pick_to_the_first_part_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-157's guard, reached on every run: a peer creates the default file and writes its
    lesson after this call found the file absent and before this call creates it. The exclusive
    create fails, so this call takes the first part file and leaves the peer's file as the peer
    wrote it; a create that is not exclusive would print the default and share it."""
    root = _repo(tmp_path / "project", {f"{_FOLDER}/README.md": "# The store\n"})
    before = _files(root)
    real_create = cli._create_exclusively  # pyright: ignore[reportPrivateUsage]

    def a_peer_creates_the_default_first(path: Path) -> bool:
        if path.name == f"{_SLUG}.md":
            path.write_text(_PEER, encoding="utf-8")
        return real_create(path)

    # Replaced to prove a guard bites: the wrapper only puts the peer's file in the window
    # between the existence check and the create, then runs the real create.
    monkeypatch.setattr(cli, "_create_exclusively", a_peer_creates_the_default_first)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(2)}\n")
    assert _files(root) == {
        **before,
        _DEFAULT: _PEER.encode("utf-8"),
        _part(2): b"",
    }, "the peer's file is untouched and the part file is created empty"
