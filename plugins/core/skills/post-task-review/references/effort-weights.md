# How much effort a close takes

The review runs at every completion event. A tiny change is none, and owes no review; a Small task
closes by the first page of SKILL.md, with its six checks and a fresh reader where that page's list asks
for one; every other task gets the steps of the full review. This file holds what decides how many
agents a batch of work spends on being checked, the order of its close, the weight of a stop
(section 3), and how a change to a review prompt is tested (section 4). A stop before the task's close
that changed nothing outside `.ai/`, `.specs/` and `tasks/` since the task's recorded start closes
light, and the close of a task that is not small always runs every step.

It applies when builders deliver patches to a coordinator, the session that plans, delegates, reviews and
closes the work (the Orchestration pack). One agent that built its own change runs Steps 1 to 6 itself
and starts no patch reviewer; the fresh reader of [fix-rounds.md](fix-rounds.md) section 2 and the reader of its section 4 still apply; the readers of section 2 below, a large patch's fix rounds included, are the
coordinator's, and its own fix rounds get that one fresh reader whatever the patch's size, but for a commit
that section 1, step 7, lets go without one (a document gets at most two rounds, note 2f of that file).
Blocker, Major and Minor are the severities of plan-critic's
`references/finding-format.md`.

## 1. The close sequence of a batch

A batch is the patches one piece of work delivers together. Check and close it in this order:

1. Build every patch first, so that no review reads a patch another one can still change.
2. Review each patch once (section 2).
3. Fix what the reviews found, and give each patch's fix round its readers (section 2). A Major the
   coordinator disputes goes to one skeptic agent: a fresh agent that tries to refute that finding and
   nothing else.
4. Run the project's gates once, on the first integrated tree, as an early check: of the tests the
   area of the joined diff, here and in step 7 ([tests-by-area.md](tests-by-area.md)). It is not the long
   validation of [fix-rounds.md](fix-rounds.md) section 3, which is step 7, and it departs from that
   section's order of checks on purpose: it finds how the patches combine before the cold read is spent.
   Before you run them, search every other patch for lines that call a script one patch changed or that
   quote its output, and run one of each kind: a script that began to refuse relative paths broke the
   command its sibling patches print, while all 15 quick checks were green. Before you edit a patch's
   file, read its worktree for uncommitted work. Where `review_core.py` prints `MOVED?`, read the test
   at the base: one hid an expected exit that went from 2 to 1. When the total of tests differs from a
   patch's own, compare the counts per test file before you call it changed.
5. One cold read of the whole batch: one fresh agent over the integrated tree, not one per patch.
6. Fix what it found; the fix round's readers (section 2) re-check only the claims the fixes changed.
7. Freeze the tree (its files no longer change) once every commit has a reader (an agent that works
   alone, with no coordinator, needs one for its fix rounds only, until the merge: see "Before a merge"
   below): print
   `git log --format=%h <base>..HEAD -- <code paths>`, write each commit's own reader beside it (the
   batch's one cold read is not one), have a commit that lacks one read first, and freeze only on a clean
   return: one that leaves open no Blocker or Major the operator has not ruled on. What it leaves open below that goes on the
   change's list ([open-faults.md](open-faults.md)). A written-down fault ends in one of three ways: **fixed** in the commit that will be merged; **no fault**, by a proof that it is none or cannot be reached; or **left** by the person's own word on that one fault. A commit that only
   fixes the Minors of such a return needs no further reader, in a large patch and for an agent that
   built its own change too: check each claim it changed again by command, and write that beside the
   commit. When the reader of a patch's second or a later fix round still finds a Major or worse, stop:
   hand the operator the open findings, and start a further round only on their word. After the clean
   return run the gates once more; this is that long validation. One build froze on the last of five fix
   rounds with no reader, though the read of each earlier round had held a Blocker or a Major; a later
   reader found four Minors. The `close_state.py` line does not show such a commit.
8. Write the outward texts (a pull-request body, a runbook, a review guide) last, by section 4 of
   [fix-rounds.md](fix-rounds.md).
9. The operator's yes, then push.
10. The coordinator's last sweep of the scratch copies, test-run trees and worktrees it and its workers
    made, with the sizes before and after in the close record (the Orchestration pack's `orchestrate`
    skill, `references/scratch-cleanup.md`); a worktree goes only once its branch's tip is on the remote.

**Before a merge, each commit has been read by somebody who did not write it,** also when one agent
built the whole branch. The line `Read by:` of the change's list ([open-faults.md](open-faults.md)) names
each commit that will be merged with its reader; a commit that came after a reading has none. This starts no further agent: a reader who is owed anyway takes the unread
commits along (the blind reader of a spec's lists, after the lists; a fix round's own reader), and
a colleague's review of the pull request counts for the commits it read. With no such reader the line
says "only its author", and the person decides. What a reader left open or left out goes on the same list.

A mutation probe is a script fired at a planted control, not an agent. Running every gate after every
patch costs a full run each time and finds what the first integrated run finds.

## 2. Readers per patch

- One reviewer agent per patch, given one planted false claim about the patch
  ([fix-rounds.md](fix-rounds.md) section 2). Hand it the build's records beside the diff, as claims to
  check (commit messages, the hand-off, and the spec's Status lines and change rows), without the
  author's own list of findings, which that section keeps from a reader (its cap of four real claims is
  for a fix round's reader, not for this one). Ask it to trace every changed
  symbol to its callers, also to those the design never names. Observed once: with all gates green, a pair of
  such reviewers (one for each repository) turned up 2 Major and 25 smaller defects, mostly in records,
  one at a caller absent from the design's four. Every reader's brief asks, beside each
  severity, how likely the input is, and for the defect's one-line fix (note 2a of that file).
- A code patch of 300 or more changed lines gets two independent blind readers instead, neither shown
  the other's findings and each given its own planted claim and its own lens, an emphasis and never a
  limit: spec for one and defect for the other in a patch, answered findings and regression in its fix
  rounds. The batch's one cold reader (section 1, step 5) gets the integration lens. In one build each
  of the 2 Blockers was found by one reader of its pair only. Adjudicate their findings against the
  code; do not add them up. Count the changed lines with
  `git diff --numstat <base> <tip> -- . ':!tests' ':!docs' ':!*.md' | awk '{s+=$1+$2} END{print s+0}'`
  (added plus deleted), and adjust the excluded paths to the project's layout. The 300 is a starting
  value, not calibrated. `':!tests'` drops the top-level folder only: where tests sit beside their
  script, add `':(exclude,glob)**/test_*.py'` (one patch counted 83 lines, 47 of them such a test file).
  `':!*.md'` also drops a guard that a skill prints as a shell fence, so count that fence's lines as
  code. The command counts a script's help text in its docstring as code, so near any limit on size
  report code and text apart.
- A script that acts on a remote (a push, a merge, a pull-request edit) gets one more independent
  reader.
- The reader of a patch that changes text others act on (a rule, a step, a tool's guide, a printed
  message) gets the cases of [rule-text-review.md](rule-text-review.md) in its brief and takes them
  first, from the text alone: `SKILL.md` and a user's question, then the reference, and only then the
  diff. So no further agent runs; of two blind readers the one with the spec lens takes them.
- A fix round gets one reviewer, unless the next bullet applies, section 1, step 7, says that its commit
  needs none, or a document has had its two rounds (note 2f of [fix-rounds.md](fix-rounds.md)): section 2
  of that file with the sweep of its note 2a (the tester of its note 2c when the round changed a checker),
  handed the diff of the fixes, the findings it answers and each change the plan took after the patch was
  built (one round closed 12 of 12 findings and wrote the one new rule as its opposite). A reader of the
  whole code finds what was wrong before the fixes and hardly ever what a round of fixes broke.
- The fix rounds of a patch that was itself 300 or more changed lines (counted as above, on the patch,
  not on one round's diff) are read together instead, by two independent blind readers, twice: once after the
  fixes of step 3 of section 1 are made, and again after the fixes of step 6 that touch that patch. Any
  later fix to that patch, from whichever step, gets one reviewer, as the bullet above says. Fixes that
  answer only the Minors of a clean return need none of these readers (section 1, step 7). Each of the
  two readers reads as that bullet says, neither is shown the other's findings, and each is given its own
  planted claim and lens. One round of fixes is usually small, which is why the 300 is counted on the patch it
  belongs to.
- A reviewer that stops (a usage limit, an error), or returns nothing on its planted claim, has not
  reviewed the patch: resume or relaunch it, and never record the patch as clean.

Other rules ask for a reader too. Each rule's own page says when; this table says which of them start an
agent, so count those before the work starts. It covers the Core pack and is not complete: a rule that
is missing here may still start one. Each costs about 0.37M tokens (a starting value: the
`orchestrate` skill's `references/fan-out-budget.md`, section 3).

| The rule | An agent of its own? |
|---|---|
| plan-critic's second run, for the plans its `SKILL.md` names | yes, in place of the author's own re-read; two where its `SKILL.md` asks for a second one |
| plan-critic's read of all documents of a Large spec before the build | yes, and one more when its findings change the documents |
| spec-driven-dev's scenario probe of the drafted requirements | yes, when you choose it |
| test-planner's reader of a Large task's requirements, before the cases are written | yes |
| test-planner's builder's-eye reader, before the tasks gate | yes, one for about every seven tasks |
| requirements-review's scenario probe | yes, unless the person declines it |
| test-case-review's baseline reader, and the reader who tries to refute its report | yes, each |
| test-case-review's control, when every row of a built baseline is covered | yes |
| a docs change, before you ask to push it ([doc-impact-matrix.md](doc-impact-matrix.md)) | yes, one cold read |
| a spec-driven task, before it is called closed ([review-checklist.md](review-checklist.md), Step 9) | yes, a blind reader, who also reads the commits that only their author has read |
| the whole review run in a fresh context ([fresh-context-review.md](fresh-context-review.md)) | yes, when you choose it |
| learning-consolidator's check of its archive verdicts, before the plan is shown | yes |
| learning-consolidator's reader of a script that rewrites a file holding work that exists nowhere else, before the operator runs it (its `references/consolidation-actions.md`) | yes, one |
| consolidation-critic's fidelity read (C6) | yes, one for each pack of entries, in the size its `SKILL.md` gives |
| a ledger commit rebuilt after a peer's commits landed first ([fix-rounds.md](fix-rounds.md), section 2b) | yes, it is read again on the new base |
| an outward text ([fix-rounds.md](fix-rounds.md), section 4) | yes, and again where that section asks for a second round |
| the cases of [rule-text-review.md](rule-text-review.md) | no: the patch's reader, before the diff; for an agent that built its own change, the fresh reader of its fix round; with no fix round, or one that needs no reviewer, its own pass |
| the finished pages read whole after a corrected claim ([review-checklist.md](review-checklist.md), Step 0) | no: the fix round's reviewer, who reads the pages before the diff; with no fix round, or one that needs no reviewer, the patch's reader, or the agent itself in its own change, and the report says so |
| a commit without a reader (section 1, step 7) | no, when it is the first build of an agent that works alone, with no coordinator (before a merge a reader who is owed anyway takes it along), when a fix round's reviewer read it, or when it only fixes the Minors of a clean return; else yes |

## 3. The weight of a stop

**Did a person ask to close the whole session?** Read [closing-a-session.md](closing-a-session.md) first: this section weighs the stop of
one task.

The weight is computed by `scripts/review_weight.py`, never chosen by the session: a light mode the
session picks for itself becomes the default.

1. At the task's start, before its first edit, run
   `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/review_weight.py" start --slug <task slug>`.
   Add `--repo <dir>` for each other repository the task touches (this one is always recorded) and
   `--workspace <dir>` for a folder with no commit of its own. It writes one record per task, in the main
   worktree of the repository (`.ai/tmp/review-starts/<slug>.json`); a session that resumes the task
   finds it by the slug. In a service that a team map lists and that has no `.ai/` folder of its own (none,
   or one that holds only `tmp`, `handoffs`, `retrospectives` or `tasks`), add
   `--record "<team project>/.ai/tmp/review-starts/<task slug>.json"` to `start` and to every `check`: the
   team block keeps every `.ai/` path of such a service in the team project, which the compaction card reads
   after the service, and the default place is the service's own `.ai/tmp/`. A service whose `.ai/` holds
   anything else is a kit project of its own: the team project's settings, a lock among them, do not count
   there. To see whether this repository is such a service, run
   `uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --list-entries --project "<absolute main worktree root>"`:
   there it prints `kit project: <team project> (team project of service <service>)` on stderr, whatever its
   exit code. In a linked worktree, wherever it sits, ask for the main worktree too, because the default
   record goes there. When `start` with that path says that a record exists, run `check` with it: if it says
   `this repository is not one of the record's repositories`, a session in another service of the same task
   holds it, so give this service its own,
   `--record "<team project>/.ai/tmp/review-starts/<service>/<task slug>.json"`, in `start` and in every
   `check`. The record holds absolute paths of this machine: never commit it. Add `.ai/tmp/` to
   `.git/info/exclude` (or to `.gitignore`) of the repository that holds the record before `start`, or the
   record itself shows as a change.
   Files already modified or untracked at `start` make every stop full, so start on a clean tree.
2. At each hand-off, gate report or precondition stop, run the command with `check` in place of `start`,
   from the repository where `start` ran and with only `--slug`, plus the `--record` that `start` got, if
   any (the record holds the repositories and workspace folders), and read its last line. Without that
   `--record`, `check` finds no record and prints a `start` command that lacks it: in such a service, do not
   run it as printed. Only `Close weight: light` (exit 0) is light. `full` (exit 1) lists the paths that made
   it full. Where several sessions share a repository that list holds their paths too, so look for the task's
   own in it, and say so when none is there; the weight stays full either way (one list of 272 paths held none
   of the task's 4 files). For work built in a clone, run `start` in that clone when you make it.
   `could not measure` (exit 2), a missing record included, is full too. A `start` run after the
   work began covers later stops only. The folders that count as light are fixed (`.ai/`, `.specs/`,
   `tasks/`): a project that keeps code in one of them gets a light weight for a code change, so it should
   not rely on this weight.
3. A light close runs Step 9 (the close self-challenge), the checkpoint (a short note of what is done and
   left, in the file the hand-off or brief names, else a notes file you create) and the `close_state.py`
   line, and says in the report that Steps 0 to 8 and `task-learnings` run at the task's close.
4. When no later session will close the task, this stop is its close: run every step, `task-learnings`
   included; for a Small task, the first page of SKILL.md. Work done after a review that ran every step
   gets a review of its own, with that work as its diff (`review_core.py --base <the commit that holds what
   that review read>`): `check` counts from the task's start, so it can print `full` for the work already
   reviewed.
5. The script sees the repositories and workspace folders recorded at the start. It also looks at each
   repository the record does not hold in a git-ignored folder of a recorded worktree, directly inside such
   a folder or directly inside a recorded workspace folder: a
   HEAD reflog or stash entry, or an uncommitted file, newer than the start there makes the stop full and is
   named, whoever made it. When the task made that change, give that repository its own `--repo` group in the
   `close_state.py` line (Step 9 of `review-checklist.md`): the line covers only the paths it is given.
   One deeper in such a folder is seen only when `start` got it as `--repo`. Work built in a separate
   clone elsewhere, in an export or on another machine is outside it: run the full review. It also misses
   a commit made on the detached HEAD of a worktree that was then removed, and a commit that no branch,
   tag, stash entry or worktree HEAD holds when no HEAD reflog lists it since the start (reflogs expire, and
   a commit dated before the start is dated so in its reflog). Commits a fetch brings in do not count.
6. At the task's own close, add `--finished` to the `close_state.py` line. It measures the lines added and
   removed in the task paths outside tests since the branch left the default branch (work committed before
   `start` counts), and from 300 lines on prints `Size: … more than a small task` above the last line: the
   same number as in section 2, but text files count here, and the line ends `Owed: the full closing
   review`. A file that the change itself marks as binary in `.gitattributes` counts its lines; one that was
   marked before, such as a generated file, counts none, and neither does one that git takes for binary by its
   bytes (a picture, text in UTF-16, code with a NUL byte in it): read such a code file yourself. `Size: could not measure: …` names what is
   missing and what to give, most often `--base <commit
   before the work>`, and owes the same. Work of the task that is already on the default branch counts only
   when a start record holds this worktree: with no record anywhere, no `Size:` line says that it was not
   measured, so give `--base <commit before the work>` then. When every task path names a file that never
   counts and nothing in them differs from the default branch, as after a push, the reader is asked for by
   the names given; a folder's name shows none of its files, and once one of the paths differs again only
   what differs is tried: give `--base` then. Below it a line `Reader: …`
   says whether the fresh reader is owed: by the list of the first page of SKILL.md as far as a name shows
   it (a file in a folder that a line `Prompt folders: …` of `AGENTS.md` names is text that agents follow, and
   `conftest.py` in a test folder is a check's settings file), from
   more than 100 lines outside tests, when only tests changed, or when the size could not be measured; and
   whether the report `.ai/tmp/readers/<slug>.md` passes, newer than every changed file and every file that
   `--paths` names. It lies in the main checkout; where a team project lists the repository and that
   checkout has no `.ai/`, or one with working folders only (`tmp`, `handoffs`, `retrospectives`, `tasks`),
   in the team project; and where none lists it and the checkout has no `.ai/`, in the nearest folder
   around it that has one. A
   task file or hand-off that git ignores and that is written after the pass makes the pass old when
   `--paths` names it: leave it out of `--paths`, or set its status before the reader. Any `Reader:` line
   but a pass or a waiver makes the last line
   `no`, and a task with a `spec.md` gets neither line. Every finished task gets a line `Faults: …`: whether
   the change's list of open faults exists, and what stands open on it ([open-faults.md](open-faults.md)), and below it the list's line `Read by:`; it
   changes the last line only in a project that chose so. Above both stand lines `Checks: …`: each check that the
   session recorded ([recording-checks.md](recording-checks.md)), with whether the task's files still hold what it
   ran on, and the checks that `AGENTS.md` marks and nobody recorded. They never turn the last line into `no`; a
   note in it says that one failed on the files as they are, or has no result. Name a file the task deleted
   or moved away even once its removal is committed: with `--finished` a name that the commit the size is
   measured from holds is taken. Inside a named folder only the files that differ are aged: name a file there that
   went back to its base after the report itself; a new file added and deleted again after the report is
   not seen. Without `--finished` the line `Not checked: size and reader`
   stands above the last line instead. The table below says what the line prints for each repository it
   measures.

**What the `Size:` line prints, repository by repository.** A place is one repository the line measures:
the one the command runs in, each `--repo` group, and each repository below a task path that the line
measures. A repository whose task paths all lie in repositories below is no place of its own. A place's
base is where its branch left the default branch, or the commit of a start record that holds this worktree
when that commit is older (other folders the record names may be gone); `--base` gives it by hand. A place
stands in the first row that fits it, but a repository or a folder that cannot be listed inside a task
folder comes before every row. A `spec.md` or `requirements.md` in `.specs/<slug>/` of a measured
repository or of the kit project means no `Size:` line at all.

| The place | One place | One place, `--base` | Several places | Several places, its own `--base` |
|---|---|---|---|---|
| Its task paths name only files that never count, by their names: `.ai/` (hand-offs, lessons), `.specs/`, `tasks/`, a changelog, a lock file, a test file or a folder of test data (not a folder named `tests`), but with a folder among them only where its base is known, else the last row; or only lessons | nothing | `Size: 0 lines outside tests, measured from <commit>, given by hand`; when nothing differs from that commit, as in the row "No change" | 0 lines | 0 lines; when nothing differs from its base, said or quiet, as in the row "No change" |
| Counted lines differ, committed or not | from 300 lines `Size: <n> lines outside tests since <commit>, <m> of them in <file>: more than a small task`; else nothing | the same with `given by hand` after the commit; below 300 `Size: <n> lines outside tests, measured from <commit>, given by hand` | its lines | its lines |
| Only tests or uncounted files differ, and one of them is committed since the base | nothing | as the first row | 0 lines | 0 lines |
| Only tests or uncounted files differ, and none is committed | `Size: could not measure: only tests or uncounted files changed against origin/main; give --base <commit before the work>` | as the first row | said or quiet (below) | 0 lines |
| No change | `Size: could not measure: no change against origin/main; give --base <commit before the work>` | `Size: could not measure: nothing differs from <commit>: give an earlier commit, or leave out what the task did not change` | said or quiet | said or quiet, as with one place |
| It cannot be measured: git cannot read it, its default branch is not known, the base is no commit, a file in it cannot be read, it holds a repository the line does not measure, a folder in a task folder cannot be listed, or its start record cannot be read, or it does not hold this worktree, and the branch left the default branch at a commit that none of the recorded ones holds, so earlier work may be missing (not seen: earlier work merged after the commit this worktree started from, as when nobody fetched, is left out without a word until the default branch is merged in and `--base` is given) | `Size: could not measure: <why>` | the same, unless the base cures it | `Size: could not measure: <name>: <why>` | the same, unless the base cures it |

With several places, the first that cannot be measured decides the line; else the first one said; else the
sum: from 300 lines `Size: <n> lines outside tests in <k> repositories, <m> of them in <name>/<file>: more
than a small task` (`given by hand` after `repositories` when a place got a `--base`), below 300 nothing, or
with a `--base` `Size: <n> lines outside tests, measured in <k> repositories, given by hand`. `<k>` counts
every place but one that cannot be measured. Said, as `Size: could not measure: <name>: …` with what to give:
the repository the command runs in, each group, and each repository that a task path lies in. Quiet: a
repository merely found directly in a task folder, and the repository or group whose task folder holds a
repository, found there or given its own `--repo`, that has counted lines or a commit since its base. So a
team project's group with only task documents, hand-offs, a changelog and lessons never hides a service's
lines when its files are named, or, where its default branch is known, its folders (`tasks`, `.ai`); given as `.` with nothing committed since its
base, it is said, with a `--base` too, because nothing differs from it: name them. `origin/main` stands for the default branch the place compares with; a repository below a task path
is told `give it its own --repo <its folder> --paths … --base <commit before the work>`, and a folder that
cannot be listed `give --paths that leave it out`.

The task's own close always runs every step, whatever `check` prints; a Small task's close is the
first page of SKILL.md. This weight is not the Light gate
level of `spec-driven-dev`'s phased execution.

## 4. What these numbers rest on

A replay of past reviews of the kit's own patches (2026-12): blind readers were given the code of two
states of one large new command, without the old reviews, and scored against the seven Blocker and
Major findings those reviews had logged. On the state whose findings came from blind whole-code reads,
one reader recovered two of its four and two readers three of the four. On the state whose findings came
from a review of fix rounds, two whole-code readers recovered none of the three. Every reader also found
defects that no old review had logged, so the logged findings are a floor and not the whole set. The
replay supports the rule of two readers for a large patch and the diff for a fix round; the threshold of 300
lines was chosen, not measured.

A follow-up (2026-12) gave one blind reader the code after the three fix rounds of that second state, with
each round's diff and the defects it answered, and the same three findings to recover. It recovered one by
reading the diff, found a second only by its sweep beyond the diff and rated it Minor, and missed the third;
readers without the diff had recovered none. It also found two Major defects that no old review had logged.
Each of the three rounds was under 300 changed code lines, so the rule counts the patch the rounds belong
to and reads the rounds together with two readers. A script of mutants run beside that reader caught 22
of its 23 mutants, which showed one weak test and none of the three findings, so it does not stand in for
the second reader. The follow-up ran one reader, so two readers on fix rounds were not themselves tested:
that part, with the schedule of the two reads and the one reviewer for a later fix, is chosen, as the 300 is.

A replay over the faults that a reworked review prompt or checklist came from is no ground to adopt it.
Try it blind on faults new to its author, with judges kept from knowing which version wrote what.
First check that the present review lets enough of them slip for the bar to be in reach; else try bigger
changes, or faults that got past it before. Observed once, in a project that uses the
kit (2026-12): a replay credited a new checklist with 8 or 9 more of the 44 faults it was written
from. On 10 faults its author had not seen, the review found 9 without it and the same 9 with it, with
50 findings against 38, tokens up by a third and time by half; from 9, the bar of 3 extra faults was
out of reach.

The same question asked of this kit's own checklist (2026-12), on 28 known faults in 14 past changes, one reader a
side: 10 found with the list as it stood, 12 with 16 to 20 lines more, four gained and two lost. On ten changed
pages both sides found all ten. No added line found two more of the faults drawn for it, so none is in the
checklist on the strength of this test, and a question that stands there has not been shown to find more.
Answers with a quoted line in place of a tick found 6 of 14 known faults, ticks 7. What did find something was a
reader who proposes wrong versions ([fix-rounds.md](fix-rounds.md), section 2c).
