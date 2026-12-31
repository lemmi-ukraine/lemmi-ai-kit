# Stacked PR Workflow

Hard-won mechanics for maintaining a stacked-PR chain in this repo (the deepest so far was 11
PRs, #373–#383). Both rules below cost real work to learn; each has a trap that silently drops a
commit or closes a PR.

## Native stacks first (`gh stack`, public preview 2026-07-30)

GitHub now ships stacked PRs natively: the `gh stack` CLI extension, a REST/webhook surface,
automatic cascade + retarget when a bottom PR merges, and whole-stack merges. **Prefer the native
path; the manual sections below are the fallback** — and the verification rules stay mandatory
either way.

**Decide native or merge-in before the first layer.** GitHub merges a native stack only when its
history is linear, so layers that each merge the one below stay ordinary pull requests, chained by
base. Before asking for a merge, read `.stack` in `gh api repos/<owner>/<repo>/pulls/<n>`: missing
or null means an ordinary pull request; when it is set, `gh pr merge` refuses, and a merge-in stack
has to be dissolved first (`gh api -X POST repos/<owner>/<repo>/stacks/<number>/unstack`), so ask
for that in the same question as the merge. GitHub's asynchronous merge is untested on a stack that
holds merge commits. On a native stack an admin bypass works only for the bottom-most unmerged pull
request, so a merge of several layers at once needs the required review on each of them.

**Prerequisites (probe once per session):** `gh --version` succeeds and `gh extension list`
shows `gh-stack`. Missing → use the manual workflow below and say which path you used. Install
(interactive, user-run): `winget install GitHub.cli`, `gh auth login`,
`gh extension install github/gh-stack`.

| Intent | Command |
|---|---|
| Start a stack (trunk is `dev` in this repo) | `gh stack init --base dev [branches...]` |
| New layer on top | `gh stack add [-m <msg>]` (run from the top branch) |
| Open/update the PRs | `gh stack submit` — **draft is NOT the default on the interactive path.** Verified against the CLI: in the editor "new PRs default to ready for review; switch any to draft with the CREATE AS toggle". Only `--auto` creates drafts ("with `--auto`, new PRs are created as drafts unless you pass `--open`"). To honour this repo's early-draft rule, either toggle each PR in the editor or use `gh stack submit --auto` |
| Absorb a mid-stack fix | commit on the owning branch; cascade at a boundary via `gh stack sync` |
| Cascade + push + PR sync | `gh stack sync` (fetch, trunk FF, cascading rebase, per-branch `--force-with-lease`, PR sync) |
| Conflict recovery | **start** `gh stack rebase`, then `--continue` / `--abort` — a `sync` that hit a conflict has already rolled every branch back, so there is nothing to continue (see below). **The often-quoted "exit code 3 = conflict" mapping is UNVERIFIED**: `gh stack rebase --help` documents no exit codes. Branch on the command's output, not a remembered code. |
| Inspect state (agent-friendly) | `gh stack view --json` |
| Restructure layers | `gh stack modify` (clean tree required) |
| Adopt branches made by other tooling | `gh stack link --base dev <bottom> ... <top>`. It pushes each branch given by name and opens a draft PR for one that has none; PR numbers push nothing |

**Give `init` and `link` their `--base dev` every time.** Without it both take the branch that the
clone's `origin/HEAD` names (`git symbolic-ref --short refs/remotes/origin/HEAD`; read in the source of
v0.3.0, the help says only "default branch"). In a clone of another checkout that can be whatever was
checked out there, and `link` then opens the bottom PR against it, or moves an open one that is
in no stack yet to it.

**Drafts are not the default on the interactive path.** `gh stack submit --help`: *"In the
editor, new PRs default to ready for review; switch any to draft with the CREATE AS toggle.
With `--auto`, new PRs are created as drafts unless you pass `--open`."* So the two paths
disagree, and the one a human types is the one that publishes. Since `parallel-session-safety`
§10 requires layer PRs to open as drafts at a session boundary, use `--auto` (which is also
what a non-interactive terminal falls back to) or set the Draft toggle explicitly before
Ctrl+S. Do not rely on "submit defaults to draft" — it does not.

**After `gh stack sync` reports a conflict there is no rebase in progress.** Its help is
explicit: *"If a rebase conflict is detected, all branches are restored to their original state
and you are advised to run `gh stack rebase` to resolve conflicts interactively."* The rollback
is the point — `sync` is atomic. So `gh stack rebase --continue` at that moment fails with
nothing to continue; the sequence is **`gh stack rebase` first** (which re-runs the cascade and
stops at the conflict, leaving a live rebase), resolve, then `gh stack rebase --continue`, and
`--abort` to unwind. Re-run `gh stack sync` afterwards to push and re-sync PR state.

**Superseded on the native path:** the hand-rolled `--update-refs --onto` cascade below
(`gh stack sync` runs it, with `--continue`/`--abort` recovery), and *manual* base retargeting —
merging the bottom PR auto-rebases the remaining branches and retargets the next PR to trunk. The
base-lock 422 documented below still stands, but on the native path you never need to retarget by
hand, so it stops being a workflow step and becomes a guardrail.

**Still mandatory with the native path:**

- Verify the remote chain link by link after every sync/push (section below) — `gh stack`'s
  success output is a claim, exactly like a push report.
- Zero-conflict-marker assertion after any conflicted cascade; `own-commits >= 1` per moved
  branch; backup tags until merge.
- **Session discipline:** cascades and outward actions (`sync` / `rebase` / `modify` / `merge` /
  `submit` / `link` / `unstack` / any push) are user-authorized boundary operations — never from a
  session mid-layer. Sessions may run `gh stack` commands only on a clean tree within their pinned
  layer. Layer PRs open as drafts at the session-end boundary. See `parallel-session-safety` §10; topology
  planning (stacked spine vs sibling leaves, risk class, review lane) is the **`stacked-pr-planner`**
  skill, invoked by `orchestrate`'s plan step for a single session's work and by
  **`initiative-planner`** step 2 for anything spanning several slices. Review and comment
  resolution on the resulting
  PRs: `pr-review-concise` and `pr-comment-resolver` — the latter owns the rule that a fix goes in
  the branch that owns the code, never in a new top-of-stack PR.

**Preview caveats:** same-repo branches only (no cross-fork); public-preview semantics may
change; keep `gh-stack` extension versions roughly aligned across the team.

## Propagating a mid-stack fix

A review comment belongs on the PR that **owns** the code, and every descendant then has to absorb
it. Work bottom-up, one fix at a time:

```bash
git checkout <owning-branch>
OLD=$(git rev-parse HEAD)      # capture the tip BEFORE committing — this is the rebase base
# ...edit + commit...
git rebase --update-refs --onto <owning-branch> "$OLD" <top-branch>
```

`--update-refs` replays every descendant onto the new owning tip **and moves all intermediate
branch refs in one pass**. Never hand-rebase each descendant. Force-push the moved branches with
`--force-with-lease`.

> **Trap — a silently dropped commit.** Do NOT use the descendant's OWN tip as the rebase base when
> `local == origin`: the replay range is empty and the branch collapses onto its parent, losing its
> commit with no error. This is why `OLD` is captured explicitly *before* the commit rather than
> derived afterwards.

**Before you commit the fix, `git grep` the owning branch for each document or fact that the message or
the changed text cites:** a finding is often read on the combined top. One message credited "the FAQ"
with a sentence that only a later layer's FAQ holds, and where a stack takes new commits only, the wrong
credit stays. When only a later layer holds the fact, name that layer or its pull request.

**Guard before any force-push** — a per-branch integrity check: `own-commits >= 1` and
`behind-dev == 0`. Run it for every branch the rebase moved, not just the one you edited.

## Work the layers in ONE direction

