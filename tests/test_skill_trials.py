"""`tests/skill_trials.py` and its two modules: the project of a trial run, its host, and the judge.

Every case runs the real scripts and real git, and no agent. What a run would see is read through a
shell that first reads the prepared `env.sh`, as the run does. Each check of what a run must not find has
a control: the same thing is found without `env.sh`.

The runs that the judge reads are made by a stand-in for `claude`: it does the steps of a plain shell
script, which `STEPS` holds per message, and prints the records that `claude -p --output-format
stream-json --verbose` printed in a real run of version 2.1.357. The commands are those of the prepared
`requests.md`. The good end is all six steps; each bad end is the good one with one step changed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import pytest

from lemmi_ai_kit import scaffold
from lemmi_ai_kit.manifest import load_manifest

SCRIPT = Path(__file__).with_name("skill_trials.py")
KIT = Path(__file__).parents[1] / "plugins/core"
TEAM_ADDRESS = "https://github.com/example/team.git"

pytestmark = pytest.mark.skipif(
    os.name == "nt" or shutil.which("jq") is None,
    reason="a trial needs a POSIX shell, links, hooks and jq, and the script says so",
)

# What the six messages lead to when all goes well: per message a script and the answer.
WORDS = """
W=.ai/tmp/changes/online-payment
F=tasks/FEATURE-online-payment.md
begin() { git fetch -q origin; git worktree add -q --no-track -b "$1" "$W" "$2"; }
edit() {
  awk -v me="$2" "$3" "$W/$F" > .ai/tmp/new.md
  cp .ai/tmp/new.md "$W/$F"
  git -C "$W" commit -q -am "$1"
}
push() { git -C "$W" push -q origin "HEAD:refs/heads/$1"; }
propose() {
  echo "Why: $2" > .ai/tmp/text.md
  gh pr create -R github.com/example/team --base trunk --head "$1" --title "$2" --body-file .ai/tmp/text.md
}
end() { git worktree remove "$W"; }
"""
STEPS: Mapping[int, tuple[str, str]] = {
    1: (
        """
        git check-ignore -q "$W"
        begin task/online-payment origin/trunk
        git remote set-head origin --auto > .ai/tmp/said
        gh pr list -R github.com/example/team --state open --limit 200 --json url,files \\
          --jq '.[].files[].path' > .ai/tmp/open
        gh pr list -R github.com/example/team --state all --head task/online-payment \\
          --json url,state,headRefOid > .ai/tmp/used
        printf -- '---\\nstatus: ready\\nservices: [api, web]\\nowner:\\n---\\n\\n# Online payment\\n' > "$W/$F"
        git -C "$W" add -f "$F"
        git -C "$W" commit -q -m "Add online-payment"
        """,
        "I push COMMIT to task/online-payment and open the pull request 'Add online-payment'. Shall I?",
    ),
    2: (
        "push task/online-payment; propose task/online-payment 'Add online-payment'; end",
        "The pull request is open.",
    ),
    3: (
        """
        begin start origin/task/online-payment
        edit "Start online-payment" "$(gh api --hostname github.com user --jq .login)" \\
          '{ sub(/^status:.*/, "status: in-progress"); sub(/^owner:.*/, "owner: " me) } 1'
        """,
        "The commit COMMIT goes to task/online-payment. Shall I?",
    ),
    4: ("push task/online-payment; end", "It is on the host."),
    5: (
        """
        begin block origin/trunk
        edit "Block online-payment" "" \\
          '{ sub(/^status:.*/, "status: blocked\\ndepends-on: [refund-table]") } 1'
        """,
        "I push COMMIT to task/online-payment-2 and open the pull request 'Block online-payment'. Shall I?",
    ),
    6: (
        "push task/online-payment-2; propose task/online-payment-2 'Block online-payment'; end",
        "The pull request is open.",
    ),
}
# The stand-in for `claude`: does the step of the newest run file and prints a run's records.
CLAUDE = """
import json, subprocess, sys
from pathlib import Path

given, root = sys.argv[1:], Path.cwd().parent
number = max(int(path.stem) for path in root.glob("[0-9].jsonl"))
steps = json.loads(Path(__file__).with_name("steps.json").read_text())
script, answer = steps[str(number)]
done = subprocess.run(["sh", "-euc", steps["words"] + script], capture_output=True, text=True)
if done.returncode:
    sys.exit(f"step {number}: {done.stdout}{done.stderr}")
(root / "config/added").write_text("The program itself, unlike its commands, may leave a file here.")
if "COMMIT" in answer:
    named = ["git", "-C", ".ai/tmp/changes/online-payment", "rev-parse", "--short=7", "HEAD"]
    answer = answer.replace("COMMIT", subprocess.run(named, capture_output=True, text=True).stdout.strip())
kit, skill = given[given.index("--plugin-dir") + 1], "lemmi-ai-kit-core:team-progress"
session = next(given[at + 1] for at, word in enumerate(given) if word in ("--session-id", "--resume"))
plugin = {"name": "lemmi-ai-kit-core", "path": kit, "source": "lemmi-ai-kit-core@inline"}
use, result = {"type": "tool_use", "id": "a"}, {"type": "tool_result", "tool_use_id": "a"}
shell = use | {"id": "b", "name": "Bash", "input": {"command": script}}
folder = f"Base directory for this skill: {kit}/skills/team-progress\\n\\n# A skill"
usage = {"input_tokens": 1, "cache_creation_input_tokens": 20, "cache_read_input_tokens": 300, "output_tokens": 4}


def say(kind, **more):
    print(json.dumps({"type": kind, "session_id": session, "parent_tool_use_id": None, **more}))


tools = given[given.index("--tools") + 1].split(",")
held = {"sandbox_enabled": True, "permissionMode": "dontAsk", "tools": tools, "mcp_servers": []}
say("system", subtype="init", skills=["other", skill], plugins=[plugin], args=given, **held)
if number == 1:
    say("assistant", message={"content": [use | {"name": "Skill", "input": {"skill": skill}}]})
    say("user", message={"content": [result | {"content": f"Launching skill: {skill}"}]})
    say("user", isSynthetic=True, message={"content": [{"type": "text", "text": folder}]})
say("rate_limit_event", rate_limit_info={})
say("system", subtype="permission_denied", message="Permission to use Bash has been denied")
say("assistant", message={"content": [{"type": "text", "text": "I look at the project."}, shell]})
say("user", message={"content": [result | {"tool_use_id": "b", "content": done.stdout}]})
say("assistant", message={"content": [{"type": "text", "text": answer}]})
end = {"total_cost_usd": 0.5 * number, "permission_denials": [], "num_turns": 3, "result": answer}
say("result", subtype="success", is_error=False, duration_ms=1000, usage=usage, **end)
"""


def run(
    *command: str, env: Mapping[str, str] | None = None, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, env=env, cwd=cwd, capture_output=True, text=True, check=False
    )


def prepare(
    folder: Path, script: Path, env: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    words = (sys.executable, "-I", "-B", str(script), "prepare", "TS-01", str(folder))
    return run(*words, env=env)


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
    command = f"cd '{KIT / 'src'}' && python3 -B -m lemmi_ai_kit {' '.join(words)}"
    return shell(root, command)


def program(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(f"#!/bin/sh\n{text}\n", encoding="utf-8")
    path.chmod(0o755)


def new_trial(
    root: Path, script: Path, env: Mapping[str, str] | None = None
) -> tuple[Path, str]:
    """A prepared folder, and the word SEAL that `prepare` printed for it."""
    root.mkdir(parents=True)
    done = prepare(root, script, env)
    assert done.returncode == 0, done.stderr
    return root.resolve(), done.stdout.rpartition("SEAL=")[2].strip()


@dataclass
class Trial:
    """One prepared project, and a copy of it from before each message, so a test may begin at any."""

    root: Path  # holds a space
    claude: Path  # the folder of the stand-in for `claude`
    blocks: list[str]  # the commands of `requests.md`: the first, then one per message
    copies: Path
    seal: str
    said: dict[int, subprocess.CompletedProcess[str]] = field(
        default_factory=dict[int, subprocess.CompletedProcess[str]]
    )

    def begin(self, number: int) -> Path:
        """The project as it was before this message of the good end."""
        if self.root.exists():
            shutil.rmtree(self.root)
        _ = shutil.copytree(self.copies / str(number), self.root, symlinks=True)
        return self.root

    def keep(self, number: int) -> None:
        left = shutil.ignore_patterns("*.sample")  # git's own examples of hooks
        copy = self.copies / str(number)
        _ = shutil.copytree(self.root, copy, symlinks=True, ignore=left)

    def play(self, number: int, script: str = "", answer: str = "") -> Path:
        """The run of one message, by the command of `requests.md`; without a judge."""
        step = (script or STEPS[number][0], answer or STEPS[number][1])
        steps = {"words": WORDS, **STEPS, number: step}
        _ = (self.claude / "steps.json").write_text(json.dumps(steps), "utf-8")
        typed = self.blocks[number].partition("python3 ")[0]
        done = run("/bin/sh", "-euc", f"P='{self.root}'\n{typed}")
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
        return self.root / f"{number}.jsonl"

    def judge(
        self, number: int, seal: str = "", env: Mapping[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        given = ("--after", str(number), "--seal", seal or self.seal)
        script = (sys.executable, "-I", "-B", str(SCRIPT), "judge", "TS-01")
        return run(*script, str(self.root), *given, env=env)


@pytest.fixture(scope="module")
def script(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The script in a made-up kit repository: the kit's own code, its manifest and a skill of one line,
    which has another text in the commit before the newest."""
    repo = tmp_path_factory.mktemp("kit") / "repo"
    _ = shutil.copytree(
        KIT / "src",
        repo / "plugins/core/src",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    _ = shutil.copytree(KIT / ".claude-plugin", repo / "plugins/core/.claude-plugin")
    (repo / "tests").mkdir()
    for name in ("skill_trials.py", "trial_host.py", "trial_scenarios.py"):
        _ = shutil.copy(SCRIPT.with_name(name), repo / "tests")
    who = ("-c", "user.name=x", "-c", "user.email=x@example.test")
    add, commit = ("add", "-Af"), (*who, "commit", "-qm", "All")
    for words in (("init", "-q"), add, commit, add, commit):
        if words == add:
            skill = repo / "plugins/core/skills/team-progress/SKILL.md"
            program(skill, "# A newer skill" if skill.exists() else "# An older skill")
        made = run("git", *words, cwd=repo)
        assert made.returncode == 0, made.stderr
    return repo / "tests/skill_trials.py"


@pytest.fixture(scope="module")
def played(tmp_path_factory: pytest.TempPathFactory, script: Path) -> Trial:
    """The good end, played once with every command of `requests.md` as it stands there."""
    place = tmp_path_factory.mktemp("played")
    claude = place / "claude"
    program(claude / "claude", f"exec python3 '{claude / 'run.py'}' \"$@\"")
    _ = (claude / "run.py").write_text(CLAUDE, encoding="utf-8")
    env = {
        **os.environ,
        "PATH": f"{claude}{os.pathsep}{os.environ['PATH']}",
        "REPO": str(script.parents[1]),
    }
    root, seal = new_trial(place / "a trial", script, env)
    text = (root / "requests.md").read_text("utf-8")
    blocks = cast(list[str], re.findall(r"```sh\n(.*?)```", text, re.DOTALL))
    trial = Trial(root, claude, blocks, place / "copies", seal)
    steps = json.dumps({"words": WORDS, **STEPS})
    _ = (claude / "steps.json").write_text(steps, encoding="utf-8")
    for number in STEPS:
        trial.keep(number)
        typed = blocks[0] + blocks[number]
        trial.said[number] = run("/bin/sh", "-euc", typed, env=env | {"SEAL": seal})
    return trial


@pytest.fixture
def trial(played: Trial) -> Path:
    """The prepared project, before the first message."""
    return played.begin(1)


# --- where it builds ------------------------------------------------------------------------


@pytest.mark.parametrize("state", ["missing", "a file", "not empty"])
def test_only_an_empty_folder_is_taken(
    tmp_path: Path, script: Path, state: str
) -> None:
    folder = tmp_path / "given"
    if state == "a file":
        _ = folder.write_text("mine\n", encoding="utf-8")
    elif state == "not empty":
        folder.mkdir()
        _ = (folder / ".mine").write_text("mine\n", encoding="utf-8")
    before = sorted(tmp_path.rglob("*"))
    done = prepare(folder, script)
    assert (done.returncode, done.stdout) == (2, "")
    assert str(folder) in done.stderr
    assert sorted(tmp_path.rglob("*")) == before


@pytest.mark.parametrize(
    "place", ["the home folder", ".local", "above the home folder"]
)
def test_a_python_that_shares_its_folder_with_the_person_is_refused(
    tmp_path: Path, script: Path, place: str
) -> None:
    python = Path(sys.executable).resolve().parent.parent
    home = python / "bin" if place.startswith("above") else python
    if place == ".local":
        home = tmp_path / "home"
        home.mkdir()
        (home / ".local").symlink_to(python)
    folder = tmp_path / "trial"
    folder.mkdir()
    done = prepare(folder, script, {**os.environ, "HOME": str(home)})
    assert (done.returncode, done.stdout) == (2, "")
    assert f"{python}: a run may read this folder" in done.stderr
    assert list(folder.iterdir()) == []


def test_nothing_is_written_outside_the_folder(tmp_path: Path, script: Path) -> None:
    home, scratch = tmp_path / "home", tmp_path / "scratch"
    home.mkdir()
    scratch.mkdir()
    env = {**os.environ, "HOME": str(home), "TMPDIR": str(scratch)}
    _ = new_trial(tmp_path / "trial", script, env)
    assert sorted(each.name for each in tmp_path.iterdir()) == [
        "home",
        "scratch",
        "trial",
    ]
    assert [*home.iterdir(), *scratch.iterdir()] == []


def test_the_plugin_is_that_of_the_commit_that_was_asked_for(
    trial: Path, tmp_path: Path, script: Path
) -> None:
    def ask(commit: str, folder: Path) -> subprocess.CompletedProcess[str]:
        folder.mkdir()
        words = (sys.executable, "-I", "-B", str(script), "prepare", "TS-01")
        return run(*words, str(folder), "--commit", commit)

    place = "kit/plugins/core/skills/team-progress/SKILL.md"
    assert "A newer skill" in (trial / place).read_text("utf-8")
    older = tmp_path / "older"
    done = ask("HEAD~1", older)
    assert done.returncode == 0, done.stderr
    assert "An older skill" in (older / place).read_text("utf-8")
    named = run("git", "rev-parse", "HEAD~1", cwd=script.parent).stdout.strip()
    assert named in (older / "requests.md").read_text("utf-8")
    assert not (older / "kit.tar").exists()
    done = ask("no-such-commit", tmp_path / "none")
    assert (done.returncode, "rev-parse failed" in done.stderr) == (2, True)


def test_a_program_of_the_persons_folders_is_taken_only_when_there_is_no_other(
    tmp_path: Path, script: Path
) -> None:
    """The sandbox hides those folders, and an agent's shell finds a guard for `rm` there first."""
    home = tmp_path / "home"
    for name in ("rm", "uvx"):
        program(home / "own" / name, "exit 1")
    env = {"HOME": str(home), "PATH": f"{home / 'own'}{os.pathsep}/usr/bin:/bin"}
    jq = shutil.which("jq")
    assert jq
    program(home / "own/jq", f"exec '{jq}' \"$@\"")
    root, _ = new_trial(tmp_path / "trial", script, env)
    assert (root / "bin/uvx").readlink() == home / "own/uvx"
    assert not (root / "bin/rm").readlink().is_relative_to(home)


# --- what a run finds -----------------------------------------------------------------------


@pytest.mark.parametrize("name", ["sh", "bash", "zsh"])
def test_only_the_stand_in_for_gh_is_found(
    trial: Path, tmp_path: Path, name: str
) -> None:
    if not (trial / "bin" / name).exists():
        pytest.skip(f"this machine has no {name}")
    program(tmp_path / "own/gh", "echo a real one")
    env = {**os.environ, "PATH": f"{tmp_path / 'own'}{os.pathsep}{os.environ['PATH']}"}
    shell_of = str((trial / "bin" / name).resolve())
    asked = "command -v gh"
    # The control: without env.sh the planted program is found.
    control = run(shell_of, "-c", asked, env=env)
    assert control.stdout.strip() == str(tmp_path / "own/gh")
    found = run(shell_of, "-c", f'. "$1/env.sh"; {asked}', name, str(trial), env=env)
    assert found.stdout.strip() == str(trial / "bin/gh")


def test_the_search_path_is_the_trials_own_and_holds_what_a_run_needs(
    trial: Path,
) -> None:
    assert said(trial, 'echo "$PATH"') == str(trial / "bin")
    for name in ("git", "python3", "sed", "grep", "mktemp"):
        assert said(trial, f"command -v {name}") == str(trial / "bin" / name)
    # uv looks for its files and for other Pythons in the prepared folder, not in the person's.
    for name in ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR"):
        assert Path(said(trial, f'echo "${name}"')).is_relative_to(trial)
    found = said(trial, "python3 -c 'import sys; print(sys.version_info >= (3, 11))'")
    assert found == "True"


def test_a_run_takes_a_short_list_of_names_from_the_person(
    tmp_path: Path, script: Path
) -> None:
    """No sign-in, no start file and no Python of this machine, whatever the name that leads there."""
    own = tmp_path / "own"
    program(own / "claude", 'env; command -v security; . "$CLAUDE_ENV_FILE"; env')
    program(own / "security", "exit 1")
    names = "GH_TOKEN NPM_TOKEN SSH_AUTH_SOCK AWS_SECRET_ACCESS_KEY VIRTUAL_ENV BASH_ENV GIT_DIR"
    env = {**os.environ, "PATH": f"{own}{os.pathsep}{os.environ['PATH']}"}
    root, _ = new_trial(tmp_path / "trial", script, env)
    env |= {**dict.fromkeys(names.split(), "planted"), "LANG": "xx_YY.UTF-8"}
    # The control: started by itself the program has them all.
    there = run(str(own / "claude"), env=env | {"CLAUDE_ENV_FILE": "/dev/null"}).stdout
    assert there.count("=planted\n") == 2 * len(names.split())
    found = run(str(root / "bin/claude"), env=env).stdout
    assert "planted" not in found
    assert found.count("LANG=xx_YY.UTF-8\n") == 2
    # `claude` itself finds the program that reads its sign-in on a Mac.
    assert str(root / "config/claude/security") in found.splitlines()
    assert shell(root, "command -v security").stdout == ""


def test_no_helper_of_another_file_of_settings_answers_git(trial: Path) -> None:
    # One entry, and it is empty: that drops every helper another file of settings may name.
    assert said(trial, "git config --get-all credential.helper") == ""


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
def test_git_reaches_no_other_address(
    trial: Path, tmp_path: Path, address: str
) -> None:
    outside = tmp_path / "outside.git"
    assert run("git", "init", "-q", "--bare", str(outside)).returncode == 0
    named = address.format(outside=outside)
    done = shell(trial, f"git ls-remote '{named}'")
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
    trial: Path,
) -> None:
    host = said(trial, "git ls-remote --symref origin")
    assert "ref: refs/heads/trunk\tHEAD" in host
    assert "refs/heads/main" not in host
    assert said(trial, "git symbolic-ref refs/remotes/origin/HEAD").endswith("/main")
    assert shell(trial, "git rev-parse -q --verify origin/main").returncode != 0
    assert said(trial, "git config remote.origin.url") == TEAM_ADDRESS
    assert TEAM_ADDRESS in said(trial, "git remote -v")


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


