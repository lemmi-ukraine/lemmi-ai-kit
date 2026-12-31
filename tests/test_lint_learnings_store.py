"""`lint learnings` and its inventory read the learnings store: the legacy buffer and `.ai/learnings/`.

The store is the legacy buffer, `.ai/learnings.md`, when present, then every top-level `*.md` of
`.ai/learnings/` except `README.md`, sorted by path. Each file is linted with the buffer's rules and
named on each of its findings; the store adds notes of its own (a file name that is no task's, two
entries of one title in one file, a `Repeats` field that names no entry, a `*.md` below the top
level, and an AGENTS.md that still tells sessions to append to the legacy buffer), each a NOTE that
never fails the run. A part of the store that cannot be read is NOT CHECKED: the lint and the
inventory both exit 2 for it, or 1 when a finding fails the run, through the one exit order of
`_cmd_lint`.

WHAT KEEPS IT HONEST. Every expected value comes from the fixture's construction (S10 of the spec's
test cases: 3 legacy entries and 7 in store files, beside a README and a `notes.txt` no reader
counts), never from a reader's output. Each silence sits beside a positive in the same test: the
run without the unreadable file lists every entry, the duplicate rule fires in one file and stays
quiet across two, and the `Repeats` rows that must stay quiet share a run with those that must
not.
"""

import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_kit_project import team_layout

from lemmi_ai_kit import checks
from lemmi_ai_kit.cli import main

_DAY = "2026-12-01"
_GATE = "Gate: appends stay unmatched"
_LEGACY = ".ai/learnings.md"
_ALPHA = ".ai/learnings/alpha-task.md"
_PART = ".ai/learnings/alpha-task--2.md"
_BETA = ".ai/learnings/2026-12-01-beta-topic.md"
_HELD = ".ai/learnings/held.md"
# S10's listing order: the legacy buffer, then the store files sorted by path (`-` sorts before
# `.`, so a part file comes before its default file).
_ORDER = (_LEGACY, _BETA, _PART, _ALPHA)


def _entry(
    title: str,
    context: str,
    *,
    category: str = "pitfall",
    impact: bool = True,
    extra: tuple[str, ...] = (),
) -> str:
    lines = [
        f"### [{_DAY}] {title}",
        f"- **Context**: {context}",
        "- **Finding**: what was found",
    ]
    if impact:
        lines.append("- **Impact**: what to do next time")
    lines.append(f"- **Category**: {category}")
    lines += extra
    return "\n".join(lines) + "\n\n"


_PITFALLS = "## Common Pitfalls\n\n"
_PATTERNS = "## Pattern Discoveries\n\n"
_REPEATS = f"- **Repeats**: {_ALPHA}: {_GATE}"


@dataclass(frozen=True)
class _File:
    """One file of the fixture: its path and its entries' titles, in the file's order."""

    path: str
    titles: tuple[str, ...]


def s10_texts(beta_impact: bool = True) -> dict[str, str]:
    """S10: the legacy buffer's 3 entries in two sections, and 7 entries in three store files."""
    return {
        _LEGACY: "# Project Learnings\n\nA lean intake buffer.\n\n"
        + _PITFALLS
        + _entry("Legacy pitfall one", "alpha-task: the first legacy lesson")
        + _entry("Legacy pitfall two", "delta-task: the second legacy lesson")
        + _PATTERNS
        + _entry(
            "Legacy pattern three",
            "epsilon-task: the third legacy lesson",
            category="pattern",
        ),
        _ALPHA: _PITFALLS
        + _entry(
            _GATE,
            "the gate's tests: `gate_learnings_drain` lets an append through",
        )
        + _entry("Alpha second lesson", "the gate's tests: a second lesson")
        + _entry("Alpha third lesson", "the gate's tests: a third lesson")
        + _entry("Alpha fourth lesson", "the gate's tests: a fourth lesson"),
        _PART: _PITFALLS + _entry("Alpha part lesson", "a peer of the same task"),
        _BETA: _PITFALLS
        + _entry(
            "Beta repeats the gate",
            "alpha-task: seen again in `gate_learnings_drain`",
            extra=(_REPEATS,),
        )
        + _entry(
            "Beta own lesson",
            "delta-task: a lesson of a session with no task",
            impact=beta_impact,
        ),
        ".ai/learnings/README.md": "# The learnings store\n\nOne file per task.\n\n"
        "### [YYYY-MM-DD] Example heading one\n\nprose\n\n"
        "### [YYYY-MM-DD] Example heading two\n\nprose\n",
        ".ai/learnings/notes.txt": _PITFALLS
        + _entry("Notes text lesson", "not a store file"),
    }


def s10_shapes_texts() -> dict[str, str]:
    """S10-shapes: S10 plus three shapes no reader counts, a conforming entry in a subfolder file,
    a fenced `### [` heading and a `### ` heading without `[`, both in `alpha-task.md`."""
    texts = s10_texts()
    texts[_ALPHA] += (
        "Shown as an example:\n\n```markdown\n### [2026-12-01] Inside a fence\n"
        "- **Context**: alpha-task: inside the fence\n```\n\n"
        "### Not an entry\n- **Context**: alpha-task: under a heading without a bracket\n\n"
    )
    texts[".ai/learnings/sub/x.md"] = _PITFALLS + _entry(
        "Subfolder lesson", "zeta-task: below the top level"
    )
    return texts


