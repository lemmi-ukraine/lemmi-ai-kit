# How much effort a close takes

The review runs at every completion event, and its steps are in SKILL.md. This file holds what decides
how many agents a batch of work spends on being checked, and the order of its close. Every completion
event runs the full review.

It applies when builders deliver patches to a coordinator, the session that plans, delegates, reviews and
closes the work (the Orchestration pack). One agent that built its own change runs Steps 1 to 6 itself
and starts no patch reviewer; the fresh reader of [fix-rounds.md](fix-rounds.md) section 2 and the reader of its section 4 still apply. Blocker, Major and Minor are the severities of plan-critic's
`references/finding-format.md`.

## 1. The close sequence of a batch

A batch is the patches one piece of work delivers together. Check and close it in this order:

1. Build every patch first, so that no review reads a patch another one can still change.
2. Review each patch once (section 2).
3. Fix what the reviews found, and give each patch's fix round its one reviewer (section 2). A Major the
   coordinator disputes goes to one skeptic agent: a fresh agent that tries to refute that finding and
   nothing else.
4. Run the project's gates once, on the first integrated tree, as an early check. It is not the long
   validation of [fix-rounds.md](fix-rounds.md) section 3, which is step 7, and it departs from that
   section's order of checks on purpose: it finds how the patches combine before the cold read is spent.
5. One cold read of the whole batch: one fresh agent over the integrated tree, not one per patch.
6. Fix what it found; the fix round's one reviewer (section 2) re-checks only the claims the fixes changed.
7. Run the gates once more, on the frozen tree: files that no longer change. This is that long validation.
8. Write the outward texts (a pull-request body, a runbook, a review guide) last, by section 4 of
   [fix-rounds.md](fix-rounds.md).
9. The operator's yes, then push.

A mutation probe is a script fired at a planted control, not an agent. Running every gate after every
patch costs a full run each time and finds what the first integrated run finds.

## 2. Readers per patch

- One reviewer agent per patch, given one planted false claim about the patch
  ([fix-rounds.md](fix-rounds.md) section 2).
- A code patch of 300 or more changed lines gets two independent blind readers instead, neither shown
  the other's findings and each given its own planted claim. Adjudicate their findings against the
  code; do not add them up. Count the changed lines with
  `git diff --numstat <base> <tip> -- . ':!tests' ':!docs' ':!*.md' | awk '{s+=$1+$2} END{print s+0}'`
  (added plus deleted), and adjust the excluded paths to the project's layout. The 300 is a starting
  value, not calibrated.
- A script that acts on a remote (a push, a merge, a pull-request edit) gets one more independent
  reader.
- A fix round gets one reviewer: section 2 of [fix-rounds.md](fix-rounds.md) with the sweep of its note
  2a (the tester of its note 2c when the round changed a checker), handed the diff of the fixes and the
  findings it answers. A reader of the whole code finds what was wrong before the fixes and hardly ever
  what a round of fixes broke.
- A reviewer that stops (a usage limit, an error), or returns nothing on its planted claim, has not
  reviewed the patch: resume or relaunch it, and never record the patch as clean.

## 3. What these numbers rest on

A replay of past reviews of the kit's own patches (2026-12): blind readers were given the code of two
states of one large new command, without the old reviews, and scored against the seven Blocker and
Major findings those reviews had logged. On the state whose findings came from blind whole-code reads,
one reader recovered two of its four and two readers three of the four. On the state whose findings came
from a review of fix rounds, two whole-code readers recovered none of the three. Every reader also found
defects that no old review had logged, so the logged findings are a floor and not the whole set. The
replay supports the rule of two readers and the diff for a fix round; the threshold of 300 lines was
chosen, not measured.
