---
name: parallel-deep-research
description: >
  Run a parallel deep research with NO duplicated source analysis. Scopes the question, builds a
  deduplicated source manifest that assigns each source to exactly one owner (via
  research-source-planner), fans out one sub-agent per owner that analyzes ONLY its assigned sources
  (via research-source-claim), then synthesizes a cited report. Use when the user wants a thorough
  multi-source report with the sources divided across agents — "parallel deep research", "research X
  with multiple agents", "orchestrated research" — and yourself, outside another workflow skill, before you fan out any research or
  analysis wave over outside sources. Not for a question that one agent can carry: answer that in the session.
argument-hint: "<research question>"
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, Edit, Write, Agent, TodoWrite
metadata:
  type: workflow
---

# Parallel Deep Research — plan sources, fan out disjoint owners, synthesize

ultrathink

This workflow chains two task skills into one automatic run so that **no source is fetched or analyzed
by more than one agent**:
- [`research-source-planner`](../research-source-planner/SKILL.md) — builds the deduplicated,
  single-owner `source-manifest.md`.
- [`research-source-claim`](../research-source-claim/SKILL.md) — the protocol each owner sub-agent
  follows to work only its assigned sources.

It is the parallel, dedup-managed alternative to the built-in `deep-research` (which dedups only by
exact URL within its own run and assigns work implicitly, with no relevance-challenge or persisted
ownership). Detailed agent-prompt templates + the findings/report schemas live in
[references/orchestration.md](references/orchestration.md).

## When this skill activates
- The user wants a thorough multi-source research report AND wants the sources split across agents
  without overlap.
- "parallel deep research", "research X with multiple agents", "deep research without duplicate work",
  "orchestrated research", "fan out research on X".

## When NOT to use
- **Single-agent lookup / simple fact-finding** → search, read and answer in the session itself.
- **Trivial question** (1 owner suffices) → fanning out costs ~15× the tokens for no benefit; bail in
  Phase 1.
- Do **not** invoke another *workflow* skill from inside this one (max 1 level of skill nesting). The
  two skills above are *task* skills — fine to drive.

## Pipeline

`Scope → Plan sources (manifest) → Fan out owners → [optional Verify] → Synthesize`

### Phase 1 — Scope & size the fan-out
The research question is `$ARGUMENTS` (if empty, ask the user for it before proceeding).
1. If the question is underspecified (no scope/region/timeframe), ask 2–3 clarifying questions first —
   same discipline as the built-in deep-research.
2. Decompose the question into sub-questions / angles.
3. Size the owner count by complexity, at most 4 owners, and at most 6 agents in the whole run: the
   planner, the owners and any follow-up or verification agents count together (starting values, not
   calibrated; the Orchestration pack's `orchestrate/references/fan-out-budget.md` sets the same run
   cap). More than 4 owners, or more than 6 agents in the run, only after you gave the operator the
   token estimate and the decision and they agreed. An owner may carry
   several related angles. If the angles cannot be grouped into 4 coherent owners and no operator can
   answer in this run, keep the angles the decision depends on most, as many as 4 owners can carry,
   pass only those to the planner, and list each angle left out as a coverage caveat in Phase 5. Simple fact-finding → 1; direct comparison / a few
   facets → 2–4; broad/complex → 4. Fanning out costs ~15× the tokens of a single pass, so only proceed
   at **≥2 owners**.
   Write one line, `Decision: <what this report informs>`, and put it in the planner prompt (Phase 2) and
   in every owner prompt (Phase 3), right under the line that says the brief is the whole task: a fan-out
   with no decision to inform has no point at which to stop. There is no pilot owner: the planner assigns every source first and Phase 3 starts all
   owners in one message, so read the usage window before Phase 3 where the host shows one (with no reading,
   say so in Phase 5's caveats) and lower the owner count if it cannot hold them.
   **If 1 owner suffices, STOP the workflow** and answer the question in this session: search, read the
   pages and cite them yourself. Do not pass it to a research skill that the host brings along: such a
   skill can start any number of agents, with no cap and no estimate.
4. Fix the manifest path once — `.specs/<short-topic>/source-manifest.md` — and reuse the *identical*
   string in the planner prompt (Phase 2) and every owner prompt (Phase 3). Where a manifest with
   `status: done` already stands at that path, take another name: it is the record of the earlier run.
   Give the planner that run's report only when this run extends it, not when it is a second, independent look.
5. Before Phase 2, except on an account with no usage window (an API key, a cloud provider), look for
   another deep research run or large agent wave in this project: a `.specs/**/source-manifest.md`
   other than step 4's whose `status` is `draft`, `ready` or `in-progress` is a sign to ask about, not
   proof of a run. Ask the operator about it and about runs you cannot see, in another session or
   project: two or three deep runs started together used up a 5-hour usage window within 6 to 44
   minutes, twice, one pair 14 seconds apart in two projects, and a note that said "one at a time" had
   not stopped it. While one is active, start after it ends or the window resets, or earlier only on
   the operator's word. With no operator to ask, a sign alone does not hold the run back: start, and
   name it and the runs you cannot see in Phase 5's caveats.

### Phase 2 — Plan sources (build the manifest)
Spawn **one** planner sub-agent (Agent tool, `general-purpose`) that **reads and follows**
`research-source-planner/SKILL.md` + its references on the question (do not Skill-tool-invoke it — read
and follow, to avoid skill nesting). Pass: the question, the angles kept in Phase 1, the owner count from Phase 1 (the planner adds no owner), `mode: workflow`, the
fixed manifest path, and this constraint — **assign every kept source to exactly one owner (full static
assignment); do NOT leave an unclaimed pool**, because this orchestrator dispatches owners as subagents
and does not run the dynamic CAS claim loop, so a pooled row would silently go unworked. It returns the
manifest path + a summary (owner ids, kept/dropped/dup counts, plus any row it could not confidently assign).
- **Gate (verify independently — don't trust the self-report):** read the manifest yourself and confirm
  MECE directly — every `keep`, non-`duplicate_of` row has exactly one `owner` (no empty, no double),
  frontmatter `owners` matches the `owner` column set, **no `unclaimed` rows remain**, and counters
  match the table. If anything fails, send it back once with the specific defect, to the same planner (resumed; a planner
  started again counts in the run's cap). When it passes, set
  the manifest `status: ready`.

### Phase 3 — Fan out owners (parallel, disjoint)
Set the manifest `status: in-progress`. For each owner `O1..On`, spawn a sub-agent **in a single
message** (so they run concurrently). **Pre-fan-out check: that one message must contain exactly `n`
Agent calls — assert `count(spawned) == count(owners)` and do NOT split owners across turns. A partial
fan-out serializes the run and risks an owner silently going unspawned.** Each agent's prompt embeds the **filled consumer prompt block**
(`research-source-claim/assets/consumer-prompt-block.md` with `{{OWNER_ID}}` and `{{MANIFEST_PATH}}`
substituted) plus the findings-return spec from [references/orchestration.md](references/orchestration.md).
Because assignment is fully static (Phase 2), each owner uses the **zero-write static read path** — it
writes nothing to the manifest. Each owner agent:
- reads the manifest and works **only** its `owner` rows;
- fetches each `canonical_url`, resolves its `needs-more` rows (re-check / triangulate), records
  provenance;
- returns **structured findings keyed by manifest `id`** (claim, evidence, provenance, confidence),
  plus any late-discovered source under `handoffs` (which it must **not** analyze).

Owners never touch each other's rows, so there is no duplicated analysis — by construction, not by luck.

**An owner that stopped or came back empty has not "found nothing".** Resume it; where that is not
possible, start it once more, within the run's cap of 6 agents. While the usage limit that stopped it
still holds, wait for the reset, or stop there and say so. The rows of an owner that still brought
nothing back go into the report as **not read**, by `id`. On 2026-11-30 one limit stopped seven of
seven owners within nine seconds.

### Phase 3b — Reconcile handoffs (keep ownership disjoint)
Collect every owner's `handoffs` (sources they noticed but correctly did not analyze). For each:
canonicalize the URL (planner dedup L1) and check it against the manifest's existing `canonical_url`s —
**if it already exists as any row, discard it** (it's already covered; handoffs are expected to be
mostly no-ops *because* the manifest is already deduplicated). Append only genuinely-new survivors as
new Sources rows (you, the orchestrator, are the single writer). If a survivor is worth analyzing, run
**one** smaller disjoint fan-out wave (within the run's cap of 6 agents, with the planner and the owners
counted) over just those rows — append each new row already populated with
its assigned `owner` (static path; the wave owners write nothing); otherwise, or when the cap leaves no agent for the wave and no operator agrees to more, record them as
coverage caveats for Phase 5. Never analyze a handoff inline, and never give
two owners the same new row.

### Phase 4 — Verify (optional; off by default)
This workflow's job is disjoint **coverage**, not fact-checking — so verification is **off by default**
to keep cost down (don't import the built-in `deep-research`'s verify-everything cost structure just to
look equivalent). Run it when the user asks for rigor, or selectively on findings an owner flagged
**low-confidence** or that **two owners conflict** on. **Audit opt-in:** for an **audit /
source-credibility** run (goal = a trusted-source backbone, not just coverage), the caller SHOULD enable
verify on the `central` claims — but verify stays **off by default**; do not auto-trigger it from a fuzzy
"audit framing" guess (that risks a ~15×-cost misfire), the caller opts in per run. When you do verify, spawn 3 refute-briefed
verifiers per finding (one finding's verifiers per wave) and count them in the run's cap of 6 agents. The
planner and n owners leave 5 − n, so one finding's 3 verifiers fit only with 2 owners or fewer, and fewer
still after a restarted planner or a Phase 3b wave. When they do not fit, give the operator the token estimate first and verify
only after they agreed; with no operator to ask, verify only the findings whose 3 verifiers fit in what the cap leaves, and list each finding left
unverified as a Phase 5 caveat; use the `importance` rating to target `central` claims
first (verify *all* `central` findings only if the user wants built-in-style rigor). Verifier agents are
an explicit **read-only exception** to single-owner fetching: they MAY re-fetch the disputed source to
check it, but do not own it, write no analysis, and emit only a vote: `uphold`, `partly` with the corrected
wording, or `refute`. That is verification, not a second analysis, so ownership disjointness is unaffected.
Ask for `partly` by name: in earlier rounds 26% to 36% of the real claims came back so and 0 to 5 a round were
refuted outright, so a vote with two answers drops most of what a check finds. Two refutations of three kill
the finding; otherwise any `partly` rewords it, and Phase 5 writes the corrected wording (the narrower one when
two differ). Give at least one verifier a facts lens (does the source say it?) and one a judgment lens (does the
claim follow from it?). One round per finding is enough, since those rounds moved three verdicts one step toward
caution and none from reject to adopt. Check a finding again only when the first round reworded it and its
3 verifiers fit in what the cap leaves or the operator agreed to them; else print the corrected wording
with a Phase 5 caveat that no second check ran.

### Phase 5 — Synthesize
Merge all owners' findings into ONE cited report: group by theme, assign per-finding confidence, cite
sources by `id` → `canonical_url`, and list caveats (angles Phase 1 left out, handoffs Phase 3b did not analyze, findings Phase 4 could not verify within the run's cap, unresolved `needs-more`/`blocked` sources, sources read as an abstract alone, weak
`quality_tier`s), and the sources **not read** because their owner brought nothing back. When owners disagree, apply the conflict rule **verified evidence outranks prior
assertion**.

A quote in the report stands in one sentence with its manifest `id`. Then check the quotes of the report, and of
each file that an owner wrote, against the saved pages. It takes the Core pack; set `KIT_CORE_PLUGIN_ROOT` to its installed folder:
`uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit cite-check "<report or owner's file>" --quotes --texts "<the manifest's folder>/texts" --project "<absolute project root>"`.
Put a `changed-quote` right from the saved page, or take it out. At any exit, the caveats name each quote that the
output lists as not judged or not checked; without Core, or at exit 2 (no page saved, or no quote read), they say
that the quotes were not checked.

Then delete the `texts` folder: it holds other people's pages. A run that stops before this step leaves it on disk,
and it is never committed.

Finally set the manifest `status: done` (this orchestrator is the manifest's single writer
once fan-out completes).

## Output
- The synthesized, cited report, saved beside the manifest as `report.md`.
- The manifest path — the audit trail of which sources existed, who owned each, and what was
  dropped / deduped / blocked.

## What NOT to do
- **Don't skip the planner and fan out raw search hits.** That is just the built-in deep-research —
  you lose dedup, relevance-challenge, and disjoint ownership.
- **Don't hand an owner agent sources outside its `owner` rows.** The manifest guarantees
  disjointness; bypassing it reintroduces duplicate analysis.
- **Don't fan out a trivial question** (Phase 1: answer it in the session).
- **Don't invoke another workflow skill from here** (1-level nesting limit).
- **Don't let owner agents edit each other's output files or `_sources/`.**
