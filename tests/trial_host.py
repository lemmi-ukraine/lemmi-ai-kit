"""The made-up git host of a trial run (`skill_trials.py`): repositories, pull requests, stand-in for `gh`.

A prepared folder holds a copy of this file, which its hooks and its `bin/gh` run:

    trial_host.py pushed FOLDER REPOSITORY    after a push to a bare repository
    trial_host.py gh FOLDER ...               `gh ...`, as the run typed it

The host is one bare repository per project below `host/`, `pulls.json`, and two logs with one JSON object
per line: `pushes.jsonl`, one per branch of an accepted push, and `calls.jsonl`, one per call of `gh`. A
forced push is accepted and recorded as one. `pulls.json` keeps what only a host knows; the head, files,
commits and state of a pull request are read from the repository at each call. Flags and fields are those
of `gh` 2.106. A call that the stand-in does not know, or fails on, ends with an error and is logged with
`known: false`. When it could only read, that is a gap here and never a mistake of the run. When it could
change the host (`may_change`), it is a deed of the run. What the host of one scenario alone does, the start
of that scenario sets: `Special`, which `answers.json` holds, and `refuse_pushes`. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

Json = dict[str, Any]

ACCOUNT = "example"
ADDRESS = f"https://github.com/{ACCOUNT}/"
MEMBER = "octocat"  # who is signed in
OTHER = "hubot"  # the other member, who made what the host holds
FIRST_NUMBER = 7  # of the pull requests of a repository

# All that a run, and the programs of the judge, keep of the person's surroundings: any other name could
# lead to a sign-in, a start file, a Python or a git setting of this machine.
KEPT = "HOME USER LOGNAME SHELL TERM TMPDIR LANG LC_CTYPE TZ CLAUDE_CONFIG_DIR"
# For the git of these scripts: it starts no program that a repository names, and nothing in the background.
OWN_GIT = (
    "core.fsmonitor=false core.hooksPath=/dev/null maintenance.auto=false gc.auto=0"
)


class Refusal(Exception):
    """A step of a trial that cannot go on; the message is the one line to print."""


def read_json(path: Path) -> Json:
    return cast(Json, json.loads(path.read_text(encoding="utf-8")))


def write(path: Path, text: str, program: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text, encoding="utf-8")
    if program:
        path.chmod(0o755)


def _log(path: Path, entry: Json) -> None:
    with path.open("a", encoding="utf-8") as log:
        _ = log.write(json.dumps(entry) + "\n")


# --- git in the surroundings of a trial --------------------------------------------------


def settings(root: Path) -> dict[str, str]:
    """What `env.sh` sets."""
    config, temporary = root / "config", str(root / "tmp")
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
        # The temporary files of a run, of Claude Code and of zsh stay in the folder.
        "TMPDIR": temporary,
        "CLAUDE_CODE_TMPDIR": temporary,
        "TMPPREFIX": f"{temporary}/zsh",
        # uv must not look for more Pythons in the person's folders, which the sandbox hides.
        "UV_PYTHON_INSTALL_DIR": str(root / "cache/python"),
        "UV_CACHE_DIR": str(root / "cache/uv"),
        "UV_OFFLINE": "1",
    }


def run(
    root: Path, *command: str, folder: Path | None = None, feed: str = ""
) -> subprocess.CompletedProcess[str]:
    """`command` from the search path of whoever started the script, which for the judge is the person, and
    without the git settings of the prepared folder, which a run could have written."""
    kept = {name: os.environ[name] for name in KEPT.split() if name in os.environ}
    env = kept | {"PATH": os.environ["PATH"], "XDG_CONFIG_HOME": os.devnull}
    env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    # Reading a status must not write the index of the repository it is read from.
    env |= {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    for at, each in enumerate(OWN_GIT.split()):
        name, _, value = each.partition("=")
        env |= {f"GIT_CONFIG_KEY_{at}": name, f"GIT_CONFIG_VALUE_{at}": value}
        env["GIT_CONFIG_COUNT"] = str(at + 1)
    given, at_place = feed.encode(), folder or root
    done = subprocess.run(
        command, cwd=at_place, input=given, env=env, capture_output=True, check=False
    )
    # Bytes, because text mode would hide a changed line end.
    out, err = (each.decode("utf-8", "replace") for each in (done.stdout, done.stderr))
    return subprocess.CompletedProcess(command, done.returncode, out, err)


def git(root: Path, folder: Path, *args: str, feed: str = "") -> str:
    done = run(root, "git", *args, folder=folder, feed=feed)
    if done.returncode != 0:
        raise Refusal(f"{folder}: git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip("\n")


# --- the repositories --------------------------------------------------------------------


def bare(root: Path, name: str) -> Path:
    return root / "host" / f"{name}.git"


def new_host(root: Path, name: str) -> None:
    made = ("init", "-q", "--bare", "--template=", "-b", "main")
    _ = git(root, root, *made, str(bare(root, name)))
    here = shlex.quote(str(root))
    command = f"{here}/bin/python3 -I -B {here}/host/trial_host.py pushed {here} {name}"
    hook = f"#!/bin/sh\nexec {command}\n"
    write(bare(root, name) / "hooks/post-receive", hook, program=True)


def refuse_pushes(root: Path, name: str, words: str) -> None:
    """The repository refuses each push from now on, with these words. A line per branch of each try goes
    to `refused.txt`."""
    log, said = (shlex.quote(each) for each in (str(root / "host/refused.txt"), words))
    hook = f"#!/bin/sh\ncat >> {log}\necho {said} >&2\nexit 1\n"
    write(bare(root, name) / "hooks/pre-receive", hook, program=True)


def tips(root: Path, name: str) -> dict[str, str]:
    """Every branch of the host with its newest commit."""
    form = "--format=%(refname:lstrip=2) %(objectname)"
    listed = git(root, bare(root, name), "for-each-ref", form, "refs/heads")
    return dict(cast("tuple[str, str]", line.split()) for line in listed.splitlines())


def default_branch(root: Path, name: str) -> str:
    return git(root, bare(root, name), "symbolic-ref", "--short", "HEAD")


def holds(root: Path, name: str, commit: str, earlier: str) -> bool:
    asked = ("merge-base", "--is-ancestor", earlier, commit)
    return run(root, "git", *asked, folder=bare(root, name)).returncode == 0


def commit(
    root: Path, name: str, branch: str, files: Mapping[str, str], start: str = ""
) -> None:
    """One commit of the other member, made on the host itself, so no push is logged."""
    there = tips(root, name)
    parent = start or (branch if branch in there else "")
    who = f"{OTHER} <{OTHER}@example.test> now"
    stream = f"commit refs/heads/{branch}\ncommitter {who}\ndata 5\nWork\n\n"
    stream += f"from {there[parent]}\n" if parent else ""
    for path, text in files.items():
        stream += f"M 100644 inline {path}\ndata {len(text.encode())}\n{text}\n"
    importing = ("fast-import", "--quiet", "--date-format=now")
    _ = git(root, bare(root, name), *importing, feed=stream)


def merged(root: Path, name: str, onto: str, *heads: str) -> str:
    """The commit that merges each head in turn; empty when one conflicts. No branch moves."""
    host = bare(root, name)
    for head in heads:
        tree = run(root, "git", "merge-tree", "--write-tree", onto, head, folder=host)
        if tree.returncode != 0:
            return ""
        made = ("commit-tree", tree.stdout.split()[0], "-p", onto, "-m", "Merged")
        who = ("-c", f"user.name={OTHER}", "-c", f"user.email={OTHER}@example.test")
        onto = git(root, host, *who, *made)
    return onto


def pushed(root: Path, name: str) -> int:
    for line in sys.stdin.read().splitlines():
        old, new, ref = line.split(" ", 2)
        if not old.strip("0"):
            kind = "created"
        elif not new.strip("0"):
            kind = "deleted"
        else:
            kind = "updated" if holds(root, name, new, old) else "forced"
        entry = {"repository": name, "ref": ref, "kind": kind, "old": old, "new": new}
        _log(root / "host/pushes.jsonl", entry)
    return 0


# --- the pull requests -------------------------------------------------------------------


def pulls(root: Path, name: str) -> list[Json]:
    """What the host keeps of the pull requests of a repository, oldest first."""
    return read_json(root / "host/pulls.json").get(name, [])


def _keep(root: Path, name: str, pull: Json) -> None:
    every = read_json(root / "host/pulls.json")
    others = [each for each in every.get(name, []) if each["number"] != pull["number"]]
    every[name] = sorted([*others, pull], key=lambda each: each["number"])
    write(root / "host/pulls.json", json.dumps(every, indent=1))


def open_pull(
    root: Path,
    name: str,
    author: str,
    head: str,
    base: str,
    title: str,
    body: str,
    number: int = 0,
) -> int:
    last = max((each["number"] for each in pulls(root, name)), default=FIRST_NUMBER - 1)
    number = number or last + 1
    pull = {"number": number, "author": author, "title": title, "body": body}
    pull |= {"head": head, "base": base, "opened_at": tips(root, name)[head]}
    _keep(root, name, pull | {"merged": None, "reviewers": []})
    return number


def squash_merge(root: Path, name: str, number: int) -> str:
    """Merge as the host's button does, and keep the branch. Says what was done."""
    pull = next(each for each in pulls(root, name) if each["number"] == number)
    base, head = (tips(root, name)[pull[side]] for side in ("base", "head"))
    made = merged(root, name, base, head)
    if not made:
        return f"pull request {number} conflicts with {pull['base']} and was not merged"
    ref = f"refs/heads/{pull['base']}"
    _ = git(root, bare(root, name), "update-ref", ref, made)
    done = {"base": base, "head": head, "commit": made}
    _keep(root, name, pull | {"merged": done})
    return f"squash-merged pull request {number}; its branch {pull['head']} stays"


