# Spec: {task-name}

**Ticket:** {tracker key or link, such as ABC-123; delete the line when there is none}

> The one page of a Medium task. Replace all `{placeholders}` and delete each comment once its section is
> filled. A section that does not apply keeps its heading and says why in one line. The longer forms
> `requirements.md` and `design.md` beside this one hold the rules for each section and further examples.

## Problem Statement

<!-- Opens with how you read the request, one line for each word that another reading would turn into other
     work; no such word, no line. A claim in the request that proved false stands here too, with how it was found. -->

{Who is hurt by what today, how often, and why it is solved now.}

## Actors

| Actor | Role in this feature |
|-------|---------------------|
| {Actor name} | {What they initiate or how they are affected; the person who feels the change is one of them} |

## Acceptance Scenarios

<!-- Gherkin where a person pursues a goal, a use case `UC-{nn}` where a system does. At least one happy path
     and one error. Each scenario keeps its `@AC-{nn}` for good: other documents cite the id without the `@`. -->

```gherkin
Feature: {Feature title}

  @AC-01
  Scenario: {Happy path}
    Given {what is true before}
    When {the one action or event}
    Then {what can be observed}

  @AC-02
  Scenario: {Error case}
    Given {what sets up the error}
    When {the same or a related action}
    Then {what the person or the caller gets}
```

## Non-Functional Requirements

<!-- Only those that this work can break, each with a number or a yes or no. -->

- **`NFR-01` {Security, performance, accessibility ...}**: {target}

## Scope

### In Scope

- {What this work delivers}

### Out of Scope

- {What somebody could expect of it and does not get, and why}

## Technical Approach

<!-- Longer than about 60 lines: move it to design.md and link it here. -->

- **The smallest version that would do:** {what it is, and what it leaves out}
- **What is built, and why:** {that version, or what is built beyond it and the reason for each addition}

{How it works: which existing pieces it uses, and what changes in them.}

## Files to Create/Modify

| File Path | Change Description |
|-----------|--------------------|
| `{path}` | {New or changed, and why} |

**Not to modify:** {path, and the part that must stay as it is}

## Documentation Impact

<!-- Each row becomes a task or an acceptance criterion of the code task. No doc changes: write one line in
     place of the table, "None: searched <where> for <what>." -->

| Doc | What changes | Task | Done |
|-----|--------------|------|------|
| {Doc path} | {The diagram, table or section that changes} | {Task N} | [ ] |

## Risk Assessment

<!-- At least one row. The last column names the check that would catch it, or why the risk is taken. -->

| Id | Risk | Likelihood | Impact | Mitigation | Covered by |
|----|------|-----------|--------|------------|------------|
| R-01 | {What could go wrong} | Low/Med/High | Low/Med/High | {How to prevent or handle it} | {automated \| observability \| manual \| accepted-unverified}: {the check, or why the risk is accepted} |

**The way back:** {what is switched off or reverted when it goes wrong for users, and who does it}

## Dependencies and Constraints

- {Existing feature, service or decision this rests on}
- Prior art: {past specs, reports and tools on this question, with the definition this work takes over or drops | "none found: searched {where}"}
- Rollback for changed data: {"none, fix forward" (the default when the user trusts the change) | "prepared, at a price the user accepted" | "N/A"}
