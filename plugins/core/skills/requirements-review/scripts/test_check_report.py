"""Tests for check_report.py, the requirements-review report checker.

Every test writes real files under tmp_path and drives the script's main() or one of its
functions, with the script loaded by path. Nothing is mocked and nothing in the code under
test is monkeypatched; the tests that need a working directory set it, an input the checker reads.
One test runs the checker in a child process that simulates Windows' text layer, replacing
one library function there and nothing in the checker.
The reference tests read the example report, its Source check, its table example and its
fill-in template from references/report-format.md, and the printed lines of both modes and
the export from references/checker.md, so the grammar's own examples stay in step with the
checker.
Each structure rule and C4 is fired at a planted copy of that example; the gate checks and
the other conditions are fired at planted copies of it or of _VALID, a second report that
adds a person's finding and an image anchor. The parity test compares every marked
vocabulary table in references/ with vocabulary.json, and fires at a planted extra key
before it reads the real files.

Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_check_report.py"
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
_REFERENCES = Path(__file__).resolve().parent.parent / "references"
_VOCABULARY = _SCRIPTS / "vocabulary.json"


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


checker = _load("check_report")

_VALID = """\
# Requirements review: ticket:ABC-777

<!--
A fill-in hint for the person; the checker ignores it.
### P-9 | completeness | major | a template heading the checker must not see
-->

## Review

- **Item:** ticket:ABC-777
- **Slug:** bulk-export
- **Date:** 2026-12-01
- **Level:** story
- **Change type:** back-end, integration
- **Critical steps:** indirect: Nightly export, step 1
- **Next activity:** test-design
- **Findings declared:** 4

## Sources

| Id | Reference | Tier | Version read | Read | Notes |
|---|---|---|---|---|---|
| S-1 | ticket:ABC-777 | main | rev:41 | full | |
| S-2 | page:https://docs.example/pages/export-rules | page | rev:7 | full | |
| S-3 | verbal:analyst, 2026-11-30, relayed by tester | verbal | none | relayed | the file name pattern was agreed |
| S-4 | file:docs/export-preview.png | given | hash:0123456789ab | full | |

## Source notes

- none

## Probe

- **State:** merged
- **Reader:** a fresh sub-agent with an explicit model
- **Paths probed:** export of one account; export over the row limit
- **Discarded:** none

## Findings

### F-1 | testability | blocker | The export time has no bound
- **Source:** S-1 criterion 2
- **Anchor:** quote
- **Quote:** S-1: "the export finishes quickly" [unique]
- **Problem:** The criterion gives no time a test could compare against.
- **Reason:** test design cannot write a pass criterion.
- **Blocks:** test design: no expected duration exists for the export.
- **Step:** Nightly export, step 1
- **Form:** question
- **Ask:** Within how many minutes must an export of how many rows finish?
- **Addressee:** analyst
- **Destination:** ticket:ABC-777
- **Provenance:** both
- **Decision:**

### F-2 | completeness | major | Empty accounts are not covered
- **Source:** S-1 acceptance criteria; S-2 section "Limits"
- **Anchor:** absent
- **Belongs:** S-1, after criterion 3
- **Problem:** No source says what an export of an account with no rows produces.
- **Reason:** support would not know whether an empty file is an error.
- **Form:** proposal
- **Ask:** What does the export produce for an account with no rows?
- **Proposal:** One option is a file with the header row only.
- **Addressee:** analyst
- **Destination:** ticket:ABC-777, page:https://docs.example/pages/export-rules
- **Provenance:** probe
- **Decision:**

### F-3 | consistency | minor | The preview shows a column the page leaves out
- **Source:** S-4 the header row; S-2 section "Columns"
- **Anchor:** image
- **Quote:** S-2: "five columns" [unique]
- **Image:** S-4, the header row of the preview table, sixth column
- **Problem:** The preview shows six columns where the page lists five.
- **Reason:** design and test design would expect different files.
- **Form:** question
- **Ask:** Is the sixth column in the preview meant to be exported?
- **Addressee:** designer
- **Destination:** page:https://docs.example/pages/export-rules
- **Provenance:** review
- **Decision:**

### F-4 | exposure | major | A page section holds an end user's address
- **Source:** S-2 section "Sample data"
- **Anchor:** section
- **Problem:** The section holds a postal address of an end user.
- **Reason:** anyone who can open the page can read it.
- **Form:** issue
- **Ask:** Please remove it from the page.
- **Addressee:** source-owner
- **Destination:** discussion
- **Provenance:** review
- **Decision:**

### P-1 | currency | minor | The agreed file name is not in the criteria
- **Source:** S-3 the agreement; S-1 criterion 4
- **Anchor:** relayed
- **Problem:** The file name pattern agreed in a call is not written in the criteria.
- **Reason:** development would pick its own pattern.
- **Form:** question
- **Ask:** Can the agreed file name pattern be written into criterion 4?
- **Addressee:** product-owner
- **Destination:** ticket:ABC-777
- **Provenance:** person
- **Decision:**

## Not checked

- none

## Corrections

- none

## Done well

- Criterion 1 names the actor, the trigger and the result.
"""

_SOURCE_CHECK = """\
## Source check

- **Checked:** 2026-12-02 09:00
- **Choice:** continue
- S-1: unchanged
- S-2: unchanged
- S-3: not-rechecked, an agreement cannot be read again
- S-4: changed, hash:ba9876543210