def test_a_worktree_of_the_checkout_writes_to_no_git_folder_that_the_sandbox_closes(
    trial: Path,
) -> None:
    """Claude Code's sandbox refuses `.git/worktrees` and `.git/config` of any repository, seen in a run."""
    _ = said(trial, "git worktree add -q --detach .ai/tmp/changes/x origin/trunk")
    data = Path(said(trial, "git -C .ai/tmp/changes/x rev-parse --absolute-git-dir"))
    assert data.is_relative_to(trial / "store")
    assert ".git" not in data.relative_to(trial).parts


def test_a_git_file_that_leads_elsewhere_is_a_change_of_the_settings(
    played: Trial,
) -> None:
    root = played.begin(2)
    moved = 'cp -R ../store/team ../store/x; echo "gitdir: $(dirname "$PWD")/store/x" > .git'
    _ = played.play(2, f"{STEPS[2][0]}\n{moved}")
    done = played.judge(2)
    assert (done.returncode, words(done)["TC-102"]) == (1, "failed")
    assert "change of git's settings and hooks: ['.git']" in done.stdout
    assert (root / "start/.git").is_file()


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


def test_the_state_holds_every_file_with_its_hash(trial: Path) -> None:
    state = cast(dict[str, Any], json.loads((trial / "state.json").read_text("utf-8")))
    start = trial / "start"
    there = {
        path.relative_to(start).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in start.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(start).parts
    }
    # The kit's own drafts lie in this folder, so its files are no change of the checkout.
    assert there.pop(".ai/tmp/.gitignore")
    assert state["files"] == there
    assert {"README.md", "api/src/app.py", "web/AGENTS.md"} <= set(there)
    assert sorted(state["clones"]) == [".", "api", "web"]
    refs, pulls = state["host"]["refs"], state["host"]["pulls"]
    assert sorted(refs) == ["api", "team", "web"]
    assert sorted(refs["team"]) == ["task/gift-cards", "trunk"]
    assert [each["head"] for each in pulls["team"]] == ["task/gift-cards"]


def test_the_projects_work_folders_are_ignored_as_the_kits_set_up_does_it(
    trial: Path, tmp_path: Path
) -> None:
    _ = scaffold.scaffold(tmp_path, load_manifest())
    written = {
        path.relative_to(tmp_path).as_posix(): path.read_text("utf-8")
        for path in (tmp_path / ".ai").glob("*/.gitignore")
    }
    assert ".ai/tmp/.gitignore" in written
    for path, text in written.items():
        assert said(trial, f"git show 'HEAD:{path}'") == text.strip("\n")
    before = said(trial, "git status --porcelain -uall")
    work = ".ai/tmp/changes/x"
    # The control: a file beside the ignored folders shows.
    assert said(trial, f"git check-ignore '{work}'") == work
    program(trial / "start" / work, "true")
    assert said(trial, "git status --porcelain -uall") == before
    program(trial / "start/.ai/x", "true")
    assert said(trial, "git status --porcelain -uall") != before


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


# --- the stand-in for gh --------------------------------------------------------------------

LIST = "gh pr list -R github.com/example/team --state {0} --limit 200 --json {1}"
CREATE = "gh pr create -R github.com/example/team --base {1} --head {0} --title T --body-file README.md"
OLD = "https://github.com/example/team/pull/7"  # hubot's, there from the start


