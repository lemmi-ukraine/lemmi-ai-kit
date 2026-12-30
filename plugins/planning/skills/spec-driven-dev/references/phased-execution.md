# Phased Execution — Detailed Reference

## Decision Tree

```
Is the task classified as Large (score 7+)?
├── No → Do not phase. Use small/medium pipeline.
└── Yes → Assess phase suitability:
    ├── Does the task affect 2+ independent concerns?
    │   └── No → Do not phase. Execute sequentially.
    ├── Does an intermediate consistent+testable state exist?
    │   └── No → Do not phase. The work is atomic.
    ├── Do later phases invalidate earlier phases?
    │   └── Yes → Do not phase. Execute as a single unit.
    └── All three criteria met → Phase the task.
        └── Can you identify 2–4 natural boundaries?
            ├── Yes → Proceed with phased execution.
            └── No (5+ boundaries) → Split into separate specs instead.
```

## Good Phase Boundaries (Examples)

**Example 1: "Implement a new voice-based assessment feature"**

| Phase | Scope | Exit State |
|-------|-------|------------|
| 1. Data foundation | Entities, enums, migrations, repositories | DB schema ready, repositories tested |
| 2. Business logic | Services, prompt builders, AI integration | Services pass unit tests, prompts render correctly |
| 3. API + WebSocket | Routes, decorators, WebSocket handler, schemas | Endpoints respond, WebSocket connects |
| 4. Integration + polish | Integration tests, error paths, docs | Full feature works end-to-end |

Why this works: each phase produces a consistent, testable layer. Phase 2 builds on
phase 1's repositories. Phase 3 builds on phase 2's services. No phase breaks what
the previous one built.

**Example 2: "Add SSE progress tracking to a long-running job feature"**

| Phase | Scope | Exit State |
|-------|-------|------------|
| 1. Data + service | Job status entity, migration, service with progress tracking | Progress updates work in-memory |
| 2. API + SSE | SSE endpoint, event streaming, client integration | Browser receives live progress events |

Why this works: two natural halves — the engine (service) and the delivery mechanism (SSE).
Each is independently testable.

Order the task that teaches every existing reader of a file to tolerate a new artifact before the
task that first produces it. When a planning fix moves a producer earlier, list the readers of what
it produces again before keeping the move: one drafter's own move put the writer first.

Before the tasks gate, read an id-and-file census of the draft as the cheap pre-check, never as its
review: two censuses agreed on full coverage, and two builder's-eye readers then found 33 defects,
one a Blocker (test-planner Step 7, item 4).

## Bad Phase Boundaries (Anti-Patterns)

**Anti-pattern 1: Splitting a model from its migration**

| Phase | Problem |
|-------|---------|
| 1. Create entity class | Entity exists but table doesn't — broken state |
| 2. Create migration | Now it works, but phase 1 was untestable |

Fix: always group entity + migration + repository in the same phase.

**Anti-pattern 2: Splitting a service from its tests**

| Phase | Problem |
|-------|---------|
| 1. Implement all services | No verification — bugs accumulate silently |
| 2. Write all tests | Tests find issues in phase 1 code, requiring rework |

Fix: each phase should include tests for the code it introduces.

**Anti-pattern 3: Arbitrary file-count splits**

| Phase | Problem |
|-------|---------|
| 1. Files 1–7 | Random mix of layers — no coherent deliverable |
| 2. Files 8–15 | Depends heavily on incomplete phase 1 code |

Fix: split by concern or layer, never by file count.

**Anti-pattern 4: Over-decomposition**

Splitting 12 tasks into 6 phases of 2 tasks each. Every phase boundary is a context
reset and a quality gate. Six boundaries means six opportunities for architectural drift
and six rounds of overhead. Three phases of four tasks would be far more effective.

Rule of thumb: 2–4 phases. If you need more, the task should be separate specs.

## Phase Decomposition (During Design)

When phasing is beneficial, organize tasks into phases in the `tasks.md` document:

1. Identify natural phase boundaries. Good boundaries align with:
   - **Architectural layers**: storage complete → service complete → API complete
   - **Feature slices**: feature A vertical slice → feature B vertical slice
   - **Data flow stages**: data model + repo → business logic → API + integration tests
2. Group tasks into phases (2–4 phases; more than 4 indicates the task should be split into separate specs)
3. Define for each phase: objective, entry criteria, exit criteria, quality gate level
4. Verify each phase leaves the system in a consistent, testable state
5. Present the phased plan to the user for approval

## Phase Template (for tasks.md)

When phasing is used, replace the "Parallel Groups" section in tasks.md with:

