"""The pre-push hygiene gate, driven the way a push drives it.

Every case builds a throwaway clone and a bare remote in `tmp_path`, points the clone's
`core.hooksPath` at this checkout's `.githooks/` (the shell wrapper, which runs
`check_pushed.py` from beside this file), and runs a real `git push`; the hook then runs
the real `uv`, `git` and the hygiene test modules. Cases that need the hook's own exit
code run it directly with the ref lines git would give it on standard input. Nothing is
mocked: what is under test is what git hands a pre-push hook (the ref lines on standard
input, an all-zero local sha for a deletion and an all-zero remote sha for a new branch),
and a stand-in for git would test the stand-in.

Two properties make a green "push went" case mean something:

* **The banner.** The checker prints one banner line first on every run, and every case
  that pushes also expects it in git's output. A hook that did not run cannot pass: git
  skips a hook that is not executable, and a wrong `core.hooksPath` runs nothing.
* **The counts.** A clean push also expects the range the gate read and the number of
  messages and added lines, which the case computes from the commits it made, so a gate
  that read nothing cannot pass.

Every forbidden text below is built at run time from parts (a home path joined, a token
with a random body, an id made by `uuid`), because this repository is public and a file
that held one would be refused by the scans it tests. The banner, the class names and the
message fragments are spelled out here, so the tests state the contract instead of
echoing the module.

Isolation. Each case runs git with every `GIT_*` variable of the outer process removed,
the global configuration pointed at an empty file, the system configuration switched off,
`XDG_CONFIG_HOME`, where git also looks for attributes, pointed at a folder that is not there,
and a ceiling above the repository, so a temporary folder inside another checkout cannot
be mistaken for a repository of its own. `UV_PROJECT_ENVIRONMENT` points at this suite's
own environment, so the hook builds none.
"""

import ast
import dataclasses
import os
import secrets
import shutil
import subprocess
import sys
import time
import unicodedata
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import check_pushed
import pytest
from test_content_safety import (
    _ID_PLANTS,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit.programs import find_program

_KIT_ROOT = Path(__file__).resolve().parents[1]
_HOOKS_DIR = _KIT_ROOT / ".githooks"
_HOOK = _HOOKS_DIR / "pre-push"
_CHECKER = Path(__file__).resolve().with_name("check_pushed.py")
_PYPROJECT = _KIT_ROOT / "pyproject.toml"
_GIT = find_program("git")

# What the checker prints, as the tests rely on it. The banner names the checker's own
# file, so no message of the `sh` wrapper (which stops before the checker runs) can pass
# for it.
_BANNER = "pre-push hygiene gate (tests/check_pushed.py)"
_CLEAN = "clean: nothing forbidden in the pushed range"
_NO_NAMES = "no consumer names were given"
_EMPTY_FILE_STATEMENT = "an empty file states that there are no names"
_CLASS_NAME = "consumer name from the deny list"
_CLASS_PATH = "home or drive path"
_CLASS_CREDENTIAL = "credential shape"
_CLASS_SESSION_ID = "session id"
_CLASS_LISTED_ID = "listed session id"
_CLASS_INTERNAL = "internal reference"
_CLASS_SOURCE_PROJECT = "source-project reference"
_CLASS_ATTRIBUTION = "attribution trailer"
_OPT_OUT = "git config --unset core.hooksPath"
_LIST_NAME = "push-deny-list"
_UNKNOWN_REMOTE = "only the remote commit of each ref line counts as published"

_ZEROS = "0" * 40
_TIMEOUT_SECONDS = 300

_NOT_IMPORTED = "the module `test_content_safety` could not be imported"
_UNEXPECTED = "unexpected failure in the checker"

_CHECKER_AND_ITS_TABLES = (
    "tests/check_pushed.py",
    "tests/test_publication_hygiene.py",
    "tests/test_assets.py",
    "tests/test_content_safety.py",
    "tests/test_commit_message_hygiene.py",
    "plugins/core/skills/session-retrospective/scripts/extract_sessions.py",
)

# The imported tables, scopes and allowlists the checker must use, by name: a name that is
# gone from its source means the checker inlined or dropped one.
_IMPORTED_NAMES = (
    "_FORBIDDEN",
    "_ALLOWLIST",
    "_ALREADY_COVERED",
    "_is_read",
    "_SCANNED_SUFFIXES",
    "_INTERNAL_IDS",
    "_PAYLOAD",
    "_ID_SUFFIXES",
    "_CONFIDENTIALITY",
    "_ALLOWED_SUBJECTS",
    "LEAK_PATTERNS",
    "DOC_EXAMPLE_ALLOWLIST",
)


@dataclass(frozen=True)
class _Outcome:
    returncode: int
    output: str  # stdout and stderr in the order they were written


@dataclass(frozen=True)
class _Lab:
    folder: Path
    remote: Path
    clone: Path
    env: Mapping[str, str]

    @property
    def deny_list(self) -> Path:
        return self.clone / ".git" / "info" / _LIST_NAME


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
        GIT_CONFIG_NOSYSTEM="1",
        XDG_CONFIG_HOME=str(folder / "no-user-configuration"),
        GIT_CEILING_DIRECTORIES=str(folder),
        PYTHONDONTWRITEBYTECODE="1",
        UV_PROJECT_ENVIRONMENT=sys.prefix,
    )
    return env


