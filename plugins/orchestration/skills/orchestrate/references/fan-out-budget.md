# Fan-out budget: how many agents, on which model, and who decides

Read this before you launch a Workflow or several native sub-agents for research, analysis or review. In
a measured two-day window (2026-12-09 and 2026-12-10), 69% of workflow output tokens went to reviews and
research fan-outs, 90% ran on Opus, and that included jobs that only re-derived a claim by command. The
reviews found real defects, so the budget below keeps them and limits how many agents and rounds each one
uses. Every number in the rules below is a starting value, not calibrated. A project's own cap on
simultaneous agents (`SKILL.md` § 1b) bounds the account, not a run.

## 1. A research or analysis fan-out you plan yourself

1. The brief carries `Decision: <what this informs>` right under its whole-task line; a workflow script
   carries the same line as a comment at its top (`// Decision: ...`). A wave does not start without it,
   because a fan-out with no decision to inform has no point at which to stop.
2. Start one pilot agent. Before you widen, run the commands behind the pilot's figures and premises
   again, because every later brief inherits them. Widen only for a gap the pilot names, to one wave of at
   most 4 agents, and have one agent write the result up: a run is at most 6 agents, the writer counted
   even when it runs later as a Workflow run of its own. A second wave needs the operator's word even
   when the total stays within 6.
   Size the run in tokens as well ([limit-recovery.md](limit-recovery.md)). When more than 6 agents are
   needed, ask the operator first, giving that token estimate and the decision.
3. Choose the model by the job, for native sub-agents (§ 4 of `SKILL.md` and the `scout-review` skill
   keep their own models). A job that re-derives claims by command (grep, git, counts, quotes) runs on
   Sonnet. Judgment (design, synthesis, code review) runs on Opus. When several judgment agents will
   start from the same facts, a Sonnet counter first re-derives those facts from the source into one
   cited file, so that all of them inherit the corrected ones: two such counters found five claims in
   a facts file that the code did not support, before three analysts used it. Give every claim-check
   brief one planted false claim as its control. A Sonnet reader that does not refute its control:
   rerun that brief on Opus, because its confirmations cannot be trusted.
4. A small step of a close (a task's lessons, the check of your own edits) is your own work, its smallest version
   first, also when a mode or a typed command points at a workflow: seven agents had once returned nothing
   after 20 minutes, and the step done alone took ten.

The `parallel-deep-research` skill (Research pack) applies the same cap in its Phase 1: at most 4 owners
and at most 6 agents in the whole run, the planner, the owners and any follow-up or verification agents
counted together, with the `Decision:` line under the whole-task line. Its Phase 3b follow-up wave and its Phase 4 verifier
wave belong to that run and need no further word while the run stays within the 6. The sizing table of `research-source-planner` carries
the cap of 4 owners. Neither has a pilot: the planner assigns every source first and all owners start in
one message, so check the usage window before they start.

The `prior-art-review` skill (Prior Art pack) carries the same cap in its depths, every brief opening with its
`Decision:` line: a pilot maps the source, the area readers start after it in one message, then a claim checker
and a writer. Standard runs 6 (a pilot, 3 area readers, a claim checker, a writer), quick fewer, and deep 7, which
starts only on the operator's word, with its token estimate shown. Two agents may join a run beyond its depth's
count, each named in its depth table: the rerun, on the stronger model, of a claim checker that confirmed its
planted false claim, and plan-critic's fresh reader (a plan review's cost, section 3). Each is asked of the operator
first, with its token estimate, when it takes the run past 6; the fresh reader once, in the run's first reply, and
on a no the session reads the plan again itself.

## 2. Review agents and the close of a batch

How many readers a patch gets, and the order of a batch's close, are in the `post-task-review` skill
(`references/effort-weights.md`, Core pack, in a release that carries it). From the dispatcher's side:

- Give each builder's patch one reviewer on Opus. A large code patch gets two blind readers, its fix rounds
  read together get two blind readers of their own, and a script that acts on a remote gets one more, as
  that file's section 2 says. A mutation probe is a script fired at a planted control, never an agent.
