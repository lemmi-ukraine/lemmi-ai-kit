# Design: order-events-v2

orders publishes OrderPlaced as C1 v2, billing and shipping move to it, and orders removes C1 v1
once both have moved. payments is part of the workspace and untouched by this change.

## Service dependency graph

| Service | Role | Wave |
|---|---|---|
| orders | touched | 1 |
| billing | touched | 2 |
| shipping | touched | 2 |

```mermaid
flowchart LR
  orders -->|C1 v2| billing
  orders -->|C1 v2| shipping
  billing -.->|C2 v1| shipping
```

## Contract table

| Id | Kind | Producer | Consumers | Version from | Version to | Backward compatible | Migration steps | Contract test |
|---|---|---|---|---|---|---|---|---|
| C1 | event | orders | billing, shipping | v1 | v2 | no | expand: orders; migrate: billing, shipping; contract: orders | consumer-driven test at orders/tests/contracts/c1/ (published by S1); written by billing, shipping; run by orders |
| C2 | HTTP API | billing | shipping | v1 | v1 | yes | - | provider test at billing/tests/contracts/c2/; written by shipping; run by billing |

## Cross-service flows

### Flow: order placed

**Before**

```mermaid
sequenceDiagram
  participant customer
  participant orders
  participant billing
  participant shipping
  customer->>orders: place order
  orders->>billing: C1 v1 OrderPlaced
  orders->>shipping: C1 v1 OrderPlaced
  shipping->>billing: C2 v1 GetInvoice
```

**After**

```mermaid
sequenceDiagram
  participant customer
  participant orders
  participant billing
  participant shipping
  customer->>orders: place order
  orders->>billing: C1 v2 OrderPlaced
  orders->>shipping: C1 v2 OrderPlaced
  shipping->>billing: C2 v1 GetInvoice
```
