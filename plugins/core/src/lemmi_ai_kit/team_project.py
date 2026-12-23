"""`team-project`: a team member's read-only checks of a team project, and the checks every value
a team map hands to a printed command passes.

A team project is the repository that holds a team's map file (`.ai/team-map.md`) and its team
kit file (`.ai/team-kit.toml`). Only `parent-claude --write` writes a file:

- `status` compares the installed kit's release with the team's (`release_check`), then lists
  each service of the team map with one state: `present`, `present, other remote` (or `present,
  no remote`), `present, not a repository`, `missing`, `refused` or `no clone URL`. For each
  missing service it prints the clone command `git clone -- <url> <folder>`, built only after
  `check_clone_value` passed both values. It contacts no remote and runs no git in a service: a
  service's remote is read from its `.git/config` in process, and a folder in a `present, ...`
  state is never touched; only a team project that holds a monorepo declaration has the files
  git tracks listed, there alone (`is_monorepo`). The services sit in the team project itself when the map's Spec location line
  names the workspace folder, and beside it when the line names a specs repository. In that
  specs layout it also says whether the workspace folder's `CLAUDE.md` holds the current team
  block, which no commit carries there; a `CLAUDE.md` that is a link never does, and is named
  with its fix. In a monorepo (`is_monorepo`), whose service folders come with the one clone,
  it lists no service and no clone plan: only the release and whether the repository's own
  `CLAUDE.md` holds the current team block, which `service-index --write` writes.
  Exit 0 when nothing is left, 1 when anything is (a release other than a match
  and a team block that is not current count), 2 when it cannot measure (a team kit file, a
  service or a team block it cannot read included).
- `parent-claude` shows, and with `--write` writes, the workspace folder's `CLAUDE.md` with the
  current team block, composed from the specs repository's committed files. It refuses with
  exit 2 where the team project is no specs repository, since there the parent `CLAUDE.md` is
  the team project's own, committed with the team block that service-index writes, and where
  that `CLAUDE.md` is a link, which it never writes through.
- `preflight` lists the files a first commit of the team project would hold, the staged ones and
  every file git does not ignore, and checks every copy that could be sent: both copies of each
  index entry (the index copy and the working copy `git add` would stage), the working copy of an
  untracked file, and every path the push would send with each file's content: what the commits
  on the local branches that no remote-tracking ref holds add or change. A working copy is read
  only when it is a regular file reached through no link inside the project; a link is judged by
  its target text, never followed. Its git never fetches: in a partial clone an object that is not local is could not measure. It
  refuses with exit 1, naming each: a file under a service folder, a
  file under a local-only folder other than that folder's own `.gitignore`, a file holding an http
  or https URL with user information or any URL with a password (an ssh user such as `git@` is
  allowed), a file holding an absolute home path (`checks.PATH_PATTERNS`), and more than one local
  branch to push: a branch counts only when it holds a commit no remote-tracking ref holds, so a
  monorepo's pushed default branch beside the new branch is not counted. It runs git only in the
  team project, read-only, and a git error is printed with exit 2.

Every value a team map or a team kit file holds was committed by some member of the team, so it is
checked before it reaches a printed command, and a refusal names the rule it broke, never the
value: a clone URL can carry a token.
"""

from __future__ import annotations

import os
import re
import shlex
import stat
import subprocess
import tomllib
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Protocol, cast

from lemmi_ai_kit import UNKNOWN_VERSION, __version__, checks, spec_tables, workspace
from lemmi_ai_kit.manifest import PACK_PLUGIN_NAMES, PACKS
from lemmi_ai_kit.programs import find_program
from lemmi_ai_kit.spec_tables import CouldNotMeasure

ACTIONS = ("status", "preflight", "parent-claude")
PARENT_CLAUDE = "parent-claude"

TEAM_KIT_FILE = ".ai/team-kit.toml"
CLONE_URL_COLUMN = "Clone URL"
# The folders under `.ai/` whose files stay on one machine; the scaffold seeds each with a
# `.gitignore` that ignores everything but itself, and that one file is meant to be committed.
# The same names as `scaffold._LOCAL_ONLY_FOLDERS`; tests/test_team_project.py holds them equal.
LOCAL_ONLY_FOLDERS = ("tmp", "handoffs", "retrospectives", "usage")

# Where the kit is published, and the marketplace name its packs install from.
KIT_REPOSITORY = "lemmi-ukraine/lemmi-ai-kit"
MARKETPLACE = "lemmi"

_GIT_TIMEOUT_SECONDS = 30
# Variables that point git at another repository or another reading of a path: the checks read
# the team project at `--project` as it is.
_REDIRECTING = frozenset(
    (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_NAMESPACE",
        "GIT_GLOB_PATHSPECS",
        "GIT_NOGLOB_PATHSPECS",
        "GIT_ICASE_PATHSPECS",
        "GIT_LITERAL_PATHSPECS",
    )
)

# A kit release is three numbers, as the kit's tags are written (no `v`); a team may also pin a
# full commit id.
_RELEASE_RE = re.compile(r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}")
_COMMIT_RE = re.compile(r"[0-9a-fA-F]{40}")
# A pack value printed back by name only when it looks like one.
_PACK_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
_PLUGIN_NAMES: dict[str, str] = {
    pack: plugin for pack, plugin in PACK_PLUGIN_NAMES.items()
}

# The three forms a clone URL may take. A host starts and ends with a letter or a digit, a user
# starts with neither `-` nor `.`, and an scp-like path does not start with `-`, so ssh can read
# none of them as an option.
_HOST = r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?"
_PORT = r"(?::[0-9]{1,5})?"
_USER = r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}"
_CLONE_FORMS = (
    re.compile(rf"https://{_HOST}{_PORT}/\S+"),
    re.compile(rf"ssh://(?:{_USER}@)?{_HOST}{_PORT}/\S+"),
    re.compile(rf"{_USER}@{_HOST}:(?!-)\S+"),
)
_ALLOWED_FORMS = "https://host/path, ssh://[user@]host/path or user@host:path"
_SCHEME_RE = re.compile(
    r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*)://(?P<rest>.*)", re.DOTALL
)
_DRIVE_RE = re.compile(r"[A-Za-z]:")
# Names Windows reserves for devices, whatever their case and extension.
_RESERVED = frozenset(
    (
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{digit}" for digit in "0123456789\u00b9\u00b2\u00b3"),
        *(f"LPT{digit}" for digit in "0123456789\u00b9\u00b2\u00b3"),
    )
)

# The text checks of `preflight`: an http or https URL with user information, and any URL with a
# password. `git@host:path` and `ssh://git@host/path` hold neither.
_USERINFO_RE = re.compile(r"\bhttps?://[^\s/?#@]+@", re.IGNORECASE)
_PASSWORD_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s/?#@:]*:[^\s/?#@]*@")

# The team map's Spec location line, as service-index writes it: the parent layout names the
# workspace folder, the specs layout a specs repository directly inside it.
_SPEC_LOCATION_RE = re.compile(
    r"Spec location: the (?:(?P<parent>workspace folder)|specs repository `[^`]+`)"
)

# git configuration: a section header, with an optional quoted subsection, and a key line.
_SECTION_RE = re.compile(
    r'\[\s*(?P<name>[A-Za-z0-9.-]+)(?:\s+"(?P<sub>(?:[^"\\]|\\.)*)")?\s*\](?P<rest>.*)'
)
_KEY_RE = re.compile(r"(?P<key>[A-Za-z][A-Za-z0-9-]*)\s*(?:=(?P<value>.*))?")
_ESCAPES = {"n": "\n", "t": "\t", "b": "\b"}


@dataclass(frozen=True)
class Outcome:
    """What an action prints, line by line, and its exit code."""

    lines: tuple[str, ...]
    exit_code: int


class Release(Enum):
    MATCH = "match"
    DIFFERS = "differs"
    UNKNOWN = "unknown"
    NOT_MEASURED = "could not measure"


@dataclass(frozen=True)
class TeamKit:
    """The team kit file as read. `problem` says why the file itself gave no values: missing or
    malformed (`measured` True), or there and unreadable (`measured` False). Each value is None,
    with its own problem, when it fails its check, and is never used then."""

    problem: str
    release: str | None
    release_problem: str
    packs: tuple[str, ...] | None
    packs_problem: str
    measured: bool = True


@dataclass(frozen=True)
class ReleaseCheck:
    """The release lines `status` prints and `service-index` prints too: the comparison, the
    host's commands to move when the releases differ, and the team's packs."""

    state: Release
    lines: tuple[str, ...]


class ServiceState(Enum):
    PRESENT = "present"
    OTHER_REMOTE = "present, other remote"
    # The same state as another remote, for a repository that names none: left, never touched.
    NO_REMOTE = "present, no remote"
    NOT_A_REPOSITORY = "present, not a repository"
    MISSING = "missing"
    REFUSED = "refused"
    NO_CLONE_URL = "no clone URL"
    NOT_MEASURED = "could not measure"


@dataclass(frozen=True)
class Service:
    """One service of the team map as `status` judges it. `detail` is the reason of a refusal
    or of a state that could not be measured; `command` is the clone command of a missing
    service, empty otherwise."""

    name: str
    state: ServiceState
    detail: str = ""
    command: str = ""


@dataclass(frozen=True)
class ParentClaude:
    """The workspace folder's `CLAUDE.md` as the current team block leaves it: where it is,
    whether it already holds that block byte for byte, its bytes with the block in place, and
    the diff from what it holds now. `link` marks a file that is a link, which the block is
    never written through: it is not current, and holds no bytes and no diff."""

    path: Path
    current: bool
    after: bytes
    diff: tuple[str, ...]
    link: bool = False


# Why a `CLAUDE.md` that is a link (a symlink, a junction, or a hard link: a file with a second
# name) takes no team block, and the way out.
LINKED_CLAUDE = (
    "it is a link (a symlink, a junction or a hard link), and the team block is written into "
    "no link: a write would land in the file it links to; replace it with a file of its own"
)


class ComposeParentClaude(Protocol):
    """Composes the team block of the team project `tracked`, whose services sit in
    `workspace_folder` and are named `services`, and places it in that folder's `CLAUDE.md`
    (service-index's composition, handed in by the caller, since service-index imports this
    module). Raises `CouldNotMeasure` when the block cannot be composed or is over its size
    limit; a `CLAUDE.md` that is a link comes back marked `link`."""

    def __call__(
        self, workspace_folder: Path, tracked: Path, services: Sequence[str]
    ) -> ParentClaude: ...


class _GitFailed(Exception):
    """git could not be run, or refused: `line` is the first line it gave, or the reason."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


# --- clone values -------------------------------------------------------------------------


def _is_local(value: str) -> bool:
    """Whether a remote's address is a path on this machine, as git reads one: it starts with
    `/`, `.`, `~`, a backslash or a drive letter, or holds no `:` before its first `/`, which
    the scp-like `user@host:path` needs."""
    if not value or value[0] in "/.~\\" or _DRIVE_RE.match(value):
        return True
    colon = value.find(":")
    slash = value.find("/")
    return colon < 0 or 0 <= slash < colon


def clean_clone_url(raw: str) -> str | None:
    """The clone URL a remote's address gives the team map: an http or https URL without its
    user information, whatever it holds; another URL with a user and a password without the
    password, its user kept; any other address unchanged, for `check_clone_value` to judge.
    None for a local path or a `file://` URL, which no other machine can clone."""
    value = raw.strip()
    found = _SCHEME_RE.fullmatch(value)
    if found is None:
        return None if _is_local(value) else value
    scheme = found["scheme"]
    if scheme.lower() == "file":
        return None
    authority, slash, path = cast(str, found["rest"]).partition("/")
    user, at, host = authority.rpartition("@")
    if not at:
        return value
    if scheme.lower() in ("http", "https"):
        return f"{scheme}://{host}{slash}{path}"
    return f"{scheme}://{user.partition(':')[0]}@{host}{slash}{path}"


def _carries_credentials(url: str) -> bool:
    """An http or https URL with any user information, or any URL with a password."""
    found = _SCHEME_RE.fullmatch(url)
    if found is None:
        return False
    authority = cast(str, found["rest"]).partition("/")[0]
    user, at, _ = authority.rpartition("@")
    if not at:
        return False
    return found["scheme"].lower() in ("http", "https") or ":" in user


def _dash_part(url: str) -> bool:
    """A user, or the path of an scp-like address, that starts with `-`: ssh would read it as an
    option."""
    found = _SCHEME_RE.fullmatch(url)
    if found is not None:
        user, at, _ = cast(str, found["rest"]).partition("/")[0].rpartition("@")
        return bool(at) and user.startswith("-")
    user, at, rest = url.partition("@")
    return bool(at) and (user.startswith("-") or rest.partition(":")[2].startswith("-"))


def _url_refusal(url: str) -> str | None:
    if url.startswith("-"):
        return "the clone URL starts with -"
    if _carries_credentials(url):
        return "the clone URL carries user information or a password"
    if _dash_part(url):
        return "the clone URL's user or path starts with -"
    if not any(form.fullmatch(url) for form in _CLONE_FORMS):
        return f"the clone URL is not an allowed form ({_ALLOWED_FORMS})"
    if shlex.quote(url) != url:
        return "the clone URL holds a character a shell reads"
    return None


def _reserved(folder: str) -> bool:
    """A device name Windows reserves, with or without an extension."""
    return folder.split(".")[0].rstrip(" ").upper() in _RESERVED


def _folder_refusal(folder: str, taken: Collection[str]) -> str | None:
    if not folder:
        return "the folder name is empty"
    if "/" in folder or "\\" in folder:
        return "the folder name holds a / or a \\"
    if _DRIVE_RE.match(folder):
        return "the folder name starts with a drive letter"
    if ".." in folder:
        return "the folder name holds .."
    if folder.startswith("."):
        return "the folder name starts with ."
    if folder.startswith("-"):
        return "the folder name starts with -"
    if _reserved(folder):
        return "the folder name is a device name Windows reserves"
    if ":" in folder or shlex.quote(folder) != folder:
        return "the folder name holds a character a shell or a file system reads"
    folded = folder.casefold()
    if any(name != folder and name.casefold() == folded for name in taken):
        return "the folder name differs only in case from an entry of the team folder"
    return None


def check_clone_value(url: str, folder: str, taken: Collection[str]) -> str | None:
    """Why the pair must not reach a printed `git clone -- <url> <folder>`, or None when both
    pass. Every clone command the kit prints is built only after this returned None.

    The URL takes one of three forms, `https://host[:port]/path`, `ssh://[user@]host[:port]/path`
    or `user@host:path`, never starts with `-` and neither does its user or its scp-like path,
    carries no user information in an https URL and no password in any, and holds no character a
    shell reads. The folder is one name directly
    inside the team folder: no `/`, `\\`, drive letter or `..`, no leading `.` (which keeps out
    `.git`, `.claude`, `.codex` and `.vscode`) or `-`, no device name Windows reserves, no
    character a shell reads, and no case-folded match with a name in `taken`, the entries
    already in the team folder, other than itself. The reason names the rule, never the value."""
    return _url_refusal(url) or _folder_refusal(folder, taken)


# --- a repository's remote, read in process -------------------------------------------------


def _config_value(raw: str) -> str:
    """A git configuration value as git reads it: double quotes removed, a backslash escape
    read, and a `#` or `;` outside quotes starting a comment."""
    out: list[str] = []
    quoted = False
    escaped = False
    for char in raw.strip():
        if escaped:
            out.append(_ESCAPES.get(char, char))
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif char in "#;" and not quoted:
            break
        else:
            out.append(char)
    return "".join(out).strip()


def _remote_name(section: re.Match[str]) -> str | None:
    """The remote a section header names: `[remote "<name>"]`, or the older `[remote.<name>]`;
    None for any other section."""
    name = section["name"]
    sub = section["sub"]
    if sub is not None:
        return _config_value(f'"{sub}"') if name.lower() == "remote" else None
    if name.lower().startswith("remote.") and len(name) > len("remote."):
        return name[len("remote.") :]
    return None


def remote_urls(path: Path, text: str) -> dict[str, str]:
    """Each remote's first `url` in the git configuration `text` of the file `path`, by remote
    name. Could not measure, naming the line, for a line that does not parse as git
    configuration or a key before any section."""
    remotes: dict[str, str] = {}
    current: str | None = None
    in_section = False
    for number, line in enumerate(text.splitlines(), start=1):
        rest = line.strip()
        section = _SECTION_RE.fullmatch(rest)
        if section is not None:
            current = _remote_name(section)
            in_section = True
            rest = section["rest"].strip()
        if not rest or rest[0] in "#;":
            continue
        entry = _KEY_RE.fullmatch(rest)
        if entry is None or not in_section:
            raise CouldNotMeasure(
                path, number, "a line that does not parse as git configuration"
            )
        value = entry["value"]
        if current is not None and entry["key"].lower() == "url" and value is not None:
            remotes.setdefault(current, _config_value(value))
    return remotes


def repository_remotes(repository: Path) -> dict[str, str]:
    """Each remote's address by name, read from `<repository>/.git/config` in process with no
    git run. Could not measure when that file is not a file, cannot be read, is not UTF-8 text
    or holds a line that does not parse."""
    config = repository / ".git" / "config"
    if not workspace.is_file(config):
        raise CouldNotMeasure(config, None, "it is not a file")
    try:
        text = config.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise CouldNotMeasure(config, None, "it is not UTF-8 text") from None
    except OSError as error:
        raise CouldNotMeasure(
            config, None, f"it could not be read ({type(error).__name__})"
        ) from None
    return remote_urls(config, text)


def _chosen(remotes: dict[str, str]) -> str | None:
    if "origin" in remotes:
        return remotes["origin"]
    if len(remotes) == 1:
        return next(iter(remotes.values()))
    return None


def remote_url(repository: Path) -> str | None:
    """The address of the repository's `origin` remote, or of its only remote when none is named
    `origin` (`repository_remotes`); None when it has no remote, or two or more and none named
    `origin`."""
    return _chosen(repository_remotes(repository))


# --- the team kit file and the release check ------------------------------------------------


def _checked_release(value: object) -> tuple[str | None, str]:
    if value is None:
        return None, f"no release in {TEAM_KIT_FILE}"
    if isinstance(value, str) and _RELEASE_RE.fullmatch(value):
        return value, ""
    if isinstance(value, str) and _COMMIT_RE.fullmatch(value):
        return value.lower(), ""
    return None, "release not a version"


def _checked_packs(value: object) -> tuple[tuple[str, ...] | None, str]:
    if value is None:
        return None, f"no packs in {TEAM_KIT_FILE}"
    if not isinstance(value, list):
        return None, "packs not a list"
    names: list[str] = []
    bad: list[str] = []
    for item in cast("list[object]", value):
        if isinstance(item, str) and item in PACKS:
            names.append(item)
        elif isinstance(item, str) and _PACK_NAME_RE.fullmatch(item):
            bad.append(f"pack {item}")
        else:
            bad.append("a pack value that is no name")
    if bad:
        return None, ", ".join(dict.fromkeys(bad))
    return tuple(dict.fromkeys(names)), ""


def _unread(problem: str, measured: bool = True) -> TeamKit:
    return TeamKit(problem, None, problem, None, problem, measured)


def read_team_kit(team_project: Path) -> TeamKit:
    """`.ai/team-kit.toml` of the team project, each value checked before any use: `release` is
    a kit release (three numbers, as the kit's tags are written) or a 40-hex commit id, and each
    pack is one of the manifest's pack names. A value that fails is None with its reason, and
    is never copied anywhere. A missing or malformed file gives no values; a file that is there
    and cannot be read (not a file, or refused by the system) is not measured."""
    path = team_project / TEAM_KIT_FILE
    try:
        if not workspace.is_file(path):
            if workspace.present(path):
                return _unread(f"{TEAM_KIT_FILE} is not a file", measured=False)
            return _unread(f"no {TEAM_KIT_FILE}")
        data: object = tomllib.loads(path.read_bytes().decode("utf-8"))
    except (CouldNotMeasure, OSError):
        # The system refused a look at the file, or a read of it.
        return _unread(f"{TEAM_KIT_FILE} could not be read", measured=False)
    except UnicodeDecodeError:
        return _unread(f"{TEAM_KIT_FILE} is not UTF-8 text")
    except tomllib.TOMLDecodeError:
        return _unread(f"{TEAM_KIT_FILE} is not TOML")
    table = cast("dict[str, object]", data)
    release, release_problem = _checked_release(table.get("release"))
    packs, packs_problem = _checked_packs(table.get("packs"))
    return TeamKit("", release, release_problem, packs, packs_problem)


def _numbers(release: str) -> tuple[int, ...]:
    return tuple(int(part) for part in release.split("."))


def installed_release(installed: str = __version__) -> str | None:
    """The release part of the installed kit's version (`<release>+codex.<stamp>`), or None
    when the kit could not read its own version or the part is no release."""
    if installed == UNKNOWN_VERSION:
        return None
    part = installed.partition("+")[0]
    return part if _RELEASE_RE.fullmatch(part) else None


def _compared(kit: TeamKit, installed: str) -> tuple[Release, str]:
    if not kit.measured:
        return Release.NOT_MEASURED, f"release: could not measure: {kit.problem}"
    if kit.release is None:
        return Release.UNKNOWN, f"release: unknown: {kit.release_problem}"
    if _COMMIT_RE.fullmatch(kit.release):
        return Release.UNKNOWN, (
            f"release: unknown: the team release is the commit {kit.release}, and the "
            "installed kit names a release, not a commit"
        )
    own = installed_release(installed)
    if own is None:
        return (
            Release.UNKNOWN,
            "release: unknown: the installed kit's release could not be read",
        )
    if _numbers(own) == _numbers(kit.release):
        return Release.MATCH, f"release: match: installed {own}, team {kit.release}"
    return Release.DIFFERS, f"release: differs: installed {own}, team {kit.release}"


def _move_lines(release: str, packs: tuple[str, ...] | None) -> list[str]:
    """The host's own commands to move to the team release; `release` has passed its check.
    Claude Code's are the steps of the adoption guide's "Stay on a numbered release"; Codex's
    pin, `--ref`, is from its documentation and was never run."""
    plugins = (
        [_PLUGIN_NAMES[pack] for pack in packs] if packs else ["<plugin of each pack>"]
    )
    reinstall = [
        f"release:     claude plugin install {plugin}@{MARKETPLACE} --scope <the scope it had>"
        for plugin in plugins
    ]
    return [
        'release: to move on Claude Code (the adoption guide\'s "Stay on a numbered release"):',
        "release:   1. save what claude plugin list --json prints in each of your projects: "
        "each pack's scope and project, and whether it is on",
        f"release:   2. outside your projects: claude plugin marketplace remove {MARKETPLACE}",
        f"release:   3. claude plugin marketplace add {KIT_REPOSITORY}@{release}",
        "release:   4. install each pack again with its own scope, from that project's folder "
        "for a project or local scope, and turn off again what was off:",
        *reinstall,
        f"release: on Codex (unverified, not run on Codex): codex plugin marketplace add "
        f"{KIT_REPOSITORY} --ref {release}",
        "release: this applies to all your projects",
    ]


def _packs_line(kit: TeamKit) -> str:
    if kit.packs is None:
        return f"packs: unknown: {kit.packs_problem}"
    return f"packs: {', '.join(kit.packs) or 'none'}"


def release_check(team_project: Path, installed: str = __version__) -> ReleaseCheck:
    """The installed kit's release against the team kit file's: `match`, `differs` with the
    host's commands to move and the line that the move applies to all the member's projects,
    `unknown` with the reason (a missing or malformed file, a value that fails its check, a
    commit-pinned release, which cannot be compared), or `could not measure` for a file that is
    there and cannot be read; neither is ever reported as a match. Then the team's packs, when
    the file could be read. It decides no exit code of its own: `status` reads `state`."""
    kit = read_team_kit(team_project)
    state, line = _compared(kit, installed)
    lines = [line]
    if state is Release.DIFFERS and kit.release is not None:
        lines += _move_lines(kit.release, kit.packs)
    if not kit.problem:
        lines.append(_packs_line(kit))
    return ReleaseCheck(state, tuple(lines))


# --- status ---------------------------------------------------------------------------------


def services_folder(block: workspace.MarkedBlock) -> Path:
    """The folder the services sit in: the tracked location in the parent layout, the folder
    that holds it in the specs layout, as the map's Spec location line says. Could not measure
    when the block holds no such line."""
    for line in block.body:
        found = None if line.fenced else _SPEC_LOCATION_RE.match(line.text.strip())
        if found is not None:
            tracked = block.tracked_location
            return tracked if found["parent"] else tracked.parent
    raise CouldNotMeasure(
        block.path,
        block.begin_line,
        "the team-map block holds no Spec location line, so the folder the services sit in "
        "is not known",
    )


def _entries(folder: Path) -> tuple[str, ...]:
    try:
        return tuple(os.listdir(folder))
    except OSError as error:
        raise CouldNotMeasure(
            folder, None, f"the folder could not be listed ({type(error).__name__})"
        ) from None


def _clone_cell(row: spec_tables.TeamMapRow) -> str | None:
    """The row's Clone URL as written, one pair of backticks around it dropped; None when the
    map has no such column or the cell is empty or `-`."""
    value = dict(row.cells).get(CLONE_URL_COLUMN, "").strip()
    if len(value) > 1 and value[0] == value[-1] == "`":
        value = value[1:-1].strip()
    return None if value in ("", "-") else value


def _present(path: Path, url: str | None) -> ServiceState:
    """The state of a folder that is there; it reads the folder's `.git/config` and nothing
    else, and runs no git in it."""
    if not workspace.is_folder(path):
        return ServiceState.NOT_A_REPOSITORY
    marker = path / ".git"
    if not workspace.present(marker):
        return ServiceState.NOT_A_REPOSITORY
    if not workspace.is_folder(marker):
        raise CouldNotMeasure(
            marker,
            None,
            "it is a file, as a worktree's or a submodule's is, and the remote is read from a "
            ".git folder only",
        )
    if url is None:
        return ServiceState.PRESENT
    remotes = repository_remotes(path)
    if not remotes:
        return ServiceState.NO_REMOTE
    found = _chosen(remotes)
    cleaned = None if found is None else clean_clone_url(found)
    return ServiceState.PRESENT if cleaned == url else ServiceState.OTHER_REMOTE


def _where(problem: CouldNotMeasure, root: Path) -> str:
    """`<file>[:<line>]: <what>`, as `CouldNotMeasure.render` names it, without its verdict."""
    where = spec_tables.shown(problem.path, root)
    if problem.line is not None:
        where = f"{where}:{problem.line}"
    what = (
        "unprintable value"
        if spec_tables.UNPRINTABLE_RE.search(problem.what)
        else problem.what
    )
    return f"{where}: {what}"


def judge_service(
    folder: Path, name: str, url: str | None, taken: Collection[str]
) -> Service:
    """One map row's service in the services folder `folder`. A refused value is judged before
    the folder is looked at, and a missing service gets its clone command only after
    `check_clone_value` passed."""
    refusal = (
        _folder_refusal(name, taken)
        if url is None
        else check_clone_value(url, name, taken)
    )
    if refusal is not None:
        return Service(name, ServiceState.REFUSED, refusal)
    path = folder / name
    try:
        if workspace.present(path):
            return Service(name, _present(path, url))
    except CouldNotMeasure as problem:
        return Service(name, ServiceState.NOT_MEASURED, _where(problem, folder))
    if url is None:
        return Service(
            name, ServiceState.NO_CLONE_URL, "ask the team lead to fill its Clone URL"
        )
    return Service(name, ServiceState.MISSING, command=f"git clone -- {url} {name}")


def _judged(folder: Path, rows: Sequence[spec_tables.TeamMapRow]) -> list[Service]:
    """Each row's service. Two or more rows that name one folder, case folded, are all refused:
    no row can tell which clone that folder should hold."""
    entries = _entries(folder)
    named = Counter(row.service.casefold() for row in rows)
    judged: list[Service] = []
    for row in rows:
        if named[row.service.casefold()] > 1:
            judged.append(
                Service(
                    row.service,
                    ServiceState.REFUSED,
                    "two or more rows of the team map name this folder",
                )
            )
            continue
        judged.append(judge_service(folder, row.service, _clone_cell(row), entries))
    return judged


def _service_line(service: Service) -> str:
    line = f"{service.name}: {service.state.value}"
    if service.detail:
        line += f": {service.detail}"
    return line


class TeamBlock(Enum):
    CURRENT = "current"
    NOT_CURRENT = "not current"
    NOT_MEASURED = "could not measure"


@dataclass(frozen=True)
class TeamBlockCheck:
    """`status`'s line on the workspace folder's `CLAUDE.md` in the specs layout."""

    state: TeamBlock
    line: str


# The command that writes the team block: `parent-claude` in the specs layout, where no commit
# carries the workspace folder's `CLAUDE.md`; service-index in a monorepo, whose `CLAUDE.md` is
# the team project's own and committed.
SERVICE_INDEX_WRITE = "service-index --write"


def _team_block_check(
    folder: Path,
    tracked: Path,
    services: Sequence[str],
    compose: ComposeParentClaude,
    writer: str = f"{PARENT_CLAUDE} --write",
) -> TeamBlockCheck:
    try:
        parent = compose(folder, tracked, services)
    except CouldNotMeasure as problem:
        return TeamBlockCheck(
            TeamBlock.NOT_MEASURED,
            f"team block: could not measure: {_where(problem, folder)}",
        )
    if parent.link:
        # Left for the member, as any block that is not current is: the run measured it.
        return TeamBlockCheck(
            TeamBlock.NOT_CURRENT,
            f"team block: not current in {parent.path}: {LINKED_CLAUDE}, then "
            f"{writer} writes it",
        )
    if parent.current:
        return TeamBlockCheck(
            TeamBlock.CURRENT, f"team block: current in {parent.path}"
        )
    return TeamBlockCheck(
        TeamBlock.NOT_CURRENT,
        f"team block: not current in {parent.path}; {writer} writes it",
    )


def is_monorepo(tracked: Path) -> bool:
    """Whether the team project `tracked`, whose map names it as the folder its services sit in,
    is a monorepo: no repository sits directly inside it and a file git tracks there names its
    service folders (`workspace.declares_service_folders`), the rule service-index takes its
    services by. Only when such a file is there does it list what git tracks, read-only, in the
    team project alone, so a member's untracked file never makes one. A parent-layout team
    project names none, so a member's clone with no service cloned yet is never one; the known
    limit is one whose root commits a declaration of its own, which reads as a monorepo until a
    service is cloned beside it. Could not measure as `workspace.scan_workspace` and that rule
    are, and when git cannot list the tracked files."""
    if workspace.scan_workspace(tracked, tracked).repositories:
        return False
    if not workspace.declares_service_folders(tracked):
        return False
    try:
        listed = _git(tracked, "ls-files", "-z")
    except _GitFailed as failed:
        raise CouldNotMeasure(
            tracked, None, f"the files git tracks could not be listed: {failed.line}"
        ) from None
    names = {
        name for name in listed.decode("utf-8", "surrogateescape").split("\0") if name
    }
    return workspace.declares_service_folders(tracked, names)


def _monorepo_status(
    release: ReleaseCheck,
    tracked: Path,
    services: Sequence[str],
    compose: ComposeParentClaude,
) -> Outcome:
    """`status` in a monorepo: the release and the team block of its own `CLAUDE.md` only. Its
    service folders come with the one clone, so no service is listed and nothing is cloned."""
    team_block = _team_block_check(
        tracked, tracked, services, compose, SERVICE_INDEX_WRITE
    )
    return _status_lines(release, tracked, (), team_block, services_listed=False)


def _status_lines(
    release: ReleaseCheck,
    folder: Path,
    services: Sequence[Service],
    team_block: TeamBlockCheck | None,
    services_listed: bool = True,
) -> Outcome:
    lines = [*release.lines]
    if services_listed:
        lines.append(f"services in {folder}:")
    lines += [_service_line(service) for service in services]
    commands = [service.command for service in services if service.command]
    if commands:
        lines.append(f"clone plan, to run in {folder}:")
        lines += commands
    if team_block is not None:
        lines.append(team_block.line)
    left = sum(service.state is not ServiceState.PRESENT for service in services)
    left += release.state is not Release.MATCH
    left += team_block is not None and team_block.state is not TeamBlock.CURRENT
    if (
        release.state is Release.NOT_MEASURED
        or any(service.state is ServiceState.NOT_MEASURED for service in services)
        or (team_block is not None and team_block.state is TeamBlock.NOT_MEASURED)
    ):
        return Outcome((*lines, "status: could not measure"), 2)
    if left:
        return Outcome((*lines, f"status: {left} left"), 1)
    return Outcome((*lines, "status: ready"), 0)


def _services_of(rows: Sequence[spec_tables.TeamMapRow]) -> list[str]:
    return list(dict.fromkeys(row.service for row in rows))


def status(project: Path, compose: ComposeParentClaude) -> Outcome:
    """`team-project status` on the absolute folder `project`: see the module docstring.
    `compose` gives the current team block, read in the specs layout only."""
    try:
        block = workspace.find_team_map(project)
        _, rows = spec_tables.read_team_map_table(
            block.path, block.body, block.begin_line
        )
        folder = services_folder(block)
        tracked = block.tracked_location
        release = release_check(tracked)
        if workspace.same_path(folder, tracked) and is_monorepo(tracked):
            return _monorepo_status(release, tracked, _services_of(rows), compose)
        services = _judged(folder, rows)
    except CouldNotMeasure as problem:
        release = release_check(project)
        return Outcome(
            (*release.lines, problem.render(project), "status: could not measure"), 2
        )
    team_block = None
    if not workspace.same_path(folder, tracked):
        team_block = _team_block_check(folder, tracked, _services_of(rows), compose)
    return _status_lines(release, folder, services, team_block)


def parent_claude(project: Path, write: bool, compose: ComposeParentClaude) -> Outcome:
    """`team-project parent-claude [--write]` on the absolute folder `project`: the workspace
    folder's `CLAUDE.md` with the current team block, shown as a diff, and written only with
    `write`. Refused with exit 2 outside the specs layout and where that `CLAUDE.md` is a link,
    and nothing written."""
    try:
        block = workspace.find_team_map(project)
        _, rows = spec_tables.read_team_map_table(
            block.path, block.body, block.begin_line
        )
        folder = services_folder(block)
        tracked = block.tracked_location
        if workspace.same_path(folder, tracked):
            return Outcome(
                (
                    f"refused: the team project {tracked} is not in the specs layout: its "
                    "CLAUDE.md is its own and committed with it, and service-index --write "
                    "keeps the team block there",
                    f"{PARENT_CLAUDE}: refused; nothing written",
                ),
                2,
            )
        parent = compose(folder, tracked, _services_of(rows))
    except CouldNotMeasure as problem:
        return Outcome(
            (
                problem.render(project),
                f"{PARENT_CLAUDE}: could not measure; nothing written",
            ),
            2,
        )
    if parent.link:
        return Outcome(
            (
                f"refused: {parent.path}: {LINKED_CLAUDE}",
                f"{PARENT_CLAUDE}: refused; nothing written",
            ),
            2,
        )
    if parent.current:
        return Outcome(
            (
                f"{parent.path}: holds the current team block",
                f"{PARENT_CLAUDE}: current",
            ),
            0,
        )
    if not write:
        return Outcome(
            (
                *parent.diff,
                f"{parent.path}: would be {len(parent.after)} bytes",
                f"{PARENT_CLAUDE}: not written; run it again with --write to write it",
            ),
            0,
        )
    try:
        size = workspace.write_file(folder, parent.path, parent.after)
    except CouldNotMeasure as problem:
        return Outcome(
            (
                problem.render(folder),
                f"{PARENT_CLAUDE}: could not measure; nothing written",
            ),
            2,
        )
    return Outcome(
        (f"{parent.path}: {size} bytes after writing", f"{PARENT_CLAUDE}: written"), 0
    )


# --- preflight ------------------------------------------------------------------------------


def _git(project: Path, *args: str, feed: bytes = b"") -> bytes:
    """One read-only git call in the team project, `feed` on its standard input, with no
    optional lock and no search above it: git never reads a repository that holds the team
    project. It never fetches: in a partial clone an object that is not local stays missing
    instead of being fetched from the promisor remote. Raises `_GitFailed` with git's first
    error line when it refuses."""
    environment = {
        key: value for key, value in os.environ.items() if key not in _REDIRECTING
    }
    environment["GIT_CEILING_DIRECTORIES"] = os.path.realpath(project.parent)
    environment["GIT_NO_LAZY_FETCH"] = "1"
    # A git older than 2.44 ignores the line above. Set, even empty, this list allows no
    # transport, so such a git refuses the fetch instead of making it.
    environment["GIT_ALLOW_PROTOCOL"] = ""
    try:
        done = subprocess.run(
            [find_program("git"), "--no-optional-locks", *args],
            cwd=project,
            capture_output=True,
            input=feed,
            env=environment,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        raise _GitFailed("git was not found") from None
    except subprocess.TimeoutExpired:
        raise _GitFailed(
            f"git {args[0]} gave no answer within {_GIT_TIMEOUT_SECONDS} s"
        ) from None
    except OSError as error:
        raise _GitFailed(f"git could not be run ({type(error).__name__})") from None
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", errors="replace").splitlines()
        first = next((line.strip() for line in said if line.strip()), "")
        raise _GitFailed(f"git {args[0]}: {first or f'exit {done.returncode}'}")
    return done.stdout


def _require_top(project: Path) -> None:
    top = (
        _git(project, "rev-parse", "--show-toplevel").decode("utf-8", "replace").strip()
    )
    try:
        same = os.path.samefile(top, project)
    except OSError:
        same = False
    if not same:
        raise CouldNotMeasure(
            project, None, "it is not the top folder of its git repository"
        )


@dataclass(frozen=True)
class _Entry:
    """One index entry, as `git ls-files -s -z` lists it."""

    mode: str
    object_id: str
    path: str


@dataclass(frozen=True)
class _TreeEntry:
    """One path a commit adds or changes, as `git log --raw` gives it: `kind` is `blob` (a file
    or a link), `tree` (a folder) or `commit` (a gitlink)."""

    kind: str
    object_id: str
    path: str


@dataclass(frozen=True)
class SentCopy:
    """One copy a commit or a push could send: where it sits, and its text; None for a gitlink
    or a folder, which is judged by its path alone. A folder is not judged by the local-only
    rule: such a folder is committed for its own `.gitignore`, and each file in it is judged."""

    path: str
    text: str | None
    folder: bool = False


@dataclass(frozen=True)
class SentCopies:
    """What `preflight` reads: the files a first commit would hold, and every copy that commit
    and the push could send, each kind counted."""

    files: tuple[str, ...]
    copies: tuple[SentCopy, ...]
    staged: int
    working: int
    held: int


_GITLINK = "160000"
_FOLDER = "040000"
_GONE = "000000"
# The commits a push would send: those the local branches hold and no remote-tracking ref holds.
# `_unsent_entries` reads their changes and `_branches` the branches whose tip is one of them.
_UNSENT_COMMITS = ("--branches", "--not", "--remotes")


def _index_entries(project: Path) -> list[_Entry]:
    entries: list[_Entry] = []
    for record in _git(project, "ls-files", "-s", "-z").split(b"\0"):
        if not record:
            continue
        head, _, name = record.partition(b"\t")
        mode, object_id, _ = head.decode("ascii", "replace").split(" ", 2)
        entries.append(_Entry(mode, object_id, os.fsdecode(name)))
    return entries


def _untracked(project: Path) -> list[str]:
    out = _git(project, "ls-files", "-z", "--others", "--exclude-standard")
    return [os.fsdecode(name) for name in out.split(b"\0") if name]


def _kind(mode: str) -> str:
    if mode == _FOLDER:
        return "tree"
    return "commit" if mode == _GITLINK else "blob"


def _unsent_entries(project: Path) -> list[_TreeEntry]:
    """Every path the push would send: what each commit on the local branches that no
    remote-tracking ref holds adds or changes, folders and gitlinks included. A root commit is
    read against nothing and a merge against each parent, all in one `git log --raw` call. A
    path a commit deletes is left out: the commit that added it is judged where it is sent. With
    no remote, as in a new team project, that is the branches' whole history."""
    out = _git(
        project,
        "log",
        *_UNSENT_COMMITS,
        "--raw",
        "-t",
        "-z",
        "--no-renames",
        "--root",
        "--diff-merges=separate",
        "--no-abbrev",
        "--ignore-submodules=none",
        "--no-show-signature",
        "--no-color",
        "--format=",
    )
    tokens = out.split(b"\0")
    entries: list[_TreeEntry] = []
    at = 0
    while at < len(tokens):
        record = tokens[at].strip(b"\n")
        at += 1
        if not record:
            continue
        fields = record.decode("ascii", "replace").split(" ")
        if not record.startswith(b":") or len(fields) != 5 or at >= len(tokens):
            raise CouldNotMeasure(
                project, None, "git log gave a change line it does not document"
            )
        mode, object_id = fields[1], fields[3]
        path = os.fsdecode(tokens[at])
        at += 1
        if mode != _GONE:
            entries.append(_TreeEntry(_kind(mode), object_id, path))
    return entries


def _missing(project: Path, what: str) -> CouldNotMeasure:
    return CouldNotMeasure(project, None, f"git cat-file could not read {what}")


def _blobs(project: Path, object_ids: Sequence[str]) -> dict[str, bytes]:
    """The content of each object of `object_ids`, read with one `git cat-file --batch`, which
    fetches nothing (`_git`). Could not measure, naming the object, when git does not hold it
    here, as in a partial clone, and when its answer does not read as git documents it."""
    if not object_ids:
        return {}
    out = _git(
        project,
        "cat-file",
        "--batch",
        feed="".join(f"{i}\n" for i in object_ids).encode(),
    )
    blobs: dict[str, bytes] = {}
    at = 0
    while at < len(out):
        end = out.find(b"\n", at)
        if end < 0:
            raise _missing(project, "the end of its own answer")
        fields = out[at:end].decode("ascii", "replace").split(" ")
        if len(fields) != 3 or not fields[2].isdigit():
            # `<id> missing`, or `<id> ambiguous`: git holds no such object here.
            raise _missing(
                project, f"the object {fields[0]}: git said {' '.join(fields[1:])}"
            )
        start = end + 1
        size = int(fields[2])
        if start + size > len(out):
            raise _missing(project, f"the whole of the object {fields[0]}")
        blobs[fields[0]] = out[start : start + size]
        at = start + size + 1
    return blobs


def _as_text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def sent_copies(project: Path) -> SentCopies:
    """Every copy a first commit and its push could send.

    - Each index entry, both copies: the index copy, and the working copy, which the commit's
      `git add` would stage instead. The working copy is read for every entry still there, so
      one that differs and an intent-to-add entry are both read; one equal to the index copy
      gives the same verdict.
    - The working copy of each untracked file.
    - Every path the push would send (`_unsent_entries`), folders and gitlinks included, and
      the content of each file there.

    A working copy is read as `_working_text` reads it, at a gitlink's path too, where a file or
    a link may now stand.
    """
    index = _index_entries(project)
    untracked = _untracked(project)
    held = list(dict.fromkeys(_unsent_entries(project)))
    wanted = {entry.object_id for entry in index if entry.mode != _GITLINK}
    wanted |= {entry.object_id for entry in held if entry.kind == "blob"}
    blobs = _blobs(project, sorted(wanted))
    staged = [
        SentCopy(
            entry.path,
            None if entry.mode == _GITLINK else _as_text(blobs[entry.object_id]),
        )
        for entry in index
    ]
    working = [
        SentCopy(path, _working_text(project, path))
        for path in (*(entry.path for entry in index), *untracked)
    ]
    history = [
        SentCopy(
            entry.path,
            _as_text(blobs[entry.object_id]) if entry.kind == "blob" else None,
            folder=entry.kind == "tree",
        )
        for entry in held
    ]
    files = tuple(sorted({entry.path for entry in index} | set(untracked)))
    return SentCopies(
        files,
        (*staged, *working, *history),
        len(staged),
        len(working),
        len(history),
    )


def _branches(project: Path) -> tuple[str, ...]:
    """The local branches a push would send something from: each whose tip is a commit no
    remote-tracking ref holds (`_UNSENT_COMMITS`). A branch whose tip a remote-tracking ref holds
    holds no such commit, since that ref holds the tip's history too, so a monorepo's pushed
    default branch is not counted. With no remote, every branch is."""
    unsent = set(
        _git(project, "rev-list", *_UNSENT_COMMITS).decode("ascii", "replace").split()
    )
    out = _git(
        project,
        "for-each-ref",
        "--format=%(objectname) %(refname:short)",
        "refs/heads/",
    )
    branches: list[str] = []
    for line in out.decode("utf-8", "replace").splitlines():
        tip, _, name = line.partition(" ")
        if tip in unsent:
            branches.append(name)
    return tuple(branches)


def _mapped_services(project: Path) -> frozenset[str]:
    """The folder names of the team map's rows, case folded, when the services sit in the team
    project itself (the parent layout); none in the specs layout, where they sit beside it."""
    block = workspace.find_team_map(project)
    _, rows = spec_tables.read_team_map_table(block.path, block.body, block.begin_line)
    if not workspace.same_path(services_folder(block), project):
        return frozenset()
    return frozenset(row.service.casefold() for row in rows)


def _local_only(parts: Sequence[str]) -> str | None:
    """The local-only folder a path lies under, or None; that folder's own `.gitignore` is
    meant to be committed and lies under none."""
    if len(parts) < 2 or parts[0].casefold() != ".ai":
        return None
    if parts[1].casefold() not in LOCAL_ONLY_FOLDERS:
        return None
    if len(parts) == 3 and parts[2] == ".gitignore":
        return None
    return parts[1]


def _working_text(project: Path, relative: str) -> str | None:
    """What `git add` would stage for the working entry at `relative`, as text, read as git
    reads it.

    - A link: its target text, which is what git commits; the link is never followed.
    - A regular file: its bytes read as UTF-8, an undecodable byte replaced.
    - Anything else is not there: a folder (a nested repository or a gitlink's checkout), a FIFO
      or another special file, whose content git never stages and whose read could block, an
      entry reached through a link among its parent folders inside the project, which git does
      not follow either, and an entry no longer there.
    """
    parts = PurePosixPath(relative).parts
    path = project.joinpath(*parts)
    try:
        if any(
            workspace.is_link(project.joinpath(*parts[:depth]))
            for depth in range(1, len(parts))
        ):
            return None
        if workspace.is_link(path):
            return os.readlink(path)
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        return path.read_bytes().decode("utf-8", errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"it could not be read ({type(error).__name__})"
        ) from None


def _copy_refusals(
    project: Path, copy: SentCopy, services: frozenset[str]
) -> list[str]:
    relative = copy.path
    parts = PurePosixPath(relative).parts
    top = parts[0]
    if top.casefold() in services or workspace.present(project / top / ".git"):
        return [f"{relative}: a file under the service folder {top}"]
    local = None if copy.folder else _local_only(parts)
    if local is not None:
        return [f"{relative}: a file under the local-only folder .ai/{local}"]
    text = copy.text
    if text is None:
        return []
    refusals: list[str] = []
    if _USERINFO_RE.search(text) or _PASSWORD_RE.search(text):
        refusals.append(
            f"{relative}: holds an http or https URL with user information, or a URL with "
            "a password"
        )
    if any(pattern.search(text) for pattern in checks.PATH_PATTERNS):
        refusals.append(f"{relative}: holds an absolute home path")
    return refusals


def preflight(project: Path) -> Outcome:
    """`team-project preflight` on the absolute folder `project`: see the module docstring."""
    try:
        _require_top(project)
        sent = sent_copies(project)
        branches = _branches(project)
        services = _mapped_services(project)
        refusals = list(
            dict.fromkeys(
                refusal
                for copy in sent.copies
                for refusal in _copy_refusals(project, copy, services)
            )
        )
    except _GitFailed as failed:
        return Outcome(
            (f"could not measure: {failed.line}", "preflight: could not measure"), 2
        )
    except CouldNotMeasure as problem:
        return Outcome((problem.render(project), "preflight: could not measure"), 2)
    if len(branches) > 1:
        refusals.append(
            f"more than one branch to push ({', '.join(branches)}); the first push sends "
            "exactly one"
        )
    lines = [f"the first commit would hold {len(sent.files)} files:"]
    lines += [f"  {relative}" for relative in sent.files]
    lines.append(
        f"read: {sent.staged} index copies, {sent.working} working copies, "
        f"{sent.held} paths the local branches hold"
    )
    lines += [f"refused: {refusal}" for refusal in refusals]
    if refusals:
        return Outcome((*lines, f"preflight: {len(refusals)} refused"), 1)
    return Outcome((*lines, "preflight: ready"), 0)


def run(
    action: str, project: Path, compose: ComposeParentClaude, write: bool = False
) -> Outcome:
    """The action named by `action` on the team project `project`, which must be absolute;
    `write` applies to `parent-claude` alone."""
    if write and action != PARENT_CLAUDE:
        return Outcome(
            (
                f"could not measure: --write applies to {PARENT_CLAUDE} only; nothing written",
            ),
            2,
        )
    if not project.is_absolute():
        return Outcome(
            (
                f"could not measure: --project {project.as_posix()} is a relative path; "
                "every path argument is absolute",
            ),
            2,
        )
    folder = Path(os.path.normpath(project))
    try:
        if not workspace.is_folder(folder):
            return Outcome(
                (
                    f"could not measure: the --project folder {folder.name} is not a folder",
                ),
                2,
            )
    except CouldNotMeasure as problem:
        return Outcome((problem.render(folder),), 2)
    if action == PARENT_CLAUDE:
        return parent_claude(folder, write, compose)
    return status(folder, compose) if action == "status" else preflight(folder)
