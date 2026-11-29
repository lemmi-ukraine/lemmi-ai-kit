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
