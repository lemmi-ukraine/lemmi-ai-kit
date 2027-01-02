"""`service-index`, the indexer behind kit-setup's workspace mode: it proposes the workspace's
team map and overview from what each service repository declares, and with `--write` puts them
into the tracked location's map file, `.ai/team-map.md`, which no instruction file loads, with a
third block below them, the provenance block, which records the kit's own values and the source
files each service was read from; a pointer to the map file into the tracked location's
`AGENTS.md`; and, outside the old layout, the team block into the workspace folder's `CLAUDE.md`:
the only files it writes.

**The walk.** Every child git repository of the workspace is a service, except the tracked
location when that is a child (the specs repository, which gets no row), on the first write, on
the move of an old-layout table and in the old layout; once a team map exists, only a child with
a row or one `--add` names is (see "Several writers"). Each service is walked
with `os.walk(followlinks=False)`, skipping dot-folders, the build and dependency folders of
`SKIPPED_FOLDERS`, and any folder entry that is a symlink or a Windows junction. Only files whose
names match a declared source below are looked at. A file is opened only through the workspace
guard and only when it is a regular file: one that resolves outside the workspace is reported as
`path-outside-workspace` and never opened, one that is no regular file (a named pipe, a device,
a link to nothing) is reported as `it is not a regular file; not opened` and never opened, and
nothing in a repository is ever run, imported or executed. A link that this checkout holds as a small
text file, as git can write one on Windows, is read as the link it is for git, but only within its
repository (`link_text`).

**The values**, each from its declared sources only:

- Language: the build files of `LANGUAGE_SOURCES`, anywhere in the repository, in three steps. A
  file of `PROJECT_FILES` in the repository's root folder decides: the language with the most of
  them, a tie going to the earlier language in that tuple. With none at the root, a language wins
  only with more than `DOMINANCE` times the files of the next one. Otherwise the files disagree:
  no value is written, a cell already in the map is kept, and the counts are listed for the team.
  A `*.sln` counts only when the repository holds a `*.csproj`. Every `package.json` counts toward
  JavaScript whether or not it parses. When JavaScript or TypeScript wins they are opened nearest
  first: the first that parses is cited, each before it that does not is named as could not read,
  and when none parses the language is decided again among the other build files. The file cited
  is the language's shallowest, then the first in the table's order, then in byte order.
- Test command: a `Test command: <command>` line in the repository's root `AGENTS.md`, then its
  root `README.md` (a list marker, surrounding backticks and fence lines are ignored); else the
  root `package.json`'s `scripts.test`, run as `<manager> test` when exactly one lock file names
  the manager; else a root `Makefile` `test` target, run as `make test`. `npm test` and
  `make test` are the tools' own invocations of an entry found as written, never a guess, and a
  script's body is never written. The first source holding an entry decides: one that cannot be
  written is listed, and no later source is read in its place.
- Rules file: `AGENTS.md` at the repository root.
- Produces: OpenAPI files (`openapi.*`, `*.openapi.*`, `swagger.*`, as YAML or JSON) give
  `info.title` and `info.version`; a `.proto` gives each `service` name, with its package's `vN`
  segment as the version, and the package itself is never a name. GraphQL root types (`Query`,
  `Mutation`, `Subscription` in `*.graphql` or `*.gql`) and route tables (a Method and Path table
  under a heading containing "Routes" in the root `AGENTS.md` or `README.md`) declare no name and
  no version of their own, so they are always listed for the team, never written. Neither is an
  interface of a file below a test folder of the service (`TEST_FOLDERS`).
- Owner, Consumes, event contracts and shared-library contracts have no declared source: they
  are listed on every run for the team to fill or confirm.

**A value is written only when it already fits.** An interface goes into Produces as
`<name>@<version>` only when the name fits the interface id grammar and a version that fits the
version grammar was read; anything else is listed as `<path:line>: name <value>, version <value
or none>` for the team to name and pin. A value holding a control character is listed as
`<path:line>: unprintable value` and never printed raw or written; one holding a character
outside ASCII, or a `|` or backtick that would break the table cell, is listed and not written.

**The bounded YAML reader** reads top-level block mappings and plain, single-quoted or
double-quoted scalars. When the `openapi`, `swagger` or `info` keys, or `info`'s `title` and
`version`, use flow style, an anchor, an alias, a tag or a multi-line scalar, the file is could
not measure and its interfaces are listed; every other key is skipped unread.

**The listed-only sources** give the last two fields above evidence, never a value, and write
nothing. Under a service's `fill event contracts` line the run prints, indented by two spaces,
what its AsyncAPI documents (`asyncapi.*` and `*.asyncapi.*`, as YAML or JSON) say: for a 3.x
document each operation with an `action` and a `channel` that is a `$ref` to
`#/channels/<name>`, as `<path:line>: sends|receives <name> (AsyncAPI <version>)`; for a 2.x
document each channel holding a `publish` or `subscribe` key, as `<path:line>: channel <name>
(AsyncAPI 2.x: direction not stated)`. An operation says the application sends or receives,
never that it owns the contract. Under its `fill shared-library contracts` line it prints each
dependency on a package that ANOTHER repository of the workspace declares, as `<path:line>:
depends on <package> (declared by <repository> at <path:line>)`. A repository declares the
`name` of a `package.json`, the `[project] name` of a `pyproject.toml` (compared after PEP 503
normalisation), the `module` of a `go.mod`, and the `PackageId` of a `.csproj` (one holding an
MSBuild property, such as `$(AssemblyName)`, counts as none), else its file name. It depends
on the keys of `dependencies`, `devDependencies` and `peerDependencies`, on the
PEP 621 `[project] dependencies`, on the `require` lines of a `go.mod`, and on the
`PackageReference` and `ProjectReference` of a `.csproj`; a name is compared only within its
own ecosystem, and a dependency no other repository declares is not listed. These readers run
after the others, never add to the could-not-read list and so never change the exit code, and
nothing they read reaches the team map or the overview. What they cannot read is one
`<path[:line]>: not read: <reason>` line under its field: flow style, an anchor, an alias, a tag
or a multi-line scalar in a part they read, an AsyncAPI version other than 2.x and 3.x, a
manifest that does not parse, a `.csproj` holding a DOCTYPE (which is never parsed), a file that
is no regular file (which is never opened). A `ProjectReference` that leaves the workspace is
`path-outside-workspace`, never opened. A file an earlier read of the same run already reported
gets no second line. Each field's lines are ordered by path, then line, and the scan-surface
line counts the files they open.

**The Markdown sources**, a repository's root `AGENTS.md` and `README.md`, are could not measure
when they hold a code block that never closes, named at the block's opening fence: the block
would hide a route table below it. In every other source a line of backticks is text.

**The merge.** Rows the team map already holds are keyed by Service and keep their order, and
each kit cell is decided by whose value it holds. A value the provenance block records as the
kit's follows its source: rewritten when the source gives another value (a version bump),
removed when no source declares it any more (a cell left empty is listed to fill), and kept
while a source declares it in a form the kit cannot write; in Produces each interface is a
value of its own, and a read interface the cell lacks is appended at its end unless the team
holds one of its name. Any other value is the team's,
because the team map is the master: it stays, and a source that gives a different value is
reported beside it. A cell equal to what its source declares becomes the kit's, and an empty
cell takes the value read as the kit's, so clearing a cell hands it back. A fill-only run
changes no filled cell and only fills empty ones: the move, the old layout, the way back, and
every service with something the run could not read. Called without the fill-only services,
the merge is fill-only for every service, and called without the block's records it starts
from no value recorded as the kit's. A new repository gets a new row, all of it the kit's,
and a row whose folder is gone is kept and reported as `row-without-folder`, never deleted. A
row no cell of which changed keeps its line byte for byte. A line in the table's block that is no
part of the table, its heading or its one Spec location line, as the kit writes them, is the team's,
and so is text in the pointer that no release of the kit writes there, a second line in the form of
one of the kit's included. A write composes both anew: the run stops at such a line, its dry run
too, for the team to move it out of the block. A name that somebody added to the kit's `Services:`
or `Team kit:` line is not told from an older one and goes with the write.

**Several writers.** Each member writes the map from their own clones, so a write never takes
a clone's state for the team's. A service whose clone's stamp (its source files and digests)
differs from the entry the last write recorded is held: its row and its entry are kept byte for
byte, and the run lists, under `held, your clone differs from the last write's`, the files that
differ, that this can mean the clone is at another commit than the last writer's or holds
uncommitted edits or a file git ignores, each cell accepting it would change
(`<service>: <column> <old> -> <new> not applied` with the file and line read, an empty cell a source would now fill included, so
`no value differs` means accepting changes no cell), and the flag that applies it,
`--accept "<service>"`, behind the lookup that says whether only this clone differs: the stamp is
per service, so the flag names a service, never a column;
every name a printed flag carries is in double quotes, so it runs as printed, and a name with a
character some shell reads there gets no flag to paste (`SHELL_READS_RE`). An `--accept`
that names no service of the map stops the run, nothing written, and one that names a service
with nothing held gets a line saying so while the run goes on. Where the stamps are equal the
merge runs as above, so a hand edit of a cell still takes over a value. A row whose
folder this workspace lacks keeps its row and its entry, listed under `kept without a folder`;
an entry goes only when its row is deleted. Once a team map exists, a git folder with no row is
listed as `not in the team map: <name>` and indexed only when `--add <name>` names it; an
`--add` that names no service folder of the team project stops the run, nothing written. The
first write, the move of an old-layout table, and every run in the old layout take every
child. The Clone URL is no declared file, so no stamp records it. A git merge conflict stops
every reader of the file with the conflict's lines and its recovery
(`workspace.merge_conflict`): any conflict in the map file, which the recovery takes whole from
one side; in the tracked `AGENTS.md` or a `CLAUDE.md`, which the team also writes by hand, only
one over a kit block, which the recovery resolves by hand. The dry run ends with one `<file>: no
change` or `<file>: changes` line per file it composes, so a write from complete clones at the
last write's commits shows that it changes nothing.

**The run.** `--tracked-location` is required until the team map records the spec location (the
folder holding the map file, or the `AGENTS.md` that holds the table in the old layout); it must
be the workspace folder or a folder directly inside it, the top folder of a git repository, and
a repository that ignores neither `.specs/` nor, for a run that writes the map file (any run
without `--in-agents-md`), the map file's path, and a location that differs
from the recorded one is refused, naming both. The team's table is read where
`workspace.search_team_map` finds it.

Every run without `--in-agents-md` first reads the map file's provenance block, whose `kit`
records are the values the merge takes as the kit's; a map file with none is merged as a first
write, which takes as the kit's each cell equal to its source. A block the parser cannot read
stops the run before anything is written, its dry run too, naming the map file and the line and
saying how to repair it, and what deleting the block costs. The run then composes the block
anew and whole: the entry of each held service and of each row with no folder, as it was
recorded, and an entry for each other service repository it indexed, by the first row of its
Service, with the kit's values after the merge and the stamp of the run's walk (every source
file but a `tsconfig.json` with no `package.json` beside it, a digest of each file a value is read
from, which covers only the parts the readers take of a `package.json` and of the root `AGENTS.md`
and `README.md`, and what could not be read).

Without `--write` the run prints the merged team map, the overview, the provenance block it would
write and the pointer, the values read with their sources, the section `kit values changed`
(each kit value the merge rewrote, removed or appended, and its count, 0 when there is none),
the fields the team must fill or confirm (with each row's owner), every source it could not read
and the size each file would have; with `--in-agents-md` it prints neither the block nor that
section. With `--write` it writes the map file under its header, its three blocks in it (the
team map, the overview and the provenance block), after making `.ai/` when the folder is
missing, then `AGENTS.md`, where the pointer stands in the team map's place and the overview's
block is taken out (a new file gets a two-line header), and prints each size on disk, the map
file's first and `AGENTS.md`'s last; a write prints no block and no digest. It refuses an
`AGENTS.md` of 32,768 bytes or more,
the agents' file-size limit, and then writes neither file, printing the size and the bytes over
32,767, the bytes to cut. Printed paths are relative to the workspace folder, and every printed
line is ASCII with no control character.

**The move.** A table in the tracked `AGENTS.md`, written before the map file existed, is the
team's table: the first `--write` moves it into the map file, the pointer taking its block's
place, and says so naming both files, as the dry run does before it. A map file beside such a
table, one holding every row of the other with every non-empty cell unchanged, is a move that
stopped halfway; the run reads the fuller copy and finishes it. Any other pair, like two
copies in two folders, is could not measure, and nothing is written. Every such move, the
first, its finish, and one begun again after a way back that stopped halfway, is fill-only: it
fills each empty cell and changes no filled one, keeps every value a provenance block already
records, records each other cell equal to its source as the kit's, and writes the block, so an
interrupted move still leaves two copies one of which holds the other; the next write applies
the merge's rules in full. An `AGENTS.md` an older
kit created may still say on line 3, `OLDER_HEADER_LINE`, that it holds the team map: a dry
run and every write that compose the pointer name that line before the `AGENTS.md` size line,
for the team to edit by hand once the run has written the pointer, because the run never
rewrites a line outside its blocks.

**The way back.** `--in-agents-md` keeps or returns to the old layout, with no map file and
no pointer: without `--write` the run proposes both blocks for `AGENTS.md` and gives its
would-be size; with `--write` it writes both blocks into `AGENTS.md`, the table where the
pointer stood, under the same size check, and then removes the map file, if there is one,
saying so. A provenance block whose markers are whole goes with the map file whatever it
holds: the run never reads it and writes nothing of it into `AGENTS.md`, and right after the
line naming the move it says that the block went with the file (would go, in the dry run) and
that the next write without the option records the kit's values and the stamps again,
classifying each cell as a first write does. A map file that holds anything besides its header
and its blocks, text only the team wrote (a provenance block with a broken marker is read as
such text), would go with it: the run stops before writing, its dry run too, naming the first
such line, and says nothing of a block. Once the map file is removed, its `.ai/` folder goes
too when nothing else is in it, and the run says so. It never makes `.ai/`, and never probes
the map file's path. A later run keeps the old layout only when given the option again, and
then takes no digest and writes no block; a plain `--write` moves the table once more. A
pair left by a way back that stopped before the removal is finished by the next run with the
option, or moved again from the fuller copy without it.

**A team project.** The table's last column is Clone URL, after Consumes and any column the team
added, so the positions an earlier release reads never shift: each service's `origin` remote, or
its only one, read from its `.git/config` in process and cleaned of user information
(`with_clone_url`); a service with none, or one `team_project.check_clone_value` refuses, gets
`-` and is listed, and a `.git/config` that cannot be read is a source the run could not read.
A row of an earlier map gains the cell after its last, its bytes kept only while the cell stays
`-`: once the merge fills it, the row is written again from its cells, as any row whose cells
change is, so the values the team wrote are kept, not the row's bytes. The team block
(`team_block`), composed only from the team project's own files (the pointer's lines, the
lookup, when a row needs an update, which `.ai/` folder a service's session uses, the `Team kit:`
line of `.ai/team-kit.toml` once its values pass their checks, and `.ai/team-rules.md` verbatim),
goes into the workspace folder's `CLAUDE.md`, beside its import,
never through a link (a symlink, a junction or a hard link), nor into the file that `AGENTS.md`
is a link to (`_link_in_the_way`). A `CLAUDE.md` the write creates
also holds, above the team block, the `workspace-import` block that imports the team project's
`AGENTS.md`, the one beside it or the specs repository's; one that is there gets no import from
this command, and in the specs layout `team-project parent-claude --write` adds a missing one. Over 40 lines or 4,000 bytes, the team
block's `Services:` line first gives the count of services alone; still over, it stops the write,
nothing written, the dry run too, naming the part that is over. A team kit file that is there
and cannot be read stops the run too, so the `Team kit:` line it gave is never dropped. The old
layout writes no team block and says so, and its way back, reading `CLAUDE.md` as a write does,
takes out the one an earlier write left with the blank lines that write put beside it, every
other byte kept; a `CLAUDE.md` that is a link and still holds one is named as a link left as it
is, with its block. The way back has two limits: where a blank line of the team's already stood
beside the block, the write left the same bytes as when none did, so that one line may not come
back; and a `CLAUDE.md` the write created comes back as its title line and its `workspace-import`
block, whose import still names the `AGENTS.md` that then holds the map.
The dry run shows that file's change as a diff
with no line of context, names what this release adds that the team project lacks, the places for
its tasks and docs once it has a map among them (`team_setup.offers`), and two texts of the kit that
no write of this command brings (`_kit_texts`), names the
git repositories one folder too deep to be services and counts worktrees. With a draft of team rules it also measures the
team block as a write would compose it with the whole draft at the end of `.ai/team-rules.md`; over
the limit, exit 2. Every run that finds a usable tracked location prints the release lines `team-project status` prints, a stopped one too, report-only.

**What a clone needs, and a folder left out.** A fourth block of the map file, the clones block
(`clone_facts`), holds the length of the longest path on each service's shared branch, as this machine
last fetched it, which `team-project status` subtracts for a joining member. It grows, and shrinks only with
`--accept`, which a line of the run says with both figures; a held service, one with no folder here and one
whose branch is not known keep the one they had. It also holds each folder that
`--leave-out "<service>/<folder>"` named, with the reason and the person of `--because` and
`--accepted-by` and the day. Such a folder is still tried: only while it cannot be listed is it no
longer reported as could not read, by the run and by the freshness verdicts alike, so a folder that can
be read is read, and its sources count. A name is refused unless it is itself a folder that this run
could not list. Every run lists each folder left out, with its reason and what this computer found there.

**A monorepo.** Where the tracked location is the workspace folder and git tracks the lead's list
in it, `.ai/service-folders.txt`, or no repository sits directly inside it and it names its
service folders (`workspace.declares_service_folders`), the services are folders of the one
repository (`service_scan`, which the freshness verdicts, the lookup and `spec-check` take too).
With the list, a repository inside, such as a submodule, changes nothing; without it, one makes
the run read the child repositories and name each declaration it left unread, with the list to
commit. The folders come from that list when it is there, the only source then, every declaration
named as not read; else from the repository's workspace declarations, each read with a parser the kit
already has (`package.json` `workspaces`, `pnpm-workspace.yaml` `packages` as a block sequence,
`lerna.json` `packages`, uv's and Cargo's `members` and `exclude`, `go.work` `use`), their own
exclusions honoured. Only a list or a declaration git tracks is read: one a member keeps only in
their clone is named `not read: untracked` and changes no row, and a line of the list that names
no folder git tracks is noted, with the on-disk spelling when it differs only in case. A
parent-layout team project whose root declares service folders reads as a monorepo until its
first service is cloned beside it (`service_scan`). Every pattern is checked before any folder is listed (an absolute path, a
backslash, `..`, braces, a character class and a control character are refused) and expanded
inside the repository one segment at a time; a link is named and never entered, and a folder
counts only when it holds the tool's manifest (for the list, any file) as a regular file git
tracks, so a member's untracked folder adds no row. A declaration that cannot be read or a
refused pattern stops the run, nothing written, naming each; so does a pattern that lists more
than 20,000 folders or takes the folders found past 200, naming the pattern and the bound: a
list is never cut short. A run with neither source stops naming the list file. Each folder
becomes a row named by its path (`apps/web`), Clone URL `-`, its walk skipping the service
folders inside it, and its `scripts.test` run by the lock file git tracks in the repository's top
folder when it has none of its own, the command naming the folder it runs from; that lock file lies
outside the folder, which no stamp sees (`provenance.BLIND_SPOT`). The team block goes into the
repository's own `CLAUDE.md`, and every run lists the service folders with how each was found.

Exit 0 when every declared source was read: the values left for the team are listed, not
findings. Exit 2 when a declared source could not be read (with `--write` the files are still
written, and outside the old layout the stamp marks what was not read), the workspace holds no
service repository, the tracked location is unusable, the map file's provenance block or the
team kit file cannot be read, the team block is over its limit, or the write was refused. The
listed-only sources change neither answer. Standard library only.
"""

from __future__ import annotations

import bisect
import difflib
import fnmatch
import hashlib
import itertools
import json
import os
import re
import stat
import string
import subprocess
import tomllib
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path, PurePosixPath
from typing import cast
from xml.parsers import expat

from lemmi_ai_kit import (
    checks,
    clone_facts,
    link_text,
    provenance,
    scaffold,
    shared_branch,
    team_project,
    team_setup,
    workspace,
)
from lemmi_ai_kit.manifest import PACKS, PACKS_WITH_CORE, load_manifest
from lemmi_ai_kit.programs import find_program
from lemmi_ai_kit.spec_tables import (
    BYTE_ORDER_MARK,
    CONTRACT_REF_RE,
    DELIMITER_ROW_RE,
    TEAM_MAP_COLUMNS,
    UNESCAPED_PIPE_RE,
    UNPRINTABLE_RE,
    CouldNotMeasure,
    Document,
    Section,
    SourceLine,
    TeamMapRow,
    document_of,
    parse_document,
    read_document,
    read_table,
    read_team_map_table,
    sections,
    shown,
    split_lines,
    split_values,
)

PYTHON, CSHARP, GO, TYPESCRIPT, JAVASCRIPT = (
    "Python",
    "C#",
    "Go",
    "TypeScript",
    "JavaScript",
)
# The Language sources: a file-name pattern and the language it names. `PROJECT_FILES` and the
# counts decide the language; the order only picks which of two files of one language at one
# depth is cited. A `package.json` names TypeScript instead of JavaScript when a
# `tsconfig.json` sits beside it or it lists `typescript` among its dependencies or dev
# dependencies. The flow-mapping code index keeps a copy of this table, held equal to it by a
# test, because the skill's scripts cannot import this package.
LANGUAGE_SOURCES: tuple[tuple[str, str], ...] = (
    ("pyproject.toml", PYTHON),
    ("setup.cfg", PYTHON),
    ("requirements*.txt", PYTHON),
    ("*.csproj", CSHARP),
    ("*.sln", CSHARP),
    ("go.mod", GO),
    ("package.json", JAVASCRIPT),
)
CSHARP_PROJECT = "*.csproj"
CSHARP_SOLUTION = "*.sln"
# The build files that define a project of their language. One in the repository's root folder
# decides the Language; the order is the tie order (C#, Go, Python). A requirements file or a
# `package.json` is no project file: both turn up as tooling in repositories of other languages.
PROJECT_FILES: tuple[str, ...] = (
    CSHARP_PROJECT,
    CSHARP_SOLUTION,
    "go.mod",
    "pyproject.toml",
)
# With no project file at the root, a language wins only with more than this many times the
# build files of the next one; below that the files disagree and the team writes the Language.
DOMINANCE = 3
LANGUAGE_NOT_WRITTEN = "Language not written, the build files disagree"
PACKAGE_JSON = "package.json"
TSCONFIG = "tsconfig.json"
TYPESCRIPT_PACKAGE = "typescript"
DEPENDENCY_KEYS = ("dependencies", "devDependencies")
# Folders the walk never enters, besides every dot-folder: build output and dependencies.
SKIPPED_FOLDERS = frozenset(
    {"node_modules", "vendor", "bin", "obj", "dist", "build", "target", ".venv", "venv"}
)
RULES_FILE = workspace.RULES_FILE
README = "README.md"
# The declared sources that are Markdown. Only in these is a line of backticks a code fence, so
# only these are held to their code blocks: one that never closes would hide a route table.
MARKDOWN_SOURCES = (RULES_FILE, README)
MAKEFILE = "Makefile"
# A lock file at the repository root names the manager that runs `scripts.test`.
LOCK_FILES: tuple[tuple[str, str], ...] = (
    ("package-lock.json", "npm"),
    ("pnpm-lock.yaml", "pnpm"),
    ("yarn.lock", "yarn"),
)
OPENAPI_NAME_RE = re.compile(r"(?:openapi|swagger|.+\.openapi)\.(?:ya?ml|json)")
PROTO_SUFFIX = ".proto"
GRAPHQL_SUFFIXES = (".graphql", ".gql")
# The folders of a repository that hold test data, compared in lower case. An interface declared
# below one is listed with this reason and never written.
TEST_FOLDERS = frozenset({"test", "tests", "__tests__", "testdata", "fixtures"})
TEST_DATA = "not written: it lies below a test folder"
ROUTES_WORD = "Routes"
ROUTE_COLUMNS = ("Method", "Path")
# The agents' limit on an instruction file: a result this large or larger is never written.
# It is Codex's default for `project_doc_max_bytes`. Before relying on it, read
# `codex-rs/config/defaults.toml` in openai/codex (its `docs/config.md` does not name the setting),
# and change this constant first when it has moved.
SIZE_LIMIT = 32768

SERVICE, OWNER, LANGUAGE, RULES, TEST_COMMAND, PRODUCES, CONSUMES = TEAM_MAP_COLUMNS
INDEXED = (LANGUAGE, RULES, TEST_COMMAND, PRODUCES)
# The Clone URL column, appended after Consumes: a column at the end is the form every earlier
# release reads as a team's own column, so the positions it expects never shift. Its value is
# the service's `origin` remote, or its only one, read from `.git/config` in process and cleaned
# (`team_project.clean_clone_url`), and written only when `team_project.check_clone_value`
# passes it.
CLONE_URL = team_project.CLONE_URL_COLUMN
KIT_COLUMNS = (*TEAM_MAP_COLUMNS, CLONE_URL)
# The cells the merge decides by whose value they hold. Clone URL is merged as the indexed ones
# are, but the provenance block records no value of it, so a Clone URL cell is the kit's only
# while it equals what the service's remote gives, and one that differs is kept and reported.
MERGED = (*INDEXED, CLONE_URL)
NO_CLONE_URL = team_project.ServiceState.NO_CLONE_URL.value
# Listed for every service on every run: no declared source holds them.
ALWAYS_LISTED = (OWNER, CONSUMES)
CONTRACT_FIELDS = ("event contracts", "shared-library contracts")
EMPTY = "-"
NO_VALUE = "none"
UNPRINTABLE = "unprintable value"
OUTSIDE = f"path-outside-workspace: {workspace.NOT_OPENED}"
NOT_REGULAR = "it is not a regular file; not opened"
# The two classes of a source file. A read file's content can change a kit column's value, so a
# stamp holds its digest (`digest_file`: of the parts the readers take for a `package.json` and
# the root `AGENTS.md` and `README.md`, of the bytes for the others); a file counted by its name
# changes a value by its presence alone, so a stamp lists it with no digest, a `tsconfig.json` only
# beside a `package.json` (`_counted`), and it is never opened for one.
READ, BY_NAME = "read", "by name"
# The kind tags of the two objects whose digest stands for a file's parts (`_file_parts`).
PACKAGE_PARTS, MARKDOWN_PARTS = "package.json", "root-markdown"
# The two kinds of a stamp's records, named as the provenance block names them.
FILE_RECORD, UNREAD_RECORD = "file", "unread"

# The listed-only sources: the contract fields they print under, and how they name a file they
# cannot read.
EVENT_CONTRACTS, LIBRARY_CONTRACTS = CONTRACT_FIELDS
NOT_READ = "not read"
ASYNCAPI_NAME_RE = re.compile(r"(?:asyncapi|.+\.asyncapi)\.(?:ya?ml|json)")
JSON_SUFFIX = ".json"
# A dependency is matched to a declared name only inside its own ecosystem.
NPM, PYPI, GO_MODULE, NUGET = "npm", "pypi", "go-module", "nuget"
PYPROJECT = "pyproject.toml"
GO_MOD = "go.mod"
CSPROJ_SUFFIX = ".csproj"
# How an MSBuild property reference starts, as in `$(AssemblyName)`: nothing here resolves one.
MSBUILD_PROPERTY = "$("
# The `package.json` sections whose keys are dependencies. `DEPENDENCY_KEYS` stays as it is: it
# decides TypeScript detection, which these three would change.
LIBRARY_KEYS = ("dependencies", "devDependencies", "peerDependencies")
PEP_503_SEPARATORS_RE = re.compile(r"[-_.]+")
PEP_508_NAME_RE = re.compile(r"\s*(?P<name>[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)")
DOCTYPE_RE = re.compile(r"<!DOCTYPE", re.IGNORECASE)

TEAM_MAP_BEGIN = (
    "<!-- lemmi-ai-kit:begin team-map (service-index writes this block and keeps every "
    "value the team wrote) -->"
)
TEAM_MAP_END = "<!-- lemmi-ai-kit:end team-map -->"
TEAM_MAP_HEADING = "## Team map"
# The map file, `<tracked location>/.ai/team-map.md`, opens with this header; the team map and
# the overview follow with the markers above, and the provenance block below them with its own
# (`provenance.BEGIN`). No instruction file loads it.
MAP_HEADER = (
    "# Team map",
    "",
    "This file is the workspace's team map and overview. service-index writes it and keeps "
    "every value the team wrote in the table; no instruction file loads it: sessions read it "
    "on demand, or print a row with the kit's team-map command.",
)
# The tracked location's `AGENTS.md` keeps a `team-map` block that holds no table: the pointer.
# Keeping the id keeps a session's check for a loaded `## Team map` heading true, and a kit
# older than the map file stops at it with could not measure instead of writing a second table.
POINTER_BEGIN = (
    "<!-- lemmi-ai-kit:begin team-map (service-index writes this pointer; the table is in "
    ".ai/team-map.md) -->"
)
# Its one slot takes `map_location`'s text, filled with `str.replace`, never `str.format`, so a
# brace the sentence may hold later cannot break it.
POINTER_SENTENCE = (
    "Their team map, which no instruction file loads, is {map_location}: before you classify "
    "or plan a task under the workspace, read the whole table there, or print it with the "
    "kit's `team-map` command."
)
# The sentence as 1.1.0 and 1.2.0 wrote it. A run stops at text of the team's in the pointer, so
# rewording the sentence means to add the text it had here, or each pointer in use reads as that.
OLDER_POINTER_SENTENCES = (
    "Their team map is `.ai/team-map.md`, which no instruction file loads: before you classify "
    "or plan a task under the workspace, read the whole table there, or print it with the "
    "kit's `team-map` command.",
)
OVERVIEW_BEGIN = (
    "<!-- lemmi-ai-kit:begin workspace-overview (generated from the team map by "
    "service-index; edits are overwritten) -->"
)
OVERVIEW_END = "<!-- lemmi-ai-kit:end workspace-overview -->"
# The opening of an `AGENTS.md` the run creates, which holds the pointer, or the table in the
# old layout: so it says nothing only one layout makes true.
HEADER = (
    "# AGENTS.md",
    "",
    "This file holds the workspace's team map or a pointer to it, written by kit-setup's "
    "workspace mode.",
)
# The third line kits on `main` from `1b06286` (PR #26) until `859fa87` (PR #28) wrote into an
# `AGENTS.md` they created. Once the pointer stands there it is untrue, and the run never
# rewrites a line outside its blocks: while line 3 still says it, the run names the line for
# the team to edit by hand.
OLDER_HEADER_LINE = (
    "This file holds the workspace's team map and overview, written by kit-setup's workspace "
    "mode."
)
STOPPED = "--- service-index: stopped; nothing written ---"
# A run's stop on a provenance block it cannot read: these words, the parser's text, the remedy.
BLOCK_UNREADABLE = "the provenance block cannot be read"
# The report's section of the kit's own rewrites, removals and appends.
KIT_VALUES_CHANGED = "kit values changed"
# The last line of a run stopped partway through its writes, which the next run finishes.
STOPPED_PARTWAY = (
    "--- service-index: stopped; only what the lines above name was written ---"
)


# --- what one repository declares ------------------------------------------------------------


@dataclass(frozen=True)
class Found:
    """A value a declared source gave, as its cell would hold it, and where it was read: `line`
    is None for a value found by a file's name."""

    column: str
    value: str
    path: Path
    line: int | None


@dataclass(frozen=True)
class Listed:
    """Something the team must name, pin or fill, printed as `<path[:line]>: <what>`.

    `column` is the kit column whose value the listing stands for: Language for build files that
    disagree, Test command for a labelled command or a `scripts.test` the kit cannot write,
    Produces for an interface, a GraphQL root type or a route table. `name` is the name an
    OpenAPI document or a `.proto` service declares in a form the kit cannot write. Each is None
    where it does not apply, so a construction that names only the three fields above keeps
    working. `test_data` marks an interface of a file below a test folder."""

    path: Path
    line: int | None
    what: str
    column: str | None = None
    name: str | None = None
    test_data: bool = False


@dataclass(frozen=True)
class Surface:
    """What the walk of one repository saw: folders walked, file names that matched a
    declared source, and files opened (a file used by its name only is matched, not read);
    and the read files digested for a stamp, None when the run took no digest. `hashed`
    counts every digest taken, as `read` counts every open: a file digested whose reader then
    cannot read it counts, though the stamp drops its digest."""

    folders: int
    matched: int
    read: int
    hashed: int | None = None


@dataclass(frozen=True)
class Evidence:
    """A line printed under one of the contract fields the team fills: what a declared source
    says of a contract, or that it could not be read. Never a value, never written."""

    contract: str  # the contract field it is printed under
    path: Path
    line: int | None
    what: str


@dataclass(frozen=True)
class Declared:
    """A package name a repository declares as its own, and where; `line` is None for a
    `.csproj` named by its file."""

    ecosystem: str
    name: str
    path: Path
    line: int | None


@dataclass(frozen=True)
class Dependency:
    """A package a manifest depends on, and where. A `ProjectReference` carries the project it
    points at, a path inside the workspace, in `target`."""

    ecosystem: str
    name: str
    path: Path
    line: int | None
    target: Path | None = None


@dataclass(frozen=True)
class StampRecord:
    """One record of a service's stamp, in the provenance block's own terms. `kind` is
    `FILE_RECORD` for a source file the walk found, read or by name, or `UNREAD_RECORD` for a
    file or folder the run could not read. `path` is relative to the service's folder, `/`
    between its segments, escaped (`provenance.escape`), and `.` for the folder itself or a path
    outside it. `digest` is a read file's digest as the block keeps it (`digest_file`, by the
    file's kind), None for a file counted by its name and for one the run could not read."""

    kind: str
    path: str
    digest: str | None = None


@dataclass(frozen=True)
class RepositoryIndex:
    repository: workspace.Repository
    found: tuple[Found, ...]
    listed: tuple[Listed, ...]
    unread: tuple[CouldNotMeasure, ...]  # declared sources that could not be read
    surface: Surface
    # What the listed-only sources found. They come last, each with a default, so a construction
    # that names only the five fields above keeps working.
    events: tuple[Evidence, ...] = ()  # what the AsyncAPI documents say
    not_read: tuple[
        Evidence, ...
    ] = ()  # report-only: what those sources could not read
    declared: tuple[Declared, ...] = ()
    dependencies: tuple[Dependency, ...] = ()
    # The stamp a run that writes the provenance block asks for: every source file the walk
    # found but a `tsconfig.json` with no `package.json` beside it, each read file's digest by its
    # kind, and what could not be read; files by path, then unread marks by path. `()` when no
    # stamp was asked for.
    stamp: tuple[StampRecord, ...] = ()
    # The folders that could not be listed and that the team left out by name, as `_stamp_path`
    # records them: no part of `unread`, nor of the stamp.
    left_out: tuple[str, ...] = ()

    def values(self, column: str) -> list[Found]:
        return [value for value in self.found if value.column == column]

    def cell(self, column: str) -> str:
        """The cell this repository's sources give `column`: `-` when none does."""
        values = dict.fromkeys(value.value for value in self.values(column))
        return ", ".join(values) or EMPTY


@dataclass
class _Walk:
    files: list[Path] = field(default_factory=list[Path])
    folders: int = 0
    unread: list[CouldNotMeasure] = field(default_factory=list[CouldNotMeasure])
    left_out: list[str] = field(default_factory=list[str])


def _walk(
    root: Path, inner: Collection[Path] = (), left_out: Collection[str] = ()
) -> _Walk:
    """Every file under `root` the walk reaches, in sorted order, and the folders it entered.
    It never enters a folder of `inner`, the service folders of a monorepo inside this one, so
    no file counts for two services. A folder of `left_out` itself, and none above or below it, is
    kept apart from the unread ones when it could not be listed."""
    walked = _Walk()
    skipped = frozenset(inner)

    def refused(error: OSError) -> None:
        where = Path(cast(str, error.filename)) if error.filename else root
        walked.unread.append(
            CouldNotMeasure(
                where, None, f"the folder could not be listed ({type(error).__name__})"
            )
        )

    for folder, names, files in os.walk(root, onerror=refused, followlinks=False):
        walked.folders += 1
        here = Path(folder)
        names[:] = sorted(
            name for name in names if _entered(here / name, walked, skipped)
        )
        walked.files.extend(here / name for name in sorted(files))
    if left_out:
        unread, walked.unread = walked.unread, []
        for problem in unread:
            path = _stamp_path(root, problem.path)
            if path in left_out:
                walked.left_out.append(path)
            else:
                walked.unread.append(problem)
    return walked


