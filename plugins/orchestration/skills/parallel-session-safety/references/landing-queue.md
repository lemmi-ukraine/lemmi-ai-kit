# Landing queue: one writer per tree, a lock line, and a gate before every commit

Read this when two or more sessions can write one working tree: it gives them one queue file, one
lock and one gate. How to stage and commit in a shared index is in
[shared-index-protocol.md](shared-index-protocol.md); this file does not repeat it.

## The queue file

- **Keep one queue file per initiative, append-only, newest line last.** Nobody edits or deletes an
  earlier line, so the order of the lines is the order of the events.
- **Keep it where an append does not change the tree's status**, outside the tree or in an ignored
  folder, because every gate run compares that status line by line.
- **Write one line per event.** A line starts with its event word and the machine-clock time (read
  with `date` as you write it), then names who, by the session id the host assigned
  ([12l](shared-index-protocol.md)), and what.
- **The newest lock line is the lock.** LOCK TAKEN and LOCK TRANSFERRED name the one session that
  may write the tree; LOCK FREE says that no session does.

The five events, as neutral examples:

```text
LOCK TAKEN 14:02 session-a: lands the docs lane; real HEAD <parent id>, status = the 2 allowed lines, 0 staged
LOCK TRANSFERRED 14:40 session-a to session-b: session-a confirmed at 14:38 that it is idle and writes nothing more here
READY 15:05 tests lane, session-c: parent <parent id>, tree <tree id>, 3 commits; land with <script or commands>; gate exit 0 at 15:03
LANDED 15:20 tests lane, landed by session-b: <first id> .. <last id>, every tree as gated; real HEAD now <new id>
LOCK FREE 15:31 session-b: nothing is being landed; real HEAD <new id>, status = the 2 allowed lines
```

## Rules

- **Take the lock before the first write, and end it with a LOCK FREE line.** A session that writes
  while the newest lock line names another session is a second writer, whatever its file set.
- **One writer per tree, through the lock.** Every other session builds in its own clone or export
  and delivers a chain with a READY line, so a file partition is never the only guard.
- **Sub-agents never write in the tree.** A sub-agent delivers a patch, an export, or commits on a
  branch in a worktree no other writer uses (`orchestrate` § 1b); only the main session that holds
  the lock lands it in the tree.
- **Transfer the lock only after the old owner confirms that it is idle.** Waiting for that answer
  is the control, not asking for it: the LOCK TRANSFERRED line is written after the confirmation.
- **If the old owner was stopped and cannot answer, only the operator moves the lock.** A stopped
  session can be resumed later, and only the operator knows whether it will be, so the LOCK
  TRANSFERRED line quotes the operator's ruling and the time of the owner's latest checkpoint, or
  says that there is none.
- **A lane starts landing only when the real HEAD equals its chain's parent.** A chain built on
  another commit carries trees that nobody gated.
- **A lane that finds the parent moved rebuilds on the new tip and writes a new READY line.** The new
  line names the line it replaces, and nobody repairs a stopped landing by hand.
- **Treat a hand-off as a shared, mutable file.** Record its sha256 or modified time when you read
  it, and check it again at each milestone and before any branch, apply or commit step; when it
  changed, read the diff before going on. A hand-off another session amended to name a new base was
  noticed late: nothing in it marked the change except its modified time, and the build had run on
  the old base (observed once: one gate run repeated on the new base, two deviations recorded
  late).
- **Read the status before every write, not only at the start.** A session found the checkout's
  status unchanged by a second writer only because it read the status before every write
  (observed, 2026-11-04).
- **Freeze the set of packages before you build the chain, and build it once.** A package that
  arrives after the freeze waits for the next chain: five sessions rebuilt their chain as packages
  kept arriving, one after its list grew four times (observed, 2026-11-02 to 11-04).
- **Check each seam two packages share on the assembled tree.** Where one package edits a list and
  another the sections it names, no package's own copy holds both ends. Name the seam in both
  briefs, derive the check from the assembled files at integration, and fire it at a planted rename
  and a dropped clause; a gap older than both packages is a finding, not a regression (observed
  once).
- **End the chain with one coherence row for the files no package owns.** A sentence one package
  made stale in a file outside its own set has no owner: three rounds of verifiers and the
  integration agent reported five such sentences, two of them contradictions of major weight, as
  not owned and built nothing (observed once). Have each verifier list those notes under a heading
  of their own, cut the row's one-clause fixes from them, and check each fix with one test that
  reads both pages.

## The gate before every commit

Run it in the real tree under the lock, before each commit of a chain: the first with the parent the
READY line recorded, each later one with the commit just landed (now the real HEAD) as `--parent`,
and each with that commit's own patch, tree and paths file, which the READY line's script or
commands give:

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/landing_gate.py" check --repo <tree> --parent <parent id> \
  --patch <patch file> --tree <tree id> --allow '<status line>' --paths <paths file>
```

- **What it checks:** HEAD is the parent; the status is exactly the `--allow` lines, each written as
  `git status --porcelain --untracked-files=all` prints it; nothing is staged; the patch, replayed
  on the parent in a private index, writes the `--tree`; with `--paths`, the patch changes exactly
  those paths; the patch changes at least one path, and `git add --` would store exactly the patch
  from this working tree, because each changed path is still the parent's file there, is not
  ignored, and has an executable bit and line ends that this repository stores as the patch has
  them. Run it
  before you apply the patch, and allow only status lines for paths the patch leaves alone: a peer's
  edit to a changed path fails even when its line is allowed or hidden from the status, because
  `git add --` would store it in the landing commit. It writes nothing in the tree, the index or
  any ref.
- **Exit 0:** every check measured and passed, and it printed the landing commands with a pathspec on
  both `git add --` and `git commit --`; run each yourself, in its own call.
- **Exit 1:** a check failed and the output names what it saw; do not commit.
- **Exit 2:** it could not measure (a git error, a missing input, a patch that does not apply), and
  that is never a pass.
- **Write the LANDED line only after `git rev-parse 'HEAD^{tree}'` prints the `--tree`.**

## From the first day of an initiative

- **One orchestrator per lane, plus one queue owner.** The queue file's first lines name the queue
  owner and the lanes; the queue owner keeps the landing order and the last version stamp.
- **The queue and the lock exist before the first landing**, so the first landing does not invent
  the protocol under time pressure.
- **Set a freeze point before the last version stamp.** From the freeze point (90 minutes before
  the stamp, a starting value, uncalibrated) lanes land nothing and write only a drafts file, so
  the stamp lands on the tree the final gates ran on.
- **Keep a lessons slot that survives the stamp:** a file beside the queue, outside the stamped
  tree, so a lesson found after the stamp has a home until the next release lands it.

## Peers, hand-offs and the rules you loaded

- **A session keeps the `AGENTS.md` it loaded.** When HEAD or the branch moves under a session, or its
  checkout lags `origin/main`, run `git diff <start commit> HEAD -- AGENTS.md` before the next gate
  when HEAD or the branch moved, and `git diff HEAD origin/main -- AGENTS.md` before planning when the
  checkout lags, and apply what it adds (a lagging checkout once carried a 499-line cap where the
  trunk's was 500).
- **Settle overlap by symbol, not only by file.** Send a peer the symbols each test or change reads,
  private names above all, and ask which it plans to move or remove: a planned move is in no file
  list, so no file-level overlap check sees it.
- **At the start of a landing, message every live session that named the same branches in the last
  hour,** say what you are about to do to them, and wait for the answer before the first write.
- **What a peer tells you of the person's decision is news, not the person's go.** Act on it once the
  person has said it to you. When two sessions hold opposite answers, put both before the person side by
  side, each with its time, and do nothing on either until one is picked: two sessions landed the same
  branches on two answers of one person, and two hours of work ran twice.
- **Do not advise the person to wait for a peer's unfinished batch.** Say what can be built now, in a
  copy on the tip of that batch, what lands only once the batch has closed, and what may have to be done
  again. Three times the person had turned the waiting down.
- **When another session or another machine does the merging, leave the branches of its open pull requests
  as they are,** without a push or a rebase. This queue file does not reach that machine and the pull
  request does: offer the person a comment there for whoever merges, with the files, the side that stays
  and the order, and read the state on the host before each step. Two sessions repaired the same branches
  twice in one evening.
- **In a message to a peer, state an ordering as "not before X", never "after X you may".** End any
  message about pushes or pull requests by restating that each still needs the owner's own word. In
  the owner's runbook, say what each of the owner's signals (a push, a merge, the word "pushed")
  unblocks in other sessions.
- **Before acting on a hand-off, list every note of its slug and follow the newest,** then check the
  live sessions and the mtimes in the task's spec folders for a session already on the next step (12l
  says how to find the one that holds a task). A digest failure on a hand-off is a cue to look for a
  newer note, not to repair the old one.
- **Before you edit a hand-off or a prompt, look for a successor that has started from it:** the
  successor stub the note names, a newer note whose `Digest:` line names this file, a live session whose
  transcript names it (12l). Once there is one, your edit makes the sha256 it pinned false under its reader: write what changed
  into your own note and send it as a message instead (one prompt was edited about 18 minutes after its
  successor had started). For an edit with no successor yet, or one you cannot avoid, put a dated line directly
  under the title, where a resuming reader looks first, leave line 1's contract label in place, and
  keep the (old, new) pairs: a restored file must hash to the recorded digest. Where you write a prompt
  before a gate, mark which of its statements the gate will change, or give the command rather than
  its output: one said that nothing was pushed, 38 minutes before the push.
- **A session that hands its work over stops what would wake it again:** each watch, wake-up and scheduled
  prompt that it set itself. It also takes back what it had offered to do and nobody has answered yet. A
  watch left running once woke the old session while its successor was at work on the same task.
- **Woken after you handed over? Look for your successor before anything else:** by the session ids in the
  newest note of the slug, never by a session's name, which can be given twice. Read that note's status.
  When another session holds the task, change nothing and say so.
- **Read a rebase's conflict from the index stages** (`git show :1:`, `:2:` and `:3:` of the file),
  not from the markers, whose sides swap in a rebase; resolve ledger and one-line-note conflicts with
  a helper that refuses every shape it was not built for, and check each auto-merged ledger hunk's
  section with `git diff --cached`.
