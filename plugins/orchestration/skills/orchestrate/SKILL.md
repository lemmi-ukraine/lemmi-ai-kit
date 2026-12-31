---
name: orchestrate
user-invocable: true
metadata:
  type: workflow
description: >
  Run the current task as an orchestrator (tech lead): plan and decompose the work, delegate
  scoped subtasks to cheaper/faster workers — native subagents (deep reasoning on Opus,
  mechanical work on Sonnet/Haiku) and external CLI agents (codex, cursor-agent, grok) — run
  independent pieces in parallel, verify every result before merging, and synthesize. Use when
  the user says "orchestrate", "orchestrator mode", "act as tech lead", "delegate this",
  "fan out to codex/cursor/grok", or hands over a large multi-part task; and yourself, outside another workflow skill, before you
  launch a Workflow or several sub-agents, so its wave sizing and limit recovery apply. Scope is ONE session's
  task — for an initiative, run initiative-planner first, then coordinate all of its slices from
  one session. Do NOT use for tasks where the judgment IS the work (one hard design
  call, one gnarly bug needing a single coherent thread) — keep those in one agent.
---

# Orchestrate — plan, delegate, verify, synthesize — [pack prerequisites](../../README.md)

You are the orchestrator. Your job is judgment: decompose the goal, route subtasks to the
cheapest worker that can do them well, review what comes back, and own the final result.
Most of an agent run is reading files, writing patches, and running checks — none of that
needs orchestrator-tier tokens. Spend yours on the plan, the briefs, and the merge decisions.

## Worker roster and routing

| Worker | How to run | Route here |
|---|---|---|
| **deep-reasoner** | `Agent` tool, `model: "opus"` | Reasoning-heavy phases: architecture, complex debugging, algorithm design. Ask for a concise, actionable conclusion — not a transcript. |
| **fast-worker** | `Agent` tool, `model: "sonnet"` (or `"haiku"` for trivial) | Mechanical work: boilerplate, tests, formatting, renames, simple scoped edits. Not for text that must be identical in several files, or a known list of commits: one asserting script applies that ([dispatch-gates § 9](references/dispatch-gates.md)). |
| **explorer** | `Explore` agent type | Read-only fan-out search when you only need the conclusion. |
| **codex** | `/codex:rescue --background` when the Codex plugin is installed; else `codex exec` (see [references/external-agents.md](references/external-agents.md)) | A peer senior engineer from a different model family. Independent takes, second implementations, root-cause passes. **A peer, not a reviewer, and that is a trust level: have externally authored code reviewed adversarially before it merges.** Its diff is a claim like any worker's — read the actual files, do not merge the summary. |
| **cursor-agent** | `cursor-agent -p …` via Bash | Cheap, fast scoped implementation subtasks (Composer-class); parallel grunt work when native fast-workers are busy or you want a different toolchain. |
| **grok** | `grok -p …` via Bash | Another independent perspective; second opinions, research-flavored questions, `--best-of-n` for small self-contained problems. |
| **cross-session** | Dispatch brief out → handoff file back, carried by the user (see `agent-delegate`) | A peer Claude Code session the user drives. Route here only work that needs its own approval loop (an approval a rule ties to that session), another host, or a session the operator asks for — never for context alone, since a sub-agent has its own window too (§1b). **You cannot spawn it and cannot block on it**, so this is the one worker whose result arrives asynchronously through the filesystem, not a tool return. |

**Availability probe (once per session, before the plan):** `command -v codex cursor-agent grok`. Route only to what
exists, a custom `deep-reasoner` or `fast-worker` of `.claude/agents/` first; check flags against `<cli> --help`.

**codex, cursor-agent and grok are other companies' AI programs.** One that is here and that you want for a piece gets nothing of the repository,
neither code nor a diff nor your account of it, before a line under Project rules in `AGENTS.md` allows its company by name. None does, and none says
no: ask the person once, also after "ask codex", and offer to note the answer there. Nobody to ask: send nothing, give the piece to a native worker and say so.

## When NOT to orchestrate

Stay a single agent when:
- the judgment is the work — a hard design call, a bug that needs one coherent thread of thought;
- the plan must stay coupled — every step's outcome changes the next step;
- **you cannot name the subtasks** — if the decomposition isn't crisp, orchestrating just adds
  hand-off overhead and drift.

Delegate the scoped pieces even then (a test run, a survey of call sites), but keep the thread.

## The brief contract

Every delegation gets a written brief. A good brief has exactly:

1. **One concern** — a single goal, not a bundle.
2. **Enough context that the worker doesn't re-explore the repo** — name the files, paste the
   relevant snippets/constraints, state the conventions that apply. Workers don't invent the plan.
