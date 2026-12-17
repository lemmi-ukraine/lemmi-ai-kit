## Common Pitfalls

### [2026-12-16] A rule that hands a delete to a later session carried the list but dropped the conditions its writer kept the items under
- **Context**: orphaned-scratch-remover, the independent review of `scratch-cleanup.md` section 7, where the coordinator that takes over an initiative removes what its predecessors' close records list for it.
- **Finding**: The take-over bullet said to remove what is listed "under the checks of 2b and section 5". 2b checks a worktree's tip against the remote; section 5 checks a path. Neither is 2a's check that a scratch clone has no commit missing from the remote, which is exactly the kind of item a predecessor keeps and lists, and the bullet did not bind the "when" each entry names, so an item kept until a failing tree was read or a branch was pushed could go at take-over. Its one guard for a running session sat after a semicolon in the sentence about unlisted items, so it read as covering only those.
- **Impact**: When a rule moves a delete from the session that made something to a later one, carry every condition the first session's own rule would have applied (each check by its section, and the named time), and put a running-session guard in its own sentence that covers listed and unlisted items alike.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S029, LAK-S032
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/scratch-cleanup.md section 7
- **Scope**: durable

### [2026-12-16] A written-out `--basetemp` path in an always-loaded command list is a folder every session that copies it shares
- **Context**: orphaned-scratch-remover, the independent review of the pytest line that `AGENTS.md` and `docs/working-on-the-kit.md` moved from `T=$(mktemp -d)` and `rm -rf "$T"` to `--basetemp /tmp/kit-pt && rm -rf /tmp/kit-pt`.
- **Finding**: The new form works for one run: in a scratch project a green run removed the folder, a red run kept its failing test's file, and the next run emptied it. Two runs that overlap on the same written-out folder do not: a 6-second test went red when a second run started on the same `--basetemp` 3 seconds later (pytest empties the folder when a run starts) and its green `&& rm -rf` followed. The `mktemp -d` form gave each run its own folder and deleted through a variable; the literal form deletes by path and gives every session that copies it one shared folder, while the comment above it says "your own folder".
- **Impact**: A command meant to be copied must be safe when two sessions copy it at once: a literal temporary path in it needs a name each run makes its own, or a line that says the shown path is an example to replace, beside the command itself.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S028
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md section Commands, the pytest line
- **Scope**: durable
