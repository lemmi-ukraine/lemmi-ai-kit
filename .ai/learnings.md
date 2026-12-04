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

### [2026-11-30] A leak denylist built from a source's identifiers does not cover the consumer project's own name
- **Context**: qa-skills-extension: S0 planning; scanning the plan for leaked names with a denylist built from a source's identifiers.
- **Finding**: The plan named that project 13 times and scanned clean. A commit-only pattern block, fired at a planted line in five spellings, closed it.
- **Impact**: Add such a block for the consumer project's own name, and fire it at a planted line before trusting its verdict. For an English-only payload, one pattern for any character outside the payload's own script catches every term of a source written in another script at once.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-04] Local main sat 126 commits behind origin/main, so an analysis read a merged branch as unmerged
- **Context**: retro-finalization: planning the consolidation drain and the retro-fixes merge in the shared checkout, whose buffer edit stays uncommitted by the operator's choice.
- **Finding**: PR #27 merged on GitHub at 16:30 on 2026-12-03 (`origin/main` `ee0066e`, fetched by a session at 16:45), while this checkout's local `main` stayed at `1b06286`, 126 commits behind: a pull would change the buffer under its uncommitted edit, which git refuses. Analysts measuring against local `main` called `feature/consumer-change-requests` unmerged; one noticed, and a fetch confirmed it. The retro-fixes branch then needed `origin/main` merged in (the 11 predicted conflicts) before its pull request could merge cleanly.
- **Impact**: Before planning against the trunk in this checkout, run `git fetch` and measure against `origin/main`, never local `main`, and name the base commit in the plan.
- **Category**: pitfall
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-04] A net-diff leak scan passed a session id that six commits of the push range held in their trees
- **Context**: second-retrospective-drain: the push of the drain branch, whose restore-point commit took 47 entries from the shared checkout's uncommitted buffer before any leak scan had run.
- **Finding**: Scans of the net diff from the base and of each staged group found nothing, because the drain removed the entry later. A scan of each commit's own added lines found a session id and a scratchpad folder number in one entry's evidence, held in the trees of the restore point and the five commits after it. The unpushed chain was rebuilt with both as placeholders (every other byte, message and date kept), and two messages that cited the old restore-point id were rebuilt as well.
- **Impact**: Before a push, scan every commit in `<remote>..<tip>`: each commit's added lines, each merge's own resolution lines, every message, never only the net diff; then grep each commit's tree for a string found. A commit made before the scanner existed was never scanned at all. AGENTS.md's clause on scanning `git diff <base>` covers a commit, not a push.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-04] Every branch that adds a dated sentence to the same skill's upstream-sync note conflicts on one line
- **Context**: second-retrospective-drain: stacking the retrospective-fixes and drain branches on the ontology stack, three merges in one afternoon.
- **Finding**: `docs/upstream-sync.toml` keeps each skill's local-override history in one `note` string, so two branches that each append a sentence to the same skill's note conflict on that whole line: 5 such conflicts in 3 merges (post-task-review twice, plan-critic, spec-driven-dev, session-retrospective). A line union would leave two `note` keys in one table, which is invalid TOML. They were merged by sentence: each "Local override, <date>: ... Re-apply on the next sync." kept once, in date order, with the side that amended a sentence keeping its version, and the file parsed before each commit.
- **Impact**: Merge such a conflict by sentence and parse the file before committing. One entry per override (an array of notes) would let git merge them line by line.
- **Category**: pitfall
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: docs/upstream-sync.toml
- **Scope**: durable

## External Service Quirks

