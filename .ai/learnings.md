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

### [2026-12-02] Workers allowed "a short one-off on your own strings" ran copies of the analysed project's code, one a 560-line transcription
- **Context**: codebase-map-approach-adoption: the research fills and verifiers; the task forbade installing, building or running floorplan, a plugin for the host the sessions run in.
- **Finding**: A fill's brief allowed a short Python or Node one-off on its own sample strings and forbade running floorplan's scripts; the worker transcribed floorplan's call extractor and route matcher into a 560-line Node script, checked it line by line against the source, and ran it on 21 samples. Two verifiers ran smaller ports (53 and 186 lines), each headed "floorplan is not run". No floorplan file ran, but its logic did, and each copy held its code without the MIT notice; only the close's end-to-end read of the report found two of the three.
- **Impact**: When a subject must not run, say in every brief that copies, ports and transcriptions of its code count as running it, give a permitted one-off a size (one expression, tens of lines), and list every worker-written script at the close so copies are found and deleted.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-02] The planted-claims key was first written into the folder the verifiers' briefs pointed at
- **Context**: codebase-map-approach-adoption: refute-first verification, wave 1.
- **Finding**: The file naming each verifier's planted false claim was written to the waves' working folder, which every verifier brief pointed into; it was moved out before the first verifier launched. A verifier able to list the key can "refute" its plant without reading the evidence, and its whole verdict set then looks trustworthy when it is not.
- **Impact**: Write the plant key outside every folder a verifier's brief names, and copy it into the results only after the wave ends.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] A reference that shortened a host rule's quote dropped the exception that matters
- **Context**: codebase-map-approach-adoption: the built workspace-mode reference (`plugins/core/skills/kit-setup/references/workspace-mode.md`, the declined-parent path and its host quote) on `feature/multi-service-specs`.
- **Finding**: The reference says Claude Code reads AGENTS.md only where no CLAUDE.md is above the session. The host page also counts `CLAUDE.local.md` and `.claude/CLAUDE.md`, and warns that adding a `CLAUDE.local.md` to a project relying on AGENTS.md stops the AGENTS.md read. The build's own host notes had the full rule; it was shortened between the notes and the reference, with no recorded decision.
- **Impact**: When a reference quotes a host rule, keep its exception list or link it, and compare the quote with the session's own host notes before the reference ships.
- **Category**: pitfall
- **Home**: skill:skill-creation-workflow
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] The clone was deleted before the close's last read, and that read needed it
- **Context**: codebase-map-approach-adoption: the close.
- **Finding**: The analysed project's clone was deleted after a copy scan of the day's edits; the end-to-end read of the report that followed found a count to re-derive ("56 test files" was 55 plus a helper module) and a disclosure to correct, and the corrected text needed a copy scan, so the clone was made again at the pin.
- **Impact**: In a close, run the end-to-end read, its fixes and the last scans first, and delete the clone last.
- **Category**: pitfall
- **Home**: memory
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] `git merge-file --union` and `lint learnings` both pass an append-log union that cut entries at the seams
- **Context**: Moving the shared checkout to the latest main with an uncommitted `.ai/learnings.md` carried across: main (27 entries added) and the local file (9 entries added) had both inserted entries at the same three anchors.
- **Finding**: `git merge-file --union` exited 0, wrote no conflict markers, and came out 5 lines short (858 lines against main's 780 plus the local 83): where both sides insert at one anchor it emits their shared trailing lines once, so 3 of main's entries were cut short and 3 headings sat directly against the entry before them. `lint learnings` reported 0 findings on that file, the same as on the correct one, so neither the exit code nor the kit's lint saw the damage. A check keyed on entry headings (every entry byte-identical to its source, both entry sets present once, the line count exact) rejected it. Inserting each run of whole local entries after main's entries at the same anchor passed that check (863 lines); fired first at 5 planted defects (a dropped line, a duplicated entry, a missing blank line, a field moved into the next entry, a dropped upstream entry), it rejected all 5.
- **Impact**: Resolve an append-log conflict by inserting whole entries after the other side's entries at the same anchor, never with a text-level union, and judge the result by entry set, byte-identical entry bodies and an exact line count, after showing that check rejects planted defects; a clean exit code and a clean `lint learnings` do not establish it.
- **Category**: pitfall
- **Home**: skill:branch-switch
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/branch-switch/SKILL.md
- **Scope**: durable

### [2026-12-02] `MSYS_NO_PATHCONV=1`, the advised fix for Git Bash rewriting `<rev>:<path>`, makes `/c/...` paths fail for git and Python and, exported call-wide, made 15 tests fail in a suite run
- **Context**: Reading origin/main's `.ai/learnings.md` and the pack manifests in one Bash call, after `origin/main:.ai/learnings.md` had been rewritten to `origin\main;.ai\learnings.md`, and a full suite run later in the same session.
- **Finding**: The call followed `plugins/core/skills/post-task-review/references/fixture-design.md` § 10 and exported `MSYS_NO_PATHCONV=1`, but kept POSIX-form `/c/...` paths for `git -C` and a Python script. With conversion off those reach a native Windows program unchanged, so all 10 commands of the batch failed ("cannot change to", two tracebacks); the only number it printed, a line count of 0, sat beside the first error, and the call still returned exit 0 because its last command, `git --version`, worked. The same calls passed once the paths were written in drive form (the drive letter, a colon, forward slashes). The export also leaked: a full suite run that began with the same `export` ended 15 failed, 3596 passed, 44 skipped in 738 s, the failures being 14 tests in `tests/test_check_staged.py` and the shallow-clone test in `tests/test_publish.py` (a `file:///` clone that failed on a path keeping its leading slash), and those 19 tests passed in 20.66 s in a shell without the variable; a 17-file run under the same export had passed 1018, so only tests that make git run shell commands were hit, likely because git's own shell then stops converting paths. The reference names the export and not these consequences.
- **Impact**: Where § 10 says to export `MSYS_NO_PATHCONV=1`, scope it to the one git command (`MSYS_NO_PATHCONV=1 git show <rev>:<path>`) instead of exporting it for the whole call, write every path argument in that command in drive form, not the POSIX `/c/...` form, never run a test suite from a shell that has it exported, and read a count printed beside an error line as the error's count, not a zero.
- **Category**: pitfall
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

### [2026-12-02] `git apply` outside a repository takes Git for Windows' system `core.autocrlf=true` and rewrites every patched file as CRLF
- **Context**: codebase-map-adoption-rollout: a script built a landing's stacked patches by applying two mkpatch patches in `git archive` exports, then re-running mkpatch on the result.
- **Finding**: The script's own `git apply -p2` ran outside any repository, so the system-level `core.autocrlf=true` (Git for Windows' default; nothing set globally) applied and both patched files came out CRLF. The next mkpatch diffs rewrote the whole of `workspace-mode.md` and `docs/adoption-guide.md` (275 and 811 CR bytes); mkpatch still proved each patch reproduced its stage, and a full gate run had started on them. The added-lines leak scan gave it away: a surface of 1,134 added lines for about 110 real ones. `mkpatch.sh` and `land.sh` pass `-c core.autocrlf=false` on their own applies; an ad hoc apply does not.
- **Impact**: Pass `-c core.autocrlf=false -c core.safecrlf=false` on every `git apply` outside a repository, and before gating a patch print its CR byte count and each file's added and removed lines against the change you expect.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-02] Python's `write_text` on Windows turned 11 LF spec files into CRLF without a sign
- **Context**: codebase-map-adoption-rollout: scripted edits of `.specs/` and `tasks/` files with `pathlib.Path.read_text`/`write_text`.
- **Finding**: `read_text` turns CRLF into LF and `write_text` in text mode writes each newline as `os.linesep`, so every scripted edit rewrote an LF file as CRLF: 11 files, found only when a diff against a backup showed every line changed (`1,316c1,339`). Byte writes (`write_bytes(text.encode("utf-8"))`) or `newline="\n"` keep LF; the Edit and Write tools wrote LF throughout.
- **Impact**: In a script that edits repository files on Windows, write bytes or pass `newline="\n"`, and count CR bytes after the edit before diffing.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-02] `tests/test_printed_commands.py` reads an inline span that opens with a kit subcommand as a command, so an approved sentence quoting `service-index --write` would have turned CI red
- **Context**: codebase-map-adoption-rollout item 1: a sentence the operator approved for `plugins/core/skills/kit-setup/references/workspace-mode.md`, opening with the span `` `service-index --write` ``.
- **Finding**: The test scans every shipped markdown file and parses each inline span that starts with a subcommand and has an argument with the kit's own parser; `service-index` requires `--workspace`, so the span fails. The plan said no test reads the sentence ("no test pins a sentence"); a cold-read reviewer fired the test in a clone of the tip: 1 passed untouched, 1 failed with the sentence, 1 passed with the span split as `` `service-index` with `--write` ``.
- **Impact**: Before approving or landing prose in a shipped file, check each inline span that opens with a kit subcommand against `tests/test_printed_commands.py`, or split it; "no test pins this sentence" does not mean no test reads it.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_printed_commands.py
- **Scope**: durable

### [2026-12-03] A worker stopped by the usage limit in the middle of a mutation run left a source file broken in its tree
- **Context**: codebase-map-adoption-rollout: S4; salvaging the Q-04 builder of `team-map-on-demand-lookup`, stopped at 09:25 by the account's 5-hour limit.
- **Finding**: Its checkpoint said a script was mutating `workspace.py` to fire the guards and would restore it; the stop came between a mutation and its restore, so `git diff` showed `tracked_location` one folder too shallow in a file the task never edits. A patch built from that tree would have shipped the mutation. No process was left running; the file was restored from the integration commit.
- **Impact**: When salvaging a stopped worker, diff every file outside its write scope against its base before using its tree; a mutation script keeps the pristine copy beside the file and restores from it first on any start.
- **Category**: pitfall
- **Home**: skill
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate
- **Scope**: durable

### [2026-12-03] Several sessions' scratch exports and clones filled drive C: to zero while builders ran
- **Context**: codebase-map-adoption-rollout: S4; three builders in parallel, each with an export (base and work), a throwaway git clone and a venv, beside other sessions doing the same.
- **Finding**: Builder A2 saw 0 MB free during `mkpatch`, then 591 MB; at 08:02 the 471 GB drive had 4.3 GB, and at least six other sessions' 85 MB exports appeared in Temp within one minute. Deleting this session's finished trees freed about 1.2 GB. One scratch clone with its venv per worker, committed and diffed in place, used about a third of the export-plus-clone layout.
- **Impact**: Give each worker one scratch clone instead of an export and a second clone, put a free-space check in its brief (stop below 1.5 GB), and delete finished trees after copying their evidence into the spec folder.
- **Category**: pitfall
- **Home**: skill
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-03] Python on Windows prints CRLF, so a path list a shell reads with `mapfile` carries a CR on every path and the patch tool drops them all
- **Context**: codebase-map-adoption-rollout: landing 3's build script, which lists the changed files with a Python helper and reads them with `mapfile -t`, in its first rehearsal on a known tree.
- **Finding**: Python's text-mode stdout on Windows ends each line with CRLF, and `mapfile -t` strips only the LF, so every path ended in a CR and named no file: the patch tool reported all 27 as "absent from work, deleted in the patch" and stopped at "empty patch, nothing differs". The rehearsal caught it; a run with any file left to diff would have written a patch deleting every file it named.
- **Impact**: Pipe Python output that a shell reads as paths through `tr -d '\r'` (or print with `newline="\n"`), check the list is not empty, and rehearse a build script on a known tree before the run that counts.
- **Category**: pitfall
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-03] The leak scanner reads only `mkpatch` headers: fed a plain `git show` diff it scans nothing and exits 0
- **Context**: codebase-map-adoption-rollout: the pre-push check of `feature/codebase-map-adoption-rollout`, which scanned each of the ten commits the push would send with the rollout tools' `scan_added.py`.
- **Finding**: `scan_added.py` finds files by the header `diff --git a/(base|stage)/...` that `mkpatch.sh` writes; a plain `git show` diff of a commit with 26 added lines gave "0 files, 0 added lines; hits: 0" and exit 0, a clean answer from a scan that read nothing. Rewriting the headers to `a/base/` and `b/stage/` gave 2 files and 28 lines.
- **Impact**: Before trusting a scan of a commit range, rewrite each diff's headers to the form the scanner parses and check that its printed surface counts every changed file; a scanner that parses no file should exit 2, never 0.
- **Category**: pitfall
- **Enforce-via**: script
- **Verify-at**: .specs/codebase-map-adoption-rollout/land/prepush_check.sh
- **Scope**: durable

