# Workflows, one by one

One card for each workflow of the kit: which skill runs it, what you type, and what you get. The
[table in the README](../README.md#choose-a-workflow) is the short list; each of its rows leads to a card here.
Every skill name opens the skill's own instructions.

The commands are written for Claude Code. In Codex, ask for the skill by its full name
([how, and why](../README.md#in-codex-name-the-skill-you-want)).

**Words used on this page**

| Word | What it means here |
|---|---|
| spec | the plan of one change, written down before the code: what to build, how, in which tasks, and how to test it |
| approval, gate | a place where the agent stops and waits for your yes |
| initiative | work with more than one result, longer than one session; it is cut into *slices*, each with a result of its own |
| orchestration | one agent session splits a task among other agents and checks what they bring back |
| stacked pull requests | pull requests that build on each other, so that each one stays small enough to review |
| blind reader | a second agent that has not seen the first one's conclusions |

## Plan and deliver

### Turn an idea into a team task

- **Skill:** Planning · [product-brief](../plugins/planning/skills/product-brief/SKILL.md)
- **You type:** `/lemmi-ai-kit-planning:product-brief <your idea>`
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

### Check requirements others wrote before building on them

- **Skill:** QA · [requirements-review](../plugins/qa/skills/requirements-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-qa:requirements-review <ticket, epic or spec>`
- **You get:** Findings on requirements others wrote, and questions ready for you to post

<details><summary>What it produces</summary>

Findings anchored in the sources and addressed to the role that can answer them, an optional blind scenario probe, your decision on each finding, and copy-ready questions you post

</details>

### Check test cases others wrote against their requirements

- **Skill:** QA · [test-case-review](../plugins/qa/skills/test-case-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-qa:test-case-review <test cases and their requirements>`
- **You get:** A coverage matrix and findings you decide, with comments ready to post

<details><summary>What it produces</summary>

A blind coverage baseline from the requirements, a coverage matrix, findings on the cases and the suite that you decide, and copy-ready comments you post; nothing changes in your test tool

</details>

### Decide whether a release candidate may go out

- **Skill:** QA · [release-readiness](../plugins/qa/skills/release-readiness/SKILL.md)
- **You type:** `/lemmi-ai-kit-qa:release-readiness <build, version or commit range>`
- **You get:** An outcome for the candidate, computed against your written release standard; without one no outcome, only what would go out now

<details><summary>What it produces</summary>

An outcome computed against your written release standard from results on the candidate's own build, what is under-verified, and a follow-up plan a named person decides; nothing is approved or posted for you

</details>

### Have somebody else look at a visible change

- **When:** Users will see a change, and it is about to be merged or released
- **Skill:** QA · [change-walk](../plugins/qa/skills/change-walk/SKILL.md)
- **You type:** `/lemmi-ai-kit-qa:change-walk <branch, pull request or commit>`
- **You get:** A record that says who looked, at which commit, what each row showed, and what nobody saw

<details><summary>What it needs and what it produces</summary>

It needs a page of your project, `.ai/screen-walk.md`: how one commit is built and started, where a browser may run, the window sizes, the switches and the servers. The first walk drafts it with you. The browser starts with an empty profile, on invented data and never on a production server; where that cannot be kept, the walk ends as "not run". The kit ships no program that drives a browser: your project's own script does it, or the walker by hand. The faults found go to the change's list of open faults, and a person decides about the merge

</details>

### Agree what to build before coding

- **Skill:** Planning · [spec-driven-dev](../plugins/planning/skills/spec-driven-dev/SKILL.md)
- **You type:** `/lemmi-ai-kit-planning:spec-driven-dev <the change>`
- **You get:** A spec sized to the change, with the screens that people will see differently, approval gates and a test plan

<details><summary>What it produces</summary>

Specs sized to the change, approval gates and a verification plan; [test-planner](../plugins/qa/skills/test-planner/SKILL.md) can also plan tests from an approved design, or the lightest verification for one ticket: a fix verification, a checklist, or written test cases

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
    e -- "you approve each" --> r["one read of all the documents together"]
    r -- "you answer any scope change, or design change outside a class you delegated" --> f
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

### Keep every state of a shared screen part in its catalogue

- **When:** Your project has a shared library of screen parts, and people browse it in a catalogue such as Storybook
- **Skill:** QA · [component-stories](../plugins/qa/skills/component-stories/SKILL.md)
- **You type:** `/lemmi-ai-kit-qa:component-stories <the part, and the states or the change you want>`
- **You get:** The part with one tested example for each state, and a list of the states that have none

<details><summary>What it produces</summary>

A table of the part's states, made before any example is written; an example for each that is catalogue entry, documentation and test in a real browser; and a report of the changed looks with the pages that show the part. A spec that orders an addition to the library is its starting point

</details>

### Keep an API request collection beside the code

- **When:** A service exposes an HTTP API that QA or agents call
- **Skill:** Planning · [spec-driven-dev](../plugins/planning/skills/spec-driven-dev/SKILL.md), with its [Bruno recipe](../plugins/core/skills/post-task-review/references/bruno-collection.md)
- **You type:** One line under `### Project rules` in your `AGENTS.md`, such as `API collection: bruno, docs/api-collection`, with its reason on the next line; then plan endpoint changes as usual. The first time, the agent asks whether to create the collection
- **You get:** One request file per endpoint, added, edited or deleted in the same pull request as the endpoint, and a removed endpoint listed in the design's API Changes

<details><summary>How it runs</summary>

QA opens the folder in the Bruno app, and agents run it with Bruno's CLI at the version the recipe
was trialled with. An agent runs a collection only on its own work or on a branch a person has
reviewed, and a credential never goes into a startup file as plain text. In a workspace, `kit-setup workspace`
asks once whether the services use a collection and writes the line for all of them. The recipe
ran on a synthetic service and is untried on a real one.

</details>

### Map a team of service repositories

- **When:** Your product is split across several service repositories under one parent folder, or across the service folders of one monorepo
- **Skill:** Core · [kit-setup](../plugins/core/skills/kit-setup/SKILL.md), workspace mode
- **You type:** `/lemmi-ai-kit-core:kit-setup workspace`, in the parent folder (a monorepo: its root)
- **You get:** A team map with a row per service in `.ai/team-map.md`, which a session reads when it needs it; [how it is laid out](working-as-a-team.md#choose-a-layout), and [how a team publishes, shares and joins it](working-as-a-team.md)

### Keep the status of a team's tasks

- **When:** A team project holds the team's tasks, and you want to change where one stands or see where all of them stand
- **Skill:** Team · [team-progress](../plugins/team/skills/team-progress/SKILL.md)
- **You type:** Ask in your own words, such as *"start the refund task"* or *"which merged tasks are not marked done"*
- **You get:** One small pull request for each change, opened after your yes; a progress page, `PROGRESS.md`, built from the tasks; and a list of tasks that disagree with their pull requests on `github.com`

### Write a doc the whole team shares

- **When:** Something concerns several services: how a payment runs, a user journey, a table of statuses, a decision
- **Skill:** Team · [team-docs](../plugins/team/skills/team-docs/SKILL.md)
- **You type:** *"Document how a refund runs"*, or *"which docs may be out of date"*
- **You get:** The doc that exists already, or a new one in its place, with the commit of each service it was compared with and a word on what could not be checked; one pull request after your yes

### Plan an initiative of several slices

- **Skill:** Orchestration · [initiative-planner](../plugins/orchestration/skills/initiative-planner/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:initiative-planner <the initiative>`
- **You get:** A charter, branch topology, execution plan and roadmap; hand-off notes between sessions can pin, by digest, the documents they rely on

### Split one session's work among agents

- **Skill:** Orchestration · [orchestrate](../plugins/orchestration/skills/orchestrate/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:orchestrate <the task>`
- **You get:** Scoped assignments and verified results; use [agent-delegate](../plugins/orchestration/skills/agent-delegate/SKILL.md) for one named worker

### Decide how to divide dependent PRs

- **Skill:** Orchestration · [stacked-pr-planner](../plugins/orchestration/skills/stacked-pr-planner/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:stacked-pr-planner <the work>`
- **You get:** A layer table assigning each deliverable its branch, risk and review lane

### Finish an initiative

- **Skill:** Orchestration · [initiative-cleanup](../plugins/orchestration/skills/initiative-cleanup/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:initiative-cleanup <the initiative>`
- **You get:** A reconciled roadmap, retired specs and forward plan; destructive cleanup requires approval

For everyday Git work, Core provides [branch-switch](../plugins/core/skills/branch-switch/SKILL.md)
for preserving local changes while switching and [commit-message](../plugins/core/skills/commit-message/SKILL.md)
for a conventional message from the staged diff; with nothing staged it stages the task's files by name.
Before it commits it looks through what is staged for keys, for files your project keeps out of git and
for lines that point to them, and a hit is your decision.
Claude Code loads `commit-message` only when you type it. Publishing and destructive actions
remain subject to your authorization.

## Review and resolve

### Review your own finished work

- **When:** Work at any completion event: a finished task (not a tiny change such as a typo), work done after the last review, a precondition stop, a gate report, a hand-off; a Small task closes on the skill's first page, with six written checks and a fresh reader only where its risk list asks; a stop that changed nothing outside `.ai/`, `.specs/` and `tasks/` since the task's recorded start closes light, by a script's verdict (files that were already changed at the start make every stop a full one)
- **Skill:** Core · [post-task-review](../plugins/core/skills/post-task-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-core:post-task-review`
- **You get:** Code and convention review, documentation impact and captured learnings, and a “Safe to close” line worked out from git; for a Small task, the six checks answered in writing, a fresh reader's verdict when one is owed, and the same line

<details><summary>See the flow</summary>

```mermaid
flowchart TB
    w["review weight, printed by a script from git"] -- "full: the close of a task that is not small, or a stop the script calls full (work outside .ai/, .specs/ and tasks/, or could not measure)" --> a["blast radius"]
    w -- "light: a stop before the close that changed only those folders" --> l["close self-challenge and checkpoint"]
    s["a Small task: six checks, and a fresh reader where its risk list asks"] --> g
    l --> g
    a --> b["code and convention review, with fixes"]
    b --> c["documentation impact, with doc updates"]
    c --> d["learnings into .ai/learnings/"]
    d --> e["close self-challenge"]
    e --> g["Safe to close line from git"]
    g --> f["report, what you have to do and the close state first"]
```

It runs through without stopping for your approval, with one exception: when a second or later round of
fixes still leaves a Major finding or worse, you get the open findings, and a further round starts only
on your word. The report opens with what you have to do, then a line printed by a script that reads git,
pasted as printed, and the step inventory under it; then each thing you asked for, with its state. A Small task's
report opens with the first two; its plan lines and its six answers follow.

</details>

### Review a branch before its pull request

- **When:** Committed work before a PR exists
- **Skill:** Orchestration · [branch-diff-review](../plugins/orchestration/skills/branch-diff-review/SKILL.md)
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

### Review a pull request

- **When:** An existing PR or stack
- **Skill:** Orchestration · [pr-review-concise](../plugins/orchestration/skills/pr-review-concise/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:pr-review-concise <PR URL>`
- **You get:** Short inline comments, each with the defect and its fix; nothing is posted without your word. GitHub only, with `gh` 2.48 or later

### Investigate a change in depth

- **When:** A change needing deeper investigation
- **Skill:** Orchestration · [scout-review](../plugins/orchestration/skills/scout-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:scout-review` for your uncommitted work, `/lemmi-ai-kit-orchestration:scout-review base=<branch>` for the branch you are on against that one, or `/lemmi-ai-kit-orchestration:scout-review <PR URL>`
- **You get:** Parallel reviewers trace leads beyond the diff and try to disprove findings before reporting

### Fix what reviewers asked for

- **When:** Review comments that need fixing
- **Skill:** Orchestration · [pr-comment-resolver](../plugins/orchestration/skills/pr-comment-resolver/SKILL.md)
- **You type:** `/lemmi-ai-kit-orchestration:pr-comment-resolver <PR URL>`
- **You get:** A verdict with its evidence for each comment, and fixes in the branch that owns the code; a force-push waits for your word. GitHub only, with `gh` 2.48 or later

## Research and diagnose

### Research a question across sources

- **Your question:** “What do the sources support?”
- **Skill:** Research · [parallel-deep-research](../plugins/research/skills/parallel-deep-research/SKILL.md)
- **You type:** `/lemmi-ai-kit-research:parallel-deep-research <your question>`
- **You get:** A cited report and source manifest, with one owner per source

### Learn from an outside repository, harness or article

- **Your question:** “What can we take from this source, and what not?”
- **Skill:** Prior Art · [prior-art-review](../plugins/prior-art/skills/prior-art-review/SKILL.md)
- **You type:** `/lemmi-ai-kit-prior-art:prior-art-review <repository URL, harness folder or article URL>` for a whole source, from scratch
- **Only the latest releases:** `/lemmi-ai-kit-prior-art:prior-art-review <repository URL> --releases <N>` reads only what the repository's N newest releases added or changed
- **A team starting with the kit:** `/lemmi-ai-kit-prior-art:prior-art-review --onboard [user|project|both]`, in a session started at the repository's root, compares your own skills, rules and hooks with the installed kit (project scope when none is named) and says which to replace, keep or merge, which conflict with a kit rule, and which kit skills you lack. This use has run end to end once, at the project scope, on a snapshot of one consumer project's own skills and instruction files with no settings file in it, so no team's hooks or settings have been read yet. That run named the kit with `--target` (an export of it) and loaded the packs with `--plugin-dir`, so the default target, the kit as installed, has not been read in a real run
- **A stopped run:** `/lemmi-ai-kit-prior-art:prior-art-review --resume <run folder>` continues it from its checkpoint and relaunches only the agents that had not finished
- **You get:** A catalogue with one cited row per practice of the source, each judged against your kit or project, and a plan that covers every row worth taking, with what not to copy and why
- **Before you run:** In three measured runs, each on a repository, a standard analysis took 43 to 62 minutes of agent time and about 31 to 41 dollars at API list prices, and one onboarding run at quick depth took about 66 minutes and about 29 dollars. Start one analysis per usage window, and run a headless session with `--permission-mode auto`
- **Read next:** the [Prior Art README](../plugins/prior-art/README.md), for the three uses, what a run writes and where, its safety rules, measured results and known limits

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
folder: under `.specs/` in your project when git ignores that folder or the project is in no git repository, and otherwise
under `.prior-art/`, which it makes git ignore first. It sizes its sub-agents
by depth and asks before a deep one, and it ends by running `post-task-review`, then `task-learnings`.
Each step also runs alone, as `practice-inventory`, `practice-fit` or `extension-plan`. Building the suggestions is a
step of its own, through Orchestration's `initiative-planner`.

</details>

### Rescan a source analysed before

- **Your question:** “What changed since we analysed it, and how does a new run compare with the old findings?”
- **Skill:** Prior Art · [rescan-compare](../plugins/prior-art/skills/rescan-compare/SKILL.md)
- **You type:** `/lemmi-ai-kit-prior-art:prior-art-review <source> --rescan <earlier run folder or report>` for what changed; a score against the earlier findings starts in two steps: a session given `/lemmi-ai-kit-prior-art:prior-art-review <source> --score <reference list>` is the scoring coordinator, which prepares the blind start and stops; the blind run is started separately with `/lemmi-ai-kit-prior-art:prior-art-review --score` alone, never learns the reference list's path, and runs at the old pins, in a new session opened in a folder that holds nothing of the old analysis; or the skill on its own, `/lemmi-ai-kit-prior-art:rescan-compare delta <old run folder or report> | releases <N> <repository URL> | score <reference list> <new run folder>`
- **You get:** What changed in the source and in your project since the old pins, or a blind new run scored against the earlier findings for recall and precision, with a planted control

### Map how a subsystem behaves

- **Your question:** “How does this subsystem behave?”
- **Skill:** Operations · [flow-mapping](../plugins/operations/skills/flow-mapping/SKILL.md)
- **You type:** `/lemmi-ai-kit-operations:flow-mapping <subsystem>`
- **You get:** Runtime scenarios, callers, invariants, cross-flow links and a risk register when findings exist

### Find out why something failed

- **Your question:** “Why did this fail?”
- **Skill:** Operations · [analyze-logs](../plugins/operations/skills/analyze-logs/SKILL.md)
- **You type:** `/lemmi-ai-kit-operations:analyze-logs <log file>`
- **You get:** Reconstructed event sequences and findings checked against the code. A live system is read only after your yes, or where a rule of your project allows it; else you get a file of queries to run yourself

### Test whether a metric tracks what users see

- **Your question:** “Does this score track user outcomes?”
- **Skill:** Operations · [metric-validity-check](../plugins/operations/skills/metric-validity-check/SKILL.md)
- **You type:** `/lemmi-ai-kit-operations:metric-validity-check <metric>`
- **You get:** Outcome linkage, a separation test and an explicit verdict on what the metric supports

### Check what an AI API supports today

- **Your question:** “What does this AI API support now?”
- **Skill:** Core · [ai-docs-lookup](../plugins/core/skills/ai-docs-lookup/SKILL.md)
- **You type:** In Claude Code your question, as usual: the skill loads by itself. In Codex,
  *"Use lemmi-ai-kit-core:ai-docs-lookup"* and your question
- **You get:** Current official documentation checked against the question

**Research workflows:** parallel research uses [research-source-planner](../plugins/research/skills/research-source-planner/SKILL.md)
to curate and assign sources, then [research-source-claim](../plugins/research/skills/research-source-claim/SKILL.md)
for each worker. For separate sessions, give each the same manifest and its owner ID.
A second check of the claims is off unless you ask for it, except that the run may check a finding its
reader was unsure of, or one on which two readers disagree; one owner for each source alone does not prove
correctness. Use ordinary search for a simple lookup. Research needs no Orchestration pack.

**Flow mapping:** documents and project overrides stay in your repository; validators
stay in the plugin. [What each language gets](../plugins/operations/README.md#flow-mapping).

## Improve the process and create skills

### Understand recurring agent mistakes

- **Skill:** Learning · [session-retrospective](../plugins/learning/skills/session-retrospective/SKILL.md)
- **You type:** `/lemmi-ai-kit-learning:session-retrospective <period>`
- **You get:** A behavioral report grounded in Claude Code session history

### See which kit skills your sessions use

- **Skill:** Learning · [session-retrospective](../plugins/learning/skills/session-retrospective/SKILL.md), from the counts Core records after each session
- **You type:** `/lemmi-ai-kit-learning:session-retrospective <period>`
- **You get:** A table of the kit skills and commands used in the period, by main thread, sub-agents and Workflow agents; how many closed tasks loaded each mandated skill; the skills nobody loaded; and a Tokens part with the ledger's token figures

<details><summary>What it records</summary>

In Claude Code, Core counts each session by itself after it ended, in `.ai/usage/ledger.jsonl`: when the
next session opens, a hook does it in the background. `task-learnings` adds the task's name at a hand-off
and at the close (a light stop leaves it to the close), and the retrospective checks that nothing is
missing. `collect = false` in `.ai/kit-usage.toml` switches that hook off for a project
([the session counter](../plugins/core/README.md#the-session-counter)). The ledger holds counts,
dates, kit ids, tool and program names, task slugs, session ids, version strings and each
session's tokens by model and skill. It never holds message text, and no path but the name of a skill's
script, such as `<skill>/<file>.py`. In a git project it records
nothing until git ignores `.ai/usage/`. The scaffold places a self-ignoring `.ai/usage/.gitignore`
that does so, and in a project set up by an earlier kit release the hook places it where it counts;
elsewhere (in Codex, or with the hook switched off), run the scaffold again or add the line `.ai/usage/` to
your `.gitignore`. A day with no data reads "not
measured", never 0, and low use alone is never a reason to retire a skill. A team can share these
records in one of its repositories, with a CI check that keeps them append-only:
[Sharing usage with a team](sharing-usage-with-a-team.md).

</details>

### Turn accumulated lessons into durable rules

- **Skill:** Learning · [learning-consolidator](../plugins/learning/skills/learning-consolidator/SKILL.md)
- **You type:** `/lemmi-ai-kit-learning:learning-consolidator`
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

With `--dry-run` the run ends at the plan. A new skill that the plan proposes waits for a second yes, to
its concept, before it is written. A blocker the critic finds is resolved before the run is
reported complete, and one that only you can decide heads the summary.

</details>

### Build a skill from domain research

- **Skill:** Skill Authoring · [skill-creation-workflow](../plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md)
- **You type:** `/lemmi-ai-kit-skill-authoring:skill-creation-workflow <skill idea>`
- **You get:** A researched, reviewed new skill, trialled for real when it is non-trivial

<details><summary>What it produces</summary>

A research brief, skill files, structural/content reviews and a real trial for non-trivial skills; Research pack optional

</details>

### Create a scoped skill or audit an existing one

- **Skill:** Skill Authoring · [skill-creator](../plugins/skill-authoring/skills/skill-creator/SKILL.md) / [skill-reviewer](../plugins/skill-authoring/skills/skill-reviewer/SKILL.md)
- **You type:** `/lemmi-ai-kit-skill-authoring:skill-creator`, also before you change a skill that you have, or `/lemmi-ai-kit-skill-authoring:skill-reviewer <skill>` to audit one
- **You get:** Guided authoring or an audit of structure, portability and workflow placement. The test requests that you saved for a skill run before you change it and again after, on your yes ([how](../plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md#before-a-change-and-after-it))

<details>
<summary><strong>Automatic and internal skills — what runs inside these workflows</strong></summary>

These support the entry points above; some intentionally do not appear in the slash menu.

| Area | Supporting skills |
|---|---|
| Planning and implementation | Core's [plan-critic](../plugins/core/skills/plan-critic/SKILL.md) challenges specs and checks the line citations in them. Python's [vertical-slice](../plugins/python/skills/vertical-slice/SKILL.md) guides backend structure. Python adds [python-conventions](../plugins/python/skills/python-conventions/SKILL.md) and [test-conventions](../plugins/python/skills/test-conventions/SKILL.md). |
| Learning loop | Core's [task-learnings](../plugins/core/skills/task-learnings/SKILL.md) captures findings; [ai-changelog](../plugins/core/skills/ai-changelog/SKILL.md) records infrastructure changes; [ai-improvement-tracker](../plugins/core/skills/ai-improvement-tracker/SKILL.md) records testable predictions. Learning's [hypothesis-validator](../plugins/learning/skills/hypothesis-validator/SKILL.md) checks the evidence, and [consolidation-critic](../plugins/learning/skills/consolidation-critic/SKILL.md) audits promoted rules. |
| Shared working trees | Orchestration's [parallel-session-safety](../plugins/orchestration/skills/parallel-session-safety/SKILL.md) governs ownership, exclusive resources and verification across sessions. |
| Skill authoring | [skill-researcher](../plugins/skill-authoring/skills/skill-researcher/SKILL.md) supplies domain research; [skill-content-reviewer](../plugins/skill-authoring/skills/skill-content-reviewer/SKILL.md) checks substance alongside the structural audit. |

</details>
