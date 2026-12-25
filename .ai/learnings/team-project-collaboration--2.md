## Common Pitfalls

### [2026-12-23] A task closed with every review step done still left its received hand-off reading in-progress
- **Context**: team-project-collaboration, the close after the stack session had accepted the work.
- **Finding**: Steps 0 to 9, the lessons, the close line and the intake were all done, and the hand-off this session had started from still said `in-progress`, with a prompt that restarts finished steps. No step of the review asks about the note the session received. It was found only when the operator asked for one more review.
- **Impact**: At a close, write the task's last note (`<date>-<slug>--close.md`), and point the received note's Status at it, before you report. A check could list the notes of the slug whose Status is `in-progress` and that no newer note continues.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/SKILL.md
- **Scope**: durable

### [2026-12-23] A commit that changed a rule left the pages that state the old rule, and readers of the diff could not see them
- **Context**: team-project-collaboration, the rule that holds a service whose clone differs from the last write.
- **Finding**: The commit described the new rule in a new section. Passages in four pages, that section's own page among them, still promised that the next plain write updates the row. The batch's cold read and every later reader were given the diff or the changed parts, and an unchanged line that has become false is in neither. A reader given the finished pages whole, with a scratch project to run them on, found it in four minutes, after the branch was accepted. Its correction then had one wrong sentence of its own, about unreadable files, found the same way.
- **Impact**: When a change alters what an existing command does, search every page for the old promise (the flag, the verdict word, "the next write") before the freeze, and give one reader the finished pages whole, not the diff. Compare a reworded page with its base word by word: a rewrapping script had pasted a foreign paragraph over a sentence, and `git diff --check` said nothing.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/kit-setup/references/workspace-mode.md
- **Scope**: durable

### [2026-12-23] A green local gate run was read as the whole CI until the last review step compared the two
- **Context**: team-project-collaboration, the gates on the frozen tip.
- **Finding**: The coordinator's gate script was written from `AGENTS.md`. CI also runs the suite on Python 3.15, and the type and format gates leave out files by name: 6 of the 39 Python files this branch changes. Both were seen only in Step 9. The runs added then passed, with 28 new type findings in one left-out test file and two lines the formatter would rewrap.
- **Impact**: Before the freeze, read the matrix in `.github/workflows/ci.yaml` and intersect the changed files with each gate's `exclude` list in `pyproject.toml`. Compare a left-out file before and after with the tool run on it by path, and plant one error to show the comparison can see it.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: pyproject.toml
- **Scope**: durable
