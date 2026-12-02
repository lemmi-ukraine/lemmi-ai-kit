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

## Architecture Decisions

### [2026-11-30] A register a project fills in must be a seed file, because `kit-setup --force` overwrites managed files
- **Context**: qa-skills-extension: S0 planning; deciding what kind of file a project-owned register is when the kit seeds it under `.ai/`.
- **Finding**: `scaffold.py` treats everything under `.ai/` that is not a stateful log or the hand-off template as managed, and `kit-setup --force` overwrites managed files, so a register filled by a project and seeded as a template would be lost on the next forced refresh. The seed kinds are managed, adaptable and seed.
- **Impact**: Make a project-owned register a seed file, never a managed one.
- **Category**: architecture
- **Home**: comment:plugins/core/src/lemmi_ai_kit/scaffold.py:_SEED_REGISTER_FILES
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/scaffold.py
- **Scope**: durable

## Common Pitfalls

### [2026-11-28] New skill, doc and ledger text can fail shipped-content tests that only the full suite runs
- **Context**: consumer-retro-consolidation: landing 101 planned text edits, a changelog entry and a contributor note, each checked by script for its anchor, the SKILL.md line cap and leaked names, with the full suite run once on the integrated tree.
- **Finding**: Four new texts failed tests no per-edit check ran: a template that numbered its example findings `K-01` (the content-safety scan reads that shape as an internal request id), a test-planner fallback and a changelog Files line that named the package without its `plugins/core/` prefix (`tests/test_repo_path_references.py`), and a contributor sentence that named a host manifest as if it sat at the repository root (`tests/test_doc_references.py`). Each was found by a full-suite run, the last two only by the cold read's run after the ledger commit. On 2026-11-29 a fifth: a README note that put the CLI subcommand `audit-skills` alone in a code span failed `tests/test_doc_references.py`, which reads a bare hyphenated code span in README.md as a skill name; only a builder's full-suite run caught it.
- **Impact**: After writing skill, reference, doc or ledger text, run `tests/test_content_safety.py`, `tests/test_repo_path_references.py` and `tests/test_doc_references.py` before its commit (seconds, not the six-minute suite), so the full run confirms rather than discovers.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_repo_path_references.py
- **Scope**: durable

### [2026-11-29] A git-diff scan of added lines does not see a new untracked file
- **Context**: consumer-retro-consolidation follow-up: the privacy scan of added lines before committing four builder patches, two of which added new test files.
- **Finding**: The scan, built on `git diff --unified=0 <base>`, printed "919 lines scanned, 0 hits" while the two new test files (389 and 847 lines) were untracked and so outside `git diff` altogether; scanning them separately found 0 hits. The rule that this public repository's added lines are scanned before a commit says nothing about where those lines come from.
- **Impact**: Build an added-lines scan from `git diff <base>` plus every file `git ls-files --others --exclude-standard` lists (or run `git add -N` first), and print both surfaces beside the hits, so a new file cannot pass unread.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-11-30] Claims about other skills, a test's coverage and a zero count were written from a reading, and each review round caught some
- **Context**: consumer-retro-consolidation, the 2026-11-30 follow-up: `spec-driven-dev/references/spec-folder.md`, a spec-folder layout that names where other kit skills write their files and how initiative-cleanup's `kinds` gate treats them, and the ledger entries that describe it.
- **Finding**: Three review rounds each found claims the author had written from reading other skills' prose rather than their code. `execution-plan.md` was called orchestrate's, and it is initiative-planner's. An initiative's `topology.md`, `roadmap.md` and `execution-plan.md` were placed in a spec folder. The `kinds` gate was described wrongly twice: it classifies by extension wherever a file sits, and a bare `research/*` rule would hide a script from its instrument checks. One gate run never reads a spec inside an initiative. Two more claims were written without the run that would have refuted them. A ledger line said `tests/test_agents_template_size_bands.py` compares the two AGENTS.md sections; it compares only the size bullets, which a reviewer's mutation run showed. "The consumer project tracks no spec file" came from `git ls-files .specs` run inside `.specs/`; run from the root, `git ls-files` and `git ls-tree` both count 21.
- **Impact**: Before writing what another skill writes, reads or classifies, grep that skill for the file name and run its script on a planted layout, and cite the line. Run a git count from the repository root (or with `git -C <root>`) and print its scan surface. The underlying rules are already in AGENTS.md (Guards, Measuring, Documents). This is a recurrence, so a drain should strengthen them with this worked example rather than archive the entry.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-11-30] `new-pack` prints six registration steps, and the suite needs three more
- **Context**: qa-skills-extension: S0 planning; a fresh-reader experiment on a scratch export of `e712581` applied exactly the registration steps `new-pack` printed.
- **Finding**: It got 2 failures. The suite needs three more than the six printed steps: the pack's own `README.md` (`tests/test_pack_isolation.py:82-85`), its Core dependency in `.claude-plugin/plugin.json` with the pack added to the allowed set at `tests/test_plugin.py:111`, and the pinned kit-origin set in `tests/test_upstream_sync.py`.
- **Impact**: After applying the steps `new-pack` prints, also add those three before running the suite. Candidate fix: make `_registration_steps` print all of them.
- **Category**: pitfall
- **Home**: readme:docs/authoring-a-pack.md
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cli.py
- **Scope**: durable

