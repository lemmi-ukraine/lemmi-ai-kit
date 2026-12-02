# Tasks: order-events-v2

## Task List

### Task 1: Agree C1 v2 and publish its consumer-driven contract test

- **Size**: S
- **Depends on**: None
- **Files to modify**: `orders/tests/contracts/c1/`
- **Acceptance criteria**:
  - [x] The contract test that billing and shipping write for C1 v2 runs in orders.
- **Test requirements**: the C1 contract test passes against C1 v2.
- **Status**: [x] Done
- **Repository:** orders
- **Write scope:** orders/tests/contracts/c1/, orders/.scratch/S1/ (scratch)
- **Contracts:** produces C1@v2; consumes none; changes C1
- **Stream:** S1

### Task 2: Add C1 v2 to the events orders publishes

- **Size**: M
- **Depends on**: Task 1
- **Files to modify**: `orders/src/events/`
- **Acceptance criteria**:
  - [ ] orders publishes OrderPlaced as C1 v1 and as C1 v2.
- **Test requirements**: the C1 contract test passes against the published v2 event.
- **Status**: [ ] Not started
- **Repository:** orders
- **Write scope:** orders/src/events/, orders/.scratch/S2/ (scratch)
- **Contracts:** produces C1@v2; consumes none; changes C1
- **Stream:** S2

### Task 3: Move billing's invoices to C1 v2

- **Size**: M
- **Depends on**: Task 1
- **Files to modify**: `billing/src/invoices/`, `billing/tests/invoices/`
- **Acceptance criteria**:
  - [ ] billing issues an invoice for each C1 v2 OrderPlaced event.
- **Test requirements**: billing's invoice tests read C1 v2 events.
- **Status**: [ ] Not started
- **Repository:** billing
- **Write scope:** billing/src/invoices/, billing/tests/invoices/, billing/.scratch/S3/ (scratch)
- **Contracts:** produces C2@v1; consumes C1@v2; changes none
- **Stream:** S3

### Task 4: Move shipping's labels to C1 v2

- **Size**: M
- **Depends on**: Task 1
- **Files to modify**: `shipping/src/labels/`, `shipping/tests/labels/`
- **Acceptance criteria**:
  - [ ] shipping prints a label for each C1 v2 OrderPlaced event.
- **Test requirements**: shipping's label tests read C1 v2 events.
- **Status**: [ ] Not started
- **Repository:** shipping
- **Write scope:** shipping/src/labels/, shipping/tests/labels/, shipping/.scratch/S4/ (scratch)
- **Contracts:** produces none; consumes C1@v2, C2@v1; changes none
- **Stream:** S4

### Task 5: Remove C1 v1 from the events orders publishes

- **Size**: S
- **Depends on**: Task 3, Task 4
- **Files to modify**: `orders/src/events/`
- **Acceptance criteria**:
  - [ ] orders publishes OrderPlaced as C1 v2 alone.
- **Test requirements**: the C1 contract test passes with C1 v1 gone.
- **Status**: [ ] Not started
- **Repository:** orders
- **Write scope:** orders/src/events/, orders/.scratch/S2/ (scratch)
- **Contracts:** produces C1@v2; consumes none; changes C1
- **Stream:** S2

## Streams

| Stream | Owner session | State | Predecessors |
|---|---|---|---|
| S1 | session-contract | done | none |
| S2 | session-orders | not started | S1 |
| S3 | session-billing | not started | S1 |
| S4 | session-shipping | not started | S1 |

## Merge and deploy order

| Step | Pull request | Repository | Stream | Contract action | Waits for |
|---|---|---|---|---|---|
| 1 | orders#40 | orders | S1 | none | none |
| 2 | orders#41 | orders | S2 | add C1@v2 | orders#40 |
| 3 | billing#17 | billing | S3 | move C1@v2 | orders#41 |
| 4 | shipping#23 | shipping | S4 | move C1@v2 | orders#41 |
| 5 | orders#42 | orders | S2 | remove C1@v1 | billing#17, shipping#23 |
