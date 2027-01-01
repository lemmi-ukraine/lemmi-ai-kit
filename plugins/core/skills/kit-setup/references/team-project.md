# Team project: publish, share, join

The team project is the one git repository that holds the team's kit files: `AGENTS.md`,
`CLAUDE.md`, `.ai/` with the team map, and `.specs/`. Workspace mode sets it up
([workspace-mode.md](workspace-mode.md)); this page takes it from there, in three flows:

- **Publish:** the team lead puts it in a new private repository on the git host.
- **Share:** the team lead gives the team access to that repository.
- **Join:** a member gets the team project and every service onto their machine.

SKILL.md's "Team project" section sends you here. Read the whole page before the first step of a
flow.

| Word | Meaning here |
|---|---|
| team folder | the folder that holds the services: the team project itself in the parent layout, the folder around the specs repository in the specs layout, the one repository in the monorepo layout |
| parent layout | the team folder is the team project, a repository whose `.gitignore` ignores every service folder |
| specs layout | the team folder is no repository; a specs repository directly inside it is the team project |
| monorepo layout | one repository holds the services in subfolders; it is the team project |
| git host | where the team project's remote lives: GitHub, GitLab, Azure DevOps or Bitbucket |
| outward step | a step that changes something outside this machine: creating a repository, pushing, granting access, cloning |

## Rules for every step

- **Each outward step runs only on the person's yes** to an approval table that names the step,
  its target and the exact command. A yes covers only the table it answered: a run that stopped
  and starts again shows its table again and waits for a new yes.
- **Keep the host's own permission prompt for `git push` and `gh`.** Do not add them to an allow
  list: that prompt is a second check on each outward command.
- **No token, ever.** No step asks for, reads, prints or stores a token, a password or a key. The
  person signs in with the git host tool's own login, which they run themselves. Never run a
  command that prints a stored token (`gh auth token`, or any `--show-token` flag), and never put a
  credential in a URL: an https address carries no user name or password.
- **A branch name stands in double quotes in every command,** the default branch's too. With a `"`,
  a `$` or a backtick in it, run none of them, because a shell reads those inside quotes too: stop,
  and ask the lead for another name.
- **Run status.** Every `git` command and every kit command on this page was run against this
  release's code, with a local bare repository standing in for the git host. A line that says "run
  on GitHub 2026-12-23" also ran there that day, with `gh` 2.106.1, for an organisation's
  repository. Every other command of a git host's own tool was not run on that host: it carries
  "unverified" on its line, and its flags were checked only against that tool's `--help` (`gh`
  2.106.1).
- **What the kit never does.** These steps create the team project's repository, make its first
  push, give access to it and clone it and the services for a member. Pull requests, merges and
  deploys stay with people, and so does access to the service repositories: the kit grants none.
- **Kit commands** use the same form as the rest of kit-setup. The team project's path is
  absolute. `team-project` never contacts a remote and runs git only in the team project.
- **On Codex.** Each step's row names its Codex route. In short: a Codex session runs the same
  `git`, `gh` and kit commands in its shell (Codex sets `CLAUDE_PLUGIN_ROOT` too, as SKILL.md's
  Step 0 says). Its sandbox has no network by default, so a clone, a push and every `gh` call need
  the network approval Codex asks for, and `gh` reaching its stored login from the sandbox was not
  tried. Every Codex statement here is unverified: Codex was not run for these steps.

## Publish

Before you start: workspace mode has set the team project up, and its `--write` has run. The lead
is signed in to the git host's tool, or uses its web interface. The specs layout publishes the specs
repository: the workspace folder's `CLAUDE.md` is in no repository, and each member's join writes
it (Join, step 7).

| Step | What the agent does | Codex |
|---|---|---|
| 1 | The lead asks to publish the team project. | same |
| 2 | Checks, read-only: the sign-in, the default branch, whether there is a remote, and the files the first commit would hold. | `gh auth status` needs the network approval (unverified) |
| 3 | Shows one approval table (below). On the web path it comes after the lead has created the repository (A1, below); in a repository that already has a remote, after A2 (below) has looked whether that remote is empty, and the visibility and any new branch's name are known. | same |
| 4 | Waits for the lead's yes to that table. | same |
| 5 | Runs `preflight` on the files to commit and on each commit the push would send, its message too: no service folder, no local-only folder, no key or token of a known form, no file whose name says that it holds keys, no URL with a password, no http or https URL with a user name (a placeholder such as `<password>` or `${DB_PASSWORD}` in its place passes), no value behind `?password=`, `?pwd=`, `?token=` or `?secret=` in an address, no absolute home path. It finds no other secret (below). | same (unverified) |
| 6 | Makes the first commit, in the team project only, then runs `preflight` once more: only now can it read that commit's message. | same (unverified) |
| 7 | Creates the private repository, without pushing. | needs the network approval (unverified) |
| 8 | Reads the repository's visibility back: it must be private, and internal is not private. | needs the network approval (unverified) |
| 9 | Pushes the default branch with upstream: no force, no tags, no mirror. | needs the network approval (unverified) |
| 10 | Reads the remote branch back and reports the repository's address. | needs the network approval (unverified) |

Step 2, run in the team project:

```sh
gh auth status --hostname github.com   # run on GitHub 2026-12-23; exit 0 signed in
git symbolic-ref --short HEAD
git remote
```

`git remote` prints nothing when there is no remote; a name it prints means that A2 or A4 (below)
applies. Never run `git remote -v`: a remote's address can hold a token, and that command prints it.
In both, this prints each address a push goes to, then the one `origin` is fetched from, without its
user part and without a query, one address a line:

