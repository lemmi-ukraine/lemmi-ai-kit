"""Tests for check_catalogue.py, the prior-art catalogue and plan checker.

Every test builds its catalogue, its plan, its target index and its pinned trees from synthetic
text in pytest's tmp_path and drives the checker's main() with the script loaded by path, each
path given whole, as the printed line gives it, and the output read with tmp_path's prefix
taken off. One
fixture family serves every test: the verification plan's shared catalogue (eight rows, one of
each action), its two trees, its plan, and the onboarding tables built on them. Each rule family
is fired at a planted positive, a change the checker must report, and at a negative, the
unchanged fixture or an allowed change, which must pass. Expected counts are written down from
the fixture's construction, never read back from the script. A problem is asserted by its
`<file>:<line>: <row>: <rule>:` prefix and one key fragment, never by its whole wording. Nothing
is mocked; one test replaces a function, to prove the guard around it bites (said there). No
test reads a shipped skill's wording.

Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_check_catalogue.py"
"""

import ast
import importlib.util
import os
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPTS = Path(__file__).resolve().parent


def _load(name: str) -> ModuleType:
    """Import the sibling script by path; it is registered so its dataclasses resolve."""
    spec = importlib.util.spec_from_file_location(
        f"{name}_under_test", _SCRIPTS / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_checker = _load("check_catalogue")
_main: Callable[[Sequence[str]], int] = _checker.main

HEADER = (
    "| Id | Area | Kind | Carrier | Practice | Source evidence | Grade | Kit status "
    "| Kit evidence | Action | Reason | Reopen trigger | Lands in |"
)
SEPARATOR = "|" + "---|" * 13
SUGGESTIONS_HEADER = "| No. | Suggestion | Tier | Cost | Urgent | Lands in | From |"
SUGGESTIONS_SEPARATOR = "|---|---|---|---|---|---|---|"
LOCAL_HEADER = "| Local item | Outcome | Kit counterpart | Upstream | From |"
LOCAL_SEPARATOR = "|---|---|---|---|---|"
LACKING_HEADER = "| Kit skill | Pack | Folder | Why it matters here |"
LACKING_SEPARATOR = "|---|---|---|---|"
SKILLS_HEADER = "| Skill | Pack | Folder | Read |"
SKILLS_SEPARATOR = "|---|---|---|---|"

# ---------------------------------------------------------------------------------------------
# The verification plan's shared fixture, literally: eight rows holding one of each action, the
# two trees whose every cited line is its file's last line, and the plan that covers its five
# planning rows. Each case changes cells of the fixture; the unchanged fixture is the negative.

COLUMNS = (
    "Id",
    "Area",
    "Kind",
    "Carrier",
    "Practice",
    "Source evidence",
    "Grade",
    "Kit status",
    "Kit evidence",
    "Action",
    "Reason",
    "Reopen trigger",
    "Lands in",
)
F_ROWS = (
    "| A.01 | a | rule | hook | p1 | hooks/guard.sh:3 | B2 | partial | plugins/x/SKILL.md:10 | adapt | r1 | | skill x |",
    "| A.02 | a | flow | ci | p2 | ci.yml:1-9 | A1 | absent | searched: alpha; beta | adopt | r2 | | skill y |",
    "| A.03 | a | process | skill | p3 | skills/a/SKILL.md:5 | C2 | absent | searched: gamma; delta | measure | r3 | | skill z |",
    "| A.04 | a | concept | doc | p4 | docs/c.md:2 | D3 | partial | docs/k.md:4 | depend | r4 | | the engineer installs it |",
    "| A.05 | a | approach | config | p5 | cfg.toml:1 | E1 | absent | searched: eta; theta | recommend | r5 | | the engineer installs it |",
    "| A.06 | a | practice | history | p6 | commit:abc1234 | C3 | n/a | | defer | r6 | when a host ships X | |",
    "| A.07 | a | rule | rule-file | p7 | issue:12 | D4 | absent | searched: iota; kappa | reject | r7 | when Y is measured | |",
    "| A.08 | a | approach | instruction-file | p8 | AGENTS.md:7 | B2 | better | covers: AGENTS.md:3 the same instruction file | keep | r8; not run | | |",
)
F_SOURCE_TREE = {
    "hooks/guard.sh": 3,
    "ci.yml": 9,
    "skills/a/SKILL.md": 5,
    "docs/c.md": 2,
    "cfg.toml": 1,
    "AGENTS.md": 7,
}
F_TARGET_TREE = {"plugins/x/SKILL.md": 10, "docs/k.md": 4, "AGENTS.md": 3}
FIT_CELLS = (
    "Kit status",
    "Kit evidence",
    "Action",
    "Reason",
    "Reopen trigger",
    "Lands in",
)
TARGET_PIN = "0123456789abcdef0123456789abcdef01234567"
REPOSITORY = "repository: https://example.invalid/src.git"
Changes = Mapping[str, Mapping[str, str]]


def f_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def f_rows(changes: Changes | None = None) -> list[str]:
    lines: list[str] = []
    for line in F_ROWS:
        cells = f_cells(line)
        for column, value in (changes or {}).get(cells[0], {}).items():
            cells[COLUMNS.index(column)] = value
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def f_cat(
    changes: Changes | None = None,
    *,
    source_pin: str | None = "abc1234",
    target_pin: str | None = TARGET_PIN,
    source: str = REPOSITORY,
    extra_fields: Sequence[str] = (),
    header: str = HEADER,
    separator: str = SEPARATOR,
    rows: Sequence[str] | None = None,
    before: str = "",
    after: str = "",
) -> str:
    fields = ["| Field | Value |", "|---|---|", f"| Source | {source} |"]
    if source_pin is not None:
        fields.append(f"| Source pin | {source_pin} |")
    fields.append("| Target | . (all) |")
    if target_pin is not None:
        fields.append(f"| Target pin | {target_pin} |")
    fields += ["| Taxonomy | prior-art 1 |", *extra_fields]
    table = [header, separator, *(f_rows(changes) if rows is None else rows)]
    parts = ["# Catalogue: f-cat", "", *fields, "", before, *table, "", after]
    return "\n".join(parts) + "\n"


def f_trees(base: Path) -> tuple[str, str]:
    for folder, files in (("f-src", F_SOURCE_TREE), ("f-kit", F_TARGET_TREE)):
        for name, lines in files.items():
            write(
                base / folder, name, "".join(f"line {n}\n" for n in range(1, lines + 1))
            )
    return "f-src", "f-kit"


@dataclass(frozen=True)
class Suggestion:
    number: str
    tier: str = "1"
    cost: str = "S"
    urgent: str = "no"
    origin: str = ""
    text: str = "a synthetic suggestion"
    lands: str = "skill:x"

    def line(self) -> str:
        cells = (
            self.number,
            self.text,
            self.tier,
            self.cost,
            self.urgent,
            self.lands,
            self.origin,
        )
        return "| " + " | ".join(cells) + " |"


P_OK = (
    Suggestion("1", tier="1", cost="S", urgent="no", origin="A.01, A.02"),
    Suggestion("2", tier="M", cost="M", urgent="no", origin="A.03"),
    Suggestion("3", tier="2", cost="L", urgent="yes", origin="A.04, A.05"),
)


def plan_lines(suggestions: Sequence[Suggestion] = P_OK) -> list[str]:
    return [
        "# Plan: f-cat",
        "",
        "## Suggestions",
        "",
        SUGGESTIONS_HEADER,
        SUGGESTIONS_SEPARATOR,
        *(s.line() for s in suggestions),
    ]


def f_plan(suggestions: Sequence[Suggestion] = P_OK) -> str:
    return "\n".join(plan_lines(suggestions)) + "\n"


# ---------------------------------------------------------------------------------------------
# F-ONB: the onboarding view on F-CAT and P-OK, and a target index with two skills.


@dataclass(frozen=True)
class Item:
    path: str
    outcome: str
    counterpart: str
    upstream: str
    origin: str

    def line(self) -> str:
        cells = (self.path, self.outcome, self.counterpart, self.upstream, self.origin)
        return "| " + " | ".join(cells) + " |"


F_ONB_ITEMS = (
    Item("project/a", "replace", "AGENTS.md:3", "-", "A.08"),
    Item("project/hooks", "merge", "plugins/x/SKILL.md:10", "1", "A.01, A.02"),
    Item("user/docs", "keep", "-", "2", "A.03, A.06, A.07"),
    Item("project/cfg", "merge", "docs/k.md:4", "3", "A.04, A.05"),
)
F_ONB_LACKING = ("| z | y | plugins/y/skills/z | the team has nothing like it |",)
F_ONB_SKILLS = ("| x | x | plugins/x | yes |", "| z | y | plugins/y/skills/z | no |")


def onboard_plan(
    items: Sequence[Item] = F_ONB_ITEMS,
    lacking: Sequence[str] | None = F_ONB_LACKING,
    *,
    local_header: str | None = LOCAL_HEADER,
    local_rows: Sequence[str] | None = None,
) -> str:
    lines = [*plan_lines(), "", "## Onboarding view", ""]
    if local_header is not None:
        rows = [i.line() for i in items] if local_rows is None else list(local_rows)
        lines += [local_header, LOCAL_SEPARATOR, *rows, ""]
    if lacking is not None:
        lines += [LACKING_HEADER, LACKING_SEPARATOR, *lacking]
    return "\n".join(lines) + "\n"


def target_index(
    skills: Sequence[str] = F_ONB_SKILLS, *, header: str = SKILLS_HEADER
) -> str:
    lines = [
        "# Target index: f-cat",
        "",
        "| Field | Value |",
        "|---|---|",
        "| Target | . (all) |",
        f"| Target pin | {TARGET_PIN} |",
        "",
        "## Skills",
        "",
        header,
        SKILLS_SEPARATOR,
        *skills,
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------
# Running the checker.


@dataclass(frozen=True)
class Result:
    code: int
    out: str
    err: str

    def problem_lines(self) -> list[str]:
        return [
            line
            for line in self.out.splitlines()
            if line.startswith(("cat.md:", "plan.md:", "index.md:"))
        ]

    def rules(self) -> list[tuple[str, str]]:
        """(row, rule) of each problem line, in printed order."""
        found: list[tuple[str, str]] = []
        for line in self.problem_lines():
            parts = line.split(": ", 3)
            found.append((parts[1], parts[2]))
        return found

    def cannot_measure(self) -> list[str]:
        return [
            line for line in self.out.splitlines() if line.startswith("cannot measure:")
        ]


PATH_OPTIONS = frozenset({"--plan", "--target-index", "--source-root", "--target-root"})


def whole(argv: Sequence[str]) -> list[str]:
    """The arguments as the printed line gives them: each path whole, read against the test's
    working folder, since the printed line runs in the skill's folder and the checker refuses a
    relative path."""
    given: list[str] = []
    previous = ""
    for argument in argv:
        is_path = previous in PATH_OPTIONS or (
            not argument.startswith("--") and previous != "--stage"
        )
        given.append(
            os.path.join(os.getcwd(), argument)
            if is_path and not os.path.isabs(argument)
            else argument
        )
        previous = argument
    return given


def run(capsys: pytest.CaptureFixture[str], argv: Sequence[str]) -> Result:
    """Run the checker on whole paths, and print its output with the working folder's prefix
    taken off, so each assertion reads `cat.md:<line>: ...` as the run folder's files are named."""
    code = _main(whole(argv))
    captured = capsys.readouterr()
    prefix = os.getcwd() + os.sep
    return Result(
        code, captured.out.replace(prefix, ""), captured.err.replace(prefix, "")
    )


def write(folder: Path, name: str, text: str) -> str:
    """Write `text` to `folder/name` and return the name as the checker is given it."""
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return name


def line_of(text: str, needle: str) -> int:
    for number, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} not in the fixture")


def last_line_of(text: str, needle: str) -> int:
    numbers = [n for n, line in enumerate(text.splitlines(), start=1) if needle in line]
    assert numbers, f"{needle!r} not in the fixture"
    return numbers[-1]


def check(
    capsys: pytest.CaptureFixture[str], base: Path, text: str, *extra: str
) -> Result:
    write(base, "cat.md", text)
    return run(capsys, ["--stage", "verdicts", "cat.md", *extra])


ONBOARD_ARGS = (
    "--stage",
    "verdicts",
    "--plan",
    "plan.md",
    "--onboard",
    "--target-index",
    "index.md",
    "cat.md",
)


def onboard(
    capsys: pytest.CaptureFixture[str],
    base: Path,
    *,
    cat: str | None = None,
    plan_text: str | None = None,
    index_text: str | None = None,
    argv: Sequence[str] = ONBOARD_ARGS,
) -> Result:
    write(base, "cat.md", f_cat() if cat is None else cat)
    write(base, "plan.md", onboard_plan() if plan_text is None else plan_text)
    write(base, "index.md", target_index() if index_text is None else index_text)
    return run(capsys, argv)


@pytest.fixture
def in_tmp(tmp_path: Path) -> Iterator[Path]:
    """Run in tmp_path: `run` gives the checker each file under it whole, and takes the folder's
    prefix off what it prints."""
    previous = Path.cwd()
    os.chdir(tmp_path)
    try:
        yield tmp_path
    finally:
        os.chdir(previous)


# ---------------------------------------------------------------------------------------------
# The fixture passes and prints its counts.


def test_the_shared_fixture_passes_with_its_counts_by_construction(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f_cat()
    result = check(capsys, in_tmp, text)
    assert result.code == 0, result.out
    assert f"read: cat.md, {len(text.splitlines())} lines, 8 rows" in result.err
    # The oracle the verification plan writes down, never read back from the script.
    for line in (
        "kind: rule=2, flow=1, process=1, concept=1, approach=2, practice=1, other=0, empty=0 (of 8 rows)",
        "carrier: skill=1, instruction-file=1, rule-file=1, hook=1, command=0, agent=0, mcp=0, script=0, ci=1, test=0, config=1, code=0, doc=1, history=1, text=0, other=0, empty=0 (of 8 rows)",
        "kit status: have=0, better=1, partial=2, absent=4, n/a=1, other=0, empty=0 (of 8 rows)",
        "action: adopt=1, adapt=1, measure=1, depend=1, recommend=1, defer=1, reject=1, keep=1, other=0, empty=0 (of 8 rows)",
        "grade source: A=1, B=2, C=2, D=2, E=1, F=0, other=0, empty=0 (of 8 rows)",
        "grade claim: 1=2, 2=3, 3=2, 4=1, other=0, empty=0 (of 8 rows)",
        # A.01 to A.05 and A.08 cite a source path; A.01, A.04 and A.08 a kit path.
        "not checked: 6 source path citations (no --source-root)",
        "not checked: 3 target path citations (no --target-root)",
        "problems: 0",
    ):
        assert line in result.out, line


@pytest.mark.parametrize(
    "pin",
    [
        "snapshot:sha256:0123456789ab",
        "fetched:2026-12-18 sha256:0123456789ab",
        "0123456789abcdef0123456789abcdef01234567",
    ],
)
def test_every_pin_form_passes(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], pin: str
) -> None:
    assert check(capsys, in_tmp, f_cat(source_pin=pin)).code == 0


# ---------------------------------------------------------------------------------------------
# One change to a row is one problem, named with its line, its row and its rule.

DRIVE_LETTER = (
    "C" + ":/hooks/guard.sh:3"
)  # two parts, so no shipped line holds a drive path
QUOTE_26 = 'quote:"' + " ".join(["w"] * 26) + '"'
QUOTE_25 = 'quote:"' + " ".join(["w"] * 25) + '"'


@pytest.mark.parametrize(
    ("changes", "row", "rule", "fragment"),
    [
        ({"A.01": {"Source evidence": ""}}, "A.01", "required cell", "Source evidence"),
        (
            {"A.08": {"Kit status": "have", "Action": "adopt", "Lands in": "skill:w"}},
            "A.08",
            "rule 1",
            "have",
        ),
        ({"A.03": {"Action": "keep"}}, "A.03", "rule 1", "keep"),
        ({"A.01": {"Action": "keep"}}, "A.01", "rule 1", "keep"),
        (
            {"A.08": {"Action": "adapt", "Lands in": "skill:w"}},
            "A.08",
            "rule 1",
            "adapt",
        ),
        ({"A.06": {"Action": "adapt", "Lands in": "skill:v"}}, "A.06", "rule 2", "n/a"),
        ({"A.02": {"Grade": "E3"}}, "A.02", "rule 3", "E3"),
        ({"A.01": {"Grade": "E3"}}, "A.01", "rule 3", "E3"),
        ({"A.04": {"Grade": "E2"}}, "A.04", "rule 3", "E2"),
        ({"A.05": {"Grade": "E2"}}, "A.05", "rule 3", "E2"),
        # An adopt needs code or the project's own records: discussion alone (D) is measure.
        ({"A.02": {"Grade": "D3"}}, "A.02", "rule 3", "D3"),
        ({"A.02": {"Grade": "A4"}}, "A.02", "rule 4", "adopt"),
        ({"A.03": {"Grade": "C4"}}, "A.03", "rule 4", "measure"),
        ({"A.04": {"Kit evidence": ""}}, "A.04", "rule 5", "kit citation"),
        (
            {"A.01": {"Kit evidence": "searched: a; b"}},
            "A.01",
            "rule 5",
            "kit citation",
        ),
        ({"A.02": {"Kit evidence": "searched: alpha"}}, "A.02", "rule 5", "found 1"),
        # The same phrasing twice, in another case, is one search.
        (
            {"A.02": {"Kit evidence": "searched: alpha; Alpha"}},
            "A.02",
            "rule 5",
            "found 1",
        ),
        ({"A.07": {"Reopen trigger": ""}}, "A.07", "rule 6", "Reopen trigger"),
        ({"A.06": {"Reopen trigger": ""}}, "A.06", "rule 6", "Reopen trigger"),
        ({"A.01": {"Lands in": ""}}, "A.01", "rule 6", "Lands in"),
        ({"A.04": {"Lands in": ""}}, "A.04", "rule 6", "Lands in"),
        ({"A.05": {"Reason": ""}}, "A.05", "rule 6", "Reason"),
        (
            {"A.07": {"Reason": "conflict: a local rule says the opposite"}},
            "A.07",
            "rule 7",
            "absent",
        ),
        (
            {"A.06": {"Reason": "conflict: a local rule says the opposite"}},
            "A.06",
            "rule 7",
            "n/a",
        ),
        # The reserved prefix in any case and spacing is still the prefix; another word is not.
        (
            {"A.07": {"Reason": "Conflict: a local rule says the opposite"}},
            "A.07",
            "rule 7",
            "absent",
        ),
        (
            {"A.07": {"Reason": "conflict:a local rule says the opposite"}},
            "A.07",
            "rule 7",
            "absent",
        ),
        (
            {"A.07": {"Reason": "**Conflict:** a local rule says the opposite"}},
            "A.07",
            "rule 7",
            "absent",
        ),
        ({"A.01": {"Reason": "Confict: a typo"}}, "A.01", "rule 7", "Confict"),
        (
            {"A.03": {"Reason": "falsifier: x; closes with: y"}},
            "A.03",
            "rule 7",
            "falsifier",
        ),
        # The prefix behind a character nobody sees, or with a no-break space before its colon,
        # is still the prefix; built with chr() so the file holds no such character itself.
        (
            {
                "A.07": {
                    "Reason": chr(0x200B) + "Conflict: a local rule says the opposite"
                }
            },
            "A.07",
            "rule 7",
            "absent",
        ),
        (
            {
                "A.07": {
                    "Reason": "conflict"
                    + chr(0xA0)
                    + ": a local rule says the opposite"
                }
            },
            "A.07",
            "rule 7",
            "absent",
        ),
        # A Reason whose first word starts like the prefix but is not it is a near miss.
        (
            {"A.01": {"Reason": "Conflicts with the kit's template: a hook blocks it"}},
            "A.01",
            "rule 7",
            "Conflicts",
        ),
        (
            {"A.01": {"Reason": "conflict with the kit's template: a hook blocks it"}},
            "A.01",
            "rule 7",
            "conflict",
        ),
        # A conflict is with a target rule at its pin: kit evidence that is only work in flight
        # (a pull request, an open spec) holds no rule that loads yet.
        (
            {
                "A.08": {
                    "Kit status": "have",
                    "Kit evidence": "covers: pr:41 the same instruction file",
                    "Reopen trigger": "pr:41 closed unmerged",
                    "Reason": "conflict: the kit's open pull request says the opposite; not run",
                }
            },
            "A.08",
            "rule 7",
            "path citation",
        ),
        (
            {
                "A.01": {
                    "Kit evidence": "spec:some-slug",
                    "Reason": "conflict: the open spec plans the opposite",
                }
            },
            "A.01",
            "rule 7",
            "path citation",
        ),
        # Work in flight alone never makes better, and an open spec alone never makes have.
        ({"A.08": {"Kit evidence": "spec:some-slug"}}, "A.08", "rule 5", "in flight"),
        (
            {
                "A.08": {
                    "Kit evidence": "pr:41",
                    "Reopen trigger": "pr:41 closed unmerged",
                }
            },
            "A.08",
            "rule 5",
            "in flight",
        ),
        (
            {"A.08": {"Kit status": "have", "Kit evidence": "spec:some-slug"}},
            "A.08",
            "rule 5",
            "open spec",
        ),
        (
            {"A.08": {"Kit status": "have", "Kit evidence": "branch:feature/x"}},
            "A.08",
            "rule 5",
            "Reopen trigger",
        ),
        ({"A.01": {"Kind": "pattern"}}, "A.01", "vocabulary", "pattern"),
        ({"A.01": {"Carrier": "plugin"}}, "A.01", "vocabulary", "plugin"),
        ({"A.03": {"Kit status": "maybe"}}, "A.03", "vocabulary", "maybe"),
        ({"A.03": {"Action": "copy"}}, "A.03", "vocabulary", "copy"),
        ({"A.01": {"Grade": "G2"}}, "A.01", "vocabulary", "G2"),
        ({"A.01": {"Grade": "B5"}}, "A.01", "vocabulary", "B5"),
        ({"A.01": {"Id": "A.1"}}, "A.1", "id", "A.1"),
        ({"A.01": {"Id": "A.0001"}}, "A.0001", "id", "A.0001"),
        (
            {"A.01": {"Source evidence": "/hooks/guard.sh:3"}},
            "A.01",
            "citation",
            "absolute",
        ),
        (
            {"A.01": {"Source evidence": DRIVE_LETTER}},
            "A.01",
            "citation",
            "drive letter",
        ),
        ({"A.01": {"Source evidence": "../guard.sh:3"}}, "A.01", "citation", ".."),
        (
            {"A.01": {"Source evidence": "hooks\\guard.sh:3"}},
            "A.01",
            "citation",
            "backslash",
        ),
        (
            {"A.01": {"Source evidence": "hooks/guard.sh"}},
            "A.01",
            "citation",
            "known form",
        ),
        (
            {"A.02": {"Source evidence": "ci.yml:9-1"}},
            "A.02",
            "citation",
            "forward range",
        ),
        ({"A.01": {"Source evidence": QUOTE_26}}, "A.01", "citation", "26 words"),
        # A quote that never closes would swallow the citations after it.
        (
            {
                "A.01": {
                    "Source evidence": 'quote:"alpha; hooks/guard.sh:999; quote:"beta"'
                }
            },
            "A.01",
            "citation",
            "quote mark",
        ),
        # Misspelt prefixes parse as a file named PR or issues; they name no file.
        ({"A.01": {"Source evidence": "PR:12"}}, "A.01", "citation", "prefix"),
        ({"A.01": {"Source evidence": "issues:9"}}, "A.01", "citation", "prefix"),
        (
            {"A.01": {"Source evidence": "Commit:abc1234"}},
            "A.01",
            "citation",
            "known form",
        ),
        ({"A.01": {"Kit evidence": "issue:4"}}, "A.01", "citation", "does not take"),
        ({"A.06": {"Kit evidence": "docs/k.md:4"}}, "A.06", "citation", "n/a"),
        ({"A.01": {"Practice": "read | write"}}, "A.01", "cells", "14 cells"),
    ],
)
def test_one_change_to_a_row_is_one_problem(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    changes: Changes,
    row: str,
    rule: str,
    fragment: str,
) -> None:
    text = f_cat(changes)
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    problems = result.problem_lines()
    prefix = f"cat.md:{line_of(text, f'| {row} |')}: {row}: {rule}:"
    assert len(problems) == 1 and problems[0].startswith(prefix), problems
    assert fragment in problems[0], problems[0]
    assert "problems: 1" in result.out


@pytest.mark.parametrize(
    "changes",
    [
        {"A.08": {"Kit status": "have"}},
        {"A.06": {"Action": "reject"}},
        {"A.03": {"Grade": "E3"}},
        {"A.02": {"Grade": "F1"}},
        {"A.06": {"Grade": "C4"}},
        {"A.08": {"Grade": "B4"}},
        {"A.02": {"Grade": "C3"}},
        {"A.02": {"Grade": "D1"}},
        {"A.01": {"Grade": "D2"}},
        {"A.01": {"Source evidence": "hooks/guard.sh:1-3"}},
        {"A.01": {"Source evidence": QUOTE_25}},
        {"A.01": {"Source evidence": "para:4"}},
        {"A.01": {"Source evidence": "pr:7"}},
        {"A.01": {"Source evidence": "hooks/guard.sh:3; docs/c.md:2"}},
        {
            "A.01": {
                "Source evidence": 'hooks/guard.sh:3; ci.yml:1-9; commit:0123abc; issue:12; pr:34; para:5; quote:"a short; quoted line"'
            }
        },
        {"A.01": {"Id": "A.001"}},
        {"A.01": {"Kit evidence": "branch:feature/x"}},
        {"A.01": {"Kit evidence": "spec:some-slug"}},
        {
            "A.01": {
                "Kit evidence": "pr:12; branch:feature/x; spec:some-slug; docs/k.md:4"
            }
        },
        {"A.01": {"Reason": "conflict: a local hook blocks what the kit allows"}},
        {"A.08": {"Reason": "conflict: the kit's rule is stricter; not run"}},
        {"A.08": {"Reason": "Conflict:the kit's rule is stricter; not run"}},
        # Labels that end a Reason, and a start of two words before a colon, are not prefixes.
        {"A.03": {"Reason": "r3; falsifier: x; closes with: y"}},
        {"A.03": {"Reason": "closes with: the record"}},
        # A Reason that opens with a URL or a path holds a colon that is no label's (each
        # drive path in two parts, so no shipped line holds one).
        {"A.02": {"Reason": "https://example.invalid/doc says so"}},
        {"A.02": {"Reason": "C" + ":/tools is where the source keeps it"}},
        {"A.02": {"Reason": "C" + ":\\tools is where the source keeps it"}},
        # The prefix behind a character nobody sees marks a conflict on a partial row.
        {"A.01": {"Reason": chr(0x2060) + "conflict: a local hook blocks it"}},
        # Work in flight: have on a branch or pull request with its trigger; better with a line.
        {
            "A.08": {
                "Kit status": "have",
                "Kit evidence": "covers: pr:41 the same instruction file",
                "Reopen trigger": "pr:41 closed unmerged",
            }
        },
        {
            "A.08": {
                "Kit evidence": "covers: AGENTS.md:3 the same instruction file; pr:41"
            }
        },
        # A conflict whose kit evidence holds the target's rule beside work in flight.
        {
            "A.08": {
                "Kit evidence": "covers: AGENTS.md:3 the same instruction file; pr:41",
                "Reason": "conflict: the kit's rule is stricter; not run",
            }
        },
        # A literal pipe in a cell is written escaped, so a hook matcher stays one cell.
        {"A.01": {"Practice": "a PreToolUse hook on Edit\\|Write"}},
        {
            "A.01": {
                "Practice": "a hook on Edit\\|Write",
                "Reason": "r1 on Edit\\|Write",
            }
        },
    ],
)
def test_an_allowed_change_passes(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], changes: Changes
) -> None:
    result = check(capsys, in_tmp, f_cat(changes))
    assert result.code == 0, result.out


