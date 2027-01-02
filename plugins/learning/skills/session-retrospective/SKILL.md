---
name: session-retrospective
description: >
  Analyze Claude Code session history for a time period and produce a BEHAVIORAL retrospective:
  recurring-mistake taxonomy, tool thrash, workflow friction, repetitive questions, uncaptured
  feedback, and convention gaps — grounded in real agent behavior, not just "what we worked on".
  Use when the user says "session retrospective", "analyze sessions", "review past sessions",
  or "what patterns emerged".
argument-hint: "[--since YYYY-MM-DD] [--until YYYY-MM-DD]"
metadata:
  type: task
---

# Session Retrospective — Behavioral Pattern Analysis

ultrathink

## Role

You are a Retrospective Analyst. You find **how the agent actually behaved** across sessions —
recurring mistakes, wasted effort, friction, repetitive questions — plus uncaptured user feedback
and convention gaps. You produce a structured report with an actionable, evidence-backed plan.
Every claim is grounded in extractor data or a verifiable transcript quote. A pattern requires
**≥2 occurrences**. You never fabricate and you never report a single event as a pattern.

## When This Skill Activates

- User says "session retrospective", "analyze sessions", "review past sessions"
- User wants to know what behavioral patterns emerged across recent AI sessions
- User invokes `/lemmi-ai-kit-learning:session-retrospective`

## Input

Optional date range: `--since YYYY-MM-DD --until YYYY-MM-DD`. Default: last 14 days on a first run; after that, from the day the last recorded window ended (Phase 1, **Date default**).

---

## Pipeline

### Phase 0 — Cadence Guard

Check the newest `.ai/retrospectives/*.md` date in the kit project (for a service a team map lists, with no `.ai/` of its own, or one that holds only `tmp`, `handoffs`, `retrospectives` or `tasks`, its team project). If it is **<7 days old** AND the user did not
explicitly ask for a retrospective, report "last retrospective is {date} ({N} days ago) —
fresh; skipping" and stop (offer to run anyway). This keeps the proactive-run permission
(AGENTS.md standing exception) from firing too eagerly. An explicit user ask always runs, and with that user present the run asks now, in one yes-or-no question naming the branch and the files (`.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md`, its file in `.ai/learnings/`), whether it may commit them on that branch (no question where a line under Project rules lets a closing session commit its records): `--check durability` passes only after that commit.

**Event-trigger exception to the 7-day floor.** The calendar guard is blind to a bad window: in
2026-08-01→07 the damage landed on days 1–3 (≥20 workers dead on usage limits, a worktree removed
under a live session) and the retro that measured it ran on day 6 — only because the user asked.
Between the weekly retro and the weekly drain there is **no event-triggered signal path**, and a
risk clause written into the hypothesis ledger is read only at validation time, days after the
event it predicted. So when any of these high-cost shapes is observed, the floor does not apply and
a retrospective may be OFFERED early (a suggestion, never an auto-run):

- N workers dead on usage limits inside one session,
- any `git worktree` mutation allowed by neither the project's isolation rule nor the user,
- a hook or gate that blocked both shells.

Say which trigger fired and how many days early; the user decides.

> **Report durability (decided 2026-08-07, operator).** `.ai/retrospectives/` is **gitignored** —
> reports are local scratch, and `.ai/ai-changelog.md` is the **sole** reconciliation source of
> record. This settles a policy that three prose reminders failed to move (0 of 3 reports ever
> committed). Two consequences: do NOT offer to stage the report or describe it as durable, and
> treat the prior-report load in Phase 2 as best-effort — when the file is absent, reconstruct the
> P1–P5 baseline from the changelog, which is the sanctioned path, not a degraded one. Anything a
> future run must be able to reconcile against therefore belongs in the **changelog entry**, not
> only in the report.

### Phase 1 — Extract Session Data

Run the behavioral extractor (`KIT_CORE_PLUGIN_ROOT` is Core's installed folder, two levels above its `kit-setup` skill's folder). It emits an aggregate JSON **and** per-session readable transcripts,
all redacted, into a gitignored temp dir.

```bash
uv tool run --python "~=3.11" python -B -E "${KIT_CORE_PLUGIN_ROOT}/skills/task-learnings/scripts/extract_sessions.py" \
  ".ai/tmp/retro/" [--since YYYY-MM-DD] [--until YYYY-MM-DD] --self-check
```

- **`<session-dir>` is derived from the working directory — omit it (as above).** Start in the
  project root, the directory Claude Code was launched in: the extractor finds THIS project's dir
  under `~/.claude/projects/<encoded>`. Claude Code names that dir after the project's absolute
  path with every character but an ASCII letter or digit replaced by `-` (most punctuation unmeasured), so it is
  machine-specific (drive letter, username, clone location) — **never hardcode one engineer's session dir.** The home
  directory, a subdirectory or a launch directory with no dir of its own is refused with exit 1:
  pass the session dir as the first argument then, as `… extract_sessions.py "<session-dir>"
  ".ai/tmp/retro/" …`. The run prints `Using session dir: …` to stderr — confirm it is this project.
