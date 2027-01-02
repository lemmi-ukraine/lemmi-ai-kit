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
  Scenario: {Happy path: the promise in one sentence, with its condition if it has one}
    Given {what is true before}
    When {the one action or event}
    Then {what can be observed}

  @AC-02
  Scenario: {Error case: the refusal as a promise, e.g., "A loan somebody waits for is not renewed"}
    Given {what sets up the error}
    When {the same or a related action}
    Then {what the person or the caller gets}
    And {what is exactly as it was before; a program that only reads: what the caller does not get, e.g., "no number is printed"}
```

## Screens

<!-- Only when somebody will see or meet something different. If not, one line in place of what follows:
     "None changes, searched <where> for <what>." The rows come from the request and from today's screens, not from finished code, one for
     each state a person comes to. What each cell has to hold, and how to find the rows that nobody named:
     `references/screen-list.md` in the post-task-review skill. A row says what the person sees; what the screen is built from is asked
     later, under "Elements of the Screen". -->

- **Goal:** {who gets what done, in one sentence}
- **Today:** {each screen that changes, as it is now, in one line; `new` for one that is not there yet}
- **Start:** A: {role, data, settings; what the browser has kept; what the server will answer}. B: {the differences to A}.
- **Ways here:** {all that leads to the first screen: menus, links, mails, addresses}. Search: {what you searched for, and where}
- **Comes up unasked:** {windows, messages and banners that can be due on these screens, and which goes first}. Search: {the same}

| # | The person | The screen then shows | No longer there | Asked for by |
|---|---|---|---|---|
| 01 | Start A: {one action, the control by its label} | **{Screen}:** "{words on it}", exactly {n} {things} | "{old words}" | {`AC-01`, the person's words, `as today` or `guess`} |

- **Stays odd:** {a known fault that a person will still meet, and who accepted it | nothing known}
- **On no screen:** {what no row can show, and where it is checked | nothing}

## Non-Functional Requirements

<!-- Only those that this work can break, each with a number or a yes or no. -->

- **`NFR-01` {Security, performance, accessibility ...}**: {target}

## Scope

### In Scope

- {What this work delivers}

### Out of Scope

- {What somebody could expect of it and does not get, and why}: {later, with which task, or "no task yet" | not planned}

## Technical Approach

<!-- Longer than about 60 lines: move it to design.md and link it here. Of each endpoint, command or shared
     function that this adds or changes, say who calls it and what it answers in each case, a refusal with its
     scenario: the table under "API Changes" in design.md shows how. -->

- **The smallest version that would do:** {what it is, and what it leaves out}
- **What is built, and why:** {that version, or what is built beyond it and the reason for each addition}

{How it works: which existing pieces it uses, and what changes in them.}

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

<!-- At least one row. The last column names the check that would catch it, or why the risk is taken. What
     this work takes for granted about a tool, a service, the data or another change: look now, and what no look
     settles is a row too. It opens with "Taken for granted:" and names what rests on it. -->

| Id | Risk | Likelihood | Impact | Mitigation | Covered by |
|----|------|-----------|--------|------------|------------|
| R-01 | {What could go wrong} | Low/Med/High | Low/Med/High | {How to prevent or handle it} | {automated \| observability \| manual \| accepted-unverified}: {the check, or why the risk is accepted} |

**The way back:** {what is switched off or reverted when it goes wrong for users, and who does it}

## Dependencies and Constraints

- {Existing feature, service or decision this rests on}
- Prior art: {past specs, reports and tools on this question, with the definition this work takes over or drops | "none found: searched {where}"}
- Rollback for changed data: {"none, fix forward" (the default when the user trusts the change) | "prepared, at a price the user accepted" | "N/A"}
