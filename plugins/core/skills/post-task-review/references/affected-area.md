# Affected area: who consumes the change

The one home of these questions. A plan, a test plan, a release assessment and the closing review name this page and do not
repeat it. Step 0 of `post-task-review` lists the dependents of each changed symbol; [which tests to run](tests-by-area.md) starts
from the same area.

What changed is half the picture; who consumes it is the other half. This is change impact
analysis, the step that sizes regression testing. Answer seven questions, and write "not affected"
as an answer rather than skipping one:

1. Data: which tables and fields change, and who else reads them?
2. Events: which topics or streams are written or read, does a message's shape change, and who
   consumes it?
3. Interfaces: does a contract change, and which clients use it?
4. User interface: which screens show this data, which others place a part that changes, and how does a person get to each?
   When a person will see or meet something different, write [the list of the change's screens](screen-list.md) before the
   code; for a small fix that is one to three rows.
5. Roles: which groups of users are affected?
6. Critical journeys: which registered step is touched, directly or indirectly?
7. Backward compatibility: existing data, files already uploaded, records part-way through a
   process.

Never guess a consumer: ask the developer who owns the change. Write the answers as three lists,
direct, indirect and critical steps, and derive the regression checks from them. A spec's test plan
holds them in its Affected Area, with the existing tests that reach each one, found as
[which tests to run](../../post-task-review/references/tests-by-area.md#1-the-area) says; a plan whose
template has no such block gets it below In Test Scope.
