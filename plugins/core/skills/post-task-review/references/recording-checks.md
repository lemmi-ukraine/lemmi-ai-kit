# Record a check, so that the close can say it ran

`close_state.py --finished` prints a line `Checks: …` for each check that you recorded, and one that names each check which `AGENTS.md` marks
and nobody recorded. A record is one call before the check and one behind it. The script starts no check: you run it yourself, as always.

A record is written by the same session that reports: it helps against forgetting, not against deceit. What CI runs keeps the last word.

## The two calls

For each check that you run for the close, after your last edit, send both lines as one call, in the repository that the check reads. Write
this skill's folder in place of `${CLAUDE_SKILL_DIR}`, because this page is read by its path.

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/gate_run.py" start --slug <slug> --output "<file>" --check '<the command>'
set -o pipefail; (<the command>) > "<file>" 2>&1; uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/gate_run.py" end --slug <slug> --output "<file>" --exit $?
```

- `<slug>` is the one that the closing command gets. `<the command>` is the one of `AGENTS.md`, with the files you give it, and the same words
  when you run the check again. The report shows what stands in `--check` and the last line of a check that passed: see that neither holds a key
  or a person's name, and write `<scratch>` for a folder of your own.
- **Nothing stands behind the check: no `| tail`, no `|| true`, no `&`.** The exit code would be that of the other program, and a check that
  failed would be recorded as passed. With `set -o pipefail` a pipe keeps the code of the check all the same. `end` prints the last line of a
  check that passed, and the whole output is in `<file>`.
- **The parentheses stay.** Without them the shell still stands in `web/` after `cd web && npm test`, and the next check runs there too; and when
  the first half of a joined check fails, there is no output and so no result.
- `<file>` is the whole path of a file of your own that git does not see: in your scratch folder, or in `.ai/tmp/checks/` of the main checkout,
  which `start` makes. Checks that run at the same time get one each.
- In PowerShell leave out `set -o pipefail;` and the parentheses, write `$LASTEXITCODE` in place of `$?`, and go back to the top after a check
  with a `cd` in it. A cmdlet sets no `$LASTEXITCODE`: write 0 or 1 by what it printed. A check in the background takes both lines with it.
- What rewrites files (a formatter, a snapshot) runs before the checks, never between `start` and `end`.
- `end` passes on the check's own exit code. Where it prints `could not record`, there is no record: do what the line says.

## What the lines say

| The line | It means | You |
|---|---|---|
| `passed: <command> (<last line of its output>; <when>)` | it ended with 0, and the task's files hold what they held at its start, committed or not | read that last line: `no test files found` is no pass |
| … `before that it failed on the same files` | the same command failed and then passed with nothing changed | find out why, or say it in the report |
| … `since its start <n> file(s) outside the task changed` | another session or a merge changed them | run it again where the check reads them |
| `passed before <file> changed: <command>` | a file of the task holds something else now | run it again; where the check does not read that file, say so |
| `FAILED: <command> (exit <n>, <when>)` | it did not pass, and the same command never ran again | mend it, or report it as failed |
| `FAILED, before <file> changed: <command> …` | it did not pass, and a file of the task has changed since | run it again |
| `ended with 0, but its last line counts failures: <command> …` | the 0 is another program's, or was typed by hand | run it again with nothing behind it |
| `no result: <command> (started <when>)` | it still runs, it died, or `end` was left out | wait for it, or run it again |
| `no record of <commands>` | `AGENTS.md` marks these checks, and nobody recorded them | run them, or say in the report why not |
| `every check that AGENTS.md marks stands above` | none of them lacks a line; how each one ended, its own line says | read those lines |
| … `in another form: <command> for <marked command>` | the marked command did not run as it is written; one with the same name stands for it, such as the tests of one file | say in the report what of it did not run |
| … `not marked: <commands>` | `AGENTS.md` holds these too, and nothing calls them a check | write `# tests` or `# lint` above one that is a check |
| `AGENTS.md holds no command below a heading ## Commands …` | only that section is read for marks | put the project's checks there, each with its mark |

None of them makes the last line `no`. A check that failed on the files as they are, or has no result to trust, is named among the notes of
that line.
A command that you only typed wrongly stays there until you delete its record, a file in `.ai/tmp/checks/<slug>/`.

Not seen: what git ignores, such as `.env`, or is told to skip (`git update-index --assume-unchanged`); what lies behind a link or in another
repository; and a change in `.ai/`, in `.specs/` or of a task file (`tasks/*.md`), because the close itself writes there.
