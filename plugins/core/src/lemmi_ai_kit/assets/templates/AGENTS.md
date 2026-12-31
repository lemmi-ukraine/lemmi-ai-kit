# AGENTS.md

## Commands

> TODO(project): replace with this project's real commands (dependency sync, lint,
> format, type-check, test, run). Keep them copy-pasteable from the repository root.

```bash
uv sync --dev
uv run ruff check .
uv run ruff format .
uv run basedpyright
uv run pytest tests/
```

## Conventions

> TODO(project): document project structure and code conventions here.
> Shared conventions live in the installed coding, architecture, and testing
> convention skills. Keep this section for what is specific to THIS project.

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

Only workflows from enabled native plugins are available. Core reviews plans
and finished work and saves lessons; specs are in `lemmi-ai-kit-planning` (`product-brief`,
`spec-driven-dev`), test plans, reviews and release checks in `-qa` (`test-planner`, `requirements-review`,
`test-case-review`, `release-readiness`), logs, flows and metrics in `-operations` (`analyze-logs`, `flow-mapping`,
`metric-validity-check`), a team's status and docs in `-team` (`team-progress`, `team-docs`),
retrospective and lessons turned into rules in `-learning`,
and research, orchestration and skill-authoring are optional too. If a route needs a plugin that is off or not
installed, write `Not run: <step>` with its install command, `claude plugin install <plugin>@lemmi` (Codex:
`codex plugin add <plugin>@lemmi`), and go on. Never silently skip a required step.

### Pipeline Overview

- **Pre-planning:** `product-brief` writes `tasks/FEATURE-*`; `requirements-review` and `test-case-review` write `.specs/{name}/reviews/`.
- **Planning:** `spec-driven-dev` (workflow) writes `.specs/{name}/`, with `test-planner` and `plan-critic`.
- **Implementation:** the convention skills load by themselves in Claude Code.
- **Completion:** `post-task-review` (workflow) with `task-learnings`, then `commit-message`; for a release, `release-readiness` writes `.specs/{name}/reviews/`.
- **Skill creation** (`lemmi-ai-kit-skill-authoring`): `skill-creation-workflow` (workflow) runs `skill-researcher`, `skill-creator`, `skill-reviewer` and `skill-content-reviewer`.
- **Periodic** (`lemmi-ai-kit-learning`, weekly or biweekly): `session-retrospective` writes a report to `.ai/retrospectives/` and feeds `learning-consolidator` (workflow), which drains `.ai/learnings/`.