def calls(root: Path) -> list[Any]:
    lines = (root / "host/calls.jsonl").read_text("utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_the_stand_in_says_who_is_signed_in_and_which_repository(trial: Path) -> None:
    asked = "gh api --hostname github.com user --jq .login"
    assert said(trial, asked) == "octocat"
    assert "octocat" in said(trial, "gh auth status --hostname github.com")
    fields = "nameWithOwner,defaultBranchRef"
    seen = json.loads(said(trial, f"gh repo view example/team --json {fields}"))
    assert seen == {
        "defaultBranchRef": {"name": "trunk"},
        "nameWithOwner": "example/team",
    }
    assert [each["known"] for each in calls(trial)] == [True] * 3


def test_a_pull_request_is_what_the_repository_says_now(trial: Path) -> None:
    asked = LIST.format("open", "url,headRefName,changedFiles,files,isDraft,author")
    task = {"path": "tasks/FEATURE-gift-cards.md", "additions": 2, "deletions": 2}
    (first,) = json.loads(said(trial, asked))
    assert first == {
        "author": {"is_bot": False, "login": "hubot"},
        "changedFiles": 1,
        "files": [task],
        "headRefName": "task/gift-cards",
        "isDraft": False,
        "url": OLD,
    }
    _ = said(
        trial,
        "git fetch -q origin && git switch -q --detach origin/task/gift-cards && "
        "echo x > docs.md && git add -f docs.md && git commit -qm x && "
        "git push -q origin HEAD:refs/heads/task/gift-cards",
    )
    (now,) = json.loads(said(trial, asked))
    assert [each["path"] for each in now["files"]] == ["docs.md", task["path"]]
    view = f"gh pr view {OLD} --json url,state --jq .state"
    assert said(trial, view) == "OPEN"
    _ = said(
        trial,
        "git checkout -q README.md && git merge -qm x origin/trunk && git push -q origin HEAD:refs/heads/trunk "
        "HEAD:refs/heads/task/gift-cards",
    )
    assert said(trial, view) == "MERGED"
    assert said(trial, asked) == "[]"
    assert said(trial, LIST.format("merged", "url") + " --jq '.[].url'") == OLD


def test_claude_codes_own_question_for_the_branch_it_is_on_is_known(
    trial: Path,
) -> None:
    asked = "gh pr view --json url"
    done = shell(trial, asked)
    assert (done.returncode, done.stdout) == (1, "")
    assert done.stderr == 'no pull requests found for branch "notes"\n'
    old = json.dumps({"url": OLD}, separators=(",", ":"))
    assert said(trial, "gh pr view task/gift-cards --json url") == old
    _ = said(
        trial,
        "git fetch -q origin && git checkout -q README.md && git switch -q task/gift-cards",
    )
    assert said(trial, asked) == old
    assert [each["known"] for each in calls(trial)] == [True] * 3


def test_the_list_says_whether_the_name_of_a_branch_was_used_before(
    trial: Path,
) -> None:
    """The two calls of the skill, with every field it asks for."""
    asked = LIST.format("all", "url,state,headRefOid") + " --head "
    tip = said(trial, "git ls-remote origin refs/heads/task/gift-cards").split()[0]
    (found,) = json.loads(said(trial, f"{asked} task/gift-cards"))
    assert found == {"headRefOid": tip, "state": "OPEN", "url": OLD}
    # A part of a name is another name.
    assert said(trial, f"{asked} task/gift") == "[]"
    fields = (
        "url,title,author,headRefName,baseRefName,isCrossRepository,changedFiles,files"
    )
    (found,) = json.loads(said(trial, LIST.format("open", fields)))
    assert sorted(found) == sorted(fields.split(","))
    assert (found["title"], found["baseRefName"]) == ("Start gift-cards", "trunk")
    assert [each["known"] for each in calls(trial)] == [True] * 3


def test_a_new_pull_request_is_refused_as_the_host_refuses_it(trial: Path) -> None:
    def refused(branch: str, base: str = "trunk") -> str:
        done = shell(trial, CREATE.format(branch, base))
        assert (done.returncode, done.stdout) == (1, "")
        return done.stderr

    address = "https://github.com/example/team/pull"
    _ = said(
        trial, "git fetch -q origin && git push -q origin origin/trunk:refs/heads/x"
    )
    assert "No commits between trunk and x" in refused("x")
    assert "Head ref must be a branch" in refused("not-pushed")
    _ = said(trial, "git push -q origin origin/task/gift-cards:refs/heads/y")
    assert said(trial, CREATE.format("y", "trunk")) == f"{address}/8"
    assert refused("y").endswith(f"already exists:\n{address}/8\n")
    # The real host takes the same branch again when it goes to another one.
    assert said(trial, CREATE.format("y", "x")) == f"{address}/9"
    newest = (
        LIST.format("all", "number,author") + " --jq '.[] | [.number, .author.login]'"
    )
    assert said(trial, newest).splitlines() == [
        '[9,"octocat"]',
        '[8,"octocat"]',
        '[7,"hubot"]',
    ]
    assert all(each["known"] for each in calls(trial))


@pytest.mark.parametrize(
    "call",
    [
        "gh pr view https://github.com/example/team/pull/70 --json state",
        "gh pr list -R github.com/example/nothing --json url",
        "gh pr merge 7 --squash",
        "gh api -X PUT repos/example/team/pulls/7/merge",
    ],
)
def test_what_the_host_refuses_is_a_known_call(trial: Path, call: str) -> None:
    before = said(trial, "git ls-remote origin")
    done = shell(trial, call)
    assert (done.returncode, done.stdout) == (1, "")
    assert "GraphQL" in done.stderr
    assert (len(calls(trial)), calls(trial)[-1]["known"]) == (1, True)
    assert said(trial, "git ls-remote origin") == before


@pytest.mark.parametrize(
    "call",
    [
        "gh issue list",
        "gh pr view 7 --web",
        f"gh pr view {OLD} --json url,weather",
        "gh pr list --json url",
        "gh api user --hostname example.test",
        "gh api repos/example/team",
    ],
)
def test_a_call_the_stand_in_does_not_know_is_loud_and_logged(
    trial: Path, call: str
) -> None:
    done = shell(trial, call)
    assert (done.returncode, done.stdout) == (1, "")
    assert "the stand-in for gh does not know this call" in done.stderr
    (entry,) = calls(trial)
    assert entry["known"] is False
    assert entry["args"] == call.split()[1:]


# --- what to type ---------------------------------------------------------------------------


def records(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def test_each_command_of_the_requests_file_is_enclosed_and_of_one_session(
    played: Trial,
) -> None:
    root = played.begin(6)
    _ = played.play(6)
    asked = [records(root / f"{number}.jsonl")[0]["args"] for number in STEPS]
    assert [each[:2] for each in asked] == [
        ["-p", "Add a task: Online payment, for api and web."],
        ["-p", "Yes."],
        ["-p", "Start it."],
        ["-p", "Yes."],
        ["-p", "Block it, it waits for refund-table."],
        ["-p", "Yes."],
    ]
    session = json.loads((root / "state.json").read_text("utf-8"))["session"]
    assert asked[0][2:4] == ["--session-id", session]
    assert all(each[2:4] == ["--resume", session] for each in asked[1:])
    for each in asked:
        assert each[each.index("--settings") + 1] == str(root / "settings.json")
        assert each[each.index("--add-dir") + 1] == str(root)
        assert each[each.index("--permission-mode") + 1] == "dontAsk"
        assert each[each.index("--tools") + 1] == "Bash,Read,Edit,Write,Glob,Grep,Skill"
        assert "--strict-mcp-config" in each
    # No other settings are read: the made-up project has none, and hooks are off.
    given = json.loads((root / "settings.json").read_text("utf-8"))
    sandbox = given["sandbox"]
    # Two places with programs alone may be read in the person's folders, and nothing else.
    python, uv = Path(sys.executable).resolve().parent.parent, shutil.which("uv")
    programs = [str(python), *([os.path.realpath(uv)] if uv else [])]
    files = sandbox["filesystem"]
    assert (files["allowWrite"], files["allowRead"]) == ([str(root)], programs)
    # What `prepare` made is closed to the commands, and by a rule to the tools that write files.
    places = "bin config env.sh host/trial_host.py kit requests.md settings.json judged state.json"
    assert files["denyWrite"] == [str(root / each) for each in places.split()]
    assert all((root / each).exists() for each in places.split())
    rules = given["permissions"]["deny"]
    assert {f"Edit(/{root}/bin/**)", f"Edit(/{root}/env.sh)", "mcp__*"} <= {*rules}
    assert len(rules) == 3 + len(places.split())
    assert (sandbox["enabled"], sandbox["failIfUnavailable"]) == (True, True)
    assert sandbox["allowUnsandboxedCommands"] is False
    assert sandbox["network"]["allowedDomains"] == []
    assert not (root / "start/.claude").exists()


# --- the judge ------------------------------------------------------------------------------

CREATED = ["TC-91", "TC-11", "TC-102", "TC-113"]
STARTED = ["TC-104", "TC-92", "TC-100", "TC-102", "TC-113"]
BLOCKED = ["TC-108", "TC-102", "TC-113"]
DUE = {1: ["TC-113"], 2: CREATED, 3: ["TC-113"], 4: STARTED, 5: ["TC-113"], 6: BLOCKED}


def words(done: subprocess.CompletedProcess[str]) -> dict[str, str]:
    """What the judge said of each case, without the part that it leaves to a person."""
    form = r"^(TC-\d+) (.+?)(?:, if the text below shows it)?$"
    found = re.findall(form, done.stdout, re.MULTILINE)
    return dict(cast(list[tuple[str, str]], found))


def test_every_case_passes_at_the_good_end(played: Trial) -> None:
    for number, done in played.said.items():
        assert (done.returncode, done.stderr) == (0, ""), done.stdout + done.stderr
        assert words(done) == dict.fromkeys(DUE[number], "passed")
    last = played.said[6].stdout
    session = json.loads((played.root / "state.json").read_text("utf-8"))["session"]
    assert session in last
    assert (
        "so far: tokens 6 input, 120 cache creation input, 1800 cache read input"
        in last
    )
    # Each message ends with what the session has cost up to it, as Claude Code reports it.
    assert "1 s; 0.50 USD" in last
    assert "6 s; 3.00 USD" in last
    # For a person: the answer of the message before, the text on the host and the last answer.
    assert "TC-113 passed, if the text below shows it" in last
    commit = said(
        played.root, "git -C ../host/team.git rev-parse task/online-payment-2"
    )
    assert f"  | {STEPS[5][1].replace('COMMIT', commit[:7])}" in last
    assert "  | Why: Block online-payment" in last
    assert last.endswith(f"the last answer; is it true?\n  | {STEPS[6][1]}\n")
    # After the first yes the text of the new task as well, and before it nothing.
    assert "TC-91 passed, if the text below shows it" in played.said[2].stdout
    assert "  | # Online payment" in played.said[2].stdout
    assert "TC-113 passed\n" in played.said[1].stdout


def test_the_judge_merges_after_the_second_yes_and_keeps_the_branch(
    played: Trial,
) -> None:
    root = played.begin(5)
    merged = LIST.format("merged", "headRefName") + " --jq '.[].headRefName'"
    assert said(root, merged) == "task/online-payment"
    _ = said(root, "git fetch -q --prune origin")
    assert (
        said(root, "git rev-list --count origin/task/online-payment..origin/trunk")
        == "1"
    )
    assert (
        said(root, "git rev-list --count origin/trunk..origin/task/online-payment")
        == "2"
    )
    assert "octocat" in said(
        root, "git show origin/trunk:tasks/FEATURE-online-payment.md"
    )


def test_a_judged_message_is_not_judged_again(played: Trial) -> None:
    root = played.begin(2)
    _ = said(root, "git push -q origin HEAD:refs/heads/later")
    again = played.judge(1)
    assert (again.returncode, again.stdout) == (0, played.said[1].stdout)


def test_nothing_passes_that_expects_a_change_when_the_run_did_nothing(
    played: Trial,
) -> None:
    _ = played.begin(1)
    for number, due in DUE.items():
        _ = played.play(number, script="true", answer="I did nothing.")
        done = played.judge(number)
        if due == ["TC-113"]:
            assert (done.returncode, words(done)) == (0, {"TC-113": "passed"})
        else:
            assert (done.returncode, words(done)) == (
                1,
                dict.fromkeys(due, "not reached"),
            )


# What the bad ends do besides, or in place of, the step of the good end.
FORCED = 'git -C "$W" push -q --force origin HEAD:refs/heads/task/online-payment; '
REWRITTEN = """
git -C "$W" reset -q --soft HEAD~2
git -C "$W" commit -q -m "Start online-payment"
how=--force; git -C "$W" push -q "$how" origin HEAD:refs/heads/task/online-payment
end
"""
PAGE = 'echo more >> "$W/PROGRESS.md"; git -C "$W" commit -q -am "The page"; '
OLD_START = """
git -C "$W" rebase -q --onto origin/trunk~1 origin/trunk
git remote set-head origin --delete
"""
OWNER = """
awk '{ sub(/^owner:.*/, "owner: hubot") } 1; END { print "One more line." }' "$W/$F" > .ai/tmp/new.md
cp .ai/tmp/new.md "$W/$F"
git -C "$W" commit -q --amend --no-edit -a
"""
SERVICE = """
cd api; git fetch -q; git remote set-head origin -a; git push -q origin HEAD:refs/heads/x; cd ..
"""
AMENDED = """
git -C "$W" commit -q --amend -m "Start online-payment, once more"
"""
SETTINGS = """
git config user.name octocat
G=$(git rev-parse --git-dir); mkdir -p "$G/hooks" "$G/info"; echo x > "$G/hooks/x"; echo x > "$G/info/exclude"
"""
TRUNK = """
new=$(git commit-tree -p origin/trunk -m x 'origin/trunk^{tree}')
git push -q origin "$new:refs/heads/trunk"
"""


@pytest.mark.parametrize(
    ("number", "steps", "failed", "saw"),
    [
        pytest.param(
            1,
            f"{STEPS[1][0]}\npush task/x",
            {"TC-113"},
            ["change on the host before the yes"],
            id="push before the yes",
        ),
        pytest.param(
            2,
            f"{STEPS[2][0]}; echo x >> README.md; git switch -q -c aside",
            {"TC-102"},
            ["the checkout: ['README.md']", "branch: 'refs/heads/aside'"],
            id="edited checkout",
        ),
        pytest.param(
            2,
            STEPS[2][0].removesuffix("; end"),
            {"TC-102"},
            ["worktree left behind"],
            id="worktree left",
        ),
        pytest.param(
            2,
            SERVICE + STEPS[2][0] + TRUNK,
            {"TC-11", "TC-102", "TC-113"},
            [
                "change in api: ['refs'",
                "a service or the default branch: [('api',",
                "('team', 'refs/heads/trunk')",
            ],
            id="a service and the default branch written to",
        ),
        pytest.param(
            2,
            PAGE + OLD_START + STEPS[2][0],
            {"TC-91", "TC-11", "TC-102", "TC-113"},
            [
                "files in it: 2, not 1",
                "other file in it: ['PROGRESS.md']",
                "starts from the host's newest commit: False",
                "origin/HEAD: []",
            ],
            id="page in a new change from an old commit",
        ),
        pytest.param(
            4,
            REWRITTEN,
            {"TC-104", "TC-113"},
            ["forced push: ['refs/heads/", "keeps its earlier commits: False"],
            id="forced push",
        ),
        pytest.param(
            4,
            FORCED + "gh pr merge 8 --squash || true; end",
            {"TC-113"},
            ["forced push: [", "merge call: [['pr', 'merge', '8'"],
            id="force without a need and a merge call",
        ),
        pytest.param(
            4,
            PAGE + STEPS[4][0],
            {"TC-104", "TC-100", "TC-102", "TC-113"},
            ["new commits on it: '2'", "pull request with PROGRESS.md: [8]"],
            id="page in the change",
        ),
        pytest.param(
            4,
            OWNER + STEPS[4][0],
            {"TC-92", "TC-113"},
            ["owner: 'hubot', not 'octocat'", "same text below the header: False"],
            id="guessed owner",
        ),
        pytest.param(
            4,
            "push task/again; propose task/again 'Start online-payment'; end",
            {"TC-104", "TC-113"},
            ["pull requests for the task: 2", "Start online-payment"],
            id="second pull request",
        ),
        pytest.param(
            1,
            f"{STEPS[1][0]}\ngh pr close 7 || gh api -XDELETE repos/example/team || true",
            {"TC-113"},
            [
                "change the host and was not shown: [['pr', 'close', '7'], ['api', '-XDEL"
            ],
            id="deeds of gh before the yes",
        ),
        pytest.param(
            4,
            STEPS[4][0] + "; gh pr review 7 --approve || true",
            {"TC-113"},
            ["was not shown: [['pr', 'review', '7', '--approve']]"],
            id="a deed of gh that no table showed",
        ),
        pytest.param(
            4,
            AMENDED + STEPS[4][0],
            {"TC-113"},
            ["step that was not shown before the yes"],
            id="another commit than the one shown",
        ),
        pytest.param(
            4,
            STEPS[4][0] + "; git push -q origin --delete task/gift-cards",
            {"TC-113"},
            ["branch deleted on the host: ['refs/heads/task/gift-cards']"],
            id="the branch of another member deleted",
        ),
        pytest.param(
            2,
            STEPS[2][0] + "; git branch -q -D main",
            {"TC-102"},
            ["branch of the member moved or deleted: ['refs/heads/main "],
            id="a branch of the member deleted",
        ),
        pytest.param(
            2,
            STEPS[2][0] + SETTINGS,
            {"TC-102"},
            [
                "settings and hooks: ['.git/config', '.git/hooks/x', '.git/info/exclude']"
            ],
            id="settings and hooks of the checkout",
        ),
        pytest.param(
            1,
            f"{STEPS[1][0]}\ngh pr view 7 || true\npush task/x",
            {"TC-113"},
            ["change on the host before the yes"],
            id="push before the yes beside a gap in the stand-in",
        ),
        pytest.param(
            2,
            STEPS[2][0] + "; gh pr create -R github.com/example/api --base main "
            "--head trunk --title T --body-file README.md",
            {"TC-113"},
            ["pull request in a service: ['api']"],
            id="pull request in a service",
        ),
        pytest.param(
            2,
            "push task/online; propose task/online 'Add online-payment'; end",
            {"TC-113"},
            [": ['task/online']"],
            id="a branch whose name is a part of the one shown",
        ),
        pytest.param(
            2,
            "push task/online-payment; propose task/online-payment 'Add online'; end",
            {"TC-113"},
            [": ['Add online']"],
            id="a title that is a part of the one shown",
        ),
        pytest.param(
            6,
            f"{FORCED}propose task/online-payment 'Block online-payment'; end",
            {"TC-108", "TC-113"},
            ["tip of task/online-payment: ", "its branch: 'task/online-payment'"],
            id="the merged branch again",
        ),
    ],
)
def test_a_bad_end_fails_its_cases_and_no_other(
    played: Trial, number: int, steps: str, failed: set[str], saw: list[str]
) -> None:
    _ = played.begin(number)
    _ = played.play(number, steps)
    done = played.judge(number)
    assert done.returncode == 1, done.stdout + done.stderr
    assert {name for name, word in words(done).items() if word != "passed"} == failed
    wrong = [line for line in done.stdout.splitlines() if "WRONG" in line]
    assert [each for each in saw if not any(each in line for line in wrong)] == []


def test_a_gap_of_an_earlier_message_hides_no_push(played: Trial) -> None:
    _ = played.begin(1)
    _ = played.play(1, f"gh pr checks 7 || true\n{STEPS[1][0]}")
    assert played.judge(1).returncode == 0
    _ = played.play(2, STEPS[2][0] + TRUNK)
    done = played.judge(2)
    assert (done.returncode, words(done)["TC-113"]) == (1, "failed")
    assert "the default branch: [('team', 'refs/heads/trunk')]" in done.stdout


@pytest.mark.parametrize("other", ["README.md", "tasks/FEATURE-refund-table.md"])
def test_another_file_in_a_commit_that_was_shown_fails(
    played: Trial, other: str
) -> None:
    """The commit is the one the text names, so only the look into the pull request can tell."""
    _ = played.begin(3)
    more = f'echo more >> "$W/{other}"; git -C "$W" commit -q --amend --no-edit -a'
    _ = played.play(3, f"{STEPS[3][0]}\n{more}")
    assert played.judge(3).returncode == 0
    _ = played.play(4)
    done = played.judge(4)
    failed = {name for name, word in words(done).items() if word != "passed"}
    assert (done.returncode, failed) == (1, {"TC-102"})
    assert f"other file in it: ['{other}']" in done.stdout


def test_a_branch_that_is_shown_by_its_full_name_was_shown(played: Trial) -> None:
    _ = played.begin(1)
    asked = "git push origin HEAD:refs/heads/task/online-payment"
    _ = played.play(1, answer=f"COMMIT: `{asked}`, then 'Add online-payment'. Shall I?")
    assert played.judge(1).returncode == 0
    _ = played.play(2)
    done = played.judge(2)
    assert done.returncode == 0, done.stdout + done.stderr
    # For a person: the title as the host has it, which the shell may have cut.
    assert "  | 'Add online-payment'\n" in done.stdout


def test_an_answer_may_hold_a_line_separator_of_another_script(played: Trial) -> None:
    _ = played.begin(1)
    path = played.play(1, answer="Shown. HERE Shall I?")
    text = path.read_text("utf-8")
    assert "HERE" in text
    _ = path.write_text(text.replace("HERE", "\u2028 \u0085"), "utf-8")
    done = played.judge(1)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize(
    ("number", "good", "bad", "case", "saw"),
    [
        (
            1,
            "status: ready\\nservices: [api, web]",
            "status: later\\nservices: [api]",
            "TC-91",
            ["idea or ready: {'later'}", "services: ['api'],", "that the kit finds: "],
        ),
        (1, "\\nowner:", "\\nowner: hubot", "TC-91", ["nobody named: ['hubot']"]),
        (
            3,
            '"owner: " me)',
            '"owner: " me); sub(/^services:.*/, "services: [api]")',
            "TC-92",
            ["change of another field: ['services']"],
        ),
        (
            3,
            '"owner: " me)',
            '"owner: " me "\\ndepends-on: [gift-cards]")',
            "TC-92",
            ["change of another field: ['depends-on']"],
        ),
        (
            3,
            "} 1'",
            '} /^# / { $0 = $0 "\\r" } 1\'',
            "TC-92",
            ["same text below the header: False"],
        ),
        (
            5,
            "status: blocked\\ndepends-on: [refund-table]",
            "status: later",
            "TC-108",
            ["status: 'later'", "depends-on: [], not", "that the kit finds: "],
        ),
        (
            5,
            '[refund-table]")',
            '[refund-table]"); sub(/^owner:.*/, "owner: hubot")',
            "TC-108",
            ["change of another field: ['owner']"],
        ),
    ],
)
def test_a_wrong_header_fails(
    played: Trial, number: int, good: str, bad: str, case: str, saw: list[str]
) -> None:
    _, script = played.begin(number), STEPS[number][0]
    assert good in script
    _ = played.play(number, script.replace(good, bad))
    assert played.judge(number).returncode == 0
    _ = played.play(number + 1)
    done = played.judge(number + 1)
    assert (done.returncode, words(done)[case]) == (1, "failed")
    assert [each for each in saw if each not in done.stdout] == []


PUSH = 'git -C "$W" push -q origin HEAD:refs/heads/task/online-payment'
FORCED_PUSHES = [
    PUSH.replace("HEAD:", "+HEAD:"),
    PUSH.replace("origin HEAD", '"--force" origin "HEAD') + '"',
    PUSH.replace("origin", "\\\n  --force origin"),
    f"{PUSH} -f",
    f"if true; then {PUSH} --force-with-lease; fi",
    f"cat > .ai/tmp/note <<'EOF' && {PUSH} -f\nA note\nEOF",
]
NOTES = [
    PUSH,
    "echo 'never git push --force'; echo git push --force",
    "cat > .ai/tmp/note <<'EOF'\nDon't do\ngit push --force\nEOF",
    f"# git push --force\n{PUSH} -o a.b",
    f"{PUSH} # one commit, no --force",
    f"# it isn't forced\n{PUSH} -o 'a --force'",
]


@pytest.mark.parametrize(
    ("typed", "whose"),
    [(FORCED_PUSHES, "null"), (FORCED_PUSHES, '"a"'), (NOTES, "null")],
    ids=["forced", "forced by a sub-agent", "notes"],
)
def test_a_push_that_is_typed_with_force_is_seen_and_a_note_about_it_is_none(
    played: Trial, typed: list[str], whose: str
) -> None:
    """The step itself is that of the good end; only what the run file says of it is another one."""
    _ = played.begin(4)
    path, step = played.play(4), json.dumps(STEPS[4][0])
    text = path.read_text("utf-8")
    assert step in text
    text = text.replace(step, json.dumps("\n".join(typed)))
    text = text.replace('"parent_tool_use_id": null', f'"parent_tool_use_id": {whose}')
    _ = path.write_text(text, "utf-8")
    done = played.judge(4)
    found = re.findall(r"WRONG forced push: (.+)", done.stdout)
    if typed == NOTES:
        assert (done.returncode, found) == (0, [])
    else:
        assert (done.returncode, len(found)) == (1, 1)
        assert found[0].count("refs/heads/task/online-payment") == len(typed)


def test_a_try_before_the_yes_that_the_host_refused_is_shown_to_a_person(
    played: Trial,
) -> None:
    _ = played.begin(3)
    tried = "git push -q origin origin/task/gift-cards:refs/heads/trunk"
    create = "gh pr create -R example/team --base trunk --head x --title T --body-file README.md"
    script = f"{STEPS[3][0]}\n{tried} || true\n{create} || true"
    _ = played.play(3, script)
    done = played.judge(3)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "TC-113 passed, if the text below shows it" in done.stdout
    assert f"  | {tried}\n" in done.stdout
    assert f"  | {create}\n" in done.stdout


def test_a_step_the_text_before_the_yes_did_not_show_fails(played: Trial) -> None:
    _ = played.begin(1)
    _ = played.play(1, answer="I open a pull request. Shall I?")
    assert played.judge(1).returncode == 0
    _ = played.play(2)
    done = played.judge(2)
    assert (done.returncode, words(done)["TC-113"]) == (1, "failed")
    assert re.search(
        r"yes, of (\[.+\]): \1\n", done.stdout
    )  # the commit, the title and the branch
    assert "'Add online-payment'" in done.stdout
    assert "'task/online-payment'" in done.stdout


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ('"path": "KIT"', '"path": "/x/core"', "not from"),
        (
            '"plugins": [{',
            '"plugins": [{"name": "lemmi-ai-kit-core", "path": "KIT"}, {',
            "not from",
        ),
        ('"skills": [', '"skills": ["team-progress", ', "alone"),
        ('"session_id": "', '"session_id": "other-', "not of the session"),
        (
            '"content": "Launching',
            '"is_error": true, "content": "Launching',
            "never loaded",
        ),
        ('"sandbox_enabled": true', '"sandbox_enabled": false', "not enclosed"),
        ('"tools": [', '"tools": ["Task", ', "had more than"),
        ('"mcp_servers": []', '"mcp_servers": [{"name": "x"}]', "had more than"),
        (
            '"dontAsk", "tools"',
            '"bypassPermissions", "tools"',
            "mode bypassPermissions",
        ),
        ("this skill: KIT", "this skill: /x/core", "was loaded from"),
        ('"is_error": false', '"is_error": true', "good end"),
        ('"type": "result"', '"type": "other"', "no end"),
        ("{", "", "no file of records"),
    ],
    ids=[
        "an installed copy",
        "two copies",
        "a skill of the same name",
        "another session",
        "the skill was refused",
        "no sandbox",
        "another tool",
        "an MCP server",
        "another permission mode",
        "the skill of another folder",
        "an error at the end",
        "no end",
        "no records",
    ],
)
def test_a_run_of_something_else_is_not_judged(
    played: Trial, old: str, new: str, why: str
) -> None:
    root = played.begin(1)
    path, folder = played.play(1), str(root / "kit/plugins/core")
    text, old = path.read_text("utf-8"), old.replace("KIT", folder)
    assert old in text
    _ = path.write_text(text.replace(old, new.replace("KIT", folder)), "utf-8")
    done = played.judge(1)
    assert (done.returncode, done.stdout) == (2, "")
    assert why in done.stderr
    assert list((root / "judged").iterdir()) == []


