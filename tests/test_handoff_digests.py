"""Hand-off document digests: `lint handoffs FILE --check-digests` and `--print-digest PATH`.

A note records, under `## Durable anchors`, one `Digest:` line for each document its
receiver must read and must not change; the check recomputes each sha256, CRLF read as LF.
Every expected digest below is computed with `hashlib` on the test's own literal bytes,
never by the code under test, and every project is a real temporary folder, outside any git
repository but for the one the both-flags control commits to a repository of its own, driven
through the real CLI in process.

A run that cannot measure also exits 2 when it meets a usage error or an `OSError`, so each
exit-2 case asserts its own line as well: a could-not-measure case its line and that no line
starts `error:`, a refusal case the refusal's own words.
"""

import ast
import hashlib
import os
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

from lemmi_ai_kit import checks, cli
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root

_REPO_ROOT = Path(__file__).resolve().parents[1]
_TEMPLATE = assets_root() / "ai" / "templates" / "handoff.md"
_STUB = (
    _REPO_ROOT
    / "plugins"
    / "orchestration"
    / "skills"
    / "agent-delegate"
    / "assets"
    / "handoff-stub.md"
)

_NOTE = ".ai/handoffs/2026-12-03-x.md"
_A = b"alpha\n"
_B = b"beta\n"
_VALUE = "ab" * 32  # 64 lowercase hexadecimal digits that are no document's digest


def _sha(data: bytes) -> str:
    """The oracle: hashlib on the test's own bytes."""
    return hashlib.sha256(data).hexdigest()


def _bullet(path: str, value: str) -> str:
    """A Digest line written by hand, for the forms the formatter would never print."""
    return f"- Digest: `{path}` `{value}`"


def _note(
    *anchors: str, status: str = "in-progress. The second half is not done."
) -> str:
    """A conforming v1 note, shaped like `test_checks._GOOD_HANDOFF`, with `anchors` added
    to its Durable anchors."""
    lines = ["- branch `feature/thing`", "- charter `tasks/TECH-thing.md`", *anchors]
    return (
        "# Hand-off\n\n"
        "## Scope\nThe one slice. Not the rest.\n\n"
        "## Durable anchors\n" + "\n".join(lines) + "\n\n"
        "## Preconditions\n- `git status --short` -> clean tree\n\n"
        "## Verification\n- `pytest -q` -> 0 failed\n\n"
        f"## Status\n{status}\n"
    )


def _line_of(text: str, needle: str) -> int:
    """The number of the one line of `text` that holds `needle`."""
    numbers = [n for n, line in enumerate(text.splitlines(), 1) if needle in line]
    assert len(numbers) == 1, numbers
    return numbers[0]


def _project(base: Path, note: str, documents: dict[str, bytes]) -> Path:
    """A project root holding `.ai/`, the note at `_NOTE` and each document's exact bytes."""
    root = base / "project"
    (root / ".ai" / "handoffs").mkdir(parents=True)
    (root / _NOTE).write_text(note, encoding="utf-8", newline="\n")
    for relative, data in documents.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


def _digest_project(base: Path) -> Path:
    """handoff-document-digests#TC-06's project: the note records `docs/a.md` and `docs/b.md`
    with hashlib's digests."""
    note = _note(
        checks.format_digest_line("docs/a.md", _sha(_A)),
        checks.format_digest_line("docs/b.md", _sha(_B)),
    )
    return _project(base, note, {"docs/a.md": _A, "docs/b.md": _B})


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, list[str]]:
    code = main(list(argv))
    return code, capsys.readouterr().out.splitlines()


def _check(capsys: pytest.CaptureFixture[str], root: Path) -> tuple[int, list[str]]:
    """The handoff-document-digests#TC-06 command."""
    return _run(
        capsys, "lint", "handoffs", _NOTE, "--check-digests", "--project", str(root)
    )


def _print_digest(
    capsys: pytest.CaptureFixture[str], root: Path, path: str
) -> tuple[int, list[str]]:
    return _run(
        capsys, "lint", "handoffs", "--print-digest", path, "--project", str(root)
    )


def _summary(lines: list[str]) -> str:
    found = [line for line in lines if line.startswith("--- digests:")]
    assert len(found) == 1, lines
    return found[0]


def _no_usage_error(lines: list[str]) -> None:
    assert not any(line.startswith("error:") for line in lines), lines


def _snapshot(root: Path) -> dict[str, bytes | None]:
    """Every path under `root` with its bytes, a folder as `None`."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


# --- the digest rule and the line it is recorded in -------------------------------------------


def test_the_digest_reads_crlf_as_lf_and_keeps_a_lone_cr_and_a_bom() -> None:
    """handoff-document-digests#TC-01 (handoff-document-digests#AC-01,
    handoff-document-digests#AC-07), and the formatter's form with its hex lowercased."""
    assert checks.document_digest(b"a\nb\n") == _sha(b"a\nb\n")
    assert checks.document_digest(b"a\r\nb\r\n") == _sha(b"a\nb\n")
    assert checks.document_digest(b"a\rb") == _sha(b"a\rb")
    assert checks.document_digest(b"a\rb") != _sha(b"a\nb")
    assert checks.document_digest(b"") == _sha(b"")
    bom = b"\xef\xbb\xbfa\n"
    assert checks.document_digest(bom) == _sha(bom)
    assert checks.document_digest(bom) != _sha(b"a\n")
    assert checks.format_digest_line("docs/a.md", _VALUE.upper()) == (
        f"- Digest: `docs/a.md` `sha256:{_VALUE}`"
    )


