# lemmi-ai-kit

**Plan before code. Review what came out. Keep the lessons.**

[![CI](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/ci.yaml/badge.svg)](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/ci.yaml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/lemmi-ukraine/lemmi-ai-kit)](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases/latest)

A coding agent writes code when you ask for it. This kit adds the work around the code: agreeing what to
build, checking what came out, and remembering what went wrong last time. It gives **Claude Code** and
**Codex** 52 skills in optional packs. A *skill* is a page of instructions that your agent follows, not
code your project depends on. A *pack* is a plugin, an add-on for your agent, that holds some of the skills.

**Who it is for:** developers and teams who use Claude Code or Codex and want to see a plan before the code.
It is not for hands-off work: planning stops and waits for your approval. Plans and reviews also take time and
tokens, so a small change gets only a few plan lines. And it is not a sandbox: a skill runs commands with your agent's
permissions ([what runs on your machine](#before-you-install-what-runs-on-your-machine)).

**What you get**

- **A plan you approve before the code:** what to build, in which steps, and how to test it.
- **A review when the work is finished.** It also updates the docs that the change affects. A script then says which
  of your checks ran and asks git whether anything is still uncommitted, before you call the work done.
- **Lessons that stay.** What a task taught is saved in your repository, and can become a project rule after your
  approval.
- **Help with single jobs:** review a branch, a pull request, or requirements and test cases that others wrote;
  research a question with sources; find out what is worth taking from another project.
- **One shared place for a team** with several services: a map of them, plans, task status and docs.

<a id="see-it-work"></a>**The shortest way to try it** in Claude Code (for Codex, see [below](#codex)). If your
project has rules of its own or colleagues on it, take [the prompt](#2-install-and-set-up) instead: the agent then
also checks that nothing of yours was lost. You need Git and [uv](https://docs.astral.sh/uv/), a Python tool, 0.5.26
or newer. This line starts Python the way the kit does:

```sh
uv tool run --python "~=3.11" python -V
```

When it prints a version, such as `Python 3.12.13`, go on. Anything else means that `uv` is missing, too old or cannot
fetch a Python: [install or update it](https://docs.astral.sh/uv/getting-started/installation/), restart your terminal
and your editor, and try again. [A table](docs/faq.md#i-see-a-message-or-nothing-happens-what-do-i-do) says what each
message means, also those of the next three lines. The second of them installs Core, the main pack, the third Planning,
which the example below uses (Claude Code 2.1.331 or newer brings Planning with Core already):

```sh
claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit
claude plugin install lemmi-ai-kit-core@lemmi
claude plugin install lemmi-ai-kit-planning@lemmi
```

Start a new session in your project and type the first line. Type the second in another new session, which loads what
the first one wrote. It is an example; name your own change:

```text
/lemmi-ai-kit-core:kit-setup
/lemmi-ai-kit-planning:spec-driven-dev add a CSV export of invoices
```

The first adds the kit's files (`AGENTS.md`, `CLAUDE.md` and `.ai/`) and keeps what you have. The second sizes
your change: a small one needs no spec, a large one gets more documents. For one of medium size, as we take this
export to be, you then hold these files, and no code yet:

```text
.specs/csv-export/
  overview.md     read this first: the decisions and the open questions
  spec.md         what will be built, and how you can tell that it works
  tasks.md        the steps
  test-plan.md    what will be tested, and how
```

You approve and the agent builds. Your `AGENTS.md` then has it run the skill `post-task-review`, which checks the
result; if that does not happen, type the skill's name. Its report opens with what you have to do and
lines such as these, here from an example:

```text
Checks: passed: uv run pytest -q (1 passed in 0.02s; 2027-01-01 23:53)
Safe to close: no - 2 uncommitted task path(s): src/export.py, tests/test_export.py; finished, no reader owed by names and size; pushed; 0 lesson(s) for csv-export in .ai/learnings.md and .ai/learnings/
```

The first says which check ran. A "no" names what is left: here you commit the two files, or tell the agent that they
belong to other work, and ask again. A *reader* is a second agent, for
[a change with a risk](docs/faq.md#how-does-a-small-task-close). The last part counts the lessons saved for this task.

**To undo the install,** run these three lines; the last one removes the other packs that Core brought along. The FAQ says
[what stays in your project](docs/faq.md#how-do-i-remove-the-kit-from-a-project).

```sh
claude plugin uninstall lemmi-ai-kit-planning@lemmi
claude plugin uninstall lemmi-ai-kit-core@lemmi
claude plugin prune
```

An install holds for all your projects. With `--scope project` on both install lines, Core and Planning are written
into the project's `.claude/settings.json`, which a team may share. Then both uninstall lines need `--scope project`
too, and the last line is `claude plugin prune --scope local`, run in the project: the packs that Core brought along
stand at local scope there.

[Quick start](#quick-start) · [How it works](#how-it-works) · [Find a workflow](#choose-a-workflow) ·
[Teams](#work-as-a-team) · [Install](#install) · [Documentation](#documentation)

## Quick start

### 1. Check what you need

| You need | For |
|---|---|
| Claude Code or Codex, signed in, with plugin support | everything |
| Git | everything |
| [uv](https://docs.astral.sh/uv/) 0.5.26 or newer ([a line to try it](#lemmi-ai-kit) is at the top) | the programs in Core, the main pack; uv fetches Python 3.11 or newer when you have none |
| GitHub CLI (`gh`), signed in | only work with pull requests, and a team project on GitHub ([which steps](docs/adoption-guide.md#3-install)); two skills need 2.48 or later |
| Node.js with `npx` | only if you keep a collection of API requests with the tool Bruno |

### 2. Install and set up

Open your project in Claude Code or Codex and paste the prompt below. The agent installs the plugin and runs
`kit-setup`, which reads your project and writes its `AGENTS.md`, `CLAUDE.md` and `.ai/` files. Then start a new
session, so that the skills load.

- <a id="a-new-project"></a>**A new project:** open an empty folder; run `git init` first if you want version
  control. Say which language and framework you plan; otherwise setup leaves the build and test commands open.
- <a id="an-existing-project"></a>**An existing project:** setup keeps your `AGENTS.md` and `CLAUDE.md`, your settings
  and what is already in `.ai/`. It adds only missing files and clearly marked sections. Before you
  commit, read `git status`, which also lists the new files, and `git diff`.

<!-- agent-install-prompt:begin -->
```text
Install and set up Lemmi AI Kit in the project open in this session.
Source: the public repository at https://github.com/lemmi-ukraine/lemmi-ai-kit.
Use its default branch unless I provide a ref. Read its README and the installed
kit-setup instructions before changing project files.

Use this client's native plugin manager. Install and enable Core,
Planning, QA, Operations, Team and Learning, plus the Python
pack only if the project actually uses Python. In an empty project, leave the
Python pack out; do not choose a framework or create application code.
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

`--reseed`, which the prompt forbids, would replace your `AGENTS.md`, `CLAUDE.md` and logs with fresh templates.
For [more packs](#what-you-get), add a line such as **"Also install Orchestration."** or **"Install all kit
packs."**

#### One repository, several people

Commit `AGENTS.md`, `CLAUDE.md` and `.ai/`. Git already ignores the folders in `.ai/` that stay on your machine, such
as usage records. Specs in `.specs/` go in with the code they plan. Each colleague then installs the same packs on
their own machine and starts a new session; the set-up is in the clone already. Somebody without the kit still has
your commands and rules, which are plain text, but not the skills that `AGENTS.md` names.

#### A team with several repositories

For several services in repositories of their own, or in one repository (a monorepo):

1. **The lead sets it up.** Open the folder that holds the repositories, or the monorepo, and paste the
   [team prompt](docs/working-as-a-team.md#set-up-the-lead). The agent proposes a *team map*, one row per
   service, and writes into a service only after your yes.
2. **The lead publishes and shares it** with
   [one more prompt](docs/working-as-a-team.md#set-up-publish-share-and-join). The agent shows each command
   before it runs it, makes a private repository, and gives you the sentence that members need.
3. **Each member** installs the same packs, starts a new session and gives the agent
   [that sentence](docs/working-as-a-team.md#join-a-member): *"Use lemmi-ai-kit's kit-setup to join the team
   project at `<address>`, in the folder `<folder>`."*

Every machine of the team needs release 1.5.0 or later. The team prompt has not been tried yet, nor has the step
that shares the repository; [the other limits](docs/adoption-guide.md#not-verified).
<a id="a-company-with-several-teams"></a>A company with several teams starts with
[a plugin of its own](docs/adoption-guide.md#a-plugin-for-the-whole-company).

### 3. Start your first task

| To | In Claude Code, type |
|---|---|
| Plan a change before coding | `/lemmi-ai-kit-planning:spec-driven-dev <what you want built>` |
| Review work you just finished | `/lemmi-ai-kit-core:post-task-review` |
| Check requirements someone else wrote | `/lemmi-ai-kit-qa:requirements-review <ticket, epic or spec>` |

In Codex, ask for the skill by its full name: *"Use lemmi-ai-kit-planning:spec-driven-dev to plan account
deletion."* A small change needs no spec: ask for it as you do today. The agent then shows its plan in a few lines,
waits for your yes only where the [page for small tasks](plugins/core/skills/post-task-review/SKILL.md) says so, such
as for a risk or a doubt, and closes with six checks.

## How it works

The work moves through phases. You start a phase's skill, or the agent loads it
([in Codex, name it yourself](#in-codex-name-the-skill-you-want)). A *spec* is the written plan of one change; a
small change needs none.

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
| Build | Code with your packs' conventions, which load by themselves in Claude Code | the coding-convention skills of the Python pack; `component-stories` for a shared library of screen parts |
| Review | Check a branch or a pull request; have somebody else look at a visible change in the running app | `branch-diff-review` and `pr-review-concise` with Orchestration; `change-walk` |
| Close | Check your own finished work, update the docs it affects and save its lessons | `post-task-review`, `task-learnings` |
| Learn | Turn saved lessons into project rules, with your approval | `learning-consolidator` |
| Release | Decide whether a release candidate may go out | `release-readiness` |

The [process map](docs/process-map.md) shows every phase and every skill, and what the kit does not have.
The skills stay in the plugin; [what they write](#set-up-a-project) stays in your repository.

## Choose a workflow

<a id="plan-and-deliver"></a><a id="review-and-resolve"></a><a id="research-and-diagnose"></a><a id="improve-the-process-and-create-skills"></a>
Each row opens a card that says what you type and what you get. In Claude Code, type
`/lemmi-ai-kit-<pack>:<skill>`; in Codex, ask for the skill by its full name.

The rows have no fixed order. Three words in the table: an *initiative* is work too big
for one session, its parts are *slices*, and *dependent PRs* are pull requests that build on each other.

| I want to… | Skill | Pack |
|---|---|---|
| <a id="turn-an-idea-into-a-team-task"></a>[Turn an idea into a team task](docs/workflows.md#turn-an-idea-into-a-team-task) | `product-brief` | Planning |
| <a id="check-requirements-others-wrote-before-building-on-them"></a>[Check requirements others wrote before building on them](docs/workflows.md#check-requirements-others-wrote-before-building-on-them) | `requirements-review` | QA |
| <a id="check-test-cases-others-wrote-against-their-requirements"></a>[Check test cases others wrote against their requirements](docs/workflows.md#check-test-cases-others-wrote-against-their-requirements) | `test-case-review` | QA |
| <a id="decide-whether-a-release-candidate-may-go-out"></a>[Decide whether a release candidate may go out](docs/workflows.md#decide-whether-a-release-candidate-may-go-out) | `release-readiness` | QA |
| <a id="have-somebody-else-look-at-a-visible-change"></a>[Have somebody else look at a visible change](docs/workflows.md#have-somebody-else-look-at-a-visible-change) | `change-walk` | QA |
| <a id="agree-what-to-build-before-coding"></a>[Agree what to build before coding](docs/workflows.md#agree-what-to-build-before-coding) | `spec-driven-dev` | Planning |
| <a id="keep-every-state-of-a-shared-screen-part-in-its-catalogue"></a>[Keep every state of a shared screen part in its catalogue](docs/workflows.md#keep-every-state-of-a-shared-screen-part-in-its-catalogue) | `component-stories` | QA |
| <a id="keep-an-api-request-collection-beside-the-code"></a>[Keep an API request collection beside the code](docs/workflows.md#keep-an-api-request-collection-beside-the-code) | `spec-driven-dev` | Planning |
| <a id="map-a-team-of-service-repositories"></a>[Map a team of service repositories](docs/workflows.md#map-a-team-of-service-repositories) | `kit-setup` | Core |
| <a id="keep-the-status-of-a-teams-tasks"></a>[Keep the status of a team's tasks](docs/workflows.md#keep-the-status-of-a-teams-tasks) | `team-progress` | Team |
| <a id="write-a-doc-the-whole-team-shares"></a>[Write a doc the whole team shares](docs/workflows.md#write-a-doc-the-whole-team-shares) | `team-docs` | Team |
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
| <a id="map-how-a-subsystem-behaves"></a>[Map how a subsystem behaves](docs/workflows.md#map-how-a-subsystem-behaves) | `flow-mapping` | Operations |
| <a id="find-out-why-something-failed"></a>[Find out why something failed](docs/workflows.md#find-out-why-something-failed) | `analyze-logs` | Operations |
| <a id="test-whether-a-metric-tracks-what-users-see"></a>[Test whether a metric tracks what users see](docs/workflows.md#test-whether-a-metric-tracks-what-users-see) | `metric-validity-check` | Operations |
| <a id="check-what-an-ai-api-supports-today"></a>[Check what an AI API supports today](docs/workflows.md#check-what-an-ai-api-supports-today) | `ai-docs-lookup` | Core |
| <a id="understand-recurring-agent-mistakes"></a>[Understand recurring agent mistakes](docs/workflows.md#understand-recurring-agent-mistakes) | `session-retrospective` | Learning |
| <a id="see-which-kit-skills-your-sessions-use"></a>[See which kit skills your sessions use](docs/workflows.md#see-which-kit-skills-your-sessions-use) | `session-retrospective` | Learning |
| <a id="turn-accumulated-lessons-into-durable-rules"></a>[Turn accumulated lessons into durable rules](docs/workflows.md#turn-accumulated-lessons-into-durable-rules) | `learning-consolidator` | Learning |
| <a id="build-a-skill-from-domain-research"></a>[Build a skill from domain research](docs/workflows.md#build-a-skill-from-domain-research) | `skill-creation-workflow` | Skill Authoring |
| <a id="create-a-scoped-skill-or-audit-an-existing-one"></a>[Create a scoped skill or audit an existing one](docs/workflows.md#create-a-scoped-skill-or-audit-an-existing-one) | `skill-creator` | Skill Authoring |

## Work as a team

<a id="a-team-with-several-service-repositories"></a>A **team project** is one git repository that holds what
several services share. It has one of three layouts:

- **a parent folder** of the service repositories, made a repository of its own (recommended);
- **a specs repository** beside the service repositories;
- **one monorepo,** where each service is a folder.

`kit-setup` proposes the team map from what each service declares, such as its build file and its API files, and
lists what it could not find. In Claude Code, a short *team block* then loads in every session in the team folder or
below it: where the map is, which kit release the team uses, and the rules your team wrote.

Then you ask in your own words:

| You say | What happens |
|---|---|
| "start the refund task", "block it, we wait for the client" | `team-progress` changes the status in the task's file |
| "what is in progress" | it reads the tasks that are merged into the team project |
| "document how a refund runs" | `team-docs` looks for a doc that says it already, and checks the facts against the code |

A change counts for everybody once its pull request is merged. The two skills never merge one.
[Working as a team](docs/working-as-a-team.md) has every step, what to protect before a second person can push,
and what the kit never does.

### Company, team and service

Rules can live on three levels. Put each rule on the lowest level that covers everybody who needs it:

| Level | What belongs there | Where it lives | Who changes it |
|---|---|---|---|
| **Company** | rules and skills that every team needs, such as one format for API errors | a plugin in a repository of the company's own | the people who maintain that repository |
| **Team** | the team map, team rules, specs, lessons and the kit release the team uses | the team project | any member, by a pull request; the lead approves changes to the rules, the map and the release |
| **Service** | what is true for one service only | that service's `AGENTS.md`, under `### Project rules` | the people who work on the service |

**When two levels disagree, neither is sure to win** in Claude Code: it
[may pick either](https://code.claude.com/docs/en/memory). So keep each rule on one level. A service that needs an
exception says in its own `AGENTS.md` which rule it replaces, so that the two no longer contradict each other.
[Codex is different](docs/adoption-guide.md#which-rule-wins-when-two-levels-disagree). The adoption guide also says
[how a change reaches people](docs/adoption-guide.md#what-belongs-on-which-level).

## What you get

Start with Core, then add the packs your work needs.

| Pack | Use it for | Requires |
|---|---|---|
| [Core](plugins/core/README.md) | Project and team setup, the review of plans and of finished work, which tests to run, lessons saved at each close | — |
| [Planning](plugins/planning/README.md) | Turning an idea into a task, and a larger task into a reviewed spec before code | Core ≥ 1.6.0 |
| [QA](plugins/qa/README.md) | Test plans, reviews of requirements and test cases, a library of screen parts, a walk through a visible change, and what a release has not verified | Core ≥ 1.6.0 |
| [Operations](plugins/operations/README.md) | Finding a cause in logs, mapping how a flow runs, testing whether a metric means anything | Core ≥ 1.6.0 |
| [Team](plugins/team/README.md) | One page with the status of every task of a team, and shared docs checked against the code | Core ≥ 1.6.0 |
| [Learning](plugins/learning/README.md) | Reading past sessions for repeated mistakes, turning saved lessons into rules | Core ≥ 1.6.0 |
| [Orchestration](plugins/orchestration/README.md) | Splitting work among several agents, large initiatives, pull requests that build on each other, deeper code reviews | Core ≥ 1.4.0 |
| [Research](plugins/research/README.md) | A question researched by several agents, each with its own sources | — |
| [Skill Authoring](plugins/skill-authoring/README.md) | Creating, researching and checking skills of your own | Core ≥ 0.2.0 |
| [Python](plugins/python/README.md) | Conventions for Python code and tests, and backends laid out by feature | — |
| [Prior Art](plugins/prior-art/README.md) | Studying another project, agent setup or article, and planning what to take from it | Core ≥ 1.4.0 |

[Every skill, in one line each](CLAUDE.md). In a new installation, Claude Code adds Core by itself when a pack
requires it; in Codex, add it first. If you have an older Core, update it first. On Claude
Code 2.1.331 or newer Core brings Planning, QA, Operations, Team and Learning along, unless Core is off where the update runs;
on Codex and an older Claude Code you install each one once. A pack you do not use can be switched off, and an
update does not switch it on again. Core also brings a
[file search](plugins/core/README.md#fff-file-search) for Claude Code (Codex: unverified).

## Install

The [prompt in the quick start](#2-install-and-set-up) has your agent install the kit. To do it by hand, first try
`uv` with [the line at the top](#lemmi-ai-kit), then run the lines for the packs you want.

### Claude Code

```sh
claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit
claude plugin install lemmi-ai-kit-core@lemmi
claude plugin install lemmi-ai-kit-planning@lemmi
claude plugin install lemmi-ai-kit-qa@lemmi
claude plugin install lemmi-ai-kit-operations@lemmi
claude plugin install lemmi-ai-kit-team@lemmi
claude plugin install lemmi-ai-kit-learning@lemmi
claude plugin install lemmi-ai-kit-research@lemmi
claude plugin install lemmi-ai-kit-orchestration@lemmi
claude plugin install lemmi-ai-kit-skill-authoring@lemmi
claude plugin install lemmi-ai-kit-python@lemmi
claude plugin install lemmi-ai-kit-prior-art@lemmi
```

These lines follow the `main` branch, so two people who install on different days can hold different versions. A
group that wants the same one installs [a numbered release](docs/adoption-guide.md#stay-on-a-numbered-release).

Claude Code loads a skill by itself when a task calls for it, with one exception: `commit-message`, which drafts
a commit message, runs only when you type it. Some skills are not in your `/` menu, on purpose: the agent loads
them, or another skill calls them.

### Codex

```sh
codex plugin marketplace add lemmi-ukraine/lemmi-ai-kit
codex plugin add lemmi-ai-kit-core@lemmi
codex plugin add lemmi-ai-kit-planning@lemmi
codex plugin add lemmi-ai-kit-qa@lemmi
codex plugin add lemmi-ai-kit-operations@lemmi
codex plugin add lemmi-ai-kit-team@lemmi
codex plugin add lemmi-ai-kit-learning@lemmi
codex plugin add lemmi-ai-kit-research@lemmi
codex plugin add lemmi-ai-kit-orchestration@lemmi
codex plugin add lemmi-ai-kit-skill-authoring@lemmi
codex plugin add lemmi-ai-kit-python@lemmi
codex plugin add lemmi-ai-kit-prior-art@lemmi
```

For one role, one line is enough:

```sh
for p in core planning qa; do codex plugin add "lemmi-ai-kit-$p@lemmi"; done   # you build; add python in a Python project
for p in core qa; do codex plugin add "lemmi-ai-kit-$p@lemmi"; done            # you test
```

Codex does not add Core by itself, so add it before a pack that requires it. You can also pick
the packs from the **Lemmi** marketplace in Codex's plugin directory. Then start a new session in your project and
ask: *"Use lemmi-ai-kit-core:kit-setup to set up this project."*

#### In Codex, name the skill you want

Since Codex CLI 0.176.0 (10 December 2026), Codex by default shows its model only the name and place of each
skill, not its description. So it can miss a skill that would help:

- **Ask for a skill by its full name,** or type `$` or `/skills` and pick it. Do this also for skills that load
  by themselves in Claude Code.
- **For the Python pack, write it down once,** under `### Project rules` in your `AGENTS.md`: *"Before Python
  work, use the skills lemmi-ai-kit-python:python-conventions and lemmi-ai-kit-python:test-conventions."* By
  default Codex reads only the first 32 KiB of a project's `AGENTS.md` files, and that section stands at the
  end, so a long file can lose it; `kit-setup refresh` measures yours.
- **Or bring the descriptions back** with the setting on
  [Codex's page on skills](https://learn.chatgpt.com/docs/build-skills#skill-descriptions-in-codex-cli). It
  covers all your skills and makes every session's prompt longer; with many skills Codex cuts them short.

This is from Codex's documentation and source, read on 2026-12-26 at release 0.180.0; it was not run here
(unverified).

### Update

The first line lists your packs, with version and scope. Run the second for each pack, with its name in it, then
start a new session:

```sh
claude plugin list
claude plugin update lemmi-ai-kit-core@lemmi
```

For a pack with the scope `project`, add `--scope project` and run the line in that project. In Codex, run the
pack's `codex plugin add` line again; `codex plugin list` lists the packs.

- **Did you install a numbered release?** Then the update line keeps you on it and says "already at the latest
  version". [Change the release](docs/adoption-guide.md#stay-on-a-numbered-release) instead; the first step erases
  the packs' saved options and data.
- **What do you have to do after an update?** The notes of each release list the steps:
  [releases page](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases). Newer rules for your
  `AGENTS.md` you [copy by hand](docs/migrating-to-1.6.0.md#new-sentences-for-your-rules).
- **A message that you do not know, or nothing at all?**
  [This table](docs/faq.md#i-see-a-message-or-nothing-happens-what-do-i-do) says what it is and what to do.
- **What does a version say?** From release 1.4.0 on, it begins with the release and ends with a time stamp, such as
  `1.4.0+codex.20261227193823`. Each release shows an update for every pack, even for one that did not change.
- **Does it update by itself?** In Claude Code only after you
  [turn auto-update on](docs/faq.md#how-do-skills-get-updated).
- **Do Core's hooks still work after an update** of Claude Code, `uv` or Core? Once on each computer, ask your agent to run the
  kit's check of them, and then to look whether the client calls them ([both steps](plugins/core/README.md#after-an-update-of-the-host)).
- **Did your commands stop working after an update from 0.1.x?**
  [The FAQ says why](docs/faq.md#my-lemmi-ai-kit-commands-stopped-working-what-happened).
- **A skill is missing from Core after an update?** Core is split: its skills for specs, tests, operations, teams and for turning lessons into rules are in packs of their own now, and `vertical-slice` is in the Python pack.
  The Python pack never comes by itself; the others do not on Codex, on Claude Code before 2.1.331, or where Core was off during the update: install them once.
  [What comes by itself, what you install once, and which names you change](docs/migrating-to-1.6.0.md#the-core-plugin-is-split).

### How far these have been proven

| What | Tried |
|---|---|
| The Claude Code lines above | all on 2027-01-01, in a Linux container with Claude Code 2.1.358, no account and a copy of this repository in place of GitHub: the installed files matched it. From GitHub all but those of Learning, Planning, QA, Operations and Team on 2026-12-27, on macOS with 2.1.357, where Prior Art alone brought Core with it, and on 2026-09-21 those of the packs of that day: Core, Research, Orchestration, Skill Authoring and Python |
| The Codex lines above | on 2026-09-21, with Codex 0.155.1. The lines of Prior Art, Learning, Planning, QA, Operations and Team are newer and have not been run |
| The project prompt | an earlier version, in four timed sessions ([record](docs/research/2026-09-14-agent-installation.md)) |
| The team prompt | not tried yet |

The workflow [Weekly](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/weekly.yaml) is there to try the
Claude Code lines each week; its newest run says how they do. The first one, on 2027-01-02, passed on Linux, macOS
and Windows.
[Older trials](docs/adoption-guide.md#how-verified-each-of-these-is) are in the adoption guide.

## Set up a project

`/lemmi-ai-kit-core:kit-setup` reads your project and writes these files. What it cannot find out, it marks
`TODO(project)`.

| File | What it holds | Who owns it |
|---|---|---|
| `AGENTS.md`, `CLAUDE.md` | rules for working with an agent, with your commands and conventions filled in | you; edit freely |
| `.ai/learnings/` and the logs in `.ai/` | the lessons of each task, and logs that the skills write | you; never overwritten |
| `.ai/critical-journeys.md`, `.ai/host-rules.md`, `.ai/release-steps.md`, `.ai/review-rules.md` | four lists for you to fill: the user journeys that must not break, the traps of your computers, the steps a release needs and no merge does, and your team's review rules | you; never overwritten |
| `.ai/templates/` | templates for specs, with a list of the screens a change touches, for test plans, for a bug or a debt, and a hand-off template for the note to the next session | the kit; one that you changed is kept, with the kit's new text beside it |

[Every file, and what a refresh changes](docs/adoption-guide.md#what-it-writes-and-who-owns-it)

Write your own rules in the `### Project rules` section of `AGENTS.md`. Where a rule of yours disagrees with one
of the kit's, name the kit rule that it replaces.
[The adoption guide](docs/adoption-guide.md#5-the-seam--where-your-conventions-attach) shows how, also for a
project that already has rules. You can
[run setup again later](docs/faq.md#what-happens-if-i-run-setup-again-later); it changes a text of yours only after
your yes.

## Before you install: what runs on your machine

Some skills run shell commands in your repository, with your agent's permissions. There is no sandbox between a
skill and your files.

- **Core registers seven hooks,** small programs that your client starts at certain moments; three are for Claude
  Code only. One is always on: it stops an agent from removing saved lessons without a plan that was approved
  that day. One [counts your earlier sessions](plugins/core/README.md#the-session-counter) in a file on your
  computer, in the background, until a project switches it off. The other five do nothing until a project
  switches them on (a reminder also by [your own settings](docs/faq.md#can-i-change-how-the-kit-behaves)); one can then
  refuse shell calls, such as a commit that skips a git hook.
  [What each hook does](plugins/core/README.md#hooks). The pack Orchestration adds
  [one](plugins/orchestration/README.md#the-launch-gate), which does nothing until a project switches it on
- **The hooks start through `uv`.** When it is not there, is older than 0.5.26, or can find no Python and fetch
  none, they guard nothing, and often
  [nothing tells you](docs/faq.md#a-session-starts-with-a-hook-error-python-was-not-found-in-the-package-registry),
  least of all the VS Code panel. So run [this check](plugins/core/README.md#after-an-update-of-the-host) once on each
  computer. It says of each hook whether it works, and when your client last called the guards. On Windows without Git
  Bash, where there is no Python and no network, every edit and shell call can be refused instead.
- **Core brings a program that is not ours,** the file search FFF, for your client to start. Some skills download
  a tool when they first need it.

[What to check before you install](SECURITY.md#if-you-install-this-kit) has the whole list.

## Documentation

| If you want to | Read |
|---|---|
| Put the kit into a repository, above all one that has rules already | [Adoption guide](docs/adoption-guide.md) |
| Know what a workflow does and what you get from it | [Workflows, one by one](docs/workflows.md) |
| See all phases, workflows and skills on one page, and what the kit does not have | [Process map](docs/process-map.md) |
| Switch a pack or a skill off, add a step of your own, or change one | [Switch off, add or change a step](docs/changing-steps.md) |
| Set up, share and join a team project, and work in it day to day | [Working as a team](docs/working-as-a-team.md) |
| Share rules among several teams of one company | [A plugin for the whole company](docs/adoption-guide.md#a-plugin-for-the-whole-company) |
| Get a short answer to one question | [FAQ](docs/faq.md) |
| Look for keys in all commits | [FAQ: keys in old commits](docs/faq.md#our-private-repository-becomes-public-are-there-keys-in-its-old-commits) |
| <a id="how-this-differs-from-a-prompt-library"></a>See how this differs from a folder of prompts | [FAQ: a folder of prompts](docs/faq.md#how-is-this-different-from-a-folder-of-prompts-i-copy-into-my-repo) |
| <a id="the-patterns-it-implements"></a>See the practices behind the kit, with their sources | [The patterns the kit implements](docs/patterns.md) |
| Move from the old single `lemmi-ai-kit` plugin | [Migrating from 0.1.0](docs/migrating-from-0.1.0.md) |
| Move from the 0.1.x packs | [Migrating to 0.2.0](docs/migrating-to-0.2.0.md) |
| Move a project from a kit whose Core still held the skills for specs, tests, operations and teams | [Migrating to 1.6.0](docs/migrating-to-1.6.0.md) |
| Report a bug, propose a skill or open a pull request | [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) |
| Work on the kit itself | [Working on the kit](docs/working-on-the-kit.md) |
| Report a vulnerability | [SECURITY.md](SECURITY.md) |
| See what changed | the [releases page](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases); [CHANGELOG.md](CHANGELOG.md) has every change in full, but is too long for GitHub to show as a formatted page |

## License

MIT, see [LICENSE](LICENSE).