### [2026-11-30] A leak denylist built from a source's identifiers does not cover the consumer project's own name
- **Context**: qa-skills-extension: S0 planning; scanning the plan for leaked names with a denylist built from a source's identifiers.
- **Finding**: The plan named that project 13 times and scanned clean. A commit-only pattern block, fired at a planted line in five spellings, closed it.
- **Impact**: Add such a block for the consumer project's own name, and fire it at a planted line before trusting its verdict. For an English-only payload, one pattern for any character outside the payload's own script catches every term of a source written in another script at once.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-11-30] On Windows `python -I` ignores the environment variable that sets Python's I/O encoding, so a scanner crash read like a "blocked" verdict
- **Context**: qa-skills-extension: S0 planning; a leak scanner printing a non-ASCII hit on the cp1252 console of Windows.
- **Finding**: `python -I` ignores the environment variable that sets Python's I/O encoding. A scanner printing a non-ASCII hit on the cp1252 console crashed, and the crash's exit 1 read exactly like the "blocked" verdict.
- **Impact**: Reconfigure stdout to UTF-8 inside the script; fire the control before trusting the exit code.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Scope**: durable

### [2026-11-30] A targeted test selection misses the whole-surface scanners
- **Context**: qa-skills-extension: S1 (test-planner's ticket entry, the registers and the templates); choosing the test files to run by the paths the edits touched, before the first full gate run on `da0f59a`.
- **Finding**: Picking the test files that name the touched paths left out `tests/test_markdown_structure.py`, which reads every Markdown file by surface, not by name; the first full gate run on `da0f59a` caught a table row it read inside an HTML comment (a `-->` directly under a table row is a one-cell row).
- **Impact**: Run that file with any Markdown change, and keep the rule's first full run on the integrated tree.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: tests/test_markdown_structure.py
- **Scope**: durable

### [2026-11-30] Only an A/B real run can credit a finding to a skill change
- **Context**: qa-skills-extension: S1; the real run of the changed spec-driven-dev skill on a frozen consumer spec, with the old skill run blind on the same input.
- **Finding**: The new spec-driven run found a contradiction in the spec and marked the case `[UNGROUNDED]`; the old skill, run blind on the same frozen input, found the same one.
- **Impact**: Run old and new on one frozen input before claiming a gain, and say "no regression, no gain" when that is what it shows.
- **Category**: pitfall
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md
- **Scope**: durable

### [2026-11-30] A rule about wording is broken first by the examples in its own file
- **Context**: qa-skills-extension: S2; adding an ambiguity rule to the requirements guide.
- **Finding**: The ambiguity rule banned "immediately", passive actions and qualities without a measure while four of the guide's Gherkin patterns used "closes immediately after", "a user-friendly error message", "degrades gracefully" and "is stored and surfaced".
- **Impact**: When a change adds a wording rule, search the same file's examples for the words it bans.
- **Category**: pitfall
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/requirements-guide.md
- **Scope**: durable

### [2026-11-30] A run that judges its own findings gives a model's opinion, not a signal rate
- **Context**: qa-skills-extension: S2; the plan-critic real run on a consumer spec, whose new-criterion findings the run itself labelled signal or noise.
- **Finding**: The plan-critic run labelled its new-criterion findings signal or noise itself (4 of 8); the hypothesis keeps that as a baseline only and counts owner-judged or checked findings.
- **Impact**: Measure a new criterion's signal rate on findings an owner judged or a check confirmed, and keep a run's own labels as a baseline only.
- **Category**: pitfall
- **Home**: skill:ai-improvement-tracker
- **Enforce-via**: prose
- **Verify-at**: .ai/improvement-hypotheses.md
- **Scope**: durable

### [2026-12-01] Times written from a sense of elapsed time were wrong within the hour
- **Context**: qa-skills-extension: S3; stamping the times of events in the session's records.
- **Finding**: Within one hour, "12:5x" and "13:0x" were written for events at 12:37 and 12:42; the records were corrected from the files' modification times.
- **Impact**: Stamp a time from `date` or a file's mtime, never from a sense of elapsed time. The recompute rule covers times as well as counts.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-01] A blind deriver told "one condition per observable outcome, no merging" floods the matrix
- **Context**: qa-skills-extension: S4 (the test-case-review build); the first real run of test-case-review, in which a blind reader derived test conditions from the requirements.
- **Finding**: test-case-review's first real run got 375 conditions for 31 narrowed requirement entries (106 under one use case), a 1,422-line report and 22 grouped coverage findings.
- **Impact**: Do not tell a blind deriver "one condition per observable outcome, no merging". The condition unit is now one per distinct behaviour with literal details inside it, checked past about eight per entry; exactness of a value stays the per-case pass's job.
- **Category**: pitfall
- **Home**: skill:test-case-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/test-case-review/SKILL.md
- **Scope**: durable

### [2026-12-01] A workflow script re-invoked by path runs its own hard-coded text
- **Context**: qa-skills-extension: S4; starting the next fix round by re-invoking the previous round's workflow script by path.
- **Finding**: Passing `args` it never reads would have re-run round 1's contract as round 2; it was stopped within a minute and the build diffed clean.
- **Impact**: Write a new script, or make the script read `args`.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-01] A helper's "false positive" can be the kit's own test failing
- **Context**: qa-skills-extension: S4; the link-check helper's hit on an inline-code placeholder link in the test-case-review build.
- **Finding**: `check_links.py`'s hit on an inline-code placeholder link was dismissed as the helper's fault; the structural review ran `tests/test_pack_isolation.py`'s own function on a copy and showed it would fail once installed (its regex strips fences, not code spans).
- **Impact**: Run the kit's test before calling a hit noise.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: tests/test_pack_isolation.py
- **Scope**: durable

### [2026-12-02] A default local clone of this checkout can lack a pack index, so make scratch clones with `git clone --no-local` and fsck them
- **Context**: qa-skills-extension: S6; making a scratch clone of this checkout to commit a patch in.
- **Finding**: A default local clone of this checkout (hard-linked objects) failed at its first commit with "pack-b39a... index unavailable": its pack folder held a hard link to the main pack but not that pack's `.idx` or `.rev`, and its hard-linked multi-pack-index named a cruft pack it lacked. The repository was healthy; `git index-pack --rev-index` in place did not cure the clone; a `--no-local` clone passed `git fsck --connectivity-only` and worked. Cost: about seven minutes.
- **Impact**: Make every scratch clone with `git clone --no-local`, and fsck it before use.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] `grep -c $'\r'` in Git Bash reports carriage returns in files that have none
- **Context**: qa-skills-extension: S6; counting carriage returns in three ledgers before a line-ending rewrite.
- **Finding**: `grep -c $'\r'` reported 714, 491 and 597 carriage returns in three ledgers where Python counted 0 in each, and the files were LF throughout (`git ls-files --eol`: w/lf). A number from one instrument nearly sent a correct file through a line-ending rewrite. Writing the draft of this entry through a `python -c` string then dropped the `\r` from it: shell-quoted text loses its escapes silently.
- **Impact**: Count bytes with Python, not `grep -c $'\r'` in Git Bash, and write such text with the file-writing tool.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] A worker's summary number was written into the notes without recounting it from the worker's own table
- **Context**: qa-skills-extension: S6; writing the session's notes from a builder's return.
- **Finding**: The S6 notes said qa-skills-extension#E5 landed "32 of 33"; the builder's table had 30 landed, 1 deferred and 2 rejected. It was corrected in place the next hour, before it reached a ledger.
- **Impact**: Recount a worker's summary number from its own table before writing it.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-02] A new cross-cutting pattern contradicted the shipped skills that already do the thing, and only a cold read found it
- **Context**: qa-skills-extension: S7 (the authoring patterns for Skill-authoring, built as a patch); reviewing the new pattern against the kit's skills.
- **Finding**: S7's authoring pattern "cap what is generated and merge" contradicted `requirements-review` and `test-case-review`, which never merge derived conditions, and its uv advice contradicted the kit's own printed-command rule; the structural and content reviews passed both, and only a cold read that set the pattern beside the kit's skills found them (qa-skills-extension#V1, #V2, both MAJOR).
- **Impact**: Check a new cross-cutting pattern against every shipped skill that already does the thing. A pattern that contradicts the kit's own skills teaches the opposite of what they do.
- **Category**: pitfall
- **Home**: skill:skill-creator
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md
- **Scope**: durable

