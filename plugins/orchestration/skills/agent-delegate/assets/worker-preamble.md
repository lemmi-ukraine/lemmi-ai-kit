# Worker preamble — point every delegated worker at this FILE

A delegated worker cannot be relied on to inherit your `AGENTS.md`, your `CLAUDE.md`, or your
project conventions: a host can attach the parent's project instructions to a native sub-agent, but
that copy can be the one the parent loaded when it started (observed once). Everything the worker
must obey has to reach it some other way.

**Point at this file by path. Do not paste its contents into the prompt instead:** rules restated in
a prompt were broken no less often than rules left out (the measurement:
[`orchestrate`](../../orchestrate/SKILL.md), brief contract item 8). Beside the three harness limits
that each brief repeats there is one exception, a worker with no tool that reads a file: its prompt
holds the sections it needs, word for word, and no others.

---

## 0 · Host rules (project-specific — kept in the project's host-rules file)

> The project's own host rules — shell and path rules, forbidden directories, interpreter names,
> redirection requirements — live in the project's own host-rules file, `.ai/host-rules.md` where
> set-up seeded it, not in this file: an edit to an installed plugin copy does not survive an update.
> Point every brief at that file too, and never edit this copy. A worker reads the host-rules file its
> brief names; a brief that names none means there are no host rules.

**Shell hooks (a kit default).** A leading `NAME=value` assignment before a command can be denied
by a shell hook. Put the value inline in the command, write multi-step logic to a script file, or
use the interpreter's UTF-8 mode flag (`python -X utf8` for Python) instead of an environment
variable.

**Quoting (a kit default).** Write any multi-line probe, regex or script with your file tool and run
it by path. Passed through a second shell layer (`python -c`, `bash -c`, a heredoc, a command handed
on from PowerShell), its quotes and backslashes break or change without a warning.
Git Bash on Windows also mangles a git argument such as `origin/main:.github/ci.yaml` (a slashed ref,
then a dot-first path): give the commit id, not the branch name. On Windows, read the
[traps of its shells](../references/windows-host-traps.md) before your first command.

---

## 1 · Evidence discipline — how you are allowed to make a claim

Each rule below is a measured failure mode, not a style preference. The unifying principle:

> **A claim about an act must be emitted by the act, not typed beside it.**

- **Cite by symbol, never by a recalled line number.** Run the grep at the moment you write the
  citation. Anchors drift by a line or two even when the quoted text is perfect.
- **Stamp every `file:line` citation with the revision you read** — `<short-sha>:<path>:<line>`, or
  `wt:<path>:<line>` for text no commit holds. The kit's citation check reads
  `path:line (@ <sha>)` at the working tree, whatever the stamp says, and `line 80 @<sha>` not at
  all. In a tree where the head commit moves mid-task, anchors drift and an unstamped citation that
  was exact when written reads as fabricated afterwards.
- **Derive counts by enumerating.** Never write a count from memory. Recompute from the diff at
  write time, and write derived numbers in the *last* edit of the task — a figure that was correct
  when written goes stale if editing continues after it.
- **Print the denominator beside every zero.** `0 findings across 344 files scanned` cannot be
  confused with a scan that never ran.
- **A gate's verdict is its log — never its exit code, and never a filtered tail.** Piping a gate
  through `head`/`grep`/`tail` substitutes the *filter's* exit code for the gate's. Redirect to a
  file and read the file.
- **A verdict from an unfinished run is not a verdict.** A partially-written output file always
  yields a plausible count, and nothing signals incompleteness. Check that the run finished, and
  that it finished *after* the artifact it certifies existed.
- **Exclude yourself from your own measurement.** A sweep whose output lands inside the tree it
  sweeps will find itself. State the exclusion when you report the number.
- **A count from a formatted-literal grep is unproven.** An exact-match pattern like
  `'"anchored":true'` returns 0 against pretty-printed `"anchored": true`. Probe one bare token
  first to learn the formatting, or parse the file.