- Each fix builder runs the tests that read its change and the lint for each project it touched; the
  type check and the whole affected set (the changed projects and everything depending on them) run
  once, on the merged integration branch, since [limit-recovery](limit-recovery.md) keeps the heavy lanes
  for after a wave. Three small fixes once cost 2 h 20 min and about 2.3M tokens (counting a second reader
  and one round of corrections), as each of three parallel builders ran the affected set, as many as 31
  projects, on a single test worker because memory was tight.
- The batch gets one cold read, by one agent over the integrated tree. A cold read per builder repeats
  what the first integrated gate run and the batch's read already find.
- A reviewer that stops, or returns nothing on its planted claim, leaves its patch unreviewed. Resume or
  relaunch it; never record the patch as clean.
- A pull-request body, a runbook or a review guide is written after the code is frozen, from generated
  facts, and read by one agent (`post-task-review`, `references/fix-rounds.md`, section 4).

## 3. Measured costs, for sizing in tokens

Starting values, each measured once or twice; log the next run's figure beside your forecast, with its
model and date. The tokens are the figure the harness prints when an agent ends, about the size of its
last context. It hides the cache reads, which are most of what an agent uses, so size a wave by its
calls too ([limit-recovery.md](limit-recovery.md)). The minutes are wall time: one agent's, or a whole
run's where the cell counts its agents.

| Kind of worker | Tokens each | Tool calls | Minutes | Model and date |
|---|---|---|---|---|
| Reader without tools, the text in its prompt | 75K, almost all fixed context | 0 | | not recorded |
| One read and one answer over a batch of 4 to 11 short items | 103K to 166K | 1 | | 8 Opus, 4 Sonnet, 2026-12-16 |
| Writer of short texts | 151K to 190K | | | 3 Opus, 2026-12-16 |
| Reader of one card file and one skill folder | 97K | | | not recorded, on a Mac mini |
| Cold read of a description and two commit messages | 160K | | 6 | not recorded, on a Mac mini |
| Plan review or cold read | 370K | | 15 to 23 | not recorded |
| The same, a later one | 259K | 55 | | 1 agent, 2026-12-16 |
| Fact check, scenario probe, critique or fresh read of a document | 270K to 479K | 85 (the 8 of 2026-12-14) | 12 to 37 | 3 agents, 2026-11-04; 5 Opus, 4 Sonnet, 2026-12-07; 8 agents, 2026-12-14; 9 agents, 2026-12-15 |
| Fresh read of three plan documents | 541K | | 32 | 1 Opus, 2026-12-07 |
| Census slice of 20 to 45 claims, its verifier passes included | 370K | | 14 for five slices | 15 agents, not recorded |
| Reader or refuter in a review of 64 stacked pull requests, its calls limited | 151K | 20, 35 or 50 by the size of its input | | 43 Opus, 2026-12-12 |
| Read-only reviewer of one change | 230K to 283K, about 245K with only the unreviewed part of a frozen patch in the brief | 60 to 80 | 17 to 27 for 2 or 3 agents; 28 to 30 for 5 to 9, four at a time | 22 Opus, 2026-12-10; 5 agents, 2026-12-14 |
| Reviewer of a fix round, or verifier of its claims | 165K | 36 | 11 for both | 2 agents, 2026-12-14 |
| Reviewer in a stack review | 430K to 600K | 100 to 240 | | Opus, 2026-12-16 |
| Verifier of that review's findings | 400K to 470K | | | Opus, 2026-12-16 (16 with the reviewers) |
| Refuter at maximum effort | 272K | 60 | | 2 Opus, 2026-12-16 |
| Analyst of one option of a decision | 357K | 44 | | 1 Opus, 2026-12-16 |
| Analyst of a batch of kinds of log error (65 in the pilot) | 400K to 430K | 70 to 100 | 27 to 32 | 5 Opus, 2026-12-21 |
| Drafter or reconciler of a spec document | 559K to 667K | | 35 to 46 | 3 Opus, 2026-12-07 |
| Builder of one task | 294K to 548K | 94 to 116 | 31 to 68 | 3 Opus, 2026-12-08; 4 Opus, 2026-12-16 (tokens only) |
| Builder of two tasks in one session | 607K | 211 | 72 | 1 Opus, 2026-12-08 |
| Fix worker that builds and tests in Docker | 367K to 666K | | | 5 agents, 2026-12-16 |
| The same, for a single commit | 350K | | | 1 agent, 2026-12-16 |
| Worker that builds an app and takes 18 screenshots | 193K | 54 | | 1 Sonnet, 2026-12-15 |
| Worker that copies 21 components into a style sheet with a test page and audits | 346K | 76 | | 1 Sonnet, 2026-12-15 |
| Fix agent of a design stage | 387K | | 22 | 1 Sonnet, 2026-12-07 |

