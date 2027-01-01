# Kit Usage — the Sweep, the Table and the Lessons

What the retrospective does with the kit's usage ledger, and how to read what it prints. Phase 6 of
[SKILL.md](../SKILL.md) points here for the table; Phase 7 step 2 points here for the lessons run.

## When it runs

About every two weeks, with the retrospective itself. **Collecting is not its work.** In Claude Code, Core
counts each session by itself: when a session opens, a hook records the earlier ones in the background
(the session counter in Core's README). `task-learnings` adds the task's name at a hand-off and at a close.
The sweep below double-checks: it records a session the hook missed, or one older than the hook, and it
puts a session under its task when a hand-off has named it since. A sweep that finds many sessions with no
record at every run says that the hook does not work there: look at `uv` and at `disableAllHooks`. Claude Code
deletes a transcript once it is older than its `cleanupPeriodDays` setting (30 days when no settings file
sets it), and a sweep can only count a transcript that is still there. At the two-weekly cadence every
session is swept well inside that limit; a window that starts further back reads "not measured" for the days
that have neither a transcript nor a ledger record, and the table names them.

## The commands

Both take the window of the report's Period: `--since` is its first day, `--until` its last (today, when the
run was given none), as `YYYY-MM-DD` dates. `--project` is the absolute project root, the folder the
retrospective runs in. Each command reads that folder and every repository directly inside it, one ledger and
one session store each. In a service that a team map lists and that has no `.ai/` of its own (none, or one that
holds only `tmp`, `handoffs`, `retrospectives` or `tasks`), pass the team folder, the folder that holds the services, to both commands: the records are kept in the team project, and
given the service alone the table names that project and finds no ledger data, and the sweep records its
sessions without their task. Run each as its own command, so that a failure of one never hides the other.