# ---------------------------------------------------------------------------------------------
# Coverage, not existence: a have or better row names, in a `covers:` clause of its kit evidence,
# the target's line that handles the same surface as the source's practice. A mechanism that
# exists and handles another surface is partial at most, so a row with none is a problem.

COVERS = "covers: AGENTS.md:3 the same instruction file"


@pytest.mark.parametrize(
    ("case", "changes", "rule", "fragment"),
    [
        (
            "a better with a kit line and no coverage",
            {"A.08": {"Kit evidence": "AGENTS.md:3"}},
            "rule 5",
            "covers:",
        ),
        (
            "a have with a kit line and no coverage",
            {"A.08": {"Kit status": "have", "Kit evidence": "AGENTS.md:3"}},
            "rule 5",
            "covers:",
        ),
        (
            "a have on a pull request with its trigger and no coverage",
            {
                "A.08": {
                    "Kit status": "have",
                    "Kit evidence": "pr:41",
                    "Reopen trigger": "pr:41 closed unmerged",
                }
            },
            "rule 5",
            "covers:",
        ),
        (
            "a better whose coverage is only a pull request",
            {"A.08": {"Kit evidence": "AGENTS.md:3; covers: pr:41 the same file"}},
            "rule 5",
            "coverage",
        ),
        (
            "a have whose coverage is only a branch and that has no trigger",
            {
                "A.08": {
                    "Kit status": "have",
                    "Kit evidence": "AGENTS.md:3; covers: branch:feature/x the same file",
                }
            },
            "rule 5",
            "Reopen trigger",
        ),
        (
            "a coverage on an open spec",
            {"A.08": {"Kit evidence": "AGENTS.md:3; covers: spec:some-slug the file"}},
            "citation",
            "plans",
        ),
        (
            "a coverage that names no surface",
            {"A.08": {"Kit evidence": "covers: AGENTS.md:3"}},
            "citation",
            "surface",
        ),
        (
            "a coverage that names nothing",
            {"A.08": {"Kit evidence": "AGENTS.md:3; covers:"}},
            "citation",
            "covers:",
        ),
        (
            "a coverage whose citation is absolute",
            {"A.08": {"Kit evidence": "covers: /AGENTS.md:3 the same file"}},
            "citation",
            "absolute",
        ),
        (
            "a coverage whose citation has no line",
            {"A.08": {"Kit evidence": "covers: AGENTS.md the same file"}},
            "citation",
            "known form",
        ),
        (
            "a coverage whose backtick never closes",
            {"A.08": {"Kit evidence": "covers: `AGENTS.md:3 the same file"}},
            "citation",
            "backtick",
        ),
        (
            "a coverage prefix in capitals",
            {"A.08": {"Kit evidence": "AGENTS.md:3; Covers: AGENTS.md:3 the file"}},
            "citation",
            "covers:",
        ),
        (
            "a coverage prefix in the singular",
            {"A.08": {"Kit evidence": "AGENTS.md:3; cover: AGENTS.md:3 the file"}},
            "citation",
            "covers:",
        ),
        (
            "a coverage on a partial row whose citation is a commit",
            {
                "A.01": {
                    "Kit evidence": "plugins/x/SKILL.md:10; covers: commit:abc1234 x"
                }
            },
            "citation",
            "commit",
        ),
    ],
)
def test_a_have_or_better_row_needs_the_line_that_covers_the_same_surface(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    changes: Changes,
    rule: str,
    fragment: str,
) -> None:
    row = next(iter(changes))
    text = f_cat(changes)
    result = check(capsys, in_tmp, text)
    assert result.code == 1, f"{case}: {result.out}"
    problems = result.problem_lines()
    prefix = f"cat.md:{line_of(text, f'| {row} |')}: {row}: {rule}:"
    assert len(problems) == 1 and problems[0].startswith(prefix), f"{case}: {problems}"
    assert fragment in problems[0], f"{case}: {problems[0]}"


@pytest.mark.parametrize(
    "changes",
    [
        {"A.08": {"Kit status": "have"}},
        {"A.08": {"Kit evidence": "covers: AGENTS.md:1-3 the same instruction file"}},
        {"A.08": {"Kit evidence": f"{COVERS}; covers: docs/k.md:4 the doc beside it"}},
        {"A.08": {"Kit evidence": f"docs/k.md:4; {COVERS}; branch:feature/x"}},
        {"A.08": {"Kit evidence": f"{COVERS}; covers: pr:41 the same file"}},
        # A surface may hold a colon and numbers; only `; ` ends the clause.
        {
            "A.08": {
                "Kit evidence": "covers: AGENTS.md:3 the hooks of events: Stop, 2 more"
            }
        },
        # A citation in backticks may hold a space; the surface follows the closing mark.
        {"A.08": {"Kit evidence": "covers: `docs/a b.md:4` the same instruction file"}},
        {"A.08": {"Kit evidence": "covers:AGENTS.md:3 the same instruction file"}},
        {
            "A.08": {
                "Kit status": "have",
                "Kit evidence": "AGENTS.md:3; covers: branch:feature/x the same file",
                "Reopen trigger": "branch:feature/x closed unmerged",
            }
        },
        # A partial row may name what the target covers, and Reason what it does not.
        {"A.01": {"Kit evidence": "covers: plugins/x/SKILL.md:10 the hook on Stop"}},
    ],
)
def test_a_coverage_clause_in_its_allowed_forms_passes(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], changes: Changes
) -> None:
    result = check(capsys, in_tmp, f_cat(changes))
    assert result.code == 0, result.out


def test_the_coverage_count_names_its_denominator_and_the_clause_is_resolved(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src, kit = f_trees(in_tmp)
    roots = ("--source-root", src, "--target-root", kit)
    clean = check(capsys, in_tmp, f_cat(), *roots)
    assert clean.code == 0, clean.out
    assert "have or better rows: 1, with a covers clause: 1" in clean.out
    # The fixture's kit holds AGENTS.md of 3 lines: a coverage past its end does not resolve.
    text = f_cat({"A.08": {"Kit evidence": "covers: AGENTS.md:9 the same file"}})
    past = check(capsys, in_tmp, text, *roots)
    assert past.code == 1, past.out
    assert past.rules() == [("A.08", "resolution")], past.out
    assert "line 9 is past the end" in past.problem_lines()[0]
    bare = check(capsys, in_tmp, f_cat({"A.08": {"Kit evidence": "AGENTS.md:3"}}))
    assert "have or better rows: 1, with a covers clause: 0" in bare.out
    # The prefix is read as a reader sees it, the citation as written: a character nobody sees
    # in front of the clause still makes it one, and one inside its path does not resolve.
    hidden = chr(0x200B)
    ahead = f_cat(
        {"A.08": {"Kit evidence": f"{hidden}covers: AGENTS.md:3 the same file"}}
    )
    assert check(capsys, in_tmp, ahead, *roots).code == 0
    inside = f_cat(
        {"A.08": {"Kit evidence": f"covers: AGENTS{hidden}.md:3 the same file"}}
    )
    unresolved = check(capsys, in_tmp, inside, *roots)
    assert unresolved.code == 1, unresolved.out
    assert unresolved.rules() == [("A.08", "resolution")], unresolved.out


# A have or better row says whether anybody ran the target's mechanism: a part of its Reason is
# `ran: <what was run, and what it showed>` or `not run`.
@pytest.mark.parametrize("status", ["have", "better"])
@pytest.mark.parametrize(
    "reason",
    [
        "r8",
        "r8; ran:",
        "r8; ran: ...",
        # A mark that nobody filled in, or that says that nothing ran.
        "r8; ran: <what was run, and what it showed>",
        "r8; `ran: <a dry run>`",
        "r8; ran: not run",
        "r8; **ran:** Not run, a rule an agent reads",
        "r8; ran: **not run**, a rule an agent reads",
        "r8; ran: not run: a rule an agent reads",
        "r8; ran: not run (a rule an agent reads)",
        "r8; ran: not run. A rule an agent reads",
        "r8; ran: not run - a rule an agent reads",
        "r8; ran: not run \u2014 a rule an agent reads",
        "r8; ran: **not run** a rule an agent reads",
        "r8; ran: not run, as root it would write",
        "r8; ran: not run because it needs a key",
        "r8; ran: not run since it needs a key",
        "r8; ran: not run yet",
        "r8; ran: not run here, it needs a key",
        "r8; ran: not run at all",
        "r8; ran: n/a",
        "r8; ran: None.",
        "r8; ran: nothing",
        "r8; ran: nothing was run; confirmed by: docs/k.md:4",
        "r8; the gate was not run on every host",
        "r8, not run",
    ],
)
def test_a_have_or_better_row_that_does_not_say_whether_anybody_ran_it_is_a_problem(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], status: str, reason: str
) -> None:
    text = f_cat({"A.08": {"Kit status": status, "Reason": reason}})
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    problems = result.problem_lines()
    prefix = f"cat.md:{line_of(text, '| A.08 |')}: A.08: rule 6:"
    assert len(problems) == 1 and problems[0].startswith(prefix), problems
    assert "; ran: <" in problems[0] and "; not run'" in problems[0], problems[0]
    assert "covers clause: 1, run: 0, not run: 0" in result.out, result.out


@pytest.mark.parametrize(
    ("reason", "counted"),
    [
        ("r8; not run", "run: 0, not run: 1"),
        ("r8; **Not run**.", "run: 0, not run: 1"),
        ("r8; not run; confirmed by: docs/k.md:4", "run: 0, not run: 1"),
        (
            "r8; ran: a dry run in an empty project, it named 3 files",
            "run: 1, not run: 0",
        ),
        ("r8; ran: a dry run; it named 3 files", "run: 1, not run: 0"),
        # What the run showed may begin with such a word.
        ("r8; ran: none of the hooks fired, exit 0", "run: 1, not run: 0"),
        ("r8; ran: nothing was written by a dry run", "run: 1, not run: 0"),
        ("r8; ran: not running it as root, 3 files", "run: 1, not run: 0"),
        ("r8; ran: not run as root it exits 1", "run: 1, not run: 0"),
        ("r8; ran: not run **as root** it exits 1", "run: 1, not run: 0"),
        ("r8; ran: not run at boot it exits 1", "run: 1, not run: 0"),
        # A path may begin with a placeholder for a folder.
        (
            "r8; ran: <tmp>/bin/tool --dry-run, exit 0, 3 files",
            "run: 1, not run: 0",
        ),
        (
            "r8; ran: `<kit>/scripts/check.py` on a planted row, exit 1",
            "run: 1, not run: 0",
        ),
        (
            "r8; ran: <tmp>/tool <file>",
            "run: 1, not run: 0",
        ),
        # Both marks: the row still holds something nobody ran.
        ("r8; ran: the first layout; not run", "run: 0, not run: 1"),
    ],
)
def test_a_row_that_says_whether_anybody_ran_it_passes_and_is_counted(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], reason: str, counted: str
) -> None:
    result = check(capsys, in_tmp, f_cat({"A.08": {"Reason": reason}}))
    assert result.code == 0, result.out
    line = f"have or better rows: 1, with a covers clause: 1, {counted}"
    assert line in result.out.splitlines(), result.out


# The plan's Lessons table: a lesson the target has met names the line that covers it.
LESSONS_HEADER = "| Lesson | Source evidence | Target |"
LESSONS_SEPARATOR = "|---|---|---|"
MET_COVERED = "| a rule folder drifted | commit:abc1234 | met: AGENTS.md:3; covers: AGENTS.md:3 the file |"
MET_BARE = "| a dry run printed counts | commit:abc1234 | met: AGENTS.md:3 |"
GAP_COVERED = (
    "| a matrix was dropped | ci.yml:1 | gap: 1; covers: docs/k.md:4 the counts; the source "
    "also handles the file list, which the kit does not |"
)
GAP_CUT = "| a revert came back | commit:abc1234 | gap, not copied: A.07 |"


def lessons_plan(*rows: str, header: str = LESSONS_HEADER) -> str:
    lines = [
        *plan_lines(),
        "",
        "## 6. Lessons the source learned the hard way",
        "",
        header,
        LESSONS_SEPARATOR,
        *rows,
    ]
    return "\n".join(lines) + "\n"


def check_plan_text(
    capsys: pytest.CaptureFixture[str], base: Path, plan_text: str
) -> Result:
    write(base, "plan.md", plan_text)
    return check(capsys, base, f_cat(), "--plan", "plan.md")