**Your project's own figures are better than these.** After a wave of four helpers or more (starting value), and
at each stop by a limit, add one line of this form (figures made up) to `.ai/wave-costs.md`; the first line makes the file:

```
- 2027-01-12 | 5 helpers, sonnet | window 31 % -> 44 % | 1.9M tokens | 312 calls | 38 min | 2 other live sessions | 0 stopped by a limit | due 14:40, ended 14:52
```

Write `unknown` for what nobody could read. The next wave is sized from these lines; they are a record and no budget.

- **Limit a worker by tool calls, and name the item it should complete first: a token figure written
  into a brief limits nothing**, because it cannot see its tokens. Twelve workers of one project all went over
  such a figure, to between 1.1 and 2.9 times it. It has no counter of its calls either, yet of 36
  workers whose own brief gave a number of calls, 34 kept it within 10%, while 74 of the 195 that had
  read a general stop line in the worker preamble passed that one, so the preamble gives none any more.
  What sets the cost is the scope: name only the items the next step needs, and keep the tokens of the
  step that matters most before you start the ones that prepare it (two preparing workers took 539K of
  a night's 600K, and no builder could start after them).
- A session that runs sub-agents can add up their figures, so give it a token figure, and a new one in
  every prompt that continues it: one that had stopped at its 1.0M came to 3.47M in the same window
  after a prompt that only said to use what was left of it. The figure is a request, not a limit (a
  first wave alone took 1.48M where the brief gave 1.2M for the whole job), so read what each session
  has used at every check, and make their figures and your own fit the one window you share.
- Whole pieces of work: a four-reader design gate with its probe, about 1.5M tokens; the fact checks,
  the probe and three fresh readers of one spec stage, about 3M; a decision record of three options
  (two counters, three analysts, two refuters, a fresh reader), 2.64M against a brief of 1.2M, 0.78M
  of it in analysts that a limit stopped before they returned: add about a fifth for such losses.
- A plan review or a cold read takes about one full-suite run in wall time, so start it beside the
  suite rather than after it.
- Building, testing and waiting on Docker make a worker cost about double a read-only reviewer: slot
  waits, extra proof runs and reading logs add to the fix itself. With a shared Docker, let it batch its
  red runs into one slot and its green runs into another, and read from its logs only the lines that
  give the verdict. Budget 300K or more even for one commit, as the full checks are no cheaper for a
  small diff.
- A helper that reads one large picture again adds it again as a whole: 3,000 by 2,000 points cost about 3,456
  tokens for each reading, in every later request (Claude Code 2.1.358, 2026-12-30). Have it read once, or cut.
- Bar network calls in every fan-out brief, except where fetching is the task itself or is time-limited:
  one `WebFetch` hung for 7.5 of a pilot's 32 minutes.
- A judgement pass over many items: budget tool calls per item in the brief, forbid exploratory
  scripts, precompute shared lookups once and checkpoint per item. Briefs that allowed "a probe where
  cheap" cost 34K to 60K tokens an item, and two of eight analysts wrote only probe scripts. Ask for
  return fields that a script can check, such as `{args, expect_matches}` for a count (the arguments of
  one query script that all workers share, and that prints only what may be read) and
  `{path, line, sha, quote}` for a citation, and run that check before you read the prose: five returns
  took about a minute each.
- A coordinator that verifies two large revised documents mostly by reading spends about 600K tokens
  of its own context in one wave: start such a wave with that much room plus the next wave's, read a
  document whole only where no instrument can judge, and keep one-off checkers as data plus one
  generic applier.
- A find-then-verify wave: merge findings that describe one defect across lenses, verify only
  Blockers and Majors, and size the wave in tokens; 37 verifiers started together spent about 4.7M
  tokens and 30 died at the limit. Start such a wave only with the window its verification needs, or
  have each finder verify its own top findings; say in the report which findings were re-checked by
  hand. Leftovers go to the next builder as red-test-first items. When the finders audit finished work
  against its spec, give them a field naming what permits an entry (a task's field, a change row or an
  exception), send refuters only to the entries they cannot place, and count these before launch, since
  each costs an agent: one script that took a merely informational list for unmet items aimed 48 of 49
  refuters at permitted entries, in an audit of 60 agents and 11.9M tokens. Give a verifier's schema
  a `missed` field: in one plan challenge the verifiers confirmed all 63 items, and what changed the
  plan stood among the 15 they listed as missed. Size workflows that run at the same time together,
  per model. A pilot shows what an agent costs in tokens, and its share of the window only when a
  usage reading is taken before and after it.
- While a worker's model bucket is stopped and another answers, continue from its saved files with a
  new agent on that other bucket rather than waiting for the printed reset; once its own bucket
  answers, resume the worker in place with `SendMessage` instead, unless its history is long
  ([SKILL.md](../SKILL.md), the usage-window preflight). Probe a bucket a hand-off called closed
  before planning around its reset.
  Probe a bucket with an Explore agent and an explicit model (about 25K tokens, against about 78K
  for a general-purpose agent in a Workflow), and split two workers across two buckets when both
  answer.
- An estimate written as count times rate: before it ships, read the rule that fills the list, work
  the estimate out for the smallest and the largest input the rule allows, and give it a lower bound
  where a part of the list does not grow with the count. "One claim a row", taken from one long run,
  gave a 20-row area half of what it needs: its quick claims list also takes one source citation a
  row, the counts and a planted claim, about 46 claims in all, so the budget got a lower bound (at
  least 0.11M tokens).

## 4. One coordinator for a whole initiative (measured in three initiatives)

One coordinator session carried a three-slice initiative from build to hand-over in about 26 hours,
through four usage-limit stops, a power cut, a compaction and a night unattended, and opened no
follow-up session; the owner named it an example to keep. The slices ran as background
slice-coordinator sub-agents from one brief template; commits, stamps and closes stayed in the
coordinator, with a checkpoint per slice and one batched questions file for the owner; stopped agents
were resumed in place from their checkpoints, and another session was opened only where a rule
requires one (a push's yes is typed in the pushing session).

Two later initiatives on one maintainer's machine confirmed it, and it is now the default (`SKILL.md`
§ 1b). In both, the coordinator ran 7 test runs and at most one commit while its sub-agents ran 118
and 224 test runs and made the commits in worktrees no other writer used, and neither session
compacted, over 12 and 36 hours. The coordinator's context grew by about 10K tokens for each
sub-agent it started in one and about 30K in the other, which put over three times as much shell
output into its own thread and set no length cap on returns. What filled a coordinator was what its own
thread did: one that applied patches and ran the gates itself compacted once and carried on from its
checkpoint, and sessions that did the work in their own thread filled their context in under three
active hours and were handed over on the operator's word. Delegation moves the cost to the
sub-agents rather than removing it; what it buys is a coordinator that does not fill and an operator
who is not the transport between sessions.
