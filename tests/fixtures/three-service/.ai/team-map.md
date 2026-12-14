# Team map

This file is the workspace's team map and overview. service-index writes it and keeps every value the team wrote in the table; no instruction file loads it: sessions read it on demand, or print a row with the kit's team-map command.

<!-- lemmi-ai-kit:begin team-map (service-index writes this block and keeps every value the team wrote) -->
## Team map

Spec location: the workspace folder, `.specs/`

| Service | Owner | Language | Rules file | Test command | Produces | Consumes |
|---|---|---|---|---|---|---|
| orders | team-orders | Python | orders/AGENTS.md | `uv run pytest` | orders-events@v1 | - |
| billing | - | C# | billing/AGENTS.md | `dotnet test` | billing-api@v1 | orders-events@v1 |
| shipping | team-shipping | Go | shipping/AGENTS.md | `go test ./...` | - | orders-events@v1, billing-api@v1 |
| payments | team-payments | Python | payments/AGENTS.md | `uv run pytest` | payments-api@v1 | - |
<!-- lemmi-ai-kit:end team-map -->

<!-- lemmi-ai-kit:begin workspace-overview (generated from the team map by service-index; edits are overwritten) -->
## Workspace overview
- **orders** (Python): produces orders-events@v1, consumed by billing, shipping. Rules orders/AGENTS.md; tests `uv run pytest`.
- **billing** (C#): produces billing-api@v1, consumed by shipping. Rules billing/AGENTS.md; tests `dotnet test`.
- **shipping** (Go): produces no interface. Rules shipping/AGENTS.md; tests `go test ./...`.
- **payments** (Python): produces payments-api@v1, consumed by no service. Rules payments/AGENTS.md; tests `uv run pytest`.
<!-- lemmi-ai-kit:end workspace-overview -->

<!-- lemmi-ai-kit:begin workspace-provenance (service-index writes this block; do not edit it. The kit's team-map command shows each service's freshness: the digests below say nothing about it when read here) -->
service billing
kit Language C#
kit Rules file billing/AGENTS.md
file AGENTS.md sha256:c4672bb8b2617d80
file billing.csproj

service orders
kit Language Python
kit Rules file orders/AGENTS.md
file AGENTS.md sha256:c4672bb8b2617d80
file pyproject.toml

service payments
kit Rules file payments/AGENTS.md
file AGENTS.md sha256:c4672bb8b2617d80

service shipping
kit Rules file shipping/AGENTS.md
file AGENTS.md sha256:c4672bb8b2617d80
<!-- lemmi-ai-kit:end workspace-provenance -->