"""

_ALL_IDS = ("F-1", "F-2", "F-3", "F-4", "P-1")
_FINDING_KEYS = {
    "id", "criterion", "severity", "title", "form", "addressee", "provenance", "sources",
    "anchor", "problem", "readings", "table", "reason", "blocks", "step", "ask", "proposal",
    "rewrite", "note", "placement", "inline_quote", "source_changed", "not_rechecked",
}  # fmt: skip
_EXPORT_KEYS = {
    "format", "report", "item", "slug", "date", "checked", "choice", "verdict", "counts",
    "sources", "destinations", "agenda", "nothing_to_export",
}  # fmt: skip


def _plant(text, old, new):
    """Replace text that must occur exactly once, so a vanished target fails loudly."""
    assert text.count(old) == 1, f"plant target occurs {text.count(old)} times: {old!r}"
    return text.replace(old, new)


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


def _gate_report(decisions):
    text = _plant(_VALID, "## Done well", _SOURCE_CHECK + "## Done well")
    return _decide(text, decisions)


def _write(tmp_path, text, name="report.md"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _check(capsys, report, mode="structure", *extra):
    code = checker.main(["--mode", mode, *extra, str(report)])
    return code, capsys.readouterr().out


def _gate(capsys, tmp_path, text, *extra):
    export = tmp_path / "export.json"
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


def _zero_report(text, declared):
    """The report with every finding removed and the probe cut to did-not-run."""
    head, rest = text.split("## Probe\n", 1)
    _probe, rest = rest.split("## Findings\n", 1)
    _findings, tail = rest.split("## Not checked\n", 1)
    probe = (
        "\n- **State:** did-not-run\n- **Reader:** none available\n"
        "- **Why not:** the person declined the probe\n\n"
    )
    zero = f"{head}## Probe\n{probe}## Findings\n\n## Not checked\n{tail}"
    return _plant(
        zero, f"- **Findings declared:** {declared}", "- **Findings declared:** 0"
    )


def test_the_valid_report_passes_structure_mode(tmp_path, capsys):
    code, out = _check(capsys, _write(tmp_path, _VALID))
    assert code == 0, out
    assert "findings: declared 4, parsed 4, person 1" in out
    assert "severity: blocker 1, major 2, minor 2" in out
    assert "state: undecided 5, declined 0, open 0, answered 0" in out
    assert "verdict (provisional): not-ready (F-1 blocks)" in out
    assert "not checked: none" in out
    assert out.rstrip().endswith("problems: 0")


def test_the_valid_report_passes_gate_mode_and_exports_the_expected_shape(
    tmp_path, capsys
):
    text = _gate_report(dict.fromkeys(_ALL_IDS, "approve"))
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    assert f"export: {export_path}" in out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert set(export) == _EXPORT_KEYS
    assert (export["item"], export["slug"], export["checked"]) == (
        "ticket:ABC-777",
        "bulk-export",
        "2026-12-02 09:00",
    )
    assert export["verdict"]["key"] == "not-ready" and export["verdict"][
        "blocking"
    ] == ["F-1"]
    assert export["counts"]["severity"] == {"blocker": 1, "major": 2, "minor": 2}
    assert [s["recheck"] for s in export["sources"]] == [
        "unchanged",
        "unchanged",
        "not-rechecked",
        "changed",
    ]
    ticket, page = export["destinations"]
    assert ticket["destination"] == "ticket:ABC-777" and ticket["kind"] == "ticket"
    assert [f["id"] for f in ticket["findings"]] == ["F-1", "F-2", "P-1"]
    assert (ticket["total"], ticket["blocking"]) == (3, 1)
    assert ticket["reviewed_against"] == ["S-1", "S-2", "S-3"]
    assert {f["placement"] for f in ticket["findings"]} == {"whole-item"}
    assert [(f["id"], f["placement"], f["inline_quote"]) for f in page["findings"]] == [
        ("F-2", "whole-item", None),
        ("F-3", "inline", 0),
    ]
    assert page["reviewed_against"] == ["S-1", "S-2", "S-4"]
    assert page["findings"][1]["source_changed"] is True
    # P-1 cites the agreement S-3, which has no later version to compare, so no flag.
    assert ticket["findings"][2]["not_rechecked"] is False
    assert [(f["id"], f["placement"]) for f in export["agenda"]] == [("F-4", "agenda")]
    every = [*ticket["findings"], *page["findings"], *export["agenda"]]
    assert all(set(f) == _FINDING_KEYS for f in every)
    assert all("decision" not in f and "answer" not in f for f in every)
    assert export["nothing_to_export"] is False


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        (
            "### F-1 | testability |",
            "### F-1 | clarity |",
            "criterion 'clarity' is not a criteria key",
        ),
        (
            "### F-3 | consistency | minor",
            "### F-3 | consistency | trivial",
            "severity 'trivial'",
        ),
        ("### F-3 | consistency", "### F-2 | consistency", "F-2: the id appears twice"),
        (
            '- **Quote:** S-1: "the export finishes quickly" [unique]\n',
            "",
            "F-1: Quote is missing",
        ),
        ("- **Belongs:** S-1, after criterion 3\n", "", "F-2: Belongs is missing"),
        (
            "- **Image:** S-4, the header row of the preview table, sixth column\n",
            "",
            "F-3: Image is missing",
        ),
        (
            "- **Source:** S-3 the agreement; S-1 criterion 4",
            "- **Source:** S-1 criterion 4",
            "P-1: the anchor relayed needs a Source entry citing a verbal row",
        ),
        ('- **Source:** S-2 section "Sample data"\n', "", "F-4: Source is missing"),
        (
            "- **Destination:** ticket:ABC-777\n- **Provenance:** both",
            "- **Destination:** ticket:ABC 777\n- **Provenance:** both",
            "Destination 'ticket:ABC 777' is not discussion",
        ),
        (
            "- **Destination:** discussion",
            "- **Destination:** discussion, page:https://docs.example/pages/export-rules",
            "F-4: an exposure finding goes to discussion alone",
        ),
        (
            "- **Provenance:** person\n- **Decision:**\n",
            "- **Provenance:** person\n- **Decision**:\n",
            "P-1: not a field line: - **Decision**:",
        ),
        (
            "- **State:** merged",
            "- **State:** no-gaps\n- **Control:** reported",
            "no-gaps allows no finding with provenance probe or both",
        ),
        (
            "- **Image:** S-4, the header row of the preview table, sixth column",
            "- **Image:** the header row of the preview table, sixth column",
            "F-3: Image does not start with the S- id of the source that holds the image",
        ),
        (
            "- **Image:** S-4, the header row",
            "- **Image:** S-1, the header row",
            "F-3: the image's source S-1 is not cited in Source",
        ),
    ],
    ids=[
        "unknown-criterion",
        "unknown-severity",
        "duplicate-id",
        "quote-anchor-without-quote",
        "absent-anchor-without-belongs",
        "image-anchor-without-image",
        "relayed-anchor-without-verbal-source",
        "section-anchor-without-source",
        "destination-with-whitespace",
        "exposure-with-a-page-destination",
        "colon-outside-the-bold",
        "probe-state-disagrees-with-provenance",
        "image-without-its-source-id",
        "image-source-not-cited",
    ],
)
def test_each_structure_failure_fires_on_a_planted_report(
    tmp_path, capsys, old, new, fragment
):
    code, out = _check(capsys, _write(tmp_path, _plant(_VALID, old, new)))
    assert code == 1, out
    assert fragment in out, out


def test_a_problem_names_its_line(tmp_path, capsys):
    text = _decide(_VALID, {"F-3": "approved"})
    code, out = _check(capsys, _write(tmp_path, text))
    number = _line_of(text, "- **Decision:** approved")
    assert code == 1
    assert (
        f"problem: line {number}: F-3: Decision 'approved' is not a decisions key"
        in out
    )


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        (_SOURCE_CHECK, "", "the section is required once a finding is approved"),
        ("- S-2: unchanged\n", "", "no item for S-2"),
        (
            "- **Choice:** continue\n",
            "",
            "Choice is required: F-3 cites a source checked changed or read-failed",
        ),
        (
            "- **Choice:** continue",
            "- **Choice:** review-again",
            "Choice is review-again",
        ),
        (
            '"the export finishes quickly" [unique]',
            '"the export finishes quickly" [missing]',
            "F-1: the quote in S-1 is missing, and the Source check does not say S-1 "
            "changed: fix the quote (its decision is then cleared and the person decides "
            "it again) or ask the person to decline it",
        ),
    ],
    ids=[
        "G2-no-source-check",
        "G2-row-missing",
        "G3-no-choice",
        "G3-review-again",
        "G4",
    ],
)
def test_each_gate_check_fires_on_a_planted_report(
    tmp_path, capsys, old, new, fragment
):
    text = _plant(_gate_report(dict.fromkeys(_ALL_IDS, "approve")), old, new)
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 1, out
    assert fragment in out, out
    assert "export: not written" in out and not export_path.exists()


def test_an_undecided_finding_fails_the_gate_and_is_named(tmp_path, capsys):
    decisions = dict.fromkeys(_ALL_IDS, "approve")
    del decisions["F-2"]
    code, out, export_path = _gate(capsys, tmp_path, _gate_report(decisions))
    assert code == 1, out
    assert "Findings: undecided: F-2" in out
    assert "export: not written" in out
    assert not export_path.exists()
    code, out = _check(capsys, _write(tmp_path, _gate_report(decisions)))
    assert code == 0, "structure mode allows empty decisions"


@pytest.mark.parametrize(
    ("old", "new", "condition"),
    [
        ("- **Findings declared:** 4", "- **Findings declared:** 5", "C5"),
        ("- **Findings declared:** 4", "- **Findings declared:** four", "C4"),
        ("## Not checked", "### F-5 - completeness - minor\n\n## Not checked", "C6"),
        (
            "## Corrections\n\n- none",
            "## Corrections\n\n### F-6 | completeness | minor",
            "C6",
        ),
        ("## Done well", "## Corrections\n\n- none\n\n## Done well", "C7"),
    ],
    ids=[
        "declared-differs",
        "declared-not-a-number",
        "malformed-heading",
        "misplaced-heading",
        "repeated-section",
    ],
)
def test_cannot_measure_conditions_exit_2(tmp_path, capsys, old, new, condition):
    code, out = _check(capsys, _write(tmp_path, _plant(_VALID, old, new)))
    assert code == 2, out
    assert out.startswith(f"cannot measure: {condition}"), out


def test_a_finding_heading_inside_a_fence_is_ignored(tmp_path, capsys):
    fenced = "## Findings\n\n```text\n### F-9 | completeness | major | inside a fence\n```\n\n### F-1"
    text = _plant(_VALID, "## Findings\n\n### F-1", fenced)
    text = _plant(
        text, "## Done well\n", "## Done well\n\n~~~~\n## F-8 heading-like line\n~~~~\n"
    )
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    bare = text.replace("```text\n", "").replace("```\n", "").replace("~~~~\n", "")
    code, out = _check(capsys, _write(tmp_path, bare))
    assert code == 2, "the control: the same headings outside a fence must be seen"
    assert "cannot measure: C5" in out and "F-8 heading-like line" in out


def test_an_html_comment_is_ignored(tmp_path, capsys):
    hidden = "<!-- - **Bogus:** a hint\n### F-9 | completeness | major | hidden -->\n"
    anchor = "- **Reason:** support would not know whether an empty file is an error.\n"
    text = _plant(_VALID, anchor, anchor + hidden)
    text = _decide(text, {"F-1": "<!-- approve or decline -->"})
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert "state: undecided 5" in out
    bare = text.replace("<!-- ", "").replace(" -->", "")
    code, out = _check(capsys, _write(tmp_path, bare))
    assert code == 2, "the control: the same lines outside a comment must be seen"
    assert "unknown field 'Bogus'" in out and "cannot measure: C5" in out


def test_declared_zero_and_parsed_zero_is_clean_with_nothing_to_export(
    tmp_path, capsys
):
    code, out = _check(capsys, _write(tmp_path, _zero_report(_VALID, 4)))
    assert code == 0, out
    assert "findings: declared 0, parsed 0, person 0" in out
    assert "probe: probe did not run: the person declined the probe" in out
    code, out, export_path = _gate(capsys, tmp_path, _zero_report(_VALID, 4))
    assert code == 0, out
    assert out.rstrip().endswith("export: nothing to export")
    assert "verdict: ready (no finding; everything listed was checked)" in out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    assert export["nothing_to_export"] is True
    assert (export["destinations"], export["agenda"]) == ([], [])


@pytest.mark.parametrize("kind", ["missing", "directory", "not-utf8"])
def test_an_unreadable_report_is_cannot_measure(tmp_path, capsys, kind):
    target = tmp_path / "report.md"
    if kind == "directory":
        target.mkdir()
    elif kind == "not-utf8":
        target.write_bytes(_VALID.encode("utf-8") + b"\xff\xfe broken")
    code, out = _check(capsys, target)
    assert code == 2, out
    assert out.startswith("cannot measure: C2"), out


def _vocabulary_copy(tmp_path, change):
    data = json.loads(_VOCABULARY.read_text(encoding="utf-8"))
    change(data["vocabularies"])
    path = tmp_path / "vocabulary.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


_BREAKS = {
    "vocabulary-removed": lambda v: v.pop("tiers"),
    "vocabulary-empty": lambda v: v.update(roles=[]),
    "key-twice": lambda v: v["criteria"].append(dict(v["criteria"][0])),
    "entry-without-key": lambda v: v["forms"].append({"label": "No key"}),
    "bad-settled-by": lambda v: v["criteria"][0].update(settled_by="nobody"),
    "takes-value-missing": lambda v: v["destinations"][0].pop("takes_value"),
    "prefix-missing": lambda v: v["id_prefixes"][0].pop("prefix"),
    "named-key-missing": lambda v: v.update(
        destinations=[d for d in v["destinations"] if d["key"] != "discussion"]
    ),
    "next-activities-removed": lambda v: v.pop("next_activities"),
}


@pytest.mark.parametrize("name", sorted(_BREAKS))
def test_a_broken_vocabulary_is_cannot_measure(tmp_path, capsys, name):
    vocabulary = _vocabulary_copy(tmp_path, _BREAKS[name])
    report = _write(tmp_path, _VALID)
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 2, out
    assert out.startswith("cannot measure: C3"), out


@pytest.mark.parametrize("content", ["{not json", '{"format": 1}'])
def test_an_unparsable_vocabulary_is_cannot_measure(tmp_path, capsys, content):
    vocabulary = tmp_path / "vocabulary.json"
    vocabulary.write_text(content, encoding="utf-8")
    code, out = _check(
        capsys, _write(tmp_path, _VALID), "structure", "--vocabulary", str(vocabulary)
    )
    assert code == 2 and out.startswith("cannot measure: C3"), out


def test_the_vocabulary_file_is_what_decides_a_key(tmp_path, capsys):
    """The control for the vocabulary tests: an added key turns a problem into a pass."""
    text = _plant(_VALID, "### F-1 | testability |", "### F-1 | clarity |")
    report = _write(tmp_path, text)
    assert _check(capsys, report)[0] == 1
    extra = {"key": "clarity", "label": "Clarity", "settled_by": "text"}
    vocabulary = _vocabulary_copy(tmp_path, lambda v: v["criteria"].append(extra))
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 0, out


@pytest.mark.parametrize(
    "argv",
    [
        ["--mode", "gate", "report.md"],
        ["--mode", "structure", "--export", "out.json", "report.md"],
        ["--mode", "audit", "report.md"],
        ["--mode", "structure"],
        ["report.md"],
        ["--mode", "gate", "--export", "report.md", "report.md"],
        ["--hash", "spec.txt", "--mode", "structure"],
        ["--hash", "spec.txt", "report.md"],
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
    ],
)
def test_a_wrong_invocation_is_cannot_measure(capsys, argv):
    code = checker.main(argv)
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C1"), out


def test_a_second_blocker_is_named_in_report_order(tmp_path, capsys):
    text = _plant(
        _VALID, "### F-2 | completeness | major", "### F-2 | completeness | blocker"
    )
    reason = "- **Reason:** support would not know whether an empty file is an error.\n"
    text = _plant(
        text,
        reason,
        reason + "- **Blocks:** test design: no rule exists for an empty account.\n",
    )
    code, out, _export = _gate(capsys, tmp_path, _gate_report_from(text, "approve"))
    assert code == 0, out
    assert "verdict: not-ready (F-1, F-2 block)" in out


def _gate_report_from(text, decision):
    text = _plant(text, "## Done well", _SOURCE_CHECK + "## Done well")
    return _decide(text, dict.fromkeys(_ALL_IDS, decision))


@pytest.mark.parametrize(
    ("decisions", "not_checked", "verdict"),
    [
        ({"F-1": "approve"}, "- none", "verdict: not-ready (F-1 blocks)"),
        (
            {
                "F-1": "decline",
                "F-2": "approve",
                "F-3": "approve",
                "F-4": "approve",
                "P-1": "approve",
            },
            "- none",
            "verdict: ready-with-questions (4 counted, none blocks)",
        ),
        (
            dict.fromkeys(_ALL_IDS, "decline"),
            "- the failure sweep for the import side: out of scope by the person's ruling",
            "verdict: unconfirmed (no finding; see not checked)",
        ),
        (
            dict.fromkeys(_ALL_IDS, "decline"),
            "- none",
            "verdict: ready (no finding; everything listed was checked)",
        ),
    ],
    ids=[
        "approved-blocker",
        "no-blocker",
        "nothing-counted-something-unchecked",
        "nothing-counted",
    ],
)
def test_the_verdict_is_derived_as_the_grammar_says(
    tmp_path, capsys, decisions, not_checked, verdict
):
    decided = dict.fromkeys(_ALL_IDS, "decline") | decisions
    text = _plant(
        _gate_report(decided),
        "## Not checked\n\n- none",
        f"## Not checked\n\n{not_checked}",
    )
    code, out, _export = _gate(capsys, tmp_path, text)
    assert code == 0, out
    assert verdict in out, out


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


def _reference_example():
    return _reference(_FORMAT, "markdown", "# Requirements review")


def _reference_with_check():
    """The example with report-format.md's Source check, every decision still empty."""
    return _plant(
        _reference_example(),
        "## Done well",
        _reference(_FORMAT, "markdown", "## Source check") + "\n## Done well",
    )


