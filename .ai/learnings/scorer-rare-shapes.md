## Common Pitfalls

### [2026-12-23] A printed list that leaves one item out by design sends its reader to act on the rest only, so the text that says what to do with the list names the item it leaves out
- **Context**: scorer-rare-shapes: rescan-compare's scorer got a line that names every judging-sheet item with no judgments row but the planted one, because `control: not judged` already reports that one. `scoring.md` then said to send the file back to the judge "for that item, once".
- **Finding**: The omission was right in the code and written only in the changelog entry. Fired on a judge that stopped after the first of four items, the advice returned the file for the two items the line names; the planted item stayed unjudged, precision stayed void (exit 2), and the one return the judge's brief allows was spent. The same return with the planted item in it gave exit 0 and a figure. The plan's checks and the build's had passed the sentence; the patch reader found it by doing what an owner would do with the printed line.
- **Impact**: When a printed list omits something on purpose, say so in the sentence that tells the reader what to do with the list, and test that sentence by following it to the end on the most ordinary bad input, not only by checking that the list is right.
- **Category**: pitfall
- **Entity**: LAK-S048, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md section 7 ("New findings")
- **Scope**: durable

### [2026-12-23] A reviewer's replacement wording is a claim like the text it replaces: the patch review's first Minor was in words that the plan review had supplied
- **Context**: scorer-rare-shapes: the plan's second review and the patch review each gave their Minors ready words, and the author, the coordinator and the freeze took them.
- **Finding**: The plan review fired its replacement paragraph on the limits clause by clause; fired whole by the author, two of its clauses were too wide (a draft after text on a comment's line is read rightly, and a comment is itself an HTML block, one the scorer sees at the margin). Its other replacement said to send the file back "for that item, once", which the author kept and the patch review found to spend the one return without the planted item. The patch review's own words for its last Minor hold with one looser spot: a fence on a `- ` marker line, its closer two columns in at the file's end, gives exit 2 ("never closed"), not a counted reason line.
- **Impact**: Before taking a finding's replacement text, fire each of its sentences whole at the tip, with the old text's plants and one more per new clause, and follow each instruction in it to its end; that a reviewer wrote the words does not show that they were tried.
- **Category**: pitfall
- **Entity**: LAK-S006, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] Stating three known limits took four corrections, and each was shown by the neighbour one blank line, one column or one place away
- **Context**: scorer-rare-shapes: three rare Markdown shapes that rescan-compare's scorer misreads were to be stated in `scoring.md` as known limits, from rows that an earlier design had recorded.
- **Finding**: "A two-column table in a list item is missed" holds only four or more columns in (the author's plants), and there only below a blank line: right under the item's text the scorer reports the table (the plan's second review). A hidden reason line was stated for a comment in one place; it holds in three (the same review), and for a fence as well (the patch review). The author's own probe passed the wrong sentence, because each of its plants met the condition that the sentence left out.
- **Impact**: For each limit, plant the stated shape and the neighbour that differs by one thing (a blank line, a column, the marker line, one more cell), let the probe compare the script's reading with a second renderer by itself, and name each plant after the sentence it fires, so a clause with no plant shows.
- **Category**: pattern
- **Entity**: LAK-S048, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md section 7 ("The backstop")
- **Scope**: durable
- **Repeats**: .ai/learnings/external-lessons-plugin.md: A known limit is a claim: re-fire it at the tip before copying it into a README, because limits go stale in both directions in one round

### [2026-12-23] A random probe that finds nothing says nothing until its generator can make the state the sentence denies
- **Context**: scorer-rare-shapes: two random probes, one of the sentence "an unjudged finding that neither this line nor a problem accounts for has no item in the key", one of the advice that keeps a file out of the scorer's blind shapes.
- **Finding**: The first probe only damaged rows and never moved one into a shape the scorer skips, so it reported 0 exceptions for a sentence that was false; with that one damage added, 7 of 4,000 runs needed the words "that the scorer read". The second kept the real table in every file, so each draft became a reported second table and the count of silent misreadings was 0 for the wrong reason; with files that break the advice in the mix it counted 408 tables read in silence, and 0 in the files that follow it.
- **Impact**: Before quoting a random probe's zero, name the state that would refute the sentence, show that the generator reaches it (a run on inputs that break the rule, or on a script made wrong on purpose, must count some), and print both counts side by side.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] The changed-line count that decides how many readers a patch gets counts a skill's tests as code here, because `':!tests'` leaves out only the top-level folder
- **Context**: scorer-rare-shapes: the patch was sized with the command of `effort-weights.md`, `git diff --numstat <base> <tip> -- . ':!tests' ':!docs' ':!*.md'`.
- **Finding**: It printed 83 changed code lines, 47 of them the scorer's test file, which sits beside its script in the skill's `scripts/` folder; the script alone is 36. The reference says to adjust the excluded paths to the project's layout, and in this repository no brief did. Adding `':(exclude,glob)**/test_*.py'` printed the script alone. A patch can reach the 300 lines that ask for a second reader on its tests.
- **Impact**: In this repository add `':(exclude,glob)**/test_*.py'` to that command, or report the test lines apart, before a count near 300 decides the number of readers.
- **Category**: convention
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/effort-weights.md section 2
- **Scope**: durable
