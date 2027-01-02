#!/usr/bin/env python3
"""Note which files a check ran on and how it ended, for the lines `Checks: ...` of a close.

WHY THIS EXISTS
---------------
"All tests pass" was typed from memory. A test run that another session's edit spoiled, a lint from
before the last change and a check that nobody started all read the same in a report. This script
starts no check: the session runs each one itself. It calls the script before the check, which notes
what the project's files hold, and behind it, which notes how the check ended, its last line and what
changed meanwhile. `close_state.py --finished` compares the notes with the files as they are then.

The session that reports writes the notes itself: they help against forgetting, not against deceit.

USAGE
-----
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/gate_run.py" start --slug <task slug> --output <file> --check "<the command>"
    set -o pipefail; (<the command>) > <file> 2>&1
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/gate_run.py" end --slug <task slug> --output <file> --exit $?

Both calls run in the repository that the check reads. `--output` is the file that the check writes to,
and ties an `end` to its `start`. Nothing stands behind the check, no `| tail` and no `|| true`: `$?` would
be the exit code of that program, and a failed check would be noted as passed. Two things help where
it happens: `set -o pipefail`, and a 0 over a last line that counts failures is said and no pass. The
parentheses keep the shell in its folder. `end` prints the last line of a check that passed. The page `references/recording-checks.md` says when to record a check, and
what the lines of the close mean.

A record is one file, `.ai/tmp/checks/<slug>/<time>-<n>.json`, in the project where the reader's report of
the task would lie (`close_state.checks_place`); a `.gitignore` beside it keeps git from listing it. It
holds the command without the variables set before it, which can hold a secret, and no path of this
machine but one in the command or in that last line; a command that ran below the repository's top has
`cd <folder> && ` in front. `.ai/`, `.specs/` and `tasks/*.md` are left out of what it notes, because a session writes its
lessons, logs and task files after its checks.

EXIT CODES
    start   0  the record was written
            2  it was not; stderr says why
    end     the check's own exit code; where nothing could be recorded stderr says why, and a 0 is 2
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import sys
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

import review_weight

VERSION = 1
GONE = "gone"  # in place of an id: the commit holds the file and the disk does not
UNREAD = "unread"  # a link or another repository: nothing looks into it, so it never counts as changed
MOST = 5_000  # changed files that are noted; more of them means that something built is not ignored
SLACK = 2  # seconds: what a disk that keeps whole or even seconds can take off a file's time
TAIL = 65_536  # bytes read from the end of an output
SHOWN = 100  # characters of its last line
LONGEST = 500  # characters of a command, and of a line of AGENTS.md
SILENT = "it printed nothing"

# --- what the files hold --------------------------------------------------------------------------

# The last commit, and each file that differs from it, new ones too, with the id that git gives to what it
# holds: so a commit of the same files, or the same files in another worktree, are no change.
State = tuple[str, dict[str, str]]


def left_out(path: str) -> bool:
    """What a session writes after its checks: lessons, logs, specs, task files. No check goes stale by
    them. Code in a folder `tasks/` counts."""
    return path.startswith((".ai/", ".specs/")) or (
        path.startswith("tasks/") and path.endswith(".md")
    )


def state_now(top: Path) -> State:
    commit = review_weight.commit_of(top, "HEAD")
    paths = sorted(
        {path for path in review_weight.status_paths(top) if not left_out(path)}
    )
    if len(paths) > MOST:
        raise review_weight.Unmeasured(
            f"{len(paths)} changed or new files: keep what is built out of git (.gitignore) first"
        )
    files = {path: UNREAD if os.path.lexists(top / path) else GONE for path in paths}
    plain = [
        path
        for path in paths
        if os.path.isfile(top / path) and not os.path.islink(top / path)
    ]
    for at in range(0, len(plain), 100):  # a command line has a longest length
        part = plain[at : at + 100]
        ids = review_weight.text(review_weight.git(top, "hash-object", "--", *part))
        files.update(zip(part, ids.split(), strict=True))
    return commit, files


def changed_between(top: Path, then: State, now: State) -> list[str]:
    """The files that hold something else in one state than in the other, whatever was committed in
    between."""
    moved: dict[str, tuple[str, str]] = {}
    if then[0] != now[0]:
        listed = review_weight.git(
            top, "diff-tree", "-r", "-z", "--no-renames", then[0], now[0]
        )
        fields = review_weight.text(listed).split("\0")
        for row, path in zip(fields[::2], fields[1::2], strict=False):
            old, new = (
                GONE if set(each) == {"0"} else each for each in row.split(" ")[2:4]
            )
            moved[path] = (old, new)
    found: list[str] = []
    for path in {*moved, *then[1], *now[1]}:
        old, new = moved.get(path, ("", ""))
        held = {then[1].get(path, old), now[1].get(path, new)}
        if len(held) > 1 and UNREAD not in held and not left_out(path):
            found.append(path)
    return sorted(found)


# --- the records ----------------------------------------------------------------------------------


class Record(NamedTuple):
    """One run of a check, as its file holds it."""

    check: str  # the command (`one_command`)
    run: str  # what ties the end to the start (`run_id`)
    repository: str  # its name: services of one team project share a folder of records
    commit: str
    files: dict[str, str]
    started: float
    ended: float | None = None
    exit: int | None = None
    said: str = ""  # of a pass, the last line of its output
    during: Sequence[str] = ()  # the files that changed while it ran


def read_records(folder: Path) -> tuple[dict[Path, Record], int]:
    """The records in a task's folder, and how many files there are none that this version reads."""
    found: dict[Path, Record] = {}
    unread = 0
    for path in folder.glob("*.json"):
        try:
            held = json.loads(path.read_text(encoding="utf-8"))
            if held.pop("version") != VERSION:
                raise ValueError
            found[path] = Record(**held)
        except (OSError, ValueError, TypeError, LookupError, AttributeError):
            unread += 1
    return found, unread