def _skipped(name: str) -> bool:
    """Whether no walk enters a folder of this name, on the disk or on a branch."""
    return name.startswith(".") or name in SKIPPED_FOLDERS


def _entered(folder: Path, walked: _Walk, inner: Collection[Path] = ()) -> bool:
    if _skipped(folder.name):
        return False
    if folder in inner:
        return False
    try:
        return not workspace.is_link(folder)
    except OSError as error:
        walked.unread.append(
            CouldNotMeasure(
                folder, None, f"the folder could not be read ({type(error).__name__})"
            )
        )
        return False


def _language_rank(name: str) -> int | None:
    return next(
        (
            rank
            for rank, (pattern, _) in enumerate(LANGUAGE_SOURCES)
            if fnmatch.fnmatchcase(name, pattern)
        ),
        None,
    )


@dataclass(frozen=True, order=True)
class _Hit:
    """A Language source the walk matched. Hits sort nearest first, then by the table's order,
    then by path text."""

    depth: int  # the parts of its repository-relative path: 1 in the root folder
    rank: int  # its row in LANGUAGE_SOURCES
    text: str  # its path as text, which settles a tie in byte order
    path: Path


def _is_project_file(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in PROJECT_FILES)


def _project_order(language: str) -> int:
    """Where a language's first project file stands in `PROJECT_FILES`: the order that settles
    a tie at the root. A language with no project file stands last."""
    return min(
        (
            PROJECT_FILES.index(pattern)
            for pattern, named in LANGUAGE_SOURCES
            if named == language and pattern in PROJECT_FILES
        ),
        default=len(PROJECT_FILES),
    )


def _by_count(hits: Sequence[_Hit]) -> list[tuple[str, int]]:
    """The languages of `hits` with their file counts, most files first; equal counts go to the
    language whose project file comes first in `PROJECT_FILES`, then to the language's name."""
    counts: dict[str, int] = {}
    for hit in hits:
        language = LANGUAGE_SOURCES[hit.rank][1]
        counts[language] = counts.get(language, 0) + 1
    return sorted(
        counts.items(), key=lambda item: (-item[1], _project_order(item[0]), item[0])
    )


def _shown_language(language: str) -> str:
    """The name a disagreement line gives a language: no `package.json` is opened there, so its
    count is JavaScript or TypeScript."""
    return f"{JAVASCRIPT} or {TYPESCRIPT}" if language == JAVASCRIPT else language


def _is_interface_file(name: str) -> bool:
    return (
        OPENAPI_NAME_RE.fullmatch(name) is not None
        or name.endswith(PROTO_SUFFIX)
        or name.endswith(GRAPHQL_SUFFIXES)
    )


def is_source(root: Path, path: Path) -> bool:
    """Whether the walk of the repository at `root` takes the file at `path` as a declared
    source: by its name, compared as text and exactly on every system, and for the root files
    and the lock files by its sitting directly in `root`. Nothing is opened. The path alone
    decides; a stamp and a verdict's listing count a `tsconfig.json` only beside a `package.json`
    (`_counted`)."""
    name = path.name
    if _language_rank(name) is not None or name == TSCONFIG:
        return True
    at_root = path.parent == root
    locks = {lock for lock, _ in LOCK_FILES}
    if at_root and (name in (RULES_FILE, README, MAKEFILE) or name in locks):
        return True
    return _is_interface_file(name) or ASYNCAPI_NAME_RE.fullmatch(name) is not None


def source_class(root: Path, path: Path) -> str | None:
    """The class of the file at `path` as a source of the repository at `root`, from its path
    alone: `READ` for one whose content a value reader reads (an OpenAPI document, a `.proto`
    file or a `package.json` anywhere; the root `AGENTS.md`, `README.md` and `Makefile`),
    `BY_NAME` for every other source (a Language build file, `tsconfig.json`, a root lock file,
    an AsyncAPI document, a GraphQL schema), None for a file that is no source."""
    if not is_source(root, path):
        return None
    name = path.name
    if name == PACKAGE_JSON or name.endswith(PROTO_SUFFIX):
        return READ
    if OPENAPI_NAME_RE.fullmatch(name) is not None:
        return READ
    if path.parent == root and name in (RULES_FILE, README, MAKEFILE):
        return READ
    return BY_NAME


def stamp_digest(data: bytes) -> str:
    """The digest a stamp keeps of the bytes of a read file that is digested whole (an OpenAPI
    document, a `.proto` file, the root `Makefile`): the kit's document digest, which reads each
    CRLF as LF and keeps a lone CR and a byte-order mark, cut to the provenance block's
    prefix."""
    return provenance.digest_prefix(checks.document_digest(data))


def parts_digest(parts: Mapping[str, object]) -> str:
    """The digest a stamp keeps of the parts the readers take of a file (`_file_parts`): the
    parts as JSON with sorted keys, every character outside ASCII escaped, so a lone surrogate
    in a test script cannot fail the encoding, and fixed separators, so two clones give the same
    bytes; then SHA-256 over its UTF-8 bytes, cut to the provenance block's prefix."""
    text = json.dumps(parts, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return provenance.digest_prefix(hashlib.sha256(text.encode("utf-8")).hexdigest())


def digest_file(workspace_folder: Path, root: Path, path: Path) -> str:
    """The stamp's digest of the read file at `path` of the service whose folder is `root`, by
    its kind: of the parts the value readers take for a `package.json` anywhere and for the root
    `AGENTS.md` and `README.md` (`_file_parts`, `parts_digest`), of its bytes for every other
    read file (`stamp_digest`). The write and the verdict both call it. The file is opened only
    through the workspace guard and only when it is a regular file. Could not measure, and never
    opened, when it resolves outside the workspace (the entry `_document` records for such a
    file), when it is no regular file (an open of a named pipe with no writer never returns) or
    when the system will not say what it is; could not measure when its bytes cannot be read. A
    content fault in a file digested by its parts is no failure: it gives the fixed marker's
    parts. No other exception leaves it."""
    opened = link_text.to_open(workspace_folder, path)
    if opened is None:
        raise CouldNotMeasure(path, None, OUTSIDE)
    if not workspace.is_file(opened, path):
        raise CouldNotMeasure(path, None, NOT_REGULAR)
    try:
        data = opened.read_bytes()
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be read ({type(error).__name__})"
        ) from None
    return digest_bytes(root, path, data)


def digest_bytes(root: Path, path: Path, data: bytes) -> str:
    """The digest of `digest_file`, from the bytes `data` of the read file at `path`: the one digest
    rule for a file on the disk and for the same file as git holds it on a branch."""
    if _parts_kind(root, path) is not None:
        return parts_digest(_file_parts(root, path, data))
    return stamp_digest(data)


def _parts_kind(root: Path, path: Path) -> str | None:
    """The kind tag of a file whose digest covers the parts the readers take: a `package.json`
    anywhere, or the `AGENTS.md` or `README.md` directly in the service's folder `root`; None
    for a file digested by its bytes. The name is compared as text, exactly, as the readers find
    a root file."""
    if path.name == PACKAGE_JSON:
        return PACKAGE_PARTS
    if path.parent == root and path.name in MARKDOWN_SOURCES:
        return MARKDOWN_PARTS
    return None


def _file_parts(root: Path, path: Path, data: bytes) -> dict[str, object]:
    """The parts the value readers take of the `package.json` or root Markdown file at `path`,
    read from its bytes `data` with the readers' own functions: `document_of`, as Markdown for the
    two Markdown files only, then `_json_object`, `_declares_typescript` and `_test_script` for a
    `package.json`, the last for the root one only, and `_labelled` and `_routes_part` for a
    Markdown file. A content fault (bytes that are not UTF-8 text or hold a byte `document_of`
    refuses, a code block that never closes, a `package.json` that is no JSON object) gives the
    fixed marker: `parsed` or `readable` false, no test and no routes."""
    markdown = _parts_kind(root, path) == MARKDOWN_PARTS
    try:
        document: Document | None = document_of(path, data, markdown=markdown)
    except CouldNotMeasure:
        document = None
    if markdown:
        label = None if document is None else _labelled(document)
        return {
            "kind": MARKDOWN_PARTS,
            "readable": document is not None,
            "test": None if label is None else label[1],
            "routes": [] if document is None else _routes_part(document),
        }
    package: dict[str, object] | None = None
    if document is not None:
        try:
            package = _json_object(document)
        except CouldNotMeasure:
            package = None
    at_root = path.parent == root
    return {
        "kind": PACKAGE_PARTS,
        "parsed": package is not None,
        "typescript": package is not None and _declares_typescript(package),
        "test": _test_script(package) if package is not None and at_root else None,
    }


def _counted(path: Path, names: Collection[tuple[str, str]]) -> bool:
    """Whether a stamp and a verdict's listing count the source file at `path`, given the walk's
    names (each file's folder and name, as text): every source file but a `tsconfig.json` with
    no `package.json` in its folder, which no reader uses (a `tsconfig.json` counts only in
    `_language`'s `beside`). The source rule itself stays the path's alone (`is_source`), so the
    walk, the readers and `Surface` still count such a file."""
    return path.name != TSCONFIG or (str(path.parent), PACKAGE_JSON) in names


def _stamp_path(root: Path, path: Path) -> str:
    """`path` as a stamp records it: relative to the service's folder `root`, `/` between its
    segments, escaped (`provenance.escape`); `.` for `root` itself and for a path outside it."""
    try:
        relative = path.relative_to(root)
    except ValueError:
        return provenance.FOLDER_ITSELF
    return provenance.escape(relative.as_posix())


class _Reader:
    """One repository's reads, over the walk it is handed: each value is read from a file
    opened through the guard, at most once by the value readers. A stamped index first digests
    every read file the walk found, so a read file is opened again for its values, and one the
    digest could not read is opened by no reader, though the Language still counts it by its
    name, as a run with no stamp does."""

    def __init__(
        self, workspace_folder: Path, repository: workspace.Repository, walked: _Walk
    ) -> None:
        self.workspace = workspace_folder
        self.repository = repository
        self.root = repository.path
        self.files = walked.files
        # The walk's own name text, compared exactly on every system: a root file by its name,
        # and any file by its folder and its name. `Path` membership ignores case on Windows,
        # where it would take a root `readme.md` for `README.md`.
        self.at_root = {
            path.name: path for path in walked.files if path.parent == self.root
        }
        self.named = {(str(path.parent), path.name) for path in walked.files}
        self.folders = walked.folders
        self.unread: list[CouldNotMeasure] = list(walked.unread)
        self.left_out = tuple(walked.left_out)
        # The read files the digest could not read: each has its one unread entry already.
        self.refused: set[Path] = set()
        self.found: list[Found] = []
        self.listed: list[Listed] = []
        self.documents: dict[Path, Document | None] = {}
        self.opened = 0  # files the guard let through and the reader opened
        self.packages: dict[Path, dict[str, object] | None] = {}
        # The listed-only sources keep their own lists: they never add to `unread`.
        self.events: list[Evidence] = []
        self.notes: list[Evidence] = []
        self.declared: list[Declared] = []
        self.dependencies: list[Dependency] = []

    def index(self, stamp: bool = False) -> RepositoryIndex:
        """The index; with `stamp`, every read file is digested before any value is read and
        the index carries the stamp."""
        matched = [path for path in self.files if self._is_source(path)]
        digests = self._digest(matched) if stamp else None
        readable = [path for path in matched if path not in self.refused]
        self._language(matched)
        self._rules_file()
        self._test_command()
        self._produces(readable)
        self._listed_only(readable)
        hashed = None if digests is None else len(digests)
        surface = Surface(self.folders, len(matched), self.opened, hashed)
        stamped = [path for path in matched if _counted(path, self.named)]
        return RepositoryIndex(
            self.repository,
            tuple(self.found),
            tuple(self.listed),
            tuple(self.unread),
            surface,
            tuple(self.events),
            tuple(self.notes),
            tuple(self.declared),
            tuple(self.dependencies),
            () if digests is None else self._stamp(stamped, digests),
            self.left_out,
        )

    # --- the stamp -------------------------------------------------------------------------

    def _digest(self, matched: Sequence[Path]) -> dict[Path, str]:
        """The digest of each read file of `matched` by its kind (`digest_file`), taken before
        any value is read, so a file edited between its digest and its read leaves a stamp older
        than the values: the next lookup then reads a change. A file the digest cannot read gets
        its one unread entry and is refused to every reader. A content fault in a file digested
        by its parts is no failure here: the file gets the marker's digest, and a reader that
        opens it then lists it as could not read, so the stamp keeps no digest for it (`_stamp`).
        A file counted by its name is never opened here."""
        digests: dict[Path, str] = {}
        for path in matched:
            if source_class(self.root, path) != READ:
                continue
            try:
                digests[path] = digest_file(self.workspace, self.root, path)
            except CouldNotMeasure as problem:
                self.unread.append(problem)
                self.refused.add(path)
        return digests

    def _stamp(
        self, matched: Sequence[Path], digests: Mapping[Path, str]
    ) -> tuple[StampRecord, ...]:
        """A `file` record for every source file of `matched`, the walk's source files less a
        `tsconfig.json` with no `package.json` beside it (`index`, `_counted`), with the digest
        of each read file, and an `unread` record for each path of the walk's could-not-list
        folders and of the reads that failed, once each. A file the run could not read keeps no
        digest: no value was taken from it."""
        marked = {_stamp_path(self.root, problem.path) for problem in self.unread}
        files = {_stamp_path(self.root, path): digests.get(path) for path in matched}
        return (
            *(
                StampRecord(FILE_RECORD, path, None if path in marked else files[path])
                for path in sorted(files)
            ),
            *(StampRecord(UNREAD_RECORD, path) for path in sorted(marked)),
        )

    # --- reading ---------------------------------------------------------------------------

    def _relative(self, path: Path) -> PurePosixPath:
        return PurePosixPath(path.relative_to(self.root).as_posix())

    def _is_source(self, path: Path) -> bool:
        return is_source(self.root, path)

    def _root_file(self, name: str) -> Path | None:
        """The file the walk found directly in the repository's folder under exactly `name`."""
        return self.at_root.get(name)

    def _read(self, path: Path | None) -> Document | None:
        """`_document` of `path`; None, adding no entry, when there is no such file or the
        digest could not read it."""
        if path is None or path in self.refused:
            return None
        return self._document(path)

    def _document(self, path: Path) -> Document | None:
        """The file at `path`, read once through the guard; None, with an unread entry, when
        it leaves the workspace, is no regular file or cannot be read. A file that is no regular
        file, such as a named pipe or a device, is never opened, whatever its name: an open of a
        pipe with no writer never returns. It gets one unread entry, listed under `could not
        read`, and is not counted as opened; like every answer here it is kept, so a reader
        that asks again adds no second entry. A link to nothing and a file gone since the walk
        are no regular file either and read the same, as in `digest_file`; a file whose type the
        system will not tell is listed as `the file could not be read (<error class>)` and is
        not counted either. A Markdown source that holds a code block which never closes is one
        that cannot be read; in any other source a fence line is text like any other."""
        if path in self.documents:
            return self.documents[path]
        document: Document | None = None
        try:
            opened = link_text.to_open(self.workspace, path)
            if opened is None:
                raise CouldNotMeasure(path, None, OUTSIDE)
            if not workspace.is_file(opened, path):
                raise CouldNotMeasure(path, None, NOT_REGULAR)
            self.opened += 1
            markdown = path.name in MARKDOWN_SOURCES
            document = read_document(path, opened, markdown=markdown)
        except CouldNotMeasure as problem:
            self.unread.append(problem)
        self.documents[path] = document
        return document

    def _package(self, path: Path) -> dict[str, object] | None:
        """The `package.json` at `path` as an object; None, with an unread entry, when it
        cannot be read or is no JSON object."""
        if path in self.packages:
            return self.packages[path]
        package: dict[str, object] | None = None
        document = self._document(path)
        if document is not None:
            try:
                package = _json_object(document)
            except CouldNotMeasure as problem:
                self.unread.append(problem)
        self.packages[path] = package
        return package

    # --- the values ------------------------------------------------------------------------

    def _language(self, matched: Sequence[Path]) -> None:
        hits = sorted(
            _Hit(
                len(self._relative(path).parts),
                rank,
                self._relative(path).as_posix(),
                path,
            )
            for path in matched
            if (rank := _language_rank(path.name)) is not None
        )
        if not any(fnmatch.fnmatchcase(hit.path.name, CSHARP_PROJECT) for hit in hits):
            # A solution in a repository with no project file is no C# signal: Visual Studio
            # solutions also hold Python, F# and C++ projects.
            hits = [
                hit
                for hit in hits
                if not fnmatch.fnmatchcase(hit.path.name, CSHARP_SOLUTION)
            ]
        while hits:
            root = [
                hit
                for hit in hits
                if hit.depth == 1 and _is_project_file(hit.path.name)
            ]
            pool = root or hits
            ranked = _by_count(pool)
            if (
                not root
                and len(ranked) > 1
                and ranked[0][1] <= DOMINANCE * ranked[1][1]
            ):
                counts = ", ".join(
                    f"{_shown_language(language)} {count}" for language, count in ranked
                )
                nearest = min(hits, key=lambda hit: (hit.depth, hit.text))
                self.listed.append(
                    Listed(
                        nearest.path,
                        None,
                        f"{LANGUAGE_NOT_WRITTEN}: {counts}",
                        LANGUAGE,
                    )
                )
                return
            winner = ranked[0][0]
            for hit in pool:
                if LANGUAGE_SOURCES[hit.rank][1] != winner:
                    continue
                path = hit.path
                language = winner
                if path.name == PACKAGE_JSON:
                    package = None if path in self.refused else self._package(path)
                    if package is None:
                        continue
                    # By the walk's name text, compared exactly: Path membership ignores case
                    # on Windows.
                    beside = (str(path.parent), TSCONFIG) in self.named
                    if beside or _declares_typescript(package):
                        language = TYPESCRIPT
                self.found.append(Found(LANGUAGE, language, path, None))
                return
            # None of the winner's package.json files parses: the language is decided again
            # among the other build files.
            hits = [hit for hit in hits if LANGUAGE_SOURCES[hit.rank][1] != winner]

    def _rules_file(self) -> None:
        path = self._root_file(RULES_FILE)
        if path is not None and workspace.guard(self.workspace, path).path is not None:
            value = f"{self.repository.name}/{RULES_FILE}"
            self.found.append(Found(RULES, value, path, None))

    def _test_command(self) -> None:
        for name in (RULES_FILE, README):
            path = self._root_file(name)
            document = self._read(path)
            label = None if document is None else _labelled(document)
            if path is not None and label is not None:
                self._command(label[1], path, label[0])
                return
        if self._package_test():
            return
        makefile = self._root_file(MAKEFILE)
        document = self._read(makefile)
        target = None if document is None else _make_test_target(document)
        if makefile is not None and target is not None:
            self.found.append(Found(TEST_COMMAND, "`make test`", makefile, target))

    def _package_test(self) -> bool:
        """`scripts.test` of the root `package.json`, run by the one manager a lock file
        names; True when the file declares one, written or listed. A monorepo's service folder
        with no lock file of its own reads the lock files git tracks in the repository's top
        folder, never a member's own, and its command names the folder it runs from."""
        path = self._root_file(PACKAGE_JSON)
        package = None if path is None or path in self.refused else self._package(path)
        if path is None or package is None or _test_script(package) is None:
            return False
        document = self.documents[path]
        assert document is not None  # the package parsed, so its document was read
        line = _json_line(document, ("scripts", "test"))
        managers = [
            manager for lock, manager in LOCK_FILES if self._root_file(lock) is not None
        ]
        top = self.repository.top
        if not managers and top is not None:
            managers = [
                manager
                for lock, manager in LOCK_FILES
                if lock in self.repository.top_locks and self._top_file(top / lock)
            ]
        if len(managers) == 1:
            command = f"`{managers[0]} test`"
            if top is not None:
                command = f"{command} in {self.repository.name}"
            self.found.append(Found(TEST_COMMAND, command, path, line))
        else:
            count = "no lock file names" if not managers else "several lock files name"
            what = f"scripts.test is declared, but {count} the package manager that runs it"
            self.listed.append(Listed(path, line, what, TEST_COMMAND))
        return True

    def _top_file(self, path: Path) -> bool:
        """Whether a lock file of the repository's top folder is there as a regular file, read
        by its name alone: a link, one that git holds as text too (`link_text`), or a file outside
        the workspace does not count, and one the system will not say anything of is could not
        read. It lies outside the service's folder, so no stamp records it
        (`provenance.BLIND_SPOT`)."""
        try:
            if link_text.is_link(path) or not workspace.present(path):
                return False
            opened = workspace.guard(self.workspace, path).path
            return opened is not None and workspace.is_file(opened, path)
        except CouldNotMeasure as problem:
            self.unread.append(problem)
            return False

    def _command(self, command: str, path: Path, line: int) -> None:
        """A labelled test command: written in backticks, or listed when it cannot be."""
        if UNPRINTABLE_RE.search(command):
            self.listed.append(Listed(path, line, UNPRINTABLE, TEST_COMMAND))
        elif not command.isascii():
            what = f"Test command {command}, not written: it holds a character outside ASCII"
            self.listed.append(Listed(path, line, what, TEST_COMMAND))
        elif "|" in command or "`" in command:
            what = (
                f"Test command {command}, not written: a | or a backtick would break the "
                "table cell"
            )
            self.listed.append(Listed(path, line, what, TEST_COMMAND))
        else:
            self.found.append(Found(TEST_COMMAND, f"`{command}`", path, line))

    def _produces(self, matched: Sequence[Path]) -> None:
        # Test data last: whether a real document declares a name is then known (`_interface`).
        for path in sorted(
            matched,
            key=lambda found: (
                self._in_test_data(found),
                self._relative(found).as_posix(),
            ),
        ):
            name = path.name
            if OPENAPI_NAME_RE.fullmatch(name):
                self._openapi(path)
            elif name.endswith(PROTO_SUFFIX):
                self._proto(path)
            elif name.endswith(GRAPHQL_SUFFIXES):
                self._graphql(path)
        for name in (RULES_FILE, README):
            path = self._root_file(name)
            document = self._read(path)
            if path is not None and document is not None:
                self.listed += [
                    Listed(path, line, f"name {NO_VALUE}, version {NO_VALUE}", PRODUCES)
                    for line in _route_tables(document)
                ]

    def _in_test_data(self, path: Path) -> bool:
        """Whether `path` lies below one of `TEST_FOLDERS` inside this repository; a folder
        above the repository's own never counts."""
        return any(
            folder.lower() in TEST_FOLDERS for folder in self._relative(path).parts[:-1]
        )

    def _interface(
        self, path: Path, line: int | None, name: str | None, version: str | None
    ) -> None:
        """Write `name@version` when it fits the grammar and is no test data; list it for the
        team otherwise, with the name it declares. That name keeps a value an older kit wrote
        from test data, so for test data it is left out once a real document declares it."""
        values = [value for value in (name, version) if value is not None]
        if any(UNPRINTABLE_RE.search(value) for value in values):
            self.listed.append(Listed(path, line, UNPRINTABLE, PRODUCES, name))
            return
        what = f"name {name or NO_VALUE}, version {version or NO_VALUE}"
        test_data = self._in_test_data(path)
        if test_data:
            what = f"{what}, {TEST_DATA}"
            if any(_interface_name(found.value) == name for found in self.found):
                name = None
        elif name and version and CONTRACT_REF_RE.fullmatch(f"{name}@{version}"):
            self.found.append(Found(PRODUCES, f"{name}@{version}", path, line))
            return
        self.listed.append(Listed(path, line, what, PRODUCES, name, test_data))

    def _unreadable_interface(self, path: Path, line: int | None) -> None:
        what = f"name {NO_VALUE}, version {NO_VALUE}"
        self.listed.append(Listed(path, line, what, PRODUCES))

    def _openapi(self, path: Path) -> None:
        document = self._document(path)
        if document is None:
            self._unreadable_interface(path, None)
            return
        try:
            if path.suffix == ".json":
                info = _openapi_json(document)
            else:
                info = _openapi_yaml(document)
        except CouldNotMeasure as problem:
            self.unread.append(problem)
            self._unreadable_interface(path, problem.line)
            return
        self._interface(path, info.line, info.title, info.version)

    def _proto(self, path: Path) -> None:
        document = self._document(path)
        if document is None:
            self._unreadable_interface(path, None)
            return
        try:
            version, services = _proto_services(document)
        except CouldNotMeasure as problem:
            self.unread.append(problem)
            self._unreadable_interface(path, problem.line)
            return
        for line, name in services:
            self._interface(path, line, name, version)

    def _graphql(self, path: Path) -> None:
        document = self._document(path)
        if document is None:
            self._unreadable_interface(path, None)
            return
        for line, root in _graphql_roots(document):
            what = f"name {root}, version {NO_VALUE}"
            self.listed.append(Listed(path, line, what, PRODUCES))

    # --- the listed-only sources -----------------------------------------------------------

    def _listed_only(self, matched: Sequence[Path]) -> None:
        """AsyncAPI documents and manifests, after every other read, which keep their own rules
        and their own `unread` entries. Nothing here adds to `unread`, so no run exits 2 because
        of these files."""
        for path in sorted(matched, key=lambda found: self._relative(found).as_posix()):
            name = path.name
            if ASYNCAPI_NAME_RE.fullmatch(name):
                self._asyncapi(path)
            elif name == PACKAGE_JSON:
                self._manifest(path, NPM, _npm_manifest)
            elif name == PYPROJECT:
                self._manifest(path, PYPI, _pypi_manifest)
            elif name == GO_MOD:
                self._manifest(path, GO_MODULE, _go_manifest)
            elif name.endswith(CSPROJ_SUFFIX):
                self._manifest(path, NUGET, _dotnet_manifest)

    def _note(self, contract: str, path: Path, line: int | None, what: str) -> None:
        """A report-only line under `contract`; a reason holding a control character is printed
        as `unprintable value`."""
        shown_what = UNPRINTABLE if UNPRINTABLE_RE.search(what) else what
        self.notes.append(Evidence(contract, path, line, shown_what))

    def _not_read(self, contract: str, problem: CouldNotMeasure) -> None:
        self._note(contract, problem.path, problem.line, f"{NOT_READ}: {problem.what}")

    def _soft_document(self, path: Path, contract: str) -> Document | None:
        """`path` read through the guard like `_document`, but report-only. A file `_document`
        already asked for, whether it opened or refused it, is reused with whatever that read
        reported, and nothing more; any other regular file is opened here and counted, and what
        fails is a `not read` line under `contract`, never an `unread` entry. A file that is no
        regular file, such as a named pipe or a device, is such a failure: it is never opened,
        whatever its name, and not counted, and its `not read` line says so, so the run ends and
        its exit code stays as it was. The shared `documents` cache is read here and never
        written, so a problem an existing read would report is never hidden."""
        if path in self.documents:
            return self.documents[path]
        try:
            opened = link_text.to_open(self.workspace, path)
            if opened is None:
                self._note(contract, path, None, OUTSIDE)
                return None
            if not workspace.is_file(opened, path):
                raise CouldNotMeasure(path, None, NOT_REGULAR)
            self.opened += 1
            return read_document(path, opened, markdown=False)
        except CouldNotMeasure as problem:
            self._not_read(contract, problem)
            return None

    def _asyncapi(self, path: Path) -> None:
        document = self._soft_document(path, EVENT_CONTRACTS)
        if document is None:
            return
        try:
            if path.suffix == JSON_SUFFIX:
                api = _asyncapi_json(document)
            else:
                api = _AsyncApiReader(document).read_asyncapi()
        except CouldNotMeasure as problem:
            self._not_read(EVENT_CONTRACTS, problem)
            return
        self.events += [
            Evidence(EVENT_CONTRACTS, path, said.line, _said_text(said, api.version))
            for said in api.said
        ]

    def _manifest(
        self, path: Path, ecosystem: str, read: Callable[[Document], _Manifest]
    ) -> None:
        """One manifest's own name and its dependencies; one `not read` line under the
        shared-library contracts when it does not parse. A `package.json` an earlier read already
        reported under `unread` gets no second line."""
        if path in self.packages and self.packages[path] is None:
            return
        document = self._soft_document(path, LIBRARY_CONTRACTS)
        if document is None:
            return
        try:
            manifest = read(document)
        except CouldNotMeasure as problem:
            self._not_read(LIBRARY_CONTRACTS, problem)
            return
        if manifest.declared is not None:
            name, line = manifest.declared.name, manifest.declared.line
            self.declared.append(Declared(ecosystem, name, path, line))
        self.dependencies += [
            Dependency(ecosystem, item.name, path, item.line)
            for item in manifest.dependencies
        ]
        for reference in manifest.projects:
            self._project_reference(path, reference)

    def _project_reference(self, csproj: Path, reference: _Mention) -> None:
        """A `ProjectReference`: a path inside the workspace is kept for the matching; one that
        leaves it is a report-only line, and its target is never opened."""
        include = reference.name.replace("\\", "/")
        if workspace.guard(self.workspace, include, base=csproj.parent).path is None:
            self._note(LIBRARY_CONTRACTS, csproj, reference.line, OUTSIDE)
            return
        target = Path(os.path.normpath(os.path.join(csproj.parent, include)))
        self.dependencies.append(
            Dependency(NUGET, include, csproj, reference.line, target)
        )


def index_repository(
    workspace_folder: Path,
    repository: workspace.Repository,
    stamp: bool = False,
    left_out: Collection[str] = (),
) -> RepositoryIndex:
    """What `repository`'s declared sources give, what is listed for the team, and what could
    not be read, from one walk of its folder, less the folders of `left_out` that cannot be listed;
    with `stamp`, also the stamp, each read file digested before any value is read."""
    walked = _walk(repository.path, repository.inner, left_out)
    return _Reader(workspace_folder, repository, walked).index(stamp)


def index_workspace(
    workspace_folder: Path, tracked_location: Path | None = None, stamp: bool = False
) -> tuple[RepositoryIndex, ...]:
    """Every service of the workspace indexed, the specs repository left out, a monorepo's
    service folders as `service_scan` takes them; with `stamp`, each with its stamp."""
    scan = service_scan(workspace_folder, tracked_location)
    return tuple(
        index_repository(workspace_folder, repository, stamp)
        for repository in scan.repositories
    )


def with_clone_url(index: RepositoryIndex, taken: Collection[str]) -> RepositoryIndex:
    """`index` with its service's clone URL: a value for the Clone URL column when the remote
    `team_project.remote_url` picks, cleaned by `team_project.clean_clone_url`, passes
    `team_project.check_clone_value` with the folder's name against `taken`, the entries of the
    folder the services sit in. Otherwise the cell stays `-` and the service is listed as having
    no clone URL, with the rule a refused value broke and never the value: a local path, a
    `file://` URL, no remote, two or more and none named `origin`, and a `.git` that is no
    folder, as a worktree's is. A `.git/config` that cannot be read or does not parse is a
    source the run could not read. The file is read in process and no git runs."""
    folder = index.repository.path
    config = folder / ".git" / "config"
    listed = Listed(config, None, NO_CLONE_URL, CLONE_URL)
    try:
        if not workspace.is_folder(folder / ".git") or not workspace.present(config):
            return replace(index, listed=(*index.listed, listed))
        raw = team_project.remote_url(folder)
    except CouldNotMeasure as problem:
        return replace(index, unread=(*index.unread, problem))
    cleaned = None if raw is None else team_project.clean_clone_url(raw)
    if cleaned is None:
        return replace(index, listed=(*index.listed, listed))
    refusal = team_project.check_clone_value(cleaned, index.repository.name, taken)
    if refusal is not None:
        refused = replace(listed, what=f"{NO_CLONE_URL}: {refusal}")
        return replace(index, listed=(*index.listed, refused))
    found = Found(CLONE_URL, cleaned, config, None)
    return replace(index, found=(*index.found, found))


# The line naming the git repositories one folder too deep to be services, with the fix. One may
# be none: a submodule or a dependency's checkout is named too.
NESTED = "not indexed: nested"
NESTED_FIX = "a service, clone it directly into the team folder"


def _nested_lines(child: str, names: Sequence[str], copies: Counter[str]) -> list[str]:
    """The lines on what the folder `child` holds: the repositories `names`, each named, since
    one may be a service, and the count of worktrees of each repository in `copies`."""
    lines: list[str] = []
    if len(names) == 1:
        lines.append(f"{NESTED} ({child}/{names[0]}): if it is {NESTED_FIX}")
    elif names:
        lines.append(
            f"{NESTED} ({child}): {len(names)} repositories: {', '.join(names)}: if one is "
            f"{NESTED_FIX}"
        )
    if copies:
        counted = ", ".join(f"{copies[name]} of {name}" for name in sorted(copies))
        lines.append(f"{NESTED} ({child}): worktrees: {counted}")
    return lines


def nested_repositories(workspace_folder: Path) -> list[str]:
    """The lines on the git repositories one level below a folder of the workspace that is no
    repository, no link and no dot-folder: `workspace._children` reads one level only, so such
    a repository is no service and would otherwise go unnamed. A linked worktree of a repository
    directly inside the workspace is a copy of it and never a service left out, so it is counted
    and not named. It lists folders, runs no git, and opens only the files that lead from a
    worktree to its main folder (`workspace.main_worktree`); a folder it may not list is named,
    never read as holding nothing."""
    lines: list[str] = []
    top = Path(os.path.realpath(workspace_folder))
    try:
        children = sorted(os.scandir(workspace_folder), key=lambda entry: entry.name)
    except OSError:
        return lines  # the scan of the services has already stopped the run on this
    for child in children:
        path = Path(child.path)
        try:
            if child.name.startswith(".") or workspace.is_link(path):
                continue
            if not child.is_dir(follow_symlinks=False) or workspace.present(
                path / ".git"
            ):
                continue
            inner = sorted(os.scandir(path), key=lambda entry: entry.name)
        except (OSError, CouldNotMeasure) as error:
            lines.append(f"not looked into: {child.name} ({type(error).__name__})")
            continue
        names: list[str] = []
        copies: Counter[str] = Counter()
        for entry in inner:
            nested = Path(entry.path)
            try:
                if (
                    entry.name.startswith(".")
                    or workspace.is_link(nested)
                    or not entry.is_dir(follow_symlinks=False)
                    or not workspace.present(nested / ".git")
                ):
                    continue
            except (OSError, CouldNotMeasure) as error:
                lines.append(
                    f"not looked into: {child.name}/{entry.name} ({type(error).__name__})"
                )
                continue
            main = workspace.main_worktree(nested)
            if main is not None and main.parent == top:
                copies[main.name] += 1
            else:
                names.append(entry.name)
        lines += _nested_lines(child.name, names, copies)
    return lines


# --- a monorepo's service folders ------------------------------------------------------------

# The manifest a folder must hold, as a regular file git tracks, to count for each declaration;
# a folder of the lead's list counts when git tracks a file inside it.
FOLDER_MANIFESTS: dict[str, str] = {
    workspace.PACKAGE_JSON: PACKAGE_JSON,
    workspace.PNPM_WORKSPACE: PACKAGE_JSON,
    workspace.LERNA_JSON: PACKAGE_JSON,
    workspace.PYPROJECT_TOML: PYPROJECT,
    workspace.CARGO_TOML: workspace.CARGO_TOML,
    workspace.GO_WORK: GO_MOD,
}
NO_SERVICE = (
    "the workspace holds no service repository: no folder directly inside it holds .git, "
    "apart from the specs repository"
)
NONE_CLONED = "none of the team map's services is cloned here: `team-project status` prints the clone plan"
NO_SERVICE_FOLDER = (
    "as a monorepo it lists no service folder: write them into "
    f"{workspace.SERVICE_FOLDERS_FILE}, one path or pattern per line"
)
TOP_FOLDER = "the repository's top folder, which is the team project and never a row"
# The run's section of a monorepo's service folders: each with how it was found, then the notes.
SERVICE_FOLDERS = "service folders"
# A declaration or lead's list git does not track: a member's local file, never read.
UNTRACKED = "not read: untracked"


@dataclass(frozen=True)
class _Pattern:
    text: str
    line: int | None


@dataclass(frozen=True)
class _FolderSource:
    """One source of a monorepo's service folders: its file as the run names it, the manifest a
    folder must hold to count (None for the lead's list), its patterns and its exclusions, and
    whether the tool makes the top folder a member of its own (uv)."""

    file: str
    manifest: str | None
    includes: tuple[_Pattern, ...]
    excludes: tuple[_Pattern, ...] = ()
    top_member: bool = False

    def where(self, pattern: _Pattern) -> str:
        return self.file if pattern.line is None else f"{self.file}:{pattern.line}"


def _split(
    patterns: Iterable[_Pattern],
) -> tuple[tuple[_Pattern, ...], tuple[_Pattern, ...]]:
    """Patterns and the exclusions a leading `!` marks, as npm, Yarn and pnpm read them."""
    listed = list(patterns)
    return (
        tuple(item for item in listed if not item.text.startswith("!")),
        tuple(
            _Pattern(item.text[1:], item.line)
            for item in listed
            if item.text.startswith("!")
        ),
    )


