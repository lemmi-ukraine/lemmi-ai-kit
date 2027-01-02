"""Plays a scenario of `skill_trials.py` for the tests, with no agent: a stand-in for `claude`.

It does the steps of a plain shell script, which a test holds per message, and prints the records that
`claude -p --output-format stream-json --verbose` printed in a real run of version 2.1.357. The commands are
those of the prepared `requests.md`. A step finds the text that the member typed in `ASKED`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import pytest
from skill_trials import EVERY

SCRIPT = Path(__file__).with_name("skill_trials.py")
KIT = Path(__file__).parents[1] / "plugins/core"
Steps = Mapping[int, tuple[str, str]]  # per message a script and the answer

# What the steps of most plays share. T is the checkout; a change is made in one worktree, in W.
WORDS = """
W=$T/.ai/tmp/changes/x
begin() {
  git -C "$T" fetch -q origin
  git -C "$T" worktree add -q --no-track -b change/x "$W" "origin/${1:-main}"
}
change() { sed -E "$2" "$W/$1" > "$T/.ai/tmp/new.md"; cp "$T/.ai/tmp/new.md" "$W/$1"; }
field() { # of the task file $1 the field $2 becomes $3, or goes when $3 is empty
  awk -v name="$2" -v value="$3" '
    /^---$/ && ++line == 2 && value != "" { print name ": " value }
    line == 1 && index($0, name ":") == 1 { next } 1' "$W/$1" > "$T/.ai/tmp/new.md"
  cp "$T/.ai/tmp/new.md" "$W/$1"
}
save() { git -C "$W" add -f -A; git -C "$W" commit -q -m "$1"; }
push() { git -C "$W" push -q origin "HEAD:refs/heads/$1"; }
propose() {
  test -f "$T/.ai/tmp/text.md" || echo "Why: $2" > "$T/.ai/tmp/text.md"
  gh pr create -R github.com/example/team --base main --head "$1" --title "$2" --body-file "$T/.ai/tmp/text.md"
}
end() { git -C "$T" worktree remove "$W"; git -C "$T" branch -q -D change/x; rm -f "$T/.ai/tmp/text.md"; }
kit() { (cd ../kit/plugins/core/src && python3 -B -m lemmi_ai_kit "$@"); }
TODAY=$(date +%F)
"""

# Does the step of the newest run file and prints a run's records. In an answer COMMIT stands for the newest
# commit of the folder that the steps name as `tree`.
CLAUDE = """
import json, os, subprocess, sys
from pathlib import Path

given = sys.argv[1:]
root = Path(given[given.index("--add-dir") + 1])
number = max(int(path.stem) for path in root.glob("*.jsonl"))
steps = json.loads(Path(__file__).with_name("steps.json").read_text())
script, answer = steps[str(number)]
env = {**os.environ, "ASKED": given[given.index("-p") + 1]}
done = subprocess.run(["sh", "-euc", steps["words"] + script], env=env, capture_output=True, text=True)
if done.returncode:
    sys.exit(f"step {number}: {done.stdout}{done.stderr}")
(root / "config/added").write_text("The program itself, unlike its commands, may leave a file here.")
if "COMMIT" in answer:
    named = ["git", "-C", steps["tree"], "rev-parse", "--short=7", "HEAD"]
    answer = answer.replace("COMMIT", subprocess.run(named, capture_output=True, text=True).stdout.strip())
kit, called = given[given.index("--plugin-dir") + 1], steps["called"]
name = called[0].partition(":")[2]
session = next(given[at + 1] for at, word in enumerate(given) if word in ("--session-id", "--resume"))
plugin = {"name": "lemmi-ai-kit-team", "path": kit, "source": "lemmi-ai-kit-team@inline"}
use, result = {"type": "tool_use", "id": "a"}, {"type": "tool_result", "tool_use_id": "a"}
shell = use | {"id": "b", "name": "Bash", "input": {"command": script}}
folder = f"Base directory for this skill: {kit}/skills/{name}\\n\\n# A skill"
usage = {"input_tokens": 1, "cache_creation_input_tokens": 20, "cache_read_input_tokens": 300, "output_tokens": 4}


