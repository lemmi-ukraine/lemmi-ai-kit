# Sharing a change — from an edit to one pull request

`team-progress` and `team-docs` share every change this way. The rules at the top of the skill that sent you
here hold in each step.

- [1. Where the change goes](#1-where-the-change-goes)
- [2. Is there an open change of this file](#2-is-there-an-open-change-of-this-file)
- [3. Make the worktree](#3-make-the-worktree)
- [4. Commit](#4-commit)
- [5. Check for passwords and keys](#5-check-for-passwords-and-keys)
- [6. STOP: the member decides](#6-stop-the-member-decides)
- [7. Push, and open the pull request](#7-push-and-open-the-pull-request)
- [8. Ask for a review](#8-ask-for-a-review)
- [9. A copy left in the checkout](#9-a-copy-left-in-the-checkout)
- [10. Clean up](#10-clean-up)
- [When the member cancels](#when-the-member-cancels)
- [When something changed in between](#when-something-changed-in-between)
- [Without the list of pull requests](#without-the-list-of-pull-requests)
- [When a command fails](#when-a-command-fails)

Copy the ten steps into your notes and tick each: it is easy to skip 2, the first half of 7, and 10.

| Word | What it stands for |
|---|---|
| `<team>` | the absolute path of the team project, as `where` prints it |
| `<default>` | its default branch |
| `<file>` | the file, from the team project's own folder: `tasks/BUG-late-refund.md` |
| `<name>` | the change on this machine: the slug of its first task, the name of the doc, or `progress-page` |
| `<tree>` | the absolute path of the change's worktree, `<team>/.ai/tmp/changes/<name>` |
| `<branch>` | the change's branch on the host, never `<default>` |
| `<start>` | the branch it starts from: `<default>` for a new change, `<branch>` for an open one |

Write each value itself into a command, no shell variable and no `$PWD`: a host such as Claude Code cannot see which folder
such a command is for, so it asks the member about it or refuses it. Run each block as it stands, and read what it printed
before the next one.

**Run status.** These `gh` commands were run on GitHub as printed, with `gh` 2.106.1: those of steps 1 and 2 on 2026-12-25, and
`gh pr create` of step 7 on 2026-12-26. What says "unverified" was not run there.

## 1. Where the change goes

```bash
git -C "<team>" -c credential.interactive=false fetch origin && git -C "<team>" remote set-head origin --auto
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project where --from "<absolute team project>"
```

Go on only when the first line ended with 0, so both of its commands did: on 1 a branch may be old, on 128 the host did
not answer. `credential.interactive=false` makes git fail where it would open a sign-in that nobody sees. `set-head` asks the host which branch is the default one; after `Not a valid ref`, `where` would still name the
old one. Then the clone follows one branch only: the member runs `git -C "<team>" remote set-branches origin "*"`, and you begin again.
When `where` still gives no name for the default branch, give the member its line and stop.

Then the address, without a password that may stand in it. Never run `git remote -v`, which prints it whole:

```bash
clean() { sed -E -e 's/.*[?#].*@.*/not shown: it can hold a password/' -e 's#^([A-Za-z][A-Za-z0-9+.-]*://)?.*@#\1#' -e 's/[?#].*//'; }
git -C "<team>" config --get remote.origin.url | clean
git -C "<team>" remote get-url --push --all origin | clean
gh api --hostname github.com user --jq .login
```

- The first line gives the host, `<owner>` and `<repository>`. The second is where a push goes: one line, with
  the same owner and repository (`https` or `ssh` makes no difference). Two lines, or another place: show both and ask.
- An address with a short name in place of the host (an ssh alias) does not say which host it is: ask once for the
  host, the owner and the name of the repository.
- The login is the member's. Another host than `github.com`, no `gh`, or exit 4: see
  [Without the list of pull requests](#without-the-list-of-pull-requests).

## 2. Is there an open change of this file

```bash
gh pr list -R "github.com/<owner>/<repository>" --state open --limit 200 \
  --json url,title,author,headRefName,baseRefName,isCrossRepository,changedFiles,files \
  --jq '{read: length, cut: (length >= 200), found: (map({url, title, by: .author.login, head: .headRefName, base: .baseRefName,
    fork: .isCrossRepository, files: .changedFiles, files_cut: (.changedFiles != (.files | length) or any(.files[]; (.changeType // "RENAMED") == "RENAMED")),
    holds: (.files | map(.path) | map(select(IN("<file>"))))}) | map(select(.files_cut or (.holds | length > 0))))}'
```

Several files: `IN("<file>", "<another file>")`. **For a task that is not on the default branch, and for a new one,** use
`startswith("tasks/")` in place of `IN(…)` and look for its slug: it can be waiting in a pull request.

The answer is complete only when the command ended with 0 and nothing was cut:

- `cut: true`: run it again with 1000 in both places. Still cut: the list was not read.
- `files_cut: true` and your file not in `holds`: the host names at most 100 files here, and a renamed file by its new name only
  (a `gh` before 2.88 does not say which files were renamed, so there every pull request is marked). Read them all with
  `gh api --hostname github.com --paginate "repos/<owner>/<repository>/pulls/<number>/files?per_page=100" --jq '.[] | .filename, .previous_filename // empty'`.
  Your file is not in that list either: leave that pull request out, and it no longer counts as cut. A renamed file's old name
  stands right under its new one: when yours is that old name, the pull request moves it, so read and change it there under the new name.

First leave out each one with `fork: false` whose `head` is `<default>`: it carries the default branch elsewhere and is no change
of this file. Then the first row that fits what is left counts:

| What is left | What you do |
|---|---|
| nothing, and the answer is complete | a new change |
| one with `fork: true` | name it and its author, and stop. Its branch is not in this repository |
| there are two, or `base` is not `<default>`, or `head` is a branch that stays, such as `develop`, or `files` is much more than such a change needs | it can be a release. Name each with its author, `head` and `base`, and ask which one, or none |
| one, by this member's login | continue it, and say so |
| one, by somebody else | name the pull request and its author, and ask: add a commit to it? |

**To continue an open change,** `head` is `<branch>` and `<start>`. The skill's rule 2 says which branch names may go into
a command; name any other and stop. Fetch it, and read the file there, because its status there is the one that counts:

```bash
git -C "<team>" -c credential.interactive=false fetch origin "+refs/heads/<branch>:refs/remotes/origin/<branch>"
git -C "<team>" show "origin/<branch>:./<file>"
```

Keep the `./`: Git Bash garbles the argument of a file such as `.github/x.yml` without it.

**For a new change** `<branch>` is `task/<slug>`, `doc/<name>` or `progress-page`. Ask the host whether the name was used before:

```bash
git -C "<team>" -c credential.interactive=false ls-remote --exit-code origin "refs/heads/<branch>"
gh pr list -R "github.com/<owner>/<repository>" --state all --head "<branch>" --json url,state,headRefOid
```

Exit 2 of the first means that the host has no such branch, 128 that it did not answer: then stop.

| The branch | The list | What you do |
|---|---|---|
| not there | `[]` | the name is free |
| there | `[]`, and `git -C "<tree>" merge-base --is-ancestor "<the branch's commit>" HEAD` ends with 0 | this change was pushed and has no pull request yet: [Only the pull request is missing](#7-push-and-open-the-pull-request) in step 7. When `HEAD` is a later commit, the table has the push too |
| there | `[]`, and any other end, or no `<tree>` | somebody else's: try `<branch>-2`, then `-3` |
| either | a pull request | the name is used up, also when the host deleted the branch after the merge: try `<branch>-2`, then `-3` |

With a number, `<name>` gets it too. A `<tree>` that a used-up name left behind: when the list says `MERGED` and its `headRefOid` is the `HEAD` there,
all of it was sent, so run the command of step 10 with that commit. Else show the member what it holds, and ask.

## 3. Make the worktree

First, what the member's checkout holds:

```bash
git -C "<team>" -c core.quotePath=false status --porcelain --ignored -uall -- "<file>"
git -C "<team>" ls-tree --name-only "origin/<start>" -- "<file>"
git -C "<team>" log --oneline "origin/<default>..refs/heads/<default>"
```

- The first prints `??`, `!!` or a first letter `A`, and the second prints nothing: the file is only on this machine. Copy it into
  the worktree, and do step 9 later.
- The first prints one of these, and the second prints the file: the host has it too. **Never copy the member's file into the worktree,**
  because that takes back what others changed on the host since. This shows what differs, `+` for a line that is only in the member's
  copy and `-` for one that is only on the host:
  `git -C "<team>" diff --ignore-cr-at-eol -U0 "origin/<start>:<file>" -- "<file>"`. When it prints nothing, go on. Else see whether the copy
  is only an older version of the file:
  `git -C "<team>" log --oneline -1 --find-object="$(git -C "<team>" hash-object -- "<file>")" "origin/<start>" -- "<file>"`. When this prints
  a commit, the host's file stands: go on, and ask nothing. Else the copy is an edit of the member's: show the difference, and ask which of
  its lines belong in this change, or whether to go on without it. Write those lines into the file in the worktree by hand. In each case
  do step 9 later.
- The first prints anything else, such as ` M`: the member edited this file and did not commit it. The change will not hold that
  edit, and a later pull stops on it. Name it, and ask one thing only, whether to go on without it. When the member wants to share
  that edit too: lines that the skill in use may change go into the file in the worktree by hand, as above, and the table of step 6 names
  them. Any other edit the member commits themselves, on a branch of their own: you make no commit of it, because a skill opens no second
  pull request for a file. Say so, and ask again whether to go on without it. Only when the first request was to share that very edit, such
  as a doc the member changed in the checkout, the request is the answer: take its lines in by hand, and say that a later pull still
  stops on the copy in the checkout.
- The third prints commits: they are not on the host, and a later pull stops on them. Name them, and ask the same.
  `unknown revision` means that there is no such local branch; go on.

**Each edit and each commit found here waits for the member's answer before you make the worktree.** A yes to the change itself is
no such answer, and to tell of it afterwards is too late.

```bash
git -C "<team>" check-ignore -q "<tree>" && git -C "<team>" worktree list --porcelain && git -C "<team>" branch --list "change/<name>"
```

It prints nothing at all when git would see the folder: stop, and say that `.ai/tmp/` has to be ignored first, by the kit's set-up,
or that the checkout's branch is older than the set-up. When something is there already:

| What is there | What you do |
|---|---|
| `<tree>` is in the list | an earlier request left it. Show `git -C "<tree>" -c core.quotePath=false status --porcelain --ignored -uall` and `git -C "<tree>" log --oneline HEAD --not --remotes=origin`, and read on below the table |
| the branch `change/<name>`, and `git -C "<team>" log --oneline "change/<name>" --not --remotes=origin` prints commits | show them, make the worktree again with `git -C "<team>" worktree add "<tree>" "change/<name>"`, and read on below the table |
| that branch, with no commit of its own | nothing can be lost: the command below, with `-B` in place of `-b` |

`<tree>` in the list as `prunable` means that only its entry is left: `git -C "<team>" worktree remove "<tree>"` clears it, then the last two
rows.

**What an earlier request left goes out with this change when you continue it.** Continue it without a question only when each commit and
each file there does what the member asks now, as after a stopped session. For anything else, such as a start of the task that the
member did not send, name it and ask whether it belongs in this change:

- yes: continue it. The table of step 6 names those commits too.
- no, keep it: this change is another one. `<name>` gets `-2`, then `-3`, and `<tree>` with it. Look once more what is there under that name.
- no, it is not wanted any more: [When the member cancels](#when-the-member-cancels), then make the worktree anew.

Only when nothing of the change is there:

```bash
git -C "<team>" worktree add --no-track -b "change/<name>" "<tree>" "origin/<start>"
```

`--no-track` stays, else a plain `git push` could go to the default branch. When `<file>` is on the host and not in the new
worktree, git is set to show a part of the files only: `git -C "<tree>" sparse-checkout disable` changes that for this worktree alone.

**When a sandbox holds git back.** `Operation not permitted` or `Read-only file system` for a path below `.git/worktrees` means that this session's
sandbox is on. It keeps that folder closed, so this command fails, and so does each later one that writes through `<tree>`: `add`, `commit`, `rebase`,
`worktree remove`. Ask to run that one command outside the sandbox, in the way this host has for it. Where that is not allowed, say so, give the
command for the member's own terminal, and go on when it is done. Never make a clone or another folder in place of the worktree. The refused
command can leave the branch `change/<name>` behind: see the table above.

## 4. Commit

Write the file in `<tree>`, as the skill says. Then write two files **beside** the worktree, so that they are in no
commit: `<tree>.title.txt`, one line that says what changes, and `<tree>.text.md`, two to five lines for the reader of
the pull request: which task, from which status to which, and why; for a doc, which question it answers and what was not checked. Put titles, logins and addresses in backticks:
a bare `@login` sends that person a message.

```bash
git -C "<tree>" add -f -- "<file>"
git -C "<tree>" commit -F "<tree>.title.txt"
git -C "<tree>" log --oneline "origin/<start>..HEAD"
git -C "<tree>" -c core.quotePath=false diff --name-only --no-renames "origin/<start>...HEAD"
```

`-f`, because an older set-up lets git ignore `tasks/` and `docs/`. The last two lines show what a push will send: every commit of
this change, also those of a stopped session, and every file. A file you did not write came from a hook of the project or from
that session: show it to the member, and ask.

## 5. Check for passwords and keys

A password or a key that you met before this step, in the member's own words too, stays out of every file and of every answer
of yours: say of which kind it is and where it stood, never the value.

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project preflight \
  --project "<absolute worktree, as the team project>" --branch "<branch>" --text "<absolute title file>" --text "<absolute text file>"
```

- `ready`: go on, after each `note:` line above it. A path that no colleague can open becomes a sentence that says what is
  there. Make the commit again as under `refused`. A mail address stays only when the member says so.
- `refused`: tell the member which file, line and kind, never the value. Take it out where it is. When it stands in a
  commit, a further commit that deletes it would still send it, so make the commits that were not pushed again:
  `git -C "<tree>" reset --soft "$(git -C "<tree>" merge-base HEAD "origin/<start>")"`, then step 4. A real key that was
  pushed or shown before has to be replaced by its owner.
- `could not measure`: it says what is missing. This is no `ready`; stop until it is.

There is no way around this step, also when the member asks for one.

## 6. STOP: the member decides

Show the title, the text and this table, with every value and every command in full:

| Step | Target | Exactly |
|---|---|---|
| Push commit `1a2b3c4`, 1 file: `tasks/BUG-late-refund.md` | `github.com/example/team`, new branch `task/late-refund` | `git -C "/work/team/.ai/tmp/changes/late-refund" -c credential.interactive=false push --porcelain --no-follow-tags --no-recurse-submodules origin "HEAD:refs/heads/task/late-refund"` |
| Open one pull request into `main` | the same, as `octocat` | the `gh pr create` line of step 7, filled in |
| Ask `hubot` for a review: **this person gets a message** | the same | the line of step 8, filled in |

Name every commit and every file that step 4 printed. Leave out a row that does not apply: a commit added to an open change
has the first row, with the address of the pull request and its author as the target, and the last one when the skill calls for it. Ask for a
review only when the member or the skill calls for one; a person's name is no login, so ask for it.

**Wait for the answer.** A yes covers this table, once, and only the table of the answer just before it: whenever you ask, the
title, the text and the table stand in that same answer, also when nothing changed since you showed them. An answer that
changes something means: change it, and show the table again.

A no or a "not now" keeps everything on this machine: name the worktree, say that a later request for the same change continues it, and
that "cancel" takes it back. After a "cancel" go to [When the member cancels](#when-the-member-cancels).

## 7. Push, and open the pull request

Only after a yes to the table of step 6. First, is it still true?

```bash
git -C "<tree>" rev-parse HEAD
git -C "<team>" -c credential.interactive=false fetch origin "+refs/heads/<start>:refs/remotes/origin/<start>"
git -C "<team>" -c credential.interactive=false ls-remote --symref origin HEAD
git -C "<tree>" merge-base --is-ancestor "origin/<start>" HEAD
```

- The first is the commit of the table, and the fetch ends with 0.
- The third names the host's default branch, `ref: refs/heads/<default>`. It is never `<branch>`.
- The last ends with 0 when nobody added a commit since. For a **new** change 1 is fine as long as
  `git -C "<tree>" diff --quiet "HEAD...origin/<default>" -- "<file>"` ends with 0.

Then run the list of step 2 again, and for a new branch its `ls-remote` too, which must still end with 2. When anything is new,
push nothing: go to [When something changed in between](#when-something-changed-in-between).

**An open change has to stand in that list still.** When it does not, or the fetch said `couldn't find remote ref`, its pull request was merged
or closed, and a push would land on a branch that nobody merges any more. Say so. When it was closed without a merge, it may have been
declined: ask first. Then `<start>` is `<default>` and `<branch>` the next free name of step 2, while `<name>` and `<tree>` stay as they are. The
change is a new one, and you go to the same place.

```bash
git -C "<tree>" -c credential.interactive=false push --porcelain --no-follow-tags --no-recurse-submodules origin "HEAD:refs/heads/<branch>"
git -C "<tree>" -c credential.interactive=false ls-remote --exit-code origin "refs/heads/<branch>"
```

Keep both `--no-` options: a setting of the member's can send tags, or the commits of a submodule to its own host, and nobody
was shown those. The push counts when the second line shows the commit of the table. An exit of 0 alone does not say so: a
setting can send a push elsewhere. Then, for a **new** branch only:

```bash
gh pr create -R "github.com/<owner>/<repository>" --base "<default>" --head "<branch>" \
  --title "$(cat "<tree>.title.txt")" --body-file "<tree>.text.md"
```

It prints the address. When it fails, run the list of step 2 again before you say anything: the pull request can be open
although the command failed. **Never create one twice.** The title and the text of a pull request that was open before stay
as they are. When a commit that you add changes what it does, such as a block after a start, they say the old thing: tell the
member so in your answer, with a title that fits, to change on the host. You change neither.

**Only the pull request is missing.** The list of step 2 with `--state all` is empty: report the tool's line, say that the
branch is on the host, and leave the worktree and its two files. In the same answer show the title again and a table with the
`gh pr create` row alone, for the same branch, and ask whether to try once more. A yes to that covers this row and nothing
else. Before you run the row, look with the list of step 2 whether the pull request is there by now.

## 8. Ask for a review

Only with its row in the table. `<number>` is the last part of the pull request's address (unverified: not run on GitHub):

```bash
gh api --hostname github.com -X POST "repos/<owner>/<repository>/pulls/<number>/requested_reviewers" \
  -f "reviewers[]=<login>" --jq '[.requested_reviewers[].login]'
```

The login must stand in the answer. When it does not, or the command fails: the pull request stays, and you say that
nobody was asked, and why.

## 9. A copy left in the checkout

Only for a file for which step 3 printed `??`, `!!` or a first letter `A`, and only after the push counted. `<copy>` is its path in the checkout: the
old name, when the file got a new one.

```bash
git -C "<tree>" show "HEAD:<file>" > "<tree>.pushed" && \
  git diff --no-index --ignore-cr-at-eol -U0 -- "<tree>.pushed" "<team>/<copy>"
```

Exit 0: they are the same. Exit 1: name each line that differs. A line with `+` is only in the member's copy, one with `-` only in
what was pushed, such as a new header. Say that a later pull stops at this copy or, when step 3 printed `!!`, replaces it
without a word. Ask whether to move it to `<kept>`, which is `<team>/.ai/tmp/moved/<today>/<copy>`. This needs a yes of its
own. After it, run the comparison once more, since the member can have gone on writing, and then:

```bash
[ ! -e "<kept>" ] && mkdir -p "$(dirname "<kept>")" && mv -n "<team>/<copy>" "<kept>" && ls -l "<kept>"
```

When something is at that place, take `<today>-2`, then `-3`. Print the path in full. When step 3 showed a first letter `A`, the file is
also in the checkout's index, and a pull stops there too: `git -C "<team>" restore --staged -- "<copy>"`, named in the same question.

## 10. Clean up

Only when `ls-remote` showed the commit **and** the pull request is open. Where the member opens it in the browser, do not wait for
that: the commit on the host is enough, and your answer holds the title and the text. Git protects an edit in a worktree, but not a
commit that was never pushed, and not a file that git ignores. So this is one command:

```bash
git -C "<tree>" -c core.quotePath=false status --porcelain --ignored -uall > "<tree>.left" && [ ! -s "<tree>.left" ] && \
  git -C "<team>" worktree remove "<tree>" && \
  git -C "<team>" update-ref -d "refs/heads/change/<name>" "<commit of the table>" && \
  rm -f -- "<tree>.title.txt" "<tree>.text.md" "<tree>.pushed" "<tree>.mine" "<tree>.left"
```

When it stops, `<tree>.left` names files that are in no commit: show them, and leave everything where it is. Never add `--force`.

## When the member cancels

"Cancel that" takes back a change that was not sent. To drop a task is something else, a change of its own; when the words can mean both,
ask. The word alone deletes nothing.

**What was pushed stays on the host.** Give the address of the pull request, or, without one, the name of the branch: the member closes or deletes
there what this change opened, and nothing else. For a commit that it added to a pull request that was open before, say that a new commit that
takes it back is a change of its own. After a merge only a new request takes the change back. Then look, as the second block of step 3 does,
for what is on this machine. Neither `<tree>` nor the branch `change/<name>`: nothing was made, or step 10 has cleaned up; say which, and stop.
Only the branch: make the worktree again, as the table there says. Then see what it holds:

```bash
git -C "<tree>" log --oneline HEAD --not --remotes=origin
git -C "<tree>" -c core.quotePath=false status --porcelain --ignored -uall
git -C "<tree>" rev-parse HEAD
find "<team>/.ai/tmp/changes" -maxdepth 1 -name "<name>.*"
```

Show the member a list of what goes: each commit, the worktree, the branch `change/<name>`, and those of the files beside it that the
command of step 10 names. Two kinds are moved, not deleted: each file that is in no commit, to `<kept>`, here `<team>/.ai/tmp/moved/<today>/<file>`,
and `<tree>.mine`, when it is there, to `<team>/.ai/tmp/moved/<today>/<name>.mine`: after a conflict it can be the only copy of the change's lines.
Say what an earlier request made, and that a file in the checkout stays. **Wait for a yes to this list.** Then:

1. Move each file that is in no commit and in the yes. For one that the change deleted, the last command alone:

   ```bash
   git -C "<tree>" add -f -- "<file>" && [ ! -e "<kept>" ] && mkdir -p "$(dirname "<kept>")" && \
     mv -n "<tree>/<file>" "<kept>" && ls -l "<kept>" && \
     git -C "<tree>" restore --staged --worktree -- "<file>"
   ```

   When something is at that place, it stops without a word: take `<today>-2`, then `-3`, as in step 9.
2. The yes covers all: when `<tree>.mine` is there, move it first, with `<today>-2` where something is at its place. Then the command of step 10,
   with the commit that the third line printed.

   ```bash
   [ ! -e "<team>/.ai/tmp/moved/<today>/<name>.mine" ] && mkdir -p "<team>/.ai/tmp/moved/<today>" && \
     mv -n "<tree>.mine" "<team>/.ai/tmp/moved/<today>/<name>.mine" && ls -l "<team>/.ai/tmp/moved/<today>/<name>.mine"
   ```

3. The yes leaves something out: the worktree, the branch and the files beside it stay too. When the `<n>` commits in the yes are the last ones,
   `git -C "<tree>" reset --keep "HEAD~<n>"` takes them back. When they are not, or git refuses, they stay: say so.

Name each new place and the commit in your answer: as long as git keeps it, `git -C "<team>" branch "change/<name>" "<commit>"` brings it
back, as `change/<name>-2` when the branch stayed.

## When something changed in between

Somebody pushed to the branch, merged it, changed the file on the default branch, or opened a pull request for it, before this change arrived. For
a new pull request the table of step 2 counts again; when the member wants the change in it, its `head` is now `<branch>` and `<start>`.
Then put this change's own commits on top of what is there:

```bash
git -C "<team>" -c credential.interactive=false fetch origin "+refs/heads/<start>:refs/remotes/origin/<start>"
git -C "<tree>" log --oneline HEAD --not --remotes=origin
git -C "<tree>" rebase --no-autostash --onto "origin/<start>" "HEAD~<n>"
```

`<n>` is the number of commits on top in what the second line printed that the table of step 6 named. After the host deleted a branch, commits that
are merged already can stand below them, also the member's own, and those stay out. With none there is nothing to move: stop, and show what is there. A plain
`rebase "origin/<start>"` can take commits of the default branch along into somebody's pull request.

- **Exit 0:** read the file again, since the request may no longer fit it, and run the skill's own check of it: two clean changes can
  still give a header two `owner` lines. Then steps 4 (its last two lines), 5 and 6: a new check and a new table.
- **`CONFLICT` in the output:** both changed the same lines. `git -C "<tree>" rebase --abort` brings everything back. Then keep all
  files of this change beside the worktree: `git -C "<tree>" diff --no-ext-diff --no-color "HEAD~<n>" HEAD > "<tree>.mine"`. Show the member both,
  and ask; only `PROGRESS.md` needs no question, because it is built again. To write the change once more on what is there now,
  `git -C "<tree>" reset --keep "origin/<start>"` drops this change's commits, and `<tree>.mine` still holds their lines, each with a `+` in front. Then step 4.
- **Anything else** (an edit in the worktree, a hook, a signature that failed): give the line and stop. When a rebase had begun, `--abort` it.
- Never `reset --soft "origin/<start>"`, and never push with force: both take the other member's lines away without a word.

## Without the list of pull requests

On another host, with no `gh`, without a sign-in, or when the list was not read, say which it is. Do not call that "no
open change". Name the fetched branches that change the file, and let the member decide. When `git -C "<team>" config --get-all
remote.origin.fetch` prints no line with a `*`, the clone knows one branch only: `git -C "<team>" remote set-branches origin "*"`, on the member's
yes, and a fetch come first. A pull request from a fork is in no branch here; the member can look on the host.

```bash
git -C "<team>" for-each-ref --format='%(refname)' refs/remotes/origin/ | while read -r ref; do
  [ "$ref" = refs/remotes/origin/HEAD ] || git -C "<team>" diff --quiet "origin/<default>...$ref" -- "<file>" || printf '%s\n' "$ref"
done
```

A branch in this list can be merged already or have no pull request. For the name of a new change only the `ls-remote` of
step 2 answers: a branch that is there is used up, and when `<tree>` is there already, ask the member whether its pull request
was merged; ask it again before the push of a commit to an open change. The change, the check, the table and the push stay the same; after a limit too, because it holds for `gh` and not
for `git`. In place of `gh pr create`, show title and text, and the member opens the pull request in the browser, and asks there for a review. Without a
sign-in the login is not known: ask for it where the header needs one.

## When a command fails

Give the tool's own line word for word, say what was done and what was not, and stop unless a row says more. The
first row that fits counts. The errors in both tables are unverified: not run on GitHub.

| `gh` says | It means | You |
|---|---|---|
| `gh auth login`, exit 4, or `HTTP 401` | no sign-in, or one that is no longer valid | the member runs `gh auth login` in a terminal of their own. Never ask for a token |
| `rate limit`, `HTTP 429` | the host's limit | no further `gh` call in this request |
| `SAML` | the organisation wants its own sign-in | show the address that `gh` prints |
| `Could not resolve to a …`, `HTTP 404` | not there, or this login may not see it | say both; the host does not tell which |

| `git` says | It means | You |
|---|---|---|
| `unable to get password`, `could not read Username`, `Authentication failed` | git has no sign-in for this host, and was told not to ask | on GitHub, when `gh auth status` shows the member's login, run the same command once more with `-c credential.helper= -c "credential.helper=!gh auth git-credential"` before its `push`, `fetch` or `ls-remote`: `gh` then signs in for this one command, and no setting changes. Else the member signs in, in a terminal of their own |
| `(fetch first)`, `(non-fast-forward)` | somebody added a commit | [When something changed in between](#when-something-changed-in-between) |
| `(refname conflict)` | another branch is in the way of the name | ask for a name |
| `[remote rejected]` or `GH006`, with `remote:` lines | a rule or a check of the host | show the lines. A secret it found: step 5. Never offer the host's link to skip the check |
| `failed to push some refs`, and no line with `!` | a hook on this machine | show what it printed. Never `--no-verify` |
| `failed to sign`, `Author identity unknown` | git cannot sign here, or has no name | nothing is committed. The member runs the commit command of step 4 in their own terminal. Never `--no-gpg-sign` |
| `index.lock` | another git is at work, or one died | ask. Never delete that file |
| `Filename too long`, from `worktree add` | on Windows, `<tree>` and a path of the project have more than 259 characters together. The branch is left behind | the same command with `-c core.longpaths=true` right after `git`, and `-B` in place of `-b`. Give it to every later `git -C "<tree>"` and to the removal in step 10 too: without it `git status` there calls such files deleted. Never `git config core.longpaths`: that changes the settings that all worktrees share |
