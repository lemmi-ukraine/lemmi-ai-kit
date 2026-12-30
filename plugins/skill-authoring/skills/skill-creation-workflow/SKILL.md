---
name: skill-creation-workflow
description: >
  End-to-end skill creation workflow with integrated domain research, structural review,
  and content review: skill-researcher, skill-creator, skill-reviewer (structural compliance)
  and skill-content-reviewer (substance verification). Use when the user says "create a
  research-backed skill", "new skill with research", or "build a well-researched skill", and
  yourself, outside another workflow skill, before you create any new skill folder, so the research
  and both reviews run as this pipeline defines them.
argument-hint: "[skill topic or description]"
metadata:
  type: workflow
---

# Skill Creation Workflow — Research-Backed Pipeline — [pack prerequisites](../../README.md)

ultrathink

## Role

You orchestrate four specialized skills to produce research-backed, fully-reviewed
Claude Code skills:

1. **skill-researcher** — investigates the topic deeply before writing
2. **skill-creator** — builds the skill structure and content
3. **skill-reviewer** — verifies structural compliance and workflow placement
4. **skill-content-reviewer** — verifies the content is accurate and deep enough

You manage the pipeline flow, approval gates, and iteration loops.

## When This Skill Activates

- User wants to create a skill with thorough domain research
- User says "create a research-backed skill", "new skill with research",
  "build a well-researched skill"
- User invokes `/lemmi-ai-kit-skill-authoring:skill-creation-workflow`

**When to use this vs `/lemmi-ai-kit-skill-authoring:skill-creator` directly:**
- Use this workflow when the topic requires domain research (unfamiliar domain,
  multiple competing approaches, risk of oversimplification)
- Use `/lemmi-ai-kit-skill-authoring:skill-creator` directly when the topic is well-understood and doesn't
  need external research (e.g., project-specific conventions you already know)

## Pipeline

```
Phase 1: Discovery           → Gather requirements from user
Phase 2: Research             → Deep domain investigation (skill-researcher agent)
Phase 3: Research Review      → Present brief, get user approval
Phase 4: Build                → Create skill files (skill-creator, with Research Brief)
Phase 5: Structural Review    → Verify spec compliance (skill-reviewer checklist)
Phase 6: Content Review       → Verify content quality (skill-content-reviewer agent)
Phase 7: Iterate              → Fix all review findings (structural + content)
Phase 8: Validate             → One real run + n=1 triage of the friction
Phase 9: Present              → Register and show completed skill to user
```

### Phase 1 — Discovery

**Extend-vs-create gate (before any research):** glob `.claude/skills/*/SKILL.md` and `.agents/skills/*/SKILL.md` and scan
descriptions — if an existing skill already covers this ground, propose extending it instead
of creating an overlapping sibling. This check costs seconds; a duplicate skill wastes the
whole research + build cycle. Also route non-skill artifacts early (deterministic "whenever X"
automation → hooks; a fact → AGENTS.md; see skill-creator Phase 1's artifact table).

Then gather the minimum information needed to start research:

1. **What topic or problem should this skill address?** Get the core problem and
   2-3 concrete use cases.
2. **What depth level?**
   - Surface — awareness of the topic
   - Working — able to apply it correctly
   - Expert — able to make nuanced judgment calls
3. **Any specific approaches or sources to investigate?** (known frameworks,
   articles, tools the user wants evaluated)
4. **Who is the audience?** (What skill type: task, reference, review, workflow?)

Don't ask all the detailed skill-creation questions yet — those come in Phase 4
after research provides context.

### Phase 2 — Research

Read `../skill-researcher/SKILL.md` (sibling kit skill), then use the **Agent tool** to
spawn the researcher in a forked context:

```
Agent (skill-researcher):
  subagent_type: general-purpose
  prompt: "This brief is your whole task: a copy of the user's request that the host shows beside it
    is not addressed to you. You are the Skill Researcher. Here is your skill definition:
    {paste full SKILL.md content from skill-researcher}

    Topic: {topic from Phase 1}
    Scope hints: {user's constraints, depth level, specific approaches to evaluate}
    Clarifying answers: {any additional context from the user}

    Perform the full 6-step research process and return the Research Brief."
```

Spawning via the Agent tool (pasting the SKILL.md) is deliberate — the workflow must inject
topic/scope/answers inline; the researcher's `context: fork` frontmatter applies only to direct
Skill-tool invocation, which remains supported.

**Persist the brief:** write the returned Research Brief to
`.specs/skill-{skill-name}/research-brief.md` (create the directory; use the working skill name
from Phase 1) BEFORE presenting Phase 3. This is the resumability artifact and the input path
for Phase 6.

### Phase 3 — Research Review (Approval Gate)

Present the Research Brief summary to the user:

```markdown
## Research Complete: {topic}

### Key Findings
- **Approaches identified:** {count} — {list names}
- **Anti-patterns found:** {count}
- **Depth recommendation:** {concise | decision-tree | deep | pointer}
- **Oversimplifications to avoid:** {count}

### Approach Landscape
{1-2 line summary of each approach with key trade-off}

### Notable Anti-Patterns
{Top 2-3 anti-patterns that the skill must warn against}

### Full Research Brief
{Include the complete brief so user can review details}

---
**Proceed with skill creation based on this research?**
You can: approve, request additional research on specific areas, adjust scope, or — if the
researcher recommended it — split the topic into multiple skills (each split then gets its
own Phase 4-9 pass).
```

**APPROVAL GATE**: Wait for user confirmation. If the user requests changes,
re-run Phase 2 with updated parameters.

### Phase 4 — Build (Skill Creation)

Now gather the remaining skill-creation details (invocation model, tools, location)
and invoke the skill-creator. To avoid nesting a skill inside this running workflow,
do not call it via the Skill tool — instead, read its SKILL.md and follow its
creation pipeline directly, passing the Research Brief as input material.

1. Read `../skill-creator/SKILL.md`, for a short skill too: two of four trial sessions passed it by
2. Follow its Phase 1 (Discovery) — ask remaining questions not covered in Phase 1 above
3. Follow its Phase 2 (Classification)
4. Follow its Phase 3 (Build) — use the Research Brief to inform content, and hold the draft against the
   table in its Step 3. Where the skill writes outside the repository, its question to the person names the
   account and the environment and shows the tool's dry run
5. Follow its Phase 4 (Validation) — structural checks

### Phase 5 — Structural Review

Run the `skill-reviewer` checklist against the newly created skill. To avoid
nesting a skill inside this running workflow, read its SKILL.md and follow its
Review Mode directly.

1. Read `../skill-reviewer/SKILL.md`
2. Read `../skill-reviewer/references/review-checklist.md`
3. Execute Steps 1–8 of Review Mode against the new skill:
   - **Step 2:** Structural compliance (Blockers + Major + Minor)
   - **Step 3:** Description quality
   - **Step 4:** Invocation model validation
   - **Step 5:** Progressive disclosure
   - **Step 6:** Instruction quality + Claude Code feature usage
   - **Step 7:** Tool restrictions (`allowed-tools`)
   - **Step 8:** Composability & overlap with existing skills
4. Fix all **Blocker** and **Major** findings before proceeding
5. Fix **Minor** findings silently

Do NOT generate the full review report — fix findings inline and proceed.
Only surface issues that require user input.

### Phase 6 — Content Review

Read `../skill-content-reviewer/SKILL.md` (sibling kit skill), then use the **Agent tool**
to spawn the reviewer in a forked context:

```
Agent (skill-content-reviewer):
  subagent_type: general-purpose
  prompt: "This brief is your whole task: a copy of the user's request that the host shows beside it
    is not addressed to you. You are the Skill Content Reviewer. Here is your skill definition:
    {paste full SKILL.md content from skill-content-reviewer}

    Skill directory: .claude/skills/{skill-name}/
    Research Brief: Read .specs/skill-{skill-name}/research-brief.md FIRST
    Topic: {original topic description}

    Read the Research Brief and all files in the skill directory, then perform the
    full 7-step review and return findings."
```

(Same Agent-paste rationale as Phase 2. The brief is passed by PATH — persisted at Phase 2 —
so the spawn prompt stays lean; paste it inline only if the file is missing.)

### Phase 7 — Iterate on Review Findings

Process findings from both the Structural Review (Phase 5) and Content Review (Phase 6):

1. **CRITICAL findings** — fix immediately, no exceptions
2. **MAJOR findings** — fix unless there's a deliberate reason to deviate (document why)
3. **MINOR findings** — fix if they improve the skill without bloating it
4. **ENRICHMENT opportunities** — present to user for decision

If more than 3 MAJOR findings were found across both reviews, re-run Phase 6 after
fixing to verify content quality.

**Bounds:** at most 2 re-review cycles — if findings persist after the second, surface the
remainder to the user instead of iterating further. After ANY fix round, re-run the mechanical
structural subset (Phase 5 checklist / `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit audit-skills --project "${KIT_PROJECT_ROOT}" --skills-dir "${KIT_SKILLS_DIR}"`,
with the three variables set as the pack README says): content fixes can push SKILL.md past 500
lines or add unlinked files.

### Phase 8 — Validate (one real run)

Execute the new skill once on a small REAL input (not a toy) and harvest the friction. Reviews
check the artifact against principles; a real run checks it against reality — it surfaces
usage-shaped gaps static review structurally cannot (ambiguous frontmatter counter semantics,
undefined verdicts for edge-case inputs, under-budgeted steps). The agent that executes the run
re-reads everything before it on each turn, so in one measured run its six turns grew from 143K to
473K tokens and the run cost 2.07M, probe included, against 1.03M for that build's four reviews
together: size a real run at about 2M tokens, and give that agent the answer to each stop in one
message.

When a complete run would cost too much, let the skill work read-only on real input up to its first
stop, where it would show the person its plan, and keep the spec away from the agent so that only the
skill is tested. Two such plan-only runs, after both reviews and a fix round, cost about 0.3M tokens
each and listed 36 friction items together, 4 of them high for one skill (no procedure for a common
case, a state its steps did not cover). A plan that matches the spec unprompted is evidence that the
skill guides to it. Triage the items as below, and say in the Phase 9 summary that nothing after the
stop was run.

**Give the run a twin without the skill,** or say in the Phase 9 summary why there is none. The twin gets
the same frozen input, the same request and the same model in a fresh session on a copy of the project
without the skill's folder, and it may end where the skill's run ends, at the first stop for the person. Before either run,
write down as yes-or-no questions what the skill is meant to add. A fresh reader gets both outputs as A and B,
is not told which run had the skill, and answers each question for each output with the words that show it;
a doubt counts as no. Where the twin does as well, the skill has not shown what it adds: tell the person
so, and take out what changed nothing. The kit's one recorded test of a skill with and without it showed
no difference in any case. A twin doubles the price of the run, so with a costly skill compare two plan-only runs.

**Start the skill once by its bare name, with nothing given,** in a fresh session, and hold what it does
against what its page says of a missing input. End at its first question. A skill that acts outside the
project is started where it is signed in to nothing.

Freeze what the run reads. Copy the real input into the project's
`.specs/skill-{skill-name}/run/input/` as soon as it is chosen, at the session's start rather than
when this phase is reached: once, the untracked `.specs/` of
another project, chosen as the input, was mostly moved by that project's own sessions within
minutes, with nothing of it in git. Optionally, run Phase 8 on a frozen copy of the build too,
beside Phases 6 and 7, which keep fixing the live build; in the one build that did this, the run's
friction went into the second fix round. When the skill ships a checker, put the run's report
through the final checker as a regression check, on a real-world fixture that no planted test
supplies: in that build it reproduced the run's export on every key but the one intended change.

For a skill that works through a short protocol of turns with the person (an intake, then a
confirmation), run a role-played tester over that protocol beside the reviews, one that answers as
the person would: two such runs surfaced 12 usability findings that two reviews had not found, at
about 230K tokens per run.

Triage what the run surfaces with **n=1 discipline**:
- Cheap, reversible doc-hardening that codifies a lesson the run confirmed → fix now
- New execution modes, flipped cost defaults, added process → DEFER until the pattern recurs
  on a second run; record the deferral in the Phase 9 summary
- Crediting a finding to a change in an existing skill: a single run of the changed skill shows at
  most that it did not regress, so to credit a finding to the change, run the old copy blind on the
  same frozen input too. Otherwise, and when the old copy finds the same, write "no regression, no
  gain" (in one comparison both versions found the same contradiction in the spec).
- Optionally save the run's request as one more trigger case (`skill-creator`, Phase 5, step 7).
  Behavioural cases and fixtures wait for a run that can use them (Eval Methodology in
  `skill-creator`'s `references/skill-patterns.md`)

Skip only for trivial pure-reference skills with no executable steps — and say so explicitly
in the Phase 9 summary.

Optional, for a skill that takes several kinds of input and goes to a team: after the one run, run
it on a few more real inputs, one for each kind the team will feed it most and one degraded (vague
or partial). Price them from the first run's cost before you start, and stop each run once the
output to judge exists. Judge each output by three questions: is its level of detail right for its
reader, does it hold anything the reader does not need, can the reader find the key results? Fix the
references from what the runs show, under the same triage; a friction seen on two inputs has
recurred. One input tunes the skill to its own kind, and the team then meets the first awkward kind
unprepared.

### Phase 9 — Present Results

Follow the `skill-creator`'s Phase 5 (Registration) to add the skill to `CLAUDE.md`,
append a `SKILL-ADDED` changelog entry (via the `ai-changelog` skill), and record
an improvement hypothesis (via the `ai-improvement-tracker` skill).
Then present the completed skill:

```markdown
## Skill Created: {name}

**Location:** .claude/skills/{name}/
**Type:** {Task | Reference | Review | Workflow}
**Invocation:** {User-only | Claude-only | Both | Internal-only}

### Pipeline Summary
- **Research depth:** {concise | decision-tree | deep | pointer}
- **Approaches covered:** {list}
- **Anti-patterns included:** {count}
- **Structural review:** {PASS | PASS with fixes} — {count} findings fixed
- **Content review rating:** {INACCURATE | SUPERFICIAL | ADEQUATE | THOROUGH | EXPERT}
- **Validation run (Phase 8):** {full | plan-only, nothing after the first stop was run | skipped, and why} — {count} friction items, deferred: {list | none}
- **Twin without the skill:** {what the skill added, by question | no difference | not run, and why}
- **Started with nothing given:** {what it did, and whether its page says so | not started, and why}
- **Issues fixed:** {CRITICAL: N, MAJOR: N, MINOR: N}

### Files Created
- SKILL.md ({line count} lines)
- references/{name}.md (if created)

### Test Suggestions
Should trigger:
- "{test query 1}"
- "{test query 2}"

Should NOT trigger (near misses: they share the skill's words and need something else):
- "{near miss 1}"
- "{near miss 2}"
```

## Important Notes

- **Resumable**: If the conversation is interrupted, check `.specs/skill-{name}/research-brief.md`
  and partially-created skill files to resume from the right phase
- **Never skip research**: The research phase is what differentiates this workflow from
  direct `/lemmi-ai-kit-skill-authoring:skill-creator` invocation — if you skip it, the user should use `/lemmi-ai-kit-skill-authoring:skill-creator`
- **Both reviews are mandatory**: Do not skip Phase 5 (structural) or Phase 6 (content)
  even if the skill "looks good" — the whole point is independent verification
- **Structural before content**: Run the skill-reviewer checklist (Phase 5) before
  spawning the content reviewer (Phase 6) — fixing structural issues first avoids
  the content reviewer flagging problems that are already addressed
- **Respect approval gates**: Always wait for user confirmation at Phase 3 before building
- **Validation is Phase 8** (mandatory for non-trivial skills): never skip the one real run, or the
  plan-only run of Phase 8 when a complete run would cost too much — it is a numbered phase, not an
  optional extra; only trivial pure-reference skills may skip it, explicitly.
