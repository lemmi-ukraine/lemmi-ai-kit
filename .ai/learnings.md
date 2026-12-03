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

### [2026-11-29] uv runs a script under --locked with no lock file at all, and checks no hashes
- **Context**: multi-service-specs design: measuring how flow-mapping's planned C#, Go and TypeScript parser helper would receive its pinned packages (uv 0.10.12, Windows, a scratch probe script with PEP 723 inline metadata).
- **Finding**: `uv lock --script probe.py` wrote `probe.py.lock` with sha256 entries for every platform's files; `uv run --locked --no-build --script probe.py` installed from it, worked again with `--offline`, and refused a stale lock with exit 2. With the lock file deleted, the same `--locked` run still exited 0 and checked no hash. `uv run --no-project python -B probe.py`, the kit's printed script form, ignores inline metadata (ModuleNotFoundError).
- **Impact**: A script whose integrity rests on its lock checks that the lock file exists before it calls uv, and a test holds the lock's versions equal to the inline pins; a script with inline dependencies is run as `uv run --locked --no-build --script`, never through the `--no-project python` form.
- **Category**: pitfall
- **Home**: skill:flow-mapping
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/flow-mapping/SKILL.md
- **Scope**: durable

### [2026-11-30] A check that two tables agree, with every planted positive on one side, passed while 8 of 20 rows differed on the other side
- **Context**: multi-service-specs: the verification plan's scratch checker `plan_check.py`, whose `[nfr methods]` check holds each NFR row of `test-plan.md` equal to the same row of `test-cases.md`, during the plan review's re-derivation on 2026-11-30.
- **Finding**: The check compared one direction only (a case the cases' row names and the plan's row does not), and its self-test planted only that side ("a case dropped from a row"), so it printed 0 problems and 38 of 38 plants caught while 8 of the 20 plan rows named 18 cases that the cases' rows no longer did. An independent both-ways script found them. With the reverse direction added and a plant on the other side ("a case added to a row"), the check reported the same 18 on the saved pre-fix copy, where the old check had printed 0.
- **Impact**: A check that claims two lists or tables agree compares both directions and plants one positive on each side; a self-test whose plants all sit on one side certifies half of the claim. Fire a newly added direction at a real earlier state as well as at a plant.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-11-30] On a workflow resume, a call whose prompt embeds earlier results in the order they finished runs again, over its own output
- **Context**: multi-service-specs: plan-critic run 1 over tasks.md, test-cases.md and test-plan.md, one Workflow-tool script (six readers, refute-first verifiers, three fix editors, re-derivation, diff check) resumed by run id after each of four usage-limit stops on 2026-11-29 and 2026-11-30.
- **Finding**: Each editor's prompt listed the verified findings in the order the verifiers finished. On a resume the cached results came back in a different order, so the finished tasks editor's prompt no longer matched its cached call and the editor started again over files it had already edited; it was stopped about a minute later, before it wrote. The tool replays a call only while its prompt is unchanged, and every call after a changed one runs fresh.
- **Impact**: Sort whatever a workflow prompt embeds from earlier results by a stable key (an id, never the finish order), and before a resume replace each finished call that wrote files with a stub that points at its saved record, so a resume can never re-apply an edit.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-11-30] A stage's review records and its approved defaults sat only in the session scratchpad when its close passed
- **Context**: multi-service-specs tasks stage: plan-critic run 1's findings, verdicts and editor records, and the list of session defaults CA-1 to CA-6 the operator approved at the tasks gate, all written under the session's temporary scratchpad by the run's workflow and the orchestrating session.
- **Finding**: The post-task review, the learnings step and the hand-off all passed while the stage's only review evidence and the approved defaults' list existed nowhere but the scratchpad, which a reboot or cleanup can clear; none of the four approved documents named CA-1 to CA-6. It was found only when the operator asked whether the planned scope was finished. The two earlier stages had kept their review records beside the spec (`review-2026-11-28.md`, `review-2026-11-29-design.md`).
- **Impact**: Before a stage's close, copy every record a later reader needs (findings with verdicts, decision and default lists, editors' records) from the scratchpad into the task's own folder, and check that every evidence pointer in the hand-off resolves outside the scratchpad.
- **Category**: pitfall
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/SKILL.md
- **Scope**: durable

### [2026-11-30] A hand-off another session amended moved the branch base, and the build ran on the old base until a memory note showed it
- **Context**: multi-service-specs, the Phase 1 build: the session read `.ai/handoffs/2026-11-30-multi-service-specs.md` at its start, base `ad0fae5`; at 16:55 the consolidation session added a "Base moved" bullet naming the tip of `consolidation/2026-11-28-consumer-retro` instead.
- **Finding**: All four tasks, their clone checks and the first integrated tree's gate run were built on `ad0fae5`, and the amendment was seen only at about 20:40, from a line of the memory index. Nothing in the hand-off marked the change except its modified time. The patches still applied to the new tip, because only two SKILL.md files overlapped, so the cost was one gate run repeated on the new base and two deviations (TC-454, TC-603) recorded late.
- **Impact**: Treat a hand-off as a shared, mutable file in this checkout: record its sha256 or modified time when you read it, and check it again at each milestone and before any branch, apply or commit step; when it changed, read the diff before going on. A session that amends another session's hand-off puts a dated line at its top, where a resuming reader looks first.
- **Category**: pitfall
- **Home**: skill:parallel-session-safety
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/parallel-session-safety/SKILL.md
- **Scope**: durable

### [2026-11-30] Ids of a never-committed spec reached four shipped modules in 121 lines, past every gate
- **Context**: multi-service-specs, Phase 1: the builders of `spec_check.py`, `spec_tables.py`, `mermaid.py` and `workspace.py` cited the spec's ids (design sections, AC-, CL- and NFR- ids, Q and R numbers) in docstrings and comments; the cold review found it, not a gate.
- **Finding**: `tests/test_content_safety.py` forbids opaque labels such as a `KIT-12` request id or a `(D7)` decision, but no AC-, CL-, TC- or NFR- id, so ids that point at `.specs/`, which is never committed here, passed ruff, basedpyright, the suite and publish-check. `tests/test_spec_check.py` now fails any Python module under a pack's `src/` that cites such an id (planted forms, a second count of the files, one named exemption); shipped skill and reference text has no such guard.
- **Impact**: When code or text built from an uncommitted spec ships, state each rule in plain words instead of citing the spec's id, and scan the shipped lines a patch adds for ids before it is applied. Extend the guard to skill and reference text when the next shipped text is built from such a spec.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_spec_check.py
- **Scope**: durable

### [2026-12-01] A reader's hand-back was lost to a usage-limit stop while its checkpoint held the finished report
- **Context**: multi-service-specs: the batch's cold read, five fresh readers and two skeptics; the text reader wrote its findings into its checkpoint file and handed back at 12:11, the minute the 5-hour limit stopped the session's other agents.
- **Finding**: The main session's notes recorded the reader as stopped and planned to resume it at the reset. Its checkpoint ended "FINAL ... Report handed back (12 findings: 2 Major, 10 Minor)", and the findings reached the session only when it read that file at 13:2x; a resume would have repeated a finished read. The same day indexer-adoption-rollout's workflows returned nothing for three agents the 5-hour limit stopped (the task digest's sub-agent block: usage-limit 3), and none was relaunched: two readers' checkpoints held their confirmed findings with reproductions, which became the fix round's briefs, and a fix builder's checkpoint, saved green copies and mutant logs held its finished fix, whose patch the main session built after checking that no process still wrote its folder and that its files equalled the green copies byte for byte.
- **Impact**: Before resuming a reader stopped near a limit, read the end of its checkpoint: one that wrote its final findings needs no resume, and they are taken from the file. Have every reader keep its findings in its checkpoint, not only in its hand-back. Before finishing a stopped builder's work, look for an orphan process in its folder (a stopped mutant runner can still be planting) and compare its files with its saved green copy, then build the patch yourself.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-01] shutil.which on Windows found a uv.cmd in the current folder, so a tool run from an analysed repository ran that repository's file
- **Context**: multi-service-specs: flow-mapping's code index looked for uv with `shutil.which("uv")` and runs from the root of the repository it analyses; the cold read's flow reader planted `uv.cmd` there.
- **Finding**: Python 3.11's `shutil.which` searches the current folder first on Windows, always, and 3.12 and later do unless NoDefaultCurrentDirectoryInExePath is set; with PATHEXT it returned `.\uv.CMD`, which ran with the helper's arguments, and a JSON of the helper's form it printed would have passed the guard. A relative or empty PATH entry does the same on every system.
- **Impact**: A tool that starts a program while its working folder holds content it does not trust resolves the program from absolute PATH entries only, never with `shutil.which` or a bare name. Test it with the planted program reachable through a relative PATH entry, which makes the case red on every system, not only on Windows under 3.11.
- **Category**: pitfall
- **Home**: skill:flow-mapping
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/flow-mapping/scripts/code_index.py
- **Scope**: durable

### [2026-12-01] A lazy capture followed by trailing whitespace made three patterns quadratic: about 30 seconds on one README line
- **Context**: multi-service-specs: the cold read's core reader timed `HEADING_RE` (`spec_tables.py`) and `LABEL_RE` and `YAML_KEY_RE` (`service_index.py`) on lines holding long runs of spaces.
- **Finding**: `(.*?)[ \t]*` at a pattern's end, and two optional whitespace runs side by side, rescan a run of spaces from each of its positions: 1 to 3 s for one 30,000-character line, about 30 s for one service-index run. Rewritten so a capture starts and ends on a character that is no space or tab and a run is taken whole, each matches in under 2 ms, and 78,495,645 strings compared between the old and new patterns matched alike.
- **Impact**: In a pattern that reads lines a user wrote, never follow a lazy capture with an optional whitespace run, or set two whitespace runs side by side; anchor the capture to non-space characters, and fuzz the rewrite against the old pattern before replacing it.
- **Category**: pitfall
- **Home**: skill:python-conventions
- **Enforce-via**: test
- **Verify-at**: tests/test_service_index.py
- **Scope**: durable

### [2026-12-01] Goldens captured on Windows through `text=True` hold UTF-8 read as cp1252, so the test passes on Windows and fails on Linux
- **Context**: multi-service-specs, the close's post-task review: TC-564 compares the flow validator with outputs captured before the code index changed it; the suite run on Linux in Docker failed it, while every Windows run had passed.
- **Finding**: The validator writes UTF-8 (`sys.stdout.reconfigure`), and the helper `run()` in `tests/test_flow_mapping.py` decoded its output with `text=True` and no encoding, which is cp1252 on Windows: a middle dot came out as two characters, in the output and in the six goldens captured the same way, so the comparison agreed with itself on Windows and failed on Linux, where CI runs. A scan of the tracked tree for UTF-8 read as cp1252 found those six files and no other.
- **Impact**: Decode a subprocess's output with the encoding the program writes (`encoding="utf-8"`), never the locale's, wherever the text is compared or saved; capture a golden with that decoding; run a new golden test on Linux (Docker) before pushing, since no Windows run can see this class.
- **Category**: pitfall
- **Home**: tasks:tasks/FEATURE-garbled-text-guard.md
- **Enforce-via**: test
- **Verify-at**: tests/test_flow_symbols.py
- **Scope**: durable

### [2026-12-01] basedpyright given an excluded skill script by path checks nothing and prints 0 errors, while ruff lints it
- **Context**: multi-service-specs, the close's post-task review, linting round 4's three flow-mapping scripts, which `pyproject.toml` excludes from both tools.
- **Finding**: `uv run ruff check <script>` reported both errors planted in a copy beside the scripts, so ruff lints an excluded file named by path; `uv run basedpyright <script>` printed "0 errors, 0 warnings, 0 notes" for a planted `int` holding a string, so its zero for a skill script is blind. Given a config of its own (Python 3.11, strict, `include` naming the three scripts), basedpyright found 32 errors in them, the same 32 before the round and after it.
- **Impact**: To type-check a changed skill script, run basedpyright with a temporary config whose `include` names it, at the base and at the tip, and compare the two lists; never quote the project run's zero for a file under `plugins/*/skills/`.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: pyproject.toml
- **Scope**: durable

### [2026-12-01] A suite run as root in Docker skips the two mode-000 tests, because root reads such a file and folder
- **Context**: multi-service-specs: the suite run on Linux in a `python:3.11-slim` container, to see the cases a Windows run skips before CI does.
- **Finding**: As root, `tests/test_spec_check.py` skipped two cases, "open() still reads a mode-000 file here" and "a mode-000 folder is searchable here": root passes file modes by, while CI's runner is an ordinary user. Run again as an ordinary user (`runuser`) in the same container after the root-only setup, the file's 360 cases ran with no skip and passed.
- **Impact**: In a container, run `tests/test_spec_check.py` (or the whole suite) as an ordinary user, and compare the skip list with CI's before calling the Linux cases covered.
- **Category**: pitfall
- **Enforce-via**: script
- **Verify-at**: tests/test_spec_check.py
- **Scope**: durable

### [2026-12-01] Under a session scratchpad, the session extractor's paths pass Windows' 260-character limit and every session reads as unmeasured
- **Context**: multi-service-specs, the close's task-learnings Step 0, run with the output folder in the session scratchpad instead of `.ai/tmp/task-learnings/<session>/`.
- **Finding**: `extract_sessions.py` writes each sub-agent's transcript as `sessions/sub/<session id>/workflows__wf_<id>__agent-<id>.md`; under a scratchpad root that path reached about 270 characters, every such write failed with FileNotFoundError, and the run exited 5 with all three sessions "unmeasured: processing error", which reads as missing transcripts. With a short output folder the same run measured all three and exited 0.
- **Impact**: Keep the extractor's output folder short on Windows (the skill's `.ai/tmp/task-learnings/<session>/` or a short temporary folder), and read an exit 5 whose every session failed with FileNotFoundError as a path-length failure, not as missing transcripts.
- **Category**: pitfall
- **Home**: skill:session-retrospective
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

