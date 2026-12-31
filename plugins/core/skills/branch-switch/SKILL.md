---
name: branch-switch
description: >
  Safely stash current changes, switch to a target branch, and optionally apply
  the stash. Handles conflict detection, dirty worktree warnings, and stash
  management. Use when the user says "switch branch", "checkout to", "stash and
  switch", "apply stash", or provides branch-switching git commands. Also invocable by the model
  when a task requires working in a branch it does not currently have checked out — see
  "Before every switch" for the mandatory backup and the question about other people's unsaved files.
argument-hint: "<target-branch> [--apply-stash] [--no-stash]"
metadata:
  type: task
---

# Branch Switch — Safe Branch Switching with Stash Management

## When This Skill Activates

- User says "switch to branch X", "checkout to X", "stash and switch"
- User provides a sequence like "stash, checkout X, apply stash"
- User wants to move work-in-progress to a different branch

## Safety First

Branch switching with uncommitted changes is a **high-risk operation** that can
cause data loss. Always:

1. Check for uncommitted changes BEFORE any git operation
2. Ask before anything happens to an unsaved file that this session did not write
3. Confirm before applying stash if there are potential conflicts
4. Never force-checkout or discard changes without explicit user approval

## Before every switch — a backup, and whose files these are

This holds for a switch that the person asked for as much as for one you decide on. One folder held **617
untracked files, 46 stashes, and a parallel session that moved `HEAD` mid-task** (2026-08-08).