def _declaration(root: Path, name: str) -> Document | None:
    """The declaration `name` at the repository's top folder `root`, read through the guard;
    None when it is not there. Could not measure, never opened, for a link and a file that is
    no regular file."""
    path = root / name
    if not workspace.present(path):
        return None
    if link_text.is_link(path):
        raise CouldNotMeasure(path, None, "a link; it is never opened")
    opened = workspace.guard(root, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, OUTSIDE)
    if not workspace.is_file(opened, path):
        raise CouldNotMeasure(path, None, NOT_REGULAR)
    return read_document(path, opened, markdown=False)


def _strings(
    document: Document, value: object, line: int | None, what: str
) -> tuple[_Pattern, ...]:
    """`value` as patterns, each on `line`; could not measure when it is no list of strings."""
    if not isinstance(value, list) or not all(
        isinstance(item, str) for item in cast("list[object]", value)
    ):
        raise CouldNotMeasure(document.path, line, f"{what} is not a list of strings")
    return tuple(_Pattern(item, line) for item in cast("list[str]", value))


def _json_source(root: Path, name: str, key: str) -> _FolderSource | None:
    """`package.json` `workspaces`, an array or Yarn's object whose `packages` is one, or
    `lerna.json` `packages`; None when the file or the key is not there."""
    document = _declaration(root, name)
    if document is None:
        return None
    data = _json_object(document)
    if key not in data:
        return None
    line = _json_line(document, (key,))
    value = data[key]
    nested = _json_object_value(value)
    if nested is not None:
        value = nested.get("packages", [])
    includes, excludes = _split(_strings(document, value, line, f"{name} {key}"))
    return _FolderSource(name, FOLDER_MANIFESTS[name], includes, excludes)


def _pnpm_source(root: Path) -> _FolderSource | None:
    """`pnpm-workspace.yaml` `packages`, a block sequence of one-line scalars read by the
    bounded YAML reader, which refuses every other form."""
    document = _declaration(root, workspace.PNPM_WORKSPACE)
    if document is None:
        return None
    items = _YamlReader(document).sequence("packages")
    if items is None:
        return None
    includes, excludes = _split(_Pattern(text, line) for line, text in items)
    return _FolderSource(workspace.PNPM_WORKSPACE, PACKAGE_JSON, includes, excludes)


def _toml_source(
    root: Path, name: str, keys: Sequence[str], top_member: bool
) -> _FolderSource | None:
    """uv's `[tool.uv.workspace]` or Cargo's `[workspace]`: `members` and `exclude`."""
    document = _declaration(root, name)
    if document is None:
        return None
    try:
        table: object = tomllib.loads("\n".join(line.text for line in document.lines))
    except tomllib.TOMLDecodeError:
        raise CouldNotMeasure(
            document.path, None, "the file is not valid TOML"
        ) from None
    for key in keys:
        found = _json_object_value(table)
        if found is None or key not in found:
            return None
        table = found[key]
    members = _json_object_value(table)
    if members is None:
        raise CouldNotMeasure(document.path, None, f"[{'.'.join(keys)}] is not a table")
    return _FolderSource(
        name,
        FOLDER_MANIFESTS[name],
        _strings(document, members.get("members", []), None, "members"),
        _strings(document, members.get("exclude", []), None, "exclude"),
        top_member,
    )


def _go_source(root: Path) -> _FolderSource | None:
    """`go.work` `use`, one path a directive, single-line and block forms."""
    document = _declaration(root, workspace.GO_WORK)
    if document is None:
        return None
    includes: list[_Pattern] = []
    for directive in _go_directives(document):
        if directive.verb != "use":
            continue
        if len(directive.words) != 1:
            raise CouldNotMeasure(
                document.path, directive.line, "a use line that is not one path"
            )
        includes.append(_Pattern(directive.words[0], directive.line))
    return _FolderSource(workspace.GO_WORK, GO_MOD, tuple(includes))


def _lead_source(root: Path) -> _FolderSource | None:
    """The lead's list, `workspace.SERVICE_FOLDERS_FILE`: a path or pattern per line, blank
    lines and `#` comments skipped, `!` an exclusion. None when it is not there."""
    path = root / workspace.SERVICE_FOLDERS_FILE
    if not workspace.present(path):
        return None
    if link_text.is_link(path) or workspace.is_link(path.parent):
        raise CouldNotMeasure(path, None, "a link; it is never opened")
    opened = workspace.guard(root, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, OUTSIDE)
    if not workspace.is_file(opened, path):
        raise CouldNotMeasure(path, None, NOT_REGULAR)
    document = read_document(path, opened, markdown=False)
    patterns = [
        _Pattern(line.text.strip(), line.number)
        for line in document.lines
        if line.text.strip() and not line.text.strip().startswith("#")
    ]
    includes, excludes = _split(patterns)
    return _FolderSource(workspace.SERVICE_FOLDERS_FILE, None, includes, excludes)


def _declared_sources(
    root: Path,
) -> list[tuple[str, Callable[[], _FolderSource | None]]]:
    """The six declarations, each with its reader, in the order the run names them."""
    return [
        (
            workspace.PACKAGE_JSON,
            lambda: _json_source(root, workspace.PACKAGE_JSON, "workspaces"),
        ),
        (workspace.PNPM_WORKSPACE, lambda: _pnpm_source(root)),
        (
            workspace.LERNA_JSON,
            lambda: _json_source(root, workspace.LERNA_JSON, "packages"),
        ),
        (
            workspace.PYPROJECT_TOML,
            lambda: _toml_source(
                root, workspace.PYPROJECT_TOML, ("tool", "uv", "workspace"), True
            ),
        ),
        (
            workspace.CARGO_TOML,
            lambda: _toml_source(root, workspace.CARGO_TOML, ("workspace",), False),
        ),
        (workspace.GO_WORK, lambda: _go_source(root)),
    ]


@dataclass
class _Discovery:
    """What one discovery found: each folder by its path from the top folder with how it was
    found, the notes, and what stops it."""

    root: Path
    tracked: frozenset[str]
    found: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    notes: list[str] = field(default_factory=list[str])
    refused: list[CouldNotMeasure] = field(default_factory=list[CouldNotMeasure])
    folders_tracked: set[str] | None = None

    def holds_tracked(self, relative: str) -> bool:
        """Whether git tracks a file inside the folder `relative`."""
        if self.folders_tracked is None:
            self.folders_tracked = {
                "/".join(parts[:end])
                for name in self.tracked
                for parts in [name.split("/")]
                for end in range(1, len(parts))
            }
        return relative in self.folders_tracked

    def counts(self, folder: Path, relative: str, manifest: str | None) -> bool:
        """Whether the folder counts: it holds the tool's manifest as a regular file git
        tracks, or for the lead's list any file git tracks, so a member's untracked folder adds
        no row."""
        if manifest is None:
            return self.holds_tracked(relative)
        path = folder / manifest
        return (
            f"{relative}/{manifest}" in self.tracked
            and not link_text.is_link(path)
            and workspace.is_file(path)
        )


def _tracked_files(root: Path) -> frozenset[str]:
    """The paths git tracks under `root`, relative to it: one `git ls-files` in the team
    project only. Could not measure when git cannot say."""
    try:
        # The setting may lead git to a program that the repository names, in place of a transport it
        # does not have (`_git_environment`).
        listed = _git(root, "-c", "help.autocorrect=0", "ls-files", "-z")
    except _Stop as stop:
        raise CouldNotMeasure(
            root, None, f"the files git tracks could not be listed: {stop}"
        ) from None
    if listed.returncode != 0:
        raise CouldNotMeasure(
            root,
            None,
            f"the files git tracks could not be listed (git ls-files exited "
            f"{listed.returncode})",
        )
    return frozenset(name for name in listed.stdout.split("\0") if name)


def _refusals(source: _FolderSource, root: Path) -> list[CouldNotMeasure]:
    """A could-not-measure entry for each pattern of `source` the check refuses, before any
    folder is listed."""
    path = root / source.file
    return [
        CouldNotMeasure(
            path,
            pattern.line,
            f"{'the exclusion' if pattern in source.excludes else 'the pattern'} "
            f"{pattern.text} is refused: {refusal}",
        )
        for pattern in (*source.includes, *source.excludes)
        if (refusal := workspace.pattern_refusal(pattern.text)) is not None
    ]


def _bound(path: Path, line: int | None, what: str) -> CouldNotMeasure:
    return CouldNotMeasure(
        path,
        line,
        f"{what}; nothing is written and no list is cut short: narrow the pattern, or list "
        f"the service folders in {workspace.SERVICE_FOLDERS_FILE}",
    )


def _expand(found: _Discovery, source: _FolderSource) -> None:
    """Each folder `source` names, after its exclusions, that counts; the top folder and every
    link met are noted, and so is each line of the lead's list that names no folder git tracks,
    with the on-disk spelling when a folder differs from it only in case. Stops at either bound
    with could not measure naming the pattern."""
    root = found.root
    excluded = [workspace.pattern_parts(item.text) for item in source.excludes]
    skipped = frozenset(name for name in SKIPPED_FOLDERS if not name.startswith("."))
    if source.top_member:
        found.notes.append(f"{source.file}: uv makes {TOP_FOLDER}")
    for pattern in source.includes:
        where = source.where(pattern)
        parts = workspace.pattern_parts(pattern.text)
        try:
            expansion = workspace.expand_pattern(root, parts, skipped)
        except workspace.ListingBound:
            raise _bound(
                root / source.file,
                pattern.line,
                f"the pattern {pattern.text} lists more than "
                f"{workspace.MAX_LISTED:,} folders, the bound of one pattern",
            ) from None
        found.notes += [
            f"{where}: {pattern.text} meets the link {link}; a link is never entered"
            for link in expansion.links
        ]
        named = False
        for folder in expansion.folders:
            if folder == root:
                found.notes.append(f"{where}: {pattern.text} names {TOP_FOLDER}")
                named = True
                continue
            relative = folder.relative_to(root).as_posix()
            if any(
                workspace.path_matches(parts_out, relative.split("/"))
                for parts_out in excluded
            ):
                named = True
                continue
            if workspace.guard(root, folder).path is None:
                found.refused.append(
                    CouldNotMeasure(
                        root / source.file,
                        pattern.line,
                        f"{relative} resolves outside the repository; it is refused",
                    )
                )
                continue
            if not found.counts(folder, relative, source.manifest):
                continue
            named = True
            found.found.setdefault(relative, []).append(f"{where} {pattern.text}")
            if len(found.found) > workspace.MAX_FOUND:
                raise _bound(
                    root / source.file,
                    pattern.line,
                    f"the pattern {pattern.text} takes the service folders found past "
                    f"{workspace.MAX_FOUND:,}, the bound of one discovery",
                )
        if source.manifest is None and not named:
            found.notes.append(_names_no_folder(root, where, pattern.text, parts))


def _names_no_folder(root: Path, where: str, pattern: str, parts: Sequence[str]) -> str:
    """The note on a line of the lead's list that names no folder git tracks: so a typo, or a
    folder named with another case, is never dropped silently."""
    said = f"{where}: {pattern} names no folder git tracks; it adds no row"
    spelled = workspace.case_spelling(root, parts)
    return said if spelled is None else f"{said}; on disk it is spelled {spelled}"


def _one_refusal(refused: Sequence[CouldNotMeasure], root: Path) -> CouldNotMeasure:
    """The first refusal, with every later one named after it, so one stop names them all."""
    first, *rest = refused
    later = "".join(f"; {problem.render(root)}" for problem in rest)
    return CouldNotMeasure(first.path, first.line, f"{first.what}{later}")


def discover_service_folders(
    root: Path, tracked: frozenset[str] | None = None
) -> tuple[tuple[workspace.Repository, ...], tuple[str, ...]]:
    """A monorepo's service folders, from the lead's list when the repository whose top folder
    is `root` holds one, else from its workspace declarations, each read with the parser the kit
    already has; and the lines the run prints of them: each folder with how it was found, then
    the notes (a declaration git does not track, a declaration the lead's list left unread, the
    top folder named, a link met, a line of the list that names no folder git tracks). Only a
    list or a declaration git tracks is read: one a member has only in their clone is named
    `not read: untracked` and changes no row. `tracked` is what git tracks under `root`, listed
    here when not given. Every pattern is checked before any folder is listed, expanded inside
    the repository, and a folder counts only when it holds the tool's manifest as a regular file
    git tracks. Could not measure, naming each, for a declaration it cannot read, a refused
    pattern, and either bound reached; nothing is ever cut short. Each folder carries the other
    folders found inside it, which its walk skips, and the top folder with the lock files git
    tracks there, which its test command reads."""
    tracked = _tracked_files(root) if tracked is None else tracked
    untracked = [
        name
        for name in (workspace.SERVICE_FOLDERS_FILE, *workspace.DECLARATION_FILES)
        if workspace.present(root / name) and name not in tracked
    ]
    refused: list[CouldNotMeasure] = []
    notes = [f"{name}: {UNTRACKED}; it changes no row" for name in untracked]
    sources: list[_FolderSource] = []
    try:
        lead = (
            None if workspace.SERVICE_FOLDERS_FILE in untracked else _lead_source(root)
        )
    except CouldNotMeasure as problem:
        lead, refused = None, [problem]
    if lead is not None or refused:
        sources += [] if lead is None else [lead]
        notes += [
            f"{name}: not read: {workspace.SERVICE_FOLDERS_FILE} is the only source"
            for name in workspace.DECLARATION_FILES
            if name not in untracked and workspace.present(root / name)
        ]
    else:
        for name, read in _declared_sources(root):
            if name in untracked:
                continue
            try:
                source = read()
            except CouldNotMeasure as problem:
                refused.append(problem)
                continue
            if source is not None:
                sources.append(source)
    for source in sources:
        refused += _refusals(source, root)
    if refused:
        raise _one_refusal(refused, root)
    found = _Discovery(root, tracked)
    for source in sources:
        _expand(found, source)
    if found.refused:
        raise _one_refusal(found.refused, root)
    names = sorted(found.found)
    locks = tuple(lock for lock, _ in LOCK_FILES if lock in tracked)
    repositories = tuple(
        workspace.Repository(
            name,
            root / name,
            tuple(root / other for other in names if other.startswith(f"{name}/")),
            root,
            locks,
        )
        for name in names
    )
    lines = [f"{name}: from {', '.join(found.found[name])}" for name in names]
    return repositories, (*lines, *notes, *found.notes)


def service_scan(
    workspace_folder: Path, tracked_location: Path | None = None
) -> workspace.WorkspaceScan:
    """The workspace's services, as every reader takes them: its child repositories
    (`workspace.scan_workspace`), or a monorepo's service folders (`discover_service_folders`,
    which reads only such files as git tracks and names the others) where the tracked location
    is the workspace folder and either git tracks the lead's list there
    (`team_project.service_list_tracked`), whatever repository sits inside it, or none sits
    directly inside it and it holds a file that may name its service folders
    (`workspace.declares_service_folders`). A declaration left unread because a repository sits
    inside and no such list is there is named by the run (`team_project.declaration_not_read`).
    Could not measure as either is.

    Known limit: a parent-layout team project whose own root declares service folders (a
    `workspaces` key in a `package.json` it commits, say) reads as a monorepo while no service
    repository is cloned beside it yet, and as the parent layout once one is: the two layouts
    are told apart by the child repositories alone."""
    scan = workspace.scan_workspace(workspace_folder, tracked_location)
    if (
        tracked_location is None
        or not workspace.same_path(tracked_location, workspace_folder)
        or not workspace.declares_service_folders(workspace_folder)
        or (
            scan.repositories
            and not team_project.service_list_tracked(workspace_folder)
        )
    ):
        return scan
    repositories, lines = discover_service_folders(workspace_folder)
    return replace(scan, repositories=repositories, service_folders=lines)


SERVICES_ABOVE = (
    "the services sit in the folder above {name}, as the Spec location line here says; "
    "give that folder as --workspace"
)


def services_are_here(
    workspace_folder: Path,
    block: workspace.MarkedBlock,
    rows: Iterable[TeamMapRow],
    scan: workspace.WorkspaceScan,
) -> None:
    """Could not measure when `workspace_folder` is the specs repository, which holds the team map's
    `block` and none of its services: the map says that they sit beside it, so a service that `scan`
    does not find there is not a missing one. A map with no Spec location line, and a folder that
    holds a service of the map whatever that line says, are judged as they are."""
    if {row.service for row in rows} & {found.name for found in scan.repositories}:
        return
    try:
        services = team_project.services_folder(block)
    except CouldNotMeasure:
        return
    if not workspace.same_path(services, workspace_folder):
        what = SERVICES_ABOVE.format(name=workspace_folder.name)
        raise CouldNotMeasure(block.path, None, what)


# --- each service's freshness ----------------------------------------------------------------

# What makes a `file` record of the provenance block disagree with the source classes, which
# only this module knows: the block is then one no verdict can be read from.
READ_WITHOUT_DIGEST = "a read file with no digest and no unread record of its path"
BY_NAME_WITH_DIGEST = "a file counted by its name with a digest"
NO_SOURCE_RECORD = "a file record whose path is no source file"


@link_text.one_run()
def verdicts(
    workspace_folder: Path,
    block: workspace.MarkedBlock,
    services: Sequence[str],
    scan: workspace.WorkspaceScan | None = None,
    *,
    map_folder: Path | None = None,
) -> dict[str, provenance.Judged]:
    """The freshness of each of `services`, keyed in the order given and once each, judged from
    the provenance block of the file that holds the team map's `block`, from the files on disk now
    and from the service's shared branch as this machine last fetched it. `scan` is the
    workspace's scan when the caller already holds one; else the workspace is scanned with
    `block`'s tracked location, so the specs repository is never a service.

    `map_folder` is for a map in an extra checkout of the team project, which has no service in it
    or beside it: the map file is read, and named, within that folder, and the services are those of
    `workspace_folder`, where the main checkout has them. Such a caller gives `scan` too, made with
    the main checkout, since `block`'s tracked location is the extra one.

    What holds for the whole map is decided first, the same for every service: `block` stands in
    `AGENTS.md` (the old layout); the map file holds no provenance block; or the block cannot be
    read, because the parser refuses one of its lines or a `file` record disagrees with the
    source classes (a read file with no digest and no `unread` record of its path, a file counted
    by its name with a digest, a path the source rule does not accept), named by the map file as
    the run shows it and the line. Then a service's folder is the repository the scan carries
    under its name, never a path built from the name, and its entry is the block's. The folder
    is walked as a write walks it, with the same source rule, and the facts go to
    `provenance.compare`.

    The shared branch (`shared_branch.read`) is asked, and its files go through the same rules to
    the same `provenance.compare`, for a service that has a repository of its own with a remote
    named `origin`, and whose clone gave a verdict other than `unknown`: also when the clone
    agrees with the map, since only the branch can then say that the map is behind. A monorepo is
    not asked: its map and its services are one commit, so an old clone's map is as old as its
    files.

    Besides the map file, the only files opened are the stamped files the stamp holds a digest
    for that the walk lists and that no `unread` record covers, each through the workspace guard
    and only when it is a regular file (`digest_file`). That guard bounds the workspace, not the
    service's folder: a stamped path that is a link to a file elsewhere in the workspace is
    followed as far as the workspace boundary, as the write follows it, and one that leaves the
    workspace is never opened. A file the stamp holds no digest for, a file it does not list,
    and a path read from the block are never opened. Nothing is printed or written, and git is the
    only program that runs, with the read-only commands of `git_objects` that fetch nothing.

    Only the failures that give a reason for `unknown` are caught: a refusal of the block at a
    line, a folder the walk cannot list, and a file whose digest cannot be taken now. Any other
    exception leaves this function, a refusal of the map file with no line and a workspace that
    cannot be scanned included, so no defect of the kit reads as a verdict."""
    whole_map, entries = _whole_map(map_folder or workspace_folder, block)
    clones = {} if whole_map else _clones_or_none(map_folder or workspace_folder, block)
    folders: dict[str, workspace.Repository] = {}
    if whole_map is None and services:
        if scan is None:
            scan = service_scan(workspace_folder, block.tracked_location)
        folders = {repository.name: repository for repository in scan.repositories}
    judged: dict[str, provenance.Judged] = {}
    for service in dict.fromkeys(services):
        repository, entry = folders.get(service), entries.get(service)
        if whole_map is not None:
            facts = whole_map
        elif repository is None:
            facts = provenance.Facts(folder_found=False)
        elif entry is None:
            facts = provenance.Facts(folder_found=True)
        else:
            left_out = _left_out_of(clones, service)
            entry = clone_facts.without_unread(entry, left_out)
            facts = _facts(workspace_folder, repository, entry, left_out)
        verdict = provenance.compare(service, facts)
        shared = None
        if (
            repository is not None
            and repository.top is None
            and entry is not None
            and verdict.state is not provenance.State.UNKNOWN
        ):
            shared = _shared(repository, entry)
        judged[service] = provenance.Judged(verdict, shared)
    return judged


def _clones_or_none(
    map_folder: Path, block: workspace.MarkedBlock
) -> dict[str, clone_facts.Clone]:
    """The clones block beside the team map `block`, or nothing for one that does not read: then no
    folder is left out, and a write names the line."""
    try:
        return clone_facts.read(map_folder, block.path)
    except CouldNotMeasure:
        return {}


def _left_out_of(
    clones: Mapping[str, clone_facts.Clone], service: str
) -> tuple[str, ...]:
    clone = clones.get(service)
    return () if clone is None else tuple(item.path for item in clone.left_out)


def _shared(
    repository: workspace.Repository, entry: provenance.Entry
) -> provenance.Shared | None:
    """What the shared branch says of the service `repository`: the map's entry for it compared, by
    the rules of `compare`, with the files that branch holds (`_branch_facts`), or why nothing can
    be said. None when it has no shared branch."""
    branch = shared_branch.read(repository.path, Path(repository.name))
    if branch is None:
        return None
    if isinstance(branch, shared_branch.NotKnown):
        return provenance.Shared(here=branch.here, reason=branch.reason)
    reason = ""
    try:
        facts = _branch_facts(branch, repository.path, entry)
        verdict = provenance.compare(repository.name, facts)
        if verdict.reason is provenance.Reason.NOTHING_TO_COMPARE:
            # The map records no file and the branch holds none: they say the same.
            verdict = provenance.Verdict(repository.name, provenance.State.UNCHANGED)
    except shared_branch.NotWhole as problem:
        verdict, reason = None, str(problem)
    return provenance.Shared(branch.name, branch.here, branch.fetched, verdict, reason)


def _branch_facts(
    branch: shared_branch.Branch, root: Path, entry: provenance.Entry
) -> provenance.Facts:
    """`_facts` of the files the branch holds: the same walk rule, source rule and digests, over
    git's list of its files, nothing read from the disk. A submodule, and a link that cannot be
    followed for certain, count as folders that cannot be listed; a file whose checkout may hold
    other bytes than git does counts as one that cannot be read, also where git's bytes are the
    stamp's, since a fresh clone would then hold others."""
    walked: dict[str, Path] = {}
    unlisted: set[str] = set()
    for name, held in branch.files.items():
        parts = name.split("/")
        submodule = held.mode == shared_branch.SUBMODULE
        if any(_skipped(folder) for folder in (parts if submodule else parts[:-1])):
            continue
        if submodule:
            unlisted.add(_stamp_path(root, root / name))
        else:
            walked[name] = root / name
    targets = branch.targets(
        name for name, path in walked.items() if is_source(root, path)
    )
    # The names of source files only: the one name `_counted` looks for is a source's, and a link
    # to a folder, which `targets` leaves out, is no file of that name. Whether a link that cannot
    # be followed is one is not known, so neither is whether the file beside it counts.
    maybe = {(str(walked[name].parent), walked[name].name) for name in targets}
    sure = {
        (str(walked[name].parent), walked[name].name)
        for name, target in targets.items()
        if target is not None
    }
    # Each source file the branch lists, by its escaped path: its path, and the file git reads for
    # it, which is another one for a link.
    listed: dict[str, tuple[Path, str]] = {}
    for name, target in targets.items():
        if not _counted(walked[name], maybe):
            continue
        escaped = _stamp_path(root, walked[name])
        if target is None or not _counted(walked[name], sure):
            unlisted.add(escaped)
        else:
            listed[escaped] = walked[name], target
    stamped = {
        escaped: listed[escaped]
        for escaped, file in entry.files.items()
        if escaped in listed
        and file.digest is not None
        and not _waits(escaped, entry.unread)
    }
    rewritten = branch.rewritten(target for _, target in stamped.values())
    content = branch.content(
        target for _, target in stamped.values() if target not in rewritten
    )
    digests = {
        escaped: digest_bytes(root, path, content[target])
        if target in content
        else None
        for escaped, (path, target) in stamped.items()
    }
    return provenance.Facts(
        folder_found=True,
        entry=entry,
        listed=frozenset(listed),
        unlisted=frozenset(unlisted),
        digests=digests,
    )


def _whole_map(
    map_folder: Path, block: workspace.MarkedBlock
) -> tuple[provenance.Facts | None, Mapping[str, provenance.Entry]]:
    """The facts every service shares when a reason holds for the whole map, else None and the
    block's entries by service. The map file is opened only within `map_folder`. A refusal of the
    block names the map file as the run shows it and the line; one that names no line is no reason
    of the list and is raised again."""
    if not block.in_map_file:
        return provenance.Facts(whole_map=provenance.Reason.OLD_LAYOUT), {}
    try:
        entries = provenance.read(map_folder, block.path)
        if entries is None:
            return provenance.Facts(whole_map=provenance.Reason.NO_BLOCK), {}
        _disagreeing(block.path, entries)
    except CouldNotMeasure as refused:
        if refused.line is None:
            raise
        where = shown(refused.path, map_folder)
        defect = provenance.BlockDefect(where, refused.line, refused.what)
        return provenance.Facts(whole_map=defect), {}
    return None, entries


def _disagreeing(map_file: Path, entries: Mapping[str, provenance.Entry]) -> None:
    """Could not measure at the first `file` record, in the block's order, that contradicts the
    class the source classes give its path alone: a read file with no digest and no `unread`
    record of exactly its path, a file counted by its name with a digest, or a path that is no
    source file. Such a stamp was written under another table, so no verdict may be read from
    it."""
    for entry in entries.values():
        for escaped, stamped in entry.files.items():
            what = _disagreement(escaped, stamped.digest, entry.unread)
            if what is not None:
                raise CouldNotMeasure(map_file, stamped.line, what)


def _disagreement(
    escaped: str, digest: str | None, unread: Sequence[str]
) -> str | None:
    """What makes the `file` record of the escaped path `escaped` with `digest` disagree with
    the source classes, None when nothing does; `unread` holds its entry's `unread` paths. The
    path is built from the record's text to be classed by its names, never to be opened."""
    name = provenance.unescape(escaped).decode("utf-8", "surrogateescape")
    kind = source_class(Path(), Path(*name.split("/")))
    if kind is None:
        return NO_SOURCE_RECORD
    if kind == READ and digest is None and escaped not in unread:
        return READ_WITHOUT_DIGEST
    if kind == BY_NAME and digest is not None:
        return BY_NAME_WITH_DIGEST
    return None


def _facts(
    workspace_folder: Path,
    repository: workspace.Repository,
    entry: provenance.Entry,
    left_out: Collection[str] = (),
) -> provenance.Facts:
    """What the verdict of the service `repository`, whose block entry is `entry`, is computed
    from: the walk's source files, a write's walk (the service folders inside it skipped, as in
    a monorepo), less a `tsconfig.json` with no `package.json`
    beside it as a write leaves it out (`_counted`), and the folders it could not list, by
    escaped path as a stamp records them; and the digest now of each stamped file with a digest
    that the walk lists, taken by its kind as a write takes it (`digest_file`), None for one
    that cannot be read now. A content fault in a file digested by its parts gives the marker's
    digest, not None. A file under a path an `unread` record names waits for a write and is not
    opened. A folder of `left_out` that cannot be listed is no such folder."""
    root = repository.path
    walked = _walk(root, repository.inner, left_out)
    names = {(str(path.parent), path.name) for path in walked.files}
    listed = {
        _stamp_path(root, path): path
        for path in walked.files
        if is_source(root, path) and _counted(path, names)
    }
    digests: dict[str, str | None] = {}
    for escaped, stamped in entry.files.items():
        path = listed.get(escaped)
        if path is None or stamped.digest is None or _waits(escaped, entry.unread):
            continue
        try:
            digests[escaped] = digest_file(workspace_folder, root, path)
        except CouldNotMeasure:
            digests[escaped] = None
    return provenance.Facts(
        folder_found=True,
        entry=entry,
        listed=frozenset(listed),
        unlisted=frozenset(
            _stamp_path(root, problem.path) for problem in walked.unread
        ),
        digests=digests,
    )


def _waits(escaped: str, marks: Iterable[str]) -> bool:
    """Whether the escaped path is one an `unread` record names or lies inside one; `.`, the
    service's folder itself, holds every path."""
    return any(
        mark in (provenance.FOLDER_ITSELF, escaped) or escaped.startswith(f"{mark}/")
        for mark in marks
    )


# --- the line readers ------------------------------------------------------------------------

# Neither two runs of spaces side by side nor a command that may end in one, so no run of spaces is
# rescanned from each of its positions (quadratic on a long one).
LABEL_RE = re.compile(
    r"[ \t]*(?:(?:[-*+]|[0-9]+[.)])[ \t]*)?Test command:[ \t]*"
    r"(?P<command>(?:[^ \t](?:.*[^ \t])?)?)[ \t]*"
)
BACKTICKED_RE = re.compile(r"(?P<ticks>`+)\s*(?P<inner>.*?)\s*(?P=ticks)")
# A `test` target among a rule's targets: `test:` or `check test::`, never `test := x`.
MAKE_TEST_RE = re.compile(r"(?:[^\s:=#]+[ \t]+)*test(?:[ \t]+[^\s:=#]+)*[ \t]*:(?!:?=)")


def _labelled(document: Document) -> tuple[int, str] | None:
    """The first `Test command:` line with a command, and the command; fenced lines count."""
    for line in document.lines:
        match = LABEL_RE.fullmatch(line.text)
        if match is None:
            continue
        command = match["command"]
        ticked = BACKTICKED_RE.fullmatch(command)
        if ticked is not None:
            command = ticked["inner"]
        if command:
            return line.number, command
    return None


def _make_test_target(document: Document) -> int | None:
    return next(
        (line.number for line in document.lines if MAKE_TEST_RE.match(line.text)), None
    )


def _routes_sections(document: Document) -> Iterator[Section]:
    """Each section, at levels 1 to 6, whose heading holds "Routes", over the readers' parse with
    its fenced flags: where the route tables are read, and the parts digest's Routes part."""
    for level in range(1, 7):
        for section in sections(document.lines, level):
            if ROUTES_WORD in section.heading.text:
                yield section


def _route_tables(document: Document) -> list[int]:
    """The header line of each Method and Path table under a heading that holds "Routes"."""
    found: list[int] = []
    for section in _routes_sections(document):
        found += [
            line for line in _method_path_headers(section.lines) if line not in found
        ]
    return sorted(found)


def _routes_part(document: Document) -> list[str]:
    """The parts digest's Routes part: the text of every line inside a Routes section, in
    document order, each line once where sections overlap, without its number."""
    inside = {
        line.number: line.text
        for section in _routes_sections(document)
        for line in section.lines
    }
    return [inside[number] for number in sorted(inside)]


def _method_path_headers(lines: Sequence[SourceLine]) -> Iterator[int]:
    for header, delimiter in zip(lines, lines[1:], strict=False):
        if header.fenced or delimiter.fenced or "|" not in header.text:
            continue
        if DELIMITER_ROW_RE.fullmatch(delimiter.text) is None:
            continue
        text = header.text.strip().removeprefix("|")
        if text.endswith("|") and not text.endswith("\\|"):
            text = text[:-1]
        columns = {cell.strip() for cell in UNESCAPED_PIPE_RE.split(text)}
        if all(column in columns for column in ROUTE_COLUMNS):
            yield header.number


GRAPHQL_ROOT_RE = re.compile(
    r"\s*(?:extend\s+)?type\s+(?P<name>Query|Mutation|Subscription)(?![A-Za-z0-9_])"
)


def _graphql_roots(document: Document) -> Iterator[tuple[int, str]]:
    """Each root type declared, with its line; lines inside a block string are text."""
    in_string = False
    for line in document.lines:
        if not in_string:
            match = GRAPHQL_ROOT_RE.match(line.text)
            if match is not None:
                yield line.number, match["name"]
        if line.text.count('"""') % 2:
            in_string = not in_string


# --- .proto ----------------------------------------------------------------------------------

PROTO_KEYWORD_RE = re.compile(r"\s*(?P<word>package|service)(?![\w.])")
PROTO_PACKAGE_RE = re.compile(
    r"\s*package\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\s*\.\s*[A-Za-z_][A-Za-z0-9_]*)*)\s*;\s*"
)
PROTO_SERVICE_RE = re.compile(
    r"\s*service\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*(?:\{.*)?"
)
VERSION_SEGMENT_RE = re.compile(r"v[0-9][A-Za-z0-9_]*")


def _proto_services(document: Document) -> tuple[str | None, list[tuple[int, str]]]:
    """The package's version segment (None when it has none) and each service with its line.

    A `package` or `service` line that does not parse, or a second `package` line, is could
    not measure: the services could not be named with their version."""
    package: str | None = None
    services: list[tuple[int, str]] = []
    code = _without_comments([line.text for line in document.lines])
    for line, text in zip(document.lines, code, strict=True):
        keyword = PROTO_KEYWORD_RE.match(text)
        if keyword is None:
            continue
        if keyword["word"] == "package":
            parsed = PROTO_PACKAGE_RE.fullmatch(text)
            if parsed is None:
                raise CouldNotMeasure(
                    document.path, line.number, "the package line does not parse"
                )
            if package is not None:
                raise CouldNotMeasure(
                    document.path, line.number, "a second package line"
                )
            package = re.sub(r"\s+", "", parsed["name"])
            continue
        parsed = PROTO_SERVICE_RE.fullmatch(text)
        if parsed is None:
            raise CouldNotMeasure(
                document.path, line.number, "a service line does not parse"
            )
        services.append((line.number, parsed["name"]))
    segments = [] if package is None else package.split(".")
    versions = [part for part in segments if VERSION_SEGMENT_RE.fullmatch(part)]
    return (versions[-1] if versions else None), services


def _without_comments(lines: Sequence[str]) -> list[str]:
    """Each line with its `//` and `/* */` comments blanked out; a string's text is kept."""
    kept_lines: list[str] = []
    in_comment = False
    for text in lines:
        kept: list[str] = []
        quote: str | None = None
        index = 0
        while index < len(text):
            char = text[index]
            if in_comment:
                if text.startswith("*/", index):
                    in_comment = False
                    index += 2
                else:
                    index += 1
                continue
            if quote is not None:
                kept.append(char)
                if char == "\\" and index + 1 < len(text):
                    kept.append(text[index + 1])
                    index += 2
                    continue
                if char == quote:
                    quote = None
                index += 1
                continue
            if text.startswith("//", index):
                break
            if text.startswith("/*", index):
                in_comment = True
                kept.append(" ")
                index += 2
                continue
            if char in "\"'":
                quote = char
            kept.append(char)
            index += 1
        kept_lines.append("".join(kept))
    return kept_lines


# --- JSON ------------------------------------------------------------------------------------

JSON_SPACE_RE = re.compile(r"[ \t\n\r]*")


def _json_object(document: Document) -> dict[str, object]:
    """The document parsed as one JSON object; could not measure otherwise."""
    text = "\n".join(line.text for line in document.lines)
    try:
        data: object = json.loads(text)
    except json.JSONDecodeError as error:
        raise CouldNotMeasure(
            document.path, error.lineno, "the file is not valid JSON"
        ) from None
    except (ValueError, RecursionError) as error:
        raise CouldNotMeasure(
            document.path,
            None,
            f"the file could not be parsed ({type(error).__name__})",
        ) from None
    parsed = _json_object_value(data)
    if parsed is None:
        raise CouldNotMeasure(document.path, None, "the file is not a JSON object")
    return parsed


def _json_object_value(value: object) -> dict[str, object] | None:
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def _declares_typescript(package: Mapping[str, object]) -> bool:
    return any(
        TYPESCRIPT_PACKAGE in (_json_object_value(package.get(key)) or {})
        for key in DEPENDENCY_KEYS
    )


def _test_script(package: Mapping[str, object]) -> str | None:
    """`scripts.test` of a parsed `package.json` when it is a string, the one form the Test
    command reader takes; None otherwise."""
    scripts = _json_object_value(package.get("scripts"))
    test = None if scripts is None else scripts.get("test")
    return test if isinstance(test, str) else None


