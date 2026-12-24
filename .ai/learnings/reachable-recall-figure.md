## Common Pitfalls

### [2026-12-23] Two exceptions that one fix round adds to two sections can disagree in the case the second one creates, though each answers its own finding
- **Context**: reachable-recall-figure: `scoring.md` got a class of missed items the run could not reach, which nobody looks up in the new run's catalogue; an older sentence of section 8 still sent every missed item there.
- **Finding**: The builder and both blind readers found the older sentence, each alone; every anchor check had passed, because they show that a place exists, not that the new text agrees with its neighbours. The fix round then exempted in section 8 every item that `inputs.md` lists, and, for another finding, said in section 7 that a listed item was in reach after all once the run read its input. Each text matched its finding, and together they excused a real miss: an item whose listed input the run had read. The fixer and the fix's reader each saw it by carrying that one item through both sections.
- **Impact**: After a fix round, list the exceptions it added and walk one item per combination (not listed; listed and out of reach; listed and reached after all) through every section that says what to do with it. Before the first build, search the file as it stands at the fork, the texts of the layers below included, for "any other" and "every" sentences about the thing the new exception takes out.
- **Category**: pitfall
- **Entity**: LAK-S048, LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md section 8 (the last paragraph) against section 7 ("Recall over the reachable")
- **Scope**: durable
- **Repeats**: .ai/learnings.md: [2026-12-11] A cold read found a new exception contradicted by the general rule two paragraphs below it, which the builder's tests and the coordinator's read of the patch had passed

### [2026-12-23] A checker's printed repair is read after the result is known, so it can lead past a rule that only the document states: hold every message of the function to that rule
- **Context**: reachable-recall-figure: an item leaves the second recall figure only when a list written before the run names it; `scoring.md` section 1 allows a repair of that list only from another file as old, so that no item joins once the misses are known.
- **Finding**: Two messages of `read_inputs` and one sentence of section 7 asked for more. "List the items it is for", followed on a table with no row, gave a second figure of 3 of 3 beside a headline of 3 of 6, with exit 0. The fix round changed that message and the sentence; the message for an empty input, in the same function, still asked for a new text and gave 4 of 4 beside 4 of 6, again with exit 0. The fix's reader found it by doing what each message says. The tests were green throughout: they match the line and a few words, never what following the message leads to.
- **Impact**: When a finding says that a message leads past a rule, list every message the function prints, do what each one says on its own bad input, and read the figure that comes out. A repair message names the rule's section, or the step that can only make the result worse (take the row out), never "write what is missing".
- **Category**: pitfall
- **Entity**: LAK-S048
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/scripts/score_rescan.py `read_inputs`
- **Scope**: durable
- **Repeats**: .ai/learnings/external-lessons-plugin.md: A remedy is a command: fire it as written, and when one copy is rewritten, search the pack for every copy

### [2026-12-23] One more printed line makes false the texts that count the lines or name one by its place, and a search for the figures' names does not find them
- **Context**: reachable-recall-figure: the scorer got an optional sixth input table and a recall line between the two it printed.
- **Finding**: The plan searched the pack for the figures' names and "five input", and still missed "the second recall line repeats the first" in `scoring.md` section 1, false once the new line is printed second; the author's close found it. It also listed a comment above the table headers in the test file ("The five input headers") as still true, though the patch adds a sixth header right below it; the plan's second review found that.
- **Impact**: When an output gains a line or an input gains a table, search the docs, the docstrings and the test comments for ordinals and counts of that thing (first, second, last, both, five), and read each hit against the new output; name a line by its label, not by its place.
- **Category**: pitfall
- **Entity**: LAK-S048, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md section 1 ("repeats the headline")
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] A file that counts only when it is written before an event is named in the procedure that runs before that event, because its absence prints nothing
- **Context**: reachable-recall-figure: the scorer reads an optional `inputs.md` that counts only when it is older than the blind run.
- **Finding**: The plan put the rule in the scoring skill and its reference, which load after the run has closed, and listed the run protocol, whose steps come before the run, under the files not to change, on the ground that its pointer to the reference was enough. The second review showed that the step's own list of what to write left the file out, so its sentence looked complete. Without the file the output is byte for byte the old one, so nobody would learn that the figure was lost, and by its own rule the list cannot be written later.
- **Impact**: For an optional input with a deadline, find the step a person runs before the deadline and name the file there, in the step's own list; then read only that procedure and check that the file would exist. When a missing input changes nothing in the output, give the report's form a place that says there was none.
- **Category**: pattern
- **Entity**: LAK-S044, LAK-S048
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md "Before the run", step 1
- **Scope**: durable
