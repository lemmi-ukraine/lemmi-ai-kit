"""Tests for check_release_readiness.py, the release-readiness report checker.

Every test writes real files under tmp_path and drives the script's main() or one of its
functions, with the script loaded by path. Nothing is mocked and nothing in the code under
test is replaced; the tests that need a working directory set it, an input the checker
reads. The reference tests read the complete example, its Recheck and the fill-in template
from references/report-format.md, and the printed lines and the export from
references/checker.md, so the contract's own examples stay in step with the checker. Each
structure rule, gate check and cannot-measure condition is fired at a planted copy of the
example, an invocation or a vocabulary file (C10 at the export builder itself, which no
input reaches), and a guard keeps one plant per id. The parity tests compare the marked
vocabulary tables in references/ with vocabulary.json in both directions and two copied
vocabularies with the sibling skills' files, a seam test runs requirements-review's --hash,
whose marker the Sources table records, and the link test resolves every link of the
skill's Markdown as installed; each fires at a plant first. Two tests run in a child
process that simulates Windows' text layer, replacing one library function there and
nothing in a checker.

Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_check_release_readiness.py"
"""

import importlib.util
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
_TEST_CASE_REVIEW = "test-case-review"
_REQUIREMENTS_REVIEW = "requirements-review"


def _load(name):
    """Import the script BY PATH; it is registered so its dataclasses resolve."""
    spec = importlib.util.spec_from_file_location(
        f"{name}_under_test", _SCRIPTS / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


checker = _load("check_release_readiness")


def _skills_root():
    """The folder that holds the sibling skills: the installed layout first, where this
    skill sits beside them, else plugins/core/skills/ of a repository this test runs
    inside; None when neither exists, as in a build folder outside the repository."""
    if (_SKILL.parent / _TEST_CASE_REVIEW).is_dir():
        return _SKILL.parent
    for ancestor in _SKILL.parents:
        candidate = ancestor / "plugins" / "core" / "skills"
        if (candidate / _TEST_CASE_REVIEW).is_dir():
            return candidate
    return None


_NO_LAYOUT = (
    "the sibling skills are not installed beside this skill and no repository holds it, "
    "so a fact copied from a sibling skill cannot be compared here"
)

_FORMAT = "report-format.md"
_CONTRACT = "checker.md"


def _reference_blocks(name):
    text = (_REFERENCES / name).read_text(encoding="utf-8")
    return re.findall(r"^```(\w*)\n(.*?)^```$", text, flags=re.M | re.S)


def _reference(name, info, start):
    found = [
        b for kind, b in _reference_blocks(name) if kind == info and b.startswith(start)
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
    """A plant: a function of the text, or a string replaced once."""
    return old(text) if callable(old) else _plant(text, old, new)


def _example():
    return _reference(_FORMAT, "markdown", "# Release readiness")


def _with_recheck(text=None):
    """The example, or a planted copy, with report-format.md's Recheck before Decision."""
    recheck = _reference(_FORMAT, "markdown", "## Recheck")
    return _plant(text or _example(), "## Decision\n", recheck + "\n## Decision\n")


def _decide(text, decisions):
    """Write each entry's decision; ids not in the mapping stay undecided."""
    chunks = re.split(r"(?m)^(?=### FU-\d|## )", text)
    out = [chunks[0]]
    for chunk in chunks[1:]:
        entry_id = chunk.split(" ", 2)[1]
        if chunk.startswith("### ") and entry_id in decisions:
            line = f"- **Decision:** {decisions[entry_id]}\n"
            chunk = _plant(chunk, "- **Decision:**\n", line)
        out.append(chunk)
    return "".join(out)


_DECISIONS = {f"FU-{n}": "approve" for n in range(1, 7)} | {"FU-2": "decline"}


def _gate_example(text=None, decisions=None):
    """The example with the Recheck, FU-2 declined and every other entry approved."""
    return _decide(_with_recheck(text), _DECISIONS if decisions is None else decisions)


_CRITERIA_DECLARED = "- **Criteria declared:** 8"


def _declared(text, count):
    return re.sub(
        r"(?m)^- \*\*Follow-ups declared:\*\* \d+$",
        f"- **Follow-ups declared:** {count}",
        text,
    )


def _without_entry(text, entry_id):
    chunks = re.split(r"(?m)^(?=### FU-\d|## )", text)
    kept = [chunk for chunk in chunks if not chunk.startswith(f"### {entry_id} ")]
    assert len(kept) == len(chunks) - 1
    return "".join(kept)


def _without_line(text, start):
    lines = text.split("\n")
    kept = [line for line in lines if not line.startswith(start)]
    assert len(kept) == len(lines) - 1, start
    return "\n".join(kept)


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


def _problems(out):
    return [line for line in out.split("\n") if line.startswith("problem: ")]


def _outcome(out):
    return next(line for line in out.split("\n") if line.startswith("outcome"))


def _line_of(text, fragment):
    """The 1-based number of the only line holding the fragment."""
    numbers = [
        n for n, line in enumerate(text.split("\n"), start=1) if fragment in line
    ]
    assert len(numbers) == 1, numbers
    return numbers[0]


def test_the_example_prints_the_structure_lines_checker_md_shows(tmp_path, capsys):
    code, out = _check(capsys, _write(tmp_path, _example()))
    assert code == 0, out
    assert out == _reference(_CONTRACT, "text", "mode: structure")


# Where the example's report and export file sit, from the project root.
_EXAMPLE_REPORT = ".specs/lending-releases/reviews/release-readiness-2026-12-04.md"
_EXAMPLE_EXPORT = (
    ".specs/lending-releases/reviews/release-readiness-2026-12-04-export.json"
)


def _gate_lines():
    """The structure lines with the gate block's lines in place: "the same lines but these",
    declined: after follow-up:, and export: last."""
    gate = _reference(_CONTRACT, "text", "mode: gate").rstrip("\n").split("\n")
    replaced = {line.split(":", 1)[0]: line for line in gate}
    lines = []
    for line in (
        _reference(_CONTRACT, "text", "mode: structure").rstrip("\n").split("\n")
    ):
        label = line.split(":", 1)[0]
        label = "outcome" if label == "outcome (provisional)" else label
        lines.append(replaced.get(label, line))
        if label == "follow-up":
            lines.append(replaced["declined"])
    assert lines.count(replaced["mode"]) == 1 and replaced["outcome"] in lines
    return "\n".join([*lines, replaced["export"]]) + "\n"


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
    assert out == _gate_lines()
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
# simulating fails there instead of letting the test pass blind. Nothing in a checker is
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
    script = str(_SCRIPTS / "check_release_readiness.py")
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


def test_an_undecided_entry_fails_the_gate_and_is_named(tmp_path, capsys):
    decisions = {k: v for k, v in _DECISIONS.items() if k != "FU-6"}
    text = _gate_example(decisions=decisions)
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 1, out
    assert "problems: 1" in out and "Follow-up: undecided: FU-6" in out, out
    assert "outcome: none (the gate did not pass)" in out.split("\n")
    assert out.rstrip().endswith("export: not written") and not export_path.exists()
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, "structure mode allows empty decisions"


_EC2_ROW = "| by QA lead | not-met | | WV-2 |"
_WV2_ROW = (
    "| WV-2 | EC-2 | B-311 | accepted, QA | | QA | | unknown | no | 2026-12-03 | |"
)
_WV2_DONE = (
    "| WV-2 | EC-2 | B-311 | accepted, QA | the due-date case passes on B-311 | QA lead | "
    "ticket:REL-412, comment of 2026-12-04 | unknown | no | 2026-12-03 | this-candidate |"
)
_WV3_ROW = (
    "| WV-3 | EC-2; CH-3 | B-311 | accepted for the renewal screen only | the due-date case "
    "passes on B-311 | QA lead | ticket:REL-412, comment of 2026-12-04 | no | no | "
    "2026-12-03 | this-candidate |"
)
_S7_COUNT = re.compile(
    r"(\| S-7 \| query:release-waivers \| waivers \| none \| full \| )(\d+) of \d+"
)


def _with_waivers(text, *rows):
    """Waivers rows added after the last one, and S-7, the waiver store's pull, raised by
    as many, as the store would have returned them: C12 holds the two to one count."""

    def raised(match):
        count = int(match.group(2)) + len(rows)
        return f"{match.group(1)}{count} of {count}"

    text, found = _S7_COUNT.subn(raised, text)
    assert found == 1, found
    return _plant(
        text, "\n\n## Safety net\n", "\n" + "\n".join(rows) + "\n\n## Safety net\n"
    )


_S1_ROW = (
    "| S-1 | page:https://wiki.example/quality/release-standard | standard | rev:7 | "
    "full | | | risk level high, as S-3 states it; requires each waiver record to "
    "name its expiry |"
)
_S1_FAILED = (
    "| S-1 | page:https://wiki.example/quality/release-standard | standard | none | "
    "could-not-read | | | the page returned an error |"
)
_STANDARD_ENTRY = """### FU-7 | before-release | blocker | Read the release standard again
- **Subject:** standard
- **Gap:** The standard page could not be read.
- **Action:** Read the page again.
- **Closes when:** S-1 is read in full.
- **Owner:** QA lead
- **Destination:** new-item
- **Decision:**

## Corrections"""
_WAIVED_OUTCOME = "no-go (EC-2, EC-5, EC-6 decide; unknown: EC-3)"
_EXAMPLE_OUTCOME = "outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)"
_EC6_ROW = "| by engineering lead; separate | not-met | | | net |"
_WV3_EC6_ROW = (
    "| WV-3 | EC-6; AR-1 | B-311 | accepted for the lending API only | the flag's off "
    "configuration runs on B-311 | engineering lead | ticket:REL-412, comment of "
    "2026-12-04 | no | no | 2026-12-03 | this-candidate |"
)
_EC4_ROW = "| not-waivable | met | | | S-6 | |"
_EC4_UNKNOWN = (
    "| not-waivable | unknown | control-not-returned | | S-6 | the saved query did not "
    "return the known defect |"
)
_EC3_ROW = (
    "| unknown | parameter-undefined | | | the profile names no critical-interface "
    "inventory |"
)
_AR5_ROW = "| AR-5 | Place a hold, step 3 | step | reached | no |"


def _with_suggested_ar6(text, declared):
    """An AR-6 row added: suggested, its Declared as given."""
    row = (
        f"| AR-6 | reminders screen | service | suggested | {declared} | | | CH-1 | | the "
        "history pairs it with the lending API |"
    )
    return _plant(text, "\n\n## Ranges\n", "\n" + row + "\n\n## Ranges\n")


# The example's S-6, the defects pull whose known-item control returned.
_S6_COUNTED = "| full | 131 of 131 | returned |"


def _scoped_waiver_without_gap_rows(text):
    """EC-6 cites AR-1 alone, which is exercised, and names WV-3, scoped to AR-1. With net
    cited too, the row would rest on what no scope names, a case of its own.
    A passing row alone shows no failure either, so R21 refuses the row."""
    text = _with_waivers(text, _WV3_EC6_ROW)
    return _plant(
        text,
        _EC6_ROW,
        "| by engineering lead; separate | not-met | | WV-3 | AR-1 |",
    )


def _reached_declared_and_suggested(text):
    """AR-5, a reached row, declared yes; AR-6 added as a suggested row declared no."""
    text = _plant(
        text, _AR5_ROW, "| AR-5 | Place a hold, step 3 | step | reached | yes |"
    )
    return _with_suggested_ar6(text, "no")


def _reached_declaration_unknown(text):
    """The summary read in part, so a Declared may be unknown; AR-5's is."""
    text = _plant(text, "| summary | rev:3 | full |", "| summary | rev:3 | partial |")
    return _plant(
        text, _AR5_ROW, "| AR-5 | Place a hold, step 3 | step | reached | unknown |"
    )


def _control_not_returned(text):
    text = _plant(
        text, "| full | 131 of 131 | returned |", "| full | 131 of 131 | not-returned |"
    )
    return _plant(text, _EC4_ROW, _EC4_UNKNOWN)


def _template_entry(text):
    """The fill-in template's FU-7, taken out of its comment, before Corrections."""
    template = re.search(r"(?ms)^### FU-7 \|.*?^- \*\*Decision:\*\*\n", text).group(0)
    return _declared(
        _plant(text, "## Corrections\n", template + "\n## Corrections\n"), 7
    )


def _signals_moved(text):
    text = _plant(text, "- recurring-waiver: raised,", "- recurring-waiver: clear,")
    return _plant(
        text,
        "- skip-share: not-evaluated, the profile sets no threshold",
        "- skip-share: raised, RUN-2 skips 9% of its cases and shows no failure; the "
        "profile sets 5%, uncalibrated",
    )


# (name, change, exit code, outcome line or None, exact problem count or None, fragments)
_KNOWN_ANSWERS = [
    (
        "FU-3-deleted",
        lambda t: _declared(_without_entry(t, "FU-3"), 5),
        1,
        None,
        1,
        [
            "Follow-up: EC-3 decides the outcome and is in the Subject of no before-release entry"
        ],
    ),
    (
        "EC-2-met",
        lambda t: _plant(t, _EC2_ROW, "| by QA lead | met | | |"),
        1,
        None,
        3,
        [
            "EC-2: met needs admissible evidence: CH-2: partial; CH-3: partial; CH-4: not-verified; CH-5: unknown",
            "FU-1: a before-release entry's Subject holds 0 deciding subjects",
            "Outcome: the Outcome is not the derived outcome: no-go (EC-6 decides; unknown: EC-3; waived: EC-5 by WV-1)",
        ],
    ),
    (
        "EC-6-met",
        lambda t: _plant(
            t,
            "| by engineering lead; separate | not-met |",
            "| by engineering lead; separate | met |",
        ),
        1,
        None,
        3,
        [
            "EC-6: met needs admissible evidence: net: flag not-met",
            "FU-2: a before-release entry's Subject",
            "Outcome: the Outcome is not",
        ],
    ),
    (
        "RUN-3-full",
        lambda t: _plant(
            t,
            "| B-311 | recorded | staging | short | 180 of 240 |",
            "| B-311 | recorded | staging | full | 180 of 240 |",
        ),
        1,
        None,
        None,
        [
            "RUN-3: read full, and the count 180 of 240 is not every record declared",
            "CH-5: the Reason pull-short cites no row it rests on",
        ],
    ),
    (
        "S-6-control-not-run",
        lambda t: _plant(
            t, "| full | 131 of 131 | returned |", "| full | 131 of 131 | not-run |"
        ),
        1,
        None,
        1,
        ["EC-4: met needs admissible evidence: S-6: control not-run"],
    ),
    (
        "WV-2-completed",
        lambda t: _plant(t, _WV2_ROW, _WV2_DONE),
        1,
        "outcome (provisional): no-go (EC-6 decides; unknown: EC-3; waived: EC-2 by WV-2, EC-5 by WV-1)",
        3,
        [
            "Outcome: the Outcome is not",
            "FU-1: a before-release entry's Subject holds 0",
            "WV-2: waives EC-2 and is in the Subject of no after-release entry",
        ],
    ),
    (
        "WV-1-approver-QA",
        lambda t: _plant(
            t,
            "| the case passes in the post-deploy check | QA lead |",
            "| the case passes in the post-deploy check | QA |",
        ),
        1,
        f"outcome (provisional): {_WAIVED_OUTCOME}",
        2,
        [
            "waiver not valid: WV-1 (EC-5): wrong-approver (QA lead)\n",
            "Outcome: the Outcome is not",
            "Follow-up: EC-5 decides the outcome and is in the Subject of no before-release entry",
        ],
    ),
    (
        "WV-1-expired",
        lambda t: _plant(
            t,
            "| no | no | 2026-12-03 | this-candidate |",
            "| no | no | 2026-12-03 | 2026-12-01 |",
        ),
        1,
        f"outcome (provisional): {_WAIVED_OUTCOME}",
        2,
        [
            "waiver not valid: WV-1 (EC-5): expired (2026-12-01)\n",
            "Outcome: the Outcome is not",
            "Follow-up: EC-5 decides the outcome",
        ],
    ),
    (
        "WV-3-scoped",
        lambda t: _plant(
            _with_waivers(t, _WV3_ROW),
            _EC2_ROW,
            "| by QA lead | not-met | | WV-2, WV-3 |",
        ),
        0,
        "outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)",
        0,
        ["not waived: EC-2: CH-2, CH-4, CH-5 in the scope of no valid waiver\n"],
    ),
    (
        "signals-moved",
        _signals_moved,
        0,
        "outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)",
        0,
        [
            "signals (report-only, never move the outcome): raised 1 (skip-share), clear 4, not evaluated 0\n"
        ],
    ),
    (
        "S-1-not-read",
        lambda t: _plant(t, _S1_ROW, _S1_FAILED),
        1,
        "outcome (provisional): not-assessed (standard not read in full: S-1; not met: EC-2, EC-6; unknown: EC-3; waived: EC-5 by WV-1)",
        None,
        [
            "standard: S-1 not read in full (could-not-read): the outcome is not-assessed until it is read\n",
            "Outcome: the Outcome is not",
            "Decision: Standard version 'rev:7' is not the Version read",
            "Follow-up: standard decides the outcome and is in the Subject of no before-release entry",
        ],
    ),
    (
        "S-1-not-read-with-its-entry",
        lambda t: _declared(
            _plant(_plant(t, _S1_ROW, _S1_FAILED), "## Corrections", _STANDARD_ENTRY), 7
        ),
        1,
        None,
        None,
        [
            "Outcome: the Outcome is not",
            "Decision: Standard version 'rev:7' is not the Version read",
        ],
    ),
    (
        "range-unknown",
        lambda t: _plant(
            t,
            "| lending-api | r118 | r152 | r140 | 6 |",
            "| lending-api | unknown | r152 | r140 | unknown |",
        ),
        1,
        "outcome (provisional): not-assessed (membership not established: lending-api; not met: EC-2, EC-6; unknown: EC-3; waived: EC-5 by WV-1)",
        None,
        [
            "Outcome: the Outcome is not",
            "EC-7: not-fired needs admissible evidence: range: lending-api Base unknown",
            "Follow-up: membership decides the outcome",
        ],
    ),
    (
        "template-entry",
        _template_entry,
        0,
        None,
        0,
        [
            "follow-up: before-release 3, after-release 3, later 1; undecided 7, approved 0, declined 0\n"
        ],
    ),
    (
        "scoped-waiver-without-gap-rows",
        _scoped_waiver_without_gap_rows,
        1,
        _EXAMPLE_OUTCOME,
        1,
        [
            "not waived: EC-6: no gap row for its scoped waivers to cover\n",
            "EC-6: not-met needs a citation on the candidate: AR-1: exercised",
        ],
    ),
    (
        "impact-reached-and-suggested",
        _reached_declared_and_suggested,
        0,
        _EXAMPLE_OUTCOME,
        0,
        [
            "areas: touched 3 (exercised 1, not exercised 1, unknown 1); reached 1 (exercised 1, not exercised 0, unknown 0); suggested 1; declared, not found 1\n",
            "impact: declared and touched 1 (AR-1); touched, not declared 2 (AR-3, AR-4); declared, reached 1 (AR-5); declared, not found 1 (AR-2); declaration unknown 0\n",
        ],
    ),
    (
        "suggested-declared-yes",
        lambda t: _with_suggested_ar6(t, "yes"),
        1,
        _EXAMPLE_OUTCOME,
        1,
        [
            "AR-6: a suggested row is declared yes: a declared area that no change touches or reaches is a not-found row"
        ],
    ),
    (
        "profile-none-beside-a-profile-row",
        lambda t: _plant(t, "- **Profile:** S-2", "- **Profile:** none"),
        1,
        _EXAMPLE_OUTCOME,
        1,
        ["Release: Profile is none, while S-2 is a Sources row whose Use is profile"],
    ),
    (
        "impact-declaration-unknown",
        _reached_declaration_unknown,
        1,
        _EXAMPLE_OUTCOME,
        1,
        [
            "impact: declared and touched 1 (AR-1); touched, not declared 2 (AR-3, AR-4); declared, reached 0; declared, not found 1 (AR-2); declaration unknown 1 (AR-5)\n",
            "EC-8: not-fired needs admissible evidence: S-3: read partial",
        ],
    ),
    (
        "final-only-runs-in-one-item",
        lambda t: _plant(
            t,
            "| none | all, flaky 0 | B-305 was built",
            "| none | final-only | B-305 was built",
        ),
        0,
        _EXAMPLE_OUTCOME,
        0,
        [
            (
                "not checked: RUN-3 (run-5520): short, 180 of 240\n"
                "not checked: RUN-3 (run-5520), RUN-4 (run-5490): attempts not visible\n"
            )
        ],
    ),
    (
        "control-not-returned",
        _control_not_returned,
        1,
        "outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3, EC-4; waived: EC-5 by WV-1)",
        2,
        [
            "unknown: control-not-returned 1 (EC-4): fix the query, or name an item it must return\n",
            "Outcome: the Outcome is not",
            "Follow-up: EC-4 decides the outcome",
        ],
    ),
    (
        "control-not-returned-citing-a-returned-control",
        lambda t: _plant(t, _EC4_ROW, _EC4_UNKNOWN),
        1,
        None,
        3,
        [
            "EC-4: the Reason control-not-returned cites no row it rests on: an S- row of a pull read full whose Control is other than returned"
        ],
    ),
    (
        "control-returned-with-no-record",
        lambda t: _plant(t, _S6_COUNTED, "| full | 0 of 0 | returned |"),
        1,
        _EXAMPLE_OUTCOME,
        1,
        [
            "S-6: Control returned with no record received: returned means the known item is among the records received"
        ],
    ),
    (
        "control-not-run-with-no-record",
        lambda t: _plant(t, _S6_COUNTED, "| full | 0 of 0 | not-run |"),
        1,
        None,
        1,
        ["EC-4: met needs admissible evidence: S-6: control not-run"],
    ),
    (
        "tier-not-run",
        lambda t: _plant(
            t,
            _EC3_ROW,
            "| unknown | tier-not-run | | | the standard reads the nightly tier, which has no run on B-311 |",
        ),
        0,
        _EXAMPLE_OUTCOME,
        0,
        ["unknown: tier-not-run 1 (EC-3): run the tier on the candidate\n"],
    ),
    (
        "tier-not-run-without-notes",
        lambda t: _plant(t, _EC3_ROW, "| unknown | tier-not-run | | | |"),
        1,
        None,
        1,
        ["EC-3: Notes is empty: it names the tier that has not run"],
    ),
]


@pytest.mark.parametrize(
    ("change", "code", "outcome", "count", "fragments"),
    [case[1:] for case in _KNOWN_ANSWERS],
    ids=[case[0] for case in _KNOWN_ANSWERS],
)
def test_the_contracts_planted_reports_give_their_known_answers(
    tmp_path, capsys, change, code, outcome, count, fragments
):
    exit_code, out = _check(capsys, _write(tmp_path, change(_example())))
    assert exit_code == code, out
    if outcome is not None:
        assert _outcome(out) == outcome, out
    if count is not None:
        assert len(_problems(out)) == count, out
    for fragment in fragments:
        assert fragment in out, out


def test_the_standard_problem_goes_once_its_entry_is_added(tmp_path, capsys):
    """S-1 not read: three problems; with a before-release entry for standard, two."""
    failed = _plant(_example(), _S1_ROW, _S1_FAILED)
    code, out = _check(capsys, _write(tmp_path, failed))
    assert code == 1 and len(_problems(out)) == 3, out
    with_entry = _declared(_plant(failed, "## Corrections", _STANDARD_ENTRY), 7)
    code, out = _check(capsys, _write(tmp_path, with_entry))
    assert code == 1 and len(_problems(out)) == 2, out
    assert "standard decides the outcome" not in out


def test_a_range_without_a_number_leaves_c8_unjudged(tmp_path, capsys):
    text = _plant(
        _example(),
        "| lending-api | r118 | r152 | r140 | 6 |",
        "| lending-api | unknown | r152 | r140 | unknown |",
    )
    text = _without_line(text, "| CH-6 |")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 1 and "cannot measure" not in out, out
    numbered = _without_line(_example(), "| CH-6 |")
    code, out = _check(capsys, _write(tmp_path, numbered))
    assert code == 2 and out.startswith("cannot measure: C8"), (
        "the control: with a number, C8"
    )


def _go_report(signals, safety):
    """The contract's report with one change, one area, one criterion and nothing waived."""
    lines = [
        "# Release readiness: B-1",
        "",
        "## Release",
        "",
        "- **Candidate:** B-1",
        "- **Release:** 1.0.0",
        "- **Slug:** demo-releases",
        "- **Date:** 2026-12-04",
        "- **Standard:** S-1",
        "- **Pinned:** none",
        "- **Revisit:** none",
        "- **Changed since cut-off:** none",
        "- **Profile:** none",
        "- **Journeys:** none-registered",
        "- **Follow-ups declared:** 0",
        "",
        "## Outcome",
        "",
        "- **Outcome:**",
        "",
        "## Criteria",
        "",
        "| Id | Kind | Criterion | Waiver rule | State | Reason | Waiver | Evidence | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        "| EC-1 | criterion | Gate 1: the regression ran in full on the candidate | not-waivable | met | | | RUN-1 | |",
        "",
        "## Changes",
        "",
        "| Id | Change | Item | Link | Late | Verdict | Missing | Reason | Evidence | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        "| CH-1 | app@r2 | APP-1 | matched | before-cut-off | verified | | | RUN-1 | |",
        "",
        "## Areas",
        "",
        "| Id | Area | Kind | Tier | Declared | Verdict | Reason | Changes | Evidence | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        "| AR-1 | the app | service | touched | yes | exercised | | CH-1 | RUN-1 | |",
        "",
        "## Ranges",
        "",
        "| Repository | Base | Head | Cut-off | Changes |",
        "| --- | --- | --- | --- | --- |",
        "| app | r1 | r2 | r2 | 1 |",
        "",
        "## Items",
        "",
        "| Item | Notes |",
        "| --- | --- |",
        "| APP-1 | |",
        "",
        "## Runs",
        "",
        "| Id | Run | Tier | Build | Binding | Environment | Read | Count | Results | Skips | Attempts | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        "| RUN-1 | run-1 | regression | B-1 | recorded | staging | full | 10 of 10 | passed 10, failed 0, "
        "errored 0, skipped 0, cancelled 0, not-run 0, unknown 0 | none | all, flaky 0 | |",
        "",
        "## Sources",
        "",
        "| Id | Reference | Use | Version read | Read | Count | Control | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        "| S-1 | page:https://wiki.example/standard | standard | rev:1 | full | | | |",
        "| S-2 | query:release-items | items | none | full | 1 of 1 | returned | |",
        "",
        "## Source notes",
        "",
        "- none",
        "",
        "## Waivers",
        "",
        "- none",
        "",
        "## Safety net",
        "",
        *[f"- {element}: met, recorded for the release" for element in safety],
        "",
        "## Signals",
        "",
        *[f"- {signal}: clear" for signal in signals],
        "",
        "## Not checked",
        "",
        "- none",
        "",
        "## Follow-up",
        "",
        "## Corrections",
        "",
        "- none",
        "",
        "## Decision",
        "",
        "- **Decision:**",
        "- **Role:** release owner",
        "- **Record:**",
        "- **Date:**",
        "- **Candidate:** B-1",
        "- **Standard version:** rev:1",
        "- **Conditions:**",
        "",
    ]
    return "\n".join(lines)


_GO_RECHECK = """## Recheck

- **Checked:** 2026-12-04 10:00
- **Candidate:** unchanged
- S-1: unchanged
- S-2: unchanged
- RUN-1: unchanged

## Decision
"""
_GO = "go (every criterion met, no trigger fired)"


def _vocabulary_keys(name):
    return [
        e["key"]
        for e in json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"][
            name
        ]
    ]


def test_the_minimal_report_is_go_with_nothing_to_export(tmp_path, capsys):
    """The signal and safety-net items come from the vocabulary file as it stands."""
    text = _go_report(_vocabulary_keys("signals"), _vocabulary_keys("safety_elements"))
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert f"outcome (provisional): {_GO}" in out.split("\n"), out
    gate = _plant(
        _plant(text, "## Decision\n", _GO_RECHECK),
        "- **Outcome:**",
        f"- **Outcome:** {_GO}",
    )
    code, out, export_path = _gate(capsys, tmp_path, gate)
    assert code == 0, out
    assert out.rstrip().endswith("export: nothing to export"), out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert export["nothing_to_export"] is True
    assert [(b["bucket"], b["total"], b["groups"]) for b in export["follow_up"]] == [
        (key, 0, []) for key in _vocabulary_keys("buckets")
    ]


def _minimal():
    return _go_report(_vocabulary_keys("signals"), _vocabulary_keys("safety_elements"))


_GO_RUN_NOTES = "| all, flaky 0 | |"
_GO_RUN_BINDING = "| B-1 | recorded | staging |"


def test_a_run_whose_record_contradicts_its_build_is_bound_none(tmp_path, capsys):
    """Binding none with the Candidate as its Build, the contradiction in Notes;
    the run is then another build's run, and not-on-candidate may cite it."""
    text = _plant(_minimal(), _GO_RUN_BINDING, "| B-1 | none | staging |")
    contradicted = _plant(
        text,
        _GO_RUN_NOTES,
        "| all, flaky 0 | its results are stamped 2026-12-01, before B-1 was built |",
    )
    contradicted = _plant(
        contradicted,
        "| not-waivable | met | | | RUN-1 | |",
        "| not-waivable | unknown | not-on-candidate | | RUN-1 | RUN-1 predates B-1 |",
    )
    code, out = _check(capsys, _write(tmp_path, contradicted))
    problems = _problems(out)
    assert code == 1 and not [p for p in problems if "Binding" in p], out
    assert not [p for p in problems if "cites no row it rests on" in p], out
    assert "CH-1: verified needs admissible evidence: RUN-1: bound none" in out, out
    assert "AR-1: exercised needs admissible evidence: RUN-1: bound none" in out, out
    assert (
        "Follow-up: EC-1 decides the outcome and is in the Subject of no before-release entry"
        in out
    ), out
    lines = out.split("\n")
    # R21 on CH-1 and on AR-1, R23 on EC-1, and no other problem.
    assert "problems: 3" in lines, out
    assert (
        "runs: 1; bound to the candidate 0; source-only 0; inferred 0; none 1 (RUN-1)"
        in lines
    )
    assert _outcome(out) == "outcome (provisional): not-assessed (EC-1 unknown)", out
    for planted, fragment in (
        (
            text,
            "RUN-1: Notes is empty: Binding none with the Build the Candidate names the contradiction",
        ),
        (
            _plant(_minimal(), _GO_RUN_BINDING, "| B-1 | source-only | staging |"),
            "RUN-1: Binding source-only with the Build the Candidate",
        ),
        (
            _plant(_minimal(), _GO_RUN_BINDING, "| B-2 | recorded | staging |"),
            "RUN-1: Binding is attested or recorded only when the Build is the Candidate",
        ),
    ):
        code, out = _check(capsys, _write(tmp_path, planted))
        assert code == 1 and fragment in out, out


def test_a_pull_with_no_declared_total_may_be_read_full(tmp_path, capsys):
    """RR-m-10: <received> of none read full, its Notes saying how it was shown whole."""
    run_full = _plant(_minimal(), "| full | 10 of 10 |", "| full | 10 of none |")
    items_full = "| full | 1 of none | returned |"
    text = _plant(
        run_full, _GO_RUN_NOTES, "| all, flaky 0 | the export reached its last page |"
    )
    text = _plant(
        text,
        "| full | 1 of 1 | returned | |",
        items_full + " the person confirmed the export whole |",
    )
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert f"outcome (provisional): {_GO}" in out.split("\n"), out
    assert (
        "results on the candidate: 10 of unknown (RUN-1 on B-1; no total from RUN-1): passed 10,"
        in out
    ), out
    assert "items 1 of none (S-2)" in out, out
    without_run_notes = _plant(
        text, "| all, flaky 0 | the export reached its last page |", _GO_RUN_NOTES
    )
    without_items_notes = _plant(
        text, items_full + " the person confirmed the export whole |", items_full + " |"
    )
    for planted, where in ((without_run_notes, "RUN-1"), (without_items_notes, "S-2")):
        code, out = _check(capsys, _write(tmp_path, planted))
        assert code == 1, out
        assert (
            f"{where}: Notes is empty: a full read with no declared total says whether "
            "its pages reached their end or the person confirmed it whole" in out
        ), out


_GO_RUN_RESULTS = (
    "| passed 10, failed 0, errored 0, skipped 0, cancelled 0, not-run 0, unknown 0 "
    "| none | all, flaky 0 | |"
)
_GO_CHANGE = (
    "| CH-1 | app@r2 | APP-1 | matched | before-cut-off | verified | | | RUN-1 | |"
)


def _flaky_rerun(
    failed=1, attempts="final-only", build="B-1", passed=1, cites="RUN-1; RUN-2"
):
    """CH-1 partial with Missing flaky: the loan case failed in RUN-1 and passed in
    RUN-2, the rerun its tool stored as another run."""
    text = _plant(
        _minimal(),
        _GO_RUN_RESULTS,
        f"| passed {10 - failed}, failed {failed}, errored 0, skipped 0, cancelled 0, "
        f"not-run 0, unknown 0 | none | {attempts} | the loan case's rerun is RUN-2 |",
    )
    binding = "recorded" if build == "B-1" else "source-only"
    rerun = (
        f"| RUN-2 | run-2 | regression | {build} | {binding} | staging | full | 1 of 1 | "
        f"passed {passed}, failed {1 - passed}, errored 0, skipped 0, cancelled 0, "
        "not-run 0, unknown 0 | none | all, flaky 0 | the rerun of RUN-1's failed case |"
    )
    text = _plant(text, "\n\n## Sources\n", "\n" + rerun + "\n\n## Sources\n")
    return _plant(
        text,
        _GO_CHANGE,
        f"| CH-1 | app@r2 | APP-1 | matched | before-cut-off | partial | flaky | | {cites} "
        "| the loan case failed in RUN-1 and passed in RUN-2 |",
    )


def test_missing_flaky_reads_a_final_only_run_beside_its_rerun(tmp_path, capsys):
    """A case that failed in a final-only run and passed in a rerun on the same
    build is flaky, so no one rewrites final-only as all to pass R5; a run that shows
    every attempt still counts the case in its own flaky number."""
    for text in (_flaky_rerun(), _flaky_rerun(attempts="all, flaky 1")):
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 0, out
        assert f"outcome (provisional): {_GO}" in out.split("\n"), out
    code, out = _check(capsys, _write(tmp_path, _flaky_rerun()))
    assert "not checked: RUN-1 (run-1): attempts not visible" in out.split("\n"), out
    refused = "CH-1: Missing holds flaky, and no cited RUN- reads all, flaky 1 or more"
    for text in (
        _flaky_rerun(attempts="all, flaky 0"),  # every attempt visible, flaky 0
        _flaky_rerun(failed=0),  # the final-only run holds no failure
        _flaky_rerun(cites="RUN-1"),  # the rerun is not cited
        _flaky_rerun(build="B-2"),  # the rerun ran on another build
        _flaky_rerun(passed=0),  # the rerun passed nothing
    ):
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 1 and len(_problems(out)) == 1 and refused in out, out


# --- Plants for the defects a cold read found: each failed on the checker before its fix ------

_EC1_ROW = "| by product owner + QA lead | met | | | RUN-1 | |"


def _scoped_waiver_over_a_failed_run(text, covers="EC-1; AR-3"):
    """Plant H: RUN-1 holds a failed result, EC-1 is not-met citing RUN-1 and AR-3, and a
    valid WV-3 covers what `covers` names."""
    text = _plant(
        text, "| 64 of 64 | passed 64, failed 0,", "| 64 of 64 | passed 63, failed 1,"
    )
    text = _plant(
        text,
        _EC1_ROW,
        "| by product owner + QA lead | not-met | | WV-3 | RUN-1; AR-3 | the renewal "
        "reminder case failed in RUN-1 on B-311; AR-3 was not exercised |",
    )
    wv3 = (
        f"| WV-3 | {covers} | B-311 | the notices store index is covered by the notices "
        "team's own suite | the notices team runs its suite after release | product "
        "owner + QA lead | ticket:REL-416, comment of 2026-12-03 | no | no | 2026-12-03 "
        "| this-candidate |"
    )
    return _with_waivers(text, wv3)


def _scoped_waiver_over_the_net(text):
    """Plant I: EC-6 cites net and AR-4, and a valid WV-3 is scoped to AR-4 while the
    flag element is not-met."""
    text = _plant(
        text,
        _EC6_ROW,
        "| by engineering lead; separate | not-met | | WV-3 | net; AR-4 |",
    )
    wv3 = (
        "| WV-3 | EC-6; AR-4 | B-311 | the flag configuration is covered by the "
        "post-deploy check | the off configuration runs in the post-deploy check | "
        "engineering lead | ticket:REL-417, comment of 2026-12-03 | no | no | 2026-12-03 "
        "| this-candidate |"
    )
    return _with_waivers(text, wv3)


_WV3_EVERY_GAP = (
    "| WV-3 | EC-2; CH-2; CH-3; CH-4; CH-5 | B-311 | accepted for this release | the four "
    "changes pass in the post-deploy check | QA lead | ticket:REL-412, comment of "
    "2026-12-04 | no | no | 2026-12-03 | this-candidate |"
)


def test_a_scoped_waiver_never_waives_a_failure_it_does_not_name(tmp_path, capsys):
    """A row that cites a run, a source, net or range is waived only by a waiver
    of the whole criterion, since no scope can name what failed there; a scoped waiver
    over CH- and AR- gap rows alone still waives."""
    code, out = _check(
        capsys, _write(tmp_path, _scoped_waiver_over_a_failed_run(_example()))
    )
    assert (
        "not waived: EC-1: cites RUN-1, so only a waiver of the whole criterion waives it"
        in out.split("\n")
    ), out
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-1, EC-2, EC-6 decide; unknown: EC-3; "
        "waived: EC-5 by WV-1)"
    ), out
    code, out = _check(
        capsys, _write(tmp_path, _scoped_waiver_over_the_net(_example()))
    )
    assert code == 0 and "problems: 0" in out.split("\n"), out
    assert (
        "not waived: EC-6: cites net, so only a waiver of the whole criterion waives it"
        in out.split("\n")
    ), out
    assert _outcome(out) == _EXAMPLE_OUTCOME, "the outcome stays: EC-6 still decides"
    whole = _scoped_waiver_over_a_failed_run(_example(), covers="EC-1")
    code, out = _check(capsys, _write(tmp_path, whole))
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3; "
        "waived: EC-1 by WV-3, EC-5 by WV-1)"
    ), "the control: a waiver of the whole criterion waives a row that cites a run"
    scoped = _plant(
        _with_waivers(_example(), _WV3_EVERY_GAP),
        _EC2_ROW,
        "| by QA lead | not-met | | WV-2, WV-3 |",
    )
    code, out = _check(capsys, _write(tmp_path, scoped))
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-6 decides; unknown: EC-3; "
        "waived: EC-2 by WV-3, EC-5 by WV-1)"
    ), "the control: a scoped waiver over every CH- gap row of EC-2 waives it"
    assert "not waived:" not in out, out


