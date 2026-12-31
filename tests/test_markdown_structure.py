"""Three structural facts about the kit's markdown that code can settle.

When the sentence-pin tests were removed, several small assertions that code can prove
went with them. Section 22 of
docs/research/2026-10-29-python-consumer-change-request-decisions.md names the three
checks that restore most of them, and the maintainer ruled on 2026-11-29 that they be
built:

1. **Every reference and asset file is named by its own skill.** A file under
   `plugins/<pack>/skills/<skill>/references/` or `.../assets/`, at any depth, ships to
   every adopter, and a file that nothing in its skill names is one no agent is ever
   told to open. Named means that its skill-relative path or its file name appears, as
   a whole token, in another file of the same skill directory: the SKILL.md, a sibling
   reference, a script or an eval. A mention in another skill does not count, and
   neither does the file naming itself. A file left unnamed on purpose (a fixture that
   only this repository's tests drive) is exempt only through an `_UNNAMED_ON_PURPOSE`
   entry with its reason, and an entry that no longer exempts anything fails.
2. **Every table row has as many cells as its header, by GitHub's rule.** An unescaped
   `|` splits a cell even inside a code span, an escaped `\\|` does not, and the pipes
   at the two ends of a row are optional. A delimiter row that disagrees with its header
   means GitHub renders no table at all, and a line with no pipe directly under a table
   is read as a one-cell row. The scan covers the tracked markdown under plugins/ and
   docs/, README.md and CONTRIBUTING.md.
3. **Every link fragment in the plugin markdown lands on a heading.** Both
   `[text](other.md#anchor)` and `[text](#anchor)` are resolved with the GitHub slug
   algorithm that tests/test_doc_references.py reproduces and pins, imported from there
   rather than written a second time. External URLs and links inside code are skipped.
   That module resolves the fragments of its own documents, none of them under
   plugins/, and the two surfaces are asserted disjoint so that no link is judged twice.

**Code is read the way GitHub reads it, line by line.** One fence reader serves checks 2
and 3: backtick and tilde fences, indented fences (a fence inside a list item) and fences
inside a blockquote, whose markers are stripped before anything else on the line is
read. Anchors are minted from the text with only the fences removed. Removing the code
spans as well would blank `owner/repo` out of a heading and mis-slug every link to it,
which is what the first probe written for check 3 did to working links in
docs/adoption-guide.md.

**Every surface is counted by two instruments.** A scan reads the files git tracks,
narrowed in Python because a `*` in a pathspec also matches `/`: `docs/**/*.md` lists only
the files one folder down and drops docs/faq.md without a word. A walk of the disk must
then find the same files plus only files git calls untracked, so a scan that silently
drops a tracked file fails, while an untracked draft in a working checkout does not.

**Limits.** A file also counts as named when a sibling with the same file name is named
(the flow-mapping probe project ships two `conformant.md`), and a file named only by a
sibling that nothing names still counts. HTML comments, indented code blocks and code
spans that break across lines are read as prose. Headings inside list items mint no
anchor. A fragment on a target that is not markdown (`file.py#L20` is a line anchor, not
a heading) is counted and not resolved.
"""

import re
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_doc_references import (
    _ALL_SCANNED_DOCS,  # pyright: ignore[reportPrivateUsage]
    _LINK_TARGET,  # pyright: ignore[reportPrivateUsage]
    _anchors_in,  # pyright: ignore[reportPrivateUsage]
)

pytestmark = pytest.mark.whole_surface

_REPO_ROOT = Path(__file__).resolve().parents[1]

_PLUGINS = "plugins"
_REFERENCE_FOLDERS = frozenset({"references", "assets"})
_TABLE_FOLDERS: tuple[str, ...] = ("plugins", "docs")
_TABLE_ROOT_FILES: tuple[str, ...] = ("README.md", "CONTRIBUTING.md")

# Files no other file of their skill names, on purpose. Path -> the one-line reason.
_UNNAMED_ON_PURPOSE: dict[str, str] = {
    "plugins/operations/skills/flow-mapping/assets/probe-project/scripts/fixtures/flow_projection/unread-file.md": (
        "the projection generator's refusal fixture; only tests/test_flow_mapping.py runs it"
    ),
    "plugins/operations/skills/flow-mapping/assets/probe-project/scripts/fixtures/flow_projection/wrong-row.md": (
        "the projection generator's --certify positive fixture; only tests/test_flow_mapping.py runs it"
    ),
}

# One blockquote marker: up to three spaces, `>`, and the one optional space after it.
_QUOTE_MARKER = re.compile(r" {0,3}> ?")
# A fence opening: three or more backticks or tildes, at any indentation.
_FENCE_OPENING = re.compile(r"(?P<indent>[ \t]*)(?P<run>`{3,}|~{3,})(?P<info>.*)")
# A table's delimiter row: cells of hyphens with optional colons, pipes between them.
_DELIMITER_ROW = re.compile(r"\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
_ATX_START = re.compile(r"#{1,6}(?:[ \t]|$)")
# A line that starts another block and so ends a table: heading, fence, HTML, list item
# or thematic break. Anything else that is not blank becomes one more row.
_ENDS_A_TABLE = re.compile(
    r"#{1,6}(?:[ \t]|$)|`{3,}|~{3,}|<[A-Za-z/!?]|[-+*](?:[ \t]|$)|\d{1,9}[.)](?:[ \t]|$)"
    r"|(?:\*[ \t]*){3,}$|(?:-[ \t]*){3,}$|(?:_[ \t]*){3,}$"
)
# An inline code span: a run of backticks closed by a run of the same length, one line.
_CODE_SPAN = re.compile(r"(?<!`)(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`)")
_URL_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


# --- the scan surfaces ----------------------------------------------------------------


def _git_files(*arguments: str) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z", *arguments],
        cwd=_REPO_ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.fail(
            "git ls-files failed, so the scan surface cannot be listed: "
            + result.stderr.decode("utf-8", "replace")
        )
    return sorted(entry for entry in result.stdout.decode("utf-8").split("\0") if entry)


def _tracked(*roots: str) -> list[str]:
    """The tracked files under `roots` that exist on disk, repository-relative."""
    return [path for path in _git_files("--", *roots) if (_REPO_ROOT / path).is_file()]


def _untracked(*roots: str) -> list[str]:
    """Files git does not track under `roots`, ignored ones included."""
    return _git_files("--others", "--", *roots)


def _walk(*patterns: str) -> list[str]:
    """The second instrument: files found by globbing the disk, not by asking git."""
    return sorted(
        {
            path.relative_to(_REPO_ROOT).as_posix()
            for pattern in patterns
            for path in _REPO_ROOT.glob(pattern)
            if path.is_file()
        }
    )


def _surface_gaps(
    scanned: Iterable[str], on_disk: Iterable[str], untracked: Iterable[str]
) -> list[str]:
    """Where the scan and the walk of the disk disagree, other than untracked files.

    A file on disk that the scan skipped is a gap unless git calls it untracked, and a
    scanned file the walk did not find is a gap too: either way the two instruments are
    not counting the same thing.
    """
    scanned_set, on_disk_set = set(scanned), set(on_disk)
    skipped = on_disk_set - scanned_set - set(untracked)
    phantom = scanned_set - on_disk_set
    return [f"skipped although tracked: {path}" for path in sorted(skipped)] + [
        f"scanned but not found on disk: {path}" for path in sorted(phantom)
    ]


def _skill_of(relative: str) -> str | None:
    """`plugins/<pack>/skills/<skill>` for a file inside a skill directory, else None."""
    parts = relative.split("/")
    if len(parts) > 4 and parts[0] == _PLUGINS and parts[2] == "skills":
        return "/".join(parts[:4])
    return None


def _is_reference(relative: str) -> bool:
    parts = relative.split("/")
    return (
        _skill_of(relative) is not None
        and len(parts) > 5
        and parts[4] in _REFERENCE_FOLDERS
    )


def _skill_surface() -> list[str]:
    """Every tracked file of every skill directory: what check 1 judges and searches."""
    return [path for path in _tracked(_PLUGINS) if _skill_of(path) is not None]


def _table_surface() -> list[str]:
    return [
        path
        for path in _tracked(*_TABLE_FOLDERS, *_TABLE_ROOT_FILES)
        if path.endswith(".md")
    ]


def _fragment_surface() -> list[str]:
    return [path for path in _tracked(_PLUGINS) if path.endswith(".md")]


# --- check 1: reference and asset files are named by their own skill -----------------


def _is_named(text: str, name: str) -> bool:
    """`name` appears in `text` as a whole token, so `data.csv` is not in `big-data.csv`."""
    return name in text and (
        re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-])", text) is not None
    )


