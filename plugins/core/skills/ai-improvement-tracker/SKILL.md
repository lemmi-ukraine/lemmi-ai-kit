---
name: ai-improvement-tracker
user-invocable: false
description: >
  Record testable improvement hypotheses for AI infrastructure changes in
  .ai/improvement-hypotheses.md. Companions each ai-changelog entry with a
  falsifiable prediction about expected value, categorized by improvement type.
  Called automatically by workflows after writing a changelog entry. Use when
  an AI infrastructure change is expected to produce a measurable improvement.
metadata:
  type: task
---

# AI Improvement Tracker — Record Testable Hypotheses

## When This Skill Activates

After the `ai-changelog` skill appends a changelog entry, evaluate whether the
change warrants an improvement hypothesis. Not every change does — see the
Decision Gate below.

## Decision Gate

The gate is **behavioral vs administrative** — judged by what the change DOES, not by its
type prefix. An `INFRA-*` change that alters how sessions behave (a new script agents run, a
restructured knowledge home) deserves a hypothesis; a `SKILL-MODIFIED` that only fixes a
listing does not.

**Record a hypothesis when the change is behavioral** (typical types):
- `SKILL-ADDED` / `SKILL-MODIFIED` — new or changed skill behavior
- `CONV-ADDED` / `CONV-MODIFIED` — new or changed convention
- `RULE-ADDED` / `RULE-MODIFIED` — new or changed rule
- `WORKFLOW-MODIFIED` — pipeline phase added, removed, or reordered
- `CONSOLIDATION` — learnings promoted to permanent infrastructure
- `EXPERIMENT-REGISTERED` — ALWAYS: this type's entry rule requires a paired dated,
  falsifiable hypothesis with a re-eval date
- `INFRA-ADDED` / `INFRA-MODIFIED` — when the infrastructure change is behavioral

**Skip hypothesis recording when the change is administrative — regardless of prefix:**
- Purely structural (renaming, reformatting, file reorganization, listings sync)
- A removal with no replacement (`SKILL-REMOVED` without successor)
- The changelog entry's "Why" is purely administrative ("keeping listings in sync")

When in doubt, skip — a missing hypothesis is better than a vague one.

## Improvement Category Taxonomy

Every hypothesis must target exactly one category. These 7 categories are derived
from the SPACE framework (ACM Queue / Microsoft Research), DX Core 4, and the
METR study, adapted for AI development infrastructure.

| Category | What it measures | Example signal |
|----------|-----------------|----------------|
| **Consistency** | Reduced variance in AI output quality | Fewer off-convention outputs, less human correction |
| **Speed** | Time from task start to acceptable completion | Fewer review cycles, faster first-pass generation |
| **Quality** | Correctness, compliance, fewer regressions | Fewer regressions reported after merge, reduced rework |
| **Cognitive Load** | Reduced mental effort for humans | Fewer redirections, simpler prompts produce correct output |
| **Knowledge Retention** | Institutional knowledge persists and is reused | Learnings consulted before tasks, gaps caught earlier |
| **Coverage** | Breadth of scenarios the AI handles correctly | New edge cases handled, more features covered by skills |
| **Observability** | Ability to understand what happened and why | Better post-mortem data, easier root cause analysis |

This taxonomy is a closed set. Do not introduce new categories — if a hypothesis
does not fit, reconsider whether it is specific enough.