def write(path: Path, record: Record, mode: str) -> None:
    with path.open(mode, encoding="utf-8", newline="\n") as stream:
        json.dump({"version": VERSION, **record._asdict()}, stream, indent=1)


# A variable set before a command, also behind `cd api &&`, by `export` or as PowerShell sets it.
SET_BEFORE = re.compile(
    r"""(^|&&|\|\||[;|(])\s*(?:(?:env|export|set|sudo|time)\s+(?:-\S+\s+(?:\w+\s+)?)*)*"""
    r"""(?:(?:\$env[:]\w+\s*=\s*|\w+=)(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s"'\\;&|)])*(?:\s+|(?=[;&|)])))+"""
    r"""(?:(?:;|&&)\s*)?""",
    re.I,
)


def one_command(text: str) -> str:
    """A command on one line, without the variables set before it or before a part of it, which can
    hold a secret."""
    line = SET_BEFORE.sub(
        lambda found: f"{found[1]} " if found[1] else "", " ".join(text.split())
    )
    return " ".join(line.split()).replace("( ", "(")[:LONGEST]


def run_id(output: str) -> str:
    """The file that a check writes to, as a digest: a record holds no path of this machine."""
    whole = os.path.normcase(os.path.realpath(output))
    return hashlib.sha256(os.fsencode(whole)).hexdigest()[:16]


def repository_name(top: Path) -> str:
    return (review_weight.main_worktree(top) or top).name


# What the last line of a failed run says in pytest, unittest, ruff, mypy, pyright, dotnet, go and gradle.
# Behind an exit code of 0 it means that the code was another program's: `| tail`, `| tee`, `|| true`.
TELLS = re.compile(
    r"(?<![\w.])[1-9]\d* (?:failed|failures?|errors?)\b(?! \(\d+ fixed)"
    r"|(?<!expected )\b(?i:failed|failures?|errors)\s*[:=]\s*[1-9]|^FAIL|\bFAILED\b"
    r"|^make\b.* Error [1-9]|^(?:npm )?(?:error|ERR!) "
)
DOUBTFUL = "ended with 0, but its last line counts failures"