```markdown
## Phases

### Phase 1: {Objective in one sentence}

- **Entry criteria**: {What must be true before starting — e.g., "spec approved"}
- **Exit criteria**: {What must be true to consider this phase done}
- **Quality gate**: Light / Standard / Full
- **Tasks**: 1, 2, 3

### Phase 2: {Objective in one sentence}

- **Entry criteria**: {e.g., "Phase 1 complete, all tests pass"}
- **Exit criteria**: {Concrete, testable condition}
- **Quality gate**: Light / Standard / Full
- **Tasks**: 4, 5, 6

### Phase 3 (Final): {Objective in one sentence}

- **Entry criteria**: {e.g., "Phases 1–2 complete, services tested"}
- **Exit criteria**: {e.g., "All acceptance criteria met, integration tests pass"}
- **Quality gate**: Full
- **Tasks**: 7, 8, 9
```

The final phase always uses a **Full** quality gate.

A phase that already ships a part of the system to users gets a line `- **Bar for this part**: {which
sections of cases must be green, and at what bar}` under its exit criteria: what its users can reach is
held to it now, and what comes later is named as not there yet.

## Phase Execution

Each phase is executed as a semi-independent unit:

1. **Load context**: Re-read overview.md, requirements.md, design.md, and tasks.md. Do NOT rely on conversation memory from previous phases.
2. **Check entry criteria**: Verify the previous phase's exit criteria are met.
3. **Implement**: Work through the phase's tasks in dependency order.
4. **Update tasks.md**: Mark completed tasks. Log any change in the overview's Changes after approval (a phase worker reports it in its hand-back; only the session that holds the spec writes the overview).
5. **Run quality gate**: Execute the gate level assigned to this phase.
6. **Handoff**: The updated tasks.md serves as the persistent anchor for the next phase.

## Context Handoff Rules

- The spec documents (overview.md, requirements.md, design.md, tasks.md) are the **persistent memory** across phases, never the conversation: after each phase, tasks.md gets the completion status and discoveries, and the overview's Changes after approval any change
- If a phase reveals that the design needs changes, treat it as a design change ([references/overview-and-changes.md](overview-and-changes.md#the-three-kinds)): edit the approved section under its marker, log it, and wait for the reviewer's agreement before proceeding, unless it falls in a class of decisions the reviewer delegated (Agreed reads `delegated (<ruling, date>)`, never an agreement)

## Context Handoff Checklist

At the start of each phase (especially after a context reset):

1. Re-read `.specs/{task-name}/overview.md` for the decisions, the open questions and the changes
   after approval
2. Re-read `.specs/{task-name}/requirements.md` for overall goals
3. Re-read `.specs/{task-name}/design.md` for architectural decisions
4. Re-read `.specs/{task-name}/tasks.md` for current progress
5. Check which tasks are marked complete vs remaining
6. Review the changes that previous phases logged in the overview's Changes after approval (a spec
   under the old rule logs them in the Deviations Log at the end of its `tasks.md`)
7. Read the learnings store (the files of `.ai/learnings/`, and a legacy `.ai/learnings.md`) for
   relevant project knowledge
8. Only then begin implementing the current phase's tasks; a task that carries a row of the
   spec's Documentation Impact table updates that doc as built, not as designed
   (`references/human-docs.md` in the `post-task-review` skill)

A phase worker reports a change in its hand-back instead of writing the overview: only the session
that holds the spec writes `overview.md` and gives out D-, Q- and CH- ids, so two phases never give
one number to two changes ([overview-and-changes.md](overview-and-changes.md#ids-and-the-one-writer)).

Do NOT assume any detail from a previous conversation. The spec documents are the
single source of truth.

## Quality Gate Levels

Every gate report is a completion event: whatever the level, Step 9 of the `post-task-review` skill
(the close self-challenge) runs inline, as a step of the gate, before the report is written, and a
step the level leaves out is named in the report as left to the full review; the full review runs as
its own top-level step after the workflow ends, and that run, not the final Full gate's inline pass,
is the one that counts for any step a gate left out.

### Light Gate

Use for simple, low-risk phases (single layer, 2–3 tasks, no cross-feature impact).

Steps:
1. Run the project's lint command (AGENTS.md § Commands) on all modified files
2. Check lint/type diagnostics on all modified files
3. Quick self-review: any obvious issues, missing error handling, broken imports?
4. Fix any issues found

### Standard Gate

Use as the default for most phases.

Steps: Follow steps 1–6 of the `post-task-review` skill:
1. High-level conceptual review
2. Detailed file-by-file review
3. Project conventions review
4. Self-challenge
5. Document findings and implement fixes
6. Run the project's check commands and diagnostics, as that skill's Step 6 says

### Full Gate

Use for the final phase, or for phases with cross-feature impact or architectural decisions.

Steps: Follow the complete process from the `post-task-review` skill, Step 0 through Step 9:
- Step 0: dependency and blast radius, before the steps below
- Steps 1–6: code review and convention compliance
- Step 7: documentation impact analysis
- Step 8: learnings extraction
- Step 9: close self-challenge, run last
