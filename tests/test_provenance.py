"""`provenance`, the kit-only block of the map file: its format, its escape, its parser and the
verdict computed from a stamp.

The block is the third kit-marked block of `.ai/team-map.md`, which only `service-index` writes:
per service the kit's values and the stamp, one record a line between a begin marker that
carries a note and an end marker. A function case calls the module; a case the parser must read
writes a map file under `tmp_path` and reads it back through the workspace guard, as the commands
will. Every refusal of the parser is planted on one line of a clean block of two entries, which
the module composed and which is every plant's negative control. Every verdict is planted as
one change to the facts of a clean service, whose verdict, `unchanged`, is the negative control;
the cases reach the verdict model through the module, so a missing name fails each case alone.
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from test_service_index import OVERVIEW_BEGIN, TEAM_MAP_BEGIN
from test_spec_check import non_standard_imports

from lemmi_ai_kit import checks, provenance, service_index, workspace
from lemmi_ai_kit.provenance import Entry, StampedFile
from lemmi_ai_kit.spec_tables import UNPRINTABLE_RE, CouldNotMeasure

# The texts of the parser's refusals, as the printed forms of the test cases fix them: one text
# a defect, none quoting the line it refuses.
LEAVES = "a path that is absolute or leaves its service's folder"
BEFORE_SERVICE = "a record before the first service record"
SECOND_SERVICE = "a second service record of one name"
SECOND_FILE = "a file path twice in one entry"
SECOND_VALUE = "a kit column twice in one entry"
UNKNOWN = "an unknown record or column"
BAD_DIGEST = "a digest that is not sha256: and 16 lower-case hex digits"
BAD_ESCAPE = "a percent escape the writer never writes"
NOT_PRINTABLE = "a character outside printable ASCII"
CONFLICT = "a git merge-conflict marker"
NO_END = "a begin marker of workspace-provenance with no end marker"
SECOND_BLOCK = "a second workspace-provenance block; the first begins at line {}"

# What an escaped path may hold: the kept characters, and `%` with two upper-case hex digits.
ESCAPED_RE = re.compile(r"(?:[A-Za-z0-9._/-]|%[0-9A-F]{2})*")
PACKAGE = "lemmi_ai_kit"
DIGEST = "sha256:0123456789abcdef"

# The map file's lines above the provenance block, the team map's and the overview's blocks
# among them, so a refusal's line is the file's and not the block's.
HEAD = (
    "# Team map",
    "",
    "<!-- lemmi-ai-kit:begin team-map (service-index keeps every value the team wrote) -->",
    "| Service | Owner | Language | Rules file | Test command | Produces | Consumes |",
    "| --- | --- | --- | --- | --- | --- | --- |",
    "| billing | team-b | C# | billing/AGENTS.md | - | - | - |",
    "<!-- lemmi-ai-kit:end team-map -->",
    "",
    "<!-- lemmi-ai-kit:begin workspace-overview (service-index writes this block) -->",
    "Spec location: the workspace folder, `.specs/`",
    "<!-- lemmi-ai-kit:end workspace-overview -->",
    "",
)

# The clean block every plant changes one line of: two entries, a `kit` record of each column,
# Produces twice, a read file with a digest, a file counted by its name and an `unread` mark. Its
# digests are samples of the record's form, taken from the design's example; no case reads them
# against a file.
CLEAN = (
    Entry(
        "billing",
        {"Language": ("C#",), "Rules file": ("billing/AGENTS.md",)},
        {
            "AGENTS.md": StampedFile("sha256:4be2653cb6ba86c8"),
            "billing.csproj": StampedFile(None),
        },
        (),
    ),
    Entry(
        "orders",
        {
            "Language": ("Python",),
            "Rules file": ("orders/AGENTS.md",),
            "Test command": ("`uv run pytest`",),
            "Produces": ("orders-api@v1", "orders-events@v2"),
        },
        {
            "AGENTS.md": StampedFile("sha256:e0188d2c7a358139"),
            "api/orders.openapi.yaml": StampedFile(DIGEST),
            "pyproject.toml": StampedFile(None),
        },
        ("docs",),
    ),
)
# What `compose` writes of `CLEAN` between the markers; the comment is each line's index in the
# block, the begin marker being 0.
CLEAN_RECORDS = (
    "service billing",  # 1
    "kit Language C#",  # 2
    "kit Rules file billing/AGENTS.md",  # 3
    "file AGENTS.md sha256:4be2653cb6ba86c8",  # 4
    "file billing.csproj",  # 5
    "",  # 6
    "service orders",  # 7
    "kit Language Python",  # 8
    "kit Rules file orders/AGENTS.md",  # 9
    "kit Test command `uv run pytest`",  # 10
    "kit Produces orders-api@v1",  # 11
    "kit Produces orders-events@v2",  # 12
    "file AGENTS.md sha256:e0188d2c7a358139",  # 13
    f"file api/orders.openapi.yaml {DIGEST}",  # 14
    "file pyproject.toml",  # 15
    "unread docs",  # 16
)
CLEAN_BLOCK = (provenance.BEGIN, *CLEAN_RECORDS, provenance.END)

# The three-service fixture's four entries as the design's example records them, in order. The
# example's digests are illustrative and predate team-map-provenance#CH-39: they are whole-file
# digests of each `AGENTS.md`, while the committed fixture holds the digests of their parts that a
# write makes, one value for the four. The cases here read only the records' form and order.
FIXTURE = (
    Entry(
        "billing",
        {"Language": ("C#",), "Rules file": ("billing/AGENTS.md",)},
        {
            "AGENTS.md": StampedFile("sha256:4be2653cb6ba86c8"),
            "billing.csproj": StampedFile(None),
        },
        (),
    ),
    Entry(
        "orders",
        {"Language": ("Python",), "Rules file": ("orders/AGENTS.md",)},
        {
            "AGENTS.md": StampedFile("sha256:e0188d2c7a358139"),
            "pyproject.toml": StampedFile(None),
        },
        (),
    ),
    Entry(
        "payments",
        {"Rules file": ("payments/AGENTS.md",)},
        {"AGENTS.md": StampedFile("sha256:fc0d2de1e6981a9f")},
        (),
    ),
    Entry(
        "shipping",
        {"Rules file": ("shipping/AGENTS.md",)},
        {"AGENTS.md": StampedFile("sha256:0d3a5da9a1c3f248")},
        (),
    ),
)
DESIGN_RECORDS = (
    "service billing",
    "kit Language C#",
    "kit Rules file billing/AGENTS.md",
    "file AGENTS.md sha256:4be2653cb6ba86c8",
    "file billing.csproj",
    "",
    "service orders",
    "kit Language Python",
    "kit Rules file orders/AGENTS.md",
    "file AGENTS.md sha256:e0188d2c7a358139",
    "file pyproject.toml",
    "",
    "service payments",
    "kit Rules file payments/AGENTS.md",
    "file AGENTS.md sha256:fc0d2de1e6981a9f",
    "",
    "service shipping",
    "kit Rules file shipping/AGENTS.md",
    "file AGENTS.md sha256:0d3a5da9a1c3f248",
)

# A lone surrogate: what `os.listdir` gives for a name byte that is no UTF-8 on a POSIX system,
# and a name Windows can hold. Every system's `os.fsencode` takes this one.
LONE_SURROGATE = "\udce9"
# The names the escape must carry, with their escaped forms; the last is computed from the bytes
# `os.fsencode` gives on the system running the test.
NAMED_PATHS = (
    pytest.param("a b.proto", "a%20b.proto", id="a-space"),
    pytest.param("a\nb.proto", "a%0Ab.proto", id="b-line-feed"),
    pytest.param("100%.proto", "100%25.proto", id="c-percent"),
    pytest.param("caf\u00e9.proto", "caf%C3%A9.proto", id="d-e-with-acute-accent"),
    pytest.param("\\x.proto", "%5Cx.proto", id="e-leading-backslash"),
    pytest.param("C:x.proto", "C%3Ax.proto", id="f-letter-and-colon"),
    pytest.param("api/v 1/x.proto", "api/v%201/x.proto", id="g-space-in-a-folder"),
    pytest.param(
        f"{LONE_SURROGATE}.proto",
        "".join(f"%{byte:02X}" for byte in os.fsencode(LONE_SURROGATE)) + ".proto",
        id="h-lone-surrogate",
    ),
)
NAMES = tuple(str(param.values[0]) for param in NAMED_PATHS)


def write_map(folder: Path, lines: Sequence[str]) -> Path:
    """`lines` as the map file of `folder`, UTF-8 with LF line ends."""
    path = folder / workspace.MAP_FOLDER / workspace.MAP_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return path


def planted_map(folder: Path, index: int, new: Sequence[str]) -> tuple[Path, int]:
    """The clean block with its line `index` (the begin marker is 0) replaced by `new`, written
    below `HEAD` as the map file of `folder`, and the file's number of the first line of `new`."""
    block = [*CLEAN_BLOCK]
    block[index : index + 1] = new
    return write_map(folder, [*HEAD, *block]), len(HEAD) + index + 1


def by_service(entries: Sequence[Entry]) -> dict[str, Entry]:
    return {entry.service: entry for entry in entries}


