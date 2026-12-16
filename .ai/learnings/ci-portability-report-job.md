## Common Pitfalls

### [2026-12-16] In a project folder shared with peer headless runs, pick the session's transcript by a string only it wrote
- **Context**: ci-portability-report-job, the close step's task-learnings Step 0, run headless (`claude -p`) in the workspace folder while a peer close session of the same wave ran in the same project folder.
- **Finding**: The session extractor printed an empty first user message for this session and for the peer alike, so Step 0's check of the pick by its first message could not run. A grep for this run's prompt path matched once in the peer's transcript, which named that file, and 38 times in this session's; taking the file with the single match measured the peer and wrote a digest under the peer's id. A string only this session wrote (the commit id it made, a scratch file's name) was found 5 and 8 times in this session's transcript and 0 times in the peer's. The wrong digest's folder was new and was deleted; the run was repeated on the right id.
- **Impact**: Confirm the pick by a string this session alone produced before reading the digest, and when the extractor prints an empty first message, read the transcript's first `user` record yourself; never pick by the prompt's path, which a peer's or the coordinator's transcript can carry.
- **Category**: pitfall
- **Entity**: LAK-S014, LAK-S008, cc:Bash
- **Home**: skill:task-learnings
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] A test that ties a document to a config value holds the design rule behind the sentence, not today's value
- **Context**: ci-portability-report-job, the close step, review 1's M4: the guide says the portability cells run "with that Python", the one `.python-version` pins, while the matrix writes `"3.11"` and no test tied the two; the reviewer offered a test that ties them, or a rewording.
- **Finding**: A test comparing every cell's `python` with the pin fails at the roadmap's next planned change, a 3.15 cell on Linux: planted by hand, it names that cell. The spec's design rule (each cell changes one thing from the gate job, its system or its Python) ties the guide's sentence, since every cell off the gate's system must run the pinned Python, and passes the planted cell: both checks returned no finding on it (`.specs/ci-portability-report-job/build/close-planned-cell.txt`, workspace).
- **Impact**: Before writing a test that ties a sentence to a config value, read the spec's or roadmap's next planned change to that config, test the design rule the sentence rests on, and plant the planned change once to see the test still pass.
- **Category**: pattern
- **Entity**: none
- **Home**: skill:test-planner
- **Enforce-via**: prose
- **Verify-at**: tests/test_ci_workflow_policy.py:_report_job_findings
- **Scope**: durable

### [2026-12-16] Plants added in a fix round make an existing mutant's target list stale, and a case for behaviour already built is red only against a mutant
- **Context**: ci-portability-report-job, the close step: review 1's M1 to M4 added four rows to `_PYTHON_PLANTS` and seven other cases; the build's mutant script names each mutant's expected failing tests.
- **Finding**: The first mutant run after the fix caught 15 of 16: the mutant that switches the whole command check off failed 7 tests where its list named 4, because the three new M1 plants are that check's cases too. The list was stale; the check was not blind, and 16 of 16 were caught once the list named them. The same three plants were green before the fix commit, since the code already refused those shapes (CH-03): their red-first evidence is the two mutants that remove that behaviour, not a run at the tip.
- **Impact**: When a fix adds cases a mutant script already covers, update every existing mutant's expected list for that check before the run, and read an extra failure first as a stale list; for a case that covers behaviour already built, record its red as the mutant that removes the behaviour and say so where the brief asks for red at the base.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: tests/test_ci_workflow_policy.py:test_a_cell_that_would_test_another_python_is_named
- **Scope**: durable