**Run the sweep ONCE per window, then the table, and never two sweeps at once,** because they share each
folder's output. The sweep runs the session extractor on each folder's own
session store for the window (its output goes under `.ai/tmp/usage-sweep/` of that folder's kit project) and
appends a record for each session the ledger holds no measured record of: under the `Task:` slug of each
hand-off whose `Sessions:` line names it, else under `unattributed`. A session recorded under no task gets a
record under its task once a hand-off names it. A folder with no session store is named
and skipped, and a failed extractor run is named with its reason and appends nothing. A second run of the
sweep repeats the extractor runs and has nothing new to record for the sessions already measured. The text
that a sweep takes out of the sessions is deleted at its end, and only the dates that the table reads stay; a
sweep that is killed leaves the text until the next whole one. The table
reads the last sweep's output to name the days with no transcript left, so it runs after the sweep and with
the same two dates. A sweep covers the days up to its own run, so run it with `--until` no later than today:
the table trusts a status the sweep wrote for later days.

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit usage sweep --project "<absolute project root>" --since <YYYY-MM-DD> --until <YYYY-MM-DD>
```

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit usage table --project "<absolute project root>" --since <YYYY-MM-DD> --until <YYYY-MM-DD>
```

The table writes nothing: paste what it prints under Skill Effectiveness in the report, as printed (its parts
are `###` headings), with the join diagnostics of its Coverage part beside it. A sweep or a table that fails
leaves the report's other sections as they are, and the table's place reads "not measured" with the reason,
never 0.

After Phase 7 step 2 has appended its entries, record their entities, as its own command:

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit usage lessons --project "<absolute project root>"
```

Each entry carries `- **Entity**:` as the Entity section of the learnings-format reference of `task-learnings`
says: the ids of what was in use or at fault, the first the cause, looked up in the registry (`manifest.toml`).
The Context of a cross-task
entry names the slugs of the tasks it spans where it can, because the ledger ties a lesson to the first slug
in its Context that a ledger record or a hand-off holds, else to `unattributed`.

## Sharing with the team

A team can keep every member's records in one git repository, its team repository, which switches sharing on
with one line in its `.ai/kit-usage.toml`: `share = true`. Only the boolean `true` does. The team lead sets it
up from `docs/sharing-usage-with-a-team.md` in the kit's repository. A file written only to switch sharing on
names no `mandated` list, so the Mandated skills part keeps the kit's default, and its `List:` line says that
the file names none.

With sharing on, the runs that write the ledger share at their end: usage append at a hand-off or a close,
usage lessons, and usage sweep, for each folder it reads. Each copies the records of the ledger that the team
repository does not hold yet into one new file there, under `.ai/team-usage/<YYYY-MM>/`. The team repository is
the run's project, or the workspace folder or the specs repository that its team map names, whichever holds
`share = true`. A file holds copies of ledger lines, byte for byte: the session and lesson records whose `at`
falls in this UTC month or the month before, with no person field, no message text and no path but a skill
script's own name. A program's name in them can be a password, when somebody typed one where a command stands
in a form the masking does not know (**Keys** in [extractor-output-schema.md](extractor-output-schema.md)
names them), so look over the names under `programs` in the ledger before the first share. The commit that
adds the file names its author. After its own lines, the run prints one line per team repository, named
relative to the project:

```text
usage share: <folder>: wrote <N> record(s) to .ai/team-usage/<YYYY-MM>/<file>.jsonl, to be committed there
```

The line reads `nothing new` when the team folder holds every record already, and `not shared:` with the reason
and the number of records that wait for the next run when the share could not write. Commit the file in the
team repository: the close line reads `Safe to close: no` and names the file until it is committed. A share that
fails leaves the run's own lines, its exit code and the ledger as they would be without it, and the next run
writes what it left.

The team's CI runs the usage check on every pull request and every push to the default branch of the team
repository. It reads git only and writes nothing. To see its verdict before pushing, run it with the team
repository's top folder and the branch the pull request will target:

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit usage check --project "<absolute team repository root>" --base <base branch>
```

It prints one line per finding, naming its rule and the file under `.ai/team-usage/`, or under a spelling of that
folder in other letter case, which is itself a finding; then a summary line of the regular files added under
`.ai/team-usage/`, the records read in them and the findings. It exits 0 with no finding, 1 with a finding, and 2
when it could not measure.

## Reading the table

Each part has its own heading. Say in the report what a number means, and never more than that.

| Part | It shows | It does not mean |
|------|----------|------------------|
| Kit entities | Each kit skill and support-CLI command with a use in the window, by registry id and name, in a fixed order and never by use: loads in the main thread, by Agent-tool sub-agents and by Workflow agents, errors, the median span of a skill (the calls and minutes from a load to the next operator turn), the tasks it served with their uses, and how many of those tasks have a lesson naming it. A `lint` row has a sub-row per target | That it was useful, followed or done well. A load is a use, not compliance. An error is an `is_error` result inside a span, not a verdict on the skill. A lesson naming an entity means it was in use or at fault, not that it is to blame. The rows carry no rank |
| Mandated skills | A compliance rate: of the tasks closed in the window, how many had sessions that loaded each mandated skill. Only the close of a task with a spec or a hand-off writes a close record, so a smaller task closed in the window is in no rate. The list is the kit's default unless the project's `.ai/kit-usage.toml` lists its own, and a file that cannot be read gives "not measured", with no default in its place. Below it, the tasks with session records and no close record | That a task which did not load a skill skipped it by mistake. A task with no close record is a finding about the task, not a table error |
| Never used | Each kit skill with no load in the window, with the number of the window's sessions whose skill listing offered it | That nobody followed it: a skill followed from its file is no load, and `skillFiles` in the extractor's `aggregate.json` (`sessions[].knowledgeUse.homeReads`) counts the reads of its `SKILL.md`, which a review or an edit makes too. Nor a reason to retire it: low use alone is none. The cause is yours to find (Phase 4f) |
| Unregistered names | A skill or command name the registry does not list (a project's own skill, another plugin's), with its uses | That it is wrong to use: the name is kept so that nothing is dropped |
| Context tables | Claude Code tools by name, Workflow runs by kind and shell programs by name, each by thread and by the tasks it served, the top rows and then one row summing the rest. None has an id | That a kind is what the run did. A Workflow kind is a heuristic over run names, and a run with no name reads `unnamed`. A shell command with several kit commands in it counts for each |
| Tokens | The denominators: sessions with token figures, measured without them, not measured, token figures not read and, when a ledger could not be read, ledgers that could not be read, each by its folder's label. Over those with figures: by thread and model, responses, output (of which thinking), fresh input (input and the cache writes, of which the 1-hour cache write) and cache read; each skill's spans and medians per span (no median under 5 spans), with rows beneath it per version, `mixed` and `version not recorded` when the sessions loaded two versions of its plugin; each Workflow kind's runs and each task's sessions, with their figures | A rank of value or of cost; no figure is money. Cache read is context sent again each turn, not work. A span holds the work its skill started, not the skill's own cost. Kinds, tasks and spans can mix models, which are priced apart. A version row names a build of the whole plugin, not the skill, and a difference between two versions' medians is not shown to come from the skill's own text |
| Coverage | The denominators: the window and folders, sessions measured and not measured, uses with and without a task (the main thread and sub-agents apart, and the share with a task), records the extraction did not count, the keys of a record whose value the table could not read (each counted as 0, so a skill among them can look unused; the keys of the older records that Mandated skills reads count too; no line when there are none), ledger lines skipped, the days with no data and with no transcript left, `ledger: none before <date>`, the lessons counted under `none (derived)`, the kit versions that counted, and the diagnostics of the session-to-task join. Where a folder of the table is a team repository (it holds `share = true`), the folders line names its team source (`.ai/team-usage`, or `<folder>/.ai/team-usage`), the source has its own lines of days with no data and of `ledger: none before <date>`, its `team files` line gives the files and records read, the equal copies counted once, the conflicts left out and the lines not counted, and one more line gives this machine's records that the table counts and that no team folder holds | That the other parts are complete. Read every number against this one first. A team source's records are the whole team's, not one member's. The line of this machine's unshared records is 0 when every record the window counts was shared, and a figure above 0 is not a failed share alone: records already older than the share's horizon (this month and the month before) when this machine first shared, records that left the horizon with no successful share, and records the share always leaves out (a session `date` after the day of its `at`, an `at` that names no real time) are never shared and count there, as do the records of a folder that has no team repository and those a failed share left behind |

A skill with the most loads is the one most often used, not the best. No count in the table is a ranking.

Where a folder of the table is a team repository, as a team's workspace folder or its specs repository is, every
part reads that team's files too, so its numbers are the team's: each record counts once, whichever machine wrote
it, a session counts in one window across every member's records, and a task counts as closed when any member's
close record says so.

In Coverage, "days with no transcript left" are the days before the first session the last sweep found, so a
quiet day at the start of the window, with no session at all, reads the same.

## What "not measured" means

There is no data to measure it from: a day with no ledger record and no transcript left, a registry that could
not be read, a session whose transcript was gone or unreadable, a skill listing that no session recorded, a
window with no ledger yet (`ledger: none before <date>`: the earlier days read "not measured"). It is not 0.
A 0 means a thing was measured and not used, unless Coverage prints a number of keys that could not be
read: each of those reads as 0 too. Copy "not measured" as printed and never write it as 0, as "unused"
or as a reason to remove anything.

A session recorded before the extractor counted tokens has no token figures: the Tokens part counts it among the
sessions measured without them, never as 0, and a window where no session has them reads "not measured" there.

A session record carries the day of its session: the session's last day, else its first, else the day of the run.
A hand-off, a close and a sweep date a session alike. A session is counted in the one window that holds the date of
its newest measured record, whichever task that record is for, so a later measured record that dates it on a later
day, such as the close of a session a hand-off recorded while it ran, moves it out of an earlier window's table; a
not-measured record never moves a measured session. A session never measured reads "not measured" in the one window
that holds the date of its newest record. A record whose `date` names no real day dates nothing: Coverage counts it
under "of an unknown shape", and its session is placed by its other records. A session still running past a sweep's
`--until` waits: that sweep
records nothing for it and prints how many such sessions have no measured record yet. A session with no measured
record yet is recorded by the next window's sweep or by the task's close; one that went on after its record is
counted again by Core's hook or by the close. The record's `at` is the time of the run that wrote it, and a task counts as closed in
the window of the run that wrote its close record.

## The ledger, in words

Each folder keeps `.ai/usage/ledger.jsonl`: one JSON object per line, appended and never rewritten, and
ignored by git. Two kinds of record go in. In a team that shares, the runs also copy its records to the team
repository's `.ai/team-usage/` (Sharing with the team, above); the ledger itself stays as it is.

- **Session records**, one per session and task slug: the event that wrote it (a hand-off, a close, or a sweep, which Core's own count is written as),
  its date, whether the session was measured, the kit version that counted, the Claude Code versions seen, the
  counts (kit skills and commands by registry id; tools, programs and Workflow kinds by name) and the figures
  that could not be counted. Since the session extractor's schema 11 the counts also hold the session's tokens
  by thread and model, by skill span and by Workflow kind, and the plugin version of each skill load
  (`loadVersions`), and the figures that could not be counted include the records whose token usage could not be
  read (`unreadableUsage`), which Coverage's records-not-counted line names beside the others. The table's Tokens
  part prints sums and per-span medians of the token figures, not every figure (no total per skill, no 5-minute
  cache write alone), and the load versions only as the version rows beneath a skill. A record written
  before the extractor counted tokens has no `tokens` in its counts: its token figures, load versions and count of
  unreadable usage read "not measured", never 0. A newer measured record of one
  session and slug supersedes the older one, and a not-measured record never does; readers take the newest
  measured one. A session with no task is under `unattributed`. A forked session's record counts
  only what the fork did: each record it copied counts in the record of the session that made it, so the
  skills loaded before the fork show under a task only when the session that loaded them is recorded under it too. A fork
  recorded by an extractor older than the 2026-12-16 build counts the copies again, and one recorded before schema 13
  the copied sub-agent transcripts; while its transcript is left, the extractor run on it again, then an append under
  the same task, writes a newer record that replaces it.
- **Lesson records**, one per learnings entry: its date, its task slug, its Entity ids, and whether they were
  written or derived. They outlive the entry, which the consolidator drains from the learnings store.

A line that does not parse stops every further append until someone fixes it; readers skip it and Coverage
counts it.
