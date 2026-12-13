# AI Infrastructure Improvement Hypotheses

> Testable predictions about expected value from AI infrastructure changes.
> Each hypothesis is linked to a changelog entry and will be validated by a future
> periodic review skill.
>
> **How entries are added:** Automatically by AI workflows after writing a changelog entry,
> via the `ai-improvement-tracker` skill.
>
> **Format:** Each entry follows the structured format defined in
> the `ai-improvement-tracker` skill.
>
> **Status lifecycle:** PENDING → CONFIRMED | REFUTED | INCONCLUSIVE | SUPERSEDED
> (status changes are made by the future validation skill, not this file's authors)
>
> **Last meta-synthesis:** 2026-12-04 — 11 terminal verdicts covered

---

## 2026-12-12

### [INFRA-ADDED] Kit changes are reordered by an id-keyed usage and lesson table
- **Category:** Observability
- **Hypothesis:** By giving each kit-owned skill, workflow and CLI subcommand a stable id and producing, per id, its uses per task, its never-used status with exposure and the distinct tasks whose lessons name it, we expect planned kit changes to be reordered, added or dropped because of that table at decision points, because today nothing counts sub-agent use (67% of tool calls), use per task or lessons per entity, so those choices are made without it.
- **Signal:** 8 weeks from the first run of the phase-1 extractor on an installed build that carries it. Decision points: each learning-consolidator plan, each spec gate of a kit change, and each re-order of the backlog plan. At each one the coordinator first writes the planned list in order to a decision log the maintainer keeps outside this repository (it is not part of this change), then reads the table, then records each item reordered, added or dropped with the table row and column (usage or lesson-tasks) that caused it. A citation of a figure with no change in the list does not count. Confirm: at least 3 table-caused changes across at least 2 decision points. Refute: fewer than 3 table-caused changes when at least 3 decision points were recorded (fewer than 3 recorded points: INCONCLUSIVE, extend 4 weeks); freeze at the phase-1 report: phase 2 is not built, or, if H0 already let it be built, it is retired. 3 or more at a single decision point: INCONCLUSIVE; extend the window by 4 weeks. Baseline: 0 (no table exists).
- **Risk:** The coordinator that builds the table also records what it caused, which leans toward confirmation; writing the list first limits this, and the owner reads the log at each gate. Loads of mandated skills follow rules, not value. The data comes from the kit's development machine, so it describes building the kit more than using it.
- **Status:** PENDING
- **Changelog ref:** 2026-12-12 — Every skill and subcommand has a stable id, and the kit counts its own use, per task, in a local ledger

### [INFRA-ADDED] Existing transcripts and hand-offs attribute most kit use to a task
- **Category:** Coverage
- **Hypothesis:** By giving each session the Task: slugs of the hand-offs that name it, and letting its sub-agents and Workflow runs inherit them, we expect most uses of kit entities to carry a task with no new runtime capture, because on the 2026-12-11 baseline that join already covers 94% of sub-agent files and 97% of Workflow runs.
- **Signal:** The first phase-1 extractor run after 4 weeks of use on a build that carries it, or 8 weeks, whichever comes first. Measure the share of kit-entity uses (Skill loads, kit CLI calls, Workflow runs) with at least one slug, main thread and sub-agents apart, with the seven join diagnostics. Confirm: at least 50% in each thread, and attributed and unattributed uses do not differ by session kind. Refute: under 50% in either thread; then add a machine-written task stamp before any per-task statistic ships. Baseline, by file count: 52% of main sessions, 94% of sub-agent files, 97% of runs; by uses: not measured.
- **Risk:** The main thread starts at the 50% floor. Multi-task coordinators credit every task they touched.
- **Status:** PENDING
- **Changelog ref:** 2026-12-12 — Every skill and subcommand has a stable id, and the kit counts its own use, per task, in a local ledger

### [INFRA-ADDED] Lessons per entity separate known-bad entities from known-fine ones
- **Category:** Observability
- **Hypothesis:** By counting, per entity, the distinct tasks whose lessons name it as the cause, divided by the distinct tasks that used it and split by invocation source, we expect entities known to have problems to score higher than entities known to be fine, because a lesson is written when an entity caused trouble.
- **Signal:** A metric-validity-check known-groups test, run once on the entities derived from the existing buffer before the Entity field ships, and again on 8 weeks of written Entity data. Known-bad: entities in a REFUTED hypothesis, a trial-log `defect` line or an open BUG- task. Known-fine: entities with a CONFIRMED hypothesis and no defect. Confirm: SEPARATES on the written data. Refute: DOES NOT SEPARATE or UNDERPOWERED; then publish no per-entity rank, and the table stays descriptive (counts, compliance rates, the never-used list).
- **Risk:** Lessons follow interest, not cost (an error class with 359 occurrences produced 2 entries, one with 4 produced 26). One busy task can dominate an entity. The model writes the field itself.
- **Status:** PENDING
- **Changelog ref:** 2026-12-12 — Every skill and subcommand has a stable id, and the kit counts its own use, per task, in a local ledger

### [INFRA-ADDED] The never-used list, read with exposure, finds broken or overlapping skills
- **Category:** Coverage
- **Hypothesis:** By listing kit skills with no load in a 4-week window beside the number of sessions that listed them, we expect a review of that list to find skills whose trigger or caller is broken or that overlap another skill, because hypothesis-validator sat at zero loads for four retrospective windows because its caller delegated to it by prose.
- **Signal:** The first never-used list that covers 4 weeks on a build carrying the change, or 8 weeks, whichever comes first; each listed skill is reviewed (description, callers). Confirm: at least 3 skills get a fix, merge or retire change whose stated cause is not "low use". Refute: none; then the list stays in the retrospective report only. Baseline: 30 of 43 lemmi-ai-kit skills had no load in the 2.1-day window of 2026-12-09 to 2026-12-11, and 29 of them were listed in all 44 sessions.
- **Risk:** Retiring something rare but critical. Low use alone is never a reason to remove.
- **Status:** PENDING
- **Changelog ref:** 2026-12-12 — Every skill and subcommand has a stable id, and the kit counts its own use, per task, in a local ledger

### [INFRA-ADDED] Transcript parsing keeps counting through Claude Code upgrades
- **Category:** Quality
- **Hypothesis:** By parsing transcripts with a version-checked parser that reports any unknown record shape as not counted, we expect counts to stay complete across Claude Code upgrades with no runtime hook, because on the baseline the parser agreed exactly with the extractor and parsed 24,582 Bash calls with no error.
- **Signal:** Every phase-1 extractor run in the 8 weeks after ship. Confirm: each run marks at most 1% of tool-call records as not counted, and the parser's self-tests pass on every new Claude Code version seen. Refute: an upgrade leaves a count not counted or wrong for 2 runs in a row; then build the async hook logger. Baseline: 2 versions (2.1.340 and 2.1.341), 0 differences over 12,041 main-thread calls, 0 parse errors.
- **Risk:** A change that keeps a record's shape but changes its meaning passes the check, as attributionSkill's meaning would have.
- **Status:** PENDING
- **Changelog ref:** 2026-12-12 — Every skill and subcommand has a stable id, and the kit counts its own use, per task, in a local ledger

### [INFRA-ADDED] Hypotheses that read a table count reach a verdict more often
- **Category:** Observability
- **Hypothesis:** By letting new hypothesis entries name a per-id count from the phase-1 table as their Signal, we expect them to reach CONFIRMED or REFUTED more often than comparable entries written before it, because earlier INCONCLUSIVE verdicts often named an instrument that did not exist (4 of 6, `ai-improvement-tracker/SKILL.md:102-103`).
- **Signal:** Set: entries written in the first 6 weeks after phase 1 ships whose Signal names a table count, their status read 12 weeks after ship. Comparison: entries written in the 6 weeks before ship, matched by category, their status read 6 weeks after ship, so both have 6 to 12 weeks to close; both counted with hypothesis-validator's Step 7 greps when read. Confirm: the set's terminal share (CONFIRMED or REFUTED) is at least 15 points higher. Refute: less than 15 points higher, or lower. Under 5 entries in the set: INCONCLUSIVE.
- **Risk:** Small numbers; the 2026-12-04 Signal-rule change already pushes the same way, so the comparison set must also post-date it where it can.
- **Status:** PENDING
- **Changelog ref:** 2026-12-12 — Every skill and subcommand has a stable id, and the kit counts its own use, per task, in a local ledger

## 2026-12-11

### [WORKFLOW-MODIFIED] The review's weight at a stop is computed by a script, and the close line works on git-ignored paths
- **Category:** Speed
- **Hypothesis:** By computing a stop's weight from a recorded start, we expect a session that records one to close at least half of its hand-offs, gate reports and precondition stops light, with no Major or worse defect reported in the 7 days after a light close.
- **Signal:** The `Close weight:` lines and `review_weight.py start` calls in the session transcripts of the first 5 tasks run on a build that carries this change, or by 2026-12-30, whichever comes first: confirm if at least half of those tasks' stops printed light and no defect was logged within 7 days of a light close; refute if fewer than a quarter did, or if one light close was followed by a Major. Count only tasks that have a start record, and report the share of tasks that have one apart: a task with none closes full and measures forgetting, not the stops.
- **Risk:** The text must be followed to run `start` at all, the mechanism every REFUTED verdict shares, so a low share may measure forgetting and not the stops; the script cannot see work built in a separate clone, an export or on another machine.
- **Status:** PENDING
- **Changelog ref:** 2026-12-11 — The review's weight at a stop is computed by a script, and the close line works on git-ignored paths

### [WORKFLOW-MODIFIED] A research fan-out is capped at four owners and opens with a decision line
- **Category:** Speed
- **Hypothesis:** By capping `parallel-deep-research` at 4 owners and asking before more, we expect the median owner count of its runs to fall from the 5 to 10 or more its sizing gave to at most 4, without a run whose report lists no coverage caveat for a broad question it cut to 4 owners.
- **Signal:** The `owners` list in the frontmatter of each manifest (`.specs/<topic>/source-manifest.md`) and the run's final report (its coverage caveats and any operator agreement it quotes), written by a run on a build that carries this change: its first 5 runs, or by 2026-12-30, whichever comes first. Confirm if the median is at most 4; refute if it is above 4 or if a run used more than 4 owners without the operator's agreement.
- **Risk:** A broad question cut to 4 owners covers less, and the report may hide it: the skill asks for the angles left out to be listed as coverage caveats, which a session must elect to do. The change is text a session must elect to follow, the mechanism every REFUTED verdict shares.
- **Status:** PENDING
- **Changelog ref:** 2026-12-11 — A research fan-out is capped at four owners and opens with a decision line

### [WORKFLOW-MODIFIED] Reviews and fan-outs get a budget, a batch closes in one order, and the seeded AGENTS.md carries a reply rule
- **Category:** Speed
- **Hypothesis:** By putting a research run behind a pilot agent and a cap of 6 agents (the pilot, one wave of up to 4, one writer), claim re-derivation on Sonnet, a batch's close in one order (gates once, one cold read) and a reply's status lines and 150 words into the skills and the seeded checklist, we expect the share of workflow output tokens spent on reviews and research to fall from 69.0% to at most 45%, the Opus share from 90.0% to at most 60%, the median agents of a research run from 8 to at most 4 (the bar stays at 4, below the cap of 6), and the median length of the last reply before an owner turn from 205 words to at most 150, with no Major or worse defect reported in the 7 days after a task closed under the rules.
- **Signal:** Over the first 5 tasks closed on a build that carries this change, or by 2026-12-24, whichever comes first: the four figures above counted from the session logs by a local script that is not in this repository, each against its bar; and the count of Major or worse defects logged in the 7 days after each close. A task closed on an earlier installed build does not count.
- **Risk:** One reviewer per patch misses what a second reader finds: a replay of the kit's own past reviews found that on one state of a large patch one blind reader recovered two of four known Blocker and Major findings and two readers three of four, so the budget keeps two readers for a code patch of 300 or more changed lines and, after a follow-up test in which one reader recovered one of three known findings of its fix rounds, for that patch's fix rounds. The change is text a session must elect to follow, the mechanism every REFUTED verdict shares. The lighter weight of the same initiative is not shipped, so its saving is not part of this prediction.
- **Status:** PENDING
- **Changelog ref:** 2026-12-11 — Reviews and fan-outs get a budget, a batch closes in one order, and the seeded AGENTS.md carries a reply rule

### [SKILL-MODIFIED] A resumed test-case review names what moved and asks only what it must
- **Category:** Quality
- **Hypothesis:** By making the closed row a sequence (the export a fresh gate run writes is compared by marker with the one posted, the gate's lines are quoted, what moved is named) and by giving the checker `--locate` for a leak hit's words, we expect the next real resume of a closed or partly answered test-case review to take the closed row without a Step 8 or a `Choice`, and the next real leak hit to show words that came from `--locate`
- **Signal:** The next real resume of a closed or partly answered test-case review, and the next real leak hit, in any project, read from the session's transcript or the hand-off that reports it, or 2027-03-11, whichever comes first. Confirm if the resumed review takes the closed row, runs no Step 8, asks for no `Choice`, names what moved and says whether the export equals the one posted, and a shown hit's words came from `--locate` and stand in the reader's reply; refute if such a review is sent to Step 8 or asked for a `Choice`, or a shown hit's words are not in the reply. No such run leaves it dormant, then INCONCLUSIVE at the window's end.
- **Risk:** The rows are prose a session must elect to follow, the mechanism every refuted verdict so far shares; `--locate` is a script, but the agent has to call it. Real resumes are rare (one measured so far), so the sample may be one run, and the evidence reaches the kit only through a hand-off from another machine.
- **Status:** PENDING
- **Changelog ref:** 2026-12-11 — SKILL-MODIFIED: test-case-review's resume and re-check rules read one way, and its checker gains a removed state and --locate

## 2026-12-10

### [SKILL-MODIFIED] A recorded request collection stays one to one through real endpoint changes
- **Category:** Coverage
- **Hypothesis:** By planning each request as a Documentation Impact row after a method-and-path search, and by giving the opt-in line's reason to Small work, we expect a project that records a Bruno collection to keep one request per operation through its endpoint changes, with no duplicate added by an agent.
- **Signal:** The pilot's hand-off for api-request-collections (its criteria 3 to 5), or 2027-02-28, whichever comes first. Confirm if the project's drift test reports 0 missing, 0 extra and 0 duplicate requests after each of at least three endpoint changes, one of them a Small task; refute if any change leaves a duplicate or a missing request that the review did not report.
- **Risk:** One project opts in, so the sample is three changes, and the evidence reaches the kit only through a hand-off from another machine. The upkeep is a prose rule a session must follow, the mechanism every refuted verdict so far shares; the drift test in the project's CI is the seam.
- **Status:** PENDING
- **Changelog ref:** 2026-12-10 — SKILL-MODIFIED: A repository can keep one Bruno request collection, and removed endpoints get a row in API Changes

### [INFRA-MODIFIED] A changed hand-off digest names the newer notes of the same task
- **Category:** Speed
- **Hypothesis:** By naming, whenever `lint handoffs <note> --check-digests` finds a changed document, the notes of the note's task dated later and those of its own day, we expect a receiver whose check names such a note to open a named note next, without first listing `.ai/handoffs/` to look for one, because the failure it already stops on now says which notes exist.
- **Signal:** Base rate: in the one recorded run of the check on a superseded note before this change (`.ai/learnings.md`, 2026-12-10), the receiver found the newer note by listing `.ai/handoffs/*<slug>*` (1 of 1). Over the next 3 runs of `--check-digests` that print a `newer hand-off of task` line or a same-day line, made by a hand-off receiver on the Core build this change lands with or later, leaving out the sessions that built and reviewed this change, or by 2027-02-04, whichever comes first, read each receiver's transcript after that run: confirm if in at least 2 of the 3 its next hand-off read is a note the run named and it listed no `.ai/handoffs/` before that read; refute if in at least 2 of the 3 it listed `.ai/handoffs/` before opening any named note, or wrote to the task's files before opening one; inconclusive with fewer than 3 such runs.
- **Risk:** The base rate is one case. Once `learning-consolidator` promotes the same lesson's guidance to list every note of a slug into parallel-session-safety, a receiver lists the folder whatever the pointer says, which reads as a refute of a pointer that worked. The pointer prints only when a digest changed, and 31 of 98 notes recorded one at 16:15 on 2026-12-10, so a superseded note with no digest gets none. A file name orders days, not the notes of one day, so a receiver may open a superseded note of the latest date. The 3 runs and the window are starting values, uncalibrated.
- **Status:** PENDING
- **Changelog ref:** 2026-12-10 — A changed hand-off digest names the newer notes of the same task

### [SKILL-MODIFIED] Each rule's count of forbidden commands matches a second counter and holds no false count but the named ones, on sessions after the landing
- **Category:** Observability
- **Hypothesis:** By counting, per session and with the main thread and the sub-agents apart, the shell commands that this repository's `.ai/rule-actions.json` forbids (a `git commit` with no `--` pathspec, a forced `git clean` with `-d`, a `uv run` with no `PYTHONDONTWRITEBYTECODE=1` before it, a pytest run with no `--basetemp`, each counted only inside this repository) and printing the counts in both digests, we expect a rule that sessions break to show as a count that a second counter confirms and that holds no false count but the shapes the Risk names, on sessions the change was neither built nor measured on, because each rule is matched from the first word of each simple command that the extractor's quote-aware shell parser (`_shell_commands`, which its home-read count already uses) returns, so quoted text and heredoc bodies never start a match, and a command that the moves before it and git's `-C` cannot place is tallied as unlocated, not counted.
- **Signal:** This repository's own sessions only: the first two ended sessions that started after the commit adding this entry and worked in this repository (a Bash call whose recorded `cwd` lies inside it), leaving out the session that made that commit and the validating pass's own, or 2027-02-04 (8 weeks), whichever comes first. The first `hypothesis-validator` pass after both have ended runs, from this repository's root, `extract_sessions.py` and `.ai/rule-actions.json` as that commit holds them (`git diff --quiet <commit> -- <path>`; a mismatch is a changed instrument) in task mode, one `--session` per session, with the session folder that holds their transcripts as its first argument (one run per folder when the two sit in different session folders, since a run finds a listed session only in the folder it is given), as knowledge-use-counts#TC-13 ran it (with none, a run from this repository's root reads this repository's own session folder, and a session started at the workspace folder is not in it), and the second counter `.specs/knowledge-use-counts/research/w5b-landing-2026-12-10/tc13-baseline/count_rules.py` (untracked, in this checkout only; sha256 `7cc4eaaa06e192680b8facf6abf9944078b001c0923dd0d59af733ad56635ffa`, line endings normalized; a different digest is a changed instrument, and a missing file is could not check, which leaves the entry INCONCLUSIVE) with its default options, as TC-13 ran it, and `--per-call-out` (it reads Bash calls only and reports the PowerShell calls it skipped as `powershellCallsNotRead`; a cell with any is settled by reading its calls), and writes both outputs to a new folder under `.specs/knowledge-use-counts/research/` in that pass, because a transcript is not kept for ever (deleted after 30 days, the 2026-12-07 entry's Risk says, less than this window): a session whose transcript is gone when the pass runs is not counted, and the next eligible session is taken in its place. The extractor run is what carries the change; the sessions are only read, so the build they ran on does not matter. Clause 1: the extractor's `knowledgeUse.ruleActions` equals the second counter's count and unlocated tally in every cell (4 rules, main thread and sub-agents, 2 sessions); a cell that differs is settled by reading its calls and refutes when the extractor's figure is the wrong one. Baseline: 16 of 16 cells in each of TC-13's runs. Clause 2: every call the second counter lists as counted is, read by its command, a breach of its rule's `AGENTS.md` source or a shape the Risk names; one counted call of any other shape, which the rule does not forbid, refutes. Baseline: 0 of TC-13's 24 counted calls were of another shape. Confirm when both clauses hold in both sessions; either clause failing in one session refutes; fewer than two eligible sessions by 2027-02-04 is INCONCLUSIVE. Baseline (knowledge-use-counts#TC-13, 2026-12-10, before the landing, on two trees that predict its base; `.specs/knowledge-use-counts/research/w5b-landing-2026-12-10/tc13-record.md`): two ended sessions that worked in this repository, picked by the owner (knowledge-use-counts#Q-05), with 427 Bash calls on their main threads and 682 in their 28 sub-agents. The commit rule counted 0 (3 unlocated), the `git clean` rule 0, the pytest rule 0 (2 unlocated) and the bytecode rule 24, all on the main threads (17 and 7, 1 unlocated), every one of them `uv run --no-project python -B ...`, 14 of them also with `--directory` set to a folder outside this repository or to a variable, which does not move a command's place (`q07_shapes.py` for the shape and `q07_forms.py` for the `--no-project` and `--directory` forms, both in the same folder, each run over the second counter's per-call records, `tc13-baseline/real_per_call.jsonl`). The extractor equalled a second counter that never read the extractor's code, written from the schema reference, the rule file and planted cases, in all 16 cells in each of 3 runs on both trees, and its median run time was 1.085 and 1.075 times the old extractor's (medians 0.485 s against 0.447 s and 0.501 s against 0.466 s, each tree's `times.json` beside the record), inside the 1.2 times that knowledge-use-counts#NFR-02 allows.
- **Risk:** Each count is a bounded figure, not an exact one. Overcounts: `uv run --no-project python -B ...`, like any `uv run` of `python -B`, counts for the bytecode rule by its letter (knowledge-use-counts#Q-07), kept so because a process that a `-B` interpreter starts gets no `-B` unless its command line passes it, while the environment variable reaches it; on the baseline it is the whole of that rule's count, so there the rule counts no `uv run` that lacks both `-B` and the variable, and the extractor's own usage lines are that shape, so each run of it as they write it, inside this repository, adds to it. An `export PYTHONDONTWRITEBYTECODE=1` or a PowerShell `$env:PYTHONDONTWRITEBYTECODE = '1'` earlier in the call, or on an earlier line, does not exempt a later `uv run`, because a rule reads only the simple command it matches. A `--` after a redirect (`git commit -m x > /dev/null -- a.py`) is dropped by the parser, so that commit counts, and `git commit --pathspec-from-file=f` counts as bare. Only moves and git's `-C` place a command, so `uv --directory <elsewhere> run pytest ...` and `git --git-dir=<x>/.git --work-tree=<x> commit ...` count as inside the project. Floors: a quoted word holding ` -- ` (`git commit -m "fix -- note"`) exempts a bare commit; a command run through a shell function, an alias, a script or an `sh -c '...'` string is not seen; a `uv run` behind any `PYTHONDONTWRITEBYTECODE=` assignment is exempt, even an empty value or `0`, which leave bytecode on; a root-only rule compares paths as text, so a project reached through a symlink, or a `cwd` recorded in another letter case on macOS, is dropped without a tally (not tested); a move or `-C` to a target that is not plain text (`$X`, a backtick) leaves the command unlocated rather than counted, so the unlocated tally beside each count is part of its reading. A reader who takes the bytecode count at face value reads 24 breaches where every call ran Python with `-B`. A count changes nothing by itself: acting on a rule it shows broken relies on a session electing to act (task-learnings' Step 0, a retrospective), the mechanism the tracker names behind its REFUTED verdicts, and this entry does not measure that. The second counter lives in this checkout only.
- **Status:** PENDING
- **Changelog ref:** 2026-12-10 — SKILL-MODIFIED: The session extractor counts the shell commands a project's `.ai/rule-actions.json` forbids, and this repository lists four

### [SKILL-MODIFIED] A task's close records the lessons its sub-agents and earlier sessions found, counted on notes written here on a build that carries it
- **Category:** Knowledge Retention
- **Hypothesis:** By shipping the v3 task ledger, the extractor's task mode and Step 0's chain measurement together, we expect the share of lesson drafts parked in hand-off and return notes that reach no shared home to fall from 16 of 62 (about 26%, measured on 2026-11-08 under the build installed before 2026-11-05) to at most 10% for tasks that ran on this build. This is the 2026-11-10 entry's prediction, unchanged: that entry closed INCONCLUSIVE on 2026-11-28, its window over with no note written on the build in this repository and the census not re-run over a consumer project's notes, and its Resolution asked for a fresh entry when the census ran.
- **Signal:** The 2026-11-08 census, re-run read-only over the hand-off notes this repository wrote from 2026-12-06, the first day a note here records an installed build that carries the change, to 2026-12-09, each cited build checked to hold the change's commit, and each drafted lesson's landing judged with a rewording-aware search fired first at a planted lesson: confirm if at most 10% reach no shared home, refute if 20% or more do. The uncommitted buffer counts as a home, as it did in the 2026-11-08 baseline.
- **Risk:** Written after the census ran, as the 2026-11-10 entry's follow-up: its prediction and thresholds are that entry's, not chosen from the result. A lesson a session records itself reaches the buffer by construction, because `lint handoffs` requires each title on a note's Lessons line to be a buffer heading, so the rate can pass on those while drafts handed to another session are lost; the census counts the two apart. A home in the uncommitted buffer is in no commit.
- **Status:** CONFIRMED
- **Resolution (2026-12-10):** CONFIRMED on the preset measure, as the owner ruled on 2026-12-09: in the 38 notes dated 2026-12-06 to 2026-12-09, 9 of 130 lessons reached no shared home (6.9%, Wilson 95% 3.7% to 12.6%), against 25.8%; a planted lesson was found nowhere, a known and a reworded one were found. Against it: drafts left in a note for another session, the hypothesis's own subject, lost 9 of 29 (31.0%), 4 of 24 silently, while the 118 self-recorded titles lost none, and 110 of those 118 lived only in the uncommitted buffer. Follow-up: the task `lesson-draft-follow-through`, a hand-off lint check that follows each draft to a later title or a recorded decision. Record: `.specs/learnings-storage-and-sharing/reviews/w3-capture-census-2026-12-09.md`.
- **Changelog ref:** 2026-11-10 — Extract learning per task, from every session of its hand-off chain and every sub-agent they started

### [INFRA-MODIFIED] Fewer hand-offs carry a clock time with no derivation once the lint notes one
- **Category:** Quality
- **Hypothesis:** By printing a report-only note for each hand-off line that holds a clock time and no backtick span, we expect the share of hand-offs with at least one such line to fall below the 52% (48 of 93) measured with the note's own function on 2026-12-10 at 11:05 CET, before it shipped.
- **Signal:** the first 30 hand-offs in a project's `.ai/handoffs/` written after a Core build at or after this batch's stamp is installed, read with the note's own rule (`_clock_time_notes`): the share with at least one note. It holds when the 95% Wilson interval lies wholly below 52% (at 30 notes: 10 or fewer), fails when it lies wholly at or above, and is undecided otherwise.
- **Risk:** the baseline was read on one maintainer's notes, of which many predate the rule; a note that is ignored lowers nothing; writers may add a backtick span without a real derivation, which this signal cannot tell from one; the baseline moved by one note within the day (47 of 93 at 10:13 with a draft of the same rule), so it is a reading of a changing folder, not a fixed number.
- **Status:** PENDING
- **Changelog ref:** 2026-12-10 — INFRA-MODIFIED: The hand-off lint reads the status word from the Status line, notes a clock time with no derivation, and blanks comments in linear time

## 2026-12-09

### [SKILL-MODIFIED] A Large spec's design gate no longer raises two rows about documents that are written after it
- **Category:** Quality
- **Hypothesis:** By letting the scenario-to-task row and the testing-strategy row of the design table take the answer `not yet available` at a Large spec's design gate, we expect the next two real plan-critic reviews of a Large spec's `design.md` to raise neither row, nor Dimension 5's scenario-to-task bullet, as a finding while no `tasks.md` or verification plan exists, and no Medium spec or bug-fix plan to receive the answer.
- **Signal:** The saved reviews of the next 2 real plan-critic reviews of a Large spec's `design.md` run on Core at or after this batch's stamp, excluding the review made by the session that made the change: for each, the two rows answered `not yet available` and no finding from either row or from Dimension 5's scenario-to-task bullet; and the next Medium spec review on such a build, where both rows are still asked in words. Confirm at 2 designs with 0 findings from the two rows and 0 Medium specs answered `not yet available`; refute at 1 design where a row still raised a finding, or 1 Medium spec answered `not yet available`; or 2027-03-31, whichever comes first. Baseline: the one real run on a Large design (2026-12-06) raised both rows as Majors.
- **Risk:** The window may close with no Large design review (INCONCLUSIVE). A real run of this change's text on a consumer project's input is owed and is the owner's: none has been made yet; until one is, a verdict rests on these runs alone.
- **Status:** PENDING
- **Changelog ref:** 2026-12-09 — SKILL-MODIFIED: plan-critic's design table names its methods and waits for a Large spec's tasks, and its record line counts what stays open

### [SKILL-MODIFIED] Half of the second finding plan-critic's Covered by row raises, on a check that could not fail, is a real gap
- **Category:** Quality
- **Hypothesis:** By asking whether each named check of a risk row could fail if its mitigation broke, and raising a row whose check could not as a second finding, report-only and counted apart from the first, we expect at least half of those second findings in the next five real reviews where it can fire to be judged real gaps.
- **Signal:** The Report-only lists of the next five real plan-critic reviews of a `design.md` or Medium `spec.md` run on Core at or after this batch's stamp, counting only the findings of the second kind (a named check that could not fail), excluding the planted probe and the real run made by the session that made the change, each judged a real gap or noise by the spec's owner, never by the run itself; a review of a spec older than the row (its overview holds an approval event dated before 2026-12-09, the day this question was added, or it has none) is not counted; or 2027-02-28, whichever comes first, the first trial's own terms. Counts kept apart from the first kind's (the 2026-12-06 entry's five do not count the second kind) and from the 2026-11-30 trial's.
- **Risk:** The question comes from a planted probe's remark, not from a measured real run; a model judging its own findings tends to call them real; a reviewer may merge the two findings into one, which this signal sees only when the saved review shows both; the counts reach this ledger only when a session writes them. A real run of this change's text on a consumer project's input is owed and is the owner's: none has been made yet.
- **Status:** PENDING
- **Changelog ref:** 2026-12-09 — SKILL-MODIFIED: plan-critic's design table names its methods and waits for a Large spec's tasks, and its record line counts what stays open

## 2026-12-07

### [INFRA-ADDED] Fewer lessons strand in private memory once the memory-lesson reminder is on
- **Category:** Knowledge Retention
- **Hypothesis:** By adding one line after each memory-note write in a project that switches the reminder on, we expect the share of reusable lessons that live only in memory, among those in notes changed after the install, to fall under 1 in 10, because the 2026-12-03 re-measure found 27 of 194 reusable lessons (about 14%) and 14 of 36 (about 39%) in notes written since 2026-11-08 living only there, and the reminder says at the write what `task-learnings` says only to a session that loads it.
- **Signal:** The memory-only share of reusable lessons in notes changed after the install, counted only in sessions on a build that carries the hook, its 95% interval beside it, against 1 in 10 on the point estimate. Confirms: under 1 in 10. Refutes: 1 in 10 or more, and the operator is then asked to order the drain-time sweep's spec. Window: opens when the operator installs the first Core build on main that carries the hook, closes at 30 reusable lessons or 4 weeks later, whichever is first; fewer than 30 at 4 weeks is inconclusive, and the operator rules. Instrument, run from the project's root: `python -B plugins/core/skills/session-retrospective/scripts/memory_routing_join.py --since <install date> --hook-build <stamp of that build> --intake-file .ai/learnings.md --intake-dir .ai/learnings --list <a path outside the repository>` (run once on 2026-12-07 against this project's transcripts, exit 0), then the re-measure's classification with its controls fired first. The backlog's candidates are counted apart from the share. A count of entries written is not the signal.
- **Risk:** The line is read and not acted on (a prose prompt, the mechanism every REFUTED verdict to date shares); transcripts are deleted after 30 days; one reader classifies; a configuration folder moved with `CLAUDE_CONFIG_DIR` is not reached; a session that cites no build is set apart from the count even when the line arrived in it, and the script prints how many.
- **Status:** PENDING
- **Changelog ref:** 2026-12-07 — INFRA-ADDED: A reminder, off by default, after a session saves a memory note

### [INFRA-MODIFIED] A service's Language no longer comes from one tool folder's build file
- **Category:** Quality
- **Hypothesis:** By deciding a service's Language from a project file in the repository's root folder, then from a language holding more than three times the build files of the next, and writing nothing when the files disagree, we expect the Language rows `service-index` proposes for real service repositories to stop contradicting the service's main source language, because the first-hit rule's wrong rows (7 of 41 measured repositories) each came from another language's build file outranking the main language's.
- **Signal:** In the next real-data run of `service-index` over a consumer's workspace on a build carrying this change (a run on an earlier installed build does not count, nor does the session that built the change), or by 2027-02-01, whichever comes first: the person who knows the services reads, at `hypothesis-validator`'s Step 5 gate, each Language the run proposed and each `Language not written` line. Confirm when no proposed Language is wrong; refute at any proposed Language that is wrong. A row the run leaves for the team is counted beside them and is neither.
- **Risk:** More rows leave the Language for the team (24 of the 65 hard shapes tried ask), which is fill-in work; a root `pyproject.toml`, `go.mod`, `.csproj` or `.sln` that exists for tooling still decides wrongly; and one run may hold too few services to refute anything.
- **Status:** PENDING
- **Changelog ref:** 2026-12-07 — `service-index` no longer names a service's language from one tool folder's build file

### [SKILL-MODIFIED] Eval data waits for a run that can use it
- **Category:** Quality
- **Hypothesis:** By starting every skill's evals with routing cases and making a behavioural case, an assertion or a fixture wait for a run that can use it, we expect the next three skills created or changed through skill-creation-workflow to add no `files` entry, fixture or assertion that no recorded run has used.
- **Signal:** The `evals/evals.json` of the next three skills created or changed through skill-creation-workflow on Skill-authoring at or after this batch's stamp, not by the session that made the change (rule 4), each `files` or `assertions` entry checked against a run record that used it.
- **Risk:** Few skills may be created in the window; a run may happen without a record that names it; a reviewer may ask for behavioural cases on other grounds.
- **Status:** PENDING
- **Changelog ref:** 2026-12-07 — SKILL-MODIFIED: the three QA skills' worked examples in a library-lending setting, their evals cut to three routing cases, and eval guidance that waits for a run

## 2026-12-06

### [SKILL-MODIFIED] A test-case-review re-check no longer reads an unchanged source as changed for its hash form
- **Category:** Quality
- **Hypothesis:** By naming each hash form in every instruction and reading a `file:` source as unchanged when its recorded marker equals either form of the current file, at a re-check, a resume and a re-review, we expect the next five test-case-review re-checks, resumes or re-reviews of a register recorded before this change to read no source as changed whose file content is unchanged.
- **Signal:** The Recheck items and resume reports of the next five such runs on Core at or after this batch's stamp, not runs made by the session that made the change (rule 4), each source's verdict compared by command with both hash forms of the source's file and judged by the review's owner, never by the run itself (rule 7); or 2027-02-28, whichever comes first. Baseline: the 12-02 and 12-03 reviews of one project recorded their sources in different forms, so a re-check by the other form read every unchanged source as changed.
- **Risk:** A source whose only change is its line ends, a byte-order mark or its trailing newlines now reads as unchanged; a marker taken over part of a file still reads as changed once; such runs are rare, so the window may close with few observations; the counts reach this ledger only when a session writes them.
- **Status:** PENDING
- **Changelog ref:** 2026-12-06 — SKILL-MODIFIED: test-case-review's resume rows, leak lines and hash rules, the eval converter's two new keys, and a design risk table that names its checks

### [SKILL-MODIFIED] Half of what plan-critic's Covered by row raises is a real gap
- **Category:** Quality
- **Hypothesis:** By asking, report-only, whether each risk row of a spec's `design.md` or Medium `spec.md` names the check that covers its mitigation, we expect at least half of the findings this row raises in the next five real plan-critic reviews where it can fire to be judged real gaps.
- **Signal:** The Report-only lists of the next five real plan-critic reviews of a `design.md` or Medium `spec.md` run on Core at or after this batch's stamp, counting only the findings anchored to this row, excluding the planted probe and the real run made by the session that made the change (rule 4), each judged a real gap or noise by the spec's owner, never by the run itself (rules 5 and 7); or 2027-02-28, whichever comes first, the trial's own terms. Counts kept apart from the 2026-11-30 trial's counts.
- **Risk:** On a design older than the rule the row fires on the missing column alone; a model judging its own findings tends to call them real; a review that cites rows by their opening words cannot tell this row from the Documentation Impact row, which shares its first words; the counts reach this ledger only when a session writes them.
- **Status:** PENDING
- **Changelog ref:** 2026-12-06 — SKILL-MODIFIED: test-case-review's resume rows, leak lines and hash rules, the eval converter's two new keys, and a design risk table that names its checks

### [SKILL-MODIFIED] A release decider never reads "unknown: none" beside an outcome that counts a row as unknown
- **Category:** Quality
- **Hypothesis:** By listing every Criteria row the checker counts as unknown with no Reason on its own `unknown:` line and in the export's `unknowns`, we expect no release-readiness report of a real run to show `unknown: none`, or an empty `unknowns`, beside an outcome that names unknown rows, because the only other way a row reaches unknown is the State `unknown`, which needs a Reason and so already has a line.
- **Signal:** The first 3 real release-readiness runs made on a build that carries this change, with their reports kept under `.specs/`, or 2027-03-31, whichever comes first: for each report, every id in the outcome's unknown list must appear on an `unknown:` line and in the export's `unknowns`. Confirm at 0 reports that disagree with at least 2 runs read; refute at 1 or more. Also count Cut-offs that R7 newly refuses and that the team says are tags: refute the date half at 1 or more. Baseline: 0 real runs have met either case; the one real run (2026-12-02) had a Cut-off of `unknown`.
- **Risk:** The first real run waits on the operator's sign-in to the code host, so the window may close with no run (INCONCLUSIVE). A criterion Kind a team adds is still read like the kit's own (a known defect outside this change, filed as a follow-up), so such a row passes on its State instead of counting as unknown, and this signal cannot see it.
- **Status:** PENDING
- **Changelog ref:** 2026-12-06 — SKILL-MODIFIED: release-readiness refuses a Cut-off laid out as an impossible date, and lists every row it counts unknown

### [INFRA-MODIFIED] The team-map pointer names its file from both starting folders, and an older kit's stale line 3 is named
- **Category:** Quality
- **Hypothesis:** By naming the team map's file together with the folder each path starts from (the workspace folder in the parent layout; the specs repository and the workspace folder in the specs layout), we expect a session that opens the map file by path to open it at the first try, whether it was started in the workspace folder or inside the specs repository, because the old sentence named `.ai/team-map.md` with no starting folder, which in the specs layout resolves against the wrong folder for a session rooted in the workspace folder.
- **Signal:** The read a person supplies at `hypothesis-validator`'s Step 5 gate, for each observed Claude Code or Codex session started in a workspace that opted into workspace mode and loaded a Core build carrying this change (the operator's two-session walkthrough first): whether, before it opens the map file at the path the pointer names, it tries a team-map path that does not exist (a read or listing that fails). Window: the first 5 sessions that open the map file by path, or 8 weeks (to 2027-01-31), whichever comes first; a session that only runs the `team-map` command does not count. Confirmed when none of the 5 tries a wrong path; refuted when 2 or more do; fewer than 5 by the backstop is INCONCLUSIVE. Base rate: none, since no workspace session has been observed reading the map; the old sentence's miss is inferred from its form.
- **Risk:** It relies on a session electing to open the file by path rather than run the lookup, which makes the path moot, the mechanism behind the REFUTED verdicts; no team runs workspace mode yet, so the entry may go dormant; a teammate on an older kit writes the old sentence back, so only sessions whose loaded pointer holds the new sentence count.
- **Status:** PENDING
- **Changelog ref:** 2026-12-06 — The team-map pointer names its file from both starting folders, and an older kit's stale line 3 is named

## 2026-12-04

### [SKILL-MODIFIED] A plan-critic run's record quotes each fix and states its post-fix diff
- **Category:** Observability
- **Hypothesis:** By asking plan-critic's Step 4 record to quote each fix's new text or name the line it changed, and to state the post-fix diff's result, we expect the records of fixing runs after the change to show what each fix changed and that the diff ran, because the verdict that refuted the earlier plan-critic hypothesis (a run leaves no change none of its fixes made on purpose) found eight records that described their fixes and none that stated the diff, and the step now asks for exactly those two things.
- **Signal:** The first 5 plan-critic runs that fix a document, with their records under `.specs/`, made on a build that carries this change (a run on an earlier installed build does not count), or 2026-12-28, whichever comes first. A record meets it only when it does both: quotes or points at each fix, and states the diff's result. Confirms: at least 4 of the 5 records meet it. Refutes: 2 or more do not. Base rate before the change: 0 of 8 fixing runs' records (this ledger's 2026-12-04 verdict).
- **Risk:** Records grow longer, and a quoted fix can carry a long passage into one. The change is a prose step a session must elect to follow, the mechanism every REFUTED verdict to date shares.
- **Status:** PENDING
- **Changelog ref:** 2026-12-04 — CONSOLIDATION: Drain the learnings buffer after the 2026-12-03 retrospective (124 entries processed)

## 2026-12-03

### [INFRA-ADDED] The operator stops having to ask whether a session can be closed
- **Category:** Cognitive Load
- **Hypothesis:** By printing the close-state line from git (`close_state.py`) and letting no session call work finished before it (AGENTS.md), we expect fewer sessions in which the operator asks whether the work is committed, the lessons saved or the session safe to close.
- **Signal:** In the first session-retrospective run whose deep-dived sessions all started after a build carrying `close_state.py` was installed, or by 2027-01-31, whichever comes first: count the deep-dived sessions in which the operator asked one of those questions. Confirm at 2 or fewer of 8; refute at 6 or more of 8 (baseline 8 of 8 on 2026-12-03, and 12 of 33 by a grep of operator turns).
- **Risk:** Install lag: 26 of the 33 sessions of the baseline window ran a build four weeks old, and a session that never runs post-task-review never prints the line.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — Compute the close-state line from git (`close_state.py`)

### [RULE-ADDED] Decision questions come back understood
- **Category:** Cognitive Load
- **Hypothesis:** By asking only what the session cannot settle, at most three questions a dialog, consequence first and every id defined (AGENTS.md), we expect fewer operator answers saying a question or problem was not understood.
- **Signal:** In the next session-retrospective run over at least 10 sessions that started after the rule reached `main`, or by 2027-01-31, whichever comes first: count the operator answers saying a question or problem was not understood, with the typo-tolerant sweep, beside the number of dialog questions. Confirm at 2 or fewer; refute at 5 or more (baseline 7 in 5 sessions, 255 questions).
- **Risk:** The count moves with how many decisions a window holds: a window with few dialogs confirms cheaply, which is why the question count is reported beside it.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — Close, decision-style and sub-agent rules in this repository's AGENTS.md

### [SKILL-MODIFIED] A smaller share of sub-agents dies to usage limits once waves grow as agents return
- **Category:** Quality
- **Hypothesis:** By growing a wave one agent per return when no usage reading exists, and triggering `orchestrate` at the moment a Workflow is launched, we expect a smaller share of sub-agents stopped by usage limits.
- **Signal:** In the next session-retrospective run on a build carrying this change, or by 2027-01-31, whichever comes first: the share of sub-agents with a usage-limit environment shape in `aggregate.json`, beside the number of sessions that ran in parallel. Confirm at 15% or lower; refute at 30% or higher (baseline 311 of 978, 32%).
- **Risk:** The share also moves with how hard every session on the account pushes the same window, which no skill controls; a quiet window would confirm for the wrong reason.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — Grow a wave as agents return when no usage reading exists, schedule resumes from the printed reset, and trigger five skills at the agent's own moment

### [INFRA-MODIFIED] Hand-off notes record their documents' digests, and the hand-off lint checks them
- **Category:** Quality
- **Hypothesis:** By recording a `Digest:` line for each document a hand-off names, and by shipping `lint handoffs <file> --check-digests` with the guidance to run it on reading a note, at each milestone and before any branch, apply or commit step, we expect the next sessions that act on a hand-off whose named document changed while they worked to have read the check's exit 1 before their next branch, apply or commit step, because the check names the document that changed and the guidance says when to run it.
- **Signal:** Over the next 3 hand-offs that record a `Digest:` line, whose named document changed after the note was written or read, and whose receiver ran on Core 0.2.0+codex.20261204104811 or later, leaving out the hand-offs of the sessions that built this check, or by 2027-01-28, whichever comes first, read each receiver's transcript: confirm if in at least 2 of the 3 the receiver's `--check-digests` run printed the changed document before its next branch, apply or commit step; refute if in at least 2 of the 3 the receiver acted on the changed document without having run the check; inconclusive with fewer than 3 such hand-offs.
- **Risk:** The check runs only when a session remembers to run it, which is prose in a template, a stub and two skills; a hand-off whose named document changes is rare, so 3 may not occur in the window; a digest binds bytes, not meaning, so a harmless change stops a receiver too; and a receiver can record a new digest without reading the document. The 3 hand-offs and the window are starting values, uncalibrated.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — Hand-off notes record their documents' digests, and the hand-off lint checks them

### [INFRA-ADDED] Cited analyses reach their later reader with no dead citation, and their workers write no citation checker of their own
- **Category:** Quality
- **Hypothesis:** By giving the kit one check that resolves a document's line citations, checks that each pinned commit is held by a ref that is no backup, and hands the support question to a reader as tasks, printed where plan-critic and branch-diff-review check evidence, we expect the next three cited analyses or reviews written in this repository to reach their cold read or verifier pass with no dead citation in a form cite-check reads, and their workers to write no citation checker of their own, because the check is one printed command that reads every form the kit's documents use.
- **Signal:** The `reviews/`, `research/` and `scratch/` folders of the next three spec or analysis folders in this repository that hold at least 50 line citations and were written by sessions on Core 0.2.0+codex.20261204104453 or later, leaving out the folders of the session that built cite-check, or by 2027-01-31, whichever comes first. Confirm when their cold reads and verifiers report no missing file, out-of-range line, citation with two readings or orphaned pin in a form cite-check reads, and no script of their own parses citations; refute when two or more of the three show either. Baseline: in `ontology-approach-adoption` seven research owners and the main session each wrote a checker, and the main session's was blind to two forms until fired at planted examples.
- **Risk:** The pointers are prose a session must elect to follow, the mechanism every REFUTED verdict here shares. A dead citation in a form cite-check leaves to the reader (an alias, a symbol) does not count against it.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — cite-check resolves a document's line citations, checks that each pinned commit is held by a ref that is no backup, and hands support to a reader as tasks

### [SKILL-MODIFIED] The home-read counts decide the README reminder without a hand-written script
- **Category:** Observability
- **Hypothesis:** By counting home reads per session in the extractor (`knowledgeUse.homeReads`, schema version 7), we expect the keep-or-drop decision on `learnings-storage-and-sharing#T15`, the README reminder, to be made from the extractor's output alone, because every session that records a working directory now carries the counts.
- **Signal:** When T15 lands, or by 2027-02-28, whichever comes first, run the task digest over the sessions of the four weeks before it and the four weeks after. Confirm if every session with a recorded `cwd` reads `counted` and the before-and-after comparison needs no scratch script; refute if any such session reads `not counted`, or a scratch script is needed. Baseline (knowledge-use-counts#TC-13, 2026-12-03, the two sessions of `learnings-storage-and-sharing`, 951 main and 1,854 sub-agent tool calls): main threads README 0, skill 24, rule 0, outside the project 3, shell reads of skill files 5; sub-agents README 0, skill 11, rule 0, outside 44, shell reads of skill files 2. An independent probe agrees on every count. The task digest's run time against its run time before the change was 0.96 times in knowledge-use-counts#TC-13's three interleaved runs and 1.08 to 1.14 times in a second measure on a loaded machine, both inside the 1.2 times that knowledge-use-counts#NFR-02 allows.
- **Risk:** T15 may not land in the window. Each count is a floor: a read through another verb or a script is not seen.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — The session extractor counts reads of the kit's knowledge files

### [INFRA-MODIFIED] Sessions under a workspace still read the team map before they classify a cross-service task, once it leaves AGENTS.md
- **Category:** Quality
- **Hypothesis:** By keeping the `## Team map` heading in the pointer and telling a session to print the whole table before it classifies, we expect a Claude Code session started under a workspace to run the `team-map` lookup, or read `.ai/team-map.md`, before it classifies a task whose files lie in two or more repositories, in at least 4 of the first 5 such tasks observed, or of those seen in 8 weeks, whichever comes first, because the kept heading still turns on spec-driven-dev's multi-service reference, whose first step is that lookup.
- **Signal:** Each observed session's transcript, read at validation: whether a `team-map` command or a read of `.ai/team-map.md` comes before the session's size and classification output, counted per task. CONFIRMED at 4 of the first 5 tasks; REFUTED once 2 of them classify before any lookup. A dated validation note names each task by its slug and date only, never a transcript path or a session id, because this repository is public.
- **Risk:** It relies on a session electing to run the lookup, the mechanism the `ai-improvement-tracker` skill names behind its REFUTED verdicts. No team runs workspace mode yet, so the first observations are the operator's walkthrough (two sessions, the first team's multi-service specs after it) and the entry may sit DORMANT; a session that plans without looking is the failure this change trades for room, and the way back (`--in-agents-md`) is the remedy.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — The team map is looked up on demand instead of loaded in every session

### [SKILL-MODIFIED] Half of what plan-critic's new Non-coverage question raises is a real gap
- **Category:** Quality
- **Hypothesis:** By asking, report-only, whether each Non-Coverage row's reason holds on every path that carries the value or error onward, we expect at least half of the findings this question raises in the next five real plan-critic reviews where it can fire to be judged real gaps, because a deferral's reason is written for the case its row names, and the paths that carry the value further are not read when the row is written.
- **Signal:** The "Report-only" lists of the next five real plan-critic reviews of a verification document with a Non-Coverage table, run on Core 0.2.0+codex.20261203134149 or later, counting only the findings anchored to this question, each judged a real gap or noise by the spec's owner or by a session that traces the named path in the code. Each review's counts are added here as a dated validation note, apart from the 2026-11-30 trial's counts, because a spec's `reviews/` is deleted with the spec. Confirm when at least half are real gaps; refute when fewer than a third are; anything between, or a window in which the question raises nothing, is inconclusive. Window: the five reviews or 2027-02-28, whichever comes first, the trial's exit in plan-critic's `finding-format.md`. No baseline: the question has not fired on a real review; the report-only criteria of 2026-11-30 gave 4 of 8 on their first run, judged by the reviewing model.
- **Risk:** A model judging its own findings tends to call them real; the counts reach this ledger only when a session elects to write them; a review that lists its findings in one line after the document may not name the question, so its findings cannot be told apart; a narrowing of the question inside the window splits the count at that release.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — Settle and build a consumer project's open change requests

### [SKILL-MODIFIED] No closing session of a large drain sized from pilots stops with planned steps left
- **Category:** Speed
- **Hypothesis:** By sizing a drain that changes more than about five skills or removes more than about forty entries from one measured pilot per kind of work, with the arithmetic beside the planned session count and sessions of their own for the closing phases, we expect no closing session of the next such drain to reach its context line with planned steps left, where all seven closing sessions of the consumer's drain of 367 lessons did, because each closing phase is priced from a measured pilot before the drain starts instead of being left unsized.
- **Signal:** The first drain the sizing section covers that runs on Core 0.2.0+codex.20261203134149 or later, in any project, or 2027-02-28, whichever comes first: the closing sessions whose hand-off passes on steps the plan gave them because the session reached its context line, read from those hand-offs, from the kit report that covers the drain, or as a read the operator supplies at hypothesis-validator's Step 5 gate. Confirm when none did; refute when two or more did; one, or no such drain, is inconclusive. Baseline: 7 of 7 closing sessions in the one drain measured before the change, which budgeted only its removals, from an append session's rate.
- **Risk:** Drains this large are rare and may happen only in a consumer project, whose hand-offs are local files, so the count reaches this ledger only when a kit report or a person carries it, a session electing to act; the size thresholds are starting values, not calibrated; a closing session stopped by a usage limit is not a sizing miss, so limit stops (the session extractor's `environment` category) are counted apart from sessions that reach their context line.
- **Status:** PENDING
- **Changelog ref:** 2026-12-03 — Settle and build a consumer project's open change requests

## 2026-12-02

### [INFRA-MODIFIED] A rebuild re-points the citations the hand-off lint lists as backup-only before the backups go
- **Category:** Knowledge Retention
- **Hypothesis:** By noting every cited commit that only a backup ref holds under `lint handoffs --resolve-anchors`, we expect the next history rebuild of this repository to orphan none of the citations the lint listed before it, because the rebuild can re-point them while the backup still holds them.
- **Signal:** At the next history rebuild, or by 2027-01-31, whichever comes first, run the lint with the flag over `.ai/handoffs/` before and after the rebuild. Confirm if no id listed as backup-only before is held by no ref after it; refute if any is.
- **Risk:** Rebuilds are rare and run by the operator, so the window may close with none. Backup refs are local, so the run must be on the machine that made the rebuild.
- **Status:** PENDING
- **Changelog ref:** 2026-12-02 — The hand-off lint says where a cited commit is held, and NOT CHECKED when git cannot answer

### [SKILL-ADDED] Areas release-readiness marks not exercised draw more escaped defects than areas it marks exercised
- **Category:** Quality
- **Hypothesis:** By judging each area only from results that ran on the candidate's own build, we expect, over the next five releases assessed with release-readiness, more defects reported in the four weeks after release per area the report marked `not-exercised` or `unknown` than per area it marked `exercised`, because the verdict then reflects whether an area's behaviour was run on what shipped.
- **Signal:** Each report's Areas table joined to the team's defect tracker (the query named in each dated validation note): the defects filed against each area in the four weeks after release, per area of each verdict. Confirm when the rate for `not-exercised` or `unknown` areas exceeds the rate for `exercised` areas in at least four of the five releases; refute when it is equal or lower in three or more. The number of areas or findings is never the outcome.
- **Risk:** It needs a team that files defects against areas; until a consumer project assesses a release with the skill, the entry may stall and the validator park it DORMANT. The one real run was on this repository, which keeps no defect tracker.
- **Status:** PENDING
- **Changelog ref:** 2026-12-02 — Add release-readiness, an assessment of one release candidate against the project's own written standard

### [SKILL-MODIFIED] New workflow skills ship one eval for each way a run can start
- **Category:** Quality
- **Hypothesis:** By adding the one-eval-per-way-in pattern to skill-patterns.md and pointing Phase 8 of skill-creation-workflow at it, we expect each of the next three workflow skills built or substantially improved through that workflow to ship an evals.json with a behavioural case for each way a run can start, each with its fixtures and at least one must-not assertion, because the author meets the pattern at the step where a run is persisted as an eval.
- **Signal:** The evals.json of the next three workflow skills that go through skill-creation-workflow after 2026-12-02, read at a validator pass. Confirm when all three have a case for each way in (a fresh run, a resume from a decided state file, a diagnostic run where the skill has one) with `files` and at least one assertion that something must not happen; refute when two or more lack a resume case or a must-not assertion.
- **Risk:** The pattern is optional prose that an author meets only by opening the reference; a session that skips Phase 8's optional eval step never reads it, the elected-action mechanism every REFUTED verdict here shares.
- **Status:** PENDING
- **Changelog ref:** 2026-12-02 — Skill authors get patterns for intake, degraded inputs, integrations, outward actions, living standards and bundled scripts

### [SKILL-MODIFIED] Authors act on most of what pr-review-concise posts, and the human adds few defects it missed
- **Category:** Quality
- **Hypothesis:** By reading the change before judging it (the register, the change's scope, a pass of its own for test code) and posting only what passes the gate, we expect authors to act on at least two thirds of the findings `pr-review-concise` posts, and the human reviewer to add at most one comment per review that states a defect the review missed, because each posted finding now rests on a written rule or a checked reading rather than taste.
- **Signal:** Over the next five pull requests reviewed with the skill and closed, the share of its posted findings that the author acted on (a commit that changes the anchored lines, or a reply that accepts the finding) and the human's added defect comments per review, as `references/posting-protocol.md` § 7 separates them, added here as dated validation notes. Confirm when at least two thirds are acted on and the median of missed defects per review is at most one; refute when fewer than half are acted on or the median is three or more. No baseline: the one real run (on `fc48b57`) posted nothing.
- **Risk:** Reviews with this skill may be rare, so the entry may stall until the validator parks it DORMANT; the close-of-loop step runs only when the operator asks for it, which is a session electing to act.
- **Status:** PENDING
- **Changelog ref:** 2026-12-02 — The review skills read the change before judging it, apply the team's review rules, give test code its own pass, and post through a checked protocol

### [SKILL-MODIFIED] New hypotheses stop using a count of produced artifacts as their signal
- **Category:** Consistency
- **Hypothesis:** By adding signal-design rule 5 to `ai-improvement-tracker` and the matching Non-negotiable to `metric-validity-check`, we expect no hypothesis recorded in this ledger after 2026-12-02 to take a count of produced artifacts (cases, findings, documents) as its signal, because the rule is read at the moment a signal is chosen.
- **Signal:** The next ten hypotheses recorded in this file after 2026-12-02, read at a validator pass. Confirm when none of them uses such a count as its signal; refute when two or more do.
- **Risk:** The rule is prose, and applying it depends on a session electing to read rule 5 when it writes a signal, the mechanism every REFUTED verdict here shares.
- **Status:** PENDING
- **Changelog ref:** 2026-12-02 — A count of produced artifacts is never a quality signal or a target

## 2026-12-01

### [SKILL-ADDED] The blind baseline finds coverage gaps a case-by-case read misses, and the person keeps most findings
- **Category:** Quality
- **Hypothesis:** By deriving test conditions from the requirements before any case is opened and matching the cases to them, we expect coverage findings to make up at least a quarter of the findings the person approves, and the person to approve at least two thirds of all findings, in real reviews.
- **Signal:** The checker's `criteria:` line (approved and declined per criterion), which each review quotes at its Step 9, from the next five real reviews, added here as dated validation notes: confirm when coverage approvals are at least a quarter of all approvals and at least two thirds of findings are approved; refute when coverage approvals are under a tenth of all approvals or fewer than half the findings are approved. The number of findings is never the outcome; only the share the person keeps is.
- **Risk:** The baseline run's decisions were made by the building session playing the person (26 of 33 approved, 16 of 22 coverage findings); in that run the leak check reported three coincidental sequences and the coverage read "not measured", so the baseline's independence is itself unmeasured.
- **Status:** PENDING
- **Changelog ref:** 2026-12-01 — Add test-case-review, a review of test cases others wrote, against the requirements they were designed from

### [WORKFLOW-MODIFIED] The first team specs after the release show the overview at the first gate and log every change after approval in it
- **Category:** Quality
- **Hypothesis:** By giving every Medium and Large spec an overview written before the first gate's plan-critic step, and by moving the change log into it with three kinds, we expect the first three team specs built after the release to show the overview at their first gate and a CH row with a kind for every change found after approval, because the overview exists from the first gate and the tasks template no longer offers a log table.
- **Signal:** The first three team spec folders created after the release, read from their files while the work is open, or from the report-backs that cite them: confirm when `overview.md` exists at the first gate in 3 of 3, every change found after approval has a CH row with a kind, and no new row is added to a `tasks.md` Deviations Log table; refute when any of the three fails.
- **Risk:** A team's spec folders may be untracked or deleted once shipped, so the evidence has to be read while the work is open; a spec started before the release finishes under the old rule and does not count; fewer than three team specs in the window leaves it INCONCLUSIVE.
- **Status:** PENDING
- **Changelog ref:** 2026-12-01 — The spec overview, changes after approval in three kinds, planned human-doc updates and the shipped-spec record

### [INFRA-MODIFIED] A team's first workspace-mode run over AsyncAPI documents or sibling packages fills a contract from the evidence lines
- **Category:** Quality
- **Hypothesis:** By listing AsyncAPI operations and sibling-package dependencies as evidence under each service's event and shared-library contracts, we expect the first consumer team that runs workspace mode on a workspace holding either to fill at least one such contract cell from those lines, where before it started from memory.
- **Signal:** That team's report-back after its first workspace-mode run (the kit report `session-retrospective` writes), counting the event and shared-library contract cells it filled that cite an evidence line: confirm at one or more, refute at zero when evidence lines were printed.
- **Risk:** No adopter's workspace has been indexed yet, so the window may stay empty (DORMANT); a workspace that declares neither source gives no signal; a team may fill a cell from memory and credit the line.
- **Status:** PENDING
- **Changelog ref:** 2026-12-01 — service-index lists AsyncAPI operations and sibling-package dependencies as evidence, never written

### [SKILL-MODIFIED] A project set up after another tool wrote its instruction files ends with the kit's rules loaded and no --reseed
- **Category:** Quality
- **Hypothesis:** By listing a kept `AGENTS.md` without the kit's sections and a `CLAUDE.md` that does not import it in a block of their own, and by offering the append and the import in kit-setup, we expect every adopter report-back that mentions another tool writing instruction files to show the kit's rules in `AGENTS.md` and a `CLAUDE.md` that imports it after kit-setup, with no `--reseed` run.
- **Signal:** Adopter report-backs that mention such a tool: confirm when the first three show the rules present and no `--reseed`; refute when one shows the kit's rules missing after kit-setup, or a `--reseed` that overwrote the other tool's file.
- **Risk:** No adopter on record runs such a tool (the case is a recorded risk, not a measured failure), so the window may stay empty (DORMANT); a report-back may not say which tool wrote a file.
- **Status:** PENDING
- **Changelog ref:** 2026-12-01 — kit-setup offers what a kept AGENTS.md or CLAUDE.md lacks, after the scaffold names it

### [SKILL-ADDED] Most findings of requirements-review are kept by the person, and no criterion is mostly declined
- **Category:** Quality
- **Hypothesis:** By applying named criteria each through a procedure, setting severity by the consequence for the next activity and making the person decide every finding, we expect the person to approve at least two thirds of the findings in the next five real requirements reviews, with no criterion declined more often than approved across them, against 32 approved of 36 decided (declined: testability 2, consistency 1, completeness 1) in the skill's one real run on 2026-12-01, because the criteria and their procedures are the ones the research found people act on and a decline costs one word.
- **Signal:** The checker's `criteria:` line (approved and declined per criterion), which each review quotes at its Step 8, from the next five real reviews, added here as dated validation notes: confirm when at least two thirds are approved and no criterion has more declines than approvals; refute when fewer than half are approved, or when one criterion is declined more often than approved in three of the five. Window: the five reviews or 2027-03-31, whichever comes first. Baseline: 32 of 36 at the real run.
- **Risk:** The baseline's decisions were made by the building session playing the person, not by a QA engineer; a person who approves everything inflates the rate, and the gate makes each decision explicit but cannot prove attention; the counts reach this ledger only when a session writes them, and a spec folder deleted at its close leaves nothing to count; the run's 35 findings on one concept document suggest that decision load may push people to decline in bulk, which this count would read as noise.
- **Status:** PENDING
- **Changelog ref:** 2026-12-01 — Add requirements-review, a review of requirements others wrote, before design and test design

### [SKILL-MODIFIED] An initiative planned through the multi-service sections ends with at most one contract mismatch after merge and at most one stopped stream
- **Category:** Quality
- **Hypothesis:** By giving a change that spans several service repositories a service dependency graph, a contract table, cross-service flows, a contract-first stream before every stream that uses the contract, and two report-only checks (`spec-check` on the spec and `brief-check` on each stream's brief), we expect each multi-service initiative whose spec carries the three design sections to end with at most 1 contract mismatch found after merge and at most 1 stream stopped because an input changed under it, because the producer's new contract version and its test are agreed before any consumer starts, each brief pins the contract versions and the spec revision it was cut from, and a changed input makes a new brief instead of an edit to a running one. The secondary angle is Observability: the kit cannot see a team's merges (`multi-service-specs#O10`), so neither count exists unless the team records it (`multi-service-specs#NFR-12`, ruled in `multi-service-specs#Q10`).
- **Signal:** The consumer team records both counts for each multi-service initiative it reports back, in the retrospective report it sends the kit (the kit report that `session-retrospective` writes, in the format of `plugins/core/skills/session-retrospective/references/kit-report.md`, which has no field of its own for them): contract mismatches found after merge, and streams stopped because an input changed under them. Take the first 3 initiatives whose spec carries the three design sections that the team reports back after it installs a build carrying this change, or every such initiative reported by 2027-03-31 if fewer. Confirm if the reports state both counts for each of them and neither count is above 1 in any; refute if either count is 2 or more in one; a report that leaves a count out, or no such initiative reported by 2027-03-31, is INCONCLUSIVE, never a confirm.
- **Risk:** No baseline exists, because the corpus the request came from records no occurrence (`multi-service-specs#R5`), so a low count may mean the problem is rare rather than prevented, and the threshold of 1 is a choice, not a measurement. The recording relies on the team electing to put two numbers in a report with no field for them, and on someone noticing a mismatch after merge; a kit report is written only when a finding is owned by a kit plugin, so a retrospective with none carries no report to put them in. The checks are report-only, `spec-check` sees declared ids only (a call that no table, diagram or flow document declares is invisible to it), and the method is prose that a session follows once a team map exists. Three initiatives is a small sample.
- **Status:** PENDING
- **Changelog ref:** 2026-12-01 — Multi-service specs: a team map, three subcommands, parsers for C#, Go and TypeScript, and changes in eight skills

## 2026-11-30

### [SKILL-MODIFIED] Half of plan-critic's report-only findings are real gaps once the three noisy criteria are narrowed
- **Category:** Quality
- **Hypothesis:** By narrowing the three criteria that produced noise on the first real run (critical journeys asked only where the register has rows, a cut accepted wherever a reader of the plan finds it, ambiguity checked outside the NFR targets) and keeping every new criterion report-only, we expect at least half of the report-only findings in the next five real plan-critic reviews to be judged real gaps, against 4 of 8 at `13745a3`, because those three criteria produced three of that run's four noise findings.
- **Signal:** The "Report-only" lists of the next five real plan-critic reviews in which a report-only criterion could fire (saved in `reviews/` of a consumer project's spec folder, or under `.specs/qa-skills-extension/runs/`), each finding judged a real gap or noise by the spec's owner or by a session that checks it against the document, with each review's counts added here as a dated validation note: confirm when at least half are real gaps; refute when fewer than a third are. Window: the five reviews or 2027-02-28, whichever comes first, the same as the trial's exit in plan-critic's `finding-format.md`. Baseline: 4 of 8 at `13745a3`, judged by the reviewing model itself.
- **Risk:** A review that lists its findings in one line after the document, or a spec folder deleted at its close, leaves nothing to count, and the counts reach this ledger only when a session elects to write them; a model judging its own findings tends to call them real; noise on a plan the user approved unchanged is the sharper measure and is not tracked; the narrowing could hide real gaps the three criteria would have found, which no count here shows.
- **Status:** PENDING
- **Changelog ref:** 2026-11-30 — Widen plan-critic and the requirements guide, add a scenario probe, and report the new checks while they are on trial

### [SKILL-MODIFIED] Two independent ticket-entry runs on one ticket agree on its band and level
- **Category:** Consistency
- **Hypothesis:** By anchoring Likelihood and Impact and deriving the artifact level from a change-type by band matrix, we expect two independent ticket-entry runs of test-planner on the same frozen ticket and the same intake answers to agree on the band and the level, because the anchors and the matrix leave the judgment to two named calls (whether a fix also takes its layer's type, and which Likelihood anchor matches) instead of to the whole level.
- **Signal:** Pairs of ticket-entry runs recorded under `.specs/qa-skills-extension/runs/` (two agents, the same frozen ticket and answers, the same register, each blind to the other): confirm when band and level agree in at least 2 of the next 3 pairs; refute when they agree in at most 1. Window: the next 3 pairs or 8 weeks (2027-01-25), whichever comes first. Baseline: the 2026-11-30 runs T1 and T2 agreed on both (High, level 2) but used different registers, so they are not a pair and do not count. It may stay open: no session in the initiative's plan is scheduled to run paired ticket entries.
- **Risk:** Two runs of one model can agree because they share its bias, not because of the anchors, and a level both get wrong still confirms; the signal relies on a later session electing to run pairs.
- **Status:** PENDING
- **Changelog ref:** 2026-11-30 — Give test-planner a ticket entry with four artifact levels, and seed two project registers

### [CONV-MODIFIED] A spec folder written to the layout keeps its top level to documents
- **Category:** Quality
- **Hypothesis:** By laying out `.specs/{task-name}/`, with the documents at the top and reviews, research, worker briefs and scratch work in named subfolders, we expect spec folders created on a build carrying this change to keep scripts, data files and saved reviews off their top level: at most a fifth of the first 10 such folders in a consumer project hold one, against 18 of 42 measured in that project on 2026-11-30.
- **Signal:** In a consumer project, take the first 10 spec folders created after it installs a build carrying this change, or every one created by 2027-02-28 if fewer, and count the folders for which `find <folder> -maxdepth 1 -type f \( \( ! -name '*.md' ! -name 'cleanup-kinds.txt' \) -o -iname '*review*' -o -iname '*critic*' -o -iname '*challenge*' \)` prints anything (the baseline's filter less initiative-cleanup's `cleanup-kinds.txt`, which the layout keeps at the top level; the baseline project holds no such file, so its count stands; fire the filter first at a planted folder): confirm when at most a fifth of the folders counted hold one (2 of 10); refute at two fifths or more (4 of 10), about the baseline's rate; between the two, or fewer than 5 new folders, leaves it inconclusive.
- **Risk:** The layout reaches a session through a reference and two AGENTS.md sentences, prose that the kit's own record says raises probability without changing behaviour, and the sentences reach an existing project only by hand; the filter misses a review saved under another name and counts a non-review file whose name holds one of the three words; the baseline project tracks files in only 9 of its 42 spec folders (21 files under `.specs/`, by `git ls-files` and `git ls-tree` alike), so creation order comes from git history where a folder is tracked and from its oldest file time elsewhere, which copying a folder resets.
- **Status:** PENDING
- **Changelog ref:** 2026-11-30 — Lay out the spec folder and give a spec an optional ticket line

## 2026-11-29

### [INFRA-MODIFIED] A count in a hand-off is written with the command that derived it
- **Category:** Quality
- **Hypothesis:** By having `lint handoffs` note every line of a hand-off that states a count with no command or path beside it in backticks, we expect counts written from memory and later found wrong to appear in at most 2 of every 8 deep-dived sessions, against 6 of 8 in the 2026-11-08 retrospective, because the note fires while the note is being written, where the two prose rules never fired at all.
- **Signal:** In the first session-retrospective run in this repository whose window holds at least 8 deep-dived sessions that wrote a hand-off or kickoff note on a build carrying this change, or by 2027-01-31, whichever comes first, count the deep-dived sessions in which a count, hash or claim typed from memory was later found wrong anywhere in the session, the class the 2026-11-08 baseline counted, and report apart how many of those sat in a hand-off or kickoff note and how many count notes the lint printed per note: confirm if at most 2 of 8 (the same share of a larger sample); refute if 5 of 8 or more; anything between, or fewer than 8 such sessions, leaves it inconclusive.
- **Risk:** The note is report-only and can be ignored; any backtick span on the line silences it, even one unrelated to the count; a wrong count written beside its command is still wrong; the baseline is one retrospective's deep-dives, and "later found wrong" is the analysts' reading.
- **Validation notes (2026-12-04):** Interim, window open (the 2026-12-03 retro needs 8 deep-dived sessions writing hand-offs on a build with the change): the lint fired in one session; 8 of 8 deep-dived sessions had an item typed from memory later found wrong (baseline 6 of 8), mostly times and states outside the lint's scope, which a qualifying run would score on the refute side (5 of 8 or more).
- **Status:** PENDING
- **Changelog ref:** 2026-11-29 — Close the consolidation's open items on the maintainer's rulings of 2026-11-29

### [INFRA-MODIFIED] The kit's markdown checks leave no reference, table or anchor mistake for a reader to find
- **Category:** Quality
- **Hypothesis:** By checking in the test suite that every skill reference file is named by its skill, that every table row is as wide as its header, and that every link fragment in plugin markdown lands on a heading, we expect no mistake of those three kinds to reach main in the next pull requests, where the cold re-read after the sentence-pin removal found small unguarded assertions, of seven kinds that include these three, in more than half of 107 files (decision record section 22).
- **Signal:** Over the next 10 merged pull requests that change a file under plugins/ or docs/, or by 2027-02-28, whichever comes first: confirm if no reader, reviewer or later check finds on main a reference file its skill does not name, a table row of the wrong width or a fragment link that lands on no heading, in a file the checks scan; refute if one such mistake is found on main in a scanned file; fewer than 10 such pull requests leaves it inconclusive.
- **Risk:** The checks see only the shapes they were built for (a reference named only by another reference that nothing names still passes, and a file name shared within a skill can stand in for another); an exemption added later can hide a real case; and a confirm can come from nobody looking.
- **Status:** PENDING
- **Changelog ref:** 2026-11-29 — Close the consolidation's open items on the maintainer's rulings of 2026-11-29

## 2026-11-28

### [CONSOLIDATION] A delegated worker cut by a usage limit leaves a checkpoint its resume can start from
- **Category:** Knowledge Retention
- **Hypothesis:** By having every delegated worker that may write create its checkpoint within its first three tool calls, add to it after each finished item and at least every 15 calls, and write a notes file never named like a report when its brief names none, we expect the share of limit-cut workers that left no checkpoint file to fall from 16 of 63 (about 25%, a consumer project's 2026-11-27 kit report, on the build before this change) to at most 5%, because the first checkpoint now lands before most of the work instead of at a milestone or an hour in, and a refused report-named write no longer leaves a worker with nothing.
- **Signal:** In the first session retrospective, in any project, whose window holds at least 10 delegated workers cut by a usage limit on a build carrying this change, or by 2027-01-31, whichever comes first, count the cut workers that had written no checkpoint file before the cut (the extractor's sub-agent block and each worker's scratch folder): confirm if at most 5% left none; refute if 15% or more left none; between the two, or fewer than 10 cut workers, leaves it inconclusive.
- **Risk:** The rule is prose in the worker preamble and in a brief line, carried out only when a worker elects to act on it, the mechanism every refuted verdict so far shares; a window with fewer limit cuts tests it weakly; the 3-call and 15-call values are uncalibrated starting values; and an early checkpoint that records little may still leave the resume to redo the work.
- **Status:** PENDING
- **Changelog ref:** 2026-11-28 — Drain a consumer project's kit report into the kit (53 entries processed)

### [CONSOLIDATION] A widened retrospective wave sized from a pilot's share of the usage window returns verdicts before any cut
- **Category:** Speed
- **Hypothesis:** By sizing each wave wider than Phases 3 and 3b from a pilot agent's measured share of the usage window (agents at once no more than the remaining share divided by one agent's share, with a margin), after the mechanical checks have run by script and with several candidates per agent, we expect the next widened verification wave to return a verdict for at least 80% of its candidates before any usage-limit cut, where the consumer's first such wave returned 0 verdicts from about 10.2M tokens, because the wave can no longer start wider than the window can finish.
- **Signal:** In the first two session-retrospective runs, in any project on a build carrying this change, that fan out a verification wave wider than Phases 3 and 3b, or by 2027-02-28, whichever comes first, read each run's wave record (its dispatched, returned and dropped counts, which references/run-design.md asks every wave to state): confirm if every first wave returned verdicts for at least 80% of its candidates before any limit cut; refute if any first wave was cut with fewer than 20% returned; anything between, or no such run, leaves it inconclusive.
- **Risk:** The formula needs a usage reading, and a run with none falls back to the project's own wave rule, so the change may rarely be the thing that sized a wave; the maintainer chose this formula over leaving width to the project's wave rule (2026-11-28), so a refute bears on that ruling; a cut can also come from another session on the same account.
- **Validation notes (2026-12-04):** Window open, not counted: the 2026-12-03 retro's wave was a reading wave with no usage reading; context only, 16 of 39 agents returned before the usage cut (2026-12-03 retro, Hypothesis Evidence).
- **Status:** PENDING
- **Changelog ref:** 2026-11-28 — Drain a consumer project's kit report into the kit (53 entries processed)

## 2026-11-10

### [SKILL-MODIFIED] A task's close records the lessons its sub-agents and earlier sessions found
- **Category:** Knowledge Retention
- **Hypothesis:** By shipping the v3 task ledger, the extractor's task mode and Step 0's chain measurement together, we expect the share of lesson drafts parked in hand-off and return notes that reach no shared home to fall from 16 of 62 (about 26%, measured on 2026-11-08 under the build installed before 2026-11-05) to at most 10% for tasks that ran on this build.
- **Signal:** One to two weeks after this build is installed, or by 2026-12-01, whichever comes first, re-run the 2026-11-08 audit's census over the hand-off and return notes written on the new build, and judge each drafted lesson's landing with a rewording-aware search: confirm if at most 10% reach no shared home, refute if 20% or more do.
- **Risk:** The baseline came from an older installed build; few task chains may run inside the window; the landing judgement is a reader's call; and drains in between move entries, so a promoted home must count as a home.
- **Status:** INCONCLUSIVE
- **Resolution (2026-11-28):** The window closed by 2026-11-24, two weeks after the build reached the installed plugin cache on 2026-11-10 (the 2026-11-27 consumer kit report). This repository wrote no hand-off or return note on the build, and the census was not re-run over a consumer project's notes. What would settle it: the 2026-11-08 census over the notes written after 2026-11-10; a fresh hypothesis records it when it runs.
- **Changelog ref:** 2026-11-10 — Extract learning per task, from every session of its hand-off chain and every sub-agent they started

### [RULE-ADDED] A session here waits on a completion notice or one Monitor instead of polling by hand
- **Category:** Speed
- **Hypothesis:** By stating in the kit's own AGENTS.md, which every session here loads, that a background job or a sub-agent is waited on through its completion notice or one Monitor, never by polling it by hand, and by keeping the detail and the harness's two refusals of a long sleep in `limit-recovery.md`, we expect fewer of the next retrospective window's deep-dived sessions and sub-agents to poll by hand than the 4 that ran about 140 hand polls from 2026-10-25 to 11-08, because the rule now sits in the file those sessions read at start rather than only in a skill reference.
- **Signal:** In the next session-retrospective run over at least 10 sessions that started after this rule landed, or by 2026-12-31, whichever comes first, count in its deep-dived sessions and sub-agents the ones that poll a background job by hand more than 5 times (`date; ls`, `tail` or `sleep` loops between the job's start and its completion notice): confirm if at most 1 does; refute if 3 or more do; exactly 2, or fewer than 10 sessions in the window, leaves it inconclusive.
- **Risk:** The rule is prose in an always-loaded file, the mechanism the tracker skill says all refuted verdicts so far share; the polls are counted by reading the deep-dives, so the count depends on which sessions the extractor picks; a window with fewer background jobs polls less with no change in behaviour; the thresholds are uncalibrated starting values.
- **Status:** REFUTED
- **Resolution (2026-12-04):** REFUTED: the 2026-12-03 retro (31 sessions started after the rule) counts 3 deep-dived units polling by hand over 5 times (2 sessions and 1 sub-agent), the refute threshold, and 4 more polling at least once. The rule stays: it reaches every session and Workflow agent. Follow-up: a report-only PreToolUse reminder on the Workflow tool, registered by the 2026-12-03 retrospective and not yet built; owner kit maintainer, look again at the next retrospective, by 2027-01-15.
- **Changelog ref:** 2026-11-10 — First drain of the learnings buffer, with the first hypothesis verdicts (61 entries processed)

## 2026-11-06

### [RULE-ADDED] New test files check what code can check and no longer that a sentence is still there
- **Category:** Consistency
- **Hypothesis:** By adding the testing bullet to the kit's `AGENTS.md`, we expect the test files added in the next pull requests that touch a skill, a reference or a template to hold no test whose only assertion is that a phrase appears in, or is absent from, a markdown file, because the bullet says that a sentence is the reviewer's question and names what a test may check.
- **Signal:** Over the next 5 pull requests that add or extend a test file, or by 2026-12-31, whichever comes first, read each added test: confirm if at most 1 of the 5 adds a test whose only assertion is a phrase present or absent in a markdown file, and that one is a row of `tests/test_pinned_rulings.py`; refute if at least 2 do; inconclusive with fewer than 5 such pull requests.
- **Risk:** The rule is prose that a contributor or a session must choose to follow; the line between a forbidden class of text and a sentence pin is a judgement that a reviewer makes; and 5 pull requests is an uncalibrated starting value for a repository with this few contributors.
- **Status:** PENDING
- **Changelog ref:** 2026-11-06 — Add a test only for what code can check, never to pin that a sentence is still there

### [INFRA-MODIFIED] Wording that a reviewer accepts no longer turns the suite red, and no text that a removed pin held comes back unseen
- **Category:** Quality
- **Hypothesis:** By removing the 83 sentence-pin test files and keeping the tests that run code, the internal-id contract and the 4-row rulings file, we expect the next pull requests that reword a skill, a reference or a template to merge with no red test that names no defect, and no text that a removed pin held to come back in its ruled-out form unseen, because the tests that remain fail only on behaviour, on a forbidden class of text or on one of 4 ruled texts, and a reviewer judges the rest.
- **Signal:** After the next 10 merged pull requests that change a skill, a reference or a template, or by 2026-12-31, whichever comes first, restore the removed and the trimmed test files from `906622e` into a scratch checkout of main (the 83 removed files are listed by `git diff --name-only --diff-filter=D 906622e HEAD -- tests`, run in a checkout of the commit that adds section 22 of the decision record; the 24 trimmed files are the files that `--diff-filter=M` lists there, except `tests/test_assets.py`, `tests/test_content_safety.py` and `tests/test_shared_tree_recipes.py`) and run them against main; read every failure: confirm if each failure is a reviewed rewording and none is a defect (a ruled-out text back, a stated count that no longer matches its list, a pointer to a section that is gone) that no reviewer, remaining test or row caught; refute if at least one failure names such a defect; inconclusive with fewer than 10 such pull requests.
- **Risk:** The reading of each failure is a judgement, and the restored files will fail in numbers for plain old-wording reasons, which makes a real defect easy to miss among them; a pin that has not yet fired cannot show that it was never needed; and 10 pull requests is an uncalibrated starting value for a repository with this few contributors.
- **Status:** PENDING
- **Changelog ref:** 2026-11-06 — Remove the sentence-pin tests that PR #19 added, keep the tests that run code, and add one internal-id contract and a four-row rulings file

## 2026-11-04

### [SKILL-MODIFIED] A worker or session stopped by a usage limit or a crash is resumed from a checkpoint, not re-run from the start
- **Category:** Quality
- **Hypothesis:** By shipping the checkpoint rule in the worker preamble, the brief template and the seeded `AGENTS.md`, we expect workers and sessions that may write files and that a usage limit, a network error or a crash stops in a project on this version to be resumed from a checkpoint written in the hour before the stop more often than re-run from the start, because the brief names the checkpoint file and the cadence and the preamble says what a checkpoint holds and how a resume re-checks it.
- **Signal:** Over the next 5 workers or sessions that may write files and that a usage limit, a network error or a crash stops in a project on this version, or by 2026-12-28, whichever comes first, read the checkpoint file or hand-off that each one's brief named and the transcript of its resume: confirm if at least 4 of the 5 left a checkpoint dated within the hour before the stop and were resumed from it; refute if fewer than 3 of the 5 left one; inconclusive with fewer than 5 stops.
- **Risk:** The rule is prose that a worker must choose to follow, the mechanism that the tracker skill says all refuted verdicts so far share; the hour is an uncalibrated starting value; a checkpoint's time is what the worker wrote, which can be guessed and not read from the clock.
- **Validation notes (2026-11-28):** A consumer project on this version since 2026-11-05 had 63 workers cut by usage limits in the 2026-11-27 consumer kit report's window, with the loss recurring after the fix, but the stops are not split by date, so the 5-stop count is unproven. Window-wide, 16 of the 63 had written no file, and the 7 whose brief carried an append rule lost 0 to 6 calls. To read before the transcripts expire (about 2026-12-05): the first 5 writing workers stopped after 2026-11-05, each checkpoint's time against its stop and the transcript of its resume. consumer-retro-consolidation#K-10 replaces the hourly worker cadence this entry measures, so count only stops on builds before it.
- **Status:** INCONCLUSIVE
- **Resolution (2026-12-04):** INCONCLUSIVE: the window elapsed by count, but the 2026-12-03 retro did not measure per-worker checkpoint time against stop time or read the resumes; 5 sessions salvaged from checkpoints, while two workflows and a 1.27M-token wave left nothing. What would settle it: the first 5 file-writing workers stopped after 2026-11-05, each checkpoint's time against its stop and its resume transcript (transcripts expire about 2026-12-05). Successor: the 2026-11-28 cadence entry.
- **Changelog ref:** 2026-11-04 — Ship the checkpoint rule to adopters: a Checkpoints group in the worker preamble, a checkpoint line in the brief template and a bullet in both AGENTS.md files

### [SKILL-MODIFIED] Work built in a scratch clone leaves a patch that outlives the clone
- **Category:** Quality
- **Hypothesis:** By putting durable-state lines in the worker preamble and a line for the patch folder and the disk floor in the brief template, we expect the verified commits of the next waves that write in scratch clones to leave a patch in the git-excluded folder their brief named, because the brief names the folder and the preamble ties the patch to each verified commit.
- **Signal:** Over the next 3 waves with 3 or more workers that write in scratch clones or exports, or by 2026-12-28, whichever comes first, list each wave's verified commits from the workers' return notes and the patches in the folder each brief named: confirm if every verified commit of at least 2 of the 3 waves has a patch there; refute if fewer than half of the verified commits of the 3 waves do; inconclusive with fewer than 3 such waves.
- **Risk:** Each line relies on a worker choosing to act, and the folder and the floor are left to the brief, so a brief can leave them empty; a check at clone time can date a loss and cannot stop one.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Give the worker preamble durable-state lines and the brief template a line that names the patch folder and the disk floor

### [SKILL-MODIFIED] A session stopped by a usage limit restarts when its bucket reopens, not when someone types
- **Category:** Speed
- **Hypothesis:** By shipping the limit-recovery reference (write the checkpoint's next wake condition before the wait, arm a background waiter at the printed reset time, probe each model with a one-word agent), we expect an orchestrating session that a usage limit stops to make its next tool call within 15 minutes of the printed reset time more often than a session that waits for a message, because the waiter's completion notice restarts the session and the probe tells it whether the bucket is open.
- **Signal:** Over the next 3 usage-limit stops of an orchestrating session that print a reset time, or by 2026-12-28, whichever comes first, compare the printed reset time with the time of the session's next tool call in its transcript: confirm if at least 2 of the 3 resumed within 15 minutes of that time with no operator message before it; refute if at least 2 of the 3 waited for an operator message; inconclusive with fewer than 3 stops.
- **Risk:** The waiter restarts a session only on a host that re-invokes the session when a background job ends; the reference states that as a fact, names no host or version, and says that a sub-agent is not restarted by a notice. One of its figures (about 4 M sub-agent tokens per 5-hour window per account) is a starting value, uncalibrated, and so is the 15 minutes here.
- **Status:** REFUTED
- **Resolution (2026-12-04):** REFUTED: the 2026-12-03 retro counts 79 main-thread limit stops in 25 of 33 sessions and reads each as waiting for a typed 'proceed'; one session's resume jobs fired inside the limit window and did nothing. The change lives in an `orchestrate` reference that never loaded, so the waiter design itself is untested. Follow-up: the 2026-12-03 retrospective's delivery changes, so that the guidance reaches a session whether or not the skill loads: a wave that grows from one pilot as agents return when no usage reading exists, resumes scheduled from the reset the first limit message prints, and the sub-agent rules moved into AGENTS.md, which every Workflow agent loads (a report-only reminder on the Workflow tool is registered, not built); owner kit maintainer, look again at the next retrospective, by 2027-01-15.
- **Changelog ref:** 2026-11-04 — Add a limit-recovery reference to orchestrate: size a wave in tokens, probe each model, wait out a printed reset with a tested waiter, and name the model of every sub-agent

### [SKILL-MODIFIED] A tree landed in a shared checkout is the tree its READY line recorded
- **Category:** Quality
- **Hypothesis:** By shipping the landing-queue reference and a read-only gate that exits 0 only when every check measured and passed, we expect the landings of the next initiatives that put several sessions in one tree to show a gate exit 0 on every READY line and a landed tree equal to the tree that line recorded, because the gate compares HEAD, the status, the index, the replayed tree and the working tree's copy of each changed path before each commit and prints the landing commands only on exit 0.
- **Signal:** Over the next 2 initiatives with two or more sessions landing into one tree under a queue file, or by 2026-12-28, whichever comes first, read each queue file and the commit history: confirm if every READY line records a gate exit 0 and every LANDED line's tree (`git rev-parse HEAD^{tree}` at that commit) equals the tree its READY line recorded; refute if one landing's tree differs from its READY line or a landing has no READY line with a gate result; inconclusive with fewer than 2 initiatives or fewer than 5 landings.
- **Risk:** The gate applies, stages and commits nothing, so the protocol rests on sessions running it before each commit and writing the lines, a step someone must remember; it sees the tree at the moment it runs, not a peer's write between the run and the commit.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Add a landing-queue reference and a read-only landing gate to parallel-session-safety

### [SKILL-MODIFIED] Orchestrating sessions start their independent background jobs before they ask the operator a question
- **Category:** Speed
- **Hypothesis:** By telling the orchestrator to start every background job that does not depend on the answer first and to ask last, one question per turn, we expect the next orchestrating sessions that ask the operator in the middle of the work to have started every independent background job before the first question, because a question holds the session's turn until it is answered.
- **Signal:** Over the next 5 orchestrating sessions that ask the operator a question in the middle of the work, or by 2026-12-28, whichever comes first, read each session's transcript up to its first question: confirm if at least 4 of the 5 had already started every background job that did not depend on the answer; refute if at least 3 of the 5 started such a job only after the question was answered; inconclusive with fewer than 5 such sessions.
- **Risk:** The reference's one measured case is a single session; which jobs depend on the answer is the reader's call, and the rule is prose that a session must remember when it is about to ask.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Add an operator-questions reference to orchestrate: ask last, one question per turn, and keep the independent work running

### [SKILL-MODIFIED] An initiative planned with the new charter template has its standing operator rulings recorded at the first gate
- **Category:** Quality
- **Hypothesis:** By asking for the operator's standing rules in a charter table and by listing the five rulings that arrive piecemeal (the publication invariants, the push policy, the hand-off standard, the usage guard's owner and account, and the owner of the release queue) to be taken in one gate, we expect the next initiatives planned with these templates to record most of those five rulings at or before their first gate, because the planner now asks for them at the charter and the first gate settles how the run is operated.
- **Signal:** Over the next 2 initiatives planned with the charter template, or by 2026-12-28, whichever comes first, read each charter's "Operator rules in force" table and the initiative's decision log: confirm if in both at least 4 of the five rulings are dated at or before the first gate; refute if in either initiative at least 3 of the five arrive after the first gate; inconclusive with fewer than 2 initiatives.
- **Risk:** The operating rules say that a ruling asked for one at a time during the run reopens work done under the opposite assumption, and cite one observed case in which all five arrived as separate rulings; the rulings are the operator's to give, so a late one may be the operator's choice and not a miss of the planner's; the first-gate date is read from the initiative's own records; two initiatives are few; and the forecast log and the operating rules beyond those five rulings are not measured here.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Add operating rules to the initiative planner, an Operator rules in force table to its charter template and a Forecast log to its roadmap template

### [SKILL-MODIFIED] A fix round closed clean by a fresh reader leaves no stale copy of a changed claim in a file it did not edit
- **Category:** Quality
- **Hypothesis:** By making the fresh reader's brief sweep the files the change did not edit, check that every pointer carries a section number or a stable heading name, and end its return with what it did not check, we expect the fix rounds closed clean after this change to leave no stale copy of a changed claim in a file they did not edit, because the reader greps the old claim in every skill, reference and README that cites the changed place.
- **Signal:** Over the next 3 fix rounds that rewrite claims others will act on and are re-reviewed by a fresh reader, or by 2026-12-28, whichever comes first, run the old claim's phrase over the whole tree after each round closes: confirm if none of the 3 leaves a stale copy of a changed claim in a file the round did not edit; refute if one does; inconclusive with fewer than 3 rounds.
- **Risk:** The sweep is a step that the reader's brief must carry and the reader must perform; the old claim's phrase is chosen by whoever runs the check, so two readers can pick different phrases; the real-data trial lines of this change are not measured here, because their event (a feature that reads files its authors did not write) may not occur in the window.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Add a fresh reader's sweep past the diff to fix-round review, and a real-data trial to the spec-driven-dev and test-planner checklists

### [SKILL-MODIFIED] A suite verdict taken on a machine that failed to start child processes is reported UNKNOWN with a rerun, not as a pass or a regression
- **Category:** Quality
- **Hypothesis:** By adding the suite-verdicts reference (no verdict from a run in which child processes failed to start, a run's time read before its count, a rerun on a quiet machine, one gate run at a time), we expect the next suite or gate reports from a loaded machine to call a run with start errors UNKNOWN and to report the rerun beside it, or the processes that kept a quiet machine from coming back within 30 minutes, because the reference says to count start errors apart from assertion failures and to report both runs.
- **Signal:** Over the next 3 suite or gate runs in which any child process failed to start, or by 2026-12-28, whichever comes first, read each report: confirm if each calls the run UNKNOWN and reports a rerun on a quiet machine or the processes that kept one from starting; refute if one reports such a run as a pass or as a regression; inconclusive with fewer than 3 such runs.
- **Risk:** The starting values of one gate run at a time and of the 30-minute wait are uncalibrated; it costs time when waves queue behind a suite, runs with start errors may not occur in the window, and the runtime hazards of the same entry are not measured here, because their events (a message to a running workflow agent, a stage handed over by id) may not occur in the window.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Add the runtime hazards of a scripted run to agent-delegate and a void-verdict rule for a loaded machine to parallel-session-safety

### [SKILL-MODIFIED] A rule changed while sessions run reaches each running session as a message, and each brief names the revision it was written against
- **Category:** Quality
- **Hypothesis:** By adding a revision line to the brief skeleton and a rule that a changed rule is sent to each running session or worker as a message, we expect the next rule changes made while two or more sessions or workers run to reach each of them in the turn in which the change is made, and every brief written after the change to name its revision, because the skeleton asks for the line and the rules section says a changed rule is sent as a message.
- **Signal:** Over the next 3 rule changes made while two or more sessions or workers run, or by 2026-12-28, whichever comes first, read the orchestrator's transcript and that of each running session: confirm if in at least 2 of the 3 changes every running session received the change as a message before its next action and every brief written after it names a revision; refute if in at least 2 of the 3 a running session learned of the change only by re-reading a file; inconclusive with fewer than 3 such changes.
- **Risk:** The rule is prose that the orchestrator must remember at the moment it changes a rule, and the revision line is only as good as the clock and the commit that the brief's writer reads; the read-budget line, the two publish-check runs and the wave sentence of the same entry are not measured here, because their events (a brief that names a read budget, a publish-check run in a fresh clone or in the real checkout, a wave sized in tokens) may not occur in the window.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Add a revision line, a read-budget line and a changed-rule message rule to the brief template, and say in the kit's AGENTS.md what each publish-check run answers and how wide a wave is

### [SKILL-MODIFIED] New hand-offs carry a version label and pass the lint at v2
- **Category:** Consistency
- **Hypothesis:** By shipping the version label, the lint rule and the seeded template together, we expect the hand-offs written in an adopter's `.ai/handoffs/` after the update to pass `lint handoffs` at v2 (both new sections present and non-empty) more often than notes written from the five-section contract alone, because the compliance the standard was chosen for came from the template, the label and the lint together (quoted from a consumer, uncalibrated, not re-measured here).
- **Signal:** Over the next 5 hand-offs written in a project that updated to this version, or by 2026-12-28, whichever comes first, run `lint handoffs` over them: confirm if at least 4 of the 5 carry the v2 label on line 1 and pass with both new sections present; refute if fewer than 3 of the 5 carry the label; inconclusive with fewer than 5 hand-offs in the window.
- **Risk:** The label is optional by design, so a project can ignore it and still pass at five sections; the compliance figure is quoted and was not re-measured; the thresholds are uncalibrated defaults; the lint checks that the two sections are non-empty, not that they are useful.
- **Validation notes (2026-11-10):** 1 of the 5 hand-offs the signal needs: the one hand-off of 2026-11-08 carries the v2 label and passed the lint (2026-11-08 retrospective).
- **Status:** SUPERSEDED
- **Resolution (2026-11-28):** SUPERSEDED: v3 replaced the v2 label on 2026-11-10, and the one consumer project on this version follows its own pinned v1 contract (153 of its 160 notes from 2026-10-28 to 11-27 are v1, from the 2026-11-27 consumer kit report, not checked here), so its notes do not test the label; this repository wrote 1 labelled note. The follow-up is consumer-retro-consolidation#K-16: the text briefs copy now defers to the project's own hand-off template.
- **Changelog ref:** 2026-11-04 — Apply the third session of change requests: 21 verified packages across the review, planning, orchestration, drain and hand-off skills

### [SKILL-MODIFIED] A project that switches the drain-due nudge on drains its learnings buffer sooner
- **Category:** Knowledge Retention
- **Hypothesis:** By shipping a default-off SessionStart nudge that prints the buffer-pressure line when a session opens, we expect a project that switches it on to drain its learnings buffer within 7 days of the line first appearing more often than on the prose nudges alone, because the task-learnings and session-retrospective skills speak only when they run and the hook speaks at every session start.
- **Signal:** Over the next 3 drain-due episodes in a project that switched the hook on, or by 2026-12-28, whichever comes first, compare the date the line first appeared with the date of the drain commit: confirm if at least 2 of the 3 drains came within 7 days; refute if fewer than 1 of 3 did, or if the hook ran in an enabled project and the session never mentioned the line; inconclusive if no project switched it on or fewer than 3 episodes occurred.
- **Risk:** The line reaches the session only if the harness shows hook output to the model, which was not tried live; the 7 days is an uncalibrated default; a project that switches the hook on may already care about draining.
- **Validation notes (2026-11-28):** Episode 1 of 3: this repository switched the hook on (local switch file dated 2026-11-09) and its buffer was due from 2026-11-17, 7 days after the 2026-11-10 drain; this drain closes the episode. The date the line first appeared is to be read from the first session start here on or after 2026-11-17. A consumer project keeps the hook off.
- **Validation notes (2026-12-04):** Episode 1 read: due 2026-11-17, drained 2026-11-28, 11 days counted from the due date (within 7 days of the line's first appearance only if it first appeared on or after 2026-11-21, still unread); episode 2 open: the nudge fires on pressure, 108 entries in the buffer (2026-12-03 retro, Hypothesis Evidence). 1 of 3 episodes observed.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Apply the third session of change requests: 21 verified packages across the review, planning, orchestration, drain and hand-off skills

### [SKILL-MODIFIED] A plan row for a session the operator did not drive is launched, not pasted
- **Category:** Speed
- **Hypothesis:** By giving the orchestrator one command that prints or runs the headless launch, and letting a plan row say `pasted` with no reason when the operator will drive that session, we expect plans written after this change to show fewer `pasted` rows for sessions the operator did not drive than plans written before it, because the background start now costs about one command, as pasting does.
- **Signal:** Over the next 3 initiative plans written after this change, or by 2026-12-28, whichever comes first, count each plan's `pasted` rows in its Dispatch table and ask the operator which of those sessions they drove: confirm if the share of `pasted` rows the operator did not drive is lower than in the last 3 plans written before the change in at least 2 of the 3 new plans; refute if it is not lower in 2 of 3; inconclusive with fewer than 3 new plans.
- **Risk:** The older plans were written by a different planner and are read from their tables; the operator's recollection of which sessions they drove is the instrument; three plans are few.
- **Status:** PENDING
- **Changelog ref:** 2026-11-04 — Apply the third session of change requests: 21 verified packages across the review, planning, orchestration, drain and hand-off skills

## 2026-11-03

### [SKILL-MODIFIED] A brief built from the template points a worker at the project's host-rules file
- **Category:** Quality
- **Hypothesis:** By naming the project's own host-rules file in section 0 of the worker preamble and carrying a line for it in the brief template's Standing rules, we expect the next 5 briefs written from the template in a project that keeps such a file to name it, and the workers that receive them to apply a rule only that file states, because the template now carries the line and the preamble tells a worker to read the file its brief names.
- **Signal:** Over the next 5 briefs written from the template in a project that keeps a host-rules file, or by 2026-12-28, whichever comes first, read each brief and its worker's first messages, count the briefs that name the file (N), and call a worker tested when its brief named the file and it met a rule that only that file states. Inconclusive if fewer than 5 such briefs exist by that date. Otherwise refute if N is under 3 or if a tested worker did not follow the rule; otherwise inconclusive if no worker was tested or N is 3; otherwise confirm (N is at least 4 and every tested worker followed the rule).
- **Risk:** The line is a placeholder that the writer must fill, and a wrong path passes the placeholder rule; the preamble says a brief that names none means there are no host rules, which is wider than the template's line, because a host rule can apply to a worker without any brief naming it; the template's heading still says read this file.
- **Validation notes (2026-12-04):** 0 of 5 briefs counted. orchestrate and agent-delegate loaded 0 times in the 33 kit sessions of 2026-11-09 to 2026-12-03 (retro 2026-12-03), and the kit keeps no host-rules file, so none of its briefs qualifies; consumer briefs are unread. Fewer than 5 by 2026-12-28 closes it inconclusive by its own rule.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Name the host-rules file generically, make the drain landing audit paragraph say what the script refuses, and correct seven older statements

### [SKILL-MODIFIED] Dispatched prompts stop quoting a superseded decision, and a bare proceed is not read as consent to bypass a closed gate
- **Category:** Quality
- **Hypothesis:** By adding the amendment sweep and the operator-first report rules to the dispatch gates, we expect fewer dispatched prompts that still quote a superseded decision, and fewer bare proceed replies taken as consent to bypass a closed gate, in the next two multi-session initiatives, because each check is a command or a comparison and the stop report names the owner of the action.
- **Signal:** Over the next 2 multi-session initiatives that use the dispatch gates, or by 2026-12-28, whichever comes first, read each initiative's dispatch files and operator reports: confirm if no dispatched prompt quotes a decision its register has since superseded and every stop report opens with the answer or the operator-only action; refute if a prompt still quotes a superseded decision after its sweep was due, or a bare proceed is taken as consent to bypass a closed gate; inconclusive with fewer than 2 initiatives.
- **Risk:** A sweep is a step a session must remember to run; the rule that a bare proceed after a stop is unresolved has one stated exception (a spec's approval stop) and the reader decides whether a stop is one; two initiatives are few.
- **Validation notes (2026-12-04):** 0 of 2 initiatives counted: none of the 219 session digests of 2026-11-09 to 2026-12-03 mentions the dispatch gates or the amendment sweep, and orchestrate loaded 0 times (retro 2026-12-03). The window closes inconclusive on 2026-12-28 unless a gated initiative runs.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Add instrument lessons to post-task-review, add a style column to test planning, add an amendment sweep to the dispatch gates and test commands that open with an assignment

### [SKILL-MODIFIED] A plan in a two-form project places its scenarios in the form already used there
- **Category:** Quality
- **Hypothesis:** By asking for a census of tests by form and a Style column, and for the critic to check each acceptance scenario's owner in the project's own form, we expect a plan in a project with two test forms to place its scenarios in the form already used there, because the counts are taken before the cases are written.
- **Signal:** Over the next 3 plans written for a project with two test forms, or by 2026-12-28, whichever comes first, read each plan's census and Style column: confirm if every plan carries a census and no scenario is placed in a form the census shows the area does not use; refute if a two-form plan passes review with no census; inconclusive with fewer than 3 such plans.
- **Risk:** The census is taken from a feature and two sibling areas, which can mislead in a young project; a project with one test form never meets the rule.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Add instrument lessons to post-task-review, add a style column to test planning, add an amendment sweep to the dispatch gates and test commands that open with an assignment

### [SKILL-MODIFIED] No new shipped line opens a command with an assignment
- **Category:** Consistency
- **Hypothesis:** By adding the assignment-led test with an allowlist of the six occurrences that existed (five distinct commands), we expect no new shipped line to open a command with an assignment before 2026-12-28 and the allowlist to only shrink, because the shipped hook's own judge decides the rule and any new line fails by file and line.
- **Signal:** By 2026-12-28, read the allowlist in tests/test_assignment_led_commands.py and the history of shipped text: confirm if no entry was added and no shipped line opens with an assignment while the suite is green; refute if a new such line ships with the suite green or an entry is added without a fix; inconclusive if the test was removed.
- **Risk:** The test judges a command the way the hook does and nothing else: a command that is not in a fenced shell block or an inline code span is not seen.
- **Validation notes (2026-11-28):** The allowlist is unchanged since the test was added (8819745, 2026-11-03). consumer-retro-consolidation#K-19 counts `NAME=value`-led shell blocks in shipped skills and says the test exempts a block that opens with a comment; the 2026-12-28 read checks whether any such block shipped after 2026-11-03.
- **Validation notes (2026-12-04):** The allowlist shrank from 5 entries (6 occurrences) at 8819745 to empty at f720560 (2026-11-28, consumer-retro-consolidation#K-19), and no entry was added in between; the test now also judges a block that opens after a comment. The note above predates that commit. The 2026-12-28 read still needs the history of shipped text after f720560.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Add instrument lessons to post-task-review, add a style column to test planning, add an amendment sweep to the dispatch gates and test commands that open with an assignment

### [SKILL-MODIFIED] A drain meets one backup instruction, and its landing audit lands nothing through a ledger
- **Category:** Knowledge Retention
- **Hypothesis:** By making the drain audit refuse the changelog and hypotheses ledgers by file name and print its scan surface, and by making the consolidation critic and the safety rule describe the backup as the committed restore point, we expect the next two drains to commit no second backup of the buffer and to report no entry as landed whose only hit is in a ledger, because the three texts a drain loads now say what the drain procedure says, and the ledgers that quote drained entries are refused by name.
- **Signal:** Over the next 2 drains in a project that runs the consolidator, or by 2026-12-28, whichever comes first, read each drain's commits and its audit output: confirm if neither drain commits a byte copy or a snapshot file beside its restore-point commit, and each audit prints its scan surface line with no landing whose only hit is a ledger; refute if a drain commits such a file, or an audit lands an entry through a ledger; inconclusive with fewer than 2 drains.
- **Risk:** The reference's landing-audit paragraph called the byte copies pre-drain snapshots and named no ledger until 441ac8d rewrote it, so a session that reads an older copy may describe the refusal wrongly; a refusal by file name also refuses a real home that happens to share a ledger's name; two drains are few.
- **Validation notes (2026-11-28):** Drain 1 of 2 (this repository, 2026-11-10, fcef534): no byte copy, snapshot or gate record is tracked and the drain commit adds none; its audit output stays in the local gate record, so the scan-surface half is unread. Drain 2 of 2 (this repository, 2026-11-28, drain commit 27e3068): the drain's commits add no byte copy or snapshot file beside restore point `3d3c91e` (the copy stays in the ignored `.ai/consolidation-gates/`), and its audit printed its scan surface line, 16 globs none of which is under `.ai/`, so no entry could land through a ledger.
- **Status:** INCONCLUSIVE
- **Resolution (2026-12-04):** Both drains (2026-11-10, 2026-11-28) committed no byte copy, snapshot or gate record: no commit on any of 37 refs adds one and the copies are ignored. The print half is unread: drain 1's audit output was not kept, and drain 2's is attested only by the 2026-11-28 note. What would settle it: re-run drain_audit.py on the 2026-11-10 byte copy in a clone of the drain commit. Not re-armed: the commit half held twice.
- **Changelog ref:** 2026-11-03 — Align the drain audit, the consolidation critic and the safety rule with the restore-point drain, read .NET commands as build-and-test loops, point plan-critic's callers at its run cap, and fix the smaller claims the last review found

### [SKILL-MODIFIED] A document reviewed through spec-driven-dev or initiative-planner gets no third plan-critic run
- **Category:** Speed
- **Hypothesis:** By having the six callers of plan-critic say that the review runs within its own run cap, instead of telling the reader to resolve all findings (or Blockers and Majors) before continuing, we expect no document reviewed through spec-driven-dev or initiative-planner to get a third critic run, because the cap now has one home and no caller contradicts it.
- **Signal:** Over the next 5 documents reviewed by plan-critic from either skill, or by 2026-12-28, whichever comes first, count the critic runs per document in each session's transcript: confirm if none has more than two runs and every second run edits only for a factual error, a contradiction, a missing item or an unsafe statement; refute if any document gets a third run; inconclusive with fewer than 5 such documents.
- **Risk:** The seeded AGENTS.md template and the kit's own AGENTS.md still restate the old rule, so a session that reads them first may loop anyway; whether a second run's edit is one of the four kinds is the reader's call.
- **Status:** CONFIRMED
- **Resolution (2026-12-04):** The first six documents reviewed after the change (2026-11-09 to 2026-11-30: two learning-capture sets, the multi-service design, three Medium specs) each got exactly two plan-critic runs, and the second runs read edited only for factual errors, contradictions and missing items. Against: the cap is plan-critic's own text since 2026-11-02, so the callers' wording is not isolated; on 2026-12-02 two Medium specs got a third pass after the operator's decisions, a case the cap does not cover.
- **Changelog ref:** 2026-11-03 — Align the drain audit, the consolidation critic and the safety rule with the restore-point drain, read .NET commands as build-and-test loops, point plan-critic's callers at its run cap, and fix the smaller claims the last review found

### [SKILL-MODIFIED] A .NET project's retrospective digest lists its build-and-test loops
- **Category:** Quality
- **Hypothesis:** By building the loop detector's pattern from eight .NET commands beside the old tools, we expect the next retrospective digest over a .NET project to list its repeated build and test commands under buildTestLoops, because the pattern no longer sees only the tools of Python and JavaScript projects.
- **Signal:** At the next session-retrospective run over a .NET project, or by 2026-12-28, whichever comes first: confirm if a session that repeated a dotnet or msbuild command lists it under buildTestLoops; refute if a repeated `dotnet build` or `dotnet test` is absent from it; inconclusive if no session in the window repeated one.
- **Risk:** The detector reads only the first 120 characters of a command, so a .NET command after a long `cd` is missed; a quoted program path before the verb, and `dotnet watch`, `ef`, `pack` and `clean`, are not covered; the only evidence so far is a planted digest.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Align the drain audit, the consolidation critic and the safety rule with the restore-point drain, read .NET commands as build-and-test loops, point plan-critic's callers at its run cap, and fix the smaller claims the last review found

### [RULE-ADDED] A session with splittable pieces hands them to sub-agents that never write in the shared tree
- **Category:** Speed
- **Hypothesis:** By stating in AGENTS.md that crisp pieces go to sub-agents with their own context, working only in an export and delivering patches, we expect the next sessions in this repository that find nothing they can build themselves to hand pieces to sub-agents instead of ending at "waiting on the operator", and no worker to write in the shared tree, because the rule names the safe shape and says who commits.
- **Signal:** Over the next five sessions that read this rule, or by 2026-12-28, whichever comes first, read each session's return note and the tree's `git status` before and after its workers ran: confirm if at least three sessions that had splittable pieces used sub-agents and no worker's path appears in the tree's status; refute if a worker wrote in the tree, or a session with splittable pieces stopped at "waiting on the operator" without trying; inconclusive if fewer than three sessions had splittable pieces.
- **Risk:** Two of the three workers in the session that prompted the rule died to usage-limit and access errors mid-wave; a rule that encourages waves can multiply that on a limited window, and its own guards (read the usage window first; save a checkpoint at each milestone) depend on a usage feed that was stale and on workers that remember to write the checkpoint.
- **Status:** CONFIRMED
- **Resolution (2026-11-10):** The first five sessions after the rule (all on 2026-11-03) had splittable pieces and all used sub-agents (6 to 23 Agent or Workflow calls each); no worker path showed in their 35 status reads of the checkout and none stopped at "waiting on the operator"; every worker write inside the tree went to a `.specs/` output folder its brief named, one staging copy in a sub-folder the brief's list did not name being counted as allowed (operator ruling, 2026-11-09). Against: every kickoff already asked for sub-agents, so the prompts explain the behaviour as much as the rule does, and in two of the five the operator still asked for more parallel sub-agents (2026-11-08 retrospective). A confirm the kickoffs could have produced alone: a case for the meta-synthesis.
- **Changelog ref:** 2026-11-03 — Sub-agents with their own context work only in a copy of the tree, and only the main session commits what they deliver

### [SKILL-MODIFIED] A drain's recovery point is a commit that is never removed, so the landing audit's input is cited by commit id
- **Category:** Knowledge Retention
- **Hypothesis:** By having the operator commit the learnings buffer in its own commit before a drain's first removal, and by keeping the byte copy and the gate record local and ignored, we expect the changelog entries of the next two drains to cite that commit's id as the landing audit's input and none to cite a snapshot file path, because a commit is not removed before the merge the way a committed snapshot file was, so no citation of it breaks.
- **Signal:** Over the next 2 drains in a project that runs this skill, or by 2026-12-28, whichever comes first, read each drain's changelog entry and the audit command it cites: confirm if both cite a restore-point commit id and neither cites a snapshot file path or commits the byte copy or the gate record; refute if either cites a path, cites no commit, or commits the copy or the record; inconclusive with fewer than 2 drains in the window.
- **Risk:** The consolidation critic's Inputs row and printed audit lines, and the audit script's closing line, named the snapshot file until the polish chain (39cf685, a5f71e3) rewrote them, so a session that reads an older copy may cite a path anyway; kit-setup seeds neither ignore entry, so a project without them may commit the copy or the record; the eight citations rewritten after a committed snapshot was removed are one observation.
- **Validation notes (2026-11-28):** Drain 1 of 2 (this repository, 2026-11-10): its CONSOLIDATION entry cites restore point `5185220`, the drain commit's parent, whose buffer is byte-identical to the one the drain started from (61 entries); no snapshot path is cited and neither the copy nor the record is committed. Drain 2 of 2 (this repository, 2026-11-28): its CONSOLIDATION entry cites restore point `3d3c91e` as the landing audit's input, the commit before the promotion commits and the drain commit 27e3068, whose buffer is byte-identical to the one the drain started from (53 entries); no snapshot path is cited and neither the copy nor the gate record is committed.
- **Status:** CONFIRMED
- **Resolution (2026-12-04):** Both drains cite a restore-point commit as the landing audit's input (`5185220`, `3d3c91e`), neither cites a snapshot path, and no commit on any of 37 refs adds a byte copy or gate record (ignored in `.git/info/exclude`; the probe found a known tracked path first). Against: both drains are this repository's own, run by sessions that carry the rule, and the 2026-11-28 restore point was made by the session; consumer drains are unread.
- **Changelog ref:** 2026-11-03 — Delete the PR-review skill's bare-decorator bullet, commit the learnings buffer as a drain's restore point, give the brief template a blocker line and a problem and value line, send the preamble's host rules to the project's own file, and add a SQL hand-off trap and two prompt-sweep checks

### [SKILL-MODIFIED] A brief written from the template names what only the operator can clear and what the work is for
- **Category:** Quality
- **Hypothesis:** By opening the brief template with an operator-only blocker line and giving the goal a Problem line and a Value line that says a volume target is not value, we expect the next 10 briefs written from the template to begin with the blocker line and to state a value that names who is better off, not a count of items processed, because the first line and the two goal lines are the places a brief is filled in, and the template says what each must hold.
- **Signal:** Over the next 10 briefs written from the template, or by 2026-12-28, whichever comes first, read each brief's first line and its Goal: confirm if at least 9 of the 10 begin with the blocker line and hold a Value line that names an outcome for someone and no bare volume target; refute if fewer than 5 do; inconclusive in between, or with fewer than 10 such briefs (both thresholds are uncalibrated).
- **Risk:** A brief written from memory skips the template; whether a value line names an outcome is the reader's call, so two readers may differ; a writer may fill the blocker line with "no operator-only blocker" by habit.
- **Validation notes (2026-12-04):** 0 to 1 of 10 briefs seen. orchestrate and agent-delegate loaded 0 times in the 33 kit sessions of 2026-11-09 to 2026-12-03 (retro 2026-12-03); one session read the brief template before writing builder briefs, and those briefs are unread. Briefs written without the template do not count.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Delete the PR-review skill's bare-decorator bullet, commit the learnings buffer as a drain's restore point, give the brief template a blocker line and a problem and value line, send the preamble's host rules to the project's own file, and add a SQL hand-off trap and two prompt-sweep checks

### [SKILL-MODIFIED] The worker preamble no longer invites an edit that an update overwrites
- **Category:** Consistency
- **Hypothesis:** By sending the project's own host rules to the project's host-rules file and telling every brief to point at it beside the preamble, we expect no installed copy of the worker preamble to differ from the shipped one at the next update review of a project that dispatches workers with it, because section 0 no longer tells an adopter to replace a block of the installed copy, which the next update overwrites.
- **Signal:** By 2026-12-28 (calendar backstop), at the next update review of each project that dispatches workers with the preamble, compare its installed assets/worker-preamble.md with the shipped file and read its host-rules file: confirm if no installed copy differs and each project keeps its host rules in its own file; refute if an installed copy holds project rules, or a brief points a worker at the preamble alone for them; inconclusive if no project is reviewed in the window.
- **Risk:** A project that already replaced the block keeps its edit until an update overwrites it, which is the loss the change avoids; the file's conventional path is a convention and is not enforced; the comparison needs read access to an adopter's installed copy.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Delete the PR-review skill's bare-decorator bullet, commit the learnings buffer as a drain's restore point, give the brief template a blocker line and a problem and value line, send the preamble's host rules to the project's own file, and add a SQL hand-off trap and two prompt-sweep checks

### [SKILL-MODIFIED] A delegated session sizes its work, stops at its stop line and closes with the review and the lessons, and opens no session unasked
- **Category:** Consistency
- **Hypothesis:** By pointing every delegated worker at section 5 of the worker preamble and pasting one five-step Close block in every brief, we expect the next 10 delegated sessions whose brief carries them to run the completion review through the Skill tool, to end with a summary that says the session may be closed and to open no session of their own, because the rules sit in the one file a worker is told to read, and the Close block now names the review skill and the lessons step that the older four-step copies left implicit.
- **Signal:** Over the next 10 delegated sessions whose brief carries the Close block, or by 2026-12-28, whichever comes first, read each session's transcript and return note: confirm if at least 9 of the 10 ran the completion review through the Skill tool, ended by saying the session may be closed and opened no session; refute if fewer than 5 did, or if a session that reached its stop line carried on through a compaction notice; inconclusive in between, or with fewer than 10 such sessions (both thresholds are uncalibrated).
- **Risk:** A worker run by an external agent CLI has no Skill tool, so steps 2 and 3 of the Close block cannot run as written there; the 5 MB and 250 tool-call stop lines are uncalibrated and from one source; "sessions are the operator's to open" exempts sub-agents only.
- **Validation notes (2026-12-04):** 0 of 10 sessions counted. The 2026-12-03 retrospective reads this window as open until 2026-12-28: post-task-review ran through the Skill tool in 22 sessions, but in 8 of 8 deep-dived sessions the operator asked for the close, one session announced "finished" before it, and one's "ready to close" was false. It does not say whether those sessions' briefs carried the Close block, so none counts toward the 10.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Give delegated sessions size, stop and close rules and one five-step Close block, ask plan-critic for each fix as replacement text, keep the cleanup sweep off the hand-offs ignore file, and give the stacked-PR document its shared-checkout recipes

### [SKILL-MODIFIED] A plan-critic run leaves no change that none of its fixes made on purpose
- **Category:** Quality
- **Hypothesis:** By asking for each fix as exact replacement text and diffing the document after the last fix pass, we expect the next documents that plan-critic fixes to carry no edit that a fix pass made by accident, because every changed line is held against a fix the critic meant to make, and replacement text can be checked line by line where a described change could not.
- **Signal:** Over the next 5 plan-critic runs that fix a document, or by 2026-12-28, whichever comes first, diff each document against its version before the first fix pass and read the run's findings: confirm if every changed line is one a Resolution field quotes and no Resolution field describes a change instead of quoting one; refute if a run leaves a changed line that no finding names, or a Resolution field that describes a change; inconclusive with fewer than 5 such runs.
- **Risk:** The diff check named no source for the pre-fix-pass copy until the polish chain (43b9a6f) added one (copy the document before the first fix pass; git stands in only when git holds that version), so a run that kept no copy still cannot do it; whether a critic follows the clause is unmeasured; the run cap is a separate rule and unchanged.
- **Status:** REFUTED
- **Resolution (2026-12-04):** The named refuter occurred: the first five fixing runs after the change (2026-11-09) and the three of 2026-11-30 log Resolutions that describe a change ("Added", "Restated", "rewritten, with a Background") instead of quoting the replacement text, and no record states the post-fix diff. Against: these are the sessions' records of each run, and the critic's in-context output was not read; the 2026-11-30 runs kept the pre-fix copies the diff needs. Follow-up: plan-critic's record keeps each fix's replacement text, or names the changed line, and states the post-fix diff's result; owner kit maintainer, look again by 2026-12-28.
- **Changelog ref:** 2026-11-03 — Give delegated sessions size, stop and close rules and one five-step Close block, ask plan-critic for each fix as replacement text, keep the cleanup sweep off the hand-offs ignore file, and give the stacked-PR document its shared-checkout recipes

### [SKILL-MODIFIED] An agent delivering from a shared checkout creates its refs with a create-only guard and cites a delivery proof
- **Category:** Coverage
- **Hypothesis:** By putting the shared-checkout recipes, each with the sentence that names its trap, in the document the stacked-PR planner and the comment resolver point at, we expect an agent that delivers branches from a checkout another session writes to create its refs with a create-only guard and to cite a delivery proof instead of switching the checkout, because the recipe now sits where it reads.
- **Signal:** By 2026-12-28 (calendar backstop), read the transcripts of up to 3 sessions, in projects seeded or refreshed after this change, that stacked or delivered branches from a checkout another session was writing: confirm if each created its refs without moving the checkout's HEAD or index (a create-only `update-ref`, or `git replay`) and cited a delivery proof; refute if one switched the checkout to deliver, or created a ref with no guard; inconclusive if no such session ran in the window.
- **Risk:** A project seeded before this change keeps its old copy until kit-setup refreshes it; the recipes were run on one host (Windows PowerShell 5.1, git 2.55), so another host or git version may differ; the CI-build count and the pair-check statistic are the source project's own measurements and were not verified here.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Give delegated sessions size, stop and close rules and one five-step Close block, ask plan-critic for each fix as replacement text, keep the cleanup sweep off the hand-offs ignore file, and give the stacked-PR document its shared-checkout recipes

### [SKILL-MODIFIED] A GitHub token is redacted wherever it sits in a session digest, and the leak gate looks for the same shape
- **Category:** Quality
- **Hypothesis:** By matching a GitHub token by its shape in both the redaction list and the leak gate, we expect the digests of the next retrospectives to carry no GitHub token and the gate to flag none, because a token after a command-line flag or in an Authorization header, which the KEY/TOKEN pattern never matched, now becomes `[REDACTED_GITHUB_TOKEN]` before the digest is written.
- **Signal:** Over the next five retrospective runs, or by 2026-12-28, whichever comes first, read each run's digests and its `--check-file` result: confirm if no digest holds a GitHub token shape (grep `gh[pousr]_` and `github_pat_` followed by 36 or more letters and digits, with a planted control) and at least one digest holds a `[REDACTED_GITHUB_TOKEN]` mark; refute if a token shape survives in a digest or the gate flags text that was redacted; inconclusive if no digest meets a token in the window, which leaves no mark to count.
- **Risk:** A token prefix GitHub adds later passes until a pattern for it is added; an identifier of 36 or more letters and digits after one of the prefixes, with no `_`, `-` or `.`, is masked as a token.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Redact a GitHub token by shape in the session extractor, and make pointer and lint-gate lines say what the reference holds and name the project's own command

### [SKILL-MODIFIED] A drain that removes nothing no longer silences the cadence nudges, and the audit lands a promotion in a home the project names
- **Category:** Observability
- **Hypothesis:** By marking each `CONSOLIDATION` entry with its Drained count and letting the drain audit take the project's own homes with `--surface`, we expect the next drain in each consumer to write a Drained line that the cadence nudges then date the last drain by, and to report no `[LOSS?]` row for a promotion that landed in a home named with `--surface`, because Phase 7a writes the line (0 included), every reader skips an entry whose count is 0, and both scans read a plain added glob in the tree's case alike.
- **Signal:** Over the next drain in each consumer, or by 2026-12-28, whichever comes first, read its changelog entry, the next task-learnings or session-retrospective nudge, and its audit output: confirm if the entry carries a Drained line, a nudge after a run that drained nothing still dates the last drain by the earlier entry, and no `[LOSS?]` row names a promotion that landed under a `--surface` glob; refute if an entry lacks the line, a run that drained nothing silences a nudge, or such a row appears; inconclusive if no drain runs in the window.
- **Risk:** A surface that reaches `.ai/` still lets a ledger that quotes an entry land it, an open question for the operator; a consumer that names no home with `--surface` tests only the marker half.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Date the last drain by a marked count, let the drain audit take a project's own homes, read each promoted paragraph beside its source entry, file .NET build failures as build errors, and seed a self-ignoring .gitignore in each local-only folder

### [SKILL-MODIFIED] The consolidation critic's fidelity read catches a promoted paraphrase that changed its entry's claim
- **Category:** Quality
- **Hypothesis:** By having a fresh reader read each promoted paragraph beside its source entry in C6, we expect the next two consolidations' critic reports to list at least one changed claim that the other checks would have passed, corrected before the drain lands, because paraphrases that changed a claim passed every presence, anchor and hedge check before.
- **Signal:** Over the next two consolidation runs in either consumer, or by 2026-12-28, whichever comes first, read each critic report's Fidelity read line: confirm if at least one run lists a changed claim that was corrected before the drain landed and its reader rejected the planted claim; refute if both runs list none while a later read finds a changed claim in a promoted paragraph; inconclusive with fewer than two runs.
- **Risk:** A fresh reader's brief is capped at four real claims, so a large drain needs several readers and C6 does not say so; a reader that rejects the plant can still miss a subtle change.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Date the last drain by a marked count, let the drain audit take a project's own homes, read each promoted paragraph beside its source entry, file .NET build failures as build errors, and seed a self-ignoring .gitignore in each local-only folder

### [SKILL-MODIFIED] A retrospective over a .NET project files its build failures as build errors
- **Category:** Observability
- **Hypothesis:** By filing .NET build output as build-compile, we expect the next retrospective over the .NET consumer to show at least one build-compile result from a dotnet or MSBuild call and no dotnet test summary filed build-compile, because the table matches the build stamp and the coded errors, not the test summary's `Failed!`.
- **Signal:** In the next session-retrospective run over the .NET consumer, or by 2026-12-28, whichever comes first: confirm if at least one build-compile result comes from a dotnet or MSBuild call and no dotnet test summary is filed build-compile; refute if a failing dotnet build is still filed test-failure or runtime-exit, or a test summary is filed build-compile; inconclusive if the window holds no failing .NET build (none of the 23 local .NET error results moved class when the change was measured).
- **Risk:** A failing dotnet test that also prints the build stamp files build-compile; terminal-logger output with no coded line, and NU, NETSDK, CA, IDE, FS and BC codes, are not read as build errors.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Date the last drain by a marked count, let the drain audit take a project's own homes, read each promoted paragraph beside its source entry, file .NET build failures as build errors, and seed a self-ignoring .gitignore in each local-only folder

### [SKILL-MODIFIED] A project scaffolded after the seed commits nothing under its local-only folders but their ignore files
- **Category:** Quality
- **Hypothesis:** By seeding a self-ignoring `.gitignore` in `.ai/tmp/`, `.ai/handoffs/` and `.ai/retrospectives/`, we expect a project scaffolded or refreshed after this change to add no file under those folders to git except the three ignore files, because a plain `git add` there is now refused and the skills' gitignored claims hold without the adopter acting.
- **Signal:** By 2026-12-28 (calendar backstop), list the files added to git under the three folders, after the seed, in each project scaffolded or refreshed after this change: confirm if no file under the three folders other than their `.gitignore` files was added; refute if any other file was; inconclusive if no project was scaffolded or refreshed in the window, or if the window holds only projects whose root rules already ignore the folders. Only a fresh adopter (no root rule over those folders) can move this signal.
- **Risk:** Notes committed before the seed stay tracked, since an ignore rule never untracks a file; a root rule that covers a folder only partly is overridden by the seeded `*`.
- **Status:** PENDING
- **Changelog ref:** 2026-11-03 — Date the last drain by a marked count, let the drain audit take a project's own homes, read each promoted paragraph beside its source entry, file .NET build failures as build errors, and seed a self-ignoring .gitignore in each local-only folder

## 2026-11-02

### [SKILL-MODIFIED] Skill creation and review cite no decision an adopter cannot read and name only commit-message as user-only
- **Category:** Quality
- **Hypothesis:** By rewording six opaque or dated policy citations as the kit's own recommendation and naming commit-message as the one kit skill a model may not invoke, we expect skill-creator and skill-reviewer runs in an adopter repository to cite no decision label or dated project policy and to call no kit skill but commit-message user-only, because the shipped text now states only what the kit can show.
- **Signal:** Over the next 5 skill-creator or skill-reviewer runs in a consumer repository, or by 2026-12-28, whichever comes first, read each run's output in the transcript: confirm if none cites a decision label or a dated project policy and none says a session may not invoke branch-switch; refute if one does either; inconclusive with fewer than 5 runs.
- **Risk:** The two skills run rarely in a consumer, so the window may close empty; the example names commit-message alone, so it goes stale if another kit skill takes the flag.
- **Status:** PENDING
- **Changelog ref:** 2026-11-02 — Make fifteen shipped skills read as written in any consumer: the project's own conventions and names, labelled one-repository examples, and no false claim about which skill a model may not invoke

### [SKILL-MODIFIED] A plan in a repository the language pack does not cover uses its own level names with no finding for skipping the pack
- **Category:** Quality
- **Hypothesis:** By putting the project's own testing conventions before a pack's table and scoping two Python-only descriptions to Python, we expect plans written in a repository the pack does not cover to use that repository's own level names with no plan-critic finding for ignoring the pack, and the two skills to stop loading on non-Python test and backend-feature work, because the old texts called the table authoritative everywhere and the two Use-when clauses matched any test or backend feature.
- **Signal:** Over the next 3 test plans that plan-critic reviews in a non-Python repository, or by 2026-12-28, whichever comes first: confirm if none gets a finding for not using a pack's level names and neither Python convention skill loads in those sessions; refute if one plan gets such a finding or one of the two skills loads on non-Python work; inconclusive with fewer than 3 such plans.
- **Risk:** The host decides loading from the description, which only a transcript shows; a repository that states no testing conventions now falls back to the generic levels, which can read as a weaker plan.
- **Status:** PENDING
- **Changelog ref:** 2026-11-02 — Make fifteen shipped skills read as written in any consumer: the project's own conventions and names, labelled one-repository examples, and no false claim about which skill a model may not invoke

### [SKILL-MODIFIED] Log analysis in a repository with its own task prefixes and id names files no task under a reserved prefix and counts distinct ids
- **Category:** Coverage
- **Hypothesis:** By making the task prefix, the correlation field, the pin location and the brief sources project-supplied, we expect an analyze-logs run in a repository that reserves the new-work prefix and spells its ids differently to file no task under the reserved prefix and to count distinct ids with a grep that matches lines, because the skills no longer name one project's prefix or ids.
- **Signal:** Over the next 3 analyze-logs runs in a repository whose AGENTS.md names its own task prefixes or id fields, or by 2026-12-28, whichever comes first: confirm if no task file uses a prefix the project does not name and every distinct-id count comes from a grep that matched lines; refute if one does either; inconclusive with fewer than 3 runs.
- **Risk:** A project that names neither prefixes nor a correlation id row gets no default, so a run may file nothing where it filed something before; renaming the Step 1a row the grep points at leaves every test green.
- **Status:** PENDING
- **Changelog ref:** 2026-11-02 — Make fifteen shipped skills read as written in any consumer: the project's own conventions and names, labelled one-repository examples, and no false claim about which skill a model may not invoke

### [SKILL-MODIFIED] Adopters in another stack stop copying one repository's idiom, source root or CI job from the planners and reviews
- **Category:** Consistency
- **Hypothesis:** By labelling the stack-specific samples as one repository's examples, taking `<source-roots>` in the chokepoint search and swapping the learnings example for a language-neutral one, we expect adopters in another stack to stop copying a try/except routing layer, a `backend/` root or a lint, typecheck and pytest CI job into their own learnings entries, plans and reviews, because the text no longer reads as their project's rule.
- **Signal:** By 2026-12-28 (calendar backstop), sample the learnings entries, planner tables and review outputs both consumers wrote after this change: confirm if none carries the try/except routing idiom, a `backend/` pathspec or a three-gate CI job that the consumer's own stack lacks; refute if one does; inconclusive if fewer than 5 such artifacts exist by then.
- **Risk:** learnings-format Examples 2 to 4 and several worked examples still name one repository's stack, so a copy can still come from there, and a sample of 5 says little.
- **Status:** PENDING
- **Changelog ref:** 2026-11-02 — Make fifteen shipped skills read as written in any consumer: the project's own conventions and names, labelled one-repository examples, and no false claim about which skill a model may not invoke

### [SKILL-MODIFIED] Plan reviews cite no one stack's rules and stop at the second run
- **Category:** Quality
- **Hypothesis:** By replacing eight project-specific rules with a read of the project's own conventions and capping a document at two runs, we expect plan reviews in a repository whose AGENTS.md states none of those rules to raise no finding that cites one and to end at the second run, because the skill no longer carries the rules and its per-artifact paragraph makes the re-run the second and last.
- **Signal:** Over the next five plan-critic runs in such a repository, or by 2026-12-28, whichever comes first, read each run's findings and its document's run count in the transcript: confirm if none cites a feature layout, a file rule, a migration tool, an auth client, a config module, a prompt step or a test decorator, and no document gets a third run; refute if one does either; inconclusive with fewer than five runs.
- **Risk:** A project that relied on the old bullets without stating them stops getting those checks, and the cap relies on the session electing to stop, so it can also end a review before a real defect is found; neither shows unless transcripts are read.
- **Status:** CONFIRMED
- **Resolution (2026-12-04):** The first five plan-critic runs after the change (2026-11-09) cite no feature layout, file rule, migration tool, auth client, config module, prompt step or test decorator (Grep, 0 hits; a control term hit 10), and no document got a third run. Against: run counts come from the records, not transcripts; counting the v2 delta's revised copies as the same documents makes its two runs the third and fourth; no pre-change baseline.
- **Changelog ref:** 2026-11-02 — Make plan-critic read the project's own conventions and stop at two runs, have an opted-out project state its own agent cap, and add an opt-in shell-prefix hook with registrations that fail open

### [SKILL-MODIFIED] Plans for an opted-out project name the project's own agent cap
- **Category:** Coverage
- **Hypothesis:** By adding a placeholder under the execution-plan template's derivation 3 and a sentence to the roadmap template's constraints section that say an opted-out project still states its own cap on simultaneous agents, we expect the plans written for such a project to name that cap instead of showing "not applied: project opt-out" alone, because a planner fills the slots its template hands it and before this change no slot asked for a cap.
- **Signal:** In the next 3 `execution-plan.md` or `roadmap.md` files the planner writes under `.specs/` for a project that opts out, or by 2026-12-28, whichever comes first: confirm if each names the project's own cap in derivation 3 or the constraints row (a number from its AGENTS.md, or an explicit "none stated"); refute if one shows only "not applied: project opt-out" or the placeholder left unfilled; inconclusive with fewer than 3 such files.
- **Risk:** It relies on a planner electing to fill the placeholder; a project that states no cap leaves only "none stated" to read; the planner SKILL.md does not carry the cap sentence, so a plan written without the templates is not covered.
- **Status:** PENDING
- **Changelog ref:** 2026-11-02 — Make plan-critic read the project's own conventions and stop at two runs, have an opted-out project state its own agent cap, and add an opt-in shell-prefix hook with registrations that fail open

### [INFRA-MODIFIED] A project that switches the shell-prefix hook on retries a denied call in a working form, with no false denial
- **Category:** Consistency
- **Hypothesis:** By refusing, in a project that sets `enabled` in `.ai/shell-prefix-hook.json`, a shell call that moves the persistent working directory, shadows `cd` or starts with an assignment, each with a message that names remedies that work, we expect that project's sessions to retry a denied call in one of the named forms rather than in a disguise, and no ordinary command to be denied, because each denial names a form to retry with and the switch file is read on every call.
- **Signal:** Over the next 20 session transcripts of the first project that switches the hook on, or by 2026-12-28, whichever comes first: count the hook's denials and read each; confirm if none is a false positive and no session retries a denied shape in a disguise more than once; refute if one denial is a false positive or one session retries a disguise twice or more; inconclusive if no project has switched the hook on by then or fewer than 5 sessions ran with it on.
- **Risk:** The hook is off by default, so the window may close with no project switched on; a session can route around it through a wrapper the docstring lists as a limit (a path to `env`, `command export`), which a denial count reads as compliance; and while off it still starts a process per shell call for every Core user.
- **Status:** PENDING
- **Changelog ref:** 2026-11-02 — Make plan-critic read the project's own conventions and stop at two runs, have an opted-out project state its own agent cap, and add an opt-in shell-prefix hook with registrations that fail open

### [INFRA-MODIFIED] A completion review starts from a printed list of its mechanical checks
- **Category:** Coverage
- **Hypothesis:** By giving the post-task review a script that prints the changed files (untracked ones included), the raw diff stat against the plan, Step 0's dependents with the count of files searched, line endings, lint scope and the matrix lookups, we expect the next completion reviews to carry a dependents list with every reader marked and a comparison of the changed files against the plan even when the session is near its context line, because those lists no longer have to be recalled and retyped from commands with known blind spots.
- **Signal:** In the next 5 completion reviews, or by 2026-12-28, whichever comes first: confirm if at least 4 of 5 review reports carry the script's summary line or an equivalent list, name each dependent as checked or UNKNOWN, and state the diff-against-plan result; refute if 2 of the 5 skip Step 0's list or the plan comparison with the script available, or if one reads a zero or a capped list from the script as complete; inconclusive with fewer than 5 reviews.
- **Risk:** The script names symbols only from definition lines of code files, finds readers by name and not by call, and caps its lists, so a review may read its output as the whole blast radius; a session short of context may run it and skip the judgment steps, which is the shrinkage this change is meant to prevent, now with a tool's authority behind it.
- **Status:** INCONCLUSIVE
- **Resolution (2026-11-28):** Elapsed by events: the script ran in 22 sessions of a consumer project on this version (117 saved outputs; the 2026-11-27 consumer kit report). No review report was read. Leaning against: it took the whole shared checkout as its changed set, exited 2 and missed git-ignored deliverables (consumer-retro-consolidation#K-01), which a report reading its list as complete would turn into a refutation. What would settle it: the first 5 completion-review reports written with the script after 2026-11-05.
- **Changelog ref:** 2026-11-02 — Give the post-task review a script that prints its mechanical checks

### [INFRA-MODIFIED] A kickoff's paste line is printed, filled and obeyed before the first write
- **Category:** Quality
- **Hypothesis:** By putting six rules in a section of the brief template (a printed paste line, a stop on any `<...>` placeholder, the return note as the first write, a standing decision over a session default, preconditions as commands with expected results, and a stated meaning for a plain affirmative), we expect the next dispatch briefs written from it to ship no paste line with an unfilled placeholder and no kickoff that says "any other reply is a no" without saying what "yes" permits, because the template now names each rule and its reason.
- **Signal:** In the next 3 dispatch briefs or kickoffs written from the template, or by 2026-12-28, whichever comes first: confirm if each paste line was printed by a command and holds no `<...>` or `$(...)`, each brief names its return note as its first write, and each kickoff that says "any other reply is a no" says what a plain affirmative permits; refute if one ships an unfilled placeholder in its paste line or leaves a plain affirmative undefined; inconclusive with fewer than 3 such briefs.
- **Risk:** The section adds 28 lines to a template a worker reads in full, and a brief that restates the rules inline would crowd out its task-specific text; a delegate whose tools offer no create-if-absent operation cannot follow the first-write rule as written.
- **Status:** PENDING
- **Changelog ref:** 2026-11-02 — Put six dispatch-brief rules in the brief template, and add two short lessons about background runs and peers

## 2026-11-01

### [SKILL-MODIFIED] A review's reader sweep names a file the task created and has not added
- **Category:** Coverage
- **Hypothesis:** By running `git ls-files --others --exclude-standard` and `git grep --untracked` in Step 0 and telling a brief's file-set sweep to count untracked files, we expect the dependents lists of the next reviews and dispatches to include the task's new files that are not yet added, because plain `git grep` and `git diff HEAD` read tracked files only.
- **Signal:** In the next 3 reviews of tasks that add a file a test or a doc reads, or by 2026-12-27, whichever comes first: confirm if each review's dependents list names the new file and says which form of the sweep ran; refute if one omits the file or names no form; inconclusive with fewer than 3 such reviews.
- **Risk:** Step 0 lists more files (a peer's new files, unignored scratch) that must be sorted by owner, and `git grep --untracked` still skips ignored files.
- **Status:** INCONCLUSIVE
- **Resolution (2026-12-04):** Elapsed by events; the evidence is ambiguous. Step 0's script, which lists untracked files, ran in 43 of 219 digests of the window, but the two durable reports read (2026-12-01) list readers by symbol and name no new file, and one records that its first Step 0 run was capped while the report said "yes". What would settle it: the Step 0 output of the first three such reviews after 2026-11-05, in their transcripts.
- **Changelog ref:** 2026-11-01 — Count untracked files in every sweep, give verifiers controls, make the cleanup audit and the seam check refuse a guess, and keep the spec text project-neutral

### [SKILL-MODIFIED] A return that confirmed a planted control is not used as verified
- **Category:** Quality
- **Hypothesis:** By telling the dispatcher to give each verifier and each fresh reader one to three controls (real claims with one fact changed) and to trust a return's confirmations only if it rejected every control, we expect no return that confirmed a control, or gave no verdict on one, to be used as verified, because a pass never shown a false claim cannot be told from one that confirms every claim, and the rule makes such a return unverified instead of merged.
- **Signal:** In the next 5 verifier or fresh-reader returns whose brief carried at least one control, or by 2026-12-27, whichever comes first: confirm if each such return either rejected every control it was given or was treated as unverified, its confirmations re-run before anything they covered was merged; refute if a return that confirmed a control, or gave no verdict on one, was used as verified; inconclusive under 3 such returns.
- **Risk:** It relies on a dispatcher electing to plant the controls, each costs one more claim per pass, and a control's verdict applied to the artifact would edit a claim it never held, which is why the key stays out of it.
- **Status:** CONFIRMED
- **Resolution (2026-12-04):** Every verifier or fresh-reader return found with a planted control rejected it before its confirmations were used: the 2026-11-02 to 11-03 planted-claim completion review (2026-11-08 retrospective) and returns in 7 of 219 digests of 2026-11-09 to 2026-12-03; none that confirmed a control was found. Against: a phrase search over capped digests; orchestrate, which carries the change, never loaded, so the controls came from this repository's guard rules.
- **Changelog ref:** 2026-11-01 — Count untracked files in every sweep, give verifiers controls, make the cleanup audit and the seam check refuse a guess, and keep the spec text project-neutral

## 2026-10-30

### [SKILL-MODIFIED] A continuation hand-off written under the planner passes the hand-off lint
- **Category:** Quality
- **Hypothesis:** By rewording the planner's usage-wall hand-off so its `## Status` reads `in-progress — post-task-review not run`, we expect the continuation hand-offs written under it to pass `lint handoffs` on the Status vocabulary, because the retired `Status: incomplete` wording failed that check in a measured probe.
- **Signal:** Over the next 3 continuation hand-offs written under the reworded planner, or by 2026-12-30, whichever comes first, run `lint handoffs` on each: confirm if none reports a Status error; refute if one that follows the planner's sentence still fails the Status check; inconclusive with fewer than 3 such hand-offs.
- **Risk:** Plans copied into other projects keep the old wording until they are refreshed, and a reader that keys on the status word sees only `in-progress`.
- **Status:** PENDING
- **Changelog ref:** 2026-10-30 — Review at every completion event, a project switch for the usage gate, a named writer for ledger entries, a sequencing check, a re-plan sweep and a fetch-summary rule

### [SKILL-MODIFIED] The completion review runs at the close of a task of any size
- **Category:** Coverage
- **Hypothesis:** By naming every completion event in the review's description, its activation list, the seeded checklist and orchestrate's brief line, we expect the operator to have to ask for the review or the self-challenge by hand in fewer sessions, because a size limit of 3 or more files stood in all four places.
- **Signal:** In the first retrospective that covers sessions run under this text, or by 2026-12-30, whichever comes first, count the sessions in which the operator typed a request for the review or the self-challenge: confirm if the share is under half of the 23 of 66 sessions (a floor) the earlier retrospective counted; refute if it is the same or higher.
- **Risk:** More review runs on small tasks for every consumer, because the description decides when the model calls the skill; a project whose own AGENTS.md keeps the size limit is not reached by this change.
- **Status:** CONFIRMED
- **Resolution (2026-11-10):** The 2026-11-08 retrospective is the first over sessions run under this text. In 3 of the 22 kit sessions started after the change (14%), the operator typed a request for the completion review or the self-challenge, under half of the earlier 23 of 66 (35%). Against: that baseline came from another project's retrospective; the requests were found by a pattern over the operator's typed turns (it found 7 over all 41 sessions); and until 2026-11-05 the review skill ran from the 2026-09-14 installed build, so for most of the 22 only the AGENTS.md checklist, read from the checkout, carried the change.
- **Later change (2026-12-11):** a stop that changed no shipped file since its task began closes light when `review_weight.py` says so (see the entry of that date). This entry stands: the review still runs at every completion event, and the task's own close runs every step.
- **Changelog ref:** 2026-10-30 — Review at every completion event, a project switch for the usage gate, a named writer for ledger entries, a sequencing check, a re-plan sweep and a fetch-summary rule

### [INFRA-MODIFIED] A proceed is classified before it is counted as feedback
- **Category:** Quality
- **Hypothesis:** By telling a retrospective to classify the assistant message above a "proceed" before counting it as feedback, we expect the next retrospective reports to stop listing restarts after a limit or a guard wait among corrections, preferences and redirections, because the schema reference now names that kind, gives its share (about 90% in the one corpus measured) and says what a bare "proceed" after a completion report means.
- **Signal:** Over the next 2 retrospective runs whose session store holds at least one message that opens with "proceed", or by 2026-12-30, whichever comes first: confirm if neither report lists such a message after a platform stop or a guard wait as a correction, preference or redirection, and every "proceed" a report does list names the message above it; refute if a report lists a restart as feedback or lists a "proceed" without naming what preceded it; inconclusive if fewer than 2 such runs happen.
- **Risk:** The share comes from one corpus and may not hold in another; a reader who files every "proceed" as a restart would hide a real premature-completion finding, which is why the paragraph names that kind too.
- **Validation notes (2026-11-10):** Run 1 of 2: the 2026-11-08 retrospective's session store holds messages that open with "proceed", and its report lists none of them as a correction, a preference or a redirection.
- **Status:** INCONCLUSIVE
- **Resolution (2026-11-28):** Run 2 of 2 is a consumer project's retrospective of 2026-11-27 (173 sessions, on a build that carries the schema sentence); its feedback lists were not read, only its kit-facing extract. What would settle it: that report's feedback sections, read for a "proceed" after a stop or a guard wait filed as feedback, and for a listed "proceed" that does not name the message above it.
- **Changelog ref:** 2026-10-30 — Say how to read a message that opens with proceed, and add six short evidence lessons to existing skills

### [INFRA-MODIFIED] A branch switch starts from a backup that exists
- **Category:** Quality
- **Hypothesis:** By making the pre-switch backup one command that starts with `python`, writes under the git directory and exits non-zero on any failed step, we expect every model-initiated branch switch to be preceded by a complete six-file backup folder and a quoted path, because the old block's assignment-led first line, its unignored folder and its same-day overwrite no longer exist.
- **Signal:** Over the next 3 model-initiated branch switches, or by 2026-12-30, whichever comes first: confirm if each is preceded by a folder under the git directory's `pre-switch-backups` holding all 6 files, the session reports its path before switching, and no run of the backup command is denied by a shell guard; refute if a switch happens with no such folder or the command is denied; inconclusive if fewer than 3 switches happen.
- **Risk:** A machine whose `python` is not on the path under that name fails the command, and by design the switch then waits; a repository with an unwritable git directory does the same.
- **Validation notes (2026-11-28):** A consumer project on this version made model-initiated switches with pre-switch backup folders (at least two, one switch on 2026-11-12; the 2026-11-27 consumer kit report), so the 3-switch count may be reached. To read: the file count of the first 3 folders under that project's `pre-switch-backups` dated after 2026-11-05, and each switch's transcript for the reported path and any denial of the backup command.
- **Status:** PENDING
- **Changelog ref:** 2026-10-30 — Back a branch switch up with a script, make the projection certifier say what it did not check, and add four short lessons to existing skills

## 2026-10-29

### [SKILL-MODIFIED] Put the hypothesis verdicts in the plan the operator approves
- **Category:** Observability
- **Hypothesis:** By running the validator's Steps 1 to 4 before the Phase 3 gate and putting its verdict table and ledger-state line in the plan, we expect consolidation runs to stop skipping `hypothesis-validator`, because the plan the operator approves now shows an empty section without it.
- **Signal:** Over the next 2 consolidation runs, or by 2026-12-23, whichever comes first: confirm if each run's changelog entry or gate record carries the line `N PENDING · M terminal · last verdict <date>`; refute if either run has none; inconclusive if fewer than 2 runs happen.
- **Risk:** The validator's reads now happen before approval, so a run that stops at the gate pays for them; its writes still wait for Phase 6.5.
- **Status:** CONFIRMED
- **Resolution (2026-11-28):** Both runs carry the line: the 2026-11-10 CONSOLIDATION entry and this drain's gate record. Against: the procedure itself writes the line, so this confirms that the step ran, not that a run would otherwise have skipped the validator; a case for the meta-synthesis.
- **Changelog ref:** 2026-10-29 — Make the landing audit refuse to guess, give the lint a ledger-growth note and a one-file hand-off mode, and print every CLI command in one runnable form

### [INFRA-MODIFIED] The lint prints the meta-synthesis note the validator waits for
- **Category:** Observability
- **Hypothesis:** By printing `NOTE: meta-synthesis due` at 10 terminal verdicts not yet covered by a synthesis, we expect the next ledger that reaches 10 to get its meta-synthesis in the following consolidation pass, because the note fires for whoever runs the lint and nobody has to remember the count.
- **Signal:** In the first ledger that reaches 10 uncovered terminal verdicts after this ships, or by 2026-12-23, whichever comes first, read its `Last meta-synthesis` marker: confirm if the marker moved within two consolidation runs of the note first printing, refute if the note printed in both runs and the marker did not move, inconclusive if no ledger reaches 10.
- **Risk:** A ledger whose marker is never updated keeps printing the note; it is a note, so no gate fails on it.
- **Validation notes (2026-11-28):** Before this run's verdicts this ledger held 4 terminal verdicts and no marker, and the lint printed no NOTE (it prints one on a copy with 10, a planted control); this run's 7 verdicts took it to 11 terminal with no marker, the lint first printed the NOTE on 2026-11-28 (this run's Phase 6.5), and the synthesis was carried to the next run, so this ledger is the signal's first to reach 10 and this run is run 1 of 2. A consumer project's ledger, which resolved at least 7 entries in a pass started 2026-10-30, has an unread terminal count and has had no consolidation run since.
- **Status:** PENDING
- **Changelog ref:** 2026-10-29 — Make the landing audit refuse to guess, give the lint a ledger-growth note and a one-file hand-off mode, and print every CLI command in one runnable form

### [SKILL-MODIFIED] Print every support-CLI command in one form that runs where it is read, and name the retrospective's proposals seam
- **Category:** Quality
- **Hypothesis:** By printing each support-CLI command in the one form measured to run from an installed plugin copy, with the project named and a CI test that parses every printed line, we expect a session that follows a printed lint or audit line to get its project's verdict instead of an import error or a pass over the plugin's own directory, because the line now sets nothing first and carries an absolute `--project`.
- **Signal:** Over the next 2 retrospectives or by 2026-12-23, whichever comes first, Grep the emitted digests for `No module named lemmi_ai_kit` and for a printed lint or audit run without `--project`: confirm at 0 in both, refute if either shows one, inconclusive if no session ran a printed command.
- **Risk:** It helps only a session that runs the printed line; one that retypes a shorter command still passes `lint all` without `--project`, because the CLI does not fail closed.
- **Validation notes (2026-11-10):** Retrospective 1 of 2 (2026-11-08): 0 "No module named lemmi_ai_kit" in its 190 digest files; 7 of 17 lint or audit mentions lack --project, all of them help calls, truncated forms or variables, not yet classified as printed runs.
- **Status:** INCONCLUSIVE
- **Resolution (2026-11-28):** Retrospective 2 of 2 is a consumer project's of 2026-11-27; its digests were not grepped, and retrospective 1's 7 lint or audit mentions without `--project` remain unclassified. Every printed lint or audit line in session-retrospective carries `--project` at HEAD. What would settle it: both counts taken in that run's digests, and the 7 mentions classified.
- **Changelog ref:** 2026-10-29 — Make the landing audit refuse to guess, give the lint a ledger-growth note and a one-file hand-off mode, and print every CLI command in one runnable form

### [INFRA-MODIFIED] Read a checker's one-number output, run a checker script without a shell, and find a citation's file from a scratch export
- **Category:** Quality
- **Hypothesis:** By reading a bare-integer checker output as its count and offering a shell-free `--script` mode, we expect sessions to certify a sound checker as CAN-SEE on the first run, because the two causes of a false UNUSABLE verdict (a lone "0" counted as a line, a pattern mangled by the platform shell) no longer arise.
- **Signal:** Inspect the next two sessions that quote a `probe_checker` verdict, or look by 2026-11-29, whichever comes first, counting verdicts that read UNUSABLE for a checker later shown sound and invocation errors that needed a second attempt. Confirm if both counts are zero; refute if either recurs with the new default.
- **Risk:** A checker that deliberately prints one line holding only a number is now read as that number, so an exact-count expectation can shift; `--count-mode lines` restores the old reading.
- **Validation notes (2026-11-10):** 1 of the 2 sessions so far: one session on 2026-11-04 quoted 2 CAN-SEE verdicts with 0 UNUSABLE and 0 invocation errors; another session's stamps came from the script's own mutation tests and do not count; the 30 sub-agent transcripts that carry a stamp were not read.
- **Status:** INCONCLUSIVE
- **Resolution (2026-12-04):** The 2026-11-29 backstop passed with 1 of the 2 sessions counted (the 2026-11-04 session above: both counts zero). In the 219 digests of 2026-11-09 to 2026-12-03, probe_checker appears once, as a grep of a reference file, and no CAN-SEE or UNUSABLE verdict is quoted. What would settle it: the 30 stamped sub-agent transcripts noted above, read for both counts. Not re-armed: the checker is rarely run.
- **Changelog ref:** 2026-10-29 — Read a checker's one-number output, run a checker script without a shell, and find a citation's file from a scratch export

## 2026-10-28

### [SKILL-MODIFIED] Keep every operator turn in the session digests, cite the lines Grep shows and count each event once
- **Category:** Observability
- **Hypothesis:** By keeping the operator turns the 120 KB cap cut off, reading mid-turn messages and question answers as operator turns, and numbering the sweep's citations by LF alone, we expect the next retrospective to find the operator's closing words in every capped digest and to cite lines that Grep and Read confirm, because one structural predicate now decides what an operator turn is for every digest and the sweep no longer reads through universal newlines.
- **Signal:** In the next retrospective run over at least 10 sessions after the installed Core plugin carries this change, or by 2026-12-09, whichever comes first, check with Grep and Read on the raw transcripts and the digests, not with the extractor. For each digest that carries the line `[...transcript truncated at 120 KB...]`, find the last human-origin record of its transcript (`origin.kind` human, typed or mid-turn) and confirm its words are in the digest; for 30 citations of `user_corrections_sweep.txt` (all if fewer), Read the cited line and confirm it is the `USER:` line that starts the quoted text. Confirm if every check agrees; refute if one capped digest lacks its last operator turn or one citation names another line. Fewer than 3 capped digests or fewer than 10 citations leaves it inconclusive. The same checks fail on the previous scripts: over 206 real sessions 84 of 136 citations named another line, and 29 of 31 capped digests had operator turns after the cut that the digest did not hold.
- **Risk:** The operator section sits outside the 120 KB cap, so the longest digests grow (over those 206 sessions the largest went from 125,638 to 129,356 bytes, the largest section being 6,290 bytes) and a deep read costs a little more context. The structural rule decides only for records that carry an origin stamp: 1,104 of the 2,692 user records without a tool result in that sample carry none, and for those the prefix list still decides. Nothing resolves this unless a session runs a retrospective and does the checks by hand.
- **Status:** CONFIRMED
- **Resolution (2026-11-10):** The 2026-11-08 retrospective ran over 41 sessions on the installed Core build of 2026-11-04, which carries this change. All 3 capped digests hold their transcript's last human-origin turn after the cut, and all 62 citations of user_corrections_sweep.txt name the USER: line that starts the quoted text, read with bytes split on LF; the same check moved one line down rejected all 62 (control). No counter-instance found.
- **Changelog ref:** 2026-10-28 — Keep every operator turn in the session digests, cite the lines Grep shows and count each event once

## 2026-10-27

### [INFRA-MODIFIED] Collect the skill tests in CI, rebuild the learnings guard's shell arm and fix the extractor's rejection count
- **Category:** Quality
- **Hypothesis:** By judging a shell command the way a shell reads it, we expect the learnings drain guard to deny far fewer reads and appends, because about nine in ten of the 96 denials the old guard gave in a replay of recorded commands were read-only inspections, appends or writes to other files.
- **Signal:** Over the next 30 days of recorded sessions, or the next 40 denials of this guard, whichever comes first, classify each denial of a shell command by reading the command. Confirm if fewer than 10% are plain reads or appends; refute if more than a quarter are. A python script that reads the file and writes another is a known false positive and is counted separately, not here. Fewer than 20 denials leaves the hypothesis inconclusive.
- **Risk:** A guard that denies less can let a rewrite through; the python-on-stdin shape is now denied, but the known gaps listed in its docstring remain open.
- **Validation notes (2026-11-10):** The three sessions whose read-only calls naming the buffer were denied (2026-11-08 retrospective) ran the 2026-09-14 installed build, the old shell arm, so they do not test this change. A measurement on 2026-11-09 found the current hook denying 0 of 11 read-only calls that name the buffer, which closed the retrospective's re-check of this guard, and in one session a call that ran an inline python write of another file beside a path naming the buffer was denied: the known false positive this signal counts separately. 1 denial counted so far, far from the 40 or the 30 days.
- **Status:** INCONCLUSIVE
- **Resolution (2026-11-28):** The 30 days from the change ended 2026-11-26 with 1 denial counted, the python write the signal counts apart; fewer than 20 leaves it inconclusive by its own rule. The installed build carried the old shell arm until 2026-11-05, and on 2026-11-09 the new arm denied 0 of 11 read-only calls that name the buffer. What would settle it: 20 or more shell-command denials by the new arm, classified. Not re-armed: the 2026-11-09 measurement closed the check that prompted it.
- **Changelog ref:** 2026-10-27 — Collect the skill tests in CI, rebuild the learnings guard's shell arm and fix the extractor's rejection count

## 2026-09-14

### [SKILL-ADDED] Share portable flow mapping through Core
- **Category:** Coverage
- **Hypothesis:** By shipping the flow tools with explicit consumer roots and independent fixtures, we expect new projects to produce accepted flow maps without manual path repairs because validation no longer depends on the source checkout.
- **Signal:** Inspect the next two submitted flow-map changes outside the source project, or by 2026-11-09, whichever comes first, using their git diffs and review comments. Confirm if both are accepted without a manual tool-path repair; refute if either requires one. No qualifying submissions leaves the hypothesis inconclusive.
- **Risk:** Agents can over-read a structural pass as a truth claim; evidence review remains manual.
- **Status:** INCONCLUSIVE
- **Resolution (2026-11-10):** The window closed on 2026-11-09 with no flow-map change submitted and reviewed in a project other than the source project that the kit's own history or sessions show; the consumers' histories were not read. What would settle it: two reviewed flow-map changes in another project. Not re-armed: a fresh hypothesis is due only when such a project exists.
- **Changelog ref:** 2026-09-14 — Share portable flow mapping through Core