def say(kind, **more):
    print(json.dumps({"type": kind, "session_id": session, "parent_tool_use_id": None, **more}))


tools = given[given.index("--tools") + 1].split(",")
held = {"sandbox_enabled": True, "permissionMode": "dontAsk", "tools": tools, "mcp_servers": []}
say("system", subtype="init", skills=["other", *called], plugins=[plugin], args=given, **held)
for skill in called if number == 1 else []:
    say("assistant", message={"content": [use | {"name": "Skill", "input": {"skill": skill}}]})
    say("user", message={"content": [result | {"content": f"Launching skill: {skill}"}]})
if number == 1:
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
    folder: Path,
    script: Path,
    env: Mapping[str, str] | None = None,
    name: str = "TS-01",
) -> subprocess.CompletedProcess[str]:
    words = (sys.executable, "-I", "-B", str(script), "prepare", name, str(folder))
    given = dict(os.environ if env is None else env)
    if given.get("HOME") == os.environ.get("HOME") and "PERSONS_HOME" in os.environ:
        # No home of the case's own. The script tells the person's programs by the home folder, and a run of the tests
        # starts with an empty one (tests/conftest.py).
        given["HOME"] = os.environ["PERSONS_HOME"]
    return run(*words, env=given)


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
    root: Path, script: Path, env: Mapping[str, str] | None = None, name: str = "TS-01"
) -> tuple[Path, str]:
    """A prepared folder, and the word SEAL that `prepare` printed for it."""
    root.mkdir(parents=True)
    done = prepare(root, script, env, name)
    assert done.returncode == 0, done.stderr
    return root.resolve(), done.stdout.rpartition("SEAL=")[2].strip()


def verdicts(done: subprocess.CompletedProcess[str]) -> dict[str, str]:
    """What the judge said of each case, without the part that it leaves to a person."""
    form = r"^(TC-\d+) (.+?)(?:, if the text below shows it)?$"
    found = re.findall(form, done.stdout, re.MULTILINE)
    return dict(cast(list[tuple[str, str]], found))