### [2026-11-30] On Windows a pathspec commit stores a file staged with `git add --chmod=+x` as 100644
- **Context**: check-only-commit-hook (task indexer-adoption-rollout): committing `.githooks/pre-commit`, which Linux runs only when its mode is 100755, by AGENTS.md's `git add -- <paths>` then `git commit -- <paths>`.
- **Finding**: With `core.filemode=false` (Git for Windows' default), `git add --chmod=+x` sets 100755 in the index, but `git commit -m x -- <path>` rebuilds a temporary index from HEAD plus the path's working-tree file and stores 100644 (measured in a scratch repository, 2026-11-30). The commit went through a temporary index instead (the pattern recorded under Pattern Discoveries the same day): its tree equalled the gated tree and stored 100755. Linux skips a non-executable hook without a word; here `tests/test_check_staged.py`'s banner assertions would turn CI's Linux job red.
- **Impact**: When a commit from this Windows checkout adds or changes an executable file, do not use the pathspec commit: stage it with `--chmod=+x` and commit through a temporary index, or with a bare `git commit` after checking that nothing else is staged, then confirm `git ls-tree HEAD <path>` shows 100755.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_check_staged.py
- **Scope**: durable

### [2026-11-30] basedpyright skips every dot-folder, so a dot-folder named in its include list is checked by nothing
- **Context**: check-only-commit-hook (task indexer-adoption-rollout): the approved spec put the hook's Python checker in `.githooks/` and added `.githooks` to `[tool.basedpyright] include`, so that CI's strict type gate would cover it.
- **Finding**: basedpyright 1.40.1 applies its default exclude `**/.*` whatever `include` and `exclude` say: a planted strict error in `.githooks/bad.py` was never reported, with or without an explicit `exclude`, even when the file was named on the command line, while the same error under `hooks/` was. The plan's review and its gate approved the setting; the builder caught it by firing a planted error, and the checker moved to `tests/check_staged.py`.
- **Impact**: Keep type-checked Python out of dot-folders, and before trusting a path added to any tool's scan list, plant an error at that path and see it reported. A census test that every tracked `.py` file outside the skill and asset trees falls inside basedpyright's checked surface would catch the next one.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: pyproject.toml
- **Scope**: durable

### [2026-12-01] A search that tries every start for a target that is absent is quadratic: twice in one task, both under green suites
- **Context**: indexer-adoption-rollout (2026-12-01): instruction-file-coexistence's masking of a kept `CLAUDE.md` and declared-event-library-sources' `pyproject.toml` line lookup, each timed on doubling hostile inputs.
- **Finding**: `<!--.*?-->` tried at each `<!--` of a line that holds no `-->` rescans to the line's end: 5,000 openers took 1.1 s and 40,000 took 50 s, about four times per doubling. `_ProjectTable.quoted` rescanned the table from the cursor for each requirement whose quoted text was not literally in the file (a TOML escape): 8,000 requirements took 28 s. Both answered correctly and both builders' suites were green; only a timing probe at doubling sizes showed it. The fixes drop the alternative on a line with no closer, and build an index once and bisect. The multi-service batch recorded a related shape the same day, a lazy capture before trailing whitespace.
- **Impact**: Time a reader of user files or of other repositories' files on doubling hostile inputs (an absent closer, a missing key, many openers) and read the ratio: about 2 is linear, about 4 quadratic. Pin the case with a test whose bound is wide, seconds against a quadratic minute.
- **Category**: pitfall
- **Enforce-via**: test
- **Verify-at**: tests/test_service_index.py on feature/multi-service-specs
- **Scope**: durable

### [2026-12-01] An example address in a code comment fails the shipped-file content scan, and only the full gates ran it
- **Context**: instruction-file-coexistence (task indexer-adoption-rollout): a fix round's code comment in `scaffold.py` named the near miss `email@AGENTS.md` to explain the import rule's token boundary.
- **Finding**: `tests/test_content_safety.py` reads every shipped file for addresses and internal ids, comments included, so the comment failed `test_no_shipped_file_carries_an_internal_id` and its planted-violation twin, on Linux and on Windows alike. The fix round had run only the tests that read what it changed; the content scan reads every shipped line, so it was not among them, and the final gate run caught it at the cost of a second gate cycle (about 20 minutes).
- **Impact**: Write examples in shipped comments and docstrings without an address-shaped token (say "an `@` inside a word"), and run the census tests (`test_content_safety.py`, `test_publication_hygiene.py`; the clone check runs them) on every fix round that adds shipped lines, not only the tests that read the changed code.
- **Category**: pitfall
- **Enforce-via**: test
- **Verify-at**: tests/test_content_safety.py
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

### [2026-11-30] A one-word probe answered on every model a minute after a usage-limit stop: it shows a small call fits, not that a wave does
- **Context**: multi-service-specs: the tasks stage's workflows on 2026-11-29 under the account's 5-hour usage limit, probed with one-word agents per model before each resume, as orchestrate's limit-recovery reference advises.
- **Finding**: After two stops (about 13:58 and 20:53), one-word probes on every model tried answered within about a minute (opus, fable and sonnet; then haiku, sonnet, opus and fable). The first resumed run, moved to another model, finished; the second, resumed unchanged, ran about 30 minutes and was stopped again, with a printed reset time one hour later than the first stop's. Why a probe passes right after a stop was not established; a probe uses a sliver of one reader's context.
- **Impact**: Read a probe that answers as "this model accepts a small call now", not as headroom for a wave: right after a stop, resume only work that checkpoints, narrow the wave or move it to a model that was not stopped, and plan for a second stop. limit-recovery.md's "Trust the probe, not a printed reset time" rests on one observation and needs this qualifier.
- **Category**: external-api
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-01] Claude Code imports @AGENTS.md anywhere in CLAUDE.md outside code, so a whole-line check misreports it
- **Context**: instruction-file-coexistence (task indexer-adoption-rollout): the scaffold's diagnosis of a kept `CLAUDE.md`, specified as "a line, stripped, is `@AGENTS.md`".
- **Finding**: Claude Code's memory page (fetched 2026-12-01) says imports use `@path` "anywhere in your CLAUDE.md", that "Import parsing skips Markdown code spans and fenced code blocks", that block-level HTML comments are stripped before the content is injected, and that a path ends at the first space. It never reads one `AGENTS.md` file twice, though a section held by both files loads twice, and a `claude-md-and-agents-md` setting reads both files. The whole-line rule reported `See @AGENTS.md ...` as no import, a false host statement in the report, and counted an `@AGENTS.md` inside a fenced block; a cold read found it, not the spec's own review.
- **Impact**: A check or a sentence about what a host reads follows the host's documented syntax, fetched again in the building session, and is tested on the host's own forms (a sentence, a list item, a code span, a fence, a comment, a link) before it ships.
- **Category**: external-api
- **Home**: skill:kit-setup
- **Enforce-via**: test
- **Verify-at**: tests/test_scaffold_foreign_seeds.py on feature/multi-service-specs
- **Scope**: durable

