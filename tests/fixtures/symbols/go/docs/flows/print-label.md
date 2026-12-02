# Flow — Print a label (LB)

## Provenance

- **Flow / session:** LB · printing one label
- **Mapped at:** fixture state, 2026-12-01
- **Owned files (comment pass):** `src/labels/label.go`, `src/labels/print.go`
- **Authority:** authoritative for printing a label
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| LB-01 | main | a caller prints a label | `labels.LabelPrinter.Print` | PASS | `code: src/labels/print.go prints with the printer src/labels/label.go declares` |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | LB-01 | _none_ | `code: src/labels/print.go declares one entry point` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `labels.LabelPrinter.Print` | `src/labels/print.go` | LB-01 | `external: the label's caller` | INV-01 |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `labels.LabelPrinter` | one label should be printed once | a second call prints the label twice |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `external: the label's caller` | `labels.LabelPrinter.Print` | `src/labels/print.go` | LB-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/labels/label.go` | LB-01 | read in full; declares the printer and its constructor |
| `src/labels/print.go` | LB-01 | read in full; declares the print method |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0
