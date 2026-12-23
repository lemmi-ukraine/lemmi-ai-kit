## Common Pitfalls

### [2026-12-23] A rule that drops items must say what happens to an item with nothing to check, and that case has to be followed as far as the report line
- **Context**: model-judge-instrument-rules, the rule that a model judge's finding is dropped when a quote it cites is not in the source, from the plan's second review to the second fix round.
- **Finding**: One case, a judge that cites no quotes, broke the wording four times. "Drop the findings whose quote is not there" kept every finding without a quote; the fix ("cannot be checked, say so instead of testing its score") refused the very test the change put in scope; the next one left open whether such a judge's count of findings is recomputed to 0; and the report template offered no value for it. Each reader found the next gap only by carrying that judge through the text.
- **Impact**: When a rule filters by "its X is not there", write the answer for an item that has no X at all, then carry that item through every later step: the drop, the recomputed number, the verdict and the template line that reports it. Put it in the planted task of the acceptance read from the start.
- **Category**: pitfall
- **Entity**: LAK-S042, LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/metric-validity-check/references/join-diagnostics.md
- **Scope**: durable

### [2026-12-23] A new exception to a rule is tried first on the case the rule was written to catch
- **Context**: model-judge-instrument-rules, fix round 1, which let a quote that "differs only in quote marks, letter case, an ellipsis or its language" keep its finding.
- **Finding**: The exception was right for the harmless cases it was written from and also let the target of the rule through: with "The refund is not approved" in the source, the quote "The refund is ... approved" differs by an ellipsis only, so its finding was kept on something nobody said. The wording before the exception had dropped it. "One that says the same and differs only in" closed it.
- **Impact**: Before an exception is approved, run it on the rule's own known positives, not only on the false alarms that asked for it, and state the property that must still hold (here, that the quote says the same) beside the list of allowed differences.
- **Category**: pitfall
- **Entity**: LAK-S042
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/metric-validity-check/references/join-diagnostics.md
- **Scope**: durable

### [2026-12-23] A skill's `when_to_use` routes it but is not in the text the session reads once the skill loads, so a scope change made only there leaves the body saying the old thing
- **Context**: model-judge-instrument-rules, a change that puts a model judge's score in the scope of `metric-validity-check`; the plan's first form edited the frontmatter field and a pointer near the end of the file.
- **Finding**: In Claude Code a skill loaded through the Skill tool began at its first heading, with no frontmatter, each time this task looked. The reader of the loaded body therefore still met a "What this is not" row that turned rubric-judge audits away near the top, with nothing beside it saying that the judge's score is in scope.
- **Impact**: When a change moves a skill's scope, search the body for each sentence that states the old scope (the "not this" table, the "wrong shape" list, the first step) and change it with the frontmatter field.
- **Category**: pitfall
- **Entity**: LAK-S020, cc:Skill
- **Home**: skill:skill-creator
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/metric-validity-check/SKILL.md section "What this is not"
- **Scope**: durable

### [2026-12-23] "The kit ships no X" needs a probe that ignores case and folds line breaks, because shipped prose wraps and spells a mark its own way
- **Context**: model-judge-instrument-rules, the changelog entry's reason, which claimed four absences from line-based, case-sensitive searches over `plugins/`.
- **Finding**: One of the four was false. The probe searched `RETRACTED` as typed, and the kit already shipped a `retracted: <why>` disposition in `branch-diff-review`. A line-based `each pattern.*control` also read 0 on the tree that held the new text, because the sentence wraps. The plan's controls had fired, on other words, so they did not show that these patterns could see.
- **Impact**: Search an absence with case ignored and runs of whitespace folded to one space, use the text about to ship as the pattern's own positive control, and claim no wider than the search: "this skill's text" instead of "the kit" when only the skill was read.
- **Category**: pitfall
- **Entity**: LAK-S015, cc:Bash
- **Home**: skill:ai-changelog
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/branch-diff-review/references/findings-report-format.md
- **Scope**: durable

### [2026-12-23] A line written directly under a table in a report template renders as one more row of that table
- **Context**: model-judge-instrument-rules, fix round 1: the line for a judge's share of findings dropped, placed under the known-groups table of Phase E's template.
- **Finding**: With no blank line between them, a Markdown renderer made the line a row with six empty cells, and it also stood after the verdicts it was meant to precede. In the source the template looked right, and no gate reads the rendered form. Moved above the table with a blank line after it, it rendered as a paragraph in 5 of 5 fills.
- **Impact**: Put a line that belongs to a table above it, with a blank line between them, and render a changed template once with sample values, against the old form as the control, before it is approved.
- **Category**: pitfall
- **Entity**: LAK-S042
- **Home**: skill:skill-content-reviewer
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/metric-validity-check/SKILL.md section "Phase E"
- **Scope**: durable

### [2026-12-23] A ruling that changes a rule after approval leaves the old answer standing in the acceptance criterion that quotes it
- **Context**: model-judge-instrument-rules, the second change after approval, which ruled that a judge that never quotes loses no finding.
- **Finding**: The ruling updated the shipped blocks and the two criteria that count lines and hunks. The criterion for the blind read still expected "4 of 4 dropped" for that judge, so a reader who followed the shipped text would have failed it. The next reader found it by reading the criteria against the new sentence, which no brief had asked for, and the earlier recorded pass had been made on the older text.
- **Impact**: After a change to an approved rule, search the plan for each criterion, example and expected answer that quotes the old behaviour, change them in the same row, and run a recorded read again when the text it read has moved.
- **Category**: pitfall
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/overview-and-changes.md
- **Scope**: durable

### [2026-12-23] The close scripts answer for the checkout they run in, so a builder in a clone who runs them in the main checkout gets other sessions' paths and another branch's push state
- **Context**: model-judge-instrument-rules, whose build, review and fix rounds each worked in a clone and closed with `review_weight.py` or `close_state.py` run in the main checkout.
- **Finding**: `review_weight.py check` there counted the sessions that share the checkout: 195 and later 203 changed paths, so `full`, for a patch of 4 files. In the clone it found no start record and read `full` as well. `close_state.py` there printed "pushed" about the main checkout's branch, while the task's branch had no upstream; three of the task's reports had to explain that word.
- **Impact**: Run `close_state.py` in the clone or worktree that holds the task's branch, and read the branch name in its line before quoting it. For the weight, record a start in the clone when it is made, so that it measures the patch and not the neighbours.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/close_state.py
- **Scope**: durable
- **Repeats**: .ai/learnings/external-lessons-plugin.md: Builders in a worktree have no review-weight start record, so every stop computes as full

## Pattern Discoveries

### [2026-12-23] A blind read that is handed the reference file tests what a rule says; a second read given only the SKILL.md and the question tests whether anything leads to the rule
- **Context**: model-judge-instrument-rules, whose rule sits in a reference that the skill's body has to send the reader to.
- **Finding**: The acceptance read was given both files and passed, with every expected answer. The same reviewer then found by reading the route that no phase named the rule: a reader whose data join on a key was told to skip the only step that linked the reference, and would have reached a verdict first (one Major). The next round's reader opened only the SKILL.md, wrote down which file each step opened and when, and so could show that the new line in Phase C leads there before any comparison.
- **Impact**: For a rule kept in a reference, plan two blind reads: one on the rule with the reference in hand, one on the route with only the SKILL.md and a user's question, recording at which step each file is opened.
- **Category**: pattern
- **Entity**: LAK-S024, LAK-S042
- **Home**: skill:skill-content-reviewer
- **Enforce-via**: template
- **Verify-at**: plugins/core/skills/metric-validity-check/SKILL.md section "Phase C"
- **Scope**: durable
