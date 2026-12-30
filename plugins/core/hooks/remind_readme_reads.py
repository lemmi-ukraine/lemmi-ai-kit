"""UserPromptSubmit reminder: at each prompt, say when to read a folder's README, in a project that
keeps READMEs below its root.

It is OFF until a project turns it on. When it is on, and git tracks a README.md below the project
root, at any depth and outside any `.ai/` folder, it adds one line to the session's context with
each prompt:

  Before you edit files under a folder that has its own README.md, read that README first: it may hold that folder's gotchas.

Why. A folder's README may hold that folder's gotchas, next to the code they are about (a rule for
one folder that only Claude Code sessions need may live in a `.claude/rules/` file instead, which
Claude Code loads by place), and a README is loaded only when a session reads it: nothing loads it
by place. A session that edits under the folder without reading it can repeat what the README
already says. This hook names the moment at every prompt. It only says: it never writes a file and
reads no README, and its registered command exits 0 whatever `uv` does (REGISTRATION below).

THE SWITCH. `.ai/readme-reminder-hook.json` in the project folder: the kit project of
`CLAUDE_PROJECT_DIR` (`kit_folder`, a listed service's team project), or the `cwd` of the payload,
as it is, when the variable is absent. It is read at every prompt, so nothing is cached
and a change needs no restart. It is a JSON object with one optional key:

  enabled   true switches the hook on. Absent or false: the hook prints nothing at all. Any value
            that is not a boolean makes the file unusable, as below. (default false)

A file the hook cannot use (not UTF-8 JSON, not an object, a key other than `enabled`, a value
that is not a boolean, a folder at its path) never blocks and never passes in silence: no line is
added, and one `systemMessage` names the kind of problem. The warning is fixed text, with nothing
from the file in it. The switch is copied from the drain nudge's, not shared with it: a hook is one
file that imports only the standard library.

THE LISTING. Switched on, the hook asks git once, in the project folder:
`git ls-files -z -- '*/README.md' ':(exclude,glob)**/.ai/**'`. Git's `*` matches across folders,
so a README.md that git tracks at any depth below the project root counts, and the root's own does
not. One under a `.ai/` folder, the root's or a nested one, does not count either: the kit seeds
`.ai/learnings/README.md` in every project, so counting it would add the line everywhere, where
no code folder has a README. A README on disk that git does not track does not count, and the
name is matched as written. Nothing is read from the files. When git is missing, fails, takes
longer than GIT_TIMEOUT_SECONDS, or the folder is no git work tree, the hook adds nothing and exits
0. Switched off, it starts no git at all.

WHAT IT DELIBERATELY DOES NOT DO. It does not name a folder or a README: the line is fixed text, so
nothing in it comes from the project, and the session decides which README its work needs. It
reads no prompt.

REGISTRATION. For Claude Code only: in the hooks file the `hooks` key of
`.claude-plugin/plugin.json` names, which Claude Code loads together with `hooks/hooks.json`, and
never in `hooks/hooks.json`, which Codex reads. It sets no `onFailure`. Its command is the shared
launcher with one change: it ends in `exit 0` where the others pass the last exit code on. On this
event an exit 2 blocks the prompt, and a `uv` that starts but cannot run (no Python 3.11 or newer
to be found, a cache or a configuration file it cannot use) exits 2 before the launcher checks
anything, so the shared tail would refuse every prompt, switched on or off. This script exits 0 on
every path, so the tail loses nothing. A broken `uv` still blocks edits and shell calls through the
gates in `hooks/hooks.json`, as before.

MEASUREMENT. The session extractor of `session-retrospective` counts README reads per session,
main thread and sub-agents apart (`knowledgeUse.homeReads`), so README reads before and after a
project switches this hook on can be compared.

Contract: reads the UserPromptSubmit payload on stdin and prints either one JSON object (the line,
or the warning about the switch file) or nothing. It exits 0 in every case: a hook that crashes
must not get in the way of a prompt. A payload it cannot use is silence, and a bug in it is one message
a session (`own_error`).
"""

import errno
import json
import ntpath
import os
import posixpath
import re
import subprocess
import sys
from collections.abc import Mapping
from typing import Any, cast

CONFIG_PARTS = (".ai", "readme-reminder-hook.json")
CONFIG_KEYS = ("enabled",)

