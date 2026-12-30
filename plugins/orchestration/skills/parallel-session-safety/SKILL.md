---
name: parallel-session-safety
description: >
  Coordination rules for running several Claude Code sessions, sub-agents, or spec
  workstreams against ONE working tree. Covers file-ownership partitioning and its real
  failure modes, shared repo-root artifacts a skill writes by default, a file changed
  under you as a collision alarm, verify-don't-reapply, globally exclusive Docker suites,
  and why a suite verdict or a hand-off's state list is untrustworthy in a contended
  checkout. Auto-loaded background knowledge when work is split across parallel
  sessions/agents, when a spec assigns files to workstreams, or when diagnosing a
  torn-tree symptom (unexplained suite failures, files that changed under you, an older
  client's "modified since read"). Fires on the literal symptoms too: "HEAD switched under me",
  "committed under me", "two things just changed under me", a branch that switched
  mid-task, a suite reporting failures in files this session never touched, or tens of
  uncommitted files appearing from another session's work.
user-invocable: false
metadata:
  type: reference
---

# Parallel Session Safety — One Tree, Many Writers — [pack prerequisites](../../README.md)

## When This Skill Activates

- A spec, plan, or user request splits work across parallel sessions, workstreams, or sub-agents
- You are about to run a partitioned build where each session owns a set of files
- A file you believed you owned changed under you: a client note, `git diff` or a failed `Edit` shows it
- A test suite reports failures that point at production wiring you did not touch
- You are writing or picking up a hand-off brief that enumerates tree state
- You are about to run the Docker test suites and another session may be active

This checkout is routinely multi-session. Every failure mode below is **silent** — none of
them produces an error that names the real cause.

---

## 1. Disjoint file ownership is necessary, not sufficient

The orientation claim "disjoint file ownership ⇒ parallel runs are safe in one working tree"
holds only under an unstated precondition, to be named whenever you state it: **each session id runs
at most once**. Launching a session twice is the realistic break.

Ownership disjointness does not protect a session from *itself*. A duplicate run of the same session id collides
on its OWN files. Observed shape: a workstream read its 5 owned files, drafted edits, and every `Edit` was refused
(an older client, §3): all 5 were already at the exact target end-state, written by a concurrent run of the same session.

**And disjointness is a guarantee about BYTES, not about meaning.** Measured: the write sets held
perfectly — no file was written by two sessions, every gate stayed green — while a new check added
inside one set invalidated **15 fixtures** owned by another. The sets were syntactically disjoint and
**semantically coupled**, and nothing in a file-ownership protocol can see that, because the collision
is in what counts as *valid*, not in what counts as *written*. When a session's deliverable is a
**rule, schema, validator or format** rather than content, enumerate who consumes it and warn them
explicitly — a partition cannot do it for you.
**Separate repositories are the same case.** Their bytes are disjoint and their meaning is coupled through the contracts between them: a contract one repository produces and another consumes is the rule whose consumers you enumerate and warn.

## 2. A spec-recorded ownership split is not a runtime lock

A coordination decision written into a spec does not reach a session that already loaded its
plan. A concurrently-running session executes ITS plan, not the latest recorded agreement.

Observed shape: two same-day sibling specs had a written ownership split (plan A owns the
hypothesis loop; plan B reduces to a pointer) — yet plan B's session landed a full
implementation plus edits to two files plan A owned, because it had started before the split
was recorded.

**Protocol:**
1. Check collision signals at **every phase/wave boundary**, not just at start: `git status` of the other
   owner's directories and file mtimes (edits minutes old distinguish fresh-parallel from pre-existing)
   find candidate paths; the content hash decides which of them changed ([12g](references/shared-index-protocol.md)).
2. Fresh-read every shared file immediately before editing.
3. On a real ownership collision, **STOP and surface options** — do not silently absorb or
   revert the other session's work. Refactor-preserving-semantics beats both.
4. Budget for a reconcile step (their-work → agreed-architecture) instead of assuming disjointness held.

**A start-of-session ownership snapshot is a ONE-SHOT test that can only detect peers who started
EARLIER.** The usual check — *"a file dirty now, minus what was dirty when I began, minus what I
own, is a violation"* — subtracts a snapshot, so in a wave whose whole premise is concurrent writers,
**every neighbour working normally lands in the violation bucket**. Measured in a seven-session wave:
48 lines from the tracked form and 12 from the untracked form, *every one* a sibling's own file, none
in the checking session's row. The output is a wall of false positives whose stated pass condition
("this list is empty") is unreachable by design, and the noise is what stops anyone reading it.

So: **"you are the SINGLE WRITER" is a claim about the tree, not a property the check can establish.**
Re-snapshot at every wave boundary by content hash, not by status rows (12g), and diff against the *previous*
snapshot rather than the session's first, and classify each hit by owner (the initiative's ownership register; being live does not make a peer the author of a dirty path, [12l](references/shared-index-protocol.md))
before calling anything a violation. A check that cannot distinguish a violation from a neighbour is not a gate.

## 3. A file that changed under you is a collision alarm, and it rings no error

Current clients let an `Edit` pass over another writer's fresh change unless your `old_string` is gone (0 of 5,754
refused as stale from 2.1.356 on, 6 of them over such a change; older ones refused, "modified since read"). A full
`Write` passes too and wipes that change: the client refuses it only for a file you have not read since the last
context cut. Expect no error: act on the client's notice that a file changed, and look at the file once more, or
run `git diff -- <path>`, before you save. Treat a change you did not make in an **owned** file as possible pre-completion:

- **Re-read** the file and **verify** its state against the spec / source-of-truth.
- If it already satisfies the target: **VERIFY-don't-reapply.** Re-applying the drafted edit
  overwrites concurrent work and can clobber a cleaner version.
- Still run the required gate and a fresh final-state grep — the files mutated under you.
- **Report provenance honestly**: "verified, not authored".

**A path believed new can exist at the write:** create it only if absent ([12k](references/shared-index-protocol.md)).

## 3b. VERIFY-don't-reapply has a BRANCH-level twin, and a worktree grep is blind to it

Section 3 catches a peer editing the file under you. The costlier version is a peer who **already
fixed it, on a branch you are not on** — and no amount of grepping the working tree can see that.

Measured: a session swept the tree for a false capability claim and rewrote all five sites it found.
A peer's branch, pushed a day earlier, had redone two of them **and shipped the working tool that the
claim called impossible**: one commit away, on an unmerged branch that no `grep -r` over the worktree
sees. With both branches now holding those two files, the repeated half was reverted.

- **Before editing any shared skill, rule, or always-loaded doc, ask whether the fix already exists
  elsewhere:** `git log --all -m -S'<distinctive symbol or phrase>' --oneline`. One call. It surfaces
  the commit on any branch, merged or not; an empty answer can still be a blind spot ([12o](references/shared-index-protocol.md)).
- `git branch -a --contains "<sha>^{commit}"` then tells you whether it is reachable from where you stand.
- If a peer branch already covers a site, **hand that file back** — revert your own lines, not the
  file ([12j](references/shared-index-protocol.md)), rather than competing. Keep only the sites the
  other branch did not touch, and say which those are.
- The residue to check afterwards: a changelog entry describing work that lives on **another**
  branch is a dangling claim on yours. It reads as fact and the file it names is absent.

## 4. Shared repo-root artifacts are collision surfaces

A skill that writes a repo-root artifact by default (a tracking index, a progress file, `MEMORY.md`, a learnings file)
will have every parallel session write the SAME path — stomping each other and the convergence session's canonical
output. The file-ownership partition that makes the run safe usually never assigned that file to anyone.

**Before a partitioned parallel build, inventory every skill-default output path each session
will touch.** If contended: redirect to a session-local location (or keep the verdict in the
session's report) and let the convergence session produce the canonical artifact. **A command that
rewrites the repository's top files** (a generator, the write of a team map, a formatter over the whole
tree) **has one writer in a wave:** the plan names that session, and the others ask it for the run.

> One review skill wrote its report to the root under a fixed name: 14 records in a fortnight. A per-run
> `{date}-{slug}` path under `.ai/` fixed that one; check any new skill's default output path.

**Scripts that a running job uses are shared surfaces as well, so never change one where it lies:** bash
reads as it goes, so an edit takes effect mid-run (one run misparsed its own summary). Change a copy and
move it into place between runs, or let the script execute a copy of itself. Poll a lock every 2 seconds: a 90-second
wait that polled every 10 lost three times in a row to a peer's back-to-back runs, and 2 ended that.

### 4a. The partition never exempts the completion checklist

The disjoint-file partition exists to stop **destructive** write collisions. It is routinely misread as a scope boundary
that also excuses the task-completion obligations, because the learnings store is never in a worker's declared file set.
Measured 2026-08-19: a session closed with *"learnings extraction — still deferred because `.ai/learnings.md` sits
outside my declared file set"*, and 12 sessions in that window never ran the completion review at all.

A session's own `.ai/learnings/` file, `.ai/ai-changelog.md` and, for appends only, `.ai/improvement-hypotheses.md` are **append-only**:
concurrent appends do not destroy each other (a Status or marker edit stays with the validator's run), and the support
CLI's `lint` subcommand detects the duplicate-header/spliced-entry artifacts a merge can produce. So they are always
in scope, for every session, regardless of the partition — state this explicitly in each brief rather than relying
on the worker to infer the exception. A scope rule that does not name its own exceptions gets read as exempting the
obligations too. If the project or the plan bars workers from them, the brief names one writer for each entry, and any
other worker returns its drafts as not done, naming that writer (`orchestrate`, item 5). A sub-agent's lessons always go that way, to the session that started it (`orchestrate`, item 9).

## 5. A Docker test stack that pins a name or a port is globally exclusive

A test stack whose compose file pins a `container_name` or a fixed host port is exclusive. A pinned
name is global to the Docker daemon, so `-p <other-project>` does **not** isolate a second stack —
the second run fails to start that service. One pinned service, such as the database, is sufficient
to block everything when every runner declares `depends_on` it with `condition: service_healthy`.

Consequences:
- Two sessions running such suites concurrently silently fight over one database.
- A clean-worktree baseline comparison is impossible while another copy of that stack is up, so
  "is this failure pre-existing?" cannot be answered the obvious way.

**Coordinate before running the suites when more than one session is active.** If
baseline-vs-change comparison becomes routine, note that dropping the `container_name` pin is
necessary but **not sufficient** — a fixed host port (`<host>:<container>`) also collides,
independently of the project name. Both have to go for `-p` isolation to actually work.

## 6. A suite verdict over a contended tree is void

A suite run while other sessions edit the checkout samples a **torn state that no commit ever
contained**, and the failure is unreproducible by the time you read it. A starved machine voids a verdict too: [suite verdicts](references/suite-verdicts.md).

Observed shape: 30 failed / 36 errors, all a `TypeError` from *production* wiring. Nothing was broken:
one file had gained a required field and its caller was not saved yet. Minutes later both agreed.

**Protocol:**
- Snapshot `git diff HEAD --stat` **before and after** any suite run whose result you will report, and hash the
  dirty set too ([12g](references/shared-index-protocol.md)). If the set changed, the run is void.
- `git status --short` under-reports: uncommitted work in a subsystem you are not reviewing
  is invisible without `git diff HEAD --stat -- <dir>`.
- **`git diff HEAD --stat` is blind to UNTRACKED files — which is exactly where your own new work
  sits.** A new test file is untracked until staging, so the snapshot reads stable while it is being
  edited. `git diff --quiet HEAD -- <path>` exits **0** for an untracked file too, silent for two
  opposite reasons (the same trap as `git status --untracked-files=no`). Pair every snapshot with
  `git status --porcelain --untracked-files=all -- <dir>`, and settle "is this file tracked?" with
  `git ls-files --error-unmatch <path>`.
- **Locking the run leaves the earlier checkout unprotected.** Two jobs each checked out their own branch in
  one clone and only then took the lock. A commit id printed ahead of the lock was correct; the test count
  alone gave away that one suite had run the other tree (338 tests where its branch has 341). Give each live job
  its own clone, or do every checkout under the lock, print the commit id and confirm the test count matches that branch.
- Arrange an explicit "no one edits while this runs" hand-off for anything reported as a gate.
  Isolate the writers as §11 says (the project's rule, and a declared disjoint file set each); in one
  shared checkout the hand-off (or sequential dispatch) is the available mechanism.
- **Never report a torn-tree failure as a regression in the branch under review.**
- To prove a failure is inherited rather than yours, re-run the suite after the tree settles and
  compare against `git stash list` / `git diff HEAD --stat` snapshots taken either side; if it still
  cannot be settled in this checkout, stop and report; create a worktree only where §11 allows it.

## 7. Hand-off briefs are claims sheets

A brief's state assertions are exactly as reliable as the command whose output its author
happened to see — and the harness truncates rendered `git status` past ~2 kB, so rows silently
vanish. One brief enumerated six uncommitted files against an actual twelve; the missing six
were another feature's in-flight work and the direct cause of a confusing 36-error suite run.

- **Picking one up:** re-derive with `git status --porcelain --untracked-files=no`, plus
  `git diff HEAD --stat` (and `git diff --cached --stat` for the staged/unstaged split)
  before acting on a single state claim; run its digest check and record its own digest in your note (§9).
- **Writing one:** generate the file list from `--porcelain` output, never from a truncated
  status render, and re-verify every state claim against disk at write time.
- **Claiming nobody owns it:** grep `.ai/handoffs/` and `.specs/*/plan.md` BEFORE writing that work
  is unowned, unenforced, or untracked. Deliberately-deferred work is owned in exactly those two
  places, and `.ai/handoffs/` is **gitignored** — so `git grep` and `git log` never show it, an agent's own search
  only where set-up's `.ai/.ignore` stands, and the absence reads as "nobody is on this". A 2026-08-13 review shipped
  "nothing enforces the merge-order constraint" for two env vars while
  a hand-off of the same day in `.ai/handoffs/` sat at `ready-for-review` owning
  precisely that, and stated the cloud was already behaving correctly. Same defect class as the
  rule in `AGENTS.md` on saying that something does not exist, for an owner in place of a file:
  `ls .ai/handoffs/ | grep -i <topic>` costs one call and inverts the finding.
- **In a measure-then-fix pair, the producer's counts are false BY DESIGN once the pipeline works.**
  This is not drift by neglect: the consumer session was dispatched precisely to drive those numbers
  to zero, so the hand-off's figures expire on success. A later reader who re-derives and finds zero
  cannot distinguish "already fixed" from "the measurement was wrong". Stamp every routed count with
  the commit it was measured at and name the session commissioned to change it, so the expiry is
  legible rather than looking like a refutation.

## 8. Filesystem timestamps die at the first git op

git materializes files on stash apply/pop, checkout, and merge, recreating them with fresh
timestamps. After any tree-mutating git operation, **no** filesystem timestamp distinguishes
your edits from git's rewrite — and switching from `LastWriteTime` to `CreationTime` fails
identically, because recreation resets both.

Scope "recently changed files" by `git status` / `git diff --stat` against a known ref, or by
filename/content reasoning. If one timestamp field proves reset by a git op, do not try the
sibling field.

**`stash@{N}` rots the same way, and more quietly.** A stash index is a LIFO *position*, not an
identity: every `git stash push` by ANY session renumbers every existing reference. Unlike a
deleted file (loud 404), a shifted index fails silently by resolving to the wrong stash — six
initiative docs carried `git show 'stash@{4}^3:<path>'` recovery commands that still *ran* and
returned a different stash's contents after a week of normal multi-session work. In any doc meant
to outlive the session, resolve to the SHA once at write time (`git rev-parse 'stash@{N}'`) and
reference `<sha>^3:<path>`, noting the human-readable stash message beside it; the SHA survives
reordering and even a drop (until gc). When auditing docs after stash activity, grep for
`stash@{` as a rot signal.

## 8b. Extracting your own hunks does not exclude someone else's

Filtering hunks by whether their added lines carry your markers is marker-**based**, not
marker-**exclusive**. One kept hunk carried three appended entries *and* a parallel session's 40
entry deletions, because a `learning-consolidator` drain was editing the same region; the filtered
patch looked correct and applied cleanly, and the leak was invisible in the patch itself. Presence
of your content in a hunk says nothing about the absence of theirs.

After any hunk-level extraction, verify by **counting the entities the file is made of** (entries,
functions, rows) against the base — 41 headings at base vs 18 after applying is what exposed it.
Deletions are the leak signal: a file whose staged diff shows `-0` cannot have swallowed anything,
and any unexplained deletion count is a stop.

## 9. The hand-off artifact contract

§7 says a brief's claims are unreliable. This is the format that makes them checkable. It applies
to any hand-off written for another session to pick up — the `cross-session` worker in
`agent-delegate` dispatches against it, and the support CLI's `lint handoffs` subcommand enforces it.

**Path:** `.ai/handoffs/{YYYY-MM-DD}-{slug}.md` (`{YYYY-MM-DD}-{slug}--{part}.md` for a second note
of the task that day), named so the return leg is a known location instead of a paste into chat.

**Required sections:**

| Section | Contains |
|---|---|
| `## Scope` | The one slice this hand-off covers, and what it explicitly does not |
| `## Durable anchors` | Branch names, commit SHAs, spec/task paths — every fact that must outlive the file — and a `Digest:` line for each document the receiver must read and not change, which `lint handoffs --print-digest <path>` prints. `lint handoffs <file> --check-digests` recomputes them: exit 1 names a document that changed or a finding of the note's own lint, exit 2 one missing or unreadable, or a note with no `Digest:` line and no finding. Every run on one named note, with `--check-digests` or without, also names the notes of the same `Task:` slug dated later, latest date first, then those of the note's own day, and changes no exit. A file name orders days, not the notes of one day, so compare the `Written:` lines of notes that share a date, and read the newest before acting on this one. Run it on reading a note, at each milestone and before any branch, apply or commit step; a session that picks up a note records that note's own digest in its own note at its first write, or right after it when that write is the successor stub the note names (CLAIM in `.ai/templates/handoff.md`) |
| `## Preconditions` | Command + expected result pairs the receiver runs before starting |
| `## Verification` | Command + expected result pairs that prove the work is done |
| `## Status` | `in-progress` / `blocked` / `ready-for-review`, plus what is NOT done |
| `## Continue`, `## Orchestrator summary` | Only in a file whose line 1 is the label `<!-- handoff-contract: v3 -->`, or its `v2` form (no label, or `v1`, means the five above): the one line a person pastes into a new session, and at most 10 plain lines for a reader who will not open the rest. A v3 file also holds six ledger lines above the first `## ` heading (in the template, `## Scope`), each once: `Task:`, `Sessions:`, `Written:`, `Lessons:`, `Delegation:` and `Safe to close:`; `.ai/templates/handoff.md` says what each holds |

**Preconditions and verification are commands, never prose.** Write what the receiver *runs*:

```
- `git rev-parse --verify origin/feat/x` -> resolves (branch pushed)
- `git merge-base --is-ancestor <lower> <upper>` -> exit 0 (chain connects)
- `git status --porcelain` -> empty (tree clean before starting)
```

Not `"branch x is already merged"`. A prose state claim in a hand-off you author is the same
defect as trusting one you receive, and it has shipped false: a brief asserted "already
merged/committed" when it was not, and the delegate acted on it.

Before the hand-off ships, list its commands with `--list-commands`, give each `<placeholder>` a stand-in
(`--stand-in NAME=VALUE`), run each that neither writes nor bills in the shell the receiver will use, and name in
`## Status` any not run and why; then have a successor prompt longer than a screen read cold, once (`agent-delegate`,
cross-session mode). The listing runs nothing and exits 0; it marks an unfilled placeholder `UNRESOLVED`. The first
line below lints one hand-off (leave out `<file>` for all of them), the second lists its commands. A relative `<file>`
resolves against the project root. Set `KIT_CORE_PLUGIN_ROOT` and `KIT_PROJECT_ROOT` as the pack prerequisites say.

```sh
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint handoffs <file> --project "${KIT_PROJECT_ROOT}"
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint handoffs <file> --list-commands --project "${KIT_PROJECT_ROOT}"
```

**Hand-offs are untracked — so they are pointer documents.** `.ai/handoffs/` is gitignored by
decision. Every durable fact must therefore exist in git and be *referenced* here, never exist only
here. Losing a hand-off must cost convenience, not work. `## Durable anchors` is what the lint
checks for this. Never paste credentials or tokens into one.

**Parallel peers must be isolated.** Before dispatching two sessions concurrently, isolate them as
§11 says, and give each a **declared disjoint file set**, worktree or not (§1 — necessary, not
sufficient). Sharing writable paths reproduces §6 exactly: a suite verdict over a tree two sessions
are editing is void. If isolation is not possible, dispatch sequentially.

**Returned work is verified, never merged on a claim.** The picker-up runs the hand-off's own
`## Verification` commands. A delegate session is a model, and delegated completion claims have
been fabricated before.

## 10. A stack cascade rewrites branches other sessions sit on

GitHub-native stacked PRs (`gh stack`, public preview 2026-07-30) make a branch chain a **shared
artifact**: `sync` / `rebase` / `modify` replay every branch above the changed layer, and
`submit` / `merge` / `link` / `unstack` / any push change remote state. Owning layer N does NOT
isolate you from a cascade started below N — after one, your branch points at a commit no longer in
the chain, and everything in §6 (torn-tree verdicts) applies.

- **Cascades and outward actions run only at session boundaries, user-authorized.** A boundary
  exists only when the user confirms no session is mid-layer — only the user can see all active
  sessions. A delegate session never runs `gh stack sync` / `rebase` / `modify` / `merge` /
  `submit` / `link` / `unstack` or any push; it commits on its own layer branch, clean-tree only. Layer
  PRs open as drafts at the session-end boundary — which on the interactive path means passing `--auto`
  or setting the Draft toggle, because bare `gh stack submit` opens PRs ready for review.
- **"No session is mid-layer" is not sufficient — check the WORKTREES too.** A peer that is
  clean, idle, and finished still blocks a cascade if it merely has an affected branch checked
  out: git refuses to move a branch another worktree holds. Verified on this repo —
  `git branch -f <branch> HEAD` returns
  `fatal: cannot force update the branch '<branch>' used by worktree at '<path>'`, and a rebase
  fails the same way mid-cascade, which is the worst time to discover it. Preflight before any
  cascade and detach or switch anything affected:

```
- `git worktree list --porcelain` -> no worktree holds a branch in the stack
- (per blocker) `git -C <worktree> switch --detach` -> frees the branch
```
- **A layer pin in a brief is commands, not prose** (§9 format). Pickup preconditions for layer
  work:

```
- `git fetch --prune origin` -> exit 0 (MUST be first — nothing else brings in what others pushed)
- `git rev-parse --verify origin/<base>` -> resolves (base pushed)
- `git rev-parse origin/<base>` -> <expected-base-oid>   (exact match, recorded in the brief)
- `git rev-parse origin/<layer>` -> <expected-layer-oid>  (exact match, recorded in the brief)
- `git merge-base --is-ancestor origin/<base> origin/<layer>` -> exit 0 (chain connects)
- `gh stack view --json` -> matches the layer order and branch names in `.specs/<epic>/`
```

**Both additions are load-bearing, and each closes a hole the other cannot.**

- **Ancestry proves connectivity, not identity.** A chain someone else rewrote is *internally
  consistent* — every adjacent pair still passes `--is-ancestor` — so the ancestry check reports a
  healthy stack sitting on a base that is no longer the one the brief was written against. Only an
  exact OID comparison detects it, which is why the brief must **record** the expected base and head
  OIDs rather than describing the layer in prose (§9).
- **Without the fetch, every line below it reads a stale local copy.** Only a fetch, or your own
  push of that branch, updates `origin/<branch>`, `git ls-remote` does **not**, and after a cascade
  rewrite the stale refs satisfy the OID comparison too. The trunk is that of the pull requests'
  repository: in a fork's clone, read it as `branch-diff-review` step 1 does.
- **Moved base or plan mismatch ⇒ stop and report.** Never rebase unilaterally, never build on a
  stale base. A failing precondition before the first edit is the cheap outcome; a layer built on
  a rewritten base is §6's unreproducible failure with extra steps.

Command mapping, retained verification rules, and the manual fallback:
`.ai/git-stacked-pr-workflow.md`.

## 11. Isolating parallel writers is the project's rule — and existing worktrees are hazards

**A project writes its isolation rule in its `AGENTS.md`: one worktree per branch, or one checkout.
Follow the one it wrote, with a declared disjoint file set each (§1).** With no rule written, isolate parallel
work with what this skill already mandates: **disjoint file ownership (§1), pinned stack layers
(§9/§10), or SEQUENTIAL dispatch when file sets overlap**, and **never create a worktree on your own
initiative** — not for branch isolation, not for peer-session or delegation isolation, not to escape a
blocked checkout. A checkout blocked by another session's dirty files is a **stop-and-report to the
user**, not a license to isolate yourself.

Why that is the default — one window ran 4+ worktrees at once and they proved too complex to coordinate.
Its incidents, kept for a project that chooses worktrees and for anyone handling leftovers:

- A worktree was **removed under a live session** by a peer's `/lemmi-ai-kit-core:branch-switch` ~4h after its
  creator wrote "Don't remove the worktree until the branch merges" (the condition lived only in
  the creating session's transcript); a third session's probe files vanished with it.
- Checkout-refusal juggling: a branch locked to a worktree cost a 4× status / 4× stash-list /
  3× pop recovery dance.
- Hunk surgery across a worktree boundary silently carried a peer's 40-entry deletion.
- `gh stack` fails on detached HEADs ("not on any branch") and an idle peer worktree can block a
  cascade; stale unregistered worktree dirs accumulated on disk.

**With ONE checkout, landing a layer on a sibling branch removes that layer's files from the tree
every peer is using.** `git switch` between two same-base branches carries UNCOMMITTED files across
(they are identical in both commits) but removes or reverts files **committed** on the branch being
left. Committing tooling on a `tooling/…` branch and switching back to a fix branch therefore
deletes those scripts from the working tree — and the peers depending on them see a file that
"disappeared", with no collision, no dirty state and nothing to diff. Before committing a layer onto
a sibling branch, name who is currently reading those paths; if anyone is, land it where they are
standing or wait for a boundary.

Handling the ones that already exist: before ANY `git worktree remove`, run `git worktree list`,
check the target's dirty AND gitignored-but-local state (`.env`, venvs are silently wiped), and
confirm no live session owns it — or get explicit user approval naming that risk. Leftover
detached-HEAD/backup worktrees are swept at initiative close via `initiative-cleanup`, each under
the no-delete-until-merged check.

**Untracked deployment artifacts invert the usual staleness direction across checkouts.** Untracked
files do not travel with branches — every worktree (and every second clone) holds its own private
copy. So finishing and uploading an untracked artifact from a secondary tree makes **production
newer than the main tree**, and the standard "local is newest" instinct becomes exactly wrong: the
next main-tree edit-and-upload silently reverts the deployed feature. Git offers zero protection,
because nothing involved is tracked. One shipped prompt file went out this way, and the main tree's
copy carried a fraction of the markers.

Two obligations follow, and they apply to ANY second checkout, not only to worktrees: syncing the
primary tree's mirror is part of the implementing session's definition of done (and any dispatch
brief for such work must say so), and **before editing any deployment artifact, grep it for the
newest shipped feature's markers** — a low count means you are about to edit, and possibly
re-upload, a pre-deploy version.

---

## 12. The index is shared — `git add` is the collision, not `git commit`

The staging area is **one process-wide file** (`.git/index`) for every session in this checkout.
That makes `git add` — not the commit — the moment another session's work joins yours, and a
pathspec does not protect you: a `git add -- <paths>` whose own `git status` had just come back
clean still produced a **38-file commit**, two of them another session's `.claude/skills/` edits
(counted with `git show --stat <OID>`; an earlier note claimed 5, which did not hold at the
revision actually measured — state the OID with any such count).
Anything another session staged before you is already in the index, and your pathspec adds to that
set rather than replacing it.

Five rules follow.

- **Verify and stage in SEPARATE tool calls, then verify again after staging.** Combining the check with
  the action it gates is what loses the race — three collisions in one session came from exactly that
  pattern. The only trustworthy checks, read *after* the `add` and immediately before the commit, are
  `git diff --cached --stat` and the recorded hashes (12a); a pre-`add` `git status` is a claim about a
  moment that has passed. A later window produced the same shape at larger scale: *"74 files: 2,289
  insertions, 31,366 deletions. I intended 6 files"* — the index was checked and committed in two
  separate calls while a peer staged in between. Never `git add -A` in a contended tree: it also stages the other sessions' unstaged edits ([12o](references/shared-index-protocol.md)).
- **A shared append-only data file can be DESTROYED by a peer's merge, and no gate will say so.**
  This is a different loss mode from a mis-scoped commit: the file is not over-staged, it is
  emptied. A peer running `git merge` took a shared intake buffer from **236 entries to 15** in one
  operation; the content survived only because that peer happened to stash first. Related measured
  losses in the same window: a truncating in-place write on a full disk permanently destroyed 20
  lines of *another* session's uncommitted edit, and a deliverable vanished when a merge moved HEAD
  while its backup was three edits stale. So for any shared `.ai/` data file you are about to drain,
  rewrite, or bulk-edit: **commit it as it stands first, in its own commit** (ask for it when the run starts) — that commit, the
  restore point, is the backup. In a repository that people outside the team can read, the lessons
  (`.ai/learnings.md`, `.ai/learnings/`) are committed on a local branch that is never pushed
  (`/lemmi-ai-kit-learning:learning-consolidator`, Phase 5). An uncommitted backup is not a backup, so work that exists only
  uncommitted has none, whatever copies sit beside it. A local byte copy of the committed file
  (verify it with `cmp`) is a convenience. Then re-read the file immediately before each edit.
- **Never `git checkout -b` raw in a contended tree.** A bare `checkout -b` inherits whatever HEAD
  currently is, which another session may have just moved — four commits landed on another session's
  branch this way. Use `/lemmi-ai-kit-core:branch-switch` (it writes the pre-switch backup) and assert
  `git rev-parse --abbrev-ref HEAD` equals the branch you intend **immediately before every commit**.
- **A branch switch can hide another session's committed files, and the blocker you then log is
  stale.** Files present a moment ago vanish because they live on the branch you left, not because
  they were lost: `git ls-tree -r --name-only <other-branch> -- <dir>` found **125** files a session
  had just reported missing. Read other branches in place (`git show <ref>:<path>`,
  `git ls-tree`, `git -C <path>`) instead of switching to look.
- **The cheap live detector: diff `git status` immediately before and immediately after any
  checkout.** Any path that appears or disappears without your having touched it is another session
  writing concurrently — it catches a live peer without polling, a watcher, or a lock file.

Corollary for claims: "verified unchanged" and "staged" are **perishable** here. Only a content hash or a commit SHA
survives long enough to be quoted in a hand-off: record `git hash-object -- <path>` for each path to commit and compare
it with the blob that lands (12a); re-derive anything else at write time (§7, §9).

> **Exact commands are in [references/shared-index-protocol.md](references/shared-index-protocol.md):**
> per-line contention (12a), held index (12b), work after staging (12c), "Everything up-to-date", amend, rebase and reset (12d),
> multi-branch operation (12e), draft base (12f), content proof (12g), merge dry run (12h), held-file edit
> (12i), file hand-back (12j), create collision, the next free number (12k), naming a peer, who holds a task and what liveness proves (12l), writers side by side (12m), a commit checked after it is made and a layer on a base that is not HEAD (12n), an edit that vanished and a "nothing contains X" sweep (12o), merging a moved base into a branch while the checkout is dirty (12p). Several sessions landing in one tree (a lock, a queue file, a gate before each commit): [references/landing-queue.md](references/landing-queue.md); its last section covers a session whose HEAD moved or whose checkout lags `origin/main`.

---

## Cross-references

- `AGENTS.md` — the hard don'ts (shared-checkout bullet, append-only-file clause, sub-agent
  and hand-off claims contract). This skill holds the protocols; AGENTS.md holds the rules.
- `spec-driven-dev` — phase/wave boundaries are where §2's collision checks belong.
- The installed testing-conventions skill - suite mechanics.
- Shared `.ai/*.md` files corrupted by a merge are enforced mechanically, not here: run the
  support CLI's `lint` subcommand with no target, in the form §9 prints (see AGENTS.md).
