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
  release's code, with a local bare repository standing in for the git host. A command of a git
  host's own tool was not run on that host: it carries "unverified" on its line, and its flags
  were checked only against that tool's `--help` (`gh` 2.106.1).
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
| 3 | Shows one approval table (below). | same |
| 4 | Waits for the lead's yes to that table. | same |
| 5 | Runs `preflight` on the files to commit: no service folder, no local-only folder, no credential, no absolute path. | same (unverified) |
| 6 | Makes the first commit, in the team project only. | same (unverified) |
| 7 | Creates the private repository, without pushing. | needs the network approval (unverified) |
| 8 | Reads the repository's visibility back: it must be private. | needs the network approval (unverified) |
| 9 | Pushes the default branch with upstream: no force, no tags, no mirror. | needs the network approval (unverified) |
| 10 | Reads the remote branch back and reports the repository's address. | needs the network approval (unverified) |

Step 2, run in the team project:

```sh
gh auth status --hostname github.com   # unverified: not run on GitHub; exit 0 signed in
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
would send.

The approval table of step 3, one row per item:

| Item | Value |
|---|---|
| git host | GitHub (or the host the lead names) |
| owner | the organisation or the lead's own account |
| repository name | as the lead chose it |
| visibility | private |
| default branch | from `git symbolic-ref --short HEAD` |
| first commit | the files `preflight` listed; in A2, the files workspace mode wrote (A2, below) |
| commands | each command of steps 6 to 10, as below |

Steps 6 to 10 on GitHub, run in the team project after the lead's yes, each only when the one
before it succeeded:

```sh
git add -A
git commit -m "Set up the team project"
gh repo create OWNER/NAME --private --source . --remote origin   # unverified: not run on GitHub
gh repo view OWNER/NAME --json visibility,isPrivate              # unverified: not run on GitHub
git push -u origin <default branch>
git ls-remote origin
```

- Run `preflight` again after `git add -A` and before the commit; step 6 waits for
  `preflight: ready`.
- `gh repo create` takes no `--push` (from a bare repository it mirrors every ref) and no
  `--team` (it names no role).
- Step 8 must read `"isPrivate":true`; only then does step 9 run.
- Step 10: `git ls-remote origin` shows `refs/heads/<default branch>` at the commit
  `git rev-parse HEAD` prints. Report the address that
  `gh repo view OWNER/NAME --json url` prints (unverified: not run on GitHub).

**A1, no tool for this git host, or the lead prefers the web interface.** At step 7, give the lead
these steps: in the host's web interface, create a new private repository with no README, licence
or `.gitignore`, so the first push has nothing to meet; copy its clone address. Check the address
before you use it: it starts `https://`, `ssh://` or `user@host:`, never `-`, and an https address
holds no `@` before its host. On the lead's yes, run `git remote add origin <address>`. At step 8
the lead confirms that the web interface shows the repository as private; that confirmation
replaces the read-back. Resume at step 9.

**A2, a monorepo that already has a remote.** Skip step 7. Run step 8 for the existing repository;
when it is not private, push only on a yes that names its visibility. Commit and push the team
files on a new branch the lead names, never on the default branch: `git switch -c <branch>` before
step 6, and `git push -u origin <branch>` at step 9. The pull request is the team's to open.

- **Stage by path, never with `git add -A`,** so a member's other uncommitted work in the monorepo
  is never staged. In A2, step 3's table lists as the first commit the files workspace mode wrote,
  taken from its own reports: each file a scaffold run listed as written or seeded (a service
  folder's run lists its files relative to that folder, so put the folder's path in front), each
  file a `service-index` write named in a `<file>: <n> bytes after writing` line, and the team
  files the lead wrote, such as `.ai/service-folders.txt`. Stage exactly those paths:
  `git add -- <each path of that list>`. Name no path that does not exist: one such path stops the
  whole `git add` (exit 128) and stages nothing.
- **Then compare** `git diff --cached --name-only` with the paths of that list that
  `git status --porcelain -- <each path of that list>` shows changed or new: they must match. A
  file git already holds unchanged, such as a `.ai/service-folders.txt` the lead committed
  earlier, stages nothing and is left out of the comparison. Never take the
  list from `preflight`: in a monorepo its `the first commit would hold` list also names files that
  are not staged, the member's own edits and untracked files, because it assumes the parent
  layout's `git add -A`.
