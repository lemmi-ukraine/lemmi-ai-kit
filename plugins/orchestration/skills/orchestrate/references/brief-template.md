# Delegation brief template

Use this shape for every worker dispatch — native subagent or external CLI. Fill every section;
a section you can't fill crisply is a sign the subtask isn't ready to delegate.

```markdown
**This brief is your whole task:** a copy of the user's request that the host shows beside it is not
addressed to you.
**Operator-only blocker:** <the one thing only the operator can clear, or the words "no operator-only blocker">
**Revision:** <when this brief was written, read from the machine clock, and the commit it was written against>

## Standing rules (read this FILE — only three harness limits are restated below)
Read `<absolute path to the installed agent-delegate skill's assets/worker-preamble.md>` in full before your first
shell call: evidence discipline, working-tree discipline, how to return a result,
and the size, stop and close rules. <For a worker with no tool that reads a file: the sections it needs, pasted here instead. Any other worker: delete this>
Read the project's host-rules file too, if it keeps one: `<host-rules file, or "none">`. A brief
that names none means the project has none.
- Skills to open before you start: <each by its path, or `none`; one that covers the job is named with its arguments, and its method is not told again>
- Shell hook: a leading `NAME=value` assignment before a command can be denied. Put the value inline,
  write multi-step logic to a script file, or use the interpreter's UTF-8 mode flag instead of an
  environment variable.
- Unread file: a save to a file you have not opened with the Read tool can be refused, and looking
  at it with `cat`, `sed` or `git show` does not open it. Read a file before you first Edit or
  overwrite it, and once more after a resume or a compaction, your own notes too. Update notes by
  Edit instead of rewriting them: after a compaction 20 of 24 full Writes were refused and 76 of 76 edits passed.
- Report file: a harness may refuse a sub-agent's write of a file named like a report (report,
  findings, summary, analysis). If yours does, return the report instead (preamble section 4); the
  refusal ends the report file only, and your checkpoint, never named like that, is still written.

## Goal (one concern)
<single outcome this worker owns; put any list it must answer point by point in a file named here>
**Problem:** <what is wrong or missing today>
**Value:** <what is better, for whom, once this is done; a volume target such as "N items processed" is not value>

## Context (so you don't re-explore the repo)
- Files: <paths the work touches, with one-line roles, and each pattern to follow by its exact
  file> — a STARTING SET, not a boundary
- Read budget: <the files read whole, and the ones read only by grep or by their headings; reading
  everything whole can cost more context than the work. Name each file that is longer than one call of
  the Read tool returns, with the ranges to read: its reader gets the first part only>
- Constraints/conventions: <the TASK-SPECIFIC rules — inline them, don't cite them>
- Known facts: <what the orchestrator already verified; state these as COMMANDS that regenerate
  the figure, not as figures — a brief's measured premise is the most common thing to go stale>
- Out of scope: <adjacent things this brief must NOT touch, in two lists: read but never change, and
  never open (where one list did for both, three builders of one task had to work out which was
  meant). Repeat each path not to open verbatim, in review briefs too (one reviewer opened a folder
  its brief did not name; four agents whose briefs named it did not). Where a subject must not run,
  say that copies, ports and transcriptions of its code count as running it, and give a permitted
  one-off a size, such as one expression or tens of lines ("a short one-off" became a 560-line
  transcription of that code)>
- Budget: <how many sessions this work needs and how it splits, written before phase 1>
- Stop line: <for a sub-agent, a tool-call count with the item it completes first, never a token
  count, which it cannot see (calls by kind of worker: `fan-out-budget.md`, section 3). For a session,
  unit, number, and the command that measures it, with a new number in every prompt that continues
  it. Even at this line, a written change still gets its test: finish both. For context size the
  command can be
  `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/context_meter.py" TRANSCRIPT --window TOKENS`, which
  only reads and never stops or advises>
