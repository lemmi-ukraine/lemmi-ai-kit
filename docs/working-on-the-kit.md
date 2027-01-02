# Working on the kit

For people changing the kit rather than using it. If you arrived here to install
it, start at the [README](../README.md) or the [adoption guide](adoption-guide.md)
instead.

Two procedures are settled elsewhere and are deliberately not repeated here,
because a procedure written down twice drifts and the copy nobody re-runs is the
one that rots:

| Question | Where it is answered |
|---|---|
| How do I report an issue, set up the development environment, run the gates CI runs, or add a skill? | [CONTRIBUTING.md](../CONTRIBUTING.md) |
| How do I author a pack — the scaffold command, and the registration edits it does not make? | [Authoring a pack](authoring-a-pack.md) |

What is below is the mechanics both of those stand on. Read the section your work needs:

| You are about to | Read |
|---|---|
| find a file, or run the support CLI | [Repository layout](#repository-layout), [The support CLI](#the-support-cli) |
| write code for the package, a hook or a skill script | [Habits for code](#habits-for-code), [Checking a skill script a gate leaves out](#checking-a-skill-script-a-gate-leaves-out) |
| change shipped text, or put a command or a claim into any document | [Tests that read every shipped file](#tests-that-read-every-shipped-file), [Commands and claims in a document](#commands-and-claims-in-a-document); for a skill whose `direction` in `docs/upstream-sync.toml` is `upstream-origin`, [Syncing from upstream](#syncing-from-upstream) too: the same commit adds a dated note |
| write or judge a test | [Writing tests here](#writing-tests-here), [Mutants and planted controls](#mutants-and-planted-controls) |
| start a long run, or read a shell result that looks odd | [Load and disk](#load-and-disk), [The Mac agent shell](#the-mac-agent-shell), [Windows notes](#windows-notes) |
| work in a clone, an export or a worktree | [Git refs and clones](#git-refs-and-clones) |
| try a skill or a build | [Running a skill's eval prompts](#running-a-skills-eval-prompts); for a skill that needs a team project, git and several replies, the text at the top of `tests/skill_trials.py` |
| land patches, bump the version or release | [Versioning and releasing](#versioning-and-releasing), [Scanning before a push](#scanning-before-a-push) |
| read the portability report or the weekly run, audit a drain or sync from upstream | [The portability report](#the-portability-report), [The weekly run](#the-weekly-run), [Running the landing audit here](#running-the-landing-audit-here), [Syncing from upstream](#syncing-from-upstream) |

## Repository layout

| Path | What it is |
|---|---|
| `.claude-plugin/marketplace.json` | Claude Code marketplace catalog for the packs in `plugins/*` |
| `.agents/plugins/marketplace.json` | Codex marketplace catalog for the same packs |
| `plugins/<pack>/`, one folder for each row in the marketplace catalogs | the native packs — per-host manifests plus each pack's `skills/` tree |
| `plugins/_template/` | the skeleton `new-pack` copies; its placeholders are filled from `pyproject.toml` at scaffold time |
| `plugins/core/src/lemmi_ai_kit/` | the support package behind the CLI: scaffolding, the manifest reader, the `.ai/` and skill checks, the publish guard, the multi-service checks and indexer, the citation check, the usage ledger and report, the plan board, the page of a team's tasks and their comparison with the pull requests, the clones block of the map file, the reports on a team's docs, the look for keys in a commit, the marked-block, PR-body and spec-overview lints, and the learnings-file helper; `uv run python -B -m lemmi_ai_kit --help` lists every subcommand |
| `plugins/core/src/lemmi_ai_kit/assets/manifest.toml` | the skill registry — one `[[skills]]` entry per skill, carrying `name`, `id`, `aliases`, `profile`, `phase` (on a workflow also `runs`), `invocation` and `summary`; one `[[commands]]` entry per subcommand of the CLI (`name`, `id`, `aliases`); and the `[[retired]]` rows of what was removed. An `id` is `LAK-S` or `LAK-C` plus three digits, never reused; a renamed entity keeps its id and lists its old name as an alias |
| `plugins/core/src/lemmi_ai_kit/assets/templates/` | the `AGENTS.md` and `CLAUDE.md` seeds `scaffold` writes |
| `plugins/core/src/lemmi_ai_kit/assets/ai/` | the `.ai/` payload — the empty state logs and registers, the stacked-PR workflow note, and the spec and hand-off templates |
| `.vscode/` | editor settings and extension recommendations, shared rather than personal |
| `.githooks/` | the two optional, check-only hooks, each a shell wrapper that runs a checker in `tests/`: `pre-commit` runs `tests/check_staged.py` (ruff over the staged Python files and a basedpyright report), and `pre-push` runs `tests/check_pushed.py` (the added lines and messages of the pushed commits, read for text this public repository must never hold, with the hygiene tests' own patterns and a deny list that stays in the clone's git folder); a clone turns both on with `git config core.hooksPath .githooks`, as [CONTRIBUTING.md](../CONTRIBUTING.md#the-commit-hook) describes |

Two things about that table are worth stating rather than leaving to be inferred.

**The skill registry lives in the core pack and registers the skills of every pack.**
Each pack also has native Claude and Codex plugin manifests. `list` and the
rendered `CLAUDE.md` index read the shared skill registry. The suite enforces
a bijection between its entries and the directories under `plugins/*/skills/`.
A skill directory with no row, or a row with no
directory, makes `load_manifest()` raise and takes a large part of the suite down
at once rather than pointing at the thing you just did.

**`profile` is the owning pack's name.** An unknown profile fails validation, and
`pack_for_profile()` needs no edit for a new pack: it accepts any profile that is a pack.
Adding a pack means registering its profile as well as its name, as described in
[Authoring a pack](authoring-a-pack.md#2-register-it--the-edits-new-pack-does-not-make).

**A measurement record holds what it names,** in `docs/research/` or in a spec's `research/` folder.
Before a measurement closes, copy every
script and input its record names into the record's own folder and check the list against the
folder by command: one re-measure's folder kept 2 of the 19 files its record listed. When a re-run
supersedes a recorded run, append its summary to the durable evidence file in the step that runs
it, before any document cites its commit, and check each figure a shipped document cites against
that file, never against a hand-off's restatement or a scratchpad log.
`uv run python -B tests/run_context.py --runs <n> -- <program> [<argument> ...]` prints what a record of
times needs beside its figures: the computer, its load before and after, and of the runs their number,
median, least and most, and each one that failed.

**Diagrams.** GitHub draws a README's Mermaid diagram at the page width and lays its zoom buttons
over the corners: keep a row to about three boxes, leave the bottom-right corner empty, and look at
it on GitHub before calling it done, since a mermaid.ink render proves the syntax, not the fit. A
link from a node inside a subgraph to a node outside it makes the subgraph ignore its direction, so
in a diagram laid out in subgraph rows declare every node an edge of the row reaches inside that
subgraph and link rows only subgraph to subgraph. Outlines of a skill's flow drawn from its
headings miss prose-level stops: have a reader who did not draw the flow run a reverse tick of the
skill against it (SKILL.md and its references read whole and searched for stops, waits, the person's
own actions, Decision lines, written files and hand-offs, each ticked against a box of the outline),
with a planted omission as the control, and keep the search terms with the result.

## The support CLI

The Python package is **not an installer**. It is the deterministic helper the
`kit-setup` skill shells out to, and a development tool for this repository.
Installing the kit does not require it, and nothing in an adopter's project depends
on it.
It is never installed as a package: `kit-setup` runs it from the plugin's own `src/`
folder, a checkout gets the editable install `uv sync --dev` makes, which every gate
runs on, and `uv build` refuses to make a wheel, on purpose, because a wheel would hold
none of the skills (they live in the packs, outside the Python package).

To show what an older kit does, run that commit's package from an export rather than installing
an older plugin build: `git archive <commit> plugins/core/src` into a scratch folder, then
`python -B -m lemmi_ai_kit ...` with that folder first on `PYTHONPATH`, and record the imported
package's `__file__` beside the output, which shows which kit ran.
To compare a skill's script at two commits, export its whole skill folder at each
(`git archive <commit> <skill folder>`) and run the script inside it: copied out alone,
`review_core.py` misses its `references/`, reports the documentation matrix as not checked
and exits 2 where the same code in its folder exits 0. Compare the `NOT CHECKED` lines
before you call another exit code a change: two readers in a row called that one so.

```sh
uv run python -B -m lemmi_ai_kit list
uv run python -B -m lemmi_ai_kit scaffold <target> --dry-run
```

| Subcommand | What it does |
|---|---|
| `scaffold` | place the project-owned files — `AGENTS.md`, `CLAUDE.md`, `.ai/` — into a project; with `--team-pack PACK` (repeatable), a team setup's, also the team kit file `.ai/team-kit.toml`, holding the release part of the installed kit's version and each pack named; with `--docs-home NAME`, the places of a team project for its tasks and docs: a docs home that is not there yet with its four folders, `tasks/`, and `CONTRIBUTING.md` for a member without the kit (a folder or a page of the team's own is kept, whatever the flags; the team kit file the run makes records NAME; one that stays, as it does but for `--team-pack` with `--reseed`, and names another folder, or a place that cannot be used, stops the run before its first write; the report says when no team kit file names NAME); with `--no-ai-folder`, a monorepo's service folder, `AGENTS.md` and `CLAUDE.md` only and no `.ai/`, so the repository's top folder stays the kit project (not with `--team-pack` or `--docs-home`) |
| `list` | print the skill catalog from the manifest |
| `lint` | validate a project's `.ai/` pipeline data files; `lint all` exits 2 (`LINT NOT CHECKED`) when it finds no file to check at all; a target that finds no hand-off, or no entry in its log or store, ends in `NOTHING TO CHECK` with exit 0, never in `LINT PASSED`, and `lint all` names each such part above its verdict, or in its place when no part had anything to check; a hand-off with the status `blocked` and no reason gets a NOTE; its `learnings` target reads the learnings store of the kit project, as `learnings-file` resolves it (for a service a team map lists that holds no `.ai/` of its own, its team project's, with a `kit project:` line on stderr; exit 2 when the kit project cannot be resolved), and with a FILE of that store, such as the one `learnings-file` printed, lints that file alone, looks its `Repeats` fields up in the whole store and says how many entries it read; its `instructions` target measures the instruction file Codex loads for a session at the project root, its `AGENTS.override.md` (else `AGENTS.md`), against the byte budget, `project_doc_max_bytes` from the nearest `.codex/config.toml` that sets it, else 32,768 (in a folder of a repository, such as a monorepo's service folder, the files of the folders above it count first, out of the same budget), and prints the bytes, the budget and its source, the line where the budget ends and every `#` heading from that line on; the global file in `$CODEX_HOME` (else `~/.codex`), which Codex loads whole outside that budget, gets a bytes line of its own: report-only, a NOTE when over, exit 2 for an instruction file of the project or a config it cannot read (a global file it cannot read is a note; a budget of 0 is reported as 0); its `body` target, `lint body FILE`, reads a pull request's text before it is posted (never part of `lint all`): a literal backslash-n outside code (a fence, an indented block or an inline code span), a line of the clone's body deny list `info/pr-body-deny-list` in its git folder (and, with `--names-from DIR`, each file name of that folder), a role or relationship word beside a feedback verb and, with `--no-attribution`, an attribution line; it names the line and the class and never quotes the text, is report-only (exit 0), exits 1 on a finding with `--strict`, and exits 2 when the file cannot be read, when the list or git cannot be read unless `--strict` and a finding make it 1 (`names: NOT CHECKED` either way), or, with `--strict` and no finding, when there is no list (`names: NOT CHECKED`); its `blocks` target, never part of `lint all`, checks that the kit's marked blocks in `AGENTS.md` and `CLAUDE.md` are whole before `kit-setup refresh` replaces one: each begin marker with its end, each id once, no block inside another, each marker alone on its line, no git merge conflict mark inside a block (the first or the last line of a conflict as git writes it: exactly seven `<` or `>` signs, then a blank or the end of the line; one in a code fence is not named, and neither is a left-over line of seven `=` signs or seven pipes); it names the file and the line and never quotes the text, writes nothing, is report-only (exit 0 with findings), exits 2 for a file that is there and cannot be read, and its last line is `BLOCKS OK`, `BLOCKS BROKEN` or `BLOCKS NOT CHECKED` with the counts, or an `error:` line with exit 2 when neither file exists or a FILE, `--list-entries`, `--list-commands`, `--stand-in`, `--check-digests`, `--print-digest`, `--strict` or `--no-attribution` is given; it ignores a `--since` date (one that is no `YYYY-MM-DD` date is that `error:` line) and `--resolve-anchors`; its `overview` target, `lint overview FILE`, never part of `lint all`, names each table row of a spec's overview with more or fewer cells than its header, because a page drops the cells past the last column, and each run of lines that start with a pipe and are in no table, because a page shows them as text; it skips what stands in a fenced block of code or in an HTML comment that opens its line. Not seen: such a line in a list from four columns on, on a list item's own line or in a quote is not named; a comment that opens behind other text on its line is read as text, so rows in it, which a page hides, are named; and a table in code indented by four spaces is counted as a table. It writes nothing, is report-only (exit 0 with findings), exits 2 for a file it cannot read, one that holds no table or one whose comment is never closed, and its last line is `OVERVIEW OK`, `OVERVIEW BROKEN` or `OVERVIEW NOT CHECKED`; its `plans` target, `lint plans` or `lint plans FILE`, never part of `lint all`, reads each `.specs/*/execution-plan.md`, or the one named, and names every row under a `Dispatch` column whose cell is empty or holds none of `auto`, `headless` and `pasted`; it writes nothing, is report-only (exit 0 with findings), exits 2 for a plan it cannot read or one without such a row, and its last line is `PLANS OK`, `PLANS INCOMPLETE` or `PLANS NOT CHECKED` |
| `learnings-file` | print the learnings store file a session writes its lessons to: with `--task SLUG`, `.ai/learnings/<slug>.md` when it is absent and the tip of no ref (a branch, the current one too, a remote-tracking branch, a tag, or any other ref, such as one under `refs/backups` or the stash) holds it, or when it is here and holds no change a commit does not hold, else the first part file `<slug>--2.md` to `<slug>--9.md` of which the same is true, so sessions of one task that each commit their lessons share one part file (a file that a content filter turns into another form counts as held once git has to read it again, as in a fresh clone; behind a link or in a submodule the repository that holds the file is asked; and a file whose changes git does not tell counts as held: one in a submodule that is not here, or one marked skip-worktree or assume-unchanged); with `--topic TOPIC`, for a session with no task, the same for `<YYYY-MM-DD>-<topic>`. Takes `--project DIR`, found from the working directory when left out. The store is the kit project's: for a service a team map lists that holds no `.ai/` of its own, its team project's; then the path it prints is absolute, after a `kit project: <path>` line on stderr. Its only write is the one file it prints, created empty and exclusively when it is new, with the folders `.ai/` and `.ai/learnings/` when they are absent; when git cannot say what the refs hold, the working tree alone decides and a `note:` line on stderr says so; exit 0 printed, 1 when the part files 2 to 9 are all taken (no file written), 2 a usage error, a folder it cannot read or create, or a kit project it cannot resolve (a team project beside the service that cannot be read, or two team maps that list it), with nothing written |
| `audit-skills` | audit a project's `.claude/skills/` (in a checkout of this kit, its bundled skills when that folder is absent) against the review checklist; `--leave-out FOLDER` passes over one folder of shared pages that is no skill; under `--fail-on`, exit 2 when no skill folder was found, unless a finding at the threshold has already made it exit 1 |
| `publish-check` | refuse to publish while the payload carries untracked or ignored files |
| `new-pack` | scaffold a new pack from `plugins/_template` — see [Authoring a pack](authoring-a-pack.md) |
| `cite-check` | resolve one document's line citations (`path:line`, `<commit>:path:line`, `wt:path:line`, a pinned GitHub URL) against the files they name, and check that each pinned commit is held by a ref that is no backup; it proves a citation resolves, never that the lines support the claim. Takes the document `FILE` and, all optional, `--project DIR` (found from the working directory when left out), `--at REV`, `--clone OWNER/REPO=DIR` (repeatable), `--tree NAME=DIR[@COMMIT]` (repeatable: a path that begins with NAME is read in that repository or folder, so one run covers a document over several), `--quotes` (a text in quotation marks has to stand in the lines cited in its sentence or table row, whatever the notation, or, with `--texts DIR`, in a saved session or page named there; one with no source beside it is listed with its line and not judged) and `--tasks OUT`, the only write: one reading task per claim that cites something, into a new file in an existing folder; exit 0 every citation it reads resolves and at least one was read, 1 findings, 2 could not measure. With `--links`, `FILE` is a Markdown page or a folder of them, and the run follows its relative links and the headings they name instead of its citations; a heading's address is built as github.com builds it (`heading_addresses` in `spec_tables.py`), and what it cannot judge (another site, a target in braces, a line of a page, a heading each host addresses in its own way) is listed and fails nothing |
| `board` | how far along a plan is, from its `tasks.md` files alone: the `### Task <id>:` or `### T<n>:` blocks under `## Task List`, each with its `Status` (`[x]` closed, `[ ]` open) and its `Depends on`. `Depends on` is parts separated by commas or semicolons. A part is `None` (or `N/A`, or `-`), with at most a note after it in parentheses, after a dash or after a period, which names no task. A part that starts as a task reference (`Task`, `Tasks`, `T<digit>`, a digit) begins with this plan's tasks, `Task 2`, `T2`, `2`, `Tasks 1 and 3` or `Tasks 1 to 4`, then nothing, a note in parentheses, or words (`Task 7 landed`), which make the part an outside wait as well, never after a bare number. A note or words may name only tasks the field's own references name (`Task2`, `Task-2`, `task #2`, `t2` and `T 2` name task 2; `Tasks 1-3`, `1, 2, and 3`, `1 or 3`, `1/3` and `1 & 3` name each task, a dash between numbers as `to`), and so may a `None` part's note when the field names tasks. Any other part is an outside wait that keeps the task blocked. What it cannot read stops it, each line naming the file, the line and how to fix it: a reference that does not read, stops at `and` or `to`, or is a bare number with words after it; a note or words that name another task; a number that may be a task in a note that names one or starts with a join (`Tasks 1 through 3`, `and 3`; not a date, an id such as `AC-03`, `wave 2` or `2 hours`); a list or code block inside `Depends on`; a line at the margin joined to a field (a table row or HTML too); a `Status` or `Depends on` bullet that is indented, quoted or marked other than `- `; a closed `Status` that holds two different times; a code block that Markdown may start or end at another line than the board does (a line or a closing fence left of its opening fence, a closing fence deeper than it and than three spaces, a fence on a list marker's own line, inside an HTML comment or right under an HTML tag); a task heading that is not a level-3 heading at the margin under `## Task List` (under another heading, indented, quoted, in a list item, or a setext heading, one line or more over `===` or `---`, with no blank line between); a task id that no reference can name (`Task A`); a `Status` with a box or a `Depends on` under no task heading; a task inside an HTML comment. Not seen: a task straight under an HTML tag (`<pre>`, `<div>`, `<details>`) is counted, though Markdown shows none; a setext heading in bold or code is no task; a dependency that a note names in words (`after task two`), or as a number with no task beside it (`needs 3`), is dropped. Takes one or more `PLAN` (a `tasks.md`, or a spec folder meaning its `tasks.md`; a relative path resolves against the project root, a file named twice counts once) and `--project DIR` (found from the working directory when left out). Prints a line per file with its closed, ready and blocked tasks, then `Progress: <n> of <N> plan tasks closed` and `; about <H> h left (measured over <k> closed tasks)`, from the UTC closing time of each closed `Status` (`[x] Done 2026-12-15T14:00Z`), when two of the times differ, tasks closed at one time sharing the gap before it, never under 0.1 h while a task is open, then a line `estimate basis: median gap <G> times <m> open tasks` that names the floor when it applies; else `; ETA unknown`. A hand-off of the plan's slug in the `.ai/handoffs/` of the project that holds the plan's nearest `.specs/` folder, else of the project root, newer than the file while tasks are open, prints a `may be stale` note, and a note says when no hand-off folder was read: notes, never findings. Writes nothing; exit 0 read and sound, 1 a broken graph (a dependency that names no task, or a cycle), 2 a file it could not read, with no `Progress` line, which wins over 1. With `--page` and no `PLAN`, one page that shows where every task of a team stands, from the headers of the Markdown files directly in the team project's `tasks/`: a table of all open tasks up to 20, one per status up to 100, above that a section per service, each open task with the day from which the branch has its status (`status_days.py`), and the tasks closed in the last 14 days folded at the end. A file whose header does not read is named with its fix and is in no total; a file without a header is only counted, with a note that names the line when a header stands below its first line. The Markdown files in folders below `tasks/` are not read: when there are any, the page and the last line of the counts say how many, on disk without those that git ignores; when such a folder is not readable, they name it and say that the count is incomplete. Takes `--project DIR` (required, absolute, the team project's own top folder), `--ref REF` (the files of that commit or branch, not those on disk; `default` is the default branch as last fetched), `--date YYYY-MM-DD` (default today), and `--write` or `--check`. The page alone goes to stdout, the problems, notes and counts to stderr; `--check` prints no page. `--write` puts it into `PROGRESS.md`, its only write: a page this command did not write, or a link, is refused, and one that would differ in its commit and day alone stays. Exit 0 good, 1 a file or folder that is not readable or a spec whose `tasks.md` is not (the page is still built), 2 nothing built or not written. `--page --project DIR --compare FILE` prints, in place of the page, the tasks of the default branch, as last fetched, against the states of their pull requests: FILE (absolute) holds one JSON list of the objects that `gh pr view <address> --json url,state` prints, and with the empty list `[]` the output names the addresses to read. A task differs when all its pull requests are merged and it is not `done`, when one is open and it is `done`, `idea` or `ready`, or when it is `done` and none of them is merged. A task with an address without one known state, or with one that is not of the form `https://github.com/<owner>/<repository>/pull/<number>`, is not checked and is in no figure. Each task with a pull request is named by its file, under its verdict, and so is each task file that is not readable. A state for an address that no task names gets a note on stderr: after a repository is renamed, the host answers with its new address. The output is Markdown for the text of a pull request; it takes no `--ref`, `--date`, `--write` or `--check`, writes nothing and asks no git host. Exit 0 also when tasks differ, 1 a task file that is not readable (the rest is still compared), 2 nothing compared, as when a part of FILE does not read |
| `usage` | count the kit's own use: `append` records the sessions of an extractor aggregate in the usage ledger (`--aggregate FILE --project DIR --slug SLUG --event` `handoff` or `close`; counts per task, written at a hand-off and at the close of a task with a spec or a hand-off), `lessons` records each learnings entry's task and entity ids (`--project DIR`), `sweep` double-checks a window: it records the sessions nothing recorded yet, and gives a session recorded under no task its task once a hand-off names it (`--project DIR --since D --until D`: it runs the extractor on the project and on each repository directly inside it, its output, of which only the dates that `table` reads stay at the end, and each folder's `status.json` under `.ai/tmp/usage-sweep/` of that folder's kit project, which a seeded project ignores, and under `folders/<folder name>/` there when the kit project is another folder), `table` prints the window's usage table (`--project DIR --since D --until D`, writes nothing; its first line names the kit project when the folder's records are kept there), and `check` is a team's gate on a change to its shared records (`--project DIR --base REF`: it reads git alone and writes nothing). `append`, `lessons` and `sweep` record in the ledger of the kit project, as `learnings-file` resolves it: a service a team map lists that holds no `.ai/` of its own records in its team project and gains no `.ai/`, while `append` and `sweep` keep the sessions of a repository no team map lists in its own ledger; where the kit project cannot be resolved, nothing is recorded, `append` and `lessons` print `usage not recorded:` with the reason, and `sweep` names that folder not measured, each with exit 0. Each session is also recorded with no command, after it ended: the hook `record_session_usage.py` starts the module `usage_recorder` in the background when a session opens in Claude Code. `collect = false` in `.ai/kit-usage.toml` stops that hook. The ledger is `.ai/usage/ledger.jsonl`, append-only, never tracked (git ignores it through the kit-managed `.ai/usage/.gitignore` where the scaffold placed that file, which a scaffold from an earlier kit release did not place, and elsewhere through a `.ai/usage/` line in the `.gitignore`; a git project records nothing until it ignores that path), and holds counts, dates, event kinds, kit ids, entity and tool names, task slugs, session ids, lesson keys and version strings only: no message text, no path, and no command argument but the one word a `lint` run names as its target. When a team opts in (`share = true` in its team repository's `.ai/kit-usage.toml`), `append`, `lessons` and `sweep` end by sharing: each writes one new file of the records the team repository lacks under that repository's `.ai/team-usage/`, and `table` reads those files too; see [Sharing usage with a team](sharing-usage-with-a-team.md). Every path is absolute. `check` exits 0 with no finding, 1 with a finding, and 2 when it could not measure or for a usage error; the other four exit 0 for every outcome of their own run (they run inside another step) and 2 for a usage error |
| `brief-check` | the multi-service brief lint: one brief's `## Service` section against the team map. Takes the brief file and `--workspace DIR`, and one of `--baseline` (judge the run by the accepted-findings file in the tracked location: a finding it accepts prints as `pre-existing:`) and `--write-baseline` (write this brief's findings into that file, a person's command); exit 0 clean, 1 findings (with `--baseline`, a finding the file does not accept), 2 could not measure or no verdict, or the file cannot be read; with `--write-baseline`, 0 written |
| `spec-check` | the multi-service drift check: the team map against the workspace's repositories and, with `--spec DIR`, a spec's declared ids against each other; without `--spec`, also each service's freshness since the last `service-index` with `--write`, a `changed-since-read` finding for a service that reads `changed since read`, a note and no finding for one of which only the clone or only the shared branch differs from the map (`shared_branch.py` reads that branch through git, as last fetched; a line below names a damaged or a removed map there and what to do before a pull, or says why the map there was not looked at), and a service whose row names no service repository directly inside the workspace left out of the freshness unless the table is in `AGENTS.md` or the map file has no provenance block or one the kit cannot read; its `row-without-folder` finding reports it in every case. From an extra checkout (a git worktree) of the team project it looks for the services in or beside the main checkout (where a service lies beside the extra one instead, it stops and names the folder to give), says so, and reads and writes the accepted findings under the names the main checkout's run gives them. Takes `--workspace DIR` (required), `--spec DIR`, `--flows FILE` (repeatable, needs `--spec`), and one of `--baseline` and `--write-baseline`, as `brief-check` takes them, for the files the run reads; exit 0 clean, 1 findings (with `--baseline`, a finding the file does not accept), 2 could not measure (the specs repository given in place of the folder above it, too) or no verdict, or the file cannot be read, or every finding of a run over an empty input is accepted, or, without `--spec`, no finding is left and a service's freshness could not be measured (a reason that lasts, the table kept in `AGENTS.md` or a service with no source file, keeps the run from exit 0 until it ends); with `--write-baseline`, 0 written, and 2 with nothing written when a service's freshness could not be measured |
| `spec-lists` | holds the lists that one spec keeps by hand to each other, `--spec DIR` (absolute): a change row of `overview.md` against the change's entry in `tasks.md` (an item or a table row outside the tasks that opens with its id) and against its own kind, each row of the Traceability Matrix against the Source cells of the cases and against the ids of `requirements.md` (or `spec.md`; one that Non-Coverage is about needs no row), and the cases against each task's Test requirements; one line for each finding, `<document>:<line>: <kind>: <ids>`, and no text of the spec. Six things are only a `note:`, because they are often right: a matrix row lists a case whose Source names other ids, a change row names a task whose text carries no such id, the matrix has a column Condition (each case is then looked for in all its rows), no task cites any case of an owner (right when that owner is outside the spec or a row of Non-Coverage leaves the case out), no task cites a case that a cell of Non-Coverage only mentions (right when the row leaves the case out, not when it says what the case covers), and, in one line, the files that the tasks' criteria name and no Files line covers. A document that is not there is named with the checks it leaves out. Exit 0 no finding, 1 findings, 2 a form it could not read (a table without its columns, cases that name no Source, a requirement or a case in another form) or nothing to compare: the checks that did run still print what they found |
| `service-index` | propose a workspace's team map and overview from what each service repository declares, for kit-setup's workspace mode. Takes `--workspace DIR` (required), `--tracked-location DIR` (required until the team map records it), `--write`, the only write: the team map, the overview and the provenance block, which records the kit's values and each service's source files (a `tsconfig.json` only beside a `package.json`) with a digest of each file whose content can change a value (for a `package.json` and the root `AGENTS.md` and `README.md`, of the parts the kit reads), and the clones block, with the length of the longest path on each service's shared branch (smaller only with `--accept`, which the run says), into the tracked location's `.ai/team-map.md` and a pointer to that file into its `AGENTS.md`, and `--in-agents-md`, which keeps or returns to the old layout, both blocks in `AGENTS.md` and no provenance block. In a team project it also fills the map's last column, Clone URL, from each service's `.git/config` read with no git run, cleaned of user information (`-` and listed when there is no remote or the value fails the checks); writes the team block (the pointer's lines, the `team-map` lookup, when a row needs an update, which `.ai/` folder a service's session uses, the `Team kit:` line of `.ai/team-kit.toml` and `.ai/team-rules.md` word for word; at most 40 lines and 4,000 bytes) into the `CLAUDE.md` of the folder that holds the services, never through a link, and, when it creates that file, puts above it the `workspace-import` block that imports the team project's `AGENTS.md` (a file that is there gets no import from this command); puts the `Team kit:` line into the pointer; and prints the release check `team-project status` prints, report-only. Once a map exists, a service whose clone differs from the last write's is held, its row and recorded values kept and each value accepting would change listed, until `--accept SERVICE` (repeatable) applies them; a git folder with no row is listed as `not in the team map` until `--add SERVICE` (repeatable) gives it one; a folder that cannot be listed ends the run with 2 until `--leave-out SERVICE/FOLDER` (repeatable, with `--because TEXT` and `--accepted-by NAME`) names it, which the map file's clones block keeps with the day and every run prints, and which hides nothing on a machine that can list the folder; a row whose service has no folder here keeps its recorded values; and a merge conflict in the map file, or one inside a kit block of `AGENTS.md` or `CLAUDE.md`, stops the run, naming the lines and the recovery. Once a map exists, the dry run also names, under `this release adds`, the places a team project lacks for its tasks and docs and each one git ignores, with the line for `.gitignore` that shows it and nothing else, or the rule to change where no line does, and shows the kit's `CONTRIBUTING.md` beside a page of the team's own. With or without a map it names there a `.ai/team-rules.md` that is missing or empty, and a `CLAUDE.md` of the tracked location whose `skills-index` block has another text than the installed kit's, or that holds neither that block nor that index. With `--in-agents-md` it names and shows none of this. `--rules-draft FILE` (a dry run only) says whether the team block fits its limit with the whole draft at the end of `.ai/team-rules.md`. Where git tracks `.ai/service-folders.txt` in the tracked location, or no repository sits directly inside it, the services are folders of that one repository, a monorepo, read from that list, else from the repository's workspace declarations, only files git tracks counted. Exit 0 every declared source read, 2 could not measure or refused: a provenance block it cannot parse (a run with `--in-agents-md` does not parse the block, but stops with exit 2 at one whose marker is broken, as at text the team wrote), text the team wrote beside the table inside the map's block or in the pointer, a team kit file it cannot read or that is not TOML, a team rules file that is a link or holds a merge conflict or a kit marker, a team block over its limit, with a draft too, a merge conflict, a monorepo with neither source, or an `--accept` or `--add` name that is no service of the map or no such folder, with nothing written |
| `team-map` | print a workspace's team map, or one service's row, and the file it was read from, found as the multi-service checks find it, then a `freshness` line for each printed service, a line that names a damaged or a removed map on the shared branch and what to do before a pull, or says why the map there was not looked at, where such a line asks for a pull, and a sentence on what freshness cannot see. In an extra checkout (a git worktree) of the team project it looks for the services in or beside the main checkout, and says so; where a service lies beside the extra one instead, it names the folder to give. Writes nothing; besides the files it searches, it opens each printed service's files whose digests the provenance block holds, and it reads the service's shared branch, the default branch of its remote `origin` as last fetched, through git, read-only and with no fetch (`shared_branch.py`; not for a service folder of a monorepo). Takes `--workspace DIR` (required) and one of `--service NAME` and `--view`, which prints the lead's table instead: counts, then for each service its owner, the day and commit that last changed its row (from `git blame` in the team project), where its values came from, its freshness in a word or two, whether it is cloned here and the day its shared branch was last fetched, and below them the same day for the team project, and says when the reader's copy of the map is behind the team's (`team_view.py`); exit 0 printed, whatever the freshness, 1 no such service, with a second line when the copy of the map is behind the team's, 2 could not measure; exit 1 and 2 print no freshness |
| `settings` | every setting of the kit in one project (`--project DIR`, absolute): its value, whose it is, what it changes, and each line that does not count; below them what is decided elsewhere, shown only. Writes nothing. Exit 0 printed, 1 a line does not count |
| `team-project` | a team member's checks of a team project, the repository that holds the team map. `status` compares the installed kit's release with the `release` of the team's `.ai/team-kit.toml` (`match`; `differs`, with the host's commands to move and the line that the move applies to all your projects; `unknown` with the reason, for a missing or malformed file or a commit-pinned release; or `could not measure` for a file it cannot read; never a match) and names the team's packs, and apart from them any other plugin the file names, then lists each service of the team map as `present` (its `origin`, or any of its remotes where none is called so, and the map's address name one repository, by whatever scheme or user; two ports of one host name for one scheme are two servers, https without a port meaning 443, and between https and ssh, or for an ssh address without a port, none is compared; the second forms that Azure DevOps, Bitbucket on its ssh port 7999 and ssh on the port of https have count as the same), `present, other folder` (a clone of its address under a name no row holds, named with no clone command), `present, other remote` (or `present, no remote`), `present, without its files` (a clone that git did not finish, with the commands that finish it; the team project's own clone gets such a line too; files that git's list holds and that it never wrote count as well, until git's log of `HEAD` names something after the clone, and after that only when none of them is there and `HEAD` is still at the cloned commit), `present, not a repository`, `missing`, `refused` (a clone URL or folder name that fails the checks, with the rule it broke and never the value) or `no clone URL`, reading a present service's remote from its git configuration file with no git run in it, and prints `git clone -c core.longpaths=true -- <url> <folder>` for each missing service, whose setting git on Windows needs for a path of more than 259 characters, with a line `room:` above them on Windows, which says how long that folder's own path may be, by the longest path that the map's clones block holds, to run in the folder the services sit in (the team project in the parent layout, the folder that holds it in the specs layout; from a linked worktree of the team project, the one at its main checkout, whose parent `CLAUDE.md` the lines below are then about too, but in a monorepo the worktree's own; where git names no main checkout, the worktree stands for itself). A monorepo gets no such list, or, where a row of its map holds a clone URL, one without its own folders; where a repository sits directly inside one and git tracks no `.ai/service-folders.txt`, a first line, `not read:`, names that file as the one to commit, and `preflight` prints it before its refusals. It then says whether the `CLAUDE.md` of the folder the services sit in holds the current team block (`team block:`), outside the specs layout a block with another text than the installed kit writes is named and does not count as left, and in the specs layout whether it imports the specs repository's `AGENTS.md` (`rules import: present` or `missing`; no such line for a file that is absent or a link), each one left when it does not. A block that holds no text but headings and comments counts as no block. It also names what stops a session in a service, a second team map beside the services most often (`team maps:`), which counts as left; and, not counted, a present service whose sessions use its own `.ai/` folder for lessons and usage, not the team project's, and outside the specs layout a committed `CLAUDE.md` that does not import the `AGENTS.md` beside it. `parent-claude` shows that `CLAUDE.md` as a diff, with the current team block and, when the file has no such import, the `workspace-import` block above it, and writes it with `--write`, every other line kept; it refuses with exit 2 outside the specs layout and for a file that is a link. From a linked worktree it shows and writes the file beside the main checkout, from that checkout's files. The import line writes each space of the specs folder's name as `\ ` and puts `./` before a name that does not begin with an English letter, a digit, `.`, `_` or `-`, since Claude Code reads the import only so. A name that holds a `#`, a backslash, a white-space character other than a space, or a pair of signs Markdown reads as formatting gets no import line, nor does a specs folder that holds no `AGENTS.md` or is a link leading outside the workspace folder, nor a file whose kit blocks stand where Claude Code may read none, such as below an HTML tag that is still open, nor one with a link definition when the folder's name holds a bracket: `status` and `parent-claude` then say why, with the fix. In doubt an import is `missing`, which costs one more import line: one inside a code block, an HTML block or front matter, one of that repository's `CLAUDE.md`, and one in a form or a place the check does not know. `preflight` lists the files a first commit would hold (`git ls-files --cached --others --exclude-standard`; on a later push with `--branch` it gives their number only, so that the verdict is not lost below a long list), reads every copy that could be sent to `origin` (both copies of each index entry, the index copy and the working copy `git add` would stage; the working copy of an untracked file; every path the push would send with each file's content: with no remote-tracking ref of `origin`, a first push whatever other remotes hold, what the commits of every local branch add or change, and with one, a later push, what the commits that `HEAD` holds and no such ref holds add or change, commits of `main` below the new branch included and other local branches not read; on either, also what the commits a merge in progress brings in add or change, and of a merge commit only what differs from every parent; on a later push an index entry equal to `HEAD`'s, or to that of a merge in progress, and a working copy git finds unchanged are not read, since it does not send them, and an unmerged, `assume-unchanged` or `skip-worktree` one is; a git-lfs pointer with the content it names, from git-lfs's store, also where `lfs.storage` puts it, or from the working copy, and could not measure when neither holds it; text as UTF-8 and, after a byte order mark, as UTF-16 or UTF-32 too; a working copy only when it is a regular file reached through no link, a link judged by its target text and never followed; of each commit the push would send the message and every header but `author` and `committer`, such as `mergetag`, which holds the text of a merged signed tag), fetching nothing in a partial clone, where an object that is not local is could not measure, and refuses a file under a service folder (a folder with a `.git` of its own, at any depth, unless the `.gitmodules` that git tracks names it, a submodule, and one the map names, in a monorepo only with a clone URL, which the refusal then names), a file under `.ai/tmp`, `.ai/handoffs`, `.ai/retrospectives`, `.ai/usage` or `.ai/consolidation-gates`, at any depth, other than that folder's `.gitignore`, a file whose name says that it holds keys (`REFUSED_NAMES` in `secret_forms.py`), a file, a commit's message or header, or the name of a file or a submodule holding a key or a token of a known form (`FORMS` there) or the lower part of an SSH2 or PuTTY key file (`KEY_TAIL` there), a file or a commit's message or header holding an http or https URL with user information or any URL with a password (one whose password, or whose user where it has none, is as a whole a placeholder passes, and so does `changeme` at localhost), holding a value that is no placeholder behind `password=`, `pwd=`, `token=` or `secret=` in the query of an address (the name of a file or a submodule holding such a value too), or holding an absolute home path (an absolute path that passes through a folder named `home` or `Users`, at any depth, on any host and in a URL of any scheme but http and https; a relative path or an http or https address that does so is none, but a value in the address's query is read by itself; in binary content, with a NUL byte and no byte order mark, a drive letter counts only before `Users`, and any path through such a folder counts, a relative one too), more than one local branch on a first push, since it sends exactly one (on a later push a second local branch is not refused), and a detached `HEAD`, whose commits it reads on either push; in the middle of a rebase, `git am`, merge, cherry-pick or revert it says to finish or quit that first. It judges the name of the branch on the host (`--branch NAME`), or without it the local one, for a key or token, and each UTF-8 text that `--text FILE` names, such as that of a pull request, for what it refuses in a file. A refusal gives the line, the oldest commit that holds the problem and a way out, never a value, and each run prints the forms and names it looks for, what it does not find (`LIMITS` in `secret_forms.py`, `_ADDRESSES`, `_QUERIES` and `_WIDE_TEXTS` in `leak_check.py`) and what it does not read (`_NOT_READ` in `team_project.py`, and in a project with a submodule that its commits are not read). A `left out:` line names each team file git ignores, which no member would get, and changes no exit code. Nor does a `note:` line, on a task, a spec, a doc or a `--text` file that names a file only one computer has (in a local-only folder of `.ai/`, or below `~/`) or that holds a mail address (`notes` in `leak_check.py`). Its limits, some of which it prints: it reads neither the name nor the address of a commit's author, nor a tag, nor a commit that only a tag holds, nor the commits of a submodule; a file that a filter of git stores in another form, such as an encrypted one, is judged as it lies in the working tree too, so a first push can be refused for a value that it does not send; a commit of a branch that the host deleted counts as sent until `git fetch --prune --no-prune-tags origin`; it cannot tell an absolute web route through a folder named `home` or `Users`, as an API can have, from a home path, so it refuses one, and a path alias that starts with `@/` and passes through such a folder, outside quotes, too; an absolute home path written straight after a name (after a word in any script, too) or after a closing bracket, behind an `@` or `#` in quotes or backticks, after `~~`, three underscores or a terminal code (one of digits and `;` that ends in `m` or `K`, as a colour code and an erase-line code do, aside), or below a folder whose name holds one of `=`, `,`, `;`, `&`, `:`, `\|`, `<`, `>`, a backtick and a quote or a space (a macOS volume and a space written `\ ` aside), reads as a relative one and passes; a home path written with backslashes and no drive letter, as a WSL share path (`\\wsl$\...`) is, is not found; a URL or a home path in UTF-16 or UTF-32 text without a byte order mark is not found; it compares with what `origin` was fetched from, so what a push address of its own (`git remote set-url --push`) lacks is not known; and after `git remote set-url origin <another repository>` the old `origin` refs stay, and what they hold is not read again until they are removed: `git remote remove origin`, then `git remote add origin <address>`. `where` prints the team project that the folder `--from DIR` belongs to, asked from the team project, from a service or from the specs layout's team folder, a line each: `team project:` (its path, or the worktree's when asked from one), `layout:` (`parent`, `specs` or `monorepo`; a map with a clone URL and no row for a folder of the project itself is `parent`, also before the first clone), `default branch:` (what `origin/HEAD` names, never a guess; when it is not known, or when a shell or git can read its name as more than a branch, how to correct it and in which folder), `docs home:` (a path inside the project: `docs`, or the `docs-home` line of `.ai/team-kit.toml`, refused when it holds a character that does not print or a sign that a shell inside quotes, or git, reads as more than itself (`$`, `` ` ``, `\`, `!`, `%`, `*`, `?`, `[`, `{`, a quotation mark or an apostrophe, typographic ones too), begins with `:` or has a part that begins with `-`, is a name the project uses itself, such as `tasks` or `CLAUDE.md`, names no folder inside the project, or lies in another repository, such as a service's, in `.git` or in a local-only folder of `.ai/`) and `services folder:`, for a worktree the one at its main checkout; from a service whose remote is not the Clone URL in the map, as `status` compares the two, or could not be read, also one `note:` line without an address, since it can be a fork or a repository of no team with the same name; the last line is `where: found`, `where: no team project` or `where: could not measure`, but for a `--from` that is no absolute path of a folder there is only the reason. A service is found by its folder name, as the map spells it, and a worktree by its main checkout. Not found are a repository inside a service, a service folder that is a link and, while the team map is kept in `AGENTS.md`, every service that is a repository of its own; exit 1 then says what was looked at and where to ask instead. It prints paths as UTF-8, letter for letter. Takes the action, `--project DIR` (required; `where` takes `--from DIR` in its place) and, for `parent-claude` alone, `--write`, the only write, and for `preflight` alone `--branch` and `--text`. Contacts no remote and runs git only in the team project, and for `where` in a service whose `.git` is a file (a worktree, a submodule), to find its main checkout; exit 0 ready, 1 something left or refused, or for `where` no team project found, 2 could not measure (a team map or team kit file it cannot read, a service it cannot judge, a team block it cannot compose, a default branch that is not known, a git-lfs content that is not on this machine, a git error) |
| `team-docs` | two reports on the docs of a team project. A team doc is a Markdown file in the docs home with the header lines `- Owner:`, `- Version:` and `- As of:` as a list under its title; `As of` has one entry per service, with the commit that was read and the paths the doc covers (`api 1a2b3c4 src/orders, src/pay; web not checked`), or only a day for a doc about no code. `stale` compares those paths between that commit and the service's default branch, as its clone last fetched it, and gives each doc one verdict: may be out of date (the oldest `As of` first, with the owner and the changed paths), not checked (with the reason and, where there is one, the command that corrects it: the service is not in the team map or not cloned, its default branch is not known, the commit is not in the clone or not on that branch, a path did not exist at that commit or is a link, the clone is shallow or partial, or its `origin` is not the Clone URL in the team map, as `team-project status` compares the two, such as after a fork, or could not be read), describes no code, or unchanged, which is only counted. One change is enough for the first, and what could not be checked is then named too: below the doc's line, each service that changed or was not checked has a line of its own. A link inside a covered folder is not seen: what it leads to may have changed. It says for each service which branch was compared, when its `origin` is not that Clone URL or could not be read, and the day of its last fetch, or that the day is not known: a day counts only when the clone's copy of the branch holds the commit that the fetch brought. It may be older than the true one after a fetch in another linked worktree, and too new after a copy of the folder that did not keep the times of its files, after `git fetch --append`, and after a fetch that was refused because the host went back to an older commit. Takes `--doc FILE` for one doc, by its absolute path or from the top of the team project: the check of a member's own edit, so a missing `- Owner:` or `- Version:` line is then named too, exit 1, beside the verdict; in the list of all docs a missing owner is only shown as "owner not named". `changes --since YYYY-MM-DD` prints the lines of the docs' `## Changes` lists (`- 2026-12-24, octocat: what changed`) from that day on, the newest first, and names each line there that does not read and each doc without such a list; a line or a heading that a day leads is always a change of its own. Both take `--project DIR` (required, absolute, the team project's own top folder) and `--ref REF` (the docs and the team map of that commit or branch, not those on disk; `default` is the default branch as last fetched), and name each file that does not read; each judges the lines it prints, `stale` the header lines and `changes` the change lines. An HTML comment is no part of a doc. A file without header lines is only counted. One with an `As of` line where header lines do not count, below another heading or in front matter, has no verdict: it is counted by itself, and a note names the line. A plain line `As of: <commit or day>` is no header line but the caption that `human-docs.md` asks for above a diagram or a table, so a doc about no code whose header stands in the wrong place and lacks its dashes is only counted as an older file. A code block or a comment that does not end makes the file not readable. The report goes to stdout, notes to stderr. Writes nothing and fetches nothing; exit 0 each file and each line that the command judges reads, also when a service could not be checked, 1 one does not, 2 nothing could be done, as without a docs home |
| `leak-check` | names each key that a commit would keep by file, line and kind, never by its value. Without an option it reads what is staged in the repository of the current folder, or of `--project DIR`: the staged version of each changed file, there only a key that no older version held on the same lines (a key block counts down to its END line, since every one begins alike), and the name of each new file. With `--commits RANGE` (`<from>..<to>`, or `<commit>^!` for one) it reads each commit by itself, its message and the text of a signed tag that it merged too, because a later commit that takes a key out still sends the one that holds it. The finder is that of `team-project preflight` (`leak_check.py`), less the absolute home paths. A text in another encoding and a file that git calls binary are searched as well, the second named without a line; a deleted file has nothing to read, a renamed one is compared with the file it was, and a submodule is named as a repository of its own. The answer says so when the folder lies below the top one of the repository that was read. Writes nothing and fetches nothing; exit 0 nothing found, 1 something found, 2 nothing staged, no commit in the range, no git repository, no file where `GIT_INDEX_FILE` says that the index is, or something that it could not look at and names: a file of more than 20 MB, one that git-lfs keeps elsewhere, a conflict that is not solved (`commit_keys.py`) |
| `hook-check` | whether Core's hooks work on this computer. It starts each registered hook of the copy it stands in once, through the shell and the launcher that Claude Code uses, in a throwaway project that switches the hook on, with one planted call that the hook has to answer, and a guard once more with a command that it has to let through. `confirmed` is printed only when that answer came back, else `unproven` with the reason: a `uv` that is too old or not found, a script that is missing, failed or is not registered, no answer in time, another answer, a guard that refuses the harmless command too. It does not prove that the client calls the hooks. Below the verdicts it says when the client last called the two guards and the session counter in one project, from `.ai/tmp/hooks.log` and the usage ledger there: in that of `--project DIR`, else of the folder in which the command was started, where that is known; an old line changes no exit code. The list in [After an update of the host](../plugins/core/README.md#after-an-update-of-the-host) goes on from there. Writes nothing outside the throwaway folder. Exit 0 each is confirmed, 1 one is unproven, 2 the registration cannot be read |

`brief-check`, `spec-check`, `service-index`, `team-map`, `team-project`, `team-docs` and `board --page`
read a team's workspace for multi-service specs and team projects. Every path they take is absolute, but
for the `--doc` of `team-docs`, which may start at the top of the team project, because
a skill runs them under `uv run --directory` from the plugin's `src/` folder, where a relative
path resolves inside the plugin. `service-index` writes, and only with `--write`: the map file,
the pointer in `AGENTS.md`, and the team block in `CLAUDE.md`, with the import of the team project's
`AGENTS.md` in one it creates. `team-project` writes only with `parent-claude --write`: the
workspace folder's `CLAUDE.md` in the specs layout, with the same block and import. `board --page`
writes only with `--write`: the team project's `PROGRESS.md`. `team-map` and `team-docs`
write nothing.
`brief-check` and `spec-check` write one file, `accepted-findings.json` in the tracked location,
and only with `--write-baseline`, which a person runs and commits through the tracked location's
pull request, where the accepted findings are reviewed. A person can add a `reason` to an entry by
hand, one line of text after its `count`; a run then prints it below the finding, and a write keeps
it. A kit from before the field refuses the whole file, so every member updates first. None of them
contacts a remote.

`leak-check` has a third way to name what it reads beside the two in its row: `--history`, every commit that a
branch or a tag holds and the one that `HEAD` stands on, other people's branches as last fetched. It reads 200 at a
time and says on stderr after each step how far it is; the report comes at the end, uncut, one line for each key in
each file with the oldest commit that holds it. A step that git does not answer, the older part of a shallow clone, and
the branches of a remote that the clone does not fetch are named as not looked at (exit 2, or 1 beside a finding). It
reads neither the stash, nor the message of a tag itself, nor what the host alone still has, such as the commits of a
closed pull request. In all three ways a line
that begins with `note:` names characters that nobody sees in a file that agents look for by its name (`_FOLLOWED` in
`commit_keys.py`), but for those that honest text holds (`_is_ordinary`); it changes no exit code. An address whose
password is as a whole a placeholder passes, and the verdict says how many did and where the first one stands.

`--help` on the command or any subcommand is the authority; the table above is a
map, not a contract. Python 3.11 or newer is required, since the manifest is read
with `tomllib`.

**Pass `-B`** on every command that imports this package. Any import writes
`__pycache__/*.pyc` inside the payload — bytecode git does not track, which
`publish-check` then refuses on, with a failure that names files you never wrote.
A test run imports it too and takes no `-B` of its own, so
`PYTHONDONTWRITEBYTECODE=1` in the environment is the form that covers everything:

```sh
PYTHONDONTWRITEBYTECODE=1 uv run pytest
```

[Authoring a pack, step 3](authoring-a-pack.md#3-verify-it) has the measurement
behind this.

### What `scaffold` will and will not overwrite

It never copies skills and never overwrites an existing seed file, which is what
makes re-running it safe.

| Flag | Effect |
|---|---|
| *(none)* | writes what is missing and keeps every seed file that already exists |
| `--dry-run` | reports what would change, naming each file under what would happen to it, and writes nothing |
| `--force` | overwrites every kit-managed file that differs from the kit's copy, with two exceptions: a file that is a link or resolves outside the project is left alone and listed (see below the table); a spec or hand-off template in `.ai/templates/`, or `.ai/git-stacked-pr-workflow.md`, that differs from the kit's copy (edited, or an older kit version) is kept, and the kit's copy is written beside it as `<name>.kit-new` for you to compare and merge or replace. Kit-managed means everything else the scaffold places under `.ai/` except the state logs, the four registers (`.ai/critical-journeys.md`, `.ai/host-rules.md`, `.ai/release-steps.md`, `.ai/review-rules.md`), and `.ai/.ignore` and `.ai/ruff.toml`, which steer a search and the formatter; today that is the self-ignoring `.gitignore` in each of `.ai/tmp/`, `.ai/handoffs/`, `.ai/retrospectives/`, `.ai/usage/` and `.ai/consolidation-gates/`. An existing `AGENTS.md`, `CLAUDE.md`, state log, register, `.ai/.ignore` or `.ai/ruff.toml` is left alone |
| `--reseed` | resets seed files to their templates, and overwrites a template or stacked-PR page that differs from the kit's copy — it will discard a customized `AGENTS.md`, a customized template, a non-empty `.ai/` log, a filled register or the lines a project added to `.ai/.ignore` to keep a folder shut. With `--docs-home` it replaces a `CONTRIBUTING.md` that begins with the kit's marker line, never a page of the team's own |
| `--diff` | with `--force` or `--reseed` only (else exit 2): after the report, prints a unified diff of each file the run overwrites, or with `--dry-run` would overwrite, as UTF-8 and never cut; line endings, a byte-order mark and the last newline are not compared |
| `--print-skills-index` | writes nothing, and prints the kit's skill index as one marked `skills-index` block, the block `kit-setup` offers to a `CLAUDE.md` the scaffold kept. Beside `--dry-run`, `--force`, `--reseed` or `--diff` it is refused with exit 2 |

In no mode does the scaffold write through a link or to a path that resolves outside the
project: such a file is left alone and listed, with its reason, in the report's last block,
`skipped N file(s) the scaffold would have written through a link or outside the project`. So
is the `CLAUDE.md` that `AGENTS.md` is a link to, whose import would name itself.

Nor does it write over a file that changed while it was at work, because somebody saved, made or
deleted it: it stops with exit 2 and says to run it again. It looks at every file before its first write,
so nothing is written then; where the change comes later still, the report names the files it replaced,
with their diffs under `--diff`, because the next run calls them unchanged.

A message, document or skill that names a scaffold run as the remedy for a kit-managed file
is tested from three starting states: the file absent, present and right, present and wrong.
A plain run mends only the first, so name `--force` for the last, and say that it also
overwrites the other kit-managed files that differ (`--force --dry-run --diff` shows which).
For a template or the stacked-PR page that differs, `--force` keeps the project's copy and writes the kit's beside it, so there the remedy is to
merge the two, or `--reseed` with its cost named. Every test of one such message started with
no file, so all passed while its advice changed nothing in a project whose own copy was wrong.

`--reseed` is the blunt one and it is **not** an upgrade path.
[Migrating to 0.2.0](migrating-to-0.2.0.md) has what to do instead for the
optional family split. The [older migration note](migrating-from-0.1.0.md)
covers the original single-plugin install.

### How the skill reaches the helper

`kit-setup` runs the support package from the installed Core plugin's `src/`
using `uv run --no-project --directory`. It passes the consuming project's
absolute directory as the scaffold target, so changing the command's working
directory cannot seed project files into the plugin cache. Resolve the installed
plugin root through the host's skill location; in a source checkout, the project
environment also exposes the package to `uv run python -m lemmi_ai_kit`.

## Habits for code

For the support package, the hooks, the skill scripts and the shell lines they print, wherever they
read files or a repository the package did not write.

### Code that reads text the package did not write

- **Time it on doubling hostile inputs.** A reader can answer correctly under a green
  suite and still be quadratic, so time it on inputs that double in size (an absent
  closer, a missing key, many openers) and read the ratio: about 2 per doubling is
  linear, about 4 is quadratic. One search that tried every opener on a line with no
  closer took 1.1 s for 5,000 openers and 50 s for 40,000. A lazy capture followed by an
  optional whitespace run, or two optional whitespace runs side by side, is another quadratic
  shape (1 to 3 s for one 30,000-character line, about 30 s for one `service-index` run):
  anchor the capture to non-space characters, take a run whole, and fuzz the rewrite
  against the old pattern before replacing it. Pin each case with a test whose bound is
  wide, seconds of `time.process_time()` against a quadratic minute.
  `(?m)^\s*` is quadratic as well, because it crosses line ends: one scan took 28 s on 40,000 blank
  lines, and 2 ms with `[ \t]*`.
- **Measure peak memory too** (`/usr/bin/time -l`), on an ASCII input and on one with a wide
  character, and set the size cap from the heavier: `ast.parse` took 18 GB in 7 seconds on a 256 KiB
  dotted name, which no time limit saw. After the cap changes, derive again what each crafted input
  raises on every supported Python, and assert the exact reason only where it holds.
- **`ast.parse` can print the text it reads, and it accepts code that the compiler refuses.** From
  Python 3.12 an invalid escape (`"\d"`) makes it write a `SyntaxWarning` to standard error, with
  the whole line when it was given the file's name, whatever the flags (`-I -S -B -E`). For text you
  must not echo, parse inside `warnings.catch_warnings()` with `simplefilter("ignore")`, name only
  the exception's type on failure, and check standard error on 3.12 or newer, because the pinned
  3.11 shows nothing. It takes `return`, `yield` or `await` outside a function, `break` or
  `continue` outside a loop, `nonlocal` at module level, a duplicate argument and `global` after
  use. A shipped script may not call `compile`, `exec` or `eval`, so to ask whether text is valid
  Python, compile it in a child process of the interpreter that will run it, as `BROKEN_CODE` in
  `mutant_run.py` does (about 18 ms a file).
- **In a pattern, keep a part's separator out of that part's own characters** (`[^\s=]+=\S*` for an
  assignment and `[^\s=]*/` for a path): `\S*/` read `SHELL=/bin/` as a folder and took
  `env SHELL=/bin/bash python3` for a shell script, and `\S+=\S*` doubled the time with each further
  `a==`. Test a widened pattern on the nearest line that must not match, and on a long repeat of the
  new part.
- **Read Markdown headings and fences as CommonMark does** (indented up to three spaces, a tab after
  the hashes, setext, both fence characters, in a list item) and refuse what you cannot place: an
  indented changelog entry had escaped a check. Check such a reader against a renderer's output,
  with a planted case for each shape. The same holds below a field you read from a bullet: class
  each line as a renderer does (continued, nested, joined at the margin with no indent), refuse what
  you do not parse, and end a note at its own closing parenthesis, not at the last one.
- **Find a Markdown table by its delimiter row** (cells all `:?-+:?`), never by the first visible
  character of a line: a table may be written without outer pipes (a rule of two `|` a line then
  sees it only from three columns on), and a `|` can stand behind a zero-width space. What follows a
  cut (a blank line, a comment, a wrapped last cell, a row without its leading `|`) is reported,
  never ignored as another table; such a row right under a table is still one of its rows. Strip
  invisible characters only to find the table: the step that resolves names or paths gets the text
  as written, or the hidden character passes. Fire each table checker at a split table, at a lost
  row that another table names and one that none names, and at a lost row of the table that sets a
  score's denominator: only that last loss raised a score, with no message. `practice-fit`'s
  `check_catalogue.py` is the example ("Read strictly" in its
  [format page](../plugins/prior-art/skills/practice-fit/references/catalogue-format.md)).
  A table that a script checks by its number of cells takes no new column for a change of text: add a
  table of its own.
- **A decode error is not an `OSError`.** `UnicodeDecodeError` is a `ValueError`, so a reader that
  answers exit 2 for a file it cannot read catches both. `errors="replace"` is no cure there: a
  UTF-16 file then reads as one with no rows, and the check passes. Found on 2026-12-26:
  `review_core.py --matrix` met such a file with a traceback and exit 1.

### Code that runs git or asks a remote

- **A git call that only reads can start a program the repository's settings name:** `status`
  through `core.fsmonitor` (`--no-optional-locks` does not stop it), a plain `diff` through
  `diff.external`, `diff.<name>.command` or `diff.<name>.textconv`, a `diff` or `status` of the work
  tree through a content filter, and `ls-tree`, `cat-file` or (with a sparse index) `ls-files` in a
  partial clone through `core.sshCommand`. Pass `-c core.fsmonitor=`, `--no-ext-diff`,
  `--no-textconv` and an empty `filter.<name>.clean` and `filter.<name>.process` with
  `filter.<name>.required=false` for each filter the settings name (without the last, a required
  filter such as Git LFS's stops git with exit 128; and never count a file under that filter as
  changed), and set `GIT_NO_LAZY_FETCH=1`. A git older than 2.45 can ignore that variable, so also set
  `GIT_ALLOW_PROTOCOL=_`: it allows only a transport that no git has and that no alias key of a git
  that old can spell, while an empty value still allows an empty name, which the settings can define as
  `alias.remote-`. And pass `-c help.autocorrect=0`, or such a git can take a near name,
  `alias.remote-a`, for the missing `remote-_`. Fire the call at a planted setting of each kind, also
  in a partial clone that lacks an object, once with a sparse index, and read `GIT_TRACE2_EVENT` (its
  `child_start` events), which names every program the call starts, those nobody planted included. On a
  current git the two variables cover each other, so no plant shows that one of them is gone: fire the
  call also through a stand-in for git that drops the first, and through one that writes down what the
  call carries (`tests/test_remind_readme_reads.py` has both).
  Each place in a shipped Python file that starts git has `-c core.fsmonitor=`, in that spelling:
  `tests/test_git_file_monitor.py` finds the places, and one without it goes into a list there with its
  reason. The fetch is off in the calls of the hooks, in `git_objects.py`, in `service_index.py` and where
  `mutant_run.py` reads an old version. It stays on in the others: most of them compare with an older
  version, which a partial clone has to fetch.
  Filters and hooks stay on, since in a person's own checkout they are that person's.
- **A script that runs git in a repository it was not started in drops `GIT_DIR`, `GIT_WORK_TREE`,
  `GIT_COMMON_DIR` and `GIT_INDEX_FILE`:** `git commit -a`, `git commit -- <path>` and any commit in
  a linked worktree hand a hook an absolute index, so the script reads the wrong one there, while a
  plain `git commit` in a main worktree hands it the relative `.git/index`, which works. Test it
  from a real hook under each of these forms, with different files in the two repositories. A script
  that judges what the project's own commit carries keeps `GIT_INDEX_FILE`, but for an index in the
  git folder of another repository or working tree, as `drain_audit.py` does (`strangers_index`).
- **In a folder that should be a repository of its own, resolve its own `.git` first**
  (`git rev-parse --resolve-git-dir <folder>/.git`, which never climbs), and read its exit 128 as
  "could not measure". When that `.git` is an empty folder, holds no `HEAD` or is closed to the
  user, `git rev-parse --show-toplevel` answers for the repository around it with exit 0 (git
  2.54.0), and one check then printed `light` for such a service. A config that git cannot parse
  passes this call and fails the next one.
- **`git worktree list` takes the main worktree's path from the git folder,** so for a submodule, or
  a `.git` link or file that leads elsewhere, it names a folder without the files, and an edit
  beside them went unseen. When the listed path or the `.git` in it is the git folder, and the
  folder you came from is no linked worktree, judge the folder you came from. Test a submodule, a
  git folder under another name and one named `.git`, each with an edit. `unrecorded_work` in
  `review_weight.py` does this and the check above.
- **A path that git lists can be a folder: ask what it is** (`is_dir`, `is_symlink`, a `.git`
  inside), never how it is spelled. `git ls-files --others` prints a clone it will not enter with a
  trailing slash, `git diff` prints an edited submodule with none, and code that opens each changed
  path as a file stops at both. In an ignored listing with `--directory` a folder ends in a slash
  and a link to a folder does not. Never date a repository by its folder's modification time, which
  says nothing of an edit inside it.
- **A script that asks a remote starts the command in a session of its own with no standard input**
  (`start_new_session=True`, `stdin=subprocess.DEVNULL`), else ssh can open the terminal and wait
  there for a password. On a timeout and on any exception, Ctrl-C included, it ends the whole
  process group (`os.killpg`) before it raises again: ssh is git's child, so a limit on git alone
  leaves it running, and the session of its own keeps the terminal's Ctrl-C from the group. It never
  prints the command's error text, which repeats the address, and it says before the wait how long
  that may take. `tips_at` in `tests/check_pushed.py` is the example.

### Code that compares, refuses or writes a path

- **Ask the disk whether a path is inside a folder** (`os.path.samefile` on its existing parents),
  never the spelling: on a disk that ignores letter case, an output path in other letters passed a
  check and 17 files landed in the project. Compare the file itself too when it exists, and plant a
  case that differs only in letter case, in a folder whose name the fixture holds in no case:
  `Docs/a.md` landed in the fixture's own `docs/`, both trees wrote the path alike, and the count of
  1 looked like a defect, where `Guides/` gave 0. A probe that changes a folder's mode needs such a
  name too. List the tree after the write, and read the result only then.
- **In a shell, compare folders with `[ a -ef b ]`, walking up through `<path>/..`,** never by the
  text of `cd -P` or `pwd -P`: bash resolves links, `..` and `//` there and keeps letter case, the
  Unicode form (NFC or NFD) and `/System/Volumes/Data/...` as typed, where zsh prints the stored
  case. A text comparison kept beside the identity check brings the fault back, and a form that
  changes no folder also keeps a profile's `cd` hook out. Compare each candidate so (`VIRTUAL_ENV`,
  `CONDA_PREFIX`, every `PATH` entry): a venv made through a link carries a spelling that the
  session never prints, so build one test where only the venv goes through the link. Fire spellings
  nobody listed too, the path the program really prints (`/private/var/...`, where a test plants
  `/var/...`), and the case where that program fails: an empty path leads to the folder you stand in
  (`dirname ""` prints `.`). To give a script under test its own temporary area, put a `mktemp`
  wrapper first on `PATH`.
- **A rule about the parts of a typed path folds `..` first and reads the typed and the resolved
  path.** `os.path.abspath` folds `..` and `Path.absolute()` keeps it, so that tidy-looking rewrite
  refuses `scaffold ..` run from inside `.ai/`, and ten test files stayed green on it: give each
  such check a control that starts inside the refused folder and walks out. The resolved path alone
  let a `.ai` pass that was a link to a folder of another name, and 20 files were written there; the
  typed path alone misses an ordinary name that leads into a `.ai`. Plant one link in each
  direction. The error prints the typed path, and where it leads when only the resolved one breaks
  the rule (`_cmd_scaffold` in `cli.py`).
- **A writer moved to a temporary file plus `os.replace` keeps only what its code copies back,**
  because the replace makes a new file. Its spec decides each of these, and a test covers each one
  kept: the mode, the refusal of a read-only file, the owner, ACLs, extended attributes, hard links,
  a folder that refuses new files (it now stops a write that an in-place write made) and a Ctrl-C
  (`except BaseException` for the clean-up, because the temporary name holds the process id and no
  later run removes it). `write_whole` in `whole_file.py` keeps the mode and the refusal, cleans up,
  and swaps with `swap_in`, which a new writer calls too: it waits out a program that holds the old
  file for a moment.
- **A command that rewrites a person's file gives `write_whole` the bytes it read there (`was`),** taken
  before anything else that it reads of the file, since an editor stands open while a command works: a
  save in between then stops the write, with exit 2 and the advice to run again. The bytes of a later
  read hide such a save: the team map was read for its rows, then the services, then the map once more
  for the write, and a cell that somebody filled at any of 23 of the 26 moments at which that run opens a
  file was gone without a word. `tests/test_saved_meanwhile.py` changes the file at an exact moment of
  each such command, and a new one gets its case there.

## Tests that read every shipped file

A targeted test run that picks the files naming the paths an edit touched leaves out the
tests that read every shipped file by surface, not by name. New skill, reference, doc or
ledger text can fail one of them whatever the edit is about, and a sentence that no test
pins can still be read by one. Those tests carry the pytest marker `whole_surface`: each
belongs to a scan of a whole surface of the repository (every published or shipped text file,
every contributor document, or every support-CLI module, hook and skill script) that fails on
what any one file holds. A module built around such a scan carries the marker on every test it
holds. Where the scan is one test of a larger module, that test alone carries it, as the guard
in `tests/test_spec_check.py` that fails on a plan's id in that shipped Python. A new
scanner joins the set by putting the line `pytestmark = pytest.mark.whole_surface` after its
imports, or `@pytest.mark.whole_surface` above its one test, so the command below picks it up
and no list here needs a new line. `tests/test_whole_surface_marks.py` fails on a scan it finds
without the marker; its docstring says which scans it follows and names some it does not see.

One of them, `tests/test_legacy_buffer_instructions.py`, reads every file git tracks under
`plugins/`, and AGENTS.md, and fails on any line that names the legacy learnings buffer's
path beside a word of the `append` family (the detector `lint learnings` uses for its note
on a project's AGENTS.md), because lessons now go to the store, one file per task under
`.ai/learnings/`.

After any Markdown change, and after writing skill, reference, doc or ledger text or a line
of shipped Python, run the marked tests together before it is approved or committed.
A run of just the six
files by path took 22 seconds on 2026-12-04, where the full suite took more than 11 minutes
on the same machine; on 2026-12-09 the marked run (six modules) took 9 seconds and the full
suite 3 minutes 43 seconds, and on 2026-12-10, with two more modules marked, the marked run
took 10 seconds. The full run confirms rather than discovers. Point `--basetemp` at a folder of
your own outside every repository, with its path written out and short (a long one breaks the
Windows path limit). The root `conftest.py` removes it after a green run; a red run keeps it to be read,
and pytest empties it when the next run starts. A run beside another takes its own folder, and no
`rm -rf` is given a shell variable (the `orchestrate` skill's `references/scratch-cleanup.md`,
section 5). Write the real path of your own scratch folder for `<scratch>`:

```sh
PYTHONDONTWRITEBYTECODE=1 uv run pytest -q --basetemp <scratch>/pt-marked -m whole_surface
```

Checks that ran none of them (per-edit scripts, or a test run picked by path) let a
failing text through at least four times between 2026-11-28 and 2026-12-02, and each time
a full run or a cold read's run found it, so the first full run on the integrated tree
stays (see "The CI gates" in [AGENTS.md](../AGENTS.md)).

`uv run python -B tests/affected_tests.py [<base>]` prints the files of a targeted run. When your branch stands on another one that is not merged, `<base>` is that branch: without it the lower branch's files count as yours, and
often force the whole suite. It follows a changed file to the tests that name or import it, step by step, but not through `cli.py`, which imports every command: a test that only starts the command line is not named when a
module changes, only when `cli.py` itself does. Nor is a test that starts a command of two words, such as `lint body` for `body_lint.py`, since it holds no name of the module, nor a test for a data file
that only a program reads under a name no test says. Search for those by hand. A changed skill also brings `tests/test_upstream_sync_notes.py`, and a bundled program the tests that name its folder. Its log goes to standard error: the tip and whether its tree is clean, the base by name and commit, the commit of the script, and each file with the
reason. For a hand-over commit first, then keep the log with the run's own lines: put the pytest command of [AGENTS.md](../AGENTS.md) into `{ …; } > <scratch>/area.log 2>&1`.

By hand, search `tests/` and `plugins/**/test_*.py` for each changed file's base name
and each touched skill's folder name (a search by path found 15 of 56 test files), and add the
marked tests. Two kinds stay hidden from that search: a test that reaches the file through a helper
module, and practice-inventory's `test_source_kinds_commands.py`, which scans the whole Prior Art
pack and carries no marker (pytest collects `tests/` only, so a new test that scans a pack from
inside it needs a line here). After you edit a TOML or JSON data file, load it with its parser at
once; after `docs/upstream-sync.toml`, run `tests/test_upstream_sync.py`. Before you add an option
to a kit parser, search for an existing option's name and change every table that mirrors them in
the same patch. A new subcommand also needs its `[[commands]]` row in the registry, which
`tests/test_registry_ids.py` checks and the marked run does not, and a new module that imports
`find_program` moves the binding count that `tests/test_program_lookup.py` pins: name both files in
the task or the brief.

### What these scans refuse

What some of them read, and how each has failed a change:

- After a README edit, run the marked tests together with `tests/test_readme_counts.py` and
  `tests/test_handoff_template.py`, which name the README without scanning the whole tree, then the
  full suite, which stays the authority. Keep a number out of the four words before "skills" in a
  diagram label.
  After you add or rename a heading, list the headings' slugs and look for a repeat: GitHub ends the
  second one's slug in `-1`, so a link to the plain slug opens the first, and the doc tests pass it
  (a planted repeat passed all 34). Your reading is the only guard: a test for it was closed as not
  built on 2026-12-17, because no link pointed at a repeated heading.
- `tests/test_doc_references.py` reads every inline code span in the README, `docs/faq.md`,
  `docs/working-as-a-team.md`, `docs/workflows.md` and `docs/patterns.md` whose
  whole text is lowercase words joined by hyphens as a skill name, so a support-CLI subcommand
  written alone fails it: write it with an argument or a flag inside the backticks, or in prose.
  In every document it scans, it also reads a span that holds a slash and opens with a folder
  tracked here (`.agents`, `docs`) as a path of this repository. An adopter's path there fails as
  one "that does not exist", which hides the remedy: give it a placeholder segment
  (`.agents/skills/<name>`), and run the module before the wording is approved. A path under `.ai/`
  or `.claude/` passes in any form.
- `tests/test_printed_commands.py` parses an inline span that opens with a kit subcommand. Check each
  such span against it before the text is approved, the spans a Documentation Impact row plans to
  write included: "no test pins this sentence" does not mean no test reads it.
  In a shipped file it also refuses a script call in any form but the one `tests/script_form.py`
  holds. So check the commands a design prints, the fallback above all, before builders copy them: a
  fallback in another form (`python -I -B`, `env -i`) goes into prose, never into a span or a fence
  with the script's path, and the old `uv run --no-project` form is refused in prose too. Another
  skill's script is called through `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/scripts/`, and the support
  CLI only in the form the test's docstring gives. It reads a script's usage text as well: a command
  broken after `env -i` fails there, because its next line opens with the assignment `PATH="$PATH"`.
- `tests/test_assignment_led_commands.py` fails on a code span or block in a shipped Markdown file
  that opens with a `NAME=value` assignment before a command: write the assignment as a bare `X=1`
  beside the command.
- `tests/test_markdown_structure.py` builds its surfaces from `git ls-files`, so a new untracked
  reference passes it blind: run it again after the commit, in a fresh clone with its own
  `uv sync --dev`, and check its surface counts the new file.
  In a clone that commits nothing, run `git add -N` on new files before the marked run and before
  you cut the patch: `git diff <base>` leaves an unlisted file out. In a merge, `git add` the
  resolved files before the marked run: git lists an unstaged conflicted file once per stage, and
  `tests/test_content_safety.py` then fails with "the enumeration is reaching outside the payload",
  which names a wrong cause.
- A builder's own tests do not see what these scans refuse, so the brief says it: one 40-second run
  found six kinds of leak, and each costs a gate cycle. A shipped script and its test hold no id of
  a plan, a decision or a review (`AC-08`, `D1`, `R3`), and a plant's label is a word, not such an
  id. Build a forbidden shape that a test plants from two parts. A path in a fixture or an example
  is neutral, or a placeholder; the support package stands at `${CLAUDE_PLUGIN_ROOT}/src/` in
  shipped text and below `plugins/<pack>/` in this repository's documents. In a string, no key or
  word stands with its colon right before an escaped newline (`"Rows:\n"`): `tests/test_assets.py`
  reads that as a drive-letter path.
- A builder in a `git archive` export cannot run the marked tests that read git until the export is
  indexed: `git init` and `git add -A`, with no commit, in a scratch copy outside every repository
  are enough, because those tests list their files with `git ls-files`. Never index the tree you
  deliver. A test that reads `HEAD` or tags (release entries, the version source, publish) still
  cannot measure there: run it in a clone. Compare the failure sets of the old and the new tree, and
  report what could not be judged to the first integrated-tree run.

## Writing tests here

Traps met in this repository's own suite; each cost a red run or a false green.

- `subprocess.run` raises `FileNotFoundError` for a missing `cwd` as it does for a missing program: a
  handler checks that the folder exists before it prints "git is not installed", and a test plants
  both causes.
- A new scan that reuses another scan's file list inherits its exclusions: read the enumerator's
  docstring and exclusion list against the new check's claim, plant the known positive in an
  excluded tree too, and have the test hold the number of files read against a floor. A set taken from a
  hand-kept list is checked against an instrument of another origin, never against the list. What a
  checker prints of its own reach is in `fixture-design.md` (`post-task-review`), section 4.
- Before widening a scan, measure every file it will read and derive both counts; exempt a file by
  name with a reason and a test that it still holds what it was exempted for, since a whole-file
  exemption hides every later hit in it (the same section: print what it hides today), and put an open
  threshold to the person at the gate.
- A test that ties a sentence to a config value holds the design rule behind the sentence, not
  today's value: read the next planned change to that config in the spec or the roadmap, and plant
  it once to see the test still pass. Comparing every CI cell's Python with `.python-version` would
  have failed at the planned 3.15 cell; "each cell changes one thing from the gate job" passed it
  (`_report_job_findings` in `tests/test_ci_workflow_policy.py`).
- Write a test stand-in as `(first, *args, **kwargs)`, so it pins the behaviour it fakes and not the
  signature; when a brief freezes tests, name the stand-ins a new parameter will force open.
- A stand-in for a program, such as a git that writes down its call, is written with `stand_in`
  (`tests/stand_in.py`). It starts on Windows too, where the kit's lookup takes an `.exe` alone and a
  script was skipped. Code that compares, refuses or writes a path is tried under each other name of its
  folder that `other_names` gives (`tests/spellings.py`): a link to it, a link above it, other letters,
  the short Windows name.
- A test that expects a could-not-measure exit names its stop line (its file or its words): a
  catch-all crash handler's `error: could not measure: unexpected` line otherwise passes it.
- Start a recorder of opened files after the setup, and take its positive precondition from a file
  that only the function under test opens. The search that finds the team map opens each service's
  `AGENTS.md` itself, so "the recorder saw `orders/AGENTS.md`" passed with nothing opened by the
  function, and a mutant that opened that very file stayed green. Expect the exact set of opened
  files, an empty one included (`judged(block=...)` in `tests/test_service_index.py`).
- Before the first run, scan a large test file for top-level names bound more than once (functions,
  classes, assignments): a new module-level name silently replaces an earlier one, and 42 unrelated
  cases failed only at run time.
- Before adding a note or finding to a lint, list every test file that runs it and grep them for
  whole-list assertions (`== []`, an exact message list) and for text the new rule matches: a
  report-only note never changes the exit code, yet turns those tests red.
- A guard or builder of your own skips an ignored folder only for a path the pristine tree lacks (a
  name-based skip hid a tracked fixture under `node_modules`), and a new builder or checker runs over
  every input it will meet, not only the first wave's, before the first dispatch.
- `tests/test_spec_check.py`'s plan-id scan reads shipped sources and skill scripts, never `tests/`:
  scan a new test file's added lines for plan ids yourself, with a planted id the scan must catch.
  Its `EXEMPT_SKILL_SCRIPTS` binds whoever next edits an exempt script: read it before planning such
  an edit, and plan the rewrite of that script's plan ids and the removal of its entry in the same
  change.
- `tests/test_publication_hygiene.py` refuses the name of Python's console-encoding variable in
  every tracked file but the few on its allowlist. A test that sets it builds the name from two
  parts, as `tests/test_landing_gate.py` does, or goes into a listed file, whose reason there you
  extend; any other text describes the variable. When a spec plans a test that sets an environment
  variable, search that module for the name while you write the file table.

### Plants, timings and pytest's own output

- `pytest -rs` replaces the default `-rfE` (or the `-r` option a pytest configuration sets), so the
  short summary lists no FAILED line: write `-rfEs`, and read a "0 failures" taken from a log only
  after its summary line agrees.
- A script that reads pytest's text matches one or more underscores round the title of a failure
  section, allows words between an outcome and the test id, and checks what it read against the exit
  code and the counts on the last line. A long test id leaves one underscore on each side: a pattern
  for five or more read 2 of 48 sections and nothing said so, so compare the sections with the log's
  `FAILED` lines before you quote a figure. When a fixture's setup error is the expected failure,
  pytest 9.2.0 prints `XFAIL at setup of <file>::<test>` where 8.3.0 and 9.1.1 print
  `XFAIL <file>::<test>`, so a pattern for the older line reports that true result as missing.
- When a comment or docstring says what an earlier check guarantees, read that check's exemptions
  and early returns, and plant the input that slips through.
  One copied from a sibling test carries the sibling's facts: before the commit, check each factual
  clause against the new subject, with a grep for each platform, tool or file it names. A copied
  docstring named Git Bash, which the new test's reference never mentions, and every gate passed it,
  since none reads what a docstring claims.
- On macOS and Linux a file name over 255 bytes plants a real path error with no monkeypatch; give a
  test that rests on one system's errno a `skipif` marker naming the system.
- A guard for deep nesting nests a million levels, far past every measured limit, and first asserts
  `pytest.raises(RecursionError)` on `json.loads` of its text, so a Python that reads the text fails
  at the premise. From 3.14 the parser refuses by the stack used, not at a count: one Python on one
  Mac stopped at 130,747, 130,748 and 130,776. Cite a measured limit as "about".
- A skill's test file is one id of `tests/test_skill_script_tests.py`, which runs each such file in
  a process of its own, so tests added to it move the suite's pass count by 0: reconcile a count
  against the wrapper's ids, or run the skill's test file on its own.
  The wrapper also fails a file that "exited 0 but no test passed", so one whose every case needs a
  shell or a tool that one platform lacks fails there alone, in a Windows cell that blocks nothing,
  while macOS and Linux stay green. Add one case that reads the shipped text without that tool ("the
  fence's body is one line and holds both placeholders"), and count it in the plan's checks.
- Calibrate a timing threshold in the process that applies it (pytest, with the suite's heap), and
  name the harness beside every figure: linear readers read wider under pytest than standalone.
- Test a race between a listing and a stat at its exact moment, without threads, sleeps or mocks: a
  driver run as `python -c` installs `sys.addaudithook` (it sees each `os.scandir` with its path) or
  `sys.setprofile` (each `DirEntry.is_file`), changes the file at that moment, and runs the unchanged
  script with `runpy`. Assert that the change happened, so that a hook that stops firing turns the
  test red. Keep it for a window that a real run hits too rarely (`tests/test_watch_workers.py`).
- To fire a check at a known positive inside real tests, plant through a throwaway pytest plugin
  (`-p`) that registers a changed module copy, never by editing a tracked file.
- A project planted for `audit-skills --fail-on minor` or `major` gives each hand-written skill the
  frontmatter the audit asks for, `metadata.type` above all, and the files its links name: without
  them the plant's own MAJOR sets the exit code (two plants exited 1 for that, not for the NOTE
  under test). Read the findings before the exit code, and run the same plant at the base: only a
  difference between the two runs is about the change.

### Git, the environment and the clock in a test

- pytest builds a higher-scoped fixture first, even before an autouse fixture of a lower scope. A
  fixture that redirects shared state (an environment variable, a folder) must lower the scope of
  every fixture that already touches that state, or have it ask for the redirecting fixture by name;
  show the fix with a count of what is left in the real location, on the base and with the fix. The
  context manager is `pytest.MonkeyPatch.context()`, not `pytest.MonkeyPatch()`.
- A test that commits and then clones a local path passes `--no-local`, or clones a `file://` URI
  with `--depth 1`: a local clone hard-links the objects, and one such test raced git's
  housekeeping.
- Set `GIT_OPTIONAL_LOCKS=0` only around commands that must not write a shared checkout, never for a
  test run: a control in `tests/test_close_state.py` needs git to rewrite the index. Run pytest with
  `env -u GIT_OPTIONAL_LOCKS`.
- `tests/conftest.py` starts every test under `tests/` with git's setting `maintenance.auto` off,
  because git runs its own maintenance in the background after a commit and the lock file of that run
  appears between two snapshots of a test; the setting does not reach a test that drops the `GIT_*`
  variables, nor the repository that receives a push.
- A test that runs git on a temporary repository drops every `GIT_*` variable for its fixture and for
  the code under test, then sets `GIT_CONFIG_GLOBAL` to an empty file and `GIT_CONFIG_NOSYSTEM=1`. It
  first plants a refusing `core.hooksPath` and a wrong `GIT_DIR`, or nothing shows the isolation gone:
  copy `isolated_git` in `tests/test_release_entries.py`.
- A run of `tests/` starts with an empty home folder of its own, one for each process side by side. Its
  tests share it, and what one leaves there the next one finds: a test that writes to a home plants its own. `tests/conftest.py`
  points `HOME` and `USERPROFILE` there before pytest loads a test, takes out the variables that lead
  to settings past a home (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `XDG_CONFIG_HOME`) and, because uv looks
  below the home on Linux and macOS, hands on the real `UV_CACHE_DIR` and `UV_PYTHON_INSTALL_DIR`. A uv
  that is a version manager's shim finds no version under the new home: put the real program first on
  `PATH`. On Windows the settings below `%APPDATA%`, uv's and pip's among them, stay the person's. So a
  test that plants a home of its own sets `HOME` and `USERPROFILE` and nothing for uv. A line that
  clears the environment (`env -i`) still has to pass `UV_PYTHON_INSTALL_DIR` on: without it such tests
  skipped and the run stayed green, so compare the count of skips. A test that clears the environment or
  `PATH` can pass here and fail on CI, whose uv keeps its Pythons elsewhere: run it once with another
  Python first on `PATH`. A test that has to know the person's home
  reads `PERSONS_HOME`. What a test does to the environment is put back after it. A pack's test file that
  you run by its path gets none of this.
- In CI's job `checks` a skip for a reason that `_SKIPS_IN_CHECKS` in `tests/conftest.py` does not hold
  turns the run red, because a test that stops for want of a program left that job green. The list goes
  by the reason's words: a test for Windows alone says so with the words that are there. A skip inside a
  pack's own test file is not seen, since that file runs in a process of its own.
- A test waits for what it expects, in a loop that ends at a time, and never for a set time. Work of its
  own process it times with `time.process_time()`, or it counts the reads (`CountedReads` in
  `tests/reader_timing.py`): a full computer stretches the time on the wall. `tests/test_waits.py` holds
  the number of places in each file that do otherwise and refuses one more; where only the wall shows what
  the test is about, such as the time of another program, raise the number there and say why.
- In a `parametrize` list pass a function that reads the clock, never a time: the list is built at
  collection, so "an hour ahead" had passed when a slow suite reached the case. To check one, set
  `time.time` back during collection only.
- The temporary folder's name and the locale are inputs to a test. Pin a path encoder with a
  written-out path, put a blank in each folder that fills a placeholder, and test an `LC_ALL=C`
  command under a UTF-8 `LANG` with names that sort differently there (`bindings.md`, `README.md`);
  where the system lacks that locale, `sort` falls back to C order and the test shows nothing. Run
  the file once with the temporary folder under a dotted path, and never name a planted store with
  the function under test.

## Mutants and planted controls

A red run on the old code shows that a test can fail, not that it fails for its case's reason.
These are the ways a mutation run or a planted control here read as proof while proving nothing.

- Fire a case's tests at one mutant per reason, and list each acceptance criterion's decision points
  (each condition, sort key, counted surface) with a one-line mutant for each, beside a control
  mutant that must be killed and an anchor that must match once. An anchor that misses is reported
  NOT APPLIED, never counted as killed. A fixture that holds one of a thing (one document, one
  same-day sibling) pins nothing about two: vary each count a decision point reads. Derive each new
  case's verdict on the base from the base's code path, and pin every case that passes there with a
  mutant that fails it: 8 of 25 new cases in one build passed on the old tree.
- Run a mutation pass over the lines a fix round adds, not only over the first patch: mutate every
  slice or range offset, and plant the adjacent case with no separator between the parts.
- `-x` names only the first failing test, usually an older one: for each mutant a new test must kill,
  run the new test ids alone and record which fail.
  A mutant that survives a `-k` selection speaks of the selection only: run each survivor on the
  whole test folder before you report it.
- A mutation script requires the old text to occur exactly as often as intended (once per site) and
  compares any sibling that holds the same line with its pristine copy after each run.
- A mutation harness asserts, in the process that runs the tests, that the module under change came
  from the copy it edits: an editable install imports the work tree unless the copy comes first on
  `sys.path`, and a copy with the original's `.venv` linked in tests the original. Run a no-op
  control mutant first; a control that fails means the instrument is wrong.
  Copy the whole pack, or all of `plugins/`, never one skill's folder: a skill script's test may
  read `hooks/`, `src/` or a sibling skill, and nothing in its name says so. Run the unchanged copy
  first and stop with an error on a red baseline, or every mutant reads as killed (one such copy had
  61 red tests, and 17 "killed" verdicts were thrown away). The shipped runner does both:
  `plugins/core/skills/post-task-review/scripts/mutant_run.py` copies the project it is given and
  exits 2 on a red or empty baseline; `references/fix-rounds.md` there, section 2g, shows the call.
- uv keeps the installed editable build while `pyproject.toml` and the lock are unchanged, so a
  mutant of the build hook looks harmless: sync a fresh copy or pass `--reinstall-package`.
- For each argument a function passes on unchanged (a path, a scan, a derived list), write a fixture
  on which its two possible variants print differently. For a rule with two keys or two orders, and
  for each plausible wrong rule, fix the field it reads so it gives a result no other rule gives.
  The first wrong rule to name is today's code extended to the new input. When a builder's test
  replaces an approved case's plant, treat the replaced reason as uncovered.
- Run each mutant against the base's own tests first, and write its predicate over the exact set it
  loosens: a mutant that turns an existing test red changes more than its target.
  In a test that loops over clean probes, a mutant that flags everything stops at the first probe
  that matches and proves nothing about a later one. Loosen the filter for that probe's case alone
  (a table row counted as a command), run it on the text before and after the fix, and read which
  probe the message names. The pair is the proof: green on the old text, red on the fixed one at the
  changed probe.
- Record each mutant's failed node ids and diff their union against the new ids, so a case that no
  mutant fires is named.
  Key each case by an explicit `id=` or its parameter values, never by pytest's positional id: a row
  put into a `parametrize` list renumbers those after it, and 16 ids read as new where 3 were.
- When an expected exit code equals today's exit for a different reason, the case asserts the
  message, and today's message goes among its must-nots.
- A timing test that also checks results asserts the elapsed time first, and its planted slow
  version must fail on the time assertion.
- Where one refusal can be raised in two places, run the mutant that widens the later catch with
  every lower-level case deselected; a survivor needs a case at the level that reaches it.
- Fire each planted file at the base's command while the case is written, and take a "before" text
  from a run of the base tree, never from reading the code: code that runs earlier can refuse the
  plant, and a coordinator once accepted a change on a guessed "before".
- A mutant counts as caught only when its guard's case fails with that guard's message and the clean
  case still passes: a mutant copied out of its script's folder failed every case at a relative path.
  A test that scans the folder it lives in reads its own literals first, so a weakened copy can fail
  at the scan, before the assertion it was aimed at, and a caught mutant reads as a miss. Name the
  message or the `path:line` the case will really give, or split the literal so that no source line
  holds the whole form, and build plants at run time.
- When a plan or a commit rewords a printed line, search for the old wording in the same step, as
  [Searching for the old wording](../plugins/core/skills/post-task-review/references/rule-text-review.md#searching-for-the-old-wording) says, every instrument that reads printed output included, `tests/` and `.ai/improvement-hypotheses.md` among them (a
  pending hypothesis counts runs by the old line and would read zero with every test green), keep the
  line or change its readers in the same change, and keep firing controls that expect a named reason,
  not just a count. Before a printed command moves, search the pack for the title of the section that
  prints it, not for the command, and answer for each text that sends readers there. When a skill's
  text is reworded, search the changelog entries and sync notes of the same change for its old size
  words ("one sentence", "3 lines").
- Fire a compliance counter at a hand-labelled sample of real records in both directions, write each
  count's scan surface beside it, and have an independent reader re-derive the figures.
- Show a test that reads git red on a `git clone --no-local` of the base: in an export the run fails
  for lack of git, which looks like the red it wants.
- When code guards against one platform's failure, find an input whose output differs between the
  guarded and the unguarded code on the machine where the suite runs and on CI.
  A branch that a missing program selects can be forced in a scratch copy: put the other system's
  program on the `PATH`, and assert that the first program's name is gone from the command. macOS
  ships `/sbin/sha256sum`, outside a test's `PATH` of `/usr/bin:/bin`, so the Linux form of a
  `shasum` line ran here. That shows the changed words and the list's format, not GNU's program: the
  Linux run in CI stays.
- `patch -p1` in an export that already holds the patch reverses it and exits 0: give each reader its
  own export with the patch applied, check `patch -R --dry-run` passes, or brief `--forward`.

## Load and disk

- Never run a test file beside a gate's pytest, whose own run is the load (a 120 s subprocess timeout
  fired, and the gate took 1,398 s against 918 s quiet); read a timeout-only failure as load, re-run
  that case alone, and owe a clean rerun of the gate.
- Before calling a long background run hung, read whether its log still grows, compare its elapsed time
  with its CPU time, and look at the machine's top CPU consumers. Two suites side by side look stuck
  while both advance: run one whole suite at a time, and leave another session's run alone. A Mac that
  slept leaves the same picture, because a run's own timer stands still in sleep (pytest's from 8.4 on):
  two runs that timed themselves at 49 s and 85 s took 23 and 14 minutes. When the wall time far exceeds
  the timed work, read the power log before you blame load or a lock, and start every long local run with
  the Mac kept awake: both commands stand in
  [sleep, reboots and power loss](../plugins/orchestration/skills/orchestrate/references/limit-recovery.md#sleep-reboots-and-power-loss),
  and `caffeinate -i -w <pid>` keeps it awake for a run already going.
- A test that takes longer than five minutes prints its stack into the log and goes on
  (`faulthandler_timeout` in `pyproject.toml`), so a run that seems to hang says where it stands. Side by
  side the name right before `Timeout (0:05:00)!` is that of another test: read the stack below it.
- A test that hangs ends after 20 minutes and is named (`timeout`, in the same place): on Linux and
  macOS it fails and the run goes on. On Windows its process ends, and with it a run in one process; side by
  side a new process goes on with the tests that are left, and the summary says `crashed`. Two hangs the limit
  does not end: the clean-up of a test that has failed already, and on Windows a single call that holds the
  interpreter, such as a pattern that tries without end. End such a run by hand; the stack after five minutes
  names the line. A program that a test had started goes on there after the limit and holds the run's
  folder: end it, or the next run that is given that folder fails at its start. A limit for the whole run
  is yours to set (one hung for about three hours at low CPU): put `timeout <seconds>` in front, and pass
  pytest `-v`, because `-q` writes only a dot when a test ends. macOS 27.2 has
  `/usr/bin/timeout`; an older one was not checked. Rerun a single failure alone before you call it the
  patch's.
- To compare runs, take the duration each one prints as its cost, never the difference of two `date`
  readings across a wait. A time you promise to a waiting person comes from stamps that your own gate
  script writes right before and after the command, on a Mac kept awake: pytest printed 728 s where the
  process took 44 minutes 46 s, cause unknown. Estimate gate time from a run under the current load: the
  full suite took 59 minutes with four other sessions busy. Before you write that a test ran inside a
  run, list what that run selects (`--collect-only -q` with its arguments): a run with
  `-m whole_surface` holds only the tests that carry the marker.
- Start any run that may outlast the Bash tool's foreground limit with `run_in_background` from the
  start: a run the tool moved there after the limit ran about 25 times slower.
- `PYTHONDONTWRITEBYTECODE=1 uv run pytest -n <half your cores> --dist loadfile` spreads whole test files over several processes, with one summary at the end; two tests of one file never run at the same time. Each run
  prints `<n> of <m> collected tests have a result` and turns red when one has none (`tests/conftest.py`). Do not write `-n auto` beside other work: it takes every core.
  Do not leave the variable out: `-B` does not reach the processes, and a cache file that one test leaves in `tests/fixtures/` turns `tests/test_publication_hygiene.py` red.
  Start a run in the foreground or through the host's background option, never with `&`.
  A bash script that starts several pytest runs with `&` needs `set -m` at its top: without it each run ignores
  the interrupt signal, and so does each program a test starts. The interrupt test in
  `tests/test_check_pushed.py` failed in every such run until it set the signal itself: three tasks met
  it, and one recorded it as a timing test. When a test fails in every parallel run
  and passes alone, run it once in the foreground and once with `&` before you call it flaky. A runner
  that is not bash sets `signal.signal(signal.SIGINT, signal.default_int_handler)` before pytest
  starts. Read `df -h` first: a green run removes its own folder (the root `conftest.py`), a red or killed one
  stays until you remove it.
- Keep every `--basetemp` and scratch work folder outside every git repository, the workspace's
  included: tests that assume no repository above their folder fail inside one (25 and 29 failures
  recorded), ruff reads no file there and passes, and `git ls-files` answers for the parent. A run of
  `tests/` stops there by itself, exit 4, and names the repository. It empties the folder it is given at
  each start, and stops in the same way at one that holds files which no run made. For any other work check
  that `git -C <folder> rev-parse --is-inside-work-tree` fails before the run. In a folder that has
  to sit inside one, run ruff and anything that uses `git ls-files` only in a `git init` copy with
  its files added, or on files named by path, and watch a defect planted there fail first.
  `GIT_CEILING_DIRECTORIES` set to the folder's parent stops git's upward search (set to the
  folder itself it does not for a command run in that folder) and changes nothing for ruff.
- When a run or a gate fails with an error that names no test ("lost sys.stderr") or with setup
  errors that name a folder pytest cannot create, run `df -h` before looking for a test defect, and after a full-disk window re-check what was written in it
  (`git fsck`, `git bundle verify`, `cmp` against the originals).
- Make the removal of scratch folders a checkable close step and size them on disk: 477 folders took
  about 32 GB in seven days. A script that builds a repository copy per case removes it once the
  case's verdict is written; a stand-in bare remote can name the source clone's objects in
  `objects/info/alternates` instead of holding a copy of the history.

## Checking a skill script a gate leaves out

The skill scripts and hooks are in every gate they pass. A gate leaves one out only by
naming it, by its own path, in that gate's list in `pyproject.toml`: basedpyright's
`exclude`, `[tool.ruff.lint] exclude` or `[tool.ruff.format] exclude`, each list headed by
a comment that says which entries are data and which are debt.
`tests/test_type_check_surface.py` asks each gate which shipped scripts it reads, on a
planted copy, and fails when one is left out by anything but an entry equal to its path,
when a named script passes its gate, or when an entry names a file that is gone.

The project run says nothing about a named script, and the two tools behave differently
when one is given by path. `uv run ruff check <script>` and `uv run ruff format --check
<script>` still read it: the check reported both errors planted in a copy beside the
scripts. `uv run basedpyright <script>` printed "0 errors, 0 warnings, 0 notes" for a
planted `int` holding a string, and again for a named script that a strict config faults,
so its zero for a named script is blind: never quote the project run's zero for a file a
list names. To type-check one, run basedpyright with a temporary config whose `include`
names it, whose `exclude` is empty and whose other settings are `pyproject.toml`'s, at the
base and at the tip, and compare the two lists. With such a config it found 32 errors in
three flow-mapping scripts, the same 32 before a linting round and after it.

Before a branch is frozen, compare the changed files (`git diff --name-only --no-renames <base>`) with
the three lists, check each one that a list names by its path at the base and at the tip,
as above, and plant one error to show that the comparison can see it. Run the changed files'
tests on the newest Python too, with the last command of the list in `AGENTS.md`: CI's job
`newest-python` blocks, and the other local gates run the pinned Python. One branch's green
gates were read as the whole of CI until the last review step: 6 of its 39 Python files
stood on a list, and one held 28 new type findings.

To take a script off a list, fix it until its gate passes it given by path (the temporary
config for basedpyright), then delete its entry in the same change: the test fails while
an entry outlives its debt.

A copy-ready code block in a skill or reference must pass the gates its pack names for adopter code:
extract it and run them before it ships. One block, proven at run time, still held a type error.
Read the error count, because basedpyright exits 1 on warnings alone.

## The Mac agent shell

On the maintainer's Mac the agent's shell is zsh with Claude Code's shell snapshot, and `bash -c` or a
`#!/bin/bash` script is macOS's bash 3.2. Each trap below gave a wrong, empty or half-run result at
least once, most often a zero that read as a clean result.

- zsh does not split an unquoted variable: `$FILES` holding several paths is one argument, so a
  search or a `git add` over it reads one path that does not exist. Use an array (`"${paths[@]}"`),
  `xargs`, or write the paths into the script, and run a search on a string known to be present
  before reading its zero.
- zsh applies modifiers after a colon: `"$T:tests/x.py"` reads `$T` with the `:t` modifier. Write
  `"${T}:tests/x.py"`; a size of 0 from such a loop is a failed probe.
- zsh expands assignments in front of a command from left to right: with `S=/a`,
  `S=$S/run SRC=$S/clone bash ...` gives `SRC` the value `/a/run/clone`, and a rehearsal stopped on a
  missing clone. bash 3.2 gives now that value, now `/a/clone`, on two plain lines of one script, so
  rely on neither. Write the value out, or use another name first.
- Write a probe of several steps in Python (`python3 -I <script>`), or read the denominator a shell
  script prints before you trust its counts.
- `sort -r -k2n` ignores the `-r` on macOS and sorts upward, exit 0: write `-k2nr`. Print a pattern
  with `print -r --`, because zsh's `echo` turns `\b` into a backspace. Read a file of paths that may
  hold blanks with `while IFS= read -r`, not `xargs`.
- An exit code read through a pipe in zsh printed blank or the last command's code. Read it from the
  command alone (`cmd > out.txt 2>&1; rc=$?; echo "exit $rc"`), never through a pipe or `PIPESTATUS`, or run the
  sequence in `bash -c`, and fire the read at a script that exits non-zero first. A blank where an
  exit code belongs is a failed measurement, not a pass.
- Never read `$?` after another `$(...)` in the same line: in zsh, bash and sh the substitution runs
  first and resets it, so `echo "$(basename $d) exit=$?"` printed 0 for a command that exited 128.
- `shift 2` with one argument left keeps that argument and the script goes on, in zsh with an error
  line and in bash 3.2 with none: check `$#` first. One wrapper handed pytest its own log path this
  way, and pytest's exit 4, a usage error before any test ran, passed for the planned red. Read a
  red run's log for its planned reason, never its exit code alone.
- Quote a glob passed as an argument (`--include='*.md'`): zsh expands an unmatched glob itself and
  stops with "no matches found" before the command runs, and `rm -rf dir/*` on an empty folder
  stopped a `&&` chain the same way.
- bash 3.2 has no `mapfile` or `declare -A`, and a script that uses them still exits 0: one printed
  counts over 0 refs.
- `grep` in the agent's zsh is a ugrep wrapper that skips git-ignored paths in a recursive search
  and misses non-ASCII with a POSIX class. For a sweep whose zero is a finding, use `git grep` (with
  `--untracked --no-exclude-standard`) or `command grep -r`, and plant a positive inside an ignored
  path first; count non-ASCII lines with `LC_ALL=C command grep -c $'[\x80-\xff]' <file>`.
  It also refuses bounded context round an alternation (`.{0,60}(a|b).{0,60}`) with exit 2, and
  `| wc -l` then counts 0 for every input: use `/usr/bin/grep` there.
- macOS's own `/usr/bin/grep`, the one a script gets, has no `-P` (exit 2; the wrapper above has
  it), its `cat` no `-A` (exit 1) and `git fsck` no `-q` (exit 129). Use `-E`, awk or `comm`;
  `cat -et` or `od -c`; `git fsck --no-dangling`, whose clean run prints nothing. A loop that took
  grep's failure for "no match" showed every index as new: fire a shell comparison at a known member
  first.
- `find` in zsh is a function that runs bfs; under bash it is BSD find, which has no `-printf` and
  refuses an ISO `-newermt` value. Take base names with `sed 's#.*/##'` or `git ls-files`, give BSD
  find `YYYY-MM-DD HH:MM:SS` under `TZ=UTC`, and never send a probe's stderr to `/dev/null`: the
  error is the only sign that a 0 came from a failed `find`.
- `git grep -E` with `\b` matches nothing (Apple Git's `-E` is POSIX): use `-F` for a name, `-P`
  for `\b`, or `[[:<:]]` and `[[:>:]]` with `-E`, and fire the search at a known caller first.
- bash 3.2 cannot parse a `case` with bare patterns inside `$( )`, and the script runs up to that
  line before it dies: put the `case` in a function or give each pattern a leading `(`, and run
  `/bin/bash -n` on every script before handing it over. It also loads no functions from
  `source <(...)`, so two empty outputs compare equal: load functions from a file.
- `mktemp -d` without a template ignores TMPDIR. Pass a template under `${TMPDIR:-/tmp}`, remove the
  folder in an EXIT trap (the one exception in the `orchestrate` skill's
  `references/scratch-cleanup.md`, section 5, to never giving `rm -rf` a variable), and check the
  result is non-empty and the folder exists before `cd`, chained with `&&`. With the value empty,
  `cd "$DIR"` exits 0 and stays where it is, so what follows runs there; `cd "$DIR/"` lands in `/`; and
  a `cd` with no argument (an unquoted `cd $DIR`) goes to the home folder, where one session's test
  repository landed. A rehearsal that steers a script's temporary folder through TMPDIR also checks
  that it left nothing in `getconf DARWIN_USER_TEMP_DIR`, where macOS mktemp writes first: two
  rehearsals left 45 and 122 clones there.
- Run a probe that writes in a fresh repository of its own, with absolute paths:
  `git -C <repo> rev-parse --git-path info/exclude` prints a path relative to `<repo>`, so a write
  to it lands in the repository you stand in. Write
  `git -C <repo> rev-parse --path-format=absolute --git-path info/exclude`: after `--git-path` the
  option does nothing.
- A printed skill line guards `${CLAUDE_SKILL_DIR}` outside its braces: Claude Code fills only that
  literal form, so a guard inside them stops every run. Write `cd "${CLAUDE_SKILL_DIR}/"`: unset, it
  lands in `/`, while without the slash it stays where it is, and a check of the name in `SKILL.md`
  can pass in that folder. A script that is started after a `cd` into the skill folder refuses a
  relative path, or a scan given `.` reads the skill and reports clean. Where a printed line
  captures a folder, write `$(cd … >/dev/null && pwd)`: a profile's `cd` function or a zsh `chpwd`
  hook prints into the captured path, so test it with a hook loaded. In zsh a variable named `path`
  is `PATH`.
- Probe a printed skill line in a folder whose `.ai/shell-prefix-hook.json` holds `"enabled": true`:
  without it Core's shell-prefix hook lets everything through, so a bare folder reads "allowed".
  Switched on, it refuses a line that opens with `env NAME=value` and passes the same line in
  parentheses. A changed printed line also changes the allow list of every headless launcher that
  runs it: one list had `cd`, `grep` and `uv`, not `env`. Let no line write before its own guard, or
  the write stays when the guard stops it, and look for an injected command's marker where the
  line's `cd` lands, not in the test's own folder.
- macOS `patch` applies a hunk at an offset or with fuzz without saying so: check with
  `patch -p1 -F0 --verbose` and read the output, or use `git apply --check` in a clone; look for
  `.orig` and `.rej` files before committing.
- `rsync -a` from a fresh `cp -R` copy resets the modification time of unchanged files too, and
  reviewers cite mtimes as evidence: copy with `cp -pR` or `rsync -a --no-times`.
- The Edit tool replaces the file: one call gave it a new inode and moved its birth time
  (`stat -f %B`) forward. A copy resets the birth time too; a shell append (`>>`) does not. So date
  a file or a run by a time its own log holds or by the file's first commit
  (`git log --diff-filter=A --format=%ct -- <file>`), never by its birth time, nor by the
  modification time of a file an agent may have edited since.
- python.org's Python has no certificate store: https from `urllib` fails with
  CERTIFICATE_VERIFY_FAILED while `curl` works. Fire a link check at one known-good URL first and
  set `SSL_CERT_FILE=/etc/ssl/cert.pem`, which holds under `python -I`.
- The Write and Edit tools turn a backslash-u escape (a backslash, `u` and four hex digits) in the
  text they are given into the character itself. Build such a text from a script or with `chr()`,
  and count the file's non-ASCII lines after writing.

## Windows notes

Recorded on the maintainer's Windows PC before 2026-12-09; re-check them on a new Python or Git for
Windows. The suite still carries Windows branches.

- `python -I` ignores the environment variable that sets Python's I/O encoding, so the cp1252
  console crash it is set to prevent still happens and reads like a "blocked" verdict: call `sys.stdout.reconfigure(encoding="utf-8")` at the
  script's top, or write results to a UTF-8 file.
- Git Bash rewrites `git show <rev>:<path>` into a Windows path list, and `MSYS_NO_PATHCONV=1`
  exported for a whole call breaks `/c/...` paths (15 tests failed in one suite run): scope it to
  the one git command, write path arguments in drive form, and pass paths to Windows programs
  through `cygpath -w`.
- A scratch clone's venv under Temp can lose its `python.exe` mid-task (most likely Storage Sense: a
  uv venv's interpreter keeps the base's old date): touch `.venv/Scripts/python.exe` and
  `pythonw.exe` after each `uv sync` (none was lost in the next eight clones), check that
  `python.exe` exists and is not empty before and after every long run, checking before any later
  touch, which would create an empty file in place of a deleted one, and read an exit 127 or a
  trampoline error as a broken venv, never as a result.
- `Path.write_text` and `git apply` outside a repository wrote CRLF, and `Path.read_text` drops the CR
  of each line it reads: read bytes and write bytes, put
  `-c core.autocrlf=false` into the patch-check command itself, make a code tree with
  `git archive <commit>` (it writes LF), and count CR bytes after a scripted edit. `git checkout --`
  does not repair such a working copy; delete the file and check it out again.
- `OSError [WinError 1455]` in a subprocess is the machine's commit limit, not the change: read
  `(Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory`, re-run the file once headroom is
  back, and report the first run as could-not-run.
- `grep -c $'\r'` miscounts carriage returns in both directions: count with
  `tr -cd '\r' < FILE | wc -c`, and read a commit message's bytes from `git log -1 --format=%B`.
- `Path` membership ignores case on Windows, so a case-sensitive rule tested by `Path` equality reads
  `readme.md` as `README.md`: test a name as text (`path.name`), and where no available system shows
  the failure, fire the test at a mutant whose lookup ignores case. The fold is pathlib's Windows
  flavour (`PureWindowsPath`), not the file system's: on the Mac's case-insensitive volume `Path`
  membership still compares case, so a Mac run is no Windows evidence, and a guard's "can fail only
  on X" names the layer that folds (pathlib, the file system, git), measured. A `Path in set` beside
  a text rule on the same name is the split to look for in other modules.
- The suite's `_link_to` makes a broken junction for a file target without symlink privilege: a case
  that links to a file uses `symlink_to(target)` and skips on `OSError`.
- An ACL deny (`icacls <dir> /deny <user>:(RD)`), not `chmod(0)`, makes `os.listdir` raise
  `PermissionError` and so fires a cannot-list guard on Windows.

## The portability report

CI's gates run on Linux: the job `checks` with the Python that `.python-version` pins, and the job
`newest-python` with the newest one, `3.15`, a literal raised by hand. The second was a cell of this
report until it met the second row of the table below. `tests/test_ci_workflow_policy.py` fails when
a run could pass over it: `continue-on-error` or an `if:`, on the job or on a step, or a
command that names no Python or the pinned one. A newer Python than the job's starts as a cell of the
report, with no counted runs. Every job works with the uv that `UV_VERSION` names at the top of the
workflow, raised by hand as well. Each release of uv can fetch
[a fixed list of Pythons](https://docs.astral.sh/uv/concepts/python-versions/#installing-a-python-version),
so only a newer uv fetches a newer Python, or a newer patch of one. A job whose machine has the Python it
asks for runs on [the machine's own](https://docs.astral.sh/uv/concepts/python-versions/#adjusting-python-version-preferences),
whatever its patch: the `platform` line of its log, below, names the one that ran.

The `portability` job in `.github/workflows/ci.yaml` runs the same suite on Windows and macOS with the
pinned Python, on every pull request and every push to `main`, side by side on all processors of the
machine (`-n logical --dist loadfile`), while each gate runs it in one process. `-v` names each test as it
starts and ends, so a run that its limit cuts still says where it stood. The job carries `continue-on-error`, so
nothing it finds fails a run, though GitHub can still show a red mark beside a cell. Each uv command in
the job names the cell's Python with `--python`, never with `UV_PYTHON`: a bare `uv run` goes back to
the pinned Python, and `UV_PYTHON` reaches the suite's own nested `uv run` calls.
`tests/test_ci_workflow_policy.py` fails on either slip. It also fails when the flag moves from the job
to a step, where the cell would show green while its suite fails, and when a cell changes both its
system and its Python from `checks`, or neither: a cell that changes one of the two names its cause
when it turns red, unless the failed test passes alone on that system. Then the cause is what ran beside it.

Before the suite, each cell runs `tests/test_interpreter_traps.py` as a step of its own, `Interpreter
trap test`, with a 10-minute limit. That test starts the hooks, the search server, the form the skills
print for their scripts and the flow check's helper in front of files a project could plant to choose
the Python that runs the kit's own code, and the last two also with a `PYTHONPATH` set that names a
module. Inside the suite its result would be easy to miss, since the Windows suite has known failures
and a long log, so it gets its own step; the suite step still runs after it, whatever it shows, with
a limit of 180 minutes. Like the rest of the job it blocks nothing; in `checks` the same test runs inside
the suite and blocks. Before merging a change to how the kit starts Python (the hook commands, the
server's declaration in `plugins/core/.mcp.json`, `helper_command` and `_bounded_run` in flow-mapping's
`scripts/code_index.py`, the probe starts of `validate_flow_map.py` and `validate_register.py` there, or
`tests/script_form.py`), a person reads that step's log on Windows and on
macOS with the log command below, whose first `platform` line and first verdict are the step's. If a
plant shows its effect there with the new form, the change does not merge, and the form goes back to
the owner as a design change. A step whose log has no verdict was not measured.

List the starts such a change must cover from the mechanism, not from the old command's text: the
`subprocess` calls `tests/test_program_lookup.py` walks, `sys.executable`, `uv run --script`, every
`-m pytest` line under `plugins/`, and every line a skill, a hook or a page prints that starts
Python. A search for the old command missed three starts that a project could still choose. Put that
list in the spec's scope with each part's command; before the review, each start has a test or a
line that names it out of scope.

Read a run in two steps, with the run's id from `gh run list --workflow ci.yaml`. On a pull request take
the newest run: a new push cancels the run of the push before it.

```bash
gh run view <run id> --json conclusion,jobs -q '.conclusion, (.jobs[] | [.databaseId, .conclusion, .name] | @tsv)'
gh run view --job <job id> --log | grep -aE 'Z (platform .* -- Python|FAILED |ERROR |SKIPPED[ ,]|NO RESULT: |=+ .* in [0-9.]+s)'
```

The first prints the run's conclusion and one line per job. The second prints from a cell's log the
`platform` line, which names the system and the Python the suite ran on, each test that failed,
erred or was skipped, and pytest's last line, the verdict. Two kinds of line turn a run red although that
last line counts no failure: `SKIPPED, AND NOT ON THE LIST` in `checks`, and `NO RESULT`. A cell whose log lacks the `platform`
line or the verdict was not measured, whatever mark GitHub shows beside it. The `Z` ends GitHub's
time stamp: without it the pattern also catches a FAILED line of a suite that one of the tests runs
inside itself, which reads as one more failure of the cell.

While the run is still going, the first command already shows each finished job's result, and the same
JSON holds every step's (`.jobs[].steps`). The second, like the API's log address, answers "still in
progress; logs will be available when it is complete" until the whole run ends, also for a cell that
failed long ago: plan the log read after the slowest cell, Windows. In one process it took about two hours
(2026-12-26); side by side no time is known yet.
To save a log through `gh api`, pass `--allow-escape-sequences`.

To judge a cell over time, list its conclusion in each green run on `main`, oldest first, with the
run's id and the job's:

```bash
gh run list --workflow ci.yaml --branch main --event push --status success --created ">=<date>" --limit 100 --json databaseId -q 'reverse | .[].databaseId' | while read -r id; do
  gh run view "$id" --json databaseId,jobs -q '.databaseId as $r | .jobs[] | select(.name | startswith("Portability")) | [$r, .conclusion, .databaseId, .name] | @tsv' < /dev/null
done
```

Read each line that is not `success` with the log command above before you count it. Until a cell
that failed has been seen to carry another conclusion than `success` in this listing, read the
`success` lines too.

A run counts for a cell when it is a push to `main`, its `checks` job passed and the cell was
measured. A test that fails in such a run is the cell's own failure, because the same commit passed
in `checks`. Two kinds are named and left out: one that only the hosted image causes, and one that
is gone in the next counted run with no change between them that touches it. Never run a cell again
on a commit of `main`: a re-run, even of one job, makes the whole run a second attempt, and the run
then no longer shows that the gates passed at the first. Of a pull request, run only the newest run
again: an older one would cancel it while it goes on. That follows from
[GitHub's rule for runs of one group](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
and was not tried. Each cell is judged alone:

| What the cell shows | What happens to it |
|---|---|
| No failure of its own in its first 10 counted runs, spread over at least 14 days | It never becomes a gate. The maintainer removes it, or keeps it as a report and writes why beside it |
| A failure of its own in those runs | The failure is fixed in a change of its own. After 10 counted runs in a row with no failure, a pull request may make the cell a gate |
| A failure of its own later, in a cell that was kept | The failure is fixed, and the cell stays a report |
| Still failing 90 days after the job landed | The maintainer decides between the fix and the removal: nobody reads a report that is always red |

A cell whose system or Python changes starts its count again. A cell that becomes a gate moves to a
job without the flag, and `tests/test_ci_gates_documented.py` then asks both contributor documents
to name its command. Tell whoever merges the new job's name: a merge that waits for `checks` alone
does not wait for the new gate.

### The weekly run

`.github/workflows/weekly.yaml` looks at what can go bad here with no change here. It starts every Tuesday, and in
each pull request that changes one of the files its `paths:` name.

| Job | It fails when | What then |
|---|---|---|
| `pins` | `HOLE`: [OSV](https://osv.dev), a public list, knows a hole in a version that a lock file pins | look the id up there, and raise the package to a version that repairs it: in `uv.lock` with `uv lock --upgrade-package <package>` (one that `pyproject.toml` pins is raised there first), in the lock beside `ts_symbols.py` as the opening of that script says; it asks for a release at least 14 days old, so say in the pull request when you take a younger one for the repair. Where no version repairs it, decide whether the kit can do without the package. Until then every run is red: read its `HOLE` lines each time, because a new one stands beside the old one |
| `pins` | `DIGEST`: a digest in the bundled search program's list is not the one that its maker publishes for that release | in a pull request that brings the program: do not merge it, and find out where its file came from. In any other run see first whether a change of ours brought it (`git log -- plugins/core/vendor/fff`). If none did, the maker has replaced a file after the kit took it: look for the reason on the page of that release. The run stays red until the next update of the program |
| `pins` | `NOT CHECKED`: something could not be read or asked, and the line says what. Or the step ran out of its time | an address that did not answer: start the failed job again. When that fails too, or the line names a file, run `uv run python -B tests/outside_pins.py` on your computer, and mend the file or teach the script the new form |
| `install` | with the newest Claude Code and uv, on a machine that never signed in, a line of the README's install ends with an error, Claude Code does not take a manifest, a pack is not there file by file, or the installed hooks or the installed file search do not start | start the failed job again once, because a clone or a download can fail by itself. Then the first red step names the fault, and the step *Install the newest Claude Code* the version. In a pull request ask first whether its own change is the cause: the newest run of the clock shows the packs without it. A fault that came with a new version outside meets everybody who installs today: mend the packs or the README's lines in a change of its own. Where the packs install well by hand with that version, the job's own line is out of date, such as the folder of the cache or an option of npm: mend `weekly.yaml` |

No merge waits for it by itself, but read why it is red before you merge a pull request that started it. Started again,
a run of the clock looks at the newest `main`, so it also shows whether a repair holds, but for one in `weekly.yaml`
itself: a second attempt [keeps the commit](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
that the run began with, and with it that file. The pull request that mends `weekly.yaml` shows that repair. A failed
run of the clock reaches one person: GitHub
[mails it](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs) to whoever
last changed the `cron` line or switched the workflow on again, when their settings send such mails. Nobody is told of a
run that did not start, and in a public repository GitHub
[stops the clock](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
after 60 days without activity: look at its newest run before each release. A pull request brings its own copy of
`tests/outside_pins.py`, so read a change to that file before you believe its green run. That an install needs no account
was tried on 2027-01-01, in a Linux container with Claude Code 2.1.358.

## Git refs and clones

- Plan and measure against `origin/main` after `git fetch`, never local `main`, and name the base
  commit: a local `main` 126 commits behind read a merged branch as unmerged.
- `git clone` copies branches and tags, not `refs/remotes/*`: in a clone of a checkout, `origin/main`
  is that checkout's own local `main`, however old, and a trial rebase onto it replayed 858 commits
  instead of 15. Fetch `refs/remotes/origin/main:refs/remotes/gh/main` and compare its SHA before a
  rebase or a diff, or test `git cat-file -t <sha>` before checking
  out an `origin/main` commit.
  A clone made with `--revision` holds no tags, and a release test then says "could not measure",
  which reads like the change's defect: compare the tag counts and fetch `'refs/tags/*:refs/tags/*'`.
  With no network, `uv sync --dev --offline` works from uv's cache; a failure there that names a
  package the change did not add means that the cache lacks it, not that the change is wrong. Make a
  clone that a gate runs in with `git clone --no-local`: a hard-linked local one can fail outright.
- Cite line numbers at a commit some remote ref holds (`git branch -r --contains "<sha>^{commit}"`
  is non-empty); a local commit in a clone dies with the clone.
- Count tracked files over `git ls-files -z` (or `-c core.quotepath=off`): the plain listing quotes
  a path with a non-ASCII letter, and a suffix match then drops it. Fire the count at a planted
  non-ASCII path first.
- `git commit` takes the index, so a scripted edit made after `git cherry-pick -n` or
  `git apply --index` is left out: end the edit with `git add -u`, set the branch ref last, keep the
  old chain as a local branch, and compare the chains with `git range-diff` and a per-commit tree
  comparison afterwards.
- In an export, a copy or a worktree with no environment of its own, a bare `python3`,
  `uv run --no-project`, pytest and basedpyright read the kit from the checkout that the active
  environment's editable install names, so their verdict is about another tree. Run the
  copy's own `uv sync --dev` or set `PYTHONPATH=<copy>/plugins/core/src`, and first show that a name
  planted only in the copy is found. Never run `uv pip install -e .` there while the original's
  environment is active: it points that environment at the copy, and the original's tests then run
  the copy's code. Python passes over a `PYTHONPATH` folder that is gone and says nothing: after
  another session removed the old tree, a comparison ran the new code twice and read as "no
  difference". Compare against your own `git archive` copy, and have the probe print
  `<package>.__file__` and stop when that is not below the tree it should read.
- Run `git apply` from the repository's root (`git -C <root> apply ...`): from a subfolder that does
  not hold the patched file, `--check`, `-R --check` and the apply itself exit 0, print nothing and
  change nothing. Fire the reverse check at the unpatched base first; it must exit 1.
- In a command that a worktree runs, give a `.specs/` or `tasks/` file by the main checkout's path: a
  worktree has neither folder, and `grep -f` on the missing list exits 2 and prints nothing, which
  reads as "0 found".
- Classify a commit's changed paths against that commit's own tree (`git show <commit>:<path>`),
  never today's, match a file kind by its exact base name, and pass `-M` when a move matters; when
  two instruments count one population, compare their item lists, not only their totals.
- A commit listing that follows refs cannot see work whose last ref was deleted; only the reflogs
  name it. When a reflog walk is added beside the older walks, give each older guarantee a case the
  new walk cannot reach, or its mutants survive as if equivalent. Ask of any "walk everything"
  option which refs it reads that the task never made, and plant one: `git log --reflog` also reads
  remote-tracking refs' reflogs, so a `git fetch` after the start counted another person's commit,
  and `--exclude` does not reach `--reflog`; walk `git reflog show --since=@<start> HEAD` in each
  live worktree. Name what both walks still miss.
- Find a task's newest hand-off by its `Written:` line, never by name: a same-day `--part` note
  sorts by its suffix, and name order picked the wrong note for 12 of 19 tasks. Take as candidates only
  names that match whole, `<date>-<slug>.md` or `<date>-<slug>--<part>.md`, as `lint handoffs` does:
  the glob `*-<slug>.md` also takes the note of `other-<slug>`, and that note's `Safe to close: yes`
  closes the wrong task.
- Count hand-offs with the functions the lint reads them with (`checks.handoff_files`,
  `_ledger_lines`, `read_digest_lines`) in a short script, never with `ls | grep` or `uniq`: a slug
  containing `readme` and three CRLF notes made 2 of 6 shipped figures wrong. Exclude a README by its
  exact name, and add the parts back to the whole before quoting a count.

## Running a skill's eval prompts

A skill written from now on saves its test prompts as the runner below reads them, by "Eval Methodology" in
`skill-creator`'s `references/skill-patterns.md`. This section is for the older ones.

Some skills ship test prompts in `evals/evals.json`: each eval has an `id`, a `prompt` and an
`expected_output`, may have `assertions` and `files`, and nothing in CI runs them. Claude Code's
plugin eval runner, `claude plugin eval` (2.1.327 or newer), runs prompts with and without a plugin
loaded and grades both, but it reads one folder per case, not that file. `tests/eval_suite.py`
builds those folders from it. It is maintainer tooling, outside every payload, and it writes
nothing when the eval file is malformed.

The converter reads those five keys. Each entry of `assertions` is one sentence stating what the
run does or never does, and becomes a grader of its own, `graders/assertion-<n>.md`, that reads the
run's trace and judges that one sentence; `graders/expected.md` still judges `expected_output` from
the final answer, and an `expected_output` that starts with "Trigger" or "Do not trigger" adds a
check that the Skill tool did or did not load the skill. Each path in `files` is checked and
not copied: a converted run starts in an empty folder and receives no fixtures. The converter
refuses, with exit 2 and a line that names the eval and the key or path, any other key, a `files` or
`assertions` that is not a non-empty list of non-blank strings, and a `files` path that is absolute,
leaves the skill folder, does not exist, names a folder or is listed twice in one eval. Its
docstring also states what an assertion cannot show.

Measure an export, never this checkout: make a `git archive` export of the commit, write the suite
below its plugin, and give the runner that plugin folder. The suite holds files git does not track,
so in your checkout `publish-check` would refuse them, and an install would ship them. Convert
every suite you need first, because the converter reads that skill's own `evals` folder. Then delete
those folders from the export, as the second line below does: they hold the expected answers inside
the plugin under test, and the runner hides only the suite's folder from a run. The third line must
print nothing before you start the run.

```sh
python -I -B tests/eval_suite.py "<export>/plugins/operations/skills/flow-mapping" "<export>/plugins/operations/evals"
rm -rf "<export>"/plugins/operations/skills/*/evals
find "<export>/plugins/operations/skills" -name evals
claude plugin eval --case <case> --runs 3 --ablation with-without -j 4 --model claude-sonnet-5-5 --judge-model claude-sonnet-5-5 --no-publish --trust-plugin --keep-temp --max-cost-usd <usd> --output-dir "<results>" --report "<results>/report.html" "<export>/plugins/operations"
```

- **Cost.** Every run and every judge vote is a model call on your account. One case is six agent
  runs by default (three with the plugin, three without) plus three judge calls per `llm` grader in
  each run, and each entry of `assertions` is one more `llm` grader, so it adds three judge calls to
  every run; run one case with `--runs 1 --ablation none` first and scale its cost. `--max-cost-usd`
  stops the suite with exit 2.
- **Results.** `--output-dir` gets `aggregate-result.json` and `--report` the HTML report; without
  them the runner writes below the plugin, inside the payload. `--no-publish` keeps the report on
  your machine.
- **Reading a run.** The suite exits 1 when any case scores below 1.0, and a usage limit ends a run
  with score 0 and no grading, so read each run's `error` field in the JSON, never the exit code. A
  run has a verdict only when each of its `llm` graders holds `judgeVotes`, because a judge call can
  fail (a usage limit) while the run's `error` stays null. A failed run's sandbox is kept in your temporary
  folder, and the log prints the command that removes it. Read each grader's `scored` field too: with
  `--ablation none` the routing checks are scored, while a run with and without the plugin keeps them
  out of the score as indicators (the 2026-12-02 and 2026-12-07 runs).
- **Did the plugin load?** A run with the plugin counts only when it did. A pack that depends on
  Core, run without Core, never loaded, and its run still scored 0.5 with a null `error` and passed
  the check that the skill fired (2026-12-23). `--keep-temp` keeps each run's trace, at the
  `tracePath` of the JSON: `jq -c 'select(.subtype == "init") | [.plugins[].name], .plugin_errors' <tracePath>`
  prints the plugins that loaded, and the one under test must be among them; no output means that the
  run was not checked. A missing error proves nothing: traces without the pack print `null` too. Put
  the answer into the record, then remove the kept folders: the log names each one and the `chmod`
  that opens it.
- **A trial you start by hand.** The runner gives each run a temporary home and configuration of its
  own; a `claude` command you start yourself gets neither. Clear the inherited `CLAUDE_*` variables,
  then give it its own `HOME`, `CLAUDE_CONFIG_DIR`, `XDG_CONFIG_HOME` and `GIT_CONFIG_GLOBAL`, and
  plan a login, because it does not find yours there: with `CLAUDE_CONFIG_DIR` alone, one install
  wrote the real `~/.config/git/ignore` (2026-12-16). Write "isolated" or "not isolated" into the
  record; a native sub-agent starts with your instructions, so its trial is "not isolated".
- **A trial of hooks needs no login.** Point `ANTHROPIC_BASE_URL` at a local server scripted to make
  the planned tool calls, and write "stand-in" beside the result, which shows no real model making the
  call.
- **Naming cases.** `--case` is a glob on case names, but in 2.1.334 a `[...]` class matched no
  case, so name each case whole.
- **Usage window.** Each run is a `claude -p` child on your own credential and draws on the
  model's 5-hour limit: 30 of one suite's 42 runs ended ungraded. Check the window before the run,
  not after a day of sub-agents on that model.
- **Reasons.** The JSON's grader `explanation` holds only the votes: read a FAIL's reason from the
  judged answer, and count a case's runs from its arms, not from `runsPerCase`.
- **Before any score.** Add a case the skill must fail, and check that it fails first.

[flow-mapping's first run](research/2026-12-02-flow-mapping-eval-first-run.md) has the result,
its cost, and the cases that need a project to measure more; [test-case-review's routing
run](research/2026-12-07-test-case-review-routing-eval-run.md) has a planted routing failure failing.

### Trying a build in a real session

- **Load the branch without installing it.** `git archive` its tip into a folder and run
  `claude -p --plugin-dir <folder>/plugins/core`, with one more `--plugin-dir` for each pack under
  test. Save the build id and each turn's message, allow
  and deny lists and stream. Before the yes, allow reading tools and the kit's own commands, so that
  an outward command tried early shows as denied: only the lists show that nothing ran. Let bare
  repositories stand in for the git host, and run the same scripts again on the final build. A skill
  that prints guarded lines (`(cd ... && env ...)`, as Prior Art's do) needs `--permission-mode auto`,
  because the don't-ask mode refuses them whatever the allow list holds.
- **To learn only whether the host reads a file's form,** run `claude plugin validate <folder>` on a small
  made-up plugin that holds the form, beside a broken copy that must fail; it needs no session. Exit 0 counts
  only when that copy, the same kind of file with the fault you fear, gives exit 1: an unclosed quote in a
  skill's header did and was named, while `description: [d` passed, and so did an unclosed quote in a file
  under `rules/`, a kind it does not read (2.1.357). It does not say what the host later does with the file.
- **A page that leads an agent through steps on another system** needs a recorded session that follows
  it from the first sentence to the last step, on the first complete page and on the final build:
  three cases failed on pages every reader had passed.
- **A trial on a copy of a project needs git in the copy.** Run `git init` there and make one commit:
  prior-art's `--onboard` stops at its first line without `.git`, and its copy step and the task's
  close read git too. List `.specs/`, `.prior-art/`, `.ai/usage/` and `.ai/tmp/` in the copy's
  `.git/info/exclude`, or the run's own files count as changes at the close. Leave the project's host
  settings files out of the copy, so that the team's hooks do not run in the session that analyses it.
  A scored run's home has its own steps, in
  [run-protocol.md](../plugins/prior-art/skills/prior-art-review/references/run-protocol.md#score---score-reference-list).
- **To see which instruction files load,** run the client offline: an `InstructionsLoaded` hook, an
  empty home folder, a dead API address, one file known to load and one known not to. Look for a
  "not loading" line in the debug log before you believe a no. Keep the sample outside every session
  scratchpad, where Claude Code loads no `CLAUDE.md` and each answer is a false no.
- **Before a run that must leave your own Claude Code files alone,** copy them, not only their hashes.
  When one changed, name the JSON key, compare the file's time with the run's window and record both
  before you blame the run: another session's refresh moves `lastUpdated` in
  `known_marketplaces.json`. Then run again and keep the failed log beside the passing one; never
  exempt the file in silence.

## Commands and claims in a document

- Before a command goes into any document (this guide, a skill, a reference, a README), run it where
  its input is missing, from a subfolder and beside a decoy (a later tag of another kind): the
  `git log` command of [Versioning and releasing](#versioning-and-releasing) exited 0 with an empty or
  short list in all three until it was fixed. Count the missing input rather than trusting the flag that
  should remove it. A `$(...)` whose failure would
  leave an argument empty goes on its own line, chained to the rest with `&&`; a pathspec in a
  document starts with `:/`; and a lookup that picks "the latest X" names X's shape (`--match`).
  Take the command from the shipped file, count each kind of quote mark, `$` and backtick in the
  real values before you settle its quoting, fill each placeholder with values that hold a `'`, a
  `"`, a `$` and a backtick (a quoting rule that saves one can break on the next), and say in the
  text which character a value must not hold. Run it from a copy outside any repository, because the
  kit's own `.venv` hides a missing package, with `UV_PYTHON_INSTALL_DIR` naming a new empty folder,
  so that a Python uv has already does not hide a missing one, a git command also in a scratch
  repository with a linked worktree and no network, and once where its own check cannot run (an
  unreadable folder). Where the failure is the point, have a test run the command as printed twice:
  with `set -C` removed, a claim overwrote another session's note while the tests of its text stayed
  green. A sentence that adds a flag ("add `--diff`") is a command too: write it out whole and run
  it.
- Run a command you print also in every state where its answer must be no, or where it has none. When the
  command is the test of a condition, that is each state where the condition is false: "installed:
  `claude plugin list` shows it" passed for a pack installed for another project and for a disabled one,
  and one folder below the root the list read a pack as enabled that the project's settings turn off. When
  a printed command changes its shape, give it a wrong value for each name it takes, and an empty input:
  moved from `$(...)` to a pipe into `xargs`, one answered a wrong base with git's error, no row and exit
  0, where the old form had printed the whole delta, which nobody can miss; a wrong pin or target still
  exited 1. Say beside a command when no output is no answer.
- A command that readers copy must be safe when two sessions copy it at once: a temporary path in it gets
  a name each run makes, or a line beside it says that the path is an example to replace. With a
  written-out `--basetemp`, a 6-second test went red when a second run started on the same folder 3
  seconds later, because pytest empties it at the start and the green run's `rm -rf` followed.
- Before a text says which host a `gh` command asks, test it with nothing leaving the machine. Unset every
  `GH_*` and `GITHUB_*` variable. Point `GH_CONFIG_DIR` at a scratch folder whose `hosts.yml` holds
  made-up tokens for two hosts, never the real login, and the proxy variables at a closed local port, and
  set `GH_DEBUG=api`, which prints each request's address before the request fails. The control comes
  first: in a repository whose remote is the second host, `gh api` without `--hostname` must ask
  `api.github.com` (it did with gh 2.106.1). To see what `gh` does after an answer, set
  `http_unix_socket` in the scratch `config.yml` and run a small local server on that socket that logs the
  `Host` header; name the socket relative to the working folder, because the system's length limit is
  short. An ssh alias needs a wrapper named `ssh`, first on the `PATH`, that passes a scratch
  configuration file.
- A section that readers reach by its anchor, or that a skill is handed as `<path>#<heading>` (as
  `release-readiness` is), is read from its own heading. Replace "the command above", or "below", when it
  points outside the section with a link to the heading that holds the thing, which the link test then
  checks. When a command's text can change between releases, say at which commit it is read, or a release
  check runs today's copy against an old candidate.
- In `CHANGELOG.md` and a pull request, name a build as "the first build that carries this entry",
  never by its stamp, which each landing changes. Name what a release holds by
  `git log <previous tag>..<tag>`, never by an entry's place between two `RELEASE` headings: one of 37
  there had shipped earlier. Give a changed file's size as the difference, and tie a total to a commit
  or a release, because other open branches change the same file. Write the reason beside a figure you
  rounded on purpose, or the next reader corrects it back.
- No test compares a skill with what other pages say of it. When it starts to call an outside program,
  add that to the README's table of what you need, or to the adoption guide's section 3 when only
  some work needs it, and search the docs for the program's name and for
  "no kit pack", "needs" and "requires". When its `description` changes in meaning, read its line in
  the root `CLAUDE.md` catalog and its `summary` in `assets/manifest.toml`, and record whether each
  follows. When you document how a host behaves, search the other pages for timing words too (`once`,
  `automatically`, `next update`).
- Before you reword example lines that a branch added, tell the new ones from those it only moved:
  `git blame -s -M -C <base>..<tip> -- <file>` marks a moved line with `^`, where plain `git blame` gives
  it to the branch (a short moved line can still read as new). Reword the new ones. A moved line keeps its
  words until the example it came from is reworded, because a test may hold the two together: two moved
  lines of `checker.md`, reworded alone, turned `test_the_leak_lines_are_the_ones_checker_md_shows` red.
- No test reads a word's sense. Before a new line of the template that seeds every project's `AGENTS.md`
  (`assets/templates/AGENTS.md`) uses a word, search the template for the sense the word has there. When
  its rule on CI files was drafted, every line with "workflow" meant a skill or an AI workflow, so
  "workflow files" would have read as a rule about skills: for a pipeline write "CI workflow" or "CI
  files".
- A page or a design that puts something on a level (company, team, service) says for each kind, rules,
  skills, settings and plugins, how it reaches a session in a nested repository, each with its source or
  marked unverified. "Put each rule and skill on the lowest level that covers everybody" passed a draft
  and two reads of it, though a team's shared skill has no such place. In Claude Code, above service
  repositories the team block in the team folder's `CLAUDE.md` loads in a service session
  ([memory](https://code.claude.com/docs/en/memory)), and the folder's `.claude/skills` does not, because it
  looks for project skills only up to the repository root ([skills](https://code.claude.com/docs/en/skills)).
  Codex by default reads no instruction file above the service repository
  ([both hosts](adoption-guide.md#which-rule-wins-when-two-levels-disagree)).

## Versioning and releasing

There is no publish pipeline. The marketplaces serve this repository directly, so
**pushing to `main` is the release**, and CI gates code quality only. A version tag names one
commit of `main` afterwards: [the release standard](#release-standard) says what that commit must
meet and who decides.

The kit has one release number, and it follows the release tag: RS-2 of
[the release standard](#release-standard) holds `pyproject.toml` to the tag, so the number moves
in the pull request that carries the release's `RELEASE` entry, and between two releases only the
build stamp moves. A release-version bump touches these files, all in one commit:

- `pyproject.toml` — `project.version`, the release the others are checked against
- `uv.lock` — `version` in the kit's own package entry (`name = "lemmi-ai-kit"`), the one line of
  the lock that changes; CI's `uv sync --dev --locked`, run before every gate, fails while it is
  left behind
- `plugins/<pack>/.claude-plugin/plugin.json`
- `plugins/<pack>/.codex-plugin/plugin.json`

The README does not say what a release brings: that part of the README was a second copy to keep up. The release
notes on GitHub say what is new, what a person has to do and what was not tried, and the README's section
"Update" links to them. What nobody has verified yet stands in the adoption guide, under "Not verified".

`plugins/_template/` is the exception. It carries a `{{VERSION}}` placeholder that
`new-pack` fills from `pyproject.toml`, so writing a real version into it would
break the template rather than release it. The two marketplace catalogs carry no
version at all. A pack whose payload changed since its version was last set must carry a new SemVer
build suffix in both host manifests, in the form `<release>+codex.<UTC time, 14 digits>`, before the
change reaches `main`: Claude Code keeps an installed copy while the version string matches
the one it recorded, so `claude plugin update` reports it already at the latest version.
One UTC stamp serves every pack bumped together, and a restamp leaves the release part as it is.
`publish-check` blocks a pack whose payload changed since the commit that set its version
in either host manifest, and it reads that from git history: in a shallow clone it exits 2,
which is why CI checks out the full history. Tests require the manifest's release part to match
`pyproject.toml`, the two host manifests to match each other exactly, and the release not to fall
behind the newest release tag in the checked-out history (`tests/test_version_source.py`, which
cannot measure in a shallow clone or one without tags). The support CLI takes its version from
Core's Claude Code manifest, `plugins/core/.claude-plugin/plugin.json`, the one file with the
number that every installed copy holds, and reports `0.0.0+unknown` when it cannot read it.

**A dependency range names the oldest Core a pack works with, never the current number.** A
release bump leaves the ranges of Orchestration, Skill Authoring and Prior Art alone: for an adopter whose
Core is older, a raised range stops the pack loading until that adopter updates Core. A page, a test
plan or a notice reads an unmet range from `claude plugin update`, which prints "dependency still
unresolved", never from "enabled" in `claude plugin list`: Claude Code 2.1.341 listed one such pack as
enabled in one run and as failed to load, with the range it needs, in another (cause unknown), and the
update printed that line both times. Raise
one only in the change that makes the pack need what a newer Core brings, to the first release
that has it. `tests/test_plugin.py` checks that Core's own version satisfies each range.

**The way back from a bump.** Before the release is tagged, revert, newest first, later merges
using the bump's code, then the bump's merge, and give every pack's two manifests the old release
with a new stamp (`<old release>+codex.<the undo's time>`). Never put an old version string back: a copy
installed at that string would not update, and `publish-check` blocks it once anything else in the
pack has changed. Once the tag is public the number only goes forward: put a release right with the
next one (see [the release standard](#release-standard)).

The native plugin manager handles installation, enabling, disabling, and updates
one pack at a time. Research and Python stand alone; Skill Authoring requires
Core 0.2.0 or newer, and Orchestration and Prior Art Core 1.4.0 or newer. Their
Claude manifests declare that minimum version, and fresh local installs of
Orchestration and Skill Authoring automatically added Core in the 2026-09-14
check, as one of Prior Art did on 2026-12-27. Update an existing Claude Core with `claude plugin update
lemmi-ai-kit-core@lemmi --scope project` if it was installed at project scope;
`claude plugin install` alone reports an existing plugin as already installed.
On Codex, `codex plugin add lemmi-ai-kit-core@lemmi` refreshes Core, and Codex
does not automatically add dependencies. There is no extra selector, bundle
generator, or all-packs plugin.

`claude plugin update` can answer "already at the latest version" for a second reason on
Windows, where a project-scope install is one row in `installed_plugins.json` per
spelling of the project path (an uppercase and a lowercase drive letter show as separate
installs in `claude plugin list`). `claude plugin update <id> -s project` updates the row
whose path equals the working directory as the process received it, so the answer proves
only the path it names; measured 2026-12-02, ten updates aimed at lowercase paths all gave
it for rows already updated while 8 lowercase rows stayed on old stamps. After an update,
compare every row's version with the manifests' (kit-setup's
[updating-plugins.md](../plugins/core/skills/kit-setup/references/updating-plugins.md) has a script
for that), and reach a lowercase-drive row with a launcher that passes the directory string
untouched (`System.Diagnostics.ProcessStartInfo` did; PowerShell's `Start-Process -WorkingDirectory`
rewrote the drive letter).

A third reason, seen on a Mac with Claude Code 2.1.341, is a pack installed at two scopes: without
`--scope` the command updates the most specific one, while the host loads the first matching install row,
so the update succeeds, then answers "already at the latest version", and every new session still loads
the old build. Name `--scope` in every update you print or script, taken from the row whose `installPath`
is the running copy; there `--scope user` ended it. Restart afterwards or run `/reload-plugins`: `/clear`
starts a session without loading an update.

`tests/test_plugin.py` holds every pack manifest against `pyproject.toml` on both
hosts, so a half-finished bump fails the suite instead of shipping.

Some [workflow cards](workflows.md) draw their skill's steps in a "See the flow"
fold, and no test sees such a flow drift from its skill. Releases are marked by git tags (see
`CHANGELOG.md`), so before tagging one, list the commits that changed those skills since the last
release tag, and re-read each changed skill's flow against its folder; when another card gains a
flow, add its skill's folder to this command:

```bash
tag=$(git describe --tags --abbrev=0 --match '[0-9]*' --match 'v[0-9]*') &&
git log --oneline "$tag"..HEAD -- \
  :/plugins/planning/skills/product-brief :/plugins/planning/skills/spec-driven-dev \
  :/plugins/core/skills/post-task-review :/plugins/orchestration/skills/branch-diff-review \
  ':/plugins/*/skills/learning-consolidator/*' :/plugins/prior-art/skills/prior-art-review
```

The two `--match` patterns take only tags whose names start with a digit, or with `v` and a digit,
as the version tags `1.2.0` and `v0.1.0-preview.1` do. So a `backup/` tag that
`pr-comment-resolver` makes on a later commit cannot shorten the range, though a tag named like a
version or a date still can. Each path starts with `:/`, so git reads it from the repository root
wherever you run the command. The consolidator's path has a `*` for its pack, in quotes so that
no shell expands it: the skill moved from Core to Learning, `git log` does not follow a folder
that moved, and the pattern finds the commits of both places. In a clone without tags the command
exits non-zero at `git describe`'s error; without the `&&`, the empty tag would make `git log` read
an empty range and exit 0, as if no skill had changed.

- A pack's README is part of its payload, and so is each field of its two `plugin.json` files but
  `version` (a description, a hook, the keywords): any change under `plugins/<pack>/`, docs
  included, needs the pack's re-stamp in both host manifests, and `publish-check` before the first
  push.
- `git tag -a -F` cleans the message in strip mode and drops every line that starts with `#`: write
  tag notes with bold labels, or pass `--cleanup=verbatim`, and compare `git cat-file -p <tag>` with
  the source file. After publishing, request every link in the release body.

### Landing a batch of patches

When a batch of builders' patches is integrated, set the stamp once, last: `publish-check`
blocks a pack changed after the commit that set its version, so a stamp made before the
final fixes has to be set aside and redone. Integrate in this order: builder patches,
cross-folder parts, ledgers, fixes, the upstream-sync record, then one stamp. What the close
review finds is a fix too, so run `post-task-review` through Step 7 before the stamp: its sweep
finds sibling text inside a payload, and a fix there costs a second stamp. `git am`
keeps a `Co-Authored-By` trailer that a builder adds against the house style (one did on
its 10 commits, where the last 40 on `main` had none), so say "no trailer" in builder
briefs and scan the messages before landing.
When the plan sets a page a ceiling below the audit's 500 lines, have the build report print `wc -l`
beside it, because no gate reads that number: two `SKILL.md` files stood over theirs with every gate
green. Meet a ceiling by re-wrapping and by shortening a rationale that a table on the page already
gives, never by dropping content, and check the cut by the sorted lists of what stood before and after,
in both directions, not by their totals: one cut that removed the wrong block passed a count.
Before the freeze, compare the changed files with the gates' lists and with the CI matrix, as
[Checking a skill script a gate leaves out](#checking-a-skill-script-a-gate-leaves-out) says.

A branch push runs no gate: `.github/workflows/ci.yaml` runs on pull requests and on pushes to
`main` only, and a merged head branch is not deleted, so a stacked second pull request is not
retargeted to `main` by itself. Plan one branch and one pull request in commit groups that each
revert alone, and stack only when a stage must merge before the next exists.

A squash merge keeps the commits only on the branch, so a pull request that may be squashed
cannot promise that each commit group reverts alone on `main`. After one, merging `main` into a
branch that had merged the squashed branch and changed its files since conflicts on every such
file, because git compares the squash commit with the old base; taking `main`'s side of a drained
learnings buffer brings back every entry the drain removed. When `origin/main^{tree}` equals the
squashed tip's tree and that tip is an ancestor of `HEAD`, `main` adds nothing: list the conflicts
with `git merge-tree --write-tree --name-only HEAD origin/main`, which touches neither the working
tree nor the index, merge with `git merge -s ours origin/main`, and check that `HEAD^{tree}` is
unchanged. Otherwise resolve the conflicts by hand.

A merge can make a number false where nothing conflicts. When only the base changed the
file a figure was measured on, git reports nothing there, and the suite and the lint stay
green because nothing reads the figure: the room the seeded `AGENTS.md` template leaves
under the 32,768-byte budget a workspace write refuses at went from 5,937 to 5,299 bytes
when the base grew the template. Measure that room on a seeded file, never with `wc -c` on the
template: after `scaffold` for one project (121 bytes more), and after `service-index --write` too for a
workspace (another 448 to 456 for the pointer to the team map), before any `TODO(project)` stub is
filled. A room of 7,199 bytes for one project was about 6,750 for a workspace, so write beside the
figure how it was measured. Write each figure's source file beside it; after merging
a base that moved, intersect the files the base changed
(`git diff --name-only --no-renames <merge-base> <base>`) with those sources, recompute each hit on
the merged tree with the method that produced the figure, after reproducing the old
figure from the branch tip to show the method right, and fix it in a commit of its own,
so the merge commit stays a pure resolution. To size a file as it will stand after two
unmerged branches land, merge that one file in a scratch directory, and never merge or
switch branches in a shared checkout to measure it: copy its three versions there (the
merge base and both tips), run `git merge-file -p` on them and count the bytes of the
output with `wc -c`, and run it again on copies with a planted conflict, which the
command must report.

### Release standard

A numbered release is a version tag on a commit of `main`, with a GitHub release published for that
tag. The tag holds nothing back: an adopter who follows `main` gets a change at their next update
after it merges. Only an adopter who
[pinned a release](adoption-guide.md#stay-on-a-numbered-release) gets what the tag names. So this
standard decides which commit may carry a release number, and what a pinned install holds.

- **Version marker:** the blob id of this file at the commit read,
  `git rev-parse "<commit>:docs/working-on-the-kit.md"`
- **Owner:** the release owner, the repository administrator who publishes the kit's releases;
  approved by the release owner on 2026-12-16; revisit by 2027-03-31
- **Decided by:** the release owner, before the tag is made
- **Waivers:** none, so there is no list of reasons, no expiry rule and no approver per risk level;
  the way out is a later commit that meets every criterion
- **Late changes:** no freeze and no exception class; a fix makes a new candidate

The candidate is one commit of `main`, named by its full id. Each row below is an exit criterion
with no threshold, not waivable, resting on evidence recorded for that commit (binding
`recorded`), and added in the first release whose tagged commit holds this section.

| Criterion | Passes when | Run tier | Evidence |
|---|---|---|---|
| RS-1: CI passed on the candidate | the push run of the CI workflow on `main` for this commit concluded `success` at its first attempt; a failed attempt counts as a failure even when a rerun passes. That run holds every gate, `publish-check` included | `ci` | the run, by commit id |
| RS-2: the version follows the tag | `project.version` in `pyproject.toml` at the candidate equals the tag, with nothing added. CI's tests hold every pack's manifests to that number | none | `pyproject.toml` at the candidate |
| RS-3: the RELEASE entry comes first | `CHANGELOG.md` at the candidate holds a heading that starts ``### RELEASE: `<tag>` ``, under the date the tag will be made, so the entry is written before the tag exists; when its pull request's merge slips to a later day, move the entry under that day before the merge | none | `CHANGELOG.md` at the candidate |
| RS-4: the drawn flows still match | the pull request that brought the RELEASE entry names each skill whose commits the `git log` command of [Versioning and releasing](#versioning-and-releasing) prints, as that command stands at the candidate and with the candidate checked out, and says its flow was re-read and holds, or says the command printed nothing | none | that pull request's description |

Before you tag, check the first three, RS-3's date by eye. The chain stops at the first that
does not hold, and it passes only when its last line reads `success 1` (the conclusion, then the
attempt):

```bash
tag="<the new version, such as 1.6.0>"
commit="<the candidate's full commit id>"
git fetch origin main &&
git merge-base --is-ancestor "$commit" origin/main &&
git show "$commit:pyproject.toml" | grep -n -x -F "version = \"$tag\"" &&
git show "$commit:CHANGELOG.md" | grep -n "^### RELEASE: \`$tag\`" &&
gh run list --workflow ci.yaml --branch main --event push --commit "$commit" \
  --json conclusion,attempt --jq '.[] | "\(.conclusion) \(.attempt)"' | grep -x 'success 1'
```

Then tag that commit by its id, never the branch, push the tag and publish the GitHub release. The
chain does not see a number that is already taken, because `main` keeps the last release's number
and entry until the next bump: if `git tag` or the push answers that the tag already exists, stop
and start again with a new version number.

**A published version tag never moves and is never deleted.** A
[pinned install](adoption-guide.md#stay-on-a-numbered-release) follows its tag, not the commit. Move the
tag, and those adopters can get other files under the same number at their next update, while a pack they
add later comes from the new commit beside packs from the old one. Delete it, and their marketplace
updates fail. Put a wrong release right with a new version number. The one exception is content that must
not be public. Deleting a tag alone hides nothing, because its commit stays on `main`: take the content out
of the history, delete every version tag that still reaches it, never use those numbers again, and say so
in the changelog.

The `release-readiness` skill can assess a candidate against this section. A candidate on `main`
already holds its own edits, so the skill reads the standard at the previous version tag. A release
whose previous tag lacks this section therefore comes out `not-assessed`, as the first one tagged
after it lands does: check that one by hand, as above. The release after it is the first the skill
can assess, and an edited criterion applies one release late for the same reason. Run the skill on
that second release, then decide whether to go on: if it found nothing that this list and CI had
not shown, the list is enough.

### Release profile

What `release-readiness` reads from a project's profile, kept here so nobody retypes it:

- **Standard:** [Release standard](#release-standard) above, named to the skill as this file's path
  followed by `#release-standard`; pinned version: none, because a file cannot hold its own blob id
- **Candidate identity:** the full commit id, since the release is the source itself
- **Environment:** the job and the runner image the CI run names
- **Repositories:** `lemmi-ai-kit`; the base is the previous version tag, the one `git describe`
  prints in the command of [Versioning and releasing](#versioning-and-releasing), as it stands at
  the candidate; releases land on `main`
- **Cut-off:** the candidate's own commit, so no change in the range is late
- **Tiers:** `ci`, the push runs of the CI workflow on `main`
- **Items, defects and waivers:** none is kept in a tracker; the merged pull requests are the
  changes
- **Roles:** the release owner decides
- **Safety net:** no element applies: a merge reaches adopters who follow `main` at their next
  update, and so does the way back, a revert on `main`. An adopter who pinned a release gets
  neither: a published version tag never moves, so a wrong release is put right with a new version
  number, which reaches them when they change the pin
- **None of these is kept, so the skill need not ask:** a link convention, an area map (areas are
  read by path), an interface inventory, an internal summary, signal thresholds, verification
  traces, no-test labels

## Scanning before a push

This repository is public, and a push sends every commit. Root `AGENTS.md` says what may not be
written; these are the scan's own traps.

- Scan every commit in `<remote>..<tip>`: each commit's added lines, each merge's resolution lines
  and every message, never only the net diff, then grep each commit's tree for any string found. A
  later commit that removes a line leaves it in the earlier ones.
- Build the denylist from the consumer project's own name as well as the source's identifiers, and
  fire it at a planted line in several spellings first: words joined by `_`, a term wrapped over two
  lines, a word cut in two, quoted fragments. A spelling with no hit fails the run: a scan whose every
  control fired had missed the snake_case form. For an English-only payload, one pattern for any
  character outside the payload's script catches a source written in another script. Write "gone in
  these forms", never "gone".
- That denylist holds names (repositories, people, addresses), internal identifiers, infrastructure
  details and ids, never every path segment of a service repository: such a list gave 25 hits that were
  7 ordinary words (`services`, `main`, `README.md`). Fire the scan at a plant, kept outside the tree,
  that holds one real author and one repository name. Resolve each hit to its word in a scratch file and
  read it there, never judge by the count.
- A pattern of the names found so far proves only that those are gone. Have a reader take each touched
  file whole and ask which words only one project could have (a branch, a feature, a class, a
  container), then search the tree for each: three readers in a row found more. Do the same for each
  kind of sentence rewritten, and list every hit by file and line before the patch is accepted.
- Where the source's code can be read, list the names it defines minus the names the kit defines,
  read every hit, and keep the list and the hits outside the tracked tree.
- Run every mode of a scan over a plan's new text before its approval, and the added-lines mode on the
  staged tree (`git write-tree`) before the commit: two approved lines hit only after it, and the
  branch had to be rebuilt. After the commit, compare that tree's id with `HEAD^{tree}`. Scan a
  shipped file whole and a record only by its added lines, and drop a generic phrase that the planned
  record quotes, with the reason.
- "Fragments joined" means each distinctive block of a known id searched on its own in the flattened
  added text: an id split over two assignment lines flattens with other tokens between its pieces,
  which a concatenation-only check cannot see. Keep such a split id in the scan's built-in plant.
  Joining suits an id or a long name, and `AGENTS.md` requires it for them before a commit. For short
  terms made of common words it runs ordinary words together: of 66 terms, 5 of 2 to 10 characters
  matched across word breaks while the plain count of each was 0. So give the joined pass a length
  floor: a term below it is left out of that pass and of the plant that cuts a word in two, or is
  joined with word boundaries. The plain scan, with no word boundaries, stays the gate for every term:
  `grep -w acme` misses `acme_client` and `acmeClient`, so plant a short term in those two forms too.
  Read each joined hit before you act on it.
- Clear `__pycache__` before a scan for hidden characters in a folder where Python or pytest ran:
  `scan_hidden_text.py` prints a `skipped:` line for each `.pyc` and ends with exit 2, cannot measure,
  so such a run has not cleared the folder, whatever its hit count says.
- Put review-term hits to the operator at the stop where the scan prints them, with the count and a
  sample line; a session never clears that tier in bulk.
- Scan every option's exact text in a decisions draft, not only the recommended one: the option the
  owner picks is applied verbatim and becomes a tracked line. A tracked file names a session by its
  task, never by its id.
- For each rule, route or process a new tracked line names, search the tracked tree at the base for
  the name: zero hits means it lives outside the repository, so write the fact (what has and has not
  been done), not the name.
- Before the first commit on a machine, compare `git var GIT_AUTHOR_IDENT` and
  `git var GIT_COMMITTER_IDENT` with the branch's last author (`git log -1 --format='%an <%ae>'`), and
  pass the branch's identity with `-c` when they differ, and write no identity into a git config
  file without the owner's word. Before a push, scan
  `git log --format='%an %ae %cn %ce'` over every unpushed commit for a person's or host's name: the
  line scans never read the author lines.

## Running the landing audit here

The landing audit of the `learning-consolidator` skill checks that each lesson it is
given reached a home (see "Drain Landing Audit" in
`plugins/learning/skills/learning-consolidator/references/consolidation-actions.md`). Its
script reads default globs, which are one layout's promotion surfaces, and none of them
reaches `plugins/`, where this repository's skills, references and scripts live. Pass one
`--surface` for each home a promotion targets that the defaults miss. Here the usual set
is `plugins/**/*.md`, `plugins/**/*.py`, `tests/**/*.py`, `.github/**/*.yaml`,
`CONTRIBUTING.md` and `docs/**/*.toml`, and the root README.md is outside both the
defaults and that set. In one run over 53 lessons the defaults left 26 reading as
candidate losses and adding those globs cut them to 9, all of which were then adjudicated
landed, merged or archived. Adjudicate what remains from the edit each lesson called for,
as it reads at the tip, rather than from probe tokens.

## Syncing from upstream

The skills were extracted from another repository and still move in both
directions. [Syncing from upstream](syncing-from-upstream.md) is the procedure,
together with the drift measurement it depends on and the debt it has recorded so
far.

A patch to a skill whose `direction` in `docs/upstream-sync.toml` is `upstream-origin`
adds a dated `Local override, <date>:` note to that skill's row in the same commit,
saying what changed and ending with `Re-apply on the next sync`; without it the next sync
silently drops the patch. Only the session that lands the patch can write it, because a
patch built in an export of the skill files does not hold `docs/upstream-sync.toml`.
Write it as the upstream-sync record step of the
[integration order](#landing-a-batch-of-patches): after the fixes, before the stamp, and
re-read each note there beside the final diff.

`tests/test_upstream_sync_notes.py` checks the note by ancestry, not by date: it fails when a
commit changes a file in an `upstream-origin` skill's folder and no commit that changes that
skill's row is the same commit or a descendant of it. A row changes when it differs from the
row in every parent, so a merge that keeps one side's row covers nothing. A note that only
changes form, a string turned into a list of the same words, is no change, and an empty `base`
reads as the pin, so a sync that moves the pin changes every row without a `base` of its own.
A commit that only moves the folder from another `skills/` folder, every file unchanged, is
not judged. The test needs the full history and fails on a shallow clone, never skips; run it
alone with `uv run pytest -q --basetemp <scratch>/pt tests/test_upstream_sync_notes.py`. It
cannot see whether a later entry describes the change, which is why the re-read above stays:
an entry about another change covers it too. Nor does it see uncommitted work, the changelog
(still checked by hand), history before a folder took its current path, whether a sync carried
a patch (a pin move covers every earlier commit of each row without a `base`), or whether a
commit was a kit patch or a carry; and a row change on a side branch whose merge kept the
other side's record goes unread, which can only raise a false alarm. Its message names both
remedies, each one dated entry in the skill's note: `Local override, <date>:` for a kit patch,
in a commit after the listed one, and `Carried <date>: <upstream ref>` for upstream text
carried by hand while the pin stays put, as
[section 6 of the sync guide](syncing-from-upstream.md#6-known-outstanding-debt) says. A branch
that forked before main's later note for that skill reports it until it is joined with main.

A note for a change that replaces guidance an older override added names the override it replaces,
by its date, or a sync that re-applies every note brings the deleted guidance back. A plan's landing
step lists the integration order's items one by one, the upstream-sync record included, instead of
citing the order: one build followed its plan's list, not the order it cited, and patched three
upstream-origin skills with no note while every gate was green.

The note is a list of dated entries, one entry a line: write a patch's entry as one more line at the
end of the row's `note` list, never into another entry. Two branches that each add an entry to one
note then conflict on their two added lines only, and the merge keeps both, ours then theirs.

Settle any conflict on a note sentence by sentence, never by taking a side: each sentence of either
side stands in the result exactly once, each dated entry on a line of its own, and an entry that one
side changed stands once as changed, in place of the old one, so that the old guidance does not come
back beside its correction. A branch from before the list form adds a sentence to a one-line string,
which still loads: when it joins main, keep main's list, append the sentence as one entry, and carry
any word it changed inside the string into the entry that holds that word. Then compare words: each
word of either side stands in the result and no other word does, but for the words a changed entry
replaced; print this check and the exact-once check. No test sees a lost sentence: on a trial join
that kept main's list of one note and dropped the branch's new sentence, every test passed.

`tests/test_upstream_sync.py` checks the form only. It fails on a list note laid out otherwise,
`note = ["a", "b"]` among them, because two such branches would conflict on that whole line again,
and on a string note beside list notes, which a branch from before the list form leaves when it adds
a row or a first note and merges with no conflict. `uv run python tests/upstream_sync_note_entries.py`
turns every string note into a list, cutting it before each `Local override, <date>` and
`Carried <date>:` that starts a sentence, and writes only after it has checked that each note's
entries, joined, hold its old words and that no other line changed; it writes nothing when a comment
stands among a note's lines, which it would drop. With `--check` it writes nothing and exits 1 while
a note is still a string or laid out otherwise.