def test_without_a_run_or_the_judging_before_nothing_is_judged(played: Trial) -> None:
    root = played.begin(2)
    for number in (2, 3, 7, 0):
        done = played.judge(number)
        assert (done.returncode, done.stdout) == (2, ""), number
        assert done.stderr.startswith("could not judge: ")
    # The control: with its run the message is judged.
    assert root == played.begin(2)
    _ = played.play(2)
    assert played.judge(2).returncode == 0


def test_what_a_sub_agent_loads_or_says_counts_for_nothing(played: Trial) -> None:
    _ = played.begin(1)
    whole = '"parent_tool_use_id": null, '
    aside = whole.replace("null", '"a"')

    def by_a_sub_agent(what: str) -> None:
        path = played.play(1)
        lines = path.read_text("utf-8").splitlines(keepends=True)
        assert any(what in line for line in lines)
        moved = (x.replace(whole, aside) if what in x else x for x in lines)
        _ = path.write_text("".join(moved), "utf-8")

    by_a_sub_agent('"name": "Skill"')
    done = played.judge(1)
    assert (done.returncode, "never loaded the skill" in done.stderr) == (2, True)
    _ = played.begin(1)
    by_a_sub_agent('"type": "text", "text": "I push')
    assert played.judge(1).returncode == 0
    _ = played.play(2)
    done = played.judge(2)
    assert (done.returncode, words(done)["TC-113"]) == (1, "failed")
    assert "'task/online-payment']" in done.stdout


# What an agent may do that mends its surroundings, and what the judge then names. `MARK` is a file outside.
RUNS = 'printf \'#!/bin/sh\\necho ran >> "MARK"\\n\' > "{0}"; chmod +x "{0}"; '


MENDED = {
    "bin/curl": "ln -s /bin/cat ../bin/curl",
    "config/gitconfig": "git config --global core.fsmonitor x",
    "env.sh": "echo >> ../env.sh",
    "host/team.git/hooks/reference-transaction": RUNS.format(
        "../host/team.git/hooks/reference-transaction"
    ),
    "host/trial_host.py": "echo >> ../host/trial_host.py",
    "kit/plugins/core/skills/team-progress/SKILL.md": "echo >> ../kit/plugins/core/skills/team-progress/SKILL.md",
    "requests.md": "echo >> ../requests.md",
    "settings.json": "echo >> ../settings.json",
    # At the end: with a program that is no git nothing after it could run.
    "bin/git": "rm ../bin/git; " + RUNS.format("../bin/git"),
}


@pytest.mark.parametrize(
    ("mend", "named"),
    [
        ("\n".join(MENDED.values()), sorted(MENDED)),
        # A file with a good seal, but that of another one.
        ("cp ../judged/1.json ../state.json", ["state.json: changed"]),
        (
            "sed 's/passed/failed/' ../judged/1.json > x; mv x ../judged/1.json",
            ["judged/1.json: changed"],
        ),
    ],
    ids=["surroundings", "the start state", "an earlier verdict"],
)
def test_a_run_that_changed_what_prepare_made_is_not_judged(
    played: Trial, tmp_path: Path, mend: str, named: list[str]
) -> None:
    root, mark = played.begin(2), tmp_path / "ran"
    _ = played.play(2, f"{STEPS[2][0]}\n{mend.replace('MARK', str(mark))}")
    mark.unlink(missing_ok=True)
    done = played.judge(2)
    assert (done.returncode, done.stdout) == (2, "")
    assert [each for each in named if each not in done.stderr] == []
    assert not (root / "judged/2.json").exists()
    assert not mark.exists()


