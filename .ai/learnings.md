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

## Interaction & Workflow Friction

### [2026-12-11] Four blind runs on one patch each found a defect that no saved old review of it names
- **Context**: effort-proportional-to-risk: the same replay; all four blind runs reported a `<!--` inside inline code that blanks every line up to the next `-->`, so a dead citation passes.
- **Finding**: `cite-check` blanks HTML comments with a regex over the whole text and ignores code spans; a known-positive run on the current checkout still shows the dead citation unread (exit 2, "NOT MEASURED", where the same line without the code spans fails). None of the three saved old review files contains the string `<!--`. The old pipeline's known set is therefore not the whole set of Major+ defects.
- **Impact**: Read a recall figure against a known set as a lower bound on what a pipeline misses, and keep independent readers where the patch is large: each new reader found defects the others and the old reviews did not. Report the defect to its owner (cite-check, a lemmi-ai-kit session): this task did not touch the code.
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable

