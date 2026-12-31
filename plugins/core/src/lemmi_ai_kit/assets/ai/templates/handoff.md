<!-- handoff-contract: v3 -->
# Hand-off: {slug}

<!--
HOW TO USE (delete this comment and every instruction line before you hand over; only the line under Continue that begins
"Did you build this work" stays, because it speaks to a later session)
- Copy to `.ai/handoffs/{YYYY-MM-DD}-{slug}.md`: the date is the day you write it, `{slug}` the slug on the `Task:` line. A second
  note of the task that day goes to `{YYYY-MM-DD}-{slug}--{part}.md`, `{part}` 1 to 12 lowercase letters or digits. Keep line 1,
  the version label, as it is.
- The six lines under this comment are the ledger: keep each once, above the first `## ` heading (in this template, `## Scope`) and
  outside any comment or fence.
  - `Task:` the task's slug, the same slug as its task file, its spec folder and this note's file name: 2 to 5 words of
    lowercase letters and digits joined by `-` (`^[a-z0-9]+(-[a-z0-9]+){1,4}$`), at most 40 characters, never renamed.
  - `Sessions:` every session of the task, separated by commas, this one last. A session's id is the value of
    `CLAUDE_CODE_SESSION_ID` on Claude Code; where that is empty, the name of its transcript file (`<id>.jsonl`) in the
    project's folder under `~/.claude/projects/`, never the name of the folder that holds its scratchpad, which in one
    harness was not the id. Copy the `Sessions:` ids of every note of this task you received (a predecessor's, a peer's
    return), then add your own; a forked session adds its new id; a sub-agent adds nothing to its
    parent's note, and one that writes a note of its own ends `Sessions:` with the label its brief names, or a label of 8 or
    more letters, digits, `_` and `-` that starts with a letter or digit, which its `Written:` names too.
  - `Written:` `YYYY-MM-DD HH:MM by <id>`: the local time you write this note, and your own id, which `Sessions:` lists.
  - `Lessons:` `none` (the lessons step found nothing new), `not run - <reason>`, or the entries you appended,
    `[YYYY-MM-DD] title; [YYYY-MM-DD] title`, each copied from its heading in your learnings store file without the `### `.
    If your brief bars the store and names another writer: `not run - drafted for <writer>`, each draft kept in Status, under Not done.
  - `Delegation:` `none, because <reason>`, or the pieces you handed to sub-agents, `<piece>; <piece>`.
  - `Safe to close:` `yes`, `yes - <note>`, or `no - <what is still running or not committed>`, as post-task-review's `close_state.py` prints it.
    When it cannot measure, it exits 2 and says why. First correct a path it refused (a wrong name; with files of several repositories,
    each one gets its own `--repo` before its `--paths`, this one too; a file of none is left out) and run it again. Only when it still
    cannot measure, write `no - close state unknown: <first line of its error>`, never a `yes`. A git-ignored path is named in its notes and still measured.
- This folder is gitignored and never committed: a hand-off is a POINTER. A fact that must outlive it goes to git (a task file,
  a doc, a code comment) and a lesson to the learnings intake, each only NAMED here; a memory note may hold status, never a lesson. Never paste a credential or token.
- Write a figure with the time you measured it; the receiver re-derives it. Preconditions and Verification are commands with
  `-> expected result`, never prose.
- Under Durable anchors, give each document the receiver must read and must not change (the spec, the plan, a brief, the note
  you continued from) a `Digest:` line, which `lint handoffs --print-digest <path>` prints: the path relative to the project
  root and the sha256 of its bytes, CRLF read as LF. Never one for a file the receiver will change, a results path or this
  note. A note that names no such document deletes the example `Digest:` line and the first precondition.
  Digest only what stays frozen after the hand-off (a review, a dated record): a checkpoint the receiver appends to
  breaks its digest at the first append, so cite its section heading instead.
- Whatever script, probe or input file the receiver must run or open goes into the task's own folder, its paths worked out as it runs;
  run that copy once yourself and point to it. Scratchpad and OS temp paths only show what happened, never how to act,
  since the next session gets a different directory and this one is cleaned out.
- Preconditions run `git rev-parse` on every branch the note names as a base, and `gh pr list --state open --limit 1000`, each
  with the value it expects: a base that moved is a re-plan of the build and the push order before any patch work.
- A session that has already started its successor writes Continue as `Running: <session name> (<id>); open it with
  claude attach <id>; do not paste this note into a new session`, so the same prompt never starts two sessions.
