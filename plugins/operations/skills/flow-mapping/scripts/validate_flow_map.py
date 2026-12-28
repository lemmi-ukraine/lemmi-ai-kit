"""Validate flow-map Markdown against the repository's canonical schema.

The validator is deliberately structural. It verifies the document's internal
contract and that cited symbols/files exist, reading each language's code through
the code index; it does not attempt to prove runtime call edges or the truth of
prose evidence. A cited symbol the index answered no for while it could not read
some of the code is printed NOT CHECKED, naming what it could not read, and the run
exits 2: it is neither confirmed nor reported missing.
"""

from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from code_index import (
    INLINE_CODE_RE,
    LANGUAGES_HELP,
    CodeIndex,
    Unread,
    causes,
    index_for,
    normalize_symbol,
    parsers_named,
    printable,
)
from flow_support import Once, core_script, probe_project

REPO_ROOT = Path.cwd().resolve()
DEFAULT_CODE_ROOT = REPO_ROOT
PROBE_CHECKER = "post-task-review/scripts/probe_checker.py"

CHECKS = (
    "sections",
    "provenance",
    "verdicts",
    "distribution",
    "symbols",
    "index",
    "diagram",
    "evidence",
    "tone",
    "legends",
    "crossflow",
    "quantifiers",
)

# The checks whose findings depend on the code index's answers: `quantifiers` through the files
# the Symbol index rows resolve to. A run that `--check` limits to any other check reads no
# symbol, so code the index could not read changes nothing it prints or its exit code.
SYMBOL_CHECKS = frozenset({"symbols", "index", "diagram", "legends", "quantifiers"})

# A check named here is printed by the default run but fails it only when `--check` selects it.
# `quantifiers` weighs the words of a row against the words of a Coverage note, and a map whose
# notes are worded differently is not malformed, so the check reports first and blocks on request.
REPORT_ONLY_CHECKS = frozenset({"quantifiers"})

REQUIRED_SECTIONS = (
    "Provenance",
    "Scenarios",
    "Cross-flow scenarios",
    "Runtime applicability",
    "Symbol index",
    "Invariants",
    "Call graph",
    "Coverage",
)

# Diagrams are PERMITTED but no longer REQUIRED (improvement-plan item 2): a document may
# omit the section entirely, and a retained Mermaid block no longer needs an adjacent legend
# table. They still may not appear twice or out of canonical position -- dropping them from
# the membership check instead of moving them here would make every "## Diagrams" in the
# corpus an unexpected-H2 finding, which is a regression, not a reduction.
OPTIONAL_SECTIONS = ("Diagrams",)
PERMITTED_SECTIONS = REQUIRED_SECTIONS + OPTIONAL_SECTIONS

# `## Provenance` CONTENT was completely unvalidated before improvement-plan item 3: a copy
# of the conformant fixture with every bullet deleted validated at rc 0 / zero bytes,
# indistinguishable from an intact control. Each label below must appear with non-empty
# content. The label is matched only up to its colon, so a parenthetical qualifier such as
# `**Owned files (comment pass):**` -- the spelling all seven corpus documents use -- counts.
#
# KNOWN LIMIT: the bullet scan does not track code fences, so a fenced EXAMPLE inside
# `## Provenance` would satisfy the check. No corpus document fences that section, and fence
# tracking is more apparatus than the hole is worth -- recorded here so a reader does not
# over-read what a clean `provenance` result proves.
#
# B1-I: add "Evidence sources" here once the seven legacy documents declare theirs. The
# template already ships that fifth bullet, so every NEW document carries it; enforcing it
# now would fail all seven at once, and this pass is forbidden from editing them.
PROVENANCE_REQUIRED_BULLETS = (
    "Flow / session",
    "Mapped at",
    "Owned files",
    "Authority",
)

TABLE_HEADERS: dict[str, tuple[str, ...]] = {
    "Scenarios": ("#", "class", "trigger", "path", "verdict", "evidence"),
    "Cross-flow scenarios": (
        "scenario",
        "owning flow",
        "this document's contribution",
    ),
    "Runtime applicability": (
        "profile",
        "effective switches",
        "reachable scenarios",
        "unreachable scenarios",
        "evidence",
    ),
    "Symbol index": ("symbol", "file", "scenarios", "called by", "invariants"),
    "Invariants": ("#", "symbol", "constraint", "breaks if violated"),
    "Call graph": ("caller", "callee", "site", "scenarios"),
    "Coverage": ("file", "scenarios", "coverage note"),
}

CLASS_VALUES = {"main", "alternative", "edge"}
VERDICT_VALUES = {"PASS", "UNKNOWN", "FAIL"}
SCENARIO_ID_RE = re.compile(r"^[A-Z]{2,4}-\d{2,3}$")
SCENARIO_ID_SEARCH_RE = re.compile(r"\b[A-Z]{2,4}-\d{2,3}\b")
INVARIANT_ID_RE = re.compile(r"^INV-\d{2,3}$")
INVARIANT_ID_SEARCH_RE = re.compile(r"\bINV-\d{2,3}\b")
SYMBOL_RE = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+(?:\(\))?$")
EXTERNAL_RE = re.compile(r"^external[:]\s*\S.+$", re.IGNORECASE)
# A hop into another repository, `contract: C1 v2 -> billing`: the contract's id and version and
# the service the flow continues in. Only the id's form is read; nothing in the hop is resolved,
# because the other repository's code is not under this project root. The colon is a class, as in
# EXTERNAL_RE, so the source holds no letter-colon-backslash run a path scan would flag.
CONTRACT_RE = re.compile(r"^contract[:]\s*[A-Za-z][A-Za-z0-9-]*(?:\s.*)?$")
EVIDENCE_RE = re.compile(
    r"^(code|test|log|provider-doc|event-capture):\s*(\S.*)$",
    re.IGNORECASE,
)
TABLE_SEPARATOR_RE = re.compile(r"^:?-{3,}:?$")
H2_RE = re.compile(r"^##\s+(.+?)\s*$")
H3_SCENARIO_RE = re.compile(r"^###\s+([A-Z]{2,4}-\d{2,3})\b")
# The suffixes a cited file has in every repository: the documents and configuration a flow
# cites, and Python. A suffix of another language's code joins them only while a parser read
# files of that language under the code root (`CodeIndex.code_suffixes`): in a repository whose
# source is all Python, a mention of another repository's `.cs` file stays prose, as it was
# before the other parsers arrived.
CITED_SUFFIXES = ("py", "md", "yaml", "yml", "json", "toml")
ANY_FOLDER_PREFIX = r"(?:[A-Za-z_.][A-Za-z0-9_.-]*/)+"
# The folders a cited path may start with; `configure()` narrows it to the declared source tree.
FILE_REF_PREFIX = ANY_FOLDER_PREFIX


def file_ref_re(prefix: str, code_suffixes: Iterable[str] = ()) -> re.Pattern[str]:
    """A cited file: a path under `prefix` ending in one of CITED_SUFFIXES or `code_suffixes`,
    or a cloudbuild or docker-compose file."""
    extra = sorted(set(code_suffixes) - set(CITED_SUFFIXES))
    return re.compile(
        r"(?<![\w.-])("
        + prefix
        + r"[A-Za-z0-9_./-]+\.(?:"
        + "|".join([*CITED_SUFFIXES, *extra])
        + r")"
        + r"|(?:cloudbuild|docker-compose)[A-Za-z0-9_.-]*\.(?:yaml|yml)"
        + r")(?![\w.-])"
    )


FILE_REF_RE = file_ref_re(FILE_REF_PREFIX)


def cite_code_of(index: CodeIndex) -> None:
    """Let the cited-file pattern take the suffixes of the code `index` read. `validate()` calls
    it; a script that reads cited files without calling `validate()`, such as the projection
    generator, calls it once it has built its index, so both read the same files as cited."""
    global FILE_REF_RE
    FILE_REF_RE = file_ref_re(FILE_REF_PREFIX, index.code_suffixes())