def _run(
    argv: Sequence[str], *, cwd: Path, env: Mapping[str, str], stdin: str = ""
) -> _Outcome:
    done = subprocess.run(
        list(argv),
        cwd=cwd,
        env=dict(env),
        input=stdin.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    return _Outcome(done.returncode, done.stdout.decode("utf-8", errors="replace"))


def _git(lab: _Lab, *argv: str, stdin: str = "") -> _Outcome:
    return _run([_GIT, *argv], cwd=lab.clone, env=lab.env, stdin=stdin)


def _git_ok(lab: _Lab, *argv: str, stdin: str = "") -> str:
    outcome = _git(lab, *argv, stdin=stdin)
    if outcome.returncode != 0:  # pragma: no cover - fixture setup failure
        pytest.fail(
            f"fixture `git {' '.join(argv)}` exited {outcome.returncode}: "
            + outcome.output
        )
    return outcome.output


def _make_lab(folder: Path, *, deny: str | None, hooks: bool = True) -> _Lab:
    """A clone with one pushed commit and a bare remote; the hook is switched on last, so
    the setup is never judged by it. `deny` is the deny list's text, or None for none."""
    env = _isolated_env(folder)
    remote = folder / "remote.git"
    clone = folder / "clone"
    remote.mkdir()
    clone.mkdir()
    lab = _Lab(folder, remote, clone, env)
    _run([_GIT, "init", "-q", "--bare", "--initial-branch=main"], cwd=remote, env=env)
    _git_ok(lab, "init", "-q", "--initial-branch=main")
    _git_ok(lab, "config", "user.name", "hook test")
    _git_ok(lab, "config", "user.email", "hook-test@example.invalid")
    _git_ok(lab, "remote", "add", "origin", str(remote))
    _write_commit(lab, {"README.md": "# readme\n"}, "init")
    _git_ok(lab, "push", "-q", "-u", "origin", "main")
    if deny is not None:
        lab.deny_list.parent.mkdir(parents=True, exist_ok=True)
        lab.deny_list.write_text(deny, encoding="utf-8")
    if hooks:
        _git_ok(lab, "config", "core.hooksPath", _HOOKS_DIR.as_posix())
    return lab


def _write_commit(
    lab: _Lab, files: Mapping[str, str], message: str = "a clean subject"
) -> str:
    """Write the files, commit them without the commit hook, and return the new sha."""
    for relative, text in files.items():
        target = lab.clone / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
    _git_ok(lab, "add", "-A")
    _git_ok(lab, "commit", "-q", "--no-verify", "-F", "-", stdin=message)
    return _head(lab)


def _remove_in_commit(lab: _Lab, relative: str, message: str = "take it out") -> str:
    (lab.clone / relative).write_text("nothing here\n", encoding="utf-8")
    _git_ok(lab, "add", "-A")
    _git_ok(lab, "commit", "-q", "--no-verify", "-F", "-", stdin=message)
    return _head(lab)


def _head(lab: _Lab) -> str:
    return _git_ok(lab, "rev-parse", "HEAD").strip()


def _remote_branch(lab: _Lab, branch: str) -> str:
    done = _run(
        [_GIT, "rev-parse", "--verify", "-q", f"refs/heads/{branch}"],
        cwd=lab.remote,
        env=lab.env,
    )
    return done.output.strip() if done.returncode == 0 else ""


def _push(lab: _Lab, *refspec: str, verify: bool = True) -> _Outcome:
    argv = ["push", "origin", *refspec]
    if not verify:
        argv.insert(1, "--no-verify")
    return _git(lab, *argv)


def _ref_line(ref: str, local: str, remote: str) -> str:
    return f"{ref} {local} {ref} {remote}\n"


def _run_hook(
    lab: _Lab,
    stdin: str,
    *,
    hook: Path = _HOOK,
    env: Mapping[str, str] | None = None,
    arguments: Sequence[str] | None = None,
) -> _Outcome:
    """The hook run directly, as git runs it: the remote's name and address as arguments,
    by default those of `origin`, and the ref lines on stdin."""
    return _run(
        [str(hook), *(("origin", str(lab.remote)) if arguments is None else arguments)],
        cwd=lab.clone,
        env=lab.env if env is None else env,
        stdin=stdin,
    )


def _short(sha: str) -> str:
    return sha[:8]


def _lines(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def _read_line(messages: int, added: int, binary: int = 0) -> str:
    return f"read: messages {messages}, added lines {added}, binary files not read {binary}"


def _a_name() -> str:
    """A synthetic consumer name, new on every run, with a hyphen to split at."""
    return f"quasar{secrets.token_hex(3)}-widgets"


def _mac_home() -> str:
    return "/" + "Users" + "/someone/notes.md"


def _linux_home() -> str:
    return "/" + "home" + "/someone/notes.md"


def _drive_path() -> str:
    return "C" + ":" + "\\" + "Users" + "\\someone"


def _a_token() -> str:
    return "gh" + "p_" + secrets.token_hex(18)


def _a_session_id() -> str:
    return str(uuid.uuid4())


def _attribution_trailer() -> str:
    return "Co-Authored" + "-By: Someone <someone@example.invalid>"


def _refusal(sha: str, where: str, klass: str) -> str:
    return f"refused: {_short(sha)} {where}: {klass}"


def _refusals(outcome: _Outcome) -> set[str]:
    """Every finding the gate refused, so a case can state all of them and no other."""
    return {x for x in outcome.output.splitlines() if x.startswith("refused: ")}


def _unread(outcome: _Outcome) -> set[str]:
    """What the gate says of the files it did not read."""
    mark = "not read: "
    lines = outcome.output.splitlines()
    return {x.removeprefix(mark) for x in lines if x.startswith(mark)}


def _bare_repository(lab: _Lab, name: str) -> Path:
    path = lab.folder / name
    _git_ok(lab, "init", "-q", "--bare", "--initial-branch=main", str(path))
    return path


def _copy_of_the_checker(kit: Path) -> Path:
    """The checker and every module its tables come from, at the same places under `kit`."""
    for relative in _CHECKER_AND_ITS_TABLES:
        target = kit / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(_KIT_ROOT / relative, target)
    return kit / "tests" / _CHECKER.name


def _assert_pushed(lab: _Lab, before: str, outcome: _Outcome) -> None:
    assert outcome.returncode == 0, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert _CLEAN in outcome.output, outcome.output
    assert _remote_branch(lab, "main") != before, "the push did not move the remote"


def _assert_refused(
    lab: _Lab, before: str, outcome: _Outcome, *findings: str, branch: str = "main"
) -> None:
    assert outcome.returncode != 0, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert _CLEAN not in outcome.output, outcome.output
    for finding in findings:
        assert finding in outcome.output, f"{finding!r} not named:\n{outcome.output}"
    assert _remote_branch(lab, branch) == before, "a refused push moved the remote"


# --- AC-01: a clean push -----------------------------------------------------------------


def test_a_clean_push_prints_what_it_read_and_goes(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-01, also NFR-02)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    _write_commit(lab, {"docs/one.md": _lines("# one", "text", "more")}, "first")
    tip = _write_commit(lab, {"docs/two.md": _lines("# two", "a", "b", "c")}, "second")

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert _remote_branch(lab, "main") == tip
    assert f"range refs/heads/main: {_short(before)}..{_short(tip)}" in outcome.output
    assert _read_line(messages=2, added=7) in outcome.output, outcome.output
    assert "deny list: 1 name" in outcome.output, outcome.output


def test_allowlisted_text_goes_and_a_test_uuid_is_reported(tmp_path: Path) -> None:
    """The tests' own scope and allowlist apply: a home-path shape in a file the
    allowlist names is not refused, and a UUID shape outside the plugin payload is
    reported, not refused. (push-hygiene-gate#TC-01b, also NFR-01)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    _write_commit(
        lab,
        {
            "CONTRIBUTING.md": _lines("# contributing", f"never write {_mac_home()}"),
            "tests/test_demo.py": _lines("# demo", f'ID = "{_a_session_id()}"'),
        },
    )

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert _read_line(messages=1, added=4) in outcome.output, outcome.output
    reported = [line for line in outcome.output.splitlines() if "reported:" in line]
    assert len(reported) == 1, outcome.output
    assert "tests/test_demo.py:2" in reported[0], reported
    assert _CLASS_SESSION_ID in reported[0], reported
    assert "CONTRIBUTING.md" not in "".join(reported), reported


def test_text_outside_a_tables_own_scope_goes(tmp_path: Path) -> None:
    """Each table keeps its test's scope and allowlist: a file kind the tests do not scan, a
    skill file allowed to quote the shape, the documented example key and an internal
    reference outside the payload all go. (push-hygiene-gate#TC-01c, also NFR-01)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    example = "sk" + "-content-reduction-spec"
    _write_commit(
        lab,
        {
            "scripts/run.sh": _lines(f"cd {_mac_home()}"),
            "plugins/core/skills/skill-reviewer/SKILL.md": _lines(_mac_home()),
            "docs/example.md": _lines(f"the slug {example}"),
            "docs/ids.md": _lines(_ID_PLANTS["an internal request id"]),
        },
    )

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert "reported:" not in outcome.output, outcome.output
    assert _read_line(messages=1, added=4) in outcome.output, outcome.output


def test_a_short_entry_does_not_refuse_ordinary_words(tmp_path: Path) -> None:
    """Letters inside a word, or of two words the entry does not separate there, are not an
    entry of fewer than 6. (push-hygiene-gate#TC-01d)"""
    lab = _make_lab(tmp_path, deny=_lines("ata", "K&O", "rdina"))
    before = _remote_branch(lab, "main")
    text = "ordinary metadata, one at a time, no atavism; ask others for a token"
    _write_commit(lab, {"docs/ok.md": _lines(text, "at", "a")}, text)

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert "deny list: 3 name" in outcome.output, outcome.output


def test_a_deleted_branch_has_nothing_to_read(tmp_path: Path) -> None:
    """git gives an all-zero local sha for a deletion. (push-hygiene-gate#TC-01e)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _git_ok(lab, "switch", "-q", "-c", "topic")
    _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "topic", verify=False).returncode == 0

    outcome = _push(lab, ":topic")

    assert outcome.returncode == 0, outcome.output
    assert "range refs/heads/topic: deleted" in outcome.output, outcome.output
    assert _read_line(messages=0, added=0) in outcome.output, outcome.output
    assert _remote_branch(lab, "topic") == ""


def test_a_binary_file_is_counted_as_not_read(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-01f)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    _write_commit(lab, {"docs/x.bin": f"\0{name}\n", "docs/ok.md": _lines("# ok")})

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert _read_line(messages=1, added=1, binary=1) in outcome.output, outcome.output


def test_ordinary_words_are_not_a_name(tmp_path: Path) -> None:
    """The letters of a long entry run from inside one ordinary word into the next, on one
    line or over two, or begin with the `s` of a possessive; those of a short entry stand
    apart with other separators than its own. (push-hygiene-gate#TC-01g)"""
    names = ("Ndline", "Theend", "Ndofli", "Stable", "K&O")
    lab = _make_lab(tmp_path, deny=_lines(*names))
    before = _remote_branch(lab, "main")
    text = _lines(
        "a command line, and",
        "line by line to the endpoint",
        "a band of lights",
        "the app's table, `app`'s table, THE APP\u2019S TABLE",
        'strftime("%K:%O")',
        "for k, o in pairs: k/o, k-o, k o",
    )
    _write_commit(lab, {"docs/ok.md": text}, f"a subject\n\n{text}")

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert "deny list: 5 name" in outcome.output, outcome.output


def test_an_escape_that_names_no_character_is_text(tmp_path: Path) -> None:
    """Cut short, out of range or unknown, it stops nothing. (push-hygiene-gate#TC-01h)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    text = _lines(
        r"\u12 \x \xg1 \U0011 \UFFFFFFFF \uD83D \q \\ %zz %E9 %",
        "&#xFFFFFFFF; &#; &none; & \\",
    )
    _write_commit(lab, {"docs/ok.md": text}, f"a subject\n\n{text}")

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert _read_line(messages=1, added=2) in outcome.output, outcome.output


def test_only_the_changed_lines_of_a_renamed_file_are_read(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-01i)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    old = [f"line {number}" for number in range(9)]
    _write_commit(lab, {"docs/old.md": _lines(*old, f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    before = _remote_branch(lab, "main")
    _git_ok(lab, "mv", "docs/old.md", "docs/new.md")
    _write_commit(lab, {"docs/new.md": _lines("first", *old[1:], f"uses {name}")})

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert _read_line(messages=1, added=1) in outcome.output, outcome.output


def test_a_ref_name_with_blanks_is_parsed(tmp_path: Path) -> None:
    """git hands the hook the source of a refspec as it was typed.
    (push-hygiene-gate#TC-01j)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    tip = _write_commit(lab, {"docs/ok.md": _lines("# ok")})

    outcome = _push(lab, "HEAD@{0 days ago}:refs/heads/topic")

    assert outcome.returncode == 0, outcome.output
    assert "range HEAD@{0 days ago}: new" in outcome.output, outcome.output
    assert _remote_branch(lab, "topic") == tip


def test_the_files_not_read_are_named(tmp_path: Path) -> None:
    """A text file that an attribute or its size makes git call binary is not read either,
    so its path is printed; a binary file that a commit only deletes publishes nothing. The
    paths are those of an addition, a change, a rename and a merge.
    (push-hygiene-gate#TC-01k)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    first = {
        "docs/hidden.dat": _lines("text"),
        "docs/large.md": "x" * 3000,
        "docs/x and y.bin": "\0one",
        'docs/q"uo.bin': "\0one",
        "docs/old.bin": "\0" + secrets.token_hex(400),
    }
    sha = _write_commit(lab, {**first, "docs/gone.bin": "\0one"})
    (lab.clone / ".git" / "info" / "attributes").write_text("*.dat -diff\n")
    _git_ok(lab, "config", "core.bigFileThreshold", "2000")
    added = _push(lab, "main")
    _git_ok(lab, "switch", "-q", "-c", "side")
    side = _write_commit(lab, {"docs/x and y.bin": "\0side"})
    _git_ok(lab, "switch", "-q", "main")
    _git_ok(lab, "rm", "-q", "docs/gone.bin")
    _git_ok(lab, "mv", "docs/old.bin", "docs/new.bin")
    moved = first["docs/old.bin"] + "more"
    main = _write_commit(lab, {"docs/x and y.bin": "\0main", "docs/new.bin": moved})
    assert _git(lab, "merge", "side").returncode != 0, "the merge did not conflict"
    merge = _write_commit(lab, {"docs/x and y.bin": "\0both"}, "merge side")

    changed = _push(lab, "main")

    assert added.returncode == 0, added.output
    assert _unread(added) == {
        *(f"{_short(sha)} {path}" for path in first if '"' not in path),
        f'{_short(sha)} docs/q\\"uo.bin',
        f"{_short(sha)} docs/gone.bin",
    }
    assert _read_line(messages=1, added=0, binary=6) in added.output, added.output
    assert changed.returncode == 0, changed.output
    assert _unread(changed) == {
        f"{_short(side)} docs/x and y.bin",
        f"{_short(main)} docs/x and y.bin",
        f"{_short(main)} docs/new.bin",
        f"{_short(merge)} docs/x and y.bin",
    }
    assert _read_line(messages=3, added=0, binary=4) in changed.output, changed.output


def test_at_most_ten_files_not_read_are_named(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-01l)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    _write_commit(lab, {f"docs/{number}.bin": "\0" for number in range(13)})

    outcome = _push(lab, "main")

    assert outcome.returncode == 0, outcome.output
    unread = _unread(outcome)
    assert len(unread) == 11 and "3 more" in unread, outcome.output
    assert _read_line(messages=1, added=0, binary=13) in outcome.output, outcome.output


def test_many_hits_in_one_file_take_one_pass() -> None:
    """50,000 lines that each hold a session id took 13 seconds when every hit counted its
    line from the top, and take well under one now. (push-hygiene-gate#TC-01m)"""
    patterns = check_pushed.load_tables().session_ids
    text = "\n".join([_a_session_id()] * 50_000)

    start = time.process_time()
    hits = check_pushed.pattern_hits([(3, text)], patterns, _CLASS_SESSION_ID)
    spent = time.process_time() - start

    assert [number for number, _ in hits] == list(range(3, 50_003))
    assert spent < 4, f"{spent:.1f} s"


# --- AC-02: a forbidden class in the pushed range ----------------------------------------


def test_a_deny_list_name_in_an_added_line_refuses_the_push(tmp_path: Path) -> None:
    """The planted known positive; the hook run directly gives the exit code.
    (push-hygiene-gate#TC-02a, also NFR-02)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab, {"docs/notes.md": _lines("# notes", "", f"see the {name.upper()} setup")}
    )

    outcome = _push(lab, "main")
    direct = _run_hook(lab, _ref_line("refs/heads/main", sha, before))

    _assert_refused(
        lab,
        before,
        outcome,
        f"refused: {_short(sha)} docs/notes.md:3: {_CLASS_NAME}",
    )
    assert direct.returncode == 1, direct.output
    assert f"refused: {_short(sha)} docs/notes.md:3: {_CLASS_NAME}" in direct.output


def test_a_name_split_over_two_added_lines_refuses_the_push(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-02b)"""
    name = _a_name()
    head, tail = name.split("-")
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab, {"docs/notes.md": _lines("# notes", f'left = "see {head}-', f'{tail} x"')}
    )

    outcome = _push(lab, "main")

    _assert_refused(
        lab, before, outcome, f"refused: {_short(sha)} docs/notes.md:2: {_CLASS_NAME}"
    )


def test_a_home_path_in_an_added_line_refuses_the_push(tmp_path: Path) -> None:
    """The macOS form, the Linux form and a drive-letter form, each joined at run time.
    (push-hygiene-gate#TC-02c)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {
            "docs/paths.md": _lines(
                "# paths", f"mac {_mac_home()}", f"linux {_linux_home()}"
            ),
            "docs/drive.md": _lines("# drive", f"win {_drive_path()}"),
        },
    )

    outcome = _push(lab, "main")

    _assert_refused(
        lab,
        before,
        outcome,
        f"refused: {_short(sha)} docs/paths.md:2: {_CLASS_PATH}",
        f"refused: {_short(sha)} docs/paths.md:3: {_CLASS_PATH}",
        f"refused: {_short(sha)} docs/drive.md:2: {_CLASS_PATH}",
    )


def test_a_credential_shape_in_an_added_line_refuses_the_push(tmp_path: Path) -> None:
    """The token is never printed back. (push-hygiene-gate#TC-02d)"""
    token = _a_token()
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/config.md": _lines("# config", f"token = {token}")})

    outcome = _push(lab, "main")

    _assert_refused(
        lab,
        before,
        outcome,
        f"refused: {_short(sha)} docs/config.md:2: {_CLASS_CREDENTIAL}",
    )
    assert token not in outcome.output, "the refusal printed the credential back"


def test_a_session_id_in_a_payload_file_refuses_the_push(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-02e)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {"plugins/core/notes.md": _lines("# notes", f"recorded by {_a_session_id()}")},
    )

    outcome = _push(lab, "main")

    _assert_refused(
        lab,
        before,
        outcome,
        f"refused: {_short(sha)} plugins/core/notes.md:2: {_CLASS_SESSION_ID}",
    )


def test_an_attribution_trailer_in_a_message_refuses_the_push(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-02f)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    message = f"a clean subject\n\nA body.\n\n{_attribution_trailer()}\n"
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")}, message)

    outcome = _push(lab, "main")

    _assert_refused(
        lab,
        before,
        outcome,
        f"refused: {_short(sha)} message:5: {_CLASS_ATTRIBUTION}",
    )


def test_a_deny_list_name_in_a_message_refuses_the_push(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-02g)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")}, f"wire up {name}")

    outcome = _push(lab, "main")

    _assert_refused(
        lab, before, outcome, f"refused: {_short(sha)} message:1: {_CLASS_NAME}"
    )


def test_a_name_added_and_removed_in_one_push_is_still_refused(tmp_path: Path) -> None:
    """A later commit that takes the text out leaves it readable in the earlier one, so
    the range is read one commit at a time. (push-hygiene-gate#TC-02h)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    first = _write_commit(lab, {"docs/notes.md": _lines("# notes", f"uses {name}")})
    second = _remove_in_commit(lab, "docs/notes.md")

    outcome = _push(lab, "main")

    _assert_refused(
        lab, before, outcome, f"refused: {_short(first)} docs/notes.md:2: {_CLASS_NAME}"
    )
    assert f"refused: {_short(second)}" not in outcome.output, outcome.output


def test_a_listed_session_id_written_in_fragments_refuses_the_push(
    tmp_path: Path,
) -> None:
    """(push-hygiene-gate#TC-02i)"""
    listed = _a_session_id()
    lab = _make_lab(tmp_path, deny=_lines(listed))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {"docs/notes.md": _lines("# notes", f'ID = ("{listed[:15]}" "{listed[15:]}")')},
    )

    outcome = _push(lab, "main")

    _assert_refused(
        lab,
        before,
        outcome,
        f"refused: {_short(sha)} docs/notes.md:2: {_CLASS_LISTED_ID}",
    )


def test_every_written_form_of_a_name_refuses_the_push(tmp_path: Path) -> None:
    """Joined, camel-case, underscored, inside a longer word (an entry of 6 letters and
    digits too), and broken inside a word over two lines. (push-hygiene-gate#TC-02j)"""
    name, six = _a_name(), f"q{secrets.token_hex(2)}z"
    head, tail = name.split("-")
    lab = _make_lab(tmp_path, deny=_lines(name, six))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {
            "a/joined.md": _lines(f"see https://{head}{tail}.example/"),
            "a/camel.md": _lines(f"class {head.capitalize()}{tail.capitalize()}:"),
            "a/underscored.md": _lines(f"{head}__{tail}"),
            "a/inside.md": _lines(
                f"the my{head}{tail}client", f"the x{six}y", f"my{head}-{tail}client"
            ),
            "a/broken.md": _lines("# notes", f"see {head[:4]}", f"{head[4:]}-{tail}"),
        },
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "a/joined.md:1", _CLASS_NAME),
        _refusal(sha, "a/camel.md:1", _CLASS_NAME),
        _refusal(sha, "a/underscored.md:1", _CLASS_NAME),
        _refusal(sha, "a/inside.md:1", _CLASS_NAME),
        _refusal(sha, "a/inside.md:2", _CLASS_NAME),
        _refusal(sha, "a/inside.md:3", _CLASS_NAME),
        _refusal(sha, "a/broken.md:2", _CLASS_NAME),
    }


def test_a_short_entry_at_word_edges_refuses_the_push(tmp_path: Path) -> None:
    """A separator, a line end and a change from lower to upper case are word edges.
    (push-hygiene-gate#TC-02k)"""
    lab = _make_lab(tmp_path, deny=_lines("ata", "K&O"))
    before = _remote_branch(lab, "main")
    lines = (
        "see ATA-12",
        "new myAtaClient",
        "the aTa shop",
        "K & O",
        "KO_key",
        "by ata",
    )
    sha = _write_commit(lab, {"docs/short.md": _lines(*lines)})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"docs/short.md:{number}", _CLASS_NAME)
        for number in range(1, len(lines) + 1)
    }


def test_a_name_past_the_first_run_and_the_subject_is_seen(tmp_path: Path) -> None:
    """The second changed place of a file, and the body of a message.
    (push-hygiene-gate#TC-02l)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _write_commit(lab, {"docs/a.md": _lines("1", "2", "3", "4", "5")})
    assert _push(lab, "main", verify=False).returncode == 0
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {"docs/a.md": _lines("one", "2", "3", "4", f"five {name}")},
        f"a clean subject\n\nA body.\nIt uses {name}.\n",
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "docs/a.md:5", _CLASS_NAME),
        _refusal(sha, "message:4", _CLASS_NAME),
    }


def test_a_decomposed_letter_is_the_same_letter(tmp_path: Path) -> None:
    """One accent written as one character or as two, on either side.
    (push-hygiene-gate#TC-02m)"""
    one, two = f"café{secrets.token_hex(3)}", f"thé{secrets.token_hex(3)}"
    lab = _make_lab(tmp_path, deny=_lines(one, unicodedata.normalize("NFD", two)))
    before = _remote_branch(lab, "main")
    text = _lines(unicodedata.normalize("NFD", one), two)
    sha = _write_commit(lab, {"docs/a.md": text})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "docs/a.md:1", _CLASS_NAME),
        _refusal(sha, "docs/a.md:2", _CLASS_NAME),
    }