def scrambled(entry: Entry) -> Entry:
    """`entry` with its columns, its files and its `unread` marks handed in reverse order; each
    Produces value list keeps its own order, which is the cell's."""
    return Entry(
        entry.service,
        dict(reversed(list(entry.values.items()))),
        dict(reversed(list(entry.files.items()))),
        entry.unread[::-1],
    )


def kit_modules(source: str) -> list[str]:
    """The kit's modules `source` imports, by their names in the package, in line order:
    `from lemmi_ai_kit import a`, `from lemmi_ai_kit.a import x`, `import lemmi_ai_kit.a` and a
    relative import of `a` each give `a`."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [
                (node.lineno, alias.name.split(".")[1])
                for alias in node.names
                if alias.name.startswith(f"{PACKAGE}.")
            ]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0 and module.split(".")[0] != PACKAGE:
                continue  # the standard library or a third party
            inside = (
                module.removeprefix(PACKAGE).lstrip(".") if not node.level else module
            )
            if inside:
                found.append((node.lineno, inside.split(".")[0]))
            else:
                found += [(node.lineno, alias.name) for alias in node.names]
    return [name for _, name in sorted(found)]


# --- the block's id and where it stands ------------------------------------------------------


def test_the_block_id_starts_with_neither_prefix_the_tests_match() -> None:
    """team-map-provenance#D-17's id: `tests/test_service_index.py` finds the team map's and
    the overview's begin markers by prefix, so a provenance begin marker that started with
    either would be read as theirs."""
    marker = "<!-- lemmi-ai-kit:begin "
    prefixes = (TEAM_MAP_BEGIN, OVERVIEW_BEGIN)
    ids = [prefix.removeprefix(marker) for prefix in prefixes]
    assert ids == ["team-map", "workspace-overview"]
    assert workspace.PROVENANCE == "workspace-provenance"
    assert not any(workspace.PROVENANCE.startswith(id_) for id_ in ids)
    assert not provenance.BEGIN.startswith(prefixes)
    # The planted positive: an id that began with the team map's would be matched.
    assert f"{marker}team-map-provenance (a note) -->".startswith(prefixes)


def test_a_block_knows_whether_it_stands_in_a_map_file(tmp_path: Path) -> None:
    """`MarkedBlock.in_map_file`, the test `tracked_location` makes: true in
    `<folder>/.ai/team-map.md`, false in `AGENTS.md`, and the tracked location as before."""
    lines = [*HEAD[2:7]]
    map_file = write_map(tmp_path, lines)
    rules = tmp_path / "AGENTS.md"
    rules.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    (in_map,) = workspace.marked_blocks(tmp_path, map_file, workspace.TEAM_MAP)
    (in_rules,) = workspace.marked_blocks(tmp_path, rules, workspace.TEAM_MAP)
    assert (in_map.in_map_file, in_map.tracked_location) == (True, tmp_path)
    assert (in_rules.in_map_file, in_rules.tracked_location) == (False, tmp_path)
    # The two near misses: the map file's name outside `.ai`, another file inside `.ai`.
    for path, location in (
        (tmp_path / workspace.MAP_NAME, tmp_path),
        (tmp_path / workspace.MAP_FOLDER / "notes.md", tmp_path / workspace.MAP_FOLDER),
    ):
        block = workspace.MarkedBlock(path, 1, 2, ())
        assert (block.in_map_file, block.tracked_location) == (False, location)


# --- compose: the records and their order -----------------------------------------------------


def test_compose_writes_the_design_example_for_the_three_service_fixture() -> None:
    """team-map-provenance#AC-15, team-map-provenance#NFR-05 and team-map-provenance#TC-88's
    form: the four entries handed in reverse, columns and files reversed too, give the design's
    example records in its order, between a begin marker that carries a note and the end
    marker. Whether the note says what it must is a reviewer's reading
    (team-map-provenance#TC-89), so no test holds its words."""
    expected = [provenance.BEGIN, *DESIGN_RECORDS, provenance.END]
    assert provenance.compose(FIXTURE) == expected
    # The planted positive: the same entries in reverse order, each scrambled.
    handed = [scrambled(entry) for entry in reversed(FIXTURE)]
    assert [entry.service for entry in handed] != sorted(
        entry.service for entry in handed
    )
    assert provenance.compose(handed) == expected
    begin = workspace.MARKER_RE.fullmatch(expected[0])
    end = workspace.MARKER_RE.fullmatch(expected[-1])
    assert begin is not None and end is not None
    assert (begin["edge"], begin["id"]) == ("begin", "workspace-provenance")
    assert (end["edge"], end["id"]) == ("end", "workspace-provenance")
    assert expected[0].startswith("<!-- lemmi-ai-kit:begin workspace-provenance (")
    assert expected[0].endswith(") -->")
    note = expected[0].split("(", 1)[1].removesuffix(") -->")
    assert note.strip() and "sha256:" not in note


def tc148_entries(
    *, entries: bool, columns: bool, files: bool, unread: bool
) -> list[Entry]:
    """The entries of team-map-provenance#TC-148, each named order handed out of order when its
    flag is set: entries (orders before billing), the kit columns (Produces first), the files
    (`openapi.yaml`, `AGENTS.md`, `api/x.proto`) and the `unread` marks (`docs`, `clients`)."""
    values: list[tuple[str, tuple[str, ...]]] = [
        ("Language", ("Python",)),
        ("Rules file", ("orders/AGENTS.md",)),
        ("Test command", ("`make test`",)),
        ("Produces", ("orders-zeta@v1", "orders-alpha@v1")),
    ]
    paths = ["AGENTS.md", "api/x.proto", "openapi.yaml"]
    orders = Entry(
        "orders",
        dict(values[::-1] if columns else values),
        {
            path: StampedFile(DIGEST)
            for path in ([paths[2], paths[0], paths[1]] if files else paths)
        },
        ("docs", "clients") if unread else ("clients", "docs"),
    )
    billing = Entry(
        "billing", {"Language": ("C#",)}, {"AGENTS.md": StampedFile(None)}, ()
    )
    return [orders, billing] if entries else [billing, orders]


@pytest.mark.parametrize(
    ("entries", "columns", "files", "unread"),
    [
        pytest.param(False, False, False, False, id="in-order"),
        pytest.param(True, False, False, False, id="entries"),
        pytest.param(False, True, False, False, id="kit-columns"),
        pytest.param(False, False, True, False, id="file-paths"),
        pytest.param(False, False, False, True, id="unread-paths"),
        pytest.param(True, True, True, True, id="all-as-the-case-hands-them"),
    ],
)
def test_compose_lists_services_values_and_paths_in_one_fixed_order(
    entries: bool, columns: bool, files: bool, unread: bool
) -> None:
    """team-map-provenance#TC-148 (team-map-provenance#NFR-05): each order handed out of order
    alone is a planted positive, the entries handed in order the negative."""
    # The order the kit columns are written in is the indexer's.
    assert provenance.KIT_COLUMNS == service_index.INDEXED
    handed = tc148_entries(entries=entries, columns=columns, files=files, unread=unread)
    assert provenance.compose(handed) == [
        provenance.BEGIN,
        "service billing",
        "kit Language C#",
        "file AGENTS.md",
        "",
        "service orders",
        "kit Language Python",
        "kit Rules file orders/AGENTS.md",
        "kit Test command `make test`",
        "kit Produces orders-zeta@v1",
        "kit Produces orders-alpha@v1",
        f"file AGENTS.md {DIGEST}",
        f"file api/x.proto {DIGEST}",
        f"file openapi.yaml {DIGEST}",
        "unread clients",
        "unread docs",
        provenance.END,
    ]


@pytest.mark.parametrize(
    "interfaces",
    [
        pytest.param(("a-api@v1", "b-api@v1"), id="sorted"),
        pytest.param(("b-api@v1", "a-api@v1"), id="not-sorted"),
    ],
)
def test_compose_keeps_the_produces_interfaces_in_the_cells_order(
    interfaces: tuple[str, ...],
) -> None:
    """team-map-provenance#TC-148: Produces is the one list kept in the order given, the cell's;
    the unsorted pair is the planted positive, the sorted one its negative."""
    entry = Entry("orders", {"Produces": interfaces}, {}, ())
    records = provenance.compose([entry])[1:-1]
    assert records == [
        "service orders",
        *(f"kit Produces {name}" for name in interfaces),
    ]


# --- the escape and its inverse ----------------------------------------------------------------


@pytest.mark.parametrize(("name", "escaped"), NAMED_PATHS)
def test_the_escape_of_each_named_path(name: str, escaped: str) -> None:
    """team-map-provenance#TC-143 (team-map-provenance#NFR-04)."""
    assert provenance.escape(name) == escaped
    assert ESCAPED_RE.fullmatch(escaped) is not None


@pytest.mark.parametrize(
    "unescaped",
    ["a b.proto", "a\nb.proto", "100%.proto", "%0a", "caf\u00e9.proto", "x~y"],
)
def test_the_escaped_form_check_turns_away_a_path_left_as_it_was(
    unescaped: str,
) -> None:
    """The planted positives of the check above: a name not escaped, and lower-case hex."""
    assert ESCAPED_RE.fullmatch(unescaped) is None


@pytest.mark.parametrize(("name", "escaped"), NAMED_PATHS)
def test_the_escape_reads_back_to_the_bytes_and_the_name(
    name: str, escaped: str
) -> None:
    """team-map-provenance#NFR-04: the inverse gives the `os.fsencode` bytes the escape read, and
    `os.fsdecode` of them the name, on the system that wrote it."""
    assert provenance.unescape(escaped) == os.fsencode(name)
    assert os.fsdecode(provenance.unescape(escaped)) == name


@pytest.mark.parametrize("data", [b"one\ntwo\n", b"one\r\ntwo\r\n"], ids=["lf", "crlf"])
def test_the_digest_prefix_keeps_sixteen_digits_of_the_document_digest(
    data: bytes,
) -> None:
    """team-map-provenance#NFR-01: the prefix of `checks.document_digest`, which reads a CRLF as
    LF, against SHA-256 of the LF bytes computed here."""
    prefix = provenance.digest_prefix(checks.document_digest(data))
    assert prefix == "sha256:" + hashlib.sha256(b"one\ntwo\n").hexdigest()[:16]
    assert re.fullmatch(r"sha256:[0-9a-f]{16}", prefix) is not None


# --- read: the round trip ----------------------------------------------------------------------


def test_the_clean_block_reads_back_as_the_entries_it_was_composed_from(
    tmp_path: Path,
) -> None:
    """The negative control of every plant below: the clean block, composed by the module and
    placed below the team map and the overview, reads back as its entries."""
    assert provenance.compose(CLEAN) == list(CLEAN_BLOCK)
    path = write_map(tmp_path, [*HEAD, *CLEAN_BLOCK])
    assert provenance.read(tmp_path, path) == by_service(CLEAN)


def test_read_gives_back_what_compose_wrote_for_every_named_path(
    tmp_path: Path,
) -> None:
    """team-map-provenance#TC-144 (team-map-provenance#NFR-04), the round trip of
    compose and read: two entries holding every named path, `unread .`, a test
    command with backticks and two Produces interfaces read back as they were, and compose
    again to the same text: printable ASCII and line feeds, one record a line."""
    digest = provenance.digest_prefix(checks.document_digest(b"openapi: 3.1.0\n"))
    escaped = sorted(provenance.escape(name) for name in NAMES)
    entries = (
        Entry(
            "orders",
            {
                "Test command": ("`uv run pytest`",),
                "Produces": ("orders-api@v1", "orders-events@v2"),
            },
            {path: StampedFile(digest) for path in escaped},
            (".",),
        ),
        Entry(
            "billing",
            {"Language": ("C#",)},
            {"AGENTS.md": StampedFile(None)},
            tuple(escaped),
        ),
    )
    composed = provenance.compose(entries)
    parsed = provenance.read(tmp_path, write_map(tmp_path, [*HEAD, *composed]))
    assert parsed == by_service(entries)
    assert parsed is not None
    assert provenance.compose(parsed.values()) == composed
    text = "\n".join(composed) + "\n"
    assert all(" " <= char <= "~" or char == "\n" for char in text)
    assert text.count("\n") == len(composed)
    assert "unread ." in composed and len(escaped) == len(NAMED_PATHS)


def test_read_keeps_the_line_of_each_file_record_and_equality_leaves_it_out(
    tmp_path: Path,
) -> None:
    """team-map-provenance#CH-08, the line the indexer's class-table check names: each `file`
    record's line in the map file is kept in the parsed entry, and two stamped files are equal
    whatever their lines."""
    lines = [*HEAD, *CLEAN_BLOCK]
    parsed = provenance.read(tmp_path, write_map(tmp_path, lines))
    assert parsed is not None
    seen = 0
    for entry in parsed.values():
        for path, stamped in entry.files.items():
            record = (
                f"file {path}"
                if stamped.digest is None
                else f"file {path} {stamped.digest}"
            )
            assert stamped.line == lines.index(record) + 1, record
            seen += 1
    assert seen == sum(len(entry.files) for entry in CLEAN) == 5
    # Equality leaves the line out, and still sees the digest.
    assert StampedFile(DIGEST, 7) == StampedFile(DIGEST)
    assert StampedFile(DIGEST, 7) != StampedFile("sha256:fedcba9876543210", 7)


def test_read_of_a_map_file_without_the_block_is_none(tmp_path: Path) -> None:
    """No provenance block, and no map file at all, are no block: None, never an error."""
    assert (
        provenance.read(tmp_path, tmp_path / workspace.MAP_FOLDER / "absent.md") is None
    )
    assert provenance.read(tmp_path, write_map(tmp_path, HEAD)) is None


def test_read_accepts_the_folder_itself_as_an_unread_path_and_a_blank_line_of_spaces(
    tmp_path: Path,
) -> None:
    """team-map-provenance#TC-94: `unread .` is accepted, the negative of the whole path `.` in
    a `file` record; a line of spaces between two entries is a blank line."""
    block = [*CLEAN_BLOCK]
    block[16] = "unread ."
    block[6] = "   "
    parsed = provenance.read(tmp_path, write_map(tmp_path, [*HEAD, *block]))
    assert parsed is not None
    assert parsed["orders"].unread == (".",)
    assert parsed["billing"] == CLEAN[0]


# --- read: the refusals --------------------------------------------------------------------


REFUSALS = [
    # team-map-provenance#TC-94, a row each.
    pytest.param(
        1, ["kit Language C#", "service billing"], BEFORE_SERVICE, id="a-kit-first"
    ),
    pytest.param(7, ["service billing"], SECOND_SERVICE, id="b-service-twice"),
    pytest.param(5, ["file AGENTS.md"], SECOND_FILE, id="c-file-twice"),
    pytest.param(3, ["kit Language C#"], SECOND_VALUE, id="d-language-twice"),
    pytest.param(5, ["note billing.csproj"], UNKNOWN, id="e-record-word-note"),
    pytest.param(3, ["kit Owner team-a"], UNKNOWN, id="f-column-owner"),
    pytest.param(5, ["file billing%.csproj"], BAD_ESCAPE, id="g-lone-percent"),
    pytest.param(5, ["file billing%41.csproj"], BAD_ESCAPE, id="h-escaped-letter"),
    pytest.param(5, ["file billing%2ecsproj"], BAD_ESCAPE, id="h-lower-case-hex"),
    # Lower-case hex alone: a line feed, which the writer does escape, but as `%0A`.
    pytest.param(5, ["file billing%0acsproj"], BAD_ESCAPE, id="lower-case-hex-only"),
    pytest.param(
        14, [f"file api%2Forders.openapi.yaml {DIGEST}"], BAD_ESCAPE, id="h-slash"
    ),
    pytest.param(8, ["kit Language Pyth\u00f6n"], NOT_PRINTABLE, id="i-outside-ascii"),
    pytest.param(8, ["kit Language\tPython"], NOT_PRINTABLE, id="i-control-character"),
    pytest.param(5, [" file billing.csproj"], UNKNOWN, id="j-indented"),
    pytest.param(5, ["file ."], LEAVES, id="k-whole-path-dot"),
    pytest.param(
        14, [f"file api//orders.openapi.yaml {DIGEST}"], LEAVES, id="l-empty-segment"
    ),
    pytest.param(
        14, [f"file api\\orders.openapi.yaml {DIGEST}"], LEAVES, id="m-backslash"
    ),
    # team-map-provenance#AC-21's merge-conflict marker, each of its three lines alone. A whole
    # conflict as git leaves one is named before any record is read
    # (`test_read_names_a_whole_conflict_as_git_leaves_one_with_its_recovery`).
    pytest.param(14, ["<<<<<<< HEAD", CLEAN_RECORDS[13]], CONFLICT, id="conflict-ours"),
    pytest.param(14, ["======="], CONFLICT, id="conflict-middle"),
    pytest.param(14, [">>>>>>> theirs"], CONFLICT, id="conflict-theirs"),
    # team-map-provenance#AC-21's path that is absolute or leaves the service's folder, in each
    # form the path test names, in a `file` and in an `unread` record.
    pytest.param(14, [f"file /etc/hosts {DIGEST}"], LEAVES, id="leading-slash"),
    pytest.param(14, [f"file C:/x.proto {DIGEST}"], LEAVES, id="drive-colon"),
    pytest.param(
        14, [f"file ../billing/README.md {DIGEST}"], LEAVES, id="dot-dot-segment"
    ),
    pytest.param(
        14, [f"file ./orders.openapi.yaml {DIGEST}"], LEAVES, id="dot-segment"
    ),
    pytest.param(15, ["file pyproject.toml/"], LEAVES, id="trailing-slash"),
    pytest.param(16, ["unread ../docs"], LEAVES, id="unread-dot-dot"),
    pytest.param(16, ["unread /docs"], LEAVES, id="unread-leading-slash"),
    # The rest of the family: a `file` and an `unread` record before the first `service`, a
    # character the escape never leaves bare, and a name or value with a space at its end.
    pytest.param(
        1, ["file AGENTS.md", "service billing"], BEFORE_SERVICE, id="file-first"
    ),
    pytest.param(
        1, ["unread docs", "service billing"], BEFORE_SERVICE, id="unread-first"
    ),
    pytest.param(5, ["file billing~.csproj"], UNKNOWN, id="character-never-bare"),
    pytest.param(7, ["service orders "], UNKNOWN, id="name-trailing-space"),
    pytest.param(8, ["kit Language  Python"], UNKNOWN, id="value-leading-space"),
    # The members of two families above that no row held: the other two single-value columns
    # twice, and an escape of a digit, `.`, `_` and `-`, each a byte the writer keeps bare.
    pytest.param(
        10, ["kit Rules file orders/AGENTS.md"], SECOND_VALUE, id="d-rules-file-twice"
    ),
    pytest.param(
        11, ["kit Test command `make test`"], SECOND_VALUE, id="d-test-command-twice"
    ),
    pytest.param(5, ["file billing%30.csproj"], BAD_ESCAPE, id="h-escaped-digit"),
    pytest.param(5, ["file billing%2Ecsproj"], BAD_ESCAPE, id="h-escaped-dot"),
    pytest.param(5, ["file billing%5F.csproj"], BAD_ESCAPE, id="h-escaped-underscore"),
    pytest.param(5, ["file billing%2D.csproj"], BAD_ESCAPE, id="h-escaped-hyphen"),
]


@pytest.mark.parametrize(("index", "new", "what"), REFUSALS)
def test_read_refuses_a_malformed_line_at_its_own_line(
    tmp_path: Path, index: int, new: list[str], what: str
) -> None:
    """team-map-provenance#TC-94, team-map-provenance#AC-21 and team-map-provenance#NFR-12: one
    line of the clean block changed, could not measure naming the map file and that line, in
    the defect's one text, which quotes nothing of the line."""
    path, line = planted_map(tmp_path, index, new)
    with pytest.raises(CouldNotMeasure) as caught:
        provenance.read(tmp_path, path)
    assert (caught.value.path, caught.value.line, caught.value.what) == (
        path,
        line,
        what,
    )
    assert new[0].strip() not in caught.value.what


def test_read_names_a_whole_conflict_as_git_leaves_one_with_its_recovery(
    tmp_path: Path,
) -> None:
    """team-map-provenance#AC-21 as team-project-collaboration design C3 names it: a whole
    conflict as git leaves one inside the block (its first line at the clean block's line 14)
    is could not measure at that first line, as a git merge conflict with its line range and
    the recovery, before any record is parsed (`workspace.blocks_in`), so the parser's own
    merge-conflict defect is not the text. Its three lines alone stay that defect (the
    `conflict-*` rows above)."""
    new = [
        "<<<<<<< HEAD",
        CLEAN_RECORDS[13],
        "=======",
        "file api/orders.openapi.yaml sha256:fedcba9876543210",
        ">>>>>>> theirs",
    ]
    path, line = planted_map(tmp_path, 14, new)
    with pytest.raises(CouldNotMeasure) as caught:
        provenance.read(tmp_path, path)
    assert (caught.value.path, caught.value.line) == (path, line)
    what = caught.value.what
    assert what.startswith(f"a git merge conflict, lines {line} to {line + 4}; ")
    assert '`git checkout "origin/<default branch>" -- .ai/team-map.md`' in what
    assert CONFLICT not in what
    assert new[0] not in what


@pytest.mark.parametrize(
    ("digest", "what"),
    [
        pytest.param("sha256:0123456789abcde", BAD_DIGEST, id="a-15-digits"),
        pytest.param("sha256:fedcba9876543210", None, id="b-16-lower-case-digits"),
        pytest.param("sha256:0123456789abcdef0", BAD_DIGEST, id="c-17-digits"),
        pytest.param(
            "sha256:0123456789Abcdef", BAD_DIGEST, id="d-an-upper-case-letter"
        ),
        pytest.param("sha256:0123456789abcdeg", BAD_DIGEST, id="e-the-letter-g"),
        pytest.param("sha1:0123456789abcdef", BAD_DIGEST, id="f-sha1"),
    ],
)
def test_read_takes_a_digest_of_sixteen_lower_case_hex_digits_only(
    tmp_path: Path, digest: str, what: str | None
) -> None:
    """team-map-provenance#TC-95: only `sha256:` and 16 lower-case hex digits is read."""
    path, line = planted_map(tmp_path, 14, [f"file api/orders.openapi.yaml {digest}"])
    if what is None:
        parsed = provenance.read(tmp_path, path)
        assert parsed is not None
        assert parsed["orders"].files["api/orders.openapi.yaml"] == StampedFile(digest)
        return
    with pytest.raises(CouldNotMeasure) as caught:
        provenance.read(tmp_path, path)
    assert (caught.value.path, caught.value.line, caught.value.what) == (
        path,
        line,
        what,
    )


@pytest.mark.parametrize(
    ("index", "record"),
    [
        pytest.param(14, "file api/orders.openapi.yaml", id="read-file-without-digest"),
        pytest.param(15, f"file pyproject.toml {DIGEST}", id="name-file-with-digest"),
        pytest.param(14, "file docs/notes.txt", id="no-source-file"),
    ],
)
def test_read_leaves_the_class_table_to_the_indexer(
    tmp_path: Path, index: int, record: str
) -> None:
    """team-map-provenance#CH-02: a `file` record that disagrees with the kit's source classes
    is the indexer's to refuse, since only it knows the classes; the parser reads it as
    written."""
    path, _ = planted_map(tmp_path, index, [record])
    parsed = provenance.read(tmp_path, path)
    assert parsed is not None
    written = record.split(" ")
    stamped = parsed["orders"].files[written[1]]
    assert stamped.digest == (written[2] if len(written) == 3 else None)


def test_read_refuses_a_begin_marker_with_no_end_at_its_line(tmp_path: Path) -> None:
    """team-map-provenance#AC-21 row 1 at the parser: the end marker deleted."""
    path = write_map(tmp_path, [*HEAD, *CLEAN_BLOCK[:-1]])
    with pytest.raises(CouldNotMeasure) as caught:
        provenance.read(tmp_path, path)
    assert (caught.value.path, caught.value.line, caught.value.what) == (
        path,
        len(HEAD) + 1,
        NO_END,
    )


def test_read_refuses_a_second_block_at_its_begin_marker(tmp_path: Path) -> None:
    """team-map-provenance#AC-21 row 2 at the parser: a second copy of the whole block below
    the first, named at its begin marker with the first's line."""
    path = write_map(tmp_path, [*HEAD, *CLEAN_BLOCK, "", *CLEAN_BLOCK])
    with pytest.raises(CouldNotMeasure) as caught:
        provenance.read(tmp_path, path)
    first = len(HEAD) + 1
    assert (caught.value.path, caught.value.line, caught.value.what) == (
        path,
        first + len(CLEAN_BLOCK) + 1,
        SECOND_BLOCK.format(first),
    )


# --- the verdict ---------------------------------------------------------------------------

# team-map-provenance#TC-134's entry for the service `svc`: two files a value is read from, with
# their digests, and one counted by its name. `A_NOW` differs from `A_DIGEST` in its last digit
# alone, so a comparison on fewer digits than the stamp holds would read it as unchanged.
SVC = "svc"
A_DIGEST = "sha256:0123456789abcdef"
A_NOW = "sha256:0123456789abcde0"
B_DIGEST = "sha256:fedcba9876543210"
Files = tuple[tuple[str, str | None], ...]
STAMP: Files = (("a.proto", A_DIGEST), ("b.proto", B_DIGEST), ("go.mod", None))
LISTED = ("a.proto", "b.proto", "go.mod")
SAME: Files = (("a.proto", A_DIGEST), ("b.proto", B_DIGEST))
A_EDITED: Files = (("a.proto", A_NOW), ("b.proto", B_DIGEST))
A_UNREADABLE: Files = (("a.proto", None), ("b.proto", B_DIGEST))
# The stamp of rows 11, 14, 15 and 19: one more read file, under the folder `api`.
WITH_API: Files = (*STAMP, ("api/x.proto", A_DIGEST))
# Twelve new files, so a verdict names fourteen: past any plausible cut of a long line.
TWELVE = tuple(f"n{number:02}.proto" for number in range(1, 13))
# Reason texts of the design's table as they follow `unknown: `, the `{}` the service's name, or
# in `UNREAD` the paths.
OLD_LAYOUT = (
    "the table is in AGENTS.md, the old layout, which keeps no digests; only the map-file "
    "layout records them, which the team lead chooses in kit-setup's workspace mode"
)
NO_BLOCK = (
    "the map file holds no digests yet; the next service-index --write the team lead "
    "approves records them"
)
NO_FOLDER = "no service repository directly inside the workspace is named {}"
NO_ENTRY = "the provenance block has no entry for {}"
NOTHING = "no source file of {} to compare: neither the block nor the folder lists one"
UNREAD = "the last service-index --write could not read {}"


@dataclass(frozen=True)
class Row:
    """The facts of one row of a table over `provenance.compare`, as plain data, so a table is
    built before the verdict model exists: the entry's files (escaped path and digest, None for
    a file counted by its name) and `unread` marks; the source files the listing holds; the
    digest now of each digested file the listing holds (None: its bytes cannot be read now);
    and the folders that cannot be listed now. The defaults are the clean service."""

    files: Files = STAMP
    unread: tuple[str, ...] = ()
    listed: tuple[str, ...] = LISTED
    now: Files = SAME
    unlisted: tuple[str, ...] = ()


def facts_of(row: Row, service: str = SVC) -> provenance.Facts:
    """The facts `row` describes, for `service`, whose folder is found."""
    entry = Entry(
        service,
        {},
        {path: StampedFile(digest) for path, digest in row.files},
        row.unread,
    )
    return provenance.Facts(
        folder_found=True,
        entry=entry,
        listed=frozenset(row.listed),
        unlisted=frozenset(row.unlisted),
        digests=dict(row.now),
    )


def holds_digest(text: str) -> bool:
    """Whether `text` holds `sha256:` or the hex of a digest these cases hand in."""
    digests = (A_DIGEST, A_NOW, B_DIGEST, DIGEST)
    return "sha256:" in text or any(
        digest.removeprefix("sha256:") in text for digest in digests
    )


def text_of(verdict: provenance.Verdict) -> str:
    """The text after `freshness <service>: ` of `verdict`, once its line, its state and the
    detail after the state word are checked against it, and its line against every digest."""
    shown = UNPRINTABLE_RE.sub("?", checks.ascii_safe(verdict.service))
    assert verdict.line == f"freshness {shown}: {verdict.text}"
    if verdict.detail:
        assert verdict.text == f"{verdict.state.value}: {verdict.detail}"
    else:
        assert verdict.text == verdict.state.value
    assert all(" " <= char <= "~" for char in verdict.line), verdict.line
    assert not holds_digest(verdict.line)
    return verdict.text


# What every `changed since read` verdict says after its files since team-project-collaboration
# (design C3, AC-24): that the member's clone may differ from the last writer's.
CLONE_STATE = (
    "this can mean your {service} clone is at another commit than the last writer's, or "
    "holds uncommitted edits or a file git ignores there, such as a generated one"
)


def changed(files: str, unread: str | None = None, service: str = SVC) -> str:
    """The text of a `changed since read` verdict of `service` after `freshness <service>: `:
    its files, the clone-state sentence, then what could not be read when there is any."""
    said = f"changed since read: {files}; {CLONE_STATE.format(service=service)}"
    return said if unread is None else f"{said}; could not read: {unread}"


# team-map-provenance#TC-134's nineteen rows in its order, each with the text after
# `freshness svc: `. Row 1, the clean service, is every other row's negative control.
TC134 = [
    pytest.param(Row(), "unchanged", id="01-clean"),
    pytest.param(Row(now=A_EDITED), changed("svc/a.proto (edited)"), id="02-edited"),
    pytest.param(
        Row(listed=(*LISTED, "c.proto")),
        changed("svc/c.proto (appeared)"),
        id="03-appeared",
    ),
    pytest.param(
        Row(listed=("a.proto", "go.mod"), now=SAME[:1]),
        changed("svc/b.proto (gone)"),
        id="04-gone",
    ),
    pytest.param(
        Row(listed=("a.proto", "b.proto")),
        changed("svc/go.mod (gone)"),
        id="05-gone-by-name",
    ),
    pytest.param(
        Row(listed=(*LISTED, "requirements.txt")),
        changed("svc/requirements.txt (appeared)"),
        id="06-appeared-by-name",
    ),
    pytest.param(
        Row(listed=("a.proto", "c.proto", "go.mod"), now=A_EDITED[:1]),
        changed("svc/a.proto (edited), svc/b.proto (gone), svc/c.proto (appeared)"),
        id="07-rows-2-3-4",
    ),
    pytest.param(
        Row(unread=("docs",), listed=(*LISTED, "docs/x.proto"), now=A_EDITED),
        changed("svc/a.proto (edited)", "svc/docs"),
        id="08-waits-for-a-write",
    ),
    pytest.param(
        Row(now=(("a.proto", A_NOW), ("b.proto", None))),
        changed("svc/a.proto (edited)", "svc/b.proto"),
        id="09-edited-and-unreadable",
    ),
    pytest.param(
        Row(unread=("docs",)), f"unknown: {UNREAD.format('svc/docs')}", id="10-reason-6"
    ),
    pytest.param(
        Row(files=WITH_API, unlisted=("api",)),
        "unknown: svc/api cannot be listed now",
        id="11-reason-7",
    ),
    pytest.param(
        Row(now=A_UNREADABLE),
        "unknown: svc/a.proto cannot be read now",
        id="12-reason-8",
    ),
    pytest.param(
        Row(files=(), listed=(), now=()),
        f"unknown: {NOTHING.format('svc')}",
        id="13-reason-9",
    ),
    pytest.param(
        Row(files=WITH_API, unread=("docs",), unlisted=("api",), now=A_UNREADABLE),
        f"unknown: {UNREAD.format('svc/docs')}",
        id="14-rows-10-11-12",
    ),
    pytest.param(
        Row(files=WITH_API, unlisted=("api",), now=A_UNREADABLE),
        "unknown: svc/api cannot be listed now",
        id="15-rows-11-12",
    ),
    pytest.param(
        Row(unread=("docs", "vendor.proto")),
        f"unknown: {UNREAD.format('svc/docs, svc/vendor.proto')}",
        id="16-two-marks",
    ),
    pytest.param(
        Row(files=(), listed=("AGENTS.md",), now=()),
        changed("svc/AGENTS.md (appeared)"),
        id="17-nothing-stamped-one-listed",
    ),
    pytest.param(
        Row(listed=(), now=()),
        changed("svc/a.proto (gone), svc/b.proto (gone), svc/go.mod (gone)"),
        id="18-nothing-listed",
    ),
    pytest.param(
        Row(files=WITH_API, unlisted=("api",), now=A_EDITED),
        changed("svc/a.proto (edited)", "svc/api"),
        id="19-edited-and-unlisted",
    ),
]


@pytest.mark.parametrize(("row", "text"), TC134)
def test_compare_gives_each_row_of_the_decision_table_its_text(
    row: Row, text: str
) -> None:
    """team-map-provenance#TC-134 (team-map-provenance#NFR-02, team-map-provenance#D-14):
    `unchanged` only when every stamped file is found again, every digest matches, nothing
    appeared and nothing could not be measured; a measured difference before any `unknown`;
    of several reasons the first, with all its items. Row 8 is team-map-provenance#CH-04: a
    file under a path the stamp marks `unread` is neither `appeared` nor `gone`."""
    assert text_of(provenance.compare(SVC, facts_of(row))) == text


# The rows team-map-provenance#TC-134 leaves out, each a rule its table does not separate.
RULES = [
    pytest.param(
        Row(unread=("docs",), listed=(*LISTED, "docs/x.proto")),
        f"unknown: {UNREAD.format('svc/docs')}",
        id="a-file-waits-for-a-write-and-nothing-else-differs",
    ),
    pytest.param(
        Row(unread=("openapi.yaml",), listed=(*LISTED, "openapi.yaml")),
        f"unknown: {UNREAD.format('svc/openapi.yaml')}",
        id="b-the-marked-path-itself-waits",
    ),
    pytest.param(
        Row(unread=("docs",), listed=(*LISTED, "docs2/x.proto")),
        changed("svc/docs2/x.proto (appeared)", "svc/docs"),
        id="c-a-mark-is-no-prefix-of-a-name",
    ),
    pytest.param(
        Row(files=(*STAMP, ("api2/x.proto", A_DIGEST)), unlisted=("api",)),
        changed("svc/api2/x.proto (gone)", "svc/api"),
        id="d-an-unlisted-folder-is-no-prefix-of-a-name",
    ),
    pytest.param(
        Row(now=SAME[1:]),
        "unknown: svc/a.proto cannot be read now",
        id="e-a-digest-not-handed-in-is-not-read",
    ),
    pytest.param(
        Row(now=(("a.proto", None), ("b.proto", None))),
        "unknown: svc/a.proto, svc/b.proto cannot be read now",
        id="f-two-unreadable-files",
    ),
    pytest.param(
        Row(files=(*WITH_API, ("docs/y.proto", B_DIGEST)), unlisted=("docs", "api")),
        "unknown: svc/api, svc/docs cannot be listed now",
        id="g-two-unlisted-folders",
    ),
    pytest.param(
        Row(files=(), unread=(".",), listed=(), now=()),
        f"unknown: {UNREAD.format('svc')}",
        id="h-unread-folder-itself",
    ),
    pytest.param(
        Row(unlisted=(".",), listed=(), now=()),
        "unknown: svc cannot be listed now",
        id="i-the-folder-itself-cannot-be-listed",
    ),
    pytest.param(
        Row(files=(), unlisted=(".",), listed=(), now=()),
        "unknown: svc cannot be listed now",
        id="j-reason-7-before-9",
    ),
    pytest.param(
        Row(listed=(*LISTED, "0.proto"), now=A_EDITED),
        changed("svc/0.proto (appeared), svc/a.proto (edited)"),
        id="k-files-sorted-across-kinds",
    ),
    pytest.param(
        Row(unread=("vendor.proto", "docs"), now=A_EDITED),
        changed("svc/a.proto (edited)", "svc/docs, svc/vendor.proto"),
        id="l-could-not-read-sorted",
    ),
    pytest.param(
        Row(
            files=WITH_API,
            unread=("docs",),
            unlisted=("api",),
            now=(("a.proto", A_NOW), ("b.proto", None)),
        ),
        changed("svc/a.proto (edited)", "svc/api, svc/b.proto, svc/docs"),
        id="m-could-not-read-of-reasons-6-7-8",
    ),
    pytest.param(
        Row(files=WITH_API, unread=("api",), unlisted=("api",), now=A_EDITED),
        changed("svc/a.proto (edited)", "svc/api"),
        id="n-a-path-named-once",
    ),
    pytest.param(
        Row(files=(), listed=("a-.proto", "a%7E.proto"), now=()),
        changed("svc/a-.proto (appeared), svc/a~.proto (appeared)"),
        id="o-sorted-by-printed-path",
    ),
    pytest.param(
        Row(listed=("a.proto", "b.proto", *TWELVE), now=A_EDITED),
        changed(
            "svc/a.proto (edited), svc/go.mod (gone), "
            + ", ".join(f"svc/{name} (appeared)" for name in TWELVE)
        ),
        id="p-fourteen-files-none-cut",
    ),
    # The design's The verdict 4, first bullet: a stamped file the listing does not find
    # again, under no folder that could not be listed, is gone; team-map-provenance#CH-04's
    # wait covers only a file the listing finds (the state team-map-provenance#TC-82 names).
    pytest.param(
        Row(files=(*STAMP, ("openapi.yaml", None)), unread=("openapi.yaml",)),
        changed("svc/openapi.yaml (gone)", "svc/openapi.yaml"),
        id="q-a-stamped-unread-file-not-found-is-gone",
    ),
    pytest.param(
        Row(unread=("a%7E.proto", "a-.proto")),
        f"unknown: {UNREAD.format('svc/a-.proto, svc/a~.proto')}",
        id="r-reason-6-sorted-by-printed-path",
    ),
    pytest.param(
        Row(files=(), listed=("a%0Ab.proto", "a-b.proto"), now=()),
        changed("svc/a-b.proto (appeared), svc/a?b.proto (appeared)"),
        id="s-sorted-by-masked-path",
    ),
    pytest.param(
        Row(unread=("cafz.proto", "caf%C3%A9.proto")),
        f"unknown: {UNREAD.format('svc/caf?.proto, svc/cafz.proto')}",
        id="t-reason-6-sorted-by-masked-path",
    ),
]


@pytest.mark.parametrize(("row", "text"), RULES)
def test_compare_applies_each_rule_the_table_leaves_unseparated(
    row: Row, text: str
) -> None:
    """team-map-provenance#NFR-02, team-map-provenance#NFR-10 and team-map-provenance#CH-04:
    the rule for a file under an `unread` path alone and on the path itself, a mark and an
    unlisted folder that cover their own path and what lies inside it but no name they only
    begin (`docs` does not cover `docs2/x.proto`), a digest not handed in,
    several items of one reason, the service's folder itself (team-map-provenance#VF-15),
    reason 7 before 9, the order of the files and of reason 6's paths: by the path as the
    verdict prints it (team-map-provenance#CH-25: `a-.proto` before `a~.proto`, though the
    escaped `a%7E.proto` sorts first), masked (`a-b.proto` before `a?b.proto` and `caf?.proto`
    before `cafz.proto`, though the line feed and the accented `e` they mask sort the other
    way), and fourteen files, none cut."""
    assert text_of(provenance.compare(SVC, facts_of(row))) == text


def test_a_changed_verdict_keeps_each_file_with_its_change() -> None:
    """team-map-provenance#AC-07: the states, the three `compare` gives and the two that
    `Judged` adds, the three changes, and row 7's files with their changes in the order the verdict
    names them; the could-not-read paths and the reason as the verdict holds them, the negative
    being the clean service."""
    assert [state.value for state in provenance.State] == [
        "unchanged",
        "changed since read",
        "only your clone differs",
        "only the shared branch differs",
        "unknown",
    ]
    assert [change.value for change in provenance.Change] == [
        "edited",
        "appeared",
        "gone",
    ]
    row = Row(listed=("a.proto", "c.proto", "go.mod"), now=A_EDITED[:1])
    verdict = provenance.compare(SVC, facts_of(row))
    assert verdict.state is provenance.State.CHANGED
    assert [(changed.path, changed.change) for changed in verdict.changes] == [
        ("a.proto", provenance.Change.EDITED),
        ("b.proto", provenance.Change.GONE),
        ("c.proto", provenance.Change.APPEARED),
    ]
    assert (verdict.unread, verdict.reason) == ((), None)
    waiting = provenance.compare(SVC, facts_of(Row(unread=("docs",))))
    assert waiting.state is provenance.State.UNKNOWN
    assert (waiting.changes, waiting.unread) == ((), ("docs",))
    assert waiting.reason is provenance.Reason.UNREAD
    clean = provenance.compare(SVC, facts_of(Row()))
    assert clean.state is provenance.State.UNCHANGED
    assert (clean.changes, clean.unread, clean.reason) == ((), (), None)
    assert clean.detail == ""


@pytest.mark.parametrize(
    ("kind", "text"),
    [
        pytest.param("old-layout", OLD_LAYOUT, id="reason-1"),
        pytest.param("no-block", NO_BLOCK, id="reason-2"),
        pytest.param(
            "defect",
            "the provenance block cannot be read: .ai/team-map.md:14: "
            "a git merge-conflict marker; deleting the block lets the next write start over",
            id="reason-3",
        ),
    ],
)
def test_a_reason_of_the_whole_map_comes_before_everything_of_the_service(
    kind: str, text: str
) -> None:
    """team-map-provenance#AC-11's two texts and reason 3 (team-map-provenance#TC-85 (a) to
    (c)), each given to a service whose folder is missing, to one with no entry, and to one
    with an edited file: the whole map's reason is the text, and no verdict reads `changed
    since read`. The same facts with no reason for the whole map are the negatives."""
    reasons = {
        "old-layout": provenance.Reason.OLD_LAYOUT,
        "no-block": provenance.Reason.NO_BLOCK,
        "defect": provenance.BlockDefect(".ai/team-map.md", 14, CONFLICT),
    }
    edited = facts_of(Row(now=A_EDITED))
    cases = {
        f"unknown: {NO_FOLDER.format(SVC)}": replace(edited, folder_found=False),
        f"unknown: {NO_ENTRY.format(SVC)}": replace(edited, entry=None),
        changed("svc/a.proto (edited)"): edited,
    }
    for negative, facts in cases.items():
        assert text_of(provenance.compare(SVC, facts)) == negative
        planted = replace(facts, whole_map=reasons[kind])
        verdict = provenance.compare(SVC, planted)
        assert text_of(verdict) == f"unknown: {text}"
        assert verdict.state is provenance.State.UNKNOWN


def test_reason_3_masks_its_map_file_and_its_defect() -> None:
    """team-map-provenance#NFR-04: reason 3's location, `<map file>:<line>: <defect>`, prints
    a control character (an escape, a line feed) and a character outside ASCII in the map file
    and in the defect as `?`, in printable ASCII; the printable defect of the whole-map test
    above is the negative."""
    defect = provenance.BlockDefect(".ai/t\x1beam-m\xe4p.md", 7, "a def\nect \xe9")
    verdict = provenance.compare(SVC, provenance.Facts(whole_map=defect))
    assert text_of(verdict) == (
        "unknown: the provenance block cannot be read: .ai/t?eam-m?p.md:7: a def?ect ?; "
        "deleting the block lets the next write start over"
    )


def test_a_missing_folder_comes_before_a_missing_entry() -> None:
    """team-map-provenance#AC-12 rows 1 and 5 and team-map-provenance#TC-85 (d): reason 4 for
    a folder that is not found, with or without an entry, before reason 5 for a found folder
    with no entry, whatever the listing holds; the clean service is the negative."""
    clean = facts_of(Row())
    assert text_of(provenance.compare(SVC, clean)) == "unchanged"
    no_folder = f"unknown: {NO_FOLDER.format(SVC)}"
    for facts, text in (
        (replace(clean, folder_found=False), no_folder),
        (replace(clean, folder_found=False, entry=None), no_folder),
        (replace(clean, entry=None), f"unknown: {NO_ENTRY.format(SVC)}"),
    ):
        verdict = provenance.compare(SVC, facts)
        assert text_of(verdict) == text
        assert verdict.state is provenance.State.UNKNOWN


def test_a_fact_left_out_never_reads_unchanged() -> None:
    """team-map-provenance#NFR-02: the facts with nothing given read `unknown`, and the clean
    service's facts with any one of them left at its default never read `unchanged`: an
    input that was not measured cannot pass for one that was."""
    empty = provenance.Facts()
    assert (
        text_of(provenance.compare(SVC, empty)) == f"unknown: {NO_FOLDER.format(SVC)}"
    )
    clean = facts_of(Row())
    assert text_of(provenance.compare(SVC, clean)) == "unchanged"
    for facts, text in (
        (replace(clean, folder_found=empty.folder_found), NO_FOLDER.format(SVC)),
        (replace(clean, entry=empty.entry), NO_ENTRY.format(SVC)),
        (
            replace(clean, digests=empty.digests),
            "svc/a.proto, svc/b.proto cannot be read now",
        ),
        (replace(clean, unlisted=empty.unlisted), "svc cannot be listed now"),
    ):
        assert text_of(provenance.compare(SVC, facts)) == f"unknown: {text}"
    # Nothing listed while every folder could be: each stamped file is measured as gone.
    gone = provenance.compare(SVC, replace(clean, listed=empty.listed))
    assert gone.state is provenance.State.CHANGED


@pytest.mark.parametrize(
    ("row", "text"),
    [
        pytest.param(
            Row(listed=(*LISTED, "api/bad%0Aname.proto")),
            changed("svc/api/bad?name.proto (appeared)"),
            id="a-line-feed",
        ),
        pytest.param(
            Row(files=(*STAMP, ("api/caf%C3%A9.proto", A_DIGEST))),
            changed("svc/api/caf?.proto (gone)"),
            id="b-outside-ascii",
        ),
        pytest.param(
            Row(unread=("do%09cs",)),
            f"unknown: {UNREAD.format('svc/do?cs')}",
            id="c-tab-in-a-mark",
        ),
        pytest.param(
            Row(files=(*STAMP, ("%1Bapi/x.proto", A_DIGEST)), unlisted=("%1Bapi",)),
            "unknown: svc/?api cannot be listed now",
            id="d-escape-in-an-unlisted-folder",
        ),
        pytest.param(
            Row(
                files=(*STAMP, ("x%7F.proto", A_DIGEST)),
                listed=(*LISTED, "x%7F.proto"),
                now=(*SAME, ("x%7F.proto", None)),
            ),
            "unknown: svc/x?.proto cannot be read now",
            id="e-delete-in-an-unreadable-file",
        ),
        pytest.param(
            Row(now=A_EDITED, unread=("api/%E2%80%A8x",)),
            changed("svc/a.proto (edited)", "svc/api/?x"),
            id="f-line-separator-in-could-not-read",
        ),
    ],
)
def test_a_path_that_cannot_print_is_named_with_a_question_mark(
    row: Row, text: str
) -> None:
    """team-map-provenance#NFR-04 and team-map-provenance#NFR-12: a path holding a line break,
    a control character or a character outside ASCII is named with a `?` for each, in each
    place a verdict names a path; the clean service (team-map-provenance#TC-134 row 1) is
    the negative."""
    assert text_of(provenance.compare(SVC, facts_of(row))) == text


@pytest.mark.parametrize(
    ("service", "shown"),
    [
        pytest.param("caf\u00e9", "caf?", id="a-outside-ascii"),
        pytest.param("or\nders", "or?ders", id="b-line-feed"),
        pytest.param("svc", "svc", id="c-printable-negative"),
    ],
)
def test_a_service_name_is_masked_in_its_verdict_as_the_table_masks_its_cell(
    service: str, shown: str
) -> None:
    """team-map-provenance#VF-13 and team-map-provenance#TC-145 (5): the service name in the
    line, in each reason that names it and in each path, written as the lookup writes a table
    line (a `?` for each control character and each character outside ASCII)."""
    assert UNPRINTABLE_RE.sub("?", checks.ascii_safe(service)) == shown
    assert provenance.masked(service) == shown
    clean = facts_of(Row(), service)
    for facts, text in (
        (replace(clean, folder_found=False), NO_FOLDER.format(shown)),
        (replace(clean, entry=None), NO_ENTRY.format(shown)),
        (facts_of(Row(files=(), listed=(), now=()), service), NOTHING.format(shown)),
        (
            facts_of(Row(files=(), unread=(".",), listed=(), now=()), service),
            UNREAD.format(shown),
        ),
    ):
        verdict = provenance.compare(service, facts)
        assert text_of(verdict) == f"unknown: {text}"
        assert verdict.line == f"freshness {shown}: unknown: {text}"
    edited = provenance.compare(service, facts_of(Row(now=A_EDITED), service))
    assert edited.line == f"freshness {shown}: " + changed(
        f"{shown}/a.proto (edited)", service=shown
    )


@pytest.mark.parametrize(
    "name",
    [*NAMES, "caf\u00e9", "or\nders", "\x1b[31m", "\u2028", "plain"],
)
def test_the_mask_is_the_lookups_for_every_name(name: str) -> None:
    """Two copies of one rule: `provenance.masked`, written with the standard library because
    the module may not import `checks`, gives what the lookup's `_printable` gives
    (`checks.ascii_safe`, then a `?` for each control character)."""
    assert provenance.masked(name) == UNPRINTABLE_RE.sub("?", checks.ascii_safe(name))


@pytest.mark.parametrize(
    ("escaped", "shown"),
    [
        pytest.param("caf%E9.proto", "svc/caf?.proto", id="a-one-byte-no-utf8"),
        pytest.param("caf%E9%80.proto", "svc/caf??.proto", id="b-a-truncated-sequence"),
    ],
)
def test_a_name_that_is_no_utf8_reads_and_prints_one_question_mark_per_byte(
    tmp_path: Path, escaped: str, shown: str
) -> None:
    """team-map-provenance#CH-24: a block written on a system whose names are bytes can hold a
    name that is no UTF-8 (`caf%E9.proto` is Latin-1's `cafe` with an acute accent, and
    `caf%E9%80.proto` holds two bytes that are no UTF-8). `read` reads it, and its verdict
    names it with one `?` for each byte that is no UTF-8, as service-index names the walked
    file on Linux: a POSIX system's `os.fsdecode` decodes each such byte as one character, and
    where `os.fsdecode` raises (Windows) the verdict's own decode does the same. A decode that
    replaces each bad sequence gives `caf?.proto` for row (b), so row (b) fails if it comes
    back."""
    lines = [
        *HEAD,
        provenance.BEGIN,
        "service svc",
        f"file {escaped} {DIGEST}",
        provenance.END,
    ]
    parsed = provenance.read(tmp_path, write_map(tmp_path, lines))
    assert parsed is not None
    assert list(parsed["svc"].files) == [escaped]
    facts = provenance.Facts(
        folder_found=True, entry=parsed["svc"], unlisted=frozenset()
    )
    gone = text_of(provenance.compare(SVC, facts))
    assert gone == changed(f"{shown} (gone)")
    listed = replace(facts, listed=frozenset({escaped}), digests={escaped: DIGEST})
    assert text_of(provenance.compare(SVC, listed)) == "unchanged"


def windows_fsdecode(filename: bytes | str) -> str:
    """`os.fsdecode` as Windows has it: UTF-8 with `surrogatepass`, which raises
    `UnicodeDecodeError` for a byte that is no UTF-8 and decodes an encoded lone surrogate as
    that surrogate."""
    if isinstance(filename, str):
        return filename
    return filename.decode("utf-8", "surrogatepass")


@pytest.mark.parametrize(
    ("escaped", "decoded", "shown"),
    [
        pytest.param("caf%E9.proto", None, "svc/caf?.proto", id="a-one-byte-no-utf8"),
        pytest.param(
            "caf%E9%80.proto", None, "svc/caf??.proto", id="b-a-truncated-sequence"
        ),
        pytest.param(
            "%ED%B3%A9.proto",
            f"{LONE_SURROGATE}.proto",
            "svc/?.proto",
            id="c-an-encoded-lone-surrogate",
        ),
        pytest.param(
            "caf%C3%A9%E9.proto", None, "svc/caf??.proto", id="d-utf8-then-a-stray-byte"
        ),
    ],
)
def test_where_windows_cannot_decode_a_name_it_prints_one_question_mark_per_byte(
    monkeypatch: pytest.MonkeyPatch, escaped: str, decoded: str | None, shown: str
) -> None:
    """team-map-provenance#CH-24: where `os.fsdecode` raises `UnicodeDecodeError`, as Windows'
    does for a byte that is no UTF-8, the verdict decodes the name's bytes with each such byte
    kept as one character, then masks it: rows (a) and (b) raise nothing and print one `?` a
    byte. A name Windows' `os.fsdecode` decodes is printed as it decodes it: row (c), an
    encoded lone surrogate, is one character there and prints one `?`. Row (a) fails if the
    decode is not caught, row (b) if the fallback replaces each bad sequence, row (c) if the
    fallback runs on every system, and row (d), UTF-8's `e` with an acute accent and then a
    stray byte, which Linux's `os.fsdecode` names `caf??.proto`, if the fallback does not
    decode as UTF-8."""
    # Replaces code, to stand in for Windows' decode and prove the fallback bites: a POSIX
    # system's `os.fsdecode` never raises for a name's bytes.
    monkeypatch.setattr(os, "fsdecode", windows_fsdecode)
    data = provenance.unescape(escaped)
    if decoded is None:
        with pytest.raises(UnicodeDecodeError):
            os.fsdecode(data)
    else:
        assert os.fsdecode(data) == decoded
    facts = facts_of(Row(files=(*STAMP, (escaped, A_DIGEST))))
    assert text_of(provenance.compare(SVC, facts)) == changed(f"{shown} (gone)")


# Two names that print alike, `caf?.proto` each (an `e` with an acute accent in UTF-8 and in
# Latin-1), handed in reverse escaped order.
ALIKE = ("caf%E9.proto", "caf%C3%A9.proto")


def test_changed_files_that_print_alike_stand_in_escaped_order() -> None:
    """team-map-provenance#CH-25: the changed files are sorted by the path as the verdict
    prints it, and paths that print alike by their escaped path. Both names are stamped and
    gone, handed in the order of the stamp's mapping, the reverse of the escaped one; their
    text is the same in either order, so the verdict's escaped paths are asserted."""
    assert list(ALIKE) == sorted(ALIKE, reverse=True)
    facts = facts_of(
        Row(files=tuple((path, None) for path in ALIKE), listed=(), now=())
    )
    assert facts.entry is not None and list(facts.entry.files) == list(ALIKE)
    verdict = provenance.compare(SVC, facts)
    assert [changed.path for changed in verdict.changes] == [
        "caf%C3%A9.proto",
        "caf%E9.proto",
    ]
    assert text_of(verdict) == (changed("svc/caf?.proto (gone), svc/caf?.proto (gone)"))


def test_unread_marks_that_print_alike_stand_in_escaped_order() -> None:
    """team-map-provenance#CH-25: the paths of reason 6 are sorted by the path as the verdict
    prints it, and paths that print alike by their escaped path. The stamp's `unread` marks
    are handed in the reverse of the escaped order; their text is the same in either order,
    so the verdict's escaped paths are asserted."""
    assert list(ALIKE) == sorted(ALIKE, reverse=True)
    verdict = provenance.compare(SVC, facts_of(Row(unread=ALIKE)))
    assert verdict.reason is provenance.Reason.UNREAD
    assert verdict.unread == ("caf%C3%A9.proto", "caf%E9.proto")
    assert text_of(verdict) == (
        f"unknown: {UNREAD.format('svc/caf?.proto, svc/caf?.proto')}"
    )


def differing(path: str, *unread: str) -> provenance.Verdict:
    """billing with `path` edited, and with `unread` that could not be read."""
    edited = provenance.ChangedFile(path, provenance.Change.EDITED)
    changed_since = provenance.State.CHANGED
    return provenance.Verdict("billing", changed_since, (edited,), unread)


AGREES = provenance.Verdict("billing", provenance.State.UNCHANGED)
NOT_WHOLE = (
    "git could not read all of origin/main on this machine, as in a partial clone; "
    "nothing was fetched"
)


def on_main(
    verdict: provenance.Verdict | None, here: str = "feature/x", day: str = "2026-12-25"
) -> provenance.Shared:
    """What `origin/main` says to a clone on `here`; with no verdict, that git could not read it all."""
    reason = "" if verdict is not None else NOT_WHOLE
    return provenance.Shared("origin/main", here, day, verdict, reason)


# The lines freshness-shared-branch's spec approved, L1 to L6, whole and word for word.
JUDGED_LINES: dict[str, tuple[provenance.Judged, str]] = {
    "L1": (
        provenance.Judged(AGREES, on_main(AGREES)),
        "unchanged, also on origin/main (last fetched: 2026-12-25)",
    ),
    "L1, day not known": (
        provenance.Judged(AGREES, on_main(AGREES, day="")),
        "unchanged, also on origin/main (last fetched: day not known)",
    ),
    "L2": (
        provenance.Judged(AGREES, on_main(None)),
        "unchanged in your clone; shared branch not known: git could not read all of origin/main "
        "on this machine, as in a partial clone; nothing was fetched",
    ),
    "L3": (
        provenance.Judged(differing("openapi.yaml"), on_main(AGREES)),
        "only your clone differs: billing/openapi.yaml (edited); you are on feature/x; "
        "origin/main (last fetched: 2026-12-25) matches the map",
    ),
    "L3, on no branch": (
        provenance.Judged(differing("openapi.yaml"), on_main(AGREES, here="")),
        "only your clone differs: billing/openapi.yaml (edited); you are on no branch; "
        "origin/main (last fetched: 2026-12-25) matches the map",
    ),
    "L4": (
        provenance.Judged(AGREES, on_main(differing("openapi.yaml"), here="main")),
        "only the shared branch differs: billing/openapi.yaml (edited) on origin/main; last "
        "fetched: 2026-12-25; your clone, on main, matches the map; a colleague may have updated "
        "the row already: pull the team project, then in billing run git fetch origin, then git "
        "remote set-head origin --auto, and look again: if this stays and your team works on "
        "origin/main, the row may be out of date; update it from a clone that stands on "
        "origin/main, pulled",
    ),
    "L4, a file could not be read as well": (
        provenance.Judged(AGREES, on_main(differing("openapi.yaml", "sub"), here="")),
        "only the shared branch differs: billing/openapi.yaml (edited); could not read: "
        "billing/sub on origin/main; last fetched: 2026-12-25; your clone, on no branch, matches "
        "the map; a colleague may have updated the row already: pull the team project, then in "
        "billing run git fetch origin, then git remote set-head origin --auto, and look again: if "
        "this stays and your team works on origin/main, the row may be out of date; update it from "
        "a clone that stands on origin/main, pulled",
    ),
    "L5": (
        provenance.Judged(
            differing("proto/a.proto"), on_main(differing("openapi.yaml"))
        ),
        "changed since read: billing/openapi.yaml (edited) on origin/main; last fetched: "
        "2026-12-25; your clone, on feature/x, differs too; a colleague may have updated the row "
        "already: pull the team project, then in billing run git fetch origin, then git remote "
        "set-head origin --auto, and look again: if this stays and your team works on origin/main, "
        "the row may be out of date; update it from a clone that stands on origin/main, pulled",
    ),
    "L6": (
        provenance.Judged(differing("openapi.yaml"), on_main(None)),
        "changed since read: billing/openapi.yaml (edited); this can mean your billing clone is "
        "at another commit than the last writer's, or holds uncommitted edits or a file git "
        "ignores there, such as a generated one; you are on feature/x; shared branch not known: "
        "git could not read all of origin/main on this machine, as in a partial clone; nothing "
        "was fetched",
    ),
}


@pytest.mark.parametrize("line", list(JUDGED_LINES))
def test_the_six_lines_of_a_clone_and_its_shared_branch(line: str) -> None:
    """freshness-shared-branch#TC-11"""
    judged, text = JUDGED_LINES[line]
    assert judged.line == f"freshness billing: {text}"


def test_a_branch_name_reaches_no_line_as_it_is() -> None:
    """freshness-shared-branch#TC-11: git takes a sign in a branch's name that a terminal reads as
    an order (here U+202E, which turns the text around). Each line that names a branch masks it."""
    named = "origin/\u202emain"
    for clone, theirs in (
        (AGREES, AGREES),
        (differing("openapi.yaml"), AGREES),
        (AGREES, differing("openapi.yaml")),
        (differing("openapi.yaml"), differing("openapi.yaml")),
    ):
        shared = provenance.Shared(named, "\u202ehere", "2026-12-25", theirs)
        line = provenance.Judged(clone, shared).line
        assert "main" in line and "\u202e" not in line, line


def test_a_line_break_or_a_control_character_in_a_name_stays_on_one_line() -> None:
    """freshness-shared-branch#TC-12: the branch the clone stands on, the shared branch and a file,
    each with such a character, in the line that names all three."""
    verdict = differing(provenance.escape("api/line\nbreak.proto"))
    shared = provenance.Shared("origin/ma\nin", "x\x1b[31m", "", verdict)
    line = provenance.Judged(verdict, shared).line
    assert "billing/api/line?break.proto (edited) on origin/ma?in; " in line
    assert "; your clone, on x?[31m, differs too; " in line
    assert all(" " <= char <= "~" for char in line), line
    unknown = provenance.Shared(here="x\r", reason="a\nreason")
    assert provenance.Judged(verdict, unknown).line.endswith(
        "; you are on x?; shared branch not known: a?reason"
    )


def test_the_digest_check_sees_a_planted_digest() -> None:
    """The planted positives of `holds_digest`, which every verdict case runs on its line
    (team-map-provenance#NFR-04: no verdict text holds a digest)."""
    assert holds_digest(f"svc/a.proto (edited, {A_NOW})")
    assert holds_digest("svc/a.proto (edited, 0123456789abcde0)")
    assert holds_digest("sha256:")
    assert not holds_digest("changed since read: svc/a.proto (edited)")


def test_the_blind_spot_sentence_is_the_approved_printed_form() -> None:
    """team-map-provenance#D-07's sentence, a printed form of the lookup and the scan
    (team-map-provenance#TC-64's last line), as team-map-provenance#CH-39 words it, with the
    case team-project-collaboration#TC-154 adds, a monorepo service's file outside its folder:
    one line of printable ASCII with no digest."""
    sentence = provenance.BLIND_SPOT
    assert sentence == (
        "Freshness compares only the files service-index reads to fill a row, and in a "
        "package.json or a root AGENTS.md or README.md only the parts it reads; a change "
        "anywhere else in the service, its code included, reads as unchanged, and so does a "
        "change to a file outside the service's folder that a monorepo's service is read "
        "from, its root lock file among them."
    )
    assert all(" " <= char <= "~" for char in sentence)
    assert not holds_digest(sentence)


# --- the module's imports ------------------------------------------------------------------


def test_provenance_imports_no_kit_module_but_workspace_and_spec_tables() -> None:
    """team-map-provenance#TC-133 (team-map-provenance#NFR-01): the standard library and two of
    the kit's modules, so the indexer can import it with no cycle. Each scan is fired first at
    a planted import it must name."""
    planted = "\n".join(
        [
            "import os",
            "import lemmi_ai_kit.service_index",
            "from lemmi_ai_kit import checks",
            "from lemmi_ai_kit.cli import main",
            "from . import mermaid",
            "from .spec_check import KINDS",
            "from lemmi_ai_kitty import other",
        ]
    )
    assert kit_modules(planted) == [
        "service_index",
        "checks",
        "cli",
        "mermaid",
        "spec_check",
    ]
    assert provenance.__file__ is not None
    source = Path(provenance.__file__).read_text(encoding="utf-8")
    found = kit_modules(source)
    assert found and set(found) <= {"workspace", "spec_tables"}, found
    outsiders, count = non_standard_imports(source)
    assert count >= 1 and outsiders == (), outsiders
    outsiders, _ = non_standard_imports(f"{source}\nimport yaml\n")
    assert [imported.name for imported in outsiders] == ["yaml"]
