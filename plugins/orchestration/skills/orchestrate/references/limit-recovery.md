# Limit recovery and wave sizing

Read this before you start or resume a wave of sub-agents, and when a usage limit stops one.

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
- **With no usage reading, grow the wave as agents return instead of starting it whole.** Run one
  pilot of real size, then a few agents, and add one as each returns: a wave started at once spends
  the window before any of it can return, and put optional lanes on a model the critical path does
  not use. Usage limits stopped 311 of 978 sub-agents over 2026-11-09 to 2026-12-03 (the
  2026-12-03 retrospective), and that run's own 39-agent wave, started at once, lost 23 of them.
- **Pass an explicit `model` on every sub-agent call.** A sub-agent inherits its parent's model when
  the call names none, so a wave started from a session on a large model runs every mechanical row
  on that model and drains its bucket.

## Plan the next wave from your own measured context

- **Read your own context at your first call and after every wave, and write each reading into
  your checkpoint.** Run `uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/context_meter.py" TRANSCRIPT --window TOKENS`,
  where TRANSCRIPT is `<session id>.jsonl` in this project's folder under `~/.claude/projects/` and
  the session id is the name of the folder that holds your scratchpad. The meter reads a main
  session's Claude Code transcript only: a sub-agent's own file prints NOT MEASURED, and a host
  that writes no such transcript records no reading.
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
- **Trust the probe, not a printed reset time.** A limit printed a reset time that the bucket had
  already passed, and the one-word probe answered within minutes (observed once).

## When a limit stops the wave

- **Read each failure's own message, not only the first.** A second and longer limit can follow the
  first within minutes, so a resume timed from the first can stop again: probe as the section above
  says before you resume (observed in two hand-off notes of a consumer project and in one of the
  kit's own runs, 2026-11-16 to 2026-11-30).
- **Write the checkpoint's next wake condition before you wait.** A session stopped during the wait
  leaves its successor the one fact it needs, what it was waiting for
  ([worker preamble](../../agent-delegate/assets/worker-preamble.md), section 3).
- **On a printed reset time, a session arms a background waiter that exits at that time, and probes
  again when it wakes.** Its completion notice is what restarts the work: a session that ends its
  turn with nothing armed waits until someone types. A sub-agent is not restarted by a notice, so it
  stays in its turn instead ([runtime hazards](../../agent-delegate/references/runtime-hazards.md)).
- **A scheduled continuation is set from the printed reset time plus a margin, never from an
  estimate, and one job stands per stop.** Two scheduled runs started inside the limit window and
  did nothing, and two sessions created, deleted and recreated their resume jobs as the reset time
  moved (2026-12-03 retrospective).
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

## Waiting on background work

- **Wait on a completion notice, not on hand polls or a long `sleep`.** Start the job with
  `run_in_background` and let its notice wake you: about 140 hand polls ran in three sessions and a
  sub-agent that had a notice coming, three of the four with a Monitor armed as well (observed,
  2026-11-08). The harness refuses a long sleep alone (`Blocked: standalone sleep N.`) or before a
  command (`Blocked: sleep N followed by: CMD`): a 30-second sleep before a command was refused
  and a 5-second one ran (observed, 2026-11-09).
- **A Monitor watch expires, so snapshot the state you wait on at each re-arm.** One session armed
  a Monitor 14 times, 7 of them after an expiry, and missed a verdict that arrived in a gap
  (observed once).
- **Wait on the finish line, not a proxy.** A sub-agent's output file stayed empty until it was
  done, so a wait on its size only timed out, and a background command with an inner `&` sent
  its notice early (each observed once).
- **Read `date` as its own call at a wake-up, not as a prefix.** A `date;` prefix made 29% of one
  window's main-thread shell calls compounds no prefix allow rule matches (observed, 2026-11-08).
