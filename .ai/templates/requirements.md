# Requirements: {task-name}

**Ticket:** {tracker key or link, such as ABC-123}

> Replace all `{placeholders}` with actual content. Delete instructional comments after filling in.
>
> **Section guide**:
> - `Ticket` line — optional: the tracker key or link of the work, several separated by commas. Delete the line when the work has no ticket. Only this document carries it, and it never goes in the folder name (`references/spec-folder.md` in the `plan-critic` skill says why).
> - `Actors` — include when the feature has user-facing interaction or involves multiple systems/agents. Omit for purely internal/subtractive changes.
> - `Acceptance Scenarios` — choose **one format per feature area**:
>   - **User Stories + Gherkin**: primary actor is a human user; flow is goal-driven; branching is simple.
>   - **Use Cases**: primary actor is a system, job runner, timer, or external API; flow has multiple sequential steps, branching, or exception paths.
>   - Both formats may coexist in the same document for different feature areas.
> - `Screens` — the rows when somebody will see or meet something different, else its one line. A row replaces no scenario: it names the one it shows.
> - `AI Pipeline Behavior` — include only when the feature involves AI model interaction (LLM calls, Realtime API, prompt construction). Omit otherwise.
> - All other sections are mandatory.
>
> **Stable ids are mandatory.** Every Gherkin Scenario carries an `@AC-{nn}` tag, every Use Case an
> `UC-{nn}`, every NFR an `NFR-{nn}`. Downstream documents — the test plan above all — cite these
> ids, and a citation to a scenario *title* dies silently the moment the title is reworded. Number
> sequentially within the document and **never renumber**: retire an id rather than reusing it.
> Write another spec's id only as `<slug>#<id>`. To renumber a draft nobody cites yet, have the script
> skip ids with `#` in front, then compare each line it changed with a copy saved beforehand. In one case a
> blanket run over every `AC-{nn}` made AC-30 of another spec's AC-28, and no reference check noticed, as this
> spec had its own AC-30.
>
> **The id is `AC-{nn}`. The leading `@` is Gherkin tag syntax, not part of the id** — it is how a
> Scenario carries its id inside a `.feature` block, and nothing else. Every citation, matrix row and
> grep uses the **bare** form. Keeping the two straight matters because a search for the bare id
> finds the tagged occurrence, while a search for the tagged form silently misses every citation.

## Problem Statement

<!-- Why does this work matter? What user pain or technical debt does it address? Quantify the impact where possible. -->

{Describe the problem this task solves and why it needs to be solved now.}

## Actors

<!-- CONDITIONAL: Include when the feature has user-facing interaction or involves multiple systems.
     Identify every actor that initiates actions or is affected by them.
     Common actors:
       - User — end user interacting via frontend
       - AI Model — external AI provider API (chat completions, realtime/streaming)
       - System — backend services, job runners, WebSocket connection manager
       - External Service — third-party APIs, cloud infrastructure
       - WebSocket Client — frontend real-time consumer (distinct from User for wire protocol specs)
-->

| Actor | Role in this feature |
|-------|---------------------|
| {Actor name} | {What they initiate or how they are affected} |

## Acceptance Scenarios

<!-- ONE format per feature area, chosen as the section guide above says. The full rules are in
     references/requirements-guide.md in the plan-critic skill: "Gherkin Syntax Reference" for format A, "Use Cases —
     Format and When to Use" for format B. -->

