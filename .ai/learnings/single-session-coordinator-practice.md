## Common Pitfalls

### [2026-12-16] A rule that grants a new permission passed a sweep for the old wording, while a sibling skill forbade that action by default
- **Context**: single-session-coordinator-practice, the independent review of the branch that makes one coordinator session the default home of an initiative's slices.
- **Finding**: The builder searched the whole repository for sentences stating the old defaults and changed each one, and its new rule "a writing sub-agent commits in its own worktree" passed that search. It still conflicted with a default elsewhere: `parallel-session-safety` § 11 says that where a project wrote no isolation rule, an agent never creates a worktree on its own initiative, not for delegation isolation either, and § 2b of the same skill already conditioned peer worktrees on that rule. A search for the replaced wording cannot find the rule that forbids the new action, because that rule never states the old default.
- **Impact**: When a change grants a permission (a worktree, a commit, a push, a new session), search the sibling skills for the rule that forbids or conditions that action (for example `never create a worktree`, `isolation rule`, `never commit`), not only for the sentences the change replaces, and carry its condition into the new text or link it.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S031, LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/parallel-session-safety/SKILL.md section 11
- **Scope**: durable

### [2026-12-16] Two measured cases set side by side with one of their differences credited that difference with the whole gap
- **Context**: single-session-coordinator-practice, the review of the evidence sentences in `fan-out-budget.md` § 4 and the two changelog entries.
- **Finding**: "The coordinator's context grew by about 10K tokens for each sub-agent where every return had a length cap, and about 30K where none had" was true of both coordinators, but they also differed in their own shell output (about 0.2M against 0.7M characters), the uncapped returns came to 122K characters in about 742K tokens of the second one's growth, and a third coordinator whose returns were all capped grew about 19K a sub-agent. The "where" clause read as the cause of a threefold gap that the cap's own size could not explain.
- **Impact**: When two measured cases differ in more than one factor, name every factor that differs beside the figures, or give the figures with none; before writing "where X", check that X's own size can account for the gap.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/fan-out-budget.md section 4
- **Scope**: durable