_CH6_CONFIRMED = (
    "| lending-api@r149 | LIB-106 | matched | exception-confirmed | verified |"
)
_EC7_ROW = (
    "| not-waivable | not-fired | | | range; CH-6 | CH-6 is late, inside the exception "
    "class, and confirmed |"
)


def test_a_freeze_reads_not_fired_only_while_no_change_is_late(tmp_path, capsys):
    """`range` cannot support not-fired while a change is after the
    cut-off; the trigger written unknown, input-not-provided, passes R21."""
    late = _plant(
        _example(),
        _CH6_CONFIRMED,
        "| lending-api@r149 | LIB-106 | matched | after-cut-off | verified |",
    )
    code, out = _check(capsys, _write(tmp_path, late))
    assert code == 1 and len(_problems(out)) == 1, out
    assert "EC-7: not-fired needs admissible evidence: range: CH-6 after-cut-off" in out
    unknown = _plant(
        late,
        _EC7_ROW,
        "| not-waivable | unknown | input-not-provided | | range; CH-6 | the QA lead's "
        "confirmation that CH-6 is inside the exception class |",
    )
    code, out = _check(capsys, _write(tmp_path, unknown))
    assert "EC-7: not-fired" not in out, "the control: an unknown trigger is not judged"
    assert (
        "unknown: input-not-provided 1 (EC-7): ask for the input, as a file or a paste"
        in out.split("\n")
    ), out
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3, EC-7; "
        "waived: EC-5 by WV-1)"
    ), out


