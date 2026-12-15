# Project Learnings

This file is a **lean intake buffer**, not a knowledge store. New lessons are appended here by the
`task-learnings` skill, then **periodically drained** to the agent-facing home where each lesson is
actually useful — so this file normally holds only a handful of not-yet-promoted entries.

**Where the knowledge lives (consult these, not one big flat file):**
- **Universal conventions & anti-patterns** → `AGENTS.md` (always loaded).
- **Cross-cutting patterns** → the relevant skill (project-local `.claude/skills/`; kit skills are plugin-managed).
- **Subsystem conventions & gotchas** → the code-adjacent **module / feature `README.md`**.
  **When you work in a subsystem, consult that subsystem's README** — that is where its
  promoted lessons live.
- **Invariant-guarding gotchas** → a co-located code comment at the exact site it guards.

**How entries are added:** `task-learnings` appends each finding as a `### [YYYY-MM-DD] title` block
under the matching `## Category` header (create the header if absent; use a canonical category —
Architecture Decisions, Common Pitfalls, External Service Quirks, Performance Insights, Pattern
Discoveries, Convention Clarifications, Interaction & Workflow Friction). Place each entry under
its **topic** category, never at the file end (a chronological catch-all misleads the
consolidator's clustering).

**How it drains:** periodically (`/learning-consolidator`, ~weekly) each accumulated entry is routed
to its home above and removed here.

---

## Common Pitfalls

### [2026-12-04] Task status lines contradicted origin/main in 28 of 62 files, and finished files held the only copy of open work
- **Context**: task-folder-triage: deciding which `tasks/` files were done before deleting them, judged against `origin/main` `9d89298`.
- **Finding**: 28 of the 62 task files carried a status line that `origin/main` contradicted, 23 of them among the 33 later removed ("planned, not started" or "not pushed" for merged work). Three open engineering items (OD-F1, OD-F2, V1-F2) lived only in finished launch-program documents. And a finished file became a live pointer target during the triage: another session's new task, written after the evidence census, cited I3. A refuter lens that hunted for open items found nowhere else caught the strays; re-running the reference sweep just before the delete, over files newer than the census, caught the late pointer. The post-task review then found what the sweep missed: it matched file names only, so a kept charter's 15 `program §` section citations into a removed file went unseen; it took its candidates from the verdict set, not from the files actually deleted; and the removed files' open operator actions, unlike their open items, were carried nowhere.
- **Impact**: Judge done-ness on code at the merged ref, never on a header; before deleting a finished task file, move any open item and any open operator action found only in it to a live task, and re-run the inbound-reference sweep immediately before the delete, over the files actually deleted and files newer than the census, by file name and by short or section form (`program §5o`).
- **Category**: pitfall
- **Home**: skill:initiative-cleanup
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/initiative-cleanup/SKILL.md
- **Scope**: durable

### [2026-12-06] A return note said `Lessons: none` while six drafts its workers left for the coordinator were in no buffer, and `lint handoffs` passed it
- **Context**: team-map-lookup-follow-ups: the return note beside the builder's and the fixer's notes of the same Task, each `Lessons: not run - drafted for the coordinator` with 3 drafts.
- **Finding**: At 18:49 the buffer held 0 lines naming the slug, though the checkpoint planned the append after the close review; the hand-off template defines `none` as the lessons step finding nothing new, so the note read as nothing left to append. `lint handoffs` reads each note alone. Measured again in learnings-storage-and-sharing (W3's census, 2026-12-09) over the 38 notes dated 2026-12-06 to 2026-12-09: 29 drafts sat in 9 notes for another writer; 17 were later appended under a title on another note's `Lessons:` line, 3 had an older or partial home, and 9 (31.0%, Wilson 95% 17.3 to 49.2) reached none, 5 of those by a recorded decision. All 118 titles on `Lessons:` lines had a buffer heading, which `lint handoffs` checks.
- **Impact**: Write `not run - <reason>` until the drafts are appended, then the appended titles; have `lint handoffs` flag `Lessons: none` on a note whose Task has another note with drafts left for its writer. The loss is on the hand-over path, which only a check across a task's notes would see.
- **Category**: pitfall
- **Enforce-via**: lint
- **Verify-at**: plugins/core/src/lemmi_ai_kit/checks.py _lessons
- **Scope**: durable

### [2026-12-03] The case-review checker's two hash forms disagree on the same file
- **Context**: learnings-storage-and-sharing, Step 8 of the second test-case review: the re-check of the sources.
- **Finding**: `check_case_review.py --hash <path>` and `--hash -` with the same file piped in give different markers: `requirements.md` read `hash:12f93318f6b5` by path and `hash:707f6f1e5cba` piped, with no byte changed. The review had taken its source markers by path; a re-check by pipe reported a source as moved and refused, though no file had changed since the day before.
- **Impact**: Re-check a marker with the form that made it, and state the form beside the marker; a "changed" from another form is no change. The two forms should agree, or the marker should carry its form: item 9 of the follow-ups task.
- **Category**: pitfall
- **Home**: tasks:tasks/FEATURE-test-case-review-follow-ups.md
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/test-case-review/scripts/check_case_review.py
- **Scope**: until:the two forms agree or the register names its form

### [2026-12-09] A capture rate that counts the working-copy buffer as a home hid that 110 of 118 recorded lessons were in no commit on main
- **Context**: learnings-storage-and-sharing, W3's census. The 2026-11-10 hypothesis, and the census brief after it, count the shared checkout's uncommitted `.ai/learnings.md` as a lesson's home.
- **Finding**: All 118 titles on the notes' `Lessons:` lines had a heading in the uncommitted buffer, so they scored 0 misses, yet none of the 118 headings is in any version of the buffer on `origin/main` at `8783ad0`, history included. 7 had a full or partial home in a tracked file on main and 1 on an unmerged branch, leaving 110 that lived only in one working copy. The strict rate (a home in a commit) was 121 of 130 lessons (93.1%), an upper bound because the main-home search's recall is unmeasured.
- **Impact**: Report a strict rate (a home in a commit) beside any capture rate that counts the working-copy buffer, and put the uncommitted count to the owner as a backup decision: `lint handoffs` proves a title reached the buffer, not that it will survive the disk.
- **Category**: pitfall
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/checks.py `_lesson_title_findings`
- **Scope**: durable

### [2026-12-09] A runbook that quotes a script's closing line up to its first full stop dropped an instruction the runbook forbids at that step
- **Context**: open-pr-merge-stack, the owner's runbook (version 3) for the stack's outward steps; found by an independent reader in round 3.
- **Finding**: The runbook said the `--go` runs of two scripts end with `done: the stack is set.` and `done: the pull requests exist.`. Each script's line goes on: `Merge from the bottom (see topology.md, 'Your steps').` The runbook's own step 4 says merge only after the coordinator has read the pages back, so the terminal would have told the owner to merge one step too early. Two runbook versions and two reader rounds had quoted the line short.
- **Impact**: When a document says what a command prints or ends with, copy the line from the script's own `echo` whole (grep the script for it), and say what to do about any instruction the line carries that the document overrides. A check can compare each quoted closing line with the script's echo lines as whole lines.
- **Category**: pitfall
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-10] An adoption bar that asks for a recorded kit problem cannot see product-domain artifacts, and the consumer evidence for them is already in this checkout
- **Context**: domain-artifact-gap-analysis, a read-only comparison of an outside requirements artifact set (glossary, business rules, role matrix, entity source map, per-domain ownership) with spec-driven-dev. 6 readers, 3 judges and 8 skeptics, holding the bar of the earlier adoption reports, judged those items covered or rejected for want of a recorded problem; only the completeness critic found the consumer evidence.
- **Finding**: The kit's own records describe a tooling project with no product domain, so a bar that needs a recorded kit problem rejects every domain artifact by construction. A consumer's lessons buffer and five of its flow maps are already copied here, both untracked: the `drafts-fin` folder of the 2026-11-08 learning-capture-audit hand-off, and `.specs/qa-skills-extension/runs/service-index-trial-2026-12-07/input/flows/`. Classified lesson by lesson (7 raters, one per shard, every heading accounted for), 38 of the buffer's 429 lessons are domain defects, and in 37 of them the knowledge that would have prevented the defect existed before the change (a second, blind rater agreed on 14 of the 16 it re-rated). The raters' count of lessons a durable doc "would have prevented" (20 fully) is inflated by hindsight: each rater knew the answer and was told to assume the doc was kept current, and a re-read without that assumption kept about 6 of the 20. The dated split is the sounder signal: before the consumer mapped its flows, 27 of 137 lessons were domain defects; in the mapping week (2026-09-27 to 10-03), 10 of 186, all found by the mapping; after it, 1 of 106, a load limit. That supports writing durable domain docs by tracing the code, a correlation and not proof, and says nothing for a read step alone. No spec-writing, test-planning, review or brief skill names `docs/flows`; only flow-mapping does.
- **Impact**: Before rejecting a requirements or domain practice for want of a recorded problem, search the consumer copies above, and say that the kit's own records cannot show such a problem. Never ask a rater whether a doc "kept current" would have prevented a bug whose answer the rater already holds: ask whether a doc written before the bug, by the process that writes such docs, would have held the fact, and prefer a dated before-and-after split where one exists.
- **Category**: pitfall
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/flow-mapping/SKILL.md
- **Scope**: durable

### [2026-12-10] A trial that asks an agent to rediscover a past collision must be exported from before the feature's first commit, code included, with its answer key enumerated by grep before the run
- **Context**: domain-artifact-gap-analysis, the trial specified for `domain-doc-tables`: does a Terms table make an agent find the meanings "workspace" and "lane" already had when the multi-service spec was written. The author pinned the export at the parent of the commit that added the multi-service reference and wrote the key from one review finding.
- **Finding**: A fresh reader showed the key wrong three ways. The feature's code had landed earlier than its reference, so at the pinned commit `workspace.py` already used the word in the very sense the brief hands the agent as new; the commit held three more senses of "workspace" and a third of "lane" that the key left out; and the rule the control arm was told to follow had not been written yet at that commit. The fix moved the export to the parent of the feature's first commit (`git log --diff-filter=A` over its code and its docs, the earliest), enumerated every sense with `git grep -n -i -w` at that commit before any run, and quoted the control arm's rule in its brief.
- **Impact**: For a trial run on a past state, find the feature's first commit across code and docs, not the doc's, and enumerate the answer key from that commit by grep before the run; give each arm any rule or file it needs that the export predates. A key copied from one review finding scores a fuller answer as wrong.
- **Category**: pitfall
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/flow-mapping/SKILL.md
- **Scope**: durable

### [2026-12-10] A tool that writes the baseline another tool's "unchanged since" guard reads must write it only after its own checks pass
- **Context**: open-pr-merge-stack: `tools/gen_rows910_text.py refresh` fetched eleven pull request descriptions into `pr-text/refresh/live/`, then ran its checks; `set-stack-texts.sh` refuses to overwrite a description that differs from that snapshot.
- **Finding**: The first version wrote the snapshot before its checks. So a second run that stopped (because someone had edited a description on GitHub) still replaced the snapshot with the edited text, and the guard then compared GitHub with that edited text and let the stale refreshed file overwrite the edit. Its stop message also said "Nothing was written". The planted case of the first review only ran in a fresh folder and could not see it; an independent reader of the fix round found it (1 of 1 major in that round).
- **Impact**: Build every output in memory and write the snapshot and the outputs together after the last check; rehearse with a case that runs twice, the second run stopping, and asserts the first run's files are unchanged (test C6 in the night hand-off's `scratch-tools/test_refresh.sh`).
- **Category**: pitfall
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: .specs/open-pr-merge-stack/tools/gen_rows910_text.py (refresh)
- **Scope**: durable