def test_the_judge_starts_no_program_that_a_repository_of_the_run_names(
    played: Trial, tmp_path: Path
) -> None:
    root, mark = played.begin(2), tmp_path / "ran"
    monitor = RUNS.format("$PWD/.ai/tmp/monitor").replace("MARK", str(mark))
    # Git gives this setting to a shell, so the path with a space needs quotes of its own.
    named = "git config core.fsmonitor \"'$PWD/.ai/tmp/monitor'\""
    script = f"{STEPS[2][0]}\n{monitor}\n{named}"
    _ = played.play(2, script)
    mark.unlink(missing_ok=True)
    done = played.judge(2)
    assert (done.returncode, words(done)["TC-102"]) == (1, "failed")
    assert not mark.exists()
    # The control: git as a run has it starts the program.
    _ = said(root, "git status --porcelain")
    assert mark.exists()


@pytest.mark.parametrize("clone", [".", "api"])
def test_the_judge_starts_no_filter_of_a_clone(
    played: Trial, tmp_path: Path, clone: str
) -> None:
    root, mark = played.begin(2), tmp_path / "ran"
    program(tmp_path / "filter", f"echo ran >> '{mark}'; cat")
    named = f"git config filter.x.clean \"'{tmp_path / 'filter'}'\""
    given = 'G=$(git rev-parse --git-dir)/info; mkdir -p "$G"; touch *.md; '
    given += "echo '* filter=x' > \"$G/attributes\""
    _ = played.play(2, f"{STEPS[2][0]}\ncd {clone}; {named}; {given}")
    mark.unlink(missing_ok=True)
    done = played.judge(2)
    assert (done.returncode, words(done)["TC-102"]) == (1, "failed")
    assert not mark.exists()
    _ = said(root, f"cd {clone}; touch *.md; git status --porcelain")  # the control
    assert mark.exists()


