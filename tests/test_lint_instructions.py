"""`lint instructions` measures the instruction file Codex loads at the root against its byte budget.

The check measures `AGENTS.override.md` at the project root if present, else `AGENTS.md`, and
reports the bytes of the global file (in `CODEX_HOME`, or in `~/.codex` when that variable is
unset: `AGENTS.override.md`, else `AGENTS.md`, a blank one skipped) on a line of their own, never
in the total: Codex loads the global file whole, and `project_doc_max_bytes` limits project files
only. In a folder of a repository, such as a monorepo's service folder, the files of the folders
above it, up to the one that holds `.git`, are read first and spend the same budget, so the verdict
is on the sum. The budget is `project_doc_max_bytes` from the nearest `.codex/config.toml` that sets it,
tracked or not, its tracking reported; else 32,768 bytes. It prints the bytes, the budget and its
source, the line of the root file that holds the budget's last byte, and every heading from that
line on (the heading on the cut line counts as cut), and a NOTE when the root file is over; for a
file that fits it prints the bytes left, with a NOTE from 95 % of the budget on. A
budget of 0 is one, as Codex reads it: the whole file is past the cut. It is report-only: exit 0,
except that the root's instruction file or a config it cannot read is NOT CHECKED, exit 2, through
the one exit order of `_cmd_lint`; a global file it cannot read is a NOTE, since it spends none of
the budget.

WHAT KEEPS IT HONEST. Every planted file is built from lines of known byte length with headings
on known lines, and the test computes the expected cut line, the line that holds the budget's last
byte, from that construction, never from the check's output. Each silence sits beside a positive:
the fitting file shares its test with an over one, and the config that cannot be used shares its
run with the over NOTE it still gives. `CODEX_HOME` points at an empty folder for every test, so
the machine's own global file is never read.
"""

import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from lemmi_ai_kit.cli import main

_DEFAULT = 32768
_FILL = "x" * 99  # 100 bytes with its newline
_WIDE = "—" * 33  # 33 characters of three bytes: 99 bytes, 100 with its newline
_CONFIG = ".codex/config.toml"
_HEADING_RE = re.compile(r"^instructions: cut heading: (\S+):(\d+): (.*)$")
_BUDGET_RE = re.compile(r"^instructions: budget (\d+) bytes, (.*)$")
_VERDICT_RE = re.compile(
    r"^instructions: (\d+) of (\d+) bytes, (fits|over by (\d+))(.*)$"
)
_ENDS_RE = re.compile(r"the budget ends (?:on|before) (\S+) line (\d+)$")
_TRACKING_RE = re.compile(r"\.codex/config\.toml \(([^)]*)\)")


@pytest.fixture(autouse=True)
def _no_machine_global_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`CODEX_HOME` is an input the check reads: an empty folder keeps every test off the
    machine's own global file."""
    home = tmp_path / "codex-home"
    home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(home))
    return home


def _size(lines: list[str], newline: str = "\n") -> int:
    return sum(len(line.encode("utf-8")) + len(newline) for line in lines)


def _doc(
    total: int, fixed: Mapping[int, str] | None = None, wide: int = 0
) -> list[str]:
    """The lines of a planted file of exactly `total` bytes when each line ends in a newline: line
    n (from 1) is `fixed[n]` when given, else 33 three-byte characters for the first `wide` lines
    and 99 ASCII characters after them; a last line of `y` makes up the total."""
    given = fixed or {}
    lines: list[str] = []
    size = 0
    while total - size > 200 or len(lines) + 1 <= max(given, default=0):
        number = len(lines) + 1
        line = given.get(number, _WIDE if number <= wide else _FILL)
        lines.append(line)
        size += len(line.encode("utf-8")) + 1
    lines.append("y" * (total - size - 1))
    assert _size(lines) == total
    return lines


