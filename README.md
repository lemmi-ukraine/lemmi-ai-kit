# lemmi-ai-kit

**Plan before code. Review what came out. Keep the lessons.** A development process
your AI coding agent follows — agent skills for Claude Code and Codex, installed as a
plugin, not copied into your repository.

[![CI](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/ci.yaml/badge.svg)](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/ci.yaml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/lemmi-ukraine/lemmi-ai-kit)](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases/latest)

Coding agents are good at writing code and weak at the process around it: agreeing
what to build before building it, reviewing what came out, and remembering what went
wrong last time. This kit offers that process as native plugins for **Claude Code**
and **Codex**. Across five optional packs it carries 43 skills — a
*skill* being a markdown document your agent loads when it becomes relevant, not code
your project depends on — plus the files that hold your team's own conventions.

**What it covers:** spec-driven development with approval gates · AI code review of your
own work, a branch or a pull request · QA review of requirements and test cases written by
others, and of release candidates · multi-agent orchestration and stacked pull requests · cited
parallel research · a learning loop that turns session lessons into `AGENTS.md` rules · a
team map for products split across several service repositories · local counts of kit use and tokens, which a team
can share.

Your project receives no copied kit skills. Your conventions stay yours, in files
you own, and they take precedence over the kit's.

**Who it is for:** developers and teams using Claude Code or Codex. Not for hands-off
generation: the planning workflows stop for your approval. Not a sandbox: skills run with
your agent's permissions.

**What it runs:** markdown skills, some with scripts, plus Core's hooks, a support CLI with no
third-party Python package, and a bundled file-search binary checked by SHA-256. You need uv
and Git; uv fetches Python 3.11 or newer if it is missing, and flow-mapping fetches its C#, Go
and TypeScript parsers the first time it reads such code. [What to check before you install](SECURITY.md#if-you-install-this-kit).

[See it work](#see-it-work) · [What's new](#whats-new) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Find a workflow](#choose-a-workflow) · [Choose packs](#what-you-get) · [Install](#install) · [Project setup](#set-up-a-project) · [Documentation](#documentation)

## See it work

Ask for a change of medium size:

```text
/lemmi-ai-kit-core:spec-driven-dev add a CSV export of invoices
```

1. The agent sizes the change and writes its plan to `.specs/<task>/`: an overview, the
   spec, the tasks and a test plan. Then it stops until you approve.
2. It builds the tasks, with the convention skills of your packs loaded by themselves.
3. [`post-task-review`](#review-your-own-finished-work) checks the result, updates the docs
   it affects, saves what it learned to the task's own file in `.ai/learnings/`, and works out
   from git whether the work is safe to close.
4. Later, [`learning-consolidator`](#turn-accumulated-lessons-into-durable-rules) turns those
   lessons into project rules, with your approval, so the next task starts with them.

## What's new

Added in December 2026. [CHANGELOG.md](CHANGELOG.md) lists every change with its reason and
the measurement behind it.

- **QA review before you build and before you release.** [`requirements-review`](#check-requirements-others-wrote-before-building-on-them)
  checks a ticket, an epic or a spec before design starts;
  [`test-case-review`](#check-test-cases-others-wrote-against-their-requirements) matches a test
  suite against its requirements from a blind baseline;
  [`release-readiness`](#decide-whether-a-release-candidate-may-go-out) assesses one release
  candidate against your written release standard. You decide every finding, a checker script
  computes the release outcome, and nothing is posted for you.
- **One team map for several service repositories.** [`kit-setup workspace`](#map-a-team-of-service-repositories)
  reads what each service declares and writes `.ai/team-map.md`; the kit's `spec-check --workspace`
  command compares the map with the repositories and, given a spec, the spec's declared services,
  contracts and flows with each other.
- **API request collections beside the code.** A repository can keep one
  [Bruno collection](#keep-an-api-request-collection-beside-the-code) that `spec-driven-dev`
  updates in the same pull request as the endpoint. QA opens it in the Bruno app, and an agent
  runs it only on its own work or on a branch a person has reviewed.
- **The kit measures its own use, locally.** At each hand-off and close, `task-learnings` records
  which kit skills and commands the sessions used, and their tokens by model, in a
  [ledger in `.ai/usage/`](#see-which-kit-skills-your-sessions-use), once your `.gitignore` lists
  that folder; `session-retrospective` turns it into a table.
- **Usage a team can share, checked in CI.** A team that sets `share = true` in its team repository's
  `.ai/kit-usage.toml` gets, at each member's runs, a new file of that member's new usage records under
  `.ai/team-usage/`, which the member commits like any other file.
  `usage check` is the CI gate that accepts nothing there but added files of valid records, and the
  usage table counts each record once across machines. [Sharing usage with a team](docs/sharing-usage-with-a-team.md)
  is the team lead's page.
- **One lessons file per task.** Lessons go to the task's own file in `.ai/learnings/` instead of one
  shared `.ai/learnings.md`, so sessions working at the same time no longer hold up each other's
  commits. Every reader reads the old file beside the store until an approved drain empties it, and
  nothing is migrated.
- **Instructions sized for Codex, lessons loaded by place.** `lint instructions` reports where Codex's
  byte budget cuts `AGENTS.md`. A lesson that matters for one folder goes to a path-scoped rule or that
  folder's README rather than the always-loaded file, and an opt-in Claude Code hook reminds a session
  to read a folder's README before editing there.
- **Review effort in proportion to risk.** A script decides whether a stop gets the full
  [post-task review](#review-your-own-finished-work) or a light close, and the "Safe to close"
  line is computed from git. A batch of patches gets one review per patch and one cold read, and a
  research run caps its owners and agents and asks before going past the cap.

## Quick start

1. Install Core: paste [the install prompt](#paste-this-prompt) into your agent, or in Claude
   Code run:

   ```sh
   claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit
   claude plugin install lemmi-ai-kit-core@lemmi
   ```

   For [Codex](#codex) and the other packs, see [Install](#install).
2. In a new session in your project, run `/lemmi-ai-kit-core:kit-setup`. It writes your
   `AGENTS.md`, `CLAUDE.md` and `.ai/` files from what it finds in the project.
3. Start a task with `/lemmi-ai-kit-core:spec-driven-dev <what you want built>`, or pick
   another workflow [below](#choose-a-workflow).

**Already have a project under way?** Core skills to start with:

- Review a change you just finished: `/lemmi-ai-kit-core:post-task-review`
- Check requirements someone else wrote, before you build on them: `/lemmi-ai-kit-core:requirements-review <ticket, epic or spec>`

## How it works

Each stage of the work has a skill: you start it, or the agent loads it when the stage
comes up. Small changes skip the spec, and the [cards below](#choose-a-workflow) cover every
workflow, including the ones this picture leaves out.

```mermaid
flowchart TB
    subgraph first[" "]
        direction LR
        shape["1 · Shape the idea<br/><br/>product-brief<br/>requirements-review"] --> plan["2 · Plan and verify<br/><br/>spec-driven-dev<br/>test-planner<br/>test-case-review<br/>plan-critic"] --> build["3 · Implement<br/><br/>coding conventions"]
    end
    subgraph second[" "]
        direction LR
        review["4 · Review the result<br/><br/>post-task-review<br/>branch-diff-review<br/>pr-review-concise"] --> learn["5 · Capture learnings<br/><br/>task-learnings"] --> rules["6 · Improve project rules<br/><br/>learning-consolidator<br/>↺ rules the next task reads"]
        release["Decide the release<br/><br/>release-readiness"]
        review -. "when a release candidate is ready" .-> release
        release ~~~ corner[" "]
    end
    first --> second
    style first fill:none,stroke:none
    style second fill:none,stroke:none
    style corner fill:none,stroke:none
```

All of these are Core skills except `branch-diff-review` and `pr-review-concise`, which come
with Orchestration. The coding conventions are skills too, from Core and the Python pack, and
they load by themselves.

The skills stay in the plugin, and what they write stays in your repository:

```mermaid
flowchart RL
    subgraph plugin["The plugin · updated by your plugin manager"]
        skills[Skills]
        cli[Checks and the support CLI]
        hooks[Hooks]
    end
    subgraph repo["Your repository"]
        agents["AGENTS.md and CLAUDE.md · yours; your rules win"]
        templates[".ai/templates/ · copies the kit manages"]
        logs[".ai/ logs and registers · yours"]
        specs[".specs/ · the plans the workflows write"]
    end
    plugin -- "kit-setup seeds" --> agents
    plugin -- "kit-setup refreshes when asked" --> templates
    plugin -- "workflows add as you work" --> logs
    plugin -- "workflows write" --> specs
```

## Choose a workflow

Pick the outcome you need below; linked names open the full skill instructions.
In Claude Code, use `/lemmi-ai-kit-<pack>:<skill>`. In Codex, ask for the installed
skill by its full name, for example:

```text
Use lemmi-ai-kit-core:spec-driven-dev to plan account deletion.
Use lemmi-ai-kit-orchestration:pr-review-concise to review <PR URL>.
Use lemmi-ai-kit-research:parallel-deep-research to compare PostgreSQL and SQLite
for a desktop app. Prefer official sources and verify the central claims.
```

These are separate requests, not a script. Start only the workflow you need;
small changes do not need the full lifecycle.

| I want to… | Skill | Pack |
|---|---|---|
| [Turn an idea into a team task](#turn-an-idea-into-a-team-task) | `product-brief` | Core |
| [Check requirements others wrote before building on them](#check-requirements-others-wrote-before-building-on-them) | `requirements-review` | Core |
| [Check test cases others wrote against their requirements](#check-test-cases-others-wrote-against-their-requirements) | `test-case-review` | Core |
| [Decide whether a release candidate may go out](#decide-whether-a-release-candidate-may-go-out) | `release-readiness` | Core |
| [Agree what to build before coding](#agree-what-to-build-before-coding) | `spec-driven-dev` | Core |
| [Keep an API request collection beside the code](#keep-an-api-request-collection-beside-the-code) | `spec-driven-dev` | Core |
| [Map a team of service repositories](#map-a-team-of-service-repositories) | `kit-setup` | Core |
| [Coordinate work across several sessions](#coordinate-work-across-several-sessions) | `initiative-planner` | Orchestration |
| [Split one session's work among agents](#split-one-sessions-work-among-agents) | `orchestrate` | Orchestration |
| [Decide how to divide dependent PRs](#decide-how-to-divide-dependent-prs) | `stacked-pr-planner` | Orchestration |
| [Finish an initiative](#finish-an-initiative) | `initiative-cleanup` | Orchestration |
| [Review your own finished work](#review-your-own-finished-work) | `post-task-review` | Core |
| [Review a branch before its pull request](#review-a-branch-before-its-pull-request) | `branch-diff-review` | Orchestration |
| [Review a pull request](#review-a-pull-request) | `pr-review-concise` | Orchestration |
| [Investigate a change in depth](#investigate-a-change-in-depth) | `scout-review` | Orchestration |
| [Fix what reviewers asked for](#fix-what-reviewers-asked-for) | `pr-comment-resolver` | Orchestration |
| [Research a question across sources](#research-a-question-across-sources) | `parallel-deep-research` | Research |
| [Map how a subsystem behaves](#map-how-a-subsystem-behaves) | `flow-mapping` | Core |
| [Find out why something failed](#find-out-why-something-failed) | `analyze-logs` | Core |
| [Test whether a metric tracks what users see](#test-whether-a-metric-tracks-what-users-see) | `metric-validity-check` | Core |
| [Check what an AI API supports today](#check-what-an-ai-api-supports-today) | `ai-docs-lookup` | Core |
| [Understand recurring agent mistakes](#understand-recurring-agent-mistakes) | `session-retrospective` | Core |
| [See which kit skills your sessions use](#see-which-kit-skills-your-sessions-use) | `session-retrospective` | Core |
| [Turn accumulated lessons into durable rules](#turn-accumulated-lessons-into-durable-rules) | `learning-consolidator` | Core |
| [Build a skill from domain research](#build-a-skill-from-domain-research) | `skill-creation-workflow` | Skill Authoring |
| [Create a scoped skill or audit an existing one](#create-a-scoped-skill-or-audit-an-existing-one) | `skill-creator` | Skill Authoring |

### Plan and deliver

#### Turn an idea into a team task

- **Skill:** Core · [product-brief](plugins/core/skills/product-brief/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:product-brief <your idea>`
- **You get:** A codebase-grounded brief with challenged assumptions, and UX copy unless the feature is backend-only

<details><summary>See the flow</summary>

```mermaid
flowchart TB
    a["codebase research"] --> b["two or three assumption challenges"]
    b -- "you answer them all" --> c["the brief in tasks/FEATURE-*.md"]
    c --> d["self-review"]
    d --> e["asks what to adjust"]
    e -- "you review, then run it" --> f["spec-driven-dev"]
    e -- "several sessions, needs Orchestration pack" --> g["initiative-planner"]
    g ~~~ f
```

If the self-review finds a gap only you can settle, it asks you when it shows the brief. Without
the Orchestration pack the brief is still complete: plan one bounded slice of it with
`spec-driven-dev`.

</details>

#### Check requirements others wrote before building on them

- **Skill:** Core · [requirements-review](plugins/core/skills/requirements-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:requirements-review <ticket, epic or spec>`
- **You get:** Findings on requirements others wrote, and questions ready for you to post

<details><summary>What it produces</summary>

Findings anchored in the sources and addressed to the role that can answer them, an optional blind scenario probe, your decision on each finding, and copy-ready questions you post

</details>

#### Check test cases others wrote against their requirements

- **Skill:** Core · [test-case-review](plugins/core/skills/test-case-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:test-case-review <test cases and their requirements>`
- **You get:** A coverage matrix and findings you decide, with comments ready to post

<details><summary>What it produces</summary>

A blind coverage baseline from the requirements, a coverage matrix, findings on the cases and the suite that you decide, and copy-ready comments you post; nothing changes in your test tool

</details>

#### Decide whether a release candidate may go out

- **Skill:** Core · [release-readiness](plugins/core/skills/release-readiness/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:release-readiness <build, version or commit range>`
- **You get:** An outcome for the candidate, computed against your written release standard

<details><summary>What it produces</summary>

An outcome computed against your written release standard from results on the candidate's own build, what is under-verified, and a follow-up plan a named person decides; nothing is approved or posted for you

</details>

#### Agree what to build before coding

- **Skill:** Core · [spec-driven-dev](plugins/core/skills/spec-driven-dev/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:spec-driven-dev <the change>`
- **You get:** A spec sized to the change, with approval gates and a test plan

<details><summary>What it produces</summary>

Specs sized to the change, approval gates and a verification plan; [test-planner](plugins/core/skills/test-planner/SKILL.md) can also plan tests from an approved design, or the lightest verification for one ticket: a fix verification, a checklist, or written test cases

</details>

<details><summary>See the flow</summary>

```mermaid
flowchart TB
    a["sizing, which you can override"] -- "small: build it directly" --> f["build"]
    a -- "medium: you answer any blocking questions" --> b["spec, tasks, test plan"]
    b -- "you approve" --> f
    a -- "large: you answer any blocking questions" --> c["requirements"]
    c -- "you approve" --> d["design"]
    d -- "you approve" --> e["tasks and verification plan, in parallel"]
    e -- "you approve each" --> f
    f -- "scope change, or design change outside a class you delegated: you agree" --> f
    f --> g["post-task-review"]
```

Before each approval the agent runs `plan-critic` and shows the spec's overview first. Expect the
parallel drafts to bring design changes, which you settle before the build; during the build, a
scope change, or a design change outside a class you delegated, waits for you and a detail is only
logged. With the Orchestration pack,
`initiative-cleanup` later keeps or deletes a shipped spec once you approve, by the team's
recorded choice, deleting it when none is recorded.

</details>

#### Keep an API request collection beside the code

- **When:** A service exposes an HTTP API that QA or agents call
- **Skill:** Core · [spec-driven-dev](plugins/core/skills/spec-driven-dev/SKILL.md), with its [Bruno recipe](plugins/core/skills/spec-driven-dev/references/bruno-collection.md)
- **You type:** One line under `### Project rules` in your `AGENTS.md`, such as `API collection: bruno, docs/api-collection`, with its reason on the next line; then plan endpoint changes as usual
- **You get:** One request file per endpoint, added, edited or deleted in the same pull request as the endpoint, and a removed endpoint listed in the design's API Changes

<details><summary>How it runs</summary>

QA opens the folder in the Bruno app, and agents run it with Bruno's CLI at the version the recipe
was trialled with. An agent runs a collection only on its own work or on a branch a person has
reviewed, and a credential never goes into a startup file as plain text. In a workspace, `kit-setup workspace`
asks once whether the services use a collection and writes the line for all of them. The recipe
ran on a synthetic service and is untried on a real one.

</details>

#### Map a team of service repositories

- **When:** Your product is split across several service repositories under one parent folder
- **Skill:** Core · [kit-setup](plugins/core/skills/kit-setup/SKILL.md), workspace mode
- **You type:** `/lemmi-ai-kit-core:kit-setup workspace`, in the parent folder
- **You get:** A team map with a row per service in `.ai/team-map.md`, which a session reads when it needs it; [how it is laid out](#a-team-with-several-service-repositories)

#### Coordinate work across several sessions

- **Skill:** Orchestration · [initiative-planner](plugins/orchestration/skills/initiative-planner/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:initiative-planner <the initiative>`
- **You get:** A charter, branch topology, execution plan and roadmap; hand-off notes between sessions can pin, by digest, the documents they rely on

#### Split one session's work among agents

- **Skill:** Orchestration · [orchestrate](plugins/orchestration/skills/orchestrate/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:orchestrate <the task>`
- **You get:** Scoped assignments and verified results; use [agent-delegate](plugins/orchestration/skills/agent-delegate/SKILL.md) for one named worker

#### Decide how to divide dependent PRs

- **Skill:** Orchestration · [stacked-pr-planner](plugins/orchestration/skills/stacked-pr-planner/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:stacked-pr-planner <the work>`
- **You get:** A layer table assigning each deliverable its branch, risk and review lane

#### Finish an initiative

- **Skill:** Orchestration · [initiative-cleanup](plugins/orchestration/skills/initiative-cleanup/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:initiative-cleanup <the initiative>`
- **You get:** A reconciled roadmap, retired specs and forward plan; destructive cleanup requires approval

For everyday Git work, Core provides [branch-switch](plugins/core/skills/branch-switch/SKILL.md)
for preserving local changes while switching and [commit-message](plugins/core/skills/commit-message/SKILL.md)
for a conventional message from the staged diff. Publishing and destructive actions
remain subject to your authorization.

### Review and resolve

#### Review your own finished work

- **When:** Work at any completion event: a finished task of any size, a precondition stop, a gate report, a hand-off; a stop that changed nothing outside `.ai/`, `.specs/` and `tasks/` since the task's recorded start closes light, by a script's verdict
- **Skill:** Core · [post-task-review](plugins/core/skills/post-task-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:post-task-review`
- **You get:** Code and convention review, documentation impact and captured learnings, and a “Safe to close” line worked out from git

<details><summary>See the flow</summary>

```mermaid
flowchart TB
    w["review weight, printed by a script from git"] -- "full: the task's close, or a stop the script calls full (work outside .ai/, .specs/ and tasks/, or could not measure)" --> a["blast radius"]
    w -- "light: a stop before the close that changed only those folders" --> l["close self-challenge and checkpoint"]
    l --> g
    a --> b["code and convention review, with fixes"]
    b --> c["documentation impact, with doc updates"]
    c --> d["learnings into .ai/learnings/"]
    d --> e["close self-challenge"]
    e --> f["report"]
    f --> g["Safe to close line from git"]
```

It runs through without stopping for your approval. You read the report's step inventory first,
and its last line is printed by a script that reads git, pasted as printed.

</details>

#### Review a branch before its pull request

- **When:** Committed work before a PR exists
- **Skill:** Orchestration · [branch-diff-review](plugins/orchestration/skills/branch-diff-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:branch-diff-review <base>`
- **You get:** A durable findings document against a base ref; excludes uncommitted changes; its line citations are checked

<details><summary>See the flow</summary>

```mermaid
flowchart TB
    a["branch against base, uncommitted work excluded"] --> b["ownership map"]
    b --> c["findings from built-in code-review"]
    c --> d["each finding verified"]
    d --> e["anchors re-checked"]
    e --> f["findings document, line citations checked"]
    f -- "you fill Decision lines and commit" --> g["report tracked in git"]
    f -- "only if orchestration context exists" --> h["routing hand-off"]
    h ~~~ g
```

It reviews the branch you have checked out against the base you name. When sibling branches carry
the same commits, nothing is routed until you settle which branch owns the code, and a finding you
decline is never routed.

</details>

#### Review a pull request

- **When:** An existing PR or stack
- **Skill:** Orchestration · [pr-review-concise](plugins/orchestration/skills/pr-review-concise/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:pr-review-concise <PR URL>`
- **You get:** Short, actionable inline findings; posting requires authorization

#### Investigate a change in depth

- **When:** A change needing deeper investigation
- **Skill:** Orchestration · [scout-review](plugins/orchestration/skills/scout-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:scout-review <branch, PR or diff>`
- **You get:** Parallel reviewers trace leads beyond the diff and try to disprove findings before reporting

#### Fix what reviewers asked for

- **When:** Review comments that need fixing
- **Skill:** Orchestration · [pr-comment-resolver](plugins/orchestration/skills/pr-comment-resolver/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:pr-comment-resolver <PR URL>`
- **You get:** Evidence-backed verdicts and fixes in the owning branch; force-pushes require authorization

### Research and diagnose

#### Research a question across sources

- **Your question:** “What do the sources support?”
- **Skill:** Research · [parallel-deep-research](plugins/research/skills/parallel-deep-research/SKILL.md)
- **You type:** `/lemmi-ai-kit-research:parallel-deep-research <your question>`
- **You get:** A cited report and source manifest, with one owner per source

#### Map how a subsystem behaves

- **Your question:** “How does this subsystem behave?”
- **Skill:** Core · [flow-mapping](plugins/core/skills/flow-mapping/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:flow-mapping <subsystem>`
- **You get:** Runtime scenarios, callers, invariants, cross-flow links and a risk register when findings exist

#### Find out why something failed

- **Your question:** “Why did this fail?”
- **Skill:** Core · [analyze-logs](plugins/core/skills/analyze-logs/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:analyze-logs <log file>`
- **You get:** Reconstructed event sequences and findings checked against the code

#### Test whether a metric tracks what users see

- **Your question:** “Does this score track user outcomes?”
- **Skill:** Core · [metric-validity-check](plugins/core/skills/metric-validity-check/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:metric-validity-check <metric>`
- **You get:** Outcome linkage, a separation test and an explicit verdict on what the metric supports

#### Check what an AI API supports today

- **Your question:** “What does this AI API support now?”
- **Skill:** Core · [ai-docs-lookup](plugins/core/skills/ai-docs-lookup/SKILL.md)
- **You type:** Your question, as usual; this skill loads by itself
- **You get:** Current official documentation checked against the question

**Research workflows:** parallel research uses [research-source-planner](plugins/research/skills/research-source-planner/SKILL.md)
to curate and assign sources, then [research-source-claim](plugins/research/skills/research-source-claim/SKILL.md)
for each worker. For separate sessions, give each the same manifest and its owner ID.
Additional claim verification is opt-in; source ownership alone does not prove
correctness. Use ordinary search for a simple lookup. Research needs no Orchestration pack.

**Flow mapping:** documents and project overrides stay in your repository; validators
stay in the plugin. [What each language gets](plugins/core/README.md#flow-mapping).

### Improve the process and create skills

#### Understand recurring agent mistakes

- **Skill:** Core · [session-retrospective](plugins/core/skills/session-retrospective/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:session-retrospective <period>`
- **You get:** A behavioral report grounded in Claude Code session history

#### See which kit skills your sessions use

- **Skill:** Core · [session-retrospective](plugins/core/skills/session-retrospective/SKILL.md), from the counts [task-learnings](plugins/core/skills/task-learnings/SKILL.md) records
- **You type:** `/lemmi-ai-kit-core:session-retrospective <period>`
- **You get:** A table of the kit skills and commands used in the period, by main thread, sub-agents and Workflow agents; how many closed tasks loaded each mandated skill; the skills nobody loaded; and a Tokens part with the ledger's token figures

<details><summary>What it records</summary>

`task-learnings` appends each session's counts at every hand-off and close, and the retrospective
sweeps in the sessions no hand-off covered, to `.ai/usage/ledger.jsonl`. The ledger holds counts,
dates, kit ids, tool and program names, task slugs, session ids, version strings and each
session's tokens by model and skill, never message text or a path. In a git project it records
nothing until git ignores `.ai/usage/` (add it to your `.gitignore`). A day with no data reads "not
measured", never 0, and low use alone is never a reason to retire a skill. A team can share these
records in one of its repositories, with a CI check that keeps them append-only:
[Sharing usage with a team](docs/sharing-usage-with-a-team.md).

</details>

#### Turn accumulated lessons into durable rules

- **Skill:** Core · [learning-consolidator](plugins/core/skills/learning-consolidator/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:learning-consolidator`
- **You get:** Reviewed promotions into rules, skills and module docs; nothing promoted or removed before you approve

<details><summary>See the flow</summary>

```mermaid
flowchart TB
    a["inventory and near-duplicates in the learnings store"] --> b["entry-by-entry analysis"]
    b --> c["consolidation plan"]
    c -- "you approve the plan" --> d["promotions into rules, skills, READMEs"]
    d -- "you commit and snapshot the store" --> e["clean-up and landing audit"]
    e --> f["cross-reference check"]
    f --> v["hypothesis validation: the approved verdicts written"]
    v --> g["changelog entry and summary draft"]
    g --> h["consolidation critic"]
```

With `--dry-run` the run ends at the plan. A blocker the critic finds is resolved before the run is
reported complete, and one that only you can decide heads the summary.

</details>

#### Build a skill from domain research

- **Skill:** Skill Authoring · [skill-creation-workflow](plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md)
- **You type:** `/lemmi-ai-kit-skill-authoring:skill-creation-workflow <skill idea>`
- **You get:** A researched, reviewed new skill, trialled for real when it is non-trivial

<details><summary>What it produces</summary>

A research brief, skill files, structural/content reviews and a real trial for non-trivial skills; Research pack optional

</details>

#### Create a scoped skill or audit an existing one

- **Skill:** Skill Authoring · [skill-creator](plugins/skill-authoring/skills/skill-creator/SKILL.md) / [skill-reviewer](plugins/skill-authoring/skills/skill-reviewer/SKILL.md)
- **You type:** `/lemmi-ai-kit-skill-authoring:skill-creator`, or `/lemmi-ai-kit-skill-authoring:skill-reviewer <skill>` to audit one
- **You get:** Guided authoring or an audit of structure, portability and workflow placement

<details>
<summary><strong>Automatic and internal skills — what runs inside these workflows</strong></summary>

These support the entry points above; some intentionally do not appear in the slash menu.

| Area | Supporting skills |
|---|---|
| Planning and implementation | Core's [plan-critic](plugins/core/skills/plan-critic/SKILL.md) challenges specs and checks the line citations in them; [vertical-slice](plugins/core/skills/vertical-slice/SKILL.md) guides Python backend structure. Python adds [python-conventions](plugins/python/skills/python-conventions/SKILL.md) and [test-conventions](plugins/python/skills/test-conventions/SKILL.md). |
| Learning loop | Core's [task-learnings](plugins/core/skills/task-learnings/SKILL.md) captures findings; [ai-changelog](plugins/core/skills/ai-changelog/SKILL.md) records infrastructure changes; [ai-improvement-tracker](plugins/core/skills/ai-improvement-tracker/SKILL.md) records testable predictions. [hypothesis-validator](plugins/core/skills/hypothesis-validator/SKILL.md) checks the evidence, and [consolidation-critic](plugins/core/skills/consolidation-critic/SKILL.md) audits promoted rules. |
| Shared working trees | Orchestration's [parallel-session-safety](plugins/orchestration/skills/parallel-session-safety/SKILL.md) governs ownership, exclusive resources and verification across sessions. |
| Skill authoring | [skill-researcher](plugins/skill-authoring/skills/skill-researcher/SKILL.md) supplies domain research; [skill-content-reviewer](plugins/skill-authoring/skills/skill-content-reviewer/SKILL.md) checks substance alongside the structural audit. |

</details>

## What you get

Start with Core for the development lifecycle, then add the packs your work needs.

| Pack | Use it for | Requires |
|---|---|---|
| [Core](plugins/core/README.md) | Project setup, product briefs, specs, verification, diagnosis and learnings | — |
| [Orchestration](plugins/orchestration/README.md) | Delegation, initiatives, stacked PRs and deeper code reviews | Core ≥ 0.2.0 |
| [Research](plugins/research/README.md) | Parallel research with explicit source ownership | — |
| [Skill Authoring](plugins/skill-authoring/README.md) | Creating, researching and auditing reusable skills | Core ≥ 0.2.0 |
| [Python](plugins/python/README.md) | Coding and testing conventions, loaded when relevant | — |

Install one pack, several, or all five. Fresh Claude installs of a dependent pack
install Core automatically; upgrade an existing Core first. On Codex, add or
refresh Core before Orchestration or Skill Authoring. Core also bundles the
[FFF file-search MCP](plugins/core/README.md#fff-file-search) for both hosts,
using uv with no separate FFF installation.

## Install

Installation is an **agent task**. Open your project in Claude Code or Codex and
paste the prompt below. You need an authenticated client with plugin support,
Git and uv available. The agent may need the client's normal permission approval
to install plugins or edit project settings.

**Updating, or a skill missing?** Start a new session after an install or update, so the
client loads the skills; in Claude Code, `claude plugin details lemmi-ai-kit-core` shows
Core's installed version and lists its skills (name another pack to check that one). The FAQ
covers [updating each pack](docs/faq.md#how-do-skills-get-updated) and
[commands that stopped working after an upgrade from 0.1.x](docs/faq.md#my-lemmi-ai-kit-commands-stopped-working-what-happened).

### Paste this prompt

The prompt installs Core, and the Python pack if your project uses Python, then runs
`kit-setup`. Open it to copy it.

<details>
<summary>Show the install prompt</summary>

<!-- agent-install-prompt:begin -->
```text
Install and set up Lemmi AI Kit in the project open in this session.
Source: the public repository at https://github.com/lemmi-ukraine/lemmi-ai-kit.
Use its default branch unless I provide a ref. Read its README and the installed
kit-setup instructions before changing project files.

Use this client's native plugin manager. Install and enable Core, plus the
Python pack only if the project actually uses Python. In an empty project,
start with Core only; do not choose a framework or create application code.
Install other optional packs only if I request them. Reuse an existing matching
marketplace; do not replace a different source or remove other plugins.
Let the native plugin manager fetch and cache the public marketplace; keep the kit
source outside this project and do not copy its skills into project-owned directories.

I authorize the selected plugin installs, missing AI configuration files, and
clearly marked additive kit sections in existing instructions. Preserve all
existing rules, settings, source files and .ai history. Never use --reseed or
copy kit skills into .claude/skills or .agents/skills. Use uv for Python.

Run kit-setup from the installed Core plugin against this project. If newly
installed skills are not available in this session yet, locate and read the
installed SKILL.md and follow it directly. Fill project commands and conventions
from real files; leave unknowns explicit instead of inventing them. Proceed with
these defaults without another planning confirmation. Ask only if a prerequisite,
permission, conflicting configuration or destructive change needs my decision.

Verify the selected plugins and versions through the native client, inspect the
project changes, and confirm the existing content was preserved. Report what was
installed, files created/updated, unresolved facts, and any restart needed to load
new tools. Do not commit, push or deploy.
```
<!-- agent-install-prompt:end -->

</details>

For all capabilities, append: **"Install all five kit packs."** For a smaller set,
name which optional packs to add, such as Research or Orchestration; the agent
should honor their Core prerequisites. No new configuration format is needed.

### New project

1. Create an empty project folder (and a Git repository if you want version control),
   then open an agent session in that folder.
2. Paste the prompt. Core can be installed before you choose a language or framework.
   If the stack is already decided, say so; otherwise unknown commands stay explicit.
3. Review the generated instructions and `.ai/` files, then start a fresh session
   when the client needs it to load the installed skills and MCP tools. The `.ai/`
   folder kit-setup creates is also what the kit's checks look for to find the
   project, so they work before the folder is a Git repository.

### Existing project

1. Open the existing repository in the agent. Its manifests, CI, commands and current
   instructions are the evidence for setup.
2. Paste the same prompt. Existing `AGENTS.md`, `CLAUDE.md`, client settings and `.ai/`
   history must be preserved; only missing files and marked additions are authorized.
3. Review the diff before committing. Installing plugins does not remove legacy skill
   copies automatically; resolve any migration separately instead of overwriting them.

The [setup file table](#set-up-a-project) explains ownership. The commands below are
the manual equivalent and are useful when diagnosing an agent installation.

**Measured trials:** agent-led installation has been timed; see
[how verified each of these is](docs/adoption-guide.md#how-verified-each-of-these-is).

### Claude Code

Add the public GitHub marketplace, then install the packs you want:

```sh
claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit
claude plugin install lemmi-ai-kit-core@lemmi
claude plugin install lemmi-ai-kit-research@lemmi
claude plugin install lemmi-ai-kit-orchestration@lemmi
claude plugin install lemmi-ai-kit-skill-authoring@lemmi
claude plugin install lemmi-ai-kit-python@lemmi
```

Each install line is optional according to the dependency rules above. For
example, you can install Research alone, or Core with Orchestration. Use your
host's native plugin controls to enable, disable, or update a pack.

Core skills are then invoked as `/lemmi-ai-kit-core:<name>` — for example
`/lemmi-ai-kit-core:commit-message`. Some never appear in your `/` menu, which is
correct: those are loaded automatically or called by another skill in a pipeline.

**Already on 0.1.x?** [Migrating to 0.2.0](docs/migrating-to-0.2.0.md)
explains how to retain skills that moved out of Core. If you still have the
original single `lemmi-ai-kit` plugin, first read
[Migrating from 0.1.0](docs/migrating-from-0.1.0.md).

### Codex

The same public marketplace contains the five Codex plugin manifests:

```sh
codex plugin marketplace add lemmi-ukraine/lemmi-ai-kit
codex plugin add lemmi-ai-kit-core@lemmi
codex plugin add lemmi-ai-kit-research@lemmi
codex plugin add lemmi-ai-kit-orchestration@lemmi
codex plugin add lemmi-ai-kit-skill-authoring@lemmi
codex plugin add lemmi-ai-kit-python@lemmi
```

Install only the packs you need. If you choose Orchestration or Skill Authoring,
add or refresh Core to 0.2.0 or newer first; Codex does not automatically
install that dependency. You can also select packs from the **Lemmi**
marketplace in Codex's plugin directory.

### How far these have been proven

[`lemmi-ukraine/lemmi-ai-kit`](https://github.com/lemmi-ukraine/lemmi-ai-kit)
is public, uses `main` as its default branch, and publishes its [releases](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases).
The exact public-repository marketplace commands above were verified from clean
temporary client configurations with Claude Code 2.1.278 and Codex 0.155.1 on
2026-09-21.
Earlier five-pack installation trials also matched installed payloads to source;
fresh Claude installs resolved dependent packs to Core. See the
[installation trial record](docs/research/2026-09-14-agent-installation.md).

## Set up a project

In the repository you want to configure:

```
/lemmi-ai-kit-core:kit-setup
```

It reads your project — CI workflows, manifests, lockfiles, whatever `AGENTS.md` you
already have — and writes the project-owned files, filling their placeholders from
what it found. Facts it cannot detect stay as honest `TODO(project)` stubs rather
than plausible guesses.

| File | Content | Who owns it |
|---|---|---|
| `AGENTS.md` | AI-workflow rules, with the commands / conventions / restart / project-rules sections detected from your project | you — edit freely |
| `CLAUDE.md` | `@AGENTS.md` plus the skill index, pre-rendered | you — edit freely |
| `.ai/learnings/README.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md` | the learnings store's README, beside which sessions write one lesson file per task, and the empty log files the workflow writes to | your project's state — never overwritten |
| `.ai/templates/` | spec templates (overview, requirements, design, tasks, test cases, test plan) and a hand-off template | kit-managed, except the hand-off template: once your copy differs from the kit's (edited, or an older kit version kept on purpose), a forced refresh keeps it and writes the kit's copy beside it as `handoff.md.kit-new` |
| `.ai/git-stacked-pr-workflow.md` | reference note for the stacked-PR workflow | kit-managed |
| `.ai/tmp/.gitignore`, `.ai/handoffs/.gitignore`, `.ai/retrospectives/.gitignore` | one self-ignoring file in each local-only folder, so git ignores the scratch files, hand-offs and retrospective reports kept there | kit-managed |

Your own rules go in the `### Project rules` section of `AGENTS.md`. It sits last in
the file, so where your rules and the kit's disagree, yours win. That seam is why
nobody needs to fork this — the [adoption guide](docs/adoption-guide.md#5-the-seam--where-your-conventions-attach)
walks through it, including what to do when you already have conventions written.

**Where the checks look.** Run by hand, the kit's checks find your project from the folder
they run in; pass `--project <path>` when you run them from anywhere else
([details](docs/adoption-guide.md#where-the-checks-look)).

### A team with several service repositories

When your services live in separate repositories under one parent folder, run this in that
folder instead:

```
/lemmi-ai-kit-core:kit-setup workspace
```

It reads what each service repository declares — its build file, its `AGENTS.md` or
`README.md`, OpenAPI, `.proto` and GraphQL files, route tables — and proposes one team map
with a row per service and a short workspace overview, written into a file, `.ai/team-map.md`,
beside the `AGENTS.md` that the parent folder's `CLAUDE.md` imports. That `AGENTS.md` holds the
kit's rules and a short pointer to the file, so of the team map only the pointer loads in every
session, and a session reads the table when it needs it. Whatever it cannot find stays empty and is listed for your team to fill, never
guessed. It asks before it writes, and nothing goes into a service repository unless you approve
setting that service up; for the others it prints the one-line `CLAUDE.md` that keeps a service's
own `AGENTS.md` loading, for you to add. A later `/lemmi-ai-kit-core:kit-setup refresh` leaves the
team map and the overview unchanged and prints the command that regenerates them. The
[adoption guide](docs/adoption-guide.md#several-service-repositories-workspace-mode) walks
through it.

```mermaid
flowchart LR
    subgraph parent["Parent folder"]
        claude["CLAUDE.md"]
        subgraph tracked["Tracked location · the parent folder or a specs repository in it"]
            agents["AGENTS.md · kit rules and the team-map pointer, loaded in every session"]
            map[".ai/team-map.md · a row per service and an overview"]
        end
        a["service repository"]
        b["service repository"]
    end
    claude -- "imports" --> agents
    agents -- "points to; read when a session needs it" --> map
    a -- "kit-setup workspace reads its build file, AGENTS.md or README.md and API files" --> map
    b --> map
```

## How this differs from a prompt library

| A folder of prompts | This kit |
|---|---|
| You copy the text into your repository, and copy it again every time it changes | The plugin owns the skills and updates them; installing copies nothing into your project |
| Each prompt starts from nothing and ends when it ends | Skills hand off: a spec gates the code, the post-task review feeds the learnings store, the consolidator promotes durable rules into `AGENTS.md` |
| Your conventions and the library's collide, so you fork and then maintain the fork | Yours attach at a documented seam and come last, so they win without editing anything of the kit's |
| The whole text is pasted into the context window | Each skill is a short `SKILL.md`; its `references/` are loaded only when that depth is actually needed |
| Every check costs the same, whatever the change | Review effort follows risk: a script decides whether a stop gets the full review or a light close, a large code patch gets two blind readers, and a research fan-out asks before it goes past its cap of owners and agents |
| Nobody knows which prompts get used | The kit counts its own use per task in a local ledger, kept out of git by your `.gitignore` and holding no message text, so which skills get used is read from evidence; low use alone is never a reason to retire one |
| The claims are prose | The claims are tests. Pack boundaries, the path and portability contract, and the skill counts on this page are checked in CI |

That last row is the one to check first, because it is the cheapest to verify and it
is what the rest rests on.

## The patterns it implements

<details>
<summary>Established practices and their primary sources</summary>

The kit is not novel and does not claim to be — it is a set of established practices
made executable by an agent. Each is named with its primary source so you can judge
the practice on its own merits rather than on ours.

| What the kit does | The pattern | Primary source |
|---|---|---|
| `spec-driven-dev` produces requirements → design → tasks before any code | spec-driven development | The term was popularized by [GitHub Spec Kit](https://github.com/github/spec-kit); this exact triad matches [Kiro's spec artifacts](https://kiro.dev/docs/specs/) |
| `kit-setup` seeds and maintains `AGENTS.md` | the `AGENTS.md` convention — stewarded by the Agentic AI Foundation under the Linux Foundation, used by 60k+ open-source projects and read by 20+ agents | [agents.md](https://agents.md/) |
| Your rules attach at the `### Project rules` seam; `kit-setup refresh` rewrites only its own marked blocks and never yours | the open/closed principle — open for extension, closed for modification, applied to config files rather than to classes | Coined by Bertrand Meyer in *Object-Oriented Software Construction* (1988); [Robert C. Martin's restatement](https://blog.cleancoder.com/uncle-bob/2014/05/12/TheOpenClosedPrinciple.html) |
| Technical charters are written as Context → Decision → Consequences under a status header | Architecture Decision Record | [Michael Nygard, *Documenting Architecture Decisions*, 2011](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions.html) |
| `initiative-planner` makes every charter name its falsifiers and the verdict each one forces, and the first deliverable is the one that could kill the initiative | falsifiability as a planning gate — the criterion is Popper's; applying it to project charters is not | [Karl Popper, *falsifiability* (Stanford Encyclopedia of Philosophy)](https://plato.stanford.edu/entries/popper/) |
| Charters and specs carry an explicit definition of done, and a delegated brief is invalid without a self-checkable one | Definition of Done | [The Scrum Guide](https://scrumguides.org/scrum-guide.html) |
| `orchestrate` and `agent-delegate` break a task down, delegate the pieces, and synthesize the results | orchestrator-workers | [Anthropic, *Building Effective AI Agents*](https://www.anthropic.com/engineering/building-effective-agents) |
| Every skill is a small `SKILL.md` with `references/` behind it | progressive disclosure applied to agent context — the term itself is far older, from information architecture | [Anthropic, *Agent Skills*](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills) |
| `vertical-slice` organizes features end to end rather than by layer | vertical slice architecture | [Jimmy Bogard](https://www.jimmybogard.com/vertical-slice-architecture/) |
| `python-conventions` and the design guide require one class per file, with the file named for the class | the single-responsibility principle, applied at file granularity rather than to class design | [Robert C. Martin, *The Single Responsibility Principle*](https://blog.cleancoder.com/uncle-bob/2014/05/08/SingleReponsibilityPrinciple.html) |
| `test-conventions` bans patching application code in tests, faking an external system only at a seam the application exposes — a provider-leaf factory, a configured base URL, an emulator endpoint | the seam: a place to alter behaviour without editing in that place | Michael Feathers, *Working Effectively with Legacy Code* (2004); [Martin Fowler, *Legacy Seam*](https://martinfowler.com/bliki/LegacySeam.html) |
| `test-conventions` runs every behaviour test against real dependencies started in throwaway containers | Testcontainers | [Testcontainers, *Getting Started*](https://testcontainers.com/getting-started/) |
| `test-conventions` requires a test to fail on its new assertion before the code that passes it is written | test-driven development — red, green, refactor | [Martin Fowler, *Test Driven Development*](https://martinfowler.com/bliki/TestDrivenDevelopment.html) |
| `test-conventions` makes integration tests the quality gate, and `test-planner` gives every case exactly one owning level | integration-first weighting — the testing trophy rather than the testing pyramid | [Kent C. Dodds, *The Testing Trophy*](https://kentcdodds.com/blog/the-testing-trophy-and-testing-classifications) |
| `plan-critic` challenges every abstraction and bundled "nice to have" before a plan ships, and the seeded `AGENTS.md` forbids building scope the task did not ask for | YAGNI | Coined by Ron Jeffries in Extreme Programming; canonical write-up [Martin Fowler, *Yagni*](https://martinfowler.com/bliki/Yagni.html) |
| `research-source-planner` challenges a source before it is used | the SIFT method | [Mike Caulfield, *SIFT (The Four Moves)*](https://hapgood.us/2019/06/19/sift-the-four-moves/) |
| `commit-message` writes `type(scope): description` with a `BREAKING CHANGE:` footer | Conventional Commits v1.0.0 | [conventionalcommits.org](https://www.conventionalcommits.org/en/v1.0.0/) |
| `stacked-pr-planner` sequences dependent branches so each pull request is reviewable alone | stacked pull requests | The lineage from Phabricator's Differential and Gerrit, described in [Graphite's guide](https://graphite.com/guides/stacked-diffs) |
| `session-retrospective` reads a session's history for friction, blaming the process rather than the author | the blameless stance, from incident review | [Google SRE, *Postmortem Culture*](https://sre.google/sre-book/postmortem-culture/) |

</details>

## Documentation

| If you want to | Read |
|---|---|
| Put this into a repository, especially one that already has conventions | [Adoption guide](docs/adoption-guide.md) — install, the seam, four worked situations, and an explicit list of what is not built yet |
| A short answer to one question | [FAQ](docs/faq.md) |
| Move an existing install off the older single `lemmi-ai-kit` plugin | [Migrating from 0.1.0](docs/migrating-from-0.1.0.md) — the renamed prefixes, and the files in your own repository that do not fix themselves |
| Upgrade 0.1.x packs to the optional families | [Migrating to 0.2.0](docs/migrating-to-0.2.0.md) — preserve moved skills and update their namespaces |
| Report a bug, propose a skill, or open a pull request | [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) |
| Work on the kit itself rather than use it | [Working on the kit](docs/working-on-the-kit.md) — the repository layout, the support CLI, and what a version bump has to touch |
| Report a vulnerability, or understand what a skill can do on your machine | [SECURITY.md](SECURITY.md) |
| See what changed in each release | [CHANGELOG.md](CHANGELOG.md) and the [releases page](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases) |

**Read the threat model before you install.** A skill is instructions an agent
follows, and some of them run shell commands in your repository with your agent's
permissions. There is no sandbox between a skill and your working tree. That is the
premise of the tool rather than a defect in it, but it should be a decision you made
on purpose.

Core also registers five command hooks, one of them in Claude Code only. One stops entries
being removed from the learnings store unless a consolidation plan was approved that day; the
other four do nothing until a project switches them on. Each starts through `uv`: a `uv` that
starts but cannot run blocks edits and shell calls through the hooks that run before them,
switched on or not, and never a prompt, since the Claude Code one's command exits 0 whatever `uv`
does. [What each hook does](plugins/core/README.md#hooks).

## License

MIT — see [LICENSE](LICENSE).
