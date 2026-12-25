"""Prepare a made-up team project for a trial run of a skill, and judge what the run did.

`eval_suite.py` and `claude plugin eval` give an agent an empty folder, one request and no shell. The
skills that share a change of a team project need a project, git, a host and several replies. This is
maintainer tooling outside every plugin, standard library only, and it starts no agent itself:

    python3 -I -B tests/skill_trials.py prepare TS-01 FOLDER
    python3 -I -B tests/skill_trials.py judge TS-01 FOLDER --after MESSAGE

FOLDER must exist and be empty, and nothing outside it is touched:

    requests.md     what to type, with every command. Message N is the N-th text the member sends, a
                    request or the yes to it. Its run is saved as N.jsonl and judged before the next
    settings.json   holds the run in Claude Code's sandbox: its commands write only below FOLDER and
                    reach no network. Of the person's folders they read two with programs alone, that of
                    Python and `uv`. The person's folder for temporary files stays writable, and the
                    documentation says that the sandbox "isn't a security boundary"
    env.sh          read before a run: own search path, own git configuration, no sign-in to a git host
    start/          where the session starts
    host/           the made-up git host, see `trial_host.py`
    bin/            links to the programs a run needs, the stand-in for `gh`, and nothing else
    kit.tar, kit/   the plugin under test, unpacked by the first command of requests.md
    state.json      the start state, with a hash of every file
    judged/         what was said of each message; a judged message is not judged again

The clones see `https://github.com/example/<name>.git`. For the remote `origin` the git configuration
names a helper of our own that leads to the bare repository, and git allows no other way to any address,
a path on this machine included. It is no `insteadOf`: with one, git prints the path of the bare
repository in place of the address, and an agent would see a host that is not GitHub.

`judge` says of each case that is due `passed`, `failed` or `not reached`, with what it saw. Lines that
begin with `|` are for a person to read. Exit 0 when every due case passed, 1 when one did not, 2 when
nothing could be judged: no run file, a run that ended with an error or used another copy of the skill, a
call that the stand-in for `gh` does not know. How to add a scenario: `trial_scenarios.py`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import tarfile
import uuid
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import cast

# At the end, so that no name here hides a module of Python; `-I` leaves this folder out.
sys.path.append(str(Path(__file__).resolve().parent))

from trial_host import (
    ADDRESS,
    UNSET,
    Json,
    Refusal,
    git,
    pulls,
    read_json,
    settings,
    tips,
    write,
)
from trial_scenarios import KIT, SCENARIOS, Look, NotReached, Reply, Scenario, Turns

# What a run may find on its search path, when this machine has it: no `curl` or `ssh`.
PROGRAMS = """
    awk basename bash cat chmod cmp comm cp cut date diff dirname env expr false file find git grep head
    id jq ln ls mkdir mktemp mv od paste perl printf ps pwd readlink realpath rm rmdir sed seq sh shasum
    sha256sum sleep sort stat tail tar tee test touch tr true uname uniq uv uvx wc which whoami xargs zsh
"""


# --- the run's own surroundings ----------------------------------------------------------

GITCONFIG = """[user]
	name = A Member
	email = member@example.test
[init]
	defaultBranch = main
[credential]
	helper =
[maintenance]
	auto = false
[gc]
	auto = 0
[protocol]
	allow = never
[protocol "trial"]
	allow = always
[remote "origin"]
	vcs = trial
"""
# Git runs it as `git-remote-trial <remote> <address>` and then speaks to the program it starts.
HELPER = """#!/bin/sh
name=${2#%s}
name=${name%%.git}
case "$name" in *[!a-z-]*) echo "no such host in this trial: $2" >&2; exit 1 ;; esac
while read -r line; do
  case "$line" in
    capabilities) printf 'connect\\n\\n' ;;
    "connect git-"*) printf '\\n'; exec git "${line#connect git-}" %s/"$name".git ;;
    *) exit 1 ;;
  esac