BANNED_TONE_PATTERNS = (
    ("please", re.compile(r"\bplease\b", re.IGNORECASE)),
    ("note that", re.compile(r"\bnote\s+that\b", re.IGNORECASE)),
    (
        "it's worth noting",
        re.compile(r"\bit(?:'|’)s\s+worth\s+noting\b", re.IGNORECASE),
    ),
    ("as you can see", re.compile(r"\bas\s+you\s+can\s+see\b", re.IGNORECASE)),
    ("simply", re.compile(r"\bsimply\b", re.IGNORECASE)),
    ("just", re.compile(r"\bjust\b", re.IGNORECASE)),
    ("obviously", re.compile(r"\bobviously\b", re.IGNORECASE)),
    ("clearly", re.compile(r"\bclearly\b", re.IGNORECASE)),
    ("in order to", re.compile(r"\bin\s+order\s+to\b", re.IGNORECASE)),
    ("additionally", re.compile(r"\badditionally\b", re.IGNORECASE)),
    ("furthermore", re.compile(r"\bfurthermore\b", re.IGNORECASE)),
)
UNCERTAINTY_PATTERNS = (
    ("probably", re.compile(r"\bprobably\b", re.IGNORECASE)),
    ("maybe", re.compile(r"\bmaybe\b", re.IGNORECASE)),
    ("may", re.compile(r"\bmay\b", re.IGNORECASE)),
    ("might", re.compile(r"\bmight\b", re.IGNORECASE)),
    ("possibly", re.compile(r"\bpossibly\b", re.IGNORECASE)),
    ("apparently", re.compile(r"\bapparently\b", re.IGNORECASE)),
    ("seems", re.compile(r"\bseems\b", re.IGNORECASE)),
    ("looks like", re.compile(r"\blooks\s+like\b", re.IGNORECASE)),
    ("appears to", re.compile(r"\bappears\s+to\b", re.IGNORECASE)),
    ("likely", re.compile(r"\blikely\b", re.IGNORECASE)),
    ("presumably", re.compile(r"\bpresumably\b", re.IGNORECASE)),
    ("I think", re.compile(r"\bI\s+think\b", re.IGNORECASE)),
)
SHOULD_RE = re.compile(r"\bshould\b", re.IGNORECASE)
# A universal word covers a whole set. Not a word inside a hyphenated name (`no-op`,
# `shared-entry-no-seam`), a dotted name (`policy.never`) or a longer word.
UNIVERSAL_WORD_RE = re.compile(
    r"(?<![\w.-])(every|only|always|never|no)(?![\w-]|\.\w)", re.IGNORECASE
)

MERMAID_QUALIFIED_RE = re.compile(r"\b[A-Z][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\b")
MERMAID_PASCAL_RE = re.compile(r"\b[A-Z][a-z0-9_]+(?:[A-Z][A-Za-z0-9_]*)+\b")
MERMAID_KEYWORDS = {
    "SequenceDiagram",
    "Flowchart",
    "StateDiagram",
}

LEGEND_HEADERS = ("participant / node", "symbol", "file", "scenarios")
EXPANSION_HEADERS = ("#", "symbol", "does", "on failure")


@dataclass(frozen=True)
class Finding:
    check: str
    line: int
    message: str
    # Set only where the code index answered no while it could not read some of the code: the
    # finding may be wrong, so it prints as NOT CHECKED `subject` instead of its message. Never
    # set for a malformed symbol or a positive answer, which are certain whatever is unread.
    needs_index: bool = False
    subject: str = ""
    # The other checks a flagged finding answers for: a `--check` of one of them selects it, so
    # a run limited to a check the unread code leaves unsettled cannot pass.
    also: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Section:
    name: str
    heading_line: int
    start: int
    end: int


@dataclass(frozen=True)
class TableRow:
    line: int
    cells: tuple[str, ...]

    def as_dict(self, headers: tuple[str, ...]) -> dict[str, str]:
        return dict(zip(headers, self.cells, strict=False))


@dataclass(frozen=True)
class MarkdownTable:
    header_line: int
    headers: tuple[str, ...]
    rows: tuple[TableRow, ...]
    malformed_rows: tuple[int, ...]


@dataclass(frozen=True)
class MermaidBlock:
    start: int
    end: int
    body: tuple[str, ...]


@dataclass(frozen=True)
class ProbeCase:
    label: str
    check: str | None
    positive: str
    expected: int


# Counts are an executable manifest, not historical stamps. --probe-stamps
# re-runs every pair through probe_checker.py and fails on any count drift.
PROBE_CASES: tuple[ProbeCase, ...] = (
    ProbeCase("sections", "sections", "nonconformant.md", 1),
    ProbeCase("verdicts", "verdicts", "nonconformant.md", 2),
    ProbeCase("distribution", "distribution", "nonconformant.md", 1),
    ProbeCase("symbols", "symbols", "nonconformant.md", 1),
    ProbeCase("index", "index", "nonconformant.md", 1),
    ProbeCase("diagram", "diagram", "nonconformant.md", 1),
    ProbeCase("evidence", "evidence", "nonconformant.md", 1),
    ProbeCase("tone", "tone", "probe-tone.md", 24),
    ProbeCase("provenance", "provenance", "probe-provenance-stripped.md", 4),
    ProbeCase(
        "runtime-references",
        "symbols",
        "probe-runtime-references.md",
        1,
    ),
    ProbeCase(
        "runtime-unknown-pair",
        "symbols",
        "probe-runtime-unknown-pair.md",
        1,
    ),
    ProbeCase(
        "unknown-expansion",
        "verdicts",
        "probe-unknown-expansion.md",
        1,
    ),
    ProbeCase(
        "coverage-citation",
        "symbols",
        "probe-coverage-citation.md",
        1,
    ),
    ProbeCase(
        "legend-scenario",
        "legends",
        "probe-legend-scenario.md",
        1,
    ),
    ProbeCase(
        "crossflow-missing-id",
        "crossflow",
        "probe-crossflow-missing-id.md",
        1,
    ),
    ProbeCase(
        "crossflow-wrong-id-no-backpointer",
        "crossflow",
        "probe-crossflow-wrong-id-no-backpointer.md",
        1,
    ),
    ProbeCase(
        "quantifiers",
        "quantifiers",
        "probe-quantifiers.md",
        3,
    ),
    # KNOWN LIMIT, deliberately NOT a probe pair (tasks/TECH-flow-map-validator-cross-doc-
    # resolve.md): a wrong-but-existing id whose SIBLING carries a doc-level back-pointer (some
    # row into this document, just not the specific one named in this row's own prose) yields 0
    # findings -- existence passes (the id is real) and reciprocity reads doc-level, not none.
    # Resolution proves the id EXISTS and shows a reviewer the row it lands on; it cannot prove
    # that row is the RIGHT one. `probe-crossflow-wrong-id-doclevel.md` demonstrates this and is
    # exercised by neither this manifest nor `--probe-stamps` -- a pair asserting 0 on a planted
    # defect would certify the checker's own blindness, not its sight.
    ProbeCase("aggregate", None, "nonconformant.md", 9),
)


def names_outside_code(value: str) -> bool:
    """An `external:` caller or a `contract:` hop: a cell naming something outside this
    repository's code, in which nothing is resolved."""
    return bool(EXTERNAL_RE.fullmatch(value) or CONTRACT_RE.fullmatch(value))


def normalize_header(value: str) -> str:
    return INLINE_CODE_RE.sub(r"\1", value).strip().casefold()


def split_cells(line: str) -> tuple[str, ...]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return tuple(cell.strip() for cell in stripped.split("|"))


def is_separator(cells: Sequence[str]) -> bool:
    return bool(cells) and all(TABLE_SEPARATOR_RE.fullmatch(cell) for cell in cells)


def parse_sections(
    lines: Sequence[str],
) -> tuple[list[Section], dict[str, list[Section]]]:
    headings: list[tuple[str, int]] = []
    in_fence = False
    for index, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = H2_RE.match(line)
        if match:
            headings.append((match.group(1).strip(), index))

    sections: list[Section] = []
    by_name: dict[str, list[Section]] = {}
    for position, (name, index) in enumerate(headings):
        end = headings[position + 1][1] if position + 1 < len(headings) else len(lines)
        section = Section(name=name, heading_line=index + 1, start=index + 1, end=end)
        sections.append(section)
        by_name.setdefault(name, []).append(section)
    return sections, by_name


def parse_table_at(lines: Sequence[str], index: int, end: int) -> MarkdownTable | None:
    if index + 1 >= end or not lines[index].strip().startswith("|"):
        return None
    headers_raw = split_cells(lines[index])
    separator = split_cells(lines[index + 1])
    if len(separator) != len(headers_raw) or not is_separator(separator):
        return None

    headers = tuple(normalize_header(cell) for cell in headers_raw)
    rows: list[TableRow] = []
    malformed: list[int] = []
    cursor = index + 2
    while cursor < end and lines[cursor].strip().startswith("|"):
        cells = split_cells(lines[cursor])
        if len(cells) != len(headers):
            malformed.append(cursor + 1)
        else:
            rows.append(TableRow(line=cursor + 1, cells=cells))
        cursor += 1
    return MarkdownTable(
        header_line=index + 1,
        headers=headers,
        rows=tuple(rows),
        malformed_rows=tuple(malformed),
    )


def first_table(lines: Sequence[str], section: Section) -> MarkdownTable | None:
    for index in range(section.start, section.end - 1):
        table = parse_table_at(lines, index, section.end)
        if table is not None:
            return table
    return None


def section_is_none(lines: Sequence[str], section: Section) -> bool:
    for line in lines[section.start : section.end]:
        stripped = line.strip()
        if stripped:
            return stripped.casefold() == "_none_"
    return False