def _unnamed_references(root: Path, files: Sequence[str]) -> list[str]:
    """Each reference or asset file in `files` that no other file of its skill names."""
    texts: dict[str, dict[str, str]] = {}
    for relative in files:
        skill = _skill_of(relative)
        if skill is None:
            continue
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = ""  # a binary file names nothing, and is still judged below
        texts.setdefault(skill, {})[relative] = text

    unnamed: list[str] = []
    for relative in files:
        skill = _skill_of(relative)
        if skill is None or not _is_reference(relative):
            continue
        within = relative[len(skill) + 1 :]
        names = (within, within.rsplit("/", 1)[-1])
        others = [text for path, text in texts[skill].items() if path != relative]
        if not any(_is_named(text, name) for text in others for name in names):
            unnamed.append(relative)
    return unnamed


# --- check 2 and 3: reading markdown line by line ------------------------------------


@dataclass(frozen=True)
class _Line:
    number: int
    depth: int
    content: str
    fenced: bool


def _unquote(raw: str, limit: int) -> tuple[int, str]:
    """Strip up to `limit` blockquote markers; return how many there were and the rest."""
    depth, content = 0, raw
    while depth < limit:
        marker = _QUOTE_MARKER.match(content)
        if marker is None:
            break
        content = content[marker.end() :]
        depth += 1
    return depth, content


def _lines(text: str) -> list[_Line]:
    """Each line with its blockquote depth, its text without the markers, and whether
    it sits in a fenced code block (the fence lines themselves included).

    CommonMark's fence rule without the container bookkeeping: three or more backticks
    or tildes open a fence (a backtick fence's info string may not hold a backtick), a
    line of the same character at least as long closes it, and a fence also ends where
    its blockquote ends. An unclosed fence runs to the end of the document.
    """
    lines: list[_Line] = []
    opener, opener_depth = "", 0
    for number, raw in enumerate(text.split("\n"), start=1):
        if opener:
            depth, content = _unquote(raw, opener_depth)
            if depth == opener_depth:
                closing = content.strip()
                if (
                    closing
                    and set(closing) == {opener[0]}
                    and len(closing) >= len(opener)
                ):
                    opener = ""
                lines.append(_Line(number, depth, content, fenced=True))
                continue
            opener = ""  # the blockquote ended, so the fence inside it did too
        depth, content = _unquote(raw, len(raw))
        opening = _FENCE_OPENING.fullmatch(content)
        if opening and not (
            opening.group("run").startswith("`") and "`" in opening.group("info")
        ):
            opener, opener_depth = opening.group("run"), depth
            lines.append(_Line(number, depth, content, fenced=True))
            continue
        lines.append(_Line(number, depth, content, fenced=False))
    return lines


# --- check 2: table shape -------------------------------------------------------------


def _cells(row: str) -> int:
    """How many cells GitHub reads in one table row."""
    body = row.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return len(_UNESCAPED_PIPE.split(body))


