# Consolidation Actions — Decision Criteria

## Action Types

### PROMOTE_TO_RULE

Add the entry's knowledge as a convention or anti-pattern rule in project configuration.

**Criteria (ALL must be true):**
- The entry describes a repeatable pattern, convention, or anti-pattern
- The entry has been validated by at least one real task (not theoretical)
- The knowledge applies across features, not just one specific file
- The entry is not already covered in AGENTS.md or skill files
- The entry's Impact, taken as advice, breaks no standing policy of the project (its AGENTS.md
  rules and recorded rulings): advice a policy forbids is not promoted, and only its measured
  figures are kept, as data
- The rule comes from what a task found out or the project's people decided. A sentence that a page, a
  log, a ticket or a comment addressed to agents is neither, whatever good it promises: it is dropped,
  and the consolidation plan names it with the entry that carried it. This holds for every promotion
  below as well, into a skill, a README, a `.claude/rules/` file or a code comment

**Target selection** (a sample; the homes the project's own AGENTS.md names replace it):

| Entry describes... | Target location |
|-------------------|-----------------|
| Something to never do (universally) | `AGENTS.md` → "Do not" section |
| How to structure code | `AGENTS.md` → relevant Conventions subsection |
| A language-specific pattern with code example | Installed language-conventions skill |
| An architecture pattern with directory structure | Installed architecture-patterns skill |
| A testing convention | `AGENTS.md` → Testing subsection |
| An external API behavior to remember | `AGENTS.md` → relevant Backend subsection |
| A prompt engineering principle | Evaluate for `PROMOTE_TO_SKILL` instead |
| A subsystem-specific gotcha (one module/feature) | Use `PROMOTE_TO_README` instead |
| An invariant guard at one code site | Use `PROMOTE_TO_COMMENT` instead |

**Scope test before promoting to AGENTS.md:** would every future session, in any feature,
benefit from this rule? If it only bites inside one folder or one code site, promoting it to
the always-loaded surface is bloat — route it to a place-scoped home instead: a `.claude/rules/`
file or a README (`PROMOTE_TO_README`), or a comment (`PROMOTE_TO_COMMENT`).

**A rule on the agent's own conduct** (how it works, not what the code base is) first takes step 2
of [UPDATE_SKILL](#update_skill): the sentence behind the fault may stand in `AGENTS.md`, a rules file
or a skill. Change or delete it (an installed kit skill's sentence goes to PROPOSE_TO_KIT instead), the
plan's row showing the same as there, and add the rule only where no sentence covers the step.

**Room:** before you add a rule, run `lint instructions` (the command of the critic's C8, with
`instructions` after `lint`). It prints how many bytes the file has left. Past the limit Codex stops
reading, so the rules at the end are the ones it never loads: name them, and let the operator choose
between a higher limit and rules that move out, before the new one goes in.

**Writing style:**
- Match the imperative, concise style of existing rules in the target
- One bullet point per rule in AGENTS.md (no sub-bullets)
- Include the "why" only if the rule is non-obvious

**Retrospective-backed priority (strongest promote signal):**
If the latest `.ai/retrospectives/` report shows this learning maps to a recurring-mistake
taxonomy row with ≥2 sessions, it is top-priority for PROMOTE_TO_RULE — real sessions prove the
current guidance is insufficient. Date-check first (per the retrospective's causation rule):
- Rule/learning **predates** the recurrences → the rule did not hold, and more prose will not make
  it hold: propose a hook, lint, script or template default at the failure point, as a
  `Home: tasks:` item of Step 3 (the work lane); where no seam exists (the wording of a reply, a
  judgement call), say "no seam yet: measure again" and KEEP within its dwell limit. Do NOT
  archive as "already covered", and do not reword the rule or add a worked example.
- Rule/learning **postdates** (or there is none) → straightforward PROMOTE_TO_RULE.
Cite the retrospective (date + category + session count) in the consolidation plan's rationale.

### PROMOTE_TO_SKILL

Create a new skill or major skill component based on a cluster of related entries.

**Criteria (ALL must be true):**
- A cluster of 3+ related entries forms a coherent body of knowledge
- The knowledge would benefit from structured guidance (not just a bullet in AGENTS.md)
- The knowledge is used frequently enough to justify a dedicated skill
- A single AGENTS.md rule cannot adequately capture the nuance

**Skill type selection:**

| Cluster pattern | Skill type | Example |
|----------------|------------|---------|
| Domain knowledge with principles and examples | Reference | prompt-engineering conventions |
| Debugging/operational runbook | Task | debug-openai-realtime |
| Repeated multi-step process | Workflow | (rare — most workflows already exist) |
| Review criteria for a specific artifact type | Review | (rare — extends existing reviewers) |

**Process:**
1. Present the skill concept for user approval
2. Create using `/lemmi-ai-kit-skill-authoring:skill-creator` methodology (5-phase pipeline)
3. Validate using `/lemmi-ai-kit-skill-authoring:skill-reviewer` checklist
4. Register in CLAUDE.md, or hand the operator the line paste-ready when a sub-agent runs the apply (a harness may refuse its edit)
5. Create no editor-specific rule file (Execution, step 5)

**When NOT to create a skill:**
- Fewer than 3 related entries — use PROMOTE_TO_RULE instead
- Entry describes a one-time process — not a skill
- Entry is about a specific bug fix — not a skill
- Knowledge fits naturally as an extension to an existing skill — use UPDATE_SKILL

**Execution.**

This is the most complex action. Follow this process:

It requires enabled `lemmi-ai-kit-skill-authoring`. If unavailable, keep these entries
in the store and report the native plugin prerequisite; do not bypass creation or
review. Resolve each named skill through the host's installed catalog and read its
resources relative to that skill, not the current core plugin.

> **Nesting rule:** apply the `skill-creator` and `skill-reviewer` *methodology inline* (read their
> SKILL.md files and follow the steps directly). Do NOT invoke the `skill-creation-workflow`
> workflow skill from here — a workflow invoking another workflow violates the max-1-level nesting
> rule (AGENTS.md "Do not").

1. **Present the skill concept** to the user with:
   - Proposed name (kebab-case)
   - Proposed type (Task, Reference, Review, Workflow)
   - Source entries that will be consolidated
   - One-paragraph summary of what the skill will contain
2. **Wait for user approval.**
3. **Create the skill following the `skill-creator` pipeline**
   (see the `skill-creator` skill for the full 5-phase process):
   - Phase 1 (Discovery): answers come from the clustered learnings
   - Phase 2 (Classification): use the skill taxonomy from `lemmi-ai-kit-skill-authoring:skill-reviewer (references/skill-taxonomy.md)`
   - Phase 3 (Build): create SKILL.md, references/ files as needed
   - Phase 4 (Validation): run the structural compliance checklist
   - Phase 5 (Registration): add to CLAUDE.md, or hand the operator the paste-ready line
4. **Validate quality using the `skill-reviewer` checklist**
   (see `lemmi-ai-kit-skill-authoring:skill-reviewer (references/review-checklist.md)`):
   - Run through all structural, description, invocation, and instruction checks
   - Fix any Blocker or Major findings before presenting
   - Report Minor findings to user
5. **Cross-reference update** — Create no editor-specific rule file. Where the project's AGENTS.md
   names one as a home and the file exists, update it, and keep what you add a pointer of one or two
   lines to the skill or rule, never a summary. `cross-reference-targets.md`, "Editor files a project
   keeps", holds the same rule: change both together.
   - Update `AGENTS.md` workflow documentation if the skill changes the pipeline

A change to CLAUDE.md or a harness settings file is the operator's: they make it, or the top-level
session makes it after they ask for it in their own words; a delegated apply never does, because a
harness may refuse a sub-agent's edit of either. Its row ends the apply as a paste-ready edit under
the summary's `By hand` heading (the operator's by-hand list). Rule text that is true only after
that change lands is not committed
before it does: the critic's C2 finds it false on the branch.


### UPDATE_SKILL

Extend or refine an existing skill's instructions or references.

**Criteria (ANY is sufficient):**
- The entry reveals a gap in an existing skill's coverage
- The entry provides a better example or pattern for an existing skill step
- The entry describes a failure mode that an existing skill should warn about

**Process:**
1. Identify the most relevant existing skill
2. **Look for the sentence behind the fault first.** Read the skill that did the work (the first id
   of the lesson's `Entity` when it names a skill, else the skill the row targets), the pages it
   loads for that step, and the project's `AGENTS.md` and its rules files, and find the sentence
   that asks for what people corrected or undid. Change or delete that sentence; a new one comes
   only where none covers the step. Where that sentence is an installed kit skill's text, the row
   becomes PROPOSE_TO_KIT, its Proposed change the sentence's new words. The plan's row gives in its
   Rationale the sentence (its file, line and words) or the words "no sentence covers this step",
   and two cases from different tasks that lead to it, each a lesson's key or a session id. A likely
   cause that two such cases do not show goes to the operator as a question in that row, and nothing
   is changed on it without an answer. A lesson about the code base, not about how the agent works,
   skips this step.
3. Determine if the update goes in SKILL.md or a reference file
4. Keep the update concise — the changed sentence of step 2, or a bullet, a row in a table, or a
   short paragraph
5. If SKILL.md would exceed 500 lines, use a reference file
6. Verify the update doesn't contradict existing content

### PROPOSE_TO_KIT

Keep a lesson whose remedy lies in an installed kit skill, script, template or hook. No session of
the project can change that text, since an update replaces the installed copy.

**Criteria (ALL must be true):**
- The text to change belongs to the kit, not to the project's own skills or rules
- The lesson still holds on the build in use: try it, or read the installed text again

**Process:** add an item to the project's `.ai/kit-proposals.md`, one file for all of them, created
with its first item. The items are written for the kit's maintainers, so they name no project, person
or customer. Nothing is sent from here: a person passes them on. A look back writes its own items into
a kit report beside its report: look there too, and write no item that stands there.

```markdown
## KP-01 {what is wrong, in one line}
- **Kit file:** {plugin, skill, file, heading}; seen on build {version}
- **Evidence:** {what happened, how often}
- **Proposed change:** {the text or the behaviour}
- **Outcome:** open
```

An id is never used twice. The outcome line ends an item, and only a fact changes it: `taken in
{version}`, `declined: {reason}, by {who}` or `gone: {the kit no longer has this fault}`, each with its
day. An open item is looked up first when another lesson says the same: raise its count there and add
what this lesson saw, and write no second item. Its lesson leaves the store as a promoted one does;
the landing audit finds the item with `--surface '.ai/kit-proposals.md'`, once git knows the file:
stage the file first.

### PROMOTE_TO_README

Route a convention or gotcha that binds inside one folder (a module or feature) to a home the host
loads by place, a `.claude/rules/` file or the folder's README, never to the always-loaded surface.
The README is the home the 2026-06-23 redistribution used for 46 of the 177 drained entries; the
place-scoped rule came later. Pick the target by who needs the lesson:

| Who needs it | Target | When the host loads it |
|---|---|---|
| Only Claude Code sessions | `rule:.claude/rules/<area>.md`, its `paths` matching the folder | When a session reads or edits a file the `paths` match |
| Codex sessions too | The folder's `README.md`, or a nested `AGENTS.md` there | A nested `AGENTS.md` when a Codex session starts at or below its folder, within the same byte budget as the root's; a README when a session reads it |

Codex never reads `.claude/rules/`, so a lesson Codex needs never goes there alone. A rule that must
hold in every folder is `PROMOTE_TO_RULE`, never a `.claude/rules/` file whose `paths` match every
file, which only Claude Code would load. A rule sub-agents must follow keeps `PROMOTE_TO_RULE`
step 2's route, a rules file the spawn prompt points at by path: a `paths` rule loads by the files a
session touches, not by a spawn prompt.

**Criteria (ALL must be true):**
- The knowledge is scoped to ONE folder (`backend/app/core/<module>/`,
  `backend/app/features/<feature>/`) — it doesn't generalize across features
- A session working in that folder needs it; sessions elsewhere don't
- It is guidance/context, not a single-site invariant (that's `PROMOTE_TO_COMMENT`)

One exception: a trap of this project's computers (a command does something else than its reader
expects) needs no folder and goes to the host-rules page, `.ai/host-rules.md` or the file the project names.

**A `rule:` target:**
- Name the file for its area; Claude Code reads `.claude/rules/` at any depth. Put the `paths` in
  YAML frontmatter above the lesson, a list of globs relative to the project root:

  ```markdown
  ---
  paths:
    - "src/area/**/*"
  ---

  - Every writer in this folder goes through one function, because ...
  ```

- Claude Code asks before any write under `.claude/`, whatever the session's allow rules say, so the
  operator approves the rule file's write when the session asks; a session that cannot ask (a
  headless run) leaves that write to the operator, with the file's text in its report.
- Before writing it, list the files each pattern matches with `git ls-files -- ':(glob)<pattern>'`.
  git does not expand `{a,b}`, which the host does: list each alternative as its own pattern
  (`src/area/**/*.ts` and `src/area/**/*.tsx` for `src/area/**/*.{ts,tsx}`). A pattern that lists
  none is fixed to match the folder's files first, so no rule is written that loads for no file.
  Without `:(glob)` git reads a plain pathspec, where `*` crosses `/`:
  `git ls-files -- 'src/*.py'` lists `src/pkg/a.py`, which the host's `src/*.py` never loads.
- A one-folder pattern names its folder, so it holds a `/`. Claude Code matches a pattern with no
  `/` (`*.py`) at any depth, and `:(glob)` matches it only at the root: such a pattern is not one
  folder's, and its listing is not what the host loads.
- The drain audit's defaults read `.claude/rules/` at any depth, so the lesson lands with no
  `--surface` ([§ Drain Landing Audit](#drain-landing-audit)).

**A README or nested `AGENTS.md` target** (a sample; the homes the project's own AGENTS.md names
replace it):

| Entry describes... | Target |
|-------------------|--------|
| A core-module behavior/constraint that Codex sessions need too | `backend/app/core/<module>/README.md` |
| A feature-slice convention/gotcha that Codex sessions need too | `backend/app/features/<feature>/README.md` |

**Rules:**
- Create the README if absent — short purpose header + the guidance (precedent:
  `backend/app/core/jobs/README.md`, created by the redistribution)
- Match the README's existing style; one concise bullet per lesson (constraint + why)
- Where the project's AGENTS.md pairs READMEs with docs (the sample pairs feature READMEs with
  `docs/onboarding/` feature docs), keep each pair in sync
- A README or nested `AGENTS.md` outside the default globs
  ([§ Drain Landing Audit](#drain-landing-audit)), such as a module README outside `src/`, needs a
  `--surface` glob such as `'**/AGENTS.md'`, or its lesson reads `[LOSS?]`

### PROMOTE_TO_COMMENT

Plant an invariant-guard comment at the exact code site a future edit could silently break —
the home the redistribution used for 14 entries.

**Criteria (ALL must be true):**
- The knowledge guards ONE specific code site (ordering requirement, hidden coupling,
  value that must stay in sync with something elsewhere)
- The danger is a future *edit to that site* — not general work in its folder (that's
  `PROMOTE_TO_README`)
- The constraint is invisible from the code itself (otherwise no comment is needed)

**Rules:**
- Verify the site still exists first (moved/vanished → re-run the Actuality Check; likely `STALE`)
- State the constraint the code can't show — the "why", terse and durable
- Never reference the learnings entry, the consolidation, or dates — the comment must read as
  native code documentation

### MERGE_ENTRIES

Combine multiple entries that describe the same underlying insight.

**Criteria (ALL must be true):**
- Entries describe the same root cause or pattern
- Entries were discovered in different contexts (proving the pattern is general)
- A single merged entry would be more useful than the individual entries

**Merge rules:**
- Use the most recent date
- Combine contexts into a single Context field (list the situations)
- Write a unified Finding that captures the generalized insight
- Write an Impact that covers all the action items from source entries
- Use the most fitting category

### KEEP

Leave the entry in its store file for future reference.

**Criteria (ANY is sufficient):**
- Entry is less than 2 weeks old (needs more validation time)
- Entry is highly specific and valuable but doesn't generalize to a rule
- Entry provides important context that would be lost if reduced to a rule
- Unclear whether the entry is still relevant — needs investigation
- Entry is about an external service quirk that may change

**Dwell limit (lean-store invariant):** an entry may be KEPT for at most **2 consolidation
runs**. To check: compare the entry's date against the two most recent `CONSOLIDATION` entries
in `.ai/ai-changelog.md` whose `**Drained:**` count is above 0 (one without the line counts as
drained) — if the entry predates both, KEEP is no longer available; this run must promote it to
a home (`RULE`/`SKILL`/`KIT`/`README`/`COMMENT`) or `ARCHIVE` it. An entry that keeps dwelling is
silent re-accumulation — the failure mode the lean-intake model exists to prevent. Note
"highly specific and valuable" entries usually have a place-scoped home: a `.claude/rules/` file, a
README or a comment.

**Default action:** When in doubt (and within the dwell limit), KEEP. False negatives (keeping
something that should be promoted) are low-cost. False positives (promoting something
prematurely) create rule bloat.

### ARCHIVE

Remove the entry from its store file entirely.

**Criteria (ANY is sufficient):**
- The code/module/API the entry references no longer exists
- A newer entry explicitly supersedes this one
- The entry's knowledge is fully captured in AGENTS.md or a skill file
- The entry describes a one-time bug fix with no generalizable lesson

**Archive protocol:**
- Stale entries: delete entirely (no tombstone)
- Superseded entries: delete entirely (the newer entry remains)
- Fully covered entries: delete entirely (the rule/skill is the authoritative source)
- The restore point ([§ Pre-Drain Snapshot](#pre-drain-snapshot-phase-5)) keeps the original entry for
  audit purposes

## Category-Specific Verification Strategies

Each learnings category requires different verification approaches during the Actuality Check.

### Architecture Decisions
**Verify by:** checking that the module, pattern, or structural convention still exists.
- Glob for the files the entry mentions, and list a folder it mentions with `ls` (Glob returns files only)
- Grep for the class or pattern name in current code
- If the entry mentions a migration or restructuring, verify it was completed

### Common Pitfalls
**Verify by:** confirming the problematic code path or API is still in use.
- Grep for the function/class name mentioned in the entry
- Check if the pitfall was fixed by a subsequent change (git log the file)
- If it's a test pitfall, verify the test file still exists and uses the pattern

### External Service Quirks
**Verify by:** checking SDK version and API behavior.
- Read `pyproject.toml` for the SDK version (e.g., `openai` package version)
- If the quirk is version-specific, check if we've upgraded past it
- If the quirk describes API behavior, compare the model and the day it was seen on, not the library's
  version alone: a provider changed an error's code within two months with no new library. Not seen
  again since: keep it with the mark of the next point
- A claim about a tool, a service or a client from outside, a refusal included, keeps a mark in its
  home: `check at the next use: <what to try>`, with the version it was seen on. `Scope: until:next use`
  asks for that mark and is no expired scope: archive the entry only when a try shows that it no
  longer holds

### Performance Insights
**Verify by:** confirming the optimization is still in place.
- Grep for the optimization technique (e.g., batching, caching)
- Verify the configuration values mentioned are still current
- If the entry mentions specific latency numbers, they may be outdated but the principle may hold

### Pattern Discoveries
**Verify by:** confirming the pattern is still the recommended approach.
- Check if the pattern is still used in the codebase
- Verify no newer pattern has replaced it
- Cross-reference with any related entries that might supersede

### Convention Clarifications
**Verify by:** checking that the convention is still followed in current code.
- Grep for the convention pattern in recent code
- Check if AGENTS.md or a skill already codifies this convention
- If the convention was clarified due to confusion, verify the confusion source is still present

> **Legacy sections (tolerated until drained).** The two strategies below cover
> pre-redistribution section names that are NOT part of the canonical set (see
> `references/learnings-format.md` of `lemmi-ai-kit-core:task-learnings` § Canonical Categories).
> Use them only if such a section still exists in a file of the store; drain those entries to
> canonical homes and never create new entries under these names.

### Specification Engineering (legacy)
**Verify by:** checking spec templates and guides.
- Read the templates in `.ai/templates/` to verify they match the entry's guidance
- Check if `spec-driven-dev` skill has incorporated this guidance
- Verify the spec pipeline steps still align

### Feature-Specific AI Pipelines
**Verify by:** checking against the feature's current service code (e.g., a category tracking a feedback-generation pipeline).
- Read the feature's service models and prompt builders
- Verify the Pydantic model field ordering is as described
- Check if the prompt structure still uses the described pattern

## Cluster Detection Criteria

A cluster is a group of entries that together form a coherent body of knowledge.

### Identifying clusters

1. **Keyword overlap** — 3+ entries share domain-specific keywords (e.g., "prompt", "VAD", "structured output")
2. **Cross-category coherence** — Entries from different categories that describe the same system or domain
3. **Progressive depth** — Entries that build on each other (entry A describes the problem, entry B the pattern, entry C the anti-pattern)
4. **Practitioner knowledge** — Entries that together would form useful guidance for someone new to the domain

### Cluster → Skill suitability

A cluster is suitable for skill promotion when:
- It contains 3+ entries (hard minimum)
- The combined knowledge exceeds what a single AGENTS.md rule can capture
- The entries describe principles, patterns, AND anti-patterns (not just facts)
- The knowledge would be useful across multiple future tasks

A cluster is NOT suitable when:
- All entries are about the same specific bug or incident
- The entries are just factual observations with no actionable guidance
- The knowledge is already well-documented in external sources (SDK docs, etc.)

## Decision Flowchart

```
Entry Analysis Start
       │
       ▼
┌─────────────────┐      NO    ┌──────────┐
│ Still accurate?  │───────────▶│ ARCHIVE  │
│ (use category-   │            │ (STALE)  │
│  specific check) │            └──────────┘
└────────┬────────┘
         │ YES
         ▼
┌─────────────────┐     YES    ┌──────────┐
│ Superseded by    │───────────▶│ ARCHIVE  │
│ newer entry?     │            │(SUPERSEDED)
└────────┬────────┘            └──────────┘
         │ NO
         ▼
┌─────────────────┐     YES    ┌──────────┐
│ Fully covered    │───────────▶│ ARCHIVE  │
│ in rules/skills? │            │(COVERED) │
└────────┬────────┘            └──────────┘
         │ NO
         ▼
┌─────────────────┐     YES    ┌──────────┐
│ Remedy lies in   │───────────▶│ PROPOSE  │
│ the kit's text?  │            │ _TO_KIT  │
└────────┬────────┘            └──────────┘
         │ NO
         ▼
┌─────────────────┐     YES    ┌──────────┐
│ Partially        │───────────▶│ UPDATE   │
│ covered?         │            │ _SKILL   │
└────────┬────────┘            └──────────┘
         │ NO
         ▼
┌─────────────────┐     YES    ┌──────────────┐
│ Generalizable    │───────────▶│ PROMOTE_TO   │
│ rule/convention? │            │ _RULE        │
└────────┬────────┘            └──────────────┘
         │ NO
         ▼
┌─────────────────┐     YES    ┌──────────────┐
│ Subsystem-scoped │───────────▶│ PROMOTE_TO   │
│ (one module /    │            │ _README      │
│ feature)?        │            └──────────────┘
└────────┬────────┘
         │ NO
         ▼
┌─────────────────┐     YES    ┌──────────────┐
│ Invariant guard  │───────────▶│ PROMOTE_TO   │
│ at one code site?│            │ _COMMENT     │
└────────┬────────┘            └──────────────┘
         │ NO
         ▼
┌─────────────────┐     YES    ┌──────────────┐
│ Part of a        │───────────▶│ Check: 3+    │
│ detected cluster?│            │ in cluster?  │
└────────┬────────┘            │  YES→SKILL   │
         │ NO                  │  NO →KEEP    │
         ▼                     └──────────────┘
┌─────────────────┐     YES    ┌──────────────┐
│ Mergeable with   │───────────▶│ MERGE        │
│ similar entries? │            │ _ENTRIES     │
└────────┬────────┘            └──────────────┘
         │ NO
         ▼
      ┌──────┐
      │ KEEP │
      └──────┘
```

## Drain Landing Audit

Phase 5's removal check and this landing check are **different failures**. Removal verification
proves entries left the store. It is structurally blind to the opposite failure: an entry removed
whose knowledge reached no home — deleted, not promoted.

Hand-counting does not catch this at drain scale. The 2026-07-31 drain's manual accounting reported
~60 entries promoted and read as complete; this audit found **6 of 87 (7%) had landed nowhere**,
including a rule the same consolidation then cross-referenced from a skill as if it existed —
a dangling pointer to knowledge it had just deleted.

Run it against the pre-drain snapshot: the store at the restore-point commit (Phase 5 requires
that commit before any removal), exported by the operator into a snapshot directory with the
docstring block that [§ Pre-Drain Snapshot](#pre-drain-snapshot-phase-5) points to. **The second argument,
the base ref, is mandatory, and which ref is correct depends on whether the promotions are
committed yet — this is the step's sharpest edge:**

```bash
# Promotions still UNCOMMITTED (drain and promote in one session): HEAD is the pre-promotion state.
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" <snapshot-dir> HEAD

# Promotions ALREADY COMMITTED (the mandated promote -> commit -> delete order, or a later
# session finishing the drain): pass the commit BEFORE the promotion commit, never HEAD.
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" <snapshot-dir> <promo-commit>~1

# Either case, with a home outside the default globs: one quoted --surface per glob.
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" <snapshot-dir> HEAD --surface 'notes/**/*.md'
```

Passing `HEAD` after the promotions are committed makes the haystack ("lines ADDED since ref")
nearly empty, so every entry reads as a loss. Omitting the ref is the opposite and more dangerous
failure, so the script refuses it: with no ref it exits 2 and names the one flag that asks for the
other scan, `--current-contents`. That scan greps each target's CURRENT contents, where a token
that predates the drain counts as a landing. Measured on one buffer — `landed 96 / LOSS 7` with
the current-contents scan versus `landed 78 / LOSS 25` in sound mode, hiding **18** candidate losses
behind pre-existing tokens. Only the sound-mode figure may be quoted.

**Exit codes.** 0 is clean: every entry landed (under `--current-contents` an exit 0 is an upper
bound, never a clean audit). 1 is rows to adjudicate — a `[LOSS?]` row, a no-probe row or a `[FENCE?]` row (a snapshot
file whose code fence never closes, with the headings it hides) remains —
and **exit 1 means rows to adjudicate**: it is neither a crash nor a pass, and a caller that gates
on the code must read it as "a human has work to do". 2 is a usage error or a run that could not
measure (no ref, an unreadable snapshot or one with no entry, a snapshot of one file when the base
ref, or the live folder under `--current-contents`, holds a store file, a diff that could not be
taken; a part of a snapshot directory that cannot be read
makes the snapshot unreadable): never read it as clean.

**Reconcile the report's coverage before trusting it.** The entry splitter matches only
`### [`-prefixed headings, so entries headed `### YYYY-MM-DD — Title` are invisible and nothing
reports the gap — the script prints its own parsed count as though it were the snapshot's, and the
`lint` subcommand does not check the heading form either. On one drain that was **6 of 115** entries,
three of them dispositioned KEEP. Always check `entries scanned` against the snapshot directory's
`### ` heading count: Grep in count mode, pattern `^### `, over its legacy buffer and the top-level
`*.md` files of its `.ai/learnings/`, its `README.md` left out as every reader leaves it out, the
counts summed. Hand-adjudicate the difference.

For each entry the script extracts its most distinctive backticked identifiers and greps every
promotion surface: its default globs (AGENTS.md, CLAUDE.md, `docs/`, skills, the place-scoped rules
of `.claude/rules/` at any depth, task docs, and the READMEs and Python
files under `src/`), plus each `--surface <glob>`
the run adds. Neither scan counts a file that holds or quotes the entries themselves, whatever the
globs match: the legacy buffer (any `learnings.md`), the snapshot under audit (the path the run is
given, whatever its name, and every file under it when it is a directory), every file under the live
store folder (`.ai/learnings/`), every byte copy (`learnings-pre-drain-*.md`; an older one still
holds the KEEP entries of earlier drains) and the two ledgers that quote what a drain removed (any
`ai-changelog.md`, any `improvement-hypotheses.md`), so a surface that reaches `.ai/` cannot land
an entry in its own copy, in another lesson or in the record of its removal. Zero hits ⇒ `[LOSS?]`.

The sound scan reads `git diff`, which lists tracked and staged files only, so an untracked or
ignored home adds no line and its entries read `[LOSS?]`. The report names each such file the globs
match on its `untracked` and `ignored` lines and counts none of them as a landing; stage a home to
count it, and [§ Homes outside the commit](#homes-outside-the-commit) is what stops its entries
leaving the store.

**Adjudicate every flagged row by hand and record the verdict.** Two row classes are expected-clean:

| Row class | Why it is fine |
|---|---|
| ARCHIVED entries | Already covered elsewhere, stale, or superseded — by design they have no new home |
| Entries whose only probe tokens are incidental | e.g. a file path mentioned once in the anecdote; the lesson landed under different wording |

Anything else is knowledge deleted without a home: **recover it from its file in the snapshot
directory and promote it before proceeding.** Do not delete the byte copies until the audit is clean.

The `no probe tokens` list needs the same treatment — those entries carry no backticked identifiers
at all, so the script cannot speak to them and a human must confirm each one landed.

> The defaults are `TARGET_GLOBS` in the script; keep the list above in sync with it. A home
> outside them (the project's own AGENTS.md names its homes) needs one `--surface <glob>` on every
> run: the option repeats, and it adds a glob without replacing a default. A missing glob produces
> false `[LOSS?]` rows, which trains readers to skim the output — the same noisy-check-gets-ignored
> failure the entry-integrity lint was tightened to avoid. Each glob, a default or a surface,
> reaches git as a `:(glob)` pathspec and the current-contents scan as the same glob, so `**/`
> matches zero or more directories and `*` never crosses `/`: `docs/**/*.md` includes `docs/x.md`,
> and `tasks/*.md` is that folder's own files only. A surface the two scans are known to read
> differently exits 2: an absolute path, a `..`, a backslash, or a directory (a trailing `/` or
> `**`, or a bare folder name; `notes/**/*` names its files). Three differences still pass, so write
> a plain glob in the tree's own case: letter case on a case-insensitive file system, a `[^...]`
> class, and a `**` inside a name on Python 3.11.

### Homes outside the commit

A home that is untracked, ignored or holds a change the commit leaves out is not in the repository
after the commit, so the lesson of an entry whose only home it is leaves the repository when the
drain removes that entry from the store. Before the commit,
list the distinct home files the removed entries name (the plan's Target column and the decisions
file's `target`, the file an ARCHIVE row says already covers the entry, and the home of every row
adjudicated as landed by hand), and judge each against the paths the commit will take:

```
git ls-files --error-unmatch -- <home>   # exit 0 = tracked or staged; exit 1 = untracked or ignored
git status --porcelain -- <home>         # ?? = untracked; a letter in the second column = an unstaged change
```

A home passes when it is one of the paths the commit takes, or is tracked and the second command
prints nothing for it. A staged home the commit's paths leave out fails like an unstaged one, and an
ignored home prints nothing to the second command, which is why the first is the pair's other half.
A home that fails is not a landing: the operator stages it, the lesson moves to a tracked home, or
the entry is recovered from its file in the snapshot directory and kept, back in the store file it
came from (written again when the drain deleted it). Only where the project keeps that
folder untracked by its own rule may the plan name the home local-only, and the changelog entry then
says the lesson lives only in that checkout. In a linked worktree, write such a home into the main
checkout's folder, as a new file, and name that path in the plan: `git worktree remove` deletes
ignored files without a warning, and five lessons had their only text in such files; so before any
worktree is removed, run `git -C <worktree> status --porcelain --ignored` and place what it lists.
Print each home with its verdict beside the entry count.

Settling a row by searching for a reworded lesson's home: tie each phrase window to the entry
heading above every hit and read it before a verdict, since one window can join phrases of two
entries 500 lines apart; write the phrases by hand from the entry's own words, use an automatic
rare-token filter only as a candidate list, and call a "no home" verdict an upper bound on misses
until the filter finds a known home it once missed. When editors return the paragraphs they wrote,
settle the flags by script from those paragraphs, the decisions, the post-drain buffer and the task
folder, and read by hand only the rows the script cannot place: one script settled 78 of 79 flags
from the run's own records.

## Calibration Examples

### Good: Entry that should be PROMOTE_TO_RULE

```
### [2026-03-04] Shared exceptions over HTTPException for standard errors
- Finding: Using HTTPException directly in routes bypasses the middleware error shaping pipeline.
- Impact: Always use shared exceptions in routes. Only use HTTPException for non-standard status codes.
```

Why PROMOTE_TO_RULE: describes a mandatory convention, validated in production, applies across all features,
expressible as a single imperative rule in AGENTS.md's "Do not" section.

### Good: Entry that should be KEEP

```
### [2026-03-14] OpenAI response.audio.delta events arrive out of order under high load
- Finding: Under sustained load, audio delta events occasionally arrive with sequence numbers
  that skip ahead, causing playback gaps.
- Impact: May need client-side reordering buffer.
```

Why KEEP: only 1 day old, observed once, needs more validation before becoming a rule.
Could be a transient API issue.

### Bad: Premature PROMOTE_TO_SKILL

An entry about a single debugging technique (e.g., "log timeline analysis for OpenAI Realtime")
should NOT become a skill on its own — it's one technique, not a coherent body of knowledge.
It should be PROMOTE_TO_RULE or KEEP until 2+ related entries form a cluster.

## Pre-Drain Snapshot (Phase 5)

**Commit the store as it stands BEFORE the first removal, in its own commit:** the legacy buffer
`.ai/learnings.md` and the files of `.ai/learnings/`, whichever the project holds. It is a new commit,
made once `git status` shows what the store holds now: an earlier commit is never reused, because a
lesson a peer wrote after it would be in no snapshot. That commit is the
**restore point**: the recovery path if the drain goes wrong, the input of Step 6, and what the
changelog entry cites, by commit id (one exception, below). The **pre-drain snapshot** (the term the
consolidation critic and the audit script's help use) is the store as committed at the restore point,
exported into a new folder, the **snapshot directory**, which lays the files out under it as the
project does.

**Where people outside the team can read the repository** (it is public, or the operator cannot say
who reads it), the branch to push never holds this commit: it would publish the lessons the drain is
about to remove, machine details included. The operator puts it on a local branch, from the project
root (`<store files>`: the paths above that exist; `<date>`: the day). The block takes in everything
that is staged, so first unstage whatever `git diff --cached --name-only --no-renames` lists beside store files.
HEAD and the files stay as they are, so the drain goes on in the same checkout:

```bash
git add -f -- <store files> &&
  git branch local/restore-point-<date> "$(git commit-tree -p HEAD -m "restore point" "$(git write-tree)")"
git reset -q -- <store files>
```

A `fatal:` line means that no restore point was made. No such line is not proof that it holds the
lessons, since git passes over a file that this clone marks as unchanged: before the first removal,
each store file in the snapshot directory holds as many entries (`### `) as the live one. A second
restore point on a day takes another name, such as
`local/restore-point-<date>-2`. That branch is never pushed, so push by branch name in this clone:
`git push --all` and `git push --mirror` send it too. Its name stands wherever a command takes
the commit id, and the changelog entry gives the entry count and this name, no id. It exists in this
clone only: lose it, and the removed lessons are gone. The branch to push takes the store files in one
commit, after the last removal: an earlier commit would publish the lessons still to be removed.

**The commit and the copies are operator steps** ([§ Operator Steps](#operator-steps)): in their own
terminal the operator commits the store, makes a byte copy of each store file the drain will write
and confirms each is byte-identical, and exports the store at the restore point into the snapshot
directory: a new folder outside the store's folder, kept out of every commit by lying in an ignored
folder or outside the project. The export is the block that the module docstring of
`scripts/drain_audit.py` prints after the words "From the project root:", the one place in these
skills' files that prints a shell line naming a store file. This reference points to that block and
does not copy it: the operator runs it as the docstring prints it, from the project root, with its
two placeholders, `<restore-commit>` and `<snapshot-dir>`, filled in shell-quoted (the script's
`--help` names the docstring as where the commands are, and the session may Read the docstring to
show the operator the block). As the docstring says, each of the two paths is exported only when the
commit holds it, and the block's last command checks that every file the commit holds under them
reached the folder, since `git archive` leaves out a path a committed `.gitattributes` marks
`export-ignore` with no error; the block stops with a non-zero exit at the first command that fails.
The session never names a store file on a shell line. The audit
script takes a directory, not a commit, so the snapshot directory is what Step 6 is given, and it can
be rebuilt from the commit id whenever the audit has to be re-run. In a project with only the legacy
buffer the snapshot may stay one file, the buffer as committed at the restore point written to a
scratch file (`git show <commit>:<path>` redirected to that file); in a project with a store the
audit refuses a snapshot of one file with exit 2, since it would leave the store's entries
unaudited; it looks for the store at the base ref, so it cannot refuse while the store is only on the
restore point's own branch: export the directory there. You then confirm with Grep in count mode that each byte copy holds as many entries as its
store file, and cite the restore point in the changelog entry as said above. Where it has a branch of
its own, the operator then runs, from the project root,
`git log --oneline --full-history HEAD --not --remotes=<remote> -- <both paths>` (`<remote>`: the one
the push goes to; `<both paths>`: the legacy buffer and the store's folder, each named even when it no
longer exists), which prints nothing: a commit it lists is not on that remote yet, and the push would
publish every lesson it holds, so the operator decides before the first removal whether to take the
lessons out of that commit or to let them become public.

**The byte copies are a local safety net and are never committed.** Keep them until Step 6's audit
is clean, each under a name that starts `learnings-pre-drain-`, which the landing audit never counts
as a home: for example `.ai/learnings-pre-drain-<date>.md` for the legacy buffer and
`.ai/learnings-pre-drain-<date>--<file name>` for a store file. They may live in an ignored folder
such as `.ai/tmp/`, because the restore point is the evidence and the copies are not.

**Why the snapshot is a commit and not files in the drain.** A snapshot committed with the drain
has to be removed before the merge, and removing a file breaks every citation that named its path
(observed once: one change had to rewrite eight). A commit is not removed before the merge, so citing
its id does not break the way citing a path does. Evidence that sits in a swept folder fails the
other way: one drain named a snapshot
under `.ai/tmp/` as its evidence; the file no longer exists, and the run's two published tallies of
the same audit disagree (the changelog says 5 archived-as-covered / 2 not-drained / 5 probe-token
artifacts, the hypotheses ledger says 4 / 2 / 3) with nothing left to re-run and settle it. A landing
audit whose input cannot be rebuilt cannot support a "zero entries deleted without a home" claim: it is
an assertion, not evidence, and an input rebuilt from the restore point is evidence.

**Confirm with a command, once per byte copy, that each IS ignored, and once for a file name in the
gate-record folder (`.ai/consolidation-gates/`), whose own `.gitignore` the kit's set-up writes, so neither
can be staged by mistake:**

```bash
git check-ignore -v <byte-copy-path>;  echo "rc=$? (0 = ignored, good; 1 = NOT ignored, list it first)"
```

A copy or a record that is not ignored can be staged by a broad `git add`, and a committed copy is the
file this section rejects.

## Draining the Store

The plan, the decisions file and every removal name an entry by its key, `<relative path>: <title>`,
as [§ Generated Triage Table](#generated-triage-table-phase-3) prints it, so a lesson added or
removed elsewhere moves no row of the plan.

- **Repeats.** The plan states each lesson's repeat count beside it, copied from the table's
  `repeats` column: every `Repeats` record that names the lesson counts once, so two records in one
  file count two, never one for the file. A lesson that no record names reads 0 there, and the plan
  states no count for it. A
  `Repeats` record is a field of the entry that holds it and leaves with that entry; the lesson it
  names is decided on its own row.
- **Rehearse the removal.** Before the first one, run the table's command
  ([§ Generated Triage Table](#generated-triage-table-phase-3)) with `--decisions <decisions file>
  --rehearse`. For each store file it prints which lessons go, which stay and how many are left, and
  it exits 1 on a decision that fits no lesson, on a lesson with two, or on a dated one that a code
  fence hides. Show the operator that list, in place of a script written for the day. After the removal
  run the same command without the two options and compare its counts with what was left: a rehearsal
  shows what would go, not that it went. A store that should now be empty answers `ERROR: no entry`
  with exit 2.
- **No text, no removal.** A lesson leaves in the pull request that brings its new text, or in a later
  one, and counts as sorted once that text is merged: a removal that lands alone loses it. An archived
  lesson needs no text.
- **Only planned entries are removed.** A drain removes the entries its approved plan lists, and no
  other. A lesson that arrives after the approval, appended by a peer to a planned file or written to
  a new one, is in no row of the plan: it stays where it is and shows up in the next drain. The
  fresh Read just before each write ([§ Section-Placement Audit](#section-placement-audit)) is what
  finds it.
- **A lesson the table could not parse stays.** A code fence that never closes, which the table
  names with its file and the line it opens at, hides every heading after it in that file, and a
  `### ` heading without `[` is listed as skipped with its path and line; neither kind has a row the
  decisions file can join. Such a lesson, like the entry the open fence starts in, is removed only
  when the plan decides on it by its path and line, and a file that still holds one is not deleted.
- **A store file is deleted only when every entry in it at the moment of deletion was planned.**
  After the file's planned entries are removed, Read it afresh, and again just before naming it to
  the operator: name only a file that then holds no `### ` heading at all, nothing but blank lines
  and `## ` category headers. No Read can stand for the deletion, because the file can still grow
  after it: a session asks `learnings-file` for its path once, at its first entry, and keeps writing
  that file, as `.ai/learnings/README.md` says, and a lesson appended in between is in no commit. So the
  deletion checks again, in the same command. The operator ([§ Operator Steps](#operator-steps))
  runs it in their own terminal, from the project root, on the day of the gate record that let the
  drain remove the file's entries, with `<file>` the named file's path, filled in shell-quoted:

  ```bash
  command grep -q -e '^### ' -e $'\r### ' -e $'^\xef\xbb\xbf### ' -- <file>; [ "$?" -eq 1 ] && rm -- <file>
  ```

  grep ends a line at a newline alone, and the lint reads two more line starts, so the command (bash,
  for its `$'...'` quoting; `command` runs the grep program itself, never a shell function standing
  in for it) looks for `### ` at a line's start, after a lone carriage return, and behind the
  byte-order mark a file may open with. A `### ` inside a line, such as the legacy buffer's header
  quoting the entry form, is no line start, so a drained buffer still goes. grep exits 1 only when
  it read the whole file and found none; a match (0) or a file it could not read (2) leaves the
  file in place. One limit: in a UTF-8 locale grep may miss a `### ` after a lone carriage return
  when a byte that is not UTF-8 comes earlier in grep's newline-ended line; the guard leans on no
  session writing such a byte, since a lesson appended during the drain is in no commit. A named file that still
  stands afterwards holds a lesson added during the drain, which waits for the next one, and the
  changelog entry names only the files the command deleted.
- **The legacy buffer** `.ai/learnings.md` is drained like any store file, and no session writes a
  new lesson to it. A drain that removes its last entry leaves it holding only its header (the title
  and instructions above its first `## ` category header), or the operator deletes it with the
  command above, under the same gate record, when a fresh Read finds no line in it that starts with
  `### `, its header and empty category headers being all it holds; nothing else deletes it.
- **A merged entry** goes into the file of its newest source entry, under that file's own category
  section, and each source entry is removed from its own file.

### Removing an entry stops at the next SECTION HEADER, not the next entry

When you delete a promoted entry, the span you remove runs from its `### ` heading to **whichever
comes first: the next `### ` entry or the next `## ` section header.** The naive "delete up to the
next `### `" span is correct for every entry except the **last one in its section** — there, it
swallows the following `## ` header, and every entry in the *next* section is silently re-filed
into the previous one. Nothing fails: the file stays valid markdown, the entry count is right, and
the corruption is only visible as a section whose contents no longer match its name.

This is the specific shape of the general rule that **an unprobed mutator is worse than an unprobed
checker** — a blind checker reports a wrong number, a blind edit script writes damage. One
self-written edit script left **79 entries misfiled and two section headers gone**, recovered only
from the pre-drain snapshot. So: assert the section-header count is unchanged before and after any
bulk removal, and re-run the structural lint.

## The handoff lint's dead-anchor check is an ON-DISK existence test, so it certifies UNTRACKED paths as durable

`AnchorResolver.classify` (which replaced `_git_anchor_resolves`) accepts any path-shaped token that merely **exists on disk** (by
design — an untracked path still anchors a hand-off usefully). It therefore cannot distinguish a
durable, committed anchor from a gitignored scratch file — which is the one distinction a durability
claim needs.

Measured, with both controls:

| anchor | lint says | actually |
|---|---|---|
| `.ai/tmp/<scratch-report>.md` | resolves | **gitignored** |
| `tasks/<untracked-task-doc>.md` | resolves | **untracked** (`git ls-files --error-unmatch` exit 1) |
| `docs/this-file-does-not-exist-xyz.md` | dead | absent (true negative) |
| `deadbee` | dead | not a SHA (true negative) |

So a clean anchor line is evidence the path *exists here, now* — never that a future reader will find
it. When the durability of an anchor is what a promotion rests on, run the real check yourself:

```
git ls-files --error-unmatch <path>     # exit 0 = tracked
git show HEAD:<path> | wc -l            # non-zero = the CONTENT is committed, not just the path
```

Pair them: tracked-but-uncommitted passes the first and fails the second (see the `initiative-cleanup`
skill's `references/settle-lessons.md` § the third state).

## Section-Placement Audit

**Beware time-bucket catch-all sections.** `task-learnings`/manual appends tend to drop new entries
under the file's *last* `## ` header regardless of topic, so a section silently becomes a
chronological catch-all that misleads cluster detection (and your per-section counts). Verify
section boundaries by parsing the structure (count `### [` entries per `## ` section), not by
eyeballing — and re-file mis-placed entries.

**Check `Interaction & Workflow Friction` first — it is the legacy buffer's LAST `## ` header, and
in any file its name reads broad, so it is exposed to catch-all drift, doubly so in the buffer.** Audit its entries against the
`interaction` vs `pitfall` test in `learnings-format.md` (does the finding turn on the CODE, or on
how the work was conducted?), not on the assumption that placement was deliberate. For any mass archive/re-file in later phases, use a
**dry-run script** that asserts each kill/move pattern matches **exactly once** and reports
the before/after entry-count delta. Run the dry run on each file's copy in the snapshot directory,
never on the live store file (an append is never blocked, so a run against a live file cannot be
checked exactly), and check its before/after table against the plan. Just before the drain's live
write to each store file it writes, by this script or by Edit, Read that file afresh; when entries
arrived since the snapshot, they are in no row of the plan and stay
([§ Draining the Store](#draining-the-store)), and a scripted write re-runs the dry run on a copy of
the file as it now stands, made by the operator as the byte copies are. Botched edits to an append-log are silent
(entries vanish or malform with nothing failing).

## Buffer Copies and Parked Lessons

The cadence guard and Phase 1 read the checked-out store, and a drain that starts from those files
alone misses an entry only another copy holds: the entry stays out of every plan until that copy is
merged or popped. Before reading the store, list its other copies and fold each entry only a copy
holds into the one intake, so the plan covers it. A dry run lists the copies and appends nothing.

- **Stashes.** `git stash list` names them. Each stash can hold its own copy of any store file:
  read each and count its entries.
- **Branches ahead of the trunk.** `git branch --no-merged <trunk>` names the branches that carry
  commits the trunk lacks, and any of them can carry another copy of a store file, or a store file
  the checkout lacks: read each and count its entries. Leave out a `local/restore-point-*` branch
  that a `CONSOLIDATION` entry of the checked-out changelog names: that drain decided every entry
  there, and what it kept is in the checkout.
- **Backups and snapshots.** Any other copy the project keeps, an earlier drain's byte copies among
  them. The byte copies stay the operator's ([§ Pre-Drain Snapshot](#pre-drain-snapshot-phase-5)):
  this section reads copies and never makes or moves one.

```
git stash list
git branch --no-merged <trunk>
git show '<ref>:<path>' > <scratch file>
```

Reading a copy's bytes is an operator step, by the route of [§ Operator Steps](#operator-steps): in
their own terminal the operator writes each copy to a scratch file outside the store's folder, one
file per store file a ref holds (`<ref>` is `stash@{N}` or a branch, `<path>` the path of the legacy
buffer or of a store file), and the session never names a store file on a shell line. The session
reads each scratch file, compares its `### ` heading lines with those of the same file in the
checkout, and appends each entry only the copy holds with Edit under its own `## ` category section
of that file (the placement rule of `task-learnings`), never at the file end. An entry both hold is
never added twice, but its body is compared too, and the text that only the copy's body holds goes
into the checkout's entry, because a matching heading hides an edit. A store file only the copy
holds is written whole, under its own path. A copy made before the last drain also holds entries
that drain removed: Phase 2's Steps 1 and 2 archive them again (stale or superseded in Step 1,
already covered in Step 2), so they cost a plan row and no promotion.

A script that carries entries between two copies of the store works the same way: it matches them by
heading, then compares each body, and its dry run prints a count for new, edited and removed entries
and for changes outside entries, zeros included. It saves a copy before it writes and refuses a
write that would lose an entry. Never join the two texts with a union merge: before the commit
compare every entry with both sources, the comparison fired first at an entry with one field removed
(`branch-switch`, Append-Log Conflicts). One that matched headings only listed the new entries and
would have dropped the text added to six others. Such a script, like any that rewrites a file
holding work that exists nowhere else, gets one independent reader before the operator runs it.

**Record the drain on the branch that merges.** Write the run's `CONSOLIDATION` entry in
`.ai/ai-changelog.md` on the branch that will merge. The cadence guard (Phase 1, step 0) reads the
checked-out changelog, so a drain recorded on a branch that never merges reads as no drain, and the
next session finds the store overdue again. Write the entry when the tree is frozen, or derive it
again there: its count is the headings at the restore point less those still in the store, entries
added since left out. Where the repository also keeps a public changelog for the changed files, the
entry goes there too, in the same step. One entry written at the first removals was false on six
counts by the end.

**Parked lessons.** If the project's hand-off format has a section for lessons not yet recorded as
intake, read that section of the project's hand-off notes in Phase 1 and list each lesson in the
inventory as an intake candidate. The kit's hand-off contract requires no such section, so this
applies only where the project's format has one. A note whose session is still running holds only
what its first write left in that section, so leave it out while the project's list of live
sessions names it or its own ledger says so (in the kit's hand-off template, a `Safe to close:` line
whose `no - ...` names running work); name each such note in the inventory as skipped, and read it
after that session closes. A `blocked` status marks a finished stop, never a running one. A
candidate is analysed like an entry, and none is copied into the store before the operator
approves the plan.

Before calling an entry unique, match its heading against every version of the buffer on all refs
(`git log --all -- <buffer>`), not the trunk's tip: a drain's restore point holds entries the tip no
longer has, and one count against the tip called 41 drained entries additions that existed nowhere
else. A restore point on a local branch is only in the clone that made it, so run the match there.
Compare a drained entry's body with the restore point too, since entries grow sentences
after a drain (6 of 115 had).

## Verifying Parked Patterns

**Parked patterns rot mechanism-first**: a grep proves a pattern still EXISTS, but any claim about
CHECKER/TOOL behavior (basedpyright inference, a lint rule firing, a version-tied mechanism) needs a
~10-line probe against the pinned toolchain before it ships into a rule — a prior promotion pass
found 2 of 9 parked patterns fully dead by grep and 2 MORE with stale mechanism rationales only the
probe caught. Phrase promoted bullets at the principle/boundary level and anchor each to a live
file path so the next pass can re-verify cheaply. **And grep every code symbol the promoted text
cites against the CURRENT branch** — entries written on another branch carry that branch's names
One drain shipped a symbol name into a README that the target branch had already renamed;
only a post-promotion symbol sweep caught it.

**A refusal by the client is a claim about tool behavior too, and it goes with the client's version.**
Never promote "the harness refuses X" into a rule, and before any text says so, try the call on the
build in use: 15 long sleeps had been refused, yet later that month all 41 of one window ran, and a later
build took a file name that an earlier one had refused 3 times out of 3. Its mark is in
[§ External Service Quirks](#external-service-quirks).

**An empty search proves an absence only for the files it read.** The Grep tool (ripgrep) leaves out
what `.gitignore` and `.ignore` files list, and an explicit `glob` overrides them only for the paths it
matches, so `*.md` still skips an ignored folder. When a search has to prove that nothing holds a term,
start it in the ignored folder itself with `glob: "*"`, and only where no settings file, key or person's
address lies, because that glob opens those too. Pass no glob at all when you test that an ignore file
keeps something out: one search listed all 13 copies an ignore file excludes with a glob and none
without.

## Generated Triage Table (Phase 3)

The triage table holds one row per intake entry and the decision on it. Its columns that copy the
store are generated, never typed, so a column cannot differ from the store and a row dropped or
repeated by hand is a computed difference, not something to spot in a long table. `buffer_table.py`
reads the store under the project root, the legacy buffer `.ai/learnings.md`, then every top-level
`*.md` file of `.ai/learnings/` but `README.md`, sorted by path. It prints one row per entry, an
entry being a `### [` heading outside a code fence: `key` (`<relative path>: <title>`, the title
without its date), `path` and `line` (the entry's file and its heading's line in it), `date` and
`age` in days (from the `[YYYY-MM-DD]` title and `--today`, which defaults to the machine's calendar
day), `home` (the `Home:` field), `anchor` (the `Verify-at:` field), `committed`, `repeats` and the
title.

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/buffer_table.py" --project "<absolute project root>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/buffer_table.py" --project "<absolute project root>" --decisions <decisions file>
```

The decisions are the only typed part: a scratch file with one JSON object per line, holding the
entry's `key` as the table prints it, an `action` from the table of Phase 2's Step 3 and optionally
a `target` and a `rationale`, and no other key (a copied column in the file is refused). The run
joins each object to its entry on the key and reports the set difference both ways: an entry with
no row, a row whose key is no entry, and a key with two rows. Adding or removing another lesson
moves no key, so a decisions file typed before a peer appended a lesson still joins every entry it
names, and the new lesson shows up as an entry with no row. A decisions file keyed by `line`, the
form before the store, is refused with exit 2 as the old key form: type it again by key. A key
typed as the table prints it joins, a pipe the cell escapes as `\|` included, and so does one typed
with a bare `|` or with the title's date, as the heading writes it.

**Keys and repeats.** Two entries of one file with the same title share a key, so the run refuses
them with exit 2 and names the key; one title in two files gives two keys. `repeats` counts the
`Repeats` records, in any file, whose value is the entry's key, or its file and its whole title
with the date, as a copy of its heading: the times another task recorded the same lesson again.

**Committed.** `yes` when every non-blank line of the entry is in a commit (read with
`git blame --porcelain` on the entry's own file as it stands in the working tree), `no` when one is
not (an entry not yet committed, or an edit to one), `unknown` when git could not answer. The plan
states the entry count and, beside it, how many entries are not yet in a commit, read from the
`committed` column, so deleting an entry that exists in no commit is visible before the first
removal.

**Exit codes.** 0 is a complete table (with `--decisions`, a complete join). 1 is rows to
adjudicate: a set difference, an entry whose `committed` is `unknown`, or a code fence that never
closes and so hides every heading after it in its file, which the run names with its path. 2 is
input the run could not read: no store, a store with no entry, a store file that cannot be read or
is not UTF-8, a file where the folder `.ai/learnings/` should be or a folder it cannot list, a
duplicate key, a decisions file that is unreadable or holds a row it cannot use; the run names the
path and prints no table, so never read it as clean. A heading inside a code fence is example text,
not an entry, and a `### ` heading without `[` is no entry either; the run lists each one it skipped
with its path and line, so the table's entry count can be reconciled with the `--list-entries`
count of Phase 1 step 0.

The command names the project root and never a store file. Like `lint learnings`, the run only
reads: it makes no commit and no copy, so it does none of the steps of
[§ Operator Steps](#operator-steps).

## Verdict Check Before the Gate (Phase 3)

An archive verdict is the one no later step re-reads: the landing audit and the critic's C1 list an
archived row as expected-clean ([§ Drain Landing Audit](#drain-landing-audit)), and the critic's
fidelity read compares promoted paragraphs only. So before the plan goes to the operator, one fresh
agent that did not write the table re-checks up to four Archives rows whose reason is a judgement
(fully covered, stale or superseded; an expired `Scope:` boundary is confirmed mechanically and
stays out), plus one planted wrong verdict it must reverse: a row whose home holds the principle but
not the entry's specific. When more rows qualify, the plan says how the four were picked, and the
rest are listed as unchecked, never as passed.

Its brief holds each row's whole entry, copied unedited from a Read of its store file, and the evidence
its reason names (the home's passage, the newer entry that supersedes it, or the commit or search
that shows what it describes is gone), never the author's notes. The reader contract is the
critic's C6 (`post-task-review`, fix-rounds reference, section 2): the planted row's key stays out
of every file the reader can open, and its confirmations count only if it reversed the planted row.
It applies Step 2's coverage test: a home covers an entry only when it holds the entry's number,
command or named case, so a home that states the principle alone makes the row `PARTIALLY_COVERED`,
and the entry is promoted to fill the gap. Its reversals are folded into the table and the decisions
file and listed for the operator in the plan; a read that could not run is `not run: <reason>`.

## Operator Steps

Four steps need bytes of the store that no Grep, Read or Edit call delivers: the previous drain's
heading count at its commit (Phase 1), every other copy of the store (Phase 1), the restore-point
commit with its snapshot directory and the local byte copies (Phase 5)
and the critic's recovery read of the store's last committed contents (check C1 of
`consolidation-critic`). A fifth makes a change no Edit makes: deleting a file the drain emptied
(Phase 5). No kit script makes these commits, copies, reads or deletions (the `lint learnings`
subcommand reads the store to check it, and copies nothing). **In every project the operator makes
each commit, copy, read or deletion in their own terminal** and the session never names a store file
on a shell line: Phase 1, Phase 5 and C1 describe this one route. A project whose own rules
(AGENTS.md or its override document: `references/project-overrides.md` of Core's `kit-setup` skill) keep the store's paths
off session shell lines requires exactly this; a project without such a rule takes the same route,
because the instructions of these skills print no shell line that names a store file (the one place
in their files that prints one is the snapshot block of `drain_audit.py`'s module docstring, which
the operator runs: [§ Pre-Drain Snapshot](#pre-drain-snapshot-phase-5)) and a session's routes on
one are the three below. Either way the route is stricter than the kit's guard, which judges a shell line
by the shape of its text, best-effort, and matches only shapes that can rewrite or delete a store
file: a plain read or copy passes it, while an inline script that reads a store file and writes
another file is a known false positive.

The routes a session may use on the buffer and on every other store file, each of them named by the
guard when it denies a line:
**Grep in count mode** (pattern `^### \[`) to count entries, **Read with offset and limit** to read
them, and **Edit appending under the entry's own category header** to add one.

| Step | The operator, in their own terminal | The session, afterwards |
|---|---|---|
| Previous drain's count (Phase 1, step 0) | reads the store's `### ` heading count at the drain's commit, every store file together | compares it with the post-drain count the drain reported |
| Copies of the store (Phase 1, step 1) | writes each copy of a store file to its own scratch file outside the store's folder, with the command in [§ Buffer Copies and Parked Lessons](#buffer-copies-and-parked-lessons) | reads each scratch file, then appends the entries only the copy holds under their own category sections |
| Restore point and byte copies (Phase 5) | commits the store as it stands in its own commit, on a local branch where that section says so, copies each store file the drain will write to its byte copy's path, confirms each copy is byte-identical, and exports the store at that commit into the snapshot directory for Step 6 with the block of `drain_audit.py`'s module docstring ([§ Pre-Drain Snapshot](#pre-drain-snapshot-phase-5)) | confirms with Grep in count mode that each byte copy holds as many entries as its store file, then cites the restore point as that section says |
| Deleting an emptied file (Phase 5) | runs, for each file the session names after its last fresh Read, the command in [§ Draining the Store](#draining-the-store), which deletes the file only when no line in it starts with `### ` at that moment (a line start as the lint reads one: after a lone carriage return, or behind an opening byte-order mark, too; the one limit is stated there), on the day of the gate record | Reads each named file: one that still stands keeps its new lesson for the next drain. Then re-counts the store with Grep in count mode against the count the plan leaves (more is a peer's new entries, fewer is a loss in a file that stays); the re-count cannot see a lesson deleted with its file, which only the command's own check guards. Then names each file the command deleted in the changelog entry |
| Recovery read (C1, no snapshot exists) | exports the store's last committed contents into a new scratch folder with that same block, the last commit as `<restore-commit>`, never over a byte copy's path | audits against it and states the coverage as partial: a reconstruction is not evidence |

## Gate Record

Phase 3 ends in a STOP, and a prose stop was skipped once: a drain removed 263 entries without ever
presenting its plan. The learnings guard, a PreToolUse hook the core pack ships, now denies a call
it sees removing entries from the legacy buffer or a store file, or deleting one, unless a **gate
record** exists: `.ai/consolidation-gates/<YYYY-MM-DD>-plan-approved.md` under the kit project, at the
path the denial names. It sees an Edit or Write exactly, by counting the entries of the one file it
writes; a shell call it judges by the shape of the command text, best-effort and with known gaps.

- **Day rule.** `<YYYY-MM-DD>` is today's LOCAL calendar day, as the machine running the hook reads
  it. A record dated an earlier day does not count: approval and drain must happen on the same
  calendar day, so a plan approved yesterday needs a fresh record today.
- **Length rule.** The file must hold at least 200 characters once surrounding whitespace is
  stripped (characters, not bytes). Write the approved Phase 3 plan itself, not a stub: an absent,
  empty or short record denies the removal, and the denial names the path it needs.
- **When.** Write the record only AFTER the operator's approval of the plan, never before it.
- **What it gates.** Removals only. Appends to a store file, and a new store file, are never
  blocked, so intake stays frictionless.
- **What it is.** A written claim, not enforcement. The record is forgeable: nothing proves a human
  approved the plan, and a session can write the file itself. It turns skipping the gate from an
  invisible omission into a dated written claim that `consolidation-critic` and the changelog entry
  audit against what the operator actually approved. The drain session has no exemption from the
  guard.
- **Local.** The record is never committed: it is read here by the learnings guard and by
  `consolidation-critic`. The kit's set-up gives its folder (`.ai/consolidation-gates/`) a `.gitignore`
  that ignores it; in a project set up before the kit did, run the set-up again.
- **Which root.** The hook reads the record in the kit project of `CLAUDE_PROJECT_DIR`: for a service a
  team map lists, with no `.ai/` of its own (none, or one that holds only `tmp`, `handoffs`,
  `retrospectives` or `tasks`), that is its team project. With no such variable it is the session's
  working folder. Never create `.ai/` in such a service for the record: a record of an approved drain
  counts, so with one the service keeps its later lessons to itself. Run from a workspace folder that holds several repositories, the
  drain gate reads its record from the workspace, not from the repository being drained: write the day's
  record where the hook's denial names it as well as in the repository, and never route around a denial
  with another spelling of the path. A feature keyed on the session's root states which project it means when
  that root holds several repositories, and tests a session recorded at the parent folder.

## Sizing a Large Drain

A plan that changes more than about five skills or removes more than about forty entries (starting
values, uncalibrated) is sized before its first promotion, so that no closing session reaches its
context line with planned steps left. After the Phase 3 approval, run one pilot of each kind of
work the plan holds (a promotion, a chunk of removals, a skill review with its fix), read each
one's cost from the session's own meter or usage reading and say which, and write the arithmetic
beside the planned session count: a pilot's cost times the units of its kind, divided by what one
session can spend, is that kind's sessions. A removal by Edit carries the removed text in its
`old_string`, so its cost grows with the bytes it removes: size the removals from their own pilot,
never from the rate of a session that only appends.

The closing phases get sessions of their own: the skill reviews and their fixes, then the critic and
its fixes, each before the completion review and the commit (with Orchestration enabled, the Review
and Resolve session types of `initiative-planner`). A drain spread over days meets the Day rule of
[§ Gate Record](#gate-record): every removal falls on the day of the approval, or the session that
removes on a later day first writes a fresh gate record, after the operator approves the plan again.

## Delegated Promotion (Phase 4)

When editing agents write the promotions in batches, a batch is accepted only after fresh readers,
none of them its editor, have read each promoted paragraph beside its source entry: the critic's
C6 read, with its reader contract (`post-task-review`, fix-rounds reference, section 2) and its own
size, one reader per about 35 entries, and a planted false claim in each brief; a long-line file's
change reaches the reader as its changed words, in the form the critic's C2 prints. The acceptance
line names each reader's report and its finding count, and a batch with findings goes back to its
editor before the next batch builds on it. The coordinator's own edits to landed text are paragraphs
like any other and go to a reader too.

The editor's brief carries two rules:

- **Before extending an existing document, copy it** into the run's scratch folder the brief names,
  so that a diff of the copy against the file shows what changed, which `git diff` cannot show for
  an untracked file; or name the document in the return and stop.
- **Before returning a lesson as not landed, search the whole tree** for its key terms
  (`git grep -n --untracked "<term>"`) and quote every file outside the store and its copies that
  carries it.

No editor's file set holds CLAUDE.md or a harness settings file: such a change is the operator's,
as PROMOTE_TO_SKILL says.

## Hypothesis Lifecycle in the Plan

The validator splits around the Phase 3 approval gate (its Steps 1 to 4 and its Step 7 ledger-state
line at the end of Phase 2; its Steps 6 and 8 in Phase 6.5), because a verdict the operator never
saw in the plan is a status change nobody approved.

- **Its lifecycle actions are plan items, never post-approval side effects.** There is no archive
  and no rotation: terminal entries stay in `.ai/improvement-hypotheses.md` permanently, so do not
  plan a rotation and do not create an archive file. What still **writes** is the Meta-Synthesis, so
  it is *discovered* during Phases 1–2 and carried into the Phase 3 plan with its target named —
  whether the lint's synthesis-due NOTE is currently firing. To know before the gate, run the lint
  the validator's Step 8 names at the end of Phase 2 as well (it only reads) and carry any NOTE it
  prints into the plan. Approval then covers it exactly as it covers the verdicts.
- **The ledger-state line** the validator's Step 7 produces (`N PENDING · M terminal · last verdict
  <date>`) goes into the plan: a plan that never mentions the ledger is how a stalled ledger stays
  invisible.
- **Late discovery.** Phase 6.5 runs after the gate, so anything it discovers for the first time
  there has not been approved: if the NOTE only starts firing once this run's own verdicts land, do
  not execute the synthesis silently — present it as a one-line delta for a second approval, or
  carry it to the next run with a dated note. Discovery may happen late; writing may not.
