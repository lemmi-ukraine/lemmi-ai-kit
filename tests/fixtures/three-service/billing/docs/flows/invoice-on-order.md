# Flow — Invoice on order (IV)

## Provenance

- **Flow / session:** IV · the order-events-v2 change
- **Mapped at:** fixture state, 2026-11-30
- **Owned files (comment pass):** `src/Billing/OrderEventsConsumer.cs`, `src/Billing/InvoiceService.cs`
- **Authority:** authoritative for billing's side of the flow; orders' side is mapped in orders' own flow document
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| IV-01 | main | orders publishes OrderPlaced as C1 v2 | `OrderEventsConsumer.Handle` → `InvoiceService.IssueInvoice` | PASS | `code: src/Billing/OrderEventsConsumer.cs hands the order id to InvoiceService.IssueInvoice` |

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | IV-01 | _none_ | `code: src/Billing/OrderEventsConsumer.cs handles each C1 v2 event it receives` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `OrderEventsConsumer.Handle` | `src/Billing/OrderEventsConsumer.cs` | IV-01 | `contract: C1 v2 -> billing` | — |
| `InvoiceService.IssueInvoice` | `src/Billing/InvoiceService.cs` | IV-01 | `OrderEventsConsumer.Handle` | INV-01 |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `InvoiceService.IssueInvoice` | one call should issue one invoice for the order id it receives | a redelivered event issues a second invoice for one order |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `contract: C1 v2 -> billing` | `OrderEventsConsumer.Handle` | `src/Billing/OrderEventsConsumer.cs` | IV-01 |
| `OrderEventsConsumer.Handle` | `InvoiceService.IssueInvoice` | `src/Billing/OrderEventsConsumer.cs` | IV-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/Billing/OrderEventsConsumer.cs` | IV-01 | read in full; receives the event and calls the invoice service |
| `src/Billing/InvoiceService.cs` | IV-01 | read in full; issues the invoice |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0