### [2026-12-10] A classifier that sorts calls by kind hid that none of them had the command form three drafted ledger texts quoted
- **Context**: learnings-storage-and-sharing, W5b's landing texts (`knowledge-use-counts`): the bytecode rule's 24 counted calls, sorted by a script into `python -B`, pytest or other, read "24 of 24 `python -B`", and three drafts then quoted the form as `uv run python -B ...`.
- **Finding**: No counted call had that literal form: 10 were `uv run --no-project python -B`, 12 `uv run --no-project --directory <dir> python -B` and 2 held both, and the `--directory` target lay outside the repository or was a variable in 14, a second overcount (`.specs/knowledge-use-counts/research/w5b-landing-2026-12-10/q07_forms.py`). The classifier's pattern skipped every option between `run` and `python`, so its verdict was right and the quoted literal wrong. Two verifiers per draft passed it; the completeness critic, which ran its own script over the same calls, found it.
- **Impact**: Before a text quotes a command's form, print the forms the calls actually hold (the options between the verb and its target, and where each target points) and quote one of those. A classifier built to answer "which kind" collapses exactly the options a quoted literal shows.
- **Category**: pitfall
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-10] A stray `cp -p` to an earlier backup folder replaced its copies with edited ones, and nothing failed
- **Context**: learnings-storage-and-sharing, edits to W4's spec after the 10:26 promotion: five files backed up at 11:24, then a second backup before a fresh reader's fixes.
- **Finding**: The second command line held a copy to the first backup folder beside the `mkdir` and copy to a new one, so three of the 11:24 copies were overwritten with already-edited files. They were restored from the copy promoted at 10:26, shown equal to the 10:26 state because its diff against the live files was exactly the session's edits and `cmp` matched the two untouched backups.
- **Impact**: Give each backup round a new folder named by `date +%H%M%S`, made with `mkdir` without `-p` so a reused name fails, or copy with `cp -n`; one backup command per line, and the folder named in the checkpoint.
- **Category**: pitfall
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-10] A recorder started before a function that the team-map search runs first records the search's own opens, so a positive precondition on a file the search opens proves nothing about the function
- **Context**: team-map-provenance Task 9, the builder's recorder of the files `verdicts` opens (5 of its first 62 cases failed for this or its sibling) and the fix round's `.` row (found by a fresh reader).
- **Finding**: `workspace.find_team_map`, which every case runs to get the block, opens each service's root `AGENTS.md`. A recorder started before it sees those opens, so asserting "the recorder saw `orders/AGENTS.md` opened" passes with nothing opened by `verdicts`, and the expected set of opened files has to contain the search's files. The builder fixed it with `judged(block=...)` (the block found first); one row of the fix round still used `AGENTS.md` as its precondition, and a mutant that made `verdicts` open that very file stayed green.
- **Impact**: Find the block first, start the recorder second, and take the positive precondition from a file only the function under test opens (here billing's stamped files, which no mark covers); expect the opened set to be exactly what the function should open, an empty set included.
- **Category**: pitfall
- **Enforce-via**: test
- **Verify-at**: tests/test_service_index.py
- **Scope**: durable

### [2026-12-10] A trial whose scratch project holds only the durable docs cannot show that a read-what-you-find step changes anything
- **Context**: domain-artifact-gap-analysis#T2: an A/B trial of a paragraph telling the design step to read what the Documentation Impact search finds, 5 Sonnet runs per arm, each scratch project holding only five flow maps and their README.
- **Finding**: Both arms passed 5 of 5. The existing search (`git grep` of the docs for each changed name) found the map in every run, and every control agent read the rows it found and cited their ids without being told to, so T2 was dropped by its own rule. With nothing but durable docs in the project, every hit is a durable doc: the trial could not tell "the agent reads docs anyway" from "the agent reads docs when nothing competes for its attention".
- **Impact**: For a trial of a reading or attention step, put realistic competition in the scratch project (code that carries the same names, other docs), or state before the run that a passing control arm is the expected result and what would reopen the change.
- **Category**: pitfall
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: `plugins/core/skills/plan-critic/references/review-dimensions.md`
- **Scope**: durable

### [2026-12-11] A session-id exclusion written while a session only monitored dropped the trial's richest session once it began a real task: 14 of 20 replies and 45% of main-session output
- **Context**: effort-proportional-to-risk, the T6 verdict: the trial log's 06:26:16Z note excluded one session as a monitoring session, and `runner.py` takes exclusions as session ids for the whole window.
- **Finding**: At 08:20:49Z that same session wrote the start line of a real trial task and coordinated it. Followed as written, the log's exclusion removed 14 of the 20 replies behind NFR-07 and UC-05 and 651,592 of the 1,458,647 main-session output tokens (44.7%), and the runner printed nothing that showed it. An exclusion list is a status keyed by id, and a session's status changes with time; it was caught by reading the start lines against the list, not by any instrument.
- **Impact**: Before a count uses an exclusion list from a log, re-derive each excluded id against the log's start lines and the session's own records, and say in the output which ids are counted whole although an earlier note excluded them. A session that changes role is excluded by time range, not by id; the runner has no such option, so the exclusion rule stays a hand step until it gets one.
- **Category**: pitfall
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-11] A fix-round reviewer handed the diff recovered 1 of the 3 known Majors (2 of 3 with the Minor-rated one credited) and no round was large enough to trigger the second-reader rule
- **Context**: effort-proportional-to-risk, the CH-11 follow-up replay: one blind Opus reviewer given the code after three fix rounds of `cite-check`, each round's diff and the defects it answers, scored against the 3 Majors an older differential fix review had found.
- **Finding**: It recovered one by reading the diff, found a second only by its sweep and rated it Minor, and missed the third (0 of 3 for readers without the diff). Counted by the rule's own command, the three rounds are 101, 235 and 153 changed code lines, all under the 300-line trigger for two readers, although the patch they belong to was far larger. The reviewer also found 2 Majors no saved review names (a symbolic link read as its link text under `--at`, and an scp-style remote with a numeric path read as a citation); both still reproduced on `origin/main`. Its 23 mutants caught weak tests and none of the 3 known defects.
- **Impact**: Key the second-reader trigger on the size of the patch a fix batch belongs to, not on one round's diff, and read the batch's rounds together with two blind readers; do not count a mutation script as a stand-in for the second reader. Keep a diff-handed review's sweep beyond the diff in the brief, since one of the three known defects could only be found there. The rule text is on the `feature/effort-proportional-to-risk` branch and waits for the owner's word to change.
- **Category**: pitfall
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Scope**: branch:feature/effort-proportional-to-risk

### [2026-12-13] A name scan that counts every path segment of a real service repository as a name fires on ordinary words
- **Context**: team-map-provenance, the TR-01 final check (2026-12-13): the trial's name scan takes, as names, each sample repository's folder name, every path segment of its tracked files, and every author and committer, and it exits 1 on any hit in a results file.
- **Finding**: With two product repositories added to the sample, the scan exited 1 with 25 hits over three results files. They were 7 ordinary words that are also folder or file names in those repositories: `services`, `main`, `Data`, `OpenApi`, `AGENTS.md`, `README.md`. Over the results record itself it resolved to 20 such words (`package.json`, `typescript` and the like). A scan of identifying names only (the repository names and every author's and committer's name and e-mail), fired at a plant built from one real author name and one repository name, then found 0 hits in every results file. That scan did catch one real slip in the record: the second repository's name, which the plan keeps in the scan. A shell check used to compare hit indices with the resolution printed every index as new, because macOS `grep` has no `-P` and each call failed.
- **Impact**: Judge a results file with a scan of identifying names (repository names, people, addresses), fired at a plant first. Read the path-segment scan's hits by resolving each index to its word in a scratch file kept for audit, never by counting them. Fire any shell comparison at a known member before trusting what it prints. On macOS use `grep -E`, `awk` or `comm`, never `grep -P`.
- **Category**: pitfall
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-15] The README's doc tests pass a heading repeated twice, so a link to its anchor silently lands on the first one
- **Context**: readme-quick-start-rework: a new Quick start block took the same heading text as the "Set up a project" subsection, "A team with several service repositories", and two links meant the later one.
- **Finding**: GitHub gives a repeated heading the slug with `-1` appended, so a link to the plain slug opens the first heading. Planted back into the build clone, the duplicate passed all 34 tests of `tests/test_doc_references.py`, `tests/test_markdown_structure.py` and `tests/test_readme_counts.py`, the same as the clean control: their fragment check resolves a link to any heading with that slug and never asks whether the slug is unique. The author caught it by reading the heading list.
- **Impact**: After adding or renaming a README heading, list the headings' slugs and look for a repeat before the gates; the mechanical fix, a test that fails on a repeated slug that a link targets, is filed as work.
- **Category**: pitfall
- **Home**: tasks:tasks/TECH-readme-heading-slug-check.md
- **Enforce-via**: test
- **Verify-at**: tests/test_doc_references.py
- **Scope**: durable

### [2026-12-15] A doc's claim that no kit pack needs a tool goes stale when a skill starts calling that tool
- **Context**: readme-quick-start-rework: the new Quick start lists Node.js with `npx` as needed for Bruno request collections.
- **Finding**: `docs/adoption-guide.md` said an outside plugin brings "a Node requirement, which no kit pack has", five days after Core's Bruno recipe (2026-12-10) began running `npx`. Nothing tied the sentence to the recipe, so neither that change's review nor this task's first reviewer saw it; the stack session's PR-text reader did.
- **Impact**: When a skill starts calling an outside program, grep the docs for the program's name and for "no kit pack", "needs" and "requires", and add it to the README's Quick start table of what you need, which is now the one list.
- **Category**: pitfall
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: README.md section "1. Check what you need"
- **Scope**: durable

### [2026-12-15] An analysis that compares the kit at origin/main proposes work an unmerged branch already carries
- **Context**: agent-tracker-lessons; six research agents compared an external agent issue tracker against a `git archive` of lemmi-ai-kit `origin/main` (`aa9157dc`) and ranked 12 suggestions as do-next or worth-doing.
- **Finding**: The one unmerged branch, `chore/learnings-retro-and-drain` (24 commits that day), already held parts of 4 of the 12 as prose or template text: a hand-off template line, a stall rule in `limit-recovery.md`, skip reasons in done lines, and mutant guidance. No agent could see it, because the export was the baseline. Two more prior items sat outside every brief: a merged PR that fixed the first suggestion's lead incident, and an open `tasks/` file proposing the second's output line. Neither reader nor writer searched `tasks/` or `.specs/`.
- **Impact**: Before ranking suggestions against the kit, run `git branch --no-merged origin/main` and grep each listed branch's added lines (`git diff origin/main...<branch> | grep '^+'`) for each suggestion's own terms; grep `tasks/` and `.specs/` by the same terms; and `git log --grep` the merged PRs. Then mark each suggestion as already shipped, in flight, or new. Put the branch list in the research brief so readers compare against it too.
- **Category**: pitfall
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md "Inherited framing"
- **Scope**: durable