def test_a_failure_cites_a_row_on_the_candidate(tmp_path, capsys):
    """A not-met or fired row whose citations are all runs off the
    candidate is an R21 problem; one run on the candidate among them is not."""
    on_b305 = (
        "| by product owner + QA lead | not-met | | | RUN-4 | a case failed on B-305 |"
    )
    code, out = _check(capsys, _write(tmp_path, _plant(_example(), _EC1_ROW, on_b305)))
    assert code == 1, out
    assert (
        "EC-1: not-met needs a citation on the candidate: RUN-4: bound source-only"
        in out
    ), out
    assert len(_problems(out)) == 3, "R21, and R3 and R23 for EC-1, now deciding"
    fired = _plant(
        _example(),
        "| not-waivable | not-fired | | | S-3 | |",
        "| not-waivable | fired | | | RUN-4 | |",
    )
    code, out = _check(capsys, _write(tmp_path, fired))
    assert (
        "EC-8: fired needs a citation on the candidate: RUN-4: bound source-only" in out
    ), out
    beside = _plant(
        _example(), _EC1_ROW, on_b305.replace("| RUN-4 |", "| RUN-4; RUN-1 |")
    )
    code, out = _check(capsys, _write(tmp_path, beside))
    assert "needs a citation on the candidate" not in out, (
        "the control: RUN-1 is on B-311"
    )


def _met_by_omission(text):
    """Plant B: EC-2, every change verified, met citing only its two verified changes,
    its entry moved to later and the Outcome copied: every row as the grammar asks."""
    text = _plant(
        text,
        "| by QA lead | not-met | | WV-2 | CH-1; CH-2; CH-3; CH-4; CH-5; CH-6 | CH-2 and "
        "CH-3 partial, CH-4 not verified, CH-5 unknown |",
        "| by QA lead | met | | | CH-1; CH-6 | |",
    )
    text = _plant(
        text, "### FU-1 | before-release | blocker |", "### FU-1 | later | minor |"
    )
    text = _plant(
        text,
        "- **Owner:** QA engineer\n- **Destination:** new-item\n- **Decision:**\n\n### FU-2",
        "- **Debt:** write\n- **Owner:** QA engineer\n- **Destination:** new-item\n"
        "- **Decision:**\n\n### FU-2",
    )
    return _plant(
        text,
        "- **Outcome:** no-go (EC-2, EC-6 decide;",
        "- **Outcome:** no-go (EC-6 decides;",
    )


_GAPS = "gaps no criterion cites (report-only, never move the outcome): "


def test_gaps_no_criterion_cites_are_listed_and_never_move_the_outcome(
    tmp_path, capsys
):
    """A gap row no criterion cites gates nothing, because the standard decides
    what gates, so the checker lists it on a report-only line and nowhere else."""
    code, out = _check(capsys, _write(tmp_path, _met_by_omission(_example())))
    assert code == 0, out
    assert _GAPS + "CH-2, CH-3, CH-4, CH-5, AR-3, AR-4" in out.split("\n"), out
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-6 decides; unknown: EC-3; waived: EC-5 by WV-1)"
    ), out
    code, out = _check(capsys, _write(tmp_path, _example()))
    assert _GAPS + "AR-3, AR-4" in out.split("\n"), (
        "the control: EC-2 cites each change"
    )
    code, out = _check(capsys, _write(tmp_path, _minimal()))
    assert _GAPS + "none" in out.split("\n"), out


def _section(text, name, body):
    """The body of '## <name>', up to the next level-2 heading, replaced."""
    pattern = re.compile(rf"(?ms)^(## {re.escape(name)}\n\n).*?(?=^## )")
    assert len(pattern.findall(text)) == 1, name
    return pattern.sub(lambda m: m.group(1) + body + "\n", text)


_HEADER_ONLY = {
    "Changes": "| Id | Change | Item | Link | Late | Verdict | Missing | Reason | Evidence "
    "| Notes |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    "Areas": "| Id | Area | Kind | Tier | Declared | Verdict | Reason | Changes | Evidence "
    "| Notes |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
}
_CRITERIA_BEFORE_A_BASE = (
    "| Id | Kind | Criterion | Waiver rule | State | Reason | Waiver | Evidence | Notes |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
    "| EC-1 | criterion | Gate 1: the critical-journey run ran in full on the candidate, "
    "every result passed | by product owner + QA lead | met | | | RUN-1 | |\n"
    "| EC-2 | criterion | Gate 2: every change in the candidate verified at its risk depth "
    "| by QA lead | unknown | input-not-provided | | | the previous release's revision, so "
    "the changes can be listed |\n"
)
_ENTRIES_BEFORE_A_BASE = """### FU-1 | before-release | blocker | Name the previous release's revision
- **Subject:** membership
- **Gap:** The previous release's tag cannot be found, so the range has no base.
- **Action:** Name the revision the previous release was built from.
- **Closes when:** the Ranges row has a base.
- **Owner:** release owner
- **Destination:** discussion
- **Decision:**

### FU-2 | before-release | blocker | List and verify the changes once the range has a base
- **Subject:** EC-2
- **Gap:** No change can be listed while the range has no base.
- **Action:** List the changes once FU-1 closes, and verify each on B-311.
- **Closes when:** EC-2 has a state from evidence.
- **Owner:** QA lead
- **Destination:** discussion
- **Decision:**
"""
_NOT_ESTABLISHED = [
    f"{label}: not established (range unknown)"
    for label in (
        "changes",
        "late changes",
        "membership",
        "areas",
        "impact",
        "journeys",
    )
]


def _before_a_base(changes="- not obtained", areas="- not obtained", base="unknown"):
    """Plants D1 to D3: the previous release's revision cannot be found, so no change can
    be listed; the criteria, the waivers and the entries rewritten to match."""
    count = "unknown" if base == "unknown" else "0"
    text = _plant(
        _example(),
        "| lending-api | r118 | r152 | r140 | 6 |",
        f"| lending-api | {base} | r152 | r140 | {count} |",
    )
    text = _plant(text, _CRITERIA_DECLARED, "- **Criteria declared:** 2")
    text = _section(text, "Criteria", _CRITERIA_BEFORE_A_BASE)
    text = _section(text, "Changes", changes + "\n")
    text = _section(text, "Areas", areas + "\n")
    # The store returned no waiver, so S-7 received none and could return no known item.
    text = _section(text, "Waivers", "- none\n")
    text = _plant(text, "| full | 2 of 2 | returned |", "| full | 0 of 0 | not-run |")
    text = _section(text, "Follow-up", _ENTRIES_BEFORE_A_BASE)
    text = _plant(
        text, "- **Changed since cut-off:** EC-5", "- **Changed since cut-off:** none"
    )
    return _plant(
        _declared(text, 2),
        "- **Outcome:** no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)",
        "- **Outcome:** not-assessed (membership not established: lending-api; unknown: EC-2)",
    )


def test_a_range_unknown_from_the_start_counts_nothing_it_did_not_list(
    tmp_path, capsys
):
    """While a Base or Head is unknown, Changes and Areas may
    hold - not obtained, and no line counts the range's members, whatever those sections
    hold; with the range known, - not obtained is refused."""
    for changes, areas in (
        ("- not obtained", "- not obtained"),
        (_HEADER_ONLY["Changes"], _HEADER_ONLY["Areas"]),
    ):
        code, out = _check(capsys, _write(tmp_path, _before_a_base(changes, areas)))
        lines = out.split("\n")
        assert code == 0, out
        assert [line for line in lines if line in _NOT_ESTABLISHED] == _NOT_ESTABLISHED
        assert _GAPS + "none" in lines, out
    code, out = _check(capsys, _write(tmp_path, _before_a_base("- none", "- none")))
    assert code == 1, out
    assert "Changes: - none, while a Ranges row's Changes is not 0" in out, out
    assert "changes: not established (range unknown)" in out.split("\n"), out
    known = _before_a_base(base="r118")
    code, out = _check(capsys, _write(tmp_path, known))
    for section in ("Changes", "Areas"):
        assert (
            f"{section}: - not obtained, while every Ranges row's Base and Head are known"
            in out
        ), out
    assert (
        "changes: 0 (lending-api 0 in r118..r152); verified 0, partial 0, not verified 0, "
        "unknown 0, reverted 0" in out.split("\n")
    ), "the control: with the range known, the lines count"


def test_an_export_over_an_unknown_range_holds_no_count_of_its_members(
    tmp_path, capsys
):
    """A count that was not made is null, never 0; the item counts stay."""
    text = _decide(
        _with_recheck(_before_a_base()), {"FU-1": "approve", "FU-2": "approve"}
    )
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    counts = export["counts"]
    assert [counts[k] for k in ("changes", "late", "links", "areas")] == [None] * 4
    assert export["membership"] is None and export["impact"] is None, export
    assert counts["items"] == {
        "received": 6,
        "declared": 6,
        "matched": None,
        "weak-only": None,
        "item-without-change": None,
    }, counts["items"]
    assert export["uncited_gaps"] == [], export["uncited_gaps"]


# --- The adversarial plants: each failed on the checker before its fix ---

