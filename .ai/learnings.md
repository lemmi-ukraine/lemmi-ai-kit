# Project Learnings

This file is a **lean intake buffer**, not a knowledge store. New lessons are appended here by the
`task-learnings` skill, then **periodically drained** to the agent-facing home where each lesson is
actually useful — so this file normally holds only a handful of not-yet-promoted entries.

**Where the knowledge lives (consult these, not one big flat file):**
- **Universal conventions & anti-patterns** → `AGENTS.md` (always loaded).
- **Cross-cutting patterns** → the relevant skill (project-local `.claude/skills/`; kit skills are plugin-managed).
- **Subsystem conventions & gotchas** → the code-adjacent **module / feature `README.md`**.
  **When you work in a subsystem, consult that subsystem's README** — that is where its
  promoted lessons live.
- **Invariant-guarding gotchas** → a co-located code comment at the exact site it guards.

**How entries are added:** `task-learnings` appends each finding as a `### [YYYY-MM-DD] title` block
under the matching `## Category` header (create the header if absent; use a canonical category —
Architecture Decisions, Common Pitfalls, External Service Quirks, Performance Insights, Pattern
Discoveries, Convention Clarifications, Interaction & Workflow Friction). Place each entry under
its **topic** category, never at the file end (a chronological catch-all misleads the
consolidator's clustering).

**How it drains:** periodically (`/learning-consolidator`, ~weekly) each accumulated entry is routed
to its home above and removed here.

---

## Common Pitfalls

### [2026-10-29] A lint run with no --project from the plugin's own folder measures that folder and passes
- **Context**: Giving every printed support-CLI command `--project` and running the printed forms from a foreign working directory.
- **Finding**: `find_project_root` returns its starting directory when no ancestor holds a project marker, and a printed command runs under `uv --directory <plugin root>/src`, so without `--project` the working directory is the plugin's own folder. `lint all`, `lint`, `lint handoffs` and `audit-skills` then exit 0 with "LINT PASSED (0 finding(s))" over nothing, while `lint changelog` and `lint learnings` exit 2 ("no such file"). A relative `--project .` resolves inside the plugin the same way.
- **Impact**: Read a clean lint as evidence only when the run named an absolute project root, and never from a printed form that lacks one. Failing closed in the CLI (cannot measure is never a pass) is an open decision, not a built change.
- **Category**: pitfall
- **Home**: comment:plugins/core/src/lemmi_ai_kit/checks.py:find_project_root
- **Enforce-via**: test
- **Verify-at**: tests/test_printed_commands.py
- **Scope**: durable

### [2026-11-03] A rule pasted into every brief must work for every kind of worker the brief goes to
- **Context**: The Close block of the brief contract is pasted into every brief, and its step 2 told the worker to run the completion review through the Skill tool.
- **Finding**: A worker run by an external agent CLI has no Skill tool, so the step could not be done as written there, and nothing in the block said what such a worker does until one sentence was added to step 2; step 3 still names the skill the same way.
- **Impact**: Beside a rule that every brief carries, list the kinds of worker the brief goes to (a native sub-agent, each external CLI) and ask of each whether it can follow the rule as written; put the fallback in the rule itself.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: test
- **Verify-at**: tests/test_brief_close_block_wording.py
- **Scope**: durable

### [2026-11-04] A shared list file that another tool rewrites on Windows can carry carriage returns, and a shell loop that reads it makes them part of every name
- **Context**: Building a chain of scratch commits from a package list that another session rewrites while the chain is being built.
- **Finding**: The list was rewritten with CRLF line endings between two runs (the file grew from 42 to 60 bytes). `read -r id` kept the carriage return, so every patch name read `<name><CR>.patch` and the build stopped with a message naming a file that exists. The Python readers of the same file split on whitespace and were not affected.
- **Impact**: Strip carriage returns at every shell read of a file another tool may rewrite (`${id//$'\r'/}` or `tr -d '\r'`), read such lists with a whitespace split in Python, and fire the loader once at a CRLF copy before trusting it.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-11-04] A replace-once edit whose old text is the first words of its new text applies again on every run
- **Context**: Writing a re-runnable script that applies a review's 16 exact text replacements to a record, three ledgers and a test docstring.
- **Finding**: One item replaced a sentence with the same words plus a new sentence, so the old text was still present after the edit and the first version of the script appended the new sentence again on the second run (it printed 1 applied and 15 already applied). An item whose old text is not inside its new text does not do this, and only a second run showed it.
- **Impact**: Test whether the new text is already present before testing the old text, and run every edit script twice before it is committed, expecting it to say nothing to do the second time.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-11-06] A trimmed test file keeps dead machinery when a kept test is an instrument table over removed checks
- **Context**: Trimming 24 files to their provable tests with a script that keeps the named tests and the helpers they reach.
- **Finding**: `tests/test_consolidation_text.py` still held 808 lines for 7 tests, because its kept planted-positive test fired controls at the checks of pins that were removed; 194 lines in 18 helpers were reached only by that test and applied to no real file. A detector (helpers reached only by tests whose names say planted, sees, spares or flags) found it, and removing the whole statements of the test that used those helpers brought the file to 463 lines. The same script also wrote a kept test's cooked docstring text into a generated module docstring, and a backslash in it raised a DeprecationWarning; escape backslashes and triple quotes when generated text goes back into a source literal.
- **Impact**: After a trim, list the helpers that only instrument tests reach and read each flagged file; and run the trimmed files with `-W error::DeprecationWarning`.
- **Category**: pitfall
- **Scope**: durable

### [2026-10-29] A prompt that names one note can miss a newer note of the same family written the same day
- **Context**: A session was dispatched with a prompt that named one change-request note, and that note had been superseded the same day by a second version the prompt did not name.
- **Finding**: The named note said on its third line that a newer note in the same folder, written the same day and holding 28 items against its 10, superseded it; the prompt named only the old one.
- **Impact**: Before reading a note a prompt names, glob its source folder for a newer file of the same family.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/dispatch-gates.md
- **Scope**: durable

### [2026-10-30] A skill-directory variable passed in another skill's arguments is replaced by that skill's folder
- **Context**: A skill invoked another skill and passed it a path written with the skill-directory variable.
- **Finding**: The variable in the arguments was replaced with the invoked skill's own folder, not the caller's, so the path pointed into the wrong skill (one record in a return note, not re-tested).
- **Impact**: Describe such a path in words, not as a skill-directory variable in another skill's arguments.
- **Category**: pitfall
- **Home**: skill:skill-reviewer
- **Enforce-via**: prose
- **Scope**: durable

### [2026-11-09] The Write tool turns a typed `\u00a0` escape into the raw character, so a file meant to hold the escape holds a non-ASCII byte instead
- **Context**: task-scoped-learning-capture: the T13 builder's lesson, reproduced by a review (the typed `\u00a0` landed as bytes C2 A0; a typed `\xa0` stayed literal)
- **Finding**: A file written through the Write tool with a backslash-u escape in its text contains the decoded character, not the six characters typed. A test fixture or a document that must carry the escape itself is silently changed, and nothing in the tool's reply says so.
- **Impact**: After writing any file that is meant to contain a backslash escape, scan it for non-ASCII bytes (`python -c "..."` over the bytes, or `grep -P '[^\x00-\x7F]'`) before trusting it; write such fixtures through a heredoc or a script instead.
- **Category**: pitfall
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

### [2026-11-09] A literal phrase grep is blind to a line wrap, so fire it where the phrase is known to exist before trusting its zero
- **Context**: task-scoped-learning-capture: TC-68's check `git grep -n "improvement candidate"` printed nothing on the pin, where the phrase sits as "*Extractor improvement" at the end of one line and "candidate:*" at the start of the next (`session-retrospective/SKILL.md:200-201` at `12c92ab`); the review's wrapped form `-E 'Extractor improvement$|^ +candidate:\*'` found it
- **Finding**: A review check written as a grep for a multi-word phrase answers zero on the pin and zero after the edit alike when the phrase wraps, so "none before, none after" reads as a pass for a check that never saw its target. The two wording-test entries of 2026-10-30 and 2026-11-01 describe the same blindness in tests.
- **Impact**: Fire every phrase grep at the revision where the phrase is known to exist and demand a hit there first; when the phrase may wrap, grep each half, or fold line breaks before matching, and say which was done beside the zero.
- **Category**: pitfall
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/probe_checker.py
- **Scope**: durable