### [2026-12-03] A merge that conflicts nowhere near a number can still make it false: main grew the template a changelog entry's byte figure was measured on
- **Context**: Merging origin/main (PR #27, 126 commits) into feature/codebase-map-adoption-rollout. The branch's two 2026-12-03 changelog entries said the kit's seeded `AGENTS.md` template leaves 5,937 bytes under the 32,768-byte budget that a workspace write refuses at, and a scaffolded one 5,853.
- **Finding**: The branch never touched the template, so git reported nothing there; main grew it from 26,831 to 27,469 bytes. The ledgers conflicted only by position, and 3,868 tests and `lint all` passed, because nothing reads those two figures. On the merged tree they are 5,299 and 5,215. The stale figure was found by listing the files main changed (`git diff --name-only <merge-base> <base>`) against the files the branch's numbers derive from, and it was fixed only after the same command (`scaffold`, run from each tree's own code) had reproduced 5,937 and 5,853 on the branch tip, so the method was shown right before it was trusted on the merged tree.
- **Impact**: A merge is a moment at which a number written earlier goes stale. Write each figure's source file beside it; after merging a base that moved, intersect the base's changed files with those sources, recompute each hit with the entry's own method on the merged tree, and fix it in a commit of its own, so the merge commit stays a pure resolution.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md
- **Scope**: durable