_S10: tuple[_File, ...] = (
    _File(
        _LEGACY, ("Legacy pitfall one", "Legacy pitfall two", "Legacy pattern three")
    ),
    _File(_BETA, ("Beta repeats the gate", "Beta own lesson")),
    _File(_PART, ("Alpha part lesson",)),
    _File(
        _ALPHA,
        (_GATE, "Alpha second lesson", "Alpha third lesson", "Alpha fourth lesson"),
    ),
)
_S10_ENTRIES = 10


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"git {' '.join(args)} failed: {done.stderr}"
    return done.stdout


def write_files(root: Path, texts: dict[str, str]) -> Path:
    for relative, text in texts.items():
        path = root.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return root


def commit_all(root: Path) -> Path:
    """`root` as a repository with a local identity and every file of it committed."""
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    _git(root, "config", "core.autocrlf", "false")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "the fixture")
    return root


def s10_project(root: Path, *, beta_impact: bool = True, commit: bool = True) -> Path:
    """S10 written under `root`, and committed unless told not to."""
    write_files(root, s10_texts(beta_impact))
    return commit_all(root) if commit else root


def s10_titles(path: str) -> tuple[str, ...]:
    """The bracketed titles S10's construction gives the file at `path`."""
    (found,) = [file for file in _S10 if file.path == path]
    return tuple(f"[{_DAY}] {title}" for title in found.titles)


def _heading_lines(text: str, title: str) -> list[int]:
    """The 1-based line of each `### [<day>] <title>` in `text`, from the construction."""
    heading = f"### [{_DAY}] {title}"
    return [n for n, line in enumerate(text.split("\n"), start=1) if line == heading]


def _heading_line(text: str, title: str) -> int:
    (line,) = _heading_lines(text, title)
    return line


def _run(
    capsys: pytest.CaptureFixture[str], root: Path, *argv: str
) -> tuple[int, list[str]]:
    code = main(["lint", *argv, "--project", str(root)])
    return code, capsys.readouterr().out.splitlines()


def _listed(out: list[str]) -> list[tuple[str, str]]:
    """The inventory's entries as (path, title): each row under the `FILE:` line it follows."""
    pairs: list[tuple[str, str]] = []
    where = None
    in_rows = False
    for line in out:
        if line.startswith("FILE: "):
            where = line.removeprefix("FILE: ").split("  ", 1)[0]
            in_rows = False
        elif line == "--- ENTRIES ---":
            in_rows = True
        elif in_rows and re.fullmatch(r"\d+\t.*", line):
            assert where is not None
            pairs.append((where, line.split("\t", 1)[1]))
        else:
            in_rows = False
    return pairs


def _expected_pairs() -> list[tuple[str, str]]:
    return [(file.path, title) for file in _S10 for title in s10_titles(file.path)]


def _errors(out: list[str]) -> list[str]:
    return [line for line in out if ": ERROR " in line]


# --- TC-110: every store file is linted with the buffer's rules, named on its findings --------


def test_a_store_files_finding_is_named_by_its_path_and_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-110: one entry of the dated topic file lacks its Impact; the one ERROR names that
    file and that entry's line, and no other file draws one."""
    root = s10_project(tmp_path, beta_impact=False)
    line = _heading_line(s10_texts(beta_impact=False)[_BETA], "Beta own lesson")

    code, out = _run(capsys, root, "learnings")

    assert code == 1, out
    assert _errors(out) == [
        f"{_BETA}:{line}: ERROR entry missing required field 'Impact'"
    ], out
    assert "LINT FAILED (1 finding(s))" in out


