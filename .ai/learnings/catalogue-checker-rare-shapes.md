## Common Pitfalls

### [2026-12-22] `review_weight.py check` reads every worktree's moves since the task's start line, so a long task in a busy workspace closes full on paths it never touched
- **Context**: catalogue-checker-rare-shapes, the builder's close: the start line was written at the start of the plan, and the build closed about eleven hours later, after a merged series and other tasks had moved the main checkout and the worktrees.
- **Finding**: The check printed `Close weight: full` on 272 paths outside `.ai/`, `.specs/` and `tasks/` while the task's own diff was 4 files: 111 differed in the build worktree because its start HEAD was older than the fork, 20 in another worktree, and 141 were committed in the main checkout. The effort trial's rule limits the check to the worktrees the task wrote to, but `review_weight.py check` takes only `--slug` and `--record`, so the script cannot apply that limit.
- **Impact**: For a task that outlives other merges, expect a full close from the script and read its path list against the task's own `git diff --name-only <fork> <tip>` before acting on it; a `--worktree` filter (or the start line rewritten when the build worktree is made) would let the script apply the rule itself.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py
- **Scope**: until:the effort trial ends

### [2026-12-22] Equal line counts do not show a file unchanged between a plan's base and a later fork; compare blob ids and re-apply the plan's edits
- **Context**: catalogue-checker-rare-shapes: the plan was written on one base and the branch forked from a later main, where a released fix had changed the test file and `catalogue-format.md`.
- **Finding**: The coordinator expected the apply script's line counts to differ from the plan's; they matched, because the two files had changed by line-neutral edits (16 insertions and 16 deletions), while their blob ids differed. What proved the diff was the approved text was the apply script's own assertion (each anchor and each old text found once) and, in the review, re-running the apply script on copies of the fork's files and comparing each result byte for byte with the tip's file (`cmp`, exit 0 for all three).
- **Impact**: When a plan's base and the fork differ, compare `git rev-parse <commit>:<path>` for each file the plan edits rather than `wc -l`, and verify the built tip by re-applying the plan's edits to the fork's files and comparing the output with the tip's files, instead of reading the diff line by line.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: docs/working-on-the-kit.md section "Mutants and planted controls"
- **Scope**: durable

## Pattern Discoveries

### [2026-12-22] A mutant that drops a whole condition can be killed while an off-by-one of the same condition survives; fire both
- **Context**: catalogue-checker-rare-shapes: the second plan review of the test plan for the practice-fit catalogue checker's quoted-fence closer, whose column condition is `<= MAX_BLOCK_INDENT`.
- **Finding**: The first plan pinned only the dropped condition (a closer accepted at any column). A fresh reader showed that `<` for `<=` (a closer three columns past the markers no longer closes) also passed the whole test file, and on a backstop that fails open: a quoted table a renderer shows goes unread with exit 0. One added row killed it. The patch reviewer then fired two more of its own off-by-ones (`>` for `>=` on the row-pipe count, `<= MAX_BLOCK_INDENT + 1`); each was killed by exactly one added row. A third, counting characters instead of tab-expanded columns, still survives (no row puts a tab in a quoted closer's indent).
- **Impact**: For each comparison a check depends on, fire the boundary mutants (`<` for `<=` and the reverse, the constant plus or minus one) beside the mutant that drops the condition, and for column checks one that counts characters instead of columns.
- **Category**: pattern
- **Entity**: LAK-S046, cc:Bash
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md section "Mutants and planted controls"
- **Scope**: durable

### [2026-12-22] A plant for a backstop's mutant must be a shape the main reading gets wrong, or another rule judges it and the mutant can neither die nor survive on it
- **Context**: catalogue-checker-rare-shapes: the plan reviews built plants for mutants of the practice-fit catalogue checker's backstop, the second reading that names a table the main reading did not read.
- **Finding**: In this checker a table the main reading reads is judged by its own rules, so a plant the main reading handles correctly never reaches the backstop: the mutant's result on it says nothing. The plan's rows work because the unmutated checker names each plant's lines through the backstop (exit 1, rule `table`, the line numbers), which the reviewers checked before using them.
- **Impact**: Before a plant is used against a backstop mutant, run the unmutated check on it and confirm the output names the backstop's rule; a plant whose problem another rule reports tests that rule, not the backstop.
- **Category**: pattern
- **Entity**: LAK-S046
- **Home**: skill:practice-fit
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/test_check_catalogue.py
- **Scope**: durable

### [2026-12-22] pytest's positional parameter ids shift when a row is inserted into a parametrize list, so a script that diffs node ids between two test files counts shifted rows as new cases
- **Context**: catalogue-checker-rare-shapes: the spec writer's mutant script compared the node ids of the practice-fit checker's test file at the base and with the plan's added rows, to find which added case each mutant kills.
- **Finding**: Rows without an explicit id get ids such as `-<argname><n>` by position, so inserting rows into an existing list renumbered the rows after them: the first run counted 16 ids as new where 3 were, and its instrument read NOT MET. Stripping the positional suffix (or keying cases by an explicit id string) gave the true count.
- **Impact**: When comparing test cases between two versions of a parametrized test, key them by an explicit `id=` or by the parameter values, never by pytest's positional node id.
- **Category**: pattern
- **Entity**: cc:Bash
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: docs/working-on-the-kit.md section "Mutants and planted controls"
- **Scope**: durable
