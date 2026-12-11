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
2. Start one pilot agent. Widen only for a gap the pilot names, to one wave of at most 4 agents, and have
   one agent write the result up: a run is at most 6 agents, the writer counted even when it runs later as
   a Workflow run of its own. A second wave needs the operator's word even when the total stays within 6.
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