### [2026-12-03] The harness refuses a sub-agent's Write of a report file, so a brief whose checkpoint is a REPORT.md loses it
- **Context**: consumer-change-requests: step 4 build, nine builder sub-agents in one Workflow run, each told to keep `REPORT.md` as its checkpoint and its report.
- **Finding**: 8 of the 9 builders report the Write of their `REPORT.md` refused ("Subagents should return findings as text, not write report files"); the ninth builder's file exists, by a route its return does not name. Files named `checkpoint.md` or `CHECKPOINT.md`, and `.diff` and `.patch` files, were written. The builders' per-item commits and structured returns carried everything the reports were meant to hold.
- **Impact**: In a brief, ask for the report in the structured return, keep the checkpoint in per-item commits or a notes file not named as a report, and save each return from the run's journal yourself.
- **Category**: external-api
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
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

### [2026-12-03] Fourteen agents at once spent a fresh usage window in minutes; three agents reading compact cards finished a larger pass
- **Context**: consumer-change-requests: review, check and challenge passes over 112 items with Opus sub-agents, 14 or 15 at a time.
- **Finding**: Three such runs stopped on the 5-hour limit after 147,961 ms (1,405,514 tokens), 439,349 ms (1,994,025) and 211,831 ms (1,371,289), most agents before saving a result; each agent first loads the injected project rules, its brief and full result files. The same challenge pass over 99 items then finished with 3 agents, each reading one compact card file of about 70,000 characters: 671,448 tokens in 1,103,712 ms, no stop. Once, a Sonnet run and an Opus run stopped together with the same printed reset time.
- **Impact**: For a judgment pass over many items, give a few agents compact cards and let them open full files only where a card leaves the verdict open; size a wave by each agent's startup cost, and do not assume a second model's bucket is free when one stops.
- **Category**: performance
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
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

