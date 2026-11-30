# Scenario Probe — test the requirements by trying to write scenarios from them

A requirements document can pass every checklist item and still leave gaps that show the moment
someone tries to write a concrete scenario. The probe makes that attempt on purpose, as a test of
the requirements, not as test design: it reports where a scenario cannot be finished without a
guess.

## When to run it

Optional. Run it before the requirements STOP gate, or as a step of a review of requirements written
elsewhere; a review skill links this file rather than copying it. It costs one sub-agent run and pays
off most on requirements with many rules, several actors, or a flow across several steps.

## The brief

Run it as a sub-agent that sees only the requirements and the sources they cite. It never sees a
review's findings, the design, or this session's opinion of the requirements: a probe that knows the
known gaps finds them again and stops looking.

1. Write two to four end-to-end scenarios (a starting cap, not a calibrated one) from the requirements
   alone: the main path; the riskiest negative or boundary case; and one of an alternative branch,
   another role, or the effect on an adjacent step of the flow. The cap keeps the goal on finding
   gaps, not on coverage.
2. Give each scenario its preconditions, its steps, and an expected result that says where the
   result is observed and what value appears there.
3. Cite a source for every concrete value. Wherever a value would have to be guessed, write a gap
   instead of the value: the criterion it belongs to, where in the scenario it is missing, and the
   question that would settle it. Never fill a gap: noticing it is the probe's job, filling it is the
   requirement owner's.
4. End each scenario with a verdict: complete; complete with gaps; or cannot be completed.
5. List what the requirements describe well, so the result is not read as a list of faults alone.
6. Empty or unreadable input returns NOT MEASURED, never zero gaps.

The probe writes its result to the spec folder's `reviews/` (`reviews/scenario-probe-<date>.md`) and
replies in a few lines: where the file is, the counts, and the most serious gaps. The file is the
deliverable.

## Reading the result

The probe's output is a claim. Check each gap against the requirements before it becomes a finding:
a gap the requirements already answer is the probe's misreading, and the number discarded is
reported beside the number kept. A probe that returned nothing, failed, or was stopped by a usage
limit is reported as "probe did not run", never as "no gaps", and a readiness verdict that relies on
it says so.