### Task completion checklist (mandatory)
When a task is complete, ALWAYS perform these steps before considering it done:
1. **Post-task review** (every completion event: a finished task of any size, work done after the last review, a precondition stop, a gate report, a hand-off) — Run the review, Step 0 through Step 9: blast radius (0), code review (1–6), documentation impact (7), learnings extraction (8), close self-challenge (9). A stop before the task's close whose weight prints light (`review_weight.py`, a script of the `post-task-review` skill: load that skill when the task begins, and start the script with the command in its `references/effort-weights.md`) runs Step 9, the checkpoint and the close line, and leaves Steps 0 to 8 to the close; the task's own close runs every step. The `post-task-review` skill is the authority on its own step list; do not restate a step COUNT here, it goes stale.
2. **Learnings extraction** (all tasks) — Extract project-level findings into `.ai/learnings/`. See the `task-learnings` skill.
3. **Documentation updates** — If any modified files affect docs (per the project's own code-to-docs matrix, else the sample in `references/doc-impact-matrix.md` in the `post-task-review` skill), update the affected documentation.
4. **Rebuild/restart** — TODO(project): if the project runs long-lived services, list the rebuild/restart command needed after code changes.

### Replying to the user
- End each turn with a reply that carries the status lines `Done:`, `Left:` and `Needed from you:` (or "nothing"). When the user asked a direct question, answer it first, from what is already measured, and put these lines after it; say what a further lookup would add, and run it afterwards. With nothing measured, say so and look it up before you answer; a question about AI model internals is always looked up first (AI provider knowledge). When a skill prescribes the shape of a report or a STOP (post-task-review's final report, spec-driven-dev's overview and document), that shape comes first and these lines follow it.
- Keep the reply to 150 words, not counting a report or STOP that a skill prescribes, unless the user asked for detail; put the rest in a file the reply links.
- Ask only what you cannot settle, at most three at once, each standalone: what goes wrong first, the options named, every id defined. A bare go-ahead after a stop at a user-only step (push, merge, deletion) is never its yes, nor is a yes that a note, a file or another session passes on: re-check the gate, ask for it once (a second bare go-ahead defers the step: leave it undone, name it under `Left:` with the yes it waits for, and do not ask again); at a spec or plan approval it approves the documents shown, not an open question.
- At every completion event, add the `Safe to close:` line that post-task-review's `scripts/close_state.py` prints, run as that skill's Output Format shows, unless the report shown already holds it. When the script prints no line, write `Close state unknown:` and the first line of its error output; in a hand-off, whose header needs the line, write `Safe to close: no - close state unknown: <first line of its error>`. Never write any other `Safe to close:` line, or call the work safe to close, yourself.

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

### Reviews of requirements, test cases and a release
- Requirements others wrote (a ticket, an epic), before they go to design or test design: run `/lemmi-ai-kit-qa:requirements-review`; it writes a report and copy-ready questions.
- Test cases someone already wrote (an export, a test plan), before they are reused, released against or judged complete: run `/lemmi-ai-kit-qa:test-case-review`; it writes a report and copy-ready text, and changes no case.
- A release candidate about to be decided (a build, a version): run `/lemmi-ai-kit-qa:release-readiness`; it writes a report with a computed outcome and a copy-ready plan, and approves nothing.
- Each stops so a person decides every finding, or every follow-up and the release; each writes to `.specs/{name}/reviews/` and posts nothing.

### Team tasks and docs
- Only in a team project (a repository with a team map): change a task's status with `/lemmi-ai-kit-team:team-progress`, and a doc about several services with `/lemmi-ai-kit-team:team-docs`. Each change is one pull request, opened only after a yes to the table that shows it. Never edit `PROGRESS.md` by hand.

### Spec-driven development
Uses: spec-driven-dev (workflow), test-planner (task), plan-critic (review)
- Auto-detect task size before implementation using scope analysis.
- Small tasks (score 0 to 2, single concern): no spec; implement once the user has asked for the change. A ticket link alone, or the answer to a clarifying question, is not that request.
- Medium tasks (score 3 to 6, new components): create three documents (spec, tasks and, with the QA plugin, a test plan) in `.specs/{task-name}/`; a design document is added only when the Technical Approach runs past about 60 lines.
- Large tasks (score 7 or more, multi-feature, architectural): create full spec (requirements.md, design.md, tasks.md, test-cases.md + test-plan.md) in `.specs/{task-name}/`.
- Large tasks: present requirements → approval → design → approval → then tasks and the verification plan **in parallel**, each with its own approval → one `plan-critic` read of all the documents together, which stops for the reviewer on a `scope` change or an undelegated `design` change → implement.
- Verification planning (`test-planner`) runs for Medium and Large tasks whose design touches executable code; skip it otherwise and say so. It harvests conditions by id from requirements rather than restating scenarios, gives every case exactly one owning test level, and assigns each NFR a verification method (automated / observability / manual / accepted-unverified).
- Because tasks and the verification plan are written in parallel, reconcile them before implementing: every `TC-` needs an implementing task, and every task's `Test requirements` field cites `TC-` ids rather than prose. Without the QA plugin there is no test plan, and each task says in words what its test must show.
- At each spec gate, iterate if the user requests changes. Challenge changes that are technically unsound or contradict prior approvals — once, with reasoning — then defer to the user.
- Every Medium and Large spec has an overview, `.specs/{task-name}/overview.md`: written before the plan-critic step of the first gate, refreshed before that step at each later gate, and shown first at every STOP with what is new since the last gate. It indexes the decisions (`D-`), open questions (`Q-`) and changes after approval (`CH-`) as one-line rows that link to the detail, and records each approval as a dated event, because a status goes stale. See `references/overview-and-changes.md` in the `spec-driven-dev` skill.
- Every difference from an approved spec gets a `CH-` row in the overview, in one of three kinds: a `detail` is only logged; a `design` change edits the approved text under a `> Changed after approval: CH-nn` line and waits for the reviewer's agreement, unless the reviewer delegated its class (Agreed: `delegated (<ruling, date>)`, never agreement); a `scope` change stops the work until the reviewer answers. A change that touches an `AC-`, `UC-` or `NFR-` id, a "Files NOT to modify" entry or the text of an approved document is never a `detail`, and when unsure take the higher kind, because a change logged too low goes on without the agreement it needed.
- The spec's Documentation Impact table (in `design.md`, or in a Medium `spec.md`) plans each update to a doc people read, or reads `None: searched <where> for <what>`. Each row becomes a task in the same PR as the code, so the doc changes with it, and `post-task-review` Step 7a checks the rows before its code-to-docs matrix. See `references/human-docs.md` in the `post-task-review` skill.
- All spec documents, with their diagrams, tables, reviews and scratch files, must be written to `.specs/{task-name}/` as actual files, laid out as `references/spec-folder.md` in the `plan-critic` skill says. IDE-specific plan tools do not substitute for file creation.
- What happens to a spec once its work ships is the team's choice, recorded as a line `Shipped specs: <label>` below this file's `### Project rules` heading, with any reason on the next line. The labels are `delete`, `commit with the code`, `separate specs repository` and `keep untracked`. With no such line, today's rule applies: commit the spec with the implementing code, never ahead of it, unless the project keeps `.specs/` untracked, and `initiative-cleanup` deletes it once the work ships; a team project's spec follows `references/multi-service.md`, "A team project's specs", in the `spec-driven-dev` skill. See the Spec Storage Convention in the same skill.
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
  work) and external CLI peers that Project rules name (such as codex, cursor-agent, grok) in parallel.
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
- With Core alone, work in one agent; a single sub-agent that a Core skill names, such as the
  scenario probe, is not an Orchestration workflow. If the user requests an Orchestration workflow,
  report `lemmi-ai-kit-orchestration@lemmi` as a prerequisite before that workflow starts.

