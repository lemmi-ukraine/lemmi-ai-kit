# The process map

All skills of the kit, by the part of the work they serve: the phases, the skills in each, the workflows, and what the kit does not have.

- **The picture shows the phases.** Each box holds the phase, its question, its workflows (skills that lead through several steps), and how many
  skills and missing steps it has. The dotted arrow is the way back: lessons become rules for the next task.
- **The text below it shows every skill,** also in a terminal. Each line in a box names a pack and its skills there, and `*` marks a workflow.
  "The workflows" shows which skills each one runs. No list names another workflow, although the text of a workflow can
  send you to one. Some skills that are not workflows also run other skills; that is not shown either.
- **Read both from top to bottom.** The order is for reading. A small change skips Shape and often Review, and a pull request is often reviewed
  after Close.
- **You switch packs.** The page [Switch off, add or change a step](changing-steps.md) says how, and how to put a step of your own beside these.
  `session-retrospective`, `learning-consolidator` and the two skills they run are the pack Learning. Claude Code 2.1.331 or newer installs it
  with Core; on an older one and on Codex you install it once.
- **`MISSING`** names a step that many teams have and the kit has not. The last table says what a team does until then.
- **This is the map of the kit on this branch.** What you have installed is in `claude plugin list` or `codex plugin list`. For another
  release, open this page at that release's tag; a release older than this page does not have it.
- The overview in a project's `AGENTS.md` is not this map. It shows some of the skills, in the order in which a task meets them.

**Change this map.** Nobody edits the part below by hand. The phase of a skill is the field `phase` in its row of
`plugins/core/src/lemmi_ai_kit/assets/manifest.toml`; the missing steps are the `[[gaps]]` rows there. After a change run
`uv run python -B tests/process_map.py`. A test fails when a skill has no phase or when this page is old.

<!-- process-map:begin (generated: do not edit here; see "Change this map" above) -->

## The picture

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 520}}}%%
flowchart TB
    shape["<b>1 SHAPE</b><br/><i>Is this the right thing to build?</i><br/>parallel-deep-research<br/>5 skills"]
    plan["<b>2 PLAN</b><br/><i>What exactly, and how will we know that it works?</i><br/>spec-driven-dev<br/>6 skills, 2 steps missing"]
    build["<b>3 BUILD</b><br/><i>Write the code and its tests.</i><br/>orchestrate<br/>7 skills, 1 step missing"]
    review["<b>4 REVIEW</b><br/><i>What do other eyes see in a branch or pull request?</i><br/>scout-review<br/>5 skills, 1 step missing"]
    close["<b>5 CLOSE</b><br/><i>Is the task done, and what did it teach us?</i><br/>post-task-review, initiative-cleanup<br/>6 skills"]
    release["<b>6 RELEASE</b><br/><i>May this version go out?</i><br/>1 skill, 3 steps missing"]
    operate["<b>7 OPERATE</b><br/><i>Does it work for real users?</i><br/>2 skills, 4 steps missing"]
    learn("<b>8 LEARN</b><br/><i>Which lessons become rules and skills for the next task?</i><br/>learning-consolidator, skill-creation-workflow, prior-art-review<br/>14 skills")
    support("<b>9 SUPPORT</b><br/><i>What helps in every phase?</i><br/>kit-setup<br/>6 skills")
    shape --> plan --> build --> review --> close --> release --> operate
    close --> learn -.-> plan
```

## The same as text, with every skill

```text
┌─ 1 SHAPE: Is this the right thing to build? ─────────────────────────────────┐
│ planning        product-brief                                                │
│ qa              requirements-review                                          │
│ research        research-source-planner, research-source-claim,              │
│                 parallel-deep-research*                                      │
└──────────────────────────────────────────────────────────────────────────────┘
                                       ▼
┌─ 2 PLAN: What exactly, and how will we know that it works? ──────────────────┐
│ planning        spec-driven-dev*                                             │
│ qa              test-planner, test-case-review                               │
│ core            plan-critic                                                  │
│ orchestration   initiative-planner, stacked-pr-planner                       │
│ MISSING         ui-design, architecture-record                               │
└──────────────────────────────────────────────────────────────────────────────┘
                                       ▼
┌─ 3 BUILD: Write the code and its tests. ─────────────────────────────────────┐
│ orchestration   orchestrate*, agent-delegate, parallel-session-safety        │
│ python          python-conventions, vertical-slice, test-conventions         │
│ qa              component-stories                                            │
│ MISSING         code-conventions                                             │
└──────────────────────────────────────────────────────────────────────────────┘
                                       ▼
┌─ 4 REVIEW: What do other eyes see in a branch or pull request? ──────────────┐
│ orchestration   scout-review*, branch-diff-review, pr-comment-resolver,      │
│                 pr-review-concise                                            │
│ qa              change-walk                                                  │
│ MISSING         code-security                                                │
└──────────────────────────────────────────────────────────────────────────────┘
                                       ▼
┌─ 5 CLOSE: Is the task done, and what did it teach us? ───────────────────────┐
│ core            commit-message, post-task-review*, task-learnings,           │
│                 ai-changelog, ai-improvement-tracker                         │
│ orchestration   initiative-cleanup*                                          │
└──────────────────────────────────────────────────────────────────────────────┘
                                       ▼
┌─ 6 RELEASE: May this version go out? ────────────────────────────────────────┐
│ qa              release-readiness                                            │
│ MISSING         ci-build, data-change, deployment                            │
└──────────────────────────────────────────────────────────────────────────────┘
                                       ▼
┌─ 7 OPERATE: Does it work for real users? ────────────────────────────────────┐
│ operations      analyze-logs, metric-validity-check                          │
│ MISSING         monitoring, incident-response, dependency-updates,           │
│                 product-retirement                                           │
└──────────────────────────────────────────────────────────────────────────────┘

┌─ 8 LEARN: Which lessons become rules and skills for the next task? ──────────┐
│ learning        learning-consolidator*, session-retrospective,               │
│                 consolidation-critic, hypothesis-validator                   │
│ skill-authoring skill-creator, skill-creation-workflow*, skill-reviewer,     │
│                 skill-researcher, skill-content-reviewer                     │
│ prior-art       prior-art-review*, practice-inventory, practice-fit,         │
│                 extension-plan, rescan-compare                               │
└──────────────────────────────────────────────────────────────────────────────┘

┌─ 9 SUPPORT: What helps in every phase? ──────────────────────────────────────┐
│ core            kit-setup*, branch-switch, ai-docs-lookup                    │
│ operations      flow-mapping                                                 │
│ team            team-progress, team-docs                                     │
└──────────────────────────────────────────────────────────────────────────────┘
```

## The workflows

```text
parallel-deep-research   ─▶ research-source-planner, research-source-claim
spec-driven-dev          ─▶ test-planner, plan-critic
orchestrate              ─▶ plan-critic, stacked-pr-planner, branch-diff-review,
                            pr-review-concise, pr-comment-resolver
scout-review             ─▶ no other skill of the kit
post-task-review         ─▶ task-learnings, ai-changelog, ai-improvement-tracker
initiative-cleanup       ─▶ plan-critic, task-learnings, ai-changelog,
                            ai-improvement-tracker
learning-consolidator    ─▶ hypothesis-validator, skill-creator, skill-reviewer,
                            ai-changelog, ai-improvement-tracker,
                            consolidation-critic
skill-creation-workflow  ─▶ skill-researcher, skill-creator, skill-reviewer,
                            skill-content-reviewer, ai-changelog,
                            ai-improvement-tracker
prior-art-review         ─▶ practice-inventory, practice-fit, extension-plan,
                            rescan-compare, plan-critic
kit-setup                ─▶ no other skill of the kit
```

## Every skill

| Phase | Skill | Kind | Pack | What it does |
|---|---|---|---|---|
| shape | [product-brief](../plugins/planning/skills/product-brief/SKILL.md) | task | planning | Shape a product idea into a team-readable task brief with assumption challenges and UX content |
| shape | [requirements-review](../plugins/qa/skills/requirements-review/SKILL.md) | task | qa | Review requirements others wrote before design and test design: anchored findings for the role that can answer, a blind scenario probe, a decision per finding, copy-ready questions the person posts |
| shape | [research-source-planner](../plugins/research/skills/research-source-planner/SKILL.md) | task | research | Build a deduplicated, single-owner source manifest before parallel research |
| shape | [research-source-claim](../plugins/research/skills/research-source-claim/SKILL.md) | task | research | Consumer protocol for fan-out agents: work only your assigned manifest sources |
| shape | [parallel-deep-research](../plugins/research/skills/parallel-deep-research/SKILL.md) | workflow | research | One-command parallel deep research with disjoint source ownership and a cited report |
| plan | [spec-driven-dev](../plugins/planning/skills/spec-driven-dev/SKILL.md) | workflow | planning | Spec-driven development pipeline with task-size detection and requirements/design/tasks/verification gates |
| plan | [test-planner](../plugins/qa/skills/test-planner/SKILL.md) | task | qa | Derive a verification plan from an approved spec, or the lightest verification artifact for one ticket: conditions by id, one owning test level per case, a verification method per NFR |
| plan | [test-case-review](../plugins/qa/skills/test-case-review/SKILL.md) | task | qa | Review test cases others wrote against the requirements they were designed from: a blind coverage baseline, a coverage matrix, case and suite findings a person decides, copy-ready comments the person posts |
| plan | [plan-critic](../plugins/core/skills/plan-critic/SKILL.md) | review | core | Self-review specs and plans for gaps before presenting them |
| plan | [initiative-planner](../plugins/orchestration/skills/initiative-planner/SKILL.md) | task | orchestration | Plan an initiative of several slices before work starts: level-1 charter (PDR or ADR), typed slice decomposition, derived concurrency, capability-tier routing, and the operator-only blockers |
| plan | [stacked-pr-planner](../plugins/orchestration/skills/stacked-pr-planner/SKILL.md) | task | orchestration | Plan branch/PR topology before the first commit: classify each deliverable by risk class and review lane, assign it to exactly one layer, emit a checkable layer table with re-plan triggers |
| build | [orchestrate](../plugins/orchestration/skills/orchestrate/SKILL.md) | workflow | orchestration | Orchestrator mode: decompose, delegate to native/external workers (codex, cursor-agent, grok), verify, synthesize |
| build | [agent-delegate](../plugins/orchestration/skills/agent-delegate/SKILL.md) | task | orchestration | Delegate one scoped, verified task to a named worker (codex, cursor, grok, deep-reasoner, fast-worker) |
| build | [parallel-session-safety](../plugins/orchestration/skills/parallel-session-safety/SKILL.md) | reference | orchestration | One-tree/many-writers coordination: file-ownership partitioning, shared-artifact collisions, verify-don't-reapply, and why a suite verdict is untrustworthy in a contended checkout |
| build | [python-conventions](../plugins/python/skills/python-conventions/SKILL.md) | reference | python | Python coding conventions (one class per file, typed models, DI at boundaries) |
| build | [vertical-slice](../plugins/python/skills/vertical-slice/SKILL.md) | reference | python | Vertical slice architecture patterns for feature-oriented codebases |
| build | [test-conventions](../plugins/python/skills/test-conventions/SKILL.md) | reference | python | Testing conventions: Testcontainers integration tests, fakes only at sanctioned seams, test-first red then green |
| build | [component-stories](../plugins/qa/skills/component-stories/SKILL.md) | task | qa | Add, change or review a part of a shared library of screen parts: its states first, one example for each that is catalogue entry, documentation and browser test at once, and a report of every state without one |
| review | [scout-review](../plugins/orchestration/skills/scout-review/SKILL.md) | workflow | orchestration | DoorDash-style three-stage review: cheap lead scout, strong deep reviewers, adversarial disprove-it pass (fable or opus combo) |
| review | [branch-diff-review](../plugins/orchestration/skills/branch-diff-review/SKILL.md) | review | orchestration | Review a branch's committed diff against its base and emit a findings report: gates with exit codes and scope, explicit not-reviewed section, and per-finding verification that bans re-rating from judgment |
| review | [pr-comment-resolver](../plugins/orchestration/skills/pr-comment-resolver/SKILL.md) | task | orchestration | Resolve reviewer comments in the layer that owns the code: per-thread verdict, owning-layer lookup by introducing commit, backup tags and preflight before any authorized cascade |
| review | [pr-review-concise](../plugins/orchestration/skills/pr-review-concise/SKILL.md) | review | orchestration | Adversarially review a pull request under an enforced comment-length budget: severity-labelled inline findings routed to the PR that owns the code, posted in one atomic call |
| review | [change-walk](../plugins/qa/skills/change-walk/SKILL.md) | task | qa | Have somebody who did not build a visible change walk through it in the running app before the merge: row by row on a build proved to be of that commit, on invented data, with a second reader for the pictures and a record of what nobody saw |
| close | [commit-message](../plugins/core/skills/commit-message/SKILL.md) | task | core | Generate conventional commit messages from the working diff |
| close | [post-task-review](../plugins/core/skills/post-task-review/SKILL.md) | workflow | core | Post-task review pipeline: blast radius, code review, documentation impact, learnings extraction, and a mandatory close self-challenge |
| close | [task-learnings](../plugins/core/skills/task-learnings/SKILL.md) | task | core | Extract and record project learnings after task completion |
| close | [ai-changelog](../plugins/core/skills/ai-changelog/SKILL.md) | task | core | Append structured entries to the AI infrastructure changelog |
| close | [ai-improvement-tracker](../plugins/core/skills/ai-improvement-tracker/SKILL.md) | task | core | Record testable improvement hypotheses for AI infrastructure changes |
| close | [initiative-cleanup](../plugins/orchestration/skills/initiative-cleanup/SKILL.md) | workflow | orchestration | Retire a finished initiative's artifacts safely: per-file partition and exhaustiveness census, artifact-kind classification, evidence and reference gates before any delete, and a self-review gate |
| release | [release-readiness](../plugins/qa/skills/release-readiness/SKILL.md) | task | qa | Assess one release candidate against the project's written release standard: membership from two sources, the declared area against the actual change, evidence from the candidate's own build, and a checker-computed outcome a named person decides |
| operate | [analyze-logs](../plugins/operations/skills/analyze-logs/SKILL.md) | task | operations | Root-cause analysis from structured or plain application logs — platform examples are GCP and Docker, the method is not — with task file creation |
| operate | [metric-validity-check](../plugins/operations/skills/metric-validity-check/SKILL.md) | task | operations | Test whether a metric, score or judge tracks a user-visible outcome before its number drives a decision: join the label to the artifact, report the seven linkage diagnostics, run a known-groups test over every metric, and return SEPARATES / DOES NOT SEPARATE / UNDERPOWERED / SUSPECT |
| learn | [learning-consolidator](../plugins/learning/skills/learning-consolidator/SKILL.md) | workflow | learning | Periodically drain the learnings store's intake into rules, skills, READMEs, and comments |
| learn | [session-retrospective](../plugins/learning/skills/session-retrospective/SKILL.md) | task | learning | Analyze Claude Code session history for behavioral patterns and workflow friction |
| learn | [consolidation-critic](../plugins/learning/skills/consolidation-critic/SKILL.md) | review | learning | Adversarial gate on a consolidation plan before it executes: challenges every promotion, archive and new-skill proposal, and audits that no drained entry lost its knowledge |
| learn | [hypothesis-validator](../plugins/learning/skills/hypothesis-validator/SKILL.md) | task | learning | Close the improvement-hypothesis loop: window guardrail, evidence for and against, CONFIRMED/REFUTED/INCONCLUSIVE/SUPERSEDED verdicts, a ledger-state report each pass (terminal entries stay put; no archive) and meta-synthesis |
| learn | [skill-creator](../plugins/skill-authoring/skills/skill-creator/SKILL.md) | task | skill-authoring | Interactive guide for building new Claude Code skills |
| learn | [skill-creation-workflow](../plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md) | workflow | skill-authoring | Research-backed skill creation pipeline (research, build, structural and content review) |
| learn | [skill-reviewer](../plugins/skill-authoring/skills/skill-reviewer/SKILL.md) | review | skill-authoring | Audit skills against the Agent Skills spec and determine workflow placement |
| learn | [skill-researcher](../plugins/skill-authoring/skills/skill-researcher/SKILL.md) | task | skill-authoring | Deep domain research producing a brief for skill creation |
| learn | [skill-content-reviewer](../plugins/skill-authoring/skills/skill-content-reviewer/SKILL.md) | review | skill-authoring | Verify skill content quality against its research brief |
| learn | [prior-art-review](../plugins/prior-art/skills/prior-art-review/SKILL.md) | workflow | prior-art | Analyse an outside source (a repository, its latest N releases, a local agent harness or an article) against this kit or project, or a team's own skills against the installed kit: inventory every practice, judge each on cited evidence, and write the extension plan with what not to copy, in one capped run of sub-agents |
| learn | [practice-inventory](../plugins/prior-art/skills/practice-inventory/SKILL.md) | task | prior-art | Acquire an outside source safely, take its census by host surface, map and partition it, and write one cited row per mechanism with its kind, carrier and evidence grade |
| learn | [practice-fit](../plugins/prior-art/skills/practice-fit/SKILL.md) | task | prior-art | Judge each inventoried practice against the target: kit status read at a cited line, an action with its reason, and a catalogue a checker script holds to the verdict rules |
| learn | [extension-plan](../plugins/prior-art/skills/extension-plan/SKILL.md) | task | prior-art | Turn a checked catalogue into the extension plan: one page the owner reads first, tiered suggestions that cover every planning row, what not to copy and why, and the next session's prompt |
| learn | [rescan-compare](../plugins/prior-art/skills/rescan-compare/SKILL.md) | task | prior-art | Rescan a source analysed before, or take a repository's latest N releases: the delta between two pins, or a blind run scored against the earlier findings for recall and precision with a planted control |
| support | [kit-setup](../plugins/core/skills/kit-setup/SKILL.md) | workflow | core | Seed or refresh project-owned AGENTS.md/CLAUDE.md/.ai files from plugin templates, placeholders filled from the detected project |
| support | [branch-switch](../plugins/core/skills/branch-switch/SKILL.md) | task | core | Safely stash, switch branch, and re-apply with conflict detection |
| support | [ai-docs-lookup](../plugins/core/skills/ai-docs-lookup/SKILL.md) | task | core | Fetch official AI provider docs before answering questions about model internals |
| support | [flow-mapping](../plugins/operations/skills/flow-mapping/SKILL.md) | task | operations | Map runtime scenarios, callers and invariants; validate flow documents against the code and reconcile cross-flow findings |
| support | [team-progress](../plugins/team/skills/team-progress/SKILL.md) | task | team | Change where a team's task stands by asking, each change through one pull request after a yes, and show or refresh the progress page |
| support | [team-docs](../plugins/team/skills/team-docs/SKILL.md) | task | team | Add or change a doc a whole team shares, after a search for one that exists and a check of its facts against the code, each change through one pull request after a yes; name the docs that may be out of date |

## What the kit does not have

| Phase | Missing step | What a team does until then |
|---|---|---|
| plan | ui-design | Draw the screens with your design tool and your own skill, and link them in the spec. product-brief writes the words on the screen, nothing else. |
| plan | architecture-record | initiative-planner writes one for a technical initiative, as its charter. For any other lasting decision keep a page of its own, for example in docs/adr/; in a team project, team-docs writes such pages. |
| build | code-conventions | Only Python has a pack. For another language, write the rules under Project rules in AGENTS.md. |
| review | code-security | Run a security check of the finished code yourself: your pipeline's scanner, or Claude Code's /security-review (not tried with the kit). plan-critic asks about security in the plan only. |
| release | ci-build | Your own pipeline builds and tests. The kit leaves this to you on purpose. |
| release | data-change | Write the change to stored data and the way back in the spec, try both on a copy of the real data, and let a person run it. plan-critic asks for the way back; no skill tries it. |
| release | deployment | Your own pipeline or a person deploys, with the way back written down first. The kit leaves this to you on purpose; release-readiness only says whether a version may go out. |
| operate | monitoring | Set alerts and backups in your platform, and name in the spec what you will watch. plan-critic asks about logs and metrics; no skill reads them live. |
| operate | incident-response | Keep one page of your own: who is called, how to stop the damage, who looks back afterwards. analyze-logs finds the cause and ends with a bug task. |
| operate | dependency-updates | Let a bot open the updates, and let a person judge each one like any other change. No skill reads security notices. |
| operate | product-retirement | Plan it with spec-driven-dev: users, data, contracts. The kit leaves this to you on purpose; initiative-cleanup retires plans, not products. |

<!-- process-map:end -->
