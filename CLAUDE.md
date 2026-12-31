# CLAUDE.md
@AGENTS.md

## Skills

This is a catalog, not an installation record. Invoke only skills from enabled
plugins in the host's inventory. Install an optional pack through the native plugin
manager when its workflow is needed; this file does not activate it.

### User-Invocable (use with `/skill-name`)
- `/lemmi-ai-kit-core:kit-setup` — Seed or refresh project-owned AGENTS.md/CLAUDE.md/.ai files from plugin templates, placeholders filled from the detected project
- `/lemmi-ai-kit-core:commit-message` — Generate conventional commit messages from the working diff
- `/lemmi-ai-kit-core:branch-switch` — Safely stash, switch branch, and re-apply with conflict detection
- `/lemmi-ai-kit-planning:spec-driven-dev` — Spec-driven development pipeline with task-size detection and requirements/design/tasks/verification gates
- `/lemmi-ai-kit-qa:test-planner` — Derive a verification plan from an approved spec, or the lightest verification artifact for one ticket: conditions by id, one owning test level per case, a verification method per NFR
- `/lemmi-ai-kit-core:post-task-review` — Post-task review pipeline: blast radius, code review, documentation impact, learnings extraction, and a mandatory close self-challenge
- `/lemmi-ai-kit-learning:learning-consolidator` — Periodically drain the learnings store's intake into rules, skills, READMEs, and comments
- `/lemmi-ai-kit-learning:session-retrospective` — Analyze Claude Code session history for behavioral patterns and workflow friction
- `/lemmi-ai-kit-planning:product-brief` — Shape a product idea into a team-readable task brief with assumption challenges and UX content
- `/lemmi-ai-kit-qa:requirements-review` — Review requirements others wrote before design and test design: anchored findings for the role that can answer, a blind scenario probe, a decision per finding, copy-ready questions the person posts
- `/lemmi-ai-kit-qa:test-case-review` — Review test cases others wrote against the requirements they were designed from: a blind coverage baseline, a coverage matrix, case and suite findings a person decides, copy-ready comments the person posts
- `/lemmi-ai-kit-qa:component-stories` — Add, change or review a part of a shared library of screen parts: its states first, one example for each that is catalogue entry, documentation and browser test at once, and a report of every state without one
- `/lemmi-ai-kit-qa:release-readiness` — Assess one release candidate against the project's written release standard: membership from two sources, the declared area against the actual change, evidence from the candidate's own build, and a checker-computed outcome a named person decides
- `/lemmi-ai-kit-qa:change-walk` — Have somebody who did not build a visible change walk through it in the running app before the merge: row by row on a build proved to be of that commit, on invented data, with a second reader for the pictures and a record of what nobody saw
- `/lemmi-ai-kit-team:team-progress` — Change where a team's task stands by asking, show or refresh the progress page, compare tasks with their pull requests; each change is one pull request, opened after a yes
- `/lemmi-ai-kit-team:team-docs` — Add or change a doc a whole team shares: search first, check the facts against each service's code, one pull request after a yes; name the docs that may be out of date
- `/lemmi-ai-kit-skill-authoring:skill-creator` — Interactive guide for building new Claude Code skills
- `/lemmi-ai-kit-skill-authoring:skill-creation-workflow` — Research-backed skill creation pipeline (research, build, structural and content review)
- `/lemmi-ai-kit-skill-authoring:skill-reviewer` — Audit skills against the Agent Skills spec and determine workflow placement
- `/lemmi-ai-kit-research:research-source-planner` — Build a deduplicated, single-owner source manifest before parallel research
- `/lemmi-ai-kit-research:research-source-claim` — Consumer protocol for fan-out agents: work only your assigned manifest sources
- `/lemmi-ai-kit-research:parallel-deep-research` — One-command parallel deep research with disjoint source ownership and a cited report
- `/lemmi-ai-kit-prior-art:prior-art-review` — Analyse an outside source (a repository, its latest N releases, a local agent harness or an article) against this kit or project, or a team's own skills against the installed kit: inventory every practice, judge each on cited evidence, and write the extension plan with what not to copy, in one capped run of sub-agents
- `/lemmi-ai-kit-prior-art:practice-inventory` — Acquire an outside source safely, take its census by host surface, map and partition it, and write one cited row per mechanism with its kind, carrier and evidence grade
- `/lemmi-ai-kit-prior-art:practice-fit` — Judge each inventoried practice against the target: kit status read at a cited line, an action with its reason, and a catalogue a checker script holds to the verdict rules
- `/lemmi-ai-kit-prior-art:extension-plan` — Turn a checked catalogue into the extension plan: one page the owner reads first, tiered suggestions that cover every planning row, what not to copy and why, and the next session's prompt
- `/lemmi-ai-kit-prior-art:rescan-compare` — Rescan a source analysed before, or take a repository's latest N releases: the delta between two pins, or a blind run scored against the earlier findings for recall and precision with a planted control
- `/lemmi-ai-kit-orchestration:orchestrate` — Orchestrator mode: decompose, delegate to native/external workers (codex, cursor-agent, grok), verify, synthesize
- `/lemmi-ai-kit-orchestration:agent-delegate` — Delegate one scoped, verified task to a named worker (codex, cursor, grok, deep-reasoner, fast-worker)
- `/lemmi-ai-kit-orchestration:scout-review` — DoorDash-style three-stage review: cheap lead scout, strong deep reviewers, adversarial disprove-it pass (fable or opus combo)
- `/lemmi-ai-kit-orchestration:initiative-cleanup` — Retire a finished initiative's artifacts safely: per-file partition and exhaustiveness census, artifact-kind classification, evidence and reference gates before any delete, and a self-review gate
- `/lemmi-ai-kit-orchestration:branch-diff-review` — Review a branch's committed diff against its base and emit a findings report: gates with exit codes and scope, explicit not-reviewed section, and per-finding verification that bans re-rating from judgment
- `/lemmi-ai-kit-orchestration:pr-comment-resolver` — Resolve reviewer comments in the layer that owns the code: per-thread verdict, owning-layer lookup by introducing commit, backup tags and preflight before any authorized cascade
- `/lemmi-ai-kit-orchestration:pr-review-concise` — Adversarially review a pull request under an enforced comment-length budget: severity-labelled inline findings routed to the PR that owns the code, posted in one atomic call
- `/lemmi-ai-kit-orchestration:initiative-planner` — Plan an initiative of several slices before work starts: level-1 charter (PDR or ADR), typed slice decomposition, derived concurrency, capability-tier routing, and the operator-only blockers
- `/lemmi-ai-kit-orchestration:stacked-pr-planner` — Plan branch/PR topology before the first commit: classify each deliverable by risk class and review lane, assign it to exactly one layer, emit a checkable layer table with re-plan triggers
- `/lemmi-ai-kit-operations:flow-mapping` — Map runtime scenarios, callers and invariants; validate flow documents against the code and reconcile cross-flow findings
- `/lemmi-ai-kit-operations:analyze-logs` — Root-cause analysis from structured or plain application logs — platform examples are GCP and Docker, the method is not — with task file creation
- `/lemmi-ai-kit-operations:metric-validity-check` — Test whether a metric, score or judge tracks a user-visible outcome before its number drives a decision: join the label to the artifact, report the seven linkage diagnostics, run a known-groups test over every metric, and return SEPARATES / DOES NOT SEPARATE / UNDERPOWERED / SUSPECT

### Auto-Loaded by Claude (background knowledge)
- ai-docs-lookup — Fetch official AI provider docs before answering questions about model internals
- parallel-session-safety — One-tree/many-writers coordination: file-ownership partitioning, shared-artifact collisions, verify-don't-reapply, and why a suite verdict is untrustworthy in a contended checkout
- python-conventions — Python coding conventions (one class per file, typed models, DI at boundaries)
- vertical-slice — Vertical slice architecture patterns for feature-oriented codebases
- test-conventions — Testing conventions: Testcontainers integration tests, fakes only at sanctioned seams, test-first red then green

### Internal Pipeline Skills (invoked by workflows or directly by the model; hidden from the `/` menu)
- plan-critic — Self-review specs and plans for gaps before presenting them
- task-learnings — Extract and record project learnings after task completion
- ai-changelog — Append structured entries to the AI infrastructure changelog
- consolidation-critic — Adversarial gate on a consolidation plan before it executes: challenges every promotion, archive and new-skill proposal, and audits that no drained entry lost its knowledge
- hypothesis-validator — Close the improvement-hypothesis loop: window guardrail, evidence for and against, CONFIRMED/REFUTED/INCONCLUSIVE/SUPERSEDED verdicts, a ledger-state report each pass (terminal entries stay put; no archive) and meta-synthesis
- ai-improvement-tracker — Record testable improvement hypotheses for AI infrastructure changes
- skill-researcher — Deep domain research producing a brief for skill creation
- skill-content-reviewer — Verify skill content quality against its research brief
