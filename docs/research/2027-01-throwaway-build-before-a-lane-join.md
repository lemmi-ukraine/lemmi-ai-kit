# A throwaway build before a lane join: what would it find?

Opened on 2026-12-30, with no run yet. It is filled in at the next two joins of a test lane and a code lane
(`plugins/planning/skills/spec-driven-dev/references/execution-lanes.md`), and it decides whether that page gets one step more.

## The question

The tests of a test lane meet real code for the first time at the join. A small build of the interfaces alone (every shared name with its
signature, each answering as the code does today) could show faults of the tests earlier: a wrong import, a set-up that cannot run, a
case that is red for another reason than its own. Such a build costs time, and a project could take it for the feature. So it is counted
first and becomes a step only if it finds something.

## How to count, at each of the two joins

1. Before the code lane reports, make the build **outside the repository**, in a scratch folder, from the table of shared names only.
2. Run the test lane's tests against it. Note each fault of a test, and the minutes for the build and the run.
3. Then hold the real join. For each fault that shows there, note whether step 2 had shown it already.
4. Delete the scratch folder, and fill in one row.

| Join | Date | Tests | Faults of tests the build found | Of these, faults the join finds as well | Faults of tests only the join found | Minutes for the build |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |

## What decides

- The build finds at least one fault of a test at either join: it becomes a step of the page, with these two rows as its reason.
- It finds none at both: it does not, and this record says so.
- No join by the end of June 2027: the question is closed as not measured.

## What this record does not show

Two joins are no rate. A build made by the person who also wrote the tests shares their mistakes, so note who made it.
