# Workspace mode

For a team whose services live in several git repositories under one parent folder, or in
subfolders of one repository, a monorepo ([A monorepo](#a-monorepo)). It reads what each service
declares, writes one team map and one workspace overview into one file of one tracked place,
`.ai/team-map.md`, a short pointer to that file into the place's `AGENTS.md` and the team block into
a `CLAUDE.md`, sets that place up as the one parent project, the team project, and writes nothing
inside a service repository except a kit-setup run the team lead approves for a service never set
up. SKILL.md's Workspace mode section sends you here; read this page whole before step 1. To publish
the team project, share it and join it, read [team-project.md](team-project.md) next.

| Word | Meaning here |
|---|---|
| workspace | the parent folder that holds the team's service repositories; never a worker's sandbox, which stays its own repository |
| tracked location | the one git repository that holds the map file, the pointer and the specs: the workspace folder, or a specs repository directly inside it |
| map file | `.ai/team-map.md` of the tracked location: the team map, the workspace overview, the provenance block and the clones block, each in its marked block. No instruction file loads it, so a session reads it on demand |
| provenance block | the map file's `workspace-provenance` block, below the overview, which only `service-index` writes: for each service, the values of its row that are the kit's, and the stamp: its source files at the last `--write` (a `tsconfig.json` only beside a `package.json`), with a digest of each file whose content can change a value (for a `package.json` and the root `AGENTS.md` and `README.md`, of the parts the kit reads), and what that write could not read |
| clones block | the map file's `workspace-clones` block, the last one: how long the longest path on each service's shared branch is, which a member's join subtracts on Windows, and each folder left out by name (step 2). A length gets smaller only with `--accept`, and the run then prints both figures: from a clone that has not fetched lately the smaller one is wrong. It is there only when it has something to hold |
| pointer | the `team-map` block at the top of the tracked location's `AGENTS.md`: its `## Team map` heading, the spec location, the service names and one sentence that says where the table is. It holds no table |
| child, service | a git repository directly inside the workspace, named by its folder; the specs repository is not a service |
| set-up child | a child that holds `.ai/` and an `AGENTS.md` carrying a kit marker block (`<!-- lemmi-ai-kit:begin`) |
| team project | the tracked location once it is the repository the team publishes and shares |
| team block | the `team-block` block of a `CLAUDE.md` that a `service-index` write keeps: the pointer's lines, the lookup command, when a row needs an update, which `.ai/` folder a service's session uses, the `Team kit:` line and the team's rules, as text, so it loads in a session started in a service with no approval (step 5) |
| docs home | the team project's folder for docs that several services share: `docs/`, or the one the line `docs-home` in `.ai/team-kit.toml` names |
| team files | `.ai/team-kit.toml` (the team release and packs), `.ai/team-rules.md` (rules every session gets, written by the lead) and, in a monorepo, `.ai/service-folders.txt` (the lead's list of service folders), all committed in the team project |

Every write waits for the yes of the member who runs it. Any member the team lead allows may write
the map, by the rules under [Several writers](#several-writers). Only the `service-index` command
writes the map file and the pointer; it keeps the values the team wrote; in the map file, one equal to what its source
declares becomes the kit's, and the ones it recorded as its own follow their sources, except in the
run that moves the table there, for a service with a source it could not read (the merge rule,
below), and for a held service, one whose source files read differently from what the map
last recorded, until a write names it with `--accept` ([Several writers](#several-writers)); every
path it takes is absolute. The fields it leaves empty are filled on the team lead's
yes, from what the team has already written about its services (step 2) or from the lead's answer,
never from a guess.

## The six steps

### 1. Choose the tracked location

A team map that already exists, in a map file or in the `AGENTS.md` of the old layout, records it on
its `Spec location` line: use that and ask nothing. Otherwise, when the workspace folder is not a git
repository, ask the team lead before anything is written:

- **Make the workspace folder a git repository** that ignores every service folder: show `git init`
  there and the `.gitignore` below, then do both on the answer. An existing `.gitignore` gets the
  lines added, never replaced.
- **Name a specs repository** directly inside the workspace folder, `specs` say. The team lead makes
  and initialises it; the workspace folder stays no repository, and this mode makes none but the
  parent.

```text
/*/
!/.specs/
!/.ai/
!/docs/
!/tasks/
```

A new service folder is then ignored with no edit, while the specs, the kit's `.ai/` files, the docs
home and the team's tasks stay tracked. A docs home of another name (step 4) gets its line in place
of `!/docs/`, and a service that is itself named `docs` or `tasks` gets none. Another top-level folder
the team keeps there, such as `.claude/`, needs its own `!/<folder>/` line. A workspace folder that is already a git repository is the tracked
location unless the team lead names a specs repository. Either way it must be the top folder of a git
repository that does not ignore `.specs/`, nor `.ai/team-map.md` unless the team keeps the table in
`AGENTS.md` with `--in-agents-md` (step 5); step 2 checks each. A monorepo is its own tracked
location: the repository itself, whose `.gitignore` changes only for a place it hides (step 2).

### 2. Index, and show the proposal

Run the indexer without `--write`. It reads only each service's declared sources (below), writes
nothing, and never runs or imports anything from a repository:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --tracked-location "<absolute tracked location>"
```

Show the team lead what it printed: the proposed team map and overview, and the provenance block
below them, which `--write` puts into the map file, and the pointer `AGENTS.md` would hold, with the
size each file would have; every command a row would carry, because sessions will run it; each value
it read, with its file and line; each value of the kit's that the write would rewrite or remove, and
each interface it would add to a Produces cell that already holds one, listed under
`kit values changed`, because a yes approves those changes too (a value that only fills an empty
cell shows in the proposed table); each held service, with the values `--accept` would apply
([Several writers](#several-writers)); the fields left for
the team, each with its row's owner (the Owner and Consumes cells, and the event and
shared-library interfaces, of every service are always there, because no file declares them); and
every source it could not read. When the tracked location's `AGENTS.md` already holds the table,
written before the map file existed, the run also says that the team map would move to the map file
and `AGENTS.md` would keep the pointer: show that line, because step 5's `--write` makes the move.
Exit 0 means every declared source was read. Exit 2 means it stopped (its last line says nothing was
written) or a declared source could not be read: report each line as printed, and never present a
stopped run as a proposal. If it stops because the location ignores `.specs/` or the map file's path,
stop here: a spec or a team map written there would never be committed. Tell the team lead; on a
first setup, offer the other choice of step 1, and go no further. When the team map already records
its location and only the map file's path is ignored, name the two ways out instead: re-include
`.ai/` in that repository's `.gitignore` (`!/.ai/` in the parent layout), or keep the table in
`AGENTS.md` with `--in-agents-md` (step 5).

**A folder that cannot be listed** ends every run with exit 2. Its rights are mended, or it is deleted, by
the person whose machine it is on, and that comes first. When the team lead says that a folder holds nothing
for the map, such as the output of an old test run, it can be left out by name instead: add
`--leave-out "<service>/<folder>" --because "<why>" --accepted-by "<name>"` to the command, `--leave-out`
once for each folder. `--accepted-by` takes the name in plain Latin letters. The yes is to the folder by its name; a wish for a run without errors is none. The map
file keeps the reason, the person and the day, and every run of `service-index` prints them under `left out by name`,
with what this machine found there; no other command names them. Show those lines each time. Nothing that can
be read is hidden so: a folder that can be listed is refused, also when one inside it cannot be, and on a
machine that can list it, it is read as any other. To have it reported again, the lead deletes its `left-out`
line in the map file.

**A service that lies elsewhere.** The run finds only what is in this folder, and says nothing of the rest.
On the first run ask the lead once which services of the team are not here. Each one is cloned into the
folder before step 5; or, when the lead leaves it where it is, its name, what it does and the address it is
cloned from stand as a line of text in `.ai/team-map.md`, below the kit's blocks, where every later write keeps it.

**What the team has already written.** The indexer reads no prose, so it lists Owner, Consumes and
the event interfaces as left for the team even when the team has described its services. Before you
ask for them, read the workspace folder's and the tracked location's `AGENTS.md` and `CLAUDE.md`, and
the files they import, for that description. Propose each value it gives for an empty cell with its
file and line, in the table's form (an interface as `<name>@<version>`), and ask only for the rest,
such as a version it does not give. Where it disagrees with a declared source, show both. The
approved values go into the cells after step 5's write. The same facts then stand in two places: say
so, and leave it to the lead whether the description stays; never remove it yourself.

The proposal also shows what a team project needs; show each line to the team lead as printed:

- **The Clone URL column**, the table's last column: each service's `origin` remote, or its only
  one, read from its `.git/config` with any user name and password of an https address removed (an
  ssh user such as `git@` stays). A local path, a `file://` address, no remote, two remotes with no
  `origin`, or an address the kit's checks refuse leaves `-`, and the service is listed with the
  reason. The table is committed and shared, so read every address before the yes.
- **What this release adds** to a map an earlier release wrote, under `this release adds:`: the
  Clone URL column, the team block, the `Team kit:` line, and `.ai/team-kit.toml` when it is
  missing. Every value the team wrote is kept. The section names two texts of the kit too, which this
  command never writes: `.ai/team-rules.md` while it is missing or empty (step 4, "The team's rules"),
  and the tracked location's `CLAUDE.md` when its `skills-index` block has another text than the
  installed kit's (kit-setup's Step 5 shows the difference; a colleague's newer kit may have written it)
  or when it holds neither the block nor that index (Step 3 offers the block).
- **The places for tasks and docs,** in the same section, once a team map exists (on a first setup, run
  this dry run once more after step 5's write): each one missing, a `docs/` that nobody named the docs
  home yet, a `CONTRIBUTING.md` of the team's own, which is kept, with the kit's text below to take from
  by hand, and each one git ignores. For that one the run gives the line for `.gitignore` that shows git
  this one folder or file, and nothing in it that another rule hides. A line for a folder that holds
  files says that it shows git what is in it, and one for a folder around the place that it shows the
  rest of that folder too: look with the lead at what is in the folder first.
  Where no line does it, the run names the rule, for the lead to take out or make narrower by hand.
  None of these stops the run. When it asks which folder is the docs home, ask the lead that first (step 4):
  while it is open, the run gives no line for `docs/`. Then show the lead one list and write nothing of it
  before their yes: the answer's line `docs-home = "<folder>"` when `.ai/team-kit.toml` is there and has
  none; the files that step 4's scaffold with `--docs-home` names in its dry run, among them each of the
  kit's own files the project does not have, such as the templates, which this run does not name; and this
  run's lines for `.gitignore`, to which the run after the scaffold can add some for the docs home. On the
  yes, in this order:
  1. **That line, then step 4's scaffold with `--docs-home`.**
  2. **This dry run again.** Put the lines for `.gitignore` that it gives now at the end of that file. Show
     the lead each one that was not in the list first.
  3. **The team's rules** that the kit proposes (step 4). This run names the file only while it is
     missing or empty. Which rules a file with rules lacks is yours to read.
  4. **This dry run once more:** of the places, it names only what the lead did not want.
- **The release line** that the `status` action of `team-project` prints: the installed kit against the team
  release (step 4). A difference is reported, never blocked.
- **`not indexed: nested (<folder>)`**: the git repositories one folder too deep to be services, one
  line per folder that names them. If one is a service, clone it directly into the team folder; a
  submodule, a dependency's checkout, or a worktree of the team project or of a repository elsewhere
  stays where it is. Worktrees of a repository in the team folder are only counted,
  `worktrees: 3 of orders`: they are copies. A monorepo gets no such line.
- Once a map exists, **`not in the team map: <name>`**, **held** services and services **kept
  without a folder**: see [Several writers](#several-writers).
- **One line per file at the end**, `<file>: no change` or `<file>: changes`.

### 3. List what a parent `CLAUDE.md` changes, and ask once

Before anything is written, list every child that holds an `AGENTS.md` that no `CLAUDE.md` in that
child imports: it has no `CLAUDE.md`, or one with no `@AGENTS.md` import. Once a parent `CLAUDE.md`
exists, Claude Code stops reading those children's `AGENTS.md` by default (the hosts, below). Where
the parent folder has one already, they are affected already; list them anyway, because step 6
prints a line for each. Then ask the team lead one yes for step 4.

### 4. The kit at the parent

On that yes, run kit-setup's own Steps 0 to 6 inline, with the tracked location as the root of every
step: its detection reads that folder, the scaffold runs on it in place of the working directory,
and Steps 3 and 4 write there. Do not invoke the skill again: a workflow skill is never nested.

**A root with nothing to build** has no command for its `## Commands` section. Write there in one sentence
that this folder has nothing to build, test or run, and that each service's commands stand in that
service's own `AGENTS.md`. Never leave the example commands, and copy no service's commands up: the copy
grows old.

**The docs home first.** It is `docs/`, and you ask nothing, while the tracked location has no
folder of that name. Where it has one of the team's own, ask the lead which folder holds the docs that
several services share: that one or a new one, `handbook` say. Its path holds none of the signs `$`,
`` ` ``, `\`, `!`, `%`, `*`, `?`, `[` and `{` and no quotation mark or apostrophe, which a shell or git reads
as more than a sign, it begins with no `:` and no part of it with `-`, and it is no name that the team
project uses itself, such as `tasks` or `AGENTS.md`. The commands below refuse any other: the lead
renames the folder, or names another one. What is in a folder that exists stays as it is, and none of it
counts as a team doc until someone gives it the header lines that `CONTRIBUTING.md` shows. When the run below makes `.ai/team-kit.toml`, it writes the answer into it as
`docs-home = "<folder>"`. When that file is there already, write this line into it on the lead's yes to
the list, above its first line in square brackets, before the second command, which stops when the file names another folder. A last line
`not recorded:` in its report says that no team kit file names the docs home, and what to do.

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "<absolute tracked location>" --team-pack core --team-pack team --docs-home "<docs home>" --dry-run
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "<absolute tracked location>" --team-pack core --team-pack team --docs-home "<docs home>"
```

Show the lead the files the first command lists, and run the second on their yes. `--docs-home` makes
a new docs home with `flows/`, `journeys/`, `reference/` and `decisions/`, then `tasks/`, and
`CONTRIBUTING.md`, the page for a member without the kit. A folder or a contribution page of the team's
own gets nothing, whatever the flags; a docs home with only some of these folders, all empty, gets the
rest while there is no `tasks/`, which a whole run makes after them. It stops with exit 2, nothing
written, when a place cannot be made, and says why. A service named `tasks` is such a case, in a monorepo once
the team map names it: then leave `--docs-home` out of both commands, which place the kit's own files
only.

Give one `--team-pack` for each pack the team lead chose in Step 2 (a plugin's name from
[packs-and-hosts.md](packs-and-hosts.md) without `lemmi-ai-kit-`, such as `core`). The scaffold then also seeds the team kit file,
`.ai/team-kit.toml`, with the release part of the installed kit's version and those packs; it never
overwrites one that is there. The lead edits its `release` line to move the team, and every member's
`team-project` status check and `service-index` run compare their own kit with it.

**The team's rules.** Rules the team wants in every session go into `.ai/team-rules.md`, which the lead
commits: step 5 copies it into the team block word for word. The kit has a draft for tasks, docs and git,
`${CLAUDE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/team/team-rules.md`. For it, or any other draft:

1. Read `.ai/team-rules.md` and the draft.
2. Make a copy of the draft, in the tracked location's `.ai/tmp/` say, without each rule the team has
   already, in whatever words. Keep each other rule whole and below its own heading. Begin the copy with
   a heading when the team's file ends in a list of another kind, such as what never to do. When nothing
   is left of the draft, say so and add nothing.
3. Measure the copy, before a line of it is written:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --tracked-location "<absolute tracked location>" --rules-draft "<absolute path of the copy>"
```

4. Show the lead the copy and the size the run says the team block would have. Exit 2 with `refused`
   means it would be over its limit: shorten the copy with the lead and measure it again.
5. On the lead's yes, add the copy to the end of `.ai/team-rules.md`, after an empty line when that file
   holds something.

The tracked location becomes a full kit project: the kit's `AGENTS.md` rules, a `CLAUDE.md` whose
`@AGENTS.md` import loads them, and `.ai/` with the spec templates and the learnings. The parent
folder's own `CLAUDE.md` must then import the tracked location's `AGENTS.md`, which holds the pointer
to the team map:

- **None there, tracked location the workspace folder:** the seeded `CLAUDE.md` already does.
- **None there, tracked location a specs repository:** write none by hand. Step 5's `service-index`
  with `--write` creates it, with the marked block below, holding `@specs/AGENTS.md` (the specs
  repository's folder name, each space in it written `\ `), and the team block under it. Only the old layout (`--in-agents-md`)
  creates none: there, write one that holds that one line, showing it first.
- **One the team wrote, with no such import:** in both layouts, add the import inside the marked block
  below and change nothing else in the file: `@AGENTS.md` when the tracked location is the workspace
  folder, `@specs/AGENTS.md` for a specs repository. Show the diff and apply it only on approval, as
  Step 4 does. Where the tracked location is the workspace folder, Step 3's offer of the
  `skills-index` block for a kept `CLAUDE.md` is made as usual.

```markdown
<!-- lemmi-ai-kit:begin workspace-import (workspace mode writes this block; refresh leaves it alone) -->
@AGENTS.md
<!-- lemmi-ai-kit:end workspace-import -->
```

On a no, nothing in this step is written. Step 5's `--write` still writes the parent `CLAUDE.md`, as
its dry run shows; only `--in-agents-md` creates none. A file that write creates holds the
marked block above too, so a no to the kit's files keeps the team's own `AGENTS.md` loaded: Claude
Code (v2.1.277 or later) reads the tracked location's `AGENTS.md` by itself only where no `CLAUDE.md`
is above the session. It also counts a `CLAUDE.local.md` or a `.claude/CLAUDE.md` here (your own
`~/.claude/CLAUDE.md` does not count): if you keep one at or above the tracked location, your sessions
stop reading `AGENTS.md`, the pointer to the team map included, unless you set
**Project instructions** to `claude-md-and-agents-md`.

**The API request collection, optional.** After step 4's run, ask the team lead once whether this
project's services use an API request collection. The rules for it are in
[human-docs.md](../../post-task-review/references/human-docs.md), "Request collections". When step 3 was
declined, say that the option needs step 4 and ask nothing. Otherwise read the tracked location's
`AGENTS.md` with the two commands those rules give, before asking:

- A line already recorded is printed as recorded, and nothing is asked.
- A result those rules answer "ask the operator" (two lines, no folder, any other text, or an exit
  of 2) is printed with that answer, and nothing is asked or written.
- Otherwise ask one question for the whole project, never one per service, naming how many services
  step 2 found: use the collection for every service, yes or not now.

On a yes, write one line below `### Project rules` of the tracked location's `AGENTS.md`, after the
last rule, or in place of the italic empty-state line when there is none (kit-setup's Step 3 does the
same for a real rule), and outside every kit marker: the tool `bruno`, then the default folder
`docs/api-collection`, which each service reads relative to its own repository root. Put the reason
on the next line: the line applies to every service of this workspace that has no line of its own,
and every change that adds, modifies or removes an endpoint adds, edits or deletes its request in the
same pull request. On a "not now", write nothing and say that running this setup again asks again.
Nothing is written into a service repository by this question, and the question runs no service's
code: Bootstrap, which exports a service's OpenAPI document, is the reader's to offer on the first
endpoint change.

### 5. Write the map file and the pointer

Before anything is written, settle two things with the team lead. Before the first `--write` with
this kit, whether or not a map file exists yet, have them tell every member of the team to update the
kit (Update the kit first, below).
And the plain command below also moves a table that an earlier run wrote into `AGENTS.md` (below):
when the tracked location's `AGENTS.md` holds the table, print the same command with
`--in-agents-md` beside it, as the way to keep the old layout (the same option is the way back to
it, below), and let the team lead choose. Say what the old layout now costs: it records no
provenance block, so while it lasts every service's freshness reads `unknown`, the workspace scan
exits 2 with no finding left, and its `--write-baseline` writes nothing. Then, on the team lead's
yes to step 2's proposal, run the chosen command, the plain `--write` when there is no choice to
make:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --tracked-location "<absolute tracked location>" --write
```

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --tracked-location "<absolute tracked location>" --write --in-agents-md
```

The run writes the map file first and then `AGENTS.md`. The map file, `.ai/team-map.md` of the
tracked location, holds a short header, the `team-map` block with the table, the
`workspace-overview` block and, below it, the `workspace-provenance` and `workspace-clones` blocks.
A block already there is replaced where it stands. In the team map the values the team wrote are kept, and so
is the table's header: a team that reorders its columns or adds one keeps them, and a row the
indexer fills is written in that header's order with the team's added cells; the values the
kit recorded as its own follow their sources, except in the run that moves the table, for a
service with a source the run could not read (the merge rule, below) and for a held service
([Several writers](#several-writers)). The overview is
generated from the team map's rows, one line per service with what it produces and who
consumes it, so an edit inside it is overwritten: the team's own edits belong in the team map.
`AGENTS.md` gets the pointer where the team map block stood, or, on a first write,
first under its front matter and title, ahead of the kit's rules, so the generic rules are what comes last if the
file is ever cut; the overview's block is taken out, and every byte outside the kit's blocks is
kept. When step 4 was declined and `AGENTS.md` does not exist, the run creates it with a short
header and the pointer only. The trade-off in one sentence: only the pointer loads in every
session, and a session reads the map on demand.

**The team block.** The same run keeps the `team-block` block in one `CLAUDE.md`, beside its
`@AGENTS.md` import: the tracked location's own in the parent layout and in a monorepo, and the
workspace folder's in the specs layout. Its text comes only from the team project's own files: the
pointer's lines, the lookup command, a sentence on when a row needs an update, one that keeps the
kit's files of a service with no `.ai/` of its own (none, or one that holds only `tmp`, `handoffs`,
`retrospectives` or `tasks`) in the team project's `.ai/`, the `Team kit:` line of
`.ai/team-kit.toml` once its values pass their checks, and `.ai/team-rules.md` word for word. So two
members writing from the same commits write the same bytes, and the block holds no absolute path.
It is text, not an import, because a session started inside a service loads the parent's
`CLAUDE.md` text but not the files that text imports, unless the member allows them: a terminal asks
once per repository, and `claude -p` does not ask (the hosts, below). It is trusted as any
repository's `CLAUDE.md` is: whoever can push to the team project can change what every session
reads.

- **Size.** At most 40 lines and 4,000 bytes. Over that, the `Services:` line first gives the count
  alone; still over, the run stops with exit 2, says by how much and which part is over (usually
  `.ai/team-rules.md`), and writes nothing, the dry run too.
- **A `.ai/team-rules.md` that is a link**, or that holds a git merge conflict or a kit marker outside
  a code fence, stops the run with exit 2, naming the file and line, and nothing is written. So does
  a `.ai/team-kit.toml` that cannot be read as TOML, whose `Team kit:` line would be lost.
- **A `CLAUDE.md` the team wrote** gets the block inside its markers only, shown in the dry run as a
  diff; every other byte stays.
- **A `CLAUDE.md` that is a link** (a symlink, a junction or a hard link) is never written through:
  the run leaves it and says so. The same holds where the tracked location's `AGENTS.md` is a link to
  that `CLAUDE.md`: make each a file of its own to take the block. A link that git wrote as a small text
  file, as it can on Windows, is left too, and an `AGENTS.md`, `.ai/team-map.md` or `.ai/team-rules.md` of
  that kind stops the run, also once somebody has saved the file or deleted it without a commit (a rules file
  saved with more than one line is read as the rules). A run that records a baseline writes no
  `accepted-findings.json` of that kind either. Making it a plain file takes two
  commits: note the path that the text holds, delete the file and commit that; then write what stands at
  that path as a file of its own (in place of a link to `AGENTS.md` the new file holds `@AGENTS.md`),
  `git add` it and commit again, and push after the second commit. A link that is only taken out of the
  index comes back with some git clients. Where git gives no answer, as when it is not on the path or
  its index is damaged, no run can tell such a file. The set-up (`scaffold`) then writes nothing into a file
  that holds just the path of another one, and says so; a write of another command can go into it. All this was tried in
  clones made with `core.symlinks=false`, never on a real Windows. Only that can show what Git for
  Windows sets there and how it treats a junction or a name in other letters.
- **A `CLAUDE.md` the team project ignores** reaches no other member: the run warns, and the lead
  re-includes it with a line `!/CLAUDE.md` in `.gitignore`.
- **The old layout** (`--in-agents-md`) writes no team block and says so, and its way back takes out
  a block an earlier write left.
- **In the specs layout** the workspace folder's `CLAUDE.md` is in no repository, so each member
  writes it with the `parent-claude` action of `team-project` when they join ([team-project.md](team-project.md),
  Join, step 7).

A write composes the overview and the team block anew and does not stop at text in them, so a team
keeps its own text outside these blocks. Nor does it stop at a one-word name that somebody added to
the pointer's `Services:` or `Team kit:` line, or at a value changed there: it composes these lines
from the map and `.ai/team-kit.toml`, so such an edit is lost.

The run refuses a block with broken markers in either file, a table it cannot read, the team's own
text in the pointer or beside the table (it names the line; move the text below the block, or a write
would remove it), a provenance block it cannot parse, such as one holding a digest that is not
`sha256:` and 16 lower-case hex digits (it names the line and how to repair it by hand; deleting the
whole block is the last way, with the cost named under `unknown` below), a tracked location whose
repository ignores the map file's path, a row the team wrote for a service whose name holds a pipe (the pointer's line naming it would read as a table), and an
`AGENTS.md` of 32,768 bytes or more, and then writes neither file. Its dry run stops the same way on each of these
but the size check, which runs only with `--write`: the dry run prints the would-be size instead.
The way back (below) writes no provenance block and no pointer: a provenance block whose markers are
whole goes with the file whatever it holds, and a service name with a pipe does not stop it; a block
with a broken marker still stops it, as text the team wrote. The size
check is on `AGENTS.md`, the file every session loads, and not on the map file; its refusal prints
the size and how many bytes to cut. Otherwise the run prints each file's size after writing, the map
file's first and `AGENTS.md`'s last. Read the last line: `bytes after writing` says it wrote, even
when exit 2 reports a source it could not read; `not written` or `nothing written` says it did not;
`only what the lines above name was written` says it stopped partway and names what it did. Stopped
between the two files, running the same command again finishes the pair: a way back needs
`--in-agents-md` again, because a run without it moves the table out once more. A way back stopped
only at an emptied `.ai/` it could not remove has done both files: delete that folder by hand. Then
write the values approved in step 2 into the table's cells in the map file, and give the team lead
the fields still to fill, which they answer or write there by hand. Run the same write once more, so
the overview follows the cells. A later run treats them all as the team's values (the merge rule,
below). On a first setup, end with step 2's dry run: now that there is a map, it names each place for
tasks and docs that git ignores.

**A created `.ai/`.** A tracked location with no `.ai/` folder, as when step 4 was declined, gets
one: once every check has passed, and only when the run writes the map file, the run makes it and
prints `created .ai`. A refused run creates nothing, and a `.ai` that is a file, or that leads
outside the workspace, stops the run with exit 2. One side effect: in the parent layout, a service
with no `.ai/` folder at all then reports the workspace as its project root to a kit command run
without `--project`, because the kit's checks look for the nearest `.ai/` before the nearest
`.git`. Every command the kit prints names `--project`, so no printed command is affected.

**The move.** A team map an earlier run wrote into `AGENTS.md`, before the map file existed, is the
team's table, and `--write` without `--in-agents-md` moves it: the table goes into the map file,
the pointer takes its block's place, and step 2's dry run said so first. A map file beside such a
table in one folder, one holding every row of the other with every non-empty cell unchanged, is a
move that stopped halfway: the run reads the fuller copy and finishes it. Any other pair, and any
two team maps in two places, is could not measure naming both: nothing is written, and the team
keeps one by deleting the other. When the run names line 3 of `AGENTS.md` as an older kit's line
saying the file holds the team map and overview, tell the team lead to edit that line by hand once
the run has written the pointer, because the run never rewrites a line outside its blocks.

**The old layout, and the way back.** `--in-agents-md` keeps the table and the overview in
`AGENTS.md`, or returns them there. With a map file it is the way back: both blocks go into
`AGENTS.md` in the pointer's place, under the same size check, and then the map file is removed,
and its `.ai/` folder with it when nothing else is in it (`removed .ai`). Its provenance block goes
with the file, and the run says so: the old layout records no kit values and no stamps, and the next
write without `--in-agents-md` records them again, classifying each cell as a first write does.
Anything else the map file holds besides its header and the kit's blocks, notes the team keeps there
for one, would go with it too: the way back then stops with exit 2, its dry run too, naming the first
such line, and writes nothing until the team moves that text out. A kit that predates the provenance
block takes that block for such text and stops at its first line (Update the kit first, below).
With no map file it writes the old layout as before, both blocks in `AGENTS.md`; without `--write`
it prints that old-layout proposal and its would-be size, with no size check. A later run stays on
the old layout only when it is given the option again, because a `--write` without the option moves
the table once more.

**Update the kit first.** Before the first `--write` with this kit, whether or not a map file exists
yet, tell the team lead to have every member of the team update the kit. A kit that predates the map
file cannot read a moved map: its `service-index`, `spec-check` and `brief-check` stop with exit 2
and `could not measure: no table under the team-map block`, and write nothing, because the pointer
keeps the block id `team-map` and holds no table. A kit that predates the provenance block reads,
looks up and checks a map file that holds one as if it held none, and its write keeps the block as
it is, but its way back stops with exit 2 at the block's first line, as at text the team wrote.

The workspace scan (`spec-check` with `--workspace` and no `--spec`) judges each service's freshness
as the lookup does (below). Only `changed since read` is a finding there: a Major
`changed-since-read` at the service's first row of the table. A service that reads
`only your clone differs` or `only the shared branch differs` gets a line of its own below the
findings, `<map file>:<line>: note: <service>:` and then its freshness, which is no finding and
changes no exit code. The services that read `unknown` are named on one line above the findings (the
first, or the second when the run could not measure for another reason), which says it could not
measure their freshness, and with no finding left that run exits 2. The scan line counts each state,
`only your clone differs` and `only the shared branch differs` only when a service reads so, and
then names each service whose shared branch is not known, which changes no exit code either. The
same sentence on what freshness
cannot see follows it. So until this kit's first `--write` records the provenance block, a scan with
no finding left exits 2. While a service the scan judges reads `unknown`, `--write-baseline` writes
nothing and exits 2, and the scan does not exit 0 under `--baseline`. A reason that lasts keeps it
so: the table kept in `AGENTS.md`, the old layout, or a service with no source file; in the old
layout the scan writes no accepted-findings file until `service-index` with `--write` moves the
table into the map file (a run with `--spec` judges no freshness and still writes it). A row that
names no service repository directly inside the workspace is left out of the freshness, unless a
reason holds for the whole map (the table in `AGENTS.md`, no provenance block, or one the kit cannot
read), and reported once as `row-without-folder`; a team that accepts
that finding can reach exit 0. Started on a specs repository whose services lie in the folder above
it, the scan names no service and exits 2: give it that folder. An
accepted `changed-since-read` finding is keyed by its service alone, so it also accepts the
service's next one, whatever files it names, until `--write-baseline` writes the file again; while
the service reads anything but `changed since read`, the scan prints the entry as `stale:` with that
note. A run that names a spec judges no freshness.

**Reading the map on demand.** The lookup prints the table's header and rows, or with `--service`
that service's row, and the file it read, and writes nothing. Exit 0 means it printed; exit 1 means
the map has no row for that service, and the line lists the services it has; a second line then says
when this copy of the map is behind the team's, so pull the team project and ask again; exit 2 means
it found no map, or could not read the one it found, and the line says which files and why:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-map --workspace "<absolute workspace folder>"
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-map --workspace "<absolute workspace folder>" --service <service>
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-map --workspace "<absolute workspace folder>" --view
```

The third form is for a lead who asks which services need them. In place of the map's own table it
prints the folder's name, counts and one row for each service: its owner, the day and commit that
last changed its row, how many of its values were read from files, typed or left empty, its
freshness in a word or two, whether it is cloned here and the day its shared branch was last
fetched. Below the table it names the day the team project itself was last fetched. Show the person
all it prints, the lines below the table included, because they say what the words leave out.

On exit 0, without `--view`, the lookup then prints one `freshness <service>:` line for each service
it printed, once each and in the order of the service's first row, and last one sentence: freshness
compares only the files `service-index` reads to fill a row, and in a `package.json` or a root
`AGENTS.md` or `README.md` only the parts it reads, so a change anywhere else in the service, its
code included, reads as unchanged. Given the specs repository itself, it prints the rows and says that
the services lie in the folder above: give that one. Exits 1 and 2 print no freshness, and no verdict changes the
exit code. The lookup compares two copies of the service with the stamp the last `service-index`
with `--write` recorded in the provenance block:

- **Your clone:** the service's source files on your disk, with the branch and the edits they hold
  now. The lookup opens each file whose content can change a value.
- **The shared branch:** the branch that the remote named `origin` calls its default, such as
  `origin/main`, as this machine last fetched it. The lookup reads it through git, fetches nothing
  and changes nothing.

In both it compares a `package.json` and the root `AGENTS.md` and `README.md` only by the parts
`service-index` reads from them, and a `tsconfig.json` only where a `package.json` sits beside it.
The line says which of the two differs from the map, which here means that stamp:

```text
freshness billing: unchanged, also on origin/main (last fetched: 2026-12-25)
freshness billing: unchanged in your clone; shared branch not known: <reason>
freshness billing: only your clone differs: billing/openapi.yaml (edited); you are on feature/x; origin/main (last fetched: 2026-12-25) matches the map
freshness billing: only the shared branch differs: billing/openapi.yaml (edited) on origin/main; last fetched: 2026-12-25; your clone, on main, matches the map; a colleague may have updated the row already: pull the team project, then in billing run git fetch origin, then git remote set-head origin --auto, and look again: if this stays and your team works on origin/main, the row may be out of date; update it from a clone that stands on origin/main, pulled
freshness billing: changed since read: billing/openapi.yaml (edited) on origin/main; last fetched: 2026-12-25; your clone, on feature/x, differs too; a colleague may have updated the row already: pull the team project, then in billing run git fetch origin, then git remote set-head origin --auto, and look again: if this stays and your team works on origin/main, the row may be out of date; update it from a clone that stands on origin/main, pulled
freshness billing: changed since read: billing/openapi.yaml (edited); this can mean your billing clone is at another commit than the last writer's, or holds uncommitted edits or a file git ignores there, such as a generated one; you are on feature/x; shared branch not known: <reason>
```

The day is the day of the last fetch of the shared branch, or `day not known`, as in a new clone
where nobody has run `git fetch` yet. A clone on no branch reads `on no branch`. Each file that
differs comes with `(edited)`, `(appeared)` or `(gone)`; after `could not read:` comes each file or
folder that the last write could not read or that cannot be listed or read now. What to do at each
line:

- `unchanged, also on` the shared branch: both copies match the map. Rely on the row as of the
  printed day.
- `unchanged in your clone`: your clone matches the map, and the reason says why the shared branch
  could not be compared. Rely on the row only as far as your clone is up to date.
- `only your clone differs`: the shared branch matches the map; your clone holds an edit, another
  branch or an older commit. Rely on the row as of the printed day, and write nothing. The dry run
  of `service-index` lists the service under `held` all the same, because it judges your clone
  alone: accept nothing there.
- `only the shared branch differs`: the files on the shared branch differ from the map, and your
  clone's do not. Before you rely on the row, fetch and look again (below).
- `changed since read` with the shared branch named after the files: both copies differ from the
  map, and the files are the shared branch's. Before you rely on the row, fetch and look again
  (below).
- `changed since read` with `shared branch not known`: your clone differs, and the kit cannot say
  whether the shared branch does. Read the named files in your clone before you rely on the row.
- `unknown`, with its reason: the table is in `AGENTS.md`, the old layout, which keeps no digests;
  the map file holds no provenance block yet, which the next approved `--write` records; the block
  cannot be read, at the line it names: repair it there by hand, and only when that cannot be done
  delete the whole block and write the map again, because each service not cloned on that machine
  then loses its record for the whole team, and an old value counts as typed (a well-formed
  `file` line that disagrees with the kit's source rule stops no write: a file whose content can
  change a value with no digest, a file counted by its name with one, or a path that is no source
  file. A write with `--accept <service>` replaces such a line where that service is cloned; a plain
  write keeps it, and for a service that is not cloned there you repair it by hand); no service
  repository directly inside the workspace has the row's exact name, which the line says as
  `no service repository directly inside the workspace is named <service>` (no such folder, a
  folder that is no git repository, the specs repository, a child link, or a folder the row names
  in another form, such as another case); the block has no entry for the service yet; the last
  `--write` could not read a file of the service; a folder of it cannot be listed now; a file read
  for a value cannot be read now; neither the block nor the folder lists a source file of the
  service, which lasts as long as the service has none; or the services themselves cannot be listed
  now, as when a monorepo's declaration cannot be read, and then the line names the file and why.

**A line that names no shared branch speaks of your clone alone.** It reads `unchanged`, or
`changed since read` with the files and what that can mean. A service folder of a monorepo and a
service with no remote named `origin` get it. Read the named files in your clone before you rely on
the row.

**An old day.** When the printed day is old or `day not known`, and your plan rests on the row, ask
the person to fetch first, with both commands of "Fetch and look again" below. The fetch alone is not
enough after the team has moved or renamed its default branch on the host: the line then goes on
naming the old branch, `unchanged, also on` it included, until `git remote set-head origin --auto`
has run. `day not known` that stays after a fetch can mean that the old branch is gone there. When the
reason after `shared branch not known` names git commands, they make the shared branch known: ask
before you run them too. A service that holds a submodule outside the folders the kit skips is never
compared with its shared branch, and the line names the submodule.

**What counts as a difference.** A copy matches the map when its source files are the ones the stamp
lists, and each file whose content can change a value still has the digest the stamp records, which
for those three files is a digest of the parts read. A difference means that a file the kit read to
fill the row has changed, not that a value has. Any edit of an OpenAPI document, a `.proto` file or
the root `Makefile` that changes more than its line endings (a CRLF reads as LF) is a difference; in
a root rules file or `README.md` only an edit of the command on the first `Test command:` line that
gives one, or of a Routes section, is one, and in a `package.json` only an edit that changes whether
the file parses as a JSON object or declares `typescript` in `dependencies` or `devDependencies`, or
the root one's `scripts.test`. A root `README.md` left with a code block that never closes or with
bytes that are not UTF-8 text is a difference too, while a root rules file left so in your clone
gives no verdict: the lookup, the workspace scan and `service-index` stop with exit 2 at its line. A
Routes section runs to the next heading of its level or above, so a line added at its end, even the
blank line above a new heading placed directly below it, counts. A prose-only edit of a root rules
file or `README.md`, outside the first `Test command:` line that gives one and its Routes sections,
is no difference. An edit inside a Routes section or to the root `scripts.test` string is one though
the dry run says `no value differs` for that service under `held`, unless a cell already differs
from its source; the write with `--accept "<service>"` then records the new digests.

**From an edit to the map.** An edit in your own clone reads `only your clone differs` and needs no
write. Once it is on the shared branch and fetched, a clone without it reads
`only the shared branch differs`, and a clone with it reads `changed since read`, until the map is
written from a clone that stands on that branch. Where the line names no shared branch, or says it
is not known, the edit reads `changed since read` at once; there too, write the map only when your
clone is at the commit the map should describe.

**Fetch and look again.** At `only the shared branch differs`, and at `changed since read` with a
branch named, the map may be the old copy: a colleague may have changed the service and updated the
map, and your copy of the team project may lack that. So the line first says to pull the team project,
and then prints two commands for the service's folder: `git fetch origin`, then
`git remote set-head origin --auto`. Name all three and ask the person; run them only on a yes, because
they use the network and write in the team project and in the service's `.git` folder. Then run the
lookup again. When it now says that the shared branch matches the map, the row holds: the map or the
branch had moved on. When the line stays, read the named files on that branch, not on the disk: in
the service's folder, `git show 'origin/main:./<file>'`, with the branch the line names and the file
without the service's name in front (`openapi.yaml` for `billing/openapi.yaml`). Then offer the
update of the map ([When a service changes](#when-a-service-changes)), and write it only from a
clone that stands on the named branch: the service's `git status --ignored` shows that branch, up to
date, no sparse checkout, no edit and no untracked or ignored source file. Where the printed name of
a file holds a `?`, the line could not print a character of it, such as a letter outside ASCII: take the real name from
`git -c core.quotePath=false ls-tree -r --name-only origin/main`, because `git show` prints nothing for the
name with the `?`.

- At `only the shared branch differs`, a write from this clone changes nothing: its files are the old
  ones. When it stands on the named branch (`your clone, on main`), pull there first, on the
  person's yes; the line then reads `changed since read`, and your clone stands on the branch. When
  it stands on another branch, pull nothing, since that would merge the named branch into the
  person's own: ask whether to switch to the named branch first, or leave the write to a clone that
  stands on it.
- A file marked `(gone)` on the shared branch that your clone still holds after the pull is one git
  ignores there, such as a generated document: the map was written from a clone that held it. Neither a
  pull nor `--accept` ends that line. Ask the person to move the file away, or write from a clone without
  it.
- At `changed since read`, write with `--accept "<service>"` when your clone stands on the branch and
  is checked out whole. In a clone on another branch, in a sparse checkout, or with commits or edits
  of its own, never write with `--accept`, because that records what your clone holds as the team's
  map: leave the write to a clone that stands on the branch.

**When the team works on another branch.** The line names the branch that the host calls the
default. In a fork, or in a team that works on another branch than that one, a difference can stay
after the fetch though the row is right, and `matches the map` says nothing about the team's branch.
Read the files on the team's own branch then, and write nothing because of the line.

### 6. Services stay as they are

Each service keeps its own `AGENTS.md`, and nothing is written into a service repository except the
offer below. For every child step 3 listed, print and never write: for a child with no `CLAUDE.md`,
the whole file, one line `@AGENTS.md`; for a child whose `CLAUDE.md` lacks the import, that one line
to add to it. It keeps the child's own `AGENTS.md` loading in Claude Code under the parent's
`CLAUDE.md`. Then, for every child, by its state:

- **A set-up child** is never changed. Print its refresh command: `/lemmi-ai-kit-core:kit-setup refresh`
  run in that child.
- **A child never set up** gets an offer of kit-setup, made only from what Step 1 reads in that
  child's own files (its language from its build file, its test command from its own sources) and
  nothing from the parent. The recommended answer is no: the offer is useful only for a service also
  worked on outside the workspace, and a service that is its own kit project loads the kit's generic
  rules a second time under the parent. On a yes, run kit-setup's Steps 0 to 6 inline with that
  child's absolute folder as the root of every step, as that child's own run, the one write this mode
  makes in a service:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "<absolute child folder>"
```

A child set up on that yes holds `.ai/` of its own, so it is its own kit project: its lessons,
close lines and usage stay in it, not in the team project, and a session there loads the kit's
generic rules a second time. Say so with the offer.

**Why the kit lives at the parent.** A session started in the workspace folder gets the kit's rules,
templates and learnings once, through the parent's `CLAUDE.md` and its import. A Claude Code session
started inside a service loads the parent's `CLAUDE.md` text, but an `@` import in it is an external
import from there, which loads only when the member answers Yes to a question a terminal asks once
per repository: the team block (step 5) reaches it either way. The kit's checks look for the nearest
`.ai/` of its own from the session's folder up to its repository's top folder, passing over one that
holds only working files (`tmp`, `handoffs`, `retrospectives`, `tasks`); a listed service with none resolves to
the team project as its kit project, so lessons, close lines and usage written there land in the
team project. A Codex worker started inside a service reads only that service's files, so its brief
carries its row of the team map and the line that prints the lookup. Run workspace mode again when a
service is added: step 1 takes the location from the team map, and a write that names the new
service with `--add` gives it a row and keeps the team's values ([Several writers](#several-writers)).

## A monorepo

Where the tracked location commits the lead's list (below), or no repository sits directly inside it
and it names its service folders, the services are folders of the one repository, each a row of the
team map keyed by its path (`apps/web`). That repository is the workspace folder, the tracked
location and the team project together: give the same absolute path to `--workspace` and
`--tracked-location`. With a repository inside, such as a submodule, and no committed list, only the
repositories inside count as services: a `not read:` line names each declaration left unread and the
list to commit.

- **Where the folders come from, in this order.** The lead's list, `.ai/service-folders.txt`: one
  relative path or pattern a line, `#` comments and `!` exclusions; when it is there it is the only
  source, and the dry run names each declaration it left unread. Else the repository's own
  workspace declarations: `package.json` `workspaces`, `pnpm-workspace.yaml` `packages`,
  `lerna.json` `packages`, uv's `[tool.uv.workspace]` and Cargo's `[workspace]` `members` and
  `exclude`, and `go.work` `use`, their own exclusions honoured. Gradle, Maven, `.sln`, Nx
  `project.json`, Bazel and Pants are not read: their teams write the lead's list. With neither, the
  run stops with exit 2, names the file to write and writes nothing.
- **A declaration lists candidates.** Libraries are members too. The first dry run lists every
  declared folder with its source (`apps/web: from package.json:1 apps/*`); the lead keeps the ones
  that are services by writing them into the lead's list, and commits it, before the write.
- **Only tracked folders count.** A folder counts only when it holds its tool's manifest as a file
  git tracks, so a member's local folder never adds a row, and only a tracked lock file at the top
  names the tool of a test command. A declaration or a lead's list that git
  does not track is not read and changes no row (`.ai/service-folders.txt: not read: untracked; it
  changes no row`), so commit the lead's list before the write. A line of the lead's list that
  names no folder git tracks gets a note (`<file>:<line>: <path> names no folder git tracks; it adds
  no row`).
- **Every pattern is checked first.** An absolute path, a backslash, `..`, braces, a character class
  and a control character are refused; a root entry (`.`) never becomes a row; links are never
  entered. More than 20,000 folders walked or 200 found for one pattern stops the run with exit 2,
  naming the pattern; the list is never cut short.
- **A service folder's own commands.** Step 6's offer of kit-setup runs for each approved service
  folder through the installed plugin, with `--no-ai-folder` on its scaffold, so it gets its own
  `AGENTS.md` and `CLAUDE.md` from its own language and commands, and no `.ai/`: the repository's
  top folder stays the kit project of a session started there. Run the scaffold with `--dry-run`
  first, and show the lead its file list and the text you will fill each marked block with. Take one
  yes for both, and only then run it without `--dry-run` and fill the blocks.

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "<absolute service folder>" --no-ai-folder --dry-run
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "<absolute service folder>" --no-ai-folder
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint instructions --project "<absolute service folder, as the project root>"
```

- **Codex's byte budget.** The last command counts the folder's `AGENTS.md` together with those above
  it, which Codex reads first. Two seeded files pass its default of 32,768 bytes together, so the end
  of the folder's, its `### Project rules` included, is lost there. Name the remedy to the lead, who
  applies it: `project_doc_max_bytes = 65536`, or the sum the command prints when that is larger, in
  the top folder's `.codex/config.toml`, once for the repository. Never shorten the seeded file for
  it: a Claude Code session started in the folder may not load the top one.
- **A session at the repository's top** reads a service folder's `AGENTS.md` before it creates a file
  there: Claude Code loads that folder's rules only once the session reads, writes or edits a file in
  it, and Codex only in a session started at or below it.
- **Known limit.** To `service-index`, a parent-layout team project whose root declares service
  folders (a `workspaces` key, a `go.work`) reads as a monorepo until its first service is cloned
  beside it. The `status` action of `team-project` still prints its clone plan, since its map holds
  clone URLs.

## Several writers

Each member writes the map from their own clones, which may be at other commits than the last
writer's. So a write never takes one member's clone state for the team's:

- **Held.** A service whose clone's source files differ from what the last write recorded is held:
  its row and recorded values stay byte for byte. The dry run lists it under
  `held, your clone differs from the last write's`, with each value accepting it would change
  (`<service>: <column> <old> -> <new> not applied` and the file and line read), or
  `no value differs`, and the flag that applies it, with a lookup to run first. Run `team-map` for
  that service and take the steps its line names: when it says that only your clone differs, and
  your whole team merges into the branch it names, accept nothing. In every other case accept only
  if your clone stands on the branch your whole team merges into, pulled, checked out whole, with no
  commit of your own, and `git status --ignored` there shows neither a file named above nor a folder
  that holds one; else accept nothing. In a monorepo the map goes to the team on your branch, with
  the change: accept only when each file named above is as your branch brings it or as the branch your
  whole team merges into has it, since accepting takes them all; else set the other edits aside first.
  For a service with no git remote and no Clone URL in the map, accept nothing if your team shares it;
  else accept only when the map is to say what each file named above holds.
  To accept, show the held lines, ask one yes per service that quotes every held value, and only
  then write with `--accept "<service>"`. The flag names a service, never a column; a name that is
  no service of the map is refused with exit 2.
- **Kept.** A service with no folder on this machine keeps its row and its recorded values:
  `<service>: no <service> folder in this workspace; its row and its <n> recorded values and stamp
  are kept; clone it to check them`.
- **New rows.** Once a map exists, a git folder with no row is listed as
  `not in the team map: <name>` and gets a row only when a write names it with `--add "<name>"`;
  a name that is no such folder is refused with exit 2. First look whether it is a clone of a
  service the map has already: compare its `origin` with the map's Clone URLs, since `status` names
  such a folder only while the service's own is missing. `--add` would give one service two rows, so
  rename the folder to the service's name, or leave a second clone out of the map. Where the
  name cannot stand in a table cell, or holds a character a shell reads inside double quotes, the run
  prints the reason in place of the flag, `--accept` too: rename the folder. **Before you rename one, look
  in it for a Compose file that sets no project name** (no `name:` at its top, no `COMPOSE_PROJECT_NAME`):
  its data volume hangs on the old folder name, and under the new one the service starts with an empty
  database. The steps: [moving a repository](moving-a-repository.md). The first write takes every child, a worktree
  of a listed service and a member's personal clone too: get those out of the folder before it, or delete
  their rows after it. A clone without unsaved files, stash, unpushed branch, an ignored file that somebody
  needs (`git status --short --ignored` lists them) or a `moved-aside` folder under `.git/pre-switch-backups/`
  (`branch-switch` puts files there, and git lists none of them) is not moved but deleted, on the member's
  yes, and cloned again where it belongs; only one that has any of these is moved, by those steps. A row deleted from the map file stays out until a write names it with `--add`; in
  the old layout it comes back with the next write.
- **A merge conflict** in the map file stops the lookup, the write and `spec-check` with exit 2,
  naming its lines and the recovery: keep the version the team pushed,
  `git checkout "origin/<default branch>" -- .ai/team-map.md` in a merge, a rebase and a `git stash pop`
  alike, then run the write again, read its dry run, redo any cell you had edited by hand,
  `git add` it and finish the merge or rebase. A branch name with a `"`, a `$` or a backtick goes into
  no command, because a shell reads those inside quotes too. For such a name run
  `git remote set-head origin --auto` first, which asks the host for its default branch, and then, as
  a command of its own, `git checkout "origin/HEAD" -- .ai/team-map.md`. The run prints both when your
  clone knows the branch; when it does not, it prints only the line above. A conflict over a kit block
  of `AGENTS.md` or a `CLAUDE.md` is resolved by hand in that file, keeping your own edits.

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --write --accept "<service>"
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --write --add "<name>"
```

The rules members follow when they write the map:

- pull the team project first;
- a service you have not cloned is fine: its row is kept;
- accept a service only when your clone of it is at the commit the map should describe and checked out
  whole, which you check in that service by hand, with `git status --ignored` and `git log` (the write
  runs no git in a service; of the map's commands only `team-map` and `spec-check` do, and they only
  read);
- a file in your clone that git ignores or does not track, such as a generated document, counts as a
  source file too: never accept a service for one, because every other member's clone would then
  differ;
- whoever merges a change to a service's declared files writes the map and accepts it;
- commit the map on its own and share it promptly: once the team project is on its host, on a branch
  and by a pull request;
- on a conflict, follow the recovery the run prints.

### When the team project is on its host already

A set-up run after the publish changes files that every member's agent loads, so they go in by a pull request. The
commands write in the checkout itself and not in a worktree, and no block is ever written by hand instead:

1. In the team project's checkout, `git status --porcelain` and `git branch --show-current`: on the default branch, offer
   `git pull --no-rebase --ff-only`, also when files are changed: git refuses it when it would overwrite an edit, and then you stop and
   say so. On another branch, say so and ask the lead first. An edit that is the reason for this run, such as a new rule in
   `.ai/team-rules.md` or a new `release` line in `.ai/team-kit.toml`, stays and goes into the commit: without it the run changes
   nothing. Any other edit of the lead's in a file that this run writes would go in too: name it, and they set it aside before.
2. Run the six steps here as always. Their writes stay uncommitted.
3. Go on with [Publish](team-project.md#publish), A2: its table, then the new branch, which takes the written files along, `preflight`,
   the commit by path, `preflight` again and the push of that branch. The lead opens the pull request.
4. After the push, `git switch "<default branch>"` brings the checkout back. The change reaches everybody, the lead too, with the merge
   and a pull; in the specs layout each member then also renews the workspace folder's `CLAUDE.md`
   (Join, step 7, in [team-project.md](team-project.md)).

### When a service changes

No write runs by itself, so a change to a service reaches the map only when somebody writes it. The
team block asks every session to raise it, and the post-task review checks it. When a task changed a
service the map lists:

1. Run the dry run (step 2's command). It lists the service as held when a file the kit reads has
   changed, with each value a write would change. Owner, Consumes and the event interfaces are in no
   file the kit reads, so compare those cells with what the task changed yourself.
2. Nothing differs: say so in one line. Otherwise show each old and new value. Offer to update the
   map now only when your clone may accept, by the rule under "Held" in [Several
   writers](#several-writers): it stands on the branch the whole team merges into, pulled, checked out
   whole, with no commit, edit or untracked file of its own. On a feature branch, or in any other clone,
   write nothing and go to step 4, because the map describes what the team shares. A monorepo is the
   exception: the map travels on the same branch as the change, so offer it now, but only when each file
   the dry run names is as your branch brings it or as the branch your whole team merges into has it;
   else have the other edits set aside first. So is a service that the team does not share, with no git
   remote and no Clone URL in the map.
3. On a yes, write with `--accept "<service>"`, put the approved Owner, Consumes and event values into
   their cells, and write once more so the overview follows them. Change by hand, in the same way, a
   cell the dry run calls `kept as`: the team wrote it, so `--accept` leaves it, and after the merge
   the lookup would read `unchanged` over the old value. The map is in the team project: its commit
   and push are asked for there.
4. Left for later: name the service and the values in your report and in the pull request's text, so
   whoever merges updates the map.

**A `changed since read` that no task of yours explains** may come only from a feature branch in
your clone when the line ends in `shared branch not known`. In every other case the line itself says
which copy differs ([step 5](#5-write-the-map-file-and-the-pointer)). When no git command ends that
reason, as with a submodule, test it by hand: copy the map file into a temporary folder at the same
path, unpack `git archive "<shared branch>"` of the service beside it, give it an empty `.git` folder,
and run the lookup there: `unchanged in your clone` means that the row is right for the team. Stop
when the branch does not resolve, because an empty export reads as a service whose files are all gone.

In the old layout (the table is in `AGENTS.md`) nothing is held: the dry run says `kept as` for each
changed value, and a write without `--in-agents-md` would move the table. There, by the same rule,
change the approved cells by hand in `AGENTS.md`, then write once with `--in-agents-md` so the
overview follows.

## What the indexer reads

It visits every folder of each child, skipping dot-folders, `node_modules`, `vendor`, `bin`, `obj`,
`dist`, `build`, `target`, `.venv`, `venv` and every symlink or junction, and opens only files named
as a source below, each through a check that refuses a path resolving outside the workspace. A child
of the workspace that is itself a link is never entered, wherever it leads, and stops no run: it is
listed under `child links not entered`, and a service behind one shows in spec-check as a team-map
row without a folder. A link that git holds as a small text file, as it can on Windows, is read as the file it
leads to, within its own repository. A `.ai/team-map.md` of that kind is not: `team-map` then says that
the file holds no `team-map` block.

| Value | Declared source (the first hit wins, except for Language and Produces) |
|---|---|
| Language | `pyproject.toml`, `setup.cfg` or `requirements*.txt` (Python); `*.csproj` or `*.sln` (C#); `go.mod` (Go); `package.json` (TypeScript beside a `tsconfig.json` or with a `typescript` dependency, else JavaScript). A `*.csproj`, `*.sln`, `go.mod` or `pyproject.toml` in the repository's root folder decides: the language with the most of them, a tie going to C#, then Go, then Python. With none there, a language wins only with more than three times the build files of the next. Otherwise the files disagree: nothing is written (a cell already in the map is kept), and the counts are listed for the team to fill. A `*.sln` counts only when the repository holds a `*.csproj`. The cell names one winner, not every language the service holds (`go.mod` and `pyproject.toml` at one root read `Go`), so never skip or delete something because no row names a language: read the services' files or ask |
| Test command | a line `Test command: <command>` in the root `AGENTS.md`, then the root `README.md`; else the root `package.json`'s `scripts.test`, written `<manager> test` for the one lock file beside it; else a root `Makefile` `test` target, written `make test` |
| Rules file | `AGENTS.md` at the repository root |
| Produces | OpenAPI files (`openapi.*`, `*.openapi.*`, `swagger.*`): `info.title` and `info.version`; `.proto` files: each `service` name, with the package's `vN` segment as its version. Every hit counts, but one below a folder of the service named `test`, `tests`, `__tests__`, `testdata` or `fixtures` is listed as test data and never written: put it into the cell only when the team says it is the service's own. The same line says when only test data still declares a value that the kit wrote: that value stays until the team clears it |
| Owner, Consumes | no declared source: listed for the team on every run |
| Event and shared-library interfaces | no declared source either: listed for the team on every run, with the evidence below under each, never written |

`npm test` and `make test` are the tools' own invocations of an entry found as written, never a
guess. An interface goes into Produces as `<name>@<version>` only when the name is a letter then
letters, digits or hyphens and a version like `v1` or `v1.2` was read. Anything else is listed as
`<path:line>: name <value>, version <value or none>` for the team to name and pin: a title with
spaces, a GraphQL root type or a route table (a Method and Path table under a heading with "Routes"
in the root `AGENTS.md` or `README.md`), which declare no version, and any value with a non-ASCII
character, a pipe or a backtick; a value holding a control character is listed as
`<path:line>: unprintable value`, never printed raw. A file it cannot read, such as an OpenAPI
document in flow style, is reported as could not measure with its name, and its interfaces are listed.

`service-index` with `--write` copies values, such as a service's test command, from each service's
own repository into the team map and the overview in the map file, and into the provenance block the
kit's values, the paths of each service's source files (a `tsconfig.json` only beside a
`package.json`) and a digest of each file whose content can change a value (for a `package.json`
and the root `AGENTS.md` and `README.md`, of the parts the kit reads). It withholds a value with an
unprintable or non-ASCII character, a pipe or a backtick, but does not look for secrets: read all
three blocks before you commit them.

**Evidence, listed and never written.** Under each service's event interfaces the indexer lists its
AsyncAPI documents (`asyncapi.yaml`, `asyncapi.yml`, `asyncapi.json`, `*.asyncapi.*`): each 3.x
operation as `<path:line>: sends <channel> (AsyncAPI <version>)`, or `receives`, and each 2.x channel
holding a `publish` or `subscribe` operation as `<path:line>: channel <name> (AsyncAPI 2.x: direction
not stated)`, because 2.x names its direction from the other side. Channels are shared and a document
names no owner, so an operation never says that the service owns a contract. Under its shared-library
interfaces it lists each dependency on a package another repository of the workspace declares as its
own name (`package.json` `name`, `pyproject.toml` `[project] name`, `go.mod` `module`, a `.csproj`
`PackageId`, else its file name), as `<path:line>: depends on <package> (declared by <service> at
<path:line>)`; a package no repository of the workspace declares is not listed. A `PackageId`
holding an MSBuild property, such as `$(AssemblyName)`, counts as none, so the file name stands in.
Reading them for this evidence never changes the exit code: one it cannot read, such as an AsyncAPI
document in flow style or a `.csproj` holding a `<!DOCTYPE`, is named as not read, and a
`ProjectReference` that leads out of the workspace is listed as `path-outside-workspace` and never
opened. A `package.json` that the Language or Test command read cannot parse still exits 2, as it
did before. These lines count in the `listed for the team` total.

**The merge rule.** The table it merges into is the map file's, or the old table in `AGENTS.md` until
the first `--write` moves it. Rows are keyed by Service. A value the indexer reads fills an empty
cell. A new repository gets a new row. A row whose folder is gone is kept and reported as
`row-without-folder`, never deleted. In the map-file layout the provenance block records which values
of the Language, Rules file, Test command and Produces cells are the kit's: one it wrote, or one it
found equal to what a source declares. A kit value follows its source. A changed source file holds
the service first ([Several writers](#several-writers)), so its values follow on the write that names
it with `--accept`: when the declaration changed, that write rewrites the value, and when no source
declares it any more, it removes it; an interface a
source declares that the cell lacks is added to Produces, unless the cell holds a team interface of
that name, so the first write after the move, or the first with this kit over a map file an older
kit wrote, can add one beside the team's value. The dry run lists each of these under
`kit values changed`, and a yes approves them with the rest; until a run names a held service with
`--accept`, it lists that service's values under `held` instead. Every other value is the team's,
Owner and Consumes always: it stays, because the team map is the master, and the run reports the
difference as `kept as`. A cell the team clears is handed back: the next write, or for a held
service the next one that accepts it, fills it from its source and records the value as the kit's.

The old layout, the run that moves the table into the map file, and a service with a source the run
could not read keep the rule from before the provenance block: a cell that holds a value keeps it,
and the run reports the difference. The cost in the old layout and the move: a value the indexer
wrote earlier looks like the team's on the next run, so a changed declaration, a version bump,
is reported and not written; the team accepts it by clearing the cell. A value the move kept
because it differed from its source stays the team's on later runs too. A service with a source
the run could not read keeps its kit values as the kit's. If that source was readable when the map
last recorded the service and is not now, or the reverse, the service is held as well. To update its
values, make every source readable, then write with `--accept "<service>"`: the dry run prints no
flag for a service while a source of it is `unread now`. When a document must keep a form the kit
cannot read, a write with that flag records it as unread, and the lookup then says `unknown` for
every member.

## Instruction files another tool wrote

Some tools write a section of their own into `AGENTS.md` and `CLAUDE.md`, creating either file when it
is missing. Set the kit up first. Where such a tool wrote the two files first, move both aside, run
kit-setup, then let the other tool add its section again, to `AGENTS.md` only: the kit's `CLAUDE.md`
imports `AGENTS.md`, and in Claude Code "imported files load together with the CLAUDE.md that imports
them", so a section held by both files is read twice. In a tracked location, keep the other tool's
section out of the parent's `AGENTS.md` and `CLAUDE.md`. Codex "stops adding files once the combined
size reaches the limit defined by `project_doc_max_bytes` (32 KiB by default)", and the kit's rules
already take most of it: the room left for the pointer and the team's own rules is 32,768 bytes less
the size of the scaffolded `AGENTS.md`, and step 5 prints that file's size after every run. Both
quotes come from the pages under [What the hosts load](#what-the-hosts-load), read on 2026-12-01. A
file the scaffold keeps without the kit's sections is listed in its report, and SKILL.md's
"Instruction files without the kit's sections" offers what it lacks.

## What the hosts load

Quoted from each host's documentation as read on 2026-12-01; the second Claude Code bullet was read
again on 2026-12-02. Hosts change, so read the page again before you rely on a quote.

- **Claude Code** ("How Claude remembers your project", <https://code.claude.com/docs/en/memory>):
  "CLAUDE.md and CLAUDE.local.md files in the directory hierarchy above the working directory are
  loaded at launch." and "CLAUDE.md files can import additional files using `@path/to/import`
  syntax." So a session in the workspace folder gets the pointer to the team map through the
  parent's `CLAUDE.md` and its import, and reads the table on demand. A session in a service below
  it loads the parent's `CLAUDE.md` text, while the import, an external one from there, waits for an
  approval: the team block, text in that `CLAUDE.md`, is what carries the pointer to it (step 5).
  Measured on 2026-12-23 (Claude Code 2.1.357): in a terminal, the first session started below such a
  folder asked "Allow external CLAUDE.md file imports?" and, answered No, still got the team block;
  `claude -p` did not ask and did not load the import. No other surface was tried.
  Measured once (2026-12-10), a session started inside a repository listed the parent `CLAUDE.md`
  as loaded and both of its `@` imports as named but not loaded, while a session at the workspace
  root followed them: put a rule meant for sessions inside the repositories inline in the parent
  `CLAUDE.md`, and check it by asking a fresh session in a repository to quote it.
- **Claude Code, same page:** "By default, Claude reads `AGENTS.md` only when you have no
  `CLAUDE.md` in your working directory or above it", and the files that count for that check are "a
  `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` in your working directory or any directory
  above it". Under a parent `CLAUDE.md` a service's own `AGENTS.md` is therefore not read by
  default, which step 3 lists. The page's remedy is step 6's one-line file: "you can still keep it
  as the one file every tool shares by putting an `@AGENTS.md` import in a `CLAUDE.md` next to it."
  It also warns: "Because `CLAUDE.local.md` counts, adding one to keep your own uncommitted
  instructions in a project that relies on `AGENTS.md` stops Claude from reading `AGENTS.md` for
  you." That is step 4's declined path. The page's way out, setting **Project instructions** to
  `claude-md-and-agents-md`, is each person's own: Claude Code "ignores it in project and local
  settings files".
- **Claude Code, same page, on cost and derived content:** "imported files load together with the
  CLAUDE.md that imports them", so the pointer costs context in every session under the workspace
  folder, and the page's target is "under 200 lines per CLAUDE.md file". The table and the overview
  sit in the map file instead, which nothing imports: only the pointer loads, and a session reads
  the map on demand. The page says to keep "facts Claude should hold in every session: build
  commands, conventions, project layout", and also: "The `/doctor` checkup proposes trims for a
  checked-in CLAUDE.md: it cuts content Claude can derive from the codebase, such as directory
  layouts, dependency lists, and architecture overviews, and keeps pitfalls, rationale, and
  conventions that differ from tool defaults." No sentence names a generated map of several
  repositories. The pointer's `Services:` line is derived from the folders, so it is the part such a
  trim would take; the table in the map file still holds every fact, and a block the team deletes is
  written again by the next `--write`. One name per service, and step 5's size check, bound the
  pointer's cost.
- **Claude Code, a service's own skills** ("Extend Claude with skills",
  <https://code.claude.com/docs/en/skills>, read on 2026-12-30): "Skills in a `.claude/skills/`
  directory below where you started don't load at startup. They load the first time Claude reads or
  edits a file in that subdirectory and stay available for the rest of the session." With the sandbox
  on they do not load that way at all. So a session in the workspace folder plans a service's change
  before it has seen that service's skills: name them by path in the brief (the `Skills:` line of the
  brief template's Service section), or load them with `/add-dir <service folder>`.
- **Codex, a service's own skills** ("Build skills", <https://learn.chatgpt.com/docs/build-skills>,
  read on 2026-12-30): "Codex scans `.agents/skills` in every directory from your current working
  directory up to the repository root." It names no folder below the one you start in, and no
  `.claude/skills`; the Claude Code page names no `.agents/skills`. A service that keeps its skills in
  one of the two folders gives the other host their paths.
- **Codex** ("Custom instructions with AGENTS.md",
  <https://learn.chatgpt.com/docs/agent-configuration/agents-md>): "Starting at the project root
  (typically the Git root), Codex walks down to your current working directory." and "If Codex
  cannot find a project root, it only checks the current directory." A service is its own Git root,
  so a Codex session inside it reads that service's `AGENTS.md` and no file of the parent; the page
  says nothing about folders above the project root, and nothing about derived content. So a Codex
  spec author starts inside the tracked location, and a brief for a Codex worker carries its
  service's team-map row and the line that prints the lookup; the row stays because nothing here shows
  that a Codex worker inside a service can run the kit's commands. "Codex skips empty files and stops
  adding files once the combined size reaches the limit defined by `project_doc_max_bytes` (32 KiB by
  default)." is why step 5 refuses an `AGENTS.md` of 32,768 bytes or more: the refusal guards the
  pointer and the team's own rules. In a monorepo Codex reads the top folder's `AGENTS.md` and the
  service folder's together, against that one budget of 32,768 bytes, which two seeded files pass
  ([A monorepo](#a-monorepo) names the remedy; unverified: Codex was not run). Codex reads no `CLAUDE.md`, so the team block never reaches a
  Codex session: [team-project.md](team-project.md), "The team block on Codex", gives its routes.

**The map file loads in neither host by itself.** The quotes above name what each host loads:
CLAUDE.md files and what they import for Claude Code, `AGENTS.md` files for Codex. None names a file
under `.ai/` or one called `team-map.md`, and no file the kit writes or seeds imports
`.ai/team-map.md`: not the pointer, not the `workspace-import` block, not the seeded `CLAUDE.md`. Add
no such import by hand, because it would put the whole table back into every session.
