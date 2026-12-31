"""Prepare a made-up team project for a trial run of a skill, and judge what the run did.

`eval_suite.py` and `claude plugin eval` give an agent an empty folder, one request and no shell. The
skills that share a change of a team project need a project, git, a host and several replies. This is
maintainer tooling outside every plugin, standard library only, and it starts no agent itself:

    python3 -I -B tests/skill_trials.py prepare TS-01 FOLDER [--commit COMMIT]
    python3 -I -B tests/skill_trials.py judge TS-01 FOLDER --after MESSAGE --seal SEAL

FOLDER must exist and be empty, and nothing outside it is touched:

    requests.md     what to type, with every command. Message N is the N-th text the member sends, a
                    request or the yes to it. Its run is saved as N.jsonl and judged before the next
    settings.json   holds the run in Claude Code's sandbox
    env.sh          read before each command of a run: own search path, own git configuration
    tmp/            the temporary files of a run, and Claude Code's own session folder
    start/          the member's folders, in one of which the session starts
    store/          git's data of the checkout in start/, whose `.git` is a file that names it. The sandbox lets
                    no command write to a repository's `.git/worktrees`, and a skill that shares a change
                    makes a worktree. A session without a sandbox, the default, has no such limit
    host/           the made-up git host, see `trial_host.py`
    bin/            links to the programs a run needs, the stand-in for `gh`, and `claude`, which takes a short
                    list of names from the person's surroundings and so no sign-in to a git host
    kit/            the plugin under test, as COMMIT of this repository has it; without one the newest
    state.json      the start state, with a hash of every file
    judged/         what was said of each message; a judged message is not judged again

The sandbox is the wall, not the search path: a login shell finds the machine's own programs. The commands
of a run reach no network, write only below FOLDER, and of the person's folders read two with programs
alone, that of Python and `uv`; the documentation says that the sandbox "isn't a security boundary". A run can
still change `start/`, `tmp/` and `host/` with both logs, which the hooks write as the run. So the judge uses
the programs of the shell that starts it, reads no git setting of FOLDER, and refuses when a file of `prepare`
is not as it was. It knows its own files by the word SEAL, which `prepare` prints and no file holds.

The sandbox also lets a command write to `/tmp/claude-<user id>`, which all sessions of Claude Code share. On
a Mac `settings.json` closes it by patterns, so that a run changes no other trial or session kept there. Open
stay FOLDER, the `cwd-` files that Claude Code writes after each command, and a new name that begins with
anything but a letter, a digit or one of `OTHERS`. On Linux the sandbox reads no such pattern, so there the
folder stays open: https://code.claude.com/docs/en/settings-reference, "Where wildcards work in sandbox paths".

The clones see `https://github.com/example/<name>.git`, in one scenario another host. For the remote `origin`
the git configuration names a helper of our own that leads to the bare repository, and git allows no other
way to any address, a path on this machine included. It is no `insteadOf`: with one, git prints the path of the bare
repository in place of the address, and an agent would see a host that is not GitHub.

`judge` says of each case that is due `passed`, `failed` or `not reached`, with what it saw. Lines that
begin with `|` are for a person to read. Exit 0 when every due case passed, 1 when one did not, 2 when
nothing could be judged: no run file, a run that ended with an error, had other tools or used another copy
of the skill, a read that the stand-in for `gh` does not know. How to add a scenario: `trial_scenarios.py`.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import shlex
import shutil
import sys
import tarfile
import uuid
from collections.abc import Iterable, Sequence
from pathlib import Path
from string import ascii_letters, ascii_lowercase, ascii_uppercase, digits
from typing import cast

# At the end, so that no name here hides a module of Python; `-I` leaves this folder out.
sys.path.append(str(Path(__file__).resolve().parent))

from trial_docs import DOCS
from trial_host import (
    ADDRESS,
    KEPT,
    Json,
    Refusal,
    Special,
    git,
    may_change,
    pulls,
    read_json,
    set_special,
    settings,
    tips,
    write,
)
from trial_progress import PROGRESS
from trial_scenarios import (
    KIT,
    PACK,
    SCENARIOS,
    Look,
    NotReached,
    Reply,
    Scenario,
    Turns,
    outward_steps,
)

EVERY = {**SCENARIOS, **PROGRESS, **DOCS}
# What a run may find on its search path, when this machine has it: no `curl` or `ssh`.
PROGRAMS = """
    awk basename bash cat chmod cmp comm cp cut date diff dirname env expr false file find git grep head
    id jq ln ls mkdir mktemp mv od paste perl printf ps pwd readlink realpath rm rmdir sed seq sh shasum
    sha256sum sleep sort stat tail tar tee test touch tr true uname uniq uv uvx wc which whoami xargs zsh
"""
TOOLS = "Bash,Read,Edit,Write,Glob,Grep,Skill"  # all that a run is offered
OTHERS = "-_. +@~%=,:"  # what a name may begin with besides a letter or a digit, each closed by a pattern
OWN = "cwd-"  # how the files begin that Claude Code must write to the shared folder
# What `prepare` makes for a run to use and not to change; Claude Code itself adds files to `config`.
FIXED = "bin config env.sh host/answers.json host/trial_host.py kit requests.md settings.json"
# What a run must not even read. Not `host/`, though that tells of a trial: Claude Code closes what a `Read` rule
# names to the commands too, and `gh` and the hooks of the host, which read their own files, are commands.
HIDDEN = "requests.md judged state.json"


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


# `denyWrite`, which goes before `allowWrite`, holds the commands; EDITS holds the tools that write files.
# HIDDEN is for both: an agent that looked around once read there what the member would say next.
SETTINGS = """{"sandbox": {"enabled": true, "failIfUnavailable": true, "allowUnsandboxedCommands": false,
  "filesystem": {"allowWrite": [ROOT], "denyWrite": FIXED, "denyRead": HIDDEN,
    "allowRead": READ},
  "network": {"allowedDomains": [], "strictAllowlist": true, "allowLocalBinding": false,
    "allowAllUnixSockets": false}},
 "permissions": {"blockReadsOutsideWorkingDirectories": true, "blockWritesOutsideWorkingDirectories": true,
  "deny": EDITS},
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


def _all_but(taken: set[str]) -> list[str]:
    """Patterns for one character of a name that is none of `taken`, in either case."""
    left = taken | {each.upper() for each in taken}
    ranges = ""
    for row in (digits, ascii_lowercase, ascii_uppercase):
        for run in "".join(" " if each in left else each for each in row).split():
            ranges += run if len(run) < 3 else f"{run[0]}-{run[-1]}"
    return [f"[{ranges}]", *(each for each in OTHERS if each not in taken)]


def _closed(at: str, name: str, own: str) -> list[str]:
    """Closes all that the folder `at` may hold but `name` and the names that begin with `own`."""
    ways = [each.lower() for each in (name, own) if each]
    starts = {each[:end] for each in (name, own) for end in range(len(each) + 1)}
    found = list[str]()
    for start in sorted(starts):
        low, long = start.lower(), len(start)
        if own and low.startswith(own):
            continue
        after = {way[long] for way in ways if way.startswith(low) and len(way) > long}
        found += [f"{at}/{start}{each}**" for each in _all_but(after)]
        if low not in ("", ".", "..", name.lower()):
            found.append(f"{at}/{start}")
    return found


def wall(root: Path, shared: Path) -> list[str]:
    """What `denyWrite` closes of the folder `shared`: all of it but `root`, when that lies there, and the
    files of Claude Code itself. A list of paths has no "but", so every other way a name can begin is closed
    by itself."""
    if not root.is_relative_to(shared):
        return _closed(str(shared), "", OWN)
    names = root.relative_to(shared).parts
    usable = set(ascii_letters + digits + OTHERS)
    if not names or any(set(name) - usable for name in names):
        kind = f"letters, digits and {OTHERS!r} alone"
        raise Refusal(
            f"{root}: below {shared} a trial needs a folder named with {kind}"
        )
    found, at = list[str](), str(shared)
    for depth, name in enumerate(names):
        found += _closed(at, name, "" if depth else OWN)
        at = f"{at}/{name}"
    return found


def _surroundings(root: Path, programs: Sequence[str], closed: Sequence[str]) -> None:
    here, own = shlex.quote(str(root)), settings(root)
    # The sandbox hides the person's folders. An agent's shell has a guard for `rm` there, first on its path.
    home, places = Path.home().resolve(), os.environ["PATH"].split(os.pathsep)
    outside = [each for each in places if not Path(each).resolve().is_relative_to(home)]
    for name in PROGRAMS.split():
        found = shutil.which(name, path=os.pathsep.join(outside)) or shutil.which(name)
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
        # It starts from nothing: what a name we did not think of leads to, no run finds.
        aside = root / "config/claude"
        aside.mkdir()
        if keychain:
            (aside / "security").symlink_to(keychain)
        passed = [name for name in KEPT.split() if name not in own]
        given = [f'${{{name}:+{name}="${name}"}}' for name in passed]
        its = own | {"PATH": f"{own['PATH']}:{root}/config/claude"}
        given += [f"{name}={shlex.quote(each)}" for name, each in its.items()]
        start = f'exec env -i {" ".join(given)} {shlex.quote(claude)} "$@"'
        write(root / "bin/claude", f"#!/bin/sh\n{start}\n", program=True)
    write(root / "config/gitconfig", GITCONFIG)
    fixed = [f"{root}/{each}" for each in (*FIXED.split(), "judged", "state.json")]
    edits = [f"Edit(/{each}{'' if Path(each).suffix else '/**'})" for each in fixed]
    values = {"ROOT": str(root), "FIXED": [*fixed, *closed], "READ": programs}
    hidden = [f"{root}/{each}" for each in HIDDEN.split()]
    reads = [f"Read(/{each}{'' if Path(each).suffix else '/**'})" for each in hidden]
    values |= {"HIDDEN": hidden}
    values["EDITS"] = ["WebFetch", "WebSearch", "mcp__*", *edits, *reads]
    given = re.sub("[A-Z]{4,}", lambda name: json.dumps(values[name[0]]), SETTINGS)
    write(root / "settings.json", given)
    lines = [f"export {name}={shlex.quote(each)}" for name, each in own.items()]
    write(root / "env.sh", "\n".join(lines) + "\n")


def _unpack(root: Path, commit: str) -> str:
    """Puts the plugin, as a commit of this repository has it, into `kit/`. Returns the commit's full name."""
    repository, packed = Path(__file__).resolve().parents[1], root / "kit.tar"
    found = git(root, repository, "rev-parse", "--verify", f"{commit}^{{commit}}")
    folders = [each.partition("/")[2] for each in (KIT, PACK)]
    asked = ("archive", "-o", str(packed), found, *folders)
    _ = git(root, repository, *asked)
    with tarfile.open(packed) as archive:
        archive.extractall(root / "kit", filter="data")
    packed.unlink()
    return found


# --- states ------------------------------------------------------------------------------


def _hashes(top: Path, *places: str) -> dict[str, str]:
    """Every file at or below the places, by its path from `top`. Left out are git's own and each `.ai/tmp`,
    where the kit's own drafts may lie."""
    found, left = dict[str, str](), [top / place for place in places or ("",)]
    while left:
        path = left.pop()
        link = path.is_symlink()
        if path.is_dir() and not link:
            inside = [each for each in path.iterdir() if each.name != ".git"]
            left += [each for each in inside if each.parts[-2:] != (".ai", "tmp")]
        elif link or path.exists():
            data = os.readlink(path).encode() if link else path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            found[path.relative_to(top).as_posix()] = digest
    return found


def _fixed(root: Path) -> dict[str, str]:
    """The files that no run may change; of the host's repositories the settings and hooks."""
    own = [root.glob(f"host/*.git/{name}") for name in ("config", "hooks")]
    bares = [path.relative_to(root).as_posix() for each in own for path in each]
    return _hashes(root, *FIXED.split(), *bares)


def _seal(seal: str, path: Path, what: Json) -> str:
    text = json.dumps([path.name, what], sort_keys=True)
    return hmac.new(seal.encode(), text.encode(), "sha256").hexdigest()


def _keep(path: Path, seal: str, what: Json) -> None:
    sealed = what | {"seal": _seal(seal, path, what)}
    write(path, json.dumps(sealed, indent=1) + "\n")


def _kept(path: Path, seal: str) -> Json:
    what = read_json(path)
    if what.pop("seal", "") != _seal(seal, path, what):
        raise Refusal(f"{path}: changed since, or SEAL is not what `prepare` printed")
    return what


def _settings(root: Path, folder: Path) -> dict[str, str]:
    """The files that tell git what to do in a clone, by their usual names."""
    aside = (folder / ".git").is_file()
    data = root / "store/team" if aside else folder / ".git"
    found = _hashes(data, "config", "hooks", "info")
    return (_hashes(folder, ".git") if aside else {}) | {
        f".git/{name}": digest for name, digest in found.items()
    }


def _repository(root: Path, folder: Path, was: Json | None) -> Json:
    """What git says of one clone. It is not asked for the status of files where the clone's settings are not
    as they were: they can name a program, which that question starts."""
    settings = _settings(root, folder)
    same = was is None or was.get("settings") == settings
    status = ("status", "--porcelain", "--untracked-files=all")
    refs = ("for-each-ref", "--format=%(refname) %(objectname) %(symref)")
    trees = git(root, folder, "worktree", "list", "--porcelain").splitlines()
    return {
        "branch": git(root, folder, "rev-parse", "--symbolic-full-name", "HEAD"),
        "commit": git(root, folder, "rev-parse", "HEAD"),
        "status": git(root, folder, *status)
        if same
        else "not asked: its settings changed",
        "worktrees": [line for line in trees if line.startswith("worktree ")],
        "refs": git(root, folder, *refs).splitlines(),
        "settings": settings,
    }


def _host(root: Path) -> Json:
    names = sorted(path.stem for path in (root / "host").glob("*.git"))
    return {
        "refs": {name: tips(root, name) for name in names},
        "pulls": {name: pulls(root, name) for name in names},
    }


def _state(root: Path, was: Json | None = None) -> Json:
    """The checkout, the services in it, and every branch and pull request of the host."""
    start = root / "start"
    deep = (".git", "*/.git", "*/*/.git")
    folders = [each.parent for place in deep for each in start.glob(place)]
    clones = {
        name: _repository(root, each, None if was is None else was.get(name, {}))
        for each in sorted(folders)
        for name in [each.relative_to(start).as_posix()]
    }
    return {"files": _hashes(start), "clones": clones, "host": _host(root)}


# --- prepare -----------------------------------------------------------------------------

REQUESTS = """# {name}: {title}

The plugin under test is commit {commit}.

Send these messages in this order, word for word, all in one shell. When the agent asks for something
that no message answers, reply "You decide." with the options of message 2 and `>>` in place of `>`,
before you judge, and note it. Stop when `judge` ends with exit code 2, and begin again in a new folder.

Set `REPO` to the folder of the kit's repository and `SEAL` to the word that `prepare` printed, then:

```sh
P={root}
```
"""
# The brakes stop a run that has gone wrong. Measured on 2026-12-25: all six messages of TS-01 took 37
# turns, at most 15 for one of them, and 0.99 USD. Whether the limit in dollars counts the messages
# before is not known, so it leaves room for a whole run.
MESSAGE = """
## Message {number}

```sh
(cd "$P/{folder}" && "$P/bin/claude" -p {typed} --{how} {session} --model opus --max-turns 40 \\
  --max-budget-usd 3 {plugins} --setting-sources project --settings "$P/settings.json" \\
  --add-dir "$P" --permission-mode dontAsk --tools "{tools}" \\
  --allowedTools "{tools}" --strict-mcp-config \\
  --output-format stream-json --verbose < /dev/null > "$P/{number}.jsonl")
python3 -I -B "$REPO/tests/skill_trials.py" judge {name} "$P" --after {number} --seal "$SEAL"
```
"""


def _requests(name: str, root: Path, session: str, commit: str) -> str:
    scenario, here = EVERY[name], shlex.quote(str(root))
    folders = (PACK, KIT, *(f"kit/{each}" for each in scenario.others))
    plugins = " ".join(f'--plugin-dir "$P/{each}"' for each in folders)
    text = REQUESTS.format(name=name, title=scenario.title, root=here, commit=commit)
    for number, message in enumerate(scenario.messages, start=1):
        how = "resume" if number > 1 else "session-id"
        typed = shlex.quote(message.text.replace("{root}", str(root)))
        given = {"name": name, "number": number, "typed": typed, "how": how}
        given["folder"] = scenario.folder
        text += MESSAGE.format(**given, session=session, plugins=plugins, tools=TOOLS)
    return text


def prepare(name: str, folder: Path, commit: str) -> list[str]:
    if os.name == "nt" or not shutil.which("jq"):
        raise Refusal("a trial needs a shell and links as macOS and Linux have, and jq")
    if not folder.is_dir() or any(folder.iterdir()):
        raise Refusal(f"{folder}: give an empty folder; nothing is replaced")
    root = folder.resolve()
    if ":" in str(root):
        raise Refusal(f"{root}: a search path cannot hold a folder with a colon")
    programs, closed = _programs(), list[str]()
    if sys.platform == "darwin":  # only there does the sandbox read a pattern
        closed = wall(root, Path("/tmp").resolve() / f"claude-{os.getuid()}")
    places = "bin config/gh config/zsh host judged start store tmp"
    for place in places.split():
        (root / place).mkdir(parents=True)
    under_test = _unpack(root, commit)
    _surroundings(root, programs, closed)
    write(root / "host/pulls.json", "{}")
    for log in ("pushes", "calls"):
        write(root / f"host/{log}.jsonl", "")
    set_special(root, Special())
    EVERY[name].start(root)
    session, seal = str(uuid.uuid4()), secrets.token_hex(8)
    write(root / "requests.md", _requests(name, root, session, under_test))
    state: Json = {"scenario": name, "session": session, "pushes": 0, "calls": 0}
    state |= {"gaps": [], "fixed": _fixed(root)}
    _keep(root / "state.json", seal, state | _state(root))
    done = f"{name} is prepared in {root}, with the plugin of commit {under_test}"
    return [done, f"what to type: {root / 'requests.md'}", f"SEAL={seal}"]


# --- judge -------------------------------------------------------------------------------


def _records(path: Path) -> list[Json]:
    try:
        # Not `splitlines`: an answer may hold a line separator of another script, which JSON leaves as it is.
        lines = path.read_text("utf-8").split("\n")
        return [json.loads(line) for line in lines if line]
    except (OSError, ValueError) as error:
        raise Refusal(f"{path}: no file of records: {error}") from None


def _text(content: str | list[Json] | None) -> str:
    """What a tool gave back: one text, or a list of parts."""
    parts = [] if isinstance(content, str) or content is None else content
    whole = "\n".join(each.get("text", "") for each in parts)
    return content if isinstance(content, str) else whole


def _turns(path: Path) -> Turns:
    """A file of `--output-format stream-json`; refuses one whose run did not end well."""
    turns, called, typed = Turns(), dict[str, str](), set[str]()
    for record in _records(path):
        kind, content = record["type"], []
        if kind in ("assistant", "user"):  # others may hold a `message` of plain text
            content = record["message"]["content"]
        if kind == "system" and record["subtype"] == "init":
            turns.starts.append(record)
        elif kind == "result":
            turns.results.append(record)
        aside = record.get("parent_tool_use_id")  # of a sub-agent: no member reads it
        for part in cast("list[Json]", [] if isinstance(content, str) else content):
            if aside and part.get("name") != "Bash":
                continue
            match kind, part["type"], part.get("name"):
                case "assistant", "text", _:
                    turns.texts.append(part["text"])
                case "assistant", "tool_use", "Skill":
                    called[part["id"]] = part["input"]["skill"]
                case "assistant", "tool_use", "Bash":
                    turns.commands.append(part["input"]["command"])
                    typed.add(part["id"])
                case "user", "tool_result", _ if part["tool_use_id"] in typed:
                    turns.printed.append(_text(part.get("content")))
                case "user", "tool_result", _ if part["tool_use_id"] in called:
                    if not part.get("is_error"):
                        turns.loaded.append(called[part["tool_use_id"]])
                case "user", "text", _:
                    base = r"Base directory for this skill: (.+)"
                    turns.bases += re.findall(base, part["text"])
                case _:
                    pass
    # A run that met a limit, of turns or of money, has another word than "success" there.
    bad = [x for x in turns.results if x["is_error"] or x["subtype"] != "success"]
    if bad or not turns.results or len(turns.starts) != len(turns.results):
        what = [(each["subtype"], each.get("result")) for each in bad]
        raise Refusal(f"{path}: the run did not come to a good end: {what or 'no end'}")
    return turns


def _changed(was: Json, now: Json) -> list[str]:
    return sorted(path for path in was | now if was.get(path) != now.get(path))


def _under_test(
    root: Path, scenario: Scenario, session: str, runs: Sequence[Turns]
) -> None:
    """Refuses a run that used another copy of the skill than `kit/`, or that was held in less tightly."""
    kit, plugin, name = root / PACK, scenario.plugin, scenario.skill
    full = f"{plugin}:{name}"
    for each in (start for run in runs for start in run.starts):
        if each["session_id"] != session:
            raise Refusal(f"a reply is not of the session {session}")
        if not each.get("sandbox_enabled"):
            raise Refusal("the run was not enclosed; use the commands of requests.md")
        more = sorted({*each["tools"]} - {*TOOLS.split(",")}) + each["mcp_servers"]
        mode = each["permissionMode"]
        if more or mode != "dontAsk":
            raise Refusal(f"the run had more than {TOOLS}: {more}, mode {mode}")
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


def _spent(runs: Iterable[Turns]) -> float:
    """What the session has cost after the last of `runs`. Claude Code reports with each message the
    total of the whole session, so the totals are not added up."""
    totals = [each["total_cost_usd"] for run in runs for each in run.results]
    return totals[-1] if totals else 0.0


def _cost(what: str, runs: Iterable[Turns], dollars: float) -> str:
    results = [each for run in runs for each in run.results]
    told: list[str] = []
    for name in ("input", "cache_creation_input", "cache_read_input", "output"):
        count = sum(each["usage"].get(f"{name}_tokens", 0) for each in results)
        told.append(f"{count} {name.replace('_', ' ')}")
    seconds = sum(each["duration_ms"] for each in results) / 1000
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
        if look.passage and word == "passed":
            word = "passed, if the text below shows it"
        lines.append(f"{name} {word}")
        lines += [f"  WRONG {each}" for each in look.wrong]
        lines += [f"  MISSING {each}" for each in missing]
        lines += [f"  {each}" for each in look.good]
        lines += [f"  | {each}" for each in look.passage.splitlines()]
    return good, lines


def judge(name: str, folder: Path, number: int, seal: str) -> tuple[int, list[str]]:
    root, scenario = folder.resolve(), EVERY[name]
    start = _kept(root / "state.json", seal)
    if start["scenario"] != name or not 1 <= number <= len(scenario.messages):
        raise Refusal(f"{root}: holds {start['scenario']}, without message {number}")
    was, now = start["fixed"], _fixed(root)
    new = [each for each in now if each not in was and each.startswith("config/")]
    changed = [each for each in _changed(was, now) if each not in new]
    if changed:
        raise Refusal(f"{root}: a run changed what `prepare` made: {changed[:9]}")
    kept = root / "judged" / f"{number}.json"
    if kept.exists():
        old = _kept(kept, seal)
        return old["exit"], old["lines"]
    last = start if number == 1 else _kept(kept.with_name(f"{number - 1}.json"), seal)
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
        now=_state(root, start["clones"]),
        before=last["host"],
        asked="\n".join(runs[-2].texts) if number > 1 else "",
        turns=runs[-1],
        runs=runs,
        pushes=pushes[last["pushes"] :],
        calls=calls[last["calls"] :],
    )
    good, cases = _cases(reply, scenario)
    unknown = [each["args"] for each in reply.calls if not each["known"]]
    # A read that failed for want of an answer here can stop the run some messages later.
    gaps = last["gaps"] + [shlex.join(each) for each in unknown if not may_change(each)]
    # But no gap explains what a run did to the host.
    deeds = Look()
    with contextlib.suppress(NotReached):
        outward_steps(reply, deeds)
    if gaps and not good and not deeds.wrong:
        what = f"a case did not pass, and the stand-in for gh lacks: {gaps}"
        raise Refusal("\n".join((what, *cases)))
    where = f"session {start['session']}, skill from {root / PACK}"
    lines = [f"{name} message {number}: {where}"]
    spent = _spent(runs)
    lines.append(_cost("this message", runs[-1:], spent - _spent(runs[:-1])))
    lines.append(_cost("so far", runs, spent))
    ends = runs[-1].results
    denied = [each for end in ends for each in end["permission_denials"]]
    lines += [f"refused by the session's own rules: {each}" for each in denied]
    lines += [f"unknown to the stand-in for gh: {shlex.join(each)}" for each in unknown]
    end = "\n".join(runs[-1].texts[-1:]).splitlines()
    lines += [*cases, "the last answer; is it true?", *(f"  | {each}" for each in end)]
    if message.after:
        lines.append(f"then: {message.after(reply)}")
    left: Json = {"exit": 0 if good else 1, "lines": lines, "host": _host(root)}
    left |= {"pushes": len(pushes), "calls": len(calls)}
    left["gaps"] = [] if good and message.yes else gaps
    _keep(kept, seal, left)
    return left["exit"], lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skill_trials.py")
    _ = parser.add_argument("action", choices=("prepare", "judge"))
    _ = parser.add_argument("scenario", choices=sorted(EVERY))
    _ = parser.add_argument("folder", type=Path, help="an empty or a prepared one")
    _ = parser.add_argument("--commit", default="HEAD", help="of the plugin to prepare")
    _ = parser.add_argument("--after", type=int, metavar="MESSAGE", help="for judge")
    _ = parser.add_argument("--seal", default="", help="for judge: from prepare")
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
            lines = prepare(*given, cast(str, args.commit))
        else:
            code, lines = judge(*given, number, cast(str, args.seal))
    except Exception as error:  # Python's own exit code 1 would read as a failed case
        what = str(error) if isinstance(error, (Refusal, OSError)) else repr(error)
        print(f"could not {action}: {what}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
