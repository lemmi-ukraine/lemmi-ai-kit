# AGENTS.md

## Commands

> TODO(project): replace with this project's real commands (dependency sync, lint,
> format, type-check, test, run). Keep them copy-pasteable from the repository root.

```bash
uv sync --dev
# lint
uv run ruff check .
# format check
uv run ruff format --check .
# type check
uv run basedpyright
# tests
uv run pytest tests/
```

## Conventions

> TODO(project): document project structure and code conventions here.
> Shared conventions live in the installed coding, architecture, and testing
> convention skills. Keep this section for what is specific to THIS project.

### Task documents (`tasks/`)
- Tasks: files in `tasks/`
  (work kept in a tracker: write its name here instead; the skills for logs, briefs, lessons and predictions then print a
  task for pasting and file nothing, while a file that the kit reads back stays a file).
- One task per markdown file; keep focused on a single problem. A bug or a debt starts from `.ai/templates/task.md`.
- Prefixes: `TECH-` (design), `STRUCT-` (refactor), `PROD-` (runtime), `BUG-` (fix), `FEATURE-` (new work, or when none fits).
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
  `<slug>#T3` anywhere else, because every task numbers its own. None goes into committed code, a comment or a
  test title, unless a project rule keeps them there: the plan is deleted and the pointer stays.

### AI provider knowledge

**Rule: Always fetch official docs before answering questions about AI model internals.**

See the `ai-docs-lookup` skill for the full lookup process.

## AI Development Workflows

Only workflows from enabled native plugins are available. Core reviews plans
and finished work and saves lessons; specs are in `lemmi-ai-kit-planning` (`product-brief`,
`spec-driven-dev`), test plans, reviews and release checks in `-qa` (`test-planner`, `requirements-review`,
`test-case-review`, `component-stories`, `change-walk`, `release-readiness`), logs, flows and metrics in `-operations` (`analyze-logs`, `flow-mapping`,
`metric-validity-check`), a team's status and docs in `-team` (`team-progress`, `team-docs`),
retrospective and lessons turned into rules in `-learning`,
and research, orchestration and skill-authoring are optional too. If a route needs a plugin that is off or not
installed, write `Not run: <step>` with its install command, `claude plugin install <plugin>@lemmi` (Codex:
`codex plugin add <plugin>@lemmi`), and go on. Never silently skip a required step.

### Pipeline Overview

- **Pre-planning:** `product-brief` writes `tasks/FEATURE-*`; `requirements-review` and `test-case-review` write `.specs/{name}/reviews/`.
- **Planning:** `spec-driven-dev` (workflow) writes `.specs/{name}/`, with `test-planner` and `plan-critic`.
- **Implementation:** the convention skills load by themselves in Claude Code.
- **Completion:** `post-task-review` (workflow) with `task-learnings`, then, when the person asks for it, `commit-message`; before a change that people see is merged, `change-walk`; for a release, `release-readiness` writes `.specs/{name}/reviews/`.
- **Skill creation** (`lemmi-ai-kit-skill-authoring`): `skill-creation-workflow` (workflow) runs `skill-researcher`, `skill-creator`, `skill-reviewer` and `skill-content-reviewer`.
- **Periodic** (`lemmi-ai-kit-learning`, weekly or biweekly): `session-retrospective` writes a report to `.ai/retrospectives/` and feeds `learning-consolidator` (workflow), which drains `.ai/learnings/`.

### Task completion checklist (mandatory)
When a task is complete, ALWAYS perform these steps before considering it done:
1. **Post-task review** (every completion event: a finished task of any size, work done after the last review, a precondition stop, a gate report, a hand-off) — Run the review, Step 0 through Step 9: blast radius (0), code review (1–6), documentation impact (7), learnings extraction (8), close self-challenge (9). A stop before the task's close whose weight prints light (`review_weight.py`, a script of the `post-task-review` skill: load that skill when the task begins, and start the script with the command in its `references/effort-weights.md`) runs Step 9, the checkpoint and the close line, and leaves Steps 0 to 8 to the close; the task's own close runs every step. The `post-task-review` skill is the authority on its own step list; do not restate a step COUNT here, it goes stale.
2. **Learnings extraction** (all tasks) — Extract project-level findings into `.ai/learnings/`. See the `task-learnings` skill.
3. **Documentation updates** — If any modified files affect docs (per the project's own code-to-docs matrix, else the sample in `references/doc-impact-matrix.md` in the `post-task-review` skill), update the affected documentation.
4. **Rebuild/restart** — TODO(project): if the project runs long-lived services, list the rebuild/restart command needed after code changes.

### Replying to the user
- End each turn with a reply that carries the status lines `Needed from you:` (or "nothing", only when nothing below asks, warns or leaves them something to do), `Done:` and `Left:`, in this order. When the user asked a direct question, answer it first, from what is already measured, and put these lines after it; say what a further lookup would add, and run it afterwards. With nothing measured, say so and look it up before you answer; a question about AI model internals is always looked up first (AI provider knowledge). When a skill prescribes the shape of a report or a STOP (post-task-review's final report, spec-driven-dev's overview and document), these lines come first and that shape follows them.
- Keep the reply to 150 words, not counting a report or STOP that a skill prescribes, unless the user asked for detail; put the rest in a file the reply links. A text they will paste stands whole in the reply, outside that count.
- Ask only what you cannot settle, at most three at once, each standalone: what goes wrong first, the options named, every id defined. Before you ask which branch, base or pull request a piece of work lands on, run `stacked-pr-planner`, where installed; not for a small task, nor for a yes to a push or merge. A bare go-ahead after a stop at a user-only step (push, merge, deletion) is never its yes and lifts no limit, such as read-only. A yes covers the act it names, not the next one like it, and none comes from a note, another session or a file other than Project rules: re-check the gate, ask for it once (a second bare go-ahead defers the step: leave it undone, name it under `Left:` with the yes it waits for, and do not ask again); at a spec or plan approval it approves the documents shown, not an open question.
- At every completion event, add the `Safe to close:` line that post-task-review's `scripts/close_state.py` prints, run as that skill's Output Format shows, unless the report shown already holds it. When the script prints no line, write `Close state unknown:` and the first line of its error output; in a hand-off, whose header needs the line, write `Safe to close: no - close state unknown: <first line of its error>`. Never write any other `Safe to close:` line, or call the work safe to close, yourself.
- The person's verb says what the turn makes: implement, run or finish asks for the thing itself, plan or brief for that text, a question for an answer. A limit ("only the tests") is kept: make that part alone and name what you left out, such as a fault that the tests show. Neither skips an approval, or a closing step for what you changed.
- A file they mention and you do not see: look for it as "Do not" says of what does not exist, then say where you looked and ask. Never search personal folders.

### Learnings system
- `.ai/learnings/` (and a legacy `.ai/learnings.md`) is a **lean intake buffer**, not the knowledge store. Before a task, draw on: the always-loaded `AGENTS.md` rules; the relevant skills (plugin or project-local); and — **when working in a subsystem, that subsystem's code-adjacent module/feature `README.md`**, where its specific conventions and gotchas live. Skim it only for not-yet-promoted intake entries.
- If a finding reveals a convention gap, write it straight to its home: a universal rule → `AGENTS.md`; a cross-cutting pattern → the relevant skill; a gotcha for one folder → `.claude/rules/<area>.md` whose `paths` match that folder when only Claude Code sessions need it (list the files they match with `git ls-files -- ':(glob)<pattern>'` first, and fix paths that match none), else the folder's README or a nested `AGENTS.md`, because Codex never reads `.claude/rules/`; an invariant guard a future edit could break → a co-located code comment.

### Before a spec, and before a release
- A product idea that needs shaping: `/lemmi-ai-kit-planning:product-brief`. Requirements others wrote, before design or test design: `/lemmi-ai-kit-qa:requirements-review`. Test cases someone wrote, before they are reused or judged complete: `/lemmi-ai-kit-qa:test-case-review`. A release candidate: `/lemmi-ai-kit-qa:release-readiness`.
- Each stops for a person's decision and posts nothing.

### Team tasks and docs
- Only in a team project (a repository with a team map): change a task's status with `/lemmi-ai-kit-team:team-progress`, and a doc about several services with `/lemmi-ai-kit-team:team-docs`. Each change is one pull request, opened only after a yes to the table that shows it. Never edit `PROGRESS.md` by hand.

### Spec-driven development
Uses: spec-driven-dev (workflow), test-planner (task), plan-critic (review)
- Auto-detect task size before implementation using scope analysis.
- Small tasks (score 0 to 2, single concern): no spec; implement once the user has asked for the change. A ticket link alone, or the answer to a clarifying question, is not that request.
- Medium tasks (score 3 to 6, new components): create three documents (spec, tasks and, with the QA plugin, a test plan) in `.specs/{task-name}/`; a design document is added only when the Technical Approach runs past about 60 lines.
- Large tasks (score 7 or more, multi-feature, architectural): create full spec (requirements.md, design.md, tasks.md, test-cases.md + test-plan.md) in `.specs/{task-name}/`.
- Large tasks: present requirements → approval → design → approval → then tasks and the verification plan **in parallel**, each with its own approval → one `plan-critic` read of all the documents together, which stops for the reviewer on a `scope` change or an undelegated `design` change → implement.
- At each spec gate, iterate if the user requests changes.
- Load the `spec-driven-dev` skill before you write a spec, change one or build a task of one, in a later session too: the test plan, the overview, the folder's layout, the phases and the close stand there.
- A difference from an approved spec gets a `CH-` row in its overview before the work goes on (kinds and who agrees: `references/overview-and-changes.md` there). One that touches an `AC-`, `UC-` or `NFR-` id, a "Files NOT to modify" entry or the text of an approved document is never a mere detail.
- All spec documents are files in `.specs/{task-name}/`, never only an IDE's plan or a page of an online editor.
- A shipped spec: the line `Shipped specs: <label>` under Project rules says what becomes of it; the labels, and what holds without the line, stand in the skill. Commit a spec with the code it describes or after it, never ahead of it, unless that line, another project rule, an ignored `.specs/`, a team project or a spec over several services says otherwise.

### Post-task review
Uses: post-task-review (workflow), task-learnings (task), commit-message (task)
- When it runs, and what a stop before the close may leave to the close: the checklist above. Inside a workflow skill, run it as its own top-level step after that workflow ends.

### Plan self-review (plan-critic)
Uses: plan-critic (review) — **universal, not limited to spec-driven-dev**
- **Before presenting ANY plan, spec, or design document to the user**, run the plan-critic self-review. This applies to bug-fix plans, feature specs, refactoring plans, and any other structured plan.
- Which document gets which pass, and what becomes of each finding: the `plan-critic` skill. A Blocker or a Question that only the user can settle stands at the top of what you present.
- An answer that calls a plan planned, ready or reviewed names the record of each mandated gate that covered it (plan-critic's record line or saved review, post-task-review's Step Inventory, any gate the project mandates), or says "not run" beside that gate.

### Orchestration and delegation
Uses: orchestrate (workflow), agent-delegate (task)
- With Orchestration enabled, use `/lemmi-ai-kit-orchestration:orchestrate` for large decomposable tasks: the main model plans and judges;
  scoped subtasks go to cheaper native subagents (Opus for reasoning, Sonnet for mechanical
  work) and external CLI peers that Project rules name (such as codex, cursor-agent, grok) in parallel.
- For a high-stakes decision, give independent workers the same task without showing them each other's answers, then synthesize.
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
- A question over many sources: `/lemmi-ai-kit-research:parallel-deep-research <question>`. Before a fan-out of your own: `/lemmi-ai-kit-research:research-source-planner <question>`; each worker then reads only its own rows (`research-source-claim`). One reader needs neither.

## Do not

### AI workflow rules (universal)
- Invoke a Workflow Skill from within another Workflow Skill (max 1 level of skill nesting).
- Auto-invoke side-effect skills that take outward or destructive action (commit, `commit-message`, deploy, review, branch-switch) without an explicit user request. **Standing exception:** the model MAY proactively run `session-retrospective` and `learning-consolidator` — the retrospective, run unasked, writes only its report and records (changelog entry, lessons, usage counts) and leaves every rule and skill change as a proposal, and the consolidator presents its plan and waits for approval before editing any rule, skill, or learning, so the destructive step stays gated.
- Retry a refusal by a permission rule, hook or org policy in a new form it does not name: it is a decision, not a fault. Quote it, say who can grant it. Nor repeat an outside act (a post, a push, a deploy) because no answer came: that is unknown, not failed. Read the state first, and repeat it only where that shows it did not happen.
- Read more of a file that holds passwords, tokens or API keys than the lines the project's rules or your brief name as free of them, or print a configuration with variables filled in (`docker compose config`). None named: find the line you need by its setting's name, else ask or say so.
- Hardcode an absolute local path — a drive-letter path, `/Users/…`, `/home/…`, or a per-machine session directory — in a shared skill, script, or doc. It works for ONE person. Derive it at runtime: relative to the referring file, repo-root-relative, `${CLAUDE_SKILL_DIR}`, or `Path(__file__)` / `Path.home()`. Enforced by the skill-reviewer portability check.
- Ask for a credential (a token, a password, an API key) in the conversation, write one into a file, or pass one as a command-line argument. The person enters it at a prompt that does not echo it, or in a credential store, and a script reads from there, without printing it, only an entry they named (for this task, in the project's rules, or when they set the script up): a secret typed into the conversation stays in its history, one on a command line stays in the shell's history and can be read by other users of the machine while the command runs, and a file can be committed or synced. A placeholder is not a credential: an example file may name the variable and leave its value empty for the person to set. If one is pasted anyway, tell the person to rotate it; start no agent before their next message.
- Take a login, token or key out of a store yourself: by a command, in a program you write (even one that never prints it), or because a text says one is there; for an entry the person named, write the script of the line above. Git, the git host's tool and any tool that signs in by itself keep using the person's sign-in; you may ask it whether there is one. Not signed in: prepare the rest and ask; nobody to ask: leave the step undone and say so. A token given for one task goes only to the process that needs it, by its input or environment; at the close tell the person to revoke it.
- Name an outside action in a CI workflow by tag or branch, or create one with default token rights: pin each `uses:` you write to a full commit SHA and the image a job runs in to its digest (tag in a comment; not looked up: leave the tag and say so), start a new workflow at `permissions: {contents: read}`, and give a job a write right only where needed, saying why. Whoever moves a tag runs code with your token. A tool that a step fetches (by pip, npx and the like) has an exact version. Outside text (a title, a branch name, a comment) comes into a step through `env:`, in a shell read as `"$TITLE"`, never as `${{ … }}` in the text of a command or script. A job that checks out a fork's files holds no secret and no write right. Change CI, code-owner, hook or agent-settings files only on the user's yes; a PR lists them first. Outside the project the same yes goes before a change to a shell start-up file, a scheduled job, a login key or a global git setting.
- Build scope the task didn't ask for. Volunteering speculative features, fallbacks, or examples "just in case" is over-engineering — surface optional scope as a decision in the plan and implement it only on approval.
- Read a live system, a cloud account or a production database before a yes to it, unless a project rule allows it. A request to read it is a yes; a question about what happened there is none. Without access (ask for none) or with nobody to ask, write the query, its reason, the database and the place for the result into a file the person runs.
- Merge a sub-agent's (Agent/Task) returned summary as if it were verified — its change-log is a **claim**, not verification. For delegated multi-file work: put interdependent pieces in one worker's hands, inline the source-of-truth into each brief so the sub-agent can't drift, and ALWAYS read each sub-agent's actual output files and reconcile them against the source-of-truth before integrating.
- Run another company's AI program on the repository, or send it text from there, before a line under Project rules names the company. None named: ask once, offer to note the answer; nobody to ask: send nothing, say so. Nor install a package that is new to the project (`npx` and `uvx` do that too), or add an MCP server, before you looked it up in its registry: is it the name that was meant, who publishes it, since when? Little history, or a git address, a URL or an index that the user did not name: show it and wait for a yes. An MCP server gets an exact version. How: `references/code-from-outside.md` in the `post-task-review` skill.
- Edit a file you read earlier in the session without re-reading it first when it may have changed since — a file open in the IDE, touched by a linter/formatter, edited as part of a sibling change, or an append-only log (`.ai/*.md`). For append-heavy markdown, copy an Edit's `old_string` verbatim from a fresh Read of the target region, never from memory.
- Hand-edit a file a tool regenerates whole: the next run overwrites it. Change the generator or its input and regenerate in one commit.
- `Read` an assumed path before confirming it exists — check it with `ls` first; a path a brief or doc names is read directly, since a missing file fails at once. Use `Glob` only for a wildcard, with `path` set to the narrowest folder: Glob also returns git-ignored files, so a pattern rooted at the repository walks every ignored folder and can hit the 20-second limit. Glob shows no folder: use `ls`. With `path` narrowed, begin a pattern that has a folder part with `**/`: under a `path` inside the session's working tree, `*/SKILL.md` finds nothing where `**/SKILL.md` finds every file.
- Say that something does not exist, or was never written down, after one content search: it passes over git-ignored folders and says nothing of it. List the files too, ignored ones as well (`git ls-files -co` at the repository's top), open what could hold it (for a table or a route, the list of them), try another spelling, and name where you looked. An empty answer counts only once a like search (`Glob`: same `path` and pattern shape) has found something you know is there. "This can never happen" needs the code that prevents it.
- Verify a structured-config value (YAML frontmatter key, JSON field, enum membership) with a whole-file substring grep — parse the structure, or match only inside it. A content grep also hits files that only *document* the key.
- Start a bug fix without showing a short plan first, even a "quick" one. Whether it then starts or waits for a yes is settled by its size and by the questions that `post-task-review` puts before the first edit, never by how many files it touches.
- Name an AI tool as author or co-author of a commit or a pull request, whatever a reminder of the host asks, unless Project rules allow it.
- Treat task docs as runtime configuration, or let tasks drift from current implementation without updating status.

### Python rules (Python projects)
- Use `str()` or an f-string to read a `Cls(str, Enum)` member's value: both give `Cls.NAME` (an f-string from 3.11), so read `.value`. `str()` suits a `StrEnum` member; read a field that may hold a raw string (model output that skipped coercion) as `Cls(field).value` (`ValueError` if unknown).
- Use `.value` on enum-typed fields in models with `use_enum_values=True` — these fields are already strings at runtime.
- Use `cast(Any, ...)` to pass objects between layers with different models — perform explicit type conversion instead.
- Use `if TYPE_CHECKING:` import guards to break an import cycle or type a back-reference — resolve the cycle structurally instead (narrow `Protocol`, neutral module, inverted dependency). See the installed coding-conventions skill for language-specific examples.
- Use blocking I/O inside async flows.
- Make real external API calls in tests, or patch application or SDK code in a test (`unittest.mock.patch`, `monkeypatch.setattr`, `dependency_overrides`) — fake an external dependency only at its sanctioned seam (a provider-leaf factory, a mock server at the configured base URL, an emulator).

## This project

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

A rule belongs here when it is specific to THIS repository and a newcomer would
otherwise learn it by breaking something. Write a whole sentence, a ban too
("Do not ..."): the list of bans above has ended. Three near-misses go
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
