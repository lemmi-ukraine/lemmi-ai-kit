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

Write each value itself into a command, no shell variable. Run each block as it stands, and read what it printed before
the next one. Where the host does not set `${CLAUDE_PLUGIN_ROOT}`, it is the folder two levels above the skill's own.

## 1. Where the change goes

```bash
git -C "<team>" fetch origin && git -C "<team>" remote set-head origin --auto
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project where --from "<absolute team project>"
```

Go on only when the fetch ended with 0: on 1 some branches arrived and the default branch may be old, on 128 the
host did not answer. `set-head` asks the host which branch is the default one, so `where` can name it now.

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
  --json url,author,headRefName,baseRefName,isCrossRepository,changedFiles,files \
  --jq '{read: length, cut: (length >= 200), found: [.[] | {url, by: .author.login, head: .headRefName, base: .baseRefName,
    fork: .isCrossRepository, files: .changedFiles, files_cut: (.changedFiles != (.files | length)),
    holds: [.files[].path | select(IN("<file>"))]} | select(.files_cut or (.holds | length > 0))]}'
```

Several files: `IN("<file>", "<another file>")`. **For a task that is not on the default branch, and for a new one,** use
`startswith("tasks/")` in place of `IN(…)` and look for its slug: it can be waiting in a pull request.

The answer is complete only when the command ended with 0 and nothing was cut:

- `cut: true`: run it again with 1000 in both places. Still cut: the list was not read.
- `files_cut: true` and nothing in `holds`: the host names at most 100 files here. Read them all with
  `gh api --hostname github.com --paginate "repos/<owner>/<repository>/pulls/<number>/files?per_page=100" --jq '.[].filename'`

The first row that fits counts:

| What you found | What you do |
|---|---|
| nothing, and the answer is complete | a new change |
| `fork: true` | name it and its author, and stop. Its branch is not in this repository |
| `head` is `<default>` | leave it out: it carries the default branch elsewhere and is no change of this file |
| `base` is not `<default>`, or `files` is much more than such a change needs, or there are two | it can be a release. Name each with its author, `head` and `base`, and ask which one, or none |
| one, by this member's login | continue it, and say so |
| one, by somebody else | name the pull request and its author, and ask: add a commit to it? |

**To continue an open change,** `head` is `<branch>` and `<start>`. The skill's rule 2 says which branch names may go into
a command; name any other and stop. Fetch it, and read the file there, because its status there is the one that counts:

```bash
git -C "<team>" fetch origin "+refs/heads/<branch>:refs/remotes/origin/<branch>"
git -C "<team>" show "origin/<branch>:<file>"
```

**For a new change** `<branch>` is `task/<slug>`, `doc/<name>` or `progress-page`. Ask the host whether it is free:

```bash
git -C "<team>" ls-remote --exit-code origin "refs/heads/<branch>"
```

- Exit 2: it is free. Exit 128: the host did not answer; stop.
- Exit 0, and `<tree>` is still there with this commit as its `HEAD`: this very change was pushed and has no pull request yet. Go to
  [Only the pull request is missing](#7-push-and-open-the-pull-request) in step 7.
- Exit 0 otherwise: a branch that was merged, mostly. It is used up; try `<branch>-2`, then `-3`.

## 3. Make the worktree

First, what the member's checkout holds:

```bash
git -C "<team>" status --porcelain --ignored -- "<file>"
git -C "<team>" log --oneline "origin/<default>..refs/heads/<default>"
```

- The first prints `??`, `!!` or `A `: the file is only on this machine. Copy it into the worktree, and do step 9 later.
- It prints anything else, such as ` M`: the member edited this file and did not commit it. The change will not hold that
  edit, and a later pull stops on it. Name it, and ask whether to go on without it.
- The second prints commits: they are not on the host, and a later pull stops on them. Name them, and ask the same.
  `unknown revision` means that there is no such local branch; go on.

```bash
git -C "<team>" check-ignore -q "<tree>" && git -C "<team>" worktree list --porcelain && git -C "<team>" branch --list "change/<name>"
```

It prints nothing at all when git would see the folder: stop, and say that `.ai/tmp/` has to be ignored first, by the kit's set-up,
or that the checkout's branch is older than the set-up. When something is there already:

| What is there | What you do |
|---|---|
| `<tree>` is in the list | a stopped session left it. Show `git -C "<tree>" status --short` and `git -C "<tree>" log --oneline HEAD --not --remotes=origin`, and continue it. Never delete it |
| the branch `change/<name>`, and `git -C "<team>" log --oneline "change/<name>" --not --remotes=origin` prints commits | show them, and continue: `git -C "<team>" worktree add "<tree>" "change/<name>"` |
| that branch, with no commit of its own | nothing can be lost: the command below, with `-B` in place of `-b` |

`<tree>` in the list as `prunable` means that only its entry is left: `git -C "<team>" worktree remove "<tree>"` clears it, then the last two
rows. Only when nothing of the change is there:

```bash
git -C "<team>" worktree add --no-track -b "change/<name>" "<tree>" "origin/<start>"
```

`--no-track` stays, else a plain `git push` could go to the default branch. When `<file>` is on the host and not in the new
worktree, git is set to show a part of the files only: `git -C "<tree>" sparse-checkout disable` changes that for this worktree alone.

## 4. Commit

Write the file in `<tree>`, as the skill says. Then write two files **beside** the worktree, so that they are in no
commit: `<tree>.title.txt`, one line that says what changes, and `<tree>.text.md`, two to five lines for the reader of
the pull request: which task, from which status to which, and why. Put titles, logins and addresses in backticks:
a bare `@login` sends that person a message.

```bash
git -C "<tree>" add -f -- "<file>"
git -C "<tree>" commit -F "<tree>.title.txt"
git -C "<tree>" log --oneline "origin/<start>..HEAD"
git -C "<tree>" diff --name-only "origin/<start>...HEAD"
```

`-f`, because an older set-up lets git ignore `tasks/` and `docs/`. The last two lines show what a push will send: every commit of
this change, also those of a stopped session, and every file. A file you did not write came from a hook of the project or from
that session: show it to the member, and ask.

## 5. Check for passwords and keys

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project preflight \
  --project "<absolute worktree, as the team project>" --branch "<branch>" --text "<absolute title file>" --text "<absolute text file>"
```

