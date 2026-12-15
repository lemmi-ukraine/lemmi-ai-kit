## Common Pitfalls

### [2026-12-15] A fidelity pass that restores dropped clauses brought back an older lesson's clause that a newer lesson of the same drain had overruled
- **Context**: learnings-retro-and-drain, the close's cold read of the whole change after two patch reviews, a fidelity pass over 279 entries and a review of its fixes.
- **Finding**: The drain promoted a lesson of 2026-12-13, that a change row which edits an approved document is never a `detail`. The fidelity pass then restored a dropped clause of an older lesson, which accepts a changed passage "in a logged detail row", into the same reference file, so the new rule's own check passed the defect the rule names. Each text was faithful to its source entry, the fix reviewer compared each fix with its source, and every gate was green. Only a reader of the whole change could see it.
- **Impact**: Before restoring a clause, search its target file for the rule it speaks to, and where two source entries disagree keep the later ruling. Brief the reviewer of a fidelity fix to compare each restored clause with the rest of its target file, not only with its source entry, and keep the batch's cold read after the fidelity pass, never before it.
- **Category**: pitfall
- **Entity**: LAK-S016, LAK-S007, LAK-S004
- **Home**: skill:consolidation-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/consolidation-critic/SKILL.md ("Fidelity read")
- **Scope**: durable
- **Repeats**: .ai/learnings.md: [2026-12-11] Every Major of a rule-text batch was a contradiction with text the patches did not edit, and 4,545 green tests could not see one

### [2026-12-15] One promotion in six dropped a clause of its lesson while the landing audit reported 0 losses, and reading the entry in full at triage did not lower the rate
- **Context**: learnings-retro-and-drain: fidelity reads of 329 removed entries (a sample of 50, then 4 readers over 279), made after the removals.
- **Finding**: Of 296 promotions read, 49 had dropped a clause and 1 its rule; of 33 archive verdicts, 7 were wrong. `drain_audit.py` and its adjudication had called the same run 0 losses, because it asks whether a phrase of the entry landed, not whether each rule of its Impact did. Triage from the title and Home alone was the suspected cause and was not: 20 of those 147 promotions were short (14%), against 30 of the other 149 (20%). The clauses went when an entry was condensed to a sentence. The restore point made all 57 repairable.
- **Impact**: Run the fidelity read between the promotions and the removals, over every entry, clause by clause of its Impact, and give every archive verdict a second reader. Budget it: 4 readers of about 70 entries each found 48 of the 57, so the shipped size of one reader per four paragraphs (about 70 readers here, past a run's cap) is not the only workable one. Never quote the landing audit's 0 as "nothing lost".
- **Category**: pitfall
- **Entity**: LAK-S007, LAK-S016
- **Home**: skill:learning-consolidator
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/learning-consolidator/scripts/drain_audit.py
- **Scope**: durable

### [2026-12-15] A read split into slices skipped 7 of 336 entries, because the slice list left out every key the earlier sample's file mentioned, in prose too
- **Context**: learnings-retro-and-drain, the fidelity pass that followed the 50-entry sample.
- **Finding**: 336 removed entries less 50 sampled is 286, and the slices held 279. The 7 missing keys are the ones the sample's report names only in a sentence (its line-number mapping, its merge notes), never in a result row; how the list was built was not recorded, but that rule gives exactly these 7. The run's record still said the unsampled entries were covered. The close found it with a set difference and read the 7: 5 faithful, 2 short of a clause.
- **Impact**: Build a pass's work list from the removal list less the keys of the earlier pass's result rows, and before dispatch print three counts that must add up (all, already read, to read) with the set difference empty. Do the same again when the readers return.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S007
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-15] A plain copy of a checkout's uncommitted buffer over a newer main would have deleted 155 lines, and the text union that replaced it cut one entry's last field
- **Context**: learnings-retro-and-drain, the restore-point script that carried each shared checkout's uncommitted entries onto a branch from `origin/main`.
- **Finding**: In a sibling repository the checkout lagged `origin/main`, whose buffer held 155 lines the checkout's copy lacked, so the planned copy would have removed them. The script then used `git merge-file --union`, which `branch-switch` forbids for these files: it printed the shared last line of two entries once, so an entry from `main` lost its Scope field and a local entry sat glued under it. The script's only check, a search for conflict markers, passed, and the damage was found only during the removals. In this repository the same script did no harm: all 344 entries equal the checkout's.
- **Impact**: Build a restore point by inserting whole entries, as `branch-switch` says, and before its commit compare every entry's block with both source files, the compare fired first at an entry with one field removed. A marker search and a clean lint show nothing here.
- **Category**: pitfall
- **Entity**: LAK-S003, LAK-S007, cc:Bash
- **Home**: skill:learning-consolidator
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/branch-switch/SKILL.md ("Insert whole entries; never union the text")
- **Scope**: durable