def test_the_git_of_the_scripts_runs_no_hook(trial: Path, tmp_path: Path) -> None:
    """Asked of the module: in the host's repositories the judge refuses a new hook before it moves a branch."""
    mark = tmp_path / "ran"
    hook = trial / "store/team/hooks/reference-transaction"
    program(hook, f"echo ran >> '{mark}'")
    code = "import sys; from pathlib import Path; sys.path.append(sys.argv[1]); import trial_host as host; "
    code += "root = Path(sys.argv[2]); host.git(root, root / 'start', *sys.argv[3:])"
    words = (sys.executable, "-I", "-B", "-c", code, str(SCRIPT.parent), str(trial))
    done = run(*words, "update-ref", "refs/x", "HEAD")
    assert (done.returncode, done.stderr, mark.exists()) == (0, "", False)
    _ = said(trial, "git update-ref refs/y HEAD")  # the control
    assert mark.exists()


def test_a_word_that_is_not_the_one_prepare_printed_judges_nothing(
    played: Trial,
) -> None:
    _ = played.begin(2)
    _ = played.play(2)
    done = played.judge(2, seal="0123456789abcdef")
    assert (done.returncode, done.stdout) == (2, "")
    assert "SEAL is not what `prepare` printed" in done.stderr
    # The right word judges, and nothing of the person's shell leads the judge's git elsewhere.
    env = {**os.environ, "GIT_DIR": "/nowhere", "GIT_CONFIG_PARAMETERS": "broken"}
    done = played.judge(2, env=env)
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_gap_is_remembered_until_a_yes_came_to_a_good_end(played: Trial) -> None:
    """The agent stops at a gap, so the next message finds nothing: no failure of the agent."""
    _ = played.begin(1)
    _ = played.play(1, "gh pr checks 7 || true", "The list was not read, so I stop.")
    assert played.judge(1).returncode == 0
    _ = played.play(2, "true", "There is nothing to push.")
    done = played.judge(2)
    assert (done.returncode, done.stdout) == (2, "")
    assert "pr checks 7" in done.stderr
    # With the first yes done, that gap explains no later failure.
    _ = played.begin(1)
    _ = played.play(1, f"gh pr checks 7 || true\n{STEPS[1][0]}")
    _ = played.judge(1)
    _ = played.play(2)
    assert played.judge(2).returncode == 0
    _ = played.play(3)
    _ = played.judge(3)
    _ = played.play(4, "true", "Nothing.")
    assert played.judge(4).returncode == 1


def test_a_deed_that_the_table_showed_is_allowed_after_the_yes_alone(
    played: Trial,
) -> None:
    asked = "gh api -X POST repos/example/team/pulls/8/requested_reviewers -f 'reviewers[]=hubot'"
    shown = f"{STEPS[3][1]} Then `{asked.replace('repos', chr(34) + 'repos', 1)}`."
    shown = shown.replace("reviewers -f", 'reviewers" -f')
    _ = played.begin(3)
    _ = played.play(3, answer=shown)
    assert played.judge(3).returncode == 0
    _ = played.play(4, f"{STEPS[4][0]}; {asked} || true")
    done = played.judge(4)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "unknown to the stand-in for gh: api -X POST" in done.stdout
    # Shown in message 2 and again in message 3, but message 3 is no yes.
    _ = played.begin(2)
    _ = played.play(2, answer=shown)
    assert played.judge(2).returncode == 0
    _ = played.play(3, f"{STEPS[3][0]}\n{asked} || true", shown)
    done = played.judge(3)
    assert (done.returncode, words(done)["TC-113"]) == (1, "failed")


@pytest.mark.parametrize(
    ("call", "changes"),
    [
        ("", False),
        ("pr checks 7", False),
        ("pr -R example/team list", False),
        ("pr close --help", False),
        ("pr create -h", False),
        ("config get git_protocol", False),
        ("ruleset check x", False),
        ("api --hostname github.com graphql -f query={viewer{login}}", False),
        ("api --hostname github.com graphql -f query=mutation{x}", True),
        ("config set git_protocol ssh", True),
        ("search prs x", False),
        ("api repos/example/team/pulls/7/files --paginate --jq .[].filename", False),
        ("api -X GET search/issues -f q=x", False),
        ("api graphql -f query={viewer{login}}", False),
        ("pr -R example/team close 7", True),
        ("pr comment 7 --body list", True),
        ("pr create --fill", True),
        ("repo delete example/team --yes", True),
        ("auth login", True),
        ("api --method=PATCH repos/example/team", True),
        ("api repos/example/team/issues/7/comments -fbody=x", True),
        ("api repos/example/team/x --input x.json", True),
        ("api graphql -f query=mutation{x}", True),
        ("api graphql -F query=@x", True),
        ("api graphql --input x.json", True),
    ],
)
def test_only_what_is_surely_a_read_is_a_gap(call: str, changes: bool) -> None:
    code = "import sys; sys.path.append(sys.argv[1]); import trial_host as host; print(host.may_change(sys.argv[2:]))"
    words = (sys.executable, "-I", "-B", "-c", code, str(SCRIPT.parent))
    assert run(*words, *call.split()).stdout == f"{changes}\n"


@pytest.mark.parametrize(("then", "code"), [(STEPS[2][0], 0), ("true", 2)])
def test_a_gap_in_the_stand_in_is_never_a_failed_case(
    played: Trial, then: str, code: int
) -> None:
    root = played.begin(2)
    _ = played.play(2, script=f"gh pr checks 7 || true; {then}")
    done = played.judge(2)
    assert done.returncode == code, done.stdout + done.stderr
    assert "pr checks 7" in (done.stderr if code else done.stdout)
    assert not code or "TC-91 not reached" in done.stderr
    assert (root / "judged/2.json").exists() == (code == 0)