_GO_EC1 = (
    "| EC-1 | criterion | Gate 1: the regression ran in full on the candidate | "
    "not-waivable | met | | | RUN-1 | |"
)
_GO_AREA = "| AR-1 | the app | service | touched | yes | exercised | | CH-1 | RUN-1 | |"
_GO_RANGE = "| app | r1 | r2 | r2 | 1 |"
_GO_RUN1_COUNTS = (
    "| 10 of 10 | passed 10, failed 0, errored 0, skipped 0, cancelled 0, not-run 0, "
    "unknown 0 | none |"
)
_WAIVERS_TABLE = (
    "| Id | Covers | Candidate | Reason | Condition | Approver | Record | Same person | "
    "Relies on net | Date | Expiry |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
_AFTER_RELEASE_FU1 = """### FU-1 | after-release | major | Watch the app interface
- **Subject:** WV-1; EC-2
- **Gap:** EC-2 is waived for B-1.
- **Action:** Watch the interface after release.
- **Closes when:** the interface is monitored.
- **Owner:** QA lead
- **Destination:** discussion
- **Decision:**
"""


def _unknown_with_a_waiver(reason, covers):
    """EC-2 unknown for a Reason that needs no citation, citing AR-1, which is
    not exercised, and naming WV-1, valid in every cell; FU-1 its after-release entry."""
    ec2 = (
        "| EC-2 | criterion | Gate 4: each critical interface covered on the candidate "
        f"| by QA lead | unknown | {reason} | WV-1 | AR-1 | the profile names no "
        "critical-interface inventory |"
    )
    text = _plant(_minimal(), _GO_EC1, _GO_EC1 + "\n" + ec2)
    text = _plant(
        text,
        _GO_AREA,
        "| AR-1 | the app | service | touched | yes | not-exercised | | CH-1 | | no case "
        "reached the app's interface |",
    )
    wv1 = (
        f"| WV-1 | {covers} | B-1 | accepted risk on the app interface | monitored after "
        "release | QA lead | ticket:REL-1, comment of 2026-12-03 | no | no | 2026-12-03 | "
        "this-candidate |"
    )
    text = _section(text, "Waivers", _WAIVERS_TABLE + wv1 + "\n")
    text = _section(text, "Follow-up", _AFTER_RELEASE_FU1)
    return _plant(text, "- **Follow-ups declared:** 0", "- **Follow-ups declared:** 1")


def test_an_unknown_that_needs_no_citation_is_waived_only_whole(tmp_path, capsys):
    """No scope can name a missing input, parameter or tier, so a scoped
    waiver leaves such a row unknown; a waiver of the whole criterion waives it."""
    for reason in ("parameter-undefined", "tier-not-run", "input-not-provided"):
        scoped = _unknown_with_a_waiver(reason, "EC-2; AR-1")
        code, out = _check(capsys, _write(tmp_path, scoped))
        assert code == 1 and len(_problems(out)) == 1, out
        assert (
            f"not waived: EC-2: unknown for {reason}, so only a waiver of the whole "
            "criterion waives it" in out.split("\n")
        ), out
        assert _outcome(out) == "outcome (provisional): not-assessed (EC-2 unknown)", (
            out
        )
        assert "Follow-up: EC-2 decides the outcome" in out, out
        whole = _unknown_with_a_waiver(reason, "EC-2")
        code, out = _check(capsys, _write(tmp_path, whole))
        assert code == 0, f"the control: a whole waiver waives it: {out}"
        assert _outcome(out) == (
            "outcome (provisional): go-with-actions (waived: EC-2 by WV-1)"
        ), out


_NOTHING_PASSED = {
    "every result skipped": (
        "| 10 of 10 | passed 0, failed 0, errored 0, skipped 10, cancelled 0, not-run 0, "
        "unknown 0 | placeholder 0, environment 0, known-defect 0, quarantined 0, "
        "out-of-scope 0, no-reason 10 (in area 10) |"
    ),
    "an empty run": (
        "| 0 of 0 | passed 0, failed 0, errored 0, skipped 0, cancelled 0, not-run 0, "
        "unknown 0 | none |"
    ),
    "unmapped statuses": (
        "| 10 of 10 | passed 0, failed 0, errored 0, skipped 0, cancelled 0, not-run 0, "
        "unknown 10 | none |"
    ),
}


def test_a_run_with_no_passed_result_supports_nothing_that_passes(tmp_path, capsys):
    """A cited run that passed nothing never supports met, verified or
    exercised; the control is the same report with RUN-1's ten passes."""
    code, out = _check(capsys, _write(tmp_path, _minimal()))
    assert code == 0, f"the control: ten passes support all three: {out}"
    for name, counts in _NOTHING_PASSED.items():
        text = _plant(_minimal(), _GO_RUN1_COUNTS, counts)
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 1 and len(_problems(out)) == 3, (name, out)
        for where, state in (
            ("EC-1", "met"),
            ("CH-1", "verified"),
            ("AR-1", "exercised"),
        ):
            fragment = (
                f"{where}: {state} needs admissible evidence: RUN-1: no passed result"
            )
            assert fragment in out, (name, out)


_RUN2_PER_CASE = (
    "| RUN-2 | run-2 | regression | B-1 | recorded | staging | full | 1 of 1 | passed 1, "
    "failed 0, errored 0, skipped 0, cancelled 0, not-run 0, unknown 0 | none | all, "
    "flaky 0 | |"
)


def test_a_totals_only_run_supports_a_criterion_and_no_verdict(tmp_path, capsys):
    """Attempts totals-only, a cell the checker reads, is refused behind
    verified and exercised and allowed for a criterion that reads the run as a whole."""
    totals = _plant(_minimal(), "| none | all, flaky 0 | |", "| none | totals-only | |")
    behind = _plant(totals, "| met | | | RUN-1 | |", "| met | | | CH-1; AR-1 | |")
    code, out = _check(capsys, _write(tmp_path, behind))
    assert code == 1 and len(_problems(out)) == 2, out
    for where, state in (("CH-1", "verified"), ("AR-1", "exercised")):
        fragment = (
            f"{where}: {state} needs admissible evidence: RUN-1: attempts totals-only"
        )
        assert fragment in out, out
    assert "not checked: RUN-1 (run-1): attempts not visible" in out.split("\n"), out
    whole = _plant(
        totals, "\n\n## Sources\n", "\n" + _RUN2_PER_CASE + "\n\n## Sources\n"
    )
    whole = _plant(whole, _GO_CHANGE, _GO_CHANGE.replace("| RUN-1 |", "| RUN-2 |"))
    whole = _plant(whole, _GO_AREA, _GO_AREA.replace("| RUN-1 |", "| RUN-2 |"))
    code, out = _check(capsys, _write(tmp_path, whole))
    assert code == 0, f"the control: EC-1 reads RUN-1 as a whole: {out}"
    assert f"outcome (provisional): {_GO}" in out.split("\n"), out


_FREEZE_MET = (
    "| EC-2 | criterion | Freeze: no change entered after the cut-off outside the "
    "exception class | not-waivable | met | | | range | |"
)


def test_range_holds_no_late_change_whichever_row_cites_it(tmp_path, capsys):
    """The freeze written as a criterion met on range is judged as the
    trigger is, so a change after the cut-off refuses it."""
    freeze = _plant(_minimal(), _GO_EC1, _GO_EC1 + "\n" + _FREEZE_MET)
    code, out = _check(capsys, _write(tmp_path, freeze))
    assert code == 0, f"the control: no change is late: {out}"
    late = _plant(freeze, "| matched | before-cut-off |", "| matched | after-cut-off |")
    late = _plant(late, _GO_RANGE, "| app | r1 | r2 | r1 | 1 |")
    code, out = _check(capsys, _write(tmp_path, late))
    assert code == 1 and len(_problems(out)) == 1, out
    assert "EC-2: met needs admissible evidence: range: CH-1 after-cut-off" in out, out


def _late_reverted_pair(late):
    """CH-7 and CH-8 entered after the cut-off and revert each other; AR-1 names both."""
    notes = "the QA lead confirmed the pair inside the exception class (ticket:REL-412)"
    pair = "\n".join(
        f"| CH-{n} | lending-api@r{revision} | none | change-without-item | {late} | reverted "
        f"| | | CH-{other} | {notes} |"
        for n, revision, other in ((7, 150, 8), (8, 151, 7))
    )
    text = _plant(_example(), "\n\n## Areas\n", "\n" + pair + "\n\n## Areas\n")
    text = _plant(
        text,
        "| lending-api | r118 | r152 | r140 | 6 |",
        "| lending-api | r118 | r152 | r140 | 8 |",
    )
    return _plant(
        text, "| CH-1; CH-3; CH-5; CH-6 |", "| CH-1; CH-3; CH-5; CH-6; CH-7; CH-8 |"
    )


def test_a_late_reverted_pair_can_be_confirmed(tmp_path, capsys):
    """`exception-confirmed` takes the Verdict reverted, so the standard's
    exception class decides a late pair; unconfirmed, the pair keeps the freeze open."""
    code, out = _check(capsys, _write(tmp_path, _late_reverted_pair("after-cut-off")))
    assert code == 1 and len(_problems(out)) == 1, out
    assert (
        "EC-7: not-fired needs admissible evidence: range: CH-7 after-cut-off, CH-8 "
        "after-cut-off" in out
    ), out
    code, out = _check(
        capsys, _write(tmp_path, _late_reverted_pair("exception-confirmed"))
    )
    assert code == 0 and "problems: 0" in out.split("\n"), out
    partial = _plant(
        _example(),
        "| exception-confirmed | verified | |",
        "| exception-confirmed | partial | goal |",
    )
    code, out = _check(capsys, _write(tmp_path, partial))
    assert "CH-6: exception-confirmed needs the Verdict verified or reverted" in out, (
        out
    )


def test_a_placeholder_never_completes_a_waiver(tmp_path, capsys):
    """`none`, `-` and `n/a` read as empty in the seven required cells, and the
    Record is a reference or a no-test label's form."""
    for value in ("none", "-", "n/a", "None"):
        text = _plant(
            _example(),
            _WV2_ROW,
            f"| WV-2 | EC-2 | B-311 | accepted, QA | {value} | QA lead | {value} | unknown "
            "| no | 2026-12-03 | this-candidate |",
        )
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 0 and _outcome(out) == _EXAMPLE_OUTCOME, (value, out)
        assert (
            "waiver not valid: WV-2 (EC-2): incomplete (Condition, Record)"
            in out.split("\n")
        ), (value, out)
    unreadable = _plant(
        _example(),
        _WV2_ROW,
        "| WV-2 | EC-2 | B-311 | accepted, QA | the due-date case passes on B-311 | QA lead "
        "| an email from the QA lead | unknown | no | 2026-12-03 | this-candidate |",
    )
    code, out = _check(capsys, _write(tmp_path, unreadable))
    assert code == 1 and len(_problems(out)) == 1, out
    assert (
        "WV-2: Record 'an email from the QA lead' is neither a reference, <kind>:<value>, "
        "nor a no-test label, S-<n>, label on <key>" in out
    ), out
    assert _outcome(out) == _EXAMPLE_OUTCOME, out
    code, out = _check(
        capsys, _write(tmp_path, _plant(_example(), _WV2_ROW, _WV2_DONE))
    )
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-6 decides; unknown: EC-3; waived: EC-2 by WV-2, "
        "EC-5 by WV-1)"
    ), "the control: a reference in every cell completes WV-2"


_WV3_EC6 = (
    "| WV-3 | EC-6 | B-311 | the off configuration is covered by the rollback rehearsal "
    "| the flag stays on | engineering lead | ticket:REL-415, comment of 2026-12-04 | no | "
    "no | 2026-12-04 | this-candidate |"
)
_WV3_LABEL = (
    "| WV-3 | EC-2; CH-4 | B-311 | no-test: the migration is the notices team's | their "
    "suite runs after release | QA lead | S-5, label on LIB-104 | no | no | 2026-12-03 | "
    "this-candidate |"
)


def _hand_added_waiver(text):
    """A valid WV-3 over EC-6 added by hand, FU-2 made its after-release
    entry, and the Outcome copied, while S-7 still received 2."""
    text = _plant(
        text, _EC6_ROW, "| by engineering lead; separate | not-met | | WV-3 | net |"
    )
    text = _plant(text, _WV2_ROW, _WV2_ROW + "\n" + _WV3_EC6)
    text = _plant(
        text,
        "### FU-2 | before-release | blocker | Run the renewal flag's off configuration on "
        "B-311\n- **Subject:** EC-6; AR-4",
        "### FU-2 | after-release | major | Run the renewal flag's off configuration on "
        "B-311\n- **Subject:** WV-3; EC-6; AR-4",
    )
    return _plant(
        text,
        "- **Outcome:** no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)",
        "- **Outcome:** no-go (EC-2 decides; unknown: EC-3; waived: EC-5 by WV-1, EC-6 by "
        "WV-3)",
    )


def test_the_waivers_rows_are_held_to_the_waiver_stores_count(tmp_path, capsys):
    """The rows other than no-test labels number S-7's received count, or
    the checker cannot measure (C12); - none reads as no row."""
    added = _hand_added_waiver(_example())
    expected = (
        "cannot measure: C12: the Waivers table holds 3 rows other than no-test labels, "
        "and S-7 received 2"
    )
    code, out = _check(capsys, _write(tmp_path, added))
    assert code == 2 and out.startswith(expected), out
    code, out, export_path = _gate(capsys, tmp_path, _gate_example(added))
    assert code == 2 and out.startswith(expected) and not export_path.exists(), out
    counted = _plant(
        added, "| full | 2 of 2 | returned |", "| full | 3 of 3 | returned |"
    )
    code, out = _check(capsys, _write(tmp_path, counted))
    assert code == 0, f"the control: S-7 received the third row: {out}"
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-2 decides; unknown: EC-3; waived: EC-5 by WV-1, "
        "EC-6 by WV-3)"
    ), out
    label = _plant(_example(), _WV2_ROW, _WV2_ROW + "\n" + _WV3_LABEL)
    code, out = _check(capsys, _write(tmp_path, label))
    assert code == 0, f"the control: a no-test label is read from S-5, not S-7: {out}"
    emptied = _section(_example(), "Waivers", "- none\n")
    code, out = _check(capsys, _write(tmp_path, emptied))
    assert code == 2 and out.startswith(
        "cannot measure: C12: the Waivers table holds 0 rows other than no-test labels"
    ), out


_NOBODY_COUNTED = (
    "the number of criteria: the header declares none, so a criterion that is missing "
    "from the table does not show"
)


@pytest.mark.parametrize("gone", [f"EC-{number}" for number in range(1, 9)])
def test_a_criterion_that_got_lost_is_cannot_measure(tmp_path, capsys, gone):
    """Each row of the criteria table taken out of a report that passes the gate. Without the
    declared number EC-1, EC-4, EC-7 and EC-8 went with the same exit 0 and the same outcome."""
    text = _without_line(_gate_example(), f"| {gone} |")
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 2 and not export_path.exists(), out
    assert out.startswith(
        "cannot measure: C13: Criteria declared is 8, and the Criteria table holds 7 rows"
    ), out


def test_the_number_of_criteria_is_held_to_the_table_alone(tmp_path, capsys):
    """A row more and a word for the number cannot be measured either. Where the standard was not
    read there is no table to hold a number to and none that could miss a row: only a word for the
    number is refused."""
    example = _example()
    row = next(line for line in example.split("\n") if line.startswith("| EC-8 |"))
    more = _plant(example, row, f"{row}\n{row.replace('EC-8', 'EC-9')}")
    code, out = _check(capsys, _write(tmp_path, more))
    assert code == 2 and out.startswith(
        "cannot measure: C13: Criteria declared is 8, and the Criteria table holds 9 rows"
    ), out
    empty = _plant(example, _CRITERIA_DECLARED, "- **Criteria declared:**")
    code, out = _check(capsys, _write(tmp_path, empty))
    assert code == 2 and out.startswith(
        "cannot measure: C13: Criteria declared is not a whole number ('')"
    ), out
    word = _plant(example, _CRITERIA_DECLARED, "- **Criteria declared:** eight")
    unread = _section(word, "Criteria", "- standard not read\n")
    for text in (word, unread):
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 2 and out.startswith(
            "cannot measure: C13: Criteria declared is not a whole number ('eight')"
        ), out
    for text in (
        _plant(unread, "declared:** eight", "declared:** 8"),
        _without_line(unread, "- **Criteria declared:**"),
    ):
        _, out = _check(capsys, _write(tmp_path, text))
        assert "C13" not in out and _NOBODY_COUNTED not in out, out


def test_an_older_report_without_the_number_stays_valid_and_says_what_nobody_counted(
    tmp_path, capsys
):
    text = _gate_example()
    _, before, export_path = _gate(capsys, tmp_path, text)
    counted = json.loads(export_path.read_text(encoding="utf-8"))
    older = _without_line(text, _CRITERIA_DECLARED)
    code, out, export_path = _gate(capsys, tmp_path, older)
    assert code == 0, out
    note = f"not checked: {_NOBODY_COUNTED}"
    lines = out.split("\n")
    at = lines.index(note)
    # behind the report's own items, and nothing else differs but the count of its lines
    assert lines[at - 1].startswith(
        "not checked: the notices team's own regression runs"
    )
    del lines[at]
    assert [line for line in lines if not line.startswith("read: ")] == [
        line for line in before.split("\n") if not line.startswith("read: ")
    ]
    exported = json.loads(export_path.read_text(encoding="utf-8"))
    assert exported.pop("not_checked")[1] == _NOBODY_COUNTED
    counted.pop("not_checked")
    assert exported == counted
    code, out = _check(capsys, _write(tmp_path, older))
    assert code == 0 and note in out.split("\n"), out
    # Without the number a lost row still passes: that is what the note says.
    code, out, _ = _gate(capsys, tmp_path, _without_line(older, "| EC-4 |"))
    assert code == 0 and note in out.split("\n"), out


def test_a_failure_needs_a_citation_that_could_show_it(tmp_path, capsys):
    """A not-met or fired row is a problem unless one citation could show a
    failure on the candidate: a bound run, a pull, a gap row whose verdict is known, or
    net or range that fails its test; a document beside another build's run is
    no such citation."""
    for cites, why in (
        ("RUN-4; S-3", "RUN-4: bound source-only; S-3: not a pull"),
        ("CH-1; AR-1", "CH-1: verified; AR-1: exercised"),
    ):
        text = _plant(
            _example(),
            _EC1_ROW,
            f"| by product owner + QA lead | not-met | | | {cites} | a case failed |",
        )
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 1 and len(_problems(out)) == 3, out
        assert f"EC-1: not-met needs a citation on the candidate: {why}" in out, out
    for cites in ("RUN-4; CH-2", "RUN-4; S-6"):
        text = _plant(
            _example(),
            _EC1_ROW,
            f"| by product owner + QA lead | not-met | | | {cites} | a case failed |",
        )
        code, out = _check(capsys, _write(tmp_path, text))
        assert "needs a citation on the candidate" not in out, (cites, out)


_S6_PULL = "| S-6 | query:blocking-defects-all-states | defects | none | full | 131 of 131 | returned |"
_S8_ROW = (
    "| S-8 | file:.specs/lending-releases/reviews/release-readiness-2026-11-20.md | history "
    "| hash:c2b7e81f04d9 | full | | | the previous release's report |\n"
)
# Queries whose Use is not a pull in the vocabulary: the history the profile binds for
# earlier releases' waivers, and a deployment record read by query.
_QUERIES_OF_OTHER_USES = (
    "| S-9 | query:earlier-waivers | history | none | full | 4 of 4 | returned | the "
    "waivers of the last three releases |\n",
    "| S-9 | query:deployments-lending | deployment | none | full | 1 of 1 | returned | "
    "names B-311 for r152 |\n",
)


