# Record a check, so that the close can say it ran

`close_state.py --finished` prints a line `Checks: …` for each check that you recorded, and one that names each check which `AGENTS.md` marks
and nobody recorded. A record is one call before the check and one behind it. The script starts no check: you run it yourself, as always.

A record is written by the same session that reports: it helps against forgetting, not against deceit. What CI runs keeps the last word.

## The two calls

For each check that you run for the close, after your last edit, send both lines as one call, in the repository that the check reads. Write
this skill's folder in place of `${CLAUDE_SKILL_DIR}`, because this page is read by its path.

```bash
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/gate_run.py" start --slug <slug> --output "<file>" --check '<the command>'
<the command> > "<file>" 2>&1; uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/gate_run.py" end --slug <slug> --output "<file>" --exit $?
```

- `<slug>` is the one that the closing command gets. `<the command>` is the one of `AGENTS.md`, with the files you give it. The report shows what
  stands in `--check`: write `<scratch>` there for a folder of your own, and the same words when you run the check again.
- **Nothing stands behind the check, no `| tail` and no `| tee`.** `$?` would be the exit code of that program, and a check that failed would be
  recorded as passed. `end` prints the last line of a check that passed, and the whole output is in `<file>`.
- `<file>` is a whole path, because a `cd` in the check moves the last call too. It is a file of your own that git does not see: in your scratch
  folder, or in `.ai/tmp/checks/` of the main checkout, which `start` makes. Checks that run at the same time get one each.
- In PowerShell it is `$LASTEXITCODE` in place of `$?`. A check in the background takes both lines with it.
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
| `no result: <command> (started <when>)` | it still runs, it died, or `end` was left out | wait for it, or run it again |
| `no record of <commands>` | `AGENTS.md` marks these checks, and nobody recorded them | run them, or say in the report why not |
| `every check that AGENTS.md marks stands above` | none of them lacks a line; how each one ended, its own line says | read those lines |

None of them makes the last line `no`. A check that failed on the files as they are, or has no result, is named among the notes of that line.
A command that you only typed wrongly stays there until you delete its record, a file in `.ai/tmp/checks/<slug>/`.

Not seen: what git ignores, such as `.env`; what lies behind a link or in another repository; and a change in `.ai/`, in `.specs/` or of a task
file (`tasks/*.md`), because the close itself writes there.