### [2026-11-09] A privacy scan over output files flags the running session's own id in every path, so scan content and name the paths' folder as the exclusion
- **Context**: task-scoped-learning-capture: the main session's bar D/E probe over the extractor's outputs flagged this session's id, which names the output folder (`.ai/tmp/task-learnings/<SESSION-ID>/` and the scratchpad path), in every line that printed a path
- **Finding**: Any scan for session ids over files written under a folder named by the session finds that id in the paths it prints, so a hit in a path is not a leak and a scan that counts it reports a leak that is not there; a scan that excludes the id itself would also miss a real leak of the same id into content.
- **Impact**: Match ids in file content, not in the path strings the run prints; list the output folder's own name as the one allowed site, and keep a planted real id in content as the positive control.
- **Category**: pitfall
- **Home**: skill:task-learnings
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/task-learnings/SKILL.md
- **Scope**: durable

### [2026-11-10] After a squash merge, merging main into a branch that had merged the squashed branch and edited it since conflicts on every ledger the branch changed, and only a tree comparison shows that main adds nothing
- **Context**: Merging origin/main into the consolidation branch after PR #20 landed as one squash commit (`6b01910`) of a branch this branch had merged earlier (`6ddb11b`) and then built on, with the first drain of the intake buffer among the later commits. The PR text had advised a merge commit.
- **Finding**: Git compares the squash commit with the old base, not with the seven commits it replaced, so a later edit of what those commits wrote reads as a conflicting change: three ledgers conflicted, and main's side of the learnings buffer (`6b01910`, against this branch's `b1ca2bf`) carried 36 entry headings, 31 of them removed by this branch's drain and 5 kept, so taking main's side would have brought 31 entries back and duplicated 5. The squash commit's tree id equalled the squashed branch's tip tree and that tip was an ancestor of HEAD, which proves main added nothing this branch lacks. `git merge-tree --write-tree --name-only HEAD origin/main` listed the conflicts without touching the shared tree or index, and `git merge -s ours` recorded the merge atomically (it refuses when the index differs from HEAD, and no session sees conflict markers); the new HEAD's tree id was the old HEAD's. A PR text that promises per-commit revert is void once it is squashed: the seven commits survive only on the branch.
- **Impact**: Before merging main into a branch that holds a since-squashed branch, compare `git rev-parse origin/main^{tree}` with the squashed tip's tree and check that the tip is an ancestor of HEAD. If both hold, dry-run with `git merge-tree --write-tree --name-only`, merge with `-s ours` and assert that the tree id is unchanged; if main holds anything else, resolve by hand. The PR of this branch will repeat the shape for every branch that merged it, and a PR text should not promise per-commit revert.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Scope**: durable

### [2026-11-10] Git Bash can rewrite a `<ref>:<dotted path>` argument into a Windows path list, so `git show origin/main:.ai/learnings.md` fails as an ambiguous revision until `MSYS_NO_PATHCONV=1` is exported
- **Context**: Counting the entry headings of a file at `origin/main` inside a command substitution while checking a merge (the Bash tool here is Git Bash).
- **Finding**: The argument reached git as `origin\main;.ai\learnings.md` and git answered `fatal: ambiguous argument`; the count printed beside that error was `0`, a plausible number. The same shape with a `tests/...` path worked earlier in the session, so the trigger was not isolated (the leading dot of the path is the likeliest). With `MSYS_NO_PATHCONV=1` exported at the top of the call every `<rev>:<path>` form worked, and a Python script's `subprocess` call to git was not rewritten.
- **Impact**: Export `MSYS_NO_PATHCONV=1` at the top of any Bash call that passes `<rev>:<path>` to git, or run the probe from a script, and fire a control at a file known to hold the pattern: a count of 0 headings for a file that holds them means the probe could not see it, the same blindness as the 2026-11-09 entry on phrase greps.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Scope**: durable

### [2026-11-28] review_core.py takes the whole working checkout as the changed set even when `--plan` is given, so in a shared checkout every run reports about a thousand foreign paths and exits 2
- **Context**: consumer-retro-consolidation: K-01 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit and project, real with corrected counts, captured before but not fixed, priority high, 22 sessions.
- **Finding**: post-task-review's review_core.py must take its changed set from `--plan` when one is given; reading the working checkout in a multi-session tree turns every run into a ~1,000-path, exit-2 report that misses git-ignored deliverables and prints other sessions' untracked file names. Evidence: `main()` builds the set from `git diff --name-status <base>` plus `git ls-files -o --exclude-standard` and uses `--plan` only for its "changed, not in plan" and "in plan, not changed" lists; of 85 saved outputs, 82 listed 856 to 1,249 changed paths, 83 exited 2, 63 fell back to the SAMPLE matrix, 31 of 78 runs with a plan saw none of the plan's git-ignored files, and 71 printed the names of untracked files that others keep in the checkout. `names = sorted(labels) + given` lets a name passed with `--symbol` fall past the 30-name cap unsearched.
- **Impact**: Proposed change: when `--plan` is given, filter the changed set to the plan once at the top of `main()` and give `_derive_symbols` the plan paths; print plan entries that are git-ignored as "ignored (not diffed)"; reduce every other changed path to one count line; set `names = given + sorted(labels)`; keep exit 2 and the SAMPLE fallback; Step 0 of SKILL.md says to pass `--matrix`. Measure: a one-path-plan call exits 0 in under 200 lines, and saved outputs over 100 KB or holding foreign untracked file names fall to 0.
- **Category**: pitfall
- **Home**: tasks:tasks/TECH-consumer-retro-consolidation.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_core.py
- **Scope**: durable

### [2026-11-28] branch-switch has no refusal for a live peer session in the same checkout, so a model-initiated switch moves HEAD under it and Step 2 stashes its tracked edits
- **Context**: consumer-retro-consolidation: K-07 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with an out-of-date headline mechanism, captured before but not fixed (the untracked-stash half was fixed in the 2026-11-05 build), priority medium, 5 sessions.
- **Finding**: In a checkout shared by several live sessions, a model-initiated branch switch must refuse when another session wrote to the tree recently; the staged-file and worktree checks do not see a peer's unstaged edits. Evidence: the extra gate's three absolute refusals cover another worktree holding the target, files staged by another session, and a cascade, rebase or force-push; none covers a live peer with unstaged edits, and Step 2 still stashes every tracked change past a handful (123 modified files in one case). Two of the kit's own pre-switch backup folders were stamped inside another session's active window, and one session reported the checkout moving under it.
- **Impact**: Proposed change: add a fourth absolute refusal, "Another session is live in this checkout", checked as a `<git dir>/pre-switch-backups/` folder or a `git status --porcelain` path written in the last 15 minutes that this session did not write; stop and hand back to the user. Measure: backup folders stamped inside another session's active window, and "checkout moved under me" reports; target 0.
- **Category**: pitfall
- **Home**: skill:branch-switch
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/branch-switch/SKILL.md
- **Scope**: durable

### [2026-11-28] The kit's AGENTS.md template repeats a "Glob/verify first" rule that becomes a 20-second ripgrep timeout in trees with large git-ignored scratch folders
- **Context**: consumer-retro-consolidation: K-08 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner project (the kit half is the template only), real with corrected counts, captured before but not fixed, priority low for the kit, 99 sessions in the consumer.
- **Finding**: "Glob/verify first" becomes a 20-second timeout trap in repositories with large git-ignored scratch trees; verify exact paths by reading them or with `ls`, and use Glob only for wildcards with a narrow `path`. Evidence: Glob does not respect `.gitignore` by default, so a root-anchored Glob walked about 726,000 files, 95% of them in a git-ignored scratch folder; 378 timeout lines appeared in 234 of 556 digests from 99 sessions, 340 of about 900 Glob calls in Glob-only batches timed out, and in a same-minute test 3 of 3 root-path Globs timed out while 2 of 2 with `path` set returned at once. The kit's worker preamble names no tool; the template's "`Glob`/verify first" is what scaffolded projects inherit, and the kit-shipped part of this repository's own AGENTS.md carries the same words.
- **Impact**: Proposed change: give the template sentence the verified wording: a path a brief names is read directly (a missing file fails at once), an assumed path is checked with `ls`, and Glob is for wildcards only, with `path` set to the narrowest folder. Measure: ripgrep-timeout lines per Glob call, and timed-out Globs on an exact path, in scaffolded projects.
- **Category**: pitfall
- **Home**: skill:kit-setup
- **Enforce-via**: template
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md
- **Scope**: durable

### [2026-11-28] test-planner and spec-driven-dev name `.ai/templates/test-plan.md` with no fallback, but only kit-setup's scaffold creates it, so unscaffolded projects improvise test plans from an old spec
- **Context**: consumer-retro-consolidation: K-09 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner project (the kit half is a fallback sentence), real with corrected counts, not captured before, priority low, 2 sessions.
- **Finding**: Projects that adopt the kit without kit-setup's scaffold lack the managed templates that test-planner and spec-driven-dev name; the skills should name a fallback instead of letting agents copy an old spec. Evidence: in 2 sessions a run looked for `.ai/templates/test-plan.md`, which the project lacked: one Read failed with path-not-found and the agent built the plan from other sources, the other mirrored the most recent spec. The kit ships `test-plan.md` and `test-cases.md` as managed templates that only the scaffold places.
- **Impact**: Proposed change: where the two skills name `.ai/templates/test-plan.md`, say what to do when it is absent (read the kit's managed asset under the core plugin's `src/lemmi_ai_kit/assets/ai/templates/`, or run kit-setup's scaffold). Measure: Reads of those template paths that return path-not-found; target 0.
- **Category**: pitfall
- **Home**: skill:test-planner
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/test-planner/SKILL.md
- **Scope**: durable

### [2026-11-28] Kit text that briefs copy verbatim hard-codes hand-off contract v3, which is false in a project that pins another version
- **Context**: consumer-retro-consolidation: K-16 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit and project, confirmed as stated, captured before but not fixed (an open question since 2026-10-28), priority high, 11 sessions.
- **Finding**: Kit text that briefs copy verbatim must not hard-code a contract version; "line 1 stays v3" in a project that pins v1 produced 25 override sentences and workers reverse-engineering the project's lint. Evidence: orchestrate's close block and brief-template say to write from `.ai/templates/handoff.md` and that line 1 stays `<!-- handoff-contract: v3 -->`; agent-delegate's `handoff-stub.md` and core's `assets/ai/templates/handoff.md` carry v3; the consumer's lint and close routine accept only v1; 27 dispatch files carried the v3 text, 25 of them with a sentence overriding it, and 3 workers read lint or hook source to learn the contract. The 2026-11-03 entry on a rule pasted into every brief is the same family: pasted text must hold in every context it lands in.
- **Impact**: Proposed change: in the close block and the brief-template, replace the literal marker with "the marker line your project's `.ai/templates/handoff.md` carries", so a verbatim copy stays true where a project pins another version. Measure: briefs carrying a hand-off-contract override sentence, and workers reading lint or hook source to learn the contract; target 0.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: test
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-11-28] The retrospective extractor counts hook denials on the main thread only, matches exit-code text anywhere in a result, and files harness refusals and usage limits as agent errors
- **Context**: consumer-retro-consolidation: K-22 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, captured before but not fixed (applied for the main thread only in the 2026-11-04 build), priority high, the whole corpus.
- **Finding**: The retrospective extractor must count hook denials in sub-agent walks too, anchor its exit-code match at the start of a result, and count usage limits and harness refusals as events of their own; otherwise most of the sub-agent "runtime-exit" and "tool-error" numbers are guard denials and search timeouts. Evidence: `is_hook_denial` is called in `process_session` and never in `render_subagent`; `classify_error` matches an exit-code pattern anywhere in the lower-cased result, so 20 records that open with ordinary output were misfiled; all 713 visible hook denials carry the `PreToolUse:<Tool> hook error:` prefix, so the schema's "Known loss" note is wrong and `cd-denial`, anchored at the result's opening, reads 0 by construction; 378 ripgrep timeouts count as agent tool-errors; a usage limit counts once per stopped agent (589 sub-agent stops from 31 distinct parent-and-reset events). 426 of 561 visible sub-agent runtime-exit records are hook denials. The 2026-11-09 entry on a new taxonomy class applies to every class this adds.
- **Impact**: Proposed change: call `is_hook_denial` in `render_subagent`, emit `subAgentErrorTaxonomy.hookDenials` with a per-parent count, and replace the schema's "not counted here" line; anchor the exit-code match at the result's opening, with a fixture for the misfiled shape; count usage limits as events (parent and reset time); add harness-refusal shapes (ripgrep timeout, sub-agent report-file refusal, auto-mode denial) outside the agent categories; let `cd-denial` match behind the hook-error prefix. Measure: aggregate.json carries a sub-agent hookDenials count at least equal to the visible sub-agent records that open with "PreToolUse:".
- **Category**: pitfall
- **Home**: tasks:tasks/TECH-consumer-retro-consolidation.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

### [2026-11-28] The extractor prints every SubagentHandback and StructuredOutput call with empty arguments, so a retrospective cannot audit what workers returned
- **Context**: consumer-retro-consolidation: K-23 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real and wider than claimed, not captured before, priority high, the whole corpus.
- **Finding**: A retrospective must see what workers returned: the extractor's argument summary needs a branch for SubagentHandback (`message`) and StructuredOutput (the whole input); the generic fallback printed 319 of 319 returns empty. Evidence: `tool_input_summary()` falls back to `description`, `prompt` or `query` capped at 100 characters, while a hand-back's report is its `message` argument and StructuredOutput's is the whole input; all 99 StructuredOutput lines and all 220 SubagentHandback lines in the digests carried no argument text (control: 428 Skill lines, 0 empty); 4 of 8 quotes missing from the digests for one candidate sat in workers' returns and had to be traced by hand.
- **Impact**: Proposed change: before the fallback, add one branch for the two return tools (SubagentHandback's `message`; StructuredOutput's top-level keys plus the start of each value), passed through `redact()` with a cap of about 600 characters, and a fixture test that fails on an empty preview. Measure: digest lines for the two tools with no argument text; target 0.
- **Category**: pitfall
- **Home**: tasks:tasks/TECH-consumer-retro-consolidation.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

### [2026-11-28] Extractor digests cover a sample of the corpus (383 of 2,360 sub-agents, 23 main digests cut at 120 KB, skill loads counted on the main thread only) and do not say what they leave out
- **Context**: consumer-retro-consolidation: K-24 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, lane measurements without a checker's verdict, not captured before, priority medium, the whole corpus.
- **Finding**: A retrospective built on extractor digests reads a sample, not the corpus: 1,977 of 2,360 sub-agents had no digest, 23 main digests were cut at 120 KB and skill loads were counted on the main thread only, so the extractor must state what it left out. Evidence: 1,355 error-bearing sub-agents were never emitted, so the digests cover 561 of 2,036 sub-agent runtime-exit records and 328 of 1,483 tool-error records, and emission skews toward hook denials and harness shapes; the main-thread residual sits in the 23 cut digests; `skillInvocations` and `skillsBlocked` miss 77 and 72 sub-agent loads of post-task-review and task-learnings; command heads cut at 100 characters and result heads at 120 leave 151 error records unclassifiable; `sweep_user_corrections.py` lacks pace and comprehension markers ("so long", "explain") and cuts each hit at 260 characters.
- **Impact**: Proposed change: count skill loads and blocked skills in sub-agent walks; record in aggregate.json, per parent, how many sub-agents were not emitted and how many error records they hold; raise the command and result caps for error records; add the missing pace words and skip prefixes to the correction sweep. Measure: an explicit per-parent count of unemitted error-bearing agents, skill-load counts that include sub-agents, and fewer unclassifiable error records.
- **Category**: pitfall
- **Home**: tasks:tasks/TECH-consumer-retro-consolidation.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

### [2026-11-28] session-retrospective's durability check requires a committed changelog entry even with `--proposals-only`, so a project that keeps suggestions out of its ledgers fails the last gate by design
- **Context**: consumer-retro-consolidation: K-28 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner project (the verified fix is a project rule; the kit half is `check_report.py`), real with corrected counts, captured before but not fixed, priority medium, latent (every retrospective in that project hits it).
- **Finding**: session-retrospective's durability check must not require a committed changelog entry for a proposals-only run; where suggestions get no ledger entry and nothing is committed without review, the run otherwise fails its last gate by design. Evidence: Phase 7's seam keeps P1/P2 as proposals "each named in the changelog entry", and `check_durability` fails unless a dated changelog heading is reachable from HEAD even with `--proposals-only`; the consumer's rule is that a suggestion gets no changelog or hypothesis entry and the session commits nothing. A 2026-09-13 recommendation, that a defect with a known mechanical fix is a P1/P2 item and never a P4 learning, is still absent from the skill.
- **Impact**: Proposed change: let `--proposals-only` skip the committed-entry requirement or accept an uncommitted record, so a proposals-only run can pass every check; add the rule that a defect with a known mechanical fix is a P1/P2 item, never a P4 learning. Measure: a proposals-only run passes every `check_report.py` check with no ledger entry and no commit.
- **Category**: pitfall
- **Home**: tasks:tasks/TECH-consumer-retro-consolidation.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/check_report.py
- **Scope**: durable

### [2026-11-28] Two latent conflicts: task-learnings Step 6 appends to AGENTS.md without asking, and session-retrospective step 4f runs `audit-skills` on a default scope that holds no skills in a plugin-only fleet
- **Context**: consumer-retro-consolidation: K-32 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, lane observations not checked as candidates, latent (no harm in the window), priority low.
- **Finding**: Retrospective instruments must point at where the consumer's skills actually live: `audit-skills`' default `.claude/skills` scope reads nothing in a plugin-only fleet, so step 4f measured nothing. Evidence: step 4f prescribes `audit-skills` to test zero-invocation cause (c); in a project whose skills live in a plugin folder the default scope held 0 skills and gave 11 false MAJOR "ghost listing" findings and 2 BLOCKERs, while `--skills-dir` on the plugin's skills folder gave 11 skills and 0 findings. Separately, task-learnings Step 6 appends bullets to a consumer's AGENTS.md "Do not" section, against that consumer's rule not to auto-edit shared infrastructure (0 such edits were observed after 86 loads). The 2026-10-29 entry on a lint run without `--project` is the same class: a default scope that measures the wrong folder.
- **Impact**: Proposed change: step 4f passes `--skills-dir` for every skill root the session's skill list shows (plugin folders included) and reports a zero-skill scan as "not measured"; task-learnings Step 6 asks before editing AGENTS.md, or defers to a project override. Measure: step-4f audits that report 0 skills; AGENTS.md edits by task-learnings without a project opt-in.
- **Category**: pitfall
- **Home**: skill:session-retrospective
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/session-retrospective/SKILL.md
- **Scope**: durable


## External Service Quirks

### [2026-11-28] Under the Agent-tool harness a plain-text final message is not delivered, so the worker preamble's "your final message is the return value" costs an injected extra turn
- **Context**: consumer-retro-consolidation: K-13 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit and project, real with corrected counts, not captured before, priority low, 2 sessions (4 occurrences).
- **Finding**: Under the Agent-tool harness a worker's return is one SubagentHandback (or StructuredOutput) call made last; "your final message is the return value" costs an injected extra turn or interim hand-backs. Evidence: section 4 of the worker preamble says "Your final message *is* the return value" and names no hand-back tool; 1 of 9 verifiers ended with plain text and drew the harness's "Your report has not been delivered" reminder, and a worker that ended its turn to wait for its own nested reviewers drew it twice and handed back three interim reports before its final one.
- **Impact**: Proposed change: replace the line with "If your tools include a hand-back tool (SubagentHandback; StructuredOutput in a workflow), your return is ONE call of it, made last; a plain-text final message is not delivered. Do not end your turn while agents or monitors you started still run: the harness may read a turn end as a missing hand-back." Measure: hand-back reminders injected, and sub-agents with more than one hand-back call; target 0.
- **Category**: external-api
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-11-28] A full five-pack install plus a project plugin overflows Claude Code's skill-listing budget, so matching kit skills are listed by name only and never load
- **Context**: consumer-retro-consolidation: K-21 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner project (the fix is a project setting; the kit half is optional guidance), real with corrected counts, captured before but not fixed, priority medium, 9 sessions.
- **Finding**: A full kit install overflows Claude Code's skill-listing budget: 19 of 51 skills were listed name-only, including 15 of the 18 never-loaded ones, so matching triggers never reached the model; consumers need `skillOverrides` for unused skills or a larger listing budget. Evidence: per the Claude Code skills page that a lane fetched, the budget scales at 1% of the model's context window and drops the descriptions of the least-invoked skills; the 51 installed skills carried 30,476 characters of description; analyze-logs was never loaded although log files were handed over twice, and one agent said scout-review had no description in its list.
- **Impact**: Proposed change (optional): the kit's setup guidance tells consumers that a full five-pack install plus a project plugin exceeds the default listing budget, and shows `skillListingBudgetFraction` and `skillOverrides`. Measure: skills shown name-only in a fresh session; operator prompts pointing a session at a skill it should already have loaded.
- **Category**: external-api
- **Home**: skill:kit-setup
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/kit-setup/SKILL.md
- **Scope**: durable

### [2026-11-28] Claude Code deletes transcripts after 30 days by default, so a requested retrospective window silently loses its first days unless intake checks `cleanupPeriodDays`
- **Context**: consumer-retro-consolidation: K-27 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit for the pre-flight check (the setting is the operator's), measured in the retrospective's own run, priority medium.
- **Finding**: Claude Code deletes transcripts after 30 days by default, so a retrospective checks the oldest transcript and `cleanupPeriodDays` at intake, or a requested window silently loses its first week. Evidence: a window requested from 2026-10-21 started on 2026-10-28 because older transcripts had been deleted under the default retention; `cleanupPeriodDays` was set in neither the user nor the project settings, and the skill does not check retention before it promises a window.
- **Impact**: Proposed change: at intake, read the oldest transcript date and the `cleanupPeriodDays` setting; if the requested window starts earlier, say so before the run and name the setting that keeps a longer history. Measure: retrospectives whose effective window starts later than requested without a pre-run notice; target 0.
- **Category**: external-api
- **Home**: skill:session-retrospective
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/session-retrospective/SKILL.md
- **Scope**: durable

## Performance Insights

### [2026-11-06] Removing 83 wording-test files cut the test count in half and the suite time by nothing
- **Context**: The sentence-pin removal (83 files, 1,750 items) was expected to be partly a speed gain.
- **Finding**: `pytest --collect-only` went from 4,782 to 2,412 items, but the six-process split's longest process went from 171 s to 181 s (the files are dealt differently to the processes), and the 83 removed files run in 11 s serially against about 560 s of process time in all. Substring and count tests cost milliseconds; the time is in the tests that start hooks, scripts and git.
- **Impact**: Do not promise a faster suite from removing wording tests, and measure the removed files alone (`pytest <files> --durations`) before writing any time claim; the case for removal is maintenance and false reds.
- **Category**: performance
- **Scope**: durable

### [2026-11-28] A 70-agent verification wave emptied the 5-hour usage window in about 8 minutes with zero verdicts, while a script did the same mechanical checks for free
- **Context**: consumer-retro-consolidation: K-25 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit (the skill drives the run), measured in the retrospective's own run, priority high.
- **Finding**: Run quote and spread checks by script and give agents only the judgment lenses, several candidates per agent; a 70-agent verification wave emptied the 5-hour window in 8 minutes with zero verdicts. Evidence: 198 checks for 104 candidates were launched at once: 75 checkers started, 0 verdicts, about 10.2M tokens; re-run on Sonnet with about 28 at once, the wave was cut at about 37 minutes with 26 verdicts for about 14.3M tokens, so the cheaper model was not lighter by tokens; a script then checked 1,185 quotes and the session spread for nothing, and Opus ownership checkers holding at most 4 candidates each settled the remaining 91 for about 6.8M tokens. The read wave had the same shape: 68 planned units, 28 returned, 9 cut, 31 never started.
- **Impact**: Proposed change: do the mechanical checks (verbatim quote matching, session spread) by script before any agent verification; size each wave from a per-agent token estimate against the remaining window, batch several candidates per agent, and launch no wider than the window can finish; measure a cheaper model's cost instead of assuming it. Measure: verdicts per million tokens in the verification phase, and verification attempts cut by a usage limit.
- **Category**: performance
- **Home**: skill:session-retrospective
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/session-retrospective/SKILL.md
- **Scope**: durable


## Pattern Discoveries

### [2026-11-09] A new taxonomy class changes every count that sums the taxonomy, so enumerate those consumers before the class lands
- **Context**: task-scoped-learning-capture: `environment` joined `ERROR_CATEGORIES` in `aabd7c0`; a cold read found that a sub-agent stopped only by the usage limit then counted as error-bearing, filled the 8 emitted transcripts and the deep-dive picks in path order, and pushed out the one agent that failed on its own; the digest's twice-or-more gate also tripped on two unrelated refusals (fixed in `1b5e6c2`)
- **Finding**: Adding a category to a classifier is additive at the classifier and silently non-additive everywhere a total is summed, a boolean "has errors" is derived or a rank is taken from the sum: `agentsWithErrors`, the emission order, the deep-dive rank and the digest's gate all changed meaning without any test moving.
- **Impact**: Before landing a new class, grep every consumer of the summed count and the derived boolean (`errorsByCategory`, `errorCount`, `agentsWithErrors`, `_qualifying`) and decide for each whether the new class belongs in it; write the test that plants more new-class items than the cap beside one old-class item.
- **Category**: pattern
- **Home**: comment:plugins/core/skills/session-retrospective/scripts/extract_sessions.py:ERROR_CATEGORIES
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py:_errors_outside_environment
- **Scope**: durable

### [2026-11-28] session-retrospective has no standard kit-facing output, so kit-owned findings stay buried in project reports unless someone commissions a separate report
- **Context**: consumer-retro-consolidation: K-29 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, reported by the consumer's operator as the run's main recommendation, priority high.
- **Finding**: A consumer's retrospective should end with a standalone kit-facing report (stable ids, kit file and version, change, measure, learning candidate, JSON) as a standard output; otherwise kit-owned findings stay buried in project reports. Evidence: the run kept 100 findings, 14 kit-owned and 6 shared, and produced no kit-facing output; the report was commissioned mid-run, and the per-owner split built for its writers cut its text fields at 300 to 900 characters, so all 20 statements had to be rebuilt from the full records. The filed report is itself a worked example of the format.
- **Impact**: Proposed change: make a kit-facing report a standard output of session-retrospective: every finding owned by the kit or shared, in a standalone file, untruncated, with stable ids, the kit file with heading and version, the proposed change, a measure, one learning-candidate sentence and a machine-readable block. Measure: retrospectives that end with a kit report written by the run.
- **Category**: pattern
- **Home**: skill:session-retrospective
- **Enforce-via**: template
- **Verify-at**: plugins/core/skills/session-retrospective/SKILL.md
- **Scope**: durable


## Convention Clarifications

### [2026-11-28] Kit skills print script calls with bare `python` and shell blocks that open with a `NAME=value` assignment, and workers run them as printed
- **Context**: consumer-retro-consolidation: K-19 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, captured before but not fixed, priority medium, 12 sessions.
- **Finding**: Printed commands get executed as printed: kit skills print script calls in the uv form and never open a shell block with an assignment, and the hygiene tests must cover `${CLAUDE_SKILL_DIR}/scripts/` calls and comment-first blocks. Evidence: post-task-review's Review Pipeline prints `python -B "${CLAUDE_SKILL_DIR}/scripts/review_core.py" ...`, and 36 more start-of-line bare-python lines sit in 11 skill files against 17 `uv run` lines in 8; stacked-pr-planner step 6, initiative-cleanup, kit-setup and vertical-slice open blocks with an assignment that a consumer's shell hook, and the kit's own optional `gate_shell_prefix.py`, deny; workers ran the bare form on the plugin cache 5 times in 3 sessions. `tests/test_printed_commands.py` fixes one form only for `-m lemmi_ai_kit` calls, and `tests/test_assignment_led_commands.py` counts a comment line as a block's opening line, so a comment-first block passes.
- **Impact**: Proposed change: print every skill-script call as `uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/<x>.py" ...`, starting with review_core.py and probe_checker.py; widen `test_printed_commands.py`'s one-form rule to `${CLAUDE_SKILL_DIR}/scripts/` calls; rewrite the assignment-led blocks and stop exempting a block whose first line is a comment. Measure: bare-python command lines in skill files (target 0), and bare `python -B` runs on a plugin cache path in the next window (target 0).
- **Category**: convention
- **Home**: tasks:tasks/TECH-consumer-retro-consolidation.md
- **Enforce-via**: test
- **Verify-at**: tests/test_printed_commands.py
- **Scope**: durable

### [2026-11-28] Plugin content changed under an unchanged version string, so the plugin manager reported "already at latest" and consumers refreshed caches by hand
- **Context**: consumer-retro-consolidation: K-20 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, a lane measurement with no session record, captured before but not fixed, priority medium, structural (every consumer).
- **Finding**: Bump the plugin version suffix on every content change: under an unchanged version the plugin manager reports "already at latest", consumers refresh caches by hand, and version-stamped findings become ambiguous. Evidence: all five plugin caches were byte-identical to `42dc8fbc` (the PR #21 merge of 2026-11-10) while the manifests still read `0.2.0+codex.20261104222425` and the consumer's registry named `906622eb`; the update reported already-latest and the cache was refreshed by hand, so every version-stamped finding in the report names two contents depending on the date. The research plugin still reads `0.2.0`.
- **Impact**: Proposed change: bump the version suffix on every content change and record the source commit in the payload; a check that fails when payload files changed since the last stamp while the version string did not would make it mechanical. Measure: at the next install the version string changes whenever any payload file differs, and the recorded commit resolves and matches the content.
- **Category**: convention
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: plugins/core/.claude-plugin/plugin.json
- **Scope**: durable

### [2026-11-28] hypothesis-validator has no verdict for evidence that exists behind a missing credential, so elapsed entries were proposed PENDING or DORMANT and overturned
- **Context**: consumer-retro-consolidation: K-31 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, not captured before, priority low, 1 session (7 same-cause overturns).
- **Finding**: Evidence that exists behind a missing credential is INCONCLUSIVE with the credential named, never PENDING or DORMANT; the gap produced 7 same-cause overturns in one validator pass. Evidence: 13 proposed status changes were overturned at the approval gate in one pass on an older core build, 7 of them elapsed entries whose evidence was CI or pull-request data the session could not read without a token; the INCONCLUSIVE row says only "evidence is ambiguous/absent", and DORMANT applies only to an event that has not occurred.
- **Impact**: Proposed change: one sentence under the Step 4 table: evidence that exists but needs a credential this session lacks (for example CI or pull-request data behind a token) is INCONCLUSIVE, naming the credential and the read that would settle it, offered at the Step 5 gate; never PENDING or DORMANT, because the event has happened. Measure: proposals overturned at the gate whose evidence was credential-gated; target 0.
- **Category**: convention
- **Home**: skill:hypothesis-validator
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/hypothesis-validator/SKILL.md
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-11-08] A classifier of objective tests built from code signals misses the objective checks that live inside prose files, and only a full cold read shows how many
- **Context**: The sentence-pin removal classified 135 test files with two code-signal detectors and independent reads of the 19 flagged files; five more files were found by chance to compare a stated count with the list it counts.
- **Finding**: A cold re-read of all 83 removed files and of what was dropped from 24 trimmed files, by twelve independent readers, marked 63 of the 107 as holding at least one code-provable assertion that the tip leaves unguarded or half guarded (234 assertions: 64 covered, 52 partly, 118 not). The 24 refutations that ran refuted none (13 confirmed, 11 partly; 5 rated major). The kinds: counts against lists, forbidden-class scans, reachability of a reference from its SKILL.md, ids cited against headings, copies that must agree. A reachability probe found no orphan reference today; a table-shape probe found one malformed row (an unescaped pipe in a code span) in a shipped skill that no removed test covered either.
- **Impact**: Before a bulk deletion of tests, have someone other than the classifier read every file, and restore each recurring class as one generic check (reachability, table shape, cited-heading resolution) instead of keeping per-file pins or accepting the loss silently.
- **Category**: interaction
- **Scope**: durable

### [2026-11-08] A verdict table and the appendix that drives the script can disagree, and the script's input wins
- **Context**: Twenty-four trims were applied by a script from a per-file keep list (an appendix) while the verdict table carried a note per file.
- **Finding**: For one file the note said to keep the one test that derives the score bands from the skill; the appendix listed four other tests, and the trimmer followed the appendix. The kept set held two skill pins and the control of a helper that no kept test applies to the real files, and the one invariant that mattered was gone.
- **Impact**: Generate the script's keep list from the verdict table (one source), or assert after the run that every test a note names is present at the tip.
- **Category**: interaction
- **Scope**: durable

### [2026-11-08] A rule against a practice needs the practice's origin traced by commit and by brief, and its live carriers fixed in the same change
- **Context**: The AGENTS.md bullet against sentence-pin tests was justified by the decision record's "named test" column prescribing a wording test per row.
- **Finding**: The column names a wording test in 5 to 7 of 28 rows. Most pins came from the passes' build method (test first, red on the old text, a planted removal) and from an untracked kickoff brief that still says every wording test fires at a planted removal. Live carriers were left after the first version of the change: seven intake entries that anchor on removed tests, of which five teach wording-test craft and name `agents-rule` or `skill:test-conventions` as their home (the next drain would have promoted them; they were marked superseded in the same change, and the two general lessons among the seven stay), and a sub-agent line of AGENTS.md that expected "a new test red on the old text and green on the patch" (reworded in the same change).
- **Impact**: Before writing a rule against a practice, trace its origin by commit log and by the briefs that drove it, grep the intake buffer and the always-loaded files for the practice's own instructions, and annotate or reword each carrier in the same change.
- **Category**: interaction
- **Scope**: durable

### [2026-11-08] Broken shell quoting is the top sub-agent error shape, so run a multi-line probe from a file
- **Context**: First session retrospective, 2026-10-25 to 2026-11-08 (41 sessions, 792 sub-agents, 14 deep-dives).
- **Finding**: "unexpected EOF while looking for matching" appears in 21 of the 150 emitted sub-agent transcripts, from 12 parent sessions, the most common shape by transcripts (second by hits, 26 against 27 for never-read edits); the deep-dives add heredocs that mangled a regex, `python -c` with backslashes, backticks run inside double quotes, and nested quotes passed from PowerShell into a container. The taxonomy files all 26 emitted hits as runtime-exit, so they read as failed runs.
- **Impact**: Write a multi-line probe to a file in the scratch directory and run it by path; never pass a script or a regex through a second shell layer. The worker preamble already asks for a script file, but only for the `NAME=` hook's case; widen that line.
- **Category**: interaction
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-11-08] The Edit tool needs a Read-tool read first, and a shell view does not count
- **Context**: First session retrospective, 2026-10-25 to 2026-11-08, sub-agent deep-dives.
- **Finding**: Two sub-agents each lost a batch of 6 edits to "File has not been read yet. Read it first before writing to it." on files they had only viewed with `cat` or `sed`. The extractor's `edit-stale-read` class (99 hits in 13 sessions) also counts "File has been modified since read"; in the 150 emitted transcripts the split is 27 never-read to 11 modified-since-read.
- **Impact**: Read each file with the Read tool before its first Edit, even after viewing it in a shell.
- **Category**: interaction
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-11-08] Hand off at a wave boundary before the context runs out
- **Context**: First session retrospective, 2026-10-25 to 2026-11-08, session deep-dives.
- **Finding**: In 3 of the 8 deep-dived sessions the context ran out before a hand-off was written: in 2 the operator had to order the hand-over, and 1 worked to 7.58 MB past the operator's 5 MB line. The orchestrate skill already says to hand off on a leading trigger and to state the hand-off decision at every wave boundary (in the kit since 2026-08-23), but none of the 3 sessions invoked that skill.
- **Impact**: Do not add more wording to orchestrate: put the wave-boundary decision ("continuing, N waves left" or "handing off") where these sessions read it, as a line in the kickoff and hand-off templates that `lint handoffs` checks.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: lint
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md
- **Scope**: durable

