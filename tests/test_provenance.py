"""`provenance`, the kit-only block of the map file: its format, its escape and its parser.

The block is the third kit-marked block of `.ai/team-map.md`, which only `service-index` writes:
per service the kit's values and the stamp, one record a line between a begin marker that
carries a note and an end marker. A function case calls the module; a case the parser must read
writes a map file under `tmp_path` and reads it back through the workspace guard, as the commands
will. Every refusal of the parser is planted on one line of a clean block of two entries, which
the module composed and which is every plant's negative control.
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
from collections.abc import Sequence
from pathlib import Path

import pytest
from test_service_index import OVERVIEW_BEGIN, TEAM_MAP_BEGIN
from test_spec_check import non_standard_imports

from lemmi_ai_kit import checks, provenance, service_index, workspace
from lemmi_ai_kit.provenance import Entry, StampedFile
from lemmi_ai_kit.spec_tables import CouldNotMeasure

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
# Produces twice, a read file with a digest, a file counted by its name and an `unread` mark.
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

# The three-service fixture's four entries as the design's example records them, in order.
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
    # team-map-provenance#AC-21's merge-conflict marker, each of its three lines, and a whole
    # conflict as git leaves one, named at its first line.
    pytest.param(14, ["<<<<<<< HEAD", CLEAN_RECORDS[13]], CONFLICT, id="conflict-ours"),
    pytest.param(14, ["======="], CONFLICT, id="conflict-middle"),
    pytest.param(14, [">>>>>>> theirs"], CONFLICT, id="conflict-theirs"),
    pytest.param(
        14,
        [
            "<<<<<<< HEAD",
            CLEAN_RECORDS[13],
            "=======",
            "file api/orders.openapi.yaml sha256:fedcba9876543210",
            ">>>>>>> theirs",
        ],
        CONFLICT,
        id="conflict-whole",
    ),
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