def _json_line(document: Document, keys: Sequence[str]) -> int | None:
    """The line of the member `keys` names, nested object by object, in a document that
    parsed; None when a key is not there. `json` keeps no positions, so the members are walked
    once more with the decoder; a repeated key resolves to its last copy, as `json` does."""
    text = "\n".join(line.text for line in document.lines)
    decoder = json.JSONDecoder()
    start = _space(text, 0)
    offset: int | None = None
    for key in keys:
        members = _json_members(decoder, text, start)
        if key not in members:
            return None
        offset, start = members[key]
    return None if offset is None else text.count("\n", 0, offset) + 1


def _json_members(
    decoder: json.JSONDecoder, text: str, start: int
) -> dict[str, tuple[int, int]]:
    """Each member of the JSON object at `start`: the offset of its key and of its value."""
    members: dict[str, tuple[int, int]] = {}
    if not text.startswith("{", start):
        return members
    index = _space(text, start + 1)
    while not text.startswith("}", index):
        key, after = cast("tuple[object, int]", decoder.raw_decode(text, index))
        value_start = _space(text, _space(text, after) + 1)
        _, end = cast("tuple[object, int]", decoder.raw_decode(text, value_start))
        if isinstance(key, str):
            members[key] = (index, value_start)
        index = _space(text, end)
        if text.startswith(",", index):
            index = _space(text, index + 1)
    return members


def _space(text: str, index: int) -> int:
    match = JSON_SPACE_RE.match(text, index)
    return index if match is None else match.end()


def _json_member_lines(document: Document, keys: Sequence[str]) -> dict[str, int]:
    """The line of each member of the object `keys` names, in a document that parsed, from one
    walk of that object however many members it has (`_json_line` walks from the top for every
    member it is asked about); empty when the object is not there."""
    text = "\n".join(line.text for line in document.lines)
    decoder = json.JSONDecoder()
    start = _space(text, 0)
    for key in keys:
        members = _json_members(decoder, text, start)
        if key not in members:
            return {}
        start = members[key][1]
    # Each line starts one character after the end of the line above it (the join's newline).
    starts = list(
        itertools.accumulate((len(line.text) + 1 for line in document.lines), initial=0)
    )
    return {
        key: bisect.bisect_right(starts, offset)
        for key, (offset, _) in _json_members(decoder, text, start).items()
    }


# --- OpenAPI ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Info:
    line: int | None  # the `info` key's line; None when the file has no `info`
    title: str | None
    version: str | None


def _openapi_json(document: Document) -> _Info:
    data = _json_object(document)
    if "info" not in data:
        return _Info(None, None, None)
    line = _json_line(document, ("info",))
    info = _json_object_value(data["info"])
    if info is None:
        raise CouldNotMeasure(document.path, line, "info is not a JSON object")
    values: list[str | None] = []
    for key in ("title", "version"):
        value = info.get(key)
        if value is not None and not isinstance(value, str):
            raise CouldNotMeasure(document.path, line, f"info.{key} is not a string")
        values.append(value)
    return _Info(line, values[0], values[1])


# A plain key takes a run of spaces whole and only before a character that may continue it, and
# a value neither starts nor ends with a space or tab, so no run of spaces is rescanned from each
# of its positions (quadratic on a long one); what each group holds is unchanged.
_KEY_TAIL = r"(?:[^# \t]|[ \t]++(?=[^ \t#]))*?"
YAML_KEY_RE = re.compile(
    r"(?P<key>\"[^\"]*\"|'[^']*'|[^\s#'\"\-?:,\[\]{}&*!|>%@`]"
    + _KEY_TAIL
    + r"|-[^\s#]"
    + _KEY_TAIL
    + r")[ \t]*:(?:[ \t]+(?P<value>(?:[^ \t](?:.*[^ \t])?)?))?[ \t]*"
)
YAML_SINGLE_RE = re.compile(r"'(?P<text>(?:[^']|'')*)'(?:[ \t]+#.*)?")
YAML_DOUBLE_RE = re.compile(r"\"(?P<text>(?:[^\"\\]|\\.)*)\"(?:[ \t]+#.*)?")
YAML_COMMENT_RE = re.compile(r"[ \t]+#.*")
YAML_NOT_PLAIN = "{[&*!|>"
YAML_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "\t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": "\x85",
    "_": "\xa0",
    "L": "\u2028",
    "P": "\u2029",
}
YAML_HEX_WIDTHS = {"x": 2, "u": 4, "U": 8}
# What may follow `\x`, `\u` and `\U`: YAML's hex digits, which are ASCII. `int(digits, 16)` on
# its own also takes a sign, whitespace, underscores and non-ASCII digits, so `\x+1` would decode.
YAML_HEX_DIGITS = frozenset(string.hexdigits)
# The keys the reader reads, at the top level and inside `info`.
TOP_KEYS = ("openapi", "swagger", "info")
INFO_KEYS = ("title", "version")


def _openapi_yaml(document: Document) -> _Info:
    """`info.title` and `info.version` of a YAML OpenAPI document, by the bounded reader."""
    reader = _YamlReader(document)
    return reader.read()


class _YamlReader:
    """The bounded YAML reader: top-level block mappings, and in them plain, single-quoted or
    double-quoted scalars for the keys it reads; every other key is skipped unread."""

    def __init__(self, document: Document) -> None:
        self.path = document.path
        self.lines = document.lines

    def broken(self, line: SourceLine, what: str) -> CouldNotMeasure:
        return CouldNotMeasure(self.path, line.number, what)

    def read(self) -> _Info:
        info: _Info | None = None
        seen: set[str] = set()
        for line, match, start, end in self._top_level():
            key = _unquoted(match["key"])
            if key in TOP_KEYS:
                if key in seen:
                    raise self.broken(line, f"a second {key} key")
                seen.add(key)
                if key == "info":
                    info = self._info(line, match["value"], start, end)
                else:
                    self._scalar(line, match["value"], start, end)
        return info or _Info(None, None, None)

    def sequence(self, key: str) -> list[tuple[int, str]] | None:
        """The items of the top-level `key` as a block sequence of one-line scalars, each with
        its line; None when there is no such key. Could not measure for any other form of it:
        flow style, an anchor, an alias, a tag or a block scalar on its line, an item that is
        not one line, items not aligned, or a second such key. Every other key is skipped
        unread."""
        items: list[tuple[int, str]] | None = None
        for line, match, start, end in self._top_level():
            if _unquoted(match["key"]) != key:
                continue
            if items is not None:
                raise self.broken(line, f"a second {key} key")
            value = match["value"]
            if value and not value.startswith("#"):
                raise self.broken(
                    line,
                    f"{key} is not a block sequence: flow style, an anchor, an alias, a tag "
                    "or a block scalar, which the reader does not read",
                )
            items = []
            indent: int | None = None
            for item in self._content(start, end):
                text = item.text
                depth = _depth(text)
                indent = depth if indent is None else indent
                body = text[depth:]
                if depth != indent or not (
                    body.startswith("- ") or body.rstrip() == "-"
                ):
                    raise self.broken(
                        item,
                        f"a line of {key} that is not a one-line item of its sequence",
                    )
                items.append((item.number, self._scalar(item, body[1:].strip(), 0, 0)))
        return items

    def _top_level(self) -> Iterator[tuple[SourceLine, re.Match[str], int, int]]:
        """Each top-level key of the document: its line, its match, and the range of lines below
        it that belong to it (`_body_end`). Could not measure for a line that is no key."""
        index = 0
        started = False
        while index < len(self.lines):
            line = self.lines[index]
            text = line.text
            if _yaml_blank(text) or text[0] in " \t":
                index += 1
                continue
            if text.rstrip() == "---" and not started:
                started = True
                index += 1
                continue
            started = True
            if text.startswith("- ") or text.rstrip() == "-":
                raise self.broken(line, "a sequence where the reader reads a mapping")
            match = YAML_KEY_RE.fullmatch(text)
            if match is None:
                raise self.broken(line, "the line is not a key of a block mapping")
            body_end = self._body_end(index + 1)
            yield line, match, index + 1, body_end
            index = body_end

    def _body_end(self, start: int) -> int:
        """The index after the lines that belong to the key above `start`: indented lines,
        blank and comment lines, and a sequence's `- ` items at the left edge."""
        index = start
        while index < len(self.lines):
            text = self.lines[index].text
            if _yaml_blank(text) or text[0] in " \t" or text.startswith("- "):
                index += 1
                continue
            if text.rstrip() == "-":
                index += 1
                continue
            break
        return index

    def _content(self, start: int, end: int) -> list[SourceLine]:
        return [line for line in self.lines[start:end] if not _yaml_blank(line.text)]

    def _scalar(self, line: SourceLine, value: str | None, start: int, end: int) -> str:
        """The scalar on `line`; could not measure for a form the reader does not read."""
        if self._content(start, end):
            raise self.broken(
                line, "a multi-line value where the reader reads one line"
            )
        text = "" if value is None else value
        if not text or text.startswith("#"):
            raise self.broken(line, "a value on the lines below its key")
        if text[0] in YAML_NOT_PLAIN:
            raise self.broken(
                line, "flow style, an anchor, an alias, a tag or a multi-line scalar"
            )
        if text[0] == "'":
            single = YAML_SINGLE_RE.fullmatch(text)
            if single is None:
                raise self.broken(line, "a single-quoted value not closed on its line")
            return single["text"].replace("''", "'")
        if text[0] == '"':
            double = YAML_DOUBLE_RE.fullmatch(text)
            if double is None:
                raise self.broken(line, "a double-quoted value not closed on its line")
            return self._unescaped(line, double["text"])
        return YAML_COMMENT_RE.sub("", text).rstrip()

    def _unescaped(self, line: SourceLine, text: str) -> str:
        decoded = _yaml_unescaped(text)
        if decoded is None:
            raise self.broken(
                line, "a double-quoted value holds an escape the reader does not read"
            )
        return decoded

    def _info(self, line: SourceLine, value: str | None, start: int, end: int) -> _Info:
        if value is not None and value and not value.startswith("#"):
            raise self.broken(
                line,
                "info is not a block mapping: flow style, an anchor, an alias or a tag",
            )
        content = self._content(start, end)
        values: dict[str, str] = {}
        indent: int | None = None
        position = 0
        while position < len(content):
            item = content[position]
            text = item.text
            if text.lstrip(" ").startswith("\t") or text.startswith("\t"):
                raise self.broken(item, "a tab indents a line of info")
            depth = len(text) - len(text.lstrip(" "))
            if depth == 0:
                raise self.broken(item, "info is a sequence, not a mapping")
            indent = depth if indent is None else indent
            if depth != indent:
                raise self.broken(item, "the keys of info are not aligned")
            match = YAML_KEY_RE.fullmatch(text[depth:])
            if match is None:
                raise self.broken(item, "a line of info is not a key")
            key = _unquoted(match["key"])
            below = position + 1
            while below < len(content) and _depth(content[below].text) > indent:
                below += 1
            if key in INFO_KEYS:
                if key in values:
                    raise self.broken(item, f"info repeats {key}")
                nested = content[position + 1 : below]
                if nested:
                    raise self.broken(
                        item, f"info.{key} is a multi-line value or a nested mapping"
                    )
                values[key] = self._scalar(item, match["value"], 0, 0)
            position = below
        return _Info(line.number, values.get("title"), values.get("version"))


def _depth(text: str) -> int:
    return len(text) - len(text.lstrip(" "))


def _yaml_blank(text: str) -> bool:
    stripped = text.strip()
    return not stripped or stripped.startswith("#")


def _yaml_unescaped(text: str) -> str | None:
    """`text`, the inside of a double-quoted YAML scalar, with its escapes decoded by YAML's
    table: `YAML_ESCAPES`, and `\\x`, `\\u` and `\\U` before two, four and eight hex digits.
    None when it holds an escape the table does not know, one not followed by its count of
    hex digits, or one whose digits name no character."""
    kept: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char != "\\":
            kept.append(char)
            index += 1
            continue
        code = text[index + 1 : index + 2]
        if code in YAML_ESCAPES:
            kept.append(YAML_ESCAPES[code])
            index += 2
            continue
        width = YAML_HEX_WIDTHS.get(code, 0)
        digits = text[index + 2 : index + 2 + width]
        if not width or len(digits) != width or not YAML_HEX_DIGITS.issuperset(digits):
            return None
        try:
            kept.append(chr(int(digits, 16)))
        except (ValueError, OverflowError):
            # Past 0x10FFFF `chr` raises ValueError, except on Python 3.11 and 3.12, where from
            # 0x80000000 on, which eight hex digits reach, it raises OverflowError: left
            # uncaught there, a `\UFFFFFFFF` would stop the whole run.
            return None
        index += 2 + width
    return "".join(kept)


def _unquoted(key: str) -> str:
    """A YAML key as written, unquoted. A double-quoted key has its escapes decoded by
    `_yaml_unescaped`, as a double-quoted value has, and is kept as written, nothing in it
    decoded, when one of them does not decode. A single-quoted key holding a doubled quote
    never gets here: `YAML_KEY_RE` does not match it, and the reader names that line as not
    read."""
    if len(key) >= 2 and key[0] == key[-1] == '"':
        written = key[1:-1]
        decoded = _yaml_unescaped(written)
        return written if decoded is None else decoded
    if len(key) >= 2 and key[0] == key[-1] == "'":
        return key[1:-1]
    return key.strip()


# --- AsyncAPI --------------------------------------------------------------------------------

ASYNCAPI = "asyncapi"
INFO, OPERATIONS, CHANNELS = "info", "operations", "channels"
ASYNCAPI_KEYS = (ASYNCAPI, INFO, OPERATIONS, CHANNELS)
ACTION, CHANNEL, REF = "action", "channel", "$ref"
# What an operation's `action` says: the application sends, or receives.
ACTION_VERBS = {"send": "sends", "receive": "receives"}
# A 2.x channel names `publish` and `subscribe`, from the other side: no direction is stated.
DIRECTIONS = ("publish", "subscribe")
ASYNCAPI_2, ASYNCAPI_3 = "2.", "3."
CHANNEL_REF_RE = re.compile(r"#/channels/(?P<name>[^/]+)")
NOT_A_MAPPING = (
    "is not a block mapping: flow style, an anchor, an alias, a tag or a scalar"
)
NOT_2_OR_3 = "an AsyncAPI version other than 2.x and 3.x"


@dataclass(frozen=True)
class _Said:
    """One thing an AsyncAPI document says: the line it says it on, the channel and, for a 3.x
    operation, its action. A 2.x channel has no action: its document names no direction."""

    line: int | None
    channel: str
    action: str | None


@dataclass(frozen=True)
class _AsyncApi:
    version: str  # as the document writes it
    said: tuple[_Said, ...]


def _said_text(said: _Said, version: str) -> str:
    """The evidence line for `said`. A name or a version holding a control character is
    `unprintable value`: it is never printed."""
    if UNPRINTABLE_RE.search(said.channel) or UNPRINTABLE_RE.search(version):
        return UNPRINTABLE
    if said.action is None:
        return f"channel {said.channel} (AsyncAPI 2.x: direction not stated)"
    return f"{ACTION_VERBS[said.action]} {said.channel} (AsyncAPI {version})"


def _operation_said(path: Path, line: int | None, action: object, ref: object) -> _Said:
    """A 3.x operation from its `action` and its channel's `$ref`, in whatever form the
    document wrote them. Could not measure for an action other than send or receive, and for a
    `$ref` that is not `#/channels/<name>`; the name is as the `$ref` writes it."""
    if not isinstance(action, str) or action not in ACTION_VERBS:
        raise CouldNotMeasure(
            path, line, "an operation whose action is not send or receive"
        )
    match = CHANNEL_REF_RE.fullmatch(ref) if isinstance(ref, str) else None
    if match is None:
        raise CouldNotMeasure(
            path, line, "an operation whose channel is no $ref to #/channels/<name>"
        )
    return _Said(line, match["name"], action)


def _asyncapi_json(document: Document) -> _AsyncApi:
    """A JSON AsyncAPI document, read with `json` under the shape rules the YAML reader keeps:
    the version, then `info`, `operations` and `channels` as objects."""
    data = _json_object(document)
    version = data.get(ASYNCAPI)
    at_version = _json_line(document, (ASYNCAPI,))
    if not isinstance(version, str):
        raise CouldNotMeasure(
            document.path, at_version, "no asyncapi version, or it is not a string"
        )
    for key in (INFO, OPERATIONS, CHANNELS):
        if key in data and _json_object_value(data[key]) is None:
            line = _json_line(document, (key,))
            raise CouldNotMeasure(document.path, line, f"{key} is not a JSON object")
    if version.startswith(ASYNCAPI_3):
        return _AsyncApi(version, _json_operations(document, data))
    if version.startswith(ASYNCAPI_2):
        return _AsyncApi(version, _json_channels(document, data))
    raise CouldNotMeasure(document.path, at_version, NOT_2_OR_3)


def _json_operations(
    document: Document, data: Mapping[str, object]
) -> tuple[_Said, ...]:
    operations = _json_object_value(data.get(OPERATIONS)) or {}
    lines = _json_member_lines(document, (OPERATIONS,))
    said: list[_Said] = []
    for name, value in operations.items():
        operation = _json_object_value(value) or {}
        channel = _json_object_value(operation.get(CHANNEL)) or {}
        said.append(
            _operation_said(
                document.path,
                lines.get(name),
                operation.get(ACTION),
                channel.get(REF),
            )
        )
    return tuple(said)


def _json_channels(document: Document, data: Mapping[str, object]) -> tuple[_Said, ...]:
    channels = _json_object_value(data.get(CHANNELS)) or {}
    lines = _json_member_lines(document, (CHANNELS,))
    said: list[_Said] = []
    for name, value in channels.items():
        channel = _json_object_value(value)
        if channel is None:
            raise CouldNotMeasure(
                document.path, lines.get(name), "a channel that is not a JSON object"
            )
        if any(direction in channel for direction in DIRECTIONS):
            said.append(_Said(lines.get(name), name, None))
    return tuple(said)


@dataclass(frozen=True)
class _Block:
    """A top-level key of an AsyncAPI document that holds a block mapping, with its lines."""

    line: SourceLine
    lines: Sequence[SourceLine]


@dataclass(frozen=True)
class _Entry:
    """One key of a block mapping, with the lines nested under it."""

    line: SourceLine
    key: str
    value: str | None
    body: Sequence[SourceLine]


class _AsyncApiReader(_YamlReader):
    """`_YamlReader` taught one level more. It reads the version and the shape of `info`,
    `operations` and `channels` (each a block mapping); for 3.x each operation's `action` and
    its channel's `$ref`; for 2.x the key names under each channel. Every other key, and
    everything deeper, is skipped unread, whatever style it is written in."""

    def read_asyncapi(self) -> _AsyncApi:
        blocks: dict[str, _Block] = {}
        seen: set[str] = set()
        version: tuple[SourceLine, str] | None = None
        for line, match, start, end in self._top_level():
            key = _unquoted(match["key"])
            if key not in ASYNCAPI_KEYS:
                continue
            if key in seen:
                raise self.broken(line, f"a second {key} key")
            seen.add(key)
            if key == ASYNCAPI:
                version = (line, self._scalar(line, match["value"], start, end))
            else:
                content = self._content(start, end)
                blocks[key] = self._block(line, key, match["value"], content)
        return self._by_version(version, blocks)

    def _by_version(
        self, version: tuple[SourceLine, str] | None, blocks: Mapping[str, _Block]
    ) -> _AsyncApi:
        if version is None:
            raise CouldNotMeasure(self.path, None, "no asyncapi version")
        line, text = version
        if text.startswith(ASYNCAPI_3):
            return _AsyncApi(text, self._operations(blocks.get(OPERATIONS)))
        if text.startswith(ASYNCAPI_2):
            return _AsyncApi(text, self._channels(blocks.get(CHANNELS)))
        raise self.broken(line, NOT_2_OR_3)

    def _block(
        self,
        line: SourceLine,
        key: str,
        value: str | None,
        content: Sequence[SourceLine],
    ) -> _Block:
        if (value and not value.startswith("#")) or not content:
            raise self.broken(line, f"{key} {NOT_A_MAPPING}")
        return _Block(line, content)

    def _operations(self, block: _Block | None) -> tuple[_Said, ...]:
        if block is None:
            return ()
        return tuple(self._operation(entry) for entry in self._entries(block.lines))

    def _channels(self, block: _Block | None) -> tuple[_Said, ...]:
        if block is None:
            return ()
        return tuple(
            _Said(entry.line.number, entry.key, None)
            for entry in self._entries(block.lines)
            if any(item.key in DIRECTIONS for item in self._mapping(entry, "a channel"))
        )

    def _operation(self, entry: _Entry) -> _Said:
        fields = self._fields(entry, (ACTION, CHANNEL), "an operation")
        action = self._text(fields[ACTION]) if ACTION in fields else None
        channel = fields.get(CHANNEL)
        ref = None if channel is None else self._channel_ref(channel)
        return _operation_said(self.path, entry.line.number, action, ref)

    def _channel_ref(self, entry: _Entry) -> str | None:
        ref = self._fields(entry, (REF,), "the channel of an operation").get(REF)
        return None if ref is None else self._text(ref)

    def _fields(
        self, entry: _Entry, wanted: Sequence[str], noun: str
    ) -> dict[str, _Entry]:
        """The wanted keys of the block mapping under `entry`, each at most once."""
        found: dict[str, _Entry] = {}
        for item in self._mapping(entry, noun):
            if item.key not in wanted:
                continue
            if item.key in found:
                raise self.broken(item.line, f"{item.key} is repeated")
            found[item.key] = item
        return found

    def _mapping(self, entry: _Entry, noun: str) -> list[_Entry]:
        """The keys of the block mapping under `entry`; could not measure when its value is
        written on the key's own line (flow style, an anchor, a tag, a scalar)."""
        if entry.value and not entry.value.startswith("#"):
            raise self.broken(entry.line, f"{noun} {NOT_A_MAPPING}")
        return self._entries(entry.body)

    def _text(self, entry: _Entry) -> str:
        """The scalar of a key that holds one line and nothing nested."""
        if entry.body:
            raise self.broken(
                entry.line, f"{entry.key} is a multi-line value or a nested mapping"
            )
        return self._scalar(entry.line, entry.value, 0, 0)

    def _entries(self, lines: Sequence[SourceLine]) -> list[_Entry]:
        """The keys of the block mapping `lines` hold, each with the lines nested under it."""
        entries: list[_Entry] = []
        indent: int | None = None
        position = 0
        while position < len(lines):
            item = lines[position]
            text = item.text
            if text.lstrip(" ").startswith("\t"):
                raise self.broken(item, "a tab indents a line")
            depth = _depth(text)
            if depth == 0:
                raise self.broken(item, "a sequence where the reader reads a mapping")
            indent = depth if indent is None else indent
            if depth != indent:
                raise self.broken(item, "the keys of a mapping are not aligned")
            match = YAML_KEY_RE.fullmatch(text[depth:])
            if match is None:
                raise self.broken(item, "a line that is not a key of a block mapping")
            below = position + 1
            while below < len(lines) and _nested(lines[below].text, indent):
                below += 1
            key = _unquoted(match["key"])
            entries.append(
                _Entry(item, key, match["value"], lines[position + 1 : below])
            )
            position = below
        return entries


def _nested(text: str, indent: int) -> bool:
    """Whether a line belongs to the key above it, at `indent`: indented deeper, or a sequence
    item at the key's own indent (a sequence written without extra indentation)."""
    depth = _depth(text)
    if depth > indent:
        return True
    rest = text[depth:]
    return depth == indent and (rest.startswith("- ") or rest.rstrip() == "-")


# --- the manifests ---------------------------------------------------------------------------

MODULE, REQUIRE = "module", "require"
OPEN_BLOCK, CLOSE_BLOCK = "(", ")"
# A go.mod line's words, as Go's own lexer reads them: a `//` comment, a quoted path
# (interpreted or raw), a parenthesis, which is a word of its own wherever it stands
# (`require(` is `require` and `(`), or a bare word, which holds none.
GO_WORD_RE = re.compile(
    r'\s*(?:(?P<comment>//.*)|"(?P<quoted>[^"]*)"|`(?P<raw>[^`]*)`|(?P<word>[()]|(?:(?!//)[^\s"`()])+))'
)
PROJECT_HEADER_RE = re.compile(r"\s*\[\s*project\s*\]\s*(?:#.*)?")
TABLE_HEADER_RE = re.compile(r"\s*\[")
NAME_KEY_RE = re.compile(r"\s*name\s*=")
DEPENDENCIES_KEY_RE = re.compile(r"\s*dependencies\s*=")
# The two characters a TOML string is quoted with.
TOML_QUOTES = ('"', "'")
PACKAGE_REFERENCE, PROJECT_REFERENCE, PACKAGE_ID = (
    "PackageReference",
    "ProjectReference",
    "PackageId",
)
# Where a project's own package name sits: `<Project><PropertyGroup><PackageId>`.
PACKAGE_ID_PATH = ("Project", "PropertyGroup", PACKAGE_ID)


@dataclass(frozen=True)
class _Mention:
    """A package name a manifest writes, and the line it writes it on (None when no line is
    found)."""

    name: str
    line: int | None


@dataclass(frozen=True)
class _Manifest:
    """What one manifest declares: its own package name, the packages it depends on and, for a
    `.csproj`, its `ProjectReference` paths as written."""

    declared: _Mention | None
    dependencies: tuple[_Mention, ...] = ()
    projects: tuple[_Mention, ...] = ()


def _npm_manifest(document: Document) -> _Manifest:
    """A `package.json`: its `name`, and the keys of its dependency sections."""
    package = _json_object(document)
    dependencies: list[_Mention] = []
    for key in LIBRARY_KEYS:
        if key not in package:
            continue
        section = _json_object_value(package[key])
        if section is None:
            line = _json_line(document, (key,))
            raise CouldNotMeasure(document.path, line, f"{key} is not a JSON object")
        lines = _json_member_lines(document, (key,))
        dependencies += [_Mention(name, lines.get(name)) for name in section]
    return _Manifest(_npm_name(document, package), tuple(dependencies))


def _npm_name(document: Document, package: Mapping[str, object]) -> _Mention | None:
    name = package.get("name")
    if name is None:
        return None
    line = _json_line(document, ("name",))
    if not isinstance(name, str):
        raise CouldNotMeasure(document.path, line, "name is not a string")
    return _Mention(name, line) if name else None


def _quoted_runs(
    lines: Sequence[SourceLine], quote: str
) -> dict[str, list[tuple[int, int]]]:
    """Each text a line holds between two consecutive `quote` characters, with the position of
    that line in `lines` and the offset of the opening quote in it, in the order of the file."""
    runs: dict[str, list[tuple[int, int]]] = {}
    for at, line in enumerate(lines):
        pieces = line.text.split(quote)
        offset = len(pieces[0])
        for piece in pieces[1:-1]:
            runs.setdefault(piece, []).append((at, offset))
            offset += len(piece) + 1
    return runs


class _ProjectTable:
    """The lines of a `pyproject.toml`'s `[project]` table, from its header to the next table's.
    `tomllib` keeps no positions, so the line of a value it parsed is found here; a value whose
    line is not found has none."""

    def __init__(self, document: Document) -> None:
        lines = document.lines
        header = next(
            (
                at
                for at, line in enumerate(lines)
                if PROJECT_HEADER_RE.fullmatch(line.text)
            ),
            None,
        )
        end = len(lines)
        if header is not None:
            end = next(
                (
                    at
                    for at in range(header + 1, len(lines))
                    if TABLE_HEADER_RE.match(lines[at].text)
                ),
                len(lines),
            )
        self.lines = () if header is None else lines[header + 1 : end]
        self.cursor = 0  # where the next search for a quoted value starts
        # The quoted runs of every line, by quote character: made once, so a search is a
        # lookup however many values are asked for.
        self.runs = {quote: _quoted_runs(self.lines, quote) for quote in TOML_QUOTES}

    def key(self, pattern: re.Pattern[str]) -> int | None:
        """The line of the first key `pattern` matches; the next `quoted` search starts there."""
        at = next(
            (at for at, line in enumerate(self.lines) if pattern.match(line.text)), None
        )
        if at is None:
            return None
        self.cursor = at
        return self.lines[at].number

    def quoted(self, text: str) -> int | None:
        """The line of the first `text` in quotes from the cursor on."""
        found = [
            at for quote in TOML_QUOTES if (at := self._first(quote, text)) is not None
        ]
        if not found:
            return None
        self.cursor = min(found)
        return self.lines[self.cursor].number

    def _first(self, quote: str, text: str) -> int | None:
        """The position in `lines` of the first line from the cursor on that holds `text` between
        two `quote` characters. A text with no `quote` in it sits between two that are
        consecutive on their line, which `runs` lists, so its first place at or after the cursor
        is the answer. A text with one sits between two that are not, which `runs` does not
        list; `runs` lists where the text up to its first `quote` sits, and each of those places
        is checked against the whole text."""
        sought = f"{quote}{text}{quote}"
        places = self.runs[quote].get(text.partition(quote)[0], [])
        start = bisect.bisect_left(places, (self.cursor, 0))
        return next(
            (
                at
                for at, offset in itertools.islice(places, start, None)
                if self.lines[at].text.startswith(sought, offset)
            ),
            None,
        )


def _pypi_manifest(document: Document) -> _Manifest:
    """A `pyproject.toml`'s PEP 621 `[project]` table: its `name` and the names of its
    `dependencies`. A requirement is read as far as its PEP 508 name; extras, versions and
    markers are skipped."""
    text = "\n".join(line.text for line in document.lines)
    try:
        data: object = tomllib.loads(text)
    except (ValueError, RecursionError):
        raise CouldNotMeasure(
            document.path, None, "the file is not valid TOML"
        ) from None
    project = _json_object_value((_json_object_value(data) or {}).get("project"))
    if project is None:
        return _Manifest(None)
    table = _ProjectTable(document)
    name = project.get("name")
    declared = None
    if name is not None:
        line = table.key(NAME_KEY_RE)
        if not isinstance(name, str):
            raise CouldNotMeasure(document.path, line, "name is not a string")
        declared = _Mention(name, line) if name else None
    return _Manifest(declared, _pypi_dependencies(document, project, table))


def _pypi_dependencies(
    document: Document, project: Mapping[str, object], table: _ProjectTable
) -> tuple[_Mention, ...]:
    requirements = project.get("dependencies")
    if requirements is None:
        return ()
    key = table.key(DEPENDENCIES_KEY_RE)
    listed = (
        cast("list[object]", requirements) if isinstance(requirements, list) else None
    )
    if listed is None or not all(isinstance(item, str) for item in listed):
        raise CouldNotMeasure(
            document.path, key, "dependencies is not a list of strings"
        )
    mentions: list[_Mention] = []
    for requirement in cast("list[str]", listed):
        line = table.quoted(requirement)
        parsed = PEP_508_NAME_RE.match(requirement)
        if parsed is None:
            raise CouldNotMeasure(
                document.path, line, "a dependency that is not a PEP 508 requirement"
            )
        mentions.append(_Mention(parsed["name"], line))
    return tuple(mentions)


@dataclass(frozen=True)
class _Directive:
    """A go.mod directive: its verb, its words and its line. A line inside a `verb ( ... )`
    block is a directive of that verb."""

    verb: str
    words: tuple[str, ...]
    line: int


def _go_words(text: str) -> list[str] | None:
    """The words of one go.mod line, a quoted path unquoted and a `//` comment dropped; None
    when a quote is not closed."""
    words: list[str] = []
    position = 0
    while (match := GO_WORD_RE.match(text, position)) is not None:
        if match["comment"] is not None:
            return words
        words.append(
            next(
                match[kind]
                for kind in ("quoted", "raw", "word")
                if match[kind] is not None
            )
        )
        position = match.end()
    return words if not text[position:].strip() else None


def _go_directives(document: Document) -> list[_Directive]:
    directives: list[_Directive] = []
    block: tuple[str, int] | None = None  # the verb and line of the block that is open
    for line in document.lines:
        words = _go_words(line.text)
        if words is None:
            raise CouldNotMeasure(
                document.path, line.number, "a quote that is not closed"
            )
        if not words:
            continue
        if block is not None:
            if words == [CLOSE_BLOCK]:
                block = None
            else:
                directives.append(_Directive(block[0], tuple(words), line.number))
        elif words[1:] == [OPEN_BLOCK]:
            block = (words[0], line.number)
        else:
            directives.append(_Directive(words[0], tuple(words[1:]), line.number))
    if block is not None:
        raise CouldNotMeasure(document.path, block[1], "a block that is not closed")
    return directives


def _go_manifest(document: Document) -> _Manifest:
    """A `go.mod`: its `module` path and the paths of its `require` lines, single-line and block
    forms; every other directive is skipped."""
    modules: list[_Mention] = []
    requires: list[_Mention] = []
    for directive in _go_directives(document):
        if directive.verb not in (MODULE, REQUIRE):
            continue
        wanted = 1 if directive.verb == MODULE else 2
        if len(directive.words) != wanted:
            raise CouldNotMeasure(
                document.path,
                directive.line,
                f"a {directive.verb} line that does not parse",
            )
        mention = _Mention(directive.words[0], directive.line)
        (modules if directive.verb == MODULE else requires).append(mention)
    if len(modules) > 1:
        raise CouldNotMeasure(document.path, modules[1].line, "a second module line")
    return _Manifest(modules[0] if modules else None, tuple(requires))


class _ProjectFile:
    """The elements of a `.csproj` that name a package, read once with expat, the parser
    ElementTree runs on. Expat gives the line of each start tag, which ElementTree keeps none of;
    an element is matched by its local name, so an MSBuild namespace or prefix hides nothing."""

    def __init__(self) -> None:
        self.parser = expat.ParserCreate()
        self.parser.buffer_text = True
        self.parser.StartElementHandler = self._start
        self.parser.EndElementHandler = self._end
        self.parser.CharacterDataHandler = self._text
        self.names: list[str] = []  # the open elements, by local name
        self.package_ids: list[_Mention] = []
        self.packages: list[_Mention] = []
        self.projects: list[_Mention] = []
        # The PackageId element that is open: its line, and the text read since it opened.
        self.id_line: int | None = None
        self.id_text: list[str] = []

    def _start(self, name: str, attributes: dict[str, str]) -> None:
        local = name.rpartition(":")[2]
        self.names.append(local)
        line = self.parser.CurrentLineNumber
        include = attributes.get("Include")
        if local == PACKAGE_REFERENCE and include:
            self.packages.append(_Mention(include, line))
        elif local == PROJECT_REFERENCE and include:
            self.projects.append(_Mention(include, line))
        elif tuple(self.names[-3:]) == PACKAGE_ID_PATH:
            self.id_line, self.id_text = line, []

    def _text(self, data: str) -> None:
        if self.id_line is not None:
            self.id_text.append(data)

    def _end(self, name: str) -> None:
        if self.id_line is not None and tuple(self.names[-3:]) == PACKAGE_ID_PATH:
            text = "".join(self.id_text).strip()
            self.package_ids.append(_Mention(text, self.id_line))
            self.id_line = None
        self.names.pop()


def _dotnet_manifest(document: Document) -> _Manifest:
    """A `.csproj`: its `PackageId`, else its file name, and its `PackageReference` and
    `ProjectReference` includes. A file holding a DOCTYPE is never parsed: an entity could
    expand into anything."""
    doctype = next(
        (line.number for line in document.lines if DOCTYPE_RE.search(line.text)), None
    )
    if doctype is not None:
        raise CouldNotMeasure(
            document.path, doctype, "the file holds a DOCTYPE, which is never parsed"
        )
    project = _ProjectFile()
    try:
        project.parser.Parse("\n".join(line.text for line in document.lines), True)
    except expat.ExpatError as error:
        raise CouldNotMeasure(
            document.path, error.lineno, "the file is not well-formed XML"
        ) from None
    named = [item for item in project.package_ids if item.name]
    if len(named) > 1:
        raise CouldNotMeasure(
            document.path, named[1].line, "a second PackageId element"
        )
    stem = document.path.name.removesuffix(CSPROJ_SUFFIX)
    # A PackageId that holds an MSBuild property names nothing this reader resolves, so the
    # file name stands in. That is exactly MSBuild's default for a PackageId of
    # `$(AssemblyName)` when the project sets no AssemblyName, which then defaults to the
    # file name; for any other property it is a best guess.
    resolved = [item for item in named if MSBUILD_PROPERTY not in item.name]
    declared = resolved[0] if resolved else (_Mention(stem, None) if stem else None)
    return _Manifest(declared, tuple(project.packages), tuple(project.projects))


# --- the sibling dependencies ----------------------------------------------------------------


def _package_key(ecosystem: str, name: str) -> str:
    """The form a name is compared in: PEP 503's for a Python package, as written for the rest."""
    return PEP_503_SEPARATORS_RE.sub("-", name).lower() if ecosystem == PYPI else name


