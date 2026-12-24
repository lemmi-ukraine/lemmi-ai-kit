## Common Pitfalls

### [2026-12-24] Two changes that each passed every review broke each other: one gave a folder's existence a meaning, the other creates that folder
- **Context**: prior-art-roadmap-delivery: 32 build tasks, each with its own plan review, patch review and completion review, then one combined read of everything since the last release.
- **Finding**: Workspace mode sends a service's lessons to the team project only while the service holds no `.ai/` folder. The weight record that every task writes at its start creates `.ai/tmp/` where it runs. So the first task started in a service ended the rule for that service, exit 0, with no message. No review of either change asked which scripts create that folder, though the newer one's design cites the weight script for another reason; the combined read found it by asking which other text writes the path that the new rule reads, and reproduced it in a planted team in one script.
- **Impact**: When a change gives the presence or absence of a path a meaning, list every script and every instruction that creates that path, before the patch review. When a series of branches is ready, have one reader look only for what a branch-by-branch review cannot see, before anyone is asked to merge it.
- **Category**: pitfall
- **Entity**: LAK-S006, LAK-C013, LAK-S001
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/effort-weights.md (section 3)
- **Scope**: durable

### [2026-12-24] An edit script that wrapped paragraphs again joined tables and list items into running text in five files, and its word check passed each time
- **Context**: prior-art-roadmap-delivery: a script put a reader's replacements into pull request texts and hand-off notes and wrapped each changed paragraph to one width.
- **Finding**: It took a table, or new list items without a blank line before them, for one paragraph. The check after it compared the words before and after, and line breaks are no words, so all five files passed; three had been accepted before the damage was seen.
- **Impact**: After an automated edit of Markdown, compare the number of table rows, list items, headings and fences too, and fire the check on a file with a table right under a paragraph.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: script
- **Scope**: durable
- **Repeats**: .ai/learnings/claim-surface-and-user-alternative.md: Hand-wrapped prose is not one width, so an edit script that finds old lines by re-wrapping them refuses

### [2026-12-24] A trial merge with `main` alone, or without the layer below's new stamp, shows fewer conflicts than the real landing
- **Context**: prior-art-roadmap-delivery: each accepted branch waited in a queue, and its hand-off carried a merge table for whoever lands it.
- **Finding**: Three tables came out short. One was made without the new build stamp that the row below gets when it lands, so the manifest conflicts did not show; one used a neighbour's tip from before its last stamp commit; one tried `main` only and missed what a queued row had changed.
- **Impact**: Make the merge table at the frozen tip of the row below, give that row a new stamp first, and name the commit the table was made on. Redo it when that commit changes.
- **Category**: pitfall
- **Entity**: LAK-S037, cc:Bash
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: script
- **Scope**: durable
- **Repeats**: .ai/learnings/go-ahead-and-host-wording.md: A trial merge against another branch's tip misses the edits in its worktree, and an edit on the line next to one of those conflicts

### [2026-12-24] Deleting only the conflict markers in a changelog can take the last line from the entry above
- **Context**: prior-art-roadmap-delivery: two branches each add an entry at the top of `CHANGELOG.md`, and both entries end with the same `Adopter action` line.
- **Finding**: git keeps a line that both sides end with once, below the conflict. With the markers deleted, the upper entry has lost its last line and still reads as whole; no lint catches it; only this repository's own test of `CHANGELOG.md` does (`tests/test_changelog_adopter_action.py`).
- **Impact**: Settle such a conflict by moving the incoming entry whole from its own commit, then count the entries and their `Adopter action` lines against both parents.
- **Category**: pitfall
- **Entity**: LAK-S037, LAK-S015
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: script
- **Verify-at**: CHANGELOG.md
- **Scope**: durable

### [2026-12-24] A fix noted for a crash, tried alone, turned the traceback into exit 0 with the unread part only in a note
- **Context**: prior-art-roadmap-delivery, on nested-repository-weight-check's open Minor: a path that holds `..` and leads two or more levels down into a service ends `review_core.py` in a traceback.
- **Finding**: The one-line fix in the review record removed the crash and with it the only sign that the service was not read: the run then passed. A record that points to an untried fix hands the next session a worse state.
- **Impact**: Try a proposed fix on a planted case before a record names it, and check that a cannot-measure still exits non-zero after it.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_core.py
- **Scope**: durable