- `ready`: go on.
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
| Push commit `1a2b3c4`, 1 file: `tasks/BUG-late-refund.md` | `github.com/example/team`, new branch `task/late-refund` | `git -C "/work/team/.ai/tmp/changes/late-refund" push --porcelain --no-follow-tags origin "HEAD:refs/heads/task/late-refund"` |
| Open one pull request into `main` | the same, as `octocat` | the `gh pr create` line of step 7, filled in |
| Ask `hubot` for a review: **this person gets a message** | the same | the line of step 8, filled in |

Name every commit and every file that step 4 printed. Leave out a row that does not apply: a commit added to an open change
has the first row only, with the address of the pull request and its author as the target. Ask for a review only when the
member or the skill calls for one; a person's name is no login, so ask for it.

**Wait for the answer.** A yes covers this table, once. An answer that changes something means: change it, and show the
table again. With a no, everything stays on this machine: name the worktree, which the next request continues.

## 7. Push, and open the pull request

Only after a yes to the table of step 6. First, is it still true?

```bash
git -C "<tree>" rev-parse HEAD
git -C "<team>" fetch origin && git -C "<tree>" merge-base --is-ancestor "origin/<start>" HEAD
```

The first is the commit of the table. The second ends with 0 when nobody added a commit since; for a **new** change, 1 is
fine as long as `git -C "<tree>" diff --quiet "HEAD...origin/<default>" -- "<file>"` ends with 0. Then run the list of step 2
again, and for a new branch its `ls-remote` too, which must still end with 2. When anything is new, push nothing: go to
[When something changed in between](#when-something-changed-in-between).

```bash
git -C "<tree>" push --porcelain --no-follow-tags origin "HEAD:refs/heads/<branch>"
git -C "<tree>" ls-remote --exit-code origin "refs/heads/<branch>"
```

The push counts when the second line shows the commit of the table. An exit of 0 alone does not say so: a setting can
send a push elsewhere. Then, for a **new** branch only:

```bash
gh pr create -R "github.com/<owner>/<repository>" --base "<default>" --head "<branch>" \
  --title "$(cat "<tree>.title.txt")" --body-file "<tree>.text.md"
```

It prints the address. When it fails, run the list of step 2 again before you say anything: the pull request can be open
although the command failed. **Never create one twice.** The title and the text of a pull request that was open before stay
as they are.

**Only the pull request is missing.** None is open: report the tool's line, say that the branch is on the host, and leave the
worktree and its two files. When the member asks to try again, show a table with the `gh pr create` row alone, for the same branch.

## 8. Ask for a review

Only with its row in the table. `<number>` is the last part of the pull request's address:

```bash
gh api --hostname github.com -X POST "repos/<owner>/<repository>/pulls/<number>/requested_reviewers" \
  -f "reviewers[]=<login>" --jq '[.requested_reviewers[].login]'
```

The login must stand in the answer. When it does not, or the command fails: the pull request stays, and you say that
nobody was asked, and why.

## 9. A copy left in the checkout

Only for a file that was only on this machine (step 3), and only after the push counted. `<copy>` is its path in the checkout: the
old name, when the file got a new one.

```bash
git -C "<tree>" show "HEAD:<file>" > "<tree>.pushed" && \
  git diff --no-index --ignore-cr-at-eol -U0 -- "<tree>.pushed" "<team>/<copy>"
```

Exit 0: they are the same. Exit 1: name each line that differs. A line with `+` is only in the member's copy, one with `-` only in
what was pushed, such as a new header. Say that a later pull stops at this copy, and ask whether to move it to `<kept>`, which is
`<team>/.ai/tmp/moved/<today>/<copy>`. This needs a yes of its own. After it, run the comparison once more, since the member can
have gone on writing, and then:

```bash
[ ! -e "<kept>" ] && mkdir -p "$(dirname "<kept>")" && mv -n "<team>/<copy>" "<kept>" && ls -l "<kept>"
```

When something is at that place, take `<today>-2`, then `-3`. Print the path in full.

## 10. Clean up

Only when `ls-remote` showed the commit **and** the pull request is open, or the member opens it in the browser. Git protects an
edit in a worktree, but not a commit that was never pushed, and not a file that git ignores. So this is one command:

```bash
git -C "<tree>" status --porcelain --ignored > "<tree>.left" && [ ! -s "<tree>.left" ] && \
  git -C "<team>" worktree remove "<tree>" && \
  git -C "<team>" update-ref -d "refs/heads/change/<name>" "<commit of the table>" && \
  rm -f -- "<tree>.title.txt" "<tree>.text.md" "<tree>.pushed" "<tree>.left"
```

When it stops, `<tree>.left` names files that are in no commit: show them, and leave everything where it is. Never add `--force`.

## When something changed in between

Somebody pushed to the branch, or changed the file on the default branch, before this change arrived:

```bash
git -C "<team>" fetch origin && git -C "<tree>" rebase "origin/<start>"
```

- Exit 0: this change's own commits now stand on top of theirs. Read the file again, since the request may no longer fit
  its status. Then steps 4 (its last two lines), 5 and 6: a new check and a new table.
- Any other exit: both changed the same lines. `git -C "<tree>" rebase --abort` brings everything back. Show the member both, and ask.
  To write the change once more on what is there now, `git -C "<tree>" reset --keep "origin/<start>"` drops this change's commits
  first; then step 4.
- Never `reset --soft "origin/<start>"`, and never push with force: both take the other member's lines away without a word.

When an open change of the file appeared for a change that was to be new, stop and go back to step 2 with it.

## Without the list of pull requests

On another host, with no `gh`, without a sign-in, or when the list was not read, say which it is. Do not call that "no
open change". Name the fetched branches that change the file, and let the member decide:

```bash
git -C "<team>" for-each-ref --format='%(refname)' refs/remotes/origin/ | while read -r ref; do
  [ "$ref" = refs/remotes/origin/HEAD ] || git -C "<team>" diff --quiet "origin/<default>...$ref" -- "<file>" || printf '%s\n' "$ref"
done
```

A branch in this list can be merged already or have no pull request. The change, the check, the table and the push stay the
same; after a limit too, because it holds for `gh` and not for `git`. In place of `gh pr create`, show title and text, and the
member opens the pull request in the browser. Without a sign-in the login is not known: ask for it where the header needs one.

## When a command fails

Give the tool's own line word for word, say what was done and what was not, and stop unless a row says more. The
first row that fits counts.

| `gh` says | It means | You |
|---|---|---|
| `gh auth login`, exit 4, or `HTTP 401` | no sign-in, or one that is no longer valid | the member runs `gh auth login` in a terminal of their own. Never ask for a token |
| `rate limit`, `HTTP 429` | the host's limit | no further `gh` call in this request |
| `SAML` | the organisation wants its own sign-in | show the address that `gh` prints |
| `Could not resolve to a …`, `HTTP 404` | not there, or this login may not see it | say both; the host does not tell which |

| `git` says | It means | You |
|---|---|---|
| `(fetch first)`, `(non-fast-forward)` | somebody added a commit | [When something changed in between](#when-something-changed-in-between) |
| `(refname conflict)` | another branch is in the way of the name | ask for a name |
| `[remote rejected]` or `GH006`, with `remote:` lines | a rule or a check of the host | show the lines. A secret it found: step 5. Never offer the host's link to skip the check |
| `failed to push some refs`, and no line with `!` | a hook on this machine | show what it printed. Never `--no-verify` |
| `failed to sign`, `Author identity unknown` | git cannot sign here, or has no name | nothing is committed. The member runs the commit command of step 4 in their own terminal. Never `--no-gpg-sign` |
| `index.lock` | another git is at work, or one died | ask. Never delete that file |
