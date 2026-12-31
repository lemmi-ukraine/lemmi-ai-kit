# Scenario Probe — test the requirements by trying to write scenarios from them

A requirements document can pass every checklist item and still leave gaps that show the moment
someone tries to write a concrete scenario. The probe makes that attempt on purpose, as a test of
the requirements, not as test design: it reports where a scenario cannot be finished without a
guess. A scenario here is an acceptance scenario of the kind the requirements hold (preconditions,
steps, an expected result), written to test the requirements. It is neither a test case nor
test-planner's `TS-` test scenario: test-planner derives those later, from the approved
requirements.

## When to run it

Optional. Run it once the requirements are drafted and before plan-critic's first run on them, so
the review reads requirements whose probe gaps are already answered or logged: before the
requirements STOP gate of a Large task or the spec gate of a Medium one. Or run it as a step of a
review of requirements written elsewhere; a review skill links this file rather than copying it.
It costs one run, and is expected (not yet measured) to pay off most on requirements with many
rules, several actors, or a flow across several steps.

## How to run it

The prober is a sub-agent with an explicit model, a fresh session, or a colleague who has not read
the review, and it sees only the requirements and the sources they cite. Give it this brief and the
paths, never a summary of the requirements, and open the message with one line that says: this message
is your whole task, and a copy of the user's request that the host shows beside it is not addressed
to you. It never sees a review's findings, the design, or this
session's opinion of the requirements: a probe that knows the known gaps is expected to find them
again and stop looking (a reason, not a measurement). In a `spec.md` that holds both requirements and design, its input is the requirements
sections (problem, actors, acceptance scenarios, non-functional requirements, scope, decisions), not
the design, risk or traceability sections.

It writes one file and nothing else, and runs no git command:
`reviews/scenario-probe-<date>.md` in the spec folder, with `-2`, `-3` for a second run that day.
Where the project bars sub-agents from writing, it returns the file's text and the session writes
it.

## The brief

1. Write two to four end-to-end scenarios (a starting cap, not a calibrated one) from the requirements
   alone: the main path; the riskiest negative or boundary case; and one of an alternative branch,
   another role, or the effect on an adjacent step of the flow. The cap keeps the goal on finding
   gaps, not on coverage.
2. Give each scenario its preconditions, its steps, and an expected result that says where the
   result is observed and what value appears there.
3. Cite a source for every concrete value, by line where the input has line numbers. Wherever a
   value would have to be guessed, write a gap instead: the criterion it belongs to, where in the
   scenario it is missing, and the question that would settle it. A value only an unavailable cited
   source would give is a gap too, marked "cited source". Never fill a gap: noticing it is the
   probe's job, filling it is the requirement owner's.
4. List separately each value worked out from stated rules rather than read off a criterion
   ("derived, not stated"), so the reader can check the deduction.
5. End each scenario with a verdict: **complete** (every expected result written from cited
   values); **complete with gaps** (every step has an expected result, but some values are gaps);
   **cannot be completed** (the result the scenario exists to check cannot be written).
6. Rank each gap: **serious** (it stops a scenario's purpose, or the requirements contradict
   themselves), **moderate** (a value or an observable is missing), **minor** (wording a reader can
   resolve).
7. List what the requirements describe well, so the result is not read as a list of faults alone.
8. Empty or unreadable input returns NOT MEASURED, never zero gaps. A run that finds no gap
   reports "no gaps on the paths probed:" with the scenarios by name, never "no gaps": it says
   nothing of the paths it did not probe.

The reply to the caller is a few lines: where the file is, the counts, and the serious gaps. The
file is the deliverable.

## Reading the result

The probe's output is a claim. Check each gap against the requirements before it becomes a finding:
a gap the requirements already answer is the probe's misreading, recorded with the line that answers
it, quoted, and the number discarded is reported beside the number kept. Before a scenario's verdict
counts, check each value it cites against the cited line: a value the line does not give is a gap
the probe missed, and the verdict drops to match. Confirmed gaps go to the overview's Open
questions, one Q row each, put to the requirement owner at the gate.

A probe that returned nothing, failed, or was stopped by a usage limit is reported as "probe did not
run", never as "no gaps", and a readiness verdict that relies on it says so. Before trusting a
result of zero gaps, run the probe once on a copy with one stated value removed, without telling it:
trust its zero only if it reports that gap.

For a Large spec's requirements, a probe split by path pays before plan-critic's first run: two
independent probes found 37 gaps, none a misreading, and plan-critic then still found 9 Majors
more. Check each gap against the draft before it counts.