**When anything is unsaved, run this first,** with each file that this session changed or made behind
`--mine`. The step is not skippable, and it costs one command:

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/pre_switch_backup.py" <target-branch> --mine "<file>" "<file>"
```

**Run it in the repository whose branch moves.** It reads the one around the current folder and names it
in its first line. In a folder with several repositories put `cd "<repository>" &&` in front, in the same
call, name the files from there, and give each git command of this page its `-C "<repository>"`. Started
above them, the script sees nothing of what stands unsaved inside.

Name a renamed file by both its names and a deleted one by its old name. What a merge of your own brought
in is yours too (`git diff --name-only HEAD...MERGE_HEAD`). A file you are not sure of is not: after a
compaction look in your checkpoint and in this session's own calls, never at a file's time, which any
stash or checkout resets. With no file of your own, leave `--mine` out.

It writes a new folder under the git directory that all worktrees share and prints its path as the last
line; a non-zero exit means there is no backup, so do not switch. It saves the tracked and staged diffs,
one patch of both against `HEAD`, the names of all unsaved files, the stash list and HEAD, and says what
it does not: the contents of untracked files, ignored files and changes inside a submodule. An `UNMERGED`
line (a merge stopped at a conflict) says how to restore the files it names. Then **report the backup
path, and that line, to the user before switching.** A backup nobody knows about is not a backup.

**A line `NOT NAMED AS YOURS` stops the switch until the person has answered,** one that git would let
through as well: git carries such files along without a word, and the branch still moves under whoever is
writing them.

1. **Look for another session.** `"${CLAUDE_CODE_EXECPATH:-claude}" agents --json` lists the ones that run
   now, each with its `cwd`. A chat file of this folder below `~/.claude/projects/` that is not yours and
   was written within the last hour says the same. On another host, ask the person.
2. **Ask once, for all the files together, for the way there and the way back.** Name each one and say what
   you found; they can be the person's own edits, too. Offer to read the other branch in place, without a
   switch (below), or to wait until whoever wrote them has saved them. Taking them along, or stashing them
   by name, is the person's to allow. A request that says already what becomes of them ("stash my edits and
   switch") is the answer, unless you found another session. In a team project's own folder offer a
   worktree under `.ai/tmp/changes/` as well, and take no project rule and no brief for the answer. Ask
   again only about a file that the answer did not cover.
3. **Nobody there to answer?** Then no switch. Read in place what the task needs, write the question down
   for the person, and go on with what needs no switch.

Without that line there is nothing to ask about the unsaved files of the repository in the first line.

### Model-initiated switches — the extra gate

**A switch that nobody asked for needs leave in writing:** a rule of the project, or your brief. Without
one, read in place or ask. Two refusals are absolute for it — stop and hand back to the user:

| Condition | Why | Check |
|---|---|---|
| Another worktree holds the target branch | git refuses the checkout | `git worktree list` |
| The switch is part of a cascade, rebase, or force-push | Boundary operation — `lemmi-ai-kit-orchestration:parallel-session-safety` §10 | any of those in the plan |

That boundary route requires the orchestration plugin. If it is not enabled, report
the prerequisite before any cascade; an ordinary branch switch does not require it.

**Prefer not switching at all.** Most work that seems to need a checkout does not: `git show
<ref>:<path>` and `git ls-tree` read any branch's content in place, and an existing worktree can be
addressed with `git -C <path>`. Reach for a switch only when you must *write* to a branch, and never
create a new worktree to avoid one unless the project's isolation rule provides one
(`lemmi-ai-kit-orchestration:parallel-session-safety` §11).

## Pipeline

### Step 1 — Assess Current State

Run these commands to understand the current situation:

```bash
git status --short
git stash list
git branch --show-current
```

Report to the user:
- Current branch name
- Number of modified/untracked files (if any)
- Existing stashes (if any)

If there are NO uncommitted changes, skip to Step 3. Else take the backup above, and settle a
`NOT NAMED AS YOURS` line with the person before you go on.

### Step 2 — Stash only what stands in the way

1. **Show what is unsaved** — list the modified files and **count the untracked ones**
   (files, not `git status --short` lines: a new directory
   is one line there; `:/` counts the whole repository, not only the current directory, and
   `--no-literal-pathspecs` keeps it doing so where `GIT_LITERAL_PATHSPECS` is set: without that
   switch the count there is 0):
   ```bash
   git --no-literal-pathspecs ls-files --others --exclude-standard -- :/ | wc -l
   ```
2. **Stash nothing in advance: go on to Step 3.** git carries an unsaved file along when both branches
   hold the same version of it. When they do not, it changes nothing, refuses, and names every file in
   the way: come back here with that list, or, with `--no-stash`, show it and stop. An unsaved deletion is
   the exception: git goes through, and the file is back as the target branch has it.
   - **A changed file:** stash it by its name, and nothing else:
     ```bash
     git stash push -m "WIP on {current-branch}: {brief description of changes}" -- "<file>" "<file>"
     ```
     It fails for a staged rename or deletion (`pathspec ... did not match`). Take that out of the index
     first, `git restore --staged -- "<old>" "<new>"`; then the stash with both names, and with
     `--include-untracked` before the `--`.
   - **An untracked or an ignored file:** copy it to `moved-aside/<its path from the top of the tree>` in
     the backup folder (run the script first when there is none yet), compare the copy (`cmp`), and only
     then delete it from the tree. The script lists no ignored file: ask about one that this session did
     not make. Say what went where, and put it back when you return to the first branch.
   - **A file under `RUNS AS A HOOK`** is neither stashed nor moved before the person agrees, your own too:
     with its file gone, the host can refuse every tool call of every session here.
3. **The person asked to put the work away** ("stash and switch"): the same command, with this session's
   files by name and `--include-untracked` before the `--` for the new ones. Never without names: a stash
   of the whole tree takes a neighbour's files away while they are being written.
4. **Check it:** `git stash list | head -1` shows the new stash, and `git status --short` no file of the
   list any more. When the stash is there and a file of the list still shows (a program held it open), that
   stash holds everything: tell the user, and do not stash again.

While a merge is open git refuses the switch, and at a conflict the stash too (`needs merge`): tell the
user, and offer a commit once the conflicts are solved, or `git merge --abort`; never run the
`git merge --quit` of git's own hint, which drops the merge without a word.

### Step 3 — Switch Branch

When the target is a local branch behind its remote, run
`git -c credential.interactive=false fetch {remote} {target-branch}:{target-branch}` before the
checkout (the option makes git fail where a sign-in would wait unseen), so the tree changes once
and never passes through the old branch's tree: checking out a stale local `main` would have made
the shared tree 51 files short of the one the other sessions were using, and the pull after it
would have added them back. First confirm that nothing on the branch being left would be stranded:
`git merge-base --is-ancestor HEAD {remote}/{target-branch}` exits 0 when the switch is a pure
fast-forward of the files. The fetch moves a branch that is not checked out by fast-forward only:
in a scratch repository a diverged local branch made it exit 1 ("non-fast-forward") and left the
branch untouched.

```bash
git switch --no-overwrite-ignore {target-branch}
```

Run it as it stands (tried with git 2.39 and 2.55). Without `--no-overwrite-ignore` git replaces an ignored
file that the target branch tracks, such as a local settings file, and says nothing; with it, it refuses
and names the file. `git checkout <name>` cancels a merge that is solved but not committed; and when the
name is no branch here but a folder or a file, it overwrites the unsaved text in that path. Both exit 0.

If the branch doesn't exist locally:
1. Check if it exists on remote: `git branch -r | grep {target-branch}`
2. If remote exists: `git switch --no-overwrite-ignore -c {target-branch} origin/{target-branch}`
3. If not found anywhere: ask user if they want to create a new branch. Cut it with
   `git switch --no-overwrite-ignore -c {target-branch} --no-track origin/{base}` and push it by name
   (`git -c credential.interactive=false push -u origin {target-branch}`). Without `--no-track` the
   new branch tracks the base, and a bare `git push` is then refused when `push.default` is unset
   (git's `simple`) or goes to the base when it is `upstream`. Run `git config --show-origin
   push.default` before you write what a bare push would do: one such claim, made without it, was
   wrong and stood in three records

If git refuses because of unsaved files, nothing has changed yet: go back to Step 2 with the files it
names, then run the same command again. Never force it.

### Step 4 — Apply Stash (if requested)

Only apply stash if the user requested it (explicit `--apply-stash` or the user said
"apply stash" in their message).

1. **Look what is in it.** git puts every staged file into a stash, a neighbour's too, and another
   session's stash can lie on top of yours:
   ```bash
   git stash show --include-untracked --name-only --no-renames "stash@{0}"
   ```

2. **Try the merge first.** This touches no file and needs git 2.40:
   ```bash
   git merge-tree --write-tree --merge-base="stash@{0}^1" HEAD "stash@{0}"
   ```
   Exit 0: the changed files apply cleanly. Exit 1: the output names each file that would conflict; show
   them to the user and ask before you go on. With an older git, compare `git stash show --stat` with what
   the target branch changed. Two things are not in this trial: a file that is unsaved in the tree, where
   `git stash apply` itself refuses, and a new file of the stash. When one of that name is there already, the
   apply stops half-way with exit 1: settle that one first.

3. **Apply the stash** (keep it in the stash list as safety net). When every file in it is yours:
   ```bash
   git stash apply
   ```
   Else bring back only your own, by name, from the top of the tree:
   ```bash
   git diff --binary --no-renames "stash@{0}^1" "stash@{0}" -- "<file>" | git apply --3way
   git show --format= --binary "stash@{0}^3" -- "<new file>" | git apply
   ```
   Both refuse where unsaved text is in the way. `git restore --source="stash@{0}"` would write over it, and
   over what the target branch changed in the file. The first line also stages the file:
   `git restore --staged -- "<file>"` undoes that.

4. **Check the result**:
   ```bash
   git status --short
   ```

5. **If conflicts occurred**: inform the user and list conflicted files. Do NOT
   auto-resolve — let the user decide.

6. **If clean apply**: report success and ask if user wants to drop the stash:
   ```bash
   git stash drop "stash@{0}"
   ```

### Step 5 — Confirm Final State

Always end by reporting:
```
Branch: {new branch name}
Status: {clean / N modified files / N untracked files left in place}
Stash: {stash entry if still exists, or "dropped"}
Moved aside: {each file and where its copy lies, "back in place", or "none"}
```

## Decision Tree

```
Someone wants another branch
  │
  ├─ Did a person ask for it, or a project rule or the brief allow it?
  │   └─ NO → Read in place, or ask
  │
  ├─ Has uncommitted changes?
  │   ├─ NO → Switch directly (Step 3)
  │   └─ YES → Backup with --mine
  │       ├─ NOT NAMED AS YOURS → Ask first; until then read in place
  │       └─ All named → Switch (Step 3)
  │           └─ git refuses → Stash or move aside those files (Step 2) → Switch again
  │
  ├─ User said "apply stash"?
  │   ├─ YES → Apply stash (Step 4)
  │   └─ NO → Done
  │
  └─ Stash apply had conflicts?
      ├─ YES → Report conflicts, let user decide
      └─ NO → Offer to drop stash