### [2026-12-15] A lesson whose only home is an ignored task file in a linked worktree is deleted by `git worktree remove`, with no warning
- **Context**: learnings-retro-and-drain: the drain ran in a worktree and wrote six task files to its `tasks/`, which this repository keeps out of git; 5 removed lessons had their full text nowhere else.
- **Finding**: Ignored files do not count as unclean: in a scratch repository `git worktree remove` without `--force` exited 0 and deleted an ignored `tasks/` file. No commit or pull request carried the six files either. A blind patch reviewer rated it Major, and they were copied to the main checkout's `tasks/`.
- **Impact**: When a drain runs in a linked worktree, write a local-only home straight into the main checkout's ignored folder, as a new file, and name that path in the plan. Before removing any worktree, run `git -C <worktree> status --porcelain --ignored` and place what it lists.
- **Category**: pitfall
- **Entity**: LAK-S007, cc:Bash
- **Home**: skill:learning-consolidator
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-15] A promoted setup lesson moved a token into a command argument, against a rule every session loads, and the first fix still showed it in the process list
- **Context**: learnings-retro-and-drain, the promotions into a sibling repository's setup pages for tool connections.
- **Finding**: The lesson gave a newer way to register a connection, and the promotion rewrote three setup pages with it, so a token that had sat in a configuration file became an argument of a command. A blind reviewer found it. The fix read the token without echo into a variable, yet `"$VAR"` still expands into the command's arguments, where `ps` shows it to other users while the command runs. A second round restored the old steps and kept the lesson for a later drain.
- **Impact**: When a promotion touches a step that handles a credential, search its added lines for a token, key or bearer variable before the commit, fired first at a planted line, and judge the step by what `ps` shows, not only by what the shell history keeps.
- **Category**: pitfall
- **Entity**: LAK-S007
- **Home**: skill:consolidation-critic
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-15] A drain's changelog entry written before its last removals, decisions and reviews was false on six counts at the tip, and the public changelog had no entry at all
- **Context**: learnings-retro-and-drain: the `CONSOLIDATION` entry was committed at the first removals, and 11 more commits followed before the close.
- **Finding**: At the tip the entry still said 336 entries drained (343 by the headings at the restore points and the tips), listed as open four questions the operator had since answered, said the fidelity read had not run, gave the old kept and fully-covered counts, and left out files changed later. `lint changelog` passed, because it checks the line's shape. `CHANGELOG.md`, where the previous drain has an entry, had none: `learning-consolidator` Phase 7 names only the internal ledger.
- **Impact**: Write the `CONSOLIDATION` entry once, when the tree is frozen, or re-derive it there: the drained count is the headings at the restore point less those still in the store, entries added since left out. In a repository with a public changelog, put its entry on the same step's list.
- **Category**: pitfall
- **Entity**: LAK-S015, LAK-S007
- **Home**: skill:learning-consolidator
- **Enforce-via**: lint
- **Verify-at**: plugins/core/skills/learning-consolidator/SKILL.md ("7a. Append changelog entry")
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-12-15] A checkpoint command given as a quoted heredoc cannot print the time: one literal `$(date)` and four guessed times in one task's checkpoint
- **Context**: learnings-retro-and-drain, a checkpoint shared by the coordinator and nine agents.
- **Finding**: A quoted delimiter (`cat >> FILE <<'EOF'`) stops `$(date)` from expanding: one worker's first line reads "started $(date)", and the brief of the close still prescribed that form. Three writers, the coordinator among them, typed four times that ran ahead of the clock, by 2 to at least 32 minutes, and corrected them later, though this repository's `AGENTS.md` says to take a time from `date`. That the form caused the typing is likely, not shown.
- **Impact**: Give the checkpoint line in a brief as a command that prints its own time, `printf '%s %s\n' "$(date -u +%FT%TZ)" "<status>" >> FILE`, and keep the quoted heredoc for text with no time in it.
- **Category**: interaction
- **Entity**: LAK-S029, cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable
