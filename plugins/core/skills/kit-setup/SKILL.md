---
name: kit-setup
description: >
  Seed or refresh this project's AI configuration (AGENTS.md, CLAUDE.md, .ai/
  scaffolding) from the lemmi-ai-kit plugin templates, with every placeholder
  filled from the ACTUAL project — detected commands, conventions, and structure —
  instead of TODO stubs. The generated blocks stay
  editable and can be refreshed later. Also recommends the language packs the
  project needs, with the exact command for the host; it installs nothing
  itself. Shows or changes the kit's settings. Its workspace mode sets up a team
  project for services in several repositories or a monorepo, with its team map
  and the steps to publish, share and join it. Use right after
  installing the lemmi-ai-kit plugin, when the user says "set up the kit", "update
  the kit", "initialize AI config", "which lemmi packs do I need", "set up the
  workspace", "write the team map", "publish the team project", "share it with
  the team" or "join the team project", or asks to refresh or re-detect the
  generated sections ("kit-setup refresh").
metadata:
  type: workflow
---

# Kit Setup — fill placeholders from the project, keep them editable

Seeds the project-owned files the kit's skills rely on. The plugin is the only way the kit is installed: skills load from the plugin cache and are never copied into the project; this skill places only the files the project owns and edits.

Four modes:

- `/lemmi-ai-kit-core:kit-setup` — first-time seed (or complete missing files).
- `/lemmi-ai-kit-core:kit-setup refresh` — re-detect and update ONLY the marked generated blocks in existing files, leaving everything else untouched.
- `/lemmi-ai-kit-core:kit-setup settings` — see or change a setting: do [this page](references/settings.md), and nothing below.
- `/lemmi-ai-kit-core:kit-setup workspace` — in a parent folder that holds several service repositories: index them, write the team map and the workspace overview,
  and set up the one parent project ([Workspace mode](#workspace-mode)).

To update the installed packs, follow [references/updating-plugins.md](references/updating-plugins.md)
instead of the steps below: one `claude plugin update` moves one install of one pack, so it can
report success while others stay behind.

## Step 0 — Establish the host, then scaffold the files

### Which host is this? Test `PLUGIN_ROOT`, not `CLAUDE_PLUGIN_ROOT`

Both hosts set a plugin-root variable, and testing them in the obvious order gets the answer wrong: **Codex sets BOTH** `PLUGIN_ROOT` and
`CLAUDE_PLUGIN_ROOT`, the second for compatibility, so a check that looks at the
Claude variable first reports Codex as Claude. The discriminator runs the other way round:

```bash
# PLUGIN_ROOT set -> Codex. Otherwise Claude Code. NOT the reverse: Codex sets both.
if [ -n "${PLUGIN_ROOT:-}" ]; then KIT_HOST=codex; else KIT_HOST=claude; fi
KIT_PLUGIN_ROOT="${PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT}}"
[ -d "${KIT_PLUGIN_ROOT}/src/lemmi_ai_kit" ] || { echo "STOP: not the plugin folder: '${KIT_PLUGIN_ROOT}'"; false; }
```

`KIT_PLUGIN_ROOT`, not `PLUGIN_ROOT`: assigning to `PLUGIN_ROOT` overwrites the
discriminator's own input, so every later command in that shell would read
Codex. The host matters in Step 2, where the two clients disagree about
something that is a hard error rather than a preference.

**A `KIT_PLUGIN_ROOT` that is not the plugin's folder stops here.** Empty, or a folder where
`${KIT_PLUGIN_ROOT}/src/lemmi_ai_kit/` does not exist, it would make every later path wrong. Take
the folder two levels above this skill's own folder, `${CLAUDE_SKILL_DIR}/../..`, when the host
has filled that path in (it is the folder that holds `src/`), else ask the user for it, and check
that one. Print the folder: a shell such as Claude Code's Bash tool keeps no variable for the next
call, so write its full path for `${KIT_PLUGIN_ROOT}` in every later one.

### Scaffold

The kit ships a support script that places the raw files (template AGENTS.md
with TODO stubs, CLAUDE.md with the skill index already rendered, and the `.ai/`
scaffolding), with seed semantics — existing files are never overwritten:

```bash
uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "$(pwd)"
```

Use the project's uv/Python conventions. The explicit target prevents the core
package directory from becoming the project being scaffolded. If uv is unavailable,
report that prerequisite instead of inventing a separate installer.

Run it from the project root and read its report, which names each file under what
happened to it. It is safe to re-run; add
`--dry-run` first if the project already has some of the files and you want to
see what would happen. Do not hand-copy templates — the script also renders the
CLAUDE.md skill catalog (pack-namespaced invocations) and stamps
provenance. It never writes through a link or outside the project: a file it would write
that is a link (both names of a hard link), lies under one that leaves the project or cannot
be followed, or is the `CLAUDE.md` that `AGENTS.md` links to, is left alone and listed with the
reason in the last block, `skipped N file(s) the scaffold would have written through a link ...`.
Report each to the user to resolve by hand; never retry with `--force` or `--reseed`.

Before any run with `--force` or `--reseed`, run the same command with `--dry-run --diff`
added, show the user the files it lists as overwritten and their diffs, and write only on
their yes. A diff is never cut: when it is long, save the output to a file under `.ai/tmp/`
(before the first scaffold, to the system's temporary folder) and give the user its path.

The scaffold writes five local-only folders, `.ai/tmp/`, `.ai/handoffs/`, `.ai/retrospectives/`,
`.ai/consolidation-gates/` and `.ai/usage/`, each with one self-ignoring `.gitignore` (`*`, then
`!.gitignore`): git ignores every note in them but not that file, unless the project's own ignore
rules already cover the folder. A search skips what git ignores, so `.ai/.ignore` opens hand-offs
and retrospectives to it, key files apart, and `.ai/ruff.toml` keeps ruff, which reads that file too,
out of both. The script edits no other ignore file: the root `.gitignore` stays exactly as it was.

- Both folders stay shut to a plain `rg` from above (it needs `--hidden`) and under a root rule for
  `.ai/` as a whole. A file pattern (`*.json`, `.ai/**`) finds key files too, so none belongs there.
- A folder with people's data is shut to a search without such a pattern by two lines at the end
  of `.ai/.ignore`: `<folder>/` and `**/<folder>/**`.
- An older project gets both files from a re-run. Never add one to a service's `.ai/` that holds only
  working folders, or the kit takes the service for a project of its own: there the lines belong in
  a `.ignore` at the service's top, each folder with `.ai/` in front.
- To keep a file in one of the five tracked, put `!README.md`, say, below the `*` of the folder's own
  `.gitignore`, which wins over a root rule. A re-run leaves that line alone; `--force` resets it.
- Notes committed before the seed stay tracked: tell the user to run `git rm --cached <file>` for
  any they want untracked, and do not run it yourself, since it stages a deletion.

If `.claude/skills/` contains copies of kit skills (from the retired pip
installer), tell the user what actually happens, which is **not** shadowing:
**both copies load** where the pack that ships the skill is enabled. Plugin skills are
namespaced, so the project copy keeps the bare `/name` — it already uses that name — and the
plugin's is reachable only as `/<the pack that ships it>:<name>`, the full name that
`audit-skills` prints in a NOTE. The user ends up with two skills per name whose descriptions
cover the same ground, and the stale project copy is the one the bare name reaches, while
it also never receives updates (<https://code.claude.com/docs/en/skills>).

So recommend deleting a project copy only where the pack that ships that skill is enabled for everyone
who works in the project (`claude plugin list`, run at its root, shows only the set-up of the person who
runs it): elsewhere it is the only copy. Say that installing the plugin does **not** retire it. Its edits and
its callers come first: [retire it in this order](references/packs-and-hosts.md#retire-a-projects-old-copy-of-a-skill).
What a project does otherwise than a kit skill says stands in its own files: [project-overrides.md](references/project-overrides.md).

### Instruction files without the kit's sections

Another tool may have written `AGENTS.md` or `CLAUDE.md` before the kit did. The scaffold
keeps such a file and lists it in a block of its own, with what it lacks, never under the
`kept N project-owned seed file(s)` line: do not suggest `--reseed` for it, which would
overwrite the other tool's file. Show each offer below with its diff, write only on a yes
and nothing on a no, and keep the file's own line endings.

- **`AGENTS.md` holds none of the kit's sections** (no `### Project rules` heading, no
  `<!-- lemmi-ai-kit:begin` marker of a block Step 3 fills, no `TODO(project)` stub; workspace
  mode's `team-map` block, the pointer or the table of the old layout, and its
  `workspace-overview` block are not the kit's sections). Offer to
  append the kit's template below the existing content, read from the installed plugin,
  `${KIT_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/templates/AGENTS.md`, never typed from memory,
  without its first line, the `# AGENTS.md` heading. Say that Step 6 measures the result
  against Codex's byte budget and reports where the rules fall. Say too that a later
  `kit-setup refresh` changes only the blocks the kit marks when it fills the stubs, never
  the appended rules or the other tool's section, and that the appended `### Project rules`
  text says everything above its heading came from the kit, which the other tool's section
  did not. After a yes, Step 3 fills the appended stubs as in a seeded file.
- **`CLAUDE.md` does not import `AGENTS.md`** (no `@AGENTS.md` or `@./AGENTS.md` outside code
  and comments; a `CLAUDE.md` that is a link to `AGENTS.md` counts as reading it), so Claude
  Code, at its default setting, reads this `CLAUDE.md` and not `AGENTS.md`, the kit's rules
  included. Offer `@AGENTS.md` as its second line, with no marker, as the kit's own `CLAUDE.md`
  has it; at a workspace's tracked location, workspace mode's step 4 puts it in its
  `workspace-import` block instead. First compare the two files: a section is a heading and
  its lines up to the next heading of the same or a higher level, blank lines aside. When both
  hold the same section, say that the import would load it twice, once from each file, that
  without the import Claude Code does not read `AGENTS.md` at all, and that the user may
  instead remove the section from one of the two files; then leave the choice to the user.
- **Not readable as UTF-8:** say so, and that whether it holds the kit's sections or the
  import is not known. Offer nothing for that file.
- **A link that git wrote as a text file, or may have:** offer no line, which would change where it
  leads. Give the report's way out; in place of a link to `AGENTS.md` the new file holds `@AGENTS.md`.

## Step 1 — Detect the project (read, never guess)

The scaffolded AGENTS.md still has `TODO(project)` stubs. Establish each fact
from real files; if a fact cannot be established, leave the TODO in place rather
than inventing content:

- **Name + language(s):** `pyproject.toml`, `package.json`, `Cargo.toml`,
  `go.mod`, `*.csproj`, `pom.xml`/`build.gradle*` — else the directory name.
- **Commands** (dependency sync, lint, format, type-check, test, run): read the
  project's own definitions — `pyproject.toml` tool sections + lockfile flavor
  (uv/poetry/pip), `package.json` scripts + package manager from the lockfile,
  `Makefile`/`justfile`/`Taskfile.yml`, and the CI files, GitHub's or another's (CI is the
  ground truth for what actually runs). Commands must be copy-pasteable from the
  repo root. Verify the cheap ones actually work before writing them down (e.g.
  run the lint command with `--help` or on a single file) — never publish a
  command you haven't seen succeed or found verbatim in CI. A `package.json` test
  script or a Makefile `test` target is a candidate under this rule like any
  other: declared is not run.
- **Structure + conventions:** top-level layout (src/tests/apps/packages),
  monorepo or single package, existing docs (`README.md`, `CONTRIBUTING.md`,
  existing `AGENTS.md`/`CLAUDE.md`/`.cursorrules`) worth folding in.
- **Long-lived services:** anything needing rebuild/restart after code changes
  (docker compose, dev servers) for the task-completion checklist.

## Step 2 — Recommend the packs. Do not install them

The host plugin manager owns installation, enable/disable and updates. This skill
recommends native commands for requested capability groups; it does not create a
selection file, preset engine or dependency resolver. If the user explicitly asks
you to run installation, use those native commands and verify the resulting inventory.

### Which packs

Map what Step 1 detected. The catalogue, both clients' exact commands, and the
verification step are in
[references/packs-and-hosts.md](references/packs-and-hosts.md) — read it before
printing a command, and update it when a pack is added.

| Detected in Step 1 | Recommend | Note |
|---|---|---|
| any project at all | `lemmi-ai-kit-core` | already installed — you are running from it |
| an idea to shape, or a change that needs a spec | `lemmi-ai-kit-planning` | Requires core; Claude Code 2.1.331 or newer installs it with core, where core is on |
| a test plan, a review of requirements or cases, a release decision | `lemmi-ai-kit-qa` | Requires core; Claude Code 2.1.331 or newer installs it with core, where core is on |
| logs to analyse, a flow to map, a metric to check | `lemmi-ai-kit-operations` | Requires core; Claude Code 2.1.331 or newer installs it with core, where core is on |
| a team project, in workspace mode | `lemmi-ai-kit-team` | Requires core; Claude Code 2.1.331 or newer installs it with core, where core is on |
| saved lessons to turn into rules, or a retrospective requested | `lemmi-ai-kit-learning` | Requires core; Claude Code 2.1.331 or newer installs it with core |
| `pyproject.toml`, `setup.cfg`, or top-level `*.py` | `lemmi-ai-kit-python` | Python coding and testing conventions, backends laid out by feature |
| source planning or parallel research requested | `lemmi-ai-kit-research` | Standalone research workflows |
| delegation, initiatives or stacked work requested | `lemmi-ai-kit-orchestration` | Requires core 1.4.0 or newer |
| creating or reviewing skills requested | `lemmi-ai-kit-skill-authoring` | Requires core 0.2.0 or newer |
| analysing an outside repository, agent harness or article against the project requested | `lemmi-ai-kit-prior-art` | Requires core 1.4.0 or newer |
| any other language | nothing further | see below — this is not a gap in the setup |

**Never invent a pack name.** If the project's language has no pack, say so in
those words: the core pack is language-agnostic by construction, so a missing
language pack costs the project nothing that exists, and writing one is a
contribution rather than a bug report. Point at `docs/authoring-a-pack.md` in
the kit's repository and move on.

### Then ask, print, and stop

1. Confirm the detected languages with the user before recommending anything —
   a monorepo with one stray `pyproject.toml` is not a Python project. Ask:
   *"I found <languages>. Which of these should the kit set conventions for?"*
2. For each pack they want that is not already installed, print the two commands
   for the host detected in Step 0 — marketplace first, then install — from
   `references/packs-and-hosts.md`. Print them; do not run them.
3. Say plainly that the new skills load on the next session, not this one.
4. On Claude Code, say that all enabled skills share one description budget (1% of
   the context window by default; past it the least-invoked skills lose their
   descriptions and stop matching requests), so recommend only the packs the project
   uses, and raise `skillListingBudgetFraction` if `/doctor` shows the listing over
   budget. `skillOverrides` does not apply to plugin skills.
5. If the user already asked you to install, run the native commands, verify the
   inventory, and explain that a fresh session loads the changed skills.

## Step 3 — Fill the placeholders

Every generated section is wrapped in markers. The block is plain markdown the
user may edit freely; the markers only exist so `refresh` can find and update it
later:

```
<!-- lemmi-ai-kit:begin commands (generated from project detection — edit freely; kit-setup refresh updates this block) -->
...content...
<!-- lemmi-ai-kit:end commands -->
```

In **AGENTS.md**, replace each `TODO(project)` stub with a marked block, keeping all
other content verbatim but the example command block below the Commands stub, which
the `commands` block replaces too, the italic empty-state line under
`### Project rules`, which a real rule replaces, as the table says, and the Python
rules (below the table). The stubs are each `> TODO(project)` blockquote, and the
inline `TODO(project): ...` sentence in checklist item 4, which the block replaces
whole, its begin marker, content and end marker each on a line of its own, indented
under the item (kit-setup's markers always stand alone on their lines). After Step 0's append
([Instruction files without the kit's sections](#instruction-files-without-the-kits-sections)),
the appended stubs are filled the same way, as in a seeded file:

| Block id | Replaces | Content |
|---|---|---|
| `commands` | Commands TODO + example block | The detected, verified commands |
| `conventions` | Conventions TODO | Detected structure + conventions specific to THIS project |
| `restart` | checklist item 4 TODO | Rebuild/restart command, or "not needed — no long-lived services" |
| `project-rules` | nothing — it APPENDS under the existing `### Project rules` heading | Rules mined from existing docs (`CONTRIBUTING.md`, a house style, review decisions), each with its reason. That section is no longer a stub: it explains itself and states its own empty state, so leaving it untouched is a legitimate outcome. Replace the italic empty-state line only when you have a real rule to put there |

**The Python rules.** When the user confirmed the languages in Step 2 and none is Python, the
write that fills the stubs also takes out the `### Python rules (Python projects)` section, up
to the next heading. Keep it when it differs from the installed template's, and at a workspace's
tracked location, whose services may hold Python. Name it in Step 6's report, with the template
as the place to copy it back from.

**The host rules.** `.ai/host-rules.md` takes the traps of this project's computers. Name it in the `project-rules` block, so that a session without a brief reads it too:
`- Before shell work read .ai/host-rules.md: it says what a command does differently on our computers.` Where this computer needs them add, on a yes, `- Start Python with -X utf8: here it writes another encoding into a pipe.`
(a script file that prints `sys.stdout.encoding`, run through `| cat`, names no `utf-8`) and `- Write a script to a file and run it by its path: the shell here changes quotes on the way.` (Windows). Step 6 counts their bytes.

When Step 1 established only some of its commands, the `commands` block lists those and
keeps one `TODO(project):` line for each of the others (dependency sync, lint, format,
type-check, test, run): `TODO(project): lint not found`, or, for a candidate Step 1
found but could not verify, `TODO(project): test not verified: make test`, so a reader
and a later refresh both see the gap.

In the `commands` block, give the test command a line of its own, `Test command: <command>`,
with the command exactly as Step 1 found it. A `package.json` test script, written `npm test`
(or the lockfile's manager), or a Makefile `test` target, written `make test`, counts as found
only under Step 1's rule: it succeeded here, or CI runs it verbatim. `service-index` reads that line to fill a workspace's team map. Where Step 1 established no test command, write no such line: the map then takes the next source in [references/workspace-mode.md](references/workspace-mode.md).
Below it write whether CI runs these tests, judged as [does CI run the rest?](../post-task-review/references/tests-by-area.md#3-does-ci-run-the-rest) says, in one of these forms. `<files>` are the CI file and each script or template that decides which tests run; where CI starts only for some paths or branches, name them after the files and end the line with `For any other change run the whole suite once here.` No file found, or one you cannot read: ask the user once whether a CI runs all tests before a merge, and write `, told by <role>` or `, no file found` in place of ` in <files>`. A refresh keeps the date while the answer and the files are the same:
`Tests in CI: all, by <check> in <files> (looked <YYYY-MM-DD>). Here run only the tests a change can reach.` or `Tests in CI: part, <what runs> by <check> in <files> (looked <YYYY-MM-DD>). Run the rest once here before a change is done, unless only text changed that nothing reads.` or `Tests in CI: none in <files> (looked <YYYY-MM-DD>). Run the whole suite once here before a change is done, unless only text changed that nothing reads.`

On the line above every other command that only checks, write what it is, as in
`# lint`, `# format check` or `# type check`: `post-task-review`'s Step 6 runs only
the commands this section marks as checks and lists the rest as not run. When the
test suite starts containers or reaches a network or a paid service, ask the user
whether it is safe to run unattended, and write the answer on the line above it.

**CLAUDE.md** and **`.ai/`** need no filling — the scaffold already rendered
them. If the user had a pre-existing CLAUDE.md the scaffold kept, offer the kit's
skill index as a marked `skills-index` block instead, unless that `CLAUDE.md` is the
same file as `AGENTS.md` (a symlink or a hard link, which Step 0 accepts): then offer
nothing and say why, since the block would land in `AGENTS.md`, which Codex reads too.
Print the block, never type it:

```bash
uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "$(pwd)" --print-skills-index
```

Take the first case that fits the kept file (a section runs from its heading to the
next heading of the same or a higher level):

- **It already has a `skills-index` block:** Step 5 refreshes it; offer nothing here.
- **Its `## Skills` section is the kit's own rendering**, which its first paragraph
  shows by opening with the printed block's first sentence, *This is a catalog, not an
  installation record.* Offer the block in its place, but first show each list item
  there that names no skill in the kit's full catalog, the `name` of every `[[skills]]`
  table in `${KIT_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/manifest.toml` (an installed
  Core ships that file whole but prints only itself and the packs that come with it, so a
  line for another pack's skill, which a `CLAUDE.md` seeded from a clone of the kit holds,
  is the kit's and is replaced, not carried), because a project adds its own skills to this
  section, and `audit-skills` reports a project-local skill missing from it as MAJOR
  registration drift. Compare names as `audit-skills` reads them (an item's first word,
  backticks and a leading `/` removed, the part after its last colon), not whole lines:
  an older kit catalog words a line differently for a skill the kit still ships, and
  that line is replaced, not carried. Carry the shown items over, unless the user drops
  one, directly below the block's end marker under a heading of their own,
  `### Project skills`, written only when an item is carried: there they stay inside the
  section, before any heading that ends it, and a skill the user invokes does not read
  as one of the block's hidden internal skills. `audit-skills` reads the section on to
  the next level-1 or level-2 heading outside a code block, so it still counts them, and
  Step 5 regenerates only the text between the markers, so it never removes them. Show
  the replacement and the carried items as one diff.
- **It has any other `## Skills` section:** show that section beside the block and let
  the user pick: keep it and write nothing, replace it with the block, or add the block
  after it. Nothing of theirs is deleted unless they pick replace.
- **It has no `## Skills` section:** offer to append the block at the end of the file.

Show every write as a diff and make it only on a yes, keeping the file's own line
endings: the printed block has LF line endings only.

## Step 4 — Write safely

Existing file content is never discarded: show which marked blocks would be
added or changed as a diff, apply only what the user approves, and fold in —
never delete — their existing content. Outside the marked blocks, a write
replaces only text the kit seeded (the stubs, the Commands example block, the
empty-state line and the Python rules, as Step 3 says, and the kit's own rendering
of a kept `CLAUDE.md`'s `## Skills` section, with the project's items carried over)
or a `## Skills` section the user picked to replace.

## Step 5 — Refresh mode

On `refresh`, first check the markers. This writes nothing, and exits 0 even on a broken one:

```bash
uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint blocks --project "<absolute project root>"
```

Go on only when its last line starts with `BLOCKS OK`. Otherwise write nothing and show the user
its report, or its last line when it did not run. After a fix, run it again: it names one fault
of a block at a time. The user may tell you to go on with a file it read and found nothing wrong
in, never one it did not read. Never repair a marker yourself: where a block ends is theirs to say.

Then re-run detection, and for each marked block compare the freshly
generated content against what is in the file. Unchanged → skip. Changed → show
a per-block diff; where the current content differs from what generation would
have produced *and* shows signs of manual editing, say so explicitly and let the
user pick keep/replace/merge per block. Never touch anything outside markers. A
`skills-index` block in `CLAUDE.md` is regenerated with the
`scaffold --print-skills-index` command Step 3 names. Compare the text between its
markers: a begin marker that differs only in its version, or has none, is no change.
When that text changed, write the printed begin marker with it.

The `team-map`, `workspace-overview`, `workspace-provenance`, `workspace-import` and
`team-block` (in `CLAUDE.md`) blocks belong to workspace mode, and so does the map file,
`.ai/team-map.md`, so refresh leaves them unchanged. Print this command instead, with
the folder that holds the services as the workspace; it shows the proposal, and the move
of the table into the map file when the tracked location's `AGENTS.md` still holds it,
and writes nothing (`--write` writes it, once every member of the team has updated the
kit, whether or not a map file exists yet: an older kit stops on a moved map, and one
that predates the provenance block stops its way back at that block):

```bash
uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>"
```

When the tracked location's `AGENTS.md` holds the table itself, not a pointer to
the map file, print the same command with `--in-agents-md` beside it, as the way
to keep the old layout, which the same option also restores after a move; the
old layout records no provenance block, so while it lasts every service's
freshness reads `unknown`, the workspace scan exits 2 with no finding left, and
its `--write-baseline` writes nothing:

```bash
uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit service-index --workspace "<absolute workspace folder>" --in-agents-md
```

## Step 6 — Report

List each file as created / updated (which blocks) / skipped, each fact that
could not be detected (left as TODO), then what the measurement below found, and
close with: these files are owned by the project — edit them directly anytime;
markers only matter for `refresh`.

### Measure `AGENTS.md` against Codex's byte budget

Codex reads a project's instruction file only up to `project_doc_max_bytes`, 32,768
bytes by default, and drops the rest
([references/workspace-mode.md](references/workspace-mode.md) quotes the page). When the
project root holds an `AGENTS.md` at the end of the run, written by this run or not, run
the kit's check on it. It writes nothing, and exits 0 whether the file fits or not:

```bash
uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint instructions --project "<absolute project root>"
```

Report from its output, and from the file it measured:

- the file's bytes, from the first line, which names that file: when it is
  `AGENTS.override.md`, say that Codex reads it in place of `AGENTS.md`;
- the budget and its source, Codex's default or `.codex/config.toml` (which Codex applies
  only to a project it trusts), with the NOTE when the config could not be used;
- that the file fits, or the cut line, the line its `over by` line names, and every
  `cut heading` line after it;
- the line of the `### Project rules` heading in that file, or that it has none.

**When the project's rules fall past the cut**, because the cut line is at or before the
last line of the `### Project rules` section (to the next heading outside a code fence
of the same or a higher level, else to the end of the file), name both remedies:

1. For a project its Codex users trust: a `.codex/config.toml` at the root holding
   `project_doc_max_bytes = 65536`, or at least the file's bytes when it is larger;
   committed, it reaches every Codex user who trusts the project, untracked only this
   machine.
2. Move each rule that matters for one folder only into a file loaded by place: a
   `.claude/rules/<area>.md` whose `paths` match that folder when only Claude Code
   sessions need it, else the folder's README or a nested `AGENTS.md`, because Codex
   never reads `.claude/rules/`.

Apply neither: write no `.codex/config.toml`, create no `.claude/rules/` file and move no
rule, since the choice is the user's. When the file fits, or the cut falls after the rules,
name no remedy.

**When the check exits anything but 0**, report NOT CHECKED with the file each
`NOT CHECKED:` line names (the root's instruction file or `.codex/config.toml`; a global
file in `$CODEX_HOME` or `~/.codex` it cannot read is only a note), else its `error:` line, else its exit code and
the last line it printed (a traceback, or a shell that found no `uv`). Never say that the
file or its rules fit: a file the check could not read is not an empty one.

## Workspace mode

For a team whose services live in several git repositories under one parent folder
(the workspace), or in one monorepo. Read [references/workspace-mode.md](references/workspace-mode.md)
before its step 1: it holds the six steps, what the indexer reads, the commands to
print and what each host loads. In short:

- Ask where the team map and the specs live, the tracked location, before writing
  anything: the workspace folder made a git repository, or a specs repository
  directly inside it.
- Run `service-index` without `--write` and show the team lead the proposed team map,
  overview and provenance block, the pointer that `AGENTS.md` would hold, every command
  a row would carry, each kit value the write would rewrite or remove and each interface
  it would add to a filled Produces cell (`kit values changed`), which a yes approves
  too, each held service with the values `--accept` would apply, the fields left to
  fill, with the values the team's own instruction files already give for them, and the
  sources it could not read.
- List the services whose `AGENTS.md` no `CLAUDE.md` of their own imports, and ask
  one yes to set the tracked location up with Steps 0 to 6 above, run inline with
  it as the root of every step; step 4 of the page settles the docs home first.
- After that run, ask once whether the project's services use an API request collection,
  as the paragraph under step 4 of the workspace-mode page says.
- On a yes, first tell the team lead to have every member update the kit before
  the first `--write` with this kit, map file or not, because an older kit stops
  on a moved map, and one that predates the provenance block stops its way back
  at that block. When the tracked location's `AGENTS.md` holds the table, let
  them choose: a table an earlier run wrote into `AGENTS.md` moves into the map
  file on the plain `--write`, and `--in-agents-md` keeps or returns to the old
  layout, which records no provenance block: while it lasts, every service's
  freshness reads `unknown`, `spec-check`'s workspace scan exits 2 with no
  finding left, and its `--write-baseline` writes nothing. Then run the chosen
  command: `service-index` again with `--write`, and `--in-agents-md` too for
  the old layout. The plain one puts the team map, the overview and the
  provenance block into `.ai/team-map.md` of the tracked location, and a short
  pointer to that file first in its `AGENTS.md`, so only the pointer loads in
  every session. Never write into a service repository: print its one-line
  `CLAUDE.md` or its refresh command instead. The one exception is a service
  never set up, on its own yes.

## Team project: publish, share, join

When the user asks to publish the team project that workspace mode set up, share it
with the team or join it, read [references/team-project.md](references/team-project.md)
first. Publish: check the first commit with the kit's `preflight` check, commit, create a
private repository, read its visibility back, then push one branch. Share: give each
team or person the lowest role that can push a branch and open a pull request, read it back, print the join request.
Join: clone the team project, compare the kit release with the kit's `status` check, and
clone each missing service it lists. Each outward step (create, push, grant, clone)
runs only on the person's yes to a table naming it; never ask for or print a token.