def test_a_query_is_read_as_a_pull_whatever_its_use(tmp_path, capsys):
    """A query: reference is read as a pull whatever its Use, so its Count
    and Control are required and a zero it counts needs its control; a query of the
    history or a deployment record is valid with them, and a paste may be a document."""
    query = _plant(
        _example(),
        _S6_PULL,
        "| S-6 | query:blocking-defects-open | other | none | full | | |",
    )
    code, out = _check(capsys, _write(tmp_path, query))
    assert code == 1 and len(_problems(out)) == 3, out
    for fragment in (
        "S-6: Count '' is not <received> of <declared>",
        "S-6: Control '' is not a control_results key",
        "EC-4: met needs admissible evidence: S-6: control not given",
    ):
        assert fragment in out, out
    for row in _QUERIES_OF_OTHER_USES:
        counted = _plant(_example(), _S8_ROW, _S8_ROW + row)
        code, out = _check(capsys, _write(tmp_path, counted))
        assert code == 0 and "problems: 0" in out.split("\n"), f"the control: {out}"
        empty = re.sub(r"\| \d+ of \d+ \| returned \|", "| | |", row)
        code, out = _check(
            capsys, _write(tmp_path, _plant(_example(), _S8_ROW, _S8_ROW + empty))
        )
        assert code == 1 and len(_problems(out)) == 2, out
        for fragment in (
            "S-9: Count '' is not <received> of <declared>",
            "S-9: Control '' is not a control_results key",
        ):
            assert fragment in out, out
    paste = _plant(
        _example(),
        _S6_PULL,
        "| S-6 | paste:the open blocking defects, pasted by the QA lead | other | none | full | | |",
    )
    code, out = _check(capsys, _write(tmp_path, paste))
    assert code == 0, f"the control: a paste may be a document: {out}"


# --- A verifier's further items: each failed on the checker before its fix ----------

_EC8_NOT_FIRED = "| not-waivable | not-fired | | | S-3 | |"


def test_a_document_read_in_full_shows_a_failure_only_for_a_row_citing_no_run(
    tmp_path, capsys
):
    """A fired or not-met row that cites no run may rest on a Sources row read
    full, since such a document can show the failure; read in part it cannot, and beside
    another build's run the row still needs a citation on the candidate."""
    fired = _plant(_example(), _EC8_NOT_FIRED, "| not-waivable | fired | | | S-3 | |")
    code, out = _check(capsys, _write(tmp_path, fired))
    assert "needs a citation on the candidate" not in out, out
    assert code == 1 and len(_problems(out)) == 2, "R3, and R23 for EC-8, now deciding"
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-2, EC-6, EC-8 decide; unknown: EC-3; "
        "waived: EC-5 by WV-1)"
    ), out
    partial = _plant(
        fired, "| summary | rev:3 | full |", "| summary | rev:3 | partial |"
    )
    code, out = _check(capsys, _write(tmp_path, partial))
    assert "EC-8: fired needs a citation on the candidate: S-3: read partial" in out, (
        out
    )
    beside = _plant(
        _example(),
        _EC1_ROW,
        "| by product owner + QA lead | not-met | | | RUN-4; S-3 | a case failed |",
    )
    code, out = _check(capsys, _write(tmp_path, beside))
    assert (
        "EC-1: not-met needs a citation on the candidate: RUN-4: bound source-only; "
        "S-3: not a pull" in out
    ), f"the control: S-3 beside another build's run: {out}"


_SMOKE_TRIGGER = (
    "| EC-2 | trigger | A smoke case fails on the candidate | not-waivable | not-fired | | "
    "| RUN-2 | |"
)


def _trigger_on_a_second_run(counts):
    """The report with one change, a smoke RUN-2 whose Count, Results and Skips cells are
    `counts`, and an EC-2 trigger not-fired that cites RUN-2 alone."""
    run2 = f"| RUN-2 | run-2 | smoke | B-1 | recorded | staging | full {counts} all, flaky 0 | |"
    text = _plant(_minimal(), "\n\n## Sources\n", "\n" + run2 + "\n\n## Sources\n")
    return _plant(text, _GO_EC1, _GO_EC1 + "\n" + _SMOKE_TRIGGER)


def test_a_run_with_no_passed_result_supports_no_trigger_not_fired(tmp_path, capsys):
    """A run that passed nothing never supports not-fired either; the control is
    the same trigger on a run with ten passes."""
    code, out = _check(
        capsys, _write(tmp_path, _trigger_on_a_second_run(_GO_RUN1_COUNTS))
    )
    assert code == 0, f"the control: ten passes support not-fired: {out}"
    assert f"outcome (provisional): {_GO}" in out.split("\n"), out
    for name, counts in _NOTHING_PASSED.items():
        code, out = _check(capsys, _write(tmp_path, _trigger_on_a_second_run(counts)))
        assert code == 1 and len(_problems(out)) == 1, (name, out)
        assert (
            "EC-2: not-fired needs admissible evidence: RUN-2: no passed result" in out
        ), (name, out)


_FLAG_NOT_MET = (
    "- flag: not-met, the renewal flag exists, and its off configuration ran only on B-305 "
    "(RUN-4)"
)
_EC2_ALL_CHANGES = (
    "| by QA lead | not-met | | WV-2 | CH-1; CH-2; CH-3; CH-4; CH-5; CH-6 | CH-2 and CH-3 "
    "partial, CH-4 not verified, CH-5 unknown |"
)
_FREEZE_FIRED = (
    "| EC-2 | trigger | Freeze: a change entered after the cut-off outside the exception "
    "class | not-waivable | fired | | | range | |"
)


def test_an_unknown_never_shows_a_failure(tmp_path, capsys):
    """`net` shows a failure only through an element not-met, `range` only through a
    change after the cut-off, and a gap row only through a verdict other than unknown, so
    a not-met or fired row resting only on unknowns is refused: it reads unknown."""
    flag = _plant(
        _example(),
        _FLAG_NOT_MET,
        "- flag: unknown, the off configuration's run is unread",
    )
    code, out = _check(capsys, _write(tmp_path, flag))
    assert code == 1 and len(_problems(out)) == 1, out
    assert "EC-6: not-met needs a citation on the candidate: net: flag unknown" in out
    ch5 = _plant(
        _example(),
        _EC2_ALL_CHANGES,
        "| by QA lead | not-met | | WV-2 | CH-5 | CH-5 unknown |",
    )
    code, out = _check(capsys, _write(tmp_path, ch5))
    assert code == 1 and len(_problems(out)) == 1, out
    assert "EC-2: not-met needs a citation on the candidate: CH-5: unknown" in out, out
    freeze = _plant(_minimal(), _GO_EC1, _GO_EC1 + "\n" + _FREEZE_FIRED)
    unknown_cut = _plant(
        freeze, "| matched | before-cut-off |", "| matched | unknown |"
    )
    unknown_cut = _plant(unknown_cut, _GO_RANGE, "| app | r1 | r2 | unknown | 1 |")
    code, out = _check(capsys, _write(tmp_path, unknown_cut))
    assert code == 1 and len(_problems(out)) == 2, "R21, and R23 for EC-2, deciding"
    assert (
        "EC-2: fired needs a citation on the candidate: range: app Cut-off unknown"
        in out
    ), out
    code, out = _check(capsys, _write(tmp_path, _example()))
    assert code == 0, f"the control: EC-6 rests on the flag, not-met: {out}"
    partial = _plant(
        _example(),
        _EC2_ALL_CHANGES,
        "| by QA lead | not-met | | WV-2 | CH-2 | CH-2 partial |",
    )
    code, out = _check(capsys, _write(tmp_path, partial))
    assert "needs a citation on the candidate" not in out, f"the control: CH-2: {out}"
    late = _plant(freeze, "| matched | before-cut-off |", "| matched | after-cut-off |")
    late = _plant(late, _GO_RANGE, "| app | r1 | r2 | r1 | 1 |")
    code, out = _check(capsys, _write(tmp_path, late))
    assert len(_problems(out)) == 1, f"the control: R23 alone, CH-1 is late: {out}"
    assert "needs a citation on the candidate" not in out, out


_EC4_MET = (
    "| EC-4 | criterion | Gate 6: no open defect of the highest or high priority "
    "| not-waivable | met |"
)
_S6_FULL = (
    "| S-6 | query:blocking-defects-all-states | defects | none | full | 131 of 131 "
    "| returned |"
)
_RUN2_READ = (
    "| RUN-2 | run-5513 | team regression | B-311 | recorded | staging | full |"
)


def test_a_citation_never_read_never_shows_a_failure(tmp_path, capsys):
    """A pull or a run read could-not-read,
    not-opened or beyond-retention received nothing, so it is an unknown and never shows a
    failure; a not-met row resting only on it is refused, and it reads unknown."""
    not_met = _plant(_example(), _EC4_MET, _EC4_MET.replace("| met |", "| not-met |"))
    for read in ("could-not-read", "not-opened", "beyond-retention"):
        unread = _plant(
            not_met,
            _S6_FULL,
            f"| S-6 | query:blocking-defects-all-states | defects | none | {read} "
            "| 0 of 0 | not-run |",
        )
        _code, out = _check(capsys, _write(tmp_path, unread))
        expected = f"EC-4: not-met needs a citation on the candidate: S-6: read {read}"
        assert expected in out, out
    run = _plant(
        _example(), _RUN2_READ, _RUN2_READ.replace("| full |", "| could-not-read |")
    )
    _code, out = _check(capsys, _write(tmp_path, run))
    expected = (
        "EC-5: not-met needs a citation on the candidate: RUN-2: read could-not-read"
    )
    assert expected in out, out
    _code, out = _check(capsys, _write(tmp_path, not_met))
    assert "needs a citation on the candidate" not in out, (
        f"the control, S-6 full: {out}"
    )


def _team_keys(tmp_path, name, **added):
    def change(vocabularies):
        for vocabulary, keys in added.items():
            vocabularies[vocabulary].extend({"key": k, "label": k} for k in keys)

    data = json.loads(_VOCABULARY.read_text(encoding="utf-8"))
    change(data["vocabularies"])
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_a_key_a_team_adds_never_passes(tmp_path, capsys):
    """Only met and not-fired pass, a state a team adds counts as unknown,
    and a rule key other than not-waivable reads undefined, since it names no role."""
    states = _team_keys(
        tmp_path,
        "states.json",
        criterion_states=["accepted"],
        trigger_states=["cleared"],
    )
    trigger = (
        "| EC-2 | trigger | Freeze: a change after the cut-off outside the exception class "
        "| not-waivable | {state} | | | range | |"
    )
    named = _plant(
        _minimal(), _GO_EC1, _GO_EC1 + "\n" + trigger.format(state="not-fired")
    )
    code, out = _check(
        capsys, _write(tmp_path, named), "structure", "--vocabulary", states
    )
    assert code == 0, f"the control: the named states pass: {out}"
    added = _plant(named, "| not-waivable | met |", "| not-waivable | accepted |")
    added = _plant(added, "| not-waivable | not-fired |", "| not-waivable | cleared |")
    added = _plant(added, "| matched | before-cut-off |", "| matched | after-cut-off |")
    added = _plant(added, _GO_RANGE, "| app | r1 | r2 | r1 | 1 |")
    code, out = _check(
        capsys, _write(tmp_path, added), "structure", "--vocabulary", states
    )
    lines = out.split("\n")
    assert code == 1, out
    assert (
        _outcome(out) == "outcome (provisional): not-assessed (EC-1, EC-2 unknown)"
    ), out
    assert (
        "criteria: 2 rows; criteria 1: met 0, not met 0, unknown 1; triggers 1: fired 0, "
        "not fired 0, unknown 1" in lines
    ), out
    rules = _team_keys(tmp_path, "rules.json", waiver_rules=["waivable"])
    wv3 = (
        "| WV-3 | EC-6 | B-311 | accepted | the flag stays on | intern | ticket:REL-9, "
        "comment of 2026-12-03 | yes | no | 2026-12-03 | this-candidate |"
    )
    keyed = _with_waivers(_example(), wv3)
    keyed = _plant(keyed, _EC6_ROW, "| waivable | not-met | | WV-3 | net |")
    code, out = _check(
        capsys, _write(tmp_path, keyed), "structure", "--vocabulary", rules
    )
    assert code == 0 and _outcome(out) == _EXAMPLE_OUTCOME, out
    assert "waiver not valid: WV-3 (EC-6): rule-undefined" in out.split("\n"), out
    roles = _plant(keyed, "| waivable | not-met |", "| by intern | not-met |")
    code, out = _check(
        capsys, _write(tmp_path, roles), "structure", "--vocabulary", rules
    )
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-2 decides; unknown: EC-3; waived: EC-5 by WV-1, "
        "EC-6 by WV-3)"
    ), f"the control: a rule that names a role is judged by it: {out}"


def test_a_kind_a_team_adds_counts_as_an_unknown_criterion(tmp_path, capsys):
    """Only criterion and trigger are read: a Kind a team adds is a key, so the structure
    check passes it, but its row counts once, as an unknown criterion, whatever its State
    says, and it decides the outcome."""
    kinds = _team_keys(tmp_path, "kinds.json", criterion_kinds=["gate"])
    code, out = _check(
        capsys, _write(tmp_path, _minimal()), "structure", "--vocabulary", kinds
    )
    assert code == 0 and _outcome(out) == f"outcome (provisional): {_GO}", (
        f"the control: the added Kind, unused, changes nothing: {out}"
    )
    added = _plant(_minimal(), "| EC-1 | criterion |", "| EC-1 | gate |")
    code, out = _check(
        capsys, _write(tmp_path, added), "structure", "--vocabulary", kinds
    )
    lines = out.split("\n")
    assert _outcome(out) == "outcome (provisional): not-assessed (EC-1 unknown)", out
    assert code == 1, out
    assert (
        "criteria: 1 rows; criteria 1: met 0, not met 0, unknown 1; triggers 0: fired 0, "
        "not fired 0, unknown 0" in lines
    ), out
    assert f"unknown: state not read 1 (EC-1): {_KIND_NOT_READ_ACTION}" in lines, out
    assert "problems: 1" in lines and (
        "Follow-up: EC-1 decides the outcome and is in the Subject of no before-release entry"
        in out
    ), out
    # With the State unknown the row has a Reason and is printed under it alone.
    unknown = _plant(
        added,
        "| not-waivable | met | | | RUN-1 | |",
        "| not-waivable | unknown | tier-not-run | | | the tier has no run on B-1 |",
    )
    _, out = _check(
        capsys, _write(tmp_path, unknown), "structure", "--vocabulary", kinds
    )
    assert [line for line in out.split("\n") if line.startswith("unknown: ")] == [
        "unknown: tier-not-run 1 (EC-1): run the tier on the candidate"
    ], out


def test_a_kind_that_is_no_key_is_put_right_in_the_kind_column(tmp_path, capsys):
    """A mistyped Kind and an empty Kind cell get the action a Kind a team adds gets,
    whatever the State says. The control: a criterion that holds a trigger's State has a
    Kind that is read, so its action is the State's."""
    for kind, state, action in (
        ("criterion", "not-fired", _STATE_NOT_READ_ACTION),
        ("gaet", "met", _KIND_NOT_READ_ACTION),
        ("gaet", "not-fired", _KIND_NOT_READ_ACTION),
        ("", "met", _KIND_NOT_READ_ACTION),
    ):
        text = _plant(_minimal(), "| EC-1 | criterion |", f"| EC-1 | {kind} |")
        text = _plant(text, "| not-waivable | met |", f"| not-waivable | {state} |")
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 1, (kind, state, out)
        line = f"unknown: state not read 1 (EC-1): {action}"
        assert line in out.split("\n"), (kind, state, out)


def test_spellings_of_unknown_none_and_a_date_are_not_recorded_values(tmp_path, capsys):
    """Unknown and none compare ignoring case in Base, Head, Cut-off and
    Environment, a Cut-off that starts with a date in a common form is refused, and so
    is the Candidate none."""
    base = _plant(_minimal(), _GO_RANGE, "| app | Unknown | r2 | r2 | 0 |")
    base = _section(base, "Changes", "- none\n")
    base = _section(base, "Areas", "- none\n")
    code, out = _check(capsys, _write(tmp_path, base))
    assert (
        "Ranges: Changes is a number, while the Base or the Head is unknown" in out
    ), out
    assert _outcome(out) == (
        "outcome (provisional): not-assessed (membership not established: app)"
    ), out
    for cut_off in (
        "2026/12/03",
        "03.12.2026",
        "12/03/2026",
        "20261203",
        "Dec-3-2026",
        "3 December 2026",
    ):
        text = _plant(_minimal(), _GO_RANGE, f"| app | r1 | r2 | {cut_off} | 1 |")
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 1 and len(_problems(out)) == 1, (cut_off, out)
        assert f"Ranges: Cut-off '{cut_off}' starts with a date" in out, (cut_off, out)
    for cut_off in ("4.12.0", "2026.12.0", "20261203ab"):
        text = _plant(_minimal(), _GO_RANGE, f"| app | r1 | r2 | {cut_off} | 1 |")
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 0, f"the control: {cut_off} is a revision or a tag: {out}"
    for environment in ("unknown", "Unknown", "NONE"):
        text = _plant(
            _minimal(), _GO_RUN_BINDING, f"| B-1 | recorded | {environment} |"
        )
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 1 and len(_problems(out)) == 3, (environment, out)
        assert out.count("needs admissible evidence: RUN-1: no environment") == 3, out
    for candidate in ("none", "None"):
        text = _minimal().replace(
            "- **Candidate:** B-1", f"- **Candidate:** {candidate}"
        )
        text = _plant(text, _GO_RUN_BINDING, f"| {candidate} | recorded | staging |")
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 1 and len(_problems(out)) == 1, (candidate, out)
        assert (
            f"Release: Candidate '{candidate}' names no build, and a run whose Build is "
            "none would read as bound to it" in out
        ), out


