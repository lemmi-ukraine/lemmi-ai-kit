# Limit recovery and wave sizing

Read this before you start or resume a wave of sub-agents or a heavy local lane (a test suite, a
type check), and when a usage limit stops one.

It adds to the usage preflight of [`SKILL.md` § 1b](../SKILL.md) and to "Resuming a worker" in the
[`agent-delegate` skill](../../agent-delegate/SKILL.md), and repeats neither. Each number below is a
starting value, uncalibrated, unless its sentence says it was observed: replace it with your own
measurement. None is a cap the kit sets; a project that states its own cap (§ 1b) uses that one.

## Size the wave in tokens

- **Size a wave in tokens, not agents, and state its cost shape before any wave.** The cost shape
  is the start cost times the number of agents, plus the work each one does, set against what is
  left of the window. A fresh sub-agent costs about 54K tokens of fixed context before it does
  anything (observed, 2026-11-04), and three fresh read-only sub-agents cost 363K to 479K tokens
  each over 30 to 37 minutes (observed, 2026-11-04). A spawned session's start cost is measured in
  [dispatch-economics § 4](../../initiative-planner/references/dispatch-economics.md).
- **Until you have measured your own, spend no more than about 4 M sub-agent tokens per 5-hour
  window per account (starting value, uncalibrated).** Every session on the account draws on the
  same window.
- **Reserve the verification budget first, then run builders no wider than the cap you derived
  ([`initiative-planner` step 4](../../initiative-planner/SKILL.md)) and verifiers in sub-waves.**
  Builders that start first spend the window the verifiers needed, and work that nobody verified
  cannot ship.
- **Before a wave, read the share of the usage window and its reset time from the newest headless
  run's record (the `rate_limit_event` line of a `--output-format stream-json --verbose` run, where
  `utilization` and `resetsAt` are optional), or ask the operator for what `/usage` prints, and write
  both into the checkpoint. With no usage reading, grow the wave as agents return instead of starting
  it whole.** Run one pilot of real size, then a few agents, and add one as each returns: a wave
  started at once spends the window before any of it can return, and put optional lanes on a model
  the critical path does not use. Usage limits stopped 311 of 978 sub-agents over 2026-11-09 to
  2026-12-03 (the 2026-12-03 retrospective), and that run's own 39-agent wave, started at once, lost
  23 of them. Read it before a run that must not be repeated too, and hold that run until the reset
  when the window is nearly spent.
