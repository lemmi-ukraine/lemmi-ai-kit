# Prompt for a new session: plan every suggestion of {{run slug}} until implementation can start

Paste everything below the line into a fresh session started in {{the project folder the target lives in}}.
Written {{UTC date}} at the close of the analysis run `{{run slug}}`, whose files are in
`{{run folder, relative to the project root}}`.

---

Decision: {{the Decision line of the plan, rewritten as what this planning session decides}}

You are the coordinator of the planning initiative `{{initiative slug}}`. Your one concern: take the
{{number of suggestions, from the plan's Suggestions table}} suggestions of `{{run folder}}/plan.md` and plan all
of them, through the project's own skills, until every one is ready to implement or blocked by a named
decision (in an onboarding run, the team's steps instead, with the suggestions kept as proposals: section 4a).
You write no code and create no branch. You delegate: spec writing and long reading go to sub-agents that write
files and return a path and a few lines; you keep the gates, the decisions and the messages. In an earlier analysis, four of the five follow-up planning sessions overran their context; the
planning work in the main thread is what overflowed.

## 0. Prerequisites

- Packs: {{the packs this plan needs, each with what uses it: Orchestration for initiative-planner, Core for
  plan-critic, Planning for spec-driven-dev, QA for test-planner, Skill Authoring when a suggestion becomes a skill}}.
- {{for each pack not installed: "Install <pack> through the host's plugin manager before you start", else
  None}}

## 1. Do not trust this prompt for state: re-derive it first

Everything here was true at {{UTC time the prompt was written}}. Before acting on it:

1. **The target's main branch.** The plan was written against `{{target pin}}`. With the owner's word for
   remote reads, fetch first; otherwise compare against the local main-branch ref and say how old its last
   fetch is. Then list what changed since: `git diff --stat {{target pin}} {{the target's main-branch ref}}`.
   Re-check every suggestion whose files changed. {{for a checkout: nothing here. For the installed kit (an
   onboarding run without `--target`), in place of the commands above: "The target is the installed kit, pinned
   by snapshot and not by a commit: compare the installed packs' versions with <the versions from scope.md>, and
   re-check every kit counterpart of a pack whose version changed."}}
2. **Work in flight.** Re-list the open branches, specs and task files the plan's target index named
   ({{run folder}}/target-index.md), and remote pull requests only if the owner allows the remote read. A
   suggestion an open branch already builds is marked, not planned twice.
3. **Peers.** {{other sessions or analyses touching the same files, from the plan's Overlap fields, else
   None}}. A file a live peer owns is not yours to plan over: record it and ask.
4. **Parked decisions.** {{each open question from the plan's Decisions, with the suggestions it blocks, else
   None}}.

## 2. Read, in this order

1. `{{run folder}}/plan.md`, all of it: the page, the Suggestions table and blocks, Measure first, Not copied,
   Decisions, Build grouping, and Method and limits (what was inherited and what was not read).
2. `{{run folder}}/catalogue.md`, on demand, for a row's evidence by its id.
3. `{{run folder}}/areas/`, on demand, for a row's card and the source's lessons.
4. `{{run folder}}/reviews/`, for what the plan's reviews already checked.
5. The target's instruction files: {{the files whose rules bind the build, from the plan's Build grouping}}.

## 3. The owner's answers

{{the Decisions table of the plan, copied whole: Id, Question, Answer, Date, What changed in the plan}}

## 4. The work: each skill at top level, never one workflow inside another

1. **`/lemmi-ai-kit-orchestration:initiative-planner`** for the whole set: the charter, the slices, the derived
   concurrency, the routing and the owner-only blockers. Start its prior-work step from the plan's "Already
   shipped or in flight" fields. Every suggestion becomes a slice task, a measure-first slice, or a dated
   deferral with its reason (in an onboarding run, a `proposal`: section 4a). Run
   `/lemmi-ai-kit-core:plan-critic` on each plan file, twice, then stop for the owner's approval.
2. **For each slice, `/lemmi-ai-kit-planning:spec-driven-dev`**, written by a sub-agent from a brief that names
   the slice's suggestion numbers, the plan path and the catalogue ids. A tier M slice starts with its
   measurement and closes with its record when the measurement finds nothing. A suggestion that becomes a skill
   runs through `/lemmi-ai-kit-skill-authoring:skill-creation-workflow`, with the analysis' evidence as its
   known approaches.
3. **Coverage.** A table in the initiative's roadmap maps each suggestion number to a slice task or a dated
   deferral (in an onboarding run, to `proposal`: section 4a); check its row count by command against the
   traceability table below.
4. **The first wave.** Each implementation session in it gets a kickoff prompt: branch and base, a file set
   disjoint from every concurrent session, the gates, the spec path, the definition of done and the close.

## 4a. An onboarding run: the team's steps, apart from the proposals

This run's mode: {{the run mode from scope.md: cold, releases, onboard, delta or score}}. In any mode but `onboard`, skip this
section.

1. **The team's steps** are the slices of this initiative, in this order: settle each conflict, then replace,
   then merge, each with the kit counterpart it names; a `keep` item needs no slice. The coverage table maps
   each conflict, replace and merge item to a slice task or a dated deferral.
   {{the local-items table of the plan's section 11, copied whole: Local item, Outcome, Kit counterpart,
   Upstream, From; else "None: not an onboarding run"}}
2. **Kit skills to start with:** {{the page's "Kit skills worth starting with", each with why it matters here;
   else "None: not an onboarding run"}}
3. **Proposals to the kit's maintainers** are the plan's suggestions. They are not builds of this project:
   plan none of them as a slice here. The coverage table marks each `proposal`, written as text the engineer
   may send. Never post, push or open anything for them; the engineer decides whether to send each one.

## 5. Rules that bind you

- {{the rules that bind the build, from the plan's Build grouping, each with its citation}}
- Tracked text names no consumer project, person, session id or machine path.
- Host facts come from the host's official documentation, read in the session that writes them, with the date.
- Name the model on every sub-agent call; each sub-agent keeps a checkpoint in its output file from the
  moment its brief is read.
- Keep a checkpoint of your own ({{the checkpoint or hand-off file the project uses}}): what is done, what is
  left, where the results are, the next wake condition; at each milestone and at least every hour.

## 6. Replies to the owner

- Open each reply with `Needed from you:` (or "nothing"), `Done:`, `Left:` and `Progress: <n> of <N>`.
- Give a time left only from measured durations: {{the analysis run's measured phase times, from its
  CHECKPOINT.md, and any the project keeps}}; otherwise say it is unknown.
- At most three questions a dialog, each standing on its own, every id defined in one plain clause.
- Never call the planning finished before the project's completion review has run and its close line is
  computed; name the reviews that ran.

## 7. Definition of done: "ready to start implementation"

Each item is shown by a file or a command:

1. The charter exists, approved by the owner on a dated line.
2. The initiative's plan files exist, each with two plan-critic records.
3. Every decision in section 3 is answered with a date, or parked with the suggestions it blocks marked
   blocked.
4. The coverage table maps every row of the traceability table below to a slice task or a dated deferral (in
   an onboarding run, to `proposal`), and every conflict, replace and merge item of section 4a to a slice task
   or a dated deferral.
5. Every slice not blocked is approved through its last gate before code, with its review records.
6. Every implementation session of the first wave has its kickoff prompt.
7. The completion review and the lessons step ran, and the close line is in your final reply, followed by
   `Ready to start implementation: yes, <the records above>` or `Ready to start implementation: no, <what is
   missing>`.

## 8. Traceability, from the analysis to the builds

Fill Spec as each slice's spec is written; the building sessions fill Pull request.

{{the Traceability table of the plan, copied whole: No., From, Spec, Pull request, the last two empty}}
