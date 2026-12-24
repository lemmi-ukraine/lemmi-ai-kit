## Common Pitfalls

### [2026-12-23] A rule that admits heavy lanes one at a time never let a test suite start, because the container stack the suite needs was in its own list of heavy lanes
- **Context**: memory-admitted-local-lanes, the patch review of the new section in orchestrate's `references/limit-recovery.md`. The section listed four example lanes and let a heavy lane start "only alone, once the one before it has ended".
- **Finding**: Read to the letter, the suite waited for its own stack to end, and the stack stays up as long as the suite needs it. The two plan reviews, the content checks and the tests that read every shipped file had passed that text; carrying one real case through it (a suite that needs the stack, memory between the two lines) showed it at once. It was one of the round's two Majors.
- **Impact**: When a rule lists example items and then limits them to one at a time, try it on a pair where one item needs the other, and on an item that is already running when the rule is first read; say in the rule which of the two counts.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md (Admit local lanes by memory as well as by tokens)
- **Scope**: durable

### [2026-12-23] An exception written for starting a lane also took a running container stack out of the rule for stopping one, because both rules use the same noun
- **Context**: memory-admitted-local-lanes, the read of the first fix round. To let a suite start beside its stack, the round said that a stack already up "counts in the reading, not as a lane".
- **Finding**: Four sentences later the stop rule names "the newest heavy lane". With the stack no longer a lane, a machine below its stop line whose only load was that stack had nothing to stop, although the text before the fix had stopped it. The words "to wait for", added after "not as a lane", kept the exception to the rule it was written for.
- **Impact**: After adding an exception that redefines a noun, search the section for every other rule that uses the noun and carry one case through each; word the exception with the act it is about ("no lane to wait for"), never as a new definition.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md (Admit local lanes by memory as well as by tokens)
- **Scope**: durable

### [2026-12-23] A sentence that cites a rule and relays half of it hides the other half, because its reader has no reason left to open the link
- **Context**: memory-admitted-local-lanes: the new section said "one gate run at a time, as suite verdicts says" and linked the bullet of `suite-verdicts.md` that caps gate runs.
- **Finding**: That bullet has a second sentence, "Run gates between waves of workers, not inside one". The section let light lanes start together and a suite beside them, so a reader who trusted the paraphrase did what the cited rule forbids, with the link in view. A check that the link resolves passes both versions. This was the round's other Major.
- **Impact**: When a sentence cites a rule, relay every condition of the cited bullet or none of them ("the limits in <link> apply"), and in a review open each cited passage and ask which of its conditions the citing sentence leaves out.
- **Category**: pitfall
- **Entity**: LAK-S031, LAK-S028
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/parallel-session-safety/references/suite-verdicts.md (Cap the concurrent gate runs)
- **Scope**: durable

### [2026-12-23] A search that shows "no shipped text covers this" with the topic's own words misses the older rule that limits the same thing under another name
- **Context**: memory-admitted-local-lanes, the plan's claim that no shipped text speaks of memory headroom; at `c2b087cb` the search for `free memory`, `out of memory`, `headroom` and their like finds no line of text in the 359 files under `plugins/`.
- **Finding**: The count was right and the conclusion was not. The kit already limited local gate runs, as processes: "one gate run on the machine at a time" and "Rerun on a quiet machine" in `suite-verdicts.md`. The draft rule let two gate runs start when memory allowed, against that cap. The second reader of the plan found it by asking what else limits the same act; `quiet machine|starved machine|gate run on the machine` prints 3 lines.
- **Impact**: Before a plan says that no text covers a rule, search twice: for the topic's words, and for the act the rule governs (start a suite, run a gate) with the other reasons to limit it (processes, ports, disk, time). List the hits of the second search in the plan and say for each whether the new rule keeps it.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S031
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/parallel-session-safety/references/suite-verdicts.md (Cap the concurrent gate runs)
- **Scope**: durable

### [2026-12-23] The close line's "pushed" speaks of the branch checked out where the script runs, not of the task's branch
- **Context**: memory-admitted-local-lanes, a builder's close: the work was on a branch in a clone, `close_state.py` ran in the main checkout, which had another branch checked out.
- **Finding**: The line read "Safe to close: yes - pushed" while the task's branch had no upstream and was on no remote. `push_note` counts the commits of `HEAD` that no remote-tracking ref holds, and the note "pushed" names no branch, so nothing in the line shows which branch was counted.
- **Impact**: Run the script where the task's branch is checked out, or name the branch and its upstream (`git rev-parse --abbrev-ref '<branch>@{upstream}'`) beside the pasted line; read a "pushed" from another checkout as saying nothing about the task.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/close_state.py (push_note)
- **Scope**: durable
