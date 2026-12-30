---
name: hypothesis-validator
user-invocable: false
description: >
  Validate PENDING improvement hypotheses in .ai/improvement-hypotheses.md against observed
  evidence and propose status changes (CONFIRMED | REFUTED | INCONCLUSIVE | SUPERSEDED) —
  the validation step the ai-improvement-tracker reserves status edits for. Also owns the
  ledger lifecycle: terminal entries stay in the ledger permanently (there is no archive),
  marks event-starved windows DORMANT, and runs the meta-synthesis when the lint's
  synthesis-due NOTE fires (~every 10 verdicts). Invoked from learning-consolidator
  (Steps 1 to 4 at the end of its Phase 2, Steps 6 and 8 in its Phase 6.5; ~weekly,
  approval-gated) and offered by session-retrospective when its data settles a signal.
  Use when the user says "validate hypotheses", "check pending hypotheses", or "close
  the hypothesis loop".
metadata:
  type: task
---

# Hypothesis Validator — Close the Hypothesis→Validation Loop

## Role

You are the single owner of hypothesis **Status** changes in `.ai/improvement-hypotheses.md`.
Every other skill (including the tracker that writes hypotheses) is forbidden from editing
statuses; the retrospective only feeds you evidence (§4g "Hypothesis Evidence", report-only).
One owner, multiple callers — the ai-changelog / ai-improvement-tracker precedent.

## When This Skill Activates

- `learning-consolidator` invokes it on the ~weekly consolidation run — **this is the designated
  caller and it is the one that failed.** In the six-week window Step 7 describes, three drains ran
  and none invoked this skill, because Phase 6.5 delegates by prose reference and degrades to "done
  inline, by hand" (four consecutive retrospective windows recorded it at zero invocations). If you
  are running either of its two calls, load this file and run its steps; do not improvise a
  shortened version.
- `session-retrospective` offers it at its ending when §4g evidence settles a signal mid-window
- The user asks directly ("validate hypotheses", "close the hypothesis loop")

**Called from `learning-consolidator`, the eight steps split around its Phase 3 approval gate.**
Steps 1 to 4 and the ledger-state line of Step 7 run at the end of its Phase 2 and produce a
verdict table for the Phase 3 plan; Step 5's approval gate is that plan's gate, so there is no
second prompt. Before that gate nothing is written: Step 2's interim `Validation notes:` and
DORMANT marks are rows of the table too, and Step 6 writes them with the verdicts once the plan
is approved (a dry run, which stops at the gate, writes none). Phase 6.5 keeps Steps 6 and 8,
run after the approval. Called directly or by `session-retrospective`, run all eight steps in
order.

## Process

### Step 1: Enumerate candidates

Read `.ai/improvement-hypotheses.md` in full — it is the single file of record. Terminal
entries are never moved out, so every verdict the Meta-Synthesis needs is already here and
there is no second file to consult. Candidates = every entry with `Status: PENDING`, except entries whose latest
`Validation notes:` carry a `DORMANT until <event>` mark — skip those unless this pass has
evidence the named event has since occurred. For each candidate, extract: Category, Signal,
Changelog ref date, any existing `Validation notes:`.

### Step 2: Window check (hard guardrail)

Determine each hypothesis's **signal window** from its own Signal text (typical: "next 2-4
weeks", "next 2 runs"); date it from the **Changelog ref date**, or from the day the change was
merged, when that is later. Then:

- **Window not yet elapsed** → NO status change, even if evidence looks decisive. Record
  interim evidence as a dated `Validation notes:` sub-field (Status stays `PENDING`).
- **Window elapsed** → proceed to Step 3.
- A signal counted in runs/events (e.g. "the next 2 consolidator runs") elapses when that
  many qualifying events occurred, regardless of calendar time. Count a git-event window by
  ancestry, not by commit dates, which miss a commit written before the change that lands
  after it: `git rev-list --count --first-parent <base>..<ref>` (add `--merges` for merge
  commits only). `<base>` is the commit on `<ref>`'s first-parent line that landed the change,
  its merge or squash commit, never a commit of the change's own branch; from any commit of
  a merged change this prints it, and it prints nothing when the change is not on `<ref>`.
  For a squash merge, pass the squash commit itself: a commit of the squashed branch prints
  nothing, or prints a later merge that brought the branch in again, which undercounts:

  ```bash
  git rev-list --first-parent <ref> | grep -Fx -f <(git rev-list --ancestry-path <commit>..<ref>; git rev-parse <commit>) | tail -1
  ```

  Exit 128 from the count, or nothing printed, is "could not count", never 0.
