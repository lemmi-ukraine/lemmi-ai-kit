# Fan-out budget: how many agents, on which model, and who decides

Read this before you launch a Workflow or several sub-agents for research, analysis or review. In a
measured two-day window (2026-12-09 and 2026-12-10), 69% of workflow output tokens went to reviews and
research fan-outs, 90% ran on Opus, and that included jobs that only re-derived a claim by command. The
reviews found real defects, so the budget below keeps them and limits how many agents and rounds each
one uses. Every number is a starting value, not calibrated.

## 1. A research or analysis fan-out

1. The first line of the brief, or of the workflow script, is `Decision: <what this informs>`. A wave
   does not start without it, because a fan-out with no decision to inform has no point at which to stop.
2. Start one pilot agent. Widen only for a gap the pilot names, to at most 4 agents in the wave. When
   more are needed, ask the owner first, giving the token estimate and the decision.
3. Choose the model by the job. A job that re-derives claims by command (grep, git, counts, quotes)
   runs on Sonnet. Judgment (design, synthesis, code review) runs on Opus. Give every claim-check brief
   one planted false claim as its control. A Sonnet reader that does not refute its control: rerun that
   brief on Opus, because its confirmations cannot be trusted.

## 2. Review agents and the close of a batch

How many readers a patch gets and the order of a batch's close are in the `post-task-review` skill
(`references/effort-weights.md`, Core pack). From the dispatcher's side:

- Review each builder's patch once, on Opus. A mutation probe is a script fired at a planted control,
  never an agent.
- The batch gets one cold read, by one agent over the integrated tree. One per builder repeats what the
  first integrated gate run and the batch's read already find.
- A reviewer that stops, or returns nothing on its planted claim, leaves its patch unreviewed. Resume or
  relaunch it; never record the patch as clean.
- A text that goes to GitHub or the owner is written after the code is frozen, from generated facts,
  and read by one agent (`post-task-review`, `references/fix-rounds.md`, section 4).
