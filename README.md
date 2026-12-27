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
3. [`post-task-review`](docs/workflows.md#review-your-own-finished-work) checks the result, updates the docs
   it affects, saves what it learned to the task's own file in `.ai/learnings/`, and works out
   from git whether the work is safe to close.
4. Later, [`learning-consolidator`](docs/workflows.md#turn-accumulated-lessons-into-durable-rules) turns those
   lessons into project rules, with your approval, so the next task starts with them.

## How it works

The work moves through five stages. You start a stage's skill, or the agent loads it when
the stage comes up ([in Codex, name it yourself](#in-codex-name-the-skill-you-want)); a small change
skips the spec and is built when you ask for the change.

```mermaid
flowchart LR
    shape["1 · Shape<br/>the idea"] --> plan["2 · Plan<br/>spec and test plan"]
    plan -- "you approve" --> build["3 · Build"]
    build --> review["4 · Review<br/>the result"]
    review --> learn["5 · Learn<br/>lessons become rules"]
    learn -. "the next task starts with them" .-> plan
```

| Stage | What happens | Skills |
|---|---|---|
| 1 · Shape | Turn an idea into a team task, or check requirements someone else wrote | `product-brief`, `requirements-review` |
| 2 · Plan | Size the change, write the spec, tasks and test plan, have them challenged, and stop for your approval; or check test cases someone else wrote | `spec-driven-dev`, `test-planner`, `plan-critic`, `test-case-review` |
| 3 · Build | Code with your packs' conventions, which load by themselves in Claude Code | the coding-convention skills of Core and Python |
| 4 · Review | Check your own finished work, a branch, or a pull request | `post-task-review`; `branch-diff-review` and `pr-review-concise` with Orchestration |
| 5 · Learn | Save each task's lessons, then promote them into project rules with your approval | `task-learnings`, `learning-consolidator` |
| Release | Decide whether a release candidate may go out | `release-readiness` |

Release sits outside the loop: when a candidate is ready, `release-readiness` decides whether it
may go out. The [workflow cards](docs/workflows.md) cover every workflow, including the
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

Pick the outcome you need below; each row opens its card on the [workflows page](docs/workflows.md).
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
| <a id="turn-an-idea-into-a-team-task"></a>[Turn an idea into a team task](docs/workflows.md#turn-an-idea-into-a-team-task) | `product-brief` | Core |
| <a id="check-requirements-others-wrote-before-building-on-them"></a>[Check requirements others wrote before building on them](docs/workflows.md#check-requirements-others-wrote-before-building-on-them) | `requirements-review` | Core |
| <a id="check-test-cases-others-wrote-against-their-requirements"></a>[Check test cases others wrote against their requirements](docs/workflows.md#check-test-cases-others-wrote-against-their-requirements) | `test-case-review` | Core |
| <a id="decide-whether-a-release-candidate-may-go-out"></a>[Decide whether a release candidate may go out](docs/workflows.md#decide-whether-a-release-candidate-may-go-out) | `release-readiness` | Core |
| <a id="agree-what-to-build-before-coding"></a>[Agree what to build before coding](docs/workflows.md#agree-what-to-build-before-coding) | `spec-driven-dev` | Core |
| <a id="keep-an-api-request-collection-beside-the-code"></a>[Keep an API request collection beside the code](docs/workflows.md#keep-an-api-request-collection-beside-the-code) | `spec-driven-dev` | Core |
| <a id="map-a-team-of-service-repositories"></a>[Map a team of service repositories](docs/workflows.md#map-a-team-of-service-repositories) | `kit-setup` | Core |
| <a id="keep-the-status-of-a-teams-tasks"></a>[Keep the status of a team's tasks](docs/workflows.md#keep-the-status-of-a-teams-tasks) | `team-progress` | Core |
| <a id="write-a-doc-the-whole-team-shares"></a>[Write a doc the whole team shares](docs/workflows.md#write-a-doc-the-whole-team-shares) | `team-docs` | Core |
| <a id="plan-an-initiative-of-several-slices"></a>[Plan an initiative of several slices](docs/workflows.md#plan-an-initiative-of-several-slices) | `initiative-planner` | Orchestration |
| <a id="split-one-sessions-work-among-agents"></a>[Split one session's work among agents](docs/workflows.md#split-one-sessions-work-among-agents) | `orchestrate` | Orchestration |
| <a id="decide-how-to-divide-dependent-prs"></a>[Decide how to divide dependent PRs](docs/workflows.md#decide-how-to-divide-dependent-prs) | `stacked-pr-planner` | Orchestration |
| <a id="finish-an-initiative"></a>[Finish an initiative](docs/workflows.md#finish-an-initiative) | `initiative-cleanup` | Orchestration |
| <a id="review-your-own-finished-work"></a>[Review your own finished work](docs/workflows.md#review-your-own-finished-work) | `post-task-review` | Core |
| <a id="review-a-branch-before-its-pull-request"></a>[Review a branch before its pull request](docs/workflows.md#review-a-branch-before-its-pull-request) | `branch-diff-review` | Orchestration |
| <a id="review-a-pull-request"></a>[Review a pull request](docs/workflows.md#review-a-pull-request) | `pr-review-concise` | Orchestration |
| <a id="investigate-a-change-in-depth"></a>[Investigate a change in depth](docs/workflows.md#investigate-a-change-in-depth) | `scout-review` | Orchestration |
| <a id="fix-what-reviewers-asked-for"></a>[Fix what reviewers asked for](docs/workflows.md#fix-what-reviewers-asked-for) | `pr-comment-resolver` | Orchestration |
| <a id="research-a-question-across-sources"></a>[Research a question across sources](docs/workflows.md#research-a-question-across-sources) | `parallel-deep-research` | Research |
| <a id="learn-from-an-outside-repository-harness-or-article"></a>[Learn from an outside repository, harness or article](docs/workflows.md#learn-from-an-outside-repository-harness-or-article) | `prior-art-review` | Prior Art |
| <a id="rescan-a-source-analysed-before"></a>[Rescan a source analysed before](docs/workflows.md#rescan-a-source-analysed-before) | `rescan-compare` | Prior Art |
| <a id="map-how-a-subsystem-behaves"></a>[Map how a subsystem behaves](docs/workflows.md#map-how-a-subsystem-behaves) | `flow-mapping` | Core |
| <a id="find-out-why-something-failed"></a>[Find out why something failed](docs/workflows.md#find-out-why-something-failed) | `analyze-logs` | Core |
| <a id="test-whether-a-metric-tracks-what-users-see"></a>[Test whether a metric tracks what users see](docs/workflows.md#test-whether-a-metric-tracks-what-users-see) | `metric-validity-check` | Core |
| <a id="check-what-an-ai-api-supports-today"></a>[Check what an AI API supports today](docs/workflows.md#check-what-an-ai-api-supports-today) | `ai-docs-lookup` | Core |
| <a id="understand-recurring-agent-mistakes"></a>[Understand recurring agent mistakes](docs/workflows.md#understand-recurring-agent-mistakes) | `session-retrospective` | Core |
| <a id="see-which-kit-skills-your-sessions-use"></a>[See which kit skills your sessions use](docs/workflows.md#see-which-kit-skills-your-sessions-use) | `session-retrospective` | Core |
| <a id="turn-accumulated-lessons-into-durable-rules"></a>[Turn accumulated lessons into durable rules](docs/workflows.md#turn-accumulated-lessons-into-durable-rules) | `learning-consolidator` | Core |
| <a id="build-a-skill-from-domain-research"></a>[Build a skill from domain research](docs/workflows.md#build-a-skill-from-domain-research) | `skill-creation-workflow` | Skill Authoring |
| <a id="create-a-scoped-skill-or-audit-an-existing-one"></a>[Create a scoped skill or audit an existing one](docs/workflows.md#create-a-scoped-skill-or-audit-an-existing-one) | `skill-creator` | Skill Authoring |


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

The kit is a set of established practices made executable by an agent.
[The practices, each with its primary source](docs/patterns.md), are on a page of their own.

## Documentation

| If you want to | Read |
|---|---|
| Put this into a repository, especially one that already has conventions | [Adoption guide](docs/adoption-guide.md) — install, the seam, four worked situations, and an explicit list of what is not built yet |
| A short answer to one question | [FAQ](docs/faq.md) |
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