def _indent(content: str) -> int:
    return len(content) - len(content.lstrip(" "))


def _opens_table(header: _Line, delimiter: _Line) -> bool:
    """A header line followed by a delimiter row, as GitHub decides it.

    A delimiter with neither a pipe nor a colon is a setext underline or a thematic
    break, and it is how a SKILL.md's front matter closes, so it opens nothing.
    """
    candidate = delimiter.content.strip()
    heading = header.content.strip()
    return (
        not header.fenced
        and not delimiter.fenced
        and header.depth == delimiter.depth
        and bool(heading)
        and _ATX_START.match(heading) is None
        and _DELIMITER_ROW.fullmatch(candidate) is not None
        and ("|" in candidate or ":" in candidate)
    )


def _continues_table(line: _Line, depth: int, indent: int) -> bool:
    stripped = line.content.strip()
    return (
        not line.fenced
        and line.depth == depth
        and bool(stripped)
        and _ENDS_A_TABLE.match(stripped) is None
        and _indent(line.content) < indent + 4
    )


def _row_problem(where: str, row: str, count: int, width: int) -> str:
    if count > width:
        why = (
            "an unescaped pipe splits a cell even inside a code span, so write it as "
            "\\| -- GitHub drops every cell past the header's"
        )
    elif "|" not in row:
        why = (
            "a line with no pipe directly under a table is read as a one-cell row, so "
            "put a blank line above it"
        )
    else:
        why = "GitHub pads the row with empty cells"
    return f"{where}: this row has {count} cells and its header {width}: {why}"


@dataclass(frozen=True)
class _TableScan:
    tables: int
    rows: int
    problems: tuple[str, ...]


def _scan_tables(root: Path, files: Sequence[str]) -> _TableScan:
    tables = rows = 0
    problems: list[str] = []
    for relative in files:
        lines = _lines((root / relative).read_text(encoding="utf-8"))
        index = 1
        while index < len(lines):
            header, delimiter = lines[index - 1], lines[index]
            if not _opens_table(header, delimiter):
                index += 1
                continue
            width, columns = _cells(header.content), _cells(delimiter.content)
            if columns != width:
                problems.append(
                    f"{relative}:{delimiter.number}: the delimiter row has {columns} "
                    f"cells and its header {width}, so GitHub renders no table here"
                )
                index += 1
                continue
            tables += 1
            cursor = index + 1
            while cursor < len(lines) and _continues_table(
                lines[cursor], header.depth, _indent(header.content)
            ):
                row = lines[cursor]
                rows += 1
                count = _cells(row.content)
                if count != width:
                    problems.append(
                        _row_problem(
                            f"{relative}:{row.number}", row.content, count, width
                        )
                    )
                cursor += 1
            index = cursor + 1
    return _TableScan(tables=tables, rows=rows, problems=tuple(problems))


# --- check 3: link fragments ------------------------------------------------------------


def _prose(text: str, lines: Sequence[_Line]) -> str:
    """The document with every fence and inline code span blanked, line numbers kept."""
    raw = text.split("\n")
    kept = "\n".join(
        " " * len(raw[line.number - 1]) if line.fenced else raw[line.number - 1]
        for line in lines
    )
    return _CODE_SPAN.sub(lambda span: " " * len(span.group(0)), kept)


def _anchors(text: str) -> frozenset[str]:
    """The anchors GitHub mints for `text`: headings outside fences, quoted ones too.

    The code spans stay, because a heading's code renders to its content and is slugged.
    """
    lines = _lines(text)
    return frozenset(
        _anchors_in("\n".join("" if line.fenced else line.content for line in lines))
    )


@dataclass(frozen=True)
class _FragmentScan:
    examined: tuple[str, ...]
    same_document: int
    other_document: int
    not_markdown: tuple[str, ...]
    problems: tuple[str, ...]


