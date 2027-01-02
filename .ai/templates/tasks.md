# Tasks: {task-name}

> Ordered implementation tasks derived from the design document. Track progress by
> checking off completed tasks. Use EITHER the "Parallel Groups" format (non-phased)
> or the "Phases" format (phased) — not both.

## Dependency Graph

<!-- Which tasks depend on which. Identify parallel groups or phases. -->

```
Task 1 (no deps) ──┐
Task 2 (no deps) ──┼── Task 4 (depends on 1, 2) ── Task 6 (depends on 4)
Task 3 (no deps) ──┘                                Task 5 (depends on 3)
```

---

<!-- Choose ONE of the two formats below. Delete the one you don't use. -->

## Option A: Parallel Groups (Non-Phased)

<!-- Use this for large tasks that should execute sequentially without phase boundaries. -->

- **Group A** (can run concurrently): Tasks {1, 2, 3}
- **Group B** (after Group A): Tasks {4, 5}
- **Group C** (after Group B): Task {6}

## Option B: Phases (Phased Execution)

<!-- Use this when the task has natural phase boundaries (2+ independent concerns,
     intermediate consistent states, later phases don't invalidate earlier ones).
     See references/phased-execution.md in the spec-driven-dev skill for guidance. -->

### Phase 1: {Objective in one sentence}

- **Entry criteria**: Spec approved by user
- **Exit criteria**: {The ids this phase meets, each shown by its tests: "AC-01 to AC-06". Where it meets none whole, a condition that somebody can check: "without the new tables the repository tests are red, with them green"}
- **Quality gate**: Light / Standard / Full
- **Tasks**: 1, 2, 3

### Phase 2: {Objective in one sentence}

- **Entry criteria**: Phase 1 complete, all phase 1 tests pass
- **Exit criteria**: {The ids this phase meets, or a condition as in Phase 1}
- **Quality gate**: Light / Standard / Full
- **Tasks**: 4, 5, 6

### Phase 3 (Final): {Objective in one sentence}

- **Entry criteria**: Phases 1–2 complete
- **Exit criteria**: All acceptance criteria met, integration tests pass
- **Quality gate**: Full
- **Tasks**: 7, 8, 9

<!-- Maximum 4 phases. More than 4 indicates the task should be split into separate specs.
     The final phase always uses a Full quality gate. -->

---

## Task List

<!-- List under "Files NOT to modify" what must stay unchanged, a whole file only if none of it may be
     edited: touching a listed part is never a `detail`, so it waits for the reviewer to agree. One whole-file
     entry, there to protect a button's wording and tracking, made a one-line guard on that button a
     design change.

     "Test requirements", filled in: "TC-04: the total of three items is 27, today 30". A function that is
     not there yet: the value that a body answering as the code does today would give, never "not a
     function", because a missing name turns every test red. A case that guards
     today's behaviour names the wrong version that turns it red. No test plan: the case in words, in place
     of the id. No test: "None: <reason>". An old test that the change breaks is named with its new
     expectation: it moves to the new behaviour and is never loosened until it passes.
     A task that leaves the system broken until the next one is one task with it. -->

### Task 1: {Title}

- **Size**: S / M / L
- **Depends on**: None
- **Lane** (optional, only when the plan uses execution lanes): D (development) / T (tests)
- **Files to modify**: `backend/app/...`
- **Files NOT to modify**: `backend/app/...` ({the part that must not change})
- **Acceptance criteria**:
  - [ ] {Verifiable criterion 1}
  - [ ] {Verifiable criterion 2}
- **Test requirements** (red first: `references/tests-that-can-fail.md` in the `post-task-review` skill): {each `TC-` id with the assertion that fails today and the value it gets, never a missing name; each old test that the change breaks}
- **Status**: [ ] Not started
<!-- Close a task as `[x] Done <YYYY-MM-DDTHH:MMZ>`, the time taken from `date -u +%Y-%m-%dT%H:%MZ`; the board's estimate reads it. -->

### Task 2: {Title}

- **Size**: S / M / L
- **Depends on**: None / Task {N}
- **Lane** (optional, only when the plan uses execution lanes): D (development) / T (tests)
- **Files to modify**: `backend/app/...`
- **Files NOT to modify**: `backend/app/...` ({the part that must not change})
- **Acceptance criteria**:
  - [ ] {Verifiable criterion 1}
  - [ ] {Verifiable criterion 2}
- **Test requirements** (red first: `references/tests-that-can-fail.md` in the `post-task-review` skill): {each `TC-` id with the assertion that fails today and the value it gets, never a missing name; each old test that the change breaks}
- **Status**: [ ] Not started

<!-- Users will see the change: its last task is "Walk through the change in the running app". It depends on every
     task before it, and somebody who built none of them does it with `lemmi-ai-kit-qa:change-walk`. Done when each
     row of the list of screens has an outcome on the build of the commit to be merged, and the record stands where
     the merge is decided. Without the QA pack: a second person opens that build on invented data and writes down,
     row by row, what they saw. Nobody can: the task ends as "not run", with the reason. -->

<!-- Add more tasks as needed. Maximum 15 tasks per spec — split into separate specs if more are required. -->

## Deviations Log

Changes found after approval are logged in [overview.md](overview.md#changes-after-approval), each with its kind.