### [2026-11-30] Commits built on a temporary index land a branch in the shared checkout without moving HEAD, the index or the working tree
- **Context**: multi-service-specs, the Phase 1 apply: another session was committing on `consolidation/2026-11-28-consumer-retro` in this checkout (four commits from 19:39 to 20:47, with uncommitted files), and the operator ruled "without switching" rather than wait for it.
- **Finding**: Five verified patches became five commits on `feature/multi-service-specs` with `GIT_INDEX_FILE=<temporary file>` and `git read-tree <base>`, then for each patch `git apply --cached -p2`, `git write-tree` and `git commit-tree -p <parent> -F <message>`, and last `git update-ref refs/heads/<branch> <commit> ""`, which creates the ref only if it does not exist. HEAD, the shared index's sha256 and `git status` were identical before and after; the final tree equalled the tree the gates ran on, compared before the ref was created; a dry run without the update-ref proved the mechanics first. commit-tree runs no hook and does not sign: this repository has neither, and the script checks that before it starts.
- **Impact**: To commit while another session works in this checkout on another branch, build the commits this way instead of switching branches or waiting, compare the final tree with the gated tree before creating the ref, and check for hooks and signing first. A branch made this way needs a rebase if its base branch moves on.
- **Category**: pattern
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-01] A review's mutants, kept as data, proved the next round's tests: each new test failed with its mutant planted
- **Context**: multi-service-specs: the cold read's tests reader planted 36 mutants, kept as (file, old text, new text) triples in one definitions file, and 17 left the suite green; the fix round added a test for each.
- **Finding**: A 60-line harness planted each surviving mutant in the round's work copy, ran the new test and restored the file: 15 of the 16 testable mutants were caught at once. The 16th, a census row, survived because a second new test also named its case, and the census caught a stronger plant that renamed both tests; the 17th is equivalent on Python 3.11 and got no test.
- **Impact**: Ask a review that plants mutants to save them as data. A test-only round then proves each new test by firing it at its mutant, which a red-before clone check cannot do when the code was already right; and before calling a test weak because its mutant survived, re-plant the mutant against every test that names the case.
- **Category**: pattern
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-11-30] A change to approved, hash-pinned documents that another session is editing lands as an anchored edit script, not a patch
- **Context**: code-index-decoy-tests (task indexer-adoption-rollout): deviation D-1 to the multi-service-specs documents, whose test plan pins its sibling documents by sha256 and pastes its own checkers' output, while the build session added its own deviations to them (20:41) after the change was drafted.
- **Finding**: `apply_d1.py` held 35 anchored edits (each must occur exactly once), 16 counts moved by delta, the three pins recomputed by pattern, the plan's pasted outputs regenerated, and the spec's own checkers as its exit verdict, all or nothing through a temporary copy. It applied cleanly over the other session's later edits, where a diff would have failed on the pins. Its selftest fired four refusals (a moved anchor, a doubled anchor, a second run, an id already taken). A refute-first reviewer still found a count table in `test-cases.md` that none of the spec's checkers reads.
- **Impact**: Deliver a change to documents someone else owns and edits as such a script with a selftest, for the owner to apply between builds, and have one reviewer re-derive every restated count with the document's own commands, since a clean checker run says nothing about a table it does not read.
- **Category**: pattern
- **Home**: skill:spec-driven-dev
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md
- **Scope**: durable

