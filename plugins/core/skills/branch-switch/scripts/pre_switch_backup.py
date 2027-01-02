"""Save the tracked changes and an inventory of the untracked files BEFORE a branch switch, and name
each unsaved file that the session did not name as its own.

Usage:

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/pre_switch_backup.py" <target-branch> --mine "<file>" "<file>"

It reads the repository of the folder it is started in, and its first line names that repository and
its branch: in a folder with several repositories, start it in the one whose branch moves.

Writes ONE new folder, `<git dir>/pre-switch-backups/<UTC stamp>-<target-branch>/`, and prints its
absolute path as the LAST line of stdout so the caller can quote it to the user before switching.
It lives under the git directory because that is never tracked, never swept by `git clean`, and
never read by a publication scan; a folder inside the working tree is all three. It is the git
directory that all worktrees share, since `git worktree remove` takes the own one of a linked
worktree along. The branch name is stored with every character outside `A-Za-z0-9._-` turned into
`-`, so `feature/x` is one folder, not two.

Each file holds the output of one git command, byte for byte:

    unstaged-tracked.patch    git diff --binary
    staged-tracked.patch      git diff --cached --binary
    untracked-inventory.txt   git ls-files --others --exclude-standard --full-name -- :/
    stash-list.txt            git stash list
    head-at-backup.txt        git rev-parse HEAD
    branch-at-backup.txt      git rev-parse --abbrev-ref HEAD    (`HEAD` when detached)
    tracked-against-head.patch  git diff --binary HEAD
    unsaved-files.txt         git status --porcelain=v1 -z --untracked-files=all

Every file is of the whole repository, also when the script is started in a subfolder, and the
inventory names each untracked file from the top of the work tree.

`--binary` is deliberate: without it a changed binary file is backed up as the words "Binary
files differ", which restores nothing. The patches are written as git itself writes them, whatever
diff tool, colour or path prefix the user has set for reading diffs, so `git apply` can restore them.

The last patch holds the staged and the unstaged changes in one, against HEAD. While a merge, a
rebase or a cherry-pick is stopped at a conflict, it is the one to restore from, on the commit that
head-at-backup.txt names: git writes an unmerged file into the other two in a form that `git apply`
passes over without a word. The script names those files on a line that starts with UNMERGED.

`--mine` takes the files that this session changed or made, as paths from the current folder; a
folder stands for every file below it. Each other unsaved file is printed under a line that starts
with NOT NAMED AS YOURS, changed ones first. It can belong to another session at work in the folder,
so the person is asked before anything happens to it. Without `--mine` every unsaved file is printed,
and with nothing to print there is no such line. A path of `--mine` that is no unsaved file is said,
too: a misspelt name hides nothing. A renamed file is printed by both names.

Under a line that starts with RUNS AS A HOOK stand the files that Claude Code's settings of the
project run as hooks and that no commit holds, whoever made them: the unsaved ones, and the ones that
git ignores, which are in no other list. With its file gone, a hook can block every tool call.

NOT saved, and the script says so on every run: the CONTENTS of untracked files (the inventory
holds names only; they stay in the tree, and a stash takes one only by its name, with
`git stash push --include-untracked -- <file>`), ignored files, and changes inside a submodule (the
commit it stands at is saved).

The folder is made with a `mkdir` that fails when it exists, so a second run with the same stamp
can never overwrite the first backup.

Exit codes:

    0  every file written; the path is the last line of stdout
    1  a step failed (git missing, not a repository, a git command, a path of --mine outside the
       repository, the folder already exists, a write): the step is named on stderr and nothing
       is printed on stdout. A half-written folder is left in place and stderr says it is INCOMPLETE
    2  usage error (argparse)

--stamp STAMP  name the folder with STAMP instead of the current UTC time (`YYYYMMDDTHHMMSSZ`).
               It exists so a test can run the script twice inside one second.

Forces UTF-8 output so a path with non-ASCII characters prints on a legacy console codepage.
"""

import argparse
import contextlib
import errno
import json
import ntpath
import os
import posixpath
import re
import subprocess
import sys
from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import cast

