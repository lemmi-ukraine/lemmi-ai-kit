## Common Pitfalls

### [2026-12-16] A skill that stops maintaining a home but still reads it as coverage lets a stale file archive a lesson
- **Context**: retire-editor-rule-mirrors, review 2 (M2) on Q-01: after the layer, learning-consolidator no longer creates, updates or checks a `.cursor/rules` or `.kiro/steering` file that the project's AGENTS.md does not name (Phase 6 greps only the homes AGENTS.md names), yet Step 2's coverage check still greps both folders, and a match that holds the entry's specifics archives the entry as fully covered.
- **Finding**: Retiring a write or check duty and keeping the read duty turns every file the skill no longer maintains into coverage that can only go stale. The plan listed the readers it kept (Step 2's two rows, `drain_audit.py`'s globs) as "places to read, never to create" and did not ask whether an unmaintained file should still count. One review round (1 Minor and an open question) was spent finding it.
- **Impact**: When a change stops a skill writing to or checking a home, list every reader of that home in the same change (coverage checks, audit globs, verification tables) and decide for each whether a file nobody maintains still counts. If that decision is out of scope, log it as an open question with the readers named, as Q-01 does here.
- **Category**: pitfall
- **Entity**: LAK-S007
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/learning-consolidator/SKILL.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-16] A rule kept in two files needs a pointer to the other copy in each, or an edit that starts at the silent copy never finds the other
- **Context**: retire-editor-rule-mirrors: the editor-file rule sits in PROMOTE_TO_SKILL's execution step 5 (`consolidation-actions.md`) and in the "Editor files a project keeps" section of `cross-reference-targets.md`, because PROMOTE_TO_RULE reaches only the second file. Fix round 1 made the section say "change both together"; review 2 found that execution step 5 did not name the section, so the guard pointed one way only. Fixed in the close step with one sentence.
- **Finding**: A "change both together" note protects only the copy that carries it. A maintainer who opens the other copy sees a complete rule and no hint of its twin, which is the drift the duplication was meant to survive.
- **Impact**: When a change duplicates rule text across files, write the pointer in both copies in the same commit, and check it with `git grep -n <other file's name>` in each file. Where the two copies are meant to stay word for word, a test that compares them is allowed by the Testing model ("compares two copies of one fact").
- **Category**: convention
- **Entity**: LAK-S007
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/learning-consolidator/references/cross-reference-targets.md
- **Scope**: durable

### [2026-12-16] A CHANGELOG entry whose Upgrading line describes a step must name that step in its Adopter action field, not "none"
- **Context**: retire-editor-rule-mirrors, review 2 (M1): the entry's Upgrading line said an existing editor file is kept current only where AGENTS.md names it, while its Adopter action field (added for the check on `feature/changelog-adopter-action`, defined there as "none, or the one step an adopter takes") said "none".
- **Finding**: The adopter-action check reads structure only: one field line whose value is neither empty nor a placeholder. It passes "none" beside an Upgrading line that asks something of the adopter, so the contradiction reaches review with the suite green.
- **Impact**: Write the Adopter action field after the Upgrading line and read the two together: if the Upgrading line describes a conditional or optional step, the field names it ("none; to keep X, do Y"). A reviewer checks every entry that carries both lines.
- **Category**: convention
- **Entity**: none
- **Enforce-via**: prose
- **Verify-at**: CHANGELOG.md
- **Scope**: durable
