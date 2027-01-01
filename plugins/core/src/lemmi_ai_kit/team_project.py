"""`team-project`: a team member's read-only checks of a team project, where it is, and the checks
every value a team map hands to a printed command passes.

A team project is the repository that holds a team's map file (`.ai/team-map.md`) and its team
kit file (`.ai/team-kit.toml`). Only `parent-claude --write` writes a file:

- `status` compares the installed kit's release with the team's (`release_check`), then lists
  each service of the team map with one state: `present`, `present, other folder` (its clone is
  there under a name no row holds), `present, other remote` (or `present, no remote`),
  `present, without its files` (a clone that git did not finish: `_unfinished`; the team
  project's own clone gets a line of its own),
  `present, not a repository`, `missing`, `refused` or `no clone URL`. For each
  missing service it prints the clone command `git clone <setting> -- <url> <folder>`, whose
  setting (`LONG_PATHS`) lets git on Windows write a long path, built only after
  `check_clone_value` passed both values, and on Windows it says above them how long the services
  folder's path may be (`clone_facts.room`). It contacts no remote and runs no git in a service: a
  service's remote is read from its `.git/config` in process and is the map's when both name one
  repository, by whatever scheme or user (`_one_repository`), and a folder in a `present, ...`
  state is never touched; only a team project that holds a monorepo declaration has the files
  git tracks listed, there alone (`is_monorepo`). The services sit in the team project itself when
  the map's Spec location line names the workspace folder, and beside it when the line names a
  specs repository; from a linked worktree of the team project, in or beside its main checkout,
  which the lines on the team block are about too, but in a monorepo, whose worktree has a
  `CLAUDE.md` of its own; where git names no main checkout, the worktree stands for itself. It also
  says whether the `CLAUDE.md` of the folder the services sit in holds
  the current team block, which `parent-claude --write` writes in the specs layout, where no
  commit carries the file, and `service-index --write` elsewhere, where the file is committed:
  there a block with another text than this kit writes is named and does not count as left, since
  another build or another release may have written it; one with no text counts as none. There too
  a file that does not import the `AGENTS.md` beside it is named, not left. A map in `AGENTS.md`,
  the old layout, has no such block: the parent layout then prints no line, while a monorepo, and
  the specs layout until `parent-claude --write` writes one, print that it is not current. A
  `CLAUDE.md` that is a link never holds it, and is named with its fix. In the specs layout a
  second line, `rules import:`, says whether that `CLAUDE.md`
  imports the specs repository's `AGENTS.md`, without which a session at the workspace folder
  loads none of the team's rules, or why no line can import it (that `AGENTS.md` not there
  included); a file that is absent or a link gets the team block's line alone. In a monorepo
  (`is_monorepo`), whose service folders come with the one clone, it lists no service and no clone
  plan: only the release and whether the repository's own `CLAUDE.md` holds the current team
  block, which `service-index --write` writes. Where a row of its map holds a clone URL, `status`
  lists the rows that name none of the project's own folders (`_without_own`). Where a repository
  sits directly inside and git tracks no list of service folders, a first line, `not read:`, names
  each declaration left unread and the list to commit.
  A present service whose sessions use its own `.ai/` for lessons and usage is named so, not left. A
  `team maps:` line, which counts as left, names what stops a session in a service, a second team
  map beside the services most often (`_maps_line`).
  Exit 0 when nothing is left, 1 when anything is (a release other than a match, a team block
  that is not current and a missing rules import count), 2 when it cannot measure (a team kit
  file, a service or a team block it cannot read included).
- `parent-claude` shows, and with `--write` writes, the workspace folder's `CLAUDE.md` with the
  current team block, composed from the specs repository's files, and above it the
  `workspace-import` block that imports that repository's `AGENTS.md`, unless the file has that
  import already or no line can import it, which it says with the way out; every other line of
  the file stays. It refuses with
  exit 2 where the team project is no specs repository, since there the parent `CLAUDE.md` is
  the team project's own, committed with the team block that service-index writes, and where
  that `CLAUDE.md` is a link, which it never writes through.
- `preflight` lists the files a first commit of the team project would hold, the staged ones and
  every file git does not ignore, and checks every copy that could be sent to `origin`: both copies
  of each index entry (the index copy and the working copy `git add` would stage), the working copy
  of an untracked file, and every path the push would send with each file's content and each
  commit's message and headers, but `author` and `committer`. A merged signed tag stands whole in the
  header `mergetag`.
  With no remote-tracking ref of `origin` this is its first push, which sends what the commits on
  the local branches add or change, whatever another remote holds. With one it is a later push:
  what the commits that `HEAD` holds and no such ref holds add or change, no other local branch
  read. To either, a merge in progress adds the commits it brings in. On a later push an index
  entry equal to `HEAD`'s, or to that of such a merge, and a working copy git finds unchanged are
  not judged, since that push does not send them. A working copy is read only when it is a regular
  file reached through no link inside the project; a link is judged by its target text, never
  followed. A git-lfs pointer that would be sent is read with the content it names, from git-lfs's
  store, in the git folder or where `lfs.storage` puts it, or from the working copy; with neither
  here it is could not measure, naming each such file. Text is read as UTF-8 and, only after a byte
  order mark, as UTF-16 or UTF-32; a key or a token is found in UTF-16 without the mark too
  (`secret_forms.secrets_in`). Its git never fetches: in a partial clone an object that is not
  local is could not measure.
  It refuses with exit 1, naming each: a file under a service folder (a folder with a `.git` of its
  own, at any depth, unless the `.gitmodules` that git tracks names it, and one the map names, in a
  monorepo, whose service folders are part of it, only with a clone URL); a file under a local-only
  folder, at any depth, other than that folder's own `.gitignore`; a file that is refused for its
  name (`secret_forms.refused_name`); a file, a commit's message or header, or the name of a file or
  a submodule holding a key or a token of a known form (`secret_forms.FORMS`), or the lower part
  of an SSH2 or PuTTY key file (`secret_forms.KEY_TAIL`); a file, or a commit's message or header,
  holding an http or https URL with user information or any URL with a password (an ssh user such
  as `git@` is allowed, and each slash may be escaped, as JSON can write it); one holding a
  password, a token or a secret in the query of an address (`leak_check.HOLDS_A_QUERY`), which
  the name of a file or a branch is refused for too; one holding an absolute home path
  (`leak_check._PATH_PATTERNS` and `_PATH_WORDS`: an absolute path that passes through a folder
  named `home` or `Users`, at any depth, on any host and in a URL of any scheme but http and https;
  a relative path or an http or https address that does so is none, though a value in the address's
  query is read by itself; in binary content a drive letter counts only before `Users`, and a
  relative path counts as an absolute one); a branch
  whose name holds a form or such a value, on the host (`--branch`) or without that the local one; a
  text that goes out beside the push, such as that of a pull request (`--text`), for what a file's
  content is refused for; more than one local branch on a first push, since it sends exactly one; and
  a detached `HEAD`, whose commits are read on either push.
  One file is refused once for one reason: with the line, with the oldest unpushed commit that
  holds it and how many later versions do, or none when only the index or the working tree does, and
  with a way out. No
  line shows a value: where a name holds one, the form, or for a value in a query the name before it,
  stands in its place (`leak_check.masked`, and `leak_check.masked_name` for the name of a file, which
  can hold a space).
  Each run that ends in ready or refused names or counts the files of the project: a later push with
  `--branch` counts them only. It says what it looks for (`leak_check.looked_for`) and what it
  does not read (`_NOT_READ`). It names
  each of the team's own files (`_TEAM_FILES`) that git ignores in a `left out:` line, which
  changes no exit code, since a team may mean it. Neither does a `note:` line, on a task, a spec, a doc or
  a `--text` file that names a file only one computer has or that holds a mail address
  (`leak_check.notes`). Before the refusals it prints the `not read:`
  line of `status`, where a repository inside a monorepo makes each service folder of its map count
  as a repository. It runs git only in the team project, read-only, and a git error is printed with
  exit 2.
- `where` prints the team project a folder belongs to, one line each: its path, its layout
  (`parent`, `specs` or `monorepo`), the default branch of its `origin`, its docs home (`docs`, or
  the `docs-home` of the team kit file; a path inside the project) and the folder its services lie
  in, which for a worktree is the one at its main checkout. Exit 1 says what was looked at and
  where to ask instead; `find_team_project` lists the folders of a team it does not find. Exit 2
  when what it needs does not read, or when something else does not and no team project was found.
  When only the default branch is not known it prints the other lines too, and the way out. In a
  service it runs git only where `.git` is a file, as in a worktree or a submodule, to find its
  main checkout. Asked from a service whose remote is not the Clone URL in the map, or could not be
  read, it prints a `note:` line and no address, and finds the team project all the same: the
  service can be a member's fork, or a repository of no team that has the service's name.

Every value a team map or a team kit file holds was committed by some member of the team, so it is
checked before it reaches a printed command, and a refusal names the rule it broke, never the
value: a clone URL can carry a token.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import shlex
import stat
import struct
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Protocol, cast

from lemmi_ai_kit import (
    UNKNOWN_VERSION,
    __version__,
    checks,
    clone_facts,
    leak_check,
    spec_tables,
    workspace,
)
from lemmi_ai_kit.git_objects import (
    BranchState,
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _Entry,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
    _gone_branch,  # pyright: ignore[reportPrivateUsage]
    _tree_entries,  # pyright: ignore[reportPrivateUsage]
    branch_not_known,
    default_branch,
    way_to_the_branch,
)
from lemmi_ai_kit.manifest import PACK_PLUGIN_NAMES, PACKS
from lemmi_ai_kit.secret_forms import refused_name
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.workspace import (
    _has_repository,  # pyright: ignore[reportPrivateUsage]
    _names_listed,  # pyright: ignore[reportPrivateUsage]
    _names_read_leniently,  # pyright: ignore[reportPrivateUsage]
)

ACTIONS = ("status", "preflight", "parent-claude", "where")
PREFLIGHT = "preflight"
PARENT_CLAUDE = "parent-claude"
WHERE = "where"

TEAM_KIT_FILE = ".ai/team-kit.toml"
# The same path as `service_index.TEAM_RULES_FILE`, in a module that imports this one;
# tests/test_team_project.py holds them equal.
TEAM_RULES_FILE = ".ai/team-rules.md"
# The team kit file's line that names the docs home, and the docs home without that line.
DOCS_HOME_KEY = "docs-home"
DOCS_HOME = "docs"
CLONE_URL_COLUMN = "Clone URL"
# The team project has a use for these names at its top: `task_files.TASKS`, `progress_page.PAGE`,
# `team_setup.CONTRIBUTING`, `workspace.RULES_FILE` and `workspace.CLAUDE_FILE`, letter case folded.
# The first three modules import this one.
NO_DOCS_HOME = frozenset(
    ("tasks", "progress.md", "contributing.md", "agents.md", "claude.md")
)

_DOCS = f"{DOCS_HOME_KEY}, which is {DOCS_HOME} without a line of its own,"
_DOCS_OUTSIDE = (
    f"{_DOCS} names no folder inside the team project; write its path from the project's top "
    "folder, without .."
)
_DOCS_ELSEWHERE = (
    f"{_DOCS} lies in another repository, such as a service's, whose files the team project never "
    "holds; name a folder of the team project itself"
)
# The kinds of character that do not print (`printed`), by their Unicode category, and the two of
# them that belong to the spelling of a name.
_NOT_PRINTED = frozenset(("Cc", "Cf", "Cs", "Zl", "Zp"))
_JOINERS = "\u200c\u200d"
# The signs that a shell inside quotes, or git in a path, reads as more than themselves (`_plain`): a
# variable, a command or the end of the text, an earlier command (`!`, in an interactive bash or
# zsh), a variable of cmd (`%`), a pattern of git (`*`, `?`, `[`), and a list in braces (`{`), which
# the bash 3.2 of a Mac expands inside a command that stands in a quoted text.
_READ_SIGNS = "$`\\!%*?[{"
# What ends the text: most commands of the skills hold a name between double quotes, and the jq text
# of one between single quotes. PowerShell takes the typographic quotes for these two.
_QUOTES = "\"\u201c\u201d\u201e'\u2018\u2019\u201a\u201b"
_PLAIN = (
    "none of the signs $ ` \\ ! % * ? [ { and no quotation mark or apostrophe, no part that begins "
    "with - and no : at its start"
)
# The folders under `.ai/` whose files stay on one machine; the scaffold seeds each with a
# `.gitignore` that ignores everything but itself, and that one file is meant to be committed.
LOCAL_ONLY_FOLDERS = leak_check.LOCAL_ONLY_FOLDERS

# What stands beside every advice of this module to rename a folder that can hold a service. Docker
# Compose names a project after its folder when nothing else names it, and each volume after the
# project, so under the new name a service starts with a new, empty volume.
COMPOSE_FIRST = (
    "first look there for a Compose file that sets no project name, because its data volume "
    "hangs on the old folder name (the steps: moving-a-repository.md of kit-setup)"
)

# git's setting for a path of more than 259 characters, which Windows refuses without it. After
# `clone` it goes into the new clone's own settings, so every later command there has it too. Other
# systems take it and do nothing with it.
LONG_PATHS = "-c core.longpaths=true"

# Where the kit is published, and the marketplace name its packs install from.
KIT_REPOSITORY = "lemmi-ukraine/lemmi-ai-kit"
MARKETPLACE = "lemmi"

# A kit release is three numbers, as the kit's tags are written (no `v`); a team may also pin a
# full commit id.
_RELEASE_RE = re.compile(r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}")
_COMMIT_RE = re.compile(r"[0-9a-fA-F]{40}")
# A pack value printed back by name only when it looks like one.
_PACK_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
_PLUGIN_NAMES: dict[str, str] = {
    pack: plugin for pack, plugin in PACK_PLUGIN_NAMES.items()
}
# A team may write a pack by its own name or by its plugin's, the one the host shows.
_PACK_OF = {plugin: pack for pack, plugin in _PLUGIN_NAMES.items()}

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
# The hosts that ignore letter case in the path of a repository; any other may not.
_ANY_CASE = frozenset(("github.com", "gitlab.com", "bitbucket.org", "dev.azure.com"))
# The hosts that answer ssh on the port of https under a second name.
_SSH_ON_443 = {
    "ssh.github.com": "github.com",
    "altssh.gitlab.com": "gitlab.com",
    "altssh.bitbucket.org": "bitbucket.org",
}
# Azure DevOps writes one repository in four ways, over https and ssh, now and before 2018, each here
# in lower case. An https path without a project is that of the project with the repository's name.
_AZURE = "dev.azure.com"
_AZURE_FORMS = tuple(
    re.compile(form)
    for form in (
        r"dev\.azure\.com/(?P<org>[^/]+)/(?:(?P<project>[^/]+)/)?_git/(?P<name>[^/]+)",
        r"(?!vs-ssh\.)(?P<org>[^/.]+)\.visualstudio\.com/"
        r"(?:(?:defaultcollection/)?(?P<project>[^/]+)/)?_git/(?P<name>[^/]+)",
        r"(?:ssh\.dev\.azure|vs-ssh\.visualstudio)\.com/"
        r"v3/(?P<org>[^/]+)/(?P<project>[^/]+)/(?P<name>[^/]+)",
    )
)
# The port on which Bitbucket Server and Data Center take ssh. There a repository is `project/name`,
# and over https `scm/project/name`; on a host without that port `scm` can be an owner like any other.
_BITBUCKET_PORT = "7999"
# cmd.exe reads the text between two `%` as a variable: a `%` that begins no percent-encoded byte,
# and a name between two that do, as in `%DB_PASSWORD%20`. A name of two letters, as in `%CD%20`,
# cannot be told from an encoded byte and passes; `%C3%A9t%C3%A9`, encoded letters around a plain
# one, is refused with the names.
_PERCENT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})|%[A-Za-z][A-Za-z0-9_]{2,}%")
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

# The team map's Spec location line, as service-index writes it: the parent layout names the
# workspace folder, the specs layout a specs repository directly inside it.
_SPEC_LOCATION_RE = re.compile(
    r"Spec location: the (?:(?P<parent>workspace folder)|specs repository `[^`]+`)"
)

# The kit's team-map marker, in the bytes of a file that need not be UTF-8.
_MAP_MARKER_RE = re.compile(
    rf"lemmi-ai-kit:(begin|end)\s+{workspace.TEAM_MAP}(?![\w-])".encode()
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
    with its own problem, when it fails its check, and is never used then; `packs_problem` beside
    packs says that the list holds a value left out of them. `others` holds the
    names in `packs` that have a pack name's form and are no pack of this kit, such as a plugin
    of the team's own: they are printed, and never go into a command."""

    problem: str
    release: str | None
    release_problem: str
    packs: tuple[str, ...] | None
    packs_problem: str
    measured: bool = True
    # The folder of the team docs, inside the team project and written with `/`. Unlike the other
    # two it has a value when the file or its line is missing.
    docs_home: str | None = DOCS_HOME
    docs_home_problem: str = ""
    others: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReleaseCheck:
    """The release lines `status` prints and `service-index` prints too: the comparison, the
    host's commands to move when the releases differ, and the team's packs."""

    state: Release
    lines: tuple[str, ...]


class ServiceState(Enum):
    PRESENT = "present"
    # Its clone is there under a folder name no row holds: named, never cloned a second time.
    OTHER_FOLDER = "present, other folder"
    OTHER_REMOTE = "present, other remote"
    # The same state as another remote, for a repository that names none: left, never touched.
    NO_REMOTE = "present, no remote"
    # A clone that no checkout was finished in. Its folder is there, so nothing else would tell.
    NO_FILES = "present, without its files"
    NOT_A_REPOSITORY = "present, not a repository"
    MISSING = "missing"
    REFUSED = "refused"
    NO_CLONE_URL = "no clone URL"
    NOT_MEASURED = "could not measure"


@dataclass(frozen=True)
class Service:
    """One service of the team map as `status` judges it. `detail` is the reason of a refusal
    or of a state that could not be measured, or the way out of a state; `command` is the clone command of a missing
    service, empty otherwise."""

    name: str
    state: ServiceState
    detail: str = ""
    command: str = ""


@dataclass(frozen=True)
class RulesImport:
    """The import of the team project's `AGENTS.md` in the workspace folder's `CLAUDE.md`:
    the `line` a write puts there in the specs layout, and whether the file has an import that loads
    that file already. `refusal` says why a write adds no line though none does, with the way out,
    and is empty otherwise."""

    line: str
    present: bool
    refusal: str = ""


# Why a `CLAUDE.md` that is a link (a symlink, a junction, or a hard link: a file with a second
# name) takes no team block, and the way out.
LINKED_CLAUDE = (
    "it is a link (a symlink, a junction or a hard link), and the team block is written into "
    "no link: a write would land in the file it links to; replace it with a file of its own"
)


@dataclass(frozen=True)
class ParentClaude:
    """The workspace folder's `CLAUDE.md` as `parent-claude --write` leaves it, with the current
    team block and, in the specs layout, the import of the team's rules: where it is, whether
    it already is that file byte for byte, its bytes then, and the diff from what it holds now.
    `link` marks a file that is a link, which neither is ever written through: it is not
    current, and holds no bytes and no diff, and `refusal` says why and the way out. `absent`
    marks a file that is not there yet.
    `block_there` is whether it holds a team block that says anything, whatever its text, and
    `block_current` whether that is the current one, the import aside; `rules_import`
    is None where there is no import to judge: the file is a link, or outside the specs layout it
    is absent or no `AGENTS.md` lies beside it. `before` is what the file holds now, None for no file,
    which a write compares."""

    path: Path
    current: bool
    after: bytes
    diff: tuple[str, ...]
    link: bool = False
    refusal: str = LINKED_CLAUDE
    absent: bool = False
    block_there: bool = False
    block_current: bool = False
    rules_import: RulesImport | None = None
    before: bytes | None = None


class ComposeParentClaude(Protocol):
    """Composes the team block of the team project `tracked`, whose services sit in
    `workspace_folder` and are named `services`, and places it in that folder's `CLAUDE.md`,
    in the specs layout below the import of the team's rules (service-index's composition,
    handed in by the caller, since service-index imports this module). Raises `CouldNotMeasure`
    when the block cannot be composed or is over its size limit; a `CLAUDE.md` that is a link
    comes back marked `link`."""

    def __call__(
        self, workspace_folder: Path, tracked: Path, services: Sequence[str]
    ) -> ParentClaude: ...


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


def _url_parts(url: str) -> tuple[str, str, str, str]:
    """The scheme of `url`, empty in the form `user@host:path`, its host in lower case with no user,
    its port and its path. The port is empty when `url` does not tell it: https without one means
    443, but for ssh the settings of each machine can hold another."""
    found = _SCHEME_RE.fullmatch(url)
    scheme = ""
    if found is None:
        host, _, path = url.partition(":")
    else:
        scheme = found["scheme"].lower()
        host, _, path = cast(str, found["rest"]).partition("/")
    name, _, port = host.rpartition("@")[2].lower().partition(":")
    return scheme, name, port or ("443" if scheme == "https" else ""), path


def _addresses(url: str) -> frozenset[tuple[str, str]]:
    """The host and the path that `url`, in one of the forms of `_CLONE_FORMS`, names; two URLs of
    one repository have one in common. The host is in lower case with no user and no port, the path
    without the slashes around it and without a closing `.git`. Hosts with a second form of their own
    get the same pair for each (`_AZURE_FORMS`, `_BITBUCKET_PORT`, `_SSH_ON_443`), as the pages of
    the hosts give them. A form that is not known here is another repository."""
    scheme, name, port, path = _url_parts(url)
    path = path.strip("/").removesuffix(".git")
    name = _SSH_ON_443.get(name, name)
    for form in _AZURE_FORMS:
        if azure := form.fullmatch(f"{name}/{path.lower()}"):
            project = azure["project"] or azure["name"]
            return frozenset(((_AZURE, f"{azure['org']}/{project}/{azure['name']}"),))
    if name in _ANY_CASE:
        path = path.lower()
    addresses = [(name, path)]
    if (scheme, port) == ("ssh", _BITBUCKET_PORT) and path.count("/") == 1:
        addresses.append((name, f"scm/{path}"))
    return frozenset(addresses)


def _one_repository(one: str, other: str) -> bool:
    """Whether two URLs name one repository: they have an address in common (`_addresses`), and not two
    ports of one host name for one scheme, which are two servers. Between https and ssh a port tells
    nothing, since one server takes each on a port of its own."""
    scheme, name, port, _ = _url_parts(one)
    other_scheme, other_name, other_port, _ = _url_parts(other)
    two_ports = bool(port and other_port) and port != other_port
    if two_ports and (scheme, name) == (other_scheme, other_name):
        return False
    return bool(_addresses(one) & _addresses(other))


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
    if shlex.quote(url) != url or _PERCENT_RE.search(url):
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
    # What `shlex.quote` leaves alone and another shell reads: zsh a leading `=`, PowerShell a
    # leading `@`, cmd.exe a `%`.
    if (
        ":" in folder
        or "%" in folder
        or folder.startswith(("=", "@"))
        or shlex.quote(folder) != folder
    ):
        return "the folder name holds a character a shell or a file system reads"
    folded = folder.casefold()
    if any(name != folder and name.casefold() == folded for name in taken):
        return "the folder name differs only in case from an entry of the team folder"
    return None


def check_clone_value(url: str, folder: str, taken: Collection[str]) -> str | None:
    """Why the pair must not reach a printed `git clone ... -- <url> <folder>`, or None when both
    pass. Every clone command the kit prints is built only after this returned None.

    The URL takes one of three forms, `https://host[:port]/path`, `ssh://[user@]host[:port]/path`
    or `user@host:path`, never starts with `-` and neither does its user or its scp-like path,
    carries no user information in an https URL and no password in any, and holds no character a
    shell reads, a `%` that begins no percent-encoded byte and a possible variable name between two
    `%` included (`_PERCENT_RE`). The folder is one name directly inside the team folder: no `/`,
    `\\`, drive letter or `..`, no leading `.` (which keeps out `.git`, `.claude`, `.codex` and
    `.vscode`), `-`, `=` or `@`, no device name Windows reserves, no character a shell reads (`%`
    included), and no case-folded match with a name in `taken`, the entries already in the team
    folder, other than itself. The reason names the rule, never the value."""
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


def _continues(line: str) -> bool:
    """Whether git reads the next line as part of `line`: it ends in a backslash that no other one
    escapes and that stands in no comment."""
    quoted = False
    escaped = False
    for char in line:
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif char in "#;" and not quoted:
            return False
    return escaped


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


def _config_entries(
    path: Path, text: str
) -> Iterator[tuple[re.Match[str], str, str | None]]:
    """Each entry of the git configuration `text` of the file `path`: its section's header, its key
    in lower case and its value as written, None for a key alone, a value continued on the next line
    read as git reads it (`_continues`). Could not measure, naming the line, for a line that does not
    parse as git configuration or a key before any section."""
    section: re.Match[str] | None = None
    lines = enumerate(text.splitlines(), start=1)
    for number, line in lines:
        whole = line
        while _continues(whole):
            whole = whole[:-1] + next(lines, (0, ""))[1]
        rest = whole.strip()
        header = _SECTION_RE.fullmatch(rest)
        if header is not None:
            section = header
            rest = header["rest"].strip()
        if not rest or rest[0] in "#;":
            continue
        entry = _KEY_RE.fullmatch(rest)
        if entry is None or section is None:
            raise CouldNotMeasure(
                path, number, "a line that does not parse as git configuration"
            )
        yield section, entry["key"].lower(), entry["value"]


def remote_urls(path: Path, text: str) -> dict[str, str]:
    """Each remote's first `url` in the git configuration `text` of the file `path`, by remote
    name; could not measure as `_config_entries` is."""
    remotes: dict[str, str] = {}
    for section, key, value in _config_entries(path, text):
        remote = _remote_name(section)
        if remote is not None and key == "url" and value is not None:
            remotes.setdefault(remote, _config_value(value))
    return remotes


def repository_remotes(repository: Path) -> dict[str, str]:
    """Each remote's address by name, read from `<repository>/.git/config` in process with no
    git run. Could not measure when that file is not a file, cannot be read, is not UTF-8 text
    or holds a line that does not parse."""
    return _remotes_in(repository / ".git" / "config")


def _remotes_in(config: Path) -> dict[str, str]:
    return remote_urls(config, _config_text(config))


def _config_text(config: Path) -> str:
    if not workspace.is_file(config):
        raise CouldNotMeasure(config, None, "it is not a file")
    try:
        return config.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise CouldNotMeasure(config, None, "it is not UTF-8 text") from None
    except OSError as error:
        raise CouldNotMeasure(
            config, None, f"it could not be read ({type(error).__name__})"
        ) from None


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


def _checked_packs(
    value: object,
) -> tuple[tuple[str, ...] | None, tuple[str, ...], str]:
    """The kit's packs in the list `value`, the other names in it, and why there are none, or why
    the list may lack one: a value that is no name, as `name@marketplace` is none, is left out."""
    if value is None:
        return None, (), f"no packs in {TEAM_KIT_FILE}"
    if not isinstance(value, list):
        return None, (), "packs not a list"
    names: list[str] = []
    others: list[str] = []
    problem = ""
    for item in cast("list[object]", value):
        if not isinstance(item, str) or not _PACK_NAME_RE.fullmatch(item):
            problem = "a pack value that is no name"
            continue
        pack = _PACK_OF.get(item, item)
        (names if pack in PACKS else others).append(pack)
    if problem and not names and not others:
        return None, (), problem
    return tuple(dict.fromkeys(names)), tuple(dict.fromkeys(others)), problem


def printed(text: str, instead: str = "?") -> str:
    """`text` with `instead` for each character that does not print: a control character, a line or
    a paragraph separator of any script, a mark without width. Blanks other than the space, and the
    two joiners that some scripts and emoji are spelled with, stay: a folder may be named so."""
    return "".join(
        instead
        if unicodedata.category(char) in _NOT_PRINTED and char not in _JOINERS
        else char
        for char in text
    )


def _plain(name: str) -> bool:
    """Whether a shell and git read `name`, a path or a branch that stands in a command between
    quotes, double or single, as that name and nothing more (`_PLAIN`). A character that does not
    print can hide some of it."""
    return (
        printed(name) == name
        and not name.startswith(":")
        and not any(part.startswith("-") for part in name.split("/"))
        and not any(sign in name for sign in _READ_SIGNS + _QUOTES)
    )


def _outside(path: str) -> bool:
    """Whether a path a team wrote names no folder inside the one it is read from: it is absolute,
    holds `..` or is that folder itself. Read with `/` and `\\` alike, since the same file is read
    on every member's system."""
    read = PureWindowsPath(path)
    return bool(read.anchor) or ".." in read.parts or not read.parts


def _in_another_repository(top: Path, parts: Sequence[str]) -> bool:
    """Whether the folder `parts` below `top`, or one on the way to it, is a repository."""
    return any(
        os.path.lexists(top.joinpath(*parts[:depth]) / workspace.GIT_ENTRY)
        for depth in range(1, len(parts) + 1)
    )


def _checked_docs_home(team_project: Path, value: object) -> tuple[str | None, str]:
    if value is None:
        value = DOCS_HOME
    if not isinstance(value, str):
        return None, f"{DOCS_HOME_KEY} is no text"
    if printed(value) != value:
        return None, f"{DOCS_HOME_KEY} holds a character that does not print"
    if _outside(value):
        return None, _DOCS_OUTSIDE
    home = PureWindowsPath(value).as_posix()
    if not _plain(home):
        return None, (
            f"{_DOCS} is a name that a shell or git can read as more than a folder; rename the "
            f"folder so that its path holds {_PLAIN}, and write that path"
        )
    inside = workspace.guard(team_project, home).path
    if inside is None:
        return None, (
            f"{_DOCS} leads out of the team project through a link; name a folder that is "
            "inside it"
        )
    # The folder it leads to, links followed, is where a doc would be written.
    parts = inside.relative_to(team_project.resolve()).parts
    if not parts:
        return None, _DOCS_OUTSIDE
    if {parts[0].casefold(), PurePosixPath(home).parts[0].casefold()} & NO_DOCS_HOME:
        return None, (
            f"{_DOCS} is a name that the team project uses for its tasks or for a file of its "
            "own; name another folder"
        )
    if workspace.GIT_ENTRY in (part.casefold() for part in parts):
        return None, f"{_DOCS} lies in git's own folder; name another folder"
    if _local_only((*parts, "page.md")) is not None:
        return None, (
            f"{_DOCS} lies in a folder of `.ai/` whose files stay on one machine; name another "
            "folder"
        )
    there = next(path for path in (inside, *inside.parents) if os.path.lexists(path))
    if not os.path.isdir(there):
        return None, f"{_DOCS} is no folder, or lies below a file; name a folder"
    if _in_another_repository(team_project, parts):
        return None, _DOCS_ELSEWHERE
    return home, ""


def _unread(problem: str, measured: bool = True) -> TeamKit:
    return TeamKit(problem, None, problem, None, problem, measured, None, problem)


def read_team_kit(team_project: Path) -> TeamKit:
    """`.ai/team-kit.toml` of the team project, each value checked before any use: `release` is
    a kit release (three numbers, as the kit's tags are written) or a 40-hex commit id, and each
    pack has a pack name's form: the manifest's are `packs`, any other is in `others`. `docs-home` is a folder inside the team project, which
    need not be there yet, also after its links are resolved: none in another repository, in `.git`
    or in a local-only folder of `.ai/`. A value that fails is None with its reason, and is never
    copied anywhere. A missing or malformed file gives no values, but a missing one leaves the docs
    home at `docs`; a file that is there and cannot be read (not a file, or refused by the system)
    is not measured."""
    path = team_project / TEAM_KIT_FILE
    try:
        if not workspace.is_file(path):
            if workspace.present(path):
                return _unread(f"{TEAM_KIT_FILE} is not a file", measured=False)
            docs_home = _checked_docs_home(team_project, None)
            missing = f"no {TEAM_KIT_FILE}"
            return TeamKit(missing, None, missing, None, missing, True, *docs_home)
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
    packs, others, packs_problem = _checked_packs(table.get("packs"))
    docs_home = _checked_docs_home(team_project, table.get(DOCS_HOME_KEY))
    return TeamKit(
        "", release, release_problem, packs, packs_problem, True, *docs_home, others
    )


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


