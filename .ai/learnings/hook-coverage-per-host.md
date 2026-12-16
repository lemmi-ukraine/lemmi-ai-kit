## Pattern Discoveries

### [2026-12-16] A live hook trial in its own Claude Code configuration has no login: plan a local stand-in for the model
- **Context**: hook-coverage-per-host, T3: two headless `claude -p` sessions, each with its own `HOME` and `CLAUDE_CONFIG_DIR` as the build rules require, were planned with `--model haiku` against the provider's API.
- **Finding**: A new configuration folder has no login (`claude auth status` reports `loggedIn: false`), so the planned sessions could not reach the API, and copying the operator's login into the sandbox had not been asked for. A small local server that answers the Messages API at `ANTHROPIC_BASE_URL`, scripted to make the planned tool calls, ran both sessions in under a second each, with no account and no request leaving the machine. Every piece of evidence the cases named was still Claude Code's own: the `system/init` event, the `hook_response` and `informational` stream events, the transcript's `hook_additional_context` records and the refused calls' tool results. What a stand-in cannot show is whether a real model makes the call it is asked for.
- **Impact**: When a spec plans a live hook or plugin trial in an isolated configuration, plan the stand-in from the start, or ask the operator about a login in that sandbox as its own question. Say in the record and beside any `verified` cell that the model was a stand-in, and log a `CH-` row when the approved plan named a real model.
- **Category**: pattern
- **Entity**: LAK-S005, cc:Bash
- **Home**: skill:test-planner
- **Enforce-via**: prose
- **Verify-at**: plugins/core/README.md (section "Hooks per host")
- **Scope**: durable

## Performance Insights

### [2026-12-16] A timing check that passes states its limit, not the range of one run
- **Context**: hook-coverage-per-host, NFR-01 (at most 3 ms added per hook call, the median of 21 runs, in each of 3 sets): the build reported its 3 sets as "-0.5 to +0.7 ms"; the independent reviewer's 6 sets on the same machine gave -0.3 to +1.9 ms.
- **Finding**: On a loaded machine the spread between runs of one comparison is larger than the effect, so a range taken from one run reads as a property of the change, and the next run contradicts it: the close had to correct the claim. The verdict against the limit held in both runs.
- **Impact**: Report a passing timing check as "within the N ms limit" with the number of sets, keep the per-set values in the log, and quote no range in a changelog, hand-over or pull request body.
- **Category**: performance
- **Entity**: LAK-S005
- **Enforce-via**: prose
- **Scope**: durable
