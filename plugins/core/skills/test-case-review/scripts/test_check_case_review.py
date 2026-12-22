"""Tests for check_case_review.py, the test-case-review report checker.

Every test writes real files under tmp_path and drives the script's main() or one of its
functions, with the script loaded by path. Nothing is mocked and nothing in the code under
test is monkeypatched; the tests that need a working directory set it, an input the
checker reads, and standard input is passed to main() as bytes. One test runs the checker
in a child process that simulates Windows' text layer, replacing one library function
there and nothing in the checker. The reference tests read
the complete example, its Recheck, the re-review's Earlier findings and the fill-in
template from references/report-format.md, and the printed lines, the export and the leak
lines from references/checker.md, so the contract's own examples stay in step with the
checker. Each structure rule, gate check and cannot-measure condition is fired at a planted
copy of the example, an invocation, a vocabulary file or a leak-check input (C8 at the
export builder itself, which no input reaches). The parity tests compare the marked
vocabulary tables in references/ with vocabulary.json in both directions, and the link
test resolves every link of the skill's Markdown as installed; each fires at a plant first.

Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_check_case_review.py"
"""

import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parent
_SKILL = _SCRIPTS.parent
_REFERENCES = _SKILL / "references"
_VOCABULARY = _SCRIPTS / "vocabulary.json"
_SIBLING = "requirements-review"