### [2026-11-09] A checkpoint whose Landed section is kept current while its Running and Next sections keep the morning's plan sends a resumer to repeat landed work
- **Context**: task-scoped-learning-capture: `CONTINUE.md` at 11:35 listed T3 under "Patches ready, not landed" and "Next 1: land T3, then build T4, then T5" while its Landed section recorded all three commits; its Next list omitted the built T13
- **Finding**: A checkpoint is appended to at each milestone, so the sections that record facts grow correctly while the sections that prescribe action keep their first text; the file then contradicts itself, and a resumer who reads "Next" first acts on the stale half.
- **Impact**: At every checkpoint save, rewrite "Running", "Patches ready" and "Next" from the Landed section (or delete the ones that no longer apply) and move the header's time; a hand-off lint could refuse a Next item that names a commit the log already holds.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-11-28] A fresh reader can open the planted-claim key or a sibling reader's notes when they sit in its run folder, which voids the plant check
- **Context**: consumer-retro-consolidation: K-02 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, captured before but not fixed (it recurred after an operator-memory note), priority low, 2 sessions.
- **Finding**: In a fresh-reader round the planted-claim key and the other readers' notes must be unreachable from the reader's run folder, not merely absent from the artifact; a key left in a scratch status file voided half of one plant check. Evidence: `fix-rounds.md` section 2 says only to keep the key "out of the artifact", and `fresh-context-review.md` section 2 lists what the brief carries but not what else the reader may open; in one session a reviewer read the key from a status file in the reviewers' scratch folder, and in another a verifier read a sibling role's notes in the shared run folder.
- **Impact**: Proposed change: keep the key out of every file the reader can open while it runs (the artifact, run-folder ledgers and notes, its brief); hold it in the launching script or a file no brief names; grep the run folder for the plant words before launch; tell each reader to open only the files its brief names. Measure: reviewers or critics that open a file naming the plants or another reader's notes; target 0.
- **Category**: interaction
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-11-28] plan-critic's frontmatter description scopes it to the spec-driven-dev pipeline while its body says before any plan, so it does not fire before audit, initiative or improvement plans
- **Context**: consumer-retro-consolidation: K-03 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, captured before but not fixed, priority medium, 5 sessions (the consumer's operator had to ask in 3).
- **Finding**: A skill's frontmatter description is its trigger: plan-critic's description, narrower than its body ("inside the spec-driven-dev pipeline"), kept the gate from firing before audit and initiative plans, and the operator had to ask for it in 3 sessions. Evidence: the description ends "Use as a silent pre-presentation step inside the spec-driven-dev pipeline." while "## When This Skill Activates" says to run it before presenting any plan document, and initiative-planner's "## Before presenting" step 1 requires it; plans were presented as final without it in 5 sessions. The "at most two runs per document" stopping rule already exists.
- **Impact**: Proposed change: replace the description's last sentence with "Run it before presenting any plan document (a spec, an initiative charter or roadmap, an implementation or improvement plan), then once on the revised document." Add no new mode and no new stopping rule. Measure: sessions where the operator asks whether plan-critic ran after a plan was presented as final; target 0.
- **Category**: interaction
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md
- **Scope**: durable

### [2026-11-28] plan-critic's Rollback question and graceful-degradation flag prescribe automatic triggers and fallbacks that an operator rejects as overengineering
- **Context**: consumer-retro-consolidation: K-04 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit and project, real with corrected counts, captured before only in operator memory, priority medium, 2 sessions (4 occurrences).
- **Finding**: plan-critic's Rollback question and graceful-degradation flag must accept an on/off setting or a revert, and an all-or-nothing step that logs a WARNING; otherwise the critic itself prescribes triggers and fallbacks that the operator rejects as overengineering. Evidence: Step 3 question 3 asks for the rollback plan, and Dimension 3's automatic flag says any external I/O with no failure handling is an incomplete plan; in one design the critic asked to "Add a trigger column" while its own overengineering check passed, and the consumer's operator removed the switch-off levels; in another session per-part fallbacks and extra checking AI calls were offered as recommended options and rejected twice.
- **Impact**: Proposed change: under question 3 and the Dimension 3 flag, say that an on/off setting or a revert is a sufficient rollback and an all-or-nothing AI step that logs a WARNING is sufficient failure handling; asking for automatic triggers, thresholds, per-part fallbacks or extra checking or corrective AI calls is itself an Overengineering finding unless a requirement cites a measured failure rate. Measure: operator corrections rejecting a fallback, trigger or extra checking call, and critic findings asking for one; target 0.
- **Category**: interaction
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/references/review-dimensions.md
- **Scope**: durable

### [2026-11-28] No plan-critic row traces a requirement or work slice back to the request that asked for it, so invented scope passes the gate
- **Context**: consumer-retro-consolidation: K-05 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, not captured before, priority low, 3 sessions (7 occurrences).
- **Finding**: Trace every requirement and work slice back to the request that asked for it; traceability from requirements to tasks and tests does not catch scope the agent invented. Evidence: `dor-tables.md` traces requirements to tasks and test results to requirement ids, but no row asks whether a requirement traces to an operator message or a product document line; a product note became a backend open decision and a work slice until the consumer's operator asked where it came from, after three rounds of clarifying questions; in the same session a fixer made 42 edits outside its edit list.
- **Impact**: Proposed change: add a Major requirements row to `dor-tables.md`: "Does every requirement and work slice name where it was asked for (an operator message or a product document line)? An unsourced item is a proposal to confirm with the user, not scope." Measure: operator corrections asking where a requirement came from, and critic reports with an unsourced-requirement finding.
- **Category**: interaction
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/references/dor-tables.md
- **Scope**: durable

### [2026-11-28] spec-driven-dev's ambiguity scan has no trigger for a sample or case set wider than the one the request names, so plans widen a named acceptance set without asking
- **Context**: consumer-retro-consolidation: K-06 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, not captured before, priority medium, 4 sessions.
- **Finding**: A sample, population or case set named in the request is an acceptance target; widening it is an ambiguity to ask about before planning, not a quality improvement. Evidence: in 4 sessions the consumer's operator cut a plan back to a target they had named: a plan added 5 cases to an acceptance set of 11 that the product team supplied, an upstream spec sized an audit at about 1000 review calls, and a kickoff framed the work on old items when only new ones mattered; Step 1.6's generic trigger "A scope or ownership assumption is being made" caught none of them. The size class with its override line already exists.
- **Impact**: Proposed change: add one row to the Step 1.6 trigger table: the plan's sample, population or case set is wider than the one the request names (example: the request names 11 cases and the plan adds 5 more). No new size dimension. Measure: plans that widen a named sample without a question; target 0.
- **Category**: interaction
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md
- **Scope**: durable

### [2026-11-28] The worker preamble's hourly checkpoint cadence and its "writes none" clause after a refused report-named Write left stopped sub-agents with nothing on disk
- **Context**: consumer-retro-consolidation: K-10 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit and project, real with corrected counts, recurred after a fix, priority high, 32 sessions.
- **Finding**: A sub-agent's checkpoint must be a notes file with a non-report name, created within its first three tool calls and appended after every finished item or 15 calls; the harness refuses report-named sub-agent writes, and the kit's "writes none" clause plus an hourly cadence left stopped workers with nothing on disk. Evidence: the harness refused sub-agent Writes to report-like names (report.md, REPORT.md, findings.md, report_part_5.md: 17 refusals in 15 worker digests in 6 sessions) while 398 other `.md` Writes under 247 names were accepted, and section 3 then says "A worker that may not write files writes none"; 63 workers in 26 sessions were cut by a usage limit, 16 had written no file (14 never resumed), and the 7 cut workers whose brief carried an append rule lost 0 to 6 tool calls. All 66 workers with a visible append rule and 40 or more calls wrote 8 or more times, so reach, not adherence, was the gap.
- **Impact**: Proposed change: in section 3 and in the brief-template, a refused report-named file ends the report file only: the report becomes the final message, and the checkpoint is a differently named notes file that is still written; "at the latest every hour" becomes "after each finished item and at least every 15 tool calls for a sub-agent, every hour for a session"; the brief-template's "Report file" bullet and `<cadence>` default get the same wording. Measure: refused writes to designated checkpoint files (target 0), and tool calls after the last checkpoint append for runs that end without a hand-back (target a median of at most 15, none above 30).
- **Category**: interaction
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-11-28] "A brief that names neither asks for no checkpoint" let workers start with no checkpoint file, so a Claude Code process exit forced redoing them from zero
- **Context**: consumer-retro-consolidation: K-11 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit (the exits are platform behaviour, the mitigation is kit text), real with corrected counts, captured before but not fixed, priority medium, 9 sessions.
- **Finding**: A Claude Code process exit kills every background agent, Workflow run and shell; only workers that created their report file in their first three calls and updated it per step survived, so the kit's default must ask for that checkpoint even when the brief names none. Evidence: process exits (a Windows restart, an editor closed by accident, hangs then crashes) hit 9 sessions; workers that had written their return note in their first three calls resumed, while a PDF-building agent, a review's skeptic stage, a dating run and four Workflow runs were redone or lost; section 3's "Checkpoints." list says "A brief that names neither asks for no checkpoint."
- **Impact**: Proposed change: replace the hourly cadence and that sentence with "Create your report file within your first three tool calls and update it after every finished step; it is your checkpoint unless the brief names another file. If the file already exists when you start, continue from it instead of starting over."; drop the `<cadence>` placeholder from the brief-template's Checkpoint line. K-10's non-report-name rule bears on which file this is. Measure: background agents cut by a process exit that were redone from zero; target 0 among agents allowed to write.
- **Category**: interaction
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-11-28] An incremental report that must end sorted or quote a file still being edited gets patched dozens of times by its own worker
- **Context**: consumer-retro-consolidation: K-12 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, not captured before, priority low, 3 sessions (45 occurrences, 36 by one worker).
- **Finding**: An incremental report is append-only in discovery order; sorted, quoted or derived views are built once after the last edit, or the worker spends dozens of Edits patching its own file. Evidence: one worker made 36 Edit calls on its own report (one failed on a not-found string), and a fix lane re-edited 8 record hunks so their quotes matched the final file; section 3's "write your report file EARLY and INCREMENTALLY" says nothing about how an incremental file meets a sorted or derived final form. The 2026-11-09 entry on stale Next sections is the session-checkpoint side of the same structure: derived sections are rebuilt from the appended facts, never maintained in place.
- **Impact**: Proposed change: add one sentence to section 3: checkpoint append-only, in discovery order; build anything ordered or derived (a severity-sorted Findings section, a quote of a file still being edited, a return object) once, after the last edit, with one Write or a script, never by inserting into the middle of the file. Measure: workers with more than 10 Edits on their own report after its first Write.
- **Category**: interaction
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-11-28] The resume-in-place rule lives only in agent-delegate, which coordinators rarely load, and covers no stop the parent makes itself, so stopped workers were relaunched fresh
- **Context**: consumer-retro-consolidation: K-14 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, captured before but not fixed, priority medium, 17 sessions (7 of the 11 verified ones predate the kit's resume text).
- **Finding**: A rule coordinators need must sit in the skill coordinators load: resume-in-place lived only in agent-delegate (loaded in 1 of 17 sessions), so stopped workers were relaunched fresh and redid or overwrote their predecessors' work. Evidence: agent-delegate's "Resuming a worker" covers a usage limit, the context window and a platform refusal; orchestrate, which coordinators load, says only that every resume message must state who else is on the item, and no text covers a stop the parent makes itself (for memory or pace); six killed workers got one generic prompt to continue from ledgers four of them had never written, so those four started over; later a second attempt overwrote an earlier attempt's header and a successor rewrote its predecessor's return note. The 2026-11-08 wave-boundary entry found the same reach gap from the other side.
- **Impact**: Proposed change: in orchestrate section 1b, after "every resume message must state who else is on the item", add that a native sub-agent stopped by a usage limit or by the coordinator is resumed in place with SendMessage after its files are re-read by command, and a fresh copy is launched only when that resume is refused, with its own output path and the predecessor's files named as claims to re-check. Measure: fresh relaunches without a refused resume, and successors whose first write lands on a predecessor's file; target 0.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/SKILL.md
- **Scope**: durable

### [2026-11-28] orchestrate's pre-dispatch check covers only zero-hit DoD greps, so briefs went out whose own limits blocked or contradicted their work items
- **Context**: consumer-retro-consolidation: K-15 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit and project, real with corrected counts, not captured before, priority high, 11 sessions.
- **Finding**: Before dispatch, walk every work item against every limit the brief sets (commands, write set including tests and version bumps, network, caps, final-message format); checking only the DoD greps let briefs in 11 sessions contradict their own work. Evidence: a read-only shell allowlist left out commands the brief's own evidence rule needed (40 of the worker's 79 shell calls broke it); write sets lacked the tests or the version bump the work needed; a no-network rule met a check whose fixture uses the network; a 10-line summary cap met a JSON final message; workers mostly stopped, asked or returned UNKNOWN, a round trip each. The brief contract's item 3 checks only zero-hit DoD greps against the brief's own literals.
- **Impact**: Proposed change: widen item 3 into one sentence: before dispatch, walk every work item and every DoD item against every limit the brief sets (allowed commands and tools, the write set with the tests, manifests and version bump the work needs, network, call or token caps, the final-message format, any document the brief tells the worker to obey) and resolve each conflict or name the exception in the brief. Measure: workers that stop, ask or return UNKNOWN because two clauses of their brief conflict; target at most 4 sessions per window and no allowlist case.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/SKILL.md
- **Scope**: durable

### [2026-11-28] The question dialog holds a coordinator's turn while its own helpers run, so stop rules and completion notices cannot reach it
- **Context**: consumer-retro-consolidation: K-17 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, captured before but not fixed, priority low, 4 sessions.
- **Finding**: A coordinator that supervises running helpers asks in a plain message, not the question dialog: the dialog holds the turn, so stop rules and completion notices cannot reach it. Evidence: in one session two workflow agents were running when the dialog came back rejected, and about 45 minutes of agent work was redone (whether the dialog or the process end lost it is unknown); in another the dialog held the turn while memory reached 95.6%, so the memory stop rule could not fire; two more sessions ended on an open question with no hand-off. `operator-questions.md` says to start every independent job first and ask last, with no caveat that the held turn also suspends supervision.
- **Impact**: Proposed change: after the "ask last" bullet add: while a helper you supervise is running (it carries a stop rule, a limit or a checkpoint you must read), ask in a plain message, not the question dialog; the dialog holds your turn, so no stop rule and no completion notice reaches you until it is answered; save your checkpoint before you ask. Measure: dialog calls made while the coordinator's own background agents run, and sessions ending on an unanswered question with no hand-off; target 0.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/operator-questions.md
- **Scope**: durable

### [2026-11-28] stacked-pr-planner makes the fork-base ask mandatory even when the operator has a standing fork rule, so a settled rule is re-asked
- **Context**: consumer-retro-consolidation: K-18 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, real with corrected counts, not captured before, priority medium, 8 sessions (a lane count; 5 after the 2026-11-05 build).
- **Finding**: When the operator has a standing fork rule, stacked-pr-planner applies it and records its side effect, asking only when `git cherry` shows the chain below already landed; the unconditional ask re-asked a settled rule in 3 of 4 answered cases. Evidence: `layer-mechanics.md` says to put the fork base to the operator as a decision when HEAD sits on another initiative's unmerged chain, and that a standing "fork from the current branch" rule stays the operator's to waive; the one answer that changed the rule came when the current branch was four merged pull requests behind trunk. The text came from the same consumer's own earlier change request.
- **Impact**: Proposed change: when a standing fork rule exists, apply it and write its measured side effect (`git diff --name-status origin/<trunk> HEAD`) and merge-path consequence into the topology instead of asking; ask only when `git cherry origin/<trunk> HEAD` shows HEAD's own commits already on trunk under new commits. Measure: fork-base questions that end in the standing rule; target 0.
- **Category**: interaction
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/stacked-pr-planner/references/layer-mechanics.md
- **Scope**: durable

