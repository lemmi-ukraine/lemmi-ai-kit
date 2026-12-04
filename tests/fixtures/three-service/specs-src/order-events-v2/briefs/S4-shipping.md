# Brief: S4, shipping moves to C1 v2

## Goal (one concern)
shipping reads OrderPlaced as C1 v2 and prints labels from it.
**Problem:** shipping reads C1 v1, which orders removes once billing and shipping have moved.
**Value:** shipping keeps printing a label for each placed order after C1 v1 is gone.

## Context (so you don't re-explore the repo)
- Files: `shipping/AGENTS.md` (the repository's rules)

## Service
- Repository: shipping
- Team-map row: | shipping | team-shipping | Go | shipping/AGENTS.md | `go test ./...` | - | orders-events@v1, billing-api@v1 |
- Team-map lookup: `uv run --no-project --directory "/opt/kit-core/src" python -B -m lemmi_ai_kit team-map --workspace "/srv/three-service" --service shipping`
- Rules file: shipping/AGENTS.md
- Contracts: produces none; consumes C1@v2 (changed), C2@v1
- Contract tests: C1: orders/tests/contracts/c1/ (written by billing, shipping; run by orders)
- Write scope: shipping/src/labels/, shipping/tests/labels/, shipping/.scratch/S4/ (scratch)
- Predecessor streams: S1
- Predecessor pull requests: orders#40 (publishes C1's contract test), orders#41 (adds C1 v2)
- Spec revision: three-service@3f2a91c

## Definition of done (self-checkable)
- shipping's tests pass, and the C1 contract test passes against C1 v2.
