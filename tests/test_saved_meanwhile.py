"""What somebody saves while a command of the kit is at work stays as it was saved.

An editor stands open while a command runs. Each command here reads a person's file, or finds that there
is none, makes the new text, and puts it in the file's place. What was saved in between would be gone
without a word, so the command stops instead: exit 2, and the advice to run it again.

The file is changed at an exact moment of the real command, with no pause, no thread and no stand-in:
Python announces each file before it opens it (an audit event), and the change is made there. A case names
its moments. `OWN` is the last one that can be told: the new text gets its file, and the swap comes next.

With `every`, a save is made at each file that the run opens, from its first look at the person's file on:
what the write compares has to be older than all that the run goes by, whatever the order of its reads. At
the first of these moments the run still reads what was saved, and goes by it. That keeps it as well.
"""

from __future__ import annotations

import fnmatch
import io
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, cast

import pytest
from test_spec_check import copy_three_service, spec_of

from lemmi_ai_kit.cli import main

SAVED = "a line saved meanwhile"
ADVICE = "run the command again"
SUFFIX = ".lemmi-tmp"
# A case's own file while it is new: `.<name>.<process id>` and the suffix.
OWN = f".{{name}}.*{SUFFIX}"
# The one file of the service that the search for the team map does not open: it is read long after the
# rows of the table, and long before the write.
SERVICE_READ = "package.json"


def _a_line_more(text: str) -> str:
    return f"{text}\n{SAVED}\n"


def _a_cell_filled(text: str) -> str:
    return text.replace("| api | - |", f"| api | {SAVED} |")


def _an_owner_taken_out(text: str) -> str:
    return text.replace("| api | team-a |", "| api | - |")


def _a_line_in_the_block(text: str) -> str:
    """A write puts the kit's own lines there. The look for a line of somebody else's comes earlier."""
    return text.replace("<!-- lemmi-ai-kit:end", f"{SAVED}\n<!-- lemmi-ai-kit:end")


def _the_title_last(text: str) -> str:
    """As many lines as before, and each block one line higher."""
    title, rest = text.split("\n", 1)
    return f"{rest}{title}, {SAVED}\n"


def _a_reason(text: str) -> str:
    return text.replace('"count": 1}', f'"count": 1, "reason": "{SAVED}"}}')


@dataclass(frozen=True)
class Case:
    """One command that rewrites `target`, in a folder that `made` prepares and whose path stands for
    `{root}` in the command. `edit` gives the text that somebody saves. Each of `moments` is a pattern for
    the name of a file, and stands for the first such file that the run opens, the last moment first.
    `line` begins the line that says why the run stopped, in the words of the command's other stops.
    `second_name` is a hard link to the target, so that a write goes into the file itself."""

    made: Callable[[Path], None]
    target: str
    command: tuple[str, ...]
    edit: Callable[[str], str] = _a_line_more
    moments: tuple[str, ...] = (OWN,)
    line: str = ""
    every: bool = False
    deleted: bool = True
    second_name: str = ""


@dataclass(frozen=True)
class Ended:
    """How a run ended whose file was changed, `saved` or `deleted`, when it opened the file `opened`."""

    change: str
    opened: str
    code: int
    kept: str  # "as it was left", "in the new text" or "lost"
    advised: (
        bool  # the advice stands on one line, as the case says it, with the file's name
    )
    beside: list[str]  # the temporary files that are still there
    again: (
        int | None
    )  # the exit code of the next run, after a save at the last moment alone
    others: list[str]  # the files beside it that this run changed
    unsaid: list[str]  # those among them that it replaced and that no line names


# --- what the runs start from -------------------------------------------------------------------


def _git(folder: Path, *args: str) -> None:
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    subprocess.run(
        ["git", *identity, "-c", "commit.gpgsign=false", *args],
        cwd=folder,
        check=True,
        capture_output=True,
        timeout=60,
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _task(title: str) -> str:
    return f"---\nstatus: ready\nservices: [api]\n---\n\n# {title}\n"


def _nothing(root: Path) -> None:
    """An empty folder."""


def _project(root: Path) -> None:
    """A project with rules of its own, and a template that `--reseed` writes before those rules."""
    assert main(["scaffold", str(root)]) == 0
    _write(root / "AGENTS.md", "# My own rules\n")
    _write(root / ".ai/templates/design.md", "# My own design\n")


def _half_merged(root: Path) -> None:
    """A kit's copy beside an edited template, in which somebody has worked."""
    _project(root)
    _write(root / ".ai/templates/design.md.kit-new", "half merged\n")


def _team(root: Path) -> None:
    """A workspace folder with one service, `api`, and the team project `specs` beside it, whose page of
    tasks is one task behind."""
    for folder in (root / "api", root / "specs"):
        folder.mkdir()
        _git(folder, "init", "-q")
    _write(root / "api/AGENTS.md", "# api\n")
    _write(root / "api/package.json", '{"name": "api"}\n')
    _write(root / "specs/AGENTS.md", "# Team rules\n")
    index = ["service-index", "--workspace", str(root), "--write"]
    assert main([*index, "--tracked-location", str(root / "specs")]) == 0
    _write(root / "specs/tasks/FEATURE-one-thing.md", _task("One"))
    _git(root / "specs", "add", "-A")
    _git(root / "specs", "commit", "-q", "-m", "the team")
    page = ["board", "--page", "--project", str(root / "specs"), "--write"]
    assert main(page) == 0
    _write(root / "specs/tasks/FEATURE-one-more.md", _task("Two"))


def _owned(root: Path) -> None:
    """The team, whose map names the owner of its service."""
    _team(root)
    team_map = root / _MAP
    text = team_map.read_text(encoding="utf-8")
    _write(team_map, text.replace("| api | - |", "| api | team-a |"))


def _in_the_rules(root: Path) -> None:
    """The same team as an earlier release left it: the table stands in the rules."""
    _owned(root)
    assert main([word.replace("{root}", str(root)) for word in _WAY_BACK]) == 0


def _rules_by_hand(root: Path) -> None:
    """The team, whose workspace folder has rules without the kit's block."""
    _team(root)
    _write(root / "CLAUDE.md", "# By hand\n")


def _accepted(root: Path) -> None:
    """Services with a finding, a row whose service is gone, and the file that accepts it."""
    team_map = copy_three_service(root) / ".ai/team-map.md"
    text = team_map.read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| payments |"))
    gone = row.replace("| payments |", "| ledger |")
    _write(team_map, text.replace(row, f"{row}\n{gone}"))
    assert (
        main(["spec-check", "--workspace", str(root / "ws"), "--write-baseline"]) == 0
    )


_BRIEF = (spec_of(Path("{root}/ws")) / "briefs/S2-orders.md").as_posix()
_INDEX = ("service-index", "--workspace", "{root}", "--write")
_WAY_BACK = (*_INDEX, "--in-agents-md")
_MAP = "specs/.ai/team-map.md"
_NOT_MEASURED = "could not measure: "
CASES = {
    "scaffold, a file that was not there": Case(
        _nothing, "AGENTS.md", ("scaffold", "{root}"), line="error: ", deleted=False
    ),
    # The second moment: a first look has named what the run replaces, and the run has begun with the
    # template. It comes to the rules later.
    "scaffold --reseed": Case(
        _project,
        "AGENTS.md",
        ("scaffold", "{root}", "--reseed", "--diff"),
        moments=(OWN, f".design.md.*{SUFFIX}"),
        line="error: ",
    ),
    "scaffold --force, the kit's copy": Case(
        _half_merged,
        ".ai/templates/design.md.kit-new",
        ("scaffold", "{root}", "--force"),
        line="error: ",
    ),
    "board --page": Case(
        _team,
        "specs/PROGRESS.md",
        ("board", "--page", "--project", "{root}/specs", "--write"),
        line=f"{_NOT_MEASURED}PROGRESS.md: ",
    ),
    "service-index, the team map": Case(
        _team, _MAP, _INDEX, _a_cell_filled, (OWN, SERVICE_READ), every=True
    ),
    "service-index, the rules": Case(
        _team, "specs/AGENTS.md", _INDEX, _a_line_in_the_block, (OWN, SERVICE_READ)
    ),
    "service-index, a file with a second name": Case(
        _team,
        "specs/AGENTS.md",
        _INDEX,
        _a_line_in_the_block,
        (SERVICE_READ,),
        deleted=False,
        second_name="specs/RULES.md",
    ),
    "service-index, the folder's rules": Case(_rules_by_hand, "CLAUDE.md", _INDEX),
    # The table goes back into the rules, and then the map file is taken away.
    "service-index, the map it takes away": Case(
        _team, _MAP, _WAY_BACK, _a_cell_filled, (f".AGENTS.md.*{SUFFIX}", SERVICE_READ)
    ),
    # The same file is the last to go here and the last to be written below. The other one is made from
    # its rows first, so a stop at it leaves two tables, of which the next run takes the fuller.
    "service-index, a map that loses an owner": Case(
        _owned,
        _MAP,
        _WAY_BACK,
        _an_owner_taken_out,
        (f".AGENTS.md.*{SUFFIX}", SERVICE_READ),
    ),
    "service-index, the table that moves": Case(
        _in_the_rules,
        "specs/AGENTS.md",
        _INDEX,
        _an_owner_taken_out,
        (OWN, SERVICE_READ),
    ),
    "service-index, the table in the rules": Case(
        _in_the_rules,
        "specs/AGENTS.md",
        _WAY_BACK,
        lambda text: text.replace("| api | team-a |", f"| api | {SAVED} |"),
        every=True,
    ),
    "service-index, the block it takes out": Case(
        _team, "CLAUDE.md", _WAY_BACK, _the_title_last, every=True
    ),
    "parent-claude": Case(
        _rules_by_hand,
        "CLAUDE.md",
        ("team-project", "parent-claude", "--project", "{root}/specs", "--write"),
        every=True,
    ),
    "spec-check --write-baseline": Case(
        _accepted,
        "ws/accepted-findings.json",
        ("spec-check", "--workspace", "{root}/ws", "--write-baseline"),
        _a_reason,
        line=f"accepted-findings.json: {_NOT_MEASURED}",
        every=True,
    ),
    "brief-check --write-baseline": Case(
        _accepted,
        "ws/accepted-findings.json",
        ("brief-check", _BRIEF, "--workspace", "{root}/ws", "--write-baseline"),
        _a_reason,
        line=f"accepted-findings.json: {_NOT_MEASURED}",
        every=True,
    ),
}


# --- the runs of a case, in a process of their own ----------------------------------------------


class _Meanwhile:
    """Changes `target` at one moment of a run: at the first file below `root` whose name fits `moment`,
    or, for a number, at the so-many-th that the run opens from its first look at the target on."""

    def __init__(self, root: Path, target: Path) -> None:
        self.below = os.path.join(os.path.normcase(os.path.realpath(root)), "")
        self.target = target
        self.saved: bytes | None = None  # None: the file is deleted
        self.moment: str | int = ""
        self.opened = ""  # the file at which the change was made
        self.seen = 0
        self.listening = False

    def hear(self, event: str, args: tuple[object, ...]) -> None:
        if event != "open" or not self.listening:
            return
        if not isinstance(args[0], (str, os.PathLike)):
            return
        given = os.fspath(cast("str | os.PathLike[str]", args[0]))
        path = os.path.normcase(os.path.realpath(given))
        if not path.startswith(self.below):
            return
        if self.seen or path == os.path.normcase(os.path.realpath(self.target)):
            self.seen += 1
        name = os.path.basename(given)
        if isinstance(self.moment, int):
            now = self.seen == self.moment
        else:
            now = fnmatch.fnmatch(name, self.moment)
        if now:
            self.listening = False  # the change opens a file too
            self.opened = name
            if self.saved is None:
                os.unlink(self.target)
            else:
                self.target.write_bytes(self.saved)

    def run(
        self, argv: Sequence[str], moment: str | int, saved: bytes | None
    ) -> tuple[int, str]:
        """The command's exit code, and what it said on both outputs."""
        self.moment, self.saved, self.opened, self.seen = moment, saved, "", 0
        said = io.BytesIO()
        out = io.TextIOWrapper(said, encoding="utf-8", write_through=True)
        self.listening = True
        with redirect_stdout(out), redirect_stderr(out):
            code = main([*argv])
        self.listening = False
        return code, said.getvalue().decode("utf-8")


def _texts(folder: Path) -> dict[str, bytes]:
    """What each file below `folder` holds, git's own folders left out."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(folder).parts
    }


def _runs(case: Case, first: Path, root: Path) -> list[Ended]:
    """Each change at each moment of the case: a run over `root`, made the same as `first` before it."""
    command = [word.replace("{root}", str(root)) for word in case.command]
    file, target = first / case.target, root / case.target
    old = file.read_text(encoding="utf-8") if file.exists() else ""
    saved = case.edit(old).encode()
    assert saved != old.encode()
    named = [moment.format(name=file.name) for moment in case.moments]
    held = _texts(first)
    meanwhile = _Meanwhile(root, target)
    sys.addaudithook(meanwhile.hear)
    ended: list[Ended] = []

    def run(change: str, moment: str | int) -> bool:
        """One run; False when it opened fewer files than the number `moment`."""
        # No run writes into a repository's own folder, so that is copied once.
        ignored = shutil.ignore_patterns(".git") if ended else None
        for name in _texts(root).keys() - held.keys():
            (root / name).unlink()  # the run before this one made it
        shutil.copytree(first, root, ignore=ignored, dirs_exist_ok=True)
        if case.second_name:
            os.link(target, root / case.second_name)
        text = saved if change == "saved" else None
        code, said = meanwhile.run(command, moment, text)
        opened = meanwhile.opened
        if not opened:
            assert isinstance(moment, int), f"no file with a name like {moment}"
            return False
        now = target.read_bytes() if target.exists() else None
        if now == text:
            kept = "as it was left"
        else:
            kept = "in the new text" if SAVED.encode() in (now or b"") else "lost"
        told = [line for line in said.splitlines() if ADVICE in line]
        begins = case.line or f"{case.target}: {_NOT_MEASURED}"
        advised = [line.startswith(begins) and file.name in line for line in told]
        beside = [path.name for path in root.rglob(f"*{SUFFIX}")]
        there = _texts(root)
        changed = {
            name for name in {*held, *there} if held.get(name) != there.get(name)
        }
        others = sorted(changed - {case.target, case.second_name})
        unsaid = [name for name in others if name in held and name not in said]
        last = text is not None and fnmatch.fnmatch(opened, named[0])
        again = meanwhile.run(command, "", None)[0] if last else None
        ended.append(
            Ended(
                change,
                opened,
                code,
                kept,
                advised == [True],
                beside,
                again,
                others,
                unsaid,
            )
        )
        return True

    if case.every:
        moment = 1
        while run("saved", moment):
            moment += 1
    else:
        for pattern in named:
            run("saved", pattern)
    for pattern in named if case.deleted else ():
        run("deleted", pattern)
    return ended


# --- the tests ----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def first(tmp_path_factory: pytest.TempPathFactory) -> Callable[[Case], Path]:
    """The folder that the runs of a case start from: made once for all cases that start from the same."""
    made: dict[Callable[[Path], None], Path] = {}

    def prepared(case: Case) -> Path:
        if case.made not in made:
            made[case.made] = tmp_path_factory.mktemp("made").resolve()
            case.made(made[case.made])
        return made[case.made]

    return prepared


@pytest.mark.parametrize("name", list(CASES))
def test_what_is_saved_or_deleted_meanwhile_stays_so(
    first: Callable[[Case], Path], tmp_path: Path, name: str
) -> None:
    """A run leaves the file as somebody left it, or has the saved text in its own, and no file of its own
    beside it. At each moment that the case names it stops, and its advice is right: the next run goes
    through. But for a line in the kit's block, which the next run asks to move."""
    case = CASES[name]
    words = [name, str(first(case)), str(tmp_path.resolve() / "root")]
    done = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), *words],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    told = cast("list[dict[str, Any]]", json.loads(done.stdout))
    ended = [Ended(**each) for each in told]

    wrong = [
        each
        for each in ended
        if each.kept == "lost"
        or each.beside
        or each.code not in (0, 2)
        or (each.code == 2 and each.kept != "as it was left")
    ]
    assert not wrong, f"{len(wrong)} of {len(ended)} runs: {wrong}"
    for change in ("saved", "deleted") if case.deleted else ("saved",):
        for moment in case.moments:
            pattern = moment.format(name=Path(case.target).name)
            stopped = next(
                each
                for each in ended
                if each.change == change and fnmatch.fnmatch(each.opened, pattern)
            )
            assert (stopped.code, stopped.advised) == (2, True), stopped
            # What is there before the first write stops the run before it.
            assert moment != SERVICE_READ or not stopped.others, stopped
    assert not [each for each in ended if each.unsaid]
    own_line = case.edit is _a_line_in_the_block
    assert {each.again for each in ended} - {None} == {2 if own_line else 0}


if __name__ == "__main__":
    _name, _first, _root = sys.argv[1:]
    _ended = _runs(CASES[_name], Path(_first), Path(_root))
    print(json.dumps([asdict(each) for each in _ended]))