def last_line(output: Path) -> str:
    """The last line of an output that says something, without colours and rules."""
    with output.open("rb") as stream:
        # what `>` of Windows PowerShell 5.1 writes
        wide = stream.read(2) == b"\xff\xfe"
        size = stream.seek(0, os.SEEK_END)
        stream.seek(max(size - TAIL, 0))
        raw = stream.read()
    said = raw.decode("utf-16-le" if wide else "utf-8", errors="replace")
    said = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", said)
    said = re.sub(r"[\x80-\x84\x86-\x9f\u202a-\u202e\u2066-\u2069]", "", said)
    lines = [line.strip("\ufeff \t=-_") for line in said.splitlines()]
    return next((line[:SHOWN] for line in reversed(lines) if line), "")


# --- the two commands -----------------------------------------------------------------------------


def start(top: Path, below: str, folder: Path, args: argparse.Namespace) -> str:
    now = time.time()
    check = one_command(" ".join(args.check))
    if below:  # the same command in another folder is another check
        check = f"cd {below.rstrip('/')} && {check}"
    record = Record(
        check,
        run_id(args.output),
        repository_name(top),
        *state_now(top),
        now,
    )
    folder.mkdir(parents=True, exist_ok=True)
    # Git lists no record, also in a project that does not ignore `.ai/tmp/`.
    (folder.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    write(folder / f"{stamp}-{os.getpid()}.json", record, "x")
    return f"started: {record.check}"


def end(top: Path, folder: Path, args: argparse.Namespace) -> str:
    output = Path(args.output)
    ours = (run_id(args.output), repository_name(top), None)
    still = [
        (record.started, path, record)
        for path, record in read_records(folder)[0].items()
        if (record.run, record.repository, record.ended) == ours
    ]
    if not still:
        raise review_weight.Unmeasured(
            f"no start with --output {args.output} in this repository: run start here, then the check again"
        )
    started, path, record = max(still)
    if len({each.check for _, _, each in still}) > 1:  # whose result is it?
        raise review_weight.Unmeasured(
            f"{args.output} is the file of {len(still)} checks that have no result: run this one again "
            "with a file of its own"
        )
    if not output.is_file():
        raise review_weight.Unmeasured(f"no output at {args.output}")
    if output.stat().st_mtime + SLACK < started:
        raise review_weight.Unmeasured(
            f"{args.output} is older than the start: another run wrote it"
        )
    record = record._replace(
        ended=time.time(),
        exit=args.exit,
        said="" if args.exit else last_line(output),
        during=changed_between(top, (record.commit, record.files), state_now(top)),
    )
    write(path, record, "w")
    if args.exit:
        return f"FAILED, exit {args.exit}: {record.check}"
    if TELLS.search(record.said):
        return (
            f"{DOUBTFUL}: {record.check} ({record.said}): run it with nothing behind it"
        )
    return f"passed: {record.check} ({record.said or SILENT})"


# --- the checks that AGENTS.md marks --------------------------------------------------------------

KIND = (
    r"(?:\w*lint(?:er|ing|s)?|type[ -]?check(?:er|ing|s)?|format(?:ting)?[ -]check"
    r"|check(?: code)? (?:types|format(?:ting)?)|test[ -]suite|tests|CI[ -]gates?)"
)
# `test` is a kind at a comment's end ("# unit test") and none in "the test data".
SAYS_KIND = re.compile(rf"(?<![\w-])(?:{KIND}(?![\w-])|test\W*$)", re.I)
# What only serves a check: "needed for the integration tests", "fix lint errors".
SERVES = re.compile(
    rf"\b(?:for|before|after|by)\s+(?:[\w-]+\s+){{0,2}}?(?:{KIND}|test)\b"
    r"|\b(?:for|before|after|by|that|fix)\s+(?:the\s+)?[\w-]+",
    re.I,
)
# `Test command: uv run pytest`, and "- **Format check:** `dotnet format --verify-no-changes`"
LABEL = re.compile(
    r"(?:[-*+]\s+|\d+[.)]\s+)?(?:\*\*|__)?([A-Za-z][\w -]{0,30}?)(?:\*\*|__)?:(?:\*\*|__)?\s+(\S.*)"
)
KIND_LABEL = re.compile(rf"(?:\w+ )?(?:{KIND}|test)(?: command)?", re.I)
TICKED = re.compile(r"`+([^`]+)`+")
# The template's line above its example commands, which goes when a project writes its own.
EXAMPLE = "TODO(project): replace with this project's real commands"


class Marked(NamedTuple):
    source: str  # the file, "" for none that holds a command in a section Commands
    commands: dict[str, bool]  # each command there, and whether it is marked as a check
    example: bool  # the section still holds the template's line


def says_kind(comment: str) -> bool:
    return SAYS_KIND.search(SERVES.sub("", comment)) is not None


def marked(root: Path) -> Marked:
    """The commands of AGENTS.md's section Commands, else of CLAUDE.md's. A check is marked in a code
    block by a comment behind it or above it, elsewhere by a label before it."""
    for name in ("AGENTS.md", "CLAUDE.md"):
        try:
            text = (root / name).read_text(encoding="utf-8", errors="replace")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            raise review_weight.Unmeasured(
                f"{name} cannot be read ({exc.strerror})"
            ) from exc
        found = marks_in(text.replace("\\\n", " ").splitlines())
        if found[0]:
            return Marked(name, *found)
    return Marked("", {}, False)


def marks_in(lines: Iterable[str]) -> tuple[dict[str, bool], bool]:
    """The section Commands of one file, as the last two fields of `Marked`."""
    found: dict[str, bool] = {}
    example = False
    level, fence = 0, ""
    above = comment = False  # the comment above says a kind; the last line was one
    for line in lines:
        said = line.strip()[:LONGEST]
        sign = review_weight.FENCE.match(line)
        heading = None if fence else re.match(r"(#{1,6})\s+(Commands\b)?", line)
        if sign and (not fence or sign[1].startswith(fence)):
            fence, above = "" if fence else sign[1], False
        elif heading:
            if level and len(heading[1]) <= level:
                break
            level = level or (len(heading[1]) if heading[2] else 0)
        elif not level:
            continue
        elif fence and said.startswith("#"):
            above = says_kind(said) or (above and comment)
            comment = True
            continue
        elif fence and not said:
            above = False
        elif EXAMPLE in said:
            example = True
        else:
            command, is_check = "", above
            label = LABEL.fullmatch(said)
            kind = label is not None and KIND_LABEL.fullmatch(label[1]) is not None
            if label and (not fence or (kind and label[1].lower().endswith("command"))):
                ticked = TICKED.match(label[2])
                command = ticked[1] if ticked else label[2] if kind else ""
                is_check = kind
            elif fence:
                command, _, behind = said.partition(" #")
                is_check = above or says_kind(behind)
            if command := one_command(command):
                found[command] = found.get(command, False) or is_check
        comment = False
    return found, example


# What starts the program behind it: `python manage.py test`, `bash scripts/test.sh`, `uv run tools/a.py`.
STARTS = re.compile(
    r"(?:python|py|node|ruby|perl|php|bash|sh|zsh|pwsh|powershell|deno|bun|tsx|uv|npx|run|exec)"
    r"[\d.]*(?:\.exe)?",
    re.I,
)
SHELL_FILE = re.compile(r".*\.(?:sh|bash|ps1|cmd|bat)", re.I)


class Part(NamedTuple):
    """One of the commands that `&&` or `;` joins."""

    folder: str  # where a `cd` before it went
    name: tuple[str, ...]  # its words before the first path
    words: list[str]  # no option and no number, the program without its folder


def parts_of(command: str) -> list[Part]:
    """A command by its parts. What a person or the shell fills in, `<path>` or `$(...)`, is one word, a
    `*`. A program that an interpreter starts belongs to the name, as does a shell script: alone, `bash` and
    `python` would be the name of every script."""
    folder = ""
    parts: list[Part] = []
    line = re.sub(r"\$\([^)]*\)|<[^>]*>", "*", command)
    for each in re.split(r"&&|\|\||[;()]", line):
        words = [word.strip("\"'").removeprefix("./") for word in each.split()]
        words = [
            word for word in words if word and not re.fullmatch(r"-.*|\d[\d.]*", word)
        ]
        if words[:1] == ["cd"]:
            there = posixpath.join(folder, words[-1].replace("\\", "/"))
            folder = posixpath.normpath(there).strip(".")
        elif words:
            words[0] = re.split(r"[\\/]", words[0])[-1]
            ends = (
                n
                for n, word in enumerate(words)
                if n
                and re.search(r"[\\/.*]", word)
                and not SHELL_FILE.fullmatch(word)
                and not (
                    STARTS.fullmatch(words[n - 1]) and word.rstrip("/")[-1:] not in "*."
                )
            )
            parts.append(Part(folder, tuple(words[: next(ends, len(words))]), words))
    return parts


def name_of(command: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """What tells a check from the others: the folder and the name of each of its parts."""
    return tuple((part.folder, part.name) for part in parts_of(command))


def holds(words: Iterable[str], name: tuple[str, ...]) -> bool:
    left = iter(words)
    return all(
        any(word == each or each.startswith(f"{word.rstrip('/')}/") for each in left)
        for word in name
    )


def belongs(ran: str, check: str) -> bool:
    """Whether a command that ran is this check, whatever files it was given: each part of the check
    has a part that ran in the same folder, and the words of its name stand there, in their order."""
    done = parts_of(ran)
    return all(
        any(
            each.folder == part.folder and holds(each.words, part.name) for each in done
        )
        for part in parts_of(check)
    )


# --- the lines of the close -----------------------------------------------------------------------


def marks_line(found: Marked, ran: Iterable[str]) -> str:
    """The last of the lines: which marked checks have no record."""
    source = found.source or "AGENTS.md"
    checks = [command for command, is_check in found.commands.items() if is_check]
    if found.example:
        return (
            f"{source} still holds the kit's example commands (the line `TODO(project)`), so none counts "
            "as a check: write the project's own there, then take that line out"
        )
    if not found.commands:
        return (
            f"{source} holds no command below a heading `## Commands`, the only place that is read: put the "
            "project's checks there, with `# lint`, `# type check` or `# tests` above each"
        )
    if not checks:
        return (
            f"{source} marks no command as a check ({len(found.commands)} read): write `# lint`, "
            "`# type check` or `# tests` above each that is one"
        )
    ran = list(ran)
    missing: dict[object, str] = {}
    other: list[str] = []  # a run in other words than the check's: the line names it
    for check in checks:
        taken = next((each for each in ran if belongs(each, check)), None)
        if taken is None:
            missing.setdefault(name_of(check), check)
        elif check not in ran:
            other.append(f"{taken} for {check}")
    plain = [command for command, is_check in found.commands.items() if not is_check]
    more = f" and {len(plain) - 6} more" if len(plain) > 6 else ""
    unmarked = f"; not marked: {', '.join(plain[:6])}{more}" if plain else ""
    of = (
        f"{len(checks)} of its {len(found.commands)} commands{unmarked}; "
        "the records are the session's own"
    )
    form = f", in another form: {', '.join(other)}" if other else ""
    if missing:
        return f"no record of {', '.join(missing.values())}{form} ({source} marks {of})"
    return f"every check that {source} marks stands above{form} ({of})"


def and_more(paths: Sequence[str]) -> str:
    return paths[0] + (f" and {len(paths) - 1} more" if len(paths) > 1 else "")


def lines_of(
    top: Path, folder: Path, changed: Sequence[str], of_the_task: Callable[[str], bool]
) -> tuple[list[str], bool]:
    """What the close says of the checks in the repository `top`, whose records lie in `folder`, and
    whether a recorded one failed on the files as they are or has no result. `changed` are the files
    that the task changed."""
    records, unread = read_records(folder)
    ours = repository_name(top) if records else ""
    runs: dict[str, list[Record]] = {}  # by command, the one that ran last at the end
    for record in sorted(records.values(), key=lambda each: each.started):
        if record.repository == ours:
            runs[record.check] = [*runs.pop(record.check, []), record]
    now: State = state_now(top) if runs else ("", {})
    lines: list[str] = []
    ran: list[str] = []
    old: dict[str, str] = {}
    holding: set[object] = set()
    bad = False
    for check, (*before, record) in runs.items():
        when = time.strftime(
            "%Y-%m-%d %H:%M", time.localtime(record.ended or record.started)
        )
        if record.exit is None:
            bad = True
            ran.append(check)
            lines.append(f"no result: {check} (started {when})")
            continue
        then = (record.commit, record.files)
        try:
            since = {*changed_between(top, then, now), *record.during}
        except review_weight.Unmeasured:  # its commit is gone
            unread += 1
            continue
        ran.append(check)
        own = sorted(filter(of_the_task, since))
        others = len(since) - len(own)
        beside = (
            f"; since its start {others} file(s) outside the task changed"
            if others
            else ""
        )
        if not record.exit and TELLS.search(record.said):
            bad = bad or not own
            lines.append(f"{DOUBTFUL}: {check} ({record.said}; {when}){beside}")
        elif record.exit:
            bad = bad or not own
            after = f", before {and_more(own)} changed" if own else ""
            lines.append(f"FAILED{after}: {check} (exit {record.exit}, {when}){beside}")
        elif own:
            old[check] = f"passed before {and_more(own)} changed: {check}"
        else:
            holding.add(name_of(check))
            red = any(
                each.exit and not each.during and (each.commit, each.files) == then
                for each in before
            )
            again = "; before that it failed on the same files" if red else ""
            lines.append(
                f"passed: {check} ({record.said or SILENT}; {when}){again}{beside}"
            )
    hidden = {check for check in old if name_of(check) in holding}
    lines += [line for check, line in old.items() if check not in hidden]
    if unread:
        lines.append(f"{unread} record(s) of this task cannot be read")
    if not all(map(left_out, changed)):
        try:
            shown = [check for check in ran if check not in hidden]
            lines.append(marks_line(marked(top), shown))
        except review_weight.Unmeasured as exc:
            lines.append(str(exc))
    return lines, bad


def main() -> int:
    import close_state  # the neighbour in this folder, which Python searches first

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "end"):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument(
            "--slug",
            required=True,
            action=close_state.Once,
            help="the task's slug, as the closing command gets it",
        )
        sub.add_argument(
            "--output",
            required=True,
            action=close_state.Once,
            help="the file that the check writes to",
        )
        if name == "start":
            sub.add_argument(
                "--check",
                required=True,
                nargs="+",  # a shell can cut a command with quotes in it into several words
                action=close_state.Once,
                help="the command, as you run it",
            )
        else:
            sub.add_argument(
                "--exit",
                required=True,
                type=int,
                action=close_state.Once,
                help="the check's own exit code",
            )
    args = parser.parse_args()
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):  # `python -E` ignores PYTHONUTF8
        reconfigure(encoding="utf-8", errors="replace")
    code = getattr(args, "exit", 0)
    try:
        asked = ("rev-parse", "--show-toplevel", "--show-prefix")
        here = review_weight.text(review_weight.git(Path.cwd(), *asked)).splitlines()
        top = Path(here[0])
        folder = close_state.checks_place(top, args.slug)
        if args.command == "start":
            said = start(top, here[1], folder, args)
        else:
            said = end(top, folder, args)
    except (review_weight.Unmeasured, close_state.Unmeasured, OSError) as exc:
        print(f"gate_run: could not record the {args.command}: {exc}", file=sys.stderr)
        return code or 2  # the check's own failure is never hidden by ours
    print(f"gate_run: {close_state.one_line(said)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
