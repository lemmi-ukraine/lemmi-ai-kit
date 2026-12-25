# Team map

This file is the workspace's team map and overview. service-index writes it and keeps every value the team wrote in the table; no instruction file loads it: sessions read it on demand, or print a row with the kit's team-map command.

<!-- lemmi-ai-kit:begin team-map (service-index writes this block and keeps every value the team wrote) -->
## Team map

Spec location: the workspace folder, `.specs/`

| Service | Owner | Language | Rules file | Test command | Produces | Consumes |
|---|---|---|---|---|---|---|
| billing | payments-team | C# | billing/AGENTS.md | `dotnet test` | BillingApi@v1 | - |
| orders | - | Python | orders/AGENTS.md | `uv run pytest` | orders-api@v1 | - |
| portal | - | TypeScript | portal/AGENTS.md | `npm test` | portal-api@v3 | - |
| shipping | - | Go | shipping/AGENTS.md | `make test` | ShippingApi@v2 | - |
<!-- lemmi-ai-kit:end team-map -->

<!-- lemmi-ai-kit:begin workspace-overview (generated from the team map by service-index; edits are overwritten) -->
## Workspace overview
- **billing** (C#): produces BillingApi@v1, consumed by no service. Rules billing/AGENTS.md; tests `dotnet test`.
- **orders** (Python): produces orders-api@v1, consumed by no service. Rules orders/AGENTS.md; tests `uv run pytest`.
- **portal** (TypeScript): produces portal-api@v3, consumed by no service. Rules portal/AGENTS.md; tests `npm test`.
- **shipping** (Go): produces ShippingApi@v2, consumed by no service. Rules shipping/AGENTS.md; tests `make test`.
<!-- lemmi-ai-kit:end workspace-overview -->

<!-- lemmi-ai-kit:begin workspace-provenance (service-index writes this block; do not edit it. The kit's team-map command shows each service's freshness: the digests below say nothing about it when read here) -->
service billing
kit Language C#
kit Rules file billing/AGENTS.md
kit Test command `dotnet test`
kit Produces BillingApi@v1
file AGENTS.md sha256:c4672bb8b2617d80
file README.md sha256:0fe614db271fd971
file proto/billing.proto sha256:126a7e433e91a6b5
file src/Billing/Billing.csproj

service orders
kit Language Python
kit Rules file orders/AGENTS.md
kit Test command `uv run pytest`
kit Produces orders-api@v1
file AGENTS.md sha256:1a6293918883b7e3
file asyncapi.yaml
file clients/js/package.json sha256:017fedd863c0e23c
file openapi.yaml sha256:8c4577c0749c3ddb
file pyproject.toml
file schema.graphql

service portal
kit Language TypeScript
kit Rules file portal/AGENTS.md
kit Test command `npm test`
kit Produces portal-api@v3
file AGENTS.md sha256:c4672bb8b2617d80
file openapi.yaml sha256:eff8b90687c52edb
file package-lock.json
file package.json sha256:937fd71763a05c73
file tsconfig.json

service shipping
kit Language Go
kit Rules file shipping/AGENTS.md
kit Test command `make test`
kit Produces ShippingApi@v2
file AGENTS.md sha256:e61abc67edfe52bd
file Makefile sha256:ae320f64c7768235
file api/shipping.proto sha256:d1e08bc75100cf98
file asyncapi.yaml
file go.mod
<!-- lemmi-ai-kit:end workspace-provenance -->
