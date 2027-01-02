---
name: spec-driven-dev
metadata:
  type: workflow
description: >
  Spec-driven development pipeline for medium and large tasks. Sizes a task that is not small,
  then guides creation of requirements, design, task decomposition, and verification-plan
  documents before implementation begins. Use when starting a new feature, a significant
  refactoring, or any task that is not small by the first page of `post-task-review`. Creates
  specs in .specs/{task-name}/ directory.
---

# Spec-Driven Development Pipeline

Needs the Core plugin. `KIT_CORE_PLUGIN_ROOT` is its installed folder: in Claude Code the `installPath` of the enabled
`lemmi-ai-kit-core@lemmi` in `claude plugin list --json`, from the entry without `projectPath`, else from this project's; in
Codex the path of the `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end. Write that folder into each command in place of `${KIT_CORE_PLUGIN_ROOT}`. A page "in the `x` skill" lies in that skill's own folder.

**A skill or a page you are sent to is not there?** Its plugin is off or not installed. Write `Not run: <step>. It needs the plugin
<plugin>: claude plugin install <plugin>@lemmi` (Codex: `codex plugin add <plugin>@lemmi`) in your report and go on. Skip nothing silently. The plugin is the part of a skill's full name before the colon.

## When This Skill Activates

> **Tip:** For raw product ideas that need shaping (assumption-challenging, UX content,
> team-readable task descriptions), run `/lemmi-ai-kit-planning:product-brief` first. It produces a
> `tasks/FEATURE-*.md` file that feeds naturally into this pipeline.

Activate at the start of any task that involves:

- Implementing a new feature or significant functionality
- Refactoring that changes how more than one part of the system behaves
- Adding new API endpoints with service and storage layers
- Architectural changes or new integration points
- Any request where the scope is ambiguous or large

Do NOT activate for:

- Simple bug fixes in one part of the system, whose cause is shown
- Adding a comment, logging, or renaming
- Documentation-only updates
- **Pure value-only configuration**: numeric threshold or timeout change in a single feature,
  no behavioral mode change (e.g., raising silence_duration_ms from 3000 to 3500, tightening
  a rate limit). These are not architectural decisions.

**Configuration changes that ARE subject to spec classification** (do not exempt these):
- A switched default model or provider mode (e.g., switching VAD type, toggling a behavior flag
  whose description says "architectural"): at least Medium, a one-line diff too.
- Adding a new session parameter to a shared protocol that multiple features must implement.
- Any configuration change that touches 2+ features or a shared cross-feature protocol
  (e.g., a realtime session config protocol).

## Task Size Auto-Detection

Before starting implementation, analyze the task to classify its size.

### Detection Heuristics

The four questions on the first page of `post-task-review` decide whether a task is Small. Read this table only after three times yes, when five lines cannot hold the plan, or for a switched default model or provider mode, which is at least Medium: 7 or more is Large, everything else Medium, a sum of 0 to 2 too.

| Dimension | Small (0) | Medium (1) | Large (2) |
|-----------|-----------|------------|-----------|
| **Features involved** | 1 existing | 1 with new components | 2+ features |
| **DB migrations needed** | No | Simple add column/table | Complex schema change |
| **New API endpoints** | 0 | 1–2 | 3+ |
| **Cross-feature communication** | None | Reads from another feature | New integration |
| **Architectural decisions** | None | Minor (pattern choice) | Major (new pattern) |

**Classification** (once this table is read, a sum of 0 to 2 is Medium; the first line below is the one the `AGENTS.md` files still quote):
- Total score 0–2 → **Small** — direct implementation, no spec needed
- Total score 3–6 → **Medium** — lightweight spec (spec + tasks + test plan)
- Total score 7+ → **Large** — full spec (requirements + design + tasks + verification plan)

See [references/size-detection.md](references/size-detection.md) for detailed examples. When a team map is among your loaded instructions (a `## Team map` block from an `AGENTS.md` or `CLAUDE.md`), or the task's files lie in more than one git repository, read [references/multi-service.md](references/multi-service.md) before you present the classification: it says when the multi-service sections apply and when to stop.

### Present Classification

After detection, present the classification to the user:

```
Task size: {SMALL | MEDIUM | LARGE}
Rationale: {the four answers, each yes with its reason; when the table was read, the score}
Proceeding with: {direct implementation | lightweight spec + tasks + test plan | full spec}
{Medium and Large only} Stops for your yes: {N} ({each by what it shows you}); the first {finish time}, all of it built {finish time} ({measured on <a run like it> | a guess})
{only when a team map, or the team's own description of its services, is found} Services touched: {N} ({names}); parties to changed contracts: {names | none}; multi-service sections {apply | do not apply}
```

If the user disagrees, accept their override without argument.

Then, before the task's first file (a spec document counts), record the review's start: `review_weight.py start --slug <task slug>` of `post-task-review` (its `references/effort-weights.md`, section 3, has the whole command). With no record every stop runs the full review, the spec's own gates included.

## Step 1.5 — What the Spec Takes from Outside