def test_a_cut_off_laid_out_as_a_full_date_is_refused_whatever_its_numbers(
    tmp_path, capsys
):
    """A Cut-off laid out as a full date, with - or / and two digits in each of its month
    and day fields, is refused even when its numbers are no month and day; one-digit
    fields, dots and eight digits keep the month-and-day test, since a tag, a version and
    a short commit id take those shapes."""
    code, out = _check(capsys, _write(tmp_path, _minimal()))
    assert code == 0 and not _problems(out), f"the control: the base passes: {out}"
    for cut_off in (
        "2026-13-45",
        "2026/13/45",
        "2026-25-12",
        "13/45/2026",
        "45-13-2026",
        "13/45/26",
        "2026-12-00",
    ):
        text = _plant(_minimal(), _GO_RANGE, f"| app | r1 | r2 | {cut_off} | 1 |")
        code, out = _check(capsys, _write(tmp_path, text))
        problems = _problems(out)
        assert code == 1 and len(problems) == 1, (cut_off, out)
        assert f"Ranges: Cut-off '{cut_off}' starts with a date" in problems[0], (
            cut_off,
            out,
        )
    for cut_off in (
        "2026.13.45",
        "45.13.2026",
        "2026.12.0",
        "20261345",
        "v2026-13-45",
        "2026-49-1",
    ):
        text = _plant(_minimal(), _GO_RANGE, f"| app | r1 | r2 | {cut_off} | 1 |")
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 0 and not _problems(out), (cut_off, out)


def test_an_eight_digit_number_is_a_date_only_with_a_year_in_front(tmp_path, capsys):
    """Eight digits that end in a month and a day are read as a date only when they start
    with a year from 2000 to 2099, so any other such build number is a valid Cut-off."""
    for cut_off in ("20000101", "20261203", "20991231", "20261203-rc1"):
        text = _plant(_minimal(), _GO_RANGE, f"| app | r1 | r2 | {cut_off} | 1 |")
        code, out = _check(capsys, _write(tmp_path, text))
        problems = _problems(out)
        assert code == 1 and len(problems) == 1, (cut_off, out)
        assert f"Ranges: Cut-off '{cut_off}' starts with a date" in problems[0], out
    refused = []
    for cut_off in ("10231225", "48210915", "19991231", "21000101", "48210915-rc1"):
        text = _plant(_minimal(), _GO_RANGE, f"| app | r1 | r2 | {cut_off} | 1 |")
        code, out = _check(capsys, _write(tmp_path, text))
        if code != 0 or _problems(out):
            refused.append((cut_off, _problems(out)))
    assert not refused, refused


_STATE_NOT_READ_ACTION = (
    "write the row met or not-met, fired or not-fired for a trigger, or unknown with its "
    "reason"
)
_KIND_NOT_READ_ACTION = "write criterion or trigger in the Kind column"
_ACCEPTED_ENTRY = """### FU-1 | before-release | blocker | Write EC-1 in a State the checker reads
- **Subject:** EC-1
- **Gap:** EC-1 holds the State accepted, which the team added.
- **Action:** Write EC-1 met, not-met, or unknown with its reason.
- **Closes when:** EC-1 holds met, not-met or unknown.
- **Owner:** QA engineer
- **Destination:** new-item
- **Decision:** approve

"""
_KIND_ENTRY = """### FU-2 | before-release | blocker | Write EC-2 as a Kind the checker reads
- **Subject:** EC-2
- **Gap:** EC-2 holds the Kind gate, which the team added.
- **Action:** Write EC-2 a criterion.
- **Closes when:** EC-2 holds criterion or trigger.
- **Owner:** QA engineer
- **Destination:** new-item
- **Decision:** approve

"""
_TIER_NOT_RUN_ENTRY = """### FU-2 | before-release | blocker | Run the nightly tier on B-1
- **Subject:** EC-2
- **Gap:** The nightly tier has no run on B-1.
- **Action:** Run the nightly tier on B-1.
- **Closes when:** A nightly run on B-1 is read.
- **Owner:** QA engineer
- **Destination:** new-item
- **Decision:** approve

"""


def test_a_state_a_team_adds_is_listed_among_the_unknowns(tmp_path, capsys):
    """A Criteria row that counts as unknown for a State a team added has no Reason, so
    it is printed on a line of its own after the reason lines and exported with the
    reason null; unknown: none is printed only when neither kind of unknown line has a row."""
    states = _team_keys(tmp_path, "states.json", criterion_states=["accepted"])
    code, out = _check(
        capsys, _write(tmp_path, _minimal()), "structure", "--vocabulary", states
    )
    assert code == 0 and "unknown: none" in out.split("\n"), (
        f"the control: no row is unknown: {out}"
    )
    gate = _plant(_minimal(), "| not-waivable | met |", "| not-waivable | accepted |")
    gate = _plant(gate, "## Follow-up\n\n", "## Follow-up\n\n" + _ACCEPTED_ENTRY)
    gate = _plant(gate, "- **Follow-ups declared:** 0", "- **Follow-ups declared:** 1")
    gate = _plant(gate, "## Decision\n", _GO_RECHECK)
    gate = _plant(gate, "- **Outcome:**", "- **Outcome:** not-assessed (EC-1 unknown)")
    code, out, export_path = _gate(capsys, tmp_path, gate, "--vocabulary", states)
    lines = out.split("\n")
    not_read = f"unknown: state not read 1 (EC-1): {_STATE_NOT_READ_ACTION}"
    assert code == 0 and _outcome(out) == "outcome: not-assessed (EC-1 unknown)", out
    assert not_read in lines and "unknown: none" not in lines, out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert export["unknowns"] == [
        {"reason": None, "action": _STATE_NOT_READ_ACTION, "rows": ["EC-1"]}
    ], export["unknowns"]
    # A second criterion, unknown for tier-not-run, with what the gate's own messages then
    # ask for: its Notes ("EC-2: Notes is empty: it names the tier that has not run"), a
    # before-release entry ("EC-2 decides the outcome and is in the Subject of no
    # before-release entry"), the count ("Follow-ups declared is 1 and 2 entries were
    # parsed") and an Outcome naming both ("not-assessed (EC-1, EC-2 unknown)").
    tier = (
        "| EC-2 | criterion | Gate 2: the nightly tier ran on the candidate | "
        "not-waivable | unknown | tier-not-run | | | the nightly tier has no run on B-1 |"
    )
    accepted_row = "| accepted | | | RUN-1 | |"
    both = _plant(gate, accepted_row, accepted_row + "\n" + tier)
    both = _plant(both, _ACCEPTED_ENTRY, _ACCEPTED_ENTRY + _TIER_NOT_RUN_ENTRY)
    both = _plant(both, "- **Follow-ups declared:** 1", "- **Follow-ups declared:** 2")
    both = _plant(both, "(EC-1 unknown)", "(EC-1, EC-2 unknown)")
    code, out, export_path = _gate(capsys, tmp_path, both, "--vocabulary", states)
    lines = out.split("\n")
    reason = "unknown: tier-not-run 1 (EC-2): run the tier on the candidate"
    assert code == 0, out
    assert reason in lines and not_read in lines, out
    assert lines.index(reason) < lines.index(not_read), out
    assert "unknown: none" not in lines, out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert [entry["reason"] for entry in export["unknowns"]] == [
        "tier-not-run",
        None,
    ], export["unknowns"]
    # EC-2 of a Kind the team added instead: one line for both rows, on which each action
    # names the rows it is for.
    keys = _team_keys(
        tmp_path, "both.json", criterion_kinds=["gate"], criterion_states=["accepted"]
    )
    gate_row = "| EC-2 | gate | Gate 2: the smoke run passed | not-waivable | met | | | RUN-1 | |"
    mixed = _plant(_plant(both, tier, gate_row), _TIER_NOT_RUN_ENTRY, _KIND_ENTRY)
    code, out, export_path = _gate(capsys, tmp_path, mixed, "--vocabulary", keys)
    action = f"EC-2: {_KIND_NOT_READ_ACTION}; EC-1: {_STATE_NOT_READ_ACTION}"
    assert code == 0, out
    assert f"unknown: state not read 2 (EC-1, EC-2): {action}" in out.split("\n"), out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert export["unknowns"] == [
        {"reason": None, "action": action, "rows": ["EC-1", "EC-2"]}
    ], export["unknowns"]


def test_a_table_row_that_opens_a_comment_is_a_problem(tmp_path, capsys):
    """A comment opened in a row hides from the checker cells a reader still
    sees, here inside code spans, so the row is refused; a comment line is not."""
    hidden = (
        "| EC-1 | criterion | Gate 1 `<!--` | not-waivable | not-met | `-->` | "
        "not-waivable | met | | | RUN-1 | |"
    )
    code, out = _check(capsys, _write(tmp_path, _plant(_minimal(), _GO_EC1, hidden)))
    assert code == 1 and len(_problems(out)) == 1, out
    assert (
        "Criteria: the row holds <!--: a comment opened in a row hides from the checker "
        "cells that a reader still sees" in out
    ), out
    noted = _plant(
        _minimal(), "## Criteria\n\n", "## Criteria\n\n<!-- read from S-1 -->\n\n"
    )
    code, out = _check(capsys, _write(tmp_path, noted))
    assert code == 0, f"the control: a comment on its own line hides no cell: {out}"


def test_a_no_test_label_waives_a_change_never_a_whole_criterion(tmp_path, capsys):
    """A waiver whose Record is a label needs a CH- id in Covers, and its
    S- id names a Sources row; scoped to CH-4, the label is valid."""
    named = _plant(_example(), _EC2_ROW, "| by QA lead | not-met | | WV-3 |")
    whole = _plant(
        named, _WV2_ROW, _WV2_ROW + "\n" + _WV3_LABEL.replace("EC-2; CH-4", "EC-2")
    )
    code, out = _check(capsys, _write(tmp_path, whole))
    assert code == 1 and len(_problems(out)) == 1, out
    assert (
        "WV-3: Record is a no-test label, and Covers names no CH- id: a label waives a "
        "change's row, never a whole criterion" in out
    ), out
    assert _outcome(out) == _EXAMPLE_OUTCOME, out
    nowhere = _plant(
        named, _WV2_ROW, _WV2_ROW + "\n" + _WV3_LABEL.replace("S-5,", "S-9,")
    )
    code, out = _check(capsys, _write(tmp_path, nowhere))
    assert "WV-3: Record names S-9, which is no Sources row" in out, out
    scoped = _plant(named, _WV2_ROW, _WV2_ROW + "\n" + _WV3_LABEL)
    code, out = _check(capsys, _write(tmp_path, scoped))
    assert code == 0 and _outcome(out) == _EXAMPLE_OUTCOME, out
    assert (
        "not waived: EC-2: CH-2, CH-3, CH-5 in the scope of no valid waiver"
        in out.split("\n")
    ), f"the control: the label is valid, and covers CH-4 alone: {out}"


def test_a_whole_waiver_beside_a_scoped_one_is_the_only_one_credited(tmp_path, capsys):
    """Item 5: a scoped waiver named beside a whole one waives only when the rule holds
    for it on its own, so only the waiver that waives needs an after-release entry."""
    wv4 = (
        "| WV-4 | {criterion} | B-311 | covered by the post-deploy check | the post-deploy "
        "check passes | {roles} | ticket:REL-418, comment of 2026-12-03 | no | no | "
        "2026-12-03 | this-candidate |"
    )
    whole = wv4.format(criterion="EC-1", roles="product owner + QA lead")
    both = _with_waivers(_scoped_waiver_over_a_failed_run(_example()), whole)
    both = _plant(
        both,
        "| not-met | | WV-3 | RUN-1; AR-3 |",
        "| not-met | | WV-3, WV-4 | RUN-1; AR-3 |",
    )
    code, out = _check(capsys, _write(tmp_path, both))
    assert _outcome(out) == (
        "outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-1 by "
        "WV-4, EC-5 by WV-1)"
    ), out
    assert "WV-4: waives EC-1 and is in the Subject of no after-release entry" in out, (
        out
    )
    assert "WV-3: waives" not in out, out
    every_gap = _with_waivers(
        _example(), _WV3_EVERY_GAP, wv4.format(criterion="EC-2", roles="QA lead")
    )
    every_gap = _plant(every_gap, _EC2_ROW, "| by QA lead | not-met | | WV-3, WV-4 |")
    code, out = _check(capsys, _write(tmp_path, every_gap))
    assert "waived: EC-2 by WV-3 and WV-4" in _outcome(out), (
        f"the control: a scoped waiver that waives on its own is credited: {out}"
    )


_DELIMITER_ROW = re.compile(r"(?m)^\|(?:[ \t]*:?-+:?[ \t]*\|)+$")


def _delimiters(text, cell):
    """Every delimiter row rewritten with one cell text, and how many rows were."""

    def rewrite(match):
        return "|" + "|".join([cell] * (match.group(0).count("|") - 1)) + "|"

    return _DELIMITER_ROW.subn(rewrite, text)


def test_both_delimiter_styles_read_the_same(tmp_path, capsys):
    """The report's tables use | --- |; |---| reads the same."""
    expected = _reference(_CONTRACT, "text", "mode: structure")
    counts = set()
    for cell in (" --- ", "---"):
        text, count = _delimiters(_example(), cell)
        counts.add(count)
        code, out = _check(capsys, _write(tmp_path, text))
        assert code == 0 and out == expected, (cell, out)
    assert len(counts) == 1 and counts.pop() > 0, (
        "the rows rewritten are the scan surface"
    )
    # In a table that no other part of the report holds to a number: there it would be a row more.
    before, title, areas = _example().partition("\n## Areas\n")
    broken = _DELIMITER_ROW.sub(
        lambda m: "|" + "|".join([" -x- "] * (m.group(0).count("|") - 1)) + "|",
        areas,
        count=1,
    )
    code, out = _check(capsys, _write(tmp_path, before + title + broken))
    assert code == 1, "the control: a row of other cells is no delimiter row"
    assert "Areas: the header is not followed by a delimiter row" in out, out


_EX = "example"
_RC = "example with its Recheck"

# One plant per structure check R1 to R23, and C4: (id, base, old, new, exit code, text).
# fmt: off
_RULE_PLANTS = [
    ("R1-section-missing", _EX, "## Corrections\n", "## Changes made\n", 1, "problem: line 0: Corrections: the required section is missing"),
    ("R2-slug-with-a-space", _EX, "- **Slug:** lending-releases", "- **Slug:** lending releases", 1, "Release: Slug 'lending releases' is empty or holds whitespace"),
    ("R2-unknown-field", _EX, "- **Journeys:** S-4\n", "- **Journeys:** S-4\n- **Owner:** QA\n", 1, "Release: unknown field 'Owner'"),
    ("R2-standard-not-a-standard-row", _EX, "- **Standard:** S-1", "- **Standard:** S-2", 1, "Release: Standard 'S-2' names no Sources row whose Use is standard"),
    ("R3-outcome-differs", _EX, "- **Outcome:** no-go (EC-2", "- **Outcome:** go (EC-2", 1, "Outcome: the Outcome is not the derived outcome: no-go (EC-2, EC-6 decide"),
    ("R4-rule-with-an-empty-role", _EX, "| by product owner + QA lead |", "| by product owner + |", 1, "EC-1: Waiver rule 'by product owner +' is neither a waiver_rules key nor by and roles"),
    ("R5-matched-key-not-an-item", _EX, "| lending-api@r121 | LIB-101 |", "| lending-api@r121 | LIB-199 |", 1, "CH-1: matched needs at least one key in Item, each a row of the Items table"),
    ("R6-notes-missing", _EX, "| CH-4 | | owned by the notices team, whose QA engagement FU-1 asks for |", "| CH-4 | | |", 1, "AR-3: Notes is empty"),
    ("R6-not-found-declared-no", _EX, "| holds screen | service | not-found | yes |", "| holds screen | service | not-found | no |", 1, "AR-2: a not-found row is declared no, not yes"),
    ("R7-cut-off-is-a-date", _EX, "| r152 | r140 | 6 |", "| r152 | 2026-11-30 | 6 |", 1, "Ranges: Cut-off '2026-11-30' starts with a date"),
    ("R8-not-obtained-while-read", _EX, lambda t: re.sub(r"(?ms)^## Items\n.*?(?=^## Runs)", "## Items\n\n- not obtained\n\n", t), None, 1, "Items: - not obtained, while the items source is read"),
    ("R9-results-do-not-add-up", _EX, "| passed 375, failed 1,", "| passed 374, failed 1,", 1, "RUN-2: Results add up to 412, not to the received count 413"),
    ("R10-hash-not-lowercase", _EX, "| hash:5d41a9c07e2b |", "| hash:5D41A9C07E2B |", 1, "S-2: Version read 'hash:5D41A9C07E2B' is not <marker>:<value>"),
    ("R11-note-names-no-row", _EX, "- S-3, the change table's row", "- S-9, the change table's row", 1, "Source notes: the item does not start with an S- or RUN- id of the report"),
    ("R12-date-not-a-date", _EX, "| unknown | no | 2026-12-03 | |", "| unknown | no | 2026-12-3 | |", 1, "WV-2: Date '2026-12-3' is not a date, YYYY-MM-DD"),
    ("R13-element-without-detail", _EX, "- on-call: met, the lending on-call engineer", "- on-call: met", 1, "Safety net: on-call: met needs a detail"),
    ("R14-state-not-a-key", _EX, "- rolling-reason: clear,", "- rolling-reason: cleared,", 1, "Signals: rolling-reason: 'cleared' is not a signal_states key"),
    ("R15-none-not-alone", _EX, "## Corrections\n\n- none\n", "## Corrections\n\n- none\n- FU-2 raised to blocker\n", 1, "Corrections: - none is not alone"),
    ("R16-priority-not-a-key", _EX, "### FU-4 | after-release | major |", "### FU-4 | after-release | urgent |", 1, "FU-4: the priority 'urgent' is not a priorities key"),
    ("R16-blocker-after-release", _EX, "### FU-4 | after-release | major |", "### FU-4 | after-release | blocker |", 1, "FU-4: the bucket before-release goes with the priority blocker"),
    ("R17-owner-missing", _EX, "- **Owner:** QA lead\n- **Destination:** ticket:REL-412\n- **Decision:**\n\n### FU-4", "- **Destination:** ticket:REL-412\n- **Decision:**\n\n### FU-4", 1, "FU-3: the field 'Owner' is missing or empty"),
    ("R17-debt-outside-later", _EX, "- **Owner:** release owner\n", "- **Debt:** update\n- **Owner:** release owner\n", 1, "FU-5: Debt is allowed only in a later entry"),
    ("R18-destination-without-value", _EX, "- **Destination:** ticket:LIB-104", "- **Destination:** ticket:", 1, "FU-5: Destination 'ticket:' is not <key>:<value>"),
    ("R18-subject-names-no-row", _EX, "- **Subject:** item:LIB-104; AR-2", "- **Subject:** item:LIB-199; AR-2", 1, "FU-5: the Subject entry 'item:LIB-199' names no row of the report"),
    ("R19-candidate-differs", _EX, "- **Candidate:** B-311\n- **Standard version:**", "- **Candidate:** B-312\n- **Standard version:**", 1, "Decision: Candidate 'B-312' is not the header's Candidate 'B-311'"),
    ("R20-state-does-not-fit", _RC, "- S-5: unchanged, 6 of 6", "- S-5: not-rechecked, 6 of 6", 1, "Recheck: S-5 is read full, so its state is unchanged or changed or read-failed, not not-rechecked"),
    ("R20-unknown-field-is-an-item", _RC, "- S-1: unchanged\n", "- S-1: unchanged\n- **Bogus:** x\n", 1, "Recheck: the item names no S- or RUN- id of the report: Bogus: x"),
    ("R21-control-not-run", _EX, "| full | 131 of 131 | returned |", "| full | 131 of 131 | not-run |", 1, "EC-4: met needs admissible evidence: S-6: control not-run"),
    ("R22-reason-cites-no-row", _EX, "| CH-2 | RUN-4 | its cases ran only on B-305 |", "| CH-2 | RUN-1 | its cases ran only on B-305 |", 1, "AR-4: the Reason not-on-candidate cites no row it rests on"),
    ("R23-subject-in-no-entry", _EX, lambda t: _declared(_without_entry(t, "FU-3"), 5), None, 1, "Follow-up: EC-3 decides the outcome and is in the Subject of no before-release entry"),
    ("C4-release-renamed", _EX, "## Release\n", "## Header\n", 2, "cannot measure: C4: the section ## Release is missing"),
    ("C4-declared-missing", _EX, "- **Follow-ups declared:** 6\n", "", 2, "cannot measure: C4: Follow-ups declared is not a whole number (missing)"),
    ("C4-declared-not-a-number", _EX, "- **Follow-ups declared:** 6", "- **Follow-ups declared:** six", 2, "cannot measure: C4: Follow-ups declared is not a whole number ('six')"),
]
# fmt: on