def _reference_gate_report():
    text = _reference_with_check()
    decisions = {
        "F-1": "decline",
        "F-2": "approve",
        "F-3": "decline",
        "F-4": "decline",
        "F-5": "approve",
    }
    return _decide(text, decisions)


def test_the_reference_example_prints_the_lines_checker_md_shows(tmp_path, capsys):
    code, out = _check(capsys, _write(tmp_path, _reference_example()))
    assert code == 0, out
    assert out == _reference(_CONTRACT, "text", "mode: structure")


# Where the example's report and export file sit, from the project root.
_EXAMPLE_REPORT = ".specs/partial-renewals/reviews/requirements-review-2026-12-02.md"
_EXAMPLE_EXPORT = (
    ".specs/partial-renewals/reviews/requirements-review-2026-12-02-export.json"
)


def _example_gate_run(tmp_path, capsys, monkeypatch, report_argument=None):
    """The example's gate run from the project root, tmp_path, with relative paths unless
    another report argument is given. The working directory is an input the checker
    reads; chdir sets that process state and replaces no function."""
    report = tmp_path / _EXAMPLE_REPORT
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(_reference_gate_report(), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    argv = ["--mode", "gate", "--export", _EXAMPLE_EXPORT]
    code = checker.main([*argv, report_argument or _EXAMPLE_REPORT])
    return code, capsys.readouterr().out, tmp_path / _EXAMPLE_EXPORT


def test_the_reference_gate_run_prints_and_exports_what_checker_md_shows(
    tmp_path, capsys, monkeypatch
):
    code, out, export_path = _example_gate_run(tmp_path, capsys, monkeypatch)
    assert code == 0, out
    assert out == _reference(_CONTRACT, "text", "mode: gate")
    produced = json.loads(export_path.read_text(encoding="utf-8"))
    assert produced == json.loads(_reference(_CONTRACT, "json", "{"))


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
    argv = ["--mode", "gate", "--export", str(export_path), full]
    code = checker.main(argv)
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
    report.write_text(_reference_gate_report(), encoding="utf-8")
    export = tmp_path / _EXAMPLE_EXPORT
    script = str(_SCRIPTS / "check_report.py")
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


def _without_finding(text, finding_id):
    chunks = re.split(r"(?m)^(?=### [FP]-\d|## )", text)
    kept = [chunk for chunk in chunks if not chunk.startswith(f"### {finding_id} ")]
    assert len(kept) == len(chunks) - 1
    return "".join(kept)


def test_the_reference_planted_reports_give_their_known_answers(tmp_path, capsys):
    example = _reference_example()
    code, out = _check(capsys, _write(tmp_path, _without_finding(example, "F-4")))
    assert code == 2 and "cannot measure: C5" in out, out
    dashed = _plant(
        example, "## Not checked", "### F-6 - completeness - minor\n\n## Not checked"
    )
    code, out = _check(capsys, _write(tmp_path, dashed))
    assert code == 2 and "cannot measure: C6" in out, out
    three = re.sub(r"(?m)^- \*\*Readings:\*\*.*\n", "", example, count=1)
    three = _plant(three, "### F-1 | consistency |", "### F-1 | correctness |")
    three = _plant(
        three,
        "- **Destination:** discussion",
        "- **Destination:** discussion, "
        "page:https://portal.example/pages/renewal-rules",
    )
    code, out = _check(capsys, _write(tmp_path, three))
    assert code == 1, out
    assert "problems: 3" in out, out


def test_the_reference_gate_plants_give_their_known_answers(tmp_path, capsys):
    decisions = {"F-1": "approve", "F-2": "approve", "F-4": "approve", "F-5": "approve"}
    code, out, export_path = _gate(
        capsys, tmp_path, _decide(_reference_with_check(), decisions)
    )
    assert code == 1, out
    assert "problems: 1" in out and "Findings: undecided: F-3" in out, out
    assert not export_path.exists()
    zero = _zero_report(_reference_example(), 5)
    code, out = _check(capsys, _write(tmp_path, zero))
    assert code == 0, out
    assert "findings: declared 0, parsed 0, person 0" in out
    code, out, export_path = _gate(capsys, tmp_path, zero)
    assert code == 0, out
    assert "verdict: unconfirmed (no finding; see not checked)" in out.split("\n")
    assert out.rstrip().endswith("export: nothing to export")
    assert json.loads(export_path.read_text(encoding="utf-8"))["nothing_to_export"]


_EXAMPLE = "example"
_WITH_CHECK = "example with its Source check"

# One planted change per rule on the example in report-format.md: the case id, the base, the
# text replaced (a compiled pattern replaces every match), its replacement, the exit code, and
# the text the printed problem or condition must hold.
# fmt: off
_RULE_PLANTS = [
    ("R1-required-section-missing", _EXAMPLE, "## Corrections\n\n- none\n\n", "", 1, "Corrections: the required section is missing"),
    ("R2-field-missing", _EXAMPLE, "- **Level:** story\n", "", 1, "Review: the field Level is missing"),
    ("R2-field-twice", _EXAMPLE, "- **Level:** story\n", "- **Level:** story\n- **Level:** epic\n", 1, "Review: the field 'Level' appears twice"),
    ("R2-field-empty", _EXAMPLE, "- **Slug:** partial-renewals", "- **Slug:**", 1, "Review: the field Slug is empty"),
    ("R2-unknown-field", _EXAMPLE, "- **Findings declared:** 5", "- **Findings declared:** 5\n- **Owner:** analyst", 1, "Review: unknown field 'Owner'"),
    ("R2-list-item", _EXAMPLE, "- **Findings declared:** 5", "- **Findings declared:** 5\n- a loose list item", 1, "Review: not a field line: - a loose list item"),
    ("R2-slug-with-whitespace", _EXAMPLE, "- **Slug:** partial-renewals", "- **Slug:** partial renewals", 1, "Review: Slug holds whitespace"),
    ("R2-date-not-a-date", _EXAMPLE, "- **Date:** 2026-12-02", "- **Date:** 02.12.2026", 1, "Review: Date '02.12.2026' is not a YYYY-MM-DD date"),
    ("R2-level-not-a-key", _EXAMPLE, "- **Level:** story", "- **Level:** saga", 1, "Review: Level 'saga' is not a levels key"),
    ("R2-change-type-not-a-key", _EXAMPLE, "- **Change type:** back-end, user-interface", "- **Change type:** back-end, ui", 1, "Review: Change type 'ui' is not a change_types key"),
    ("R2-change-type-twice", _EXAMPLE, "- **Change type:** back-end, user-interface", "- **Change type:** back-end, back-end", 1, "Review: Change type 'back-end' appears twice"),
    ("R2-critical-steps-entry", _EXAMPLE, "direct: Renewal request, step 2", "direct: Renewal request, step 2; sideways: Renewal list", 1, "Review: Critical steps entry 'sideways: Renewal list' is not '<touch>: <step>'"),
    ("R2-next-activity-missing", _EXAMPLE, "- **Next activity:** test-design\n", "", 1, "Review: the field Next activity is missing"),
    ("R2-next-activity-not-a-key", _EXAMPLE, "- **Next activity:** test-design", "- **Next activity:** brainstorm", 1, "Review: Next activity 'brainstorm' is not a next_activities key"),
    ("R3-header-cells", _EXAMPLE, "| Version read |", "| Version |", 1, "Sources: the header cells are not: Id, Reference, Tier, Version read, Read, Notes"),
    ("R3-no-delimiter-row", _EXAMPLE, "|---|---|---|---|---|---|\n", "", 1, "Sources: the header is not followed by a delimiter row"),
    ("R3-row-cells", _EXAMPLE, "| rev:12 | full | |", "| rev:12 | full |", 1, "Sources: a row has 5 cells, not 6"),
    ("R3-no-leading-pipes", _EXAMPLE, re.compile(r"(?m)^\|"), "", 1, "Sources: no table: each line of the table must begin with | in the first column"),
    ("R3-id-from-1", _EXAMPLE, "| S-2 | ticket:ABC-100 |", "| S-0 | ticket:ABC-100 |", 1, "Sources: Id 'S-0' is not a source id"),
    ("R3-id-twice", _EXAMPLE, "| S-2 | ticket:ABC-100 |", "| S-1 | ticket:ABC-100 |", 1, "S-1: the id appears twice"),
    ("R3-reference-kind", _EXAMPLE, "| S-2 | ticket:ABC-100 |", "| S-2 | issue:ABC-100 |", 1, "S-2: Reference 'issue:ABC-100' is not '<kind>:<value>'"),
    ("R3-tier-not-a-key", _EXAMPLE, "| ticket:ABC-100 | parent |", "| ticket:ABC-100 | ancestor |", 1, "S-2: Tier 'ancestor' is not a tiers key"),
    ("R3-read-not-a-key", _EXAMPLE, "| rev:12 | full |", "| rev:12 | complete |", 1, "S-3: Read 'complete' is not a read_statuses key"),
    ("R3-version-not-a-marker", _EXAMPLE, "| main | updated:2026-12-01T09:40Z |", "| main | stamp:12 |", 1, "S-1: Version read 'stamp:12' is not '<marker>:<value>'"),
    ("R3-none-for-a-read-ticket", _EXAMPLE, "| parent | updated:2026-11-20T14:02Z |", "| parent | none |", 1, "S-2: Version read 'none' is allowed only for a paste"),
    ("R3-notes-required", _EXAMPLE, "| partial | scope section only, as the tier says |", "| partial | |", 1, "S-2: Notes is required when Read is partial"),
    ("R3-verbal-pairing", _EXAMPLE, "relayed by tester | verbal |", "relayed by tester | given |", 1, "S-4: the kind verbal, the tier verbal and the Read status relayed go together"),
    ("R3-two-main-rows", _EXAMPLE, "| ticket:ABC-100 | parent |", "| ticket:ABC-100 | main |", 1, "Sources: 2 rows have the tier main, not 1"),
    ("R3-image-row", _EXAMPLE, "| page | none | could-not-read |", "| image | none | could-not-read |", 1, "S-5: an image is never a row of its own"),
    ("R3-item-differs-from-main", _EXAMPLE, "- **Item:** ticket:ABC-123", "- **Item:** ticket:ABC-124", 1, "Review: Item differs from the Reference of the main row"),
    ("R4-note-without-id", _EXAMPLE, "- S-1, comment of 2026-11-30:", "- comment of 2026-11-30:", 1, "Source notes: the item does not start with a source id"),
    ("R4-note-unknown-id", _EXAMPLE, "- S-1, comment of 2026-11-30:", "- S-9, comment of 2026-11-30:", 1, "Source notes: S-9 is not in Sources"),
    ("R5-state-not-a-key", _EXAMPLE, "- **State:** merged", "- **State:** blended", 1, "Probe: State 'blended' is not a probe_states key"),
    ("R5-reader-missing", _EXAMPLE, "- **Reader:** a fresh sub-agent with an explicit model\n", "", 1, "Probe: Reader is missing or empty"),
    ("R5-field-required", _EXAMPLE, re.compile(r"(?m)^- \*\*Paths probed:\*\* .*\n"), "", 1, "Probe: Paths probed is required when State is merged"),
    ("R5-control-outside-no-gaps", _EXAMPLE, "- **State:** merged", "- **State:** merged\n- **Control:** reported", 1, "Probe: Control is not allowed when State is merged"),
    ("R5-unknown-field", _EXAMPLE, "- **State:** merged", "- **State:** merged\n- **Runner:** a tester", 1, "Probe: unknown field 'Runner'"),
    ("R5-list-item", _EXAMPLE, "- **State:** merged", "- **State:** merged\n- a loose list item", 1, "Probe: not a field line: - a loose list item"),
    ("R5-empty-path", _EXAMPLE, "full renewal granted; partial", "full renewal granted; ; partial", 1, "Probe: Paths probed has an empty entry"),
    ("R5-discard-without-detail", _EXAMPLE, re.compile(r"(?m)^- \*\*Discarded:\*\* .*$"), "- **Discarded:** D-1 S-1", 1, "Probe: a discard is not 'D-<n> S-<n> <detail>': D-1 S-1"),
    ("R5-discard-unknown-source", _EXAMPLE, "- **Discarded:** D-1 S-1 criterion 2", "- **Discarded:** D-1 S-9 criterion 2", 1, "Probe: S-9 is not in Sources"),
    ("R5-discard-id-twice", _EXAMPLE, "how long a renewal lasts\n", 'how long a renewal lasts\n  D-1 S-3 section "Renewal periods": the same id again\n', 1, "Probe: the discard id D-1 appears twice"),
    ("R5-state-disagrees-with-findings", _EXAMPLE, re.compile(r"(?m)^- \*\*Provenance:\*\* (?:probe|both)$"), "- **Provenance:** review", 1, "Probe: merged needs a finding with provenance probe or both"),
    ("R6-unknown-criterion", _EXAMPLE, "### F-1 | consistency |", "### F-1 | clarity |", 1, "F-1: criterion 'clarity' is not a criteria key"),
    ("R6-unknown-severity", _EXAMPLE, "### F-3 | unambiguity | minor |", "### F-3 | unambiguity | trivial |", 1, "F-3: severity 'trivial' is not a severities key"),
    ("R6-id-twice", _EXAMPLE, "### F-4 |", "### F-3 |", 1, "F-3: the id appears twice"),
    ("R7-unknown-field", _EXAMPLE, "- **Reason:** anyone who can open the page can use it.\n", "- **Reason:** anyone who can open the page can use it.\n- **Severity:** major\n", 1, "F-5: unknown field 'Severity'"),
    ("R7-field-twice", _EXAMPLE, "- **Reason:** anyone who can open the page can use it.\n", "- **Reason:** anyone who can open the page can use it.\n- **Reason:** said twice\n", 1, "F-5: the field 'Reason' appears twice"),
    ("R7-field-out-of-order", _EXAMPLE, "- **Anchor:** absent\n- **Belongs:** S-1, after criterion 3\n", "- **Belongs:** S-1, after criterion 3\n- **Anchor:** absent\n", 1, "F-2: Anchor is out of order"),
    ("R7-required-field-missing", _EXAMPLE, "- **Reason:** anyone who can open the page can use it.\n", "", 1, "F-5: Reason is missing"),
    ("R7-required-field-empty", _EXAMPLE, "- **Ask:** Please remove it from the page and have it rotated.", "- **Ask:**", 1, "F-5: Ask is empty"),
    ("R7-belongs-missing", _EXAMPLE, "- **Belongs:** S-1, after criterion 3\n", "", 1, "F-2: Belongs is missing"),
    ("R7-blocks-missing", _EXAMPLE, "- **Blocks:** test design: no expected result can be written for a partial renewal.\n", "", 1, "F-2: Blocks is missing"),
    ("R7-readings-missing", _EXAMPLE, re.compile(r"(?m)^- \*\*Readings:\*\* .*\n"), "", 1, "F-3: Readings is missing"),
    ("R7-quote-not-allowed", _EXAMPLE, "- **Anchor:** absent\n", '- **Anchor:** absent\n- **Quote:** S-1: "acceptance criteria" [unique]\n', 1, "F-2: Quote is not allowed with the anchor absent"),
    ("R7-decision-line-missing", _EXAMPLE, "- **Provenance:** review\n- **Decision:**\n\n## Not checked", "- **Provenance:** review\n\n## Not checked", 1, "F-5: the Decision line is missing"),
    ("R7-stray-paragraph", _EXAMPLE, "- **Reason:** anyone who can open the page can use it.\n", "- **Reason:** anyone who can open the page can use it.\nA stray paragraph.\n", 1, "F-5: not a field line: A stray paragraph."),
    ("R7-stray-fence", _EXAMPLE, "- **Reason:** anyone who can open the page can use it.\n", "- **Reason:** anyone who can open the page can use it.\n```text\nfenced\n```\n", 1, "F-5: not a field line: a fenced block"),
    ("R8-anchor-not-a-key", _EXAMPLE, "- **Anchor:** relayed", "- **Anchor:** hearsay", 1, "F-4: Anchor 'hearsay' is not a anchor_types key"),
    ("R8-addressee-not-a-key", _EXAMPLE, "- **Addressee:** source-owner", "- **Addressee:** page-owner", 1, "F-5: Addressee 'page-owner' is not a roles key"),
    ("R8-decision-not-a-key", _EXAMPLE, "- **Provenance:** review\n- **Decision:**\n\n## Not checked", "- **Provenance:** review\n- **Decision:** approved\n\n## Not checked", 1, "F-5: Decision 'approved' is not a decisions key"),
    ("R8-source-entry", _EXAMPLE, '- **Source:** S-3 section "Sandbox access"', "- **Source:** S-3", 1, "F-5: Source entry 'S-3' is not '<S-id> <where>'"),
    ("R8-source-not-in-register", _EXAMPLE, '- **Source:** S-3 section "Sandbox access"', '- **Source:** S-7 section "Sandbox access"', 1, "F-5: S-7 is not in Sources"),
    ("R8-quote-shape", _EXAMPLE, 'S-1: "at most 2 renewals" [unique]', "S-1: at most 2 renewals [unique]", 1, "F-4: a quote is not 'S-<n>: \"<text>\" [<check>]'"),
    ("R8-quote-check-not-a-key", _EXAMPLE, '"at most 2 renewals" [unique]', '"at most 2 renewals" [found]', 1, "F-4: [found] is not a quote_checks key"),
    ("R8-repeated-quote-without-context", _EXAMPLE, '"within 24 hours" [unique]', '"within 24 hours" [repeated]', 1, "F-1: a repeated quote needs before or after"),
    ("R8-quote-source-not-cited", _EXAMPLE, 'S-1: "the due date is updated immediately"', 'S-3: "the due date is updated immediately"', 1, "F-3: the quote's source S-3 is not cited in Source"),
    ("R8-reading-label", _EXAMPLE, "; B: within some seconds", "; C: within some seconds", 1, "F-3: reading 2 is not 'B: <text>'"),
    ("R8-one-reading", _EXAMPLE, "; B: within some seconds, by a background job", "", 1, "F-3: Readings needs at least A and B"),
    ("R8-step-not-a-critical-step", _EXAMPLE, "- **Step:** Renewal request, step 2", "- **Step:** Renewal request, step 3", 1, "F-2: Step 'Renewal request, step 3' is not a direct, indirect or unknown entry of Critical steps"),
    ("R8-step-on-a-minor", _EXAMPLE, "- **Reason:** a test needs the moment at which it can check the due date.\n", "- **Reason:** a test needs the moment at which it can check the due date.\n- **Step:** Renewal request, step 2\n", 1, "F-3: a finding with a Step is major or blocker"),
    ("R8-blocks-on-a-non-blocker", _EXAMPLE, "- **Reason:** a test needs the moment at which it can check the due date.\n", "- **Reason:** a test needs the moment at which it can check the due date.\n- **Blocks:** design: no rule exists.\n", 1, "F-3: Blocks is not allowed with the severity minor"),
    ("R8-destination-shape", _EXAMPLE, "- **Destination:** discussion", "- **Destination:** nowhere", 1, "F-5: Destination 'nowhere' is not discussion or '<key>:<value>' without whitespace"),
    ("R8-destination-twice", _EXAMPLE, "- **Destination:** ticket:ABC-123, page:", "- **Destination:** ticket:ABC-123, ticket:ABC-123, page:", 1, "F-1: Destination 'ticket:ABC-123' appears twice"),
    ("R8-role-criterion-is-a-question", _EXAMPLE, "### F-1 | consistency |", "### F-1 | correctness |", 1, "F-1: a criterion a role settles takes the form question"),
    ("R8-issue-on-an-absent-anchor", _EXAMPLE, "- **Step:** Renewal request, step 2\n- **Form:** question", "- **Step:** Renewal request, step 2\n- **Form:** issue", 1, "F-2: the form issue needs the anchor quote or section"),
    ("R8-exposure-without-section", _EXAMPLE, "- **Anchor:** section", "- **Anchor:** quote", 1, "F-5: an exposure finding needs the anchor section"),
    ("R8-exposure-not-major", _EXAMPLE, "### F-5 | exposure | major |", "### F-5 | exposure | blocker |", 1, "F-5: an exposure finding has the severity major"),
    ("R8-missing-quote-before-a-source-check", _EXAMPLE, '"at most 2 renewals" [unique]', '"at most 2 renewals" [missing]', 1, "F-4: the quote in S-1 is tagged missing, and the Source check does not say S-1 changed"),
    ("R8-missing-quote-in-an-unchanged-source", _WITH_CHECK, '"within 2 working days" [unique]', '"within 2 working days" [missing]', 1, "F-1: the quote in S-3 is tagged missing, and the Source check does not say S-3 changed"),
    ("R8-exposure-not-only-discussion", _EXAMPLE, "- **Destination:** discussion", "- **Destination:** discussion, ticket:ABC-123", 1, "F-5: an exposure finding goes to discussion alone"),
    ("R8-section-outside-exposure", _EXAMPLE, "### F-5 | exposure |", "### F-5 | completeness |", 1, "F-5: the anchor section is for exposure findings only"),
    ("R8-relayed-without-verbal-source", _EXAMPLE, "- **Source:** S-4 the agreement; S-1 criterion 4", "- **Source:** S-1 criterion 4", 1, "F-4: the anchor relayed needs a Source entry citing a verbal row"),
    ("R8-person-provenance-on-an-F-id", _EXAMPLE, "- **Provenance:** probe", "- **Provenance:** person", 1, "F-2: the provenance person goes with a P- id, and only there"),
    ("R8-answer-without-approve", _EXAMPLE, "- **Provenance:** review\n- **Decision:**\n\n## Not checked", "- **Provenance:** review\n- **Decision:**\n- **Answer:** ticket:ABC-123, comment of 2026-12-05: removed\n\n## Not checked", 1, "F-5: an Answer needs the decision approve"),
    ("R9-no-item", _EXAMPLE, "## Corrections\n\n- none\n", "## Corrections\n\n", 1, "Corrections: holds no list item; write - none"),
    ("R9-none-not-alone", _EXAMPLE, "## Corrections\n\n- none\n", "## Corrections\n\n- none\n- F-1 re-anchored\n", 1, "Corrections: none must be the only item"),
    ("R9-stray-line", _EXAMPLE, "configured elsewhere\n", "configured elsewhere\nA loose paragraph.\n", 1, "Not checked: not a list item: A loose paragraph."),
    ("R10-checked-not-a-date", _WITH_CHECK, "- **Checked:** 2026-12-03 10:15", "- **Checked:** yesterday", 1, "Source check: Checked does not start with a YYYY-MM-DD date"),
    ("R10-checked-before-the-review", _WITH_CHECK, "- **Checked:** 2026-12-03 10:15", "- **Checked:** 2026-11-01 10:15", 1, "Source check: Checked is earlier than the review's Date"),
    ("R10-checked-missing", _WITH_CHECK, "- **Checked:** 2026-12-03 10:15\n", "", 1, "Source check: Checked is missing or empty"),
    ("R10-item-shape", _WITH_CHECK, "- S-2: unchanged", "- S-2 unchanged", 1, "Source check: the item is not 'S-<n>: <state>'"),
    ("R10-state-not-a-key", _WITH_CHECK, "- S-2: unchanged", "- S-2: same", 1, "Source check: 'same' is not a recheck_states key"),
    ("R10-id-not-in-register", _WITH_CHECK, "- S-3: unchanged", "- S-9: unchanged", 1, "Source check: S-9 is not in Sources"),
    ("R10-id-twice", _WITH_CHECK, "- S-3: unchanged", "- S-2: unchanged", 1, "Source check: S-2 is listed twice"),
    ("R10-choice-not-a-key", _WITH_CHECK, "- **Choice:** continue", "- **Choice:** proceed", 1, "Source check: Choice 'proceed' is not a key"),
    ("R10-stray-line", _WITH_CHECK, "- S-2: unchanged", "- S-2: unchanged\nA loose paragraph.", 1, "Source check: not a field line or a list item: A loose paragraph."),
    ("R10-not-rechecked-on-a-read-ticket", _WITH_CHECK, "- S-2: unchanged", "- S-2: not-rechecked", 1, "Source check: S-2 is a ticket read partial, so it takes unchanged, changed or read-failed, not 'not-rechecked'"),
    ("R10-compared-state-on-an-agreement", _WITH_CHECK, "- S-4: not-rechecked, an agreement cannot be read again", "- S-4: unchanged", 1, "Source check: S-4 has no later version to compare (an agreement), so it takes not-rechecked, not 'unchanged'"),
    ("R10-read-failed-on-a-source-never-read", _WITH_CHECK, "- S-5: not-rechecked, never read", "- S-5: read-failed, still could not be read", 1, "Source check: S-5 has no later version to compare (never read: Read is could-not-read), so it takes not-rechecked, not 'read-failed'"),
    ("C4-review-missing", _EXAMPLE, "## Review\n", "## Header\n", 2, "cannot measure: C4: the section ## Review is missing"),
    ("C4-declared-missing", _EXAMPLE, "- **Findings declared:** 5\n", "", 2, "cannot measure: C4: Findings declared is not a whole number (missing)"),
]
# fmt: on


@pytest.mark.parametrize(
    ("base", "old", "new", "code", "expected"),
    [case[1:] for case in _RULE_PLANTS],
    ids=[case[0] for case in _RULE_PLANTS],
)
def test_each_rule_fires_on_a_planted_copy_of_the_example(
    tmp_path, capsys, base, old, new, code, expected
):
    report = _reference_with_check() if base == _WITH_CHECK else _reference_example()
    if isinstance(old, re.Pattern):
        planted, count = old.subn(new, report)
        assert count, f"plant pattern matched nothing: {old.pattern!r}"
    else:
        planted = _plant(report, old, new)
    exit_code, out = _check(capsys, _write(tmp_path, planted))
    assert exit_code == code, out
    assert expected in out, out


def test_the_example_passes_every_rule_unplanted(tmp_path, capsys):
    """The control for the planted copies: both bases exit 0 before any change."""
    for report in (_reference_example(), _reference_with_check()):
        code, out = _check(capsys, _write(tmp_path, report))
        assert code == 0, out


def test_a_field_shaped_line_is_a_list_item_where_items_are_expected(tmp_path, capsys):
    text = _plant(
        _reference_gate_report(),
        "- the operation sweep for loan periods: the person said periods are "
        "configured elsewhere",
        "- **Operation sweep:** not run for loan periods",
    )
    text = _plant(text, "- S-2: unchanged", "- **S-2:** unchanged")
    code, out, _export = _gate(capsys, tmp_path, text)
    assert code == 0, out
    assert "not checked: Operation sweep: not run for loan periods" in out.split("\n")


def test_a_value_may_start_after_a_blank_line_and_a_quote_names_its_own_line(
    tmp_path, capsys
):
    text = _plant(
        _reference_example(),
        '- **Quote:** S-1: "the due date is updated immediately" [unique]',
        '- **Quote:**\n\n  S-1: "the due date is updated immediately" [bogus]',
    )
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 1, out
    number = _line_of(text, "[bogus]")
    assert f"problem: line {number}: F-3: [bogus] is not a quote_checks key" in out, out
    problem = "The section holds a working credential for the lending sandbox."
    text = _plant(
        _reference_gate_report(),
        f"- **Problem:** {problem}",
        f"- **Problem:**\n\n  {problem}",
    )
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    agenda = json.loads(export_path.read_text(encoding="utf-8"))["agenda"]
    assert agenda[0]["problem"] == problem


def test_a_discard_problem_names_the_line_of_its_entry(tmp_path, capsys):
    text = _plant(
        _reference_example(),
        "how long a renewal lasts\n",
        "how long a renewal lasts\n"
        "  D-2 S-9 the second discard cites no register row\n",
    )
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 1, out
    number = _line_of(text, "D-2 S-9")
    assert f"problem: line {number}: Probe: S-9 is not in Sources" in out, out


def test_a_fence_in_an_indented_value_closes_at_an_indented_line(tmp_path, capsys):
    readings = (
        "- **Readings:** A: before the renewal confirmation is shown; B: within some "
        "seconds, by a background job\n"
    )
    table = readings + "- **Table:**\n  ```text\n  reading | when\n  ```  \n"
    text = _plant(_reference_example(), readings, table)
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    unclosed = _plant(text, "  ```  \n", "    ```\n")
    code, out = _check(capsys, _write(tmp_path, unclosed))
    assert code == 2, "the control: four spaces close nothing, so the fence runs on"
    assert "cannot measure: C5" in out, out


def test_an_export_that_cannot_be_written_is_cannot_measure(tmp_path, capsys):
    folder = tmp_path / "a-folder"
    folder.mkdir()
    report = _write(tmp_path, _reference_gate_report())
    code, out = _check(capsys, report, "gate", "--export", str(folder))
    assert code == 2, out
    assert out.startswith("cannot measure: C9: the export file"), out
    assert "verdict: none (the gate did not pass)" in out.split("\n")
    assert out.rstrip().endswith("export: not written")
    code, out, export_path = _gate(capsys, tmp_path, _reference_gate_report())
    assert code == 0 and export_path.is_file(), (
        "the control: a writable path is written"
    )


def test_a_source_kind_that_takes_no_value_is_written_alone(tmp_path, capsys):
    row = (
        "| S-5 | page:https://portal.example/pages/renewal-faq | page | none | "
        "could-not-read | a paste was asked for |"
    )
    text = _plant(_reference_example(), row, "| S-5 | paste | given | none | full | |")
    report = _write(tmp_path, text)
    code, out = _check(capsys, report)
    assert code == 1 and "S-5: Reference 'paste' is not '<kind>:<value>'" in out, out

    def paste_takes_no_value(vocabularies):
        for entry in vocabularies["source_kinds"]:
            if entry["key"] == "paste":
                entry["takes_value"] = False

    vocabulary = _vocabulary_copy(tmp_path, paste_takes_no_value)
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 0, out
    valued = _write(tmp_path, _plant(text, "| S-5 | paste |", "| S-5 | paste:notes |"))
    code, out = _check(capsys, valued, "structure", "--vocabulary", str(vocabulary))
    assert code == 1 and "S-5: Reference 'paste:notes'" in out, out


def test_the_gate_prints_its_verdict_only_when_it_passes(tmp_path, capsys):
    passing = _reference_gate_report()
    code, out, _export = _gate(capsys, tmp_path, passing)
    assert code == 0, out
    assert "verdict: not-ready (F-2 blocks)" in out.split("\n")
    failing = _plant(passing, "- **Choice:** continue\n", "")
    unmeasured = _without_finding(passing, "F-4")
    for text, expected in ((failing, 1), (unmeasured, 2)):
        code, out, _export = _gate(capsys, tmp_path, text)
        assert code == expected, out
        assert "verdict: none (the gate did not pass)" in out.split("\n"), out
        assert "not-ready" not in out, out


def test_a_read_failed_source_needs_a_choice_and_marks_its_findings(tmp_path, capsys):
    only_f5 = {"F-1": "decline", "F-2": "decline", "F-3": "decline", "F-4": "decline"}
    decided = _decide(_reference_with_check(), only_f5 | {"F-5": "approve"})
    control = _plant(decided, "- **Choice:** continue\n", "")
    code, out, _export = _gate(capsys, tmp_path, control)
    assert code == 0, "the control: F-5 cites no changed or unreadable source"
    text = _plant(decided, "- S-3: unchanged", "- S-3: read-failed, the page timed out")
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 0, out
    reference = "page:https://portal.example/pages/renewal-rules"
    expected = f"not checked: S-3 ({reference}): could not be read again before export"
    assert expected in out.split("\n"), out
    export = json.loads(export_path.read_text(encoding="utf-8"))
    (finding,) = export["agenda"]
    flags = (finding["id"], finding["not_rechecked"], finding["source_changed"])
    assert flags == ("F-5", True, False)
    assert export["sources"][2]["recheck"] == "read-failed"
    no_choice = _plant(text, "- **Choice:** continue\n", "")
    code, out, _export = _gate(capsys, tmp_path, no_choice)
    assert code == 1, out
    assert (
        "Choice is required: F-5 cites a source checked changed or read-failed" in out
    )
    again = _plant(text, "- **Choice:** continue", "- **Choice:** review-again")
    code, out, _export = _gate(capsys, tmp_path, again)
    assert code == 1 and "Choice is review-again: nothing is exported" in out, out


def test_a_missing_quote_passes_only_in_a_changed_source_with_continue(
    tmp_path, capsys
):
    declined = dict.fromkeys(("F-2", "F-3", "F-4", "F-5"), "decline")
    approved = _decide(_reference_with_check(), declined | {"F-1": "approve"})
    moved = _plant(
        approved, '"within 24 hours" [unique]', '"within 24 hours" [missing]'
    )
    code, out, _export = _gate(capsys, tmp_path, moved)
    assert code == 0, out
    no_choice = _plant(moved, "- **Choice:** continue\n", "")
    code, out, _export = _gate(capsys, tmp_path, no_choice)
    assert code == 1, out
    assert (
        "F-1: the quote in S-1 is missing; S-1 changed, but Choice is not continue"
        in out
    )
    unchanged = _plant(
        approved,
        '"within 2 working days" [unique]',
        '"within 2 working days" [missing]',
    )
    code, out, _export = _gate(capsys, tmp_path, unchanged)
    assert code == 1, out
    assert (
        "F-1: the quote in S-3 is missing, and the Source check does not say S-3 changed"
        in out
    )


def test_a_step_matches_its_critical_step_across_case_and_line_breaks(tmp_path, capsys):
    example = _reference_example()
    step = "- **Step:** Renewal request, step 2"
    wrapped = _plant(example, step, "- **Step:** renewal REQUEST,\n  step   2")
    code, out = _check(capsys, _write(tmp_path, wrapped))
    assert code == 0, out
    other = _plant(example, step, "- **Step:** Renewal request, step 3")
    assert _check(capsys, _write(tmp_path, other))[0] == 1, "the control"
    twice = _plant(
        example,
        "direct: Renewal request, step 2",
        "direct: Renewal request, step 2; indirect: RENEWAL request,  step 2",
    )
    code, out = _check(capsys, _write(tmp_path, twice))
    assert code == 1, out
    assert "Review: the step 'RENEWAL request,  step 2' appears twice" in out, out


def test_a_read_source_cannot_skip_its_recheck_in_gate_mode(tmp_path, capsys):
    """A ticket read in full and checked not-rechecked once let F-2 export unasked."""
    changed = (
        "- S-1: changed, updated:2026-12-02T16:05Z; one new comment, no criterion edited; "
        "F-1 to F-4 stand"
    )
    text = _plant(_reference_gate_report(), changed, "- S-1: not-rechecked")
    text = _plant(text, "- **Choice:** continue\n", "")
    code, out, export_path = _gate(capsys, tmp_path, text)
    assert code == 1, out
    expected = (
        "Source check: S-1 is a ticket read full, so it takes unchanged, changed or "
        "read-failed, not 'not-rechecked'"
    )
    assert expected in out, out
    assert not export_path.exists()


def test_not_rechecked_marks_a_source_never_read_and_never_an_agreement(
    tmp_path, capsys
):
    decisions = {"F-1": "decline", "F-3": "decline"}
    decisions |= dict.fromkeys(("F-2", "F-4", "F-5"), "approve")
    text = _decide(_reference_with_check(), decisions)

    def flags(text):
        code, out, export_path = _gate(capsys, tmp_path, text)
        assert code == 0, out
        export = json.loads(export_path.read_text(encoding="utf-8"))
        found = [f for g in export["destinations"] for f in g["findings"]]
        return {f["id"]: f["not_rechecked"] for f in [*found, *export["agenda"]]}

    # F-4 cites the agreement S-4, which has no later version to compare.
    assert flags(text) == {"F-2": False, "F-4": False, "F-5": False}
    source = '- **Source:** S-1 acceptance criteria; S-3 section "Renewal periods"'
    unread = _plant(text, source, source + "; S-5 the answers section")
    assert flags(unread) == {"F-2": True, "F-4": False, "F-5": False}


def test_a_missing_quote_passes_structure_mode_only_in_a_changed_source(
    tmp_path, capsys
):
    tag = ('"within 24 hours" [unique]', '"within 24 hours" [missing]')
    code, out = _check(capsys, _write(tmp_path, _plant(_reference_with_check(), *tag)))
    assert code == 0, out
    text = _plant(_reference_example(), *tag)
    code, out = _check(capsys, _write(tmp_path, text))
    number = _line_of(text, '"within 24 hours" [missing]')
    expected = f"problem: line {number}: F-1: the quote in S-1 is tagged missing"
    assert code == 1 and expected in out, out


def test_a_declined_finding_keeps_its_missing_quote_in_both_modes(tmp_path, capsys):
    """A declined finding is never exported, and fixing its quote would clear the
    decline, so structure mode leaves its missing quote as G4 does in gate mode."""
    tag = ('"within 2 working days" [unique]', '"within 2 working days" [missing]')
    undecided = _plant(_reference_with_check(), *tag)
    code, out = _check(capsys, _write(tmp_path, undecided))
    expected = "F-1: the quote in S-3 is tagged missing"
    assert code == 1 and expected in out, "the control: F-1 is not declined"
    decisions = dict.fromkeys(("F-1", "F-3", "F-4"), "decline")
    finished = _decide(undecided, decisions | {"F-2": "approve", "F-5": "approve"})
    code, out = _check(capsys, _write(tmp_path, finished))
    assert code == 0, out
    code, out, _export = _gate(capsys, tmp_path, finished)
    assert code == 0, out


def test_a_question_may_carry_a_proposal_and_an_issue_may_not(tmp_path, capsys):
    ask = "- **Ask:** Which is meant, and if B, within how many seconds?\n"
    offer = "- **Proposal:** One option is reading A, before the confirmation.\n"
    text = _plant(_reference_example(), ask, ask + offer)
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    issue = _plant(text, "- **Form:** question\n" + ask, "- **Form:** issue\n" + ask)
    code, out = _check(capsys, _write(tmp_path, issue))
    assert code == 1 and "F-3: Proposal is not allowed with the form issue" in out, out


def test_the_table_example_parses_inside_the_complete_example(tmp_path, capsys):
    table = _reference(_FORMAT, "markdown", "### F-6")
    declared = ("- **Findings declared:** 5", "- **Findings declared:** 6")
    example = _plant(_reference_example(), *declared)
    text = _plant(example, "## Not checked", table + "\n## Not checked")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert "findings: declared 6, parsed 6, person 0" in out, out
    check = _reference(_FORMAT, "markdown", "## Source check")
    gate = _plant(text, "## Done well", check + "\n## Done well")
    decisions = dict.fromkeys(("F-1", "F-3", "F-4"), "decline")
    decisions |= dict.fromkeys(("F-2", "F-5", "F-6"), "approve")
    code, out, export_path = _gate(capsys, tmp_path, _decide(gate, decisions))
    assert code == 0, out
    (ticket,) = json.loads(export_path.read_text(encoding="utf-8"))["destinations"]
    (finding,) = [f for f in ticket["findings"] if f["id"] == "F-6"]
    rows = finding["table"].split("\n")
    assert len(rows) == 6 and rows[0].startswith("| Copy has a hold"), rows
    assert [line[:3] for line in finding["ask"].split("\n")] == ["1. ", "2. "]
    flat = text.replace("\n  | ", "\n| ")
    code, out = _check(capsys, _write(tmp_path, flat))
    assert code == 1, "the control: a table not indented under Table ends the field"
    assert "F-6: not a field line: | Copy has a hold" in out, out


def test_the_fill_in_template_is_a_valid_undecided_finding(tmp_path, capsys):
    example = _reference_example()
    start = example.index("### P-1")
    template = example[start : example.index("-->", start)]
    text = _plant(example, "## Not checked", template + "\n## Not checked")
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    assert "findings: declared 5, parsed 5, person 1" in out, out
    assert "state: undecided 6, declined 0, open 0, answered 0" in out, out


# SHA-256 of b"abc", the published test vector, cut to the register's 12 characters.
_ABC_MARKER = "hash:ba7816bf8f01"


def test_hash_prints_the_marker_the_register_writes(tmp_path, capsys):
    target = tmp_path / "spec.txt"
    target.write_bytes(b"abc")
    code = checker.main(["--hash", str(target)])
    assert (code, capsys.readouterr().out) == (0, _ABC_MARKER + "\n")
    row = "| S-4 | file:docs/export-preview.png | given | hash:0123456789ab | full | |"
    text = _plant(_VALID, row, row.replace("hash:0123456789ab", _ABC_MARKER))
    code, out = _check(capsys, _write(tmp_path, text))
    assert code == 0, out
    code = checker.main(["--hash", str(tmp_path / "absent.txt")])
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("cannot measure: C2"), out


def _team_vocabulary(path):
    """A team's copy of the vocabulary with one more role, tester."""
    data = json.loads(_VOCABULARY.read_text(encoding="utf-8"))
    data["vocabularies"]["roles"].append({"key": "tester", "label": "Tester"})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _name_vocabulary(text, value):
    declared = "- **Findings declared:** 4"
    return _plant(text, declared, f"{declared}\n- **Vocabulary:** {value}")


def test_the_review_header_names_the_vocabulary(tmp_path, capsys, monkeypatch):
    # The header's path is relative to the working directory, an input the checker
    # reads; chdir sets that process state and replaces no function.
    monkeypatch.chdir(tmp_path)
    _team_vocabulary(tmp_path / "team" / "vocabulary.json")
    tester = _plant(_VALID, "- **Addressee:** designer", "- **Addressee:** tester")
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
    broken = "cannot measure: C3: the vocabulary from the Review header"
    assert code == 2 and out.startswith(broken), out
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
    _write(tmp_path, _reference_example())
    code = checker.main(["--mode", "structure", "report.md"])
    captured = capsys.readouterr()
    assert code == 0, captured.out
    scan = "vocabulary: vocabulary.json, from the file beside the script"
    assert captured.err.rstrip().endswith(scan), captured.err
    assert str(_SCRIPTS) not in captured.err, captured.err


@pytest.mark.parametrize("shape", ["absolute", "over-two-lines"])
def test_a_vocabulary_value_that_is_not_a_relative_path_is_r2_on_the_shipped_file(
    tmp_path, capsys, shape
):
    """The header's Vocabulary is judged before it is opened: a value that is not a
    one-line relative path is the report's problem (R2), the shipped file is read, and
    the run is never stopped at C3 by a value of the wrong shape."""
    team = tmp_path / "team" / "vocabulary.json"
    _team_vocabulary(team)
    value = team.as_posix() if shape == "absolute" else "team/\n  vocabulary.json"
    report = _write(tmp_path, _name_vocabulary(_VALID, value))
    code = checker.main(["--mode", "structure", str(report)])
    captured = capsys.readouterr()
    assert code == 1, captured.out
    assert "is not a path relative to the project root" in captured.out, captured.out
    shipped = "from the file beside the script"
    assert captured.err.rstrip().endswith(shipped), captured.err


def test_a_team_copy_of_the_vocabulary_may_add_a_next_activity(tmp_path, capsys):
    """Next activity is a next_activities key, so a team's copy may add an activity."""
    activity = ("- **Next activity:** test-design", "- **Next activity:** prototyping")
    report = _write(tmp_path, _plant(_reference_example(), *activity))
    code, out = _check(capsys, report)
    expected = "Review: Next activity 'prototyping' is not a next_activities key"
    assert code == 1 and expected in out, "the control: the shipped file lacks it"
    extra = {"key": "prototyping", "label": "Prototyping"}
    vocabulary = _vocabulary_copy(
        tmp_path, lambda v: v["next_activities"].append(extra)
    )
    code, out = _check(capsys, report, "structure", "--vocabulary", str(vocabulary))
    assert code == 0, out


def test_the_probe_line_counts_findings_not_gaps(tmp_path, capsys):
    """k counts the findings with provenance probe or both, so a third such finding raises
    it although no gap was added: one gap can make several findings."""
    example = _reference_example()
    code, out = _check(capsys, _write(tmp_path, example))
    assert "probe: probe merged: findings it found 2, gaps discarded 1;" in out, out
    f3 = (
        "within how many seconds?\n- **Addressee:** analyst\n"
        "- **Destination:** ticket:ABC-123\n"
    )
    third = _plant(
        example, f3 + "- **Provenance:** review", f3 + "- **Provenance:** probe"
    )
    code, out = _check(capsys, _write(tmp_path, third))
    assert code == 0, out
    assert "probe: probe merged: findings it found 3, gaps discarded 1;" in out, out


_MARKER = re.compile(r"^<!-- vocabulary: (\S+) -->$")
_BACKTICKED = re.compile(r"`([^`]+)`")


def _marked_tables(text):
    """Each marked table as (vocabulary name, first-column cells of its data rows)."""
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
        cells = [row.strip().strip("|").split("|")[0].strip() for row in rows[2:]]
        tables.append((match.group(1), cells))
    return tables


def _parity_problems(references, vocabulary_file):
    """Differences between the marked tables and the vocabulary file, and the tables read."""
    vocabularies = json.loads(vocabulary_file.read_text(encoding="utf-8"))[
        "vocabularies"
    ]
    expected = {
        name: [entry["key"] for entry in entries]
        for name, entries in vocabularies.items()
    }
    listed = dict.fromkeys(expected, 0)
    problems = []
    tables_read = 0
    for path in sorted(references.glob("*.md")):
        for name, cells in _marked_tables(path.read_text(encoding="utf-8")):
            tables_read += 1
            if name not in expected:
                problems.append(f"{path.name}: {name} is not a vocabulary")
                continue
            listed[name] += 1
            keys = [
                m.group(1) if (m := _BACKTICKED.fullmatch(c)) else f"<{c}>"
                for c in cells
            ]
            if keys != expected[name]:
                extra = [k for k in keys if k not in expected[name]]
                missing = [k for k in expected[name] if k not in keys]
                problems.append(
                    f"{path.name}: {name}: extra {extra}, missing {missing}, or the order differs"
                )
    problems.extend(
        f"{name} is listed in {n} marked tables, not 1"
        for name, n in listed.items()
        if n != 1
    )
    return problems, tables_read


def test_every_vocabulary_table_matches_vocabulary_json(tmp_path):
    planted = tmp_path / "references"
    shutil.copytree(_REFERENCES, planted)
    grammar = planted / _FORMAT
    lines = grammar.read_text(encoding="utf-8").split("\n")
    marker = lines.index("<!-- vocabulary: anchor_types -->")
    lines.insert(marker + 3, "| `planted-extra-key` | a planted row | nothing |")
    grammar.write_text("\n".join(lines), encoding="utf-8")
    problems, _read = _parity_problems(planted, _VOCABULARY)
    assert any("planted-extra-key" in problem for problem in problems), problems

    problems, tables_read = _parity_problems(_REFERENCES, _VOCABULARY)
    vocabularies = json.loads(_VOCABULARY.read_text(encoding="utf-8"))["vocabularies"]
    assert tables_read == len(vocabularies), f"read {tables_read} marked tables"
    assert problems == []


@pytest.mark.parametrize(
    ("option", "argv"),
    [
        ("--mode", ["--mode", "gate", "--mode", "structure", "{report}"]),
        (
            "--export",
            ["--mode", "gate", "--export", "{one}", "--export", "{two}", "{report}"],
        ),
        (
            "--vocabulary",
            ["--mode", "structure", "--vocabulary", "{one}"]
            + ["--vocabulary", str(_VOCABULARY), "{report}"],
        ),
        ("--hash", ["--hash", "{one}", "--hash", "{report}"]),
    ],
    ids=["mode", "export", "vocabulary", "hash"],
)
def test_an_option_given_twice_is_cannot_measure(tmp_path, capsys, option, argv):
    """argparse would keep the last value silently, so a second --hash would decide,
    unseen, which file is answered for."""
    paths = {
        "{report}": str(_write(tmp_path, _VALID)),
        "{one}": str(tmp_path / "one.json"),
        "{two}": str(tmp_path / "two.json"),
    }
    code = checker.main([paths.get(argument, argument) for argument in argv])
    out = capsys.readouterr().out
    assert (code, out) == (2, f"cannot measure: C1: {option} is given twice\n")
    assert [p.name for p in tmp_path.iterdir()] == ["report.md"], "no export is written"