<!-- ═══════════════════════════════════════════════════════════
     FORMAT A: USER STORIES + GHERKIN
     Delete this block if all feature areas use Use Cases instead.
     ═══════════════════════════════════════════════════════════

     Gherkin rules:
     - Given = system context / pipeline state (what is true before the action)
     - When  = single trigger or action (one per scenario — never compound)
     - Then  = observable outcome at a verifiable boundary
     - And / But = additional steps within the same clause
     - Background = shared preconditions (use when 2+ scenarios repeat the same Given)
     - Scenario Outline + Examples = parameterized variants
     - Style: declarative ("Given the user is authenticated"), NOT imperative ("Given the user clicks login")
     - Length: max 7 steps per scenario (Given + When + Then + And/But combined)
     - Id: every Scenario carries an `@AC-{nn}` tag on the line above it — its stable, greppable
       handle. A Scenario Outline takes one tag for the whole outline. Downstream documents cite
       the tag, never the title.

     For AI pipeline features: Given = context, When = trigger event, Then = observable output

     ADVERSARIAL COVERAGE — after writing happy-path scenarios, answer these for each Feature:
       1. What if the actor is not authorized?              → auth boundary scenario
       2. What if the input is malformed or empty?          → validation boundary scenario
       3. What if the AI model is unavailable or slow?      → AI failure boundary scenario (if AI involved)
       4. What if a concurrent request hits the same resource? → race condition scenario (if stateful)
       5. What if the connection drops mid-operation?       → resilience scenario (if streaming/WebSocket)
     Each non-trivial answer becomes a Scenario. N/A answers are skipped.
-->

### Story: {As a [actor], I want [capability], so that [benefit]}

```gherkin
Feature: {Feature title — one capability area}

  Background:
    Given {shared precondition 1}
    And {shared precondition 2}

  @AC-01
  Scenario: {Happy path: the promise in one sentence, with its condition if it has one, e.g., "A member renews a loan nobody waits for"}
    Given {additional context specific to this scenario, if any}
    When {the actor performs an action or an event occurs}
    Then {observable outcome 1}
    And {observable outcome 2, if needed}

  @AC-02
  Scenario: {Error case: the refusal as a promise, e.g., "A loan somebody waits for is not renewed"}
    Given {context that sets up the error condition}
    When {the same or related action}
    Then {expected error behavior}
    And {what is exactly as it was before, e.g., "the due date and the reservation are as they were"; a program that only reads: what the caller does not get, e.g., "no number is printed"}

  @AC-03
  Scenario Outline: {The promise that holds for every row}
    Given {context with <variable>}
    When {action}
    Then {outcome referencing <variable>}

    Examples:
      | variable    |
      | {value 1}   |
      | {value 2}   |
```

<!-- Add more User Stories for additional feature areas. One Feature block per capability area. -->

---

<!-- ═══════════════════════════════════════════════════════════
     FORMAT B: USE CASES
     Delete this block if all feature areas use User Stories instead.
     Use Cases are better when the primary actor is a system component,
     job runner, external service, or timer — not a human user.
     ═══════════════════════════════════════════════════════════

     Use Case rules:
     - Preconditions: system state that must be true before the use case can run
     - Main Success Scenario: numbered steps — the nominal, uninterrupted flow
     - Alternative Flows: valid variants that deviate from the main flow (e.g., cache hit, retry success)
     - Exception Flows: failure conditions — these replace the adversarial 5-question protocol
       Required: at least one Exception Flow per Use Case (missing = incomplete spec)
     - Postconditions (Failure): state invariants guaranteed even after failure (no partial writes, error logged)
     - Keep Main Success Scenario to ≤10 steps; split longer flows into sub-use-cases
-->

### UC-{ID}: {The promise in one sentence, e.g., "Expired holds are released before the library opens"}

| Field | Value |
|-------|-------|
| **Primary Actor** | {System component / service / external API / timer that initiates} |
| **Secondary Actors** | {Other participants, or "None"} |
| **Preconditions** | {What must be true before this use case can execute} |
| **Postconditions (Success)** | {State guaranteed after successful completion} |
| **Postconditions (Failure)** | {State guaranteed after failure — e.g., "no partial writes; error logged with reason"} |
| **Trigger** | {Event or condition that initiates this use case} |

**Main Success Scenario:**

1. {Primary actor} {initiating action}
2. System {validates / processes / stores}
3. System {next step}
4. {Continue numbered steps for the complete nominal flow}

**Alternative Flows:**

- **A1 — {Condition title}**: At step {N}, if {condition}: {1–3 steps to handle the variant}. Resume at step {M} / Use case ends successfully.

**Exception Flows:**

