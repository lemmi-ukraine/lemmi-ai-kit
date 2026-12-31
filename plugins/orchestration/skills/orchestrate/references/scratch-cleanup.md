# Scratch cleanup: the coordinator removes what its work no longer needs

Read this before you write the first brief, at each worker's return, at the task's close and when
you start or take over an initiative another coordinator worked on (section 7). The
session that dispatches the work owns its leftovers: the scratch copies, test-run trees and worktrees
that it and its own workers made. In one coordinator's scratch area they reached 88 GB: about a dozen
test-run trees of about 2 GB each that full test runs left behind, 171 repository copies and 11
virtualenvs. The disk fell to 2.9 GB free and another session's gates could not run. The same day a
second coordinator freed 2.7 GB of handed-over worktrees and 4.8 GB of its own scratch by hand
(observed once, 2026-12-16). Every number below is a starting value, uncalibrated. The commands are
POSIX shell (on Windows, Git Bash); a PowerShell host needs its own equivalents, not given or run here.

This adds a duty and loosens no safeguard. Before any `git worktree remove`, the checks of
[`parallel-session-safety`](../../parallel-session-safety/SKILL.md) § 11 apply; retiring an
initiative's tracked artifacts and specs is [`initiative-cleanup`](../../initiative-cleanup/SKILL.md)'s,
which partitions every target into tracked, untracked and ignored files first (its Step 3). A sweep never runs `git clean`, `git stash`, `git reset`, `git checkout -- <path>` or
`git restore`, and never uses "Discard changes": it removes folders by path and worktrees by
`git worktree remove`, and changes no file in a checkout someone works in.

## 1. Ownership

- Your scratch area is one folder you make for the task and no other session writes in; never a
  folder sessions share, such as a project's whole `.ai/tmp/`.
- Every brief names the scratch folder its worker writes under: one folder per worker, inside the
  coordinator's own scratch area, plus any worktree the brief lets it create. Write each into your
  checkpoint when you dispatch, so the list of what you may delete exists before anything is deleted.
- Delete only what you or your own workers created, as that list shows, and what a closed
  coordinator's close record or hand-off names for you to remove (section 7). Never another session's
  folders, the shared checkout, or anything the operator keeps: a backup branch or ref, a postponed
  worktree, a folder a hand-off names as kept.
- When you are unsure whose a path is, or whether it is still needed, report it with its size and
  ask. Do not delete it.
- **A container, an image or a volume carries a name or a label that says whose it is:** a name that
  begins with the task's slug, `--label task=<slug>`, or `-p <slug>` for a Compose stack. It goes by
  that name or by its id, a scratch container together with its unnamed volumes
  (`docker rm -f -v <name>`). Nothing goes through a command that cleans the whole machine:
  `docker system prune`, `docker volume prune` and `docker rm $(docker ps -aq)` take a neighbour's
  stopped container, or the data it left, for rubbish. Without a name nobody can clean up at all: on
  one machine 78 volumes had piled up, and only the time each was made hinted at its owner.

## 2. When

a. **After each worker returns** and its result is verified: the containers it started, and its
   throwaway copies, such as scratch clones, review copies, `git archive` exports, and the test-run
   trees of green runs. A scratch clone is deleted only when `git status --porcelain` in it prints
   nothing and every commit in it is on the remote or saved as a patch in a kept place; otherwise it is
   kept and reported. A failing run's tree stays until someone has read it, then goes. A patch, a log
   the verification cites, a checkpoint, and a capture or export a result was computed from that cannot
   be fetched again (`initiative-cleanup` § 4c) are results, not scratch: they stay where the brief put
   them.
b. **When a branch is handed over and its tip is on the remote:** remove its worktree with
   `git worktree remove <worktree>`, never with `--force`; the branch is never deleted. First check:
   - `git ls-remote origin refs/heads/<branch>` prints the commit that
     `git -C <worktree> rev-parse HEAD` prints;
   - `git -C <worktree> status --porcelain` prints nothing (the remove refuses a worktree with
     modified or untracked files, but say so rather than find out);
   - `git -C <worktree> status --porcelain --ignored` lists the ignored files as `!!` lines, and the
     remove deletes them with no warning: copy what is still needed, such as a usage ledger folder, a
     local settings file or a spec or task file the project keeps out of git, to a kept place first.
c. **At the task's close:** a last sweep of your scratch area. Results that the operator or the
   records still need (2a) stay, and the scratch area itself goes only when it holds none of them.
   The close record gives its size before and after (`du -sk <scratch area>`) and each path kept,
   with its reason and who removes it (section 7). When the area stays, give it to
   post-task-review's `close_state.py`, with Core 1.5.0 or newer, as `--scratch "<scratch area>"`:
   the close line then says what it still holds.

## 3. Prevention

