## Common Pitfalls

### [2026-12-16] A commit that names its paths drops the executable bit you staged, under core.fileMode=false
- **Context**: push-hygiene-gate, committing a new hook file in a clone with `core.fileMode=false`.
- **Finding**: `git add --chmod=+x f` then `git commit -- f` recorded the new file as 100644, although `git ls-files -s` had shown 100755 a moment before, because a commit that names paths reads them again from the working tree. A plain `git commit` of the index keeps 100755, and once HEAD holds that mode later commits with paths keep it. Git skips a hook tracked as 100644 in a fresh checkout and says so only in a hint, so the hook would have been silently off for everyone who opted in.
- **Impact**: After committing an executable, read `git ls-tree HEAD <file>`, or let a test read the tracked mode of every file in the hooks folder. Commit a newly executable file from the index without a pathspec.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_check_pushed.py
- **Scope**: durable

### [2026-12-16] A remote's tracking refs are this clone's memory, not a statement about any address
- **Context**: push-hygiene-gate, deciding which commits a push publishes for the first time.
- **Finding**: Counting `refs/remotes/<name>/*` as already published let private text through in a set-up this project used three times: a clone of the local checkout, `git remote set-url origin <public address>`, a plain `git fetch`, a push of a new branch. The local-only branches stayed under `refs/remotes/origin/`. A push to a `pushurl` or to a second `url` also moves those refs as if it had gone to the fetch address, and git records no address beside them.
- **Impact**: To know what a remote holds, ask it: `git ls-remote <address>` names every ref, and the commits among them that the clone has are published. One the clone lacks means it is behind, which a hook can say but not repair.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/check_pushed.py `published_commits`
- **Scope**: durable

### [2026-12-16] The address git hands a pre-push hook has been through insteadOf already, and asking it again rewrites it again
- **Context**: push-hygiene-gate, asking the remote what it holds from inside the hook.
- **Finding**: `git ls-remote <that address>` applies the clone's `insteadOf` rules a second time, so a rule for a prefix of it sends the question to another repository, which can hold the very commits being pushed. A rule for the whole address (`-c url.<address>.insteadOf=<address>`) maps it to itself, but an equal rule already configured still wins, and an address with an `=` in it cannot be carried in a `-c` name.
- **Impact**: Compare `git ls-remote --get-url <address>` with the address and do not ask when they differ; treat that as "could not ask", which reads more history and never less.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/check_pushed.py `tips_at`
- **Scope**: durable

### [2026-12-16] A command a hook starts against a remote needs its own session, a limit on its whole process group, and the same end at Ctrl-C
- **Context**: push-hygiene-gate, the `git ls-remote` call inside the pre-push hook.
- **Finding**: Without a session of its own, ssh or git can open the terminal the person pushes from and wait there for a password. ssh is git's child, so a time limit must end the process group, not git alone. A session of its own also keeps the terminal's Ctrl-C from the group, so an interrupted wait left `ls-remote` and its transport running under process 1 until the hook ended the group on every exception, the interrupt included. Git's error text repeats the address it was given, so it is dropped.
- **Impact**: Start such a command with `start_new_session=True` and no standard input; end its process group on timeout and on any exception before raising again; never print its error text; say before the wait how long it may take.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/check_pushed.py `tips_at`
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] Try a name matcher on entries that look like ordinary words, over real history, before it blocks
- **Context**: push-hygiene-gate, matching deny-list names in every written form.
- **Finding**: Comparing letters with every separator removed caught each written form of a name, and also every place where one word ends and the next begins: the six-letter entry `sentry` refused 88 of the last 400 commits ("reports entry"). Asking for word edges wherever a match runs over a gap the entry does not have left 24, nearly all the `s` of a possessive ("the file's entry"); not letting that `s` start a word left 2.
- **Impact**: Run a new matcher over a few hundred real commits with made-up entries that are, or contain, ordinary words, and read every hit before it may refuse a push.
- **Category**: pattern
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/check_pushed.py `Stream.holds_at`
- **Scope**: durable

## External Service Quirks

### [2026-12-16] In a partial clone, a git command that needs an object the clone lacks fetches it from the remote it was cloned from
- **Context**: push-hygiene-gate, `git log -p` of the pushed commits inside the hook.
- **Finding**: In a blobless partial clone the hook's `git log -p` opened a connection of its own to the promisor remote, and when that remote was gone the hook exited 2 with git's message about it and a hint that did not apply. `GIT_NO_LAZY_FETCH=1` (in a git whose `git help git` lists it) on every call makes the object missing instead, and the hook can say what to do.
- **Impact**: Set `GIT_NO_LAZY_FETCH=1` for git calls that must not touch the network, and give a missing object its own hint.
- **Category**: external-api
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/check_pushed.py `Git.run`
- **Scope**: durable