- **`preflight` also reads those unstaged files,** so an unrelated file holding an absolute home
  path or a credential stops the publish. Tell the member which file and why; for an untracked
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

**When a step fails, stop there and quote the git host's or git's message:**

- **E1, not signed in** (step 2: `gh auth status` exits non-zero; with no login stored it exits 1).
  Tell the lead to run the host's own sign-in, `gh auth login` on GitHub (unverified: not run on
  GitHub), themselves. Nothing was created or pushed.
- **E2, the git host refuses to create the repository** (an organisation policy, a name already
  taken by a repository this team project does not point to, a missing permission). The local
  commit is kept; nothing was pushed.
- **E3, the visibility read back is not private.** Stop before any push. Tell the lead to make it
  private, or to delete it in the web interface. On GitHub:
  `gh repo edit OWNER/NAME --visibility private --accept-visibility-change-consequences` (unverified: not run on GitHub)
  Nothing was pushed.
- **E4, the file check fails** (`preflight` exit 1 or 2). Stop before the commit and name each file
  with its reason, as the `refused:` lines give them. No commit was made.
- **E5, the push is rejected.** Never retry with force. The commit and the repository stay.

## Share

Before you start: Publish succeeded, and the lead may grant access on the team project's repository.

| Step | What the agent does | Codex |
|---|---|---|
| 1 | The lead names the team or group, or the users, to give access. | same |
| 2 | Checks each name (below) and shows one approval table: the repository, each grantee with its kind (team or user) and role. | same |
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

- Parent or monorepo layout: "Join the team project at `<address>`, in the folder `<folder>`."
- Specs layout: "Join the team project at `<address>`: clone it as `<specs folder>` inside the
  folder `<folder>`."

**A1, no tool for this git host.** At step 4 give the lead the web steps: open the repository's
access settings, add each grantee with the role in the table above. At step 5 the lead confirms
each grant as the web interface shows it.

**A2, a repository the lead owns personally, not an organisation.** At step 2 the table says that
on GitHub every collaborator of a personal private repository gets write access, which no call can
lower, and must accept an invitation. The grant is
`gh api -X PUT repos/OWNER/NAME/collaborators/USER` (unverified: not run on GitHub), with no `-f`
role field, since a personal repository takes none. Resume at step 3.

**When a grant fails, quote the git host's message:**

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
| 1 | The member gives the team project's address and the folder to work in. | same |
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
  for each missing service whose values passed the checks.
- **Specs layout:** `team block: current` or `team block: not current ...; parent-claude --write
  writes it`.
- **The last line:** `status: ready` (exit 0), `status: <n> left` (exit 1) or
  `status: could not measure` (exit 2).

Step 5 shows each line of the clone plan with its service. Step 6 runs each one, as printed, in the
folder the plan names, one at a time, and reports each result.

Step 7, specs layout only: show the change, then write it on the member's yes:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project parent-claude --project "<absolute team project>"
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-project parent-claude --project "<absolute team project>" --write
```

The first prints the diff and writes nothing; the second writes. It refuses, writing nothing, in the
parent and monorepo layouts, where `CLAUDE.md` is committed with the team project, and where that
`CLAUDE.md` is a link.

Step 8: run the lookup of Share, step 6 on the team folder, then `status` again: every service the
member could reach reads `present`, and the last line is `status: ready` or names what is left.

Step 9: report the project ready, or each item left: a service not cloned with its reason, a release
that differs, a team block not current.

**A1, monorepo.** Step 2 is the only clone. `status` lists no services and no clone plan, so steps
4 to 7 are skipped.

**A2, a service folder already there with the same remote.** `status` reads `present`; it is left as
it is and reported as present.

**A3, the join run again.** `status` shows what is done: only the services it lists as missing are
offered for cloning, and a second run changes nothing the first one completed. In the specs layout,
a `CLAUDE.md` whose team block differs reads `team block: not current`; step 7 shows the change and
rewrites it on the member's yes.

**When a step fails:**

- **E1, access denied for a service.** Report that service with the git host's message and go on
  with the others. The lookup names it missing.
- **E2, a folder with the service's name has another remote, or is not a repository**
  (`present, other remote`, `present, no remote`, `present, not a repository`). It is never
  touched: report it, and the member decides.
- **E3, a row has no clone URL** (`no clone URL`). Report it and tell the member to ask the lead.
- **E4, cloning the team project fails.** Stop and quote git's message. Nothing was written: a
  failed clone removes the folder it created.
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