- Ledgers: your task's own file in `.ai/learnings/` (the path `learnings-file` prints), `.ai/ai-changelog.md` and, for appends only,
  `.ai/improvement-hypotheses.md` stay open to your appends whatever the file set says (a Status or
  marker edit stays with the validator's run, not with you). <Where the project or the plan bars
  workers from these files, replace that sentence with the writer rule: the brief names one writer
  for each entry (the worker in its own branch, the session that receives the return, or the next
  consolidation) and adds the files to that writer's set; any other worker returns its drafts and
  lists each as not done, with the writer's name, under `## Status` in a hand-off.> A sub-agent drafts its lessons instead (Close step 3).
- Durable state: <the git-excluded folder that each verified commit's patch is cut into, the
  free-disk check before a wave (its floor is in `scratch-cleanup.md` § 4; copy no number here),
  and the free space below which a worker stops (start with 2 GB); section 2 of the worker
  preamble gives the other lines>
- Heavy runs: <"none", or the ones this worker may start (a full test suite, a whole-project type
  check, a container stack) with the project's free-memory command, memory idle line and memory stop
  line, or "no memory lines"; section 2 of the worker preamble says when one may start>
- Scratch folder: <the one folder the worker puts scripts, fixtures, captures, logs, clones and its
  test runs' `--basetemp` folder in: its own, inside the coordinator's scratch area, git-excluded,
  and not under the OS temp folder; plus any worktree this brief lets it create. A green test run
  clears its `--basetemp` folder in the same command; who removes the rest, and when: the
  `orchestrate` skill's `references/scratch-cleanup.md`>

## Service (only in a brief for one stream of a multi-service plan)
Paths are workspace-relative and start with the service as the team map names it (`billing`, or
`apps/web` in a monorepo): a worker started inside that folder drops that name, and one started at a
monorepo's top folder keeps the path as written. The team-map row travels whole, because a worker
started inside a repository reads no file of the parent folder. The lookup line prints the same row
where you can run the kit's commands; the row is the copy you can always read.
- Repository: <the service, as the team map names it: its folder name, or its path in a monorepo>
- Team-map row: | <service> | <owner> | <language> | <rules file> | <test command> | <produces> | <consumes> |
- Team-map lookup: `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-map --workspace "<absolute workspace folder>" --service <service>`
- Rules file: <the repository's AGENTS.md, from the workspace folder>
- Skills: <the paths of the repository's own skills that fit this work, or `none`; `git -C '<repository folder>' ls-tree -r --name-only <commit> -- .claude/skills .agents/skills` lists them at the commit the stream starts from, without the service in front> (read them before your first edit: a session that started above the repository has not loaded them)
- Contracts: produces <id>@<version>; consumes <id>@<version> (changed) <`none` for an empty side; `(changed)` follows a contract this change alters>
- Contract tests: <id>: <path> (published by <stream>) (written by <services>; run by <service>) <one entry for each changed contract; `(published by ...)` only when that stream creates the test; `<id>: none: <reason>` when no test is possible>
- Write scope: <path>, <path>, <path> (scratch) <every path starts with the service as `Repository` names it; one is the scratch folder>
- Predecessor streams: <stream ids, or `none`>
- Predecessor pull requests: <repository#number (what it adds), or `none`>
- Spec revision: <repository>@<7 to 40 hex digits> <the tracked location's commit this brief was cut from>

## Definition of done (self-checkable)
- <command that must pass / observable behavior / artifact that must exist>
- Proof: save each command's output to a file and return its path; a typed result is no proof (one was
  typed for a command never run), and the coordinator reads the file. A worker that may not write
  returns the command with its raw output, and the coordinator runs one of them again.

## Report back (at most 200 words; everything longer goes in the files the report names)
The same cap holds for a workflow's result field. <Where a program caps a field of the answer: the
cap in its unit, and "count before you return"; in one period 16 returns were refused for their length
alone. No such cap: delete this.> In the coordinators measured, a capped return took
about 0.5K characters of their context and an uncapped one about 4.9K.
1. What you did (≤5 bullets), and every step your brief or a skill you ran lists, each marked done or
   skipped, with the reason for each skip
2. Definition-of-done result (command output / evidence; cite a line as commit, path and line:
   `1a2b3c4:src/app.py:80`)
3. Premise problems: each statement of this brief that did not hold when you checked it, with the
   command that showed it; if none, what you checked. Then anything else surprising or off-brief you
   noticed (do not fix it)
4. Files changed (exact paths) — if any; and every script you wrote, with its size (a copy of a
   subject that must not run is found from this list and deleted); and what you leave on disk, with
   sizes from `du -sk`: your scratch folder, any worktree you made, any test-run tree you kept
5. Your own error history — killed commands, crashed scripts, broken checkers, reversed conclusions

If you may write files, write this report file EARLY and INCREMENTALLY, not at the end: workers are
killed mid-run by usage limits often enough that a report written only at the end is often never
written at all. In a workflow, never write a report-named file, which some builds of the harness refuse: return
the whole report in a field the workflow's schema defines for it (for example `report_markdown`),
and write each finding into
your checkpoint as you find it, so
an agent stopped before it returns loses only the work since.