Before writing any spec document, if the task involves integrating **new external services or AI providers**, perform upfront research:

1. For each new external provider: fetch official API docs, verify SDK method signatures and parameter names
   against source (they change between versions: `speech_model`, `speech_models`), document capabilities and constraints.
2. If multiple providers serve the same capability, force an explicit **Multi-Provider Strategy** decision: single active provider (config-switchable),
   fallback chain, A/B test, or parallel comparison. Default to the simplest model (single active) unless the user escalates complexity.

**Any tool, new or not: "it cannot do that" is shown, not remembered.** Where the design rests on such a sentence, or on its opposite, name the line
of the installed version that shows it, or try it, in a scratch folder on made-up data. A trial speaks for the call you made and not for the tool: before
you write "cannot", look once in the tool's own help for another call, and name the one you tried. One that fails for want of an import, a sign-in or a
right says nothing, unless the same call works without the part in doubt; one that ran is right for today, and where the vendor's page differs, give both.
What nobody can show yet is a row of the risk table, and so is a trial that costs money, cannot be taken back or reaches others, until the person says yes.

## Step 1.6 — Ambiguity Scan (Medium and Large tasks; for a Small one the last row only)

Before writing any spec document, check the request's premises and scan for blocking ambiguities.
Skip this step for Small tasks, all but the last row of the table.

Read each sentence of a product request as a claim and check it, in the code or on data, before an
acceptance scenario rests on it. Put a false one in the Problem Statement with how it was found (read
in the code, or measured), and put to the requester only what the code leaves open. One request held
three false premises; two waves of read-only scouts, whose return had a required `premise_problems`
field (what in their brief did not hold), brought back 36 and 32.

Where its words allow another reading that would build something else, write down the one you took, a line each, at the head of the
first document's Problem Statement, and show these lines at the first stop, for the person to correct. No such words, no line. Form and
example: "How the Request Was Read" in `references/requirements-guide.md` of the `plan-critic` skill.

The request comes with a drawing (a wireframe, a mock-up, a page of a design file)? Read [references/screens.md](references/screens.md) now: each of its
parts is matched with the project's library before a file is planned, and a drawing you cannot open is reported as unread.

Ask at most **2 clarifying questions** to the user when **any** of these triggers apply:

| Trigger | Example |
|---|---|
| Multiple architecturally distinct solutions exist | REST vs WebSocket, sync vs async |
| A requirement states a goal without specifying constraints | "improve performance" — what target or SLA? |
| An existing interface is touched and backward compatibility is unclear | "update endpoint X" — must existing consumers keep working? |
| A scope or ownership assumption is being made | placing work in feature Y without confirmation |
| The request names a sample, population or case set, and the work would go beyond it | the request names 11 cases to validate on; the plan adds 5 more |
| A fix would switch off, delete or reset something the person uses | what do they want to keep? Ask it in one line before any plan of that fix, and meanwhile plan the fixes it has no bearing on, each the least change that serves new cases: of seven fixes fully planned ahead of the question, two were dropped, four shrunk and one built as planned |

Cap: ask the 2 most architecture-impacting questions if more triggers apply, the last row's always among them.

Do NOT ask about: naming, code style, error messages, test structure, or anything resolved by project convention. These are Minor plan-critic findings, not user questions.

If no triggers fire, proceed directly to the pipeline without asking anything.

## Pipeline by Size

> **File requirement**: All spec documents, with their diagrams, tables, reviews and scratch files, must be written to disk in `.specs/{task-name}/`, laid out as `references/spec-folder.md` in the `plan-critic` skill says.
> IDE-specific plan tools (if available) do not substitute for file creation.
>
> **The overview** (Medium and Large only; a Small task gets none, and a spec that passed a gate before its project got this rule finishes without one): `.specs/{task-name}/overview.md` is the first read of the reviewer (who approves each gate and agrees to changes after approval) and holds the spec's change log. Write it from `.ai/templates/overview.md` before the plan-critic step of the first gate and refresh it before that step of every later gate.
> At each STOP show it first, updated for anything the review changed, and name what is new since the last gate; then present the document. A project with no such template starts from `${KIT_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/ai/templates/overview.md`: say so when you show it. Sections, ids and the rules for changes after approval: [references/overview-and-changes.md](references/overview-and-changes.md).

### Small Tasks — Direct Implementation

Needs no document: follow the first page of `post-task-review`.

### Medium Tasks — Lightweight Spec

Create three documents (spec, tasks, test plan); a design document is added only when the Technical Approach runs past about 60 lines:

1. Create `.specs/{task-name}/spec.md`, with the optional `**Ticket:**` line under its title (`references/spec-folder.md` in the `plan-critic` skill, "The Ticket Line")
2. Start from `.ai/templates/spec.md`; a project without it, from `${KIT_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/ai/templates/spec.md`. It holds these sections, and `requirements.md` and `design.md` beside it the longer rules for each:
   - **Problem Statement**, **Actors** and **Acceptance Scenarios** (User Stories with Gherkin OR Use Cases)
   - **Screens**: a row for each state that somebody will see after the change, or the one line that none changes (`references/screen-list.md` in the `post-task-review` skill)
   - **Non-Functional Requirements** and **Scope**
   - **Technical Approach**, which opens with the smallest version that would do, and **Files to Create/Modify**. A change that shows somebody a screen says before any file is planned which part of the project's library of screen parts each element is built from, as the library's catalogue (Storybook, for one) names it
   - **Documentation Impact**, the spec's table of project docs to update (`references/human-docs.md` in the `post-task-review` skill says how to fill it)
   - **Risk Assessment**, with the way back
   - **Dependencies and Constraints**, with its Prior art and Rollback lines
3. **If the Technical Approach or Design section exceeds ~60 lines**, move it into a separate `.specs/{task-name}/design.md` file and link to it from spec.md. Keep spec.md focused on Problem Statement + Scenarios + Risk.
   - **Multi-service spec** (the classification says the sections apply): split `design.md` out at any length, with the three sections of [references/multi-service.md](references/multi-service.md), give `tasks.md` the task fields and plan tables of that reference, and at the STOP in step 8 list the decisions the graph exposes, if any, each with its options, before you ask for approval.
4. Create `.specs/{task-name}/tasks.md` — a task breakdown derived from the spec. Use `.ai/templates/tasks.md` as the starting template. Every file-to-modify in the spec should map to at least one task, and every row of the spec's Documentation Impact table becomes a task or an acceptance criterion of the code task, in the same PR as the code. An addition to the library of screen parts is a task of its own, before the screen that uses it, and done when its examples stand in the catalogue; with the QA pack, `lemmi-ai-kit-qa:component-stories` builds it. Identify parallel groups where possible.
5. Create `.specs/{task-name}/test-plan.md` — run the `lemmi-ai-kit-qa:test-planner` skill, which for a Medium task
   produces a single document carrying the case table inline. Use `.ai/templates/test-plan.md`. Its Affected Area (a Large plan's too) names who depends on the change, the existing tests that reach it, and what runs here and what in CI (which tests, `references/tests-by-area.md` in the `post-task-review` skill).
   Author it **in parallel with step 4**, then reconcile the two: every `TC-` gets an implementing
   task, and every task's `Test requirements` field names `TC-` ids, each with the assertion that fails today. Skip this step
   only when the change touches no executable code, and say so explicitly. No QA plugin: write no test plan, say in each task's `Test requirements`
   in words what its test must show, and put the `Not run` line into `overview.md`.
6. Self-review using the Spec Quality Checklist at the bottom of this file.
7. Write `overview.md` as set out above, then **run the plan-critic self-review** (the `plan-critic` skill) — full review over spec.md + tasks.md + test-plan.md (+ design.md if split out) and the overview, within its own run cap. If any Blockers or Questions remain, surface them in the presentation.
8. **STOP.** Show `overview.md` first, updated for anything the review changed, then present to the user for approval. Wait for explicit approval before continuing.
9. Only proceed to implementation after approval.

### Large Tasks — Full Spec

Create four documents, with a user approval gate after each. Requirements and design are strictly sequential. **Tasks and the verification plan are authored in parallel** — both derive from the same approved design, and neither is an input to the other until they are reconciled at the end.

**Before a stage of several review rounds, or a build the person waits for, say its plan:** the rounds you expect, the finish time of the next gate and of the whole spec or build, not of the next wave (from a measured run like it, else called a guess), the point where it can stop (required reviews done, scripted checks green, a round turning up Minors alone), what stopping there forgoes, and the costliest optional parts with the time each would free. Repeat the finish time with each status, and offer the stop when you reach it. In two specs the person had to ask how long it would take, and in a third they asked for more speed twice, the second ask following the cut of two parts.

1. **Requirements**: Create `.specs/{task-name}/requirements.md`
   - Use `.ai/templates/requirements.md` as the starting template
   - Fill in all sections based on task analysis and codebase exploration
   - See `references/requirements-guide.md` in the `plan-critic` skill for Gherkin syntax, actor identification, adversarial scenario generation, and AI pipeline patterns, and `references/screen-list.md` in the `post-task-review` skill for its section "Screens"
   - Write `overview.md`, then **run the plan-critic self-review** (the `plan-critic` skill) — full review, within its own run cap. If any Blockers or Questions remain unresolved, surface them in the presentation.
   - **STOP.** Show `overview.md` first, updated for anything the review changed, then present to user. Wait for explicit approval before continuing.

2. **Design**: Create `.specs/{task-name}/design.md` (only after requirements approved)
   - Use `.ai/templates/design.md` as the starting template; its table of screen elements comes before the files, as in step 2 of a Medium task
   - Reference the requirements document for acceptance criteria
   - See [references/design-guide.md](references/design-guide.md) for writing guidance, and `references/human-docs.md` in the `post-task-review` skill for the spec's Documentation Impact section, which plans every project doc update
   - **Multi-service spec** (the classification says the sections apply): add the service dependency graph, the contract table and the cross-service flows as [references/multi-service.md](references/multi-service.md) defines them, and at this gate list the decisions the graph exposes, if any, each with its options, before you ask for approval
   - Refresh `overview.md`, then **run the plan-critic self-review** (the `plan-critic` skill) — full review, within its own run cap. If any Blockers or Questions remain unresolved, surface them in the presentation.
   - **STOP.** Show `overview.md` first, updated for anything the review changed, then present to user. Wait for explicit approval before continuing.

3. **Tasks**: Create `.specs/{task-name}/tasks.md` (only after design approved)
   - Use `.ai/templates/tasks.md` as the starting template
   - Derive tasks from the design document; an addition to the library of screen parts as in step 4 of a Medium task
   - Ensure every acceptance criterion maps to at least one task, and every row of the spec's Documentation Impact table becomes a task or an acceptance criterion of the code task, in the same PR as the code
   - Identify parallel groups and dependencies
   - **Relevance audit — for each task, state what it recovers and THROUGH WHICH MECHANISM,** as an
     explicit audit: a plan correctly derived from its root causes can still leave the largest one
     unaddressed. Measured: the task written for the biggest of three causes of a 41% funnel loss
     delivered a machine-readable reason on the API's event payload and error body, **the front end
     rendered neither**, and nothing user-visible changed. A task whose mechanism terminates in
     another team's repo is **enablement, not a fix**: label it so and name who owns the other half.
   - **Name in each task who reads what it changes: the route, the answer, the folder of tools.**
     Stubbing a route breaks the tests that drive it, and a new member of an answer breaks every
     test that pins the exact member list, so the task lists each such test with what it keeps (moved
     and marked as waiting for the real route, updated in the same change, or retired). The contract
     tests show them: grep them for "exactly" and for the member names.
   - **Before the gate, try out every task that copies a tool folder to a tracked place:** search the
     code to copy for each path it reads or writes (`open`, `read_text`, path constants), run one copy in
     a temporary directory and `git check-ignore` its output folders, and list on the task's Files lines
     what was missing: files, ignore rules, path fixes. Five review rounds of one plan overlooked a README
     read by the copied selftest, a hard-coded path, output folders left unignored and a script that three
     more tasks had to extend; only opening the files showed them.
   - **Any post-review amendment re-opens the completeness dimension:** plan-critic's "every adopted
     item → a task" check passed *when it ran*, and nobody re-runs it for what prose adopts later.
     Seen together: a rider with **no implementing task**, and a measurement contract promising a
     detector **no task builds**. After adding any section, rider or decision, tick it against
     `tasks.md` at once (a new task, or an explicit "no task because…"), and end every spec-amending
     turn with "does each new noun, and each instrument the spec promises, have a task?"
   - **Multi-service spec:** give every task the Repository, Write scope, Contracts and Stream fields and add the Streams and the Merge and deploy order tables ([references/multi-service.md](references/multi-service.md)); the plan-critic pass below then also runs its Steps 2.7 and 2.8
   - Refresh `overview.md`, then **run the plan-critic self-review** (the `plan-critic` skill) — completeness-only pass (Dimensions 4–5 and Step 2.10 only, and for a multi-service spec Steps 2.7 and 2.8, as above), within its own run cap. If any Blockers or Questions remain unresolved, surface them in the presentation.
   - **STOP.** Show `overview.md` first, updated for anything the review changed, then present to user. Wait for explicit approval before implementation.

4. **Verification plan**: run the `lemmi-ai-kit-qa:test-planner` skill (only after design approved — **in parallel
   with step 3**, not after it). No QA plugin: as in step 5 of a Medium task
   - Produces `.specs/{task-name}/test-cases.md`, then `.specs/{task-name}/test-plan.md`, each with
     its own STOP gate. Templates: `.ai/templates/test-cases.md`, `.ai/templates/test-plan.md`
   - Conditions are **harvested by id** from requirements (`AC-`, `UC-`, `NFR-`), never restated.
     A second copy of a Gherkin scenario is a second source of truth that drifts on the first edit,
     and nothing in this pipeline cross-checks the two
   - Every case gets exactly one owning level, and every expected result cites the id it derives
     from: an uncited expected value is a document defect, for the reason test-planner's Step 4 gives
   - Refresh `overview.md`, then **run the plan-critic self-review** (the `plan-critic` skill) — verification pass, within its
     own run cap
   - **Reconcile against `tasks.md` once both exist.** Bidirectional, and it is this stage's
     completion gate: every `TC-` has an implementing task or a named out-of-scope owner, and every
     task's `Test requirements` field names `TC-` ids, each with the assertion that fails today. The two are written
     blind to each other: `spec-lists` (`plan-critic`, Step 2.10) names what does not meet. Run it after each round of fixes too
   - **STOP**, at the test-cases gate and again at the test-plan gate. Show `overview.md` first, updated for anything the review changed, then present to user. Wait for explicit approval before implementation.

5. Once all four documents are approved, have them read together once (the `plan-critic` skill, When This Skill Activates). Log each fix as a `CH-` row. When the fixes changed the documents, first have that diff read once more and log its fixes too. Then, if a row is a `scope` change, or a `design` change in no class the reviewer delegated, put these to the reviewer in one message and wait for the answer. Only then proceed to implementation.

**Skip step 4** when the design touches no executable code (documentation-only or pure-config
changes). Say so explicitly rather than silently omitting it.

## Stage Approval Protocol

**Ask in the person's words, not the process's,** in the line `Needed from you:` that opens the reply. Call a document by what it does for their goal ("the steps I will build", "how I check it before you run anything"), ask one yes or no for the whole step beside any open `Q-` question, say what a yes begins, and leave spec terms and ids to the report under it. At one gate every id was explained and two of the three questions were still not understood: the barrier was words like "design" and "tasks".

**A Large spec's big decisions are asked first, each by itself.** At the requirements and the design gate, look for a decision in the document that is dear to undo, reaches many places, changes what a thing is, or that you are unsure of. Ask at most three, before the yes to the document, each with its options (the smallest version among them), what each costs, and your recommendation. That yes does not cover a decision so asked: only the pick does. Often there is none: say so, and ask no small one to be safe. One question asked apart got another answer than the recommended one, and five tasks were opened again.

Every STOP gate in the pipeline above expects one of five responses from the user:

| Response | Action |
|----------|--------|
| Explicit approval of the documents shown ("approved", "looks good", "proceed") | Record it in `overview.md` as a dated event naming who approved, give the decisions of this gate the same event, then advance to the next stage; a "proceed" is never the pick of an open `Q-` question, so ask each one in the dialog and record only the explicit pick |
| Revision request ("change X", "add Y", "remove Z") | Enter the review cycle |
| Silence or ambiguous response | Ask again, in the words above, whether they approve or want changes |
| The gate handed over ("decide it without me") | With the Orchestration pack, a panel that is given the code, not only the documents. First gate: plan-critic's run 2 reader with its planted false claim (a fresh reader for a Medium spec too), then 3 judges (product, engineering, adversary) plus an arbiter; each later gate: that reader as the challenger, and one judge. Without Orchestration, that one reader gets the code and you decide on its findings. In one spec the two panels cost 1.7M and 0.9M sub-agent tokens, and even the smaller one caught four Majors missed by the author and both of the drafters. Record an answer as `decided <date>` and an approval as `approved <date>`, both `by the panel on <who>'s delegation` (without Orchestration `by the session on <who>'s delegation`), never as the user's own |
| The gate waived ("go on without my yes", "skip this stop") | Nobody decides in the user's place, so nothing is approved: record `waived <date> by <who>: "<their words>"`, and go on. It holds for the stops their words name, else for this one. An open `Q-` question stays open, and what it blocks waits. "Back on Monday" is no waiver: do what needs no answer. Waived or handed over? Take it as handed over, which has the document read. Never offer a waiver or ask for one |

A change of `scope` stops the work after a waiver and after a hand-over too.

**Read the free text of every dialog answer before going on.** Four such answers in two specs changed the scope or a rule: log each as a revision of the document shown, or, when it changes an approved one, as a `design` or `scope` row ([the three kinds](references/overview-and-changes.md#the-three-kinds)), agreed by that answer. An option left unticked is an open question: ask once more with concrete alternatives, and neither drop nor apply it. Use the dialog from the first stop, no more than three questions per go (a long message of numbered questions was not read as questions), one thing in each, with a case where the answer changes what somebody sees and room for "I do not know" (then ask who can tell, and by when), and list the simplest path, with its measured cost, among the options, so nobody must counter with a question to get it.

### Review Cycle

When the user requests a change:

1. **Evaluate the change before applying it.** See the Challenge Protocol below if the change raises a concern.
2. **Apply valid changes**: update the spec file on disk and the overview with it, then re-present the updated document with a brief summary of what changed (e.g., "Updated: removed the Redis caching option from Alternatives; tightened AC-3 to include the 401 error case").
3. **Wait for approval again.** The cycle repeats until the user explicitly approves the document.

### Challenge Protocol

When a requested change is technically questionable — it conflicts with the project's architecture conventions, reverses a decision approved in an earlier stage of this spec without explanation, removes the only mitigation for an identified risk, or would add implementation code to the spec — raise the concern before applying anything:

1. **State the conflict clearly**: name the specific constraint it violates (e.g., one of the project's architecture conventions, the earlier approved decision, the risk entry in the spec).
2. **Propose an alternative** if one exists.
3. **Wait for the user to respond.** They may have context the AI lacks.
4. **After the user responds**:
   - If they provide justification: accept the change, apply it, re-present.
   - If they simply insist without new information: apply the change, add a D row to the overview whose Approval reads `user override <date>`, re-present.
5. **Never challenge the same point twice.** Once the user has responded, the discussion is closed.

### What the AI does NOT challenge

- Naming preferences, wording choices, or ordering of sections
- Scope changes within reason (the user may have new information about requirements)
- Technology choices that are a matter of preference rather than correctness

## Executing & Resuming a Spec

- **Acceptance scenarios outrank tactic prose.** Gherkin scenarios and the risk table encode
  decisions at higher fidelity than tactic sketches — an "accepted risk" row reveals which
  over-constraint the author consciously chose. Derive each edit from the scenarios first, use
  tactic prose as implementation hints, resolve any divergence in the scenario's favor, and record
  the interpretation in the overview's Changes after approval at execution time.
- **A parenthetical "reuse X's exact type" loses to the spec's own NAMED PRECEDENT.** When a spec
  gives both a detail to copy *and* a named precedent for the same behavior, verify that the detail
  produces the required outcome before trusting it: the precedent is likelier to be the one that
  works. Measured: a spec told the new endpoint's ownership check to reuse a neighbour's "exact
  exception type" (a bare `PermissionError`), while its Security NFR named `GET /orders/{id}` as the
  pattern. The builtin has **no entry in the exception→HTTP map**, so it would have surfaced as an
  unhandled 500 instead of the required 403, to which the precedent's `OrderAccessDeniedError` IS
  wired. Grep that map (a decorator or middleware holds it) before copying an exception type, and
  record the resolution as a `CH-` row in the overview with **both** readings, not only the one taken.
- **Resuming mid-pipeline: every "Done" status line in `tasks.md` is a prior session's CLAIM, and
  one entry can mix true and fabricated claims** — so neither blanket-trust nor blanket-redo is
  right. Before building on a load-bearing "Done", grep for each claim's concrete artifact (test
  symbol, fixture field, doc marker): claims whose artifacts exist stand; absent artifacts get
  re-done. Record corrections in the overview (supersede, don't silently overwrite history).

## Phased Execution for Large Tasks

Large tasks that affect multiple independent concerns or can reach a consistent intermediate
state may benefit from phased execution. Phasing reduces the context each AI session must
hold, introduces intermediate quality gates, and catches drift before it compounds.

### When to Phase

After writing the design for a large task, assess whether phasing would help.

**Phase when ALL of these are true:**
- The task affects 2+ independent concerns (different features, layers, or subsystems)
- At least one intermediate state exists where the system is consistent and testable
- Later phases build on earlier phases without invalidating them

**Do NOT phase when ANY of these are true:**
- The change must be atomic (e.g., a migration from one API pattern to another across all features)
- All tasks share the same files and cannot be meaningfully separated
- The task is large by file count but single-concern (e.g., adding the same field to 15 entities)

Phasing helps? Read [references/phased-execution.md](references/phased-execution.md) before you write `tasks.md`, and again at the start of each phase: how to cut the phases, how to run one, what the next one is handed, with a decision tree and examples.

### Quality Gate Levels

| Level | When to Use | Steps |
|-------|-------------|-------|
| **Light** | Simple phases (2–3 tasks, single layer) | Lint + quick self-review |
| **Standard** | Default for most phases | Steps 1–6 of post-task-review |
| **Full** | Final phase, or phases with cross-feature impact | Full post-task-review, every step |

Every gate report is a completion event: whatever the level, Step 9 of `post-task-review` runs
inline, as a step of the gate, before the report is written, and a step the level leaves out is
named in the report as left to the full review; the full review runs as its own top-level step
after the workflow ends, and that run is the one that counts for any step a gate left out.

## During Implementation

When implementing from a spec (phased or non-phased):

- No record of the review's start yet (Present Classification, above)? Make it before the first code edit: one made later can print `light` over code committed before it
- Work through tasks in dependency order, and run the nearest tests after each step; the whole area waits for the end (which tests, `references/tests-by-area.md` in the `post-task-review` skill, "2. When")
- Mark each task as complete in the tasks document when done; a task that carries a row of the spec's Documentation Impact table updates that doc as built, not as designed (`references/human-docs.md` in the `post-task-review` skill)
- A screen built from a drawing is laid beside it, part by part, before its task is marked complete ([references/screens.md](references/screens.md), sections 7 and 8)
- If implementation reveals that the spec needs changes, sort each change into one of three kinds and log it in the overview's Changes after approval ([references/overview-and-changes.md](references/overview-and-changes.md#the-three-kinds)): a detail is only logged, a design change edits the approved text under a marker and waits for the reviewer's agreement (in a class of decisions the reviewer delegated it goes on, its Agreed cell `delegated (<ruling, date>)`), a scope change stops the work. A change that touches an AC-, UC- or NFR- id, a Files NOT to modify entry or the text of an approved document is never a detail. Before you log a detail, search the approved documents for what the change alters (same reference). A spec that passed a gate before it had an overview keeps logging in its tasks.md Deviations Log
- If scope grows beyond the original spec, stop and discuss with the user
- Optional: a task may run in two execution lanes, development and tests, joined by a red-then-green gate, also over a stack of layers; see [references/execution-lanes.md](references/execution-lanes.md)

## Closing a Spec — self-review, then retire

A spec is not finished when its last task is ticked. Two steps close it, in order:

1. **Self-review — `post-task-review`** (mandatory at every completion event, at the weight its `review_weight.py` prints, a Small task closed
   by the first page of `post-task-review`; a tiny change is no completion event; a spec's own close gets the full pass). Its
   step 4 self-challenge, step 7 documentation-impact sweep (its 7a ticks the spec's Documentation Impact rows before the matrix sweep, and an unticked row is a finding) and step 9 CLOSE self-challenge (a
   separate, later pass than step 4) are what catch the defects the
   implementation pass cannot see, because they check the work against the *approved scenarios* and
   against every doc that cites the changed files. Phased specs run the gate levels in
   § Quality Gate Levels; the final phase always gets the Full pass. The close also runs `spec-lists` once more (`plan-critic`, Step 2.10), for a multi-service spec `spec-check` too (its Step 2.8; each finding is repaired or named in the closing report), and checks the overview's Changes after approval: every `CH-` row has its kind, its agreement and what was updated, and the closing report lists the rows ([the close](references/overview-and-changes.md#the-close)).

2. **Retire — `initiative-cleanup`** (approval-gated, destructive). Settles the board rows against
   `git grep`, writes the forward plan **before** anything is deleted, partitions every deletion
   target per file into tracked vs untracked, and runs the comment pass. **`initiative-cleanup` owns
   the disposition rules — do not decide a spec's fate here.** Before it deletes a spec (the `delete` choice, or none recorded), copy the overview's D and CH rows into the PR description (or the commit body when there is no PR). `initiative-cleanup`'s gates:
   - **What KIND of artifact is it?** The implemented/not-implemented question below reaches a
     **spec** and nothing else — a dispatch brief describes no code, so it can never satisfy it.
     Scaffolding, rollback anchors, instruments and results are each dispositioned by their own
     life-ending condition. Skipping this axis is how one run left 136 of 157 files uncategorised
     and still reported success.
   - **Implemented?** (specs only) Prove it by content (`git grep -l '<symbol>' <ref>`), never by
     ancestry — a squash-merge makes the original SHAs non-ancestors while the code is in `dev`. Not
     implemented ⇒ `parked` with a revival trigger, never deleted.
   - **References repointed?** Sweep every inbound citation and repoint it *before* removal, then
     re-sweep to zero. No build fails over a dead reference.

**For a multi-slice initiative** (several specs, several branches), the topology is decided *before*
the first commit by `stacked-pr-planner`, and `orchestrate` § "Plan first" invokes it. A spec that
will land across more than one PR names its layer there rather than discovering it at commit time.

## State Contract

- **State location:** `.specs/{task-name}/`
- **State files:** `overview.md`, `requirements.md`, `design.md`, `tasks.md`, `spec.md`, `test-cases.md`, `test-plan.md`
- **State transitions:** draft → reviewed (plan-critic) → approved (user) → implementing → completed
- **Cleanup:** owned by `initiative-cleanup`, not by this skill, and gated on § Closing a Spec's two
  checks; the last bullet of § Spec Storage Convention says what is deleted, what is kept, and why

## Spec Storage Convention

- All specs live in `.specs/{task-name}/` at the project root
- `{task-name}` is the task's slug, as the Task documents section of AGENTS.md defines it (e.g., `voice-recording-upload`)
- **What happens to a shipped spec is the team's choice.** The project records it in its AGENTS.md, below its `### Project rules` heading, as one line, `Shipped specs: <label>`, where the label is `delete`, `commit with the code`, `separate specs repository` or `keep untracked`. With no such line, today's rule applies: the bullets below, as written, except for a team project's spec, which follows [references/multi-service.md](references/multi-service.md#a-team-projects-specs), "A team project's specs". `references/spec-folder.md` in the `plan-critic` skill, "Shipped specs: the team's choice" has the table of what each label means, the warning about `delete`, and where the name of a private folder goes.
- **Track the spec — but commit it WITH the implementing code, never ahead of it.** `.specs/` is not
  gitignored, yet a new file there stays untracked until `git add`, and an untracked spec is a single
  copy with no history, so it must reach a commit. **The timing is the part that is not negotiable:**
  together with, or after, the code it specifies. Committed ahead, a spec publishes a plan as though
  it were a decision that shipped, and the next session reads it as the state of the tree. Verify
  when the code commit is prepared: `git ls-files --error-unmatch .specs/{task-name}/spec.md` → exit 0.
  > **A project may override this and keep `.specs/` untracked entirely** (`.gitignore`, or
  > `.git/info/exclude` for a local-only ruling). Check the project's own rules before planning a
  > spec commit — where such a ruling exists it wins, and this bullet is the thing to stop
  > following. Say which you are under.
- **A multi-service spec is the exception to that timing.** It lives once, in the workspace's tracked location, never in a service repository, and is committed once, when all its documents are approved and the user asks for it, before development starts. [references/multi-service.md](references/multi-service.md) has the rule and its reason, and says when to stop because git does not track that location
- **Disposition at the end is `initiative-cleanup`'s call, and it inverts the intuition:** a spec whose work SHIPPED gets deleted under the `delete` choice or when none is recorded (the code and its tests are the truth; relocate anything durable to the code-adjacent home and leave a changelog pointer, or it becomes a second source that drifts), and is not deleted under any other recorded choice; a spec that was ABANDONED or parked is KEPT, with its revival trigger, because it carries the decision **not** to build, which stops the next initiative re-deriving it. See § Closing a Spec. Never delete a spec whose work was not implemented, and never delete one without first repointing every inbound reference

## Spec Quality Checklist

Before presenting a spec for approval, verify:

**Structure & Architecture**
- [ ] Files-to-modify and files-NOT-to-modify are explicit; the spec's Documentation Impact table is filled, or reads `None: searched <where> for <what>.`
- [ ] Risk assessment identifies at least one risk
- [ ] Alternatives section is filled in (at least one alternative considered; in a Medium spec, the smallest version under Technical Approach)
- [ ] Design follows the project's architecture conventions
- [ ] No implementation code in the spec documents
- [ ] Task dependencies form a valid DAG (no circular deps)

**Acceptance Criteria & Scenarios**
- [ ] All acceptance scenarios use a valid format — Gherkin (user-facing/goal-driven) OR Use Cases (system/technical flows)
- [ ] Gherkin: every Feature block has at least one happy-path scenario and one error/edge-case scenario
- [ ] Gherkin: `Background` used for shared preconditions where 2+ scenarios repeat the same Given steps
- [ ] Gherkin: `Scenario Outline` used for parameterized variants instead of duplicated scenarios
- [ ] Use Cases: every Use Case has at least one Exception Flow (happy-path-only Use Cases are incomplete)
- [ ] Use Cases: Postconditions (Failure) stated, enforcing invariants (no partial writes, error logged)
- [ ] Actors identified in the Actors section for all features with user-facing or multi-agent interaction
- [ ] Adversarial coverage applied — Gherkin error Scenarios OR Use Case Exception Flows answer the 5 boundary questions (auth, validation, AI failure, race condition, resilience)
- [ ] Stable ids present — every Gherkin Scenario carries an `@AC-{nn}` tag, every Use Case a `UC-{nn}`, every NFR an `NFR-{nn}`. Downstream documents cite ids; a citation to a title dies silently when the title is reworded

**Verification** *(Medium and Large tasks whose design touches executable code. A test plan needs the QA plugin, `claude plugin install lemmi-ai-kit-qa@lemmi` (Codex: `codex plugin add lemmi-ai-kit-qa@lemmi`). Without it, only that each task says in words what its test must show, and that `overview.md` holds the `Not run` line)*
- [ ] A verification plan exists — `test-plan.md`, plus `test-cases.md` for Large
- [ ] Every condition cites a source id, and no Given/When/Then text is copied from requirements
- [ ] Every condition names the design technique used to expand it into cases
- [ ] Every case has exactly one owning level; upward moves carry a written reason and exclusions are stated
- [ ] Every expected result cites the id it derives from — zero cases marked `[UNGROUNDED]`
- [ ] Every NFR has a verification method, and no category the project's testing conventions ban is assigned `automated`
- [ ] A feature that reads files its authors did not write has a real-data trial planned before any independent verifier runs, its bar set before the run (`test-planner`, Step 2)
- [ ] Deliberate non-coverage is stated with risk bands and rationale
- [ ] Reconciliation with `tasks.md` is complete in both directions, or explicitly marked pending

**Requirements Output Contract** — a requirements document is READY when ALL of the following are true:
1. Every Gherkin Feature has at least 2 Scenarios (1 happy path, 1 error); every Use Case has a Main Success Scenario + at least 1 Exception Flow
2. Every Gherkin Scenario has exactly one `When` step (single trigger, not compound); every Use Case has a single Trigger
3. No Gherkin Scenario exceeds 7 steps; no Use Case Main Success Scenario exceeds 10 steps
4. All actors referenced in scenarios or use cases appear in the Actors section
5. NFRs have numeric or boolean targets — no adjectives without a threshold; a threshold over several items says whether it is in total or per item, with its unit beside the number

## Spec Authoring Lessons

- **Coordinate overlapping prompt-section edits**: before editing a prompt section, grep `.specs/*/`
  for other in-flight specs targeting the same section; land them in a known order and re-verify the
  first spec's edits survived after the second.
- **Out of Scope / Future Impact**: when an excluded item will plausibly become in-scope and affects
  interfaces/data models, analyze its design impact now (a "Future Impact" note) — "out of scope for
  implementation" ≠ "out of mind for design."
- **NFRs under uncertainty**: for features with new/unknown external deps, use "target with
  uncertainty" ("Target: <10s based on the provider's documented speed; verify in impl"), not a
  fabricated hard SLA. Reserve hard SLAs for measured or contractual behavior.
- **Strategy-boundary safety nets**: when two implementations of one protocol have intentionally
  different fault-tolerance, name the difference in words in BOTH module docstrings AND in the spec
  section, which alone holds the reference, so reviewers don't "fix" the asymmetry as drift.
- **Multi-file mechanical edits**: prefer numbered-plan + parallel executor agents (exact insert
  texts, file allowlists, machine-checkable self-checks) + an orchestrator diff pass over one long
  sequential pass (identical text in many files: one script asserting one hit per file instead).