`git rebase --update-refs <base> <tip>` replays only `merge-base(<base>, <tip>)..<tip>` — a commit
reachable only from a branch ref OUTSIDE that range is not protected by `--update-refs`.
Committing at layer N and then cascading from a layer BELOW N puts N's fresh commit outside the
replayed range: the rebase rebuilds N's layer from the tip's history and moves N's ref past the
commit. This bit twice in one session, in both possible shapes — a LOST commit (not an ancestor
of anything; found only because the test suite failed) and a STRANDED ref (N left pointing at a
dangling commit, so N+1 no longer descended from it — a broken PR chain caught seconds before
push). Neither produces any git warning; `rebase --continue` and `push --dry-run` both report
success.

So: after committing at layer N, cascade upward from N **before** touching any layer below it.

**That rule covers ONE fix. A review sweep produces fixes at MANY layers, and the obvious generalization is wrong.** Committing at every layer and then running a single `rebase --update-refs` from the bottom does NOT carry them: each fix commit sits on its own branch ref *outside* the replayed range, so the rebase replays the OLD chain onto the new base and silently drops every fix. Measured: one such pass exited **0**, reported success, and moved 4 refs — none of the 11 intended. The correct form is N sequential rebases, bottom-to-top, one per layer:

```bash
# for each (base, layer) pair, in bottom-to-top order:
git rebase --onto <base> origin/<base> <layer>     # replays only that layer's own commits
```

**Then assert the fixes actually arrived** — the rebase's exit code will not tell you:

```bash
git log --oneline origin/dev..<top> | grep -c '<your fix marker>'   # must equal the number of layers you fixed
```

> **`--update-refs` also moves branches you never named.** It updates *every* ref pointing into the replayed range, not just your stack layers — one cascade here moved three unrelated branches (two of them old review-fix branches) under a success banner. Snapshot before, diff after, restore anything unintended:
>
> ```bash
> # In Git Bash on Windows. <run>: a word of this cascade's own, the same in both commands, because sessions share .ai/tmp/
> git for-each-ref --format='%(objectname) %(refname:short)' refs/heads | sort > .ai/tmp/refs-before-<run>
> # ...cascade...
> git for-each-ref --format='%(objectname) %(refname:short)' refs/heads | sort | diff .ai/tmp/refs-before-<run> -
> ```
Run the fast suite after the FIRST layer of a stacked change, not after the last — one session
landed 13 commits before its first suite run, which then found 14 failures + 4 errors the static
gates had missed. After any conflicted cascade, assert conflict markers are ZERO at **every**
layer before continuing: a marker committed at layer N is replayed into every layer above it.
`git rebase --continue` does not check content, and `git diff --check` inspects only *uncommitted*
changes — it does flag leftover markers if you run it before staging, but once the marker is
committed both are silent (see the AGENTS.md gate-verdict rule for the `grep -c`
count-read-as-clean trap). Keep pre-work backup tags until merge — a lost commit is recoverable
only while the object survives.

**Do not begin a cascade you cannot finish and verify in one sitting.** A completed cascade and an
untouched stack are both safe states; a half-replayed chain is neither — branches sit at intermediate
SHAs, a conflicted rebase holds the tree, and the next session inherits a shape no document describes.
Before starting, confirm you can reach the end: every affected branch free of other worktrees, backup
tags taken, and enough remaining budget for the conflicts plus the remote link-by-link verification.
If any of that is missing, stop while the stack is still untouched — that is the cheap outcome. If you
are already mid-cascade and must stop, `git rebase --abort` and restore every branch from its backup
tag rather than leaving partial progress.

## Verify the chain on the REMOTE, link by link

"Each branch exists" and a correct-looking local chain prove nothing about remote topology. A
rejected `--force-with-lease` leaves the old SHA on the remote and does not announce itself to a
later session — one audited push table recorded a branch as force-pushed while the remote still
held a commit stacked on a branch deliberately rebased OUT of the line; merging that chain would
have landed another developer's parked WIP on `dev`. Exactly one link was broken, so spot-checks
passed.

Before any push of — or PR action on — a stacked chain:

```bash
git fetch --prune origin                          # REQUIRED: this is what updates origin/*
git merge-base --is-ancestor origin/<lower> origin/<upper>   # for EVERY adjacent pair
```

**`git ls-remote` is not a substitute for the fetch, and pairing the two is the trap.**
`ls-remote` queries the remote and PRINTS SHAs; it does not write `refs/remotes/origin/*`. So
the old form here — `ls-remote` followed by ancestry checks "using `origin/` refs" — read fresh
truth to the screen and then tested *stale local copies*, which is precisely the mistake this
section exists to catch. The stale chain passes, too: before someone else's cascade rewrote it,
the old chain was internally consistent, so every adjacent pair still answers "ancestor". Fetch
first, or compare against the OIDs `ls-remote` actually printed — never mix the two.

Re-verify after every force-push rather than trusting the push's own report. A `push --dry-run`
confirms the push would be *accepted*, not that the chain is *connected*.

## Collapsing a stack

Advancing a root PR's head branch past a child's head makes **GitHub automatically mark that direct
child as merged**. Deeper descendants stay open, because their own direct base branches have not
moved.

So after advancing the root:

1. Refresh **every** child's state immediately — do not assume the stack is unchanged.
2. Treat an auto-merged direct child as complete.
3. Close only the descendants that remain open; preserve their branches and discussions.
4. Guard the root update with an exact `--force-with-lease`.

## Base retargeting is a MANUAL step

GitHub's stacked-PR feature LOCKS base branches: `PATCH /pulls/{n}` returns 422 (`"Cannot change
the base branch because the pull request is part of a stack."`) and the GraphQL
`updatePullRequest` mutation silently no-ops (returns null, base unchanged). Closing the PR below
does NOT release the lock; dissolving the stack does (both tried on a live stack, 2026-12-30, `gh stack`
v0.1.0). So change the base in the web UI (not tried), or, after the person's yes, run
`gh stack unstack <stack number>`, which leaves the PRs open with the bases they had, then
`gh stack link --base dev <PR numbers, bottom to top>`, which corrects each base and makes the stack
again. In this order: a `link` while the stack stands meets the same lock. `link` only warns when it
could not change a base: read them back (`gh pr view <n> --json baseRefName`). Without the extension,
call `stacks/<number>/unstack` as the first section does, then
`gh api -X PATCH repos/<owner>/<repo>/pulls/<n> -f base=dev` (this pair was not tried). Merged and
queued PRs stay in the old stack (read in the source of v0.3.0). When planning stack surgery, write base
retargeting into the hand-off as an explicit manual step. Symptom if skipped: the PR
shows a huge wrong diff (44 files instead of 1 in the observed case), because GitHub diffs
against a base that is no longer an ancestor — the branch content is fine, only the PR pointer is
stale. Related: a platform refusal message names a precondition, not a permanent verdict (AGENTS.md
rule) — e.g. a "branch was force-pushed or recreated" reopen-refusal clears once the branch is
force-pushed back to the exact commit the PR was closed at.

## Is it merged? Is it safe to delete?

After a stack is **rebased or squash-merged**, no single git check answers this — triangulate.
Deciding whether 21 branches and 26 backup tags from a replayed stack were safe to delete, all
three standard checks disagreed and each was wrong on its own:

- `git merge-base --is-ancestor` said **none** of the 21 were merged — the rebase changed every
  SHA. Trusting it alone means never deleting anything.
- `git cherry` (patch-id) got the bulk right but produced **5 false positives**, landed commits marked
  `+`. A patch-id ignores line offsets and blob hashes but hashes the context lines, so a commit gets
  another one when its new base changed a line beside the change.
- `git branch -d` refused 3 provably-safe branches, and its refusal carries its own exoneration
  one line **above** the error: `warning: not deleting branch '…' that is not yet merged to
  'refs/remotes/origin/…', even though it is merged to HEAD`. That fires for every branch whose PR
  merged while its remote-tracking ref went stale, so reading only the `error:` line misclassifies
  it.

To prove a rebased branch is safe to delete: (1) `git cherry -v origin/dev <ref>` for the bulk
verdict; (2) for each `+` commit, find the same-subject commit on dev and diff the two patch
bodies — base drift shows up ONLY in the `index` and `@@` lines and in context lines, real
divergence in a `+` or `-` line; (3) run `git branch -d` and read the whole message, not the error
line; (4) for anything
the branch uniquely added, check file-level survival on the integration branch. Finish with
`git branch --list '<glob>'` — globbing after a hand-written delete list is a discovery step, and
it surfaced 5 sibling branches the list had missed.

**"Did this work land?" is a different question from "is this commit an ancestor?"** Under
squash-merge the same `--is-ancestor` false-negative misleads about *shipping*: three successive
passes read `git merge-base --is-ancestor <sha> origin/dev` → false and wrote "nothing is merged"
onto two boards, when all twelve stack PRs had merged hours earlier and the code was in `dev`. For
landing, the authoritative check is **content, not ancestry**: `git grep -l <symbol> origin/dev`.
Any history rewrite — rebase or squash — makes ancestry a different question from the one asked.

**A commit's own subject states its status at authoring time; its disposition lives in the commit
that landed it.** `wip(stalls): park … with handoff` reads as outstanding work, but dev's
One such commit opens "Splits <OID>" and adjudicates it piece by piece — two parts LANDED,
one deliberately NOT (review found it unsafe, so it was divided rather than taken or dropped
whole); 9 of the WIP's 10 files were already on dev. Nothing in the WIP commit could have said
this: its subject was written before the review existed. To decide whether commit X is outstanding,
search the LANDED history for a commit referencing it (`git log --grep=<short-sha>
<integration-branch>`) and read its body — never X's own subject. `wip`/`park`/`temp`/`hotfix` are
self-reported status, and self-reported status ages in exactly the direction that makes safe
cleanup look risky.

## Building, pushing and merging a stack here

Measured in this repository's stacks of 2026-12-09 to 2026-12-14.

- **A stack built by merging each layer into the next is merged with "Create a merge commit".** With
  merge commits the layers above merged clean (15 of 15); squashed, every merge above conflicted.
  Name the button in the plan and each pull request text, give the owner a read-only check after each
  merge (the merged tip is an ancestor of `main` and its tree equals the tested tip's), offer to undo
  only the latest merge, and bring a layer back by reverting its revert.
- **A prepared, unpushed stack whose layers end in re-stamp commits pins `main`:** merging any other
  branch first voids every stamp. Hold other merges into `main` until the stack's push (opening their
  pull requests is fine), and say so at their push gates; a planner working beside a stack reads its
  plan for what it needs `main` to stay at.
- **Plan every push here at three branches or fewer.** A push of six tips was refused whole with
  `GH013: ... Pushes can not update more than 3 branches or tags` (atomic: nothing moved). The
  repository's rulesets API listed no ruleset on 2026-12-15, so the limit's source is not
  established: push in batches of three, bottom first, each a fast-forward, and read
  `mergeStateStatus` and `reviewDecision` with `gh pr view` before writing merge steps. A rehearsal
  against a local bare repository cannot show a GitHub rule. Say so in the plan before approval, and
  have the owner approve the batches as such or run them (auto mode refused a split push until the
  owner said "you push"); state `main`'s one-review rule and the owner's choice (an approval or
  `gh pr merge --admin`) in the merge steps.
- **A push script checks every commit the push will send** (`git rev-list <tip> --not <remote ref>`),
  not the commits a branch owns, and refuses a selection whose tips contain another unselected
  branch's commits; rehearse each refusal at a planted case against a local bare repository first.
- **"Pushed" means no remote lacks the commit:** count `git rev-list --count HEAD --not --remotes` after
  a fetch, never the upstream count, which reads a branch pushed without `-u` as unpushed.
  That count reads this clone's tracking refs, and after `git remote set-url` they still name the old
  address's branches: in a clone of a local checkout, private commits passed as published. Before you call a
  commit public, ask the remote (`git ls-remote <address>`). Before you write that one was never published,
  fetch every branch, tag and pull request head from the server
  (`git fetch <address> '+refs/heads/*:refs/pubcheck/heads/*' '+refs/tags/*:refs/pubcheck/tags/*' '+refs/pull/*/head:refs/pubcheck/pull/*'`)
  and run `git for-each-ref --contains <commit> refs/pubcheck`: one line means it is public, and no line does
  not rule out a branch or tag deleted since. Open each short id with `git show --stat`.
- **`gh api` prints a 404's error body on stdout and skips `-q`, and `gh pr list --head` also matches
  a fork's pull request.** Accept a head only if it is 40 hex characters and test the exit status,
  never emptiness; treat an existing pull request as the wanted one only if it is open, not
  cross-repository, its head is the pinned commit and its base the wanted one; read a pull request
  back after `gh pr create` even when that exited non-zero. These were read from the GitHub CLI
  source and its manual on 2026-12-09, not run against GitHub. In a rehearsal, the reader, not the
  author, writes the `gh` stub: the author's stub encoded the author's belief about both behaviours.
- **A tool that publishes, merges or deletes needs its row selector:** it stops with nothing written
  when the selector is unset, empty or unknown, "everything" is a word the caller types, and it
  checks the content against the plan, refusing the held item by name. Add a test that runs the tool
  with the selector unset: every rehearsal passed while none ran without it.
- **A branch whose dated log entries are older than the stack's newest** is merged by date, not by
  side: check that no date heading appears twice and that both blocks' lines survive.
- **A conflict in a dated log** (`CHANGELOG.md`, `.ai/ai-changelog.md`,
  `.ai/improvement-hypotheses.md`): while the merge or rebase is open, run
  `uv run python -B tests/resolve_logs_by_date.py <file>` on each conflicted log, read the result, then
  `git add <file>`. It keeps both sides' entries under their dates, newest first; under a shared date
  git's `ours` stand first, and in a rebase those are the layer below's. An entry both sides added may
  stand twice: delete one copy. If it prints `REFUSE` (exit 1), the file is as it was: do what the
  message says, else merge it by hand.
  By hand, look first at the line below the conflict: git keeps a last line that both new entries
  share (`- **Adopter action:** none`) there once, so joining the two sides leaves the upper entry
  without it. Give that entry its own copy and a blank line.
  For `CHANGELOG.md` the surer way settles no line between the markers: take one side's whole file,
  paste the other side's entry whole under its date from its own commit
  (`git show <commit>:CHANGELOG.md`), see that no marker is left, then count with `grep -c '^### '` and
  `grep -c '^- \*\*Adopter action:\*\*'` in the merge base, both parents and the result. Each count in
  the result is the two parents' added, less the merge base's. `tests/test_changelog_adopter_action.py` sees
  an entry without its line, not an entry that is gone, and reads `CHANGELOG.md` only; no lint sees either.
- **A `CHANGELOG.md` entry dated 2026-12-16 or later** carries one `- **Adopter action:**` line, `none` or the
  one step an adopter takes: `tests/test_changelog_adopter_action.py` fails without it, so add the line to every
  such entry a merge or rebase brings in.
- **Before settling a conflicted file by taking one side,** diff what the other side changed in it
  since the merge base (`git diff -U0 <merge base> <other side>`); when both sides changed more than
  the conflicted line, keep each side's lines and prove it after the merge.
- **A clean merge says nothing about a module's names.** Git merged two branches' copies of one new
  module constant with no conflict and left it defined twice: trial-merge the two, read every cleanly
  merged file for duplicate definitions (`grep -c '^NAME = '`), and run the gates on the merged tree.
  It says nothing about the tests either: one that landed on `main` after a branch froze failed on a
  file only that branch held. Before a frozen branch is handed over, run `-m whole_surface` on its
  merge with today's `main`.