def _load(name):
    """Import a sibling script BY PATH; it is registered so its dataclasses resolve."""
    spec = importlib.util.spec_from_file_location(
        f"{name}_under_test", _SCRIPTS / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


checker = _load("check_case_review")


def _skills_root():
    """The folder that holds the sibling skills: the installed layout first, where this
    skill sits beside them, else plugins/core/skills/ of a repository this test runs
    inside; None when neither exists, as in a build folder outside the repository."""
    if (_SKILL.parent / _SIBLING).is_dir():
        return _SKILL.parent
    for ancestor in _SKILL.parents:
        candidate = ancestor / "plugins" / "core" / "skills"
        if (candidate / _SIBLING).is_dir():
            return candidate
    return None


_NO_LAYOUT = (
    "the sibling skills are not installed beside this skill and no repository holds it, "
    "so a fact copied from requirements-review cannot be compared here"
)

_FORMAT = "report-format.md"
_CONTRACT = "checker.md"


def _reference_blocks(name):
    text = (_REFERENCES / name).read_text(encoding="utf-8")
    return re.findall(r"^```(\w*)\n(.*?)^```$", text, flags=re.M | re.S)


def _reference(name, info, start):
    found = [
        body
        for kind, body in _reference_blocks(name)
        if kind == info and body.startswith(start)
    ]
    assert len(found) == 1, (
        f"{name} holds {len(found)} {info} blocks starting {start!r}"
    )
    return found[0]


_BACKTICKED = re.compile(r"`([^`]+)`")


def _cells(row):
    """A Markdown table row's cells, trimmed."""
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _plant(text, old, new):
    """Replace text that must occur exactly once, so a vanished target fails loudly."""
    assert text.count(old) == 1, f"plant target occurs {text.count(old)} times: {old!r}"
    return text.replace(old, new)


def _apply(text, old, new):
    """A plant: a function of the text, a compiled pattern (every match), or a string."""
    if callable(old) and not isinstance(old, re.Pattern):
        return old(text)
    if isinstance(old, re.Pattern):
        planted, count = old.subn(new, text)
        assert count, f"plant pattern matched nothing: {old.pattern!r}"
        return planted
    return _plant(text, old, new)


def _decide(text, decisions):
    """Write each finding's decision; ids not in the mapping stay undecided."""
    chunks = re.split(r"(?m)^(?=### [FP]-\d)", text)
    out = [chunks[0]]
    for chunk in chunks[1:]:
        finding_id = chunk.split(" ", 2)[1]
        if finding_id in decisions:
            line = f"- **Decision:** {decisions[finding_id]}\n"
            chunk = _plant(chunk, "- **Decision:**\n", line)
        out.append(chunk)
    return "".join(out)


def _answer(text, answers):
    """Write an Answer after each named finding's approve decision."""
    chunks = re.split(r"(?m)^(?=### [FP]-\d)", text)
    out = [chunks[0]]
    approve = "- **Decision:** approve\n"
    for chunk in chunks[1:]:
        finding_id = chunk.split(" ", 2)[1]
        if finding_id in answers:
            line = f"{approve}- **Answer:** {answers[finding_id]}\n"
            chunk = _plant(chunk, approve, line)
        out.append(chunk)
    return "".join(out)


def _example():
    return _reference(_FORMAT, "markdown", "# Test case review")


def _with_recheck(text=None):
    """The example, or a planted copy, with report-format.md's Recheck before Done well."""
    recheck = _reference(_FORMAT, "markdown", "## Recheck")
    return _plant(text or _example(), "## Done well", recheck + "\n## Done well")


_APPROVED = ("F-1", "F-2", "F-6")
_DECLINED = ("F-3", "F-4", "F-5", "F-7")
_EXAMPLE_DECISIONS = dict.fromkeys(_APPROVED, "approve") | dict.fromkeys(
    _DECLINED, "decline"
)


def _gate_example(text=None):
    """The example with the Recheck, F-1, F-2 and F-6 approved and the rest declined."""
    return _decide(_with_recheck(text), _EXAMPLE_DECISIONS)


def _write(tmp_path, text, name="report.md"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _check(capsys, report, mode="structure", *extra):
    code = checker.main(["--mode", mode, *extra, str(report)])
    return code, capsys.readouterr().out


def _gate(capsys, tmp_path, text, *extra):
    export = tmp_path / "export.json"
    if export.exists():
        export.unlink()
    code, out = _check(
        capsys, _write(tmp_path, text), "gate", "--export", str(export), *extra
    )
    return code, out, export


def _line_of(text, fragment):
    """The 1-based number of the only line holding the fragment."""
    numbers = [
        n for n, line in enumerate(text.split("\n"), start=1) if fragment in line
    ]
    assert len(numbers) == 1, numbers
    return numbers[0]


def _without_finding(text, finding_id):
    chunks = re.split(r"(?m)^(?=### [FP]-\d|## )", text)
    kept = [chunk for chunk in chunks if not chunk.startswith(f"### {finding_id} ")]
    assert len(kept) == len(chunks) - 1
    return "".join(kept)


def _section_body(text, name, new_body):
    """The text with one section's body replaced, up to the next level-2 heading."""
    pattern = re.compile(rf"(?ms)^## {re.escape(name)}\n.*?(?=^## )")
    planted, count = pattern.subn(f"## {name}\n\n{new_body}\n\n", text, count=1)
    assert count == 1, name
    return planted


_DID_NOT_RUN = (
    "- **State:** did-not-run\n- **Reader:** none available\n"
    "- **Why not:** the person declined the baseline"
)


def _zero_report(text):
    """The report with every finding removed, the Baseline cut to did-not-run with a
    Reader and a Why not, and the Coverage cut to - not measured."""
    head, rest = text.split("## Findings\n", 1)
    _findings, tail = rest.split("## Not checked\n", 1)
    zero = f"{head}## Findings\n\n## Not checked\n{tail}"
    zero = _section_body(zero, "Baseline", _DID_NOT_RUN)
    zero = _section_body(zero, "Coverage", "- not measured")
    return _plant(zero, "- **Findings declared:** 7", "- **Findings declared:** 0")


def test_the_example_prints_the_structure_lines_checker_md_shows(tmp_path, capsys):
    code, out = _check(capsys, _write(tmp_path, _example()))
    assert code == 0, out
    assert out == _reference(_CONTRACT, "text", "mode: structure")


# Where the example's report and export file sit, from the project root.
_EXAMPLE_REPORT = ".specs/loan-renewal/reviews/test-case-review-2026-12-03.md"
_EXAMPLE_EXPORT = ".specs/loan-renewal/reviews/test-case-review-2026-12-03-export.json"


def _example_gate_run(tmp_path, capsys, monkeypatch, report_argument=None):
    """The example's gate run from the project root, tmp_path, with relative paths unless
    another report argument is given. The working directory is an input the checker
    reads; chdir sets that process state and replaces no function."""
    report = tmp_path / _EXAMPLE_REPORT
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(_gate_example(), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    argv = ["--mode", "gate", "--export", _EXAMPLE_EXPORT]
    code = checker.main([*argv, report_argument or _EXAMPLE_REPORT])
    return code, capsys.readouterr().out, tmp_path / _EXAMPLE_EXPORT


def test_the_example_gate_run_prints_and_exports_what_checker_md_shows(
    tmp_path, capsys, monkeypatch
):
    code, out, export_path = _example_gate_run(tmp_path, capsys, monkeypatch)
    assert code == 0, out
    assert out == _reference(_CONTRACT, "text", "mode: gate")
    produced = json.loads(export_path.read_text(encoding="utf-8"))
    expected = json.loads(
        _reference(_CONTRACT, "json", '{\n  "format": 1,\n  "report"')
    )
    assert produced == expected


def test_the_export_records_the_report_path_from_the_working_directory(
    tmp_path, capsys, monkeypatch
):
    """A report given by its full path is recorded relative to the working directory, so
    no machine's folders reach the export; one outside it keeps the path as given."""
    project = tmp_path / "project"
    full = str(project / _EXAMPLE_REPORT)
    code, out, export_path = _example_gate_run(project, capsys, monkeypatch, full)
    assert code == 0, out
    produced = json.loads(export_path.read_text(encoding="utf-8"))
    assert produced["report"] == _EXAMPLE_REPORT, produced["report"]
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    code = checker.main(["--mode", "gate", "--export", str(export_path), full])
    out = capsys.readouterr().out
    assert code == 0, out
    produced = json.loads(export_path.read_text(encoding="utf-8"))
    assert produced["report"] == full, "the control: outside it, the path as given"


# Windows' text layer, simulated in a child process. No Windows machine runs these tests, so
# the child stands in for one: it sets os.linesep to Windows' "\r\n" and replaces one library
# function, io.open, under its two names (io.open, which Path.write_text calls, and the
# builtin open) with CPython's own reference implementation, _pyio.open, which ends a text
# write's lines with os.linesep as CPython built for Windows does. It writes one control
# file through each name, so a test can require both to hold CRLF: a simulation that stopped
# simulating fails there instead of letting the test pass blind. Nothing in the checker is
# replaced, and this process sets nothing.
_WINDOWS_TEXT_LAYER = r"""
import _pyio, builtins, io, os, runpy, sys
from pathlib import Path

os.linesep = "\r\n"
io.open = builtins.open = _pyio.open
controls = Path(sys.argv[1])
(controls / "control-write-text.txt").write_text("a\nb\n", encoding="utf-8")
with open(controls / "control-open.txt", "w", encoding="utf-8") as handle:
    handle.write("a\nb\n")
"""
_RUN_THE_CHECKER = """
script = sys.argv[2]
sys.argv = [script, *sys.argv[3:]]
runpy.run_path(script, run_name="__main__")
"""


def _assert_the_simulation_is_live(controls):
    for name in ("control-write-text.txt", "control-open.txt"):
        assert (controls / name).read_bytes() == b"a\r\nb\r\n", (
            f"the control: {name} must end its lines with CRLF under the simulation"
        )


def test_the_export_keeps_lf_line_ends_where_windows_would_write_crlf(tmp_path):
    """Gate mode writes the export's bytes alike under Windows' text layer and this
    system's: no CR, and equal to the plain run's. The controls are read first."""
    report = tmp_path / _EXAMPLE_REPORT
    report.parent.mkdir(parents=True)
    report.write_text(_gate_example(), encoding="utf-8")
    export = tmp_path / _EXAMPLE_EXPORT
    script = str(_SCRIPTS / "check_case_review.py")
    argv = ["--mode", "gate", "--export", _EXAMPLE_EXPORT, _EXAMPLE_REPORT]
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    plain = subprocess.run(
        [sys.executable, "-B", script, *argv],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert plain.returncode == 0, plain.stdout + plain.stderr
    plain_bytes = export.read_bytes()
    export.unlink()
    controls = tmp_path / "controls"
    controls.mkdir()
    windows = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            _WINDOWS_TEXT_LAYER + _RUN_THE_CHECKER,
            str(controls),
            script,
            *argv,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert windows.returncode == 0, windows.stdout + windows.stderr
    _assert_the_simulation_is_live(controls)
    windows_bytes = export.read_bytes()
    assert b"\r" not in windows_bytes, windows_bytes[:60]
    assert windows_bytes == plain_bytes


def test_an_undecided_finding_fails_the_gate_and_is_named(tmp_path, capsys):
    decisions = dict(_EXAMPLE_DECISIONS)
    del decisions["F-4"]
    text = _decide(_with_recheck(), decisions)
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 1, out
    assert "problems: 1" in out and "Findings: undecided: F-4" in out, out
    assert "verdict: none (the gate did not pass)" in out.split("\n")
    assert out.rstrip().endswith("export: not written") and not export_path.exists()
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, "structure mode allows empty decisions"


def test_structure_mode_counts_an_answered_finding_apart_from_an_open_one(
    tmp_path, capsys
):
    """The closed Resume row reads structure mode's
    state line, so an approved finding with an Answer counts as answered, one without it
    as open, and a declined one as declined."""
    answered = {"F-1": "applied 2026-12-06", "F-2": "applied 2026-12-06"}
    text = _answer(_gate_example(), answered)
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert "state: undecided 0, declined 4, open 1, answered 2" in out.split("\n"), out
    # The control: the same decisions without the Answers leave all three approved open.
    code, out = _check(capsys, _write(tmp_path, _gate_example(), "control.md"))
    assert "state: undecided 0, declined 4, open 3, answered 0" in out.split("\n"), out


def test_the_contracts_planted_reports_give_their_known_answers(tmp_path, capsys):
    example = _example()
    code, out = _check(capsys, _write(tmp_path, _without_finding(example, "F-4")))
    assert code == 2 and out.startswith("cannot measure: C5"), out
    dashed = _plant(
        example, "## Not checked", "### F-8 - coverage - minor\n\n## Not checked"
    )
    code, out = _check(capsys, _write(tmp_path, dashed))
    assert code == 2 and out.startswith("cannot measure: C6"), out
    three = re.sub(r"(?m)^- \*\*Table:\*\*\n(?:  .*\n)+", "", example, count=1)
    three = _plant(
        three,
        "- **Destination:** discussion",
        "- **Destination:** discussion, case:QA-302",
    )
    three = _plant(three, "- **Leak check:** clean", "- **Leak check:** leak")
    code, out = _check(capsys, _write(tmp_path, three))
    assert code == 1 and "problems: 3" in out, out
    flat = example.replace("\n  | ", "\n| ")
    code, out = _check(capsys, _write(tmp_path, flat))
    assert code == 1 and "F-7: not a field line: | Check in RC-5" in out, out


def test_the_zero_report_is_clean_with_nothing_to_export(tmp_path, capsys):
    zero = _zero_report(_example())
    code, out = _check(capsys, _write(tmp_path, zero))
    assert code == 0, out
    lines = out.split("\n")
    assert "findings: declared 0, parsed 0, person 0" in lines
    assert "coverage: not measured: baseline not built" in lines
    assert "baseline: not built: the person declined the baseline" in lines
    assert "control: not applicable (coverage not measured)" in lines
    unconfirmed = "unconfirmed (no blocker or major; not everything was checked)"
    assert f"verdict (provisional): {unconfirmed}" in lines
    code, out, export_path = _gate(capsys, tmp_path, zero)
    assert code == 0, out
    assert f"verdict: {unconfirmed}" in out.split("\n")
    assert out.rstrip().endswith("export: nothing to export")
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert export["nothing_to_export"] is True
    assert (export["destinations"], export["agenda"]) == ([], [])


_EARLIER_PATH = ".specs/loan-renewal/reviews/test-case-review-2026-11-20.md"

# The vocabulary's order, as the earlier line counts the states in it.
_EARLIER_STATES = ("fixed", "partly-fixed", "not-fixed", "no-longer-applicable")
_CARRIED_STATES = ("not-fixed", "partly-fixed")


def _earlier_rows(table):
    """The cells of each row of an Earlier findings table written as Markdown."""
    rows = [line for line in table.split("\n") if line.startswith("|")]
    return [_cells(row) for row in rows[2:]]


def _earlier_line(table):
    """The earlier: line the checker prints for a re-review holding this table."""
    states = [row[2] for row in _earlier_rows(table)]
    counts = ", ".join(
        f"{key.replace('-', ' ')} {states.count(key)}" for key in _EARLIER_STATES
    )
    return f"earlier: iteration 2; {counts}"


def _carry(text, finding_id, earlier_id):
    """The report with an Earlier field, right after Provenance, in one finding."""
    chunks = re.split(r"(?m)^(?=### [FP]-\d)", text)
    out = []
    for chunk in chunks:
        if chunk.startswith(f"### {finding_id} "):
            chunk = _plant(
                chunk,
                "- **Decision:**\n",
                f"- **Earlier:** {earlier_id}\n- **Decision:**\n",
            )
        out.append(chunk)
    return "".join(out)


def _raised(text):
    """The report with every F- id raised by 8, as a re-review numbers on."""
    return re.sub(r"\bF-(\d+)\b", lambda m: f"F-{int(m.group(1)) + 8}", text)


def _re_review(raise_ids=True):
    """The re-review report-format.md describes: Iteration 2, Earlier review set, every
    F- id in the body raised by 8, and its Earlier findings section added. A row of that
    table the earlier review left not-fixed or partly-fixed is carried (R16) by the
    finding that had its number, as report-format.md tells it, whatever the table holds."""
    text = _example()
    if raise_ids:
        text = _raised(text)
    text = _plant(
        text,
        "- **Iteration:** 1\n- **Earlier review:** none",
        f"- **Iteration:** 2\n- **Earlier review:** {_EARLIER_PATH}",
    )
    earlier = _reference(_FORMAT, "markdown", "## Earlier findings")
    for row in _earlier_rows(earlier):
        if row[2] in _CARRIED_STATES:
            number = int(row[0].removeprefix("F-"))
            carrier = f"F-{number + 8 if raise_ids else number}"
            text = _carry(text, carrier, row[0])
    return _plant(text, "## Findings\n", earlier + "\n## Findings\n")


# A re-review of the example with an Earlier findings table of its own, so the rules
# about carried findings are fired at a known table: F-1 not fixed and F-2 partly fixed
# are carried by a finding each (R16), F-3 fixed and F-4 no longer applicable by none.
_CARRY_TABLE = """## Earlier findings

| Finding | Title | State | Evidence |
|---|---|---|---|
| F-1 | RC-2 checks the due date against the table it writes | not-fixed | |
| F-2 | No case renews a loan whose hold notice is printed | partly-fixed | RC-6 now renews one whose hold notice is printed in step 1 |
| F-3 | RC-1 waits with no bound | fixed | RC-1: "until the dialog closes (at most 10 seconds)" [unique] |
| F-4 | No case for a partial renewal | no-longer-applicable | partial renewal moved to the next release, and RC-7 is parked |
"""


def _carrying_review(carry=(("F-9", "F-1"), ("F-10", "F-2"))):
    """The example as a re-review with _CARRY_TABLE: Iteration 2, its F- ids raised by
    8, and an Earlier field in each finding of carry, as (finding id, earlier id)."""
    text = _plant(
        _raised(_example()),
        "- **Iteration:** 1\n- **Earlier review:** none",
        f"- **Iteration:** 2\n- **Earlier review:** {_EARLIER_PATH}",
    )
    for finding_id, earlier_id in carry:
        text = _carry(text, finding_id, earlier_id)
    return _plant(text, "## Findings\n", _CARRY_TABLE + "\n## Findings\n")


def test_the_re_review_continues_the_numbering(tmp_path, capsys):
    code, out = _check(capsys, _write(tmp_path, _re_review()))
    assert code == 0, out
    table = _reference(_FORMAT, "markdown", "## Earlier findings")
    assert _earlier_line(table) in out.split("\n"), out
    code, out = _check(capsys, _write(tmp_path, _re_review(raise_ids=False)))
    assert code == 1 and "problems: 4" in out, out
    for number in range(1, 5):
        assert f"F-{number}: the id is not greater than F-4" in out, out


def test_the_fill_in_template_is_a_valid_person_finding(tmp_path, capsys):
    example = _example()
    start = example.index("### P-1")
    template = example[start : example.index("-->", start)]
    text = _plant(example, "## Not checked", template + "\n## Not checked")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert "findings: declared 7, parsed 7, person 1" in out, out
    assert "not checked: P-1: quote in RC-1 not looked for again" in out.split("\n")


def test_a_case_listed_only_leaves_its_conditions_unjudged(tmp_path, capsys):
    text = _plant(
        _example(),
        "| hash:7c3e0f2a9b81 | full | |",
        "| none | listed | the body was not opened |",
    )
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 1 and "problems: 2" in out, out
    for condition in ("BC-2", "BC-4"):
        assert f"{condition}: not-covered is allowed only while" in out, out
    assert "not checked: RC-6 (QA-306): listed, body not read" in out.split("\n")


def test_a_partial_row_may_name_an_asserted_outcome_as_what_is_missing(
    tmp_path, capsys
):
    """G10: a condition only an exploratory charter reaches is partial and lacks an
    asserted outcome. Missing holds the file's partial_missing keys, so this fires at the
    shipped file: a file without that key fails here, and an unknown key still does."""
    text = _plant(_example(), "| value | | F-1 |", "| asserted-outcome | | F-1 |")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    control = _plant(_example(), "| value | | F-1 |", "| asserted | | F-1 |")
    code, out = _check(capsys, _write(tmp_path, control))
    assert code == 1 and "Missing 'asserted' is not a partial_missing key" in out, out


_ACCEPTED = 'accepted: Non-Coverage row "renew after the notice is printed", qa-owner'


def _accepted_gap(text, annotation=_ACCEPTED, severity="minor", step=False):
    """The example's F-2, the gap on the High-band BC-2, turned into the question an
    accepted gap takes (to qa-owner, no Misses or Proposal) at this severity, with this
    annotation. Without step the gap lies off every critical step: F-2 loses its Step,
    and its Reason no longer names the touched step. With step it keeps both, as a gap
    on the directly touched step does."""
    text = _plant(
        text, "### F-2 | coverage | blocker |", f"### F-2 | coverage | {severity} |"
    )
    if not step:
        text = _plant(
            text,
            "- **Reason:** BC-2 is High band and lies on a directly touched critical step.",
            "- **Reason:** BC-2 is High band, and its gap was accepted before this change.",
        )
    text = re.sub(r"(?m)^- \*\*Misses:\*\* a renewal accepted after .*\n", "", text)
    kept = "- **Step:** Loan renewal, step 1\n" if step else ""
    text = _plant(
        text,
        "- **Step:** Loan renewal, step 1\n- **Form:** proposal",
        kept + "- **Form:** question",
    )
    text = _plant(
        text,
        "- **Ask:** Add a case for BC-2 to Loans/Renewal?",
        "- **Ask:** The plan's Non-Coverage row accepts this gap: does that still hold after the change?",
    )
    text = re.sub(
        r"(?m)^- \*\*Proposal:\*\* A new case in Loans/Renewal for BC-2.*\n",
        "",
        text,
    )
    return _plant(
        text,
        "| BC-2 | not-covered | | | | F-2 |",
        f"| BC-2 | not-covered | | | {annotation} | F-2 |",
    )


def test_an_accepted_gap_off_a_critical_step_takes_a_minor_question(tmp_path, capsys):
    """A not-covered High-band condition the artifact records as accepted
    carries accepted: <its row>, <the accepting role>, or none named where the row names
    none. Off every critical step its finding is a minor question, which R7's blocker
    rule allows only on such a row, and the coverage line counts it."""
    code, out = _check(capsys, _write(tmp_path, _accepted_gap(_example())))
    assert code == 0, out
    lines = out.split("\n")
    assert (
        "coverage: 3 of 7 detailed conditions covered under 5 requirement ids (5 stated, "
        "2 derived); partial 2; not covered 2 (parked 0, blocked 1, accepted 1); not "
        "checked 0; rejected 2"
    ) in lines, out
    assert "verdict (provisional): needs-rework (blockers: F-1)" in lines, out
    unnamed = _accepted_gap(
        _example(), annotation=_ACCEPTED.replace("qa-owner", "none named")
    )
    code, out = _check(capsys, _write(tmp_path, unnamed))
    assert code == 0, f"a row that names no accepting role takes none named: {out}"
    control = _accepted_gap(_example(), annotation="")
    code, out = _check(capsys, _write(tmp_path, control))
    assert code == 1 and "problems: 1" in out, out
    assert (
        "BC-2: a not-covered row of a high band condition names only blocker findings, "
        "and F-2 is minor"
    ) in out, "the control: without the annotation, R7 asks for a blocker"


def test_an_accepted_gap_on_a_touched_step_is_a_major_question(tmp_path, capsys):
    """`test-planner`'s Step 6 lets a Non-Coverage row naming who accepted the gap
    stand for a touched step's case, so the gap's question carries the step in Step and
    is graded at the major floor R12 holds for every finding with a Step, the whole
    rule: graded major it passes, graded minor it is refused."""
    major = _accepted_gap(_example(), severity="major", step=True)
    code, out = _check(capsys, _write(tmp_path, major))
    assert code == 0, out
    assert "verdict (provisional): needs-rework (blockers: F-1)" in out.split("\n"), out
    minor = _accepted_gap(_example(), step=True)
    code, out = _check(capsys, _write(tmp_path, minor))
    assert code == 1 and "problems: 1" in out, out
    assert "F-2: a finding with a Step is blocker or major" in out, (
        "an acceptance never lifts the critical-step floor"
    )


def test_a_requirement_id_entry_may_name_part_of_an_id(tmp_path, capsys):
    """G14: an entry of Requirement ids is S-<n> and a place, and the place may be part of
    an id (a use-case flow, one bullet of a requirement); a condition names it in the same
    words, whitespace aside. No code change was needed: this holds the reading."""
    # An id of the source under review, built from parts: written whole, it reads like an id of
    # the plan this code was built from, which no shipped script may cite.
    use_case = "UC" + "-01"
    part = f"S-1 {use_case} flow A2"
    spaced = f"S-1  {use_case} flow  A2"
    text = _example()
    found = re.search(r"(?m)^- \*\*Requirement ids:\*\* (.*)$", text)
    assert found is not None
    last = found.group(1).split(";")[-1].strip()
    # The last entry becomes the part of an id, where the ids line has it and where the
    # conditions that name it do (those with extra spaces, as a person might write them).
    text = _plant(text, f"; {last}\n", f"; {part}\n")
    assert f"| {last} |" in text, "a condition names the entry"
    text = text.replace(f"| {last} |", f"| {spaced} |")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert not any("no baseline condition" in line for line in out.split("\n")), out
    unlisted = f"S-1 {use_case} flow A3"
    other = text.replace(f"| {spaced} |", f"| {unlisted} |", 1)
    code, out = _check(capsys, _write(tmp_path, other))
    assert code == 1, out
    assert f"Requirement '{unlisted}' is not an entry of Requirement ids" in out


def _in_section(name, change):
    """A plant that changes only the body of one section, up to the next one."""

    def plant(text):
        head, rest = text.split(f"## {name}\n", 1)
        body, tail = re.split(r"(?m)^(?=## )", rest, maxsplit=1)
        return f"{head}## {name}\n{change(body)}{tail}"

    return plant


def _without_pipes(body):
    return re.sub(r"(?m)^\|", "", body)


def _without_table(body):
    return re.sub(r"(?m)^\|.*\n", "", body)


_sources_without_pipes = _in_section("Sources", _without_pipes)
_without_condition_table = _in_section("Baseline", _without_table)
_without_matrix = _in_section("Coverage", _without_table)


def _all_rejected(text):
    body = (
        "- **State:** all-rejected\n- **Reader:** a fresh sub-agent\n"
        "- **Requirement ids:** S-1 criterion 1\n- **Discarded:** none"
    )
    return _section_body(text, "Baseline", body)


def _not_measured_everywhere(text):
    body = (
        "- **State:** not-measured\n- **Reader:** a fresh sub-agent\n"
        "- **Why not:** the reader returned NOT MEASURED"
    )
    text = _section_body(text, "Baseline", body)
    return _section_body(text, "Coverage", "- not measured")


def _placement_without_structure(text):
    text = _plant(text, "### F-7 | duplicate |", "### F-7 | placement |")
    return _plant(text, "- **Structure:** S-4", "- **Structure:** none")


def _not_blinded_with(leak):
    """A plant: the Baseline State not-blinded, so no Independence, and this Leak check."""

    def plant(text):
        text = _plant(text, "- **State:** built", "- **State:** not-blinded")
        text = _plant(text, "- **Independence:** some-independence\n", "")
        return _plant(text, "- **Leak check:** clean", f"- **Leak check:** {leak}")

    return plant


def _not_checked_items(*items):
    """A plant: the Not checked section replaced by these list items."""
    return lambda text: _section_body(text, "Not checked", "\n".join(items))


def _more_ids(suffix):
    """A plant: this text added to the end of the Baseline's Requirement ids line, so no
    plant depends on which entries the example lists."""
    return lambda text: re.sub(
        r"(?m)^(- \*\*Requirement ids:\*\* .*)$",
        lambda m: m.group(1) + suffix,
        text,
        count=1,
    )


def _partly_fixed_without_evidence(text):
    """A plant: the Evidence of the first partly-fixed row of Earlier findings emptied."""
    return re.sub(
        r"(?m)^(\| F-\d+ \|[^|\n]*\| partly-fixed \|)[^|\n]*\|$",
        r"\1 |",
        text,
        count=1,
    )


_EX = "example"
_RC = "example with its Recheck"
_RE = "re-review"
_CR = "re-review that carries findings"

# One planted change per check on the example in report-format.md: the case id, the base,
# the text replaced (a function, a compiled pattern replacing every match, or a string that
# occurs once), its replacement, the exit code, and the text the output must hold.
# fmt: off
_RULE_PLANTS = [
    ("R1-required-section-missing", _EX, "## Corrections\n\n- none\n\n", "", 1, "problem: line 0: Corrections: the required section is missing"),
    ("R1-earlier-findings-on-a-first-review", _EX, "## Findings\n", "## Earlier findings\n\n- none\n\n## Findings\n", 1, "Earlier findings: the section is allowed only when Iteration is 2 or more"),
    ("R1-earlier-findings-missing-on-a-re-review", _EX, "- **Iteration:** 1\n- **Earlier review:** none", f"- **Iteration:** 2\n- **Earlier review:** {_EARLIER_PATH}", 1, "Earlier findings: the section is required when Iteration is 2 or more"),
    ("R2-field-missing", _EX, "- **Slug:** loan-renewal\n", "", 1, "Review: the field Slug is missing"),
    ("R2-field-twice", _EX, "- **Slug:** loan-renewal\n", "- **Slug:** loan-renewal\n- **Slug:** other\n", 1, "Review: the field 'Slug' appears twice"),
    ("R2-field-empty", _EX, "- **Slug:** loan-renewal", "- **Slug:**", 1, "Review: the field Slug is empty"),
    ("R2-unknown-field", _EX, "- **Findings declared:** 7", "- **Findings declared:** 7\n- **Owner:** qa", 1, "Review: unknown field 'Owner'"),
    ("R2-list-item", _EX, "- **Findings declared:** 7", "- **Findings declared:** 7\n- a loose item", 1, "Review: not a field line: - a loose item"),
    ("R2-slug-with-whitespace", _EX, "- **Slug:** loan-renewal", "- **Slug:** loan renewal", 1, "Review: Slug holds whitespace"),
    ("R2-date-not-a-date", _EX, "- **Date:** 2026-12-03", "- **Date:** 03.12.2026", 1, "Review: Date '03.12.2026' is not a YYYY-MM-DD date"),
    ("R2-iteration-leading-zero", _EX, "- **Iteration:** 1", "- **Iteration:** 01", 1, "Review: Iteration '01' is not a whole number from 1"),
    ("R2-earlier-review-on-a-first-review", _EX, "- **Earlier review:** none", f"- **Earlier review:** {_EARLIER_PATH}", 1, "Review: Earlier review is none when Iteration is 1"),
    ("R2-change-type-not-a-key", _EX, "- **Change type:** back-end, user-interface", "- **Change type:** back-end, ui", 1, "Review: Change type 'ui' is not a change_types key"),
    ("R2-change-type-twice", _EX, "- **Change type:** back-end, user-interface", "- **Change type:** back-end, back-end", 1, "Review: Change type 'back-end' appears twice"),
    ("R2-critical-steps-entry", _EX, "direct: Loan renewal, step 1", "direct: Loan renewal, step 1; sideways: Holds", 1, "Review: Critical steps entry 'sideways: Holds' is not '<touch>: <step>'"),
    ("R2-house-standard-not-a-key", _EX, "- **House standard:** none", "- **House standard:** company", 1, "Review: House standard 'company' is not a house_standards key"),
    ("R2-house-standard-none-not-alone", _EX, "- **House standard:** none", "- **House standard:** none, kit", 1, "Review: House standard none stands alone"),
    ("R2-structure-not-a-row", _EX, "- **Structure:** S-4", "- **Structure:** S-9", 1, "Review: Structure 'S-9' is not none or an S- id of the register"),
    ("R2-designed-from-differs", _EX, "- **Designed from:** ticket:LIB-210", "- **Designed from:** ticket:LIB-211", 1, "Review: Designed from differs from the Reference of the main Sources row"),
    ("R2-vocabulary-not-relative", _EX, "- **Findings declared:** 7", "- **Findings declared:** 7\n- **Vocabulary:** /team/vocabulary.json", 1, "Review: Vocabulary '/team/vocabulary.json' is not a path relative to the project root"),
    ("R3-header-cells", _EX, "| Id | Reference | Tier |", "| Id | Ref | Tier |", 1, "Sources: the header cells are not: Id, Reference, Tier, Version read, Read, Notes"),
    ("R3-no-delimiter-row", _EX, "| Version read | Read | Notes |\n|---|---|---|---|---|---|\n", "| Version read | Read | Notes |\n", 1, "Sources: the header is not followed by a delimiter row"),
    ("R3-row-cells", _EX, "| rev:7 | full | |", "| rev:7 | full |", 1, "Sources: a row has 5 cells, not 6"),
    ("R3-no-table", _EX, _sources_without_pipes, None, 1, "Sources: no table: each line of the table must begin with | in the first column"),
    ("R3-id-from-1", _EX, "| S-2 | page:", "| S-0 | page:", 1, "Sources: Id 'S-0' is not a source id"),
    ("R3-id-twice", _EX, "| S-2 | page:", "| S-1 | page:", 1, "S-1: the id appears twice"),
    ("R3-reference-kind", _EX, "| S-2 | page:https", "| S-2 | site:https", 1, "S-2: Reference 'site:https://portal.example/pages/renewal-rules' is not '<kind>:<value>'"),
    ("R3-tier-not-a-key", _EX, "| page | rev:7 |", "| website | rev:7 |", 1, "S-2: Tier 'website' is not a tiers key"),
    ("R3-image-tier", _EX, "| page | rev:7 |", "| image | rev:7 |", 1, "S-2: no row has the tier image"),
    ("R3-two-main-rows", _EX, "| page | rev:7 |", "| main | rev:7 |", 1, "Sources: 2 rows have the tier main, not 1"),
    ("R3-read-not-a-key", _EX, "| rev:7 | full |", "| rev:7 | complete |", 1, "S-2: Read 'complete' is not a read_statuses key"),
    ("R3-version-not-a-marker", _EX, "| main | updated:2026-11-25T08:30Z |", "| main | stamp:1 |", 1, "S-1: Version read 'stamp:1' is not '<marker>:<value>'"),
    ("R3-none-for-a-read-ticket", _EX, "| main | updated:2026-11-25T08:30Z |", "| main | none |", 1, "S-1: Version read 'none' is allowed only for a paste"),
    ("R3-notes-required", _EX, "| relayed | partial renewal, renewing only some copies of a loan of several, is planned for the next release |", "| relayed | |", 1, "S-3: Notes is required when Read is relayed"),
    ("R3-verbal-pairing", _EX, "relayed by tester | verbal |", "relayed by tester | given |", 1, "S-3: the kind verbal, the tier verbal and the Read status relayed go together"),
    ("R4-note-without-id", _EX, "## Source notes\n\n- none", "## Source notes\n\n- a note without an id", 1, "Source notes: the item does not start with an S- or RC- id"),
    ("R4-note-unknown-id", _EX, "## Source notes\n\n- none", "## Source notes\n\n- S-9 holds an instruction", 1, "Source notes: S-9 is not a row of Sources or Cases"),
    ("R4-none-not-alone", _EX, "## Source notes\n\n- none", "## Source notes\n\n- none\n- RC-2 holds an instruction", 1, "Source notes: none must be the only item"),
    ("R4-stray-line", _EX, "## Source notes\n\n- none", "## Source notes\n\n- none\nA loose paragraph.", 1, "Source notes: not a list item: A loose paragraph."),
    ("R5-header-cells", _EX, "| Id | Case | Suite |", "| Id | Case | Group |", 1, "Cases: the header cells are not: Id, Case, Suite, Kind, Status, Version read, Hash, Read, Notes"),
    ("R5-no-row", _EX, re.compile(r"(?m)^\| RC-\d+ \| (?:QA-|test_).*\n"), "", 1, "Cases: the table has no row"),
    ("R5-id-not-a-case-id", _EX, "| RC-2 | QA-302 |", "| C-2 | QA-302 |", 1, "Cases: Id 'C-2' is not a case id"),
    ("R5-id-twice", _EX, "| RC-2 | QA-302 |", "| RC-1 | QA-302 |", 1, "RC-1: the id appears twice"),
    ("R5-case-empty", _EX, "| RC-2 | QA-302 |", "| RC-2 |  |", 1, "RC-2: Case is empty"),
    ("R5-case-with-whitespace", _EX, "| RC-2 | QA-302 |", "| RC-2 | QA 302 |", 1, "RC-2: Case 'QA 302' holds whitespace"),
    ("R5-case-twice", _EX, "| RC-2 | QA-302 |", "| RC-2 | QA-301 |", 1, "RC-2: the Case QA-301 appears twice"),
    ("R5-suite-empty", _EX, "| QA-302 | Loans/Renewal |", "| QA-302 | |", 1, "RC-2: Suite is empty"),
    ("R5-kind-not-a-key", _EX, "| QA-302 | Loans/Renewal | concrete |", "| QA-302 | Loans/Renewal | manual |", 1, "RC-2: Kind 'manual' is not a case_kinds key"),
    ("R5-status-not-a-key", _EX, "| concrete | not-built |", "| concrete | parked |", 1, "RC-7: Status 'parked' is not a case_statuses key"),
    ("R5-read-not-a-key", _EX, "| hash:5be8d1f04a62 | full |", "| hash:5be8d1f04a62 | done |", 1, "RC-2: Read 'done' is not a case_reads key"),
    ("R5-version-is-a-hash", _EX, "| active | updated:2026-11-21T14:05Z |", "| active | hash:5be8d1f04a62 |", 1, "RC-2: Version read 'hash:5be8d1f04a62' is not 'rev:<value>', 'updated:<value>' or none"),
    ("R5-hash-shape", _EX, "| hash:5be8d1f04a62 |", "| hash:5BE8D1F04A62 |", 1, "RC-2: Hash 'hash:5BE8D1F04A62' is not 'hash:' and 12 lowercase hex characters, or none"),
    ("R5-hash-none-on-a-full-read", _EX, "| hash:5be8d1f04a62 | full |", "| none | full |", 1, "RC-2: Hash is 'hash:' and 12 lowercase hex characters when Read is full"),
    ("R5-hash-on-a-listed-case", _EX, "| hash:7c3e0f2a9b81 | full | |", "| hash:7c3e0f2a9b81 | listed | not opened |", 1, "RC-6: Hash is none when Read is listed"),
    ("R5-unchanged-on-a-first-review", _EX, "| hash:7c3e0f2a9b81 | full | |", "| hash:7c3e0f2a9b81 | unchanged | |", 1, "RC-6: Read unchanged is allowed only when Iteration is 2 or more"),
    ("R5-notes-required", _EX, "| hash:7c3e0f2a9b81 | full | |", "| hash:7c3e0f2a9b81 | partial | |", 1, "RC-6: Notes is required when Read is partial"),
    ("R6-state-not-a-key", _EX, "- **State:** built", "- **State:** finished", 1, "Baseline: State 'finished' is not a baseline_states key"),
    ("R6-state-missing", _EX, "- **State:** built\n", "", 1, "Baseline: State is missing or empty"),
    ("R6-reader-missing", _EX, re.compile(r"(?m)^- \*\*Reader:\*\* .*\n"), "", 1, "Baseline: Reader is missing or empty"),
    ("R6-field-required", _EX, "- **Independence:** some-independence\n", "", 1, "Baseline: Independence is required when State is built"),
    ("R6-field-not-allowed", _EX, "- **State:** built", "- **State:** built\n- **Why not:** a planted reason", 1, "Baseline: Why not is not allowed when State is built"),
    ("R6-unknown-field", _EX, "- **State:** built", "- **State:** built\n- **Owner:** qa", 1, "Baseline: unknown field 'Owner'"),
    ("R6-list-item", _EX, "- **State:** built", "- **State:** built\n- a loose item", 1, "Baseline: not a field line: - a loose item"),
    ("R6-independence-not-a-key", _EX, "- **Independence:** some-independence", "- **Independence:** partial", 1, "Baseline: Independence 'partial' is not an independence key"),
    ("R6-leak-check-not-a-key", _EX, "- **Leak check:** clean", "- **Leak check:** fine", 1, "Baseline: Leak check 'fine' is not a leak_results key"),
    ("R6-leak-on-a-built-baseline", _EX, "- **Leak check:** clean", "- **Leak check:** leak", 1, "Baseline: the state built needs the leak check clean or explained"),
    ("R6-not-run-on-a-built-baseline", _EX, "- **Leak check:** clean", "- **Leak check:** not-run, the input could not be built", 1, "Baseline: the state built needs the leak check clean or explained"),
    ("R6-clean-on-a-not-blinded-baseline", _EX, _not_blinded_with("clean"), None, 1, "Baseline: the state not-blinded needs the leak check leak or not-run"),
    ("R6-explained-on-a-not-blinded-baseline", _EX, _not_blinded_with("explained, value 17:01 is the boundary just past 17:00"), None, 1, "Baseline: the state not-blinded needs the leak check leak or not-run"),
    ("R6-explained-without-a-detail", _EX, "- **Leak check:** clean", "- **Leak check:** explained", 1, "Baseline: Leak check explained needs a detail naming each hit"),
    ("R6-requirement-id-without-place", _EX, _more_ids("; S-1"), None, 1, "Baseline: Requirement ids entry 'S-1' is not 'S-<n> <place>'"),
    ("R6-requirement-id-not-a-row", _EX, _more_ids("; S-9 criterion 1"), None, 1, "Baseline: S-9 is not in Sources"),
    ("R6-requirement-id-lowercase", _EX, _more_ids("; s-1 criterion 1"), None, 1, "Baseline: Requirement ids entry 's-1 criterion 1' is not 'S-<n> <place>'"),
    ("R6-requirement-id-twice", _EX, _more_ids("; S-1  CRITERION\n  1"), None, 1, "Baseline: the Requirement ids entry 'S-1  CRITERION 1' appears twice"),
    ("R6-discard-shape", _EX, "  D-2 not-a-condition: a step", "  D-2 not-a-condition a step", 1, "Baseline: a Discarded entry is not 'D-<n> <reason>: <detail>'"),
    ("R6-discard-reason", _EX, "  D-1 unsourced:", "  D-1 unsupported:", 1, "Baseline: the discard reason 'unsupported' is not a discard_reasons key"),
    ("R6-discard-id-twice", _EX, "  D-2 not-a-condition:", "  D-1 not-a-condition:", 1, "Baseline: the discard id D-1 appears twice"),
    ("R6-discard-without-detail", _EX, re.compile(r"(?m)^  D-2 not-a-condition: .*$"), "  D-2 not-a-condition:", 1, "Baseline: the discard D-2 has no detail"),
    ("R6-all-rejected-without-a-discard", _EX, _all_rejected, None, 1, "Baseline: the state all-rejected holds at least one D- entry in Discarded"),
    ("R6-condition-table-missing", _EX, _without_condition_table, None, 1, "Baseline: the condition table is required when State is built"),
    ("R6-condition-table-outside-its-states", _EX, "- **State:** built", "- **State:** did-not-run", 1, "Baseline: no condition table is allowed when State is did-not-run"),
    ("R6-condition-header", _EX, "| Id | Requirement | Condition |", "| Id | Req | Condition |", 1, "Baseline: the header cells are not: Id, Requirement, Condition, Class, Technique, Quote, Band"),
    ("R6-condition-id-twice", _EX, "| BC-2 | S-1 criterion 1 |", "| BC-1 | S-1 criterion 1 |", 1, "BC-1: the id appears twice"),
    ("R6-condition-requirement", _EX, "| BC-6 | S-2 section \"Availability\" |", "| BC-6 | S-2 section \"Opening hours\" |", 1, "BC-6: Requirement 'S-2 section \"Opening hours\"' is not an entry of Requirement ids"),
    ("R6-condition-empty", _EX, "| The item page shows the renewed copy as on loan until the new due date |", "|  |", 1, "BC-6: Condition is empty"),
    ("R6-condition-class", _EX, "new due date | stated |", "new due date | told |", 1, "BC-6: Class 'told' is not a condition_classes key"),
    ("R6-derived-without-technique", _EX, "| derived | boundary: the first moment past the stated limit |", "| derived | |", 1, "BC-2: Technique is required when Class is derived"),
    ("R6-stated-with-technique", _EX, "within 3 days | stated | |", "within 3 days | stated | a guess |", 1, "BC-4: Technique is empty when Class is stated"),
    ("R6-condition-two-quotes", _EX, '"within 3 days" [unique] | medium |', '"within 3 days" [unique]; S-1: "3 days" [unique] | medium |', 1, "BC-4: Quote is not exactly one quote entry from a source"),
    ("R6-condition-quote-from-a-case", _EX, '| S-1: "within 3 days" [unique] | medium |', '| RC-1: "within 3 days" [unique] | medium |', 1, "BC-4: the quote's id RC-1 is not a row of Sources"),
    ("R6-condition-quote-missing", _EX, '"within 3 days" [unique] | medium |', '"within 3 days" [missing] | medium |', 1, "BC-4: the quote in S-1 is tagged missing, and the Recheck does not say S-1 changed"),
    ("R6-condition-quote-repeated", _EX, '"within 3 days" [unique] | medium |', '"within 3 days" [repeated] | medium |', 1, "BC-4: a repeated quote needs before or after"),
    ("R6-band-not-a-key", _EX, '"within 3 days" [unique] | medium |', '"within 3 days" [unique] | moderate |', 1, "BC-4: Band 'moderate' is not a bands key"),
    ("R6-stray-after-the-table", _EX, 'their own loan" [unique] | medium |\n', 'their own loan" [unique] | medium |\nA loose paragraph.\n', 1, "Baseline: a line after the table: A loose paragraph."),
    ("R7-not-measured-where-the-matrix-is-required", _EX, lambda t: _section_body(t, "Coverage", "- not measured"), None, 1, "Coverage: the section holds Control and the matrix"),
    ("R7-neither-form", _EX, _without_matrix, None, 1, "Coverage: holds neither Control and the matrix nor the single item - not measured"),
    ("R7-control-missing", _EX, "- **Control:** not-required\n", "", 1, "Coverage: Control is missing or empty"),
    ("R7-control-not-a-key", _EX, "- **Control:** not-required", "- **Control:** none", 1, "Coverage: Control 'none' is not a control_results key"),
    ("R7-control-does-not-fit", _EX, "- **Control:** not-required", "- **Control:** reported", 1, "Coverage: Control 'reported' does not fit the matrix: a matrix row is not covered, so it is not-required"),
    ("R7-unknown-field", _EX, "- **Control:** not-required", "- **Control:** not-required\n- **Owner:** qa", 1, "Coverage: unknown field 'Owner'"),
    ("R7-matrix-header", _EX, "| Condition | State | Cases |", "| Condition | Status | Cases |", 1, "Coverage: the header cells are not: Condition, State, Cases, Missing, Annotation, Finding"),
    ("R7-condition-without-a-row", _EX, re.compile(r"(?m)^\| BC-7 \| covered \|.*\n"), "", 1, "Coverage: BC-7 has no row in the matrix"),
    ("R7-condition-in-two-rows", _EX, re.compile(r"(?m)^(\| BC-1 \| covered \|.*\n)"), r"\1\1", 1, "Coverage: BC-1 appears in 2 rows"),
    ("R7-unknown-condition", _EX, "| BC-7 | covered |", "| BC-9 | covered |", 1, "BC-9: Condition 'BC-9' is not a BC- id of the condition table"),
    ("R7-state-not-a-key", _EX, "| BC-1 | covered |", "| BC-1 | done |", 1, "BC-1: State 'done' is not a coverage_states key"),
    ("R7-covered-without-cases", _EX, '| BC-1 | covered | RC-1: "the loan status changes to Renewed" [unique] |', "| BC-1 | covered | |", 1, "BC-1: Cases holds one or more case quote entries when State is covered"),
    ("R7-cases-not-quote-entries", _EX, '| BC-1 | covered | RC-1: "the loan status changes to Renewed" [unique] |', "| BC-1 | covered | RC-1 loan status |", 1, "BC-1: Cases holds anything but quote entries and separators"),
    ("R7-not-covered-with-cases", _EX, "| BC-2 | not-covered | |", '| BC-2 | not-covered | RC-1: "the loan status" [unique] |', 1, "BC-2: Cases is empty when State is not-covered"),
    ("R7-cases-from-a-parked-case", _EX, '| BC-1 | covered | RC-1:', "| BC-1 | covered | RC-7:", 1, "BC-1: RC-7 is not an active case read full, partial or unchanged"),
    ("R7-cases-from-an-unknown-row", _EX, '| BC-1 | covered | RC-1:', "| BC-1 | covered | RC-9:", 1, "BC-1: the quote's id RC-9 is not a row of Cases"),
    ("R7-cases-quote-missing", _EX, '| BC-1 | covered | RC-1: "the loan status changes to Renewed" [unique]', '| BC-1 | covered | RC-1: "the loan status changes to Renewed" [missing]', 1, "BC-1: the quote in RC-1 is tagged missing, and the Recheck does not say RC-1 changed"),
    ("R7-partial-without-missing", _EX, "| value | | F-1 |", "| | | F-1 |", 1, "BC-3: Missing holds one or more partial_missing keys when State is partial"),
    ("R7-missing-not-a-key", _EX, "| value | | F-1 |", "| date | | F-1 |", 1, "BC-3: Missing 'date' is not a partial_missing key"),
    ("R7-missing-on-a-covered-row", _EX, '"the loan status changes to Renewed" [unique] | | | |', '"the loan status changes to Renewed" [unique] | value | | |', 1, "BC-1: Missing is empty when State is covered"),
    ("R7-annotation-on-a-covered-row", _EX, '"the loan status changes to Renewed" [unique] | | | |', '"the loan status changes to Renewed" [unique] | | blocked: F-5 | |', 1, "BC-1: Annotation is empty when State is covered"),
    ("R7-annotation-shape", _EX, "| blocked: F-5 |", "| waiting: F-5 |", 1, "BC-4: Annotation 'waiting: F-5' is not 'parked: <RC- ids>', 'blocked: <the open question>' or 'accepted: <the artifact's row>, <the accepting role>'"),
    ("R7-accepted-without-a-role", _EX, "| blocked: F-5 |", "| accepted: Non-Coverage row 3 |", 1, "BC-4: Annotation 'accepted: Non-Coverage row 3' is not 'parked: <RC- ids>', 'blocked: <the open question>' or 'accepted: <the artifact's row>, <the accepting role>'"),
    ("R7-accepted-with-an-empty-role", _EX, "| blocked: F-5 |", "| accepted: Non-Coverage row 3, |", 1, "BC-4: Annotation 'accepted: Non-Coverage row 3,' is not 'parked: <RC- ids>', 'blocked: <the open question>' or 'accepted: <the artifact's row>, <the accepting role>'"),
    ("R7-accepted-without-the-artifact-row", _EX, "| blocked: F-5 |", "| accepted: , qa-owner |", 1, "BC-4: Annotation 'accepted: , qa-owner' is not 'parked: <RC- ids>', 'blocked: <the open question>' or 'accepted: <the artifact's row>, <the accepting role>'"),
    ("R7-accepted-on-a-partial-row", _EX, "| value | | F-1 |", "| value | accepted: Non-Coverage row 3, qa-owner | F-1 |", 1, "BC-3: Annotation is empty when State is partial"),
    ("R7-parked-annotation-on-an-active-case", _EX, "| blocked: F-5 |", "| parked: RC-2 |", 1, "BC-4: parked: RC-2 is not a case row with a parked Status"),
    ("R7-gap-without-a-finding", _EX, "| BC-2 | not-covered | | | | F-2 |", "| BC-2 | not-covered | | | | |", 1, "BC-2: Finding names one or more findings when State is not-covered"),
    ("R7-finding-not-in-the-report", _EX, "| BC-2 | not-covered | | | | F-2 |", "| BC-2 | not-covered | | | | F-9 |", 1, "BC-2: Finding 'F-9' is not a finding of this report"),
    ("R7-finding-does-not-list-the-row", _EX, "| BC-2 | not-covered | | | | F-2 |", "| BC-2 | not-covered | | | | F-2, F-1 |", 1, "BC-2: F-1 does not list BC-2 in Condition"),
    ("R7-finding-of-the-form-issue", _EX, "| blocked: F-5 | F-5 |", "| blocked: F-5 | F-5, F-6 |", 1, "BC-4: F-6 has the form issue, not proposal or question"),
    ("R7-finding-on-a-covered-row", _EX, '"the loan status changes to Renewed" [unique] | | | |', '"the loan status changes to Renewed" [unique] | | | F-1 |', 1, "BC-1: Finding is empty when State is covered"),
    ("R7-high-band-gap-names-a-major", _EX, '"within 3 days" [unique] | medium |', '"within 3 days" [unique] | high |', 1, "BC-4: a not-covered row of a high band condition names only blocker findings, and F-5 is major"),
    ("R7-not-covered-while-a-case-is-partly-read", _EX, "| hash:7c3e0f2a9b81 | full | |", "| hash:7c3e0f2a9b81 | partial | the steps only |", 1, "BC-2: not-covered is allowed only while every active case row is read full or unchanged"),
    ("R7-not-checked-while-every-case-is-read", _EX, "| BC-2 | not-covered | | | | F-2 |", "| BC-2 | not-checked | | | | |", 1, "BC-2: not-checked is allowed only while an active case row is not read full or unchanged"),
    ("R7-stray-after-the-matrix", _EX, '"assert response.status_code == 403" [unique] | | | |\n', '"assert response.status_code == 403" [unique] | | | |\nA loose paragraph.\n', 1, "Coverage: a line after the table: A loose paragraph."),
    ("R8-table-without-a-parked-case", _EX, "| concrete | not-built |", "| concrete | active |", 1, "Parked: no case row has a parked Status, so the section holds the single item - none"),
    ("R8-none-with-a-parked-case", _EX, lambda t: _section_body(t, "Parked", "- none"), None, 1, "Parked: RC-7 has a parked Status, so the section holds the table, not - none"),
    ("R8-neither", _EX, lambda t: _section_body(t, "Parked", ""), None, 1, "Parked: holds neither one table nor the single item - none"),
    ("R8-header-cells", _EX, "| Case | Waits on | Trigger | Trigger state |", "| Case | Waits | Trigger | Trigger state |", 1, "Parked: the header cells are not: Case, Waits on, Trigger, Trigger state"),
    ("R8-row-for-an-active-case", _EX, "| RC-7 | partial renewal", "| RC-6 | partial renewal", 1, "Parked: RC-6 is not a case row with a parked Status"),
    ("R8-parked-case-without-a-row", _EX, "| RC-7 | partial renewal", "| RC-6 | partial renewal", 1, "Parked: RC-7 has a parked Status and no row"),
    ("R8-waits-on-empty", _EX, "| RC-7 | partial renewal, planned for the next release (S-3) |", "| RC-7 |  |", 1, "Parked: RC-7: Waits on is empty"),
    ("R8-trigger-empty", _EX, "| ticket LIB-230 is done |", "|  |", 1, "Parked: RC-7: Trigger is empty"),
    ("R8-trigger-state-not-a-key", _EX, "| ticket LIB-230 is done | stated |", "| ticket LIB-230 is done | waiting |", 1, "Parked: Trigger state 'waiting' is not a trigger_states key"),
    ("R8-no-trigger-without-a-parking-finding", _EX, "| ticket LIB-230 is done | stated |", "| ticket LIB-230 is done | none |", 1, "Parked: RC-7 has the trigger state none, so a parking finding cites it in Case"),
    ("R8-stray-line", _EX, "| ticket LIB-230 is done | stated |\n", "| ticket LIB-230 is done | stated |\nA loose paragraph.\n", 1, "Parked: not a row of its table: A loose paragraph."),
    ("R9-id-not-a-finding-id", _RE, "| F-1 | RC-1 waits", "| X-1 | RC-1 waits", 1, "Earlier findings: Finding 'X-1' is not an F- or P- id"),
    ("R9-id-twice", _RE, "| F-2 | RC-4 expects", "| F-1 | RC-4 expects", 1, "Earlier findings: F-1 appears twice"),
    ("R9-title-empty", _RE, "| F-1 | RC-1 waits with no bound |", "| F-1 |  |", 1, "Earlier findings: F-1: Title is empty"),
    ("R9-state-not-a-key", _RE, "| partly-fixed |", "| half-fixed |", 1, "Earlier findings: State 'half-fixed' is not an earlier_states key"),
    ("R9-fixed-without-quotes", _RE, '| fixed | RC-1: "until the dialog closes (at most 10 seconds)" [unique] |', "| fixed | the wait is bounded now |", 1, "Earlier findings: F-1: Evidence for fixed is one or more case quote entries and nothing else"),
    ("R9-fixed-quote-from-an-unknown-row", _RE, '| fixed | RC-1: "until', '| fixed | RC-9: "until', 1, "Earlier findings: the quote's id RC-9 is not a row of Cases"),
    ("R9-partly-fixed-without-evidence", _RE, _partly_fixed_without_evidence, None, 1, "Evidence is required when State is partly-fixed"),
    ("R9-stray-line", _RE, "and RC-7 is parked |\n", "and RC-7 is parked |\nA loose paragraph.\n", 1, "Earlier findings: not a row of its table: A loose paragraph."),
    ("R10-unknown-criterion", _EX, "### F-1 | oracle |", "### F-1 | origin |", 1, "F-1: criterion 'origin' is not a criteria key"),
    ("R10-unknown-severity", _EX, "### F-7 | duplicate | minor |", "### F-7 | duplicate | trivial |", 1, "F-7: severity 'trivial' is not a severities key"),
    ("R10-id-twice", _EX, "### F-4 |", "### F-3 |", 1, "F-3: the id appears twice"),
    ("R11-unknown-field", _EX, "- **Reason:** anyone who can open the case can use it.\n", "- **Reason:** anyone who can open the case can use it.\n- **Severity:** major\n", 1, "F-6: unknown field 'Severity'"),
    ("R11-field-twice", _EX, "- **Reason:** anyone who can open the case can use it.\n", "- **Reason:** anyone who can open the case can use it.\n- **Reason:** said twice\n", 1, "F-6: the field 'Reason' appears twice"),
    ("R11-field-out-of-order", _EX, "- **Case:** RC-6\n- **Anchor:** unmatched\n", "- **Anchor:** unmatched\n- **Case:** RC-6\n", 1, "F-4: Case is out of order"),
    ("R11-required-field-missing", _EX, "- **Reason:** anyone who can open the case can use it.\n", "", 1, "F-6: Reason is missing"),
    ("R11-required-field-empty", _EX, "- **Ask:** Please remove it from the case, have it rotated, and name where testers get the account instead.", "- **Ask:**", 1, "F-6: Ask is empty"),
    ("R11-case-missing-with-the-anchor-case", _EX, "- **Case:** RC-2 expected result 2\n", "", 1, "F-1: Case is missing"),
    ("R11-case-not-allowed-with-the-anchor-source", _EX, "- **Condition:** BC-4\n", "- **Case:** RC-1\n- **Condition:** BC-4\n", 1, "F-5: Case is not allowed with the anchor source"),
    ("R11-condition-missing-with-the-anchor-condition", _EX, "- **Condition:** BC-2\n", "", 1, "F-2: Condition is missing"),
    ("R11-condition-not-allowed-with-the-anchor-field", _EX, "- **Case:** RC-2\n- **Anchor:** field", "- **Case:** RC-2\n- **Condition:** BC-1\n- **Anchor:** field", 1, "F-6: Condition is not allowed with the anchor field"),
    ("R11-source-missing-with-the-anchor-source", _EX, "- **Source:** S-1 criterion 2\n- **Anchor:** source", "- **Anchor:** source", 1, "F-5: Source is missing"),
    ("R11-quote-missing-with-the-anchor-case", _EX, re.compile(r'(?m)^- \*\*Quote:\*\* RC-5: .*\n  RC-4: .*\n'), "", 1, "F-7: Quote is missing"),
    ("R11-quote-missing-with-condition-and-case", _EX, '- **Quote:** RC-3: "copies[copy].due_back = the new due date" [unique]\n', "", 1, "F-3: Quote is missing"),
    ("R11-quote-not-allowed-with-condition-alone", _EX, "- **Anchor:** condition\n- **Problem:** No case", '- **Anchor:** condition\n- **Quote:** S-1: "until a hold notice is printed for it" [unique]\n- **Problem:** No case', 1, "F-2: Quote is not allowed with the anchor condition when Case is absent"),
    ("R11-searched-missing", _EX, "- **Searched:** S-1, S-2 and S-3: none states an archive rule\n", "", 1, "F-4: Searched is missing"),
    ("R11-searched-not-allowed", _EX, '  S-1: "extends the current due date by the period" [unique]\n', '  S-1: "extends the current due date by the period" [unique]\n- **Searched:** S-2\n', 1, "F-1: Searched is not allowed with the anchor case"),
    ("R11-belongs-not-allowed", _EX, '- **Quote:** S-1: "within 3 days" [unique]\n', '- **Quote:** S-1: "within 3 days" [unique]\n- **Belongs:** S-1, after criterion 2\n', 1, "F-5: Belongs is not allowed with the anchor source"),
    ("R11-location-missing", _EX, "- **Location:** RC-2 preconditions, item 2\n", "", 1, "F-6: Location is missing"),
    ("R11-location-not-allowed", _EX, "- **Problem:** RC-5 has RC-4's role", "- **Location:** RC-5 steps\n- **Problem:** RC-5 has RC-4's role", 1, "F-7: Location is not allowed with the anchor case"),
    ("R11-table-missing", _EX, re.compile(r"(?m)^- \*\*Table:\*\*\n(?:  .*\n)+"), "", 1, "F-7: Table is missing"),
    ("R11-misses-missing", _EX, "- **Misses:** a renewal accepted after the hold notice is printed, which keeps the copy from the member waiting to pick it up at the desk.\n", "", 1, "F-2: Misses is missing"),
    ("R11-misses-not-allowed", _EX, "- **Reason:** the item page can still show the old due date while the record holds the new one.\n", "- **Reason:** the item page can still show the old due date while the record holds the new one.\n- **Misses:** a planted miss\n", 1, "F-3: Misses is not allowed with the severity major"),
    ("R11-rule-missing-for-house", _EX, "### F-1 | oracle |", "### F-1 | house |", 1, "F-1: Rule is missing"),
    ("R11-proposal-missing", _EX, re.compile(r"(?m)^- \*\*Proposal:\*\* RC-3, a new first .*\n"), "", 1, "F-3: Proposal is missing"),
    ("R11-proposal-not-allowed-with-an-issue", _EX, "- **Addressee:** case-author\n- **Destination:** discussion", "- **Proposal:** a planted edit\n- **Addressee:** case-author\n- **Destination:** discussion", 1, "F-6: Proposal is not allowed with the form issue"),
    ("R11-decision-line-missing", _EX, "- **Provenance:** review\n- **Decision:**\n\n## Not checked", "- **Provenance:** review\n\n## Not checked", 1, "F-7: the Decision line is missing"),
    ("R11-colon-outside-the-bold", _EX, "- **Provenance:** review\n- **Decision:**\n\n## Not checked", "- **Provenance:** review\n- **Decision**:\n\n## Not checked", 1, "F-7: not a field line: - **Decision**:"),
    ("R11-stray-paragraph", _EX, "- **Reason:** anyone who can open the case can use it.\n", "- **Reason:** anyone who can open the case can use it.\nA stray paragraph.\n", 1, "F-6: not a field line: A stray paragraph."),
    ("R11-stray-fence", _EX, "- **Reason:** anyone who can open the case can use it.\n", "- **Reason:** anyone who can open the case can use it.\n```text\nfenced\n```\n", 1, "F-6: not a field line: a fenced block"),
    ("R11-earlier-before-provenance", _CR, "- **Provenance:** review\n- **Earlier:** F-1\n", "- **Earlier:** F-1\n- **Provenance:** review\n", 1, "F-9: Provenance is out of order"),
    ("R12-case-entry-shape", _EX, "- **Case:** RC-2\n- **Anchor:** field", "- **Case:** case two\n- **Anchor:** field", 1, "F-6: Case entry 'case two' is not an RC- id with an optional place"),
    ("R12-case-not-in-the-register", _EX, "- **Case:** RC-6\n- **Anchor:** unmatched", "- **Case:** RC-9\n- **Anchor:** unmatched", 1, "F-4: RC-9 is not in Cases"),
    ("R12-condition-entry-shape", _EX, "- **Condition:** BC-2", "- **Condition:** C-2", 1, "F-2: Condition entry 'C-2' is not a BC- id"),
    ("R12-condition-not-in-the-table", _EX, "- **Condition:** BC-4", "- **Condition:** BC-9", 1, "F-5: BC-9 is not in the condition table"),
    ("R12-condition-twice", _EX, "- **Condition:** BC-4", "- **Condition:** BC-4, BC-4", 1, "F-5: Condition BC-4 appears twice"),
    ("R12-source-entry-shape", _EX, "- **Source:** S-1 criterion 1\n- **Anchor:** condition", "- **Source:** S-1\n- **Anchor:** condition", 1, "F-2: Source entry 'S-1' is not '<S-id> <where>'"),
    ("R12-source-not-in-the-register", _EX, "- **Source:** S-1 criterion 2\n- **Anchor:** source", "- **Source:** S-9 criterion 2\n- **Anchor:** source", 1, "F-5: S-9 is not in Sources"),
    ("R12-quote-shape", _EX, '- **Quote:** S-1: "within 3 days" [unique]', "- **Quote:** S-1: within 3 days [unique]", 1, "F-5: a quote is not '<id>: \"<text>\" [<check>]'"),
    ("R12-quote-check-not-a-key", _EX, '- **Quote:** S-1: "within 3 days" [unique]', '- **Quote:** S-1: "within 3 days" [found]', 1, "F-5: [found] is not a quote_checks key"),
    ("R12-quote-case-not-cited", _EX, '- **Quote:** RC-3: "copies', '- **Quote:** RC-2: "copies', 1, "F-3: the quote's case RC-2 is not cited in Case"),
    ("R12-quote-source-not-cited", _EX, '- **Quote:** S-1: "within 3 days"', '- **Quote:** S-2: "within 3 days"', 1, "F-5: the quote's source S-2 is not cited in Source"),
    ("R12-repeated-quote-without-context", _EX, '- **Quote:** S-1: "within 3 days" [unique]', '- **Quote:** S-1: "within 3 days" [repeated]', 1, "F-5: a repeated quote needs before or after"),
    ("R12-missing-quote-in-structure-mode", _EX, '- **Quote:** S-1: "within 3 days" [unique]', '- **Quote:** S-1: "within 3 days" [missing]', 1, "F-5: the quote in S-1 is tagged missing, and the Recheck does not say S-1 changed: fix the quote before the report is shown"),
    ("R12-missing-quote-in-an-unchanged-row", _RC, '- **Quote:** S-1: "within 3 days" [unique]', '- **Quote:** S-1: "within 3 days" [missing]', 1, "F-5: the quote in S-1 is tagged missing"),
    ("R12-searched-names-an-unknown-row", _EX, "- **Searched:** S-1, S-2 and S-3:", "- **Searched:** S-1, S-2 and S-9:", 1, "F-4: Searched names S-9, which is not a row of a register"),
    ("R12-belongs-not-cited", _EX, '- **Anchor:** source\n- **Quote:** S-1: "within 3 days" [unique]\n', "- **Anchor:** absent\n- **Belongs:** S-2, after section Availability\n", 1, "F-5: Belongs starts with S-2, which Source does not cite"),
    ("R12-belongs-without-a-place", _EX, '- **Anchor:** source\n- **Quote:** S-1: "within 3 days" [unique]\n', "- **Anchor:** absent\n- **Belongs:** S-1\n", 1, "F-5: Belongs does not say where the missing statement belongs"),
    ("R12-location-not-cited", _EX, "- **Location:** RC-2 preconditions, item 2", "- **Location:** RC-3 preconditions, item 2", 1, "F-6: Location is not an RC- id Case cites or an S- id Source cites"),
    ("R12-anchor-not-a-key", _EX, "- **Anchor:** field", "- **Anchor:** secret", 1, "F-6: Anchor 'secret' is not a anchor_types key"),
    ("R12-form-not-a-key", _EX, "- **Form:** issue", "- **Form:** remark", 1, "F-6: Form 'remark' is not a forms key"),
    ("R12-addressee-not-a-key", _EX, "- **Addressee:** case-author\n- **Destination:** discussion", "- **Addressee:** tester\n- **Destination:** discussion", 1, "F-6: Addressee 'tester' is not a roles key"),
    ("R12-provenance-not-a-key", _EX, "- **Provenance:** review\n- **Decision:**\n\n### F-7", "- **Provenance:** reviewer\n- **Decision:**\n\n### F-7", 1, "F-6: Provenance 'reviewer' is not a provenance key"),
    ("R12-decision-not-a-key", _EX, "- **Provenance:** review\n- **Decision:**\n\n## Not checked", "- **Provenance:** review\n- **Decision:** approved\n\n## Not checked", 1, "F-7: Decision 'approved' is not a decisions key"),
    ("R12-step-not-a-critical-step", _EX, "- **Step:** Loan renewal, step 1", "- **Step:** Loan renewal, step 2", 1, "F-2: Step 'Loan renewal, step 2' is not a direct, indirect or unknown entry of Critical steps"),
    ("R12-step-on-a-minor", _EX, "- **Form:** question\n- **Ask:** Is the 30-day", "- **Step:** Loan renewal, step 1\n- **Form:** question\n- **Ask:** Is the 30-day", 1, "F-4: a finding with a Step is blocker or major"),
    ("R12-destination-shape", _EX, "- **Destination:** discussion", "- **Destination:** nowhere", 1, "F-6: Destination 'nowhere' is not discussion or '<key>:<value>'"),
    ("R12-destination-twice", _EX, "- **Destination:** case:QA-302", "- **Destination:** case:QA-302, case:QA-302", 1, "F-1: Destination 'case:QA-302' appears twice"),
    ("R12-destination-case-not-a-row", _EX, "- **Destination:** case:QA-302", "- **Destination:** case:QA-399", 1, "F-1: Destination 'case:QA-399': QA-399 is not the Case of a row of Cases"),
    ("R12-anchor-the-criterion-does-not-allow", _EX, "- **Anchor:** case\n- **Quote:** RC-2", "- **Anchor:** unmatched\n- **Quote:** RC-2", 1, "F-1: the anchor unmatched is not one the criterion oracle allows (case)"),
    ("R12-role-criterion-is-a-question", _EX, "- **Form:** question\n- **Ask:** Are the 3 days", "- **Form:** proposal\n- **Ask:** Are the 3 days", 1, "F-5: a criterion a role settles takes the form question"),
    ("R12-orphan-is-a-question", _EX, "- **Form:** question\n- **Ask:** Is the 30-day", "- **Form:** proposal\n- **Ask:** Is the 30-day", 1, "F-4: an orphan (traceability, the anchor unmatched) takes the form question"),
    ("R12-false-link-quotes-a-case-and-a-source", _EX, "- **Anchor:** unmatched", "- **Anchor:** case", 1, "F-4: a false link (traceability, the anchor case) quotes at least one case and at least one source"),
    ("R12-duplicate-quotes-two-cases", _EX, '  RC-4: "the loan page shows Renewed and Renewals: 1 of 2" [unique]\n', "", 1, "F-7: a duplicate finding quotes at least two different cases"),
    ("R12-coverage-form", _EX, "- **Form:** proposal\n- **Ask:** Add an item-page result", "- **Form:** issue\n- **Ask:** Add an item-page result", 1, "F-3: a coverage finding takes the form proposal or question"),
    ("R12-issue-needs-its-anchors", _EX, "- **Form:** proposal\n- **Ask:** Add an item-page result", "- **Form:** issue\n- **Ask:** Add an item-page result", 1, "F-3: the form issue needs the anchor case, source or field"),
    ("R12-coverage-provenance", _EX, "- **Provenance:** baseline\n- **Decision:**\n\n### F-4", "- **Provenance:** review\n- **Decision:**\n\n### F-4", 1, "F-3: a coverage finding takes the provenance baseline or person"),
    ("R12-baseline-provenance-outside-its-criteria", _EX, "- **Provenance:** review\n- **Decision:**\n\n### F-2", "- **Provenance:** baseline\n- **Decision:**\n\n### F-2", 1, "F-1: the provenance baseline goes with the criteria coverage, traceability and requirements only"),
    ("R12-case-criterion-cites-an-automated-test-only", _EX, "- **Case:** RC-2 expected result 2", "- **Case:** RC-8 expected result 2", 1, "F-1: a finding under a case criterion cites in Case at least one case that is not automated"),
    ("R12-unmatched-names-one-case", _EX, "- **Case:** RC-6\n- **Anchor:** unmatched", "- **Case:** RC-6; RC-5\n- **Anchor:** unmatched", 1, "F-4: with the anchor unmatched, Case names exactly one case"),
    ("R12-condition-quotes-each-cited-case", _EX, "- **Case:** RC-3 expected result 1", "- **Case:** RC-3 expected result 1; RC-4", 1, "F-3: with the anchor condition, Quote holds an entry for each case Case cites, and none for RC-4"),
    ("R12-condition-cites-the-quote-source", _EX, '- **Source:** S-2 section "Availability"', "- **Source:** S-1 criterion 3", 1, "F-3: with the anchor condition, Source cites S-2, the source of the quote of BC-6"),
    ("R12-exposure-not-major", _EX, "### F-6 | exposure | major |", "### F-6 | exposure | blocker |", 1, "F-6: an exposure finding has the severity major"),
    ("R12-exposure-without-the-anchor-field", _EX, "- **Anchor:** field", "- **Anchor:** case", 1, "F-6: an exposure finding needs the anchor field"),
    ("R12-exposure-not-only-discussion", _EX, "- **Destination:** discussion", "- **Destination:** discussion, case:QA-302", 1, "F-6: an exposure finding goes to discussion alone"),
    ("R12-field-anchor-outside-exposure", _EX, "### F-6 | exposure |", "### F-6 | hygiene |", 1, "F-6: the anchor field is for exposure findings only"),
    ("R12-house-without-a-house-standard", _EX, "### F-1 | oracle |", "### F-1 | house |", 1, "F-1: the criterion house needs a House standard other than none"),
    ("R12-placement-without-a-structure", _EX, _placement_without_structure, None, 1, "F-7: the criterion placement needs a Structure other than none"),
    ("R12-person-provenance-on-an-F-id", _EX, "- **Provenance:** review\n- **Decision:**\n\n### F-2", "- **Provenance:** person\n- **Decision:**\n\n### F-2", 1, "F-1: the provenance person goes with a P- id, and a P- id with person"),
    ("R12-answer-without-approve", _EX, "- **Provenance:** review\n- **Decision:**\n\n## Not checked", "- **Provenance:** review\n- **Decision:**\n- **Answer:** case:QA-305, removed\n\n## Not checked", 1, "F-7: an Answer needs the decision approve"),
    ("R13-condition-in-a-covered-row", _EX, "- **Condition:** BC-3", "- **Condition:** BC-3, BC-1", 1, "F-1: BC-1 has no partial or not-covered matrix row that names F-1"),
    ("R13-coverage-finding-without-a-matrix", _EX, _not_measured_everywhere, None, 1, "F-2: coverage was not measured (- not measured), so no finding has the criterion coverage"),
    ("R14-no-item", _EX, "## Corrections\n\n- none\n", "## Corrections\n\n", 1, "Corrections: holds no list item; write - none"),
    ("R14-none-not-alone", _EX, "## Corrections\n\n- none\n", "## Corrections\n\n- none\n- F-1 re-anchored\n", 1, "Corrections: none must be the only item"),
    ("R14-stray-line", _EX, _not_checked_items("- an item the review did not check", "A loose paragraph."), None, 1, "Not checked: not a list item: A loose paragraph."),
    ("R15-checked-not-a-date", _RC, "- **Checked:** 2026-12-04 09:20", "- **Checked:** yesterday", 1, "Recheck: Checked does not start with a YYYY-MM-DD date"),
    ("R15-checked-before-the-review", _RC, "- **Checked:** 2026-12-04 09:20", "- **Checked:** 2026-11-01 09:20", 1, "Recheck: Checked is earlier than the review's Date"),
    ("R15-item-shape", _RC, "- S-2: unchanged", "- S-2 unchanged", 1, "Recheck: the item is not '<S- or RC- id>: <state>'"),
    ("R15-state-not-a-key", _RC, "- S-2: unchanged", "- S-2: same", 1, "Recheck: 'same' is not a recheck_states key"),
    ("R15-id-not-in-a-register", _RC, "- S-2: unchanged", "- S-9: unchanged", 1, "Recheck: S-9 is not a row of Sources or Cases"),
    ("R15-id-twice", _RC, "- S-4: unchanged", "- S-2: unchanged", 1, "Recheck: S-2 is listed twice"),
    ("R15-id-twice-after-a-state-that-is-not-a-key", _RC, "- S-2: unchanged", "- S-2: same\n- S-2: unchanged", 1, "Recheck: S-2 is listed twice"),
    ("R15-choice-not-a-key", _RC, "- **Choice:** continue", "- **Choice:** proceed", 1, "Recheck: Choice 'proceed' is not a recheck_choices key"),
    ("R15-stray-line", _RC, "- S-2: unchanged", "- S-2: unchanged\nA loose paragraph.", 1, "Recheck: not a field line or a list item: A loose paragraph."),
    ("R15-unknown-field-is-an-item", _RC, "- **Choice:** continue", "- **Choice:** continue\n- **Bogus:** planted", 1, "Recheck: the item is not '<S- or RC- id>: <state>': Bogus: planted"),
    ("R15-not-rechecked-on-a-read-page", _RC, "- S-2: unchanged", "- S-2: not-rechecked", 1, "Recheck: S-2 is a page read full, so it takes unchanged, changed or read-failed, not 'not-rechecked'"),
    ("R15-removed-on-a-source", _RC, "- S-2: unchanged", "- S-2: removed", 1, "Recheck: S-2 is a page read full, so it takes unchanged, changed or read-failed, not 'removed'"),
    ("R15-compared-state-on-an-agreement", _RC, "- S-3: not-rechecked, an agreement cannot be read again", "- S-3: unchanged", 1, "Recheck: S-3 is a verbal read relayed, which has no later version to compare, so it takes not-rechecked, not 'unchanged'"),
    ("R15-not-rechecked-on-a-read-case", _RC, re.compile(r"(?m)^- RC-2: changed, .*$"), "- RC-2: not-rechecked", 1, "Recheck: RC-2 is a case read full, so it takes unchanged, changed, read-failed or removed, not 'not-rechecked'"),
    ("R16-earlier-on-a-first-review", _EX, lambda t: _carry(t, "F-1", "F-1"), None, 1, "F-1: Earlier names F-1, and the report has no Earlier findings table"),
    ("R16-earlier-is-not-one-id", _CR, "- **Earlier:** F-1\n", "- **Earlier:** F-1, F-2\n", 1, "F-9: Earlier 'F-1, F-2' is not one F- or P- id"),
    ("R16-earlier-names-no-row", _CR, "- **Earlier:** F-1\n", "- **Earlier:** F-5\n", 1, "F-9: Earlier names F-5, which is not a row of Earlier findings"),
    ("R16-earlier-names-a-fixed-row", _CR, "- **Earlier:** F-1\n", "- **Earlier:** F-3\n", 1, "F-9: Earlier names F-3, whose State is fixed: only a not-fixed or partly-fixed row is carried"),
    ("R16-earlier-names-a-no-longer-applicable-row", _CR, "- **Earlier:** F-1\n", "- **Earlier:** F-4\n", 1, "F-9: Earlier names F-4, whose State is no-longer-applicable"),
    ("R16-row-named-twice", _CR, "- **Earlier:** F-2\n", "- **Earlier:** F-1\n", 1, "F-10: Earlier names F-1, which F-9 already carries: one finding carries a row"),
    ("R16-row-named-by-no-finding", _CR, "- **Earlier:** F-2\n", "", 1, "Earlier findings: F-2 is partly-fixed and no finding names it in Earlier: carry it as a new finding"),
    ("C4-review-renamed", _EX, "## Review\n", "## Header\n", 2, "cannot measure: C4: the section ## Review is missing"),
    ("C4-declared-missing", _EX, "- **Findings declared:** 7\n", "", 2, "cannot measure: C4: Findings declared is not a whole number (missing)"),
    ("C4-declared-not-a-number", _EX, "- **Findings declared:** 7", "- **Findings declared:** seven", 2, "cannot measure: C4: Findings declared is not a whole number ('seven')"),
]
# fmt: on


def _base(name):
    return {
        _EX: _example,
        _RC: _with_recheck,
        _RE: _re_review,
        _CR: _carrying_review,
    }[name]()


@pytest.mark.parametrize(
    ("base", "old", "new", "code", "expected"),
    [case[1:] for case in _RULE_PLANTS],
    ids=[case[0] for case in _RULE_PLANTS],
)
def test_each_check_fires_on_a_planted_copy_of_the_example(
    tmp_path, capsys, base, old, new, code, expected
):
    planted = _apply(_base(base), old, new)
    exit_code, out = _check(capsys, _write(tmp_path, planted))
    assert exit_code == code, out
    assert expected in out, out


def test_every_structure_check_has_a_plant():
    """Guard the guard: the plant table covers each rule id R1 to R16 and C4."""
    covered = {case[0].split("-")[0] for case in _RULE_PLANTS}
    wanted = {f"R{n}" for n in range(1, 17)} | {"C4"}
    assert wanted <= covered, sorted(wanted - covered)


def test_the_bases_pass_unplanted(tmp_path, capsys):
    """The control for the planted copies: every base exits 0 before any change."""
    for name in (_EX, _RC, _RE, _CR):
        code, out = _check(capsys, _write(tmp_path, _base(name)))
        assert code == 0, f"{name}: {out}"


def test_a_problem_names_its_line(tmp_path, capsys):
    text = _decide(_example(), {"F-3": "approved"})
    code, out = _check(capsys, _write(tmp_path, text))
    number = _line_of(text, "- **Decision:** approved")
    assert code == 1
    assert (
        f"problem: line {number}: F-3: Decision 'approved' is not a decisions key"
        in out
    )


def test_a_quote_and_a_discard_name_their_own_lines(tmp_path, capsys):
    text = _plant(
        _example(),
        '  S-1: "extends the current due date by the period" [unique]',
        '  S-1: "extends the current due date by the period" [bogus]',
    )
    text = _plant(text, "  D-2 not-a-condition:", "  D-2 nonsense:")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 1, out
    quote_line = _line_of(text, "[bogus]")
    discard_line = _line_of(text, "D-2 nonsense:")
    assert f"problem: line {quote_line}: F-1: [bogus] is not a quote_checks key" in out
    expected = f"problem: line {discard_line}: Baseline: the discard reason 'nonsense'"
    assert expected in out, out


def _gate_plant(old, new):
    return _plant(_gate_example(), old, new)


_GATE_PLANTS = [
    (
        "G2-no-recheck",
        lambda: _decide(_example(), _EXAMPLE_DECISIONS),
        "problem: line 0: Recheck: the section is required once a finding is approved",
    ),
    (
        "G2-checked-not-set",
        lambda: _gate_plant("- **Checked:** 2026-12-04 09:20\n", ""),
        "Recheck: Checked is not set",
    ),
    (
        "G2-source-row-without-an-item",
        lambda: _gate_plant("- S-2: unchanged\n", ""),
        "Recheck: no item for S-2",
    ),
    (
        "G2-cited-case-row-without-an-item",
        lambda: re.sub(r"(?m)^- RC-2: changed, .*\n", "", _gate_example()),
        "Recheck: no item for RC-2",
    ),
    (
        "G3-no-choice",
        lambda: _gate_plant("- **Choice:** continue\n", ""),
        "Recheck: Choice is required: F-1, F-6 cite a row checked changed, read-failed "
        "or removed",
    ),
    (
        "G3-review-again",
        lambda: _gate_plant("- **Choice:** continue", "- **Choice:** review-again"),
        "Recheck: Choice is review-again while a finding is approved",
    ),
    (
        "G4-missing-quote-in-an-unchanged-row",
        lambda: _gate_plant(
            '  S-1: "extends the current due date by the period" [unique]',
            '  S-1: "extends the current due date by the period" [missing]',
        ),
        "F-1: the quote in S-1 is missing, and the Recheck does not say S-1 changed: fix "
        "the quote (its decision is then cleared and the person decides it again) or ask "
        "the person to decline it",
    ),
    (
        "G4-missing-quote-in-a-changed-row-without-continue",
        lambda: _plant(
            _gate_plant(
                '- **Quote:** RC-2: "the new due date equals the value in the loans table" [unique]',
                '- **Quote:** RC-2: "the new due date equals the value in the loans table" [missing]',
            ),
            "- **Choice:** continue\n",
            "",
        ),
        "F-1: the quote in RC-2 is missing; RC-2 changed, but Choice is not continue",
    ),
]


@pytest.mark.parametrize(
    ("make", "fragment"),
    [case[1:] for case in _GATE_PLANTS],
    ids=[case[0] for case in _GATE_PLANTS],
)
def test_each_gate_check_fires_on_a_planted_report(tmp_path, capsys, make, fragment):
    code, out, export_path = _gate(capsys, tmp_path, make())
    assert code == 1, out
    assert fragment in out, out
    assert "export: not written" in out and not export_path.exists()


def test_a_recheck_state_that_is_not_a_key_is_reported_once(tmp_path, capsys):
    """G7: a source row whose Recheck item has a state that is no key has its item, so G2
    does not also say it has none: R15 reports the state, and only it."""
    text = _gate_plant("- S-2: unchanged\n", "- S-2: same\n")
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 1, out
    assert "problems: 1" in out, out
    assert "Recheck: 'same' is not a recheck_states key" in out, out
    assert "no item for S-2" not in out, out
    assert "export: not written" in out and not export_path.exists()
    code, out, _export = _gate(capsys, tmp_path, _gate_plant("- S-2: unchanged\n", ""))
    assert code == 1 and "Recheck: no item for S-2" in out, (
        "the control: no item at all"
    )


def test_a_missing_quote_in_a_changed_row_passes_with_continue(tmp_path, capsys):
    """The control for G4: the row moved and the person chose to continue."""
    text = _gate_plant(
        '- **Quote:** RC-2: "the new due date equals the value in the loans table" [unique]',
        '- **Quote:** RC-2: "the new due date equals the value in the loans table" [missing]',
    )
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0 and export_path.is_file(), out


def _carrying_gate(approved):
    """The carrying re-review with its Recheck, the findings in approved approved and the
    rest declined."""
    decisions = {f"F-{n}": "decline" for n in range(9, 16)}
    decisions.update(dict.fromkeys(approved, "approve"))
    return _decide(_with_recheck(_carrying_review()), decisions)


def test_a_carried_finding_exports_the_earlier_id_it_carries(tmp_path, capsys):
    """G1: a finding's Earlier field is exported with it, null when it has none."""
    text = _carrying_gate(("F-9", "F-10", "F-14"))
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    exported = [f for group in export["destinations"] for f in group["findings"]]
    exported += export["agenda"]
    assert {f["id"]: f["earlier"] for f in exported} == {
        "F-9": "F-1",
        "F-10": "F-2",
        "F-14": None,
    }


def test_a_re_review_with_nothing_approved_still_exports_its_earlier_rows(
    tmp_path, capsys
):
    """G2: gate.md writes the status note of a re-review from the export's earlier rows
    even when no finding is approved, so those rows must be there, with the iteration and
    the earlier review's path, whatever nothing_to_export says."""
    code, out, export_path = _gate(capsys, tmp_path, _carrying_gate(()))
    assert code == 0, out
    assert out.rstrip().endswith("export: nothing to export"), out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert export["nothing_to_export"] is True
    assert (export["iteration"], export["earlier_review"]) == (2, _EARLIER_PATH)
    assert [(row["id"], row["state"]) for row in export["earlier"]] == [
        ("F-1", "not-fixed"),
        ("F-2", "partly-fixed"),
        ("F-3", "fixed"),
        ("F-4", "no-longer-applicable"),
    ]


def test_the_earlier_line_counts_the_rows_of_a_carrying_review(tmp_path, capsys):
    code, out = _check(capsys, _write(tmp_path, _carrying_review()))
    assert code == 0, out
    assert _earlier_line(_CARRY_TABLE) in out.split("\n"), out
    assert (
        "earlier: iteration 2; fixed 1, partly fixed 1, not fixed 1, no longer "
        "applicable 1" in out.split("\n")
    )


def test_a_read_failed_row_needs_a_choice_and_marks_its_findings(tmp_path, capsys):
    text = _gate_plant("- S-1: unchanged", "- S-1: read-failed, the ticket timed out")
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    expected = (
        "not checked: S-1 (ticket:LIB-210): could not be read again before export"
    )
    assert expected in out.split("\n"), out
    assert "verdict: needs-rework (blockers: F-1, F-2)" in out.split("\n")
    export = json.loads(export_path.read_text(encoding="utf-8"))
    flags = {
        f["id"]: (f["changed"], f["not_rechecked"])
        for group in export["destinations"]
        for f in group["findings"]
    }
    assert flags == {"F-1": (True, True), "F-2": (False, True)}, flags
    assert export["agenda"][0]["not_rechecked"] is False, "F-6 cites RC-2 only"
    code, out, _export = _gate(
        capsys, tmp_path, _plant(text, "- **Choice:** continue\n", "")
    )
    assert code == 1 and "Choice is required: F-1, F-2, F-6 cite" in out, out


def test_a_removed_case_needs_a_choice_and_marks_its_findings(tmp_path, capsys):
    """A case its author deleted after the review read it is checked removed: its quotes
    are not looked for again, each finding that cites it is marked changed in the
    export, whose cases row keeps the state, and an approved one needs the Choice."""
    text = _apply(
        _gate_example(),
        re.compile(r"(?m)^- RC-2: changed, .*$"),
        "- RC-2: removed, the suite no longer holds QA-302",
    )
    text = _plant(
        text,
        '- **Quote:** RC-2: "the new due date equals the value in the loans table" [unique]',
        '- **Quote:** RC-2: "the new due date equals the value in the loans table" [unchecked]',
    )
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    assert "not checked: F-1: quote in RC-2 not looked for again" in out.split("\n")
    export = json.loads(export_path.read_text(encoding="utf-8"))
    rows = {row["id"]: row["recheck"] for row in export["cases"]}
    assert rows["RC-2"] == "removed", rows
    changed = {
        f["id"]: f["changed"]
        for group in export["destinations"]
        for f in group["findings"]
    }
    assert changed == {"F-1": True, "F-2": False}, changed
    assert export["agenda"][0]["changed"] is True, "F-6 cites RC-2"
    code, out, _export = _gate(
        capsys, tmp_path, _plant(text, "- **Choice:** continue\n", "")
    )
    assert code == 1 and "Choice is required: F-1, F-6 cite" in out, out


def test_an_answer_leaves_the_export_bytes_alone(tmp_path, capsys):
    """A resumed closed review compares the export it posted with a fresh gate run's,
    written to another file: an Answer is never exported, so the bytes stay the same,
    and a decision changed after the export changes them (the control)."""
    report = tmp_path / "report.md"

    def export_of(text, name):
        report.write_text(text, encoding="utf-8")
        export = tmp_path / name
        code, out = _check(capsys, report, "gate", "--export", str(export))
        assert code == 0, out
        return export.read_bytes()

    posted = export_of(_gate_example(), "posted.json")
    assert export_of(_gate_example(), "again.json") == posted
    answer = "case:QA-302, updated 2026-12-06: expected result 2 rewritten as proposed"
    answered = _answer(_gate_example(), {"F-1": answer})
    assert export_of(answered, "answered.json") == posted
    declined = _decide(_with_recheck(), _EXAMPLE_DECISIONS | {"F-2": "decline"})
    assert export_of(declined, "declined.json") != posted


def test_a_page_quote_is_placed_inline_only_while_unique_and_unchanged(
    tmp_path, capsys
):
    """F-5, approved and sent to the page S-2 is, quotes S-2: inline there, at index 0."""
    decisions = dict(_EXAMPLE_DECISIONS) | {"F-5": "approve"}
    text = _decide(_with_recheck(), decisions)
    text = _plant(
        text,
        "- **Source:** S-1 criterion 2\n- **Anchor:** source",
        '- **Source:** S-2 section "Availability"\n- **Anchor:** source',
    )
    text = _plant(
        text,
        '- **Quote:** S-1: "within 3 days" [unique]',
        '- **Quote:** S-2: "shown as on loan until the new due date" [unique]',
    )
    page = "page:https://portal.example/pages/renewal-rules"
    text = _plant(
        text, "- **Destination:** ticket:LIB-210", f"- **Destination:** {page}"
    )
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    groups = json.loads(export_path.read_text(encoding="utf-8"))["destinations"]
    (group,) = [g for g in groups if g["destination"] == page]
    (finding,) = group["findings"]
    assert (finding["placement"], finding["inline_quote"]) == ("inline", 0)
    assert group["reviewed_against"] == ["S-1", "S-2"]
    changed = _plant(text, "- S-2: unchanged", "- S-2: changed, rev:8")
    code, out, export_path = _gate(capsys, tmp_path, changed)
    assert code == 0, out
    groups = json.loads(export_path.read_text(encoding="utf-8"))["destinations"]
    (group,) = [g for g in groups if g["destination"] == page]
    assert group["findings"][0]["placement"] == "whole-item", "the control: S-2 moved"


@pytest.mark.parametrize(
    ("decisions", "not_checked", "verdict"),
    [
        (
            {"F-6": "approve"},
            "- none",
            "verdict: ready-after-fixes (1 major, no blocker)",
        ),
        (
            {},
            "- a planted item the review did not check",
            "verdict: unconfirmed (no blocker or major; not everything was checked)",
        ),
        (
            # A gap counts through its finding's severity, and no coverage share decides
            # the verdict: with the gaps' findings declined, the matrix is no item here.
            {"F-4": "approve"},
            "- none",
            "verdict: ready (no blocker or major; everything listed was checked)",
        ),
    ],
    ids=["one-major", "nothing-counted-an-item-unchecked", "a-minor-and-declined-gaps"],
)
def test_the_verdict_is_derived_as_the_contract_says(
    tmp_path, capsys, decisions, not_checked, verdict
):
    decided = {f"F-{n}": "decline" for n in range(1, 8)} | decisions
    # F-4 cites RC-6, so approving it needs RC-6 re-checked (G2); other rows may have one.
    text = _plant(
        _with_recheck(), "- S-4: unchanged\n", "- S-4: unchanged\n- RC-6: unchanged\n"
    )
    text = _decide(text, decided)
    text = _section_body(text, "Not checked", not_checked)
    code, out, _export = _gate(capsys, tmp_path, text)
    assert code == 0, out
    assert verdict in out.split("\n"), out


def _all_covered():
    """The example cut to its one condition BC-1, which RC-1 covers, with the control
    reported and nothing in Not checked: every row covered and the control trusted."""
    text = _zero_report(_example())
    baseline = _example().split("## Baseline\n", 1)[1].split("## Coverage\n", 1)[0]
    baseline = re.sub(r"(?m)^\| BC-(?!1 )\d+ .*\n", "", baseline)
    first = re.search(r"(?m)^\| BC-1 \| ([^|]*?) \|", baseline)
    assert first is not None
    baseline = re.sub(
        r"(?m)^(- \*\*Requirement ids:\*\*).*$",
        lambda m: f"{m.group(1)} {first.group(1)}",
        baseline,
    )
    text = _section_body(text, "Baseline", baseline.strip())
    matrix = (
        "- **Control:** reported\n\n| Condition | State | Cases | Missing | Annotation | Finding |\n"
        '|---|---|---|---|---|---|\n| BC-1 | covered | RC-1: "the loan status changes to Renewed" [unique] | | | |'
    )
    text = _section_body(text, "Coverage", matrix)
    return _section_body(text, "Not checked", "- none")


def test_a_not_blinded_baseline_never_trusts_the_control(tmp_path, capsys):
    """G5: with every row covered and the control reported, a built baseline reads
    trusted and a not-blinded one reads not applicable, whatever its Control: its
    coverage is not measured, so no withheld case can make it trusted."""
    code, out = _check(capsys, _write(tmp_path, _all_covered()))
    assert code == 0, out
    assert (
        "control: all covered: trusted (the withheld case's condition came back not "
        "covered)" in out.split("\n")
    ), "the control: a built baseline is trusted"
    for leak in ("leak", "not-run, the input could not be built"):
        text = _not_blinded_with(leak)(_all_covered())
        code, out = _check(capsys, _write(tmp_path, text))
        lines = out.split("\n")
        assert code == 0, out
        assert _NOT_APPLICABLE in lines, out
        assert (
            "coverage: not measured: baseline not blinded; as information, 1 of 1 covered"
            in out
        ), out
        assert not any(
            line.startswith("verdict (provisional): ready") for line in lines
        ), out
        assert "verdict (provisional): unconfirmed" in out, out


def test_ready_needs_every_condition_covered_and_a_trusted_control(tmp_path, capsys):
    """All covered and the control reported: ready; the control missed: unconfirmed."""
    text = _all_covered()
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    lines = out.split("\n")
    assert (
        "control: all covered: trusted (the withheld case's condition came back not covered)"
        in lines
    )
    assert (
        "verdict (provisional): ready (no blocker or major; everything listed was checked)"
        in lines
    )
    missed = _plant(text, "- **Control:** reported", "- **Control:** missed")
    code, out = _check(capsys, _write(tmp_path, missed))
    assert code == 0, out
    assert "control: all covered: not trusted (control missed)" in out.split("\n")
    assert "verdict (provisional): unconfirmed" in out


_not_blinded = _not_blinded_with("leak")


def _baseline_state(body):
    def plant(text):
        return _section_body(
            _section_body(text, "Baseline", body), "Coverage", "- not measured"
        )

    return plant


def _no_case_body_read(text):
    rows = _in_section(
        "Cases",
        lambda body: re.sub(
            r"\| hash:[0-9a-f]{12} \| full \|[^|\n]*\|",
            "| none | listed | not opened |",
            body,
        ),
    )
    return _section_body(rows(text), "Coverage", "- not measured")


_ALL_REJECTED_BODY = (
    "- **State:** all-rejected\n- **Reader:** a fresh sub-agent\n"
    "- **Requirement ids:** S-1 criterion 1\n- **Discarded:**\n  D-1 unsourced: no source states it"
)
_NOT_MEASURED_BODY = (
    "- **State:** not-measured\n- **Reader:** a fresh sub-agent\n"
    "- **Why not:** the reader returned NOT MEASURED"
)
_NOT_APPLICABLE = "control: not applicable (coverage not measured)"

# The lines that travel with the verdict, for the Baseline states and the readings that
# leave a line unknown or not given: a plant (a function, or one replacement) and lines.
# fmt: off
_DERIVED_LINES = [
    ("not-blinded", _not_blinded, ["baseline: not blinded (leak check leak); its conditions are not independent evidence", "coverage: not measured: baseline not blinded; as information, 3 of 7 covered, partial 2, not covered 2, not checked 0", _NOT_APPLICABLE]),
    ("not-blinded-not-run", _not_blinded_with("not-run, the input could not be built"), ["baseline: not blinded (leak check not-run); its conditions are not independent evidence", "coverage: not measured: baseline not blinded; as information, 3 of 7 covered, partial 2, not covered 2, not checked 0", _NOT_APPLICABLE]),
    ("built-explained", ("- **Leak check:** clean", "- **Leak check:** explained, value 17:01 is the boundary just past 17:00"), ["baseline: built (some independence); leak check explained"]),
    ("all-rejected", _baseline_state(_ALL_REJECTED_BODY), ["baseline: every condition was rejected (1 rejected)", "coverage: not measured: every baseline condition was rejected", _NOT_APPLICABLE]),
    ("not-measured", _baseline_state(_NOT_MEASURED_BODY), ["baseline: not measured: the reader returned NOT MEASURED", "coverage: not measured: the baseline reader did not measure", _NOT_APPLICABLE]),
    ("no-case-body-read", _no_case_body_read, ["baseline: built (some independence); leak check clean", "coverage: not measured: no case bodies read", _NOT_APPLICABLE]),
    ("no-valid-state", ("- **State:** built", "- **State:** finished"), ["baseline: unknown: the Baseline section did not give a valid State", "coverage: unknown: the Baseline section did not give a valid State", _NOT_APPLICABLE]),
    ("coverage-does-not-fit", lambda t: _section_body(t, "Coverage", "- not measured"), ["coverage: unknown: the Coverage section does not fit the Baseline and the case reads", _NOT_APPLICABLE]),
    ("control-missing", ("- **Control:** not-required\n", ""), ["control: unknown: the Coverage section did not give a valid Control"]),
    ("independence-missing", ("- **Independence:** some-independence\n", ""), ["baseline: built (independence not given); leak check clean"]),
    ("leak-check-not-valid", ("- **Leak check:** clean", "- **Leak check:** fine"), ["baseline: built (some independence); leak check not given"]),
    ("iteration-not-valid", ("- **Iteration:** 1", "- **Iteration:** one"), ["earlier: unknown: the Review header did not give a valid Iteration"]),
    ("duplicate-scan-missing", (re.compile(r"(?m)^- \*\*Duplicate scan:\*\* .*\n"), ""), ["duplicates: not given"]),
]
# fmt: on


@pytest.mark.parametrize(
    ("plant", "expected"),
    [case[1:] for case in _DERIVED_LINES],
    ids=[case[0] for case in _DERIVED_LINES],
)
def test_each_derived_line_reads_as_the_contract_says(
    tmp_path, capsys, plant, expected
):
    text = _apply(_example(), *plant) if isinstance(plant, tuple) else plant(_example())
    _code, out = _check(capsys, _write(tmp_path, text))
    lines = out.split("\n")
    missing = [line for line in expected if line not in lines]
    assert missing == [], out


def test_the_not_checked_list_is_derived_in_its_order(tmp_path, capsys):
    """The section's items, then unread sources, partly read cases, requirement ids no
    condition names, and matrix rows not checked, each as checker.md words them."""
    text = _plant(
        _example(),
        "| page | rev:7 | full | |",
        "| page | none | could-not-read | a paste was asked for |",
    )
    text = _section_body(
        text, "Not checked", "- a planted item the review did not check"
    )
    text = _plant(
        text,
        "| hash:7c3e0f2a9b81 | full | |",
        "| hash:7c3e0f2a9b81 | partial | the steps only |",
    )
    text = _more_ids('; S-2 section "Opening hours"')(text)
    text = _plant(
        text, "| BC-2 | not-covered | | | | F-2 |", "| BC-2 | not-checked | | | | |"
    )
    _code, out = _check(capsys, _write(tmp_path, text))
    listed = [line for line in out.split("\n") if line.startswith("not checked: ")]
    assert listed == [
        "not checked: a planted item the review did not check",
        "not checked: S-2 (page:https://portal.example/pages/renewal-rules): could not read",
        "not checked: RC-6 (QA-306): partly read",
        'not checked: S-2 section "Opening hours": no baseline condition',
        "not checked: BC-2: not checked: an active case is not read in full",
    ], out


def test_standard_input_reaches_the_script_run_as_a_process(tmp_path):
    """--hash - and --leak-check read the process's own standard input."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    script = _SCRIPTS / "check_case_review.py"

    def run(*argv, data):
        done = subprocess.run(
            [sys.executable, "-B", str(script), *argv],
            input=data,
            capture_output=True,
            env=env,
            cwd=tmp_path,
            check=False,
        )
        return done.returncode, done.stdout.decode("utf-8").splitlines()

    assert run("--hash", "-", data=b"abc") == (0, [_ABC_MARKER])
    code, lines = run("--hash", "-", data=b"")
    assert code == 2 and lines[0].startswith("cannot measure: C2"), lines
    code, lines = run(
        "--leak-check", data=json.dumps(_leak_input("See RC-3 for details.")).encode()
    )
    assert (code, lines[1]) == (1, "leak: review id RC-3"), lines


def test_the_gate_prints_its_verdict_only_when_it_passes(tmp_path, capsys):
    passing = _gate_example()
    code, out, _export = _gate(capsys, tmp_path, passing)
    assert code == 0 and "verdict: needs-rework (blockers: F-1, F-2)" in out.split("\n")
    failing = _plant(passing, "- **Choice:** continue\n", "")
    unmeasured = _without_finding(passing, "F-4")
    for text, expected in ((failing, 1), (unmeasured, 2)):
        code, out, _export = _gate(capsys, tmp_path, text)
        assert code == expected, out
        assert "verdict: none (the gate did not pass)" in out.split("\n"), out
        assert "needs-rework" not in out, out


@pytest.mark.parametrize(
    ("old", "new", "condition"),
    [
        ("- **Findings declared:** 7", "- **Findings declared:** 8", "C5"),
        ("## Not checked", "### F-8 - coverage - minor\n\n## Not checked", "C6"),
        (
            "## Corrections\n\n- none",
            "## Corrections\n\n### F-9 | coverage | minor",
            "C6",
        ),
        ("## Not checked", "#### F-8 | coverage | minor\n\n## Not checked", "C6"),
        ("## Done well", "## Corrections\n\n- none\n\n## Done well", "C7"),
    ],
    ids=[
        "declared-differs",
        "malformed-heading",
        "misplaced-heading",
        "level-4-heading",
        "repeated-section",
    ],
)
def test_cannot_measure_conditions_exit_2(tmp_path, capsys, old, new, condition):
    code, out = _check(capsys, _write(tmp_path, _plant(_example(), old, new)))
    assert code == 2, out
    assert out.startswith(f"cannot measure: {condition}"), out


def test_a_finding_heading_inside_a_fence_or_a_comment_is_ignored(tmp_path, capsys):
    fenced = "## Findings\n\n```text\n### F-9 | coverage | major | inside a fence\n```\n\n### F-1"
    text = _plant(_example(), "## Findings\n\n### F-1", fenced)
    hidden = "<!-- - **Bogus:** a hint\n### F-10 | coverage | major | hidden -->\n"
    anchor = "- **Reason:** anyone who can open the case can use it.\n"
    text = _plant(text, anchor, anchor + hidden)
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    bare = text.replace("```text\n", "").replace("```\n", "")
    bare = bare.replace("<!-- ", "").replace(" -->", "")
    code, out = _check(capsys, _write(tmp_path, bare))
    assert code == 2, (
        "the control: the same lines outside a fence and a comment are seen"
    )
    assert "cannot measure: C5" in out and "unknown field 'Bogus'" in out, out


@pytest.mark.parametrize("kind", ["missing", "directory", "not-utf8"])
def test_an_unreadable_report_is_cannot_measure(tmp_path, capsys, kind):
    target = tmp_path / "report.md"
    if kind == "directory":
        target.mkdir()
    elif kind == "not-utf8":
        target.write_bytes(_example().encode("utf-8") + b"\xff\xfe broken")
    code, out = _check(capsys, target)
    assert code == 2 and out.startswith("cannot measure: C2"), out
    assert out.split("\n")[1:] == ["mode: structure", ""], "after C2 only the mode line"


def test_an_export_that_cannot_be_written_is_cannot_measure(tmp_path, capsys):
    report = _write(tmp_path, _gate_example())
    folder = tmp_path / "a-folder"
    folder.mkdir()
    for target in (folder, tmp_path / "no-such-folder" / "export.json"):
        code, out = _check(capsys, report, "gate", "--export", str(target))
        assert code == 2, out
        assert out.startswith("cannot measure: C9: the export file"), out
        assert "verdict: none (the gate did not pass)" in out.split("\n")
        assert out.rstrip().endswith("export: not written")
    code, out, export_path = _gate(capsys, tmp_path, _gate_example())
    assert code == 0 and export_path.is_file(), (
        "the control: a writable path is written"
    )


def test_c8_guards_the_export_against_losing_an_approved_finding():
    """No input reaches C8 while the export code is right, so the guard is fired at the
    export builder itself, with an approved finding whose destinations are cleared."""
    vocabulary, errors = checker.load_vocabulary(_VOCABULARY)
    assert vocabulary is not None, errors
    ctx = checker.make_context(vocabulary, checker.Collector(), True)
    parsed = checker.parse_report(ctx, checker.scan_lines(_gate_example().split("\n")))
    lines = checker.Lines("", "", "", [])
    verdict = ("needs-rework", "", [])
    _export, lost = checker.build_export(ctx, "r.md", parsed, verdict, (3, lines))
    assert lost == [], (
        "the control: every approved finding reaches a group or the agenda"
    )
    next(f for f in parsed.findings if f.id == "F-2").destinations.clear()
    _export, lost = checker.build_export(ctx, "r.md", parsed, verdict, (3, lines))
    assert lost == ["F-2"]


@pytest.mark.parametrize(
    "argv",
    [
        ["--mode", "gate", "report.md"],
        ["--mode", "structure", "--export", "out.json", "report.md"],
        ["--mode", "audit", "report.md"],
        ["--mode", "structure"],
        ["report.md"],
        ["--mode", "gate", "--export", "report.md", "report.md"],
        ["--hash", "case.txt", "--mode", "structure"],
        ["--hash", "case.txt", "report.md"],
        ["--leak-check", "report.md"],
        ["--leak-check", "--mode", "structure"],
        ["--leak-check", "--hash", "-"],
        ["--input", "leak.json"],
        ["--hash", "case.txt", "--input", "leak.json"],
        ["--leak-check", "--input", "leak.json", "--mode", "structure"],
        ["--leak-check", "--input", "leak.json", "report.md"],
        ["--mode", "structure", "--input", "leak.json", "report.md"],
        ["--input-dir", "leak"],
        ["--leak-check", "--input", "leak.json", "--input-dir", "leak"],
        ["--leak-check", "--input-dir", "leak", "report.md"],
        ["--hash", "case.txt", "--input-dir", "leak"],
        ["--vocabulary", "vocabulary.json", "report.md"],
        ["--vocabulary", "vocabulary.json", "--hash", "case.txt"],
        ["--mode"],
        ["--bogus"],
        ["--leak-check", "--input", "a.json", "--input", "b.json"],
        ["--leak-check", "--input-dir", "a", "--input-dir", "b"],
        ["--hash", "a.txt", "--hash", "b.txt"],
        ["--mode", "gate", "--mode", "structure", "report.md"],
        ["--mode", "gate", "--export", "a.json", "--export", "b.json", "report.md"],
        ["--mode", "structure", "--vocabulary", "a", "--vocabulary", "b", "r.md"],
    ],
    ids=[
        "gate-without-export",
        "structure-with-export",
        "unknown-mode",
        "no-report",
        "no-mode",
        "export-is-the-report",
        "hash-with-a-mode",
        "hash-with-a-report",
        "leak-check-with-a-report",
        "leak-check-with-a-mode",
        "leak-check-with-hash",
        "input-without-leak-check",
        "input-with-hash",
        "leak-check-input-with-a-mode",
        "leak-check-input-with-a-report",
        "mode-with-input",
        "input-dir-without-leak-check",
        "input-and-input-dir",
        "leak-check-input-dir-with-a-report",
        "input-dir-with-hash",
        "vocabulary-without-a-mode",
        "vocabulary-with-hash",
        "mode-without-a-value",
        "unknown-option",
        "input-twice",
        "input-dir-twice",
        "hash-twice",
        "mode-twice",
        "export-twice",
        "vocabulary-twice",
    ],
)
def test_a_wrong_invocation_is_cannot_measure(capsys, argv):
    """An option given twice is C1 too: argparse would keep the last one silently, so a
    second --input would decide, unseen, which file is read."""
    code = checker.main(argv, stdin=io.BytesIO(b""))
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C1"), out
    assert out.count("\n") == 1, "nothing more is printed after C1"


@pytest.mark.parametrize(
    ("argv", "named"),
    [
        (["--mode", "structure", "--show-text", "report.md"], ["--leak-check"]),
        (
            ["--mode", "gate", "--export", "out.json", "--show-text", "report.md"],
            ["--leak-check"],
        ),
        (["--hash", "case.txt", "--show-text"], []),
    ],
    ids=[
        "show-text-in-structure-mode",
        "show-text-in-gate-mode",
        "show-text-with-hash",
    ],
)
def test_show_text_without_the_leak_check_is_cannot_measure(capsys, argv, named):
    """--show-text goes with --leak-check only, and its
    C1 line names both; given with --hash, which takes no other option, it is still C1 and
    the line names it. Without the flag, these rows would be C2 for a missing file."""
    code = checker.main(argv, stdin=io.BytesIO(b""))
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C1"), out
    assert out.count("\n") == 1, "nothing more is printed after C1"
    assert [name for name in ["--show-text", *named] if name not in out] == [], out


def _vocabulary_copy(tmp_path, change):
    data = json.loads(_VOCABULARY.read_text(encoding="utf-8"))
    change(data["vocabularies"])
    path = tmp_path / "vocabulary.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _drop(name, key):
    def change(vocabularies):
        vocabularies[name] = [e for e in vocabularies[name] if e["key"] != key]

    return change


_BREAKS = {
    "vocabulary-removed": lambda v: v.pop("tiers"),
    "vocabulary-empty": lambda v: v.update(roles=[]),
    "key-twice": lambda v: v["forms"].append(dict(v["forms"][0])),
    "entry-without-key": lambda v: v["forms"].append({"label": "No key"}),
    "entry-not-an-object": lambda v: v["forms"].append("question"),
    "bad-scope": lambda v: v["criteria"][0].update(scope="everything"),
    "bad-settled-by": lambda v: v["criteria"][0].update(settled_by="nobody"),
    "anchors-empty": lambda v: v["criteria"][0].update(anchors=[]),
    "anchors-not-a-key": lambda v: v["criteria"][0].update(anchors=["image"]),
    "takes-value-missing-destinations": lambda v: v["destinations"][0].pop(
        "takes_value"
    ),
    "takes-value-missing-source-kinds": lambda v: v["source_kinds"][0].pop(
        "takes_value"
    ),
    "takes-value-missing-version-markers": lambda v: v["version_markers"][0].pop(
        "takes_value"
    ),
    "prefix-missing": lambda v: v["id_prefixes"][0].pop("prefix"),
    "named-criterion-missing": _drop("criteria", "parking"),
    "named-destination-missing": _drop("destinations", "discussion"),
    "named-tier-missing": _drop("tiers", "image"),
    "every-key-vocabulary-missing-one": _drop("case_reads", "unchanged"),
    "named-trigger-missing": _drop("trigger_states", "fired"),
}


@pytest.mark.parametrize("name", sorted(_BREAKS))
def test_a_broken_vocabulary_is_cannot_measure(tmp_path, capsys, name):
    vocabulary = _vocabulary_copy(tmp_path, _BREAKS[name])
    report = _write(tmp_path, _example())
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 2, out
    assert out.startswith("cannot measure: C3: the vocabulary from --vocabulary:"), out
    assert out.rstrip().endswith("mode: structure"), "after C3 only the mode line"


@pytest.mark.parametrize("content", ["{not json", '{"format": 1}', "[]"])
def test_an_unparsable_vocabulary_is_cannot_measure(tmp_path, capsys, content):
    vocabulary = tmp_path / "vocabulary.json"
    vocabulary.write_text(content, encoding="utf-8")
    report = _write(tmp_path, _example())
    code, out = _check(
        capsys,
        report,
        "gate",
        "--export",
        str(tmp_path / "e.json"),
        "--vocabulary",
        str(vocabulary),
    )
    assert code == 2 and out.startswith("cannot measure: C3"), out
    assert out.rstrip().endswith("export: not written")


def test_the_vocabulary_file_is_what_decides_a_key(tmp_path, capsys):
    """The control for the vocabulary tests: an added key turns a problem into a pass."""
    text = _plant(
        _example(),
        "- **Addressee:** case-author\n- **Destination:** discussion",
        "- **Addressee:** tester\n- **Destination:** discussion",
    )
    report = _write(tmp_path, text)
    assert _check(capsys, report)[0] == 1
    extra = {"key": "tester", "label": "Tester"}
    vocabulary = _vocabulary_copy(tmp_path, lambda v: v["roles"].append(extra))
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 0, out


def _contract_named_keys():
    """The table under The vocabulary file in checker.md, each 'every key' read as the
    shipped file's keys: {vocabulary: set of keys a rule names}."""
    text = (_REFERENCES / _CONTRACT).read_text(encoding="utf-8")
    lines = text.split("\n")
    start = lines.index("| Vocabulary | Keys the rules name |")
    shipped = json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"]
    named = {}
    for row in lines[start + 2 :]:
        if not row.startswith("|"):
            break
        names_cell, keys_cell = _cells(row)
        for name in _BACKTICKED.findall(names_cell):
            if keys_cell == "every key":
                named[name] = {entry["key"] for entry in shipped[name]}
            else:
                named[name] = set(_BACKTICKED.findall(keys_cell))
    return named


def test_the_named_keys_are_the_contracts_table():
    """Two copies of one fact: the keys the checker binds its rules to, and checker.md."""
    contract = _contract_named_keys()
    code = {name: set(keys) for name, keys in checker.NAMED_KEYS}
    assert len(contract) > 20, f"read {len(contract)} vocabularies from the table"
    assert code == contract


@pytest.mark.parametrize(
    ("name", "key"),
    sorted(
        (name, key) for name, keys in _contract_named_keys().items() for key in keys
    ),
)
def test_a_vocabulary_lacking_a_named_key_is_cannot_measure(
    tmp_path, capsys, name, key
):
    vocabulary = _vocabulary_copy(tmp_path, _drop(name, key))
    report = _write(tmp_path, _example())
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 2 and out.startswith("cannot measure: C3:"), out
    # A criterion that lists the removed anchor type is broken first, and says so.
    found = f"{name} lacks the key {key!r}, which a rule names" in out or (
        name == "anchor_types"
        and "anchors is not a non-empty list of anchor_types keys" in out
    )
    assert found, out


def test_the_checker_names_the_vocabularies_the_file_holds():
    """Two copies of one fact: the checker's list and the shipped file's vocabularies."""
    vocabularies = json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"]
    assert sorted(vocabularies) == sorted(checker.VOCABULARY_NAMES)
    assert len(checker.VOCABULARY_NAMES) > 20, "the comparison is not an empty one"


def _name_vocabulary(text, value):
    declared = "- **Findings declared:** 7"
    return _plant(text, declared, f"{declared}\n- **Vocabulary:** {value}")


def test_the_review_header_names_the_vocabulary(tmp_path, capsys, monkeypatch):
    # The header's path is relative to the working directory, an input the checker
    # reads; chdir sets that process state and replaces no function.
    monkeypatch.chdir(tmp_path)
    team = tmp_path / "team" / "vocabulary.json"
    team.parent.mkdir()
    data = json.loads(_VOCABULARY.read_text(encoding="utf-8"))
    data["vocabularies"]["roles"].append({"key": "tester", "label": "Tester"})
    team.write_text(json.dumps(data), encoding="utf-8")
    tester = _plant(
        _example(),
        "- **Addressee:** case-author\n- **Destination:** discussion",
        "- **Addressee:** tester\n- **Destination:** discussion",
    )
    code, out = _check(capsys, _write(tmp_path, tester))
    assert code == 1 and "Addressee 'tester' is not a roles key" in out, "the control"
    named = _write(tmp_path, _name_vocabulary(tester, "team/vocabulary.json"))
    code = checker.main(["--mode", "structure", str(named)])
    captured = capsys.readouterr()
    assert code == 0, captured.out
    scan = "vocabulary: team/vocabulary.json, from the Review header"
    assert captured.err.rstrip().endswith(scan), captured.err
    missing = _write(tmp_path, _name_vocabulary(tester, "nowhere/vocabulary.json"))
    code, out = _check(capsys, missing)
    assert code == 2 and out.startswith(
        "cannot measure: C3: the vocabulary from the Review header"
    ), out
    code = checker.main(
        ["--mode", "structure", "--vocabulary", "team/vocabulary.json", str(missing)]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.out
    scan = "vocabulary: team/vocabulary.json, from --vocabulary"
    assert captured.err.rstrip().endswith(scan), captured.err


def test_the_scan_line_names_the_shipped_vocabulary_by_its_file_name(
    tmp_path, capsys, monkeypatch
):
    """The vocabulary beside the script is named
    vocabulary.json, never by its full path, which names the machine's folders. The report
    is given relative to the working directory, an input the checker reads; chdir sets that
    process state and replaces no function."""
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, _example())
    code = checker.main(["--mode", "structure", "report.md"])
    captured = capsys.readouterr()
    assert code == 0, captured.out
    scan = "vocabulary: vocabulary.json, from the file beside the script"
    assert captured.err.rstrip().endswith(scan), captured.err
    assert str(_SCRIPTS) not in captured.err, captured.err


@pytest.mark.parametrize(
    "value",
    [
        "/team/vocabulary.json",
        # Built from pieces, so the repository's drive-letter scan finds none here.
        "C" + ":/" + "team/vocabulary.json",
        "~/vocabulary.json",
        "team/\n  vocabulary.json",
    ],
    ids=["root", "drive", "home", "two-lines"],
)
def test_a_vocabulary_value_that_is_not_a_relative_path_reads_the_shipped_file(
    tmp_path, capsys, value
):
    report = _write(tmp_path, _name_vocabulary(_example(), value))
    code = checker.main(["--mode", "structure", str(report)])
    captured = capsys.readouterr()
    assert code == 1 and "is not a path relative to the project root" in captured.out, (
        captured.out
    )
    assert captured.err.rstrip().endswith("from the file beside the script"), (
        captured.err
    )


def test_an_empty_vocabulary_field_counts_as_absent(tmp_path, capsys):
    """G6: a Vocabulary line with no value is no problem, as report-format.md says and
    requirements-review's checker does, and the file beside the script is read."""
    text = _plant(
        _example(),
        "- **Findings declared:** 7",
        "- **Findings declared:** 7\n- **Vocabulary:**",
    )
    code = checker.main(["--mode", "structure", str(_write(tmp_path, text))])
    captured = capsys.readouterr()
    assert code == 0, captured.out
    assert "Vocabulary" not in captured.out, captured.out
    assert captured.err.rstrip().endswith("from the file beside the script"), (
        captured.err
    )


# SHA-256 of b"abc", the published test vector, cut to the registers' 12 characters.
_ABC_MARKER = "hash:ba7816bf8f01"


def test_hash_prints_the_marker_both_registers_write(tmp_path, capsys):
    target = tmp_path / "case.txt"
    target.write_bytes(b"abc")
    code = checker.main(["--hash", str(target)])
    assert (code, capsys.readouterr().out) == (0, _ABC_MARKER + "\n")
    code = checker.main(["--hash", "-"], stdin=io.BytesIO(b"abc"))
    assert (code, capsys.readouterr().out) == (0, _ABC_MARKER + "\n")
    text = _plant(_example(), "| hash:3f9c2a71b0de |", f"| {_ABC_MARKER} |")
    text = _plant(text, "| hash:a41c0e9b27d3 |", f"| {_ABC_MARKER} |")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, "R3 and R5 accept the marker as printed"


@pytest.mark.parametrize("target", ["absent", "folder", "empty-stdin"])
def test_hash_of_nothing_readable_is_cannot_measure(tmp_path, capsys, target):
    if target == "folder":
        argv = ["--hash", str(tmp_path)]
    elif target == "absent":
        argv = ["--hash", str(tmp_path / "absent.txt")]
    else:
        argv = ["--hash", "-"]
    code = checker.main(argv, stdin=io.BytesIO(b""))
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C2"), out


def test_hash_agrees_with_requirements_review(tmp_path):
    """Two copies of one fact: both checkers write the marker of a file, as the bytes
    are; this one writes, for a body on standard input, the marker of that body with LF
    line ends and no trailing newline (G8). Run as scripts in processes of their own."""
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT)
    other = root / _SIBLING / "scripts" / "check_report.py"
    target = tmp_path / "case body.txt"
    # Bytes beyond ASCII and a CRLF, which a text-mode read would change.
    target.write_bytes("Precondition 3: due 1 Dec — 0 of 2\r\n".encode())
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

    def run(script, *argv, data=None):
        done = subprocess.run(
            [sys.executable, "-B", str(script), *argv],
            input=data,
            capture_output=True,
            env=env,
            check=False,
        )
        return done.returncode, done.stdout.decode("utf-8").strip()

    normalised = tmp_path / "normalised body.txt"
    normalised.write_bytes("Precondition 3: due 1 Dec — 0 of 2".encode())
    theirs = run(other, "--hash", str(target))
    mine = run(_SCRIPTS / "check_case_review.py", "--hash", str(target))
    piped = run(
        _SCRIPTS / "check_case_review.py", "--hash", "-", data=target.read_bytes()
    )
    expected = run(other, "--hash", str(normalised))
    assert theirs[0] == 0 and theirs[1].startswith("hash:"), theirs
    assert mine == theirs, ("a file: the bytes unchanged", mine, theirs)
    assert piped == expected != theirs, ("standard input: normalised", piped, expected)


def _sha_marker(data):
    return "hash:" + hashlib.sha256(data).hexdigest()[:12]


def test_hash_of_a_file_hashes_its_bytes_unchanged(tmp_path, capsys):
    """G8: --hash <file> keeps every byte, line ends and trailing newlines included, as
    requirements-review's --hash does; the independent instrument is hashlib."""
    raw = b"Precondition 3\r\nExpected: Renewed\r\n\r\n"
    target = tmp_path / "case.txt"
    target.write_bytes(raw)
    code = checker.main(["--hash", str(target)])
    assert (code, capsys.readouterr().out) == (0, _sha_marker(raw) + "\n")
    target.write_bytes(raw.rstrip(b"\r\n"))
    code = checker.main(["--hash", str(target)])
    assert (code, capsys.readouterr().out) == (0, _sha_marker(raw.rstrip()) + "\n")


def test_hash_from_standard_input_ignores_how_the_body_was_piped(capsys):
    """G8: one body piped with LF, CRLF or CR line ends, with or without trailing
    newlines, gives one marker: that of the body with LF ends and no trailing newline.
    Interior blank lines, spaces and leading newlines are part of the body."""
    body = "Precondition 3: due 1 Dec — 0 of 2\nStep 1: renew  \n\nExpected: Renewed"
    crlf = body.replace("\n", "\r\n")
    cr = body.replace("\n", "\r")
    variants = {
        "lf": body,
        "lf-one-newline": body + "\n",
        "lf-three-newlines": body + "\n\n\n",
        "crlf": crlf,
        "crlf-trailing": crlf + "\r\n",
        "cr": cr,
        "cr-trailing": cr + "\r",
        "mixed-trailing": body + "\r\n\n\r",
    }
    wanted = _sha_marker(body.encode())
    for name, text in variants.items():
        code = checker.main(["--hash", "-"], stdin=io.BytesIO(text.encode()))
        assert (code, capsys.readouterr().out) == (0, wanted + "\n"), name
    for name, other in {
        "changed word": body.replace("Renewed", "Refused"),
        "trailing space kept": body + " ",
        "leading newline kept": "\n" + body,
        "interior blank line kept": body.replace("\n\n", "\n"),
    }.items():
        code = checker.main(["--hash", "-"], stdin=io.BytesIO(other.encode()))
        assert (code, capsys.readouterr().out) == (
            0,
            _sha_marker(other.encode()) + "\n",
        )
        assert _sha_marker(other.encode()) != wanted, name


@pytest.mark.parametrize("data", [b"\n", b"\r\n\r\n", b"\r"], ids=["lf", "crlf", "cr"])
def test_hash_of_only_newlines_is_cannot_measure(capsys, data):
    """G8: a pipe that holds nothing but line ends, once they are removed, is as empty as
    one that holds nothing, and more often a failed slice than an empty case."""
    code = checker.main(["--hash", "-"], stdin=io.BytesIO(data))
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C2"), out


def test_hash_from_standard_input_drops_a_leading_byte_order_mark(tmp_path, capsys):
    """H3: a body piped with a leading UTF-8 byte-order mark, as some shells and editors
    write it, has the marker of the body without it; the mark is dropped before the line
    ends are read, and one that is not leading is part of the body. --hash <file> still
    hashes the bytes unchanged, as requirements-review's does."""
    body = "Precondition 3: due 1 Dec — 0 of 2\nExpected: Renewed"
    bom = b"\xef\xbb\xbf"
    wanted = _sha_marker(body.encode())
    for name, data in {
        "lf": bom + body.encode(),
        "crlf-trailing": bom + body.replace("\n", "\r\n").encode() + b"\r\n",
    }.items():
        code = checker.main(["--hash", "-"], stdin=io.BytesIO(data))
        assert (code, capsys.readouterr().out) == (0, wanted + "\n"), name
    inner = body.encode() + bom
    code = checker.main(["--hash", "-"], stdin=io.BytesIO(inner))
    assert (code, capsys.readouterr().out) == (0, _sha_marker(inner) + "\n")
    code = checker.main(["--hash", "-"], stdin=io.BytesIO(bom + b"\r\n"))
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C2"), out
    target = tmp_path / "case.txt"
    target.write_bytes(bom + body.encode())
    code = checker.main(["--hash", str(target)])
    assert (code, capsys.readouterr().out) == (
        0,
        _sha_marker(bom + body.encode()) + "\n",
    )


def _leak(capsys, payload, *extra):
    data = (
        payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    )
    code = checker.main(["--leak-check", *extra], stdin=io.BytesIO(data))
    return code, capsys.readouterr().out


_LEAK_CASES = [
    {
        "id": "QA-302",
        "title": "Renewal moves the due date forward",
        "body": "The loan page shows shelf mark 598.20 after the renewal.",
    },
    {
        "id": "QA-305",
        "title": "Member gets a confirmation",
        "body": "After renewing, the member receives the confirmation message within a minute.",
    },
    {"id": "QA-307", "title": "Renew one copy", "body": None},
]


def _leak_input(baseline, reader_input="the ticket's acceptance criteria"):
    return {
        "format": 1,
        "baseline": baseline,
        "reader_input": reader_input,
        "cases": _LEAK_CASES,
        "earlier_ids": ["F-3", "BC-2"],
    }


def test_the_contracts_leak_input_is_clean(capsys):
    example = json.loads(
        _reference(_CONTRACT, "json", '{\n  "format": 1,\n  "baseline"')
    )
    code, out = _leak(capsys, example)
    assert code == 0, out
    assert out == (
        "leak check (partial by design): clean\n"
        "scanned: baseline 8 words; reader input 13 words; cases 2 (titles 2, bodies 1); "
        "sequences of 6 words, titles of 3 words or more, values of 4 characters or more\n"
    )


def test_the_leak_lines_are_the_ones_checker_md_shows(capsys):
    baseline = (
        "QA-302 is covered. Renewal moves the due date forward. Then the member "
        "receives the confirmation message. The mark is 598.20 and RC-3 holds it. See F-3."
    )
    code, out = _leak(capsys, _leak_input(baseline))
    assert code == 1, out
    lines = out.split("\n")
    assert lines[0] == "leak check (partial by design): leak"
    assert "\n".join(lines[1:-2]) + "\n" == _reference(
        _CONTRACT, "text", "leak: case id"
    )
    # "ticket's" is two words, ticket and s: words are runs of letters and digits.
    assert lines[-2].startswith(
        "scanned: baseline 30 words; reader input 5 words; cases 3 (titles 3, bodies 2)"
    )
    # --show-text changes the sequence and value lines alone, to checker.md's words.
    code, out = _leak(capsys, _leak_input(baseline), "--show-text")
    shown = out.split("\n")
    assert code == 1 and shown[:3] + shown[5:] == lines[:3] + lines[5:], out
    assert "\n".join(shown[3:5]) + "\n" == _reference(
        _CONTRACT, "text", "leak: 6-word sequence"
    )


@pytest.mark.parametrize(
    ("baseline", "signal", "line", "extra"),
    [
        ("The reader mentions QA-302 here.", "QA-302", "leak: case id QA-302", ()),
        (
            "It says renewal moves the due date forward somewhere.",
            "Renewal moves the due date forward",
            "leak: title of QA-302",
            (),
        ),
        (
            "Then the member receives the confirmation message again.",
            "the member receives the confirmation message",
            "leak: 6-word sequence from QA-305: the member receives the confirmation message",
            ("--show-text",),
        ),
        (
            "A shelf mark of 598.20 is given.",
            "598.20",
            "leak: value 598.20 from QA-302",
            ("--show-text",),
        ),
        ("See RC-3 for details.", "RC-3", "leak: review id RC-3", ()),
        ("As in F-3 before.", "F-3", "leak: earlier report id F-3", ()),
    ],
    ids=["case-id", "title", "sequence", "value", "review-id", "earlier-id"],
)
def test_each_leak_signal_is_caught_unless_the_reader_was_given_it(
    capsys, baseline, signal, line, extra
):
    """A sequence or a value shows its words under --show-text only, so those two rows
    give the flag; the other lines hold ids alone and read the same either way."""
    code, out = _leak(capsys, _leak_input(baseline), *extra)
    assert code == 1 and out.split("\n")[1:-2] == [line], out
    code, out = _leak(
        capsys, _leak_input(baseline, f"the ticket says: {signal}"), *extra
    )
    assert code == 0 and out.startswith("leak check (partial by design): clean"), out


def test_a_text_reported_once_is_not_reported_again(capsys):
    """A case id that is also a value, and an earlier id that is also a review id."""
    cases = [{"id": "QA-302", "title": "", "body": "Opened as QA-302 from the list"}]
    payload = {
        "format": 1,
        "baseline": "QA-302 and BC-2",
        "reader_input": "",
        "cases": cases,
        "earlier_ids": ["BC-2"],
    }
    code, out = _leak(capsys, payload)
    assert code == 1 and out.split("\n")[1:-2] == [
        "leak: case id QA-302",
        "leak: review id BC-2",
    ], out


def _one_body_leak(body, baseline):
    """An input whose one case, QA-305, has this body, against this reply."""
    case = {"id": "QA-305", "title": "", "body": body}
    return {"format": 1, "baseline": baseline, "reader_input": "", "cases": [case]}


def test_overlapping_sequences_from_one_case_are_one_hit(capsys):
    """One copied phrase of nine words is four overlapping 6-word sequences, and
    one hit for the person to rule: its length and its words. A phrase past twelve words
    shows its first and last six; two phrases apart stay two hits."""
    body = (
        "After renewing, the member receives the confirmation message within five "
        "minutes of the request, and the loan page then shows the status Renewed "
        "with the due date next to the loan title in bold."
    )
    nine = "Then the member receives the confirmation message within five minutes."
    code, out = _leak(capsys, _one_body_leak(body, nine), "--show-text")
    assert code == 1 and out.split("\n")[1:-2] == [
        "leak: 9-word sequence from QA-305: the member receives the confirmation "
        "message within five minutes"
    ], out
    long = (
        "So the loan page then shows the status Renewed with the due date next "
        "to the loan title in bold."
    )
    code, out = _leak(capsys, _one_body_leak(body, long), "--show-text")
    assert code == 1 and out.split("\n")[1:-2] == [
        "leak: 19-word sequence from QA-305: the loan page then shows the ... to the "
        "loan title in bold"
    ], out
    apart = (
        "First the member receives the confirmation message within. Later the status "
        "renewed with the due date."
    )
    code, out = _leak(capsys, _one_body_leak(body, apart), "--show-text")
    assert code == 1 and out.split("\n")[1:-2] == [
        "leak: 7-word sequence from QA-305: the member receives the confirmation "
        "message within",
        "leak: 7-word sequence from QA-305: the status renewed with the due date",
    ], out


# A body of 34 words shaped as the test above's, and the reply that copies its words 3 to
# 11: the input of the tests below that report a leak's location.
_RR17_BODY = (
    "After renewing, the member receives the confirmation message within five "
    "minutes of the request, and the loan page then shows the status Renewed "
    "with the due date next to the loan title in bold."
)
_NINE_WORDS = "Then the member receives the confirmation message within five minutes."


def _hits(out):
    """A leak check's hit lines: those between its first line and its scan line."""
    return out.split("\n")[1:-2]


def _copied(line, words):
    """The listed words the line holds as whole words, in any letter case."""
    held = set(re.findall(r"[^\W_]+", line.lower()))
    return [word for word in words if word in held]


def test_a_leak_is_reported_by_its_location(capsys):
    """A reply that copies nine words of QA-305's body
    is one line naming the case, the part read and the words' numbers, counted from 1 with
    both ends included, and no word of the hit, so the check's own output carries no case
    text."""
    code, out = _leak(capsys, _one_body_leak(_RR17_BODY, _NINE_WORDS))
    assert code == 1 and out.startswith("leak check (partial by design): leak\n"), out
    hits = _hits(out)
    assert hits == ["leak: 9-word sequence from QA-305: body, words 3 to 11"], out
    shown = "the member receives the confirmation message within five minutes"
    assert shown not in out, "the hit's words, as --show-text prints them"
    # "the" is left out: a location line may use it, so it would prove no copying.
    assert _copied(hits[0], [w for w in shown.split() if w != "the"]) == [], hits
    assert "RC-" not in hits[0], "both input forms print the same lines (H2)"
    # Two copies of one fact: the line is checker.md's nine-word example.
    assert hits[0] + "\n" == _reference(_CONTRACT, "text", "leak: 9-word sequence")


@pytest.mark.parametrize(
    ("case", "reply", "lines", "words"),
    [
        (
            {"id": "QA-305", "title": "", "body": _RR17_BODY},
            "After renewing, the member receives the",
            ["leak: 6-word sequence from QA-305: body, words 1 to 6"],
            ["after", "renewing", "member", "receives"],
        ),
        (
            {"id": "QA-305", "title": "", "body": _RR17_BODY},
            "So the loan page then shows the status Renewed with the due date "
            "next to the loan title in bold.",
            ["leak: 19-word sequence from QA-305: body, words 16 to 34"],
            ["loan", "page", "then", "shows", "status", "renewed", "with"]
            + ["due", "date", "next", "title", "bold"],
        ),
        (
            {"id": "QA-305", "title": "", "body": _RR17_BODY},
            "First the member receives the confirmation message within. Later the "
            "status renewed with the due date.",
            [
                "leak: 7-word sequence from QA-305: body, words 3 to 9",
                "leak: 7-word sequence from QA-305: body, words 21 to 27",
            ],
            ["member", "receives", "confirmation", "message", "within", "status"]
            + ["renewed", "due", "date"],
        ),
        (
            {
                "id": "QA-305",
                "title": "",
                "body": "Re-check 598.20 first: the loan page then shows the status",
            },
            "So the loan page then shows the title.",
            ["leak: 6-word sequence from QA-305: body, words 6 to 11"],
            ["loan", "page", "then", "shows"],
        ),
        (
            {
                "id": "QA-301",
                "title": "Member renews a borrowed copy before the notice is printed",
                "body": None,
            },
            "Someone renews a borrowed copy before the desk closes.",
            ["leak: 6-word sequence from QA-301: title, words 2 to 7"],
            ["renews", "borrowed", "copy", "before"],
        ),
    ],
    ids=["first-word", "last-word", "two-phrases", "words-not-tokens", "title"],
)
def test_a_sequence_is_located_by_its_part_and_word_numbers(
    capsys, case, reply, lines, words
):
    """The range runs from the first copied word to the
    last, counted in words from 1 and including both ends, within the title or the body
    that holds it: not in tokens ("Re-check 598.20" is four words and two tokens), not from
    0, and not only to the start of the last six-word sequence. A title copied in part is a
    sequence, not a title."""
    payload = {"format": 1, "baseline": reply, "reader_input": "", "cases": [case]}
    code, out = _leak(capsys, payload)
    assert code == 1 and _hits(out) == lines, out
    assert [_copied(line, words) for line in lines] == [[] for _ in lines], lines
    assert "..." not in out, "a long hit is located, never shortened"


@pytest.mark.parametrize(
    ("case", "reply", "line", "value"),
    [
        (
            {
                "id": "QA-302",
                "title": "",
                "body": "Re-check: the loan page shows shelf 598.20.",
            },
            "A shelf mark of 598.20 is shown.",
            "leak: value from QA-302: body, token 7",
            "598",
        ),
        (
            {"id": "QA-303", "title": "Renewal of a third copy 641.50", "body": None},
            "The mark 641.50 shows.",
            "leak: value from QA-303: title, token 6",
            "641",
        ),
    ],
    ids=["body", "title"],
)
def test_a_value_is_located_by_its_part_and_token_number(
    capsys, case, reply, line, value
):
    """A value's line gives its part and its number
    among the part's tokens, counted from 1: 598.20 is token 7 of that body, where its
    number among the words would be 8 and a count from 0 would give 6. The line holds
    neither the value nor the whole number in front of its point."""
    payload = {"format": 1, "baseline": reply, "reader_input": "", "cases": [case]}
    code, out = _leak(capsys, payload)
    assert code == 1 and _hits(out) == [line], out
    assert value not in line, line


# A body that opens with "Re-check:", two words and one token, and holds a capital, so
# its word and token numbers differ; _NINE_WORDS copies its words 5 to 13.
_LOCATE_BODY = (
    "Re-check: After renewing, the Member receives the confirmation message within "
    "five minutes of the request, and the loan page, once reloaded, shows Renewed."
)
_LOCATE_WORDS = ["renewing", "member", "receives", "confirmation", "message"]
_LOCATE_WORDS += ["minutes", "request", "loan", "reloaded", "renewed"]


def _locate(capsys, stdin, *argv):
    code = checker.main(["--locate", *argv], stdin=io.BytesIO(stdin))
    return code, capsys.readouterr().out


def test_locate_prints_the_words_a_sequence_line_locates(capsys):
    """The location a sequence line prints after its part, with that part piped, gives
    the words --show-text shows for the hit, counted as the leak check counts them; a
    leading byte-order mark and CRLF line ends in the pipe change nothing."""
    payload = _one_body_leak(_LOCATE_BODY, _NINE_WORDS)
    code, out = _leak(capsys, payload)
    hit = "leak: 9-word sequence from QA-305: body, words 5 to 13"
    assert code == 1 and _hits(out) == [hit], out
    location = hit.rsplit(", ", 1)[1]
    code, out = _leak(capsys, payload, "--show-text")
    assert code == 1 and len(_hits(out)) == 1, out
    shown = _hits(out)[0].split(": ", 2)[2]
    code, out = _locate(capsys, _LOCATE_BODY.encode("utf-8"), location)
    assert code == 0 and out == f"{shown}\n", (out, shown)
    piped = "\ufeff" + _LOCATE_BODY.replace(", ", ",\r\n", 3)
    assert piped.count("\r\n") == 3
    code, out = _locate(capsys, piped.encode("utf-8"), location)
    assert code == 0 and out == f"{shown}\n", (out, shown)


def test_locate_prints_the_token_a_value_line_locates(capsys):
    """The location a value line prints gives the token --show-text shows."""
    body = "Re-check: the loan page shows shelf 598.20."
    case = {"id": "QA-302", "title": "", "body": body}
    reply = "A shelf mark of 598.20 is shown."
    payload = {"format": 1, "baseline": reply, "reader_input": "", "cases": [case]}
    code, out = _leak(capsys, payload)
    hit = "leak: value from QA-302: body, token 7"
    assert code == 1 and _hits(out) == [hit], out
    code, out = _leak(capsys, payload, "--show-text")
    assert code == 1 and _hits(out) == ["leak: value 598.20 from QA-302"], out
    code, out = _locate(capsys, body.encode("utf-8"), hit.rsplit(", ", 1)[1])
    assert code == 0 and out == "598.20\n", out


@pytest.mark.parametrize(
    ("location", "stdin", "condition"),
    [
        ("words 40 to 41", _LOCATE_BODY.encode("utf-8"), "C12"),
        ("token 40", _LOCATE_BODY.encode("utf-8"), "C12"),
        ("words 9 to 3", _LOCATE_BODY.encode("utf-8"), "C12"),
        ("words 1 to 6", b" \r\n\t\n", "C2"),
        ("words 1 to 6", b"\xff\xfe" + _LOCATE_BODY.encode("utf-8"), "C2"),
        ("words 0 to 5", _LOCATE_BODY.encode("utf-8"), "C1"),
        ("word 5", _LOCATE_BODY.encode("utf-8"), "C1"),
        ("body, words 5 to 13", _LOCATE_BODY.encode("utf-8"), "C1"),
    ],
    ids=[
        "past-the-last-word",
        "past-the-last-token",
        "first-after-last",
        "nothing-piped",
        "not-utf8",
        "word-0",
        "not-a-location",
        "the-part-left-in",
    ],
)
def test_locate_outside_its_text_is_cannot_measure(capsys, location, stdin, condition):
    code, out = _locate(capsys, stdin, location)
    assert code == 2, out
    assert out.startswith(f"cannot measure: {condition}:") and out.count("\n") == 1, out
    assert _copied(out, _LOCATE_WORDS) == [], "no word of the text is printed"


@pytest.mark.parametrize(
    "extra",
    [
        ["report.md"],
        ["--hash", "-"],
        ["--leak-check"],
        ["--mode", "structure"],
        ["--locate", "token 3"],
    ],
    ids=["a-report", "hash", "leak-check", "mode", "twice"],
)
def test_locate_takes_no_other_option(capsys, extra):
    code, out = _locate(capsys, _LOCATE_BODY.encode("utf-8"), "words 5 to 13", *extra)
    assert code == 2, out
    assert out.startswith("cannot measure: C1:") and out.count("\n") == 1, out
    assert _copied(out, _LOCATE_WORDS) == [], "no word of the text is printed"


@pytest.mark.parametrize(
    ("payload", "condition"),
    [
        (b"not json", "C10"),
        (b"\xff\xfe", "C10"),
        ([1, 2], "C10"),
        ({"format": 1, "baseline": "x", "reader_input": ""}, "C10"),
        (
            {"format": 2, "baseline": "x", "reader_input": "", "cases": _LEAK_CASES},
            "C10",
        ),
        (
            {"format": True, "baseline": "x", "reader_input": "", "cases": _LEAK_CASES},
            "C10",
        ),
        (
            {"format": 1.0, "baseline": "x", "reader_input": "", "cases": _LEAK_CASES},
            "C10",
        ),
        ({"format": 1, "baseline": 7, "reader_input": "", "cases": _LEAK_CASES}, "C10"),
        (
            {
                "format": 1,
                "baseline": "x",
                "reader_input": "",
                "cases": [{"id": "", "title": "", "body": None}],
            },
            "C10",
        ),
        (
            {
                "format": 1,
                "baseline": "x",
                "reader_input": "",
                "cases": [{"id": "QA-1", "title": "", "body": 3}],
            },
            "C10",
        ),
        (
            {
                "format": 1,
                "baseline": "x",
                "reader_input": "",
                "cases": [{"id": "QA-1", "title": ""}],
            },
            "C10",
        ),
        (
            {
                "format": 1,
                "baseline": "x",
                "reader_input": "",
                "cases": _LEAK_CASES,
                "earlier_ids": "F-3",
            },
            "C10",
        ),
        (
            {
                "format": 1,
                "baseline": "  \n ",
                "reader_input": "",
                "cases": _LEAK_CASES,
            },
            "C11",
        ),
        ({"format": 1, "baseline": "x", "reader_input": "", "cases": []}, "C11"),
    ],
    ids=[
        "not-json",
        "not-utf8",
        "not-an-object",
        "key-missing",
        "format-2",
        "format-true",
        "format-float",
        "baseline-not-a-string",
        "case-id-empty",
        "case-body-a-number",
        "case-key-missing",
        "earlier-ids-not-a-list",
        "baseline-blank",
        "no-cases",
    ],
)
def test_a_malformed_leak_input_is_cannot_measure(capsys, payload, condition):
    code, out = _leak(capsys, payload)
    assert code == 2, out
    assert out.startswith(f"cannot measure: {condition}:") and out.count("\n") == 1, out


def _leak_from_file(capsys, path, stdin=b""):
    code = checker.main(["--leak-check", "--input", str(path)], stdin=io.BytesIO(stdin))
    return code, capsys.readouterr().out


def _leak_file(tmp_path, payload):
    path = tmp_path / "leak-input.json"
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    path.write_bytes(data)
    return path


def test_the_leak_check_reads_its_input_from_a_file_when_given_one(tmp_path, capsys):
    """G4: --input names the file the JSON object is read from, in place of standard
    input, for a body too long for a command line; the lines are the same either way."""
    clean = _leak_input("Nothing from a case shows in this reply.")
    leaking = _leak_input("The reader mentions QA-302 here.")
    for payload, code in ((clean, 0), (leaking, 1)):
        by_pipe = _leak(capsys, payload)
        by_file = _leak_from_file(capsys, _leak_file(tmp_path, payload))
        assert by_pipe[0] == code, by_pipe
        assert by_file == by_pipe, (by_file, by_pipe)
    assert "leak: case id QA-302" in by_file[1], "the plant fired through the file too"


def test_the_leak_check_reads_the_file_and_not_standard_input(tmp_path, capsys):
    """With --input, whatever is on standard input is not read."""
    clean_file = _leak_file(tmp_path, _leak_input("Nothing from a case shows."))
    leaking = json.dumps(_leak_input("The reader mentions QA-302 here.")).encode()
    code, out = _leak_from_file(capsys, clean_file, stdin=leaking)
    assert code == 0 and out.startswith("leak check (partial by design): clean"), out


@pytest.mark.parametrize("kind", ["missing", "folder"])
def test_a_leak_input_file_that_cannot_be_read_is_cannot_measure(
    tmp_path, capsys, kind
):
    path = tmp_path / "absent.json" if kind == "missing" else tmp_path
    code, out = _leak_from_file(capsys, path)
    assert code == 2 and out.startswith("cannot measure: C2:"), out
    assert out.count("\n") == 1, "nothing more is printed after C2"


@pytest.mark.parametrize(
    ("data", "condition"),
    [
        (b"not json", "C10"),
        (
            json.dumps({"format": 1, "baseline": "x", "reader_input": ""}).encode(),
            "C10",
        ),
        (
            json.dumps(
                {"format": 1, "baseline": " ", "reader_input": "", "cases": _LEAK_CASES}
            ).encode(),
            "C11",
        ),
    ],
    ids=["not-json", "key-missing", "baseline-blank"],
)
def test_a_malformed_leak_input_file_names_the_file_not_standard_input(
    tmp_path, capsys, data, condition
):
    code, out = _leak_from_file(capsys, _leak_file(tmp_path, data))
    assert code == 2 and out.startswith(f"cannot measure: {condition}:"), out
    assert "standard input" not in out and out.count("\n") == 1, out


def _leak_folder(root, payload):
    """The folder --input-dir reads, built from a JSON-shaped payload: each case the file
    cases/RC-<n>.txt, its first line the case's id and title, then its body."""
    folder = root / "leak-folder"
    (folder / "cases").mkdir(parents=True)
    (folder / "reader-input.txt").write_text(payload["reader_input"], encoding="utf-8")
    (folder / "reply.txt").write_text(payload["baseline"], encoding="utf-8")
    for number, case in enumerate(payload["cases"], start=1):
        first = f"{case['id']} {case['title']}".rstrip()
        body = "" if case["body"] is None else "\n" + case["body"]
        path = folder / "cases" / f"RC-{number}.txt"
        path.write_text(first + body, encoding="utf-8")
    if "earlier_ids" in payload:
        lines = "".join(f"{earlier}\n" for earlier in payload["earlier_ids"])
        (folder / "earlier-ids.txt").write_text(lines, encoding="utf-8")
    return folder


def _leak_from_folder(capsys, folder, *extra, stdin=b""):
    argv = ["--leak-check", "--input-dir", str(folder), *extra]
    code = checker.main(argv, stdin=io.BytesIO(stdin))
    return code, capsys.readouterr().out


def test_the_leak_check_reads_a_folder_of_plain_text_files(tmp_path, capsys):
    """H2: --input-dir reads the input from plain text files, so nothing is typed as
    JSON; the lines are the ones the same input gives as one JSON object, located by
    default and in words under --show-text, and standard input is not read."""
    clean = _leak_input("Nothing from a case shows in this reply.")
    leaking = _leak_input(
        "QA-302 is covered. Renewal moves the due date forward. Then the member "
        "receives the confirmation message. The mark is 598.20 and RC-3 holds it. See F-3."
    )
    for name, payload, code in (("clean", clean, 0), ("leaking", leaking, 1)):
        by_pipe = _leak(capsys, payload)
        folder = _leak_folder(tmp_path / name, payload)
        by_folder = _leak_from_folder(capsys, folder, stdin=b"not json")
        assert by_pipe[0] == code, by_pipe
        assert by_folder == by_pipe, (by_folder, by_pipe)
    assert "leak: earlier report id F-3" in by_folder[1], "earlier-ids.txt was read"
    located = _hits(by_folder[1])
    assert "leak: 6-word sequence from QA-305: body, words 3 to 8" in located, located
    assert "leak: value from QA-302: body, token 7" in located, located
    by_pipe = _leak(capsys, leaking, "--show-text")
    by_folder = _leak_from_folder(capsys, folder, "--show-text")
    assert by_pipe[0] == 1 and by_folder == by_pipe, (by_folder, by_pipe)
    shown = _hits(by_folder[1])
    # The words the location line numbers, read from the input: words 3 to 8 of QA-305.
    body = next(case["body"] for case in leaking["cases"] if case["id"] == "QA-305")
    words = " ".join(re.findall(r"[^\W_]+", body.lower())[2:8])
    sequence = f"leak: 6-word sequence from QA-305: {words}"
    assert sequence in shown and "leak: value 598.20 from QA-302" in shown, shown


def test_a_folder_case_file_is_its_first_line_then_its_body(tmp_path, capsys):
    """H2: a case file's first line is the case's own id and its title, the rest its
    body; a byte-order mark and CRLF line ends change nothing, a file with nothing after
    its first line has no body, and the cases are read in the order of their RC- numbers,
    RC-10 after RC-3."""
    folder = tmp_path / "leak-folder"
    cases = folder / "cases"
    cases.mkdir(parents=True)
    bom = b"\xef\xbb\xbf"
    (folder / "reader-input.txt").write_bytes(bom + b"the ticket's acceptance criteria")
    (folder / "reply.txt").write_bytes(
        bom + b"The marks 598.20, 530.00 and 641.50 show."
    )
    (cases / "RC-10.txt").write_bytes(
        b"QA-310 Renewal of a second copy\r\nShelf 530.00.\r\n"
    )
    (cases / "RC-2.txt").write_bytes(bom + b"QA-302\r\nThe mark is 598.20.")
    (cases / "RC-3.txt").write_bytes(b"QA-303 Renewal of a third copy 641.50")
    code, out = _leak_from_folder(capsys, folder, "--show-text")
    assert code == 1 and out.split("\n")[1:] == [
        "leak: value 598.20 from QA-302",
        "leak: value 641.50 from QA-303",
        "leak: value 530.00 from QA-310",
        "scanned: baseline 10 words; reader input 5 words; cases 3 (titles 2, bodies 2); "
        "sequences of 6 words, titles of 3 words or more, values of 4 characters or more",
        "",
    ], out


def _case_folder(root, files, reply):
    """An --input-dir folder whose cases/RC-<n>.txt holds files[n], beside the reply."""
    folder = root / "leak-folder"
    (folder / "cases").mkdir(parents=True)
    reader = "the ticket's acceptance criteria"
    (folder / "reader-input.txt").write_text(reader, encoding="utf-8")
    (folder / "reply.txt").write_text(reply, encoding="utf-8")
    for number, text in files.items():
        (folder / "cases" / f"RC-{number}.txt").write_text(text, encoding="utf-8")
    return folder


def test_a_folder_hit_is_located_as_a_json_hit_is(tmp_path, capsys):
    """H2: a folder's sequence and value lines name the case, the part and the number, as
    one JSON object's do, in the order of the RC- numbers (RC-10 after RC-3); no line
    names a case file, since both input forms print the same lines, or holds a value."""
    files = {
        10: "QA-310 Renewal of a second copy\nShelf 530.00.",
        2: "QA-302\nThe mark is 598.20.",
        3: "QA-303 Renewal of a third copy 641.50",
    }
    reply = "The marks 598.20, 530.00 and 641.50 show."
    code, out = _leak_from_folder(capsys, _case_folder(tmp_path / "v", files, reply))
    hits = _hits(out)
    assert code == 1 and hits == [
        "leak: value from QA-302: body, token 4",
        "leak: value from QA-303: title, token 6",
        "leak: value from QA-310: body, token 2",
    ], out
    held = [text for text in ("RC-", "598.20", "530.00", "641.50") if text in str(hits)]
    assert held == [], hits
    files = {7: "QA-305\n" + _RR17_BODY}
    folder = _case_folder(tmp_path / "s", files, _NINE_WORDS)
    code, out = _leak_from_folder(capsys, folder)
    assert code == 1 and _hits(out) == [
        "leak: 9-word sequence from QA-305: body, words 3 to 11"
    ], out


def _empty_cases(folder):
    for path in (folder / "cases").iterdir():
        path.unlink()


_FOLDER_BREAKS = {
    "no-reader-input": (
        lambda f: (f / "reader-input.txt").unlink(),
        "C10: reader-input.txt is missing or is not a file",
    ),
    "no-reply": (
        lambda f: (f / "reply.txt").unlink(),
        "C10: reply.txt is missing or is not a file",
    ),
    "empty-cases": (_empty_cases, "C10: cases/ is empty"),
    "no-cases": (
        lambda f: shutil.rmtree(f / "cases"),
        "C10: cases/ is missing or is not a folder",
    ),
    "misnamed-case": (
        lambda f: (f / "cases" / "RC-1.txt").rename(f / "cases" / "QA-302.txt"),
        "C10: cases/QA-302.txt is not a file named RC-<n>.txt",
    ),
    "case-without-an-id": (
        lambda f: (f / "cases" / "RC-1.txt").write_text("\nA body.", encoding="utf-8"),
        "C10: cases/RC-1.txt: the first line holds no case id",
    ),
    "reply-not-utf8": (
        lambda f: (f / "reply.txt").write_bytes(b"\xff\xfe"),
        "C10: reply.txt is not UTF-8",
    ),
    "two-ids-on-a-line": (
        lambda f: (f / "earlier-ids.txt").write_text("F-3 F-4\n", encoding="utf-8"),
        "C10: earlier-ids.txt line 1 holds more than one id",
    ),
    "blank-reply": (
        lambda f: (f / "reply.txt").write_text("  \n", encoding="utf-8"),
        "C11: reply.txt is empty or only whitespace",
    ),
    "missing-folder": (lambda f: shutil.rmtree(f), "C2: "),
}


@pytest.mark.parametrize("kind", sorted(_FOLDER_BREAKS))
def test_a_leak_folder_off_its_layout_is_cannot_measure(tmp_path, capsys, kind):
    """H2: a folder without reader-input.txt or reply.txt, or with no case file in
    cases/, is C10 as a malformed JSON object is; so is a file the layout cannot read.
    The control: the same folder unbroken is measured."""
    payload = _leak_input("Nothing from a case shows in this reply.")
    folder = _leak_folder(tmp_path, payload)
    assert _leak_from_folder(capsys, folder)[0] == 0, "the control is measured"
    breaks, expected = _FOLDER_BREAKS[kind]
    breaks(folder)
    code, out = _leak_from_folder(capsys, folder)
    assert code == 2 and out.startswith(f"cannot measure: {expected}"), out
    assert out.count("\n") == 1, "nothing more is printed after the condition"


_MARKER = re.compile(r"^<!-- vocabulary: (\S+) -->$")
_CRITERIA_COLUMNS = ("Scope", "Settled by", "Anchors")


def _marked_tables(text):
    """Each marked table as (vocabulary name, header cells, data rows as cells)."""
    lines = text.split("\n")
    tables = []
    for index, line in enumerate(lines):
        match = _MARKER.match(line.strip())
        if match is None:
            continue
        rows = []
        for row in lines[index + 1 :]:
            if not row.startswith("|"):
                break
            rows.append(row)
        header = _cells(rows[0]) if rows else []
        tables.append((match.group(1), header, [_cells(row) for row in rows[2:]]))
    return tables


def _plain(cell):
    return cell.replace("`", "").strip()


def _criteria_problems(name, header, rows, entries):
    """The Scope, Settled by and Anchors columns of the criteria table, against the file."""
    missing = [column for column in _CRITERIA_COLUMNS if column not in header]
    if missing:
        return [f"{name}: the criteria table lacks the columns {missing}"]
    problems = []
    by_key = {entry["key"]: entry for entry in entries}
    scope, settled, anchors = (header.index(column) for column in _CRITERIA_COLUMNS)
    for row in rows:
        key = _plain(row[0])
        entry = by_key.get(key)
        if entry is None or len(row) != len(header):
            continue
        found = (
            _plain(row[scope]),
            _plain(row[settled]),
            _BACKTICKED.findall(row[anchors]),
        )
        wanted = (entry["scope"], entry["settled_by"], entry["anchors"])
        if found != wanted:
            problems.append(f"{name}: {key}: the row says {found}, the file {wanted}")
    return problems


def _parity(references, vocabulary_file):
    """The differences between the marked tables and the file, each vocabulary's number
    of marked tables, and how many marked tables were read."""
    vocabularies = json.loads(vocabulary_file.read_text(encoding="utf-8"))[
        "vocabularies"
    ]
    expected = {
        name: [entry["key"] for entry in entries]
        for name, entries in vocabularies.items()
    }
    listed = dict.fromkeys(expected, 0)
    problems = []
    read = 0
    for path in sorted(references.glob("*.md")):
        for name, header, rows in _marked_tables(path.read_text(encoding="utf-8")):
            read += 1
            if name not in expected:
                problems.append(f"{path.name}: {name} is not a vocabulary")
                continue
            listed[name] += 1
            keys = [
                m.group(1) if (m := _BACKTICKED.fullmatch(row[0])) else f"<{row[0]}>"
                for row in rows
            ]
            if keys != expected[name]:
                extra = [k for k in keys if k not in expected[name]]
                lacking = [k for k in expected[name] if k not in keys]
                problems.append(
                    f"{path.name}: {name}: extra {extra}, missing {lacking}, or the order differs"
                )
            if name == "criteria":
                problems.extend(
                    _criteria_problems(path.name, header, rows, vocabularies[name])
                )
    return problems, listed, read


def test_every_marked_table_matches_vocabulary_json(tmp_path):
    planted = tmp_path / "references"
    shutil.copytree(_REFERENCES, planted)
    grammar = planted / _FORMAT
    lines = grammar.read_text(encoding="utf-8").split("\n")
    marker = lines.index("<!-- vocabulary: anchor_types -->")
    lines.insert(marker + 3, "| `planted-extra-key` | a planted row | nothing |")
    grammar.write_text("\n".join(lines), encoding="utf-8")
    problems, _listed, _read = _parity(planted, _VOCABULARY)
    assert any("planted-extra-key" in problem for problem in problems), problems

    problems, listed, read = _parity(_REFERENCES, _VOCABULARY)
    twice = [
        f"{name} is listed in {n} marked tables, not 1"
        for name, n in listed.items()
        if n > 1
    ]
    assert read > 0, "no marked table was read"
    assert problems + twice == [], f"read {read} marked tables: {problems + twice}"


def test_the_criteria_columns_are_compared_with_the_file(tmp_path):
    """The criteria table's Scope, Settled by and Anchors columns, on a planted table
    built from the file: it passes as built, and fails once one attribute differs."""
    entries = json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"][
        "criteria"
    ]
    rows = [
        f"| `{e['key']}` | {e['label']} | {e['scope']} | {e['settled_by']} | "
        + ", ".join(f"`{a}`" for a in e["anchors"])
        + " |"
        for e in entries
    ]
    table = [
        "<!-- vocabulary: criteria -->",
        "| Key | Label | Scope | Settled by | Anchors |",
        "|---|---|---|---|---|",
        *rows,
        "",
    ]
    folder = tmp_path / "references"
    folder.mkdir()
    (folder / "criteria.md").write_text("\n".join(table), encoding="utf-8")
    problems, listed, _read = _parity(folder, _VOCABULARY)
    assert problems == [] and listed["criteria"] == 1, problems
    wrong = "\n".join(table).replace(
        "| `coverage` | Coverage of a baseline condition | coverage | text |",
        "| `coverage` | Coverage of a baseline condition | coverage | role |",
    )
    (folder / "criteria.md").write_text(wrong, encoding="utf-8")
    problems, _listed, _read = _parity(folder, _VOCABULARY)
    assert any("coverage: the row says" in problem for problem in problems), problems


def test_every_vocabulary_has_a_marked_table(tmp_path):
    planted = tmp_path / "references"
    shutil.copytree(_REFERENCES, planted)
    grammar = planted / _FORMAT
    text = grammar.read_text(encoding="utf-8")
    grammar.write_text(
        _plant(text, "<!-- vocabulary: decisions -->\n", ""), encoding="utf-8"
    )
    _problems, listed, _read = _parity(planted, _VOCABULARY)
    assert listed["decisions"] == 0, (
        "the plant: an unmarked table leaves its vocabulary without one"
    )

    _problems, listed, read = _parity(_REFERENCES, _VOCABULARY)
    lacking = sorted(name for name, n in listed.items() if n == 0)
    assert lacking == [], (
        f"read {read} marked tables; {len(lacking)} vocabularies have none: {lacking}"
    )


def test_the_register_vocabularies_equal_requirements_reviews(tmp_path):
    """Two copies of one fact: both registers follow requirements-review's grammar."""
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT)
    theirs = json.loads(
        (root / _SIBLING / "scripts" / "vocabulary.json").read_text(encoding="utf-8")
    )["vocabularies"]
    mine = json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"]
    names = (
        "change_types",
        "touches",
        "source_kinds",
        "tiers",
        "read_statuses",
        "version_markers",
    )
    differ = [
        n for n in names if [e["key"] for e in mine[n]] != [e["key"] for e in theirs[n]]
    ]
    assert differ == [], differ
    planted = dict(mine, tiers=list(reversed(mine["tiers"])))
    assert [e["key"] for e in planted["tiers"]] != [
        e["key"] for e in theirs["tiers"]
    ], "the control"


_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_CODE_SPAN = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def _unfenced(text):
    """The lines of a Markdown text, each fenced line, fences included, blanked."""
    out = []
    fence = None
    for line in text.split("\n"):
        if fence is None:
            match = _FENCE.match(line)
            if match is not None:
                fence = (match.group(1)[0], len(match.group(1)))
                out.append("")
                continue
            out.append(line)
            continue
        body = line.strip()
        if (
            body
            and set(body) == {fence[0]}
            and len(body) >= fence[1]
            and len(line) - len(line.lstrip(" ")) <= 3
        ):
            fence = None
        out.append("")
    return out


def _slug(text):
    """A heading's slug as a code host makes one (checker.md, The link test)."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = _CODE_SPAN.sub(r"\2", text)
    text = re.sub(r"(?<!\w)(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", text)
    text = re.sub(r"(\*{1,3})(?=\S)(.+?)(?<=\S)\1", r"\2", text)
    text = re.sub(r"[^\w\- ]", "", text.lower())
    return text.replace(" ", "-")


def _slugs(path):
    seen = {}
    slugs = set()
    for line in _unfenced(path.read_text(encoding="utf-8")):
        match = _ATX.match(line)
        if match is None:
            continue
        base = _slug(match.group(2))
        count = seen.get(base, 0)
        slugs.add(base if count == 0 else f"{base}-{count}")
        seen[base] = count + 1
    return slugs


def _markdown_files(skill):
    files = [skill / "SKILL.md"] if (skill / "SKILL.md").is_file() else []
    return files + sorted((skill / "references").glob("*.md"))


def _links(skill):
    """Every relative link outside fences and code spans, and the plain count of .md#
    in the same text: (file, line number, target) and the count."""
    found = []
    plain = 0
    for path in _markdown_files(skill):
        for number, line in enumerate(
            _unfenced(path.read_text(encoding="utf-8")), start=1
        ):
            text = _CODE_SPAN.sub("", line)
            plain += text.count(".md#")
            for match in _LINK.finditer(text):
                target = match.group(2)
                if not _SCHEME.match(target):
                    found.append((path, number, target))
    return found, plain


def _resolve(skill, link, root):
    """Why a link does not resolve as installed, None when it does, or the string
    'unavailable' for a target in a sibling skill when no layout holds the siblings."""
    path, number, target = link
    where = f"{path.relative_to(skill).as_posix()}:{number}: {target}"
    file_part, _hash, fragment = target.partition("#")
    if file_part:
        local = os.path.normpath(os.path.join(str(path.parent), file_part))
        inside = os.path.relpath(local, str(skill))
        if inside.split(os.sep)[0] == "..":
            if root is None:
                return "unavailable"
            local = os.path.normpath(
                os.path.join(str(root), os.path.relpath(local, str(skill.parent)))
            )
        holder = Path(local)
    else:
        holder = path
    if not holder.exists():
        return f"{where}: the file does not exist"
    if fragment and holder.suffix == ".md" and fragment not in _slugs(holder):
        return f"{where}: no heading in {holder.name} has the slug {fragment!r}"
    return None


def _link_problems(skill, root):
    links, _plain = _links(skill)
    results = [(link, _resolve(skill, link, root)) for link in links]
    problems = [why for _link, why in results if why not in (None, "unavailable")]
    resolved = [link for link, why in results if why is None]
    return problems, resolved


def _planted_skill(tmp_path):
    copy = tmp_path / "test-case-review"
    (copy / "references").mkdir(parents=True)
    (copy / "scripts").mkdir()
    for path in _markdown_files(_SKILL):
        shutil.copy(path, copy / path.relative_to(_SKILL))
    shutil.copy(_VOCABULARY, copy / "scripts" / "vocabulary.json")
    return copy


def test_the_link_test_fires_at_a_wrong_fragment_and_a_missing_file(tmp_path):
    copy = _planted_skill(tmp_path)
    contract = copy / "references" / _CONTRACT
    text = contract.read_text(encoding="utf-8")
    plants = "\n[planted fragment](report-format.md#no-such-heading)\n[planted file](no-such-file.md#anchors)\n"
    contract.write_text(text + plants, encoding="utf-8")
    problems, _resolved = _link_problems(copy, None)
    assert any("report-format.md#no-such-heading: no heading" in p for p in problems), (
        problems
    )
    assert any(
        "no-such-file.md#anchors: the file does not exist" in p for p in problems
    ), problems
    assert _slug("## 1. What makes a finding".lstrip("# ")) == "1-what-makes-a-finding"
    assert (
        _slug("The `id_prefixes` [table](x.md) _here_") == "the-id_prefixes-table-here"
    )


def test_every_md_fragment_link_is_seen_by_the_link_parser():
    """The scan surface: the links parsed equal a plain count of .md#, and are some."""
    links, plain = _links(_SKILL)
    fragments = [link for link in links if ".md#" in link[2]]
    assert len(fragments) == plain > 0, (len(fragments), plain)


def _code_spans(skill):
    """(file, line number, text) of every inline code span outside a fence."""
    found = []
    for path in _markdown_files(skill):
        for number, line in enumerate(
            _unfenced(path.read_text(encoding="utf-8")), start=1
        ):
            found.extend((path, number, m.group(2)) for m in _CODE_SPAN.finditer(line))
    return found


def test_no_code_span_holds_the_shape_of_a_link(tmp_path):
    """The kit's isolation test strips fences but not code spans, so it reads
    `[text](target)` in a span as a link and fails on its target. Fired first at a planted
    span; then the skill's spans are read, and the number read is the scan surface."""
    copy = _planted_skill(tmp_path)
    contract = copy / "references" / _CONTRACT
    before = [text for _p, _n, text in _code_spans(copy) if "](" in text]
    planted = "\nA planted span: `[text](<path>.md#<fragment>)`.\n"
    contract.write_text(
        contract.read_text(encoding="utf-8") + planted, encoding="utf-8"
    )
    after = [text for _p, _n, text in _code_spans(copy) if "](" in text]
    assert after == [*before, "[text](<path>.md#<fragment>)"], (before, after)
    spans = _code_spans(_SKILL)
    assert len(spans) > 100, f"only {len(spans)} code spans were read"
    found = [f"{p.name}:{n}: {text}" for p, n, text in spans if "](" in text]
    assert found == [], f"{len(spans)} code spans read: {found}"


def test_every_link_within_the_skill_resolves():
    links, _plain = _links(_SKILL)
    problems = [
        why
        for link in links
        if (why := _resolve(_SKILL, link, None)) not in (None, "unavailable")
    ]
    inside = [link for link in links if _resolve(_SKILL, link, None) != "unavailable"]
    assert inside, "no link within the skill was read"
    assert problems == [], f"{len(inside)} links within the skill read: {problems}"


def test_every_link_resolves_as_installed():
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT + ", nor a link into a sibling skill resolved")
    problems, resolved = _link_problems(_SKILL, root)
    _links_found, plain = _links(_SKILL)
    fragments = [link for link in resolved if ".md#" in link[2]]
    assert problems == [], problems
    assert len(fragments) == plain > 0, (len(fragments), plain)
