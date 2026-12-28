"""The code index behind flow-mapping's checks, the validator's seam onto it, and the `contract:` hop.

The flow checks ask one index three questions: which files declare a dotted name, does it
resolve, is it callable. Each language is read by a parser behind that index, so a check never
learns a language. What the index could not read enters its `not_checked`: a language whose files
exist and that no parser reads, a parser that did not load, a file its parser rejected. A finding
whose answer came from that gap carries `needs_index`, and the validator prints it as NOT CHECKED
and exits 2, never as a pass and never as a missing symbol.

The cases, in the order of their conditions:

- a `contract:` hop resolves nothing in the six places a flow document may hold one, while the
  same cell holding another repository's symbol is read and reported (the orders and billing
  documents of `tests/fixtures/three-service/`);
- the Python parser locates a cited type and method at their file and line, `--report-symbols`
  prints them, and a planted missing method is reported missing at its citing line, with exit 1;
- a language with no parser (the JavaScript of `symbols/no-parser`) makes the cited symbol NOT
  CHECKED with exit 2, and a `--check` that reads no symbol keeps today's exit code;
- `verify_no_code_change.py` names a non-Python file NOT CHECKED and exits 2;
- a byte-order mark at the start of a Python file is no code: neither that script nor the index
  rejects the file;
- a warning of Python's parser or tokenizer about the project's code is neither shown nor a
  rejection, and a file the parser rejects is still reported;
- a toy parser handed to `validate()` is used by the unchanged checks, each of the interface's two
  exceptions enters `not_checked`, and a finding is flagged only where the index answered no;
- a rejected Python file is named NOT CHECKED, or in a note when no finding needed it;
- a repository whose source files are all Python prints what the unchanged validator printed:
  the goldens under `tests/fixtures/symbols/nfr01-golden/` were captured before any flow-mapping
  script changed;
- the register validator's line-cite pattern, the code index's copy of the service indexer's
  Language sources, and the Python fixture's same-name decoy;
- C#, Go and TypeScript, read by the helper `ts_symbols.py` through uv: billing's C# symbols
  resolve; per language a cited type and method are located and reported, the helper's dotted
  spellings resolve and its skipped files do not, a planted missing method is missing, a rejected
  file is NOT CHECKED, and a same-name decoy's file gets the file check's finding; a mixed
  repository reads each language with its own parser;
- the helper's guards, which every script that builds an index passes through: no lock, no uv, a
  first run offline, a pin or digest the lock does not match, any outcome but exit 0 with its
  JSON, and a run past its time limit each make the language NOT CHECKED with exit 2;
- the lock pins the inline metadata's versions with a digest for every file, the helper prints
  names, kinds, paths and lines only, and the new modules import only what they may.

Every check is fired at a planted positive: a document copy, a toy parser, a rejected file, an
unparsed language's file, a fake `uv`, a lock or pin changed in an installed copy, or a copy of
a table with one row dropped. Scripts run from an installed copy in `tmp_path`, the way
`tests/test_flow_mapping.py` installs the skill, as a subprocess or loaded in-process by path with
bytecode writing off. The C#, Go and TypeScript cases run the real helper and never skip: a helper
that cannot load fails the case with its message, and its first call on a cold uv cache is made
once per module run by `helper_ready`, never inside a case's own time limit. The module runs
its uv calls in a temporary uv cache (`uv_cache`), removed when it ends and never the
contributor's; the three cases that set `UV_CACHE_DIR` themselves keep a cache of their own
under `tmp_path`.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

import pytest
from test_flow_mapping import hashes, line_of, run
from test_spec_check import THREE_SERVICE, imported_names, non_standard_imports

from lemmi_ai_kit import service_index
from lemmi_ai_kit.manifest import load_manifest, skill_dir

REPO_ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = REPO_ROOT / "tests" / "fixtures" / "symbols"
GOLDEN = SYMBOLS / "nfr01-golden"

VALIDATOR = "scripts/validate_flow_map.py"
POST_ENTRY = "docs/flows/post-entry.md"
CHECKOUT = "docs/flows/checkout.md"
ORDER_PLACED = "docs/flows/order-placed.md"
INVOICE_ON_ORDER = "docs/flows/invoice-on-order.md"
HOP = "contract: C1 v2 -> billing"
REJECTED = "src/ledger/rejected.py"
# A Python file `ast` cannot parse: the parenthesis of `run` never closes.
REJECTED_SOURCE = "class Rejected:\n    def run(self:\n"
NOT_CHECKED = "NOT CHECKED"
# The scripts the validator imports by name, and the name the register validator gives it.
SIBLINGS = ("code_index", "flow_support", "vfm")


# --- the uv cache, the installed copy and its scripts ----------------------------------------


@pytest.fixture(scope="module", autouse=True)
def uv_cache() -> Iterator[Path]:
    """A uv cache of this module's own, made before any case and removed after the last.

    Every case installs a copy of the skill in its own `tmp_path`, and uv keys the environment
    of a script with inline metadata (the helper `ts_symbols.py`) by the script's path, so each
    copy that reaches the real uv made an environment of its own in the contributor's uv cache,
    and nothing deleted it. So `UV_CACHE_DIR` points at a temporary folder for the whole module
    run, and the cases that call the real uv fetch the helper's pinned grammars once per module
    run into it, not into the contributor's cache.

    Two things fix its order. It is module-scoped because the `monkeypatch` fixture is
    function-scoped and cannot be used here, and because `helper_ready` runs the real helper:
    pytest builds a higher-scoped fixture first, so a session-scoped `helper_ready` would have
    run in the real cache before this one existed. `helper_ready` is module-scoped too and asks
    for this fixture by name, so the cache is set before it runs whatever the autouse order. The
    cache is in `tempfile`'s folder, not under pytest's base temp folder, which pytest keeps for
    its last three runs. The variable is put back when the module ends, so no other test module
    sees it, and a case that sets `UV_CACHE_DIR` itself (`monkeypatch.setenv`) is put back to
    this folder, not to the contributor's.
    """
    with (
        tempfile.TemporaryDirectory(prefix="uv-cache-") as folder,
        pytest.MonkeyPatch.context() as patch,
    ):
        patch.setenv("UV_CACHE_DIR", folder)
        yield Path(folder)


@pytest.fixture
def installation(tmp_path: Path) -> tuple[Path, Path]:
    """The skill installed as `tests/test_flow_mapping.py` installs it, which is how the goldens
    were captured: the skill and probe_checker copied into `tmp_path`, the probe project beside."""
    entry = next(s for s in load_manifest().skills if s.name == "flow-mapping")
    source = skill_dir(entry)
    installed = tmp_path / "plugin cache/operations/skills/flow-mapping"
    shutil.copytree(source, installed)
    checker = (
        source.parents[2] / "core/skills/post-task-review/scripts/probe_checker.py"
    )
    destination = (
        installed.parents[2] / "core/skills/post-task-review/scripts/probe_checker.py"
    )
    destination.parent.mkdir(parents=True)
    shutil.copy2(checker, destination)
    project = tmp_path / "separate consumer"
    shutil.copytree(installed / "assets/probe-project", project)
    return installed, project


def _load(path: Path, name: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A dataclass resolves its module through sys.modules; the entry is put back when the test ends.
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


def _fresh_siblings(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Import the scripts beside `folder`'s validator from that copy, with no bytecode written.

    Each sibling's entry in sys.modules is recorded and removed, so the load imports the installed
    copy's file, and the entry is put back as it was when the test ends.
    """
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.setattr(sys, "path", [str(folder), *sys.path])
    for name in SIBLINGS:
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
        monkeypatch.delitem(sys.modules, name)


@dataclass(frozen=True)
class Scripts:
    """The installed copy's validator, loaded in-process, and the code index it imported."""

    validator: Any

    @property
    def code_index(self) -> Any:
        # The one copy the validator imported: a parser a test passes must raise its exception
        # classes and build its Declaration, never a second copy's.
        return sys.modules["code_index"]


def load_scripts(installed: Path, monkeypatch: pytest.MonkeyPatch) -> Scripts:
    folder = installed / "scripts"
    _fresh_siblings(folder, monkeypatch)
    validator = _load(
        folder / "validate_flow_map.py", "validate_flow_map_under_test", monkeypatch
    )
    return Scripts(validator)


def load_code_index(installed: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    folder = installed / "scripts"
    _fresh_siblings(folder, monkeypatch)
    return _load(folder / "code_index.py", "code_index_under_test", monkeypatch)


def validator_run(
    installed: Path, repo: Path, document: str, *args: str
) -> subprocess.CompletedProcess[str]:
    """The validator on `document`, as the goldens ran it: from the project, code root `src`.
    Its output is read as UTF-8, which the validator writes whatever the system's locale: read
    as cp1252 on Windows, a middle dot came out as two characters, in the output and in goldens
    captured that way alike, and the comparison passed there and failed on Linux."""
    return run(
        installed / VALIDATOR,
        repo,
        document,
        "--project-root",
        str(repo),
        "--code-root",
        "src",
        *args,
        encoding="utf-8",
    )


def symbols_copy(tmp_path: Path, name: str) -> Path:
    repo = tmp_path / name
    shutil.copytree(SYMBOLS / name, repo)
    return repo


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def edit_line(document: Path, prefix: str, old: str, new: str) -> int:
    """Replace `old` with `new` on the first line starting with `prefix`; its 1-based line."""
    number = line_of(document, prefix)
    lines = document.read_text(encoding="utf-8").splitlines()
    assert old in lines[number - 1], f"{prefix!r} line holds no {old!r}"
    lines[number - 1] = lines[number - 1].replace(old, new)
    document.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return number


def at_line(findings: Sequence[Any], line: int) -> list[tuple[str, str, bool]]:
    return [
        (finding.check, finding.message, getattr(finding, "needs_index", False))
        for finding in findings
        if finding.line == line
    ]


def the_finding(findings: Sequence[Any], line: int, check: str, message: str) -> Any:
    """The one finding with this check and message on `line`, or a failure listing the line's."""
    matching = [
        finding
        for finding in findings
        if (finding.line, finding.check, finding.message) == (line, check, message)
    ]
    assert len(matching) == 1, (check, message, at_line(findings, line))
    return matching[0]


# --- C-501: the `contract:` hop --------------------------------------------------------------


def _place(test: Callable[[list[str]], bool]) -> Callable[[str], bool]:
    def holds(line: str) -> bool:
        row = cells(line)
        return line.startswith("|") and test(row)

    return holds


# The four places orders' document holds the hop, and the two of billing's, by the row's cells.
PLACES: dict[str, tuple[str, Callable[[str], bool]]] = {
    "path": ("orders", _place(lambda c: c[0] == "OP-01" and c[3].endswith(f"`{HOP}`"))),
    "callee": (
        "orders",
        _place(
            lambda c: len(c) == 4 and c[1] == f"`{HOP}`" and c[2].startswith("`src/")
        ),
    ),
    "expansion": ("orders", _place(lambda c: c[0].isdigit() and c[1] == f"`{HOP}`")),
    "legend": (
        "orders",
        _place(lambda c: len(c) == 4 and c[1] == f"`{HOP}`" and c[2] == "—"),
    ),
    "caller": ("billing", _place(lambda c: len(c) == 4 and c[0] == f"`{HOP}`")),
    "called-by": ("billing", _place(lambda c: len(c) == 5 and c[3] == f"`{HOP}`")),
}
OTHER_SYMBOL = {
    "orders": "Billing.InvoiceService.IssueInvoice",
    "billing": "Orders.OrderPublisher.publish_order_placed",
}
DOCUMENT_OF = {"orders": ORDER_PLACED, "billing": INVOICE_ON_ORDER}


def hop_lines(document: Path, place: str) -> list[int]:
    holds = PLACES[place][1]
    return [
        number
        for number, line in enumerate(
            document.read_text(encoding="utf-8").splitlines(), start=1
        )
        if holds(line)
    ]


def repository_copy(tmp_path: Path, name: str) -> Path:
    """One repository of the three-service fixture, copied alone: the other is absent."""
    repo = tmp_path / name
    shutil.copytree(THREE_SERVICE / name, repo)
    return repo


def validate_repository(scripts: Scripts, repo: Path, document: str) -> list[Any]:
    scripts.validator.configure(repo, repo / "src")
    return list(scripts.validator.validate(repo / document, repo / "src"))


def test_a_hop_in_orders_four_producer_places_resolves_nothing(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-501: orders' document holds the hop as its path's last step, a
    call-graph callee, an expansion step and a legend row, and validates with no finding, with
    billing absent from the copy."""
    installed, _project = installation
    orders = repository_copy(tmp_path, "orders")
    assert not (tmp_path / "billing").exists()
    counts = {
        place: len(hop_lines(orders / ORDER_PLACED, place))
        for place, (repo, _holds) in PLACES.items()
        if repo == "orders"
    }
    assert len(counts) == 4 and all(counts.values()), counts
    scripts = load_scripts(installed, monkeypatch)
    assert validate_repository(scripts, orders, ORDER_PLACED) == []


def test_a_hop_in_billing_caller_and_called_by_cells_resolves_nothing(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-502: no finding about the hop on either of billing's hop rows.

    The rows also cite billing's C# symbols, whose findings depend on the C# parser: none when it
    reads them, flagged ones (the index answered no while C# was unread) when it does not. So
    every finding on a hop row must be flagged, and none may name the hop.
    """
    installed, _project = installation
    billing = repository_copy(tmp_path, "billing")
    rows = {
        place: hop_lines(billing / INVOICE_ON_ORDER, place)
        for place in ("caller", "called-by")
    }
    assert all(len(found) == 1 for found in rows.values()), rows
    scripts = load_scripts(installed, monkeypatch)
    findings = validate_repository(scripts, billing, INVOICE_ON_ORDER)
    for place, (line,) in rows.items():
        on_row = at_line(findings, line)
        assert not [f for f in on_row if "contract:" in f[1]], (place, on_row)
        assert all(flagged for _check, _message, flagged in on_row), (place, on_row)


# Today's message for each place, on the row, when the hop is replaced by the other repository's
# symbol; the seventh row keeps the hop and gives its legend row a file.
REPLACED_HOP = {
    "path": ("symbols", "OP-01 path symbol '{}' does not resolve"),
    "callee": ("symbols", "call-graph callee '{}' does not resolve"),
    "expansion": ("symbols", "expansion OP-01 symbol '{}' does not resolve"),
    "legend": ("symbols", "legend symbol '{}' does not resolve"),
    "caller": ("symbols", "call-graph caller '{}' does not resolve"),
    "called-by": ("index", "called-by symbol '{}' does not resolve"),
}


@pytest.mark.parametrize("place", [*REPLACED_HOP, "legend-with-a-file"])
def test_each_hop_place_is_read_when_it_holds_a_symbol(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    place: str,
) -> None:
    """multi-service-specs#TC-503: the place is read, so an empty finding list comes from the
    hop's form; a `contract:` legend row with a file gets the finding an `external:` one does."""
    installed, _project = installation
    hop_place = "legend" if place == "legend-with-a-file" else place
    name = PLACES[hop_place][0]
    repo = repository_copy(tmp_path, name)
    document = repo / DOCUMENT_OF[name]
    (line,) = hop_lines(document, hop_place)
    text = document.read_text(encoding="utf-8").splitlines()
    if place == "legend-with-a-file":
        row = cells(text[line - 1])
        text[line - 1] = text[line - 1].replace(
            f"| {row[2]} |", "| `src/orders/publisher.py` |"
        )
        check, message = "legends", "external legend symbols use '—' for file"
    else:
        symbol = OTHER_SYMBOL[name]
        text[line - 1] = text[line - 1].replace(HOP, symbol)
        check, template = REPLACED_HOP[place]
        message = template.format(symbol)
    document.write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    scripts = load_scripts(installed, monkeypatch)
    findings = validate_repository(scripts, repo, DOCUMENT_OF[name])
    the_finding(findings, line, check, message)


def test_a_dotted_hop_label_is_a_diagram_code_symbol(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-504: the label `C1.v2` yields a code token that the `C1 v2` of
    TC-501 does not, so the diagram and its legend each report it."""
    installed, _project = installation
    orders = repository_copy(tmp_path, "orders")
    document = orders / ORDER_PLACED
    edit_line(document, "    orders->>billing:", "C1 v2", "C1.v2")
    scripts = load_scripts(installed, monkeypatch)
    findings = validate_repository(scripts, orders, ORDER_PLACED)
    block = line_of(document, "```mermaid")
    the_finding(
        findings,
        block,
        "diagram",
        "diagram code symbol 'C1.v2' is absent from scenarios and symbol index",
    )
    the_finding(
        findings, block, "legends", "diagram symbol 'C1.v2' is missing from its legend"
    )


# --- C-505, C-506, C-508: Python found, reported, missing ------------------------------------


def test_python_locates_a_cited_type_and_method_at_their_file_and_line(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-512"""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    scripts = load_scripts(installed, monkeypatch)
    index = scripts.code_index.CodeIndex.build(repo / "src", display_root=repo)
    assert index.not_checked == []
    assert index.files_read["python"] >= 1, index.files_read
    assert index.locate("entries.LedgerEntry") == [
        ("src/ledger/entries.py", 1, "class")
    ]
    assert index.locate("entries.LedgerEntry.post") == [
        ("src/ledger/entries.py", 2, "method")
    ]
    scripts.validator.configure(repo, repo / "src")
    assert (
        scripts.validator.validate(repo / POST_ENTRY, repo / "src", index=index) == []
    )


def test_report_symbols_prints_each_cited_python_symbol_with_its_kind_and_location(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#TC-516 (the Python row)"""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    done = validator_run(installed, repo, POST_ENTRY, "--report-symbols")
    assert (done.returncode, done.stdout.splitlines()) == (
        0,
        [
            "entries.LedgerEntry: class at src/ledger/entries.py:1",
            "entries.LedgerEntry.post: method at src/ledger/entries.py:2",
        ],
    ), done.stderr


def test_a_clean_python_run_without_the_flag_prints_nothing(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#TC-517 (the Python row): the run of TC-516 without `--report-symbols`."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    done = validator_run(installed, repo, POST_ENTRY)
    assert (done.returncode, done.stdout) == (0, ""), done.stderr


def test_a_cited_python_method_no_file_declares_is_missing_at_its_line(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-521"""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    scripts = load_scripts(installed, monkeypatch)
    index = scripts.code_index.CodeIndex.build(repo / "src", display_root=repo)
    assert index.not_checked == []
    line = edit_line(
        repo / POST_ENTRY,
        "| LE-01 |",
        "`entries.LedgerEntry.post` |",
        "`entries.LedgerEntry.post` → `entries.LedgerEntry.reverse` |",
    )
    done = validator_run(installed, repo, POST_ENTRY)
    expected = (
        f"[symbols] {POST_ENTRY}:{line}: LE-01 path symbol "
        "'entries.LedgerEntry.reverse' does not resolve"
    )
    assert expected in done.stdout.splitlines(), done.stdout
    assert NOT_CHECKED not in done.stdout
    assert done.returncode == 1


# --- C-509: a language with no parser --------------------------------------------------------


def no_parser_copy(tmp_path: Path) -> Path:
    repo = symbols_copy(tmp_path, "no-parser")
    package = json.loads((repo / "package.json").read_text(encoding="utf-8"))
    declared = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    assert "typescript" not in declared and not (repo / "tsconfig.json").exists()
    assert (repo / "src/cart.js").is_file()
    return repo


def checkout_not_checked(repo: Path) -> str:
    line = line_of(repo / CHECKOUT, "| CK-01 |")
    return (
        f"[symbols] {CHECKOUT}:{line}: NOT CHECKED cart.Cart.checkout "
        "(JavaScript: no parser)"
    )


@pytest.mark.parametrize(
    "args", [(), ("--check", "symbols")], ids=["every-check", "check-symbols"]
)
def test_a_symbol_of_a_language_with_no_parser_is_not_checked_with_exit_2(
    installation: tuple[Path, Path], tmp_path: Path, args: tuple[str, ...]
) -> None:
    """multi-service-specs#TC-525 multi-service-specs#TC-526"""
    installed, _project = installation
    repo = no_parser_copy(tmp_path)
    done = validator_run(installed, repo, CHECKOUT, *args)
    assert done.returncode == 2, done.stdout + done.stderr
    assert checkout_not_checked(repo) in done.stdout.splitlines(), done.stdout
    assert "does not resolve" not in done.stdout


def test_a_check_that_reads_no_symbol_keeps_exit_0_beside_an_unread_language(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#TC-527: the document has a flagged finding (its positive), and
    `--check sections` neither shows it nor exits 2."""
    installed, _project = installation
    repo = no_parser_copy(tmp_path)
    every_check = validator_run(installed, repo, CHECKOUT)
    assert checkout_not_checked(repo) in every_check.stdout.splitlines()
    done = validator_run(installed, repo, CHECKOUT, "--check", "sections")
    assert (done.returncode, done.stdout) == (0, ""), done.stderr


def test_a_check_that_reads_no_symbol_keeps_exit_1_for_its_own_finding(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#TC-528"""
    installed, _project = installation
    repo = no_parser_copy(tmp_path)
    document = repo / CHECKOUT
    text = document.read_text(encoding="utf-8")
    start = text.index("## Invariants")
    section = text[start : text.index("## Call graph")]
    document.write_text(text.replace(section, section + section), encoding="utf-8")
    done = validator_run(installed, repo, CHECKOUT, "--check", "sections")
    assert done.stdout.splitlines() == [
        f"[sections] {CHECKOUT}:1: required section '## Invariants' occurs 2 times; "
        "expected exactly once"
    ]
    assert done.returncode == 1


# --- C-513: verify_no_code_change.py stays Python-only ---------------------------------------

GIT = (
    "git",
    "-c",
    "user.name=test",
    "-c",
    "user.email=test@example.invalid",
    "-c",
    "commit.gpgsign=false",
)
REFUND_SERVICE = "src/Refunds/RefundService.cs"


def committed_repository(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8", newline="\n")
    for args in (("init", "-q"), ("add", "--", "."), ("commit", "-q", "-m", "seed")):
        subprocess.run([*GIT, *args], cwd=repo, check=True, capture_output=True)
    return repo


@pytest.mark.parametrize(
    "files", [(REFUND_SERVICE,), ("mod.py", REFUND_SERVICE)], ids=["cs", "py-and-cs"]
)
def test_verify_no_code_change_names_a_non_python_file_not_checked(
    installation: tuple[Path, Path], tmp_path: Path, files: tuple[str, ...]
) -> None:
    """multi-service-specs#TC-541 multi-service-specs#TC-542"""
    installed, _project = installation
    repo = committed_repository(
        tmp_path,
        {
            REFUND_SERVICE: "namespace Refunds;\n\npublic class RefundService\n{\n"
            "    public void IssueRefund() { }\n}\n",
            "mod.py": "def answer():\n    return 42\n",
        },
    )
    done = run(installed / "scripts/verify_no_code_change.py", repo, "HEAD", *files)
    lines = done.stdout.splitlines()
    assert f"NOT CHECKED {REFUND_SERVICE}: not Python" in lines, done.stdout
    assert not [line for line in lines if line.startswith("PARSE-ERROR")]
    if "mod.py" in files:
        assert "identical=1" in done.stdout and "CODE-CHANGED" not in done.stdout
    assert done.returncode == 2, done.stdout + done.stderr


# As some Windows editors save it: with a byte-order mark before the first character.
MARKED_LEDGER = (
    "\ufeff# one entry a call\nclass Ledger:\n    def post(self):\n        return 1\n"
)


def test_a_byte_order_mark_is_no_code_to_the_change_check_and_to_the_index(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A marked file with only its comment edited is unchanged, whether the mark stays or goes;
    a real change in it is still found, and the index reads its symbols."""
    installed, _project = installation
    repo = committed_repository(tmp_path, {"src/ledger.py": MARKED_LEDGER})

    def check(edited: str) -> subprocess.CompletedProcess[str]:
        (repo / "src/ledger.py").write_text(edited, encoding="utf-8", newline="\n")
        script = installed / "scripts/verify_no_code_change.py"
        return run(script, repo, "HEAD", "src/ledger.py")

    commented = MARKED_LEDGER.replace("one entry", "two entries")
    for edited in (commented, commented.removeprefix("\ufeff")):
        done = check(edited)
        assert done.returncode == 0, done.stdout + done.stderr
    done = check(MARKED_LEDGER.replace("return 1", "return 2"))
    assert done.returncode == 1 and "CODE-CHANGED   src/ledger.py" in done.stdout

    code_index = load_code_index(installed, monkeypatch)
    index = code_index.CodeIndex.build(repo / "src", display_root=repo)
    assert index.not_checked == []
    assert index.locate("ledger.Ledger.post") == [("src/ledger.py", 3, "method")]


# Valid Python with two invalid escapes, a SyntaxWarning that prints by default from Python 3.12 on
# and a DeprecationWarning before: the parser warns about both, and from 3.12 on the tokenizer warns
# too, about the one before a brace of an f-string.
WARNED = "src/ledger/warned.py"
WARNED_SOURCE = 'DIGITS = "\\d+"\n\n\nclass Warned:\n    def run(self):\n        return f"\\{DIGITS}"\n'


@pytest.mark.parametrize("filters", ["always", "error"])
def test_pythons_warnings_on_the_projects_code_are_neither_shown_nor_a_rejection(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    filters: str,
) -> None:
    """Such a warning reads `<unknown>:1:`, quotes the code and names no file. With every warning
    shown, or every one an error, the file is read as any other: both scripts print nothing of it,
    and a file the parser rejects is still reported by its path."""
    installed, _project = installation
    with pytest.warns(Warning, match="invalid escape sequence"):
        ast.parse(WARNED_SOURCE)
    shutil.copytree(SYMBOLS / "python", tmp_path / "repo")
    repo = committed_repository(tmp_path, {WARNED: WARNED_SOURCE})
    monkeypatch.setenv("PYTHONWARNINGS", filters)

    def check() -> subprocess.CompletedProcess[str]:
        script = installed / "scripts/verify_no_code_change.py"
        return run(script, repo, "HEAD", WARNED)

    same = check()
    assert (same.returncode, same.stderr) == (0, ""), same.stdout + same.stderr
    read = validator_run(installed, repo, POST_ENTRY)
    assert (read.returncode, read.stdout, read.stderr) == (0, "", "")

    broken = WARNED_SOURCE.replace("run(self)", "run(self")
    (repo / WARNED).write_text(broken, encoding="utf-8", newline="\n")
    rejected = check()
    assert (rejected.returncode, rejected.stderr) == (1, ""), rejected.stdout
    assert f"PARSE-ERROR    {WARNED}: " in rejected.stdout
    unread = validator_run(installed, repo, POST_ENTRY)
    assert (unread.returncode, unread.stderr) == (0, ""), unread.stdout
    assert unread.stdout.startswith(f"note: not checked {WARNED}:"), unread.stdout


# --- C-514, C-515, C-518: a toy parser through the unchanged checks --------------------------

TOY_SOURCE = "# a toy source file\nclass Widget\n  def spin\n"
SPIN = "widget.Widget.spin"
WIDGET_USER = "external: a widget user"
WIDGET_DOCUMENT = """# Flow — Spin a widget (WG)

## Provenance

- **Flow / session:** WG · spinning one widget
- **Mapped at:** fixture state, 2026-12-01
- **Owned files (comment pass):** `src/widget.toy`
- **Authority:** authoritative for spinning a widget

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| WG-01 | main | a caller spins the widget | `widget.Widget.spin` | PASS | `code: the widget declares its spin` |

### WG-01 — a caller spins the widget

| # | symbol | does | on failure |
|---|---|---|---|
| 1 | `{expansion}` | spins the widget | the widget stays still |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | WG-01 | _none_ | `code: the widget holds one spin` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `{index}` | `src/widget.toy` | WG-01 | `{called_by}` | INV-01 |
{extra_rows}
## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `{invariant}` | a spin should finish before the next one starts | two spins overlap |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `{caller}` | `{callee}` | `src/widget.toy` | WG-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/widget.toy` | WG-01 | read in full; declares the widget and its spin |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0

## Diagrams

```mermaid
sequenceDiagram
    participant ledger
    participant widget
    ledger->>widget: {word}
```

### Legend — spin

| participant / node | symbol | file | scenarios |
|---|---|---|---|
| widget | `{legend}` | `src/widget.toy` | WG-01 |
"""
WIDGET_CELLS = {
    "expansion": SPIN,
    "index": SPIN,
    "called_by": WIDGET_USER,
    "invariant": SPIN,
    "caller": WIDGET_USER,
    "callee": SPIN,
    "legend": SPIN,
    "word": "spin",
    "extra_rows": "",
}
WIDGET = "docs/flows/widget.md"


def toy_repository(tmp_path: Path, **cells_: str) -> Path:
    """The toy repository: `src/widget.toy` declares `Widget.spin` on line 3, the Python fixture's
    `src/ledger/entries.py` sits beside it, and `docs/flows/widget.md` cites `widget.Widget.spin`
    in every place a check looks a symbol up. A keyword replaces one cell."""
    repo = tmp_path / "toy"
    (repo / "src/ledger").mkdir(parents=True)
    (repo / "src/widget.toy").write_text(TOY_SOURCE, encoding="utf-8", newline="\n")
    shutil.copy2(
        SYMBOLS / "python/src/ledger/entries.py", repo / "src/ledger/entries.py"
    )
    document = repo / WIDGET
    document.parent.mkdir(parents=True)
    document.write_text(
        WIDGET_DOCUMENT.format(**{**WIDGET_CELLS, **cells_}),
        encoding="utf-8",
        newline="\n",
    )
    return repo


def toy_parser(
    code_index: Any, *, unavailable: str | None = None, rejects: str | None = None
) -> Any:
    """A parser for `.toy` files of `class` and `def` lines, handed to the index as a further
    language's parser would be. `unavailable` makes `load()` fail with that reason; `rejects` names
    the file whose `declarations()` raises `Unparseable`."""

    class Toy:
        language = "toy"
        suffixes = (".toy",)

        def load(self) -> None:
            if unavailable is not None:
                raise code_index.ParserUnavailable(unavailable)

        def declarations(self, text: str, file: Path) -> list[Any]:
            if rejects is not None and file.name == rejects:
                raise code_index.Unparseable(file)
            module, owner = file.stem, ""
            found: list[Any] = []
            for number, line in enumerate(text.splitlines(), start=1):
                words = line.split()
                if words[:1] == ["class"]:
                    owner = words[1]
                    names = (owner, f"{module}.{owner}")
                    kind = "class"
                elif words[:1] == ["def"] and owner:
                    names = (f"{owner}.{words[1]}", f"{module}.{owner}.{words[1]}")
                    kind = "method"
                else:
                    continue
                found.append(
                    code_index.Declaration(
                        names=names, kind=kind, callable=True, file=file, line=number
                    )
                )
            return found

    return Toy()


@dataclass(frozen=True)
class ToyRun:
    index: Any
    findings: list[Any]
    document: Path


def toy_run(
    installed: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    toy: Callable[[Any], Any] | None = None,
) -> ToyRun:
    """`validate()` of the toy document given an index built with the default parsers, plus the
    toy parser `toy` makes from the code index when one is given."""
    scripts = load_scripts(installed, monkeypatch)
    code_index = scripts.code_index
    parsers = tuple(code_index.PARSERS) + ((toy(code_index),) if toy else ())
    index = code_index.CodeIndex.build(repo / "src", parsers=parsers, display_root=repo)
    scripts.validator.configure(repo, repo / "src")
    findings = scripts.validator.validate(repo / WIDGET, repo / "src", index=index)
    return ToyRun(index, list(findings), repo / WIDGET)


def unavailable_toy(code_index: Any) -> Any:
    return toy_parser(code_index, unavailable="toy unavailable")


def rejecting_toy(code_index: Any) -> Any:
    return toy_parser(code_index, rejects="widget.toy")


def loading_toy(code_index: Any) -> Any:
    return toy_parser(code_index)


def path_finding(run_: ToyRun) -> Any:
    line = line_of(run_.document, "| WG-01 |")
    return the_finding(
        run_.findings, line, "symbols", f"WG-01 path symbol '{SPIN}' does not resolve"
    )


def test_an_unread_suffix_leaves_the_toy_symbol_missing_and_unflagged(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-543: `.toy` is in no list, so nothing is unread and the symbol is
    missing, as it is today."""
    installed, _project = installation
    run_ = toy_run(installed, toy_repository(tmp_path), monkeypatch)
    assert run_.index.not_checked == []
    assert path_finding(run_).needs_index is False


def test_a_parser_added_to_the_tuple_is_used_by_the_unchanged_checks(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-544"""
    installed, _project = installation
    run_ = toy_run(installed, toy_repository(tmp_path), monkeypatch, loading_toy)
    assert run_.findings == []
    assert run_.index.locate(SPIN) == [("src/widget.toy", 3, "method")]
    assert run_.index.files_read["toy"] == 1, run_.index.files_read


def test_a_parser_that_does_not_load_is_not_checked_with_its_reason(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-545"""
    installed, _project = installation
    run_ = toy_run(installed, toy_repository(tmp_path), monkeypatch, unavailable_toy)
    assert [(e.subject, e.reason) for e in run_.index.not_checked] == [
        ("toy", "toy unavailable")
    ]
    assert path_finding(run_).needs_index is True


def test_a_file_the_parser_rejects_is_not_checked_by_its_path(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-546"""
    installed, _project = installation
    run_ = toy_run(installed, toy_repository(tmp_path), monkeypatch, rejecting_toy)
    assert [e.subject for e in run_.index.not_checked] == ["src/widget.toy"]
    assert path_finding(run_).needs_index is True


# The seven sites that test a symbol's form and its resolution in one condition: the table header
# above the row, the row's cell, and the check and message of the finding on that row.
TWO_CAUSE_SITES = {
    "expansion": (
        "| # | symbol | does |",
        "symbols",
        "expansion WG-01 symbol '{}' does not resolve",
    ),
    "invariant": (
        "| # | symbol | constraint |",
        "symbols",
        "invariant INV-01 symbol '{}' does not resolve",
    ),
    "caller": (
        "| caller | callee |",
        "symbols",
        "call-graph caller '{}' does not resolve",
    ),
    "callee": (
        "| caller | callee |",
        "symbols",
        "call-graph callee '{}' does not resolve",
    ),
    "index": ("| symbol | file |", "symbols", "indexed symbol '{}' does not resolve"),
    "called_by": (
        "| symbol | file |",
        "index",
        "called-by symbol '{}' does not resolve",
    ),
    "legend": (
        "| participant / node |",
        "symbols",
        "legend symbol '{}' does not resolve",
    ),
}


@pytest.mark.parametrize(
    ("cause", "token", "flagged"),
    [("form", "Widget", False), ("resolution", SPIN, True)],
    ids=["symbol-form", "unread-language"],
)
@pytest.mark.parametrize("site", list(TWO_CAUSE_SITES))
def test_a_two_cause_site_flags_only_the_index_answer(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    site: str,
    cause: str,
    token: str,
    flagged: bool,
) -> None:
    """multi-service-specs#TC-547: while the toy language is unread, `Widget` fails the symbol
    form, a certain finding, and `widget.Widget.spin` is answered no by an index that could not
    read it, a flagged one; each with the site's message on its row."""
    installed, _project = installation
    header, check, message = TWO_CAUSE_SITES[site]
    repo = toy_repository(tmp_path, **{site: token})
    run_ = toy_run(installed, repo, monkeypatch, unavailable_toy)
    assert run_.index.not_checked, cause
    finding = the_finding(
        run_.findings, line_of(run_.document, header) + 2, check, message.format(token)
    )
    assert finding.needs_index is flagged


def entries_row(file: str) -> str:
    return f"| `entries.LedgerEntry.post` | `{file}` | — | — | — |\n"


def test_a_positive_is_callable_answer_is_never_flagged(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-548"""
    installed, _project = installation
    repo = toy_repository(tmp_path, extra_rows=entries_row("src/ledger/entries.py"))
    run_ = toy_run(installed, repo, monkeypatch, unavailable_toy)
    assert run_.index.not_checked
    finding = the_finding(
        run_.findings,
        line_of(run_.document, "| `entries.LedgerEntry.post` |"),
        "index",
        "callable 'entries.LedgerEntry.post' needs an incoming call edge or explicit "
        "external caller",
    )
    assert finding.needs_index is False


@pytest.mark.parametrize(
    ("toy", "flagged"),
    [(rejecting_toy, True), (None, False)],
    ids=["file-rejected", "nothing-unread"],
)
def test_a_cited_file_without_the_symbol_is_flagged_only_while_that_file_is_unread(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    toy: Callable[[Any], Any] | None,
    flagged: bool,
) -> None:
    """multi-service-specs#TC-549 multi-service-specs#TC-550"""
    installed, _project = installation
    repo = toy_repository(tmp_path, extra_rows=entries_row("src/widget.toy"))
    run_ = toy_run(installed, repo, monkeypatch, toy)
    unread = [e.subject for e in run_.index.not_checked]
    assert unread == (["src/widget.toy"] if flagged else [])
    finding = the_finding(
        run_.findings,
        line_of(run_.document, "| `entries.LedgerEntry.post` |"),
        "symbols",
        "indexed file 'src/widget.toy' does not contain 'entries.LedgerEntry.post'",
    )
    assert finding.needs_index is flagged


def diagram_findings(run_: ToyRun) -> list[Any]:
    block = line_of(run_.document, "```mermaid")
    return [f for f in run_.findings if f.line == block and f.check == "diagram"]


def test_an_unresolved_diagram_word_is_one_flagged_finding_while_code_is_unread(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-558"""
    installed, _project = installation
    repo = toy_repository(tmp_path, word="InvoiceIssued")
    run_ = toy_run(installed, repo, monkeypatch, unavailable_toy)
    found = diagram_findings(run_)
    assert len(found) == 1 and found[0].needs_index is True, found


def test_an_unresolved_diagram_word_yields_nothing_while_nothing_is_unread(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-559"""
    installed, _project = installation
    repo = toy_repository(tmp_path, word="InvoiceIssued")
    run_ = toy_run(installed, repo, monkeypatch)
    assert run_.index.not_checked == []
    assert diagram_findings(run_) == []


def test_a_diagram_word_that_resolves_stays_checked_while_code_is_unread(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-560"""
    installed, _project = installation
    repo = toy_repository(tmp_path, word="LedgerEntry")
    run_ = toy_run(installed, repo, monkeypatch, unavailable_toy)
    assert run_.index.not_checked
    (finding,) = diagram_findings(run_)
    assert finding.message == (
        "diagram code symbol 'LedgerEntry' is absent from scenarios and symbol index"
    )
    assert finding.needs_index is False


# --- C-516, C-517: a rejected Python file -----------------------------------------------------


def python_with_rejected_file(tmp_path: Path) -> Path:
    repo = symbols_copy(tmp_path, "python")
    with pytest.raises(SyntaxError):
        ast.parse(REJECTED_SOURCE)
    (repo / REJECTED).write_text(REJECTED_SOURCE, encoding="utf-8", newline="\n")
    return repo


def add_path_steps(repo: Path, *steps: str) -> int:
    return edit_line(
        repo / POST_ENTRY,
        "| LE-01 |",
        "`entries.LedgerEntry.post` |",
        " → ".join(f"`{step}`" for step in ("entries.LedgerEntry.post", *steps)) + " |",
    )


def test_a_cited_symbol_of_a_rejected_python_file_is_not_checked_with_exit_2(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#TC-551"""
    installed, _project = installation
    repo = python_with_rejected_file(tmp_path)
    line = add_path_steps(repo, "rejected.Rejected.run")
    done = validator_run(installed, repo, POST_ENTRY)
    expected = (
        f"[symbols] {POST_ENTRY}:{line}: NOT CHECKED rejected.Rejected.run "
        f"(Python: file rejected: {REJECTED})"
    )
    assert expected in done.stdout.splitlines(), done.stdout
    assert "'rejected.Rejected.run' does not resolve" not in done.stdout
    assert done.returncode == 2


def note_of_rejected(stdout: str) -> list[str]:
    return [
        line
        for line in stdout.splitlines()
        if line.startswith(f"note: not checked {REJECTED}:")
    ]


def test_a_rejected_file_no_finding_needs_is_named_in_a_note_and_exit_stays_0(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#TC-555"""
    installed, _project = installation
    repo = python_with_rejected_file(tmp_path)
    done = validator_run(installed, repo, POST_ENTRY)
    assert len(note_of_rejected(done.stdout)) == 1, done.stdout
    assert len(done.stdout.splitlines()) == 1, done.stdout
    assert done.returncode == 0


def test_an_unflagged_finding_prints_as_today_and_the_note_follows_it(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#TC-556"""
    installed, _project = installation
    repo = python_with_rejected_file(tmp_path)
    line = add_path_steps(repo, "ledger")
    done = validator_run(installed, repo, POST_ENTRY)
    lines = done.stdout.splitlines()
    finding = f"[symbols] {POST_ENTRY}:{line}: LE-01 path token 'ledger' is not a qualified symbol"
    assert finding in lines, done.stdout
    assert note_of_rejected(done.stdout) == [lines[-1]], done.stdout
    assert lines.index(finding) < len(lines) - 1
    assert NOT_CHECKED not in done.stdout
    assert done.returncode == 1


@pytest.mark.parametrize("with_java", [False, True], ids=["rejected-file", "and-java"])
def test_a_flagged_finding_beside_an_unflagged_one_exits_2_naming_every_entry(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    with_java: bool,
) -> None:
    """multi-service-specs#TC-557"""
    installed, _project = installation
    repo = python_with_rejected_file(tmp_path)
    entries = {"src/ledger/rejected.py": f"Python: file rejected: {REJECTED}"}
    if with_java:
        java = repo / "src/legacy/Report.java"
        java.parent.mkdir()
        java.write_text("class Report { void render() {} }\n", encoding="utf-8")
        entries["Java"] = "Java: no parser"
    line = add_path_steps(repo, "ledger", "rejected.Rejected.run")
    scripts = load_scripts(installed, monkeypatch)
    index = scripts.code_index.CodeIndex.build(repo / "src", display_root=repo)
    order = [entry.subject for entry in index.not_checked]
    assert sorted(order) == sorted(entries), order
    done = validator_run(installed, repo, POST_ENTRY)
    lines = done.stdout.splitlines()
    causes = "; ".join(entries[subject] for subject in order)
    assert (
        f"[symbols] {POST_ENTRY}:{line}: NOT CHECKED rejected.Rejected.run ({causes})"
    ) in lines, done.stdout
    assert (
        f"[symbols] {POST_ENTRY}:{line}: LE-01 path token 'ledger' is not a qualified symbol"
    ) in lines, done.stdout
    assert done.returncode == 2


# --- C-520, C-521: an all-Python repository prints what it printed ----------------------------

CMD_LINE = "  cmd            :"
DISTRIBUTION_RE = re.compile(
    r"(?P<head>\[distribution\] .* does not match scenario rows )(?P<rows>\{.*\})"
)


def same_output(golden: list[str], printed: list[str]) -> None:
    """Line for line, except a `[distribution]` line's trailing dict, compared as a mapping:
    the unchanged validator prints its keys in an order that changes from run to run."""
    assert len(printed) == len(golden), (golden, printed)
    for want, got in zip(golden, printed, strict=True):
        wanted, gotten = DISTRIBUTION_RE.fullmatch(want), DISTRIBUTION_RE.fullmatch(got)
        if wanted is None or gotten is None:
            assert got == want
            continue
        assert gotten["head"] == wanted["head"]
        assert ast.literal_eval(gotten["rows"]) == ast.literal_eval(wanted["rows"])


def golden_lines(name: str) -> list[str]:
    return (GOLDEN / name).read_text(encoding="utf-8").splitlines()


def test_the_conformant_probe_document_still_prints_nothing(
    installation: tuple[Path, Path],
) -> None:
    """multi-service-specs#TC-563"""
    installed, project = installation
    done = validator_run(installed, project, "scripts/fixtures/flow_map/conformant.md")
    assert (done.returncode, done.stdout) == (0, ""), done.stderr


def test_every_probe_document_prints_its_golden_output(
    installation: tuple[Path, Path],
) -> None:
    """multi-service-specs#TC-564"""
    installed, project = installation
    documents = sorted(
        path.name for path in (project / "scripts/fixtures/flow_map").glob("*.md")
    )
    goldens = sorted(
        path.name.removesuffix(".exit.txt") for path in GOLDEN.glob("*.md.exit.txt")
    )
    assert documents and documents == goldens, (documents, goldens)
    exits = {name: int(golden_lines(f"{name}.exit.txt")[0]) for name in documents}
    assert exits["nonconformant.md"] == 1, exits
    assert [
        line
        for line in golden_lines("nonconformant.md.stdout.txt")
        if DISTRIBUTION_RE.fullmatch(line)
    ], "the golden holds no [distribution] line, so the mapping comparison is never run"
    for name in documents:
        done = validator_run(installed, project, f"scripts/fixtures/flow_map/{name}")
        assert done.returncode == exits[name], (name, done.stdout, done.stderr)
        same_output(golden_lines(f"{name}.stdout.txt"), done.stdout.splitlines())


def test_the_probe_stamps_print_their_golden_output(
    installation: tuple[Path, Path],
) -> None:
    """multi-service-specs#TC-565"""
    installed, project = installation
    done = run(installed / VALIDATOR, project, "--probe-stamps")
    printed = [
        line for line in done.stdout.splitlines() if not line.startswith(CMD_LINE)
    ]
    assert done.returncode == 0, done.stdout + done.stderr
    assert printed == golden_lines("probe-stamps.stdout.txt")


def test_a_python_only_run_starts_no_helper_with_no_uv_on_path(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-566"""
    installed, project = installation
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    done = validator_run(installed, project, "scripts/fixtures/flow_map/conformant.md")
    assert (done.returncode, done.stdout) == (0, ""), done.stderr


def test_typescript_tooling_with_no_typescript_file_starts_and_prints_nothing(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-568"""
    installed, project = installation
    (project / "package.json").write_text(
        '{"name": "probe", "devDependencies": {"typescript": "5.4.5"}}\n',
        encoding="utf-8",
    )
    (project / "tsconfig.json").write_text("{}\n", encoding="utf-8")
    assert not list((project / "src").rglob("*.ts"))
    document = project / "scripts/fixtures/flow_map/conformant.md"
    text = document.read_text(encoding="utf-8")
    assert "IdlePolicy.evaluate" in text
    document.write_text(
        text.replace("IdlePolicy.evaluate", "IdlePolicy.nonexistent"), encoding="utf-8"
    )
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    done = validator_run(installed, project, "scripts/fixtures/flow_map/conformant.md")
    lines = done.stdout.splitlines()
    assert any("'IdlePolicy.nonexistent' does not resolve" in line for line in lines)
    assert all(line.startswith("[") for line in lines), done.stdout
    assert NOT_CHECKED not in done.stdout and "uv not found" not in done.stdout
    assert done.returncode == 1


# --- C-522: the register validator's line cite ------------------------------------------------


def test_a_line_cite_of_each_new_suffix_is_a_register_line_cite(
    installation: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-570: each citation is one `line-cite` finding, as a `.py` one is."""
    installed, _project = installation
    _fresh_siblings(installed / "scripts", monkeypatch)
    register = _load(
        installed / "scripts/validate_register.py",
        "validate_register_under_test",
        monkeypatch,
    )
    cited = (
        "src/ledger/entries.py:2",
        "src/Refunds/RefundService.cs:5",
        "src/labels/label.go:3",
        "src/cart.ts:2",
        "src/view.tsx:1",
        "src/esm.mts:2",
        "src/common.cts:1",
    )
    lines = [f"- **Observed:** the call at `{place}` posts twice" for place in cited]
    findings: list[Any] = []
    register.check_line_cite(lines, findings)
    assert [(f.check, f.line) for f in findings] == [
        ("line-cite", number) for number in range(1, len(cited) + 1)
    ]


# --- C-524: one Language-source table, two copies ---------------------------------------------

TYPESCRIPT_RULE = ("PACKAGE_JSON", "TSCONFIG", "TYPESCRIPT_PACKAGE", "DEPENDENCY_KEYS")


def table_difference(
    ours: Sequence[tuple[str, str]], theirs: Sequence[tuple[str, str]]
) -> list[str]:
    """Each row in one copy and not the other, by its file-name pattern; else an order change."""
    only_ours = [
        f"only in the code index: {row[0]} -> {row[1]}"
        for row in ours
        if row not in theirs
    ]
    only_theirs = [
        f"only in the service indexer: {row[0]} -> {row[1]}"
        for row in theirs
        if row not in ours
    ]
    found = only_ours + only_theirs
    if not found and tuple(ours) != tuple(theirs):
        found.append(f"same rows in another order: {[row[0] for row in ours]}")
    return found


def test_the_code_index_language_sources_equal_the_service_indexers(
    installation: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-573"""
    installed, _project = installation
    code_index = load_code_index(installed, monkeypatch)
    ours = tuple(code_index.LANGUAGE_SOURCES)
    assert ours, "the code index holds no Language sources"
    assert table_difference(ours, service_index.LANGUAGE_SOURCES) == []
    for name in TYPESCRIPT_RULE:
        assert getattr(code_index, name) == getattr(service_index, name), name


def test_a_language_source_row_one_copy_lost_is_reported_by_name(
    installation: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-574"""
    installed, _project = installation
    code_index = load_code_index(installed, monkeypatch)
    planted = tuple(row for row in code_index.LANGUAGE_SOURCES if row[0] != "go.mod")
    assert len(planted) == len(code_index.LANGUAGE_SOURCES) - 1
    difference = table_difference(planted, service_index.LANGUAGE_SOURCES)
    assert difference == ["only in the service indexer: go.mod -> Go"], difference


# --- C-528: the same-name decoy ---------------------------------------------------------------


def test_a_three_part_name_cited_with_the_decoys_file_gets_the_file_finding(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-578: the decoy declares the same `LedgerEntry.post` under another
    module, so only the exact three-part key names one file. The control row names the right
    file and gets no such line."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    decoy = "src/archive/legacy_entries.py"
    assert (repo / decoy).read_text(encoding="utf-8") == (
        repo / "src/ledger/entries.py"
    ).read_text(encoding="utf-8")
    scripts = load_scripts(installed, monkeypatch)
    index = scripts.code_index.CodeIndex.build(repo / "src", display_root=repo)
    assert index.not_checked == []
    finding = f"indexed file '{decoy}' does not contain 'entries.LedgerEntry.post'"
    control = validator_run(installed, repo, POST_ENTRY)
    assert finding not in control.stdout and control.returncode == 0, control.stdout
    line = edit_line(
        repo / POST_ENTRY,
        "| `entries.LedgerEntry.post` |",
        "`src/ledger/entries.py`",
        f"`{decoy}`",
    )
    done = validator_run(installed, repo, POST_ENTRY)
    assert f"[symbols] {POST_ENTRY}:{line}: {finding}" in done.stdout.splitlines()
    assert NOT_CHECKED not in done.stdout
    assert done.returncode == 1


# --- C#, Go and TypeScript: the helper and its fixtures --------------------------------------

HELPER_SCRIPT = "scripts/ts_symbols.py"
HELPER_LOCK = "scripts/ts_symbols.py.lock"
REGISTER = "tasks/BUG-register-flow-issue-refund.md"
MIXED = "docs/flows/mixed.md"
# A call that may run the helper has its own limit, never the 45 s `run` gives a call: the
# helper's own limit is 120 s, and a call on a cold uv cache fetches the parsers first.
HELPER_CALL_LIMIT = 300
# PEP 723's inline metadata block, as its specification gives the pattern.
INLINE_METADATA_RE = re.compile(
    r"(?m)^# /// script$\s(?P<content>(^#(| .*)$\s)+)^# ///$"
)
SHA256_RE = re.compile(r"sha256:[0-9a-f]{64}")


@dataclass(frozen=True)
class Language:
    """One helper language's fixture under `tests/fixtures/symbols/` and the facts its cases
    read from it: the cited type and method with their places, a method no file declares, and a
    file its parser rejects with the symbol a document cites from it."""

    fixture: str
    name: str
    document: str
    scenario: str
    type_name: str
    method: str
    type_place: tuple[str, int, str]
    method_place: tuple[str, int, str]
    missing: str
    rejected: tuple[str, str, str]


LANGUAGES = {
    "csharp": Language(
        "csharp",
        "C#",
        "docs/flows/issue-refund.md",
        "RF-01",
        "Refunds.RefundService",
        "Refunds.RefundService.IssueRefund",
        ("src/Refunds/RefundService.cs", 3, "class"),
        ("src/Refunds/RefundService.cs", 5, "method"),
        "Refunds.RefundService.VoidRefund",
        (
            "src/Refunds/Rejected.cs",
            "public class Rejected { public void Run( { }\n",
            "Refunds.Rejected.Run",
        ),
    ),
    "go": Language(
        "go",
        "Go",
        "docs/flows/print-label.md",
        "LB-01",
        "labels.LabelPrinter",
        "labels.LabelPrinter.Print",
        ("src/labels/label.go", 3, "struct"),
        ("src/labels/print.go", 3, "method"),
        "labels.LabelPrinter.Reprint",
        (
            "src/labels/rejected.go",
            "package labels\n\nfunc (r *Rejected) Run( {\n",
            "labels.Rejected.Run",
        ),
    ),
    "typescript": Language(
        "typescript",
        "TypeScript",
        "docs/flows/add-to-cart.md",
        "CT-01",
        "cart.Cart",
        "cart.Cart.add",
        ("src/cart.ts", 1, "class"),
        ("src/cart.ts", 2, "method"),
        "cart.Cart.remove",
        (
            "src/rejected.ts",
            "export class Rejected { run( { }\n",
            "rejected.Rejected.run",
        ),
    ),
}
CSHARP = LANGUAGES["csharp"]


def symbols_repo(tmp_path: Path, name: str) -> Path:
    """A per-language fixture copied to `tmp_path`. The C# register is stored under `tasks-src/`,
    because this checkout's exclude file ignores a folder named `tasks/`; the copy renames it
    and asserts it is there, so a lost register fails here instead of in a later case."""
    repo = symbols_copy(tmp_path, name)
    stored = repo / "tasks-src"
    if stored.is_dir():
        stored.rename(repo / "tasks")
    if name == "csharp":
        assert (repo / REGISTER).is_file(), f"the copy lost {REGISTER}"
    return repo


def script_run(
    script: Path, cwd: Path, *args: str, timeout: float = HELPER_CALL_LIMIT
) -> subprocess.CompletedProcess[str]:
    """`run` with the helper's own limit and output read as UTF-8, which every script prints."""
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        cwd=cwd,
        env={
            key: value
            for key, value in os.environ.items()
            if key != "PYTHONDONTWRITEBYTECODE"
        },
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def language_run(
    installed: Path, repo: Path, document: str, *args: str
) -> subprocess.CompletedProcess[str]:
    """The validator on `document` from the project, code root `src`, as `validator_run` runs it."""
    return script_run(
        installed / VALIDATOR,
        repo,
        document,
        "--project-root",
        str(repo),
        "--code-root",
        "src",
        *args,
    )


def helper_environment() -> dict[str, str]:
    """The environment the code index gives the helper: no active project, no colour."""
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in ("VIRTUAL_ENV", "PYTHONDONTWRITEBYTECODE")
    }
    environment["NO_COLOR"] = "1"
    return environment


def helper_call(
    script: Path, root: Path, languages: str, *, quiet: bool = True
) -> subprocess.CompletedProcess[bytes]:
    """The helper run directly with the real uv, in the command `code_index.helper_command` of
    the script's own copy builds; without `quiet`, with uv's `--quiet` taken out, so the case
    reads all that uv prints."""
    uv = shutil.which("uv")
    assert uv is not None, (
        "uv is not on PATH, so the helper cannot run (a case never skips)"
    )
    with pytest.MonkeyPatch.context() as patch:
        code_index = load_code_index(script.parent.parent, patch)
        assert script.resolve() == code_index.HELPER, (code_index.HELPER, script)
        command = list(code_index.helper_command(uv, root, languages.split(",")))
    if not quiet:
        command.remove("--quiet")
    return subprocess.run(
        command,
        capture_output=True,
        env=helper_environment(),
        timeout=HELPER_CALL_LIMIT,
        check=False,
    )


def helper_document(script: Path, root: Path, languages: str) -> dict[str, Any]:
    done = helper_call(script, root, languages)
    if done.returncode != 0:
        pytest.fail(
            "the helper did not run: " + done.stderr.decode("utf-8", errors="replace")
        )
    return json.loads(done.stdout.decode("utf-8"))


@pytest.fixture(scope="module")
def helper_ready(uv_cache: Path) -> None:
    """One helper run before the first case that reads C#, Go or TypeScript: the cold uv cache
    (`uv_cache`, new for every module run) is filled here, so no case's own call pays the fetch,
    and a helper that cannot load fails here with its own message instead of skipping."""
    assert os.environ["UV_CACHE_DIR"] == str(uv_cache)
    entry = next(s for s in load_manifest().skills if s.name == "flow-mapping")
    helper_document(
        skill_dir(entry) / HELPER_SCRIPT,
        SYMBOLS / "csharp" / "src",
        "csharp,go,typescript",
    )


def read_index(scripts: Scripts, repo: Path, *languages: str) -> Any:
    """`repo`'s index with every parser, `display_root` the repository. A language the case
    reads that the index left unread fails the case with the helper's reason, never a skip."""
    index = scripts.code_index.CodeIndex.build(repo / "src", display_root=repo)
    unread = [
        entry.cause() for entry in index.not_checked if entry.language in languages
    ]
    if unread:
        pytest.fail("the code index did not read the case's code: " + "; ".join(unread))
    return index


def not_checked_lines(stdout: str) -> list[str]:
    return [line for line in stdout.splitlines() if NOT_CHECKED in line]


def path_line(repo: Path, language: Language) -> int:
    return line_of(repo / language.document, f"| {language.scenario} |")


def add_to_path(repo: Path, language: Language, symbol: str) -> int:
    """Cite `symbol` after the method on the scenario's path; the row's line."""
    return edit_line(
        repo / language.document,
        f"| {language.scenario} |",
        f"`{language.method}` |",
        f"`{language.method}` → `{symbol}` |",
    )


def flagged_for(stdout: str, reason: str) -> list[str]:
    """The NOT CHECKED lines, after asserting there is one, each gives `reason`, and no symbol
    is reported missing instead: every row citing the unread language is NOT CHECKED."""
    lines = not_checked_lines(stdout)
    assert lines, f"no NOT CHECKED line:\n{stdout}"
    assert all(line.endswith(f"({reason})") for line in lines), stdout
    assert "does not resolve" not in stdout, stdout
    return lines


def fake_uv(folder: Path, program: str) -> Path:
    """A folder holding a `uv` that runs `program` with this interpreter and passes it uv's
    arguments: a shell script on POSIX, `uv.cmd` on Windows. Put it on PATH to replace uv."""
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "fake_uv.py"
    script.write_text(program, encoding="utf-8", newline="\n")
    if os.name == "nt":
        (folder / "uv.cmd").write_text(
            f'@"{sys.executable}" -B "{script}" %*\r\n@exit /b %ERRORLEVEL%\r\n',
            encoding="utf-8",
            newline="",
        )
    else:
        shim = folder / "uv"
        shim.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" -B "{script}" "$@"\n',
            encoding="utf-8",
            newline="\n",
        )
        shim.chmod(0o755)
    assert shutil.which("uv", path=str(folder)) is not None, "the fake uv is not found"
    return folder


def drop_lock(installed: Path) -> None:
    lock = installed / HELPER_LOCK
    assert lock.is_file(), "the installed copy holds no lock to delete"
    lock.unlink()


# --- multi-service-specs#C-504: billing's C# symbols ------------------------------------------


def test_billing_symbols_resolve_in_billing_code_through_the_csharp_parser(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None
) -> None:
    """multi-service-specs#TC-510 multi-service-specs#TC-511: the Python-only index reads no
    `.cs`, so the clean run's exit 0 came from the C# parser."""
    installed, _project = installation
    billing = repository_copy(tmp_path, "billing")
    done = language_run(installed, billing, INVOICE_ON_ORDER)
    assert (done.returncode, done.stdout) == (0, ""), done.stdout + done.stderr
    python_only = language_run(
        installed, billing, INVOICE_ON_ORDER, "--languages", "python"
    )
    for symbol in ("OrderEventsConsumer.Handle", "InvoiceService.IssueInvoice"):
        assert f"'{symbol}' does not resolve" in python_only.stdout, python_only.stdout
    assert NOT_CHECKED not in python_only.stdout
    assert python_only.returncode == 1


# --- multi-service-specs#C-505, multi-service-specs#C-506: located and reported, per language ---


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_a_cited_type_and_method_are_located_through_their_languages_parser(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
    language: str,
) -> None:
    """multi-service-specs#TC-513 multi-service-specs#TC-514 multi-service-specs#TC-515: the
    helper reads `src`, and `display_root` re-anchors its paths to the repository."""
    installed, _project = installation
    facts = LANGUAGES[language]
    repo = symbols_repo(tmp_path, facts.fixture)
    scripts = load_scripts(installed, monkeypatch)
    index = read_index(scripts, repo, facts.name)
    assert index.not_checked == []
    assert index.files_read[language] >= 1, index.files_read
    assert index.locate(facts.type_name) == [facts.type_place]
    assert index.locate(facts.method) == [facts.method_place]
    scripts.validator.configure(repo, repo / "src")
    document = repo / facts.document
    assert scripts.validator.validate(document, repo / "src", index=index) == []


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_report_symbols_prints_each_cited_symbol_and_a_clean_run_prints_nothing(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None, language: str
) -> None:
    """multi-service-specs#TC-516 multi-service-specs#TC-517 (the C#, Go and TypeScript rows):
    the report is the positive precondition of the clean run's empty stdout."""
    installed, _project = installation
    facts = LANGUAGES[language]
    repo = symbols_repo(tmp_path, facts.fixture)
    done = language_run(installed, repo, facts.document, "--report-symbols")
    expected = [
        f"{symbol}: {kind} at {file}:{line}"
        for symbol, (file, line, kind) in (
            (facts.type_name, facts.type_place),
            (facts.method, facts.method_place),
        )
    ]
    assert (done.returncode, done.stdout.splitlines()) == (0, expected), (
        done.stdout + done.stderr
    )
    clean = language_run(installed, repo, facts.document)
    assert (clean.returncode, clean.stdout) == (0, ""), clean.stdout + clean.stderr


# --- multi-service-specs#C-507: the spellings each parser emits, and the files each skips -----


def same_skip_rules(
    installed: Path, monkeypatch: pytest.MonkeyPatch, language: str
) -> None:
    """The helper's copy of `language`'s skip rules equals the code index's, so the files the
    index asks about are the ones the helper reads."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    helper = _load(installed / HELPER_SCRIPT, "ts_symbols_under_test", monkeypatch)
    code_index = load_code_index(installed, monkeypatch)
    name = code_index.LANGUAGE_NAMES[language]
    assert helper.SKIPPED_FOLDERS == code_index.SKIPPED_FOLDERS
    assert helper.LANGUAGE_SKIPS[language] == code_index.LANGUAGE_SKIPS[name]
    assert helper.ENVIRONMENT_FOLDERS == code_index.ENVIRONMENT_FOLDERS
    assert helper.ENVIRONMENT_MARKER == code_index.ENVIRONMENT_MARKER


def helper_paths(document: dict[str, Any]) -> set[str]:
    """Every file the helper's document names, read or rejected."""
    return {entry["path"] for entry in [*document["files"], *document["rejected"]]}


def move_plants(repo: Path, plants: Sequence[str], suffix: str) -> None:
    """Move each plant file to `src/moved/plant<n><suffix>`, a path no rule skips."""
    for number, plant in enumerate(plants, start=1):
        target = repo / "src" / "moved" / f"plant{number}{suffix}"
        target.parent.mkdir(parents=True, exist_ok=True)
        (repo / plant).rename(target)


CSHARP_SKIPPED = {
    "src/obj/Debug/Built.cs": "ObjOnly.Run",
    "src/Refunds/Totals.g.cs": "GeneratedOnly.Run",
    "src/Refunds/Form.Designer.cs": "DesignerOnly.Init",
    "src/bin/Debug/Copy.cs": "BinOnly.Run",
    "src/.cache/Hidden.cs": "HiddenOnly.Run",
}


def test_the_csharp_parser_emits_its_spellings_and_skips_its_listed_files(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
) -> None:
    """multi-service-specs#TC-518: types, members, a nested type and a partial class's members
    joined across its files resolve; each skipped file's symbol does not, and moved to a path
    no rule skips it does, so the miss came from the rule."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    missing = [plant for plant in CSHARP_SKIPPED if not (repo / plant).is_file()]
    assert not missing, missing
    same_skip_rules(installed, monkeypatch, "csharp")
    scripts = load_scripts(installed, monkeypatch)
    index = read_index(scripts, repo, "C#")
    for name in (
        "RefundService",
        "RefundService.IssueRefund",
        "Refunds.RefundService",
        "Refunds.RefundService.IssueRefund",
        "RefundService.Line",
        "Refund.Total",
        "Refund.Tax",
    ):
        assert index.resolves(name), name
    assert index.files_for("Refund.Total") == {"src/Refunds/Refund.Amounts.cs"}
    assert index.files_for("Refund.Tax") == {"src/Refunds/Refund.Taxes.cs"}
    assert index.files_for("Refunds.Refund") == {
        "src/Refunds/Refund.Amounts.cs",
        "src/Refunds/Refund.Taxes.cs",
    }
    assert [name for name in CSHARP_SKIPPED.values() if index.resolves(name)] == []
    read = helper_paths(
        helper_document(installed / HELPER_SCRIPT, repo / "src", "csharp")
    )
    assert read == {
        "Refunds/RefundService.cs",
        "Refunds/Refund.Amounts.cs",
        "Refunds/Refund.Taxes.cs",
        "Legacy/OldRefundService.cs",
    }
    assert index.files_read["csharp"] == len(read)
    move_plants(repo, list(CSHARP_SKIPPED), ".cs")
    moved = read_index(scripts, repo, "C#")
    assert [name for name in CSHARP_SKIPPED.values() if not moved.resolves(name)] == []


GO_SKIPPED = {"src/vendor/dep/dep.go": "VendoredOnly"}


def test_the_go_parser_emits_its_spellings_and_skips_vendored_code(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
) -> None:
    """multi-service-specs#TC-519: a method resolves in another file than its type, under both
    spellings; a constructor function is callable; vendored code is skipped by its rule."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "go")
    assert all((repo / plant).is_file() for plant in GO_SKIPPED)
    same_skip_rules(installed, monkeypatch, "go")
    scripts = load_scripts(installed, monkeypatch)
    index = read_index(scripts, repo, "Go")
    for name in (
        "NewLabelPrinter",
        "labels.NewLabelPrinter",
        "LabelPrinter",
        "labels.LabelPrinter",
        "LabelPrinter.Print",
        "labels.LabelPrinter.Print",
    ):
        assert index.resolves(name), name
    assert index.files_for("LabelPrinter.Print") == {"src/labels/print.go"}
    assert index.is_callable("labels.NewLabelPrinter")
    assert not index.resolves("VendoredOnly")
    read = helper_paths(helper_document(installed / HELPER_SCRIPT, repo / "src", "go"))
    assert read and "vendor/dep/dep.go" not in read, read
    move_plants(repo, list(GO_SKIPPED), ".go")
    assert read_index(scripts, repo, "Go").resolves("VendoredOnly")


# Written at test time: the repository's .gitignore drops `dist/` and `build/` at any depth.
TYPESCRIPT_WRITTEN = {
    "src/dist/cart.ts": "export class DistOnly {}\n",
    "src/build/cart.ts": "export class BuildOnly {}\n",
}
TYPESCRIPT_SKIPPED = {
    "src/types.d.ts": "DeclaredOnly",
    "src/node_modules/dep/index.ts": "NodeModulesOnly",
    "src/dist/cart.ts": "DistOnly",
    "src/build/cart.ts": "BuildOnly",
}
# Compiled JavaScript in a TypeScript repository: under `dist/` or `build/` it is build output,
# never code left unread.
JAVASCRIPT_WRITTEN = {
    "src/dist/bundle.js": "class Bundle {}\n",
    "src/build/bundle.js": "class Bundle {}\n",
}


def test_the_typescript_parser_emits_its_spellings_and_skips_its_listed_files(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
) -> None:
    """multi-service-specs#TC-520: names resolve under the file's module, an exported arrow
    function is callable, and each skipped file's symbol resolves only once moved; compiled
    JavaScript under `dist/` and `build/` leaves nothing unread until it is moved out."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "typescript")
    for name, text in {**TYPESCRIPT_WRITTEN, **JAVASCRIPT_WRITTEN}.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8", newline="\n")
    assert all((repo / plant).is_file() for plant in TYPESCRIPT_SKIPPED)
    same_skip_rules(installed, monkeypatch, "typescript")
    scripts = load_scripts(installed, monkeypatch)
    index = read_index(scripts, repo, "TypeScript")
    for name in (
        "Cart",
        "cart.Cart",
        "Cart.add",
        "cart.Cart.add",
        "addItem",
        "cart.addItem",
        "CartView",
        "view.CartView",
    ):
        assert index.resolves(name), name
    assert index.is_callable("cart.addItem")
    assert [name for name in TYPESCRIPT_SKIPPED.values() if index.resolves(name)] == []
    assert index.not_checked == []
    move_plants(repo, list(TYPESCRIPT_SKIPPED), ".ts")
    move_plants(repo, ["src/dist/bundle.js"], ".js")
    moved = scripts.code_index.CodeIndex.build(repo / "src", display_root=repo)
    unread = [name for name in TYPESCRIPT_SKIPPED.values() if not moved.resolves(name)]
    assert unread == []
    assert [(entry.subject, entry.reason) for entry in moved.not_checked] == [
        ("JavaScript", "no parser")
    ]


# --- multi-service-specs#C-508: a planted missing method, per language ------------------------


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_a_cited_method_no_file_declares_is_missing_at_its_line_per_language(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None, language: str
) -> None:
    """multi-service-specs#TC-522 multi-service-specs#TC-523 multi-service-specs#TC-524"""
    installed, _project = installation
    facts = LANGUAGES[language]
    repo = symbols_repo(tmp_path, facts.fixture)
    line = add_to_path(repo, facts, facts.missing)
    done = language_run(installed, repo, facts.document)
    expected = (
        f"[symbols] {facts.document}:{line}: {facts.scenario} path symbol "
        f"'{facts.missing}' does not resolve"
    )
    assert expected in done.stdout.splitlines(), done.stdout + done.stderr
    assert NOT_CHECKED not in done.stdout
    assert done.returncode == 1


# --- multi-service-specs#C-510, multi-service-specs#C-511: the helper's guards ----------------


def path_not_checked(repo: Path, reason: str) -> str:
    """The C# fixture's scenario row printed NOT CHECKED for `reason`."""
    return (
        f"[symbols] {CSHARP.document}:{path_line(repo, CSHARP)}: NOT CHECKED "
        f"{CSHARP.method} (C#: {reason})"
    )


def marker_program(marker: Path) -> str:
    return f"open({str(marker)!r}, 'w').write('ran')\n"


def test_without_the_lock_csharp_is_not_checked_and_uv_never_runs(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-529 multi-service-specs#TC-531: the fake uv is the one found, so
    its untouched marker shows the lock was checked first; a check that reads no symbol keeps
    exit 0."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    marker = tmp_path / "uv-ran.txt"
    monkeypatch.setenv(
        "PATH", str(fake_uv(tmp_path / "fake-uv", marker_program(marker)))
    )
    assert shutil.which("uv") is not None
    drop_lock(installed)
    done = language_run(installed, repo, CSHARP.document)
    flagged_for(done.stdout, "C#: lock file missing")
    assert path_not_checked(repo, "lock file missing") in done.stdout.splitlines()
    assert done.returncode == 2
    assert not marker.exists()
    sections = language_run(installed, repo, CSHARP.document, "--check", "sections")
    assert (sections.returncode, not_checked_lines(sections.stdout)) == (0, []), (
        sections.stdout + sections.stderr
    )


def test_with_the_lock_the_fake_uv_runs_and_its_empty_output_is_not_checked(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-530: the same fake is called once the lock is there, so the
    marker's absence without the lock is a refused call; it prints no JSON, so exit 2."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    marker = tmp_path / "uv-ran.txt"
    monkeypatch.setenv(
        "PATH", str(fake_uv(tmp_path / "fake-uv", marker_program(marker)))
    )
    done = language_run(installed, repo, CSHARP.document)
    assert marker.is_file()
    did_not_load(repo, done.stdout)
    assert done.returncode == 2


def test_uv_starts_the_helper_in_its_own_folder_with_an_absolute_root(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """script-interpreter-isolation#TC-25: uv is given `--directory` with the helper's own
    folder, so the analysed repository's `.venv` or uv settings cannot choose the Python that
    runs the helper, and `--root` stays absolute, since the repository is then not uv's folder."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    said = tmp_path / "uv-arguments.json"
    program = (
        "import json, sys\n"
        f"open({str(said)!r}, 'w', encoding='utf-8').write(json.dumps(sys.argv[1:]))\n"
    )
    monkeypatch.setenv("PATH", str(fake_uv(tmp_path / "fake-uv", program)))
    language_run(installed, repo, CSHARP.document)
    arguments = json.loads(said.read_text(encoding="utf-8"))
    helper = (installed / HELPER_SCRIPT).resolve()
    assert arguments.count("--directory") == 1, arguments
    folder = arguments[arguments.index("--directory") + 1]
    assert Path(folder).resolve() == helper.parent, arguments
    assert arguments.index("--directory") < arguments.index("--script"), arguments
    root = Path(arguments[arguments.index("--root") + 1])
    assert root.is_absolute(), arguments
    assert root.resolve() == (repo / "src").resolve(), arguments


def test_with_no_uv_on_the_path_csharp_is_not_checked(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-532"""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    assert shutil.which("uv") is None
    done = language_run(installed, repo, CSHARP.document)
    flagged_for(done.stdout, "C#: uv not found")
    assert path_not_checked(repo, "uv not found") in done.stdout.splitlines()
    assert done.returncode == 2


def did_not_load(repo: Path, stdout: str) -> None:
    """The scenario row is NOT CHECKED citing a line uv or the helper gave, and every NOT
    CHECKED line gives that reason form."""
    prefix = path_not_checked(repo, "parser did not load: ").removesuffix(")")
    rows = [line for line in stdout.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1 and rows[0].endswith(")"), stdout
    assert len(rows[0]) > len(prefix) + 1, "the reason cites no line"
    lines = not_checked_lines(stdout)
    assert all("(C#: parser did not load: " in line for line in lines), stdout


def test_a_first_run_offline_is_not_checked_citing_uv(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-533: the real uv with an empty cache and no network."""
    installed, _project = installation
    assert shutil.which("uv") is not None, "the case needs the real uv on PATH"
    repo = symbols_repo(tmp_path, "csharp")
    cache = tmp_path / "empty-uv-cache"
    cache.mkdir()
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.setenv("UV_CACHE_DIR", str(cache))
    done = language_run(installed, repo, CSHARP.document)
    did_not_load(repo, done.stdout)
    assert done.returncode == 2


# `0.24.0` was never released, so uv finds no solution; `0.23.4` is an older release, so uv
# refuses the lock it no longer matches. Either way the lock is not the one the pins name.
@pytest.mark.parametrize("version", ["0.24.0", "0.23.4"], ids=["unreleased", "older"])
def test_a_pin_the_lock_does_not_match_is_not_checked(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
    version: str,
) -> None:
    """multi-service-specs#TC-534 (a): one inline pin edited in the installed copy, the old
    lock kept. uv's refusal advises `uv lock`, which in an analysed uv project would rewrite that
    project's own lock, so the reason printed names the helper's lock instead
    (multi-service-specs#CI-12)."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    script = installed / HELPER_SCRIPT
    text = script.read_text(encoding="utf-8")
    # The pin as the script holds it today, so moving the pin does not break the case
    # (multi-service-specs#TF-10).
    pinned = f'"tree-sitter-go=={inline_pins(text)["tree-sitter-go"]}"'
    assert pinned in text
    script.write_text(
        text.replace(pinned, f'"tree-sitter-go=={version}"'),
        encoding="utf-8",
        newline="\n",
    )
    done = language_run(installed, repo, CSHARP.document)
    did_not_load(repo, done.stdout)
    assert "`uv lock`" not in done.stdout, done.stdout
    if version == "0.23.4":
        refused = load_code_index(installed, monkeypatch).LOCK_REFUSED
        expected = path_not_checked(repo, f"parser did not load: {refused}")
        assert expected in done.stdout.splitlines(), done.stdout
    assert done.returncode == 2


def zero_digests(lock_text: str, package: str) -> tuple[str, int]:
    """`lock_text` with every SHA-256 of `package`'s files replaced by 64 zeros, and how many."""
    blocks = lock_text.split("[[package]]")
    count = 0
    for number, block in enumerate(blocks):
        if re.search(rf'(?m)^name = "{re.escape(package)}"$', block):
            blocks[number], replaced = SHA256_RE.subn("sha256:" + "0" * 64, block)
            count += replaced
    return "[[package]]".join(blocks), count


def test_a_lock_digest_the_download_does_not_match_is_not_checked(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
) -> None:
    """multi-service-specs#TC-534 (b): each run fetches into an empty uv cache of its own. The
    unchanged lock loads the parsers first, so a run with no network fails the case; uv that
    installed despite the zeroed digests would leave the lock's digests checking nothing."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache-unchanged"))
    unchanged = language_run(installed, repo, CSHARP.document)
    assert (unchanged.returncode, unchanged.stdout) == (0, ""), (
        unchanged.stdout + unchanged.stderr
    )
    lock = installed / HELPER_LOCK
    zeroed, count = zero_digests(lock.read_text(encoding="utf-8"), "tree-sitter-go")
    assert count > 0, "the lock holds no digest for tree-sitter-go"
    lock.write_text(zeroed, encoding="utf-8", newline="\n")
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache-zeroed"))
    done = language_run(installed, repo, CSHARP.document)
    assert done.returncode != 0, (
        "uv installed a file whose digest the lock does not hold"
    )
    did_not_load(repo, done.stdout)
    assert done.returncode == 2


def test_only_exit_0_with_one_json_document_of_the_helpers_form_counts(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
) -> None:
    """multi-service-specs#TC-535: a fake uv replays the real helper's document for this code
    root. With exit 0 it is used (the control), so exit 3 with the same document is refused for
    its exit code alone; partial JSON with exit 0 is refused too."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    document = helper_document(installed / HELPER_SCRIPT, repo / "src", "csharp")
    declared = {
        name
        for entry in document["files"]
        for item in entry["declarations"]
        for name in item["names"]
    }
    assert CSHARP.method in declared
    saved = tmp_path / "helper-document.json"
    saved.write_text(json.dumps(document), encoding="utf-8")

    def with_fake(name: str, program: str) -> subprocess.CompletedProcess[str]:
        monkeypatch.setenv("PATH", str(fake_uv(tmp_path / name, program)))
        return language_run(installed, repo, CSHARP.document)

    def replay(code: int) -> str:
        return (
            "import sys\n"
            f"sys.stdout.write(open({str(saved)!r}, encoding='utf-8').read())\n"
            f"sys.exit({code})\n"
        )

    accepted = with_fake("exit-0", replay(0))
    assert (accepted.returncode, accepted.stdout) == (0, ""), (
        accepted.stdout + accepted.stderr
    )
    for name, program in (
        ("partial", "import sys\nsys.stdout.write('{\"partial\":')\n"),
        ("exit-3", replay(3)),
    ):
        done = with_fake(name, program)
        did_not_load(repo, done.stdout)
        assert done.returncode == 2, (name, done.stdout)


def test_a_helper_past_its_time_limit_is_killed_and_not_checked(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """multi-service-specs#TC-536"""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    slow = fake_uv(tmp_path / "slow-uv", "import time\ntime.sleep(5)\n")
    monkeypatch.setenv("PATH", str(slow))
    scripts = load_scripts(installed, monkeypatch)
    # Replaced to prove the timeout guard bites (AGENTS.md, Testing model): 1 s, not 120.
    monkeypatch.setattr(scripts.code_index, "HELPER_TIMEOUT", 1)
    code = scripts.validator.main(
        [CSHARP.document, "--project-root", str(repo), "--code-root", "src"]
    )
    stdout = capsys.readouterr().out
    flagged_for(stdout, "C#: helper timed out")
    assert path_not_checked(repo, "helper timed out") in stdout.splitlines()
    assert code == 2


# --- multi-service-specs#C-512: the register validator and the projection generator -----------


def test_the_register_validator_reads_csharp_through_the_code_index(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None
) -> None:
    """multi-service-specs#TC-537 multi-service-specs#TC-538: the lock check lives in the code
    index, so this script passes through it too."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    register = installed / "scripts/validate_register.py"
    arguments = (REGISTER, "--project-root", str(repo), "--code-root", "src")
    done = script_run(register, repo, *arguments)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "does not resolve" not in done.stdout
    drop_lock(installed)
    locked = script_run(register, repo, *arguments)
    symbol_line = line_of(repo / REGISTER, "- **Symbol:**")
    expected = (
        f"[symbols] {REGISTER}:{symbol_line}: NOT CHECKED {CSHARP.method} "
        "(C#: lock file missing)"
    )
    assert expected in locked.stdout.splitlines(), locked.stdout + locked.stderr
    assert locked.returncode == 2


def test_the_projection_generator_reads_csharp_through_the_code_index(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None
) -> None:
    """multi-service-specs#TC-539 multi-service-specs#TC-540: certified clean; a Java file no
    cited symbol needs is named in a note with the exit kept; without the lock the cited
    symbol is NOT CHECKED with exit 2. The bare total stays the last line each time."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    generator = installed / "scripts/generate_flow_projections.py"
    arguments = (
        CSHARP.document,
        "--project-root",
        str(repo),
        "--code-root",
        "src",
        "--certify",
    )
    done = script_run(generator, repo, *arguments)
    assert (done.returncode, done.stdout.splitlines()[-1:]) == (0, ["0"]), (
        done.stdout + done.stderr
    )
    java = repo / "src/Legacy/Report.java"
    java.write_text("class Report { void render() {} }\n", encoding="utf-8")
    noted = script_run(generator, repo, *arguments)
    lines = noted.stdout.splitlines()
    notes = [line for line in lines if line.startswith("note: not checked")]
    assert notes == ["note: not checked Java: no parser"], noted.stdout
    assert (noted.returncode, lines[-1]) == (0, "0"), noted.stdout + noted.stderr
    java.unlink()
    drop_lock(installed)
    locked = script_run(generator, repo, *arguments)
    lines = locked.stdout.splitlines()
    expected = f"NOT CHECKED code index: {CSHARP.method} (C#: lock file missing)"
    assert expected in lines, locked.stdout
    assert any(line.startswith("NOT CHECKED: authored columns") for line in lines)
    assert lines[-1].isdigit(), lines[-1]
    assert "refusing to emit Coverage" not in locked.stderr
    assert locked.returncode == 2


# --- multi-service-specs#C-516: a file the parser rejects, per language -----------------------


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_a_file_the_parser_rejects_is_named_not_checked_per_language(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None, language: str
) -> None:
    """multi-service-specs#TC-552 multi-service-specs#TC-553 multi-service-specs#TC-554: the
    helper lists the file as rejected first, its syntax tree holding an ERROR or MISSING node."""
    installed, _project = installation
    facts = LANGUAGES[language]
    repo = symbols_repo(tmp_path, facts.fixture)
    file, source, symbol = facts.rejected
    (repo / file).write_text(source, encoding="utf-8", newline="\n")
    document = helper_document(installed / HELPER_SCRIPT, repo / "src", language)
    relative = PurePosixPath(file).relative_to("src").as_posix()
    assert {"path": relative, "language": language} in document["rejected"], document
    line = add_to_path(repo, facts, symbol)
    done = language_run(installed, repo, facts.document)
    expected = (
        f"[symbols] {facts.document}:{line}: NOT CHECKED {symbol} "
        f"({facts.name}: file rejected: {file})"
    )
    assert expected in done.stdout.splitlines(), done.stdout + done.stderr
    assert f"'{symbol}' does not resolve" not in done.stdout
    assert done.returncode == 2


# --- multi-service-specs#C-519, multi-service-specs#C-521: mixed code, and Go with no uv ---


def test_a_mixed_repository_reads_each_language_with_its_own_parser(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None
) -> None:
    """multi-service-specs#TC-561 multi-service-specs#TC-562: only the Java symbol is NOT
    CHECKED; with the Python parser alone the TypeScript and Java symbols are missing."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "mixed")
    done = language_run(installed, repo, MIXED)
    lines = done.stdout.splitlines()
    pattern = re.compile(
        rf"\[\w+\] {re.escape(MIXED)}:\d+: NOT CHECKED Report\.render \(Java: no parser\)"
    )
    assert lines and all(pattern.fullmatch(line) for line in lines), done.stdout
    assert done.returncode == 2
    python_only = language_run(installed, repo, MIXED, "--languages", "python")
    for symbol in ("cart.Cart.add", "Report.render"):
        assert f"'{symbol}' does not resolve" in python_only.stdout, python_only.stdout
    assert NOT_CHECKED not in python_only.stdout
    assert python_only.returncode == 1


def test_a_go_file_beside_python_looks_for_uv_and_names_it_in_a_note(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TC-567: the positive control of the Python-only run that starts
    nothing."""
    installed, project = installation
    (project / "src/extra.go").write_text("package extra\n", encoding="utf-8")
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    done = language_run(installed, project, "scripts/fixtures/flow_map/conformant.md")
    assert (done.returncode, done.stdout.splitlines()) == (
        0,
        ["note: not checked Go: uv not found"],
    ), done.stdout + done.stderr


# --- multi-service-specs#C-522: a cited file of each new suffix needs a Coverage row ----------


@pytest.mark.parametrize(
    ("language", "file"),
    [
        ("csharp", "src/Refunds/RefundService.cs"),
        ("go", "src/labels/label.go"),
        ("typescript", "src/cart.ts"),
        ("typescript", "src/view.tsx"),
    ],
    ids=["cs", "go", "ts", "tsx"],
)
def test_a_cited_file_of_each_new_suffix_needs_a_coverage_row(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
    language: str,
    file: str,
) -> None:
    """multi-service-specs#TC-569: the clean document gives no finding; without the file's
    Coverage row, the evidence that cites it does."""
    installed, _project = installation
    facts = LANGUAGES[language]
    repo = symbols_repo(tmp_path, facts.fixture)
    scripts = load_scripts(installed, monkeypatch)
    index = read_index(scripts, repo, facts.name)
    scripts.validator.configure(repo, repo / "src")
    document = repo / facts.document
    assert scripts.validator.validate(document, repo / "src", index=index) == []
    row = line_of(document, f"| `{file}` |")
    lines = document.read_text(encoding="utf-8").splitlines()
    del lines[row - 1]
    document.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    findings = scripts.validator.validate(document, repo / "src", index=index)
    message = (
        f"cited file '{file}' is missing from Coverage (scenarios: {facts.scenario})"
    )
    assert message in [finding.message for finding in findings], findings


# --- multi-service-specs#C-523: the lock and the inline pins ----------------------------------


def inline_pins(script_text: str) -> dict[str, str]:
    """Each `name==version` the PEP 723 block of `script_text` pins, by name."""
    match = INLINE_METADATA_RE.search(script_text)
    assert match is not None, "no inline metadata block"
    content = "".join(
        line[2:] if line.startswith("# ") else line[1:]
        for line in match["content"].splitlines(keepends=True)
    )
    pins: dict[str, str] = {}
    for requirement in tomllib.loads(content)["dependencies"]:
        name, separator, version = str(requirement).partition("==")
        assert separator, f"not a pin: {requirement}"
        pins[name.strip()] = version.strip()
    return pins


def lock_mismatches(script_text: str, lock_text: str) -> tuple[list[str], int]:
    """Each way the lock fails the script's pins, naming the package, and how many of the
    lock's files were read: a pin the lock holds at another version or not at all, and a wheel
    or sdist with no SHA-256 digest."""
    pins = inline_pins(script_text)
    packages: list[dict[str, Any]] = tomllib.loads(lock_text)["package"]
    locked = {str(package["name"]): package for package in packages}
    found = [] if pins else ["the script pins no package"]
    for name, version in pins.items():
        package = locked.get(name)
        if package is None:
            found.append(f"{name}: not in the lock")
        elif package["version"] != version:
            found.append(f"{name}: pinned {version}, locked {package['version']}")
    files = 0
    for package in packages:
        sdist = [package["sdist"]] if "sdist" in package else []
        for entry in [*package.get("wheels", []), *sdist]:
            files += 1
            if not str(entry.get("hash", "")).startswith("sha256:"):
                found.append(f"{package['name']}: a file with no SHA-256 digest")
    return found, files


def helper_texts() -> tuple[str, str]:
    """The shipped helper's source and its lock's."""
    entry = next(s for s in load_manifest().skills if s.name == "flow-mapping")
    folder = skill_dir(entry)
    return (
        (folder / HELPER_SCRIPT).read_text(encoding="utf-8"),
        (folder / HELPER_LOCK).read_text(encoding="utf-8"),
    )


def test_the_lock_holds_the_inline_pins_and_a_digest_for_every_file() -> None:
    """multi-service-specs#TC-571"""
    script, lock = helper_texts()
    assert inline_pins(script), "the helper pins no package"
    found, files = lock_mismatches(script, lock)
    assert found == []
    assert files > 0 and files == len(SHA256_RE.findall(lock)), files


def test_a_moved_pin_or_a_lost_digest_is_reported_by_package() -> None:
    """multi-service-specs#TC-572"""
    script, lock = helper_texts()
    # The pin as the script holds it today (multi-service-specs#TF-10), moved to one it is not.
    locked = inline_pins(script)["tree-sitter-go"]
    assert f'"tree-sitter-go=={locked}"' in script and locked != "0.0.1"
    moved = script.replace(f'"tree-sitter-go=={locked}"', '"tree-sitter-go==0.0.1"')
    assert lock_mismatches(moved, lock)[0] == [
        f"tree-sitter-go: pinned 0.0.1, locked {locked}"
    ]
    # The package's own block: the lock's header names every package too.
    blocks = lock.split("[[package]]")
    number = next(
        n
        for n, block in enumerate(blocks)
        if re.search(r'(?m)^name = "tree-sitter-c-sharp"$', block)
    )
    blocks[number], removed = re.subn(
        r'hash = "sha256:[0-9a-f]{64}", ', "", blocks[number], count=1
    )
    assert removed == 1
    lost = "[[package]]".join(blocks)
    assert lock_mismatches(script, lost)[0] == [
        "tree-sitter-c-sharp: a file with no SHA-256 digest"
    ]


# --- multi-service-specs#C-525: names, kinds, paths and lines only ----------------------------


def test_only_names_kinds_paths_and_lines_are_printed_and_the_install_is_unchanged(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None
) -> None:
    """multi-service-specs#TC-575"""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    literal, comment = "plant-literal-5d1c", "plant-comment-5d1c"
    source = repo / "src/Refunds/RefundService.cs"
    text = source.read_text(encoding="utf-8")
    nested = "    public class Line { }\n"
    assert nested in text
    planted = f'    private const string Plant = "{literal}"; // {comment}\n'
    source.write_text(
        text.replace(nested, nested + planted), encoding="utf-8", newline="\n"
    )
    assert literal in source.read_text(encoding="utf-8")
    assert comment in source.read_text(encoding="utf-8")
    add_to_path(repo, CSHARP, CSHARP.missing)
    before = hashes(installed)
    done = language_run(installed, repo, CSHARP.document, "--report-symbols")
    assert f"'{CSHARP.missing}' does not resolve" in done.stdout, (
        done.stdout + done.stderr
    )
    helper = helper_call(
        installed / HELPER_SCRIPT, repo / "src", "csharp,go,typescript", quiet=False
    )
    assert helper.returncode == 0, helper.stderr
    printed = "".join(
        (
            done.stdout,
            done.stderr,
            helper.stdout.decode("utf-8", errors="replace"),
            helper.stderr.decode("utf-8", errors="replace"),
        )
    )
    assert literal not in printed and comment not in printed
    assert hashes(installed) == before


# --- multi-service-specs#C-528: the same-name decoys of C#, Go and TypeScript -----------------

# The cited three-part name, the decoy file that declares its last two parts under another
# namespace, package or module, the file that declares it, and the Symbol-index row after which
# a row is added when the document has none for the name.
DECOYS: dict[str, tuple[str, str, str, str | None]] = {
    "csharp": (
        "Refunds.RefundService.IssueRefund",
        "src/Legacy/OldRefundService.cs",
        "src/Refunds/RefundService.cs",
        None,
    ),
    "go": (
        "labels.PrintQueue.Flush",
        "src/spool/queue.go",
        "src/labels/queue.go",
        "| `labels.LabelPrinter.Print` |",
    ),
    "typescript": (
        "cart.Cart.add",
        "src/legacy/basket.ts",
        "src/cart.ts",
        None,
    ),
}


def set_index_row(document: Path, language: str, file: str) -> int:
    """Make the Symbol-index row of the decoy's name name `file`, editing the document's row or
    adding one after the row DECOYS names, never a second row; the row's line."""
    symbol, _decoy, right, after = DECOYS[language]
    if after is None:
        return edit_line(document, f"| `{symbol}` |", f"`{right}`", f"`{file}`")
    scenario = LANGUAGES[language].scenario
    row = f"| `{symbol}` | `{file}` | {scenario} | `external: a caller` | — |"
    lines = document.read_text(encoding="utf-8").splitlines()
    existing = [
        number
        for number, line in enumerate(lines, start=1)
        if line.startswith(f"| `{symbol}` |")
    ]
    if existing:
        number = existing[0]
        lines[number - 1] = row
    else:
        number = line_of(document, after) + 1
        lines.insert(number - 1, row)
    document.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return number


@pytest.mark.parametrize("language", list(DECOYS))
def test_a_three_part_name_cited_with_a_decoys_file_gets_the_file_finding_per_language(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None, language: str
) -> None:
    """multi-service-specs#TC-579 multi-service-specs#TC-580 multi-service-specs#TC-581: the
    control row names the declaring file and gets no such line; the decoy's file does."""
    installed, _project = installation
    facts = LANGUAGES[language]
    symbol, decoy, right, _after = DECOYS[language]
    repo = symbols_repo(tmp_path, facts.fixture)
    assert (repo / decoy).is_file() and (repo / right).is_file()
    document = repo / facts.document
    finding = f"indexed file '{decoy}' does not contain '{symbol}'"
    set_index_row(document, language, right)
    control = language_run(installed, repo, facts.document)
    assert finding not in control.stdout, control.stdout
    assert NOT_CHECKED not in control.stdout, control.stdout + control.stderr
    line = set_index_row(document, language, decoy)
    done = language_run(installed, repo, facts.document)
    assert (
        f"[symbols] {facts.document}:{line}: {finding}" in done.stdout.splitlines()
    ), done.stdout + done.stderr
    assert NOT_CHECKED not in done.stdout
    assert done.returncode == 1


# --- multi-service-specs#C-605: what the new modules import -----------------------------------

KIT_MODULES = (
    "spec_check.py",
    "brief_check.py",
    "spec_tables.py",
    "mermaid.py",
    "accepted_findings.py",
)


@pytest.mark.parametrize("module", [*KIT_MODULES, "code_index.py", "ts_symbols.py"])
def test_each_new_module_imports_only_what_it_may(module: str) -> None:
    """multi-service-specs#TC-608: the kit modules the standard library and the kit; the code
    index the standard library and its sibling scripts; the helper no sibling and nothing its
    inline metadata does not pin. A planted third-party import is named."""
    entry = next(s for s in load_manifest().skills if s.name == "flow-mapping")
    scripts = skill_dir(entry) / "scripts"
    siblings = {path.stem for path in scripts.glob("*.py")}
    if module in KIT_MODULES:
        source = (REPO_ROOT / "plugins/core/src/lemmi_ai_kit" / module).read_text(
            encoding="utf-8"
        )
        allowed: tuple[str, ...] = ("lemmi_ai_kit",)
    else:
        source = (scripts / module).read_text(encoding="utf-8")
        if module == "code_index.py":
            allowed = tuple(sorted(siblings - {"code_index"}))
        else:
            allowed = tuple(name.replace("-", "_") for name in inline_pins(source))
            assert allowed, "the helper pins no package"
            imported = {name.name for name in imported_names(source)}
            assert not imported & siblings, imported & siblings
    outsiders, count = non_standard_imports(source, allowed)
    assert count >= 1, f"no import read from {module}"
    assert outsiders == (), outsiders
    planted, planted_count = non_standard_imports("import packaging.version\n", allowed)
    assert planted_count == 1
    assert [name.name for name in planted] == ["packaging"]


# --- the cold read's fixes: multi-service-specs#CI-1 to multi-service-specs#CI-12 -----------


def write_files(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def test_a_uv_the_analysed_repository_holds_is_never_run(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#CI-4: the validator runs from the repository's root, so a `uv`
    planted there is reachable through the current folder (Windows) and a relative PATH entry
    (every system). The guard searches absolute PATH folders only: the plant never runs, and the
    run is NOT CHECKED for want of uv. The same plant in an absolute PATH folder runs (the
    control)."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")
    marker = tmp_path / "planted-uv-ran.txt"
    fake_uv(repo, marker_program(marker))
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", os.pathsep.join([str(empty), os.curdir]))
    done = language_run(installed, repo, CSHARP.document)
    assert not marker.exists(), "the uv planted in the analysed repository ran"
    flagged_for(done.stdout, "C#: uv not found")
    assert done.returncode == 2
    monkeypatch.setenv("PATH", str(repo))
    control = language_run(installed, repo, CSHARP.document)
    assert marker.is_file(), control.stdout + control.stderr
    assert control.returncode == 2


ENVIRONMENT_FILES = {
    "src/venv/Lib/site-packages/pkg/include/pkg.h": "int pkg(void);\n",
    "src/htmlcov/coverage_html.js": "function coverage() {}\n",
    "src/py311/pyvenv.cfg": "home = /usr/bin\n",
    "src/py311/include/greenlet/greenlet.h": "int greenlet(void);\n",
}


def test_environment_and_report_folders_add_no_unread_language(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#CI-5 (NFR-01): a virtual environment's C headers, under a folder
    named `venv` or under any folder holding `pyvenv.cfg`, and coverage.py's JavaScript leave a
    Python repository's runs as they were: a clean run prints nothing and a missing method is
    missing. The same header in a folder of the project's own makes C unread (the control)."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    write_files(repo, ENVIRONMENT_FILES)
    clean = validator_run(installed, repo, POST_ENTRY)
    assert (clean.returncode, clean.stdout) == (0, ""), clean.stdout + clean.stderr
    edit_line(
        repo / POST_ENTRY,
        "| LE-01 |",
        "`entries.LedgerEntry.post` |",
        "`entries.LedgerEntry.post` → `entries.LedgerEntry.void` |",
    )
    missing = validator_run(installed, repo, POST_ENTRY)
    assert "'entries.LedgerEntry.void' does not resolve" in missing.stdout, (
        missing.stdout
    )
    assert NOT_CHECKED not in missing.stdout
    assert missing.returncode == 1
    write_files(repo, {"src/native/pkg.h": "int pkg(void);\n"})
    control = validator_run(installed, repo, POST_ENTRY)
    lines = not_checked_lines(control.stdout)
    assert lines and all(line.endswith("(C: no parser)") for line in lines), (
        control.stdout
    )
    assert control.returncode == 2


def test_a_python_repository_citing_another_repositorys_code_file_keeps_its_output(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#CI-3 (NFR-01): with no C#, Go or TypeScript file under the code
    root, a mention of another repository's `.cs` file is prose, as it was before the other
    parsers; a file of this repository cited the same way still needs its Coverage row (the
    control)."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    document = repo / POST_ENTRY
    elsewhere = "billing/src/Billing/OrderEventsConsumer.cs"
    edit_line(
        document, "| LE-01 |", "holds`", f"holds; billing consumes it in {elsewhere}`"
    )
    done = validator_run(installed, repo, POST_ENTRY)
    assert (done.returncode, done.stdout) == (0, ""), done.stdout + done.stderr
    edit_line(
        document,
        "| LE-01 |",
        f"{elsewhere}`",
        f"{elsewhere} and src/archive/legacy_entries.py`",
    )
    control = validator_run(installed, repo, POST_ENTRY)
    expected = (
        "cited file 'src/archive/legacy_entries.py' is missing from Coverage "
        "(scenarios: LE-01)"
    )
    assert expected in control.stdout, control.stdout
    assert control.returncode == 1


CHECKOUT_DIAGRAM = (
    "\n## Diagrams\n\n"
    "```mermaid\n"
    "sequenceDiagram\n"
    "    participant Shopper\n"
    "    participant CartView\n"
    "    Shopper->>CartView: open\n"
    "```\n\n"
    "### Legend — checkout sequence\n\n"
    "| participant / node | symbol | file | scenarios |\n"
    "|---|---|---|---|\n"
    "| Shopper | `external: the shopper` | — | CK-01 |\n"
)


def test_a_run_limited_to_the_legend_check_cannot_pass_unread_code(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#CI-1: a diagram word that resolves nowhere while JavaScript is
    unread leaves the diagram and the legend check unsettled. Its one finding prints under
    `[diagram]` in a full run, as before, and under `[legends]` in a run limited to the legend
    check, which exits 2 instead of passing with a note."""
    installed, _project = installation
    repo = no_parser_copy(tmp_path)
    document = repo / CHECKOUT
    text = document.read_text(encoding="utf-8")
    document.write_text(text + CHECKOUT_DIAGRAM, encoding="utf-8", newline="\n")
    fence = line_of(document, "```mermaid")
    full = validator_run(installed, repo, CHECKOUT)
    assert any(
        line.startswith(f"[diagram] {CHECKOUT}:{fence}: NOT CHECKED ")
        and "CartView" in line
        for line in full.stdout.splitlines()
    ), full.stdout
    legends = validator_run(installed, repo, CHECKOUT, "--check", "legends")
    lines = not_checked_lines(legends.stdout)
    assert len(lines) == 1, legends.stdout
    assert lines[0].startswith(f"[legends] {CHECKOUT}:{fence}: NOT CHECKED "), lines
    assert "CartView" in lines[0] and lines[0].endswith("(JavaScript: no parser)")
    assert legends.returncode == 2


def test_a_run_limited_to_the_index_check_cannot_pass_an_unread_callable(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """multi-service-specs#CI-6: an indexed symbol with no caller declared is asked whether it
    is callable, which unread JavaScript leaves unsettled, so a run limited to the index check
    prints its NOT CHECKED line and exits 2. With a caller declared the rule asks nothing, and
    the same run keeps exit 0 and the note (the control)."""
    installed, _project = installation
    repo = no_parser_copy(tmp_path)
    declared = validator_run(installed, repo, CHECKOUT, "--check", "index")
    assert (declared.returncode, declared.stdout.splitlines()) == (
        0,
        ["note: not checked JavaScript: no parser"],
    ), declared.stdout + declared.stderr
    document = repo / CHECKOUT
    caller = "`external: the shop's checkout page`"
    row = edit_line(document, "| `cart.Cart.checkout` |", caller, "_none_")
    edit_line(
        document,
        f"| {caller} |",
        f"| {caller} | `cart.Cart.checkout` | `src/cart.js` | CK-01 |",
        "| _none_ | _none_ | _none_ | _none_ |",
    )
    done = validator_run(installed, repo, CHECKOUT, "--check", "index")
    assert done.stdout.splitlines() == [
        f"[index] {CHECKOUT}:{row}: NOT CHECKED cart.Cart.checkout "
        "(JavaScript: no parser)"
    ], done.stdout
    assert done.returncode == 2


REGISTER_POST_ENTRY = "tasks/BUG-register-flow-post-entry.md"
REGISTER_POST_ENTRY_TEXT = """# Risk register — flow post-entry

### R-post-entry-01 · a balance read before the entry is posted
- **Class:** risk
- **Severity:** Low
- **Symbol:** `LedgerEntry.balance` in `src/ledger/entries.py`
- **Observed:** scenario `LE-01` in `docs/flows/post-entry.md`. `code:` probe only.
- **Verdict:** confirmed.
- **Reconciled against:** none found by symbol grep.
- **Provenance:** confirmed (author)
- **No fix proposed.**
"""


def project_run(
    installed: Path, repo: Path, script: str, *args: str
) -> subprocess.CompletedProcess[str]:
    return script_run(
        installed / "scripts" / script,
        repo,
        *args,
        "--project-root",
        str(repo),
        "--code-root",
        "src",
    )


@pytest.mark.parametrize(
    ("script", "arguments"),
    [
        ("validate_register.py", (REGISTER_POST_ENTRY,)),
        ("generate_flow_projections.py", (POST_ENTRY, "--certify")),
    ],
    ids=["register", "generator"],
)
def test_languages_python_gives_the_register_validator_and_the_generator_their_old_output(
    installation: tuple[Path, Path],
    tmp_path: Path,
    script: str,
    arguments: tuple[str, ...],
) -> None:
    """multi-service-specs#CI-2: one JavaScript file in a Python repository makes each script
    name it unread, as the plan asks (the control: the register's informational Symbol line
    turns NOT CHECKED, the generator adds a note); `--languages python` gives the output it
    gives without the JavaScript file, the way back AGENTS.md asks of a check that ships."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    write_files(repo, {REGISTER_POST_ENTRY: REGISTER_POST_ENTRY_TEXT})
    before = project_run(installed, repo, script, *arguments)
    assert before.returncode in (0, 1), before.stdout + before.stderr
    write_files(repo, {"src/web/main.js": "export function start() {}\n"})
    unread = project_run(installed, repo, script, *arguments)
    assert "JavaScript: no parser" in unread.stdout, unread.stdout + unread.stderr
    assert unread.stdout != before.stdout
    back = project_run(installed, repo, script, *arguments, "--languages", "python")
    assert (back.returncode, back.stdout) == (before.returncode, before.stdout), (
        back.stdout + back.stderr
    )


def test_a_selection_other_than_python_alone_finds_the_languages_it_leaves_out(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None
) -> None:
    """multi-service-specs#CI-9: `--languages typescript` in the mixed repository leaves its
    Python and Java unread, so the symbols there are NOT CHECKED, never missing: Python is named
    as a parser not selected and Java as having none."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "mixed")
    done = language_run(installed, repo, MIXED, "--languages", "typescript")
    lines = not_checked_lines(done.stdout)
    assert lines, done.stdout
    reason = "(Java: no parser; Python: parser not selected)"
    assert all(line.endswith(reason) for line in lines), done.stdout
    assert "does not resolve" not in done.stdout
    assert done.returncode == 2


def test_mts_and_cts_files_are_read_as_typescript(
    installation: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper_ready: None,
) -> None:
    """multi-service-specs#CI-8: a method in an `.mts` file and one in a `.cts` file are
    located as one in a `.ts` file is (the control); a `.d.mts` declaration file is skipped as a
    `.d.ts` one is."""
    installed, _project = installation
    facts = LANGUAGES["typescript"]
    repo = symbols_repo(tmp_path, facts.fixture)
    write_files(
        repo,
        {
            "src/esm.mts": "export class EsmOnly {\n  run(): void {}\n}\n",
            "src/common.cts": "export class CommonOnly {\n  run(): void {}\n}\n",
            "src/types.d.mts": "export declare class DeclaredOnly {}\n",
        },
    )
    scripts = load_scripts(installed, monkeypatch)
    index = read_index(scripts, repo, facts.name)
    assert index.not_checked == []
    assert index.locate(facts.method) == [facts.method_place]
    assert index.locate("esm.EsmOnly.run") == [("src/esm.mts", 2, "method")]
    assert index.locate("common.CommonOnly.run") == [("src/common.cts", 2, "method")]
    assert not index.resolves("DeclaredOnly")


def test_a_relative_code_root_names_each_file_once(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#CI-11: the index walks its resolved root, so a file found under a
    relative `src` is named from the repository once, as under the absolute root (the
    control), not joined to the root a second time."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    code_index = load_code_index(installed, monkeypatch)
    absolute = code_index.CodeIndex.build(repo / "src", display_root=repo)
    expected = {"src/ledger/entries.py"}
    assert absolute.files_for("entries.LedgerEntry.post") == expected
    monkeypatch.chdir(repo)
    relative = code_index.CodeIndex.build(Path("src"), display_root=repo)
    assert relative.files_for("entries.LedgerEntry.post") == expected


def test_a_hop_before_a_paths_last_step_is_read_as_a_symbol(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TF-6: a `contract:` hop ends a path, where the edge leaves the
    repository; written before another step it is a token the path check and the index check
    each read, as any symbol is. At the path's end it resolves nothing (the clean document, the
    control)."""
    installed, _project = installation
    repo = repository_copy(tmp_path, "orders")
    scripts = load_scripts(installed, monkeypatch)
    assert validate_repository(scripts, repo, ORDER_PLACED) == []
    step = "`OrderPublisher.publish_order_placed`"
    hop = f"`{HOP}`"
    line = edit_line(
        repo / ORDER_PLACED, "| OP-01 |", f"{step} → {hop}", f"{hop} → {step}"
    )
    findings = validate_repository(scripts, repo, ORDER_PLACED)
    assert (
        "symbols",
        f"OP-01 path token '{HOP}' is not a qualified symbol",
        False,
    ) in at_line(findings, line), findings
    assert (
        "index",
        f"OP-01 path symbol '{HOP}' is missing from the symbol index",
        False,
    ) in at_line(findings, line), findings


HELPER_DOCUMENT = {
    "languages": ["csharp"],
    "files": [
        {
            "path": "Refunds/RefundService.cs",
            "language": "csharp",
            "declarations": [
                {"names": ["Refunds.RefundService"], "kind": "class", "line": 3}
            ],
        }
    ],
    "rejected": [],
}


def break_shape(document: dict[str, Any], rule: str) -> None:
    """Break one shape rule of the helper's document in place."""
    declaration = document["files"][0]["declarations"][0]
    if rule == "languages":  # languages it was not asked for
        document["languages"] = ["csharp", "go"]
    elif rule == "kind":  # a kind no parser emits
        declaration["kind"] = "widget"
    elif rule == "line":  # a line that is a boolean
        declaration["line"] = True
    else:  # a file listed twice
        document["files"].append(dict(document["files"][0]))


@pytest.mark.parametrize("rule", ["languages", "kind", "line", "path"])
def test_a_helper_document_outside_its_form_counts_for_nothing(
    installation: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, rule: str
) -> None:
    """multi-service-specs#TF-7: the helper's one JSON document counts only in its exact form;
    one shape rule broken makes nothing in it count. The document in its form is read (the
    control)."""
    installed, _project = installation
    code_index = load_code_index(installed, monkeypatch)
    good = json.loads(json.dumps(HELPER_DOCUMENT))
    read = code_index.helper_files(json.dumps(good).encode("utf-8"), ["csharp"])
    assert read is not None and list(read) == ["Refunds/RefundService.cs"]
    broken: dict[str, Any] = json.loads(json.dumps(HELPER_DOCUMENT))
    break_shape(broken, rule)
    assert (
        code_index.helper_files(json.dumps(broken).encode("utf-8"), ["csharp"]) is None
    )


def test_the_generator_cites_a_code_file_named_only_in_scenario_evidence(
    installation: tuple[Path, Path], tmp_path: Path, helper_ready: None
) -> None:
    """multi-service-specs#CI-3, the generator's side: in a C# repository a `.cs` file named only
    in a scenario's evidence is a cited file, so the projection refuses to emit a Coverage that
    leaves it out, as the validator asks for its row. The clean document's Coverage, which lists
    the file the Symbol index names, is the control."""
    installed, _project = installation
    repo = symbols_repo(tmp_path, "csharp")

    def coverage() -> subprocess.CompletedProcess[str]:
        return script_run(
            installed / "scripts/generate_flow_projections.py",
            repo,
            CSHARP.document,
            "--section",
            "coverage",
            "--project-root",
            str(repo),
            "--code-root",
            "src",
        )

    clean = coverage()
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert "| `src/Refunds/RefundService.cs` | RF-01 |" in clean.stdout, clean.stdout
    edit_line(
        repo / CSHARP.document,
        f"| {CSHARP.scenario} |",
        "issues the refund it is asked for`",
        "issues the refund it is asked for; src/Refunds/Refund.Amounts.cs sums it`",
    )
    refused = coverage()
    printed = refused.stdout + refused.stderr
    assert refused.returncode == 2, printed
    expected = "cited file 'src/Refunds/Refund.Amounts.cs' has no Coverage row"
    assert expected in printed, printed


def test_a_language_with_no_parser_under_bin_is_not_checked_never_missing(
    installation: tuple[Path, Path], tmp_path: Path
) -> None:
    """The fix read's F8: `bin/` holds a project's own scripts in Node, Ruby and PHP projects,
    so JavaScript there leaves a symbol NOT CHECKED, never missing; only environment, package
    and report folders are passed over (`test_environment_and_report_folders_add_no_unread_
    language` is the control of those)."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    write_files(repo, {"src/bin/run.js": "export function run() {}\n"})
    edit_line(
        repo / POST_ENTRY,
        "| LE-01 |",
        "`entries.LedgerEntry.post` |",
        "`entries.LedgerEntry.post` → `entries.LedgerEntry.void` |",
    )
    done = validator_run(installed, repo, POST_ENTRY)
    lines = not_checked_lines(done.stdout)
    assert lines and all(line.endswith("(JavaScript: no parser)") for line in lines), (
        done.stdout
    )
    assert "does not resolve" not in done.stdout
    assert done.returncode == 2


def test_a_helper_language_file_in_an_environment_starts_no_helper(
    installation: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fix read's F6: a package installed in a virtual environment may ship C# or
    TypeScript sources; they are not the project's code, so a Python repository starts no
    helper, needs no uv and prints what it printed before. The same C# file in a folder of the
    project's own is read (the control: with no uv it is named in a note)."""
    installed, _project = installation
    repo = symbols_copy(tmp_path, "python")
    write_files(
        repo,
        {
            "src/venv/Lib/site-packages/ansible/csharp/Basic.cs": "namespace A { class B {} }\n",
            "src/py311/pyvenv.cfg": "home = /usr/bin\n",
            "src/py311/lib/pkg/index.ts": "export class Pkg {}\n",
        },
    )
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    clean = validator_run(installed, repo, POST_ENTRY)
    assert (clean.returncode, clean.stdout) == (0, ""), clean.stdout + clean.stderr
    write_files(repo, {"src/native/Basic.cs": "namespace N { class B {} }\n"})
    control = validator_run(installed, repo, POST_ENTRY)
    assert control.stdout.splitlines() == ["note: not checked C#: uv not found"], (
        control.stdout + control.stderr
    )
    assert control.returncode == 0
