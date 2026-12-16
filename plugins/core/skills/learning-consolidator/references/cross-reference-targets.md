# Cross-Reference Targets — Files to Update After Promotions

When the learning-consolidator promotes entries to rules, skills, or conventions, multiple
files across the project may need corresponding updates. This reference maps each promotion
target to its dependent files.

> **A sample.** The files below are one project's layout: its README paths and its onboarding
> docs. The project's own AGENTS.md names its homes and replaces this map; copy the shape, not
> the paths.

## When a Rule is Added to AGENTS.md

This sample keeps no file to check here; the project's AGENTS.md names any.

## When a Skill is Created or Updated

| Action | Files to update |
|--------|----------------|
| New skill created | `CLAUDE.md` → appropriate Skills section |
| Skill description/triggers changed | Verify no stale references in other skills' descriptions |

## When a Learning is Promoted to a README or Code Comment

| Action | Files to check/update |
|--------|----------------------|
| Feature README updated/created (`backend/app/features/<feature>/README.md`) | Matching `docs/onboarding/` feature doc — AGENTS.md requires feature READMEs and onboarding docs stay in sync |
| Core-module README updated/created (`backend/app/core/<module>/README.md`) | — (leaf home; discovered by path convention per AGENTS.md § Learnings system) |
| Code comment added | — (leaf artifact; no cross-references) |

## When a Convention is Updated

| Convention type | Files to check |
|----------------|---------------|
| Language coding convention | Installed language-conventions skill |
| Architecture convention | Installed architecture-patterns skill |
| Testing convention | Installed testing-conventions skill |
| **Pipeline-skill edit** (`ai-changelog`, `ai-improvement-tracker`, `hypothesis-validator`, `learning-consolidator` and its `scripts/`, `session-retrospective`, `task-learnings`) | **The edit reaches only the skills directory it is made in.** If the project keeps copies of these skills anywhere else, nothing signals the drift. **Locate them first** (`find . -type d -name learning-consolidator`), then establish which regime each copy is in, because the two behave oppositely: a **content fork** holds its own body and must be diffed against mainline before you trust it; a **pointer shim** (~20 lines whose body says *read the canonical SKILL.md*) is drift-immune by construction and needs no action, though its frontmatter `description` and any adaptation list can still go stale when a skill's description or argument contract changes. Tell the two apart before assuming either: `head -8 <path>/SKILL.md` — a shim opens with a read instruction, a fork opens with content. Then state in the change record which copies the edit reached. |

## Editor files a project keeps

Create no editor-specific rule file (`.cursor/rules/`, `.kiro/steering/`, or another editor's
folder). Cursor and Kiro both read AGENTS.md (their rules and steering pages, read 2026-12-16),
so such a file is a second copy of a rule, and a second copy drifts: the 2026-06-23
redistribution changed how learnings are consulted, updated `.cursor/rules/code-quality.md` and
the Kiro steering, and missed `.cursor/rules/learnings.md` although this map then listed it.
Where the project's AGENTS.md names an editor file as a home and the file exists, update it, and
keep what you add a pointer of one or two lines to the skill or rule, never a summary. This is
the rule of PROMOTE_TO_SKILL's execution step 5 in `consolidation-actions.md`: change both together.

Besides that history, this skill names `.cursor/` and `.kiro/` paths only to read, never to
create: Step 2's coverage check in SKILL.md greps `.cursor/rules/*.md` and `.kiro/steering/*.md`,
and `scripts/drain_audit.py` counts those folders among its default homes, as the Drain Landing
Audit in `consolidation-actions.md` says. An older project may still hold such files, and a lesson
already written there is covered, not lost.

## Verification Checklist

After completing all cross-reference updates:

- [ ] Every new skill is listed in CLAUDE.md, or its paste-ready line is on the operator's by-hand list
- [ ] No stale file paths or skill names remain in any updated file