```sh
git remote get-url --push --all origin | sed -E -e 's/.*[?#].*@.*/not shown: it can hold a password/' -e 's#^([A-Za-z][A-Za-z0-9+.-]*://)?.*@#\1#' -e 's/[?#].*//'
git remote get-url origin | sed -E -e 's/.*[?#].*@.*/not shown: it can hold a password/' -e 's#^([A-Za-z][A-Za-z0-9+.-]*://)?.*@#\1#' -e 's/[?#].*//'
```

When it prints `not shown`, ask the lead for the repository's owner and name, never for the address.
Go on only at two lines that name one repository (`https` or `ssh` makes no difference). Else stop:
`git push` sends to every push address, and `preflight` compares only with the one `origin` is fetched
from, so an old commit could go out unread. The lead gives `origin` one address for both, with
`git remote remove origin`, then `git remote add origin "<address>"`, never with `set-url`, which hides
such a commit from `preflight` (below), and fills any other after the publish.

Then the file check, which writes nothing:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project preflight --project "<absolute team project>"
```

It lists the files the first commit would hold and ends with `preflight: ready` (exit 0),
`preflight: <n> refused` (exit 1, a `refused:` line per problem) or `preflight: could not measure`
(exit 2). It reads both the staged and the working copy of each file and, of every commit the push
would send, the files, the message and the headers but those of the author and the committer. Where `origin` already holds commits, as mostly in A2, it lists a file
that is unchanged since the last commit but does not read it. A `refused:` line gives the file, the
line, the oldest commit that holds the problem and a way out, and never the value: `[GitHub token]`
stands in the place of one. Exit 2 is also the answer for a git-lfs file whose content is not on this machine; the
lines name each such file and the command that brings its content here (unverified: not run with
git-lfs). A
`left out: <path>: git ignores it, so no member gets it; ...` line names a team file the commit will
not hold, and changes no exit code: tell the lead each one before you show the table.

It checks the name of the local branch too, or with `--branch "<name>"` the one the branch gets on the
host. With `--text "<absolute path>"`, once for each file, it checks a text that goes out beside the
push, such as the title or the text of a pull request.

When `origin`'s address was changed with `git remote set-url`, `preflight` and the table's
`commits already made` row still count what the old `origin` held as sent. Have the lead run
`git remote remove origin`, then `git remote add origin "<address>"`, and run `preflight` again.

When a branch was deleted on the git host, its commits still count as sent, also after a plain
`git fetch origin`, so `preflight` does not read them though the push sends them again. Have the lead
run `git fetch --prune --no-prune-tags origin "+refs/heads/*:refs/remotes/origin/*"` first: it removes
this clone's record of such branches, and no branch, tag or file of the lead's. When the lead still
wants a commit that only such a branch held, make a branch at it before. The option and the last part are
there for a person's own settings, which would delete the tags that `origin` does not have.

The approval table of step 3, one row per item:

| Item | Value |
|---|---|
| git host | GitHub (or the host the lead names) |
| owner | the organisation or the lead's own account |
| repository name | as the lead chose it |
| visibility | private; in A2, the one read back |
| default branch | from `git symbolic-ref --short HEAD` |
| first commit | the files `preflight` listed; in a repository that already has a commit, as mostly in A2, the team files, one path per line (A2, below) |
| commits already made | each line of `git log --oneline HEAD --not --remotes=origin --`, run before the table is shown: the push sends them too. When the new branch will start at another commit, name that commit in place of `HEAD`. `none` when it prints nothing or the repository has no commit yet; above 20 lines, their number and that command |
| commit message | the whole message of step 6, with any trailer the agent's tool adds to it |
| commands | each command of steps 6 to 10, as below |

Steps 6 to 10 on GitHub, run in the team project after the lead's yes, each only when the one
before it succeeded:

```sh
git add -A                             # only while the repository has no commit; else by path (below)
git commit -m "Set up the team project"
gh repo create OWNER/NAME --private --source . --remote origin   # run on GitHub 2026-12-23
gh repo view OWNER/NAME --json visibility                        # run on GitHub 2026-12-23, with isPrivate in the same call
git -c credential.interactive=false push --no-follow-tags --no-recurse-submodules -u origin "<default branch>"   # run on GitHub 2026-12-23, without the -c and the two --no- options
git -c credential.interactive=false ls-remote origin             # run on GitHub 2026-12-23, without the -c
```

- When `git status --porcelain` prints nothing, the team files are committed already and there is no
  first commit: write `none` in the `first commit` and `commit message` rows, and skip step 6. Where
  you stage by path that is so when A2's list has no path and `git ls-files -- .ai/team-map.md` names
  the map, or when `git status --porcelain -- <each path of that list>` prints nothing and
  `git ls-files -- <each path of that list>` names every one. A file `git ls-files` leaves out is one
  git ignores, which the lead must know before you go on.
- When the lead does not want one of the commits already made to be sent, stop: how to leave it out,
  such as where a new branch starts, is the lead's choice. Then show the table again. On a first
  publish `preflight` allows one local branch only, so the commits left out can stay under a tag,
  which no step pushes, but not on a second branch.
- When the folder was one person's private work until now, offer a fresh history before the table: the
  team project begins in a new, empty folder, and the lead brings the old files in one at a time, each
  read and cleaned first. The old folder keeps its files and its history, and is never pushed.
- The commit is made with exactly the message in the table. A trailer the agent's tool adds, such as
  `Co-Authored-By`, is part of that message: show it in the table first.
- **`preflight` finds only the secrets it names:** its `looked for:` and `refused by name:` lines give
  each form of key and each file name, and the lines below them what it does not find, such as a key in
  an archive. A password in plain words passes it too. Before you show the table, read the names of the
  files it will send for one that often holds a secret and is not in those lines, such as a certificate
  file or a copy of a database. Name each one right under the table; with none, say that you looked at
  the names only. The lead decides what is left out.
- **When the repository already has a commit,** in any layout, do not use `git add -A`: take the list
  and stage by path as A2 does, because `preflight` lists every tracked file and does not mark the
  ones that hold unfinished edits.
- Run `preflight` again after the `git add` line and before the commit. Step 6 waits for
  `preflight: ready`, and for `git -c core.quotePath=false diff --cached --name-only --no-renames` to name exactly
  the files of the table's `first commit` row (`preflight` prints a character outside ASCII as `?`; A2
  says what to leave out of that comparison). On a difference commit nothing: show the table again and
  wait for a new yes.
- **Run `preflight` once more right after the commit,** also where the next steps are skipped: the runs
  before it could not read the message of a commit that was not there. Go on only at
  `preflight: ready`; anything else is E4.
- `--no-follow-tags` is there because a person's `push.followTags` setting would send tags too, with
  their messages, and `--no-recurse-submodules` because `push.recurseSubmodules` or
  `submodule.recurse` would push a submodule to its own remote: nobody was shown either.
- `credential.interactive=false` makes git fail where it would open a sign-in that nobody sees, and the call
  would wait for good. When it fails so, the lead signs in to the git host in a terminal of their own.
- `gh repo create` takes no `--push` (from a bare repository it mirrors every ref) and no
  `--team` (it names no role).
- Step 8 must read `"visibility":"PRIVATE"`; only then does step 9 run. `INTERNAL` is not private: the
  whole enterprise can read such a repository, though GitHub's `isPrivate` is true for it.
- Step 10: `git -c credential.interactive=false ls-remote origin` shows `refs/heads/<default branch>` at the commit
  `git rev-parse HEAD` prints. Report the address that
  `gh repo view OWNER/NAME --json url` prints (run on GitHub 2026-12-23, with more fields in the
  same call).

**A1, no tool for this git host, or the lead prefers the web interface.** The lead creates the
repository before the table is shown, so that the table can hold its address (the web steps are
unverified: no git host's web interface was used):

- **Between steps 2 and 3,** once step 2's checks pass (leave out the sign-in check: this path uses
  no host tool), give the lead these steps: in the host's web interface, create a new private
  repository with no README, licence or `.gitignore`, so the first push has nothing to meet; then
  give you its clone address and the visibility the web interface shows. Not private is E3: show no
  table.
- **A git host may put a user name in the https address it gives,** as Azure DevOps does
  (`https://<name>@dev.azure.com/...`): take out everything between `https://` and the host first, and
  show the cleaned address in the table. When the part taken out held a password or a token, stop and
  tell the person to rotate it.
- **Then check the address** before you use it: it starts `https://`, `ssh://` or `user@host:`, never
  `-`, an https address now holds no `@` before its host, and it holds only letters, digits and
  `. _ - / : @ % + = ,`, a `%` only before two hexadecimal digits. Refuse any other, with the reason
  and no command: a shell reads some of the other characters as a command.
- **Step 3's table** shows, among its commands, the exact `git remote add origin "<address>"` and
  `git -c credential.interactive=false push --no-follow-tags --no-recurse-submodules -u origin "<default branch>"` lines, with that address and that branch
  filled in. The one yes of step 4 covers them.
- **Step 7** runs that `git remote add` line and creates nothing. At **step 8** the visibility the
  lead gave replaces the read-back. Steps 9 and 10 run as above; the address to report is the lead's.

**A2, a team project whose repository already has a remote that no earlier run of these steps
created:** a monorepo most often, or a specs repository or a team folder already in use. A later set-up
run in a team project that was published comes here too, whoever created its remote. No repository is
created: skip step 7, and A1's new repository with it.

**First look whether that remote holds a branch,** before you ask the lead for anything. This line
only reads (on Codex it needs the network approval, unverified):

```sh
git -c credential.interactive=false ls-remote --heads origin
```

When it fails, paste its error line word for word, in a code block, then stop.

**It prints nothing: the remote is empty,** as one is that the lead created on the git host and added
with `git remote add`. Make no new branch: an empty repository has no branch that a pull request could
go into. Before step 3's table, read the visibility with step 8's command, or, with no tool for the git
host, have the lead give the one the web interface shows. Not private, and internal is not, is E3. The
table shows that visibility, the default branch and the lines of steps 6, 9 and 10. After the yes, go on
as for a repository these steps created, creating nothing: step 8 is the reading already made, step 9 is
`git -c credential.interactive=false push --no-follow-tags --no-recurse-submodules -u origin "<default branch>"`, and step 10 is as above. Of the bullets below
only those on staging apply, and only when the repository already has a commit.

**It prints a line: the team files go on a new branch,** and every bullet below applies. These
steps open no pull request: the lead opens it on the git host, and Share, step 7 waits for its merge.

- **Fetch first:** `git -c credential.interactive=false fetch origin` changes no branch and no file here (on Codex it needs the network
  approval, unverified). Without it `preflight` takes the push for a first one, and refuses it because
  of the default branch beside the new one.
- **Then see whether the two share a history.** `git -c credential.interactive=false ls-remote --symref origin HEAD` names the remote's
  default branch. When this repository has commits and `git merge-base HEAD "origin/<that branch>"` prints
  nothing, no pull request can join the two, as when the lead created the remote with a README beside a
  folder already in use: say so and stop. The lead chooses: an empty repository as the remote, or the
  team files in a clone of this one.
- **Before step 3's table,** ask the lead for the name of a new branch, and read the existing
  repository's visibility with step 8's command, which changes nothing; the address that step 2's
  `git remote get-url` lines print gives its owner and name. With no tool for the git host, the lead
  gives the visibility the web interface shows.