- **Shape a research wave so that one limit stop does not discard all of it: cap each agent's
  scope, make each result usable alone, and run the synthesizer last, as a later run.** Keep the
  results in the journal, so that a resume replays them from cache
  ([runtime hazards](../../agent-delegate/references/runtime-hazards.md), "A resume replays only the
  unbroken prefix of cached calls"), and write each result to its own file as it returns, so that a
  second stop loses nothing either. Five web researchers and a synthesizer that waited for all of
  them spent 1.27M tokens and returned nothing when every agent hit the 5-hour limit together. In a
  wave of three researchers and a synthesizer, the researchers had returned when the synthesizer
  hit the limit, and a resume by `resumeFromRunId` ran the synthesizer alone, for 0.25M tokens
  against 1.22M for the first run (each observed once).
- **For a wave that may cross a usage limit and whose agents each carry long work, start plain
  sub-agents with checkpoint files, not a Workflow.** Five Workflow agents stopped together, none
  could be continued by message, and the stage was launched again.
- **For a judgment pass over many items, give a few agents compact cards and let them open a full
  file only where a card leaves the verdict open.** Each agent first loads the injected project
  rules, its brief and the full result files, so size the wave by that start cost. Three runs of
  14 or 15 Opus agents over 112 items stopped on the 5-hour limit at 1.37M to 1.99M tokens, most
  agents before saving a result; the same challenge pass over 99 items then finished with 3
  agents, each reading one compact card file of about 70,000 characters, for 0.67M tokens and no
  stop. Analysts allowed to write their own probes spent about 34K to 60K tokens an entry and two
  returned nothing, while a budgeted brief with a precomputed branch index finished 72 entries and
  64 hypothesis rows for 2,866,860 tokens with no stop (all observed in the kit's own runs). When
  one model's bucket stops, do not assume a second model's is free: once, a Sonnet run and an Opus
  run stopped together with the same printed reset time.
- **Pass an explicit `model` on every sub-agent call.** A sub-agent inherits its parent's model when
  the call names none, so a wave started from a session on a large model runs every mechanical row
  on that model and drains its bucket.

## Admit local lanes by memory as well as by tokens

- **Read the machine's free memory before you start a heavy local lane, and admit lanes by it.**
  A heavy lane holds much memory for minutes: the full test suite, a whole-project type check, a
  container stack, a large git operation. A lane and the stack it needs are one lane; a stack that
  is already up counts in the reading, not as a lane to wait for. Light read-only lanes start
  together. Above the project's memory stop line a heavy lane may start, and below its memory idle
  line only alone on the machine, once the one before it has ended, lanes of your sub-agents and of
  other sessions counted. At or below the stop line start no heavy lane, and stop one that you or a
  sub-agent of yours started, with its child processes (and tell that sub-agent, or it may start the
  run again): a running test suite first, else the newest
  heavy lane other than a git operation that writes a working tree (a checkout, a merge, a rebase),
  which you let finish, because a checkout stopped halfway leaves changed files that nobody edited
  and refuses to run again; start the stopped lane again once memory is back above the idle line. Two
  lanes that run gates (a full suite, a type check) never run together, whatever memory reads: one
  gate run at a time, between waves of workers and not inside one, as
  [suite verdicts](../../parallel-session-safety/references/suite-verdicts.md) says, so each brief
  of a wave names the targeted tests its worker runs and leaves the full suite and the type check
  out; light read-only lanes may run beside a gate run. A worker that may start a heavy lane gets its
  part of this rule from the brief's `Heavy runs` line and section 2 of the
  [worker preamble](../../agent-delegate/assets/worker-preamble.md). Until the project has written its
  lines, or
  where its host has no command, run one heavy lane at a time, counted the same way. A token budget
  does not show this: a
  full local gate run failed out of memory and ended the session's previous process, two tests
  failed when git ran out of memory beside a measurement job and passed alone, and two runs held
  their gates to targeted tests or one full run per chain at about 3 to 4 GB free (observed, in the
  kit's own work notes, 2026-11 to 2026-12).
- **The project writes three things in its `AGENTS.md`: a command that prints free memory (not
  used memory), its memory idle line and its memory stop line, both in the unit the command prints
  and the idle line above the stop line; the kit sets none, because reading memory differs per
  host.** On macOS `memory_pressure -Q` prints the free share of the whole
  machine in percent. `-Q` is not in its man page and, as observed, only reads; its `-l` and
  `-p` flags apply real memory pressure, so run no other form. Do not read
  `vm_stat`'s "Pages free" as the free share: it leaves out memory the system can reclaim, and
  read about 0.2% free where `memory_pressure` read 42% (observed once, 2026-12-22).

## Plan the next wave from your own measured context

- **Read your own context at your first call and after every wave, and write each reading into
  your checkpoint.** Run `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/context_meter.py" TRANSCRIPT --window TOKENS`,
  where TRANSCRIPT is `<session id>.jsonl` in this project's folder under `~/.claude/projects/` and
  the session id is the value of `CLAUDE_CODE_SESSION_ID`; where that is empty, take it from this
  session's transcript file name, a task-output path or a workflow journal's `sessionId`, never from
  the scratchpad path. The meter reads a main session's Claude Code transcript only: a sub-agent's
  own file prints NOT MEASURED, and a host that writes no such transcript records no reading.
- **Plan the next wave from the last wave's measured cost per returned item, not from an
  estimate:** the growth between two readings divided by the items the wave returned. In a
  consumer project a plan of 10K tokens a batch met 41K to 67K, and the session closed after 3 of
  its 11 batches (observed, 2026-11-30). Log each forecast beside its outcome, as the Forecast log
  of the [roadmap template](../../initiative-planner/references/roadmap-template.md) does.
- **Parallel workers cut wall-clock time, not your cost per item.** Two editing agents at once
  halved the wall-clock time and not the coordinator's context (observed once, 2026-11-30).

## Probe before you start or resume

- **Probe each model bucket with a one-word agent before you start or resume a wave.** Limits are
  per model, so one model can be stopped while another answers, and a probe costs one agent's start
  cost.
- **Trust the probe over a printed reset time, but read its answer as "this model accepts a small
  call now", not as room for a wave.** A limit printed a reset time that the bucket had already
  passed, and the one-word probe answered within minutes (observed once). In another run, one-word
  probes answered on every model tried about a minute after each of two stops, and the wave resumed unchanged
  ran about 30 minutes and stopped again (observed once, 2026-11-29; why a probe passes right after
  a stop was not established). Right after a stop, resume only work that checkpoints, narrow the
  wave or move it to a model that was not stopped, and plan for a second stop.
- **Size a wave against what each bucket has spent since its last reset, not against a probe.** On
  three days probes answered on every model and a wave then lost its last agents to a limit: start
  the agents whose results gate the next step first, put review lenses on the bucket with the most
  room, and plan for the coordinator to finish a refused cluster by hand.
- **An access error is not a usage limit.** A refusal such as "... has disabled Claude subscription
  access for Claude Code" was answered as a limit in two sessions: stop the wave and tell the owner.
- **Write down where a context window figure comes from.** The context meter's `--window` was given
  an assumed 1M tokens, and the owner reported the session nearly out of room at what it read as two
  thirds: read a percentage over an assumed window as a floor on use, and keep one wave's room spare
  by moving your own gates, diffs and reads to sub-agents first (`SKILL.md` § 1b).

## When a limit stops the wave

- **Read each failure's own message, not only the first.** A second and longer limit can follow the
  first within minutes, so a resume timed from the first can stop again: probe as the section above
  says before you resume (observed in two hand-off notes of a consumer project and in one of the
  kit's own runs, 2026-11-16 to 2026-11-30).
- **Write the checkpoint's next wake condition before you wait.** A session stopped during the wait
  leaves its successor the one fact it needs, what it was waiting for
  ([worker preamble](../../agent-delegate/assets/worker-preamble.md), section 3).
- **On a printed reset time, first look whether the host waits for you.** An open terminal session of Claude
  Code 2.1.234 or later, signed in with a claude.ai subscription, prints `Continuing automatically at <time>`
  and goes on by itself, three times at most until somebody types a prompt, and it still stops at a permission
  question ([its page](https://code.claude.com/docs/en/interactive-mode.md#wait-for-a-usage-limit-to-reset));
  keep the machine awake, because after a sleep of more than about 30 minutes across the reset it waits for
  Enter. It starts no such wait for a reset more than 24 hours away, in a `-p` run, in a background, Remote
  Control or teammate session, or with an API key: there arm one scheduled job, or one background waiter that
  exits a margin after that time, and probe again when it wakes. Write into its text what stays forbidden
  (push, merge, spending), because nobody is there to ask. That notice is then what restarts the work: with
  nothing armed, such a session waits until someone types. A fourth limit that nobody will be there for
  has no printed reset time yet: arm for it the wake-up on an estimate that the next bullet allows, which past
  the reset you expect looks at the state first. A sub-agent is not restarted by a notice, so it stays in its
  turn instead ([runtime hazards](../../agent-delegate/references/runtime-hazards.md)).
- **A scheduled continuation is set from the printed reset time plus a margin, never from an
  estimate, and one job stands per stop.** Two scheduled runs started inside the limit window and
  did nothing, and two sessions created, deleted and recreated their resume jobs as the reset time
  moved (2026-12-03 retrospective). A wake-up that only looks at the state and starts no work may
  stand on an estimate ([Waiting on background work](#waiting-on-background-work)).
  It wakes the session that set it and no other: a job that lives in the session (Claude Code's
  CronCreate) is gone when that session ends, so never count one as the continuation of work that
  may outlive the session. Near the context limit, only the checkpoint and the hand-off note carry
  the work on: keep them complete enough for a new session to go on from them alone, and tell the
  operator that somebody has to open it.
- **When the operator says they will be away, offer, unasked, one one-shot continuation per
  expected reset while they are gone,** each from a printed reset time plus a margin, and write each
  into the checkpoint with what it will do. Eight such continuations were set in four sessions and
  none fired before its reset, but each was set only because the operator asked.
- **A job set for just after a reset can restart your peers too.** Message only the sessions of this
  initiative whose last record is the usage-limit message and that have not gone on by themselves a few
  minutes after the reset, and leave every other stopped session to the operator. Keep the machine
  awake until the operator is due back: two messages once restarted two sessions five hours before
  that. A headless run that died shows by the end of its output file.
- **A waiter that watches for a line anchors its pattern to the start of a line, and you run the
  pattern once on the present state and once on a planted positive before you rely on it.** On the
  present state it must say no and on the planted positive yes: a pattern that cannot match waits
  forever, and one that matches a quoted mention of the signal fires at once.
- **Read `date` at every wake-up and before every estimate, and give times to others from that
  reading.** After a stall the last plan can be hours stale: a session that waited out a limit found
  on waking that the clock had moved about 2.5 hours (observed, 2026-11-04), and with it its own
  estimates and the times it had given its peers.
- **Stopping a task can leave its child processes running, so list the ones you started and stop
  them before you go on.** An orphaned run keeps loading the machine, and a gate run beside it can
  fail for that reason alone. Never stop a process a peer started.
- **Switching the account that Claude Code is signed in with stops every open session for good** (seen at
  two switches in December 2026: "this session can't continue on your current sign-in"). No message
  reaches one, and only a copy (`/fork`) goes on, which sends the whole earlier conversation to the new
  account's organization. Before a switch let agents finish and write checkpoints; after it, start a new
  session where a hand-off exists, fork only the other sessions with work of their own, and rerun the
  agents that died.
- **Before you tell the operator to reopen a stopped session, read the Continue section of its
  newest hand-off,** and set the size of its context against the work left. When the note names a
  new session, give that paste line and the unfinished steps, and nothing else. Several replies in a
  row once told the operator to reopen a session of about 393,000 tokens, for one lost check,
  although its note had named a new session.
- **In a Workflow script, an agent's null result is a refusal until shown otherwise.** Guard every
  later stage that reads it (two refused verifiers once crashed a run's overlap and completeness
  stages and cost its whole tail), send each null item again on a second model whose bucket a
  one-word probe shows open, and log each refusal with its model.
- **When a workflow reports an agent stopped by a limit, read that agent's checkpoint folder before
  you relaunch it or wait for the reset: its result may already be there.** Three agents, two
  readers and a fix builder, each briefed to keep a checkpoint from its first three tool calls
  ([worker preamble](../../agent-delegate/assets/worker-preamble.md), section 3), stopped at the
  5-hour limit and the workflows returned nothing for them, yet their checkpoint folders held the
  readers' confirmed findings and the builder's finished fix, and none was relaunched (observed,
  2026-12-01). Before you finish a stopped builder's work, check that no process still writes its
  folder (a stopped mutant runner can still be planting mutants) and that its files equal its
  saved green copy byte for byte, then build the patch yourself.
- **Write each brief of a wave to a file before you launch it, so that a relaunch reuses the same
  words.** A workflow script that builds each prompt from template strings keeps no brief outside
  the run, so give the script a stub for `agent()` that records the prompts it would send. In a
  research wave that the 5-hour limit stopped more than once, the briefs rendered to files were
  relaunched as Agent-tool sub-agents, each continuing from its own checkpoint, and only the agents
  that had not finished ran again (observed once). A journal keeps no prompt, and an agent's
  transcript keeps its prompt only for as long as the transcript store retains it, so the file is
  the safer copy.
- **Replace a broken input at the path it had.** Every brief already written holds that path, and a
  relaunch reuses the brief word for word, so after a new path its reader opens the old, broken input (a
  half-empty clone) and nothing fails. Move the broken one aside (`mv <path> <path>-stopped-<UTC time>`)
  and make the new one in its place. When a path has to change, first search everything that holds the old
  one (rendered briefs, checker arguments, tables).
- **A workflow agent's id does not resume it.** `SendMessage` to a stopped workflow agent answered
  "No transcript found", and two readers' long structured returns were cut off mid-stream before the
  limit, so nothing was recoverable from their transcripts: have every worker write its findings to
  a file as soon as they are drafted, keep returns compact, and relaunch from a brief that points at
  the checkpoint folder.
- **A Workflow run cut off mid-run finishes from its run id.** Read the run's journal first, then
  edit only the first unfinished agent's prompt to point at its checkpoint and say to re-check each
  listed finding by command, and resume with the same script from the run id; finished agents come
  from cache.
- **A failed Workflow agent leaves no journal row**, so a wait on the journal hangs: arm the wait on
  the task's output file, with a ceiling.
- **A stalled agent can hold its workflow open for hours with no notice.** One retried "response cut
  off" turns for 2 h 26 min while the workflow reported running. Write down at launch when its
  checkpoint or tree should first change, compare those file times with `date` at each wake-up,
  treat a worker whose files have not moved for about three times that interval as stalled, act as
  "Only the dispatching session acts" below says, and tell any replacement to write in pieces of
  about 80 lines.
- **Write that down in a register at dispatch and let `watch_workers.py` read it.** The register is
  a TOML file with one table per worker and absolute paths:

  ```toml
  [[worker]]
  name = "fix-round-2"
  checkpoint = "/abs/path/fix-round-2/checkpoint.md"  # the file its brief tells it to keep
  tree = "/abs/path/fix-round-2/export"               # where its work lands
  interval_minutes = 10                               # the longest gap expected between two writes
  dispatched_at = 2026-12-15T22:00:00+01:00           # with the time zone
  session = "dispatching-session"                     # the one session that may act on a stall
  done_file = "/abs/path/fix-round-2/done"            # optional: once it exists, the worker is DONE
  ```

  `tree` is a building worker's worktree or export, or a read-only worker's output folder, where its
  draft report and findings land, because a checkpoint's write time alone is not liveness; do not
  register a worker whose brief bars every write. The tree and the folders of the checkpoint and the
  done file must exist at dispatch, and the brief names the done file when there is one. Each worker
  has its own name, checkpoint, tree and done file, none of these places lies inside another
  worker's tree, and no done file is a checkpoint: one worker's writes would hide the other's
  death, so the script refuses such a register.
- **Take `interval_minutes` from the brief's own checkpoint cadence, not from a feeling.** The
  [worker preamble](../../agent-delegate/assets/worker-preamble.md), section 3, asks for the first
  checkpoint within three tool calls and one at least every 15 tool calls after: write the measured
  minutes of 15 tool calls for that kind of work, or of the first three calls plus the worker's
  start-up when that is longer (a starting value, uncalibrated: replace it with your own
  measurement).
- **Wait on the watcher with one Monitor.** From it, re-run
  `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/watch_workers.py" --register WORKERS_TOML`
  at an interval well under the shortest `interval_minutes`, on a ceiling you state, and stop
  waiting when it exits non-zero or prints a line that starts with `all done` (every worker is
  DONE). Try that pattern as the waiter bullet above says, and keep each report as the snapshot of
  that re-arm. The script only reads and prints: one line per worker, then a summary. Exit 1 means a
  worker is STALLED; 2 means it could not measure (an UNKNOWN worker or an invalid register) and
  wins over 1, so read every line.
- **Do what each worker's state asks.** ALIVE: nothing. DONE: take its result. LATE, quiet for more
  than one interval: look at its files and do not stop it, because file times can mislead (a long
  read writes nothing); LATE exits 0, so no Monitor wakes you for it: read the last report. UNKNOWN
  says nothing about the worker: correct what the line names (a missing folder, an earlier round's
  done file, a file dated in the future) and run it again. STALLED, quiet for three intervals
  (`--stall-factor`, a starting value, uncalibrated): follow "Only the dispatching session
  acts" below.
- **Keep the register true, or a worker that left reads STALLED.** When a worker returns, create its
  done file (with the key in its table) or remove its table before the next run. When you resume or
  relaunch one, replace its table: the new dispatch time, and a copy's own paths. Remove a table
  before you remove its tree: a missing tree reads UNKNOWN, and a register with no table left is
  invalid. Also remove the table of a worker that must wait (for a limit's reset, the owner, or a
  Workflow run that goes on), because its STALLED line would end every wait at once and hide the next
  stall, and put it back, with a new dispatch time, when it runs again.
- **Only the dispatching session acts, and only on a STALLED worker.** When all running workers read
  STALLED at once, or the machine was [asleep](#sleep-reboots-and-power-loss), wait one interval and
  run it again first. Then stop the original: a sub-agent by its task id, a headless peer by its
  process id, a peer the owner drives through the owner. Stopping a Workflow agent ends every agent
  of its run: follow "Never stop a running workflow to change its pace" in
  [runtime hazards](../../agent-delegate/references/runtime-hazards.md), and launch no copy while
  the run goes on. Read the worker's files first, as "After a stop you made" in the
  [`agent-delegate` skill](../../agent-delegate/SKILL.md) says, and only then append a dated
  `reclaimed by <session> at <UTC time>` line to the checkpoint, which makes it the newest file. A
  native sub-agent is resumed in place with `SendMessage`, from its files read by command; a fresh
  copy is launched only when that resume is refused, when the worker is a Workflow agent, or when it
  ended near its window, and the copy gets its own checkpoint and output paths.
- **A long one-agent job that reads everything before it writes loses all of it to a usage stop:**
  split it into agents that own disjoint files, so each writes early and each keeps a checkpoint.
- **On a resume, a checkpoint's "done" and "left" are claims.** A predecessor recorded a green check
  run a minute before an edit to the file it checked: print each check output's mtime beside its
  subject's and re-run any check that is older.
- **Background jobs die with the session that started them.** After a restart, start each watcher again
  and queue again every gate run whose log lacks its closing line (five restarts in three days each
  lost a watcher or a queued run).
- **Before relaunching a worker that edits a copy, compare the copy with the tree it was made from**
  (`cmp` or `shasum`) and restore it: a prober stopped between a mutant and its restore leaves the
  mutant, and a relaunch takes it for the baseline.

## Sleep, reboots and power loss

- **The Mac pauses an unattended session.** Left overnight, one session's builders wrote nothing for
  about six hours and its 3-second checks took over 10 minutes of wall time. Keep the machine awake
  for the run (`caffeinate -dimsu` in a terminal, `caffeinate -i -s -t <seconds>` as a background
  command before a long run, or the power settings: on AC power one Mac slept after 1 minute, agents
  at work or not), have each worker write its checkpoint at least hourly, and when wall time far
  exceeds timed work look in `pmset -g log` for `Entering Sleep state` between the run's start and
  its end before blaming contention (the whole phrase: the word `Sleep` alone stands in lines of an
  awake machine too; on another system read its own power log). `caffeinate` dies with the session
  that started it. Before you call a worker slow or raise a forecast, compare the silent gaps of two
  workers by the time stamps in their transcripts: equal gaps are the machine, not the work. Two
  workers had 4 gaps of 15 to 18 minutes at the same moments, 67 of the first 89 minutes were sleep,
  and the operator had already been told that the forecast was too low. Gaps that short may never
  read STALLED in the register.
- **Keep a wave's exports, mutant data and checkpoints outside the scratchpad and OS temp**, which a
  reboot or a power cut empties: write each output a later stage needs to a durable work folder named
  in the brief from the first draft, outside every git repository, and treat the scratchpad as a
  cache. Write each mutant or planted input as a file there, not only as words in a review.
- **When a scratchpad is lost, rebuild each file from the agents' transcripts:** the last whole Read
  the tool returned, then every later Write and Edit in agent and record order; replay each tool-call
  id once (a transcript logs one call more than once); the Read tool numbers the empty line after a
  final newline, so the numbered lines joined by newlines are the file; a shell block that names
  another file in a string ran only for the file it opened. Check each rebuilt file against a record
  made before the loss (sizes listed earlier, the original command output) before using it.
- **Before a machine move or any clean-up of OS temp, read the newest entry of every open checkpoint
  for a worker dispatched and not yet integrated**, and copy its run folder into the spec's research
  folder or record the task as lost; a hand-off's "Safe to close: yes" is void once a later session
  dispatches a worker.

## A background session (`claude --bg`)

- **A background session refuses every write inside a shared checkout, untracked records included,
  until it enters a worktree.** Before handing work to one, have the owner choose: set
  `worktree.bgIsolation` to `none` for the repository, or name a records folder outside the
  checkout and a placement step the owner runs. The session never routes around that with shell
  writes.
- **`claude --bg` accepts an unknown flag**, prints a backgrounded line and exits 0, and the session
  then shows as failed. Check its flag names against `claude --help`, launch, confirm with
  `claude agents --json --all` that its state is `working`, and remove a failed one with `claude rm`.
  `scripts/launch_session.py` and section 2a cover `-p` launches only.

## Waiting on background work

- **Wait on a completion notice, not on hand polls or a long `sleep`.** Start the job with
  `run_in_background` and let its notice wake you: about 140 hand polls ran in three sessions and a
  sub-agent that had a notice coming, three of the four with a Monitor armed as well (observed,
  2026-11-08). The harness refuses a long sleep alone (`Blocked: standalone sleep N.`) or before a
  command (`Blocked: sleep N followed by: CMD`): a 30-second sleep before a command was refused
  and a 5-second one ran (observed, 2026-11-09).
  The notice can come too late: sub-agents ended at a usage limit while the coordinator's turn was
  over, and their notices arrived only when the operator typed, 7.5 hours later (observed,
  2026-12-08; test it again on a newer host version). So stay in the turn when the next step needs
  the agents. Otherwise, before you end a turn with agents running, arm a wake-up for the printed
  reset time plus a margin or, with none printed, past the next reset you expect: that one reads the
  state first and starts no work before it has found a printed reset time that is past (the exception
  to "never from an estimate" in "A scheduled continuation" above). When either finds agents that a
  limit stopped, go on from the reset time their messages print, as "When a limit stops the wave" says,
  so write into the text of each, when you arm it, that it may do this and what stays forbidden (push,
  merge, spending). Arm the next only while an agent still runs or waits for a reset, delete it when
  none does, and arm none on an account with no usage window. It wakes this session only. Say in the
  status line when it fires and that nothing else restarts the session without a message.
- **A Monitor watch expires, so snapshot the state you wait on at each re-arm.** One session armed
  a Monitor 14 times, 7 of them after an expiry, and missed a verdict that arrived in a gap
  (observed once).
- **Wait on the finish line, not a proxy.** A sub-agent's output file stayed empty until it was
  done, so a wait on its size only timed out, and a background command with an inner `&` sent
  its notice early (each observed once).
- **A loop that waits for another process brackets one letter of its pattern**
  (`pgrep -f '[b]in/pytest|-m [p]ytest'`), or it matches a shell that only waits; it stops on a
  failure as well as on success, and says when it gives up. Before you take a match for a running
  suite, read the command lines it matched (`pgrep -fl` on macOS, `pgrep -fa` on Linux): a peer's
  loop without the bracket still matches. For your own run keep its process id instead
  (`kill -0 "$pid"`), because the pattern finds a neighbour's too. A loop that waits for a pull
  request's checks wants every result of that name to be SUCCESS, because one whose base changed
  reports each check twice.
- **Read `date` as its own call at a wake-up, not as a prefix.** A `date;` prefix made 29% of one
  window's main-thread shell calls compounds no prefix allow rule matches (observed, 2026-11-08).
- **End a turn that waits on background work with what runs and when its result is due.**
  Give the time as an estimate from a `date` reading and measured durations, never a guess. A
  milestone line posted earlier does not cover the wait that follows it: in one build session, 5 of
  11 operator turns asked about its state, 3 of them during waits on background workflows or gate
  runs, after milestone lines had been posted, asking whether anything was running, how much was
  done and what was left, and how long it would wait (observed, 2026-12-01).
