## Common Pitfalls

### [2026-12-23] A text that tells "none" from "nobody looked" loses the difference in a later sentence that writes the value or acts on it, so walk every such sentence through each state
- **Context**: rescan-gaps-found-figure: `scoring.md` has the person who scores count the same-gap lines of a mapping, and tells a mapping with none (`Same gap: none`) from one made without that part ("not looked for").
- **Finding**: The rule itself was right in every version, and the sentences around it broke it three times. The advice after it said of every other miss that no new finding names its gap, also where nobody had looked (the plan's second review). The replacement paragraph from that review had the person write the `none` line "if no line is left", which also holds for a file that never had one (the builder and the patch reader, each alone). The same paragraph gave a corrected item its line in a file nobody had looked in, which made that file read as searched. The evidence script was green each time, because it runs the scorer and the count command and reads no advice.
- **Impact**: For a value that can be "none" or "not measured", list the states a file can be in (with lines, the `none` line, neither, corrected afterwards) and walk each sentence that writes the value or acts on it through all of them, again after every rewording. Tie a repair step to what the person did ("if you took out the last one"), never to what the file lacks.
- **Category**: pitfall
- **Entity**: LAK-S048, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md section 8 ("The same-gap count")
- **Scope**: durable
- **Repeats**: .ai/learnings/scorer-rare-shapes.md: A reviewer's replacement wording is a claim like the text it replaces: the patch review's first Minor was in words that the plan review had supplied

### [2026-12-23] A pass bar copied from an earlier hand analysis tests that analysis's wording, so judge each expected answer by the rule under test before the run
- **Context**: rescan-gaps-found-figure: the plan replayed a kept run with the new matcher brief and set the bar beforehand, a line for each of the two items that the run's miss analysis names.
- **Finding**: The analysis counted one item under "remedy differs", in its table and in both its tallies, and named the second one only in its closing proposal, in looser words. The bar took both. The matcher wrote the one line and no other; read against the rule ("the same thing missing or wrong in the target, as both texts state it"), the second item does not qualify, so the missed bar was wrong and the text right. It cost a ruling after a replay of 133,590 tokens, and the changelog entry had carried the same wrong count.
- **Impact**: Before a replay, take each expected answer and quote the sentence of each source that meets the rule being tested; an answer with no such sentence does not go in the bar. Where the older record counts a thing in more than one place, compare the places first.
- **Category**: pitfall
- **Entity**: LAK-S048
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

### [2026-12-23] A search for the output format's own phrase cannot show that a replay's input folder holds no answer, because the brief quotes the format
- **Context**: rescan-gaps-found-figure: the folder staged for the replay's matcher had to hold neither the kept run's mapping nor its comparison.
- **Finding**: The check asked for was a `grep -rl` for the phrase that starts the wanted lines. It listed the matcher's brief, which prints that format, and it would not have listed a kept mapping made before the format existed. A script that compared the six files holding answers with the staged ones settled it: no staged file equals one of them, and none of their 278 lines of 40 or more characters stands in the folder, with a planted line counted first.
- **Impact**: To show that an input folder leaks no answer, start from the answer files: compare them whole and line by line with every staged file, plant one of their lines as the control, and print how many lines were compared.
- **Category**: pitfall
- **Entity**: LAK-S048, cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] A line of free text in a file that a strict table reader also reads starts with fixed words, not with an id
- **Context**: rescan-gaps-found-figure: the matcher adds lines to `rescan/mapping.md`, whose table the scorer reads and which it checks for a second table, an open fence and an open comment.
- **Finding**: The first form began each line with the finding's id. An id that opens a code fence or an HTML comment then changed how the rest of the file was read, and the scorer ended at exit 2. With the fixed words `Same gap as ` first, 200 synthetic cases (10 shapes of id, 5 states, 4 endings) left its output and exit code as they were, and one anchored `grep -c` counts these lines apart from the reason lines, which do start with an id.
- **Impact**: When a new line joins a file that a script parses, put fixed words at its start and the ids after them, keep a blank line between it and any table, and fire the parser at ids that open a fence, a comment, a list and a heading.
- **Category**: pattern
- **Entity**: LAK-S048
- **Home**: skill:rescan-compare
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md section 5 ("After the reason lines")
- **Scope**: durable