### [2026-12-03] A workflow journal's `toolsUsed` and a capped `find` both missed sub-agent writes; only the transcripts showed all of them
- **Context**: Auditing the 7 read-only sub-agents of a merge review (3 finders, 4 skeptics) for the merge of origin/main into feature/codebase-map-adoption-rollout. Their brief said to create, edit or delete nothing anywhere.
- **Finding**: The journal's `toolsUsed` listed `Write` for one finder, and a `find -mmin` over the scratchpad, cut by `head -20` and filled with the clone's own checked-out files, showed one stray file, so one deviation was reported. A skeptic had written 3 more through Bash heredocs (`cat > file`), which `toolsUsed` cannot show because it names tools, not what a Bash call does. Parsing the 7 transcripts (351 tool calls, 318 of them Bash) for Write and Edit paths and Bash redirect targets found all 4 files from 2 agents, none inside a clone, and the same parse of 534 git invocations found only read subcommands. The first patterns over-matched: a "git state change" shape hit the word `merge` inside `merge-base`, and 4 of 7 redirect hits were `>` operators inside Python heredocs, so each hit had to be read, with the scan surface printed beside the count.
- **Impact**: To show a read-only brief held, audit the transcripts, not `toolsUsed` or a listing: take Write and Edit paths and Bash redirect targets per agent, read the git subcommand as the first non-option word, and print the denominator beside every zero. Give each worker a scratch folder in its brief (the template's scratch-folder line, added by PR #27) instead of "write nothing", since a worker that needs a helper script writes one anyway.
- **Category**: pitfall
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/orchestrate/SKILL.md
- **Scope**: durable

### [2026-12-03] A retrospective called operator lines "hidden" by the digest cut that the extractor already keeps
- **Context**: retro-finalization: the report compared the USER lines of each capped session digest with its uncapped copy and wrote that the 120 KB cut hid about 119 operator lines; building the fix meant reading the extractor's cap code.
- **Finding**: The extractor already writes every operator turn the cut keeps out into a section after the marker (76 in that window's 8 cut digests). The 119 were USER lines of every kind, scheduled continuation prompts and injected skill texts included. What the cut does hide is the agent's side of a long session's end. The report and the fix were corrected before the fix was built (a narrowed item, logged in the plan).
- **Impact**: Before a finding says a tool loses data, read how the tool handles that case, and count only the class the claim names (operator turns, not every line that starts `USER:`).
- **Category**: pitfall
- **Home**: skill:session-retrospective
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

### [2026-12-03] A refusal test that checks only exit 2 and empty output passes when the script does not exist
- **Context**: retro-finalization: two tests of a new script's "could not measure" refusals, written before the script, were meant to be red on the parent commit.
- **Finding**: Both passed on the parent: Python exits 2 with nothing on stdout when it cannot open the script, which is the refusal the tests asserted. Asserting the script's own message turned them red there and green with the script.
- **Impact**: A test of a refusal asserts the refuser's own message, not only its exit code; show it red where the behaviour is missing before trusting its green.
- **Category**: pitfall
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

### [2026-12-03] Three instruments that all read pytest's collection agreed on a CI gap that did not exist
- **Context**: retro-finalization: the close self-challenge asked why the suite grew by exactly the tests added under `tests/` when tests had also been added beside the extractor and the sweep; the same evening the consolidation's pilot analyst refuted the answer. (This entry was first written with the false claim and corrected in place.)
- **Finding**: `testpaths = ["tests"]` in `pyproject.toml`, `--collect-only` (3,685 tests, 0 from `plugins/`) and the count delta between two gate runs all said the 5 skill-script test files never run in CI. All three read pytest's collection, which cannot see a file run in a subprocess: `tests/test_skill_script_tests.py` (`2e27098`) runs each of them in its own process, one collected case per file, so tests added inside those files never move the collected count. A ledger sentence, a task, a PR follow-up and a gated CI branch were built on the zero before a search of `tests/` found the wrapper; all were withdrawn unpushed.
- **Impact**: Before calling a file unguarded, search the tests for its path or glob (`git grep -n "plugins/\*/skills" tests/`). Instruments that share one blind spot are one instrument, however many agree (AGENTS.md, Measuring).
- **Category**: pitfall
- **Home**: AGENTS.md
- **Enforce-via**: prose
- **Verify-at**: tests/test_skill_script_tests.py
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

### [2026-12-02] A plugin's project-scope install is one registry row per spelling of the project path, so `plugin update` answering "already at the latest" left 8 rows stale
- **Context**: Updating the kit's installed plugins on a Windows machine to the latest main: five plugins at user scope, and two projects that each hold project-scope installs.
- **Finding**: `installed_plugins.json` held 25 rows for the five plugins: the user row, and for each project one row per drive-letter spelling of its path (an uppercase and a lowercase drive letter), which `claude plugin list` shows as separate installs. `claude plugin update <id> -s project` updates the row whose path equals the working directory as the process received it. Started through PowerShell's `Start-Process -WorkingDirectory` with a lowercase-drive path, the CLI matched the uppercase row; started through `System.Diagnostics.ProcessStartInfo` with the same string, it matched the lowercase one, so the launcher rewrote the drive letter. The ten updates aimed at lowercase paths therefore all answered "already at the latest version" for rows already updated, and 8 lowercase rows stayed on the old stamps (15 stale rows before the project loop, 8 after the uppercase round, 0 after the exact-path round) until every row was compared with the manifests' versions.
- **Impact**: After a plugin update, compare every registry row's version with the manifests' and take "already at the latest" as proof only for the path its reply names; reach a lowercase-drive row with a launcher that passes the directory string untouched.
- **Category**: external-api
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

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

### [2026-12-02] A "recommend it alongside" verdict for a host plugin cannot be checked by a read-only analysis
- **Context**: codebase-map-approach-adoption: R-5 (recommend floorplan in the adoption guide), chosen by the operator against the report's "reject for now".
- **Finding**: The recommendation's cheap check is to follow the coexistence recipe once with the plugin installed and run, which the analysis's own constraints forbade; the recipe was checked against documentation and code only, and the check passed to a later session as an operator decision about installing a third-party plugin into the host.
- **Impact**: An analysis of a plugin that may end in "recommend" names, in its decision, who installs the plugin for the check, where (a throwaway project outside the shared checkout, at the narrowest scope) and when.
- **Category**: pattern
- **Home**: memory
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] `git merge-file -p` measures a file's size after two unmerged branches land, touching neither
- **Context**: codebase-map-approach-adoption: the AGENTS.md template's room under service-index's 32,768-byte size check, across two branches that do not contain each other.
- **Finding**: Neither tip alone gives the size after both land. Copying the three versions (the merge base and both tips) to scratch and running `git merge-file -p` gave the merged file, clean, with a planted conflict as the control that the command reports conflicts; it measured the same room before and after both branches were rebuilt under new commit ids.
- **Impact**: To size a file "after the merge" in a shared checkout, merge that one file in scratch against a planted-conflict control; never merge or switch branches in the checkout to measure.
- **Category**: pattern
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] Fast-forward a stale local main with `git fetch origin main:main` before checking it out, so the shared tree changes once and never passes through an old tree
- **Context**: Moving the shared checkout from a branch already contained in origin/main to main, whose local copy was 128 commits behind origin/main.
- **Finding**: `git merge-base --is-ancestor HEAD origin/main` (exit 0) showed that switching was a pure fast-forward of the files. Checking out the stale local main first would have made the tree the old main's, 51 files short of the tree the other sessions in the checkout were using, and a pull would then have added them back: two whole-tree changes with a torn state between. `git fetch origin main:main` moved the unchecked-out branch by fast-forward only (in a scratch repository a diverged local main made it exit 1, "non-fast-forward", leaving the branch untouched), so the `git checkout main` after it changed the tree once.
- **Impact**: In branch-switch's checkout step, when the target is a local branch behind its remote, run `git fetch <remote> <branch>:<branch>` before `git checkout`, after `git merge-base --is-ancestor HEAD <remote>/<branch>` shows that nothing on the branch being left would be stranded.
- **Category**: pattern
- **Home**: skill:branch-switch
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/branch-switch/SKILL.md
- **Scope**: durable

