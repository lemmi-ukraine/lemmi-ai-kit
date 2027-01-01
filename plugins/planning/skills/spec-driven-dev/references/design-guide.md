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

When the design adds or changes an entry point (the lines on routes, schemas and rate limits are for an endpoint alone;
a project whose `.ai/templates/design.md` still has the column `Auth Required` takes the table from
`${KIT_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/ai/templates/design.md`):

- [ ] Route follows RESTful conventions and existing URL patterns
- [ ] Request/response schemas defined as separate typed models, as the project's conventions require (example: Pydantic models, one class per file)
- [ ] `Who may call it` names the sign-in of an endpoint (JWT, internal JWT, or public) and whose records the caller
      reaches; of a command, the account or the timer that starts it; of a function, the code that calls it
- [ ] `Refuses` names each case with its answer and the scenario that holds it (and the shared exception behind it, where
      the project has them). A case that no scenario holds goes into the requirements first, with its `CH-` row once they
      are approved: tests are planned from the ids there, so one that stands only here gets none
- [ ] No filter in front of a refusal shuts it out: a route that looks a loan up among the open ones can never answer
      "this loan was returned"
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

The spec's Documentation Impact section, in `design.md` or in a Medium `spec.md`, lists every project doc this change updates, one row each, so that each update becomes a task or an acceptance criterion of the code task. `references/human-docs.md` in the `post-task-review` skill says how to find the rows and fill the table.

## Risk Assessment Template

Identify at least one risk per design. Use this structure:

| Id | Risk | Likelihood | Impact | Mitigation | Covered by |
|----|------|-----------|--------|------------|------------|
| R-01 | External API rate limits hit during peak usage | Medium | High | Implement retry with backoff; add circuit breaker | automated: the retry case and the open-breaker case; observability: a rate-limit alert |
| R-02 | Migration takes too long on production data | Low | High | Test migration on production-sized dataset first | manual: the rehearsal on a production-sized copy, run before release |
| R-03 | WebSocket connection drops during long operation | Medium | Medium | Implement reconnect logic with state recovery | accepted-unverified: forcing a drop mid-operation needs a fault injector the project does not have, and a failed resume costs the user one retry |
| R-04 | Taken for granted: the partner's file, which nobody has seen yet, names each customer by the shop's number. `match_orders()` joins on it: if the numbers are the partner's own, orders are booked on strangers | Medium | High | Before task 1, compare number and name of each line of the first file with the shop's list; the import stops where they differ | automated: a file with one customer's number and another's name stops the import and books nothing |

Give every risk an id, `R-01`, `R-02` and so on. The risk table is the one place an R- id is defined,
and the overview's Main risks cites it from there, so never renumber or reuse one.

Fill `Covered by` for every risk with the check that would show its mitigation failing: one or more
of test-planner's four methods (Step 5: `automated`, `observability`,
`manual`, `accepted-unverified`), each
followed by what it checks, or, for `accepted-unverified`, why the risk is accepted. Name a check by
what it does, never by a `TC-` id alone: a Large spec's verification plan is written after its design
is approved, and writing its ids back into the design is a change after approval. An accepted risk
here is a design decision, not a release waiver: release-readiness counts `accepted-unverified` only
through a waiver read from the project's waiver store, or a no-test label read as one, never through
a spec's text. A cell such as `automated: unit tests` names no check: say what the check would show
failing. No later step yet reconciles a named check with the verification plan.

Put every mitigation that changes shipped wording into the approved text itself, and check each risk
row against the diff, because nothing else compares the two. One row said that a command with no
subject yet is marked "not run"; the approved text lacked it, and only the patch review noticed.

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

## Examples and Stored Meanings

- Make every example of what a command or writer outputs by running the real producer, or the
  nearest shipped one, on a fixture, and name the command beside it: one design's example, composed
  from its format table, held 9 of 15 records that no source declares. An example checked only
  against the table it came from cannot fail, so the fresh-reader brief says to regenerate each
  example before judging it.
- When a decision changes what a stored field means, grep its name and list every reader in the
  same step, decide the rule over the whole item (every task, every ledger), and add the partition
  test (the parts sum to the whole; each item has one owner) before a reader sees it: one changed
  date meaning took five fix rounds, each finding one more reader.
