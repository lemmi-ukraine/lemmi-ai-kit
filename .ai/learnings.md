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

## Pattern Discoveries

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
- **Finding**: All four verifiers stopped at the 5-hour usage limit (the session's sub-agent block: environment, usage-limit 4, of 26 sub-agents walked) while the four finders' results survived, so the main thread re-checked every finding by hand before fixing any. orchestrate's `limit-recovery.md` already says to reserve the verification budget first and run verifiers in sub-waves; the session had not loaded it. It recurred on 2026-11-29, at the start of the follow-up: two workflows were launched together (four builders, and a describe-then-verify wave paced as a one-group pilot then chunks of three) with no usage reading taken, and 8 describe agents of the second wave stopped at the 5-hour limit while the builders and the pilot's verifier finished. Across the session the sub-agent block counts usage-limit stops for 12 of 47 sub-agents walked.
- **Impact**: When one wave both finds and verifies and no usage reading exists, start it only with the window the verification needs still free, or have each finder verify its own top findings, so the half a limit cuts is never the only check; say in the report when findings were re-checked by hand. Size workflows that run at the same time together, per model, not each on its own: a pilot paces a wave but measures nothing unless a usage reading is taken before and after it.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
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

