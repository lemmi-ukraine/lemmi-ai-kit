## Common Pitfalls

### [2026-12-22] A fix that narrows a rule's scope leaves the rule's other statements wide unless the scope phrase itself is searched, `CHANGELOG.md` included
- **Context**: claim-surface-and-user-alternative, fix rounds 1 and 2: the patch review asked to bound prior-art's rule for a role the source plays for its users to the role-table rows after the six surface classes, in the two files its finding named (`prior-art-review/references/briefs.md`, `practice-fit/references/target-index.md`).
- **Finding**: the same unbounded opening phrase also stood in `practice-fit/references/verdicts.md`, where the rule lives, and in practice-fit `SKILL.md` Step 4, which points at it, so the first fix read found the gap again; after the second round the `CHANGELOG.md` entry's What line was the last unbounded copy, and a third reader found that. Each round cost one fix commit and one fresh reader.
- **Impact**: when a fix narrows or widens a rule, `git grep` the rule's own opening phrase over `plugins/`, `CHANGELOG.md`, `.ai/ai-changelog.md`, the READMEs and `docs/` before the fix commit, and list every hit in the fix's report; never take the finding's file list as the edit set.
- **Category**: pitfall
- **Entity**: LAK-S046, LAK-S044
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/references/verdicts.md
- **Scope**: durable

### [2026-12-22] Tightening a cell form leaves the shipped example row under it teaching the old form
- **Context**: claim-surface-and-user-alternative, fix round 1: the `users:` cell of practice-fit's role table was made to cite the target files a by-hand way touches, at their lines; the synthetic example row below the rule in `target-index.md` kept an uncited `users:` cell until fix round 2.
- **Finding**: a reader run alone copies the example's shape rather than the rule's words, so an example left in the old form brings back the defect the fix closed. The fix made the example and its rule disagree, and only a fresh reader of the fix diff saw it.
- **Impact**: when a fix changes the form of a cell, field or command, re-read every example row, fenced sample and template beside that rule in the same commit (search the old form's tokens in the file and its siblings).
- **Category**: pitfall
- **Entity**: LAK-S046
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/references/target-index.md
- **Scope**: durable

### [2026-12-22] A blind rescan can read the kit's `CHANGELOG.md` and its `.ai/` ledgers through the target export, so their lines must not name the scored answer
- **Context**: claim-surface-and-user-alternative, the patch review's seventh finding: the approved `CHANGELOG.md` entry's What and Why lines described the two scored findings that a later blind rescan of the same source is meant to recover.
- **Finding**: `CHANGELOG.md` is outside the plugin payload, so no skill text a run loads carries it, but a rescan whose target pin holds the commit exports the whole repository, and a search for the job's own words lands on the entry. The plan's rule against examples in the shipped text covered skill text only; `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md` and this store are read the same way.
- **Impact**: while a scored rescan that measures a fix is pending, write the fix's `CHANGELOG.md` entry, ledger lines and lessons without the scored jobs or answers (describe them by class, such as "two scored findings about a job the source does for its users"), and check them with whole-word searches fired first at a copy that still names them.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Enforce-via**: prose
- **Verify-at**: CHANGELOG.md
- **Scope**: durable

### [2026-12-22] A substring search for words a fix removed matches inside longer words that stay
- **Context**: claim-surface-and-user-alternative: the check that the fixed `CHANGELOG.md` entry no longer names a scored answer's words; the builder's check and the first fix reader's claim check each counted one false hit.
- **Finding**: both hits were a short removed word inside a longer word on an unchanged line of the entry, and each was cleared only by reading `grep -o` output. Twice in one task; the reverse case, a count that a longer word keeps above zero while the removed word is still there, reads the same way.
- **Impact**: search for removed words with `grep -w` and fire it first at the version that still held them (the old count must come back); print the substring count beside the word count.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-22] A `CHANGELOG.md` edit has three test readers, none marked `whole_surface`, and a builder's check list names one
- **Context**: claim-surface-and-user-alternative: the builder's brief named `tests/test_changelog_adopter_action.py` for the CHANGELOG entry; the builder searched for other readers and found two more.
- **Finding**: `git grep -l -F CHANGELOG.md -- tests ':!*.md'` lists `tests/test_changelog_adopter_action.py`, `tests/test_release_entries.py`, `tests/test_resolve_logs_by_date.py` and a helper module; none of the three carries the `whole_surface` marker, so neither `-m whole_surface` nor a brief that names only the first runs the other two (91 tests, about 17 seconds).
- **Impact**: after any `CHANGELOG.md` edit, run all three with the marked tests; list them under "Tests that read every shipped file" in `docs/working-on-the-kit.md`.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_release_entries.py
- **Scope**: durable

