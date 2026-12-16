## Common Pitfalls

### [2026-12-16] A file a hook opens to read can be a named pipe, and a plain open then waits until the host kills the hook
- **Context**: compaction-reorientation-card, reading the hook's switch file in an adopter's project.
- **Finding**: A reader put a FIFO where the switch file goes: the hook's `open()` waited for a writer, and the host killed it at its 10-second timeout, at every compaction. The hook now opens every file it reads without waiting (`O_NONBLOCK`) and reads it only when `fstat` says it is a regular file within a size cap. The README reminder hook still opens its switch file with a plain `open()`.
- **Impact**: In a hook, open a file the person controls with `O_NONBLOCK`, check `fstat` for a regular file and a size cap before reading, and test it with a FIFO in place of the file.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: plugins/core/hooks/reorient_after_compact.py `load_switch`
- **Scope**: durable

### [2026-12-16] A hand-off name is matched by its whole slug, never as a suffix
- **Context**: compaction-reorientation-card, finding the newest note of a review-start record's task.
- **Finding**: The spec's glob `*-<slug>.md` also takes `<date>-other-task-four.md` as a note of `task-four`, and that note's `Safe to close: yes` would close the wrong record. The hook matches `<date>-<slug>.md` or `<date>-<slug>--<part>.md` whole; a mutant that matches by suffix fails `test_tc02_with_no_note_for_the_session_the_newest_three_open_records`.
- **Impact**: Match a note's file name with the date and the whole slug, as the hand-off lint's name rule does, never with a glob that ends in the slug.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: plugins/core/hooks/reorient_after_compact.py `NOTE_NAME`
- **Scope**: durable

## External Service Quirks

### [2026-12-16] git writes a new linked worktree's .git file first and its checkout after, and a move writes it again
- **Context**: compaction-reorientation-card, telling whether `AGENTS.md` changed after a task started, in a linked worktree made later.
- **Finding**: In one `git worktree add` of this repository, `AGENTS.md` and `CLAUDE.md` were modified 0.01 s after the worktree's `.git` file and `uv.lock` 0.21 s after it, so every file of a new worktree looks changed after the `.git` file's time. `git worktree move` writes the `.git` file again, so that time is not the worktree's birth.
- **Impact**: "Changed since the worktree was made" needs a margin after the `.git` file's time (the card takes 60 s), and a check that must see edits made in the worktree's first minute, or before a move, needs another source of time.
- **Category**: external-api
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: plugins/core/hooks/reorient_after_compact.py `CHECKOUT_SECONDS`
- **Scope**: durable