# Git's pathspec: its `*` matches `/` as well, so this is a README.md at any depth below the folder
# git runs in, and never that folder's own.
README_PATHSPEC = "*/README.md"
# Beside it in the same call, every `.ai/` folder at any depth left out: the kit seeds
# `.ai/learnings/README.md` in every project, and it is no code folder's README. Under `glob`,
# a leading `**/` matches in every folder, the top one included.
AI_FOLDER_EXCLUDE = ":(exclude,glob)**/.ai/**"
# Under the registration's 10-second timeout, so a git that hangs costs this prompt its line only.
GIT_TIMEOUT_SECONDS = 5

# One line of at most 200 ASCII characters, with nothing in it from the project: a test holds the
# line to that. The wording is a reviewer's question.
LINE = (
    "Before you edit files under a folder that has its own README.md, read that README first: "
    "it may hold that folder's gotchas."
)


# ----------------------------------------------------------------------------------- the switch


def load_switch(project_dir: str) -> tuple[bool, list[str]]:
    """Whether the project's switch file turns the hook on, and what is wrong with the file.

    (False, []) when there is no file, (False, problems) when it cannot be used. Read on every
    call. Each problem is fixed text that names a kind: nothing read from the file is in it.
    """
    path = os.path.join(project_dir, *CONFIG_PARTS)
    try:
        raw = _kp_bytes(path, None)  # no wait for a writer when it is a named pipe
    except (FileNotFoundError, NotADirectoryError):
        return False, []
    except OSError:
        raw = None
    if raw is None:  # or it is not a regular file
        return False, ["it cannot be read"]
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return False, ["it is not UTF-8 text"]
    except RecursionError:
        return False, ["it is nested too deeply"]
    except ValueError:
        return False, ["it is not valid JSON"]
    if not isinstance(data, dict):
        return False, ["the top level must be a JSON object"]
    fields = cast(dict[str, Any], data)  # the keys of a JSON object are always strings
    problems: list[str] = []
    if any(key not in CONFIG_KEYS for key in fields):
        problems.append("it holds a key other than enabled")
    enabled = fields.get("enabled", False)
    if not isinstance(enabled, bool):
        problems.append("enabled must be true or false")
    if problems:
        return False, problems
    return enabled is True, []


# ---------------------------------------------------------------------------------- the listing


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a hook imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


def tracks_folder_readme(project_dir: str) -> bool:
    """Whether git tracks a README.md below `project_dir`, at any depth and outside any `.ai/`
    folder: one `git ls-files` call. The project's own git settings can name programs: the empty
    `core.fsmonitor` keeps git from starting one as the file monitor, and GIT_NO_LAZY_FETCH from
    starting one to fetch an object that a partial clone lacks; GIT_ALLOW_PROTOCOL does the second
    for a git that does not know GIT_NO_LAZY_FETCH. False when git cannot answer: not
    installed, failing, too slow, or no work tree there."""
    try:
        done = subprocess.run(
            [
                find_program("git"),
                "--no-optional-locks",
                "-c",
                "core.fsmonitor=",
                "-c",
                "help.autocorrect=0",
                "-C",
                project_dir,
                "ls-files",
                "-z",
                "--",
                README_PATHSPEC,
                AI_FOLDER_EXCLUDE,
            ],
            # A git older than 2.45 can ignore the first variable. The second allows only a
            # transport named `_`: git has none, and no alias key of a git that old can spell
            # `remote-_`. An empty list would allow an empty name, which `alias.remote-` defines.
            # `help.autocorrect=0` keeps git from taking a near name, `alias.remote-a`, for it.
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):  # fail open: no git, or git hangs
        return False
    return done.returncode == 0 and done.stdout.strip(b"\0") != b""


# ----------------------------------------------------------------------------------- the reply


def _warning(problems: list[str]) -> str:
    return (
        f"README reminder hook: {'/'.join(CONFIG_PARTS)} is not usable ({'; '.join(problems)}); "
        "no line was added to this prompt. Fix the file, or delete it to switch the hook off."
    )