def _scan_fragments(root: Path, files: Sequence[str]) -> _FragmentScan:
    root = root.resolve()
    anchors: dict[Path, frozenset[str]] = {}
    examined: list[str] = []
    not_markdown: list[str] = []
    problems: list[str] = []
    same_document = other_document = 0

    def anchors_of(path: Path) -> frozenset[str]:
        if path not in anchors:
            anchors[path] = _anchors(path.read_text(encoding="utf-8"))
        return anchors[path]

    for relative in files:
        source = (root / relative).resolve()
        text = source.read_text(encoding="utf-8")
        prose = _prose(text, _lines(text))
        for match in _LINK_TARGET.finditer(prose):
            target = match.group("target")
            path_part, _, fragment = target.partition("#")
            if not fragment or _URL_SCHEME.match(target):
                continue
            line = prose.count("\n", 0, match.start()) + 1
            where = f"{relative}:{line}"
            examined.append(f"{where}: {target}")
            resolved = (source.parent / path_part).resolve() if path_part else source
            if not resolved.is_relative_to(root):
                problems.append(
                    f"{where}: the link to {target!r} leaves the repository"
                )
                continue
            if not resolved.is_file():
                problems.append(
                    f"{where}: the link to {target!r} names a file that does not "
                    "exist, so its fragment cannot land anywhere"
                )
                continue
            if resolved.suffix != ".md":
                not_markdown.append(f"{where}: {target}")
                continue
            if path_part:
                other_document += 1
            else:
                same_document += 1
            if fragment not in anchors_of(resolved):
                problems.append(
                    f"{where}: the link to {target!r} points at #{fragment}, which is "
                    f"not a heading of {resolved.relative_to(root).as_posix()}; GitHub "
                    "drops the reader at the top of the page. Fix the link -- the slug "
                    "is GitHub's, not a choice"
                )
    return _FragmentScan(
        examined=tuple(examined),
        same_document=same_document,
        other_document=other_document,
        not_markdown=tuple(not_markdown),
        problems=tuple(problems),
    )


# --- the checks on the real tree ------------------------------------------------------


def test_every_reference_file_is_named_by_its_own_skill() -> None:
    unnamed = _unnamed_references(_REPO_ROOT, _skill_surface())
    unexplained = [path for path in unnamed if path not in _UNNAMED_ON_PURPOSE]
    assert not unexplained, (
        "reference or asset files that no other file of their own skill names, so no "
        "agent is ever told to open them:\n"
        + "\n".join(unexplained)
        + "\n\nAdd a pointer line to the SKILL.md (or the reference that leads to it), "
        "or delete the file. A fixture that only this repository's tests drive goes in "
        "_UNNAMED_ON_PURPOSE with its reason."
    )


def test_every_unnamed_on_purpose_entry_still_earns_its_place() -> None:
    unnamed = set(_unnamed_references(_REPO_ROOT, _skill_surface()))
    stale = sorted(path for path in _UNNAMED_ON_PURPOSE if path not in unnamed)
    assert not stale, (
        "exemptions that exempt nothing -- the file is gone, or its skill names it now:\n"
        + "\n".join(stale)
        + "\n\nDelete the entry rather than leaving it to wave a later file through."
    )
    for path, reason in _UNNAMED_ON_PURPOSE.items():
        assert reason.strip() and "\n" not in reason, (
            f"{path}: an exemption needs its reason, on one line"
        )


def test_every_table_row_has_as_many_cells_as_its_header() -> None:
    problems = _scan_tables(_REPO_ROOT, _table_surface()).problems
    assert not problems, (
        "markdown tables whose rows GitHub reads with a different number of cells than "
        "the header:\n" + "\n".join(problems)
    )


def test_every_link_fragment_in_the_plugin_markdown_lands_on_a_heading() -> None:
    problems = _scan_fragments(_REPO_ROOT, _fragment_surface()).problems
    assert not problems, (
        "links in the plugin markdown whose #fragment names no heading:\n"
        + "\n".join(problems)
        + "\n\nA browser does not error on these, so this is the only place they show."
    )


