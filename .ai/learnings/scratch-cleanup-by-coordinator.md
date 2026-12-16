## Common Pitfalls

### [2026-12-16] A reuse rule for pytest's `--basetemp` could be read as pointing it at the worker's whole scratch folder, which pytest empties
- **Context**: scratch-cleanup-by-coordinator, the independent review of the rule that a worker reuses one `--basetemp` folder and clears it after a green run.
- **Finding**: The worker preamble said "point a test run's temporary folder at the one folder your brief names", and the brief template's Scratch folder line begins "the one folder the worker puts scripts, fixtures, captures, logs, clones and its test runs' `--basetemp` folder in". pytest 9.1.1's `TempPathFactory.getbasetemp` calls `rm_rf` on a given `--basetemp` before the run, so a worker that read the two together would empty its own scratch folder, scripts, logs and checkpoint included, at every run, and the `&& rm -rf <folder>` would remove it after a green one. The same reuse also empties a failing run's tree at the next run, which the rule said stays until read.
- **Impact**: A rule that reuses a folder a tool clears must name that folder as one of its own that holds nothing else, never the parent the brief names, and say what the clearing does to the evidence the rule keeps (read a failing run's tree before the next run).
- **Category**: pitfall
- **Entity**: LAK-S029, LAK-S028
- **Home**: skill:agent-delegate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md section 2; plugins/orchestration/skills/orchestrate/references/scratch-cleanup.md section 3
- **Scope**: durable

### [2026-12-16] A new threshold for a check passed every gate while a sibling skill of the same pack set another number for the same check
- **Context**: scratch-cleanup-by-coordinator, the independent review of the disk check before a wave.
- **Finding**: The new reference set "below 10 GB free, do not start the wave", while `initiative-planner`'s operating rules said "start no wave below a floor of 3 GB free" and named one janitor session to delete a wave's scratch folders, which the new rule's "never another session's folders" forbids. Between 3 and 10 GB the two rules gave opposite orders, and no test compares them; `git grep -n -E '[0-9.]+ ?GB' -- plugins` found the older floor at once.
- **Impact**: Before adding a number to a rule, search the pack for the same unit and the same check's verb (`floor`, `free disk`, `janitor`, `before a wave`), and make one place hold the number while the others point at it.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S036, LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/initiative-planner/references/operating-rules.md section 4
- **Scope**: durable