BACKUP_FOLDER = "pre-switch-backups"
UNSAVED_FILE = "unsaved-files.txt"
# How many files a run prints by name; all of them stand in UNSAVED_FILE.
SHOWN = 20

# A diff over the work tree writes the index afresh, under git's lock: another session may be about
# to commit here. `--no-optional-locks` does not stop it (git 2.55), this setting does.
_NO_REFRESH = ("-c", "diff.autoRefreshIndex=false")

# `git diff` as `git apply` can read it again: a diff tool, a text conversion, colour, other path
# prefixes, paths relative to the current folder or fewer context lines, each a setting that people
# have for reading diffs, print a patch that restores nothing or not all of it.
_PATCH = (
    *_NO_REFRESH,
    "-c",
    "diff.relative=false",
    "diff",
    "--binary",
    "--no-ext-diff",
    "--no-textconv",
    "--no-color",
    "--src-prefix=a/",
    "--dst-prefix=b/",
    "--submodule=short",
    "--ignore-submodules=dirty",
    "-U3",
)

# By itself `git ls-files` lists only what is below the folder it runs in. `:/` asks for the whole
# work tree and `--full-name` names each file from its top. With GIT_LITERAL_PATHSPECS set, git
# would read `:/` as a name and list nothing, with exit 0, so that setting is switched off.
_UNTRACKED = (
    "--no-literal-pathspecs",
    "ls-files",
    "--others",
    "--exclude-standard",
    "--full-name",
    "--",
    ":/",
)

# Settings of the environment that change what a git command here does: GIT_DIFF_OPTS wins over the
# `-U3` of the patches, and git refuses the pathspecs of this script beside two of the others.
_LEFT_OUT = (
    "GIT_DIFF_OPTS",
    "GIT_LITERAL_PATHSPECS",
    "GIT_GLOB_PATHSPECS",
    "GIT_NOGLOB_PATHSPECS",
    "GIT_ICASE_PATHSPECS",
)

# Every file whose content no commit holds, named from the top whatever the user set for `git
# status`, and without the lock that _NO_REFRESH speaks of.
_UNSAVED = (
    "--no-optional-locks",
    "status",
    "--porcelain=v1",
    "-z",
    "--untracked-files=all",
    "--no-renames",
    "--ignore-submodules=dirty",
)

# How the command of a hook writes the project's folder, in a shell of either kind.
_PROJECT_DIR = r"\$\{?CLAUDE_PROJECT_DIR\}?|%CLAUDE_PROJECT_DIR%"

# (file name, the git arguments whose output it holds), in the order the files are written.
SNAPSHOTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("unstaged-tracked.patch", _PATCH),
    ("staged-tracked.patch", (*_PATCH, "--cached")),
    ("untracked-inventory.txt", _UNTRACKED),
    ("stash-list.txt", ("stash", "list")),
    ("head-at-backup.txt", ("rev-parse", "HEAD")),
    ("branch-at-backup.txt", ("rev-parse", "--abbrev-ref", "HEAD")),
    ("tracked-against-head.patch", (*_PATCH, "HEAD")),
    (UNSAVED_FILE, _UNSAVED),
)


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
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


def _git(*args: str) -> bytes:
    """The stdout of `git <args>`, byte for byte. Any failure raises, naming the command.

    A `GIT_DIR` or `GIT_INDEX_FILE` in the environment is kept on purpose: the checkout that follows
    in the same shell obeys it too, and the backup must be of the repository that checkout moves. No file
    monitor starts: the repository can name any program as one."""
    env = {name: value for name, value in os.environ.items() if name not in _LEFT_OUT}
    try:
        done = subprocess.run(
            [find_program("git"), "-c", "core.fsmonitor=", *args],
            capture_output=True,
            check=False,
            env=env,
        )
    except OSError as error:
        raise RuntimeError(f"could not run git: {error}") from error
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"`git {' '.join(args)}` exited {done.returncode}: {said}")
    return done.stdout