### [2026-12-22] `review_weight.py` counts every worktree of a recorded repository, so in a multi-worktree build its offender count is not the task's
- **Context**: claim-surface-and-user-alternative: the builder's close weight printed "full - 17 path(s)"; 5 were the task's own.
- **Finding**: a start record that holds every worktree of the repository makes `evaluate` report the status and diff paths of each recorded worktree and each moved ref: 7 paths came from another session's worktree and 2 from another branch's moved ref, and 3 "differs from the start" lines in the builder's own worktree were not in its diff against the base (cause not found).
- **Impact**: read the "changed in <your worktree>" lines for the task's own paths and treat the rest as other writers; the weight stays full whenever the task wrote tracked files, but the count is not evidence about the task.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py
- **Scope**: durable

## Architecture Decisions

### [2026-12-22] A duty a practice-fit reference gives to another phase's actor reaches it only through that actor's brief
- **Context**: claim-surface-and-user-alternative, the patch review's fifth finding (deferred to a later task): `practice-fit/references/verdicts.md` tells prior-art-review's writer (phase 6) to keep at most one doc row per role of the new rule.
- **Finding**: the writer's brief in `prior-art-review/references/briefs.md` sends it to practice-fit only for the catalogue format, and its merge step names only two areas that hold one mechanism, so a duty written in `verdicts.md` for the writer is on no path the writer reads.
- **Impact**: when a reference gives a duty to an actor other than the one that loads it, check that the actor's brief in `briefs.md` names that reference for that purpose, or write the duty into the brief.
- **Category**: architecture
- **Entity**: LAK-S044, LAK-S046
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/briefs.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-22] Once a fix round changes approved text, the plan's apply script certifies the pre-fix commit, not the tip
- **Context**: claim-surface-and-user-alternative: the plan's apply script wrote its approved blocks exactly; two fix rounds (design changes after approval) changed that text on the branch while the blocks stayed as approved.
- **Finding**: after the rounds, the blocks applied to a base export are `cmp`-identical to the first build commit for 4 of 4 files and differ from the tip by exactly the fixes' numstat, so "already applied" can no longer be read on the tip, a restack that re-applies the plan drops the fixes silently, and the acceptance checks that cite the script prove the blocks, not the shipped text.
- **Impact**: after a fix round on approved text, check the tip as the blocks on a base export plus the fix patch (`git diff <first build commit> <tip> -- <files>`), with controls that the blocks alone differ from the tip and that the patch refuses a pristine base; and mark the blocks with a `> Changed after approval: CH-nn` line or a note naming the tip as the shipped text.
- **Category**: pattern
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-22] Hand-wrapped prose is not one width, so an edit script that finds old lines by re-wrapping them refuses
- **Context**: claim-surface-and-user-alternative, fix round 1: the builder's edit script re-wrapped the approved paragraphs at 100 characters to find the lines to replace.
- **Finding**: the shipped paragraphs are wrapped by hand at 98 to 100 characters; a greedy 100-column re-wrap matched 1 of 4 regions and the script wrote nothing. Matching the region by its words, keeping the lines before the first change byte for byte and re-wrapping only from there worked for all 4 regions and for the second round's 3.
- **Impact**: find a prose region by its whitespace-normalised words, keep the lines before the first changed word unchanged, re-wrap only from that line, then check the added lines' width.
- **Category**: pattern
- **Entity**: cc:Bash
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-22] A new verdict rule is cheaper to test on an earlier run's real rows of the role it targets than by a replay
- **Context**: claim-surface-and-user-alternative, plan-critic's second run: the plan's two-arm replay (about 0.7M tokens) had been dropped by ruling.
- **Finding**: walking the rule over an earlier scored rescan's catalogue rows in the role it targets found its internal contradiction (keep the role's other verdicts, then bar the reject they hold) with no agent run.
- **Impact**: before a verdict rule of practice-fit is approved, walk it over an earlier run's real rows in the role it targets and check that each row's verdict and Reason still follow; keep a replay for behaviour.
- **Category**: pattern
- **Entity**: LAK-S013, LAK-S046
- **Enforce-via**: prose
- **Scope**: durable
