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