def test_a_home_path_in_the_asset_and_skill_trees_refuses_the_push(
    tmp_path: Path,
) -> None:
    """Those trees have their own table, and a file's allowance covers only the shapes it
    names. (push-hygiene-gate#TC-02n, also NFR-01)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {
            "plugins/core/src/lemmi_ai_kit/assets/ai/a.md": _lines(_mac_home()),
            "plugins/core/skills/demo/SKILL.md": _lines(_mac_home()),
            "plugins/core/skills/demo/run.sh": _lines(_mac_home()),
            "plugins/core/skills/skill-reviewer/SKILL.md": _lines("x", _linux_home()),
        },
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "plugins/core/src/lemmi_ai_kit/assets/ai/a.md:1", _CLASS_PATH),
        _refusal(sha, "plugins/core/skills/demo/SKILL.md:1", _CLASS_PATH),
        _refusal(sha, "plugins/core/skills/skill-reviewer/SKILL.md:2", _CLASS_PATH),
    }


def test_every_internal_reference_in_a_payload_file_refuses_the_push(
    tmp_path: Path,
) -> None:
    """One planted line per shape of the content-safety table.
    (push-hygiene-gate#TC-02o, also NFR-01)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"plugins/core/n.md": _lines(*_ID_PLANTS.values())})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(
            sha,
            f"plugins/core/n.md:{number}",
            _CLASS_SESSION_ID if why == "a host session id" else _CLASS_INTERNAL,
        )
        for number, why in enumerate(_ID_PLANTS, start=1)
    }