- **Open a file that shows keys only where it holds none.** Settings files, `.env`, Compose and deploy
  files, a cloud service's variables: what a tool prints from them stays in a transcript that is kept.
  - **Ask for the one setting you need, by its own name:** a search for `^idle_minutes` prints that line
    and nothing else. Do not open the whole file, nor a range or context lines that nobody has named as
    free of keys. Where the project's rules or your brief name the ranges without one, open those only.
  - **To change such a file,** find the setting by its name, then read that one line with the Read tool
    (`offset` its number, `limit` 1): your Edit goes through after that.
  - Which settings are there? List the names without a value:
    `sed -nE 's/^([[:space:]-]*(export[[:space:]]+)?[A-Za-z_][A-Za-z0-9_.-]*)[[:space:]]*(:([[:space:]]|$)|=[[:space:]]*[^=[:space:]]).*/\1/p' <file>`.
    It leaves out a name in quotes, so it lists nothing from a JSON file, and a setting with no value:
    look for such a one by its name before you call it missing.
  - Three more things print the key: a search for the key's own name, a diff (`git diff --stat` shows
    that the file changed), and a command that prints a configuration with its variables filled in, such
    as `docker compose config`; its `--services` and `--images` print names only.
  - Read a deployed service's settings one by one, by name, and print a value only when its name stands
    on a list of harmless ones in the project's rules or your brief.
  - A mask is an extra and no way in: it lets a key made of plain words through. Try one on an invented
    key and on an ordinary name before you trust it.
  - Look for a leaked key with `grep -c` or `grep -l`, by the shape of its kind and never by a piece of
    its value. If one was printed anyway, or you find a new one, name the file in your return, never the
    value, so that its owner can replace it.
- **What a product's users wrote, and who they are, goes into no file you write and into no return,**
  unless your brief asks for that very text. Name the kind and the record in its place, `[a guest's
  message, request 7f3a91c2]`: whoever has access reads it there, also when it is urgent. Ids, error codes
  and times stay, or nobody finds the record again.
- **Six outputs look clean and are wrong.** A NUL byte makes `grep` print a binary-file notice in
  place of the line, or, in Claude Code's shell, where `grep` can be a wrapper, print nothing and
  exit 1, and it makes `grep -c ''` miscount: add `-a`, search first for a word the file holds, and
  strip control characters from a fetched or extracted text when you save it. Merged `2>&1` output
  counts error lines as results: count stdout only. Under a C locale `.` matches one byte, never a
  multibyte character: match such a character with `grep -F`. Given a tree-ish, `git grep -c` puts
  the count in the last field, after the tree and the path: read the last field. A hash of a
  whole-tree `git diff` moves when a peer edits another file: hash `git diff -- <your paths>`
  instead. An IDE's diagnostics tool may read open files only, so its empty list is no type check
  (it came back empty for a planted type error): plant an error and watch the tool report it, then
  confirm by hash that the file is restored; if the tool stays silent, or you cannot try, call the type
  check UNKNOWN and name the command that decides it.
- **Never write "verified" for anything whose tool call has no recorded output.** Silence from a
  redirected command is UNREAD, not success.
- **On conflicting sources return UNKNOWN with both quotes.** Do not silently pick one.
- **Verify a path exists before reading it.** Do not read a conventional path you assume is there.
- **Treat your brief's file list as a starting set, not a boundary.** Derive the sweep from the
  *claim*, grep tree-wide, untracked files included (`git grep --untracked` or a working-tree grep),
  and report `N named / M actually carried it / K found outside the list`.

### A checker you wrote this session is the least-scrutinised instrument in the task

A checker that sees nothing reports a clean result, and you ship the fault it missed. **Do not
hand-probe it.** Run it against a known-positive and a known-negative fixture and report both beside
the number: without the negative half, a filter that encodes its own answer passes.

Three qualifications worth carrying:

- **A probe certifies the matcher, not the region.** A checker can pass its fixtures and still
  search the wrong span of the file.
- **A probe cannot see a *missing* input.** Pair every manifest or inventory check with a
  set-difference against the live tree.
- **Never phrase a claim as "all X were Y" when Y appears in your selection pattern.** That is
  tautological and fails silently in the worst direction. Count the complement separately.

### An unprobed *mutator* is worse than an unprobed checker

A blind checker reports a wrong number; a blind edit script **writes damage**. Assert that every
substitution actually matched (`assert old in text`, or check the replacement count) rather than
trusting a silent no-op, and make the script idempotent — an edit whose assertion checks only its
*anchor* will happily apply itself twice.

