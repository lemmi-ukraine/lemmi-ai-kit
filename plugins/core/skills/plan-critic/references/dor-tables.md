# Definition of Ready (DoR) Pre-Flight Tables

Answer each verification question with evidence from the document — "Yes (evidence)", "No", or "Unknown". Any "No" or "Unknown" becomes a finding with the pre-assigned severity.

## Requirements DoR Table

Apply when reviewing `requirements.md` or `spec.md`:

| Verification question | If "No" or "Unknown" | Severity |
|-----------------------|---------------------|----------|
| Does the problem statement explain *why* with measurable impact or user pain? | Completeness — problem rationale missing | Major |
| Are all actors identified (who initiates, who is affected)? | Completeness — actors undefined | Major |
| Do all acceptance scenarios use a valid format — either Gherkin (User Stories with Given/When/Then) OR Use Cases (Main Success Scenario + at least one Exception Flow)? | No verifiable criteria — plan cannot be tested | Blocker |
| Does every acceptance scenario have adversarial coverage — Gherkin error Scenarios OR Use Case Exception Flows? | Missing adversarial coverage | Major |
| Are AI-specific behaviors specified where the feature involves AI model interaction? | Missing AI failure contract | Major |
| Can a test be written for each scenario or use case step independently? | Criteria are not independently verifiable | Major |
| Do NFRs have quantifiable targets (no adjectives: "fast", "properly", "good")? | Vague non-functional requirements | Minor |
| For every business object the change creates, or whose lifecycle or states it changes, are create, read, update, delete or deactivate, and list (filters, sorting, paging) each specified or declared out of scope? An operation neither specified nor excluded is a proposal for the user, never added scope. | Completeness — an operation neither specified nor excluded, most often delete, deactivate or list | Minor, report-only |
| Do the acceptance criteria reflect the latest decisions (the overview's Open questions, the ticket's later comments, the cited sources' current versions), with no decision since reversed still standing? Where the ticket or a source cannot be read here, answer `not checked: {source} not available`, not "Unknown". | Currency — a requirement overtaken by a later decision | Minor, report-only |
| Outside the NFR targets (the row above covers those), does every quality have a measure and a reference point, every requirement statement and When step an actor and a trigger (a Then step names its observable and its value instead), every quantity and reference a specific value (not "some fields"; "as now" only when it names the test or document that pins the current behaviour), and every term two readers could read differently a definition? | Ambiguity — two readers would implement it differently | Minor, report-only |
| **Screens**: is there a row for each state that a person will meet, or the line that no screen changes, with its search? Put the questions of `references/screen-list.md` in the `post-task-review` skill to each screen, and name each state that has no row. | Completeness — a state of a screen that nobody approved | Minor, report-only (trial from 2026-12-31) |
| Are scope boundaries explicit — both in-scope deliverables and out-of-scope exclusions? | Scope ambiguity | Minor |
| Are dependencies and constraints identified? | Implicit assumptions | Minor |

## Design/Plan DoR Table

Apply when reviewing `design.md`, `spec.md` (combined), or any implementation plan:

| Verification question | If "No" or "Unknown" | Severity |
|-----------------------|---------------------|----------|
| Does every Gherkin scenario or Use Case (main flow + alternatives + exceptions) map to at least one implementation task? At a Large spec's design gate, with no `tasks.md` yet, answer `not yet available: tasks.md is written after this gate`: that answer raises no finding, and the question is asked at the tasks gate (Dimension 5). A Medium `spec.md` reviewed with its `tasks.md`, or a bug-fix plan, is asked as written: the new answer is not allowed there. | Orphan requirements — untraceable to work | Major |
| Does the risk assessment cover AI-specific risks where the feature involves AI? | Missing AI failure modes in risk model | Major |
| **Covered by** — for a spec's `design.md` or a Medium `spec.md` (never a bug-fix plan): could each check that the plan names for a row of its risk table fail if that row's mitigation broke (a volume test named for a streaming mitigation may never show rows streaming)? Read the check wherever the plan names it: in `Covered by`, in the row's mitigation or elsewhere, with or without that column. Raise one finding per document, naming its rows, for named checks that could not fail. A row the plan names no check for, an accepted risk (`accepted-unverified` with its reason) and a table with no `Covered by` column raise no finding by themselves. | A risk linked to a check that would stay green when the mitigation broke: the mitigation is a claim nothing would show failing | Minor, report-only (trial from 2026-12-09) |
| Is there a rollback strategy for schema changes or API contract changes? A stated `none, fix forward` for a schema or data change the user is sure of is a Yes; silence is a No. | Missing rollback path | Major (if DB/API touched) |
| Does the testing strategy cover scenario-level or use-case-step verification? At a Large spec's design gate, with no verification plan yet, answer `not yet available: the verification plan is written after this gate`: that answer raises no finding, and the question is asked at the verification gate (SKILL.md Step 2.6, step 3). A Medium `spec.md` reviewed with its test plan, or a bug-fix plan, is asked as written: the new answer is not allowed there. | Untestable plan | Major |
| Are the files to create and files to modify explicitly listed? | Implicit scope | Minor |
| Are external AI service integration points documented with their failure modes? | Missing failure contract at AI boundary | Major |
| **Documentation Impact** — for a spec's `design.md` or a Medium `spec.md` (never a bug-fix plan): is the spec's Documentation Impact table filled, or does it read `None: searched <where> for <what>.`? A bare "none" is a No. | Completeness — a doc update nobody plans, left to the review after the code or never made | Minor, report-only (trial from 2026-12-01) |

## Verification DoR Table

Apply when reviewing `test-cases.md` or `test-plan.md`. Pair it with Dimension 6. Not for a
ticket-entry `checklist.md`: Dimension 6 covers it at its level.

| Verification question | If "No" or "Unknown" | Severity |
|-----------------------|---------------------|----------|
| Does every expected result cite the `AC-`/`UC-`/`NFR-` id or design contract it derives from? | Ungrounded assertions — the document encodes invented expectations that read as specific | Blocker |
| Does every cited id actually exist in `requirements.md`? (verify by grep, not by reading) | Fabricated citation — traceability is decorative | Blocker |
| Does every case have exactly one owning level? | Duplicate coverage — same assertion maintained at several levels, no authoritative failure | Major |
| Does every condition name the design technique used to expand it? | Arbitrary case count — coverage that looks systematic and is not | Major |
| Does every NFR have a verification method (`automated`/`observability`/`manual`/`accepted-unverified`)? | Unverifiable non-functional requirement | Major |
| Is any test category the project's conventions ban assigned `automated`? | Plan produces work that must be deleted on sight | Major |
| Is every `TC-` owned by an implementing task or a named out-of-scope party? | Planned verification nobody will perform | Major |
| Does every task's `Test requirements` field name `TC-` ids, each with the assertion that fails today and the value it gets? | Reconciliation incomplete — the two parallel documents never met, or a test may be red for another reason than its own | Major |
| Is deliberate non-coverage stated with risk bands and rationale? | Silent gaps indistinguishable from oversights | Major |
| Are risk bands taken from `design.md`'s existing Likelihood/Impact scores? | Two competing risk models in one spec | Major |
| Is any Given/When/Then text copied from `requirements.md` rather than cited? | Second source of truth; drifts on first edit | Major |
| Are upward level moves justified and excluded levels named? | Level drift toward slow, brittle high-level tests | Minor |

## Overview DoR Table

Apply at every gate of a Medium or Large spec, beside whichever table above applies; at a Large spec's tasks gate it is the only DoR table. The rules it checks are in `references/overview-and-changes.md` in the `spec-driven-dev` skill: "Ids and the one writer", "Approvals are events" and "Size". A spec that was under way before its project got the overview rule has no `overview.md` and is not asked ("A spec that was already under way" in the same reference).

| Verification question | If "No" or "Unknown" | Severity |
| --- | --- | --- |
| Is every D-, Q- and CH- id cited in the spec's documents defined exactly once in `overview.md`, and every R- id exactly once in the risk table (`design.md`; `spec.md` for a Medium spec)? Check by grep, as SKILL.md's Step 2.6 checks citations: extract each cited id in its bare form, leaving out the `**Ticket:**` line (a tracker key there is not an id), then count the table rows whose first cell is that id, in `overview.md` for a D-, Q- or CH- id and in the risk table for an R- id. | Id that does not resolve — a decision, question, change or risk nobody can look up, or two things under one number | Major |
| Is the overview current: does every spec document in the folder other than the overview have a Documents row, does every approval given have a dated event (`approved <date> by <who>`, never a status), does every decision the reviewed document proposes have a D row, and does every question it leaves open have a Q row? | Currency — the reviewer reads the overview first and takes it as current, and it is not | Minor, report-only (trial from 2026-12-01) |
| Is the part of `overview.md` above `## Changes after approval` at most about 60 lines? Count it; report a count over 60. | Size — the index has grown into one more document to review | Minor, report-only (trial from 2026-12-01) |