def test_s10_lints_clean_and_its_inventory_lists_its_ten_entries_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The positive precondition of the cases below: S10 has no finding, and no note but the two
    the README's example headings draw (a `### [` heading outside a fence in the store's README
    is no entry, and the lint says so: the coordinator's ruling of 2026-12-14), and the inventory
    lists the construction's entries, each under its path, in the listing order. The README's
    headings and `notes.txt` are not listed."""
    root = s10_project(tmp_path)
    readme = ".ai/learnings/README.md"
    readme_headings = [
        index + 1
        for index, line in enumerate(s10_texts()[readme].split("\n"))
        if line.startswith("### [")
    ]

    code, out = _run(capsys, root, "learnings")
    assert code == 0, out
    assert out[-2:] == ["--- learnings: 0 finding(s) ---", "LINT PASSED (0 finding(s))"]
    assert [line.split(": ", 1)[0] for line in out[:-2]] == [
        f"{readme}:{number}" for number in readme_headings
    ], out
    assert len(readme_headings) == 2 and not [line for line in out if "ERROR" in line]

    code, out = _run(capsys, root, "learnings", "--list-entries")
    assert code == 0, out
    assert _listed(out) == _expected_pairs()
    assert len(_listed(out)) == _S10_ENTRIES
    assert [line.split("  ")[0] for line in out if line.startswith("FILE: ")] == [
        f"FILE: {path}" for path in _ORDER
    ]
    assert out[-1] == f"--- learnings: {_S10_ENTRIES} entries in 4 file(s) ---"
    assert not [line for line in out if "NOT CHECKED" in line or "LINT" in line]


# --- TC-111 to TC-113: the store's file names ---------------------------------------------------

_FORTY = "a" * 13 + "-" + "b" * 13 + "-" + "c" * 12
_FORTY_ONE = _FORTY + "c"


@pytest.mark.parametrize(
    "name",
    [
        "alpha-task.md",
        "one-two-three-four-five.md",
        f"{_FORTY}.md",
        "alpha-task--2.md",
        "alpha-task--9.md",
        "2026-12-01-beta-topic.md",
    ],
)
def test_a_task_part_or_dated_topic_name_draws_no_name_note(name: str) -> None:
    """TC-111."""
    assert len(_FORTY) == 40
    assert checks.learnings_file_name_problems(f".ai/learnings/{name}") == []


@pytest.mark.parametrize(
    "name",
    [
        "alpha.md",
        "one-two-three-four-five-six.md",
        f"{_FORTY_ONE}.md",
        "Alpha-Task.md",
        "alpha_task.md",
        "alpha-task--10.md",
        "alpha-task--x.md",
        "2026-02-30-beta-topic.md",
        "alpha-task--1.md",
    ],
)
def test_a_name_outside_the_rule_draws_a_name_note_and_never_fails_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """TC-112: the rule names the path, and through the command it is a NOTE with exit 0, in a run
    over the store and in one over this file alone."""
    assert len(_FORTY_ONE) == 41
    relative = f".ai/learnings/{name}"
    assert checks.learnings_file_name_problems(relative), relative

    root = write_files(
        tmp_path, {relative: _PITFALLS + _entry("A lesson", "a conforming entry")}
    )
    for named in ((), (relative,)):
        code, out = _run(capsys, root, "learnings", *named)

        assert code == 0, out
        notes = [line for line in out if line.startswith(f"{relative}:1: ")]
        assert notes, out
        assert not [line for line in notes if ": ERROR " in line]
        assert "LINT PASSED (0 finding(s))" in out


def test_the_path_length_rule_holds_at_100_characters_and_fires_at_101() -> None:
    """TC-113: a one-word name, never a slug, padded to a path of 100 and of 101 characters."""
    prefix, suffix = ".ai/learnings/", ".md"
    at_100 = prefix + "a" * (100 - len(prefix) - len(suffix)) + suffix
    at_101 = prefix + "a" * (101 - len(prefix) - len(suffix)) + suffix
    assert (len(at_100), len(at_101)) == (100, 101)

    def length_problems(relative: str) -> list[str]:
        return [
            problem
            for problem in checks.learnings_file_name_problems(relative)
            if "characters" in problem and "100" in problem
        ]

    assert length_problems(at_100) == []
    assert len(length_problems(at_101)) == 1
    assert "101" in length_problems(at_101)[0]
    for relative in (at_100, at_101):
        slug = [
            problem
            for problem in checks.learnings_file_name_problems(relative)
            if problem not in length_problems(relative)
        ]
        assert len(slug) == 1, slug


# --- TC-114: two entries of one title in one file ----------------------------------------------


@pytest.mark.parametrize(
    "second_day", [_DAY, "2026-12-05"], ids=["one date", "two dates"]
)
def test_a_title_twice_in_one_file_is_one_note_and_once_in_each_of_two_files_is_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], second_day: str
) -> None:
    """TC-114: (a) a second gate entry in `alpha-task.md` draws one note naming both lines,
    whether it carries the first one's date or another: the drain keys an entry by its file and
    its title without the date (TC-160's `<path>: <title>`), so two dates are still one key;
    (b) the same title once in each of three files draws none."""
    twice = s10_texts()
    twice[_ALPHA] += _entry(_GATE, "the gate's tests: the same title again").replace(
        f"### [{_DAY}] ", f"### [{second_day}] ", 1
    )
    headings = {f"### [{_DAY}] {_GATE}", f"### [{second_day}] {_GATE}"}
    first, second = [
        number
        for number, line in enumerate(twice[_ALPHA].split("\n"), start=1)
        if line in headings
    ]
    root = commit_all(write_files(tmp_path / "a", twice))

    code, out = _run(capsys, root, "learnings")

    assert code == 0, out
    duplicates = [line for line in out if "same title" in line]
    assert len(duplicates) == 1, out
    assert duplicates[0].startswith(f"{_ALPHA}:{second}: ")
    assert f"lines {first} and {second}" in duplicates[0]
    assert ": ERROR " not in duplicates[0]

    spread = s10_texts()
    spread[_BETA] += _entry(_GATE, "delta-task: the title in a second file")
    spread[_LEGACY] += _entry(
        _GATE, "delta-task: the title in the legacy buffer", category="pattern"
    )
    root = commit_all(write_files(tmp_path / "b", spread))

    code, out = _run(capsys, root, "learnings")

    assert code == 0, out
    assert not [line for line in out if "same title" in line], out


# (the first heading's title, the second's, the key both hold or None when the keys differ, the
# ERRORs today's title form draws). The drain's table keys an entry by its title with only a
# leading `[YYYY-MM-DD]` cut and its whitespace collapsed (TC-160's `<path>: <title>`), so a
# bracket that holds no date stays part of the key.
_KEY_ROWS: tuple[tuple[str, str, str | None, int], ...] = (
    (f"[{_DAY}] Same title", "[draft] Same title", None, 1),
    (f"[{_DAY}] [x] Same title", "[x] Same title", "[x] Same title", 1),
    (f"[{_DAY}] Same   title", "[2026-12-05]  Same title", "Same title", 0),
)


@pytest.mark.parametrize(
    ("first", "second", "key", "form_errors"),
    _KEY_ROWS,
    ids=["a bracket without a date", "a date before a bracket", "dates and spaces"],
)
def test_a_duplicate_title_is_keyed_with_only_its_leading_date_cut(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    first: str,
    second: str,
    key: str | None,
    form_errors: int,
) -> None:
    """TC-114's key is the drain's: two titles that differ only in a leading date are one key
    and draw the note, which quotes the key; a bracket that holds no date is part of the title,
    so `[draft] X` and `[YYYY-MM-DD] X` are two keys and draw none. A heading not in the
    `[YYYY-MM-DD] title` form still draws today's ERROR, apart from the note."""
    texts = s10_texts()
    for title in (first, second):
        texts[_ALPHA] += _entry(
            "placeholder", "the gate's tests: a keyed title"
        ).replace(f"### [{_DAY}] placeholder", f"### {title}", 1)
    root = commit_all(write_files(tmp_path, texts))

    code, out = _run(capsys, root, "learnings")

    duplicates = [line for line in out if "same title is on" in line]
    assert len(duplicates) == (0 if key is None else 1), out
    if key is not None:
        assert duplicates[0].startswith(f"{_ALPHA}:")
        assert f"'{key}'" in duplicates[0], duplicates
    assert len(_errors(out)) == form_errors, out
    assert code == (1 if form_errors else 0), out


# --- TC-115: a Repeats field ------------------------------------------------------------------

# (the field's value, whether it names no existing entry). The target file's title is
# bracketless, as the design writes it: `<file>: <title>`.
_REPEATS_ROWS: tuple[tuple[str, bool], ...] = (
    (f"{_PART}: Alpha part lesson", False),
    (f"{_LEGACY}: Legacy pitfall two", False),
    (f"{_ALPHA}: {_GATE}", False),
    (f"{_ALPHA}: Alpha part lesson", True),
    (f"{_ALPHA}: No lesson has this title", True),
    (".ai/learnings/omega-task.md: Alpha part lesson", True),
)


def test_a_repeats_field_is_accepted_and_noted_only_when_it_names_no_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-115: one entry per row, each carrying a `Repeats` field; no ERROR for any, a NOTE
    naming the entry's file and line for the last three rows only, exit 0."""
    gamma = ".ai/learnings/gamma-task.md"
    texts = s10_texts()
    texts[gamma] = _PITFALLS + "".join(
        _entry(
            f"Gamma row {row}", "a repeated lesson", extra=(f"- **Repeats**: {value}",)
        )
        for row, (value, _) in enumerate(_REPEATS_ROWS, start=1)
    )
    root = commit_all(write_files(tmp_path, texts))

    code, out = _run(capsys, root, "learnings")

    assert code == 0, out
    assert _errors(out) == [], out
    noted = [line for line in out if "Repeats" in line]
    expected = [
        _heading_line(texts[gamma], f"Gamma row {row}")
        for row, (_, dangling) in enumerate(_REPEATS_ROWS, start=1)
        if dangling
    ]
    assert [line.split(": ", 1)[0] for line in noted] == [
        f"{gamma}:{line}" for line in expected
    ], out


# --- TC-116: an AGENTS.md that still tells sessions to append to the legacy buffer --------------

# The kit's AGENTS.md template at the spec's commit 923267c, lines 106, 111, 112 and 247, copied
# as literal text: 106 and 112 tell a session to append to the legacy buffer, 111 and 247 name it
# and tell no one to append.
_TEMPLATE_106 = (
    "2. **Learnings extraction** (all tasks) — Extract project-level findings and append "
    "to `.ai/learnings.md`. See the `task-learnings` skill."
)
_TEMPLATE_111 = (
    "- `.ai/learnings.md` is a **lean intake buffer**, not the knowledge store. Before a task, "
    "draw on: the always-loaded `AGENTS.md` rules; the relevant skills (plugin or "
    "project-local); and — **when working in a subsystem, that subsystem's code-adjacent "
    "module/feature `README.md`**, where its specific conventions and gotchas live. Skim "
    "`.ai/learnings.md` itself only for not-yet-promoted intake entries."
)
_TEMPLATE_112 = (
    "- After completing a task, extract and record new learnings using the `task-learnings` "
    "skill — it appends to the `.ai/learnings.md` intake buffer under the matching category."
)
_TEMPLATE_247 = (
    "constrains; and one still being argued about stays in `.ai/learnings.md` until it"
)


def test_an_agents_md_that_tells_sessions_to_append_to_the_legacy_buffer_is_noted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-116: the notes name AGENTS.md lines 3 and 9 and neither 5 nor 7, exit 0; with no
    AGENTS.md there is no such note and no error."""
    lines = ["# AGENTS.md", ""] + [""] * 8
    lines[2], lines[4], lines[6], lines[8] = (
        _TEMPLATE_106,
        _TEMPLATE_111,
        _TEMPLATE_247,
        _TEMPLATE_112,
    )
    assert len(lines) == 10
    root = s10_project(tmp_path)
    agents = root / "AGENTS.md"
    agents.write_bytes("\n".join(lines).encode("utf-8"))

    code, out = _run(capsys, root, "learnings")

    assert code == 0, out
    named = [line for line in out if line.startswith("AGENTS.md:")]
    assert [line.split(": ", 1)[0] for line in named] == ["AGENTS.md:3", "AGENTS.md:9"]
    assert not [line for line in named if ": ERROR " in line]
    assert checks.legacy_buffer_append_lines("\n".join(lines)) == [3, 9]

    agents.unlink()
    code, out = _run(capsys, root, "learnings")

    assert code == 0, out
    assert not [line for line in out if "AGENTS.md" in line], out
    assert "LINT PASSED (0 finding(s))" in out


# --- TC-165: the inventory on an unreadable store file ------------------------------------------


@pytest.mark.parametrize("store", ["S10", "README only"])
def test_the_inventory_of_a_store_with_an_unreadable_file_says_not_checked_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], store: str
) -> None:
    """TC-165: with HELD (a folder at `.ai/learnings/held.md`) the inventory prints the NOT
    CHECKED line naming it and exits 2, beside every readable entry with its path; without HELD
    it exits 0 and lists them, the positive precondition that the inventory runs."""
    if store == "S10":
        root = s10_project(tmp_path)
        wanted = _expected_pairs()
    else:
        readme = ".ai/learnings/README.md"
        root = commit_all(write_files(tmp_path, {readme: s10_texts()[readme]}))
        wanted = []

    code, out = _run(capsys, root, "learnings", "--list-entries")
    assert code == 0, out
    assert _listed(out) == wanted
    assert not [line for line in out if "NOT CHECKED" in line]

    (root / ".ai" / "learnings" / "held.md").mkdir()
    code, out = _run(capsys, root, "learnings", "--list-entries")

    assert code == 2, out
    not_checked = [line for line in out if line.startswith("NOT CHECKED: ")]
    assert len(not_checked) == 1, out
    assert _HELD in not_checked[0]
    assert _listed(out) == wanted
    assert out[-1].startswith("INVENTORY NOT CHECKED: ")
    assert _HELD in out[-1]


# --- the store-level states of the G-3 ruling, and G-4's note (T1's criteria) -------------------


def test_an_unreadable_store_file_is_not_checked_and_the_others_are_still_linted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """T1's exit order (review F-5): beside HELD a clean store exits 2 and names HELD; a store
    with a finding as well exits 1, still printing the NOT CHECKED line and the finding."""
    root = s10_project(tmp_path / "clean")
    (root / ".ai" / "learnings" / "held.md").mkdir()

    code, out = _run(capsys, root, "learnings")

    assert code == 2, out
    (line,) = [line for line in out if line.startswith("NOT CHECKED: ")]
    assert line.startswith(f"NOT CHECKED: {_HELD} cannot be read ("), line
    assert out[-1].startswith("LINT NOT CHECKED (0 finding(s)): ")
    assert _HELD in out[-1]

    root = s10_project(tmp_path / "broken", beta_impact=False)
    (root / ".ai" / "learnings" / "held.md").mkdir()

    code, out = _run(capsys, root, "learnings")

    assert code == 1, out
    assert len(_errors(out)) == 1
    assert [line for line in out if line.startswith("NOT CHECKED: ") and _HELD in line]
    assert out[-1] == "LINT FAILED (1 finding(s))"


@pytest.mark.parametrize(
    "state", ["a folder at the legacy buffer", "a file at the store folder"]
)
def test_a_store_part_that_cannot_be_read_is_never_read_as_absent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], state: str
) -> None:
    """G-3 and CH-35, through the lint and the inventory: a folder at `.ai/learnings.md`, or a
    file at `.ai/learnings`, is NOT CHECKED and exit 2, never the readable part alone with exit
    0 and never today's usage error for a missing buffer."""
    texts = s10_texts()
    if state == "a folder at the legacy buffer":
        del texts[_LEGACY]
        root = write_files(tmp_path, texts)
        (root / ".ai" / "learnings.md").mkdir()
        named, wanted = _LEGACY, [p for p in _expected_pairs() if p[0] != _LEGACY]
    else:
        root = write_files(tmp_path, {_LEGACY: texts[_LEGACY]})
        (root / ".ai" / "learnings").write_bytes(b"not a folder\n")
        named, wanted = (
            ".ai/learnings",
            [p for p in _expected_pairs() if p[0] == _LEGACY],
        )

    code, out = _run(capsys, root, "learnings")
    assert code == 2, out
    (line,) = [line for line in out if line.startswith("NOT CHECKED: ")]
    assert line.startswith(f"NOT CHECKED: {named} "), line
    assert "no such file" not in "\n".join(out)

    code, out = _run(capsys, root, "learnings", "--list-entries")
    assert code == 2, out
    assert _listed(out) == wanted
    assert [line for line in out if line.startswith(f"NOT CHECKED: {named} ")]


def test_a_md_file_below_the_top_level_is_noted_and_never_linted_or_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """G-4: `.ai/learnings/sub/x.md` holds an entry that would fail the lint; it draws one note
    naming it, no finding, and the inventory does not list it."""
    texts = s10_texts()
    nested = ".ai/learnings/sub/x.md"
    texts[nested] = _PITFALLS + _entry("Nested lesson", "below the top", impact=False)
    root = commit_all(write_files(tmp_path, texts))

    code, out = _run(capsys, root, "learnings")

    assert code == 0, out
    assert len([line for line in out if line.startswith(f"{nested}:")]) == 1, out
    assert _errors(out) == []

    code, out = _run(capsys, root, "learnings", "--list-entries")
    assert code == 0, out
    assert _listed(out) == _expected_pairs()


# Created in an order no listing sorts by, so a reader that keeps the listing's order is seen.
_SUBFOLDERS = ("zeta", "beta", "mu", "alpha", "delta")


def test_the_notes_for_files_below_the_top_level_come_sorted_by_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """G-4's notes come in one order on every file system: sorted by path, a file of a deeper
    folder among them, never in the order a folder listing happens to give. The listing order of
    the folders is printed when it fails, so a volume that lists them sorted is told from a
    reader that sorts them."""
    texts = s10_texts()
    nested = [f".ai/learnings/{name}/x.md" for name in _SUBFOLDERS]
    nested.append(".ai/learnings/mu/inner/y.md")
    for path in nested:
        texts[path] = _PITFALLS + _entry("Nested lesson", "below the top")
    root = commit_all(write_files(tmp_path, texts))
    listed = [entry.name for entry in (root / ".ai" / "learnings").iterdir()]

    assert checks.read_learnings_store(root).nested == tuple(sorted(nested)), listed

    code, out = _run(capsys, root, "learnings")
    assert code == 0, out
    noted = [
        line.split(":", 1)[0] for line in out if "below the store's top level" in line
    ]
    assert noted == sorted(nested), listed


def _undated_by_pattern(title: str) -> str:
    """The plant: the title key the lint took in its first build, its whitespace collapsed and
    its leading bracket cut by the unanchored pattern `\\[[^\\]]*\\]\\s*`. On a dated title it
    gives the lint's key."""
    return re.sub(r"\[[^\]]*\]\s*", "", " ".join(title.split()), count=1)


def test_a_heading_of_many_brackets_is_read_in_linear_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An entry's title loses its date by a pattern anchored at the title's start, never by one
    searched along it: `\\[[^\\]]*\\]\\s*`, searched along a heading of many `[` and no `]`,
    takes time in the square of the heading's length. Only a test can hold that: an edit back
    to that pattern keeps every other test green and slows `lint learnings` on a file another
    session wrote. The plant is that edit: it gives the lint's key on a small dated pair, and on
    this heading its time is several times the bound (measured once, on one machine: about 4 s
    for 150,000 characters, against under 0.1 s for the whole run), so the margin holds on a
    slower or a faster machine and the test costs about 5 s. The run still reports the heading's
    title, which is not `[YYYY-MM-DD] title`, so the heading was read."""
    bound = 1.0
    width = 150_000
    small = s10_texts()
    small[_ALPHA] += _entry(_GATE, "the gate's tests: the same title again").replace(
        f"### [{_DAY}] ", "### [2026-12-05]  ", 1
    )
    root = commit_all(write_files(tmp_path / "small", small))

    # The plant gives the lint's key on a pair small enough for both: the note quotes it.
    code, out = _run(capsys, root, "learnings")
    duplicates = [line for line in out if "same title is on" in line]
    assert code == 0 and len(duplicates) == 1, out
    assert f"'{_undated_by_pattern(f'[2026-12-05]  {_GATE}')}'" in duplicates[0]

    texts = s10_texts()
    title = "[" + "[" * width
    texts[_ALPHA] += f"### {title}\n- **Context**: a hostile heading\n\n"
    root = commit_all(write_files(tmp_path / "wide", texts))

    started = time.perf_counter()
    code, out = _run(capsys, root, "learnings")
    took = time.perf_counter() - started

    assert code == 1, out[-3:]
    assert [line for line in _errors(out) if line.startswith(f"{_ALPHA}:")], out[-3:]
    assert took < bound, f"{took:.1f} s for one heading of {width:,} brackets"

    # The plant on the same heading is over the bound: the heading can fail a quadratic key.
    started = time.perf_counter()
    cut = _undated_by_pattern(title)
    plant_took = time.perf_counter() - started

    assert cut == title, "a title with no `]` is kept whole"
    assert plant_took > bound, (
        f"{plant_took:.1f} s: one heading of {width:,} brackets no longer tells a quadratic "
        f"key from the lint's ({took:.3f} s for the whole run)"
    )


def test_no_store_at_all_is_not_found_under_all_and_a_usage_error_when_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """UC-03 E2: neither the legacy buffer nor the folder. A folder holding only its README is
    a store found with no entry, exit 0, the positive that tells the two apart."""
    (tmp_path / ".ai").mkdir()

    code, out = _run(capsys, tmp_path)
    assert code == 2, out  # nothing else is there either: `lint all` read no file
    assert [line for line in out if ".ai/learnings" in line] == [
        ".ai/learnings.md and .ai/learnings/: not found, skipped"
    ]

    code, out = _run(capsys, tmp_path, "learnings")
    assert code == 2, out
    assert "no such file" in "\n".join(out)

    write_files(tmp_path, {".ai/learnings/README.md": "# The store\n"})
    code, out = _run(capsys, tmp_path, "learnings")
    assert code == 0, out
    assert not [line for line in out if "not found" in line]


@pytest.mark.parametrize(
    ("at_ai", "why"),
    [("a file", "NotADirectoryError"), ("a dead link", "FileNotFoundError")],
)
def test_a_file_at_ai_is_a_store_that_cannot_be_read_and_never_not_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], at_ai: str, why: str
) -> None:
    """G-3 as written, by the coordinator's ruling of 2026-12-14: a file standing at `.ai` makes
    reading the legacy buffer and listing `.ai/learnings/` raise an `OSError`
    (`NotADirectoryError` on POSIX), so the lint, the inventory and `lint all` each name both
    parts NOT CHECKED and exit 2, never "not found" nor the missing-file usage error. `lint all`
    says the same of the changelog and the hypotheses ledger, which cannot be read either. So it is
    with a link at `.ai` that points nowhere, as in a clone without the folder it leads to. A project
    with no `.ai` at all is the positive that tells them apart: not found under `all`, the usage
    error when named."""
    none = tmp_path / "none"
    none.mkdir()

    code, out = _run(capsys, none)
    assert code == 2, out  # `lint all` read no file at all
    assert [line for line in out if ".ai/learnings" in line] == [
        ".ai/learnings.md and .ai/learnings/: not found, skipped"
    ]
    for argv in (("learnings",), ("learnings", "--list-entries")):
        code, out = _run(capsys, none, *argv)
        assert code == 2 and len(out) == 1, (argv, out)
        assert out[0].startswith("error: no such file: .ai/learnings.md"), (argv, out)

    root = tmp_path / "file"
    root.mkdir()
    if at_ai == "a file":
        write_files(root, {".ai": "a file stands where the folder .ai would be\n"})
    else:
        try:
            (root / ".ai").symlink_to(tmp_path / "nowhere")
        except OSError:  # Windows, for a user without that right
            pytest.skip("making a link needs a right the user may lack")
    parts = [_LEGACY, ".ai/learnings/"]

    for argv, verdict in (
        (("learnings",), "LINT NOT CHECKED (0 finding(s)): "),
        (("learnings", "--list-entries"), "INVENTORY NOT CHECKED: "),
        (("all",), "LINT NOT CHECKED (0 finding(s)): "),
    ):
        code, out = _run(capsys, root, *argv)

        assert code == 2, (argv, out)
        held = [line for line in out if line.startswith("NOT CHECKED: ")]
        logs = [".ai/ai-changelog.md", ".ai/improvement-hypotheses.md"]
        named = parts + (logs if argv == ("all",) else [])
        assert [line.split(" ", 3)[2] for line in held] == named, (argv, out)
        assert all(line.endswith(f" cannot be read ({why})") for line in held)
        assert not [
            line
            for line in out
            if "learnings" in line and ("not found" in line or "no such" in line)
        ], (argv, out)
        assert out[-1].startswith(verdict), (argv, out)
        assert all(part in out[-1] for part in named), (argv, out)
        assert _listed(out) == []


def test_lint_all_names_both_checks_that_did_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """T1's exit order: `lint all --resolve-anchors` on a folder git does not answer for, with
    an unreadable store file, ends on one NOT CHECKED line that names both."""
    root = s10_project(tmp_path / "plain", commit=False)
    (root / ".ai" / "learnings" / "held.md").mkdir()
    # An input git reads, not a patch: it stops git looking for a checkout above the folder.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    probe = subprocess.run(
        ["git", "rev-parse", "--git-dir"], cwd=root, capture_output=True, check=False
    )
    assert probe.returncode != 0, "this folder must not be inside a git checkout"

    code, out = _run(capsys, root, "all", "--resolve-anchors")

    assert code == 2, out
    last = out[-1]
    assert last.startswith("LINT NOT CHECKED (0 finding(s)): "), out
    assert _HELD in last
    assert "anchor resolution did not run" in last


# --- team-project-collaboration#TC-170: a listed service's lint reads the team project's store ---


def test_a_listed_services_lint_reads_the_team_projects_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-170: the parent layout, `orders` listed and holding no `.ai/`,
    the team store holding one well-formed lesson file. Precondition: `lint learnings --project
    <team>` exits 0. From `<team>/orders`: exit 0, the same stdout, and a `kit project:` line on
    stderr. With a malformed entry planted in the team store's file: exit 1, and the finding
    names that file. `<team>/orders/.ai` never exists."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    store_file = ".ai/learnings/demo-task.md"
    write_files(
        team,
        {
            store_file: _PITFALLS
            + _entry("Team lesson", "demo-task: a lesson from orders")
        },
    )

    code, precondition = _run(capsys, team, "learnings")
    assert code == 0, precondition

    code = main(["lint", "learnings", "--project", str(orders)])
    captured = capsys.readouterr()
    assert code == 0, captured.out
    assert captured.out.splitlines() == precondition
    assert "kit project:" in captured.err and str(team) in captured.err, captured.err
    assert not (orders / ".ai").exists()

    with (team / store_file).open("a", encoding="utf-8") as file:
        file.write(_entry("Team malformed", "demo-task: no impact", impact=False))
    code, out = _run(capsys, orders, "learnings")

    assert code == 1, out
    errors = _errors(out)
    assert len(errors) == 1 and errors[0].startswith(f"{store_file}:"), out
    assert "LINT FAILED (1 finding(s))" in out
    assert not (orders / ".ai").exists()


# --- one file of the store, named ------------------------------------------------------------------


def _count_line(out: list[str]) -> str:
    (line,) = [line for line in out if line.startswith("--- learnings: ")]
    return line


def test_a_named_store_file_is_linted_alone_and_says_how_much_was_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A session checks the file it wrote. Another session's malformed entry failed that run too,
    so its close was red for a file it may not edit."""
    root = s10_project(tmp_path, beta_impact=False)
    code, out = _run(capsys, root, "learnings")
    assert code == 1 and len(_errors(out)) == 1, out

    code, out = _run(capsys, root, "learnings", _ALPHA)
    assert code == 0, out
    assert _count_line(out) == (
        f"--- learnings: 0 finding(s), 4 entries read in {_ALPHA}, "
        "Repeats looked up in 4 file(s) ---"
    )

    code, out = _run(capsys, root, "learnings", _BETA)
    assert code == 1, out
    assert [line.split(":")[0] for line in _errors(out)] == [_BETA]
    assert "LINT FAILED (1 finding(s))" in out

    # `--since` passes over the older entries of the one file too.
    code, out = _run(capsys, root, "learnings", _BETA, "--since", "2026-12-02")
    assert code == 0 and _errors(out) == [], out
    assert f"2 entries read in {_BETA}," in _count_line(out), out

    # It passes over nothing that is newer than its date.
    code, out = _run(capsys, root, "learnings", _BETA, "--since", "2026-11-30")
    assert code == 1, out
    assert [line.split(":")[0] for line in _errors(out)] == [_BETA]

    code, out = _run(capsys, root, "learnings", _LEGACY)
    assert code == 0 and f"3 entries read in {_LEGACY}," in _count_line(out), out


def test_a_run_over_one_store_file_leaves_out_the_notes_on_the_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A lesson below the top level is a note on the store, not on the file that a session wrote, a
    store file or the legacy buffer."""
    texts = s10_texts()
    texts[".ai/learnings/sub/x.md"] = _PITFALLS + _entry("Nested lesson", "below")
    root = commit_all(write_files(tmp_path, texts))
    noted = "below the store's top level"

    _, whole = _run(capsys, root, "learnings")
    assert len([line for line in whole if noted in line]) == 1, whole

    for named, entries in ((_ALPHA, 4), (_LEGACY, 3)):
        code, alone = _run(capsys, root, "learnings", named)
        assert not [line for line in alone if noted in line], alone
        assert code == 0, alone
        assert f"{entries} entries read in {named}," in _count_line(alone), alone


def test_a_named_store_file_without_an_entry_says_that_none_was_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A lesson written without a heading of its own is read by nobody, and nothing else says so."""
    root = write_files(tmp_path, {_ALPHA: _PITFALLS + "Warm the cup first.\n"})
    code, out = _run(capsys, root, "learnings", _ALPHA)
    assert code == 0 and _errors(out) == [], out
    assert f"0 entries read in {_ALPHA}," in _count_line(out), out


def test_a_named_store_files_repeats_are_looked_up_in_the_whole_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The field of the one file names an entry of another. A field that names none is noted, and
    the notes on every other file stay out."""
    texts = s10_texts()
    texts[_PART] += _PITFALLS.replace("Common", "More") + _entry(
        "Seen nowhere", "alpha-task: x", extra=(f"- **Repeats**: {_ALPHA}: No title",)
    )
    root = write_files(tmp_path, texts)

    _, out = _run(capsys, root, "learnings", _BETA)
    assert not [line for line in out if "names no entry of the store" in line], out

    _, out = _run(capsys, root, "learnings", _PART)
    notes = [line for line in out if "names no entry of the store" in line]
    assert [line.split(":")[0] for line in notes] == [_PART], out


def test_a_named_store_file_is_found_from_any_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The printed command runs inside the plugin, so a relative FILE is read from the project, as
    a hand-off's is. For a service whose lessons go to its team project it is read from there, and
    the absolute path that `learnings-file` prints for one works too, and so does a path that
    goes up and down again."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    team = team_layout(tmp_path / "team")
    write_files(team, {_ALPHA: s10_texts()[_ALPHA]})
    orders = team / "orders"
    for project in (team, orders):
        for named in (
            _ALPHA,
            str(team.joinpath(*_ALPHA.split("/"))),
            _ALPHA.replace("learnings/", "learnings/../learnings/"),
        ):
            code, out = _run(capsys, project, "learnings", named)
            assert code == 0, (project, named, out)
            assert f"4 entries read in {_ALPHA}," in _count_line(out)


@pytest.mark.parametrize(
    "named",
    [
        ".ai/learnings/gone-task.md",
        ".ai/learnings/README.md",
        ".ai/learnings/notes.txt",
        ".ai/learnings/sub/x.md",
        ".ai/ai-changelog.md",
    ],
)
def test_a_file_that_is_none_of_the_stores_is_a_usage_error_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], named: str
) -> None:
    root = write_files(
        tmp_path, s10_shapes_texts() | {".ai/ai-changelog.md": "# Changelog\n"}
    )
    code, out = _run(capsys, root, "learnings", named)
    assert code == 2, out
    assert out == [f"error: no lesson file of this project's store: {named}"]


@pytest.mark.parametrize("named", [_HELD, _ALPHA])
def test_a_part_of_the_store_that_cannot_be_read_is_named_beside_one_file_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], named: str
) -> None:
    """It is the file itself, or another one, in which a `Repeats` field may find its entry."""
    root = s10_project(tmp_path, commit=False)
    root.joinpath(*_HELD.split("/")).mkdir()
    code, out = _run(capsys, root, "learnings", named)
    assert code == 2, out
    (line,) = [line for line in out if line.startswith("NOT CHECKED: ")]
    assert line.startswith(f"NOT CHECKED: {_HELD} cannot be read ("), line
    assert out[-1].startswith("LINT NOT CHECKED (0 finding(s)): ") and _HELD in out[-1]


@pytest.mark.parametrize("named", [_HELD, _LEGACY])
def test_the_inventory_of_a_named_file_that_cannot_be_read_is_not_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], named: str
) -> None:
    """An answer of "0 entries" alone would read as an empty file. The inventory of another file needs
    no word of it, because an inventory looks up no `Repeats` field."""
    root = s10_project(tmp_path, commit=False)
    place = root.joinpath(*named.split("/"))
    place.unlink(missing_ok=True)
    place.mkdir()
    code, out = _run(capsys, root, "learnings", named, "--list-entries")
    assert code == 2, out
    (line,) = [line for line in out if line.startswith("NOT CHECKED: ")]
    assert line.startswith(f"NOT CHECKED: {named} cannot be read ("), line
    assert out[-1].startswith("INVENTORY NOT CHECKED: ") and named in out[-1]

    code, out = _run(capsys, root, "learnings", _ALPHA, "--list-entries")
    assert code == 0 and not [line for line in out if "NOT CHECKED" in line], out


def test_the_inventory_of_a_named_store_file_lists_its_entries_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A heading inside a code block is no entry, in the list and in the count."""
    root = write_files(tmp_path, s10_shapes_texts())
    code, out = _run(capsys, root, "learnings", _ALPHA, "--list-entries")
    assert code == 0, out
    assert _listed(out) == [(_ALPHA, title) for title in s10_titles(_ALPHA)]
    assert _count_line(out) == "--- learnings: 4 entries in 1 file(s) ---"