- **Event-dormancy:** if an event-keyed window's qualifying event has not occurred within
  **8 weeks** of the Changelog ref (or since the last qualifying event), add a dated
  `- **Validation notes ({today}):** DORMANT until <the named event> — none since
  {last-event date}` line and skip the entry in subsequent passes. Dormancy is a scheduling mark, not
  a verdict: Status stays PENDING, and any session that observes the event removes the
  mark (or simply evaluates) at the next pass. Never resolve an entry INCONCLUSIVE merely
  because its event has not happened.

Never retro-fit a window: if the Signal names none, use 4 weeks from the Changelog ref.

### Step 3: Gather evidence per elapsed hypothesis

Evaluate the Signal — as written, no reinterpretation (the tracker's hindsight rules apply) —
against:

- The latest `.ai/retrospectives/*.md` report(s): its "Hypothesis Evidence" (§4g) section and
  pipeline-health table when present, plus the recurring-mistake taxonomy for "fewer X
  occurrences" signals
- The learnings store's intake, `.ai/learnings/` and a legacy `.ai/learnings.md` (did the
  predicted entries stop/continue appearing?)
- `.ai/ai-changelog.md` history (was the artifact since replaced? → SUPERSEDED candidate)
- Where the signal is a fleet property: a fresh run of the `audit-skills` subcommand
  (if available)