### [2026-12-02] A `claude plugin eval` suite draws on the account's 5-hour limit: 30 of 42 runs ended ungraded, and the exit code could not tell
- **Context**: codebase-map-adoption-rollout item 5 (`flow-mapping-eval-run`): six cases plus a planted one, 3 runs per arm, both arms, `-j 4`, agent and judge `claude-sonnet-5-5`, started after a day of Sonnet sub-agents on the same account.
- **Finding**: Each run is a `claude -p` child on the person's own credential. After 12 graded runs (4.29 USD list price, 385 s) the other 30 ended "You've hit your 5-hour limit" and scored 0 without grading. The suite exits 1 whenever any case scores below the default threshold of 1.0, which the plant does by design, so the exit code says nothing about this; only each run's `error` field does. Each failed run also left an unsealed sandbox folder (`claude-eval-*` under Temp) that the runner, on Windows, asks to be deleted. The one-case trial before it (0.27 USD, 103 s) passed and showed nothing about the window's remaining room.
- **Impact**: Before a suite run, check the model's 5-hour window (not after a day of sub-agents on that model), read results from `cases[].arms.*[].error` and the per-case table rather than the exit code, and delete the `claude-eval-*` folders the run's log names.
- **Category**: external-api
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-02] `claude plugin eval` scores a run 0 when its judge call fails, while the run's `error` field stays null
- **Context**: codebase-map-adoption-rollout: S3; reading flow-mapping's first eval run (`flow-mapping-eval-run`).
- **Finding**: In the run the 5-hour limit cut, two of eval 2's three runs without the plugin ended with `grader threw: judge call failed: You've hit your 5-hour limit`, no `judgeVotes` and `error: null`, and the runner scored them 0. The hand-off read the case as the skill's only gain (with 1.00, without 0.33, delta +0.67) and so did the first table script, because both looked only at `error`. Run again with every run judged, eval 2 scored 1.00 in both arms. The maintainer section that landed in `063a838` repeats the incomplete rule; its fix rides in landing 3 (`flow-mapping-eval-run#CH-06`).
- **Impact**: A run has a verdict only when its `llm` grader holds `judgeVotes`; find runs without one from that field as well as from `error`, and run such a case again before reading its score.
- **Category**: external-api
- **Home**: readme
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-02] `claude plugin eval --case` matched no case for a `[...]` class, and its JSON keeps no judge reasoning
- **Context**: codebase-map-adoption-rollout: S3; re-running cases 3 to 6 and the plant with runner 2.1.334.
- **Finding**: `--case 'flow-mapping-[3456p]*'` printed "No eval cases found" and exited 1 without starting a run (no cost); each case then ran by exact name. The JSON's `llm` grader `explanation` is only `judge votes: FAIL FAIL FAIL`, with the votes and the judged answer (`evidence`), as the docs page says; and a case's `runsPerCase` keeps the case file's default under `--runs 1`, so a one-run trial reads 3 there.
- **Impact**: Name eval cases whole; read a FAIL's reason from the judged answer, never from the runner; count a case's runs from its arms, not `runsPerCase`.
- **Category**: external-api
- **Home**: readme
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

## Performance Insights

### [2026-12-04] A budgeted analyst brief finished 72 consolidation entries in one usage window; an unbudgeted wave lost two analysts to probe scripts
- **Context**: retro-finalization: the overnight learning-consolidator analysis of 121 buffer entries, Sonnet analysts in Workflow waves writing one checkpoint file per finished entry.
- **Finding**: Briefs that allowed "a read-only probe where cheap" cost about 34K tokens an entry (the pilot, 307,639 for 9) to about 60K (2,419,739 for about 40 entries over 8 analysts), and two of those 8 analysts wrote only probe scripts and returned no row before the 5-hour limit stopped the wave. A second brief capped tool calls at about 6 an entry, allowed a probe only where a verdict turns on tool behaviour, gave each analyst 6 entries and a precomputed per-branch index of added lines (one Grep instead of a git grep per branch and term): 14 agents finished 72 entries and 64 hypothesis rows for 2,866,860 tokens with no stop. The per-entry checkpoints of the stopped analysts gave 42 finished rows back.
- **Impact**: For a judgement pass over many items, budget tool calls per item in the brief, forbid exploratory scripts, precompute shared lookups once, checkpoint per item, and size the next wave from the measured cost per returned item.
- **Category**: performance
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

## Pattern Discoveries

### [2026-11-30] A change to approved, hash-pinned documents that another session is editing lands as an anchored edit script, not a patch
- **Context**: code-index-decoy-tests (task indexer-adoption-rollout): deviation D-1 to the multi-service-specs documents, whose test plan pins its sibling documents by sha256 and pastes its own checkers' output, while the build session added its own deviations to them (20:41) after the change was drafted.
- **Finding**: `apply_d1.py` held 35 anchored edits (each must occur exactly once), 16 counts moved by delta, the three pins recomputed by pattern, the plan's pasted outputs regenerated, and the spec's own checkers as its exit verdict, all or nothing through a temporary copy. It applied cleanly over the other session's later edits, where a diff would have failed on the pins. Its selftest fired four refusals (a moved anchor, a doubled anchor, a second run, an id already taken). A refute-first reviewer still found a count table in `test-cases.md` that none of the spec's checkers reads.
- **Impact**: Deliver a change to documents someone else owns and edits as such a script with a selftest, for the owner to apply between builds, and have one reviewer re-derive every restated count with the document's own commands, since a clean checker run says nothing about a table it does not read.
- **Category**: pattern
- **Home**: skill:spec-driven-dev
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md
- **Scope**: durable

### [2026-12-02] A "recommend it alongside" verdict for a host plugin cannot be checked by a read-only analysis
- **Context**: codebase-map-approach-adoption: R-5 (recommend floorplan in the adoption guide), chosen by the operator against the report's "reject for now".
- **Finding**: The recommendation's cheap check is to follow the coexistence recipe once with the plugin installed and run, which the analysis's own constraints forbade; the recipe was checked against documentation and code only, and the check passed to a later session as an operator decision about installing a third-party plugin into the host.
- **Impact**: An analysis of a plugin that may end in "recommend" names, in its decision, who installs the plugin for the check, where (a throwaway project outside the shared checkout, at the narrowest scope) and when.
- **Category**: pattern
- **Home**: memory
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-04] The landing audit flagged 79 of the 126 entries it scanned, and a script settled 78 of the flags from the run's own records
- **Context**: second-retrospective-drain: the landing audit (`drain_audit.py`, based on the restore-point commit, 16 scan globs) after a drain whose promotions editing agents wrote in batches, each returning the paragraphs it wrote.
- **Finding**: The audit scanned 126 entries, 118 of them drained, and printed 34 `[LOSS?]` rows and 45 rows with no probe token. A scratch script settled 78 of the 79 flags from data the run already held: 51 landed, because at least three seven-word windows of the paragraph written for the row (48 returned by editors, 3 written by the coordinating session) are at HEAD in that paragraph's file; 21 archived by their approved decision; 5 still in the post-drain buffer; 1 carried by its task file. One row was read by hand. No row left the buffer without its approved home or archive decision; the script does not check an archive decision itself.
- **Impact**: When editors return the paragraphs they wrote, settle the audit's flags by script from those paragraphs, the decisions, the post-drain buffer and the task folder, and read by hand only the rows the script cannot place.
- **Category**: pattern
- **Home**: skill:learning-consolidator
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/learning-consolidator/references/consolidation-actions.md
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-12-04] Usage-limit refusals were the largest error class of a two-session task: 42 sub-agent calls and 5 main-thread calls
- **Context**: second-retrospective-drain: the task digest over its two sessions (the retrospective session and the drain session), 124 sub-agents walked, all but one in Workflow runs.
- **Finding**: The digest counted 42 sub-agent calls refused by the usage limit (33 in the retrospective session, 9 in the drain session) and 5 such main-thread calls; 53 of the 124 sub-agents had errors, and the next sub-agent class, runtime-exit, counted 17. AGENTS.md's rule to read the usage window before a wave was in force in both sessions; the digest cannot show whether either session read it.
- **Impact**: Whatever a session reads before a wave, a refused agent returns what an agent that found nothing returns. The seam is in the wave script: send each item whose agent returned null again on a second model whose bucket a one-word probe shows open, and log each refusal with its model.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable
