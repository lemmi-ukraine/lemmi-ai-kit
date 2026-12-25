"""The README reminder adds one line to each prompt when it is switched on and the project tracks a
README below its root, and otherwise nothing.

`plugins/core/hooks/remind_readme_reads.py` runs when the user submits a prompt, in Claude Code
alone. It is off until a project holds `.ai/readme-reminder-hook.json` with `{"enabled": true}`.
Switched on, it asks git once for a tracked `README.md` below the project root, at any depth and
outside any `.ai/` folder, and when there is one it adds one fixed line to the session's context:
before editing under a folder that has a README, read it.

The hook starts on every prompt of every adopter of Core who uses Claude Code, so what these tests
pin is mostly silence: no switch file, a switch that says false, no README below the root, only the
root's own, only those under a `.ai/` folder (the kit seeds one in every project), a README git
does not track, a switch file it cannot use, a listing that fails, a
folder that is no git work tree, a payload it cannot use. Each silent case sits beside the same
project printing its line in the same test, so the probe is shown able to see what it reports as
absent.

The hook is loaded in this process on a real temporary project that is a real git repository, with
its standard input and `CLAUDE_PROJECT_DIR` set through `monkeypatch`; the exit code and the bytes
on stdout are read from a real process. Git's search for a repository stops at the test's own
temporary folder, so a folder made to be no work tree cannot borrow one from above it.

What only a reviewer can judge, the wording of the line, is not pinned. Its properties are: one
line of at most 200 ASCII characters, and the README's section on the hook and the hook's own
docstring quote the line it prints.
"""

import importlib.util
import io
import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest
from test_hook_registration import (
    _readme_section,  # pyright: ignore[reportPrivateUsage]
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_HOOK = _REPO_ROOT / "plugins" / "core" / "hooks" / "remind_readme_reads.py"

_SWITCH_NAME = "readme-reminder-hook.json"
_ON = '{"enabled": true}'
_LIMIT = 200
_FOLDER_README = "docs/README.md"


@cache
def _hook() -> ModuleType:
    """The hook, loaded once from its file (it is a script, not a package)."""
    assert _HOOK.is_file(), f"the hook script does not exist: {_HOOK}"
    spec = importlib.util.spec_from_file_location("remind_readme_reads", _HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _line() -> str:
    return cast(str, _hook().LINE)


def _git_program() -> str:
    """The program the hook starts for git: its own lookup's path, never the bare name."""
    return cast(Callable[[str], str], _hook().find_program)("git")


@pytest.fixture(autouse=True)
def _git_finds_only_the_test_repositories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Process state git reads, set to keep the tests off the machine's real repositories: git's
    search for a repository stops at this test's temporary folder, and variables that point git at
    another repository, which a commit hook that runs the suite may have set, are removed."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve()))
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)


# ------------------------------------------------------------------------------ the fixtures


def _git(repo: Path, *args: str) -> "subprocess.CompletedProcess[bytes]":
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, check=True, timeout=60
    )


def _write(project: Path, relative: str) -> None:
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# A folder\n\nIts conventions.\n", encoding="utf-8")


def _commit(project: Path, *relatives: str) -> None:
    """Write each file and commit it."""
    for relative in relatives:
        _write(project, relative)
    _git(project, "add", "--", *relatives)
    _git(project, "commit", "-q", "-m", "readmes")


def _project(
    root: Path,
    *readmes: str,
    switch: str | bytes | None = _ON,
    name: str = "project",
    repo: bool = True,
) -> Path:
    """A project folder with the switch file holding `switch` (none when it is None) and each
    README in `readmes` written; in a git repository with them committed when `repo`, and as plain
    files in a folder that is no work tree otherwise."""
    project = root / name
    (project / ".ai").mkdir(parents=True)
    if switch is not None:
        data = switch if isinstance(switch, bytes) else switch.encode("utf-8")
        (project / ".ai" / _SWITCH_NAME).write_bytes(data)
    if not repo:
        for relative in readmes:
            _write(project, relative)
        return project
    _git(project, "init", "-q")
    for key, value in (
        ("user.name", "fixture"),
        ("user.email", "fixture@example.invalid"),
        ("core.autocrlf", "false"),
        ("commit.gpgsign", "false"),
    ):
        _git(project, "config", key, value)
    if readmes:
        _commit(project, *readmes)
    return project


