# lemmi-ai-kit

**Plan before code. Review what came out. Keep the lessons.** A development process
your AI coding agent follows — agent skills for Claude Code and Codex, installed as a
plugin, not copied into your repository.

[![CI](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/ci.yaml/badge.svg)](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/ci.yaml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/lemmi-ukraine/lemmi-ai-kit)](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases/latest)

Coding agents are good at writing code and weak at the process around it: agreeing
what to build before building it, reviewing what came out, and remembering what went
wrong last time. This kit gives **Claude Code** and **Codex** that process: 50 skills in
six optional packs. A *skill* is a markdown document of instructions for your agent, not
code your project depends on. Claude Code loads it when it becomes relevant;
[in Codex you name it](#in-codex-name-the-skill-you-want).

**What it covers**

- Spec-driven development with approval gates
- AI code review of your own work, a branch or a pull request
- QA review of requirements and test cases written by others, and of release candidates
- Multi-agent orchestration and stacked pull requests
- Cited parallel research
- What to take from an outside repository, agent harness or article, with a plan and what not to copy
- A learning loop that turns session lessons into `AGENTS.md` rules
- A shared [team project](#a-team-with-several-repositories) and team map, for several service
  repositories or one monorepo
- Local counts of kit use and tokens, which a team can share
- Rules for a [company, a team and a service](#company-team-and-service), with no fork of the kit

**Who it is for:** developers and teams using Claude Code or Codex. The skills stay in the
plugin; your conventions stay in files you own, and a rule there can replace one of the kit's.
Not for hands-off generation: the planning workflows stop for your approval. Not a sandbox:
skills run with your agent's permissions.

[Quick start](#quick-start) · [See it work](#see-it-work) · [How it works](#how-it-works) · [Find a workflow](#choose-a-workflow) · [Choose packs](#what-you-get) · [Install details](#install) · [Project setup](#set-up-a-project) · [Documentation](#documentation)

## Quick start

### 1. Check what you need

| You need | For |
|---|---|
| Claude Code or Codex, signed in, with plugin support | everything |
| Git | everything |
| [uv](https://docs.astral.sh/uv/) 0.5.26 or newer | Core's hooks and scripts; it fetches Python 3.11 or newer when none is installed |
| GitHub CLI (`gh`), signed in | Orchestration's pull-request work (reviewing or resolving a pull request, planning a stack, checking pull requests at an initiative's cleanup, seeing whether `origin` is a fork when a branch is reviewed), publishing or sharing a team project on GitHub, unless the lead uses the web interface, and Core's two team skills: opening the pull request for a changed task or team doc, and comparing the tasks with their pull requests |
| Node.js with `npx` | only an API request collection kept with Bruno |
| Network on first use | flow-mapping's C#, Go and TypeScript parsers (about 9 MB, through uv) and Bruno's CLI (through npx), each fetched once |

If uv cannot find or fetch Python 3.11 or newer, Core's hooks block every edit and shell call
until it can, unless uv needs more than 10 seconds to give up: then the call goes through
unchecked (on Windows without Git Bash it is blocked). With an older uv the hooks fail at each
edit and shell call and guard nothing; on Windows without Git Bash, where only exit code 0 or 2
counts as a hook's verdict, they block every edit and shell call instead
([what that looks like](docs/faq.md#every-edit-and-shell-call-shows-a-hook-error-python-was-not-found-in-the-package-registry)).
Core's hooks and its bundled file-search binary run on your machine too;
[what to check before you install](SECURITY.md#if-you-install-this-kit) lists them.

### 2. Install and set up

Open the folder in Claude Code or Codex and paste the prompt for your case. The agent installs
the plugin and runs `kit-setup`, which writes your project's `AGENTS.md`, `CLAUDE.md` and `.ai/`
files from what it finds. Start a new session afterwards, so the client loads the skills.

#### A new project

Open an empty folder (run `git init` first if you want version control) and paste the
**project prompt** below. Core needs no language chosen yet: say which stack you plan, or setup
leaves the unknown commands marked for later.

#### An existing project

Open the repository and paste the **project prompt** below. Setup reads its manifests, CI and
instructions. It keeps your `AGENTS.md`, `CLAUDE.md`, client settings and `.ai/` history, and adds
only missing files and clearly marked sections. Review `git diff` before you commit.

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

#### A team with several repositories

Open the parent folder that holds the service repositories and paste the **team prompt**. Setup
first asks where the team map and specs live (the parent folder made a git repository, or a specs
repository inside it), then proposes one [team map](#a-team-with-several-service-repositories) of
the services. For one monorepo, open its root folder instead: each service folder becomes a row. It
writes nothing into a service unless you approve setting that service up.

```text
Install and set up Lemmi AI Kit for the team whose services sit in the folder
open in this session, as repositories or as the folders of one monorepo.
Source: the public repository at
https://github.com/lemmi-ukraine/lemmi-ai-kit. Use its default branch unless I
provide a ref. Read its README and the installed kit-setup instructions,
including its workspace mode, before changing any files.

Use this client's native plugin manager. Install and enable Core, plus the
Python pack only if one of the services actually uses Python. Install other
optional packs only if I request them. Reuse an existing matching marketplace;
do not replace a different source or remove other plugins. Keep the kit source
outside these folders and do not copy its skills into any repository.

Run kit-setup in workspace mode from the installed Core plugin, in this
folder. Propose the team map from what each service declares; leave
unknowns empty and list them instead of guessing. Ask before you write, and
write nothing into a service unless I approve setting that service
up. Preserve all existing rules, settings, source files and .ai history. Never
use --reseed or copy kit skills into .claude/skills or .agents/skills. Use uv
for Python. If newly installed skills are not available in this session yet,
locate and read the installed SKILL.md and follow it directly.

Verify the selected plugins and versions through the native client. Report
what was installed, the files created or updated in each folder, the services
left unset, unresolved facts, and any restart needed to load new tools. Do not
commit, push or deploy.
```

Once setup is done, the lead publishes the team project as a private repository and shares it. The
1.4.0 tag has none of these steps, so every machine of the team needs a kit release later than 1.4.0.
Creating the repository, pushing to it and joining from it were run on GitHub; sharing it, other git
hosts and every Codex step were not run (unverified). Start a new session in the same folder and
paste:

```text
Publish the team project as a private repository, then share it with the
team. Follow the installed kit-setup instructions for the team project. Show
me each command and its target in a table before you run it, and run it only
after my yes. Never ask for, print or store a token. Then tell me which
service repositories each member also needs, and the one sentence a member
gives their agent to join.
```

Each member installs the same packs as the lead ([Install details](#install)) and starts a new
session. Then they give their agent the sentence the lead sends, with their own folder in it:
**"Use lemmi-ai-kit's kit-setup to join the team project at `<address>`, in the folder `<folder>`."**
For a specs repository the sentence also names that repository's folder. The
[Working as a team](docs/working-as-a-team.md) guide covers the three layouts (a parent folder, a
specs repository, one monorepo) from set-up to everyday work.

To install every pack, add **"Install all six kit packs."** to either prompt, or name the packs
you want, for example **"Also install Orchestration."** To install by hand instead, see
[Install details](#install).

#### A company with several teams

One project, or one team, needs nothing from this part. When several teams need the same rules and
skills, the company keeps them in a plugin repository of its own. Its **base plugin** is installed
beside this kit's packs; nobody forks the kit. Set it up from the top down:

1. **The company, once:** create the plugin repository, add the base plugin and publish it
   privately ([the steps](docs/adoption-guide.md#a-plugin-for-the-whole-company)). A private git host
   was not run here (unverified), and neither was any Codex step.
2. **Each team's lead:** install the kit's packs and the base plugin, then paste the team prompt
   above in the team folder or the monorepo. Publish and share the team project, and send each
   member the sentence that joins it, with the team's kit release, its pack names and the install
   command of each plugin of yours
   ([all the steps](docs/working-as-a-team.md#set-up-publish-share-and-join)).
3. **Each member:** install the same plugins, then join the team project with that sentence.

[Company, team and service](#company-team-and-service) says what belongs on each level.

### 3. Start your first task

| To | In Claude Code, type |
|---|---|
| Plan a change before coding | `/lemmi-ai-kit-core:spec-driven-dev <what you want built>` |
| Review work you just finished | `/lemmi-ai-kit-core:post-task-review` |
| Check requirements someone else wrote | `/lemmi-ai-kit-core:requirements-review <ticket, epic or spec>` |

In Codex, ask for the skill by its full name, for example *"Use lemmi-ai-kit-core:spec-driven-dev
to plan account deletion."* Every other workflow is [below](#choose-a-workflow).

## See it work

Ask for a change of medium size:

```text
/lemmi-ai-kit-core:spec-driven-dev add a CSV export of invoices
```

1. The agent sizes the change and writes its plan to `.specs/<task>/`: an overview, the
   spec, the tasks and a test plan. Then it stops until you approve.
2. It builds the tasks with the convention skills of your packs. Claude Code loads them by itself;
   [in Codex, name them](#in-codex-name-the-skill-you-want).
3. [`post-task-review`](#review-your-own-finished-work) checks the result, updates the docs
   it affects, saves what it learned to the task's own file in `.ai/learnings/`, and works out
   from git whether the work is safe to close.
4. Later, [`learning-consolidator`](#turn-accumulated-lessons-into-durable-rules) turns those
   lessons into project rules, with your approval, so the next task starts with them.

## How it works

The work moves through phases. You start a phase's skill, or the agent loads it when
the phase comes up ([in Codex, name it yourself](#in-codex-name-the-skill-you-want)); a small change
skips the spec and is built when you ask for the change.

```mermaid
flowchart LR
    shape["Shape<br/>the idea"] --> plan["Plan<br/>spec and test plan"]
    plan -- "you approve" --> build["Build<br/>code and tests"]
    build --> review["Review<br/>a branch or pull request"]
    review --> close["Close<br/>check it, save its lessons"]
    close --> learn["Learn<br/>lessons become rules"]
    learn -. "the next task starts with them" .-> plan
```

| Phase | What happens | Skills |
|---|---|---|
| Shape | Turn an idea into a team task, or check requirements someone else wrote | `product-brief`, `requirements-review` |
| Plan | Size the change, write the spec, tasks and test plan, have them challenged, and stop for your approval; or check test cases someone else wrote | `spec-driven-dev`, `test-planner`, `plan-critic`, `test-case-review` |
| Build | Code with your packs' conventions, which load by themselves in Claude Code | the coding-convention skills of Core and Python |
| Review | Check a branch or a pull request | `branch-diff-review` and `pr-review-concise` with Orchestration |
| Close | Check your own finished work, update the docs it affects and save its lessons | `post-task-review`, `task-learnings` |
| Learn | Turn saved lessons into project rules, with your approval | `learning-consolidator` |
| Release | Decide whether a release candidate may go out | `release-readiness` |

Release sits outside the loop: when a candidate is ready, `release-readiness` decides whether it
may go out. The [process map](docs/process-map.md) shows every phase and every skill, and what the kit
does not have. The [workflow cards below](#choose-a-workflow) cover every workflow, including the
ones this table leaves out.

The skills stay in the plugin, and what they write stays in your repository:

```mermaid
flowchart RL
    subgraph plugin["The plugin · updated by your plugin manager"]
        skills[Skills]
        cli[Checks and the support CLI]
        hooks[Hooks]
    end
    subgraph repo["Your repository"]
        agents["AGENTS.md and CLAUDE.md · yours, with your own rules"]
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
skill by its full name, also where a workflow below says to use your own words
([why](#in-codex-name-the-skill-you-want)). For example:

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
| [Keep the status of a team's tasks](#keep-the-status-of-a-teams-tasks) | `team-progress` | Core |
| [Write a doc the whole team shares](#write-a-doc-the-whole-team-shares) | `team-docs` | Core |
| [Plan an initiative of several slices](#plan-an-initiative-of-several-slices) | `initiative-planner` | Orchestration |
| [Split one session's work among agents](#split-one-sessions-work-among-agents) | `orchestrate` | Orchestration |
| [Decide how to divide dependent PRs](#decide-how-to-divide-dependent-prs) | `stacked-pr-planner` | Orchestration |
| [Finish an initiative](#finish-an-initiative) | `initiative-cleanup` | Orchestration |
| [Review your own finished work](#review-your-own-finished-work) | `post-task-review` | Core |
| [Review a branch before its pull request](#review-a-branch-before-its-pull-request) | `branch-diff-review` | Orchestration |
| [Review a pull request](#review-a-pull-request) | `pr-review-concise` | Orchestration |
| [Investigate a change in depth](#investigate-a-change-in-depth) | `scout-review` | Orchestration |
| [Fix what reviewers asked for](#fix-what-reviewers-asked-for) | `pr-comment-resolver` | Orchestration |
| [Research a question across sources](#research-a-question-across-sources) | `parallel-deep-research` | Research |
| [Learn from an outside repository, harness or article](#learn-from-an-outside-repository-harness-or-article) | `prior-art-review` | Prior Art |
| [Rescan a source analysed before](#rescan-a-source-analysed-before) | `rescan-compare` | Prior Art |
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
    e -- "several slices, needs Orchestration pack" --> g["initiative-planner"]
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
    a["sizing, which you can override"] -- "small: you asked for the change, or say yes to a short plan" --> f["build"]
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

- **When:** Your product is split across several service repositories under one parent folder, or across the service folders of one monorepo
- **Skill:** Core · [kit-setup](plugins/core/skills/kit-setup/SKILL.md), workspace mode
- **You type:** `/lemmi-ai-kit-core:kit-setup workspace`, in the parent folder (a monorepo: its root)
- **You get:** A team map with a row per service in `.ai/team-map.md`, which a session reads when it needs it; [how it is laid out](#a-team-with-several-service-repositories), and [how a team publishes, shares and joins it](docs/working-as-a-team.md)

#### Keep the status of a team's tasks

- **When:** A team project holds the team's tasks, and you want to change where one stands or see where all of them stand
- **Skill:** Core · [team-progress](plugins/core/skills/team-progress/SKILL.md)
- **You type:** Ask in your own words, such as *"start the refund task"* or *"which merged tasks are not marked done"*
- **You get:** One small pull request for each change, opened after your yes; a progress page, `PROGRESS.md`, built from the tasks; and a list of tasks that disagree with their pull requests on `github.com`

#### Write a doc the whole team shares

- **When:** Something concerns several services: how a payment runs, a user journey, a table of statuses, a decision
- **Skill:** Core · [team-docs](plugins/core/skills/team-docs/SKILL.md)
- **You type:** *"Document how a refund runs"*, or *"which docs may be out of date"*
- **You get:** The doc that exists already, or a new one in its place, with the commit of each service it was compared with and a word on what could not be checked; one pull request after your yes

#### Plan an initiative of several slices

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

#### Learn from an outside repository, harness or article

- **Your question:** “What can we take from this source, and what not?”
- **Skill:** Prior Art · [prior-art-review](plugins/prior-art/skills/prior-art-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-prior-art:prior-art-review <repository URL, harness folder or article URL>` for a whole source, from scratch
- **Only the latest releases:** `/lemmi-ai-kit-prior-art:prior-art-review <repository URL> --releases <N>` reads only what the repository's N newest releases added or changed
- **A team starting with the kit:** `/lemmi-ai-kit-prior-art:prior-art-review --onboard [user|project|both]`, in a session started at the repository's root, compares your own skills, rules and hooks with the installed kit (project scope when none is named) and says which to replace, keep or merge, which conflict with a kit rule, and which kit skills you lack. This use has run end to end once, at the project scope, on a snapshot of one consumer project's own skills and instruction files with no settings file in it, so no team's hooks or settings have been read yet. That run named the kit with `--target` (an export of it) and loaded the packs with `--plugin-dir`, so the default target, the kit as installed, has not been read in a real run
- **A stopped run:** `/lemmi-ai-kit-prior-art:prior-art-review --resume <run folder>` continues it from its checkpoint and relaunches only the agents that had not finished
- **You get:** A catalogue with one cited row per practice of the source, each judged against your kit or project, and a plan that covers every row worth taking, with what not to copy and why
- **Before you run:** In three measured runs, each on a repository, a standard analysis took 43 to 62 minutes of agent time and about 31 to 41 dollars at API list prices, and one onboarding run at quick depth took about 66 minutes and about 29 dollars. Start one analysis per usage window, and run a headless session with `--permission-mode auto`
- **Read next:** the [Prior Art README](plugins/prior-art/README.md), for the three uses, what a run writes and where, its safety rules, measured results and known limits

<details><summary>See the flow</summary>

```mermaid
flowchart TB
    a["scope, pins and work in flight"] --> b["the source fetched, never run; hidden-text scan"]
    b --> c["pilot: census and map of areas"]
    c --> d["area readers: cited rows and verdicts"]
    d --> e["claim check with a planted false claim"]
    e --> f["catalogue and plan"]
    f --> g["plan-critic, twice"]
    g -- "you decide the build list and the questions" --> h["the prompt for the next session"]
```

The source is read from a folder outside your working directory and is never run, built or installed; a team's own
configuration is copied by allowlist, its settings, hook and MCP files read by name only. A run writes to a dated
folder under `.prior-art/` in your project, or under `.specs/` where git ignores that folder. It sizes its sub-agents
by depth and asks before a deep one, and it ends by running `post-task-review`, then `task-learnings`.
Each step also runs alone, as `practice-inventory`, `practice-fit` or `extension-plan`. Building the suggestions is a
step of its own, through Orchestration's `initiative-planner`.

</details>

#### Rescan a source analysed before

- **Your question:** “What changed since we analysed it, and how does a new run compare with the old findings?”
- **Skill:** Prior Art · [rescan-compare](plugins/prior-art/skills/rescan-compare/SKILL.md)
- **You type:** `/lemmi-ai-kit-prior-art:prior-art-review <source> --rescan <earlier run folder or report>` for what changed; a score against the earlier findings starts in two steps: a session given `/lemmi-ai-kit-prior-art:prior-art-review <source> --score <reference list>` is the scoring coordinator, which prepares the blind start and stops; the blind run is started separately with `/lemmi-ai-kit-prior-art:prior-art-review --score` alone, never learns the reference list's path, and runs at the old pins, in a new session opened in a folder that holds nothing of the old analysis; or the skill on its own, `/lemmi-ai-kit-prior-art:rescan-compare delta <old run folder or report> | releases <N> <repository URL> | score <reference list> <new run folder>`
- **You get:** What changed in the source and in your project since the old pins, or a blind new run scored against the earlier findings for recall and precision, with a planted control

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
- **You type:** In Claude Code your question, as usual: the skill loads by itself. In Codex,
  *"Use lemmi-ai-kit-core:ai-docs-lookup"* and your question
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
nothing until git ignores `.ai/usage/`. The scaffold places a self-ignoring `.ai/usage/.gitignore`
that does so; a scaffold from an earlier kit release did not place it, so in a project set up by
one, run the scaffold again or add the line `.ai/usage/` to your `.gitignore`. A day with no data reads "not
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
| [Core](plugins/core/README.md) | Project and team setup, product briefs, specs, verification, diagnosis and learnings | — |
| [Orchestration](plugins/orchestration/README.md) | Delegation, initiatives, stacked PRs and deeper code reviews | Core ≥ 1.4.0 |
| [Research](plugins/research/README.md) | Parallel research with explicit source ownership | — |
| [Skill Authoring](plugins/skill-authoring/README.md) | Creating, researching and auditing reusable skills | Core ≥ 0.2.0 |
| [Python](plugins/python/README.md) | Coding and testing conventions | — |
| [Prior Art](plugins/prior-art/README.md) | Analysing an outside repository, agent harness or article against your kit or project, and planning what to take | Core ≥ 1.4.0 |

Install one pack, several, or all six. Fresh Claude installs of Orchestration or
Skill Authoring installed Core automatically in the 2026-09-14 check; Prior Art
declares the same dependency and has not been through that check. Upgrade an
existing Core first. On Codex, add or
refresh Core before Orchestration, Skill Authoring or Prior Art. Core also bundles the
[FFF file-search MCP](plugins/core/README.md#fff-file-search) for Claude Code
(Codex: unverified), using uv with no separate FFF installation.

## Install

Installation is an agent task: open the folder in Claude Code or Codex and paste the
[prompt for your case](#2-install-and-set-up). The agent may need the client's usual permission
approval to install plugins or edit project settings. An earlier version of the project prompt was
timed in installation trials ([how verified each of these is](docs/adoption-guide.md#how-verified-each-of-these-is));
the team prompt has not been tried yet. The commands
below install by hand, which also helps when you diagnose an agent installation.

**Updating, or a skill missing?** Start a new session after an install or update, so the
client loads the skills; in Claude Code, `claude plugin details lemmi-ai-kit-core` shows
Core's installed version and lists its skills (name another pack to check that one). The FAQ
covers [updating each pack](docs/faq.md#how-do-skills-get-updated) and
[commands that stopped working after an upgrade from 0.1.x](docs/faq.md#my-lemmi-ai-kit-commands-stopped-working-what-happened).

**Updating to 1.4.0.** Releases up to 1.3.0 let a project choose the Python that runs Core's
hooks, its file-search server and the skills' scripts. Item 5 of
[what to check before you install](SECURITY.md#if-you-install-this-kit) says what changed and what can
still run a project's program. When you update:

- check that `uv --version` prints 0.5.26 or newer;
- if you approved `Bash(uv run *)`, add the block from the FAQ's
  [Can a skill run commands on my machine?](docs/faq.md#can-a-skill-run-commands-on-my-machine), because the
  skills now print their scripts in a form that rule does not cover;
- on Codex, review Core's hooks again;
- on a pinned install, change the pin as [Stay on a numbered release](docs/adoption-guide.md#stay-on-a-numbered-release) says;
- read the changelog's [RELEASE 1.4.0 entry](CHANGELOG.md#release-140).

Claude Code updates the kit by itself only once you turn auto-update on for the `lemmi` marketplace
([how](docs/faq.md#how-do-skills-get-updated)). From this release each pack's version reads
`1.4.0+codex.<stamp>`, so every pack shows an update, also one whose content did not change. With
the drain nudge switched on, a session start can print `kit update waiting` and the commands that
update Core.

### Claude Code

Add the public GitHub marketplace, then install the packs you want:

```sh
claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit
claude plugin install lemmi-ai-kit-core@lemmi
claude plugin install lemmi-ai-kit-research@lemmi
claude plugin install lemmi-ai-kit-orchestration@lemmi
claude plugin install lemmi-ai-kit-skill-authoring@lemmi
claude plugin install lemmi-ai-kit-python@lemmi
claude plugin install lemmi-ai-kit-prior-art@lemmi
```

These commands follow `main`. To install one numbered release instead, see
[Stay on a numbered release](docs/adoption-guide.md#stay-on-a-numbered-release).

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

The same public marketplace contains the six Codex plugin manifests:

```sh
codex plugin marketplace add lemmi-ukraine/lemmi-ai-kit
codex plugin add lemmi-ai-kit-core@lemmi
codex plugin add lemmi-ai-kit-research@lemmi
codex plugin add lemmi-ai-kit-orchestration@lemmi
codex plugin add lemmi-ai-kit-skill-authoring@lemmi
codex plugin add lemmi-ai-kit-python@lemmi
codex plugin add lemmi-ai-kit-prior-art@lemmi
```

Install only the packs you need. If you choose Skill Authoring, add or refresh
Core to 0.2.0 or newer first, and to 1.4.0 or newer for Orchestration or Prior Art;
Codex does not automatically install that dependency. You can also select packs from the **Lemmi**
marketplace in Codex's plugin directory.

#### In Codex, name the skill you want

By default, since Codex CLI 0.176.0 (10 December 2026), the list of skills that Codex gives its model
holds only each skill's name and location, not its description. Codex can still pick a skill whose
name matches your task, but nothing in that list says when a skill applies. So:

- **Ask for a skill by its full name,** also for one that loads by itself in Claude Code. Or type `$`
  or `/skills` and pick it.
- **For the Python pack, write it down once,** under `### Project rules` in your `AGENTS.md`, which
  Codex reads before it starts work: *"Before Python work, use the skills
  lemmi-ai-kit-python:python-conventions and lemmi-ai-kit-python:test-conventions."* Codex reads only
  the first 32 KiB of a project's `AGENTS.md` files by default, and that section stands last;
  `kit-setup refresh` measures yours.
- **Or bring the descriptions back** with the setting that
  [Codex's page on skills](https://learn.chatgpt.com/docs/build-skills#skill-descriptions-in-codex-cli)
  names. It covers all your skills, not only the kit's, and makes the prompt of every session longer.
  With many skills Codex then shortens the descriptions to fit a limit; the same page says how to
  raise it.

This comes from Codex's documentation and source, read on 2026-12-26 at release 0.180.0. None of it
was run here (unverified).

### How far these have been proven

[`lemmi-ukraine/lemmi-ai-kit`](https://github.com/lemmi-ukraine/lemmi-ai-kit)
is public, uses `main` as its default branch, and publishes its [releases](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases).
The exact public-repository marketplace commands above were verified from clean
temporary client configurations with Claude Code 2.1.278 and Codex 0.155.1 on
2026-09-21, before the Prior Art pack existed: its two install lines have not been
through such a trial yet.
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
| `.ai/templates/` | spec templates (overview, requirements, design, tasks, test cases, test plan, and the checklist for a single ticket) and a hand-off template | kit-managed, except the hand-off template: once your copy differs from the kit's (edited, or an older kit version kept on purpose), a forced refresh keeps it and writes the kit's copy beside it as `handoff.md.kit-new` |
| `.ai/git-stacked-pr-workflow.md` | reference note for the stacked-PR workflow | kit-managed |
| `.ai/critical-journeys.md`, `.ai/review-rules.md` | two registers whose structure the kit ships and whose rows your project fills: its critical journeys, which `test-planner` reads, and the team's own review rules | yours — seeded once, never overwritten |
| `.ai/tmp/.gitignore`, `.ai/handoffs/.gitignore`, `.ai/retrospectives/.gitignore`, `.ai/usage/.gitignore`, `.ai/consolidation-gates/.gitignore` | one self-ignoring file in each local-only folder, so git ignores the scratch files, hand-offs, retrospective reports, usage ledger and records of approved lesson clean-ups kept there | kit-managed |

Your own rules go in the `### Project rules` section of `AGENTS.md`, last in the file.
Where one of yours disagrees with the kit's, say in it which kit rule it replaces: its place
in the file does not settle that. That seam is why nobody needs to fork this — the
[adoption guide](docs/adoption-guide.md#5-the-seam--where-your-conventions-attach)
walks through it, including what to do when you already have conventions written.

**Where the checks look.** Run by hand, the kit's checks find your project from the folder
they run in; pass `--project <path>` when you run them from anywhere else
([details](docs/adoption-guide.md#where-the-checks-look)).

### A team with several service repositories

When a team shares several services, run this in the team folder instead (in a monorepo, at the
repository's root):

```
/lemmi-ai-kit-core:kit-setup workspace
```

It sets up one **team project**, the repository that holds the team's kit files, team map, specs and
lessons, in one of three layouts:

| Layout | The team project is | A team-map row is |
|---|---|---|
| A parent folder of service repositories (recommended) | the parent folder, made a git repository that ignores the service folders | each service repository |
| A specs repository beside the service repositories | the specs repository; the parent folder is no repository | each service repository |
| One monorepo | the repository itself | each service folder its workspace declaration or your list names, such as `apps/web` |

- **It reads** what each service declares: its build file, its `AGENTS.md` or `README.md`,
  OpenAPI, `.proto` and GraphQL files, route tables, and the clone URL from its git configuration,
  with any credential removed.
- **It proposes one team map**, a row per service plus a short workspace overview, in
  `.ai/team-map.md`, and records the team's kit release in `.ai/team-kit.toml`.
- **A short team block loads in every Claude Code session in the team folder or below it.** The
  team project's `CLAUDE.md` (in the specs layout, the parent folder's) holds, as text, a pointer to
  the map, the `Team kit:` line and the rules you put in `.ai/team-rules.md`. A session started in any
  service gets it with no approval, and reads the table when it needs it.
- **Nothing is guessed.** What it cannot find stays empty and is listed. When your own `AGENTS.md` or
  `CLAUDE.md` already describes the services, the agent proposes those values from it, with the file
  and line, and asks you only for the rest.
- **It asks before it writes**, and writes into a service repository only if you approve setting
  that service up; for the others it prints the one-line `CLAUDE.md` that keeps a service's own
  `AGENTS.md` loading.
- **A later refresh keeps the map.** `/lemmi-ai-kit-core:kit-setup refresh` leaves the team map and
  the overview unchanged and prints the command that shows what a new write would change.

The [adoption guide](docs/adoption-guide.md#several-service-repositories-workspace-mode) walks
through it. [Working as a team](docs/working-as-a-team.md) takes it further: publishing the team
project as a private repository, sharing it, each member joining with one request to their agent,
and the commit, close and push of a task that spans several repositories.

```mermaid
flowchart LR
    subgraph parent["Parent folder"]
        claude["CLAUDE.md · the import and the team block, which loads in a service too"]
        subgraph tracked["Tracked location · the parent folder or a specs repository in it"]
            agents["AGENTS.md · kit rules and the team-map pointer, loaded in the parent folder"]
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

### Company, team and service

When a company has several teams, its rules and skills sit on three levels. Put each one on the
lowest level that covers everybody who needs it:

| Level | Where it lives | What belongs there | Who changes it | How a change reaches people |
|---|---|---|---|---|
| **Company** | a plugin repository of the company's own (a *marketplace*), with a base plugin everybody installs and optional ones | rules and skills every team needs, such as one format for API errors; a skill only some teams need, as an optional plugin | the people who maintain that repository | each person updates the plugin, or has turned auto-update on |
| **Team** | the [team project](#a-team-with-several-service-repositories): the team folder, a specs repository or the monorepo | the team map, `.ai/team-rules.md`, specs, lessons and the team's kit release; a shared skill only in a monorepo (see below) | anyone who can push to the team project, by a pull request once it is on its host: the team lead approves a change to the rules, the map or the kit's release, a doc's owner or another member the rest | the lead runs workspace mode again when the team rules change, and pushes, by a pull request once the team project is on its host; each member pulls, and in the specs layout their agent also rewrites the team folder's `CLAUDE.md` |
| **Service** | the service's own `AGENTS.md`, under `### Project rules`, with the one-line `CLAUDE.md` that imports it; [skills of its own](docs/adoption-guide.md#8-your-projects-own-skills-on-both-hosts) in the same repository | what is true for one service only | the people who work on that service | with the service's code, on the next pull |

```mermaid
flowchart LR
    kit["This kit's packs"] -- "each person installs them" --> session["A session in one service"]
    base["Company · the base plugin"] -- "each person installs it" --> session
    team["Team · the team block in the team folder's CLAUDE.md"] -- "loads in the team folder and below it" --> session
    service["Service · its own AGENTS.md"] -- "loads in that service" --> session
```

- **When two levels disagree, do not count on either one winning.** Claude Code joins the
  instruction files it finds, from the highest folder down to yours, and
  [its documentation](https://code.claude.com/docs/en/memory) says that if two instructions
  contradict each other it may pick one arbitrarily. Codex differs, and in a service with a
  repository of its own it does not read the team's files by default; that is from its
  documentation, not from a run. The adoption guide has
  [both hosts in detail](docs/adoption-guide.md#which-rule-wins-when-two-levels-disagree).
- **Outside a monorepo, a skill that one team shares goes in a plugin** that each person installs at
  the default scope, `user`, such as an optional plugin in the company's repository. A team with no
  such repository can
  [make one the same way](docs/adoption-guide.md#a-plugin-for-the-whole-company). A skill in the team
  folder's `.claude/skills` does not load in a service that is a repository of its own:
  [Claude Code's documentation](https://code.claude.com/docs/en/skills) says it looks in parent
  folders only up to the repository root. In a monorepo the root's `.claude/skills` serves every
  folder in Claude Code; Codex reads `.agents/skills/<name>/`
  ([both hosts](docs/adoption-guide.md#8-your-projects-own-skills-on-both-hosts)).
- **So keep each rule on one level.** When a service needs an exception, say in its
  `### Project rules` which rule it replaces. That section comes last in its own `AGENTS.md`, which
  does not rank it above another level's files.

## How this differs from a prompt library

| A folder of prompts | This kit |
|---|---|
| You copy the text into your repository, and copy it again every time it changes | The plugin owns the skills and updates them; installing copies nothing into your project |
| Each prompt starts from nothing and ends when it ends | Skills hand off: a spec gates the code, the post-task review feeds the learnings store, the consolidator promotes durable rules into `AGENTS.md` |
| Your conventions and the library's collide, so you fork and then maintain the fork | Yours attach at a documented seam, and a rule there names the kit rule it replaces, so you edit nothing of the kit's |
| The whole text is pasted into the context window | Each skill is a short `SKILL.md`; its `references/` are loaded only when that depth is actually needed |
| Every check costs the same, whatever the change | Review effort follows risk: a script decides whether a stop gets the full review or a light close, a large code patch gets two blind readers, and a research fan-out asks before it goes past its cap of owners and agents |
| Nobody knows which prompts get used | The kit counts its own use per task in a local ledger, kept out of git by its folder's own `.gitignore` and holding no message text, so which skills get used is read from evidence; low use alone is never a reason to retire one |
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
| See all phases, workflows and skills on one page, and what the kit does not have | [Process map](docs/process-map.md) |
| Switch a pack or a skill off, add a step of your own, or change one | [Switch off, add or change a step](docs/changing-steps.md) — for you or for the team, on both hosts, and what does not work yet |
| Set up, publish, share and join a team project, and work in it day to day | [Working as a team](docs/working-as-a-team.md) — the three layouts, what to protect before a second person can push, tasks, the progress page and shared docs, the commit, close and push per repository, moving the team release, and what the kit never does |
| Share rules and skills among several teams of one company | [A plugin for the whole company](docs/adoption-guide.md#a-plugin-for-the-whole-company) — the company's own plugin repository, its base plugin, updates, and what was not run here |
| Move an existing install off the older single `lemmi-ai-kit` plugin | [Migrating from 0.1.0](docs/migrating-from-0.1.0.md) — the renamed prefixes, and the files in your own repository that do not fix themselves |
| Upgrade 0.1.x packs to the optional families | [Migrating to 0.2.0](docs/migrating-to-0.2.0.md) — preserve moved skills and update their namespaces |
| Report a bug, propose a skill, or open a pull request | [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) |
| Work on the kit itself rather than use it | [Working on the kit](docs/working-on-the-kit.md) — the repository layout, the support CLI, habits for code, tests, printed commands and scans, and what a version bump has to touch |
| Report a vulnerability, or understand what a skill can do on your machine | [SECURITY.md](SECURITY.md) |
| See what changed in each release | [CHANGELOG.md](CHANGELOG.md) and the [releases page](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases) |

**Read the threat model before you install.** A skill is instructions an agent
follows, and some of them run shell commands in your repository with your agent's
permissions. There is no sandbox between a skill and your working tree. That is the
premise of the tool rather than a defect in it, but it should be a decision you made
on purpose.

Core also registers six command hooks, two of them in Claude Code only. One stops entries
being removed from the learnings store unless a consolidation plan was approved that day; the
other five do nothing until a project switches them on, except that a hook whose script is
missing says so once per session, on or off. Each starts through `uv`: a `uv` that
starts but cannot run blocks edits and shell calls through the hooks that run before them,
switched on or not, but never a prompt, and costs a compaction only its card, since the commands
of the two Claude Code ones exit 0 whatever `uv` does.
[What each hook does](plugins/core/README.md#hooks).

## License

MIT — see [LICENSE](LICENSE).