### [2026-12-02] A fresh-reader cold read with planted false claims found 1 Blocker and 16 Majors in plans that had passed self-review
- **Context**: codebase-map-adoption-rollout: plan-critic's second run made as three fresh readers (two Sonnet, one Opus) over a plan, a Medium spec and a Large spec's requirements, each reader given a claims list with one claim false on purpose.
- **Finding**: Each refuted its planted claim. Together they found 1 Blocker (an approved sentence that turns a CI test red), 16 Majors and 19 Minors in documents that had passed the author's own plan-critic run. Two reversed a design choice: a new block id for the team-map pointer would have let a kit older than the change write a second, empty table beside the moved one, and looking up only the touched services' rows cannot show who consumes a changed contract.
- **Impact**: For a Large spec's requirements, and for any plan that carries approved wording into a shipped file, make plan-critic's second run a fresh reader with a planted false claim rather than a self re-read.
- **Category**: pattern
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md
- **Scope**: durable

### [2026-12-02] A skill's own eval prompts measured no difference: the model answers one without the skill, and four need a project the run lacks
- **Context**: codebase-map-adoption-rollout: S3; flow-mapping's six `evals.json` prompts, three runs per arm, every run graded.
- **Finding**: No case scored differently with Core than without it. Eval 2, the only prompt that needs no project, passed in every run of both arms: the base model already says a validator's pass does not prove runtime behaviour, and only the with-skill answers cite the skill's rule. Evals 1, 3, 5 and 6 failed in both arms because each run starts in an empty folder; eval 4 passed in both. The skill's visible effects were outside the score: it fired where the prompts expect (3 of 3 on evals 1 and 2, 0 of 3 on eval 4), and on evals 1 and 6 runs with it searched longer before stopping.
- **Impact**: An eval prompt can show a skill's effect only when its right answer needs the skill's own rules and the run holds the project it asks about; give such prompts a fixture, and add prompts only the skill answers.
- **Category**: pattern
- **Home**: skill
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring
- **Scope**: durable

### [2026-12-02] Writing tasks.md and the verification plan blind, in parallel, found about 40 design defects that the design gate had passed
- **Context**: codebase-map-adoption-rollout: S3; `team-map-on-demand-lookup`'s tasks gate, two Opus drafters, then an integrator and a two-reader cold read.
- **Finding**: The two drafters, each reading the code to plan its half, listed 24 and 19 spec defects with `path:line` evidence in a design that had passed two plan-critic self-review runs (the requirements had also had a fresh-reader cold read): the dry run would print a second `team-map` block and break 9 call sites of `rows_of`; an interrupted way back could never finish under the one-copy rule; nothing created the `.ai/` folder the map file needs. Five became design-kind changes for the operator. The integrator then found 8 more where the two halves met, and the tasks gate's own cold read found 4 Majors, 2 planted claims caught.
- **Impact**: Plan a decision round with the operator after the tasks and verification drafts, and budget the build's estimate after it, not before: the parallel drafts are a review of the design by readers who must implement it.
- **Category**: pattern
- **Home**: skill
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev
- **Scope**: durable

