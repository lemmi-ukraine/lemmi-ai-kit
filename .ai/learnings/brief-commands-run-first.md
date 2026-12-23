## Common Pitfalls

### [2026-12-22] `lint handoffs --list-commands` lists no command of a dispatch brief built from the brief template
- **Context**: brief-commands-run-first, the plan's second plan-critic run, checking whether a dispatch brief can use section 9's procedure for a hand-off note's commands.
- **Finding**: The listing reads only a note's `## Preconditions` and `## Verification` sections (`HANDOFF_COMMAND_SECTIONS` in `checks.py`), and the orchestrate brief template's skeleton has neither heading, so the listing prints 0 commands for such a brief. A rule that points a dispatch brief at section 9's procedure inherits that blind listing.
- **Impact**: For a dispatch brief, collect the commands to run by reading the brief, not from `lint handoffs --list-commands`; a 0 from it says nothing about a brief.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:orchestrate
- **Enforce-via**: lint
- **Verify-at**: plugins/core/src/lemmi_ai_kit/checks.py `handoff_commands`
- **Scope**: durable

### [2026-12-22] A change to approved text makes every hand-written size of that text false: the plan's pass values and the records alike
- **Context**: brief-commands-run-first, fix round 1 (CH-A1) added a fourth line to the brief template's rule.
- **Finding**: Three records described the rule as "one sentence" and the upstream-sync note as "3 lines"; the plan's AC-01 pass value (numstat `3 0`, hunk `+202,3`, 334 lines) and its approved blocks A to D measured the old text. After the fix the plan's own acceptance checks failed on the accepted tip until the reader rebuilt the blocks, and the records stayed true only because the builder searched for the old sizes in the same commit.
- **Impact**: With a `design` CH that changes approved text, in the same step: rewrite the approved blocks under a `> Changed after approval` line, update every AC pass value that measures the text (line counts, numstat, hunk header), and grep the changelog entries and sync notes for the old size words ("one sentence", "N lines") before committing.
- **Category**: pitfall
- **Entity**: spec-driven-dev
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: docs/upstream-sync.toml
- **Scope**: durable

### [2026-12-22] A plan text that quotes a pinned base value goes stale when a release restamps the base in between
- **Context**: brief-commands-run-first; the plan's text E said both Orchestration manifests carried one stamp, and a release merged between plan and build restamped them.
- **Finding**: The builder found a different stamp at the base than the plan quoted; the plan was approved against an older base, and the value it quoted was true only there.
- **Impact**: In a plan, name the command that reads a base value (`git show <base>:<manifest>`) and give no number, or have the step that uses it (the freeze) read it live.
- **Category**: pitfall
- **Entity**: spec-driven-dev
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/.claude-plugin/plugin.json
- **Scope**: durable

### [2026-12-22] `review_weight.py check` run in a shared checkout counts peers' commits as the task's change
- **Context**: brief-commands-run-first, the builder's close, run in the main checkout as its brief said, for a 4-file text patch built in a separate worktree.
- **Finding**: It printed `Close weight: full - 272 path(s) outside .ai/, .specs/ and tasks/ changed since <start>`: the paths were other tasks' commits in that checkout, none of this task's. The run also took over 120 seconds and had to be moved to the background.
- **Impact**: Read its path count against `git diff --name-only <base> <tip>` of the task's own branch before treating `full` as the task's weight, and run it where the task's work is.
- **Category**: pitfall
- **Entity**: post-task-review
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py
- **Scope**: durable

### [2026-12-22] `pgrep -f '<script name>'` inside an until-loop matches the loop's own command line
- **Context**: brief-commands-run-first, the patch reviewer's wait for its own suite run to end.
- **Finding**: The loop's command line holds the pattern it searches for, so the "script ended" branch never fired.
- **Impact**: Wait on the run's completion notice or on the log's terminal line, never on a `pgrep -f` whose pattern the waiting command itself carries.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md "Wait for a background job or a sub-agent on its completion notice"
- **Scope**: durable
- **Repeats**: .ai/learnings/false-positive-table-scrub.md: `pgrep -fl pytest` also lists a peer's shell loop that waits for pytest to end, so a "no other suite runs" check reads a waiting shell as a running suite

### [2026-12-22] This Mac's `cat` has no `-A` and `git fsck` has no `-q`
- **Context**: brief-commands-run-first, the builder's anchor script and the fix reader's clone check; each cost one failed command.
- **Finding**: BSD `cat` refuses `-A` (`illegal option -- A`, exit 1); `git fsck -q` exits 129.
- **Impact**: Show line endings with `cat -et` or `od -c`; run `git fsck --no-dangling` and read its (empty) output.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: prose
- **Verify-at**: none
- **Scope**: durable

## Performance Insights

### [2026-12-22] A full suite in a fresh `--no-local` clone took over an hour to reach 83% on this Mac
- **Context**: brief-commands-run-first, the patch reviewer added the whole suite to the plan's checks in its own clone, beside other sessions' runs.
- **Finding**: The reviewer stopped its run after about 62 minutes at 83% by pytest's progress line; the batch's gates run the suite again on the integrated tree anyway.
- **Impact**: A reviewer brief that asks for the plan's checks does not add the whole suite; the targeted tests and `-m whole_surface` cover a text patch, and the freeze runs the full gates once.
- **Category**: performance
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-22] A brief's branch gate named a branch that did not exist: the rule this task adds, met in the field
- **Context**: brief-commands-run-first; the builder's brief said `branch --show-current` prints `fix/...`, while the plan, the worktree and the reflog said `docs/...`.
- **Finding**: No `fix/` branch existed; one `git -C <worktree> branch --show-current` at the time the brief was written would have caught it. The builder asserted the real branch and recorded the discrepancy instead of stopping.
- **Impact**: Run a brief's read-only preconditions (branch, tip, status) against the real worktree before sending it, and mark the ones whose subject does not exist yet "not run", as the brief template now says.
- **Category**: pattern
- **Entity**: orchestrate
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-22] A plan's mitigation that lives only in its Risks table does not reach the shipped text
- **Context**: brief-commands-run-first; the plan's Risks row said a command whose subject does not exist yet is marked "not run", but approved text A lacked it, and the patch reviewer raised it as F1.
- **Finding**: The plan and its critic both saw the risk, and the mitigation was still missing from the diff, because nothing compared Risks rows with the approved texts.
- **Impact**: A reviewer checks each Risks row's mitigation against the diff, and a plan writer puts every mitigation that changes shipped wording into the approved text itself.
- **Category**: pattern
- **Entity**: plan-critic
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md
- **Scope**: durable

### [2026-12-22] A `git archive` export runs the `whole_surface` tests once its files are indexed
- **Context**: brief-commands-run-first, the plan's second plan-critic run, checking the plan's tests without a clone.
- **Finding**: Those tests list their surface with `git ls-files`, so `git init` and `git add -A` (no commit) in the export are enough. Tests that need HEAD or tags (release entries, the version source, publish) still cannot measure there.
- **Impact**: For a quick whole-surface check of a text patch, index an export instead of cloning; run anything that reads HEAD or tags in a clone.
- **Category**: pattern
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: prose
- **Verify-at**: tests/conftest.py
- **Scope**: durable