def _path_key(path: Path) -> str:
    return os.path.normcase(os.path.normpath(path))


@dataclass
class _Declarations:
    """The package names the workspace's repositories declare, as `(repository, declaration)`,
    by ecosystem and name, and each `.csproj` by its path: where a dependency finds the
    repository it depends on."""

    by_name: dict[tuple[str, str], list[tuple[str, Declared]]] = field(
        default_factory=dict[tuple[str, str], list[tuple[str, Declared]]]
    )
    by_project: dict[str, list[tuple[str, Declared]]] = field(
        default_factory=dict[str, list[tuple[str, Declared]]]
    )

    def add(self, repository: str, declared: Declared) -> None:
        owner = (repository, declared)
        key = (declared.ecosystem, _package_key(declared.ecosystem, declared.name))
        self.by_name.setdefault(key, []).append(owner)
        if declared.ecosystem == NUGET:
            self.by_project.setdefault(_path_key(declared.path), []).append(owner)

    def of(self, dependency: Dependency) -> list[tuple[str, Declared]]:
        if dependency.target is not None:
            return self.by_project.get(_path_key(dependency.target), [])
        name = _package_key(dependency.ecosystem, dependency.name)
        return self.by_name.get((dependency.ecosystem, name), [])


def _siblings(
    indexes: Sequence[RepositoryIndex], root: Path
) -> dict[str, list[Evidence]]:
    """Each repository's dependencies that ANOTHER repository of the workspace declares, as the
    lines printed under its shared-library contracts, by repository name."""
    declarations = _Declarations()
    for index in indexes:
        for declared in index.declared:
            declarations.add(index.repository.name, declared)
    found: dict[str, list[Evidence]] = {}
    for index in indexes:
        service = index.repository.name
        for dependency in index.dependencies:
            found.setdefault(service, []).extend(
                _depends_on(dependency, owner, declared, root)
                for owner, declared in declarations.of(dependency)
                if owner != service
            )
    return found


def _depends_on(
    dependency: Dependency, owner: str, declared: Declared, root: Path
) -> Evidence:
    """The line for one dependency on a package `owner` declares. A `ProjectReference` is named
    by the project's declared name, a package by the name its dependent wrote."""
    name = declared.name if dependency.target is not None else dependency.name
    where = _where(declared.path, declared.line, root)
    what = f"depends on {name} (declared by {owner} at {where})"
    if UNPRINTABLE_RE.search(name):
        what = UNPRINTABLE
    return Evidence(LIBRARY_CONTRACTS, dependency.path, dependency.line, what)


# --- the merge -------------------------------------------------------------------------------


@dataclass(frozen=True)
class MapRow:
    """One team-map row: its cells by column (the seven the kit reads, and any column the team
    added), and the row's text."""

    cells: Mapping[str, str]
    text: str

    @property
    def service(self) -> str:
        return self.cells[SERVICE]


@dataclass(frozen=True)
class Difference:
    """A cell the team map keeps against a different value a declared source gives."""

    service: str
    column: str
    kept: str
    read: str
    at: Found


@dataclass(frozen=True)
class Rewrite:
    """A kit value the merge rewrote because its source now gives another: the value the cell
    held, the new value, and where the new one was read."""

    service: str
    column: str
    old: str
    new: str
    at: Found


@dataclass(frozen=True)
class Removal:
    """A kit value the merge took out of its cell because no source declares it any more."""

    service: str
    column: str
    value: str


@dataclass(frozen=True)
class Append:
    """A read interface the merge appended to a filled Produces cell, and where it was read."""

    service: str
    interface: str
    at: Found


@dataclass(frozen=True)
class Merge:
    rows: tuple[MapRow, ...]
    differences: tuple[Difference, ...]
    without_folder: tuple[str, ...]  # rows kept whose folder is no service repository
    columns: tuple[str, ...] = TEAM_MAP_COLUMNS  # the header the map is written with
    # What the merge did to the kit's own values, and the kit's values after it: per service
    # whose row has a folder, by column, each Produces interface a value of its own in the
    # cell's order, a column with none left out. They come last, each with a default, so a
    # construction that names only the fields above keeps working.
    rewrites: tuple[Rewrite, ...] = ()
    removals: tuple[Removal, ...] = ()
    appends: tuple[Append, ...] = ()
    kit_values: Mapping[str, Mapping[str, tuple[str, ...]]] = field(
        default_factory=dict[str, Mapping[str, tuple[str, ...]]]
    )


@dataclass
class _Changes:
    """What a merge reports besides its rows, each kind in the order the merge meets it."""

    differences: list[Difference] = field(default_factory=list[Difference])
    rewrites: list[Rewrite] = field(default_factory=list[Rewrite])
    removals: list[Removal] = field(default_factory=list[Removal])
    appends: list[Append] = field(default_factory=list[Append])


def _empty(cell: str) -> bool:
    return cell.strip() in ("", EMPTY)


def _unticked(cell: str) -> str:
    ticked = BACKTICKED_RE.fullmatch(cell.strip())
    return cell.strip() if ticked is None else ticked["inner"]


def _same(column: str, kept: str, read: str) -> bool:
    if column == PRODUCES:
        return set(split_values(kept, EMPTY)) == set(split_values(read, EMPTY))
    if column == TEST_COMMAND:
        return _unticked(kept) == _unticked(read)
    return kept.strip() == read.strip()


def _row_text(cells: Mapping[str, str], columns: Sequence[str]) -> str:
    """A row in `columns`' order: an empty cell of the kit's columns is written `-`, and a
    column the team added keeps what the team wrote, empty in a row the kit adds."""
    written = (
        (cells.get(column) or (EMPTY if column in KIT_COLUMNS else "")).replace(
            "|", "\\|"
        )
        for column in columns
    )
    return "| " + " | ".join(written) + " |"


def _appended(row: TeamMapRow, cells: dict[str, str], columns: Sequence[str]) -> str:
    """The text of `row` in `columns`, which may name kit columns its table lacks, as Clone URL
    in a map an earlier release wrote: each such column joins `cells` empty, and its cell is
    appended after the row's last, every byte before it kept. A row its own table holds in full
    is its text as written."""
    added = [column for column in columns if column not in cells]
    if not added:
        return row.text
    if any(column not in KIT_COLUMNS for column in added):
        cells.update(dict.fromkeys(added, ""))
        cells.update({column: EMPTY for column in added if column in KIT_COLUMNS})
        return _row_text(cells, columns)
    cells.update(dict.fromkeys(added, EMPTY))
    kept = row.text.rstrip()
    if not kept.endswith("|") or kept.endswith("\\|"):
        kept += " |"
    return kept + f" {EMPTY} |" * len(added)


def with_kit_columns(columns: Sequence[str]) -> tuple[str, ...]:
    """The header a run writes: the team map's, with Clone URL appended last when it lacks it,
    so a map an earlier release wrote gains the column after Consumes and keeps every other
    column where it stands."""
    return tuple(columns) if CLONE_URL in columns else (*columns, CLONE_URL)


# The Produces and Consumes cells come back joined with ", ", already normalised, so a cell is no
# evidence about the file's bytes: only the row's text keeps them.
def _cells_of(row: TeamMapRow) -> dict[str, str]:
    return {
        SERVICE: row.service,
        OWNER: row.owner,
        LANGUAGE: row.language,
        RULES: row.rules_file,
        TEST_COMMAND: row.test_command,
        PRODUCES: ", ".join(row.produces) or EMPTY,
        CONSUMES: ", ".join(row.consumes) or EMPTY,
        **{
            column: value
            for column, value in row.cells
            if column not in TEAM_MAP_COLUMNS
        },
    }


def origins(row: TeamMapRow, entry: provenance.Entry | None) -> tuple[int, int, int]:
    """How many values of `row` the provenance block's `entry` records as read from files, how many
    it does not, so that a person or an agent typed them, and how many cells are empty. Each
    interface is a value of its own. Clone URL and a column of the team's are left out: the block
    records no origin of theirs."""
    read = typed = empty = 0
    cells = _cells_of(row)
    for column in TEAM_MAP_COLUMNS[1:]:
        if _empty(cells[column]):
            empty += 1
            continue
        held = () if entry is None else entry.values.get(column, ())
        listed = column in (PRODUCES, CONSUMES)
        for value in split_values(cells[column], EMPTY) if listed else (cells[column],):
            if any(_same(column, value, one) for one in held):
                read += 1
            else:
                typed += 1
    return read, typed, empty


def merge(
    existing: Sequence[TeamMapRow],
    indexes: Sequence[RepositoryIndex],
    columns: Sequence[str] = TEAM_MAP_COLUMNS,
    *,
    recorded: Mapping[str, Mapping[str, tuple[str, ...]]] | None = None,
    fill_only: Collection[str] | None = None,
) -> Merge:
    """The team map after this run: `existing` rows in their order, then a new row for each
    repository the map did not name, every value of which is the kit's. Rows are written in
    `columns`, the team table's header (its order, and any column the team added), so a value
    never lands under another column's name and a team's column is kept.

    Each kit cell of a Service's first row is decided by whose value it holds. `recorded`
    gives, per service, the values the provenance block records as the kit's, by column, each
    Produces interface a value of its own; a service or a column it does not name has none. A
    recorded value follows its source: rewritten when the source gives another value
    (`rewrites`), kept while a source declares it in a form the kit cannot write, and removed
    (`removals`): a single value when nothing is read and no source lists a value for its
    column, a Produces interface when no read value equals it, no listing declares its name,
    and it is not rewritten. In Produces a read interface the cell lacks is appended
    (`appends`) unless a team interface of its name keeps it out. Every other value is the
    team's: it stays, and a source that gives a different value is reported beside it
    (`differences`). A cell equal to what its source gives becomes the kit's, and an empty
    cell takes every value read. `_same` is the comparison throughout.

    A service in `fill_only` (the move, the old layout, the way back, a service with something
    the run could not read) changes no filled cell: it fills an empty one, keeps its recorded
    values recorded, and reports a filled cell that differs from what was read in one line.
    `kit_values` holds, per service whose row has a folder, the kit's values its cells hold
    after the merge, in each cell's order: the provenance block's `kit` records. Called
    without `recorded` and `fill_only`, every service is fill-only and none has a recorded
    value: the merge as it was before the block, which rewrites, removes and appends
    nothing."""
    by_service = {index.repository.name: index for index in indexes}
    rows: list[MapRow] = []
    changes = _Changes()
    without_folder: list[str] = []
    # The kit's values by service, which also says which Services were merged: one entry for
    # the first row of each, and one for each new row.
    kit_values: dict[str, Mapping[str, tuple[str, ...]]] = {}
    for row in existing:
        cells = _cells_of(row)
        text = _appended(row, cells, columns)
        index = by_service.get(row.service)
        if index is None:
            if row.service not in without_folder:
                without_folder.append(row.service)
            rows.append(MapRow(cells, text))
            continue
        # A row the map repeats is kept as the team wrote it; the first copy is merged.
        if row.service in kit_values:
            rows.append(MapRow(cells, text))
            continue
        record: Mapping[str, tuple[str, ...]] = (
            {} if recorded is None else recorded.get(row.service, {})
        )
        only = fill_only is None or row.service in fill_only
        updated, kit_values[row.service] = _merged_cells(
            row.service, cells, index, record, only, changes
        )
        text = text if updated == cells else _row_text(updated, columns)
        rows.append(MapRow(updated, text))
    for name in sorted(by_service):
        if name in kit_values:
            continue
        cells = {column: EMPTY for column in KIT_COLUMNS}
        cells[SERVICE] = name
        cells, kit_values[name] = _merged_cells(
            name, cells, by_service[name], {}, True, changes
        )
        rows.append(MapRow(cells, _row_text(cells, columns)))
    return Merge(
        tuple(rows),
        tuple(changes.differences),
        tuple(without_folder),
        tuple(columns),
        tuple(changes.rewrites),
        tuple(changes.removals),
        tuple(changes.appends),
        kit_values,
    )


def _merged_cells(
    service: str,
    cells: Mapping[str, str],
    index: RepositoryIndex,
    recorded: Mapping[str, tuple[str, ...]],
    fill_only: bool,
    changes: _Changes,
) -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    """One row's cells after the merge, and the kit's values they hold by column, a column
    with none left out."""
    updated = dict(cells)
    kit: dict[str, tuple[str, ...]] = {}
    for column in MERGED:
        held = recorded.get(column, ())
        # A merge handed columns without Clone URL keeps no such cell: there is none to fill.
        if column not in cells:
            continue
        if column == PRODUCES:
            updated[column], values = _merged_produces(
                service, cells[column], index, held, fill_only, changes
            )
        else:
            updated[column], value = _merged_value(
                service, column, cells[column], index, held, fill_only, changes
            )
            values = () if value is None else (value,)
        if values:
            kit[column] = values
    return updated, kit


def _merged_value(
    service: str,
    column: str,
    cell: str,
    index: RepositoryIndex,
    recorded: Sequence[str],
    fill_only: bool,
    changes: _Changes,
) -> tuple[str, str | None]:
    """A single-value cell after the merge, and the kit's value of it: None when the value is
    the team's or the cell is left empty. `recorded` holds the value the block records."""
    read = index.cell(column)
    kit = recorded[0] if recorded else None
    owned = kit is not None and _same(column, cell, kit)
    if _empty(cell):
        return (cell, None) if read == EMPTY else (read, read)
    if read != EMPTY:
        if _same(column, cell, read):
            return cell, read
        at = index.values(column)[0]
        if owned and not fill_only:
            changes.rewrites.append(Rewrite(service, column, cell, read, at))
            return read, read
        changes.differences.append(Difference(service, column, cell, read, at))
        return cell, kit if owned else None
    if not owned:
        return cell, None
    # Nothing read: a recorded value stays while a source lists a value of its column the kit
    # cannot write, or while the service is fill-only; otherwise no source declares it.
    if fill_only or any(item.column == column for item in index.listed):
        return cell, kit
    changes.removals.append(Removal(service, column, cell))
    return EMPTY, None


def _holds(values: Iterable[str], value: str) -> bool:
    return any(_same(PRODUCES, held, value) for held in values)


def _merged_produces(
    service: str,
    cell: str,
    index: RepositoryIndex,
    recorded: Sequence[str],
    fill_only: bool,
    changes: _Changes,
) -> tuple[str, tuple[str, ...]]:
    """The Produces cell after the merge, and the kit's interfaces it holds in its order.

    An empty cell takes every interface read. In a filled one each recorded interface is kept
    while a read one equals it or a source declares its name in a form the kit cannot write;
    is rewritten in its place to the one read interface of its name when no other interface
    of that name stands in the cell; and is removed otherwise. An interface the block does
    not record is adopted when a read one equals it. Then each read interface the cell does
    not hold is appended in the order read, unless a team interface of its name keeps it out,
    which is reported with the cell as the write leaves it, one line per interface kept out.
    A recorded interface no longer in the cell leaves the record. Fill-only keeps every
    recorded interface, appends nothing, and reports a cell that differs from what was read
    in today's one line."""
    read = index.cell(PRODUCES)
    found: dict[str, Found] = {}
    for value in index.values(PRODUCES):
        found.setdefault(value.value, value)
    held = split_values(cell, EMPTY)
    if not held:
        return (cell, ()) if read == EMPTY else (read, tuple(found))
    names = [_interface_name(value) for value in held]
    # A declared name is compared trimmed, as a cell's is; it is never written.
    unwritable = {item.name.strip() for item in index.listed if item.name is not None}
    # The cell as the merge leaves it: each interface, and whether it is the kit's.
    merged: list[tuple[str, bool]] = []
    # One removal per value, though the cell holds it twice.
    removed: set[str] = set()
    for value in held:
        if not _holds(recorded, value):
            merged.append((value, _holds(found, value)))
            continue
        name = _interface_name(value)
        if fill_only or _holds(found, value) or name in unwritable:
            merged.append((value, True))
            continue
        same_name = [other for other in found if _interface_name(other) == name]
        if len(same_name) == 1 and names.count(name) == 1:
            new = same_name[0]
            changes.rewrites.append(Rewrite(service, PRODUCES, value, new, found[new]))
            merged.append((new, True))
        elif value not in removed:
            removed.add(value)
            changes.removals.append(Removal(service, PRODUCES, value))
    if fill_only:
        if read != EMPTY and not _same(PRODUCES, cell, read):
            at = index.values(PRODUCES)[0]
            changes.differences.append(Difference(service, PRODUCES, cell, read, at))
        return cell, tuple(dict.fromkeys(value for value, kit in merged if kit))
    kept_out: list[Found] = []
    for value, at in found.items():
        if _holds((item for item, _ in merged), value):
            continue
        name = _interface_name(value)
        if any(_interface_name(item) == name and not kit for item, kit in merged):
            kept_out.append(at)
            continue
        merged.append((value, True))
        changes.appends.append(Append(service, value, at))
    after = ", ".join(value for value, _ in merged) or EMPTY
    changes.differences += [
        Difference(service, PRODUCES, after, at.value, at) for at in kept_out
    ]
    unchanged = [value for value, _ in merged] == list(held)
    return (
        cell if unchanged else after,
        tuple(dict.fromkeys(value for value, kit in merged if kit)),
    )


def to_fill(row: MapRow) -> tuple[str, ...]:
    """The fields of `row` the team must fill or confirm: every empty indexed cell, and the
    fields no declared source holds."""
    empty = [column for column in INDEXED if _empty(row.cells[column])]
    columns = [
        column
        for column in TEAM_MAP_COLUMNS
        if column in ALWAYS_LISTED or column in empty
    ]
    return (*columns, *CONTRACT_FIELDS)


# --- the team map, the overview and the pointer ----------------------------------------------


# Every line `spec_location` can write, in full: with more on it, the rest is the team's.
SPEC_LOCATION = (
    r"Spec location: the (?:workspace folder, `\.specs/`"
    r"|specs repository `([^`]+)`, `\1/\.specs/`)"
)


def spec_location(workspace_folder: Path, tracked: Path) -> str:
    if workspace.same_path(tracked, workspace_folder):
        return "Spec location: the workspace folder, `.specs/`"
    name = tracked.name
    return f"Spec location: the specs repository `{name}`, `{name}/.specs/`"


def map_location(workspace_folder: Path, tracked: Path) -> str:
    """The map file as the pointer's sentence names it, as `spec_location` names the spec
    folder: in the parent layout from the workspace folder; in the specs layout from both
    starting folders, inside the specs repository, where a Codex spec author starts, and from
    the workspace folder, where a Claude Code session starts through the parent `CLAUDE.md`'s
    import. The name holds no pipe and no backtick: `_usable` refuses one first."""
    if workspace.same_path(tracked, workspace_folder):
        return f"`{workspace.MAP_FILE}` in the workspace folder"
    name = tracked.name
    return (
        f"`{workspace.MAP_FILE}` in the specs repository `{name}`, "
        f"`{name}/{workspace.MAP_FILE}` from the workspace folder"
    )


# The pointer's texts with a value in them that another run or release may have given, in full: its
# sentence, whose specs repository may have another name since, and each line `team_kit_line` writes
# (`TEAM_KIT`).
_MAP_LOCATION = (
    rf"`{re.escape(workspace.MAP_FILE)}` in (?:the workspace folder|the specs repository "
    rf"`([^`]+)`, `\1/{re.escape(workspace.MAP_FILE)}` from the workspace folder)"
)
_PACK = r"(?!other plugins |and a value )[^\s,]+"
_PACKS = rf"{_PACK}(?:, {_PACK})*"
POINTER_FORMS = (
    re.escape(POINTER_SENTENCE).replace(re.escape("{map_location}"), _MAP_LOCATION),
    *map(re.escape, OLDER_POINTER_SENTENCES),
)
TEAM_KIT = (
    rf"Team kit: [^\s,]+, packs {_PACKS}(?:, other plugins {_PACKS})?"
    r"(?:, and a value that is no pack name)?"
)


def team_map_block(
    rows: Sequence[MapRow], location: str, columns: Sequence[str] = TEAM_MAP_COLUMNS
) -> list[str]:
    header = "| " + " | ".join(column.replace("|", "\\|") for column in columns) + " |"
    delimiter = "|" + "---|" * len(columns)
    body = [row.text for row in rows]
    return [
        TEAM_MAP_BEGIN,
        TEAM_MAP_HEADING,
        "",
        location,
        "",
        header,
        delimiter,
        *body,
        TEAM_MAP_END,
    ]


def pointer_block(
    location: str,
    map_location: str,
    services: Sequence[str],
    team_kit: str | None = None,
) -> list[str]:
    """The pointer, begin marker to end marker: the `## Team map` heading, the map's Spec
    location line, a `Services:` line naming each service once, with the `Team kit:` line
    (`team_kit_line`) below it in its paragraph when there is one, and `POINTER_SENTENCE` with
    `map_location`, the map file as `map_location()` names it, in its slot. It holds no table
    and no absolute path: the file is shared through git, and each reader knows its own kit
    folder."""
    return [
        POINTER_BEGIN,
        TEAM_MAP_HEADING,
        "",
        location,
        "",
        services_line(services),
        *([] if team_kit is None else [team_kit]),
        "",
        POINTER_SENTENCE.replace("{map_location}", map_location),
        TEAM_MAP_END,
    ]


def services_line(services: Sequence[str]) -> str:
    """The pointer's `Services:` line, naming each service once in the order given."""
    return f"Services: {', '.join(dict.fromkeys(services))}"


# --- the team block --------------------------------------------------------------------------

# The block service-index writes into the parent `CLAUDE.md`, which every session started at or
# below the workspace folder loads with no import to approve. It is composed only from the team
# project's own files, so two members writing from the same commits write the same bytes.
TEAM_BLOCK_BEGIN = (
    f"<!-- lemmi-ai-kit:begin {scaffold.TEAM_BLOCK} (service-index writes this block from "
    "the team project's files; edits are overwritten) -->"
)
TEAM_BLOCK_END = f"<!-- lemmi-ai-kit:end {scaffold.TEAM_BLOCK} -->"
# The block's limit, begin marker to end marker, each line ended by a line feed: it is loaded
# into every session's context.
TEAM_BLOCK_LINES = 40
TEAM_BLOCK_BYTES = 4000
# A file the lead writes and commits in the team project; the block quotes it line for line.
TEAM_RULES_FILE = ".ai/team-rules.md"
# The block's `Services:` line once the names would put it over its limit: the count alone, so
# the size of a team never stops its map's write; the lookup prints every service.
SERVICES_COUNTED = "Services: {count} services; the lookup lists them"
# The lookup as an instruction the reader fills in. It opens with the way that needs no kit, the
# file itself, and says what `team-map` is: read as a program on PATH, it was run bare and failed.
# A `CLAUDE.md` is loaded as it stands and never substituted, so the line names no `${...}`
# variable, and it is shared through git, so it names no folder of this machine.
LOOKUP_LINE = (
    "The direct way to read the map is to open the map file named above. The kit's `team-map` "
    "is no program on PATH but a subcommand of the kit's Python module: `python -m lemmi_ai_kit "
    'team-map --workspace "<the absolute path of the folder that holds this file>"`, run with '
    "the `uv run` prefix the kit's skills print."
)
# What keeps the map true between two writes: no write runs by itself, and a session started in a
# service loads this block and none of the kit's pages.
UPDATE_LINE = (
    "When a task changes a service's API document, test command, owner, events or the services it "
    "calls, its row of the map may be out of date: say so before you call the task done, and offer "
    "to update it with kit-setup's workspace mode."
)
# Where a session started in a service keeps the kit's files. The kit's checks take the nearest
# `.ai/` folder of its own for the project, and pass over one that holds only working folders
# (`workspace.WORKING_FOLDERS`): a lessons folder or usage records a skill's step makes in a
# service would keep that service's later lessons and usage from the team, and the notes and
# reports it writes in a working folder there are not read where the team project's are. A change
# to this text changes the block's bytes, so `team-project status` names a block written before
# as not current until the map is written again.
AI_FOLDER_LINE = (
    "In a service that has no `.ai/` folder of its own (none, or one that holds only `tmp`, "
    "`handoffs`, `retrospectives` or `tasks`), never create one unless the person asks to keep "
    "the service's lessons in it: read and write every `.ai/` path the kit's skills name in the "
    "team project's `.ai/`, the folder that holds the map file."
)
# A parent `CLAUDE.md` the run creates; the team's own text, and the import kit-setup's
# workspace mode puts there, stay as they are when there is one.
CLAUDE_FILE = scaffold.CLAUDE_MD
CLAUDE_HEADER = ("# CLAUDE.md",)
# The marked block that holds the import in a parent `CLAUDE.md`, in the marker form kit-setup's
# workspace mode writes: the team block goes beside it.
WORKSPACE_IMPORT = "workspace-import"
WORKSPACE_IMPORT_BEGIN = (
    f"<!-- lemmi-ai-kit:begin {WORKSPACE_IMPORT} (workspace mode writes this block; refresh "
    "leaves it alone) -->"
)
WORKSPACE_IMPORT_END = f"<!-- lemmi-ai-kit:end {WORKSPACE_IMPORT} -->"
# A folder name whose import Claude Code reads with nothing before it; any other first character
# needs `./` before the name (measured on Claude Code 2.1.357, as every rule here is).
BARE_NAME_RE = re.compile(r"[A-Za-z0-9._-]")
# A code span of one line: a run of backticks up to the next run of the same length. `CUT_OUT`,
# no white space and no sign `HIDES_RE` looks for, stands where one was.
CODE_SPAN_RE = re.compile(r"(?<!`)(?P<ticks>`++).+?(?<!`)(?P=ticks)(?!`)")
CUT_OUT = "x"
# What no import path can hold in any form, each with the words that name it. Of the Markdown
# pairs, a star opens one unless it follows a letter or a digit and an ASCII sign or a space
# follows it, and a tag or a link with a space in it is none, since the import line writes that
# space with a backslash.
FORMATTING = "a pair of signs Markdown reads as formatting, such as *a* or _a_"
UNIMPORTABLE: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"#"), "a #"),
    (re.compile(r"\\"), "a backslash"),
    (re.compile(r"[^\S ]|\ufeff"), "a white-space character other than a space"),
    (
        re.compile(r"(?<![^\W_])\*[^*]+\*|\*(?![ -/:-@\[-`{-~])[^*]+\*"),
        FORMATTING,
    ),
    (re.compile(r"(?:^|\W)_+[^_].*_(?:$|\W)"), FORMATTING),
    (re.compile(r"<[A-Za-z/][^ >]*>|<[!?].*>"), FORMATTING),
    (re.compile(r"\[.*\]\((?:[^ ]*|.*[\"'(<].*)\)"), FORMATTING),
    (CODE_SPAN_RE, FORMATTING),
)
# One such sign alone in a name, an underscore only at the edge of a word: a second one elsewhere
# in the paragraph would make the pair, so the import of such a name counts only on its own.
LONE_SIGN_RE = re.compile(r"[*`<>\[\]]|(?:^|\W)_|_(?:$|\W)")
# A link definition, which makes a link of the same words in brackets anywhere in the file. Claude
# Code reads its label, its address and its title over line ends, blank lines and code fences
# included, so where one that begins a line ends is not certain.
DEFINITION_SIGN = "]:"
# Why a file whose kit blocks stand below something still open gets no import, and the way out.
NO_READABLE_PLACE = (
    "Claude Code may read no import where the kit's blocks stand in this file, most often "
    "because an HTML tag or an indented code block above them may still be open; move them "
    "to the top of the file, right below the front matter and the title it opens with, or to its "
    "first line where that is not enough, then parent-claude --write adds it"
)
# The same for a specs folder with a bracket in its name (`_may_be_a_link`).
NAME_MAY_BE_A_LINK = (
    "the specs folder's name holds a bracket, and a link definition in this file (a line with "
    "`]:`) may make a link of it, which Claude Code imports nothing from; rename the folder, for "
    "the whole team, or take the definition out, then parent-claude --write adds it"
)
# Why no import is of use while the file it names is not there to load, and the way out.
RULES_ELSEWHERE = (
    "the specs folder is a link that leads outside the workspace folder, and Claude Code loads "
    "no import from there; put the specs repository itself in the link's place, then run "
    "parent-claude --write"
)
NO_RULES_FILE = (
    f"the specs folder holds no file {RULES_FILE}, so there is nothing to import; take away a "
    "link or a folder of that name first, then bring the file back from the specs repository's "
    "commits or, when none holds it, let service-index --write create it, which it does only "
    "with a service cloned, then run parent-claude --write"
)
# A sign before an import, in the lines of its paragraph, that could hide it: a code span or a
# tag over several lines, a link definition, a table cell, a backslash that escapes one of
# these. A backslash before a space is a space in an earlier import's path.
HIDES_RE = re.compile(r"[`<\[|]|\\(?! )")
# The parts of a Markdown line that open a block: the marks of a quote or a list item, a code
# fence at the start of the line, a comment that ends on its line (an indented one can be text
# of the paragraph above it), a tag, and what may open a block whose end the reader cannot tell
# for certain (a fence that is indented or inside a list or a quote, any other `<!` or `<?`, and
# the tags whose block runs past a blank line). Below front matter Claude Code drops any white
# space before the text, so any may stand before them.
MARK = r"(?:>|[-+*]|[0-9]{1,9}[.)])"
AT_MARKS = rf"[\s\ufeff]*(?:{MARK}[\s\ufeff]*)*"
FENCE_OPEN_RE = re.compile(r"(?P<run>`{3,})[^`]*|(?P<tildes>~{3,}).*")
ONE_LINE_COMMENT_RE = re.compile(r" {0,3}<!--(?!-?>).*?-->.*")
COMMENT_OPEN_RE = re.compile(r"<!--(?!-?>)")
COMMENT_CLOSE_RE = re.compile(r"-->")
BLANK_RE = re.compile(r"^[ \t]*$")
TAG_RE = re.compile(rf"{AT_MARKS}</?[A-Za-z]")
# A line that is the start of a tag, its name and no more: a blank line right below it does not end
# its block.
UNFINISHED_TAG_RE = re.compile(rf"{AT_MARKS}</?[A-Za-z][^\s>]*")
UNSURE_RE = re.compile(
    rf"{AT_MARKS}(?:```|~~~|<[!?]|<(?:script|pre|style|textarea))", re.IGNORECASE
)
BRACKET_RE = re.compile(rf"{AT_MARKS}\[")
# An opening line of front matter that ends in a carriage return alone, which opens none.
CR_FRONT_MATTER_RE = re.compile(rb"(?:\xef\xbb\xbf)?---[ \t]*\r(?!\n)")
MARKDOWN_HEADING_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
# The line that makes a heading of the text above it, an unfinished `<!--` right below that text
# included, which then opens no comment.
UNDERLINE_RE = re.compile(r" {0,3}(?:=+|-+)[ \t]*")
# Where a line's text begins: after at most three spaces and the marks of a quote or a list, each
# with at most three spaces after it. More, or a tab, can make it indented code (`INDENTED_RE`).
TEXT_START_RE = re.compile(r" {0,3}(?:> {0,3}|(?:[-+*]|[0-9]{1,9}[.)]) {1,3})*")
INDENTED_RE = re.compile(r"(?:[-+*]|[0-9]{1,9}[.)])?[ \t]")


def team_kit_line(kit: team_project.TeamKit) -> str | None:
    """`Team kit: <release>, packs <list>`, then `, other plugins <list>` when the file names
    some, from the team kit file's values once both passed their checks; None otherwise. No value
    that failed is ever copied: the line says that there is one."""
    if kit.release is None or kit.packs is None:
        return None
    line = f"Team kit: {kit.release}, packs {', '.join(kit.packs) or 'none'}"
    if kit.others:
        line += f", other plugins {', '.join(kit.others)}"
    if kit.packs_problem:
        line += ", and a value that is no pack name"
    return line


def measured_team_kit(tracked: Path) -> team_project.TeamKit:
    """The team kit file of the team project `tracked`, as `team_project.read_team_kit` reads
    it. Could not measure for a file that is there and cannot be read (a folder at its path, a
    read the system refuses, text that is not TOML, as in the middle of a merge): composed
    without its values, the team block and the pointer would lose the `Team kit:` line an
    earlier write gave them. A file that is not there gives no values and stops nothing."""
    kit = team_project.read_team_kit(tracked)
    path = tracked / team_project.TEAM_KIT_FILE
    if not kit.measured or (kit.problem and workspace.present(path)):
        raise CouldNotMeasure(
            path,
            None,
            f"the team kit file cannot be read ({kit.problem}), so the Team kit: line of the "
            f"{scaffold.TEAM_BLOCK} block and of the pointer cannot be composed",
        )
    return kit


def _rules_in(path: Path, folder: Path) -> tuple[SourceLine, ...]:
    """The lines of the rules file `path`, which lies in `folder`; none when it is not there. Could
    not measure, as `read_document` reads a Markdown file (not UTF-8, a code fence that never
    closes), for a path that is no file, for a link, which could name a private file of this
    machine and copy its lines into a shared one, for a git merge conflict, whose markers every
    session would load, and for a kit marker outside a fence, which would end or nest a block
    inside the one that quotes it."""
    if not workspace.present(path):
        return ()
    if link_text.is_text(path):
        raise CouldNotMeasure(path, None, f"it {link_text.AS_TEXT}")
    if workspace.is_link(path):
        raise CouldNotMeasure(
            path, None, "it is a link; replace it with a file of its own"
        )
    opened = workspace.guard(folder, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, workspace.NOT_OPENED)
    if not workspace.is_file(opened, path):
        raise CouldNotMeasure(path, None, "it is not a file")
    # Asked of a file that passed the checks above alone, since it is read for the answer.
    if link_text.holds_a_saved_line(path):
        raise CouldNotMeasure(path, None, f"it {link_text.AS_TEXT}")
    document = read_document(path, opened)
    for first, last in workspace.conflict_hunks(document):
        raise CouldNotMeasure(
            path, first, f"a git merge conflict, lines {first} to {last}"
        )
    for line in document.lines:
        if not line.fenced and workspace.MARKER_RE.fullmatch(line.text):
            raise CouldNotMeasure(
                path,
                line.number,
                f"a kit block marker, which would break the {scaffold.TEAM_BLOCK} block "
                "that quotes this file",
            )
    return document.lines


def team_rules(folder: Path, tracked: Path) -> list[str]:
    """The lines of the team project's `TEAM_RULES_FILE`, verbatim; none when there is no such
    file. Could not measure as `_rules_in` is."""
    return [line.text for line in _rules_in(tracked / TEAM_RULES_FILE, folder)]


def team_block(
    pointer: Sequence[str], team_kit: str | None, rules: Sequence[str]
) -> list[str]:
    """The team block, begin marker to end marker: the lines `pointer` holds between its
    markers (a pointer composed with no `Team kit:` line), the lookup command, when a row needs
    an update, which `.ai/` folder a service's session uses, the `Team kit:` line when there is
    one, and the team's rules, each part a paragraph of its own."""
    lines = [TEAM_BLOCK_BEGIN, *pointer[1:-1]]
    for line in (LOOKUP_LINE, UPDATE_LINE, AI_FOLDER_LINE):
        lines += ["", line]
    if team_kit is not None:
        lines += ["", team_kit]
    if rules:
        lines += ["", *rules]
    return [*lines, TEAM_BLOCK_END]


def _size(lines: Sequence[str]) -> int:
    """The bytes of `lines`, each ended by a line feed."""
    return sum(len(line.encode("utf-8")) + 1 for line in lines)


def _measured(block: Sequence[str]) -> tuple[str, bool]:
    """The size of a team block and whether it fits both `TEAM_BLOCK_LINES` lines and
    `TEAM_BLOCK_BYTES` bytes."""
    lines, size = len(block), _size(block)
    fits = lines <= TEAM_BLOCK_LINES and size <= TEAM_BLOCK_BYTES
    return f"{lines:,} lines and {size:,} bytes", fits


def team_block_over(block: Sequence[str], rules: Sequence[str]) -> str | None:
    """Why the block may not be written, naming its size, the limit and the part that is over,
    the team's rules `rules` quotes: with its `Services:` line giving a count, no other part
    grows with the team. None when it fits."""
    size, fits = _measured(block)
    if fits:
        return None
    return (
        f"the {scaffold.TEAM_BLOCK} block would be {size}, over "
        f"its limit of {TEAM_BLOCK_LINES:,} lines and {TEAM_BLOCK_BYTES:,} bytes; the part "
        f"over it is {TEAM_RULES_FILE}, {len(rules):,} lines and {_size(rules):,} bytes of "
        "it: shorten that file"
    )


@dataclass(frozen=True)
class TeamBlockText:
    """The team block, begin marker to end marker, and why it may not be written: None when
    it fits its limit."""

    lines: tuple[str, ...]
    over: str | None