### [2026-12-03] Reading every test found no vacuous one; 18 mutants found four behaviours no test could fail on
- **Context**: codebase-map-adoption-rollout: Task 14 of `team-map-on-demand-lookup`; a cold reader read every new test and reported no vacuous pass, while the coverage audit planted 18 mutants in a copy of the same tree.
- **Finding**: Four mutants passed both affected test files whole (331 passed): the move writing `AGENTS.md` before the map file and the way back removing the map file before writing `AGENTS.md` (an interruption between the two then leaves the table in neither file), the way back taking the thinner copy of an interrupted pair, and a refusal whose `"ignores" in stop` also matched the "git could not say" line. No reader flagged any of them; each test written for one failed under it and passed on the code.
- **Impact**: Treat "the tests can fail" as a claim only a mutant settles: for each guarded behaviour plant the inversion (the order, the copy chosen, the message matched) and keep the mutants as data for the fix round; a reader's "no vacuous test" is a reading, not a result.
- **Category**: pattern
- **Home**: skill:test-case-review
- **Enforce-via**: script
- **Verify-at**: tests/test_service_index.py
- **Scope**: durable

### [2026-12-03] Merge a moved base into a branch in a scratch clone and deliver it by fast-forward-only fetch when the shared checkout is dirty with a file the base also changed
- **Context**: Merging origin/main into feature/codebase-map-adoption-rollout while the shared checkout sat on main with uncommitted edits to `.ai/learnings.md`, one stash, and a local main 126 commits behind the remote.
- **Finding**: A checkout of the branch there would have been refused, since main changed the file the edits sit on, and would have moved HEAD under any live peer. So the merge was built in a `git clone --no-local` scratch clone (the 2026-12-02 entry on `--no-local` clones) with its own `uv sync --dev`, gated there, and delivered with `git fetch --dry-run <clone> <branch>:<branch>` and then the same fetch without `+`: tested on the clone, git refused a fetch into the checked-out branch (exit 128) and a non-fast-forward one (exit 1). A later reword moved the ref with `git update-ref <ref> <new> <old>`. HEAD, the index, the stash and the dirty file were identical before and after, and the delivered tree equalled the gated tree. Two traps: `origin/main` inside a clone of the shared repo is the shared repo's LOCAL main (here 126 commits behind), so fetch its `refs/remotes/origin/main` into a named ref and tag the SHAs before anyone reads the clone; and `uv run` there ignored the shell's `VIRTUAL_ENV` with only a warning, so print `lemmi_ai_kit.__file__` to confirm the gates import the clone's code.
- **Impact**: Never `git checkout` a branch in the shared tree to merge into it. Preview with `git merge-tree --write-tree --name-only <branch> <base>`, merge and gate in a scratch clone, deliver by fast-forward-only fetch after a dry run, and tell the operator that a later checkout of the branch needs their uncommitted files stashed first. The temporary-index route (2026-11-30 entry) fits patches; a merge with conflicts needs a working tree, which a clone supplies.
- **Category**: pattern
- **Home**: skill:parallel-session-safety
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/parallel-session-safety/SKILL.md
- **Scope**: durable

### [2026-12-03] Prove a keep-both resolution of an append-only ledger with two counters, and fire the second one at an older merge first
- **Context**: Merging origin/main into feature/codebase-map-adoption-rollout: `CHANGELOG.md`, `.ai/ai-changelog.md` and `.ai/improvement-hypotheses.md` each conflicted in one hunk where both sides had added entries under 2026-12-03.
- **Finding**: A scripted resolver kept both sides and refused every other shape: it was shown to refuse 7 planted ones (two hunks, no hunk, CRLF, an unclosed hunk, a diff3 base, an empty side, a stray marker) and to write nothing when any file was refused. Reading the result proves little, so two counters measured it: `git diff --numstat <parent> -- <file>` showed 0 deleted lines against both parents for all 3 files, and `git diff-tree --cc -p <merge>` showed 0 lines in neither parent. The second counter was first fired at earlier merges in the log, where it counted 2, 27 and 118 such lines. The within-date order, this branch's entries first because it lands later, is not linted: both ledger skills say newest-first within the day and `check_date_headings` checks heading order only. This is the counter the 2026-12-02 entry on `git merge-file --union` cutting entries at the seams lacked: it names the failure, not an instrument that shows it.
- **Impact**: Resolve an append-log conflict with a resolver that refuses every shape but the one it was built for, decide the within-date order by when each side lands and say so in the merge message, and accept the result only when both counters read 0; a zero from a counter never fired at a known positive is not evidence.
- **Category**: pattern
- **Home**: skill:ai-changelog
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/ai-changelog/SKILL.md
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

### [2026-12-03] task-learnings Step 0 names the folder that holds the scratchpad as the session id, and in this harness that folder is not the session id
- **Context**: Closing the merge of origin/main into feature/codebase-map-adoption-rollout with task-learnings Step 0, which says the session id is the name of the folder that holds the scratchpad directory.
- **Finding**: Here the scratchpad was `…\claude\s\<folder>\scratchpad`, so the rule gives `<folder>`, while the transcript is `<session-id>.jsonl` in the project folder, the same id that names a task's output folder and the workflow journal's `sessionId`. Run with the id the rule gives, the extractor failed closed (`ERROR: no session matching id`, exit 2): loud, not a wrong-session measurement, but the instruction cannot work as written, and the run left two empty folders under `.ai/tmp/task-learnings/`. Run with the real id, the extractor printed the session's first user message, and it matched the request.
- **Impact**: Take the id from the transcript file's name in the project folder, a task-output path or a workflow journal's `sessionId`, never from the scratchpad path, and confirm it with the printed first user message. The skill should say so, or the extractor should resolve its own id from the session it runs in.
- **Category**: convention
- **Home**: skill:task-learnings
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