def _move_lines(kit: TeamKit, release: str) -> list[str]:
    """The host's own commands to move to the team release; `release` has passed its check.
    Claude Code's are the steps of the adoption guide's "Stay on a numbered release"; Codex's
    pin, `--ref`, is from its documentation and was never run. `others`, the names the installed
    kit has no pack for, get no command: one can be a pack of the team's newer release, so the
    line that names them says where to look. With such names alone no command is printed, since
    its placeholder would invite one of them. A value left out as no name is said too: the steps
    remove the marketplace first, so a pack missing from the list would stay away unseen."""
    others = kit.others
    plugins = [_PLUGIN_NAMES[pack] for pack in kit.packs or ()]
    if not plugins and not others:
        plugins = ["<plugin of each pack>"]
    reinstall = [
        f"release:     claude plugin install {plugin}@{MARKETPLACE} --scope <the scope it had>"
        for plugin in plugins
    ]
    if others:
        lead = "not in this list" if plugins else "no command here for"
        reinstall.append(
            f"release:     {lead}: {', '.join(others)}: a pack of the kit's release "
            f"{release}, or a plugin of the team's own; look in that release first, then in the "
            "team's rules"
        )
    if kit.packs is not None and kit.packs_problem:
        reinstall.append(
            f"release:     not in this list: a value of packs in {TEAM_KIT_FILE} that is no pack "
            "name, such as one with its marketplace; look in the file"
        )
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
    line = f"packs: {', '.join(kit.packs) or 'none'}"
    if kit.others:
        line += (
            f"; other plugins, no packs of the installed kit: {', '.join(kit.others)}"
        )
    if kit.packs_problem:
        line += f"; unknown: {kit.packs_problem}"
    return line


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
        lines += _move_lines(kit, kit.release)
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


def _place_of_services(block: workspace.MarkedBlock) -> tuple[Path, Path]:
    """The folder the services of the map `block` sit in, and the main checkout of its team project
    (`_checkout_for`), in or beside which that folder is: a linked worktree has no service in it or
    beside it. Could not measure as `services_folder` is, and when a call of git failed."""
    tracked = block.tracked_location
    beside = not workspace.same_path(services_folder(block), tracked)
    checkout = _checkout_for(tracked)
    return (checkout.parent if beside else checkout), checkout


def services_at_main(
    block: workspace.MarkedBlock, rows: Sequence[spec_tables.TeamMapRow]
) -> tuple[Path, Path] | None:
    """`_place_of_services` of the map `block`, whose rows are `rows`, when it stands in a linked
    worktree; None for a map in the main checkout, and for one of a monorepo, each checkout of which
    holds the services as folders of its own. Could not measure as `_place_of_services` is, and only
    in a linked worktree when the map does not say where its services sit."""
    tracked = block.tracked_location
    if workspace.same_path(_checkout_for(tracked), tracked):
        return None
    folder, checkout = _place_of_services(block)
    if workspace.same_path(folder, checkout) and _reads_as_monorepo(
        tracked, checkout, rows
    ):
        return None
    return folder, checkout


def _checkout_for(tracked: Path) -> Path:
    """The main checkout of the team project `tracked`, or `tracked` itself where git names none, as
    for a worktree whose git folder is kept apart or is that of a submodule. Could not measure when
    git gave no answer."""
    try:
        return _main_checkout(tracked)
    except _NoMainCheckout:
        return tracked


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


def _compared_remote(remotes: dict[str, str], url: str) -> ServiceState:
    """`PRESENT` when the remote that counts names the repository that `url`, the Clone URL of the
    map, names (`_one_repository`); else `OTHER_REMOTE`, or `NO_REMOTE` for none at all. The one that
    counts is `origin`, or any where none has that name."""
    if not remotes:
        return ServiceState.NO_REMOTE
    found = [remotes["origin"]] if "origin" in remotes else remotes.values()
    cleaned = (clean_clone_url(each) for each in found)
    if any(each and _one_repository(each, url) for each in cleaned):
        return ServiceState.PRESENT
    return ServiceState.OTHER_REMOTE


def compared_remote(checkout: Path, url: str) -> ServiceState:
    """`_compared_remote` of a checkout whose `.git` may be a file too, as a worktree's or a
    submodule's is: git, run only then, says where its configuration lies. Could not measure when
    that cannot be read."""
    store = checkout / ".git"
    if not workspace.is_folder(store):
        try:
            store = _git_folder(checkout, "--git-common-dir")
        except _GitFailed as failed:
            raise CouldNotMeasure(checkout, None, failed.line) from None
    return _compared_remote(_remotes_in(store / "config"), url)


# An entry of git's list of files, `index`: ten numbers (the first and the third are the times at
# which git wrote the file, the seventh its kind), then the id, the flags and the name.
_ENTRY_NUMBERS = struct.Struct(">10I")
# What a clone's line says when its list of files is split (`_never_written`).
_SPLIT_LIST = (
    "whether all its files are there was not checked, since git keeps a part of its list of files "
    "in a second file (core.splitIndex); `git status` there lists as deleted each one that is missing"
)
_FLAGS = struct.Struct(">H")
_MORE_FLAGS = 0x4000
# Of the second flags: a sparse checkout keeps the file off the disk, or `git add -N` named it.
_LEFT_OUT = 0x6000
_IN_CONFLICT = 0x3000


def _never_written(
    folder: Path, index: bytes, id_length: int
) -> tuple[list[str], bool] | None:
    """The files that git's list `index` of the clone `folder` names, that are not there and that git
    never wrote: their entries hold no time, which git notes when it writes a file or finds it. A file
    that was deleted keeps its time until the deletion is staged and taken back. And whether these are
    all the files of the list that belong in the folder. Not read, and then no file is named: a list in
    git's version 4, which a setting asks for, and one that is damaged. None for a list that
    `core.splitIndex` keeps partly in a second file, which is not read either: the part that is here
    tells nothing about the whole."""
    found: list[str] = []
    every = True
    if index[:4] != b"DIRC" or int.from_bytes(index[4:8]) not in (2, 3):
        return [], False
    start = 12
    for _ in range(int.from_bytes(index[8:12])):
        at = start + _ENTRY_NUMBERS.size + id_length
        if at + 2 * _FLAGS.size > len(index):
            return [], False
        changed, _, written, _, _, _, kind, *_ = _ENTRY_NUMBERS.unpack_from(
            index, start
        )
        (flags,) = _FLAGS.unpack_from(index, at)
        at += _FLAGS.size
        more = 0
        if flags & _MORE_FLAGS:
            (more,) = _FLAGS.unpack_from(index, at)
            at += _FLAGS.size
        end = index.find(b"\0", at)
        if end < 0:
            return [], False
        name = index[at:end].decode("utf-8", "surrogateescape")
        start += (end - start) // 8 * 8 + 8
        if not name or more & _LEFT_OUT or f"{kind:o}" == _GITLINK:
            continue
        if changed or written or flags & _IN_CONFLICT or os.path.lexists(folder / name):
            every = False
        else:
            found.append(name)
    return None if _is_split(index, start, id_length) else (found, every)


def _is_split(index: bytes, at: int, id_length: int) -> bool:
    """Whether the parts after the entries of git's list `index`, which start at `at`, hold `link`,
    the one that names the second file of a split list. Each part is a name of 4 bytes, its length
    in 4 bytes and as many bytes; an id of the list itself ends the file."""
    while at + 8 <= len(index) - id_length:
        if index[at : at + 4] == b"link":
            return True
        at += 8 + int.from_bytes(index[at + 4 : at + 8])
    return False


def _refs_in(store: Path) -> set[bytes]:
    """The name of every branch, tag and remote branch in the git folder `store`. No part of such a
    name starts with a dot, as a file that a system adds to a folder does."""
    packed = (_read(store / "packed-refs") or b"").splitlines()
    names = {line.split(b" ", 1)[-1] for line in packed if line[:1].isalnum()}
    for folder, _, files in os.walk(store / "refs"):
        inside = Path(folder).relative_to(store)
        names |= {
            os.fsencode((inside / name).as_posix())
            for name in files
            if not name.startswith(".")
        }
    return names


def _settings(config: Path) -> list[tuple[re.Match[str], str, str | None]]:
    """The entries of the git configuration `config` (`_config_entries`); none when it does not read,
    which the check of the remote names."""
    try:
        return list(_config_entries(config, _config_text(config)))
    except CouldNotMeasure:
        return []


def _plain_settings(config: Path) -> dict[tuple[str, str], str]:
    """The entries of `config` whose section has no subsection, by section and key, in lower case."""
    return {
        (section["name"].lower(), key): _config_value(value or "").lower()
        for section, key, value in _settings(config)
        if section["sub"] is None
    }


def _since_clone(store: Path) -> tuple[bool, bool]:
    """By git's own log of `HEAD`: whether nothing touched `HEAD` since `git clone`, and whether it is
    still at the commit that was cloned, as after `git reset` or a new branch. After a commit, a pull
    or a plain `git stash`, a file that git's list holds with no time is mostly one a member deleted.
    git notes no stash by path there, and in a clone made with `-b <tag>` none at all."""
    log = (_read(store / "logs" / "HEAD") or b"").splitlines()
    if not log or b"\tclone: from " not in log[0]:
        return False, False
    moves = (line.partition(b" ") for line in log[1:])
    same = all(old and rest.startswith(old + b" ") for old, _, rest in moves)
    return len(log) == 1, same


# In the order to run them. No command changes a file that is there, so nothing a member changed
# meanwhile is lost; `git read-tree` would drop what is staged, so it is for a clone without a list.
_REPAIR_START = (
    "run in that folder, in this order: `git config core.longpaths true` (on Windows only, where git "
    "refuses a long path), "
)
_REPAIR_END = (
    "`git checkout-index --all --quiet`, `git status`; an error that one of them prints names what "
    "still stops it, and a file that the last one calls modified though nobody changed it was cut off: "
    "`git restore -- <file>` writes it anew"
)


def _fetch_and_switch(config: Path) -> str:
    """The commands for a clone with no branch checked out. git notes which branches to fetch only
    after a clone has fetched them, so a clone that was killed before that may lack the setting."""
    entries = _settings(config)
    names = {_remote_name(section) for section, key, _ in entries if key == "url"}
    names.discard(None)
    remote = "origin"
    if len(names) == 1:
        remote = str(names.pop())
    if not re.fullmatch(_USER, remote):
        remote = "<remote>"
    noted = any(
        _remote_name(section) and ":refs/remotes/" in (value or "")
        for section, _, value in entries
    )
    branches = "" if noted else f'`git remote set-branches --add {remote} "*"`, '
    return (
        f"{_REPAIR_START}{branches}`git fetch {remote}`, `git switch <branch>` with the branch the team "
        "works from; an error that one of them prints names what still stops it"
    )


def _has_packs(store: Path) -> bool:
    """Whether the git folder `store` holds a pack, or the part of one that a killed fetch left. Could
    not measure for a folder that may not be listed: `Path.glob` gives nothing for it, on some versions
    of Python below a closed folder too, and the clone would be called ready."""
    packs = store / "objects" / "pack"
    try:
        return any("pack" in name for name in os.listdir(packs))
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        raise CouldNotMeasure(
            packs, None, f"it could not be listed ({type(error).__name__})"
        ) from None


def _unfinished(folder: Path) -> tuple[str, str]:
    """The way out of a clone in `folder` that git did not finish, or "" for one it did, read from its
    `.git` with no git run; and, for a clone that could not be checked, why, or "". git writes its
    list of files, `index`, at the end of a checkout, so a clone that ended with "Clone succeeded, but
    checkout failed" has none, nor has one made with `--no-checkout` or one killed in its fetch. With
    the list there, `git read-tree` may have written it and no file: so a file it names is looked for
    too (`_never_written`), as long as nothing else was done in the clone (`_since_clone`), or none of
    them is there and `HEAD` is where the clone left it. A clone of a repository with no commit lacks
    no file. Not seen: a clone without the list whose branches git keeps in `reftable`; one that lacks
    a part of its files after `git add`, `git reset`, `git stash`, a forced checkout or a new branch,
    or whose log of `HEAD` is switched off or has expired; a file that was cut off; and what
    `_never_written` does not read, of which a split list is named where the clone would be judged.
    A finished new clone is taken for such a one after a deletion that was staged, or stashed where
    git does not note it (`_since_clone`), and taken back; the text names that cause."""
    store = folder / ".git"
    settings = _plain_settings(store / "config")
    if settings.get(("extensions", "worktreeconfig")) == "true":
        settings |= _plain_settings(store / "config.worktree")
    if settings.get(("core", "bare")) == "true":
        return "", ""
    index = _read(store / "index")
    if index is not None:
        long_ids = settings.get(("extensions", "objectformat")) == "sha256"
        listed = _never_written(folder, index, 32 if long_ids else 20)
        untouched, same_commit = _since_clone(store)
        if listed is None:
            return "", _SPLIT_LIST if untouched or same_commit else ""
        files, every = listed
        if not files or not (untouched or (every and same_commit)):
            return "", ""
        return (
            f"{len(files)} of the files git lists are not there, {_named(printed(files[0]))} first: "
            "git did not write them, or somebody deleted them here, and then leave it so; to write "
            f"them {_REPAIR_START}{_REPAIR_END}"
        ), ""
    if workspace.present(store / "reftable"):
        return "", ""
    busy = (
        "; `.git/index.lock` is there: wait while git still works in the folder, and remove that "
        "file when none does"
        if workspace.present(store / "index.lock")
        else ""
    )
    head = (_read(store / "HEAD") or b"").strip()
    branch = head.removeprefix(b"ref:").strip()
    refs = _refs_in(store)
    if branch in refs or _OBJECT_ID_RE.fullmatch(head):
        return (
            f"git stopped before all of them were written; {_REPAIR_START}`git read-tree HEAD`, "
            f"{_REPAIR_END}{busy}"
        ), ""
    # git gives `HEAD` this name while a clone fetches; an older git leaves only what it fetched.
    fetching = branch == b"refs/heads/.invalid"
    if refs or fetching or _has_packs(store):
        return (
            "git stopped before it checked a branch out; wait while a git clone still runs in the "
            "folder, then "
            f"{_fetch_and_switch(store / 'config')}{busy}"
        ), ""
    return "", ""


def _present(path: Path, url: str | None) -> tuple[ServiceState, str]:
    """The state of a folder that is there and what its line says besides, or ""; it reads files of
    the folder's `.git` and nothing else, and runs no git in it."""
    if not workspace.is_folder(path):
        return ServiceState.NOT_A_REPOSITORY, ""
    marker = path / ".git"
    if not workspace.present(marker):
        return ServiceState.NOT_A_REPOSITORY, ""
    if not workspace.is_folder(marker):
        raise CouldNotMeasure(
            marker,
            None,
            "it is a file, as a worktree's or a submodule's is, and the remote is read from a "
            ".git folder only",
        )
    state = (
        ServiceState.PRESENT
        if url is None
        else _compared_remote(repository_remotes(path), url)
    )
    if state is not ServiceState.PRESENT:
        return state, ""
    repair, unchecked = _unfinished(path)
    return (ServiceState.NO_FILES, repair) if repair else (state, unchecked)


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
            return Service(name, *_present(path, url))
    except CouldNotMeasure as problem:
        return Service(name, ServiceState.NOT_MEASURED, _where(problem, folder))
    if url is None:
        return Service(
            name, ServiceState.NO_CLONE_URL, "ask the team lead to fill its Clone URL"
        )
    command = f"git clone {LONG_PATHS} -- {url} {name}"
    return Service(name, ServiceState.MISSING, command=command)


def _named(entry: str) -> str:
    """`entry`, a folder's name, for a line: the command prints ASCII and a `?` for each other
    character, so a name with one says so."""
    return entry if entry.isascii() else f"{entry} (a name this command cannot print)"


def _held_elsewhere(
    folder: Path, entries: Sequence[str], named: Collection[str], url: str
) -> list[str]:
    """The folders of `folder`, none of them named by a row (`named`, case folded), that are a
    clone of `url`. A folder that cannot be measured, a worktree's included, is no clone to
    name."""
    found: list[str] = []
    for entry in sorted(entries):
        path = folder / entry
        if entry.startswith(".") or entry.casefold() in named:
            continue
        try:
            if not workspace.is_link(path) and _present(path, url)[0] in (
                ServiceState.PRESENT,
                ServiceState.NO_FILES,
            ):
                found.append(entry)
        except CouldNotMeasure:
            continue
    return found