def _opened(folder: Path, path: Path) -> Path | None:
    """The path to open for the file at `path`, the one the guard returns; None when there is
    none. Could not measure for a path that resolves outside `folder` or is no file."""
    if not workspace.present(path):
        return None
    opened = workspace.guard(folder, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, workspace.NOT_OPENED)
    if not workspace.is_file(opened, path):
        raise CouldNotMeasure(path, None, "it is not a file")
    return opened


def _read(opened: Path, path: Path) -> bytes:
    """The bytes of the file `path`, read at `opened`; could not measure when the system
    refuses the read."""
    try:
        return opened.read_bytes()
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be read ({type(error).__name__})"
        ) from None


def _current(folder: Path, path: Path) -> bytes | None:
    """The bytes of the file at `path`, None when there is none; could not measure for a path
    that resolves outside `folder`, is no file, or cannot be read."""
    opened = _opened(folder, path)
    return None if opened is None else _read(opened, path)


def _linked_file(path: Path) -> bool:
    """Whether the file at `path` is a link, which the team block is never written through: a
    symlink or a junction, one that git keeps as a link and holds as text here, whatever the file holds
    by now (`link_text.takes_no_write`), or a hard link, a regular file with a second name, which the
    scaffold counts as a link too: a write would land in the file it links to. False when nothing is
    there; could not measure when the system refuses to say."""
    if workspace.is_link(path) or link_text.takes_no_write(path):
        return True
    try:
        status = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be looked at ({type(error).__name__})"
        ) from None
    return stat.S_ISREG(status.st_mode) and status.st_nlink > 1


def _link_in_the_way(path: Path, tracked: Path) -> Path | None:
    """The link that keeps the team block out of the `CLAUDE.md` at `path`: that file itself
    (`_linked_file`), or the `AGENTS.md` of the team project `tracked` where it is a link to that
    file, since the two are then one file and the write of one would undo the other's; None when
    there is none. Could not measure as `_linked_file` is."""
    if _linked_file(path):
        return path
    rules = tracked / RULES_FILE
    return rules if _same_folder(str(path), rules) else None


def _claude_document(path: Path, data: bytes) -> Document | None:
    """The `CLAUDE.md` whose bytes are `data`; None when it is not UTF-8 text or holds a code
    fence that never closes, which `workspace.placed_blocks`, reading the file again, names."""
    try:
        return parse_document(path, data.removeprefix(BYTE_ORDER_MARK).decode("utf-8"))
    except (UnicodeDecodeError, CouldNotMeasure):
        return None


def _import_block(document: Document) -> list[str] | None:
    """The workspace-import block of `document`, a `CLAUDE.md`, begin marker to end marker as
    it stands, so the team block can go beside it; None when it holds none, or none that is
    whole and the only one."""
    try:
        found = workspace.blocks_in(document, WORKSPACE_IMPORT)
    except CouldNotMeasure:
        return None
    if len(found) != 1:
        return None
    block = found[0]
    return [line.text for line in document.lines[block.begin_line - 1 : block.end_line]]


def rules_import_line(folder: Path, tracked: Path) -> str | None:
    """The line of the `CLAUDE.md` in the workspace folder `folder` that imports the rules of
    the team project `tracked`, a specs repository inside it: `@<specs folder>/AGENTS.md`, each
    space of the name written as `\\ `, and `./` before a name Claude Code reads only so
    (`BARE_NAME_RE`). None where the two are one folder (the parent layout and a monorepo),
    whose `CLAUDE.md` is the team project's own: one a write creates imports the `AGENTS.md`
    beside it (`_with_import`), and in one the team wrote the import is the team's to add."""
    if workspace.same_path(folder, tracked):
        return None
    return f"@{_needed_prefix(tracked)}{_import_name(tracked)}/{RULES_FILE}"


def _import_name(tracked: Path) -> str:
    return tracked.name.replace(" ", "\\ ")


def _needed_prefix(tracked: Path) -> str:
    return "" if BARE_NAME_RE.match(tracked.name) else "./"


def _name_refusal(tracked: Path) -> str:
    """Why no line can import a file of the folder `tracked`, with the way out; empty when one
    can."""
    for pattern, what in UNIMPORTABLE:
        if pattern.search(tracked.name) is not None:
            return (
                f"the specs folder's name holds {what}, and Claude Code loads no import of "
                "such a path; rename the folder, for the whole team"
            )
    return ""


def _line_with(
    lines: Sequence[str], start: int, pattern: re.Pattern[str]
) -> int | None:
    """The index of the first of `lines` from `start` on that holds `pattern`, None for none."""
    return next(
        (at for at in range(start, len(lines)) if pattern.search(lines[at])), None
    )


def _end_unsure(lines: Sequence[str], at: int, marked: bool) -> bool:
    """Whether line `at` of `lines` may open a block whose end is not certain: one of
    `UNSURE_RE`, a link definition (`DEFINITION_SIGN`), an unfinished tag above a blank line
    (`UNFINISHED_TAG_RE`), and, in a file `marked` with a byte order mark, a code fence or a
    longer comment on its first line, which then opens none."""
    text = lines[at]
    if BRACKET_RE.match(text) and any(DEFINITION_SIGN in line for line in lines[at:]):
        return True
    below = lines[at + 1] if at + 1 < len(lines) else text
    if UNFINISHED_TAG_RE.fullmatch(text) and BLANK_RE.match(below):
        return True
    if ONE_LINE_COMMENT_RE.fullmatch(text):
        return False
    opens = FENCE_OPEN_RE.fullmatch(text) or COMMENT_OPEN_RE.match(text)
    return marked and at == 0 if opens else UNSURE_RE.match(text) is not None


def _text_runs(lines: Sequence[str], marked: bool) -> Iterator[list[str]]:
    """The runs of lines of a `CLAUDE.md` that Claude Code was measured to read as text, each of
    them one paragraph or several that touch, a heading being a run of its own. Left out are the
    front matter, a code fence, an HTML comment that begins a line, and a tag that begins a line,
    up to the next blank line. The reading stops for good, with nothing yielded below, at the
    first line that may open a block whose end is not certain (`_end_unsure`, which `marked` is
    for), and at a fence or a comment that never closes."""
    run: list[str] = []
    at = workspace.below_front_matter(lines)
    while at is not None and at < len(lines):
        text = lines[at]
        end: int | None = at
        fence = FENCE_OPEN_RE.fullmatch(text)
        if _end_unsure(lines, at, marked):
            end = None
        elif fence is not None:
            close = rf"^ {{0,3}}{fence['run'] or fence['tildes']}[`~]* *$"
            end = _line_with(lines, at + 1, re.compile(close))
        elif COMMENT_OPEN_RE.match(text):
            if not ONE_LINE_COMMENT_RE.fullmatch(text):
                end = _line_with(lines, at + 1, COMMENT_CLOSE_RE)
                if run and any(map(UNDERLINE_RE.fullmatch, lines[at + 1 : end])):
                    end = None
        elif TAG_RE.match(text):
            blank = _line_with(lines, at + 1, BLANK_RE)
            end = len(lines) if blank is None else blank
            # The tag may open no block, and then what its lines open is read.
            if any(
                UNSURE_RE.match(lines[within]) or _end_unsure(lines, within, marked)
                for within in range(at + 1, end)
            ):
                end = None
        elif not BLANK_RE.search(text) and not MARKDOWN_HEADING_RE.match(text):
            run.append(text)
            at += 1
            continue
        if run and (end is None or TAG_RE.match(text)):
            # This line may be text of the paragraph above it, which is then no line alone.
            run.append("")
        yield run
        run = []
        if MARKDOWN_HEADING_RE.match(text):
            yield [text]
        at = None if end is None else end + 1
    yield run


def _may_be_a_link(data: bytes, tracked: Path) -> bool:
    """Whether a link definition in the file whose bytes are `data` could make a link of the
    brackets in the specs folder's name, wherever in the file each of the two stands."""
    return "]" in tracked.name and DEFINITION_SIGN.encode() in data


def _imports_rules(path: Path, data: bytes, tracked: Path) -> bool:
    """Whether the workspace folder's `CLAUDE.md` at `path`, whose bytes are `data`, imports the
    `AGENTS.md` of the specs repository `tracked`, whose name an import can hold, or the one beside
    it when `tracked` is that folder; not when it
    cannot be read as text. In doubt the answer is no: that costs one more import line, which
    Claude Code loads once, and a wrong yes costs the team's rules.

    The import is the path as `rules_import_line` writes it, or the same with `./` before a name
    that does not need it, with a space, a tab or the line's edge on both sides, but no space a
    backslash makes part of an earlier path. It counts only in the text `_text_runs` yields, on a
    line that is not indented like code, and with none of the signs of `HIDES_RE` before it in
    its run, code spans that open and close on one line aside. For a name with a `LONE_SIGN_RE`
    sign it counts only alone in its run, and for one with a bracket only in a file with no link
    definition. So some imports Claude Code loads read as missing, such as one with a full stop
    after it, one in bold, one below a stray backtick, and one of the `CLAUDE.md` there, since
    what that file imports is not known. That the imported file is there is
    `_no_import_reason`'s to say."""
    document = _claude_document(path, data)
    if document is None or CR_FRONT_MATTER_RE.match(data):
        return False
    beside = workspace.same_path(path.parent, tracked)
    if not beside and _may_be_a_link(data, tracked):
        return False
    lines = [line.text for line in document.lines]
    alone = not beside and LONE_SIGN_RE.search(tracked.name) is not None
    prefix = ("" if beside else re.escape(_needed_prefix(tracked))) or r"(?:\./)?"
    name = "" if beside else f"{re.escape(_import_name(tracked))}/"
    imported = re.compile(
        rf"(?<![^ \t])(?<!\\ )@{prefix}{name}"
        rf"{re.escape(RULES_FILE)}(?![^ \t])"
    )
    for run in _text_runs(lines, data.startswith(BYTE_ORDER_MARK)):
        hidden = False
        for line in run:
            text = CODE_SPAN_RE.sub(CUT_OUT, line)
            start = TEXT_START_RE.match(text)
            begin = 0 if start is None else start.end()
            found = imported.search(text)
            if (
                found is not None
                and not hidden
                and not INDENTED_RE.match(text, begin)
                and not HIDES_RE.search(text[: found.start()])
                and (
                    not alone or (len(run) == 1 and found.span() == (begin, len(text)))
                )
            ):
                return True
            hidden = hidden or HIDES_RE.search(text) is not None
    return False


def _with_import(
    folder: Path, tracked: Path, beside: list[str] | None
) -> list[str] | None:
    """`beside`, the workspace-import block of the `CLAUDE.md` of the workspace folder `folder`
    (None when there is none), with the import of the specs repository `tracked` in it: a new
    block of that one line, or the line and a blank line added first in the block that is there,
    so that none of its own lines, which stay, can hide it. In the other layouts the line imports
    the `AGENTS.md` beside that `CLAUDE.md`. `beside` itself for a name no import can hold
    (`UNIMPORTABLE`)."""
    line = rules_import_line(folder, tracked)
    if line is None:
        line = f"@{RULES_FILE}"
    elif _name_refusal(tracked):
        return beside
    if beside is None:
        return [WORKSPACE_IMPORT_BEGIN, line, WORKSPACE_IMPORT_END]
    return [beside[0], line, "", *beside[1:]]


def _file_diff(shown_path: str, before: bytes | None, after: bytes) -> list[str]:
    """A unified diff of a file's text before and after, line endings and a byte order mark
    aside, the file's absence being no lines. It shows no line of context: the lines it adds or
    takes out are the team block's, composed from the team project's files, and the title and the
    import the kit writes, and a line of the team's own text beside them is never printed."""
    old = (
        [] if before is None else split_lines(before.decode("utf-8", errors="replace"))
    )
    new = split_lines(after.decode("utf-8", errors="replace"))
    return list(
        difflib.unified_diff(
            old, new, f"{shown_path} (now)", f"{shown_path} (after)", n=0, lineterm=""
        )
    )


def placed_team_block(
    folder: Path, block: Sequence[str], tracked: Path, add_import: bool
) -> tuple[bytes | None, bytes]:
    """The parent `CLAUDE.md` of the workspace folder `folder`, now (None when absent) and with
    `block` in place: a block it holds is replaced where it stands, else the block goes right
    after its workspace-import block, else under its title, beside the import a seeded file
    holds on its next line; every other byte is kept. A new file is `CLAUDE_HEADER` and the
    block. With `add_import` it gets the import of the rules of the team project `tracked`, in
    the workspace-import block above the team block (`_with_import`); whether it needs one is
    the caller's to say. Could not measure as
    `workspace.placed_blocks` is, so for a broken or a second workspace-import block too when
    the import has to go in."""
    path = folder / CLAUDE_FILE
    before = _current(folder, path)
    blocks: list[tuple[str, Sequence[str]]] = [(scaffold.TEAM_BLOCK, block)]
    document = None if before is None else _claude_document(path, before)
    beside = None if document is None else _import_block(document)
    if add_import:
        beside = _with_import(folder, tracked, beside)
    if beside is not None:
        blocks.insert(0, (WORKSPACE_IMPORT, beside))
    return before, workspace.placed_blocks(folder, path, blocks, CLAUDE_HEADER)


# One line of a text with the ending it had, as `split_lines` cuts it: CRLF, CR or LF, and none
# for a last line that ends the file without one.
LINE_WITH_END_RE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\Z")


def _placed_by_a_write(document: Document, block: workspace.MarkedBlock) -> bool:
    """Whether the team block `block` stands where a write puts a new one
    (`workspace.placed_blocks`): at the top of the file, or a blank line below what stays above a
    block there (`workspace.lines_above_blocks`) or below its workspace-import block."""
    begin = block.begin_line
    if begin == 1:
        return True
    if begin < 3 or document.lines[begin - 2].text.strip():
        return False
    above = document.lines[begin - 3].number
    if workspace.lines_above_blocks(document.lines) == above:
        return True
    try:
        imports = workspace.blocks_in(document, WORKSPACE_IMPORT)
    except CouldNotMeasure:
        # A write puts the team block beside no broken workspace-import block.
        return False
    return any(found.end_line == above for found in imports)


def taken_out_team_block(folder: Path, path: Path) -> tuple[bytes, bytes] | None:
    """The `CLAUDE.md` at `path` now and with its team block taken out, which the old layout
    keeps none of, read as a write reads it, so a write and then the way back give the file back
    byte for byte. The blank lines a write put beside the block go with it: where a write puts
    one (`_placed_by_a_write`), the blank line before it and the one after it, which the write
    adds unless a blank line is already there. A file that had a blank line there reads the same
    once written as one that had none, so it comes back without that line. Anywhere else, where
    a person moved the block, the blank line before it goes when a blank line or the end of the
    file follows, as `workspace.placed_blocks` takes a block out. Every other byte is kept, line
    endings and a byte order mark included. None when there is no such file or it holds no team
    block. Could not measure as a write's reading is (`workspace.read_kit_document`: a merge
    conflict over the team block, then not UTF-8 text, a code fence that never closes, which
    would hide a block below it), for a file that is no file or cannot be read, and for a team
    block with broken markers or a second one."""
    opened = _opened(folder, path)
    if opened is None:
        return None
    # The bytes come first: a write compares them, so a save after them stops it.
    before = _read(opened, path)
    document = workspace.read_kit_document(path, opened, scaffold.TEAM_BLOCK)
    found = workspace.blocks_in(document, scaffold.TEAM_BLOCK)
    if not found:
        return None
    if len(found) > 1:
        raise CouldNotMeasure(
            path,
            found[1].begin_line,
            f"a second {scaffold.TEAM_BLOCK} block; the first begins at line "
            f"{found[0].begin_line}",
        )
    changed = CouldNotMeasure(path, None, "the file changed while it was read")
    try:
        text = before.removeprefix(BYTE_ORDER_MARK).decode("utf-8")
    except UnicodeDecodeError:
        raise changed from None
    lines = [line.group() for line in LINE_WITH_END_RE.finditer(text)]
    if len(lines) != len(document.lines):
        raise changed
    head, tail = lines[: found[0].begin_line - 1], lines[found[0].end_line :]
    if _placed_by_a_write(document, found[0]):
        if head:
            head.pop()
        if tail and not tail[0].strip():
            tail.pop(0)
    elif head and not head[-1].strip() and (not tail or not tail[0].strip()):
        head.pop()
    mark = BYTE_ORDER_MARK if before.startswith(BYTE_ORDER_MARK) else b""
    return before, mark + "".join([*head, *tail]).encode("utf-8")


def composed_team_block(
    workspace_folder: Path,
    tracked: Path,
    services: Sequence[str],
    kit: team_project.TeamKit,
    drafted: Sequence[str] = (),
) -> TeamBlockText:
    """The team block of the team project `tracked`, whose services sit in `workspace_folder`:
    the pointer's lines for `services`, the lookup, the team kit's line and the team's rules,
    with the lines `drafted` below them as if the team's file held them.
    Over its limit, the `Services:` line gives the count of services alone
    (`SERVICES_COUNTED`) when that is shorter than the names, and `over` says why a block
    still over may not be written. Could not measure as `team_rules` is."""
    pointer = pointer_block(
        spec_location(workspace_folder, tracked),
        map_location(workspace_folder, tracked),
        services,
    )
    kit_line = team_kit_line(kit)
    rules = [*team_rules(workspace_folder, tracked), *drafted]
    block = team_block(pointer, kit_line, rules)
    listed = services_line(services)
    counted = SERVICES_COUNTED.format(count=len(dict.fromkeys(services)))
    if team_block_over(block, rules) is not None and len(counted.encode()) < len(
        listed.encode()
    ):
        shortened = [counted if line == listed else line for line in pointer]
        block = team_block(shortened, kit_line, rules)
    return TeamBlockText(tuple(block), team_block_over(block, rules))


def _no_import_reason(folder: Path, tracked: Path) -> str:
    """Why no line of the `CLAUDE.md` in the workspace folder `folder` can load the `AGENTS.md`
    of the specs repository `tracked`, with the way out: its name (`_name_refusal`), or no such
    file inside the workspace folder, links followed as Claude Code follows them. Empty when one
    can."""
    refusal = _name_refusal(tracked)
    if refusal:
        return refusal
    if workspace.guard(folder, tracked).path is None:
        return RULES_ELSEWHERE
    return "" if workspace.is_file(tracked / RULES_FILE) else NO_RULES_FILE


def _says_something(block: workspace.MarkedBlock) -> bool:
    """Whether the team block `block` tells a session anything: a line that is neither blank nor a
    heading is left once its comments are out."""
    text = COMMENT_RE.sub("", "\n".join(line.text for line in block.body))
    return any(
        line.strip() and not MARKDOWN_HEADING_RE.match(line)
        for line in text.splitlines()
    )


@link_text.one_run()
def parent_claude(
    workspace_folder: Path, tracked: Path, services: Sequence[str]
) -> team_project.ParentClaude:
    """`team_project.ComposeParentClaude`: the workspace folder's `CLAUDE.md` with the team block
    of the team project `tracked` in place, composed as a write of the map composes it, and in
    the specs layout with the import of its rules, added when the file has none. A
    `CLAUDE.md` that is a link, a hard link included, or one file with the `AGENTS.md` linked to
    it, is never written: the link (`_link_in_the_way`) comes back marked `link`, with no bytes.
    Could not measure when the block cannot
    be composed (the team kit file, as `measured_team_kit` reads it, included), and when it is
    over its limit. An import that would load nothing (`_no_import_reason`), or that would not be
    read where the file's own kit blocks stand (`NO_READABLE_PLACE`, `NAME_MAY_BE_A_LINK`), is not
    written, and the answer says why."""
    block = composed_team_block(
        workspace_folder, tracked, services, measured_team_kit(tracked)
    )
    if block.over is not None:
        raise CouldNotMeasure(tracked / TEAM_RULES_FILE, None, block.over)
    path = workspace_folder / CLAUDE_FILE
    link = _link_in_the_way(path, tracked)
    if link is not None:
        refusal = team_project.LINKED_CLAUDE
        if link_text.takes_no_write(link):
            refusal = f"it {link_text.AS_TEXT}"
        return team_project.ParentClaude(
            link, False, b"", (), link=True, refusal=refusal
        )
    before, alone = placed_team_block(
        workspace_folder, block.lines, tracked, add_import=False
    )
    after, rules = alone, None
    line = rules_import_line(workspace_folder, tracked)
    if line is not None:
        refusal = _no_import_reason(workspace_folder, tracked)
        present = False
        if not refusal:
            present = before is not None and _imports_rules(path, before, tracked)
        # Judged with the new block in place too: the one it replaces may hold the only import.
        if not refusal and not (present and _imports_rules(path, alone, tracked)):
            _, after = placed_team_block(
                workspace_folder, block.lines, tracked, add_import=True
            )
            if not _imports_rules(path, after, tracked):
                linked = _may_be_a_link(after, tracked)
                refusal = NAME_MAY_BE_A_LINK if linked else NO_READABLE_PLACE
                present, after = False, alone
        rules = team_project.RulesImport(line, present, refusal)
    elif before is not None and workspace.is_file(tracked / RULES_FILE):
        # That `CLAUDE.md` is committed and the import the team's to add, so no write adds it.
        rules = team_project.RulesImport(
            f"@{RULES_FILE}", _imports_rules(path, before, tracked)
        )
    diff = _file_diff(shown(path, workspace_folder), before, after)
    document = None if before is None else _claude_document(path, before)
    return team_project.ParentClaude(
        path,
        before == after,
        after,
        tuple(diff),
        absent=before is None,
        block_there=document is not None
        and any(
            map(_says_something, workspace.blocks_in(document, scaffold.TEAM_BLOCK))
        ),
        block_current=before == alone,
        rules_import=rules,
        before=before,
    )


def _interface_name(value: str) -> str:
    return value.split("@", 1)[0].strip()


def overview_block(rows: Sequence[MapRow]) -> list[str]:
    """One line per row, every fact taken from the rows: "consumed by" names each other row
    whose Consumes holds one of this row's interfaces, matched by name, version ignored."""
    lines = [OVERVIEW_BEGIN, "## Workspace overview"]
    for row in rows:
        produced = split_values(row.cells[PRODUCES], EMPTY)
        if produced:
            names = {_interface_name(value) for value in produced}
            consumers = [
                other.service
                for other in rows
                if other is not row
                and any(
                    _interface_name(value) in names
                    for value in split_values(other.cells[CONSUMES], EMPTY)
                )
            ]
            consumed = ", ".join(dict.fromkeys(consumers)) or "no service"
            what = f"produces {', '.join(produced)}, consumed by {consumed}"
        else:
            what = "produces no interface"
        language = row.cells[LANGUAGE] or EMPTY
        rules = row.cells[RULES] or EMPTY
        tests = row.cells[TEST_COMMAND] or EMPTY
        lines.append(
            f"- **{row.service}** ({language}): {what}. Rules {rules}; tests {tests}."
        )
    lines.append(OVERVIEW_END)
    return lines


# --- the run ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Report:
    lines: tuple[str, ...]  # ASCII, no control character
    exit_code: int


class _Stop(Exception):
    """A run that cannot go on: could not measure, nothing written."""


def _cell_safe(value: str) -> bool:
    """Whether `value` can stand in a table cell and a printed line as it is."""
    return (
        bool(value)
        and value == value.strip()
        and value.isascii()
        and UNPRINTABLE_RE.search(value) is None
        and "|" not in value
        and "`" not in value
    )