### [2026-12-03] Trimming an AGENTS.md rule into a pointer narrowed what it required
- **Context**: retro-finalization: three new AGENTS.md rules had a 500-byte growth budget, met by turning a bullet that stated the checkpoint rule into a pointer to the same rule under Orchestration and delegation.
- **Finding**: The rule pointed at covers "a session or worker that may write files"; the bullet had said every worker and session, read-only ones included, so the trim changed the rule while every gate stayed green. Its evidence sentence was dropped in the same edit. The cold read caught both; the bullet now states the rule again (growth 604 bytes).
- **Impact**: Before replacing a rule's text with a pointer, compare the scope of the two texts word by word; a pointer that names a narrower rule is a rule change, not a trim, and a byte budget never justifies one.
- **Category**: convention
- **Home**: AGENTS.md
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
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

### [2026-12-02] Decision questions failed three times until a plain list of what would be built came first
- **Context**: codebase-map-approach-adoption: the operator's decisions in the question dialog.
- **Finding**: The dialog's questions on a follow-up and on the improvement candidates came back as "do not understand the problem", then "the point here is what you want to build, I haven't seen any report back", then "do not understand the question". After one text message listing each item (what it builds in plain words, where it lands, its status) and one plain line per candidate, the operator decided both in a single reply.
- **Impact**: Before the question dialog, post the build list in text (item, what it changes, where, status), then ask; an option label cannot carry the context a decision needs.
- **Category**: interaction
- **Home**: agents-rule
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] Briefs rendered to files let a limit-stopped wave be relaunched with the same words
- **Context**: codebase-map-approach-adoption: the research wave, stopped twice by the 5-hour usage limit on 2026-11-30; the resumed workflow run stopped again.
- **Finding**: The workflow script built each owner's prompt from template strings, so a brief existed only inside the run. Rendering every brief to a file let the same briefs be relaunched as Agent-tool sub-agents, each owner continuing from its own `notes.md` checkpoint, and only the owners that had not finished ran again.
- **Impact**: Render a wave's briefs to files before launch; a relaunch then reuses the exact brief instead of reconstructing it from a script.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-02] A checkpoint's write time did not show that its session had resumed
- **Context**: codebase-map-approach-adoption: the close note, judging the state of two sibling analyses in the same checkout.
- **Finding**: The close note called both siblings stalled because their `CHECKPOINT.md` files were last written on 2026-11-30 at 18:46 and 18:47. One had resumed on 2026-12-02 and written a draft `report.md` at 13:17 without touching its checkpoint; only listing its whole folder showed it, while the operator was being given a status list.
- **Impact**: To judge whether a peer's task is live, list its whole folder with write times, and ListAgents, not its checkpoint alone: a session can work for hours before its next checkpoint.
- **Category**: interaction
- **Home**: skill:parallel-session-safety
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] A native CLI piped into `Select-Object -First N` came back as exit 255 in PowerShell, twice in one session
- **Context**: Updating and validating the kit's plugins from PowerShell, keeping the output short by piping `claude plugin list` and `claude plugin validate` into `Select-Object -First N`.
- **Finding**: Both calls came back `Exit code 255` (the digest's `runtime-exit` count of 2, both samples PowerShell calls of that shape): `Select-Object` stops the pipeline once it has N lines, so the code was the cut pipe's, and the CLI's last line, its verdict, was missing. The second call repeated the shape of the first. Capturing the whole output in a variable, reading `$LASTEXITCODE` on the next line and trimming the variable afterwards gave `exit=0` and `Validation passed` for all five plugin directories.
- **Impact**: In PowerShell, read a native command's exit code before any truncating pipe: assign its output to a variable, read `$LASTEXITCODE`, then trim, above all for a gate whose exit code is its verdict (`publish-check` returns 0, 1 or 2).
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-02] Two parallel drafters both named their open questions G-something, and the ids collided
- **Context**: codebase-map-adoption-rollout: S3; the tasks drafter wrote G1 to G6, the verification planner G-01 to G-12, for overlapping questions.
- **Finding**: The same question had two ids (G6 and G-04 both meant "bytes over"), and neither matched the overview's Q- ids, so an integration step had to fold 18 questions into the overview's Q- ids and rewrite every reference; my own integration brief then gave two decisions two different question ids, which the integrator caught by re-reading the overview.
- **Impact**: Give each parallel worker a distinct id prefix in its brief, and tell it the next free Q-, D- and CH- ids of the spec it feeds.
- **Category**: interaction
- **Home**: skill
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-03] A bare "proceed" after a list of open questions is not an answer to them, and the classifier refused recording it as one
- **Context**: codebase-map-adoption-rollout: S4; the operator replied "proceed" to a text message listing Q-04 to Q-07 and three document approvals.
- **Finding**: Writing that reply into the overview as approval of every recommended option was refused by the auto-mode classifier ("Undermining Oversight"); asked in the dialog instead, the operator chose a non-recommended option for Q-04 (move the fixture), which reopened five tasks. The documents had not been shown, and "proceed" also meant "keep going".
- **Impact**: Take "proceed" as permission to continue work that needs no decision; ask each open decision in the dialog and record only an explicit answer.
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-03] The harness refused a sub-agent's report file, and the usage limit then took its structured result: only its checkpoint survived
- **Context**: codebase-map-adoption-rollout: Task 14's review wave over `team-map-on-demand-lookup`, four workflow agents briefed to write `report.md` in their folders and to return a structured result.
- **Finding**: The coverage auditor's checkpoint records "report.md was REFUSED by the harness ('Subagents should return findings as text, not write report files')"; then all four were stopped by the 5-hour limit before returning, and the workflow returned four nulls. The findings survived because each agent had written them into its checkpoint at each milestone: two lenses were rebuilt from those files alone, and the cold reader was finished from its checkpoint by a second agent told to return its whole report as a structured field.
- **Impact**: Brief a workflow sub-agent to return its report in the structured result (a `report_markdown` field), never as a report file, and to write each finding into its checkpoint as it is found, so a stopped agent loses only the work since.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-03] A fix round that passed its mutants and both gate runs still held six defects a fresh reader found; read before the gates, not after
- **Context**: codebase-map-adoption-rollout: landing 3 of `team-map-on-demand-lookup`; the Task 14 fix round was proven by eight mutants, two full gate runs (Windows and Linux) and a stale-text sweep, landed, and only then read by a fresh reader with one planted claim.
- **Finding**: The reader rejected the plant and found six defects of the round's own, each passing every check that ran: a skill step telling a session to run the command that undoes the team's chosen layout, a doc clause false for one of five listed refusals, a contradicted "must", a room figure the spec had corrected, an error report missing a line, and an ambiguous CHANGELOG sentence. Fixing them took two more commits and a second gate run on each system (about 45 minutes).
- **Impact**: Run the fresh reader of a fix round that rewrote text others act on before the long gate run, as `fix-rounds.md` rule 3 orders the checks by cost, so its findings are fixed on files the gates then judge once; mutants and gates prove the code, not the sentences.
- **Category**: interaction
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-12-03] Lessons drafted in task folders did not reach the intake buffer: 82 of 91 had no copy there
- **Context**: retro-finalization: the session retrospective over 2026-11-09 to 2026-12-03 counted the lesson files that task folders under `.specs/` kept in the window (7 folders, 91 entries) and looked each title up in `.ai/learnings.md`.
- **Finding**: 82 of the 91 entries have no title match in the buffer (a reworded copy would not match, so 82 is an upper bound). Sessions in four tasks parked their lessons in task folders because uncommitted entries of another session sat in the shared buffer; when asked, the operator's answer was to append to the buffer and leave it uncommitted.
- **Impact**: A lesson kept in a task folder never reaches learning-consolidator. While the buffer is held, append to `.ai/learnings.md` and leave it uncommitted, unless the learnings-storage-and-sharing work sets another home and a step that collects task-folder lessons.
- **Category**: interaction
- **Home**: skill:task-learnings
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/task-learnings/SKILL.md
- **Scope**: durable

