<!-- handoff-contract: v3 -->
# Hand-off: {slug}

<!--
STUB, the first write of a delegated session: create this file at the hand-off path the brief names,
before any precondition, with an operation that fails if the path exists. Keep line 1, or put the
line 1 of your project's `.ai/templates/handoff.md` there if it pins another version. Replace each
example value from the brief. `Task:` is the slug of that path, its file name between the date and
`.md` (or `--{part}`, when it has one). `Sessions:` copies the ids of every note of this task you were
given, then ends with your own id, which `Written:` names too: on Claude Code the value of
`CLAUDE_CODE_SESSION_ID`; where that is empty, the name of your transcript file in the project
folder, or the id in a task-output path or a workflow journal's `sessionId`, never the folder that
holds your scratchpad. A failed precondition sets Status to `blocked`, with the reason and what would lift it after a
dash; then move this file to `{YYYY-MM-DD}-{slug}--stopped.md` (`stopped` takes the place of a part; `--stopped2` when that is
taken), so that the brief can start again.
The seeded hand-off template shows every section and ledger line in full.
Under Durable anchors, give the brief or note you were given, and each document it names that you must read and not change,
a `Digest:` line, which `lint handoffs --print-digest <path>` prints. Run `lint handoffs <this file> --check-digests` (exit 0)
at each milestone and before any branch, apply or commit step: exit 1 names an input that changed under you or a finding of this
note's own lint, exit 2 one gone or unreadable. Read a changed input again before you record its digest again.
-->

Task: example-task
Sessions: example-session-id
Written: 2026-01-01 09:00 by example-session-id
Lessons: not run - not started
Delegation: none, because not started
Safe to close: no - not started

## Scope
- **In (may change):** the slice the brief names

## Durable anchors
- Branch and commit: `chore/example-branch` at `abc1234`
- Digest: `docs/example-brief.md` `sha256:0000000000000000000000000000000000000000000000000000000000000000`

## Preconditions
- `git rev-parse --abbrev-ref HEAD` -> `chore/example-branch`

## Verification
- `<the brief's definition-of-done command>` -> <its expected result>

## Status
**Status:** in-progress - not started

## Continue
Not started. A new session reads the brief that named this path and begins there.

## Orchestrator summary
Not started: this file only holds the path for the session that wrote it.
