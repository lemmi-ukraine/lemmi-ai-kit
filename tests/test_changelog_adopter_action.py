"""Every entry of the kit's `CHANGELOG.md` from `ADOPTED_ON` on says what an adopter must do.

An adopter reads this file to learn which changes ask something of them. A change that does
asks it in a one-line field, `- **Adopter action:** <text>`, and `none` says it asks nothing.
The field is this published file's own: the shipped `ai-changelog` format and its lint do not
know it, because an adopter's internal log describes the adopter's own AI setup, and a required
field about the kit would fail every adopter's entries. So the kit checks it here, in its own
repository tests.

The check reads structure, never wording: `## YYYY-MM-DD` date headings and `### ` entry
headings, with everything inside a code fence ignored (the file's own header shows the entry
format in a fence). An entry under a date on or after `ADOPTED_ON` needs exactly one field line
with a value that is neither empty nor a `{...}` placeholder; an earlier entry is not judged. A
line the check cannot place fails, because a check that cannot see its subject must not report
a pass: an entry under no date (a `#` or `##` heading that is no date ends a dated section), a
fence that never closes, a heading inside a list, a quote or an indented block, and an entry
heading or field line inside an HTML comment.

TC-01 to TC-04 run the check on text built in `tmp_path`, each with a cutoff of its own, so the
cases do not move when `ADOPTED_ON` does. TC-05 runs it on the repository's own file.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pytest

# The day this check landed. Entries dated before it keep the text they were written with.
ADOPTED_ON = date(2026, 12, 16)

_CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
_FIELD_NAME = "Adopter action"

# A heading may be indented up to three spaces, a tab may follow its hashes, it may be empty
# (hashes alone), and a date heading may close with hashes, as in Markdown.
_DATE_HEADING_RE = re.compile(r"^ {0,3}##[ \t]+(\d{4}-\d{2}-\d{2})(?:[ \t]+#+)?[ \t]*$")
_SECTION_HEADING_RE = re.compile(r"^ {0,3}##?(?:[ \t]|$)")
_ENTRY_HEADING_RE = re.compile(r"^ {0,3}###(?:[ \t]+|$)(?P<title>.*)$")
# A line that is no margin heading but reads as a `##` or `###` heading once leading whitespace,
# `>` marks and list markers (`-`, `*`, `+`, `N.`, `N)`) are stripped: it sits in an indented
# block, a quote or a list item, and the check cannot place it.
_WRAPPED_HEADING_RE = re.compile(
    r"^(?:[ \t]*(?:>|[-*+](?=[ \t])|\d{1,9}[.)](?=[ \t])))*[ \t]*#{2,3}(?:[ \t]|$)"
)
_CODE_SPAN_RE = re.compile(r"(`+)(?:(?!\1).)+?\1")
_FIELD_RE = re.compile(r"^- \*\*" + _FIELD_NAME + r":\*\*(?P<value>.*)$")
_FENCE_RE = re.compile(r"^ {0,3}(?P<mark>`{3,}|~{3,})(?P<info>.*)$")
_PLACEHOLDER_RE = re.compile(r"\{[^{}]*\}")


@dataclass
class Entry:
    heading: str
    line: int
    day: date | None
    fields: list[tuple[int, str]] = field(default_factory=list)


@dataclass(frozen=True)
class Finding:
    line: int
    heading: str
    problem: str

    def __str__(self) -> str:
        return f"CHANGELOG line {self.line}: entry '{self.heading}' {self.problem}"


@dataclass(frozen=True)
class Report:
    seen: int
    judged: int
    findings: list[Finding]


@dataclass
class _Scan:
    entries: list[Entry] = field(default_factory=list)
    header_fenced: list[str] = field(default_factory=list)
    open_fence_line: int | None = None
    unplaced: list[tuple[int, str, str]] = field(default_factory=list)


def _parse_day(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _opens(line: str) -> str | None:
    """The fence mark a line opens, or None. A backtick fence's info string holds no backtick,
    so a line that starts with an inline code span (```` ```x``` ````) opens nothing."""
    found = _FENCE_RE.match(line)
    if found is None or (found["mark"][0] == "`" and "`" in found["info"]):
        return None
    return found["mark"]


def _opens_comment(line: str) -> bool:
    """Whether a line leaves an HTML comment open: a `<!--` outside a code span with no `-->`
    after it. A comment that opens and closes on one line is text, and so is a `<!--` that a
    code span quotes."""
    bare = _CODE_SPAN_RE.sub("", line)
    start = bare.rfind("<!--")
    return start != -1 and "-->" not in bare[start + 4 :]


def _reads_as_heading(line: str) -> bool:
    return bool(
        _SECTION_HEADING_RE.match(line)
        or _ENTRY_HEADING_RE.match(line)
        or _WRAPPED_HEADING_RE.match(line)
    )


def _closes(fence: str, line: str) -> bool:
    found = _FENCE_RE.match(line)
    return (
        found is not None
        and found["mark"][0] == fence[0]
        and len(found["mark"]) >= len(fence)
        and not found["info"].strip()
    )


def scan(text: str) -> _Scan:
    """The entries of a changelog, each with the field lines it holds, outside every fence."""
    result = _Scan()
    day: date | None = None
    dated_yet = False
    current: Entry | None = None
    fence: str | None = None
    fence_line = 0
    in_comment = False
    for number, line in enumerate(text.splitlines(), start=1):
        if fence is not None:
            if _closes(fence, line):
                fence = None
            elif not dated_yet:
                result.header_fenced.append(line)
            continue
        if in_comment:
            if _reads_as_heading(line) or _FIELD_RE.match(line):
                result.unplaced.append(
                    (number, line.strip(), "is inside an HTML comment, cannot place")
                )
            in_comment = "-->" not in line
            continue
        opened = _opens(line)
        if opened is not None:
            fence, fence_line = opened, number
            continue
        dated = _DATE_HEADING_RE.match(line)
        if dated is not None:
            day, dated_yet, current = _parse_day(dated[1]), True, None
        elif _SECTION_HEADING_RE.match(line):
            day, current = None, None
        elif (heading := _ENTRY_HEADING_RE.match(line)) is not None:
            current = Entry(heading["title"].strip(), number, day)
            result.entries.append(current)
        elif _WRAPPED_HEADING_RE.match(line):
            result.unplaced.append(
                (
                    number,
                    line.strip(),
                    "is a heading inside a list, quote or indented block, cannot place",
                )
            )
        elif current is not None:
            match = _FIELD_RE.match(line)
            if match is not None:
                current.fields.append((number, match["value"].strip()))
        in_comment = _opens_comment(line)
    if fence is not None:
        result.open_fence_line = fence_line
    return result


def _field_problem(entry: Entry) -> str | None:
    if not entry.fields:
        return f"has no '- **{_FIELD_NAME}:** <text>' line"
    if len(entry.fields) > 1:
        lines = ", ".join(str(number) for number, _ in entry.fields)
        return f"has {len(entry.fields)} '{_FIELD_NAME}' lines (lines {lines}); it needs exactly one"
    value = entry.fields[0][1]
    if not value:
        return f"has an empty '{_FIELD_NAME}' value; write 'none' or the step to take"
    if _PLACEHOLDER_RE.fullmatch(value.strip("`. ")):
        return f"has the placeholder '{value}' as its '{_FIELD_NAME}' value; write 'none' or the step to take"
    return None


def check_changelog(text: str, adopted_on: date) -> Report:
    """Judge each entry dated on or after `adopted_on`; report what the scan saw and judged."""
    result = scan(text)
    findings: list[Finding] = []
    judged = 0
    for entry in result.entries:
        if entry.day is None:
            findings.append(
                Finding(
                    entry.line,
                    entry.heading,
                    "is under no '## YYYY-MM-DD' heading, so its date is unknown",
                )
            )
        elif entry.day >= adopted_on:
            judged += 1
            problem = _field_problem(entry)
            if problem is not None:
                findings.append(Finding(entry.line, entry.heading, problem))
    for number, heading, problem in result.unplaced:
        findings.append(Finding(number, heading, problem))
    if result.open_fence_line is not None:
        findings.append(
            Finding(
                result.open_fence_line,
                "(code fence)",
                "is never closed, so the entries after it were not read",
            )
        )
    return Report(len(result.entries), judged, findings)


# --- text built for the cases ---------------------------------------------------------------

_HEADER = "# Changelog\n\nNotable changes to the kit, newest first.\n\n---\n\n"


def _entry(title: str, *extra: str) -> str:
    body = [
        f"### INFRA-MODIFIED: {title}",
        "- **What:** something changed",
        "- **Why:** a reason",
        "- **Files:** `a.py`",
        "- **Affected workflows:** none",
        *extra,
    ]
    return "\n".join(body) + "\n"


def _section(day: str, *entries: str) -> str:
    return f"## {day}\n\n" + "\n".join(entries) + "\n"


def _line_of(text: str, wanted: str) -> int:
    return text.splitlines().index(wanted) + 1


def _check(tmp_path: Path, text: str, adopted_on: date) -> Report:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(text, encoding="utf-8")
    return check_changelog(path.read_text(encoding="utf-8"), adopted_on)


def _named(finding: Finding, heading: str, line: int) -> bool:
    return (
        finding.line == line and heading in str(finding) and str(line) in str(finding)
    )


# --- TC-01: a missing field fails (AC-01) -------------------------------------------------


@pytest.mark.parametrize("entry_day", ["2031-03-09", "2031-03-10"])
def test_tc01_an_entry_on_or_after_the_cutoff_without_the_field_fails_naming_it(
    tmp_path: Path, entry_day: str
) -> None:
    title = "A change with no adopter field"
    text = _HEADER + _section(entry_day, _entry(title))

    report = _check(tmp_path, text, date(2031, 3, 9))

    heading = f"INFRA-MODIFIED: {title}"
    expected_line = _line_of(text, f"### {heading}")
    assert report.judged == 1
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, expected_line), str(report.findings[0])


def test_tc01_an_entry_with_the_field_twice_fails_naming_it(tmp_path: Path) -> None:
    title = "A change that says it twice"
    text = _HEADER + _section(
        "2031-04-02",
        _entry(
            title,
            "- **Adopter action:** none",
            "- **Adopter action:** run the thing",
        ),
    )

    report = _check(tmp_path, text, date(2031, 4, 2))

    heading = f"INFRA-MODIFIED: {title}"
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "exactly one" in report.findings[0].problem


# --- TC-02: an empty or placeholder value fails (AC-02) -----------------------------------


@pytest.mark.parametrize(
    "value_line",
    [
        "- **Adopter action:**",
        "- **Adopter action:**    ",
        "- **Adopter action:** {what an adopter does}",
        "- **Adopter action:** {what an adopter does, or none}",
        "- **Adopter action:** `{what an adopter does}`",
        "- **Adopter action:** {step}.",
    ],
    ids=[
        "empty",
        "blank",
        "placeholder",
        "placeholder-with-comma",
        "placeholder-in-backticks",
        "placeholder-with-period",
    ],
)
def test_tc02_an_empty_or_placeholder_value_fails_naming_the_entry(
    tmp_path: Path, value_line: str
) -> None:
    title = "A change with a bad value"
    text = _HEADER + _section("2031-05-06", _entry(title, value_line))

    report = _check(tmp_path, text, date(2031, 5, 6))

    heading = f"INFRA-MODIFIED: {title}"
    assert report.judged == 1
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))


def test_tc02_the_headers_own_template_value_fails_when_copied_into_an_entry(
    tmp_path: Path,
) -> None:
    header_lines = [
        line
        for line in scan(_CHANGELOG.read_text(encoding="utf-8")).header_fenced
        if _FIELD_RE.match(line)
    ]
    assert len(header_lines) == 1, "the header's format block must show the field once"
    title = "An entry that copied the header's template line"
    text = _HEADER + _section("2031-05-20", _entry(title, header_lines[0]))

    report = _check(tmp_path, text, date(2031, 5, 20))

    heading = f"INFRA-MODIFIED: {title}"
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "placeholder" in report.findings[0].problem


# --- TC-03: earlier entries are not judged, and `none` passes (AC-03) ---------------------


def test_tc03_an_earlier_entry_is_not_judged_and_none_or_a_step_passes(
    tmp_path: Path,
) -> None:
    text = _HEADER + "\n".join(
        [
            _section(
                "2031-06-12",
                _entry("After, says none", "- **Adopter action:** none"),
                _entry("After, names a step", "- **Adopter action:** run `x --fix`"),
            ),
            _section("2031-06-10", _entry("The day before, no field")),
        ]
    )

    report = _check(tmp_path, text, date(2031, 6, 11))

    assert report.seen == 3
    assert report.judged == 2
    assert report.findings == []


def test_tc03_the_cutoff_day_itself_is_judged(tmp_path: Path) -> None:
    text = _HEADER + _section(
        "2031-06-11", _entry("On the cutoff", "- **Adopter action:** none")
    )

    report = _check(tmp_path, text, date(2031, 6, 11))

    assert (report.seen, report.judged, report.findings) == (1, 1, [])


# --- TC-04: two entries under one date, and a template inside a fence (AC-01) -------------


def test_tc04_only_the_entry_without_the_field_is_named_and_a_fence_is_not_read(
    tmp_path: Path,
) -> None:
    fenced_template = (
        "```markdown\n"
        "### {TYPE}: {short descriptive title}\n"
        "- **Adopter action:** {what an adopter does}\n"
        "```\n"
    )
    good = _entry("The good one", "- **Adopter action:** none")
    # Its own fence holds a field line that must not stand for the real one, and a heading.
    bad = _entry(
        "The bad one",
        "```",
        "### INFRA-MODIFIED: An example heading inside a fence",
        "- **Adopter action:** none",
        "```",
    )
    text = _HEADER + _section("2031-07-14", fenced_template, good, bad)

    report = _check(tmp_path, text, date(2031, 7, 14))

    bad_heading = "INFRA-MODIFIED: The bad one"
    assert report.seen == 2
    assert report.judged == 2
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], bad_heading, _line_of(text, f"### {bad_heading}"))
    assert "fence" not in str(report.findings[0])


# --- Headings as Markdown reads them ------------------------------------------------------


@pytest.mark.parametrize(
    "heading_line",
    [" ### INFRA-ADDED: x", "   ### INFRA-ADDED: x", "###\tINFRA-ADDED: x"],
    ids=["one-space", "three-spaces", "tab"],
)
def test_an_entry_heading_indented_up_to_three_spaces_or_with_a_tab_is_an_entry(
    tmp_path: Path, heading_line: str
) -> None:
    good = _entry("The good one", "- **Adopter action:** none")
    text = _HEADER + _section("2031-01-19", good, f"{heading_line}\n- **What:** x\n")

    report = _check(tmp_path, text, date(2031, 1, 19))

    assert report.seen == 2
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], "INFRA-ADDED: x", _line_of(text, heading_line))
    assert "has no" in report.findings[0].problem


@pytest.mark.parametrize(
    "date_heading",
    [" ## 2031-01-20", "   ## 2031-01-20", "##\t2031-01-20"],
    ids=["one-space", "three-spaces", "tab"],
)
def test_a_date_heading_indented_up_to_three_spaces_or_with_a_tab_dates_its_entries(
    tmp_path: Path, date_heading: str
) -> None:
    text = (
        _HEADER
        + _section("2031-01-10", _entry("Older, no field"))
        + f"\n{date_heading}\n\n"
        + _entry("Newer, no field")
    )

    report = _check(tmp_path, text, date(2031, 1, 15))

    heading = "INFRA-MODIFIED: Newer, no field"
    assert (report.seen, report.judged) == (2, 1)
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))


@pytest.mark.parametrize(
    "bare", ["###", "###   "], ids=["hashes-only", "hashes-and-spaces"]
)
def test_a_bare_entry_heading_is_an_entry_that_takes_the_field_after_it(
    tmp_path: Path, bare: str
) -> None:
    title = "The entry with no field of its own"
    text = _HEADER + _section(
        "2031-02-03", _entry(title) + f"\n{bare}\n- **Adopter action:** none\n"
    )

    report = _check(tmp_path, text, date(2031, 2, 3))

    heading = f"INFRA-MODIFIED: {title}"
    assert (report.seen, report.judged) == (2, 2)
    assert report.seen == _count_entry_headings_outside_fences(text)
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "has no" in report.findings[0].problem


def test_a_bare_entry_heading_with_no_field_is_judged_like_any_other_entry(
    tmp_path: Path,
) -> None:
    good = _entry("The good one", "- **Adopter action:** none")
    text = _HEADER + _section("2031-02-04", good + "\n###\n- **What:** x\n")

    report = _check(tmp_path, text, date(2031, 2, 4))

    assert (report.seen, report.judged) == (2, 2)
    assert report.seen == _count_entry_headings_outside_fences(text)
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert report.findings[0].line == _line_of(text, "###")
    assert "has no" in report.findings[0].problem


@pytest.mark.parametrize(
    "bare", ["##", "##  "], ids=["hashes-only", "hashes-and-spaces"]
)
def test_an_entry_after_a_bare_section_heading_is_undated(
    tmp_path: Path, bare: str
) -> None:
    title = "The entry after the bare heading"
    text = (
        _HEADER
        + _section("2020-01-01", _entry("Old", "- **Adopter action:** none"))
        + f"\n{bare}\n\n"
        + _entry(title, "- **Adopter action:** none")
    )

    report = _check(tmp_path, text, date(2031, 2, 5))

    heading = f"INFRA-MODIFIED: {title}"
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "under no" in report.findings[0].problem


@pytest.mark.parametrize(
    "date_heading",
    ["## 2031-01-10 ##", "## 2031-01-10 #", "## 2031-01-10   ##  "],
    ids=["closing-hashes", "one-closing-hash", "padded-closing-hashes"],
)
def test_a_date_heading_with_closing_hashes_is_a_date(
    tmp_path: Path, date_heading: str
) -> None:
    title = "The entry under a closed date heading"
    text = _HEADER + f"{date_heading}\n\n" + _entry(title)

    report = _check(tmp_path, text, date(2031, 1, 10))

    heading = f"INFRA-MODIFIED: {title}"
    assert (report.seen, report.judged) == (1, 1)
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "has no" in report.findings[0].problem


@pytest.mark.parametrize(
    "span_line",
    ["```x``` is an inline code span, not a fence", "  ```x``` and some more text"],
    ids=["at-column-0", "indented"],
)
def test_a_line_that_opens_with_an_inline_code_span_does_not_open_a_fence(
    tmp_path: Path, span_line: str
) -> None:
    title = "The entry with no field after the span"
    text = _HEADER + _section(
        "2031-02-06",
        _entry("The first", "- **Adopter action:** none", span_line),
        _entry(title),
        _entry(
            "The last", "- **Adopter action:** none", "```markdown", "example", "```"
        ),
    )

    report = _check(tmp_path, text, date(2031, 2, 6))

    heading = f"INFRA-MODIFIED: {title}"
    assert report.seen == 3 == _count_entry_headings_outside_fences(text)
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "has no" in report.findings[0].problem


@pytest.mark.parametrize(
    "heading_line",
    [
        "    ### INFRA-ADDED: N no field",
        "\t### INFRA-ADDED: N no field",
        "- ### INFRA-ADDED: N no field",
        "* ### INFRA-ADDED: N no field",
        "+ ### INFRA-ADDED: N no field",
        "1. ### INFRA-ADDED: N no field",
        "2) ### INFRA-ADDED: N no field",
        "> ### INFRA-ADDED: N no field",
        ">> - ### INFRA-ADDED: N no field",
        "    ## 2031-03-05",
        "> ## 2031-03-05",
    ],
    ids=[
        "four-spaces",
        "tab",
        "dash",
        "star",
        "plus",
        "number-dot",
        "number-paren",
        "quote",
        "nested-quote-and-list",
        "indented-date",
        "quoted-date",
    ],
)
def test_a_heading_inside_a_list_quote_or_indented_block_is_a_finding(
    tmp_path: Path, heading_line: str
) -> None:
    text = _HEADER + _section(
        "2031-03-02",
        _entry("The good one", "- **Adopter action:** none", heading_line),
    )

    report = _check(tmp_path, text, date(2031, 3, 2))

    assert report.seen == 1 == _count_entry_headings_outside_fences(text)
    assert _count_unplaceable_headings_outside_fences(text) == 1
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(
        report.findings[0], heading_line.strip(), _line_of(text, heading_line)
    )
    assert "cannot place" in report.findings[0].problem
    assert "list, quote or indented block" in report.findings[0].problem


def test_a_heading_like_line_in_a_fence_or_a_margin_heading_is_not_unplaceable(
    tmp_path: Path,
) -> None:
    text = _HEADER + _section(
        "2031-03-03",
        _entry(
            "The good one",
            "- **Adopter action:** none",
            "```markdown",
            "    ### INFRA-ADDED: in a fence",
            "- ### INFRA-ADDED: in a fence",
            "```",
            "#### A fourth-level heading is no entry",
        ),
    )

    report = _check(tmp_path, text, date(2031, 3, 3))

    assert (report.seen, report.judged, report.findings) == (1, 1, [])
    assert _count_unplaceable_headings_outside_fences(text) == 0


def test_a_backtick_fence_closed_by_a_longer_run_is_closed_for_the_second_count(
    tmp_path: Path,
) -> None:
    text = _HEADER + _section(
        "2031-03-04",
        _entry(
            "The first",
            "- **Adopter action:** none",
            "```markdown",
            "### INFRA-ADDED: an example inside the fence",
            "````",
        ),
        _entry("The second", "- **Adopter action:** none"),
    )

    report = _check(tmp_path, text, date(2031, 3, 4))

    assert report.findings == []
    assert report.seen == 2 == _count_entry_headings_outside_fences(text)


def test_a_tilde_fence_may_hold_a_backtick_in_its_info_string(tmp_path: Path) -> None:
    title = "The entry with no field before the tilde block"
    text = _HEADER + _section(
        "2031-03-06", _entry(title) + "~~~ a`b\n- **Adopter action:** none\n~~~\n"
    )

    report = _check(tmp_path, text, date(2031, 3, 6))

    heading = f"INFRA-MODIFIED: {title}"
    assert report.seen == 1 == _count_entry_headings_outside_fences(text)
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "has no" in report.findings[0].problem


def test_an_entry_heading_and_a_field_line_inside_an_html_comment_are_findings(
    tmp_path: Path,
) -> None:
    text = _HEADER + _section(
        "2031-03-07",
        _entry(
            "The real one",
            "- **Adopter action:** none",
            "<!--",
            "### INFRA-ADDED: hidden entry",
            "- **Adopter action:** none",
            "-->",
        ),
        _entry("The one after the comment"),
    )

    report = _check(tmp_path, text, date(2031, 3, 7))

    hidden = _line_of(text, "### INFRA-ADDED: hidden entry")
    comment_findings = [f for f in report.findings if "HTML comment" in f.problem]
    assert [f.line for f in comment_findings] == [hidden, hidden + 1]
    assert all("cannot place" in f.problem for f in comment_findings)
    assert report.seen == 2
    # The entry after the comment is read again: its missing field is the one other finding.
    others = [f for f in report.findings if "HTML comment" not in f.problem]
    assert len(others) == 1, [str(f) for f in report.findings]
    assert "has no" in others[0].problem


def test_an_html_comment_in_a_code_span_or_on_one_line_hides_nothing(
    tmp_path: Path,
) -> None:
    text = _HEADER + _section(
        "2031-03-08",
        _entry(
            "Quotes an opener",
            "- **Adopter action:** none",
            "A `<!--` opener in a code span opens no comment.",
        ),
        _entry(
            "Has a one-line comment",
            "- **Adopter action:** none",
            "A <!-- note --> on one line opens no comment either.",
        ),
        _entry("The one after", "- **Adopter action:** none"),
    )

    report = _check(tmp_path, text, date(2031, 3, 8))

    assert (report.seen, report.judged, report.findings) == (3, 3, [])


# --- A changelog the check cannot read fails instead of passing ---------------------------


def test_a_backtick_line_inside_a_tilde_block_does_not_close_it(tmp_path: Path) -> None:
    title = "The entry with no field of its own"
    text = _HEADER + _section(
        "2031-01-10", _entry(title) + "~~~\n```\n- **Adopter action:** none\n~~~\n"
    )

    report = _check(tmp_path, text, date(2031, 1, 10))

    heading = f"INFRA-MODIFIED: {title}"
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "has no" in report.findings[0].problem


@pytest.mark.parametrize(
    "section_heading",
    ["## Notes", "# Archive"],
    ids=["h2-that-is-no-date", "h1"],
)
def test_an_entry_after_a_section_that_is_not_a_date_is_undated(
    tmp_path: Path, section_heading: str
) -> None:
    title = "The entry after the notes"
    text = (
        _HEADER
        + _section("2031-01-10", _entry("Before", "- **Adopter action:** none"))
        + f"\n{section_heading}\n\n"
        + _entry(title, "- **Adopter action:** none")
    )

    report = _check(tmp_path, text, date(2031, 1, 10))

    heading = f"INFRA-MODIFIED: {title}"
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))
    assert "under no" in report.findings[0].problem


def test_an_entry_under_no_date_heading_fails_naming_it(tmp_path: Path) -> None:
    title = "An entry with no date"
    text = _HEADER + _entry(title, "- **Adopter action:** none")

    report = _check(tmp_path, text, date(2031, 8, 1))

    heading = f"INFRA-MODIFIED: {title}"
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert _named(report.findings[0], heading, _line_of(text, f"### {heading}"))


def test_a_code_fence_that_never_closes_fails_naming_where_it_opened(
    tmp_path: Path,
) -> None:
    text = _HEADER + _section(
        "2031-09-02", "```markdown\n" + _entry("Swallowed by the fence")
    )

    report = _check(tmp_path, text, date(2031, 9, 2))

    assert report.seen == 0
    assert len(report.findings) == 1, [str(f) for f in report.findings]
    assert report.findings[0].line == _line_of(text, "```markdown")


# --- TC-05: the repository's own file (AC-04) ---------------------------------------------


def _unfenced(text: str) -> str:
    """The text with each fenced block removed; a fence closes on a run at least as long."""
    return re.sub(
        r"(?ms)^ {0,3}(?:(`{3,})[^`\n]*|(~{3,})[^\n]*)\n.*?^ {0,3}(?:\1`*|\2~*)[ \t]*$",
        "",
        text,
    )


def _count_entry_headings_outside_fences(text: str) -> int:
    """A second instrument for the scan surface: strip each fenced block, then count headings."""
    return len(re.findall(r"(?m)^ {0,3}###(?:[ \t]|$)", _unfenced(text)))


def _count_unplaceable_headings_outside_fences(text: str) -> int:
    """The same second instrument for lines the scan cannot place: a `##` or `###` heading that
    sits behind four spaces, a tab, a `>` or a list marker (`-`, `*`, `+`, `N.`, `N)`)."""
    return len(
        re.findall(
            r"(?m)^(?! {0,3}#{2,3}(?:[ \t]|$))"
            r"(?:[ \t]*(?:>|[-*+](?=[ \t])|\d{1,9}[.)](?=[ \t])))*[ \t]*#{2,3}(?:[ \t]|$)",
            _unfenced(text),
        )
    )


def test_tc05_the_real_changelog_gives_every_judged_entry_an_adopter_action() -> None:
    text = _CHANGELOG.read_text(encoding="utf-8")

    report = check_changelog(text, ADOPTED_ON)

    assert report.seen == _count_entry_headings_outside_fences(text), (
        "the scan and an independent count disagree on how many entries the file holds"
    )
    assert _count_unplaceable_headings_outside_fences(text) == 0, (
        "the file holds a heading inside a list, quote or indented block"
    )
    assert report.judged >= 1, (
        f"no entry is dated on or after {ADOPTED_ON}: the check judged nothing"
    )
    assert report.findings == [], "\n" + "\n".join(str(f) for f in report.findings)


def test_tc05_the_header_shows_the_field_in_its_format_block() -> None:
    result = scan(_CHANGELOG.read_text(encoding="utf-8"))

    shown = [line for line in result.header_fenced if _FIELD_RE.match(line)]

    assert len(shown) == 1, (
        f"the format block above the first date heading must show one '- **{_FIELD_NAME}:**' "
        f"line, and shows {len(shown)}"
    )