def take_backup(target_branch: str, stamp: str) -> Path:
    """Write the snapshot folder and return it; raise `RuntimeError` at the first failed step."""
    shared = _git("rev-parse", "--git-common-dir").decode("utf-8").strip()
    git_dir = Path(shared).resolve()  # git names it from the current folder
    leaf = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{stamp}-{target_branch}").strip("-")
    folder = git_dir / BACKUP_FOLDER / leaf
    try:
        folder.mkdir(parents=True)  # exist_ok stays False: a backup is never reused
    except FileExistsError as error:
        raise RuntimeError(f"{folder} already exists and was left untouched") from error
    except OSError as error:
        raise RuntimeError(f"cannot create {folder}: {error}") from error
    try:
        for name, args in SNAPSHOTS:
            (folder / name).write_bytes(_git(*args))
    except (RuntimeError, OSError) as error:
        raise RuntimeError(f"INCOMPLETE backup left at {folder}: {error}") from error
    return folder


def unmerged_files() -> list[str]:
    """The files a stopped merge left unmerged, from the top of the repository."""
    listed = _git(
        *(*_NO_REFRESH, "-c", "diff.relative=false", "diff"),
        *("--name-only", "--diff-filter=U", "-z"),
    )
    return sorted(set(_names(listed)))


def _names(listed: bytes) -> list[str]:
    """The names in what a git command printed with `-z`."""
    return [
        name for name in listed.decode("utf-8", errors="replace").split("\0") if name
    ]