### [2026-12-02] A ruling that makes a checker refuse more needs a control built from the skill's own inputs
- **Context**: qa-skills-extension: S5 (the release-readiness build); round 4 of its fix rounds, whose query clause tightened what the checker accepts.
- **Finding**: Round 4's query clause refused every `query:` source whose Use was not a pull, and so refused the history query the skill's own intake step asks for; 295 tests stayed green because none built that input.
- **Impact**: Before landing such a ruling, grep the skill's references for inputs of the refused shape and add one as a control that must still pass.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/release-readiness/SKILL.md
- **Scope**: durable

### [2026-12-02] Two records are one instrument when one was written from the other
- **Context**: qa-skills-extension: S8 (the close); cross-checking S5's per-id marks list against the reconciliation's marks.
- **Finding**: S5's per-id marks list was written from the reconciliation's own marks file, which came from S5's research brief, so the list and the brief agree by construction and their cross-check proves nothing.
- **Impact**: Ask how each record was made before counting it as independent; for S5 the independent check is the built skill's text.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-02] "Landed if any part landed" hides a deferral no session took
- **Context**: qa-skills-extension: S8 (the close); reconciling which of the initiative's ideas each session landed.
- **Finding**: S1 deferred qa-skills-extension#TD-13's "Covered by" column to S2 "as a candidate"; S2's brief never carried it, the reconciliation counted TD-13 landed, and only a spot check of the shipped text found the missing half (4 of 24 sampled landed ids were partly present).
- **Impact**: Hand a deferral to the next session's brief by id, and list ids landed with a part deferred together with the part's owner.
- **Category**: pitfall
- **Home**: skill:initiative-planner
- **Enforce-via**: prose
- **Scope**: durable

## External Service Quirks