- A hand-off that a new session is to take up names its successor stub in Continue: the file that this new session creates first, so
  that only one session can take the task. Write its absolute path: `{YYYY-MM-DD}-{slug}--{part}.md` in the folder of this note,
  with today's date and a `{part}` that no note of the task has today. Leave the file for the new session to create.
- CLAIM, for the session that receives a note with a successor stub: before any precondition, create that file with the command
  under STUB FORM at the end of this template. It is your first write. It records your session's name, its id and the time it
  started, and it fails when the file is there already, so of two sessions that start from one note, one gets the file and the
  other an error. The lint then lists your own stub if it runs in the project that holds the note (from a linked worktree, add
  `--project <that project's root>`): that line is expected; any other later or same-day note is the one to read before you go on.
  - While you hold the task, read the stub again before your first change or outward step (a push, a pull request) after any
    pause (a restart, a resumed session, a wait for a person or a job), at each milestone, before each commit and before you
    hand over. A `reclaimed by` line below your `Running:` line or your own `reclaimed by` line, dated 10 minutes or more after
    the UTC time on that line, means another session has taken the task: stop, change nothing, and report that this session may
    be closed: while it is open, later sessions count it as a holder. A line dated sooner is a session that lost the race to
    you. If the stub holds no such line of yours, stop and report the same.
  - When you hand over, write your own note over the stub in the same file: it keeps its name, whatever the day.