def test_print_digest_prints_the_one_line_to_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-02 (handoff-document-digests#AC-01): a CRLF document
    prints the digest of its LF text."""
    root = _project(tmp_path, _note(), {"docs/a.md": b"one\r\ntwo\r\n"})
    expected = _sha(b"one\ntwo\n")

    assert _print_digest(capsys, root, "docs/a.md") == (
        0,
        [f"- Digest: `docs/a.md` `sha256:{expected}`"],
    )


@pytest.mark.parametrize(
    ("path", "reason"),
    [("docs/gone.md", "no such file"), ("docs", "not a regular file")],
    ids=["missing", "folder"],
)
def test_print_digest_names_a_path_it_cannot_read_and_prints_no_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], path: str, reason: str
) -> None:
    """handoff-document-digests#TC-03 and handoff-document-digests#TC-04
    (handoff-document-digests#AC-02)."""
    root = _project(tmp_path, _note(), {"docs/a.md": _A})

    code, lines = _print_digest(capsys, root, path)

    assert code == 2
    assert any(
        "could not measure" in line and path in line and reason in line
        for line in lines
    ), lines
    assert not any(line.startswith(("- Digest:", "error:")) for line in lines), lines


def test_print_digest_refuses_an_absolute_path_and_one_through_dotdot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-05 (handoff-document-digests#AC-02,
    handoff-document-digests#NFR-02): each is a usage error that names the PATH. The absolute
    paths are fixed text, never built from `tmp_path`, so the machine's temp folder cannot
    change the line they must be found in."""
    root = _project(tmp_path, _note(), {"docs/a.md": _A})

    for path in ("/abs/x.md", "C:/abs/x.md", "docs/../docs/a.md"):
        code, lines = _print_digest(capsys, root, path)

        assert code == 2
        assert any(
            line.startswith("error:") and "--print-digest" in line and path in line
            for line in lines
        ), lines
        assert not any(line.startswith("- Digest:") for line in lines), lines


@pytest.mark.parametrize(
    ("name", "refusal"),
    [
        ("docs/naïve.md", "cannot be recorded in an ASCII line"),
        ("docs/a`b.md", "holds a backtick"),
    ],
    ids=["non-ascii-letter", "backtick"],
)
def test_print_digest_refuses_a_name_the_line_cannot_carry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, refusal: str
) -> None:
    """handoff-document-digests#AC-02 (handoff-document-digests#NFR-02): the document exists
    and can be read, but the line printed for its name would be ASCII, or would end its
    backtick span early, and so could never be found again by the check: could not measure,
    with no line to copy."""
    root = _project(tmp_path, _note(), {name: _A})

    code, lines = _print_digest(capsys, root, name)

    assert code == 2, lines
    assert any(
        line.startswith("could not measure:") and refusal in line for line in lines
    ), lines
    assert not any(line.startswith(("- Digest:", "error:")) for line in lines), lines
    assert all(line.isascii() for line in lines), lines


# --- one note's recorded digests --------------------------------------------------------------


def test_check_digests_passes_when_nothing_moved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-06 (handoff-document-digests#AC-03): two lines counted,
    so the pass is not over an empty population."""
    root = _digest_project(tmp_path)

    code, lines = _check(capsys, root)

    assert code == 0, lines
    summary = _summary(lines)
    assert "2 line(s): 2 unchanged, 0 changed, 0 could not measure" in summary
    assert "a digest binds bytes, not meaning" in summary
    assert lines[-1].startswith("LINT PASSED")


def test_check_digests_names_the_document_that_changed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-07 (handoff-document-digests#AC-04): one byte appended to
    one of two documents."""
    root = _digest_project(tmp_path)
    (root / "docs" / "b.md").write_bytes(_B + b"!")
    b_line = _line_of((root / _NOTE).read_text(encoding="utf-8"), "`docs/b.md`")

    code, lines = _check(capsys, root)

    assert code == 1, lines
    changed = [
        line
        for line in lines
        if line.startswith(f"{_NOTE}:{b_line}: ERROR") and "docs/b.md" in line
    ]
    assert len(changed) == 1, lines
    assert not any("ERROR" in line and "docs/a.md" in line for line in lines), lines
    assert "1 unchanged, 1 changed, 0 could not measure" in _summary(lines)
    assert lines[-1].startswith("LINT FAILED")


def test_check_digests_cannot_measure_a_missing_document(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-08 (handoff-document-digests#AC-05)."""
    root = _digest_project(tmp_path)
    a_line = _line_of((root / _NOTE).read_text(encoding="utf-8"), "`docs/a.md`")
    (root / "docs" / "a.md").unlink()

    code, lines = _check(capsys, root)

    assert code == 2, lines
    assert any(
        line.startswith(f"{_NOTE}:{a_line}: could not measure")
        and "docs/a.md" in line
        and "no such file" in line
        for line in lines
    ), lines
    _no_usage_error(lines)
    assert lines[-1].startswith("LINT COULD NOT MEASURE")


def test_check_digests_cannot_measure_a_folder_where_a_document_was(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-09 (handoff-document-digests#AC-06,
    handoff-document-digests#NFR-02): a folder is never opened."""
    root = _digest_project(tmp_path)
    (root / "docs" / "a.md").unlink()
    (root / "docs" / "a.md").mkdir()

    code, lines = _check(capsys, root)

    assert code == 2, lines
    assert any(
        "could not measure" in line
        and "docs/a.md" in line
        and "not a regular file" in line
        for line in lines
    ), lines
    _no_usage_error(lines)
    assert lines[-1].startswith("LINT COULD NOT MEASURE")


def test_a_read_error_is_could_not_measure_and_names_its_class(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """handoff-document-digests#TC-10 (handoff-document-digests#AC-06): no portable way
    makes a real file unreadable, so the read is replaced."""
    root = tmp_path / "project"
    document = root / "docs" / "a.md"
    document.parent.mkdir(parents=True)
    document.write_bytes(_A)
    text = _note(checks.format_digest_line("docs/a.md", _sha(_A)))
    before = checks.check_handoff_digests(text, "x.md", root)
    assert [result.state for result in before] == ["unchanged"]
    real_read_bytes = Path.read_bytes

    def refusing_read_bytes(self: Path) -> bytes:
        if self == document:
            raise PermissionError(13, "Permission denied", str(self))
        return real_read_bytes(self)

    # Replaces code only to prove the read-error guard bites (AGENTS.md, Testing model):
    # the one document's read fails, every other read is the real one.
    monkeypatch.setattr(Path, "read_bytes", refusing_read_bytes)
    results = checks.check_handoff_digests(text, "x.md", root)

    assert len(results) == 1
    assert results[0].state == "unmeasured"
    assert "docs/a.md" in results[0].message
    assert "PermissionError" in results[0].message


def test_only_the_line_endings_changed_reads_as_unchanged_lf_to_crlf(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-11 (handoff-document-digests#AC-07,
    handoff-document-digests#NFR-03)."""
    note = _note(checks.format_digest_line("docs/a.md", _sha(b"alpha\n")))
    root = _project(tmp_path, note, {"docs/a.md": b"alpha\n"})
    (root / "docs" / "a.md").write_bytes(b"alpha\r\n")

    code, lines = _check(capsys, root)

    assert code == 0, lines
    assert "1 line(s): 1 unchanged, 0 changed, 0 could not measure" in _summary(lines)


def test_only_the_line_endings_changed_reads_as_unchanged_crlf_to_lf(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-12 (handoff-document-digests#AC-07,
    handoff-document-digests#NFR-03): the line recorded is the one --print-digest printed."""
    root = _project(tmp_path, _note(), {"docs/c.md": b"x\r\ny\r\n"})
    expected = _sha(b"x\ny\n")
    code, printed = _print_digest(capsys, root, "docs/c.md")
    assert (code, printed) == (0, [f"- Digest: `docs/c.md` `sha256:{expected}`"])
    (root / _NOTE).write_text(_note(*printed), encoding="utf-8", newline="\n")
    (root / "docs" / "c.md").write_bytes(b"x\ny\n")

    code, lines = _check(capsys, root)

    assert code == 0, lines
    assert "1 line(s): 1 unchanged, 0 changed, 0 could not measure" in _summary(lines)


@pytest.mark.parametrize(
    "bullet",
    [
        _bullet("docs/a.md", "sha256:" + "a" * 63),
        _bullet("docs/a.md", "sha256:" + "a" * 63 + "g"),
        _bullet("docs/a.md", "a" * 64),
        "- Digest: `docs/a.md`",
    ],
    ids=[
        "a-63-digits",
        "b-a-g-among-64",
        "c-no-sha256-prefix",
        "d-one-span-only",
    ],
)
def test_the_reader_finds_a_line_not_in_the_form(bullet: str) -> None:
    """handoff-document-digests#TC-13 (a) to (d) (handoff-document-digests#AC-08): a form
    problem names the form expected."""
    text = _note(bullet)

    (line,) = checks.read_digest_lines(text)

    assert line.line == _line_of(text, "Digest:")
    assert checks.DIGEST_FORM in line.problem
    assert line.value == ""


@pytest.mark.parametrize(
    "path",
    ["/etc/x.md", "C:/x.md", "\\\\host\\x.md", "docs/../x.md", "docs\\..\\x.md"],
    ids=["e-posix", "f-drive", "g-unc", "h-dotdot", "i-dotdot-backslash"],
)
def test_the_reader_finds_a_path_that_leaves_the_project_root(path: str) -> None:
    """handoff-document-digests#TC-13 (e) to (i) (handoff-document-digests#AC-08): a path
    problem, which names the path."""
    text = _note(_bullet(path, "sha256:" + _VALUE))

    (line,) = checks.read_digest_lines(text)

    assert line.problem, line
    assert path in line.problem
    assert checks.DIGEST_FORM not in line.problem
    assert line.value == ""


@pytest.mark.parametrize(
    "bullet",
    [
        _bullet("docs/a.md", "sha256:" + _VALUE.upper()),
        "- digest: `docs/a.md` `sha256:" + _VALUE + "`",
        "- Digest: `docs/a.md`\n  `sha256:" + _VALUE + "`",
    ],
    ids=["j-uppercase-hex", "k-lowercase-key", "l-wrapped-before-the-value"],
)
def test_the_reader_reads_the_near_misses_as_well_formed(bullet: str) -> None:
    """handoff-document-digests#TC-13 (j) to (l) (handoff-document-digests#AC-08,
    handoff-document-digests#AC-01): each is read with its path and lowercase value."""
    text = _note(bullet)

    (line,) = checks.read_digest_lines(text)

    assert (line.line, line.path, line.value, line.problem) == (
        _line_of(text, "`docs/a.md`"),
        "docs/a.md",
        _VALUE,
        "",
    )


@pytest.mark.parametrize(
    "bullet",
    [
        "- Digest: `docs/a.md` `sha256:"
        + _VALUE
        + "`, `docs/b.md` `sha256:"
        + _VALUE
        + "`",
        "- Digest: `docs/a.md` `sha256:" + _VALUE + "` `docs/b.md`",
        "- Digest: `docs/a.md` `sha256:" + _VALUE + "` (see `docs/b.md`)",
        "- Digest: docs/a.md sha256:" + _VALUE,
    ],
    ids=["a-two-pairs", "b-a-third-span", "c-a-span-in-the-prose", "d-no-span"],
)
def test_the_reader_finds_a_line_that_holds_other_than_two_spans(bullet: str) -> None:
    """handoff-document-digests#AC-08: a path and a value and nothing else in backticks; a
    second document named on the line would never be compared, so the line is not in the
    form."""
    text = _note(bullet)

    (line,) = checks.read_digest_lines(text)

    assert line.line == _line_of(text, "Digest:")
    assert checks.DIGEST_FORM in line.problem
    assert line.value == ""


def test_a_line_naming_two_documents_cannot_pass_over_the_one_it_never_compares(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#AC-04 (handoff-document-digests#AC-08): `docs/b.md` changed
    after it was recorded on a line that also records `docs/a.md`; the check must not pass."""
    note = _note(
        f"- Digest: `docs/a.md` `sha256:{_sha(_A)}`, `docs/b.md` `sha256:{_sha(_B)}`"
    )
    root = _project(tmp_path, note, {"docs/a.md": _A, "docs/b.md": _B + b"!"})

    code, lines = _check(capsys, root)

    assert code == 2, lines
    assert any(
        line.startswith(f"{_NOTE}:{_line_of(note, 'Digest:')}: could not measure")
        for line in lines
    ), lines
    assert "1 line(s): 0 unchanged, 0 changed, 1 could not measure" in _summary(lines)
    _no_usage_error(lines)


def test_a_line_not_in_the_form_cannot_be_measured_beside_a_good_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-14 (handoff-document-digests#AC-08)."""
    malformed = _bullet("docs/z.md", "sha256:" + "a" * 63)
    note = _note(malformed, checks.format_digest_line("docs/a.md", _sha(_A)))
    root = _project(tmp_path, note, {"docs/a.md": _A})

    code, lines = _check(capsys, root)

    assert code == 2, lines
    bad_line = _line_of(note, malformed)
    assert any(
        line.startswith(f"{_NOTE}:{bad_line}: could not measure") for line in lines
    ), lines
    assert "2 line(s): 1 unchanged, 0 changed, 1 could not measure" in _summary(lines)
    _no_usage_error(lines)


def test_a_note_with_no_digest_line_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-15 (handoff-document-digests#AC-09)."""
    root = _project(tmp_path, _note(), {})

    code, lines = _check(capsys, root)

    assert code == 2, lines
    assert any("could not measure: no 'Digest:' line" in line for line in lines), lines
    assert "--- digests: 0 line(s):" in _summary(lines)
    _no_usage_error(lines)
    assert lines[-1].startswith("LINT COULD NOT MEASURE")


def test_a_note_with_no_digest_line_and_a_finding_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-16 (handoff-document-digests#AC-09): the near miss, a
    note whose own lint has a failing finding."""
    root = _project(tmp_path, _note(status="done"), {})

    code, lines = _check(capsys, root)

    assert code == 1, lines
    assert any("ERROR" in line and "must state one of" in line for line in lines), lines
    assert any("could not measure: no 'Digest:' line" in line for line in lines), lines
    assert lines[-1].startswith("LINT FAILED")


def test_could_not_measure_outranks_a_changed_document(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-17 (handoff-document-digests#AC-10)."""
    root = _digest_project(tmp_path)
    (root / "docs" / "b.md").write_bytes(_B + b"!")
    (root / "docs" / "a.md").unlink()

    code, lines = _check(capsys, root)

    assert code == 2, lines
    assert any("ERROR" in line and "docs/b.md" in line for line in lines), lines
    assert any("could not measure" in line and "docs/a.md" in line for line in lines), (
        lines
    )
    _no_usage_error(lines)
    assert lines[-1].startswith("LINT COULD NOT MEASURE (1 finding(s)")


def test_digest_lines_in_a_fence_or_a_comment_are_not_read(tmp_path: Path) -> None:
    """handoff-document-digests#TC-18 (handoff-document-digests#AC-11), with its control:
    the same two lines in the open are read."""
    root = tmp_path / "project"
    root.mkdir()
    fenced = checks.format_digest_line("docs/fenced.md", _VALUE)
    commented = checks.format_digest_line("docs/commented.md", _VALUE)

    hidden = _note("```text", fenced, "```", "<!--", commented, "-->")
    assert checks.check_handoff_digests(hidden, "x.md", root) == ()

    shown = checks.check_handoff_digests(_note(fenced, commented), "x.md", root)
    assert [result.state for result in shown] == ["unmeasured", "unmeasured"]
    assert "docs/fenced.md" in shown[0].message
    assert "docs/commented.md" in shown[1].message


@pytest.mark.parametrize(
    ("section", "last_line"),
    [
        ("Scope", "The one slice. Not the rest.\n"),
        ("Status", "in-progress. The second half is not done.\n"),
    ],
    ids=["under-scope", "under-status"],
)
def test_a_digest_line_outside_the_durable_anchors_is_not_read(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    section: str,
    last_line: str,
) -> None:
    """handoff-document-digests#D-01: the one Digest line sits under another section, so no
    document was compared; the control is the same line under `## Durable anchors`."""
    digest_line = checks.format_digest_line("docs/a.md", _sha(_A))
    elsewhere = _note().replace(last_line, last_line + digest_line + "\n")
    assert elsewhere.count(digest_line) == 1, section
    assert elsewhere.index(f"## {section}") < elsewhere.index(digest_line)

    root = _project(tmp_path / "elsewhere", elsewhere, {"docs/a.md": _A})
    code, lines = _check(capsys, root)

    assert code == 2, lines
    assert any("could not measure: no 'Digest:' line" in line for line in lines), lines
    assert "--- digests: 0 line(s):" in _summary(lines)
    _no_usage_error(lines)

    control = _project(tmp_path / "control", _note(digest_line), {"docs/a.md": _A})
    code, lines = _check(capsys, control)

    assert code == 0, lines
    assert "1 line(s): 1 unchanged, 0 changed, 0 could not measure" in _summary(lines)


# --- one text names one file, on every platform --------------------------------------------------

# Spellings that are no path to a document inside the project root, wherever they sit in the path,
# each with the words of its refusal. On Windows the first four lead out of the root or to another
# drive and the last to a stream of a file; elsewhere all five are plain text. The UNC host is
# loopback, so code that still followed the form would reach no other machine.
_LEAVING_FORMS = [
    ("docs/\\x.md", "empty segment"),
    ("docs/C:/x", "':'"),
    ("docs/D:/x", "':'"),
    ("docs/\\\\127.0.0.1\\s\\x", "empty segment"),
    ("docs/a.md:stream", "':'"),
]
_LEAVING_IDS = [
    "a-backslash-after-a-slash",
    "b-drive-c",
    "c-drive-d",
    "d-unc-after-a-slash",
    "e-stream-name",
]
_LEAVING = pytest.mark.parametrize(
    ("path", "problem"), _LEAVING_FORMS, ids=_LEAVING_IDS
)
_LEAVING_PATHS = pytest.mark.parametrize(
    "path", [path for path, _ in _LEAVING_FORMS], ids=_LEAVING_IDS
)


def _paths_to(secret: Path) -> list[str]:
    """Spellings, under `docs/`, of the absolute path of `secret`, a file outside the project:
    its path from the drive's root, which Windows reads as that file when a slash comes before
    it, and its path with the drive. Elsewhere they are text with a backslash or a doubled
    separator."""
    _drive, rooted = os.path.splitdrive(str(secret))
    return ["docs/" + rooted.replace("/", "\\"), "docs/" + str(secret)]


@_LEAVING
def test_a_later_segment_that_is_no_name_inside_the_root_is_refused(
    path: str, problem: str
) -> None:
    """handoff-document-digests#AC-08 (handoff-document-digests#NFR-02): a backslash form, a
    drive or a stream name after the first segment is judged like one at its start."""
    found = checks.digest_path_problem(path)

    assert found is not None, path
    assert problem in found, found


@pytest.mark.parametrize(
    ("path", "segments", "data"),
    [
        ("docs/a.md", ("docs", "a.md"), _A),
        ("docs\\a.md", ("docs", "a.md"), _A),
        ("docs\\sub/a.md", ("docs", "sub", "a.md"), _B),
        ("docs/sub\\a.md", ("docs", "sub", "a.md"), _B),
    ],
    ids=["slash", "backslash", "backslash-then-slash", "slash-then-backslash"],
)
def test_either_separator_names_the_same_document_on_every_platform(
    tmp_path: Path, path: str, segments: tuple[str, ...], data: bytes
) -> None:
    """handoff-document-digests#NFR-03: `/` and `\\` both separate segments whatever the
    platform, so a text reads the one file its slash-only spelling does."""
    root = _project(tmp_path, _note(), {"docs/a.md": _A, "docs/sub/a.md": _B})

    assert checks.digest_path_problem(path) is None
    assert checks.digest_path_segments(path) == segments
    assert checks.read_document_digest(root, path) == (_sha(data), "")


def test_the_reader_does_not_follow_a_path_out_of_the_project_root(
    tmp_path: Path,
) -> None:
    """handoff-document-digests#NFR-02: `read_document_digest` judges the path it is given
    itself, so a caller that did not (`../secret.md` is such a path on every platform) cannot
    make it open a file outside the root; the control is the same bytes read from inside it."""
    root = _project(tmp_path, _note(), {"docs/a.md": _A})
    secret = tmp_path / "secret.md"
    secret.write_bytes(_A)

    assert checks.read_document_digest(root, "docs/a.md") == (_sha(_A), "")
    for form in [*_paths_to(secret), "../secret.md"]:
        digest, why = checks.read_document_digest(root, form)

        assert digest is None, (form, why)


@pytest.mark.parametrize("which", [0, 1], ids=["from-the-drive-root", "with-its-drive"])
def test_check_digests_never_passes_over_a_file_outside_the_project_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], which: int
) -> None:
    """handoff-document-digests#NFR-02: the note records the real digest of a file outside the
    root under a path that names it from inside `docs/`; a pass would mean that file was read."""
    secret = tmp_path / "secret.md"
    secret.write_bytes(_A)
    note = _note(_bullet(_paths_to(secret)[which], "sha256:" + _sha(_A)))
    root = _project(tmp_path / "p", note, {})

    code, lines = _check(capsys, root)

    assert code == 2, lines
    assert "1 line(s): 0 unchanged, 0 changed, 1 could not measure" in _summary(lines)
    _no_usage_error(lines)


@_LEAVING
def test_check_digests_cannot_measure_a_line_whose_path_is_not_inside_the_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], path: str, problem: str
) -> None:
    """handoff-document-digests#AC-08: the line is refused for its path, in the words of the
    path rule, and not left to a read that finds no such file; `docs/x.md` exists, so a read
    that collapsed the separators would find a document."""
    note = _note(_bullet(path, "sha256:" + _VALUE))
    root = _project(tmp_path, note, {"docs/x.md": _A})

    code, lines = _check(capsys, root)

    assert code == 2, lines
    bad_line = _line_of(note, "Digest:")
    assert any(
        line.startswith(f"{_NOTE}:{bad_line}: could not measure")
        and "stay inside it" in line
        and problem in line
        for line in lines
    ), lines
    assert "1 line(s): 0 unchanged, 0 changed, 1 could not measure" in _summary(lines)
    _no_usage_error(lines)


@_LEAVING_PATHS
def test_print_digest_refuses_a_path_that_is_not_inside_the_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], path: str
) -> None:
    """handoff-document-digests#AC-02 (handoff-document-digests#NFR-02): a usage error that
    names the PATH and prints no line; `docs/x.md` exists, so a command that collapsed the
    separators would print one."""
    root = _project(tmp_path, _note(), {"docs/a.md": _A, "docs/x.md": _B})

    code, lines = _print_digest(capsys, root, path)

    assert code == 2, lines
    assert any(
        line.startswith("error:") and "--print-digest" in line and path in line
        for line in lines
    ), lines
    assert not any(line.startswith("- Digest:") for line in lines), lines


def test_a_backslash_separator_reads_like_a_slash_through_both_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#NFR-03: `docs\\a.md` is the document `docs/a.md` is, so the
    check finds it unchanged and `--print-digest` prints its line with `/`."""
    note = _note(_bullet("docs\\a.md", "sha256:" + _sha(_A)))
    root = _project(tmp_path, note, {"docs/a.md": _A})

    code, lines = _check(capsys, root)

    assert code == 0, lines
    assert "1 line(s): 1 unchanged, 0 changed, 0 could not measure" in _summary(lines)
    assert _print_digest(capsys, root, "docs\\a.md") == (
        0,
        [f"- Digest: `docs/a.md` `sha256:{_sha(_A)}`"],
    )


# --- what the new flags refuse, and what runs without them print --------------------------------


@pytest.mark.parametrize(
    ("argv", "refusal"),
    [
        (
            ["lint", "handoffs", "--check-digests"],
            "--check-digests needs the 'handoffs' target and a hand-off FILE",
        ),
        (
            ["lint", "all", "--check-digests"],
            "--check-digests needs the 'handoffs' target and a hand-off FILE",
        ),
        (
            ["lint", "learnings", "--check-digests"],
            "--check-digests needs the 'handoffs' target and a hand-off FILE",
        ),
        (
            ["lint", "handoffs", _NOTE, "--check-digests", "--list-commands"],
            "--check-digests cannot be combined with --list-commands",
        ),
        (
            ["lint", "handoffs", _NOTE, "--print-digest", "docs/a.md"],
            "--print-digest needs the 'handoffs' target and no FILE",
        ),
        (
            ["lint", "handoffs", "--print-digest", "docs/a.md", "--check-digests"],
            "--print-digest cannot be combined with --check-digests or --list-commands",
        ),
        (
            ["lint", "handoffs", "--print-digest", "docs/a.md", "--list-commands"],
            "--print-digest cannot be combined with --check-digests or --list-commands",
        ),
        (
            ["lint", "all", "--print-digest", "docs/a.md"],
            "--print-digest needs the 'handoffs' target and no FILE",
        ),
    ],
    ids=[
        "a-handoffs-no-file",
        "b-all",
        "c-learnings",
        "d-with-list-commands",
        "e-print-with-file",
        "f-print-with-check",
        "g-print-with-list-commands",
        "h-print-under-all",
    ],
)
def test_a_flag_combination_the_check_cannot_answer_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    refusal: str,
) -> None:
    """handoff-document-digests#TC-19 (handoff-document-digests#AC-12)."""
    root = _digest_project(tmp_path)

    code, lines = _run(capsys, *argv, "--project", str(root))

    assert code == 2, lines
    assert any(line.startswith("error:") and refusal in line for line in lines), lines
    assert not any(line.startswith(("- Digest:", "--- digests:")) for line in lines), (
        lines
    )


def test_runs_without_the_flags_print_what_they_printed_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-20 (handoff-document-digests#AC-13): N1 is N0 plus a
    malformed Digest line and one naming a missing document; each holds a backtick span, so
    N0's output is what N1's was before the change."""
    n0 = _project(tmp_path / "n0", _note(), {})
    n1 = _project(
        tmp_path / "n1",
        _note(
            _bullet("docs/a.md", "sha256:123"),
            checks.format_digest_line("docs/gone.md", _VALUE),
        ),
        {},
    )

    for argv in (["lint", "handoffs", _NOTE], ["lint", "handoffs"], ["lint", "all"]):
        before = _run(capsys, *argv, "--project", str(n0))
        after = _run(capsys, *argv, "--project", str(n1))

        assert after == before
        code, lines = after
        assert code == 0, lines
        assert lines[-1].startswith("LINT PASSED"), lines
        assert not any(
            "Digest" in line or "could not measure" in line for line in lines
        ), lines

    code, lines = _check(capsys, n1)  # control: the check does read N1's lines
    assert code == 2, lines
    _no_usage_error(lines)


def test_a_shortened_project_option_is_ambiguous_on_every_lint_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-55 (handoff-document-digests#AC-13 and
    handoff-document-digests#CH-07): with `--print-digest` beside `--project`, argparse
    refuses `--p` and `--pr` as ambiguous on every `lint` target, the one change to a run
    without the new flags that the operator accepted. The control: `--pro` still stands
    for `--project` and gives the same run."""
    root = _project(tmp_path, _note(), {})

    for target in ("handoffs", "all"):
        for short in ("--p", "--pr"):
            with pytest.raises(SystemExit) as stop:
                main(["lint", target, short, str(root)])
            assert stop.value.code == 2, (target, short)
            err = capsys.readouterr().err
            assert "ambiguous option" in err, (target, short, err)
            assert "--project" in err and "--print-digest" in err, (target, short, err)

        full = _run(capsys, "lint", target, "--project", str(root))
        assert full[0] == 0, full
        assert _run(capsys, "lint", target, "--pro", str(root)) == full, target


def test_the_check_starts_no_process_and_writes_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """handoff-document-digests#TC-35 (handoff-document-digests#NFR-01): the
    handoff-document-digests#TC-06 and handoff-document-digests#TC-07 runs answer the same
    with no program findable, and every file under the folder that holds both projects is what
    it was before the first run."""
    clean = _digest_project(tmp_path / "clean")
    moved = _digest_project(tmp_path / "moved")
    (moved / "docs" / "b.md").write_bytes(_B + b"!")
    # Taken before any run and over the folder that holds both projects, so a write made on
    # every run, anywhere under it, shows the first time. The files it must hold are named, so
    # an empty or partial snapshot cannot pass for an unchanged one.
    before = _snapshot(tmp_path)
    named = {
        f"{name}/project/{path}"
        for name in ("clean", "moved")
        for path in (_NOTE, "docs/a.md", "docs/b.md")
    }
    assert before, "the snapshot holds nothing"
    assert named <= set(before), (len(before), sorted(named - set(before)))

    expected = {root: _check(capsys, root) for root in (clean, moved)}
    assert [expected[clean][0], expected[moved][0]] == [0, 1]
    assert _snapshot(tmp_path) == before

    # PATH is an input the code reads, set, not code replaced: emptied, no git or other
    # program can be found, so a run that still answers the same started none.
    monkeypatch.setenv("PATH", "")
    for root in (clean, moved):
        assert _check(capsys, root) == expected[root]
        assert _snapshot(tmp_path) == before


# What starts a process: `subprocess` imported or used, `Popen`, and `os.system`, `os.popen`,
# `os.spawn*` and `os.exec*`.
_OS_PROCESS_STARTERS = ("system", "popen", "spawn", "exec")

_PLANTED_SOURCE = """
import subprocess
from subprocess import run
from os import system as shell


def starts_things(command: list[str]) -> None:
    subprocess.run(command)
    Popen(command)
    os.system("x")
    os.popen("x")
    os.spawnl(0, "x")
    os.execv("x", [])
"""
_PLANTED_NAMES = {
    "subprocess",
    "Popen",
    "os.system",
    "os.popen",
    "os.spawnl",
    "os.execv",
}

_INNOCENT_SOURCE = '''
import hashlib
import os


def digest_things(path: str, executable: str, system_name: str) -> str:
    """Starts no subprocess, calls no os.system and names no Popen."""
    spawned = os.path.join(path, executable) + system_name
    return hashlib.sha256(spawned.encode()).hexdigest() + os.getcwd()
'''

_DIGEST_FUNCTIONS = {
    "checks": {
        "document_digest",
        "format_digest_line",
        "digest_path_problem",
        "digest_path_segments",
        "read_document_digest",
        "_digest_bullet",
        "read_digest_lines",
        "check_handoff_digests",
    },
    "cli": {
        "_print_digest",
        "_digest_name_problem",
        "_digest_verdict",
        "_check_handoff_digests",
    },
}


def _process_names(tree: ast.AST) -> set[str]:
    """Every way `tree` names to start a process, spelled as the guard reports it."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(
                alias.name
                for alias in node.names
                if alias.name.split(".")[0] == "subprocess"
            )
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.split(".")[0] == "subprocess":
                found.add(module)
            elif module == "os":
                found.update(
                    f"os.{alias.name}"
                    for alias in node.names
                    if alias.name.startswith(_OS_PROCESS_STARTERS)
                )
        elif isinstance(node, ast.Name) and node.id in ("subprocess", "Popen"):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr == "Popen":
                found.add("Popen")
            elif (
                isinstance(node.value, ast.Name)
                and node.value.id == "os"
                and node.attr.startswith(_OS_PROCESS_STARTERS)
            ):
                found.add(f"os.{node.attr}")
    return found


def _digest_functions(module: ModuleType) -> dict[str, ast.FunctionDef]:
    """The functions in `module`'s source whose names hold `digest`, by name."""
    assert module.__file__ is not None
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    return {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and "digest" in node.name.lower()
    }


def test_the_digest_code_names_no_way_to_start_a_process() -> None:
    """handoff-document-digests#NFR-01: no function of the digest code in `checks.py` or
    `cli.py` names `subprocess`, `Popen`, `os.system`, `os.popen`, `os.spawn*` or `os.exec*`,
    the guard having first been shown to find each in a planted source and none in one that
    only looks as if it did."""
    assert _process_names(ast.parse(_PLANTED_SOURCE)) == _PLANTED_NAMES, (
        "the guard is blind to a planted call"
    )
    assert _process_names(ast.parse(_INNOCENT_SOURCE)) == set(), (
        "the guard flags source that starts nothing"
    )

    scanned = {"checks": _digest_functions(checks), "cli": _digest_functions(cli)}

    assert {name: set(found) for name, found in scanned.items()} == _DIGEST_FUNCTIONS
    for module, functions in scanned.items():
        for name, node in functions.items():
            assert _process_names(node) == set(), (module, name)


def test_the_output_is_ascii_when_a_document_name_is_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TC-36 (handoff-document-digests#NFR-02): a document named
    with a non-ASCII letter, recorded, then changed."""
    name = "docs/na\u00efve.md"
    note = _note(checks.format_digest_line(name, _sha(_A)))
    root = _project(tmp_path, note, {name: _A})
    (root / name).write_bytes(_A + b"!")

    code, lines = _check(capsys, root)

    assert code == 1, lines
    assert all(line.isascii() for line in lines), lines
    digest_line = _line_of(note, "Digest:")
    assert any(line.startswith(f"{_NOTE}:{digest_line}: ERROR") for line in lines), (
        lines
    )


def test_one_notes_life_from_clean_to_changed_to_missing_and_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-document-digests#TS-01: the check reads the disk on every run and keeps no state
    between runs."""
    root = _project(tmp_path, _note(), {"docs/a.md": _A, "docs/b.md": _B})
    printed: list[str] = []
    for path in ("docs/a.md", "docs/b.md"):
        code, lines = _print_digest(capsys, root, path)
        assert code == 0, lines
        printed += lines
    assert printed == [
        f"- Digest: `docs/a.md` `sha256:{_sha(_A)}`",
        f"- Digest: `docs/b.md` `sha256:{_sha(_B)}`",
    ]
    (root / _NOTE).write_text(_note(*printed), encoding="utf-8", newline="\n")

    assert _check(capsys, root)[0] == 0
    (root / "docs" / "b.md").write_bytes(_B + b"!")
    assert _check(capsys, root)[0] == 1
    (root / "docs" / "b.md").write_bytes(_B)
    assert _check(capsys, root)[0] == 0
    (root / "docs" / "a.md").unlink()
    assert _check(capsys, root)[0] == 2
    (root / "docs" / "a.md").write_bytes(_A)
    assert _print_digest(capsys, root, "docs/a.md") == (0, printed[:1])
    assert _check(capsys, root)[0] == 0


# --- the example lines the template and the stub ship -------------------------------------------


_SHIPPED = pytest.mark.parametrize(
    ("source", "example"),
    [(_TEMPLATE, "docs/example.md"), (_STUB, "docs/example-brief.md")],
    ids=["template", "stub"],
)


@_SHIPPED
def test_the_shipped_example_digest_line_is_one_the_check_reads(
    source: Path, example: str
) -> None:
    """handoff-document-digests#TC-23 (handoff-document-digests#AC-14) and
    handoff-document-digests#TC-27 (handoff-document-digests#AC-15): exactly one Digest
    line, well formed."""
    (line,) = checks.read_digest_lines(source.read_text(encoding="utf-8"))

    assert (line.path, line.problem, len(line.value)) == (example, "", 64)


@_SHIPPED
def test_a_note_that_keeps_the_example_digest_line_cannot_pass(
    tmp_path: Path, source: Path, example: str
) -> None:
    """handoff-document-digests#TC-39 (handoff-document-digests#AC-19, the template) and
    handoff-document-digests#TC-40 (handoff-document-digests#AC-19, the stub): a project
    with no `docs/`."""
    root = tmp_path / "project"
    root.mkdir()

    results = checks.check_handoff_digests(
        source.read_text(encoding="utf-8"), source.name, root
    )

    assert [result.state for result in results] == ["unmeasured"]
    assert example in results[0].message
    assert "no such file" in results[0].message


# --- with --resolve-anchors as well: the note's anchors and its digests in one run -------------
#
# The rollout plan (Interfaces) leaves the exit of a run that gives both flags to whichever of
# this change and agent-memory-approach-adoption#F-5 lands later, which is this one: anchors
# git could not check are could not measure, ranked with a digest line not measured, above a
# finding (handoff-document-digests#TC-17's order). A plain `lint handoffs` keeps F-5's order,
# a finding first.


def _both(capsys: pytest.CaptureFixture[str], root: Path) -> tuple[int, list[str]]:
    """The handoff-document-digests#TC-06 command with `--resolve-anchors` as well."""
    return _run(
        capsys,
        "lint",
        "handoffs",
        _NOTE,
        "--check-digests",
        "--resolve-anchors",
        "--project",
        str(root),
    )


def _outside_any_checkout(base: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """handoff-document-digests#TC-06's project where no git answers. `GIT_CEILING_DIRECTORIES`
    is an input git reads:
    it stops git looking above `base`, so the answer does not depend on where this machine
    keeps its temporary files. The premise is asserted, so a machine where git finds a
    checkout anyway fails here and not as a wrong verdict below."""
    root = _digest_project(base)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(base))
    probe = subprocess.run(
        ["git", "rev-parse", "--git-dir"], cwd=root, capture_output=True, check=False
    )
    assert probe.returncode != 0, "this folder must not be inside a git checkout"
    return root


def _in_a_checkout(base: Path) -> Path:
    """handoff-document-digests#TC-06's project committed to a git repository of its own, so
    git answers."""
    root = _digest_project(base)
    identity = ["-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid"]
    for args in (
        ["init", "-q"],
        ["add", "-A"],
        [*identity, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture"],
    ):
        done = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, check=False
        )
        assert done.returncode == 0, done.stderr
    return root


def test_both_flags_pass_when_git_answers_and_nothing_moved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control of the two below: the same project in a checkout, so git answers for the
    anchors, and nothing moved, so the run passes."""
    root = _in_a_checkout(tmp_path)

    code, lines = _both(capsys, root)

    assert code == 0, lines
    assert not any("NOT CHECKED" in line for line in lines), lines
    assert any(line.startswith("anchor refs seen:") for line in lines), lines
    assert "2 line(s): 2 unchanged, 0 changed, 0 could not measure" in _summary(lines)
    assert lines[-1] == "LINT PASSED (0 finding(s))"


def test_both_flags_cannot_measure_when_git_could_not_check_the_anchors(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every digest unchanged, but the anchors went unchecked: the run has no answer to give,
    so it exits 2 and never reads as a pass."""
    root = _outside_any_checkout(tmp_path, monkeypatch)

    code, lines = _both(capsys, root)

    assert code == 2, lines
    assert any(
        line.startswith("NOT CHECKED: anchor resolution did not run") for line in lines
    ), lines
    assert "2 line(s): 2 unchanged, 0 changed, 0 could not measure" in _summary(lines)
    _no_usage_error(lines)
    assert lines[-1] == (
        "LINT COULD NOT MEASURE (0 finding(s), anchor resolution did not run)"
    )


def test_both_flags_rank_unchecked_anchors_above_a_changed_document(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """handoff-document-digests#TC-17's order with the anchors: a changed document is a
    finding, and anchors git could not check still make the run could not measure."""
    root = _outside_any_checkout(tmp_path, monkeypatch)
    (root / "docs" / "b.md").write_bytes(_B + b"!")

    code, lines = _both(capsys, root)

    assert code == 2, lines
    assert any("ERROR" in line and "docs/b.md" in line for line in lines), lines
    _no_usage_error(lines)
    assert lines[-1] == (
        "LINT COULD NOT MEASURE (1 finding(s), anchor resolution did not run)"
    )
