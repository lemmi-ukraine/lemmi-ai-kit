## Common Pitfalls

### [2026-12-23] A rate per item taken from one long run hides the list's other parts, so work the estimate out for the shortest input too
- **Context**: run-budget-sizing: the token share of prior-art-review's claim checker at quick depth, planned as the pilot's row count times 2.5k from the one quick run measured (84 rows, 93 claims).
- **Finding**: The quick claims list also takes one source citation of each row, the counts and a planted claim, and samples the citations only once the list passes about 45 claims. One claim a row therefore holds for a long area file only: 20 rows make a list of about 46 claims, and the formula gave half of what they need, less than the flat figure it replaced. The second plan review had seen it and left it as an observation; the patch review raised it as a finding, and the text took a lower bound (at least 0.11M).
- **Impact**: Before an estimate ships as "count times rate", read the rule that fills the list, work the formula out for the smallest and the largest input the rule allows, and give it a lower bound where the list has a part that does not grow with the count.
- **Category**: pitfall
- **Entity**: LAK-S044, LAK-S013
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md section "The budget"
- **Scope**: durable

### [2026-12-23] A measured ratio beside a rule whose figures are in another unit reads as an instruction with no factor, and converting it to one unit does not help
- **Context**: run-budget-sizing: the sentence that tells a run's coordinator that its own reading comes on top of the sub-agents' estimates.
- **Finding**: The first wording gave the ratio and said to count it too. The first plan review noted that the ratio was of cache-read tokens and the estimate of context sizes, and the ratio was restated in one unit. The second review showed the sentence still named no factor and the checkpoint's table had no place to write one, so two coordinators would have stopped a run at different points and nobody could tell afterwards which had counted it. It ships as a disclosure: the two ratios, and that neither the estimates nor the check include them.
- **Impact**: Beside a rule, either state the factor, its unit and where the result is written, or say that the rule leaves the quantity out. A sentence that asks the reader to "take it into account" is a change of the rule that nobody approved.
- **Category**: pitfall
- **Entity**: LAK-S044, LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md section "The budget"
- **Scope**: durable

### [2026-12-23] A script that re-derives a text's figures passes the wrong words around them
- **Context**: run-budget-sizing: the plan shipped a script that recomputed every figure from the runs' own files, with a planted wrong cell as its control.
- **Finding**: The script held 0.349 and 0.509 against the measurements and was green, while the README text to be copied word for word said "a third and a half of", which reads as five sixths. The approved form was "a third to a half". Only a reader who compared the phrase with the two numbers found it.
- **Impact**: After a figure check passes, read each phrase that carries a figure and write out the number it states, above all a fraction in words, a range and "times"; name those phrases in the reviewer's brief, because no script reads them.
- **Category**: pitfall
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/README.md section "Three uses"
- **Scope**: durable

### [2026-12-23] Two tasks whose edits touch neighbouring lines pass a check that each old text is found once, and still conflict when built apart
- **Context**: run-budget-sizing: two planned tasks each rewrote one of two bullets that stand directly under each other in the Prior Art pack's README.
- **Finding**: Replacing by quoted text finds each old text once in either order, so the anchor check called the tasks independent. Git joins changes with no unchanged line between them into one hunk: `git merge-file -p ours base theirs` on the two versions exits 1 with a conflict, and exits 0 once one unchanged line stands between them (both run again on a four-line file at this task's close).
- **Impact**: For tasks that may be built on separate branches, test each pair on a shared file with `git merge-file -p` on its three versions, beside the anchor check. When the pair conflicts, write the order into both plans and let the later builder's first check require the earlier task's text in its base.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S037
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/README.md section "Known limits"
- **Scope**: durable

### [2026-12-23] The tests that read a skill's reference can stand beside another skill's scripts, where neither a search of `tests/` nor `-m whole_surface` reaches them
- **Context**: run-budget-sizing: the builder's list of checks after an edit to prior-art-review's `references/run-protocol.md`.
- **Finding**: `git grep -l -F run-protocol.md -- 'tests/*.py'` prints nothing, while the same search over `plugins/` finds two test files, one beside practice-fit's scripts and one beside practice-inventory's. A bare suite runs them through `tests/test_skill_script_tests.py`, which carries no `whole_surface` marker: none of its cases is among the 383 that `-m whole_surface` collects. The plan named neither file, so only the full suite would have run them.
- **Impact**: When you list the tests for an edit to a shipped file, search `plugins/**/test_*.py` as well as `tests/`, by the file's base name, and name each hit by its path in the plan's check list.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S004
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: tests/test_skill_script_tests.py
- **Scope**: durable
