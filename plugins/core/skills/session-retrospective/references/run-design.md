# A run wider than the default fan-out

Phase 3 reads at most 8 sessions and Phase 3b at most 6 sub-agents, one transcript per analyst, and
Phase 5 checks quotes by grep. A run that goes wider (more readers, units of several items,
clusterers, a verification fan-out) is a wave, and a wave is where a retrospective spends its usage
window. The costs below were measured in a consumer project's retrospective of 2026-11-27, whose
verification wave of 198 agent checks for 104 candidates was cut by the usage limit with 0 verdicts
after about 10.2M tokens.

- **Script the mechanical checks before any agent sees a candidate.** Matching each quote verbatim
  against the emitted digests, and counting the sessions behind each candidate, cost nothing by
  script: one script checked 1,185 quotes, where the first agent wave had returned no verdict.
- **Give agents only the judgment lenses, several candidates each.** Every agent pays its start cost
  once, so batching cuts a wave's cost without cutting its coverage: checkers holding at most 4
  candidates each settled the remaining 91 for about 6.8M tokens.
- **Size each wave from a pilot's measured cost against what is left of the usage window.**
  Run one pilot agent on a unit of the real size first, and check the remaining usage window
  (whatever the client exposes: a statusline rate-limit feed or the provider's console) just
  before and just after it: the change is one agent's share of the window. Start no more agents
  at once than the remaining share divided by that per-agent share, keeping a margin for the main
  session and for every other live session on the account, and check again before each later
  wave. About 70 checkers started at once emptied a five-hour window about 8 minutes in, before
  any of them could finish.
- **With no usage reading, the pilot is the measurement and the wave grows only as agents return.**
  Start a few agents after the pilot and add one as each returns, never the whole wave at once,
  and keep the total under the starting value in `orchestrate`'s `references/limit-recovery.md`,
  which is a starting value and not a safe cap (a 6-agent wave of about 1.27 M tokens also died
  that window; one window is shared with every live session on the account). With the first wave, by day
  too, set a one-shot wake-up for five hours and a few minutes after this session's first call since the
  last reset, write it into the checkpoint and delete it at the close: a stopped session can set nothing
  any more, and the run then waits until someone types. Each one covers one stop, and a printed reset
  goes first (the same file, "Set a wake-up with the first wave"). In a project whose rules say the
  usage window is not a gate, the width comes from the project's own wave rule. Either way the
  report states which rule sized each wave, with the usage reading and its age, or that there was
  none. On 2026-12-03 a 39-agent wave planned at about 4.7 M tokens, launched at once with no
  reading while three other sessions worked, lost 23 agents to the limit after 3.5 M tokens and 18
  minutes, all five of its analysis lenses among them.
- **Measure a cheaper model's cost rather than assume it:** pilot it the same way. A re-run on a
  cheaper model, before batching, spent about 14.3M tokens for 26 verdicts.
- **Checkpoint one line per item** (a session read, a pattern drafted, a candidate checked), and make
  a relaunched unit skip the items already in its checkpoint file. Clusterers that checkpointed only
  settled patterns left 8 empty files at a limit cut, each after about 11 minutes of reading.
- **Never stop running agents to change pace:** start more runs that claim items from the same
  queue. Stopping a read run to raise its pool from 6 to 12 restarted the 6 agents in flight, about
  an hour of agent time.
- **Finish a cut wave from the checkpoint files:** build new units that hold only the missing items
  instead of resuming the cut Workflow runs (41 such units all returned; a native sub-agent the
  host can message is resumed in place instead), and state
  `dispatched N == returned M + dropped K` before every wave, not only before the report (Phase 5,
  item 3).

## Reading transcripts and counting commands

- **Token fields mislead a sum.** One API response is written as one transcript record per content
  block, each carrying the full `usage`, so count tokens once per `message.id`, at its first record:
  a per-record sum overstated output 2 to 2.9 times. An Agent result's or a Workflow run's
  `totalTokens` is its final context size, not what it consumed; take consumption from each helper's
  own transcript, never from a `cost-state` record either, whose totals run per process: in 44
  sessions they were below the transcripts in 5 and above them in 39. A resumed session copies its
  history into its own file (`memory_routing_join.py` counts such a record once), so per-session
  counts summed over sessions count a copied response twice: de-duplicate `message.id` across every
  file in the window, or before summing run a count-only pass of the ids found in two sessions'
  files over a window that holds a resumed or forked session. Since its 2026-12-16 build the
  extractor's `kitUsage`, and so each usage-ledger record it writes, skips every record a fork copied
  (it carries `forkedFrom`): take nothing off those figures for such a record, or it is taken off
  twice. A sub-agent transcript copied with the fork carries no such key, but its records name the
  session that made them in `sessionId`, and since schema 13 those are skipped too. A record an older build
  wrote still holds the copies. Since schema 12 the counts and digests leave a fork's copied record out too, since
  schema 13 its sub-agents' as well, when the run was given the source's transcript or another fork kept
  its copy, and keep it otherwise.
- **Count sessions by the time of the first human message, not by transcript file:** group the files by
  that timestamp and count the groups, because a resumed session repeats its history in a new file. A
  fork copies that message too, so say whether it counts with its source or on its own. A file with no
  human message is a spawned worker.
- **Count tool calls from `tool_use` blocks in assistant message records, deduplicated by id,** never
  by searching every record's text: `api-request-blob` records repeat earlier tool calls. Do not
  attribute work to a skill by `attributionSkill`; derive the skill's span from its load to the next
  prompt or load. Re-check both when the Claude Code version changes.
- **A rule or count over shell commands runs through a quote-aware scanner** that treats heredoc and
  here-string bodies as data, checked against the shells themselves as oracles: a split at `;`, `&`,
  `|` and `(` without quotes counted quoted text as commands.
- **Read the digest's repetition list against the transcript before calling it friction:** ranged
  reads of a long file and mandated clock readings are compliance, not re-reads.
- **A digest shows that the user was told something, never that they were not.** It prints a
  `thinking` block, which can hold a short note the user saw, as its length alone, and a sub-agent's
  block without even that: in one window 1,048 such notes of 90 to 482 characters stood so in 13 of 21
  session digests, beside 1,450 printed messages, and the user probably saw such notes (not proven). Before a
  finding says "never told" or "nothing said so", search the session's own record with a script that
  prints a count, or the one note redacted, since nobody reads the raw file (`SKILL.md`,
  Anti-Patterns).
- **A manual measure whose result depends on the working directory names that directory,** and a
  builder in an export hands it to the landing session: a run from an export reads the export as the
  project.