## External Service Quirks

### [2026-12-09] GitHub's native stacked pull requests require a fully linear history, so layers made by merging the layer below in are expected not to be carried by `gh stack`
- **Context**: open-pr-merge-stack: up to six branches whose original heads conflict pairwise (15 of 15 pairs, at least two files each) were stacked by merging the layer below into each branch, with one restamp commit on top; the project's workflow note says to prefer native stacks.
- **Finding**: GitHub's pages (docs.github.com, pull-requests: reference/stacked-pull-requests and how-tos/merge-and-close-pull-requests/merging-stacked-pull-requests, read 2026-12-09) say "A fully linear history between every branch in the stack is a strict requirement for merging", that a Rebase stack button appears when the stack is not linear, that "Rebase replays the commits ... creating a linear history without merge commits", and that after a merge "the next unmerged pull request is automatically rebased". A layer that contains a merge commit is therefore expected to count as non-linear, and the automatic rebase replaces commits already pushed. Not tested: no stack was created and the `gh stack` extension was not installed. Neither `.ai/git-stacked-pr-workflow.md` ("Native stacks first") nor the copy packaged under `plugins/core/src/lemmi_ai_kit/assets/ai/` says anything about linear history.
- **Impact**: Decide before building whether the stack is native or merge-in: native needs layers that rebase cleanly onto the one below; merge-in layers (measured: six merges replayed on a copy of `main`, all clean) are ordinary pull requests chained by base and merged with "Create a merge commit", never added with "Create stack" or "Add to stack". Add the linear-history requirement to "Native stacks first" in both copies of the note, and test one two-layer native stack that has a merge commit in a layer before relying on this.
- **Category**: external-api
- **Home**: readme:.ai/git-stacked-pr-workflow.md
- **Enforce-via**: prose
- **Verify-at**: .ai/git-stacked-pr-workflow.md
- **Scope**: until:a native stack with a merge commit in a layer is tested

## Pattern Discoveries