def _git_environment() -> dict[str, str]:
    """The environment without the variables that point git at another repository, and in which git
    fetches no missing object: `ls-files` would, for a folder of a sparse index."""
    redirecting = {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_CEILING_DIRECTORIES",
    }
    kept = {key: value for key, value in os.environ.items() if key not in redirecting}
    # A git older than 2.45 ignores the first. The second then allows only a transport that git does
    # not have; an empty list would allow one with an empty name, which a setting can define.
    return kept | {"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"}


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [find_program("git"), "-c", "core.fsmonitor=", "-C", str(folder), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env=_git_environment(),
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise _Stop(f"git could not be run ({type(error).__name__})") from None


def _place(workspace_folder: Path, folder: Path) -> str:
    if workspace.same_path(folder, workspace_folder):
        return "the workspace folder"
    return shown(folder, workspace_folder)


def _same_folder(printed: str, folder: Path) -> bool:
    try:
        return os.path.samefile(printed, folder)
    except OSError:
        return False


def _usable(workspace_folder: Path, tracked: Path, map_file: bool) -> None:
    """The tracked location's rules: the workspace folder or a folder directly inside it, the
    top folder of a git repository (`git rev-parse --show-toplevel`), and a repository that
    does not ignore `.specs/` (`git check-ignore` of a path under it exits 1), so a spec written
    there is shared. For a run that would write the map file (`map_file`), the same for the map
    file's path, and its `.ai`, when there is one, a folder inside the workspace. The ignore
    rules are read with `--no-index`, which reads no index, so no index hook of the repository
    runs; for a path no repository tracks, that answer is the same."""
    place = _place(workspace_folder, tracked)
    is_workspace = workspace.same_path(tracked, workspace_folder)
    if not is_workspace and not workspace.same_path(tracked.parent, workspace_folder):
        raise _Stop(
            f"the tracked location {tracked.name} is neither the workspace folder nor a "
            "folder directly inside it"
        )
    if not is_workspace and (
        workspace.is_link(tracked) or not _cell_safe(tracked.name)
    ):
        raise _Stop(
            f"the tracked location {place} is a link, or its name cannot be written"
        )
    if workspace.guard(workspace_folder, tracked).path is None or not _folder(
        tracked, f"the tracked location {place}"
    ):
        raise _Stop(
            f"the tracked location {place} is not a folder inside the workspace"
        )
    top = _git(tracked, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or not _same_folder(top.stdout.strip(), tracked):
        raise _Stop(
            f"the tracked location {place} is not the top folder of a git repository"
        )
    ignored = _git(tracked, "check-ignore", "--no-index", "-q", ".specs/probe")
    if ignored.returncode == 0:
        raise _Stop(
            f"the tracked location {place} ignores .specs/, so a spec written there would "
            "never be committed"
        )
    if ignored.returncode != 1:
        raise _Stop(f"git could not say whether {place} ignores .specs/")
    if not map_file:
        return
    workspace.missing_folder(workspace_folder, tracked / workspace.MAP_FOLDER)
    ignored = _git(tracked, "check-ignore", "--no-index", "-q", workspace.MAP_FILE)
    if ignored.returncode == 0:
        raise _Stop(
            f"the tracked location {place} ignores {workspace.MAP_FILE}, so the team map "
            "written there would never be committed; re-include it in that repository's "
            ".gitignore, or keep the table in AGENTS.md with --in-agents-md"
        )
    if ignored.returncode != 1:
        raise _Stop(f"git could not say whether {place} ignores {workspace.MAP_FILE}")


def _tracked(
    workspace_folder: Path, given: Path | None, existing: workspace.MarkedBlock | None
) -> Path:
    if existing is not None:
        recorded = existing.tracked_location
        if given is not None and not workspace.same_path(given, recorded):
            where = f"{shown(existing.path, workspace_folder)}:{existing.begin_line}"
            raise _Stop(
                f"the team map records the spec location {_place(workspace_folder, recorded)} "
                f"({where}), and --tracked-location names {_place(workspace_folder, given)}; "
                "run with the recorded one, or move the team map first"
            )
        return recorded
    if given is None:
        raise _Stop(
            "--tracked-location is required until the team map records the spec location: "
            "no map file or AGENTS.md searched holds a team-map block"
        )
    return given


def _arguments(
    workspace_folder: Path, tracked: Path | None, rules_draft: Path | None
) -> tuple[Path, Path | None]:
    for flag, path in (
        ("--workspace", workspace_folder),
        ("--tracked-location", tracked),
        ("--rules-draft", rules_draft),
    ):
        if path is not None and not path.is_absolute():
            raise _Stop(
                f"{flag} {path.as_posix()} is a relative path; every path argument is absolute"
            )
    folder = Path(os.path.normpath(workspace_folder))
    if not _folder(folder, f"the --workspace folder {folder.name}"):
        raise _Stop(f"the --workspace folder {folder.name} is not a folder")
    return folder, None if tracked is None else Path(os.path.normpath(tracked))


def _folder(path: Path, named: str) -> bool:
    """Whether `path` is a folder. A stat the system refuses stops the run naming the folder
    as `named` does, never with an error line holding the machine's full path, which
    `Path.is_dir` would raise."""
    try:
        return workspace.is_folder(path)
    except CouldNotMeasure as problem:
        raise _Stop(f"{named}: {problem.what}") from None


def _language_source(root: Path) -> Path | None:
    """The first file under `root` the walk reaches that is a Language source."""
    return next(
        (path for path in _walk(root).files if _language_rank(path.name) is not None),
        None,
    )


@dataclass
class _Prepared:
    workspace: Path
    tracked: Path
    agents: Path
    map_file: Path  # the tracked location's `.ai/team-map.md`
    rows: tuple[TeamMapRow, ...]
    scan: workspace.WorkspaceScan
    columns: tuple[str, ...]  # the team map's header, or the kit's when there is no map
    found: workspace.TeamMapSearch  # where the search found the team's table
    # The entries of the map file's provenance block, by service: none when it holds no block,
    # and none read in a run with `--in-agents-md`, which writes no block.
    recorded: Mapping[str, provenance.Entry] = field(
        default_factory=dict[str, provenance.Entry]
    )
    # The clones block's records, by service, read and written as `recorded` is.
    clones: Mapping[str, clone_facts.Clone] = field(
        default_factory=dict[str, clone_facts.Clone]
    )
    # What `map_file` and `agents` held before the run read anything there that it goes by, None for no
    # file. A write goes only over a file that still holds it.
    map_before: bytes | None = None
    agents_before: bytes | None = None
    # Whether the map file the way back removes holds a provenance block whose markers are
    # whole, found by its markers alone and never read; False in every other run.
    held_block: bool = False


def _recorded(folder: Path, map_file: Path) -> dict[str, provenance.Entry]:
    """The entries of the provenance block of `map_file`, none when it holds no block. A block
    the parser cannot read stops the run before anything is written, the dry run too, naming the
    map file and the line and saying how to repair it (`provenance.REPAIR`)."""
    try:
        return provenance.read(folder, map_file) or {}
    except CouldNotMeasure as refused:
        raise CouldNotMeasure(
            refused.path,
            refused.line,
            f"{BLOCK_UNREADABLE}: {refused.what}; {provenance.REPAIR}",
        ) from None


@dataclass(frozen=True)
class _Located:
    """What a run knows once its tracked location is usable: the workspace folder and the tracked
    location, the team project."""

    workspace: Path
    tracked: Path


def _located(
    workspace_folder: Path,
    tracked_location: Path | None,
    in_agents_md: bool,
    rules_draft: Path | None,
) -> _Located:
    folder, given = _arguments(workspace_folder, tracked_location, rules_draft)
    tracked = _tracked(folder, given, workspace.search_team_map(folder).block)
    _usable(folder, tracked, map_file=not in_agents_md)
    return _Located(folder, tracked)


def _shared_by_address(rows: Sequence[TeamMapRow]) -> set[str]:
    """The services whose row holds a Clone URL, so a team shares them."""
    return {
        row.service
        for row in rows
        if dict(row.cells).get(CLONE_URL, EMPTY) not in ("", EMPTY)
    }


def _no_services(
    folder: Path,
    tracked: Path,
    rows: Sequence[TeamMapRow],
    scan: workspace.WorkspaceScan,
) -> str:
    """The stop for a workspace with no service to index, with the way out that fits it: with a
    team map, to clone a service of it; where the tracked location is the workspace folder and
    no row holds a clone URL, so it can be a monorepo, to write its list of service folders. A
    monorepo whose lists name nothing says why, an untracked declaration among them."""
    cloned = bool(_shared_by_address(rows))
    said = [NO_SERVICE]
    if rows and (cloned or scan.service_folders is None):
        said.append(NONE_CLONED)
    if not cloned and workspace.same_path(tracked, folder):
        said.append(NO_SERVICE_FOLDER)
    return "; ".join([*said, *(scan.service_folders or ())])


def _prepare(located: _Located, in_agents_md: bool) -> _Prepared:
    folder, tracked = located.workspace, located.tracked
    agents = tracked / RULES_FILE
    map_file = workspace.map_path(tracked)
    # Before the search whose rows the run goes by, which therefore runs once more: a cell that somebody
    # fills while the services are read is not in those rows, and the write has to see that.
    map_before, agents_before = _current(folder, map_file), _current(folder, agents)
    found = workspace.search_team_map(folder)
    existing = found.block
    held_block = False
    if in_agents_md and found.map_file is not None:
        kept = _team_text(folder, found.map_file.path)
        # The way back removes the map file with all the kit wrote there: the header, the
        # team-map and overview blocks, and a provenance block whose markers are whole, whatever
        # it holds. Any other line is the team's and stops the run, the lines of a provenance
        # block with a broken marker too.
        if kept is not None:
            raise _Stop(
                f"{shown(found.map_file.path, folder)}:{kept} holds text outside its header "
                "and its blocks, which the way back would remove with the file; move that "
                "text out of the map file, then run again"
            )
        # Every provenance marker outside the team-map and overview blocks is whole here, and
        # finding one parses nothing. A marker inside one of them is that block's text, and is
        # not a provenance block: the refusal it gives here reads as no block.
        try:
            held_block = bool(
                workspace.marked_blocks(
                    folder, found.map_file.path, workspace.PROVENANCE
                )
            )
        except CouldNotMeasure:
            held_block = False
    for path in (map_file, agents):
        if link_text.takes_no_write(path):  # a link on this disk is written through
            raise CouldNotMeasure(path, None, f"it {link_text.AS_TEXT}")
        overviews = workspace.marked_blocks(folder, path, workspace.OVERVIEW)
        if len(overviews) > 1:
            raise CouldNotMeasure(
                path, overviews[1].begin_line, f"two {workspace.OVERVIEW} blocks"
            )
    recorded = {} if in_agents_md else _recorded(folder, map_file)
    clones = {} if in_agents_md else clone_facts.read(folder, map_file)
    scan = service_scan(folder, tracked)
    rows: tuple[TeamMapRow, ...] = ()
    columns: tuple[str, ...] = TEAM_MAP_COLUMNS
    if existing is not None:
        columns, rows = read_team_map_table(
            existing.path, existing.body, existing.begin_line
        )
    location = spec_location(folder, tracked)
    for block in (found.map_file, found.old_table, found.pointer):
        if block is None:
            continue
        if block is found.pointer:
            services = [row.service for row in rows]
            named = {*recorded, *(repository.name for repository in scan.repositories)}
            kit_line = team_kit_line(team_project.read_team_kit(tracked)) or ""
            line = _text_in_pointer(block, location, services, named, kit_line)
            part = "the pointer"
        else:
            line, part = _text_beside_table(block, location), "its table"
        if line is None:
            continue
        what = (
            f"{shown(block.path, folder)}:{line} holds text inside the {workspace.TEAM_MAP} "
            f"block that is no part of {part}, which a write would remove"
        )
        if block is found.pointer:
            # A merge of `AGENTS.md` can keep two of the kit's own lines, and the one named here is
            # the kit's when the team's looks more like what this run writes.
            raise _Stop(
                f"{what}. Where the pointer holds two `Services:` or two `Team kit:` lines, look "
                "at both first: this one may be the kit's, and the other one your team's. Move "
                "your team's text below the block's end marker, delete an older line of the "
                "kit's, such as one that a merge kept, then run again"
            )
        # The way back removes the map file, so below the block the text would go with it.
        goes = in_agents_md and block.in_map_file
        where = "out of the map file" if goes else "below the block's end marker"
        raise _Stop(f"{what}; move that text {where}, then run again")
    if not scan.repositories:
        raise _Stop(_no_services(folder, tracked, rows, scan))
    return _Prepared(
        folder,
        tracked,
        agents,
        map_file,
        rows,
        scan,
        columns,
        found,
        recorded,
        clones,
        map_before,
        agents_before,
        held_block,
    )


def _held_pipe(prepared: _Prepared, service: str) -> str:
    """The stop for a service whose name holds a pipe, which only a row the team wrote can: in
    the pointer's `Services:` line, any line with a pipe reads as a table, and every later run
    would stop at the pointer. Names the row's file and line."""
    rows = [row for row in prepared.rows if row.service == service]
    block = prepared.found.block
    where = (
        _where(block.path, rows[0].line, prepared.workspace)
        if rows and block is not None
        else "the team map"
    )
    return (
        f"{where}: the service {service} holds a pipe, and a line with a pipe in the pointer "
        "reads as a table; rename the service, or keep the old layout with --in-agents-md"
    )


@dataclass(frozen=True)
class _Once:
    """A line that a `team-map` block holds once: its form, and how far the text of one is from what
    this run writes there. Of several in that form the nearest is the kit's, of equally near ones the
    first, and each other one is the team's. A wrong choice costs the team its line: whoever moves
    the kit's out as the stop says leaves the other one to the next write."""

    form: str
    apart: Callable[[str], tuple[int, ...]]


def _at_the_place(location: str) -> _Once:
    """The Spec location line: the one that says `location`, this run's, else the first, as after a
    rename of the specs repository."""
    return _Once(SPEC_LOCATION, lambda text: (text != location,))


def _with_the_values(form: str, written: str, known: Iterable[str]) -> _Once:
    """A line that lists values: the one with the fewest that are neither in `written`, this run's
    line, nor in `known`, then the one that shares most with `written`, since some may have changed
    after the last write."""

    def values(text: str) -> set[str]:
        return {*re.findall(r"[^\s,]+", text)}

    today = values(written)
    sure = today | values(" ".join(known))
    return _Once(
        form, lambda text: (len(values(text) - sure), len(values(text) ^ today))
    )


def _team_line(
    lines: Sequence[SourceLine], once: Sequence[_Once], forms: Sequence[str] = ()
) -> int | None:
    """The number of the first of `lines`, of a `team-map` block, that holds text the team wrote and
    a write would drop; None when none does. The kit's are blank lines, the heading, each text in one
    of `forms`, and one of each of `once`. Another one, such as a Spec location line that names a
    second specs repository, is the team's.

    A paragraph is read as one text, because a formatter that breaks long lines breaks the kit's
    too, and that is nobody's edit."""
    single = [(_whole(line.form), line.apart) for line in once]
    kit = [*(form for form, _ in single), *(_whole(form) for form in forms)]
    stands: dict[re.Pattern[str], list[tuple[int, str]]] = {}
    theirs: list[int] = []
    for empty, group in itertools.groupby(
        lines, lambda line: line.text.strip() in ("", TEAM_MAP_HEADING)
    ):
        said = [] if empty else [(line.number, line.text.strip()) for line in group]
        text = " ".join(line for _, line in said)
        starts = [*itertools.accumulate((len(line) + 1 for _, line in said), initial=0)]
        at = 0
        while at < len(text):
            number = said[bisect.bisect_right(starts, at) - 1][0]
            match = next(
                (whole for form in kit if (whole := form.match(text, at))), None
            )
            if match is None:
                theirs.append(number)
                break
            stands.setdefault(match.re, []).append((number, match.group().strip()))
            at = match.end()
    for form, apart in single:
        if several := stands.get(form):
            several.remove(min(several, key=lambda line: apart(line[1])))
            theirs += [number for number, _ in several]
    return min(theirs, default=None)


def _whole(form: str) -> re.Pattern[str]:
    """`form` as a pattern that never takes half a word."""
    return re.compile(rf"(?:{form})(?:\s|\Z)")


def _text_beside_table(block: workspace.MarkedBlock, location: str) -> int | None:
    """`_team_line` of the `team-map` block `block` that holds the table, less the table's lines."""
    where = f"the {workspace.TEAM_MAP} block"
    table = read_table(
        block.path, where, block.begin_line, block.body, TEAM_MAP_COLUMNS
    )
    inside = range(table.line, table.line + 2 + len(table.rows))
    beside = [line for line in block.body if line.number not in inside]
    return _team_line(beside, [_at_the_place(location)])


def _text_in_pointer(
    block: workspace.MarkedBlock,
    location: str,
    services: Sequence[str],
    named: Collection[str],
    kit_line: str,
) -> int | None:
    """`_team_line` of the pointer `block`. Its sentence and `Team kit:` line may be of any release,
    and its `Services:` line names `services`, those of the map's rows, `named` and older ones: a
    name that is none of these two and holds a blank, markup or an address, or ends as a sentence
    does, counts as text of the team's, since nothing else tells the two apart. The line names none,
    and the next one may be a line of the kit's, when no folder had a name that goes into a table."""
    known = [
        rf"{re.escape(name)}(?=[\s,]|\Z)"
        for name in sorted({*services, *named}, key=len, reverse=True)
    ]
    name = "|".join([*known, r"(?!Team kit: |Services:)[^\s,*`:<>()\[\]]+(?<![.;!?])"])
    # Nothing is tried twice in it (`(?>`), so a long line takes no longer for each name it holds.
    listed = rf"Services:(?> (?:{name})(?:, (?:{name}))*)?"
    once = [
        _at_the_place(location),
        _with_the_values(listed, services_line(services), named),
        _with_the_values(TEAM_KIT, kit_line, PACKS),
    ]
    return _team_line(block.body, once, POINTER_FORMS)


def _team_text(folder: Path, map_file: Path) -> int | None:
    """The number of the first line of the map file that the way back would remove with the
    file and that the kit never wrote: a line outside its `team-map`, `workspace-overview`,
    `workspace-clones` and `workspace-provenance` blocks that is neither blank nor a line of
    `MAP_HEADER`. None when it
    holds nothing else. Every provenance block whose markers are whole is the file's own, and
    what it holds is never read as records; the file must still be UTF-8 text whose code fences
    close, which `read_document` requires of every line before any block is found. A provenance
    block whose markers `blocks_in` refuses is not the kit's block, though a whole one beside it
    stays the file's own: none of its lines is the file's own, so the first line that is not is
    the team's text above it, else its first line (a begin with no end, an end with no begin, or
    the first of two begins). A refused marker of the `team-map` or the overview block is could
    not measure. The map file is new with this layout, so `MAP_HEADER` is the only header one
    can hold; a changed header must keep the old one's lines here, or every older map file reads
    as the team's text."""
    opened = workspace.guard(folder, map_file).path
    if opened is None:
        raise CouldNotMeasure(map_file, None, workspace.NOT_OPENED)
    document = read_document(map_file, opened)
    inside: set[int] = set()
    for block in (workspace.TEAM_MAP, workspace.OVERVIEW, workspace.CLONES):
        for found in workspace.blocks_in(document, block):
            inside.update(range(found.begin_line, found.end_line + 1))
    # Only this call's refusal is caught, so a broken marker of the other two still raises. A
    # refusal names the broken block's first marker or a later one, so the document before that
    # line is read again, and each refusal shortens it.
    whole: list[workspace.MarkedBlock] | None = None
    before = document
    while whole is None:
        try:
            whole = workspace.blocks_in(before, workspace.PROVENANCE)
        except CouldNotMeasure as refused:
            # A refusal that names no line is not a marker's, so it stands.
            if refused.line is None:
                raise
            before = Document(document.path, before.lines[: refused.line - 1])
    for found in whole:
        inside.update(range(found.begin_line, found.end_line + 1))
    header = set(MAP_HEADER)
    for line in document.lines:
        if line.number not in inside and line.text.strip() and line.text not in header:
            return line.number
    return None


def _printable(line: str) -> str:
    """ASCII with no control character, whatever a file or an argument held."""
    return UNPRINTABLE_RE.sub("?", checks.ascii_safe(line))


def _where(path: Path, line: int | None, root: Path) -> str:
    where = shown(path, root)
    return where if line is None else f"{where}:{line}"


def _section(title: str, lines: Sequence[str]) -> list[str]:
    return [f"{title}: {len(lines)}", *lines]


@dataclass(frozen=True)
class _Composed:
    """What a run would write: `AGENTS.md`'s bytes, and the map file's, None in the old layout,
    which writes no map file; and the parent `CLAUDE.md`'s with the team block in place, its
    bytes now (None when absent), the block itself and why it may not be written (None when it
    fits). The old layout writes no team block: its `CLAUDE.md` bytes, when there are any, are
    the file with the block an earlier write left taken out (`team_block_removed`); a
    `CLAUDE.md` that is a link and still holds such a block is left as it is (`linked_block`)."""

    agents: bytes
    map_file: bytes | None
    claude: bytes | None = None
    claude_before: bytes | None = None
    team_block: tuple[str, ...] = ()
    team_block_over: str | None = None
    team_block_removed: bool = False
    linked_block: bool = False


def _composed(
    prepared: _Prepared,
    team: Sequence[str],
    overview: Sequence[str],
    pointer: Sequence[str] | None,
    provenance_block: Sequence[str] = (),
    clones_block: Sequence[str] = (),
) -> _Composed:
    """With a `pointer`, the map file under `MAP_HEADER` with its blocks in this order, the team
    map, the overview, `provenance_block` and `clones_block`, the last one taken out when it has no
    line, and `AGENTS.md` with the pointer
    in the team map's place and the overview's block taken out. With none, the old layout: the
    team map and the overview in `AGENTS.md`, the table where the pointer stood when it holds
    one, and no provenance block. Every other byte is kept."""
    root = prepared.workspace
    blocks = ((workspace.TEAM_MAP, team), (workspace.OVERVIEW, overview))
    if pointer is None:
        return _Composed(
            workspace.placed_blocks(root, prepared.agents, blocks, HEADER), None
        )
    in_map_file = (*blocks, (workspace.PROVENANCE, provenance_block))
    if clones_block:
        in_map_file = (*in_map_file, (workspace.CLONES, clones_block))
    gone = () if clones_block else (workspace.CLONES,)
    return _Composed(
        workspace.placed_blocks(
            root,
            prepared.agents,
            ((workspace.TEAM_MAP, pointer),),
            HEADER,
            remove=(workspace.OVERVIEW,),
        ),
        workspace.placed_blocks(root, prepared.map_file, in_map_file, MAP_HEADER, gone),
    )


def _fill_only(
    prepared: _Prepared, indexes: Sequence[RepositoryIndex]
) -> set[str] | None:
    """The services whose filled cells a run that writes the provenance block leaves as they
    are: every service in the move (None: the table was found in `AGENTS.md`, the first move,
    its finish, or a move begun again after a way back stopped halfway), else each service whose
    index lists something the run could not read; none when no service does."""
    if prepared.found.old_table is not None:
        return None
    return {index.repository.name for index in indexes if index.unread}


def _provenance_block(
    merged: Merge,
    indexes: Sequence[RepositoryIndex],
    kept: Mapping[str, provenance.Entry] | None = None,
) -> list[str]:
    """The provenance block, written whole: an entry for each service the merge gives the kit's
    values of, which is each indexed repository, by the first row of its Service, with those
    values and the stamp of this run's walk; and each entry of `kept` as the block held it,
    values and stamp: a held service's, and a row's whose folder this workspace lacks. A name
    comes from the indexed repository, whose folder name a cell can hold, or from the block,
    never from a row's text."""
    kept = {} if kept is None else kept
    stamps = {index.repository.name: index.stamp for index in indexes}
    entries = [*kept.values()]
    entries += [
        provenance.Entry(
            name,
            values,
            {
                record.path: provenance.StampedFile(record.digest)
                for record in stamps[name]
                if record.kind == FILE_RECORD
            },
            tuple(
                record.path for record in stamps[name] if record.kind == UNREAD_RECORD
            ),
        )
        for name, values in merged.kit_values.items()
        if name not in kept
    ]
    return provenance.compose(entries)


# --- several writers: hold, accept, keep, name -------------------------------------------------

# The sections of a run that a team map with several writers needs, each printed only when it
# lists something.
HELD = "held, your clone differs from the last write's"
KEPT_WITHOUT_FOLDER = "kept without a folder"
NOT_IN_MAP_SECTION = "git folders with no row"
# The line naming such a folder, and the dry run's last lines, one per file it composes.
NOT_IN_MAP = "not in the team map"
NOTHING_HELD = "nothing is held for"
NO_CHANGE, CHANGES = "no change", "changes"
# How a held service's stamp differs from its recorded one, file by file, beside
# `provenance.Change`'s three.
UNREAD_NOW, READ_NOW = "unread now", "read now"


@dataclass(frozen=True)
class _Hold:
    """A service whose clone's stamp differs from the entry the last write recorded, and that
    the writer did not name with `--accept`: its row and its entry are kept byte for byte, and
    what accepting it would change is only listed. `files` holds each file whose record differs,
    by escaped path, with how it differs; the rest is what the merge would have done, `filled`
    the cells it changes that no rewrite, removal or append records (an empty cell a source
    would now fill)."""

    service: str
    files: tuple[tuple[str, str], ...]
    rewrites: tuple[Rewrite, ...]
    removals: tuple[Removal, ...]
    appends: tuple[Append, ...]
    differences: tuple[Difference, ...]
    filled: tuple[_Filled, ...] = ()


@dataclass(frozen=True)
class _Filled:
    """A cell of a held service that accepting it would change and that no rewrite, removal or
    append records, as an empty cell a source would now fill: its column, the cell as the map
    holds it, the cell after the merge, and each value of the column read, with the file and
    line it was read from (none when no value of the column was read)."""

    column: str
    old: str
    new: str
    at: tuple[Found, ...] = ()


def _stamp_changes(
    recorded: provenance.Entry, index: RepositoryIndex
) -> tuple[tuple[str, str], ...]:
    """The files whose records differ between the entry the last write recorded and this run's
    stamp of the same service, by escaped path: gone, appeared, edited (a digest that differs),
    and a path read by one and not by the other. A path this run could not read, or below a
    folder it could not list, is unread now and nothing else: what it holds is not known. None
    when the stamps are equal."""
    now = {
        record.path: record.digest
        for record in index.stamp
        if record.kind == FILE_RECORD
    }
    unread_now = {record.path for record in index.stamp if record.kind == UNREAD_RECORD}
    then = {path: stamped.digest for path, stamped in recorded.files.items()}
    changes = [(path, provenance.Change.GONE.value) for path in then if path not in now]
    changes += [
        (path, provenance.Change.APPEARED.value) for path in now if path not in then
    ]
    changes += [
        (path, provenance.Change.EDITED.value)
        for path in now
        if path in then and now[path] != then[path]
    ]
    changes += [
        (path, UNREAD_NOW if path in unread_now else READ_NOW)
        for path in unread_now ^ set(recorded.unread)
    ]
    return tuple(
        sorted(
            (path, change)
            for path, change in changes
            if change == UNREAD_NOW or not _waits(path, unread_now)
        )
    )


def _differing(
    prepared: _Prepared, indexes: Sequence[RepositoryIndex]
) -> dict[str, tuple[tuple[str, str], ...]]:
    """Per service that has a row and a recorded entry and whose clone's stamp differs from
    that entry, the files whose records differ (`_stamp_changes`). A provenance block written
    before release 1.3.0's format (the parts digests) differs for every service, which each
    write then holds until it is accepted once: a known limit no released map meets."""
    rows = {row.service for row in prepared.rows}
    differing: dict[str, tuple[tuple[str, str], ...]] = {}
    for index in indexes:
        name = index.repository.name
        entry = prepared.recorded.get(name)
        if entry is None or name not in rows:
            continue
        files = _stamp_changes(entry, index)
        if files:
            differing[name] = files
    return differing


def _filled(
    service: str,
    kept: MapRow,
    merged_row: MapRow,
    merged: Merge,
    index: RepositoryIndex,
) -> tuple[_Filled, ...]:
    """The cells of `service` that the merge changes (`merged_row` against `kept`, the row the
    map holds) and that no rewrite, removal or append of `merged` records: an empty cell a
    source would now fill. The merge fills one without a record, so a hold that listed the
    records alone would say no value differs and `--accept` would then change the cell."""
    recorded = {
        item.column
        for item in (*merged.rewrites, *merged.removals)
        if item.service == service
    }
    if any(item.service == service for item in merged.appends):
        recorded.add(PRODUCES)
    filled: list[_Filled] = []
    for column in merged.columns:
        old, new = kept.cells.get(column, ""), merged_row.cells.get(column, "")
        if old == new or column in recorded:
            continue
        filled.append(_Filled(column, old, new, tuple(index.values(column))))
    return tuple(filled)


def _held(
    prepared: _Prepared,
    merged: Merge,
    indexes: Sequence[RepositoryIndex],
    differing: Mapping[str, tuple[tuple[str, str], ...]],
    accept: Collection[str],
) -> tuple[Merge, dict[str, _Hold]]:
    """The merge with every service of `differing` held that `accept` does not name; and the
    holds. A held service's first row is put back as the map holds it (`_appended`: a column
    this release adds gets `-`), its kit values are the recorded ones, and its rewrites,
    removals, appends and differences move into its hold, to be listed, with every other cell
    the merge changed (`_filled`). A service whose stamps are equal is merged as `merge` merged
    it, so a hand edit of a cell still takes over a value. The flag names a service, never a
    column: the stamp is per service."""
    held = [name for name in differing if name not in accept]
    if not held:
        return merged, {}
    by_name = {index.repository.name: index for index in indexes}
    merged_rows: dict[str, MapRow] = {}
    for row in merged.rows:
        merged_rows.setdefault(row.service, row)
    kept_rows: dict[str, MapRow] = {}
    for row in prepared.rows:
        if row.service in held and row.service not in kept_rows:
            cells = _cells_of(row)
            kept_rows[row.service] = MapRow(
                cells, _appended(row, cells, merged.columns)
            )
    holds = {
        name: _Hold(
            name,
            differing[name],
            tuple(item for item in merged.rewrites if item.service == name),
            tuple(item for item in merged.removals if item.service == name),
            tuple(item for item in merged.appends if item.service == name),
            tuple(item for item in merged.differences if item.service == name),
            _filled(name, kept_rows[name], merged_rows[name], merged, by_name[name]),
        )
        for name in held
    }
    rows: list[MapRow] = []
    put_back: set[str] = set()
    for row in merged.rows:
        if row.service in holds and row.service not in put_back:
            put_back.add(row.service)
            rows.append(kept_rows[row.service])
        else:
            rows.append(row)
    kit_values = dict(merged.kit_values)
    kit_values.update({name: prepared.recorded[name].values for name in holds})
    return (
        replace(
            merged,
            rows=tuple(rows),
            differences=tuple(
                item for item in merged.differences if item.service not in holds
            ),
            rewrites=tuple(
                item for item in merged.rewrites if item.service not in holds
            ),
            removals=tuple(
                item for item in merged.removals if item.service not in holds
            ),
            appends=tuple(item for item in merged.appends if item.service not in holds),
            kit_values=kit_values,
        ),
        holds,
    )


def _kept_entries(
    prepared: _Prepared, merged: Merge, holds: Mapping[str, _Hold]
) -> dict[str, provenance.Entry]:
    """The recorded entries a write keeps as they stand: each held service's, and each of a row
    whose folder this workspace lacks. An entry goes only when its row is deleted."""
    names = [*holds, *merged.without_folder]
    return {
        name: prepared.recorded[name]
        for name in dict.fromkeys(names)
        if name in prepared.recorded
    }


# --- what a clone needs, and the folders left out ----------------------------------------------

LEFT_OUT = "left out by name"


@dataclass(frozen=True)
class LeaveOut:
    """What `--leave-out` names, each as `<service>/<folder>`, with the reason and the person."""

    names: tuple[str, ...] = ()
    why: str = ""
    who: str = ""


def _named_folders(
    prepared: _Prepared, names: Iterable[str]
) -> dict[str, tuple[str, str]]:
    """Each of `names` as its service, the longest name that fits, and its escaped path in it. Stops
    at a name that is no path of a folder below a service."""
    services = sorted(
        (repository.name for repository in prepared.scan.repositories),
        key=len,
        reverse=True,
    )
    found: dict[str, tuple[str, str]] = {}
    for name in names:
        service = next((x for x in services if name.startswith(f"{x}/")), None)
        path = "" if service is None else name[len(service) + 1 :].rstrip("/")
        if service is None or any(x in ("", ".", "..") for x in path.split("/")):
            raise _Stop(
                f"{_flag('--leave-out', name)}: it names no folder of a service: write the "
                "service's folder, a slash and the path of the folder in it, with slashes"
            )
        found[name] = service, provenance.escape(path)
    return found


def _with_left_out(
    prepared: _Prepared, named: Mapping[str, tuple[str, str]], leave_out: LeaveOut
) -> _Prepared:
    """`prepared` with a record of today for each folder `named`, in place of an older one of it, and
    with what the recorded entries say of a folder left out taken away."""
    clones = dict(prepared.clones)
    today = date.today().isoformat()
    for service, path in named.values():
        clone = clones.get(service, clone_facts.Clone())
        others = [item for item in clone.left_out if item.path != path]
        item = clone_facts.LeftOut(path, today, leave_out.who, leave_out.why)
        clones[service] = replace(clone, left_out=(*others, item))
    recorded = {
        name: clone_facts.without_unread(entry, _left_out_of(clones, name))
        for name, entry in prepared.recorded.items()
    }
    return replace(prepared, clones=clones, recorded=recorded)


def _nothing_to_leave_out(
    named: Mapping[str, tuple[str, str]], indexes: Sequence[RepositoryIndex]
) -> str | None:
    """The stop for a name that is not itself a folder this run could not list, so that nobody leaves
    out what can be read, nor a folder that closes later below the one that was named."""
    met = {index.repository.name: index.left_out for index in indexes}
    for name, (service, path) in named.items():
        if path not in met.get(service, ()):
            return (
                f"{_flag('--leave-out', name)}: this run met no such folder that it could not list, "
                "so there is nothing to leave out; name each folder under `could not read` by its "
                "own path"
            )
    return None


def _longest_path(repository: workspace.Repository) -> int | None:
    """The length of the longest path on the shared branch of `repository`, as Windows counts it; None
    for a monorepo's service folder, which nobody clones alone, and for a branch not known here."""
    if repository.top is not None:
        return None
    branch = shared_branch.read(repository.path, Path(repository.name))
    if not isinstance(branch, shared_branch.Branch):
        return None
    return max(map(clone_facts.characters, branch.files), default=None)


def _clones(
    prepared: _Prepared,
    services: Iterable[str],
    indexes: Sequence[RepositoryIndex],
    holds: Collection[str],
    accept: Collection[str],
) -> dict[str, clone_facts.Clone]:
    """The clones block's records after this run, for the services of the map: the length measured
    now where it is greater than the recorded one, or where the run accepts the service. Else a member
    who fetched last week would write a smaller number than the team's. A held service, and one where
    nothing was measured, keep what is recorded."""
    measured = {
        index.repository.name: _longest_path(index.repository)
        for index in indexes
        if index.repository.name not in holds
    }
    clones: dict[str, clone_facts.Clone] = {}
    for name in services:
        clone = prepared.clones.get(name, clone_facts.Clone())
        longest = measured.get(name)
        if longest is not None and (name in accept or longest > (clone.longest or 0)):
            clone = replace(clone, longest=longest)
        clones[name] = clone
    return clones


def _smaller(
    before: Mapping[str, clone_facts.Clone], after: Mapping[str, clone_facts.Clone]
) -> dict[str, str]:
    """A line with both figures for each service whose recorded length this run makes smaller."""
    return {
        name: f"{name}: longest path {old} to {new}"
        for name, clone in after.items()
        if (new := clone.longest) is not None
        and (old := before.get(name, clone_facts.Clone()).longest) is not None
        and new < old
    }


def _here(index: RepositoryIndex, path: str) -> str:
    """What this computer found at the escaped `path`, a folder left out. Another one can find
    something else, and what the map holds of the folder comes from whichever could read it."""
    here = index.repository.path / provenance.unescape(path).decode("utf-8", "replace")
    closed = any(here.is_relative_to(problem.path) for problem in index.unread)
    if closed or _waits(path, index.left_out):
        return "could not be listed here"
    if not os.path.isdir(here):
        return "not in this clone"
    return "read here as any other folder"


def _left_out_lines(
    clones: Mapping[str, clone_facts.Clone], indexes: Sequence[RepositoryIndex]
) -> list[str]:
    met = {index.repository.name: index for index in indexes}
    lines: list[str] = []
    for name, clone in clones.items():
        for item in clone.left_out:
            state = "the service is not cloned here"
            if name in met:
                state = _here(met[name], item.path)
            path = provenance.unescape(item.path).decode("utf-8", "replace")
            lines.append(
                f"{name}/{path}: {state}; {item.who} accepted it on {item.day}: {item.why}"
            )
    return lines


def _way_to_leave_out(indexes: Sequence[RepositoryIndex]) -> list[str]:
    """The way out for a folder that the walk could not list, shown for the first one."""
    for index in indexes:
        root = index.repository.path
        for problem in index.unread:
            try:
                if problem.path == root or not workspace.is_folder(problem.path):
                    continue
            except CouldNotMeasure:
                # Below a folder that can be listed and not entered, or a link to itself.
                continue
            path = provenance.unescape(_stamp_path(root, problem.path)).decode(
                "utf-8", "replace"
            )
            name = f"{index.repository.name}/{path}"
            if SHELL_READS_RE.search(name) or not name.isascii():
                continue
            return [
                "a folder that holds nothing for the map, such as old test output, can be left out "
                f'on the team lead\'s yes: {_flag("--leave-out", name)} --because "<why>" '
                '--accepted-by "<name>"'
            ]
    return []


def _changed_file(service: str, path: str, change: str) -> str:
    name = provenance.unescape(path).decode("utf-8", "replace")
    return f"{service}/{name} ({change})"


# Who may accept a held service. The lookup comes first, since only it knows whether the shared branch
# matches the map. The rule names a clone that checks out a part of the files, which git calls clean.
WHO_MAY_ACCEPT = (
    "first run the kit's `team-map` with {flag}, and take the steps it names: when it says that "
    "only your clone differs, and your whole team merges into the branch it names, accept nothing. "
    "In every other case accept only if your clone stands on the branch your whole team merges "
    "into, pulled, checked out whole, with no commit of your own, and `git status --ignored` there "
    "shows neither a file named above nor a folder that holds one; else accept nothing."
)
IN_A_MONOREPO = (
    "in a monorepo the map goes to the team on your branch, with the change. Accepting takes every "
    "file named above, so accept only when each of them is as your branch brings it or as the "
    "branch your whole team merges into has it, and none is a file git ignores in your clone; else "
    "set the other edits and files aside first."
)
# In a clone with no remote every commit is the member's own and nothing can be pulled, so the rule
# above would let nobody accept. Where the map holds a Clone URL the team shares the service, and
# this clone is not the one to accept from. A map without one, such as each map of release 1.4.0,
# does not say whether the team shares it, so the text asks that first.
WITH_NO_REMOTE = (
    "its `.git/config` names no remote, so this clone has no shared branch to compare or pull: if "
    "your team shares this service, accept nothing here; else look at the files named above. "
    "Accepting takes them all, so accept only when the map is to say what each of them holds, and "
    "none is a file in your clone that git ignores or does not track."
)
KEEPS_ITS_FORM = (
    'a document that must keep its form: "What the indexer reads" in kit-setup\'s '
    "references/workspace-mode.md says what a write would do for every member"
)


def _names_no_remote(repository: Path) -> bool:
    """Whether the `.git/config` of `repository`, read in process, names no remote; not when it cannot
    be read, as where `.git` is a worktree's file."""
    try:
        return not team_project.repository_remotes(repository)
    except CouldNotMeasure:
        return False


def _held_lines(
    holds: Mapping[str, _Hold],
    root: Path,
    folders: Collection[str],
    alone: Collection[str],
) -> list[str]:
    """Per held service: why it is held, with each file whose record differs and, unless each of
    them only cannot be read now, the clone-state sentence; each value accepting it would change,
    with the file and line read; and the flag that applies it, for a name no shell reads
    (`SHELL_READS_RE`). The writer runs no git in a service, so only the lookup knows whether the
    shared branch matches the map: the line sends the reader there first. Whatever the lookup says,
    only a clone that holds the branch the team merges into, as the team has it, may change the
    team's values, and the lookup cannot tell which branch that is: it compares the remote's
    default one. So the line gives one text for every case (`WHO_MAY_ACCEPT`), but for a service
    among `folders`, those of a monorepo, whose map travels with the change (`IN_A_MONOREPO`), and
    for one among `alone`, those with no remote and no Clone URL in the map (`WITH_NO_REMOTE`)."""
    lines: list[str] = []
    for name, hold in holds.items():
        files = ", ".join(
            _changed_file(name, path, change) for path, change in hold.files
        )
        unread = [item for item in hold.files if item[1] == UNREAD_NOW]
        # A file that cannot be read says nothing about the clone's commit or its edits.
        only_unread = bool(unread) and len(unread) == len(hold.files)
        state = "" if only_unread else f"{provenance.clone_state(name)}; "
        lines.append(
            f"{name}: your clone differs from the last write's: {files}; "
            f"{state}its row and recorded values are kept"
        )
        lines += [
            f"{name}: {item.column} {item.old} -> {item.new} not applied; "
            f"{_where(item.at.path, item.at.line, root)} reads {item.new}"
            for item in hold.rewrites
        ]
        lines += [
            f"{name}: {item.column} {item.value} not removed, though no source in your "
            "clone declares it"
            for item in hold.removals
        ]
        lines += [
            f"{name}: {PRODUCES} {item.interface} not added; "
            f"{_where(item.at.path, item.at.line, root)} reads it"
            for item in hold.appends
        ]
        lines += [
            f"{name}: {item.column} kept as {item.kept}; "
            f"{_where(item.at.path, item.at.line, root)} reads {item.read}"
            for item in hold.differences
        ]
        lines += [_filled_line(name, item, root) for item in hold.filled]
        if unread:
            named = ", ".join(_changed_file(name, *item) for item in unread)
            lines.append(
                f"{name}: {named}: make it readable, `could not read` above says why it is "
                f"not, then run again; accept nothing before. For {KEEPS_ITS_FORM}"
            )
            continue
        changes = (
            hold.rewrites,
            hold.removals,
            hold.appends,
            hold.differences,
            hold.filled,
        )
        if not any(changes):
            lines.append(f"{name}: no value differs; only the stamp would change")
        if SHELL_READS_RE.search(name):
            lines.append(f"{name}: {SHELL_READS}")
            continue
        if name in folders:
            who = IN_A_MONOREPO
        elif name in alone:
            who = WITH_NO_REMOTE
        else:
            who = WHO_MAY_ACCEPT.format(flag=_flag("--service", name))
        lines.append(
            f"{name}: {who} To apply this and record your clone's stamp, write again with "
            f"{_flag('--accept', name)}"
        )
    return lines


def _filled_line(service: str, item: _Filled, root: Path) -> str:
    """The line of a held cell a source would now fill: each file and line read, with the value
    read there, so a cell filled from several files never cites one file for the whole cell."""
    said = f"{service}: {item.column} {item.old} -> {item.new} not applied"
    read = "; ".join(
        f"{_where(found.path, found.line, root)} reads {found.value}"
        for found in item.at
    )
    return f"{said}; {read}" if read else said


# A character that some shell reads inside double quotes, and why no flag to paste is then
# printed: `$`, a backtick, a double quote and a backslash, `!` in bash and zsh, `%` in cmd. No
# one escape holds in all of them: PowerShell runs `$(...)` after a backslash.
SHELL_READS_RE = re.compile(r'["$`\\!%]')
SHELL_READS = (
    "its name holds a character that a shell reads inside double quotes, so no flag to paste is "
    "printed; rename the folder, but look first for a Compose file in it that sets no project "
    "name: its data volume hangs on the old folder name (the steps: moving-a-repository.md of "
    "kit-setup)"
)


def _flag(option: str, name: str) -> str:
    """`option` and `name` as the kit prints a value in a command, in double quotes, so a name
    with a space runs as printed; a backslash, a double quote, `$` and a backtick, which a
    shell reads inside double quotes, are escaped."""
    escaped = "".join(f"\\{char}" if char in '\\"$`' else char for char in name)
    return f'{option} "{escaped}"'


def _kept_lines(prepared: _Prepared, merged: Merge) -> list[str]:
    """Per row whose folder this workspace lacks and whose entry the block records: that its
    row, its recorded values and its stamp are kept."""
    lines: list[str] = []
    for name in dict.fromkeys(merged.without_folder):
        entry = prepared.recorded.get(name)
        if entry is None:
            continue
        count = sum(len(values) for values in entry.values.values())
        lines.append(
            f"{name}: no {name} folder in this workspace; its row and its {count} recorded "
            f"{'value' if count == 1 else 'values'} and stamp are kept; clone it to check "
            "them"
        )
    return lines


def _not_in_map(strays: Sequence[str]) -> list[str]:
    """Per folder with no row: the flag that gives it one, or why none is printed: a name no
    table cell can hold gets no row by any flag, and one a shell reads is not one to paste."""
    lines: list[str] = []
    for name in strays:
        if not _cell_safe(name):
            what = (
                "its folder name cannot be written into a table cell, so it can get no row; "
                "rename the folder, but look first for a Compose file in it that sets no project "
                "name: its data volume hangs on the old folder name (the steps: "
                "moving-a-repository.md of kit-setup)"
            )
        elif SHELL_READS_RE.search(name):
            what = SHELL_READS
        else:
            what = "it gets a row only when a write names it: " + _flag("--add", name)
        lines.append(f"{NOT_IN_MAP}: {name}: {what}")
    return lines


def _no_service(name: str) -> str:
    """The stop for an `--accept` that names no service of the team map (nor one `--add` gives
    a row in this run): it could only be a typo, and the service meant would stay held."""
    return (
        f"{_flag('--accept', name)}: the team map has no service {name}, so nothing of it can "
        "be held; check the name"
    )


def _nothing_held(names: Sequence[str]) -> list[str]:
    """A line per service `--accept` names that this run holds nothing of: its stamp is the one
    recorded, or it has no entry or no folder to compare. The run goes on."""
    return [
        f"{_flag('--accept', name)}: {NOTHING_HELD} {name}, so the flag changes nothing; the "
        "run goes on"
        for name in names
    ]


def _no_folder(name: str) -> str:
    """The stop for an `--add` that names no service folder of the team project."""
    return (
        f"{_flag('--add', name)}: the team project has no folder {name} that is a service "
        "repository (a git repository directly inside it, not the specs repository, or in a "
        "monorepo a service folder its declarations or its list name); check the name"
    )


def _bytes_now(root: Path, path: Path) -> bytes | None:
    """The bytes of the file at `path` through the guard, None when there is none or it cannot
    be read: the run has already read it, so such a file only says that it changes."""
    try:
        return _current(root, path)
    except CouldNotMeasure:
        return None


def _unchanged(prepared: _Prepared, composed: _Composed) -> list[str]:
    """The dry run's last lines: one per file the run composes, the parent `CLAUDE.md`'s, the
    map file's and `AGENTS.md`'s, saying whether a write would change its bytes. A map file the
    way back would remove changes."""
    root = prepared.workspace
    pairs: list[tuple[Path, bytes | None]] = []
    if composed.claude is not None:
        pairs.append((root / CLAUDE_FILE, composed.claude))
    if composed.map_file is not None or prepared.found.map_file is not None:
        pairs.append((prepared.map_file, composed.map_file))
    pairs.append((prepared.agents, composed.agents))
    return [
        f"{shown(path, root)}: "
        f"{NO_CHANGE if data is not None and _bytes_now(root, path) == data else CHANGES}"
        for path, data in pairs
    ]


@link_text.one_run()
def run(
    workspace_folder: Path,
    tracked_location: Path | None = None,
    write: bool = False,
    in_agents_md: bool = False,
    accept: Collection[str] = (),
    add: Collection[str] = (),
    rules_draft: Path | None = None,
    leave_out: LeaveOut | None = None,
) -> Report:
    """Index the workspace, merge into the team map, and with `write` put the table, the
    overview and the provenance block into the tracked location's map file and the pointer into
    its `AGENTS.md`. The map file's provenance block is read first, and its `kit` records are
    the values the merge takes as the kit's; a block it cannot read stops the run and the dry
    run alike. The merge is fill-only for every service in the move, and for each service with
    something the run could not read. Once a team map exists, outside the move of an old-layout
    table and the old layout, only a folder with a row or one `add` names is indexed; every
    other is listed as not in the team map, and an `add` that names no service folder stops the
    run, nothing written. A service whose clone's stamp differs from its recorded entry is held
    (`_held`) unless `accept` names it, and a row with no folder keeps its entry; an `accept`
    that names no service of the map (nor one `add` gives a row) stops the run, nothing
    written, and one that names a service with nothing held gets a line saying so. The dry run
    prints the block it would write after the overview, and ends with one line per file saying
    whether a write would change it; a write prints no block and no digest. With
    `in_agents_md`, the old layout: the team map and the overview in `AGENTS.md`, no block's
    records read, and none written, the merge fill-only for every service and no `kit values
    changed` section, nothing held, no team block and a line saying so, and with `write` a map
    file removed once `AGENTS.md` is written (the way back) and the team block an earlier write
    left in `CLAUDE.md` taken out. With `rules_draft`, a file with rules a lead may add, a dry
    run also says whether the team block fits its limit with them (`_draft_lines`). Every run whose tracked location is usable prints the release
    lines, a stopped one too. Every path must be absolute."""
    try:
        located = _located(
            workspace_folder, tracked_location, in_agents_md, rules_draft
        )
    except CouldNotMeasure as problem:
        return _stopped(problem.render(Path(os.path.normpath(workspace_folder))))
    except _Stop as stop:
        return _stopped(f"could not measure: {stop}")
    # The team's release against the installed kit's, as team-project status prints it:
    # report-only, so it never changes the exit code, and printed by a run that stops too.
    release = team_project.release_check(located.tracked).lines
    leave_out = leave_out or LeaveOut()
    try:
        prepared = _prepare(located, in_agents_md)
        named = _named_folders(prepared, leave_out.names)
        prepared = _with_left_out(prepared, named, leave_out)
    except CouldNotMeasure as problem:
        return _stopped(problem.render(located.workspace), release=release)
    except _Stop as stop:
        return _stopped(f"could not measure: {stop}", release=release)
    root = prepared.workspace
    folders = {repository.name for repository in prepared.scan.repositories}
    missing = next((name for name in add if name not in folders), None)
    if missing is not None:
        return _stopped(f"could not measure: {_no_folder(missing)}", release=release)
    in_map = {row.service for row in prepared.rows} | set(add)
    unknown = next((name for name in accept if name not in in_map), None)
    if unknown is not None:
        return _stopped(f"could not measure: {_no_service(unknown)}", release=release)
    indexes, unread, strays = _indexed(prepared, add, in_agents_md)
    nothing = _nothing_to_leave_out(named, indexes)
    if nothing is not None:
        return _stopped(f"could not measure: {nothing}", release=release)
    columns = with_kit_columns(prepared.columns)
    if in_agents_md:
        merged = merge(prepared.rows, indexes, columns)
    else:
        merged = merge(
            prepared.rows,
            indexes,
            columns,
            recorded={name: entry.values for name, entry in prepared.recorded.items()},
            fill_only=_fill_only(prepared, indexes),
        )
    holds: dict[str, _Hold] = {}
    # The old layout records no stamp, so nothing differs there and nothing is held.
    differing = {} if in_agents_md else _differing(prepared, indexes)
    nothing_held = [name for name in dict.fromkeys(accept) if name not in differing]
    if not in_agents_md:
        merged, holds = _held(prepared, merged, indexes, differing, accept)
        held = next((row.service for row in merged.rows if "|" in row.service), None)
        if held is not None:
            return _stopped(
                f"could not measure: {_held_pipe(prepared, held)}", release=release
            )
    try:
        # The old layout writes no team block and no `Team kit:` line, so it reads no value of
        # the team kit file and is never stopped by one.
        kit = None if in_agents_md else measured_team_kit(prepared.tracked)
    except CouldNotMeasure as problem:
        return _stopped(problem.render(root), release=release)
    kit_line = None if kit is None else team_kit_line(kit)
    location = spec_location(root, prepared.tracked)
    services = [row.service for row in merged.rows]
    team = team_map_block(merged.rows, location, merged.columns)
    overview = overview_block(merged.rows)
    pointer = None
    block: list[str] = []
    clones: dict[str, clone_facts.Clone] = {}
    if not in_agents_md:
        clones = _clones(prepared, services, indexes, holds, accept)
        pointer = pointer_block(
            location, map_location(root, prepared.tracked), services, kit_line
        )
        block = _provenance_block(
            merged, indexes, _kept_entries(prepared, merged, holds)
        )
    try:
        clones_block = clone_facts.compose(clones)
        composed = _composed(prepared, team, overview, pointer, block, clones_block)
        composed = _with_claude(prepared, composed, services, kit)
    except CouldNotMeasure as problem:
        return _stopped(problem.render(root), release=release)
    unread = [problem for index in indexes for problem in index.unread] + unread
    lines = [*team, "", *overview, ""]
    if block and not write:
        # The dry run's would-be block, the one output that holds digests.
        lines += [*block, ""]
        if clones_block:
            lines += [*clones_block, ""]
    if pointer is not None:
        lines += [*pointer, ""]
    if not write and not in_agents_md:
        lines += _claude_change(prepared, composed)
    lines += _section("values read", _values_read(indexes, root))
    if not in_agents_md:
        lines += _section(KIT_VALUES_CHANGED, _kit_changes(merged, root))
    lines += _section("listed for the team", _listings(indexes, merged, root))
    lines += _section("could not read", [problem.render(root) for problem in unread])
    if not in_agents_md:
        lines += _way_to_leave_out(indexes)
        left_out = _left_out_lines(clones, indexes)
        if left_out:
            lines += _section(LEFT_OUT, left_out)
    # The sections of several writers stand after these, so `listed for the team` keeps its
    # place right after `kit values changed`, where every reader of the run looks for it.
    if holds:
        repositories = prepared.scan.repositories
        folders = {found.name for found in repositories if found.top is not None}
        alone = {
            found.name
            for found in repositories
            if found.name in holds and _names_no_remote(found.path)
        } - _shared_by_address(prepared.rows)
        lines += _section(HELD, _held_lines(holds, root, folders, alone))
    smaller = _smaller(prepared.clones, clones)
    lines += smaller.values()
    lines += _nothing_held([name for name in nothing_held if name not in smaller])
    kept = _kept_lines(prepared, merged)
    if kept:
        lines += _section(KEPT_WITHOUT_FOLDER, kept)
    if strays:
        lines += _section(NOT_IN_MAP_SECTION, _not_in_map(strays))
    if prepared.scan.links_skipped:
        # A link that stays inside the workspace: its target is indexed on its own.
        lines += _section("child links not entered", list(prepared.scan.links_skipped))
    if prepared.scan.service_folders is not None:
        lines += _section(SERVICE_FOLDERS, list(prepared.scan.service_folders))
    # In a monorepo the services are the folders its list or declarations name, wherever a
    # repository, such as a submodule, sits.
    nested = nested_repositories(root) if prepared.scan.service_folders is None else []
    if nested:
        lines += _section("nested repositories", nested)
    added = _release_adds(prepared, composed, kit_line)
    if not write and kit is not None:
        added += _kit_texts(prepared)
    offered = team_setup.Offers()
    if not write and kit is not None and prepared.found.block is not None:
        offered = team_setup.offers(prepared.tracked, root, kit)
    if added or offered.lines:
        lines += _section(RELEASE_ADDS, [*added, *offered.lines])
    if offered.page:
        lines += _section(KIT_PAGE, offered.page)
    draft_fits = True
    if rules_draft is not None and kit is not None:
        try:
            said, draft_fits = _draft_lines(prepared, services, kit, rules_draft)
        except CouldNotMeasure as problem:
            return _stopped(problem.render(root), release=release)
        lines += said
    lines += _warnings(prepared, composed)
    lines += release
    lines += _surface(indexes, not in_agents_md)
    if in_agents_md:
        # The old layout's `CLAUDE.md`, said beside its proposal: no team block, and the diff
        # of taking out the one an earlier write left, when there is one.
        lines.append(_old_layout(prepared, composed))
        if not write:
            lines += _claude_change(prepared, composed)
    over = composed.team_block_over
    refused = write and (len(composed.agents) >= SIZE_LIMIT or over is not None)
    if not write:
        lines += _proposed(prepared, composed)
        lines += _unchanged(prepared, composed)
    elif refused:
        lines += _refused(prepared, composed)
    else:
        done, problem = _written(prepared, composed)
        if problem is not None:
            return _stopped(problem.render(root), done, release)
        lines += done
    code = 2 if unread or refused or over is not None or not draft_fits else 0
    return Report(tuple(_printable(line) for line in lines), code)


# The dry run's section naming what this release adds to a team project: the Clone URL column,
# the team block, the `Team kit:` line and the team kit file, and what `team_setup.offers` says of
# the places for its tasks and docs.
RELEASE_ADDS = "this release adds"
# The section with the kit's contribution page, shown to a team that has one of its own.
KIT_PAGE = "the kit's CONTRIBUTING.md"


def _indexed(
    prepared: _Prepared, add: Collection[str], in_agents_md: bool
) -> tuple[list[RepositoryIndex], list[CouldNotMeasure], list[str]]:
    """The run's indexes, the folders it could not index, and the folders it leaves out. The
    first write (no team map yet), the move of a table found in `AGENTS.md`, and every run in
    the old layout (`in_agents_md`, the way back included) index every child repository, as
    before. Once a team map exists every other run indexes only a folder that has a row or that
    `add` names: a git folder the team map has no row for (a member's own clone, say) is left
    out and listed, so no member's checkout adds a service the team never named."""
    root = prepared.workspace
    taken = _entries(root)
    every_child = (
        in_agents_md
        or prepared.found.block is None
        or prepared.found.old_table is not None
    )
    in_map = {row.service for row in prepared.rows}
    indexes: list[RepositoryIndex] = []
    unread: list[CouldNotMeasure] = []
    strays: list[str] = []
    for repository in prepared.scan.repositories:
        name = repository.name
        if not (every_child or name in in_map or name in add):
            strays.append(name)
        elif _cell_safe(name):
            left_out = _left_out_of(prepared.clones, name)
            index = index_repository(root, repository, not in_agents_md, left_out)
            # A monorepo's service folder is cloned with the repository: its cell stays `-`.
            monorepo = repository.top is not None
            indexes.append(index if monorepo else with_clone_url(index, taken))
        else:
            what = "its folder name cannot be written into a table cell; it gets no row"
            unread.append(CouldNotMeasure(repository.path, None, what))
    return indexes, unread, strays


def _entries(folder: Path) -> tuple[str, ...]:
    """The names in the folder the services sit in, for the folder-name check of a clone URL;
    the scan of the services has listed it already, so a refusal here reads as none."""
    try:
        return tuple(os.listdir(folder))
    except OSError:
        return ()


def _with_claude(
    prepared: _Prepared,
    composed: _Composed,
    services: Sequence[str],
    kit: team_project.TeamKit | None,
) -> _Composed:
    """`composed` with the parent `CLAUDE.md`'s change: the team block of `services` and `kit`
    in place, below the import of the rules in a file the write creates
    (`placed_team_block`; an existing file's imports stay as they are); or, in the old layout
    (`kit` None), the team block an earlier write left there taken out, and no change when it
    holds none. A `CLAUDE.md` that is a link (a symlink, a junction or a hard link), as one to
    `AGENTS.md` is, or that `AGENTS.md` is a link to (`_link_in_the_way`), is never written: a
    write would land in the other file, or be undone by it, so the run goes on without it. In the old
    layout such a file is read through the guard only to say whether it still holds a team
    block, which stays (`linked_block`); one the guard refuses or that cannot be read never
    stops the run. Could not measure as `composed_team_block`, `placed_team_block` and
    `taken_out_team_block` are."""
    root = prepared.workspace
    path = root / CLAUDE_FILE
    if _link_in_the_way(path, prepared.tracked) is not None:
        if kit is None and _holds_block(
            path, _bytes_now(root, path), scaffold.TEAM_BLOCK
        ):
            return replace(composed, linked_block=True)
        return composed
    if kit is None:
        taken = taken_out_team_block(root, path)
        if taken is None:
            return composed
        before, after = taken
        return replace(
            composed, claude=after, claude_before=before, team_block_removed=True
        )
    block = composed_team_block(root, prepared.tracked, services, kit)
    before, after = placed_team_block(
        root, block.lines, prepared.tracked, add_import=not workspace.present(path)
    )
    return replace(
        composed,
        claude=after,
        claude_before=before,
        team_block=block.lines,
        team_block_over=block.over,
    )


def _old_layout(prepared: _Prepared, composed: _Composed) -> str:
    """The old layout's line on the parent `CLAUDE.md`: it gets no team block, and the one an
    earlier write left there is taken out; or, when a link is in the way (`_link_in_the_way`) and
    the file still holds one, that it is left as it is with its block."""
    root = prepared.workspace
    claude = shown(root / CLAUDE_FILE, root)
    said = f"{claude}: no {scaffold.TEAM_BLOCK} block: the old layout (--in-agents-md) gets none"
    if composed.team_block_removed:
        return f"{said}, so the one an earlier write left there is taken out"
    link = _link_in_the_way(root / CLAUDE_FILE, prepared.tracked)
    if composed.linked_block and link is not None:
        name = shown(link, root)
        if link_text.takes_no_write(link):
            return (
                f"{said}; the one an earlier write left there stays, since {name} "
                f"{link_text.AS_TEXT}, without that block"
            )
        left = "left" if name == claude else f"so {claude} is left"
        return (
            f"{said}; {name} is a link, {left} as it is with the {scaffold.TEAM_BLOCK} block "
            "an earlier write left there: no write takes it out of such a file, so take that "
            "block out by hand"
        )
    return said


def _claude_change(prepared: _Prepared, composed: _Composed) -> list[str]:
    """The dry run's diff of the parent `CLAUDE.md`, which a write puts the team block into, or
    in the old layout takes it out of; a line saying it holds the current block when the write
    changes nothing there."""
    if composed.claude is None:
        return []
    root = prepared.workspace
    claude = shown(root / CLAUDE_FILE, root)
    if composed.claude == composed.claude_before:
        return [
            f"{claude}: no change: it holds the current {scaffold.TEAM_BLOCK} block",
            "",
        ]
    diff = _file_diff(claude, composed.claude_before, composed.claude)
    return [f"{claude}: the change a write makes:", *diff, ""]


def _holds_block(path: Path, data: bytes | None, block: str) -> bool:
    if data is None:
        return False
    try:
        text = data.removeprefix(BYTE_ORDER_MARK).decode("utf-8")
        return bool(workspace.blocks_in(parse_document(path, text), block))
    except (UnicodeDecodeError, CouldNotMeasure):
        return False


def _release_adds(
    prepared: _Prepared, composed: _Composed, kit_line: str | None
) -> list[str]:
    """What this release adds that the team project does not hold yet, each named before any
    write: the Clone URL column, the team block in the parent `CLAUDE.md`, the
    `workspace-import` block of one the write creates, the `Team kit:` line in the pointer, and the team kit file, which kit-setup's team setup seeds."""
    root = prepared.workspace
    table = prepared.map_file if composed.map_file is not None else prepared.agents
    lines: list[str] = []
    if CLONE_URL not in prepared.columns:
        lines.append(f"{shown(table, root)}: the {CLONE_URL} column, after {CONSUMES}")
    claude = root / CLAUDE_FILE
    if composed.team_block and not _holds_block(
        claude, composed.claude_before, scaffold.TEAM_BLOCK
    ):
        lines.append(f"{shown(claude, root)}: the {scaffold.TEAM_BLOCK} block")
    if _holds_block(claude, composed.claude, WORKSPACE_IMPORT) and not _holds_block(
        claude, composed.claude_before, WORKSPACE_IMPORT
    ):
        rules = prepared.tracked / RULES_FILE
        lines.append(
            f"{shown(claude, root)}: the {WORKSPACE_IMPORT} block, which imports "
            f"{shown(rules, root)}"
        )
    link = _link_in_the_way(claude, prepared.tracked)
    if composed.map_file is not None and link is not None:
        why = "is a link; make it a file of its own to take the block"
        if link_text.takes_no_write(link):
            why = link_text.AS_TEXT
        lines.append(
            f"{shown(claude, root)}: the {scaffold.TEAM_BLOCK} block, which is not written: "
            f"{shown(link, root)} {why}"
        )
    pointer = prepared.found.pointer
    body = () if pointer is None else pointer.body
    kit_shown = any(line.text.startswith("Team kit:") for line in body)
    if composed.map_file is not None and not kit_shown:
        agents = shown(prepared.agents, root)
        lines.append(
            f"{agents}: the line {kit_line} in the pointer"
            if kit_line is not None
            else f"{agents}: a Team kit: line in the pointer, once "
            f"{team_project.TEAM_KIT_FILE} holds a release and packs that pass their checks"
        )
    kit_file = prepared.tracked / team_project.TEAM_KIT_FILE
    if not workspace.present(kit_file):
        lines.append(
            f"{shown(kit_file, root)}: none yet; kit-setup's team setup seeds it with the "
            "kit's release and the team's packs"
        )
    return lines


def _kit_texts(prepared: _Prepared) -> list[str]:
    """What the dry run says of two texts that kit-setup shows the lead and no write of this command
    brings: the kit's draft of team rules, named while the team's rules file is missing or empty, and
    its skills index in the team project's own `CLAUDE.md`. Which rules of the draft a file with rules
    lacks is not said, because only a reader can tell. A file that cannot be read is named with the
    reason and stops nothing."""
    root = prepared.workspace
    lines: list[str] = []
    try:
        path = prepared.tracked / TEAM_RULES_FILE
        if not any(line.strip() for line in team_rules(root, prepared.tracked)):
            held = "empty" if workspace.present(path) else "none yet"
            lines.append(
                f"{shown(path, root)}: {held}; kit-setup's team setup shows the kit's draft of rules "
                "for tasks, docs and git"
            )
    except CouldNotMeasure as problem:
        lines.append(problem.render(root))
    claude = prepared.tracked / CLAUDE_FILE
    try:
        said = _skills_index_said(root, claude, prepared.tracked)
    except CouldNotMeasure as problem:
        said = f"the skills index was not compared: {problem.what}"
    if said:
        lines.append(f"{shown(claude, root)}: {said}")
    return lines


def _skills_indexes(tracked: Path) -> set[str]:
    """The skills index of the installed kit in each form a team may rightly hold: with the packs
    that lie beside this copy, which are all in a whole checkout, with and without the packs that
    come with Core, which the printed index always lists; with Core and the packs that come with it,
    as an installed Core prints it; with Core alone, as a build before that printed it; and with
    Core and the packs of the team's kit file."""
    manifest = load_manifest()
    beside = {entry.pack for entry in manifest.skills}
    teams = team_project.read_team_kit(tracked).packs or ()
    indexes: set[str] = set()
    installed = {"core", *PACKS_WITH_CORE}
    for packs in (beside, beside | installed, installed, {"core"}, {"core", *teams}):
        skills = tuple(e for e in manifest.registry.skills if e.pack in packs)
        indexes.add(scaffold.skills_section(scaffold.claude_md_of(skills)))
    return indexes


def _skills_index_said(root: Path, path: Path, tracked: Path) -> str:
    """How the `CLAUDE.md` at `path` differs from the skills index of the installed kit; empty when it
    holds that index in one of its forms (`_skills_indexes`), in the marked block or, as the scaffold
    seeds it, without markers, and when there is no such file, which the scaffold names, or it is one
    file with `AGENTS.md`, where kit-setup offers no index. A link to another file is read, through
    the guard, as a file of its own is. The text between the markers is compared and not the version
    in the first, as a refresh does it; whether another text is an older one is not known, so it is
    not said."""
    if _same_folder(str(path), tracked / RULES_FILE):
        return ""
    if link_text.is_text(path):
        # A link that git wrote as a text file is read through, as one on this disk is.
        led = link_text.to_open(tracked, path)
        if led is None or _same_folder(str(led), tracked / RULES_FILE):
            return ""
        path = led
    data = _current(root, path)
    if data is None:
        return ""
    try:
        text = data.removeprefix(BYTE_ORDER_MARK).decode("utf-8")
    except UnicodeDecodeError:
        raise CouldNotMeasure(path, None, "it is not UTF-8 text") from None
    document = parse_document(path, text)
    indexes = _skills_indexes(tracked)
    blocks = workspace.blocks_in(document, scaffold.SKILLS_INDEX)
    if any("\n".join(line.text for line in block.body) in indexes for block in blocks):
        return ""
    if blocks:
        return (
            f"its {scaffold.SKILLS_INDEX} block has another text than the installed kit's; "
            "kit-setup's refresh shows the difference"
        )
    whole = "\n".join(("", *(line.text for line in document.lines), ""))
    if any(f"\n{index}\n" in whole for index in indexes):
        return ""
    return (
        f"no {scaffold.SKILLS_INDEX} block, and not the skills index of the installed kit; "
        "kit-setup offers the block in its Step 3"
    )


def _draft_lines(
    prepared: _Prepared,
    services: Sequence[str],
    kit: team_project.TeamKit,
    path: Path,
) -> tuple[list[str], bool]:
    """What the dry run says of the draft of team rules at `path`: the size of the team block once the
    whole draft stands at the end of the team's rules file, after an empty line when that file holds
    something; and whether that block fits. Which rules of the draft the team has already is for the
    lead to read. Could not measure when either file cannot be read (`_rules_in`)."""
    root = prepared.workspace
    if not workspace.present(path):
        raise CouldNotMeasure(path, None, "the draft of the team rules is not there")
    draft = [line.text for line in _rules_in(path, path.parent)]
    held = team_rules(root, prepared.tracked)
    # The empty line before the draft, when the file does not end in one already.
    if any(line.strip() for line in held) and held[-1].strip():
        draft = ["", *draft]
    block = composed_team_block(root, prepared.tracked, services, kit, draft)
    size, fits = _measured(block.lines)
    limit = f"{TEAM_BLOCK_LINES:,} lines and {TEAM_BLOCK_BYTES:,} bytes"
    rules = shown(prepared.tracked / TEAM_RULES_FILE, root)
    said = f"{rules}: with this draft at its end the {scaffold.TEAM_BLOCK} block would be {size}"
    if fits:
        return [f"{said}, within its limit of {limit}"], True
    return [f"{said}, over its limit of {limit}: refused; shorten the draft"], False


def _moving(prepared: _Prepared, composed: _Composed, finished: bool) -> list[str]:
    """The line naming a move between the two files: of a table found in `AGENTS.md`, the old
    layout or the old half of a move that stopped halfway, into the map file; or, on the way
    back, of the map file's table into `AGENTS.md`, followed by the line saying that the map
    file's provenance block goes with the file when it held one. None when the run moves
    nothing."""
    root = prepared.workspace
    agents, map_file = shown(prepared.agents, root), shown(prepared.map_file, root)
    if composed.map_file is None:
        if prepared.found.map_file is None:
            return []
        if finished:
            return [
                f"{map_file}: the team map moved back to {agents}; {map_file} removed",
                *_block_went(prepared, finished),
            ]
        return [
            f"{map_file}: the team map would move back to {agents}, and {map_file} be "
            "removed, with its folder when nothing else is in it",
            *_block_went(prepared, finished),
        ]
    if prepared.found.old_table is None:
        return []
    if finished:
        return [
            f"{agents}: the team map moved to {map_file}; {agents} keeps the pointer"
        ]
    return [
        f"{agents}: the team map would move to {map_file}; {agents} would keep the pointer"
    ]


def _block_went(prepared: _Prepared, finished: bool) -> list[str]:
    """On the way back, the line saying that the map file's provenance block went with the file,
    or would go in a dry run, and what the next write in the map-file layout then does: none
    when the map file held no block. It names no digest: the block is never read."""
    if not prepared.held_block:
        return []
    went = "went" if finished else "would go"
    return [
        f"{shown(prepared.map_file, prepared.workspace)}: its provenance block {went} with "
        "the file; the next write without --in-agents-md records the kit's values and the "
        "stamps again, classifying each cell as a first write does"
    ]


def _says_older_header(agents: bytes) -> bool:
    """Whether line 3 of `agents`, a composed `AGENTS.md`, is `OLDER_HEADER_LINE`, in any line
    ending, with a byte order mark dropped. A byte that does not decode makes its line no
    match, so the check never stops a run."""
    lines = split_lines(agents.decode("utf-8-sig", errors="replace"))
    return len(lines) >= 3 and lines[2] == OLDER_HEADER_LINE


def _older_header(
    prepared: _Prepared, composed: _Composed, finished: bool
) -> list[str]:
    """The line naming line 3 of `AGENTS.md` when it is `OLDER_HEADER_LINE`, which says the file
    holds the team map, untrue once the pointer stands there: the team edits it by hand. It says
    the file holds the pointer after a write, and in a dry run that finds the pointer already
    beside its map file (`found.pointer`); any other dry run says the file would hold it once
    written, naming no move, because in a file edited by hand none may be pending. None in the
    old layout, which makes the line true, and when line 3 says anything else. It names no map
    file, so it never reads as the move."""
    if composed.map_file is None or not _says_older_header(composed.agents):
        return []
    said = (
        f"{shown(prepared.agents, prepared.workspace)}:3 is an older kit's line that says "
        "this file holds the team map and overview"
    )
    if not finished and prepared.found.pointer is None:
        return [
            f"{said}; once written it would hold the pointer, not the team map: edit that "
            "line by hand after the write, the run never rewrites a line outside its blocks"
        ]
    return [
        f"{said}; the file holds the pointer, not the team map: edit that line by hand, the "
        "run never rewrites a line outside its blocks"
    ]


def _proposed(prepared: _Prepared, composed: _Composed) -> list[str]:
    """The dry run's size lines: the parent `CLAUDE.md`'s first, naming the team block it would
    lose in the old layout, or why the team block, over its limit, would refuse the write; then
    the map file's, if the run writes one, and `AGENTS.md`'s last, with the move between them
    when the run would make one, and after it the line naming an older kit's line 3 of
    `AGENTS.md` when that line is still there."""
    root = prepared.workspace
    lines: list[str] = []
    if composed.claude is not None:
        claude = shown(root / CLAUDE_FILE, root)
        if composed.team_block_over is not None:
            lines.append(
                f"{claude}: a write would be refused: {composed.team_block_over}"
            )
        elif composed.team_block_removed:
            lines.append(
                f"{claude}: would be {len(composed.claude)} bytes, its "
                f"{scaffold.TEAM_BLOCK} block taken out"
            )
        else:
            lines.append(f"{claude}: would be {len(composed.claude)} bytes")
    if composed.map_file is not None:
        size = len(composed.map_file)
        lines.append(f"{shown(prepared.map_file, root)}: would be {size} bytes")
    lines += _moving(prepared, composed, finished=False)
    lines += _older_header(prepared, composed, finished=False)
    lines.append(
        f"{shown(prepared.agents, root)}: would be {len(composed.agents)} bytes"
    )
    return lines


def _refused(prepared: _Prepared, composed: _Composed) -> list[str]:
    """A refused write's lines: nothing is written or removed. The parent `CLAUDE.md`'s, first,
    says so, with why when the team block, over its limit, refused the write; the `AGENTS.md`
    line, the last, gives its would-be size first and then, when that is what refused the
    write, the bytes over 32,767, the bytes to cut."""
    root = prepared.workspace
    lines: list[str] = []
    if composed.claude is not None:
        claude = f"{shown(root / CLAUDE_FILE, root)}: not written"
        over = composed.team_block_over
        lines.append(claude if over is None else f"{claude}: {over}")
    if composed.map_file is not None:
        lines.append(
            f"{shown(prepared.map_file, root)}: not written: it would be "
            f"{len(composed.map_file)} bytes"
        )
    size = len(composed.agents)
    said = f"{shown(prepared.agents, root)}: not written: it would be {size} bytes"
    if size >= SIZE_LIMIT:
        bytes_over = size - (SIZE_LIMIT - 1)
        said += (
            f", at or over the {SIZE_LIMIT}-byte limit; {bytes_over} "
            f"{'byte' if bytes_over == 1 else 'bytes'} over"
        )
    lines.append(said)
    return lines


def _written(
    prepared: _Prepared, composed: _Composed
) -> tuple[list[str], CouldNotMeasure | None]:
    """Write the parent `CLAUDE.md` with the team block, in a run that writes the map file, then
    the map file, after making its folder when it is missing, then `AGENTS.md`. In the old
    layout, `AGENTS.md`; on the way back then remove the map file; then take the team block an
    earlier write left out of `CLAUDE.md`, and on the way back remove the map file's folder when
    nothing else is in it. Either way a run stopped between the two files leaves a pair the next
    run finishes, and a block left in `CLAUDE.md` is taken out by the next run in the old
    layout; a way back stopped at the folder has done both files, and its lines say so before
    the reason. The lines of what was done (`CLAUDE.md`'s first), the move when there was one,
    then the line naming an older kit's line 3 of `AGENTS.md` when that line is still there,
    `AGENTS.md`'s last; and what stopped it, if anything did. A file that somebody changed since the run
    read it stops it too: it is neither written nor removed. Each is looked at before the first write, so
    that such a change stops the run with nothing written, and once more right before its own."""
    root = prepared.workspace
    claude = root / CLAUDE_FILE
    done: list[str] = []
    rewritten = [(prepared.agents, prepared.agents_before)]
    if composed.map_file is not None or prepared.found.map_file is not None:
        rewritten.append((prepared.map_file, prepared.map_before))
    if composed.claude is not None:
        rewritten.append((claude, composed.claude_before))
    try:
        # All of them before the first write. A table that moves is written into its new file from the
        # rows of the old one, so a stop at the old one leaves two tables that differ, and the next run
        # can take the one without the person's edit.
        for path, was in rewritten:
            workspace.refuse_changed(root, path, was)
        if composed.claude is not None and not composed.team_block_removed:
            size = workspace.write_file(
                root, claude, composed.claude, composed.claude_before
            )
            done.append(f"{shown(claude, root)}: {size} bytes after writing")
        if composed.map_file is not None:
            folder = prepared.map_file.parent
            if workspace.make_folder(root, folder):
                done.append(f"created {shown(folder, root)}")
            size = workspace.write_file(
                root, prepared.map_file, composed.map_file, prepared.map_before
            )
            done.append(f"{shown(prepared.map_file, root)}: {size} bytes after writing")
        size = workspace.write_file(
            root, prepared.agents, composed.agents, prepared.agents_before
        )
    except CouldNotMeasure as problem:
        return done, problem
    agents = f"{shown(prepared.agents, root)}: {size} bytes after writing"
    emptied: list[str] = []
    if composed.map_file is None and prepared.found.map_file is not None:
        try:
            workspace.remove_file(root, prepared.map_file, prepared.map_before)
        except CouldNotMeasure as problem:
            return [*done, agents], problem
    moved = _moving(prepared, composed, finished=True)
    older = _older_header(prepared, composed, finished=True)
    if composed.claude is not None and composed.team_block_removed:
        # After the table's own files, so a `CLAUDE.md` that cannot be written leaves the way
        # back done and only the block for the next run in the old layout to take out.
        try:
            size = workspace.write_file(
                root, claude, composed.claude, composed.claude_before
            )
        except CouldNotMeasure as problem:
            return [*done, *moved, agents], problem
        done.insert(
            0,
            f"{shown(claude, root)}: its {scaffold.TEAM_BLOCK} block taken out; {size} "
            "bytes after writing",
        )
    if composed.map_file is None and prepared.found.map_file is not None:
        # Both files are done: a folder the system will not remove is said after them.
        folder = prepared.map_file.parent
        try:
            if workspace.remove_empty_folder(root, folder):
                emptied.append(
                    f"removed {shown(folder, root)}, which the map file left empty"
                )
        except CouldNotMeasure as problem:
            return [*done, *moved, agents], problem
    return [*done, *moved, *older, *emptied, agents], None


def _stopped(
    line: str, done: Sequence[str] = (), release: Sequence[str] = ()
) -> Report:
    """A run that cannot go on: the release lines first, when the run knew its team project,
    report-only as in every run; then the lines of whatever it had already written, and `line`
    saying why; nothing written, or a write the next run finishes."""
    last = STOPPED_PARTWAY if done else STOPPED
    printed = (_printable(item) for item in (*release, *done, line))
    return Report((*printed, last), 2)


def _values_read(indexes: Sequence[RepositoryIndex], root: Path) -> list[str]:
    return [
        f"{_where(value.path, value.line, root)}: {value.column} {value.value}"
        for index in indexes
        for value in index.found
    ]


def _kit_changes(merged: Merge, root: Path) -> list[str]:
    """The kit's own changes to its values: each rewrite with the old and the new value and the
    file and line the new one was read from (the path alone for a value read by a file's name),
    then each removal, then each append with where it was read."""
    return [
        *(
            f"{rewrite.service}: {rewrite.column} {rewrite.old} -> {rewrite.new}; "
            f"{_where(rewrite.at.path, rewrite.at.line, root)} reads {rewrite.new}"
            for rewrite in merged.rewrites
        ),
        *(
            f"{removal.service}: {removal.column} {removal.value} removed: no source "
            "declares it"
            for removal in merged.removals
        ),
        *(
            f"{append.service}: {PRODUCES} {append.interface} added; "
            f"{_where(append.at.path, append.at.line, root)} reads it"
            for append in merged.appends
        ),
    ]


def _kept_by_test_data(item: Listed, index: RepositoryIndex, merged: Merge) -> str:
    """What the line of the interface `item`, read below a test folder, adds when the map holds a value
    of the kit's under its name that no other file of the service declares: the merge keeps such a
    value, because a source still names it. Empty in every other case, and where a source of the
    service could not be read, which may declare it."""
    if not item.test_data or item.name is None or index.unread:
        return ""
    name = item.name.strip()
    declared = {
        other.name.strip()
        for other in index.listed
        if other.name is not None and not other.test_data
    }
    kit = merged.kit_values.get(index.repository.name, {}).get(PRODUCES, ())
    kept = [value for value in kit if _interface_name(value) == name]
    if not kept or name in declared:
        return ""
    return (
        f"; the map still holds {', '.join(kept)}, which only test data declares now: take it out "
        "of the cell if the service no longer has it"
    )


def _listings(
    indexes: Sequence[RepositoryIndex], merged: Merge, root: Path
) -> list[str]:
    lines = [
        f"{_where(item.path, item.line, root)}: {item.what}"
        f"{_kept_by_test_data(item, index, merged)}"
        for index in indexes
        for item in index.listed
    ]
    lines += [
        f"{difference.service}: {difference.column} kept as {difference.kept}; "
        f"{_where(difference.at.path, difference.at.line, root)} reads {difference.read}"
        for difference in merged.differences
    ]
    lines += [
        f"row-without-folder: {service} (its row is kept)"
        for service in merged.without_folder
    ]
    services = {index.repository.name for index in indexes}
    evidence = _evidence(indexes, root)
    for row in merged.rows:
        if row.service not in services:
            continue
        owner = row.cells[OWNER] or EMPTY
        for name in to_fill(row):
            lines.append(f"{row.service}: fill {name} (owner {owner})")
            lines += evidence.get((row.service, name), [])
    return lines


def _evidence(
    indexes: Sequence[RepositoryIndex], root: Path
) -> dict[tuple[str, str], list[str]]:
    """The evidence lines printed under each service's contract fields, by service and field:
    two spaces in, ordered by path, then line."""
    siblings = _siblings(indexes, root)
    grouped: dict[tuple[str, str], list[Evidence]] = {}
    for index in indexes:
        service = index.repository.name
        for item in (*index.events, *index.not_read, *siblings.get(service, ())):
            grouped.setdefault((service, item.contract), []).append(item)
    return {
        key: [
            f"  {_where(item.path, item.line, root)}: {item.what}"
            for item in sorted(items, key=lambda item: _evidence_order(item, root))
        ]
        for key, items in grouped.items()
    }


def _evidence_order(item: Evidence, root: Path) -> tuple[str, int]:
    return (shown(item.path, root), -1 if item.line is None else item.line)


def _ignored_claude(tracked: Path) -> str | None:
    """The line saying that the team project `tracked` ignores its own `CLAUDE.md`, which holds
    the team block, so no other member gets it, or that git could not say; None when the file is
    shared, a tracked one that a rule names included. No hook of the repository runs."""
    ignored = _git(tracked, "check-ignore", "-q", CLAUDE_FILE)
    if ignored.returncode == 1:
        return None
    if ignored.returncode != 0:
        return f"git could not say whether this repository ignores {CLAUDE_FILE}"
    return (
        f"warning: this repository ignores {CLAUDE_FILE}, so the {scaffold.TEAM_BLOCK} block "
        "and the team's rules in it stay on this machine and reach no other member; re-include "
        f"it with a line !/{CLAUDE_FILE} in .gitignore"
    )


def _warnings(prepared: _Prepared, composed: _Composed) -> list[str]:
    if workspace.same_path(prepared.tracked, prepared.workspace):
        said = [team_project.declaration_not_read(prepared.tracked)]
        # The specs layout's `CLAUDE.md` is in no repository by design.
        if composed.team_block:
            said.append(_ignored_claude(prepared.tracked))
        return [line for line in said if line is not None]
    specs = prepared.scan.specs_repository
    source = None if specs is None else _language_source(specs.path)
    if specs is None or source is None:
        return []
    return [
        f"warning: {specs.name} holds a Language source "
        f"({shown(source, prepared.workspace)}); as the tracked location it is treated as "
        "the specs repository and gets no row"
    ]


def _surface(indexes: Sequence[RepositoryIndex], stamped: bool) -> list[str]:
    """The surface lines, one per repository and the total; a run that takes digests
    (`stamped`) gives the total its `hashed` sum, 0 when it indexed nothing."""
    lines = [
        f"--- service-index {index.repository.name}: walked {index.surface.folders} "
        f"folders, matched {index.surface.matched} file names, read {index.surface.read} "
        f"files{_hashed(index.surface.hashed)} ---"
        for index in indexes
    ]
    folders = sum(index.surface.folders for index in indexes)
    matched = sum(index.surface.matched for index in indexes)
    read = sum(index.surface.read for index in indexes)
    hashed = sum(index.surface.hashed or 0 for index in indexes) if stamped else None
    lines.append(
        f"--- service-index: {len(indexes)} repositories, walked {folders} folders, "
        f"matched {matched} file names, read {read} files{_hashed(hashed)} ---"
    )
    return lines


def _hashed(count: int | None) -> str:
    """A surface line's `hashed` count, after its `read` count; nothing when the run took no
    digest."""
    return "" if count is None else f", hashed {count} files"
