## Common Pitfalls

### [2026-12-23] `git log` by date answers neither what the main branch held at a time nor what it gained since: a side commit merged later passes `--before`, and a merge's files pass `--since --stat` unseen
- **Context**: blind-eval-run-guide: the rule that picks the target's commit at an old analysis's start, and the list of files changed between that commit and a later pin.
- **Finding**: `git log -1 --before=@T <main>` walks every ancestor by commit date. One second before the merge `c2b087cb` it printed `3b3a57fd`, a side branch's commit that was not on `main` then; with `--first-parent` it printed `0a06711e`, `main`'s own tip. `git log --stat --since=@T` prints no files for a merge commit and drops side commits older than T: at the same second it listed 0 files, where `git diff --name-only 0a06711e c2b087cb` listed 113. `--stat` also shortens long paths unless it is given a width.
- **Impact**: Take the branch at a time with `git log -1 --first-parent --before=@T <branch>`, and take what it gained as a diff of that commit against the later one, `git diff --stat=200 <commit> <pin>`. Test both with a side branch committed before T and merged after it.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S048
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md (The old target pin)
- **Scope**: durable

### [2026-12-23] A transcript search that filters by command words is blind to every tool it does not name, and a control that plants one kind of read does not show it
- **Context**: blind-eval-run-guide: the search that has to find a blind agent's reads of a repository it was told not to open.
- **Finding**: Three forms of one search were approved in turn. The first asked each line for one of a few git or `gh` commands beside the repository's name and printed 4 of 12 planted reads; its control had planted one kind only. The second printed 11 of 26: of the 14 remote reads that held the name in one piece its word list dropped 8, among them a web search, a browser's navigate, `git remote add` and a Python `urlopen`. The third searches for the name alone and prints all 14.
- **Impact**: Filter by the target's own names (its URL, its `<owner>/<repo>`, each checkout's path), never by the commands that might read it, and leave the sorting to the person who reads the hits. Plant one line per kind of tool, and name in the text the forms no pattern can see (two separate fields, a relative path), with the step that covers them.
- **Category**: pitfall
- **Entity**: LAK-S048, cc:Bash
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md (A read of the target's remote or checkout)
- **Scope**: durable

### [2026-12-23] A quoting rule for a printed command trades one unsafe character for another, and the new one can fail as an empty answer
- **Context**: blind-eval-run-guide: the printed `git grep -F -e '<phrase>'` that decides whether a repository already holds an item.
- **Finding**: In double quotes a phrase with a variable matched every line, and one with backticks ran the command inside them, so a review moved the phrase to single quotes. A phrase such as `name: 'retry'` then closed and reopened the quotes: exit 1, no output and no error, which reads as "not held". 9 of the 22 finding titles in two earlier runs held an apostrophe and none a dollar sign or a backtick, so the fix had closed the rarer case and opened the common one in silence.
- **Impact**: Before settling a quoting rule in a printed command, count each quote mark, dollar sign and backtick in the real values that will fill it, fire the command at one value of each kind, and say in the text which character the value must not hold.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S048
- **Home**: skill:skill-creator
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md (choose a phrase with no apostrophe)
- **Scope**: durable

### [2026-12-23] The Edit tool replaces the file on macOS, so a file's birth time is the time of its last edit, not of its creation
- **Context**: blind-eval-run-guide: a draft rule that dated an earlier run's start by the birth time of its files.
- **Finding**: One Edit call moved `stat -f %B` forward and gave the file a new inode, twice in two trials (one moved it from 1797955177 to 1797955294); a shell append (`>>`) moved neither. A copy resets the birth time too.
- **Impact**: Date a run by a record an edit cannot move: a time its own log holds, or the first commit of one of its files. Never date it by `stat -f %B`, and never by the modification time of a file an agent may have edited since.
- **Category**: pitfall
- **Entity**: cc:Edit
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md (The old analysis's start)
- **Scope**: durable

### [2026-12-23] A plan's old and new text blocks fenced with three backticks are cut short, with no error, when the text itself holds a fence
- **Context**: blind-eval-run-guide: a plan whose edits a script applies from its fenced `old` and `new` blocks.
- **Finding**: The script takes a block up to the next line that is only the opening fence. A new text that held a `bash` example ended at that example's closing fence, so a truncated block was applied and reported as applied; re-run on a 7-line sample, the script's pattern kept 4 lines with backticks and all 7 with tildes.
- **Impact**: Fence a block whose text holds a code fence with `~~~`, and compare the applied file with the plan's block (its line count or a `cmp`), not with the script's "applied".
- **Category**: pitfall
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: script
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] A control line that must print is a promise about every layout, so fire it at the shortest path, not only at the ordinary one
- **Context**: blind-eval-run-guide: a search for a checkout by its full path and its last two path parts, with a control that voids the result when a planted line does not print.
- **Finding**: The two patterns found `~/work/kit` and missed `~/kit`: for a checkout directly in the home folder the last two parts are the user's name and the folder, which a path written with `~` does not hold. A clean run on such a machine would have been declared void by its own control. The same text named "the checkout", and a repository with 49 worktrees has 49 of them.
- **Impact**: For each control line that must print, try the shortest and the most crowded layout (a path of one part, several checkouts, no remote), and say in the text what replaces the pattern there.
- **Category**: pattern
- **Entity**: LAK-S048
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

### [2026-12-23] A leak search reused for a second party needs that party's own secrets, or it reports zero hits over a real leak
- **Context**: blind-eval-run-guide: the contamination patterns written for the blind run, pointed at the judge's transcript as well.
- **Finding**: The blind run must not see the earlier analysis; the judge must not see the run folder and the key, which show which claim was planted. The first party's patterns printed 0 of 3 planted reads of the judge's secrets, and the score would have recorded "searched, 0 hits". With the two folders' paths added, 3 of 3.
- **Impact**: Before reusing a search on another party, write down what that party must not see, add those paths or names to the patterns, and plant one read of each.
- **Category**: pattern
- **Entity**: LAK-S048
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md (Before scoring)
- **Scope**: durable

### [2026-12-23] A reader who does the work a text describes, from that text alone and before the plan or the diff, finds gaps that a comparison with the plan cannot
- **Context**: blind-eval-run-guide: the review and the fix-round read of a text-only patch that had no code to test.
- **Finding**: The patch equalled its approved text byte for byte and every gate was green, so all 20 findings of the two readers (4 Major, 16 Minor) were faults of the approved wording. The second reader first acted as the person the text instructs, on a made-up case with the reference file alone, and listed what it had to guess; two of its six findings came from that list. Of the 17 rows in the fix round's table, 4 had been fired at a planted case; behind the others stood reading alone.
- **Impact**: For a patch of instructions, have one reader carry them out on an invented case before opening the plan or the diff, and record every guess. In a fix round's table, say per finding whether it was fired or only read.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] A changelog entry written in the plan drifts from the text it describes, so compare it clause by clause after every round
- **Context**: blind-eval-run-guide: the `CHANGELOG.md` entry approved with the plan, pasted at the build and corrected in both later rounds.
- **Finding**: Three of its clauses were false at one tip or another while the changelog tests passed: it merged two outcomes into one (an item that leaves the list, a hit that only marks the figure), it promised that a record "cannot move" when the named record is rewritten on a resume, and it placed a search in the section that no longer held it. Each came from the entry being written before the text, or kept when the text moved. The tests read an entry's fields and headings, never whether a clause is true.
- **Impact**: After the build and after each fix round, take each clause of the entry and point at the line of the changed file that makes it true, before the reviewer has to; a clause with no such line is a finding.
- **Category**: convention
- **Entity**: LAK-S015
- **Home**: skill:ai-changelog
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/ai-changelog/SKILL.md
- **Scope**: durable