def test_every_credential_shape_refuses_in_a_file_and_in_a_message(
    tmp_path: Path,
) -> None:
    """One plant per pattern of the extractor's table, none of them printed back.
    (push-hygiene-gate#TC-02p)"""
    body = secrets.token_hex(12)
    plants = (
        "sk" + "-" + body,
        "sk" + "_live_" + body,
        "ey" + "J" + ".".join((body, body, body)),
        "AI" + "za" + body,
        "AK" + "IA" + body.upper(),
        _a_token(),
        "github" + "_pat_" + "A" + body * 2,
        "-----BEGIN " + "RSA PRIVATE KEY-----",
        '"private' + '_key": "' + body + '"',
    )
    patterns = check_pushed.load_tables().leak_patterns
    assert [
        [bool(p.search(plant)) for plant in plants].count(True) for p in patterns
    ] == ([1] * len(plants)), "a credential pattern has no plant of its own"
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab, {"docs/keys.txt": _lines(*plants)}, "a subject\n\n" + _lines(*plants)
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, where, _CLASS_CREDENTIAL)
        for number in range(1, len(plants) + 1)
        for where in (f"docs/keys.txt:{number}", f"message:{number + 2}")
    }
    assert body not in outcome.output.lower(), "the refusal printed a credential back"


def test_a_session_id_in_a_message_refuses_the_push(tmp_path: Path) -> None:
    """A whole id of any session, and a listed one in fragments.
    (push-hygiene-gate#TC-02q)"""
    listed = _a_session_id()
    lab = _make_lab(tmp_path, deny=_lines(listed))
    before = _remote_branch(lab, "main")
    message = _lines(
        "a subject", "", f"from {_a_session_id()}", f'"{listed[:15]}" "{listed[15:]}"'
    )
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")}, message)

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "message:3", _CLASS_SESSION_ID),
        _refusal(sha, "message:4", _CLASS_LISTED_ID),
    }
    assert "deny list: 0 name(s), 1 session id(s)" in outcome.output, outcome.output


def test_a_source_project_reference_in_a_message_refuses_the_push(
    tmp_path: Path,
) -> None:
    """Both references of the commit-message test's table; a home path in a message is
    left out, by that test's own ruling. (push-hygiene-gate#TC-02r, also NFR-01)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    message = _lines(
        "a subject", "", _mac_home(), "source" + "-project-name", ".ai" + "/backups/x"
    )
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")}, message)

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "message:4", _CLASS_SOURCE_PROJECT),
        _refusal(sha, "message:5", _CLASS_SOURCE_PROJECT),
    }


def test_every_form_of_attribution_refuses_the_push(tmp_path: Path) -> None:
    """A line that credits a tool, by any common tool's name, and the session trailer; a
    line that credits a script is not attribution. (push-hygiene-gate#TC-02s)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    generated = "Generated" + " with"
    tools = "Claude Anthropic Codex OpenAI ChatGPT GPT-5 Cursor Gemini Grok Aider Devin"
    credits = (
        f"\U0001f916 {generated} [Claude Code](https://example.invalid)",
        "generated" + " by GitHub Copilot",
        "Claude" + "-Session: https://example.invalid/session",
        *(f"{generated} {tool}" for tool in (*tools.split(), "Windsurf")),
    )
    message = _lines("a subject", "", "Generated" + " by the release script", *credits)
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")}, message)

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"message:{number}", _CLASS_ATTRIBUTION)
        for number in range(4, 4 + len(credits))
    }


def test_a_text_only_a_merge_commit_adds_refuses_the_push(tmp_path: Path) -> None:
    """A conflict resolution that keeps a line of each side and adds two of its own: only
    those two are the merge's, at their place in the merged file.
    (push-hygiene-gate#TC-02t)"""
    name = _a_name()
    head, tail = name.split("-")
    lab = _make_lab(tmp_path, deny=_lines(name))
    _write_commit(lab, {"docs/m.md": _lines("1", "2", "3", "4", "5")})
    assert _push(lab, "main", verify=False).returncode == 0
    before = _remote_branch(lab, "main")
    _git_ok(lab, "switch", "-q", "-c", "side")
    _write_commit(lab, {"docs/m.md": _lines("1", "2", "side", "4", "5")})
    _git_ok(lab, "switch", "-q", "main")
    _write_commit(lab, {"docs/m.md": _lines("1", "2", "main", "4", "5")})
    assert _git(lab, "merge", "side").returncode != 0, "the merge did not conflict"
    merged = _lines("1", "2", "main", "side", f"see {head}-", f"{tail} x", "4", "5")
    sha = _write_commit(lab, {"docs/m.md": merged}, "merge side")

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {_refusal(sha, "docs/m.md:5", _CLASS_NAME)}
    assert _read_line(messages=3, added=4) in outcome.output, outcome.output


def test_a_merge_of_three_parents_is_read(tmp_path: Path) -> None:
    """Its added lines begin with three plus signs, as a file header does.
    (push-hygiene-gate#TC-02u)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    for branch in ("one", "two"):
        _git_ok(lab, "switch", "-q", "-c", branch, "main")
        _write_commit(lab, {f"docs/{branch}.md": _lines(branch)})
    _git_ok(lab, "switch", "-q", "main")
    _write_commit(lab, {"docs/three.md": _lines("three")})
    _git_ok(lab, "merge", "-q", "--no-commit", "one", "two")
    sha = _write_commit(lab, {"docs/o.md": _lines("# o", f" see {name}")}, "merge both")
    assert len(_git_ok(lab, "log", "-1", "--format=%p").split()) == 3

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {_refusal(sha, "docs/o.md:2", _CLASS_NAME)}
    assert _read_line(messages=4, added=5) in outcome.output, outcome.output


def test_every_pushed_ref_is_read(tmp_path: Path) -> None:
    """The second ref line too, in either order. (push-hygiene-gate#TC-02v)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    _git_ok(lab, "branch", "topic")
    clean = _write_commit(lab, {"docs/ok.md": _lines("# ok")})
    _git_ok(lab, "switch", "-q", "topic")
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    refs = (
        _ref_line("refs/heads/main", clean, before),
        _ref_line("refs/heads/topic", sha, _ZEROS),
    )

    pushed = _push(lab, "main", "topic")
    outcomes = (
        pushed,
        _run_hook(lab, "".join(refs)),
        _run_hook(lab, refs[1] + refs[0]),
    )

    _assert_refused(lab, before, pushed)
    for outcome in outcomes:
        assert outcome.returncode == 1, outcome.output
        assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}


def test_text_that_looks_like_a_diff_is_read_as_text(tmp_path: Path) -> None:
    """Added lines that begin like git's own headers, one of them naming a file that is
    allowed the path, and file names git quotes. (push-hygiene-gate#TC-02w)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {
            "docs/a.md": "\n".join(
                (
                    f"+++ b/{name}",
                    "++ b/CONTRIBUTING.md",
                    _mac_home(),
                    "@@ -1 +1 @@",
                    name,
                    "diff --git a/x b/x",
                    "\\ No newline at end of file",
                    f"-- {name}",
                )
            ),
            "docs/b c.md": _lines(_mac_home()),
            "docs/д.md": _lines(_mac_home()),
            'docs/q"uo.md': _lines(_mac_home()),
        },
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "docs/a.md:1", _CLASS_NAME),
        _refusal(sha, "docs/a.md:3", _CLASS_PATH),
        _refusal(sha, "docs/a.md:5", _CLASS_NAME),
        _refusal(sha, "docs/a.md:8", _CLASS_NAME),
        _refusal(sha, "docs/b c.md:1", _CLASS_PATH),
        _refusal(sha, "docs/д.md:1", _CLASS_PATH),
        _refusal(sha, 'docs/q\\"uo.md:1', _CLASS_PATH),
    }


def test_a_listed_id_in_two_places_of_a_file_refuses_the_push(tmp_path: Path) -> None:
    """Two assignments whose own names are hexadecimal digits, and two lines that are not
    adjacent; the list begins with a byte order mark. (push-hygiene-gate#TC-02x)"""
    listed = _a_session_id()
    lab = _make_lab(tmp_path, deny=f"﻿{listed}\r\n")
    _write_commit(lab, {"docs/b.md": _lines("1", "2", "3", "4", "5")})
    assert _push(lab, "main", verify=False).returncode == 0
    before = _remote_branch(lab, "main")
    sha = _write_commit(
        lab,
        {
            "docs/a.py": _lines("#", f'a = "{listed[:18]}"', f'add = "{listed[19:]}"'),
            "docs/b.md": _lines(listed[:15], "2", "3", "4", listed[15:]),
        },
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, "docs/a.py:2", _CLASS_LISTED_ID),
        _refusal(sha, "docs/b.md:1", _CLASS_LISTED_ID),
    }


