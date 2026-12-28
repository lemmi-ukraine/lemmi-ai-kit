"""Compare Python executable tokens against a git revision.

Run from the consumer root with a revision and root-relative file paths. Comments
and actual docstrings are omitted; missing files, parse failures and token changes
return nonzero. This does not establish runtime equivalence of docstring metadata.
The comparison reads Python only: a file whose suffix is not `.py` is printed
`NOT CHECKED <file>: not Python` and the run exits 2, because no comparison of it ran.
"""

from __future__ import annotations

import ast
import errno
import io
import ntpath
import os
import posixpath
import stat
import subprocess
import sys
import tokenize
import warnings
from pathlib import Path, PurePath

if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8")

PYTHON_SUFFIX = ".py"
# Set in a hook: with one of them, git reads the same repository or index whatever folder it runs in.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def code_tokens(src: str) -> list[tuple[str, str]]:
    """Executable tokens only: comments, docstrings and their statement NEWLINE removed.

    Docstrings are dropped WITH their terminating NEWLINE so that deleting one
    outright still compares identical -- otherwise every removed docstring reads
    as a code change and the check is useless for the job it exists to do.
    """
    out: list[tuple[str, str]] = []
    docstrings = []
    for node in ast.walk(ast.parse(src)):
        if (
            isinstance(
                node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            )
            and node.body
            and isinstance(node.body[0], ast.Expr)
        ):
            value = node.body[0].value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                docstrings.append(
                    (
                        (value.lineno, value.col_offset),
                        (value.end_lineno, value.end_col_offset),
                    )
                )
    drop_newline = False
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type in (tokenize.COMMENT, tokenize.NL, tokenize.ENCODING):
            continue
        if drop_newline and t.type == tokenize.NEWLINE:
            drop_newline = False
            continue
        if t.type == tokenize.STRING and any(
            start <= t.start and t.end <= end for start, end in docstrings
        ):
            drop_newline = True
            continue
        drop_newline = False
        out.append((tokenize.tok_name[t.type], t.string))
    return out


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


def unused_git_dir() -> str:
    """What an answer adds when a `GIT_DIR` was left out: it may name the project's own git folder,
    which cannot be told from a hook of another repository."""
    return "; GIT_DIR is set and is not used" if "GIT_DIR" in os.environ else ""


def another_git_dir(root: Path) -> bool:
    """Whether a yes for `root` may be another project's: `GIT_DIR`, which was left out, names another
    git folder than the repository around `root`, and may name the project's own. No in a hook of
    that repository, where both are one folder, and no for a `root` at the top of one."""
    given = os.environ.get("GIT_DIR")
    if given is None:
        return False
    kept = {k: v for k, v in os.environ.items() if k not in PINNED}
    question = ("rev-parse", "--show-prefix", "--absolute-git-dir", "--show-toplevel")

    def answer(folder: str | Path | None, env: dict[str, str]) -> list[str]:
        return subprocess.run(
            [find_program("git"), *question],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
        ).stdout.split("\n")

    try:
        own = answer(root, kept)
        if own[0] == "":
            return False
        theirs = {**kept, "GIT_DIR": given}
        # A relative `GIT_DIR` counts from the folder this process runs in. Git also hands a hook
        # one that counts from the top of the work tree, which names nothing once the hook has
        # gone into a subfolder: then it is asked from that top.
        named = answer(None, theirs)
        if len(named) == 1 and not os.path.isabs(given):
            named = answer(own[2], theirs)
        return not os.path.samefile(own[1], named[1])
    except (OSError, IndexError):
        return True  # `GIT_DIR` names no git folder


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: verify_no_code_change.py <ref> <file>...", file=sys.stderr)
        return 2
    ref, files = argv[0], argv[1:]
    bad = ok = missing = unchecked = 0
    for f in files:
        if PurePath(f).suffix.casefold() != PYTHON_SUFFIX:
            # Neither unchanged nor changed: nothing here compares another language's code.
            print(f"NOT CHECKED {f}: not Python")
            unchecked += 1
            continue
        r = subprocess.run(
            [find_program("git"), "show", f"{ref}:{f}"],
            env={k: v for k, v in os.environ.items() if k not in PINNED},
            capture_output=True,
            text=True,
            encoding="utf-8-sig",  # a byte-order mark at the start is no code
        )
        if r.returncode != 0:
            print(f"MISSING-AT-REF {f}{unused_git_dir()}")
            missing += 1
            continue
        try:
            # Opening a named pipe would wait for a writer; for a missing file `stat` raises.
            if not stat.S_ISREG(os.stat(f).st_mode):
                raise OSError(errno.EINVAL, "not a regular file")
            # A warning of the parser or the tokenizer about the project's code names no file
            # (`<unknown>:2:`), so none is shown; code that either rejects still raises.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                a = code_tokens(r.stdout)
                b = code_tokens(Path(f).read_text(encoding="utf-8-sig"))
        except (OSError, SyntaxError, tokenize.TokenError, UnicodeDecodeError) as e:
            print(f"PARSE-ERROR    {f}: {e}")
            bad += 1
            continue
        if a == b:
            ok += 1
            continue
        bad += 1
        print(f"CODE-CHANGED   {f}")
        for i, (x, y) in enumerate(zip(a, b, strict=False)):
            if x != y:
                print(f"    first divergence at token {i}: {ref}={x!r}  worktree={y!r}")
                break
        else:
            print(f"    length differs: {ref}={len(a)} worktree={len(b)}")

    summary = f"\nidentical={ok}  changed={bad}  missing={missing}"
    if unchecked:
        summary += f"  not_checked={unchecked}"
    if another_git_dir(Path.cwd()):
        summary += unused_git_dir()
    print(summary)
    if unchecked:
        return 2
    return 1 if bad or missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