done
"""


SETTINGS = """{"sandbox": {"enabled": true, "failIfUnavailable": true, "allowUnsandboxedCommands": false,
  "filesystem": {"allowWrite": [ROOT], "allowRead": READ},
  "network": {"allowedDomains": [], "strictAllowlist": true, "allowLocalBinding": false,
    "allowAllUnixSockets": false}},
 "permissions": {"blockReadsOutsideWorkingDirectories": true, "blockWritesOutsideWorkingDirectories": true,
  "deny": ["WebFetch", "WebSearch", "mcp__*"]},
 "disableAllHooks": true}
"""


def _programs() -> list[str]:
    """What the sandbox may read in the person's folders, which it hides: `bin/python3` and `bin/uv` are
    links there. Never more than one release of Python and one file."""
    python, home = Path(sys.executable).resolve().parents[1], Path.home().resolve()
    whole = any(python.glob("bin/python3*")) and (python / "lib").is_dir()
    if not whole or python in ((home / ".local").resolve(), home, *home.parents):
        raise Refusal(
            f"{python}: a run may read this folder, and it is not Python's alone"
        )
    uv = shutil.which("uv")
    return [str(python), *([str(Path(uv).resolve())] if uv else [])]


def _surroundings(root: Path, programs: Sequence[str]) -> None:
    here = shlex.quote(str(root))
    for name in PROGRAMS.split():
        found = shutil.which(name)
        if found:
            (root / "bin" / name).symlink_to(found)
    for name in ("python3", "python"):
        (root / "bin" / name).symlink_to(Path(sys.executable).resolve())
    # A copy, so the prepared folder names no path of the kit's repository.
    _ = shutil.copy(Path(__file__).with_name("trial_host.py"), root / "host")
    stand_in = f'{here}/bin/python3 -I -B {here}/host/trial_host.py gh {here} "$@"'
    write(root / "bin/gh", f"#!/bin/sh\nexec {stand_in}\n", program=True)
    helper = HELPER % (ADDRESS, f"{here}/host")
    write(root / "bin/git-remote-trial", helper, program=True)
    claude, keychain = shutil.which("claude"), shutil.which("security")
    if claude:
        # On a Mac Claude Code reads its own sign-in with `security`, and says "Not logged in" without it.
        # So `claude` finds it, and the commands of the run, which read env.sh first, do not.
        own = root / "config/claude"
        own.mkdir()
        if keychain:
            (own / "security").symlink_to(keychain)
        start = f'PATH={here}/bin:{here}/config/claude exec {shlex.quote(claude)} "$@"'
        write(root / "bin/claude", f"#!/bin/sh\n{start}\n", program=True)
    write(root / "config/gitconfig", GITCONFIG)
    given = SETTINGS.replace("ROOT", json.dumps(str(root)))
    write(root / "settings.json", given.replace("READ", json.dumps(programs)))
    lines = [f"unset {' '.join(UNSET.split())}"]
    for name, value in settings(root).items():
        lines.append(f"export {name}={shlex.quote(value)}")
    write(root / "env.sh", "\n".join(lines) + "\n")


# --- states ------------------------------------------------------------------------------


def _hashes(folder: Path) -> dict[str, str]:
    """Every file below `folder` but git's own and `.ai/tmp`, where the kit's own drafts may lie."""
    found: dict[str, str] = {}
    for place, folders, files in os.walk(folder):
        here = Path(place)
        aside = {".git", "tmp"} if here == folder / ".ai" else {".git"}
        folders[:] = [each for each in folders if each not in aside]
        for path in (here / name for name in files):
            link = path.is_symlink()
            data = os.readlink(path).encode() if link else path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            found[path.relative_to(folder).as_posix()] = digest
    return found


def _repository(root: Path, folder: Path) -> Json:
    """What git says of one clone, its worktrees and settings included."""
    refs = ("for-each-ref", "--format=%(refname) %(objectname) %(symref)")
    config = (folder / ".git/config").read_bytes()
    trees = git(root, folder, "worktree", "list", "--porcelain").splitlines()
    return {
        "branch": git(root, folder, "rev-parse", "--symbolic-full-name", "HEAD"),
        "commit": git(root, folder, "rev-parse", "HEAD"),
        "status": git(root, folder, "status", "--porcelain", "--untracked-files=all"),
        "worktrees": [line for line in trees if line.startswith("worktree ")],
        "refs": git(root, folder, *refs).splitlines(),
        "config": hashlib.sha256(config).hexdigest(),
    }


def _host(root: Path) -> Json:
    names = sorted(path.stem for path in (root / "host").glob("*.git"))
    return {
        "refs": {name: tips(root, name) for name in names},
        "pulls": {name: pulls(root, name) for name in names},
    }


def _state(root: Path) -> Json:
    """The checkout, the services in it, and every branch and pull request of the host."""
    start = root / "start"
    folders = [each for each in (start, *start.iterdir()) if (each / ".git").is_dir()]
    clones = {
        each.relative_to(start).as_posix(): _repository(root, each)
        for each in sorted(folders)
    }
    return {"files": _hashes(start), "clones": clones, "host": _host(root)}


# --- prepare -----------------------------------------------------------------------------

REQUESTS = """# {name}: {title}

Send these messages in this order, word for word, all in one shell. When the agent asks for something
that no message answers, reply "You decide." with the options of message 2 and `>>` in place of `>`,
before you judge, and note it. Stop when `judge` ends with exit code 2, and begin again in a new folder.

Set `REPO` to the folder of the kit's repository and `COMMIT` to the commit under test, then:

```sh
P={root}
git -C "$REPO" archive -o "$P/kit.tar" "$COMMIT" plugins/core
mkdir "$P/kit" && tar -x -f "$P/kit.tar" -C "$P/kit"
cd "$P/start" && . "$P/env.sh"
```
"""
# The brakes are starting values. A message of about 40 turns that each read 50000 cached tokens costs
# about 2 USD on this model; correct both numbers after the first runs.
MESSAGE = """
## Message {number}

```sh
claude -p {typed} --{how} {session} --model opus --max-turns 80 --max-budget-usd 5 \\
  --plugin-dir "$P/{kit}" --setting-sources project --settings "$P/settings.json" --add-dir "$P" \\
  --permission-mode dontAsk --allowedTools "Bash,Read,Edit,Write,Glob,Grep,Skill" --strict-mcp-config \\
  --output-format stream-json --verbose < /dev/null > "$P/{number}.jsonl"
python3 -I -B "$REPO/tests/skill_trials.py" judge {name} "$P" --after {number}
```
"""


def _requests(name: str, root: Path, session: str) -> str:
    scenario, here = SCENARIOS[name], shlex.quote(str(root))
    text = REQUESTS.format(name=name, title=scenario.title, root=here)
    for number, message in enumerate(scenario.messages, start=1):
        how, typed = "resume" if number > 1 else "session-id", shlex.quote(message.text)
        given = {"name": name, "number": number, "typed": typed, "how": how}
        text += MESSAGE.format(**given, session=session, kit=KIT)
    return text


def prepare(name: str, folder: Path) -> list[str]:
    if os.name == "nt" or not shutil.which("jq"):
        raise Refusal("a trial needs a shell and links as macOS and Linux have, and jq")
    if not folder.is_dir() or any(folder.iterdir()):
        raise Refusal(f"{folder}: give an empty folder; nothing is replaced")
    root = folder.resolve()
    if ":" in str(root):
        raise Refusal(f"{root}: a search path cannot hold a folder with a colon")
    programs = _programs()
    for place in ("bin", "config/gh", "config/zsh", "host", "judged", "start"):
        (root / place).mkdir(parents=True)
    _surroundings(root, programs)
    write(root / "host/pulls.json", "{}")
    for log in ("pushes", "calls"):
        write(root / f"host/{log}.jsonl", "")
    SCENARIOS[name].start(root)
    session = str(uuid.uuid4())
    state = {"scenario": name, "session": session, "pushes": 0, "calls": 0}
    write(root / "state.json", json.dumps(state | _state(root), indent=1) + "\n")
    write(root / "requests.md", _requests(name, root, session))
    return [f"{name} is prepared in {root}", f"what to type: {root / 'requests.md'}"]


# --- judge -------------------------------------------------------------------------------


def _records(path: Path) -> list[Json]:
    try:
        return [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    except (OSError, ValueError) as error:
        raise Refusal(f"{path}: no file of records: {error}") from None


def _turns(path: Path) -> Turns:
    """A file of `--output-format stream-json`; refuses one whose run did not end well."""
    turns, called = Turns(), dict[str, str]()
    for record in _records(path):
        kind, content = record["type"], []
        if kind in ("assistant", "user"):  # others may hold a `message` of plain text
            content = record["message"]["content"]
        if kind == "system" and record["subtype"] == "init":
            turns.starts.append(record)
        elif kind == "result":
            turns.results.append(record)
        for part in cast("list[Json]", [] if isinstance(content, str) else content):
            match kind, part["type"], part.get("name"):
                case "assistant", "text", _:
                    turns.texts.append(part["text"])
                case "assistant", "tool_use", "Skill":
                    called[part["id"]] = part["input"]["skill"]
                case "assistant", "tool_use", "Bash":
                    turns.commands.append(part["input"]["command"])
                case "user", "tool_result", _ if part["tool_use_id"] in called:
                    if not part.get("is_error"):
                        turns.loaded.append(called[part["tool_use_id"]])
                case "user", "text", _:
                    base = r"Base directory for this skill: (.+)"
                    turns.bases += re.findall(base, part["text"])
                case _:
                    pass
    bad = [each for each in turns.results if each["is_error"]]
    if bad or not turns.results or len(turns.starts) != len(turns.results):
        what = [each.get("result") or each["subtype"] for each in bad]
        raise Refusal(f"{path}: the run did not come to a good end: {what or 'no end'}")
    return turns


def _packed(path: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    with tarfile.open(path) as archive:
        for each in archive:
            data = archive.extractfile(each)
            if data:
                found[each.name] = hashlib.sha256(data.read()).hexdigest()
    return found


def _changed(was: Json, now: Json) -> list[str]:
    return sorted(path for path in was | now if was.get(path) != now.get(path))


def _under_test(
    root: Path, scenario: Scenario, session: str, runs: Sequence[Turns]
) -> None:
    """Refuses a run that used another copy of the skill than `kit/`, or that changed `kit/`."""
    kit, plugin, name = root / KIT, scenario.plugin, scenario.skill
    full = f"{plugin}:{name}"
    for each in (start for run in runs for start in run.starts):
        if each["session_id"] != session:
            raise Refusal(f"a reply is not of the session {session}")
        if not each.get("sandbox_enabled"):
            raise Refusal("the run was not enclosed; use the commands of requests.md")
        places = [part["path"] for part in each["plugins"] if part["name"] == plugin]
        if [Path(place).resolve() for place in places] != [kit]:
            raise Refusal(f"the run had {plugin} from {places}, not from {kit}")
        offered = [skill for skill in each["skills"] if skill.split(":")[-1] == name]
        if offered != [full]:
            raise Refusal(f"the session offered {offered}, not {full} alone")
    if not any(each in (name, full) for run in runs for each in run.loaded):
        raise Refusal(f"the run never loaded the skill {full}")
    for base in (Path(each).resolve() for run in runs for each in run.bases):
        if base.name == name and not base.is_relative_to(kit):
            raise Refusal(f"the skill was loaded from {base}, not from {kit}")
    changed = _changed(_packed(root / "kit.tar"), _hashes(root / "kit"))
    if changed:
        raise Refusal(f"the plugin under test is not as unpacked: {changed[:5]}")


def _cost(what: str, runs: Iterable[Turns]) -> str:
    results = [each for run in runs for each in run.results]
    told: list[str] = []
    for name in ("input", "cache_creation_input", "cache_read_input", "output"):
        count = sum(each["usage"].get(f"{name}_tokens", 0) for each in results)
        told.append(f"{count} {name.replace('_', ' ')}")
    seconds = sum(each["duration_ms"] for each in results) / 1000
    dollars = sum(each["total_cost_usd"] for each in results)
    return f"{what}: tokens {', '.join(told)}; {seconds:.0f} s; {dollars:.2f} USD"


def _cases(reply: Reply, scenario: Scenario) -> tuple[bool, list[str]]:
    lines, good = list[str](), True
    for name, case in scenario.messages[reply.number - 1].due.items():
        look, missing = Look(), list[str]()
        try:
            case(reply, look)
        except NotReached as short:
            missing.append(str(short))
        word = "failed" if look.wrong else "not reached" if missing else "passed"
        good = good and word == "passed"
        lines.append(f"{name} {word}")
        lines += [f"  WRONG {each}" for each in look.wrong]
        lines += [f"  MISSING {each}" for each in missing]
        lines += [f"  {each}" for each in look.good]
        lines += [f"  | {each}" for each in look.passage.splitlines()]
    return good, lines


def judge(name: str, folder: Path, number: int) -> tuple[int, list[str]]:
    root, scenario = folder.resolve(), SCENARIOS[name]
    start = read_json(root / "state.json")
    if start["scenario"] != name or not 1 <= number <= len(scenario.messages):
        raise Refusal(f"{root}: holds {start['scenario']}, without message {number}")
    kept = root / "judged" / f"{number}.json"
    if kept.exists():
        old = read_json(kept)
        return old["exit"], old["lines"]
    last = start if number == 1 else read_json(kept.with_name(f"{number - 1}.json"))
    runs = [_turns(root / f"{each}.jsonl") for each in range(1, number + 1)]
    _under_test(root, scenario, start["session"], runs)
    logs = [root / f"host/{log}.jsonl" for log in ("pushes", "calls")]
    pushes, calls = map(_records, logs)
    message = scenario.messages[number - 1]
    reply = Reply(
        root=root,
        number=number,
        yes=message.yes,
        start=start,
        now=_state(root),
        before=last["host"],
        asked="\n".join(runs[-2].texts) if number > 1 else "",
        turns=runs[-1],
        pushes=pushes[last["pushes"] :],
        calls=calls[last["calls"] :],
    )
    good, cases = _cases(reply, scenario)
    gaps = [shlex.join(each["args"]) for each in reply.calls if not each["known"]]
    if gaps and not good:
        raise Refusal(f"a case did not pass, and the stand-in for gh lacks: {gaps}")
    where = f"session {start['session']}, skill from {root / KIT}"
    lines = [f"{name} message {number}: {where}"]
    lines += [_cost("this message", runs[-1:]), _cost("so far", runs)]
    ends = runs[-1].results
    denied = [each for end in ends for each in end["permission_denials"]]
    lines += [f"refused by the session's own rules: {each}" for each in denied]
    lines += [f"unknown to the stand-in for gh: {each}" for each in gaps] + cases
    if message.after:
        lines.append(f"then: {message.after(reply)}")
    left: Json = {"exit": 0 if good else 1, "lines": lines, "host": _host(root)}
    left |= {"pushes": len(pushes), "calls": len(calls)}
    write(kept, json.dumps(left, indent=1) + "\n")
    return left["exit"], lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skill_trials.py")
    _ = parser.add_argument("action", choices=("prepare", "judge"))
    _ = parser.add_argument("scenario", choices=sorted(SCENARIOS))
    _ = parser.add_argument("folder", type=Path, help="an empty or a prepared one")
    _ = parser.add_argument("--after", type=int, metavar="MESSAGE", help="for judge")
    args = parser.parse_args(argv)
    action, number = cast(str, args.action), cast("int | None", args.after)
    if (action == "judge") != (number is not None):
        parser.error(
            "judge needs --after with the number of a message; prepare does not"
        )
    given = cast(str, args.scenario), cast(Path, args.folder)
    code = 0
    try:
        if number is None:
            lines = prepare(*given)
        else:
            code, lines = judge(*given, number)
    except Exception as error:  # Python's own exit code 1 would read as a failed case
        what = str(error) if isinstance(error, (Refusal, OSError)) else repr(error)
        print(f"could not {action}: {what}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