### [2026-12-24] Tests under a planted home folder skip in silence when uv cannot find its cache there
- **Context**: prior-art-roadmap-delivery, on codex-rules-census-row: the tests had to prove that a run never reads the person's real home folder, so `HOME` pointed at a planted one.
- **Finding**: The tests that start `uv` skipped, because its cache and its Python installs are looked up under `HOME`. The run was green with fewer tests.
- **Impact**: Name uv's cache and Python folders in the environment beside a planted `HOME`, and compare the number of skips with a run under the real one.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py
- **Scope**: durable

### [2026-12-23] A wait loop on `pgrep -f '<pattern>'` matches its own command line and never ends
- **Context**: prior-art-roadmap-delivery, waiting for another test suite to finish before starting a gate.
- **Finding**: `pgrep -f` searches whole command lines, and the shell that runs the wait loop holds the pattern in its own, so the loop finds itself.
- **Impact**: Write the pattern with a bracketed first letter, `'[p]ytest -q'`, which matches the suite but not the text of the loop.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-23] Another session's two test suites running side by side look hung while both are still advancing
- **Context**: prior-art-roadmap-delivery, one-suite-at-a-time gates on a machine shared with another session.
- **Finding**: Two suites running together slow each other enough to look stuck; the growth of their output logs tells a slow run from a stuck one.
- **Impact**: Read the growth of each run's log before calling a suite stuck, and leave another session's run alone.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Enforce-via**: prose
- **Scope**: durable
- **Repeats**: .ai/learnings.md: [2026-12-10] A background gate that looked hung was the machine: 4 minutes of pytest took 43 minutes of wall time while the directory service sat at 116% CPU

### [2026-12-23] A closed bug note said a check already reported the case, and planting the case showed it did not
- **Context**: prior-art-roadmap-delivery, planning the skill-copy-drift-audit row.
- **Finding**: A bug note was closed partly because `audit-skills` would report a project skill sharing a kit skill's name. A planted project with two such names got 0 findings and exit 0, while a positive control showed the audit did read the project: the finding the note meant fires on a different fault.
- **Impact**: Before planning from a note that says a check already exists, plant the case and run the check, with a positive control.
- **Category**: pitfall
- **Entity**: none
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-23] A scheduled continuation that lives only in its session dies with the session
- **Context**: prior-art-roadmap-delivery, an overnight run with continuations scheduled inside the coordinator's session, which then neared its context limit.
- **Finding**: A session-only scheduled job cannot resume the work once its session ends; the checkpoint file and the hand-off note were the only continuation left.
- **Impact**: Keep the checkpoint complete enough for a new session to resume from it, and never count a session-only job as the continuation of work that may outlive the session.
- **Category**: pitfall
- **Entity**: cc:CronCreate
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-12-24] Usage limits stopped a coordinator's agents 54 times in one session, and a restart waited for a person until continuations were scheduled
- **Context**: prior-art-roadmap-delivery: one coordinator session started 259 sub-agents in about 25 hours; the counts are the session extractor's.
- **Finding**: At first the work went on only when the operator typed "proceed" (three times), because nothing restarts a session after the window resets. Once continuations were scheduled for just after each reset, with the standing limits written into their text, the work went on through a night. The agents that had written a checkpoint file lost only their last step.
- **Impact**: Before a run that will cross a usage window, schedule the continuation for after the reset and write into it what stays forbidden (push, merge, spending), since the person is not there to be asked.
- **Category**: interaction
- **Entity**: LAK-S028, LAK-S029
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

## External Service Quirks

### [2026-12-24] `claude plugin eval` grades a run in which the plugin under test never loaded
- **Context**: prior-art-roadmap-delivery, on planted-rule-paired-runs: the first trial of a measurement of one skill rule, on exported copies of an optional pack.
- **Finding**: The child session did not have Core, which the pack's `dependencies` names, so it refused the pack, and the run was graded all the same. The only direct sign is `plugin_errors` in the first record of the trace. Also: a `tool_used` grader counts a call that failed, and in the raw JSON a path after a line break follows the letter `n` of `\n`, so a pattern with a word-character guard sees only the first path of a listing.
- **Impact**: Before counting a run, read `plugin_errors` in its trace and make a loaded plugin a condition of a valid run. Fire the scorer on lines cut from a real trace, not on hand-written ones.
- **Category**: external-api
- **Entity**: LAK-S042, cc:Bash
- **Home**: skill:metric-validity-check
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-24] A headless run's trace holds the account's usage share, so the last allowed run need not be spent into a limit
- **Context**: prior-art-roadmap-delivery: a measurement had one permitted attempt left, and no command had shown the coordinator how much of the week's allowance was used.
- **Finding**: The trace of a run already made holds a rate-limit record: the share used of the weekly and of the five-hour window, and the reset time. It showed the week nearly spent, and the attempt was held until the reset.
- **Impact**: Read that record from the latest trace before a wave or a run that must not be repeated, and write the share and the reset time into the checkpoint.
- **Category**: external-api
- **Entity**: LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-24] A search method written from known misses found all of them and still found almost none planted after it was frozen
- **Context**: prior-art-roadmap-delivery, on recall-search-method-study: whether a new way of searching finds the places the prior-art checker had missed; two runs of it against two of the old text.
- **Finding**: On the three misses it was written from, the new method found 6 of 6 and the old text 1 of 6. On places it had not been written from, each found one, so the study ended with no gain shown, and the method was not built. A rate from a pilot of six claims overstated the tokens of a claim in the main runs about twofold.
- **Impact**: Judge a method on cases seeded after its text is frozen, and never quote its figure on the cases it was made from without that. Decide who labels the results before the first run, because it changes both the cost and what the labels are worth.
- **Category**: pattern
- **Entity**: LAK-S048, LAK-S042
- **Home**: skill:metric-validity-check
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/metric-validity-check/SKILL.md
- **Scope**: durable

### [2026-12-24] A record field that covers several checks cannot show that one was skipped
- **Context**: prior-art-roadmap-delivery, on blind-eval-run-guide and model-judge-instrument-rules: one cell of a score sheet said whether the transcripts had been searched, and one pointer led to a list of three rules.
- **Finding**: A run that did one of three searches filled the cell truthfully. The fix that opened a way to one rule of the list left the two rules beside it with no way to them.
- **Impact**: Give each check its own count in the record. When a fix adds a pointer to one item of a list, check that each item beside it has one.
- **Category**: pattern
- **Entity**: LAK-S048, LAK-S042
- **Home**: skill:post-task-review
- **Enforce-via**: template
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md
- **Scope**: durable

### [2026-12-23] A brief that asks for proof must ask for the command's output file, because a typed result can be one that never ran
- **Context**: prior-art-roadmap-delivery, a sub-agent fixing a plan and recording the fix.
- **Finding**: The sub-agent's first fix record held a grep result it had not run. Auto mode blocked that write, and the record was then written with the real output.
- **Impact**: In a brief that asks for proof, require the command's saved output file and read it; do not accept a result typed into a record or a return.
- **Category**: pattern
- **Entity**: cc:Agent
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Scope**: durable

### [2026-12-23] A PR-text writer copies the plan's acceptance wording into "how it was checked", so name the review records as the only source
- **Context**: prior-art-roadmap-delivery, the pull request text of the ownership-lifecycle-memory-rules layer.
- **Finding**: The writer described the blind check in the words of the plan's acceptance criterion, including a case that had not been planted; the text's reader found it as a Major.
- **Impact**: In a PR-text brief, name the review records (the reader's and the fix reader's reports) as the only source for what was checked, never the plan's acceptance criteria.
- **Category**: pattern
- **Entity**: cc:Agent
- **Enforce-via**: template
- **Scope**: durable
