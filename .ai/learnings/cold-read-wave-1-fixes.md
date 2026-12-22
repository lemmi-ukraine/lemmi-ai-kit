## Common Pitfalls

### [2026-12-17] A fix after acceptance for a lower row of a stack is merge-checked against the top of the series, not only its own row
- **Context**: cold-read-wave-1-fixes: a cold read of the first wave found a README sentence of row 22 (#103) wrong after that row was accepted. The fix was built as a new commit on row 22's own branch, as fixes after acceptance were briefed, and checked with `git merge-tree --write-tree` against that row's origin tip only, where it merged clean.
- **Finding**: The stack session found that the wording conflicted in `README.md` and `plugins/core/README.md` with every row from #109 (which rewrote the same hooks table and sections for a sixth hook) to #118, and that a Core restamp on row 22 would conflict with every later row. It sent the fix back, and the same wording was rebuilt on a new branch from the top of the series (#118): one build, one close and one review spent on a commit that could not land. The new branch is the top-of-stack fix that `pr-comment-resolver` forbids, and the cost that skill names is real here: merging #103 to #118 without it ships the old sentence, and with 1.4.0 tagged on #118's merge the fix ships after the release. The skill argues from force-push cascades and does not cover a later row that rewrote the text the fix changes.
- **Impact**: Before building a fix after acceptance on a row's own branch, run `git merge-tree --write-tree <fix> origin/<branch>` against the newest open row that touches the same files, not only the row's own tip; on a conflict, ask the stack session where the fix goes before building it, and say what ships without it if the rows below merge first. A drain that weighs `pr-comment-resolver` can add this case to its owning-branch rule.
- **Category**: pitfall
- **Entity**: LAK-S034, LAK-S037
- **Home**: skill:pr-comment-resolver
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/pr-comment-resolver/SKILL.md
- **Scope**: durable

### [2026-12-17] A sweep for a corrected claim by its phrases, then in other words, missed the same claim in a third shape; a search by its subject finds it
- **Context**: cold-read-wave-1-fixes, the row 40 fix. CH-03 corrected "a hook that is off does nothing" in both READMEs. Its repeats search (`git grep` for 5 phrases such as "does nothing until" and "prints nothing", 76 lines, each classified) and a second sweep for 4 more wordings ("off by default", "silent", "says nothing", "switched off") passed the close review. The reader of the branch then found `plugins/core/README.md:136`, the shell-prefix switch's `enabled` row: "`false`, or no file, and it does nothing", in the same file CH-03 edited.
- **Finding**: No phrase list could match it: the sentence states the claim as the result of a key's value, not as "does nothing until". A search by the claim's subject finds it: `` git grep -n -F '`enabled`' 84bdda5b -- plugins/core/README.md `` prints 4 lines, this one first, and each switch file's name leads to its section. It is the residue lesson's mechanism on a behavioural claim: a pattern of the wordings found so far certifies those, never the unknown ones. Cost: one more fix commit, a second Core restamp, a review and a gate run.
- **Impact**: When a change corrects a behavioural claim, sweep by the claim's subject as well as by its phrases: the identifiers every statement of it must name (a config key, a switch file, a flag, a hook's name), reading the sentence around each hit and classifying it like the phrase hits.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Repeats**: .ai/learnings/orchestration-skill-residue.md: A residue sweep built from the words already found left more in the same files, and three readers in a row each found some
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/SKILL.md (Step 4, item (f): "grep the SAME claim across ALL docs")
- **Scope**: durable

### [2026-12-17] A list of new search hits made with `grep -v -F -f <old hits>` drops a new line that holds an old line's text
- **Context**: cold-read-wave-1-fixes, the merge of row 40 into row 41. To see whether the merge brought in a new sentence that repeats the corrected claim, the claim's searches ran at the old and the new tip, and the new tip's hits were filtered with `grep -v -F -f` against the old tip's lines.
- **Finding**: `-F -f` matches each old line as a substring, so a hit is dropped when it contains any old line, not only when it equals one. Row 40 rewrapped a docstring, and its new line "the update line is the `systemMessage` of the same JSON object. No arm due prints nothing at all." holds the old line "due prints nothing at all.": the filter listed 8 of 9 new lines and reported a count that was 1 short. A rewrapped or extended line is the most likely shape of a merge's new text, so the filter fails exactly where it is used. An exact compare of (path, text) pairs, line numbers dropped, listed all 9.
- **Impact**: To list the hits that are new at a tip, compare whole lines: `grep -v -x -F -f`, `comm -13` on sorted lines, or a multiset difference of (path, text); and fire it at a planted new line that contains an old one before trusting its count.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S006
- **Home**: skill:agent-delegate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md ("Five outputs look clean and are wrong")
- **Scope**: durable