# --- the scan surfaces, in numbers derived on every run -------------------------------


def test_the_reference_surface_is_counted_by_two_instruments() -> None:
    scanned = [path for path in _skill_surface() if _is_reference(path)]
    on_disk = _walk(
        *(f"plugins/*/skills/*/{folder}/**/*" for folder in sorted(_REFERENCE_FOLDERS))
    )
    gaps = _surface_gaps(scanned, on_disk, _untracked(_PLUGINS))
    searched = _skill_surface()
    skills = {_skill_of(path) for path in scanned}
    print(
        f"\nreference surface: {len(scanned)} files of {len(skills)} skills judged, "
        f"{len(on_disk)} found on disk, {len(searched)} skill files searched"
    )
    assert not gaps, "git and the disk disagree:\n" + "\n".join(gaps)
    assert scanned and len(skills) > 0, (
        "no reference or asset file was found, so the check judged nothing"
    )
    assert len(searched) > len(scanned), (
        "the files searched for names hold no more than the files judged, so no "
        "SKILL.md is being read"
    )


def test_the_table_surface_is_counted_by_two_instruments() -> None:
    scanned = _table_surface()
    on_disk = _walk(
        *(f"{folder}/**/*.md" for folder in _TABLE_FOLDERS), *_TABLE_ROOT_FILES
    )
    gaps = _surface_gaps(
        scanned, on_disk, _untracked(*_TABLE_FOLDERS, *_TABLE_ROOT_FILES)
    )
    assert not gaps, "git and the disk disagree:\n" + "\n".join(gaps)
    groups = {
        "plugins/": [path for path in scanned if path.startswith("plugins/")],
        "docs/": [path for path in scanned if path.startswith("docs/")],
        "root": [path for path in scanned if path in _TABLE_ROOT_FILES],
    }
    report: list[str] = []
    for name, files in groups.items():
        scan = _scan_tables(_REPO_ROOT, files)
        report.append(
            f"{name} {len(files)} files, {scan.tables} tables, {scan.rows} rows"
        )
        assert files and scan.tables > 0 and scan.rows > 0, (
            f"{name}: no table was read, so the check covers nothing there ({report})"
        )
    assert sum(len(files) for files in groups.values()) == len(scanned), (
        "a scanned file sits in no group, or in two"
    )
    print("\ntable surface: " + "; ".join(report))


def test_the_fragment_surface_is_counted_twice_and_is_disjoint_from_the_doc_scan() -> (
    None
):
    scanned = _fragment_surface()
    on_disk = _walk("plugins/**/*.md")
    gaps = _surface_gaps(scanned, on_disk, _untracked(_PLUGINS))
    assert not gaps, "git and the disk disagree:\n" + "\n".join(gaps)

    shared = sorted(set(_ALL_SCANNED_DOCS) & set(scanned))
    assert not shared, (
        "tests/test_doc_references.py already resolves the fragments of these files, so "
        f"each link in them is judged twice, under two rule sets: {shared}"
    )
    planted = sorted(set(_ALL_SCANNED_DOCS) & {*scanned, _ALL_SCANNED_DOCS[0]})
    assert planted == [_ALL_SCANNED_DOCS[0]], "the disjointness check cannot fire"

    scan = _scan_fragments(_REPO_ROOT, scanned)
    print(
        f"\nfragment surface: {len(scanned)} files, {len(scan.examined)} fragment links "
        f"({scan.same_document} same-document, {scan.other_document} to another "
        f"document, {len(scan.not_markdown)} on a non-markdown target)"
    )
    assert scanned and scan.examined, "no fragment link was examined"
    assert scan.same_document > 0 and scan.other_document > 0, (
        "one of the two link shapes was never resolved on the real tree, so its half "
        "of the check is untested there"
    )


def test_the_surface_gap_check_fires_on_a_dropped_file_and_spares_a_draft() -> None:
    on_disk = ["a.md", "b.md", "draft.md"]
    assert _surface_gaps(["a.md", "b.md"], on_disk, ["draft.md"]) == []
    assert _surface_gaps(["a.md"], on_disk, ["draft.md"]) == [
        "skipped although tracked: b.md"
    ]
    assert _surface_gaps(["a.md", "b.md", "gone.md"], on_disk, ["draft.md"]) == [
        "scanned but not found on disk: gone.md"
    ]


# --- each check fired at planted violations, beside near misses -----------------------


def _write(root: Path, files: dict[str, str | bytes]) -> list[str]:
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return sorted(files)


def test_the_reference_check_flags_planted_orphans_and_spares_a_name_only_mention(
    tmp_path: Path,
) -> None:
    sample = "plugins/demo/skills/sample"
    files = _write(
        tmp_path,
        {
            f"{sample}/SKILL.md": (
                "Read [the guide](references/guide.md), keep big-data.csv aside, and "
                "show assets/logo.png.\n"
            ),
            f"{sample}/references/guide.md": "The rows live in fixture.json.\n",
            f"{sample}/references/orphan.md": "orphan.md names only itself.\n",
            f"{sample}/assets/nested/fixture.json": "{}\n",
            f"{sample}/assets/data.csv": "a,b\n",
            f"{sample}/assets/logo.png": b"\x89PNG\r\n\x1a\n\x00\xff",
            "plugins/demo/skills/other/SKILL.md": (
                "See orphan.md and data.csv, and references/elsewhere.md.\n"
            ),
            "plugins/demo/skills/other/references/elsewhere.md": "Named by path.\n",
            "plugins/demo/README.md": "orphan.md, outside every skill.\n",
        },
    )
    assert _unnamed_references(tmp_path, files) == [
        f"{sample}/assets/data.csv",
        f"{sample}/references/orphan.md",
    ], (
        "the planted orphans must be flagged: one named only by itself, by another skill "
        "and outside every skill, one named only inside a longer file name -- and the "
        "file named only by its file name, the binary one and the one named by its path "
        "must pass"
    )


def test_the_table_check_flags_planted_rows_and_spares_the_near_misses(
    tmp_path: Path,
) -> None:
    unescaped = "| `a|b` | an unescaped pipe inside a code span |"
    mismatched = "| :-- | --: |"
    glued = "A sentence glued under the table."
    quoted_long = "> | 1 | 2 | 3 |"
    lines = [
        "---",
        "description: front matter with a | pipe",
        "---",
        "",
        "| key | value |",
        "|-----|-------|",
        unescaped,
        "| `a\\|b` | an escaped pipe stays inside its cell |",
        "",
        "key | value",
        "--- | :---:",
        "no outer pipes | still two cells",
        "",
        "| a | b | c |",
        mismatched,
        "",
        "| a | b |",
        "|---|---|",
        "| 1 | 2 |",
        glued,
        "",
        "| a | b |",
        "|---|---|",
        "| 1 | 2 |",
        "## A heading right under a table ends it",
        "- and so does a list item",
        "",
        "A setext heading | with a pipe",
        "---",
        "",
        "```markdown",
        "| a | b |",
        "|---|---|",
        "| 1 | 2 | 3 |",
        "```",
        "",
        "1. A fence inside a list item:",
        "   ```",
        "   | a | b |",
        "   |---|---|",
        "   | 1 | 2 | 3 |",
        "   ```",
        "",
        "> | quoted | table |",
        "> |---|---|",
        "> | `x\\|y` | fine |",
        quoted_long,
        "",
        "~~~",
        "| a | b |",
        "|---|---|",
        "| 1 | 2 | 3 |",
        "~~~",
    ]
    files = _write(tmp_path, {"plugins/demo/README.md": "\n".join(lines) + "\n"})
    scan = _scan_tables(tmp_path, files)

    flagged = {int(problem.split(":")[1]) for problem in scan.problems}
    expected = {
        lines.index(row) + 1 for row in (unescaped, mismatched, glued, quoted_long)
    }
    assert flagged == expected, (
        f"flagged lines {sorted(flagged)}, expected {sorted(expected)}:\n"
        + "\n".join(scan.problems)
    )
    assert len(scan.problems) == len(expected), scan.problems
    by_line = {int(problem.split(":")[1]): problem for problem in scan.problems}
    assert "3 cells and its header 2" in by_line[lines.index(unescaped) + 1]
    assert "renders no table" in by_line[lines.index(mismatched) + 1]
    assert "blank line above it" in by_line[lines.index(glued) + 1]
    assert "3 cells and its header 2" in by_line[lines.index(quoted_long) + 1]


