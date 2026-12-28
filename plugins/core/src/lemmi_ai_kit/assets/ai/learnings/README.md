# Project learnings

This folder holds the lessons that sessions write, one file per task (or per date and topic for
a session with no task), until an approved learning-consolidator drain promotes each lesson to
its permanent home.

**File names.**

- `.ai/learnings/<slug>.md`: a task's lessons, `<slug>` being the task's slug.
- `.ai/learnings/<slug>--2.md` to `<slug>--9.md`: part files of the same task, which
  `learnings-file` hands out when the main file has a change not yet committed (an untracked
  file counts), when git cannot say whether it has one, or when the main file is not here but
  a branch (this one too), a tag or another ref holds it.
- `.ai/learnings/<YYYY-MM-DD>-<topic>.md`: the lessons of a session with no task.

**Who writes which file.** A session asks the kit's `learnings-file` subcommand for its path
once, at its first entry, and writes only that file. It never edits another task's file. A
finding that repeats a recorded lesson is a new entry in the session's own file, with the field
`- **Repeats**: <file>: <title>`.

**A session in a team's service.** In a team workspace, a session started in a service
repository that the team map lists, and that has no `.ai/` folder of its own (none, or one that
holds only `tmp`, `handoffs`, `retrospectives` or `tasks`), keeps its lessons in the team
project's `.ai/learnings/`, not in the service: `learnings-file` prints that file's
absolute path and names the team project on a `kit project:` line, `lint learnings` checks that
store, and nothing is created in the service. A service set up with its own `.ai/` folder keeps
its lessons in its own store.

**How entries are added.** Each file keeps the legacy buffer's grammar: `## Category` sections
holding `### [YYYY-MM-DD] title` entries, each with Context, Finding, Impact and Category
fields. The categories are Architecture Decisions, Common Pitfalls, External Service Quirks,
Performance Insights, Pattern Discoveries, Convention Clarifications and Interaction & Workflow
Friction.

**How files empty.** An approved learning-consolidator drain removes the entries its plan lists.
It deletes a file only when every entry in that file was in the plan, so an entry added during
the drain waits for the next one.

**The legacy buffer.** `.ai/learnings.md`, where a project has one, is read beside this folder
until drains empty it. No session appends to it any more.

The kit's readers skip this README and any file in a subfolder: a lesson there is never read,
and `lint learnings` notes it.