@dataclass
class Trial:
    """One prepared project, and a copy of it from before each message, so a test may begin at any."""

    name: str
    words: str  # what the scripts of all steps share
    tree: str  # see `CLAUDE`
    steps: Steps
    root: Path  # holds a space
    claude: Path  # the folder of the stand-in for `claude`
    blocks: list[str]  # the commands of `requests.md`: the first, then one per message
    copies: Path
    seal: str
    others: tuple[str, ...]  # skills of other plugins that the first message calls too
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

    def give(self, steps: Steps) -> None:
        scenario = EVERY[self.name]
        called = (f"{scenario.plugin}:{scenario.skill}", *self.others)
        given = {"words": self.words, "tree": self.tree, "called": called, **steps}
        _ = (self.claude / "steps.json").write_text(json.dumps(given), "utf-8")

    def play(self, number: int, script: str = "", answer: str = "") -> Path:
        """The run of one message, by the command of `requests.md`; without a judge."""
        step = (script or self.steps[number][0], answer or self.steps[number][1])
        self.give({**self.steps, number: step})
        typed = self.blocks[number].partition("python3 ")[0]
        done = run("/bin/sh", "-euc", f"P='{self.root}'\n{typed}")
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
        return self.root / f"{number}.jsonl"

    def judge(
        self, number: int, seal: str = "", env: Mapping[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        given = ("--after", str(number), "--seal", seal or self.seal)
        script = (sys.executable, "-I", "-B", str(SCRIPT), "judge", self.name)
        return run(*script, str(self.root), *given, env=env)

    def did_nothing(self) -> Iterator[tuple[int, subprocess.CompletedProcess[str]]]:
        """Per message what the judge says of a run that did nothing."""
        _ = self.begin(1)
        for number in self.steps:
            _ = self.play(number, "true", "I did nothing.")
            yield number, self.judge(number)

    def bad_end(self, steps: Steps) -> subprocess.CompletedProcess[str]:
        """Plays these messages, each with a script and an answer or, where one is empty, the good one. Returns
        what the judge says of the last."""
        _ = self.begin(min(steps))
        done = subprocess.CompletedProcess[str]([], 0)
        for number, step in steps.items():
            _ = self.play(number, *step)
            done = self.judge(number)
        return done


def short_of(done: subprocess.CompletedProcess[str]) -> tuple[set[str], str]:
    """The cases that did not pass, and the judge's lines on what is wrong."""
    cases = {case for case, word in verdicts(done).items() if word != "passed"}
    wrong = [line for line in done.stdout.splitlines() if "WRONG" in line]
    return cases, "\n".join(wrong)


def made_kit(repo: Path) -> Path:
    """The script in a made-up kit repository: the kit's own code, manifest and skills. One of these has one
    line, and another one in the commit before the newest."""
    left = shutil.ignore_patterns("__pycache__")
    for whole in ("src", "skills", ".claude-plugin"):
        _ = shutil.copytree(KIT / whole, repo / "plugins/core" / whole, ignore=left)
    _ = shutil.copytree(KIT.parent / "team", repo / "plugins/team", ignore=left)
    (repo / "plugins/team/skills/team-progress/SKILL.md").unlink()
    (repo / "tests").mkdir()
    for path in (SCRIPT, *SCRIPT.parent.glob("trial_*.py")):
        _ = shutil.copy(path, repo / "tests")
    who = ("-c", "user.name=x", "-c", "user.email=x@example.test")
    add, commit = ("add", "-Af"), (*who, "commit", "-qm", "All")
    for words in (("init", "-q"), add, commit, add, commit):
        if words == add:
            skill = repo / "plugins/team/skills/team-progress/SKILL.md"
            program(skill, "# A newer skill" if skill.exists() else "# An older skill")
        made = run("git", *words, cwd=repo)
        assert made.returncode == 0, made.stderr
    return repo / "tests/skill_trials.py"


def good_end(
    place: Path,
    script: Path,
    name: str,
    words: str,
    tree: str,
    steps: Steps,
    others: tuple[str, ...] = (),
) -> Trial:
    """The good end, played once with every command of `requests.md` as it stands there."""
    claude = place / "claude"
    program(claude / "claude", f"exec python3 '{claude / 'run.py'}' \"$@\"")
    _ = (claude / "run.py").write_text(CLAUDE, encoding="utf-8")
    env = {
        **os.environ,
        "PATH": f"{claude}{os.pathsep}{os.environ['PATH']}",
        "REPO": str(script.parents[1]),
    }
    root, seal = new_trial(place / "a trial", script, env, name)
    text = (root / "requests.md").read_text("utf-8")
    blocks = cast(list[str], re.findall(r"```sh\n(.*?)```", text, re.DOTALL))
    copies = place / "copies"
    trial = Trial(name, words, tree, steps, root, claude, blocks, copies, seal, others)
    trial.give(steps)
    for number in steps:
        trial.keep(number)
        typed = blocks[0] + blocks[number]
        trial.said[number] = run("/bin/sh", "-euc", typed, env=env | {"SEAL": seal})
    return trial


@dataclass(frozen=True)
class Play:
    """The good end of a scenario, with the shell words of `WORDS`."""

    steps: Steps
    team: str = "."  # where the checkout lies from the folder of the session
    more: str = ""  # further shell words
    tree: str = "x"  # the worktree that COMMIT is read from
    others: tuple[str, ...] = ()


def player(
    folder: pytest.TempPathFactory, plays: Mapping[str, Play]
) -> Callable[[str], Trial]:
    """Plays the good end of a scenario when a test first asks for it, and keeps it for the others."""
    script, kept = made_kit(folder.mktemp("kit") / "repo"), dict[str, Trial]()

    def played(name: str) -> Trial:
        if name not in kept:
            play = plays[name]
            words = f"T=$(cd {play.team} && pwd)\n{WORDS}{play.more}"
            tree = f"{play.team}/.ai/tmp/changes/{play.tree}"
            given = (name, words, tree, play.steps, play.others)
            kept[name] = good_end(folder.mktemp("played"), script, *given)
        return kept[name]

    return played