- **E1 — {Error condition}**: At step {N}, if {error}: {error-handling steps}. Use case ends with failure; {postcondition (failure) enforced}.

<!-- Add more Use Cases (UC-02, UC-03, ...) for additional system-level flows. -->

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

## AI Pipeline Behavior

<!-- CONDITIONAL: Include only when the feature involves AI model interaction.
     Specify behaviors that are specific to AI components and cannot be expressed
     as pure user stories: model response handling, fallback, streaming, prompt safety.
-->

### Model Interaction Contract

| Behavior | Expected Outcome |
|----------|-----------------|
| Successful model response | {What the system does with the response} |
| Model timeout (>{X}s) | {Fallback or error behavior} |
| Rate limit (429) | {Retry strategy: max attempts, backoff} |
| Unexpected response format | {Validation and error handling} |
| Prompt injection attempt | {Sanitization and rejection behavior} |

### Streaming Behavior

<!-- If the feature uses SSE, WebSocket audio, or chunked responses -->

- **Stream start**: {What signals stream is open}
- **Nominal flow**: {Expected event/chunk sequence}
- **Stream interruption**: {Behavior on disconnect or cancellation}
- **Stream completion**: {Final event and cleanup}

## Non-Functional Requirements

<!-- Performance targets, security constraints, reliability expectations.
     All values must be quantifiable — no adjectives like "fast" or "reliable".
     A threshold over several files, calls or records names its unit: "at most +1,000 B in total
     across both files, not per file". Left unstated, the unit is read per item, so each item can
     pass a ceiling that their sum breaks.
     Mark "N/A" for categories that do not apply; do not delete sections.

     Each NFR carries an `NFR-{nn}` id. The test plan assigns each one a verification METHOD
     downstream — automated test, observability, manual, or accepted-unverified. A target the
     project's testing conventions forbid testing (performance and load targets, in projects
     that ban those categories) gets observability and a named metric, not a test. State the
     target here regardless; deciding how it is proven is not this document's job. -->

- **`NFR-01` Performance**: {e.g., "API response under 500ms at p95" | "N/A"}
- **`NFR-02` Security**: {e.g., "Requires JWT authentication with user ownership check" | "N/A"}
- **`NFR-03` Reliability**: {e.g., "Must handle WebSocket disconnects gracefully; reconnect within 3s" | "N/A"}
- **`NFR-04` Scalability**: {e.g., "Must support 100 concurrent sessions without degradation" | "N/A"}
- **`NFR-05` Observability**: {e.g., "All AI API calls logged with latency, token count, and model version" | "N/A"}
- **`NFR-06` Accessibility**: {e.g., "Every action works by keyboard alone; the checker finds 0 errors on each changed screen, and a person walks them once with a screen reader" | "N/A"}

## Scope

### In Scope

- {Specific deliverable 1 — concrete and testable; a document such as a report states its file type}
- {Specific deliverable 2}

### Out of Scope

- {What is left out, and why}: {later, with which task, or "no task yet" | not planned}

## Dependencies and Constraints

<!-- Prior art: pass this list to each sub-agent that does research for the document, and have each
     return name the definitions it takes over or changes. In one case a draft omitted reports that
     its own research had turned up, and gave a term a meaning unlike theirs: it came out only when
     the plan review asked what had been delivered before. -->

- {Existing feature or module this depends on}
- Prior art: {past specs, reports and tools that took on this question, each with its definitions, whether anyone measured its effect, and the definition this work takes over or drops | "none found: searched {where}"}
- {External service dependency and version/contract assumptions}
- {Known technical constraint that limits implementation choices}
- Rollback for changed data: {"none, fix forward" (the default when the user trusts the change) | "prepared, at a price the user accepted" | "N/A"}

<!-- A prepared data rollback costs a migration, a runbook section, a rehearsal at production size, its
     limits in writing and a review of all that. Before a requirement demands one, name this price and ask
     if the user would use it at all: one was built in full, then struck out by one sentence once they
     saw the price. Reverting code is separate and stays open: keep the migration and the mapping of the
     entity in the commit that reverts, so that no database that got the migration is left unable to
     migrate. -->