def _top() -> Path:
    """The top folder of the work tree, links resolved."""
    return Path(_git("rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve()


def looked_at() -> str:
    """The line that says which repository a run read, and which branch it is on."""
    branch = _git("branch", "--show-current").decode("utf-8", errors="replace").strip()
    on = f"the branch {_shown(branch)}" if branch else "no branch"
    return f"Looked at {_shown(str(_top()))}, on {on}."


def unsaved_files(paths: Sequence[str] = ()) -> dict[str, str]:
    """What stands unsaved in the tree, `changed` or `untracked` for each name from its top; with
    `paths`, only what they name. git reads them, so each may be a folder and none a pattern."""
    listed = _git("--literal-pathspecs", *_UNSAVED, *(("--", *paths) if paths else ()))
    entries = listed.decode("utf-8", errors="replace").split("\0")
    return {
        entry[3:]: "untracked" if entry.startswith("??") else "changed"
        for entry in entries
        if entry
    }


def not_unsaved(paths: Sequence[str], mine: Collection[str]) -> list[str]:
    """The `paths` that name no unsaved file: none of `mine`, which git found for them, is one of
    them or lies below it."""
    top = _top()
    found = {os.path.normcase(top / name) for name in mine}
    folded = {path: os.path.normcase(os.path.realpath(path)) for path in paths}
    return [
        path
        for path, full in folded.items()
        if not any(name == full or name.startswith(full + os.sep) for name in found)
    ]


def _texts(value: object) -> list[str]:
    """Each text inside a value that was read from JSON, at any depth."""
    if isinstance(value, dict):
        value = list(cast("dict[str, object]", value).values())
    if isinstance(value, list):
        return [text for part in cast("list[object]", value) for text in _texts(part)]
    return [value] if isinstance(value, str) else []


def hook_commands(top: Path) -> list[str]:
    """What the project's settings of Claude Code run as hooks, with `/` in each path and `top` for
    the project's folder."""
    found: list[str] = []
    for name in ("settings.json", "settings.local.json"):
        with contextlib.suppress(OSError, ValueError, RecursionError):
            settings = json.loads((top / ".claude" / name).read_text(encoding="utf-8"))
            if isinstance(settings, dict):
                found += _texts(cast("dict[str, object]", settings).get("hooks"))
    return [
        re.sub(_PROJECT_DIR, lambda _: top.as_posix(), text.replace("\\", "/"))
        for text in found
    ]


def ignored_hooks(top: Path, commands: Sequence[str]) -> list[str]:
    """The files that git ignores and that one of the `commands` names by its path. They are looked
    for by that path, since a list of all that is ignored can run to a hundred thousand names."""
    paths: set[str] = set()
    for command in commands:
        # A path between quotes can hold a blank, and one can go on behind them: `"$DIR"/a.sh`.
        plain = re.split(r"[\s;&|()<>]+", re.sub("[\"']", "", command))
        for piece in {*re.split("[\"']", command), *plain}:
            with contextlib.suppress(OSError, ValueError):
                named = top / piece
                file = Path(os.path.realpath(named.parent), named.name)
                if file.is_file():
                    paths.add(file.relative_to(top).as_posix())
    if not paths:
        return []
    return _names(
        _git(
            *("--no-literal-pathspecs", "ls-files", "--others", "--ignored"),
            *("--exclude-standard", "--full-name", "-z", "--"),
            *(f":(top,literal){path}" for path in sorted(paths)),
        )
    )


def hooks_at_risk(unsaved: Collection[str]) -> list[str]:
    """The files that Claude Code runs as hooks here and that no commit holds: of the `unsaved` ones
    those whose last name stands in a hook's command, and the ones that git ignores."""
    top = _top()
    commands = hook_commands(top)
    text = "\n".join(commands)
    known = [
        name
        for name in sorted(unsaved)
        if re.search(
            rf"(?<![\w.-]){re.escape(PurePosixPath(name).name)}(?![\w.-])", text
        )
    ]
    ignored = [
        f"{_shown(name)} (git ignores it)" for name in ignored_hooks(top, commands)
    ]
    return [*map(_shown, known), *ignored]


def _shown(name: str) -> str:
    """`name` on one line: a character that does not print stands as its escape."""
    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in name)


def print_not_named(others: dict[str, str]) -> None:
    """The unsaved files the session did not name as its own, one to a line, changed ones first."""
    if not others:
        return
    print(
        f"NOT NAMED AS YOURS: {len(others)} unsaved file(s). Ask the person before a switch, a "
        "stash or a move touches them:"
    )
    ordered = sorted((kind, name) for name, kind in others.items())
    for kind, name in ordered[:SHOWN]:
        print(f"  {kind}: {_shown(name)}")
    if len(ordered) > SHOWN:
        print(f"  and {len(ordered) - SHOWN} more in {UNSAVED_FILE}")


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument(
        "target_branch", help="the branch being switched TO; it names the folder"
    )
    parser.add_argument(
        "--mine",
        nargs="+",
        action="extend",
        default=[],
        metavar="FILE",
        help="the files this session changed or made; every other unsaved file is printed",
    )
    parser.add_argument(
        "--stamp", help="folder stamp instead of the UTC time (YYYYMMDDTHHMMSSZ)"
    )
    args = parser.parse_args(argv)
    stamp = args.stamp or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    try:
        mine = unsaved_files(args.mine) if args.mine else {}
        strays = not_unsaved(args.mine, mine)
        unsaved = unsaved_files()
        hooks = hooks_at_risk(unsaved)
        where = looked_at()
        folder = take_backup(args.target_branch, stamp)
        unmerged = unmerged_files()
    except RuntimeError as error:
        print(f"pre_switch_backup: {error}", file=sys.stderr)
        return 1
    print(where)
    print(
        "Saved: the unstaged and staged tracked changes (as binary-safe patches), the names of"
    )
    print("untracked files, the stash list, HEAD and the branch.")
    print(
        "NOT saved: the CONTENTS of untracked files (they stay in the tree; a stash takes one only "
        "by its name, with `git stash push --include-untracked -- <file>`), ignored files, and "
        "changes inside a submodule."
    )
    if unmerged:
        print(
            f"UNMERGED: {len(unmerged)} file(s): {', '.join(unmerged)}. The first two patches may "
            "lack them, and `git apply` does not say so. To restore them, `git apply` "
            "tracked-against-head.patch alone, on the commit in head-at-backup.txt (after "
            "`git merge --abort` you are on it)."
        )
    if strays:
        print(
            f"--mine names what is not unsaved here: {', '.join(map(_shown, strays))}"
        )
    if hooks:
        print(
            f"RUNS AS A HOOK: {len(hooks)} file(s) that no commit holds. Ask the person before one is "
            "stashed, moved or deleted, your own too, because without it Claude Code can refuse every "
            "tool call here:"
        )
        for hook in hooks:
            print(f"  {hook}")
    print_not_named({n: kind for n, kind in unsaved.items() if n not in mine})
    print(folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