- A brief that runs the test suite points the runner's temporary folder (pytest's `--basetemp`) at
  one folder of its own inside the worker's scratch folder, never the scratch folder itself, and
  clears it in the same command as a green run:
  `<test command> --basetemp <folder> && rm -rf <folder>`, both paths written out. Overlapping test
  runs each take their own `--basetemp` folder; two runs never share one. pytest deletes that
  folder's contents when a run starts, so it holds nothing else and a run that follows another in
  the same folder mixes nothing with it; read a failing run's tree, which the `&&` keeps, before the
  next run.
- No new clone or virtualenv per run where an existing one will do. Reuse the worker's clone and its
  environment between runs; make another only when a check needs a pristine tree, and remove it when
  that check has its verdict.

## 4. Disk check before a wave

Before a wave of builders or of full test runs, read the free disk: `df -Pk <scratch area>` (the
fourth column is free space in 1K blocks). Below 10 GB, remove your own leftovers first (section 2)
and read it again. If it is still low, tell the operator, with the reading and your largest folders
(`du -sk <scratch area>/*`), and do not start the wave. Read it too before a single clone with its packages,
an export, an image or a data set: outside a wave these fill a shared disk one by one. A worker's own stop floor stays the one its
brief names.

**A database dropped in Docker gives the host no disk back.** Docker Desktop on Windows keeps its data
in one virtual disk (`AppData/Local/Docker/wsl/disk/docker_data.vhdx`), which grew by 13 GB in about an
hour under synthetic databases of 2 to 4.6 GB each and kept its size when one was dropped, while the
host's free space fell from 22 GB to under 1 GB in that session (observed once). So the brief of a
worker that builds large data states says: never copy a large table or its database (a
`CREATE DATABASE ... TEMPLATE` copy costs the host its size); measure inside a transaction that is
rolled back, and turn one state into the next in place; read the free space of the drive that holds
that file before each build, export or smaller copy, and stop below the brief's floor (start with
2 GB); remove the container with `docker rm -f -v`, or its anonymous volume stays (1.4 GB here). Only
compacting that disk, with Docker and WSL shut down, frees the space, and that decision belongs to the
operator, never to a worker.

## 5. The delete itself

- Delete by a literal path written out in the command; a folder that
  `mktemp -d <scratch area>/<name>.XXXXXX` made is deleted by the path it printed. Never `rm -rf` a
  variable: a host's safety check can refuse it, and one unset or set in an earlier command deletes
  the wrong folder, or nothing, without a word. One exception, inside a script file: its own EXIT trap
  may remove the folder that its own `mktemp -d` printed, after a check that the value is not empty and
  is a folder: `trap '[ -n "$tmp" ] && [ -d "$tmp" ] && rm -rf -- "$tmp"' EXIT`.
- Before deleting, check the target is inside your scratch area: resolve both paths (`pwd -P` inside
  each, or `realpath`) and go on only when the target's resolved path starts with the area's, followed
  by `/`. A path that does not resolve is not deleted, and the area itself is not deleted while a
  worker may still write in it.
- Before you trust a script's own deletion guard, fire it with `echo` in place of `rm` at a traversal
  path, which it must refuse, and at the exact paths the run records, which it must accept. In a
  `case` pattern `*` also matches `/`, so `"$T"/tmp.*)` accepted `$T/tmp.x/..` and deleted the whole
  temporary area.
- **A delete that stops part-way.** On Windows, `git worktree remove` and `rm -rf` can stop part-way
  on a file another process holds open, such as an editor, an indexer, a virus scan or a test run
  still going, and leave part of the folder. Do not add `--force` and do not end a process you did
  not start. Report what is left, with its path and size (`du -sk`), and retry once the holding
  process has ended. If `git worktree list` still shows the worktree, run the same
  `git worktree remove` again and report a refusal rather than force it; if it no longer shows it,
  delete what is left by the literal path the worktree had, after the resolved-path check above with
  that path in place of your scratch area. Not tried on Windows.

## 6. What workers return

Every worker's return says what it leaves on disk, with sizes from `du -sk`: its scratch folder, any
worktree it made and any test-run tree it kept. A return without them gets one follow-up question
before the sweep.

## 7. What outlives you

A coordinator that closes without naming who removes its leftovers leaves them to no one: a closed
planning session's scratch area of 88 GB was found by a later coordinator of the same initiative
only by chance, and removed with the operator's yes (observed once, 2026-12-16).

- **At your close,** list in your close record or hand-off every scratch path and worktree you leave
  behind, each with its size, why it stays, and who removes it and when; write "none" when nothing
  stays. A worktree whose branch is not yet on the remote goes to the session that pushes the
  branch, and what you hand that session says so; it removes the worktree after the push under the
  checks of 2b.
- **When you start or take over an initiative,** read the close records and hand-offs of its earlier
  coordinators and remove what they list for you once the time or event each entry names has come,
  under the checks of 2a, 2b and section 5, with the listed scratch area in place of yours. Report
  anything else they left, with its size, and remove it only with the operator's yes. A session that
  still runs keeps its own, listed or not.
