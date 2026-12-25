# Fan-out budget: how many agents, on which model, and who decides

Read this before you launch a Workflow or several native sub-agents for research, analysis or review. In
a measured two-day window (2026-12-09 and 2026-12-10), 69% of workflow output tokens went to reviews and
research fan-outs, 90% ran on Opus, and that included jobs that only re-derived a claim by command. The
reviews found real defects, so the budget below keeps them and limits how many agents and rounds each one
uses. Every number in the rules below is a starting value, not calibrated. A project's own cap on
simultaneous agents (`SKILL.md` § 1b) bounds the account, not a run.

## 1. A research or analysis fan-out you plan yourself

1. The brief opens with `Decision: <what this informs>`; a workflow script carries the same line as a
   comment at its top (`// Decision: ...`). A wave does not start without it, because a fan-out with no
   decision to inform has no point at which to stop.
2. Start one pilot agent. Before you widen, run the commands behind the pilot's figures and premises
   again, because every later brief inherits them. Widen only for a gap the pilot names, to one wave of at
   most 4 agents, and have one agent write the result up: a run is at most 6 agents, the writer counted
   even when it runs later as a Workflow run of its own. A second wave needs the operator's word even
   when the total stays within 6.
   Size the run in tokens as well ([limit-recovery.md](limit-recovery.md)). When more than 6 agents are
   needed, ask the operator first, giving that token estimate and the decision.
3. Choose the model by the job, for native sub-agents (§ 4 of `SKILL.md` and the `scout-review` skill
   keep their own models). A job that re-derives claims by command (grep, git, counts, quotes) runs on
   Sonnet. Judgment (design, synthesis, code review) runs on Opus. Give every claim-check brief one
   planted false claim as its control. A Sonnet reader that does not refute its control: rerun that
   brief on Opus, because its confirmations cannot be trusted.

The `parallel-deep-research` skill (Research pack) applies the same cap in its Phase 1: at most 4 owners
and at most 6 agents in the whole run, the planner, the owners and any follow-up or verification agents
counted together, with the `Decision:` line first. Its Phase 3b follow-up wave and its Phase 4 verifier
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
- The batch gets one cold read, by one agent over the integrated tree. A cold read per builder repeats
  what the first integrated gate run and the batch's read already find.
- A reviewer that stops, or returns nothing on its planted claim, leaves its patch unreviewed. Resume or
  relaunch it; never record the patch as clean.
- A pull-request body, a runbook or a review guide is written after the code is frozen, from generated
  facts, and read by one agent (`post-task-review`, `references/fix-rounds.md`, section 4).

## 3. Measured costs, for sizing in tokens

Starting values, each measured once or twice; log the next run's figure beside your forecast.

- A no-tool reader answering from inline text: about 75K tokens, almost all fixed context. A plan
  review or a cold read: about 370K tokens and 15 to 23 minutes (on the Mac mini a cold read given a
  description and two commit messages took about 160K tokens and 6 minutes, and a reader given one
  card file and one skill folder about 97K), about one full-suite run in wall time, so start it
  beside the suite rather than after it. A four-reader design gate with its probe:
  about 1.5M tokens.
- A read-only census: about 0.37M tokens a slice of 20 to 45 claims with its verifier passes (five
  slices, 15 agents, 1.87M tokens in 14 minutes).
- A judgement pass over many items: budget tool calls per item in the brief, forbid exploratory
  scripts, precompute shared lookups once and checkpoint per item. Briefs that allowed "a probe where
  cheap" cost 34K to 60K tokens an item, and two of eight analysts wrote only probe scripts.
- A coordinator that verifies two large revised documents mostly by reading spends about 600K tokens
  of its own context in one wave: start such a wave with that much room plus the next wave's, read a
  document whole only where no instrument can judge, and keep one-off checkers as data plus one
  generic applier.
- A find-then-verify wave: merge findings that describe one defect across lenses, verify only
  Blockers and Majors, and size the wave in tokens; 37 verifiers started together spent about 4.7M
  tokens and 30 died at the limit. Start such a wave only with the window its verification needs, or
  have each finder verify its own top findings; say in the report which findings were re-checked by
  hand. Leftovers go to the next builder as red-test-first items. Size workflows that run at the
  same time together, per model. A pilot paces a wave but measures nothing unless a usage reading is
  taken before and after it.
- While a worker's model bucket is stopped and another answers, continue from its saved files with a
  new agent on that other bucket rather than waiting for the printed reset; once its own bucket
  answers, resume the worker in place with `SendMessage` instead ([SKILL.md](../SKILL.md), the
  usage-window preflight). Probe a bucket a hand-off called closed before planning around its reset.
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
