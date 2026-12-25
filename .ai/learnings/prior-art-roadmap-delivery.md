## External Service Quirks

### [2026-12-24] `claude plugin eval` grades a run in which the plugin under test never loaded
- **Context**: prior-art-roadmap-delivery, on planted-rule-paired-runs: the first trial of a measurement of one skill rule, on exported copies of an optional pack.
- **Finding**: The child session did not have Core, which the pack's `dependencies` names, so it refused the pack, and the run was graded all the same. The only direct sign is `plugin_errors` in the first record of the trace. Also: a `tool_used` grader counts a call that failed, and in the raw JSON a path after a line break follows the letter `n` of `\n`, so a pattern with a word-character guard sees only the first path of a listing.
- **Impact**: Before counting a run, read `plugin_errors` in its trace and make a loaded plugin a condition of a valid run. Fire the scorer on lines cut from a real trace, not on hand-written ones.
- **Category**: external-api
- **Entity**: LAK-S042, cc:Bash
- **Home**: skill:metric-validity-check
- **Enforce-via**: script
- **Scope**: durable