# --- kit project: begin ---------------------------------------------------------------------------
# A copy of the support CLI's lemmi_ai_kit.workspace.kit_project, byte for byte the same in every
# standalone file that holds this block (skill scripts and hooks), each of which imports only the
# standard library. tests/test_kit_project.py names them, holds them equal to one another and their
# answers equal to the support CLI's. Edit all of them together, or none.
class KitProjectUnknown(Exception):
    """The kit project cannot be measured: `path` names what could not be read, `what` says why.
    Which project a session's lessons and usage belong in is then unknown."""

    def __init__(self, path: str, what: str) -> None:
        super().__init__(f"{path}: could not measure: {what}")
        self.path = path
        self.what = what


# A line: its number from 1, its text, and whether it is fenced.
_KpLine = tuple[int, str, bool]
_KP_MAP_PARTS = (".ai", "team-map.md")
_KP_COLUMNS = (
    "Service",
    "Owner",
    "Language",
    "Rules file",
    "Test command",
    "Produces",
    "Consumes",
)
_KP_NOT_OPENED = "it resolves outside the workspace or cannot be resolved; not opened"
_KP_MAP_BYTES = 4 * 1024 * 1024  # workspace.MAP_BYTES
_KP_POINTER = b"gitdir: "  # workspace.GIT_POINTER
_KP_POINTER_BYTES = 64 * 1024  # workspace.GIT_POINTER_BYTES
# The patterns of workspace.MARKER_RE and spec_tables' fence, delimiter-row and cell readers, kept
# as text and compiled by `re`'s own cache, so no file gains a compiled pattern of its own.
_KP_MARKER = r"\s*<!--\s*lemmi-ai-kit:(?P<edge>begin|end)\s+(?P<id>[A-Za-z0-9_-]+)(?:\s.*?)?-->\s*"
_KP_FENCE = r"\s*(?P<run>`{3,}+(?!.*`)|~{3,})(?P<rest>.*)"
_KP_DELIMITER = r"\s*(?:\|\s*)?:?-+:?\s*(?:\|\s*:?-+:?\s*)*(?:\|\s*)?"
_KP_PIPE = r"(?<!\\)\|"
# The working folders of a `.ai/`, and what macOS writes in a folder opened in Finder
# (workspace.WORKING_FOLDERS, workspace.FINDER_FILE).
_KP_WORKING = frozenset({"handoffs", "retrospectives", "tasks", "tmp"})
_KP_FINDER = ".DS_Store"


def _kp_marks(folder: str, entry: str) -> bool:
    """Whether `folder`'s `.ai` or `.git` entry marks it a project: `.ai` a folder, `.git` a
    folder or a worktree's file (checks.marks_a_project)."""
    path = os.path.join(folder, entry)
    return os.path.isdir(path) or (entry == ".git" and os.path.isfile(path))


def _kp_own(folder: str) -> bool:
    """Whether `folder` holds a `.ai/` folder of its own for rules 1 and 2: one that is empty,
    cannot be listed, or holds a name besides `.DS_Store` that is no working folder. One that
    holds only working folders is passed over (workspace._working_only)."""
    if not _kp_marks(folder, ".ai"):
        return False
    try:
        with os.scandir(os.path.join(folder, ".ai")) as entries:
            names = {entry.name for entry in entries} - {_KP_FINDER}
    except OSError:
        return True
    return not names or not names <= _KP_WORKING


def _kp_bytes(opened: str, limit: int | None) -> bytes | None:
    """The bytes of the file at `opened` when it is a regular file of at most `limit` bytes (any
    size with no limit), else None: opened without waiting and statted open, so a named pipe or
    a device never holds a hook, and read no further than one byte past `limit`
    (workspace._bytes_within). OSError when it cannot be opened or read."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(opened, flags)
    try:
        if os.fstat(descriptor).st_mode & 0o170000 != 0o100000:  # not stat.S_ISREG
            return None
        with open(descriptor, "rb", closefd=False) as handle:
            data = handle.read(-1 if limit is None else limit + 1)
    finally:
        os.close(descriptor)
    return data if limit is None or len(data) <= limit else None


def _kp_seen(path: str, named: str) -> bool:
    """Whether anything sits at `path`, a link not followed; could not measure naming `named` when
    the system refuses to say."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"it could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return True


def _kp_is_file(path: str, named: str) -> bool:
    """Whether `path` is a regular file, links followed; could not measure naming `named`."""
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return os.path.isfile(path)


def _kp_is_link(path: str) -> bool:
    """A symlink, or on Windows a junction (stat.IO_REPARSE_TAG_MOUNT_POINT)."""
    if os.path.islink(path):
        return True
    if sys.platform == "win32":
        try:
            return os.lstat(path).st_reparse_tag == 0xA0000003
        except OSError:
            return False
    return False


