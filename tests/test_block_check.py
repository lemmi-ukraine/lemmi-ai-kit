"""`lint blocks`: the kit's marked blocks in AGENTS.md and CLAUDE.md (kit-block-lint).

Real files in a temporary folder, the real CLI. A case reads the lines it planted, the exit
code and the last line's first two words, never a sentence. The markers are written here by
hand, not taken from the code under test, so the cases are a reading apart from it.
"""

from __future__ import annotations

import itertools
import os
import re
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from lemmi_ai_kit import block_check, checks, scaffold
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root, load_manifest
from lemmi_ai_kit.spec_tables import CouldNotMeasure, parse_document

OK, BROKEN, NOT_CHECKED = "BLOCKS OK", "BLOCKS BROKEN", "BLOCKS NOT CHECKED"
IDS = ("commands", "restart", "team-map")


def begin(block: str) -> str:
    return f"<!-- lemmi-ai-kit:begin {block} (generated from project detection) -->"


def end(block: str) -> str:
    return f"<!-- lemmi-ai-kit:end {block} -->"


def pair(block: str, *body: str) -> list[str]:
    return [begin(block), *(body or ("text",)), end(block)]


def put(root: Path, name: str, lines: list[str]) -> None:
    (root / name).write_bytes(("\n".join(lines) + "\n").encode())


def run(
    root: Path, capsys: pytest.CaptureFixture[str], *extra: str
) -> tuple[int, list[str]]:
    code = main(["lint", "blocks", "--project", str(root), *extra])
    return code, capsys.readouterr().out.splitlines()


def at(lines: list[str], name: str = "AGENTS.md") -> list[int]:
    """The line numbers the report gives for `name`."""
    found = (re.match(rf"{re.escape(name)}:(\d+): ", line) for line in lines)
    return [int(match[1]) for match in found if match]


def link_or_skip(link: Path, target: Path | str) -> None:
    try:
        link.symlink_to(target)
    except OSError as error:
        pytest.skip(
            f"this system refuses to make a symbolic link ({type(error).__name__})"
        )