### [2026-12-01] A session restart stops a workflow for good, but a single agent resumes by message
- **Context**: qa-skills-extension: S3; the review-round workflow of the requirements-review build, stopped by two Claude Code restarts.
- **Finding**: Two Claude Code restarts (10:31, after 11:05) stopped the review-round workflow: its journal held only "started" lines, and its two fixers' reports were lost although their file edits stayed. The two review agents launched with the Agent tool were resumed with SendMessage after the second restart and finished from their own transcripts.
- **Impact**: Run long, separable steps as single agents; read a stopped agent's transcript trail (`scratchpad/agent_progress.py`) to brief its successor.
- **Category**: external-api
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-01] The 5-hour usage limit is per model, and was hit three times in one evening
- **Context**: qa-skills-extension: S4; an evening of the test-case-review build with parallel lanes running.
- **Finding**: opus stopped at 16:50, 18:05 and 22:05, sonnet at 20:11; parallel lanes only reached the cap sooner until the operator reset the limits.
- **Impact**: Keep every return in a file at once, resume a stopped agent by message and a workflow by run id, and while agents wait the main session can still do text fixes (S4 did a whole fix round's text that way).
- **Category**: external-api
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

## Performance Insights

### [2026-12-01] A real run's turns grow with its context, so it can outspend every review
- **Context**: qa-skills-extension: S3; the cost of Phase 8, the real run of the requirements-review build, against the four reviews.
- **Finding**: The run agent's six turns cost 143K, 176K, 275K, 395K, 424K and 473K tokens (each re-reads everything before it): 2.07M with the probe, against 1.03M for all four reviews together.
- **Impact**: Size a creation session's real run at about 2M, and give the run agent each stop's answer in one message.
- **Category**: performance
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md
- **Scope**: durable

## Pattern Discoveries

### [2026-11-30] A role-played tester over a three-turn protocol finds what reviews miss
- **Context**: qa-skills-extension: S1; the two real runs of test-planner's ticket entry, with the session answering the intake and confirming the level through SendMessage.
- **Finding**: The two ticket-entry runs surfaced 12 usability findings that two reviews had not (ask after reading the ticket; a fix's type; budget grades; an exposure anchor; must-tier inflation against mandatory checks). It was cheap: about 230K tokens per run.
- **Impact**: Run a role-played tester over the skill's own three-turn protocol beside the reviews.
- **Category**: pattern
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-01] Put a research wave's synthesizer last and its slices in the journal, and a limit costs one call
- **Context**: qa-skills-extension: S3 (the requirements-review build); a research wave of three researchers and a synthesizer, stopped by the 5-hour limit and resumed after the reset.
- **Finding**: S3's three researchers returned at 03:58 and the synthesizer hit the 5-hour limit; after the 07:00 reset a `resumeFromRunId` replayed the three slices from cache and only the synthesizer ran (0.25M tokens, against 1.22M for the first run). S1's barrier-shaped wave lost 1.27M to the same limit with nothing kept (see the 2026-11-30 entry on the barrier-shaped research wave).
- **Impact**: Put the synthesizer last and the slices in the journal. Save the returned slices to files before resuming, so a second failure loses nothing either.
- **Category**: pattern
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-01] Run the real run beside the reviews, then regression-check its report on the final checker
- **Context**: qa-skills-extension: S3; Phase 8, the real run of the requirements-review build, run on a frozen copy while Phases 6 and 7 fixed the live build.
- **Finding**: Phase 8 ran on a frozen copy of the build while Phases 6 and 7 fixed the live one; its friction went into the second fix round. Putting the run's report through the final checker then reproduced the run's export on every key but the one intended change, a regression check on a real-world fixture that no planted test supplies.
- **Impact**: Run the real run on a frozen copy beside the reviews, then put its report through the final checker as a regression check.
- **Category**: pattern
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md
- **Scope**: durable

### [2026-12-01] Two fixers on disjoint files work when the main session fixes every cross-file choice first
- **Context**: qa-skills-extension: S3; a fix round of the requirements-review build, with a grammar-and-code fixer and a text fixer editing at once.
- **Finding**: A contract of 22 decided items (qa-skills-extension#D-a to #D-v) let the grammar-and-code fixer and the text fixer edit at once; both reached the same reading of the one open point (title-only counts as read), and the only cross-file line left over was flagged by both returns.
- **Impact**: Before fixers edit disjoint files at once, have the main session decide every cross-file choice and hand it over as one contract of decided items.
- **Category**: pattern
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-01] A long sub-agent reply is passed on by extracting it from the transcript, at no output cost
- **Context**: qa-skills-extension: S3; handing the probe's long reply to the run agent that was to read it.
- **Finding**: `scratchpad/extract_handback.py` copied the probe's 41,755-character reply from its transcript to the file the run agent read, exactly, at no output cost; retyping it would have cost about 10K tokens and invited errors.
- **Impact**: Pass a long sub-agent reply on by extracting it from the transcript instead of retyping it.
- **Category**: pattern
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-01] A verifier per major finding pays for itself
- **Context**: qa-skills-extension: S4; the content review of the test-case-review build, with one verifier per finding.
- **Finding**: Of nine content findings all were confirmed, and three verifiers replaced a proposed code change with a smaller text fix that held up (qa-skills-extension#CR-2, #CR-4, the leak check's heuristics dropped); one verifier's patch was applied as written (qa-skills-extension#RR-2).
- **Impact**: Give each major finding its own verifier before fixing it.
- **Category**: pattern
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] After the item verifiers, one fresh tester who plants inputs nobody listed found what they and a cold read passed
- **Context**: qa-skills-extension: S5 (the release-readiness build); three fix rounds that passed their item verifiers and a cold read.
- **Finding**: Three fix rounds of `release-readiness` passed their item verifiers and a cold read; an adversarial tester then made the checker print a wrong outcome in 11 of 37 planted reports, one of them a waiver that waived an unknown no scope names. Item verifiers check the fixes they are handed. Cost: two more fix rounds, about 2.5 hours and 2.2M agent tokens.
- **Impact**: After the item verifiers, add one fresh tester who plants inputs nobody listed.
- **Category**: pattern
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

