# Workspace mode

For a team whose services live in several git repositories under one parent folder. It reads what
each repository declares, writes one team map and one workspace overview into one tracked place, sets
that place up as the one parent project, and writes nothing inside a service repository except a
kit-setup run the team lead approves for a service never set up. SKILL.md's Workspace mode section
sends you here; read this page whole before step 1.

| Word | Meaning here |
|---|---|
| workspace | the parent folder that holds the team's service repositories; never a worker's sandbox, which stays its own repository |
| tracked location | the one git repository that holds the team map and the specs: the workspace folder, or a specs repository directly inside it |
| child, service | a git repository directly inside the workspace, named by its folder; the specs repository is not a service |
| set-up child | a child that holds `.ai/` and an `AGENTS.md` carrying a kit marker block (`<!-- lemmi-ai-kit:begin`) |

Every write waits for the team lead's yes. Only the `service-index` command writes the team map and
the overview, and it keeps every value the team wrote; every path it takes is absolute. The fields it
leaves empty are filled by the team lead, never from a guess and never from the parent's own
`CLAUDE.md`.

## The six steps

### 1. Choose the tracked location

A team map that already exists records it on its `Spec location` line: use that and ask nothing.
Otherwise, when the workspace folder is not a git repository, ask the team lead before anything is
written:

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
```

A new service folder is then ignored with no edit, while the specs and the kit's `.ai/` files stay
tracked. Another top-level folder the team keeps there, such as `.claude/`, needs its own
`!/<folder>/` line. A workspace folder that is already a git repository is the tracked location
unless the team lead names a specs repository. Either way it must be the top folder of a git
repository that does not ignore `.specs/`; step 2 checks both.

### 2. Index, and show the proposal

Run the indexer without `--write`. It reads only each service's declared sources (below), writes
nothing, and never runs or imports anything from a repository:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --tracked-location "<absolute tracked location>"
```

Show the team lead what it printed: the two proposed blocks; every command a row would carry, because
sessions will run it; each value it read, with its file and line; the fields left for the team, each
with its row's owner (the Owner and Consumes cells, and the event and shared-library interfaces, of
every service are always there, because no file declares them); and every source it could not read.
Exit 0 means every declared source was read. Exit 2 means it stopped (its last line says nothing was
written) or a declared source could not be read: report each line as printed, and never present a
stopped run as a proposal. If it stops because the location ignores `.specs/`, stop here: a spec
written there would never be committed. Tell the team lead, offer the other choice of step 1, and go
no further.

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

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "<absolute tracked location>"
```

The tracked location becomes a full kit project: the kit's `AGENTS.md` rules, a `CLAUDE.md` whose
`@AGENTS.md` import loads them, and `.ai/` with the spec templates and the learnings. The parent
folder's own `CLAUDE.md` must then import the tracked location's `AGENTS.md`:

- **None there, tracked location the workspace folder:** the seeded `CLAUDE.md` already does.
- **None there, tracked location a specs repository:** write one, showing it first, holding the one
  line `@specs/AGENTS.md` (the specs repository's folder name).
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

On a no, nothing in this step is written. Claude Code (v2.1.277 or later) then reads the tracked
location's `AGENTS.md` by itself only where no `CLAUDE.md` is above the session. Claude Code also
counts a `CLAUDE.local.md` or a `.claude/CLAUDE.md` here (your own `~/.claude/CLAUDE.md` does not
count): if you keep one at or above the tracked location, your sessions stop reading `AGENTS.md`,
team map included, unless you set **Project instructions** to `claude-md-and-agents-md`.

### 5. Write the blocks

On the team lead's yes to step 2's proposal, run the same command with `--write`:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --tracked-location "<absolute tracked location>" --write
```

It puts the `team-map` and `workspace-overview` blocks first in the tracked location's `AGENTS.md`,
under its title and ahead of the kit's rules, so the generic rules are what comes last if the file is
ever cut. A block already there is replaced where it stands, and every byte outside the blocks and
every value the team wrote in the team map is kept, the table's header too: a team that reorders
its columns or adds one keeps them, and a row the indexer fills is written in that header's order
with the team's added cells. The overview is generated from the team map's
rows, one line per service with what it produces and who consumes it, so an edit inside it is
overwritten: the team's own edits belong in the team map. When step 4 was declined and the file does
not exist, it creates the file with a short header and the two blocks only. It refuses a block with
broken markers, and a result of 32,768 bytes or more, printing the size; otherwise it prints the
file's size after writing. Read the last line: `bytes after writing` says it wrote, even when exit 2
reports a source it could not read; `not written` or `nothing written` says it did not. Then give the
team lead the fields still to fill. They write them into the block's cells by hand, and a later run
keeps them.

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

**Why the kit lives at the parent.** Every session started in the workspace folder, and every Claude
Code session started in a service (it loads the parent's `CLAUDE.md`), gets the kit's rules,
templates and learnings once. The kit's checks look for the nearest `.ai/` before the nearest `.git`,
so a service with no `.ai/` of its own resolves to the parent as its kit project. A Codex worker
started inside a service reads only that service's files, so its brief carries what it needs. Run
workspace mode again when a service is added: step 1 takes the location from the team map, and the
merge rule below keeps what the team wrote.

## What the indexer reads

It visits every folder of each child, skipping dot-folders, `node_modules`, `vendor`, `bin`, `obj`,
`dist`, `build`, `target`, `.venv`, `venv` and every symlink or junction, and opens only files named
as a source below, each through a check that refuses a path resolving outside the workspace. A child
of the workspace that is itself a link is never entered, wherever it leads, and stops no run: it is
listed under `child links not entered`, and a service behind one shows in spec-check as a team-map
row without a folder.

| Value | Declared source (the first hit wins, except for Produces) |
|---|---|
| Language | `pyproject.toml`, `setup.cfg` or `requirements*.txt` (Python); `*.csproj` or `*.sln` (C#); `go.mod` (Go); `package.json` (TypeScript beside a `tsconfig.json` or with a `typescript` dependency, else JavaScript) |
| Test command | a line `Test command: <command>` in the root `AGENTS.md`, then the root `README.md`; else the root `package.json`'s `scripts.test`, written `<manager> test` for the one lock file beside it; else a root `Makefile` `test` target, written `make test` |
| Rules file | `AGENTS.md` at the repository root |
| Produces | OpenAPI files (`openapi.*`, `*.openapi.*`, `swagger.*`): `info.title` and `info.version`; `.proto` files: each `service` name, with the package's `vN` segment as its version. Every hit counts |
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
own repository into the tracked location's `AGENTS.md`. It withholds a value with an unprintable or
non-ASCII character, a pipe or a backtick, but does not look for secrets: read both blocks before
you commit them.

**Evidence, listed and never written.** Under each service's event interfaces the indexer lists its
AsyncAPI documents (`asyncapi.yaml`, `asyncapi.yml`, `asyncapi.json`, `*.asyncapi.*`): each 3.x
operation as `<path:line>: sends <channel> (AsyncAPI <version>)`, or `receives`, and each 2.x channel
holding a `publish` or `subscribe` operation as `<path:line>: channel <name> (AsyncAPI 2.x: direction
not stated)`, because 2.x names its direction from the other side. Channels are shared and a document
names no owner, so an operation never says that the service owns a contract. Under its shared-library
interfaces it lists each dependency on a package another repository of the workspace declares as its
own name (`package.json` `name`, `pyproject.toml` `[project] name`, `go.mod` `module`, a `.csproj`
`PackageId`, else its file name), as `<path:line>: depends on <package> (declared by <service> at
<path:line>)`; a package no repository of the workspace declares is not listed. Reading them for this
evidence never changes the exit code: one it cannot read, such as an AsyncAPI document in flow style
or a `.csproj` holding a `<!DOCTYPE`, is named as not read, and a `ProjectReference` that leads out of
the workspace is listed as `path-outside-workspace` and never opened. A `package.json` that the
Language or Test command read cannot parse still exits 2, as it did before. These lines count in the
`listed for the team` total.

**The merge rule.** Rows are keyed by Service. A value the indexer reads fills an empty cell. When a
cell already holds a different value, the team's stays, because the team map is the master, and the
run reports the difference. A new repository gets a new row. A row whose folder is gone is kept and
reported as `row-without-folder`, never deleted. The cost: a value the indexer wrote earlier looks
like the team's on the next run, so a changed declaration, a version bump, is reported and not
written; the team accepts it by clearing the cell.

## Instruction files another tool wrote

Some tools write a section of their own into `AGENTS.md` and `CLAUDE.md`, creating either file when it
is missing. Set the kit up first. Where such a tool wrote the two files first, move both aside, run
kit-setup, then let the other tool add its section again, to `AGENTS.md` only: the kit's `CLAUDE.md`
imports `AGENTS.md`, and in Claude Code "imported files load together with the CLAUDE.md that imports
them", so a section held by both files is read twice. In a tracked location, keep the other tool's
section out of the parent's `AGENTS.md` and `CLAUDE.md`. Codex "stops adding files once the combined
size reaches the limit defined by `project_doc_max_bytes` (32 KiB by default)", and the kit's rules
already take most of it: the room left for the team map and the overview is 32,768 bytes less the size
of the scaffolded `AGENTS.md`, and step 5 prints the file's size after every run. Both quotes come from
the pages under [What the hosts load](#what-the-hosts-load), read on 2026-12-01. A file the scaffold
keeps without the kit's sections is listed in its report, and SKILL.md's "Instruction files without the
kit's sections" offers what it lacks.

## What the hosts load

Quoted from each host's documentation as read on 2026-12-01; the second Claude Code bullet was read
again on 2026-12-02. Hosts change, so read the page again before you rely on a quote.

- **Claude Code** ("How Claude remembers your project", <https://code.claude.com/docs/en/memory>):
  "CLAUDE.md and CLAUDE.local.md files in the directory hierarchy above the working directory are
  loaded at launch." and "CLAUDE.md files can import additional files using `@path/to/import`
  syntax." So a session in the workspace folder, or in a service below it, gets the team map through
  the parent's `CLAUDE.md` and its import.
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
  CLAUDE.md that imports them", so the team map and the overview cost context in every session under
  the workspace folder, and the page's target is "under 200 lines per CLAUDE.md file". It says to
  keep "facts Claude should hold in every session: build commands, conventions, project layout", and
  also: "The `/doctor` checkup proposes trims for a checked-in CLAUDE.md: it cuts content Claude can
  derive from the codebase, such as directory layouts, dependency lists, and architecture overviews,
  and keeps pitfalls, rationale, and conventions that differ from tool defaults." No sentence names a
  generated map of several repositories. The overview is derived from the team map, so it is the part
  such a trim would take; the team map still holds every fact it shows, and a block the team deletes
  is written again by the next `--write`. One short line per service, and step 5's size check, bound
  its cost.
- **Codex** ("Custom instructions with AGENTS.md",
  <https://learn.chatgpt.com/docs/agent-configuration/agents-md>): "Starting at the project root
  (typically the Git root), Codex walks down to your current working directory." and "If Codex
  cannot find a project root, it only checks the current directory." A service is its own Git root,
  so a Codex session inside it reads that service's `AGENTS.md` and no file of the parent; the page
  says nothing about folders above the project root, and nothing about derived content. So a Codex
  spec author starts inside the tracked location, and a brief for a Codex worker carries its
  service's team-map row. "Codex skips empty files and stops adding files once the combined size
  reaches the limit defined by `project_doc_max_bytes` (32 KiB by default)." is why step 5 refuses
  32,768 bytes or more.
