## Common Pitfalls

### [2026-12-23] A count of citations of a file name is no count of paths both trees hold: run the new check over the evidence before the evidence is quoted for it
- **Context**: plan-citation-tree-choice: the plan justified a new count line of the practice-fit catalogue checker (plan citations of a path both trees hold) with a grep that counted citations of `AGENTS.md` in five evaluation plans, 28, 25, 21, 16 and 14, and the public CHANGELOG entry repeated them as citations of paths both trees hold.
- **Finding**: Two of the five sources hold no `AGENTS.md` at the root, so 21 and 14 of those citations could mean one tree only, and the built checker counts 0 there. The plan, two plan reviews and the build carried the sentence; the patch reviewer found it by running the new checker over the same five plans, and it was the review's only Major.
- **Impact**: When a change adds a check and its reason rests on a measurement, run the built check over the same evidence before the number goes into a public entry, and state what the earlier instrument counted (a name) beside what the sentence claims (a property).
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S046
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py (held_by_every_tree)
- **Scope**: durable

### [2026-12-23] Two branches that each add a CHANGELOG entry at one place share their last line outside the conflict, so keeping both sides leaves one entry without its Adopter action
- **Context**: plan-citation-tree-choice, the patch review: a trial merge with another branch whose entry also stands first under the same date.
- **Finding**: Git reports the conflict only over the lines that differ and keeps the identical closing line, `- **Adopter action:** none`, once, below it. Deleting the markers keeps both entries and one such line, and the first entry lacks its field. Reproduced on two synthetic files with `git merge-file -p`: 3 entries, 2 Adopter action lines. In the real merge `tests/test_changelog_adopter_action.py` went red, so the suite catches it, but no conflict marker shows it.
- **Impact**: After resolving a `CHANGELOG.md` conflict by keeping both entries, give the first one its own `Adopter action` line and a blank line before the next heading, then run `tests/test_changelog_adopter_action.py`; expect the same shape in any file whose entries end with one fixed line.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_changelog_adopter_action.py
- **Scope**: durable

### [2026-12-23] On a disk that ignores letter case, a probe for a difference in case lands in the fixture's own folder when the fixture holds that name
- **Context**: plan-citation-tree-choice, the read of the fix round: a probe wrote `Docs/a.md` into one tree and `docs/a.md` into the other to see whether the catalogue checker still counts a path one tree writes in another case.
- **Finding**: The source fixture already held `docs/`, so on this disk the file went into that folder, both trees wrote the path alike, and the count read 1, which looked like a defect. With `Guides/`, a name neither tree held, it read 0. The probes that changed a folder's mode had the same collision and were repeated too.
- **Impact**: Give a letter-case or file-mode probe a folder name the fixture does not hold in any case, and list the tree after the write to confirm the spelling on disk before reading the result.
- **Category**: pitfall
- **Entity**: LAK-S046, cc:Bash
- **Home**: comment:plugins/prior-art/skills/practice-fit/scripts/test_check_catalogue.py:pc_trees
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/test_check_catalogue.py (test_a_citation_only_one_tree_or_the_plans_folder_can_mean_is_not_counted)
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] A sentence that says what a reader does who cannot decide needs its condition in the sentence; a limit kept in the ruling does not ship
- **Context**: plan-citation-tree-choice, fix round 1 of plan-critic's Step 2.9: a review found that nothing said what to do with a citation whose tree the document does not name, and the ruling limited the answer to a reader who cannot apply "the tree it means".
- **Finding**: The shipped sentence read "A citation whose tree the document does not say is a finding too", without the limit. Read to the letter, every bare citation of a file only one tree holds became a Major again, the false finding the change was made to remove. The next reader showed it with a two-line plan and two readings; the fix put the condition into the sentence ("of a path both trees hold, whose tree the document does not say").
- **Impact**: Before a ruling's wording is applied, read the shipped sentence alone against the smallest input outside its intended case; when the limit stands only in the ruling or the plan, move it into the sentence.
- **Category**: pattern
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md "Step 2.9"
- **Scope**: durable