- **Step 3's table** shows that visibility and, filled in, the exact `git switch -c "<branch>"`,
  `git add -- <paths>`, `git commit -m "<message>"` and `git -c credential.interactive=false push --no-follow-tags --no-recurse-submodules -u origin "<branch>"`
  lines, each path in double quotes. When the repository is not private, and internal is not, push
  only on a yes that names its visibility.
- **The new branch starts at the commit checked out now,** unless the lead chose another; then the line
  is `git switch -c "<branch>" <commit>`. With no commit here yet, it starts at the remote's default
  branch: `git switch --no-track -c "<branch>" "origin/<that branch>"`. Its push also sends every commit
  there that `origin` does not hold: the lead's other work on the default branch or on a branch of their
  own. The table's `commits already made` row names each one, as of this clone's last fetch.
- **Never commit or push on the default branch:** run the `git switch` line after the yes, before step 5,
  and `git -c credential.interactive=false push --no-follow-tags --no-recurse-submodules -u origin "<branch>"` at step 9.
- **Steps 8 and 10 differ here.** Step 8 is the reading made before the table. When the lead's yes named
  a visibility that is not private, go on to step 9: E3 is not for this repository, so never tell the
  lead to delete it or to change its visibility. At step 10, `git -c credential.interactive=false ls-remote origin` shows
  `refs/heads/<branch>`, the new branch, at the commit `git rev-parse HEAD` prints.

- **Stage by path, never with `git add -A`,** so a member's other uncommitted work in the repository
  is never staged. Step 3's table lists as the first commit the files workspace mode wrote,
  taken from its own reports: each file a scaffold run listed as written or seeded (a service
  folder's run lists its files relative to that folder, so put the folder's path in front), each
  file a `service-index` write named in a `<file>: <n> bytes after writing` line, the team project's
  `.gitignore` when step 1 or step 2 of workspace mode changed it, in every layout, and the team files
  the lead wrote, such as `.ai/service-folders.txt`. In the specs layout the `service-index` lines
  count from the workspace folder: take the specs folder's name off the front, and leave out the line
  without it, the workspace folder's own `CLAUDE.md`. Stage exactly those paths, each in double quotes: `git add -- "<path>" "<path>"`. Name no path that does
  not exist: one such path stops the whole `git add` (exit 128) and stages nothing.
- **In a new session those reports are gone.** List the changed team files with this command instead,
  naming the docs home (`docs` without a `docs-home` line in `.ai/team-kit.toml`) and in a monorepo the
  two files of each service folder, and have the lead confirm that each file
  listed is the team's (a path that does not exist is no error here, so a folder name with a space and
  no quotes leaves its files out without a word):

  ```sh
  git status --porcelain -uall -- .ai .gitignore AGENTS.md CLAUDE.md CONTRIBUTING.md tasks "<docs home>" "<service folder>/AGENTS.md" "<service folder>/CLAUDE.md"
  ```

- **One path per line in the table, and each path by name in `git add`:** never a folder such as
  `.ai/`, which hides what is in it.
- **Then compare** `git diff --cached --name-only --no-renames` with the paths of that list that
  `git status --porcelain -- <each path of that list>` shows changed or new: they must match. A
  file git already holds unchanged, such as a `.ai/service-folders.txt` the lead committed
  earlier, stages nothing and is left out of the comparison. Never take the
  list from `preflight`: its `the first commit would hold` list also names files that are not staged,
  the member's own edits and untracked files, because it assumes `git add -A`.
- **`preflight` also reads those unstaged files,** so a refusal of an unrelated file stops the
  publish too. Tell the member which file and why; for an untracked
  file they move it out of the repository or add its path to `.git/info/exclude`, for an edit of a
  tracked file they set it aside themselves; then run `preflight` again. Never discard, move or
  stage the member's work yourself.

**A3, the specs layout.** Run every step in the specs repository. When it already has a remote, A2
applies. The workspace folder's `CLAUDE.md` is not in the team project; Join, step 7 writes it on each
member's machine.

**A4, a run after an earlier run stopped part-way.** Only when the lead confirms that the remote is
the repository an earlier run's table named: any other remote is A2, which first looks whether it is
empty, and an A2 run that stopped goes on as A2, on the branch it made or, where it found the remote
empty, on the default branch. At step 2 the team project may already have the remote that run created.
Read its visibility back (step 8), show step 3's table again with each step already done marked done,
and on a new yes run `preflight` again on what the push would send, then go on from the first step not
done. Never create a second repository, and never push on an earlier run's yes.

**When a step fails, paste the tool's own error line word for word, in a code block, then stop.**
Your own words for it come after that line, never in its place.

- **E1, not signed in** (step 2: `gh auth status` exits non-zero; with no login stored it exits 1).
  Paste the tool's own error line word for word, in a code block, then stop. Tell the lead to run the
  host's own sign-in, `gh auth login` on GitHub (unverified: not run on GitHub), themselves. Nothing
  was created or pushed.
- **E2, the git host refuses to create the repository** (an organisation policy, a name already
  taken by a repository this team project does not point to, a missing permission). Paste the tool's
  own error line word for word, in a code block, then stop. The local commit is kept; no remote was
  added and nothing was pushed. The taken name was run on GitHub 2026-12-23: `gh repo create` exits 1.
  The policy and the missing permission are unverified: not run on GitHub.
- **E3, the visibility read back is not private,** for a repository that a run of these steps created,
  or that the lead created for one (A1), or for an empty one that the lead had added as the remote (A2).
  Stop before any push. Tell the lead to make it private, or, except in A2, to delete it in the web
  interface. On GitHub:
  `gh repo edit OWNER/NAME --visibility private --accept-visibility-change-consequences` (unverified: not run on GitHub)
  Nothing was pushed. When the lead wants the empty one of A2 as it is, show the table with its
  visibility, and push only on a yes that names it. For any other repository A2 applies: never tell the
  lead to delete it or to change its visibility.
- **E4, the file check fails** (`preflight` exit 1 or 2). Stop there and name each file or commit with
  its reason, as the `refused:` lines give them. Before step 6 no commit was made; in the run after it
  the commit is there, and nothing was pushed. When a `not read:`
  line stands above them, give the lead that line first: a repository sits directly inside a monorepo,
  so every file of its service folders is refused until git tracks the `.ai/service-folders.txt` the
  line asks for. When a line names a commit, that commit has to be made again without the value: a
  later commit that deletes it still sends it. That changes the lead's own commits, so it is their
  choice and needs a yes of its own, for the commit of step 6 on a table with its new files or
  message. Then run `preflight` again.
- **E5, the push is rejected.** Paste the tool's own error line word for word, in a code block, then
  stop. Never retry with force. A fetch, a pull or a rebase is the lead's choice, and each needs its
  own yes. The commit and the repository stay.

## Share

Before you start: Publish succeeded, and the lead may grant access on the team project's repository.
Ask the lead first whether the default branch is protected, and read it back:
[protect-the-team-project.md](protect-the-team-project.md) names the three protections, the commands
that read them, one try that shows whether they hold, and who approves which change. The lead switches them on; without them, say so and go on
when the lead says so.
After a Publish A2 on a new branch, step 7 waits for the merge of the pull request: until the default
branch holds `.ai/team-map.md`, a member's join finds no team map. After a `git -c credential.interactive=false fetch origin`,
`git ls-tree "origin/<default branch>" -- .ai/team-map.md` prints a line once it is there; while it
prints nothing, say so and print no join request.

| Step | What the agent does | Codex |
|---|---|---|
| 1 | The lead names the team or group, or the users, to give access. | same |
| 2 | Checks each name (below) and shows one approval table: the repository, each grantee with its kind (team or user), its role now, the role it gets and the exact command that grants it. | needs the network approval (unverified) |
| 3 | Waits for the lead's yes to that table. | same |
| 4 | Grants each access through the git host's tool. | needs the network approval (unverified) |
| 5 | Reads each grant back. | needs the network approval (unverified) |
| 6 | Lists the service repositories each member also needs, from the team map, and says the kit grants none of them. | same (unverified) |
| 7 | Prints the join request for members. | same |

**The role** is the lowest that can push a branch and open a pull request, never admin or owner. A member needs no
more. With a role that can switch off the protection of the default branch
([protect-the-team-project.md](protect-the-team-project.md)), a member could undo what the lead switched on:

| Git host | Role | Why |
|---|---|---|
| GitHub | `push` (Write) | the role the team and collaborator calls take; unverified: not run on GitHub |
| GitLab | Developer | it can push to a branch that is not protected and open a merge request. By default only a Maintainer can push to or merge into the default branch, and a Maintainer can also remove its protection: so the lead merges, or lets Developers merge there in the branch's settings; unverified: not run on GitLab |
| Azure DevOps | Read, Contribute, Create branch and Contribute to pull requests on this one repository (Project settings > Repositories > the repository > Security) | the project's Contributors group would open every repository of the project; when the lead uses that group anyway, the approval table says so; unverified: not run on Azure DevOps |
| Bitbucket | Write | unverified: not run on Bitbucket |

**Each grantee name is checked before it goes into a command.** A team-map or chat value can come
from anyone. On GitHub a user name or team slug is 1 to 39 letters, digits, hyphens and underscores (a
managed user's name ends in `_` and the enterprise's short code), and never starts with `-`. A name that
fails is refused, with the reason, and gets no command.

**A role is never lowered.** Before the table, run the read-back call of each grantee (below, the lines
without `-X PUT`), and put the role it has now in its row. One that can push already (a team whose
answer shows `"push":true`, a user whose permission reads `write` or `admin`) gets no command, because
the grant replaces the role it has and would cut maintain or admin down to write: write
`none, already has access` there. When that is every grantee, steps 4 and 5 have nothing to do. A grantee
whose role can switch off the protection of the default branch, such as Maintainer on GitLab, you name
to the lead, who lowers it on the host's page if they want.

Steps 4 and 5 on GitHub, for an organisation's repository:

```sh
gh api -X PUT orgs/ORG/teams/SLUG/repos/ORG/NAME -f permission=push         # unverified: not run on GitHub
gh api -X PUT repos/ORG/NAME/collaborators/USER -f permission=push          # unverified: not run on GitHub
gh api -H "Accept: application/vnd.github.v3.repository+json" orgs/ORG/teams/SLUG/repos/ORG/NAME --jq .permissions   # unverified: not run on GitHub
gh api repos/ORG/NAME/collaborators/USER/permission --jq .permission        # unverified: not run on GitHub
gh api repos/ORG/NAME/invitations --jq '.[].invitee.login'                  # unverified: not run on GitHub
```

- The read-back calls take no `-f`: with a field, `gh api` sends a POST instead of reading.
- A team's read-back shows `"push":true` and `"admin":false`; a 404 means the team has no access.
- A user who is not yet a collaborator gets an invitation and must accept it: they are listed by
  the invitations call until they do.

