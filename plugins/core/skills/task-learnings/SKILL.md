---
name: task-learnings
user-invocable: false
metadata:
  type: task
description: >
  Extract and record project learnings after task completion. Captures architecture
  decisions, pitfalls, patterns, and convention gaps discovered during implementation.
  Automatically updates the learnings store and relevant project rules. Use at the close of
  every task but a tiny or Small one (code, documentation, a plan, an audit, a report),
  at a stop or hand-off before it (a light stop that a later session will close leaves it to that close), and when the AI
  discovers something non-obvious about the project.
---

# Task Learnings — Extract and Record Project Knowledge

## When This Skill Activates

Run the learnings extraction process when any of these occur:

- At the close of every task but a tiny or Small one (a Small task answers the lesson question on the first page of `post-task-review`), or when a task stops at a gate or a hand-off (a light stop that a later session will close defers the extraction to that close; a finding already settled is still appended now)
- A surprising or non-obvious behavior is discovered in the codebase
- The human corrects the AI's approach or assumption
- An external API or service behaves unexpectedly
- A pattern is discovered that could benefit future tasks
- A convention gap or ambiguity is identified

## Learnings Extraction Process

Follow these steps in order at the close of every task but a tiny or Small one and at each event above:

A run that finds nothing new is a valid result, not a skipped step: say so in one line. When
`post-task-review` runs, its Step 8 is this run. At a stop, a candidate that waits on an answer
is not yet a finding and may wait if the report names it; a finding already settled is appended
now, and Step 5's rule that the append itself is never deferred stands. Once a compaction hits this run, reread this page before continuing.

### Step 0: Measure the Task's Sessions (Core counts by itself, interaction entries gated)

Steps 1–8 extract from **recollection**, which is the weakest available evidence for the agent's
*own* behavior: only findings dramatic enough to notice survive, and no count can be audited
afterwards. This step measures instead, for the one class of finding recollection is worst at —
how the human and the agent actually interacted.

