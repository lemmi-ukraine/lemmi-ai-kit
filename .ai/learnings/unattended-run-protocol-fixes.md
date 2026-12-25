## Common Pitfalls

### [2026-12-23] A clone is whole only when its commit, its `git status --porcelain` output and that command's exit code all agree; each one alone passes a broken clone
- **Context**: unattended-run-protocol-fixes: a resumed Prior Art run decides whether a source clone that a stop left behind can still be read.
- **Finding**: A clone stopped before its checkout prints the right commit and holds no file. A clean clone at another commit prints an empty status. A clone whose object files are gone prints the right commit and nothing on standard output from `git status --porcelain`, because its `fatal: bad object HEAD` goes to standard error with exit 128, so "prints nothing" reads as clean.
- **Impact**: In a check that a clone is whole, compare the commit, require an empty status and require exit 0 from both commands, and plant one clone of each of the three kinds.
- **Category**: pitfall
- **Entity**: LAK-S044, LAK-S045, cc:Bash
- **Home**: skill:prior-art-review
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md section "Resuming a stopped run"
- **Scope**: durable
- **Update 2026-12-25**: "an empty status" is too strict, because some whole clones always print some lines. Require exit 0 from both commands, and a status that prints nothing or exactly the lines recorded when the clone was finished.

### [2026-12-23] On a case-insensitive disk a whole clone of a repository with two names that differ only in case never reads clean
- **Context**: unattended-run-protocol-fixes, the second plan review: an empty `git status --porcelain` was chosen as the sign of a complete checkout.
- **Finding**: On macOS a fresh, complete clone of a repository that holds `README` and `readme` prints one status line every time it is made, since one file takes the other's place. A rule that clones again until the status is empty would never end.
- **Impact**: Name this case as a known false alarm beside any clean-status check, let the check cost one new clone at most, and never repeat it on the clone it has just made.
- **Category**: pitfall
- **Entity**: LAK-S044, cc:Bash
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md section "Resuming a stopped run"
- **Scope**: durable

### [2026-12-23] A branch that adds a file can turn main red with no merge conflict, when a test that reads every file landed on main after the branch froze
- **Context**: unattended-run-protocol-fixes, the second plan review, which ran the marked tests on the merge of a frozen branch with main.
- **Finding**: The frozen branch added a pack test whose usage line starts a script in a form that a test added to main's `tests/test_printed_commands.py` in the meantime forbids. Main did not hold the file and the branch did not hold the test, so neither side could show it; `git merge-tree` reported conflicts only in the changelog and the manifests, and the merged tree failed one test.
- **Impact**: Before a frozen branch is handed over or built on, run `-m whole_surface` on its merge with today's main, not only the conflict list and a check that quoted lines are still found.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_printed_commands.py
- **Scope**: durable

### [2026-12-23] A script that exits 2 both before and after a fix needs its count read, not its exit code
- **Context**: unattended-run-protocol-fixes: a blind score run closes in a new repository, where post-task-review's `review_core.py` ran nothing until the run home had a commit.
- **Finding**: With no commit it ran 0 of its 7 sections and exited 2; with one it ran 6 of 7 and still exited 2, because a run home has no instruction file and the lint scope stays NOT CHECKED by design. A check on the exit code would have called the fix useless, and a shipped sentence that promised exit 0 would have been false.
- **Impact**: Before a plan names an exit code as its pass value, run the command on the old and on the new state, and where both give the same code take the line that differs (`<n> of 7 sections ran`).
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_core.py
- **Scope**: durable

### [2026-12-23] In a protocol an agent follows, a sentence that names no actor is the agent's own next step
- **Context**: unattended-run-protocol-fixes: a new failure-table row for a command the host refused ended with "Start the run again in the auto mode", after the text the agent should pass on to the engineer.
- **Finding**: The table's column speaks to the agent, so an agent that was refused could take the sentence as its own step and start a session with permissions nobody gave it, which is the way past the refusal that the row's first sentence forbids. The plan, two plan reviews and the build passed it; a reader who walked the row as the refused agent found it.
- **Impact**: Where a step belongs to the person, write "the engineer, never you" in that sentence, and review such a row by acting it out as the agent it stops.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md section "When something goes wrong"
- **Scope**: durable

### [2026-12-23] A new general stop rule leaves every older local way on standing, so one event gets two answers
- **Context**: unattended-run-protocol-fixes: the new row says that any printed command the host refuses stops the run.
- **Finding**: The late-work line, about 320 lines above the row in the same file, already said that any exit it could not read may be written down as `late-work check: not measured`, and two exit checks accept that sentence. A coordinator refused there would have gone on while the row said stop.
- **Impact**: When a rule covers "any" command or step, search the same file and the files that cite it for each step's own way on (`or write`, `not measured`, `where ... is absent`), and add the exception at that line, where the reader stands when it happens.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md section "Work added after the claim check"
- **Scope**: durable

### [2026-12-23] A claim that a review narrowed in the body comes back in the changelog title
- **Context**: unattended-run-protocol-fixes: the second plan review found that a row said more about the auto permission mode than was measured, and the row was reworded to name an earlier form of the lines.
- **Finding**: The changelog entry's body followed the new wording and its title kept the old claim ("says which mode runs a refused command"). It was found a day later, in the patch review. An adopter who reads titles only would have started an unattended run on a form that no host has run.
- **Impact**: After a ruling narrows a claim, read the entry's title, the commit subject and the summary lines against the new wording in the same edit, because each of them is read alone.
- **Category**: pitfall
- **Entity**: LAK-S015, LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: CHANGELOG.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] Replace a broken input at the path it had, because every brief already written holds that path
- **Context**: unattended-run-protocol-fixes, the second plan review: the first plan made a stopped run's source again in a new folder and wrote the new path into the checkpoint's table.
- **Finding**: Each worker's brief is rendered once with absolute paths and a relaunch reuses it word for word, so the relaunched readers and the writer's checker would have read the old, half-empty clone, and nothing would have failed. Moving the bad folder aside (`mv <tmp>/src <tmp>/src-stopped-<UTC time>`) and making the new one at the old path keeps every brief true and deletes nothing.
- **Impact**: Before a recovery step gives an input a new path, search for every artifact that holds the old one (rendered briefs, checker arguments, tables); keep the path and move the broken input instead.
- **Category**: pattern
- **Entity**: LAK-S044
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md section "Resuming a stopped run"
- **Scope**: durable
