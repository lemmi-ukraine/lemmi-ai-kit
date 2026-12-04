# Brief: S3, billing moves to C1 v2

## Goal (one concern)
billing reads OrderPlaced as C1 v2 and issues invoices from it.
**Problem:** billing reads C1 v1, which orders removes once billing and shipping have moved.
**Value:** billing keeps issuing an invoice for each placed order after C1 v1 is gone.

## Context (so you don't re-explore the repo)
- Files: `billing/AGENTS.md` (the repository's rules)

## Service
- Repository: billing
- Team-map row: | billing | - | C# | billing/AGENTS.md | `dotnet test` | billing-api@v1 | orders-events@v1 |
- Team-map lookup: `uv run --no-project --directory "/opt/kit-core/src" python -B -m lemmi_ai_kit team-map --workspace "/srv/three-service" --service billing`
- Rules file: billing/AGENTS.md
- Contracts: produces C2@v1; consumes C1@v2 (changed)
- Contract tests: C1: orders/tests/contracts/c1/ (written by billing, shipping; run by orders)
- Write scope: billing/src/invoices/, billing/tests/invoices/, billing/.scratch/S3/ (scratch)
- Predecessor streams: S1
- Predecessor pull requests: orders#40 (publishes C1's contract test), orders#41 (adds C1 v2)
- Spec revision: three-service@3f2a91c

## Definition of done (self-checkable)
- billing's tests pass, and the C1 contract test passes against C1 v2.