def _write(path: Path, lines: list[str], newline: str = "\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(line + newline for line in lines).encode("utf-8"))


def _cut_line(lines: list[str], budget: int, newline: str = "\n") -> int | None:
    """The line that holds the budget's last byte, or None when the whole file fits."""
    if _size(lines, newline) <= budget:
        return None
    size = 0
    for number, line in enumerate(lines, start=1):
        size += len(line.encode("utf-8")) + len(newline)
        if size >= budget:
            return number
    raise AssertionError("unreachable: the file is over the budget")


def _char_cut_line(lines: list[str], budget: int) -> int:
    """The line a count of characters instead of bytes would give: the wrong answer."""
    size = 0
    for number, line in enumerate(lines, start=1):
        size += len(line) + 1
        if size >= budget:
            return number
    return len(lines)


def _headings_from(lines: list[str], first: int) -> list[tuple[int, str]]:
    return [
        (number, line)
        for number, line in enumerate(lines, start=1)
        if number >= first and line.startswith("#")
    ]


def _lint(
    capsys: pytest.CaptureFixture[str], root: Path, *argv: str
) -> tuple[int, list[str]]:
    code = main(["lint", *(argv or ("instructions",)), "--project", str(root)])
    return code, capsys.readouterr().out.splitlines()


def _bytes_line(out: list[str], name: str) -> int | None:
    pattern = re.compile(rf"^instructions: {re.escape(name)}: (\d+) bytes$")
    found = [int(match[1]) for line in out if (match := pattern.match(line))]
    assert len(found) <= 1, out
    return found[0] if found else None


def _global_line(out: list[str]) -> tuple[str, int] | None:
    pattern = re.compile(r"^instructions: global file (\S+): (\d+) bytes\b")
    found = [
        (match[1], int(match[2])) for line in out if (match := pattern.match(line))
    ]
    assert len(found) <= 1, out
    return found[0] if found else None


def _budget(out: list[str]) -> tuple[int, str]:
    found = [
        (int(match[1]), match[2]) for line in out if (match := _BUDGET_RE.match(line))
    ]
    assert len(found) == 1, out
    return found[0]


def _verdict(out: list[str]) -> tuple[int, int, bool, int | None]:
    """(total, budget, over, the cut line) from the one verdict line."""
    found = [match for line in out if (match := _VERDICT_RE.match(line))]
    assert len(found) == 1, out
    match = found[0]
    over = match[3] != "fits"
    ends = _ENDS_RE.search(match[5])
    if over:
        assert int(match[4]) == int(match[1]) - int(match[2]), match[0]
    else:
        assert match[5] == f", {int(match[2]) - int(match[1])} bytes left", match[0]
    return int(match[1]), int(match[2]), over, int(ends[2]) if ends else None


def _listed(out: list[str], name: str = "AGENTS.md") -> list[tuple[int, str]]:
    found = [match for line in out if (match := _HEADING_RE.match(line))]
    assert all(match[1] == name for match in found), out
    return [(int(match[2]), match[3]) for match in found]


def _notes(out: list[str], where: str) -> list[str]:
    return [line for line in out if line.startswith(f"{where}:") and ": NOTE: " in line]


def _tracking(budget_text: str) -> str | None:
    match = _TRACKING_RE.search(budget_text)
    return match[1] if match else None


def _project(root: Path, lines: list[str] | None = None) -> Path:
    (root / ".ai").mkdir(parents=True, exist_ok=True)
    if lines is not None:
        _write(root / "AGENTS.md", lines)
    return root


def _git(root: Path, *args: str) -> None:
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"git {' '.join(args)} failed: {done.stderr}"


def _repository(root: Path) -> None:
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")


# --- C-24: the bytes, the budget, the cut line and every heading after it -----------------------


def test_tc201_a_file_under_the_default_fits_and_one_over_it_gets_the_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-201: 20,000 bytes fit the default 32,768 with no heading listed and no NOTE; the same
    headings in a 40,000-byte file are over, the positive that the silence can break."""
    fixed = {3: "# Rules", 150: "## Middle"}
    root = _project(tmp_path / "fits", _doc(20000, fixed))

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _bytes_line(out, "AGENTS.md") == 20000
    budget, source = _budget(out)
    assert budget == _DEFAULT
    assert "default" in source and _CONFIG not in source, source
    assert _verdict(out) == (20000, _DEFAULT, False, None)
    assert _listed(out) == []
    assert not [line for line in out if "NOTE" in line], out
    assert _global_line(out) is None

    over = _project(tmp_path / "over", _doc(40000, fixed))
    code, out = _lint(capsys, over)
    assert code == 0, out
    assert _verdict(out)[2], out
    assert len(_notes(out, "AGENTS.md")) == 1, out


def test_tc202_the_cut_line_counts_bytes_not_characters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-202: 40,000 bytes, 1,287 three-byte characters before byte 32,768, headings on both sides
    of it: the cut line is the line that holds byte 32,768, never the one a character count gives,
    and exactly the headings from that line on are listed, in order, with a NOTE."""
    fixed = {
        2: "# Rules",
        100: "## Before the cut",
        340: "## Past the cut",
        380: "## Further past",
        395: "### Last heading",
    }
    lines = _doc(40000, fixed, wide=40)
    cut = _cut_line(lines, _DEFAULT)
    assert cut is not None
    assert sum(line.count(_WIDE[0]) for line in lines[:cut]) == 39 * 33 >= 1000
    # The data discriminates: a count of characters would cut 26 lines later, past a heading.
    assert _char_cut_line(lines, _DEFAULT) > 340 > cut
    root = _project(tmp_path, lines)

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _bytes_line(out, "AGENTS.md") == 40000
    assert _verdict(out) == (40000, _DEFAULT, True, cut)
    assert _listed(out) == _headings_from(lines, cut)
    assert [title for _, title in _listed(out)] == [
        "## Past the cut",
        "## Further past",
        "### Last heading",
    ]
    assert len(_notes(out, "AGENTS.md")) == 1, out
    assert out[-1] == "LINT PASSED (0 finding(s))", out


# 95 % of 32,768 bytes is 31,129.6
@pytest.mark.parametrize(
    ("total", "notes"), [(31129, 0), (31130, 1), (_DEFAULT, 1), (0, 0)]
)
def test_a_file_that_fits_says_how_many_bytes_are_left_with_a_note_from_95_percent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], total: int, notes: int
) -> None:
    """Whoever adds a rule reads whether it still fits before the file is over. `_verdict` holds the
    bytes left to the difference; the NOTE repeats them and never fails the run."""
    root = _project(tmp_path, _doc(total) if total else [])
    code, out = _lint(capsys, root)
    assert code == 0, out
    assert _verdict(out) == (total, _DEFAULT, False, None)
    found = _notes(out, "AGENTS.md")
    assert len(found) == notes, out
    assert all(f"{_DEFAULT - total} bytes left" in note for note in found), out


@pytest.mark.parametrize(("size", "budget", "notes"), [(950, 1000, 1), (0, 0, 0)])
def test_the_note_near_the_limit_comes_at_95_percent_itself_and_never_for_an_empty_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    size: int,
    budget: int,
    notes: int,
) -> None:
    root = _project(tmp_path, _doc(size) if size else [])
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text(f"project_doc_max_bytes = {budget}\n", encoding="utf-8")
    code, out = _lint(capsys, root)
    assert code == 0, out
    assert _verdict(out) == (size, budget, False, None)
    assert len(_notes(out, "AGENTS.md")) == notes, out


