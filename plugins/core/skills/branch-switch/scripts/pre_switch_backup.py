"""Save the tracked changes and an inventory of the untracked files BEFORE a branch switch.

Usage:

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/pre_switch_backup.py" <target-branch>

Writes ONE new folder, `<git dir>/pre-switch-backups/<UTC stamp>-<target-branch>/`, and prints its
absolute path as the LAST line of stdout so the caller can quote it to the user before switching.
It lives under the git directory because that is never tracked, never swept by `git clean`, and
never read by a publication scan; a folder inside the working tree is all three. The branch name
is stored with every character outside `A-Za-z0-9._-` turned into `-`, so `feature/x` is one
folder, not two.

Each file holds the output of one git command, byte for byte:

    unstaged-tracked.patch    git diff --binary
    staged-tracked.patch      git diff --cached --binary
    untracked-inventory.txt   git ls-files --others --exclude-standard --full-name -- :/
    stash-list.txt            git stash list
    head-at-backup.txt        git rev-parse HEAD
    branch-at-backup.txt      git rev-parse --abbrev-ref HEAD    (`HEAD` when detached)
    tracked-against-head.patch  git diff --binary HEAD

Every file is of the whole repository, also when the script is started in a subfolder, and the
inventory names each untracked file from the top of the work tree.

`--binary` is deliberate: without it a changed binary file is backed up as the words "Binary
files differ", which restores nothing. The patches are written as git itself writes them, whatever
diff tool, colour or path prefix the user has set for reading diffs, so `git apply` can restore them.

The last patch holds the staged and the unstaged changes in one, against HEAD. While a merge, a
rebase or a cherry-pick is stopped at a conflict, it is the one to restore from, on the commit that
head-at-backup.txt names: git writes an unmerged file into the other two in a form that `git apply`
passes over without a word. The script names those files on a line that starts with UNMERGED.

NOT saved, and the script says so on every run: the CONTENTS of untracked files (the inventory
holds names only; the stash a switch takes with `git stash push --include-untracked` keeps them
for a handful of files or fewer, and past that they stay in the tree), ignored files, and changes
inside a submodule (the commit it stands at is saved).

The folder is made with a `mkdir` that fails when it exists, so a second run with the same stamp
can never overwrite the first backup.

Exit codes:

    0  every file written; the path is the last line of stdout
    1  a step failed (git missing, not a repository, a git command, the folder already exists, a
       write): the step is named on stderr and nothing is printed on stdout. A half-written
       folder is left in place and stderr says it is INCOMPLETE
    2  usage error (argparse)

--stamp STAMP  name the folder with STAMP instead of the current UTC time (`YYYYMMDDTHHMMSSZ`).
               It exists so a test can run the script twice inside one second.

Forces UTF-8 output so a path with non-ASCII characters prints on a legacy console codepage.
"""

import argparse
import contextlib
import errno
import ntpath
import os
import posixpath
import re
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

BACKUP_FOLDER = "pre-switch-backups"

# `git diff` as `git apply` can read it again: a diff tool, a text conversion, colour, other path
# prefixes, paths relative to the current folder or fewer context lines, each a setting that people
# have for reading diffs, print a patch that restores nothing or not all of it.
_PATCH = (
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

# (file name, the git arguments whose output it holds), in the order the files are written.
SNAPSHOTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("unstaged-tracked.patch", _PATCH),
    ("staged-tracked.patch", (*_PATCH, "--cached")),
    ("untracked-inventory.txt", _UNTRACKED),
    ("stash-list.txt", ("stash", "list")),
    ("head-at-backup.txt", ("rev-parse", "HEAD")),
    ("branch-at-backup.txt", ("rev-parse", "--abbrev-ref", "HEAD")),
    ("tracked-against-head.patch", (*_PATCH, "HEAD")),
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
    in the same shell obeys it too, and the backup must be of the repository that checkout moves.
    `GIT_DIFF_OPTS` is left out: it wins over the `-U3` of the patches."""
    env = {name: value for name, value in os.environ.items() if name != "GIT_DIFF_OPTS"}
    try:
        done = subprocess.run(
            [find_program("git"), *args], capture_output=True, check=False, env=env
        )
    except OSError as error:
        raise RuntimeError(f"could not run git: {error}") from error
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"`git {' '.join(args)}` exited {done.returncode}: {said}")
    return done.stdout


def take_backup(target_branch: str, stamp: str) -> Path:
    """Write the snapshot folder and return it; raise `RuntimeError` at the first failed step."""
    git_dir = Path(_git("rev-parse", "--absolute-git-dir").decode("utf-8").strip())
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
        *("-c", "diff.relative=false", "diff", "--name-only", "--diff-filter=U", "-z")
    )
    names = listed.decode("utf-8", errors="replace").split("\0")
    return sorted({name for name in names if name})


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument(
        "target_branch", help="the branch being switched TO; it names the folder"
    )
    parser.add_argument(
        "--stamp", help="folder stamp instead of the UTC time (YYYYMMDDTHHMMSSZ)"
    )
    args = parser.parse_args(argv)
    stamp = args.stamp or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    try:
        folder = take_backup(args.target_branch, stamp)
        unmerged = unmerged_files()
    except RuntimeError as error:
        print(f"pre_switch_backup: {error}", file=sys.stderr)
        return 1
    print(
        "Saved: the unstaged and staged tracked changes (as binary-safe patches), the names of"
    )
    print("untracked files, the stash list, HEAD and the branch.")
    print(
        "NOT saved: the CONTENTS of untracked files (the stash taken with "
        "`git stash push --include-untracked` keeps them for a handful of files or fewer; "
        "past that they stay in the tree), ignored files, and changes inside a submodule."
    )
    if unmerged:
        print(
            f"UNMERGED: {len(unmerged)} file(s): {', '.join(unmerged)}. The first two patches may "
            "lack them, and `git apply` does not say so. To restore them, `git apply` "
            "tracked-against-head.patch alone, on the commit in head-at-backup.txt (after "
            "`git merge --abort` you are on it)."
        )
    print(folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
