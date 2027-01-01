# Multi-service specs

A change that reaches more than one service repository gets three extra sections in its design and
four extra fields in each task, and `spec-check` (the drift check) compares them with each other
and with the team map. This page says when they apply and what they hold. A project that is one
repository with no team map sees none of it.

The examples use one invented workspace: the repositories `orders`, `billing`, `shipping` and
`payments`. The change moves contract `C1`, an event that orders produces and that billing and
shipping consume, from v1 to v2. `C2`, an HTTP API that billing produces and shipping consumes,
does not change, and payments is not touched.

| Word | Meaning here |
|---|---|
| workspace | the parent folder that holds a team's service repositories; never a worker's sandbox |
| tracked location | the one git repository that holds the team map and the specs: the workspace folder itself, or a specs repository directly inside it |
| service | one repository directly inside the workspace, or one service folder of a monorepo, named as its team-map row names it; the specs repository is not a service |
| contract | an interface between services as one spec uses it, with an id and a version |
| stream | a group of tasks that one session runs |

## When the sections apply

The team map is the table of the `team-map` block in `.ai/team-map.md`, the map file of the
workspace folder or of a specs repository directly inside it (next section). The `AGENTS.md` beside
it holds a pointer, which a session loads: a `## Team map` heading, the spec location, the service
names and a sentence that says where the table is. The table is not loaded, so before you classify a
task under the workspace, print the whole table with the lookup:

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-map --workspace "<absolute workspace folder>"
```

Print every row, not only the rows of the services the task's files lie in: the services that
consume a contract the change changes are named in other services' Produces and Consumes cells. With
no pointer loaded (no `CLAUDE.md` imports the tracked `AGENTS.md`), run the same command on the
parent folder of the repositories. Exit 0 prints the table, names the file it read and then gives
each printed service's freshness (below), whatever that freshness is. With `--service <service>` it
prints that service's row and freshness only, and exit 1 means the map has no such service; when a
second line says that this copy of the map is behind the team's, pull the team project and ask again
before you add a row. Exit 2 means it found no map or could not read it. No map
(`no team-map block in`): go on as **Without a team map** below says. A map it could not read: stop
before the design and report its line, and draw no graph from guesses. Exit 1 and exit 2 print no
freshness. A workspace set up before the map file existed still holds the table in its `AGENTS.md`,
and the lookup reads it there until the next `--write` moves it; when that file is loaded, the table
is in your context already, so use it from there.

**Freshness** says whether the source files the kit reads to fill a row have changed since the
last `service-index` with `--write`: by content for each file whose content can change a value,
and for a `package.json` and the service's root `AGENTS.md` and `README.md` only by the parts the
kit reads from them; by presence for a file the kit counts by its name, a `tsconfig.json` only
where a `package.json` sits beside it. The kit looks at two copies of the service. *Your clone* is
the files on your disk, with the branch and the edits they hold now. The *shared branch* is the
branch that the remote named `origin` calls its default, such as `origin/main`, as this machine last
fetched it; the kit reads it through git, fetches nothing and changes nothing. Below the `read from`
line comes one `freshness <service>:` line per printed service, in the order of its first row and
once however many rows name it, then one sentence on what freshness cannot see. Each line says which
copy differs from the map; a line that names no shared branch speaks of your clone alone, as for a
service folder of a monorepo or a service with no remote named `origin`. kit-setup's workspace
mode (`references/workspace-mode.md` in the `kit-setup` skill, "5. Write the map file and the pointer") shows the
lines whole. What to do at each:

- `unchanged, also on origin/main (last fetched: <day>)`: both copies match the map. Their source
  files are the ones the last write listed, and each file whose content can change a value (an
  OpenAPI document, a `.proto` file, a `package.json`, the root `AGENTS.md`, `README.md` or
  `Makefile`) still has the digest that write recorded, which for a `package.json` and the root
  `AGENTS.md` and `README.md` is a digest of the parts the kit reads; a file counted by its name,
  such as `pyproject.toml`, a `.csproj`, `go.mod`, an AsyncAPI document or a GraphQL schema, is
  compared by its presence only. As the sentence says, an edit of those three files outside the
  parts the kit reads, and a change anywhere else in the service, its code included, also read as
  unchanged. Rely on the row as of the printed day.
- `unchanged in your clone; shared branch not known`, then why: only your clone was compared, and it
  matches the map. Rely on the row only as far as your clone is up to date.
- `only your clone differs`, then its files: the shared branch matches the map; your clone holds an
  edit, another branch or an older commit. Rely on the row as of the printed day, and write nothing.
- `only the shared branch differs`, then that branch's files: they differ from the map, and your
  clone's do not. Before you rely on the row, fetch and look again (below).
- `changed since read`, then the files. With the shared branch named after them (`on origin/main`),
  both copies differ and the files are that branch's: before you rely on the row, fetch and look
  again (below). Without it, or with `shared branch not known`, the files are your clone's: read
  them there before you rely on the row.
- `unknown`, then the reason the kit could not compare: the table is still in `AGENTS.md`, the old
  layout, which records nothing to compare; the map file holds no provenance block yet, until the
  next write the team lead approves; the block cannot be read, at the line it names: if
  `service-index` stops on it too, repair it there by hand (deleting the block is the last way, and
  costs each service not cloned here its record), and if not, a write with `--accept <service>`
  replaces the line where that service is cloned, and else you repair it by hand; no
  service repository directly inside the workspace has the row's exact name (the line reads
  `no service repository directly inside the workspace is named <service>`: no such folder, a folder
  that is no git repository, the specs repository, a child link, or a name in another form such as
  another case); the block has no entry for the service; the last write could not read one of the
  service's files or folders; a folder of the service cannot be listed now; a file the kit read
  cannot be read now; or the service has no source file to compare.

Each file comes with `(edited)`, `(appeared)` or `(gone)`, and after `could not read:` comes each
file or folder that the last write could not read or that cannot be listed or read now. The day
reads `day not known` where git has no record of a fetch, as in a new clone. When the day is old or
`day not known` and the plan rests on that row, ask the person to fetch first, with both commands of
"Fetch and look again" below: after the team has moved or renamed its default branch on the host, the
fetch alone leaves the old branch in the line, `unchanged, also on` it included, until
`git remote set-head origin --auto` has run. When the reason after `shared branch not known` names git
commands, they make the branch known: ask before you run them too.

A file that differs is one the kit read to fill the row; a value need not have changed. Every edit
of an OpenAPI document, a `.proto` file or the root `Makefile` that changes more than its line
endings (a CRLF reads as LF) is a difference, and so is an edit of the command on the first
`Test command:` line that gives one, or of a section whose heading holds `Routes`, in the root
`AGENTS.md` or `README.md`, or of what the kit reads from a `package.json`: whether it parses as a
JSON object, whether it declares `typescript` in `dependencies` or `devDependencies` and, in the
root one, its `scripts.test`; so is a root `README.md` left with a code block that never closes or
with bytes that are not UTF-8 text, while a root `AGENTS.md` left so in your clone gives no verdict:
the lookup, the workspace scan and `service-index` stop with exit 2 at its line. A row added to a
Routes table or a changed `scripts.test` string is a difference though no value changes. A Routes
section runs to the next heading of its level or above, so a line added at its end, even the blank
line above a new heading placed directly below it, is one too. A prose-only edit of the service's
root `AGENTS.md` or `README.md`, outside the first `Test command:` line that gives one and its
Routes sections, is none, and neither is a dependency's new version in a `package.json`.

An edit in your own clone reads `only your clone differs` and needs no write. Once it is on the
shared branch and fetched, a clone without it reads `only the shared branch differs`, and a clone
with it reads `changed since read`, until the map is written from a clone that stands on that
branch. Where the line names no shared branch, or says it is not known, the edit reads
`changed since read` at once.

**Fetch and look again.** At `only the shared branch differs`, and at `changed since read` with a
branch named, a colleague may have updated the row already, and your copy of the team project may lack
that. So the line first says to pull the team project, and then prints two commands for the service's
folder: `git fetch origin`, then `git remote set-head origin --auto`. Name all three and ask the person;
run them only on a yes, because they use the network and write in the team project and in the service's
`.git` folder. Then run the lookup again. When it now says that the shared branch matches the map, rely
on the row. When the line stays, read the named files on that branch, not on the disk: in the service's
folder, `git show 'origin/main:./<file>'`, with the branch the line names and the file without the
service's name in front; a name printed with a `?` is not the real one, which
`git -c core.quotePath=false ls-tree -r --name-only origin/main` prints. Then tell the
person and offer the update (kit-setup's workspace
mode, `references/workspace-mode.md` in the `kit-setup` skill, "When a service changes"), written only from a
clone that stands on the named branch: the service's `git status --ignored` shows that branch, up to
date, no sparse checkout, no edit and no untracked or ignored source file.

- At `only the shared branch differs`, a write from this clone changes nothing: its files are the old
  ones. When it stands on the named branch (`your clone, on main`), pull there first, on the
  person's yes; the line then reads `changed since read`, and your clone stands on the branch. When
  it stands on another branch, pull nothing, since that would merge the named branch into the
  person's own: ask whether to switch to the named branch first, or leave the write to a clone that
  stands on it. A file marked `(gone)` that your clone still holds after the pull is one git ignores
  there: the write must come from a clone without it.
- At `changed since read`, write with `--accept "<service>"` when your clone stands on the branch and
  is checked out whole. In a clone on another branch, in a sparse checkout, or with commits or edits
  of its own, never write with `--accept`, because that records what your clone holds as the team's map.
- In a fork, or in a team that works on another branch than the one the line names, a difference can
  stay though the row is right, and `matches the map` says nothing about the team's branch: read the
  files on the team's own branch, and write nothing because of the line.

The dry run of `service-index` judges your clone alone. At `changed since read`, and at
`only your clone differs`, it lists the service under
`held, your clone differs from the last write's`, with each value that accepting it would change, or
`no value differs`; at `only the shared branch differs` it holds nothing. A write without
`--accept "<service>"` keeps the row as it is. When the line names no shared branch, or says it is
not known, and a value differs, tell the person and offer the update as well.

