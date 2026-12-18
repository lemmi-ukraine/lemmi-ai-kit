## Common Pitfalls

### [2026-12-18] A landing note drafted before a follow-up commit described the code as it was before that commit
- **Context**: open-items-closeout: the review helper's sync note in `docs/upstream-sync.toml` was drafted in the builder's notes at the first patch and committed in the records commit, after a follow-up commit had changed the helper again (it now names the three largest ignored folders, counts a nested function for the outer one, and its checklist line asks for a hand search only when the count holds more than virtual environments, packages and caches).
- **Finding**: `CHANGELOG.md` and `.ai/ai-changelog.md` were rewritten for the follow-up; the sync note was not, so it missed both new behaviours and gave the checklist's earlier trigger ("counts any file"). No gate reads the prose of a note: `lint changelog` checks entry shape only, and the sync-record tests check that a note exists. The note is what the next upstream sync re-applies from.
- **Impact**: When a follow-up commit lands after a patch's landing drafts, re-derive every landing record from the final diff after the last code commit, the sync note included, and diff each sentence against the code it names; carrying a draft from a patch's notes into a record is a prediction, not a description.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Repeats**: .ai/learnings/learnings-retro-and-drain.md: A drain's changelog entry written before its last removals, decisions and reviews was false on six counts at the tip, and the public changelog had no entry at all
- **Enforce-via**: prose
- **Verify-at**: docs/upstream-sync.toml
- **Scope**: durable

## Pattern Discoveries

### [2026-12-18] A shared parsing rule's change is bounded by replaying old and new over the tracked corpus, since a reader search by name cannot see it
- **Context**: open-items-closeout: `FENCE_LINE_RE` in `spec_tables.py` changed so that a backtick line with a later backtick is a code span, not a fence. Step 0's helper reported "no reader outside the changed set" for it, while 13 shipped modules read fences through `spec_tables` functions.
- **Finding**: Dependents found by name miss a rule that other code reaches through helper functions. Matching the old and the new pattern against every line of the 366 tracked Markdown files took seconds and showed 0 lines read differently, with a planted line that flips as the control. That bounded the change for this repository; it says nothing about adopters' documents.
- **Impact**: When a change edits a pattern, table or constant that helpers apply everywhere, run the old and the new form over the tracked files it applies to, print the count of lines that differ with the denominator, and fire it at a planted line first; record the reader modules as checked by the replay, not as unaffected.
- **Category**: pattern
- **Entity**: LAK-S006, LAK-C004
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/spec_tables.py:FENCE_LINE_RE
- **Scope**: durable
