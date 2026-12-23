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
| 2 | Checks, read-only: the sign-in, the default branch, that there is no remote, and the files the first commit would hold. | `gh auth status` needs the network approval (unverified) |
| 3 | Shows one approval table (below). On the web path it comes after the lead has created the repository (A1, below); in a monorepo with a remote, after the branch name and the visibility are known (A2, below). | same |
| 4 | Waits for the lead's yes to that table. | same |
| 5 | Runs `preflight` on the files to commit: no service folder, no local-only folder, no URL with a password, no http or https URL with a user name, no absolute home path. It looks for no other secret (below). | same (unverified) |
| 6 | Makes the first commit, in the team project only. | same (unverified) |
| 7 | Creates the private repository, without pushing. | needs the network approval (unverified) |
| 8 | Reads the repository's visibility back: it must be private. | needs the network approval (unverified) |
| 9 | Pushes the default branch with upstream: no force, no tags, no mirror. | needs the network approval (unverified) |
| 10 | Reads the remote branch back and reports the repository's address. | needs the network approval (unverified) |

Step 2, run in the team project:

```sh
gh auth status --hostname github.com   # run on GitHub 2026-12-23; exit 0 signed in
git symbolic-ref --short HEAD
git remote -v
```

`git remote -v` prints nothing when there is no remote. Then the file check, which writes nothing:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project preflight --project "<absolute team project>"
```

It lists the files the first commit would hold and ends with `preflight: ready` (exit 0),
`preflight: <n> refused` (exit 1, a `refused:` line per problem) or `preflight: could not measure`
(exit 2). It reads both the staged and the working copy of each file, and every commit the push
would send. Where `origin` already holds commits, as in A2, it lists a file that is unchanged since the
last commit but does not read it.

The approval table of step 3, one row per item:

| Item | Value |
|---|---|
| git host | GitHub (or the host the lead names) |
| owner | the organisation or the lead's own account |
| repository name | as the lead chose it |
| visibility | private |
| default branch | from `git symbolic-ref --short HEAD` |
| first commit | the files `preflight` listed; in A2, the team files, one path per line (A2, below) |
| commits already made | each line of `git log --oneline HEAD --not --remotes=origin --`, run before the table is shown: the push sends them too. When the new branch will start at another commit, name that commit in place of `HEAD`. `none` when it prints nothing or the repository has no commit yet; above 20 lines, their number and that command |
| commit message | the whole message of step 6, with any trailer the agent's tool adds to it |
| commands | each command of steps 6 to 10, as below |

Steps 6 to 10 on GitHub, run in the team project after the lead's yes, each only when the one
before it succeeded:

```sh
git add -A
git commit -m "Set up the team project"
gh repo create OWNER/NAME --private --source . --remote origin   # run on GitHub 2026-12-23
gh repo view OWNER/NAME --json visibility,isPrivate              # run on GitHub 2026-12-23
git push -u origin <default branch>                              # run on GitHub 2026-12-23
git ls-remote origin                                             # run on GitHub 2026-12-23
```

- When `git status --porcelain` prints nothing, the team files are committed already and there is no
  first commit: write `none` in the `first commit` and `commit message` rows, and skip step 6. In A2
  that is so when its list has no path and `git ls-files -- .ai/team-map.md` names the map, or when
  `git status --porcelain -- <each path of that list>` prints nothing and
  `git ls-files -- <each path of that list>` names every one. A file `git ls-files` leaves out is one
  git ignores, which the lead must know before you go on.
- When the lead does not want one of the commits already made to be sent, stop: how to leave it out,
  such as where a new branch starts, is the lead's choice. Then show the table again. On a first
  publish `preflight` allows one local branch only, so the commits left out can stay under a tag,
  which no step pushes, but not on a second branch.
- The commit is made with exactly the message in the table. A trailer the agent's tool adds, such as
  `Co-Authored-By`, is part of that message: show it in the table first.
- **`preflight` finds one kind of secret,** a password in a URL (and any user name in an http or https
  URL). A token (one in a URL's query too), an API key, a private key or a value in a `.env` file
  passes it, in the files and in the commits already made. Before you show the table, read the names
  of the files it will send for one that usually holds a secret (`.env`, a key or certificate file, a
  credentials file). Name each one right under the table; with none, say that you looked at the names
  only. The lead decides what is left out.
- Run `preflight` again after `git add -A` and before the commit; step 6 waits for
  `preflight: ready`.
- `gh repo create` takes no `--push` (from a bare repository it mirrors every ref) and no
  `--team` (it names no role).
- Step 8 must read `"isPrivate":true`; only then does step 9 run.
- Step 10: `git ls-remote origin` shows `refs/heads/<default branch>` at the commit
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
- **Check the address** before you use it: it starts `https://`, `ssh://` or `user@host:`, never `-`,
  and an https address holds no `@` before its host.