Decide from the table and from where the task's files to modify lie:

| Team map | The task's files lie in | Result |
|---|---|---|
| found | two or more services | the sections apply |
| found | one service, and the change changes a contract that another service consumes | the sections apply |
| found | one service, in every other case: no contract changes, or the changed contract has no consumer in another service | the sections do not apply, and no spec document carries them |
| none | one repository | nothing on this page applies |
| none, and an instruction file of the team describes the services | two or more git repositories | that description stands in for the team map (below) |
| none, and nothing describes them | two or more git repositories | stop before the design and report the missing team map |

**With a team map**, the presented classification gains one line, shown here in general and for
the example change. It adds no score: it does not change the size.

```text
Services touched: N (<names>); parties to changed contracts: <names or none>; multi-service sections apply
Services touched: 3 (orders, billing, shipping); parties to changed contracts: billing, shipping; multi-service sections apply
```

- **Services touched:** the repositories, or in a monorepo the service folders, that hold the task's
  files to modify.
- **Parties to changed contracts:** the other services that produce or consume a contract this
  change changes, which is every party except the service that changes it. Read them from the
  team map's Produces and Consumes cells.
- When the sections do not apply, the line ends `multi-service sections do not apply`.

**Without a team map**, a change whose files lie in one repository gets nothing from this page:
the classification keeps its three lines, no document gains a section, and plan-critic skips its
multi-service step. A change whose files lie in two or more git repositories needs to know the
services. Run the lookup on their parent folder: it looks in the `.ai/team-map.md` and then the
`AGENTS.md` of that folder and of each repository in it. If it prints a table, the rules above
apply. If it finds none, it exits 2; then look at what the team has already written before you ask
for anything: the instruction files you have loaded, and the `AGENTS.md` and `CLAUDE.md` of the
parent folder and of its repositories, which a session started inside one service may not have
loaded.

