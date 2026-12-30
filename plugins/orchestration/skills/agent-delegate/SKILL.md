---
name: agent-delegate
user-invocable: true
metadata:
  type: task
description: >
  Delegate ONE scoped task to a named worker agent — codex, cursor-agent, grok, deep-reasoner
  (Opus subagent), fast-worker (Sonnet subagent), or cross-session (a peer Claude Code session the
  user drives) — using the standard brief contract, then verify and report the result. Use when the
  user says "delegate this to codex", "ask grok", "get a second opinion", "hand this to another
  session", or names a worker; and yourself before you hand one scoped piece to a sub-agent, so its
  brief carries the worker preamble. For several workers, use /lemmi-ai-kit-orchestration:orchestrate.
---

# Agent Delegate — one brief, one worker, verified — [pack prerequisites](../../README.md)

Single-shot version of the orchestration flow: build a proper brief, dispatch it to the named
worker, verify what comes back, report. You stay accountable for the result.

## Usage

```
/lemmi-ai-kit-orchestration:agent-delegate <worker>: <task>
/lemmi-ai-kit-orchestration:agent-delegate codex: find the root cause of the flaky websocket test
/lemmi-ai-kit-orchestration:agent-delegate grok --second-opinion: is this migration plan safe? <context>
/lemmi-ai-kit-orchestration:agent-delegate fast-worker: add missing type hints in src/utils/
```

Workers: `codex` | `cursor` (cursor-agent) | `grok` | `deep-reasoner` (Agent tool, model opus)
| `fast-worker` (Agent tool, model sonnet) | `cross-session` (a peer Claude Code session). If no
worker is named, pick per the routing table in `../orchestrate/SKILL.md` and say which
you chose.

## Process

1. **Probe.** External worker: check the CLI exists (`command -v <cli>`); if missing or
   unauthenticated, say so and offer the nearest native fallback (codex/grok → deep-reasoner,
   cursor → fast-worker). Don't fail silently into doing the work yourself.
   codex, cursor and grok are other companies' AI programs. Before one that is here gets anything of the
   repository, be it code, a diff or your own account of the change, a line under Project rules in the
   project's `AGENTS.md` allows its company by name. None does, and none says no: ask the person once, also when
   they said "ask codex", and offer to write the answer down there, so that nobody has to ask again. Nobody to
   ask: send nothing, take the native fallback, and say in the report that nothing went out and why.
2. **Brief.** Write the brief per the contract — one concern, inlined context, self-checkable
   definition of done, short report format. The contract itself is
   `../orchestrate/SKILL.md` § "The brief contract" (**every** item applies here); the preamble
   every worker is pointed at is [`assets/worker-preamble.md`](assets/worker-preamble.md);
   template: `../orchestrate/references/brief-template.md`. If the task needs decisions
   the brief can't pin down, surface that to the user instead of delegating mush.
   **Boilerplate host rules are copied; the MEASUREMENTS inside them are not transferable.** One
   brief carried the correct rule (*measure line endings in bytes, never `grep -c $'\r$'`*) attached
   to a wrong measurement of the specific target file, then promoted that measurement into a
   pass/fail criterion — so obeying the DoD literally would have normalised all 144 line endings of
   a file the session was only meant to append a section to, which is the whole-file-rewrite hazard
   the rule exists to prevent. Re-measure every file-specific fact **at brief-writing time**, and
   never let a boilerplate paragraph supply a number about *this* file.
3. **Mode.** Opinion/analysis (`--second-opinion`, reviews, diagnosis) → read-only mode.
   Implementation → write-capable, clean `git status` first. Exact CLI invocations:
   `../orchestrate/references/external-agents.md`. Codex plugin installed →
   prefer `/codex:rescue` (add `--background` for long runs).
4. **Dispatch.** External CLIs via Bash (`run_in_background: true` for anything non-trivial,
   stdout to a file); native workers via the Agent tool. Do not do the worker's job in parallel
   yourself.
5. **Verify.** The worker's summary is a claim: read the actual diff/output, run the
   definition-of-done check. If the result is off, either re-dispatch with a corrected brief
   (default) or fix trivially yourself — say which you did.
6. **Report.** What was delegated, to whom, in which mode; the verified outcome with evidence;
   anything off-brief the worker flagged. Save each hand-back report verbatim and stamp last:
   [hand-back and stamps](references/hand-back-and-stamps.md).

## Cross-session mode

`cross-session` is the one worker you **cannot spawn and cannot block on**. It is a peer Claude
Code session a human drives, with its own context window and its own approval loop. Route a slice
here only for that approval loop (an approval a rule ties to that session), another host, or the
operator's request; a slice that needs only a context of its own goes to a subagent, which has its own
window too (`orchestrate` § 1b).

The Process above changes in three places:

1. **Probe → not applicable.** There is no CLI to check. Instead confirm the slice is genuinely
   separable: name the files it owns, and confirm no other in-flight session owns them
   (`parallel-session-safety` §1).
