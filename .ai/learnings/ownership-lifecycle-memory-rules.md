## Common Pitfalls

### [2026-12-22] A change to pr-review-concise's Step 7 true-positive list also changes branch-diff-review, which inherits that step verbatim
- **Context**: ownership-lifecycle-memory-rules: the patch added an owner-id bullet to pr-review-concise Step 7; the plan's blast radius and the CHANGELOG entry named only pr-review-concise, and the patch reader found the second consumer (Minor m2).
- **Finding**: branch-diff-review's step classification table marks pr-review-concise's Step 7 "Inherit verbatim", so every edit of that list reaches two skills while a grep for the edited text finds one copy.
- **Impact**: For an edit of a step another skill inherits, search the classification tables for the step's name, not only for its text, and name every inheriting skill in the CHANGELOG entry's Affected workflows and in the blast radius.
- **Category**: pitfall
- **Entity**: LAK-S035, LAK-S033
- **Home**: skill:pr-review-concise
- **Enforce-via**: test
- **Verify-at**: plugins/orchestration/skills/branch-diff-review/SKILL.md (step classification table)
- **Scope**: durable

### [2026-12-21] A pattern run over `git diff` output must allow for the prefix column, and a hunk-header check must fix the context width
- **Context**: ownership-lifecycle-memory-rules: plan-critic run 2 fired the plan's "no table row changed" guard and its "the hunk falls after line N" check at planted diffs.
- **Finding**: `^\| [0-9]` never matches a diff, because every diff line opens with `+`, `-` or a space: it printed 0 on a diff that changed a table row, where `^[-+]\| [0-9]` printed 2. A hunk header under git's default three context lines starts three lines before the insertion, so a check that reads the header's line number holds only with `-U0`.
- **Impact**: Anchor a diff pattern after the prefix character, pass `-U0` to any check that reads hunk headers, and fire both at a planted change before trusting their zero.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S013
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-22] `review_weight.py check` counts every worktree of both repositories since the task's start line, so a builder's close prints full whatever its own diff holds
- **Context**: ownership-lifecycle-memory-rules: the builder's close ran `review_weight.py check --slug ownership-lifecycle-memory-rules` after a 5-file docs patch.
- **Finding**: It printed `Close weight: full - 289 path(s) outside .ai/, .specs/ and tasks/ changed since <start>` (exit 1): the 289 paths were other tasks' work in other worktrees, and the task's own new worktree made it full on its own. The written weight rule reads only the worktrees the task wrote to, which the script cannot tell apart.
- **Impact**: Read the script's path list against the worktrees the task's brief names before taking its verdict; until the script takes the task's worktrees as input, its "full" says nothing about one builder's patch.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py
- **Scope**: durable
- **Repeats**: .ai/learnings/external-lessons-plugin.md: [2026-12-21] Builders in a worktree have no review-weight start record, so every stop computes as full

### [2026-12-22] A CHANGELOG entry whose `Files:` line names the pack stamps is false on a branch the brief told not to restamp
- **Context**: ownership-lifecycle-memory-rules: the plan's approved entry names the Core and Orchestration `plugin.json` stamps; the builder's brief moved the stamp to the freeze, and the builder flagged the clause (F1).
- **Finding**: Until the freeze restamps, `publish-check` exits 1 with one blocking probe ("payload changed since its version was set"), which lists exactly the packs the `Files:` clause names; the clause becomes true only with the freeze commit.
- **Impact**: A freeze reads the `Files:` line of each entry it integrates and restamps every pack it names, once, last; a brief that defers the stamp says which entry lines wait for it.
- **Category**: pitfall
- **Entity**: LAK-C005, LAK-S028
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md (Versioning and releasing)
- **Scope**: durable
- **Repeats**: .ai/learnings/verified-caller-identity-rule.md: [2026-12-21] A brief that moves a pack's stamp out of a plan must restate the plan's acceptance rows that need the stamp

## Pattern Discoveries

### [2026-12-22] Carry an approved text into the tree with a script that reads it from the plan's own bytes and compares the diff back
- **Context**: ownership-lifecycle-memory-rules: three skill blocks, a CHANGELOG entry and three `docs/upstream-sync.toml` notes were applied by the builder, and again in fix round 1, from the plan file.
- **Finding**: A script that read each block from the plan, asserted each anchor occurred once and the text was absent, and kept every other TOML row equal landed all of them first time; a compare script fired first at one planted character reported MISMATCH in all three files, then MATCH on the patch, and the patch reader's own compare agreed.
- **Impact**: For a plan that gives every line whole, the builder applies it by such a script with a dry run, and acceptance is the compare script's MATCH after its control fired, not a read of the diff.
- **Category**: pattern
- **Entity**: LAK-S028, LAK-S029
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-21] Scope a review rule by the outcome it guards, and word its evidence sentence as evidence for the whole condition
- **Context**: ownership-lifecycle-memory-rules: plan-critic run 2 on the owner-id bullet for pr-review-concise, then the patch reader's blind probe (three synthetic diffs) and fix round 1 (Minor m1).
- **Finding**: "A read whose signature lacks the owner id" counts where the check lives as the hole and posts findings on code that checks ownership in the route. Once scoped by outcome ("unless that path checks the verified caller's right before the record is used"), a separate sentence "a sibling method that takes the owner id proves the omission", read alone, still pushed a reader of the storage hunk toward flagging the secure case; reworded to "counts only where that check is missing", it no longer did.
- **Impact**: Write a true-positive rule by what goes wrong, with its exemption in the same sentence, and make every evidence sentence conditional on that exemption; probe it with a secure diff whose storage hunk equals the insecure one.
- **Category**: pattern
- **Entity**: LAK-S035, LAK-S013
- **Home**: skill:pr-review-concise
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/pr-review-concise/SKILL.md (Step 7)
- **Scope**: durable

### [2026-12-21] A fresh `git clone --no-local` of the kit runs its gates with no network
- **Context**: ownership-lifecycle-memory-rules: plan-critic run 2 checked that a plan reader can run every builder command under the remote rule.
- **Finding**: In a fresh `git clone --no-local` of the kit, `uv sync --dev --offline` succeeded from the uv cache, so the gates ran with nothing fetched.
- **Impact**: A reader or freeze that must not reach a remote makes its gate clone that way and syncs with `--offline`; a sync that then fails names a package missing from the cache, not a defect of the change.
- **Category**: pattern
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: uv.lock
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] A fix round answers each part of a Minor's fix apart, and its fix read adds a probe case per finding it answers
- **Context**: ownership-lifecycle-memory-rules: fix round 1 (CH-A1) answered Minors m1 to m3; m3's suggested fix had two clauses, of which the coordinator's wording named one, and the fix reader re-ran the blind probe.
- **Finding**: The builder applied both clauses and wrote the wider one in the change record with the words that narrow it, so the choice could be reviewed; the fix reader's probe kept the three original diffs and added one diff for the new clause and one for its exemption, so the probe tested the change, not only the old scope.
- **Impact**: When a finding's fix has parts, apply or narrow each separately and record the narrowing words in the CH- row; a fix read that re-runs a probe adds a positive and a negative case for each finding the fix answers.
- **Category**: convention
- **Entity**: LAK-S006, LAK-S028
- **Home**: skill:post-task-review
- **Enforce-via**: template
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable
