## Common Pitfalls

### [2026-12-16] A claim kept as lines added to a file needs a rule for the losers' lines, on both sides, or a lost race locks the task or stops its winner
- **Context**: handoff-successor-claim, writing and then walking the rules by which a new session takes over a stub whose holder is gone, and by which a holder sees that it was taken over.
- **Finding**: The rule as specified was "go on only if your line is the first reclaim line after the gone holder's entry". Two sessions race: one wins, the other's line stays in the file behind it. When the winner is gone too, the first line after its entry is the loser's for good, so every later session stops. Reading only the last line fails the other way: it names the loser, who is gone, while the winner is still at work. The holder's side has the same trap: "a `reclaimed by` line after your entry means stop" stops the winner at its next check on the loser's line, written seconds after its own.
- **Impact**: In an append-only claim, treat every session that has a line as a possible holder, go on only when all of them are gone, and compare your line with the lines you found before you added it. Make the look for a recent change and the added line one command, so a loser's line lands within seconds of the winner's, and let a holder stop only on a line dated 10 minutes or more after its own. Walk the rules through a lost race, its winner's next check, a loser that waits, and a second takeover, not only the first claim.
- **Category**: pitfall
- **Entity**: LAK-S031
- **Home**: skill:parallel-session-safety
- **Enforce-via**: prose
- **Verify-at**: .ai/templates/handoff.md RECLAIM
- **Scope**: durable

### [2026-12-16] A command printed in a template is code: run it as printed, its failing case and a value with a quotation mark included
- **Context**: handoff-successor-claim, mutants over the template's claim command, and the walkthroughs of every printed command.
- **Finding**: With `set -C` removed, the claim command overwrites another session's stub, and the tests that read the stub's text stayed green; a test that takes the command out of the template, fills it and runs it twice in `sh` turned red. A project folder named with a `'` broke the reclaim's look, because the Scope's paths stood outside the quotes the template's rule covered. The reclaim's first form also read a look that could not run (a failing `find`, an unreadable folder, a symbolic link) as "no change", and only running it against each of those showed it.
- **Impact**: When a shipped text prints a command whose failure is the point, have one test run it as printed, the failing case included, fill it once with a path and a name that hold `'`, `"` and `$`, and run it against a look that cannot run.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_handoff_successor_claim.py
- **Scope**: durable

### [2026-12-16] Before you reword a line a tool prints, search the tests and the hypotheses ledger for it: both read it as data
- **Context**: handoff-successor-claim, rewording lines of `lint handoffs` and `publish-check`.
- **Finding**: A test outside the plan's file list asserted the old commit line, so the planned edit turned it red. A pending hypothesis counts the runs that print `newer hand-off of task`; a test turns red when that line is renamed, but no test reads the ledger, whose count would have read zero.
- **Impact**: `git grep` the old text over `tests/` and `.ai/improvement-hypotheses.md` when the plan is written, and either keep the line or change its readers in the same change.
- **Category**: pitfall
- **Entity**: LAK-C003
- **Home**: none
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cli.py `_same_task_lines`
- **Scope**: durable