def _base(name):
    return {_EX: _example, _RC: _with_recheck}[name]()


@pytest.mark.parametrize(
    ("base", "old", "new", "code", "expected"),
    [case[1:] for case in _RULE_PLANTS],
    ids=[case[0] for case in _RULE_PLANTS],
)
def test_each_check_fires_on_a_planted_copy_of_the_example(
    tmp_path, capsys, base, old, new, code, expected
):
    exit_code, out = _check(capsys, _write(tmp_path, _apply(_base(base), old, new)))
    assert exit_code == code, out
    assert expected in out, out


def test_every_structure_check_has_a_plant():
    """Guard the guard: the plant table covers each rule id R1 to R23 and C4."""
    covered = {case[0].split("-")[0] for case in _RULE_PLANTS}
    wanted = {f"R{n}" for n in range(1, 24)} | {"C4"}
    assert wanted <= covered, sorted(wanted - covered)


def test_the_bases_pass_unplanted(tmp_path, capsys):
    """The control for the planted copies: every base exits 0 before any change."""
    for name in (_EX, _RC):
        code, out = _check(capsys, _write(tmp_path, _base(name)))
        assert code == 0, f"{name}: {out}"


def test_a_problem_names_its_line(tmp_path, capsys):
    text = _plant(_example(), "- rolling-reason: clear,", "- rolling-reason: cleared,")
    code, out = _check(capsys, _write(tmp_path, text))
    number = _line_of(text, "- rolling-reason: cleared,")
    assert code == 1
    assert (
        f"problem: line {number}: Signals: rolling-reason: 'cleared' is not a signal_states key"
        in out
    )


def _gate_plant(old, new):
    return _plant(_gate_example(), old, new)


# One plant per gate check: (id, report, text of its problem).
_GATE_PLANTS = [
    (
        "G1-undecided",
        lambda: _gate_example(decisions={"FU-1": "approve"}),
        "Follow-up: undecided: FU-2, FU-3, FU-4, FU-5, FU-6",
    ),
    (
        "G2-role-not-set",
        lambda: _gate_plant("- **Role:** release owner", "- **Role:**"),
        "Decision: Role is not set",
    ),
    (
        "G2-version-not-set",
        lambda: _gate_plant("- **Standard version:** rev:7", "- **Standard version:**"),
        "Decision: Standard version is not set",
    ),
    (
        "G3-no-recheck",
        lambda: _decide(_example(), _DECISIONS),
        "problem: line 0: Recheck: the section is required in gate mode",
    ),
    (
        "G3-checked-not-set",
        lambda: _gate_plant("- **Checked:** 2026-12-04 15:20", "- **Checked:**"),
        "Recheck: Checked is not set",
    ),
    (
        "G3-row-without-an-item",
        lambda: _gate_plant("- S-2: unchanged\n", ""),
        "Recheck: no item for S-2",
    ),
    (
        "G3-run-without-an-item",
        lambda: _gate_plant("- RUN-4: unchanged, 22 of 22\n", ""),
        "Recheck: no item for RUN-4",
    ),
    (
        "G4-a-row-changed",
        lambda: _gate_plant("- S-2: unchanged", "- S-2: changed, a new hash"),
        "Recheck: changed: S-2: read it again, update the report, and write the Recheck again",
    ),
    (
        "G4-the-candidate-changed",
        lambda: _gate_plant("- **Candidate:** unchanged,", "- **Candidate:** changed,"),
        "Recheck: changed: the candidate: read it again",
    ),
    (
        "G5-read-failed-without-a-choice",
        lambda: _gate_plant(
            "- RUN-3: unchanged, 180 of 240", "- RUN-3: read-failed, the tool timed out"
        ),
        "Recheck: Choice is not set, and read-failed: RUN-3",
    ),
    (
        "G5-assess-again",
        lambda: _gate_plant(
            "- **Candidate:** unchanged,",
            "- **Choice:** assess-again\n- **Candidate:** unchanged,",
        ),
        "Recheck: Choice is assess-again",
    ),
    (
        "G6-outcome-not-set",
        lambda: _gate_plant(
            "- **Outcome:** no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)",
            "- **Outcome:**",
        ),
        "Outcome: the Outcome is not set",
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
    assert "outcome: none (the gate did not pass)" in out.split("\n"), out
    assert out.rstrip().endswith("export: not written") and not export_path.exists()


def test_every_gate_check_has_a_plant():
    covered = {case[0].split("-")[0] for case in _GATE_PLANTS}
    assert covered >= {f"G{n}" for n in range(1, 7)}, sorted(covered)


def test_a_read_failed_row_with_continue_is_exported_and_listed(tmp_path, capsys):
    text = _gate_plant(
        "- RUN-3: unchanged, 180 of 240", "- RUN-3: read-failed, the tool timed out"
    )
    text = _plant(
        text,
        "- **Candidate:** unchanged,",
        "- **Choice:** continue\n- **Candidate:** unchanged,",
    )
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    assert (
        "not checked: RUN-3 (run-5520): could not be read again before export"
        in out.split("\n")
    )
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert (
        export["recheck"]["read_failed"] == ["RUN-3"]
        and export["recheck"]["choice"] == "continue"
    )


def test_a_recheck_state_that_is_not_a_key_is_reported_once(tmp_path, capsys):
    """A row whose item holds a state that is no key has its item: R20 reports it alone."""
    code, out, _export = _gate(
        capsys, tmp_path, _gate_plant("- S-2: unchanged", "- S-2: same")
    )
    assert code == 1 and len(_problems(out)) == 1, out
    assert "Recheck: S-2: 'same' is not a recheck_states key" in out


# --- Cannot measure -------------------------------------------------------------------

_CANNOT_PLANTS = [
    ("C5-declared-differs", lambda t: _without_entry(t, "FU-6")),
    (
        "C6-heading-does-not-parse",
        lambda t: _plant(
            t, "## Corrections\n", "### FU-7 - later - minor\n\n## Corrections\n"
        ),
    ),
    (
        "C6-heading-level-4",
        lambda t: _plant(
            t,
            "## Corrections\n",
            "#### FU-7 | later | minor | a title\n\n## Corrections\n",
        ),
    ),
    (
        "C6-heading-misplaced",
        lambda t: _plant(
            t,
            "## Corrections\n\n- none\n",
            "## Corrections\n\n### FU-7 | later | minor | a title\n",
        ),
    ),
    (
        "C7-section-twice",
        lambda t: _plant(
            t, "## Decision\n", "## Corrections\n\n- none\n\n## Decision\n"
        ),
    ),
    ("C8-change-deleted", lambda t: _without_line(t, "| CH-6 |")),
    ("C9-item-deleted", lambda t: _without_line(t, "| LIB-104 |")),
    ("C12-waiver-added", lambda t: _plant(t, _WV2_ROW, _WV2_ROW + "\n" + _WV3_ROW)),
    ("C13-criterion-deleted", lambda t: _without_line(t, "| EC-4 |")),
]


@pytest.mark.parametrize(
    "change",
    [case[1] for case in _CANNOT_PLANTS],
    ids=[case[0] for case in _CANNOT_PLANTS],
)
def test_cannot_measure_conditions_exit_2(tmp_path, capsys, request, change):
    condition = request.node.callspec.id.split("-")[0]
    code, out = _check(capsys, _write(tmp_path, change(_example())))
    assert code == 2, out
    assert out.startswith(f"cannot measure: {condition}:"), out
    assert out.count("cannot measure:") == 1, out


def test_an_entry_heading_inside_a_comment_or_a_fence_is_not_read(tmp_path, capsys):
    """The template's FU-7 sits in a comment; a fenced copy is no heading either."""
    fenced = _plant(
        _example(),
        "## Corrections\n",
        "```text\n### FU-8 | later | minor | fenced\n```\n\n## Corrections\n",
    )
    code, out = _check(capsys, _write(tmp_path, fenced))
    assert code == 1 and "cannot measure" not in out and "a fenced block" in out, out
    code, out = _check(
        capsys, _write(tmp_path, fenced.replace("```text\n", "").replace("```\n", ""))
    )
    assert code == 2 and "cannot measure: C5" in out, (
        "the control: unfenced, it is an entry"
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["--mode", "gate", "report.md"],
        ["--mode", "structure", "--export", "out.json", "report.md"],
        ["--mode", "audit", "report.md"],
        ["--mode", "structure"],
        ["report.md"],
        ["--mode", "gate", "--export", "report.md", "report.md"],
        ["--mode"],
        ["--bogus", "--mode", "structure", "report.md"],
        ["--mode", "gate", "--mode", "structure", "report.md"],
        ["--mode", "gate", "--export", "a.json", "--export", "b.json", "report.md"],
        ["--mode", "structure", "--vocabulary", "a", "--vocabulary", "b", "report.md"],
        ["--mode", "structure", "a.md", "b.md"],
    ],
    ids=[
        "gate-without-export",
        "structure-with-export",
        "unknown-mode",
        "no-report",
        "no-mode",
        "export-is-the-report",
        "mode-without-a-value",
        "unknown-option",
        "mode-twice",
        "export-twice",
        "vocabulary-twice",
        "two-reports",
    ],
)
def test_c1_a_wrong_invocation_is_cannot_measure(capsys, argv):
    """An option given twice is C1 too: argparse would keep the last one silently."""
    code = checker.main(argv)
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C1"), out
    assert out.count("\n") == 1, "nothing more is printed after C1"


@pytest.mark.parametrize("kind", ["missing", "directory", "not-utf8"])
def test_c2_an_unreadable_report_is_cannot_measure(tmp_path, capsys, kind):
    target = tmp_path / "report.md"
    if kind == "directory":
        target.mkdir()
    elif kind == "not-utf8":
        target.write_bytes(_example().encode("utf-8") + b"\xff\xfe broken")
    code, out = _check(capsys, target)
    assert code == 2 and out.startswith("cannot measure: C2"), out
    assert out.split("\n")[1:] == ["mode: structure", ""], "after C2 only the mode line"
    code = checker.main(
        ["--mode", "gate", "--export", str(tmp_path / "e.json"), str(target)]
    )
    out = capsys.readouterr().out
    assert code == 2 and out.split("\n")[1:] == [
        "mode: gate",
        "export: not written",
        "",
    ], out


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
    "vocabulary-removed": lambda v: v.pop("signals"),
    "vocabulary-empty": lambda v: v.update(debt_types=[]),
    "key-twice": lambda v: v["buckets"].append(dict(v["buckets"][0])),
    "entry-without-key": lambda v: v["buckets"].append({"label": "No key"}),
    "entry-not-an-object": lambda v: v["buckets"].append("later"),
    "action-missing": lambda v: v["unknown_reasons"][0].pop("action"),
    "action-empty": lambda v: v["unknown_reasons"][0].update(action=""),
    "pull-missing": lambda v: v["source_uses"][0].pop("pull"),
    "pull-not-a-boolean": lambda v: v["source_uses"][0].update(pull="yes"),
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
}


@pytest.mark.parametrize("name", sorted(_BREAKS))
def test_c3_a_broken_vocabulary_is_cannot_measure(tmp_path, capsys, name):
    vocabulary = _vocabulary_copy(tmp_path, _BREAKS[name])
    report = _write(tmp_path, _example())
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 2, out
    assert out.startswith("cannot measure: C3: the vocabulary from --vocabulary:"), out
    assert out.rstrip().endswith("mode: structure"), "after C3 only the mode line"


@pytest.mark.parametrize("content", ["{not json", '{"format": 1}', "[]"])
def test_c3_an_unparsable_vocabulary_is_cannot_measure(tmp_path, capsys, content):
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


def _contract_named_keys():
    """The table under The vocabulary file in checker.md, each 'every key' read as the
    shipped file's keys; a row naming no key ("none; ...") names none."""
    lines = (_REFERENCES / _CONTRACT).read_text(encoding="utf-8").split("\n")
    start = lines.index("| Vocabulary | Keys the rules name |")
    shipped = json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"]
    named = {}
    for row in lines[start + 2 :]:
        if not row.startswith("|"):
            break
        names_cell, keys_cell = _cells(row)
        for name in _BACKTICKED.findall(names_cell):
            keys = (
                {e["key"] for e in shipped[name]}
                if keys_cell == "every key"
                else set(_BACKTICKED.findall(keys_cell))
            )
            if keys:
                named[name] = keys
    return named


def test_the_named_keys_are_the_contracts_table():
    """Two copies of one fact: the keys the checker binds its rules to, and checker.md."""
    contract = _contract_named_keys()
    code = {name: set(keys) for name, keys in checker.NAMED_KEYS}
    assert len(contract) > 0, "read no vocabulary from the table"
    assert code == contract


@pytest.mark.parametrize(
    ("name", "key"),
    sorted(
        (name, key) for name, keys in _contract_named_keys().items() for key in keys
    ),
)
def test_c3_a_vocabulary_lacking_a_named_key_is_cannot_measure(
    tmp_path, capsys, name, key
):
    vocabulary = _vocabulary_copy(tmp_path, _drop(name, key))
    code, out = _check(
        capsys,
        _write(tmp_path, _example()),
        "structure",
        "--vocabulary",
        str(vocabulary),
    )
    assert code == 2 and out.startswith("cannot measure: C3:"), out
    assert f"{name} lacks the key {key!r}, which a rule names" in out, out


def test_the_checker_names_the_vocabularies_the_file_holds():
    """Two copies of one fact: the checker's list and the shipped file's vocabularies."""
    vocabularies = json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"]
    assert sorted(vocabularies) == sorted(checker.VOCABULARY_NAMES)
    assert len(checker.VOCABULARY_NAMES) > 0


def _team_debt(text):
    return _plant(text, "- **Debt:** update", "- **Debt:** rename")


def test_the_vocabulary_file_is_what_decides_a_key(tmp_path, capsys):
    """The control for the vocabulary tests: an added key turns a problem into a pass."""
    report = _write(tmp_path, _team_debt(_example()))
    code, out = _check(capsys, report)
    assert code == 1 and "Debt 'rename' is not a debt_types key" in out, out
    extra = {"key": "rename", "label": "Rename a case"}
    vocabulary = _vocabulary_copy(tmp_path, lambda v: v["debt_types"].append(extra))
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 0, out


def _name_vocabulary(text, value):
    declared = "- **Follow-ups declared:** 6"
    return _plant(text, declared, f"{declared}\n- **Vocabulary:** {value}")