Step 6: print the team map with the lookup and list each row's service and Clone URL. Each member
also needs read access, or more, to each service repository they work in. Its own owner grants it:
the kit grants none.

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-map --workspace "<absolute team folder>"
```

Step 7, the join request: the one sentence each member gives their agent, with the team release
from `.ai/team-kit.toml`, which each member installs first.

- Parent or monorepo layout: "Use lemmi-ai-kit's kit-setup to join the team project at `<address>`,
  in the folder `<folder>`."
- Specs layout: "Use lemmi-ai-kit's kit-setup to join the team project at `<address>`: clone it as
  `<specs folder>` inside the folder `<folder>`."

Fill in the address and, in the specs layout, the specs repository's folder name. Leave `<folder>`
for the member, who puts their own folder there. Keep the names of the kit and its skill in the
sentence: given one without them, a session went straight to `git clone`, with no table and no yes.

**A1, no tool for this git host** (unverified: no git host's web interface was used). At step 2 the
table names each grantee's web step in place of a command, and the role it has now as the lead reads it
in the web interface: one that can push already gets no step. At step 4 give the lead the web steps:
open the repository's access settings, add each grantee with the role in the table above. At step 5
the lead confirms each grant as the web interface shows it.

**A2, a repository the lead owns personally, not an organisation.** At step 2 the table says that
on GitHub every collaborator of a personal private repository gets write access, which no call can
lower, and must accept an invitation. The grant is
`gh api -X PUT repos/OWNER/NAME/collaborators/USER` (unverified: not run on GitHub), with no `-f`
role field, since a personal repository takes none. Resume at step 3.

**When a grant fails, paste the git host's own error line word for word, in a code block:**

- **E1, the lead lacks the right to grant access.** Stop. Nothing was granted.
- **E2, one grantee is unknown or cannot get that role.** Report that grant with the message, and go
  on with the others.
- **E3, the git host's invitation limit is reached** (GitHub: 50 invitations a repository in 24
  hours). Stop further grants and list the ones not made.

At the end, list each grant made, read back, and each one that failed with its message. Never give
a role above the one in the approval table.

## Join

Before you start: the member has access to the team project's repository; the kit is installed at
the team release or later (a member on an earlier release moves first, with the commands in
[packs-and-hosts.md](packs-and-hosts.md#stay-on-the-team-release)); and git itself is signed in to the
git host, which `gh` or a browser being signed in does not say. That is done once for each computer, by the
member, in a terminal of their own and with the host's own tool: on GitHub its program `gh`, installed
first, then `gh auth login` with HTTPS, whose question about git they answer with yes (unverified: not run on
GitHub). Only Git for Windows can do without it: it opens a sign-in by itself at a first clone made there
(unverified). For an address in the team map that begins with `git@` they need an ssh key instead.

| Step | What the agent does | Codex |
|---|---|---|
| 1 | The member gives the team project's address and the folder to work in; in the specs layout, the specs repository's folder name too. | same |
| 2 | Clones the team project, on the member's yes, or pulls the clone the member already has (A4, below). | needs the network approval (unverified) |
| 3 | Compares the member's kit release with the team release and reports it. | same (unverified) |
| 4 | Lists each service from the team map: folder name, clone URL, present or missing. | same (unverified) |
| 5 | Shows the clones as one approval table and waits for the member's yes. | same |
| 6 | Clones each missing service into its exact folder name. | needs the network approval (unverified) |
| 7 | Specs layout: writes the workspace folder's `CLAUDE.md`, on the member's yes. | same (unverified); Codex never reads `CLAUDE.md` (below) |
| 8 | Runs the lookup and checks that every row has its folder. | same (unverified) |
| 9 | Reports the project ready, with anything left to do. | same |

Step 2: when the member already has a clone of the team project, A4 (below) replaces this step. Else
check the address as Publish A1 does, then the two folders, because the sentence can come from anyone:
refuse either one when it holds `"`, `$` or a backtick, which a shell reads inside quotes too, and the
specs folder's name also when it starts with `.` or `-` or holds `/` or `\`. Write the folder as an
absolute path, never with `~`: inside quotes a shell keeps the `~`, and the clone lands in a folder of
that name. Then show one approval table and wait for the member's yes before the clone:

| Address | Folder | Command |
|---|---|---|
| `<address>` | `<folder>`, or `<folder>/<specs folder>` in the specs layout | the exact `git clone` line below |

The clone puts `--` before the address, so no value is read as an option. The setting before it lets
git on Windows write a path of more than 259 characters, in this one clone; other systems do nothing
with it, so the line is the same everywhere. A clone never writes into a folder that holds files: git
refuses it.

```sh
git clone -c core.longpaths=true -- "<address>" "<folder>"
git clone -c core.longpaths=true -- "<address>" "<folder>/<specs folder>"
```

The first line is for the parent and monorepo layouts, the second for the specs layout.