@pytest.mark.parametrize(
    ("lines", "reported"),
    [
        # kit-block-lint#TC-01 (AC-02)
        pytest.param(
            [*pair("commands", "one"), *pair("commands", "two")], [4], id="duplicate"
        ),
        pytest.param(
            [*pair("restart"), *pair("restart"), *pair("restart")],
            [4, 7],
            id="three-of-one-id",
        ),
        # kit-block-lint#TC-03 (AC-03)
        pytest.param(
            [begin("commands"), "x", *pair("conventions")], [1], id="begin-no-end"
        ),
        pytest.param(
            ["x", end("commands"), *pair("conventions")], [2], id="end-no-begin"
        ),
        pytest.param(
            [begin("commands"), "x", *pair("commands")], [3], id="second-begin"
        ),
        # kit-block-lint#TC-04 (AC-04)
        pytest.param(
            [
                begin("commands"),
                begin("conventions"),
                end("commands"),
                end("conventions"),
            ],
            [2],
            id="crossing",
        ),
        pytest.param(
            [begin("commands"), *pair("team-map"), end("commands")],
            [2],
            id="workspace-block-inside",
        ),
        pytest.param(
            [
                begin("commands"),
                *pair("restart"),
                *pair("conventions"),
                end("commands"),
            ],
            [2, 5],
            id="two-blocks-inside",
        ),
        # kit-block-lint#TC-05 (AC-05)
        pytest.param(
            [f"4. {begin('restart')}", "x", f"x {end('restart')}"],
            [1, 3],
            id="not-alone",
        ),
        pytest.param(
            [
                "<!-- lemmi-ai-kit:begin commands (generated",
                "from detection) -->",
                end("commands"),
            ],
            [1, 3],
            id="cut-by-a-line-break",
        ),
        pytest.param(["<!-- lemmi-ai-kit:begin -->", "x"], [1], id="no-id"),
        pytest.param(
            [f"{begin('commands')} uv sync {end('commands')}", "x", end("commands")],
            [1, 3],
            id="begin-and-end-on-one-line",
        ),
        pytest.param(
            [
                begin("commands") + begin("restart"),
                "x",
                end("commands") + end("restart"),
            ],
            [1, 3],
            id="two-blocks-on-the-same-lines",
        ),
        pytest.param(
            [
                "<!-- lemmi-ai-kit:begin commands " + end("commands"),
                "x",
                end("commands"),
            ],
            [1, 3],
            id="two-names-in-one-comment",
        ),
        pytest.param(
            [begin("commands") + " a rule <!-- keep -->", "x", end("commands")],
            [1, 3],
            id="text-and-a-second-comment-after-it",
        ),
        pytest.param(
            [
                "<!--",
                "lemmi-ai-kit:begin commands -->",
                "x",
                "> <!--",
                "> lemmi-ai-kit:end commands -->",
                *pair("commands"),
            ],
            [2, 5],
            id="both-cut-after-the-opener",
        ),
        pytest.param(
            [
                "<!-- lemmi-ai-kit:",
                "begin commands -->",
                "x",
                "<!-- lemmi-ai-kit:",
                "end commands -->",
            ],
            [1, 4],
            id="both-cut-after-the-name",
        ),
        pytest.param(
            [
                "<!-- lemmi-ai-kit: begin commands -->",
                "x",
                "<!-- lemmi-ai-kit: end commands -->",
            ],
            [1, 3],
            id="space-after-the-colon",
        ),
        pytest.param(
            [
                "<!-- lemmi-ai-kit:Begin commands -->",
                "x",
                "<!-- lemmi-ai-kit:End commands -->",
            ],
            [1, 3],
            id="capital-letters",
        ),
        pytest.param(
            ["`" + begin("commands"), "x", "`" + end("commands")],
            [1, 3],
            id="a-lone-backtick-before",
        ),
        pytest.param(
            [f"a ` {begin('commands')} ``c``", "x", f"a ` {end('commands')} ``c``"],
            [1, 3],
            id="between-unequal-backtick-runs",
        ),
    ],
)
def test_a_broken_marker_is_named_with_its_line_and_fails_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    lines: list[str],
    reported: list[int],
) -> None:
    """kit-block-lint#TC-01, #TC-03 to #TC-05: each broken shape is named at its line, and
    only there; the run is report-only, so it exits 0 under a BLOCKS BROKEN verdict."""
    put(tmp_path, "AGENTS.md", lines)
    code, out = run(tmp_path, capsys)
    assert at(out) == reported, out
    assert out[-1].startswith(BROKEN), out
    assert code == 0


def filled_agents_md() -> list[str]:
    """The kit's own template, filled as kit-setup Step 3 says (each block's markers indented
    under the stub's place), with the workspace pointer block first and a project rule last."""
    template = assets_root() / "templates" / "AGENTS.md"
    lines: list[str] = ["# AGENTS.md", "", *pair("team-map", "Services: a, b"), ""]
    blocks = iter(["commands", "conventions", "restart"])
    for line in template.read_text(encoding="utf-8").splitlines()[1:]:
        if line.startswith("> TODO(project)") or "TODO(project): " in line:
            lines += [f"   {marker}" for marker in pair(next(blocks))]
        else:
            lines.append(line)
    assert next(blocks, None) is None, "the template has fewer stubs than blocks"
    return [*lines, *pair("project-rules", "- a rule")]


STAMPED = (
    "<!-- lemmi-ai-kit:begin skills-index (version 1.4.0+codex.20261216000000, generated from "
    "the kit's catalog; kit-setup refresh updates this block) -->"
)


