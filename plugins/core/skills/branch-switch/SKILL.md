---
name: branch-switch
description: >
  Safely stash current changes, switch to a target branch, and optionally apply
  the stash. Handles conflict detection, dirty worktree warnings, and stash
  management. Use when the user says "switch branch", "checkout to", "stash and
  switch", "apply stash", or provides branch-switching git commands. Also invocable by the model
  when a task requires working in a branch it does not currently have checked out — see
  "Model-initiated switches" for the mandatory pre-switch backup.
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
2. Show the user what will be stashed
3. Confirm before applying stash if there are potential conflicts
4. Never force-checkout or discard changes without explicit user approval

## Model-initiated switches — the extra gate

The model may invoke this skill (opened up 2026-08-08, to unblock layer-by-layer PR fix work). The
guardrail that previously existed was `disable-model-invocation`; **what replaces it is this gate,
not trust.** The data-loss incident above happened once and the tree has only gotten more
contended since — a real measurement from 2026-08-08: **617 untracked files, 46 stashes, three
worktrees, and a parallel session that moved `HEAD` mid-task.** A stash-and-switch across that is
where work disappears.

**Before any model-initiated switch, take a durable backup. This step is not skippable, and it is
cheap — it costs one command and it is the only thing standing between a bad switch and lost work.**

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/pre_switch_backup.py" <target-branch>
```

It writes a new folder under the git directory and prints its path as the last line; a non-zero
exit means there is no backup, so do not switch. It saves the tracked and staged diffs, one patch of
both against `HEAD`, the untracked file names, the stash list and HEAD, and says what it does not:
untracked file contents (Step 2's stash takes those for a handful of files or fewer, with
`--include-untracked`; past that they stay in the tree), ignored files and changes inside a
submodule. After an `UNMERGED` line (a merge stopped at a conflict) only the patch against `HEAD`
restores the files it names, on the commit in `head-at-backup.txt`. Then **report the backup path,
and that line, to the user before switching.** A backup nobody knows about is not a backup.

Three refusals that are absolute for a model-initiated switch — stop and hand back to the user:

| Condition | Why | Check |
|---|---|---|
| Another worktree holds the target branch | git refuses the checkout, and it fails *after* the stash — the worst moment | `git worktree list` |
| Changes another session made: staged, unstaged or new files | The switch moves `HEAD` under that session and carries or conflicts with an index you did not build; Step 2 would stash its edits with yours | `git status --porcelain` lists a path this session did not change or create; unsure counts as not yours, and a file timestamp cannot tell, since any stash or checkout resets it |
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

If there are NO uncommitted changes, skip to Step 3.

### Step 2 — Stash Changes

Unless `--no-stash` was specified:

1. **Show what will be stashed** — list the modified files and **count the untracked ones**
   before choosing the stash command (files, not `git status --short` lines: a new directory
   is one line there; `:/` counts the whole repository, not only the current directory, and
   `--no-literal-pathspecs` keeps it doing so where `GIT_LITERAL_PATHSPECS` is set: without that
   switch the count there is 0):
   ```bash
   git --no-literal-pathspecs ls-files --others --exclude-standard -- :/ | wc -l
   ```
2. **Create the stash** with a descriptive message. With a handful of untracked files or fewer
   (5; a chosen default, not a measured one), take them along:
   ```bash
   git stash push -m "WIP on {current-branch}: {brief description of changes}" --include-untracked
   ```
   Past a handful, stash the **tracked changes only**: the same command without
   `--include-untracked`, and tell the user the untracked files stay in the tree. A stash that
   takes hundreds of untracked files takes files out of the tree that may not be this session's;
   a checkout carries untracked files across, and refuses rather than overwrite one that the
   target branch tracks, so leaving them in place loses nothing. With no tracked change there is
   nothing to stash: go on to Step 3.
3. **Verify the stash was created**:
   ```bash
   git stash list | head -1
   ```
4. **Confirm clean worktree**:
   ```bash
   git status --short
   ```
   After a tracked-only stash the untracked files still show as `??`; no tracked change should.

If `git stash push` fails (e.g., merge conflicts in progress), inform the user and
suggest alternatives:
- `git stash push --keep-index` to stash only unstaged changes
- `git merge --abort` if a merge is in progress
- Manual commit of work-in-progress

### Step 3 — Switch Branch

When the target is a local branch behind its remote, run
`git fetch {remote} {target-branch}:{target-branch}` before the checkout, so the tree changes once
and never passes through the old branch's tree: checking out a stale local `main` would have made
the shared tree 51 files short of the one the other sessions were using, and the pull after it
would have added them back. First confirm that nothing on the branch being left would be stranded:
`git merge-base --is-ancestor HEAD {remote}/{target-branch}` exits 0 when the switch is a pure
fast-forward of the files. The fetch moves a branch that is not checked out by fast-forward only:
in a scratch repository a diverged local branch made it exit 1 ("non-fast-forward") and left the
branch untouched.

```bash
git checkout {target-branch}
```

If the branch doesn't exist locally:
1. Check if it exists on remote: `git branch -r | grep {target-branch}`
2. If remote exists: `git checkout -b {target-branch} origin/{target-branch}`
3. If not found anywhere: ask user if they want to create a new branch. Cut it with
   `git switch -c {target-branch} --no-track origin/{base}` and push it by name
   (`git push -u origin {target-branch}`). Without `--no-track` the new branch tracks the base, and
   a bare `git push` is then refused when `push.default` is unset (git's `simple`) or goes to the
   base when it is `upstream`. Run `git config --show-origin push.default` before you write what a
   bare push would do: one such claim, made without it, was wrong and stood in three records

If checkout fails due to remaining uncommitted changes, report the error and suggest
either committing or force-stashing.

### Step 4 — Apply Stash (if requested)

Only apply stash if the user requested it (explicit `--apply-stash` or the user said
"apply stash" in their message).

1. **Check for potential conflicts** before applying:
   ```bash
   git stash show --stat
   ```
   Compare the stashed files against the target branch — if the same files were modified
   on both branches, warn the user about potential conflicts.

2. **Apply the stash** (keep it in the stash list as safety net):
   ```bash
   git stash apply
   ```

3. **Check the result**:
   ```bash
   git status --short
   ```

4. **If conflicts occurred**: inform the user and list conflicted files. Do NOT
   auto-resolve — let the user decide.

5. **If clean apply**: report success and ask if user wants to drop the stash:
   ```bash
   git stash drop stash@{0}
   ```

### Step 5 — Confirm Final State

Always end by reporting:
```
Branch: {new branch name}
Status: {clean / N modified files / N untracked files left in place}
Stash: {stash entry if still exists, or "dropped"}
```

## Decision Tree

```
User wants to switch branches
  │
  ├─ Has uncommitted changes?
  │   ├─ YES → Stash changes (Step 2) → Switch (Step 3)
  │   └─ NO → Switch directly (Step 3)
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
   by title first: `grep -c "<title>"` == 1 → local-unique, keep; == 2 → already upstream, drop the
   duplicate. A script that resolves such a conflict should refuse every shape but the one it was built for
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
- Do NOT auto-drop stashes — always confirm with the user
- Do NOT apply a stash from a different branch without warning the user
- Do NOT use `cd` in any git commands — use absolute paths