### [2026-12-07] Example text a branch moved from an existing worked example converts with that example, not with the branch's new text
- **Context**: test-case-review-follow-ups, moving the branch's added example lines from the shop setting to library lending.
- **Finding**: The branch's new leak tests were self-contained and converted word for word, every word and token position kept. Two `--show-text` lines in `checker.md` were main's lines that the branch had only moved; `test_the_leak_lines_are_the_ones_checker_md_shows` ties them to main's `_LEAK_CASES`, and converting them alone turned it red. They kept main's wording, for the follow-up that converts the whole worked example.
- **Impact**: Before rewriting example text, sort the branch's added lines by `git blame` into new and moved; convert the new text now and leave moved text to the change that converts its source example, or the docs and the tests disagree.
- **Category**: pattern
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/test-case-review/scripts/test_check_case_review.py test_the_leak_lines_are_the_ones_checker_md_shows
- **Scope**: durable

### [2026-12-09] A skeptic that re-runs a triage agent's own commands changed 16 of 109 claims, most of them verdicts and sizes
- **Context**: task-backlog-burndown, the backlog triage: one opus triage agent per batch of related task files, then one opus verifier per batch told to re-run the triage's commands and overturn what did not hold.
- **Finding**: In the second run (4 batches, 19 tasks) the verifiers changed 16 of the 109 claims they checked: mostly an owner-decision verdict that was really a task with a question for its spec gate, one Small that timing showed was Medium (a quadratic pattern), and several wrong bases. The pilot's verifier had already corrected two premises that every later batch would have inherited (a SKILL.md's spare lines count from 499, not 500; the stack's branches were siblings, so "the top of the stack" had no commit yet). The cost was one extra agent per batch, about 130 to 140 K tokens each.
- **Impact**: Give a triage or audit wave one verifier per batch that re-runs the commands rather than reads the report, and run a pilot batch with its verifier before the wave, so a premise it corrects reaches the other briefs.
- **Category**: pattern
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/orchestrate/SKILL.md
- **Scope**: durable

### [2026-12-10] A fresh skeptic per finding corrected every finding of a structure-checked review
- **Context**: learnings-storage-and-sharing, the test-case review of 2026-12-10, after structure mode passed with 10 findings.
- **Finding**: A read-only workflow gave each finding (two minor pairs shared one) to a fresh Opus skeptic told to refute it, and the 12 cases to a completeness critic. All 10 findings stood, and each had at least one wrong fact, wrong citation or ungrounded proposal value (a docstring cited as code, "five" wrong rules that were four, a band the artifact sets otherwise, a question a ruling already answered); the critic found 5 problems the review missed, 2 of them new findings. It cost about 1.5 M tokens in 12 minutes; each claim used was checked in the files first.
- **Impact**: Before the stop, put each finding of a review to a skeptic that reads the sources and code, and the cases to one completeness critic; a clean structure check says the report is well formed, not that its findings are right.
- **Category**: pattern
- **Home**: skill:test-case-review
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-11] A cold read found a new exception contradicted by the general rule two paragraphs below it, which the builder's tests and the coordinator's read of the patch had passed
- **Context**: task-backlog-burndown: the one cold read of the seven-commit batch; its one Major, in test-case-review's `references/checker.md` (The hash) and `references/gate.md` (the closed row).
- **Finding**: Task #21 added an exception in one paragraph (shared text inside the reviewed file is hashed by its section) and left the next paragraph's rule, "a marker over part of a file reads as changed once and the whole-file marker takes its place", without it; read literally, the first Step 8 would have replaced the section marker and brought back the cost the exception removes. The 11 red tests and 10 mutants cover the code, not prose against prose, and my own read of the patch followed each hunk, not the file. The reader found it by carrying the run record's own example (a source whose marker covers lines 49 to 80) through the changed text. Its Question was a second kind of miss: two behaviours the shipped text now has (the closed row's "beside its export file" and an equal-to-the-second rule) changed an approved criterion and had no CH row.
- **Impact**: When a patch adds an exception to a rule written in prose, `grep` the file for every restatement of the rule and qualify each; give a cold reader one worked example from the evidence record to carry through the changed text, and ask it to list every behaviour the text now has that the approved spec's criteria do not state.
- **Category**: pattern
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-11] Two plan-critic runs per document left 35 Major defects that only a read across all six spec documents found
- **Context**: kit-usage-analytics: a Large spec whose requirements and design each had plan-critic's two runs (a self-review and a fresh reader with a planted claim), whose tasks had run 1 and whose test documents had run 1. The owner then asked for one final review over all six documents together: four fresh Opus readers, one lens each (sync, verification, value, feasibility), each with a planted false fact that each caught.
- **Finding**: The final review found 92 findings, 35 of them Major, in documents that had passed every per-document run. The Majors lay between documents, where no single-document run looks: status words out of step (reconciliation "pending" in the test plan, "done" in the tasks); a baseline commit left stale after a later decision moved the build's base; a field no task produced; test cases that one task's patch could not run before a later task landed; a compliance rate that was 100% by its own definition. A fix-round reader of the 78 fixes then found 2 more Majors that the fixes had introduced.
- **Impact**: For a Large spec, run one cross-document review over all its documents before the build starts, with a lens each for sync, verification, value and feasibility against the code. Give the fix pass its own reader, handed the diff and the findings it answers. Do not treat per-document runs as covering what lies between the documents.
- **Category**: pattern
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md (Large Tasks, step 5)
- **Scope**: durable

