# Design: {task-name}

> Fill in each section. Reference the requirements document for acceptance criteria this design must satisfy.

## Technical Approach

{Describe the overall approach. Reference the project's architecture conventions (AGENTS.md) and existing patterns where applicable.}

## Component Design

### Elements of the Screen

<!-- Only when the change shows somebody a screen; if not, delete this part up to the next heading. One row for
     each control and each element that is used again, in the order the screen reads, looked up now in the
     project's catalogue of screen parts, not from memory. A part fits when its inputs can show every piece
     that is asked for, in that form: "looks close" is no match. What is new for the library is decided by
     whoever approves this page. A project without such a library writes one line in place of what follows,
     "No library of screen parts: searched <where>." -->

**New for the library:** {nothing | each element that no part can draw, and what you recommend: add it, change the nearest part, or style it on this page only}

| Element, with the states this change shows | Built from | How |
|---|---|---|
| {Element: its states} | a part of the library | {The part's name in the catalogue, and the inputs that show each state} |
| {Element: its states} | **an addition to the library** | {The nearest part, what it has and what it lacks; the inputs the new one needs; the examples in the catalogue that will show each state} |
| {What only arranges parts on this page} | page layout | {The library's own colours, sizes and spacing that it uses} |

### New Files

| File Path | Purpose |
|-----------|---------|
| `backend/app/features/{feature}/...` | {What this file does, and why it is a file of its own} |

### Modified Files

| File Path | Change Description |
|-----------|--------------------|
| `backend/app/...` | {What changes and why} |

### Files NOT to Modify

| File Path | Reason to Preserve |
|-----------|-------------------|
| `backend/app/...` | {The part that must not change, and why; a whole file only if no part of it may be edited} |

## Documentation Impact

<!-- Each row becomes a task, or an acceptance criterion of the code task, in the same PR as the code. When no doc changes, write one line instead of the table: "None: searched <where> for <what>." -->

| Doc | What changes | Task | Done |
|-----|--------------|------|------|
| {Doc path} | {The diagram, table or section that changes} | {Task N} | [ ] |

## Data Model Changes

<!-- New entities, enums, migrations. Skip if no DB changes. -->

- **New entities**: {entity names and key fields, or "None"}
- **New enums**: {enum names and values, or "None"}
- **Migration required**: {Yes/No — if yes, describe the migration}

## API Changes

<!-- Each entry point this work adds, changes or removes, one row each: an endpoint, a command, a function that
     several parts of the code call. Skip if there is none. -->

| Entry point | What changes | Who may call it | Guarantees | Refuses |
|-------------|--------------|-----------------|------------|---------|
| {`POST /api/v1/...`, `tool command --option` or `module.function()`} | {Added, changed or removed, and what it does} | {Anybody, a signed-in user, the owner of the record, one service; a command: the account or the timer that starts it; a function: the code that calls it} | {What holds once it has answered, and what it never touches} | {Each case with its answer (a status, an exit code, a message) and the scenario that holds it, e.g., "AC-02: 409"; one that no scenario holds goes into the requirements first \| nothing} |

## Integration Points

- {How this interacts with other features or external services}

## Risk Assessment

<!-- Covered by: one or more of test-planner's methods, each with what it checks, or why the risk is accepted.
     What the design takes for granted about a tool, a service, the data or another change: look now, and what no look
     settles is a row too. It opens with "Taken for granted:" and names what rests on it. -->

| Id | Risk | Likelihood | Impact | Mitigation | Covered by |
|----|------|-----------|--------|------------|------------|
| R-01 | {What could go wrong} | Low/Med/High | Low/Med/High | {How to prevent or handle it} | {automated \| observability \| manual \| accepted-unverified}: {the check, or why the risk is accepted} |

**The way back:** {what is switched off or reverted when it goes wrong for users, who does it, and what stays changed after that}

## Alternatives Considered

<!-- Two alternatives are always here: the smallest version that would do (when you chose it, its row is
     the chosen one) and not doing the work, with the best reason that somebody who is against it would give. -->

| Approach | Pros | Cons | Why Rejected/Chosen |
|----------|------|------|---------------------|
| {Chosen approach} | {Benefits} | {Drawbacks} | **Chosen** — {rationale, and the fact that would make another row the better one} |
| {The smallest version that would do} | {Benefits} | {What it leaves out} | Rejected — {rationale} |
| {Not doing it} | {The best reason not to do the work} | {What stays as it is} | Rejected — {what outweighs that reason} |
| {Another alternative} | {Benefits} | {Drawbacks} | Rejected — {rationale} |