def row_dicts(table: MarkdownTable | None) -> list[tuple[TableRow, dict[str, str]]]:
    if table is None:
        return []
    return [(row, row.as_dict(table.headers)) for row in table.rows]


def parse_scenario_ids(value: str) -> set[str]:
    return set(SCENARIO_ID_SEARCH_RE.findall(value))


def parse_invariant_ids(value: str) -> set[str]:
    return set(INVARIANT_ID_SEARCH_RE.findall(value))


def is_none_cell(value: str) -> bool:
    return normalize_symbol(value).casefold() in {"_none_", "—", "-"}


def parse_symbol_list(value: str) -> list[str]:
    if is_none_cell(value):
        return []
    plain = INLINE_CODE_RE.sub(r"\1", value).replace("·", ",")
    return [part.strip() for part in plain.split(",") if part.strip()]


def parse_path_symbols(value: str) -> list[str]:
    plain = INLINE_CODE_RE.sub(r"\1", value)
    return [part.strip() for part in plain.split("→") if part.strip()]


def normalize_repo_path(value: str) -> str | None:
    plain = INLINE_CODE_RE.sub(r"\1", value).strip().replace("\\", "/")
    if not plain or plain.startswith("/") or re.match(r"^[A-Za-z]:/", plain):
        return None
    candidate = (REPO_ROOT / plain).resolve()
    try:
        candidate.relative_to(REPO_ROOT)
    except ValueError:
        return None
    return plain.removeprefix("./")


def repo_file_exists(value: str) -> bool:
    path = normalize_repo_path(value)
    return path is not None and (REPO_ROOT / path).is_file()


def extract_file_refs(value: str) -> set[str]:
    return {match.group(1).replace("\\", "/") for match in FILE_REF_RE.finditer(value)}


def symbol_related(left: str, right: str) -> bool:
    a = normalize_symbol(left)
    b = normalize_symbol(right)
    return a == b or a.startswith(f"{b}.") or b.startswith(f"{a}.")


def resolve_cross_flow_sibling(raw_cell: str, doc_path: Path) -> Path | None:
    """The 'owning flow' cell as a Path: repo-root-relative first, then relative to the
    citing document's own directory -- so a fixture under scripts/fixtures/flow_map/ can cite
    a sibling fixture there and stay self-contained, with no docs/flows/ path needed."""
    plain = INLINE_CODE_RE.sub(r"\1", raw_cell).strip().replace("\\", "/")
    if not plain:
        return None
    for candidate in (REPO_ROOT / plain, doc_path.resolve().parent / plain):
        if candidate.is_file():
            return candidate.resolve()
    return None


def load_cross_flow_sibling(sibling_path: Path) -> tuple[dict[str, str], set[str]]:
    """A sibling flow document's own scenario id -> trigger text, and every target id ITS OWN
    Cross-flow scenarios table cites (the 'back' set reciprocity is checked against). Reads
    only the two sections this check needs; the sibling need not otherwise be a valid document."""
    lines = sibling_path.read_text(encoding="utf-8").splitlines()
    _sections, by_name = parse_sections(lines)
    scenarios: dict[str, str] = {}
    scenario_section = by_name.get("Scenarios")
    if scenario_section:
        for _row, values in row_dicts(first_table(lines, scenario_section[0])):
            sid = normalize_symbol(values.get("#", ""))
            if SCENARIO_ID_RE.fullmatch(sid) and sid not in scenarios:
                scenarios[sid] = normalize_symbol(values.get("trigger", ""))
    back_targets: set[str] = set()
    cross_section = by_name.get("Cross-flow scenarios")
    if cross_section:
        for _row, values in row_dicts(first_table(lines, cross_section[0])):
            target = normalize_symbol(values.get("scenario", ""))
            if target:
                back_targets.add(target)
    return scenarios, back_targets


def tone_text(line: str) -> str:
    """Remove code identifiers/paths but retain backticked prose evidence."""

    def replace(match: re.Match[str]) -> str:
        inner = match.group(1)
        if re.search(r"\s", inner):
            return inner
        return ""

    return INLINE_CODE_RE.sub(replace, line)


def universal_words(cells: Iterable[str]) -> list[str]:
    """Universal words (every, only, always, never, no) in prose cells, lower-cased.

    Skips what is a name rather than a claim: backticked identifiers, as `tone_text` does,
    file paths, and hyphenated names.
    """
    found: list[str] = []
    for cell in cells:
        prose = FILE_REF_RE.sub(" ", tone_text(cell))
        found.extend(
            match.group(1).lower() for match in UNIVERSAL_WORD_RE.finditer(prose)
        )
    return found


def reads_in_full(note: str) -> bool:
    """Does a Coverage note open by claiming the file was read in full?"""
    return normalize_symbol(note).lstrip("*_ ").casefold().startswith("read in full")


def mermaid_blocks(lines: Sequence[str]) -> list[MermaidBlock]:
    blocks: list[MermaidBlock] = []
    start: int | None = None
    body: list[str] = []
    for index, line in enumerate(lines):
        stripped = line.strip().casefold()
        if start is None and stripped == "```mermaid":
            start = index
            body = []
        elif start is not None and stripped == "```":
            blocks.append(MermaidBlock(start=start, end=index, body=tuple(body)))
            start = None
            body = []
        elif start is not None:
            body.append(line)
    return blocks


def diagram_code_tokens(body: Sequence[str], index: CodeIndex) -> set[str]:
    text = "\n".join(body)
    tokens = set(MERMAID_QUALIFIED_RE.findall(text))
    for token in MERMAID_PASCAL_RE.findall(text):
        if token in MERMAID_KEYWORDS:
            continue
        if index.resolves(token):
            tokens.add(token)
    return tokens


def unresolved_diagram_words(body: Sequence[str], index: CodeIndex) -> list[str]:
    """The PascalCase words of a diagram the index does not resolve. Such a word is no code
    token while the index read all the code; while it could not, the word may name a symbol in
    the code it did not read."""
    words = set(MERMAID_PASCAL_RE.findall("\n".join(body))) - MERMAID_KEYWORDS
    return sorted(word for word in words if not index.resolves(word))


def first_nonblank(lines: Sequence[str], start: int, end: int) -> int | None:
    for index in range(start, end):
        if lines[index].strip():
            return index
    return None


def add(
    findings: list[Finding],
    check: str,
    line: int,
    message: str,
    *,
    needs_index: bool = False,
    subject: str = "",
    also: frozenset[str] = frozenset(),
) -> None:
    findings.append(
        Finding(
            check=check,
            line=line,
            message=message,
            needs_index=needs_index,
            subject=subject,
            also=also,
        )
    )