def judge_services(
    folder: Path, rows: Sequence[spec_tables.TeamMapRow]
) -> list[Service]:
    """Each row's service. Two or more rows that name one folder, case folded, are all refused:
    no row can tell which clone that folder should hold. A missing service whose clone is there
    under another name gets that name and no clone command, which would make a second copy."""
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
        url = _clone_cell(row)
        service = judge_service(folder, row.service, url, entries)
        if service.state is ServiceState.MISSING and url is not None:
            held = _held_elsewhere(folder, entries, named, url)
            if held:
                service = Service(
                    row.service,
                    ServiceState.OTHER_FOLDER,
                    f"{', '.join(map(_named, held))}: a clone of its address; rename "
                    f"{'it' if len(held) == 1 else 'one of them'} to {row.service}, the name "
                    f"the kit finds the service by; {COMPOSE_FIRST}",
                )
        judged.append(service)
    return judged


def _with_own_folder(folder: Path, service: Service) -> Service:
    """`service` of the services folder `folder`, its line saying so when the place for a
    session's lessons and usage is an `.ai/` folder of its own, by the rule those writes follow. A
    service without one is its own place too while no team map counts beside it, as when the main
    checkout of a linked worktree has none: the line on the team block names that cause."""
    path = folder / service.name
    try:
        if (
            service.state is not ServiceState.PRESENT
            or not checks.marks_a_project(path / workspace.KIT_FOLDER)
            or workspace.resolve_kit_project(path).path != path.resolve()
        ):
            return service
    except CouldNotMeasure:
        return service  # The writes stop there, so nothing is kept.
    own = (
        "sessions there use its own .ai/ folder for lessons and usage, not the team "
        "project's (not counted as left)"
    )
    return replace(service, detail="; ".join(filter(None, (service.detail, own))))


def _service_line(service: Service) -> str:
    line = f"{service.name}: {service.state.value}"
    if service.detail:
        line += f": {service.detail}"
    return line


class TeamBlock(Enum):
    CURRENT = "current"
    NOT_CURRENT = "not current"
    # A committed block is there, and a member has nothing to do on this machine: neither counts
    # as left. The release's own line counts already where the releases differ.
    OTHER_TEXT = "other text"
    NOT_COMPARED = "not compared"
    NOT_MEASURED = "could not measure"


@dataclass(frozen=True)
class TeamBlockCheck:
    """`status`'s lines on the `CLAUDE.md` that holds the team block: the block's own, and
    the rules import's, outside the specs layout only where it is missing. `import_line` is None
    when the block's line already reports the file (absent, a link, or one that could not be
    measured); `import_missing` counts as left, in the specs layout alone."""

    state: TeamBlock
    line: str
    import_line: str | None = None
    import_missing: bool = False


# The command that writes the team block: `parent-claude` in the specs layout, where no commit
# carries the workspace folder's `CLAUDE.md`; service-index in a monorepo, whose `CLAUDE.md` is
# the team project's own and committed.
SERVICE_INDEX_WRITE = "service-index --write"
# Outside the specs layout that `CLAUDE.md` is committed, so one write serves every member.
LEAD_WRITES = "; the team lead runs it and commits the file, and members pull"
# The committed block is the text of the kit its writer ran. Another release writes another one, and
# so can another build of the same release, since an install that follows `main` keeps the release's
# number between two tags. Told to write, such a member would put their own kit's text there for
# everybody, so neither line below says that a member writes.
OTHER_TEXT = (
    "pull, and write nothing here; if this line stays, tell the team lead, who runs status and, when "
    f"it says the same there, {SERVICE_INDEX_WRITE}, and commits the file"
)
OTHER_RELEASE = (
    "not compared: each release writes its own text, and the installed kit is not at the "
    "team's release"
)

NO_IMPORT = (
    "rules import: missing in {path}: no import of the AGENTS.md beside it was found, so a session "
    "may not load the team's rules; unless your team means that, the team lead adds the line "
    "@AGENTS.md and commits the file (not counted as left)"
)


def _rules_import_line(path: Path, rules: RulesImport) -> str:
    """The line on the import `rules` of the `CLAUDE.md` at `path`, with its fix: `status`
    prints it for every file it can judge, `parent-claude` only where it adds no line."""
    if rules.present:
        return f"rules import: present in {path}"
    fix = rules.refusal or (
        f"no line imports {rules.line}; {PARENT_CLAUDE} --write adds it"
    )
    return f"rules import: missing in {path}: {fix}"


def _team_block_check(
    folder: Path, tracked: Path, compose: ComposeParentClaude, release: Release
) -> TeamBlockCheck:
    committed = workspace.same_path(folder, tracked)
    writer, tail = f"{PARENT_CLAUDE} --write", ""
    if committed:
        writer, tail = SERVICE_INDEX_WRITE, LEAD_WRITES
    try:
        # The map of `tracked`: a linked worktree of it, which `status` may have been asked about,
        # can stand on a commit with other services.
        _, rows = _map_of_main(tracked)
    except CouldNotMeasure as problem:
        return TeamBlockCheck(
            TeamBlock.NOT_MEASURED, f"team block: could not measure: {problem.what}"
        )
    try:
        parent = compose(folder, tracked, _services_of(rows))
    except CouldNotMeasure as problem:
        return TeamBlockCheck(
            TeamBlock.NOT_MEASURED,
            f"team block: could not measure: {_where(problem, folder)}",
        )
    if parent.link:
        # Left for the member, as any block that is not current is: the run measured it.
        return TeamBlockCheck(
            TeamBlock.NOT_CURRENT,
            f"team block: not current in {parent.path}: {parent.refusal}, then "
            f"{writer} writes it{tail}",
        )
    # An absent file has one thing left, the write that creates it with both blocks.
    rules = None if parent.absent else parent.rules_import
    import_line = None if rules is None else _rules_import_line(parent.path, rules)
    import_missing = rules is not None and not rules.present
    if committed:
        # Named and not left: a team may leave it out, and no member repairs a committed file.
        import_line = NO_IMPORT.format(path=parent.path) if import_missing else None
        import_missing = False
    if parent.block_current:
        return TeamBlockCheck(
            TeamBlock.CURRENT,
            f"team block: current in {parent.path}",
            import_line,
            import_missing,
        )
    if committed and parent.block_there:
        if release is Release.DIFFERS:
            return TeamBlockCheck(
                TeamBlock.NOT_COMPARED, f"team block: {OTHER_RELEASE}", import_line
            )
        return TeamBlockCheck(
            TeamBlock.OTHER_TEXT,
            f"team block: in {parent.path}, with another text than the installed kit writes: "
            f"{OTHER_TEXT}",
            import_line,
        )
    return TeamBlockCheck(
        TeamBlock.NOT_CURRENT,
        f"team block: not current in {parent.path}; {writer} writes it{tail}",
        import_line,
        import_missing,
    )


def _tracked_names(tracked: Path, *paths: str) -> frozenset[str]:
    """The paths git tracks in the team project `tracked`, only those of `paths` when some are
    given. Could not measure when git cannot say."""
    try:
        listed = _git(tracked, "ls-files", "-z", "--", *paths)
    except _GitFailed as failed:
        raise CouldNotMeasure(
            tracked, None, f"the files git tracks could not be listed: {failed.line}"
        ) from None
    return frozenset(
        name for name in listed.decode("utf-8", "surrogateescape").split("\0") if name
    )


def service_list_tracked(folder: Path) -> bool:
    """Whether the lead's list of service folders (`workspace.SERVICE_FOLDERS_FILE`) is in
    `folder`, the top folder of its repository, and git tracks it. Such a list decides for every
    reader, service-index's scan and `is_monorepo` alike: the repository is a monorepo whatever
    other repository sits inside it, a submodule or a member's own clone. It asks git nothing
    when no list is there. Could not measure when git cannot say."""
    name = workspace.SERVICE_FOLDERS_FILE
    return workspace.present(folder / name) and name in _tracked_names(folder, name)


def declaration_not_read(tracked: Path) -> str | None:
    """The line naming each file of `tracked` that names service folders and is not read, since
    a repository sits directly inside `tracked` and no list git tracks says otherwise
    (`service_list_tracked`), with the list to commit; None when nothing is left unread so."""
    names = list(workspace.declaring_files(tracked))
    inside = workspace.scan_workspace(tracked, tracked).repositories if names else ()
    if not inside or service_list_tracked(tracked):
        return None
    return (
        f"not read: {', '.join(names)}: {inside[0].name} is a repository directly inside this "
        "folder, so only such repositories are read as its services; if this folder is a "
        f"monorepo, name its service folders in {workspace.SERVICE_FOLDERS_FILE} and commit "
        "that file"
    )


def is_monorepo(tracked: Path) -> bool:
    """Whether the team project `tracked`, whose map names it as the folder its services sit in,
    is a monorepo, by the rule service-index takes its services by: git tracks the lead's list
    (`service_list_tracked`), or no repository sits directly inside it and a file git tracks
    there names its service folders (`workspace.declares_service_folders`). Only when such a
    file is there does it list what git tracks, read-only, in the team project alone, so a
    member's untracked file never makes one. A parent-layout team project names none, so a
    member's clone with no service cloned yet is never one; the known limit is one whose root
    commits a declaration of its own, which reads as a monorepo until a service is cloned beside
    it; `status` still lists its services, and `where` names the parent layout, where a row of its
    map holds a clone URL. Could not measure as `workspace.scan_workspace` and that rule are, and
    when git cannot list the tracked files."""
    if not workspace.declares_service_folders(tracked):
        return False
    if service_list_tracked(tracked):
        return True
    if workspace.scan_workspace(tracked, tracked).repositories:
        return False
    return _declares_in_git(tracked)


def _reads_as_monorepo(
    tracked: Path, checkout: Path, rows: Sequence[spec_tables.TeamMapRow]
) -> bool:
    """Whether the services of the map with `rows` are folders of its own checkout `tracked`, whose
    main one is `checkout`: a monorepo (`is_monorepo`), unless a row has a clone URL, which names a
    repository to clone and which only the lead's list outweighs."""
    cloned = any(_clone_cell(row) is not None for row in rows)
    if not workspace.same_path(tracked, checkout):
        # `is_monorepo` sees no repository in a linked worktree: they are in the main checkout.
        cloned |= _has_repository(checkout, frozenset(_services_of(rows)))
    return is_monorepo(tracked) and (not cloned or service_list_tracked(tracked))


def _declares_in_git(tracked: Path) -> bool:
    """Whether a file git tracks in the top folder `tracked` names its service folders, the last
    question of `is_monorepo`."""
    if not workspace.declares_service_folders(tracked):
        return False
    return workspace.declares_service_folders(tracked, _tracked_names(tracked))


def _without_own(
    tracked: Path, rows: Sequence[spec_tables.TeamMapRow]
) -> list[spec_tables.TeamMapRow]:
    """`rows` without those of the team project's own folders, whatever repository sits beside
    them: a file git tracks in `tracked` names its service folders, git tracks a file in the row's
    folder, and the row holds no clone URL."""
    if not workspace.declares_service_folders(tracked):
        return list(rows)
    names = _tracked_names(tracked)
    if not workspace.declares_service_folders(tracked, names):
        return list(rows)
    folders = {
        folder.as_posix() for name in names for folder in PurePosixPath(name).parents
    }
    return [
        row
        for row in rows
        if _clone_cell(row) is not None or row.service not in folders
    ]


def _names_repositories_only(tracked: Path, block: workspace.MarkedBlock) -> bool:
    """Whether the map `block` of `tracked` has a clone URL and no row for a folder of `tracked` itself.
    `status` reads its services as repositories to clone, whatever the root declares and before one is
    cloned."""
    rows = spec_tables.read_team_map(block.path, block.body, block.begin_line)
    cloned = any(_clone_cell(row) is not None for row in rows)
    return cloned and len(_without_own(tracked, rows)) == len(rows)


def _judged_rows(
    tracked: Path, checkout: Path, rows: Sequence[spec_tables.TeamMapRow]
) -> tuple[Sequence[spec_tables.TeamMapRow], str | None]:
    """The rows of the map of `tracked`, whose main checkout `checkout` holds its services, that may
    name a repository, and the `not read:` line of `declaration_not_read` there. A map with a clone
    URL and no row for a folder of `tracked` itself gets no such line: its services are
    repositories, whatever the root declares."""
    cloned = any(_clone_cell(row) is not None for row in rows)
    judged = _without_own(tracked, rows) if cloned else rows
    unread = not cloned or len(judged) < len(rows)
    return judged, declaration_not_read(checkout) if unread else None


def _monorepo_status(
    release: ReleaseCheck,
    tracked: Path,
    compose: ComposeParentClaude,
    own_line: str | None,
) -> Outcome:
    """`status` in a monorepo: the release and the team block of its own `CLAUDE.md` only. Its
    service folders come with the one clone, so no service is listed and nothing is cloned."""
    team_block = _team_block_check(tracked, tracked, compose, release.state)
    return _status_lines(
        release, tracked, (), team_block, services_listed=False, own_line=own_line
    )


def _own_clone_line(project: Path) -> str | None:
    """The line on the clone of the team project itself, when git did not finish it. A worktree's `.git`
    is a file, and no clone made it."""
    if not workspace.is_folder(project / ".git"):
        return None
    repair, _ = _unfinished(project)
    if not repair:
        return None
    return f"team project: {ServiceState.NO_FILES.value}: {repair}"


def _status_lines(
    release: ReleaseCheck,
    folder: Path,
    services: Sequence[Service],
    team_block: TeamBlockCheck | None,
    services_listed: bool = True,
    maps_line: str | None = None,
    own_line: str | None = None,
    room: Sequence[str] = (),
) -> Outcome:
    lines = [*release.lines]
    if own_line is not None:
        lines.append(own_line)
    if services_listed:
        lines.append(f"services in {folder}:")
    lines += [_service_line(service) for service in services]
    commands = [service.command for service in services if service.command]
    if commands:
        lines += room
        lines.append(f"clone plan, to run in {folder}:")
        lines += commands
    if maps_line is not None:
        lines.append(maps_line)
    if team_block is not None:
        lines.append(team_block.line)
        if team_block.import_line is not None:
            lines.append(team_block.import_line)
    left = sum(service.state is not ServiceState.PRESENT for service in services)
    left += release.state is not Release.MATCH
    left += maps_line is not None
    left += own_line is not None
    left += team_block is not None and team_block.state is TeamBlock.NOT_CURRENT
    left += team_block is not None and team_block.import_missing
    if (
        release.state is Release.NOT_MEASURED
        or any(service.state is ServiceState.NOT_MEASURED for service in services)
        or (team_block is not None and team_block.state is TeamBlock.NOT_MEASURED)
    ):
        return Outcome((*lines, "status: could not measure"), 2)
    if left:
        return Outcome((*lines, f"status: {left} left"), 1)
    return Outcome((*lines, "status: ready"), 0)


def _maps_line(folder: Path, services: Sequence[Service]) -> str | None:
    """The line on what stops, in the services folder `folder`, the map lookup or the lessons of a
    session in a service that is there, a second team map most often, by the rules those follow."""
    try:
        workspace.search_team_map(folder)
        for service in services:
            if service.state is ServiceState.PRESENT:
                workspace.resolve_kit_project(folder / service.name)
    except CouldNotMeasure as problem:
        return (
            f"team maps: {_where(problem, folder)}; sessions in the services stop at this: keep "
            f"one team project, in one copy, in {folder}, or repair the file named"
        )
    return None


def _room_lines(
    folder: Path, block: workspace.MarkedBlock, services: Sequence[Service]
) -> list[str]:
    """`clone_facts.room` for the services still to clone, on Windows, the one system with that limit;
    a clones block that does not read leaves every length unknown."""
    missing = [service.name for service in services if service.command]
    if os.name != "nt" or not missing:
        return []
    try:
        clones = clone_facts.read(block.tracked_location, block.path)
    except CouldNotMeasure:
        clones = {}
    return clone_facts.room(folder, missing, clones)