def test_the_note_near_the_limit_counts_the_files_above(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A service's file of 11,500 bytes below a top one of 20,000: 31,500 of the one budget."""
    _repository(tmp_path)
    _write(tmp_path / "AGENTS.md", _doc(20000))
    service = _project(tmp_path / "service", _doc(11500))
    code, out = _lint(capsys, service)
    assert code == 0, out
    assert _verdict(out) == (31500, _DEFAULT, False, None)
    (note,) = [line for line in out if ": NOTE: " in line]
    assert "with the files above it" in note and "1268 bytes left" in note, note


@pytest.mark.parametrize("total", [_DEFAULT, _DEFAULT + 1])
def test_tc203_a_file_of_exactly_the_budget_fits_and_one_byte_more_is_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], total: int
) -> None:
    """TC-203: ASCII files of 32,768 and 32,769 bytes, the last line no heading. At 32,768 the NOTE
    says that 0 bytes are left and nothing is cut, where the `>=` of `SIZE_LIMIT`'s comment would
    call it over; at 32,769 the NOTE says over, the cut line is the last line, and no heading is
    listed."""
    lines = _doc(total, {3: "## Early"})
    root = _project(tmp_path, lines)

    code, out = _lint(capsys, root)

    assert code == 0, out
    over = total > _DEFAULT
    assert _verdict(out) == (total, _DEFAULT, over, len(lines) if over else None)
    assert _cut_line(lines, _DEFAULT) == (len(lines) if over else None)
    assert _listed(out) == []
    (note,) = _notes(out, "AGENTS.md")
    assert ("over Codex's budget" if over else "0 bytes left") in note, note