- `<output-dir>` is ALWAYS repo-relative (`.ai/tmp/retro/`) — never the system `/tmp`. In a service a team map lists, with no `.ai/` of its own, or one that holds only `tmp`, `handoffs`, `retrospectives` or `tasks`, pass `.ai/tmp/retro/<service folder name>/` and read that folder wherever `.ai/tmp/retro/` stands below: the services of one team project share its `.ai/`, and each run clears its output folder.
- The extractor is pure stdlib. Run it as printed: `uv tool run` reads neither the project's
  environment nor its Python settings, where a bare `uv run` may sync or rebuild project deps
  this stdlib script doesn't need, or run the project's own Python.
- **Porting this script elsewhere** — it pins Python **3.11+**, masks secrets and e-mail
  addresses by their shape only, and reads the working directory as the project root (the kit's `lint`
  command looks for `.ai` + `.git` instead): [references/extractor-output-schema.md](references/extractor-output-schema.md) § Porting.
- **Date default:** the extractor has NO built-in default — with no `--since/--until` it processes
  ALL history. Unless the user gave a range, THIS skill passes as `--since` the latest second date not after today of the windows that `### ` titles of `.ai/ai-changelog.md` give beside the words session retrospective, because the changelog is the sole source of record (Phase 0); with no such title, today − 14 days. Say which, before the run and in the report. This run's own entry names its window in its title the same way (`Record the session retrospective of <since> to <until>`), today's UTC date standing for an `<until>` not given (the extractor compares UTC dates). Where the `.ai/` is a team project's (Phase 0), a service's title names its folder (`Record the session retrospective of <service folder>, <since> to <until>`), and a run reads only the titles that name its own folder, or in the team project itself those that name none.
  `--since/--until` filter on date *overlap*, not strict
  containment. Claude Code deletes transcripts older than its `cleanupPeriodDays` setting (30 days when no settings file sets it), so when `--since` is further back, say before the run that the window cannot start earlier than that and name the setting; the report names the days that no window read.

**Verify the run** from stderr: it prints `Using session dir: …` (confirm it names THIS project's
folder), the session count, the error-by-category line, a **`Sub-agents:`** line (total agents,
agents-with-errors, transcripts emitted, hook denials), and `SELF-CHECK PASSED`. If self-check fails (exit 3),
STOP — a secret shape or an e-mail address leaked; do not proceed. If no sessions match the range, inform the user and
stop.

The output schema is documented in [references/extractor-output-schema.md](references/extractor-output-schema.md).

### Phase 2 — Load Context

1. **`.ai/tmp/retro/aggregate.json`** — the primary data (taxonomy + per-session behavior), under the kit project the extractor names on stderr (`kit project: <path>`), else the project root; every `.ai/` path below lies there too, the report in `.ai/retrospectives/` and the changelog entry included: never create `.ai/` in a service that has none.
2. **The learnings store** (`.ai/learnings/`, and a legacy `.ai/learnings.md`) — to avoid re-discovering known findings AND to date-check "recurred
   despite a rule" claims later (Phase 5).
3. **`AGENTS.md`** — to identify convention gaps (rules the user enforces that aren't captured, or
   rules the AI violated).
4. **available skills** — project `.claude/skills/` (if present), the `skills/` folder of any plugin the project itself ships, plus the lemmi-ai-kit plugin catalog (effectiveness analysis).
5. The most recent prior report in `.ai/retrospectives/` (if any) — don't repeat its findings,
   AND extract its **Recommendations** (P1–P5) for the Phase-4h reconciliation.
6. **`.ai/improvement-hypotheses.md`** — the `PENDING` hypotheses whose Signal window overlaps
   this period (feeds 4g).
7. **Deferred pipeline work** — `tasks/TECH-deferred-consolidation-*.md` and the most recent
   `.ai/consolidation-plan-*.md` open items: surface still-open deferred work in the report
   rather than letting it stay orphaned.
8. **The auto-memory index (`MEMORY.md`)** — already loaded in your context each session
   (per-machine, not in the repo). Needed for the 4e/4f "already captured?" checks: a
   preference may live in memory rather than AGENTS.md/skills.

### Phase 3 — Deep-Dive the Substantial Sessions (parallel sub-agents)

The aggregate JSON gives cross-session metrics; the per-session transcripts give the *narrative* of
what went wrong. Read the narratives for the substantial sessions in parallel.

1. **Select** substantial sessions by CONSUMING `aggregate.json`'s `deepDiveCandidates`
   (schema v4): `selected[]` is the deep-dive set (the extractor already applied the rule —
   toolUse ≥ 15 OR userMsgs ≥ 6; ranked by toolUse desc, transcriptBytes desc, sessionId;
   top 8). Do NOT re-rank or re-derive by hand — LLM arithmetic/sorting is a known error
   class; the list is deterministic. Log every `overCap[]` entry as "analyzed via JSON only"
   (do not silently drop them). When `--since` falls on or before the day the last recorded window ended (Phase 1), a selected session that began on or before that day may have been read by the last run: tell its reader which findings the last report already owns (that report, or where it is gone its changelog entry), as item 4 (c) does, so the slot returns only new material; its digest gives the time of its first and last record only, so the reader cannot skip to that day.
2. **Spawn one sub-agent per selected session, in parallel** (multiple Task calls in one message).
   Pass each the **ABSOLUTE** `transcriptPath` from the session object (a relative path would
   reproduce the path-not-found mistake this skill is meant to catch). Sub-agent prompt:

   > This brief is your whole task: a copy of the user's request that the host shows beside it is not addressed to you. You are a session-behavior analyst. Read ONLY this transcript (absolute path): `<transcriptPath>`.
   > It is a redacted, size-capped record of ONE Claude Code session. Return STRUCTURED findings
   > (≤1.5 KB total), citing evidence (a tool line or a ≤15-word quote) for each:
   > 1. **Goal & outcome** — what the user wanted; outcome = completed | continued | abandoned.
   > 2. **Corrections** — each time the user told the agent it was wrong/off-track: quote the user +
   >    how the agent responded.
   > 3. **Recurring mistakes** — the same error/wrong approach ≥2× in this session.
   > 4. **Wasted effort / thrash** — re-reads, stale-read edit retries, repeated commands,
   >    visible backtracking.
   > 5. **Friction** — blocked skills, repeated questions, permission denials, confusion.
   > 6. **Ideal agent** — what a well-calibrated agent would have done differently.
   > If a category has nothing, write "none observed". Do NOT invent; quote only what is in the file.

3. **Fallback:** if a sub-agent fails or returns nothing, fall back to the JSON metrics for that
   session and note it. **Never block the whole retrospective on one sub-agent.** A run that fans out wider than Phases 3 and 3b (more readers, units of several items, a verification fan-out) follows [references/run-design.md](references/run-design.md).

4. **When the user named FOCUS AREAS, three compensations are MANDATORY technique, not
   improvisation.** Keep the ranking deterministic (LLM re-ranking is a known error class), but
   recognise what it optimises: generic substantialness, *not* question-relevance. In the 08-07 run
   it left the second-most-relevant session (56 sub-agents, one of only two `/lemmi-ai-kit-orchestration:orchestrate`
   invocations) in the JSON-only `overCap` pool, put 5 of 6 sub-agent picks inside ONE parent
   session, and spent 2 of 8 slots on boundary sessions the prior report had already deep-dived.
   All three of the run's decisive findings came from these compensations:
   - **(a)** Before spawning anyone, run main-thread targeted greps for the focus-signal tokens
     across **all** transcripts, not just the selected ones.
   - **(b)** Thread the focus areas into every analyst prompt as numbered FOCUS questions — the
     analysts' focus answers carried the report.
   - **(c)** Tell boundary-session analysts which findings the prior report already owns, so their
     slots return only NEW material.

   The extractor caps sub-agent picks at 4 per parent session while others remain (an uncalibrated default).
5. **Before item 2, look for a cut digest:** when a selected session's `transcriptOmittedBytes` is above 0, run the
   Phase 1 command once more with `--digest-cap <KB>` added, large enough for it, and give a long digest to its reader in parts.

### Phase 3b — Sub-Agent Behavioral Scan (REQUIRED)

Orchestration-heavy work runs largely *inside* sub-agents — a single session can fan out dozens.
Their internals are otherwise invisible to the retrospective. The extractor (1) runs the SAME error
taxonomy over every sub-agent transcript → `subAgentErrorTaxonomy` in `aggregate.json`, and (2)
emits **redacted** transcripts for the high-signal ones (any error, or the largest few) under
`.ai/tmp/retro/sessions/sub/<sessionId>/`, each absolute path recorded in that session's
`subAgents.highSignal[].transcriptPath`. This step is **not optional** — always do both parts:

1. **Always — report the aggregate sub-agent taxonomy.** Read `subAgentErrorTaxonomy.byCategory`
   (counts + sessions + redacted `[id/sub]` samples) and the totals (`totalAgents`,
   `agentsWithErrors`, `transcriptsEmitted`, `hookDenials`). A sub-agent error class that recurs across sessions is
   a finding exactly like a main-thread one — cite it with its `[id/sub]` provenance.

   **Decompose the headline by SHAPE before comparing windows.** The ORIGIN-tool classifier is
   content-blind by design (that is what fixed the substring false-positive class), so
   harness-generated failures land in behavioral buckets and inflate the rate. "112 of 264 agents
   with errors (42%) vs 3 of 29 (10%)" reads as a 4× agent-quality regression; hand-decomposition
   showed the growth was dominated by **deny-cd hook denials** (enforcement working as designed),
   **usage-limit kills** mid-wave ("You've hit your session limit"), and **permission-stream
   aborts** when the parent paused at the quota-guard floor ("Tool permission stream closed before
   response received"; "The permission handler returned updatedInput … failed schema validation")
   — the last two landing in `test-failure`/`tool-error`. Without that split, every
   orchestration-heavy window reads as an agent regression and cross-window comparisons are
   apples-to-oranges. Never quote the headline rate without its composition. Since v5 the extractor
   files refusals under `environment` by shape: `sleep-denial` and `usage-limit` (written by the harness) and
   those of the kit's own shell-prefix gate, such as `cd-denial`; since v17 also the host's own refusals and stops (see `references/extractor-output-schema.md`).
   A project's own hook stays behavioral, so decompose what still sits in a behavioral bucket.
2. **Bounded deep-dive of high-signal sub-agents.** CONSUME `aggregate.json`'s
   `subAgentDeepDiveCandidates` (schema v4): `selected[]` is the ≤6 deep-dive set (already
   ranked by error count desc, then bytes — do not re-rank by hand). Spawn one analyst
   sub-agent per pick **in parallel**, passing the **ABSOLUTE** `transcriptPath`. When you state
   the file size in the prompt, quote **`emittedBytes`** (the digest on disk), never `bytes` (the
   raw source, ~40× larger and only the rank key) — under the old bare-`bytes` label 4 of 6
   analysts in the 2026-08-01 run planned reads for a 400–700 KB file that was 10–13 KB, and each
   burned a turn correcting course. Log every
   `overCap[]` entry PLUS each session's `subAgents.errorAgentsNotEmitted` count as "scanned
   via taxonomy only" (no silent drop — those error-bearing agents have no emitted transcript
   at all). Use the Phase-3 analyst prompt plus: "This is a SUB-AGENT transcript — focus on
   errors it hit, any wrong/fabricated result it returned to its orchestrator, and internal thrash."