```

## Append-Log Conflicts (`.ai/*.md`)

When a stash-pop, FF-pull, or merge conflicts on append-only logs (a file of `.ai/learnings/`,
the legacy `.ai/learnings.md`, `.ai/ai-changelog.md`) — both sides added entries at the same
section top/end:

1. **Back up** the affected files before resolving (a botched log merge is silent — entries vanish or
   malform with nothing failing).
2. **Insert whole entries; never union the text.** Put each run of whole local entries after the
   other side's entries at the same anchor; in a dated ledger, order the entries both sides added
   under one date by when each side lands instead, the later one first (both ledger skills say
   newest first within the day: `ai-changelog` Step 1, `ai-improvement-tracker` Step 2; nothing
   lints it), and say so in the merge message. `git merge-file --union` exits 0 and writes no
   conflict markers, yet where both sides insert at one anchor it emits their shared trailing lines
   once: one result came out 5 lines short, with 3 entries cut short. Dedup-check each local entry
   by title first: `grep -c "<title>"` == 1 → local-unique, keep; == 2 → it stands on both sides, so
   compare the two texts. Equal: drop one. Different: read the entry at the merge base
   (`git show <merge base>:<file>`) and keep the text of the side that changed it; when both sides did,
   show both and ask. A heading that both sides added, such as the day's, stays once.
   A script that resolves such a conflict should refuse every shape but the one it was built for
   and write nothing when it refuses any file; show it refusing planted shapes (for example two
   hunks, CRLF, an unclosed hunk, a diff3 base) before trusting it.
3. **After stripping conflict markers** (a text union writes none, so this check cannot see its
   damage), verify the entry straddling each `=======` / `>>>>>>>` seam
   still has its full field set — a 3-way merge can pull an entry's trailing field (`- **Category**`)
   out as common context and silently attach it to the next entry.
4. **Judge the result by a check, never by an exit code or a clean learnings lint**: both passed a
   `git merge-file --union` result that was 5 lines short, and a zero from a check never fired at a
   known positive is not evidence, so fire the check at planted defects before trusting it.
   - A file resolved in the working tree: both sides' entry sets present once, every entry
     byte-identical to its source, and the line count exact (the other side's lines plus the added
     ones; 863 in the case measured). Fired first at 5 planted defects (a dropped line, a duplicated
     entry, a missing blank line, a field moved into the next entry, a dropped upstream entry), this
     check rejected all 5.
   - A merge commit: check its resolved file as above, and accept the commit only when two
     counters both read 0.
     `git diff --numstat <parent> <merge> -- <file>` shows 0 deleted lines against each parent, and
     `git diff-tree --cc -p <merge>` shows 0 lines that are in neither parent. Fire the second at
     earlier merges in the log first: it counted 2, 27 and 118 such lines there.

## A big merge's real hazard is DOC-TRUTH, not code

Measured: a long-lived integration branch (185 ahead) merged into a branch 7 ahead whose 5-of-7
commit subjects had **patch-id-identical twins** already upstream via other PRs. The handoff
predicted 2 conflicting files; the merge produced **1** — the feature README, where both sides
appended *different* bullets at the same EOF anchor. The predicted *code* file auto-merged as a true
composition of both sides.

Patch-id-identical duplicates make textual divergence collapse at merge time, so surviving conflicts
concentrate in **append-heavy prose** — and the resolution risk there is that the kept prose asserts
**live-state claims**. One side's bullets claimed a particular enum value was unreachable and that a
kill switch was in no env file; either could have been falsified by the other side of the very merge
being resolved.

- **Resolve doc conflicts against the POST-merge tree** — `git grep` each kept claim's symbols —
  never against either parent alone.
- **Sweep open sibling PRs for content that will invalidate the kept text**, and write the expiry
  next to it. One of those two claims retires the moment an open PR merges; that was recorded inline
  where the text was kept.
- **For files that auto-merged, diff the result against BOTH parents** (`git diff HEAD -- <f>` and
  `git diff <other> -- <f>`) to see what actually composed, then let the type and lint checks
  arbitrate the composition.

## What NOT to Do

- Do NOT use `git checkout .` or `git restore .` to discard changes — this destroys work
- Do NOT use `git checkout --force` unless the user explicitly requests it
- Do NOT stash without naming the files, and do NOT stash, move or carry along an unsaved file of another
  session before the person has answered
- Do NOT auto-drop stashes — always confirm with the user
- Do NOT apply a stash from a different branch without warning the user
- Do NOT use `cd` for a git command — use `git -C <path>`; only the backup script needs its folder
