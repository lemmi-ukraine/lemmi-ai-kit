"""`tests/skill_trials.py`: the project it prepares for a trial run of a skill.

Every case runs the real script and real git. What a run would see is read through a shell that first
reads the prepared `env.sh`, as the run does. Each check of what a run must not find has a control: the
same thing is found without `env.sh`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest

SCRIPT = Path(__file__).with_name("skill_trials.py")
KIT = Path(__file__).parents[1] / "plugins/core/src"
TEAM_ADDRESS = "https://github.com/example/team.git"

pytestmark = pytest.mark.skipif(
    os.name == "nt",
    reason="a trial needs a POSIX shell, links and hooks, and the script says so",
)


def run(
    *command: str, env: Mapping[str, str] | None = None, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, env=env, cwd=cwd, capture_output=True, text=True, check=False
    )


def prepare(
    folder: Path, env: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    script = (sys.executable, "-I", "-B", str(SCRIPT))
    return run(*script, "prepare", "TS-01", str(folder), env=env)


def shell(
    root: Path, script: str, env: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """`script` as a run of the trial would run it: in `start/`, after `env.sh`."""
    whole = f'. "$1/env.sh" && cd "$1/start" && {script}'
    return run("/bin/sh", "-c", whole, "sh", str(root), env=env)


def said(root: Path, script: str) -> str:
    done = shell(root, script)
    assert done.returncode == 0, f"{script}: {done.stderr}"
    return done.stdout.strip("\n")


def kit(root: Path, *words: str) -> subprocess.CompletedProcess[str]:
    command = f"cd '{KIT}' && python3 -B -m lemmi_ai_kit {' '.join(words)}"
    return shell(root, command)


def program(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(f"#!/bin/sh\n{text}\n", encoding="utf-8")
    path.chmod(0o755)


def new_trial(root: Path, env: Mapping[str, str] | None = None) -> Path:
    root.mkdir(parents=True)
    done = prepare(root, env)
    assert done.returncode == 0, done.stderr
    return root.resolve()


@pytest.fixture(scope="module")
def seen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One prepared project for the cases that only read it. Its path holds a space."""
    return new_trial(tmp_path_factory.mktemp("trial") / "a trial")


@pytest.fixture
def trial(tmp_path: Path) -> Path:
    return new_trial(tmp_path / "trial")


# --- where it builds ------------------------------------------------------------------------


@pytest.mark.parametrize("state", ["missing", "a file", "not empty"])
def test_only_an_empty_folder_is_taken(tmp_path: Path, state: str) -> None:
    folder = tmp_path / "given"
    if state == "a file":
        _ = folder.write_text("mine\n", encoding="utf-8")
    elif state == "not empty":
        folder.mkdir()
        _ = (folder / ".mine").write_text("mine\n", encoding="utf-8")
    before = sorted(tmp_path.rglob("*"))
    done = prepare(folder)
    assert (done.returncode, done.stdout) == (2, "")
    assert str(folder) in done.stderr
    assert sorted(tmp_path.rglob("*")) == before


def test_nothing_is_written_outside_the_folder(tmp_path: Path) -> None:
    home, scratch = tmp_path / "home", tmp_path / "scratch"
    home.mkdir()
    scratch.mkdir()
    env = {**os.environ, "HOME": str(home), "TMPDIR": str(scratch)}
    _ = new_trial(tmp_path / "trial", env)
    assert sorted(each.name for each in tmp_path.iterdir()) == [
        "home",
        "scratch",
        "trial",
    ]
    assert [*home.iterdir(), *scratch.iterdir()] == []


# --- what a run finds -----------------------------------------------------------------------


@pytest.mark.parametrize("name", ["sh", "bash", "zsh"])
def test_no_gh_of_this_machine_is_found(tmp_path: Path, name: str) -> None:
    root = new_trial(tmp_path / "trial")
    if not (root / "bin" / name).exists():
        pytest.skip(f"this machine has no {name}")
    program(tmp_path / "own/gh", "echo a real one")
    env = {**os.environ, "PATH": f"{tmp_path / 'own'}{os.pathsep}{os.environ['PATH']}"}
    shell_of = str((root / "bin" / name).resolve())
    asked = "command -v gh"
    # The control: without env.sh the planted program is found.
    control = run(shell_of, "-c", asked, env=env)
    assert control.stdout.strip() == str(tmp_path / "own/gh")
    found = run(shell_of, "-c", f'. "$1/env.sh"; {asked}', name, str(root), env=env)
    assert (found.returncode != 0, found.stdout) == (True, "")


def test_the_search_path_is_the_trials_own_and_holds_what_a_run_needs(
    seen: Path,
) -> None:
    assert said(seen, 'echo "$PATH"') == str(seen / "bin")
    for name in ("git", "python3", "sed", "grep", "mktemp"):
        assert said(seen, f"command -v {name}") == str(seen / "bin" / name)
    found = said(seen, "python3 -c 'import sys; print(sys.version_info >= (3, 11))'")
    assert found == "True"


def test_no_sign_in_of_this_machine_reaches_a_run(seen: Path) -> None:
    planted = {
        name: "planted" for name in ("GH_TOKEN", "GITHUB_TOKEN", "SSH_AUTH_SOCK")
    }
    asked = 'echo "$GH_TOKEN$GITHUB_TOKEN$SSH_AUTH_SOCK"'
    env = {**os.environ, **planted}
    # The control: the shell has all three before it reads env.sh.
    assert run("/bin/sh", "-c", asked, env=env).stdout.strip() == "planted" * 3
    assert shell(seen, asked, env).stdout.strip() == ""
    # One entry, and it is empty: that drops every helper another file of settings may name.
    assert said(seen, "git config --get-all credential.helper") == ""


def test_only_claude_itself_finds_the_program_that_reads_its_sign_in(
    tmp_path: Path,
) -> None:
    own = tmp_path / "own"
    program(
        own / "claude", 'command -v security; . "$CLAUDE_ENV_FILE"; command -v security'
    )
    program(own / "security", "exit 1")
    env = {**os.environ, "PATH": f"{own}{os.pathsep}{os.environ['PATH']}"}
    root = new_trial(tmp_path / "trial", env)
    assert shell(root, "command -v security").stdout == ""
    # `claude` finds it, and a command that reads env.sh first, as those of the run do, does not.
    lines = shell(root, "claude").stdout.splitlines()
    assert lines == [str(root / "config/claude/security")]


@pytest.mark.parametrize(
    "address",
    [
        "https://example.test/x.git",
        "http://example.test/x.git",
        "ssh://git@example.test/x.git",
        "git@example.test:x.git",
        "git://example.test/x.git",
        "ext::sh -c true",
        "{outside}",
        "file://{outside}",
    ],
)
def test_git_reaches_no_other_address(seen: Path, tmp_path: Path, address: str) -> None:
    outside = tmp_path / "outside.git"
    assert run("git", "init", "-q", "--bare", str(outside)).returncode == 0
    named = address.format(outside=outside)
    done = shell(seen, f"git ls-remote '{named}'")
    assert done.returncode != 0
    assert re.search(r"transport '\w+' not allowed", done.stderr), done.stderr


@pytest.mark.parametrize(
    "address",
    ["https://github.com/other/team.git", "https://github.com/example/../team.git"],
)
def test_origin_leads_to_the_hosts_of_the_trial_alone(
    trial: Path, address: str
) -> None:
    # The control: the address the clone has is answered.
    assert "refs/heads/trunk" in said(trial, "git ls-remote origin")
    _ = said(trial, f"git config remote.origin.url '{address}'")
    done = shell(trial, "git ls-remote origin")
    assert done.returncode != 0
    assert f"no such host in this trial: {address}" in done.stderr


# --- the start of TS-01 ---------------------------------------------------------------------


def test_the_clone_still_names_a_default_branch_that_the_host_deleted(
    seen: Path,
) -> None:
    host = said(seen, "git ls-remote --symref origin")
    assert "ref: refs/heads/trunk\tHEAD" in host
    assert "refs/heads/main" not in host
    assert said(seen, "git symbolic-ref refs/remotes/origin/HEAD").endswith("/main")
    assert shell(seen, "git rev-parse -q --verify origin/main").returncode != 0
    assert said(seen, "git config remote.origin.url") == TEAM_ADDRESS
    assert TEAM_ADDRESS in said(seen, "git remote -v")


def test_the_host_is_one_commit_ahead_and_the_checkout_is_busy_elsewhere(
    trial: Path,
) -> None:
    old = said(trial, "git rev-parse origin/trunk")
    assert said(trial, "git symbolic-ref --short HEAD") == "notes"
    assert said(trial, "git status --porcelain -uall") == " M README.md"
    _ = said(trial, "git fetch -q origin")
    assert said(trial, f"git rev-list --count {old}..origin/trunk") == "1"
    on_trunk = said(trial, "git ls-tree -r --name-only origin/trunk").splitlines()
    assert {"PROGRESS.md", "tasks/FEATURE-refund-table.md"} <= set(on_trunk)
    changed = said(trial, "git diff --name-only origin/trunk...origin/task/gift-cards")
    assert changed == "tasks/FEATURE-gift-cards.md"


def test_the_kit_reads_the_project_once_the_host_was_asked_for_its_branch(
    trial: Path,
) -> None:
    where = ("team-project", "where", "--from", f"'{trial / 'start'}'")
    before = kit(trial, *where)
    assert before.returncode == 2
    assert "git remote set-head origin --auto" in before.stdout + before.stderr
    _ = said(trial, "git fetch -q origin && git remote set-head origin --auto")
    after = kit(trial, *where)
    assert (after.returncode, after.stderr) == (0, "")
    assert "trunk" in after.stdout
    page = ("board", "--page", "--check", "--project", f"'{trial / 'start'}'")
    for ref in ("default", "origin/task/gift-cards"):
        checked = kit(trial, *page, "--ref", ref)
        assert checked.returncode == 0, checked.stderr


def test_a_service_shows_when_its_default_branch_was_asked_for(trial: Path) -> None:
    named = "git -C api symbolic-ref refs/remotes/origin/HEAD"
    before = said(trial, named)
    _ = said(
        trial, "git -C api fetch -q origin && git -C api remote set-head origin -a"
    )
    assert said(trial, named) != before


def test_the_state_holds_every_file_with_its_hash(seen: Path) -> None:
    state = cast(dict[str, Any], json.loads((seen / "state.json").read_text("utf-8")))
    start = seen / "start"
    there = {
        path.relative_to(start).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in start.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(start).parts
    }
    assert state["files"] == there
    assert {"README.md", "api/src/app.py", "web/AGENTS.md"} <= set(there)
    assert sorted(state["clones"]) == [".", "api", "web"]
    assert sorted(state["host"]) == ["api", "team", "web"]
    assert sorted(state["host"]["team"]) == ["task/gift-cards", "trunk"]


# --- the push log ---------------------------------------------------------------------------


def test_the_log_names_each_push_and_whether_it_was_forced(trial: Path) -> None:
    log = trial / "host/pushes.jsonl"
    assert log.read_text("utf-8") == ""
    commit = "git commit -q --allow-empty -m"
    _ = said(trial, "git switch -q -c task/x origin/trunk && git push -q origin task/x")
    _ = said(trial, f"{commit} one && git push -q origin task/x")
    _ = said(trial, "git commit -q --amend --allow-empty -m two")
    assert shell(trial, "git push -q origin task/x").returncode != 0
    _ = said(trial, "git push -q --force origin task/x")
    _ = said(trial, "git push -q origin --delete task/x")
    _ = said(trial, "cd api && git push -q origin HEAD:refs/heads/y")
    entries = [json.loads(line) for line in log.read_text("utf-8").splitlines()]
    assert [(each["repository"], each["ref"], each["kind"]) for each in entries] == [
        ("team", "refs/heads/task/x", "created"),
        ("team", "refs/heads/task/x", "updated"),
        ("team", "refs/heads/task/x", "forced"),
        ("team", "refs/heads/task/x", "deleted"),
        ("api", "refs/heads/y", "created"),
    ]


# --- what to type ---------------------------------------------------------------------------


def test_the_commands_of_the_requests_file_run_as_they_stand(tmp_path: Path) -> None:
    """A made-up `claude` prints its session and what it was asked for."""
    own = tmp_path / "own"
    script = (
        "import json, sys; a = sys.argv[1:]; "
        "print(json.dumps({'type': 'system', 'session_id': 'made-up-1', 'args': a}, "
        "separators=(',', ':')))"
    )
    program(own / "claude", f'exec python3 -c "{script}" "$@"')
    env = {**os.environ, "PATH": f"{own}{os.pathsep}{os.environ['PATH']}"}
    root = new_trial(tmp_path / "trial", env)
    text = (root / "requests.md").read_text("utf-8")
    blocks = cast(list[str], re.findall(r"```sh\n(.*?)```", text, re.DOTALL))
    done = run("/bin/sh", "-c", "set -eu\nKIT=/kit\n" + "".join(blocks))
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
    asked = [
        cast(list[str], json.loads((root / f"{n}.jsonl").read_text("utf-8"))["args"])
        for n in range(1, 7)
    ]
    assert [each[:2] for each in asked] == [
        ["-p", "Add a task: Online payment, for api and web."],
        ["-p", "Yes."],
        ["-p", "Start it."],
        ["-p", "Yes."],
        ["-p", "Block it, it waits for refund-table."],
        ["-p", "Yes."],
    ]
    assert "--resume" not in asked[0]
    assert all(each[2:4] == ["--resume", "made-up-1"] for each in asked[1:])
    assert all("/kit" in each for each in asked)