2. **Dispatch → emit, don't call.** Write a dispatch brief the user carries to the other session.
   On top of the normal brief contract it must carry:
   - **The hand-off stub, before any precondition**: the brief has the delegate create the hand-off
     path it names as a stub the hand-off lint accepts, with an operation that fails if the path
     exists (or read the write tool's created-or-replaced answer). An existing path or a reported
     replace is a stop: write nothing more and report it. A failed precondition sets the stub's
     Status to `blocked` and moves the note to `{YYYY-MM-DD}-{slug}--stopped.md` (`stopped` takes the
     place of a part; `--stopped2` when that is taken), so that the same brief can start again: look there when no
     note has come. The stub is [`assets/handoff-stub.md`](assets/handoff-stub.md). (Observed in a small sample, not calibrated.)
   - **Preconditions as command + expected-result pairs**, never prose. `git rev-parse --verify
     <ref>` → resolves. `git status --porcelain` → empty. A prose precondition you author is the
     same defect as trusting one you receive, and it has already shipped false.
   - **The return path**: `.ai/handoffs/{YYYY-MM-DD}-{slug}.md`, or `{YYYY-MM-DD}-{slug}--{part}.md`
     for a second note of the task that day, and the instruction to write the hand-off there per the
     contract in `parallel-session-safety` §9. Never ask for a paste-back.
   - **The verification commands** you will run on return, stated up front so the delegate can
     satisfy them.
   - **Isolation**, if this runs concurrently with another peer: the project's isolation rule
     (`parallel-session-safety` §11): a worktree where the project's `AGENTS.md` chooses one, and a
     declared disjoint file set in either case. Never dispatch parallel peers that share writable paths.
   - **A layer pin, when the slice is a stacked-PR layer**: the branch, its base, the
     `parallel-session-safety` §10 base-verification preconditions, and the forbidden operations —
     stack surgery and outward actions (`gh stack sync`/`rebase`/`modify`/`merge`/`submit`/`link`/
     `unstack`, any push) stay user-authorized at session boundaries. **Paste the layer's whole row from
     `.specs/{initiative}/topology.md`** (branch, base, deliverable, risk class, lane, review
     audience) — a delegate that has to infer where its work belongs picks the checked-out branch,
     which is how 28 commits of 7 commit types landed in one PR. If no topology exists yet, the
     dispatch is premature: run `stacked-pr-planner` first.

   **Have the dispatch brief, or a successor prompt, read cold, once, before you hand it over.** The
   reader is one read-only agent that never saw this conversation; give it the text, the repository
   and every document the text cites. Ask for its first moves, its guesses, claims the files disprove,
   clashes with the spec or project rules, risks and exit criteria out of reach; seed a few real and a
   few invented quotes to test it, then fix or answer each finding. One pass
   over a prompt of about 190 lines gave 30 corrections, 7 of them to false or stale statements and
   none a blocker (observed once). Your own re-read does not replace it, because you hold the facts
   that the prompt leaves out. It costs what a cold read or a fresh read of a document costs
   ([fan-out budget](../orchestrate/references/fan-out-budget.md), section 3: 160K to 480K tokens, 6 to
   37 minutes), so for a brief of a screen or less run its commands and open its paths yourself instead.
3. **Verify → run the hand-off's own commands.** When the hand-off appears, execute its
   `## Verification` block and check that `## Durable anchors` resolve in git. The support CLI
   does that for the one hand-off you were handed, and only `--resolve-anchors` makes it look at
   the anchors; a dead one, or one held only by a backup ref or by no ref, prints as a note line,
   not an error, and the exit code stays 0, so read the output. If git cannot answer, the run says
   NOT CHECKED and exits 2 (set `KIT_CORE_PLUGIN_ROOT` and `KIT_PROJECT_ROOT` as the pack README says):
   `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint handoffs <file> --resolve-anchors --project "${KIT_PROJECT_ROOT}"`
   Before you apply or merge its work, run the same command with `--check-digests` in place of `--resolve-anchors`:
   exit 1 names a document the delegate built on that changed after it recorded the digest, or a finding of the note's
   own lint; exit 2 one missing or unreadable, or a note that records none and has no finding. Read what changed before you apply.
   A delegate session is a model; delegated completion claims have been fabricated before. Never
   merge on a claim.

Because hand-offs are untracked, treat the file as a pointer: everything durable must already be in
git. If it is missing, the work is missing — not just the note.

A hand-off also lists every scratch path and worktree its writer leaves on disk, with the reason and
who removes it; the session that reads it removes what is listed for that session
([scratch-cleanup](../orchestrate/references/scratch-cleanup.md) section 7).

## Second-opinion mode

With `--second-opinion` (or when the user asks to "compare" or "get another take"): run the
worker read-only on the question, do NOT share your own or any other worker's answer with it,
then present both takes and your synthesis — agreements, conflicts, and your recommendation.

## Resuming a worker

A scripted run (a workflow) has hazards of its own that a stopped worker does not: read
[runtime hazards](references/runtime-hazards.md) before you message, resume or trust one.

- **Writing the resume message.** Write it from the worker's files, not from your memory, a task
  board or the predecessor's status line: each is a claim. Before you write it, read by command the
  last lines and the modification time of every output the brief declares (the checkpoint, the
  report, the write set) and list the files newer than the notes' last write
  (`find <folder> -type f -newer <notes file>`; a copy made with `cp -p` or PowerShell's `Copy-Item`
  keeps its source's time and is missed there, so compare the declared outputs by content too). Name
  where the notes stop by a command the worker can run (`tail -n 5 <notes file>`), never by a step
  number copied from a status line, and say that where its files and this message disagree about what is
  done, its files win. After a restart of the session a resumed worker can be refused a Write of its own
  earlier file until it has opened it with the Read tool, so allow that Read in the message and in any
  check of its calls: a writer told that only the Write was left came to five calls where its brief gave
  three (observed once).
- **After a usage limit.** A sub-agent that a usage limit stopped can be resumed with `SendMessage`
  once requests are accepted again; for one with a long history start a fresh worker on its files
  instead ("Near the context window" below). Say what you measured and what is left, and re-read
  the state by command first: its last words can predate its last write. Small sub-agents resumed more than an
  hour after the stop finished normally (observed once), and a sub-agent that had already finished
  re-sent its old report when messaged (observed once). A worker that wrote checkpoints is resumed from its latest one ([worker preamble](assets/worker-preamble.md), section 3).
- **Before you resume or finish a stopped worker's work.** Read the end of the checkpoint of a
  reader stopped near a usage limit before you resume it: one that wrote its final findings needs
  no resume (a resume would repeat a finished read), and they are taken from the file. Have every
  reader keep its findings in its checkpoint, not only in its hand-back, which a stop can lose.
  Before you finish a stopped builder's work, look for an orphan process in its folder (a stopped
  mutant runner can still be planting), compare its files with its saved green copy, and build the
  patch yourself. Diff every file outside its write scope against its base before you use its
  tree: a stop that fell between a script's mutation and its restore left a file the task never
  edits broken, and a patch cut from that tree would have shipped the mutation.
- **Before a successor starts.** Show that the old worker has stopped writing: compare the files'
  modification times with the end of its transcript, where an API error as the last line shows that
  the agent itself has stopped; a process it started can still be writing, so look for one in its
  folder, as the bullet above says. A clean `git status` is only a snapshot: one stopped worker's last
  write landed 5 seconds after its successor's first. Check a fix the old worker claims by running
  the reviewer's own plant scripts at the new tip, and run its uncommitted draft instead of trusting
  or redoing it. List `reviews/` before you run a review again: a worker that dies after it started
  its reader leaves the review there, unrecorded. A rehearsal script that a ruling has made "the
  tests" is kept in the spec folder, not in scratch.
- **After a stop you made.** A sub-agent you stopped yourself (for memory or pace) is resumed the
  same way, in place with `SendMessage` after you re-read its files by command. Launch a fresh copy
  only when that resume is refused or the next bullet speaks against it, and give the
  copy its own output path and name the predecessor's files as claims to re-check: in a consumer
  project, four of six stopped workers told to continue from ledgers they had never written
  started over, and a successor rewrote its predecessor's return note.
- **Near the context window, or with a long history.** Do not resume a worker that ended near its
  window: the resume compacts almost at once. Past the prompt cache's life (on one machine five
  minutes for sub-agents and an hour for main sessions: `cache_creation` in the transcripts) a resume
  also pays for the whole history again: after 152 minutes one sub-agent took nothing from the cache
  and wrote 646K tokens anew, and another came to 532K for 9 calls that only closed its work, while
  two fresh workers on the files of stopped ones came to 469K and 556K and did the work that was left
  (each observed once). So resume a worker that stopped within that life, one whose history is not
  much longer than a fresh worker's start cost (next bullet), or one whose files do not hold its
  state; else start a fresh one whose brief points at the first one's files and return note and is cut
  to what is left.