def test_the_release_header_names_the_vocabulary(tmp_path, capsys, monkeypatch):
    # The header's path is relative to the working directory, an input the checker
    # reads; chdir sets that process state and replaces no function.
    monkeypatch.chdir(tmp_path)
    team = tmp_path / "team" / "vocabulary.json"
    team.parent.mkdir()
    data = json.loads(_VOCABULARY.read_text(encoding="utf-8"))
    data["vocabularies"]["debt_types"].append(
        {"key": "rename", "label": "Rename a case"}
    )
    team.write_text(json.dumps(data), encoding="utf-8")
    named = _write(
        tmp_path, _name_vocabulary(_team_debt(_example()), "team/vocabulary.json")
    )
    code = checker.main(["--mode", "structure", str(named)])
    captured = capsys.readouterr()
    assert code == 0, captured.out
    assert captured.err.rstrip().endswith(
        "vocabulary: team/vocabulary.json, from the Release header"
    ), captured.err
    missing = _write(
        tmp_path, _name_vocabulary(_team_debt(_example()), "nowhere/vocabulary.json")
    )
    code, out = _check(capsys, missing)
    assert code == 2 and out.startswith(
        "cannot measure: C3: the vocabulary from the Release header"
    ), out
    code = checker.main(
        ["--mode", "structure", "--vocabulary", "team/vocabulary.json", str(missing)]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.out
    assert captured.err.rstrip().endswith("from --vocabulary"), captured.err


def test_the_scan_line_names_the_shipped_vocabulary_by_its_file_name(
    tmp_path, capsys, monkeypatch
):
    """The vocabulary beside the script is named vocabulary.json, never by its full path,
    which names the machine's folders. The report is given relative to the working
    directory, an input the checker reads; chdir sets that process state and replaces no
    function."""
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
    text = _plant(
        _example(),
        "- **Follow-ups declared:** 6",
        "- **Follow-ups declared:** 6\n- **Vocabulary:**",
    )
    code = checker.main(["--mode", "structure", str(_write(tmp_path, text))])
    captured = capsys.readouterr()
    assert code == 0, captured.out
    assert captured.err.rstrip().endswith("from the file beside the script"), (
        captured.err
    )


def test_c10_guards_the_export_against_losing_an_approved_entry():
    """No input reaches C10 while the export code is right, so the guard is fired at the
    export builder itself, with an approved entry whose destination is cleared."""
    vocabulary, errors = checker.load_vocabulary(_VOCABULARY)
    assert vocabulary is not None, errors
    ctx = checker.make_ctx(vocabulary, True)
    rep = checker.parse_report(ctx, checker.scan_lines(_gate_example().split("\n")))
    derived = checker.derive(ctx, rep)
    _export, lost = checker.build_export(ctx, rep, derived, "r.md", [])
    assert lost == [], "the control: every approved entry reaches a group"
    entry = next(e for e in rep.entries if e.id == "FU-3")
    del entry.fields["Destination"]
    _export, lost = checker.build_export(ctx, rep, derived, "r.md", [])
    assert lost == ["FU-3"]


def test_c11_an_export_that_cannot_be_written_is_cannot_measure(tmp_path, capsys):
    report = _write(tmp_path, _gate_example())
    folder = tmp_path / "a-folder"
    folder.mkdir()
    for target in (folder, tmp_path / "no-such-folder" / "export.json"):
        code, out = _check(capsys, report, "gate", "--export", str(target))
        assert code == 2, out
        assert out.startswith("cannot measure: C11: the export file"), out
        assert "outcome: none (the gate did not pass)" in out.split("\n")
        assert out.rstrip().endswith("export: not written")
    code, out, export_path = _gate(capsys, tmp_path, _gate_example())
    assert code == 0 and export_path.is_file(), (
        "the control: a writable path is written"
    )


def test_every_cannot_measure_condition_has_a_test():
    """Guard the guard: C1 to C13 each have a plant or a test of their own."""
    covered = {case[0].split("-")[0] for case in _CANNOT_PLANTS + _RULE_PLANTS}
    covered |= {
        name.split("_")[1].upper()
        for name in globals()
        if re.match(r"test_c\d+_", name)
    }
    assert covered >= {f"C{n}" for n in range(1, 14)}, sorted(covered)


def test_the_gate_prints_its_outcome_only_when_it_passes(tmp_path, capsys):
    passing = _gate_example()
    code, out, _export = _gate(capsys, tmp_path, passing)
    assert code == 0 and _outcome(out).startswith(
        "outcome: no-go (EC-2, EC-6 decide"
    ), out
    for text, expected in (
        (_gate_plant("- **Role:** release owner", "- **Role:**"), 1),
        (_without_entry(passing, "FU-6"), 2),
    ):
        code, out, _export = _gate(capsys, tmp_path, text)
        assert code == expected, out
        assert _outcome(out) == "outcome: none (the gate did not pass)", out


# --- The vocabulary tables ------------------------------------------------------------

_MARKER = re.compile(r"^<!-- vocabulary: (\S+) -->$")


_DELIMITER_CELL = re.compile(r":?-+:?")


def _marked_tables(text):
    """Each marked table as (vocabulary name, header cells, data rows as cells, whether
    its second row is a delimiter row, in either style: | --- | or |---|)."""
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
        delimited = len(rows) > 1 and all(
            _DELIMITER_CELL.fullmatch(cell) for cell in _cells(rows[1])
        )
        data = [_cells(row) for row in rows[2:]]
        tables.append((match.group(1), header, data, delimited))
    return tables


def _column_problems(name, header, rows, entries):
    """The Action column of unknown_reasons and the Pull column of source_uses."""
    columns = {
        "unknown_reasons": ("Action", lambda e: e["action"]),
        "source_uses": ("Pull", lambda e: "yes" if e["pull"] else "no"),
    }
    if name not in columns:
        return []
    column, wanted = columns[name]
    if column not in header:
        return [f"{name}: the table has no {column} column"]
    by_key = {e["key"]: e for e in entries}
    at = header.index(column)
    problems = []
    for row in rows:
        key = row[0].strip("`")
        if key in by_key and len(row) == len(header) and row[at] != wanted(by_key[key]):
            problems.append(
                f"{name}: {key}: {column} reads {row[at]!r}, the file {wanted(by_key[key])!r}"
            )
    return problems


def _parity(references, vocabulary_file):
    """The differences between the marked tables and the file, each vocabulary's number
    of marked tables, and how many marked tables were read."""
    vocabularies = json.loads(vocabulary_file.read_text(encoding="utf-8"))[
        "vocabularies"
    ]
    expected = {
        name: [e["key"] for e in entries] for name, entries in vocabularies.items()
    }
    listed = dict.fromkeys(expected, 0)
    problems = []
    read = 0
    for path in sorted(references.glob("*.md")):
        for name, header, rows, delimited in _marked_tables(
            path.read_text(encoding="utf-8")
        ):
            read += 1
            if not delimited:
                problems.append(
                    f"{path.name}: {name}: its second row is no delimiter row"
                )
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
            problems.extend(_column_problems(name, header, rows, vocabularies[name]))
    return problems, listed, read


def _planted_references(tmp_path, marker, edit):
    planted = tmp_path / "references"
    shutil.copytree(_REFERENCES, planted)
    for path in planted.glob("*.md"):
        lines = path.read_text(encoding="utf-8").split("\n")
        if marker in lines:
            path.write_text(
                "\n".join(edit(lines, lines.index(marker))), encoding="utf-8"
            )
            return planted
    raise AssertionError(f"no reference holds {marker}")


def test_every_marked_table_matches_vocabulary_json(tmp_path):
    def extra(lines, at):
        return [
            *lines[: at + 3],
            "| `planted-extra-key` | a planted row |",
            *lines[at + 3 :],
        ]

    planted = _planted_references(tmp_path, "<!-- vocabulary: buckets -->", extra)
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


def test_the_parity_test_reads_both_delimiter_styles(tmp_path):
    """A marked table's delimiter row may be | --- | or |---|; any other second
    row is reported. Fired first at a planted second row that is no delimiter row."""

    def not_a_delimiter(lines, at):
        return [*lines[: at + 2], "| x | y |", *lines[at + 3 :]]

    planted = _planted_references(
        tmp_path / "planted", "<!-- vocabulary: buckets -->", not_a_delimiter
    )
    problems, _listed, _read = _parity(planted, _VOCABULARY)
    assert any("buckets: its second row is no delimiter row" in p for p in problems), (
        problems
    )
    _problems, _listed, baseline = _parity(_REFERENCES, _VOCABULARY)
    for style, cell in (("spaced", " --- "), ("compact", "---")):
        copy = tmp_path / style
        shutil.copytree(_REFERENCES, copy)
        rewritten = 0
        for path in copy.glob("*.md"):
            text, count = _delimiters(path.read_text(encoding="utf-8"), cell)
            path.write_text(text, encoding="utf-8")
            rewritten += count
        problems, _listed, read = _parity(copy, _VOCABULARY)
        assert rewritten > 0 and read == baseline > 0, (style, rewritten, read)
        assert problems == [], (style, problems)


def test_the_action_and_pull_columns_are_compared_with_the_file(tmp_path):
    def wrong_action(lines, at):
        row = lines[at + 3]
        return [
            *lines[: at + 3],
            row.rsplit("|", 2)[0] + "| a planted action |",
            *lines[at + 4 :],
        ]

    def wrong_pull(lines, at):
        return [
            line.replace("| no |", "| yes |", 1) if i == at + 3 else line
            for i, line in enumerate(lines)
        ]

    for marker, edit, column in (
        ("<!-- vocabulary: unknown_reasons -->", wrong_action, "Action"),
        ("<!-- vocabulary: source_uses -->", wrong_pull, "Pull"),
    ):
        planted = _planted_references(tmp_path / column, marker, edit)
        problems, _listed, _read = _parity(planted, _VOCABULARY)
        assert any(f"{column} reads" in problem for problem in problems), (
            column,
            problems,
        )


def test_every_vocabulary_has_a_marked_table(tmp_path):
    planted = _planted_references(
        tmp_path,
        "<!-- vocabulary: decisions -->",
        lambda lines, at: lines[:at] + lines[at + 1 :],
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


def _sibling_vocabulary(root, skill):
    return json.loads(
        (root / skill / "scripts" / "vocabulary.json").read_text(encoding="utf-8")
    )["vocabularies"]


def test_partial_missing_begins_with_test_case_reviews():
    """Two copies of one fact: the first six partial_missing keys are test-case-review's."""
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT)
    theirs = [
        e["key"]
        for e in _sibling_vocabulary(root, _TEST_CASE_REVIEW)["partial_missing"]
    ]
    mine = _vocabulary_keys("partial_missing")
    assert len(theirs) == 6 and mine[:6] == theirs, (mine, theirs)
    assert list(reversed(mine))[:6] != theirs, "the control: another order differs"


def test_version_markers_equal_requirements_reviews():
    """Two copies of one fact: requirements-review's --hash writes the markers recorded here."""
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT)
    theirs = [
        (e["key"], e["takes_value"])
        for e in _sibling_vocabulary(root, _REQUIREMENTS_REVIEW)["version_markers"]
    ]
    mine = [
        (e["key"], e["takes_value"])
        for e in json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"][
            "version_markers"
        ]
    ]
    assert theirs and mine == theirs, (mine, theirs)
    assert [(k, not v) for k, v in mine] != theirs, (
        "the control: a flipped takes_value differs"
    )


_CALL_THE_WRITE_EXPORTS = """
import importlib.util

for index, script in enumerate(sys.argv[2:]):
    spec = importlib.util.spec_from_file_location(f"checker_{index}", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    export = {"format": 1, "rows": ["a", "b"]}
    assert module.write_export(controls / f"export-{index}.json", export, None)
"""


def test_the_three_checkers_write_one_export_alike_as_on_windows(tmp_path):
    """Three copies of one function: each write_export writes the same bytes under
    Windows' text layer, with no CR. The controls are read first."""
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT)

    def script(skill, file_name):
        return root / skill / "scripts" / file_name

    scripts = {
        _REQUIREMENTS_REVIEW: script(_REQUIREMENTS_REVIEW, "check_report.py"),
        _SKILL.name: _SCRIPTS / "check_release_readiness.py",
        _TEST_CASE_REVIEW: script(_TEST_CASE_REVIEW, "check_case_review.py"),
    }
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            _WINDOWS_TEXT_LAYER + _CALL_THE_WRITE_EXPORTS,
            str(tmp_path),
            *map(str, scripts.values()),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    _assert_the_simulation_is_live(tmp_path)
    exports = {
        name: (tmp_path / f"export-{index}.json").read_bytes()
        for index, name in enumerate(scripts)
    }
    assert [name for name, data in exports.items() if b"\r" in data] == []
    assert len(set(exports.values())) == 1, exports


def test_the_three_checkers_name_the_shipped_vocabulary_alike(tmp_path):
    """Three copies of one rule: each checker, run as a program on one report from one
    folder, prints the same scan line, the shipped vocabulary named by its file name."""
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT)

    def script(skill, file_name):
        return root / skill / "scripts" / file_name

    scripts = {
        _REQUIREMENTS_REVIEW: script(_REQUIREMENTS_REVIEW, "check_report.py"),
        _SKILL.name: _SCRIPTS / "check_release_readiness.py",
        _TEST_CASE_REVIEW: script(_TEST_CASE_REVIEW, "check_case_review.py"),
    }
    (tmp_path / "report.md").write_text("A one-line report\n", encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    lines = {}
    for name, script in scripts.items():
        done = subprocess.run(
            [sys.executable, "-B", str(script), "--mode", "structure", "report.md"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        lines[name] = done.stderr.strip()
    scan = "vocabulary: vocabulary.json, from the file beside the script"
    assert lines == dict.fromkeys(scripts, f"read: report.md, 1 lines; {scan}"), lines


_HASH_LINE = re.compile(r"hash:[0-9a-f]{12}")


def test_requirements_reviews_hash_prints_a_marker_the_sources_table_accepts(
    tmp_path, capsys
):
    """The skill prints requirements-review's --hash for a file: source's marker. Run it,
    fired first with a planted wrong option, and put its line in a Sources row."""
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT)
    script = root / _REQUIREMENTS_REVIEW / "scripts" / "check_report.py"
    hashed = _write(tmp_path, "# A release profile\n", "profile.md")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

    def run(option):
        done = subprocess.run(
            [sys.executable, "-B", str(script), option, str(hashed)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        return done.returncode, done.stdout.splitlines()

    code, lines = run("--hashes")
    assert code != 0 and not any(_HASH_LINE.fullmatch(line) for line in lines), (
        "the plant: a wrong option prints no marker",
        code,
        lines,
    )
    code, lines = run("--hash")
    assert code == 0 and len(lines) == 1 and _HASH_LINE.fullmatch(lines[0]), (
        code,
        lines,
    )
    text = _plant(_example(), "| hash:5d41a9c07e2b |", f"| {lines[0]} |")
    exit_code, out = _check(capsys, _write(tmp_path, text))
    assert exit_code == 0 and "problems: 0" in out, out


# --- The link test --------------------------------------------------------------------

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
    """A heading's slug as a code host makes one (test-case-review's link test)."""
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
                if not _SCHEME.match(match.group(2)):
                    found.append((path, number, match.group(2)))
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
    copy = tmp_path / "release-readiness"
    (copy / "references").mkdir(parents=True)
    for path in _markdown_files(_SKILL):
        shutil.copy(path, copy / path.relative_to(_SKILL))
    return copy


def test_the_link_test_fires_at_a_wrong_fragment_and_a_missing_file(tmp_path):
    copy = _planted_skill(tmp_path)
    contract = copy / "references" / _CONTRACT
    plants = "\n[planted fragment](report-format.md#no-such-heading)\n[planted file](no-such-file.md#anchors)\n"
    contract.write_text(contract.read_text(encoding="utf-8") + plants, encoding="utf-8")
    problems, _resolved = _link_problems(copy, None)
    assert any("report-format.md#no-such-heading: no heading" in p for p in problems), (
        problems
    )
    assert any(
        "no-such-file.md#anchors: the file does not exist" in p for p in problems
    ), problems
    root = _skills_root()
    if root is not None:
        cross = "\n[planted sibling](../../test-case-review/references/checker.md#no-such-heading)\n"
        contract.write_text(
            contract.read_text(encoding="utf-8") + cross, encoding="utf-8"
        )
        problems, _resolved = _link_problems(copy, root)
        assert any(
            "test-case-review/references/checker.md#no-such-heading: no heading" in p
            for p in problems
        ), problems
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
    `[text](target)` in a span as a link. Fired first at a planted span; then the skill's
    spans are read, and the number read is the scan surface."""
    copy = _planted_skill(tmp_path)
    contract = copy / "references" / _CONTRACT
    before = [text for _p, _n, text in _code_spans(copy) if "](" in text]
    contract.write_text(
        contract.read_text(encoding="utf-8")
        + "\nA planted span: `[text](<path>.md#<fragment>)`.\n",
        encoding="utf-8",
    )
    after = [text for _p, _n, text in _code_spans(copy) if "](" in text]
    assert after == [*before, "[text](<path>.md#<fragment>)"], (before, after)
    spans = _code_spans(_SKILL)
    found = [f"{p.name}:{n}: {text}" for p, n, text in spans if "](" in text]
    assert spans and found == [], f"{len(spans)} code spans read: {found}"


def test_every_link_within_the_skill_resolves():
    links, _plain = _links(_SKILL)
    results = [_resolve(_SKILL, link, None) for link in links]
    inside = [why for why in results if why != "unavailable"]
    problems = [why for why in inside if why is not None]
    assert inside, "no link within the skill was read"
    assert problems == [], f"{len(inside)} links within the skill read: {problems}"


def test_every_link_resolves_as_installed():
    root = _skills_root()
    if root is None:
        pytest.skip(_NO_LAYOUT + ", nor a link into a sibling skill resolved")
    problems, resolved = _link_problems(_SKILL, root)
    _found, plain = _links(_SKILL)
    fragments = [link for link in resolved if ".md#" in link[2]]
    assert problems == [], problems
    assert len(fragments) == plain > 0, (len(fragments), plain)
