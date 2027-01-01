# AGENTS.md

## Commands

Run from the repository root. Every command below except `uv sync --dev` and the run of `tests/affected_tests.py` is a CI gate:
CI runs each as its own step, in this order, the last in a job of its own, and all must be green.
`.github/workflows/ci.yaml` is the authority on which gates exist and what each runs,
so none is counted here, and `tests/test_ci_gates_documented.py` fails if one goes missing.

```bash
uv sync --dev
# CI gates: lint, format check, type check
uv run ruff check .
uv run ruff format --check .
uv run basedpyright

# CI gate: the tests. ALWAYS pass --basetemp, your own folder outside any repository: write its real
# path for <scratch>. Bare `pytest` and `ruff format --check .` trip on an
# unreadable .pytest-tmp/: ruff exits 2 printing "already formatted", a false
# pass. Say which invocation you ran. CI runs bare `uv run pytest`.
# conftest.py removes that folder after a green run; a red run keeps the folders of its failed, skipped and xfail
# tests and the shared ones. `-o tmp_path_retention_policy=none` removes it after a red run too, for a run whose
# folders nobody will read, such as a probe that is red by design; `=all` keeps everything.
uv run pytest -q --basetemp <scratch>/pt
# The last run of one change, not joined with another: only the tests it can reach. No name printed means the whole suite runs.
# A branch that stands on another, not merged one names it: `affected_tests.py <branch below>`. Else the lower branch's files count as yours.
PYTHONDONTWRITEBYTECODE=1 uv run pytest -q -n <half your cores> --dist loadfile --basetemp <scratch>/pt $(uv run python -B tests/affected_tests.py)

# CI gate: the skill audit. An ordinary edit can cross its 500-line SKILL.md cap with every
# gate above green.
uv run python -B -m lemmi_ai_kit audit-skills --fail-on major

# Before publishing or installing anything an adopter will consume, and as a CI gate.
# -B is not optional: this package lives inside the plugin payload, so without it
# the import writes .pyc into the tree being measured and the check blocks on that
# .pyc. Exit 0 clean, 1 blocked, 2 could-not-measure — gate on
# `!= 0`: 2 means the answer is unknown, not good.
# Run in a fresh clone of the tip, it is the push gate: it sees only what git holds.
# Run in the real checkout, it is the install gate: an install from a local folder takes the
# working tree, so the check also sees untracked, ignored and modified files in the payload.
# Claude Code 2.1.358 even reads the folder itself, later edits included, and not the copy it makes.
uv run python -B -m lemmi_ai_kit publish-check

# CI gates: this repository's own ledgers under .ai/, with the exit codes above. An ERROR you
# did not cause is its author's to fix: report it, do not edit the entry. One about a date
# heading can name the heading below the wrong one.
uv run python -B -m lemmi_ai_kit lint changelog
uv run python -B -m lemmi_ai_kit lint hypotheses
uv run python -B -m lemmi_ai_kit lint learnings

# CI gate, its job `newest-python`: the suite again, on the newest Python. Here, run it on the tests of the files
# you changed, in an environment of its own: without the variable it rebuilds .venv on that Python.
UV_PROJECT_ENVIRONMENT=<scratch>/venv-newest uv run --locked --python 3.15 pytest -q --basetemp <scratch>/pt <test files>
```

There is nothing to run or serve: the kit is a plugin plus a support CLI.

Before you change shipped text, write code or a test, try a skill, start a long run, work in a clone,
land patches or release, open the table at the top of `docs/working-on-the-kit.md`: it names the section
to read.

## Conventions

Shared conventions live in the installed coding, architecture, and testing
convention skills. What follows is specific to THIS repository.

### Layout
- `plugins/<pack>/` holds the native optional packs listed by `PACKS` in the manifest
  module. `plugins/_template/` is the scaffold seed and is not a registered pack.
- The support CLI is `plugins/core/src/lemmi_ai_kit/`, and it lives *inside* the core
  payload. That is how it reaches an adopter, and it is why `publish-check` needs `-B`.
- `docs/research/` holds dated engineering records. They are evidence, not
  documentation: each states where its verification stops, and a record that a later
  one supersedes is corrected in place rather than deleted.
- `tasks/` and `.specs/` are in `.git/info/exclude` by operator ruling — permanently
  untracked, local to this checkout, never pushed. Do not plan to commit them.

### Rules with a cost behind them
- **A guard never shown to fail has not been shown to work.** Fire a new check at a
  known-positive before trusting its verdict. Every guard in this repo that reported
  green while blind was caught this way, and several were caught in their author's own
  work on the first run.
- **Cannot-measure is never a pass.** A check that cannot see its subject must say so
  and exit non-zero, not return an empty finding list.
- **Recompute every number at the moment you write it**, and anchor it to a commit; take a
  clock time from `date` or a file's mtime, never from a sense of elapsed time.
  Counts written from working memory have gone stale inside the same session more than
  once, including inside documents about stale counts; in 8 of 8 sessions read in full
  (2026-12-03) an item typed from memory, most often a time or a state, was later found wrong.
- **This checkout is shared by several sessions at once.** Deconflict by path, check
  `git status` before writing, and commit with an explicit pathspec on *both*
  `git add --` and `git commit --` — the index is shared, so a bare commit sweeps in
  a peer's staged work.

### Task documents (`tasks/`)
- One task per markdown file; keep focused on a single problem.
- Prefixes: `TECH-` (design), `STRUCT-` (refactor), `PROD-` (runtime), `BUG-` (fix), `FEATURE-` (new work).
- One slug names a task everywhere: `tasks/<PREFIX>-<slug>.md`, `.specs/<slug>/`, each hand-off
  `.ai/handoffs/<YYYY-MM-DD>-<slug>.md` with its results folder, the hand-off's `Task:` line, and the
  Context of the task's learnings, so one search for the slug finds all of a task's work.
- A slug is 2 to 5 lowercase words or numbers joined by hyphens, at most 40 characters, and names what
  changes (`task-scoped-learning-capture`, not `fix-stuff`): short enough for a file name, specific
  enough to search. `lint handoffs` checks a hand-off's `Task:` line and its file name.
- No date, ticket number, version or other project's name goes in a slug: dates belong in file names,
  a ticket on the first spec document's optional `**Ticket:**` line, and the rest goes stale or leaks.
- The first artifact fixes the slug and nothing renames it, because hand-off ledgers and learnings
  cite it; a task that splits gives each part its own slug.
- A second hand-off of one task on one day is `<YYYY-MM-DD>-<slug>--<part>.md` (`<part>` one short
  word or number), so two notes never collide.
- Ids such as `T3`, `AC-07` or `Q2` stay bare inside the task's own documents and are written
  `<slug>#T3` anywhere else, because every task numbers its own.

### AI provider knowledge

**Rule: Always fetch official docs before answering questions about AI model internals.**

Never rely on in-memory training knowledge for AI provider specifics. Model IDs, API
parameters, event schemas, audio formats, rate limits, and capabilities change between
releases. Stale answers cause bugs that are hard to trace.

Prefer authoritative, auth-free sources (fetch with `WebFetch` before answering) — e.g.
provider docs pages and, when docs pages are unreliable, raw SDK type source files
(for OpenAI: `https://raw.githubusercontent.com/openai/openai-python/main/src/openai/types/...`).

See the `ai-docs-lookup` skill for the full lookup process.

## AI Development Workflows

### Pipeline Overview

```
PRE-PLANNING                PLANNING                    IMPLEMENTATION              COMPLETION
────────────                ─────────                   ──────────────              ──────────
/lemmi-ai-kit-planning:product-brief              /lemmi-ai-kit-planning:spec-driven-dev            [auto-loaded]               /lemmi-ai-kit-core:post-task-review
(task)                      (workflow)                  convention skills           (workflow)
   │                           │                            │                          │
   └─→ tasks/FEATURE-*         ├─→ test-planner             │                          ├─→ task-learnings
                               │   (task)                   │                          │   (task)
/lemmi-ai-kit-qa:requirements-review                      │                          │
(task)                         │                            │                          │
   └─→ .specs/{name}/reviews/  │                            │                          │
/lemmi-ai-kit-qa:test-case-review                         │                          │
(task)                         │                            │                          │
   └─→ .specs/{name}/reviews/  │                            │                          │
                               │                            │                          │
                               ├─→ plan-critic                                        └─→ /lemmi-ai-kit-core:commit-message
                               │   (review)                                               (task)
                               │
                               └─→ .specs/{name}/                                     /lemmi-ai-kit-qa:release-readiness
                                   (state files)                                      (task)
                                                                                         └─→ .specs/{name}/reviews/

SKILL CREATION                          PERIODIC (weekly/biweekly)
──────────────                          ──────────────────────────
/lemmi-ai-kit-skill-authoring:skill-creation-workflow                /lemmi-ai-kit-learning:learning-consolidator
(workflow)                              (workflow)
   │                                       │
   ├─→ skill-researcher                    ├─→ Analyze .ai/learnings/ entries
   │   (task)                              ├─→ Promote to AGENTS.md / skills
   │                                       └─→ Clean up processed entries
   ├─→ /lemmi-ai-kit-skill-authoring:skill-creator
   │   (task)                           /lemmi-ai-kit-learning:session-retrospective
   │                                    (task)
   └─→ skill-content-reviewer              │
       (review)                            ├─→ Extract session data (Python)
                                           ├─→ Analyze patterns & feedback
                                           ├─→ .ai/retrospectives/ report
                                           └─→ feeds /lemmi-ai-kit-learning:learning-consolidator
```

The diagram shows the development pipeline and the learning loop; other packs' workflows (Research, Orchestration, Prior Art)
are in their own sections below.

