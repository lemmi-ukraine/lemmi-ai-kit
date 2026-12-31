# Test Plan: {task-name}

> Replace all `{placeholders}` with actual content. Delete instructional comments after filling in.
>
> **Section guide**:
> - `Source Documents` and `Test Conditions and Cases` — **Medium tasks only**. Large tasks keep
>   both in `test-cases.md` and link to it; delete the inline blocks below.
> - `Ownership` column — omit entirely unless distinct parties write the tests at different levels.
>   A column filled with the same name throughout is ceremony.
> - `Style` column and census line — omit unless a level has more than one test form. One form per
>   level: leave both out.
> - All other sections are mandatory.
>
> **Vocabulary**: a *test scenario* here means an execution sequence — a test script or procedure
> that runs several cases in order. It sits **downstream** of the test case, not above it.
>
> **Lifetime**: this is a build-time artifact. When the work ships the tests become the truth, and
> it is kept or deleted with the spec, as the team records. Do not maintain it afterwards.

## Source Documents

<!-- MEDIUM TASKS ONLY; Large tasks keep this table in test-cases.md. Read status: fully read;
     partly read (name what was skipped); not opened; relayed by a person. An agreement made in a
     call or chat is a source in its own right: one row, with who agreed it (by role), when, and
     who relayed it; it is also written back to the ticket tracker. -->

| Document | Version / date read | Read status | Notes |
|----------|---------------------|-------------|-------|
| `spec.md` | {date} | {fully read \| partly read: {what was skipped}} | Risk scores taken from its Risk Assessment table |
| verbal: {who, by role}, {date} | — | relayed by {whom} | {what was agreed}; written back to the ticket tracker by {whom} |

## Scope

### In Test Scope

- {What this plan covers — features, flows, layers}

### Affected Area

<!-- A forecast; before the work is called done the area is taken again from the real diff. How to
     find it and what widens it: `references/tests-by-area.md` in the post-task-review skill. -->

| What changes | Who depends on it | Existing tests that reach it | Before "done" |
|--------------|-------------------|------------------------------|---------------|
| {file, table, interface, setting} | {its users and their users; a service in another repository by name} | {test files, or the command that finds them} | {these tests here, the rest in CI by {check} \| the whole suite here once: {no CI runs it \| the change reaches everything}} |

### Out of Test Scope

- {Excluded area} — {why: covered by {id}, accepted risk, or belongs to another spec}

## Test Levels

<!-- The project's own testing conventions come first: use its level names verbatim, so the plan
     and the suite agree. Where a language pack ships a test-type decision table, read the pack's
     testing conventions reference too; it applies only where it matches the code under test: one
     written for another language never overrides the project's own conventions. -->

| Level | What it proves here | Case count | Harness / base class | Ownership |
|-------|--------------------|-----------|----------------------|-----------|
| {level} | {the assertions this level owns in this feature} | {N} | {base class, decorator, or runner the project requires} | {omit column if one party} |

<!-- Every case has exactly ONE owning level. A case at two levels is duplication unless it is a
     deliberate smoke case or a contract pinned on both sides — and then it says so. -->

<!-- Only where a level has more than one test form; otherwise leave out both lines below. The
     census comes from a listing command run now, not from memory. -->

- **Census**: {feature}: {N} {form}, {N} {form}; {sibling area}: {...}; {sibling area}: {...}
- **Placement rule**: {one sentence — a case goes in the form the repository already uses for that
  kind of flow, read from the census, unless the case says why not}

## Test Conditions and Cases

<!-- MEDIUM TASKS: fill in inline, using the same structure as `.ai/templates/test-cases.md`
     (condition heading with source id → named technique → risk band → owning level → case table
     with cited expected results).
     LARGE TASKS: delete this block and link instead. -->

**Large tasks:** see [test-cases.md](test-cases.md) — {N} conditions, {N} cases.

**Medium tasks:** {inline condition blocks here}

## Test Scenarios (execution sequences)

<!-- A scenario runs several cases in order as one flow. Use scenarios where the cases share
     expensive setup, or where the order is itself part of what is being verified.
     Not every case needs to belong to a scenario. -->

### TS-01 — {Sequence name}

- **Purpose**: {what running these in sequence proves that running them separately does not}
- **Level**: {level}
- **Preconditions**: {environment and data state before step 1}
- **Cases in order**: TC-{nn} → TC-{nn} → TC-{nn}
- **Postconditions**: {state guaranteed after the sequence, including on failure}

## Test Data and Environment

<!-- Decided here so implementation does not improvise it. Name the project's real fixtures and
     factories rather than describing them generically. -->