### [2026-12-03] Integrating a multi-builder batch: stamp last, check trailers, and exclude every other builder's folder from a sweep
- **Context**: consumer-change-requests: 100 builder patches from nine clones applied with `git am --3way` in one integration clone, then cross-folder edits, ledgers, cold-read fixes and the version stamp.
- **Finding**: Three traps in one batch. A stamp made before the cold-read fixes had to be set aside and redone, because `publish-check` blocks a pack changed after the commit that set its version. One builder put a `Co-Authored-By` trailer on its 10 commits against the house style (0 in main's last 40), and `git am` keeps it. A sweep whose exclusions named only some builders' folders let one builder edit scripts in two other builders' folders; nothing collided, by luck.
- **Impact**: Integrate in this order: builder patches, cross-folder parts, ledgers, fixes, the upstream-sync record, then one stamp. Say "no trailer" in builder briefs and scan the messages before landing; write a sweep's exclusions as every folder another builder owns.
- **Category**: pattern
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/dispatch-gates.md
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

### [2026-12-01] A task's lessons appended in the shared working tree reach no commit, and the dirty file turns other sessions' lessons away
- **Context**: indexer-adoption-rollout (2026-12-01): the task landed its commits on `feature/multi-service-specs` without moving the shared checkout, which stayed on another branch with `.ai/learnings.md` modified.
- **Finding**: Both of this task's closes (2026-11-30 and 2026-12-01) appended their lessons to the working tree's `.ai/learnings.md` and committed none of them, 7 entries in all, and the second close reported "Safe to close: yes" while listing the file as uncommitted; the operator's question whether the session could close is what found them. task-learnings and post-task-review say how to append entries and name them, not how they reach a commit; the hand-off template only asks that lessons left to the next reader be named under "Not done"; and initiative-cleanup's `settle-lessons.md` treats tracked-but-uncommitted content as not durable only before a cleanup deletes something. Meanwhile a peer's hand-off (`spec-summary-changes-human-docs`) recorded its lessons as not run because the file held another session's uncommitted edits, and put its two lessons in private memory notes, which no drain reads. The multi-service batch committed its lessons onto its own branch (`7a334c0`, `9f44bb1`), which is the route that works here.
- **Impact**: When a task lands on a branch the shared checkout does not have checked out, land its lesson entries the same way as part of its close: take that branch's `.ai/learnings.md`, add only the task's entries under their sections, lint it, and commit it onto the branch. A close is not safe while its own entries are in no commit.
- **Category**: convention
- **Home**: skill:task-learnings
- **Enforce-via**: lint
- **Verify-at**: plugins/core/skills/task-learnings/SKILL.md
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
### [2026-11-29] A checkpoint kept inside the folder under review leaks the author's findings to its readers
- **Context**: multi-service-specs: a fresh-context plan-critic read of `.specs/multi-service-specs/requirements.md`, with refute-first verifiers, while the session's own CHECKPOINT.md sat in the same folder and listed the session's findings.
- **Finding**: A verifier cited `CHECKPOINT.md:19-20` as evidence for a finding the session had recorded there; the readers' briefs named the folder and did not forbid that file. The later briefs of the same session named it as not to be opened.
- **Impact**: Keep a session's checkpoint and notes outside the folder its reviewers read, or name each such file in the brief as not to be opened; a reader that has seen the author's list is no longer an independent reader.
- **Category**: interaction
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-11-29] A planted control with one true part comes back PARTLY, not REFUTED
- **Context**: multi-service-specs: seven verifier batches each received one planted false finding; one control said the kit already depends on PyYAML (false) and, as a consequence, that R13's "first third-party dependency" was wrong (true: Core already ships the FFF binaries).
- **Finding**: Both verifiers that drew that control answered PARTLY: they rejected the false fact and kept the true point, so the workflow's control test (REFUTED or warn) flagged two sound batches, and the main thread had to read the control's evidence by hand before accepting them.
- **Impact**: Build a planted control false in every part, one fact changed and nothing else claimed, so the expected verdict is unambiguous; when a control still comes back PARTLY, read its evidence before discarding the batch.
- **Category**: interaction
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-11-29] A gate question that names an initiative or a package without saying what it is gets a question back
- **Context**: multi-service-specs design gate: eight decisions asked in the question dialog, three at a time.
- **Finding**: Three answers asked for an explanation first: why the kit-setup "interview" came up, what the tree-sitter "library does, in plain words like for a junior", and why the kit should be set up per service at all. That last one turned into the maintainer's own proposal, which became the chosen design. Each needed a second round.
- **Impact**: Inside each decision question, say in one plain sentence what every named initiative, package or term is and why the question arises now, and state the option the operator might propose themselves; the dialog may be all the operator sees.
- **Category**: interaction
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md
- **Scope**: durable