@pytest.mark.parametrize(
    "first", [None, STAMPED], ids=["plain-note", "version-in-the-note"]
)
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_the_files_the_kit_writes_have_whole_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], first: str | None, newline: str
) -> None:
    """kit-block-lint#TC-07 and #TC-08 (AC-01, AC-07): the files kit-setup writes pass, each
    block listed, with either note in the skills index's begin marker, LF or CRLF, after a
    byte-order mark."""
    index = scaffold.render_skills_index(load_manifest()).splitlines()
    if first is not None:
        index[0] = first
    claude = [
        "# CLAUDE.md",
        "@AGENTS.md",
        *pair("workspace-import", "@AGENTS.md"),
        *index,
    ]
    for name, lines in (("AGENTS.md", filled_agents_md()), ("CLAUDE.md", claude)):
        text = "﻿" + newline.join(lines) + newline
        (tmp_path / name).write_bytes(text.encode("utf-8"))
    code, out = run(tmp_path, capsys)
    assert (code, at(out), at(out, "CLAUDE.md")) == (0, [], []), out
    assert out[-1].startswith(OK), out
    for block in ("team-map", "commands", "conventions", "restart", "project-rules"):
        assert re.search(
            rf"^blocks: AGENTS\.md: .*\b{block} \d+-\d+", "\n".join(out), re.M
        ), out
    number = len(claude) - len(index) + 1
    assert f"skills-index {number}-{len(claude)}" in "\n".join(out)


def test_a_second_stamped_index_is_a_second_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-block-lint#TC-02 (AC-02, AC-07): the block the kit prints, then the same block with
    a version in its begin marker's note: the second one's begin line is named."""
    index = scaffold.render_skills_index(load_manifest()).splitlines()
    put(tmp_path, "CLAUDE.md", [*index, STAMPED, *index[1:]])
    code, out = run(tmp_path, capsys)
    assert (code, at(out, "CLAUDE.md")) == (0, [len(index) + 1]), out
    assert out[-1].startswith(BROKEN)


def test_an_example_of_a_marker_is_no_marker(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-block-lint#TC-09 (AC-06): a fenced block and code spans are examples; the real
    block below them is listed at its own lines, the positive precondition."""
    put(
        tmp_path,
        "AGENTS.md",
        [
            "```",
            *pair("commands"),
            f"4. {begin('restart')}",
            "```",
            "Blocks start at `<!-- lemmi-ai-kit:begin` and end at `<!-- lemmi-ai-kit:end`.",
            f"As in `x {begin('commands')} y` and ``{end('commands')}``, or `lemmi-ai-kit:end`.",
            *pair("commands"),
        ],
    )
    code, out = run(tmp_path, capsys)
    assert (code, at(out)) == (0, []), out
    assert "blocks: AGENTS.md: commands 9-11" in out, out
    assert out[-1].startswith(OK), out


OURS, MIDDLE, THEIRS = "<<<<<<< HEAD", "=======", ">>>>>>> theirs"


@pytest.mark.parametrize(
    ("lines", "reported"),
    [
        pytest.param(
            pair("commands", OURS, "uv sync", MIDDLE, "uv sync --dev", THEIRS),
            [2, 6],
            id="a-whole-conflict",
        ),
        pytest.param(pair("commands", OURS, "uv sync"), [2], id="only-the-first-mark"),
        pytest.param(pair("commands", "uv sync", THEIRS), [3], id="only-the-last-mark"),
        pytest.param(
            [OURS, "a rule", MIDDLE, *pair("commands", "uv sync", THEIRS)],
            [6],
            id="begun-above-the-block",
        ),
        pytest.param(
            [*pair("commands", OURS, "uv sync"), MIDDLE, "a rule", THEIRS],
            [2],
            id="ended-below-the-block",
        ),
        pytest.param(
            [*pair("commands"), "x", *pair("restart", OURS, MIDDLE, THEIRS)],
            [6, 8],
            id="in-the-second-block",
        ),
        pytest.param(
            pair("commands", "```", "uv sync", "```", OURS, MIDDLE, THEIRS),
            [5, 7],
            id="below-a-code-block",
        ),
        pytest.param(
            pair("commands", "<<<<<<<", "uv sync", MIDDLE, "uv sync --dev", ">>>>>>>"),
            [2, 6],
            id="marks-without-a-label",
        ),
        pytest.param(
            pair("commands", "Run `uv", OURS, "sync`", MIDDLE, "lock`", THEIRS),
            [3, 7],
            id="over-a-code-span-that-wraps",
        ),
    ],
)
def test_a_conflict_mark_left_inside_a_block_is_named(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    lines: list[str],
    reported: list[int],
) -> None:
    """A block whose markers are whole and whose text still holds a git merge conflict, or one
    mark of a conflict half cleaned up, is BLOCKS BROKEN with each such mark's line, and the
    block is still listed."""
    put(tmp_path, "AGENTS.md", lines)
    code, out = run(tmp_path, capsys)
    assert (code, at(out)) == (0, reported), out
    assert out[-1].startswith(BROKEN), out
    assert re.search(r"^blocks: AGENTS\.md: .*\bcommands \d+-\d+", "\n".join(out), re.M)