## Convention Clarifications

### [2026-11-29] Name the channel a change reaches an adopter by from the code, not from AGENTS.md's prose
- **Context**: consumer-retro-consolidation: the report-back of 2026-11-28 told a consumer project that K-08's and K-10's AGENTS.md text would reach it through `kit-setup refresh`.
- **Finding**: It does not. The template carries no markers, kit-setup writes AGENTS.md once, and refresh rewrites only the four blocks it marks (commands, conventions, restart, project-rules). The claim repeated AGENTS.md's own sentence that the kit part "is refreshed when the kit updates", which the same consolidation had listed as an open item, and it was caught only when the maintainer ruled on that item the next day.
- **Impact**: Before telling an adopter how a change reaches them, take the channel from the code: skills and scripts by plugin update; a seeded file (AGENTS.md, CLAUDE.md, the state logs) by hand or `--reseed`; a managed `.ai/` file by `scaffold --force`; an edited hand-off template never by `--force`. A table of these channels in docs/working-on-the-kit.md would make the check one read.
- **Category**: convention
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/scaffold.py
- **Scope**: durable

### [2026-11-28] In this repository the landing audit's default surface misses the skills, so pass this repository's homes
- **Context**: consumer-retro-consolidation: the drain landing audit (`drain_audit.py <snapshot> <restore point>`) after draining 53 entries.
- **Finding**: The audit's ten default globs are a sample layout (`AGENTS.md`, `docs/**/*.md`, `.claude/skills/**`, `src/**`, and so on), and none reaches `plugins/`, where this repository's skills, references and scripts live: 26 of 53 entries read as candidate losses. With `--surface` for `plugins/**/*.md`, `plugins/**/*.py`, `tests/**/*.py`, `.github/**/*.yaml`, `CONTRIBUTING.md` and `docs/**/*.toml` it read 9, and all 9 were then adjudicated landed, merged or archived; 21 entries had no probe tokens at all.
- **Impact**: Run this repository's landing audit with those six `--surface` globs, and adjudicate the rest from each entry's planned edit at the tip rather than from probe tokens.
- **Category**: convention
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/learning-consolidator/scripts/drain_audit.py
- **Scope**: durable

### [2026-11-30] A criterion added to plan-critic at plain Minor is edited into the spec unseen
- **Context**: qa-skills-extension: S2 (plan-critic's new checks, the requirements sweep and the scenario probe); the first real run of eight new plan-critic criteria on a consumer spec.
- **Finding**: plan-critic fixes a Minor silently and never reports it, so the first real run of eight new criteria would have rewritten a consumer spec eight times, four of them noise, and left no count to judge the criteria by.
- **Impact**: Define a report-only class and the ledger for its counts before a new criterion's first run (`b39f5fb`).
- **Category**: convention
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md
- **Scope**: durable

### [2026-11-30] A cross-skill link was declined as against house style, but no such house rule existed
- **Context**: qa-skills-extension: S2; ruling on a reviewer's proposed cross-skill link.
- **Finding**: The session declined a reviewer's cross-skill link as against house style; `git grep` found four orchestration files that link across skills with `../../<skill>/`, so the rule did not exist (`1c8fe6f`).
- **Impact**: Grep the repository before citing a house rule.
- **Category**: convention
- **Home**: agents-rule
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-01] Grep the sibling skill before ruling on a shared rule
- **Context**: qa-skills-extension: S4; ruling on how test-case-review grades an accepted gap on a touched critical step.
- **Finding**: qa-skills-extension#S4-D21a (an accepted gap keeps the blocker on a touched critical step) contradicted test-planner's Step 6, which allows a touched step a Non-Coverage row naming who accepted the gap; the cold read caught it and qa-skills-extension#S4-D22 reversed it to the major floor.
- **Impact**: Grep the sibling skill before ruling on a shared rule.
- **Category**: convention
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/test-planner/SKILL.md
- **Scope**: durable

### [2026-12-02] A patch to an upstream-origin skill owes its upstream-sync note, and only the landing session can write it
- **Context**: qa-skills-extension: S6; the structural review of a patch built in an export of the skill files.
- **Finding**: S6's export held the skill files but not `docs/upstream-sync.toml`, so the structural review's qa-skills-extension#S-1 ("the next sync silently drops these changes") could not be fixed by the fixer; no test enforces the notes.
- **Impact**: Put the note on the landing checklist beside the ledgers and the stamp.
- **Category**: convention
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/upstream-sync.toml
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-11-28] A find-then-verify review started late in a long session lost every verifier to the usage limit
- **Context**: consumer-retro-consolidation: the closing cold read ran as one workflow, four finders each followed by one adversarial verifier, after the session's earlier waves, with no usage reading available.
- **Finding**: All four verifiers stopped at the 5-hour usage limit (the session's sub-agent block: environment, usage-limit 4, of 26 sub-agents walked) while the four finders' results survived, so the main thread re-checked every finding by hand before fixing any. orchestrate's `limit-recovery.md` already says to reserve the verification budget first and run verifiers in sub-waves; the session had not loaded it. It recurred on 2026-11-29, at the start of the follow-up: two workflows were launched together (four builders, and a describe-then-verify wave paced as a one-group pilot then chunks of three) with no usage reading taken, and 8 describe agents of the second wave stopped at the 5-hour limit while the builders and the pilot's verifier finished. Across the session the sub-agent block counts usage-limit stops for 12 of 47 sub-agents walked. It recurred twice more in the multi-service-specs design session: all three design readers stopped at 00:46 on 2026-11-29 after reading only, and the fix round's single re-reader stopped at about 11:18; each run was relaunched whole after the reset, with the dead readers' scratch folders moved aside so the new readers did not resume from their notes. It recurred in the multi-service-specs tasks stage (2026-11-29 to 2026-11-30): the session's sub-agent block counts usage-limit stops for 33 of 71 sub-agents walked, and 7 of its 17 operator turns were requests to resume. It recurred in the multi-service-specs Phase 1 build (2026-11-30): the session's sub-agent block counts 21 usage-limit refusals over 40 sub-agents walked, and 4 of its 11 operator turns were "proceed", one of them saying the limits had reset.
- **Impact**: When one wave both finds and verifies and no usage reading exists, start it only with the window the verification needs still free, or have each finder verify its own top findings, so the half a limit cuts is never the only check; say in the report when findings were re-checked by hand. Size workflows that run at the same time together, per model, not each on its own: a pilot paces a wave but measures nothing unless a usage reading is taken before and after it.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-11-30] A document asked for "to review and understand" was first delivered as a list of changes, and the request was restated
- **Context**: consumer-retro-consolidation, the 2026-11-29 follow-up: the maintainer asked for every change of the consolidation, and its reason, in a PDF to review one by one.
- **Finding**: The session's interaction digest shows the request in operator turn 16 and a restatement in turn 18, asking again for the improvements in a form to review and understand. The first PDF had listed each change with its reason and diff. The rebuild put a plain-language section ahead of the change entries (what went wrong before, what the kit does now, which commits to read), and the maintainer did not raise the PDF again in the four operator turns that followed (turns 19 to 22).
- **Impact**: When the operator asks for a document to review and understand, open with what improved and why, in plain words, before the per-change detail. A change list answers "what changed", not "can I judge it".
- **Category**: interaction
- **Home**: memory
- **Enforce-via**: prose
- **Scope**: durable

### [2026-11-30] A consumer project's untracked spec folders are not a stable input for a real run
- **Context**: qa-skills-extension: S0 planning; choosing the input for the real runs of the new skills, a consumer project's `.specs/` folders.
- **Finding**: Between 17:46 and 17:50 on 2026-11-30 the consumer project's own sessions moved most of its `.specs/` (42 folders to 19; `test-cases.md` 5 to 0), and nothing of it is in its git.
- **Impact**: Freeze a copy of the input into this repository's `.specs/skill-<name>/run/input/` at the session's start.
- **Category**: interaction
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md
- **Scope**: durable

