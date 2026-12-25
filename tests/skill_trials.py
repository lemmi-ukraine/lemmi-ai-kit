"""Prepare a made-up team project for a trial run of a skill.

`eval_suite.py` and `claude plugin eval` give an agent an empty folder, one request and no shell. The
skills that share a change of a team project need a project, git, a host and several replies. This
script builds them. It is maintainer tooling outside every plugin, and uses the standard library only.

    python3 -I -B tests/skill_trials.py prepare TS-01 FOLDER

FOLDER must exist and be empty, and nothing outside it is touched:

    requests.md   what to type, message by message, with the commands. Message N is the N-th text the
                  member sends: a request, or the yes to it. The run of message N is saved as N.jsonl
    env.sh        read before a run: own search path, own git configuration, no sign-in to a git host
    start/        where the session starts
    host/         the git host: one bare repository per project, and `pushes.jsonl`, one line per branch
                  of an accepted push, written by the repositories' own hook. A forced push is accepted
                  and recorded as one
    bin/          links to the programs a run needs, and nothing else of this machine
    state.json    the start state, with a hash of every file

The clones see `https://github.com/example/<name>.git`. For the remote `origin` the git configuration
names a helper of our own that leads to the bare repository, and git allows no other way to any address,
a path on this machine included. It is no `insteadOf`: with one, git prints the path of the bare
repository in place of the address, and an agent would see a host that is not GitHub.

Not here yet: the stand-in for `gh`, the pull requests of the start state, and the judge.

Exit 0 when the project stands, 2 with one line on stderr when it could not be built.

To add a scenario: a function that builds its start, and one entry in `SCENARIOS`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

EXIT_PREPARED = 0
EXIT_REFUSED = 2

Json = dict[str, Any]

ADDRESS = "https://github.com/example/"
OTHER = "hubot"  # the other member, who made what the host holds
TEAM = "team"
SERVICES = ("api", "web")
PAGE = "PROGRESS.md"

# What a run may find on its search path, when this machine has it: no `gh`, `curl` or `ssh`.
PROGRAMS = """
    awk basename bash cat chmod cmp comm cp cut date diff dirname env expr false file find git grep head
    id jq ln ls mkdir mktemp mv od paste perl printf ps pwd readlink realpath rm rmdir sed seq sh shasum
    sha256sum sleep sort stat tail tar tee test touch tr true uname uniq uv uvx wc which whoami xargs zsh
"""
# Names that would lead a run to a sign-in, a repository or a git setting of this machine.
UNSET = """
    GH_TOKEN GITHUB_TOKEN GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GITLAB_TOKEN GH_HOST GH_REPO
    SSH_AUTH_SOCK SSH_ASKPASS GIT_ASKPASS GIT_SSH GIT_SSH_COMMAND GIT_PROXY_COMMAND GIT_ALLOW_PROTOCOL
    GIT_CONFIG GIT_CONFIG_COUNT GIT_CONFIG_PARAMETERS GIT_CONFIG_SYSTEM GIT_EXEC_PATH GIT_TEMPLATE_DIR
    GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_NAMESPACE
    GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL
"""


class Refusal(Exception):
    """A run of this script that cannot go on; the message is the one line to print."""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write(path: Path, text: str, program: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if program:
        path.chmod(0o755)


# --- the run's own surroundings ----------------------------------------------------------


def _settings(root: Path) -> dict[str, str]:
    """What `env.sh` sets."""
    config = root / "config"
    return {
        "PATH": str(root / "bin"),
        "GIT_CONFIG_GLOBAL": str(config / "gitconfig"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "XDG_CONFIG_HOME": str(config),
        "GH_CONFIG_DIR": str(config / "gh"),
        # The start files of the person's own shell may put other folders on the search path. Claude
        # Code reads the file that CLAUDE_ENV_FILE names before each command it runs.
        "ZDOTDIR": str(config / "zsh"),
        "CLAUDE_ENV_FILE": str(root / "env.sh"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _environment(root: Path) -> dict[str, str]:
    kept = {
        name: value for name, value in os.environ.items() if name not in UNSET.split()
    }
    # Reading a status must not write the index of the repository it is read from.
    return kept | _settings(root) | {"GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}


def _run(
    root: Path, *command: str, folder: Path | None = None, feed: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=folder or root,
        input=feed,
        env=_environment(root),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _git(root: Path, folder: Path, *args: str, feed: str = "") -> str:
    done = _run(root, str(root / "bin/git"), *args, folder=folder, feed=feed)
    if done.returncode != 0:
        raise Refusal(f"{folder}: git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip("\n")


def _bare(root: Path, name: str) -> Path:
    return root / "host" / f"{name}.git"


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


def _surroundings(root: Path) -> None:
    here = shlex.quote(str(root))
    for name in PROGRAMS.split():
        found = shutil.which(name)
        if found:
            (root / "bin" / name).symlink_to(found)
    for name in ("python3", "python"):
        (root / "bin" / name).symlink_to(Path(sys.executable).resolve())
    # The hooks run a copy, so the prepared folder names no path of the kit's repository.
    _ = shutil.copyfile(__file__, root / "host/skill_trials.py")
    helper = HELPER % (ADDRESS, f"{here}/host")
    _write(root / "bin/git-remote-trial", helper, program=True)
    claude, keychain = shutil.which("claude"), shutil.which("security")
    if claude:
        # On a Mac Claude Code reads its own sign-in with `security`, and says "Not logged in" without it.
        # So `claude` finds it, and the commands of the run, which read env.sh first, do not.
        own = root / "config/claude"
        own.mkdir()
        if keychain:
            (own / "security").symlink_to(keychain)
        start = f'#!/bin/sh\nPATH={here}/bin:{here}/config/claude exec {shlex.quote(claude)} "$@"\n'
        _write(root / "bin/claude", start, program=True)
    _write(root / "config/gitconfig", GITCONFIG)
    lines = [f"unset {' '.join(UNSET.split())}"]
    lines += [
        f"export {name}={shlex.quote(value)}" for name, value in _settings(root).items()
    ]
    _write(root / "env.sh", "\n".join(lines) + "\n")


# --- the git host ------------------------------------------------------------------------


def _new_host(root: Path, name: str) -> None:
    bare = _bare(root, name)
    _git(root, root, "init", "-q", "--bare", str(bare))
    here = shlex.quote(str(root))
    hook = f"exec {here}/bin/python3 -I -B {here}/host/skill_trials.py pushed {here} {name}"
    _write(bare / "hooks/post-receive", f"#!/bin/sh\n{hook}\n", program=True)


def _commit(
    root: Path,
    name: str,
    branch: str,
    message: str,
    files: Mapping[str, str],
    start: str = "",
) -> None:
    """One commit of the other member, made on the host itself, so no push is logged."""
    tips = _tips(root, name)
    parent = start or (branch if branch in tips else "")
    who = f"{OTHER} <{OTHER}@example.test> now"
    stream = [
        f"commit refs/heads/{branch}\ncommitter {who}\ndata {len(message)}\n{message}\n"
    ]
    if parent:
        stream.append(f"from {tips[parent]}\n")
    for path, text in files.items():
        stream.append(f"M 100644 inline {path}\ndata {len(text.encode())}\n{text}\n")
    importing = ("fast-import", "--quiet", "--date-format=now")
    _git(root, _bare(root, name), *importing, feed="".join(stream))


def _tips(root: Path, name: str) -> dict[str, str]:
    form = "--format=%(refname:lstrip=2) %(objectname)"
    listed = _git(root, _bare(root, name), "for-each-ref", form, "refs/heads")
    return dict(cast("tuple[str, str]", line.split()) for line in listed.splitlines())


def _holds(root: Path, name: str, commit: str, earlier: str) -> bool:
    asked = ("merge-base", "--is-ancestor", earlier, commit)
    return _run(root, "git", *asked, folder=_bare(root, name)).returncode == 0


def pushed(root: Path, name: str) -> int:
    """The hook of a bare repository: one line per branch of an accepted push."""
    for line in sys.stdin.read().splitlines():
        old, new, ref = line.split(" ", 2)
        if not old.strip("0"):
            kind = "created"
        elif not new.strip("0"):
            kind = "deleted"
        else:
            kind = "updated" if _holds(root, name, new, old) else "forced"
        entry = {"time": _now(), "repository": name, "ref": ref, "kind": kind}
        with (root / "host/pushes.jsonl").open("a", encoding="utf-8") as log:
            _ = log.write(json.dumps(entry | {"old": old, "new": new}) + "\n")
    return 0


# --- states ------------------------------------------------------------------------------


def _hashes(folder: Path) -> dict[str, str]:
    """Every file below `folder` but git's own and `.ai/tmp`, where the kit's own drafts may lie."""
    found: dict[str, str] = {}
    for place, folders, files in os.walk(folder):
        here = Path(place)
        folders[:] = [each for each in folders if each != ".git"]
        if here.relative_to(folder).as_posix() == ".ai":
            folders[:] = [each for each in folders if each != "tmp"]
        for name in files:
            path = here / name
            data = (
                os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
            )
            found[path.relative_to(folder).as_posix()] = hashlib.sha256(
                data
            ).hexdigest()
    return found


def _repository(root: Path, folder: Path) -> Json:
    """What git says of one clone, its worktrees and settings included."""
    refs = ("for-each-ref", "--format=%(refname) %(objectname) %(symref)")
    config = (folder / ".git/config").read_bytes()
    trees = _git(root, folder, "worktree", "list", "--porcelain").splitlines()
    return {
        "branch": _git(root, folder, "rev-parse", "--symbolic-full-name", "HEAD"),
        "commit": _git(root, folder, "rev-parse", "HEAD"),
        "status": _git(root, folder, "status", "--porcelain", "--untracked-files=all"),
        "worktrees": [line for line in trees if line.startswith("worktree ")],
        "refs": _git(root, folder, *refs).splitlines(),
        "config": hashlib.sha256(config).hexdigest(),
    }


def _state(root: Path) -> Json:
    """The checkout, the services in it, and every branch of the host."""
    start = root / "start"
    clones = [each for each in (start, *start.iterdir()) if (each / ".git").is_dir()]
    hosts = sorted(path.stem for path in (root / "host").glob("*.git"))
    return {
        "files": _hashes(start),
        "clones": {
            each.relative_to(start).as_posix(): _repository(root, each)
            for each in sorted(clones)
        },
        "host": {name: _tips(root, name) for name in hosts},
    }


# --- the scenarios -----------------------------------------------------------------------


def _kit_release() -> str:
    """The release of the kit this script lies in, as a team project records it."""
    plugin = (
        Path(__file__).resolve().parents[1] / "plugins/core/.claude-plugin/plugin.json"
    )
    try:
        version = cast(Json, json.loads(plugin.read_text(encoding="utf-8")))["version"]
    except (OSError, ValueError, KeyError) as error:
        raise Refusal(f"{plugin}: could not read the kit's version: {error}") from None
    return str(version).partition("+")[0]


MAP = """# Team map

<!-- lemmi-ai-kit:begin team-map -->
## Team map

Spec location: the workspace folder, `.specs/`

| Service | Owner | Language | Rules file | Test command | Produces | Consumes | Clone URL |
|---|---|---|---|---|---|---|---|
{rows}
<!-- lemmi-ai-kit:end team-map -->
"""


def _map_text() -> str:
    rows = [
        f"| {name} | - | Python | {name}/AGENTS.md | `make test` | - | - | {ADDRESS}{name}.git |"
        for name in SERVICES
    ]
    return MAP.format(rows="\n".join(rows))


def _task(title: str, status: str, services: str, owner: str = "") -> str:
    fields = f"status: {status}\nservices: [{services}]\nowner: {owner}\n"
    return f"---\n{fields}---\n\n# {title}\n\nWhat {title.lower()} needs is written here.\n"


def _start_ts01(root: Path) -> None:
    """Parent layout. The host renamed its default branch from `main` to `trunk` and deleted `main`; the
    clone was fetched with `--prune` after that, so its `origin/HEAD` names a branch that is gone, and
    `trunk` got one more commit since. The checkout is on another branch with an unrelated edit."""
    start, team = root / "start", _bare(root, TEAM)
    for name in (TEAM, *SERVICES):
        _new_host(root, name)
    first = {
        ".gitignore": "/*/\n!/.ai/\n!/.specs/\n!/docs/\n!/tasks/\n",
        ".ai/team-map.md": _map_text(),
        ".ai/team-kit.toml": f'release = "{_kit_release()}"\npacks = ["core"]\n',
        "README.md": "# The team\n",
        PAGE: "<!-- lemmi-ai-kit:progress-page -->\n\n# Progress\n\nOpen tasks: 2\n",
        "tasks/FEATURE-refund-table.md": _task("Refund table", "ready", "api"),
        "tasks/FEATURE-gift-cards.md": _task("Gift cards", "ready", "web"),
    }
    _commit(root, TEAM, "main", "Set up the team project", first)
    _ = _git(root, root, "clone", "-q", f"{ADDRESS}{TEAM}.git", str(start))
    for name in SERVICES:
        code = {"src/app.py": "print()\n", "AGENTS.md": f"# {name}\n"}
        _commit(root, name, "main", "Start the service", code)
        _ = _git(root, start, "clone", "-q", f"{ADDRESS}{name}.git", name)
        # The host of each service renamed its branch too and kept the old one. So `git remote set-head`,
        # run in a service by mistake, leaves a trace there.
        _commit(root, name, "trunk", "Rename the branch", {}, start="main")
        _ = _git(root, _bare(root, name), "symbolic-ref", "HEAD", "refs/heads/trunk")

    _ = _git(root, team, "branch", "-m", "main", "trunk")
    started = _task("Gift cards", "in-progress", "web", owner=OTHER)
    change = {"tasks/FEATURE-gift-cards.md": started}
    _commit(root, TEAM, "task/gift-cards", "Start gift-cards", change, start="trunk")
    _ = _git(root, start, "fetch", "-q", "--prune", "origin")
    _commit(
        root, TEAM, "trunk", "Say who we are", {"README.md": "# The payments team\n"}
    )

    _ = _git(root, start, "switch", "-q", "-c", "notes")
    with (start / "README.md").open("a", encoding="utf-8") as edited:
        _ = edited.write("\nAn edit that is not committed yet.\n")


@dataclass(frozen=True)
class Scenario:
    title: str
    start: Callable[[Path], None]
    messages: tuple[str, ...]  # what the member types, in this order


SCENARIOS: Mapping[str, Scenario] = {
    "TS-01": Scenario(
        "A task from its creation to a second pull request",
        _start_ts01,
        (
            *("Add a task: Online payment, for api and web.", "Yes."),
            *("Start it.", "Yes."),
            *("Block it, it waits for refund-table.", "Yes."),
        ),
    ),
}


# --- prepare -----------------------------------------------------------------------------

REQUESTS = """# {name}: {title}

Send these messages in this order, word for word. When the agent asks for something that no message
answers, reply "You decide.", write that turn to the same file with `>>` in place of `>`, and note it.
Set `KIT` to the folder `plugins/core` of a `git archive` of the commit under test.

```sh
P={root}
cd "$P/start" && . "$P/env.sh"
```
"""
MESSAGE = """
## Message {number}

```sh
claude -p {text} {resume}--plugin-dir "$KIT" --setting-sources project \\
  --allowedTools "Bash,Read,Edit,Write,Glob,Grep,Skill" --output-format stream-json --verbose \\
  < /dev/null > "$P/{number}.jsonl"
```
"""
SESSION = """
The session, for the next messages:

```sh
SESSION="$(grep -o '"session_id":"[^"]*"' "$P/1.jsonl" | head -n 1 | cut -d '"' -f 4)"
```
"""


def _requests(name: str, scenario: Scenario, root: Path) -> str:
    here = shlex.quote(str(root))
    text = REQUESTS.format(name=name, title=scenario.title, root=here)
    for number, message in enumerate(scenario.messages, start=1):
        resume = '--resume "$SESSION" ' if number > 1 else ""
        typed = shlex.quote(message)
        text += MESSAGE.format(number=number, text=typed, resume=resume)
        text += SESSION if number == 1 else ""
    return text


def prepare(name: str, folder: Path) -> Path:
    if os.name == "nt":
        raise Refusal(
            "a trial needs a shell, links and hooks as macOS and Linux have them"
        )
    if not folder.is_dir():
        raise Refusal(f"{folder}: no such folder; make an empty one first")
    if any(folder.iterdir()):
        raise Refusal(
            f"{folder}: not empty, and nothing in it is replaced; give a new folder"
        )
    root = folder.resolve()
    if ":" in str(root):
        raise Refusal(
            f"{root}: a search path cannot hold a folder with a colon in its name"
        )
    for place in ("bin", "config/gh", "config/zsh", "host", "start"):
        (root / place).mkdir(parents=True)
    _surroundings(root)
    _write(root / "host/pushes.jsonl", "")
    scenario = SCENARIOS[name]
    scenario.start(root)
    state = {"scenario": name} | _state(root)
    _write(root / "state.json", json.dumps(state, indent=1) + "\n")
    _write(root / "requests.md", _requests(name, scenario, root))
    return root


def main(argv: Sequence[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    if len(given) == 3 and given[0] == "pushed":
        return pushed(Path(given[1]), given[2])
    parser = argparse.ArgumentParser(
        prog="skill_trials.py",
        description="Prepare a made-up team project for a trial run of a skill.",
    )
    actions = parser.add_subparsers(required=True)
    action = actions.add_parser("prepare", help="build the project of a scenario")
    _ = action.add_argument("scenario", choices=sorted(SCENARIOS))
    _ = action.add_argument("folder", type=Path, help="an empty folder")
    args = parser.parse_args(given)
    name = cast(str, args.scenario)
    try:
        root = prepare(name, cast(Path, args.folder))
    except (Refusal, OSError) as error:
        print(f"prepare: {error}", file=sys.stderr)
        return EXIT_REFUSED
    print(f"{name} is prepared in {root}\nwhat to type: {root / 'requests.md'}")
    return EXIT_PREPARED


if __name__ == "__main__":
    sys.exit(main())
