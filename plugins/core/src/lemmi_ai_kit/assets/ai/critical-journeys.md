# Critical Journeys

> The few end-to-end journeys whose failure costs the most, step by step, with the case that
> covers each step. A change that touches one of these steps is verified more strictly than any
> other change, and this file is where that strictness is anchored.
>
> **Owner:** {the one person, by name or role, who applies changes to this file}
>
> **Who reads it:** `test-planner` reads it to decide what a change owes each step it touches, and
> a review that judges coverage reads it the same way; `requirements-review` reads it to set a
> severity floor for a finding on a listed step; `test-case-review` reads it to check that a touched
> step has the case it owes; `release-readiness` reads it to re-classify each step against a release
> candidate's actual change and to check that a touched step has what it owes, with results on the
> candidate.
>
> **How it changes:** whoever creates or updates a case for a listed step proposes the row change
> (the step, the case, the new expected state) to the owner, and the owner applies it. A skill
> proposes and never edits this file. A new suite needs the owner's approval.
>
> **No blank cells:** a step with no covering case says `no case` in its Case column, and a step
> whose expected state nobody has written down says `unknown`. Both are gaps everyone can see.
> Work that touches a `no case` step writes the step's case, or names who accepted the gap.
>
> **Direct and indirect touch:** a change touches a step *directly* when it changes the step's own
> logic, and *indirectly* when it changes something the step consumes: data, a status, an event, a
> table. What each touch owes in verification is `test-planner`'s rule (its Step 6), not this
> file's.
>
> While the Journeys table has no rows, no journey is registered and none of the above applies.

## Journeys

<!-- One row per step, numbered within its journey in the order a user or the system performs
     them. Name the case by the id or link the project's suite or test management system gives
     it. The two rows below only show the shape; this table starts empty.

| Journey | Step | What happens | Expected state after the step | Owning component | Case |
|---|---|---|---|---|---|
| Sign up | 1 | A visitor registers with an email address | The account is stored as unverified and one verification email is sent | accounts | TC-acc-014 |
| Sign up | 2 | The visitor opens the verification link | The account is active and the welcome page shows the visitor's email | accounts | no case |

-->

| Journey | Step | What happens | Expected state after the step | Owning component | Case |
|---|---|---|---|---|---|

## Components and Suites

<!-- Where each component's cases live, by the suite's exact name, so a new case lands in the
     existing suite rather than in a near-duplicate of it. -->

| Component | Suite |
|---|---|

## Hot Spots (optional)

<!-- Areas with a history of defects or a high cost of failure, checked on every change: a touched
     hot spot raises the change's Likelihood. Give the evidence (defect links), never a guess.
     Delete this section if the project keeps none. -->

| Area | Why it is fragile | Evidence |
|---|---|---|