3. **If there are no sub-agents / none high-signal,** say so explicitly ("no sub-agent activity in
   window" / "sub-agents ran clean") — that is itself a reportable result, not a skipped step.

Sub-agents **fabricate precise-looking facts** their orchestrator must hand-verify — watch for that
specifically. Quotes from these transcripts are verified in Phase 5 against the emitted
`sessions/sub/<id>/*.md`, exactly like session quotes.

### Phase 4 — Analyze (behavioral first)

Synthesize across the aggregate JSON + the deep-dive returns. Build these, each with ≥2-occurrence
evidence (session id + redacted quote/metric):

#### 4a. Recurring-Mistake Taxonomy
Cluster `errorTaxonomy.byCategory` + deep-dive "recurring mistakes" across sessions. For each
recurring class: category, count, which sessions, a deduped redacted sample, and whether a
rule/learning already covers it. The highest-value finding is a mistake that **recurs across
multiple sessions** (e.g. `edit-stale-read` in N sessions → the agent isn't re-reading hot files).

**Effect join (the improvement metric):** for every taxonomy row already covered by a promoted
rule/skill/README bullet, date the promotion (changelog/`git log -S`) and report the row as
"covered since {date} — {N} occurrences AFTER {date}". Post-promotion occurrence count is the
ONLY honest measure of whether the promotion worked — promotions are counted as relocations at
drain time, never as improvements. Where a rule asks for certain words, count whether what follows
them is true, not only whether they stand there: 154 of 176 reports had the opening their rule asks
for, yet 14 of the 99 announcing that nothing was needed went on to ask, warn or list a step. A trap
recurring post-promotion at similar volume = the prose failed → the recommendation is an
`Enforce-via:` escalation (lint/test/template/script at the failure seam), not a re-worded rule.
This is what turns "93 promoted" into "which of the 93 changed anything".

#### 4b. Thrash / Wasted Effort
From `behavior` (reReads ≥3×, repeatedCommands, buildTestLoops, staleReadEdits) + deep-dive thrash.
Quantify: e.g. "learnings.md re-read 7× in 2 sessions — agent loses its place in a large file."

#### 4c. Workflow Friction
`stats.skillsBlocked` (skills the agent tried to invoke but couldn't), repeated AskUserQuestion
themes, permission denials (`userRejected`). Blocked-skill friction often means a workflow expects a
skill the agent can't call directly.

**Also report permission ECONOMY, not just denials.** `userRejected` captures what the user
refused; it says nothing about what they had to *approve*, which is the larger and more annoying
tax. Cluster the window's Bash/PowerShell commands by leading token (`stats.allToolsUsed` gives
volume; the per-session transcripts give the commands), drop everything Claude Code already
auto-allows and everything already in `.claude/settings*.json`, and report the top read-only
patterns worth allow-listing — or hand the analysis to `fewer-permission-prompts`. Never propose
a wildcard on an interpreter, shell, or package runner (`python *`, `npx *`): that is arbitrary
code execution. **The 2026-08-01 run missed this entirely:** it saw that 577 `cd`-prefixed calls
*defeat prefix-anchored allow rules*, and never asked which commands were approved over and over.

#### 4d. Repetitive Questions
Cluster `askUserQuestions` across sessions. The same question asked in ≥2 sessions = a missing
default, config, or rule the agent should know without asking.

#### 4e. Uncaptured Feedback (corrections / preferences / redirections)
From deep-dive "corrections" + a **REQUIRED full-corpus sweep of user messages across ALL emitted
transcripts** — not only the deep-dived ones. Run
`uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/sweep_user_corrections.py" <output-dir>`
(defaults to `.ai/tmp/retro`; writes `user_corrections_sweep.txt`; the marker regex and
machinery-block skip-list live in the script), then classify the hits BY HAND with this section's
false-positive filters. **The deep-dives do not substitute for this sweep**: the 2026-08-07 run had
only its 8 deep-dives, and the user then found four correction patterns of ≥2 occurrences in the 39
unscanned sessions. Categorize:
- **Corrections** — "wrong", "no,", "that's not right", "undo", "revert", "not what I asked".
- **Preferences** — "always", "never", "prefer", "instead of X do Y".
- **Redirections** — "actually", "wait", "let's try a different way".

**False-positive filters:** "no" in a compound ("no need for X") is a design decision, not a
correction; technical terms ("error handling") aren't feedback; questions are clarifications.
Calibration: a ~2-week / ~15-session period typically yields ~3–5 strong corrections and ~8–10
preferences. Significantly more → re-check for false positives.

#### 4f. Skill Effectiveness & Convention Coverage
- Which skills were invoked (`stats.skillsUsed`, `/slash` runs included whoever typed them; per skill,
  `stats.skillInvocationModes` splits user, model and harness and `stats.subAgentSkillInvocations`
  counts sub-agent loads), how often; which exist but went unused; work done by hand that a skill covers.
  Cross-check user-mode names against `ls .claude/skills/` — they may include built-in commands.
- **Diagnose every zero-invocation skill — do not just list it.** For each skill that exists,
  never fired in the window, AND whose job the window contains evidence of being done by hand,
  you MUST report a *cause*, not an inventory line. First, for every skill you would call unused or
  retire, see that the zero is real: count the reads of its `SKILL.md` (`skillFiles` in
  `knowledgeUse.homeReads`: `Read` calls, shell reads and `git show` alike, and a read can also be a
  review or an edit), and find out whether sessions of that folder can list it. In one window a skill
  with no load had been read by path in 3 sessions, and 15 skills named in 21 sessions could not load,
  because the step that links them had never run. Then check, in order: (a) does its **name** carry a
  qualifier that reads as "not for you" — a model name, a tool name, a role — and does `stats.models`
  show most sessions outside that qualifier? (b) do its description's trigger phrases match how the user
  actually phrased the work this window? (c) is it blocked, or
  buried under the listing budget (`uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit audit-skills --project "<absolute project root>" --skills-dir "<absolute skill root>"`, run once for each project skill root Phase 2 found, reports that root's total; a relative path resolves inside the plugin, and a run that audits 0 skills measured nothing: report it as not measured)?
  **Worked example: the 2026-08-01 run failed this check.** It noted that one session orchestrated 5
  delegated sessions by hand while `agent-delegate` and `fable-orchestrate` went unused, and concluded
  "the deficit is enforcement, not coverage." The cause stood in its own data: `fable-orchestrate` was
  model-agnostic in content but model-named, and Fable was 36% of the window's model usage, so the
  name said "not for you" to 64% of sessions. The user found it, not the retrospective. An unused skill
  next to manual work is a FINDING with a cause, and "already covered by a skill" is not a conclusion
  until you have checked whether that skill can actually fire.
- For each feedback/mistake: already in `AGENTS.md`? → AI violated an existing rule (needs
  strengthening). In a skill? → skill may not be triggering. In the **auto-memory** (MEMORY.md)?
  → route by audience: a personal/user-specific preference is ALREADY correctly homed (do NOT
  promote it); a team-general rule captured only in memory is a promotion candidate — memory is
  per-machine, so team-relevant guidance must never live only there. Nowhere? → candidate
  rule/learning.

#### 4g. Hypothesis Evidence (report-only)
Read `.ai/improvement-hypotheses.md`: for each `PENDING` hypothesis whose Signal window
overlaps this retrospective period, note observed evidence FOR or AGAINST in the report
(session ids/metrics). Do NOT edit statuses — status changes belong to the `hypothesis-validator`
skill (run by learning-consolidator at the end of its Phase 2 and again in its Phase 6.5); this
section is its evidence feed. If this period's data decisively settles a signal whose window has
elapsed, say so in the ending and make the offer Phase 7 step 4 describes.

#### 4h. Prior-Report Reconciliation (REQUIRED when a prior report exists)
For EACH recommendation in the most recent prior report (every P1–P5 item), classify its
status NOW and produce the report's reconciliation table (finding → status now → check
performed):
- **applied** — cite the rule/skill/file that changed (grep/read it; don't trust memory);
- **superseded** — say by what;
- **still open** — carry it into THIS report's recommendations explicitly instead of
  re-deriving it (still-open P1/P2 items are the top candidates).
Calibration example: the 2026-06-22 report's "What Changed Since the 2026-06-21 Report"
table. Recommendations not applied in-session silently evaporate — this step is what makes
them a lifecycle instead of a wish list.

#### 4i. The Absence Sweep (REQUIRED — the dog that didn't bark)

Everything above this line is built from things that **happened**: errors raised, commands
repeated, files re-read, questions asked. The extractor cannot emit an event for a thing that
never occurred, so the pipeline is structurally blind to absence — and absence is where the
2026-08-01 run lost both of its biggest findings (a skill that never fired, and permission
prompts that never needed to happen). Neither was a hard inference; nothing asked the question.

Before writing the report, answer each explicitly. "Nothing found" is a valid answer; silence
is not:

| Ask | Where to look |
|---|---|
| Which skills never fired while their job was done by hand? | §4f diagnostic — report a *cause*, not a list |
| Which quality gate was never run in a window that shipped code? | `stats.allToolsUsed`, session titles |
| What did the user approve repeatedly that never needed approving? | §4c permission economy |
| Which recommendation from the last report produced no evidence either way? | §4h — that is INCONCLUSIVE, not "applied" |
| What did the user have to ask for that the pipeline should have offered? | Scan user messages for requests that duplicate an existing skill's job |

The last row is the highest-yield and the most uncomfortable: **when the user supplies a finding
the data already contained, that is a pipeline defect, and it belongs in the report as one.**
Both 2026-08-01 misses surfaced that way.

### Phase 5 — Adversarial Self-Check (before writing the report)

Sub-agent output is **untrusted**. Apply BOTH checks; drop anything that fails:

1. **Existence** — every finding must cite a session id present in `aggregate.json`, and every quote must stand in that
   session's text or its sub-agents' (`sub/<id>/`). Write no checker of your own: give each quote its id, eight characters or more, in the same sentence, and run
   `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit cite-check "<draft-path>" --quotes --texts ".ai/tmp/retro/sessions" --project "<absolute project root>"`.
   Drop the finding behind a `changed-quote` line (a sub-agent may have paraphrased or hallucinated it), unless it quotes a file or your own words: then cite the file as `path:line`, or take the marks away. Exit 2, and each quote in the line `not judged, no source in its sentence`, is not checked, never clean: give it its id. Count
   the sessions behind each finding in one scripted pass too, never one agent per quote. A digest can prove that something was said to the user, never its absence: settle "nobody said so" as [references/run-design.md](references/run-design.md) says (Reading transcripts).
2. **Causation / dates / build** — before claiming that a mistake "recurred **despite**" a rule or
   learning, or that a skill fails, verify that its **date predates** the occurrences and, for a
   skill's text, that the build each session ran held it: the transcript's plugin cache path names
   it. Otherwise say "now covered" or "untested on that build", not "the rule failed"; quote both.

3. **Dispatched == returned.** Reconcile every fan-out worker BEFORE writing; one returning after the report is written is dropped in silence. State `dispatched N == returned M + dropped K`.
4. **The report-completeness gate, mechanical, last thing before presenting.** Run `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --report .ai/retrospectives/{date}-retrospective.md` (add `--proposals-only` when Phase 7 registers P1/P2 instead of applying them, and `--journal <path>` for each Workflow journal of the run's fan-outs, or `--no-background-workers` when every worker returned before the report was written):
   0 = no finding in the checks it names, 1 = findings over `sections`/`workers`/`durability`, 2 = could-not-measure. **Never claim completion under anything but 0.** [references/report-gate.md](references/report-gate.md).

### Phase 6 — Generate Report

Use [references/report-template.md](references/report-template.md). Write to
`.ai/retrospectives/{YYYY-MM-DD}-retrospective.md` of the kit project (create the dir there if needed). In a project that consumes the kit, when any finding is owned by an installed kit plugin, alone or with the project, also write `.ai/retrospectives/{YYYY-MM-DD}-kit-report.md` from [references/kit-report.md](references/kit-report.md).

**The report is local scratch (settled 2026-08-07, operator decision; do not re-litigate it per run):**
Phase 0's "Report durability" says why. Do **not** `git add` it, offer to, or call it durable. Put all
that a later run must reconcile against into the **`.ai/ai-changelog.md` entry**, the sole source of
record and what Phase 4h reads next time; the chat summary is no substitute.

**Report rules:**
- Behavioral findings lead; "what we worked on" is context, not a finding.
- Every finding: session id(s) + redacted quote/metric + ≥2 occurrences + whether already captured.
- Every recommendation is specific and actionable ("add rule to AGENTS.md: re-read hot files —
  e.g., frequently-edited prompt templates — immediately before editing" — not "improve editing").
- Prioritized: P1 convention gaps, P2 skill updates, P3 new skills, P4 learnings, P5 workflow. A defect with a known mechanical fix is P1 or P2 work, never a P4 learning.
- **Required section:** include "Sub-Agent Behavioral Findings" (Phase 3b) — the sub-agent error
  taxonomy + any deep-dive findings, or an explicit "sub-agents ran clean" if none. Never omit it.
- **Required section:** "Prior-Report Reconciliation" (Phase 4h) whenever a prior report exists —
  one row per prior recommendation with its status now + the check performed.
- **Required section:** "Pipeline Health" — the fixed small trend table (see the template): sessions
  analyzed, per-window error counts by category (main + sub-agent), learnings intake added/drained
  since the last window, hypotheses opened/validated. Data sources: `aggregate.json`, git history of
  the `.ai/` data files, and
  `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --list-entries --project "<absolute project root>"` for intake counts; its exit 2 (a NOT CHECKED line, a store file or folder it cannot read; an `error:` line, `error: no such file: .ai/learnings.md, and no .ai/learnings/ folder`, no store at all) is a count not known, written "not measured", never 0. One markdown table — not a dashboard, and not a new JSON artifact.
  **Caveat the error counts** — inflated by gates whose known-GOOD state is a non-zero exit (`ruff`
  with findings, `grep` finding nothing); name it beside the number. And when crediting a rule for a
  behaviour change, count **"carried the rule and violated it anyway"** separately (a sub-agent whose
  prompt held the deny-`cd` rule verbatim still issued one) — it separates a reach failure (fix
  routing) from an adherence failure (build a seam).
- **Usage table:** Skill Effectiveness holds the window's usage table. Run the usage sweep ONCE for the window, then the usage table, as [references/kit-usage.md](references/kit-usage.md) prints and explains them, and paste the table there; a sweep or table that fails reads "not measured", never 0.
- **Conditional section:** "Hypothesis Evidence" (4g) — include only when at least one PENDING
  hypothesis's window overlaps the period and the data actually speaks; no forced section.
- **Privacy:** the report contains ONLY synthesized findings + redacted snippets. NEVER
  paste raw transcript dumps or `transcriptPath` values. Before saving, gate the draft with the
  extractor's leak scanner (same code path as the artifact `--self-check`):
  `uv tool run --python "~=3.11" python -B -E "${KIT_CORE_PLUGIN_ROOT}/skills/task-learnings/scripts/extract_sessions.py" --check-file <draft-path>` — exit 3
  means a secret shape or an e-mail address leaked; redact and re-run until it passes. Then two steps by hand, as [references/report-gate.md](references/report-gate.md) says: before the report goes to anybody else read it for people's names, and last delete the extracts.
- Be conservative — 5 high-confidence findings beat 20 speculative ones. 1 occurrence is not a
  pattern.

### Phase 7 — Present Summary & Apply the Default

```
## Session Retrospective: {date_range}
Sessions analyzed: {count}  (deep-dived: {n}, JSON-only: {m})
Sub-agents: {totalAgents} ({agentsWithErrors} with errors, {subDeepDived} deep-dived)

### Top Behavioral Findings
1. {recurring mistake / thrash / friction — with count}
2. …

### Recommended Actions
- [ ] {P1 action}
- [ ] …

Full report: .ai/retrospectives/{date}-retrospective.md; kit report (when written, not sent yet): .ai/retrospectives/{date}-kit-report.md
```

Then COMMIT to the default — do not end on an open ask-menu (the 06-22 retro flagged exactly
that behavior as friction; default approved 2026-07-02, D-3). **The seam:** when the user did not ask for this
retrospective (a hook's line is no ask), or the project's `AGENTS.md` or its override document (`references/project-overrides.md` of Core's `kit-setup` skill) says to keep P1/P2 as proposals, step 1 registers them
instead of applying them and step 4 offers the consolidation; steps 2 and 3 run either way.

1. **Apply the P1/P2 recommendations in-session now** — unless the seam applies: then **register
   them instead**, each named in the changelog entry (unless the project's own rule gives proposals no ledger entry), applying none and leaving their
   application to `learning-consolidator`. Applied, they are visible, reviewable edits (AGENTS.md
   rules, skill updates); the momentum to land them is lost once the session ends.
   **Applied, route them through the same completion gates as feature work** — an `ai-changelog`
   entry, a companion improvement hypothesis, and a regression test for anything mechanical
   (hook/lint/script). Meta-work self-exempts, because applying P1/P2 feels like *finishing the
   retrospective*: the 2026-08-02 session's highest-impact changes (a hook + two always-loaded rules)
   shipped with none of the three until an explicit end-of-session audit caught it.
   **After you correct or apply, comb all papers for what that made stale** (the report, the
   rule text, any page, the records): each old figure, each "not done" sentence. A figure a rule cites
   comes from the final report, not from a draft. One report held 13 wrong or outdated places, several
   made by its own apply step, and one new rule a session count that the verification had corrected.
   **Writing the entry is not landing it** — an uncommitted append is one `git checkout` from invisibility; assert reachability with `check_report.py --check durability`, or with `check_report.py --check durability --proposals-only` when step 1 registered instead (then no hypothesis or regression test is due, since nothing was applied; the entry still is). A run that nobody asked for does not commit: when the uncommitted entry is the only finding, present the report, say that the entry waits for a commit, and do not call the run complete. A project whose own rule gives proposals no ledger entry and commits nothing, or an asked-for run without a yes to Phase 0's commit question, runs `--check sections` and `--check workers` instead, and its report says durability was not checked ([references/report-gate.md](references/report-gate.md)).

2. **Auto-record the P4 items in this run's own store file**, the path `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit learnings-file --topic session-retrospective --project "<absolute project root>"` prints (`--task <slug>` for a run inside a task; its exit 1 or 2 hands out no file: list the P4 items in the report's Priority 4 section as not recorded and say so in your reply), following the `task-learnings` placement
   rules (non-destructive intake; feeds `/lemmi-ai-kit-learning:learning-consolidator`). Behavioral P4s take
   `Category: interaction` under `## Interaction & Workflow Friction` so the consolidator can
   cluster them instead of losing them among codebase pitfalls. **Dedup against that section of every store file first** —
   `task-learnings` Step 0 measures one task's sessions and may already hold the in-task form;
   yours is the CROSS-task claim (say how many sessions and tasks): cite it with `- **Repeats**: <file>: <title>`, never edit another task's file, don't near-duplicate.
   Every entry carries `- **Entity**:` (the learnings-format reference of `task-learnings`, Entity section); after the last append, run usage lessons once, as [references/kit-usage.md](references/kit-usage.md) prints it.
3. **Surface the sibling cadence** (the inverse of this skill's Phase-0 guard): count intake
   entries (`uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --list-entries --project "<absolute project root>"`; its exit 2, with a NOT CHECKED line or, when there is no store at all, an `error:` line, is a count not known: say intake was not counted, never 0)
   and date the last drain by the newest `CONSOLIDATION` entry in `.ai/ai-changelog.md` whose `**Drained:**`
   count is above 0 (one without the line counts as drained); if intake > 0 and it is ≥7 days old, state
   "intake has {N} entries, last drain {D} days ago → run `/lemmi-ai-kit-learning:learning-consolidator`".
4. **If 4g settled a window-elapsed signal,** offer to run `hypothesis-validator` now — under the
   seam, offer `learning-consolidator` instead, whose Phase 2 runs it.
5. Only then offer discussion of findings and the P3/P5 items; when a kit report was written, ask first, once: "Should the report on the kit be sent to its maintainers, and how?" Nothing is sent without a yes, so the default is the summary's "not sent yet".

On autonomous (model-initiated) runs, steps 1–4 under the seam ARE the behavior — no ask-menu.

## Anti-Patterns to Avoid

1. **Substring error matching** — never re-introduce "content contains 'Error:' → error". Errors are
   classified by ORIGIN tool in the extractor; trust `errorTaxonomy`, not raw text scanning.
2. **Relative paths to sub-agents** — always pass the ABSOLUTE `transcriptPath`. A relative path
   fails because the sub-agent's cwd is not guaranteed.
3. **Trusting sub-agent quotes blindly** — verify existence (Phase 5) before quoting in the report.
4. **False causation** — don't claim a rule "failed" if it post-dates the mistakes (Phase 5).
5. **Reading raw `.jsonl`** — never (it is unredacted). Use the extractor; the readable forms are the
   per-session `sessions/<id>.md` AND the emitted sub-agent `sessions/sub/<id>/*.md`.
6. **Over-extraction** — "user asked X, AI did X" is not a finding. Only report actionable patterns.
7. **Single-occurrence "patterns"** — an event is not a pattern; require ≥2 occurrences.
8. **Stale findings** — check the learnings store / `AGENTS.md` before reporting something as new.

## Troubleshooting

- **No sessions for range:** check the session dir exists; timestamps are UTC — widen the range.
- **Self-check failed (exit 3):** a secret shape or an e-mail address reached the output. Do not proceed; inspect the
  reported match and strengthen redaction in the extractor before re-running.
- **`uv run` tries to sync or build project deps:** the call was not the printed form; run the
  extractor exactly as Phase 1 prints it (`uv tool run --python "~=3.11" python -B -E "<script path>"`).
- **Output too large:** narrow the date range, or rely on the aggregate + fewer deep-dives.
- **A deep-dive sub-agent fails:** that session falls back to JSON-only; the run continues.
- **`transcriptsEmitted: 0` for a session:** it had no sub-agents, or none were high-signal (no
  errors and not among the largest). Rely on `subAgentErrorTaxonomy` + the JSON metrics; do NOT read
  raw `.jsonl` to compensate.