### [2026-12-15] cite-check reads one repository: a document citing two needs root-relative paths, the second pinned as commit:path:line, and one run per root
- **Context**: agent-tracker-lessons, plan-critic Step 2.9 on a report whose bare `path:line` citations point into an external clone and whose kit citations used a `KIT:` prefix.
- **Finding**: The first run (`--project` the clone `--at` its commit) gave 86 findings and none was a false citation: 41 short names after a full path ("write the path from the root"), 15 paths missing a folder prefix, 30 `KIT:` prefixes read as a moving ref. After rewriting to root-relative paths and pinning the kit citations as `aa9157dc:path:line`, one run per `--project` gave 0 findings on that run's own citations: 235 bare citations read in the clone, 37 pinned ones read in the kit. Each run's other findings were only the other root's citations (`unknown-commit` in the clone; `missing-file` and `out-of-range` in the kit).
- **Impact**: In a document that cites two repositories, write every path from its root, cite the second repository as `<commit>:path:line`, run cite-check once per `--project`, and judge each run only on its own root's citations. Then read support for the load-bearing citations: cite-check proves a citation resolves, never that it says what the claim says.
- **Category**: pattern
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md "Step 2.9"
- **Scope**: durable

## Convention Clarifications

### [2026-12-11] A rule that caps a wave at 4 agents and an NFR that bars the run at 4 disagree: the rule's own two-wave maximum is 11 agents, so a compliant run fails the bar
- **Context**: effort-proportional-to-risk, the T6 verdict: spec UC-02 ("at most 4 agents in the wave", A1 "more than 4 agents are needed: ask the owner") against NFR-03 (median agents per research run, at most 4), after plan-critic runs 1 and 2 and the owner's approval.
- **Finding**: A research workflow in a trial session ran a pilot, two waves of 4, a synthesis and a critic: 11 agents. It follows the per-wave wording and breaks the per-run bar, and no owner word for more than 4 is recorded. The maximum a rule-following run can reach, 1 + 4 + 4 + 1 + 1, is above the bar, so the bar cannot be met by a run that uses the second wave. Nobody had run the rule's own maximum through the bar before approval.
- **Impact**: When a spec states a rule and an NFR on one quantity, write both in one unit and run the rule's maximal compliant case through each bar before the spec is presented; where the unit is unsettled, a measurement reports both readings rather than choosing one. The owner settled it on 2026-12-11: at most 6 agents per run (a pilot, one wave of up to 4, one writer), more with the owner's word.
- **Category**: convention
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/SKILL.md
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-12-08] Both operator nudges of a twelve-hour build session were `proceed`, typed after I ended a turn to wait for background agents
- **Context**: team-map-provenance: the build coordinator's session of 2026-12-07 21:16 to 2026-12-08 09:30; its four operator turns were the hand-off line, a dialog answer, and `proceed` twice (messages 3 and 4 of the digest).
- **Finding**: Each `proceed` followed a turn I had ended while a worker or a workflow ran. The first arrived 7.5 hours after the 5-hour limit killed a worker and three review lenses at about 23:45, together with those completion notices: notices of sub-agents that finish while the session is idle were not delivered until the operator typed. The digest walked 18 sub-agents, 7 with errors, 6 of them the usage limit.
- **Impact**: Keep the turn alive while agents run if the next step depends on them, or arm a `Monitor` on the printed reset time plus a margin before ending a turn, as `limit-recovery.md` says, and say in the status line that nothing restarts the session without a message.
- **Category**: interaction
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-04] A direct question waited behind documentation lookups, so the operator asked it again until the answer came
- **Context**: a disk-full investigation on a contributor's Windows machine, with a 19-agent verified workflow running in the background while the operator asked side questions.
- **Finding**: The same question about capping or shrinking Docker's disk space was asked in turns 3, 5 and 6 of the session's 8 operator turns (turn 6 is turn 5 pasted again), and turn 5 opened with "why it take so long". The first answer to it was held behind documentation lookups and further probes; the reply that finally landed used only what was already measured (the file's path and size, and that the version in use has no size limit) and needed no further lookup.
- **Impact**: When the operator asks a direct question mid-run, answer it in text from what is already measured, say what a further lookup would add, and run that lookup afterwards; research is not a reason to hold the first answer.
- **Category**: interaction
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md
- **Scope**: durable

### [2026-12-07] Four of ten operator turns restarted the work after usage-limit stops
- **Context**: memory-lesson-routing coordination: this session's own measurement (261 tool calls, 10 operator turns, 20 sub-agents), digest of 2026-12-07.
- **Finding**: Four of the ten operator turns were restart words after usage-limit stops ("proceed", "limits are restored", "proceed limits are reset"), and the sub-agents met seven usage-limit stops (the digest's environment class, each printing a reset time such as "resets 3pm"). The work resumed when the operator wrote, not at a time the session had set for itself. Measured again on 2026-12-10 in team-map-provenance's Phase 2 session (580 tool calls, 5 operator turns, 36 sub-agents): two of the five operator turns were restart words ("limits are reset" in two forms), and three sub-agent calls met a usage-limit stop with a printed reset time. Measured a third time over the same task's later sessions (digest of 2026-12-10, 3 of 12 listed sessions measured): 1 of 9 operator turns of one session ("proceed limits. are. reset") and 3 of 9 of the coordinating session (three "limits are reset" forms) were restart words, and the digest counts 5 main-thread and 6 sub-agent usage-limit stops across them.
- **Impact**: After a stop that leaves the main loop running, probe the model with a one-word agent at once and set a background timer to probe again, resuming each worker in place from its checkpoint, so a restart does not wait for the operator's word; when the main loop itself is stopped, only a current continuation note lets another session carry on.
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-10] The owner had to ask a second time for the analysis to be challenged finding by finding
- **Context**: effort-proportional-to-risk: the owner asked whether the agents over-check, asked to be challenged and asked for data-backed conclusions; the first answer gave measured conclusions in one pass.
- **Finding**: The task digest's operator sequence shows the request restated in the next turn: analyse deeper and challenge every finding one by one. The second pass, which re-measured each finding, corrected or retracted several first-pass claims (the spec's `research/evidence.md`, section 1, lists each with its verdict).
- **Impact**: When the operator asks to be challenged on a measured question, re-derive and challenge each finding before the first answer, and show the verdict per finding in it; a conclusion that has not been challenged yet is a draft, not an answer.
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-11] A replay of a past review scores nothing fairly unless the reader gets what the old reviewer was handed
- **Context**: effort-proportional-to-risk: the CH-05 replay gave blind Opus readers the whole `cite-check` code at two pinned commits and scored them against 7 Blocker/Major findings the old reviews logged (`reviews/replay-2026-12-11.md` in the spec folder).
- **Finding**: The patch whose old findings came from two blind whole-code cold reads (R1) was a fair replay: two new readers recovered 3 of 4. The patch whose findings came from a fix review (a differential read of three fix rounds, 46 mutation probes, 8 directed questions) was not: two blind whole-code readers recovered 0 of 3. The protocol had pinned the code state but not the old review's inputs, and this showed only at scoring. A known set that is the union of several old readers also scores those readers at 100% by construction, so one new reader is held to a bar the old readers would not clear alone.
- **Impact**: Before a replay, open each old review's brief and note what it was handed (the whole code or a diff, the model, mutation probes, directed questions) and give the replay reader the same inputs, per finding kind; split a known set by the reader that found it and state each old reader's own recall of the union.
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-11] Four blind runs on one patch each found a defect that no saved old review of it names
- **Context**: effort-proportional-to-risk: the same replay; all four blind runs reported a `<!--` inside inline code that blanks every line up to the next `-->`, so a dead citation passes.
- **Finding**: `cite-check` blanks HTML comments with a regex over the whole text and ignores code spans; a known-positive run on the current checkout still shows the dead citation unread (exit 2, "NOT MEASURED", where the same line without the code spans fails). None of the three saved old review files contains the string `<!--`. The old pipeline's known set is therefore not the whole set of Major+ defects.
- **Impact**: Read a recall figure against a known set as a lower bound on what a pipeline misses, and keep independent readers where the patch is large: each new reader found defects the others and the old reviews did not. Report the defect to its owner (cite-check, a lemmi-ai-kit session): this task did not touch the code.
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-11] Every Major of a rule-text batch was a contradiction with text the patches did not edit, and 4,545 green tests could not see one
- **Context**: effort-proportional-to-risk, Phase 2: three patches of rule text (a close sequence and an outward-text rule in `post-task-review`, a fan-out budget in `orchestrate`, a reply rule in the seeded template), each read by one fresh reviewer, then the batch by one cold reader.
- **Finding**: The reviewers and the cold read found 15 Majors and no Blocker (5, 3 and 2 per patch, then 5 in the batch). Every one was a conflict with a sentence the patch left alone or with a sibling patch: a "kit sets no default cap" sentence in four places, a rule that the long validation runs once against a close sequence that ran the gates twice, a report another skill prescribes against a 150-word cap, the Core-only rule of one agent against a file that starts reviewers. The suite was green on the first integrated tree and on the frozen one, and no test pins any of those sentences.
- **Impact**: Before writing a rule into a skill, grep the kit for the opposite phrasing and for the nearest existing rule on the same subject (`no cap`, `once`, `at most`, `one agent`, `report`), list each hit in the patch's plan, and edit or scope it in the same patch. That costs one search; leaving it to review cost four reviewer runs and three fix rounds here. It recurred in the fix-round and run-cap change of 2026-12-11: four reviews (two patch reviewers, a cold read and a fix-round reviewer, each with its false claim refuted) found 1 Major and 25 Minor, and in all four the records that restate a rule (changelog entries, sync notes, an improvement-ledger entry) were found one round behind the rule text, while 4,843 tests stayed green. Search the tree for each phrase a fix removes, in the same commit.
- **Category**: interaction
- **Enforce-via**: prose
- **Scope**: durable