def _kp_same(first: str, second: str) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(
        os.path.abspath(second)
    )


def _kp_within(path: str, root: str) -> bool:
    path, root = os.path.normcase(path), os.path.normcase(root)
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # another drive
        return False


def _kp_guard(workspace: str, path: str) -> str | None:
    """`path` resolved, when it stays inside `workspace` read lexically and after its links are
    followed; None when it leaves (workspace.guard)."""
    root = os.path.normpath(os.path.abspath(workspace))
    lexical = os.path.normpath(os.path.join(root, path))
    if not _kp_within(lexical, root):
        return None
    try:
        resolved = os.path.realpath(lexical)
        real_root = os.path.realpath(root)
    except (OSError, ValueError):
        return None
    return resolved if _kp_within(resolved, real_root) else None


def _kp_fence(text: str) -> tuple[str, str] | None:
    match = re.fullmatch(_KP_FENCE, text)
    return None if match is None else (match["run"], match["rest"].strip())


def _kp_closes(run: str, opening: str) -> bool:
    return run[0] == opening[0] and len(run) >= len(opening)


def _kp_spans(texts: list[str]) -> list[tuple[int, int | None]]:
    """The fenced blocks among `texts`, each its opening index and its closing one, None for a
    block that runs to the end (spec_tables._fence_spans)."""
    spans: list[tuple[int, int | None]] = []
    opened: tuple[int, str] | None = None
    for index, text in enumerate(texts):
        fence = _kp_fence(text)
        if fence is None:
            continue
        if opened is None:
            opened = (index, fence[0])
        elif _kp_closes(fence[0], opened[1]) and not fence[1]:
            spans.append((opened[0], index))
            opened = None
    if opened is not None:
        spans.append((opened[0], None))
    return spans


def _kp_refuse_open_fences(path: str, texts: list[str]) -> None:
    for first, last in _kp_spans(texts):
        if last is None:
            raise KitProjectUnknown(path, "a code block that is never closed")
        opening = _kp_fence(texts[first])
        for text in texts[first + 1 : last]:
            inner = _kp_fence(text)
            if opening and inner and _kp_closes(inner[0], opening[0]):
                why = "a code block that holds the opening fence of another block"
                raise KitProjectUnknown(path, why)


def _kp_read(path: str, opened: str, markdown: bool) -> list[_KpLine]:
    """The lines of the file at `opened`, named `path`: could not measure when it cannot be read
    or is not UTF-8 text, and for a Markdown file when a code block cannot be closed
    (spec_tables.read_document)."""
    try:
        data = _kp_bytes(opened, None)
    except FileNotFoundError:
        raise KitProjectUnknown(path, "the file is absent") from None
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(path, why) from None
    if data is None:
        raise KitProjectUnknown(path, "the file is no regular file; not read")
    body = data.removeprefix(b"\xef\xbb\xbf")
    if b"\0" in body:
        why = "the file holds a NUL character, so it is not UTF-8 text"
        raise KitProjectUnknown(path, why)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise KitProjectUnknown(path, "the file is not UTF-8 text") from None
    texts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if texts and not texts[-1]:
        texts.pop()
    if markdown:
        _kp_refuse_open_fences(path, texts)
    fenced = [False] * len(texts)
    for first, last in _kp_spans(texts):
        for index in range(first, len(texts) if last is None else last + 1):
            fenced[index] = True
    return [
        (number, line, mark)
        for number, (line, mark) in enumerate(zip(texts, fenced, strict=True), start=1)
    ]


def _kp_blocks(path: str, lines: list[_KpLine], block: str) -> list[list[_KpLine]]:
    """The bodies of every `block` block of `lines`; could not measure for a broken marker
    (workspace.blocks_in)."""
    found: list[list[_KpLine]] = []
    opened: int | None = None
    for number, text, fenced in lines:
        match = None if fenced else re.fullmatch(_KP_MARKER, text)
        if match is None or match["id"] != block:
            continue
        if match["edge"] == "begin":
            if opened is not None:
                why = f"a second begin marker of {block} before the end of the one at line {opened}"
                raise KitProjectUnknown(path, why)
            opened = number
            continue
        if opened is None:
            why = f"an end marker of {block} with no begin marker"
            raise KitProjectUnknown(path, why)
        found.append(lines[opened : number - 1])
        opened = None
    if opened is not None:
        raise KitProjectUnknown(path, f"a begin marker of {block} with no end marker")
    return found


def _kp_marked_blocks(workspace: str, path: str, block: str) -> list[list[_KpLine]]:
    """Every `block` block of the Markdown file at `path`; none when it is absent or no regular
    file (workspace.marked_blocks)."""
    if not _kp_seen(path, path):
        return []
    guarded = _kp_guard(workspace, path)
    if guarded is None:
        raise KitProjectUnknown(path, _KP_NOT_OPENED)
    if not _kp_is_file(guarded, path):
        return []
    return _kp_blocks(path, _kp_read(path, guarded, True), block)


def _kp_cells(text: str) -> list[str]:
    stripped = text.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(_KP_PIPE, stripped)]


def _kp_is_row(line: _KpLine) -> bool:
    return not line[2] and "|" in line[1] and bool(line[1].strip())


def _kp_piped(line: _KpLine) -> bool:
    return line[1].lstrip().startswith("|")


def _kp_is_folder_name(name: str) -> bool:
    return bool(name) and name not in (".", "..") and not ({"/", "\\"} & set(name))


def _kp_values(cell: str) -> list[str]:
    """The values of a list cell, split at each comma outside parentheses
    (spec_tables.split_values with the empty token `-`)."""
    text = cell.strip()
    if not text or text == "-":
        return []
    values: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "," and depth == 0:
            values.append("".join(current).strip())
            current = []
            continue
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        current.append(char)
    values.append("".join(current).strip())
    return values


def _kp_table_starts(lines: list[_KpLine]) -> list[int]:
    starts: list[int] = []
    index = 0
    while index + 1 < len(lines):
        header, delimiter = lines[index], lines[index + 1]
        if (
            _kp_is_row(header)
            and _kp_is_row(delimiter)
            and re.fullmatch(_KP_DELIMITER, delimiter[1])
        ):
            starts.append(index)
            index += 2
            while index < len(lines) and _kp_is_row(lines[index]):
                index += 1
            continue
        index += 1
    return starts


def _kp_table(path: str, body: list[_KpLine]) -> tuple[list[str], list[list[str]]]:
    """The columns and the rows of the one table in a `team-map` block's body, with every refusal
    of the table reader (spec_tables.read_table)."""
    starts = _kp_table_starts(body)
    if len(starts) != 1:
        why = "no table" if not starts else "a second table"
        raise KitProjectUnknown(path, f"{why} under the team-map block")
    columns = _kp_cells(body[starts[0]][1])
    if len(_kp_cells(body[starts[0] + 1][1])) != len(columns):
        why = "the table under the team-map block has a delimiter row unlike its header"
        raise KitProjectUnknown(path, why)
    if len(set(columns)) != len(columns):
        why = "the table under the team-map block repeats a column"
        raise KitProjectUnknown(path, why)
    missing = [column for column in _KP_COLUMNS if column not in columns]
    if missing:
        why = f"the table under the team-map block has no {', '.join(missing)} column"
        raise KitProjectUnknown(path, why)
    rows: list[list[str]] = []
    after = starts[0] + 2
    while after < len(body) and _kp_is_row(body[after]):
        cells = _kp_cells(body[after][1])
        if len(cells) != len(columns):
            why = f"a row of the table under the team-map block has {len(cells)} cells"
            raise KitProjectUnknown(path, why)
        rows.append(cells)
        after += 1
    piped = all(_kp_piped(line) for line in body[starts[0] : after])
    for line in body[after:]:
        if _kp_is_row(line) and (_kp_piped(line) or not piped):
            why = "a row after the end of the table under the team-map block"
            raise KitProjectUnknown(path, why)
    return columns, rows


def _kp_services(path: str, body: list[_KpLine]) -> frozenset[str]:
    """The services a `team-map` block's table lists whose names each name one folder, with every
    refusal of the team map's reader (spec_tables.read_team_map_table)."""
    columns, rows = _kp_table(path, body)
    names: set[str] = set()
    for cells in rows:
        row = dict(zip(columns, cells, strict=True))
        service = row["Service"]
        if service in ("", "-") or "," in service:
            why = "the team-map block: a Service cell is empty or names more than one value"
            raise KitProjectUnknown(path, why)
        if "" in _kp_values(row["Produces"]) or "" in _kp_values(row["Consumes"]):
            why = "the team-map block: a list cell holds an empty value between two commas"
            raise KitProjectUnknown(path, why)
        if _kp_is_folder_name(service):
            names.add(service)
    return frozenset(names)


def _kp_names_listed(lines: list[_KpLine]) -> frozenset[str]:
    """The service names `lines` list, read leniently (workspace._names_listed)."""
    rows = [line[1] for line in lines if _kp_is_row(line)]
    header = next(
        (index for index, row in enumerate(rows) if "Service" in _kp_cells(row)), None
    )
    if header is None:
        return frozenset()
    column = _kp_cells(rows[header]).index("Service")
    names: set[str] = set()
    for row in rows[header + 1 :]:
        cells = _kp_cells(row)
        if re.fullmatch(_KP_DELIMITER, row) or column >= len(cells):
            continue
        if _kp_is_folder_name(cells[column]):
            names.add(cells[column])
    return frozenset(names)


def _kp_map_read_whole(parent: str, map_file: str) -> frozenset[str]:
    """The services of the map file `map_file` at `parent`, read with every refusal of the kit,
    a file with no `team-map` block or with two refused too (workspace._map_read_whole)."""
    blocks = _kp_marked_blocks(parent, map_file, "team-map")
    if len(blocks) != 1:
        why = f"the map file holds {len(blocks)} team-map blocks; it needs exactly one"
        raise KitProjectUnknown(map_file, why)
    return _kp_services(map_file, blocks[0])


def _kp_names_read_leniently(parent: str, map_file: str) -> frozenset[str]:
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        return frozenset()
    try:
        return _kp_names_listed(_kp_read(map_file, guarded, False))
    except KitProjectUnknown:
        return frozenset()


def _kp_has_repository(folder: str, services: frozenset[str]) -> bool:
    return any(os.path.lexists(os.path.join(folder, name, ".git")) for name in services)


def _kp_counts_at(parent: str, tracked: str, services: frozenset[str]) -> bool:
    """Whether a map at `tracked` listing `services` counts at `parent` (workspace._counts_at)."""
    if _kp_same(tracked, parent):
        return True
    return _kp_has_repository(parent, services) and not _kp_has_repository(
        tracked, services
    )


_KpJudged = tuple[tuple[str, frozenset[str]] | None, KitProjectUnknown | None]


def _kp_judged(parent: str, map_file: str) -> _KpJudged:
    """A map that reads and counts at `parent`, as its tracked location and services; or the
    refusal of a map of which nothing reads, as an entry that cannot be read; or neither. A map
    the kit refuses whose names, read leniently, count at `parent` raises its refusal
    (workspace._judged_map)."""
    tracked = os.path.dirname(os.path.dirname(map_file))
    try:
        services = _kp_map_read_whole(parent, map_file)
    except KitProjectUnknown as refusal:
        names = _kp_names_read_leniently(parent, map_file)
        if _kp_counts_at(parent, tracked, names):
            raise
        return (None, None) if names else (None, refusal)
    if not _kp_counts_at(parent, tracked, services):
        return None, None
    return (tracked, services), None


def _kp_folders_in(parent: str) -> list[str]:
    """The folders directly inside `parent` in name order, a dot-entry and a link never among them
    (workspace._folders_in)."""
    try:
        with os.scandir(parent) as entries:
            found = [
                entry.path
                for entry in entries
                if not entry.name.startswith(".")
                and entry.is_dir(follow_symlinks=False)
                and not _kp_is_link(entry.path)
            ]
    except OSError as error:
        why = f"the folder could not be listed ({type(error).__name__})"
        raise KitProjectUnknown(parent, why) from None
    return sorted(found, key=lambda path: os.path.normcase(os.path.basename(path)))


def _kp_map_file_of(parent: str, folder: str) -> str | None:
    """The map file of `folder` (`parent`, or a repository directly inside it), read whole, or None;
    could not measure for the entry, its `.ai/` or its map file, and for a map file that is no
    regular file or holds more than `_KP_MAP_BYTES` (workspace._map_file_of)."""
    kit = os.path.join(folder, ".ai")
    map_file = os.path.join(folder, *_KP_MAP_PARTS)
    if folder != parent and not _kp_seen(os.path.join(folder, ".git"), folder):
        return None
    if not _kp_seen(kit, folder) or not _kp_seen(map_file, kit):
        return None
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        raise KitProjectUnknown(map_file, _KP_NOT_OPENED)
    try:
        data = _kp_bytes(guarded, _KP_MAP_BYTES)
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(map_file, why) from None
    if data is None:
        why = f"the file is no regular file of at most {_KP_MAP_BYTES} bytes; not read"
        raise KitProjectUnknown(map_file, why)
    return map_file


def _kp_claude_holds_team_block(folder: str) -> bool:
    """Whether `folder`'s `CLAUDE.md` holds a `team-block` marker outside a code fence; a broken one
    counts (workspace._claude_holds_team_block)."""
    path = os.path.join(folder, "CLAUDE.md")
    try:
        guarded = _kp_guard(folder, path) if _kp_seen(path, path) else None
        if guarded is None or not _kp_is_file(guarded, path):
            return False
        lines = _kp_read(path, guarded, True)
    except KitProjectUnknown:
        return False
    try:
        return bool(_kp_blocks(path, lines, "team-block"))
    except KitProjectUnknown:
        return True


def _kp_listing(repository: str) -> str | None:
    """Rule 2: the tracked location of the one map at `repository`'s parent that counts there and
    lists its folder name (workspace.listing_team_project)."""
    parent = os.path.dirname(repository)
    if parent == repository:
        return None
    maps: list[str] = []
    unread: list[KitProjectUnknown] = []
    try:
        folders = [parent, *_kp_folders_in(parent)]
    except KitProjectUnknown as problem:
        unread.append(problem)
        folders = [parent]
    for folder in folders:
        try:
            found = _kp_map_file_of(parent, folder)
        except KitProjectUnknown as problem:
            unread.append(problem)
            continue
        if found is not None:
            maps.append(found)
    judged = [_kp_judged(parent, map_file) for map_file in maps]
    counting = [found for found, _ in judged if found is not None]
    unread += [problem for _, problem in judged if problem is not None]
    if unread and (
        counting
        or os.path.isdir(os.path.join(parent, ".ai"))
        or _kp_claude_holds_team_block(parent)
    ):
        raise unread[0]
    name = os.path.basename(repository)
    listing = [tracked for tracked, services in counting if name in services]
    if len(listing) > 1:
        files = " and ".join(
            os.path.join(tracked, *_KP_MAP_PARTS) for tracked in listing
        )
        why = f"{len(listing)} team maps list {name} as a service, {files}; no map is picked"
        raise KitProjectUnknown(os.path.join(listing[0], *_KP_MAP_PARTS), why)
    return listing[0] if listing else None


def _kp_main_worktree(top: str) -> str | None:
    """The main folder of the repository that `top` is a linked worktree of, read from its `.git`
    file and the `commondir` file that one leads to; None, never an error, for anything else
    (workspace.main_worktree)."""
    try:
        named = _kp_bytes(os.path.join(top, ".git"), _KP_POINTER_BYTES)
        if named is None or not named.startswith(_KP_POINTER):
            return None
        own = os.path.join(
            top, os.fsdecode(named.removeprefix(_KP_POINTER).rstrip(b"\r\n"))
        )
        shared = _kp_bytes(os.path.join(own, "commondir"), _KP_POINTER_BYTES)
        if shared is None:
            return None
        common = os.path.realpath(
            os.path.join(own, os.fsdecode(shared.rstrip(b"\r\n")))
        )
    except (OSError, ValueError):  # ValueError: bytes that are no path
        return None
    return os.path.dirname(common) if os.path.basename(common) == ".git" else None


def _kp_find_project_root(chain: list[str]) -> str | None:
    """The nearest folder of `chain` holding `.ai/`, else `.git` (checks.find_project_root)."""
    for entry in (".ai", ".git"):
        for folder in chain:
            if _kp_marks(folder, entry):
                return folder
    return None


