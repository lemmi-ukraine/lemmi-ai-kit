## Common Pitfalls

### [2026-12-23] When a section changes its form, the forms that ask a session to redraw it do not name it, so a sweep by its name and a check built from the same words both pass
- **Context**: agents-template-size-cut: the seeded `AGENTS.md`'s Pipeline Overview went from a drawing to a list, and no skill was to call it a diagram any more. The plan swept for "Pipeline Overview", "pipeline diagram" and "the diagram", and its check script searched the three files that sweep had found for the same words.
- **Finding**: The check passed on the built commit while `skill-reviewer`'s placement report, 40 lines below a line the patch had changed, still asked for an "Updated ASCII diagram showing where the new skill fits" under the heading "Workflow Diagram Update". The patch reader found it, after its own first pattern had missed it too. A sweep by what the section looked like (diagram, drawing, ASCII, chart, arrows, box characters), read hit by hit over all 667 tracked files outside the histories, found those two lines at the built commit and no wrong line after the fix, among 67 other lines that are right as they stand: a check built on these words needs that list.
- **Impact**: When a section changes its form, search the whole tree for words for the old form and for output templates that ask for it, not only for the section's name; and let the acceptance check read the whole tree with those words, since a check that reads only the files the sweep found repeats the sweep's blind spot.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S022
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/skill-authoring/skills/skill-reviewer/SKILL.md (Step 5, the placement report)
- **Scope**: durable
- **Repeats**: .ai/learnings/cold-read-wave-1-fixes.md: A sweep for a corrected claim by its phrases, then in other words, missed the same claim in a third shape; a search by its subject finds it

### [2026-12-23] An absolute size in a changelog entry is true at one commit only when other waiting branches change the same file; the difference holds in every merge order
- **Context**: agents-template-size-cut: the entry says how much of Codex's 32,768 bytes the `AGENTS.md` template took, while another accepted branch that adds 1,249 bytes to the template was waiting to merge.
- **Finding**: The figure went wrong twice. The plan review kept "about 30,000" for 29,376 on purpose, so that it held whichever branch landed first; the patch reader, who measured the fork, reported it as false, and it became "about 29,400". Before the task was frozen the other branch had merged and the template on `main` held 30,625 bytes. The difference, "about 3,900 bytes smaller", was right at every point.
- **Impact**: In an entry about a file that other open branches change, give the difference, and tie an absolute size to a commit a reader can open ("29,376 bytes in 1.4.0"); a rounding made on purpose gets its reason beside it in the plan, where the patch reader's brief points, or the reader undoes it.
- **Category**: pitfall
- **Entity**: LAK-S015, LAK-S013
- **Home**: skill:ai-changelog
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md
- **Scope**: durable

### [2026-12-23] The team map names one language a service, so "no service is Python" cannot be read from it
- **Context**: agents-template-size-cut: a part of the plan, later cut, let `kit-setup` delete the Python rules from a workspace's `AGENTS.md` when no row of the map's Language column said Python.
- **Finding**: The column holds at most one language a service: the project files in its root folder decide, and a count of all its build files only when the root has none. On a planted workspace, a service with `go.mod` and `pyproject.toml` at its root reads `Go`, one with `A.csproj` at the root and `ml/pyproject.toml` below reads `C#`, and a TypeScript service with `scripts/tool.py` reads `TypeScript`, so the rule would have deleted rules that all three need. The plan's own trial had used services of one language each and passed.
- **Impact**: Before a rule deletes or skips something because a column lacks a value, ask whether the column can hold two values; if it holds one winner a row, read the files or ask the user, and plant a row with two true values in the trial.
- **Category**: pitfall
- **Entity**: LAK-C009, LAK-S001
- **Home**: skill:kit-setup
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/service_index.py (`PROJECT_FILES`, `DOMINANCE`)
- **Scope**: durable