def _payload(project: Path | None) -> bytes:
    """What the host hands a UserPromptSubmit hook on stdin, with the fields its hooks reference
    names; the prompt is synthetic."""
    fields: dict[str, object] = {
        "hook_event_name": "UserPromptSubmit",
        "permission_mode": "default",
        "prompt": "Rename the parser's option.",
    }
    if project is not None:
        fields["cwd"] = str(project)
    return json.dumps(fields).encode("utf-8")


def _env(project: Path) -> dict[str, str]:
    return {"CLAUDE_PROJECT_DIR": str(project)}


def _main_out(
    raw: bytes,
    environ: Mapping[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> str:
    """What the entry point prints for `raw` on stdin, run in this process."""
    # Process state the entry point reads: its standard input and its environment. A session that
    # runs the suite may have set the project variable itself, so it is removed first.
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    for key, value in environ.items():
        monkeypatch.setenv(key, value)
    cast(Callable[[], None], _hook().main)()
    return capsys.readouterr().out


def _run_as_script(
    stdin: bytes, environ: Mapping[str, str], cwd: Path, timeout: float = 60
) -> "subprocess.CompletedProcess[bytes]":
    """The real contract, as the host runs it: a process that reads stdin and prints JSON."""
    env = {
        key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(environ)
    return subprocess.run(
        [sys.executable, "-B", str(_HOOK)],
        input=stdin,
        capture_output=True,
        env=env,
        cwd=cwd,
        timeout=timeout,
        check=False,
    )


def _reply(out: str) -> dict[str, Any]:
    """The one JSON object the hook printed."""
    return cast(dict[str, Any], json.loads(out))


def _context(out: str) -> str:
    """The line a reply carries. The reply must be the one shape the host reads a context from,
    with no decision in it, so it can never block the prompt."""
    reply = _reply(out)
    assert set(reply) == {"hookSpecificOutput"}, reply
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {"hookEventName", "additionalContext"}, inner
    assert inner["hookEventName"] == "UserPromptSubmit"
    assert isinstance(inner["additionalContext"], str)
    return inner["additionalContext"]


def _line_problems(text: str) -> list[str]:
    """What keeps a text from being the hook's line: each rule the line must meet, by name."""
    problems: list[str] = []
    if len(text) > _LIMIT:
        problems.append("longer than the limit")
    if "\n" in text or "\r" in text:
        problems.append("more than one line")
    if not text.isascii():
        problems.append("not ASCII")
    return problems


# --------------------------------------------- TC-401: switched on with a folder README, one line


def test_tc401_switched_on_with_a_folder_readme_the_prompt_gets_one_short_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """One `additionalContext` string with no newline, at most 200 characters; exit 0; no block
    decision. The length check is fired first at planted strings of 200 and 201 characters."""
    assert _line_problems("x" * _LIMIT) == []
    assert _line_problems("x" * (_LIMIT + 1)) == ["longer than the limit"]
    assert _line_problems("one\ntwo") == ["more than one line"]
    assert _line_problems("café") == ["not ASCII"]

    project = _project(tmp_path, _FOLDER_README)

    line = _context(_main_out(_payload(project), _env(project), monkeypatch, capsys))
    assert line == _line()
    assert _line_problems(line) == []
    # The real contract: a process that exits 0, writes nothing on stderr, and prints ASCII only.
    done = _run_as_script(_payload(project), _env(project), project)
    assert (done.returncode, done.stderr) == (0, b"")
    assert _context(done.stdout.decode("ascii")) == line


# --------------------------------------------------- TC-402: without the switch, nothing at all


@pytest.mark.parametrize(
    "switch",
    [None, '{"enabled": false}'],
    ids=["row 1: no switch file", "row 2: enabled is false"],
)
def test_tc402_without_the_switch_the_hook_prints_nothing(
    switch: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Switched off, the hook prints nothing and starts no git: the default path of every adopter
    on Claude Code costs the launcher and one file lookup, never a process. The recorder is shown
    able to see the git call by the same project switched on."""
    project = _project(tmp_path, _FOLDER_README, switch=switch)
    raw, environ = _payload(project), _env(project)
    done = _run_as_script(raw, environ, project)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")

    calls: list[list[str]] = []
    # The hook's one call captures bytes; the overloads of `subprocess.run` cannot see that
    # through forwarded arguments, so the runner is named by the one type it returns here.
    real_run = cast(Callable[..., subprocess.CompletedProcess[bytes]], subprocess.run)

    def records(
        argv: list[str], *args: Any, **kwargs: Any
    ) -> "subprocess.CompletedProcess[bytes]":
        calls.append(list(argv))
        return real_run(argv, *args, **kwargs)

    # The process runner is wrapped, and still runs every call, to prove the guard bites: no
    # other way shows whether the hook started a process.
    monkeypatch.setattr(subprocess, "run", records)
    assert _main_out(raw, environ, monkeypatch, capsys) == ""
    assert calls == [], calls
    # Row 3, the positive precondition: the same project, switched on, prints its line after one
    # git call, and the switch is read at every prompt, so turning it off again silences the next
    # one and starts no git.
    (project / ".ai" / _SWITCH_NAME).write_text(_ON, encoding="utf-8")
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()
    assert (
        len(calls) == 1 and calls[0][0] == _git_program() and "ls-files" in calls[0]
    ), calls
    (project / ".ai" / _SWITCH_NAME).unlink()
    assert _main_out(raw, environ, monkeypatch, capsys) == ""
    assert len(calls) == 1, calls


# ------------------------------------------------------ TC-403: no README below the root, nothing


@pytest.mark.parametrize(
    "readmes",
    [(), ("README.md",)],
    ids=["row 4: no README", "row 5: only the root's own README"],
)
def test_tc403_without_a_readme_below_the_root_the_hook_prints_nothing(
    readmes: tuple[str, ...],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _project(tmp_path, *readmes)
    raw, environ = _payload(project), _env(project)

    assert _main_out(raw, environ, monkeypatch, capsys) == ""
    done = _run_as_script(raw, environ, project)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    # Row 3, the positive precondition: the same project, once it tracks a folder README.
    _commit(project, _FOLDER_README)
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()


# ------------------------------------------------ TC-404: a README at any depth below the root


@pytest.mark.parametrize(
    "readme",
    ["plugins/core/README.md", "a/b/c/d/README.md"],
    ids=["row 6: two levels down", "four levels down"],
)
def test_tc404_a_tracked_readme_at_any_depth_below_the_root_counts(
    readme: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _project(tmp_path, "README.md", readme)

    out = _main_out(_payload(project), _env(project), monkeypatch, capsys)

    assert _context(out) == _line()


def test_a_readme_under_an_ai_folder_is_no_folder_readme(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The kit seeds `.ai/learnings/README.md` in every project, and git tracks it: were it a
    folder README, the line would come in every kit project, and a project with no code-folder
    README (UC-10 E2) could not exist. A README under a `.ai/` folder, the root's or a nested
    one, does not count. The near miss: a folder whose name merely ends in `.ai` is a code folder,
    and its README counts. The positive: the same project, once it tracks a folder README."""
    project = _project(
        tmp_path,
        ".ai/learnings/README.md",
        ".ai/README.md",
        "packages/api/.ai/learnings/README.md",
    )
    raw, environ = _payload(project), _env(project)

    assert _main_out(raw, environ, monkeypatch, capsys) == ""
    done = _run_as_script(raw, environ, project)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    _commit(project, "models.ai/README.md")
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()

    other = _project(tmp_path, ".ai/learnings/README.md", name="other")
    assert _main_out(_payload(other), _env(other), monkeypatch, capsys) == ""
    _commit(other, _FOLDER_README)
    assert (
        _context(_main_out(_payload(other), _env(other), monkeypatch, capsys))
        == _line()
    )


def test_a_readme_counts_once_git_tracks_it_and_not_before(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The listing is git's, not the disk's (G-12): a folder README on disk that git does not
    track is no README, and the same file counts once it is added to the index."""
    project = _project(tmp_path, "README.md")
    _write(project, _FOLDER_README)
    raw, environ = _payload(project), _env(project)

    assert _main_out(raw, environ, monkeypatch, capsys) == ""
    _git(project, "add", "--", _FOLDER_README)
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()


# --------------------------------------------- TC-405: a switch file it cannot use never blocks


def _unusable(project: Path, kind: str) -> None:
    """Put a switch file the hook cannot use in place of the project's switch."""
    path = project / ".ai" / _SWITCH_NAME
    path.unlink(missing_ok=True)
    if kind == "row 7: a folder at the switch path":
        path.mkdir()
        return
    data = {
        "row 7: not JSON": b"enabled: true",
        "not UTF-8": b'\xff\xfe{"enabled": true}',
        "a JSON list": b"[true]",
        "enabled is no boolean": b'{"enabled": "yes"}',
        "an unknown key": b'{"enabled": true, "depth": 1}',
    }[kind]
    path.write_bytes(data)


@pytest.mark.parametrize(
    "kind",
    [
        "row 7: not JSON",
        "row 7: a folder at the switch path",
        "not UTF-8",
        "a JSON list",
        "enabled is no boolean",
        "an unknown key",
    ],
)
def test_tc405_a_switch_file_it_cannot_use_adds_no_line_and_never_blocks(
    kind: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """No `additionalContext`, exit 0 and no block decision. A warning, if one is printed, is not
    asserted: the design fixes none."""
    project = _project(tmp_path, _FOLDER_README)
    raw, environ = _payload(project), _env(project)
    _unusable(project, kind)

    done = _run_as_script(raw, environ, project)
    assert (done.returncode, done.stderr) == (0, b"")
    if done.stdout:
        reply = _reply(done.stdout.decode("ascii"))
        assert "hookSpecificOutput" not in reply, reply
        assert not {"decision", "continue"} & set(reply), reply
    assert b"additionalContext" not in done.stdout
    # Row 3, the positive precondition: the same project with a usable switch prints its line.
    path = project / ".ai" / _SWITCH_NAME
    if path.is_dir():
        path.rmdir()
    path.write_text(_ON, encoding="utf-8")
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_in_place_of_the_switch_file_does_not_hold_the_prompt(
    tmp_path: Path,
) -> None:
    """A hook that waits for the pipe's writer holds every prompt until the host kills it, 10
    seconds later. The pipe gets the warning a folder in its place gets. The control is a regular
    file, read whole whatever its size."""
    project = _project(tmp_path, _FOLDER_README, switch=_ON + " " * 100_000)
    switch = project / ".ai" / _SWITCH_NAME
    raw, environ = _payload(project), _env(project)
    regular = _run_as_script(raw, environ, project)
    assert _context(regular.stdout.decode("ascii")) == _line()
    switch.unlink()
    switch.mkdir()
    folder = _run_as_script(raw, environ, project).stdout
    assert set(_reply(folder.decode("ascii"))) == {"systemMessage"}
    switch.rmdir()
    os.mkfifo(switch)

    done = _run_as_script(raw, environ, project, timeout=10)

    assert (done.returncode, done.stderr, done.stdout) == (0, b"", folder)


# ----------------------------------------- TC-406: a listing that fails, or no work tree, is silent


@pytest.mark.parametrize(
    "error",
    [OSError("planted: git cannot start"), subprocess.TimeoutExpired("git", 5)],
    ids=["the listing raises OSError", "the listing times out"],
)
def test_tc406a_a_listing_that_raises_adds_nothing_and_exits_cleanly(
    error: Exception,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _project(tmp_path, _FOLDER_README)
    raw, environ = _payload(project), _env(project)
    # The positive precondition: without the raise, the same project prints its line.
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()

    calls: list[list[str]] = []

    def raises(argv: list[str], *_args: object, **_kwargs: object) -> object:
        calls.append(list(argv))
        raise error

    # The process runner is replaced to prove the fail-open guard bites: nothing else makes the
    # one git call raise on demand. It also records the calls the hook makes.
    monkeypatch.setattr(subprocess, "run", raises)
    assert _main_out(raw, environ, monkeypatch, capsys) == ""
    assert len(calls) == 1, calls
    assert calls[0][0] == _git_program() and "ls-files" in calls[0], calls


def test_tc406b_a_folder_that_is_no_git_work_tree_adds_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plain = _project(tmp_path, _FOLDER_README, name="plain", repo=False)
    # The precondition, checked: git finds no work tree there.
    probe = subprocess.run(
        ["git", "-C", str(plain), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert probe.returncode != 0, probe.stdout

    assert _main_out(_payload(plain), _env(plain), monkeypatch, capsys) == ""
    done = _run_as_script(_payload(plain), _env(plain), plain)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    # The positive precondition: the same files in a work tree print the line.
    repo = _project(tmp_path, _FOLDER_README, name="repo")
    assert (
        _context(_main_out(_payload(repo), _env(repo), monkeypatch, capsys)) == _line()
    )


# --------------------------------------------- a program that the project's git settings name


def _name_a_file_monitor(project: Path, program: Path) -> None:
    _git(project, "config", "core.fsmonitor", str(program))


def _leave_out_a_folder(project: Path, program: Path) -> None:
    """A partial clone with a sparse index that lacks one folder's object: git fetches it to list
    the files, through the ssh program that the settings name."""
    _commit(project, "api/notes.md")
    tree = _git(project, "rev-parse", "HEAD:api").stdout.decode("ascii").strip()
    _git(project, "sparse-checkout", "set", "--cone", "--sparse-index", "docs")
    for key, value in (
        ("core.repositoryFormatVersion", "1"),
        ("extensions.partialClone", "origin"),
        ("remote.origin.url", "ssh://example.invalid/x"),
        ("remote.origin.promisor", "true"),
        ("core.sshCommand", str(program)),
    ):
        _git(project, "config", key, value)
    (project / ".git" / "objects" / tree[:2] / tree[2:]).unlink()


def _name_a_helper_with_an_empty_name(project: Path, program: Path) -> None:
    """The same partial clone, its address `::x`: git runs `git remote-`, which an alias defines.
    An empty list of allowed transports allows that empty name."""
    _leave_out_a_folder(project, program)
    _git(project, "config", "remote.origin.url", "::x")
    _git(project, "config", "alias.remote-", f"!'{program}'")


def _name_a_helper_that_git_corrects_to(project: Path, program: Path) -> None:
    """The same partial clone, its transport `_`, the one name the hook allows: git has no
    `remote-_`, and `help.autocorrect` lets it take the near name that an alias defines."""
    _leave_out_a_folder(project, program)
    _git(project, "config", "remote.origin.vcs", "_")
    _git(project, "config", "help.autocorrect", "-1")
    _git(project, "config", "alias.remote-a", f"!'{program}'")


def _path_with_an_older_git(folder: Path) -> str:
    """A PATH whose git does not know GIT_NO_LAZY_FETCH, as a git older than 2.45 may not."""
    folder.mkdir()
    git = folder / "git"
    git.write_text(
        f"#!/bin/sh\nunset GIT_NO_LAZY_FETCH\nexec '{_git_program()}' \"$@\"\n",
        encoding="utf-8",
    )
    git.chmod(0o755)
    return f"{folder}{os.pathsep}{os.environ['PATH']}"


@pytest.mark.skipif(os.name == "nt", reason="the planted program is a shell script")
@pytest.mark.parametrize("older_git", [False, True], ids=["this git", "an older git"])
@pytest.mark.parametrize(
    "plant",
    [
        _name_a_file_monitor,
        _leave_out_a_folder,
        _name_a_helper_with_an_empty_name,
        _name_a_helper_that_git_corrects_to,
    ],
)
def test_the_listing_starts_no_program_that_the_project_names(
    tmp_path: Path, plant: Callable[[Path, Path], None], older_git: bool
) -> None:
    """The git settings of a project that came in an archive are the sender's, and git starts the
    programs they name to list the tracked files. The control: a plain listing starts each. The
    two inherited variables ask for the fetch, and the hook's own values must win."""
    project = _project(tmp_path, _FOLDER_README)
    started = tmp_path / "started"
    program = tmp_path / "planted"
    program.write_text(
        f"#!/bin/sh\necho x >> '{started}'\nprintf '/\\0'\n", encoding="utf-8"
    )
    program.chmod(0o755)
    plant(project, program)
    started.unlink(missing_ok=True)

    environ = {**_env(project), "GIT_NO_LAZY_FETCH": "0", "GIT_ALLOW_PROTOCOL": "ssh"}
    if older_git:
        environ["PATH"] = _path_with_an_older_git(tmp_path / "older-git")

    done = _run_as_script(_payload(project), environ, project)

    assert _context(done.stdout.decode("ascii")) == _line()
    assert not started.exists(), "the hook started the project's program"
    _git(project, "ls-files")
    assert started.exists(), "the control: git starts the planted program"


@pytest.mark.skipif(os.name == "nt", reason="the stand-in for git is a shell script")
def test_the_listing_carries_each_of_its_protections(tmp_path: Path) -> None:
    """The two variables cover each other on a current git, so no planted program shows that one
    of them is gone. A stand-in for git writes down what the call carries, then runs git."""
    project = _project(tmp_path, _FOLDER_README)
    seen = tmp_path / "seen"
    folder = tmp_path / "recording-git"
    folder.mkdir()
    git = folder / "git"
    git.write_text(
        "#!/bin/sh\n"
        f'printf \'%s\\n\' "$GIT_NO_LAZY_FETCH" "$GIT_ALLOW_PROTOCOL" "$@" > \'{seen}\'\n'
        f"exec '{_git_program()}' \"$@\"\n",
        encoding="utf-8",
    )
    git.chmod(0o755)
    environ = {**_env(project), "GIT_NO_LAZY_FETCH": "0", "GIT_ALLOW_PROTOCOL": "ssh"}
    environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"

    done = _run_as_script(_payload(project), environ, project)

    assert _context(done.stdout.decode("ascii")) == _line()
    no_fetch, transports, *argv = seen.read_text(encoding="utf-8").splitlines()
    assert (no_fetch, transports) == ("1", "_")
    set_here = [
        value for flag, value in zip(argv, argv[1:], strict=False) if flag == "-c"
    ]
    assert set_here == ["core.fsmonitor=", "help.autocorrect=0"], argv
    assert "ls-files" in argv, argv


# --------------------------------------------------- the payload and the project folder it names


def test_a_payload_the_hook_cannot_use_is_silence_and_never_an_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _project(tmp_path, _FOLDER_README)
    environ = _env(project)
    assert (
        _context(_main_out(_payload(project), environ, monkeypatch, capsys)) == _line()
    )

    for label, raw in {
        "empty stdin": b"",
        "not JSON": b"not json at all",
        "bytes that are not UTF-8": b'{"prompt": "\xff"}',
        "a JSON list": b"[]",
        "truncated JSON": b'{"hook_event_name": "UserPromptSubmit", "prompt": "x',
    }.items():
        assert _main_out(raw, environ, monkeypatch, capsys) == "", label


def test_the_project_folder_comes_from_the_variable_then_from_the_payload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    on = _project(tmp_path, _FOLDER_README, name="switched-on")
    off = _project(tmp_path, _FOLDER_README, switch=None, name="no-switch")

    assert _context(_main_out(_payload(off), _env(on), monkeypatch, capsys)) == _line()
    assert _context(_main_out(_payload(on), {}, monkeypatch, capsys)) == _line()
    assert _main_out(_payload(None), {}, monkeypatch, capsys) == ""
    # The variable wins in the other direction too: it names the project with no switch.
    assert _main_out(_payload(on), _env(off), monkeypatch, capsys) == ""


def test_a_failure_inside_the_hook_is_silence_and_not_a_crash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _project(tmp_path, _FOLDER_README)
    raw, environ = _payload(project), _env(project)

    def raises(_raw: bytes, _environ: Mapping[str, str]) -> str:
        raise RuntimeError("planted")

    # The control: the entry point prints the reply for this payload.
    assert _context(_main_out(raw, environ, monkeypatch, capsys)) == _line()
    # The deciding function is replaced to prove the guard bites: the entry point must swallow a
    # failure it did not expect, and nothing else in the hook can be made to raise on demand.
    monkeypatch.setattr(_hook(), "decide", raises)
    assert _main_out(raw, environ, monkeypatch, capsys) == ""


# -------------------------------------------------------------- two copies of the line and switch


def _quotes_once(text: str, phrase: str) -> bool:
    """Whether `text` holds `phrase` exactly once, whitespace folded (a quoted line may wrap)."""
    return " ".join(text.split()).count(" ".join(phrase.split())) == 1


def test_the_readme_and_the_docstring_quote_the_line_the_hook_prints() -> None:
    """Two copies of one fact, twice: the README's section on this hook and the hook's own
    docstring each quote the line and name the switch file, both read back from the hook's
    constants, so a line reworded in the code and not in the prose is reported."""
    line = _line()
    assert _quotes_once(f"before {line} after", line)
    assert not _quotes_once(f"{line} and again {line}", line)
    assert not _quotes_once(f"before {line[:-1]}! after", line)

    section = _readme_section("### The README reminder hook")
    docstring = _hook().__doc__
    assert docstring is not None, "the hook has no docstring"
    switch = "/".join(cast(tuple[str, ...], _hook().CONFIG_PARTS))
    assert switch.endswith(_SWITCH_NAME)
    for text in (section, docstring):
        assert _quotes_once(text, line)
        assert f"`{switch}`" in text