- **A remark that another branch's check will refuse this branch's files is a claim until it is fired,**
  and firing it takes minutes: export that branch's tip to a scratch folder, lay this branch's folder over
  it (`git archive <this branch's tip> <folder> | tar -x -C <scratch>`), delete by hand what this branch
  deleted there, index the result (`git init` and `git add -A`, no commit), because the payload scans list
  files with git, and run that branch's test there in the export's own environment. Run it once without
  the overlay, indexed the same way, as the control. One such remark went from review to review unfired;
  left so, it would have reached the later branch's merge as a red suite.
- **A batch with a payload-wide guard owes work to every row that lands below it:** trial-rebase it
  onto each new row below as soon as that row exists, and convert at the landing in one delta. To fold
  a late fix into an earlier commit that shares a file with a later one, build the earlier commit's
  file as the final file less the later commit's hunks, then run each commit's tests at that commit.
- **A decision the owner may still reverse gets a commit of its own,** also when it shares files with
  other fixes, or its revert takes them with it. Without `git add -p`: save the full files, write them
  without the decision's hunks by replacements that are each asserted to occur once, commit by path,
  restore the full files and commit again. Each commit script asserts its own base commit as well as the
  tree: an assertion copied from the first script stopped a later commit before it ran.
- **When the coordinator changes an earlier commit of a builder's cumulative patch series,** cut each
  later increment from the builder's per-task snapshots (snapshot N-1 to N) instead of re-applying a
  cumulative patch, and check the clone for `.orig` and `.rej` files. Ask for a snapshot per task in
  the builder's brief. When the earlier commits are unchanged,
  `git restore --source=<base> --worktree -- <paths>` then the next cumulative patch gives the next
  commit's tree with the index untouched; `git checkout <commit> -- <paths>` writes the index too and
  left staged base copies.
- **A fix to an accepted row is trial-merged with every open row above it,** not only its own tip
  (`git merge-tree --write-tree <fix> origin/<branch>`, which does not see edits still uncommitted in
  that branch's worktree: `git -C <worktree> -c core.fsmonitor= diff-index -p HEAD -- <file>`, because
  `git diff` can rewrite its index), before it is reviewed: one, built and reviewed, could not land. On
  a conflict ask whoever keeps the stack which row takes it, and say what ships without the fix if the
  rows below merge first. A fix that merges cleanly with every row above goes up as a fast-forward of
  its own row. One that conflicts but stays in its row is merged up through every row locally and
  pushed top row first (a new stack goes up bottom first), so each lower push still merges cleanly;
  then replay every merge from `main` and compare the final tree.
- **A hand-over's merge table (the branches the change conflicts with)** is made at the frozen tip of
  the row below, its new stamp included, and names that commit. It covers finished branches that have
  no pull request yet (ask the receiver for its list) and lists only the conflicts the change adds:
  trial-merge each branch twice, onto the bare base and onto the change, and leave out a conflict
  that both show. Redo it when that commit changes, and once more right before the hand-over is sent.
- **Rehearse a landing on a replay of the merge result** (a bundle of the predicted merge) instead of
  waiting for the merges: build, cold-read and gate it there, `publish-check` in a fresh clone
  included, then move to the real base and re-gate once.
- **A spec stacked on a layer still in fix rounds goes stale at its own gate.** At each gate of such a
  spec, run `git log --oneline <read commit>..<base layer's tip>` and read the base's change rows and
  lessons dated after the read commit; carry each into the spec or name it in the gate report as not
  yet settled.
- **A stack is delivered ready for the owner's review:** complete rows, current descriptions, a review
  guide that says what to skip and how a change is carried up. Ask about merging only after the owner
  says the review is done; a relay that names who merges is routing, not a time to merge.
  Before a series is handed over, have one reader read all its branches together, looking only for what a
  branch-by-branch review cannot see: one change gave a folder's absence a meaning, another creates that
  folder, and both had passed every review of their own. The hand-over names that read, or says "not
  run", so that the owner can order it before merging.

## Related

- `AGENTS.md` — branch and commit conventions.
- A stale PR's green CI check is not evidence its tests pass if the run predates the 2026-05 CI
  repair; see the project's installed testing-conventions skill.