**In Claude Code, Core counts every session by itself, after it ended. This step only adds the task's
name:** at a hand-off, and at the close of a task that has a spec or a hand-off, run the extractor
(items 1 to 5) and usage append (the Counts paragraph after item 5), whatever the gate below decides.
The gate is for the INTERACTION entries (items 6 to 8). A sub-agent runs neither (item 1's note). A Small task that the first page of `post-task-review` closes answers that page's lesson question and runs no Step 0: Core's own count, or the usage sweep of a later retrospective, records its sessions.

**Gate — skip the interaction entries (items 6 to 8) when ALL of these hold** (no digest is read):

- the session ran fewer than ~15 tool calls, AND
- no command or file was visibly worked more than once, AND
- the user did not restate a request or correct you, AND
- you started no sub-agent (native or Workflow-tool), AND
- you are not closing a task whose hand-off lists another session

A session that delegated, or that closes a chain of sessions, never skips: what its sub-agents and
earlier sessions hit is in no count it can see from its own calls.

When the gate holds, say "no interaction signal — no interaction entries", skip items 6 to 8 and go to Step 1; run
items 1 to 5, the counts and item 9 first only where the paragraph above asks for them. A close with no spec and no
hand-off, and a finding mid-task, append no counts: with the gate holding they skip Step 0, and otherwise they
run items 1 to 9. **A clean session is a valid result, not a skipped step.**

> **Do not read the gate off the extractor's first-user-message field.** When a session opens with a
> slash command only, that field comes back **blank** — the command invocation is not captured as a
> user message — so a session that clearly had interaction signal looks like it had none. Judge the
> gate from the conditions above (tool-call count, repeated work, restated requests, sub-agents, the
> chain), not from a summary field that can be empty for a reason unrelated to the session's
> content.

**The measurement** (items 1 to 5 as the first paragraph says; items 6 to 8 unless the gate holds):

1. **Resolve THIS session's id** — on Claude Code print `CLAUDE_CODE_SESSION_ID`; where it is empty, take the id from
   the name of this session's transcript file (`<SESSION-ID>.jsonl`) in the project's folder under `~/.claude/projects/`
   (`projects/` of `CLAUDE_CONFIG_DIR` when that is set), from a task-output path, or from a workflow journal's `sessionId`, and confirm it by the first
   user message the extractor prints. **Never take it from the scratchpad path:** in one harness the folder that holds
   the scratchpad was not the session id, and the extractor, given that folder's name, failed closed
   (`ERROR: no session matching id`, exit 2). Pass that id explicitly; do **not** pass `current`. `current` resolves by
   newest-mtime, and this checkout routinely runs parallel sessions: verified 2026-08-14, **four** transcripts had been
   written within 180s and newest-mtime pointed at an entirely unrelated session. The extractor fails closed (exit 4)
   rather than guess, but the explicit id avoids the ambiguity outright.

   > **If you are a SUB-AGENT, native (Agent tool) or started by the Workflow tool, Step 0 does not
   > apply to you — skip it and say so.** Your transcript sits under the parent's session, whose own
   > Step 0 measures it and whose hand-off or close records its counts: you append none. A native
   > sub-agent shares the parent's project directory and runs under
   > the parent's session, so an id it resolves for itself from a shared path can name the
   > **parent's** session. So the extractor resolves, runs,
   > **exits 0**, and writes a well-formed digest of the *orchestrator's* transcript: measured,
   > `first user message` came back as the orchestrator's takeover brief and the counts (10
   > user-channel records, 1 error class, 3 sub-agents) all described the parent. Nothing fails —
   > the self-check passes and step 3's verification passes, because the digest is genuinely valid
   > for the session it measured.
   >
   > Writing `interaction` entries from those numbers puts **another session's behaviour** into a
   > tracked shared file under your own attribution. Fall through to the "measurement failed" path
   > and return `Step 0 not run: sub-agent shares the parent's session id`. The orchestrator writes
   > its sub-agents' interaction lessons from its own digest's **sub-agent block** (item 6), where
   > their errors are counted, attributed to them; a return's account of its errors is a claim.

   > **A repetition signal that names a MANDATED preflight is compliance, not thrash.** The
   > extractor reports repeated commands by their text and is explicitly content-blind, so a rule
   > the session was obeying and a genuine retry loop are indistinguishable in its output.
   > Measured: four identical usage-window status checks were flagged as the session's only
   > repetition signal — they were the preflight a governing skill *requires* before each dispatch
   > decision. Reading the signal without that context converts a followed rule into a finding
   > against the session. When a repeated command is mandated, record it as compliance and name
   > the rule that mandates it; the repeated-command list is evidence to interpret, not a defect list.

2. **Run the extractor from the project root, scoped by session id** (`${CLAUDE_PLUGIN_ROOT}` is Core's installed folder, two levels above the folder of this skill's `SKILL.md`; where the shell does not know the name, write the path itself):

   ```bash
   uv tool run --python "~=3.11" python -B -E "${CLAUDE_PLUGIN_ROOT}/skills/task-learnings/scripts/extract_sessions.py" \
     .ai/tmp/task-learnings/<SESSION-ID>/ --session <SESSION-ID> \
     [--sessions-from <HAND-OFF>] --digest --self-check
   ```

   **At a hand-off, leave out the part in square brackets:** the run measures this session and its
   sub-agents, and the note's `Lessons:` line then says what you appended (Step 5, item 5).
   **At the task's close, fill it with the hand-off you received**, and give `--sessions-from`
   once for each note of this task you received (a predecessor's, a peer's return): one task
   digest then covers every session those notes list on their `Sessions:` line, this one, and
   every sub-agent each started, and nothing of a task that ran beside it. A close with no
   hand-off received leaves it out. **A note with no `Sessions:` line** (one written to the
   hand-off contract before v3, or with no contract label) cannot name its chain: leave the part
   out for it (with no other note, this session is measured alone), and say in your report that
   the chain's earlier sessions were not measured.

   **The output dir is scoped BY SESSION ID, and that is load-bearing — do not collapse it back to `.ai/tmp/task-learnings/`.**
   The extractor clears stale transcripts under its own output dir, so a fixed shared path makes this mandatory step
   **self-colliding by construction** in a checkout that routinely runs parallel sessions. Measured: one run printed
   `Clearing 1 stale transcript file(s) from a previous run` — deleting another session's transcripts — and ~7 minutes
   later a second session replaced `interaction-digest.md` wholesale (109 tool calls, one session, replaced by 187 tool
   calls from another on a different branch). The clobber is silent and bidirectional: the "Clearing ..." line reads as
   routine progress and the replaced digest carries no marker. The danger is specific — step 6's rule 3 requires every
   count you write to be locatable in the digest, so a session re-reading it to confirm a figure can read
   **another session's numbers and attribute them to itself**. The session id is already mandatory above (item 1), so
   scoping costs nothing. A task digest goes there too: the folder is the running session's, never one per task. And
   **never `.ai/tmp/retro/`**, which a running retrospective owns.

3. **Verify the pick before trusting the digest.** A one-session run prints the resolved id and the session's
   `first user message` on stderr. If that message is not one YOU received, you measured someone else's session — stop
   and re-run with the correct id. A task digest's header names the task (from the hand-off's `Task:` line) and every id
   it was given: check both against the notes you received. When the first message prints empty, search the transcripts
   for a string only this session produced, such as the id of a commit it made, and never for the prompt's path: a
   peer's transcript held that path too, and the peer was measured instead.

4. **Exit codes:** `0` digest written · `1` the session dir could not be derived (the working directory is not the
   project root: pass the session dir as the first argument) · `4` ambiguous `current` (re-run with the explicit id) ·
   `3` leak gate tripped and the digest was deleted → write **no** interaction entries · `5` a listed session could not
   be measured (no transcript in this project's session folder, unreadable, or a processing error): the digest is kept
   and covers the others; write **nothing** about the unmeasured ids, and name each in your report · `2` usage error, a
   hand-off with no `Sessions:` line (run again without the bracketed part), or the session had no analyzable content;
   "no session matching id" after the shell moved into a repository below the launch folder: pass the folder that holds
   `<SESSION-ID>.jsonl`, under the `projects/` that item 1 names, as the first argument.

5. **Any failure falls through to Steps 1–8.** A measurement failure must never block the
   learnings append — but do **not** write interaction entries from recollection to compensate.
   State that the measurement failed and move on.

   **Counts — usage append, where the first paragraph asks for it, whatever the gate decided.** The
   extractor's `aggregate.json` (in `.ai/tmp/task-learnings/<SESSION-ID>/` under the kit project the extractor names on stderr as `kit project: <path>`, else under the project root) holds
   what its measured sessions used: kit skills and commands, Claude Code tools, shell programs. One run
   of the command below records them in the project's usage ledger, which git ignores: at a close the
   sessions are this one and those the received hand-offs list, at a hand-off this one alone. A
   sub-agent and a run at neither a hand-off nor a close append no counts: the session's own hand-off
   or close covers it. Take the task's slug from the hand-off's `Task:` line when that value is a slug,
   else from the task's document; a run with no slug appends nothing and says so.

   - Run it only after item 3 confirmed the pick (counts of another session's transcript would land
     under your slug) and only when item 2's extractor exited **0, 3 or 5** (the code of the last run, after any re-run item 4 asks for). Exit 5 counts, whatever its
     stderr says: a listed session was not measured, the aggregate still names it under `unmeasured`, and
     the command records it as not measured. Item 4's "write nothing about them" binds the interaction
     entries, not this command. Exit 3 deleted the digest and kept the aggregate.
   - After any other code the run wrote no aggregate, and an `aggregate.json` in that folder is an older
     run's: print "usage not recorded" with the code, and append nothing.

   ```bash
   uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit usage append --aggregate "<absolute aggregate file>" --project "<absolute project root>" --slug <slug> --event close
   ```

   `--aggregate` takes the absolute path of that `aggregate.json`. `--event close` is for the task's close;
   at a hand-off give `--event handoff`. The command exits 0 even when it wrote nothing, and prints why
   ("usage not recorded: <reason>") or how many sessions it appended, found already recorded (a close's
   newer record supersedes a hand-off's, so a session counts once for its slug) and could not measure:
   put that line in your report. Its failure never stops this step: run it as its own command, never
   joined to another with &&, and go on whatever it prints (to item 6, or to item 9 and then Step 1 when the gate held).

6. **Read `.ai/tmp/task-learnings/<SESSION-ID>/interaction-digest.md`** (under the kit project the extractor named, else the project root) and derive candidates from it.
   A task digest opens with the task, its ids, the totals across the measured sessions and the
   unmeasured ids, then gives each session a section of what a one-session digest holds:
   - *counted repetition signals* — already filtered to the re-read threshold (default 6, tunable
     via `--rereads-min`; the digest records why 3 is compliance rather than thrash);
   - *agent error classes with ≥2 occurrences* — decompose before calling any of it agent quality;
     the classifier is content-blind and the digest says so;
   - *the sub-agent block* — what the session's sub-agents (native and Workflow) hit: how many ran
     and failed, each class with ≥2 occurrences with up to two redacted samples, and `environment`
     refusals by shape (the harness or a hook refused or stopped a call: a rule to give a home,
     not agent quality).
     It is the source of your sub-agents' lessons, which you write, attributed;
   - *Knowledge use* — home reads by kind (README, skill, rule) beside the tool calls, and each rule's count of the project's forbidden commands, main thread and sub-agents apart;
   - *the user-message sequence* — read it for **re-asks**: the same request restated because the
     first attempt did not land. Paraphrase counts. There is deliberately no detector here, so
     this is a read, not a lookup.

7. **Write at most 2 entries**, `Category: interaction`, under `## Interaction & Workflow
   Friction`, following Steps 4–5. Every count and quote **must be locatable in the digest** — if
   it is not there, discard the claim rather than softening it.

8. **Describe the signal; do not paste the transcript.** The digest lives in gitignored
   `.ai/tmp/`, but the learnings store is **tracked and shared**, and the extractor masks secrets and
   e-mail addresses **by their shape: names and free text stay**. So an entry must characterise what was
   measured rather than quote it at length: **no verbatim user quote longer than ~15 words**, no
   transcript path, and nothing whose safety depends on redaction that was never written to catch
   it. "The same request was restated twice before it landed" is the finding; the user's two
   messages are the evidence, and they go with the digest. A scan of these outputs for a leaked
   session id finds this session's own id in every path it prints, because the id names the output
   folder: match ids in file content, not in printed paths, and plant a synthetic id in content
   first, so a scan that cannot see one is caught.

9. **Last, whatever the gate decided: delete the folder that item 2 made, `.ai/tmp/task-learnings/<SESSION-ID>/`**, once the counts are appended and each number of an entry was found in the digest. It holds this session's own words, and nobody reads it again.

**Division of labor — do not duplicate `session-retrospective`:**

| Step 0 (here) | `session-retrospective` |
|---|---|
| ONE task: this session at a hand-off, its whole chain at the close | ~14-day window, ~weekly cadence |
| ≥2 occurrences **within this task's sessions** | ≥2 occurrences **across sessions** of any task |
| ≤2 entries into the tracked store | full report, gitignored |

Report only what this task's sessions prove. A pattern you suspect spans tasks belongs to the
retrospective — leave it there rather than guessing at cross-task frequency.

### Step 1: Review the Task

Recollection is the right tool for the rest — codebase findings live in the diff, not in the
transcript. Keep it to that: anything about *how the work was conducted*, your sub-agents' work
included, comes from Step 0's digest, where it is counted, or it does not get written.

Look back at all changes made during the task:

- What files were created, modified, or deleted?
- What problems were encountered and how were they solved?
- Did the human provide any corrections or redirections?
- Were there any surprises in how the codebase behaved?
- Did any external service behave unexpectedly?
- What lesson drafts did your workers leave in their reports? Before you say that all were read, run
  `command grep -rlE '^#+ .*[Ll]esson draft' <reports>`, then look in every report for a draft with no heading: at the
  end of each one it does not list, outside the section of each one it lists, and in the file that a report only points to. When a script extracts the sections,
  compare its list with grep's: a quoted code fence hid 1 section in 110 files from one.

### Step 2: Identify Findings

For each potential finding, capture:

- **What happened**: The specific observation or discovery
- **Why it matters**: How it affects future work
- **What to do differently**: Actionable guidance for next time

### Step 3: Classify Each Finding

Use this decision tree to determine if a finding is project-level (worth recording) or task-specific (discard):

```
Is this finding specific to one file/function with no broader lesson?
  └─ YES → task-specific → discard
  └─ NO ↓

Would this help in a future task in a different feature?
  └─ YES → project-level → record it
  └─ NO ↓

Did the human correct the AI's approach or assumption?
  └─ YES → project-level → record it
  └─ NO ↓

Was an external API or service behavior surprising?
  └─ YES → project-level → record it
  └─ NO → task-specific → discard
```

### Step 4: Categorize Project-Level Findings

Assign each project-level finding to exactly one of the **canonical categories** defined in
[references/learnings-format.md](references/learnings-format.md) (§ Canonical Categories). That
reference is the single source of truth for the category set AND the entry format — shared with
`learning-consolidator`. Do not invent new categories or section names.

Then fill the **routing fields** (§ Routing Fields in the same reference) — you are the cheapest
classifier, at the moment of discovery:

- `Home:` — where this should live when drained. **Work-lane rule:** if the finding is a defect
  to fix or a code/pipeline change (WORK, not knowledge), set `Home: tasks:<tasks/FILE.md>` and
  create/name that task doc in the same step — learnings hold knowledge, task files hold work. Where the line
  `Tasks:` names a tracker, write no file: `tasks:<its key there>`, or `tasks:not filed` for a task you only print.
  **Memory rule:** a project lesson goes to the learnings store, never to your private memory alone:
  memory stays on one operator's machine, where no drain reads it and no teammate's session sees
  it. `Home: memory` is only for a pointer or an operator's preference, never a project lesson.
- `Enforce-via:` — a machine's check comes before any text: look whether the project's linter, type
  check or a test can catch it. Write `lint`, `test`, `template` or `script`, with the rule and the
  file; `prose` is for what none of them can hold.
- `Verify-at:` — one live path/symbol anchoring the claim (write the CURRENT branch's name for it).
- `Scope:` — `durable` unless the finding is tied to a branch, freeze, or in-flight refactor —
  then say which (`branch:<name>` / `until:<event>`). What a tool, service or client from outside
  did is never `durable`: `until:next use`, with the version you saw and, in Impact, what to try then.

These are hints for the consolidator's gate, not decisions — when unsure, leave a field out
rather than guessing.

#### Extract by COST, not by how interesting it was

Extraction is driven by narrative salience, and that systematically inverts its value. One
303-session window, each error class beside the entries written about it
([the table](references/learnings-format.md#errors-beside-the-entries-they-got)):

**The two most frequent failures produced 2 and 0 entries; the rarest produced 26.** The cause is
that a confidently-wrong instrument is a *story* — surprising, diagnosable, worth writing up — while
a guard denial is not: the tool says no, you retry correctly, nothing "happened". So the buffer
records what was interesting rather than what was expensive.

Two consequences for this step:

- **Before writing an entry, ask "how often did this cost me something today?" and write that number
  in.** A thing that happened 40 times and cost a round-trip each is worth more than a one-off you
  found fascinating. If it recurred, say how many times — a count is what lets the consolidator
  choose a seam over a sentence.
- **This is also why `Enforce-via: prose` is over-used.** In the same window the buffer's field
  distribution was **prose 67% against seam 5%**, in a window where *every class with a mechanical
  seam was caught every time and every class governed only by prose recurred* — the third
  consecutive window with that result. A narratively-interesting one-off naturally yields "remember
  to X"; a 359-occurrence mechanical failure would yield a seam, and those are the ones not being
  written up at all. If a finding recurred more than a handful of times, `prose` is very likely the
  wrong answer, and the entry should name the seam that would have caught it even if that seam does
  not exist yet.

**A defect with a known mechanical fix must not be filed as a learning at all.** File it as work, from
`.ai/templates/task.md` (none there: the headings Problem, Wanted outcome, How to see it); where the line
`Tasks:` in the project's AGENTS.md names a tracker, print it in the closing message instead, ready to paste
and marked "not filed", and post nothing. A learning is for knowledge;
a known fix is a task. One measured case: a gate defect was written up as a learning *and* recorded in the
changelog as completed, the fix never landed, and fifteen days later the same defect blocked the pipeline again.

### Step 5: Write Entries to the Learnings Store

1. **Dedup check first** — scan the whole store in its order (titles + findings), under the kit project the
   extractor or item 2's command names on stderr (`kit project: <path>`), else the project root: the legacy buffer
   `.ai/learnings.md`, then each `*.md` at the top of `.ai/learnings/` but `README.md`, by path. Skip a
   finding already promoted to its home (grep the Step 6 targets for the key terms). Extend only an
   entry this session wrote: no session edits another task's file, so a finding another entry records
   becomes your own entry with the field `- **Repeats**: <file>: <title>`.
2. **Ask for your file once, at your first entry, and write only to the path it prints**, never to the legacy
   buffer: `uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit learnings-file --task <slug> --project "<absolute project root>"`
   (`--topic <topic>` for a session with no task; § The Store in learnings-format.md). Keep the path: asked
   again, it hands out a part file once your file holds anything uncommitted, and a file it has just created
   is untracked, so that holds from the start. A new file is empty, so write the `## <Category>` header first
   (canonical headers are listed in learnings-format.md), then the entry; a later entry goes under its
   matching header, created if absent. NEVER append at the file end or under whatever section happens to be
   last — a chronological catch-all misleads the consolidator's clustering. A commit of your lessons names
   only your path. Exit 1 or 2 gives you no file: report each lesson in your hand-off (item 5) or close
   report, never drop it. Never park a lesson in a task folder, where it never reaches the consolidator (82
   of 91 lessons that task folders kept over one retrospective window had no title match in the buffer, an
   upper bound, since a reworded copy would not match). The drain guard reads only a shell command's text: a command
   that writes any file and names the buffer or a store file is refused, even when it writes another file. Read with
   the Read tool or plain `grep`, write with Edit, call it "the learnings buffer" in other files' text, and never
   route around a refusal.
3. **Verify placement structurally — not by eyeballing — and run the lint: it is REQUIRED,
   not optional.** The new `### [YYYY-MM-DD] title` block must sit between its section's `##`
   header and the next `## ` header. Then run, and read the verdict:

   ```bash
   uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings "<the file you wrote>" --project "<absolute project root>"
   ```

   It validates section placement, entry format, and category slugs, and checks each Entity id against the registry: an unknown or malformed id is reported as a note and never blocks, so the entry stays as written (`--project` takes the absolute project root: a relative path resolves inside the plugin, so the lint exits 2 for a store that exists). **This call was labelled
   "optional" once, and that is exactly how three malformed entries reached the buffer**: each was
   missing **all four** required fields, and nothing at append time looked wrong. If the lint reports findings on YOUR entries, fix them before finishing; findings on
   other sessions' entries are theirs — report, do not edit.

   > **The failure mode has a specific cause: this file's format is NOT the auto-memory format.**
   > A learnings entry uses `- **Context**:` / `- **Finding**:` / `- **Impact**:` /
   > `- **Category**:` as list items. The memory files under `~/.claude/.../memory/` use
   > `**Category:** x` plus `**Why:**` and `**How to apply:**` as paragraphs — a similar-looking
   > contract with different field names and different punctuation (colon INSIDE the bold, not
   > after it). Writing one shape into the other passes every eyeball check and fails the lint.
   > If you have written to memory in this session, re-read the field list above before appending.

   **Then record the entry's entities, whether or not Step 0 appended counts** (a run that appended no
   entry skips this). Run it as its own command, after the lint:

   ```bash
   uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit usage lessons --project "<absolute project root>"
   ```

   It writes a lesson record, with the entry's task slug and Entity ids, for each entry of the store the
   ledger does not hold yet; the ledger keeps them after the consolidator drains the store. It exits 0
   when it wrote nothing and prints why. Its failure never stops the step.
4. **Buffer-pressure check (REQUIRED, mechanical):** the same lint with `--list-entries`
   (`uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --list-entries --project "<absolute project root>"`)
   prints the store's entry count; there is no `list` mode. An exit 2 (a NOT CHECKED line names the part of the store
   it could not read; an `error:` line, `error: no such file: .ai/learnings.md, and no .ai/learnings/ folder`, says
   there is no store at all) leaves the count unknown, never 0 nor the number printed: surface the line below with
   `unknown` for `{N}`. If the store holds **> 25 entries** OR the last drain is **≥ 7 days old** (the newest `CONSOLIDATION`
   entry in that kit project's `.ai/ai-changelog.md` whose `- **Drained:** N entries` line has N above 0; one without the line counts
   as drained), you MUST surface one line in your user-facing output: `intake at {N} entries, last drain {D} days ago →
   run /lemmi-ai-kit-learning:learning-consolidator`. When your list of skills does not hold that skill, its plugin is off or not installed: end the
   line with `(install the plugin lemmi-ai-kit-learning@lemmi)` and go on. Never refuse or defer the append itself (a lost learning is worse
   than a fat store) — up to 100 entries the surfaced line is the enforcement. This is the capture-side twin of the consolidator's
   cadence guard; the 06-23→07-16 lapse grew the buffer to 115 entries because nothing at append time said so.
   **Above 100 entries (a starting value) ask as well, once:** one store went from 38 entries to 360 as 13 sessions in
   14 days printed the line, none starting a drain, since a drain waits for the operator's yes: the one plan
   written was never approved, and no session had asked in a question dialog. The session that talks to the operator puts
   the drain to them as a decision, naming its cost in the sessions' hours and in minutes of the operator's own (from the last
   drain, else called a guess), and records the answer under its date in the same `.ai/ai-changelog.md`: a
   `CONSOLIDATION` entry with `- **Drained:** 0 entries`, which no reader takes for a drain. While the answer there is under
   7 days old, show the line but skip the question; a sub-agent or a headless run only prints it. A plan that waited
   for approval is stale once the intake has grown: draw up a new one for the next drain.
   At the close say too, whether or not that line is due, how many of the store's lessons no commit holds
   ([§ The Store](references/learnings-format.md#the-store), Committing).
5. **At a hand-off, the note's `Lessons:` line (hand-off contract v3) says what this session did
   with its lessons**, in one of three forms:
   - `[YYYY-MM-DD] title; [YYYY-MM-DD] title` — the entries this session appended, each copied
     from its heading in your store file without the `### `;
   - `none` — the run found nothing new;
   - `not run - <reason>` — nothing was appended: the step did not run, `learnings-file` refused (item 2),
     or your brief bars the store and names another writer (`not run - drafted for <writer>`), and then
     each drafted entry stays in the note's Status, marked Not done.

   **The receiver transcribes.** A session that receives a note whose drafts were left for it
   writes them to its own file as this step does (dedup first) and lists their titles in its own `Lessons:`
   line, or in its report at the close: a draft no receiver appends is lost with the note.

Entry format (field rules, canonical slugs, and good/bad examples:
[references/learnings-format.md](references/learnings-format.md)). Written for a task that has a
slug, the entry's Context names that slug exactly as its hand-off's `Task:` line spells it:

```markdown
### [YYYY-MM-DD] Short descriptive title
- **Context**: What task or situation triggered this
- **Finding**: The specific insight discovered
- **Impact**: What to do differently going forward
- **Category**: <one of the canonical slugs>
- **Entity**: <the ids of what was in use or at fault, the cause first, or none>
```

`Entity` names what the lesson is about, so the usage table can join it to its task: the first id is the
cause, and each id is a kit id looked up in the registry, a Claude Code tool as `cc:<Tool>`, or, for a
skill the registry does not list, its name; `none` is allowed. The Context keeps the task slug. See
[references/learnings-format.md](references/learnings-format.md) for the forms, the lookup and detailed
format rules and examples.

### Step 6: Update Rules If Needed

If a finding reveals a gap in existing project rules:

| What Changed | Where to Update | How |
|-------------|-----------------|-----|
| Something a linter, a type check or a test can catch | That check, before any row below | Switch it on where your task may; else name it in the entry |
| New anti-pattern discovered | `AGENTS.md` "Do not" section | Append a new bullet |
| Convention ambiguity resolved | Relevant project rule files (`.claude/skills/`, AGENTS.md, or equivalent) | Add clarification |
| Skill instructions were insufficient | Relevant skill (project-local; kit skills are plugin-managed — record an entry in your Step 5 file, and the next drain proposes it to the kit) | Extend instructions |
| New coding pattern to enforce | `AGENTS.md` conventions section | Append to relevant subsection |
| Gotcha scoped to ONE folder (a module or feature) | `.claude/rules/<area>.md` with `paths` matching the folder when only Claude Code sessions need it, else the folder's own `README.md` or a nested `AGENTS.md`, because Codex never reads `.claude/rules/` — not the global rules | For a rule, list the files its `paths` match with `git ls-files -- ':(glob)<pattern>'` and fix paths that match none before writing it; for a README, add a concise bullet in its conventions/gotchas section, creating the README if absent. A gotcha that only binds inside one folder belongs where that folder's next session will meet it, not in a file everyone loads |
| A trap of this project's computers: a command does something else than its reader expects | `.ai/host-rules.md`, or the host-rules file that the project's AGENTS.md names | Add an entry in the form that page shows, with the day and the system it was tried on |
| Invariant a future edit could silently break | Co-located code comment at the exact site | Add a short comment stating the constraint the code can't show |

**Rules for updating rules:**
- Always explain the rationale in the learnings entry first
- Only add to rules — never modify or remove existing rules without human approval
- When the project's `AGENTS.md` or its override document (`references/project-overrides.md` in the `kit-setup` skill) says AI infrastructure files are not edited without review, edit none: give the entry the `Home` form for that file (`agents-rule` for AGENTS.md) and the file in `Verify-at`, and leave the change to `learning-consolidator`
- When the brief or the routine that runs this skill names another writer for rule changes, edit no rule file: draft each convention gap in your return, name that writer and list it as not done (Step 5's `not run - drafted for <writer>` is the same rule for entries)
- Keep additions concise and consistent with the surrounding style
- If unsure whether something belongs in rules, record it in learnings only

### Step 7: Changelog Entry (if rules were updated)

If Step 6 modified any AI infrastructure files (AGENTS.md rules, skill instructions, conventions),
read the `ai-changelog` skill and append the appropriate changelog entry
(e.g., `RULE-ADDED`, `CONV-MODIFIED`, `SKILL-MODIFIED`) to `.ai/ai-changelog.md`.

### Step 8: Improvement Hypothesis (if changelog entry was written)

After writing a changelog entry in Step 7, read the `ai-improvement-tracker` skill
and evaluate whether the change warrants a testable improvement hypothesis.

## Quality Gates

A good learnings entry:
- Has a specific, descriptive title (not "miscellaneous finding")
- Includes concrete context (what task, what file, what happened)
- States an actionable impact (what to do differently)
- Does not duplicate information already in AGENTS.md or existing rules
- Is scannable — no narrative prose, use structured fields

A bad learnings entry:
- Is vague ("we learned something about testing")
- Has no actionable impact ("X is interesting")
- Duplicates an existing convention without adding new insight
- Is too granular ("line 42 of file X had a typo")