- **The team describes its services in an instruction file** (a table, a list or prose, in an
  `AGENTS.md` or a `CLAUDE.md`, that names the repositories and says who owns them, what they offer
  or who calls whom). That is the team's knowledge, not a guess: take it for the team map in the
  decisions above, name the file and the lines you read, and ask only for what the change needs and
  they do not say. Offer once to keep it as the kit's team map, which the checks can read:
  kit-setup's workspace mode proposes the rows from the repositories and from that description, so
  nobody types again what the team has written. On a no, go on to the design from the description.
  `spec-check` then exits 2, could not measure: report it as "not run: the team keeps no kit team
  map", never as clean, and do not ask for the map again in this spec. Where a later step prints or
  copies a row of the team map, as a brief for one service does, write that row from the description
  and name its file and lines. The repository that holds the description takes the place of the
  tracked location, so the spec goes into its `.specs/`; when that repository is one of the services,
  or no repository holds the description, as with an `AGENTS.md` in a plain parent folder, ask where
  the spec should live before you write one.
- **Nothing describes them:** stop before the design, report that the team map is missing (kit-setup's
  workspace mode writes it), and draw no graph from guesses.

## The workspace, the team map and the hosts

The team map is one marked block of the map file, `.ai/team-map.md` in the tracked location, shown
below as it sits there. kit-setup's workspace mode writes it, and below it the workspace overview
and the provenance block, which records which values in the table are the kit's and each service's
source files (a `tsconfig.json` only beside a `package.json`), with a digest of each file whose
content can change a value (for a `package.json` and the root `AGENTS.md` and `README.md`, of the
parts the kit reads). A later write keeps
each value the team put in a cell, though one that equals what
its source declares becomes the kit's; a value of the kit's follows its source, and a cell the team
clears is filled again. In the old layout, on the write that moves the table into the map file, and
for a service with a source the write could not read, the write keeps every value in the table and
only fills an empty cell. A service whose source files read differently from what the map last
recorded is held, before any of these rules: its row stays as it is until a write names it with
`--accept`. Workspace mode also puts a pointer into the tracked
location's `AGENTS.md`: a block with the same id and the same heading, the `Spec location` line, a
`Services:` line and one sentence, and no table. The languages and commands below are only examples.

```markdown
<!-- lemmi-ai-kit:begin team-map (service-index writes this block and keeps every value the team wrote) -->
## Team map

Spec location: the workspace folder, `.specs/`

| Service | Owner | Language | Rules file | Test command | Produces | Consumes | Clone URL |
|---|---|---|---|---|---|---|---|
| orders | team-orders | Python | orders/AGENTS.md | `uv run pytest` | orders-events@v1 | - | https://git.example.com/shop/orders.git |
| billing | - | C# | billing/AGENTS.md | `dotnet test` | billing-api@v1 | orders-events@v1 | https://git.example.com/shop/billing.git |
| shipping | team-shipping | Go | shipping/AGENTS.md | `go test ./...` | - | orders-events@v1, billing-api@v1 | https://git.example.com/shop/shipping.git |
| payments | team-payments | Python | payments/AGENTS.md | `uv run pytest` | payments-api@v1 | - | - |
<!-- lemmi-ai-kit:end team-map -->
```

- **One row per service, eight fields:** Service (the repository's folder name, spelled exactly, or
  in a monorepo the service folder's path, `apps/web`), Owner, Language, Rules file (a path that
  starts with that folder), Test command, Produces and Consumes (interface names, each with
  `@<version>`), and Clone URL (where a new member clones the service from). A map an older kit
  wrote has no Clone URL column until the next write adds it. Several values in one cell are
  separated by a comma and a space (the checks ignore spaces around the comma), and an empty cell
  is `-`.
- **One block.** The checks look for exactly one `team-map` block with a table, between its two
  marker lines: in the workspace folder first and then in each repository directly inside it, they
  read `.ai/team-map.md` and then `AGENTS.md`. A block in a map file is the team map. A block in an
  `AGENTS.md` that holds a table is a team map written before the map file existed, read the same
  until the next `--write` moves it. A block in an `AGENTS.md` that holds no table is the pointer,
  valid only beside a map file in the same folder. A pointer beside its map file is not a second
  copy, and neither is an old table beside a map file that holds every row of it with every
  non-empty cell unchanged, which is a move that stopped halfway: the checks read the fuller copy,
  the map file's when both hold the same. None, a pointer with no map file, two map files, two
  tables, any other pair of a map file and a table, or a marker without its pair is "could not
  measure", and the line names each file.
- **Three layouts.** Either the workspace folder is itself a git repository, one that ignores the
  service folders: the team map sits in its `.ai/team-map.md`, its `AGENTS.md` holds the pointer, its
  `CLAUDE.md` imports `@AGENTS.md`, and specs live in `.specs/`. Or the team keeps a specs repository
  directly inside the workspace (say `specs`): the team map sits in `specs/.ai/team-map.md`,
  `specs/AGENTS.md` holds the pointer, the workspace folder's `CLAUDE.md` imports
  `@specs/AGENTS.md`, the block's Spec location line names that repository, and specs live in
  `specs/.specs/`. The specs repository is not a service: it has no row, and the checks skip it.
  Or one repository, a monorepo, holds the services as folders: its own `.ai/team-map.md`,
  `AGENTS.md`, `CLAUDE.md` and `.specs/` play the same parts, and each service folder has a row
  (kit-setup's workspace mode, `references/workspace-mode.md` in the `kit-setup` skill, "A monorepo").
- **Kept true by the check.** Every `spec-check` run compares the team map with the git
  repositories directly inside the workspace, or with a monorepo's service folders, in both
  directions: a repository with no row is
  `repo-unmapped`, and a row that names no service repository directly inside the workspace is
  `row-without-folder`. Each is a Blocker when the change touches that service (it is on the
  spec's service dependency graph) and a Major otherwise. A run that names no spec has no change
  to read, so there each is a Major.

How each host loads these files, quoted from its documentation as read on 2026-11-30. Hosts
change, so read the page again before you rely on a quote.

- **Claude Code** ("How Claude remembers your project", <https://code.claude.com/docs/en/memory>):
  "CLAUDE.md and CLAUDE.local.md files in the directory hierarchy above the working directory are
  loaded at launch." and "CLAUDE.md files can import additional files using `@path/to/import`
  syntax." So a session started in the workspace folder gets the pointer through the workspace
  `CLAUDE.md` and its import. A session started in a service below it loads that `CLAUDE.md` too,
  but its import is external there, so it loads only after the person approves it. The same page,
  read again on 2026-12-21: "An import in a project-level memory file is external when its path
  resolves outside your working directory" and "If you decline, the imports stay disabled and the
  dialog doesn't appear again"; the page names that approval dialog only for an interactive
  terminal session. So `service-index` with `--write` also writes the pointer's lines as text into
  that `CLAUDE.md`, in the kit's marked block `team-block`, and a service session gets the
  `## Team map` heading from there. The old layout (`--in-agents-md`) writes no such block. The
  import and the block cost context in every such session ("imported files load together with the
  CLAUDE.md that imports them"), so keep that `AGENTS.md` short: it holds the pointer and not the
  table, which sits in the map file that no file imports and is read on demand.
- **Claude Code, same page:** "By default, Claude reads `AGENTS.md` only when you have no
  `CLAUDE.md` in your working directory or above it." Under a workspace `CLAUDE.md`, a service's
  own `AGENTS.md` is therefore not read by default. The page's remedy: "you can still keep it as
  the one file every tool shares by putting an `@AGENTS.md` import in a `CLAUDE.md` next to it."
  So each service keeps a one-line `CLAUDE.md` that holds `@AGENTS.md`.
- **Codex** ("Custom instructions with AGENTS.md",
  <https://developers.openai.com/codex/guides/agents-md>, which redirected to
  `learn.chatgpt.com/docs/agent-configuration/agents-md` that day): "Starting at the project root
  (typically the Git root), Codex walks down to your current working directory." A service
  repository is its own Git root, so the walk starts inside the service, and the page says nothing
  about folders above the project root. So a Codex spec author starts in the tracked location, and
  a brief for a Codex worker inside a service carries that service's team-map row whole, and the
  line that prints the lookup beside it: nothing here shows that such a worker can run the kit's
  commands, so the row is never left out.

## Where the spec lives and when it is committed

- **Once, in the tracked location:** `<tracked location>/.specs/<slug>/`, the spec location the
  team map names, written from the templates in that location's `.ai/templates/`. No service
  repository holds a copy.
- **Tracked by git, checked before the first document,** when the tracked location's `AGENTS.md`
  records no `Shipped specs:` line, or records `commit with the code` or `delete`.
  `git -C "<absolute tracked location>" rev-parse --show-toplevel` must print that folder, and
  `git -C "<absolute tracked location>" check-ignore -q .specs/probe` must exit 1: exit 0 means
  the repository ignores `.specs/`. If either check fails, stop, write no document, and report
  that the spec would be a single untracked copy, naming the location; the one exception is
  `delete` with the second check at exit 0. Under `keep untracked`, or `delete` in a repository
  that ignores `.specs/`, an untracked spec is the team's choice: write it there, and say that it
  is a single uncommitted copy that no commit will hold, naming the location. Under
  `separate specs repository`, the team's own mechanics decide, in the repository its next line
  names.
- **Committed once, before development starts,** unless the team keeps it untracked (the bullet
  above); under `commit with the code` and `delete` it is still committed here, once, and the
  label decides only what cleanup does once the work ships. The spec stays uncommitted while its
  documents are written and approved. When all of them are approved (requirements, design, tasks
  and the verification plan) and the user asks for the commit, the whole folder goes into one
  commit in the tracked location, and development starts only after it. The skill's usual
  timing, the spec committed together with the implementing code, cannot hold here: the code
  lands in other repositories, and a worker's brief names a committed spec revision. The risk that
  timing guards against cannot arise either: no service code lives in the tracked location, and
  the overview's Documents table, whose Approval column carries the approval events, says what the
  spec is. The cost: until that commit the spec is a single uncommitted copy.
- **Afterwards** a change to the spec is a new commit. Anything else kept under the same
  `.specs/`, such as an initiative's `topology.md`, follows the same timing.

### A team project's specs

A team project is the tracked location once the team shares it as a git repository that every
member clones. It has one of three layouts. In the parent layout the workspace folder is the team
project, and the services are repositories inside it. In the specs layout a specs repository inside
the workspace is the team project. In the monorepo layout one repository holds the services as
folders, and that repository is the team project.

Every spec started in a team project lives in the team project's `.specs/<slug>/`, the spec
location every session there reads. That holds for a spec whose code lands in one service too, not
only for a multi-service spec. When it is committed depends on the layout:

- **Parent and specs layouts: once all its documents are approved.** A one-service spec is committed
  as a multi-service spec is (above): in one commit in the team project, once every document is
  approved and the person asks. The skill's default, the spec committed with its implementing code,
  cannot hold here, because that code lands in the service's own repository.
- **Monorepo layout: with the implementing code.** The code lands in the team project itself, so
  the skill's default applies: the spec is committed together with the code it specifies, or after
  it. A multi-service spec that streams will build is the exception: commit it on the working branch
  once its documents are approved and the person asks, before the briefs are cut, so that each brief
  names a commit that holds it.
- **A `Shipped specs:` line the team records wins over both.** When the team project's `AGENTS.md`
  holds one below its `### Project rules` heading, that choice decides where the spec is kept and
  when it is committed (`references/spec-folder.md` in the `plan-critic` skill, "Shipped specs: the team's choice" lists the
  labels). Under `keep untracked`, for example, the spec is written in the same folder, even one
  git ignores, and never committed (the "Tracked by git" bullet above).

In the reply that presents the spec's first document, say which of these rules applies, so the person
knows when the spec will be committed.

## The three sections of `design.md`

A multi-service spec always has a `design.md`: a Medium spec splits it out of `spec.md` at any
length. It carries three level-2 sections under exactly these headings:
`## Service dependency graph`, `## Contract table` and `## Cross-service flows`. The tables are the
master. Each diagram is a view, and the check holds it to the tables. In these tables an empty
cell is `-`, and no two rows share their key (`duplicate-id`).

### Service dependency graph

A Services table and one Mermaid `flowchart` block:

| Service | Role | Wave |
|---|---|---|
| orders | touched | 1 |
| billing | touched | 2 |
| shipping | touched | 2 |

```mermaid
flowchart LR
  orders -->|C1 v2| billing
  orders -->|C1 v2| shipping
  billing -.->|C2 v1| shipping
```

- **Nodes:** the touched services and the parties to changed contracts, and no others (payments
  has no row). One node per repository. The table and the flowchart list the same services
  (`graph-table-mismatch`), and every node has a team-map row (`node-unmapped`).
- **Role** is your declaration: `touched` when a task modifies files in the service, `party` when
  its only task is a verification task. The check reads Role in one place: a node declared `party`
  must produce or consume a changed contract (`node-not-party`). It compares Role with nothing
  else. Whatever its Role, every node needs a task (`node-without-task`), and every task's
  repository is a node (`task-repo-not-node`).
- **Wave** is a positive integer, the build-and-deploy wave, one per node. No node consumes a
  changed contract whose producer sits in a later wave (`wave-order`). Removing an old contract
  version is a migration step in the contract table, not a wave.
- **Edges:** one per producer-consumer pair of each contract row whose two ends are nodes. An edge
  points from the producer to the consumer. Drawn the other way it joins no pair
  (`edge-not-contract`), and the pair it meant stays `contract-not-drawn`. A changed contract
  needs both ends of every pair as nodes: a producer or consumer that is no node is
  `contract-not-drawn` at the contract's row, such as `C1 (consumer ledger is no node of the
  graph)`, so add it as a `party` node with its verification task.
- **Line and label:** solid (`-->`) when this change changes the contract, dotted (`-.->`) when it
  does not (`edge-style`). The label is the contract id, then at most one version, and nothing
  else: `C1` or `C1 v2`. Any other label is `edge-not-contract`.

### Contract table

One row for each contract this change changes, and for each unchanged contract that joins two
nodes (C2 here):

| Id | Kind | Producer | Consumers | Version from | Version to | Backward compatible | Migration steps | Contract test |
|---|---|---|---|---|---|---|---|---|
| C1 | event | orders | billing, shipping | v1 | v2 | no | expand: orders; migrate: billing, shipping; contract: orders | consumer-driven test at orders/tests/contracts/c1/ (published by S1); written by billing, shipping; run by orders |
| C2 | HTTP API | billing | shipping | v1 | v1 | yes | - | provider test at billing/tests/contracts/c2/; written by shipping; run by billing |

- **Id:** a letter, then letters, digits or hyphens, and no dot. Keep it short or lower-case
  (`C1`, `orders-events`), and reuse the team map's interface name where you can: a dotted or
  PascalCase id can be read as a code symbol in a flow document. Ids belong to this spec, and no
  check compares them with the team map's names.
- **Kind:** free text that says what the interface is, such as `event` or `HTTP API`; never empty.
- **Producer and Consumers:** service names. Consumers are separated by commas, and one this
  change adds is written `payments (new)`, which marks a new edge.
- **Versions:** `v<digits>` with optional `.<digits>` parts, such as `v2` or `v2.1`. Version from
  is `none` for a contract this change adds, and Version to is `removed` for one it removes. A
  contract is **changed** when its two versions differ.
- **Backward compatible:** `yes` or `no`. With `no`, Migration steps reads
  `expand: <services>; migrate: <services>; contract: <services>`, in that order, each step naming
  the services it deploys (`no-migration-steps`): expand adds the new version beside the old one,
  migrate moves the consumers, and contract removes the old version. Otherwise it is `-`.
- **Contract test,** filled on every row:
  `<what> at <path>; written by <services>; run by <service>`. A path holds no space. For tests in
  two folders write both, with a comma between them (`at <path>, <path>`): each is read, and
  whether the folder is there is not checked. Put `(published by <stream>)` after the last path when
  the contract-first stream will create the test or mock, naming a row of `tasks.md`'s Streams table: once `tasks.md` exists, a stream that is no row
  there makes the run "could not measure", naming the contract's row and the stream. Write
  `none: <reason>` when no test is possible. A changed contract with no test, no mock and no reason
  is `no-contract-test`.
- **A draft another team builds against.** When your approved spec changes a contract draft that has
  left the team, send it to those readers ahead of their build, listing the routes it replaces. The
  consumer's merge is gated by a contract test against the actual producer, not against a fake of
  the draft. In one case the note was never sent: all 8 calls of the consumer's adapter mismatched the
  built routes, and its 100 backend tests had run only against a fake of the old draft.

### Cross-service flows

One `### Flow: <name>` heading for each flow the change touches. Under it come a `**Before**` line
and a Mermaid `sequenceDiagram` block, then an `**After**` line and a second block. A flow the
change creates has the line `**Before:** none (new flow)` in place of its Before block, and a flow
it removes has `**After:** none (removed flow)` in place of its After block. This is the After
block of the flow `order placed`; its Before block differs only in `C1 v1`.

```mermaid
sequenceDiagram
  participant customer
  participant orders
  participant billing
  participant shipping
  customer->>orders: place order
  orders->>billing: C1 v2 OrderPlaced
  orders->>shipping: C1 v2 OrderPlaced
  shipping->>billing: C2 v1 GetInvoice
```

- **A message between two services** starts its label with the contract id, then an optional
  version, then free text. With no contract id, or an unknown one, it is
  `message-without-contract`. A message from a service to itself is not between two services.
- **Every changed contract** labels a message in at least one After block, except a contract
  this change removes (Version to `removed`): no After block can carry it, so it labels a message
  in at least one Before block (`contract-not-in-flows`). An unchanged contract need not appear in
  any flow.
- **A participant is a service** when its id or its alias text equals a team-map Service:
  `participant billing as Billing Service` and `participant B as billing` are both billing. Any
  other participant, such as customer, carries no contract rule, and the check's output names it.
- **In a flow document** (the flow-mapping skill) a hop into another repository is written by
  contract id, never as a code symbol of that repository: `contract: C1 v2 -> billing`. In that
  document's own diagram the hop's label is the id and version only (`C1 v2`).

### The Mermaid the check reads

Under the three headings `spec-check` reads three kinds of Mermaid block: the graph's one
flowchart and each flow's Before and After blocks, and only the lines below. Any other Mermaid
block under those headings, and any other line, makes the run "could not measure" and names the
file and line, because a diagram the check does not read could hold an edge or a message it
would miss. Whitespace around an arrow and its label is ignored. In this table a pipe is
written `\|`, as a table cell needs; in a diagram write a plain `|`, as the examples above do.

| Block | Accepted lines | Not accepted |
|---|---|---|
| `flowchart` or `graph`, any direction | node lines `id` and `id[text]`, where the text is the service name when the id cannot spell it; edges `A -->\|label\| B` (solid) and `A -.->\|label\| B` (dotted); `subgraph ...` and `end` (grouping is ignored, so waves may be drawn as subgraphs); `classDef`, `class`, `style` and `linkStyle` (ignored); `%%` comments | an edge with no label; a chain such as `A -->\|C1\| B -->\|C2\| C`; `&` lists; other arrows (`==>`, `---`, `-- text -->`); `click` and `href`; `id@{ ... }` metadata |
| `sequenceDiagram` | `participant X`, `participant X as Y`, `actor X`, `actor X as Y`; messages `A<arrow>B: label` with the arrows `->>`, `-->>`, `->`, `-->`, `-x`, `--x`, `-)` and `--)`, each optionally followed by `+` or `-`; `Note ... : text`; `activate`, `deactivate`, `autonumber`; `loop`, `alt`, `else`, `opt`, `par`, `and`, `critical`, `option`, `break`, `rect` and `end` (grouping is ignored); `%%` comments | `box`, `create`, `destroy`, and every line not listed here |

## Task fields and plan tables in `tasks.md`

The task template does not change. In a multi-service `tasks.md` every task block gains four
bullets below the template's own fields. Several values in one field are separated by a comma and
a space, as in the design's tables, but the empty token here is `none` (in Contracts, Predecessors
and Waits for).

```markdown
- **Repository:** billing
- **Write scope:** billing/src/invoices/, billing/tests/invoices/, billing/.scratch/S3/ (scratch)
- **Contracts:** produces C2@v1; consumes C1@v2; changes none
- **Stream:** S3
```

- **Repository:** exactly one service. Every node has a task; a consumer that needs no code
  change gets a verification task.
- **Write scope:** the paths the task's session may write, each starting with the repository's
  folder, one of them a scratch folder marked `(scratch)`.
- **Contracts:** what the task produces and consumes, each as `<id>@<version>`, and after
  `changes` the ids of the contracts whose definition it changes. A consumer that only moves to a
  new version changes none.
- **Stream:** the one stream the task belongs to.

`tasks.md` also gains two sections, shown here as a plan in flight: S1 is done and the pull
requests are open. `## Streams`, one row per stream:

| Stream | Owner session | State | Predecessors |
|---|---|---|---|
| S1 | session-contract | done | none |
| S2 | session-orders | not started | S1 |
| S3 | session-billing | not started | S1 |
| S4 | session-shipping | not started | S1 |

`## Merge and deploy order`, one row per step:

| Step | Pull request | Repository | Stream | Contract action | Waits for |
|---|---|---|---|---|---|
| 1 | orders#40 | orders | S1 | none | none |
| 2 | orders#41 | orders | S2 | add C1@v2 | orders#40 |
| 3 | billing#17 | billing | S3 | move C1@v2 | orders#41 |
| 4 | shipping#23 | shipping | S4 | move C1@v2 | orders#41 |
| 5 | orders#42 | orders | S2 | remove C1@v1 | billing#17, shipping#23 |

- **A stream** is the tasks whose Stream field names it. Its repositories, write paths and
  contracts are computed from those tasks and never restated. It has one owner session and a
  State of `not started`, `running` or `done`.
- **The contract-first stream** (S1) is a stream of its own with no predecessor. It agrees the new
  version of a changed contract and publishes its contract test or mock; a consumer-driven test is
  written by the consumers and run by the producer. For a contract whose Contract test says
  `(published by S1)`, every other stream that produces or consumes it has S1 as a predecessor,
  directly or through others (`contract-first-order`).
- **Side by side:** two streams run side by side when neither is a predecessor of the other,
  directly or through others (S2, S3 and S4 here). Such streams share no write path, a path inside
  another one included (`shared-write-path`), and never both change one contract
  (`shared-contract-change`). Tasks that would do either go into one stream, or into streams
  ordered by Predecessors, and the plan says which.
- **Predecessors and Waits for are separate.** Predecessors gate when a stream's session starts.
  Waits for gates when a step's pull request merges, and names pull requests by their Pull request
  value (`<repository>#<n>`), or `none`. Before a pull request exists, write a planned id
  `<repository>#<token>`, unique in the table, and correct it in a new spec commit when the real
  number exists. S3 starts once S1 is done; its pull request merges only after `orders#41`. A pull
  request this table lacks makes the run "could not measure", which is how a typing error shows. One
  that another spec merges is marked, `payments#9 (outside)`: the run prints it as declared, not
  checked, so name it among the merging phase's entry criteria too, where a person looks. The mark on
  a pull request of this table stops the run.
- **Merged is not live.** Services that release on days of their own can reach users in another order
  than the one they merged in. Where a step needs another one to be running first, say so in a note
  below the table: `<pull request> is released only once <pull request> has been seen live`, with who
  looks and where.
- **Step** is a positive integer and the table's key: no two rows share one (`duplicate-id`).
  **Contract action** is `add <id>@<version>`, `move <id>@<version>`, `remove <id>@<version>` or
  `none`. A `move` waits, directly or through other steps, for the `add` of that version, and a
  `remove` waits for every `move` (`merge-before-producer`).
- **One pull request may take several rows,** one Contract action each. It merges once: it waits
  for every pull request any of its rows names, and its own rows count as waited for. So a pull
  request that carries the `add` and a `move` of one contract, or a `move` and the `remove`, is
  in order, where the same two steps on two pull requests must be joined by Waits for.
- **A monorepo is one repository:** name its pull requests by it (`shop#12`), not by a service folder;
  the Repository cell still holds the service's name from the team map (`apps/web`). When the rows that
  add and move a contract are in one pull request, neither names that pull request in Waits for (`none`
  when it waits for no other): a row that waits for its own pull request is a cycle.
- **A cycle has no safe order.** When changed contracts form a producer-to-consumer cycle that
  holds an incompatible change, the run on the design reports it as a Blocker naming its
  contracts (`contract-cycle`). Stop at the design gate and write no `tasks.md` until the design
  breaks the cycle: no stream order exists, and a `tasks.md` without its Streams and Merge and
  deploy order sections makes the run "could not measure", which hides the cycle.
- **Size:** the plan stays inside the template's 15 tasks and 4 phases. One that cannot is split
  at the tasks gate.

## The graph's decisions at the design gate

For a multi-service spec only. Before you ask for approval of the design (at the Medium STOP too),
read the contract table and list every decision it exposes, each with two or more options. Only a
contract this change changes can be one:

- **Many consumers:** its Consumers cell names two or more services. Two is a starting threshold,
  not a calibrated one.
- **Not backward compatible:** its Backward compatible cell says `no`.
- **A new edge:** one of its consumers is written `<service> (new)`.

In the example, C1 exposes two decisions: it has two consumers, and its v2 is not backward
compatible. C2 exposes none, because it does not change. When none of the three holds for any
changed contract, add no list.

The list is the overview's Key decisions: each decision becomes a D row, one line that names the
contract and its options, whose Detail cell links the contract table, whose Gate is `design` (`spec`
at the Medium STOP) and whose Approval cell stays empty until the design is approved
([overview-and-changes.md](overview-and-changes.md#the-seven-sections)). In a Large spec a decision
of this list that is one of the at most three big ones is asked by itself first, and the yes to the
design does not cover it (SKILL.md, Stage Approval Protocol). In the example, each of
C1's decisions is a row of its own.

## Running `spec-check`

plan-critic runs it on the design and again on the tasks (its Step 2.8). Run it yourself after any
change to a table or a diagram, and once more when the spec closes: a repository that was added or
renamed while you built changes neither and shows only then. A team that keeps an accepted-findings file
adds `--baseline` to the first command, as plan-critic does, or each finding it accepted comes back as new.
Every path is absolute, because the command runs from the plugin's folder. The last two lines are the kit's
other checks, which in a workspace need `--project`.

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit spec-check --workspace "<absolute workspace folder>" --spec "<absolute spec folder>"
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit spec-check --workspace "<absolute workspace folder>" --spec "<absolute spec folder>" --flows "<absolute flow document>"
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit spec-check --workspace "<absolute workspace folder>"
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint --project "<absolute project root>"
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit audit-skills --project "<absolute project root>"
```

- **With `--spec`** it compares the team map, `design.md`, `tasks.md` and every brief under
  `<spec>/briefs/` that has a `## Service` section. Before `tasks.md` exists it says so and leaves
  out the task, stream and merge-order checks. A brief whose Repository is no graph node or has no
  team-map row is `brief-service-unknown`, and a brief that resolves outside the workspace is
  `path-outside-workspace` and is never opened.
- **With `--flows`**, which needs `--spec`, it also reads the `contract:` ids of the named flow
  documents and reports one the contract table does not define (`unknown-contract`).
- **Without `--spec`** it runs the workspace scan only: the team map against the repositories
  directly inside the workspace, and each service's freshness, judged as the lookup judges it. Only
  `changed since read` is a finding there: a Major `changed-since-read` at the service's first row
  of the map file, naming the service and its files. The accepted-findings file keys it by the
  service alone: an accepted one also accepts the service's later findings, whatever files they
  name, until `--write-baseline` writes the file again, and prints as `stale:` while the service
  reads anything else. A service that reads `only your clone differs` or
  `only the shared branch differs` gets a note, no finding: it changes no exit code and enters no
  accepted-findings file. A row that names no service repository directly inside
  the workspace is reported once, as `row-without-folder`, and left out of the freshness unless a
  reason holds for the whole map. A run with `--spec` judges no freshness.
- **Output:** one line per finding, `<file>:<line>: <SEVERITY> <kind>: <subject>`, where the
  severity is `BLOCKER` or `MAJOR` and the file is relative to the workspace folder. Without
  `--spec`, the line that says a service's freshness could not be measured stands above the
  findings, and the notes stand below them, each `<file>:<line>: note: <service>:` and then the
  service's freshness; a run with `--spec` prints one there for each wait marked `(outside)`. Then
  comes the scan-surface line, which starts `--- spec-check:` and counts the findings and what the
  run read; when the scan judged any service's freshness, the line also
  counts the services in each state after the repositories, `only your clone differs` and
  `only the shared branch differs` only when a service reads so, and names each service whose shared
  branch is not known, which changes no exit code; the sentence on what freshness cannot see follows
  the line. Under them, a run that read a spec names the participants that matched no service
  (`non-service participants: customer`), and a run without `--spec` whose scan completed says
  `spec: not given, workspace scan only`, also when it could not measure a service's freshness. A
  run that could not measure for another reason, or that gave no verdict, prints neither of these
  two lines.
- **Exit codes:** 0 is clean and 1 means findings. Exit 2 means it could not measure: the first
  line says so and names what it could not read, or the path argument that is not absolute or
  lies outside `--workspace`. Among what it cannot read:
  - a file that is not UTF-8 text;
  - a table row after a blank line: a blank line ends a table, so a later line of the same
    section, or of the team-map block, that starts with a pipe is a row the table would lose
    (below a table written without its outer pipes, any later line that holds a pipe);
  - a level-3 heading under Task List or Cross-service flows that does not read
    `### Task <id>: <title>` or `### Flow: <name>`;
  - a list item nested under one of a task's four bullets (Repository, Write scope, Contracts,
    Stream), or under one of the brief template's bullets in a brief's `## Service` section;
  - a code block that is never closed, in any document the run reads. A block that holds the
    opening fence of another block, written with its own fence character and no shorter than
    its own, is refused the same way, because a missing closing fence looks like that: around
    an example that shows a block, write a longer fence (four backticks around three) or the
    other character (tildes around backticks);
  - a path the run reads through a link that loops or leads out of the workspace (a child of
    the workspace that is a link is not read: it is named on the scan line);
  - a folder directly inside the workspace that the run may not look into, a repository or not;
  - the services, when the run is given the specs repository and they lie in the folder above it: the line
    names that folder, and no `row-without-folder` is reported. Give that folder as `--workspace`.

  A run that finds nothing also exits 2 when it read nothing: no service repository in the workspace or, with
  `--spec`, no row in the design's Services table. Its first line names the empty input. A run with findings prints
  them and exits 1, however little it read and whatever freshness it could not measure.

  For a design with none of the three sections the first line is
  `no verdict: not a multi-service spec`, also exit 2. The scan-surface line still follows either
  line and counts no finding, so go by the exit code: exit 2 is never a pass.

  Without `--spec`, a run with no finding also exits 2 when a service's freshness reads `unknown`.
  Its first line (the second when the run could not measure for another reason),
  `<file that holds the table>: could not measure: the freshness of <services>: <reason>`, names the
  services and why. A finding the accepted-findings file accepts does not count, so the run exits 2
  under `--baseline` too, and `--write-baseline` writes nothing and exits 2 while a service's
  freshness reads `unknown`. A reason that lasts, the table kept in `AGENTS.md` or a service with no
  source file, keeps the scan from exit 0 until it ends: in the old layout a run without `--spec`
  never writes the accepted-findings file, while a run with `--spec`, which judges no freshness,
  still writes it, and `service-index` with `--write` ends the reason by moving the table into the
  map file. A row that names no service repository directly inside the workspace is no such
  reason: unless a reason holds for the whole map (the table in `AGENTS.md`, no provenance block,
  or one the kit cannot read), the scan leaves it out of the freshness, so a team that accepts its
  `row-without-folder` finding reaches exit 0.
- **Report-only for now.** Until the kit's maintainers rule on blocking, a finding stops no approval;
  plan-critic's Step 2.8 says how a finding and a run that could not measure are recorded. At the close
  each finding is repaired or named in the closing report.
- **What it cannot see.** It compares declared ids only. A call between services that no table,
  diagram or flow document declares is invisible to it.
- **`lint` and `audit-skills`** read the kit project, which in a workspace is the tracked location:
  it holds `.ai/`. Name it with `--project`. In the specs layout the workspace folder itself holds
  neither `.ai/` nor `.git/`.

## Without Orchestration

Everything on this page works with the Core and Planning packs: the sections, the task fields, the plan
tables and `spec-check`. Handing the streams to sessions (service-scoped briefs, dispatch, a
branch plan per repository) is the Orchestration pack's work. Without it, work in one agent.
If the user asks for an Orchestration workflow, report `lemmi-ai-kit-orchestration@lemmi` as a
prerequisite before that workflow starts.