- Start record <only in a brief that starts a task>, for a builder that closes its own work: before
  the first edit, a plan document included, run `review_weight.py start` with your own slug,
  `<task slug>` (the whole command is in post-task-review's `references/effort-weights.md`, section
  3). With a record, a stop before your first change outside `.ai/`, `.specs/` and `tasks/` closes
  light, and a hand-back that holds code is full either way; at a stop that a later session will
  close, a printed `Close weight: light` asks for Step 9, the checkpoint and the close line only.
- Checkpoint: create `<the hand-off file, or a notes file not named like a report>` as soon as you
  have read this brief; then log a line for every item you complete and ahead of any long step, a
  gate run too, each line by a command that prints its own time and slug, so the command writes
  the time and you never type one:
  `printf '%s %s %s\n' "$(date -u +%FT%TZ)" "<task slug>" 'STATUS' >> FILE` (single quotes round the
  status, because a code span between double quotes runs as a command, and no apostrophe in it,
  which would end the quote; a quoted heredoc writes `$(date)` as text, and in a shared file the
  slug says whose line it is). Section 3 of the worker preamble says what the checkpoint holds and
  how a stopped worker is resumed from it. If a compaction happens, open this brief and your checkpoint,
  confirm your last completed item with a command, then carry on. After the commit that ends your last work step, and after each commit made later, add `printf '%s %s committed %s\n' "$(date -u +%FT%TZ)" "<task slug>" "$(git -C '<repository folder>' rev-parse --short HEAD)" >> FILE` at once: the coordinator may start its review from that line.

## Close (run in this order, do not wait to be asked)
**Closing skill of the project:** `<its path, or none>`. With a path, run that skill in place of the
five steps; it leaves out `<which of them, or nothing>`, and your closing message says so.
**No tool that edits or writes a file, such as Edit, Write or `apply_patch`?** Do step 1, then return
your result with your lesson drafts and stop: open neither the review skill nor the lessons skill. A
worker that has such a tool runs all five, also when its task is only to read.

1. Self-challenge: is it detailed enough? Have you missed something? Say what it changed,
   including "nothing".
2. Then the completion review: run `lemmi-ai-kit-core:post-task-review` through the Skill tool,
   whatever the size of the task (a hand-written review does not replace it), if you have not
   already run it. Both run BEFORE the handoff. A worker without the Skill tool reads the skill's
   steps and says so in its closing message.
3. Lessons: a sub-agent runs no `lemmi-ai-kit-core:task-learnings`, in Step 8 either: its handoff holds
   its lesson drafts and `Lessons: not run - drafted for <who started you>`. A session runs it.
4. Save everything into the handoff (the report file or return note your brief names).
5. Then write a short summary for whoever reads it next: bullets, at most 10 lines, plain
   language, no internal ids, with the review's step list and the lessons result in it. Say in plain
   words whether the session may be closed or waits for a job you name, and give, when work is left,
   the line that starts the next session.

Write the hand-off from your project's `.ai/templates/handoff.md`, keeping its line 1 and its
headings as they are (in the kit's template, `<!-- handoff-contract: v3 -->`, `## Continue` and
`## Orchestrator summary`); run the one-file hand-off lint on it before step 5.
```

Rules of thumb:

- **Workers don't invent the plan.** If the worker would need to make an architectural choice,
  the brief is under-specified — decide it yourself first (or make that decision the brief, routed
  to a reasoning worker).
- **Fixers who edit disjoint files at once get one contract of decided items.** Before they start,
  decide every cross-file choice yourself and hand the choices over as one contract. In one fix
  round a contract of 22 decided items let two fixers edit at once: both reached the same reading
  of the one open point, and the only cross-file line left over was flagged by both returns.
- **Inline the TASK-SPECIFIC source of truth; POINT at the standing rules.** These pull in opposite
  directions and the split is deliberate. Paste the convention or spec text that governs *this*
  change — it is small, task-scoped, and a stale reference is the real risk. But give the **standing**
  rules (evidence discipline, tree discipline, how to return, size, stop and close) as a path to
  `../../agent-delegate/assets/worker-preamble.md`: that content is identical across every dispatch,
  and restating it inline was measured to change nothing (violated at 32/32 when restated vs 25/27
  when not, with the only clean transcripts being the ones pointed at a file). Inlining it also
  crowds out the task-specific text that inlining is *for*. The one exception is the three harness
  limits restated at the top of the template (a denied leading `NAME=value` assignment, a refused
  save of an unread file, a refused report file): a worker meets them on its first command, its
  first save and its last write, and the pointer alone did not carry the second one (at least 8
  workers that had it edited unread files).
- **Definition of done must be checkable by the worker alone** — and re-checkable by you at merge
  time. "Looks good" is not a definition of done.
- **The report is for a decision, not a story.** If the orchestrator can't accept/reject the
  result from the report in under a minute, ask for less prose and more evidence.

## Paste line

A peer session the user drives starts from one pasted line, and the brief is the file it points at.
The line carries the items below, so that one of the delegate's preconditions can compare each with
what it finds:

- the state: not started, running in a named window, or done;
- the repository folder, compared with `git rev-parse --show-toplevel`;
- the branch, compared with `git rev-parse --abbrev-ref HEAD`;
- the commit the brief was written against: `git merge-base --is-ancestor <commit> HEAD` ends with
  exit 0, also when new commits lie on top of it. Exit 1 says that the branch no longer holds it (it
  was reset or rebuilt), 128 that this repository does not know it: fetch first, a shallow clone with
  `--unshallow`.

A line that disagrees with what the delegate finds, or that holds a placeholder, is a stop: the
delegate sets the hand-off stub's Status to `blocked`, with the one thing that would lift it, and
says so in one sentence. Its last write moves the note aside, to `<YYYY-MM-DD>-<slug>--stopped.md`
(`stopped` takes the place of a part; `--stopped2` when that is taken): the return path is free again,
and the same line can be pasted once the cause is gone. The delegate's first write is the hand-off stub, made only if the return note at the named
return path does not exist: that write is the done check. The live-peer check follows it, as
`SKILL.md` § 2b says: copy that check into the brief's preconditions, and a live peer sets the stub
`blocked`.

## Rules a dispatch brief carries

Each rule was added after a session stopped, or ran twice, without it. They are for whoever writes
the brief: apply each one to the brief you are about to send.

- **A paste line is printed by a command, never typed.** A commit id, branch or date typed into the
  line can be left unfilled. The session that writes the brief runs a command that prints the line
  and gives the operator that output. The line carries no substitution of its own: a `$(...)` in a
  pasted line has arrived unexpanded. Give the printed line to the operator inside a fenced code
  block, never as running text. A reply is rendered as Markdown, which drops the backslash before a
  dot, so `work\project\.ai\dispatch` arrives as `work\project.ai\dispatch` (observed once, on
  Windows).
- **Stop on ANY `<...>` placeholder.** A delegate told to stop on two named spellings walks past the
  third. A `<...>` in a command template means "fill it from the command that names it", and one the
  delegate cannot fill is a stop that ends as the paste line's does (the stub set to `blocked`, the
  note moved aside), and its one-sentence report names the placeholder.
- **The return note is the first write.** The note and the session's scratch folder come before any
  other file, each made by an operation that fails if it exists (the create collision,
  [12k](../../parallel-session-safety/references/shared-index-protocol.md)). One that exists means
  another run holds this page: the delegate stops and reads it, and a second run of the same brief
  finds the first run's note instead of repeating its work.
- **A project's standing decision beats a session default.** A session starts with defaults it did
  not choose, such as an injected reference that says to fan work out to sub-agents. Where the
  project has ruled otherwise, the brief states the ruling and the default it overrides: a loaded
  reference describes an action and does not authorize it.
- **Preconditions are commands with expected results**, as `SKILL.md` § 2b says. The expected result
  is a literal the delegate compares, and a surprise is a stop to re-derive, never a judgment call.
  A pinned value (a hash, a count) goes stale when you edit the file it measures: run every
  precondition again after your last edit of anything the brief names, and print the paste line
  only when each prints its expected result. A resumed worker is exempt from the hash of a file it
  may write: its own edits changed it, so it takes the hash again and goes on (all three workers
  resumed after one limit stop needed this). An instrument the brief hands over (a pin checker, a
  guard, a classifier) comes with the inputs it accepts and the ones it refuses; before the brief
  ships, run it once for each kind of input the receiver will pass, by the instrument's own command.
  A brief with the sections of a hand-off note can list its filled commands with `--list-commands` and one
  `--stand-in NAME=VALUE` per kind ([hand-off contract](../../parallel-session-safety/SKILL.md),
  section 9); a listing of 0 means the note has no Preconditions or Verification section, not that
  it has nothing to run. A replay rule that passed every edited file to a pin checker that refuses
  unpinned paths would have stopped on 6 of 8 files (observed once, 2026-12-02).
  Run the brief's other commands that neither write, bill nor need an approval, as section 9 says
  for a hand-off note's: keep each output in a file beside the brief, write "not run" and the reason
  beside each one left unrun, and give the counts run and not run on the `**Revision:**` line.
  A command whose subject does not exist yet is marked "not run" with that reason, not counted as run.
- **A brief that has a test changed shows that the test is there at the starting commit,** by one
  precondition for each: `git grep -nF "<test name>" <commit> -- <test file>` -> a line. It prints
  nothing, with exit 1, for a missing name and for a missing file.
- **Names and fixed words are taken from the file that defines them, never typed from memory.** Print
  a signature, a field name or a key from the code, or compare the brief with the code by a checker
  that has found a planted wrong name: of 45 parameter lists quoted in one project's notes, 2 held
  names that the code lacks. A brief that asks for a filled form names the form's file, and the author
  runs one filled form through its check first: a list of fields typed from memory held 6 of 12, and a
  prescribed status word that the check refuses cost five sessions a round each.
- **The brief's first lines say what to read before the first command.** A brief that lists its
  state commands or preconditions above the line that points at the standing rules puts the
  delegate's first shell call ahead of that read, and the first call is where a leading assignment
  or a `cd` goes wrong. Keep the pointer to the worker preamble, and to the project's own host-rules
  file when it keeps one, above every command, and word it as "read these, then run the first
  command". The done check and the live-peer check are commands too. The skeleton above already puts
  its standing rules first; a kickoff with a section order of its own must do the same, because a
  rule inside a document the session reads in the same step as its state commands is read after
  them.
- **Keep the skeleton's Start record line.** Without the record it asks for, every stop of the task
  runs the full review, and one written later can miss the edits made before it and print `light`
  falsely. Of 16 reviewers and verifiers in one run, those that ran every step after a `light` were
  among the costliest.
- **A kickoff that says "any other reply is a no" says what a plain affirmative means.** "Yes" is the
  likeliest reply. The brief lists what it permits (commits by explicit pathspec, say) and what stays
  the operator's (push, tag, release), so the delegate neither does everything nor stalls.
- **A brief filled in at launch ends with a marker block, and one of its preconditions searches for
  the marker.** The placeholder line is one word, `ADDENDUM-` followed by `PENDING`, written
  without brackets. The precondition searches for it as a regular expression with one character
  in a class, `ADDENDUM-PEN[D]ING`, which does not match its own text. A match means the launch
  addendum is missing: the delegate stops and says so. Certify the check before the brief ships:
  it prints True for a file holding the placeholder, and False for a file without it and for a
  file holding only the check line.
- **Before you write a brief, read the project's rules and the index of its notes again, as they stand on
  disk, and again before each wave.** What your session loaded at its start does not change when somebody
  edits the file, and a brief passes the old rule on to every worker.
- **A brief lies in the spec's `briefs/` folder, or for work without a spec in one folder that the project
  names, never among the hand-offs:** whoever looks there reads what came back, and a brief is an order that
  nobody may have started. No folder named: take one, and say which in your report.
- **Write the brief with the file tool, check that the file exists, then launch the agent that reads
  it in a later message.** Never launch an agent in the same message as the command that writes its
  brief: a heredoc holding quotes broke with an unexpected EOF and wrote nothing, and the agent
  launched beside it searched for its missing brief and walked folders its rules forbid (it printed
  five file names and opened none). The prompt then says one thing: read that file and follow it. What
  occurs to you while you launch goes into the file first, because a successor, a reviewer and you
  read the file and not the prompt: five of eight workers of one day had started from a prompt that no
  saved brief held.
- **A brief that runs tests names one `--basetemp` folder inside the worker's scratch folder,
  reused and cleared after each green run, and asks for no new clone or virtualenv per run**
  ([scratch-cleanup.md](scratch-cleanup.md) section 3): about a dozen test-run trees of about 2 GB
  each, left by full runs, sat in one coordinator's 88 GB scratch area beside 171 repository copies
  and 11 virtualenvs (observed once). **A builder's or reviewer's brief also names the test files the
  worker may run and bars the whole suite, unless it gives that worker the gate run** (a builder in a
  worktree of its own, [SKILL.md](../SKILL.md) § 1b; a session that no coordinator follows) **or the
  suite takes seconds**, because only a gate run on a real checkout decides: in two exports, which
  hold no git, the suite failed the same 61 tests with the patch and without it, and on a real
  checkout it passed (observed once). Such a brief also says that the worker's completion review
  lists the suite as not run, barred by the brief: the Close block orders that review, which
  otherwise runs the tests of the affected area, and the whole suite where no CI runs it.
- **A builder's brief says to read the spec's `test-cases.md`, when it exists, before the first red
  run, and to look for it, or a newer version, again before the commit.** A verification plan that
  landed in the middle of a build could be shown red only against a stub, after the code was written
  (observed once).
- **A brief never tells an agent to run a user-only skill.** For example `commit-message`: when the
  operator asks for a commit, the agent writes the message from the change itself and says the
  skill is the operator's to run.
- **A commit message holds nothing that the push makes wrong.** Write it for a reader of the
  repository: a check left out is `Not run: <check>`, never "CI after the push" or "not pushed yet"
  (seven messages held such words, wrong or stale once pushed). What starts a check stands in the
  project's workflow files (`on:`); a push of a branch with no pull request can start none, so a
  session that needs the checks asks for the pull request. Before the push,
  `git log <base>..<branch> --format=%B | grep -n -i -E 'push|CI after|session|developer'` finds
  such words while an amend is still cheap.
- **A brief closing on a commit or an in-browser walk of the app schedules the read-through and the
  dependents search ahead of that**, or permits one replaced commit or a repeat walk: the Close
  block runs after the last work step, and in one run its review cost a replaced commit and found
  a second file to change, outside the worker's set; in another, a second walk (about 20 minutes).
- **A rule pasted into every brief must hold for every worker and every project it reaches.**
  Name the kinds of worker it goes to (a native sub-agent, each external CLI) and put the fallback,
  or a pointer to the project's own value, in the rule itself: the close block once told external
  CLI workers, which have no Skill tool, to run a skill through it, and its hard-coded hand-off
  marker `v3` drew 25 override sentences in the briefs of a consumer project that pins `v1`. Check
  every role's rules against that role's task too: a ban on opening the decisions, meant to keep the
  readers blind, also went to the agent that had to compare their findings with those decisions, and
  it left the comparison out. Give the comparing step rules of its own: blindness ends there.
- **A brief that lists acceptance criteria names who ticks the boxes and who writes the Status
  line.** A worker that is not named edits no task file; the worker preamble says how it returns
  the criteria.
- **An implementation brief for an approved slice starts from the gate's approval record.** One of
  its preconditions greps that record for every operator-question id the slice's tasks cite,
  expecting each to be found with an answer or "default accepted"; a count of 0 is a stop, never a
  reason to assume the default. Evidence level: observed in one project's notes, not yet repeated;
  an uncalibrated default.
- **A rule changed while sessions or workers run is sent to each running one as a message.** A
  session reads its brief and the files the brief names once, so a change that is only written to
  a file reaches only the sessions that happen to read it again. An agent that a workflow drives is the
  exception: a message starts a second copy of it, so let the run return, or have each part read a rules
  file as it starts. The revision line under the
  blocker line says which version each one read.
  Write a ruling into the spec before you send it, because reviewers read the spec and not your
  message. A ruling that stops or refuses something also names the case it must never stop, and a
  test runs that case.
- **A brief for one stream of a multi-service plan is linted before it is dispatched.** Run
  `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit brief-check "<absolute brief file>" --workspace "<absolute workspace folder>"`
  and show what it prints. Exit 0 is clean and exit 1 lists findings. Exit 2 is never a pass: a run
  that says `could not measure` is shown as unresolved, and one that says `no verdict` found no
  Service section, so the brief is not one for a stream of a multi-service plan.
- **The Service block's lookup line is filled in before dispatch.** The line is a command a worker
  may run, so fill `${KIT_CORE_PLUGIN_ROOT}` with the absolute folder of the Core plugin,
  `<absolute workspace folder>` with the workspace's absolute path and `<service>` with the
  service's name, and leave no `<...>` in the brief: a worker stops at the first one. Keep the
  team-map row as well, because nothing shows that a worker inside a repository can run the kit's
  commands; the lookup line is a convenience and never the only copy. `brief-check` reads the line
  and reports a service the team map has no row for.
- **Walk every work item and every DoD item against every limit the brief sets.** The limits are
  the allowed commands and tools, the write set (with the tests, manifests and version bump the
  work needs), network access, call or token caps, the final-message format and any document the
  brief tells the worker to obey. Resolve each conflict or name the exception in the brief: a
  worker that meets one stops, asks or returns UNKNOWN, a round trip each. In a consumer project
  (11 sessions, 2026-10-28 to 2026-11-24), 40 of one worker's 79 shell calls broke a read-only
  allowlist that left out commands the brief's own evidence rule needed. Walk the write set itself
  against your own as well: a brief never grants a path its author may not change, so a session
  limited to some paths puts those paths into the write set, never the folder that holds them
  (what the worker reads and searches is still a starting set).
- **A brief that sets a deadline, or moves a step out of its plan, names what may be left undone,
  which acceptance rows wait for it, and the state each such row is reported in until then.** An agent
  given a bare deadline dropped five mandated steps, and the operator found out by asking.
- **A change to CLAUDE.md or a harness settings file is in no worker's write set.** A harness may
  refuse a sub-agent's edit of either, whatever the brief says, because no agent message authorizes
  it (observed once in a consumer project: a delegated apply left two plan rows unapplied, and the
  operator-started successor working from the hand-off note did not apply them either). The brief
  tells the worker to return each such change as a paste-ready edit and to list it as not done, with
  the operator named as the writer, under `## Status` of its hand-off; the session that receives the
  return puts it on the operator's by-hand list, or makes the edit after the operator asks for it in
  their own words. Rule text that is true only after the change lands is held back until it does.