def test_no_git_setting_or_replacement_hides_a_line(tmp_path: Path) -> None:
    """A first commit under `log.showRoot=false`, a commit `git replace` swaps for a clean
    one, and settings that change how git prints a diff or a message.
    (push-hygiene-gate#TC-02y)"""
    name = f"жук{secrets.token_hex(3)}"
    lab = _make_lab(tmp_path, deny=_lines(name))
    _git_ok(lab, "switch", "-q", "--orphan", "fresh")
    first = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")}, f"for {name}")
    second = _write_commit(lab, {"docs/b.md": _lines("# b", f"uses {name}")})
    tree = _git_ok(lab, "rev-parse", f"{first}^{{tree}}").strip()
    clean = _git_ok(lab, "commit-tree", tree, "-p", first, "-m", "clean").strip()
    _git_ok(lab, "replace", second, clean)
    (lab.clone / ".git" / "info" / "attributes").write_text("*.md diff=foo\n")
    for key, value in (
        ("log.showRoot", "false"),
        ("diff.external", "true"),
        ("diff.foo.textconv", "true"),
        ("diff.noprefix", "true"),
        ("color.ui", "always"),
        ("i18n.logOutputEncoding", "ISO-8859-5"),
    ):
        _git_ok(lab, "config", key, value)

    outcome = _push(lab, "fresh")

    _assert_refused(lab, "", outcome, branch="fresh")
    assert _refusals(outcome) == {
        _refusal(first, "docs/a.md:1", _CLASS_NAME),
        _refusal(first, "message:1", _CLASS_NAME),
        _refusal(second, "docs/b.md:2", _CLASS_NAME),
    }


def test_a_long_entry_over_a_gap_it_lacks_counts_between_word_edges(
    tmp_path: Path,
) -> None:
    """An entry of one word, written as two words, as two words inside a camel-case name, and
    over two lines; and a quoted one that begins with a lone `S`, which is no possessive.
    (push-hygiene-gate#TC-02z)"""
    head, tail = _a_name().split("-")
    lab = _make_lab(tmp_path, deny=_lines(head + tail, "Stable"))
    before = _remote_branch(lab, "main")
    lines = (
        f"see {head} {tail}.",
        f"new my{head.capitalize()}-{tail.capitalize()}Client",
        "see 'S-Table'",
        f"call('{head} {tail}')",
        f"see {head}",
        f"{tail}, too",
    )
    sha = _write_commit(lab, {"docs/a.md": _lines(*lines)})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"docs/a.md:{number}", _CLASS_NAME) for number in range(1, 6)
    }


def test_an_encoded_form_of_a_name_refuses_the_push(tmp_path: Path) -> None:
    """Percent, backslash and HTML escapes, a JSON text inside another one too, in a file and
    in a message. The escaped line breaks of the first line move no line number, and a folder
    that only looks escaped is found in the text as it stands. (push-hygiene-gate#TC-02aa)"""
    name, digits = _a_name(), secrets.token_hex(3)
    head, tail = name.split("-")
    lab = _make_lab(
        tmp_path, deny=_lines(name, f"café{digits}", f"nova{digits}", "K&O")
    )
    before = _remote_branch(lab, "main")
    lines = (
        r'"one\ntwo%0Athree&#10;four"',
        f"https://example.invalid/?q={head}%20{tail}",
        rf'"{head}\n{tail}"',
        rf'"{{\"a\": \"{head}\\t{tail}\"}}"',
        f"{head}&nbsp;{tail}",
        "K&amp;O",
        f"caf%C3%A9{digits}",
        rf"caf\u00e9{digits}",
        rf"caf\xe9{digits}",
        rf"caf\U000000e9{digits}",
        f"caf&eacute;{digits}",
        f"caf&#233;{digits}",
        rf"docs\nova{digits}",
    )
    sha = _write_commit(
        lab, {"docs/a.md": _lines(*lines)}, "a subject\n\n" + _lines(*lines)
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, where, _CLASS_NAME)
        for number in range(2, len(lines) + 1)
        for where in (f"docs/a.md:{number}", f"message:{number + 2}")
    }


def test_a_short_entry_next_to_a_digit_refuses_the_push(tmp_path: Path) -> None:
    """A change between a letter and a digit is a word edge, on either side of the entry, and
    inside another word the entry still does not count. (push-hygiene-gate#TC-02ab)"""
    lab = _make_lab(tmp_path, deny=_lines("ata"))
    before = _remote_branch(lab, "main")
    lines = ("ata01.example", "ATA2026", "v2ata", "v2Ata", "data01", "2atavism")
    sha = _write_commit(lab, {"docs/a.md": _lines(*lines)})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"docs/a.md:{number}", _CLASS_NAME) for number in range(1, 5)
    }


def test_a_blank_inside_a_short_entry_is_a_hyphen_or_an_underscore(
    tmp_path: Path,
) -> None:
    """They are one separator, and no other is. (push-hygiene-gate#TC-02ai)"""
    lab = _make_lab(tmp_path, deny=_lines("q-z", "j k"))
    before = _remote_branch(lab, "main")
    lines = ("Q Z", "q_z", "q - z", "QZ", "J-K", "j_k", "q/z", "q.z", "q, z", "j&k")
    sha = _write_commit(lab, {"docs/a.md": _lines(*lines)})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"docs/a.md:{number}", _CLASS_NAME) for number in range(1, 7)
    }


def test_the_case_of_a_listed_id_does_not_matter(tmp_path: Path) -> None:
    """In the list or in the text. (push-hygiene-gate#TC-02ac)"""
    one, two = _a_session_id(), _a_session_id()
    lab = _make_lab(tmp_path, deny=_lines(one.upper(), two))
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/a.md": _lines(one, two.upper())})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"docs/a.md:{number}", _CLASS_LISTED_ID) for number in (1, 2)
    }


def test_the_missing_newline_marker_is_not_a_line(tmp_path: Path) -> None:
    """git prints it between the removed and the added lines of one place.
    (push-hygiene-gate#TC-02ad)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _write_commit(lab, {"docs/a.md": "one\ntwo"})
    assert _push(lab, "main", verify=False).returncode == 0
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/a.md": f"one\ntwo, then\nsee {name}"})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:3", _CLASS_NAME)}


def test_a_letter_whose_capital_is_two_letters_is_one_letter(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-02ae)"""
    one, two = f"straße{secrets.token_hex(3)}", f"GROSS{secrets.token_hex(3)}"
    lab = _make_lab(tmp_path, deny=_lines(one, two))
    before = _remote_branch(lab, "main")
    text = _lines(one.upper(), two.lower().replace("ss", "ß"))
    sha = _write_commit(lab, {"docs/a.md": text})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"docs/a.md:{number}", _CLASS_NAME) for number in (1, 2)
    }


