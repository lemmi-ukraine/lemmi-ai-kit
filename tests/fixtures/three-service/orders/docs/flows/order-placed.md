# Flow — Order placed (OP)

## Provenance

- **Flow / session:** OP · the order-events-v2 change
- **Mapped at:** fixture state, 2026-11-30
- **Owned files (comment pass):** `src/orders/service.py`, `src/orders/publisher.py`
- **Authority:** authoritative for orders' side of the flow; billing's side is mapped in billing's own flow document
- **Evidence sources:** code was available; tests, logs and event capture were not

## Scenarios

| # | class | trigger | path | verdict | evidence |
|---|---|---|---|---|---|
| OP-01 | main | a customer places an order | `OrderService.place_order` → `OrderPublisher.publish_order_placed` → `contract: C1 v2 -> billing` | PASS | `code: src/orders/service.py stores the order, then hands its id to the publisher` |

### OP-01 — a customer places an order

**Precondition:** the customer's order reached `OrderService.place_order`.

| # | symbol | does | on failure |
|---|---|---|---|
| 1 | `OrderService.place_order` | stores the order id and hands it to the publisher | the caller receives the error and the order stays unpublished |
| 2 | `OrderPublisher.publish_order_placed` | sends OrderPlaced as C1 v2 | the order is stored and unpublished |
| 3 | `contract: C1 v2 -> billing` | carries the event into billing's own flow | — |

**Outcome:** PASS.

## Cross-flow scenarios

_none_

## Runtime applicability

| profile | effective switches | reachable scenarios | unreachable scenarios | evidence |
|---|---|---|---|---|
| fixture | _none_ | OP-01 | _none_ | `code: src/orders/publisher.py sends each placed order as C1 v2` |

## Symbol index

| symbol | file | scenarios | called by | invariants |
|---|---|---|---|---|
| `OrderService.place_order` | `src/orders/service.py` | OP-01 | `external: the customer's order request` | — |
| `OrderPublisher.publish_order_placed` | `src/orders/publisher.py` | OP-01 | `OrderService.place_order` | INV-01 |

## Invariants

| # | symbol | constraint | breaks if violated |
|---|---|---|---|
| INV-01 | `OrderPublisher.publish_order_placed` | the event should carry the version C1 v2 that billing and shipping read | billing and shipping drop the event and issue neither invoice nor label |

## Call graph

| caller | callee | site | scenarios |
|---|---|---|---|
| `external: the customer's order request` | `OrderService.place_order` | `src/orders/service.py` | OP-01 |
| `OrderService.place_order` | `OrderPublisher.publish_order_placed` | `src/orders/service.py` | OP-01 |
| `OrderPublisher.publish_order_placed` | `contract: C1 v2 -> billing` | `src/orders/publisher.py` | OP-01 |

## Coverage

| file | scenarios | coverage note |
|---|---|---|
| `src/orders/service.py` | OP-01 | read in full; stores the order and calls the publisher |
| `src/orders/publisher.py` | OP-01 | read in full; sends the event as C1 v2 |

**Verdict distribution:** PASS 1 · UNKNOWN 0 · FAIL 0

## Diagrams

```mermaid
sequenceDiagram
    participant orders
    participant billing
    orders->>billing: C1 v2
```

### Legend — order placed

| participant / node | symbol | file | scenarios |
|---|---|---|---|
| orders | `OrderPublisher.publish_order_placed` | `src/orders/publisher.py` | OP-01 |
| billing | `contract: C1 v2 -> billing` | — | OP-01 |