### [2026-12-23] Two branches that each add a sentence to one skill's note in `docs/upstream-sync.toml` conflict, and an all-or-nothing edit script then writes none of its edits
- **Context**: agents-template-size-cut: the plan's script adds a sentence at the end of the `skill-reviewer` note, one TOML string on one long line, and another open branch adds one at the same place.
- **Finding**: Merged after that branch, git conflicts on the whole line, about 2,600 characters. Run on top of it, the script finds its anchor (the end of the note) 0 times and stops before it writes any of its edits, the unrelated ones too. The plan therefore names the edits to run without that one (`--only`) and gives the end of the note as it must read, which is the same in either order.
- **Impact**: When a plan appends to a note in that file, check the open branches for the same row (`git diff <fork> <branch> -- docs/upstream-sync.toml`), and write into the plan the edit list without the append and the final sentence order.
- **Category**: pitfall
- **Entity**: LAK-S037, cc:Bash
- **Home**: readme:docs/syncing-from-upstream.md
- **Enforce-via**: script
- **Verify-at**: docs/upstream-sync.toml (the `skill-reviewer` row)
- **Scope**: durable

### [2026-12-23] A check that "every other line is unchanged" goes red falsely when its base is the commit the plan was read at and not the one the branch starts from
- **Context**: agents-template-size-cut: `check_tree.py` compares the patched template with a base export, line for line outside the two changed sections, and plan-critic run 2 ran it on a tree where a sibling branch had landed first.
- **Finding**: With the export of the plan's commit as the base, the "unchanged" and the size checks both failed, on lines the sibling had added; with an export of the commit the edits land on, all checks passed. The plan had written `<base export>` without saying which commit.
- **Impact**: Define the base of such a check as the commit the branch starts from, and after a restack or a merge of `main` export that new start again before reading a red result as a defect of the patch.
- **Category**: pitfall
- **Entity**: LAK-S013
- **Home**: skill:spec-driven-dev
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md
- **Scope**: durable

### [2026-12-23] The template's size is not the size of a seeded `AGENTS.md`, and a workspace's file is larger again
- **Context**: agents-template-size-cut: the plan gave the room under Codex's 32,768 bytes from the scaffolded file, and the builder and the patch reader each seeded a workspace as well.
- **Finding**: The scaffold adds 121 bytes to the template (25,448 to 25,569), and `service-index --write` adds the team-map pointer, about 450 more (448 to 456 on three planted workspaces of two and three services). A room of 7,199 bytes for one project is about 6,750 for a workspace, before any `TODO(project)` stub is filled.
- **Impact**: State the room left for a project's own rules from a file seeded the way it will be read: scaffolded for one project, and after `service-index --write` for a workspace; never from `wc -c` of the template.
- **Category**: pitfall
- **Entity**: LAK-C009, LAK-C001
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_service_index.py (`test_the_size_is_printed_and_the_blocks_go_first`)
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] Trial-merge each open branch with the base and with the change, and report only the conflicts the change adds
- **Context**: agents-template-size-cut: the plan's merge table, `git merge-tree --write-tree` against all 33 unmerged local branches.
- **Finding**: Run against the change alone, the result mixes this change's conflicts with those a branch already has with `main`. Run twice for each branch, once with the bare base and once with the change, it showed that the change adds one conflict outside the changelogs and the stamps, and that another branch's conflict in the same file was there before.
- **Impact**: For a merge table in a plan or a hand-off, run both trials for each branch and list the difference; name a conflict the branch already has as not this change's.
- **Category**: pattern
- **Entity**: LAK-S037, cc:Bash
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/stacked-pr-planner/SKILL.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] A trial of a skill's wording is evidence only for the words it read, so a rewording after the trial needs the trial again
- **Context**: agents-template-size-cut: a fresh reader answered 12 cases from a draft rule for `kit-setup`, the rule was then reworded for the reader's doubts, and the plan still cited the trial for the criterion.
- **Finding**: plan-critic run 1 marked it Major: the one criterion that rested on an agent's reading had no evidence for the text that would ship. The trial was run again on the final text with the same 12 cases and two claims, one false on purpose; it cost about 77,000 tokens on Sonnet.
- **Impact**: Put the reader's trial after the last rewording, or budget a second one, and quote in the plan the text the trial read; a later change to those words sets the criterion back to unproven.
- **Category**: convention
- **Entity**: LAK-S013, LAK-S004
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md
- **Scope**: durable