### [2026-11-30] Parallel extractors number their findings per item, so ids collide across items
- **Context**: qa-skills-extension: S0 planning; three readers extracted findings in parallel and the plan cited their ids.
- **Finding**: Three readers each produced an `XC-01`; the plan then cited one ambiguously.
- **Impact**: Make ids unique (prefix by item) before any document cross-references them, and check every cited id mechanically against the inventory, including what the id means, not only that it exists.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

### [2026-11-30] The kit's own workflow facts drift in a plan written from memory
- **Context**: qa-skills-extension: S0 planning; the plan described the kit's own skills and workflows from memory.
- **Finding**: The plan said the creation workflow has two approval gates; it has one (Phase 3), and `test-planner` grew a line between two reads of the same afternoon.
- **Impact**: Re-derive kit facts with `git show HEAD:<path>` at the moment they are written.
- **Category**: interaction
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-11-30] A sub-agent brief that omits a forbidden path gets it opened
- **Context**: qa-skills-extension: S1; briefing the structural reviewer of the build, and four agents of the real runs.
- **Finding**: The structural reviewer's brief listed the constraints to check but not "never open `temp/`", and the reviewer opened it to hunt for leaks; the four real-run briefs that named it did not.
- **Impact**: Repeat every forbidden path verbatim in every brief, review briefs included.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-11-30] A barrier-shaped research wave lost everything to one usage-limit hit
- **Context**: qa-skills-extension: S1; a research wave of five web researchers and a synthesizer that waits for all of them, run for a skill's research brief.
- **Finding**: Five web researchers and a synthesizer spent 1.27M tokens and returned nothing when all hit the 5-hour limit together (the synthesizer waits for all); one-word probes on opus, sonnet and haiku answered minutes later.
- **Impact**: Cap each researcher's scope, make each result usable alone, and size the wave in tokens against the window first.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-11-30] An author-written research brief misses the author's own narrowing, and the independent content reviewer caught it
- **Context**: qa-skills-extension: S1; after the research wave failed, the session wrote the research brief itself, and the independent content reviewer checked the skill against it.
- **Finding**: The session's brief rated error guessing and exploratory charters "established" while the skill had narrowed both; the independent content reviewer, told to verify the top claims itself, caught it (7 Major).
- **Impact**: Treat an anchored brief as a claim: tell the content reviewer to verify the top claims itself, because its independent check is what makes the content review worth running.
- **Category**: interaction
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md
- **Scope**: durable

### [2026-11-30] A sub-agent report kept only in the conversation does not survive a compaction
- **Context**: qa-skills-extension: S2; the content review of the session's skill changes, which existed only as the review agent's reply when the conversation was compacted.
- **Finding**: The S2 content review existed only as the agent's reply; after the compaction it took a scan of the session transcript (6 matches for two strings) to recover it.
- **Impact**: Save each report to the run folder when it arrives, before acting on it.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-01] Three agents stopped by usage limits lost no work: each one's checkpoint folder held its result
- **Context**: indexer-adoption-rollout (2026-12-01): a cold read (two Fable readers) and a fix wave (two Sonnet builders), each briefed to keep a `CHECKPOINT.md` from its first three tool calls (AGENTS.md, "Sub-agents with their own context").
- **Finding**: Three sub-agents stopped at the 5-hour limit (the task digest's sub-agent block: environment, usage-limit 3), and the workflows returned nothing for them. The two readers' checkpoints held their confirmed findings with reproductions, which became the fix round's briefs; the stopped fix builder's checkpoint, saved green copies and mutant logs held its finished fix, and the main session built its patch after checking that no process still wrote its folder and that its files equalled the green copies byte for byte. No reader or builder was relaunched.
- **Impact**: When a workflow reports an agent stopped by a limit, read its checkpoint folder before relaunching it or waiting for the reset: the result may already be there. Before finishing a stopped builder's work, look for an orphan process in its folder (a stopped mutant runner can still be planting) and compare its files with its saved green copy, then build the patch yourself.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-01] An agent launched in the same message as the command that writes its brief searched for its missing brief
- **Context**: qa-skills-extension: S4; launching an agent in the same message as a bash heredoc that was to write its brief.
- **Finding**: A bash heredoc holding quotes broke (unexpected EOF) and wrote nothing, while the agent launched beside it searched for its missing brief and walked folders its rules forbid (it printed five file names, opened none).
- **Impact**: Never launch an agent in the same message as the command that writes its brief. Write briefs with the file tool, check the file exists, then launch.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable
