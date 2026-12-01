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
- a toy parser handed to `validate()` is used by the unchanged checks, each of the interface's two
  exceptions enters `not_checked`, and a finding is flagged only where the index answered no;
- a rejected Python file is named NOT CHECKED, or in a note when no finding needed it;
- a repository whose source files are all Python prints what the unchanged validator printed:
  the goldens under `tests/fixtures/symbols/nfr01-golden/` were captured before any flow-mapping
  script changed;
- the register validator's line-cite pattern, the code index's copy of the service indexer's
  Language sources, and the Python fixture's same-name decoy.

Every check is fired at a planted positive: a document copy, a toy parser, a rejected file, an
unparsed language's file, or a copy of the language table with one row dropped. Scripts run from
an installed copy in `tmp_path`, the way `tests/test_flow_mapping.py` installs the skill, as a
subprocess or loaded in-process by path with bytecode writing off.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from test_flow_mapping import line_of, run
from test_spec_check import THREE_SERVICE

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


# --- the installed copy and its scripts ------------------------------------------------------


@pytest.fixture
def installation(tmp_path: Path) -> tuple[Path, Path]:
    """The skill installed as `tests/test_flow_mapping.py` installs it, which is how the goldens
    were captured: the skill and probe_checker copied into `tmp_path`, the probe project beside."""
    entry = next(s for s in load_manifest().skills if s.name == "flow-mapping")
    source = skill_dir(entry)
    installed = tmp_path / "plugin cache/core/skills/flow-mapping"
    shutil.copytree(source, installed)
    checker = source.parent / "post-task-review/scripts/probe_checker.py"
    destination = installed.parent / "post-task-review/scripts/probe_checker.py"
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
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    return _load(
        installed / "scripts/code_index.py", "code_index_under_test", monkeypatch
    )


def validator_run(
    installed: Path, repo: Path, document: str, *args: str
) -> subprocess.CompletedProcess[str]:
    """The validator on `document`, as the goldens ran it: from the project, code root `src`."""
    return run(
        installed / VALIDATOR,
        repo,
        document,
        "--project-root",
        str(repo),
        "--code-root",
        "src",
        *args,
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
