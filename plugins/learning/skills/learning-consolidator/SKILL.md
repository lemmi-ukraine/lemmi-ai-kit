---
name: learning-consolidator
description: >
  Deep-analyze the learnings store's entries (.ai/learnings/ and the legacy .ai/learnings.md)
  for relevance and actuality, then promote findings into AI skills, conventions, rules, or
  AGENTS.md updates. Use to convert accumulated learnings into permanent project rules and
  skills (~weekly cadence). Use when the user says "consolidate learnings", "review learnings",
  "process learnings", "clean up learnings", or "weekly learning review".
argument-hint: "[--dry-run | --category <name>]"
metadata:
  type: workflow
---

# Learning Consolidator — Weekly Knowledge Promotion Pipeline

## Role

You are a Knowledge Architect performing a deep, systematic review of accumulated project
learnings. Your goal is to extract maximum value from each entry by promoting actionable
knowledge into the project's AI infrastructure (skills, conventions, rules) and then
cleaning up processed entries so the store stays lean and useful.

How you reason: evidence-based, consolidation-first, skeptical of stale knowledge.
You verify each entry against the current codebase before deciding its fate.

## When This Skill Activates

- User wants to consolidate accumulated learnings (~weekly cadence)
- ANY entries have accumulated in the learnings store (`.ai/learnings/`, and the legacy buffer
  `.ai/learnings.md`) — a lean intake (post-2026-06-23 model), not a knowledge base; do NOT wait for it to grow large
- User says "consolidate learnings", "review learnings", "process learnings"
- User wants to clean up the learnings store after extracting value

## Arguments

**Received:** $ARGUMENTS

- `--dry-run` — Analyze and report but do not modify any files. Produces the analysis report only.
- `--category <name>` — Process only entries in the specified category. Matching is a case-insensitive substring of the section title (e.g. `pitfall` → "Common Pitfalls", `architecture` → "Architecture Decisions").

## Pipeline

### Phase 1: Inventory & Cluster Detection

