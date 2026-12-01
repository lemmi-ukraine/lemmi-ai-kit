# Design Writing Guide

## Designing Within the Project's Architecture Conventions

All new components must follow the project's architecture conventions: the layout, layering and
import rules that its AGENTS.md and installed convention skills state. Where the project states
none, name the structure the design follows.

Example, for a Python backend laid out as vertical slices (the project's own conventions replace it):
- Feature code lives in `backend/app/features/{feature_name}/`
- Layer flow: API → Service → Storage (never reverse)
- No cross-feature imports — use internal APIs or shared core modules
- One class per file, file name matches class name in snake_case

## Data Model Design Checklist

When the design involves database changes:

- [ ] New entities defined with all required fields and types
- [ ] Relationships to existing entities identified (foreign keys, one-to-many, etc.)
- [ ] Indexes identified for common query patterns
- [ ] Enums placed where the project's architecture conventions put them (example: `storage/enums/` for persisted, `services/enums/` for business-only)
- [ ] Migration strategy defined (additive preferred over destructive)
- [ ] Backward compatibility considered (can the migration run while the old code is still serving?)

## API Design Checklist

When the design involves new endpoints:

- [ ] Route follows RESTful conventions and existing URL patterns
- [ ] Request/response schemas defined as separate typed models, as the project's conventions require (example: Pydantic models, one class per file)
- [ ] Authentication requirement specified (JWT, internal JWT, or public)
- [ ] Error responses defined (which shared exceptions for which conditions)
- [ ] Rate limiting or usage limit considerations noted
- [ ] Route registered where the project's architecture conventions put routes (example: the feature's `routes.py`, included via `backend/app/api/api.py`)

## Integration Point Assessment

When the design touches multiple features or external services:

- [ ] Communication method defined (internal HTTP API with JWT, shared core module, or events)
- [ ] Failure modes identified for each integration point
- [ ] Timeout and retry strategy defined
- [ ] Data contracts (DTOs/schemas) defined at the boundary
- [ ] Impact on existing features assessed (will this change break anything?)

## Documentation Impact

The spec's Documentation Impact section, in `design.md` or in a Medium `spec.md`, lists every project doc this change updates, one row each, so that each update becomes a task or an acceptance criterion of the code task. [human-docs.md](human-docs.md) says how to find the rows and fill the table.

## Risk Assessment Template

Identify at least one risk per design. Use this structure:

| Id | Risk | Likelihood | Impact | Mitigation |
|----|------|-----------|--------|------------|
| R-01 | External API rate limits hit during peak usage | Medium | High | Implement retry with backoff; add circuit breaker |
| R-02 | Migration takes too long on production data | Low | High | Test migration on production-sized dataset first |
| R-03 | WebSocket connection drops during long operation | Medium | Medium | Implement reconnect logic with state recovery |

Give every risk an id, `R-01`, `R-02` and so on. The risk table is the one place an R- id is defined,
and the overview's Main risks cites it from there, so never renumber or reuse one.

### Common Risks (examples from a realtime AI backend; the project's own risk list replaces them)

- AI provider API latency spikes or rate limits
- PostgreSQL connection pool exhaustion under concurrent WebSocket sessions
- Payloads (e.g., audio data) exceeding expected sizes
- Race conditions in concurrent session state updates
- Migration conflicts when multiple branches modify the schema (example: Alembic revision heads)

## Recording a Verification Command

A design or spec that lists the command which re-checks each claim has to survive being copied. A
markdown table cell must escape every pipe as `\|`, so a command stored in a cell does not
reproduce: copied raw into `grep -E`, the escaped form reads `\|` as a literal pipe and finds
nothing, and a form with the backslashes dropped can be another pattern again (a leading `^|` is an
alternation whose first branch matches every line). Neither reading fails loudly.

- Put any command that contains a pipe in a fenced block under the table and cite it by the row's
  id. Repeated `-e` patterns replace an alternation and need no pipe there, but a pipe that must
  stay literal still needs the fence: stored in a cell as `\|`, plain GNU `grep` reads it as an
  alternation.
- Re-run every recorded command from the raw text of the file, never from the rendered view.