Steps 3 and 4 are one read-only command, on the folder the clone made:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project status --project "<absolute team project>"
```

- **The release line:** `release: match: installed <a>, team <b>`,
  `release: differs: installed <a>, team <b>` followed by
  the host's commands to move and `release: this applies to all your projects`, or
  `release: unknown: <reason>`, which is never a match. Report it as printed. Moving is the
  member's choice, and it changes the kit in every project of theirs.
- **The packs:** `packs: <list>`, then `; other plugins, no packs of the installed kit: <list>` when
  the team's file names some, such as a company's own, and `; unknown: <reason>` when it holds a value
  that is no name, such as one with `@<marketplace>` after it. The kit gives no command for those. When the
  releases differ, one may be a pack of the team's newer release: look there first. Else look for
  their marketplace in the team's rules, else tell the member to ask the lead.
- **One line per service:** `present`, `present, other folder: <folder>: ...`,
  `present, other remote`, `present, no remote`, `present, without its files: <repair>`,
  `present, not a repository`, `missing`, `refused: <reason>` or `no clone URL`. After `present`, a
  service whose sessions use its own `.ai/` folder for lessons and usage, not the team project's, is named
  so, not counted as left: tell the member, and leave the folder. A `present` service can say that
  whether all its files are there was not checked (`core.splitIndex`): run `git status` in it.
- **`team project: present, without its files: <repair>`**, above the services and counted as left: the clone
  of the team project itself is not finished (E8). Finish it first, since the other lines are read from it.
- **`team maps: ...`**, which counts as left: sessions in the services stop there, most often at the team
  map of a second team project beside the first. The member moves that one out, or repairs the file named.
- **The clone plan:** `clone plan, to run in <folder>:`, then one
  `git clone -c core.longpaths=true -- <url> <folder>` for each missing service whose values passed
  the checks. When that folder is the one above the folder
  the member named, the team project is a specs repository cloned one level too high: stop, clone
  nothing more, and ask the member for the specs repository's folder name. Then start again at step 2 in
  another folder the member names, new or empty. Never clone into the folder the wrong clone made: moving
  or deleting that clone is the member's to do.
- **The room, on Windows,** above the clone plan: `room: the path of this folder may have <n> characters ...,
  and has <m>`. With `too many` behind it, stop before step 5: the clones come whole, but an editor or a build
  tool can stop at such a path. Ask the member whether to begin again at step 2 in a shorter folder; the
  clone already made is theirs to delete. `not known` means that the map holds no length for that service
  yet: go on, and name it at step 9 for the lead, whose next write of the map records it.
- **Parent and monorepo layouts, on the team project's own `CLAUDE.md`,** which is committed, so a
  member never writes it:
  - `team block: current`.
  - `team block: not current ...`: the file, or a block with text in it, is not there. It counts as left. The
    lead writes the map again and commits.
  - `team block: in <path>, with another text than the installed kit writes ...`: the team's rules may
    have changed since the last write, or the lead's kit may be another build of the same release. It
    does not count as left. The member pulls; if the line stays, the lead runs `status`, and writes
    the map again only when it says the same there.
  - `team block: not compared ...`: the block is there and the installed release is not the team's.
  - `team block: could not measure: ...`: that `CLAUDE.md`, or a file the block is made from, cannot be
    read or breaks a rule, such as team rules over their limit, and the line names it. `status` ends with
    exit 2. The lead repairs the file and commits; a file only this machine cannot open is the member's.
  - `rules import: missing in <path>: ...`: that `CLAUDE.md` does not import the `AGENTS.md` beside it. It
    does not count as left, since a team may mean it. Else the lead adds `@AGENTS.md` and commits.
- **Specs layout, on the workspace folder's `CLAUDE.md`:** `team block: current` or
  `team block: not current ...; parent-claude --write writes it`. Then
  `rules import: present in <path>` or
  `rules import: missing in <path>: ...; parent-claude --write adds it`, which counts as left. A
  `CLAUDE.md` that is absent or a link gets the `team block` line only. Where no write can add the
  import, the line says why and what to do instead: rename a specs folder whose name no import can
  hold (such as one with `#` or `\`), put back an `AGENTS.md` or a specs folder that is not there to
  load, or move the kit's blocks to the top of the file, right below the front matter and the title
  it opens with, or to its first line where that is not enough.
- **The last line:** `status: ready` (exit 0), `status: <n> left` (exit 1) or
  `status: could not measure` (exit 2).

Step 5 shows each line of the clone plan with its service. Step 6 runs each one, as printed, in the
folder the plan names, one at a time, and reports each result. A clone that ends with
`Clone succeeded, but checkout failed` is not done: E8.