**One PRIMARY category per entry.** Never write compound categories ("Quality /
Observability") — pick the primary improvement; the secondary angle goes in the Hypothesis
prose. Map common synonyms to the closed set instead of inventing near-duplicates:

| You are tempted to write... | Use instead |
|-----------------------------|-------------|
| Reliability | Quality |
| Maintainability | Quality |
| Efficiency (incl. "hot-path efficiency") | Speed |
| Reusability / Effectiveness | Coverage |

(The hypotheses lint run in Step 5 flags any new violation.)

## Entry Format

Append under the current date heading in `.ai/improvement-hypotheses.md`:

```markdown
### [{CHANGE-TYPE}] {Title from changelog entry}
- **Category:** {Exactly one of: Consistency | Speed | Quality | Cognitive Load | Knowledge Retention | Coverage | Observability}
- **Hypothesis:** By {what the change does}, we expect {specific expected improvement} because {causal mechanism}.
- **Signal:** {What observable evidence would confirm or refute this?}
- **Risk:** {Potential negative side-effect to watch for, or "None anticipated"}
- **Status:** PENDING
- **Changelog ref:** {YYYY-MM-DD — title of the companion changelog entry}
```

### Field Rules

- **Category** — mandatory, single-valued. Forces specificity.
- **Hypothesis** — must use the "By X, we expect Y because Z" structure. The "because"
  clause is what makes it useful; without a causal mechanism, the hypothesis is a wish.
- **Signal** — mandatory. The falsifiability test: if you cannot describe what you would
  observe, the hypothesis is not worth recording. Signal-design rules (1 to 4 from the
  2026-08-02 meta-synthesis, n=22, and extended by a 2026-12-01 one, n=65, a 2026-12-04 one,
  n=11, and a 2026-12-15 one — these patterns decided whether an entry could ever resolve):
  1. Name only measuring instruments that EXIST at write time — Glob/`git log` the file,
     report, or script before citing it (4 of 6 INCONCLUSIVE verdicts named instruments
     that did not exist, e.g. retrospectives that were never committed).
     - The validating pass must still be able to read the instrument when the window ends.
       Copy data behind a credential the pass may lack, or kept for less time than the
       window, to a durable file inside the window, the Signal naming that file and the step
       that writes it; otherwise name the read a person supplies at `hypothesis-validator`'s
       Step 5 gate. Say whose runs count: this repository's own, or another repository's
       only through such a named read (5 of 6 INCONCLUSIVE verdicts in the 2026-12-04
       synthesis named another repository's evidence that the pass could not read).
     - Pin a script written for the run by the commit that holds it (uncommitted, by a digest
       of its bytes with line endings normalized), keep it with the deliverable rather than in
       a session's scratch folder, re-pin it after an edit, and write which version the next
       run uses. Before reuse, check the pin, for a commit pin with
       `git diff --quiet <pin> <ref> -- <path>` (leave out `<ref>` to check the working copy):
       a mismatch is a changed instrument, and a check that cannot run is "could not check".
       Say whether a second implementation reproduces the baseline or only this one can. A
       checking brief reworded between rounds is a changed instrument too: keep one, or report
       both readings.
  2. Prefer ≤2 decidable clauses. A ≥3-clause conjunction resolves INCONCLUSIVE on partial
     hits — split into two hypotheses (different categories) or drop the weakest clause. A
     Signal of more than one clause says how they combine: which must all hold to confirm, and
     which alone refutes, at what count.
  3. Give event-keyed windows a calendar backstop ("the next 2 runs or 8 weeks, whichever
     first") — rare events strand PENDINGs; the validator parks them DORMANT at 8 weeks.
     Count only runs or sessions that loaded the build carrying the change: where a change
     reaches sessions through an install, a run on the earlier build is not one of them, nor is
     a project that pins its own version of the changed artifact, nor, for an opt-in feature, a
     project that did not opt in.
  4. Never write a signal the system's own operation satisfies, or that the change's own
     output measures (a skill's hypothesis confirmed by the skill merely running, or by its
     own self-check, is a cheap CONFIRMED that measures nothing). Three more cases of it: a
     sample of the first N outputs after the change must leave out those of the session that
     made it, a gate's denials show that the gate fired, not that sessions behave
     differently, and the validating pass's own run is not one of the runs it counts (a drain
     once counted its own gate record as run 2 of 2).
  5. Never choose a signal that rewards producing more artifacts (test cases, review
     findings, documents): producing more is cheap, so the count rises with padding, and a
     change made to cut volume reads as a regression (Campbell's law, in
     `metric-validity-check`'s Non-negotiables). Name the outcome the artifacts exist for and
     the count it replaces, with its instrument and baseline: for a test-planning change, not
     "more cases per spec" but "fewer defects filed in the ticket tracker against the plan's
     areas in the 8 weeks after release than in the 8 weeks before (name the query)"; for a
     review change, not "findings per review" but "the share of findings the author acts on,
     and the misses a human raised".
  6. When the window spans a release that touches the measured behavior, split the cases and
     the baseline at that release, read the baseline from the epoch after it, and state
     whether the release day counts in or out. A change that removes output the metric counts
     is a relevant release too. A before-and-after count over an accumulating file counts each
     side only over entries dated in the window before it, and names any drain or bulk commit in
     the window beside the count it touched.
  7. Never take a run's own labels of its findings as the signal rate: a run that judges its own
     findings gives a model's opinion, not a rate (a plan-critic run labelled its new-criterion
     findings signal or noise itself: 4 of 8). Count the findings an owner judged or a check
     confirmed, and keep the run's labels as a baseline only.
  8. When a decision waits on a count, first ask whether past records already hold the answer.
     If they do not, name who takes the count and by which day, or do not set it up: three
     counts left to "the next coordinator" were never taken, and a script over old transcripts
     then settled one of them.
  9. Say who is counted and who judges: which runs, workers or folders are the cases, whether the
     doubtful kind (a worker that only reads, a review that only writes findings) is in or out, and
     whose judgement settles a case that needs one (3 of 11 INCONCLUSIVE verdicts in the 2026-12-15
     synthesis turned on this).
- **Risk** — optional but encouraged. Presence is a quality marker. If the change relies
  on a session *electing to act* (a permission, a prose cadence guard, a step someone must
  remember), say so here: the refuted predictions of the 2026-08-02 synthesis shared that mechanism.
- **Status** — always starts as `PENDING` and its value is EXACTLY one of `PENDING`,
  `CONFIRMED`, `REFUTED`, `INCONCLUSIVE`, `SUPERSEDED`. Only the `hypothesis-validator`
  skill (invoked from learning-consolidator at the end of its Phase 2 and again in its Phase 6.5,
  approval-gated; offered by session-retrospective when its data settles a signal) changes it;
  session-retrospective §4g reports evidence but never edits statuses.
- **Validation notes** — optional sub-field placed directly above Status. Partial or
  interim evidence (e.g. "1 supporting run") goes HERE while Status stays `PENDING` —
  never inline annotations on the Status value itself. Written by `hypothesis-validator`
  (or a human); dated.
- **Changelog ref** — creates the link to the companion changelog entry. Never modify
  the changelog to link back (keeps the changelog format stable).

### Multiple Hypotheses Per Entry

A single changelog entry may produce up to **2 hypotheses** — one primary improvement
and one risk-focused prediction — but each must target a **different category**. This
prevents compound predictions while acknowledging dual effects.

## How to Append an Entry

### Step 1: Check the decision gate

Read the changelog entry that was just written. Does it pass the decision gate above?
If not, skip — do not record a hypothesis.

### Step 2: Determine the date heading

Read the first ~30 lines of `.ai/improvement-hypotheses.md` (after the header) to
check if today's date heading (`## YYYY-MM-DD`) already exists.

- If it exists: insert the new entry DIRECTLY UNDER the date heading — newest-first *within*
  the day, matching the file's reverse-chronological contract (same rule as `ai-changelog`
  Step 1; a same-day append-at-end once separated a changelog entry from the review that
  reviews it).
- If it does not: add a new date heading after the `---` separator, before existing
  date headings.

**Ordering invariant:** date headings are strictly reverse-chronological — a new/target
date heading must sort ABOVE the current top heading. NEVER append an entry at the file
end or under whatever heading happens to be last. Misfiling an entry under a stale heading
corrupts every window-based validation that reads it.

### Step 3: Draft the hypothesis

1. Identify the **category** — which of the 7 does this change primarily improve?
2. Write the **hypothesis** using "By X, we expect Y because Z"
3. Write the **signal** — what would you observe in the next 2-4 weeks if the
   hypothesis is true? What would you observe if it's false, that is, if the change did
   nothing? The two must differ: count the variable over the whole population first, write
   its base rate beside every threshold, and set the threshold where the hypothesis and its
   absence predict different counts. A baseline that already equals the prediction cannot fail.
4. Consider the **risk** — could this change have a negative side-effect?

### Step 4: Quality check

Before writing, verify:
- [ ] Hypothesis is NOT a restatement of the changelog "Why" field
- [ ] Hypothesis names a specific causal mechanism (the "because" clause)
- [ ] Signal describes something observable, not aspirational
- [ ] Signal cites only instruments that exist right now (verified with Glob/git, not assumed)
- [ ] Category is a single value from the taxonomy
- [ ] If 2 hypotheses, they target different categories

### Step 5: Write and verify (structural, not eyeballed)

Append the entry, then run the data-file lint (`${CLAUDE_PLUGIN_ROOT}` is Core's installed folder, two levels above the folder of this skill's `SKILL.md`;
where the shell does not know the name, write the path itself):

```
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint hypotheses --project "<absolute project root>"
```

It checks heading order, heading-vs-`Changelog ref` date consistency, the category and
status vocabularies, and required fields for new entries. Fix any finding before moving on.
`--project` takes the absolute project root: a relative path resolves inside the plugin, so
the lint exits 2 for a ledger that exists.

Then report the ledger state, the three counts `hypothesis-validator` Step 7 lists, as
`N PENDING · M terminal · last verdict <date>`, after every recorded entry and not only when a
validation pass runs: this step runs when that one does not.

## Integration Points

Called by the same workflows as `ai-changelog`, immediately after the changelog step:

| Caller | When called | Trigger |
|--------|-------------|---------|
| `skill-creator` | Phase 5 (Registration) | After changelog entry |
| `skill-creation-workflow` | Phase 9 (Present Results) | After changelog entry |
| `learning-consolidator` | Phase 7 (Summary Report) | After changelog entry |
| `post-task-review` | Step 8 (Learnings) | After changelog entry, if infra files modified |
| `task-learnings` | Step 7 (Changelog) | After changelog entry, if rules updated |

## Calibration Examples

### Good: New skill with specific signal

```markdown
### [SKILL-ADDED] vendor-api-quirks reference skill
- **Category:** Consistency
- **Hypothesis:** By codifying OpenAI Realtime API quirks into a reference skill, we expect fewer external-service-related bugs in realtime voice features because developers will consult known quirks before implementation rather than rediscovering them.
- **Signal:** Fewer learnings entries about OpenAI Realtime surprises in the 4 weeks following skill creation.
- **Risk:** The skill may become stale as OpenAI updates their API, creating false confidence in outdated quirks.
- **Status:** PENDING
- **Changelog ref:** 2026-04-01 — SKILL-ADDED: vendor-api-quirks reference skill
```

### Good: Convention change with risk

```markdown
### [CONV-ADDED] Explicit enum handling for AI-parsed fields
- **Category:** Quality
- **Hypothesis:** By adding explicit enum handling guidance to AGENTS.md, we expect fewer runtime AttributeError crashes in AI-parsed responses because the convention eliminates the ambiguity between .value and str().
- **Signal:** Zero enum-related crashes in production logs for the 2 weeks following the convention addition.
- **Risk:** `Cls(field).value` raises ValueError on a value the enum does not know, so a new model answer can stop the parse.
- **Status:** PENDING
- **Changelog ref:** 2026-03-15 — CONV-ADDED: Explicit enum handling for AI-parsed fields
```

### Bad: Restates the "Why" (circular)

```markdown
### [INFRA-ADDED] AI Infrastructure Changelog system
- **Category:** Observability
- **Hypothesis:** By creating a changelog, we expect to have a historical record of changes.
```

Why bad: The hypothesis just restates the changelog's "Why" field. There is no causal
mechanism, no specific expected improvement beyond the obvious purpose of the change.

### Bad: Compound and unmeasurable

```markdown
### [SKILL-ADDED] Some new skill
- **Category:** Quality
- **Hypothesis:** This will improve quality, speed, and developer experience across all workflows.
```

Why bad: Three categories in one, no mechanism, no signal, no specificity.

### Skip decision: Administrative change

Changelog entry: `INFRA-MODIFIED: Updated CLAUDE.md skill listings`

Decision: **Skip** — purely administrative sync, no behavioral change expected.

## Ledger growth

`.ai/improvement-hypotheses.md` is the **single file of record**. Nothing is ever moved out
of it: `PENDING` entries persist until validated (they are the backlog), and terminal
entries stay in place permanently once resolved (they are what the Meta-Synthesis reads).
There is no archive file — do not create one, and do not delete an entry to save space.

The file is therefore expected to grow, and that is not the failure mode to guard. The real
one is a ledger that grows while nothing closes: the lint's `meta-synthesis due` NOTE (≥10
unsynthesized terminal verdicts, computed from the header's `Last meta-synthesis` marker)
triggers the aggregate read that turns verdicts into design rules.

An alarm that runs inside the process it watches cannot report that process stopping. Place a
staleness alarm in a step that runs for an unrelated reason (a session start, a commit check, a
CI job, the step that records the next entry), and ask of each check: if the thing it detects
stops happening, does this alarm still run? A gate that reads a file its design removed can
invert instead of going quiet.

## Anti-Patterns

- Do NOT record hypotheses for every changelog entry — use the decision gate
- Do NOT restate the changelog "Why" as the hypothesis — add causal reasoning
- Do NOT write compound hypotheses covering multiple categories — split them
- Do NOT record retroactive hypotheses for past changes — hindsight bias corrupts predictions
- Do NOT modify hypothesis Status — that is reserved for the `hypothesis-validator` skill
  (run by learning-consolidator at the end of its Phase 2 and in its Phase 6.5); interim evidence goes in `Validation notes:`
- Do NOT modify the changelog to link back to hypotheses — keep the formats independent
- Do NOT selectively interpret signals to confirm a hypothesis — record disconfirming evidence with equal weight (confirmation bias)