| Need | Provided by | Notes |
|------|-------------|-------|
| {External dependency to fake} | {the project's sanctioned seam — provider-leaf fake, mock-server expectation, emulator — or fixture name} | {behavior the fake must exhibit} |
| {Seeded records} | {factory name} | {quantity, key field values} |
| {Auth state} | {token fixture or helper} | {role, expiry — recompute relative to run time, never a frozen absolute} |

**Banned test categories in this project**: {list any — e.g. performance or load tests — read from
the project's testing conventions. Requirements that fall into a banned category must be assigned
`observability` or `manual` in the Verification Methods table, never `automated`.}

## Verification Methods for Non-Functional Requirements

| ID | Requirement | Target | Method | Where it is observed |
|----|-------------|--------|--------|---------------------|
| `NFR-{nn}` | {requirement} | {numeric target} | {automated \| observability \| manual \| accepted-unverified} | {test id, metric name, or checklist item, naming the unit it judges and, for a ratio, its numerator and denominator} |

## Entry and Exit Criteria

**Entry** — verification work may begin when:
- [ ] `requirements.md` and `design.md` are approved
- [ ] Every case is grounded (zero `[UNGROUNDED]`)
- [ ] Test data and environment needs above are available

**Exit** — verification is complete when:
- [ ] Every case at every level passes; a case that is run several times, because a model decides its
      outcome, meets the bar of its section in the table below
- [ ] The Traceability Matrix shows it: each pull request's gate has set the Status of the rows it ran,
      from its own records, and no other status line still shows one of those cases as pending
- [ ] Every `NFR-` has its method satisfied (test green, metric emitting, or checklist signed)
- [ ] Non-coverage rows are unchanged, or changes are approved
- [ ] {only for a change that users will see} Somebody who did not build it walked through it in the running app: the
      record names the commit and the rows that nobody saw, or says "not run" and why (`lemmi-ai-kit-qa:change-walk`;
      without the QA pack a second person looks, row by row). It is no case and has no level
- [ ] {any project-specific gate — lint, type check, coverage floor}

<!-- Only when a model decides an outcome; else delete both tables. Settle the bars before the first
     run, by the harm of a fault, never after a result is known. The test-planner skill's
     `references/model-behaviour-cases.md` says how many runs and what counts as a fault. -->

| Section of cases | Harm of a fault | Runs for each case | Bar | Holds the launch back |
|---|---|---|---|---|
| {e.g. authority} | {High \| Med \| Low} | {N} | {e.g. no fault in any run} | {yes \| no} |

**Retired cases** (a number is never used again):

| Case | Retired on | Why, and where that was decided |
|---|---|---|
| TC-{nn} | {date} | {reason; the place where the rule's owner wrote it down} |

## Traceability Matrix

<!-- Generated from the case list, not maintained by hand alongside it. A requirement mapped to a
     case that never ran is the appearance of coverage without the substance. Set Status at every
     pull request's gate rather than at the end: one matrix showed all 64 rows `Planned` after six gates
     with 127 cases passed, which looks like "nothing tested". -->

| Requirement | Cases | Level | Method | Status |
|-------------|-------|-------|--------|--------|
| `AC-{nn}` | TC-{nn}, TC-{nn} | {level} | automated | {Planned \| Written \| Partly passing \| Passing} |
| `NFR-{nn}` | — | — | observability | {Planned \| Instrumented} |

**Every requirement id appears exactly once in this table.** An id with no row is untraced; an id
with no cases and no method is unverified — say which, and why, in Non-Coverage.

## Non-Coverage

<!-- Medium tasks only; Large tasks keep this in test-cases.md. -->

| Condition | Risk band | Why not covered | Accepted by |
|-----------|-----------|-----------------|-------------|
| {condition or id} | {band} | {one sentence; "does not fit the time budget" is a valid reason} | {role; required for a High band or a critical-journey step, else optional} |

## Reconciliation with tasks.md

<!-- This plan is authored in parallel with `tasks.md`, so neither knows about the other until
     this pass runs. It runs in both directions, and it is this stage's completion gate.
     Re-run it after ANY amendment to either document — an amendment silently re-opens it. -->

**Status**: {Complete | Pending — `tasks.md` does not exist yet | Ran, not passing — see the lists below}

| Direction | Check | Result |
|-----------|-------|--------|
| Cases → tasks | Every `TC-` has an implementing task, or a named party outside this spec's scope | {N of N} |
| Tasks → cases | Every task's `Test requirements` field names `TC-` ids, each with the assertion that fails today | {N of N} |

**Unowned cases**: {list any `TC-` with no implementing task, or "None"}

**Tasks with un-backfilled test requirements**: {list any, or "None"}

## Open Gaps

| Item | Problem | Needs |
|------|---------|-------|
| {id} | {what is missing or ambiguous} | {decision needed from the user} |
| {condition or id} | does not fit the time budget | raised with {role} on {date} |