Step 7, specs layout only: show the change, then write it on the member's yes:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project parent-claude --project "<absolute team project>"
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project parent-claude --project "<absolute team project>" --write
```

The first prints the diff and writes nothing; the second writes. It writes a `workspace-import` block
that holds `@<specs folder>/AGENTS.md`, the team project's rules, and below it the team block. A
`CLAUDE.md` that is already there gets both inside their markers, or only the team block when it has
such an import. The command refuses, writing nothing, in the parent and monorepo layouts, where
`CLAUDE.md` is committed with the team project, and where that `CLAUDE.md` is a link.

Step 8: run the lookup of Share, step 6 on the team folder, then `status` again: every service the
member could reach reads `present`, and the last line is `status: ready` or names what is left.

Step 9: report the project ready, or each item left: a service not cloned with its reason, a release
that differs, a team block not current, a rules import missing. Then tell the member about one question
they may meet. In a terminal, Claude Code (2.1.357) asks "Allow external CLAUDE.md file imports?" at
the first session started below a team folder whose `CLAUDE.md` imports `AGENTS.md`:

- It is asked once per repository.
- **No is safe:** the team block loads either way.
- **Yes** adds the team project's `AGENTS.md` to the sessions in the services.

The question, and the team block loading after a No, were measured in a terminal only. That it is
asked once per repository, and what Yes adds, come from Claude Code's documentation and were not run.

**A1, monorepo.** Step 2 is the only clone. `status` lists no services and no clone plan, so steps 4
to 7 are skipped. It also prints the `team block` line, whose forms, and who acts on each, are in
the list above (parent and monorepo layouts): the member never writes that `CLAUDE.md`, since it
comes with the clone. Where a repository, such as a submodule or one of the member's own, sits
directly inside and the team committed no list of service folders, `status` starts with a
`not read:` line and lists the map's services as if each were a repository of its own, `refused` or
`present, not a repository` most often. Clone nothing and report the line: the lead commits the
`.ai/service-folders.txt` it asks for. Where the map also names a service kept in a repository of
its own, by a clone URL, `status` lists that one only, and steps 4 to 7 are for it.

**A2, a service folder already there with the same remote.** `status` reads `present`; it is left as
it is and reported as present.

**A3, the join run again.** `status` shows what is done: only the services it lists as missing are
offered for cloning, and a second run changes nothing the first one completed. In the specs layout,
a `CLAUDE.md` whose team block differs reads `team block: not current`, and one with no import of the
team project's `AGENTS.md` reads `rules import: missing`; step 7 shows the change and writes it on the
member's yes.

**A4, the member already has a clone of the team project,** a monorepo most often. They clone nothing:
git refuses a folder that holds files. The `git remote get-url` lines of Publish, step 2, run there,
show whether it is the same repository. With the default branch checked out (the member switches to it,
never you), run `git pull --ff-only` there on their yes, then go on from step 3 with that folder.

**When a step fails:**

- **E1, access denied for a service.** Report that service, paste git's own error line word
  for word, and go on with the others. The lookup names it missing.
- **E2, a folder with the service's name has another remote, or is not a repository**
  (`present, other remote`, `present, no remote`, `present, not a repository`). It is never
  touched: report it, and the member decides. Until the member moves or renames a repository like that,
  the kit takes it for the service by its name, and a session there writes its lessons and usage to the
  team project unless it holds an `.ai/` of its own: say so, and that an `.ai/` of working files alone
  (`tmp`, `handoffs`, `retrospectives`, `tasks`) does not count, while `.ai/learnings/` does. A fork
  of the service is meant to. Before a rename the member looks in the folder for a Compose file that sets
  no project name: its data volume hangs on the old folder name.
- **A folder of another name holds the service** (`present, other folder: <folder>: ...`). It has no
  clone command, since that would make a second copy. The member renames the folder, or leaves it: until
  then the lookup, `spec-check` and the map's scan take the service as not cloned here. Never rename it
  yourself. Look in the folder for a Compose file that sets no project name, and tell the member when there
  is one: its data volume hangs on the old folder name, so the service would start with an empty database.
  The variable `COMPOSE_PROJECT_NAME`, set to the old project name in that clone's own `.env`, keeps it
  (`docker compose ls -a` shows that name: small letters, no dot, no blank), while a `name:` in the shared
  Compose file would do the same harm to everybody else. A clone with worktrees needs `git worktree repair`
  after the rename, with the new path of each one that lies inside it. All the steps, with what the host
  keeps by the old path: [moving a repository](moving-a-repository.md).
- **E3, a row has no clone URL** (`no clone URL`). Report it and tell the member to ask the lead.
- **E4, cloning the team project fails.** When the folder is there already and holds a clone of it, A4
  applies. Else paste the tool's own error line word for word, in a code block. After `Clone succeeded, but
  checkout failed` go on with E8 in that folder. After any other error stop: a clone that fails earlier
  removes the folder it created, and only one that was killed leaves it (E8).
- **E5, the connection drops during a service clone.** Report that service as not cloned. A
  `git clone` that fails before its files are written removes the folder it created, so the next `status`
  lists the service as missing and a second run clones it (measured with a repository that did not exist; a
  dropped connection is unverified). One that was killed, or that failed while it wrote the files, leaves
  the folder: E8. Never delete a folder yourself.
- **E6, a team-map value fails its check** (`refused: <reason>`: a clone URL or a folder name).
  The service gets no command and is never cloned. Report it with the reason. A folder whose name
  differs from the map's only in case is not taken for the service, and its lessons stay in it: tell
  the member to rename it to the map's spelling. A data volume survives that rename: Compose writes the
  name of a project in small letters.
- **E7, `status` finds no team map** (`could not measure: no team-map block in ...`, exit 2). With a line
  `team project: present, without its files` above it, the clone is not finished: E8. Else the
  default branch does not hold the team files yet: the lead's pull request is probably not merged
  (Publish A2). Report that, then stop; after the merge the join goes on with A4.
- **E8, a clone without its files** (`present, without its files: <repair>`, for a service or, on a line of
  its own, for the team project). git did not finish the clone and kept its folder. Mostly it said `Clone
  succeeded, but checkout failed`: it wrote some of the files or none, and `git status` there names the others as
  deleted. It was met on Windows, where git by default refuses a path that is too long (`Filename too long`);
  the clone lines above carry the setting against that, a clone made another way may not.
  A clone that was killed, as by a closed window, leaves such a folder too, and one somebody made with
  `--no-checkout` reads the same: ask before you run anything there.
  1. Show the member the line that `status` prints. When it says that files are not there and the member
     deleted them, leave it so: the line goes with their next commit. Else run its commands in that folder on
     their yes, in the order of the line. They leave a file that is there as it is, and `checkout-index` then
     ends with 1. Take them and not the one git proposes, which leaves every file marked as deleted. In a clone
     made with `--sparse` they write every file. In one made with `--filter`, `checkout-index` fetches the files
     one by one, which can take long.
  2. An `error:` or `fatal:` line of any of them names what still stops git, and why. Show it, word for word,
     take the cause away and run the commands again from the one that printed it.
  3. `git status` must name nothing but what the member changed. A file it calls modified that nobody changed
     was cut off when git stopped: on the member's yes, `git restore -- <file>` writes it anew.
  4. Run `status` again. The clone is done when it says `present`, or for the team project itself when its line
     is gone, and step 3 found nothing more.

  The commands were run on macOS, and on Windows for a clone that had stopped at `Filename too long`.

The kit writes nothing inside a service repository in any of these steps.

## The team block on Codex

Codex never reads `CLAUDE.md`, so a Codex session gets the pointer and the `Team kit:` line from the
team project's `AGENTS.md`, never the team block's rules: read `.ai/team-rules.md` in the team
project instead (unverified). A Codex session started inside a service reads only that service's
`AGENTS.md`, because Codex takes the nearest `.git` as the project root. Two routes, both
unverified: start Codex at the team folder (parent layout), or set Codex's `project_root_markers`
in your own Codex configuration, which a team cannot commit for you.