- **Parallel workers get distinct ids, and every cited id is checked.** Workers that number their
  own findings or questions collide: three readers each produced an `XC-01` and a document citing
  their findings cited one ambiguously, and two drafters gave one question two ids (G6 and G-04),
  which an integration step had to fold into the overview's Q- ids by rewriting every reference.
  Make ids unique before any document cross-references them: give each worker a distinct id prefix
  in its brief. Hand out no Q-, D- or CH- id of the spec in advance, since a number that was free when
  the brief was written can be taken when the worker writes: whoever writes the row reads the next
  free one from the file in that same run
  ([12k](../../parallel-session-safety/references/shared-index-protocol.md)). Then check every
  cited id mechanically against the inventory, for what it means as well as whether it exists.
- **Give workers who share a verdict table the rule for counting each verdict, not just its label.** Two
  analysts marked layers as stays, changes or goes; one counted members added in a new layer as a
  change and the other did not, so 7 stay and 5 change stood against 12 stay for two options that
  read alike under either rule. Say, for example, that the layers below a new one stay and the new
  one is listed apart.
- **When an earlier layer of the same spec already has a lessons file, name the next free part in the
  brief (`<slug>--2.md`, then `--3.md`) and say that it replaces the path `learnings-file` prints:**
  that command hands the committed first file out again, so two layers append to one file and conflict
  in the stack.
- **The brief is the whole task.** A Workflow sub-agent is shown the session's user request, and a
  probe told only to reply "ok" followed that request instead, running checks with Read and Bash.
  So every brief, a one-word probe's included, opens with the skeleton's first line, and it names the
  paths its reader must not open. Look at each helper's first calls within minutes of the launch, and stop
  one that works through the session's own start-up list.
- **Fence a trial agent's reads and audit its transcript before scoring.** Sub-agents start in the
  session's working folder: give each arm the same read-fence sentence, and list every tool call in
  each transcript for a path outside the run folder, fired at a planted violation before the first
  run. Where the brief allows a fixed list of calls, let the same script compare each agent's
  `tool_use` blocks, except its hand-back call, with that list, and note next to each result PASS or
  which calls it made: of 16 agents one had made 5 calls where 3 were allowed
  ([where a transcript lies](../../agent-delegate/references/hand-back-and-stamps.md), and how to
  copy the answer from it by script). By default a native sub-agent also starts with your
  instructions (every CLAUDE.md file your session loads), so record its trial as "not isolated".
- **A headless session or Workflow agent cannot write under `.claude/`** (rules, settings, skills):
  Claude Code asks first, and no allow rule, `--allowedTools` included, lets it (2.1.341). Plan an
  operator step for each such write, keep the session's intended bytes so the operator's copy can be
  checked against them, and never read a missing `.claude/` file after an unattended run as the
  skill's failure until the transcript shows the write was attempted.
- **Keep a controls key outside every folder a reader can list.** A reader that listed the session
  scratchpad could open another reader's answer key: store it elsewhere or delete it as soon as the
  controlled reader returns, and while a reader runs write only "one claim altered" into any file it
  may open. Record which reader the key served and when it was retired, and after each note you
  write, search every file the reader was named for the plant's words and values.
- **Write each control claim about one named surface** (the shipped module, the test file), so its
  truth is settled before the key is fixed, and choose a plant whose subject the reviewed document is
  silent on: search the document for the plant's subject first, and take one whose deciding line is
  in the source, because a plant it already answers is refuted by comparing texts, which does not
  show the reader opened the source. Read a reviewer's refutation of a claim you keyed true as a
  finding about the claim before you treat it as a failed control: once the key was wrong and the
  reviewer right. Write the false claim first and run the command that proves it false before the
  brief goes out: one brief said that one of its six claims was false, and all six were true, so
  its reader had no control.
- **A reader's sources stand still.** Name them by commit where git holds them. Where it does not, or
  somebody may still edit them, copy them into the run folder with a checksum of each
  (`sha256sum <files> > sources.sha256`), name the copy in the brief, and compare it with the sources
  before you act on a finding (`sha256sum -c <run folder>/sources.sha256`). In ten waves 5 of 46
  readers had read a file that another agent changed before they ended.
- **A reviewer saves its findings to a named notes file in the run folder before it hands back**, or
  the coordinator saves the hand-back there when it arrives: two review hand-backs once had no copy
  outside the transcript.
- **A settled reading in a brief is checked against the spec rule it touches before it goes in.**
  Grep the spec's rules for each thing the reading counts, prints or reads; a reading that differs
  from the rule's words is a design change at that moment, never a routine choice. Give readers the
  spec's rule as their oracle and the settled readings as a list to check, and leave one reader with
  the spec alone.
- **A reviewer judges your decisions, not only the worker's code.** Give it each decided item of the
  brief with the reason, the alternative you rejected and the acceptance criterion it touches, and
  let it run between the gate and the close. All three blockers that reviews found in one
  project sat in decisions of that kind, although the brief had been followed, every test passed and
  the orchestrator had read each changed file.
- **A scout's return has a required `premise_problems` field** (item 3 of Report back), and you read
  it before you write the spec: two waves of five and four read-only scouts returned 36 and 32. Give
  scouts a product request sentence by sentence, as claims, before any acceptance scenario is
  written (one request held three false premises). Each broken premise is written into the problem
  statement, noting where it came from and whether code or data showed it; ask the requester only
  where code cannot settle it.
- **Resolve each pack's cache folder when writing the brief.** Each pack in the plugin cache has its
  own version folder, so a path typed with another pack's version does not exist, and an old version
  can lie beside the one that runs: take the folder from the host's record of what is installed
  (`installPath` in `~/.claude/plugins/installed_plugins.json`) and paste the resolved path.
- **Ask for `diff -ruN`**, or name the new files to read beside the diff: `diff -ru` shows a new
  file only as an "Only in" line.
- **Phrase the scope check of a wave that writes one tree as "each changed path belongs to just one
  row you declared"**, a row meaning one writer's folders and file patterns. No worker can show that
  the status lists only its own files while siblings write (five of five workers reported it). Keep the rows in a
  file a script reads, hash the dirty set at launch
  ([12g](../../parallel-session-safety/references/shared-index-protocol.md)), and give every worker
  the one command of your own script that lists each changed path in no row or in two, tried first
  on a planted file in no row, on one inside a row (not listed) and on the clean tree; run it
  yourself after the wave. Your own edits during the wave need a row, and a later fix pass has rows
  and a baseline of its own.
- **Word a check on test-case ids as "every id appears in the batch's files", and let a case that
  the task splits list its parts.** "Each id in exactly one test" contradicted a task that asked for
  three tests of one case, and a search of the whole test tree matched 10 files, 8 of them other
  specs', because every spec numbers its own ids.
- **Write a done line on counts as passed plus skipped equals collected**, with the skip reasons
  from `-rfEs` (a bare `-rs` drops the FAILED lines from the summary): a line of "at least the base
  count plus the new tests" cannot hold where tests skip by design.
- **A brief that forbids changing existing assertions also asks for every place where the design was
  narrowed to keep an old test green,** and you rule on each before the review. Two builders did this,
  and one narrowing hid a caller the design had missed.
- **For a large mechanical rewrite, ask for a script of counted replacements run from the pristine
  copy** that writes nothing when a count differs, and compare the applied folder with the builder's
  copy byte for byte before reading the diff. For edits to shared documents, ask for new versions
  under `edited/`, originals under `pristine/` and their hashes before a live file changes:
  after a limit stop one coordinator saw that the live files still matched `pristine/`, reviewed the
  difference and copied `edited/` over, rerunning nothing (observed once). Check a resumed worker's
  files against such copies, not against its checkpoint.