def test_a_met_lesson_with_its_coverage_passes_and_is_counted(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = check_plan_text(
        capsys, in_tmp, lessons_plan(MET_COVERED, GAP_COVERED, GAP_CUT)
    )
    assert result.code == 0, result.out
    assert "met lessons: 1, with a covers clause: 1 (of 3 lessons)" in result.out


@pytest.mark.parametrize(
    ("case", "lesson", "fragment"),
    [
        ("a met lesson with no coverage", MET_BARE, "covers:"),
        (
            "a met lesson in capitals with no coverage",
            "| a dry run printed counts | commit:abc1234 | Met: AGENTS.md:3 |",
            "covers:",
        ),
        (
            "a met lesson whose coverage is an open spec",
            "| a dry run printed counts | commit:abc1234 | met: AGENTS.md:3; covers: spec:x y |",
            "plans",
        ),
        (
            "a met lesson whose coverage names no surface",
            "| a dry run printed counts | commit:abc1234 | met: AGENTS.md:3; covers: AGENTS.md:3 |",
            "surface",
        ),
    ],
)
def test_a_met_lesson_without_its_coverage_is_a_problem(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    lesson: str,
    fragment: str,
) -> None:
    plan_text = lessons_plan(MET_COVERED, lesson)
    result = check_plan_text(capsys, in_tmp, plan_text)
    assert result.code == 1, f"{case}: {result.out}"
    problems = result.problem_lines()
    prefix = f"plan.md:{line_of(plan_text, lesson)}: lesson 2: lesson coverage:"
    assert len(problems) == 1 and problems[0].startswith(prefix), f"{case}: {problems}"
    assert fragment in problems[0], f"{case}: {problems[0]}"
    assert "met lessons: 2, with a covers clause: 1 (of 2 lessons)" in result.out


def test_a_plan_without_a_lessons_table_says_so_and_a_near_miss_is_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    none = check_plan_text(capsys, in_tmp, f_plan())
    assert none.code == 0, none.out
    assert any(
        line.startswith("not checked: plan.md holds no table with the Lessons header")
        for line in none.out.splitlines()
    ), none.out
    # A table that shares two columns but not the key column Lesson is a table of its own.
    other = lessons_plan(MET_BARE, header="| Id | Source evidence | Target |")
    unrelated = check_plan_text(capsys, in_tmp, other)
    assert unrelated.code == 0, unrelated.out
    header = "| Lessons | Source | Target in the kit |"
    plan_text = lessons_plan(MET_BARE, header=header)
    near = check_plan_text(capsys, in_tmp, plan_text)
    assert near.code == 1, near.out
    assert near.rules() == [("-", "table")], near.out
    assert near.problem_lines()[0].startswith(f"plan.md:{line_of(plan_text, header)}: ")


def test_a_relative_path_is_cannot_measure_since_the_printed_line_runs_in_the_skill(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src, kit = f_trees(in_tmp)
    write(in_tmp, "cat.md", f_cat())
    write(in_tmp, "plan.md", onboard_plan())
    write(in_tmp, "index.md", target_index())
    here = os.getcwd()
    cat, plan_file, index = (
        os.path.join(here, n) for n in ("cat.md", "plan.md", "index.md")
    )
    onboarding = ["--onboard", "--target-index"]
    for argv, relative in (
        (["--stage", "verdicts", "cat.md"], "cat.md"),
        (["--stage", "verdicts", cat, "--plan", "plan.md"], "plan.md"),
        (["--stage", "verdicts", cat, "--source-root", src], src),
        (["--stage", "verdicts", cat, "--target-root", kit], kit),
        (
            ["--stage", "verdicts", cat, "--plan", plan_file, *onboarding, "index.md"],
            "index.md",
        ),
    ):
        code = _main(argv)  # the arguments as given: a relative one stays relative
        out = capsys.readouterr().out
        assert code == 2, f"{argv}: {out}"
        lines = [
            line for line in out.splitlines() if line.startswith("cannot measure:")
        ]
        assert len(lines) == 1 and "absolute" in lines[0] and relative in lines[0], out
    whole_argv = [
        "--stage", "verdicts", cat, "--plan", plan_file, *onboarding, index,
        "--source-root", os.path.join(here, src), "--target-root", os.path.join(here, kit),
    ]  # fmt: skip
    assert _main(whole_argv) == 0, capsys.readouterr().out


def test_a_text_source_takes_only_paragraph_and_quote_citations(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    as_text: dict[str, dict[str, str]] = {
        f_cells(line)[0]: {"Source evidence": f"para:{n}"}
        for n, line in enumerate(F_ROWS, start=1)
    }
    as_text["A.03"] = {"Source evidence": 'quote:"three words here"'}
    source = "text: https://example.invalid/article"
    pin = "fetched:2026-12-18 sha256:0123456789ab"
    clean = check(capsys, in_tmp, f_cat(as_text, source=source, source_pin=pin))
    assert clean.code == 0, clean.out
    for planted, form in (("hooks/guard.sh:3", "path"), ("commit:abc1234", "commit")):
        changed = {**as_text, "A.01": {"Source evidence": planted}}
        text = f_cat(changed, source=source, source_pin=pin)
        result = check(capsys, in_tmp, text)
        assert result.code == 1, result.out
        assert result.rules() == [("A.01", "citation")], result.out
        assert f"is a {form} citation" in result.problem_lines()[0]


def test_a_repeated_id_names_both_lines(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f_cat({"A.08": {"Id": "A.07"}})
    result = check(capsys, in_tmp, text)
    assert result.code == 1
    first, second = line_of(text, "| A.07 |"), last_line_of(text, "| A.07 |")
    assert first < second
    problems = result.problem_lines()
    assert len(problems) == 1
    assert problems[0].startswith(f"cat.md:{second}: A.07: duplicate id:")
    assert f"line {first}" in problems[0]


def test_three_planted_defects_are_three_problems(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    changes = {
        "A.08": {"Kit status": "have", "Action": "adopt", "Lands in": "skill:w"},
        "A.01": {"Lands in": "", "Kind": "pattern"},
    }
    result = check(capsys, in_tmp, f_cat(changes))
    assert result.code == 1
    assert len(result.problem_lines()) == 3
    assert "problems: 3" in result.out


# ---------------------------------------------------------------------------------------------
# Stages: an inventory may leave the six fit cells empty; a filled one is still checked.


def test_the_fixture_as_an_inventory(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    emptied: dict[str, dict[str, str]] = {
        f_cells(line)[0]: dict.fromkeys(FIT_CELLS, "") for line in F_ROWS
    }
    write(in_tmp, "cat.md", f_cat(emptied))
    inventory = run(capsys, ["--stage", "inventory", "cat.md"])
    assert inventory.code == 0, inventory.out
    assert (
        "not checked: the consistency rules 1 to 7 (stage inventory)" in inventory.out
    )
    verdicts = run(capsys, ["--stage", "verdicts", "cat.md"])
    assert verdicts.code == 1
    assert {row for row, _ in verdicts.rules()} == {f_cells(line)[0] for line in F_ROWS}
    emptied["A.03"]["Action"] = "copy"
    text = f_cat(emptied)
    write(in_tmp, "cat.md", text)
    copy = run(capsys, ["--stage", "inventory", "cat.md"])
    assert copy.code == 1
    assert copy.rules() == [("A.03", "vocabulary")]
    assert copy.problem_lines()[0].startswith(f"cat.md:{line_of(text, '| A.03 |')}:")


# ---------------------------------------------------------------------------------------------
# A file the checker cannot read, or cannot read as one catalogue, is never a pass.

SWAPPED = (
    HEADER.replace("| Kit status |", "| SWAP |")
    .replace("| Action |", "| Kit status |")
    .replace("| SWAP |", "| Action |")
)
EXAMPLE_ROW = F_ROWS[0].replace("| A.01 |", "| Z.01 |")


def second_table(header: str, row: str = EXAMPLE_ROW) -> str:
    cells = len(header.strip().strip("|").split("|"))
    return "\n".join([header, "|" + "---|" * cells, row])


@pytest.mark.parametrize(
    ("case", "text", "said"),
    [
        ("no table", "# Catalogue\n\nno table\n", "no table with the catalogue header"),
        (
            "swapped columns",
            f_cat(header=SWAPPED),
            "the same columns in another order",
        ),
        # An inline HTML tag reads as nothing, so the hint still names the order.
        (
            "swapped columns in HTML bold tags",
            f_cat(
                header="|" + "|".join(f" <b>{c}</b> " for c in f_cells(SWAPPED)) + "|"
            ),
            "the same columns in another order",
        ),
        (
            "a renamed first column",
            f_cat(header=HEADER.replace("| Id |", "| Key |")),
            "is close to it",
        ),
        (
            "only a table close to the header",
            f_cat(header=HEADER.replace("Reopen trigger", "Reopen Trigger")),
            "is close to it",
        ),
        ("no target pin", f_cat(target_pin=None), "the header's Target pin is missing"),
        ("a 6-hex pin", f_cat(source_pin="abc123"), "Source pin 'abc123' is malformed"),
        ("a 41-hex pin", f_cat(source_pin="a" * 41), "Source pin"),
        (
            "an 11-hex digest",
            f_cat(source_pin="snapshot:sha256:0123456789a"),
            "Source pin",
        ),
        (
            "a 13-hex digest",
            f_cat(source_pin="snapshot:sha256:0123456789abc"),
            "Source pin",
        ),
        (
            "an impossible fetch date",
            f_cat(source_pin="fetched:2026-13-40 sha256:0123456789ab"),
            "Source pin",
        ),
        (
            "a pin row twice",
            f_cat(extra_fields=["| Source pin | def5678 |"]),
            "Source pin twice",
        ),
        (
            "two pin tables",
            f_cat(after="| Field | Value |\n|---|---|\n| Target pin | def5678 |"),
            "two Field | Value tables hold pins",
        ),
        ("zero rows", f_cat(rows=()), "has 0 rows"),
        (
            "a header with no delimiter row",
            f_cat(separator=F_ROWS[7]),
            "no delimiter row",
        ),
        ("a fence never closed", f_cat(after="```text\nsome code"), "never closed"),
        (
            "an HTML comment never closed",
            f_cat(after="<!--\nsome notes"),
            "never closed",
        ),
    ],
)
def test_each_unreadable_shape_names_its_own_cause(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, text: str, said: str
) -> None:
    result = check(capsys, in_tmp, text)
    assert result.code == 2, f"{case}: {result.out}"
    assert any(said in line for line in result.cannot_measure()), (
        f"{case}: {result.out}"
    )


ZERO_WIDTH = "\u200b"


def with_zero_width(header: str) -> str:
    return "|" + "|".join(f" {c}{ZERO_WIDTH} " for c in f_cells(header)) + "|"


# A second table that could be the catalogue is never skipped. Its header is compared without
# invisible characters, markup, case and spacing; one that shares at least half of the
# catalogue's columns, or equals the header, is a `table` problem naming its line (exit 1).
@pytest.mark.parametrize(
    ("case", "header", "row"),
    [
        ("a second exact header", HEADER, EXAMPLE_ROW),
        ("case", HEADER.replace("Reopen trigger", "Reopen Trigger"), EXAMPLE_ROW),
        ("spacing", HEADER.replace("Kit status", "Kit  status"), EXAMPLE_ROW),
        (
            "a column missing",
            HEADER.replace(" Lands in |", ""),
            EXAMPLE_ROW.removesuffix(" |"),
        ),
        ("a column more", HEADER + " Notes |", EXAMPLE_ROW + " n |"),
        (
            "emphasis on two columns",
            HEADER.replace("| Id |", "| **Id** |").replace(
                "| Kit status |", "| _Kit status_ |"
            ),
            EXAMPLE_ROW,
        ),
        (
            "punctuation on two columns",
            HEADER.replace("| Kit status |", "| Kit status: |").replace(
                "| Reopen trigger |", "| Reopen-trigger |"
            ),
            EXAMPLE_ROW,
        ),
        (
            "two columns renamed",
            HEADER.replace("| Kit status |", "| Status |").replace(
                "| Kit evidence |", "| Evidence |"
            ),
            EXAMPLE_ROW,
        ),
        (
            "two columns missing",
            HEADER.replace(" Reopen trigger |", "").replace(" Lands in |", ""),
            EXAMPLE_ROW.removesuffix(" | skill x |").removesuffix(" |") + " |",
        ),
        (
            "one column renamed and one missing",
            HEADER.replace("| Kit status |", "| State |").replace(" Lands in |", ""),
            EXAMPLE_ROW.removesuffix(" skill x |"),
        ),
        (
            "a zero-width space in every header cell",
            with_zero_width(HEADER),
            EXAMPLE_ROW,
        ),
        (
            "every header cell in bold",
            "|" + "|".join(f" **{c}** " for c in f_cells(HEADER)) + "|",
            EXAMPLE_ROW,
        ),
        (
            "every header cell in an HTML bold tag",
            "|" + "|".join(f" <b>{c}</b> " for c in f_cells(HEADER)) + "|",
            EXAMPLE_ROW,
        ),
        (
            "every header cell in an HTML code tag",
            "|" + "|".join(f" <code>{c}</code> " for c in f_cells(HEADER)) + "|",
            EXAMPLE_ROW,
        ),
    ],
)
def test_a_second_table_like_the_catalogue_is_a_problem_never_skipped(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, header: str, row: str
) -> None:
    text = f_cat(after=second_table(header, row))
    result = check(capsys, in_tmp, text)
    assert result.code == 1, f"{case}: {result.out}"
    assert result.rules() == [("-", "table")], f"{case}: {result.out}"
    assert result.problem_lines()[0].startswith(
        f"cat.md:{last_line_of(text, header)}: "
    ), result.out
    assert ", 8 rows" in result.err, result.err


def test_a_second_catalogue_behind_invisible_characters_is_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hidden = "\n".join(ZERO_WIDTH + line for line in (HEADER, SEPARATOR, EXAMPLE_ROW))
    text = f_cat(after=hidden)
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    assert {rule for _, rule in result.rules()} == {"table"}, result.out
    assert any(
        "second table with the catalogue header" in line
        for line in result.problem_lines()
    ), result.out


def test_a_malformed_pin_beside_a_broken_row_exits_2(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    changes = {"A.08": {"Kit status": "have", "Action": "adopt", "Lands in": "skill:w"}}
    result = check(capsys, in_tmp, f_cat(changes, source_pin="abc123"))
    assert result.code == 2
    assert any("Source pin 'abc123'" in line for line in result.cannot_measure())
    assert ("A.08", "rule 1") in result.rules()


def test_a_file_that_cannot_be_read_exits_2(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (in_tmp / "bad.md").write_bytes(b"# Catalogue\n\xff\xfe\n")
    (in_tmp / "folder.md").mkdir()
    for name in ("absent.md", "bad.md", "folder.md", "n" * 300 + ".md"):
        result = run(capsys, ["--stage", "verdicts", name])
        assert result.code == 2, name
        assert any("could not be read" in line for line in result.cannot_measure()), (
            name
        )


def test_an_unforeseen_error_is_cannot_measure_never_a_traceback(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    write(in_tmp, "cat.md", f_cat())

    def stops(_options: object) -> object:
        raise ValueError("planted")

    # Replaced to prove the guard bites: main() turns any exception into exit 2.
    monkeypatch.setattr(_checker, "run", stops)
    result = run(capsys, ["--stage", "verdicts", "cat.md"])
    assert result.code == 2
    assert any("ValueError: planted" in line for line in result.cannot_measure())


# ---------------------------------------------------------------------------------------------
# Strict reading: a line inside a table never drops the rows after it.


def rows_with(index: int, *lines: str, drop: bool = False) -> list[str]:
    """F-CAT's rows with `lines` inserted before row `index`, or replacing it with `drop`."""
    rows = f_rows()
    return [*rows[:index], *lines, *rows[index + (1 if drop else 0) :]]


def without_leading_pipe(line: str) -> str:
    return line.removeprefix("| ")


@pytest.mark.parametrize(
    ("case", "rows"),
    [
        ("a blank line", rows_with(4, "")),
        ("a line of spaces", rows_with(4, "   ")),
        ("a comment", rows_with(4, "<!-- reviewed up to here -->")),
        (
            "a row without its leading pipe",
            rows_with(4, without_leading_pipe(F_ROWS[4]), drop=True),
        ),
        (
            "a last cell wrapped onto the next line",
            rows_with(
                4,
                F_ROWS[4].removesuffix(" installs it |"),
                "installs it |",
                drop=True,
            ),
        ),
    ],
)
def test_rows_cut_off_from_the_table_are_each_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, rows: list[str]
) -> None:
    text = f_cat(rows=rows)
    result = check(capsys, in_tmp, text)
    assert result.code == 1, f"{case}: {result.out}"
    tabled = {
        int(line.split(":")[1])
        for line in result.problem_lines()
        if line.split(": ")[2] == "table"
    }
    # Every row after the cut is named by its line; none is dropped in silence.
    for row_id in ("A.06", "A.07", "A.08"):
        assert line_of(text, f"| {row_id} |") in tabled, f"{case}: {result.out}"
    assert ", 4 rows" in result.err or ", 5 rows" in result.err


def test_a_last_row_without_its_leading_pipe_is_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f_cat(rows=rows_with(7, without_leading_pipe(F_ROWS[7]), drop=True))
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    assert result.rules() == [("-", "table")], result.out
    assert result.problem_lines()[0].startswith(f"cat.md:{line_of(text, 'A.08 |')}:")


# A line that opens with an inline tag and goes on is no HTML block (CommonMark 4.6): a renderer
# shows it as one more row. An HTML block start, or a tag alone on its line, ends the table.
@pytest.mark.parametrize(
    "line",
    [
        "<b>B.09</b> | a | rule | hook | p | hooks/guard.sh:3 | B2 | n/a | | adopt | r | | |",
        "<br> and the tail of the last cell",
    ],
)
def test_a_line_opening_with_an_inline_tag_after_a_table_is_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    text = f_cat(rows=[*F_ROWS, line])
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    assert result.rules() == [("-", "table")], result.out
    assert result.problem_lines()[0].startswith(f"cat.md:{line_of(text, line)}:")


@pytest.mark.parametrize(
    "line", ["<!-- reviewed up to here -->", "<div>", "<details>", "<br>", "</div>"]
)
def test_an_html_block_after_a_table_ends_it(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    result = check(capsys, in_tmp, f_cat(rows=[*F_ROWS, line]))
    assert result.code == 0, result.out


# A line indented four or more columns after a blank line is an indented code block, so a row
# shown there is an example, never a table line.
@pytest.mark.parametrize("indent", ["    ", "\t", "      "])
def test_an_indented_code_block_is_code_not_a_table(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], indent: str
) -> None:
    example = "\n".join(
        ["An example row:", "", f"{indent}| A.99 | x |", f"{indent}| A.98 | y |"]
    )
    result = check(capsys, in_tmp, f_cat(after=example))
    assert result.code == 0, result.out
    assert ", 8 rows" in result.err


# A table indented four columns is a table inside a list item and code at the left margin, and a
# table in a blockquote is a table too. The checker reads neither as one of its tables, so it fails
# closed: an indented or quoted table whose header is, or could be, one it reads, and an indented or
# quoted line with as many cells as such a header, are each a `table` problem naming the line.
TAB = chr(9)
NESTED_TABLE = (HEADER, SEPARATOR, EXAMPLE_ROW)
RENAMED_HEADER = HEADER.replace("| Kit status |", "| Status |").replace(
    "| Kit evidence |", "| Evidence |"
)
RENAMED_TABLE = (RENAMED_HEADER, SEPARATOR, EXAMPLE_ROW)


def in_item(marker: str, indent: str, lines: Sequence[str]) -> str:
    """`lines` under a list item, indented, after the item's blank line."""
    head = ["## Late additions", "", f"{marker} Rows found late:", ""]
    return "\n".join([*head, *(indent + line for line in lines)])


def in_quote(lines: Sequence[str]) -> str:
    head = ["## Late additions", "", "> Rows found late:", ">"]
    return "\n".join([*head, *("> " + line for line in lines)])


def in_four(lines: Sequence[str]) -> list[str]:
    """`lines` indented four spaces, as a list item's content."""
    return ["    " + line for line in lines]


@pytest.mark.parametrize(
    ("case", "text", "needle"),
    [
        (
            "a '1.' item, four spaces",
            f_cat(after=in_item("1.", "    ", NESTED_TABLE)),
            HEADER,
        ),
        (
            "a '-' item, four spaces",
            f_cat(after=in_item("-", "    ", NESTED_TABLE)),
            HEADER,
        ),
        ("a '-' item, one tab", f_cat(after=in_item("-", TAB, NESTED_TABLE)), HEADER),
        (
            "a '1.' item, two columns renamed",
            f_cat(after=in_item("1.", "    ", RENAMED_TABLE)),
            RENAMED_HEADER,
        ),
        (
            "an item inside an item, eight spaces",
            f_cat(
                after=in_item("1.", "    ", ["- deeper:", ""])
                + "\n"
                + "\n".join("        " + line for line in NESTED_TABLE)
            ),
            HEADER,
        ),
        ("a blockquote", f_cat(after=in_quote(NESTED_TABLE)), HEADER),
        (
            "a blockquote, two columns renamed",
            f_cat(after=in_quote(RENAMED_TABLE)),
            RENAMED_HEADER,
        ),
        # Three spaces are inside the item's content too, and read at the margin.
        (
            "a '1.' item, three spaces",
            f_cat(after=in_item("1.", "   ", NESTED_TABLE)),
            HEADER,
        ),
        (
            "a row of the catalogue's width in an item, with no header",
            f_cat(after=in_item("1.", "    ", [EXAMPLE_ROW])),
            EXAMPLE_ROW,
        ),
        (
            "a row of the catalogue's width in a blockquote, with no header",
            f_cat(after="> " + EXAMPLE_ROW),
            EXAMPLE_ROW,
        ),
        (
            "a row of the catalogue's width indented right after the table",
            f_cat(rows=[*F_ROWS, "    " + EXAMPLE_ROW]),
            EXAMPLE_ROW,
        ),
    ],
)
def test_a_table_in_a_list_item_or_a_quote_is_a_problem_never_skipped(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, text: str, needle: str
) -> None:
    result = check(capsys, in_tmp, text)
    assert result.code == 1, f"{case}: {result.out}"
    problems = result.problem_lines()
    assert len(problems) == 1, f"{case}: {result.out}"
    assert problems[0].split(": ")[2] == "table", problems[0]
    assert problems[0].startswith(f"cat.md:{last_line_of(text, needle)}: "), (
        f"{case}: {problems[0]}"
    )
    assert ", 8 rows" in result.err, result.err


@pytest.mark.parametrize(
    ("case", "text"),
    [
        (
            "a fenced catalogue example in a '10.' item",
            f_cat(
                after="\n".join(
                    ["10. Example:", "", "    ```markdown"]
                    + ["    " + line for line in NESTED_TABLE]
                    + ["    ```"]
                )
            ),
        ),
        (
            "an indented example right after the table",
            f_cat(rows=[*F_ROWS, "    | A.99 | x |"]),
        ),
        (
            "an indented example right after a heading",
            f_cat(after="## Example\n    | A.99 | x |"),
        ),
        (
            "an indented example after a thematic break",
            f_cat(after="***\n    | A.99 | x |"),
        ),
        (
            "an indented example after a closed fence",
            f_cat(after="```\nx\n```\n    | A.99 | x |"),
        ),
        (
            "a quoted table of its own",
            f_cat(after="> | Item | Reason |\n> |---|---|\n> | x | y |"),
        ),
        (
            "a table of its own in an item",
            f_cat(
                after=in_item(
                    "1.", "    ", ["| Item | Reason |", "|---|---|", "| x | y |"]
                )
            ),
        ),
        (
            "an HTML comment holding notes and a table of its own",
            f_cat(
                after="<!--\nreviewed: rows 1 to 8\n\n| a | b |\n|---|---|\n| x | y |\n-->"
            ),
        ),
        (
            "a fenced catalogue example in a two-space list item",
            f_cat(
                after="\n".join(
                    ["- Example:", "", "  ```markdown"]
                    + ["  " + line for line in NESTED_TABLE]
                    + ["  ```"]
                )
            ),
        ),
        # Fenced examples in a blockquote moved to the backstop's tests: one where no list item
        # can hold the quote passes (test_a_fenced_example_every_reading_closes_raises_no_false_
        # alarm); one in a quote inside a list item is a false alarm the backstop accepts
        # (test_where_the_readings_part_the_backstop_fails_closed).
        (
            "an HTML block holding a fence-like line",
            f_cat(after="<div>\n```\n</div>"),
        ),
        (
            "a fenced example holding a fence-like line indented four columns",
            f_cat(after="\n".join(["```markdown", "    ```", *NESTED_TABLE, "```"])),
        ),
        (
            "a details block holding a table of its own",
            f_cat(
                after="<details>\n<summary>Notes</summary>\n\n| Item | Reason |\n|---|---|\n| x | y |\n\n</details>"
            ),
        ),
        (
            "an indented example after a setext heading",
            f_cat(after="Example\n=======\n    | A.99 | x |"),
        ),
        (
            "a quoted field table that holds no pin",
            f_cat(after="> | Field | Value |\n> |---|---|\n> | Window | none |"),
        ),
    ],
)
def test_nested_examples_and_tables_of_their_own_raise_no_false_alarm(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, text: str
) -> None:
    result = check(capsys, in_tmp, text)
    assert result.code == 0, f"{case}: {result.out}"
    assert ", 8 rows" in result.err, f"{case}: {result.err}"


# A fence counts only where a renderer opens one, and it ends with the container that holds it: a
# quote's end, a deeper quote's end, a list item's end (a line indented less than the fence). A
# fence-like line in indented code, in an item's paragraph or in an HTML block opens none. Each
# shape below hid, behind such a line, a table a renderer shows.
@pytest.mark.parametrize(
    ("case", "after"),
    [
        (
            "indented code inside a quote",
            [">     ```", *("> " + line for line in NESTED_TABLE)],
        ),
        (
            "a fence the quote's end closes, in a list item",
            ["- Late rows:", "", "    > ```", "    > note", "", *in_four(NESTED_TABLE)],
        ),
        (
            "a fence-like line in an item's paragraph",
            ["- Late rows:", "", "    Note:", "        ```", *in_four(NESTED_TABLE)],
        ),
        # Were that line a fence, the fenced example's opener would close it, and the example's
        # closer would open a fence that hides the table after it.
        (
            "a fence-like line in an item's paragraph, before a fenced example",
            [
                "- Late rows:",
                "",
                "    Note:",
                "        ```",
                "",
                "    ```",
                "    | A.99 | x |",
                "    ```",
                "",
                *in_four(NESTED_TABLE),
            ],
        ),
        (
            "indented code holding a fence-like line in a list item",
            ["- Late rows:", "", "      ```", *in_four(NESTED_TABLE), "", "      ```"],
        ),
        (
            "a fence in a quote inside a quote",
            ["> > ```", "> > x", *("> " + line for line in NESTED_TABLE)],
        ),
        (
            "a fence the item's end closes",
            [
                "- Example:",
                "",
                "  ```",
                "  x",
                "Text at the margin ends the item.",
                "",
                *NESTED_TABLE,
                "",
                "<div>",
                "```",
                "</div>",
            ],
        ),
        (
            "a fence-like line in an HTML block",
            ["<div>", "```", "</div>", "", *NESTED_TABLE, "", "<div>", "```", "</div>"],
        ),
        (
            "a fence-like line in a pre block that spans a blank line",
            [
                "<pre>",
                "",
                "```",
                "</pre>",
                "",
                *NESTED_TABLE,
                "",
                "<pre>",
                "```",
                "</pre>",
            ],
        ),
        (
            "a fence-like line in an HTML block inside a quote",
            [
                "> <div>",
                "> ```",
                "> </div>",
                ">",
                *("> " + line for line in NESTED_TABLE),
            ],
        ),
    ],
)
def test_a_fence_like_line_never_hides_a_table_a_renderer_shows(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, after: list[str]
) -> None:
    text = f_cat(after="\n".join(after))
    result = check(capsys, in_tmp, text)
    assert result.code == 1, f"{case}: {result.out}"
    assert result.rules() == [("-", "table")], f"{case}: {result.out}"
    assert result.problem_lines()[0].startswith(
        f"cat.md:{last_line_of(text, HEADER)}: "
    ), f"{case}: {result.out}"
    assert ", 8 rows" in result.err, f"{case}: {result.err}"


# ---------------------------------------------------------------------------------------------
# The backstop. Whatever the reading above gets wrong, every line that reads as a table row (it
# starts with '|' once its nesting is stripped and holds two or more, or it belongs to a table
# as GFM builds one) is a line of a table the checker judged, or sits in a fenced block that
# every reading of the list items the checker does not track hides and closes; any other is a
# `table` problem naming the line. The first six shapes each made the checker end a fence a
# renderer keeps, so the renderer's closer opened a fence for the checker that hid the table
# after it.

BACKSTOP = "in no table the checker read"
HIDDEN_TABLE = (HEADER, SEPARATOR, EXAMPLE_ROW)


def at(pad: str, lines: Sequence[str]) -> list[str]:
    """`lines` behind `pad`; a blank line stays blank."""
    return [pad + line if line else "" for line in lines]


def backstop_lines(result: Result) -> list[int]:
    """The line numbers the backstop names, in printed order."""
    return [
        int(line.split(":")[1]) for line in result.problem_lines() if BACKSTOP in line
    ]


def after_lines(text: str, after: Sequence[str], indexes: Sequence[int]) -> list[int]:
    """The file's line numbers of the given lines of `after`, the last lines of `text`."""
    start = len(text.splitlines()) - len(after) + 1
    return [start + index for index in indexes]


@pytest.mark.parametrize(
    ("case", "after", "named"),
    [
        (
            "a margin fence at 3 holding a line at 0",
            ["   ```", "x", "   ```", *at("   ", HIDDEN_TABLE), "", "Done."],
            [3, 4, 5],
        ),
        (
            "a closer-shaped line at 6 inside a fence opened at 3",
            [
                "   ```",
                "   code",
                "      ```",
                "   more",
                "  ```",
                *at("  ", HIDDEN_TABLE),
                "",
                "Done.",
            ],
            [5, 6, 7],
        ),
        (
            "a tag line inside a paragraph, then a fence across a blank line",
            [
                "Some text",
                "<span>",
                "```",
                "code",
                "",
                "  ```",
                *at("  ", HIDDEN_TABLE),
                "",
                "Done.",
            ],
            [6, 7, 8],
        ),
        (
            "the first shape inside a blockquote",
            at("> ", ["  ```", "x", "  ```", *at("  ", HIDDEN_TABLE), "", "Done."]),
            [3, 4, 5],
        ),
        # In a quote, a fence-like line three columns past the markers still closes the fence,
        # so the quoted table after it shows; were it no closer, the fence would run on to the
        # line at 0 and hide the table.
        (
            "a closer at 3 inside a quoted fence opened at 1, after a line at 4",
            at(
                "> ",
                [
                    " ```",
                    "    ```",
                    "   ```",
                    *at("   ", HIDDEN_TABLE),
                    "   ```",
                    "```",
                ],
            ),
            [3, 4, 5],
        ),
        # In a quote, a fence-like line four columns past the markers closes no fence, so the
        # real closer follows and the quoted table after it shows; were the line at 4 a
        # closer, the real one would open a fence hiding the table.
        (
            "a closer-shaped line at 4 inside a quoted fence opened at 1",
            at("> ", [" ```", "    ```", "```", *HIDDEN_TABLE, "```"]),
            [3, 4, 5],
        ),
        (
            "the first shape in a list item, the fence at 5 holding a line at 4",
            [
                "- Notes:",
                "",
                "     ```",
                "    x",
                "     ```",
                *at("     ", HIDDEN_TABLE),
                "",
                "    Done.",
            ],
            [5, 6, 7],
        ),
        (
            "a numbered step's fence at 3 holding a command at 0",
            [
                "Steps:",
                "",
                "   ```sh",
                "uv run check.py",
                "   ```",
                "",
                *at("   ", HIDDEN_TABLE),
                "",
                "That is all.",
            ],
            [6, 7, 8],
        ),
        (
            "a table written without its outer pipes",
            [line.strip().strip("|") for line in HIDDEN_TABLE],
            [0, 1, 2],
        ),
        ("a row behind a list marker", ["- " + EXAMPLE_ROW], [0]),
        # Two unescaped pipes make a row: a pin line behind a list marker is one.
        ("a two-pipe row behind a list marker", ["- | Source pin | def5678"], [0]),
        # A table as GFM builds one needs no outer pipes, and its rows of two columns hold one.
        (
            "a two-column table without its outer pipes",
            ["Field | Value", "--- | ---", "Source pin | def5678"],
            [0, 1, 2],
        ),
        ("a quoted row behind a no-break space", [chr(0xA0) + "> " + EXAMPLE_ROW], [0]),
        # A renderer starts an HTML block at the tag (a quoted value may hold a '>'), so the
        # fence-like line under it opens nothing and the table after it shows; the reading above
        # misses that tag and hides the table in a fence.
        (
            "a fence-like line in an HTML block whose tag's quoted value holds a '>'",
            ['<a title="x>y">', "```", "", "| a | b | c |", "|---|---|---|", "", "```"],
            [3, 4],
        ),
        # A '10.' item's content starts at 4, so the line at 2 ends it and opens a fence at the
        # margin, which the line at 0 closes; were that line at 2 a closer, the one at 0 would
        # open a fence hiding the table.
        (
            "a fence on a '10.' item's line, then a fence-like line at 2",
            ["10. ```", "    code", "  ```", "x", "```", *HIDDEN_TABLE, "", "```"],
            [5, 6, 7],
        ),
        # In an item whose content starts at 2, a fence at 4 holds a closer-shaped line at 6, so
        # the real closer follows and the item's table after it shows; were the line at 6 a
        # closer, the real one would open a fence hiding the table.
        (
            "a closer-shaped line at 6 inside a list item's fence at 4",
            [
                "- Notes:",
                "",
                "    ```",
                "      ```",
                "",
                "    ```",
                "    | a | b | c |",
                "    |---|---|---|",
                "    ```",
            ],
            [6, 7],
        ),
    ],
)
def test_a_table_line_no_reading_places_is_named(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    after: list[str],
    named: list[int],
) -> None:
    text = f_cat(after="\n".join(after))
    result = check(capsys, in_tmp, text)
    assert result.code == 1, f"{case}: {result.out}"
    assert backstop_lines(result) == after_lines(text, after, named), (
        f"{case}: {result.out}"
    )
    assert all(
        rule == "table"
        for line in result.problem_lines()
        if BACKSTOP in line
        for rule in [line.split(": ")[2]]
    ), f"{case}: {result.out}"
    assert ", 8 rows" in result.err, f"{case}: {result.err}"


# A fenced block counts only where every reading closes it: at the margin, or at 2 or 3 columns
# with every line at or right of its opener (a list item's content, or the margin), or, after a
# blank line, at 4 or more (a list item's fence, or indented code) closed at its own column.
@pytest.mark.parametrize(
    ("case", "after"),
    [
        (
            "a shell pipeline in a fence at the margin",
            ["```sh", "cat a | sort | uniq -c", "```"],
        ),
        (
            "a catalogue example in a fence at 3 in an ordered item",
            ["1. Example:", "", "   ```markdown", *at("   ", HIDDEN_TABLE), "   ```"],
        ),
        (
            "a tilde fence holding a backtick line",
            ["~~~", "```", "| a | b | c |", "~~~"],
        ),
        (
            "a fence at 4 after a blank line in a '10.' item",
            ["10. Example:", "", "    ```", "    | a | b | c |", "    ```"],
        ),
        # The fence-like line in the item's paragraph opens nothing a reading can rule out, so
        # nothing is fenced until the margin settles it; the fence after that counts again.
        (
            "a fence at the margin after a fence-like line in an item's paragraph",
            [
                "- Note:",
                "    Text:",
                "        ```",
                "",
                "Back at the margin.",
                "",
                "```",
                "| a | b | c |",
                "```",
            ],
        ),
        # Pipes that start no row and head no table: an area file's card and its claim check.
        (
            "a hook matcher in inline code in a card",
            [
                "- **Solution:** a pre-command hook; its matcher",
                "  is `Edit|Write|Bash`.",
            ],
        ),
        (
            "a cited line quoted in indented code in a list item",
            ["1. **Weak evidence:** its line:", "", '       docs/c.md:2: "a | b | c"'],
        ),
        ("a block tag then text", ["<div>B.09 | b | rule | hook |</div>"]),
        (
            "a list item whose second pipe is escaped",
            ["- | one pipe \\| and an escaped one"],
        ),
        # Behind a list marker, a line holding a single pipe reads as no table row.
        ("a list item that opens with one pipe", ["- | one pipe, no row"]),
        (
            "a comment closed on its line, then a fenced example",
            ["<!-- generated -->", "", "```", "| a | b | c |", "```"],
        ),
        # A blockquote whose markers stand where no list item can hold them proves its fence.
        ("a fenced example in a blockquote", ["> ```", "> | a | b | c |", "> ```"]),
        (
            "a fenced catalogue example in a blockquote",
            ["> ```markdown", *at("> ", HIDDEN_TABLE), "> ```"],
        ),
        (
            "a fenced catalogue example in a quote inside a quote",
            ["> > ```markdown", *at("> > ", HIDDEN_TABLE), "> > ```"],
        ),
    ],
)
def test_a_fenced_example_every_reading_closes_raises_no_false_alarm(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, after: list[str]
) -> None:
    result = check(capsys, in_tmp, f_cat(after="\n".join(after)))
    assert result.code == 0, f"{case}: {result.out}"
    assert ", 8 rows" in result.err, f"{case}: {result.err}"


# A block tag right after the table ends it for a renderer, so the line is no row of it.
def test_a_block_tag_right_after_the_table_ends_it_for_the_backstop_too(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [*F_ROWS, "<div>B.09 | b | n/a | adopt |</div>"]
    result = check(capsys, in_tmp, f_cat(rows=rows))
    assert result.code == 0, result.out
    assert ", 8 rows" in result.err, result.err


# Where the readings part, the backstop fails closed: these files render cleanly, and each named
# line is an accepted false alarm (a fence whose line sits left of its opener, after which no
# fence counts to the end of the file; a fence in a quote a list item may hold, or one its
# quote's end cuts off unclosed).
@pytest.mark.parametrize(
    ("case", "after", "named"),
    [
        (
            "a fence after a margin fence at 3 holding a line at 0",
            ["   ```", "x", "   ```", "Text.", "", "```", "| a | b | c |", "```"],
            [6],
        ),
        (
            "a fenced example in a quote two columns in",
            ["  > ```", "  > | a | b | c |", "  > ```"],
            [1],
        ),
        (
            "a fence in a blockquote that its quote's end cuts off, then one at the margin",
            ["> ```", "> | a | b | c |", "", "```", "| x | y | z |", "```"],
            [1],
        ),
        (
            "a fence after a list item's fence at 5 holding a line at 4",
            [
                "- Notes:",
                "",
                "     ```",
                "    x",
                "     ```",
                "",
                "     ```text",
                "     | a | b | c |",
                "     ```",
            ],
            [7],
        ),
        (
            "a fenced catalogue example in a quote inside a list item",
            [
                "- Example:",
                "",
                "    > ```markdown",
                *at("    > ", HIDDEN_TABLE),
                "    > ```",
            ],
            [3, 4, 5],
        ),
    ],
)
def test_where_the_readings_part_the_backstop_fails_closed(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    after: list[str],
    named: list[int],
) -> None:
    text = f_cat(after="\n".join(after))
    result = check(capsys, in_tmp, text)
    assert result.code == 1, f"{case}: {result.out}"
    assert backstop_lines(result) == after_lines(text, after, named), (
        f"{case}: {result.out}"
    )


# CommonMark closes a comment on its opening line when that line holds `-->`, so `<!-->` and
# `<!--->` are whole comments and hide nothing after them.
@pytest.mark.parametrize(
    ("before", "after"),
    [("<!-->", ""), ("<!--->", "<!-- end -->"), ("<!-->", "<!-- generated -->")],
)
def test_a_comment_closed_on_its_own_line_hides_nothing_after_it(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], before: str, after: str
) -> None:
    result = check(capsys, in_tmp, f_cat(before=before, after=after))
    assert result.code == 0, f"{before} {after}: {result.out}"
    assert ", 8 rows" in result.err, result.err


# A comment opened in a list item's content runs to its `-->` and renders as nothing, even when the
# item's table under it is indented less than the `<!--`; the table is never read as data.
def test_a_comment_opened_in_a_list_item_hides_its_table_as_a_renderer_does(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f_cat(
        before="- Rows:\n\n    <!--",
        header="  " + HEADER,
        separator="  " + SEPARATOR,
        rows=["  " + row for row in F_ROWS],
        after="  -->",
    )
    result = check(capsys, in_tmp, text)
    assert result.code == 2, result.out
    said = f"the table at line {line_of(text, HEADER)} is in an HTML comment"
    assert any(
        "no table with the catalogue header" in line and said in line
        for line in result.cannot_measure()
    ), result.out


# A second pins table is ambiguous wherever it sits: a reader sees two Source pins and cannot tell
# which one the rows cite. In a quote, a list item or a comment it stops the run as at the margin.
PINS_AGAIN = (
    "| Field | Value |",
    "|---|---|",
    "| Source pin | def5678 |",
    "| Target pin | 89abcdef |",
)


@pytest.mark.parametrize(
    ("case", "after", "where"),
    [
        ("at the margin", "\n".join(PINS_AGAIN), ""),
        (
            "in a blockquote",
            "\n".join("> " + line for line in PINS_AGAIN),
            "in a blockquote",
        ),
        (
            "in a list item",
            "- Older pins:\n\n" + "\n".join(in_four(PINS_AGAIN)),
            "indented four or more columns",
        ),
        (
            "in an HTML comment",
            "<!--\n" + "\n".join(PINS_AGAIN) + "\n-->",
            "in an HTML comment",
        ),
    ],
)
def test_a_second_pins_table_anywhere_stops_the_run(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, after: str, where: str
) -> None:
    text = f_cat(after=after)
    result = check(capsys, in_tmp, text)
    assert result.code == 2, f"{case}: {result.out}"
    second = last_line_of(text, "| Field | Value |")
    assert any(
        "two Field | Value tables hold pins" in line
        and str(second) in line
        and where in line
        for line in result.cannot_measure()
    ), f"{case}: {result.out}"


def test_pins_found_only_in_a_quote_are_named_where_they_sit(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    after = "\n".join("> " + line for line in PINS_AGAIN)
    text = f_cat(source_pin=None, target_pin=None, after=after)
    result = check(capsys, in_tmp, text)
    assert result.code == 2, result.out
    said = f"line {last_line_of(text, '| Field | Value |')} is in a blockquote"
    assert any(
        "Source pin is missing" in line and said in line
        for line in result.cannot_measure()
    ), result.out


# An HTML comment (CommonMark HTML block 2, from `<!--` to the line holding `-->`) renders as
# nothing, so a table in it is never read as data; one that is or could be a table the checker
# reads, or a line of its width, is a `table` problem naming its line.
def test_a_table_in_an_html_comment_is_never_read_as_data(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hidden = f_cat(before="<!--", after="-->")
    result = check(capsys, in_tmp, hidden)
    assert result.code == 2, result.out
    # With nothing it can check, the exit-2 line names where the table it did not read sits.
    said = f"the table at line {line_of(hidden, HEADER)} is in an HTML comment"
    assert any(
        "no table with the catalogue header" in line and said in line
        for line in result.cannot_measure()
    ), result.out
    stale = f_cat(after="<!--\n" + second_table(HEADER) + "\n-->")
    copied = check(capsys, in_tmp, stale)
    assert copied.code == 1, copied.out
    assert copied.rules() == [("-", "table")], copied.out
    assert copied.problem_lines()[0].startswith(
        f"cat.md:{last_line_of(stale, HEADER)}: "
    ), copied.out
    assert ", 8 rows" in copied.err, copied.err
    row = f_cat(after="<!-- a row found late:\n" + EXAMPLE_ROW + "\n-->")
    late = check(capsys, in_tmp, row)
    assert late.code == 1, late.out
    assert late.rules() == [("Z.01", "table")], late.out


def test_a_plan_table_in_a_list_item_or_a_quote_is_a_problem_never_skipped(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    late = "| 9 | s | 9 | XL | maybe | x | A.06 |"
    nested = in_item("1.", "    ", [SUGGESTIONS_HEADER, SUGGESTIONS_SEPARATOR, late])
    plan_text = f_plan() + "\n" + nested + "\n"
    write(in_tmp, "plan.md", plan_text)
    result = check(capsys, in_tmp, f_cat(), "--plan", "plan.md")
    assert result.code == 1, result.out
    assert result.rules() == [("-", "table")], result.out
    assert result.problem_lines()[0].startswith(
        f"plan.md:{last_line_of(plan_text, SUGGESTIONS_HEADER)}: "
    ), result.out
    item = "| project/b | replace | AGENTS.md:3 | - | A.08 |"
    quoted = in_quote([LOCAL_HEADER, LOCAL_SEPARATOR, item])
    onboard_text = onboard_plan() + "\n" + quoted + "\n"
    onboarded = onboard(capsys, in_tmp, plan_text=onboard_text)
    assert onboarded.code == 1, onboarded.out
    assert onboarded.rules() == [("-", "table")], onboarded.out
    assert onboarded.problem_lines()[0].startswith(
        f"plan.md:{last_line_of(onboard_text, LOCAL_HEADER)}: "
    ), onboarded.out


# Characters nobody sees in front of a `|`: a zero-width space, a word joiner, a byte-order mark,
# a bidirectional mark, a soft hyphen, a variation selector and a Hangul filler.
INVISIBLE = ("\u200b", "\u2060", "\ufeff", "\u200e", "\u00ad", "\ufe0f", "\u3164")


# A space other than a space or a tab (a no-break space, an ideographic space, a line separator)
# is no indentation to a renderer, so it is named as well; built with chr(), never written literally.
UNICODE_SPACES = (chr(0x00A0), chr(0x3000), chr(0x2028))


@pytest.mark.parametrize("invisible", INVISIBLE + UNICODE_SPACES)
def test_a_row_behind_an_invisible_character_is_read_and_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], invisible: str
) -> None:
    rows = f_rows({"A.06": {"Action": "adapt", "Lands in": "skill:v"}})
    rows[5] = invisible + rows[5]
    text = f_cat(rows=rows)
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    # The row is read as a reader sees it, and what stands in front of its pipe is named.
    assert ", 8 rows" in result.err, result.err
    assert sorted(result.rules()) == [("A.06", "rule 2"), ("A.06", "table")], result.out


@pytest.mark.parametrize("separator", ["\u2028", "\u0085", "\f"])
def test_a_unicode_separator_inside_a_cell_keeps_the_row_whole(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], separator: str
) -> None:
    changes = {
        "A.05": {"Reason": f"r5{separator}continued"},
        "A.06": {"Action": "adapt", "Lands in": "skill:v"},
    }
    result = check(capsys, in_tmp, f_cat(changes))
    assert result.code == 1, result.out
    assert ", 8 rows" in result.err
    assert result.rules() == [("A.06", "rule 2")], result.out


def test_a_carriage_return_inside_a_row_ends_the_line(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = check(capsys, in_tmp, f_cat({"A.05": {"Reason": "r5\rcontinued"}}))
    assert result.code == 1, result.out
    assert ("-", "table") in result.rules()


def test_a_delimiter_row_shorter_than_its_header_is_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f_cat(separator="|" + "---|" * 12)
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    assert result.rules() == [("-", "table")]
    # The catalogue's delimiter row is the last line holding one (the pins' table comes first).
    assert result.problem_lines()[0].startswith(
        f"cat.md:{last_line_of(text, '|---|')}:"
    )


def test_a_card_table_with_no_delimiter_row_is_named_line_by_line(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    card = "\n".join(["| Field | Value |", "| Problem | p |", "| Forces | f |"])
    text = f_cat(after=card)
    result = check(capsys, in_tmp, text)
    assert result.code == 1, result.out
    assert result.rules() == [
        ("Field", "table"),
        ("Problem", "table"),
        ("Forces", "table"),
    ]
    plan_text = (
        f_plan() + "\n" + "\n".join([LOCAL_HEADER, F_ONB_ITEMS[0].line()]) + "\n"
    )
    write(in_tmp, "plan.md", plan_text)
    plain = check(capsys, in_tmp, f_cat(), "--plan", "plan.md")
    assert plain.code == 1, plain.out
    assert ("Local item", "table") in plain.rules()


def test_a_valid_file_with_every_tolerated_shape_passes(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    changes = {
        "A.01": {"Source evidence": 'hooks/guard.sh:3; quote:"a short; quoted line"'},
        "A.08": {"Id": "A.100"},
    }
    rows = f_rows(changes)
    rows[3] = rows[3].removesuffix(" |")  # a last cell with no closing pipe
    fenced = "\n".join(["```markdown", HEADER, SEPARATOR, EXAMPLE_ROW, "```"])
    aligned = "|:---|---:|:---:|" + "---|" * 10
    text = f_cat(rows=rows, before=fenced, separator=aligned)
    data = "\r\n".join(f"{line}  " for line in text.split("\n")).encode("utf-8")
    (in_tmp / "cat.md").write_bytes(b"\xef\xbb\xbf" + data)
    result = run(capsys, ["--stage", "verdicts", "cat.md"])
    assert result.code == 0, result.out
    assert ", 8 rows" in result.err


# Fences follow CommonMark: a closing fence repeats the opener's character at least as many
# times and holds nothing else; a backtick opener's info string holds no backtick.
@pytest.mark.parametrize(
    ("case", "before"),
    [
        (
            "a four-backtick fence quoting a three-backtick example",
            "\n".join(
                [
                    "````markdown",
                    "```markdown",
                    HEADER,
                    SEPARATOR,
                    EXAMPLE_ROW,
                    "```",
                    "````",
                ]
            ),
        ),
        ("a line opening with an inline code span", "```A.01``` is the row below"),
        ("a tilde fence", "\n".join(["~~~", HEADER, SEPARATOR, EXAMPLE_ROW, "~~~"])),
        (
            "an info string inside a fence",
            "\n".join(["```", "```python", HEADER, SEPARATOR, EXAMPLE_ROW, "```"]),
        ),
        (
            "a shorter fence inside a longer one",
            "\n".join(["````", HEADER, SEPARATOR, EXAMPLE_ROW, "```", "````"]),
        ),
    ],
)
def test_fenced_examples_are_ignored_and_the_real_table_is_read(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, before: str
) -> None:
    result = check(capsys, in_tmp, f_cat(before=before))
    assert result.code == 0, f"{case}: {result.out}"
    assert ", 8 rows" in result.err, case


def test_an_inline_span_then_a_fenced_example_never_hides_the_real_table(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = "\n".join(
        ["```A.01``` opens no fence", "", "```", HEADER, SEPARATOR, EXAMPLE_ROW, "```"]
    )
    changes = {"A.06": {"Action": "adapt", "Lands in": "skill:v"}}
    result = check(capsys, in_tmp, f_cat(changes, before=before))
    assert result.code == 1, result.out
    assert ", 8 rows" in result.err
    assert result.rules() == [("A.06", "rule 2")]


def test_an_area_file_with_cards_and_claims_reads_only_its_catalogue(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    others = "\n".join(
        [
            "## Cards",
            "",
            "| Field | Value |",
            "|---|---|",
            "| Problem | p |",
            "",
            "## Inherited claims",
            "",
            "| Claim | Verdict |",
            "|---|---|",
            "| c1 | refuted |",
        ]
    )
    result = check(capsys, in_tmp, f_cat(after=others))
    assert result.code == 0, result.out
    assert ", 8 rows" in result.err


# ---------------------------------------------------------------------------------------------
# Path citations resolve against the pinned trees.


def test_the_trees_resolve_at_their_last_lines(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = f_trees(in_tmp)
    roots = ("--source-root", source, "--target-root", target)
    clean = check(capsys, in_tmp, f_cat(), *roots)
    assert clean.code == 0, clean.out
    assert "no --source-root" not in clean.out
    assert "at the header's pins" in clean.out
    text = f_cat({"A.01": {"Source evidence": "hooks/guard.sh:4"}})
    past_end = check(capsys, in_tmp, text, *roots)
    assert past_end.code == 1
    assert past_end.rules() == [("A.01", "resolution")]
    assert "line 4 is past the end of hooks/guard.sh (3 lines)" in past_end.out
    write(in_tmp / source, "ci.yml", "".join(f"line {n}\n" for n in range(1, 9)))
    cut = check(capsys, in_tmp, f_cat(), *roots)
    assert cut.code == 1
    assert cut.rules() == [("A.02", "resolution")]
    assert "line 9 is past the end of ci.yml (8 lines)" in cut.out
    write(in_tmp / source, "ci.yml", "".join(f"line {n}\n" for n in range(1, 10)))
    (in_tmp / target / "plugins" / "x" / "SKILL.md").unlink()
    gone = check(capsys, in_tmp, f_cat(), *roots)
    assert gone.code == 1
    assert gone.rules() == [("A.01", "resolution")]
    assert "plugins/x/SKILL.md is not a file under --target-root" in gone.out
    missing_root = check(capsys, in_tmp, f_cat(), "--source-root", "no-such-folder")
    assert missing_root.code == 2
    assert any("no-such-folder" in line for line in missing_root.cannot_measure())


def test_a_citation_in_another_case_than_the_tree_is_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = f_trees(in_tmp)
    text = f_cat({"A.01": {"Kit evidence": "plugins/X/SKILL.md:10"}})
    result = check(
        capsys, in_tmp, text, "--source-root", source, "--target-root", target
    )
    # A case-insensitive file system finds the file under the wrong case; git and Linux do not.
    assert result.code == 1, result.out
    assert result.rules() == [("A.01", "resolution")]


def test_a_link_that_leaves_the_root_is_not_resolved(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = f_trees(in_tmp)
    write(in_tmp, "outside.txt", "secret\n")
    try:
        (in_tmp / source / "hooks" / "link.sh").symlink_to(in_tmp / "outside.txt")
    except OSError:
        pytest.skip("this system does not let the test make a symbolic link")
    text = f_cat({"A.01": {"Source evidence": "hooks/link.sh:1"}})
    result = check(
        capsys, in_tmp, text, "--source-root", source, "--target-root", target
    )
    assert result.code == 1
    assert result.rules() == [("A.01", "resolution")]
    assert "hooks/link.sh resolves outside --source-root" in result.out


def test_a_citation_the_checker_cannot_resolve_exits_2(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = f_trees(in_tmp)
    roots = ("--source-root", source, "--target-root", target)
    long_name = check(
        capsys,
        in_tmp,
        f_cat({"A.01": {"Source evidence": "n" * 300 + ".sh:1"}}),
        *roots,
    )
    assert long_name.code == 2, long_name.out
    assert any("n" * 300 in line for line in long_name.cannot_measure())
    try:
        (in_tmp / source / "hooks" / "a").symlink_to("b")
        (in_tmp / source / "hooks" / "b").symlink_to("a")
    except OSError:
        pytest.skip("this system does not let the test make a symbolic link")
    loop = check(
        capsys, in_tmp, f_cat({"A.01": {"Source evidence": "hooks/a:1"}}), *roots
    )
    assert loop.code == 2, loop.out
    assert any("hooks/a" in line for line in loop.cannot_measure())


# ---------------------------------------------------------------------------------------------
# Every planning row is in a suggestion, and the plan's cells hold their vocabularies.


def test_the_plan_covers_the_five_planning_rows(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f_cat()
    write(in_tmp, "plan.md", f_plan())
    result = check(capsys, in_tmp, text, "--plan", "plan.md")
    assert result.code == 0, result.out
    assert "planning rows: 5, in suggestions: 5" in result.out
    assert "tier: 1=1, 2=1, 3=0, M=1, other=0, empty=0 (of 3 suggestions)" in result.out
    assert "cost: S=1, M=1, L=1, other=0, empty=0 (of 3 suggestions)" in result.out
    assert (
        f"read: plan.md, {len(f_plan().splitlines())} lines, 3 suggestions"
        in result.err
    )
    write(in_tmp, "plan.md", f_plan([P_OK[0], P_OK[2]]))
    without_two = run(capsys, ["--stage", "verdicts", "cat.md", "--plan", "plan.md"])
    assert without_two.code == 1
    assert "planning rows: 5, in suggestions: 4" in without_two.out
    assert without_two.rules() == [("A.03", "plan coverage")]
    assert without_two.problem_lines()[0].startswith(
        f"cat.md:{line_of(text, '| A.03 |')}:"
    )


def p_ok_with(index: int, **change: str) -> list[Suggestion]:
    rows = list(P_OK)
    rows[index] = replace(rows[index], **change)
    return rows


@pytest.mark.parametrize(
    ("suggestions", "planted", "rule"),
    [
        (p_ok_with(0, origin="A.01, A.02, Z.09"), 0, "plan from"),
        (p_ok_with(0, origin="A.01, A.02, A.07"), 0, "plan from"),
        (p_ok_with(0, origin="A.01, A.02, A.08"), 0, "plan from"),
        ([*P_OK, Suggestion("4", origin="A.01; A.02")], 3, "plan from"),
        ([*P_OK, Suggestion("4", origin="")], 3, "plan from"),
        ([*P_OK, Suggestion("4a", origin="A.01")], 3, "plan vocabulary"),
        (p_ok_with(0, tier="4"), 0, "plan vocabulary"),
        (p_ok_with(0, cost="XL"), 0, "plan vocabulary"),
        (p_ok_with(0, urgent="maybe"), 0, "plan vocabulary"),
        (p_ok_with(2, number="2"), 2, "duplicate suggestion"),
    ],
)
def test_one_change_to_the_plan_is_one_problem(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    suggestions: list[Suggestion],
    planted: int,
    rule: str,
) -> None:
    plan_text = f_plan(suggestions)
    write(in_tmp, "plan.md", plan_text)
    result = check(capsys, in_tmp, f_cat(), "--plan", "plan.md")
    assert result.code == 1, result.out
    label = suggestions[planted].number
    assert result.rules() == [(label, rule)], result.out
    row_line = line_of(plan_text, suggestions[planted].line())
    assert result.problem_lines()[0].startswith(f"plan.md:{row_line}: {label}: {rule}:")


@pytest.mark.parametrize(
    ("case", "plan_text", "said"),
    [
        (
            "no Suggestions table",
            "# Plan\n\nno table\n",
            "no table with the Suggestions header",
        ),
        (
            "only a table close to the Suggestions header",
            f_plan().replace(
                SUGGESTIONS_HEADER, SUGGESTIONS_HEADER.replace("Tier", "Tiers")
            ),
            "is close to it",
        ),
    ],
)
def test_a_plan_the_checker_cannot_read_exits_2(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    plan_text: str,
    said: str,
) -> None:
    write(in_tmp, "plan.md", plan_text)
    result = check(capsys, in_tmp, f_cat(), "--plan", "plan.md")
    assert result.code == 2, f"{case}: {result.out}"
    assert any(said in line for line in result.cannot_measure()), result.out


@pytest.mark.parametrize(
    ("case", "header"),
    [
        ("a second exact header", SUGGESTIONS_HEADER),
        ("a near miss in case", SUGGESTIONS_HEADER.replace("Lands in", "Lands In")),
        ("three columns renamed", "| # | Idea | Tier | Cost | Urgent | Where | From |"),
    ],
)
def test_a_second_table_like_the_suggestions_is_a_problem_never_skipped(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], case: str, header: str
) -> None:
    second = second_table(header, "| 9 | s | 9 | XL | maybe | x | A.06 |")
    plan_text = f_plan() + "\n" + second + "\n"
    write(in_tmp, "plan.md", plan_text)
    result = check(capsys, in_tmp, f_cat(), "--plan", "plan.md")
    assert result.code == 1, f"{case}: {result.out}"
    assert result.rules() == [("-", "table")], f"{case}: {result.out}"
    assert result.problem_lines()[0].startswith(
        f"plan.md:{last_line_of(plan_text, header)}: "
    ), result.out
    assert ", 3 suggestions" in result.err


def test_a_plan_against_an_inventory_exits_2(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(in_tmp, "cat.md", f_cat())
    write(in_tmp, "plan.md", f_plan())
    result = run(capsys, ["--stage", "inventory", "cat.md", "--plan", "plan.md"])
    assert result.code == 2
    assert any(
        "--plan needs --stage verdicts" in line for line in result.cannot_measure()
    )


def test_suggestions_cut_off_by_a_blank_line_are_each_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = plan_lines()
    plan_text = "\n".join([*lines[:-1], "", lines[-1]]) + "\n"
    write(in_tmp, "plan.md", plan_text)
    result = check(capsys, in_tmp, f_cat(), "--plan", "plan.md")
    assert result.code == 1, result.out
    assert ("3", "table") in result.rules()
    assert any(
        line.startswith(f"plan.md:{line_of(plan_text, P_OK[2].line())}: 3: table:")
        for line in result.problem_lines()
    )


# ---------------------------------------------------------------------------------------------
# Every path citation anywhere in the plan resolves, written whole, under a root. The trees hold
# the shared fixture's files and the paths two evaluation runs cited; the shortened forms below
# are the ones those runs' plans held and the checker passed (28 in one plan, 4 in another).

PC_SOURCE_TREE = {**F_SOURCE_TREE, "src/core/FileSystemUtils.ts": 500, "AGENTS.md": 40}
PC_TARGET_TREE = {
    **F_TARGET_TREE,
    "src/kitcli/scaffold.py": 620,
    "src/kitcli/checks.py": 4600,
    "plugins/core/skills/kit-setup/SKILL.md": 150,
    "plugins/core/skills/kit-setup/references/packs-and-hosts.md": 10,
    "plugins/orchestration/skills/orchestrate/SKILL.md": 40,
    "plugins/prior-art/skills/practice-inventory/references/host-surfaces.md": 130,
    ".github/workflows/ci.yaml": 50,
    "AGENTS.md": 520,
}
SCAFFOLD = "src/kitcli/scaffold.py:414-425"
CHECKS = "src/kitcli/checks.py:4583-4593"
FS_UTILS = "src/core/FileSystemUtils.ts:456-478"
HOST_SURFACES = (
    "plugins/prior-art/skills/practice-inventory/references/host-surfaces.md:121"
)
CI = ".github/workflows/ci.yaml:44"
ORCHESTRATE = "plugins/orchestration/skills/orchestrate/SKILL.md:30-31"
PACKS_AND_HOSTS = "plugins/core/skills/kit-setup/references/packs-and-hosts.md:3-4"
PC_PROSE = (
    "## Suggestion blocks",
    "",
    "### Suggestion 1: a synthetic suggestion",
    "",
    f"- **Change:** {SCAFFOLD} and `{CHECKS}`.",
    f"- **Source mechanism:** {FS_UTILS} (A.01 B2); the rule at AGENTS.md:323-329.",
    f"- **Already shipped:** covers: `{HOST_SURFACES}` the host table; the row is cat.md:3.",
    f"- **Rules that bind the build:** {CI}, plugins/core/skills/kit-setup/SKILL.md:141-142, "
    f"{ORCHESTRATE}; the hosts at {PACKS_AND_HOSTS}.",
)
# Ten citations: AGENTS.md:323-329 resolves in the target tree only (the source's has 40 lines),
# and cat.md:3 in the plan's own folder.
PC_CITATIONS = 10
# Text a reader does not follow to a file and line, each shape once: a time, the prefixed forms, a
# URL with a line anchor, a ratio, a version, a placeholder, the tails of a pattern.
PC_NOT_CITATIONS = (
    "- **Method and limits:** started 2026-12-20T13:45:12Z, pins snapshot:sha256:0123456789ab "
    "and commit:abc1234; pr:12, issue:7, para:3; "
    "https://github.com/o/r/blob/abc1234/src/x.ts#L12; a ratio 3:1; release 0.3.45:59; "
    "`<folder>/bindings.md:<line>`; `docs/2026-*.md:3`; `from-<author>.md:3`; e.g.: 4; "
    "x.md:3_a."
)


def pc_trees(base: Path) -> tuple[str, str]:
    for folder, files in (("pc-src", PC_SOURCE_TREE), ("pc-kit", PC_TARGET_TREE)):
        for name, lines in files.items():
            write(
                base / folder, name, "".join(f"line {n}\n" for n in range(1, lines + 1))
            )
    return "pc-src", "pc-kit"


def pc_plan(*extra: str, replace_with: tuple[str, str] | None = None) -> str:
    text = "\n".join([*plan_lines(), "", *PC_PROSE, *extra]) + "\n"
    if replace_with is not None:
        assert replace_with[0] in text
        text = text.replace(replace_with[0], replace_with[1], 1)
    return text


def check_pc(
    capsys: pytest.CaptureFixture[str],
    base: Path,
    plan_text: str,
    *roots: str,
    cat: str | None = None,
) -> Result:
    write(base, "plan.md", plan_text)
    return check(
        capsys, base, f_cat() if cat is None else cat, "--plan", "plan.md", *roots
    )


def plan_citation_problems(result: Result) -> list[str]:
    return [line for line in result.problem_lines() if ": -: plan citation: " in line]


def test_every_whole_plan_citation_resolves_and_no_other_text_reads_as_one(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = pc_trees(in_tmp)
    roots = ("--source-root", source, "--target-root", target)
    result = check_pc(capsys, in_tmp, pc_plan(PC_NOT_CITATIONS), *roots)
    assert result.code == 0, result.out
    line = f"plan path citations: {PC_CITATIONS}, resolved: {PC_CITATIONS}"
    assert any(out.startswith(line) for out in result.out.splitlines()), result.out
    # A range written with an en dash, as a word processor sets one, resolves too.
    dashed = pc_plan(replace_with=(SCAFFOLD, SCAFFOLD.replace("-", "\u2013", 1)))
    assert "\u2013" in dashed
    assert check_pc(capsys, in_tmp, dashed, *roots).code == 0
    # So does one with a hyphen that no line breaks at, as a web page can hold.
    for dash in ("\u2010", "\u2011"):
        web = pc_plan(replace_with=(SCAFFOLD, SCAFFOLD.replace("-", dash, 1)))
        assert dash in web and check_pc(capsys, in_tmp, web, *roots).code == 0
    # What follows the lines and is no further line changes nothing.
    for after in (
        ", 3 callers",
        ", 2026-12-25",
        ", 7f4495d",
        ", 45% of it",
        ", 3.5 s",
        " - 3 callers",
        ", line 3",
        "-long",
    ):
        followed = pc_plan(replace_with=(SCAFFOLD, f"{SCAFFOLD}{after}"))
        kept = check_pc(capsys, in_tmp, followed, *roots)
        assert kept.code == 0 and line in kept.out, f"{after}: {kept.out}"
    # Nor does a larger number behind a citation in backticks, the way out that the message names.
    quoted = pc_plan(replace_with=(SCAFFOLD, f"`{SCAFFOLD}`, 500 ms"))
    assert check_pc(capsys, in_tmp, quoted, *roots).code == 0
    # The underscore that ends an emphasis is no part of the lines before it.
    emphasis = check_pc(
        capsys, in_tmp, pc_plan(replace_with=(CI, f"_see {CI}_")), *roots
    )
    assert emphasis.code == 0, emphasis.out
    assert line in emphasis.out, emphasis.out


# Both trees hold AGENTS.md (40 lines in the source, 520 in the target), so PC_PROSE's
# AGENTS.md:323-329 resolves in the target alone and is counted: which tree a citation of a path
# both trees hold means is counted, never judged, and the count changes no exit code.
PC_SHARED = "plan citations of a path both trees hold: "


@pytest.mark.parametrize(
    ("extra", "replace_with", "shared", "code"),
    [
        ((), None, 1, 0),
        ((), ("AGENTS.md:323-329", "src/kitcli/checks.py:323-329"), 0, 0),
        (("- **Also:** AGENTS.md:3, a line both trees have.",), None, 2, 0),
        (("- **Also:** AGENTS.md:600, a line neither has.",), None, 1, 1),
    ],
)
def test_a_resolved_citation_of_a_path_both_trees_hold_is_counted(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    extra: tuple[str, ...],
    replace_with: tuple[str, str] | None,
    shared: int,
    code: int,
) -> None:
    source, target = pc_trees(in_tmp)
    plan_text = pc_plan(*extra, replace_with=replace_with)
    roots = ("--source-root", source, "--target-root", target)
    result = check_pc(capsys, in_tmp, plan_text, *roots)
    assert result.code == code, result.out
    line = f"{PC_SHARED}{shared}; which tree each means is not checked"
    assert line in result.out.splitlines(), result.out


# A path only the plan's own folder resolves means neither tree, though both hold a shorter file of
# its name; and a tree that holds a folder at the path, or the name in another case, does not hold it.
@pytest.mark.parametrize(
    ("source_file", "target_file", "run_file"),
    [
        ("notes.md", "notes.md", "notes.md"),
        ("notes.md/inner.txt", "notes.md", None),
        ("Notes.md", "notes.md", None),
        ("Guides/a.md", "guides/a.md", None),
    ],
)
def test_a_citation_only_one_tree_or_the_plans_folder_can_mean_is_not_counted(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    source_file: str,
    target_file: str,
    run_file: str | None,
) -> None:
    source, target = pc_trees(in_tmp)
    cited = 5 if run_file is None else 50
    write(in_tmp / source, source_file, "line\n" * 5)
    write(in_tmp / target, target_file, "line\n" * 5)
    if run_file is not None:
        write(in_tmp, run_file, "line\n" * 100)
    plan_text = pc_plan(
        f"- **Also:** {target_file}:{cited}, one tree's line or the run's."
    )
    roots = ("--source-root", source, "--target-root", target)
    result = check_pc(capsys, in_tmp, plan_text, *roots)
    assert result.code == 0, result.out
    line = f"{PC_SHARED}1; which tree each means is not checked"
    assert line in result.out.splitlines(), result.out


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0,
    reason="needs a folder this user can enter but not list",
)
def test_a_tree_folder_that_cannot_be_listed_is_not_counted_and_stops_nothing(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = pc_trees(in_tmp)
    for tree in (source, target):
        write(in_tmp / tree, "locked/notes.md", "line\n" * 5)
    plan_text = pc_plan("- **Also:** locked/notes.md:3, a line both trees have.")
    roots = ("--source-root", source, "--target-root", target)
    folder = in_tmp / source / "locked"
    folder.chmod(0o111)
    try:
        result = check_pc(capsys, in_tmp, plan_text, *roots)
    finally:
        folder.chmod(0o755)
    assert result.code == 0, result.out
    line = f"{PC_SHARED}1; which tree each means is not checked"
    assert line in result.out.splitlines(), result.out


# With a repository source the source root is missing; with a text source no root is, so a count
# gated on nothing missing would print here.
@pytest.mark.parametrize("source", [REPOSITORY, "text: an article"])
def test_with_one_root_no_citation_of_a_shared_path_is_counted(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], source: str
) -> None:
    _, target = pc_trees(in_tmp)
    plan_text = pc_plan()
    cat = f_cat(source=source)
    result = check_pc(capsys, in_tmp, plan_text, "--target-root", target, cat=cat)
    assert "plan path citations: " in result.out, result.out
    assert PC_SHARED not in result.out, result.out


# One folder given as both roots, spelled the same or not, is one tree: no citation can mean another.
@pytest.mark.parametrize("target", ["pc-one", "pc-one/../pc-one", "PC-ONE"])
def test_with_one_folder_as_both_roots_no_citation_of_a_shared_path_is_counted(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], target: str
) -> None:
    for name, lines in {**PC_SOURCE_TREE, **PC_TARGET_TREE}.items():
        write(in_tmp / "pc-one", name, "line\n" * lines)
    if target == "PC-ONE" and not (in_tmp / target).is_dir():
        pytest.skip("this disk tells letter cases apart: PC-ONE names no folder here")
    roots = ("--source-root", "pc-one", "--target-root", target)
    result = check_pc(capsys, in_tmp, pc_plan(), *roots)
    assert result.code == 0, result.out
    assert "plan path citations: " in result.out, result.out
    assert PC_SHARED not in result.out, result.out


@pytest.mark.parametrize(
    "text",
    [
        # A link to a heading whose slug starts with a number, or with an `l` and a number.
        "- **Docs:** [install](docs/adoption-guide.md#3-install).",
        "- **Docs:** AGENTS.md#2-repository and CHANGELOG.md#130---2026-12-14.",
        "- **Docs:** notes.md#l1-cache.",
        # A link to a date heading.
        "- **Docs:** changelog.md#2026-12-21.",
        # An issue or pull request reference, `owner/repo#N`.
        "- **Docs:** o/r#7 and owner/some-repo#124.",
    ],
)
def test_a_link_to_a_numbered_heading_a_date_or_an_issue_is_no_plan_citation(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    source, target = pc_trees(in_tmp)
    roots = ("--source-root", source, "--target-root", target)
    result = check_pc(capsys, in_tmp, pc_plan(text), *roots)
    assert result.code == 0, result.out
    line = f"plan path citations: {PC_CITATIONS}, resolved: {PC_CITATIONS}"
    assert any(out.startswith(line) for out in result.out.splitlines()), result.out


@pytest.mark.parametrize(
    ("text", "tree", "file"),
    [
        ("- **Docs:** scripts/run#12.", "pc-kit", "scripts/run"),
        ("- **Docs:** at docker/Dockerfile#12.", "pc-kit", "docker/Dockerfile"),
        ("- **Docs:** bin/check#12-15.", "pc-src", "bin/check"),
    ],
)
def test_a_bare_number_after_a_file_a_root_holds_is_a_line_anchor_named(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    text: str,
    tree: str,
    file: str,
) -> None:
    """`<path>#<n>` with no extension on the path is an issue reference only while no root holds a
    file at that path; where one does, it is a line written as an anchor: a problem."""
    source, target = pc_trees(in_tmp)
    write(in_tmp / tree, file, "".join(f"line {n}\n" for n in range(1, 21)))
    roots = ("--source-root", source, "--target-root", target)
    plan_text = pc_plan(text)
    result = check_pc(capsys, in_tmp, plan_text, *roots)
    assert result.code == 1, result.out
    problems = plan_citation_problems(result)
    assert len(problems) == 1 and len(result.problem_lines()) == 1, result.out
    assert problems[0].startswith(f"plan.md:{line_of(plan_text, text)}: "), problems
    assert f"'{file}#" in problems[0] and "'<path>:<line>'" in problems[0], problems
    total = PC_CITATIONS + 1
    assert f"plan path citations: {total}, resolved: {PC_CITATIONS}" in result.out, (
        result.out
    )


def test_a_bare_number_after_a_path_no_root_holds_reads_as_an_issue_reference(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = pc_trees(in_tmp)
    text = "- **Docs:** scripts/run#12, an absent file or a repository, and o/r#7."
    plan_text = pc_plan(text)
    both = check_pc(
        capsys, in_tmp, plan_text, "--source-root", source, "--target-root", target
    )
    assert both.code == 0, both.out
    line = f"plan path citations: {PC_CITATIONS}, resolved: {PC_CITATIONS}"
    assert any(out.startswith(line) for out in both.out.splitlines()), both.out
    assert not [out for out in both.out.splitlines() if "#<n>" in out], both.out
    # Without the target root, either may be a line of a file that tree holds: not checked, never
    # passed.
    one = check_pc(capsys, in_tmp, plan_text, "--source-root", source)
    assert one.code == 0, one.out
    assert any(
        out.startswith("not checked: 2 ") and "#<n>" in out and "--target-root" in out
        for out in one.out.splitlines()
    ), one.out


def test_a_bare_number_after_an_absolute_path_is_a_problem(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = pc_trees(in_tmp)
    text = "- **Docs:** /opt/tools/run#12."
    plan_text = pc_plan(text)
    roots = ("--source-root", source, "--target-root", target)
    result = check_pc(capsys, in_tmp, plan_text, *roots)
    assert result.code == 1, result.out
    problems = plan_citation_problems(result)
    assert len(problems) == 1 and "absolute" in problems[0], result.out


@pytest.mark.parametrize(
    ("whole", "shortened", "named"),
    [
        (
            SCAFFOLD,
            "scaffold.py:414-425",
            ["src/kitcli/scaffold.py"],
        ),
        (CHECKS, "checks.py:4583-4593", ["src/kitcli/checks.py"]),
        (
            HOST_SURFACES,
            "host-surfaces.md:121",
            ["plugins/prior-art/skills/practice-inventory/references/host-surfaces.md"],
        ),
        (CI, "ci.yaml:44", [".github/workflows/ci.yaml"]),
        (FS_UTILS, "FileSystemUtils.ts:456-478", ["src/core/FileSystemUtils.ts"]),
        (
            PACKS_AND_HOSTS,
            "references/packs-and-hosts.md:3-4",
            ["plugins/core/skills/kit-setup/references/packs-and-hosts.md"],
        ),
        # Four SKILL.md files in the two trees: too many to name, so the count is given.
        (ORCHESTRATE, "SKILL.md:30-31", ["4 files"]),
    ],
)
def test_a_shortened_plan_citation_is_a_problem_naming_the_whole_path(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    whole: str,
    shortened: str,
    named: list[str],
) -> None:
    source, target = pc_trees(in_tmp)
    roots = ("--source-root", source, "--target-root", target)
    plan_text = pc_plan(replace_with=(whole, shortened))
    result = check_pc(capsys, in_tmp, plan_text, *roots)
    assert result.code == 1, result.out
    assert result.rules() == [("-", "plan citation")], result.out
    problem = result.problem_lines()[0]
    assert problem.startswith(
        f"plan.md:{line_of(plan_text, shortened)}: -: plan citation:"
    )
    assert f"'{shortened}'" in problem, problem
    for name in named:
        assert name in problem, problem
    resolved = f"plan path citations: {PC_CITATIONS}, resolved: {PC_CITATIONS - 1}"
    assert resolved in result.out, result.out


@pytest.mark.parametrize(
    ("case", "change", "added", "fragment"),
    [
        (
            "a line past the end",
            (SCAFFOLD, SCAFFOLD.replace("414-425", "621")),
            0,
            "past the end",
        ),
        (
            "a range that runs backwards",
            (SCAFFOLD, SCAFFOLD.replace("414-425", "425-414")),
            0,
            "forward range",
        ),
        ("an absolute path", (SCAFFOLD, "/abs/run/x.md:3"), 0, "absolute"),
        ("a path that climbs out", (SCAFFOLD, "../pc-kit/AGENTS.md:3"), 0, "'..'"),
        (
            "a line with no path",
            (HOST_SURFACES, f"{HOST_SURFACES}`, `:115"),
            1,
            "no file",
        ),
        (
            "a file in another case",
            (SCAFFOLD, SCAFFOLD.replace("scaffold", "Scaffold")),
            0,
            "Scaffold.py",
        ),
        # A line written as a link anchor, or with an `L`, is a form the checker does not read:
        # named, never passed as no citation at all.
        (
            "a line written as a link anchor",
            (SCAFFOLD, SCAFFOLD.replace(":414-425", "#L414-L425")),
            0,
            "'<path>:<line>'",
        ),
        (
            "a line written with an L",
            (SCAFFOLD, SCAFFOLD.replace(":414-425", ":L414")),
            0,
            "'<path>:<line>'",
        ),
        (
            "a line written as a link anchor with columns",
            (SCAFFOLD, SCAFFOLD.replace(":414-425", "#L414C3-L425C9")),
            0,
            "'<path>:<line>'",
        ),
        (
            "a line written with a lower-case l",
            (SCAFFOLD, SCAFFOLD.replace(":414-425", ":l414")),
            0,
            "'<path>:<line>'",
        ),
        (
            "a line written as a bare number anchor",
            (SCAFFOLD, SCAFFOLD.replace(":414-425", "#414")),
            0,
            "'<path>:<line>'",
        ),
        (
            "a range written as a bare number anchor",
            (SCAFFOLD, SCAFFOLD.replace(":414-425", "#414-425")),
            0,
            "'<path>:<line>'",
        ),
        (
            "a line written as a link anchor with a lower-case l",
            (SCAFFOLD, SCAFFOLD.replace(":414-425", "#l414")),
            0,
            "'<path>:<line>'",
        ),
        # An underscore after the lines ends an emphasis: what stands before it is still read, the
        # end of a range too.
        (
            "a line past the end before an underscore",
            (CI, f"_see {CI.replace(':44', ':51')}_"),
            0,
            "past the end",
        ),
        (
            "a range past the end before an underscore",
            (SCAFFOLD, f"_see {SCAFFOLD.replace('414-425', '414-621')}_"),
            0,
            "past the end",
        ),
        (
            "a line with no path before an underscore",
            (HOST_SURFACES, f"{HOST_SURFACES}`, _see `:115_"),
            1,
            "no file",
        ),
        (
            "a line with no path directly inside underscores",
            (HOST_SURFACES, f"{HOST_SURFACES}`, `_:115_"),
            1,
            "'<path>:115'",
        ),
        (
            "a link anchor before an underscore",
            (SCAFFOLD, f"_see {SCAFFOLD.replace(':414-425', '#L414')}_"),
            0,
            "'<path>:<line>'",
        ),
        (
            "a range past the end with a hyphen that no line breaks at",
            (SCAFFOLD, SCAFFOLD.replace("414-425", "414\u2011621")),
            0,
            "past the end",
        ),
        # A further line in a form the checker does not read: only the first one would be looked up.
        *(
            (
                f"a further line written {written}",
                (SCAFFOLD, SCAFFOLD.replace("414-425", written)),
                0,
                f"'{SCAFFOLD.replace('414-425', written)}' writes a further line",
            )
            for written in (
                "414-L9999",
                "414\u2010l9999",
                "414-9999x",
                "414-425-9999",
                "414,9999",
                "414, 9999",
                "414-425, 9999-10000",
                "414, L9999",
            )
        ),
        (
            "a list of lines in brackets",
            (SCAFFOLD, f"({SCAFFOLD}, 9999, 10000) and more"),
            0,
            f"'{SCAFFOLD}, 9999' writes a further line",
        ),
        (
            "a number that may be no line",
            (SCAFFOLD, f"{SCAFFOLD}, 500 ms"),
            0,
            "if the number is no line, put the citation alone in backticks",
        ),
        # Directly inside underscores the first one may be the file's own name: named, not guessed.
        (
            "a citation directly inside underscores",
            (SCAFFOLD, f"_{SCAFFOLD}_"),
            0,
            "in backticks",
        ),
    ],
)
def test_a_plan_citation_that_names_no_line_in_its_root_is_one_problem(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    change: tuple[str, str],
    added: int,
    fragment: str,
) -> None:
    source, target = pc_trees(in_tmp)
    roots = ("--source-root", source, "--target-root", target)
    plan_text = pc_plan(replace_with=change)
    result = check_pc(capsys, in_tmp, plan_text, *roots)
    assert result.code == 1, f"{case}: {result.out}"
    problems = plan_citation_problems(result)
    assert len(problems) == 1 and len(result.problem_lines()) == 1, (
        f"{case}: {result.out}"
    )
    assert problems[0].startswith(f"plan.md:{line_of(plan_text, change[1])}: "), case
    assert fragment in problems[0], f"{case}: {problems[0]}"
    total = PC_CITATIONS + added
    assert f"plan path citations: {total}, resolved: {total - 1}" in result.out, (
        result.out
    )


def test_without_both_roots_an_unresolved_plan_citation_is_not_checked_never_passed(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = pc_trees(in_tmp)
    shortened = pc_plan(replace_with=(SCAFFOLD, "scaffold.py:414-425"))
    # No root: only cat.md:3, in the plan's folder, resolves; the rest is named as not checked.
    bare = check_pc(capsys, in_tmp, shortened)
    assert bare.code == 0, bare.out
    assert f"plan path citations: {PC_CITATIONS}, resolved: 1" in bare.out, bare.out
    assert any(
        line.startswith(f"not checked: {PC_CITATIONS - 1} plan path citations")
        and "--source-root" in line
        and "--target-root" in line
        for line in bare.out.splitlines()
    ), bare.out
    # One root: a citation it does not hold may be the other tree's, so it is not checked either.
    one = check_pc(capsys, in_tmp, shortened, "--target-root", target)
    assert one.code == 0, one.out
    assert any(
        line.startswith("not checked: 2 plan path citations")
        and "--source-root" in line
        for line in one.out.splitlines()
    ), one.out
    # A line with no path, an absolute path and a climbing one are problems with no root at all.
    for planted in (f"{HOST_SURFACES}`, `:115", "/abs/run/x.md:3", "../x.md:3"):
        text = pc_plan(replace_with=(HOST_SURFACES, planted))
        result = check_pc(capsys, in_tmp, text)
        assert result.code == 1, f"{planted}: {result.out}"
        assert len(plan_citation_problems(result)) == 1, f"{planted}: {result.out}"
    assert (
        check_pc(
            capsys, in_tmp, shortened, "--source-root", source, "--target-root", target
        ).code
        == 1
    )


def test_a_text_source_needs_only_the_target_root_to_resolve_plan_citations(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, target = pc_trees(in_tmp)
    as_text: dict[str, dict[str, str]] = {
        f_cells(line)[0]: {"Source evidence": f"para:{n}"}
        for n, line in enumerate(F_ROWS, start=1)
    }
    cat = f_cat(
        as_text,
        source="text: https://example.invalid/article",
        source_pin="fetched:2026-12-18 sha256:0123456789ab",
    )
    # A text source has no tree: its citations are paragraphs and quotes, so a path is the target's.
    kit_only = "\n".join(
        [*plan_lines(), "", f"- **Change:** {SCAFFOLD}; {HOST_SURFACES}.", ""]
    )
    clean = check_pc(capsys, in_tmp, kit_only, "--target-root", target, cat=cat)
    assert clean.code == 0, clean.out
    assert "plan path citations: 2, resolved: 2" in clean.out, clean.out
    shortened = kit_only.replace(SCAFFOLD, "scaffold.py:414-425")
    result = check_pc(capsys, in_tmp, shortened, "--target-root", target, cat=cat)
    assert result.code == 1, result.out
    assert result.rules() == [("-", "plan citation")], result.out


def test_a_plan_citation_the_checker_cannot_resolve_exits_2(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = pc_trees(in_tmp)
    roots = ("--source-root", source, "--target-root", target)
    too_long = "n" * 300 + ".md:1"
    result = check_pc(
        capsys, in_tmp, pc_plan(replace_with=(SCAFFOLD, too_long)), *roots
    )
    assert result.code == 2, result.out
    assert any(too_long[:40] in line for line in result.cannot_measure()), result.out


# ---------------------------------------------------------------------------------------------
# The onboarding view: every row in one local item, each outcome derived from its rows.


def test_the_onboarding_view_passes_with_its_counts_by_construction(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = onboard(capsys, in_tmp)
    assert result.code == 0, result.out
    assert "local items: 4 (replace 1, merge 2, keep 1, conflict 0)" in result.out
    assert "kit skills indexed: 2, cited: 1, listed as lacking: 1" in result.out
    assert "problems: 0" in result.out
    assert "read: index.md, " in result.err and ", 2 skills" in result.err


def items_with(index: int, **change: str) -> list[Item]:
    items = list(F_ONB_ITEMS)
    items[index] = replace(items[index], **change)
    return items


@pytest.mark.parametrize(
    ("case", "items", "rule", "fragments"),
    [
        (
            "A.07 in no item",
            items_with(2, origin="A.03, A.06"),
            "onboard coverage",
            ("A.07",),
        ),
        (
            "A.07 in two items",
            items_with(1, origin="A.01, A.02, A.07"),
            "onboard coverage",
            ("A.07",),
        ),
        (
            "an id not in the catalogue",
            items_with(3, origin="A.04, A.05, A.09"),
            "onboard from",
            ("A.09",),
        ),
        (
            "an item with an empty From",
            [*F_ONB_ITEMS, Item("project/empty", "replace", "AGENTS.md:3", "-", "")],
            "onboard coverage",
            ("project/empty",),
        ),
        (
            "replace given as keep",
            items_with(0, outcome="keep"),
            "onboard outcome",
            ("keep", "replace"),
        ),
        (
            "replace given as merge",
            items_with(0, outcome="merge"),
            "onboard outcome",
            ("merge", "replace"),
        ),
        (
            "merge given as replace",
            items_with(1, outcome="replace"),
            "onboard outcome",
            ("replace", "merge"),
        ),
        (
            "keep given as merge",
            items_with(2, outcome="merge"),
            "onboard outcome",
            ("merge", "keep"),
        ),
        (
            "an outcome outside the four",
            items_with(3, outcome="drop"),
            "onboard outcome",
            ("drop", "merge"),
        ),
        # The counterpart is judged against the derived outcome, and not at all beside a given
        # outcome outside the four: replace would need a citation, so this '-' stays unreported.
        (
            "an outcome outside the four, its counterpart left unjudged",
            items_with(0, outcome="drop", counterpart="-"),
            "onboard outcome",
            ("drop", "replace"),
        ),
        (
            "a wrong upstream set",
            items_with(1, upstream="2"),
            "onboard upstream",
            ("1",),
        ),
        (
            "an upstream for an item with no planning row",
            items_with(0, upstream="1"),
            "onboard upstream",
            ("-",),
        ),
        (
            "no counterpart for replace",
            items_with(0, counterpart="-"),
            "onboard counterpart",
            ("replace",),
        ),
        (
            "a counterpart for keep",
            items_with(2, counterpart="docs/k.md:4"),
            "onboard counterpart",
            ("keep",),
        ),
        (
            "a counterpart that is no citation",
            items_with(1, counterpart="see the kit"),
            "onboard counterpart",
            ("see the kit",),
        ),
        (
            "a counterpart none of the item's rows cites",
            items_with(1, counterpart="docs/k.md:4"),
            "onboard counterpart",
            ("docs/k.md:4",),
        ),
    ],
)
def test_one_change_to_the_onboarding_view_is_one_problem(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    items: list[Item],
    rule: str,
    fragments: tuple[str, ...],
) -> None:
    result = onboard(capsys, in_tmp, plan_text=onboard_plan(items))
    assert result.code == 1, f"{case}: {result.out}"
    problems = result.problem_lines()
    assert len(problems) == 1, f"{case}: {problems}"
    assert problems[0].split(": ")[2] == rule, problems[0]
    for fragment in fragments:
        assert fragment in problems[0], f"{case}: {problems[0]}"


def test_a_conflict_on_work_in_flight_is_named_at_the_catalogue(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    in_flight = {
        "Kit status": "have",
        "Kit evidence": "covers: pr:41 the same instruction file",
        "Reopen trigger": "pr:41 closed unmerged",
        "Reason": "conflict: the kit's open pull request adds the opposite rule; not run",
    }
    conflict_item = onboard_plan(items_with(0, outcome="conflict", counterpart="-"))
    result = onboard(
        capsys, in_tmp, cat=f_cat({"A.08": in_flight}), plan_text=conflict_item
    )
    assert result.code == 1, result.out
    assert ("A.08", "rule 7") in result.rules(), result.out
    # The control: the same conflict on the target's rule at its pin passes.
    on_rule = {"Kit status": "have", "Reason": in_flight["Reason"]}
    control = onboard(
        capsys,
        in_tmp,
        cat=f_cat({"A.08": on_rule}),
        plan_text=onboard_plan(items_with(0, outcome="conflict")),
    )
    assert control.code == 0, control.out


def test_a_conflict_row_makes_its_item_a_conflict(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cat = f_cat(
        {"A.01": {"Reason": "conflict: a local hook blocks what the kit allows"}}
    )
    alone = check(capsys, in_tmp, cat)
    assert alone.code == 0, alone.out
    result = onboard(capsys, in_tmp, cat=cat)
    assert result.code == 1, result.out
    assert result.rules() == [("project/hooks", "onboard outcome")]
    assert "conflict" in result.problem_lines()[0]
    fixed = onboard(
        capsys,
        in_tmp,
        cat=cat,
        plan_text=onboard_plan(items_with(1, outcome="conflict")),
    )
    assert fixed.code == 0, fixed.out
    assert "local items: 4 (replace 1, merge 1, keep 1, conflict 1)" in fixed.out


@pytest.mark.parametrize(
    ("case", "lacking", "fragment"),
    [
        ("an uncited skill left out", (), "plugins/y/skills/z"),
        (
            "a cited skill listed",
            (*F_ONB_LACKING, "| x | x | plugins/x | listed in error |"),
            "plugins/x",
        ),
        (
            "a folder the index does not hold",
            (*F_ONB_LACKING, "| w | w | plugins/w/skills/w | not indexed |"),
            "plugins/w/skills/w",
        ),
        ("a folder listed twice", (*F_ONB_LACKING, F_ONB_LACKING[0]), "twice"),
    ],
)
def test_the_kit_skills_the_team_lacks_are_derived_both_ways(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    lacking: tuple[str, ...],
    fragment: str,
) -> None:
    result = onboard(capsys, in_tmp, plan_text=onboard_plan(lacking=lacking))
    assert result.code == 1, f"{case}: {result.out}"
    problems = result.problem_lines()
    assert len(problems) == 1, problems
    assert problems[0].split(": ")[2] == "kit skills lacking"
    assert fragment in problems[0]


def test_an_item_with_a_better_row_and_a_partial_row_is_a_merge(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    items = list(F_ONB_ITEMS)
    items[0] = replace(items[0], outcome="merge", upstream="3", origin="A.08, A.04")
    items[3] = replace(items[3], outcome="keep", counterpart="-", origin="A.05")
    result = onboard(capsys, in_tmp, plan_text=onboard_plan(items))
    assert result.code == 0, result.out
    assert "local items: 4 (replace 0, merge 2, keep 2, conflict 0)" in result.out
    replaced = onboard(
        capsys, in_tmp, plan_text=onboard_plan(items_with(0, origin="A.08, A.04"))
    )
    assert replaced.code == 1
    assert ("project/a", "onboard outcome") in replaced.rules()


def test_an_escaped_pipe_keeps_a_hook_binding_in_one_cell(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hook = "project/bindings.md#PreToolUse Edit\\|Write"
    cat = f_cat({"A.01": {"Practice": "a PreToolUse hook on Edit\\|Write"}})
    plan_text = onboard_plan(items_with(1, path=hook))
    result = onboard(capsys, in_tmp, cat=cat, plan_text=plan_text)
    assert result.code == 0, result.out
    assert "local items: 4 (replace 1, merge 2, keep 1, conflict 0)" in result.out
    # The same matcher with its pipe unescaped splits the item into six cells.
    split = onboard_plan(items_with(1, path=hook.replace("\\|", "|"), outcome="keep"))
    unescaped = onboard(capsys, in_tmp, cat=cat, plan_text=split)
    assert unescaped.code == 1
    assert [rule for _, rule in unescaped.rules()].count("cells") == 1


def test_bindings_that_share_a_name_are_items_by_line_name_and_file(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src, kit = f_trees(in_tmp)
    write(in_tmp / src, "project/bindings.md", "a line\n" * 5)
    items = [
        replace(item, path=f"project/bindings.md:{line} ({name}, {file})")
        for item, line, name, file in zip(
            F_ONB_ITEMS,
            (3, 4, 5),
            ("PreToolUse Bash", "PreToolUse Bash", "-"),
            (".claude/settings.json", ".claude/settings.local.json", ".mcp.json"),
            strict=False,
        )
    ]
    plan_text = onboard_plan([*items, F_ONB_ITEMS[3]])
    argv = (*ONBOARD_ARGS, "--source-root", src, "--target-root", kit)
    result = onboard(capsys, in_tmp, plan_text=plan_text, argv=argv)
    assert result.code == 0, result.out
    # The three items' lines and the three kit counterparts.
    assert "plan path citations: 6, resolved: 6 " in result.out, result.out


def test_a_folder_is_cited_only_by_whole_path_segments(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 'plugins/x/SKILL' is a prefix of A.01's 'plugins/x/SKILL.md' as text, not as a folder.
    index_text = target_index((*F_ONB_SKILLS, "| w | x | plugins/x/SKILL | no |"))
    result = onboard(capsys, in_tmp, index_text=index_text)
    assert result.code == 1, result.out
    problems = result.problem_lines()
    assert len(problems) == 1, problems
    assert problems[0].split(": ")[2] == "kit skills lacking"
    assert "plugins/x/SKILL " in problems[0]
    assert "kit skills indexed: 3, cited: 1, listed as lacking: 1" in result.out


def test_a_second_local_items_table_is_a_problem_never_skipped(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    header = "| Local item | Result | Counterpart | Upstream | From |"
    second = second_table(header, "| project/b | replace | AGENTS.md:3 | - | A.08 |")
    plan_text = onboard_plan() + "\n" + second + "\n"
    result = onboard(capsys, in_tmp, plan_text=plan_text)
    assert result.code == 1, result.out
    assert result.rules() == [("-", "table")], result.out
    assert result.problem_lines()[0].startswith(
        f"plan.md:{last_line_of(plan_text, header)}: "
    ), result.out
    assert "local items: 4 (replace 1, merge 2, keep 1, conflict 0)" in result.out


@pytest.mark.parametrize(
    "reason",
    [
        "Conflict: the kit's rule is stricter",
        "conflict:the kit's rule is stricter",
        "CONFLICT:   the kit's rule is stricter",
        chr(0x200B) + "conflict: the kit's rule is stricter",
        "conflict" + chr(0xA0) + ": the kit's rule is stricter",
    ],
)
def test_the_conflict_prefix_in_any_case_or_spacing_makes_its_item_a_conflict(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], reason: str
) -> None:
    marked = f_cat({"A.08": {"Reason": f"{reason}; not run"}})
    result = onboard(capsys, in_tmp, cat=marked)
    assert result.code == 1, result.out
    assert result.rules() == [("project/a", "onboard outcome")], result.out
    assert "make it conflict" in result.problem_lines()[0]


# A row whose kit evidence is only work in flight (a pull request, a branch, an open spec) is not
# yet the team's kit: for the outcome it counts as absent, so its item can pass as keep.
@pytest.mark.parametrize(
    ("case", "changes", "index"),
    [
        (
            "a have on a pull request alone",
            {
                "A.08": {
                    "Kit status": "have",
                    "Kit evidence": "covers: pr:41 the same instruction file",
                    "Reopen trigger": "pr:41 closed unmerged",
                }
            },
            0,
        ),
        (
            "a partial on an open spec alone",
            {"A.04": {"Kit evidence": "spec:some-slug"}},
            3,
        ),
    ],
)
def test_an_item_whose_kit_evidence_is_only_work_in_flight_is_keep(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    changes: Changes,
    index: int,
) -> None:
    cat = f_cat(changes)
    kept = onboard_plan(items_with(index, outcome="keep", counterpart="-"))
    result = onboard(capsys, in_tmp, cat=cat, plan_text=kept)
    assert result.code == 0, f"{case}: {result.out}"
    assert "keep 2" in result.out, result.out
    before = onboard(capsys, in_tmp, cat=cat)
    assert before.code == 1, f"{case}: {before.out}"
    assert (F_ONB_ITEMS[index].path, "onboard outcome") in before.rules(), before.out


# Pack and Folder are columns of many inventory tables (hooks, commands, agents): a 4-column table
# that shares only those two with the Skills or kit-skills header is a table of its own. A column
# matches when its words equal the expected column's or one holds the other's ("Skill" and
# "Kit skill"), and a table could be the expected one when more than half of its columns match.
HOOKS_TABLE = "\n".join(
    [
        "## Hooks",
        "",
        "| Hook | Pack | Folder | Events |",
        "|---|---|---|---|",
        "| guard.sh | core | plugins/core/hooks | PreToolUse |",
    ]
)
# A 4-column header needs its key column too: a commands table that shares Pack, Folder and Read
# with the Skills header is still a table of commands.
COMMANDS_TABLE = "\n".join(
    [
        "## Commands",
        "",
        "| Command | Pack | Folder | Read |",
        "|---|---|---|---|",
        "| kit-cli | core | plugins/core/src | yes |",
    ]
)


@pytest.mark.parametrize(
    ("case", "plan_text", "index_text"),
    [
        (
            "a hooks table in the index",
            None,
            target_index() + "\n" + HOOKS_TABLE + "\n",
        ),
        ("a hooks table in the plan", onboard_plan() + "\n" + HOOKS_TABLE + "\n", None),
        (
            "a commands table with Pack, Folder and Read in the index",
            None,
            target_index() + "\n" + COMMANDS_TABLE + "\n",
        ),
    ],
)
def test_a_table_sharing_columns_but_not_the_key_raises_no_false_alarm(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    plan_text: str | None,
    index_text: str | None,
) -> None:
    result = onboard(capsys, in_tmp, plan_text=plan_text, index_text=index_text)
    assert result.code == 0, f"{case}: {result.out}"


@pytest.mark.parametrize(
    ("case", "file", "header", "row"),
    [
        (
            "a kit-skills table with Skill and Why",
            "plan.md",
            "| Skill | Pack | Folder | Why |",
            "| x | x | plugins/x | cited |",
        ),
        (
            "a Skills table with Read renamed",
            "index.md",
            "| Skill | Pack | Folder | Notes |",
            "| w | w | plugins/w | n |",
        ),
        # The key column in the plural, alone or with a qualifier, is still the key.
        (
            "a Skills table with its key in the plural",
            "index.md",
            "| Skills | Pack | Folder | Read |",
            "| w | y | plugins/y/skills/w | no |",
        ),
        (
            "a kit-skills table with its key in the plural",
            "plan.md",
            "| Kit skills | Pack | Folder | Why it matters here |",
            "| x | x | plugins/x | the team has it |",
        ),
    ],
)
def test_a_second_table_like_a_four_column_header_is_a_problem_never_skipped(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    file: str,
    header: str,
    row: str,
) -> None:
    second = "\n" + second_table(header, row) + "\n"
    plan_text = onboard_plan() + (second if file == "plan.md" else "")
    index_text = target_index() + (second if file == "index.md" else "")
    result = onboard(capsys, in_tmp, plan_text=plan_text, index_text=index_text)
    assert result.code == 1, f"{case}: {result.out}"
    assert result.rules() == [("-", "table")], f"{case}: {result.out}"
    text = plan_text if file == "plan.md" else index_text
    assert result.problem_lines()[0].startswith(
        f"{file}:{last_line_of(text, header)}: "
    )


def test_a_folder_in_backticks_reads_as_the_folder(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    skills = ("| x | x | `plugins/x` | yes |", "| z | y | `plugins/y/skills/z` | no |")
    lacking = ("| z | y | `plugins/y/skills/z` | the team has nothing like it |",)
    result = onboard(
        capsys,
        in_tmp,
        plan_text=onboard_plan(lacking=lacking),
        index_text=target_index(skills),
    )
    assert result.code == 0, result.out
    assert "kit skills indexed: 2, cited: 1, listed as lacking: 1" in result.out


def test_local_items_cut_off_by_a_blank_line_are_each_named(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [i.line() for i in F_ONB_ITEMS]
    plan_text = onboard_plan(local_rows=[*rows[:3], "", rows[3]])
    result = onboard(capsys, in_tmp, plan_text=plan_text)
    assert result.code == 1, result.out
    assert ("project/cfg", "table") in result.rules()


@pytest.mark.parametrize(
    ("case", "argv", "plan_text", "index_text", "said"),
    [
        (
            "no --target-index",
            [a for a in ONBOARD_ARGS if a not in ("--target-index", "index.md")],
            None,
            None,
            "--onboard needs --target-index",
        ),
        (
            "no --plan",
            [a for a in ONBOARD_ARGS if a not in ("--plan", "plan.md")],
            None,
            None,
            "--onboard needs --plan",
        ),
        (
            "stage inventory",
            ["--stage", "inventory", *ONBOARD_ARGS[2:]],
            None,
            None,
            "--onboard needs --stage verdicts",
        ),
        (
            "--target-index without --onboard",
            [a for a in ONBOARD_ARGS if a != "--onboard"],
            None,
            None,
            "--target-index is read only with --onboard",
        ),
        (
            "no local-items table",
            ONBOARD_ARGS,
            onboard_plan(local_header=None),
            None,
            "Local item",
        ),
        (
            "no kit-skills table",
            ONBOARD_ARGS,
            onboard_plan(lacking=None),
            None,
            "Kit skill",
        ),
        (
            "no Skills table",
            ONBOARD_ARGS,
            None,
            target_index(header="| Name | Pack | Folder | Read |"),
            "Skills header",
        ),
        (
            "an index that cannot be read",
            [*ONBOARD_ARGS[:6], "gone.md", "cat.md"],
            None,
            None,
            "gone.md could not be read",
        ),
        (
            "an empty Skills table",
            ONBOARD_ARGS,
            None,
            target_index(()),
            "0 rows",
        ),
    ],
)
def test_an_onboarding_check_that_cannot_see_its_inputs_exits_2(
    in_tmp: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    argv: Sequence[str],
    plan_text: str | None,
    index_text: str | None,
    said: str,
) -> None:
    result = onboard(
        capsys, in_tmp, plan_text=plan_text, index_text=index_text, argv=argv
    )
    assert result.code == 2, f"{case}: {result.out}"
    assert any(said in line for line in result.cannot_measure()), (
        f"{case}: {result.out}"
    )


def test_without_onboard_the_onboarding_tables_are_ignored(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["--stage", "verdicts", "--plan", "plan.md", "cat.md"]
    result = onboard(
        capsys, in_tmp, plan_text=onboard_plan(items_with(0, outcome="drop")), argv=argv
    )
    assert result.code == 0, result.out
    assert "local items:" not in result.out
    assert "problems: 0" in result.out


# ---------------------------------------------------------------------------------------------
# The script imports only the standard library and starts no program.

PROGRAM_MODULES = ("subprocess", "pty", "asyncio", "multiprocessing", "concurrent")
PROGRAM_CALLS = ("system", "popen", "startfile", "fork", "forkpty")
PROGRAM_PREFIXES = ("exec", "spawn", "posix_spawn", "create_subprocess")


def starts_a_program(name: str) -> bool:
    return name in PROGRAM_CALLS or name.startswith(PROGRAM_PREFIXES)


def program_starts(source: str) -> list[str]:
    """Imports outside the standard library or of a module that starts programs, and calls that do."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            module = (node.module or "").split(".")[0]
            names = [module]
            if module == "os":
                found += [
                    f"from os import {alias.name}"
                    for alias in node.names
                    if starts_a_program(alias.name)
                ]
        found += [
            f"import {name}"
            for name in names
            if name in PROGRAM_MODULES or name not in sys.stdlib_module_names
        ]
        if isinstance(node, ast.Attribute) and starts_a_program(node.attr):
            owner = node.value.id if isinstance(node.value, ast.Name) else "?"
            found.append(f"{owner}.{node.attr}")
    return found


@pytest.mark.parametrize(
    ("plant", "found"),
    [
        ("import subprocess\n", "import subprocess"),
        ("import os\nos.system('x')\n", "os.system"),
        ("from os import system\n", "from os import system"),
        ("import os\nos.posix_spawn('x', [], {})\n", "os.posix_spawn"),
        ("import os\nos.startfile('x')\n", "os.startfile"),
        ("import os\nos.execv('x', [])\n", "os.execv"),
        ("import pty\npty.spawn('x')\n", "import pty"),
        ("import asyncio\n", "import asyncio"),
        ("loop.create_subprocess_exec('x')\n", "loop.create_subprocess_exec"),
        ("from requests import get\n", "import requests"),
    ],
)
def test_the_program_start_guard_fires_at_each_plant(plant: str, found: str) -> None:
    assert found in program_starts(plant)


def test_the_script_imports_only_the_standard_library_and_starts_no_program() -> None:
    source = (_SCRIPTS / "check_catalogue.py").read_text(encoding="utf-8")
    assert program_starts(source) == []


HIDDEN_CATEGORIES = frozenset(
    {"Cc", "Cf", "Co", "Cs", "Cn", "Zl", "Zp", "Zs", "Mn", "Me"}
)
HANGUL_FILLERS = frozenset(chr(code) for code in (0x115F, 0x1160, 0x3164, 0xFFA0))


def hidden_characters(text: str) -> list[str]:
    """Characters a reader does not see, written literally; tests write them as escapes."""
    return [
        f"U+{ord(char):04X}"
        for char in text
        if char not in " \n\t"
        and (unicodedata.category(char) in HIDDEN_CATEGORIES or char in HANGUL_FILLERS)
    ]


@pytest.mark.parametrize("code", [0x200B, 0x2028, 0x0085, 0xFE0F, 0x3164, 0x00AD])
def test_the_hidden_character_guard_fires_at_each_plant(code: int) -> None:
    plant = 'ZERO_WIDTH = "' + chr(code) + '"\n'
    assert hidden_characters(plant) == [f"U+{code:04X}"]


def test_the_scripts_hold_no_hidden_character() -> None:
    for name in ("check_catalogue.py", "test_check_catalogue.py"):
        text = (_SCRIPTS / name).read_text(encoding="utf-8")
        assert hidden_characters(text) == [], name


# --- an interpreter older than 3.11 stops before anything it would read differently -------------

# What runs the script with `sys.version_info` set to 3.10: the simulated older interpreter, for a
# machine that has none (replacing process state to simulate a missing tool).
_AS_310 = (
    "import collections, runpy, sys\n"
    "Version = collections.namedtuple('Version', 'major minor micro releaselevel serial')\n"
    "sys.version_info = Version(3, int(sys.argv[2]), 0, 'final', 0)\n"
    "script = sys.argv[1]\n"
    "sys.argv = [script, '--help']\n"
    "runpy.run_path(script, run_name='__main__')\n"
)
_STOPPED_SCRIPT = Path(__file__).resolve().parent / "check_catalogue.py"
_TOO_OLD = "stopped: Python 3.11 or later is needed\n"
# The macOS Command Line Tools' interpreter (3.9), where they are installed.
_TOOLS_PYTHON = Path("/Library/Developer/CommandLineTools/usr/bin/python3")


def _older_pythons() -> list[str]:
    """Interpreters older than 3.11 on this machine: the Command Line Tools' and any `python3.7`
    to `python3.10` on PATH, each asked for its version."""
    found = [shutil.which(f"python3.{minor}") for minor in range(7, 11)]
    found.append(str(_TOOLS_PYTHON) if _TOOLS_PYTHON.is_file() else None)
    older: list[str] = []
    for python in dict.fromkeys(path for path in found if path):
        asked = subprocess.run(
            [python, "-I", "-S", "-c", "import sys; print(sys.version_info[:2] < (3, 11))"],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        if asked.stdout.strip() == "True":
            older.append(python)
    return older


def test_an_older_interpreter_stops_with_exit_2_before_the_script_runs() -> None:
    for minor, stopped in ((10, True), (11, False)):
        done = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", _AS_310, str(_STOPPED_SCRIPT), str(minor)],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        if stopped:
            assert (done.returncode, done.stdout, done.stderr) == (2, "", _TOO_OLD)
        else:  # the control: 3.11 goes past the stop to the usage text
            assert done.returncode == 0 and "usage:" in done.stdout, done.stderr


def test_a_real_older_interpreter_stops_with_exit_2() -> None:
    older = _older_pythons()
    if not older:
        pytest.skip("no interpreter older than 3.11 on this machine")
    for python in older:
        done = subprocess.run(
            [python, "-I", "-S", "-B", str(_STOPPED_SCRIPT), "--help"],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        assert (done.returncode, done.stdout, done.stderr) == (2, "", _TOO_OLD), python


@pytest.mark.parametrize(
    "extra",
    [
        ["--stage", "inventory"],
        ["--plan", "other.md", "--plan", "plan.md"],
        ["--source-root", "one", "--source-root", "two"],
        ["--target-root", "one", "--target-root", "two"],
        ["--target-index", "one.md", "--target-index", "two.md"],
    ],
    ids=["stage", "plan", "source-root", "target-root", "target-index"],
)
def test_an_option_given_twice_is_refused(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    """argparse would keep the last value silently, so a second --stage or --plan would
    decide, unseen, what is judged. `check` gives --stage once itself."""
    result = check(capsys, in_tmp, f_cat(), *extra)
    assert (result.code, result.out) == (2, ""), result.out + result.err
    assert f"{extra[0]} is given twice" in result.err
