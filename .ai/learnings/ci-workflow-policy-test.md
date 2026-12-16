## Common Pitfalls

### [2026-12-16] A hand-written reader's silent passes sit where it drops input, not where it raises
- **Context**: ci-workflow-policy-test, the CI supply-chain policy test (`tests/test_ci_workflow_policy.py`), which reuses the step reader of `tests/test_ci_gates_documented.py` and whose docstring said the readers raise "cannot read" on any shape they do not understand.
- **Finding**: Two independent reviews each found a shape that passed unseen, both at a place where a reader discards input without raising: review 1 (Major) a job's `steps:` written as a flow list, an anchor or an alias, which the steps reader never opened because its header pattern matches only a block `steps:`, so an unpinned action there passed the pin check; review 2 (Minor) a `run:` continued on the next lines, which `_parse_step` drops because it keeps only lines at the step's key indent, so `run: uv` then `sync --dev` passed the `--locked` check. The builder's mutants (15 when review 1 ran, 17 when review 2 ran) targeted the checks and the readers' raise paths, none a drop path, so both shapes were green in every run until a reviewer planted them.
- **Impact**: Before trusting a hand-written parser's "fails loudly" guarantee, list each place it drops input (a line filtered by indent, a header regex that does not match, a key never looked up), and for each either raise there or plant a shape that reaches it as a red-first case; write its docstring as "the shapes tried fail: <list>" with the known silent ones named, never "raises on any other shape".
- **Category**: pitfall
- **Entity**: none
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_ci_gates_documented.py:_parse_step
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] A guard of two conditions needs a case for each condition alone, or a mutant dropping one survives
- **Context**: ci-workflow-policy-test, review 2 (M2): the job check in `_read_workflow` reads `if "steps" in keys or "uses" not in keys:`, so that a job's steps in a form the reader skips fail as unreadable.
- **Finding**: The mutant `if "uses" not in keys:` (dropping the first condition) kept the policy module green at 8a55137e, because no case had a job with `uses:` and an inline `steps:`: the tests covered three of the four cells of the two conditions (neither, `steps:` only, `uses:` only). A case for the fourth cell (`uses-with-steps-flow-list`) killed it: 17 of 18 mutants caught before the case, 18 of 18 after.
- **Impact**: For a boolean guard of N conditions, list the 2^N cells, give each reachable cell a case, and fire one mutant per dropped condition beside the whole-guard mutant.
- **Category**: pattern
- **Entity**: none
- **Repeats**: .ai/learnings/resumed-session-token-count.md: A red run with the whole change reverted proves the change, not each part of its condition
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: tests/test_ci_workflow_policy.py:test_a_shape_the_policy_reader_cannot_read_fails_loudly
- **Scope**: durable