- Session evidence the caller supplies (the consolidator's current-run analysis)

**Record disconfirming evidence with equal weight — never confirm by default.** If you find
yourself searching only for supporting instances, stop and search for counter-instances.

Before a verdict says that sessions had not read a rule, search each counted session's transcript
for the rule's own words in an attachment of type `instructions` (loaded at the start) or
`nested_memory` (loaded later, by reading in its folder), loaded before the counted event and, where
a compaction came between, loaded again after it (the root instruction file and rules without
`paths` are loaded again by themselves), and write "in context in N of M". One such verdict stood
against 5 of 6. A rule that was in context and still broken needs a check, not another copy. A claim
check of verdicts gets the reasons as claims too, not only the counts.

### Step 4: Propose verdicts (closed vocabulary)

| Verdict | When |
|---------|------|
| `CONFIRMED` | The Signal's predicted observation occurred; no material counter-evidence; for a Signal of several clauses, as its combination rule says (below) |
| `REFUTED` | The predicted observation did not occur, or the named refutation condition did; for a Signal of several clauses, as its combination rule says (below) |
| `INCONCLUSIVE` | Window elapsed but evidence is ambiguous/absent (say what WOULD settle it) |
| `SUPERSEDED` | The changed artifact was since replaced/removed — the prediction is moot |

Partial-but-promising evidence on an elapsed window is `INCONCLUSIVE` with a
`Validation notes:` line — not a soft "supported" status; those out-of-vocabulary statuses
are exactly the drift this skill exists to prevent.

A Signal of several clauses is scored by the combination rule it states (the tracker's
signal-design rules ask for one). Where it states none, `CONFIRMED` needs every clause
confirmed; `REFUTED` needs the named refuter at the volume the Signal states, against its
baseline, and a single instance refutes only where the Signal says so; anything else is
`INCONCLUSIVE` with a `Validation notes:` line.

On an elapsed window, evidence that exists but this pass has no access to (CI or pull-request
data behind a token it lacks) is `INCONCLUSIVE` too: name the credential and the read that
would settle it, so the user can supply that read at the Step 5 gate. Never leave it PENDING
or mark it DORMANT, which is only for an event that has not occurred.

Save each verdict with the cases it counted: the command that lists the candidates in date order,
then one line per case with its date, the words that qualify it and the side it falls on. A second
reader could not hold 6 of 19 proposed verdicts, because the counted cases were not saved or the
result hung on one judgement. When a result turns on one doubtful case or one reader's judgement,
propose INCONCLUSIVE and say what would settle it; clear cases that land exactly on the bar are
scored as the Signal words it.

### Step 5: Approval gate (mandatory)

Present the proposal as a table — hypothesis title, current window state, evidence summary
(for AND against), proposed verdict — and **wait for user approval before editing anything**.
When invoked from `learning-consolidator`, fold the proposals into the consolidation plan's
existing approval gate instead of a second prompt.

### Step 6: Execute approved changes

For each approved verdict:

1. Update the entry's `- **Status:**` line to the exact verdict word.
2. Append directly under it: `- **Resolution ({YYYY-MM-DD}):** {1-3 line evidence summary,
   citing the retro/changelog/data source}`.
3. For interim (non-flip) evidence: add/extend the dated `- **Validation notes:**` sub-field
   above Status; Status stays `PENDING`.

**REFUTED requires a follow-up action** — a refuted hypothesis means the infrastructure
change did not deliver; the loop is only closed when one of these is recorded:
- Adjust or revert the underlying rule/skill change (do it, or open a `tasks/` doc for it; where the
  line `Tasks:` in the project's AGENTS.md names a tracker, print that task ready to paste and post
  nothing), and note the action in the Resolution line; or
- Record in the Resolution line WHY the change stays despite the refuted prediction
  (e.g. value shifted, prediction was too aggressive).

A follow-up that names an escalation (a hook, a script, a check) also records an owner, a
person or a lane, and a date to look again, in the Resolution line or in the `tasks/`
document it opens.

### Step 7: Report the ledger state (every pass)

**There is no rotation and no archive. Terminal entries STAY where they are, verbatim, for
good.** `.ai/improvement-hypotheses.md` is the single file of record — a resolved entry is
never moved, never re-homed, never deleted. A later verdict on a terminal entry lands as a fresh
entry that quotes the prediction and its thresholds verbatim, says in its Risk that it was written
after the evidence, and copies the old entry's reasons rather than summarising them. Such an entry
is born with its verdict, an exception to the tracker's PENDING start and its no-retroactive rule:
name that departure where the reviewer reads it (the pull request text or the reply).

Instead of rotating, close the pass by reporting the ledger's state — three numbers, each
derived by counting, never recalled:

```
grep -c '^- \*\*Status:\*\* PENDING' .ai/improvement-hypotheses.md     # live backlog
grep -cE '^- \*\*Status:\*\* (CONFIRMED|REFUTED|INCONCLUSIVE|SUPERSEDED)' .ai/improvement-hypotheses.md
sed -n 's/^- \*\*Resolution (\([0-9-]*\)).*/\1/p' .ai/improvement-hypotheses.md | sort | tail -1  # most recent verdict date
```

Report them as `N PENDING · M terminal · last verdict <date>`. A pass that proposes
verdicts but does not report these three is incomplete — they are what makes the ledger's
drift visible to the next reader.

When a REFUTED entry's follow-up is overdue, the line ends with
`· overdue follow-ups: <entry titles>`, and only then. Read the Resolution of every REFUTED
entry (`grep -c '^- \*\*Status:\*\* REFUTED' .ai/improvement-hypotheses.md` counts them) and
list each whose named escalation has no owner or no date, or whose date has passed with no
later changelog entry or task-document status showing it done. The tail is a report, never a
lint finding.

**Why this replaced rotation.** Rotation guarded file SIZE. The failure that actually
occurs is a ledger that grows while nothing closes: in one measured case a ledger reached
52 PENDING entries against 1 verdict in six weeks, because the pass that would have noticed
was never run, and nothing in the design reported the backlog. Size was never the problem;
an unreported backlog was. If you adopt this skill, do not reintroduce an archive — you
would be re-solving the wrong failure and re-hiding this one. The line also runs from
`ai-improvement-tracker` Step 5, after every recorded entry: an alarm inside its own pass
cannot report that pass stopping.

### Step 8: Verify

Run the data-file lint (`KIT_CORE_PLUGIN_ROOT` is Core's installed folder, two levels above its `kit-setup` skill's folder;
`--project` takes the absolute project root: a relative path resolves inside the plugin, so the lint exits 2 for a ledger that exists):

```
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint hypotheses --project "<absolute project root>"
```

Zero findings required (statuses must be exactly in-vocabulary; heading structure intact).
The lint may also print `NOTE: meta-synthesis due` — a NOTE is not a finding; it schedules
the Meta-Synthesis below (run it this pass or explicitly carry it to the next). Its other two
marker NOTEs, an unreadable marker and one ahead of the ledger, ask for a corrected marker line
instead; the Meta-Synthesis below says what each means.

## Meta-Synthesis (~every 10 terminal verdicts)

Individual verdicts close single loops; the synthesis is where they compound into design
rules for future changes. Trigger: the lint of Step 8 prints
`NOTE: meta-synthesis due` — computed by comparing the ledger's terminal-verdict count
against its `**Last meta-synthesis:**` marker, so it fires for whoever runs the lint, with
no memory required. Both numbers come from the one file; there is no archive to add in.

**Verify your lint actually emits that NOTE before relying on it** (`grep -c 'meta-synthesis'`
over the lint's source). Not every build ships the pressure checks, and a trigger nobody emits
is how this loop stalls in the first place — the failure this skill exists to close. Where it
is absent, compute the same two numbers with Step 7's greps and schedule the synthesis
yourself.

**The marker the lint reads** is the first line outside a code fence that opens with
`**Last meta-synthesis:**` (a leading `> ` is fine: the ledger header is a blockquote). Its
count is the number in `N terminal verdicts covered` after that label, and the terminal count
it is compared with is file-wide. What the lint does with the marker, each case a NOTE, never a
finding:

- **Missing:** counts as 0 covered, so the due NOTE fires once the ledger's terminal verdicts
  alone reach the threshold, and it says no marker was found.
- **Unreadable** (the line is there, the count is not): a NOTE naming the expected shape, and
  the due check does not run until the line is corrected.
- **Above the count** (it covers more verdicts than the ledger holds): a NOTE that the marker is
  ahead of the ledger; correct the count, or the due check means nothing.

1. Read every terminal entry resolved since the last synthesis — all of them are in
   `.ai/improvement-hypotheses.md`, because terminal entries are never moved out.
2. Cluster by MECHANISM (prose rule / mechanical check / skill / doc-home / permission),
   not by Category — 7 categories over ~10 verdicts is too thin per cell to signal.
3. Ask three questions: what do the REFUTED share? what made the INCONCLUSIVE undecidable
   (missing instrument? conjunctive signal? event never occurred)? which CONFIRMED were
   satisfied by the system's own operation (cheap confirms that measure nothing)?
4. Promote the lessons through normal channels behind the same approval gate as verdicts —
   tracker signal-design rules, consolidator routing guidance, AGENTS.md.
5. **Add** the marker line to the ledger header when the header has none, and update it when it
   has one — one line inside the header's blockquote, in exactly this shape:
   `> **Last meta-synthesis:** {YYYY-MM-DD} — {N} terminal verdicts covered`, N being the
   ledger's terminal-verdict count now (Step 7's second number). Record the findings in the
   run's changelog entry.

Calibration — run #1 (2026-08-02, n=22: 13 CONFIRMED / 3 REFUTED / 6 INCONCLUSIVE): all
3 REFUTED shared one mechanism — the change relied on a session *electing to act*
(a permission, a prose cadence guard); 4 of 6 INCONCLUSIVE were undecidable because the
signal named a measuring instrument that did not exist at write time (uncommitted
retrospectives) or stacked ≥3 conjunctive clauses; the cleanest CONFIRMED were
precise-trigger rules and mechanical checkers. Lessons landed as the tracker's
signal-design rules.

## Guardrails

- NEVER change a Status without user approval (Step 5 gate)
- NEVER validate a hypothesis younger than its own window (Step 2)
- NEVER invent statuses outside `CONFIRMED | REFUTED | INCONCLUSIVE | SUPERSEDED`
- NEVER rewrite a hypothesis's prediction to fit the observed outcome (hindsight bias);
  evidence goes in Resolution/Validation notes, the original text stays
- NEVER delete any entry — PENDING ones are the validation backlog, terminal ones are the
  record the Meta-Synthesis reads. Nothing leaves this file. A resolved entry is never
  edited again, never re-armed, and never moved to an archive (there is none — Step 7)
- DORMANT is a Validation-notes mark, not a status — never resolve an entry INCONCLUSIVE
  merely because its qualifying event has not occurred
- INCONCLUSIVE is terminal for that window — do NOT silently re-arm the same entry. If the
  signal deserves another observation window, say so in the Resolution line and record a
  fresh follow-up hypothesis via `ai-improvement-tracker` (new entry, new window)

## Calibration

**Good resolution (in-vocabulary, evidence-cited, dated):**

```markdown
- **Status:** CONFIRMED
- **Resolution (2026-07-15):** 2026-07-14 retro §4g: 0 edit-stale-read occurrences across
  12 sessions in the window (was 20 across 4 sessions pre-rule); no counter-evidence found.
```

**Bad (the historical anti-pattern this skill exists to prevent):**

```markdown
- **Status:** ✅ SUPPORTED (1 run) — looks promising...
```

Why bad: invented status outside the closed vocabulary, no approval gate, partial evidence
overwriting the lifecycle field. Correct form: Status stays `PENDING`, the evidence goes in
`- **Validation notes:** (2026-06-24) 1 supporting run — …`.

## Integration Points

| Caller | When | What the caller provides |
|--------|------|--------------------------|
| `learning-consolidator` | End of Phase 2 (Steps 1 to 4, the Step 7 line) and Phase 6.5 (Steps 6 and 8), ~weekly | Current-run learnings analysis; its Phase 3 plan approval gate covers the verdicts |
| `session-retrospective` | Ending, when §4g settles a signal | The retro report's evidence (§4g + health table); offers the run to the user |
| User direct | On request | — |