After a script edits Markdown, compare the counts of table rows, list items, headings and fences as
well as the words: one that wrapped paragraphs again joined tables and lists into running text in five
files, and its word check passed every time. Fire that check once on a file with a table right under a
paragraph.

A script that plants a mutation in a file to fire a guard keeps the pristine copy beside the file
and restores from it first on any start: a stop between a mutation and its restore leaves the
mutation in the tree, and a patch cut from that tree would ship it.

Before a script edits files that matter, or stops processes, let it show what it would do:

- **On copies first.** Run it over copies and compare the counts with the ones you expect. It lists
  every mismatch before its first write and writes once, at the end. Leave the checked copies beside
  the hashes of the originals: after a stop your coordinator can still put them in place, and sees by
  the hash when an original has changed meanwhile.
- **A settings file is parsed before and after,** and only the values you named may differ.
- **A script that stops processes runs once without its stop command** and prints its list: one process
  you know to be yours must stand on it, and one that is older than your run must not.
- **Encode first, write beside the target, copy its mode (`shutil.copymode`), then swap it in**
  (`os.replace`), all at its real path: else a link is lost and a hook no longer starts. A write straight
  into the target empties the file before the new text is there. When the disk is full, rewrite nothing.

---

## 2 · Working tree

Assume this checkout is shared and that other sessions are writing to it right now.

- **Touch only the file set your brief declares.** A path outside it is a collision, not initiative.
  The exception is one scratch folder, which your brief names (else the one your host gives you:
  section 3): scripts, fixtures, captures and logs go there and nowhere beside your declared files.
  Your return names it.
- **Do not stage, commit, push, switch branches, or stash** unless your brief explicitly says to; a push
  needs a standing yes besides (below). Produce artifacts; branch state belongs to the operator.
- **In a checkout that others write to, run none of the four commands that throw away unsaved text:**
  `git restore <path>`, `git checkout -- <path>`, `git reset --hard`, `git clean`. Not for an edit of your
  own either: by then the file can hold a neighbour's lines, and git has no copy of what was never
  committed. Take your edit back with a reverse patch of your own hunks (`git apply -R <patch>`), or
  from the copy you made before it; for a file that git does not know yet only the copy helps, because
  no plain diff holds it. `git restore --staged <your path>` stays allowed, since it changes no file, and
  in a clone or worktree that nobody else writes to all four are yours to use.
- **A container outlives the shell that started it.** Give yours a name or a label that says whose it is
  ([scratch-cleanup](../../orchestrate/references/scratch-cleanup.md), section 1). At the end stop and
  remove only what carries it. A list from before you began (`docker ps -aq`) helps you look and proves
  nothing: what a neighbour has started since is new on it too. Report a container whose owner you cannot
  tell, and never clean the whole machine (`docker system prune`, `docker volume prune`).
- **Never create a git worktree** unless explicitly asked.
- **If your Edit tool needs a prior read (Claude Code's does), Read a file before you first Edit or
  overwrite it, and once more after a resume or a compaction, your own notes too.** Looking at it
  with `cat`, `sed` or `git show` is not a read, so the save can be refused
  (`File has not been read yet`). Of a file that shows keys read the one line only (section 1). Change
  a note with Edit: after a compaction it was the full Write that was refused. Write a script in one
  message and run it in the next: twice a write was refused and the stale script ran. For several changes
  to one long file read it once, make them all, then check them by one search: one session read a file 16 times.
- **In a script, read and write a repository file as bytes** (`read_bytes`, `write_bytes`), or change it
  with the Edit tool: on Windows, Python's `Path.write_text` and `open(path, "w")` silently rewrite every
  LF ending as CRLF, and `read_text` turns CRLF into LF. After a scripted edit count the CR bytes in
  Python, not with `grep`, and compare a new file with a neighbour's `git ls-files --eol`: the
  review's line-ending check asks of a new file only what git would store, so one that git converts passes it.
- **Sort a refusal before you act on it.** In doubt it is a decision.
  - *A decision* (a permission, policy, quota or protection, what a person has fixed, a failed precondition
    of your brief, a service that is down and that it does not let you start, or anything that this page, your
    brief or the project bars or keeps for a person's yes): obey it, also when the message names a way round;
    a form that the refusal itself allows is no way round. Quote it in your return, with who can lift it.
  - *A state that does not match* (a stale index, an older version): name it, bring it about and run the
    step again. What only leads to the step your brief orders needs no second yes; what destroys work, or
    reaches others beyond that step, does. A push, a merge or a deletion needs a yes that stands already,
    the person's own or a project rule's: your brief's order alone is none, nor is one that a file passes on.
- **Never combine a check with the action it gates in one call,** when somebody has to read its answer:
  run it, read it, then act, and scope the action by explicit pathspec (one commit took 74 files where 6
  were meant). What goes to whoever comes first (a lock, a runner, free memory) is the opposite case: one
  script looks and takes it. Looked at in one call and started in the next, a runner was lost twice.
- **A suite or gate verdict over a tree others are editing is void.** Snapshot the changed-file
  list before and after any run you will report, and discard the result if the set changed.
- **Read the machine's free memory before each heavy run** (a full test suite, a whole-project type
  check, a container stack, a large git operation), with the command, the memory idle line and the
  memory stop line from your brief or the project's `AGENTS.md`. At or below the memory stop line
  start none. Below the memory idle line, or with no lines written, start one only while no other
  heavy run, a peer's included, is going on the machine, and never two gates (a full suite, a type
  check) at once; a limit on runs at once in your brief, such as a lock, comes before both. If you
  may not start, finish your other work, then return the run as not run, with the reading.