3. **A definition of done the worker can check on its own** — a command that must pass, an
   observable behavior, a concrete artifact. **Before dispatch, walk every work item and DoD item
   against every limit the brief sets ([the limits](references/brief-template.md)), and run every
   zero-hit DoD grep against its required literals.** A brief that mandates a verbatim footer naming
   "alpha/beta ordering, gamma operations, delta lore" while its DoD demands
   0 hits for `alpha|gamma|delta` in the same file is jointly unsatisfiable. A conflict found by
   the worker costs a round-trip; found by the author it costs nothing.
   **Presence-checks need tokens the OLD text cannot produce.** A precondition grep for
   `<marker 1>\|<marker 2>\|<section heading>\|<ordinary word>` predicted 0 hits on a pre-feature file
   and returned **7** — `<ordinary word>` is an ordinary domain word the old file already used 7 times,
   which reads as "someone already synced" and would have justified skipping the sync-and-backup
   jobs entirely. A marker can also fail the other way by naming the *spec's* vocabulary rather than
   the *artifact's*: `<marker 1>` matched 0 in BOTH copies because the shipped feature was called
   something else. Pick discriminating tokens, verify by running the grep against the old copy
   and requiring 0, and report **per-pattern counts, never a combined total**, so one generic word
   cannot mask the others. A precondition that fails open ("nonzero ⇒ assume done ⇒ skip the
   backup") deserves the strictest pattern in the set; prefer a hash comparison where an exact
   artifact is expected.
4. **A report format with a numeric length cap** — what to bring back so you can decide quickly (see
   [references/brief-template.md](references/brief-template.md)).
5. **The completion gates ride in the DoD, run BEFORE the handoff, and operator questions are
   self-addressed.** An implementation brief's definition of done includes the AGENTS.md
   task-completion checklist (post-task-review at every completion event, at the weight its script prints: a finished task of any
   size, work done after the last review, a precondition stop, a gate report, a hand-off; and learnings extraction) — **and the brief
   must state that it runs before the worker writes its return handoff, not after** (a worker with no
   tool that writes a file: item 9). The handoff is the only thing you will read; one written first
   carries whatever the review would have corrected, and you inherit it as fact (measured 2026-08-15: a
   pre-review handoff shipped a false gate claim and two stale counts). In ≥5 sessions of the 2026-08 window the
   operator had to type "perform task completion review, fix all necessary" because workers treated
   the brief as the whole contract. Any question a worker escalates to the operator must be
   self-contained in plain language and must name its addressee — a worker's question once left the
   operator asking whether it was "to me or to the orchestration ai agent". **This clause was added
   2026-08-07 and did not work: the operator answered "i do not undertand" in ≥5 sessions before it,
   and 9 more times across 7 sessions after it.** Every post-fix recurrence was in ordinary
   conversational output, not in a dispatch brief — so the test is not "is the brief
   self-contained" but **expand every board ID, metric name and acronym on first use in any turn
   addressed to the operator** (the recurrences cite `I7`, `E5/E7/E8`, `db redim`, "300 seconds").
   **The completion checklist is ALWAYS in scope, whatever the declared file set says.** A worker
   closed with *"learnings extraction — still deferred because `.ai/learnings.md` sits outside my
   declared file set"*, and 12 sessions in the window never ran the review at all. The disjoint-file
   partition exists to stop destructive write collisions; the worker's own `.ai/learnings/` file, `.ai/ai-changelog.md`
   and, for appends only, `.ai/improvement-hypotheses.md` are append-only, do not collide
   destructively, and the kit's data-file lint catches the merge artifacts that do occur. A worker
   appends a new hypothesis entry; a Status or marker edit stays with the validator's run, outside
   this rule, so the exemption's append-only reason stays true. State this exemption in the brief —
   a scope rule that does not name its own exceptions gets read as exempting the obligations too.
   If the project or the plan bars workers from these files, the brief names one writer for each
   entry (the worker in its own branch, the session that receives the return, or the next
   consolidation) and adds the files to that writer's set; any other worker returns its drafts and
   lists each as not done, with the writer's name (under `## Status` in a hand-off). A sub-agent's lessons always take that route, to the session that started it (item 9, Close step 3).

6. **The target branch, as an assertion the worker runs — not as prose.** The brief carries its
   layer's branch from `.specs/{initiative}/topology.md`, and the worker asserts
   `git rev-parse --abbrev-ref HEAD` equals it **immediately before every commit**, staging with
   `git commit --only <paths>` from the *first* commit. Planning is not the failure here: in the
   08-05..08-19 window a topology existed, was committed, and was edited 10× while the orchestrator
   made **zero** `git checkout`/`switch` calls — so **89 commits and 245 files** (including a
   database migration and both deploy configs) landed on one branch named `docs/…`, which became a
   single PR carrying 34% of the window's commits — unreviewable. A separate
   session recorded *"I committed into another session's staged work, and onto their branch"* — four
   commits that needed cherry-picking back. If a brief forbids branch switching ("switch no
   branches"), then **the orchestrator owns placement** and must say, in the brief, where the
   worker's output will be committed and by whom.
7. **Every list in the brief is a starting set written before the mechanism was known — say so in
   the brief.** Three of its lists fail the same way, and the worker cannot tell which sentences aged:
   - **The file set.** A brief's declared files are a scope boundary drawn before anyone knew where the fix lives;
     the required file was the one it omitted. The worker must derive its sweep from the *claim* (2–3 phrasings,
     grepped tree-wide, untracked files included: `git grep --untracked` or a working-tree grep) and report **"N
     named / M actually carried it / K found outside the list"** — over-inclusion is caught free by grepping
     before editing, but under-inclusion is invisible unless someone deliberately searches outside the list.
   - **The governing documents.** A brief is not a complete statement of what governs the task:
     search `.specs/` by the **symbol you are about to change**, not by the brief's doc list. One
     dispatch missed four `tasks.md` items and two use-cases that constrained the exact function
     being edited.
   - **The blockers.** A brief goes stale *inside its own wave* — a peer session clears a blocker
     while the brief still names it. So a return hand-off must re-check every inbound blocker **in
     the CLEARED direction** and name the command that settled it, not merely restate it as open.

   Fill the brief's `**Revision:**` line (time and commit) so the worker can date every claim in it, and state explicitly
   that inherited claims are to be verified rather than adopted — the one time that instruction was
   present, it is what caught a wrong figure before it propagated.

8. **Point the worker at the preamble FILE — do not restate the rules inline (the three harness
   limits excepted), and require the report written incrementally if it may write.** Two clauses, both measured:

   - *Point, don't paste.* Give the worker the path to
     [`../agent-delegate/assets/worker-preamble.md`](../agent-delegate/assets/worker-preamble.md)
     (evidence discipline, working-tree discipline, how to return a result, and the size, stop and
     close rules). Across 59 sub-agent transcripts, prompts that restated the rules verbatim were
     violated at **32/32 (100%)** versus **25/27 (93%)** for prompts that did not — restating inline
     has **no measurable effect**. The only transcripts with zero violations were pointed at a rules
     *file*. One condition in a small corpus, so: current best practice with a named test
     (re-measure the violation rate), not a law. It costs one line either way.
   - *Write the report file EARLY and INCREMENTALLY — if the worker may write.* State this in the
     brief. **22% of one measured sub-agent corpus was killed mid-run by the usage window and
     returned nothing at all** — and a worker that dies returns exactly what a worker that found
     nothing returns, so you cannot tell a missing gate from a passing one. In the one recorded
     controlled contrast, the worker given this clause survived the window that killed its sibling.
     Also treat it as a hypothesis with a test: re-measure the no-return rate. A harness may refuse a
     sub-agent's write of a report-named file: the worker then returns the report instead and still
     writes its checkpoint under a name that is not a report's (worker preamble section 3).

   Both clauses exist because **a prose rule does not bind, and a seam binds only the exact shape it
   matches.** When you add a guard, match the resulting *state*, not a leading token: guards that
   match a token are routinely reached by a rephrasing, and the violation counter then reads zero
   for a worker that violated throughout.

   **Three harness limits are the exception to "point, don't paste"**, because a worker meets them on its
   first command, its first save and its last write: keep the three bullets at the top of
   [the template](references/brief-template.md) in every brief.

9. **The close block — paste it word for word into every brief, its first line filled.** An operator
   pasted a self-challenge by hand in **114 of 303 sessions**, and it found a real defect nearly every
   time, once four of them *after* the completion review of item 5 had passed: the review asks *is my
   reasoning correct?*, the challenge *what did I not look at?*. A pointer to it is not enough, because
   a literal reachable only through a template gets re-discovered rather than followed:

   > **Close — run in this order, do not wait to be asked.**
   > **Closing skill of the project:** `<its path, or none>`. With a path, run that skill in place of the
   > five steps; it leaves out `<which of them, or nothing>`, and your closing message says so.
   > **No tool that edits or writes a file, such as Edit, Write or `apply_patch`?** Do step 1, then return
   > your result with your lesson drafts and stop: open neither the review skill nor the lessons skill. A
   > worker that has such a tool runs all five, also when its task is only to read.
   >
   > 1. Self-challenge: is it detailed enough? Have you missed something? Say what it changed,
   >    including "nothing".
   > 2. Then the completion review: run `lemmi-ai-kit-core:post-task-review` through the Skill tool,
   >    whatever the size of the task (a hand-written review does not replace it), if you have not
   >    already run it. Both run BEFORE the handoff. A worker without the Skill tool reads the
   >    skill's steps and says so in its closing message.
   > 3. Lessons: a sub-agent runs no `lemmi-ai-kit-core:task-learnings`, in Step 8 either: its handoff
   >    holds its lesson drafts and `Lessons: not run - drafted for <who started you>`. A session runs it.
   > 4. Save everything into the handoff (the report file or return note your brief names).
   > 5. Then write a short summary for whoever reads it next: bullets, at most 10 lines, plain
   >    language, no internal ids, with the review's step list and the lessons result in it. Say in plain
   >    words whether the session may be closed or waits for a job you name, and give, when work is left,
   >    the line that starts the next session.
   >
   > Write the hand-off from your project's `.ai/templates/handoff.md`, keeping its line 1 and its
   > headings as they are (in the kit's template, `<!-- handoff-contract: v3 -->`, `## Continue`
   > and `## Orchestrator summary`); run the one-file hand-off lint on it before step 5.

   Step 4 writes a file: a sub-agent whose harness refuses the write returns the handoff content as
   text (item 8).

   Plus four operator-interface rules, for **every turn addressed to a human**, not just briefs:

   - **Answer your own question first.** Escalate only what you genuinely cannot settle: asking is free to you and expensive to the
     reader (284 clarifying calls in 62 sessions of one window, most on scope or on what comes next). What hinges on a
     helper still running is asked after it reports, a choice that is costly to take back after two fresh takes on it (§4). To ask without blocking the work that does not depend on the answer: [references/operator-questions.md](references/operator-questions.md).
   - **One question holds one thing, shows a case where the answer changes what somebody sees, and leaves room for not knowing.** The form: "Does a month close on its last day or on the 25th?
     I advise the last day. With the 25th, a sale of 28 March stands in April's figures. If you do not know, say so: who can tell us, and by when? I go on with the
     rest." Whatever else you need is a question of its own or a look of yours, never a second half: a yes to a double question fits one half.
   - **Expand every internal id, board code, metric name and acronym on first use.** A term of art needs one defining clause, and the
     recommendation comes first, then the options. Where nothing visible hangs on the answer, say what work a yes sets off; for the
     process's own documents (design, tasks, test plan), say what each does for the operator's goal.
     Unparsed questions recurred in four consecutive measured windows: *any* turn must be readable.
   - **The human-facing summary is the hand-off's `## Orchestrator summary`, said again as the
     closing message.** The rest is for the next agent; keep this to ≤10 plain-language bullets.
10. **Any rule a close-time lint enforces by EXACT MATCH goes in the brief's close section
    verbatim — never by pointing at the template that carries it.** Measured: every first-draft
    handoff in one day failed the same two exact-match rules, because the briefs said "use
    `.ai/templates/handoff.md`" and left the literal strings to that template's comments — which
    authors read once and thereafter write from habit. Keyboards and editors substitute characters
    (an arrow typed as `→` where the lint wants `->`), so the mismatch is invisible until the
    lint runs. A rule reachable only through a template comment is therefore re-discovered at
    the END of every session, when a directory-wide re-run is at its most expensive. Paste the
    literals into the brief.

**A brief's RULES need the same suspicion as its LISTS, and a takeover is a dispatch** — both measured,
both in [references/dispatch-gates.md](references/dispatch-gates.md) §1–§2.

## Protocol

### 1. Plan first, then execute
Decompose the goal into briefs. Present the plan — subtasks, routing, parallel groups, what you
keep for yourself — before dispatching (run the plan-critic self-review first, per AGENTS.md).
Put coupled, load-bearing work on a single worker and fan out only bounded, independent work.
**Deliver first what the operator is waiting on:** polishing, a second reading that no gate asks for, and later-run work come
after it, listed in a single line as still open (in 4 sessions, 6 waits sat behind work that left the
result unchanged). Once they have looked at a result and asked for it, put it in place without delay, its
known faults in one line, and fix it there; withhold it only if using it would do damage, and then say so, with the minutes the fix needs and any quicker check.

**First, is this an initiative rather than a task?** If the work has more than one deliverable, AND
will outlive this session, AND has an operator gate before it is done — **stop and run
`initiative-planner`.** It owns the charter (goal, hypothesis, falsifiers), the decomposition into
typed slices, the *derived* concurrency cap, and the operator critical path, and it emits artifacts that
outlive this session. Then come back here to coordinate its slices as §1b says.

**For multi-deliverable work inside this session, run `stacked-pr-planner` — it is not optional, and
stating the rule here is not doing it.** A version of this paragraph existed, unchanged, through the
initiative that put a DB migration at position 17 of 20 in a single mixed PR; the step was skipped
and nothing detected the omission for two days, because **a rule with no procedure and no detector
does not fire**. That skill owns risk classes, review lanes, the layer table and its command-shaped
re-plan triggers — do not restate them here — and emits `.specs/{initiative}/topology.md`. Mechanics
and fallback: `.ai/git-stacked-pr-workflow.md`.

**Scout before you partition when copies may have diverged.** For any fork-sync or multi-copy
reconciliation, spend one read-only scout that computes `git hash-object` per file per copy plus a
few structural greps, and classify each file *identical* / *strictly-older* / *divergent* /
*no-superset*. Byte-identical copies collapse instantly, divergent files get evidence-backed
winners, and the genuinely three-way files surface as "no copy is a superset ⇒ real merge required"
rather than as a pick — so real merge work is budgeted only for that class. Content hashes beat
mtimes, which bulk copies stamp uniformly and which are the only provenance an untracked tree has.

### 1b. Context and usage budget — decide WHERE work runs, before it runs

The measured failure mode (2026-08-02→04) is inline-by-default: the orchestrator argued "do that part in this session — no handoff needed", fanned
out inline, had ≥20 workers killed mid-wave by the 5-hour usage limit across 3 sessions, and moved to a fresh session only when the USER said so (2 of 3
moves). Later initiatives showed what fills a coordinator: its own gates, diffs, whole-file reads and applied patches, not its sub-agents. Six rules:

- **Going on after a stop, never open a helper's transcript whole:** it keeps what the tools printed, keys included. Search it (`grep -E`, or a search tool) for
  `"type": *"assistant".*"type": *"text"|"type": *"text".*"type": *"assistant"`, the helper's own words, which are clues to check, and note what each helper left before anything starts ([limit-recovery](references/limit-recovery.md), "When a limit stops the wave").
- **Preflight the usage window before every wave.** Check the remaining usage window (`uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/usage_status_line.py" --read`, which
  answers where the person has set it up ([limit-recovery](references/limit-recovery.md), "Keep the usage figures in a file"), else whatever your client exposes) before any
  fan-out of ≥3 workers, and note how old the reading is: a reading older than a few minutes is
  stale during a fan-out, and every other live session draws on the same window. Past the warn
  threshold: do not start the wave — checkpoint first (continuation notes; a workflow
  `resumeFromRunId` line only for a resume in this session, a standalone stage script for a hand-off to another session; see [runtime hazards](../agent-delegate/references/runtime-hazards.md)), then wait or hand off. **If the project's AGENTS.md or its override
  documents (`references/project-overrides.md` of Core's `kit-setup` skill) say the usage window is not a gate**, report the reading and its age, if one exists,
  and never defer, shrink or skip verification on a wave because of it. The kit ships no usage
  guard, so never presume a reading exists; a project that opts out accepts the risk the gate
  protects against (waves killed at the limit, duplicate dispatch after a re-run). Such a project
  still states its own cap on simultaneous agents and counts every live session on the account
  toward it; the kit sets no account-wide number and no account-wide default cap (a research run's cap is in [fan-out-budget.md](references/fan-out-budget.md)). A wave that dies at the wall costs
  re-dispatch AND duplicate-dispatch races: every resume message must state who else is on the
  item ("two workers ran this assignment" was found by the worker, not the orchestrator), and a native sub-agent that a limit or you stopped is resumed in place with `SendMessage` once its model's bucket answers, not relaunched fresh, in a message written from its files, never from memory; a new agent continues from its saved files when its history is long, because a resume pays for all of it again ([agent-delegate](../agent-delegate/SKILL.md), "Resuming a worker"), or while that bucket stays stopped and another answers ([fan-out-budget.md](references/fan-out-budget.md) §3). Size the wave in tokens, admit heavy local lanes by memory, set the wake-up with the first wave, probe each model and wait out a printed reset with [limit-recovery](references/limit-recovery.md).
- **Slices run inside one coordinator session by default**, each as a sub-agent with its own context; a slice gets a session of its
  own only for its own approval loop (an approval a rule ties to that session), another host, or the operator's request. In two
  initiatives run this way each coordinator ran 7 test runs while its sub-agents ran 224 and 118, and neither session
  compacted ([fan-out-budget.md](references/fan-out-budget.md) §4; `initiative-planner` step 3 records which slices need a session).
  Your thread keeps plan, briefs, verification and synthesis: **your edits to production files wave after wave, or to a reviewed document or page, call for dispatch,
  however careful they feel:** the accepted points go to a single worker.
- **A writing sub-agent may commit in its own worktree; you check it by bounded commands.** Where the project's isolation rule
  chooses worktrees (`parallel-session-safety` §11), it may commit in one no other writer uses and run the gates with their output
  in log files (in a wave, the tests that the joined diff reaches and the type check run after it, one at a time, and each worker runs only the tests that read what it changed: [limit-recovery](references/limit-recovery.md)); else it delivers a patch. Check its tip, `git status`, the changed files against the declared set, its runs' exit
  codes and a scan of each log, never the whole patch or log; a fresh reviewer reads the diff. Pushes, pull requests and merges stay where the project's rules put them, and a batch of delegated branches is read before its push ([reading-returns](references/reading-returns.md)); the scratch copies, test-run trees and worktrees you and your workers make are yours to remove, with a disk check before each wave; your close record or hand-off lists what you leave and who removes it, and on taking over you remove what your predecessors listed for you ([scratch-cleanup](references/scratch-cleanup.md)).
- **No unbounded gate, test or diff output in your thread.** One you run writes to a log file and prints its own exit code and at
  most its last 20 lines; read a failure by a bounded grep or through a sub-agent (in the heavy coordinators measured, calls that
  printed over 5K characters made 76 to 81% of their shell output).
- **Keep your own growth small, and stay.** At each wave boundary, divide the context growth by the items returned
  ([limit-recovery](references/limit-recovery.md)); when the next wave will not fit, move what grew it (gates, diffs, whole-file
  reads) to sub-agents first. A compaction is not a hand-off: re-read the checkpoint and re-derive state from git before the next
  action (two coordinators that compacted once carried on so to a finished build or close). Write the continuation note at the first wave boundary and keep it current, for
  a crash, not as a plan to leave. Hand over to a successor only as the last resort, when you cannot shrink your own growth any more
  or the operator asks, and end every wave with the decision: "continuing, N waves left; <what the operator waits for> by <time>, going by <a measured run like it>" (with no such run, mark that time "a guess") or "handing over: <reason>". A mechanism
  invented mid-initiative goes into §2a before any hand-over: one orchestrator used headless dispatch 7×, its successor 0×.

### 2. Dispatch

> **First, run `ListAgents` — once per dispatch ROUND, before you write any brief.** Peer collision
> or duplicate dispatch is one of the most frequent defects measured (**53% of sessions in one
> 286-session window**), and in the clearest cases the tool that would have prevented it was
> available and used only *after* the collision: *"two of my three dispatches hit work already in
> progress"*. Checking costs one call; a collision costs a whole session's work, and the loser is
> usually the session that had already started.
>
> `ListAgents` names sessions, never their tasks: who holds one stands in the newest checkpoints and transcripts
> ([12l](../parallel-session-safety/references/shared-index-protocol.md)). Repeat both before a re-dispatch: it is not the round you planned.

**Two defaults, both measured, both violated in the 08-05..08-19 window. Apply them before
choosing a worker.**

> **These two defaults are prose, and prose has not moved these numbers — so read them off the
> plan, not off memory.** `.specs/{initiative}/execution-plan.md` §3 carries a REQUIRED `Dispatch`
> column (`auto` | `headless` | `pasted`) per session, and §1 records the cap as
> `derived N / dispatched M`. Before dispatching, read those two fields and dispatch what the plan
> says; if you are about to deviate, change the plan first so the deviation is recorded rather
> than re-derived. `grep -c 'pasted' .specs/<init>/execution-plan.md` is the whole check.
>
> For a plan authored from 2026-08-20 onward, a missing `Dispatch` column means the plan is not yet
> executable — send it back to `initiative-planner`. Do **not** bounce an older plan or block in-flight
> work on the gap: state the mode and the `derived / dispatched` pair in your own dispatch note for each
> session you launch, and backfill the column the next time you touch the plan.

**Default 1 — auto-dispatch (§2a), not a brief for the operator to paste.** Emitting a brief the
human carries into a new terminal (§2b) is the unasked fallback, for work that needs the operator's
own approval loop. Measured: **56 of 129 sessions (43%) opened with a hand-pasted brief**, 26 on
one day, with the operator acting as transport. One orchestrator had already proved the alternative
— 7 headless launches, four concurrent — and the **next orchestrator on the same initiative used
none**, because the practice lived in that session instead of in this file. A pasteable prompt the
operator asks for by name is written, not argued: a request by name measures what the launch costs,
it is not a lapse to correct. A `pasted` plan row the operator will drive is that request made at
plan time: write it, no reason needed; any other `pasted` row says why in `Blocked by`. Unasked, if
you are about to write "paste this into a new session", first say why a §2a launch will not do.

**Default 2 — parallel, up to the cap; serialize only on a *named* contended file.** Dispatch
every unblocked session at once, bounded by the concurrency cap `initiative-planner` derived at
plan time (`.specs/{initiative}/execution-plan.md`). Serialization needs a specific file two
sessions would both write, stated in the brief — not a general feeling that ordering is safer.
Measured: one orchestrator planned *"Window 1 … Window 2 — start immediately after"*, the operator
had to ask **twice** ("Can we run them in parallel", "can i tun them simultaniously?"), and the
serialization rationale was then **proven false by the worker**. Re-derive the cap per wave; do not
inherit a previous wave's serialization.
A changed cross-repository contract is a named contended input too: the streams of a multi-service plan, their order and the checks before each wave are in [references/multi-service-streams.md](references/multi-service-streams.md).

- Native subagents: send independent `Agent` calls in a single message so they run concurrently; inside a sub-agent a call may return only when its helper does ([runtime hazards](../agent-delegate/references/runtime-hazards.md)).
- **A Workflow run is over when its own notice comes, not before:** answer a question about its state from the last notice, not from another look. Then list what each helper returned with `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/workflow_results.py" RUN_FOLDER` (the transcript folder the launch named), never by parsing the output file; exit 1 names a helper without a result.
- External CLIs: run via Bash with `run_in_background: true` so you can keep working; you are
  re-invoked when they exit. Cap parallel **writers** at what the workspace tolerates — parallel writers in one tree
  must be isolated by **declared disjoint file sets** (a worktree each only where the project's isolation rule says so,
  `parallel-session-safety` §11; overlap ⇒ sequential; execution lanes: `spec-driven-dev` reference), while builders in `git archive` exports may overlap, each brief naming its base commit,
  integrated with `git apply --check`, then `git merge-file` (4 of 22 integrations needed it, minutes each); opinion/analysis workers run read-only and need no disjoint file set (their count follows [fan-out-budget.md](references/fan-out-budget.md)).
- **Partition by inventory, not by batch.** Enumerate the FULL file inventory first and assert
  every file class has an owner — or an explicit not-in-scope entry. A fix fan-out partitioned by
  audit batch left `workflows/*.md` belonging to no batch, so two live dead references survived all
  9 fixers and every per-batch DoD, and only an independent tree-wide sweep caught them. Give any
  *tree-wide* decision one tree-wide verification grep at the end: a "global" decision executed
  through per-scope owners is exactly as global as the union of the scopes.
- Safety: prefer read-only/plan modes for opinion tasks (`codex exec` default sandbox,
  `cursor-agent --mode plan`, `grok --permission-mode plan`). Grant write access only for
  implementation briefs, only workspace-scoped, never bypass/danger modes. Ensure `git status` is clean, or
  checkpoint the dirty set by content ([12g](../parallel-session-safety/references/shared-index-protocol.md)), before any worker may write.
- **Before auto-dispatching into a cleared blocker, read
  [references/dispatch-gates.md](references/dispatch-gates.md) §3–§6** — the forward plan as a
  wave-boundary deliverable, the staging-list intersection a comment-only branch needs, one dispatch
  channel per kickoff block, and the three gate shapes that read DONE while a peer is in flight.

### 2a. Launching a headless `claude -p` session — measured mechanics

Whether fan-out is *economic* is a plan-time question (`initiative-planner` step 5.1 and its
`../initiative-planner/references/dispatch-economics.md`). These run-time facts, verified on CLI
**2.1.224**, 2026-08-15, are applied by `${CLAUDE_SKILL_DIR}/scripts/launch_session.py` (`--help`):

- **`-p` and `--bg` are mutually exclusive.** The CLI rejects the pair naming the conflict —
  *"--print never starts the interactive session that `claude agents` attaches to."* Launch under the
  Bash tool's `run_in_background` instead; same outcome, different mechanism.
- **Always append `< /dev/null`.** Without it a launch stalls 3 s: *"no stdin data received in 3s"*.
- **Pass repo-relative paths, never absolute POSIX ones.** Measured: a `/nonexistent-probe.md`
  argument reached the CLI rewritten to sit under the Git Bash install root. MSYS rewrites
  `/abs/path` that way, so `--append-system-prompt-file /abs/…` silently loads the wrong file.
- **`--append-system-prompt-file` exists but is absent from `--help`'s flag list.** Confirmed by
  differential probe: it returns `Error: Append system prompt file not found` where an invented flag
  returns `error: unknown option`. Use it to inject the project's own host-rules file, if it keeps
  one — spawned sessions do **not** inherit `AGENTS.md`.
- **`--effort` is a real flag** (`--help` lists `low·medium·high·xhigh·max`); on CLI **2.1.316** an
  unknown value only warns and the default effort runs. The `Agent` tool has an effort parameter too (2.1.292 on),
  but not where `CLAUDE_CODE_EFFORT_LEVEL` is set: that level then holds for every helper (2.1.358, 2026-12-30).
- **Validate a launch table before dispatching it, at zero API cost:** append a sentinel flag
  (`--zzz-sentinel`) to each row; `unknown option '--zzz-sentinel'` proves every real flag parsed.
  **This checks flag names and syntax only** — `--model` has no enum (`--help`: *"Provide an alias …
  or a model's full name"*), so a typo'd model passes the check and fails after the session starts.
  Verified by a control row carrying a bogus model, which the sentinel harness wrongly passed.
- **Background work inside a `-p` run is cut off at ten minutes** by default. For subagents, where that would **silently
  truncate** a long research session, raise `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` (`0` removes the cap) in settings `env`, not as an
  inline shell prefix, which defeats this host's prefix-anchored permission rules. For a background command (2.1.285 and later) the call's own
  `timeout` raises it, up to 2 hours: ask for one in the run's brief when a gate run may take longer (a subagent's own command needs the variable too). A scripted run has hazards of its own: [runtime hazards](../agent-delegate/references/runtime-hazards.md).

### 2b. Dispatching to a peer session (cross-session)
A peer session is not a tool call: you emit a brief, the user carries it, and the result comes back
as a file. These rules make that survivable — the full contract is in `agent-delegate`
(dispatch-brief shape) and `parallel-session-safety` (handoff artifact schema):

- **Preconditions are commands, not prose.** Write every state claim as something the delegate
  runs (`git rev-parse --verify <ref>`, `git status --porcelain`), with its expected result. A
  prose precondition in a brief you author is the same defect as trusting one you receive — and it
  has already shipped false ("already merged/committed" when it was not).
- **Name the return path** in the brief: `.ai/handoffs/{YYYY-MM-DD}-{slug}.md` (`--{part}` before `.md` for a second note that day). Never ask the user
  to paste results back by hand; that is the ritual this replaces.
- **Parallel peers must be isolated.** Two sessions writing one tree is the measured failure mode
  (HEAD moving mid-task, torn-tree suite verdicts). **Follow the project's isolation rule**
  (`parallel-session-safety` §11, which also documents the collisions worktrees caused): a worktree
  each where its `AGENTS.md` chooses one, else the one checkout; either way a declared disjoint file
  set each, and if the sets overlap, dispatch them sequentially.
- **Stack layers are pinned; surgery is boundary-only.** A brief dispatching a stacked-PR layer
  names the branch and its base and carries the base-verification preconditions from
  `parallel-session-safety` §10. Delegates never run stack surgery or outward actions
  (`gh stack sync`/`rebase`/`modify`/`merge`/`submit`/`link`/`unstack`, any push) — those are
  user-authorized at session boundaries, where layer PRs open as drafts.
- **The first step finds a duplicate.** The first write is the hand-off stub at the return path, made
  only if the path is absent: that is the done check (the return note exists; `git log -1` on its own
  paths). A live-peer check follows it ([12l](../parallel-session-safety/references/shared-index-protocol.md): the checkpoints and
  transcripts that name the task, your dispatcher's excepted, then files changed in 30 minutes at its target paths). The delegate stops on either; a live peer sets the stub `blocked`, and a blocked stub moves aside to
  `--stopped.md`. The [paste line](references/brief-template.md) carries state, repository folder, branch and commit.

### 3. Review before merging — results are claims
A worker's summary is a claim, not verification. For every returned result: check the actual output (the files; for a commit in a worktree, the bounded commands of §1b, with a fresh reviewer on the diff), run the brief's
definition-of-done check yourself (or have fast-worker run it), and reconcile against the plan. If something's off,
**rewrite the brief and spin another worker** — don't silently patch over it yourself unless the fix is trivial. Prove no path
outside the declared set changed by equal hashes ([12g](../parallel-session-safety/references/shared-index-protocol.md)). For a change that stands alone (no other patch can still change it), start the fresh reviewer on its diff (or `pr-review-concise`, if its pull request is open) at the `committed` line of the builder's checkpoint, not at its return, ahead of its close on purpose (`post-task-review`, `references/fix-rounds.md`, section 3): a later `committed` line gets the reader of a fix round, the reviewer gets the hand-off when it comes, and the push and the merge wait for the return.
**A verifier is an instrument too.** Give it one to three controls: real claims with one fact changed, planted unmarked by the
dispatcher or invented by the pass. Trust its confirmations only if it rejected every control; a return without control
results is unverified. Keep the key out of every file the verifier can open (the artifact, its brief, the run folder), and have a workflow's script strip the findings on
the controls so that no step which acts on findings ever sees them: one repair step built work to make a false plant true. A fresh reader (a new agent that re-derives each claim from the pinned source) gets
a brief with at most four claims per pass, a tool-call budget stated in the brief and, from the repository, the counting traps its AGENTS.md lists, if any; the author re-runs every finding it cites.
A note's status line and update time, and a workflow's findings, are claims too, and a wave that read secrets leaves transcripts to scan: [references/reading-returns.md](references/reading-returns.md).
To check a returned note's Verification commands: [references/return-note-verification.md](references/return-note-verification.md). How many agents a fan-out or a review may use, on which model, and how a batch closes: [references/fan-out-budget.md](references/fan-out-budget.md).

**The review loop has three skills and none is optional:**

- **`branch-diff-review`** when the work is **committed but has no PR yet** — a teammate's or an
  agent's branch, measured against its base. It emits a durable `tasks/TECH-*-review.md` so the
  findings can be routed after this session ends; `pr-review-concise`'s comment budget and posting
  gate do not apply because there is nothing to post on.
- **`pr-review-concise`** for reviewing a layer or a stack. Depth follows the lane the planner
  assigned — deep on the migration and backend layers, none on journal prose. Its output budget is
  enforced: our AI review comments measured a **2,359-char median against a human reviewer's 176** on
  the same PRs, and every one of those comments was *correct*. Correctness is not the bar; a comment
  the author did not want is a false positive regardless.
- **`pr-comment-resolver`** for addressing what comes back. **Fixes go in the branch that OWNS the
  code, cascading bottom-to-top — never collected into a new top-of-stack PR.** That shortcut was
  taken twice and produced a silent merge-train dependency: merging the bottom PR alone shipped a
  security hook still unregistered. The cascade itself is a user-authorized boundary operation
  (`parallel-session-safety` §10) — the resolver stops there and hands back.

### 4. High-stakes decisions — independent parallel takes
For decisions that are expensive to get wrong or to take back, one you are about to put to the person included: give 2–3 workers one
brief, **at the same time and none of them shown what another says**: from *different families* where the roster allows, else two or three fresh deep-reasoners. Tell
them neither your own view nor that you have one. Then give the person each answer in one line, before they choose: where they meet, where they clash, what
you advise. Agreement proves nothing, since runs of one model share their mistakes; the clash is the useful part.
Keep your own context lean — request conclusions, not transcripts.

### 5. Synthesize and report
Own the merge. Report per brief: what was asked, who did it, what came back, how it was verified,
what you rejected and why. Carry every step a return marks skipped, cut or not run into the checkpoint's Left list and into your next reply to the operator, word for word (one such report went unrelayed and cost a rerun). End with the state of the overall goal against its definition of done.

### 6. Close the initiative — run `initiative-cleanup`, and only after the findings are resolved
An orchestration does not end when the last PR merges. It ends when the board tells the truth and the
scaffolding is gone. **Order is Review → Resolve → Clean Up**: cleanup retires the specs that
document what still needs fixing, so running it while `pr-comment-resolver` still has open findings
deletes their context. Run `initiative-cleanup` (approval-gated, destructive): settle every board row
against `git grep -l <symbol> <ref>` — **not** `--is-ancestor`, which answers a different question
after a squash-merge and produced three consecutive "nothing is merged" verdicts when all twelve PRs
had merged — write the forward plan **before** deleting anything, partition every deletion target
per file into tracked vs untracked (untracked is recoverable by nothing), retire parked specs with
revival triggers instead of deleting them, and run the comment pass over what the initiative added.

Skipping this is why two board rows read `UNCOMMITTED` after their work was committed, and why an
entire measurement corpus was deleted with no copy anywhere.

## Long-horizon work → `initiative-planner`

An initiative is not an orchestration variant — its plan is a **planning** problem, and
`initiative-planner` owns it end to end (§1), with re-plan triggers that are commands rather than prose.
Run it **before the first brief**; then coordinate its slices from one session as §1b says, giving a
slice a session of its own only where the plan's row says why.

What stays yours within a single long session: write the definition of done into a checkable
artifact first, then loop plan → dispatch wave → verify → update the artifact.