def test_the_fragment_check_flags_planted_anchors_and_spares_the_near_misses(
    tmp_path: Path,
) -> None:
    sample = "plugins/demo/skills/sample"
    skill = "\n".join(
        [
            "# Sample",
            "",
            "## The `owner/repo` step \N{EM DASH} and more",
            "",
            "- [heading](references/target.md#a-real-heading)",
            "- [numbered](references/target.md#verify-1)",
            "- [quoted](references/target.md#a-quoted-heading)",
            "- [code span and dash](#the-ownerrepo-step--and-more)",
            "- [missing](references/target.md#no-such-heading)",
            "- [same missing](#nowhere)",
            "- [fenced](references/target.md#from-a-tilde-fence)",
            "- [gone](references/absent.md#anything)",
            "- [escape](../../../../../outside.md#x)",
            "- [external](https://example.com/page#section)",
            "- [script](scripts/run.py#L3)",
            "- [bare](#)",
            "- `[span](references/target.md#in-a-span)`",
            "",
            "```text",
            "[fence](references/target.md#in-a-fence)",
            "```",
            "",
        ]
    )
    target = "\n".join(
        [
            "# Target",
            "",
            "## A real heading",
            "",
            "## Verify",
            "",
            "## Verify",
            "",
            "> ## A quoted heading",
            "",
            "~~~sh",
            "# From a tilde fence",
            "~~~",
            "",
        ]
    )
    files = _write(
        tmp_path,
        {
            f"{sample}/SKILL.md": skill,
            f"{sample}/references/target.md": target,
            f"{sample}/scripts/run.py": "print('ran')\n",
        },
    )
    scan = _scan_fragments(tmp_path, [path for path in files if path.endswith(".md")])

    flagged = {problem.split("'")[1] for problem in scan.problems}
    assert flagged == {
        "references/target.md#no-such-heading",
        "#nowhere",
        "references/target.md#from-a-tilde-fence",
        "references/absent.md#anything",
        "../../../../../outside.md#x",
    }, "\n".join(scan.problems)

    resolved_here = {"#the-ownerrepo-step--and-more", "#nowhere"}
    resolved_elsewhere = {
        "references/target.md#a-real-heading",
        "references/target.md#verify-1",
        "references/target.md#a-quoted-heading",
        "references/target.md#no-such-heading",
        "references/target.md#from-a-tilde-fence",
    }
    not_markdown = {"scripts/run.py#L3"}
    unresolvable = {"references/absent.md#anything", "../../../../../outside.md#x"}
    examined = {entry.rsplit(": ", 1)[1] for entry in scan.examined}
    assert (
        examined == resolved_here | resolved_elsewhere | not_markdown | unresolvable
    ), (
        "the links examined are not the ones a reader can follow: the external link, "
        "the empty fragment and the two links inside code must be skipped, every other "
        f"fragment link read. Examined: {sorted(examined)}"
    )
    assert {entry.rsplit(": ", 1)[1] for entry in scan.not_markdown} == not_markdown
    assert scan.same_document == len(resolved_here)
    assert scan.other_document == len(resolved_elsewhere)