def validate(
    path: Path,
    code_root: Path,
    *,
    report_crossflow: bool = False,
    index: CodeIndex | None = None,
    cited: set[str] | None = None,
) -> list[Finding]:
    """The document's findings. `index` is the code index to ask, built from `code_root` when
    none is given; `cited`, when given, receives every well-formed symbol the checks looked up."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    code = (
        index
        if index is not None
        else CodeIndex.build(code_root, display_root=REPO_ROOT)
    )
    asked: set[str] = set() if cited is None else cited
    # The index answered no while it could not read all the code: the answer may be wrong.
    unread = bool(code.not_checked)
    cite_code_of(code)

    def resolves(symbol: str) -> bool:
        asked.add(normalize_symbol(symbol))
        return code.resolves(symbol)

    def unread_file(file_name: str) -> bool:
        return code.is_unread(file_name)

    findings: list[Finding] = []

    sections, sections_by_name = parse_sections(lines)
    section_names = [section.name for section in sections]
    expected_names = [name for name in PERMITTED_SECTIONS if sections_by_name.get(name)]

    for name in REQUIRED_SECTIONS:
        count = len(sections_by_name.get(name, []))
        if count != 1:
            add(
                findings,
                "sections",
                1,
                f"required section '## {name}' occurs {count} times; expected exactly once",
            )
    for name in OPTIONAL_SECTIONS:
        count = len(sections_by_name.get(name, []))
        if count > 1:
            add(
                findings,
                "sections",
                1,
                f"optional section '## {name}' occurs {count} times; expected at most once",
            )
    unexpected = [name for name in section_names if name not in PERMITTED_SECTIONS]
    for name in unexpected:
        section = sections_by_name[name][0]
        add(
            findings,
            "sections",
            section.heading_line,
            f"unexpected H2 section '## {name}'",
        )
    if (
        not unexpected
        and all(len(sections_by_name.get(name, [])) == 1 for name in REQUIRED_SECTIONS)
        and all(len(sections_by_name.get(name, [])) <= 1 for name in OPTIONAL_SECTIONS)
        and section_names != expected_names
    ):
        add(
            findings,
            "sections",
            1,
            "required sections are not in canonical order",
        )

    canonical_sections = {
        name: occurrences[0]
        for name, occurrences in sections_by_name.items()
        if name in PERMITTED_SECTIONS and occurrences
    }
    provenance_section = canonical_sections.get("Provenance")
    if provenance_section is not None:
        for label in PROVENANCE_REQUIRED_BULLETS:
            bullet = re.compile(r"^- \*\*" + re.escape(label) + r"[^*]*:\*\*(.*)$")
            matched = [
                found
                for found in (
                    bullet.match(lines[i])
                    for i in range(provenance_section.start, provenance_section.end)
                )
                if found is not None
            ]
            if not matched:
                add(
                    findings,
                    "provenance",
                    provenance_section.heading_line,
                    f"Provenance is missing its '**{label}:**' bullet",
                )
            elif not any(found.group(1).strip() for found in matched):
                add(
                    findings,
                    "provenance",
                    provenance_section.heading_line,
                    f"Provenance bullet '**{label}:**' has no content",
                )

    tables: dict[str, MarkdownTable | None] = {
        name: first_table(lines, canonical_sections[name])
        if name in canonical_sections
        else None
        for name in TABLE_HEADERS
    }

    for name, expected_headers in TABLE_HEADERS.items():
        section = canonical_sections.get(name)
        table = tables[name]
        if section is None:
            continue
        allow_none = name == "Cross-flow scenarios"
        if table is None:
            if not (allow_none and section_is_none(lines, section)):
                add(
                    findings,
                    "sections",
                    section.heading_line,
                    f"section '## {name}' needs its canonical table",
                )
            continue
        if len(set(table.headers)) != len(table.headers):
            add(
                findings,
                "sections",
                table.header_line,
                f"section '## {name}' has duplicate headers",
            )
        if set(table.headers) != set(expected_headers) or len(table.headers) != len(
            expected_headers
        ):
            add(
                findings,
                "sections",
                table.header_line,
                f"section '## {name}' headers must be exactly: {' | '.join(expected_headers)}",
            )
        for line_number in table.malformed_rows:
            add(
                findings,
                "sections",
                line_number,
                f"section '## {name}' row has the wrong number of cells",
            )
        if not table.rows:
            add(
                findings,
                "sections",
                table.header_line,
                f"section '## {name}' table is empty",
            )
        for row in table.rows:
            if any(not cell.strip() for cell in row.cells):
                add(
                    findings,
                    "sections",
                    row.line,
                    f"section '## {name}' row has an empty cell",
                )

    scenario_rows: dict[str, tuple[TableRow, dict[str, str]]] = {}
    scenario_symbols: dict[str, set[str]] = {}
    scenario_hops: dict[str, str] = {}  # a scenario path's last step when it is a hop
    scenario_evidence_files: dict[str, set[str]] = {}
    scenario_table = tables.get("Scenarios")
    for row, values in row_dicts(scenario_table):
        sid = normalize_symbol(values.get("#", ""))
        if not SCENARIO_ID_RE.fullmatch(sid):
            add(findings, "sections", row.line, f"invalid scenario id '{sid}'")
            continue
        if sid in scenario_rows:
            add(findings, "sections", row.line, f"duplicate scenario id '{sid}'")
            continue
        scenario_rows[sid] = (row, values)

        class_name = normalize_symbol(values.get("class", "")).casefold()
        if class_name not in CLASS_VALUES:
            add(
                findings,
                "verdicts",
                row.line,
                f"{sid} has invalid class '{values.get('class', '')}'",
            )
        verdict = normalize_symbol(values.get("verdict", "")).upper()
        if verdict not in VERDICT_VALUES:
            add(
                findings,
                "verdicts",
                row.line,
                f"{sid} has invalid verdict '{values.get('verdict', '')}'",
            )

        steps = parse_path_symbols(values.get("path", ""))
        symbols = set(steps)
        scenario_symbols[sid] = symbols
        # A path may end in a hop into another repository; a hop anywhere else is a token.
        if steps and CONTRACT_RE.fullmatch(steps[-1]) and steps[-1] not in steps[:-1]:
            scenario_hops[sid] = steps[-1]
        for symbol in sorted(symbols):
            if symbol == scenario_hops.get(sid):
                continue
            if not SYMBOL_RE.fullmatch(symbol):
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"{sid} path token '{symbol}' is not a qualified symbol",
                )
            elif not resolves(symbol):
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"{sid} path symbol '{symbol}' does not resolve",
                    needs_index=unread,
                    subject=symbol,
                )

        evidence = normalize_symbol(values.get("evidence", ""))
        match = EVIDENCE_RE.fullmatch(evidence)
        if not match:
            add(
                findings,
                "evidence",
                row.line,
                f"{sid} evidence needs token and non-empty detail",
            )
        scenario_evidence_files[sid] = extract_file_refs(evidence)

    expansion_headings: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        match = H3_SCENARIO_RE.match(line)
        if match:
            expansion_headings.append((match.group(1), index))
    expansion_ids = {sid for sid, _ in expansion_headings}
    for sid in sorted(expansion_ids):
        occurrences = sum(candidate == sid for candidate, _ in expansion_headings)
        if occurrences > 1:
            add(
                findings,
                "verdicts",
                1,
                f"scenario {sid} has {occurrences} expansions; expected at most one",
            )

    expansion_claims: list[tuple[str, TableRow, dict[str, str]]] = []
    for position, (sid, heading_index) in enumerate(expansion_headings):
        next_expansion = (
            expansion_headings[position + 1][1]
            if position + 1 < len(expansion_headings)
            else len(lines)
        )
        next_h2 = next(
            (
                index
                for index in range(heading_index + 1, len(lines))
                if H2_RE.match(lines[index])
            ),
            len(lines),
        )
        end = min(next_expansion, next_h2)
        expansion = Section(
            name=sid,
            heading_line=heading_index + 1,
            start=heading_index + 1,
            end=end,
        )
        if sid not in scenario_rows:
            add(
                findings,
                "verdicts",
                heading_index + 1,
                f"expansion {sid} has no scenario row",
            )
        expansion_table = first_table(lines, expansion)
        if expansion_table is None:
            add(
                findings,
                "sections",
                heading_index + 1,
                f"expansion {sid} needs its canonical step table",
            )
            continue
        if set(expansion_table.headers) != set(EXPANSION_HEADERS) or len(
            expansion_table.headers
        ) != len(EXPANSION_HEADERS):
            add(
                findings,
                "sections",
                expansion_table.header_line,
                f"expansion headers must be exactly: {' | '.join(EXPANSION_HEADERS)}",
            )
            continue
        if not expansion_table.rows:
            add(
                findings,
                "sections",
                expansion_table.header_line,
                f"expansion {sid} table is empty",
            )
        for expansion_row, values in row_dicts(expansion_table):
            expansion_claims.append((sid, expansion_row, values))
            symbols = parse_symbol_list(values.get("symbol", ""))
            for symbol in symbols:
                if names_outside_code(symbol):
                    continue
                well_formed = bool(SYMBOL_RE.fullmatch(symbol))
                if not well_formed or not resolves(symbol):
                    add(
                        findings,
                        "symbols",
                        expansion_row.line,
                        f"expansion {sid} symbol '{symbol}' does not resolve",
                        needs_index=well_formed and unread,
                        subject=symbol,
                    )
                elif sid in scenario_symbols and not any(
                    symbol_related(symbol, path_symbol)
                    for path_symbol in scenario_symbols[sid]
                ):
                    add(
                        findings,
                        "symbols",
                        expansion_row.line,
                        f"expansion {sid} symbol '{symbol}' is absent from its scenario path",
                    )
        if sid in scenario_rows:
            verdict = normalize_symbol(scenario_rows[sid][1].get("verdict", "")).upper()
            expansion_text = "\n".join(lines[expansion.start : expansion.end])
            if verdict == "UNKNOWN" and not re.search(
                r"\*\*Unresolved:\*\*\s*\S",
                expansion_text,
            ):
                add(
                    findings,
                    "verdicts",
                    heading_index + 1,
                    f"UNKNOWN expansion {sid} needs a non-empty Unresolved field",
                )
    for sid, (row, values) in scenario_rows.items():
        verdict = normalize_symbol(values.get("verdict", "")).upper()
        if verdict == "UNKNOWN" and sid not in expansion_ids:
            add(
                findings,
                "verdicts",
                row.line,
                f"UNKNOWN scenario {sid} needs a '### {sid} — …' expansion",
            )

    verdict_counts = {verdict: 0 for verdict in VERDICT_VALUES}
    for _, values in scenario_rows.values():
        verdict = normalize_symbol(values.get("verdict", "")).upper()
        if verdict in verdict_counts:
            verdict_counts[verdict] += 1
    distribution_line = next(
        (
            index + 1
            for index, line in enumerate(lines)
            if "Verdict distribution:" in line
        ),
        1,
    )
    distribution_match = re.search(
        r"Verdict distribution[:]\s*PASS\s+(\d+)\s*·\s*UNKNOWN\s+(\d+)\s*·\s*FAIL\s+(\d+)",
        text.replace("**", ""),
        re.IGNORECASE,
    )
    if distribution_match is None:
        add(
            findings,
            "distribution",
            distribution_line,
            "missing canonical 'Verdict distribution: PASS N · UNKNOWN N · FAIL N' line",
        )
    else:
        reported = {
            "PASS": int(distribution_match.group(1)),
            "UNKNOWN": int(distribution_match.group(2)),
            "FAIL": int(distribution_match.group(3)),
        }
        if reported != verdict_counts:
            add(
                findings,
                "distribution",
                distribution_line,
                f"verdict distribution {reported} does not match scenario rows {verdict_counts}",
            )

    all_scenarios = set(scenario_rows)

    # Cross-document id resolution (tasks/TECH-cross-document-id-resolution.md): a
    # cross-flow row's cell 1 is a scenario id the "owning flow" cell claims belongs to a
    # SIBLING document. Shape-checking (TABLE_HEADERS above) cannot see a wrong id; this opens
    # the sibling and resolves it. Two-pass so a row's "found in another cited sibling" search
    # covers siblings cited later in the same table, not only earlier ones.
    crossflow_rows = row_dicts(tables.get("Cross-flow scenarios"))
    sibling_of_row: dict[int, Path | None] = {}
    sibling_cache: dict[Path, tuple[dict[str, str], set[str]]] = {}
    for row, values in crossflow_rows:
        sibling_path = resolve_cross_flow_sibling(values.get("owning flow", ""), path)
        sibling_of_row[row.line] = sibling_path
        if sibling_path is not None and sibling_path not in sibling_cache:
            sibling_cache[sibling_path] = load_cross_flow_sibling(sibling_path)
    for row, values in crossflow_rows:
        target = normalize_symbol(values.get("scenario", ""))
        owning_raw = values.get("owning flow", "")
        owning_display = normalize_symbol(owning_raw) or owning_raw
        sibling_path = sibling_of_row[row.line]
        if sibling_path is None:
            add(
                findings,
                "crossflow",
                row.line,
                f"cross-flow row cites owning flow '{owning_display}' which does not resolve "
                "to a file (tried the repo root and this document's own directory)",
            )
            continue
        sibling_scenarios, sibling_back = sibling_cache[sibling_path]
        if target not in sibling_scenarios:
            elsewhere = next(
                (
                    other
                    for other, (other_scenarios, _back) in sibling_cache.items()
                    if other != sibling_path and target in other_scenarios
                ),
                None,
            )
            location = (
                f"; it exists instead in '{elsewhere.name}'"
                if elsewhere is not None
                else " (not found in any other flow map this document cites either)"
            )
            add(
                findings,
                "crossflow",
                row.line,
                f"cross-flow row cites '{target}' as owned by '{owning_display}', but that "
                f"document has no such scenario row{location}",
            )
            if report_crossflow:
                print(
                    f"[crossflow-report] {path.name}:{row.line}: {target} -> "
                    f"{owning_display} :: UNRESOLVED{location}"
                )
            continue

        contribution = values.get("this document's contribution", "")
        named_here = {
            match
            for match in SCENARIO_ID_SEARCH_RE.findall(contribution)
            if match in all_scenarios
        }
        if named_here & sibling_back:
            reciprocity = "strict"
        elif sibling_back & all_scenarios:
            reciprocity = "doc-level"
        else:
            reciprocity = "none"
            add(
                findings,
                "crossflow",
                row.line,
                f"cross-flow row to '{target}' ('{owning_display}') has no back-pointer: that "
                "document's own Cross-flow scenarios table names no scenario of this one",
            )
        if report_crossflow:
            print(
                f"[crossflow-report] {path.name}:{row.line}: {target} -> {owning_display} :: "
                f"trigger={sibling_scenarios[target]!r}  reciprocity={reciprocity}"
            )

    runtime_table = tables.get("Runtime applicability")
    runtime_rows = row_dicts(runtime_table)
    runtime_file_scenarios: dict[str, set[str]] = {}
    for row, values in runtime_rows:
        profile = normalize_symbol(values.get("profile", ""))
        reachable_raw = normalize_symbol(values.get("reachable scenarios", ""))
        unreachable_raw = normalize_symbol(values.get("unreachable scenarios", ""))
        evidence = normalize_symbol(values.get("evidence", ""))
        evidence_match = EVIDENCE_RE.fullmatch(evidence)
        if not evidence_match:
            add(
                findings,
                "evidence",
                row.line,
                f"runtime profile '{profile}' evidence needs token and non-empty detail",
            )

        reachable_unknown = reachable_raw.upper() == "UNKNOWN"
        unreachable_unknown = unreachable_raw.upper() == "UNKNOWN"
        if reachable_unknown or unreachable_unknown:
            if not (reachable_unknown and unreachable_unknown):
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"runtime profile '{profile}' must put UNKNOWN in both scenario cells",
                )
            profile_scenarios = all_scenarios
        else:
            reachable = parse_scenario_ids(reachable_raw)
            unreachable = parse_scenario_ids(unreachable_raw)
            overlap = reachable & unreachable
            omitted = all_scenarios - reachable - unreachable
            unknown_refs = (reachable | unreachable) - all_scenarios
            if overlap:
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"runtime profile '{profile}' puts scenarios in both sets: {', '.join(sorted(overlap))}",
                )
            if omitted:
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"runtime profile '{profile}' omits scenarios: {', '.join(sorted(omitted))}",
                )
            if unknown_refs:
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"runtime profile '{profile}' cites unknown scenarios: {', '.join(sorted(unknown_refs))}",
                )
            profile_scenarios = reachable | unreachable
        for file_name in extract_file_refs(evidence):
            runtime_file_scenarios.setdefault(file_name, set()).update(
                profile_scenarios
            )

    invariant_rows: dict[str, tuple[TableRow, dict[str, str]]] = {}
    invariant_order: list[int] = []
    invariant_table = tables.get("Invariants")
    for row, values in row_dicts(invariant_table):
        iid = normalize_symbol(values.get("#", ""))
        symbol = normalize_symbol(values.get("symbol", ""))
        if not INVARIANT_ID_RE.fullmatch(iid):
            add(findings, "index", row.line, f"invalid invariant id '{iid}'")
            continue
        if iid in invariant_rows:
            add(findings, "index", row.line, f"duplicate invariant id '{iid}'")
            continue
        invariant_rows[iid] = (row, values)
        # Invariant ids must ASCEND in reading order. The hazard is not aesthetic: an
        # editor adding the next invariant reads the LAST row to pick the next number,
        # so a row parked out of position makes the last id lower than the maximum and
        # the next append silently mints a duplicate -- in a table the Symbol index,
        # Call graph and Cross-flow sections all reference by id. Found in 3 of 19
        # documents on 2026-09-10 (INV-1 review, FINDING 3), each one append away
        # from a collision. The remedy for a violation is to MOVE the row, never to
        # renumber it, which is why the message says so.
        if invariant_order and int(iid.split("-")[1]) <= invariant_order[-1]:
            add(
                findings,
                "index",
                row.line,
                f"invariant id '{iid}' does not ascend "
                f"(previous row was INV-{invariant_order[-1]:02d}); "
                "reposition the row -- never renumber, ids are cross-referenced",
            )
        invariant_order.append(int(iid.split("-")[1]))
        well_formed = bool(SYMBOL_RE.fullmatch(symbol))
        if not well_formed or not resolves(symbol):
            add(
                findings,
                "symbols",
                row.line,
                f"invariant {iid} symbol '{symbol}' does not resolve",
                needs_index=well_formed and unread,
                subject=symbol,
            )

    call_rows: list[tuple[TableRow, dict[str, str]]] = row_dicts(
        tables.get("Call graph")
    )
    incoming: dict[str, set[str]] = {}
    call_file_scenarios: dict[str, set[str]] = {}
    seen_edges: set[tuple[str, str, str]] = set()
    for row, values in call_rows:
        caller = normalize_symbol(values.get("caller", ""))
        callee = normalize_symbol(values.get("callee", ""))
        site = normalize_repo_path(values.get("site", ""))
        refs_raw = values.get("scenarios", "")
        refs = parse_scenario_ids(refs_raw)

        caller_external = names_outside_code(caller)
        caller_well_formed = bool(SYMBOL_RE.fullmatch(caller))
        if not caller_external and (not caller_well_formed or not resolves(caller)):
            add(
                findings,
                "symbols",
                row.line,
                f"call-graph caller '{caller}' does not resolve",
                needs_index=caller_well_formed and unread,
                subject=caller,
            )
        # The callee may be a hop: the edge leaves this repository there.
        callee_well_formed = bool(SYMBOL_RE.fullmatch(callee))
        if not CONTRACT_RE.fullmatch(callee) and (
            not callee_well_formed or not resolves(callee)
        ):
            add(
                findings,
                "symbols",
                row.line,
                f"call-graph callee '{callee}' does not resolve",
                needs_index=callee_well_formed and unread,
                subject=callee,
            )
        if site is None or not repo_file_exists(site):
            add(
                findings,
                "symbols",
                row.line,
                f"call-graph site '{values.get('site', '')}' is not an existing repository file",
            )
        elif not caller_external and site not in code.files_for(caller):
            add(
                findings,
                "symbols",
                row.line,
                f"call-graph site '{site}' does not contain caller '{caller}'",
                needs_index=unread_file(site),
                subject=caller,
            )

        if not refs and not is_none_cell(refs_raw):
            add(
                findings,
                "symbols",
                row.line,
                "call-graph scenarios must cite IDs or '_none_'",
            )
        unknown_refs = refs - all_scenarios
        if unknown_refs:
            add(
                findings,
                "symbols",
                row.line,
                f"call-graph edge cites unknown scenarios: {', '.join(sorted(unknown_refs))}",
            )
        for sid in refs & all_scenarios:
            path_symbols = scenario_symbols.get(sid, set())
            if not any(symbol_related(callee, symbol) for symbol in path_symbols):
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"call-graph callee '{callee}' is absent from {sid}'s path",
                )
            if not caller_external and not any(
                symbol_related(caller, symbol) for symbol in path_symbols
            ):
                add(
                    findings,
                    "symbols",
                    row.line,
                    f"call-graph caller '{caller}' is absent from {sid}'s path",
                )

        edge = (caller, callee, site or values.get("site", ""))
        if edge in seen_edges:
            add(
                findings,
                "index",
                row.line,
                f"duplicate direct call edge {caller} → {callee}",
            )
        seen_edges.add(edge)
        incoming.setdefault(callee, set()).add(caller)
        if site is not None:
            call_file_scenarios.setdefault(site, set()).update(refs)

    index_rows: dict[str, tuple[TableRow, dict[str, str]]] = {}
    index_file_by_symbol: dict[str, str] = {}
    for row, values in row_dicts(tables.get("Symbol index")):
        symbol = normalize_symbol(values.get("symbol", ""))
        file_name = normalize_repo_path(values.get("file", ""))
        if symbol in index_rows:
            add(findings, "index", row.line, f"duplicate symbol-index row '{symbol}'")
            continue
        index_rows[symbol] = (row, values)

        called_by_raw = values.get("called by", "")
        declared_callers = set(parse_symbol_list(called_by_raw))
        well_formed = bool(SYMBOL_RE.fullmatch(symbol))
        if not well_formed or not resolves(symbol):
            # With no caller declared, the index check's callable rule asks this symbol too, and
            # cannot be settled while the symbol may be in unread code.
            add(
                findings,
                "symbols",
                row.line,
                f"indexed symbol '{symbol}' does not resolve",
                needs_index=well_formed and unread,
                subject=symbol,
                also=frozenset() if declared_callers else frozenset({"index"}),
            )
        if file_name is None or not repo_file_exists(file_name):
            add(
                findings,
                "symbols",
                row.line,
                f"indexed file '{values.get('file', '')}' is not an existing repository file",
            )
        elif code.resolves(symbol) and file_name not in code.files_for(symbol):
            add(
                findings,
                "symbols",
                row.line,
                f"indexed file '{file_name}' does not contain '{symbol}'",
                needs_index=unread_file(file_name),
                subject=symbol,
            )
        else:
            if file_name is not None:
                index_file_by_symbol[symbol] = file_name

        declared_scenarios = parse_scenario_ids(values.get("scenarios", ""))
        unknown_refs = declared_scenarios - all_scenarios
        if unknown_refs:
            add(
                findings,
                "symbols",
                row.line,
                f"symbol '{symbol}' cites unknown scenarios: {', '.join(sorted(unknown_refs))}",
            )
        expected_scenarios = {
            sid
            for sid, symbols in scenario_symbols.items()
            if any(symbol_related(symbol, candidate) for candidate in symbols)
        }
        if declared_scenarios != expected_scenarios:
            add(
                findings,
                "index",
                row.line,
                f"symbol '{symbol}' scenarios {sorted(declared_scenarios)} do not match paths {sorted(expected_scenarios)}",
            )

        invariant_refs = parse_invariant_ids(values.get("invariants", ""))
        unknown_invariants = invariant_refs - set(invariant_rows)
        if unknown_invariants:
            add(
                findings,
                "index",
                row.line,
                f"symbol '{symbol}' cites unknown invariants: {', '.join(sorted(unknown_invariants))}",
            )

        for caller in sorted(declared_callers):
            if names_outside_code(caller):
                continue
            well_formed = bool(SYMBOL_RE.fullmatch(caller))
            if not well_formed or not resolves(caller):
                add(
                    findings,
                    "index",
                    row.line,
                    f"called-by symbol '{caller}' does not resolve",
                    needs_index=well_formed and unread,
                    subject=caller,
                )
        expected_callers = {
            caller
            for callee, callers in incoming.items()
            if symbol_related(symbol, callee)
            for caller in callers
        }
        if declared_callers != expected_callers:
            add(
                findings,
                "index",
                row.line,
                f"symbol '{symbol}' called-by {sorted(declared_callers)} does not match incoming edges {sorted(expected_callers)}",
            )
        if not declared_callers and code.is_callable(symbol):
            add(
                findings,
                "index",
                row.line,
                f"callable '{symbol}' needs an incoming call edge or explicit external caller",
            )

    for sid, symbols in scenario_symbols.items():
        for symbol in sorted(symbols):
            if symbol == scenario_hops.get(sid):
                continue  # a hop names no symbol of this repository, so no index row
            if not any(symbol_related(symbol, indexed) for indexed in index_rows):
                line = scenario_rows[sid][0].line
                add(
                    findings,
                    "index",
                    line,
                    f"{sid} path symbol '{symbol}' is missing from the symbol index",
                )

    for iid, (row, values) in invariant_rows.items():
        symbol = normalize_symbol(values.get("symbol", ""))
        matching = [
            indexed for indexed in index_rows if symbol_related(symbol, indexed)
        ]
        if not matching:
            add(
                findings,
                "index",
                row.line,
                f"invariant {iid} symbol '{symbol}' is missing from the symbol index",
            )
        elif not any(
            iid in parse_invariant_ids(index_rows[indexed][1].get("invariants", ""))
            for indexed in matching
        ):
            add(
                findings,
                "index",
                row.line,
                f"invariant {iid} is not linked back from the symbol index",
            )

    diagram_section = canonical_sections.get("Diagrams")
    blocks = mermaid_blocks(lines)
    diagram_blocks = [
        block
        for block in blocks
        if diagram_section is not None
        and diagram_section.start <= block.start < diagram_section.end
    ]
    for block in blocks:
        if block not in diagram_blocks:
            add(
                findings,
                "sections",
                block.start + 1,
                "Mermaid blocks belong only under '## Diagrams'",
            )
    if (
        diagram_section is not None
        and not diagram_blocks
        and not section_is_none(lines, diagram_section)
    ):
        add(
            findings,
            "sections",
            diagram_section.heading_line,
            "Diagrams must contain Mermaid or '_none_'",
        )

    authoritative_symbols = set(index_rows)
    for symbols in scenario_symbols.values():
        authoritative_symbols.update(symbols)
    for block in diagram_blocks:
        for token in sorted(diagram_code_tokens(block.body, code)):
            if not any(
                symbol_related(token, symbol) for symbol in authoritative_symbols
            ):
                add(
                    findings,
                    "diagram",
                    block.start + 1,
                    f"diagram code symbol '{token}' is absent from scenarios and symbol index",
                )
        # A PascalCase word that resolves nowhere is no code token while the index read all
        # the code. While it could not, the word may name a symbol in the unread code, and
        # neither this check nor the legend check can be settled: one finding for the diagram,
        # which a run limited to either check selects.
        words = unresolved_diagram_words(block.body, code) if unread else []
        if words:
            add(
                findings,
                "diagram",
                block.start + 1,
                "diagram words "
                + ", ".join(f"'{word}'" for word in words)
                + " resolve in none of the code the index read",
                needs_index=True,
                subject=", ".join(words),
                also=frozenset({"legends"}),
            )

    legend_file_scenarios: dict[str, set[str]] = {}
    for block in diagram_blocks:
        legend_heading = first_nonblank(
            lines, block.end + 1, diagram_section.end if diagram_section else len(lines)
        )
        # A retained diagram no longer needs an adjacent legend (improvement-plan item 2):
        # with no legend heading there is nothing to validate, so skip silently. A legend
        # the author DOES write is still checked in full below.
        if legend_heading is None or not lines[legend_heading].startswith(
            "### Legend —"
        ):
            continue
        table_start = first_nonblank(
            lines,
            legend_heading + 1,
            diagram_section.end if diagram_section else len(lines),
        )
        legend_table = (
            parse_table_at(
                lines,
                table_start,
                diagram_section.end if diagram_section else len(lines),
            )
            if table_start is not None
            else None
        )
        if legend_table is None:
            continue
        if set(legend_table.headers) != set(LEGEND_HEADERS) or len(
            legend_table.headers
        ) != len(LEGEND_HEADERS):
            add(
                findings,
                "legends",
                legend_table.header_line,
                f"legend headers must be exactly: {' | '.join(LEGEND_HEADERS)}",
            )
            continue
        if not legend_table.rows:
            add(findings, "legends", legend_table.header_line, "legend table is empty")
            continue

        legend_symbols: set[str] = set()
        for legend_row, values in row_dicts(legend_table):
            symbols = parse_symbol_list(values.get("symbol", ""))
            refs = parse_scenario_ids(values.get("scenarios", ""))
            unknown_refs = refs - all_scenarios
            if unknown_refs:
                add(
                    findings,
                    "legends",
                    legend_row.line,
                    f"legend cites unknown scenarios: {', '.join(sorted(unknown_refs))}",
                )
            if not refs:
                add(
                    findings,
                    "legends",
                    legend_row.line,
                    "legend row must cite a local scenario",
                )
            file_raw = values.get("file", "")
            for symbol in symbols:
                legend_symbols.add(symbol)
                if names_outside_code(symbol):
                    if not is_none_cell(file_raw):
                        add(
                            findings,
                            "legends",
                            legend_row.line,
                            "external legend symbols use '—' for file",
                        )
                    continue
                well_formed = bool(SYMBOL_RE.fullmatch(symbol))
                if not well_formed or not resolves(symbol):
                    add(
                        findings,
                        "symbols",
                        legend_row.line,
                        f"legend symbol '{symbol}' does not resolve",
                        needs_index=well_formed and unread,
                        subject=symbol,
                    )
                    continue
                file_name = normalize_repo_path(file_raw)
                if file_name is None or not repo_file_exists(file_name):
                    add(
                        findings,
                        "symbols",
                        legend_row.line,
                        f"legend file '{file_raw}' is not an existing repository file",
                    )
                elif file_name not in code.files_for(symbol):
                    add(
                        findings,
                        "symbols",
                        legend_row.line,
                        f"legend file '{file_name}' does not contain '{symbol}'",
                        needs_index=unread_file(file_name),
                        subject=symbol,
                    )
                else:
                    legend_file_scenarios.setdefault(file_name, set()).update(refs)
                if refs and not any(
                    any(
                        symbol_related(symbol, path_symbol)
                        for path_symbol in scenario_symbols.get(sid, set())
                    )
                    for sid in refs & all_scenarios
                ):
                    add(
                        findings,
                        "legends",
                        legend_row.line,
                        f"legend symbol '{symbol}' maps to no cited scenario path",
                    )

        for token in sorted(diagram_code_tokens(block.body, code)):
            if not any(symbol_related(token, symbol) for symbol in legend_symbols):
                add(
                    findings,
                    "legends",
                    block.start + 1,
                    f"diagram symbol '{token}' is missing from its legend",
                )

    expected_coverage: dict[str, set[str]] = {}

    def cite_file(file_name: str, refs: Iterable[str]) -> None:
        expected_coverage.setdefault(file_name, set()).update(refs)

    for symbol, file_name in index_file_by_symbol.items():
        refs = {
            sid
            for sid, symbols in scenario_symbols.items()
            if any(symbol_related(symbol, candidate) for candidate in symbols)
        }
        cite_file(file_name, refs)
    for file_name, refs in call_file_scenarios.items():
        cite_file(file_name, refs)
    for sid, file_names in scenario_evidence_files.items():
        for file_name in file_names:
            cite_file(file_name, {sid})
    for file_name, refs in runtime_file_scenarios.items():
        cite_file(file_name, refs)
    for file_name, refs in legend_file_scenarios.items():
        cite_file(file_name, refs)

    coverage_rows: dict[str, tuple[TableRow, dict[str, str]]] = {}
    for row, values in row_dicts(tables.get("Coverage")):
        file_name = normalize_repo_path(values.get("file", ""))
        if file_name is None:
            add(
                findings,
                "symbols",
                row.line,
                f"coverage file '{values.get('file', '')}' is not repository-relative",
            )
            continue
        if file_name in coverage_rows:
            add(findings, "index", row.line, f"duplicate coverage row '{file_name}'")
            continue
        coverage_rows[file_name] = (row, values)
        if not repo_file_exists(file_name):
            add(
                findings,
                "symbols",
                row.line,
                f"coverage file '{file_name}' does not exist",
            )
        declared = parse_scenario_ids(values.get("scenarios", ""))
        if not declared and not is_none_cell(values.get("scenarios", "")):
            add(
                findings,
                "symbols",
                row.line,
                "coverage scenarios must cite IDs or '_none_'",
            )
        unknown_refs = declared - all_scenarios
        if unknown_refs:
            add(
                findings,
                "symbols",
                row.line,
                f"coverage row cites unknown scenarios: {', '.join(sorted(unknown_refs))}",
            )
        expected = expected_coverage.get(file_name, set())
        if declared != expected:
            add(
                findings,
                "index",
                row.line,
                f"coverage for '{file_name}' {sorted(declared)} does not match cited use {sorted(expected)}",
            )

    for file_name, refs in sorted(expected_coverage.items()):
        if file_name not in coverage_rows:
            add(
                findings,
                "symbols",
                1,
                f"cited file '{file_name}' is missing from Coverage (scenarios: {', '.join(sorted(refs)) or '_none_'})",
            )

    # A universal word covers a whole set. When the row that says it cites a file whose Coverage
    # note does not open with "read in full", the set was not read through, so the word claims
    # more than the author saw. The note is the only read-status the document records.
    partly_read = {
        file_name
        for file_name, (_row, values) in coverage_rows.items()
        if not reads_in_full(values.get("coverage note", ""))
    }
    claim_rows: list[tuple[str, TableRow, dict[str, str], set[str]]] = [
        (f"scenario {sid}", row, values, scenario_symbols.get(sid, set()))
        for sid, (row, values) in scenario_rows.items()
    ]
    claim_rows += [
        (
            f"expansion {sid}",
            row,
            values,
            set(parse_symbol_list(values.get("symbol", ""))),
        )
        for sid, row, values in expansion_claims
    ]
    claim_rows += [
        (f"invariant {iid}", row, values, {normalize_symbol(values.get("symbol", ""))})
        for iid, (row, values) in invariant_rows.items()
    ]
    for label, row, values, row_symbols in claim_rows:
        words = universal_words(values.values())
        if not words:
            continue
        cited = {
            file_name
            for symbol in row_symbols
            for indexed, file_name in index_file_by_symbol.items()
            if symbol_related(symbol, indexed)
        }
        for cell in values.values():
            cited |= extract_file_refs(cell)
        unread = sorted(cited & partly_read)
        if unread:
            quoted = ", ".join(f"'{word}'" for word in sorted(set(words)))
            add(
                findings,
                "quantifiers",
                row.line,
                f"{label} uses the universal word {quoted} but cites {', '.join(unread)}, "
                "whose Coverage note does not start 'read in full': narrow the word, or read "
                "the file through and record that in the note",
            )

    unknown_scenarios = {
        sid
        for sid, (_, values) in scenario_rows.items()
        if normalize_symbol(values.get("verdict", "")).upper() == "UNKNOWN"
    }
    allowed_uncertainty_lines = {
        row.line for sid, (row, _) in scenario_rows.items() if sid in unknown_scenarios
    }
    for row, values in runtime_rows:
        if (
            normalize_symbol(values.get("reachable scenarios", "")).upper() == "UNKNOWN"
            and normalize_symbol(values.get("unreachable scenarios", "")).upper()
            == "UNKNOWN"
        ):
            allowed_uncertainty_lines.add(row.line)

    current_expansion: str | None = None
    in_fence = False
    invariant_lines = {row.line for row, _ in row_dicts(invariant_table)}
    for index, line in enumerate(lines):
        line_number = index + 1
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        h3_match = H3_SCENARIO_RE.match(line)
        if h3_match:
            current_expansion = h3_match.group(1)
        elif line.startswith("##") or (line.startswith("###") and h3_match is None):
            current_expansion = None
        allowed_uncertainty = (
            line_number in allowed_uncertainty_lines
            or current_expansion in unknown_scenarios
        )
        searchable = tone_text(line)
        for label, pattern in BANNED_TONE_PATTERNS:
            if pattern.search(searchable):
                add(
                    findings,
                    "tone",
                    line_number,
                    f"banned tone phrase '{label}'",
                )
        if not allowed_uncertainty:
            for label, pattern in UNCERTAINTY_PATTERNS:
                if pattern.search(searchable):
                    add(
                        findings,
                        "tone",
                        line_number,
                        f"uncertainty phrase '{label}' needs an UNKNOWN context",
                    )
        if SHOULD_RE.search(searchable) and line_number not in invariant_lines:
            add(
                findings,
                "tone",
                line_number,
                "'should' is allowed only in an invariant row with a consequence",
            )

    return sorted(
        findings,
        key=lambda finding: (
            finding.line,
            CHECKS.index(finding.check),
            finding.message,
        ),
    )


def selected_findings(
    findings: Sequence[Finding], selected: str | None
) -> list[Finding]:
    return [
        finding
        for finding in findings
        if selected is None
        or finding.check == selected
        or (finding.needs_index and selected in finding.also)
    ]


def render_findings(
    path: Path,
    findings: Sequence[Finding],
    selected: str | None,
    not_checked: Sequence[Unread] = (),
) -> int:
    """Print the findings of the selected check (of every check when none is selected) and
    return how many of them fail the run: a report-only check fails it only when selected.

    While the code index could not read some of the code, a finding it flagged prints as
    `NOT CHECKED <subject> (<each unread entry>)` in place of its message: it is neither a
    pass nor a missing symbol. Every other finding prints as it always has."""
    visible = selected_findings(findings, selected)
    for finding in visible:
        try:
            display = path.resolve().relative_to(REPO_ROOT).as_posix()
        except ValueError:
            display = str(path)
        message = finding.message
        if finding.needs_index and not_checked:
            message = f"NOT CHECKED {finding.subject} ({causes(not_checked)})"
        # A finding selected for another check it answers for prints under that check's name.
        label = selected if selected in finding.also else finding.check
        print(f"[{label}] {display}:{finding.line}: {message}")
    return sum(
        1
        for finding in visible
        if finding.check not in REPORT_ONLY_CHECKS or finding.check == selected
    )


def symbol_report(code: CodeIndex, cited: Iterable[str]) -> list[str]:
    """`<symbol>: <kind> at <file>:<line>` for each cited symbol the code index located, one
    line per declaration it found, in symbol order. A symbol it did not find has no line: its
    finding says so."""
    return [
        f"{symbol}: {place.kind} at {printable(place.file)}:{place.line}"
        for symbol in sorted(cited)
        for place in code.locate(symbol)
    ]


def _run_probes(project: Path, checker: Path) -> int:
    fixtures = project / "scripts/fixtures/flow_map"
    conformant = fixtures / "conformant.md"
    failures = 0
    for case in PROBE_CASES:
        checker_parts = [
            f'"{sys.executable}"',
            "-B",
            "-E",
            f'"{Path(__file__).resolve()}"',
            '"{file}"',
        ]
        if case.check is not None:
            checker_parts.extend(("--check", case.check))
        checker_parts.extend(("--project-root", f'"{project}"', "--code-root", "src"))
        checker_cmd = " ".join(checker_parts)
        command = [
            sys.executable,
            "-B",
            "-E",
            str(checker),
            "--cmd",
            checker_cmd,
            "--positive",
            str(fixtures / case.positive),
            "--negative",
            str(conformant),
            "--expect-positive-exact",
            str(case.expected),
            "--label",
            case.label,
        ]
        completed = subprocess.run(
            command,
            cwd=project,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.stderr:
            print(completed.stderr, end="", file=sys.stderr)
        if completed.returncode != 0:
            failures += 1
    if failures:
        print(f"flow-map probe manifest: {failures} probe(s) failed", file=sys.stderr)
        return 1
    print(f"flow-map probe manifest: PASS ({len(PROBE_CASES)} exact probe pairs)")
    return 0


def run_probes(core_root: str | None) -> int:
    checker = core_script(core_root, PROBE_CHECKER)
    with probe_project() as project:
        return _run_probes(project, checker)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", nargs="?", type=Path)
    parser.add_argument("--project-root", type=Path, action=Once)
    parser.add_argument("--code-root", type=Path, action=Once)
    parser.add_argument(
        "--core-root",
        action=Once,
        help="the installed folder of the Core plugin: --probe-stamps starts its probe checker",
    )
    parser.add_argument(
        "--check",
        action=Once,
        choices=CHECKS,
        help=(
            "print only this check's findings. A report-only check ("
            + ", ".join(sorted(REPORT_ONLY_CHECKS))
            + ") is printed by the default run without failing it, and fails the run "
            "when selected here"
        ),
    )
    parser.add_argument(
        "--probe-stamps",
        action="store_true",
        help="execute every exact positive/negative probe pair",
    )
    parser.add_argument(
        "--report-crossflow",
        action="store_true",
        help=(
            "print every cross-flow row's resolved trigger text and reciprocity class "
            "(strict/doc-level/none); findings are unchanged, this only adds diagnostic lines"
        ),
    )
    parser.add_argument(
        "--report-symbols",
        action="store_true",
        help=(
            "print each cited symbol the code index found as '<symbol>: <kind> at "
            "<file>:<line>'; findings are unchanged, this only adds report lines"
        ),
    )
    parser.add_argument(
        "--languages",
        action=Once,
        type=parsers_named,
        metavar="LANGUAGE[,LANGUAGE...]",
        help=LANGUAGES_HELP,
    )
    args = parser.parse_args(argv)
    # Set here: a default in add_argument would read to Once as a first value.
    if args.project_root is None:
        args.project_root = REPO_ROOT
    if not args.probe_stamps and args.document is None:
        parser.error("document is required unless --probe-stamps is used")
    if args.probe_stamps and args.document is not None:
        parser.error("document cannot be combined with --probe-stamps")
    return args


def configure(project_root: Path, code_root: Path | None = None) -> None:
    """Select consumer paths without changing immutable plugin resources."""
    global REPO_ROOT, DEFAULT_CODE_ROOT
    REPO_ROOT = project_root.resolve()
    DEFAULT_CODE_ROOT = (code_root or REPO_ROOT).resolve()
    global FILE_REF_RE, FILE_REF_PREFIX
    relative = DEFAULT_CODE_ROOT.relative_to(REPO_ROOT)
    # Limit references to the declared source tree and documentation surfaces.
    # An unrelated package-cache path in prose is not a project Coverage claim.
    prefixes = {"tests", "scripts", "docs", ".ai", ".specs"}
    if relative.parts:
        prefixes.add(relative.parts[0])
        FILE_REF_PREFIX = (
            "(?:" + "|".join(re.escape(p) for p in sorted(prefixes)) + ")/"
        )
    else:
        FILE_REF_PREFIX = ANY_FOLDER_PREFIX
    # `validate()` adds the suffixes of the languages its code index read.
    FILE_REF_RE = file_ref_re(FILE_REF_PREFIX)


CODE_ROOT_HINT = (
    "hint: --code-root was not given, so the project root is the code root and a cited "
    "file under any directory (for example tasks/) needs a Coverage row; if the source "
    "tree is a subdirectory, pass --code-root <dir>."
)


def main(argv: Sequence[str] | None = None) -> int:
    # Findings carry non-ASCII (e.g. the '### Legend — …' heading). On a Windows console
    # whose code page lacks them, print() would raise and abort the run mid-way, so the
    # probe counter would see a traceback instead of findings. Force UTF-8 out.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    # Read before the lines below overwrite it: the hint is for a run that never named a code root.
    code_root_given = args.code_root is not None
    configure(
        args.project_root,
        (args.project_root / args.code_root)
        if args.code_root is not None
        else (
            DEFAULT_CODE_ROOT
            if args.project_root.resolve() == REPO_ROOT
            else args.project_root
        ),
    )
    args.code_root = DEFAULT_CODE_ROOT
    if getattr(args, "document", None) is not None:
        args.document = REPO_ROOT / args.document
    if not REPO_ROOT.is_dir():
        print(f"project root not found: {REPO_ROOT}", file=sys.stderr)
        return 2

    if args.probe_stamps:
        return run_probes(args.core_root)
    assert args.document is not None
    if not args.document.is_file():
        print(f"flow-map document not found: {args.document}", file=sys.stderr)
        return 2
    if not args.code_root.is_dir():
        print(f"code root not found: {args.code_root}", file=sys.stderr)
        return 2
    code = index_for(args.code_root, args.languages, display_root=REPO_ROOT)
    cited: set[str] = set()
    findings = validate(
        args.document,
        args.code_root,
        report_crossflow=args.report_crossflow,
        index=code,
        cited=cited,
    )
    if args.report_symbols:
        for line in symbol_report(code, cited):
            print(line)
    failed = render_findings(args.document, findings, args.check, code.not_checked)
    flagged = bool(code.not_checked) and any(
        finding.needs_index for finding in selected_findings(findings, args.check)
    )
    # With no flagged finding, the run keeps its exit code and names what the index could
    # not read; a run limited to a check that reads no symbol has nothing to name.
    if (
        code.not_checked
        and not flagged
        and (args.check is None or args.check in SYMBOL_CHECKS)
    ):
        for entry in code.not_checked:
            print(entry.note())
    # A clean run, or a selection that printed nothing, has no finding to explain: no hint.
    if failed and not code_root_given:
        print(CODE_ROOT_HINT, file=sys.stderr)
    if flagged:
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