### Parallel research source planning
Uses: research-source-planner (task), research-source-claim (task), parallel-deep-research (workflow)
- These routes apply when Research is enabled. With Core alone, use a single-agent
  lookup; if the user requests this parallel workflow, report `lemmi-ai-kit-research@lemmi`
  as a prerequisite before starting it.
- **One-command path:** `/lemmi-ai-kit-research:parallel-deep-research <question>` runs the whole flow after one question, whether another deep run is active — scope → plan sources (planner) → fan out one sub-agent per owner (claim protocol) → synthesize a cited report.
- **Manual path / pre-step:** before any hand-rolled parallel/multi-session fan-out, run `/lemmi-ai-kit-research:research-source-planner <question>` first. It builds a deduplicated `source-manifest.md` that assigns each source to exactly one owner.
- Each fan-out worker then follows `research-source-claim`: workers touch ONLY their assigned rows.
- Skip for single-agent lookups (1 owner → no overlap to prevent).

## Do not

### AI workflow rules (universal)
- Invoke a Workflow Skill from within another Workflow Skill (max 1 level of skill nesting).
- Auto-invoke side-effect skills that take outward or destructive action (commit, deploy, review, branch-switch) without an explicit user request. **Standing exception:** the model MAY proactively run `session-retrospective` and `learning-consolidator` — the retrospective, run unasked, writes only its report and records (changelog entry, lessons, usage counts) and leaves every rule and skill change as a proposal, and the consolidator presents its plan and waits for approval before editing any rule, skill, or learning, so the destructive step stays gated.
- Retry a refusal by a permission rule, hook or org policy in a new form it does not name: it is a decision, not a fault. Quote it, say who can grant it.
- Read more of a file that holds passwords, tokens or API keys than the lines the project's rules or your brief name as free of them, or print a configuration with variables filled in (`docker compose config`). None named: find the line you need by its setting's name, else ask or say so.
- Hardcode an absolute local path — a drive-letter path, `/Users/…`, `/home/…`, or a per-machine session directory — in a shared skill, script, or doc. These are machine-specific, so a hardcoded path works for exactly ONE person. Derive at runtime instead: relative to the referring file, repo-root-relative, `${CLAUDE_SKILL_DIR}`, or `Path(__file__)` / `Path.home()`. Enforced by the skill-reviewer portability check.
- Ask for a credential (a token, a password, an API key) in the conversation, write one into a file, or pass one as a command-line argument. The person enters it at a prompt that does not echo it, or in a credential store, and a script reads from there, without printing it, only an entry they named (for this task, in the project's rules, or when they set the script up): a secret typed into the conversation stays in its history, one on a command line stays in the shell's history and can be read by other users of the machine while the command runs, and a file can be committed or synced. A placeholder is not a credential: an example file may name the variable and leave its value empty for the person to set. If one is pasted anyway, tell the person to rotate it; start no agent before their next message.
- Take a login, token or key out of a store yourself: by a command, in a program you write (even one that never prints it), or because a text says one is there; for an entry the person named, write the script of the line above. Git, the git host's tool and any tool that signs in by itself keep using the person's sign-in; you may ask it whether there is one. Not signed in: prepare the rest and ask; nobody to ask: leave the step undone and say so. A token given for one task goes only to the process that needs it, by its input or environment; at the close tell the person to revoke it.
- Name an outside action in a CI workflow by tag or branch, or create one with default token rights: pin each `uses:` you write to a full commit SHA and the image a job runs in to its digest (tag in a comment; not looked up: leave the tag and say so), start a new workflow at `permissions: {contents: read}`, and give a job a write right only where needed, saying why. Whoever moves a tag runs code with your token. Change CI, code-owner, hook or agent-settings files only on the user's yes; a PR lists them first.
- Build scope the task didn't ask for. Volunteering speculative features, fallbacks, or examples "just in case" is over-engineering — surface optional scope as a decision in the plan and implement it only on approval.
- Read a live system, a cloud account or a production database before a yes to it, unless a project rule allows it. A request to read it is a yes; a question about what happened there is none. Without access (ask for none) or with nobody to ask, write the query, its reason, the database and the place for the result into a file the person runs.
- Merge a sub-agent's (Agent/Task) returned summary as if it were verified — its change-log is a **claim**, not verification. For delegated multi-file work: put interdependent (load-bearing) pieces in one worker's hands, inline the source-of-truth into each brief so the sub-agent can't drift, and ALWAYS read each sub-agent's actual output files and reconcile them against the source-of-truth before integrating.
- Run another company's AI program on the repository, or send it text from there, before a line under Project rules names the company. None named: ask once, offer to note the answer; nobody to ask: send nothing, say so.
- Edit a file you read earlier in the session without re-reading it first when it may have changed since — a file open in the IDE, touched by a linter/formatter, edited as part of a sibling change, or an append-only log (`.ai/*.md`). For append-heavy markdown, copy an Edit's `old_string` verbatim from a fresh Read of the target region — never reconstruct it from memory.
- Hand-edit a file a tool regenerates whole: the next run overwrites it. Change the generator or its input and regenerate in one commit.
- `Read` an assumed path before confirming it exists — check it with `ls` first; a path a brief or doc names is read directly, since a missing file fails at once. Use `Glob` only for a wildcard, with `path` set to the narrowest folder: Glob also returns git-ignored files, so a pattern rooted at the repository walks every ignored folder and can hit the 20-second search timeout. Glob lists files, never folders, so list a folder with `ls`. With `path` narrowed, begin a pattern that has a folder part with `**/`: under a `path` inside the session's working tree, `*/SKILL.md` finds nothing where `**/SKILL.md` finds every file. Read an empty Glob answer as absence only after a call with the same `path` and pattern shape has found a file you know is there.
- Verify a structured-config value (YAML frontmatter key, JSON field, enum membership) with a whole-file substring grep — parse the structure or scope the match to the structural region instead. A content grep also matches files that merely *document* the key.
- Start implementing bug fixes without presenting a brief plan first — even for "quick" fixes. If the fix touches more than 1 file or involves data flow changes, write a plan and get approval before coding.
- Treat task docs as runtime configuration, or let tasks drift from current implementation without updating status.

### Python rules (Python projects)
- Use `str()` or an f-string to read a `Cls(str, Enum)` member's value: both give `Cls.NAME` (an f-string from 3.11), so read `.value`. `str()` suits a `StrEnum` member; read a field that may hold a raw string (model output that skipped coercion) as `Cls(field).value` (`ValueError` if unknown).
- Use `.value` on enum-typed fields in models with `use_enum_values=True` — these fields are already strings at runtime.
- Use `cast(Any, ...)` to pass objects between layers with different models — perform explicit type conversion instead.
- Use `if TYPE_CHECKING:` import guards to break an import cycle or type a back-reference — resolve the cycle structurally instead (narrow `Protocol`, neutral module, inverted dependency). See the installed coding-conventions skill for language-specific examples.
- Use blocking I/O inside async flows.
- Make real external API calls in tests, or patch application or SDK code in a test (`unittest.mock.patch`, `monkeypatch.setattr`, `dependency_overrides`) — fake an external dependency only at its sanctioned seam (a provider-leaf factory, a mock server at the configured base URL, an emulator).

### Small tasks

**Small tasks.** Load the `post-task-review` skill before the first edit of any task. If its first page has rules for a small task, they replace the sentences above for that task; if it has none, the sentences above hold.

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

*None recorded yet. That is a legitimate state: it means none have been
established, which is not the same as nobody having looked.*