def test_a_credit_is_a_trailer_or_names_the_tool_at_once(tmp_path: Path) -> None:
    """The other credit trailers, and the tool right after "with" or "by", bracketed or
    after an article; a line that only comes to a tool's name later is prose.
    (push-hygiene-gate#TC-02af)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    before = _remote_branch(lab, "main")
    generated = "generated" + " by"
    prose = (f"{generated} the old cursor loop", f"{generated} a script, not by Codex")
    credits = (
        "Made" + "-with: an editor",
        "assisted" + "-by : someone",
        "Generated" + "-by: Claude",
        f"{generated} the [Claude Code](https://example.invalid) tool",
        f"{generated} an OpenAI model",
        f"* {generated} **Gemini**",
    )
    sha = _write_commit(
        lab, {"docs/ok.md": _lines("# ok")}, _lines("a subject", "", *prose, *credits)
    )

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {
        _refusal(sha, f"message:{number}", _CLASS_ATTRIBUTION)
        for number in range(5, 5 + len(credits))
    }


def test_a_report_only_class_reports_and_does_not_refuse(tmp_path: Path) -> None:
    """A copy of the checker whose report-only set holds the name class; another class in
    the same push still refuses. (push-hygiene-gate#TC-02ag)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    checker = _copy_of_the_checker(tmp_path / "kit")
    source = checker.read_text(encoding="utf-8")
    empty = "REPORT_ONLY: frozenset[str] = frozenset()"
    assert source.count(empty) == 1
    checker.write_text(
        source.replace(empty, empty[:-1] + "{CLASS_NAME})"), encoding="utf-8"
    )

    def run(sha: str) -> _Outcome:
        argv = [sys.executable, "-B", str(checker), "origin", str(lab.remote)]
        refs = _ref_line("refs/heads/main", sha, before)
        return _run(argv, cwd=lab.clone, env=lab.env, stdin=refs)

    first = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    reported = run(first)
    second = _write_commit(lab, {"docs/b.md": _lines(_a_token())})
    refused = run(second)

    said = f"report-only: {_short(first)} docs/a.md:1: {_CLASS_NAME}"
    assert reported.returncode == 0, reported.output
    assert f"report-only classes: {_CLASS_NAME}\n" in reported.output, reported.output
    for outcome in (reported, refused):
        assert said in outcome.output, outcome.output
    assert refused.returncode == 1, refused.output
    assert _refusals(refused) == {_refusal(second, "docs/b.md:1", _CLASS_CREDENTIAL)}


def test_a_signature_git_shows_is_not_read_as_a_commit(tmp_path: Path) -> None:
    """Under `log.showSignature` git prints what the signature program says before each signed
    commit. The program is a stand-in, as `gpg.program` allows.
    (push-hygiene-gate#TC-02ah)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    program = tmp_path / "gpg"
    program.write_text("#!/bin/sh\necho 'gpg: said' >&2\nexit 1\n", encoding="utf-8")
    program.chmod(0o755)
    _git_ok(lab, "config", "gpg.program", program.as_posix())
    _git_ok(lab, "config", "log.showSignature", "true")
    headers, body = _git_ok(lab, "cat-file", "commit", "HEAD").split("\n\n", 1)
    block = "-----BEGIN PGP SIGNATURE-----\n \n iQ\n -----END PGP SIGNATURE-----"
    signed = _git_ok(
        lab,
        *("hash-object", "-t", "commit", "-w", "--stdin"),
        stdin=f"{headers}\ngpgsig {block}\n\n{body}",
    ).strip()
    assert "gpg: said" in _git_ok(lab, "log", "-1", "--format=%H", signed)

    outcome = _run_hook(lab, _ref_line("refs/heads/main", signed, before))

    assert outcome.returncode == 1, outcome.output
    assert _refusals(outcome) == {_refusal(signed, "docs/a.md:1", _CLASS_NAME)}


# --- AC-03: only the pushed range is judged ----------------------------------------------


def test_a_text_already_on_the_remote_is_not_judged_again(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-03)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _write_commit(lab, {"docs/old.md": _lines("# old", f"uses {name}")}, "old")
    assert _push(lab, "main", verify=False).returncode == 0
    before = _remote_branch(lab, "main")
    tip = _write_commit(lab, {"docs/new.md": _lines("# new", "clean")}, "new")

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert _remote_branch(lab, "main") == tip
    assert _read_line(messages=1, added=2) in outcome.output, outcome.output


def test_a_branch_stacked_on_a_pushed_branch_is_judged_on_its_own_commits(
    tmp_path: Path,
) -> None:
    """A new branch has an all-zero remote sha; a commit that a tracking ref of the pushed
    remote holds is not judged. (push-hygiene-gate#TC-03b)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _git_ok(lab, "switch", "-q", "-c", "topic-a")
    _write_commit(lab, {"docs/a.md": _lines("# a", f"uses {name}")}, "topic a")
    assert _push(lab, "topic-a", verify=False).returncode == 0
    _git_ok(lab, "switch", "-q", "-c", "topic-b")
    tip = _write_commit(lab, {"docs/b.md": _lines("# b", "clean")}, "topic b")

    outcome = _push(lab, "topic-b")

    assert outcome.returncode == 0, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert _remote_branch(lab, "topic-b") == tip
    assert _read_line(messages=1, added=2) in outcome.output, outcome.output


def test_a_commit_only_another_remote_holds_is_judged(tmp_path: Path) -> None:
    """A second, private remote whose name begins like the pushed one, and a tracking ref
    of a remote that is gone, publish nothing. (push-hygiene-gate#TC-03c)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    private = _bare_repository(lab, "private.git")
    _git_ok(lab, "remote", "add", "origin-private", str(private))
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    _git_ok(lab, "push", "-q", "--no-verify", "origin-private", "main")
    _git_ok(lab, "update-ref", "refs/remotes/gone/main", sha)

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}


def test_a_push_by_a_configured_address_counts_that_remotes_refs(
    tmp_path: Path,
) -> None:
    """The address is the one the remote both fetches from and pushes to. Once a `pushurl` or
    a second `url` sends its pushes elsewhere too, its refs count at neither address.
    (push-hygiene-gate#TC-03d)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _git_ok(lab, "switch", "-q", "-c", "topic-a")
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "topic-a", verify=False).returncode == 0
    _git_ok(lab, "switch", "-q", "-c", "topic-b")
    _write_commit(lab, {"docs/b.md": _lines("# b", "clean")})
    refs = _ref_line("refs/heads/topic-b", _head(lab), _ZEROS)
    address = str(lab.remote)
    elsewhere = str(tmp_path / "elsewhere.git")

    by_fetch = _run_hook(lab, refs, arguments=(address, address))
    _git_ok(lab, "remote", "set-url", "--push", "origin", elsewhere)
    by_old_fetch = _run_hook(lab, refs, arguments=(address, address))
    by_push = _run_hook(lab, refs, arguments=(elsewhere, elsewhere))
    _git_ok(lab, "config", "--unset", "remote.origin.pushurl")
    _git_ok(lab, "remote", "set-url", "--add", "origin", elsewhere)
    by_first = _run_hook(lab, refs, arguments=(address, address))
    _git_ok(lab, "remote", "set-url", "--delete", "origin", elsewhere)
    pushed = _git(lab, "push", address, "topic-b")

    for outcome in (by_old_fetch, by_push, by_first):
        assert outcome.returncode == 1, outcome.output
        assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}
        assert _UNKNOWN_REMOTE in outcome.output, outcome.output
    for outcome in (by_fetch, pushed):
        assert outcome.returncode == 0, outcome.output
        assert _read_line(messages=1, added=2) in outcome.output, outcome.output
        assert "tracking refs of origin" in outcome.output, outcome.output


def test_an_unknown_remote_counts_only_its_own_commit(tmp_path: Path) -> None:
    """A push to an address no remote of this clone has, and the hook run by hand with no
    arguments: what `origin` holds is judged, the remote sha is not, and the address, which
    can hold a password, is not printed. (push-hygiene-gate#TC-03e)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    tip = _write_commit(lab, {"docs/b.md": _lines("# b", "clean")})
    other = _bare_repository(lab, "other.git")
    address = f"https://user:{secrets.token_hex(6)}@example.invalid/x.git"

    pushed = _git(lab, "push", str(other), "main")
    new = _ref_line("refs/heads/main", tip, _ZEROS)
    by_address = _run_hook(lab, new, arguments=(address, address))
    by_hand = _run_hook(lab, new, arguments=())
    after_sha = _run_hook(
        lab, _ref_line("refs/heads/main", tip, sha), arguments=(address, address)
    )

    for outcome in (pushed, by_address, by_hand):
        assert outcome.returncode == 1, outcome.output
        assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}
        assert _UNKNOWN_REMOTE in outcome.output, outcome.output
    assert "no remote was named" in by_hand.output, by_hand.output
    assert address not in by_address.output, by_address.output
    assert after_sha.returncode == 0, after_sha.output
    assert _read_line(messages=1, added=2) in after_sha.output, after_sha.output


def test_a_remote_name_is_not_read_as_a_pattern(tmp_path: Path) -> None:
    """A remote configured by hand as `o*` does not stand for `origin`.
    (push-hygiene-gate#TC-03f)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    other = _bare_repository(lab, "other.git")
    _git_ok(lab, "config", "remote.o*.url", str(other))

    outcome = _git(lab, "push", "o*", "main")

    assert outcome.returncode == 1, outcome.output
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}


@pytest.mark.parametrize("second", ["pushurl", "pushInsteadOf", "url"])
def test_a_remote_that_pushes_elsewhere_publishes_nothing(
    tmp_path: Path, second: str
) -> None:
    """`origin` fetches from one repository and a push to it goes, by each of git's three
    settings, to another: what the first holds is not published at the second.
    (push-hygiene-gate#TC-03g)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    other = _bare_repository(lab, "other.git")
    settings = {
        "pushurl": ("config", "remote.origin.pushurl", str(other)),
        "pushInsteadOf": ("config", f"url.{other}.pushInsteadOf", str(lab.remote)),
        "url": ("remote", "set-url", "--add", "origin", str(other)),
    }
    _git_ok(lab, *settings[second])

    outcome = _push(lab, "main")

    assert outcome.returncode != 0, outcome.output
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}
    assert _UNKNOWN_REMOTE in outcome.output, outcome.output
    assert "git fetch --prune" in outcome.output, outcome.output
    assert _git_ok(lab, "ls-remote", str(other)) == "", "the refused push went"


def test_what_a_push_address_took_in_is_judged_at_the_fetch_address(
    tmp_path: Path,
) -> None:
    """git moves a remote's tracking refs at a push to its `pushurl` too, so they say nothing
    sure about the address it fetches from. (push-hygiene-gate#TC-03h)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    private = _bare_repository(lab, "private.git")
    _git_ok(lab, "config", "remote.origin.pushurl", str(private))
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    assert _git_ok(lab, "rev-parse", "origin/main").strip() == sha

    outcome = _git(lab, "push", str(lab.remote), "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}


def test_a_remote_given_a_new_address_publishes_nothing_until_fetched(
    tmp_path: Path,
) -> None:
    """Its tracking refs are the old address's. The remote's own answer for the pushed branch
    shows it, and `git fetch --prune` puts it right. (push-hygiene-gate#TC-03i)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    other = _bare_repository(lab, "other.git")
    _git_ok(lab, "remote", "set-url", "origin", str(other))

    first = _push(lab, "main:a-new-one", "main")
    _git_ok(lab, "push", "-q", "--no-verify", str(other), f"{sha}:refs/heads/kept")
    _git_ok(lab, "fetch", "-q", "--prune", "origin")
    _write_commit(lab, {"docs/b.md": _lines("# b", "clean")})
    fetched = _push(lab, "main")

    assert first.returncode != 0, first.output
    assert _refusals(first) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}
    assert _UNKNOWN_REMOTE in first.output, first.output
    assert "git fetch --prune origin" in first.output, first.output
    assert fetched.returncode == 0, fetched.output
    assert _read_line(messages=1, added=2) in fetched.output, fetched.output


def test_two_forms_of_one_address_keep_the_remotes_refs(tmp_path: Path) -> None:
    """Fetched over https and pushed over ssh, as many clones are: the common push stays
    quiet. The hook contacts neither. (push-hygiene-gate#TC-03j)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    tip = _write_commit(lab, {"docs/b.md": _lines("# b", "clean")})
    by_ssh = "git@example.invalid:Org/Repo.git"
    _git_ok(lab, "remote", "set-url", "origin", "https://example.invalid/Org/Repo")
    _git_ok(lab, "remote", "set-url", "--push", "origin", by_ssh)

    outcome = _run_hook(
        lab, _ref_line("refs/heads/topic", tip, _ZEROS), arguments=("origin", by_ssh)
    )

    assert outcome.returncode == 0, outcome.output
    assert "tracking refs of origin" in outcome.output, outcome.output
    assert _read_line(messages=1, added=2) in outcome.output, outcome.output
    assert "example.invalid" not in outcome.output, "the address was printed"


def test_the_forms_of_one_address_are_one_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """And addresses that can be two repositories are two. The folder is the process's own,
    for the relative form. (push-hygiene-gate#TC-03k)"""
    one = (
        "https://example.invalid/Org/Repo",
        "https://user:word@Example.Invalid:443/Org/Repo.git/",
        "http://example.invalid:80/Org/Repo.git",
        "ssh://git@example.invalid:22/Org/Repo.git",
        "git://example.invalid:9418/Org/Repo/",
        "git@example.invalid:Org/Repo.git",
        "example.invalid:/Org/Repo",
    )
    others = (
        "https://example.invalid:8443/Org/Repo",
        "ssh://git@example.invalid:443/Org/Repo",
        "https://example.invalid/org/repo",
        "https://example.invalid/Org/Repo2",
        "https://other.invalid/Org/Repo",
        "git@example.invalid:Repo",
        "helper::https://example.invalid/Org/Repo",
        "ftp://example.invalid/Org/Repo",
        "example.invalid/Org/Repo",
        "/example.invalid/Org/Repo",
        "/example.invalid/Org/Repo.git",
    )
    (tmp_path / "real.git").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real.git")
    monkeypatch.chdir(tmp_path)
    folder = (
        "real.git",
        "./real.git/",
        "link",
        str(tmp_path / "real.git"),
        (tmp_path / "real.git").as_uri(),
    )

    assert len({check_pushed.normal_form(address) for address in one}) == 1
    assert len({check_pushed.normal_form(address) for address in folder}) == 1
    distinct = {check_pushed.normal_form(address) for address in (one[0], *others)}
    assert len(distinct) == 1 + len(others)


def test_a_push_by_a_shortened_address_counts_that_remotes_refs(
    tmp_path: Path,
) -> None:
    """git gives the hook the address as typed, which no remote has, and then the one
    `insteadOf` makes of it. (push-hygiene-gate#TC-03l)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})
    assert _push(lab, "main", verify=False).returncode == 0
    _write_commit(lab, {"docs/b.md": _lines("# b", "clean")})
    _git_ok(lab, "config", f"url.{tmp_path}/.insteadOf", "lab:")

    outcome = _git(lab, "push", "lab:remote.git", "main:topic")

    assert outcome.returncode == 0, outcome.output
    assert "tracking refs of origin" in outcome.output, outcome.output
    assert _read_line(messages=1, added=2) in outcome.output, outcome.output


# --- AC-04: the gate cannot see its subject ----------------------------------------------


def test_a_missing_deny_list_refuses_the_push(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-04a, also NFR-02)"""
    lab = _make_lab(tmp_path, deny=None)
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")})

    outcome = _push(lab, "main")
    direct = _run_hook(lab, _ref_line("refs/heads/main", sha, before))

    _assert_refused(lab, before, outcome, str(lab.deny_list.resolve()))
    assert _EMPTY_FILE_STATEMENT in outcome.output, outcome.output
    assert direct.returncode == 2, direct.output
    assert "Traceback" not in direct.output, direct.output


def test_ref_lines_that_cannot_be_parsed_are_exit_two(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-04b)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))

    outcome = _run_hook(lab, "this is not a ref line\n")

    assert outcome.returncode == 2, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert "this is not a ref line" in outcome.output, outcome.output
    assert "Traceback" not in outcome.output, outcome.output


def test_a_clone_without_an_environment_is_refused_without_creating_one(
    tmp_path: Path,
) -> None:
    """The wrapper stops before the checker runs, with the commit hook's form of message,
    and the hook never builds the environment. (push-hygiene-gate#TC-04c)"""
    kit = tmp_path / "kit"
    (kit / ".githooks").mkdir(parents=True)
    (kit / "tests").mkdir()
    shutil.copy2(_HOOK, kit / ".githooks" / _HOOK.name)
    shutil.copy2(_CHECKER, kit / "tests" / _CHECKER.name)
    shutil.copyfile(_PYPROJECT, kit / "pyproject.toml")
    lab = _make_lab(tmp_path, deny=_lines(_a_name()), hooks=False)
    bare_env = {k: v for k, v in lab.env.items() if k != "UV_PROJECT_ENVIRONMENT"}
    lab = dataclasses.replace(lab, env=bare_env)
    _git_ok(lab, "config", "core.hooksPath", (kit / ".githooks").as_posix())
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")})

    outcome = _push(lab, "main")
    direct = _run_hook(
        lab,
        _ref_line("refs/heads/main", sha, before),
        hook=kit / ".githooks" / _HOOK.name,
    )

    assert outcome.returncode != 0, outcome.output
    assert _remote_branch(lab, "main") == before
    assert _BANNER not in outcome.output, "the checker ran, so nothing stopped it first"
    assert "uv sync --dev" in outcome.output, outcome.output
    assert _OPT_OUT in outcome.output, outcome.output
    assert direct.returncode == 2, direct.output
    assert not (kit / ".venv").exists(), "the hook created an environment"


def test_a_missing_uv_is_exit_two_naming_uv(tmp_path: Path) -> None:
    """The hook run with a PATH that holds git, sh and dirname but no uv.
    (push-hygiene-gate#TC-04d)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("git", "sh", "dirname"):
        found = shutil.which(name)
        assert found is not None, f"{name} is not on this machine's PATH"
        (tools / name).symlink_to(found)
    env = {**lab.env, "PATH": str(tools)}
    env.pop("UV_PROJECT_ENVIRONMENT")

    outcome = _run_hook(lab, _ref_line("refs/heads/main", _head(lab), _ZEROS), env=env)

    assert outcome.returncode == 2, outcome.output
    assert "uv is not on PATH" in outcome.output, outcome.output
    assert _BANNER not in outcome.output, outcome.output


def test_a_hygiene_module_that_cannot_be_imported_is_exit_two(tmp_path: Path) -> None:
    """The checker copied to a folder that holds none of the test modules it imports.
    (push-hygiene-gate#TC-04e)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    lone = tmp_path / "lone"
    lone.mkdir()
    copied = shutil.copy2(_CHECKER, lone / _CHECKER.name)

    outcome = _run(
        [sys.executable, "-B", str(copied)],
        cwd=lab.clone,
        env=lab.env,
        stdin=_ref_line("refs/heads/main", _head(lab), _ZEROS),
    )

    assert outcome.returncode == 2, outcome.output
    assert "test_publication_hygiene" in outcome.output, outcome.output
    assert "Traceback" not in outcome.output, outcome.output


def test_a_remote_commit_this_clone_lacks_is_exit_two(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-04f)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    missing = "1" * 40
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")})

    outcome = _run_hook(lab, _ref_line("refs/heads/main", sha, missing))

    assert outcome.returncode == 2, outcome.output
    said = f"the remote's commit {missing} for refs/heads/main is not in this clone"
    assert said in outcome.output, outcome.output
    assert "run `git fetch --prune`" in outcome.output, outcome.output
    assert "Traceback" not in outcome.output, outcome.output


def test_a_pushed_object_that_is_not_a_commit_is_exit_two(tmp_path: Path) -> None:
    """A tag on a file's content, or on a tree: the push would publish it and no commit
    shows it. (push-hygiene-gate#TC-04g)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    blob = _git_ok(lab, "hash-object", "-w", "--stdin", stdin=f"{name}\n").strip()
    tree = _git_ok(lab, "rev-parse", "HEAD^{tree}").strip()

    for tag, target in (("a-blob", blob), ("a-tree", tree)):
        _git_ok(lab, "tag", "-a", "-m", "a tag", tag, target)
        tagged = _git_ok(lab, "rev-parse", tag).strip()
        pushed = _push(lab, tag)
        direct = _run_hook(lab, _ref_line(f"refs/tags/{tag}", tagged, _ZEROS))
        assert pushed.returncode != 0, pushed.output
        assert direct.returncode == 2, direct.output
        assert f"refs/tags/{tag} is not a commit" in direct.output, direct.output
        assert "Traceback" not in direct.output, direct.output


def test_a_deny_list_that_is_not_utf8_is_exit_two(tmp_path: Path) -> None:
    """Read with a replacement it would match nothing, or the wrong text.
    (push-hygiene-gate#TC-04h)"""
    lab = _make_lab(tmp_path, deny="")
    lab.deny_list.write_bytes(f"{_a_name()}\ncafé one\n".encode("cp1252"))

    outcome = _run_hook(lab, _ref_line("refs/heads/main", _head(lab), _ZEROS))

    assert outcome.returncode == 2, outcome.output
    assert "line 2 of the deny list" in outcome.output, outcome.output
    assert "UTF-8" in outcome.output, outcome.output
    assert "Traceback" not in outcome.output, outcome.output


def test_an_entry_of_punctuation_only_is_exit_two(tmp_path: Path) -> None:
    """It holds nothing to search for. (push-hygiene-gate#TC-04i)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name(), "", "---"))

    outcome = _run_hook(lab, _ref_line("refs/heads/main", _head(lab), _ZEROS))

    assert outcome.returncode == 2, outcome.output
    assert "line 3 of the deny list" in outcome.output, outcome.output


@pytest.mark.parametrize(
    ("name", "plant", "said"),
    [
        pytest.param(
            "test_content_safety",
            "raise SystemExit(0)",
            _NOT_IMPORTED,
            id="TC-04j-exit",
        ),
        pytest.param(
            "test_content_safety",
            "pytest.skip('x', allow_module_level=True)",
            _NOT_IMPORTED,
            id="TC-04j-skip",
        ),
        pytest.param(
            "test_content_safety", "_ID_SUFFIXES = 5", _UNEXPECTED, id="TC-04k-type"
        ),
        pytest.param(
            "test_publication_hygiene",
            "def _is_read(_): raise SystemExit(0)",
            _UNEXPECTED,
            id="TC-04k-exit",
        ),
    ],
)
def test_a_module_that_stops_or_breaks_the_checker_is_exit_two(
    tmp_path: Path, name: str, plant: str, said: str
) -> None:
    """A copy of the checker and the modules it imports, one of which exits or skips when it
    is imported (push-hygiene-gate#TC-04j), or breaks or exits when it is used, which nothing
    foresaw (push-hygiene-gate#TC-04k). The copy passes before the plant."""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")})
    checker = _copy_of_the_checker(tmp_path / "kit")

    def run() -> _Outcome:
        argv = [sys.executable, "-B", str(checker), "origin", str(lab.remote)]
        refs = _ref_line("refs/heads/main", sha, _ZEROS)
        return _run(argv, cwd=lab.clone, env=lab.env, stdin=refs)

    control = run()
    with checker.with_name(f"{name}.py").open("a", encoding="utf-8") as stream:
        stream.write(f"\n{plant}\n")
    outcome = run()

    assert control.returncode == 0, control.output
    assert outcome.returncode == 2, outcome.output
    assert said in outcome.output, outcome.output
    assert ("Traceback" in outcome.output) is (said == _UNEXPECTED), outcome.output


@pytest.mark.parametrize("closed", ["no reader", "no stream"])
def test_an_output_nobody_can_read_is_exit_two(tmp_path: Path, closed: str) -> None:
    """The pipe's reader is gone, or the checker was started with standard output closed
    (not through uv, which opens it again on nothing): what the gate found cannot be told, so
    the status is neither a finding's nor clean. (push-hygiene-gate#TC-04l)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")})
    command = [str(_HOOK)]
    if closed == "no stream":
        checker = [sys.executable, "-B", str(_CHECKER)]
        command = ["sh", "-c", 'exec "$0" "$@" >&-', *checker]
    reader, writer = os.pipe()
    os.close(reader)

    done = subprocess.run(
        [*command, "origin", str(lab.remote)],
        cwd=lab.clone,
        env=dict(lab.env),
        input=_ref_line("refs/heads/main", sha, _ZEROS).encode("ascii"),
        stdout=writer,
        stderr=subprocess.PIPE,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    os.close(writer)

    assert done.returncode == 2, done.stderr.decode("utf-8", errors="replace")


def test_an_interrupt_stays_an_interrupt(tmp_path: Path) -> None:
    """Ctrl-C is no verdict: not 0, 1 or 2. (push-hygiene-gate#TC-04m)"""
    lab = _make_lab(tmp_path, deny=_lines(_a_name()))
    sha = _write_commit(lab, {"docs/ok.md": _lines("# ok")})
    checker = _copy_of_the_checker(tmp_path / "kit")
    module = checker.with_name("test_publication_hygiene.py")
    with module.open("a", encoding="utf-8") as stream:
        stream.write("\ndef _is_read(_): raise KeyboardInterrupt\n")

    outcome = _run(
        [sys.executable, "-B", str(checker), "origin", str(lab.remote)],
        cwd=lab.clone,
        env=lab.env,
        stdin=_ref_line("refs/heads/main", sha, _ZEROS),
    )

    assert outcome.returncode not in (0, 1, 2), outcome.output
    assert "KeyboardInterrupt" in outcome.output, outcome.output


def test_a_linked_worktree_uses_the_clones_list(tmp_path: Path) -> None:
    """The list is in the folder every worktree of the clone shares.
    (push-hygiene-gate#TC-04n)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    _git_ok(lab, "worktree", "add", "-q", "-b", "linked", str(tmp_path / "linked"))
    linked = dataclasses.replace(lab, clone=tmp_path / "linked")
    sha = _write_commit(linked, {"docs/a.md": _lines(f"uses {name}")})

    outcome = _push(linked, "linked")

    _assert_refused(lab, "", outcome, str(lab.deny_list.resolve()), branch="linked")
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}


# --- AC-05: an explicit empty deny list --------------------------------------------------


def test_an_empty_deny_list_goes_and_says_no_names_were_given(tmp_path: Path) -> None:
    """(push-hygiene-gate#TC-05)"""
    lab = _make_lab(tmp_path, deny="")
    before = _remote_branch(lab, "main")
    _write_commit(lab, {"docs/ok.md": _lines("# ok", "text")})

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, outcome)
    assert _NO_NAMES in outcome.output, outcome.output
    assert _read_line(messages=1, added=2) in outcome.output, outcome.output


def test_a_comment_in_the_list_is_not_a_name(tmp_path: Path) -> None:
    """A line that starts with `#`, after blanks too. A note after a name is part of the
    name. (push-hygiene-gate#TC-05b)"""
    name, noted = _a_name(), _a_name()
    lab = _make_lab(
        tmp_path,
        deny=_lines("# three customers", "  # of ours", name, f"{noted} # signed"),
    )
    before = _remote_branch(lab, "main")
    _write_commit(lab, {"docs/ok.md": _lines("three customers", "of ours", noted)})
    gone = _push(lab, "main")
    after = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/a.md": _lines(name)})

    outcome = _push(lab, "main")

    _assert_pushed(lab, before, gone)
    assert "deny list: 2 name(s)" in gone.output, gone.output
    _assert_refused(lab, after, outcome)
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}


# --- NFR-04: nothing private is tracked --------------------------------------------------


def test_the_deny_list_stays_out_of_the_tree(tmp_path: Path) -> None:
    """The check is fired first at a copy of the list placed in the working tree, which
    `git status` must name. (push-hygiene-gate#TC-08)"""
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    stray = lab.clone / _LIST_NAME
    stray.write_text(_lines(name), encoding="utf-8")
    assert _LIST_NAME in _git_ok(lab, "status", "--porcelain", "--untracked-files=all")
    stray.unlink()
    before = _remote_branch(lab, "main")
    _write_commit(lab, {"docs/notes.md": _lines("# notes", f"uses {name}")})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome, _CLASS_NAME)
    assert lab.deny_list.is_file()
    status = _git_ok(lab, "status", "--porcelain", "--untracked-files=all")
    assert _LIST_NAME not in status, status
    assert _LIST_NAME not in _git_ok(lab, "ls-files"), "the list is tracked"


# --- The hooks themselves ----------------------------------------------------------------


def _hooks_git_would_skip(root: Path, env: Mapping[str, str]) -> tuple[int, list[str]]:
    """How many files git tracks in `.githooks/`, and those it would not run: the tracked
    mode decides, since a fresh checkout gets it, whatever the working copy's is."""
    listed = _run([_GIT, "ls-files", "-s", "--", ".githooks"], cwd=root, env=env)
    assert listed.returncode == 0, listed.output
    files = listed.output.splitlines()
    return len(files), [line for line in files if not line.startswith("100755 ")]


def test_git_tracks_every_hook_as_executable(tmp_path: Path) -> None:
    """Fired first at a repository whose hook is tracked as a plain file.
    (push-hygiene-gate#TC-11)"""
    lab = _make_lab(tmp_path, deny=None, hooks=False)
    _write_commit(lab, {".githooks/pre-push": _lines("#!/bin/sh")})
    count, skipped = _hooks_git_would_skip(lab.clone, lab.env)
    assert (count, len(skipped)) == (1, 1), "a hook git would skip was not seen"

    count, skipped = _hooks_git_would_skip(_KIT_ROOT, lab.env)

    assert count == len(list(_HOOKS_DIR.iterdir())) >= 2
    assert skipped == []


# --- The tests themselves ----------------------------------------------------------------


def test_the_cases_read_no_git_file_of_this_machines_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """git also reads `$XDG_CONFIG_HOME/git/attributes`, which the variables for its own
    configuration do not move: one there would hide every text file from the gate.
    (push-hygiene-gate#TC-12)"""
    attributes = tmp_path / "user" / "git" / "attributes"
    attributes.parent.mkdir(parents=True)
    attributes.write_text("* -diff\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "user"))
    name = _a_name()
    lab = _make_lab(tmp_path, deny=_lines(name))
    before = _remote_branch(lab, "main")
    sha = _write_commit(lab, {"docs/a.md": _lines(f"uses {name}")})

    outcome = _push(lab, "main")

    _assert_refused(lab, before, outcome)
    assert _refusals(outcome) == {_refusal(sha, "docs/a.md:1", _CLASS_NAME)}


# --- NFR-01: one source of patterns ------------------------------------------------------


def _source_problems(source: str) -> list[str]:
    """What is wrong with a checker's source: more regex literals than the one attribution
    pattern, a regex imported by name, or an imported table, scope or allowlist not used."""
    tree = ast.parse(source)
    problems: list[str] = []
    regex_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "re"
    ]
    if len(regex_calls) != 1:
        problems.append(f"{len(regex_calls)} regex calls, expected the one pattern")
    elif not _is_the_attribution_pattern(regex_calls[0]):
        problems.append("the one regex call is not the attribution pattern")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "re":
            problems.append("a name imported from re")
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            used.add(node.value)
        elif isinstance(node, ast.Attribute):
            used.add(node.attr)
        elif isinstance(node, ast.Name):
            used.add(node.id)
    problems.extend(
        f"{name} is not used" for name in _IMPORTED_NAMES if name not in used
    )
    return problems


def _is_the_attribution_pattern(call: ast.Call) -> bool:
    first = call.args[0] if call.args else None
    return (
        isinstance(first, ast.Constant)
        and isinstance(first.value, str)
        and "co-authored-by" in first.value.lower()
    )


def test_every_pattern_but_the_attribution_one_is_imported() -> None:
    """The source check, fired first at a copy that inlines one pattern and at a copy that
    drops one imported name. (push-hygiene-gate#TC-09, also NFR-01)"""
    source = _CHECKER.read_text(encoding="utf-8")
    inlined = source + '\n_INLINED = re.compile("something")\n'
    renamed = source.replace("_INTERNAL_IDS", "_NOT_THE_TABLE")

    assert _source_problems(inlined), "an inlined pattern was not seen"
    assert _source_problems(renamed), "a dropped imported name was not seen"
    assert _source_problems(source) == []