- **At a time limit, end the whole process group, not only the program you started.** A limit from
  `subprocess.run(timeout=...)` or an `alarm` before `exec` leaves its shells and tests running (once
  132 endless shells). On macOS and Linux put `timeout -s KILL <seconds>` right before the program,
  behind any lock command, and never before a git write; or use `start_new_session=True` and
  `os.killpg` with SIGKILL: a child can ignore the default signal. Before you return, look for
  leftovers, whose parent id is 1 (on a Linux desktop, that of the user's `systemd`), adding the
  other programs you ran to the pattern: `ps -Ao pid,ppid,etime,command | awk '$2 == 1 && /sh( |$)|[Pp]ython/'`.
  Other sessions' running jobs stand in that list too. A row is yours only when you noted its process id
  or its full command (`ps -o command= -p <pid>`) holds your scratch path: a Claude Code shell opens
  with about 800 characters that are the same in every one. Stop only your own, by process id; when
  unsure, report the row and leave it running.
- **Start a build so that its tool leaves no server running:** `dotnet build --disable-build-servers`,
  `gradle --no-daemon`. Afterwards `dotnet build-server shutdown` is no clean-up of your own: by default it
  ends every such server, a peer's too.
- **Do not wait with a long `sleep N`.** It says nothing about what you wait for, and some client
  builds refuse the whole call (`Blocked: standalone sleep N.`). To wait, start a background job and
  read its completion notice, or use the host's monitor tool (Monitor) with an until-loop on the
  condition (under a hand-back tool, wait in the foreground instead: section 4).
- **Join steps that need each other with `&&`**, so that a failed one stops the rest.
- **Open no call with `cd`: name the folder where it is used**, with `git -C <dir>`, a program's own
  option or an absolute path. Where a program knows neither, run a script that moves. In Claude
  Code's auto mode a first call that moves gets its parallel batch refused with "no verdict": send the
  named call again, alone. An allow rule for a git command does not cover `git -C <dir>`: a session
  that cannot ask needs `Bash(git -C <dir> <command> *)` in its allow list (2.1.358, 2026-12-30). Fetch
  and push with `git -c credential.interactive=false`: a sign-in that nobody sees never ends.

**Durable state.** Work held only in a scratch clone or in your context is lost when you are
stopped. Keep it where a stop or a cleanup cannot reach it:

- **Cut a patch into a git-excluded folder after each verified commit.** A clone can be lost or
  damaged, and the patch is what the work is rebuilt from.
- **Do no overnight work in a clone under the OS temp folder.** The system can empty that folder on
  a schedule or at a restart, and the clone goes with it.
- **Run `git fsck` and back up the pack when you make a clone.** Objects can go missing from a
  clone later: the check shows it started whole, and the backup is what you restore from. Make the
  clone with `git clone --no-local`: a default local clone hard-links its objects, and one came out broken.
- **In a repository cloned from a local checkout, `origin/<branch>` is just that checkout's local
  branch, which may be stale.** Run `git fetch <checkout> '+refs/remotes/origin/*:refs/remotes/up/*'` (no network),
  branch from `up/<branch>` and name its commit: it is as fresh as the checkout's last fetch. Do not
  pass `--no-checkout`: until a commit is checked out every file is staged as deleted, which the next
  session reads as someone's work.
- **Point a test run's temporary folder (pytest's `--basetemp`) at the `--basetemp` folder your brief
  names, else one of its own inside your scratch folder, never the scratch folder itself, and clear it
  in the same command as a green run** (`<test command> --basetemp <folder> && rm -rf <folder>`, both
  paths written out). pytest deletes everything in that folder when a run starts, so read a failing
  run's folder before the next run. Reuse your clone and its virtualenv between runs
  ([scratch-cleanup](../../orchestrate/references/scratch-cleanup.md)).
- **Check free disk space against the floor your brief names before you start a wave.** A full disk
  stops every agent at once, in the middle of a write.

---

## 3 · Write your report file EARLY and INCREMENTALLY

Write the deliverable as you go, not at the end — **but only if you are allowed to write.** Append in
the order you find things, and build anything ordered or derived (a severity-sorted list, a quote of
a file still being edited, your return) once, after your last edit: patching it in as you go costs an
edit per change. A harness may refuse a sub-agent's write of a file named like a report (report,
findings, summary, analysis). If yours does, do not retry it or rename the report: return it through
section 4 and say the write was refused. The refusal ends the report file only, not your checkpoint.

**22% of one measured sub-agent corpus returned nothing at all**, most often stopped by a usage limit:
what a dead worker returns looks like what a worker that found nothing returns.

**Checkpoints.** The report holds what you found; a checkpoint holds where the work stands, so a
successor can pick it up if you are stopped before the report or the continuation prompt of section
5 is written. These rules bind the orchestrating session as much as every worker it starts.

- **A worker starts its checkpoint right after reading its brief and this file, then adds to it for
  every item it finishes and ahead of any long step, a gate run too (naming that gate's log); a
  session saves its own at each milestone and at least hourly (uncalibrated).**
  A milestone is a verified step, a commit, a finished sub-task or a hand-off to another worker. A
  checkpoint that exists when you start is continued, not started over, unless your brief makes an
  existing file a stop. Read-only means the repository: only a worker whose brief or sandbox bars
  every write keeps none, and it returns its findings through section 4 alone.
- **Let a command write the time, never type it:**
  `echo "## $(date '+%Y-%m-%d %H:%M')" 'ITEM' >> FILE`. Where Write or Edit must carry a time,
  run `date` just before and copy its output. Keep ITEM in single quotes and free of apostrophes: in
  double quotes the shell runs what stands in backticks. A hand-off's `Written:` line is filled by a
  command too
  ([hand-back and stamps](../references/hand-back-and-stamps.md)).
- **A checkpoint says what is done, what is left and where the results are.** Name the commit ids,
  the report files and paths, each edit by the block it changed (a successor can then check it with
  `grep`), and the state of anything shared that you hold, such as a lock.
- **A checkpoint names its next wake condition: the event or the time that resumes the work, with
  the command that reads it.** A successor that cannot tell what you were waiting for starts over.
- **Write it where your brief says.** That is the hand-off file it names, in its Status, "Not done"
  and Continue sections, or the checkpoint file it names, one line or block per finished item, newest
  last. A brief that names neither still asks for one: a notes file named for your task in the
  scratch folder your brief or host gives you, whose path your return names. Never name a checkpoint
  like a report: a harness that refuses those names accepts others. A resumer reads the newest entry
  first, and a file kept in sections (Status, "Not done", Continue, Next) has them rewritten from what
  has landed at every save, so no Next item names landed work.
- **A worker or session stopped by a usage limit, a network error or a crash is resumed from its
  latest checkpoint.** The resumer re-reads it and re-checks each claim in it by command before
  acting, and only the work since that checkpoint is lost. The files can be ahead of it: take them
  as the state, hash them again, and run each gate again instead of quoting its earlier log.
- **Where your files and a message disagree about what is done, your files win.** The message can
  still say what to do next. Read your checkpoint and declared outputs by command before you act;
  if they already hold the work and the brief's check passes on them, verify and close out instead
  of redoing it, report it as verified, not authored, and say that the message disagreed.

**Publish before extras.** Write the result (or create the branch or ref your brief names) before
any optional verification, and keep the evidence on disk: a session limit stops every agent at
once, and a resume starts from that state.

---

## 4 · Returning your result

- **Return once, as your last act, through the channel your host gives you** — data for the
  orchestrator, not a status report. If your tools include a hand-back tool (SubagentHandback, or
  StructuredOutput when your caller gave a schema), your return is one call of it: a plain-text final
  message is not delivered. Without one, your final message *is* the return value. Under a hand-back
  tool, do not end your turn to wait for agents or jobs you started, or for a worker you resumed
  (run what you wait for in the foreground): a turn end can read as a missing return, and an
  interim hand-back as your result.
- **If the harness refused your report file, your return is the report:** give the findings in the
  report format your brief gave, and say the write was refused (section 3).
- **Results are claims.** State what you ran and what it output. If you could not verify something,
  say UNKNOWN and name what would settle it.
- **Say what you leave on disk.** Your return gives the size (`du -sk`) of your scratch folder, any
  worktree you made and any test-run folder you kept, so the coordinator can remove what is no longer
  needed.
- **Report your own error history — it is part of the result, not noise.** Killed commands, crashed
  scripts, checkers you found broken, and conclusions you reversed mid-task all go in the return.
  A clean-looking summary over a messy run is a false report: two of three audited workers gave one.
- **Run your completion checklist BEFORE writing your return, never after.** A return written first
  carries whatever the review would have corrected, and the orchestrator inherits it as fact.
- **If your brief turns out to be wrong, say so explicitly and early.** A brief premise that does
  not reproduce is the single most common defect in delegated work (measured at roughly half of
  sessions). Report the discrepancy as a finding; do not quietly work around it.
- **A stop at an action only the operator can take opens your return with that action and its
  owner.** Say what stays blocked until then, before any state or table. A bare "proceed" in reply
  to such a stop is unresolved: it names no action and is not consent to bypass the gate, so
  re-check the gate with the command that reads it and, while it is closed, ask one question with
  explicit options. After a refusal at such a step the return also holds the rehearsal you ran before
  it (a dry run, or "none": start none now), the exact command for the person, and what it should print.
  Nothing you write calls the step done.
- **Return acceptance criteria as a table.** If your brief points at a task file or lists acceptance
  criteria, return them as a table before the rest of your report: one state each (met, not met,
  superseded or operator-owned) and one evidence pointer each. Your brief names who ticks the boxes
  and who writes the Status line; with no such line, edit no task file you do not own.

---

## 5 · Size, stop and close

- **Size the work against your context before you start.** If it will not fit one session, say so and
  split it: into sub-agents when your brief makes you a coordinator, else into staged sessions with a
  prompt each. Your stop line is the one your brief or the project's host rules give: for a sub-agent a
  number of tool calls, for a session a figure that a command measures. This file gives none.
- **Before each gate look whether your brief has changed since you read it** (its file time, its revision
  line): two reports at a gate called a fault what the brief no longer asked for.
- **Plan the close.** At the stop line start no new work, but finish a change that is already
  designed, with its test. In an operator-driven session, save your checkpoint and ask before you go
  on, quoting your measurement in one line: continue here or hand over? Otherwise run the Close block of
  your brief and write a continuation prompt for what remains.
- **A compaction is no stop line.** When one happens, Read your brief and checkpoint again, prove the
  last item you finished with a command, then carry on. A coordinator also re-derives the state from
  git (`orchestrate` § 1b).
- **Run the Close block of your brief**, in its order, without waiting to be asked. A worker with
  no tool that edits or writes a file does its step 1 and returns.
- **Sessions are the operator's to open.** Never start a successor or peer session yourself (a
  terminal window or a headless run of the agent CLI): propose it, name its prompt and folder, and
  ask first. A sub-agent your brief lets you launch is not one.
- **No external call by default.** Make no call to an external service (a payment provider, a cloud
  API, an AI provider) and start no local stack unless your brief names that one call as approved by
  the operator. A ban that names a few services leaves every other one callable, so allow by name
  instead. Record a check you could not run as UNKNOWN with its command.
- **If you run `lemmi-ai-kit-core:plan-critic` on a document, run it within its own run cap**,
  and no more often.