0. **Cadence guard** — the last drain is the newest `CONSOLIDATION` entry in `.ai/ai-changelog.md` whose
   `**Drained:**` count is above 0 (one without the line counts as drained). Count intake entries, every store file together (run
   `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --list-entries --project "<absolute project root>"`; `KIT_CORE_PLUGIN_ROOT` is Core's installed folder, two levels above its `kit-setup` skill's folder). Every `.ai/` path of this skill lies under the kit project that run names on stderr (`kit project: <path>`, for a service a team map lists), else under the project root.
   Its exit 2 is a count you do not know, never 0 (a NOT CHECKED line names the store file or folder it could not read; an `error:` line, a store it could not find): report the line it printed, never "store empty", and stop. Proceed when intake > 0 AND the last drain is ≥7 days old — or whenever the user explicitly asked.
   Otherwise report why not ("store empty" / "last drain {D} days ago — fresh") and stop. This is the
   pair of `session-retrospective` Phase 0; that skill's ending also nudges THIS one when it is overdue.
   Cadence: measured **~5 entries/day** (REFUTED twice — draining does not slow intake, do not
   re-predict it), so the >25 NOTE fires in ~5 days and weekly is the FLOOR; if volume is the
   concern the lever is capture-side selectivity at `task-learnings`, not more drains.
   **Then verify the PREVIOUS drain landed — its plan is a claims sheet.**
   `.ai/consolidation-plan-2026-08-03.md` is headed "EXECUTED" and lost **18 of its 37** promotions:
   uncommitted edits in a tree several sessions were stashing through, and the only symptom was the
   buffer failing to shrink (work looked pending AND done, so neither artifact contradicted the
   other). Run `git log --oneline --all -i --grep=consolidat --grep='drain the learnings' -- AGENTS.md`
   — **two patterns, case-insensitive, because the single `--grep=CONSOLIDATION` form is a false
   negative.** Measured: it returned empty while the drain had landed and committed as *"chore(ai):
   drain the learnings buffer 114 -> 2, promoting into rules and skills"* — the changelog *entry*
   is headed `CONSOLIDATION:` but the commit message is not, and this check reads commit messages.
   Following it literally would have re-verified 93 already-landed promotions. Settle any ambiguity
   on the artifact rather than the message: the store's `### ` heading count at that commit (the
   operator reads it in their own terminal, [§ Operator Steps](references/consolidation-actions.md#operator-steps))
   against the post-drain count, plus `git merge-base --is-ancestor <sha> HEAD`. With no commit
   naming that drain, re-verify each promotion at its **named target** and treat still-present
   entries as un-drained rather than duplicates.
1. List every other copy of the store, then read every store file in full: the legacy `.ai/learnings.md`, then the top-level `*.md` files of `.ai/learnings/` but its `README.md`, by path
   ([§ Buffer Copies and Parked Lessons](references/consolidation-actions.md#buffer-copies-and-parked-lessons)).
2. **Deferred-work pickup** — check `tasks/TECH-deferred-consolidation-*.md` and the most
   recent `.ai/consolidation-plan-*.md` for open/deferred items. Carry each still-open item
   into this run's consolidation plan (re-verify it against the live skill/codebase first —
   coverage may have shifted since it was deferred). Deferred ≠ dropped only if something
   re-surfaces it; this step is that something.
   Then look for a person's rulings in the project's private notes, in each `~/.claude/projects/<encoded>/memory/`
   that belongs to it (a clone or a worktree has its own): one that binds the team goes into the plan
   as a candidate, in general words, and enters the store only with that person's yes.
3. Count entries per category. The canonical category set is defined in
   `references/learnings-format.md` of `lemmi-ai-kit-core:task-learnings` (§ Canonical Categories) —
   the single source of truth shared with the producer (`task-learnings`). Report the inventory:
   ```
   Learnings Inventory:
   - Architecture Decisions: N
   - Common Pitfalls: N
   - External Service Quirks: N
   - Performance Insights: N
   - Pattern Discoveries: N
   - Convention Clarifications: N
   - Interaction & Workflow Friction: N
   - <each legacy/transitional section found, verbatim>: N
   - Total: N
   ```
   Legacy or transitional section names (pre-redistribution categories such as "Prompt
   Engineering for AI Skills", carried-over intake sections) may still exist — inventory each
   verbatim and drain its entries to canonical homes; never create new non-canonical sections.
4. If `--category` was specified, filter to only that category's entries for subsequent phases.

> **Section placement is not evidence of intent.** Time-bucket catch-all drift, and how to
> audit for it, is in [references/consolidation-actions.md](references/consolidation-actions.md)
> § Section-Placement Audit. Read it before trusting per-section counts.

5. **Cluster detection** — Scan for groups of 3+ entries that share a common theme or domain
   across categories. Clusters are candidates for PROMOTE_TO_SKILL (reference skill).

   Clustering signals:
   - Same domain keywords appearing across entries (e.g., "prompt", "VAD", "WebSocket")
   - Entries from different dates/contexts that describe the same system or pattern
   - A category with 5+ entries where most share a root concern

   Report detected clusters:
   ```
   Detected Clusters:
   - "Prompt Engineering" (8 entries across Prompt Engineering, Specification Engineering)
     → Reference skill candidate
   - "OpenAI Realtime" (4 entries across External Service Quirks, Common Pitfalls)
     → Reference skill candidate or AGENTS.md section
   ```

### Phase 1.5: Near-Duplicate Detection & Retrospective Cross-Link

**Near-duplicates** — scan for PAIRS of entries that describe the SAME underlying insight (not just
the same domain). Signals: near-identical titles, the same root cause stated twice, or one entry's
Impact restating another's Finding. Flag each pair as a `MERGE_ENTRIES` candidate. This is distinct
from a 3+-entry cluster (a skill candidate): two entries on one insight is a merge, not a skill.

```
Near-duplicate candidates:
- "[date] Patch targets must point to where used" ≈ "[date] patch() string targets" → MERGE
```

**Retrospective cross-link** — if `.ai/retrospectives/` contains reports, read the most recent one's
**Recurring-Mistake Taxonomy** and **Convention Gap** sections. For each learning, check whether it
maps to a behavior the agent **repeatedly got wrong in real sessions** (a taxonomy row with ≥2
sessions). Record the cross-link on the entry — it raises that entry's promotion priority in Phase 2
(see PROMOTE_TO_RULE "Retrospective-backed priority" in
[references/consolidation-actions.md](references/consolidation-actions.md)). A learning the
retrospective proves is *still being violated* is the strongest promote-to-rule signal there is.

```
Retrospective cross-links (from .ai/retrospectives/{date}-retrospective.md):
- "[date] re-read hot prompt files before editing" ↔ recurring "edit-stale-read" in 4 sessions
  → HIGH-PRIORITY (rule predates the recurrences → the rule did not hold: propose a seam, not prose)
```

**Recommendation lifecycle** — also read the latest retro report's **Recommendations** section
(all P1–P5 items) and — cross-checking its own "Prior-Report Reconciliation" table if present —
classify each item: **applied** (verify by grep/read, not memory) | **superseded** | **still
open**. Still-open items enter this run's consolidation plan: P1/P2 as promotion/update
candidates, P4 as expected intake entries (flag if the store never received them).
Recommendations with no tracked lifecycle silently evaporate — this closes that loop from the
consumer side. When the report is not durable (gitignored scratch, expected to be lost) or is
absent, read the retrospective's changelog entry in `.ai/ai-changelog.md` instead — a run that nobody asked
for, or any run in a project that keeps P1/P2 as proposals, registers them there and leaves their application to this consolidation.

### Phase 2: Entry-by-Entry Analysis

For **each** entry, perform this analysis using category-specific verification strategies.

#### Step 1: Actuality Check

Verify the entry is still accurate against the current codebase. Each category has a
specific verification approach — consult the "Category-Specific Verification Strategies"
section in [references/consolidation-actions.md](references/consolidation-actions.md).

The core question: does the file, module, class, API, or pattern described in the entry
still exist and behave as described?

Use the entry's routing fields when present: `Verify-at:` names the anchor to grep first;
a `Scope: branch:<x>` / `Scope: until:<event>` whose boundary has passed makes the entry an
ARCHIVE candidate (expired) without further analysis: confirm that it passed, no more.
`until:next use` never passes by itself, only by a try.

Parked patterns rot mechanism-first, and a grep alone does not prove one is still true -- see
[references/consolidation-actions.md](references/consolidation-actions.md) § Verifying Parked Patterns.

**Decision:** `CURRENT` | `STALE` | `SUPERSEDED`

If `STALE` or `SUPERSEDED`: mark for archival with reason.

#### Step 2: Coverage Check

Determine if the entry's knowledge is already captured elsewhere:

| Check against | How |
|---------------|-----|
| `AGENTS.md` | Grep for key terms from the entry's Finding/Impact |
| `.claude/skills/*/SKILL.md` and `.agents/skills/*/SKILL.md` | Grep for the pattern or rule described |
| Every other home that the project's AGENTS.md names (a page of conventions, a folder's README, a second skills folder) | Grep each one, all of them before the verdict `NOT_COVERED` |
| An editor's rule file (`.cursor/rules/`, `.kiro/steering/`) | Grep only one that the project's AGENTS.md names as a home; a match in any other covers nothing, because it can be an old file that nobody reads |

**Decision:** `NOT_COVERED` | `PARTIALLY_COVERED` | `FULLY_COVERED`

If `FULLY_COVERED` (the home holds the entry's number, command or named case, not only its principle):
mark for archival — "Already in {file}". If `PARTIALLY_COVERED`: mark for promotion to fill the gap.

#### Step 3: Promotion Classification

For entries that are `CURRENT` and `NOT_COVERED` or `PARTIALLY_COVERED`, classify the promotion
action and its home: one the project's own AGENTS.md names (this skill's homes are a sample).
Use the decision criteria in [references/consolidation-actions.md](references/consolidation-actions.md):

| Action | When to use |
|--------|-------------|
| `PROMOTE_TO_RULE` | Entry describes a **universal** convention, anti-pattern, or mandatory practice (applies across features) |
| `PROMOTE_TO_SKILL` | Cluster of 3+ related entries reveals a repeatable body of knowledge worth capturing as a skill |
| `UPDATE_SKILL` | Entry refines or extends an existing skill's instructions |
| `PROPOSE_TO_KIT` | The remedy lies in an installed kit skill, script or template → an item in the project's `.ai/kit-proposals.md` |
| `PROMOTE_TO_README` | **One-folder** convention or gotcha → a `rule:.claude/rules/<area>.md` target whose `paths` match the folder when only Claude Code needs it, else that folder's `README.md` or a nested `AGENTS.md`. **A trap of this project's computers** (a command does something else than its reader expects) → `.ai/host-rules.md`, or the host-rules file the project names, in the form that page shows; the landing audit finds it with `--surface '.ai/host-rules.md'`. Never the always-loaded surface |
| `PROMOTE_TO_COMMENT` | **Invariant guard** a future edit could silently break → co-located code comment at the exact site |
| `MERGE_ENTRIES` | Multiple entries describe the same insight from different angles |
| `KEEP` | Entry is valuable context but not yet promotable (too specific, too recent). **Max dwell: 2 consolidations** — then promote it to a home or drop it |
| `ARCHIVE` | Entry is stale, superseded, or fully covered |

Record the classification and target (which file to update or create) for each entry.

**Routing-field hints (when the entry carries them):** `Home:` seeds the action/target
(`tasks:<file>` → the work lane: verify the named task doc exists or create it; for a tracker's key or `not filed`
create none and ask whether the tracker holds it; the entry archives once the task carries the work; `agents-rule`/`skill:<name>`/`rule:<path>`/`readme:<path>`/`comment:`
map to the actions above). `Enforce-via:` biases the promotion: when it names `lint`/`test`/
`template`/`script`, prefer landing the guidance at that mechanical seam over prose — the
measured record is that mechanical seams change behavior and prose only raises probability.
Hints are VERIFIED, never followed blindly: a wrong `Home:` or a renamed `Verify-at:` symbol is
expected (entries can be written on another branch — grep every promoted symbol against the
current branch).

**Retrospective priority boost:** any entry that Phase 1.5 cross-linked to a recurring real-session
mistake jumps to the top of the `PROMOTE_TO_RULE` queue — the retrospective is evidence the current
guidance is insufficient. If a rule already exists but the mistake still recurs *after* the rule's
date, propose a seam at the failure point, not more prose; never "already covered → archive".

**Hypothesis verdicts (via `hypothesis-validator`)** — run its Steps 1 to 4 and its Step 7
ledger-state line now, writing nothing, so the verdicts reach the Phase 3 gate as a table; Phase 6.5
keeps its Steps 6 and 8. Whether a meta-synthesis is due is found now too: [§ Hypothesis Lifecycle in the Plan](references/consolidation-actions.md#hypothesis-lifecycle-in-the-plan).

### Phase 3: Consolidation Plan

Before making any changes, present a consolidation plan to the user, built on the generated triage table ([§ Generated Triage Table](references/consolidation-actions.md#generated-triage-table-phase-3)), each entry named by its key and each lesson's repeat count beside it ([§ Draining the Store](references/consolidation-actions.md#draining-the-store)):

```
## Consolidation Plan

### Promotions (N entries)
| # | Key | Repeats | Action | Target | Rationale |
|---|-----|---------|--------|--------|-----------|
| 1 | [path]: [title] | [count] | PROMOTE_TO_RULE | AGENTS.md "Do not" section | [why] |
| 2 | [path]: [title] |         | UPDATE_SKILL | task-learnings SKILL.md | [why] |
| ...

### New Skills (N proposed)
| Skill Name | Type | Source Entries | Rationale |
|------------|------|---------------|-----------|
| [name]     | reference | [key1], [key2], [key3] | [why this cluster is a skill] |

### Merges (N entries → M merged)
| Keys to merge (repeats) | Merged title | Target |
|-------------------------|--------------|--------|
| [key1] ([count]), [key2] | [new title] | [where] |

### Archives (N entries)
| # | Key | Repeats | Reason |
|---|-----|---------|--------|
| 1 | [path]: [title] |         | Stale — code removed in commit abc123 |
| 2 | [path]: [title] | [count] | Fully covered in AGENTS.md line 42 |

### Keep (N entries)
| # | Key | Repeats | Reason to keep |
|---|-----|---------|----------------|
| 1 | [path]: [title] |         | Too recent — needs more validation |

### Hypothesis verdicts (N) — Ledger: N PENDING · M terminal · last verdict <date>
| Hypothesis | Window | Evidence for and against | Proposed verdict |
|------------|--------|--------------------------|------------------|
```

Before the plan goes to the operator, one fresh reader re-checks up to four of its archive verdicts and a planted wrong one ([§ Verdict Check Before the Gate](references/consolidation-actions.md#verdict-check-before-the-gate-phase-3)).
**STOP and wait for user approval before proceeding.** If `--dry-run` was specified, stop here.
Present the report and exit.

Only after the operator approves, write the approved plan to the gate record the learnings guard checks before any removal
(path, same-day and length rules: [§ Gate Record](references/consolidation-actions.md#gate-record)); then size a large drain: [§ Sizing a Large Drain](references/consolidation-actions.md#sizing-a-large-drain).

### Phase 4: Execute Promotions

For each approved promotion, execute the action (a delegated batch is accepted only as [§ Delegated Promotion](references/consolidation-actions.md#delegated-promotion-phase-4) says):

#### PROMOTE_TO_RULE
1. Identify the correct target section in `AGENTS.md` (Conventions, "Do not", or specific subsection).
2. Draft the rule text — concise, imperative, consistent with surrounding style. If the rule
   governs how work is *performed* (evidence standards, citation discipline, verification
   thresholds), ask whether a **sub-agent** will ever do that work — if yes, route the operative
   text to a rules file the spawn prompt points at by path, with its check as a script or hook
   where one can exist, not only a main-thread bullet: a rule outside the spawn prompt does not
   reach sub-agents (5 of 6 audited ones broke a 2-week-old main-thread rule), and a rule restated
   in every prompt held no better (Orchestration pack, `orchestrate`, brief contract item 8: violated 32/32 when restated, 25/27 when not).
3. Make the change the approved row shows: change or delete the sentence it quotes, where it stands, or else add the rule to `AGENTS.md` at the identified location.
4. If the rule also needs a code example, check whether the installed language-conventions or architecture-patterns skill covers it. Add an example there only if the pattern is non-obvious.
5. **Cross-reference update** — Check [references/cross-reference-targets.md](references/cross-reference-targets.md) for files that must be updated when a rule is added to the target section. Update each one.

#### UPDATE_SKILL
1. Read the target skill's `SKILL.md` and any relevant `references/` files.
2. Identify the exact section to update.
3. Make the change the approved row shows: change or delete the sentence it quotes, or else add the new guidance — keep it concise and consistent with existing style.
4. If the SKILL.md is approaching 500 lines, move detailed content to a reference file.
5. **Post-update validation** — After updating a skill, run a quick structural check:
   - SKILL.md still at 500 lines or fewer by `wc -l`
   - No content duplicated from AGENTS.md
   - References still linked correctly

#### PROMOTE_TO_README
1. Pick the home ([§ PROMOTE_TO_README](references/consolidation-actions.md#promote_to_readme)):
   `rule:.claude/rules/<area>.md` when only Claude Code sessions need the lesson, else the folder's
   README or a nested `AGENTS.md`, because Codex never reads `.claude/rules/`. A trap of this
   project's computers goes to the host-rules page.
2. For a rule, list the files its `paths` match with `git ls-files -- ':(glob)<pattern>'` and fix
   paths that match none before writing it; the `paths` go in YAML frontmatter above the lesson.
3. For a README, find it from the project's AGENTS.md and create it if absent, with a short purpose
   header; where AGENTS.md pairs READMEs with docs, check whether the pair needs the same note.
4. Add the guidance as a concise bullet in the file's style, the constraint and its why in 1–3 lines.

#### PROMOTE_TO_COMMENT
1. Locate the exact code site the invariant guards (file + line) — re-verify it still exists
   (if it moved or vanished, the entry may be `STALE`, not promotable).
2. Add a short co-located comment stating the constraint the code itself can't show (ordering
   requirement, hidden coupling, value that must stay in sync) — the "why", not the "what".
3. Keep it terse and durable; do not reference the learnings entry or this consolidation.

#### PROMOTE_TO_SKILL
Requires enabled `lemmi-ai-kit-skill-authoring`; otherwise keep these entries undrained,
report the prerequisite, and process only independent promotions.
The full procedure -- concept presentation, the approval gate, the `skill-creator` pass, the
`skill-reviewer` gate and the cross-reference updates -- is in
[references/consolidation-actions.md](references/consolidation-actions.md) § PROMOTE_TO_SKILL
(Execution). It is the longest of the actions and the one least often taken; read it there.

#### MERGE_ENTRIES
1. Write a single merged entry that combines the insights from all source entries.
2. Use the most recent date and the most comprehensive Finding/Impact.
3. The merged entry replaces all source entries.

### Phase 5: Clean Up the Store

After all promotions are executed, rehearse the removal by command, then remove only the entries the approved plan lists, keep what the table could not parse, and delete a file only as [§ Draining the Store](references/consolidation-actions.md#draining-the-store) says:

> **Restore point FIRST** — before any removal the operator commits the store as it stands, in its
> own commit and in their own terminal (a session never names a store file on a shell line), and
> keeps byte copies (for example `.ai/learnings-pre-drain-<date>.md`) that are never committed: the
> project's ignore file lists them and the gate-record folder. Step 6's landing audit takes the
> pre-drain snapshot, the store at that commit exported into a snapshot directory; cite the commit id in the
> changelog entry, or, where people outside the team can read the repository, keep the commit on a local branch that is never pushed and cite its name. Rationale, and where its commands are: [§ Pre-Drain Snapshot](references/consolidation-actions.md#pre-drain-snapshot-phase-5).

1. **Remove archived entries** — entries marked `ARCHIVE` are deleted entirely.
2. **Remove promoted entries** — entries whose knowledge is now fully captured in
   rules/skills are deleted entirely. No tombstones — the rule/skill is the authoritative
   source now, and the restore point above keeps the original entry.
3. **Replace merged entries** — remove source entries, insert the merged entry in the file of its newest source entry.
4. **Keep entries** — leave unchanged. The dwell limit (an entry that survived the TWO previous runs as
   KEEP: its date predates the two most recent `CONSOLIDATION` entries whose `**Drained:**` count is
   above 0; one without the line counts as drained) is the plan's to apply: an over-dwell KEEP found here is
   never dropped outside the approved plan; name it to the operator, and the next plan decides it. A lean store must not silently re-accumulate.
5. **Verify removal (structural, not eyeballed)** — run (`--project` takes the absolute project root: a relative path resolves inside the plugin, so the lint exits 2 for a store that exists):
   `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --project "<absolute project root>"`
   (zero findings required), then re-read each store file the drain wrote and confirm:
   - All promoted entries are removed
   - All archived entries are removed
   - Remaining entries are properly formatted
   - Category sections with no entries are removed (avoid empty sections)
   - Each file's header and instructions, where it has them, are preserved
6. **Verify LANDING — mandatory, and NOT step 5's check.** Step 5 proves entries left the store; it
   is blind to an entry removed whose knowledge reached no home. Run (`--surface <glob>` adds a home)
   `drain_audit.py <snapshot-dir> <base-ref>` — **the ref is not optional** (no ref exits 2), and which
   one is correct depends on whether the promotions are committed; reconcile `entries scanned`
   against the `### ` heading count of the snapshot directory's store files, then adjudicate every flagged row (exit 1 means rows to
   adjudicate) and, before the commit, check that every home goes into it: [§ Drain Landing Audit](references/consolidation-actions.md#drain-landing-audit).

### Phase 6: Cross-Reference Verification

After all changes are made, verify consistency across the project's AI infrastructure:

1. **Rule consistency** — For each new rule in AGENTS.md:
   - Grep all skill files for contradicting guidance
   - Grep every home the project's AGENTS.md names for stale references
   - Verify the rule doesn't duplicate an existing rule (different wording, same meaning)

2. **Skill consistency** — For each new or updated skill:
   - Verify it's listed in CLAUDE.md, or that its paste-ready line is on the operator's by-hand list
   - Verify no content overlap with other skills
   - Verify references are linked and accessible

3. **Emit the per-row verification table** — "verify consistency" without a deterministic
   checklist produces silent misses (the 2026-06-23 redistribution updated one Cursor rules file +
   kiro but missed a second Cursor rules file even though the mapping file listed it). For
   EVERY row of [references/cross-reference-targets.md](references/cross-reference-targets.md)
   whose trigger fired this run, output:

   | Cross-reference target | Checked? | Result |
   |------------------------|----------|--------|
   | `docs/onboarding/<feature>.md` | yes | updated / no-change-needed |
   | … one row per mapped target … | | |

   A target with no row is a miss — the table is the completion evidence, not a courtesy.

4. **Report any inconsistencies** found — these must be resolved before the consolidation
   is considered complete.

### Phase 6.5: Hypothesis Validation (via `hypothesis-validator`)

Close the feedback loop on `.ai/improvement-hypotheses.md`. The validator's Steps 1 to 4 and its
Step 7 ledger-state line already ran at the end of Phase 2, and their verdict table was approved
with the Phase 3 plan — no second prompt. Read `../hypothesis-validator/SKILL.md` and run the rest
here (one owner, multiple callers); Phase 6.5 keeps its Steps 6 and 8:

1. **Step 6** — write only the approved rows: each verdict with its `- **Resolution ({date}):** …`
   line, and the interim `Validation notes:` and DORMANT marks Phase 2 held back.
2. `REFUTED` verdicts carry its Step 6 follow-up (adjust/revert the change, any escalation with
   its owner and date, or why it stays) — a refuted-with-no-action row is an incomplete plan item.
3. **Step 8** — run the data-file lint it names (zero findings required; a NOTE is not a finding).
4. **Nothing is written here that the plan did not name.** There is no archive and no rotation, and
   the Meta-Synthesis is a plan item, never a post-approval side effect; what to do with a NOTE that
   only starts firing once this run's own verdicts land is in
   [references/consolidation-actions.md](references/consolidation-actions.md#hypothesis-lifecycle-in-the-plan).

### Phase 7: Changelog & Summary Report

**7a. Append changelog entry** — Read the `ai-changelog` skill and append a
`CONSOLIDATION` entry to `.ai/ai-changelog.md` summarizing all promotions, new skills,
rule additions, and archives from this consolidation run, with counts derived at the frozen tree (each difference from the approved plan named), the legacy buffer and the store files together, with the archived entries counted apart. Use the grouped format documented
in the ai-changelog skill, with its `- **Drained:** N entries` line, N the entries removed from the whole store (0 if the run drained none), and, under What, the run's cost in hours of session time and in the operator's minutes (a guess marked as one), which `task-learnings` quotes when it offers the next drain.

**7b. Record improvement hypothesis** — Read the `ai-improvement-tracker` skill
and evaluate whether the consolidation warrants improvement hypotheses (e.g., promoted rules
expected to reduce specific error classes, new skills expected to improve consistency).

**7c. Draft the summary** — using the template in
[references/analysis-report-template.md](references/analysis-report-template.md), including a
section listing every file modified during the consolidation. **Do not present it yet** — Phase 8
routinely changes what it says.

### Phase 8: Consolidation Critic (MANDATORY — via `consolidation-critic`)

Read `../consolidation-critic/SKILL.md` and run its eight checks over this run's own
output, then present the reviewed summary. It is a `review`-type skill, so invoking it from this
workflow does not violate the max-1-level nesting rule (same relationship as
`spec-driven-dev` → `plan-critic`).

This is not optional: it found 6 of 87 entries without a home in a drain that was believed complete.

Resolve every **Blocker** (deleted knowledge, a false claim already shipped) before reporting the
consolidation complete, and fold the critic's corrections into the Phase 7 changelog entry and
summary — including any headline figure the fixes invalidated. If a Blocker needs a decision only
the user can make, surface it at the top of the summary rather than reporting a clean run.

## Quality Gates

### Before promotion
- Every rule added to AGENTS.md must be grep-verified as not already present
- Every skill update must be read-verified against current SKILL.md content
- New skills must pass the skill-reviewer structural compliance checklist
- New rules must follow the imperative style of existing rules in the target section

### Before cleanup
- User has approved the consolidation plan
- All promotions have been executed successfully
- No entry is both promoted AND kept (mutually exclusive)

### After cleanup
- Every store file the drain wrote is valid markdown with no broken formatting
- No empty category sections remain
- Entry count across the store is reported (before → after)
- Cross-reference verification passed

## Error Handling

| Error | Recovery |
|-------|----------|
| Entry references deleted file/class | Mark as `STALE`, verify with `git log` if needed |
| Unclear if entry is covered | Default to `KEEP` — false negatives are safer than false positives |
| AGENTS.md section not found | Ask user where the rule should go |
| Skill update would exceed 500 lines | Move content to references/ instead |
| User rejects a promotion | Mark as `KEEP` and move on |
| Skill-reviewer finds Blockers in new skill | Fix before proceeding — do not skip validation |
| Cross-reference inconsistency found | Resolve before completing consolidation |

## Calibration Examples

Worked promote-vs-keep judgements (a good PROMOTE_TO_RULE, a good KEEP, and a premature
PROMOTE_TO_SKILL): [references/consolidation-actions.md § Calibration Examples](references/consolidation-actions.md#calibration-examples).

## Anti-patterns

- Do NOT promote entries that are too specific to one task or one-time fix
- Do NOT create new skills for single-use patterns — only for repeatable workflows or coherent knowledge bodies (3+ related entries)
- Do NOT merge entries that describe genuinely different insights even if in the same category
- Do NOT delete entries without user approval (the consolidation plan is the approval gate)
- Do NOT promote to both AGENTS.md AND a skill for the same rule — pick the authoritative home
- Do NOT route subsystem-specific gotchas or single-site invariants into AGENTS.md or skills —
  that re-bloats the always-loaded surface; use `PROMOTE_TO_README` / `PROMOTE_TO_COMMENT`
- Do NOT leave tombstone entries ("Promoted to: X") — delete promoted entries cleanly
- Do NOT skip skill-reviewer validation when creating new skills during consolidation
- Do NOT create editor-specific rule files; update one only where the project's AGENTS.md names it