### Task completion checklist (mandatory)
When a task is complete, ALWAYS perform these steps before considering it done:
1. **Post-task review** (every completion event: a finished task of any size, work done after the last review, a precondition stop, a gate report, a hand-off) — Run the review, Step 0 through Step 9: blast radius (0), code review (1–6), documentation impact (7), learnings extraction (8), close self-challenge (9). A stop before the task's close whose weight prints light (`review_weight.py`, a script of the `post-task-review` skill: load that skill when the task begins, and start the script with the command in its `references/effort-weights.md`) runs Step 9, the checkpoint and the close line, and leaves Steps 0 to 8 to the close; the task's own close runs every step. See the `post-task-review` skill.
2. **Learnings extraction** (all tasks) — Extract project-level findings into `.ai/learnings/`. See the `task-learnings` skill.
3. **Documentation updates** — If any modified files affect docs (per the project's own code-to-docs matrix, else the sample in `references/doc-impact-matrix.md` in the `post-task-review` skill), update the affected documentation.
4. **Rebuild/restart** — not needed. This repository runs no long-lived services; it ships a plugin and a support CLI, both of which take effect on the next invocation.

### Learnings system
- `.ai/learnings/` (and a legacy `.ai/learnings.md`) is a **lean intake buffer**, not the knowledge store. Before a task, draw on: the always-loaded `AGENTS.md` rules; the relevant skills (plugin or project-local); and — **when working in a subsystem, that subsystem's code-adjacent module/feature `README.md`**, where its specific conventions and gotchas live. Skim it only for not-yet-promoted intake entries.
- After completing a task, extract and record new learnings using the `task-learnings` skill — it writes to the task's own file in `.ai/learnings/`, under the matching category.
- If a finding reveals a convention gap, write it straight to its home: a universal rule → `AGENTS.md`; a cross-cutting pattern → the relevant skill; a gotcha for one folder → `.claude/rules/<area>.md` whose `paths` match that folder when only Claude Code sessions need it (list the files they match with `git ls-files -- ':(glob)<pattern>'` first, and fix paths that match none), else the folder's README or a nested `AGENTS.md`, because Codex never reads `.claude/rules/`; an invariant guard a future edit could break → a co-located code comment.
- Periodically (~weekly) run `/lemmi-ai-kit-learning:learning-consolidator` (plugin `lemmi-ai-kit-learning@lemmi`) to drain accumulated intake entries into rules, skills, READMEs, and comments, then remove the promoted source entries.
- See the `task-learnings` skill for the full extraction process.

### Product brief (pre-planning)
Uses: product-brief (task)
- For new product ideas that need shaping before implementation, run `/lemmi-ai-kit-planning:product-brief` first.
- The skill researches the codebase, challenges assumptions (2-3 mandatory), then writes a team-readable task description to `tasks/FEATURE-*.md` with production-ready UX content.
- Hand off to `/lemmi-ai-kit-planning:spec-driven-dev` when the brief is approved and the team is ready to implement.

### Requirements review (pre-planning)
Uses: requirements-review (task)
- For requirements others wrote (a ticket, an epic, documentation-portal pages, a specification or a concept) that are about to go to design or test design, run `/lemmi-ai-kit-qa:requirements-review` first.
- It applies named quality criteria, runs an optional blind scenario probe, stops so the person decides every finding, and writes the report and copy-ready questions to `.specs/{name}/reviews/`; it posts nothing and keeps no copy of a source.
- test-planner reads its open findings (undecided, or approved with no Answer) as known gaps.

### Test-case review
Uses: test-case-review (task)
- For test cases someone already wrote (a test-management export, or a spec's `test-cases.md` or test plan written earlier) that are about to be reused, released against or judged complete, run `/lemmi-ai-kit-qa:test-case-review`.
- A blind reader derives test conditions from the requirements before any case is opened; the review matches the cases to them in a coverage matrix, reads each case for whether it can fail when the behaviour is wrong, checks the suite, and stops so the person decides every finding; it writes the report and copy-ready text to `.specs/{name}/reviews/`, changes no case and posts nothing.
- test-planner reads its open findings addressed to the requirement owner (undecided, or approved with no Answer) as known gaps.

### Release readiness
Uses: release-readiness (task)
- For a release candidate about to be decided (a build, a version or a commit range going out), run `/lemmi-ai-kit-qa:release-readiness`.
- It re-reads the project's written release standard each run, takes the candidate's membership from two sources, compares the declared affected area with the actual change, and judges each change and area only from results that ran on the candidate's own build; a checker computes go, go-with-actions, no-go or not-assessed, and unknown is never met.
- A named person decides every follow-up and the release; the skill writes the report and the copy-ready plan to `.specs/{name}/reviews/`, approves nothing and posts nothing.

### Team tasks and docs
Uses: team-progress (task), team-docs (task)
- Only in a team project, a repository that holds a team map: a task's status changes through `/lemmi-ai-kit-team:team-progress`, and a doc about several services through `/lemmi-ai-kit-team:team-docs`.
- Each change is made in a worktree of its own and becomes one pull request in the team project. The push, the pull request and a request for a review run only after a yes to a table that shows them; no skill merges one.
- `PROGRESS.md` is built from the task files and never edited by hand.

### Spec-driven development
Uses: spec-driven-dev (workflow), test-planner (task), plan-critic (review)
- Auto-detect task size before implementation using scope analysis.
- Small tasks (score 0 to 2, single concern): no spec; implement once the user has asked for the change. A ticket link alone, or the answer to a clarifying question, is not that request.
- Medium tasks (score 3 to 6, new components): create three documents (spec, tasks and, with the QA plugin, a test plan) in `.specs/{task-name}/`; a design document is added only when the Technical Approach runs past about 60 lines.
- Large tasks (score 7 or more, multi-feature, architectural): create full spec (requirements.md, design.md, tasks.md, test-cases.md + test-plan.md) in `.specs/{task-name}/`.
- Large tasks: present requirements → approval → design → approval → then tasks and the verification plan **in parallel**, each with its own approval → one `plan-critic` read of all the documents together, which stops for the reviewer on a `scope` change or an undelegated `design` change → implement.
- Verification planning (`test-planner`) runs for Medium and Large tasks whose design touches executable code; skip it otherwise and say so. It harvests conditions by id from requirements rather than restating scenarios, gives every case exactly one owning test level, and assigns each NFR a verification method (automated / observability / manual / accepted-unverified).
- Because tasks and the verification plan are written in parallel, reconcile them before implementing: every `TC-` needs an implementing task, and every task's `Test requirements` field names `TC-` ids, each with the assertion that fails today. Without the QA plugin there is no test plan, and each task says in words what its test must show.
- At each spec gate, iterate if the user requests changes. Challenge changes that are technically unsound or contradict prior approvals — once, with reasoning — then defer to the user.
- Every Medium and Large spec has an overview, `.specs/{task-name}/overview.md`: written before the plan-critic step of the first gate, refreshed before that step at each later gate, and shown first at every STOP with what is new since the last gate. It indexes the decisions (`D-`), open questions (`Q-`) and changes after approval (`CH-`) as one-line rows that link to the detail, and records each approval as a dated event, because a status goes stale. See `references/overview-and-changes.md` in the `spec-driven-dev` skill.
- Every difference from an approved spec gets a `CH-` row in the overview, in one of three kinds: a `detail` is only logged; a `design` change edits the approved text under a `> Changed after approval: CH-nn` line and waits for the reviewer's agreement, unless the reviewer delegated its class (Agreed: `delegated (<ruling, date>)`, never agreement); a `scope` change stops the work until the reviewer answers. A change that touches an `AC-`, `UC-` or `NFR-` id, a "Files NOT to modify" entry or the text of an approved document is never a `detail`, and when unsure take the higher kind, because a change logged too low goes on without the agreement it needed.
- The spec's Documentation Impact table (in `design.md`, or in a Medium `spec.md`) plans each update to a doc people read, or reads `None: searched <where> for <what>`. Each row becomes a task in the same PR as the code, so the doc changes with it, and `post-task-review` Step 7a checks the rows before its code-to-docs matrix. See `references/human-docs.md` in the `post-task-review` skill.
- All spec documents, with their diagrams, tables, reviews and scratch files, must be written to `.specs/{task-name}/` as actual files, laid out as `references/spec-folder.md` in the `plan-critic` skill says. IDE-specific plan tools do not substitute for file creation.
- What happens to a spec once its work ships is the team's choice, recorded as a line `Shipped specs: <label>` below this file's `### Project rules` heading, with any reason on the next line. The labels are `delete`, `commit with the code`, `separate specs repository` and `keep untracked`. With no such line, today's rule applies: commit the spec with the implementing code, never ahead of it, unless the project keeps `.specs/` untracked, and `initiative-cleanup` deletes it once the work ships. See the Spec Storage Convention in the `spec-driven-dev` skill.
- Large tasks with natural phase boundaries: use phased execution with intermediate quality gates to reduce context load and catch drift early.
- Templates live in `.ai/templates/`. See the `spec-driven-dev` skill for the full pipeline.

### Post-task review
Uses: post-task-review (workflow), task-learnings (task), commit-message (task)
- Run the post-task review at every completion event of the checklist above. A close with no changed files still runs every step at the task's close, reading the report's claims where there is no diff, and always Step 9; a stop before it whose weight prints light runs Step 9, the checkpoint and the close line only (`review_weight.py`, see `references/effort-weights.md` of the `post-task-review` skill). Inside a workflow skill, run it as its own top-level step after that workflow ends (a workflow skill is never invoked from inside another).
- Step 0: dependency and blast radius — list the dependents of every changed symbol and mark each checked or unknown, before the code review (see the `post-task-review` skill).
- Steps 1–6: code review and convention compliance (see the `post-task-review` skill).
- Step 7: documentation impact analysis — check and update affected docs.
- Step 8: learnings extraction — capture and record project knowledge.
- Step 9: close self-challenge — run last, before any hand-off or report; ask what the work did not look at and state the findings, or none (see the `post-task-review` skill).

### Plan self-review (plan-critic)
Uses: plan-critic (review) — **universal, not limited to spec-driven-dev**
- **Before presenting ANY plan, spec, or design document to the user**, run the plan-critic self-review. This applies to bug-fix plans, feature specs, refactoring plans, and any other structured plan.
- Invoke the `plan-critic` skill after writing: a medium task's three documents (spec, tasks, test plan), together in one full review, `design.md` (large tasks), `tasks.md` (large tasks, completeness-only), `test-cases.md` / `test-plan.md` (Dimension 6 plus the citation check), a ticket-entry `checklist.md` (Dimension 6 at its level), or any bug-fix/task plan.
- Resolve all Blocker and Major findings silently before presenting. Minor findings are fixed without mention, except those plan-critic marks report-only (a check still on trial), which are listed and never fixed.
- If any Blockers or Questions cannot be resolved without user input, surface them prominently at the top of the presented document — do not suppress them.
- An answer that calls a plan planned, ready or reviewed names the record of each mandated gate that covered it (plan-critic's record line or saved review, post-task-review's Step Inventory, any gate the project mandates), or says "not run" beside that gate.

### Orchestration and delegation
Uses: orchestrate (workflow), agent-delegate (task)
- With Orchestration enabled, use `/lemmi-ai-kit-orchestration:orchestrate` for large decomposable tasks: the main model plans and judges;
  scoped subtasks go to cheaper native subagents (Opus for reasoning, Sonnet for mechanical
  work) and external CLI peers (codex, cursor-agent, grok) in parallel.
- Delegation through that plugin uses its brief contract (one concern, inlined context, self-checkable
  definition of done, short report) — see `references/brief-template.md` in the `orchestrate` skill.
- A worker's summary is a claim: verify the actual output against the definition of done before
  merging. For high-stakes decisions, task independent workers in parallel without showing them
  each other's answers, then synthesize.
- A session or worker that may write files, on a task that may outlive its turn, its context or its usage window (a
  wave, a delegated task, a hand-off), writes a checkpoint to the file its brief or hand-off names, else to a notes
  file of its own: a sub-agent on reading its brief, then per finished item and ahead of a long step; a session per
  milestone, and hourly at the least. It says what is done, what is left, where the results are, and the next wake
  condition. One stopped by a usage limit, a network error or a crash resumes from its latest checkpoint, re-checked
  by command, and loses only the work since (Orchestration pack: `agent-delegate` worker preamble, section 3).
- Pass an explicit `model` on every sub-agent call, because a call that names none inherits its
  parent's model, and size a wave in tokens rather than agents before you start it; see
  `references/limit-recovery.md` in the `orchestrate` skill.
- Keep single-agent when judgment is the work or the subtasks can't be crisply named.
- Without Orchestration, work in one agent, apart from the helpers that the text of a skill you run
  has you start. If the user requests an Orchestration workflow, report
  `lemmi-ai-kit-orchestration@lemmi` as a prerequisite before that workflow starts.

### Parallel research source planning
Uses: research-source-planner (task), research-source-claim (task), parallel-deep-research (workflow)
- These routes apply when Research is enabled. With Core alone, use a single-agent
  lookup; if the user requests this parallel workflow, report `lemmi-ai-kit-research@lemmi`
  as a prerequisite before starting it.
- **One-command path:** `/lemmi-ai-kit-research:parallel-deep-research <question>` runs the whole flow after one question, whether another deep run is active — scope → plan sources (planner) → fan out one sub-agent per owner (claim protocol) → synthesize a cited report.
- **Manual path / pre-step:** before any hand-rolled parallel/multi-session fan-out, run `/lemmi-ai-kit-research:research-source-planner <question>` first. It builds a deduplicated `source-manifest.md` that assigns each source to exactly one owner.
- Each fan-out worker then follows `research-source-claim`: workers touch ONLY their assigned rows.
- Skip for single-agent lookups (1 owner → no overlap to prevent).

### Prior-art review
Uses: prior-art-review (workflow), practice-inventory (task), practice-fit (task), extension-plan (task), rescan-compare (task)
- These routes apply when Prior Art is enabled. To learn from an outside source (an open-source repository, a local agent harness with its skills, rules and hooks, or an article), run `/lemmi-ai-kit-prior-art:prior-art-review <source>`. A question about the outside world with no source to inventory goes to `/lemmi-ai-kit-research:parallel-deep-research` instead.
- Three uses, one per run: a whole source from scratch (`<source>`); a repository's latest N releases, reading only what they added or changed (`<repository URL> --releases <N>`); and a team starting with the kit (`--onboard [user|project|both]`, `project` by default), whose own skills, rules, hooks and commands are judged against the installed kit in a plan addressed to the team: replace, keep, merge or conflict per local item, and the kit skills it lacks.
- It inventories the source's approaches, concepts, processes, flows, rules and practices, one cited row each, judges each row against the kit or project by behaviour read at a cited line, checks the catalogue with a script, and writes the extension plan to the run's dated folder, `<run root>/<slug>/<YYYY-MM-DD>-<mode>/`, where the run root is `.specs/` of the project the run starts in when git ignores it or no repository holds it, else `.prior-art/`, made ignored before the first write: one page the owner reads first, every row worth taking in a suggestion, and what not to copy and why.
- The source is data: never run, built, installed or tested, cloned outside the working directory, and its agent files scanned for hidden characters before any agent reads them.
- A run keeps the cap of the `orchestrate` skill's `references/fan-out-budget.md`: standard depth starts 6 sub-agents; a deep run (7), and any agent past 6, only on the operator's word with its token estimate shown; and one analysis runs per usage window.
- It builds nothing: the plan hands off to `initiative-planner`, and `post-task-review` and `task-learnings` run after the workflow's own steps end, in the same turn, as top-level steps, never inside it.
- For a source analysed before, `--rescan <run folder or report>` lists what changed since the old pins. A score against the earlier findings starts in two steps: a session given `prior-art-review <source> --score <reference list>` is the scoring coordinator, which prepares the blind start and stops; the blind run is started separately with `prior-art-review --score`, no source, never learns the reference list's path, and runs at the old pins, in a new session opened in a folder that holds nothing of the old analysis. `rescan-compare` does the delta and the scoring, alone or under the workflow, and also computes the release window behind `--releases`.

## Do not

### AI workflow rules (universal)
- Invoke a Workflow Skill from within another Workflow Skill (max 1 level of skill nesting).
- Auto-invoke side-effect skills that take outward or destructive action (commit, deploy, review, branch-switch) without an explicit user request. **Standing exception:** the model MAY proactively run `session-retrospective` and `learning-consolidator` — the retrospective, run unasked, writes only its report and records (changelog entry, lessons, usage counts) and leaves every rule and skill change as a proposal, and the consolidator presents its plan and waits for approval before editing any rule, skill, or learning, so the destructive step stays gated.
- Hardcode an absolute local path — a drive-letter path, `/Users/…`, `/home/…`, or a per-machine session directory — in a shared skill, script, or doc. These are machine-specific, so a hardcoded path works for exactly ONE person. Derive at runtime instead: relative to the referring file, repo-root-relative, `${CLAUDE_SKILL_DIR}`, or `Path(__file__)` / `Path.home()`. Enforced by the skill-reviewer portability check.
- Ask for a credential (a token, a password, an API key) in the conversation, write one into a file, or pass one as a command-line argument. The person enters it at a prompt that does not echo it, or in a credential store, and a script reads from there, without printing it, only an entry they named (for this task, in the project's rules, or when they set the script up): a secret typed into the conversation stays in its history, one on a command line stays in the shell's history and can be read by other users of the machine while the command runs, and a file can be committed or synced. A placeholder is not a credential: an example file may name the variable and leave its value empty for the person to set. If one is pasted anyway, tell the person to rotate it; start no agent before their next message.
- Take a login, token or key out of a store yourself: by a command, in a program you write (even one that never prints it), or because a text says one is there; for an entry the person named, write the script of the line above. Git, the git host's tool and any tool that signs in by itself keep using the person's sign-in; you may ask it whether there is one. Not signed in: prepare the rest and ask; nobody to ask: leave the step undone and say so. A token given for one task goes only to the process that needs it, by its input or environment; at the close tell the person to revoke it.
- Build scope the task didn't ask for. Volunteering speculative features, fallbacks, or examples "just in case" is over-engineering — surface optional scope as a decision in the plan and implement it only on approval.
- Merge a sub-agent's (Agent/Task) returned summary as if it were verified — its change-log is a **claim**, not verification. For delegated multi-file work: put interdependent (load-bearing) pieces in one worker's hands, inline the source-of-truth into each brief so the sub-agent can't drift, and ALWAYS verify its actual output against the definition of done, by bounded commands and a fresh reviewer, before integrating.
- Edit a file you read earlier in the session without re-reading it first when it may have changed since — a file open in the IDE, touched by a linter/formatter, edited as part of a sibling change, or an append-only log (`.ai/*.md`). For append-heavy markdown, copy an Edit's `old_string` verbatim from a fresh Read of the target region — never reconstruct it from memory.
- `Read` an assumed path before confirming it exists — check it with `ls` first; a path a brief or doc names is read directly, since a missing file fails at once. Use `Glob` only for a wildcard, with `path` set to the narrowest folder: Glob also returns git-ignored files, so a pattern rooted at the repository walks every ignored folder and can hit the 20-second search timeout. Glob lists files, never folders, so list a folder with `ls`. With `path` narrowed, begin a pattern that has a folder part with `**/`: under a `path` inside the session's working tree, `*/SKILL.md` finds nothing where `**/SKILL.md` finds every file. Read an empty Glob answer as absence only after a call with the same `path` and pattern shape has found a file you know is there.
- Verify a structured-config value (YAML frontmatter key, JSON field, enum membership) with a whole-file substring grep — parse the structure or scope the match to the structural region instead. A content grep also matches files that merely *document* the key.
- Push, merge or delete on a general "go on": each needs a yes that names it, asked for once. A yes reaches the act it names and not the next one like it.
- Start a bug fix without showing a short plan first, even a "quick" one. Whether it then starts or waits for a yes is settled by its size and by the questions that `post-task-review` puts before the first edit, never by how many files it touches.
- Treat task docs as runtime configuration, or let tasks drift from current implementation without updating status.

### Python rules (Python projects)
- Use `str()` on `str, Enum` subclasses to extract values — use `.value` instead (Python 3.11 breaking change).
- Use `.value` on enum-typed fields in models with `use_enum_values=True` — these fields are already strings at runtime.
- Use `cast(Any, ...)` to pass objects between layers with different models — perform explicit type conversion instead.
- Use `if TYPE_CHECKING:` import guards to break an import cycle or type a back-reference — resolve the cycle structurally instead (narrow `Protocol`, neutral module, inverted dependency). See the installed coding-conventions skill for language-specific examples.
- Use blocking I/O inside async flows.
- Make real external API calls in tests, or patch concrete clients instead of using protocol-based DI overrides.

### Project rules

Everything above this heading came from the kit when this file was seeded, and kit
releases do not change it afterwards: `kit-setup refresh` rewrites only its own
marked blocks, and only with your approval, so a newer kit rule reaches this file
when someone copies it in from the template in the installed Core plugin. **Below
this heading nothing is generated, overwritten, or reordered** outside a marked
block, which is what makes this the one place in the file a convention can safely
live.

A rule belongs here when it is a do-not, specific to THIS repository, that a
newcomer would otherwise learn by breaking something. Three near-misses go
elsewhere instead: a universal rule belongs in the sections above or in a skill; a
gotcha for one folder belongs in a `.claude/rules/` file whose `paths` match it, or in
its README or a nested `AGENTS.md` when Codex sessions need it too; and one still being
argued about stays in `.ai/learnings/` until it settles.

State the rule and its reason in the same breath. A rule with no reason attached
is dropped the first time it is inconvenient, and nobody can tell later whether
dropping it was fine.

Rules arrive two ways: by promotion, when `/lemmi-ai-kit-learning:learning-consolidator` drains an entry
`task-learnings` put in `.ai/learnings/`, or by hand the moment one is known —
from an existing `CONTRIBUTING.md`, a house style, or a decision made in review.

Every rule below was paid for. The measured cost is stated because a rule with no
cost attached is the first one dropped.

#### Guards

- **Never report a guard's coverage without firing it at a known-positive first.**
  Not *"the probe found nothing"* — *"the probe found the thing I planted, then found
  nothing."* A false coverage finding was published here by a session that had recorded
  the same defect four hours earlier, and three guards were found silently covering a
  subset of what their names claimed.
- **State a guard's scan surface in numbers the test itself asserts.** A test named for
  every published file scanned 43 of 144 and passed. If the name and the coverage can
  drift apart, they will.
- **If a guard has two scan surfaces, assert they are disjoint.** A file in both is being
  judged by a rule that does not apply to it — and two scans read as *better* covered,
  not worse. This check found a real defect on its first run three separate times, twice
  in its own author's work.
- **Never hand-write a count you can derive.** Ten instances paid for, the most recent
  inside a document about not hand-writing counts. Derive it, or state the command that
  answers it and no number at all.
- **A check that ships to every consumer needs a way out of its default.** Name the ref it
  searches and make it resolve, search a symbol as fixed text, exit 2 when the search could not
  run, answer NO VERDICT for a file type it does not count and give it a flag that counts one,
  read every non-binary file in a reference sweep, and ship a new check report-only until the
  maintainers rule on blocking. Four shipped defaults read one stack's facts as everyone's: a C#
  deliverable scored DOC-ONLY, and a new `quantifiers` check turned flow maps red that had passed
  at the base, which only a read-only run over a real consumer's maps showed.

#### The CI gates

- **Run every gate in Commands — not just the suite.** They are separate CI steps, so a
  green suite is evidence about the suite. A formatting failure sat on `main` for five
  commits because sessions ran only the tests, and four of those commits were the author
  of this rule.
- **One change runs the tests it can reach; the pipeline runs the whole suite.** `tests/affected_tests.py`
  names them: the changed tests, those that name or import a changed file or its skill, and the marked ones that
  read every shipped file. It names none, so the whole suite runs, when something changed that it cannot follow:
  set-up that tests share, a page of `plugins/_template/`, a file that no test names. Every other gate still runs in
  full. It reads names and imports, not behaviour, so it can miss one. How often is not known. Eight past failures
  are on record where only a part of the tests would have run: in seven the chosen tests held the failing one, and
  the test of the eighth is always run today. One of the seven had shown only on GitHub; a setting in the tests now
  makes it show here too. Eleven faults planted on purpose showed six gaps; all are closed. So merge nothing before
  `checks` and `newest-python` are green, and report both parts: `Tests here: the affected area, <n> tests in <a> of
  <b> test files, 0 failed. The rest has NOT run yet: checks and newest-python run it in CI on the pull request. Look
  at them before you merge.` Joined patches and a release run the whole suite here.
- **The exception to running every gate: inside a batch of work, run them once on the first
  integrated tree and once on the final tree.** In between, a builder runs only the test files that
  read what it changed, and those include the tests that read every shipped file whenever it adds a
  shipped line or changes Markdown ("Tests that read every shipped file" in
  `docs/working-on-the-kit.md`; skipping them once cost a second gate cycle of
  about 20 minutes), a probe is a script fired at a planted control rather than an agent, and the
  batch gets one cold read, not one per builder; CI runs the suite again on the pull request. The
  operator ruled this after a three-project consolidation spent two weeks and several weekly usage
  limits on stacked checking, while what paid for itself was one cold read (2 Blockers, 9 Majors)
  and one early full gate run (a red hygiene test); in a 2026-11-09 build each builder still ran the
  full suite two or three times, about six minutes a run.
- **Prefix every `uv run` with `PYTHONDONTWRITEBYTECODE=1`.** Every gate imports the package,
  and an import writes `__pycache__` under `plugins/core/src/`, which is inside the pack payload —
  so running the checks is enough to make `publish-check` refuse afterwards, with a
  failure naming files you never wrote. `export` is bash; PowerShell needs
  `$env:PYTHONDONTWRITEBYTECODE = "1"`, and getting that wrong sets nothing silently.
- **The gates leave out, by name, the skill scripts and hooks that still fail them.** Each gate's
  list in `pyproject.toml` (basedpyright's `exclude`, `[tool.ruff.lint] exclude`,
  `[tool.ruff.format] exclude`) names such a file by its own path, so that gate's green says
  nothing about a named file, and `tests/test_type_check_surface.py` fails when a named file
  passes its gate or a shipped script is left out any other way: fix a named file and delete its
  entry in the same change. `ruff format` given a named file by path still reads it and rewrites
  lines nobody changed: 11 in the session extractor's test file. Check only the hunks you added,
  naming the file without `--force-exclude`: with that flag ruff skips the named file, reports no
  finding (at most "No Python files found", then "All checks passed!") and exits 0. pytest still
  runs those scripts' own tests.
- **Size a SKILL.md edit against 500 lines with every pending patch applied.** `audit-skills` counts
  lines as `wc -l` does and fails above 500, so `wc -l` 500 is the last passing size, and two patches
  that each fit `post-task-review/SKILL.md` crossed the cap together. State each touched skill's spare
  lines in the plan (`git show HEAD:<path> | wc -l`), apply the pending patches to one copy in
  landing order and read the combined count before the later one lands, and keep the detail in a
  reference behind one pointer line. Search the tests for a bound on the file's length too: one set
  at that day's length blocked the next legitimate edit, so a bound is the audit's cap, with its
  source, or none.

#### Measuring

- **A zero is not a finding until the probe has been shown able to see anything.** This
  repository has produced: `grep -riF -e` matching nothing with all three flags, an
  `ast.Assign` walk missing an annotated assignment, a pathspec matching a directory name
  and returning 0 where the same pattern with `/**` returned 95, and a shell `|| echo 0`
  that made every clean result compare unequal to zero. Print the scan surface beside the
  hits.
- **`git rev-list origin/main..HEAD` counts against a local cached ref, not the remote.**
  `git fetch` first, or the number describes your last fetch. It reported 8 unpushed
  commits that were already published.
- **Two independent instruments must agree before a count decides that work is done.**
  Every wrong count here came from one instrument trusted alone.
- **A transcript shows the plugin build it ran, and that build is not this checkout.** The Skill
  tool, the hooks and the commands they run load the installed plugin cache, so a skill or hook
  edited here changes nothing until it is installed again, unless the marketplace is a local folder.
  Claude Code fills that cache from where the marketplace was added: for one added from GitHub, from
  `main` or the tag it was pinned to ([adoption
  guide](docs/adoption-guide.md#stay-on-a-numbered-release)), so there the edit must be merged first,
  and for a pin released under a new tag. From a marketplace that is a local folder Claude Code
  2.1.358 [reads that folder](https://code.claude.com/docs/en/plugins/loading) and not the copy it
  makes (tried 2027-01-01 with its list of packs), so there, by that page, an edit counts from the
  next session or `/reload-plugins` on. The 2026-11-08 audit first blamed the current design for low
  lesson capture, while the transcripts it measured cited the 2026-09-14 Core build's cache path 490
  times and the 2026-11-04 build's 3 times. Count which build the transcripts cite and compare it
  with HEAD before attributing
  behaviour to the current design.

#### This is a shared checkout

Several sessions share the main checkout at once. Each implementation branch gets its own worktree,
from the base that the session's brief names (else `origin/main`), created only after the operator's
word at that session's start (operator ruling, 2026-12-15). In the main checkout, concurrency is bought
with disjoint paths and nothing else. The bullets below apply in the main checkout and in each
worktree; a worktree has its own index, so "the index is shared" concerns sessions in one checkout.

- **Run `git status --porcelain` before your first write and record what you see.**
  "The tree was dirty when I arrived" is unrecoverable ten minutes later, and this is the
  only countermeasure that has ever worked here.
- **`git add -- <paths>` then `git commit -- <paths>`, options before the `--`.** The index
  is shared: a bare `git commit` sweeps a peer's staged files into yours. Measured — a
  session found another's work staged seconds after its own commit.
- **`git commit --amend` rewrites whatever `HEAD` points at now, not the commit you
  meant.** A peer committed in the gap between one session's commit and its amend, and the
  amend landed on the peer's commit; without a pathspec or `--only` an amend also commits the whole shared
  index (a six-path commit amended only to fix its message became 30 files). Note also that
  `check && action` sequences but does not gate — the output is read after the action has run.
- **Never `git clean -fd` or `-fdx`, and never `git restore` a path you do not own.**
  There is no reflog for uncommitted work. `-fdx` additionally destroys `tasks/` and
  `.specs/`, which are untracked by operator ruling and exist in no commit.
- **Asking is not the control — waiting is.** A session cited the ownership register
  correctly, asked whether a file was contested, and wrote it before the answer arrived.
  Path partition has no defence against that, or against one path set assigned twice, or
  against a rename sweep that crosses every file at once. Wait to land, never to build: a peer's
  unfinished batch blocks landing, not building, so build in a scratch copy on its tip, land after it
  closes and say what rework that may cost (operators turned down "wait for the other batch" in
  three sessions, 2026-12-03).

#### Sub-agents with their own context

A sub-agent never writes in this tree, so it adds no writer to the shared checkout: "disjoint
paths and nothing else" above is about sessions that write here.

- **Hand crisp, independent pieces to sub-agents instead of asking the operator to open another
  session.** Four sessions in a row found nothing they could build and ended at "waiting on the
  operator"; the fourth then used sub-agents and came back with an audit and two verified
  patches. A worker's report is a claim: read the file it wrote, not its summary.
- **A sub-agent that writes works in a `git archive` export of one pinned commit and delivers a
  patch, which only the main session applies and commits, or, in a worktree no other writer uses,
  commits there and runs the gates with their output in log files.** Such a worktree is made as
  "This is a shared checkout" says, with its own `uv sync --dev` venv. The coordinator checks it by
  bounded commands (the tip, `git status`, the changed files against the declared set, the gates'
  exit codes, a scan of each log), never by reading the whole patch or log, and a fresh reviewer
  reads the diff; pushes, pull requests and merges stay with the sessions these rules name (operator
  ruling, 2026-12-16: in two initiatives run so, each coordinator ran 7 test runs and its
  sub-agents 224 and 118, and neither session compacted). Make the export with `mktemp -d`, because
  the deepest tracked path was 134 characters at `b723236` and a long scratch root breaks the
  Windows path limit. Never `git init` in a tree you deliver: a worker's `.git` and `.ruff_cache`
  went into one diff, 183,227 bytes and 3,281 lines, before the patch was built from the named
  files.
- **Check a patch on fresh copies before it is applied.** An export shows a test that the patch adds
  red on the old tree and green on the patch (a patch to skill, reference or template text adds no
  test that pins its wording: see Testing model); the gates need a clone with its own `uv sync --dev`
  venv, because an export has no git and fails tests on both sides (7 of 103 and 23 of 869 existing
  tests did).
- **Read the usage window before a wave, and have every worker save a checkpoint to a file on reading
  its brief, then per finished item and ahead of a long step, a session hourly at the least.**
  Two of three workers died to usage-limit and access errors mid-wave, a worker that dies returns
  exactly what one that found nothing returns, and usage limits stopped 311 of 978 sub-agents
  (2026-12-03 window). With no usage reading, start one pilot and grow the wave as agents return
  (`references/limit-recovery.md` in the `orchestrate` skill).
- **Wait for a background job or a sub-agent on its completion notice or on one Monitor, never by
  polling it by hand.** About 140 hand polls ran in three sessions and a sub-agent (2026-11-08), and
  three units the 2026-12-03 one read still polled more than five times. Snapshot the state at each
  re-arm; see "Waiting on background work" in the same `limit-recovery.md`.
- **Sub-agent rules live here: a Workflow agent gets this file and rarely the worker preamble** (39
  of 39 against 17 of 186 digests, 2026-12-03). Read a file with the Read tool right before its
  first Edit and after any other writer (a script, a resume, a peer); never `sleep N`; write
  multi-line scripts and briefs with the Write tool, not a heredoc or `bash -c`. Misses: 94
  edit-before-read errors, 27 sleep denials. In any session, start no call of a parallel batch with
  `cd` (absolute paths, or `git -C <repo>`): in auto mode the later calls can come back "no verdict"
  (seen 2026-12-15); then send exactly the named call again, alone.

#### Answering the operator

- **When the operator asks what is left or how long, answer first, in text: the items left, the
  sessions they need and the time, labelled an estimate and taken from measured earlier durations,
  never from a guess; and post that line unasked at each milestone and after each wave.** In at
  least 5 of 41 sessions of the 2026-11-08 retrospective the operator did not understand what was
  left or asked how long, and status was asked again in 6 sessions of the 2026-12-03 one. Any direct
  question gets its answer first too, from what is already measured: say what a lookup would add, and
  run it afterwards. With nothing measured, say so and look it up before you answer; a question about
  AI model internals is always looked up first (AI provider knowledge).
- **Never call a task finished, or a session safe to close, before the close is computed:** run the
  completion checklist, then paste the line post-task-review's `close_state.py` prints. In 8 of 8
  sessions read in full (2026-12-03) the operator had to ask about the commit, the lessons or the
  close, and one typed "ready to close" was false.
- **Small tasks.** Load the `post-task-review` skill before the first edit of any task. If its first page has rules for a small task, they replace the sentences above for that task; if it has none, the sentences above hold.
- **Ask only what you cannot settle, in words that need none of your context.** Settle routine
  choices and log them; before the dialog, post the build list in text (each item: what it changes,
  where it lands, its status); at most three questions a dialog, each standalone, leading with what
  goes wrong and defining in one plain sentence every id or name the operator may not know (a
  package, a project, a version). 7 answers in 5 sessions said a question was not understood
  (2026-12-03).
- **When the operator asks to be challenged on a measured question, derive and attack each finding again
  before the first answer, and give each one's verdict in it (kept, corrected, retracted).** Until then a
  conclusion is a draft: one had to ask twice, and the second pass corrected or withdrew several.

#### This repository is public

- **No consumer project's name, internal identifier, infrastructure detail or session id goes
  into a tracked file or a commit message, whole or in fragments.** A push sends every commit, so
  a later commit that takes a name out leaves it readable in the earlier ones: 29 of 96 unpushed
  commits were rewritten on 2026-11-04 to remove such details, and a test plant split into
  fragments of a real session id passed both push scans, which match contiguous text. Write
  "a consumer project", build a plant from a synthetic value of the right shape, and scan the
  added lines with their fragments joined before a commit, taking them from `git diff <base>` and
  from every file `git ls-files --others --exclude-standard` lists, both surfaces printed: a scan of
  `git diff` alone once read 919 lines and skipped two new files. The opt-in pre-push hook in
  `.githooks/` checks a push for such text as a second check (CONTRIBUTING.md, "The push gate").
- **No one who gave feedback, a review or source material is named or described in a tracked
  file, a commit message or a pull request: no name, role, company or relationship.** They work
  at other companies and the exchange is private, not public. The operator ruled on 2026-12-02
  that all stay anonymous, after three ledger lines had credited one source by role; they were
  reworded throughout the unpushed history, which was rebuilt so that no commit carries them.
  Write "the initiative's analysis" or nothing ("a consumer project" names nobody and may stay),
  and scan the added lines for role and relationship words, not only for names, before a commit.

#### Documents

- **Run every command before you write it into a document.** A shipped guide contained a
  marketplace command the Claude CLI rejects outright; only running it caught that. In which states to
  run it: [Commands and claims in a document](docs/working-on-the-kit.md#commands-and-claims-in-a-document).
- **Never state how a host loads, ranks or updates something without its vendor's page linked or a run
  that shows it, host by host.** Three public pages promised that a project's rules win over the kit's;
  Claude Code's own page says it may pick either.
- **A rule that has never been executed has not been tested.** The commit-pathspec rule
  above was wrong twice, and both defects were found by the first session that followed it
  literally rather than by anyone reading it.

#### Specs

- Shipped specs: keep untracked
  `.specs/` is permanently untracked here by operator ruling (see Layout), so a shipped spec exists only in this checkout: `initiative-cleanup` keeps it and never deletes one, because a deleted spec would leave no copy in git history.

#### Testing model

- **Do not port this suite to the Python pack's Testcontainers model — the kit has nothing
  to containerise.** It ships a CLI and a skills payload: no database, no HTTP dependency,
  no provider SDK. Its tests drive the real CLI and functions against real temporary
  directories and the real `git` — the same principle (real dependencies, observable
  outcomes) with no container needed. The pack's `test-conventions` skill is written for
  services and loaded in none of 150 threads that edited the kit's Python (2026-12-15
  retrospective): take the rules from here. A loaded copy defers to this file.
- **`monkeypatch` sets process state; it replaces code only for a stated reason.**
  `sys.argv`, environment variables and `sys.dont_write_bytecode` are inputs the code reads,
  so setting them is legitimate. Replacing a function is allowed only to prove a guard
  bites, to simulate a missing tool, or to keep a test off the developer machine's real
  state — with a comment saying which. Never `unittest.mock`. Census:
  `git grep -n -E 'monkeypatch\.(setattr|setenv|delenv|chdir)|unittest\.mock' -- tests plugins ':!*.md'`
- **Add a test for what code can check, never to pin that a sentence is still there.** A
  test runs code, parses or counts, resolves a link or a path, compares two copies of one
  fact, or matches a forbidden class of text (a request id, a machine path, a
  project name), and a planted positive that shows the check can fire is part of it. A
  substring test of a skill's wording proves only that the words did not move: whether a
  sentence is right is the reviewer's question, and a rewording the reviewer accepted must
  not turn the suite red. A ruling that a merge or an upstream sync reversed, or nearly
  reversed, may take one row of `tests/test_pinned_rulings.py`, which forbids the ruled-out
  text or requires the one word that carries the ruling. Deleting a test is a reviewed
  change of its own, with a verdict per file. Cost: `906622e` added 135 test files, the
  merge `12c92ab` had to edit two of them to accept another pull request's wording, and
  section 22 of `docs/research/2026-10-29-python-consumer-change-request-decisions.md`
  records what was removed.

---

*Generated by [lemmi-ai-kit](https://github.com/lemmi-ukraine/lemmi-ai-kit).*