@pytest.mark.parametrize(
    "lines",
    [
        pytest.param(
            pair("commands", "```text", OURS, "a", MIDDLE, "b", THEIRS, "```"),
            id="quoted-in-a-code-fence",
        ),
        pytest.param(
            pair("commands", f"Look for `{OURS}` and `{THEIRS}`."),
            id="quoted-in-code-spans",
        ),
        pytest.param(pair("commands", "Testing", MIDDLE), id="an-underlined-heading"),
        pytest.param(
            pair("commands", "<<<<<<<<<<<< read this first", "<<<<<<<EOF"),
            id="other-runs-of-the-opening-sign",
        ),
        pytest.param(
            pair("commands", ">>>>>> six", ">>>>>>>seven", ">>>>>>>> eight"),
            id="block-quotes-of-many-levels",
        ),
        pytest.param(
            [OURS, "a", MIDDLE, "b", THEIRS, *pair("commands"), OURS, MIDDLE, THEIRS],
            id="outside-every-block",
        ),
    ],
)
def test_text_that_is_no_conflict_inside_a_block_stays_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], lines: list[str]
) -> None:
    """The control: marks a block quotes in a code fence or a code span on one line are an
    example, seven equals signs under a line are a heading, a run of signs that git does not
    write is text, and a conflict outside every kit block is not this check's."""
    put(tmp_path, "AGENTS.md", lines)
    code, out = run(tmp_path, capsys)
    assert (code, at(out)) == (0, []), out
    assert out[-1].startswith(OK), out


@pytest.mark.parametrize("kind", ["utf-16", "open-fence", "folder", "dangling-link"])
def test_a_file_it_cannot_read_is_never_a_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """kit-block-lint#TC-10 (AC-08): a CLAUDE.md it cannot read is NOT CHECKED and exits 2,
    and the finding in AGENTS.md is still named, which shows the run did its work."""
    put(tmp_path, "AGENTS.md", [*pair("commands"), *pair("commands")])
    claude = tmp_path / "CLAUDE.md"
    if kind == "utf-16":
        claude.write_bytes("\n".join(pair("skills-index")).encode("utf-16"))
    elif kind == "open-fence":
        put(tmp_path, "CLAUDE.md", ["```", *pair("skills-index")])
    elif kind == "folder":
        claude.mkdir()
    else:
        link_or_skip(claude, tmp_path / "nowhere.md")
    code, out = run(tmp_path, capsys)
    assert code == 2, out
    assert [line for line in out if line.startswith("NOT CHECKED: CLAUDE.md")], out
    assert at(out) == [4], "the file that was read keeps its finding"
    assert out[-1].startswith(NOT_CHECKED), out


def test_an_absent_file_is_said_and_both_absent_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-block-lint#TC-11 (AC-09, AC-11): neither file is a usage error; CLAUDE.md alone is
    checked, and the absent AGENTS.md is said."""
    code, out = run(tmp_path, capsys)
    assert code == 2 and out[-1].startswith("error: "), out
    put(tmp_path, "CLAUDE.md", ["# CLAUDE.md"])
    code, out = run(tmp_path, capsys)
    assert code == 0 and out[-1].startswith(OK), out
    assert any(line.startswith("AGENTS.md: ") for line in out), out


@pytest.mark.parametrize("link", ["symlink", "hard link"])
def test_one_file_under_two_names_is_read_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], link: str
) -> None:
    """kit-block-lint#TC-13 (AC-10): CLAUDE.md as a second name of AGENTS.md is read once."""
    put(tmp_path, "AGENTS.md", [*pair("commands"), *pair("commands")])
    if link == "symlink":
        link_or_skip(tmp_path / "CLAUDE.md", "AGENTS.md")
    else:
        os.link(tmp_path / "AGENTS.md", tmp_path / "CLAUDE.md")
    code, out = run(tmp_path, capsys)
    assert (code, at(out), at(out, "CLAUDE.md")) == (0, [4], []), out


def test_a_second_name_the_system_cannot_compare_is_not_checked(
    tmp_path: Path,
) -> None:
    """kit-block-lint#TC-13, kit-block-lint#CH-04: when the system cannot say whether CLAUDE.md
    is a second name of the file read before it, CLAUDE.md is not checked, the reason names the
    file that could not be compared, and no absolute path is printed. Called directly, because
    through the CLI the file read first would have to vanish between two system calls."""
    there, gone = tmp_path / "CLAUDE.md", tmp_path / "AGENTS.md"
    there.write_text("# CLAUDE.md\n", encoding="utf-8")
    for path, standing, named, unnamed in (
        (there, [gone], gone.name, None),
        (gone, [there], None, there.name),
    ):
        with pytest.raises(CouldNotMeasure) as caught:
            block_check._same_as_read(path, standing)  # pyright: ignore[reportPrivateUsage]
        shown = caught.value.render(tmp_path)
        assert caught.value.path == path, shown
        assert shown.startswith(f"{path.name}: "), shown
        assert named is None or named in caught.value.what, shown
        assert unnamed is None or unnamed not in caught.value.what, shown
        assert str(tmp_path) not in shown, shown


@pytest.mark.parametrize("target", [[], ["all"], ["instructions"]])
def test_every_other_lint_run_is_unchanged(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    target: list[str],
) -> None:
    """kit-block-lint#TC-12 (NFR-01): no other lint run reads the blocks, so a file with two
    blocks of one id and a CLAUDE.md that is not UTF-8 still pass them. The control: green
    at the base. CODEX_HOME is an input the instructions target reads; it is set so the run
    stays off the developer machine's global file."""
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "none"))
    put(tmp_path, "AGENTS.md", [*pair("commands"), *pair("commands")])
    (tmp_path / "CLAUDE.md").write_bytes(b"\xff\xfe")
    assert main(["lint", *target, "--project", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "LINT PASSED" in out and "BLOCKS" not in out and "CLAUDE.md" not in out
    assert block_check.BLOCKS_TARGET not in checks.LINT_TARGETS


@pytest.mark.parametrize("extra", [["--list-entries"], ["notes.md"]])
def test_an_option_it_does_not_take_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    """kit-block-lint#TC-14 (AC-11): an inventory and a FILE are refused with a line that
    names the target."""
    put(tmp_path, "AGENTS.md", pair("commands"))
    assert main(["lint", "blocks", *extra, "--project", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert out.startswith("error: ") and "blocks" in out, out


@pytest.mark.parametrize(
    ("extra", "ignored"),
    [
        (["--since", "2026-01-01"], True),
        (["--resolve-anchors"], True),
        (["--since", "yesterday"], False),
        (["--list-commands"], False),
        (["--stand-in", "NAME=VALUE"], False),
        (["--check-digests"], False),
        (["--print-digest", "AGENTS.md"], False),
        (["--strict"], False),
        (["--no-attribution"], False),
    ],
)
def test_every_other_option_of_lint_is_ignored_or_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str], ignored: bool
) -> None:
    """kit-block-lint#TC-14 (AC-11), kit-block-lint#CH-08: the spec's options line, row by row.
    A `--since` date and `--resolve-anchors` change neither the exit nor a line of the report;
    every other option of `lint` but `--project`, and a `--since` that is no date, is an
    `error: ` line with exit 2 before anything is read."""
    put(tmp_path, "AGENTS.md", [*pair("commands"), *pair("commands")])
    plain = run(tmp_path, capsys)
    assert plain[0] == 0 and plain[1][-1].startswith(BROKEN), plain
    code, out = run(tmp_path, capsys, *extra)
    if ignored:
        assert (code, out) == plain, out
    else:
        assert code == 2 and len(out) == 1 and out[0].startswith("error: "), out


MARKERS = [edge(block) for block in IDS for edge in (begin, end)]


def whole(sequence: tuple[str, ...]) -> bool:
    """The rule itself, written apart from the code: begin a, end a, begin b, end b and so on,
    each id once."""
    firsts, seconds = sequence[::2], sequence[1::2]
    return (
        len(sequence) % 2 == 0
        and len(set(firsts)) == len(firsts)
        and all(
            first in (begin(block) for block in IDS) and second == end(first.split()[2])
            for first, second in zip(firsts, seconds, strict=True)
        )
    )


def test_it_passes_exactly_the_files_whose_blocks_are_whole() -> None:
    """kit-block-lint#TC-06 (NFR-04), first set: every order of up to 6 markers of three ids,
    each on its own line, is clean exactly when the rule holds."""
    tried = clean = 0
    for length in range(7):
        for sequence in itertools.product(MARKERS, repeat=length):
            found = block_check.blocks_of(
                parse_document(Path("x.md"), "\n".join(sequence)), "x.md"
            )
            assert (not found.findings) == whole(sequence), sequence
            tried += 1
            clean += not found.findings
    assert (tried, clean) == (sum(6**n for n in range(7)), 1 + 3 + 6 + 6)


def test_it_passes_exactly_the_lines_that_hold_one_marker_alone() -> None:
    """kit-block-lint#TC-06 (NFR-04), second set: every order of up to 6 pieces, a line break
    and a word among them, so that markers share lines, is clean exactly when each marker is
    alone on its line and the rule holds for them."""
    pieces = [*MARKERS[:4], "\n", "x"]
    tried = clean = shared = 0
    for length in range(7):
        for sequence in itertools.product(pieces, repeat=length):
            text = "".join(sequence)
            lines = [line for line in text.split("\n") if "lemmi-ai-kit" in line]
            alone = all(line in MARKERS for line in lines)
            found = block_check.blocks_of(parse_document(Path("x.md"), text), "x.md")
            assert (not found.findings) == (alone and whole(tuple(lines))), repr(text)
            tried += 1
            clean += not found.findings and bool(lines)
            shared += not alone
    assert tried == sum(6**n for n in range(7))
    assert clean > 0 and shared > 0, (clean, shared)


def test_the_report_is_ascii_and_quotes_no_text_of_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-block-lint#TC-15 (NFR-02, NFR-03): the named line's text, Cyrillic and a planted
    word, is never printed, nor the project's path, and the folder's bytes do not change."""
    word = "секрет secret"
    put(tmp_path, "AGENTS.md", [*pair("commands", word), f"{word} {end('commands')}"])
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}
    code, out = run(tmp_path, capsys)
    assert (code, at(out)) == (0, [4]), out
    text = "\n".join(out)
    assert text.isascii() and "secret" not in text and str(tmp_path) not in text
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


SHAPES: dict[str, Callable[[int], list[str]]] = {
    "begins of distinct ids": lambda n: [begin(f"id{i}") for i in range(n)],
    "pairs of one id": lambda n: pair("commands") * (n // 3),
    "nested ids": lambda n: (
        [begin(f"i{i}") for i in range(n // 2)]
        + [end(f"i{i}") for i in reversed(range(n // 2))]
    ),
    "conflict marks below many blocks": lambda n: (
        pair("commands") * (n // 6) + [OURS] * (n // 2)
    ),
    "openers on one line": lambda n: ["x " + "<!-- lemmi-ai-kit:beginx " * n],
    "closers on one line": lambda n: [begin("commands")[:-4] + " -->  " * n + "z"],
    "blanks on one line": lambda n: ["<!-- lemmi-ai-kit:begin x" + " " * n + "z"],
    "backticks on one line": lambda n: ["x" + "`" * n],
    "unequal backtick runs": lambda n: ["x" + "`a``b" * n],
    "a name and code spans": lambda n: ["`a` " * n + "<!-- lemmi-ai-kit:"],
    "blanks after openers": lambda n: ["<!--" + " " * n + "<!--" + " " * n],
}


@pytest.mark.parametrize("shape", SHAPES)
def test_a_hostile_file_costs_linear_time(shape: str) -> None:
    """kit-block-lint#TC-16 (NFR-05): 40,000 of each shape, one call, under 5 s."""
    document = parse_document(Path("x.md"), "\n".join(SHAPES[shape](40_000)))
    start = time.perf_counter()
    block_check.blocks_of(document, "x.md")
    assert time.perf_counter() - start < 5