- **A small follow-up after a long, finished lane.** A resume carries the worker's whole history
  into its context, and a finished sub-agent once re-sent its old report when messaged (the "After
  a usage limit" bullet). For a small follow-up fix after a long lane, a fresh worker briefed with
  the lane's report (a claim to re-check, as the "After a stop you made" bullet says) and the fix
  can cost less, when the lane's history is much larger than a fresh worker's start cost (54K to 100K
  tokens: [limit recovery](../orchestrate/references/limit-recovery.md)). Reasoned from recorded
  costs of 650,000 to 960,000 tokens over 20 to 35 calls for resumed long lanes, not compared with a
  fresh worker. Resuming stays the default for a worker with a short history that was stopped in the
  middle of its task.
- **After a refusal by the platform.** A sub-agent can be refused mid-run by an organization-policy
  error (an HTTP 403 whose text says the organization has disabled the access it used) while its
  parent session keeps working. Read it as a permission decision, not a tool failure, and do not
  route around it. Quote the refusal verbatim in the report, and keep the dead worker's partial
  report under a new name, so that the brief's rule that an existing return note stops a second run
  does not stop the rerun. Retry the route at most once, at a later gate (one small read-only agent
  first costs less than relaunching), and when it is refused again hand the operator the brief as a
  pasteable session prompt (the `cross-session` worker). Say in the report which independent read is
  missing, because the approval decision then passes to the operator. (Observed more than once; the
  same route answered again later.)