- RECLAIM, when that file is there already and you did not write it: another session has taken the task. Read the file. Its holders
  are the session on its `Running:` line and every session on a `reclaimed by` line.
  - Stop, change nothing and report when any of these is true: a holder is in your host's list of live sessions (in Claude Code,
    `claude agents --json`); you cannot read that list, or a holder is of a kind it cannot show, and the person who runs your
    sessions has not told you its holders are gone; its holder has written a full note in place of the stub (`reclaimed by` lines do not count), and that note is the one
    to follow now.
  - Otherwise its holders are gone, and you may take the task with the one command below. It adds your line to the file only when
    no file of the task changed in the last 30 minutes (a starting value, uncalibrated), and then prints nothing; else it prints
    the files that changed, or an error when it could not look: stop, change nothing and report. `<each Scope path>` is each
    path the note's Scope names, absolute, in the tree where the holder works, between `'` quotes; a path that is not there is
    no change.
    `( [ -f '<stub path>' ] || { echo 'no stub at that path' >&2; exit 2; }; set --; for p in '<stub path>' '<path of the note you received>' <each Scope path>; do if [ -e "$p" ]; then set -- "$@" "$p"; fi; done; f=$(find -H "$@" -type f -mmin -30) || { echo 'the look failed: stop and report' >&2; exit 2; }; if [ -n "$f" ]; then printf '%s\n' "$f"; exit 1; fi; printf '\nreclaimed by %s at %s\n' '<session name> (<your id>)' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> '<stub path>' )`
    Then read the file again. The task is yours only if your line is the first `reclaimed by` line after those you found before;
    otherwise stop, change nothing, and report that this session may be closed: while it is open, later sessions count it as a holder.
- Status is one of `in-progress`, `blocked` or `ready-for-review`, then text after a dash. A note nobody has started reads
  `in-progress - not started`; work stays `ready-for-review` until the reader has run Verification, never "done".
- When Status changes, and after each push or post, write Status, Continue and the summary anew, then search the whole note, its
  ledger lines too, for what is now false: a word on the state, a count, a checksum. The lint does not see it: a note passed
  while eight of its other lines spoke against its new Status.
- Check it before you hand over: run the support CLI's hand-off lint (`lint handoffs <this file>`) on this one file -> LINT PASSED,
  and `1 under v3` in the line above it (`0 under v3`: line 1 is not the label, so most of this form was not checked;
  `0 under` a higher number: the kit has a newer form than this copy);
  when it records a digest, also `lint handoffs <this file> --check-digests` -> LINT PASSED. In the first precondition, write the
  absolute folder of the Core plugin you ran it from in place of `${CLAUDE_PLUGIN_ROOT}`, which a receiver's shell may not set, and
  the project's absolute folder in place of `<absolute project root>`.
- Optional sections go after the last required one: Error history and Files changed (see the end).
-->

Task: example-task
Sessions: example-session-id
Written: 2026-01-01 09:00 by example-session-id
Lessons: none
Delegation: none, because <reason>
Safe to close: no - <reason>

## Scope
- **In (may change):** {the one slice, and the files or folders it may touch}
- **Not in (must not change):** {what this does not cover: files, repositories, decisions that stay untouched}
- **Rules:** {path of the shared rules file for this work, if any; reference it, do not copy it}

## Durable anchors
- Branch and commit: `chore/example-branch` at `abc1234`
- Read first, in this order: `docs/example.md`, `.ai/handoffs/2026-01-01-example.md`
- Digest: `docs/example.md` `sha256:0000000000000000000000000000000000000000000000000000000000000000`
- Where the results live: `docs/example-results.md`

## Preconditions
- `uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint handoffs <this file> --check-digests --project "<absolute project root>"` -> LINT PASSED, exit 0; run it again at each milestone and before any branch, apply or commit step
- `git rev-parse --abbrev-ref HEAD` -> `chore/example-branch`
- `git status --porcelain` -> save it as the start snapshot; lines already there belong to someone else

## Verification
- `<command that proves one claim of this hand-off>` -> <the expected result, with its exit code>
- `<second command>` -> <result>

## Status
**Status:** in-progress

- Gates, one line each, including the ones not run: `<gate>` done, evidence `<path or command>` | NOT run, because <reason>
- **Not done:** <every item left over, with its owner; one that waits for something to happen names who brings that about, else it says dropped; a commit, the lessons, the review or the close left to the next reader is listed here by name, never implied>
- Blocked on: <a decision or an event, if any, and the step that makes the missing result once it is there, or "no step makes it yet">

## Continue
Paste into a NEW session opened in `<folder>`: `Read <absolute path of this file> and follow it.`
Successor stub: `<absolute path of the folder of this file>/<YYYY-MM-DD>-<slug>--<part>.md`. The new session creates it before any precondition, as CLAIM in `.ai/templates/handoff.md` says. If it is there already, another session has taken the task: do what RECLAIM there says.
Next step: <one sentence>. Stop at <where the receiver stops and reports, by reference to the one file that holds that rule>.
Did you build this work, under any task name? Put `Built: <your branch> at <your commit>` in place of this line.

## Orchestrator summary
<At most 10 plain lines for the reader who will not open the rest: what was done, what was found, what is open, what the reader decides. No table, no ids, no jargon.>

<!--
OPTIONAL SECTIONS (copy the ones you need above this comment)

## Error history
- <what went wrong, what it cost, what fixed it; one line each>

## Files changed
- `<path>` <time> <what changed>
-->

<!--
STUB FORM (the command that CLAIM, in the first comment, tells the receiving session to run; a finished note leaves it out)
- Fill in every `<...>`. `<stub path>` is the absolute path Continue names. `<session name>` is the name your host lists this session
  under, or a short one you choose. The branch and the commit are those of the note you received. Where a value stands between `'`
  quotes, here or in a command of RECLAIM, write each `'` in it as `'\''`.
- Run the whole command in zsh, bash or another POSIX shell. On Windows run it in Git Bash: PowerShell does not read it.
- An error which says that the file exists, or that it cannot be overwritten, means the task is taken: go to RECLAIM. After any
  other error you have claimed nothing: correct what differs from this form or from the path Continue names and run it again, or
  else stop and report. Never create a folder for the stub: the note you received is in its folder.
- Never create the stub with a file-writing tool: it can replace the stub of another session without an error.

( set -C; cat > '<stub path>' ) <<'STUB'
<line 1 of this template>
# Hand-off: <slug>

Task: <slug>
Sessions: <ids on the note's Sessions line>, <your id>
Written: <local YYYY-MM-DD HH:MM> by <your id>
Lessons: not run - not started
Delegation: none, because not started
Safe to close: no - not started

## Scope
- The scope of the note I received: `<path of the note you received>`

## Durable anchors
- Branch and commit: `<branch>` at `<commit>`

## Preconditions
- `git rev-parse --abbrev-ref HEAD` -> `<branch>`

## Verification
- `lint handoffs <stub path>` -> LINT PASSED

## Status
**Status:** in-progress - not started

## Continue
Running: <session name> (<your id>), started <UTC YYYY-MM-DD HH:MM> UTC (`date -u`); do not paste this note into a new session.

## Orchestrator summary
Not started: this file holds the task for the session that Continue names.
STUB
-->