def test_tc204_the_bytes_are_the_bytes_on_disk_carriage_returns_included(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-204: one text of 100 lines, 32,700 bytes with LF and 32,800 with CRLF. The LF file fits;
    the CRLF file is 32,800 bytes and over, never the 32,700 a text-mode read gives."""
    lines = [f"line {n:03d} " + "w" * 317 for n in range(1, 101)]
    assert {len(line) for line in lines} == {326}
    lf = _project(tmp_path / "lf")
    _write(lf / "AGENTS.md", lines)
    crlf = _project(tmp_path / "crlf")
    _write(crlf / "AGENTS.md", lines, newline="\r\n")
    assert (lf / "AGENTS.md").stat().st_size == 32700
    assert (crlf / "AGENTS.md").stat().st_size == 32800

    code, out = _lint(capsys, lf)
    assert code == 0, out
    assert _verdict(out) == (32700, _DEFAULT, False, None)
    assert not [note for note in _notes(out, "AGENTS.md") if "over" in note], out

    code, out = _lint(capsys, crlf)
    assert code == 0, out
    cut = _cut_line(lines, _DEFAULT, newline="\r\n")
    assert cut == 100  # byte 32,768 lies on the last line
    assert _bytes_line(out, "AGENTS.md") == 32800
    assert _verdict(out) == (32800, _DEFAULT, True, cut)
    assert _listed(out) == []
    assert len(_notes(out, "AGENTS.md")) == 1, out


def _after_line(k: int, newline_byte: int) -> list[str]:
    """40,000 bytes: `## Before` on line 5, line k padded so that its newline is byte
    `newline_byte`, `## After` on line k+1 and `## Later` on line 350."""
    head = [_FILL] * (k - 1)
    head[4] = "## Before"
    head.append("z" * (newline_byte - _size(head) - 1))
    fixed = dict(enumerate(head, start=1))
    return _doc(40000, {**fixed, k + 1: "## After", 350: "## Later"})


def test_tc205_a_budget_that_ends_on_a_newline_cuts_from_the_next_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-205: line k's newline is byte 32,768 and line k+1 is `## After`: the cut line is k and
    `## After` is the first heading listed; `## Before` above it is not."""
    k = 328
    lines = _after_line(k, _DEFAULT)
    assert _size(lines[:k]) == _DEFAULT
    assert _cut_line(lines, _DEFAULT) == k
    root = _project(tmp_path, lines)

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _verdict(out) == (40000, _DEFAULT, True, k)
    assert _listed(out) == [(k + 1, "## After"), (350, "## Later")]


def test_tc206_a_budget_that_ends_inside_a_heading_lists_that_heading(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-206: line k's newline is byte 32,767, so the budget ends on `## After`'s first byte: the
    cut line is k+1 and `## After` is listed, since its section is lost (G-9)."""
    k = 328
    lines = _after_line(k, _DEFAULT - 1)
    assert _size(lines[:k]) == _DEFAULT - 1
    assert _cut_line(lines, _DEFAULT) == k + 1
    root = _project(tmp_path, lines)

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _verdict(out) == (40000, _DEFAULT, True, k + 1)
    assert _listed(out) == [(k + 1, "## After"), (350, "## Later")]


def test_a_heading_inside_a_fenced_block_is_not_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A `#` comment in a fenced shell block past the cut is no heading; a real one beside it is."""
    fixed = {340: "```bash", 341: "# a shell comment", 342: "```", 360: "## Real"}
    lines = _doc(40000, fixed)
    root = _project(tmp_path, lines)

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _listed(out) == [(360, "## Real")]


# --- C-25: the budget comes from the project config or the default -------------------------------


def test_tc207_a_committed_config_sets_the_budget_and_is_reported_as_tracked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-207: 40,000 bytes under a committed config of 65,536 fit, the budget's source the config,
    reported as tracked; exit 0."""
    root = _project(tmp_path, _doc(40000, {3: "## Rules"}))
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text("project_doc_max_bytes = 65536\n", encoding="utf-8")
    _repository(root)
    _git(root, "add", "--", "AGENTS.md", _CONFIG)
    _git(root, "commit", "-q", "-m", "the fixture")

    code, out = _lint(capsys, root)

    assert code == 0, out
    budget, source = _budget(out)
    assert budget == 65536
    assert _tracking(source) == "tracked", source
    assert _verdict(out) == (40000, 65536, False, None)
    assert not [line for line in out if "NOTE" in line], out


def test_tc208_a_config_below_the_default_is_the_budget(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-208: 20,000 bytes under a config of 16,384 are over, the cut line the line that holds
    byte 16,384; never the fit that taking the larger of the two budgets gives."""
    lines = _doc(
        20000, {3: "## Rules", 120: "## Middle", 170: "## Past", 190: "## Last"}
    )
    cut = _cut_line(lines, 16384)
    assert cut is not None and 120 < cut < 170
    root = _project(tmp_path, lines)
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text("project_doc_max_bytes = 16384\n", encoding="utf-8")

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _budget(out)[0] == 16384
    assert _verdict(out) == (20000, 16384, True, cut)
    assert _listed(out) == [(170, "## Past"), (190, "## Last")]
    assert len(_notes(out, "AGENTS.md")) == 1, out
    assert not _notes(out, _CONFIG), out


def test_tc209_a_valid_config_without_the_key_leaves_the_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-209: a valid config that sets no `project_doc_max_bytes` gives the default with no config
    NOTE, and the 40,000 bytes get the over NOTE."""
    root = _project(tmp_path, _doc(40000))
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text('model = "a-model"\n', encoding="utf-8")

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _budget(out)[0] == _DEFAULT
    assert not _notes(out, _CONFIG), out
    assert _verdict(out)[:3] == (40000, _DEFAULT, True)
    assert len(_notes(out, "AGENTS.md")) == 1, out


@pytest.mark.parametrize(
    "config",
    [
        "project_doc_max_bytes = = 65536\n",
        'project_doc_max_bytes = "64k"\n',
        "project_doc_max_bytes = -1\n",
        "project_doc_max_bytes = true\n",
    ],
    ids=["not-toml", "a-string", "negative", "a-boolean"],
)
def test_tc210_a_config_that_cannot_be_used_gives_a_note_and_the_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], config: str
) -> None:
    """TC-210 (a), (b), (d), (e): a config that is not TOML, or whose value is not an integer of 0
    or more (a boolean is none), gives a NOTE that it could not be used and the budget 32,768,
    marked as measured against the default; the over NOTE still comes, and the run exits 0."""
    root = _project(tmp_path, _doc(40000))
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text(config, encoding="utf-8")

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert len(_notes(out, _CONFIG)) == 1, out
    budget, source = _budget(out)
    assert budget == _DEFAULT
    assert "measured against" in source and "default" in source, source
    assert _verdict(out)[:3] == (40000, _DEFAULT, True)
    assert len(_notes(out, "AGENTS.md")) == 1, out


def test_tc210c_a_budget_of_zero_puts_the_whole_file_past_the_cut(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-210 (c), CH-54: `project_doc_max_bytes = 0` is a budget of 0, as Codex reads it: its
    loader returns no project instructions at 0 (`codex-rs/core/src/agents_md.rs`). So the budget
    is 0 from the config, the cut is before line 1, every `#` heading is listed, the first one on
    line 1 among them, and the over NOTE stands on line 1; no config NOTE, exit 0. Never the fit
    against the default that 40,000 bytes under 65,536 or a NOTE-and-default would give. An empty
    file under the same budget fits: nothing of it is lost."""
    lines = _doc(40000, {1: "# Rules", 3: "## Early", 300: "## Late"})
    root = _project(tmp_path, lines)
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text("project_doc_max_bytes = 0\n", encoding="utf-8")

    code, out = _lint(capsys, root)

    assert code == 0, out
    budget, source = _budget(out)
    assert budget == 0
    assert source.startswith(f"from {_CONFIG} ("), source
    assert not _notes(out, _CONFIG), out
    assert _verdict(out) == (40000, 0, True, 1)
    assert [line for line in out if line.endswith("ends before AGENTS.md line 1")], out
    assert _listed(out) == _headings_from(lines, 1)
    assert [title for _, title in _listed(out)] == ["# Rules", "## Early", "## Late"]
    notes = _notes(out, "AGENTS.md")
    assert len(notes) == 1 and notes[0].startswith("AGENTS.md:1: NOTE: "), out
    assert out[-1] == "LINT PASSED (0 finding(s))", out

    (root / "AGENTS.md").write_bytes(b"")
    code, out = _lint(capsys, root)
    assert code == 0, out
    assert _verdict(out) == (0, 0, False, None)
    assert not _notes(out, "AGENTS.md"), out


def test_tc211_an_untracked_config_applies_on_this_machine_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-211: a config of 65,536 that git does not track sets the budget, reported as untracked,
    this machine only, and 40,000 bytes get no over NOTE."""
    root = _project(tmp_path, _doc(40000))
    _repository(root)
    _git(root, "add", "--", "AGENTS.md")
    _git(root, "commit", "-q", "-m", "the fixture")
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text("project_doc_max_bytes = 65536\n", encoding="utf-8")

    code, out = _lint(capsys, root)

    assert code == 0, out
    budget, source = _budget(out)
    assert budget == 65536
    assert _tracking(source) == "untracked: this machine only", source
    assert _verdict(out) == (40000, 65536, False, None)
    assert not [line for line in out if "NOTE" in line], out


@pytest.mark.parametrize("variable", ["GIT_DIR", "GIT_INDEX_FILE"])
def test_a_tracked_config_is_tracked_whatever_repository_a_variable_names(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
) -> None:
    """Git sets these variables for a hook, and they win over the folder git runs in: a config
    that is tracked read as untracked when the hook was another repository's."""
    root = _project(tmp_path / "project", _doc(100))
    _write(root / _CONFIG, ["project_doc_max_bytes = 65536"])
    _repository(root)
    _git(root, "add", "-A")
    stranger = tmp_path / "stranger"
    stranger.mkdir()
    _repository(stranger)
    named = {"GIT_DIR": ".git", "GIT_INDEX_FILE": ".git/index"}[variable]

    monkeypatch.setenv(variable, str(stranger / named))
    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _tracking(_budget(out)[1]) == "tracked", out


def test_a_hook_in_a_linked_worktree_reports_a_tracked_config_below_the_top(
    tmp_path: Path,
) -> None:
    """The case as git makes it, with a commit that runs a real hook. In a linked worktree git
    gives the hook that worktree's `GIT_DIR`, and with it takes the folder it runs in for the top,
    so the tracked config of a project below the top read as untracked."""
    top = tmp_path / "top"
    _write(
        _project(top / "proj", _doc(100)) / _CONFIG, ["project_doc_max_bytes = 65536"]
    )
    _repository(top)
    _git(top, "add", "-A")
    _git(top, "commit", "-q", "-m", "the fixture")
    linked = tmp_path / "linked"
    _git(top, "worktree", "add", "-q", "-b", "linked", str(linked))
    said = tmp_path / "said.txt"
    hook = tmp_path / "hooks" / "pre-commit"
    _write(
        hook,
        [
            "#!/bin/sh",
            f"exec > '{said.as_posix()}'",
            'echo "GIT_DIR=$GIT_DIR"',
            f"exec '{Path(sys.executable).as_posix()}' -B -m lemmi_ai_kit lint instructions"
            f" --project '{(linked / 'proj').as_posix()}'",
        ],
    )
    hook.chmod(0o755)

    hooks = f"core.hooksPath={hook.parent.as_posix()}"
    _git(linked, "-c", hooks, "commit", "-q", "--allow-empty", "-m", "run the hook")

    given, *out = said.read_text(encoding="utf-8").splitlines()
    assert Path(given.removeprefix("GIT_DIR=")).name == "linked", given
    assert _tracking(_budget(out)[1]) == "tracked", out


def test_a_config_not_found_tracked_names_a_git_dir_that_is_not_used(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`GIT_DIR` may be the one way to a project's own git folder, which looks like a hook that
    names another repository. The config that folder tracks then reads as untracked inside another
    checkout, and as unanswered outside one, and the line says why. The controls are the same
    folder without the variable, and with a `.git` file that names the git folder."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    root = _project(tmp_path / "project", _doc(100))
    _write(root / _CONFIG, ["project_doc_max_bytes = 65536"])
    _repository(root)
    _git(root, "add", "-A")
    git_dir = tmp_path / "apart.git"
    (root / ".git").rename(git_dir)

    def tracking(*, git_dir_set: bool) -> str | None:
        with monkeypatch.context() as hook:
            if git_dir_set:
                hook.setenv("GIT_DIR", str(git_dir))
                hook.setenv("GIT_WORK_TREE", str(root))
            code, out = _lint(capsys, root)
        assert code == 0, out
        return _tracking(_budget(out)[1])

    alone = [tracking(git_dir_set=each) for each in (False, True)]
    _repository(tmp_path)
    inside = [tracking(git_dir_set=each) for each in (False, True)]
    (root / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
    named = tracking(git_dir_set=True)

    unanswered = "git could not answer whether it is tracked"
    untracked = "untracked: this machine only"
    said = "; GIT_DIR is set and is not used"
    assert alone == [unanswered, f"{unanswered}{said}"]
    assert inside == [untracked, f"{untracked}{said}"]
    assert named == "tracked"


def test_tc221_outside_a_git_work_tree_the_tracking_is_git_could_not_answer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-221: a config of 65,536 in a folder that is not a git work tree sets the budget, its
    tracking "git could not answer", never tracked or untracked; no over NOTE; exit 0.
    `GIT_CEILING_DIRECTORIES` is an input git reads: it stops git looking above the test folder."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    root = _project(tmp_path / "project", _doc(40000))
    (root / ".codex").mkdir()
    (root / _CONFIG).write_text("project_doc_max_bytes = 65536\n", encoding="utf-8")

    code, out = _lint(capsys, root)

    assert code == 0, out
    budget, source = _budget(out)
    assert budget == 65536
    tracking = _tracking(source)
    assert tracking is not None and "git could not answer" in tracking, source
    assert "untracked" not in tracking and tracking != "tracked", source
    assert _verdict(out) == (40000, 65536, False, None)
    assert not [line for line in out if "NOTE" in line], out


# --- C-26: the files Codex loads for a session at the root, the global file included -------------


def test_tc212_the_root_override_is_read_instead_of_agents_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-212: `AGENTS.override.md` of 1,000 bytes beside an `AGENTS.md` of 40,000: 1,000 bytes are
    measured, and they fit; never 40,000 or 41,000."""
    root = _project(tmp_path, _doc(40000))
    _write(root / "AGENTS.override.md", _doc(1000))

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _bytes_line(out, "AGENTS.override.md") == 1000
    assert _bytes_line(out, "AGENTS.md") is None
    assert _verdict(out) == (1000, _DEFAULT, False, None)


@pytest.mark.parametrize(
    ("files", "global_name", "global_bytes"),
    [
        ({"AGENTS.md": 1000}, "$CODEX_HOME/AGENTS.md", 1000),
        (
            {"AGENTS.override.md": 500, "AGENTS.md": 1000},
            "$CODEX_HOME/AGENTS.override.md",
            500,
        ),
        ({"AGENTS.md": 1000}, "~/.codex/AGENTS.md", 1000),
        ({"AGENTS.md": 36000}, "$CODEX_HOME/AGENTS.md", 36000),
    ],
    ids=["codex-home", "codex-home-override", "home-codex", "global-over-the-budget"],
)
def test_tc213_the_global_file_is_reported_on_its_own_line_and_spends_none_of_the_budget(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    files: dict[str, int],
    global_name: str,
    global_bytes: int,
) -> None:
    """TC-213's rows 2 to 4: an AGENTS.md of 32,000 bytes beside a global file fits, the global
    file's bytes on their own line and never in the total. Codex's source decides it:
    `codex-rs/core/src/agents_md.rs` spends `project_doc_max_bytes` on project files only, and
    `codex-rs/codex-home/src/instructions/mod.rs` reads the global file whole, with no limit, so
    a global file larger than the whole budget changes nothing. The positive: a 33,000-byte
    AGENTS.md beside the same global file is over, cut on the line that holds its own byte
    32,768, as with no global file, never on the earlier line a shared budget gives. Row 4 unsets
    `CODEX_HOME` and points `HOME` and `USERPROFILE` at a test folder, inputs the check reads, so
    the global file comes from `~/.codex` and never from the machine's own home. No absolute path
    is printed."""
    if global_name.startswith("~"):
        home = tmp_path / "home"
        monkeypatch.delenv("CODEX_HOME")
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv("USERPROFILE", str(home))
        folder = home / ".codex"
    else:
        folder = tmp_path / "codex-home"
    for name, size in files.items():
        _write(folder / name, _doc(size))
    root = _project(tmp_path / "project", _doc(32000, {3: "## Rules", 321: "## Last"}))

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _global_line(out) == (global_name, global_bytes)
    assert _bytes_line(out, "AGENTS.md") == 32000
    assert _verdict(out) == (32000, _DEFAULT, False, None)
    assert not _listed(out), out
    (note,) = [line for line in out if "NOTE" in line]
    assert "768 bytes left" in note, note

    lines = _doc(
        33000,
        {3: "## Rules", 300: "## Near the end", 328: "## Within", 333: "## Past"},
    )
    cut = _cut_line(lines, _DEFAULT)
    shared = _cut_line(lines, max(_DEFAULT - global_bytes, 1))
    assert cut is not None and shared is not None and shared < cut
    assert _headings_from(lines, cut) == [(333, "## Past")]
    _write(root / "AGENTS.md", lines)

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _global_line(out) == (global_name, global_bytes)
    assert _verdict(out) == (33000, _DEFAULT, True, cut)
    assert _listed(out) == [(333, "## Past")]
    assert len(_notes(out, "AGENTS.md")) == 1, out
    assert not [line for line in out if global_name in line and "NOTE" in line], out
    assert not [line for line in out if str(tmp_path) in line], out


def _service_folder(top: Path, above: int, own: Mapping[int, str]) -> Path:
    """A repository at `top` whose `AGENTS.md` holds `above` bytes, and in it the folder `apps/web`
    with one of 20,000 bytes that holds the headings `own`; returns the folder."""
    _write(top / "AGENTS.md", _doc(above))
    _repository(top)
    return _project(top / "apps" / "web", _doc(20000, own))


def test_a_folder_is_measured_with_the_files_above_it_in_its_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A service folder's `AGENTS.md` of 20,000 bytes below a top one of 20,000: each fits the
    budget alone and the two do not. The verdict is on the 40,000 bytes, the budget ends on the
    folder's line that holds byte 12,768 of its file, the heading after it is listed as cut, and a
    NOTE says so. The control, the same folder as a repository of its own, fits."""
    headings = {2: "## Kept", 190: "### Project rules"}
    folder = _service_folder(tmp_path / "shop", 20000, headings)
    own = _doc(20000, headings)

    code, out = _lint(capsys, folder)

    assert code == 0, out
    assert _bytes_line(out, "AGENTS.md") == 20000
    assert any(line.startswith("instructions: ../../AGENTS.md: 20000 ") for line in out)
    cut = _cut_line(own, _DEFAULT - 20000)
    assert _verdict(out) == (40000, _DEFAULT, True, cut), out
    assert _listed(out) == [(190, "### Project rules")]
    assert len(_notes(out, "AGENTS.md")) == 1, out

    _repository(folder)
    code, out = _lint(capsys, folder)
    assert (code, _verdict(out)) == (0, (20000, _DEFAULT, False, None)), out


def test_a_folder_whose_files_above_spend_the_whole_budget_gets_none_of_its_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The top file alone is past the budget, so nothing is left for the folder's: the budget ends
    before its line 1 and every heading of it is cut."""
    headings = {2: "## First", 190: "### Project rules"}
    folder = _service_folder(tmp_path / "shop", _DEFAULT + 100, headings)

    code, out = _lint(capsys, folder)

    assert code == 0, out
    assert _verdict(out) == (_DEFAULT + 20100, _DEFAULT, True, 1), out
    assert _listed(out) == [(2, "## First"), (190, "### Project rules")]


def test_the_top_folders_config_sets_the_budget_of_a_folder_with_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`project_doc_max_bytes = 65536` in the top folder's `.codex/config.toml`, the way out the kit
    names: the folder's 40,000 bytes then fit, and the budget line names that file. A config of the
    folder's own that sets another budget is nearer and wins."""
    top = tmp_path / "shop"
    folder = _service_folder(top, 20000, {})
    _write(top / ".codex" / "config.toml", ["project_doc_max_bytes = 65536"])

    code, out = _lint(capsys, folder)

    assert (code, _verdict(out)) == (0, (40000, 65536, False, None)), out
    assert "../../.codex/config.toml (" in _budget(out)[1], out

    _write(folder / ".codex" / "config.toml", ["project_doc_max_bytes = 30000"])
    code, out = _lint(capsys, folder)
    assert _verdict(out)[:3] == (40000, 30000, True), out


def test_a_file_above_that_cannot_be_read_withholds_the_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder stands at the top `AGENTS.md`, so the bytes read before the folder's own are not
    known: NOT CHECKED names it, the exit is 2 and no verdict is printed."""
    folder = _service_folder(tmp_path / "shop", 1000, {})
    (tmp_path / "shop" / "AGENTS.md").unlink()
    (tmp_path / "shop" / "AGENTS.md").mkdir()

    code, out = _lint(capsys, folder)

    assert code == 2, out
    assert any(line.startswith("NOT CHECKED: ../../AGENTS.md ") for line in out), out
    assert not any(_VERDICT_RE.match(line) for line in out), out


def test_tc214_a_nested_agents_md_is_not_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-214: a root AGENTS.md of 1,000 bytes and a `sub/AGENTS.md` of 40,000: a session started
    at the root loads only the first, so 1,000 bytes fit."""
    root = _project(tmp_path, _doc(1000))
    _write(root / "sub" / "AGENTS.md", _doc(40000))

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _verdict(out) == (1000, _DEFAULT, False, None)


@pytest.mark.parametrize(
    ("override", "agents", "expected"),
    [
        ("", "fill", ("$CODEX_HOME/AGENTS.md", 1000)),
        (" \t\r\n\u3000\xa0\n", "fill", ("$CODEX_HOME/AGENTS.md", 1000)),
        ("  \n", "\n\n", None),
        ("\x1c\n", "fill", ("$CODEX_HOME/AGENTS.override.md", 2)),
    ],
    ids=["empty", "whitespace", "both-blank", "a-separator-is-text"],
)
def test_the_global_folder_skips_a_blank_file_as_codex_does_and_the_root_does_not(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    override: str,
    agents: str,
    expected: tuple[str, int] | None,
) -> None:
    """Codex takes the first global file that holds more than whitespace, as Rust's `trim`
    reads it (the Unicode White_Space characters, so U+001C is text), and loads none when both
    are blank; at the project root it takes `AGENTS.override.md` whenever a file stands there,
    an empty one included. So an empty root override is measured, 0 bytes, and the 40,000-byte
    root AGENTS.md beside it never is."""
    home = tmp_path / "codex-home"
    (home / "AGENTS.override.md").write_bytes(override.encode("utf-8"))
    if agents == "fill":
        _write(home / "AGENTS.md", _doc(1000))
    else:
        (home / "AGENTS.md").write_bytes(agents.encode("utf-8"))
    root = _project(tmp_path / "project", _doc(40000))
    (root / "AGENTS.override.md").write_bytes(b"")

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _global_line(out) == expected, out
    assert _bytes_line(out, "AGENTS.override.md") == 0
    assert _bytes_line(out, "AGENTS.md") is None
    assert _verdict(out) == (0, _DEFAULT, False, None)


# --- C-27: a file the check cannot read is NOT CHECKED, exit 2, never a fit -----------------------


def test_tc215_a_root_file_that_cannot_be_read_is_not_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-215 (a): a folder at the root `AGENTS.md` is NOT CHECKED naming the file, exit 2, and no
    verdict."""
    first = _project(tmp_path / "a")
    (first / "AGENTS.md").mkdir()

    code, out = _lint(capsys, first)

    assert code == 2, out
    assert [line for line in out if line.startswith("NOT CHECKED: AGENTS.md ")], out
    assert "AGENTS.md" in out[-1] and out[-1].startswith("LINT NOT CHECKED"), out
    assert not [line for line in out if _VERDICT_RE.match(line)], out


@pytest.mark.parametrize(
    ("shape", "named"),
    [
        ("a-folder", "$CODEX_HOME/AGENTS.md"),
        ("a-link-to-nothing", "$CODEX_HOME/AGENTS.md"),
        ("codex-home-is-a-file", "$CODEX_HOME/AGENTS.override.md"),
    ],
)
def test_tc215b_a_global_file_that_cannot_be_read_is_a_note_and_the_verdict_stands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], shape: str, named: str
) -> None:
    """TC-215 (b), CH-55: a global file that cannot be read (a folder, a link to nothing, or an
    `OSError` such as `NotADirectoryError` when `CODEX_HOME` names a file) spends none of the
    budget (CH-53), so it withholds nothing: a NOTE names it, the root file's verdict is given,
    fits or over, and both `lint instructions` and `lint all` exit 0. No global bytes line is
    printed for it. The positive: with the shape gone, the global file is read and gets its
    bytes line, and the NOTE goes."""
    home = tmp_path / "codex-home"
    if shape == "a-folder":
        (home / "AGENTS.md").mkdir()
    elif shape == "a-link-to-nothing":
        (home / "AGENTS.md").symlink_to(home / "missing.md")
    else:
        home.rmdir()
        home.write_text("not a folder\n", encoding="utf-8")
    root = _project(tmp_path / "project", _doc(1000))

    for argv in (("instructions",), ("all",)):
        code, out = _lint(capsys, root, *argv)

        assert code == 0, (argv, out)
        notes = _notes(out, named)
        assert len(notes) == 1 and notes[0].startswith(f"{named}:1: NOTE: "), out
        assert "cannot be read" in notes[0], notes
        assert not [line for line in out if line.startswith("NOT CHECKED")], out
        assert _global_line(out) is None, out
        assert _verdict(out) == (1000, _DEFAULT, False, None)
        assert out[-1] == "LINT PASSED (0 finding(s))", out

    # The verdict stands when it is over, too: the over NOTE comes beside the global one.
    lines = _doc(40000, {3: "## Rules", 350: "## Past"})
    _write(root / "AGENTS.md", lines)
    code, out = _lint(capsys, root)
    assert code == 0, out
    assert _verdict(out) == (40000, _DEFAULT, True, _cut_line(lines, _DEFAULT))
    assert _listed(out) == [(350, "## Past")]
    assert len(_notes(out, "AGENTS.md")) == 1 and len(_notes(out, named)) == 1, out

    if shape == "a-folder":
        (home / "AGENTS.md").rmdir()
    elif shape == "a-link-to-nothing":
        (home / "AGENTS.md").unlink()
    else:
        home.unlink()
        home.mkdir()
    _write(home / "AGENTS.md", _doc(500))
    code, out = _lint(capsys, root)
    assert code == 0, out
    assert _global_line(out) == ("$CODEX_HOME/AGENTS.md", 500)
    assert not _notes(out, named), out


def test_tc216_lint_all_includes_the_instructions_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-216: `lint all` (a) prints the instructions report's bytes line for a 20,000-byte
    AGENTS.md; (b) exits 2 for a folder at the root `AGENTS.md`, its NOT CHECKED line naming
    `AGENTS.md`, and no usage error."""
    root = _project(tmp_path / "a", _doc(20000))

    code, out = _lint(capsys, root, "all")

    assert code == 0, out
    assert _bytes_line(out, "AGENTS.md") == 20000
    assert out[-1] == "LINT PASSED (0 finding(s))", out

    blocked = _project(tmp_path / "b")
    (blocked / "AGENTS.md").mkdir()

    code, out = _lint(capsys, blocked, "all")

    assert code == 2, out
    assert [line for line in out if line.startswith("NOT CHECKED: AGENTS.md ")], out
    assert out[-1].startswith("LINT NOT CHECKED") and "AGENTS.md" in out[-1], out
    assert not [line for line in out if line.startswith("error:")], out


@pytest.mark.parametrize("shape", ["a-folder", "a-link-to-nothing", "a-file-at-.codex"])
def test_a_config_it_cannot_read_is_not_checked_and_gives_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], shape: str
) -> None:
    """Design 2a: a file the check cannot read is NOT CHECKED, exit 2, and the config is one: its
    budget may be smaller than the default, so a fit against the default could be false (here 500
    bytes, which a 1,000-byte AGENTS.md is over). A config that is read but does not parse keeps
    its NOTE and the default (TC-210). The positive: with the shape gone and that config readable,
    the run measures and is over."""
    root = _project(tmp_path, _doc(1000))
    config = root / _CONFIG
    if shape == "a-folder":
        config.mkdir(parents=True)
    elif shape == "a-link-to-nothing":
        config.parent.mkdir()
        config.symlink_to(root / ".codex" / "missing.toml")
    else:
        (root / ".codex").write_text("project_doc_max_bytes = 500\n", encoding="utf-8")

    for argv in (("instructions",), ("all",)):
        code, out = _lint(capsys, root, *argv)

        assert code == 2, (argv, out)
        assert [
            line
            for line in out
            if line.startswith(f"NOT CHECKED: {_CONFIG} cannot be read")
        ], out
        assert out[-1].startswith("LINT NOT CHECKED") and _CONFIG in out[-1], out
        assert not [line for line in out if _VERDICT_RE.match(line)], out
        assert not [line for line in out if _BUDGET_RE.match(line)], out

    if shape == "a-folder":
        config.rmdir()
    elif shape == "a-link-to-nothing":
        config.unlink()
    else:
        config.parent.unlink()
        config.parent.mkdir()
    config.write_text("project_doc_max_bytes = 500\n", encoding="utf-8")

    code, out = _lint(capsys, root)

    assert code == 0, out
    assert _verdict(out)[:3] == (1000, 500, True)
    assert len(_notes(out, "AGENTS.md")) == 1, out


def test_a_root_with_no_agents_md_is_not_found_as_the_other_single_file_targets_are(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """G-10: with no AGENTS.md at the root, `lint instructions` is the missing-file usage error and
    `lint all` says not found and, with nothing else to read, that it checked nothing; with one
    planted, both measure it."""
    root = _project(tmp_path)

    code, out = _lint(capsys, root)
    assert code == 2, out
    assert out == ["error: no such file: AGENTS.md (run `scaffold` to create it)"]

    code, out = _lint(capsys, root, "all")
    assert code == 2, out
    assert out[-1].startswith(
        "LINT NOT CHECKED (0 finding(s)): no file to check in "
    ), out
    assert "AGENTS.md: not found, skipped" in out
    assert _bytes_line(out, "AGENTS.md") is None

    _write(root / "AGENTS.md", _doc(1000))
    for argv in (("instructions",), ("all",)):
        code, out = _lint(capsys, root, *argv)
        assert code == 0, out
        assert _bytes_line(out, "AGENTS.md") == 1000, argv


def test_the_inventory_has_no_instructions_part(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--list-entries` lists the entries of the data files: named with `instructions` it is a
    usage error, as with `handoffs`, and under `all` the instructions are not measured."""
    root = _project(tmp_path, _doc(40000))

    code, out = _lint(capsys, root, "instructions", "--list-entries")
    assert code == 2, out
    assert out == ["error: --list-entries needs a data file target, not 'instructions'"]

    code, out = _lint(capsys, root, "all", "--list-entries")
    assert code == 0, out
    assert not [line for line in out if line.startswith("instructions:")], out