### [2026-11-30] Four of seventeen operator turns asked about progress, duration or speed while the review's sub-agents kept hitting the usage limit
- **Context**: multi-service-specs: the tasks stage (2026-11-29 to 2026-11-30), whose plan-critic workflow was resumed after usage-limit stops before the documents reached their gate.
- **Finding**: The session's interaction digest lists 17 operator turns; four asked how long the work would take (twice), whether anything was running, and whether it could be sped up, while the session's workflows lost 33 of 71 sub-agents to the usage limit. AGENTS.md's "Answering the operator" rule covers the answer once the question is asked, not the silence that prompts it. It recurred in the Phase 1 build session (2026-11-30): 2 of its 11 operator turns asked how much longer the work needed and whether the session was still working. In indexer-adoption-rollout's chain (2026-11-30), the preparing session's digest shows 4 of 12 operator turns asking how long, whether the analysis was finished, and whether everything was saved and the lessons extracted; the session that carried the work out, whose task file required a done, left and expected-finish line at each milestone, shows 0 of 8. Its build session of 2026-12-01 shows 5 of 11 operator turns asking about state: 3 during waits on background workflows or gate runs, after milestone lines had been posted (whether anything was running, how much was done and what was left, how long it would wait), and 2 after its close report (whether the completion review had run, and whether the session could close, which found the task's lessons in no commit). It recurred in the implementation session (2026-11-30 to 2026-12-01): 7 of its 23 operator turns asked how long, what was running or how much was done, three of the duration questions within four turns, while its sub-agents met the usage limit 32 times.
- **Impact**: When a run is expected to span more than one usage window, say at launch how many windows and hours it should take (an estimate from measured step times), and at each resume and completion notice post one line of what is done, what is left and the expected finish, so the operator does not have to ask. Put that line in the checkpoint or task-file template the run fills at each milestone: the one chain whose task file required it had no such question. A turn that ends waiting on background work ends with what runs and when its result is due.
- **Category**: interaction
- **Home**: agents-rule
- **Enforce-via**: template
- **Verify-at**: AGENTS.md
- **Scope**: durable