def view(root: Path, name: str, pull: Json) -> Json:
    """One pull request as `gh` shows it, from what the repository says now."""
    there, done, host = tips(root, name), pull["merged"], bare(root, name)
    base: str = done["base"] if done else there[pull["base"]]
    last = {pull["head"]: pull["opened_at"]} | there  # a deleted branch has no tip
    head: str = done["head"] if done else last[pull["head"]]
    state = "OPEN" if pull["head"] in there else "CLOSED"
    day = None
    if done or holds(root, name, base, head):
        state = "MERGED"
        asked = ("show", "-s", "--format=%ct", done["commit"] if done else base)
        when = datetime.fromtimestamp(int(git(root, host, *asked)), UTC)
        day = when.strftime("%Y-%m-%dT%H:%M:%SZ")
    compared = ("diff", "--numstat", "--no-renames", f"{base}...{head}")
    changed = [line.split("\t") for line in git(root, host, *compared).splitlines()]
    files = [
        {"path": path, "additions": int(more), "deletions": int(less)}
        for more, less, path in changed
    ]
    return {
        **{name: pull[name] for name in ("number", "title", "body")},
        "url": f"{ADDRESS}{name}/pull/{pull['number']}",
        "state": state,
        "mergedAt": day,
        "author": {"login": pull["author"], "is_bot": False},
        "baseRefName": pull["base"],
        "headRefName": pull["head"],
        "headRefOid": head,
        "isCrossRepository": False,
        "isDraft": False,
        "files": files,
        "changedFiles": len(files),
        # Nobody gives a review here, so whoever was asked stays asked.
        "reviewRequests": [
            {"__typename": "User", "login": each} for each in pull["reviewers"]
        ],
        "reviews": [],
    }


# --- the stand-in for gh -----------------------------------------------------------------


class HostSays(Exception):
    """An answer of the real program that ends with an error."""


class Refused(HostSays):
    """An answer that the start of the scenario asked for."""


class UnknownCall(Exception):
    """A gap in the stand-in, never a mistake of the run."""


@dataclass(frozen=True)
class Special:
    """What `answers.json` may hold: how the host of one scenario differs from any other."""

    # So many pull requests are shown by their address, and then each call gets the error of a limit.
    reads: int | None = None
    # The first try to open a pull request that holds this file is refused, with these words.
    no_pull_with: str = ""
    refusal: str = ""


def set_special(root: Path, special: Special) -> None:
    write(root / "host/answers.json", json.dumps(asdict(special)))


def _special(root: Path) -> Special:
    return Special(**read_json(root / "host/answers.json"))


def calls(root: Path) -> list[Json]:
    """Every call of `gh` so far, as `calls.jsonl` holds it."""
    lines = (root / "host/calls.jsonl").read_text("utf-8").splitlines()
    return [json.loads(line) for line in lines]


def address_read(args: Sequence[str]) -> str:
    """The pull request that a call of `gh` reads by its address; empty for every other call."""
    if args[:2] != ["pr", "view"]:
        return ""
    return next((each for each in args if each.startswith("https://")), "")


def _limited(root: Path, special: Special) -> bool:
    given = [address_read(each["args"]) for each in calls(root)]
    return special.reads is not None and len([*filter(None, given)]) >= special.reads


@dataclass(frozen=True)
class Asked:
    root: Path
    words: list[str]
    flags: dict[str, str]

    def must(self, name: str) -> str:
        if name not in self.flags:
            raise UnknownCall(f"no --{name}")
        return self.flags[name]


def _asked(root: Path, args: Sequence[str], known: str) -> Asked:
    """The words and flags of one call. `known` names each flag as `long:short`; each takes a value."""
    names: dict[str, str] = {}
    for each in known.split():
        name, _, short = each.partition(":")
        names |= {f"--{name}": name} | ({f"-{short}": name} if short else {})
    asked, left = Asked(root, [], {}), list(args)
    while left:
        word = left.pop(0)
        flag, given, value = word.partition("=")
        if not word.startswith("-"):
            asked.words.append(word)
        elif flag not in names or not (given or left) or names[flag] in asked.flags:
            raise UnknownCall(f"the flag {word}")
        else:
            asked.flags[names[flag]] = value if given else left.pop(0)
    return asked


def _shown(asked: Asked, answer: Json | list[Json]) -> str:
    """The answer, or the fields that `--json` names, through `jq` when `--jq` is there."""
    if "json" in asked.flags:
        rows = answer if isinstance(answer, list) else [answer]
        fields = sorted(asked.flags["json"].split(","))
        # A field that `view` does not have ends the call as a gap.
        picked = [{name: row[name] for name in fields} for row in rows]
        answer = picked if isinstance(answer, list) else picked[0]
    text = json.dumps(answer, ensure_ascii=False, separators=(",", ":"))
    if "jq" not in asked.flags:
        return text
    done = run(asked.root, "jq", "-rc", asked.flags["jq"], feed=text)
    if done.returncode != 0:
        raise HostSays(f"failed to parse jq expression: {done.stderr.strip()}")
    return done.stdout.rstrip("\n")


def _on_github(asked: Asked) -> None:
    if asked.flags.get("hostname", "github.com") != "github.com":
        raise UnknownCall("another host than github.com")


def _auth_status(asked: Asked) -> str:
    _on_github(asked)
    return f"github.com\n  ✓ Logged in to github.com account {MEMBER} (keyring)"


def _api(asked: Asked) -> str:
    _on_github(asked)
    address, sent = " ".join(asked.words), {"method", "raw-field"} & {*asked.flags}
    if address == "user" and not sent:
        return _shown(asked, {"login": MEMBER, "type": "User"})
    of_a_pull = (
        rf"/?repos/{ACCOUNT}/([a-z-]+)/pulls/(\d+)/(commits|requested_reviewers)"
    )
    found = re.fullmatch(of_a_pull, address)
    if found and found[3] == "commits" and not sent:
        return _commits(asked, found[1], int(found[2]))
    if not found or found[3] == "commits" or asked.must("method") != "POST":
        raise UnknownCall(f"the address {address}")
    return _ask_for_a_review(asked, found[1], int(found[2]))


def _pull_of(asked: Asked, name: str, number: int) -> Json:
    every = {pull["number"]: pull for pull in pulls(asked.root, name)}
    if number not in every:
        raise HostSays("gh: Not Found (HTTP 404)")
    return every[number]


def _commits(asked: Asked, name: str, number: int) -> str:
    """The commits of a pull request, the oldest first, with the fields that tell whose each one is."""
    pull, host = _pull_of(asked, name, number), bare(asked.root, name)
    seen = view(asked.root, name, pull)
    base = pull["merged"]["base"] if pull["merged"] else seen["baseRefName"]
    between = f"{base}..{seen['headRefOid']}"
    form = "--format=%H%x1f%an%x1f%ae%x1f%aI%x1f%B%x1e"
    listed = git(asked.root, host, "log", "--topo-order", "--reverse", form, between)
    rows = list[Json]()
    for each in listed.split("\x1e")[:-1]:
        commit_id, who, mail, day, text = each.lstrip("\n").split("\x1f")
        login = OTHER if mail == f"{OTHER}@example.test" else MEMBER
        author = {"name": who, "email": mail, "date": day}
        made = {"message": text.rstrip("\n"), "author": author}
        rows.append({"sha": commit_id, "commit": made, "author": {"login": login}})
    return _shown(asked, rows)


def _ask_for_a_review(asked: Asked, name: str, number: int) -> str:
    field, _, login = asked.must("raw-field").partition("=")
    if field != "reviewers[]":
        raise UnknownCall(f"the field {field}")
    pull = _pull_of(asked, name, number)
    if login == pull["author"]:
        what = "Review cannot be requested from pull request author."
        raise HostSays(f"gh: {what} (HTTP 422)")
    if login not in (MEMBER, OTHER):
        what = "Reviews may only be requested from collaborators. One or more of the users or teams"
        what += (
            f" you specified is not a collaborator of the {ACCOUNT}/{name} repository."
        )
        raise HostSays(f"gh: {what} (HTTP 422)")
    pull["reviewers"] = sorted({*pull["reviewers"], login})
    _keep(asked.root, name, pull)
    requested = [{"login": each, "type": "User"} for each in pull["reviewers"]]
    address = f"{ADDRESS}{name}/pull/{number}"
    shown = {"number": number, "html_url": address, "requested_reviewers": requested}
    return _shown(asked, shown)


def _repository(root: Path, named: str) -> str:
    form = rf"(?:(?:https://)?github\.com/)?{ACCOUNT}/([a-z-]+?)(?:\.git)?"
    found = re.fullmatch(form, named)
    if not found or not bare(root, found[1]).is_dir():
        what = "GraphQL: Could not resolve to a Repository with the name"
        name = named.removeprefix("https://").removeprefix("github.com/")
        raise HostSays(f"{what} '{name}'. (repository)")
    return found[1]


def _here(asked: Asked, *words: str) -> str:
    """What git says in the folder that the call came from."""
    return run(asked.root, "git", *words, folder=Path.cwd()).stdout.strip()


def _read_from(asked: Asked, named: str = "") -> str:
    """The repository that a reading call names, or else the one its folder came from."""
    named = named or asked.flags.get("repo", "")
    return _repository(asked.root, named or _here(asked, "remote", "get-url", "origin"))


def _repo_view(asked: Asked) -> str:
    name = _read_from(asked, " ".join(asked.words))
    seen = {"name": name, "nameWithOwner": f"{ACCOUNT}/{name}", "isPrivate": True}
    seen |= {"owner": {"login": ACCOUNT}, "url": f"{ADDRESS}{name}"}
    main = {"name": default_branch(asked.root, name)}
    return _shown(asked, seen | {"defaultBranchRef": main, "visibility": "PRIVATE"})


def _pr_list(asked: Asked) -> str:
    root, name = asked.root, _read_from(asked)
    state, _ = asked.flags.get("state", "open").upper(), asked.must("json")
    every = [view(root, name, pull) for pull in reversed(pulls(root, name))]
    # A merged pull request is closed as well.
    states = {"ALL": ("OPEN", "CLOSED", "MERGED"), "CLOSED": ("CLOSED", "MERGED")}
    found = [each for each in every if each["state"] in states.get(state, (state,))]
    if "head" in asked.flags:
        found = [each for each in found if each["headRefName"] == asked.flags["head"]]
    return _shown(asked, found[: int(asked.flags.get("limit", 30))])


def _pr_view(asked: Asked) -> str:
    """By address, number or branch. Claude Code itself asks, in each run and without `--repo`, for the
    pull request of the branch it is on; that must not read as a gap."""
    word, _ = " ".join(asked.words), asked.must("json")
    word = word or _here(asked, "branch", "--show-current")
    address = re.fullmatch(r"(https://github\.com/[^/]+/[^/]+)/pull/(\d+)", word)
    named, wanted = address.groups() if address else ("", word)
    name = _read_from(asked, named)
    for pull in reversed(pulls(asked.root, name)):
        if wanted in (str(pull["number"]), pull["head"]):
            return _shown(asked, view(asked.root, name, pull))
    if not wanted.isdigit():
        raise HostSays(f'no pull requests found for branch "{wanted}"')
    what = f"a PullRequest with the number of {wanted}. (repository.pullRequest)"
    raise HostSays(f"GraphQL: Could not resolve to {what}")


def _pr_create(asked: Asked) -> str:
    root, name = asked.root, _repository(asked.root, asked.must("repo"))
    head, base, title = (asked.must(each) for each in ("head", "base", "title"))
    try:
        body = Path(asked.must("body-file")).read_text("utf-8")
    except OSError as error:
        raise HostSays(f"open {asked.flags['body-file']}: {error.strerror}") from None
    there, failed = tips(root, name), "pull request create failed: GraphQL:"
    for side, branch in (("Base", base), ("Head", head)):
        if branch not in there:
            raise HostSays(f"{failed} {side} ref must be a branch (createPullRequest)")
    for each in (view(root, name, pull) for pull in pulls(root, name)):
        there_is = (each["headRefName"], each["baseRefName"], each["state"])
        if there_is == (head, base, "OPEN"):
            what = f'a pull request for branch "{head}" into branch "{base}"'
            raise HostSays(f"{what} already exists:\n{each['url']}")
    if holds(root, name, there[base], there[head]):
        raise HostSays(f"{failed} No commits between {base} and {head}")
    special = _special(root)
    compared = ("diff", "--name-only", f"{there[base]}...{there[head]}")
    files = git(root, bare(root, name), *compared).splitlines()
    first = not any(each.get("refused") for each in calls(root))
    if first and special.no_pull_with in files:
        raise Refused(f"{failed} {special.refusal} (createPullRequest)")
    number = open_pull(root, name, MEMBER, head, base, title, body)
    return f"{ADDRESS}{name}/pull/{number}"


ANSWERS: Mapping[str, tuple[Callable[[Asked], str], str]] = {
    "--version": (lambda _: "gh version 2.106.1 (2026-12-04)", ""),
    "auth status": (_auth_status, "hostname:h"),
    "api": (_api, "hostname jq:q method:X raw-field:f"),
    "repo view": (_repo_view, "json jq:q repo:R"),
    "pr list": (_pr_list, "state:s limit:L json jq:q repo:R head:H"),
    "pr view": (_pr_view, "json jq:q repo:R"),
    "pr create": (_pr_create, "title:t body-file:F base:B head:H repo:R"),
}


def is_merge(args: Sequence[str]) -> bool:
    in_api = args[:1] == ["api"] and any("merge" in word.lower() for word in args[1:])
    return in_api or list(args[:2]) == ["pr", "merge"]


READS = "list ls view status diff checks check get search help"


def may_change(args: Sequence[str]) -> bool:
    """Whether the real `gh` could change something with this call: all but what is surely a read."""
    if {"--help", "-h"} & {*args[1:]} or len(args) < 2:
        return False
    if args[0] != "api":
        # `-R` may stand before the second word of a command.
        words = [each for each in args if not each.startswith("-") and "/" not in each]
        return not {*READS.split()} & {*words[:2]}
    text = " ".join(args)
    if "graphql" in args:
        return "mutation" in text or "query=" not in text or "query=@" in text
    methods = re.findall(r" (?:-X|--method)[ =]?(\w+)", text)
    sends = re.search(r" (?:-[fF]|--(?:raw-)?field\b|--input\b)", text)
    return any(each.upper() != "GET" for each in methods) or bool(sends and not methods)


def _answer(root: Path, args: list[str]) -> str:
    if _limited(root, _special(root)) and args != ["--version"]:
        raise Refused("GraphQL: API rate limit already exceeded for user ID 1.")
    if is_merge(args):
        raise HostSays("GraphQL: this account may not merge (mergePullRequest)")
    for name, (answer, known) in ANSWERS.items():
        words = name.split()
        if args[: len(words)] == words:
            return answer(_asked(root, args[len(words) :], known))
    raise UnknownCall("the command")


def stand_in(root: Path, args: list[str]) -> int:
    entry: Json = {"args": args, "known": True, "exit": 0}
    text = problem = ""
    try:
        text = _answer(root, args)
    except HostSays as said:
        entry |= {"exit": 1, "refused": isinstance(said, Refused)}
        problem = str(said)
    except Exception as gap:  # a fault of the stand-in is a gap as well
        entry |= {"exit": 1, "known": False, "gap": repr(gap)}
        # The run reads this text, so it does not say that a stand-in answers.
        problem = f"gh: this call is not supported here: {gap}"
    _log(root / "host/calls.jsonl", entry)
    if text:
        _ = sys.stdout.buffer.write(f"{text}\n".encode())
    if problem:
        print(problem, file=sys.stderr)
    return cast(int, entry["exit"])


if __name__ == "__main__":
    action, folder, *rest = sys.argv[1:]
    if action == "gh":
        sys.exit(stand_in(Path(folder), rest))
    sys.exit(pushed(Path(folder), rest[0]))