### [2026-11-28] Stopping running agents to raise the pool restarted them, relaunched readers redid finished items, and pattern-level checkpoints lost every clusterer's first 11 minutes at a limit cut
- **Context**: consumer-retro-consolidation: K-26 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner kit, measured in the retrospective's own run, priority medium.
- **Finding**: A retrospective fan-out checkpoints per item and resumes by skipping finished items; stopping running agents to re-pace cost about an hour of agent time, and pattern-level checkpoints lost 11 minutes per clusterer at a limit cut. Evidence: the first read run was stopped at 10 finished units to raise the pool from 6 to 12, and the 6 in-flight agents restarted; a relaunched reader does not skip the sessions already in its checkpoint file; clusterers checkpointed only settled patterns, so a limit cut left 8 empty files; a Workflow resume replays only an unchanged prompt prefix. What worked: a script built 41 finisher units from the checkpoint files (only the 216 missing items) and all 41 returned, and coverage was reconciled (dispatched = returned + dropped) before every wave.
- **Impact**: Proposed change: in the retrospective's fan-out, checkpoint one line per item; make a relaunched reader skip items already in its checkpoint; never stop running agents to change pace (add runs with claim tokens instead); finish a cut wave with units built from the checkpoint files; reconcile dispatched against returned plus dropped before each wave. Measure: agent time redone after a stop or cut, and items read twice after a relaunch.
- **Category**: interaction
- **Home**: skill:session-retrospective
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/session-retrospective/SKILL.md
- **Scope**: durable

### [2026-11-28] A drain cadence stated only in the consolidator's body does not run: with the nudge hook off by default, a consumer's buffer grew from 5 to 144 entries in 24 days with zero consolidator loads
- **Context**: consumer-retro-consolidation: K-30 of a consumer project's kit report (retrospective 2026-10-28 to 2026-11-27, 173 sessions); owner operator (the bottleneck was an operator decision, not missing machinery), real with corrected counts, captured before but not fixed, priority medium, a lane count of 9 sessions.
- **Finding**: A drain cadence stated only in the skill body does not run: with the nudge hook off by default, this consumer's buffer grew from 5 to 144 entries in 24 days with zero consolidator loads; whether one session can drain 144 entries is the evidence that decides a batched mode. Evidence: learning-consolidator was loaded 0 times in the window, and its cadence rules ("weekly is the FLOOR") act only when it is loaded; the SessionStart nudge hook that the consumer asked for is installed but off until the project creates `.ai/drain-nudge-hook.json`; agents told the consumer's operator twice that the drain was due and it was deferred; 136 of the 144 entries were uncommitted in a shared working tree.
- **Impact**: Proposed change: none in the kit now. The consumer drains its buffer with the skill in one session, and a batched-drain mode is filed only if one session cannot finish 144 entries, with that run as its evidence. Measure: consolidator loads, days between drains, and whether one session completes the drain.
- **Category**: interaction
- **Home**: roadmap
- **Enforce-via**: prose
- **Verify-at**: plugins/core/hooks/nudge_learnings_drain.py
- **Scope**: durable

