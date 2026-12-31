# Settings of the kit

Read this for `/lemmi-ai-kit-core:kit-setup settings`: somebody wants to see or change a setting. Do only what stands here, none of the steps
of the setup.

## Show them

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit settings --project "<absolute project root>"
```

`${CLAUDE_PLUGIN_ROOT}` is Core's installed folder, two levels above the folder of this skill's `SKILL.md`; it holds `src/`. When the shell does
not know the name, write the path itself. Show what the command prints, as it is. In a service of a team the settings are those of the team
project: the second line then names it, `kit project: <path> (team project of service <name>)`. Inside one repository, a folder with an
`.ai/` of its own is a project of its own: for the files in it its settings count, not those at the top of the repository, a lock among them.
When there are some at the top, the close of a task that changed a file in the folder says so in a line `Setting (<folder>): …`. An `.ai/` that
holds only `tmp`, `handoffs`, `retrospectives` or `tasks` is none.

## Change one

1. Ask only when it is not clear: for **everybody** in this project, or **only for this person**? For everybody and `small-tasks`, ask whether
   it shall be locked too: without the lock a person's own value counts, and only that person sees the line that says so.
2. Everybody: `.ai/team-kit.toml` in the project, or in the folder that the line `kit project:` names; never create `.ai/` in a service,
   because that makes the service a project of its own. Only this person, in all projects on this computer: `~/.lemmi-ai-kit.toml`.
3. Show the line and the file. Write it on a yes, below the line `[settings]`; when there is none, add that line at the end of the file.
   `release`, `packs` and `docs-home` stay above it. `[[settings.close-steps]]` stays below everything else.
4. Run the command again. It must print the new value, and no line that starts with `Does not count`.

To take a setting back, delete its line. Without any line everything is as if there were no settings. The team's file changes by a branch and a
pull request, like any file, and a change to it always owes a second reader. When the task's start record is older than a colleague's change of
that file, merged since, that change owes one in the task too. Not seen: in a team project that is a repository of its own, a change of its file
made on that repository's default branch and pushed; and, where git does not know the default branch (no `origin/HEAD`) and the task paths name
only files that never count, such as a changelog, a change of the file that is already committed: give the close
`--base <commit before the work>`.

## The settings

| Setting | Values | What changes | Where |
|---|---|---|---|
| `small-tasks` | `"short"`, `"reader"`, `"full"` | what a finished small task owes: short, a second reader where the change is risky; reader, always one; full, that and the full closing review | both files |
| `risk-paths` | a list of paths | a small task that touches one owes a second reader | team file |
| `locked` | a list of the names that stand in both files | for these the person's own file does not count. Lock a name only together with a value | team file |
| `remind-lessons` | a number, or `"off"` | a line at the start of a session when more lessons than this wait | both files |
| `remind-retrospective` | a number of days, or `"off"` | a line at the start of a session when the last retrospective is this old, or there is none | both files |
| `close-steps` | paths, and one sentence | the closing lines of a finished task show the sentence when it touches one of the paths | team file |

- **`small-tasks`.** `short` is the kit's own way: a second reader where the change is risky. `reader`: always a second reader. `full`: a second
  reader and the full closing review. *Use `reader`* where nobody else reads the pull requests, *`full`* when small changes went wrong several
  times. *Goes wrong:* `full` everywhere, and each typo-sized fix takes the long way. No value takes the reader for risky changes away. A change
  that is called tiny runs no command, so no setting reaches it. `full` acts at the close only. To have no short way at all, use in `AGENTS.md` the
  line that begins `**The short way for small tasks is off.**`; the whole line stands in the kit's `docs/migrating-to-1.6.0.md`. It counts more than
  this setting.
- **`risk-paths`.** For files that are risky and whose names do not show it: a session, a token, a price list. *Goes wrong:* a path that
  matches nothing. The command says how many files each path matches. Files are counted in the repository of `--project`.
- **`remind-lessons`, `remind-retrospective`.** Without them the file `.ai/drain-nudge-hook.json` decides, as before: off, or on with 25 lessons
  (or 7 days since the last consolidation) and 14 days. A number switches the line on and counts alone. Nobody sorts the lessons here: `"off"`
  for both. The lines about predictions without a verdict and about a waiting kit update come only while at least one of the two is on.
  *Goes wrong:* `"off"` where lessons are written and nobody sorts them.
- **`close-steps`.** For what your project does after certain files change: run a check of your own, restart a service. The command that closes a
  task prints the sentence. It runs nothing and cannot see whether it was done. *Goes wrong:* ten sentences for every change, and nobody reads them.
- **A new setting:** first everybody updates the kit, then the line goes into the team's file. A kit that reads settings but not this one counts
  it as a mistake; a kit from before the settings reads no line and says nothing, so who has it closes without the team's settings.

**Paths** start at the top of the repository, also in the file of a folder with an `.ai/` of its own. `app/session` is that file, or everything
below that folder. `*` is any text: `*Token*` finds `TokenService.cs` in every folder. Capital and small letters count as the same.

```toml
release = "1.6.0"

[settings]
small-tasks = "reader"
risk-paths = ["app/session", "*Token*"]
locked = ["small-tasks"]

[[settings.close-steps]]
when = ["prompts/"]
do = "Run the project skill review-prompts on the changed templates."
```

**Who wins:** the kit's own value, then the team's, then the person's; the last one that is there counts, unless the team locked it. A lock is an
agreement: it stops the file, not a person who tells the agent to work differently.

## When a line does not count

At a session start the first such line comes in a message of its own, `lemmi-ai-kit: a setting does not count: …`, with the count of the others. The message names the file and the line. `is not known here`: a typing mistake (`[settings]` has small letters), or the right word in the wrong
place, or a line for a newer kit. `takes …`: write one of the values it names.

**A mistake in the team's file makes small tasks strict:** nobody knows what the team wants, so until it is repaired nobody's own values count and
each finished small task owes the full closing review and a second reader. A mistake in a person's file leaves out that line only; a line
that is no TOML at all, such as `small-tasks = short` without quotes, leaves out the whole file.

## Not a setting

- **A pack on or off:** your host does it. Claude Code: `/plugin`. Codex: `enabled = false` below `[plugins."lemmi-ai-kit-<pack>@lemmi"]` in
  `~/.codex/config.toml`.
- **A permission, a guard, or one skill off:** the kit has no setting for it.
- **Which tests run before "done", and all else that no script can check:** one sentence under `### Project rules` in `AGENTS.md`, such as "Run
  the whole test suite before you call work done". An agent can overlook it.
