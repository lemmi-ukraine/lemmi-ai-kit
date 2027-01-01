# Working as a team

A **team project** is the one git repository that holds a team's kit files: `AGENTS.md`,
`CLAUDE.md`, `.ai/`, `.specs/` and the team map. This page takes a team from set-up to everyday
work. A team lead sets the project up, publishes it as a private repository and shares it. Each
member then joins it with one request to their agent.

The kit's own code never pushes, clones or grants access. Its steps are instructions your agent
follows: before each step that changes something outside your machine (creating a repository, a
push, a pull request, an access grant, a clone), the agent shows a table of what it will run and waits for your yes.
The steps, with every command, are in kit-setup's
[team-project reference](../plugins/core/skills/kit-setup/references/team-project.md); the set-up is kit-setup's
[workspace mode](../plugins/core/skills/kit-setup/references/workspace-mode.md). Words in **bold**
on first use are in the [terms table](#terms).

This page is about one team. Rules that several teams of a company share go into a plugin, and rules
for one service go into that service's `AGENTS.md`: see the README's
[Company, team and service](../README.md#company-team-and-service).

## Contents

- [Choose a layout](#choose-a-layout)
- [Set up, publish, share and join](#set-up-publish-share-and-join)
- [Everyday work](#everyday-work)
- [Tasks, the progress page and shared docs](#tasks-the-progress-page-and-shared-docs)
- [Commit, close and push, per repository](#commit-close-and-push-per-repository)
- [Move the team release](#move-the-team-release)
- [What stays on your machine](#what-stays-on-your-machine)
- [What the kit never does](#what-the-kit-never-does)
- [Codex](#codex)
- [What an earlier kit release shows](#what-an-earlier-kit-release-shows)
- [Terms](#terms) and [data sources](#data-sources)

## Choose a layout

A **service** is one row of the team map. Pick the layout your code already has:

| Layout | What it looks like | The team project is | A service is |
|---|---|---|---|
| **Parent layout** (recommended) | a team folder that holds the service repositories | the team folder itself, made a git repository that ignores every service folder | a repository directly inside the team folder |
| **Specs layout** | a team folder that is no repository, holding the service repositories and one specs repository | the specs repository | a repository directly inside the team folder |
| **Monorepo layout** | one repository with several services in subfolders | that repository | a service folder, named by its path, such as `apps/web` |

The parent layout is the one we recommend: one clone gives a member the team files and the parent
`CLAUDE.md`. Use the specs layout when the team folder must not be a repository. Use the monorepo
layout when all your services already live in one repository.

The parent and the specs layout, drawn:

```mermaid
flowchart LR
    subgraph parent["Parent folder"]
        claude["CLAUDE.md · the import and the team block, which loads in a service too"]
        subgraph tracked["Tracked location · the parent folder or a specs repository in it"]
            agents["AGENTS.md · kit rules and the team-map pointer, loaded in the parent folder"]
            map[".ai/team-map.md · a row per service and an overview"]
        end
        a["service repository"]
        b["service repository"]
    end
    claude -- "imports" --> agents
    agents -- "points to; read when a session needs it" --> map
    a -- "kit-setup workspace reads its build file, AGENTS.md or README.md and API files" --> map
    b --> map
```

**A service you set up on its own stays its own kit project.** If you say yes when workspace mode
offers to set up one service with the kit, that service gets its own `.ai/` folder. Lessons, usage
and close lines of sessions started there then stay in that service, not in the team project. In the
parent and the specs layout the kit's check names each such service, as it does one whose `.ai/` folder
came another way. In a monorepo it lists no service, so look for such a folder yourself. An `.ai/`
folder that holds only working files (`tmp`, `handoffs`, `retrospectives`, `tasks`) is no set-up:
the service's lessons and usage still go to the team project, and the kit says so on a
`passed over:` line when it picks a lessons file. To keep them in the service, make `.ai/learnings/`
there, and in each linked worktree of it.

## Set up, publish, share and join

Each step starts with one sentence to your agent. Each outward command runs only after your yes to
the table the agent shows. **Keep your host's permission prompt for `git push` and `gh` switched
on:** it is a second stop if an agent ever runs one without your yes.

### Set up (the lead)

**Every machine of the team needs kit release 1.5.0 or later,** because the 1.4.0 tag has none of
these steps. Set a team project up only once every member is on such a release.

**If your company has a base plugin, install it first,** beside the kit's packs
([the steps](adoption-guide.md#a-plugin-for-the-whole-company)). Keep the default scope: installed
with `--scope project` in the team folder, it does not load in a session started in a service
repository inside it (measured on Claude Code 2.1.357, in non-interactive sessions).

Open the team folder (in the monorepo layout, the repository's root) in Claude Code or Codex and paste the
**team prompt**:

```text
Install and set up Lemmi AI Kit for the team whose services sit in the folder
open in this session, as repositories or as the folders of one monorepo.
Source: the public repository at
https://github.com/lemmi-ukraine/lemmi-ai-kit. Use its default branch unless I
provide a ref. Read its README and the installed kit-setup instructions,
including its workspace mode, before changing any files.

Use this client's native plugin manager. Install and enable Core,
Planning, QA, Operations, Team and Learning, plus the Python
pack only if one of the services actually uses Python. Install other
optional packs only if I request them. Reuse an existing matching marketplace;
do not replace a different source or remove other plugins. Keep the kit source
outside these folders and do not copy its skills into any repository.

Run kit-setup in workspace mode from the installed Core plugin, in this
folder. Propose the team map from what each service declares; leave
unknowns empty and list them instead of guessing. Ask before you write, and
write nothing into a service unless I approve setting that service
up. Preserve all existing rules, settings, source files and .ai history. Never
use --reseed or copy kit skills into .claude/skills or .agents/skills. Use uv
for Python. If newly installed skills are not available in this session yet,
locate and read the installed SKILL.md and follow it directly.

Verify the selected plugins and versions through the native client. Report
what was installed, the files created or updated in each folder, the services
left unset, unresolved facts, and any restart needed to load new tools. Do not
commit, push or deploy.
```

This prompt as a whole has not been tried yet. Workspace mode, the part of `kit-setup` for a team, proposes the
team files and writes them on your yes:

| File | What it holds | Layouts |
|---|---|---|
| `.ai/team-map.md` | one row per service, with its **clone URL** (the address a member clones it from) | all three |
| `.ai/team-kit.toml` | the **team release** (the kit release the team works on) and its packs | all three |
| `.ai/team-rules.md` | rules the team wants in every session; you write it, the kit copies it into the team block, which holds at most 40 lines and 4,000 bytes in all | all three, optional |
| `.ai/service-folders.txt` | your list of service folders, one per line; when it is there, it is the only source | monorepo only, optional unless a repository, such as a submodule, sits directly inside |
| `tasks/`, and the **docs home** (`docs/`, or the folder you name) with `flows/`, `journeys/`, `reference/` and `decisions/` | the team's tasks and the docs that several services share; empty at first | all three |
| `CONTRIBUTING.md` | how a member changes a task or a doc, also without the kit; one you have is kept | all three |
| `CLAUDE.md` with the **team block** | the pointer to the map, the lookup command, when a row needs an update, which `.ai/` folder a service's session uses, the `Team kit:` line and your team rules, as text | the team project's own file; in the specs layout, the team folder's |

- **What it asks about tasks and docs.** Which folder is the docs home, only when you have a `docs/` of your
  own; whether the kit's draft of rules for tasks, docs and git goes into `.ai/team-rules.md`; and whether to add a
  line to `.gitignore`, where git would ignore one of these places.
- **Parent layout.** The team folder becomes a repository whose `.gitignore` ignores every service
  folder. Each row's clone URL is read from that service's `.git/config`. A password is removed,
  and for an http or https URL the user name too; an ssh user name such as `git@` is kept. A
  repository nested one folder too deep is named, not indexed.
- **Specs layout.** The team files go into the specs repository. The team folder's `CLAUDE.md` is
  written on each machine and is in no commit.
- **Monorepo layout.** The service folders come from `.ai/service-folders.txt` when you write one,
  else from the repository's workspace declaration (`package.json` `workspaces`,
  `pnpm-workspace.yaml`, `lerna.json`, uv's or Cargo's `members`, `go.work`). Only folders git tracks
  count. Each row is named by its path and has no clone URL, since one clone brings them all. A
  service folder set up with the kit gets its own `AGENTS.md` and `CLAUDE.md` and no `.ai/`, so the
  repository root stays the kit project.

**The kit names a plugin of your company's or your team's own, and does not know where it comes
from.** With such a plugin in the `packs` list of `.ai/team-kit.toml`, here company-base, the release
check reads `packs: core; other plugins, no packs of the installed kit: company-base`, and the `Team
kit:` line that every session loads ends in `other plugins company-base`. No command the kit prints
installs it, so write a line in `.ai/team-rules.md` too:

```markdown
- Our company's base plugin is company-base, from the marketplace your-company. If it is not installed, say so.
```

Then run `/lemmi-ai-kit-core:kit-setup workspace` again, before you publish. That run copies the line
into the team block, which carries it to every Claude Code session in the team folder or below it.
Until then the block does not hold the line, and the status check says that the team block has
another text than the installed kit writes, or, in the specs layout, `team block: not current`.

### Publish (the lead)

Start a new session in the same folder after the set-up, so the client loads the skills. Then say:
**"Publish the team project."** To publish and share in one go, paste this instead:

```text
Publish the team project as a private repository, then share it with the
team. Follow the installed kit-setup instructions for the team project. Show
me each command and its target in a table before you run it, and run it only
after my yes. Never ask for, print or store a token. Then tell me which
service repositories each member also needs, and the one sentence a member
gives their agent to join.
```

The agent checks the files of the first commit before it makes
it, and the files and the message of each commit you already made that the push would send too: no file
from a service folder or a local-only folder, no URL with a password, no http or https URL with a user
name (a placeholder such as `<password>` or `${DB_PASSWORD}` in its place passes), no value behind `?password=`, `?pwd=`, `?token=` or `?secret=` in an address, no absolute home
path, no key or token of a form it knows, no file whose name says that it holds keys, such as `.env`,
and, on a first push, one branch only. **It finds no other secret:** a password in plain words, a token
behind another name (`?access_token=`) or a key in an archive passes, so read the table's list of files
before you say yes. It names those commits, and each team file that git ignores, which no member would
get. After your yes it creates the repository as private, reads its visibility back, and pushes only when
that reads private. It never pushes with force, tags or a mirror.

- **On GitHub** the agent uses `gh`, signed in with your own login. Sign in yourself with
  `gh auth login` (the host tool's own sign-in; unverified: not run for this page). No step asks
  for, prints or stores a token. Creating the repository, reading it back and pushing were run on
  GitHub on 2026-12-23, for an organisation's repository.
- **On any other git host** you first create an empty private repository in its web interface, and
  give the agent its address and the visibility the web page shows. The agent then shows its table
  with that address in the commands, and adds the remote and pushes on your one yes.
- **Parent layout.** The team folder is pushed as the new repository's default branch.
- **Specs layout.** The specs repository is pushed. The team folder's `CLAUDE.md` is not in it.
- **When the repository is on your git host already,** as a monorepo usually is and a specs repository or
  a team folder in use may be, the agent creates none. It looks whether the repository holds a branch
  and reads its visibility. It pushes to a repository that is not private, an internal one included,
  only on a yes that names that visibility.
  - **It is empty,** as one you created yourself and added as the remote is: the agent shows its table
    and, on your yes, pushes the default branch, as to a repository it had created.
  - **It holds a branch:** the agent also asks you for the name of a new branch, then shows its table
    with both filled in. The team files go on that branch, never on the default branch, and the pull
    request is yours to open. **Merge it before members join:** until then their clone holds no team map.
    A repository you created with a README shares no history with a folder that already has commits, so
    the agent stops there: create it empty instead.
- **When the folder was your private work until now,** you can begin with a fresh history: a new, empty
  folder becomes the team project, and you bring the old files in one at a time, each read and cleaned
  first. The old folder stays with you.
- **A run that stopped part-way** is safe to start again. The agent reads what is done, shows the
  table again with those steps marked, and resumes. It never creates a second repository.

### Protect (the lead)

**Do this before a second person can push.** Whoever can change the default branch can change what every
member's agent reads. Three settings of the git host hold that: no direct push to the default branch, a
pull request with one approval, and no push with force. You switch them on yourself, on the host's web
page; the agent reads back whether they are on. On GitHub's free plan nothing holds them in a
private repository, even when the page or the read-back shows them as on. The steps for GitHub, the two commands that read them back, one try that shows
whether they hold, and who approves which change are in
kit-setup's [protection page](../plugins/core/skills/kit-setup/references/protect-the-team-project.md).

From then on a push to the default branch is refused, yours too: your own changes go on a branch and by a
pull request.

### Share (the lead)

Say: **"Share it with the team,"** and name the team, the group or the people. The agent shows each
grantee with the role it has now and the lowest role that can push a branch and open a pull request on
your git host, never an admin role. One that can push already gets no command, so no role is lowered. The agent
grants each other one on your yes and reads each grant back. A repository you own yourself, not an
organisation, gives each collaborator write access, and each must accept an invitation.

The agent then lists the service repositories each member also needs. **The kit grants access to
none of them.** It ends with the one sentence each member gives their agent (when the publish ended in
a pull request, only once that is merged):
"Use lemmi-ai-kit's kit-setup to join the team project at `<address>`, in the folder `<folder>`."
In the specs layout it ends instead with "at `<address>`: clone it as `<specs folder>` inside the
folder `<folder>`." The agent fills in the address and the specs folder; each member puts in their own
`<folder>`. With that sentence, send the team release and the names of the packs the team uses, since a
member installs them before joining. If members need a plugin of the company's or the team's own, send its
install command too: the kit does not add it.

- **Parent and specs layouts.** Share the team project, then give each member access to the services
  they work on, by your usual means.
- **Monorepo layout.** The services come with the one repository, so a member who can read it has
  them all.

### Join (a member)

**First move to the team release, if your kit is on an earlier one.** An earlier release does not
know a team project's files, so it cannot check them (see
[what it shows](#what-an-earlier-kit-release-shows)). The move uses your host's own commands, which
the agent prints for you, and it changes the kit in all your projects.

**Sign git in to the git host,** once for each computer, in a terminal of your own and with the host's own
tool: on GitHub install its program `gh`, then run `gh auth login`, choose HTTPS and answer its question about git
with yes (unverified: not run for this page). A browser that is signed in does not sign git in, and an address
that begins with `git@` needs an ssh key instead.

**Install the same plugins as your lead:** the kit's packs the team uses and any plugin of the
company's or the team's own, with the commands the lead sent. The join checks your kit's release and prints
the names of the team's packs and, apart from them, of any other plugin the team lists. It does not
check which of them you installed.

Give your agent the sentence the lead sent you, word for word, with your own folder, a new or an empty
one, in place of `<folder>`: **"Use lemmi-ai-kit's kit-setup to join the team project at `<address>`,
in the folder `<folder>`."** In the specs layout the lead's sentence also names the specs repository's
folder: keep that part. On your yes the agent clones the team project, compares your kit with the team
release, and lists each service as present, present in a folder of another name, present with another
remote, present without its files, not a repository, missing, refused or with no clone URL.
It clones each missing one on a second yes, into the exact folder name the map uses, with
`git clone -c core.longpaths=true -- <url> <folder>`, whose setting lets git on Windows write long file
names. On Windows the agent also says, before it clones a service, how long your folder's path may be, and asks
for a shorter folder when it is too long for an editor or a build tool.
A clone URL or a folder name that fails the kit's checks is refused, never cloned. A folder already there is left as it is.

- **Parent layout.** The team project is cloned into your team folder, then the services inside it.
- **Specs layout.** The specs repository is cloned into its subfolder of the team folder, then the
  services beside it. The agent then writes the team folder's `CLAUDE.md`, with an import of the
  specs repository's `AGENTS.md` and the team block, on your yes.
- **Monorepo layout.** One clone, and nothing else to clone.
- **You already have a clone of the team project,** as with a monorepo you work in. Give its folder: the
  agent pulls the default branch there on your yes, and clones nothing over it.

A clone that fails is named with the git host's message and the others go on. Asking again later
clones only what is still missing.

**A clone can stop half-way,** with `Clone succeeded, but checkout failed`, as one that somebody made without
that setting does on Windows (`Filename too long`): the folder is there, some or all of its files are not. The check names such a service, or
the team project itself, as present without its files, and prints the commands that finish it. They change
no file that is there; the last one, `git status`, shows whether a file was cut off, and the line says what
to do then.

**One question you may meet afterwards.** In a terminal, Claude Code (2.1.357) asks "Allow external
CLAUDE.md file imports?" at your first session below the team folder, once per repository. No is
safe: the team block loads either way. Yes adds the team project's `AGENTS.md` to your sessions in the
services. The question, and the team block loading after a No, were measured in a terminal only; the
rest comes from Claude Code's documentation.

## Everyday work

- **Pull the team project before you start,** so your map, rules and specs are the team's latest.
- **After a change to `.ai/team-rules.md`, the lead runs workspace mode again,** then commits and
  pushes, by a pull request once the team project is on its host. That run copies the rules into the team block, which is what a session in a service
  reads. In the specs layout a pull is not enough: each member's agent also rewrites the team
  folder's `CLAUDE.md`, on their yes, when the check says its team block is not current.
- **The team block reaches every Claude Code session** started in the team folder or below it,
  because it is text in a `CLAUDE.md` in or above the session's folder. The kit trusts the team
  block as any repository's `CLAUDE.md` is trusted: anyone who can push to the team project can change what
  every member's agent reads, so review changes to it as you would review code. The values a
  command uses (a clone URL, a folder name) are checked before the kit prints that command.
- **Specs.** A spec started in the team project lives in its `.specs/`. In the parent and specs
  layouts it is committed there once all its documents are approved and you ask, because its code
  lands in another repository. In the monorepo layout it is committed with the code, except a
  multi-service spec that parallel workers build from, which is committed on the working branch before
  they start. A `Shipped specs:` line your team records in the team project's `AGENTS.md` wins over both
  ([multi-service specs](../plugins/planning/skills/spec-driven-dev/references/multi-service.md)).
- **Lessons and usage** from a session started in a service, or in a linked worktree of one,
  land in the team project's `.ai/learnings/` and its usage ledger, not in the service. A
  service the kit was not set up in has no `.ai/` folder, or one of working files only; one you
  set up on its own keeps its own (see [Choose a layout](#choose-a-layout)). A linked worktree of a bare repository, of a
  submodule or of a repository whose git folder lies elsewhere keeps its own usage records and,
  from its first record on, its lessons. Two exceptions land in the team project, as a service does:
  a worktree that is itself the folder the map lists (`orders.git` with its worktree at `orders`),
  and a worktree of a bare repository kept as that folder's `.git` (`orders/.git`). One more does
  not keep its own records: where a repository that is not bare keeps its git folder elsewhere under
  the name `.git`, a worktree that holds no `.ai/`, below a folder that holds one, records its usage
  in the folder that holds that `.git`, and its lessons stay with the folder above.
- **In a monorepo, read a file in a service folder before you create one there.** Claude Code loads
  a subfolder's `CLAUDE.md` once the session reads, writes or edits a file in that folder
  ([its documentation](https://code.claude.com/docs/en/memory)), so a session started at the root
  gets the service's rules only from that point on. Ask your agent to read the folder's `AGENTS.md`
  first.

### Writing the team map

Each member writes the map from their own clones, so the map must not follow one member's checkout:

- **A service you have not cloned keeps its row** and its recorded values.
- **A held service.** When your clone of a service reads differently from what the last write
  recorded, its row is held: kept as it is. The dry run lists each value that would change, the file
  it read, and that your clone may be at another commit or hold edits. Run the lookup that the dry
  run names first, and take its steps: when it says that only your clone differs, and your whole
  team merges into the branch it names, accept nothing. In every other case accept only if your
  clone stands on the branch your whole team merges into, pulled, checked out whole, with no commit
  of your own, and `git status --ignored` there shows neither a file named above nor a folder that
  holds one; else accept nothing. In a monorepo the map goes to the team on your branch, with the
  change: accept only when each file named above is as your branch brings it or as the branch your
  whole team merges into has it, since accepting takes them all; else set the other edits aside
  first. For a service with no git remote and no Clone URL in the map, accept nothing if your team
  shares it; else accept only when the map is to say what each file named above holds.
  With any other clone you would put an old or a private value over the team's. To apply the values,
  write again with `--accept "<service>"`, which names a service, never a column. A changed clone
  URL never makes a service held, since the last write's record does not cover it: the cell is the
  team's, a remote that moved is only reported as `kept as`, and once you clear the Clone URL cell
  the next write fills it with the new URL, or, while the service is held, the next write that
  accepts it.
- **A git folder that is not a service** (a tool of your own inside the team folder) is listed as
  not in the team map. It gets a row only when a write names it with `--add "<name>"`.
- **A merge conflict** in the map file stops each kit command that reads the map, with the conflict's
  lines and a recovery that leaves a readable file. The close line, the session extractor and the hooks
  go on when the conflict is outside the map's table.
- **A write from complete clones at the last writer's commits changes nothing,** and its dry run
  says so for each file.
- **The map does not update itself.** When a task changes a service's API document, test command,
  owner, events or the services it calls, the agent says that the row may be out of date and offers to
  update it: after the merge, or at once from a clone that may accept, as under "A held service"
  above, and in a monorepo. The team block carries that rule into every Claude Code session, and the
  post-task review checks it.
- **What you have already written counts.** When your `AGENTS.md` or `CLAUDE.md` describes the
  services, the agent works from that description, and proposes its owners and callers for the map
  instead of asking you for them.

### Which services need me? (the lead)

Pull the team project, then ask your agent: **"Run the kit's `team-map --view` command for this team
folder and show me all it prints."** The command,
`team-map --workspace "<absolute team folder>" --view`, changes nothing and contacts no server:

```text
team folder: shop
services: 6; without an owner: 1; changed: 1; not measured: 2; not cloned here: 1

for the whole team                                                   this machine only
Service   Owner       Last change          Values                    Freshness     Cloned, fetched
--------  ----------  -------------------  ------------------------  ------------  ---------------
billing   Team Blue   2026-11-05 cff6737a  3 read, 2 typed, 1 empty  unchanged     yes, 2026-06-25
catalog   Team Red    2026-11-12 f0c3b908  3 read, 1 typed, 2 empty  changed       yes, 2026-12-08
orders    Team Red    2026-11-19 b13d8a18  3 read, 3 typed, 1 empty  only yours    yes, 2026-12-08
payments  Team Blue   2026-12-02 cdab7df3  3 read, 1 typed, 2 empty  not measured  no
search    -           2026-11-03 e5275eec  3 read, 0 typed, 3 empty  not measured  yes
shipping  Team Green  not committed yet    3 read, 1 typed, 2 empty  unchanged     yes, 2026-12-07

read from .ai/team-map.md, as your copy of the team project holds it (last fetched: 2026-12-08)
An old day is no fault. Freshness is as old as your last git fetch in each service.
Freshness says nothing about typed values: only a person can tell whether they still hold.
Why a service is not unchanged: team-map --workspace <this folder> prints a line for each service
```

**The left part comes from your copy of the team project.** The line `read from` ends with the day you
last fetched that copy: what the team changed later is not in it, so when that day is old, pull, and look
again. A further line says when the copy is behind what you fetched: then pull too. When that line says
that this is not known, it gives the reason; after `no commit in common`, your clone holds a part of the
history only, and `git fetch --unshallow` brings the rest. When it says that the map cannot be read, it
names the damaged copy, the line and what helps: follow that. Repair a damaged record by hand, with the
command that the line prints: take only the provenance block from the printed copy (its lines from
`lemmi-ai-kit:begin workspace-provenance` to `lemmi-ai-kit:end workspace-provenance`), because the table
in that copy can be older than yours and lack a value that somebody typed since. In a shallow clone run
`git fetch --unshallow` first. Deleting the record is the last way, because a service that is not cloned
on your machine then loses its record for the whole team, and an old value counts as typed. Where it
says that a pull would put the damaged copy over yours, do not just pull: wait until that copy is
repaired, or merge it, repair the file by hand and share that. The line does not see a merge that is in
progress: when you have repaired the file in one, commit the merge, then look again. When it says that
`origin/main` holds no team map any more, ask your team before you pull: a pull can take the map out of
your copy too.
The left part is the same for everyone only when you have pulled and have nothing left to push: a row
that reads `not committed yet`, and a commit you have not pushed, are yours alone. `history cut`,
`no history` and `not known` speak of your copy too. **The right part is what your machine can see:** a teammate with
other clones reads other words there. It compares the map with each service's *shared branch*, the
branch that the service's remote named `origin` calls its default.

| You read | It means | Next step |
|---|---|---|
| Owner `-` | the map names no owner. Any other text, `none` or `TBD` too, counts as an owner | agree on one, write it into the row in `.ai/team-map.md`, and send that change to the team (step 5 below) |
| a day and a commit | the last commit that changed this row; a change of spaces only does not count; a new column counts for every row | who and why: `git show <commit>` in the team project |
| `not committed yet` | the row differs from your last commit, or is in no commit | send the change to the team (step 5 below), or drop the edit |
| `history cut` | your copy holds a part of the history only, and the row is older than that part | `git fetch --unshallow` in the team project |
| `no history` | the team folder is no git repository | open the team's own clone of the team project |
| Last change `not known` | git could not give the day; a line below the table says why | the other columns still hold. In place of a link, commit the file itself; when git cannot read something, a new clone of the team project often helps |
| `3 read, 1 typed, 2 empty` | three values were read from the service's files, one was written by a person or an agent, two cells are empty | check the typed ones by hand when the service changes. A value was read when, in the map file, a line that begins with `kit` under the service's name holds the same value |
| Values `not known` | nothing records where a value came from: the map was written by an older kit, stands in `AGENTS.md`, or its record is damaged | the next write of the map into its own file adds the record; when it stops at a damaged one, it says what to repair |
| `unchanged` | the map agrees with the service's shared branch, as your machine last fetched it | none, if the day in the last column is recent enough for you; if not, run `git fetch origin`, then `git remote set-head origin --auto` in that service and look again; without the second, the row stays compared with the old branch after your team has moved its default branch on the host |
| `changed` | the shared branch differs from the map | pull the team project first: a teammate may have updated the row already. Then in that service run `git fetch origin`, then `git remote set-head origin --auto`, and look again. If it stays, follow the steps below the table |
| `only yours` | your clone differs from the map, the shared branch does not | none, and write nothing: the row still matches the shared branch |
| `not measured` | the kit could not compare: no clone here, a shared branch git does not know here, or no record in the map. Neither good nor bad | the same command without `--view` says why, in one line for each service |
| `yes, 2026-06-25` | the service is cloned here, and the day is the last fetch of its shared branch: Freshness knows nothing newer | fetch when you need a newer answer |
| `yes, not noted` | cloned here, and git wrote down no such fetch, as in a clone just made | none; the next `git fetch origin` there sets the day |
| `yes` alone | cloned here, and the kit read no shared branch: the services lie in a monorepo, this one has no `origin`, or something else stopped it | none; when it is neither of the first two, run the same command without `--view`: the line it prints for that service gives the reason |
| `no` in the last column | the kit found no clone under this name directly in the team folder. One may still be on your machine, for example in a folder below, behind a link, under a name with other capitals, or under another name when the row has no clone URL or the service has two rows. It says nothing about your teammates | none, unless you need the code; then look for such a clone before you make one |
| `other name` | your clone is in a folder of another name, so the kit cannot use it | rename the folder; `team-project status` names it. Look first for a Compose file in it that sets no project name: its data volume hangs on the old folder name, and the service would start with an empty database ([the steps](../plugins/core/skills/kit-setup/references/moving-a-repository.md)) |
| `not known` in the last column | the kit could not list the services on your machine, or the command was given the specs repository and the services lie in the folder above it; a line below the table says which | follow that line |

**When a service stays `changed`,** its row may be out of date. Your agent can bring it up to date; ask:
**"`<service>` stays `changed` in the lead's view. Follow the steps of the team guide for it, and ask me
before each git command that writes."** The kit writes a row from the files of a clone, so the steps
start with a clone that holds what the shared branch holds:

1. In the service, with no edits of your own: `git switch "<default branch>"`, then `git pull`. The
   command without `--view` names that branch, such as `main` in `origin/main`.
2. `git status --ignored` there must say that the branch is up to date with `origin`'s, name no sparse
   checkout, and show no edit and no untracked or ignored file that the kit would read, such as a
   generated `openapi.yaml`.
   The kit writes what this clone holds into the whole team's map. Move such a file away first; with a
   commit of your own that is not pushed, leave the update to a teammate.
3. Commit any other edit of the map first, so that this write can be taken back alone. Then write the
   map with `--accept "<service>"` ([Writing the team map](#writing-the-team-map)). Without `--accept`
   the row stays as it was.
4. Look at the view again before you commit: the service must read `unchanged` now. If it still reads
   `changed`, a teammate may have pushed in the meantime: start once more from step 1. If it stays, the
   clone held something the shared branch does not; if it reads `not measured`, a file that the kit
   cannot read, which the command without `--view` names. In both cases take the write back, with
   `git restore .ai/team-map.md` in the team project, and leave the update to a teammate.
5. Look at the difference, commit it in the team project and push: by a pull request once the team project
   is on its host. Your teammates see the new row when that is merged and they have pulled.

A monorepo, and a service your team does not share, with no git remote and no Clone URL in the map,
have no shared branch to compare with. There `unchanged` and `changed` speak of the files on your
machine: skip the fetch, look at each file that the dry run of the write names, since `--accept` takes
them all, then write. In any other clone without a remote named `origin` the words speak of your files
too, but the team shares a branch: write only when that clone stands on the branch your whole team
merges into, pulled, checked out whole. In a fork, and in a team that works on another branch than the
default one, `changed` can stay although the row is right: look at your team's own branch, and do not
write the map for that word alone.

**What the view cannot see.** A change your machine has not fetched, however old the fetch is. A change
in a file the kit does not read, the code included. Whether a typed value is still true. Whether an
owner is still the owner. Whether a clone under the right name is the right repository: `team-project
status` compares the addresses. What your teammates have cloned. That the team took a value of yours
back, once your branch was merged as one new commit (a squash merge): while you stay on that branch,
your copy keeps the value and no line says that it is behind, so go on from the shared branch after such
a merge. It gives no score, and it compares no people.

## Tasks, the progress page and shared docs

They lie in the team project, the one repository that every member has: a task is a file in `tasks/`, the
progress page is `PROGRESS.md`, and shared docs are in `docs/` or the folder your team chose at the set-up. You ask
in your own words, in any session in the team folder or below it. (When your team keeps the map as a table in
`AGENTS.md`, not in `.ai/team-map.md`, ask in the team folder: from a service the skills do not find that map.) Two
skills do the work:

| You say | What happens |
|---|---|
| "add a task: refunds by card", "start the refund task", "block it, we wait for the client", "finish it" | `team-progress` changes the lines at the top of the task's file. "Start" sets the status first; then the agent offers to begin with the work |
| "track the file tasks/BUG-late-refund.md" | it gives an older task file, one without a status, its first lines, so that it is on the page |
| "link this pull request to the refund task" | it adds the address to the task, so that the task can be compared later |
| "what is in progress" | it reads the tasks as they are on the default branch |
| "refresh the progress page" | it builds `PROGRESS.md` anew from the tasks |
| "which merged tasks are not marked done" | it compares each task with the pull requests linked in it |
| "document how a refund runs", "write down why we chose this" | `team-docs` looks for a doc that says it already, then changes that one or adds a new one |
| "which docs may be out of date" | it lists the docs whose code has changed since they were checked |

**How a change gets in**

- **Each change is one pull request, after your yes.** You see a table first: what is pushed, where to, the
  title and text of the pull request, and who is asked for a review. The agent works in a folder of its own, so the
  files you have open stay as they are. "Not now" keeps the change on your machine, to be sent later.
- **What a colleague cannot open is named before the push:** a path to a file that only your computer has, in a task, a doc
  or the text of the pull request, and a mail address. It stops nothing; you decide.
- **It counts once it is merged.** Until then everybody else still sees the old status or the old doc. The two skills
  never merge: a person does, on the host's web page (on GitLab, by default, only the lead). Where the lead has
  [protected the team project](../plugins/core/skills/kit-setup/references/protect-the-team-project.md), another
  member has to approve it first. By agreement that is the owner for somebody else's doc, otherwise any other member; the host
  accepts anybody with write access.
- **The agent asks only a person whom the table names.** To have somebody asked for a review, say who, with
  their login. For a doc that somebody else owns, the agent puts the owner into the table by itself.
- **To take a change back:** say "cancel that" as long as it was not sent. Once it was sent, close the pull request that it
  opened, or delete its branch when there is no pull request yet. Was it added to a pull request that was open before? Leave that one
  open, and ask the agent for a change that takes yours back. After the merge, "reopen" a closed task,
  have the doc changed again, or edit the first lines of the task by hand on the host's web page.

**Tasks and the progress page**

- **Only the first lines of a task's file hold its status.** `PROGRESS.md` is built from them, so what somebody types
  there by hand is lost at the next refresh. The page names its day, and shows the default branch as it was then:
  a change that is not merged is not in it. `Status since` is the day from which that branch has the task's status, from
  git. In a clone whose history is cut it can read `not known`.
- **A merged pull request does not close its task.** When the work is merged, say "finish the refund task". The agent
  names each linked pull request that is not merged yet, and you say whether the task is done. When none is linked, it
  asks what shows that the task is done.
- **The comparison sees only what is linked.** Of the tasks under way or done without a link it gives the number, no more.
- **It reads pull requests on `github.com` only.** One on another host, a company's own GitHub address included, is
  listed as not checked, never as fine. There the agent also cannot open the pull request or ask for a review: it
  pushes the branch and gives you the title and the text, and you do both in the browser.

**Shared docs**

- **A doc about code says what it was checked against:** a commit of each service, and the folders it is about. "May be
  out of date" means that this code has changed since, not that the doc is wrong.
- **First bring your copies of the services up to date** (`git fetch` in each). The skill compares with the copies on
  your machine and never fetches them itself. A service you have not cloned is listed as not checked, and a doc that is
  not on the list is not proven right.
- **Do you work in a fork of a service?** Make `origin` the team's repository and keep the fork as a second remote. As long as
  `origin` is not the team map's clone URL, which an ssh alias is not either, a doc about that service is listed as not
  checked unless your clone shows a change. When you ask from that service, the agent asks whether it is the team's before it
  changes anything.
- **For a doc on the list, say "check it against the code again".** The agent reads what changed, corrects the doc or
  notes that it still holds, and opens the change. The doc leaves the list when that is merged.
- **Once a month the lead asks which docs may be out of date,** and has each one on the list checked again.

**Without the kit** a member edits the same files on the host's web page. `CONTRIBUTING.md` in the team project, which
the set-up offers, says how, also from a terminal on a new computer, and what a task and a doc look like. If there is none, take the first lines of another task or doc as
the pattern, with your own values.

## Commit, close and push, per repository

A task can change the team project and one or more services. Each is its own repository with its
own commit and push:

1. **Commit in each repository the task changed:** the code in each service, the spec in the team
   project. In the monorepo layout it is one repository and one commit.
2. **Compute the close line over all of them.** The post-task review's close-line script takes one
   `--repo` group per repository, each with its own task paths. It names every repository with its
   uncommitted and unpushed state, and a repository it cannot read is "state unknown", never clean.
   For a task that changed the team project and two services, it prints a line like this one:

   ```text
   Safe to close: no - team: 1 uncommitted task path(s): .specs/orders-refunds/spec.md; orders: 1 uncommitted task path(s): AGENTS.md; team: 1 commit(s) not pushed (cached, not fetched); ...
   ```

3. **Push each repository on your yes,** the services and the team project, once it is on its host, on
   branches you review in pull requests. Pull requests in a service, and every merge, stay with people.
   Lessons may stay uncommitted; the close line counts them and does not keep the session open for them.

## Move the team release

The team release is the `release` line of `.ai/team-kit.toml`: three numbers, as the kit's tags are
written. A full commit id is also accepted, but then the check reads "unknown".

**From 1.4.0 to 1.5.0 the members move first,** and then the lead does steps 1 and 2 below. The 1.4.0
tag knows no team release, and its write of the team map takes the `Team kit:` line out of `AGENTS.md`
([what else it does](#what-an-earlier-kit-release-shows)). Until the lead has set `release = "1.5.0"`,
a file that says 1.4.0 makes the status check of a member on 1.5.0 print the way back to 1.4.0: do not
follow it.

From 1.5.0 on the lead goes first, because each member's check reads from the `release` line where to
move:

1. **The lead moves first:** their own install, then the `release` line.
2. **The lead brings the team's copies of kit texts along,** in the same change:
   - run the scaffold with `--force`, first with `--dry-run --diff` added, and merge each `.kit-new` text
     into the team's copy, then delete it. Never `--reseed`: it writes over the team's rules;
   - copy by hand into `AGENTS.md`, `CONTRIBUTING.md`, `.ai/team-rules.md` and `CODEOWNERS` what the
     changelog's `Adopter action` lines name for them: no command shows what is new there;
   - read again each team rule whose reason is how the kit behaves: the release may have changed that.

   **After that the lead runs workspace mode again,** which rewrites the `Team kit:` line in the pointer and
   the team block, and copies the rules into that block as they stand then. Then the lead commits and pushes the
   team project, by a pull request once it is on its host.
3. **Each member pulls.** Their agent's next check reports both releases, the host's commands to
   move (the adoption guide's [Stay on a numbered release](adoption-guide.md#stay-on-a-numbered-release)),
   and that the move applies to all their projects. A release it cannot read is reported as unknown,
   never as a match. In the specs layout their agent also rewrites the team folder's `CLAUDE.md`,
   on their yes, when the check says its team block is not current.

**The lead's part is done** when `service-index --workspace <folder>`, the team map's command without `--write`,
says `no change` for each file and prints no part `this release adds`, and no `.kit-new` text lies unmerged:
`git ls-files --cached --others "*.kit-new"`, run in the team folder, prints nothing.
The scaffold's list of kept files comes back in every run and is no work left. None of this looks at what
step 2 copies by hand.

A member whose kit is on an earlier release than the team's moves before they join or write the team
map. A later one can join: the check reports the difference, and moving is that member's choice.

## What stays on your machine

These are never committed, in any layout:

- **Hand-offs** in `.ai/handoffs/`, and the scratch files, retrospective reports, usage ledger and
  records of approved lesson clean-ups in `.ai/tmp/`, `.ai/retrospectives/`, `.ai/usage/` and
  `.ai/consolidation-gates/`. Each folder holds a `.gitignore` that ignores
  everything but itself. A hand-off is for the next session on the same machine; to hand work to a
  teammate, write it into the spec or the pull request.
- **Specs layout:** the team folder's `CLAUDE.md`, which each member's agent writes from the specs
  repository.
- **Your sign-in** to the git host, kept by the host's own tool.

**What git ignores has no second copy.** A local settings file, an exported list or a cache that took hours
stands on your machine alone, and a new clone comes without it: copy it elsewhere before you delete or move a
clone. Notes of your own beside somebody else's code belong in a repository of your own, outside that clone.

## What the kit never does

- It never merges or deploys, in any repository.
- Its code opens no pull request. Your agent opens one in the team project only, when you ask it to change a
  task, the progress page or a shared doc, and only after your yes to the table that shows the push, the
  pull request and any request for a review. It never opens one in a service.
- It never grants access to a service repository, and without your yes it never runs a git command that
  writes in a service. In a service it reads only the files it declares and the code a shared doc speaks
  of, and runs git read-only: for the close line, for the check of shared docs, and to compare the
  service's shared branch with the team map. On your yes it clones a missing service, or fetches in one.
- It never writes into a service repository, unless you say yes to setting that service up.
- Its code never runs `git push`, `gh` or a clone. Your agent runs them: whatever changes something, only after
  your yes; `gh` also to read, such as the list of open pull requests.
- It never asks for, reads, prints or stores a token, and it puts no credential in a URL.

## Codex

**Codex never reads `CLAUDE.md`** (unverified: Codex is not installed where this page was written).
So a Codex session never gets the team block's rules (unverified). On every route below it gets the
pointer and the `Team kit:` line from the team project's `AGENTS.md`, never your team rules
(unverified). **A Codex member reads `.ai/team-rules.md` in the team project** before starting work
(unverified). The [team-project reference](../plugins/core/skills/kit-setup/references/team-project.md)
names each step's Codex route, or the gap.

Codex reads `AGENTS.md` files from the project root, the nearest folder holding `.git`, down to the
working folder (unverified). In a service of the parent or specs layout, that root is the service,
so a session there reads only the service's own `AGENTS.md` (unverified). Two routes reach the
team project's
`AGENTS.md`, both unverified:

- **Start Codex in the team folder** (parent layout). In the specs layout the team folder holds no
  `.git`, so this reads only that folder's files (unverified).
- **Set `project_root_markers` in your own Codex configuration**, so that the team folder counts as
  the project root. It is a personal setting; a team cannot commit it (unverified).

In the monorepo layout there is one `.git`, so Codex reads `AGENTS.md` from the root down to the
service folder (unverified). The kit adds no Codex hook.

**In Codex, name the skill in your sentence:** *"Use lemmi-ai-kit-team:team-progress to start the
refund task"*, or `lemmi-ai-kit-team:team-docs` for a shared doc. Your own words alone may not start
it there ([why](../README.md#in-codex-name-the-skill-you-want), unverified).

## What an earlier kit release shows

A member on a release from before team projects can still read a map this release wrote, but the
team should not rely on it. Measured on 2026-12-22 with that release's code:

- **The Clone URL column** prints as one more column, as a column the team added would.
- **Monorepo rows,** named by a path such as `apps/web`, print, but their freshness reads "unknown:
  no service repository directly inside the workspace is named apps/web".
- **It has no `team-project status`,** so it checks neither the team release nor the clone plan.
- **Its map write, as its dry run showed, drops the `Team kit:` line** from the pointer and adds a
  row for every git folder in the team folder, a member's own tool included.

So a member on an earlier release moves to the team release before anything else. Every block this
release adds is a kit-marked block: deleting it, and going back to the earlier release, is the way
back.

## Terms

As of: 2026-12-27

| Term | Meaning here | Not to be confused with | Decided by |
|---|---|---|---|
| team project | the one repository holding the team's kit files and the team map; workspace mode calls it the tracked location | the **team repository** of [sharing usage](sharing-usage-with-a-team.md), which holds shared usage records and is often, but not always, the same repository | `workspace.kit_project`; `team_project.services_folder` |
| team block | the kit-marked block of text in a `CLAUDE.md` that every session started below it loads: the pointer, the lookup command, when a row needs an update, which `.ai/` folder a service's session uses, the `Team kit:` line and the team rules | the team-map pointer block in `AGENTS.md`, which holds no team rules | `service_index.team_block` |
| team release | the kit release, or commit, the team works on, in `.ai/team-kit.toml` | the release a member has installed, which the check compares with it | `team_project.release_check` |
| docs home | the team project's folder for docs that several services share: `docs/`, or the one that `.ai/team-kit.toml` names | a service's own docs folder | `team_project.read_team_kit` |
| team rules | the rules in `.ai/team-rules.md` that the team block carries to every session | the `### Project rules` section of a repository's own `AGENTS.md` ([adoption guide](adoption-guide.md#5-the-seam--where-your-conventions-attach)) | `service_index.team_block` |
| clone URL | the team map's last column: a service's `origin` remote, or its only remote, with any password removed, and for an http or https URL its user name too (an ssh user such as `git@` is kept); `-` when there is none | a service's remote as git holds it, which may carry a credential | `service_index.with_clone_url`; `team_project.check_clone_value` |
| held service | a service whose clone reads differently from the last write's record; its row stays as it was until `--accept` names it | a row without a folder, which is kept and listed but not held | `service_index._held` |
| shared branch | the branch that a service's remote named `origin` calls its default, such as `origin/main`, as this machine last fetched it; the freshness lines compare it with the team map | your clone, which is your own copy of the service with the branch and the edits it holds now; a branch the team works on that is not the default | `git_objects.default_branch`; `shared_branch.read` |
| parent layout | the team folder is the team project and ignores every service folder | a team folder that is no repository (specs layout) | `team_project.services_folder` |
| specs layout | the team folder is no repository; a specs repository inside it is the team project | the parent layout | `team_project.services_folder` |
| monorepo layout | one repository whose service folders are the team map's rows | a monorepo set up before this release, which had no team map | `team_project.is_monorepo`; `workspace.declares_service_folders` |
| kit project | the folder whose `.ai/` a session's lessons, usage and close line use: for a listed service with no `.ai/` of its own (none, or one that holds only `tmp`, `handoffs`, `retrospectives` or `tasks`), the team project | the project root, the nearest folder holding `.git` | `workspace.kit_project` |

## Data sources

As of: 2026-12-22

| Datum | Source of truth | Copies | Written by |
|---|---|---|---|
| team release and packs | `.ai/team-kit.toml` | the pointer's `Team kit:` line in `AGENTS.md`; the team block | `scaffold.team_kit_text` at set-up, then the lead by hand; the copies by `service_index.team_block` |
| a service's clone URL | the service's `.git/config` | the team map's Clone URL column | `service_index.with_clone_url` |
| team rules for every session | `.ai/team-rules.md` | the team block | the team by hand; the copy by `service_index.team_block` |
| monorepo service folders | `.ai/service-folders.txt`, else the repository's workspace declaration | the team map's rows | the lead by hand; the rows by `service_index.service_scan` |
| the specs layout's parent `CLAUDE.md` | the specs repository's team files | the team folder's `CLAUDE.md` on each machine | `team-project parent-claude --write` |