def _services_of(rows: Sequence[spec_tables.TeamMapRow]) -> list[str]:
    return list(dict.fromkeys(row.service for row in rows))


def _map_rows(
    project: Path,
) -> tuple[workspace.MarkedBlock, tuple[spec_tables.TeamMapRow, ...]]:
    """The team map that `workspace.find_team_map` finds for `project`, and its rows."""
    block = workspace.find_team_map(project)
    rows = spec_tables.read_team_map(block.path, block.body, block.begin_line)
    return block, rows


def _map_of_main(
    checkout: Path,
) -> tuple[workspace.MarkedBlock, tuple[spec_tables.TeamMapRow, ...]]:
    """`_map_rows` of the main checkout `checkout` of a linked worktree that has a team map. Could not
    measure, with the way out, when that checkout has none that reads: it can stand on a commit from
    before the map."""
    try:
        return _map_rows(checkout)
    except CouldNotMeasure as problem:
        raise CouldNotMeasure(
            checkout,
            None,
            f"the main checkout, {checkout}, has no team map that reads "
            f"({_where(problem, checkout)}); bring it to the default branch and ask again",
        ) from None


def status(project: Path, compose: ComposeParentClaude) -> Outcome:
    """`team-project status` on the absolute folder `project`: see the module docstring.
    `compose` gives the current team block, read in every layout but the parent layout with its
    map in `AGENTS.md`, which has none."""
    own_line = None
    try:
        own_line = _own_clone_line(project)
        block, rows = _map_rows(project)
        folder, checkout = _place_of_services(block)
        tracked = block.tracked_location
        release = release_check(tracked)
        same = workspace.same_path(folder, checkout)
        if same and _reads_as_monorepo(tracked, checkout, rows):
            return _monorepo_status(release, tracked, compose, own_line)
        judged, unread = _judged_rows(tracked, checkout, rows) if same else (rows, None)
        services = [_with_own_folder(folder, x) for x in judge_services(folder, judged)]
    except CouldNotMeasure as problem:
        release = release_check(project)
        own = () if own_line is None else (own_line,)
        stop = problem.render(project)
        return Outcome((*release.lines, *own, stop, "status: could not measure"), 2)
    team_block = None
    # With some rows its own folders, its `CLAUDE.md` is checked as a monorepo's is.
    if not same or block.in_map_file or len(judged) < len(rows):
        team_block = _team_block_check(folder, checkout, compose, release.state)
    maps_line = _maps_line(folder, services)
    outcome = _status_lines(
        release,
        folder,
        services,
        team_block,
        maps_line=maps_line,
        own_line=own_line,
        room=_room_lines(folder, block, services),
    )
    if unread is None:
        return outcome
    return Outcome((unread, *outcome.lines), outcome.exit_code)


def parent_claude(project: Path, write: bool, compose: ComposeParentClaude) -> Outcome:
    """`team-project parent-claude [--write]` on the absolute folder `project`: the workspace
    folder's `CLAUDE.md` with the current team block, and with the import of the specs
    repository's `AGENTS.md` when it has none, shown as a diff, and written only with `write`.
    Where no import can be added, the answer says why and the exit code stays the block's.
    Refused with exit 2 outside the specs layout and where that `CLAUDE.md` is a link, and
    nothing written."""
    try:
        # From a linked worktree it is the file that every session beside the main checkout loads.
        given = workspace.find_team_map(project).tracked_location
        tracked = _checkout_for(given)
        inside = workspace.same_path(given, tracked)
        block, rows = _map_rows(tracked) if inside else _map_of_main(tracked)
        folder = services_folder(block)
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
                f"refused: {parent.path}: {parent.refusal}",
                f"{PARENT_CLAUDE}: refused; nothing written",
            ),
            2,
        )
    rules = parent.rules_import
    no_import = (
        ()
        if rules is None or not rules.refusal
        else (_rules_import_line(parent.path, rules),)
    )
    if parent.current:
        return Outcome(
            (
                f"{parent.path}: holds the current team block",
                *no_import,
                f"{PARENT_CLAUDE}: current",
            ),
            0,
        )
    if not write:
        return Outcome(
            (
                *parent.diff,
                f"{parent.path}: would be {len(parent.after)} bytes",
                *no_import,
                f"{PARENT_CLAUDE}: not written; run it again with --write to write it",
            ),
            0,
        )
    try:
        size = workspace.write_file(folder, parent.path, parent.after, parent.before)
    except CouldNotMeasure as problem:
        return Outcome(
            (
                problem.render(folder),
                f"{PARENT_CLAUDE}: could not measure; nothing written",
            ),
            2,
        )
    return Outcome(
        (
            f"{parent.path}: {size} bytes after writing",
            *no_import,
            f"{PARENT_CLAUDE}: written",
        ),
        0,
    )


# --- preflight ------------------------------------------------------------------------------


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
class _TreeEntry:
    """One path a commit adds or changes, as `git log --raw` gives it: `kind` is `blob` (a file
    or a link), `tree` (a folder) or `commit` (a gitlink), and `commit` is that commit's id."""

    kind: str
    object_id: str
    path: str
    commit: str


@dataclass(frozen=True)
class SentCopy:
    """One copy a commit or a push could send: where it sits, and what its content is refused for,
    each reason with its line (`leak_check.reasons`); the content itself, which can be large, is
    not kept. A gitlink or a folder has none, so `reasons` is None and it is judged by its path
    alone. A folder is not judged by the local-only rule: such a folder is committed for its own
    `.gitignore`, and each file in it is judged. `commit` is the id of the commit that sends the
    copy, empty for one of the index or the working tree. `staged` marks an index copy whose
    working copy is another one, or gone. `notes` is what a Markdown file is noted for and not
    refused (`leak_check.notes`)."""

    path: str
    reasons: Mapping[str, int] | None = None
    notes: Mapping[str, int] = field(default_factory=dict[str, int])
    folder: bool = False
    commit: str = ""
    staged: bool = False


@dataclass(frozen=True)
class SentCopies:
    """What `preflight` reads: the files a first commit would hold, and every copy that commit
    and the push could send, each kind counted; `submodules` is whether a gitlink is among them or
    in the index."""

    files: tuple[str, ...]
    copies: tuple[SentCopy, ...]
    staged: int
    working: int
    held: int
    submodules: bool


@dataclass(frozen=True)
class _CommitTexts:
    """What a commit sends beside its files: its message, and each of its headers but `author` and
    `committer` by its name, for each header its whole text. `short` is the commit's short id."""

    short: str
    message: bytes
    headers: Mapping[str, bytes]


_OBJECT_ID_RE = re.compile(rb"[0-9a-f]{40,64}")
_GITLINK = "160000"
_FOLDER = "040000"
_GONE = "000000"
# The commits a push to `origin` would send, as `git log` takes them (`_next_push`). What another
# remote holds counts for nothing: `origin` does not have it. The first push to `origin` sends a
# whole branch, and which one is not known here, so every local branch is read. Once a
# remote-tracking ref of `origin` exists, a push from here sends what `HEAD` holds and no such ref
# holds; the other local branches are the person's own and are not read. A merge in progress adds
# the commits it brings in to either.
_ORIGIN_REFS = "refs/remotes/origin/"
_FIRST_PUSH = "--branches"
_NOT_HELD = ("--not", "--remotes=origin")
# What is there while git is in the middle of an operation in which `git switch` fails.
_IN_PROGRESS = (
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "rebase-merge",
    "rebase-apply",
    "sequencer",
)
# How many objects one `git cat-file` is asked for: their contents are held together until each
# is judged, and a first push reads every version of every file.
_OBJECTS_AT_ONCE = 64
# The files a member's session, checks and team-block write in the team project read, which a setting
# of the lead's own, such as a global excludes file, can keep out of the commit without a word.
_TEAM_FILES = (
    "AGENTS.md",
    "CLAUDE.md",
    workspace.MAP_FILE,
    TEAM_KIT_FILE,
    TEAM_RULES_FILE,
    workspace.SERVICE_FOLDERS_FILE,
)
# How a git-lfs pointer begins, and its line that names the content git-lfs keeps for it.
_LFS_POINTER = b"version https://git-lfs"
_LFS_CONTENT_RE = re.compile(rb"^oid sha256:([0-9a-f]{64})\r?$", re.MULTILINE)
# A whole pointer. A text that only begins like one is a file to git-lfs, which keeps no content for
# it.
_LFS_WHOLE_RE = re.compile(
    rb"version \S+\r?\n(?:ext-\S+ \S+\r?\n)*oid sha256:[0-9a-f]{64}\r?\nsize [0-9]+\s*"
)
# The one reason that makes a run could not measure: what git-lfs would upload was not read.
_NOT_HERE = "the content git-lfs keeps for it is not on this machine"
# How the refusal of a file ends whose folder is never sent.
_STAYS_HERE = (
    "; take it out of the index and of the commits that were not pushed, and name the folder in "
    ".gitignore"
)
# How the refusal of a commit's header ends. That of a merged signed tag holds the tag's text.
_TAG_HEADER = "mergetag"
_MERGE_THE_COMMIT = (
    "; merge again without the tag's text: go back before that merge (git reset --keep "
    "<commit>~1, when it is the last commit of the branch you are on), then git merge "
    "'<tag>^{commit}', with each tag that merge took in, and solve its conflicts again"
)
_COMMIT_AGAIN = "; make that commit again without this header"
# A header's name that is shown. Any other can hold a value, such as a URL with a password.
_HEADER_NAME_RE = re.compile(r"[A-Za-z0-9-]+")
# What a push can send and no run reads, and what a run judges though no push sends it. The last is
# said only of a project that has a submodule.
_NOT_READ = (
    "A tag is not read, nor is a commit that only a tag holds, nor the author and the committer of "
    "a commit.",
    "A file that a filter stores in another form, such as an encrypted one, is also judged as it "
    "lies here, so it can be refused though the push sends no value.",
)
_SUBMODULES_NOT_READ = "The commits of a submodule are not read."
# The three for a folder that can be part of the repository itself. There no commit may be wrong.
_NOT_NAMED = (
    "; if the folder is part of this repository, name each service folder of this repository in "
    f"{workspace.SERVICE_FOLDERS_FILE}, which git must track; if not,{_STAYS_HERE.removeprefix(';')}"
)
_NAMED_WITH_A_URL = (
    "; the team map gives that service a clone URL: write - there if the folder is part of this "
    f"repository; if not,{_STAYS_HERE.removeprefix(';')}"
)
_TAKEN_FOR_A_REPOSITORY = (
    "; if the folder is part of this repository, do what the line not read: above says; if not,"
    f"{_STAYS_HERE.removeprefix(';')}"
)


@dataclass(frozen=True)
class _Push:
    """The next push of the team project to `origin`: its commits as `git log` takes them, empty
    when there is none to send; the words that say where they are; why it is refused, each reason
    with the way out; and on a later push the parents of the next commit, `HEAD` and what a merge
    in progress brings in, whose own files `origin` holds or `commits` send. `branch` is the local
    name of the branch it sends, empty when that is not known. `later` is whether `origin` holds
    commits already."""

    commits: tuple[str, ...]
    where: str
    refusals: tuple[str, ...] = ()
    parents: tuple[str, ...] = ()
    branch: str = ""
    later: bool = False


def _index_entries(project: Path) -> list[_Entry]:
    entries: list[_Entry] = []
    for record in _git(project, "ls-files", "-s", "-v", "-z").split(b"\0"):
        if not record:
            continue
        head, _, name = record.partition(b"\t")
        tag, mode, object_id, _ = head.decode("ascii", "replace").split(" ", 3)
        entries.append(_Entry(mode, object_id, os.fsdecode(name), tag == "H"))
    return entries


def _listed(project: Path, *flags: str) -> list[str]:
    """The paths `git ls-files` lists for `flags`."""
    out = _git(project, "ls-files", "-z", *flags)
    return [os.fsdecode(name) for name in out.split(b"\0") if name]


def _left_out(project: Path) -> list[str]:
    """A line for each of `_TEAM_FILES` that is there, not tracked, and ignored by git."""
    ignored = ("--others", "--ignored", "--exclude-standard")
    return [
        f"left out: {relative}: git ignores it, so no member gets it; git check-ignore -v "
        f"{relative} names the rule, git add -f {relative} adds it"
        for relative in _listed(project, *ignored, "--", *_TEAM_FILES)
    ]


def _kind(mode: str) -> str:
    if mode == _FOLDER:
        return "tree"
    return "commit" if mode == _GITLINK else "blob"


def _unsent_entries(project: Path, commits: Sequence[str]) -> list[_TreeEntry]:
    """Every path the push of `commits` (`_Push.commits`) would send: what each of them adds or
    changes, folders and gitlinks included. A root commit is read against nothing, and of a merge
    only what differs from every parent, all in one `git log --raw` call: what it took over from
    one is judged where that parent's commits are sent, and `origin` may hold them. A path a
    commit deletes is left out: the commit that added it is judged where it is sent. The entries of
    a commit stand before those of the commits below it, whatever their dates."""
    if not commits:
        return []
    out = _git(
        project,
        "log",
        *commits,
        "--date-order",
        "--raw",
        "-t",
        "-z",
        "--no-renames",
        "--root",
        "--diff-merges=combined",
        "--no-abbrev",
        "--ignore-submodules=none",
        "--no-show-signature",
        "--no-color",
        # Else git writes the commit's id in the encoding that `i18n.commitEncoding` names.
        "--encoding=UTF-8",
        "--format=%H",
        # Without it git refuses `HEAD` in a project that holds a file of that name.
        "--",
    )
    tokens = out.split(b"\0")
    entries: list[_TreeEntry] = []
    commit = ""
    at = 0
    while at < len(tokens):
        record = tokens[at].strip(b"\n")
        at += 1
        if not record:
            continue
        if _OBJECT_ID_RE.fullmatch(record):
            commit = record.decode("ascii")
            continue
        fields = record.decode("ascii", "replace").split(" ")
        # One colon, one mode and one object id for each parent, then the commit's own.
        parents = len(record) - len(record.lstrip(b":"))
        if not parents or len(fields) != 2 * parents + 3 or at >= len(tokens):
            raise CouldNotMeasure(
                project, None, "git log gave a change line it does not document"
            )
        mode, object_id = fields[parents], fields[2 * parents + 1]
        path = os.fsdecode(tokens[at])
        at += 1
        if mode != _GONE:
            entries.append(_TreeEntry(_kind(mode), object_id, path, commit))
    return entries


def _headers(commit: bytes) -> dict[str, bytes]:
    """The headers of the raw `commit` by name, each with its name and its further lines, those
    without the space that marks them. Several of one name, as after a merge of several tags, are
    one text."""
    found: dict[str, list[bytes]] = {}
    name = ""
    for line in commit.partition(b"\n\n")[0].split(b"\n"):
        if line.startswith(b" "):
            line = line[1:]
        else:
            name = line.partition(b" ")[0].decode("utf-8", "replace")
        found.setdefault(name, []).append(line)
    return {name: b"\n".join(lines) for name, lines in found.items()}


def _unsent_texts(project: Path, commits: Sequence[str]) -> dict[str, _CommitTexts]:
    """The message and the headers of each commit of `commits` (`_Push.commits`), by its id: the
    push sends them with the commit. The message stands there twice, as git reads it in the
    encoding the commit names (`i18n.commitEncoding`) and as the commit holds it: where that name
    is wrong, the first is another text."""
    if not commits:
        return {}
    out = _git(
        project,
        "log",
        *commits,
        "-z",
        "--no-show-signature",
        "--no-color",
        "--encoding=UTF-8",
        "--format=%H %h%n%B",
        # As in `_unsent_entries`: a file may be named `HEAD`.
        "--",
    )
    read: dict[str, tuple[str, bytes]] = {}
    for record in out.split(b"\0"):
        head, _, message = record.partition(b"\n")
        commit, _, short = head.decode("ascii", "replace").partition(" ")
        if commit:
            read[commit] = (short, message)
    held = _blobs(project, list(read))
    texts: dict[str, _CommitTexts] = {}
    for commit, (short, message) in read.items():
        headers = _headers(held[commit])
        texts[commit] = _CommitTexts(
            short,
            message + b"\n" + held[commit].partition(b"\n\n")[2],
            {
                name: text
                for name, text in headers.items()
                if name not in ("author", "committer")
            },
        )
    return texts


def _read(path: Path) -> bytes | None:
    """The bytes of the file at `path`, or None when nothing is there."""
    try:
        return path.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"it could not be read ({type(error).__name__})"
        ) from None


def _lfs_store(project: Path) -> Path:
    """The folder in which git-lfs keeps its contents: `lfs/objects` in the common git folder, or
    where `lfs.storage` puts it. As git-lfs's page on its settings says, a value that is no
    absolute path starts at the git folder."""
    named = _git(project, "config", "--default", "", "--get", "lfs.storage")
    folder = os.fsdecode(named.rstrip(b"\n")) or "lfs"
    return _git_folder(project, "--git-common-dir") / folder / "objects"


def _content_reasons(
    project: Path, store: Path, content: bytes, paths: Collection[str]
) -> dict[str, int]:
    """What `content`, that of a file at each of `paths`, is refused for. For a git-lfs pointer
    that counts for the content it names too, which git-lfs uploads with the push: from `store`,
    or else from a working copy at one of `paths` that holds it. In neither, it is `_NOT_HERE`."""
    own = leak_check.reasons(content)
    named = (
        _LFS_CONTENT_RE.search(content) if content.startswith(_LFS_POINTER) else None
    )
    if named is None:
        return own
    name = named[1].decode("ascii")
    kept = _read(store / name[:2] / name[2:4] / name)
    if kept is None:
        copies = (_working_copy(project, path) for path in paths)
        kept = next(
            (
                copy
                for copy in copies
                if copy is not None and hashlib.sha256(copy).hexdigest() == name
            ),
            None,
        )
    if kept is not None:
        return {**leak_check.reasons(kept), **own}
    return {**own, _NOT_HERE: 0} if _LFS_WHOLE_RE.fullmatch(content) else own


def _content_notes(content: bytes, paths: Collection[str]) -> dict[str, int]:
    """What `content` is noted for, when a Markdown file is among `paths`."""
    is_page = any(path.casefold().endswith(".md") for path in paths)
    return leak_check.notes(content) if is_page else {}


def sent_copies(project: Path, push: _Push) -> SentCopies:
    """Every copy a first commit and the push of it and of the commits of `push` could send.

    - Each index entry, both copies: the index copy, and the working copy, which the commit's
      `git add` would stage instead. The working copy is read for every entry still there, so
      one that differs and an intent-to-add entry are both read; one equal to the index copy
      gives the same verdict.
    - The working copy of each untracked file.
    - Every path the push would send (`_unsent_entries`), folders and gitlinks included, and
      the content of each file there, a git-lfs pointer's own content too (`_content_reasons`),
      once for each commit that sends it, the newest first.

    On a later push an index entry that one of `_Push.parents` holds is left out: `origin` holds
    it, or a commit read here sends it. So is a working copy in which git, asked with `ls-files
    -m`, finds no change from its index entry, line endings and filters read as git reads them.
    One git does not compare (`_Entry.compared`) is read, and so is one whose index entry is a
    git-lfs pointer sent here: git-lfs uploads its content.

    Each is judged as it is read. A working copy is read as `_working_copy` reads it, at a
    gitlink's path too, where a file or a link may now stand.
    """
    every = _index_entries(project)
    untracked = _listed(project, "--others", "--exclude-standard")
    same = {
        entry for commit in push.parents for entry in _tree_entries(project, commit)
    }
    index = [entry for entry in every if entry not in same]
    held = _unsent_entries(project, push.commits)
    paths: dict[str, set[str]] = {}
    for entry in index:
        if entry.mode != _GITLINK:
            paths.setdefault(entry.object_id, set()).add(entry.path)
    for entry in held:
        if entry.kind == "blob":
            paths.setdefault(entry.object_id, set()).add(entry.path)
    store = _lfs_store(project)
    judged: dict[str, dict[str, int]] = {}
    noted: dict[str, dict[str, int]] = {}
    pointers: set[str] = set()
    ordered = sorted(paths)
    for at in range(0, len(ordered), _OBJECTS_AT_ONCE):
        for name, blob in _blobs(project, ordered[at : at + _OBJECTS_AT_ONCE]).items():
            judged[name] = _content_reasons(project, store, blob, paths[name])
            noted[name] = _content_notes(blob, paths[name])
            if blob.startswith(_LFS_POINTER):
                pointers.add(name)
    changed = set(_listed(project, "-m"))
    tracked = [
        entry.path
        for entry in every
        if (
            not push.parents
            or entry.path in changed
            or not entry.compared
            or entry.object_id in pointers
        )
        and workspace.present(project / entry.path)
    ]
    staged = [
        SentCopy(
            entry.path,
            None if entry.mode == _GITLINK else judged[entry.object_id],
            noted.get(entry.object_id, {}),
            staged=entry.path in changed or not entry.compared,
        )
        for entry in index
    ]
    working: list[SentCopy] = []
    for path in (*tracked, *untracked):
        content = _working_copy(project, path)
        working.append(
            SentCopy(path)
            if content is None
            else SentCopy(
                path,
                _content_reasons(project, store, content, (path,)),
                _content_notes(content, (path,)),
            )
        )
    history = [
        SentCopy(
            entry.path,
            judged[entry.object_id] if entry.kind == "blob" else None,
            noted.get(entry.object_id, {}),
            folder=entry.kind == "tree",
            commit=entry.commit,
        )
        for entry in held
    ]
    files = tuple(sorted({entry.path for entry in every} | set(untracked)))
    return SentCopies(
        files,
        (*staged, *working, *history),
        len(staged),
        len(working),
        len({(entry.kind, entry.object_id, entry.path) for entry in held}),
        any(entry.mode == _GITLINK for entry in every)
        or any(entry.kind == "commit" for entry in held),
    )


def _refs(project: Path, *args: str) -> list[str]:
    """The full names of the refs `git for-each-ref` lists for `args`."""
    out = _git(project, "for-each-ref", "--format=%(refname)", *args)
    return [os.fsdecode(name) for name in out.split(b"\n") if name]


def _git_folder(project: Path, which: str) -> Path:
    """The team project's git folder: `--git-dir`, its own worktree's, or `--git-common-dir`."""
    return project / os.fsdecode(_git(project, "rev-parse", which).rstrip(b"\n"))


def _next_push(project: Path) -> _Push:
    """What the next push of the team project to `origin` sends (`_FIRST_PUSH`, `_NOT_HELD`). A
    detached `HEAD` is no branch a push could send, so it is refused. The first push sends exactly
    one branch, so more than one is refused too; once a remote-tracking ref of `origin` exists,
    other local branches do not matter."""
    heads = "refs/heads/"
    git_folder = _git_folder(project, "--git-dir")
    # One line for each commit a merge in progress brings in.
    merge_head = _read(git_folder / "MERGE_HEAD") or b""
    merged = merge_head.decode("ascii", "replace").split()
    current = os.fsdecode(_git(project, "branch", "--show-current").rstrip(b"\n"))
    refusals: tuple[str, ...] = ()
    if not current:
        first = (
            "finish or quit the rebase, git am, merge, cherry-pick or revert that git status "
            "names, "
            "then, if HEAD is still detached, "
            if any(workspace.present(git_folder / name) for name in _IN_PROGRESS)
            else ""
        )
        refusals = (
            f"HEAD is detached, so there is no branch to push; {first}run git switch -c "
            "<branch>, which keeps its commits and your changes",
        )
    if not _refs(project, "--count=1", _ORIGIN_REFS):
        branches = [name.removeprefix(heads) for name in _refs(project, heads)]
        if len(branches) > 1:
            refusals += (
                f"more than one branch to push ({', '.join(branches)}); the first push sends "
                # In one line, so that a tag that was not made deletes no branch. The branch's full
                # name, because git reads a tag of the same name first.
                "exactly one: for each branch that is not pushed run git tag --no-sign <tag> "
                "refs/heads/<branch> && git branch -D <branch>, which keeps its commits",
            )
        return _Push(
            # A detached `HEAD` can hold commits that no branch does.
            (_FIRST_PUSH, *(() if current else ("HEAD",)), *merged),
            "on the local branches",
            refusals,
            # Before the first commit no branch is there yet, and `HEAD` names the one to come.
            branch="" if refusals else "".join(branches) or current,
        )
    where = "in the unpushed commits of HEAD"
    if current and f"{heads}{current}" not in _refs(project, f"{heads}{current}"):
        return _Push((), where, branch=current, later=True)
    parents = ("HEAD", *merged)
    return _Push((*parents, *_NOT_HELD), where, refusals, parents, current, later=True)


def _mapped_services(project: Path) -> tuple[dict[str, str], str | None]:
    """The folder names of the team map's rows, case folded, when the services are repositories
    that sit in the team project itself (the parent layout), and the `not read:` line of
    `_judged_rows`, which says why a monorepo's own folders count as such; none in the specs
    layout, where the services sit beside it. In a monorepo (`is_monorepo`), whose service folders
    are its own, only a row with a clone URL names such a repository: service-index writes none
    there, and keeps the `-` a person writes. Each name has what a refusal adds: there, why, with
    the way out."""
    block = workspace.find_team_map(project)
    _, rows = spec_tables.read_team_map_table(block.path, block.body, block.begin_line)
    if not workspace.same_path(services_folder(block), project):
        return {}, None
    way, unread = _STAYS_HERE, None
    if is_monorepo(project):
        rows = [row for row in rows if _clone_cell(row) is not None]
        way = _NAMED_WITH_A_URL
    else:
        _, unread = _judged_rows(project, project, rows)
        if unread is not None:
            way = _TAKEN_FOR_A_REPOSITORY
    return dict.fromkeys((row.service.casefold() for row in rows), way), unread


def _submodules(project: Path) -> frozenset[str]:
    """The paths the `.gitmodules` that git tracks names, read from the index: a file no commit
    holds makes no submodule for another member."""
    if not _listed(project, "--", ".gitmodules"):
        return frozenset()
    out = _git(project, "config", "--blob", ":.gitmodules", "-z", "--list")
    paths: set[str] = set()
    for record in out.split(b"\0"):
        key, _, value = os.fsdecode(record).partition("\n")
        if key.startswith("submodule.") and key.endswith(".path"):
            paths.add(value.strip("/"))
    return frozenset(paths)


def _is_repository(project: Path, folder: str) -> bool:
    """Whether `folder` holds a `.git` of its own. A link below the top folder is none, whatever
    it leads to, the team project itself included: git commits its text."""
    path = project / folder
    if "/" in folder and workspace.is_link(path):
        return False
    return workspace.present(path / ".git")


def _embedded(project: Path, paths: Sequence[str]) -> frozenset[str]:
    """Each of `paths`, and each folder above one, that is a repository of its own and no
    submodule. git stages such a folder as a gitlink that names no address, so every other member
    gets an empty folder."""
    folders: set[str] = set()
    for relative in paths:
        parts = PurePosixPath(relative).parts
        folders |= {"/".join(parts[:depth]) for depth in range(1, len(parts) + 1)}
    found = frozenset(name for name in folders if _is_repository(project, name))
    return found - _submodules(project) if found else found


def _local_only(parts: Sequence[str]) -> str | None:
    """The local-only folder a path lies under, at any depth, since a service folder of a monorepo
    can hold an `.ai/` of its own; or None. That folder's own `.gitignore` is meant to be
    committed and lies under none."""
    for at in range(1, len(parts)):
        if parts[at - 1].casefold() != ".ai":
            continue
        if parts[at].casefold() not in LOCAL_ONLY_FOLDERS:
            continue
        if list(parts[at + 1 :]) != [".gitignore"]:
            return "/".join(parts[: at + 1])
    return None


def _working_copy(project: Path, relative: str) -> bytes | None:
    """The content `git add` would stage for the working entry at `relative`, read as git reads it.

    - A link: its target text, which is what git commits; the link is never followed.
    - A regular file: its bytes.
    - Anything else is not there, None: a folder (a nested repository or a gitlink's checkout), a
      FIFO or another special file, whose content git never stages and whose read could block, an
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
            return os.fsencode(os.readlink(path))
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        return path.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"it could not be read ({type(error).__name__})"
        ) from None


def _path_refusal(
    copy: SentCopy, services: Mapping[str, str], embedded: Collection[str]
) -> dict[str, str]:
    """Why `copy` must not be sent whatever it holds, with the way out, or nothing: `services` is
    `_mapped_services`' answer, whose names hold a `/` in a monorepo (`apps/web`), and `embedded`
    is `_embedded`'s. A folder of the map in which no repository lies can be part of this one."""
    parts = PurePosixPath(copy.path).parts
    for depth in range(1, len(parts) + 1):
        folder = "/".join(parts[:depth])
        way = services.get(folder.casefold())
        if way == _STAYS_HERE and folder not in embedded:
            way = _NOT_NAMED
        if way is not None or folder in embedded:
            shown = leak_check.masked_name(folder)
            return {f"a file under the service folder {shown}": way or _STAYS_HERE}
    local = None if copy.folder else _local_only(parts)
    if local is None:
        return {}
    shown = leak_check.masked_name(local)
    return {f"a file under the local-only folder {shown}": _STAYS_HERE}


def _own_refusals(copy: SentCopy) -> dict[str, str]:
    """What `copy` is refused for by its content and its name, each reason with the way out. The
    name of a folder stands in the path of each file in it. A gitlink has no content, and the list
    of refused names is one of files."""
    if copy.folder:
        return {}
    found = {
        reason: "" if reason == _NOT_HERE else leak_check.way_out(reason)
        for reason in copy.reasons or {}
    }
    why = None if copy.reasons is None else refused_name(copy.path)
    if why is not None:
        found[why] = (
            "; take it out of the index and of the commits that were not pushed and name it in "
            ".gitignore, or, when it holds nothing secret, keep it as an example file such as "
            f"{leak_check.masked_name(PurePosixPath(copy.path).name)}.example"
        )
    for reason in leak_check.name_reasons(copy.path):
        found[f"its name {reason}"] = (
            "; give it another name, also in the commits that were not pushed"
        )
    return found


@dataclass(frozen=True)
class _Refusal:
    """One line of what must not be sent. `in_commit` is whether a commit that holds it is to be
    made again, and `measured` is False for a content that could not be read."""

    said: str
    in_commit: bool = False
    measured: bool = True


def _refusal(
    path: str,
    reason: str,
    way: str,
    copies: Sequence[SentCopy],
    short: Mapping[str, str],
) -> _Refusal:
    """The refusal of the file `path` for `reason`, which each of `copies` gives, in the order of
    `sent_copies`: with the oldest commit that holds it, the line there and how many later versions
    hold it, or, when no commit does, with the line in the working copy, else in the index copy.
    `short` holds the short id of each commit."""
    sent = [copy for copy in copies if copy.commit]
    copy, place = (sent or copies)[-1], ""
    if sent:
        later = len(sent) - 1
        versions = f" and {later} later version{'' if later == 1 else 's'}"
        place = f" (commit {short[copy.commit]}{versions if later else ''})"
    elif all(copy.staged for copy in copies):
        place = " (the staged copy only)"
    line = (copy.reasons or {}).get(reason, 0)
    measured = reason != _NOT_HERE
    return _Refusal(
        f"{leak_check.masked_name(path)}{f':{line}' if line else ''}: "
        f"{'' if measured else 'could not measure: '}{reason}{place}{way}",
        bool(sent)
        and way not in (_NOT_NAMED, _NAMED_WITH_A_URL, _TAKEN_FOR_A_REPOSITORY),
        measured,
    )


def _file_refusals(
    copies: Sequence[SentCopy],
    short: Mapping[str, str],
    services: Mapping[str, str],
    embedded: Collection[str],
) -> list[_Refusal]:
    """The refusals of all `copies`, one for each file and reason however many copies give it, in
    the order in which a copy first gives it. A file refused for its folder is refused for nothing
    else."""
    found: dict[tuple[str, str, str], list[SentCopy]] = {}
    for copy in copies:
        why = _path_refusal(copy, services, embedded) or _own_refusals(copy)
        for reason, way in why.items():
            found.setdefault((copy.path, reason, way), []).append(copy)
    return [
        _refusal(path, reason, way, held, short)
        for (path, reason, way), held in found.items()
    ]


def _commit_refusals(commits: Collection[_CommitTexts]) -> list[_Refusal]:
    """What the message and the headers of each of `commits` are refused for."""
    refusals: list[_Refusal] = []
    for commit in commits:
        for reason in leak_check.reasons(commit.message):
            said = f"its message {reason}{leak_check.way_out(reason)}"
            refusals.append(_Refusal(f"commit {commit.short}: {said}", in_commit=True))
        for name, text in commit.headers.items():
            which = (
                f"its header {name}" if _HEADER_NAME_RE.fullmatch(name) else "a header"
            )
            way = _MERGE_THE_COMMIT if name == _TAG_HEADER else _COMMIT_AGAIN
            refusals += [
                _Refusal(
                    f"commit {commit.short}: {which} {reason}{way}",
                    in_commit=True,
                )
                for reason in leak_check.reasons(text)
            ]
    return refusals


def _branch_refusals(local: str, on_host: str | None) -> list[_Refusal]:
    """What the name the branch gets on the host is refused for: `on_host`, or without it the
    `local` one. The name itself is never printed."""
    if on_host is None:
        which, name = "local branch", local
        way = "rename it with git branch -m <new name>, or name the branch on the host with --branch"
    else:
        which, name, way = "branch on the host", on_host, "give it another name there"
    return [
        _Refusal(f"the name of the {which} {reason}; {way}")
        for reason in leak_check.name_reasons(name)
    ]


def _given_text(path: Path) -> bytes:
    """The bytes of the text file `path` that `--text` names. Could not measure when no regular
    file is there, whose read could block, and when it is not UTF-8 text, which holds no zero
    byte."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise CouldNotMeasure(path, None, "what --text names is no file")
        content = path.read_bytes()
        content.decode("utf-8")
    except FileNotFoundError:
        raise CouldNotMeasure(path, None, "there is no such file") from None
    except UnicodeDecodeError:
        raise CouldNotMeasure(path, None, "it is not UTF-8 text") from None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"it could not be read ({type(error).__name__})"
        ) from None
    if b"\0" in content:
        raise CouldNotMeasure(path, None, "it is not UTF-8 text: it holds a zero byte")
    return content


def _text_refusals(project: Path, texts: Collection[Path]) -> list[_Refusal]:
    """What each file of `texts`, such as the title and the text of a pull request, is refused
    for."""
    return [
        _Refusal(
            f"--text {leak_check.masked_name(spec_tables.shown(path, project))}:{line}: {reason}"
            f"{leak_check.way_out(reason)}"
        )
        for path in texts
        for reason, line in leak_check.reasons(_given_text(path)).items()
    ]


def _note_lines(project: Path, sent: SentCopies, texts: Collection[Path]) -> list[str]:
    """A line for each note on a task, a spec or a doc that is still there, by its newest version (on
    disk before staged, staged before committed), and on each file of `texts`. Other pages, such as the
    kit's own, give none: they speak of such folders."""
    homes = ("tasks", ".specs", read_team_kit(project).docs_home or DOCS_HOME)
    there = set(sent.files)
    newest: dict[str, Mapping[str, int]] = {}
    on_disk = sent.copies[sent.staged : sent.staged + sent.working]
    for copy in (*on_disk, *sent.copies):
        if copy.path in there and copy.path.startswith(tuple(f"{x}/" for x in homes)):
            newest.setdefault(copy.path, copy.notes)
    found = [(leak_check.masked_name(path), newest[path]) for path in sorted(newest)]
    for path in texts:
        name = leak_check.masked_name(spec_tables.shown(path, project))
        found.append((f"--text {name}", leak_check.notes(_given_text(path))))
    return [
        f"note: {name}:{line}: {note}{leak_check.way_out(note)}"
        for name, notes in found
        for note, line in notes.items()
    ]


def preflight(
    project: Path, branch: str | None = None, texts: Sequence[Path] = ()
) -> Outcome:
    """`team-project preflight` on the absolute folder `project`: see the module docstring.
    `branch` is the name the branch gets on the host, and each of `texts` the absolute path of a
    text that goes out beside the push."""
    try:
        _require_top(project)
        beside = _text_refusals(project, dict.fromkeys(texts))
        push = _next_push(project)
        sent = sent_copies(project, push)
        commits = _unsent_texts(project, push.commits)
        services, unread = _mapped_services(project)
        embedded = _embedded(project, [copy.path for copy in sent.copies])
        short = {name: commit.short for name, commit in commits.items()}
        refusals = _file_refusals(sent.copies, short, services, embedded)
        left_out = _left_out(project)
        notes = _note_lines(project, sent, dict.fromkeys(texts))
    except _GitFailed as failed:
        return Outcome(
            (f"could not measure: {failed.line}", "preflight: could not measure"), 2
        )
    except CouldNotMeasure as problem:
        name = spec_tables.shown(problem.path, project)
        said = leak_check.masked_name(name) + problem.render(project).removeprefix(name)
        return Outcome((said, "preflight: could not measure"), 2)
    if not_here := [refusal.said for refusal in refusals if not refusal.measured]:
        way = (
            "to have it here, run git lfs fetch --all <remote> with a remote that holds it; if none "
            "does, take the file out of the index and of the commits that were not pushed"
        )
        return Outcome((*not_here, way, "preflight: could not measure"), 2)
    refusals += _commit_refusals(commits.values())
    refusals += _branch_refusals(push.branch, branch)
    refusals += beside
    refusals += [_Refusal(why) for why in push.refusals]
    if push.later and branch is not None:
        # Run before each push of a change: a list of every file would push the verdict out of the
        # part of a long output that an agent's host shows.
        lines = [
            f"the project holds {len(sent.files)} files that git tracks or could add; they are listed "
            "on a first push, and without --branch"
        ]
    else:
        lines = [f"the first commit would hold {len(sent.files)} files:"]
        lines += [f"  {leak_check.masked_name(relative)}" for relative in sent.files]
    lines.append(
        f"read: {sent.staged} index copies, {sent.working} working copies, "
        f"{sent.held} versions of files and folders {push.where}"
    )
    named = "the name of the local branch" if push.branch else "no branch name"
    if branch is not None:
        named = "the name of the branch on the host"
    lines.append(
        f"also read: {len(commits)} commit messages, {named}, "
        f"{len(dict.fromkeys(texts))} text files"
    )
    not_read = (*_NOT_READ, _SUBMODULES_NOT_READ) if sent.submodules else _NOT_READ
    lines += leak_check.looked_for(not_read)
    lines += left_out
    if unread is not None:
        lines.append(unread)
    if notes:
        lines += [*notes, "a note stops no push: look at each one before it goes out"]
    lines += [f"refused: {refusal.said}" for refusal in refusals]
    if any(refusal.in_commit for refusal in refusals):
        lines.append(
            "way out: make each commit named here again without what it is refused for; a later "
            "commit that takes it out still sends it"
        )
    if refusals:
        return Outcome((*lines, f"preflight: {len(refusals)} refused"), 1)
    return Outcome((*lines, "preflight: ready"), 0)


# --- where ----------------------------------------------------------------------------------


class Layout(Enum):
    PARENT = "parent"
    SPECS = "specs"
    MONOREPO = "monorepo"


@dataclass(frozen=True)
class TeamProject:
    """A team project as `find_team_project` finds it: `path` is the top folder of the checkout or
    worktree that holds the map, and `docs_home` a path inside it, written with `/`. `services`
    gives each service of the map the folder its clone is in, or would be in: `services_folder`
    and the name in the map, where a member may have put a link that leads elsewhere. In a
    monorepo that is the service's own folder, and git runs in `path`. `clone_urls` gives each its
    Clone URL (`clone_urls`)."""

    path: Path
    layout: Layout
    docs_home: str
    services_folder: Path
    services: Mapping[str, Path]
    clone_urls: Mapping[str, str | None]


def _is_checkout(folder: Path) -> bool:
    """Whether `folder` is the top of a checkout or a worktree. Could not measure when the system
    refuses to say, of the `.git` or of what it is a link to: some Python versions take that for an
    absent one, and it may be the team project."""
    entry = folder / ".git"
    return workspace.is_folder(entry) or workspace.is_file(entry)


def _repository_around(folder: Path) -> Path | None:
    """The top of the nearest checkout or worktree that holds `folder`, or None."""
    return next((up for up in (folder, *folder.parents) if _is_checkout(up)), None)


class _NoMainCheckout(CouldNotMeasure):
    """Git answered, and named no main checkout for a worktree (`_main_checkout`)."""


def _main_checkout(top: Path) -> Path:
    """The main checkout of the repository that has a checkout or a worktree at `top`: for a
    linked worktree the first entry of `git worktree list`, else `top`. A bare repository has none:
    there it is the outermost worktree of the list that `top` lies in, else `top`. Git is run only
    where `.git` is a file, as a worktree's or a submodule's is. Could not measure when a call of git
    failed, and, as `_NoMainCheckout`, when git names no checkout that is there, as when the git
    folder is kept apart from it."""
    if not workspace.is_file(top / ".git"):
        return top
    try:
        own, common = (
            _git_folder(top, which).resolve()
            for which in ("--git-dir", "--git-common-dir")
        )
        if own == common:
            return top
        listed = _git(top, "worktree", "list", "--porcelain")
    except _GitFailed as failed:
        raise CouldNotMeasure(top, None, failed.line) from None
    entry, _, others = listed.partition(b"\n\n")
    first = entry.split(b"\n")
    if (
        b"bare" in first
    ):  # A store in `<folder>/.git` is listed as `<folder>`, no worktree of it.
        tops = {
            Path(os.fsdecode(line.removeprefix(b"worktree "))).resolve()
            for line in others.split(b"\n")
            if line.startswith(b"worktree ")
        }
        around = [up for up in top.parents if up in tops and _is_checkout(up)]
        return around[-1] if around else top
    main = Path(os.fsdecode(first[0].removeprefix(b"worktree ")))
    if not _is_checkout(main):
        raise _NoMainCheckout(
            top, None, "it is a worktree, and git names no main checkout for it"
        )
    return main.resolve()


def _linked_inside(folder: Path, path: Path) -> bool:
    """Whether a link on the way from `folder` to `path` leads into another repository that lies in
    `folder`, such as a submodule."""
    real = workspace.guard(folder, path).path
    top = folder.resolve()
    if real is None or real == top / path.relative_to(folder):
        return False
    return _in_another_repository(top, real.relative_to(top).parts)


def own_team_map(folder: Path) -> workspace.MarkedBlock | None:
    """The team map that `folder` itself holds: the one of its map file, or, where that file is not
    there, the one a team keeps in `AGENTS.md`, the old layout; None when there is none. A map that
    a link leads to in another repository is not its own: as the map file it could not be measured,
    in `AGENTS.md` it is as good as none. No other folder is looked at, so nothing of a service
    stands in the way, and `folder` need not be a repository. Could not measure, at the file, when
    it holds no one map that reads: its markers, its table and its Spec location line."""
    path = workspace.map_path(folder)
    in_map_file = workspace.present(path)
    if not in_map_file:
        path = folder / workspace.RULES_FILE
    inside = _linked_inside(folder, path)
    if in_map_file and (inside or workspace.guard(folder, path).path is None):
        kit = path.parent
        whole = _linked_inside(folder, kit) or workspace.guard(folder, kit).path is None
        link = spec_tables.shown(kit if whole else path, folder)
        raise CouldNotMeasure(
            path,
            None,
            f"the link {link} leads out of its repository, or nowhere, so no map is read; take that "
            "link away, since a team map is a file of the team project's own repository",
        )
    if inside:
        return None
    blocks = workspace.marked_blocks(folder, path, workspace.TEAM_MAP)
    if not blocks and not in_map_file:
        return None
    if len(blocks) != 1:
        raise CouldNotMeasure(
            path, None, f"it is no file with one {workspace.TEAM_MAP} block"
        )
    (block,) = blocks
    # The block in an `AGENTS.md` whose map file is gone, or was not copied along, has no table.
    spec_tables.read_team_map_table(path, block.body, block.begin_line)
    services_folder(block)
    return block


def _asked_map(
    folder: Path, unread: list[CouldNotMeasure]
) -> workspace.MarkedBlock | None:
    """`own_team_map` of a folder that need not be a team project: an `AGENTS.md` that does not read
    goes to `unread`, since every repository may have one, unless service names can be read in it. A
    map file is a team project's alone."""
    try:
        return own_team_map(folder)
    except CouldNotMeasure as problem:
        if problem.path == workspace.map_path(folder) or _names_in(
            folder, problem.path, ()
        ):
            raise
        unread.append(problem)
        return None


def _the_one_map(
    maps: Sequence[workspace.MarkedBlock], folder: Path, what: str
) -> workspace.MarkedBlock | None:
    """The one map of `maps`, which lie in repositories directly inside `folder` or in it, or None
    for none. Could not measure for two, naming their files."""
    if len(maps) > 1:
        named = " and ".join(spec_tables.shown(found.path, folder) for found in maps)
        raise CouldNotMeasure(
            maps[0].path,
            None,
            f"{len(maps)} team maps in {folder} {what}, {named}; no map is picked",
        )
    return maps[0] if maps else None


def _repositories_in(folder: Path, unread: list[CouldNotMeasure]) -> list[Path]:
    """The repositories directly inside `folder`, in name order, links not followed. A folder of
    which the system does not say whether it is one goes to `unread`, but for a name that begins with
    a dot, such as the trash of a desktop. Under the sandbox of macOS a hidden file or plain folder
    is told apart: the listing gives the type, and a `.git` that is not there is "not found"."""
    try:
        with os.scandir(folder) as listed:
            entries = sorted(listed, key=lambda entry: folder / entry.name)
    except OSError as error:
        what = f"the folder could not be listed ({type(error).__name__})"
        unread.append(CouldNotMeasure(folder, None, what))
        return []
    found: list[Path] = []
    for entry in entries:
        child = folder / entry.name
        try:
            if (
                entry.is_dir(follow_symlinks=False)
                and _is_checkout(child)
                and not workspace.is_link(child)
            ):
                found.append(child)
        except (CouldNotMeasure, OSError) as problem:
            if child.name.startswith("."):
                continue
            if not isinstance(problem, CouldNotMeasure):
                what = f"it could not be read ({type(problem).__name__})"
                problem = CouldNotMeasure(child, None, what)
            unread.append(problem)
    return found


def _marked_part(document: spec_tables.Document) -> list[spec_tables.SourceLine]:
    """The lines of an `AGENTS.md` that may be its team map: those from a begin marker to the next end
    marker. Where one of the two is missing, they go from the top of the file, or to its end."""
    kept: list[spec_tables.SourceLine] = []
    since: list[spec_tables.SourceLine] = []
    begun = False
    for line in document.lines:
        marker = _MAP_MARKER_RE.search(line.text.encode())
        if marker is None:
            since.append(line)
        elif marker[1] == b"end":
            kept, since, begun = kept + since, [], False
        elif not begun:
            since, begun = [], True
    return kept + since if begun else kept


def _names_in(
    holder: Path, path: Path, holders: Sequence[Path]
) -> frozenset[str] | None:
    """The service names that can be read in the file at `path`, which gave no team map of the
    repository `holder`: in an `AGENTS.md` those between the kit's markers, since any table may have
    a `Service` column. None when it is none of its own: a link leads to the file of another of
    `holders`, which is asked itself, or it is an `AGENTS.md` without that marker, in whatever
    encoding, or a link to none. Only a file is opened, since a named pipe would hold the run."""
    if _linked_inside(holder, path):
        return (
            frozenset()
        )  # The map of another repository, and nobody can tell which services.
    real = Path(os.path.realpath(path))
    for other in holders:
        own = (workspace.map_path(other), other / workspace.RULES_FILE)
        if other != holder and real in own:
            return None
    try:
        if not workspace.is_file(path):
            return None if path.name == workspace.RULES_FILE else frozenset()
        if path.name != workspace.RULES_FILE:
            return _names_read_leniently(holder, path)
        if not _MAP_MARKER_RE.search(path.read_bytes().replace(b"\0", b"")):
            return None
        if workspace.guard(holder, path).path is None:
            return (
                frozenset()
            )  # A link out of the repository, to rules that others share.
        return _names_listed(
            _marked_part(spec_tables.read_document(path, real, markdown=False))
        )
    except (CouldNotMeasure, OSError):
        return frozenset()  # Nobody can tell, so it may be a map.


def _map_for(
    folder: Path,
    repository: Path | None,
    alone: bool,
    broken: list[CouldNotMeasure],
    unread: list[CouldNotMeasure],
) -> workspace.MarkedBlock | None:
    """The one team map that says in its Spec location line that its services lie in `folder`, and
    that lists a service in question: `repository`, by its folder name on the disk, since macOS and
    Windows open a folder in any letter case, or, for None, any that is cloned there. It is the map
    of a repository directly inside `folder` or, for a `repository`, of `folder` itself.

    For None a map none of whose services is cloned yet counts too, but not next to a map that does
    not read, and a submodule's or a worktree's only when `folder` is `alone`, with no repository
    around it: in a repository they may be there for any reason.

    A map that does not read goes to `broken`, but when it names a service in question it stops the
    search: another map may be the older one of the two. Where its names can be read and `repository`
    is none of them it goes to `unread`: it says nothing of `repository`. So does one that a link leads
    to in a repository inside the holder: another map that lists `repository` counts beside it."""
    holders = _repositories_in(folder, unread)
    name, what = "", "keep their services there"
    if repository is not None:
        name = workspace.case_spelling(folder, (repository.name,)) or repository.name
        what = f"list {name} as a service"
        holders = [folder, *(holder for holder in holders if holder != repository)]

    def in_question(names: frozenset[str]) -> bool:
        return _has_repository(folder, names & {name} if repository else names)

    listing: list[workspace.MarkedBlock] = []
    others: list[workspace.MarkedBlock] = []
    for holder in holders:
        try:
            block = own_team_map(holder)
            if block is None or not workspace.same_path(services_folder(block), folder):
                continue
            names = frozenset(map_services(block))
        except CouldNotMeasure as problem:
            read = _names_in(holder, problem.path, holders)
            if read is None:
                continue
            if in_question(read):
                raise
            told = read or _linked_inside(holder, problem.path)
            (unread if repository is not None and told else broken).append(problem)
            continue
        if in_question(names):
            listing.append(block)
        elif repository is None and (alone or workspace.is_folder(holder / ".git")):
            others.append(block)
    return _the_one_map(listing or ([] if broken else others), folder, what)


def map_services(block: workspace.MarkedBlock) -> tuple[str, ...]:
    """The names of the services in the map `block`, each once, in its order. Could not measure when
    one names a service outside the services folder."""
    rows = spec_tables.read_team_map(block.path, block.body, block.begin_line)
    for row in rows:
        if _outside(row.service):
            raise CouldNotMeasure(
                block.path,
                row.line,
                "the Service cell names no folder inside the folder of the services",
            )
    return tuple(dict.fromkeys(row.service for row in rows))


def clone_urls(block: workspace.MarkedBlock) -> dict[str, str | None]:
    """The Clone URL that the map `block` has for each of its services (`map_services`), as it is
    written, None for a service without one. It can hold a token, so no message shows it."""
    rows = spec_tables.read_team_map(block.path, block.body, block.begin_line)
    urls = {row.service: _clone_cell(row) for row in rows if _clone_cell(row)}
    return {name: urls.get(name) for name in map_services(block)}


def _described(block: workspace.MarkedBlock) -> TeamProject:
    """The team project of the map `block`. Its services are looked for at its main checkout: a
    worktree has none of them. Could not measure when the map names a service outside the services
    folder, and when the docs home is not known."""
    tracked = block.tracked_location
    checkout = _main_checkout(tracked)
    beside = not workspace.same_path(services_folder(block), tracked)
    folder = checkout.parent if beside else checkout
    urls = clone_urls(block)
    services = {name: folder / name for name in urls}
    if beside:
        layout = Layout.SPECS
    elif service_list_tracked(tracked):
        layout = Layout.MONOREPO
    elif (
        # Any other repository in the top folder, such as a worktree, says nothing.
        _has_repository(folder, frozenset(services))
        or not _declares_in_git(tracked)
        or _names_repositories_only(tracked, block)
    ):
        layout = Layout.PARENT
    else:
        layout = Layout.MONOREPO
    kit = read_team_kit(tracked)
    home, problem = kit.docs_home, kit.docs_home_problem
    if home:
        # Where its links lead. A worktree has no service in it, and a service need not be cloned,
        # so the main checkout is asked, and the map.
        parts = (tracked / home).resolve().relative_to(tracked.resolve()).parts
        inside = f"{'/'.join(parts)}/".casefold()
        listed = layout is Layout.PARENT and any(
            inside.startswith(f"{PureWindowsPath(name).as_posix()}/".casefold())
            for name in services
        )
        if listed or _in_another_repository(checkout, parts):
            home, problem = None, _DOCS_ELSEWHERE
    if home is None:
        raise CouldNotMeasure(tracked / TEAM_KIT_FILE, None, problem)
    return TeamProject(tracked, layout, home, folder, services, urls)


def find_team_project(start: Path) -> TeamProject | None:
    """The team project the folder `start` belongs to, links resolved, or None. A map says itself
    where its services lie, in its Spec location line, and which they are; which repositories happen
    to lie around decides nothing. In this order:

    1. The git repository around `start` holds a team map of its own (`own_team_map`), or its main
       checkout does, when the worktree stands on a commit from before the map.
    2. A map file beside that repository lists it as a service that lies there, also when the service
       has an `.ai/` of its own. A worktree of a service counts by its main checkout too.
    3. `start` holds a map itself, as a team project does before `git init`, or a repository directly
       inside `start` holds the map of a service that is cloned in `start`, the specs layout. Before
       one is cloned the map alone is enough, but not where a repository is around `start` and the
       one with the map is a submodule or a worktree in it.

    Could not measure for two maps that both claim the service or the folder, and for a map that does
    not read and is the repository's own or lists a service in question. Anything else that does not
    read is passed over where a rule finds the team project, and is could not measure where none does,
    so None is never said over a map that nobody could read.

    The limits; for None and could not measure the team project's own folder has the answer:

    - None from a service that is a repository of its own while the map is kept in `AGENTS.md`, the
      old layout, and from one whose folder is a link or whose name in the map is a path or is
      spelled otherwise than on the disk: in upper or lower case, or composed and decomposed.
    - None from a repository inside a service or the specs repository, such as a submodule, and from
      a plain folder inside the team folder of the specs layout.
    - None from a worktree of a service that is kept as a bare store, in its folder or beside it, but
      for the worktree under the service's name and those that lie in that one.
    - Could not measure from a worktree of a repository that is a submodule.
    - A broken map in which no service name can be read, in another encoding or without a row: the
      repository's own one in `AGENTS.md` counts as no map, so another map that lists the repository
      answers; a neighbour's stops the search where no other map has answered by then.
    - A specs repository that is a link is not seen from its neighbours, and its services are looked
      for beside the place it leads to.
    - A repository with the specs repository in it, as a clone or as a submodule beside another
      service, is taken for the team folder, unless a map beside it lists it by its name.
    - A repository beside a worktree of the specs repository is taken for the service of its name.

    Unlike `workspace.resolve_kit_project`, which answers where a session's lessons go, it never
    answers with a service that has no team map of its own. It reads files, and runs git only to
    list what the team project tracks and to find a worktree's main checkout."""
    start = start.resolve()
    unread: list[CouldNotMeasure] = []
    broken: list[CouldNotMeasure] = []
    top = _repository_around(start)
    checkouts = () if top is None else (top,)
    if top is not None:
        try:
            # Both count: a worktree may be the clone of a service itself.
            checkouts = tuple(dict.fromkeys((top, _main_checkout(top))))
        except CouldNotMeasure as problem:
            unread.append(problem)
    for checkout in checkouts:
        block = _asked_map(checkout, unread)
        if block is not None:
            if unread:
                # Another checkout is no answer for one whose own map may be what does not read.
                raise unread[0]
            return _described(block)
    in_rules_file = False
    for checkout in checkouts:
        block = _map_for(checkout.parent, checkout, False, broken, unread)
        if block is not None and block.in_map_file:
            return _described(block)
        in_rules_file |= block is not None
    if not broken and not in_rules_file:
        block = _asked_map(start, unread)
        block = block or _map_for(start, None, top is None, broken, unread)
        if block is not None:
            return _described(block)
    if broken or unread:
        raise (broken or unread)[0]
    return None


def project_branch(project: Path) -> str:
    """The default branch of the team project whose top folder is `project`, where every change
    starts. Could not measure when it is not known, with the way out and the folder it is taken
    in, so that nobody takes it in a service."""
    try:
        branch = default_branch(project)
        fetched = _refs(project, "--count=1", _ORIGIN_REFS)
    except _GitFailed as failed:
        raise CouldNotMeasure(
            project, None, f"in the folder {project}: {failed.line}"
        ) from None
    if branch.state is BranchState.KNOWN:
        return branch.name
    if branch.state is BranchState.NO_ORIGIN:
        what = f"{project} has no remote origin; publish the team project first"
    elif not fetched and not _gone_branch(project):
        # An `origin/HEAD` that names a branch came with a clone or a fetch, so origin was here.
        what = (
            "nothing of origin was fetched here yet; if it was never pushed, publish "
            f"the team project first; if it was, {way_to_the_branch(project)}"
        )
    else:
        what = branch_not_known(project)
    raise CouldNotMeasure(project, None, what)


def _team_projects_beside(repository: Path) -> list[Path]:
    """The checkout to ask of each team project whose services lie in the folder around `repository`,
    as the map of that folder itself or of a repository directly inside it says: the main checkout, or
    the one that holds the map where the main one stands on a commit without it. One whose map does
    not read is left out."""
    around = repository.parent
    found: list[Path] = []
    for holder in (around, *_repositories_in(around, [])):
        with contextlib.suppress(CouldNotMeasure):
            block = own_team_map(holder)
            if block is not None:
                folder, checkout = _place_of_services(block)
                if workspace.same_path(folder, around):
                    found.append(checkout if own_team_map(checkout) else holder)
    return found


def _looked_at(start: Path) -> tuple[str, str]:
    """What to print when no rule finds a team project for `start`. It does not say that there is
    none: the folder may lie in a service in a way the rules do not see."""
    top = _repository_around(start.resolve())
    looked = "it lies in no repository"
    checkouts: tuple[Path, ...] = ()
    if top is not None:
        looked = (
            f"the repository around it, {top}, holds no team map, and no map file "
            f"({workspace.MAP_FILE}) found beside that repository lists {top.name} as a service "
            "that lies there"
        )
        checkouts = (top, _main_checkout(top))
    if all(_map_for(one.parent, one, False, [], []) is None for one in checkouts):
        # Else an `AGENTS.md` lists it, and what lies in the folder was not asked.
        looked += (
            "; no repository found directly inside the folder holds the team map of a service that "
            "lies there"
        )
    beside = {path: None for one in checkouts for path in _team_projects_beside(one)}
    named = " or ".join(printed(str(path)) for path in beside)
    return (
        f"no team project found from {start}: {looked}",
        "if it is part of a team, ask from the team project's own folder"
        f"{f', which may be {named}' if named else ''}: a service counts only by its folder name as "
        "the map file spells it, and no link is followed",
    )


def _remote_notes(project: TeamProject, start: Path) -> tuple[str, ...]:
    """The note of `where` when `start` lies in a service of `project` whose remote is not its Clone
    URL in the map, or could not be read. None for a service without a remote or a Clone URL."""
    around: list[Path] = []
    # Git may name no main checkout, and the service is then found by its own name.
    with contextlib.suppress(CouldNotMeasure, OSError):
        if (top := _repository_around(start.resolve())) is not None:
            around.append(top)
            around.append(_main_checkout(top))

    def is_around(folder: Path) -> bool:
        with contextlib.suppress(OSError):
            return any(os.path.samefile(folder, checkout) for checkout in around)
        return False

    notes: list[str] = []
    for name, folder in project.services.items():
        url = project.clone_urls[name]
        if url is None or not is_around(folder):
            continue
        try:
            if compared_remote(folder, url) is not ServiceState.OTHER_REMOTE:
                continue
            what = (
                "is not the Clone URL that the team map has for it: this can be a fork, or a "
                "repository of no team with the same name"
            )
        except CouldNotMeasure:
            what = "could not be read, and the team map has a Clone URL for it"
        notes.append(
            f"note: the remote of {printed(name)} {what}; make sure that it belongs to this team "
            "before you change the team project"
        )
    return tuple(notes)


def where(start: Path) -> Outcome:
    """`team-project where` on the absolute folder `start`: see the module docstring. When only
    the default branch is not known the other lines are printed too, so that a caller can correct
    it in the team project and ask again."""
    try:
        project = find_team_project(start)
    except CouldNotMeasure as problem:
        folder = problem.path.parent
        if problem.path == workspace.map_path(folder.parent):
            folder = folder.parent  # The commands of the message work there.
        return Outcome(
            (f"in {folder}, {problem.render(folder)}", "where: could not measure"), 2
        )
    if project is None:
        return Outcome((*_looked_at(start), "where: no team project"), 1)
    verdict, code = "where: found", 0
    try:
        branch = project_branch(project.path)
        if not _plain(branch):
            raise CouldNotMeasure(
                project.path,
                None,
                "the name of the default branch of origin is one that a shell or git can read as "
                "more than a branch, so it is not shown; rename that branch on the host so that its "
                f"name holds {_PLAIN}, then {way_to_the_branch(project.path)}",
            )
    except CouldNotMeasure as problem:
        branch = f"could not measure: {problem.what}"
        verdict, code = "where: could not measure", 2
    lines = (
        f"team project: {project.path}",
        f"layout: {project.layout.value}",
        f"default branch: {branch}",
        f"docs home: {project.docs_home}",
        f"services folder: {project.services_folder}",
        *_remote_notes(project, start),
    )
    for path in (project.path, project.services_folder):
        if printed(str(path)) != str(path):
            return Outcome(
                (
                    f"could not measure: the path {path} holds a character that does not print, "
                    f"such as a line break; rename that folder; {COMPOSE_FIRST}",
                    "where: could not measure",
                ),
                2,
            )
    return Outcome((*lines, verdict), code)


def run(
    action: str,
    project: Path,
    compose: ComposeParentClaude,
    write: bool = False,
    branch: str | None = None,
    texts: Sequence[str] = (),
) -> Outcome:
    """The action named by `action` on the team project `project`, or for `where` on any folder,
    which must be absolute; `write` applies to `parent-claude` alone, `branch` and `texts` to
    `preflight` alone. No line of `preflight` shows a value that it looks for: a path, a branch or
    git's own words can hold one."""
    outcome = _run(action, project, compose, write, branch, texts)
    if action != PREFLIGHT:
        return outcome
    return replace(
        outcome, lines=tuple(leak_check.masked(line) for line in outcome.lines)
    )


def _run(
    action: str,
    project: Path,
    compose: ComposeParentClaude,
    write: bool,
    branch: str | None,
    texts: Sequence[str],
) -> Outcome:
    flag = "--from" if action == WHERE else "--project"
    if write and action != PARENT_CLAUDE:
        return Outcome(
            (
                f"could not measure: --write applies to {PARENT_CLAUDE} only; nothing written",
            ),
            2,
        )
    for given, name in ((branch is not None, "--branch"), (texts, "--text")):
        if given and action != PREFLIGHT:
            return Outcome(
                (f"could not measure: {name} applies to {PREFLIGHT} only",), 2
            )
    if branch is not None and not branch.strip():
        return Outcome(("could not measure: --branch holds no name",), 2)
    paths = ((flag, project), *(("--text", Path(text)) for text in texts))
    for name, path in paths:
        if not path.is_absolute():
            return Outcome(
                (
                    f"could not measure: {name} {path.as_posix()} is a relative path; "
                    "every path argument is absolute",
                ),
                2,
            )
    folder = Path(os.path.normpath(project))
    try:
        if not workspace.is_folder(folder):
            return Outcome(
                (
                    f"could not measure: the {flag} folder {folder.name} is not a folder",
                ),
                2,
            )
    except CouldNotMeasure as problem:
        return Outcome((problem.render(folder),), 2)
    if action == WHERE:
        return where(folder)
    if action == PARENT_CLAUDE:
        return parent_claude(folder, write, compose)
    if action == PREFLIGHT:
        return preflight(folder, branch, [Path(text) for text in texts])
    return status(folder, compose)