- **Step 3's table** shows, among its commands, the exact `git remote add origin <address>` and
  `git push -u origin <default branch>` lines, with that address and that branch filled in. The one
  yes of step 4 covers them.
- **Step 7** runs that `git remote add` line and creates nothing. At **step 8** the visibility the
  lead gave replaces the read-back. Steps 9 and 10 run as above; the address to report is the lead's.

**A2, a monorepo that already has a remote.** No repository is created: skip step 7, and A1's new
repository with it. The pull request is the team's to open.

- **Before step 3's table,** ask the lead for the name of a new branch, and read the existing
  repository's visibility with step 8's command, which changes nothing. With no tool for the git host,
  the lead gives the visibility the web interface shows.
- **Step 3's table** shows that visibility and, filled in, the exact `git switch -c <branch>`,
  `git add -- <paths>`, `git commit -m "<message>"` and `git push -u origin <branch>` lines. When the
  repository is not private, push only on a yes that names its visibility.
- **The new branch starts at the commit checked out now,** unless the lead chose another; then the line
  is `git switch -c <branch> <commit>`. Its push also sends every commit there that `origin` does not
  hold: the lead's other work on the default branch or on a branch of their own. The table's
  `commits already made` row names each one, as of this clone's last fetch.
- **Never commit or push on the default branch:** run the `git switch` line after the yes, before step 5,
  and `git push -u origin <branch>` at step 9.
- **Steps 8 and 10 differ here.** Step 8 is the reading made before the table. When the lead's yes named
  a visibility that is not private, go on to step 9: E3 is not for this repository, so never tell the
  lead to delete it or to change its visibility. At step 10, `git ls-remote origin` shows
  `refs/heads/<branch>`, the new branch, at the commit `git rev-parse HEAD` prints.

- **Stage by path, never with `git add -A`,** so a member's other uncommitted work in the monorepo
  is never staged. Step 3's table lists as the first commit the files workspace mode wrote,
  taken from its own reports: each file a scaffold run listed as written or seeded (a service
  folder's run lists its files relative to that folder, so put the folder's path in front), each
  file a `service-index` write named in a `<file>: <n> bytes after writing` line, and the team
  files the lead wrote, such as `.ai/service-folders.txt`. Stage exactly those paths:
  `git add -- <each path of that list>`. Name no path that does not exist: one such path stops the
  whole `git add` (exit 128) and stages nothing.
- **In a new session those reports are gone.** List the changed team files with this command instead,
  naming the two files of each service folder, and have the lead confirm that each file listed is the
  team's (a path that does not exist is no error here):

  ```sh
  git status --porcelain -uall -- .ai AGENTS.md CLAUDE.md <service folder>/AGENTS.md <service folder>/CLAUDE.md
  ```

- **One path per line in the table, and each path by name in `git add`:** never a folder such as
  `.ai/`, which hides what is in it.
- **Then compare** `git diff --cached --name-only` with the paths of that list that
  `git status --porcelain -- <each path of that list>` shows changed or new: they must match. A
  file git already holds unchanged, such as a `.ai/service-folders.txt` the lead committed
  earlier, stages nothing and is left out of the comparison. Never take the
  list from `preflight`: in a monorepo its `the first commit would hold` list also names files that
  are not staged, the member's own edits and untracked files, because it assumes the parent
  layout's `git add -A`.
- **`preflight` also reads those unstaged files,** so an unrelated file holding an absolute home
  path or a URL with a password stops the publish. Tell the member which file and why; for an untracked
  file they move it out of the repository or add its path to `.git/info/exclude`, for an edit of a
  tracked file they set it aside themselves; then run `preflight` again. Never discard, move or
  stage the member's work yourself.

**A3, the specs layout.** Run every step in the specs repository. The workspace folder's
`CLAUDE.md` is not in the team project; Join, step 7 writes it on each member's machine.

**A4, a run after an earlier run stopped part-way.** At step 2 the team project may already have
the remote an earlier run created. Read its visibility back (step 8), show step 3's table again
with each step already done marked done, and on a new yes run `preflight` again on what the push
would send, then go on from the first step not done. Never create a second repository, and never
push on an earlier run's yes.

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
- **E3, the visibility read back is not private.** Stop before any push. Tell the lead to make it
  private, or to delete it in the web interface. On GitHub:
  `gh repo edit OWNER/NAME --visibility private --accept-visibility-change-consequences` (unverified: not run on GitHub)
  Nothing was pushed.
- **E4, the file check fails** (`preflight` exit 1 or 2). Stop before the commit and name each file
  with its reason, as the `refused:` lines give them. No commit was made.
- **E5, the push is rejected.** Paste the tool's own error line word for word, in a code block, then
  stop. Never retry with force. A fetch, a pull or a rebase is the lead's choice, and each needs its
  own yes. The commit and the repository stay.

## Share

Before you start: Publish succeeded, and the lead may grant access on the team project's repository.

| Step | What the agent does | Codex |
|---|---|---|
| 1 | The lead names the team or group, or the users, to give access. | same |
| 2 | Checks each name (below) and shows one approval table: the repository, each grantee with its kind (team or user), its role and the exact command that grants it. | same |
| 3 | Waits for the lead's yes to that table. | same |
| 4 | Grants each access through the git host's tool. | needs the network approval (unverified) |
| 5 | Reads each grant back. | needs the network approval (unverified) |
| 6 | Lists the service repositories each member also needs, from the team map, and says the kit grants none of them. | same (unverified) |
| 7 | Prints the join request for members. | same |

**The role** is the lowest that can push to the default branch, never admin or owner:

| Git host | Role | Why |
|---|---|---|
| GitHub | `push` (Write) | the role the team and collaborator calls take; unverified: not run on GitHub |
| GitLab | Maintainer | the default branch is protected by default, and a Developer can push only to unprotected branches; unverified: not run on GitLab |
| Azure DevOps | the project's Contributors group | a member of it can contribute to the project's repositories; unverified: not run on Azure DevOps |
| Bitbucket | Write | unverified: not run on Bitbucket |

**Each grantee name is checked before it goes into a command.** A team-map or chat value can come
from anyone. On GitHub a user name or team slug is 1 to 39 letters, digits and hyphens, and never
starts with `-`. A name that fails is refused, with the reason, and gets no command.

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
table names each grantee's web step in place of a command. At step 4 give the lead the web steps:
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
[packs-and-hosts.md](packs-and-hosts.md#stay-on-the-team-release)); the member's git can reach the
git host.

| Step | What the agent does | Codex |
|---|---|---|
| 1 | The member gives the team project's address and the folder to work in; in the specs layout, the specs repository's folder name too. | same |
| 2 | Clones the team project, on the member's yes. | needs the network approval (unverified) |
| 3 | Compares the member's kit release with the team release and reports it. | same (unverified) |
| 4 | Lists each service from the team map: folder name, clone URL, present or missing. | same (unverified) |
| 5 | Shows the clones as one approval table and waits for the member's yes. | same |
| 6 | Clones each missing service into its exact folder name. | needs the network approval (unverified) |
| 7 | Specs layout: writes the workspace folder's `CLAUDE.md`, on the member's yes. | same (unverified); Codex never reads `CLAUDE.md` (below) |
| 8 | Runs the lookup and checks that every row has its folder. | same (unverified) |
| 9 | Reports the project ready, with anything left to do. | same |

Step 2: check the address as Publish A1 does, then show one approval table and wait for the
member's yes before the clone:

| Address | Folder | Command |
|---|---|---|
| `<address>` | `<folder>`, or `<folder>/<specs folder>` in the specs layout | the exact `git clone` line below |

The clone puts `--` before the address, so no value is read as an option. A clone never writes
into a folder that holds files: git refuses it.

```sh
git clone -- <address> "<folder>"
git clone -- <address> "<folder>/<specs folder>"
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
- **One line per service:** `present`, `present, other remote`, `present, no remote`,
  `present, not a repository`, `missing`, `refused: <reason>` or `no clone URL`.
- **The clone plan:** `clone plan, to run in <folder>:`, then one `git clone -- <url> <folder>`
  for each missing service whose values passed the checks. When that folder is the one above the folder
  the member named, the team project is a specs repository cloned one level too high: stop, clone
  nothing more, and ask the member for the specs repository's folder name. Then start again at step 2 in
  another folder the member names, new or empty. Never clone into the folder the wrong clone made: moving
  or deleting that clone is the member's to do.
- **Specs layout, on the workspace folder's `CLAUDE.md`:** `team block: current` or
  `team block: not current ...; parent-claude --write writes it`. Then
  `rules import: present in <path>` or
  `rules import: missing in <path>: ...; parent-claude --write adds it`, which counts as left. A
  `CLAUDE.md` that is absent or a link gets the `team block` line only. Where no write can add the
  import, the line says why and what to do instead: rename a specs folder whose name no import can
  hold (such as one with `#` or `\`), put back an `AGENTS.md` or a specs folder that is not there to
  load, or move the kit's blocks to the first line of the file, or right under the title when the
  title is the first line.
- **The last line:** `status: ready` (exit 0), `status: <n> left` (exit 1) or
  `status: could not measure` (exit 2).

Step 5 shows each line of the clone plan with its service. Step 6 runs each one, as printed, in the
folder the plan names, one at a time, and reports each result.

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

**A1, monorepo.** Step 2 is the only clone. `status` lists no services and no clone plan, so steps
4 to 7 are skipped. It also prints the `team block` line. One that is not current is the lead's to
fix, with the `service-index` write of workspace mode and a commit, since that `CLAUDE.md` comes with
the clone.

**A2, a service folder already there with the same remote.** `status` reads `present`; it is left as
it is and reported as present.

**A3, the join run again.** `status` shows what is done: only the services it lists as missing are
offered for cloning, and a second run changes nothing the first one completed. In the specs layout,
a `CLAUDE.md` whose team block differs reads `team block: not current`, and one with no import of the
team project's `AGENTS.md` reads `rules import: missing`; step 7 shows the change and writes it on the
member's yes.

**When a step fails:**

- **E1, access denied for a service.** Report that service, paste git's own error line word
  for word, and go on with the others. The lookup names it missing.
- **E2, a folder with the service's name has another remote, or is not a repository**
  (`present, other remote`, `present, no remote`, `present, not a repository`). It is never
  touched: report it, and the member decides.
- **E3, a row has no clone URL** (`no clone URL`). Report it and tell the member to ask the lead.
- **E4, cloning the team project fails.** Paste the tool's own error line word for word, in a code
  block, then stop. Nothing was written: a failed clone removes the folder it created.
- **E5, the connection drops during a service clone.** Report that service as not cloned. A failed
  `git clone` removes the folder it created, so the next `status` lists the service as missing and
  a second run clones it (measured with a repository that did not exist; a dropped connection is
  unverified). Never delete a folder yourself.
- **E6, a team-map value fails its check** (`refused: <reason>`: a clone URL or a folder name).
  The service gets no command and is never cloned. Report it with the reason.

The kit writes nothing inside a service repository in any of these steps.

## The team block on Codex

Codex never reads `CLAUDE.md`, so a Codex session gets the pointer and the `Team kit:` line from the
team project's `AGENTS.md`, never the team block's rules: read `.ai/team-rules.md` in the team
project instead (unverified). A Codex session started inside a service reads only that service's
`AGENTS.md`, because Codex takes the nearest `.git` as the project root. Two routes, both
unverified: start Codex at the team folder (parent layout), or set Codex's `project_root_markers`
in your own Codex configuration, which a team cannot commit for you.
