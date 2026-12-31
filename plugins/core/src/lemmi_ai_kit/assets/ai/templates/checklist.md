# Checklist: {task-name}

**Ticket:** {tracker key or link; delete this line when the work has no ticket}

> Replace all `{placeholders}` with actual content. Delete instructional comments after filling in.
>
> **For the ticket entry's levels 1 to 3** (the test-planner skill's `references/artifact-levels.md`).
> Level 4, full written cases, uses `test-cases.md`.
>
> **Section guide**:
> - `Fix Verification` — level 1 only; delete it at levels 2 and 3.
> - `Checks` — levels 2 and 3; delete it at level 1, where Fix Verification holds the checks.
> - `Technique Table` — level 3 only; delete it at levels 1 and 2.
> - All other sections are mandatory. One with nothing to list says "None", so a reader can tell
>   "none" from "forgotten".
>
> **Lifetime**: this checklist belongs to its task and is kept or deleted with it. Checks that will
> be rerun, run by someone else, or kept as evidence become full cases under Cases to Write or
> Update, and a person enters them in the team's test management system.

## Classification

| | |
|---|---|
| Level | {1 fix verification \| 2 checklist \| 3 checklist and technique table} — {one-sentence reason} |
| Change type | {fix, user interface, back end, integration, configuration or flag} |
| Component and suite | {owning component}; {exact suite name, or "no suite map"} |
| Requirements | {concrete \| vague \| absent} |
| Time budget | {what the tester said} |
| Risk | Likelihood {Low \| Med \| High} ({the anchor}), Impact {Low \| Med \| High} ({the anchor}), band {Low \| Medium \| High} |
| Critical steps | {none registered \| not touched \| direct: {journey, step} \| indirect: {journey, step} \| unknown: {journey, step}} |
| Environment | {where the checks run, with the test data and access they need} |
| Verified on | {build or version, and environment; filled in when the checks run} |

## Sources

<!-- Every source used, with its read status. An agreement made in a call or chat is a source in
     its own right: one row, with who agreed it (by role), when, and who relayed it. -->

| Source | Version / date read | Read status | Notes |
|--------|---------------------|-------------|-------|
| {ticket key, or document} | {version or date} | {fully read \| partly read: {what was skipped} \| not opened} | {anything a later reader needs} |
| verbal: {who, by role}, {date} | — | relayed by {whom} | {what was agreed}; written back to the ticket: {yes \| asked {whom}} |

## Fix Verification

<!-- Level 1 only. The confirmation reaches the outcome the problem describes, not only the step
     that was edited. -->

- **Reproduce** (on a build without the fix, or an older one that may stand in for it): {the ticket's reproduction steps}
- **Both captures** (a fault that a user sees): before {file, commit of that build}, after {file, commit}, the same view with made-up data
- **Confirm:** {the outcome the problem describes, now correct, with its exact value} [{source}]
- **Regression next to the fix:** {checks placed by the root cause and the changed code's dependents}
- The build and environment it was verified on go in the Classification's Verified on row.

## Checks

<!-- Grouped by area. One line each: the condition, an arrow, the concrete expected result with its
     value, and the source in brackets. A check without an expected result is not a check. A check
     that reaches a rare branch says how to force it.
     Priority: "must" (the task cannot move on without it) or "if time allows". When more than half
     the checks are "must", re-examine the priorities: a tier that holds most checks no longer says
     what to drop when time runs short. A check the risk band or the critical-step floor makes
     mandatory stays "must"; say in one line why the tier is large. The half is a starting value,
     not a calibrated one. -->

### {Area}

- [ ] **must** — {condition} → {expected result, exact value} [{source}]
- [ ] if time allows — {condition} → {expected result, exact value} [{source}]

### Regression

Affected areas: direct {…}; indirect {…}; critical steps {…}; not affected {…} (the
questions of `references/affected-area.md` in the post-task-review skill).

- [ ] **must** — {neighbouring behaviour the change could break} → {expected result} [{source}; why: {the root cause, a dependent, an affected-area answer}]

## Technique Table

<!-- Level 3 only. One table where the logic has more combinations than a few lines can hold; each
     row is one check. A row that is High band and lies on a critical step is promoted to a full
     written case, listed under Cases to Write or Update. -->

**Technique**: {decision table \| state transition \| boundary values}

| # | {condition 1} | {condition 2} | Expected | Source |
|---|---------------|---------------|----------|--------|
| 1 | {value} | {value} | {exact outcome} | {source} |

## Cases to Write or Update

<!-- The full written cases this ticket owes (a directly touched critical step, a promoted table
     row) and existing cases to update rather than duplicate, as copy-ready text for the test
     management system. A person enters them there. -->

| Case | New or update | Why | Register change to propose |
|------|---------------|-----|----------------------------|
| {existing case id, or the new case's title} | {new \| update} | {direct touch of {step} \| promoted row {#}} | {the row change for the register's owner, or "none"} |

## Non-Coverage

| Condition | Risk band | Why not covered | Accepted by |
|-----------|-----------|-----------------|-------------|
| {condition} | {band} | {one sentence; "does not fit the time budget" is a valid reason} | {role, or "not yet accepted: raise with {role}"; required for a High band or a critical step} |

## Questions

<!-- A value the sources do not fix is marked [UNGROUNDED] where it belongs, never filled with a
     plausible guess, and the question that settles it is listed here. -->

**Checks marked `[UNGROUNDED]`**: {N}

| Question | Who answers | Blocks |
|----------|-------------|--------|
| {what to clarify} | {analyst, product owner, developer} | {the checks marked [UNGROUNDED] that wait for it} |
