# Brief: S1, the contract-first stream in orders

## Goal (one concern)
orders and its consumers agree C1 v2, and orders publishes C1's consumer-driven contract test.
**Problem:** billing and shipping cannot move to C1 v2 before a test holds its shape.
**Value:** every stream that produces or consumes C1 v2 builds against one agreed test.

## Context (so you don't re-explore the repo)
- Files: `orders/AGENTS.md` (the repository's rules)

## Service
- Repository: orders
- Team-map row: | orders | team-orders | Python | orders/AGENTS.md | `uv run pytest` | orders-events@v1 | - |
- Team-map lookup: `uv run --no-project --directory "/opt/kit-core/src" python -B -m lemmi_ai_kit team-map --workspace "/srv/three-service" --service orders`
- Rules file: orders/AGENTS.md
- Contracts: produces C1@v2 (changed); consumes none
- Contract tests: C1: orders/tests/contracts/c1/ (published by S1) (written by billing, shipping; run by orders)
- Write scope: orders/tests/contracts/c1/, orders/.scratch/S1/ (scratch)
- Predecessor streams: none
- Predecessor pull requests: none
- Spec revision: three-service@3f2a91c

## Definition of done (self-checkable)
- The C1 contract test sits under orders/tests/contracts/c1/ and passes against C1 v2.