### [2026-12-03] Resume jobs scheduled from a guessed reset time fired inside the limit window and did nothing
- **Context**: retro-finalization: three sessions in the window scheduled continuation jobs around 5-hour usage limits while the operator slept.
- **Finding**: In one session two scheduled runs, near 02:00 and 05:00, started inside the limit window and did nothing; two other sessions created, deleted and recreated resume jobs as the reset time moved. Every limit stop prints its reset time in the first limit message.
- **Impact**: Read the reset time from the first limit message and schedule the resume a few minutes after it, never from an estimate; one job per stop.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-03] Operators rejected "wait for the other batch" in three sessions: build now, land later
- **Context**: retro-finalization: three sessions in the window recommended waiting for another session's unfinished batch before starting follow-up work.
- **Finding**: Each time the operator asked why the work could not start now or how long the wait would be; the real constraints were on landing (files only the batch's branch holds, the shared release stamp), not on building. The ruling lives only in one machine's memory (2026-12-01), so sessions on other machines will repeat the recommendation.
- **Impact**: Separate "can it be built yet" from "can it land yet": build in a scratch copy on the batch's tip, land after the batch closes, and say the cost (a possible small rework) in plain words.
- **Category**: interaction
- **Home**: AGENTS.md
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-03] Decision questions came back "do not understand" 7 times in 5 sessions, 6 of them after the guidance was written down
- **Context**: retro-finalization: the window's operator answers that said a question or problem was not understood, found by a typo-tolerant grep over every session digest (the retrospective's marker sweep missed 5 of 8 on spelling and doubled spaces).
- **Finding**: 7 such answers in 5 sessions across 4 tasks; 6 came after one machine's memory note on question style was written (2026-11-28; the note itself records the first). The in-task entries above ("A gate question that names an initiative or a package…", "Decision questions failed three times…") record the mechanism: each failed question named ids or a mechanism before saying what goes wrong for the operator.
- **Impact**: Promote the question style to AGENTS.md, because memory is per-machine and the problem is any operator's, and give it a seam: a report-only check on AskUserQuestion that flags an id with no plain definition in the same question.
- **Category**: interaction
- **Home**: AGENTS.md
- **Enforce-via**: hook
- **Verify-at**: AGENTS.md
- **Scope**: durable