def kit_project(folder: str) -> str | None:
    """The folder whose `.ai/` the lessons and usage of a session at `folder` belong in, resolved,
    with `T` the git top, the nearest folder from `folder` up holding `.git`: (1) the nearest folder
    from `folder` up to `T` holding a `.ai/` of its own (`_kp_own`); (2) the tracked location of
    the one team map at `T`'s parent that counts there and lists `T`'s folder name, or, when none
    does and `T` is a linked worktree whose main folder holds no `.ai/` of its own, the same of
    its main folder; (3) else the nearest
    folder from `folder` up holding `.ai/`, else `.git`. None when no folder up holds either. Raises
    KitProjectUnknown where the support CLI's could not measure."""
    chain = [os.path.realpath(folder)]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    top = next((up for up in chain if _kp_marks(up, ".git")), None)
    if top is None:
        return _kp_find_project_root(chain)
    own = next((up for up in chain[: chain.index(top) + 1] if _kp_own(up)), None)
    if own is not None:
        return own
    found = _kp_listing(top)
    if found is None:
        main = _kp_main_worktree(top)
        if main is not None and not _kp_own(main):
            found = _kp_listing(main)
    return found or _kp_find_project_root(chain)


def kit_folder(folder: str, launched: str | None) -> str:
    """The folder a hook reads its `.ai/` files in: `kit_project(folder)` when `folder` is
    `launched`, the folder `CLAUDE_PROJECT_DIR` names, where the session started. Otherwise
    `folder` as given: a payload's `cwd`, which is where the shell stands now, is read as before;
    and so is `folder` when its kit project is the same place, when no folder up holds `.ai/` or
    `.git`, or when it cannot be measured or fails: a hook never blocks or goes quiet for its own
    failure."""
    if not launched or folder != launched:
        return folder
    try:
        found = kit_project(folder)
    except Exception:
        return folder
    if found is None or found == os.path.realpath(folder):
        return folder
    return found


# --- kit project: end -----------------------------------------------------------------------------


def decide(raw: bytes, environ: Mapping[str, str]) -> str:
    """The text to print on stdout for one payload: the line, a warning, or nothing at all."""
    try:
        payload: Any = json.loads(raw.decode("utf-8-sig"))
    except Exception:  # fail open: a payload that is not UTF-8 JSON is silence
        return ""
    if not isinstance(payload, dict):
        return ""
    project = environ.get("CLAUDE_PROJECT_DIR") or cast(dict[str, Any], payload).get(
        "cwd"
    )
    if not isinstance(project, str) or not project or "\x00" in project:
        return ""
    launched = environ.get("CLAUDE_PROJECT_DIR")
    enabled, problems = load_switch(kit_folder(project, launched))
    if problems:
        return json.dumps({"systemMessage": _warning(problems)})
    if not enabled or not tracks_folder_readme(project):
        return ""
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": LINE,
            }
        }
    )


# --- own error: begin ---
# These lines stand in each hook script that can speak, and tests/test_hook_registration.py holds them
# equal: a hook script is one file that imports nothing of the kit.
def own_error(raw: bytes, error: Exception) -> str:
    """The reply when this script itself fails: the launcher's message for a missing script, so that a
    hook that judged nothing does not look like a clean pass. Once a session, kept by an empty folder in
    the temporary one; "" when the payload names no session or that folder cannot be made, for the
    message would then come with every call. It names the kind of the error only: its text can quote the
    call."""
    try:
        import hashlib  # not at the top: it takes 20 to 40 ms, and every call would pay that

        session = json.loads(raw.decode("utf-8-sig", errors="replace"))["session_id"]
        mark = hashlib.sha256((session + __file__).encode()).hexdigest()
        folder = os.environ.get("TMPDIR") or os.environ.get("TEMP") or "/tmp"
        os.mkdir(os.path.join("/", folder, f"lemmi-ai-kit-failed-hook-{mark}"))
    except Exception:
        return ""
    return json.dumps(
        {
            "systemMessage": "lemmi-ai-kit-core: this hook did nothing, because its script failed "
            f"({type(error).__name__}). Start a new session; if this message comes back, update or "
            f"reinstall the plugin. Failed: {__file__}"
        }
    )


# --- own error: end ---


def main() -> None:
    raw = b""
    try:
        raw = sys.stdin.buffer.read()
        out = decide(raw, os.environ)
    except Exception as error:
        # Fail open: a bug here must never get in the way of a prompt.
        out = own_error(raw, error)
    try:
        if out:
            sys.stdout.write(out)  # ASCII only: json.dumps escapes everything else
            sys.stdout.flush()
    except OSError:  # nobody reads the reply
        return


if __name__ == "__main__":
    main()
