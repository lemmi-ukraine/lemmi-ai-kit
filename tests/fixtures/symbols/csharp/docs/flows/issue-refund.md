# Flow — Issue a refund (RF)

## Provenance

- **Flow / session:** RF · issuing one refund
- **Mapped at:** fixture state, 2026-12-01
- **Owned files (comment pass):** `src/Refunds/RefundService.cs`
- **Authority:** authoritative for issuing a refund
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| RF-01 | main | a caller issues a refund | `Refunds.RefundService.IssueRefund` | PASS | `code: src/Refunds/RefundService.cs issues the refund it is asked for` |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | RF-01 | _none_ | `code: src/Refunds/RefundService.cs declares one entry point` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `Refunds.RefundService.IssueRefund` | `src/Refunds/RefundService.cs` | RF-01 | `external: the refund's caller` | INV-01 |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `Refunds.RefundService` | one refund should be issued once | a second call refunds the order twice |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `external: the refund's caller` | `Refunds.RefundService.IssueRefund` | `src/Refunds/RefundService.cs` | RF-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/Refunds/RefundService.cs` | RF-01 | read in full; declares the service and its refund method |

- **Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0.
