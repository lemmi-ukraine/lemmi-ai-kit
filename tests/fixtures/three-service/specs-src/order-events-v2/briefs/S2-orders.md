# Brief: S2, orders publishes C1 v2 and later removes C1 v1

## Goal (one concern)
orders publishes OrderPlaced as C1 v2, then removes C1 v1 once billing and shipping have moved.
**Problem:** orders publishes C1 v1 alone, which lacks the fields billing and shipping need.
**Value:** billing and shipping read C1 v2 from orders, and C1 v1 leaves the workspace.

## Context (so you don't re-explore the repo)
- Files: `orders/AGENTS.md` (the repository's rules)

## Service
- Repository: orders
- Team-map row: | orders | team-orders | Python | orders/AGENTS.md | `uv run pytest` | orders-events@v1 | - |
- Team-map lookup: `uv run --no-project --directory "/opt/kit-core/src" python -B -m lemmi_ai_kit team-map --workspace "/srv/three-service" --service orders`
- Rules file: orders/AGENTS.md
- Contracts: produces C1@v2 (changed); consumes none
- Contract tests: C1: orders/tests/contracts/c1/ (written by billing, shipping; run by orders)
- Write scope: orders/src/events/, orders/.scratch/S2/ (scratch)
- Predecessor streams: S1
- Predecessor pull requests: orders#40 (publishes C1's contract test)
- Spec revision: three-service@3f2a91c

## Definition of done (self-checkable)
- The C1 contract test passes against the event orders publishes.
