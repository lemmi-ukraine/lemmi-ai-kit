#!/usr/bin/env python3
"""Print the close-state line a session ends with, computed from git instead of typed.

WHY THIS EXISTS
---------------
In the 2026-11-09 to 2026-12-03 window the operator had to ask whether the work was committed, the
lessons saved or the session safe to close in 8 of 8 deep-dived sessions, and one hand-typed "ready
to close" was false: the hand-off it sat in would have had the next session redo finished work. A
line computed from the task's own paths cannot claim a commit that did not happen.

USAGE
-----
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/close_state.py" --slug <task slug> --paths <path> [<path> ...]
        [--running "<work you started that still runs>"] [--scratch "<your scratch folder>"] [--no-fetch]

`--paths` are the task's own files, relative to the repository root. The script prints one line in
the form the hand-off lint reads:

    Safe to close: yes - <notes>
    Safe to close: no - <reasons>; <notes>

It is `no` when a task path has uncommitted changes, or when the session declares work it started
that still runs (`--running`, repeatable): its own background jobs and agents, which no command here
can see. Notes, never a `no`: the commits not yet pushed, checked after a `git fetch` with prompts off
and a 30-second limit that ends what git started too (a fetch that fails or times out says the push
state is unknown), and the task's lessons, except that a pipe, a socket or a device in the place of a
lessons file is a `no` (below). The operator pushes, and may keep the lessons uncommitted, so neither
is a reason to keep a session open. A file outside `--paths`, such as another session's work in a
shared checkout, is not the task's and does not count.

So no lessons path is a task path, and a session need not pass one. A lessons path is the legacy
buffer `.ai/learnings.md`, the store `.ai/learnings/` or a path in it, read from the root:
`./.ai/learnings.md` is the buffer, while `docs/.ai/learnings.md` and `.ai/learnings-old.md` are
task paths. One passed in `--paths` is left out before git is asked, so it is never named as
uncommitted, and one that matches nothing is no refusal; a folder passed whole, such as `.ai` or
`.`, is measured without the lessons in it. The lessons note counts what they hold, and the line
adds no note of its own for them: the lessons note already names both places. In the 2026-12-15
retrospective 213 of 281 runs passed the legacy buffer, and 98 of 115 `no` lines named it.

A task path is the plain name of a file or folder, and git is asked about exactly that name, in its
`:(literal)` form. A `*`, `?` or `[` is a letter like any other: a file called `a[1].md` is found,
while a pattern such as `src/*.py` is not expanded, so it matches nothing unless a file has that
very name. For more than one file give the folder, or name each file. A deleted file is named
until its removal is committed; after that its name matches nothing any more, and only `--finished`
takes it, as a name that the commit the size is measured from holds (THE FRESH READER, below), so
that its removal is still tried on the reader's list. A folder above it works also where the name is
refused: in a repository below the folder, written with ./ or as an absolute path, or without --base
where the size needs one. Without quotes the shell expands the pattern, and leaves out a deleted file
and one in a folder further down. Git would read a path that starts with `:` as an
instruction (`:!docs` is everything but `docs`), so one is refused, unless a file or folder on disk,
in the index or in the last commit has exactly that name. Refused too are an empty path, and one that
goes up with `..` from a link or from a folder that is not there, which the disk and git read as two
different paths.

It is decided by git's own spelling of it. A disk that ignores letter case opens `Task.py` as the
`task.py` git holds, while git, which compares letter by letter, lists nothing for `Task.py`. So git
is asked about the path as given and in every spelling of what it opens: the index's, the last
commit's, which alone holds a file whose removal is staged, and the folder's own. A path that git
holds letter for letter is that file alone, whatever else git holds in other letters; but git is
asked about the folder's spelling too when it holds no such name, because the file was then renamed
in letter case. Where git takes the two names for one, as it does for ASCII letters on a disk that
ignores case, that rename is no change. A deleted file given in other letters still matches nothing.

A file that the last commit holds and the index does not is a removal that is not committed, also
when git status lists nothing for it. Git runs with its file monitor off, so it looks at each file
itself, and with its sparse index off: such an index holds a folder outside a sparse checkout as one
entry, and status, asked for a file in it, names no staged change. Status is silent too about a file
marked `--skip-worktree` or `--assume-unchanged`, and `ignoreSubmodules` can hide a submodule whose
folder is gone. So git compares these once more, by an index in a temporary folder that holds them
with no mark, and one that differs is uncommitted, named with "(git is told to skip it)", because
status will not show it. The line then says what to do: such a file can hold one person's local
settings, so it is never committed or unmarked just to reach a `yes`. Comparing it starts the
project's own clean filter, as status does too, though the file monitor is off. Uncommitted too is a
task path that is gone from the disk while the index holds it, also an `.ai` that held lessons alone.
What a sparse checkout merely leaves out of the folder is no change, and neither is a conflict of a
merge that was resolved as "ours": that file is as the last commit has it.

Known limits. The line is silent, as status is, about a file mode with `core.fileMode` off, about any
other change of a submodule with `ignore = all`, and about a changed file outside a sparse checkout
with `sparse.expectFilesOutsideOfPatterns` on. In a sparse checkout, a git before 2.41 cannot tell a
file that a person marked and deleted from one that is left out. A clean file marked
`--assume-unchanged` is a `no` when a sparse checkout leaves out the `.gitattributes` that sets its
line ends. A file with ` -> ` in its name counts as 2 changes when `git mv` renames it and both names
are given. Two states of a marked file are a wrong `yes`: an empty file added with `git add -N`, and
a file whose folder became a link to a folder that holds an equal file, unless the folder is given.

`--slug`, and `--paths` for one repository, are refused when given twice, because the first would be
dropped without a word.

Git runs in a session of its own. The limit, Ctrl-C, SIGTERM, SIGHUP and SIGQUIT end it with what it
started there, such as a fetch's ssh: with SIGTERM, at which git removes its lock files, and then
with SIGKILL, as soon as nothing holds git's output any more, at the latest after 5 seconds. So the
script ends up to 5 seconds later while git removes many locks, or while a program lets SIGTERM pass
or holds the output from a session of its own. A program that went to one, such as an ssh master
connection, runs on. As after a Ctrl-C on `git fetch` itself, the one lock that git is making in
that moment can stay. A fetch that writes more refs than git can clean up in the 5 seconds (above
about 50,000 where it was measured, fewer on a slower disk) can leave thousands, and the next fetch
stops at them. SIGKILL ends no git, also when it is sent to the script's whole process group: a
fetch goes on without it. Rarely, a signal is lost: Python drops one that comes in the instant in
which it clears away a git that has ended. The run then goes on, and only Ctrl-C ends it sooner.

THE SCRATCH NOTE
----------------
`--scratch <folder>`, repeatable, names a folder the task made its copies and test runs in, which no
command here can know. Each adds a note at the end of the line, in both forms: "<folder> holds <n> GB,
<n> repository copies among it", or "<folder> is empty". The size is the space the whole folder takes
on disk, a file with several names counted once, because most of it may lie in no repository. A
repository copy is a folder that holds a `.git`, a folder or a file; one inside another counts with
the outer one. No link in the folder is followed, no git runs and nothing is deleted. A search that
reaches 1,000,000 entries or 10 seconds stops, and then, as when something in the folder cannot be
read, each number is "at least". A folder that is missing or cannot be listed gives "what <folder>
holds is unknown: <why>". Whatever it finds, it is a note: never a reason for `no`, nor for exit 2.

THE LESSONS NOTE
----------------
"N lesson(s) for <slug> in .ai/learnings.md and .ai/learnings/" counts the entries of the legacy
buffer `.ai/learnings.md` whose Context opens with the slug, and every entry of the task's own store
files, `.ai/learnings/<slug>.md` and every `.ai/learnings/<slug>--<n>.md`, whatever `n`. An entry
is a `### [` heading outside a fenced block; a `### ` heading without `[` is not one. Each file is
read as the lint reads it: one leading byte order mark dropped, a CRLF and a lone CR each the end
of a line, then a line ends at the newline alone, so a line separator or a form feed inside a line
ends nothing. Only those files are read, so another task's file that cannot be read leaves the
count a number. A session with no task passes its file's stem, `<YYYY-MM-DD>-<topic>`, as `--slug`.

When the kit project of the working folder (`kit_project`: for a service a team map lists, with no
`.ai/` of its own, its team project) is another folder than the repository root, its store's
entries for the task count too, read the same way, and the note ends ", here and in the kit project
<path>". When that kit project cannot be measured, the line is `no`, naming what could not be read,
and the note gives no number.

When the legacy buffer or one of the task's files cannot be read (an `OSError`, a folder where the
file should be, or a symbolic link that names nothing), or `.ai/learnings/` cannot be listed, is a
file or is a link that names nothing, the note says "lesson count for <slug> unknown: <what could
not be read>" and gives no number: a store that could not be read is never reported as empty. A
missing legacy buffer, folder or task file holds no lesson. A file standing at `.ai` itself, or a
symbolic link there that names nothing, is a store that cannot be read. The system's error does not
say so everywhere: under a file it is `NotADirectoryError` on macOS and Linux and `FileNotFoundError`
on Windows, and under such a link always the second. So what stands above the path decides whether a
file is missing (`nothing_at`).

A pipe, a socket or a device in the place of the buffer or of one of the task's files, or a link that
leads to one, is not opened, because a read of it can wait for ever. The count is unknown then, and
the line is `no`, naming it and what to do, also when another of these files could not be read
either. A link to `/dev/stdin`, `/dev/fd/<n>` or `/proc/<n>/fd/<n>`, by further links too, counts as
one also when the null device or a file stands behind it. A link to the null device itself is an
empty file.

It reads the files of the checkout it runs in, and its kit project's: a build clone holds the task's
commits but not the session's lessons, so run it where the session wrote them (with --paths) and
read a clone only for the push state. 0 lessons after a task that recorded some is a wrong-folder signal.

A path git ignores (`.specs/` and `tasks/` in this repository, by ruling) cannot be committed, and it
stays on disk when the session ends. It is named in the notes ("N task path(s) git-ignored (kept on
disk, never committed): <paths>") and does not make the line `no` by itself. Git status still runs
over it, so a staged change of an ignored path counts like any other uncommitted change.

It is `no` too while a team usage file is uncommitted: a team's sharing run writes its records as a
new file in the team repository, and a file left uncommitted never reaches the team. The script
looks for a `.ai/team-usage/` folder in the repository root, in the root's parent folder, in each
git repository directly inside either, and in the kit project of the working folder, where a linked
worktree of a listed service shares from however far away it stands. Every file git's status lists there (untracked, changed,
staged or deleted) counts, whatever the folder's sharing setting, in the reason "N uncommitted team
usage file(s) in <folder>: <up to 3 paths>", with the folder relative to the root and the paths
relative to its repository. Git failing there, or passing its 30-second limit, is the reason "team
usage files could not be checked in <folder>", never a pass. A folder the user may not enter or
list is skipped silently, and with no team usage folder found the line is what it was before this
check.

SEVERAL REPOSITORIES
--------------------
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/close_state.py" --slug <task slug>
        --repo <dir> --paths <path> [<path> ...] [--repo <dir> --paths <path> ...] [--running "..."]
        [--scratch "..."]

A task that changed the team project and services gives each repository its own group: `--repo`
names the repository's top folder, and the `--paths` right after it are that repository's task
paths, relative to it. With no `--repo` the script behaves as described above. With groups, no
`--paths` may stand before the first `--repo`, and each `--repo` takes exactly one `--paths`.

The line names every repository by its folder name, or, where two groups' folders share a name, by
its path from the working folder: "<name>: N uncommitted task path(s): <paths>" is a reason, and
"<name>: N task path(s) git-ignored (kept on disk, never committed): <paths>", "<name>: N commit(s)
not pushed (cached, not fetched)" or "<name>: pushed (cached, not fetched)" a note. The ignored
paths are the ones git status lists as ignored, a folder whole, so a task folder that holds tracked
files is measured but not named. No fetch runs for a group, so its push note reads the
remote-tracking refs as they are. In a group's folder git runs only as `git --no-optional-locks
status`, `git --no-optional-locks ls-files` and `git rev-list`, and, for files that are marked, as
commands that read its settings and write an index in a temporary folder. The folder's parent is a
ceiling, so a folder that is no repository's top is never read as the repository around it. A
repository git cannot read is the reason "<name>: state unknown: <git's first error line>", and a
path that matches nothing there is the reason "<name>: task path matches nothing: <paths>": an
unknown is never a `yes`. The lessons note counts the store of the kit project of the working
folder, and the team usage check looks around that folder.

A REPOSITORY BELOW THE ROOT
---------------------------
Git in the root lists nothing that a repository inside it holds (a service cloned into the team
project, a submodule, a worktree in an ignored folder), so a task path there would read as clean.
In both forms such a path is measured in the repository that holds it, the nearest one above it, by
the same git commands and in the same words as a group, named by its path from the root:
"<folder>: N uncommitted task path(s): <paths>" and its own push state; the root's push note then
begins with the root's name. The root's git is still asked about the path, for a file that its
index holds. A lessons path of that repository is left out, as the root's own is.

A folder of the root given as a task path is searched for repositories. One directly inside it, such
as each service when `.` is given in a team project, is measured whole, so other work in it counts
too. Any other is only named, "N repository(ies) inside <folder> not measured: <paths>", because
scratch and fixture repositories lie there: one further down, one inside a measured repository, one
that a link stands for. The root's git still counts one it does not ignore as an untracked path. A
note also counts the folders inside it that cannot be listed, and says when the search stopped, after
20,000 folders. A task path that is, or lies in, a folder that cannot be listed is not measured,
because git reads that folder as empty: exit 2, or with groups `no` with "<name>: could not measure:
<why>".

A path through a link is not measured when it can reach another repository, because git lists nothing
behind a link: the run is refused (exit 2), or with groups the line is `no` with "<name>: could not
measure: <why>". Name the files or folders themselves.

Not seen: a link inside a given folder to a place within another repository or to a folder of
repositories; a repository past the first 20,000 folders that a link reaches; an uncommitted file
behind a link that stays in its repository, because git reads the link alone; and a submodule's new
commit that the root has not recorded, unless the submodule's folder is the path.

THE SIZE AT A FINISHED TASK
---------------------------
    ... close_state.py --slug <task slug> --paths <path> [<path> ...] --finished [--base <commit>]

`--finished` says the task is finished, and the size is measured: the lines added and removed in the
task paths (and in new files git does not ignore) outside tests, as `review_weight.py` counts them,
since the commit where HEAD left the default branch that `refs/remotes/origin/HEAD` names, after the
fetch. The commit of the task's start record is taken in its place when it is older on the same line,
so the task's work already on the default branch counts, and so do others' changes in the same paths
since the start. The record is looked for in the main worktree of the measured repository, of each
other measured repository and of the working folder's kit project (there also in a folder named for
the repository); one there that cannot be read makes the size "could not measure". `--base <commit>`
sets the base by hand; after a `--repo` it belongs to that repository, and where the task paths before
any `--repo` all lie in one repository below, to that one (with several: "could not measure"). A
repository below a task folder that the close measures is measured on its own, from its own default
branch. Any other repository in a task folder that the close names "not measured" (one further down, a
submodule or an ignored one among them) makes the task "could not measure: <path> is another repository:
give it its own --repo"; given its own `--repo`, it is measured with that group's task paths and base and
left out of the repository above it, so it is counted once, and two groups of one folder are measured
as one. A folder in a task folder that cannot be listed makes the size "could not measure" too. One
line stands above the last one: from 300 lines, "Size: <n> lines outside tests since <commit>, <n> of
them in <file>: more than a small task. Owed: the full closing review"; with `--base`, "Size: <n> lines
outside tests, measured from <commit>, given by hand", and when nothing at all differs from that
commit, also where every task path names a file that never counts, "Size: could not measure:
nothing differs from <commit>: give an earlier commit, or leave out what the task did not change";
with no change, only tests or uncounted files changed and none of them committed since the base
(once one is, it counts 0 lines), no known default branch, an unknown base or a git failure, "Size:
could not measure: <why>.
Owed: the full closing review". Several repositories are added up, "in <n> repositories", and one that
cannot be measured makes the task so. A task whose `.specs/<slug>/` holds `spec.md` or
`requirements.md`, in a measured repository or in the kit project, gets no size line and no reader
line. Without `--finished` the line "Not checked: size and reader. Add --finished when the task is
finished" stands above the last one, which is as it was. The size never changes the last line or the
exit code; the reader does.

THE FRESH READER AT A FINISHED TASK
-----------------------------------
`--finished` also asks for the fresh reader's report, `.ai/tmp/readers/<slug>.md` in the main
checkout of the repository (with groups, of the first group's), or in the kit project when that
checkout has no `.ai/` of its own (none, or one that holds working folders only, such as the `tmp/` of
a start record); the slug must then match `[a-z0-9][a-z0-9-]{0,50}`, so that the stem of a
lessons file, `<YYYY-MM-DD>-<topic>` with a topic of up to 40 characters, is one too. A reader
is owed by names and size (`review_weight.py`, "who gets a second reader"): a changed path of the list,
a test in a test folder, `conftest.py` excepted, and a settings file whose only change is its version line
left out (a test outside one is tried as a secrets, migration, hook, pipeline, dependency, check settings or
prompt file), a file in a folder that a
line `Prompt folders: …` of the repository's `AGENTS.md` names (one git ignores too), more than 100
lines outside tests, only tests changed, or a size that could not be measured. The last line of the
report that starts at the margin with `Verdict:`, `Waiting for:` or `Waived:`, outside a fenced
block and an HTML comment, counts; a line below it that starts with `Verdict:` or `Waiting for:` once
stripped of spaces and Markdown signs (`**Verdict**:` too), in any letter case, in a block or a
comment too, makes the report no verdict. `Verdict: pass` counts when the
report is newer than every changed path and every file that `--paths` names itself, changed or not
(for one that is gone, the folder it stood in); `Waived: "<words>" (<YYYY-MM-DD>)` counts and shows
the words, unless they stand in `<` and `>`, as the page's form does. A report that is there counts
where no reader is owed too; one that is no regular file, or cannot be read, is no verdict. Limits:
inside a folder that `--paths` names, only the files that differ from the base are aged, because a
branch switch gives unchanged files a new time: a file there changed back to its base after the report
is seen only when it is named itself, and a new file added and deleted again after the report is not
seen at all. The report counts by its file time alone, so a report of another task copied to this
name, or an old pass to which any line is added, passes; the script cannot know who wrote it. A verdict that Markdown hides still counts in a few
forms: in a block after a marker with words behind it or indented by four spaces, which ends the block
for the script and not for Markdown; in a comment that opens in the middle of a line or after another
on the same line; and in `<pre>`. A folder that git ignores whole and that a task path names whole
is tried on the reader's list by its own name only, not by the files in it: name such a file itself.
Where every task path names a file that never counts and nothing differs from the default branch, as
after a push, the files are tried by the names given, and a folder is not: name the files in it, or
give `--base`. Once one of the paths differs again, only what differs is tried: give `--base`. Where the base is not known, such a folder makes the size "could not measure".
One line stands below the size's:

    Reader: owed (<kind>: <path> | <n> lines | only tests | not measured) by a fresh agent, no report at <report>
    Reader: owed (<why>, or what the change does) by <who>, the review is not written yet (<report>)
    Reader: pass (<report>)
    Reader: pass (<report>), but the report names none of the changed files: what was read?
    Reader: open - <the words of the verdict> (<report>)
    Reader: no verdict in <report>
    Reader: no verdict in <report>: write the verdict as the last line, at the start of a line
    Reader: the report is older than the last change (<path>)
    Reader: waived by a person: "<words>" (<date>)

The first note of the last line is "finished, no reader owed by names and size" when no reader is
owed and no report is there, else "finished". Any `Reader:` line but a pass or a waiver puts the
reason "the fresh reader's pass is missing" before every other reason. What a change does, which no
name shows, outranks this list on the first page of `post-task-review`; the script cannot see it.

The list is tried on the task paths, so a file that the session forgot to name would owe nobody a reader.
Above the reader's line stands, for each measured repository with such files,

    Not in --paths, changed since <commit>: <file> (<kind>), <file> (<kind>) and <n> more. Whose are they?
        If they are this task's, name them and run this again

It asks about changed files, committed since the base or not, that the list knows by a kind and no task path
names; any other file left out of `--paths` is not named. Three stand there by name: first those that a commit
holds together with a task path, then those that nobody committed, then the file changed last. It only asks: in
a checkout that several sessions share they are often another one's. Without `--base` a long branch brings its
earlier tasks along, and the line says so: with `--base` all that is left is the task's, or of somebody who
worked beside it. A file of the person's own that git lists as untracked is asked about at every close, until a
line in `.git/info/exclude` names it. The question changes nothing else.

THE CHECKS AT A FINISHED TASK
-----------------------------
`--finished`, with a spec or without, also reads what the session noted of its checks with the neighbour
`gate_run.py`, and which commands the repository's `AGENTS.md` marks as checks (`gate_run.marked`). Below
the size's line stand, with several repositories each as `Checks (<name>): `,

    Checks: passed: <command> (<last line of its output>; <when>)
    Checks: passed before <path> and <n> more changed: <command>
    Checks: FAILED: <command> (exit <n>, <when>)
    Checks: ended with 0, but its last line counts failures: <command> (<that line>; <when>)
    Checks: no result: <command> (started <when>)
    Checks: no record of <command>, <command> (AGENTS.md marks <m> of its <n> commands; not marked:
        <command>; the records are the session's own)

The newest run of a command counts. What the files held at its start is held against what they hold now,
never their times: a commit, or a close in another worktree, makes no pass old; an edit of a file of the
task does, also one during the run, while other changed files are only counted. No line makes the last
one `no`. A check that failed on the files as they are, or has no result, puts the note "a recorded check
failed or has no result" behind "finished". The session that reports wrote the records itself: they help
against forgetting, not against deceit. The page `references/recording-checks.md` says what to do about
each line.

THE LIST OF OPEN FAULTS AT A FINISHED TASK
------------------------------------------
`--finished`, with a spec or without, also reads the change's list of open faults,
`.ai/tmp/faults/<slug>.md`, which lies where the reader's report would (above); the page
`references/open-faults.md` says what goes on it. Its first line is `Searched: <the texts read>`;
each line that begins with `- ` or `1. `, however far in, is one fault, and an optional line
`Posted: <link>` says where others can read the list. A file with any other line in it, such as a
table, a heading, a code block or the second line of a row, is no list: what the script cannot read
is never "none open". One line stands below the reader's:

    Faults: no list at <list>: <what to write, and by which page>
    Faults: <n> open: <the first> (no `Posted:` line: only this computer has the list)
    Faults: none open, <n> ended, <n> of them set aside as no fault

A fault has ended when its row begins with `fixed <commit>`, `no fault: <proof>` or
`left: "<the person's words>" (<YYYY-MM-DD>)`; every other row is open, whatever word it begins with.
The script looks no commit up and weighs no proof. Below a list that is read stands its line
`Read by: <each commit, with who read it>` as it is, or `Read by: not on the list: ...`, which is
never a reason for `no`. The line `Faults:` changes the last one only where the
`AGENTS.md` of a measured repository or of the kit project holds the line `Open faults: hold`, read as
`Prompt folders:` is: then a missing list or an open fault is a reason for `no`.

THE PROJECT'S SETTINGS AT A FINISHED TASK
-----------------------------------------
Without a spec, `--finished` also reads the settings of each measured repository's kit project
(`kit_project`; the repository itself when it has none), and for the changed files in a folder of it
that holds `.ai/` of its own those of that folder: `[settings]` in its `.ai/team-kit.toml`
and in `~/.lemmi-ai-kit.toml` (`settings_at_close` in `review_weight.py`; the page
`references/settings.md` of the `kit-setup` skill). Only when something differs, lines stand first,
each different one once, the brackets naming the project's folder:

    Setting (<project>): does not count: <file>, line <n>: <problem>
    Setting (<project>): small-tasks = full (<whose>). Owed: the full closing review
    Setting (<project>): small-tasks = <value> (yours; the team's file says <value>)
    Setting (<project>): the settings of the team project <name> do not count here, because
        <project> has an .ai/ folder of its own
    Setting (<folder>): the settings of <name> do not count here, because <folder> has an .ai/
        folder of its own

The last but one comes in a service that a team map lists and that holds `.ai/` of its own, which
comes first (`kit_project`), when that team project has a setting or a line that cannot be used; the
last for a folder inside a repository, when the kit project of that repository has one. A
change of a team's file also makes a reader's report written before it too old.

Where names and size owe no reader, a setting can: `(risk-paths: <path>)` for a changed file that a
path of the team's matches, `(the team's settings: .ai/team-kit.toml)` for a change of that file
since the base, committed or not, whatever the task paths name (only uncommitted when the base is
not known; in a kit project that is a repository of its own, `(the team's settings:
<project>/.ai/team-kit.toml)`, since HEAD left its default branch, or only uncommitted when git
cannot tell where), `(small-tasks = reader, <whose>)`. The team's settings are named in place of
`not measured` too. A setting never takes a reader away. A line of the team's file that cannot be
used makes `small-tasks` count as `full` until it is repaired.

With `--finished`, with a spec or without, each `[[settings.close-steps]]` of the team's file whose
`when` paths a changed file of that kit project matches prints its sentence right above the last
line, each different line once (`project_steps` in `review_weight.py`):

    Project step (<path> and <n> more): <do> Say what came of it.

It runs nothing and changes no other line.

EXIT CODES
    0  the line was printed
    2  could not measure: not a git repository, no --paths, --slug or --paths given twice, a task
       path that matches nothing (a pattern among them), is refused as no plain name (above), is
       outside the repository, or is or lies in a folder that cannot be listed, a link that can
       reach another repository, git missing, failing or slower than its limit (nothing is printed);
       in a team usage folder's repository, git failing or passing its limit is a reason on the line
       instead; with --repo groups, only git missing, or options or groups given wrongly, and every
       repository's own failure is a reason on the line
"""

from __future__ import annotations

import argparse
import datetime
import errno
import ntpath
import os
import posixpath
import re
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path
from types import FrameType, ModuleType
from typing import Any, NamedTuple

FETCH_SECONDS = 30
# How long git, and what it started, may take to end by themselves before they are killed: git needs
# about 4 seconds to remove the locks of a fetch that writes 50,000 refs. Of a larger one some stay.
END_SECONDS = 5
# Settings that point git at another repository, and those that change how git reads a path. Every
# git here names its own folder and says how each path is read, so none is passed on: an exported
# GIT_DIR and GIT_WORK_TREE would answer for the repository they name, and GIT_LITERAL_PATHSPECS
# would make `:(literal)` a part of the name.
PINNED = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_LITERAL_PATHSPECS",
    "GIT_GLOB_PATHSPECS",
    "GIT_NOGLOB_PATHSPECS",
    "GIT_ICASE_PATHSPECS",
)
LEGACY = ".ai/learnings.md"
STORE = ".ai/learnings"
# Leave every lessons file out of a task path given as a folder, such as `.ai` or `.`. Only ever
# added beside a task path: a pathspec of excludes alone would make git status read the whole tree.
LESSONS_EXCLUDED = (f":(exclude){LEGACY}", f":(exclude){STORE}")
# The lint's fence: one toggle per marker line, the markers themselves inside (checks.FENCE_RE).
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
ENTRY_HEAD = "### ["
# What a link with one of these names opens is what the caller of this script holds open.
CALLERS_FILE_RE = re.compile(
    r"/dev/(?:stdin|stdout|stderr|fd/.*)|/proc/.*/fd/.*", re.IGNORECASE
)
TEAM_USAGE = (".ai", "team-usage")
TEAM_STATUS_SECONDS = 30
# The folders a search for repositories inside a task path visits before it stops and says so.
SEARCHED_FOLDERS = 20_000
UNLISTED = "folder(s) in it cannot be listed"
# What the search of one scratch folder looks at before it stops and says "at least".
SCRATCH_ENTRIES = 1_000_000
SCRATCH_SECONDS = 10


class Unmeasured(Exception):
    """Raised when git cannot answer: the line would be a guess, so nothing is printed."""


class Unreadable(Exception):
    """A lessons file or the store folder that cannot be read: the count is unknown, never 0."""


class NotARegularFile(Unreadable):
    """A pipe, a socket or a device in the place of a lessons file: the line is `no` too."""


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


class Starting:
    """Keeps a signal that comes while git starts, until `git` holds the process. Raised before that,
    the signal would end the run and leave git, with what it starts, to nobody."""

    def __init__(self) -> None:
        self.now = False
        self.kept: list[int] = []

    def done(self) -> None:
        """Git is held, or did not start: end the run now if a signal came."""
        self.now = False
        if self.kept:
            stop_run(self.kept.pop(0), None)


STARTING = Starting()


def git(
    root: Path,
    *args: str,
    timeout: int = 60,
    ceiling: str | None = None,
    index: str | None = None,
    given: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run git with prompts off, so a fetch that needs credentials fails instead of waiting, and in
    a session of its own, so what it starts, such as a fetch's ssh, ends with it at the limit, at an
    interrupt or at a signal that `stop_run` answers.
    The sparse index is off, or status and ls-files name nothing in a folder that it holds as one
    entry. That changes how git reads the index, and nothing here writes one. The file monitor is off
    too: git's own can hang at its start, and git believes a hook that leaves a changed file out.
    `ceiling`, a folder git must not look for a repository in, is added to any the caller set.
    `index` is a file git takes for the repository's index, and `given` what it reads as its input."""
    env = {key: value for key, value in os.environ.items() if key not in PINNED}
    env |= {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    if ceiling is not None:
        held = os.environ.get("GIT_CEILING_DIRECTORIES")
        env["GIT_CEILING_DIRECTORIES"] = (
            f"{held}{os.pathsep}{ceiling}" if held else ceiling
        )
    if index is not None:
        env["GIT_INDEX_FILE"] = index
    STARTING.now = True
    try:
        with subprocess.Popen(
            [find_program("git"), "-c", "index.sparse=false", "-c", "core.fsmonitor=", *args],
            cwd=root,
            stdin=subprocess.DEVNULL if given is None else subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            start_new_session=True,
        ) as started:
            try:
                STARTING.done()
                output, errors = started.communicate(given, timeout=timeout)
            except BaseException:  # the time is up, or a signal
                end_group(started)
                started.kill()
                raise
    except FileNotFoundError as exc:
        raise Unmeasured("git is not installed") from exc
    finally:
        STARTING.done()
    return subprocess.CompletedProcess(
        started.args, started.returncode, output, errors
    )


def end_group(started: subprocess.Popen[str]) -> None:
    """End git with what it started, all in the session of its own that `git` gave it: SIGTERM, at
    which git removes its lock files, then SIGKILL for what is left. SIGKILL alone left them behind,
    and every later git that needs the same lock stopped at it.

    In between it waits until nothing holds git's two pipes any more, `END_SECONDS` at most; a
    second signal cuts the wait short. It does not collect git before the last signal: the number of
    a process that is not collected, here also the group's, is given to nobody else. Only a git that
    ended by itself in the quarter second after a Ctrl-C was collected by Python, and then the
    signals find no group, or what git left in it."""
    try:
        with suppress(AttributeError, OSError):  # Windows has no `killpg`
            os.killpg(started.pid, signal.SIGTERM)
            until = time.monotonic() + END_SECONDS
            with selectors.DefaultSelector() as pipes:
                for pipe in (started.stdout, started.stderr):
                    if pipe is not None and not pipe.closed:
                        pipes.register(pipe, selectors.EVENT_READ)
                while pipes.get_map() and (left := until - time.monotonic()) > 0:
                    for ready, _ in pipes.select(left):
                        if not os.read(ready.fd, 65_536):
                            pipes.unregister(ready.fileobj)
    finally:
        # Its own `suppress`: macOS refuses a signal to a group of ended processes alone, and that
        # error would take the place of a signal that came during the wait, and the run would go on.
        with suppress(AttributeError, OSError):
            os.killpg(started.pid, signal.SIGKILL)


def is_lessons_path(root: Path, path: str) -> bool:
    """Whether a task path names the legacy buffer, the store folder or a path in it, read from
    the root after `.` and `..` are resolved in the text: `./.ai/learnings.md` is the buffer, and
    `docs/.ai/learnings.md`, `.ai/learnings-old.md` and a path outside the root are not."""
    try:
        parts = Path(os.path.normpath(root / path)).relative_to(root).parts
    except ValueError:
        return False
    return parts == tuple(LEGACY.split("/")) or parts[:2] == tuple(STORE.split("/"))


def literal(path: str) -> str:
    """The pathspec for exactly this name. Git reads a path as a pattern, and one that starts with
    `:` as an instruction, so every task path that status or ls-files is given goes through here."""
    return f":(literal){path}"


def nothing_matches(paths: list[str]) -> str:
    """What is said of task paths that name nothing, with what to do about one."""
    if any(set("*?[") & set(path) for path in paths):
        hint = (
            "a pattern is not expanded: give the folder, or name each file, a deleted one too; "
            "without quotes the shell leaves deleted files out"
        )
    else:
        hint = (
            "check the name, or give a folder above it: for a deleted file that works also where "
            "its own name is refused, in a repository below the folder, written with ./ or as an "
            "absolute path, or without --base where the size needs one"
        )
    return f"task path matches nothing: {', '.join(paths)} ({hint})"


def held_at_base(
    folder: Path, paths: list[str], given: str | None, slug: str
) -> list[str]:
    """Those of `paths`, names that match nothing on disk, in the index or in the last commit, that
    the commit the size is measured from holds (`review_weight.size_base`): files the task deleted,
    their removal committed. At the task's close such a name stays a task path, so that its removal
    is still tried on the reader's list; leaving it out took the reader away. None when that commit
    is not known."""
    if not paths:
        return []
    import review_weight  # the neighbour in this folder, which Python searches first

    try:
        base, _ = review_weight.size_base(folder, given, slug)
        held = review_weight.nul_fields(
            review_weight.git(
                folder,
                "ls-files",
                "-z",
                f"--with-tree={base}",
                "--",
                *map(literal, paths),
            )
        )
    except review_weight.Unmeasured:
        return []
    return [
        path
        for path in paths
        if any(each == path or each.startswith(f"{path.rstrip('/')}/") for each in held)
    ]


def classify_paths(
    root: Path, paths: list[str]
) -> tuple[list[str], list[str], list[str]]:
    """Split the task's paths into (unmatched, ignored, measurable).

    Unmatched: absent from disk, index and last commit. `git status -- <path>` prints nothing for a
    path that matches nothing, so a mistyped path read as clean and the line said yes (the cold read
    of 2026-12-03 fired it). What the last commit alone holds was removed and is not committed, and
    `report` counts it, whether status lists it or not; a folder of which it holds lessons alone is
    unmatched, because they never count. Ignored: present, and git ignores it (`.specs/` and
    `tasks/` here, by ruling): git can never commit it, so it is named in the notes, where it used
    to refuse the whole line. Measurable: every path that is not unmatched, ignored ones included,
    because git status still lists a staged change of an ignored path and never lists an untracked
    ignored file."""
    unmatched: list[str] = []
    ignored: list[str] = []
    measurable: list[str] = []
    for path in paths:
        if not on_disk(root, path):
            (measurable if is_held(root, path) else unmatched).append(path)
        else:
            # It takes no `:(literal)`. It reads no patterns either, and a whole path never starts
            # with `:`.
            whole = os.path.join(root, path)
            if git(root, "check-ignore", "-q", "--", whole).returncode == 0:
                ignored.append(path)
            measurable.append(path)
    return unmatched, ignored, measurable


def is_held(root: Path, path: str, ceiling: str | None = None) -> bool:
    """Whether the index holds the path, or else the last commit does, the lessons in it left out.
    Git itself is asked, because on macOS it composes the accents of its arguments."""
    named = ("--", literal(path))
    if git(root, "ls-files", "--error-unmatch", *named, ceiling=ceiling).returncode == 0:
        return True
    # With no commit yet git fails here, and prints no name.
    last = ("ls-files", "--with-tree=HEAD", *named, *LESSONS_EXCLUDED)
    return git(root, *last, ceiling=ceiling).stdout != ""


def entries(text: str) -> list[list[str]]:
    """Each entry's unfenced lines, its heading first.

    A `### [` heading outside a fenced block opens an entry; any other unfenced `## ` or `### `
    heading closes it and opens none, so a `### ` heading without `[` is not an entry.
    Lines are the store's one line model, the lint's: a CRLF and a lone CR each end a line, and
    then a line ends at the newline alone, so a line separator or a form feed inside a line ends
    nothing (`read_text` has already dropped a byte order mark)."""
    found: list[list[str]] = []
    current: list[str] | None = None
    fenced = False
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if FENCE_RE.match(line) is not None:
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.startswith(("## ", "### ")):
            current = [line] if line.startswith(ENTRY_HEAD) else None
            if current is not None:
                found.append(current)
        elif current is not None:
            current.append(line)
    return found


def nothing_at(path: Path) -> bool:
    """Whether a path the system did not find is missing: nothing stands there, and the nearest entry
    above it is a folder, or a link to one. A file above it, for which Windows raises the same
    `FileNotFoundError` as for a missing file, or a link that names nothing, there or above, is a
    store that cannot be read."""
    if os.path.lexists(path):
        return False
    above = next((each for each in path.parents if os.path.lexists(each)), None)
    return above is None or os.path.isdir(above)


def is_no_file(path: Path) -> bool:
    """Whether `path` is a pipe, a socket or a device, or a link to one: a read of it can wait for
    ever, and git carries a link to `/dev/stdin` into every clone. That one is told by its name, once
    each link to a folder on the way is followed, because the caller's input behind it can be a file
    or the null device too. A link to the null device itself says "nothing here" and is an empty file,
    as for the lint (checks.read_text)."""
    named = str(path)
    for _ in range(40):  # as many links as Linux follows
        folder = os.path.realpath(os.path.dirname(named))
        named = os.path.join(folder, os.path.basename(named))
        if CALLERS_FILE_RE.fullmatch(named) is not None:
            return True
        if not os.path.islink(named):
            break
        named = os.path.join(folder, os.readlink(named))
    mode = os.stat(path).st_mode
    ends = stat.S_ISREG(mode) or stat.S_ISDIR(mode)
    return not ends and not os.path.samefile(path, os.devnull)


def read_text(root: Path, relative: str, *, missing_ok: bool = False) -> str:
    """The file's text, as the lint reads it: one leading byte order mark dropped, bytes that are
    not UTF-8 replaced, and universal newlines, so a CRLF and a lone CR each end a line. Nothing
    at the path (`nothing_at`) is "" when `missing_ok`: no file holds no lesson.

    Any other `OSError` raises Unreadable: a folder where the file should be, a path under a file at
    `.ai` and a symbolic link that names nothing, at the path or at `.ai`, each a store that cannot
    be read, among them. What is no file (`is_no_file`) is not opened: NotARegularFile."""
    path = root / relative
    try:
        if is_no_file(path):
            raise NotARegularFile(f"cannot read {relative} (not a regular file)")
        data = path.read_bytes()
    except OSError as exc:
        if missing_ok and isinstance(exc, FileNotFoundError) and nothing_at(path):
            return ""
        why = exc.strerror or type(exc).__name__
        raise Unreadable(f"cannot read {relative} ({why})") from exc
    text = data.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def task_files(root: Path, slug: str) -> list[str]:
    """The task's own store files, sorted by path: `<slug>.md` and every `<slug>--<n>.md`.

    A slug never holds `--`, so no other task's file opens with `<slug>--`. No folder holds no
    file (`nothing_at`); a file at `.ai/learnings`, where the folder should be, a symbolic link
    there that names nothing, a folder that cannot be listed, or a file or such a link at `.ai`, is
    a store that cannot be read, never "no store"."""
    folder = root / STORE
    try:
        names = os.listdir(folder) if stat.S_ISDIR(os.stat(folder).st_mode) else None
    except OSError as exc:
        if isinstance(exc, FileNotFoundError):
            if nothing_at(folder):
                return []
            if folder.is_symlink():
                raise Unreadable(f"{STORE} is a symbolic link that names nothing") from exc
        why = exc.strerror or type(exc).__name__
        raise Unreadable(f"cannot list {STORE}/ ({why})") from exc
    if names is None:
        raise Unreadable(f"{STORE} is a file where the store folder should be")
    part = f"{slug}--"
    return sorted(
        f"{STORE}/{name}"
        for name in names
        if name == f"{slug}.md" or (name.startswith(part) and name.endswith(".md"))
    )


def lessons_for(root: Path, slug: str) -> int:
    """The task's lessons: the legacy buffer's entries whose Context opens with the slug, quoted
    or not, and every entry of the task's own store files. When any of them is Unreadable the others
    are still looked at, and `told` says which one is raised."""
    opens = re.compile(rf"- \*\*Context\*\*:\s*[`'\"(\[]?{re.escape(slug)}(?![\w-])")
    count = 0
    failed: list[Unreadable] = []
    try:
        for entry in entries(read_text(root, LEGACY, missing_ok=True)):
            context = next(
                (line for line in entry if line.startswith("- **Context**:")), ""
            )
            if opens.match(context) is not None:
                count += 1
    except Unreadable as exc:
        failed.append(exc)
    try:
        own = task_files(root, slug)
    except Unreadable as exc:
        own = []
        failed.append(exc)
    for relative in own:
        try:
            count += len(entries(read_text(root, relative)))
        except Unreadable as exc:
            failed.append(exc)
    if failed:
        raise told(failed)
    return count


def told(failed: Sequence[Unreadable]) -> Unreadable:
    """The failure that the line names: the first that makes it a `no` (NotARegularFile), else the
    first of all."""
    return next((each for each in failed if isinstance(each, NotARegularFile)), failed[0])


# --- kit project: begin ---------------------------------------------------------------------------
# A copy of the support CLI's lemmi_ai_kit.workspace.kit_project, byte for byte the same in every
# standalone file that holds this block (skill scripts and hooks), each of which imports only the
# standard library. tests/test_kit_project.py names them, holds them equal to one another and their
# answers equal to the support CLI's. Edit all of them together, or none.
class KitProjectUnknown(Exception):
    """The kit project cannot be measured: `path` names what could not be read, `what` says why.
    Which project a session's lessons and usage belong in is then unknown."""

    def __init__(self, path: str, what: str) -> None:
        super().__init__(f"{path}: could not measure: {what}")
        self.path = path
        self.what = what


# A line: its number from 1, its text, and whether it is fenced.
_KpLine = tuple[int, str, bool]
_KP_MAP_PARTS = (".ai", "team-map.md")
_KP_COLUMNS = (
    "Service",
    "Owner",
    "Language",
    "Rules file",
    "Test command",
    "Produces",
    "Consumes",
)
_KP_NOT_OPENED = "it resolves outside the workspace or cannot be resolved; not opened"
_KP_MAP_BYTES = 4 * 1024 * 1024  # workspace.MAP_BYTES
_KP_POINTER = b"gitdir: "  # workspace.GIT_POINTER
_KP_POINTER_BYTES = 64 * 1024  # workspace.GIT_POINTER_BYTES
# The patterns of workspace.MARKER_RE and spec_tables' fence, delimiter-row and cell readers, kept
# as text and compiled by `re`'s own cache, so no file gains a compiled pattern of its own.
_KP_MARKER = r"\s*<!--\s*lemmi-ai-kit:(?P<edge>begin|end)\s+(?P<id>[A-Za-z0-9_-]+)(?:\s.*?)?-->\s*"
_KP_FENCE = r"\s*(?P<run>`{3,}+(?!.*`)|~{3,})(?P<rest>.*)"
_KP_DELIMITER = r"\s*(?:\|\s*)?:?-+:?\s*(?:\|\s*:?-+:?\s*)*(?:\|\s*)?"
_KP_PIPE = r"(?<!\\)\|"
# The working folders of a `.ai/`, and what macOS writes in a folder opened in Finder
# (workspace.WORKING_FOLDERS, workspace.FINDER_FILE).
_KP_WORKING = frozenset({"handoffs", "retrospectives", "tasks", "tmp"})
_KP_FINDER = ".DS_Store"


def _kp_marks(folder: str, entry: str) -> bool:
    """Whether `folder`'s `.ai` or `.git` entry marks it a project: `.ai` a folder, `.git` a
    folder or a worktree's file (checks.marks_a_project)."""
    path = os.path.join(folder, entry)
    return os.path.isdir(path) or (entry == ".git" and os.path.isfile(path))


def _kp_own(folder: str) -> bool:
    """Whether `folder` holds a `.ai/` folder of its own for rules 1 and 2: one that is empty,
    cannot be listed, or holds a name besides `.DS_Store` that is no working folder. One that
    holds only working folders is passed over (workspace._working_only)."""
    if not _kp_marks(folder, ".ai"):
        return False
    try:
        with os.scandir(os.path.join(folder, ".ai")) as entries:
            names = {entry.name for entry in entries} - {_KP_FINDER}
    except OSError:
        return True
    return not names or not names <= _KP_WORKING


def _kp_bytes(opened: str, limit: int | None) -> bytes | None:
    """The bytes of the file at `opened` when it is a regular file of at most `limit` bytes (any
    size with no limit), else None: opened without waiting and statted open, so a named pipe or
    a device never holds a hook, and read no further than one byte past `limit`
    (workspace._bytes_within). OSError when it cannot be opened or read."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(opened, flags)
    try:
        if os.fstat(descriptor).st_mode & 0o170000 != 0o100000:  # not stat.S_ISREG
            return None
        with open(descriptor, "rb", closefd=False) as handle:
            data = handle.read(-1 if limit is None else limit + 1)
    finally:
        os.close(descriptor)
    return data if limit is None or len(data) <= limit else None


def _kp_seen(path: str, named: str) -> bool:
    """Whether anything sits at `path`, a link not followed; could not measure naming `named` when
    the system refuses to say."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"it could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return True


def _kp_is_file(path: str, named: str) -> bool:
    """Whether `path` is a regular file, links followed; could not measure naming `named`."""
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return os.path.isfile(path)


def _kp_is_link(path: str) -> bool:
    """A symlink, or on Windows a junction (stat.IO_REPARSE_TAG_MOUNT_POINT)."""
    if os.path.islink(path):
        return True
    if sys.platform == "win32":
        try:
            return os.lstat(path).st_reparse_tag == 0xA0000003
        except OSError:
            return False
    return False


def _kp_same(first: str, second: str) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(
        os.path.abspath(second)
    )


def _kp_within(path: str, root: str) -> bool:
    path, root = os.path.normcase(path), os.path.normcase(root)
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # another drive
        return False


def _kp_guard(workspace: str, path: str) -> str | None:
    """`path` resolved, when it stays inside `workspace` read lexically and after its links are
    followed; None when it leaves (workspace.guard)."""
    root = os.path.normpath(os.path.abspath(workspace))
    lexical = os.path.normpath(os.path.join(root, path))
    if not _kp_within(lexical, root):
        return None
    try:
        resolved = os.path.realpath(lexical)
        real_root = os.path.realpath(root)
    except (OSError, ValueError):
        return None
    return resolved if _kp_within(resolved, real_root) else None


def _kp_fence(text: str) -> tuple[str, str] | None:
    match = re.fullmatch(_KP_FENCE, text)
    return None if match is None else (match["run"], match["rest"].strip())


def _kp_closes(run: str, opening: str) -> bool:
    return run[0] == opening[0] and len(run) >= len(opening)


def _kp_spans(texts: list[str]) -> list[tuple[int, int | None]]:
    """The fenced blocks among `texts`, each its opening index and its closing one, None for a
    block that runs to the end (spec_tables._fence_spans)."""
    spans: list[tuple[int, int | None]] = []
    opened: tuple[int, str] | None = None
    for index, text in enumerate(texts):
        fence = _kp_fence(text)
        if fence is None:
            continue
        if opened is None:
            opened = (index, fence[0])
        elif _kp_closes(fence[0], opened[1]) and not fence[1]:
            spans.append((opened[0], index))
            opened = None
    if opened is not None:
        spans.append((opened[0], None))
    return spans


def _kp_refuse_open_fences(path: str, texts: list[str]) -> None:
    for first, last in _kp_spans(texts):
        if last is None:
            raise KitProjectUnknown(path, "a code block that is never closed")
        opening = _kp_fence(texts[first])
        for text in texts[first + 1 : last]:
            inner = _kp_fence(text)
            if opening and inner and _kp_closes(inner[0], opening[0]):
                why = "a code block that holds the opening fence of another block"
                raise KitProjectUnknown(path, why)


def _kp_read(path: str, opened: str, markdown: bool) -> list[_KpLine]:
    """The lines of the file at `opened`, named `path`: could not measure when it cannot be read
    or is not UTF-8 text, and for a Markdown file when a code block cannot be closed
    (spec_tables.read_document)."""
    try:
        data = _kp_bytes(opened, None)
    except FileNotFoundError:
        raise KitProjectUnknown(path, "the file is absent") from None
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(path, why) from None
    if data is None:
        raise KitProjectUnknown(path, "the file is no regular file; not read")
    body = data.removeprefix(b"\xef\xbb\xbf")
    if b"\0" in body:
        why = "the file holds a NUL character, so it is not UTF-8 text"
        raise KitProjectUnknown(path, why)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise KitProjectUnknown(path, "the file is not UTF-8 text") from None
    texts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if texts and not texts[-1]:
        texts.pop()
    if markdown:
        _kp_refuse_open_fences(path, texts)
    fenced = [False] * len(texts)
    for first, last in _kp_spans(texts):
        for index in range(first, len(texts) if last is None else last + 1):
            fenced[index] = True
    return [
        (number, line, mark)
        for number, (line, mark) in enumerate(zip(texts, fenced, strict=True), start=1)
    ]


def _kp_blocks(path: str, lines: list[_KpLine], block: str) -> list[list[_KpLine]]:
    """The bodies of every `block` block of `lines`; could not measure for a broken marker
    (workspace.blocks_in)."""
    found: list[list[_KpLine]] = []
    opened: int | None = None
    for number, text, fenced in lines:
        match = None if fenced else re.fullmatch(_KP_MARKER, text)
        if match is None or match["id"] != block:
            continue
        if match["edge"] == "begin":
            if opened is not None:
                why = f"a second begin marker of {block} before the end of the one at line {opened}"
                raise KitProjectUnknown(path, why)
            opened = number
            continue
        if opened is None:
            why = f"an end marker of {block} with no begin marker"
            raise KitProjectUnknown(path, why)
        found.append(lines[opened : number - 1])
        opened = None
    if opened is not None:
        raise KitProjectUnknown(path, f"a begin marker of {block} with no end marker")
    return found


def _kp_marked_blocks(workspace: str, path: str, block: str) -> list[list[_KpLine]]:
    """Every `block` block of the Markdown file at `path`; none when it is absent or no regular
    file (workspace.marked_blocks)."""
    if not _kp_seen(path, path):
        return []
    guarded = _kp_guard(workspace, path)
    if guarded is None:
        raise KitProjectUnknown(path, _KP_NOT_OPENED)
    if not _kp_is_file(guarded, path):
        return []
    return _kp_blocks(path, _kp_read(path, guarded, True), block)


def _kp_cells(text: str) -> list[str]:
    stripped = text.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(_KP_PIPE, stripped)]


def _kp_is_row(line: _KpLine) -> bool:
    return not line[2] and "|" in line[1] and bool(line[1].strip())


def _kp_piped(line: _KpLine) -> bool:
    return line[1].lstrip().startswith("|")


def _kp_is_folder_name(name: str) -> bool:
    return bool(name) and name not in (".", "..") and not ({"/", "\\"} & set(name))


def _kp_values(cell: str) -> list[str]:
    """The values of a list cell, split at each comma outside parentheses
    (spec_tables.split_values with the empty token `-`)."""
    text = cell.strip()
    if not text or text == "-":
        return []
    values: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "," and depth == 0:
            values.append("".join(current).strip())
            current = []
            continue
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        current.append(char)
    values.append("".join(current).strip())
    return values


def _kp_table_starts(lines: list[_KpLine]) -> list[int]:
    starts: list[int] = []
    index = 0
    while index + 1 < len(lines):
        header, delimiter = lines[index], lines[index + 1]
        if (
            _kp_is_row(header)
            and _kp_is_row(delimiter)
            and re.fullmatch(_KP_DELIMITER, delimiter[1])
        ):
            starts.append(index)
            index += 2
            while index < len(lines) and _kp_is_row(lines[index]):
                index += 1
            continue
        index += 1
    return starts


def _kp_table(path: str, body: list[_KpLine]) -> tuple[list[str], list[list[str]]]:
    """The columns and the rows of the one table in a `team-map` block's body, with every refusal
    of the table reader (spec_tables.read_table)."""
    starts = _kp_table_starts(body)
    if len(starts) != 1:
        why = "no table" if not starts else "a second table"
        raise KitProjectUnknown(path, f"{why} under the team-map block")
    columns = _kp_cells(body[starts[0]][1])
    if len(_kp_cells(body[starts[0] + 1][1])) != len(columns):
        why = "the table under the team-map block has a delimiter row unlike its header"
        raise KitProjectUnknown(path, why)
    if len(set(columns)) != len(columns):
        why = "the table under the team-map block repeats a column"
        raise KitProjectUnknown(path, why)
    missing = [column for column in _KP_COLUMNS if column not in columns]
    if missing:
        why = f"the table under the team-map block has no {', '.join(missing)} column"
        raise KitProjectUnknown(path, why)
    rows: list[list[str]] = []
    after = starts[0] + 2
    while after < len(body) and _kp_is_row(body[after]):
        cells = _kp_cells(body[after][1])
        if len(cells) != len(columns):
            why = f"a row of the table under the team-map block has {len(cells)} cells"
            raise KitProjectUnknown(path, why)
        rows.append(cells)
        after += 1
    piped = all(_kp_piped(line) for line in body[starts[0] : after])
    for line in body[after:]:
        if _kp_is_row(line) and (_kp_piped(line) or not piped):
            why = "a row after the end of the table under the team-map block"
            raise KitProjectUnknown(path, why)
    return columns, rows


def _kp_services(path: str, body: list[_KpLine]) -> frozenset[str]:
    """The services a `team-map` block's table lists whose names each name one folder, with every
    refusal of the team map's reader (spec_tables.read_team_map_table)."""
    columns, rows = _kp_table(path, body)
    names: set[str] = set()
    for cells in rows:
        row = dict(zip(columns, cells, strict=True))
        service = row["Service"]
        if service in ("", "-") or "," in service:
            why = "the team-map block: a Service cell is empty or names more than one value"
            raise KitProjectUnknown(path, why)
        if "" in _kp_values(row["Produces"]) or "" in _kp_values(row["Consumes"]):
            why = "the team-map block: a list cell holds an empty value between two commas"
            raise KitProjectUnknown(path, why)
        if _kp_is_folder_name(service):
            names.add(service)
    return frozenset(names)


def _kp_names_listed(lines: list[_KpLine]) -> frozenset[str]:
    """The service names `lines` list, read leniently (workspace._names_listed)."""
    rows = [line[1] for line in lines if _kp_is_row(line)]
    header = next(
        (index for index, row in enumerate(rows) if "Service" in _kp_cells(row)), None
    )
    if header is None:
        return frozenset()
    column = _kp_cells(rows[header]).index("Service")
    names: set[str] = set()
    for row in rows[header + 1 :]:
        cells = _kp_cells(row)
        if re.fullmatch(_KP_DELIMITER, row) or column >= len(cells):
            continue
        if _kp_is_folder_name(cells[column]):
            names.add(cells[column])
    return frozenset(names)


def _kp_map_read_whole(parent: str, map_file: str) -> frozenset[str]:
    """The services of the map file `map_file` at `parent`, read with every refusal of the kit,
    a file with no `team-map` block or with two refused too (workspace._map_read_whole)."""
    blocks = _kp_marked_blocks(parent, map_file, "team-map")
    if len(blocks) != 1:
        why = f"the map file holds {len(blocks)} team-map blocks; it needs exactly one"
        raise KitProjectUnknown(map_file, why)
    return _kp_services(map_file, blocks[0])


def _kp_names_read_leniently(parent: str, map_file: str) -> frozenset[str]:
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        return frozenset()
    try:
        return _kp_names_listed(_kp_read(map_file, guarded, False))
    except KitProjectUnknown:
        return frozenset()


def _kp_has_repository(folder: str, services: frozenset[str]) -> bool:
    return any(os.path.lexists(os.path.join(folder, name, ".git")) for name in services)


def _kp_counts_at(parent: str, tracked: str, services: frozenset[str]) -> bool:
    """Whether a map at `tracked` listing `services` counts at `parent` (workspace._counts_at)."""
    if _kp_same(tracked, parent):
        return True
    return _kp_has_repository(parent, services) and not _kp_has_repository(
        tracked, services
    )


_KpJudged = tuple[tuple[str, frozenset[str]] | None, KitProjectUnknown | None]


def _kp_judged(parent: str, map_file: str) -> _KpJudged:
    """A map that reads and counts at `parent`, as its tracked location and services; or the
    refusal of a map of which nothing reads, as an entry that cannot be read; or neither. A map
    the kit refuses whose names, read leniently, count at `parent` raises its refusal
    (workspace._judged_map)."""
    tracked = os.path.dirname(os.path.dirname(map_file))
    try:
        services = _kp_map_read_whole(parent, map_file)
    except KitProjectUnknown as refusal:
        names = _kp_names_read_leniently(parent, map_file)
        if _kp_counts_at(parent, tracked, names):
            raise
        return (None, None) if names else (None, refusal)
    if not _kp_counts_at(parent, tracked, services):
        return None, None
    return (tracked, services), None


def _kp_folders_in(parent: str) -> list[str]:
    """The folders directly inside `parent` in name order, a dot-entry and a link never among them
    (workspace._folders_in)."""
    try:
        with os.scandir(parent) as entries:
            found = [
                entry.path
                for entry in entries
                if not entry.name.startswith(".")
                and entry.is_dir(follow_symlinks=False)
                and not _kp_is_link(entry.path)
            ]
    except OSError as error:
        why = f"the folder could not be listed ({type(error).__name__})"
        raise KitProjectUnknown(parent, why) from None
    return sorted(found, key=lambda path: os.path.normcase(os.path.basename(path)))


def _kp_map_file_of(parent: str, folder: str) -> str | None:
    """The map file of `folder` (`parent`, or a repository directly inside it), read whole, or None;
    could not measure for the entry, its `.ai/` or its map file, and for a map file that is no
    regular file or holds more than `_KP_MAP_BYTES` (workspace._map_file_of)."""
    kit = os.path.join(folder, ".ai")
    map_file = os.path.join(folder, *_KP_MAP_PARTS)
    if folder != parent and not _kp_seen(os.path.join(folder, ".git"), folder):
        return None
    if not _kp_seen(kit, folder) or not _kp_seen(map_file, kit):
        return None
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        raise KitProjectUnknown(map_file, _KP_NOT_OPENED)
    try:
        data = _kp_bytes(guarded, _KP_MAP_BYTES)
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(map_file, why) from None
    if data is None:
        why = f"the file is no regular file of at most {_KP_MAP_BYTES} bytes; not read"
        raise KitProjectUnknown(map_file, why)
    return map_file


def _kp_claude_holds_team_block(folder: str) -> bool:
    """Whether `folder`'s `CLAUDE.md` holds a `team-block` marker outside a code fence; a broken one
    counts (workspace._claude_holds_team_block)."""
    path = os.path.join(folder, "CLAUDE.md")
    try:
        guarded = _kp_guard(folder, path) if _kp_seen(path, path) else None
        if guarded is None or not _kp_is_file(guarded, path):
            return False
        lines = _kp_read(path, guarded, True)
    except KitProjectUnknown:
        return False
    try:
        return bool(_kp_blocks(path, lines, "team-block"))
    except KitProjectUnknown:
        return True


def _kp_listing(repository: str) -> str | None:
    """Rule 2: the tracked location of the one map at `repository`'s parent that counts there and
    lists its folder name (workspace.listing_team_project)."""
    parent = os.path.dirname(repository)
    if parent == repository:
        return None
    maps: list[str] = []
    unread: list[KitProjectUnknown] = []
    try:
        folders = [parent, *_kp_folders_in(parent)]
    except KitProjectUnknown as problem:
        unread.append(problem)
        folders = [parent]
    for folder in folders:
        try:
            found = _kp_map_file_of(parent, folder)
        except KitProjectUnknown as problem:
            unread.append(problem)
            continue
        if found is not None:
            maps.append(found)
    judged = [_kp_judged(parent, map_file) for map_file in maps]
    counting = [found for found, _ in judged if found is not None]
    unread += [problem for _, problem in judged if problem is not None]
    if unread and (
        counting
        or os.path.isdir(os.path.join(parent, ".ai"))
        or _kp_claude_holds_team_block(parent)
    ):
        raise unread[0]
    name = os.path.basename(repository)
    listing = [tracked for tracked, services in counting if name in services]
    if len(listing) > 1:
        files = " and ".join(
            os.path.join(tracked, *_KP_MAP_PARTS) for tracked in listing
        )
        why = f"{len(listing)} team maps list {name} as a service, {files}; no map is picked"
        raise KitProjectUnknown(os.path.join(listing[0], *_KP_MAP_PARTS), why)
    return listing[0] if listing else None


def _kp_main_worktree(top: str) -> str | None:
    """The main folder of the repository that `top` is a linked worktree of, read from its `.git`
    file and the `commondir` file that one leads to; None, never an error, for anything else
    (workspace.main_worktree)."""
    try:
        named = _kp_bytes(os.path.join(top, ".git"), _KP_POINTER_BYTES)
        if named is None or not named.startswith(_KP_POINTER):
            return None
        own = os.path.join(
            top, os.fsdecode(named.removeprefix(_KP_POINTER).rstrip(b"\r\n"))
        )
        shared = _kp_bytes(os.path.join(own, "commondir"), _KP_POINTER_BYTES)
        if shared is None:
            return None
        common = os.path.realpath(
            os.path.join(own, os.fsdecode(shared.rstrip(b"\r\n")))
        )
    except (OSError, ValueError):  # ValueError: bytes that are no path
        return None
    return os.path.dirname(common) if os.path.basename(common) == ".git" else None


def _kp_find_project_root(chain: list[str]) -> str | None:
    """The nearest folder of `chain` holding `.ai/`, else `.git` (checks.find_project_root)."""
    for entry in (".ai", ".git"):
        for folder in chain:
            if _kp_marks(folder, entry):
                return folder
    return None


def kit_project(folder: str) -> str | None:
    """The folder whose `.ai/` the lessons and usage of a session at `folder` belong in, resolved,
    with `T` the git top, the nearest folder from `folder` up holding `.git`: (1) the nearest folder
    from `folder` up to `T` holding a `.ai/` of its own (`_kp_own`); (2) the tracked location of
    the one team map at `T`'s parent that counts there and lists `T`'s folder name, or, when none
    does and `T` is a linked worktree whose main folder holds no `.ai/` of its own, the same of
    its main folder; (3) else the nearest
    folder from `folder` up holding `.ai/`, else `.git`. None when no folder up holds either. Raises
    KitProjectUnknown where the support CLI's could not measure."""
    chain = [os.path.realpath(folder)]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    top = next((up for up in chain if _kp_marks(up, ".git")), None)
    if top is None:
        return _kp_find_project_root(chain)
    own = next((up for up in chain[: chain.index(top) + 1] if _kp_own(up)), None)
    if own is not None:
        return own
    found = _kp_listing(top)
    if found is None:
        main = _kp_main_worktree(top)
        if main is not None and not _kp_own(main):
            found = _kp_listing(main)
    return found or _kp_find_project_root(chain)


def kit_folder(folder: str, launched: str | None) -> str:
    """The folder a hook reads its `.ai/` files in: `kit_project(folder)` when `folder` is
    `launched`, the folder `CLAUDE_PROJECT_DIR` names, where the session started. Otherwise
    `folder` as given: a payload's `cwd`, which is where the shell stands now, is read as before;
    and so is `folder` when its kit project is the same place, when no folder up holds `.ai/` or
    `.git`, or when it cannot be measured or fails: a hook never blocks or goes quiet for its own
    failure."""
    if not launched or folder != launched:
        return folder
    try:
        found = kit_project(folder)
    except Exception:
        return folder
    if found is None or found == os.path.realpath(folder):
        return folder
    return found


# --- kit project: end -----------------------------------------------------------------------------


def kit_store(root: Path) -> tuple[Path | None, str | None]:
    """The kit project of the working folder (`kit_project`) when it is another folder than the
    root, whose store the lessons note adds; and, when it cannot be measured, what could not be
    read, which makes the line `no`: an unknown is never a `yes`."""
    try:
        found = kit_project(str(Path.cwd()))
    except KitProjectUnknown as exc:
        return None, str(exc)
    if found is None or Path(found) == root.resolve():
        return None, None
    return Path(found), None


def kit_lessons(kit: Path, slug: str) -> int:
    """The task's lessons in the kit project's store, read as `lessons_for` reads the root's."""
    try:
        return lessons_for(kit, slug)
    except Unreadable as exc:
        raise type(exc)(f"{exc} in the kit project {kit}") from exc


def no_regular_file(exc: Unreadable) -> str | None:
    """The reason for `no`, with the way out, when the store holds a pipe, a socket or a device,
    else None."""
    if not isinstance(exc, NotARegularFile):
        return None
    return f"{exc}: put a regular file in its place or remove it"


def lessons_note(
    root: Path, slug: str, kit: Path | None = None
) -> tuple[str, str | None]:
    """The lessons note, and a reason for `no` (`no_regular_file`). The note names the store, and
    never gives a number it could not count."""
    count = 0
    failed: list[Unreadable] = []
    for counted, store in ((lessons_for, root), (kit_lessons, kit)):
        try:
            count += 0 if store is None else counted(store, slug)
        except Unreadable as exc:
            failed.append(exc)
    if failed:
        exc = told(failed)
        return f"lesson count for {slug} unknown: {exc}", no_regular_file(exc)
    where = "" if kit is None else f", here and in the kit project {kit}"
    return f"{count} lesson(s) for {slug} in {LEGACY} and {STORE}/{where}", None


def push_note(root: Path, fetch: bool) -> str:
    """How many commits on HEAD no remote-tracking ref holds, as a note.

    Counted against every remote, not the upstream: a branch made from `origin/main` and pushed
    without `-u` still tracks `origin/main`, so a count ahead of the upstream called work the remote
    held "not pushed". With no remote at all the count is the whole history. A branch with no
    upstream that holds unpushed commits, or whose count fails, keeps the no-upstream words."""
    if fetch:
        try:
            done = git(root, "fetch", "--quiet", timeout=FETCH_SECONDS)
        except subprocess.TimeoutExpired:
            return "push state unknown (fetch timed out)"
        if done.returncode != 0:
            return "push state unknown (fetch failed)"
    upstream = git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    counted = git(root, "rev-list", "--count", "HEAD", "--not", "--remotes")
    unpushed = counted.stdout.strip() if counted.returncode == 0 else ""
    if upstream.returncode != 0 and unpushed != "0":
        branch = git(root, "branch", "--show-current").stdout.strip() or "HEAD"
        note = f"{branch} has no upstream, not pushed"
    elif not unpushed.isdigit():
        return "push state unknown (rev-list failed)"
    else:
        note = "pushed" if unpushed == "0" else f"{unpushed} commit(s) not pushed"
    # Every note above is read from the remote-tracking refs, so without a fetch each says so.
    return note if fetch else f"{note} (cached, not fetched)"


def team_folders(root: Path, kit: Path | None = None) -> list[tuple[str, Path]]:
    """Each folder near the repository that holds a `.ai/team-usage/`, as (label, folder).

    A team's sharing run writes into the team repository's `.ai/team-usage/`, which for a session
    run in this repository or in the folder directly above it is one of these: the root (label
    `.`), the root's parent folder (`..`), or a git repository directly inside either (`<name>`,
    `../<name>`), that is an entry holding a `.git`, a folder or the file a worktree has. Each look
    is `os.path.lexists`, which answers False inside a folder the user may not enter, where
    `Path.exists()` raises PermissionError on Python 3.11 to 3.13; listing a folder the user may
    enter but not list raises it too, and that folder's entries are skipped. Both are skipped
    silently, as the share skips them: no team folder was found there. The root, which its parent
    lists again, is looked at once. `kit`, the kit project when it is another folder than the
    root, is looked at too, named by its path from the root: a linked worktree of a listed service
    shares from there, and it may stand near none of these."""
    parent = root.parent
    places = [(".", root), ("..", parent)]
    for prefix, folder in (("", root), ("../", parent)):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        places += [
            (prefix + name, folder / name)
            for name in names
            if os.path.lexists(os.path.join(folder, name, ".git"))
        ]
    if kit is not None:
        places.append((Path(shown_path(str(kit), str(root))).as_posix(), kit))
    found: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for label, place in places:
        if not os.path.lexists(place.joinpath(*TEAM_USAGE)):
            continue
        real = os.path.realpath(place)
        if real not in seen:
            seen.add(real)
            found.append((label, place))
    return found


def uncommitted_team_files(root: Path, place: Path) -> list[str] | None:
    """The files git's status lists in `place`'s team folder, or None when git cannot tell.

    Untracked files are listed one by one, and staged, changed and deleted files are listed too.
    `--no-optional-locks` keeps git from rewriting the index of a repository the task may not own.
    `-C` lets git itself fail on a folder that has gone, where a missing working directory would
    make `subprocess` raise instead. A failure or a timeout is caught here: `main` would turn a
    timeout into exit 2 with nothing printed, and cannot-measure is never a pass. The paths are
    relative to the folder's repository; git's error text, which can hold an absolute path, is
    never shown."""
    try:
        status = git(
            root,
            "-C",
            str(place),
            "--no-optional-locks",
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "/".join(TEAM_USAGE),
            timeout=TEAM_STATUS_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return None
    if status.returncode != 0:
        return None
    return [line[3:] for line in status.stdout.splitlines() if line.strip()]


def team_reasons(root: Path, kit: Path | None = None) -> list[str]:
    """A reason for each team folder near the repository, or in the kit project `kit`, with a file
    git has not committed.

    Every such file counts, a share's leftover temporary file included, whichever run wrote it and
    whatever the folder's sharing setting: each belongs in the team repository. With no team folder
    found there is no reason, so the line is what it was before this check."""
    reasons: list[str] = []
    for label, place in team_folders(root, kit):
        files = uncommitted_team_files(root, place)
        if files is None:
            reasons.append(f"team usage files could not be checked in {label}")
        elif files:
            shown = ", ".join(files[:3])
            reasons.append(
                f"{len(files)} uncommitted team usage file(s) in {label}: {shown}"
            )
    return reasons


def scratch_note(folder: str) -> str:
    """What a folder that the task made its copies in still holds: its whole size on disk first, then
    the repository copies in it. It only reads, and every failure is a part of the note, because no
    state of this folder may change the line's answer."""
    named = folder.encode("utf-8", "replace").decode("utf-8")  # a name the console can show
    taken = copies = seen = 0
    unread = False
    counted: set[tuple[int, int]] = set()
    stops = time.monotonic() + SCRATCH_SECONDS
    waiting = [(folder, False)]
    for here, in_copy in waiting:  # it grows as folders are found, so the nearest come first
        if time.monotonic() > stops:
            return held_in(named, taken, copies, at_least=True)
        try:
            with os.scandir(here) as listing:
                entries = list(listing)
        except (OSError, ValueError) as exc:
            if here == folder:
                why = getattr(exc, "strerror", None) or type(exc).__name__
                return f"what {named} holds is unknown: {why}"
            unread = True
            continue
        if here == folder and not entries:
            return f"{named} is empty"
        in_this = any(entry.name == ".git" for entry in entries)
        copies += in_this and not in_copy
        for entry in entries:
            seen += 1
            if seen > SCRATCH_ENTRIES or time.monotonic() > stops:  # one folder can hold them all
                return held_in(named, taken, copies, at_least=True)
            try:
                found = entry.stat(follow_symlinks=False)
            except OSError:
                unread = True
                continue
            if stat.S_ISDIR(found.st_mode):
                if not _kp_is_link(entry.path):
                    waiting.append((entry.path, in_copy or in_this))
            elif found.st_nlink > 1:
                if (found.st_dev, found.st_ino) in counted:
                    continue
                counted.add((found.st_dev, found.st_ino))
            blocks = getattr(found, "st_blocks", None)  # Windows has none
            taken += found.st_size if blocks is None else blocks * 512
    return held_in(named, taken, copies, at_least=unread)


def held_in(folder: str, taken: int, copies: int, *, at_least: bool) -> str:
    """The words of `scratch_note` for a folder that was read, in whole or in part."""
    least = "at least " if at_least else ""
    size = f"{taken / 1e9:.1f} GB" if at_least or taken >= 5e7 else "under 0.1 GB"
    copy = "copy" if copies == 1 else "copies"
    return f"{folder} holds {least}{size}, {least}{copies} repository {copy} among it"


# --- several repositories: one `--repo <dir> --paths ...` group each ------------------------------


class InOrder(argparse.Action):
    """Keeps every `--repo` and `--paths` in the order given, as (option, values) under one dest,
    so each `--paths` pairs with the `--repo` before it: two lists of their own lose that order."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[str] | None,
        option_string: str | None = None,
    ) -> None:
        given: list[tuple[str, str | Sequence[str] | None]] = [
            *getattr(namespace, self.dest),
            (str(self.const), values),
        ]
        setattr(namespace, self.dest, given)


class Once(argparse.Action):
    """Stores the value of an option that takes one, and refuses the option given twice: argparse
    alone keeps the last value and drops the first without a word."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[str] | None,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest) is not None:
            raise argparse.ArgumentError(
                self, "given twice, but it takes one value: give it once"
            )
        setattr(namespace, self.dest, values)


Group = tuple[str, list[str]]


def split_groups(
    given: list[tuple[str, str | Sequence[str] | None]],
) -> tuple[list[str] | None, list[Group]]:
    """The task paths given before any `--repo`, and each `--repo` with the `--paths` right after
    it. ValueError, naming what is wrong, for a `--repo` with no `--paths`, a second `--paths` for
    one repository, whose first would be dropped unmeasured, or paths given both before the first
    `--repo` and in groups: which repository they belong to is unknown."""
    top: list[str] | None = None
    groups: list[tuple[str, list[str] | None]] = []
    for option, values in given:
        if option == "--repo":
            groups.append((str(values), None))
            continue
        paths = [values] if isinstance(values, str) else list(values or [])
        if not groups:
            if top is not None:
                raise ValueError(
                    "--paths is given twice: give every task path after one"
                )
            top = paths
        elif groups[-1][1] is None:
            groups[-1] = (groups[-1][0], paths)
        else:
            raise ValueError(f"--repo {groups[-1][0]} has a second --paths")
    if groups and top is not None:
        raise ValueError(
            "--paths before the first --repo: with --repo groups, give each repository its own"
        )
    complete: list[Group] = []
    for folder, paths in groups:
        if paths is None:
            raise ValueError(f"--repo {folder} has no --paths after it")
        complete.append((folder, paths))
    return top, complete


def first_error_line(done: subprocess.CompletedProcess[str]) -> str:
    """Git's first non-empty error line, or its exit code when it wrote none."""
    lines = [line.strip() for line in done.stderr.splitlines() if line.strip()]
    return lines[0] if lines else f"git exited {done.returncode}"


def names_path(entry: str, path: str) -> bool:
    """Whether a status entry, `old -> new` for a rename, lies at or under the task path."""
    wanted = posixpath.normpath(path.replace("\\", "/")).rstrip("/")
    return any(
        side == wanted or side.startswith(f"{wanted}/") or wanted == "."
        for side in entry.split(" -> ")
    )


def on_disk(root: Path, path: str) -> bool:
    """Whether anything at `root` has the task path's name, a link not followed. Only the file
    system is read: no other git runs in a service."""
    return os.path.lexists(root / path)


def group_status(
    folder: str, ceiling: str, paths: list[str]
) -> subprocess.CompletedProcess[str]:
    """`git --no-optional-locks status` over `paths` in `folder`, the lessons in them left out: the
    flag, not the environment, keeps git from rewriting the index of a repository the task may not
    own. `-C` lets git itself fail on a folder that is gone, where a missing working directory would
    make `subprocess` raise.
    `--ignored=matching` adds a `!!` entry for each path an ignore rule matches, a folder whole,
    so the ignored task paths are found by the one status `report` reads with `check-ignore`.
    `-z` keeps every path as it is: without it git quotes a path holding a space."""
    return git(
        Path.cwd(),
        "-C",
        folder,
        "--no-optional-locks",
        "status",
        "--porcelain",
        "-z",
        "--untracked-files=all",
        "--ignored=matching",
        "--",
        *map(literal, paths),
        *LESSONS_EXCLUDED,
        ceiling=ceiling,
    )


def status_entries(output: str) -> list[str]:
    """`git status --porcelain -z` output as one `XY path` entry each, a rename or a copy as
    `XY old -> new`: with `-z`, its new path comes first and the old one is the next field."""
    fields = output.split("\0")
    found: list[str] = []
    while fields:
        field = fields.pop(0)
        if len(field) < 4:
            continue
        if "R" in field[:2] or "C" in field[:2]:
            old = fields.pop(0) if fields else ""
            found.append(f"{field[:3]}{old} -> {field[3:]}")
        else:
            found.append(field)
    return found


def ignored_by(entry: str, path: str) -> bool:
    """Whether a `!!` entry, a folder ending in `/`, is the task path or a folder holding it: the
    paths `check-ignore` calls ignored. A task folder that only holds ignored files is not one.
    Git on macOS prints an accent composed where the folder may list it decomposed."""
    named = unicodedata.normalize("NFC", path.replace("\\", "/"))
    wanted = posixpath.normpath(named).rstrip("/")
    matched = unicodedata.normalize("NFC", entry).rstrip("/")
    return wanted == matched or wanted.startswith(f"{matched}/")


def group_names(folders: list[str]) -> list[str]:
    """Each group's name in the line: its folder's name, or, where two groups' folders share a
    name, its path from the working folder, so the two are told apart."""
    reals = [os.path.realpath(folder) for folder in folders]
    names = [
        os.path.basename(real) or folder
        for real, folder in zip(reals, folders, strict=True)
    ]
    here = os.path.realpath(os.getcwd())
    return [
        shown_path(real, here) if names.count(name) > 1 else name
        for real, name in zip(reals, names, strict=True)
    ]


def shown_path(real: str, here: str) -> str:
    """`real` from the working folder `here`; whole where no relative path joins them (two
    drives on Windows)."""
    try:
        return os.path.relpath(real, here)
    except ValueError:
        return real


def group_push_note(name: str, folder: str, ceiling: str) -> str:
    """The commits on HEAD no remote-tracking ref holds, read with no fetch, so the note says the
    refs are cached."""
    counted = git(
        Path.cwd(),
        "-C",
        folder,
        "rev-list",
        "--count",
        "HEAD",
        "--not",
        "--remotes",
        ceiling=ceiling,
    )
    unpushed = counted.stdout.strip() if counted.returncode == 0 else ""
    if not unpushed.isdigit():
        return f"{name}: push state unknown (rev-list failed)"
    note = "pushed" if unpushed == "0" else f"{unpushed} commit(s) not pushed"
    return f"{name}: {note} (cached, not fetched)"


SKIPPED = " (git is told to skip it)"


def listed(paths: list[str]) -> str:
    """Up to three paths, then how many more."""
    return ", ".join(paths[:3]) + (
        f" and {len(paths) - 3} more" if len(paths) > 3 else ""
    )


def skipped_hint(dirty: list[str]) -> str:
    """What to do about a changed file that git is told to skip, or nothing when there is none. The
    plain reading of "uncommitted" is to commit it, which would publish one person's local settings."""
    if not any(each.endswith(SKIPPED) for each in dirty):
        return ""
    return (
        "; never commit or unmark a file that git is told to skip just to make this line yes: if its "
        "change is to stay on this machine, name the task's own files in place of the folder"
    )


def from_root(root: Path, path: str) -> Path | None:
    """The task path from the root, or None for one outside it. An absolute path may reach the root
    through a link or in another letter case, so the file system compares the folders above it."""
    full = Path(os.path.normpath(root / path))
    for folder in (*reversed(full.parents), full):
        # `samefile` raises for a folder that is gone, and a group may name one: git then says so.
        both = os.path.exists(folder) and os.path.exists(root)
        if both and os.path.samefile(folder, root):
            return full.relative_to(folder)
    return None


def folded(path: str) -> str:
    """A path as a disk that ignores letter case compares it, an accent written in one way."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", path).casefold())


def same_entry(first: Path, second: Path) -> bool:
    """Whether two paths open one entry of the disk, a link not followed."""
    try:
        return os.path.samestat(os.lstat(first), os.lstat(second))
    except OSError:
        return False


def held_paths(
    folder: str, ceiling: str | None = None
) -> subprocess.CompletedProcess[str]:
    """`git ls-files -z` in `folder`: every path of the index and of the last commit, as git spells
    it. With no commit yet the index alone holds one. It writes nothing."""
    listing = ("-C", folder, "--no-optional-locks", "ls-files", "-z")
    held = git(Path.cwd(), *listing, "--with-tree=HEAD", ceiling=ceiling)
    return held if held.returncode == 0 else git(Path.cwd(), *listing, ceiling=ceiling)


def index_records(
    folder: str, ceiling: str | None = None
) -> subprocess.CompletedProcess[str]:
    """`git ls-files -v -s -z` in `folder`: `<mark> <mode> <object> <stage>`, a tab and the path for
    every entry of the index. The mark is `S` for a file marked `--skip-worktree`, and a small letter
    for one marked `--assume-unchanged`."""
    listing = ("-C", folder, "--no-optional-locks", "ls-files", "-v", "-s", "-z")
    return git(Path.cwd(), *listing, ceiling=ceiling)


def record_path(record: str) -> str:
    """The path of one of `index_records`."""
    return record.partition("\t")[2]


def within(name: str, paths: list[str]) -> bool:
    """Whether a path from the root is one of `paths`, all from the root too, or lies under one."""
    return any(each in (name, ".") or name.startswith(f"{each}/") for each in paths)


def expected_on_disk(
    folder: str, index: str, paths: list[str], ceiling: str | None
) -> list[str]:
    """The records of the index at or under the task paths, but those that a sparse checkout leaves
    out of the folder. Git marks these `S` too, so its rules say which files are left out and which
    a person marked; a git before 2.41 cannot say, and then each one is left out. When git cannot
    read the rules, none is, so that a file gone from the disk is named."""
    every = index.split("\0")[:-1]
    records = [each for each in every if within(record_path(each), paths)]
    marked = [record_path(each) for each in records if each[0] in "Ss"]
    asked = ("-C", folder, "config", "--type=bool", "core.sparseCheckout")
    if not marked or git(Path.cwd(), *asked, ceiling=ceiling).stdout.strip() != "true":
        return records
    rules = ("-C", folder, "sparse-checkout", "check-rules", "-z")
    kept = git(Path.cwd(), *rules, ceiling=ceiling, given="\0".join([*marked, ""]))
    if kept.returncode not in (0, 129):  # 129: a git before 2.41, which has no `check-rules`
        return records
    inside = set(kept.stdout.split("\0"))
    return [each for each in records if each[0] not in "Ss" or record_path(each) in inside]


def passed_over(folder: str, records: list[str], ceiling: str | None) -> list[str]:
    """What differs from the index among these records of it although git status is told to pass over
    it: a marked file, and a submodule whose folder is gone, which `ignoreSubmodules` can hide.

    Git compares them, by an index in a temporary folder that holds these entries with no mark:
    `core.ignoreStat`, which would mark each one again, is off. That write starts no hook, and leaves
    nothing in the repository."""
    hidden = [
        each[2:]
        for each in records
        if each[0] in "Shs"
        or (each.startswith("160000", 2) and not on_disk(Path(folder), record_path(each)))
    ]
    if not hidden:
        return []
    try:
        with tempfile.TemporaryDirectory() as scratch:
            own = os.path.join(scratch, "index")
            plain = ("-c", "core.splitIndex=false", "-c", "core.ignoreStat=false")
            here = ("-C", folder, "-c", f"core.hooksPath={scratch}", *plain)
            write = (*here, "update-index", "-z", "--index-info")
            written = git(
                Path.cwd(), *write, ceiling=ceiling, index=own, given="\0".join([*hidden, ""])
            )
            differs = git(Path.cwd(), *here, "ls-files", "-m", "-z", ceiling=ceiling, index=own)
    except OSError as exc:
        raise Unmeasured(f"marked files cannot be compared ({exc.strerror})") from exc
    for done in (written, differs):
        if done.returncode != 0:
            raise Unmeasured(f"marked files cannot be compared: {first_error_line(done)}")
    return [name for name in differs.stdout.split("\0") if name]


def unlisted_changes(
    folder: str, paths: list[str], held: str, index: str, dirty: list[str], ceiling: str | None = None
) -> list[str]:
    """What is not committed at or under the task paths, all from the root, and git status, whose
    entries are `dirty`, did not list, whatever made it silent. `held` and `index` are the outputs of
    `held_paths` and `index_records`.

    A file that the last commit holds and the index does not is a removal, the lessons left out. What
    is `passed_over` counts too, and so does a task path that is gone from the disk while the index
    still holds something at it, such as an `.ai` that held lessons alone."""
    records = expected_on_disk(folder, index, paths, ceiling)
    gone = set(held.split("\0")) - {record_path(each) for each in index.split("\0")}
    skipped = set(passed_over(folder, records, ceiling))
    given = {side for entry in dirty for side in (entry, *entry.split(" -> "))}
    found = sorted(
        name
        for name in (*gone, *skipped)
        if name not in given
        and within(name, paths)
        and name not in (LEGACY, STORE)
        and not name.startswith(f"{STORE}/")
    )
    for path in paths:
        if on_disk(Path(folder), path) or path in given or path in found:
            continue
        listed_there = any(names_path(entry, path) for entry in (*dirty, *found))
        if not listed_there and any(within(record_path(each), [path]) for each in records):
            found.append(path)
    return [f"{each}{SKIPPED}" if each in skipped else each for each in found]


class Spelling:
    """How git spells the task paths of the repository at `root`, which holds the files `held`.

    Git compares a path letter by letter, also on a disk that ignores letter case: `Task.py` opens
    the `task.py` git holds, and git, asked for `Task.py`, lists nothing, which read as clean."""

    def __init__(self, root: Path, held: list[str]) -> None:
        self.root = root
        self.held = frozenset(held)
        self.ignores_case = same_entry(root / ".git", root / ".GIT")
        self.listings: dict[Path, frozenset[str]] = {}
        # Every file git holds and every folder above one, under its folded form.
        self.alike: dict[str, set[str]] = {}
        for path in held:
            while path and path not in self.alike.setdefault(folded(path), set()):
                self.alike[folded(path)].add(path)
                path = path.rpartition("/")[0]

    def of(self, path: str) -> tuple[str, list[str]]:
        """The task path's name in the line, as its folder lists it, and what git is asked about for
        it: the path from the root, and that in each spelling of what it opens. A file git holds
        letter for letter as given is that one alone. Raises `Unmeasured` for a path that is no
        plain name, and for one that is, or lies in, a folder that cannot be listed, because git
        reads such a folder as empty and exits 0."""
        if not path:
            raise Unmeasured("a task path is empty: name a file or folder")
        inside = from_root(self.root, path)
        if inside is None:
            return path, [path]  # git refuses it: it is outside the repository
        for each in (*reversed(inside.parents), inside):
            here = self.root / each
            if os.path.isdir(here) and not os.access(here, os.R_OK | os.X_OK):
                raise Unmeasured(f"{each.as_posix()} is a folder that cannot be listed")
        given = inside.as_posix()
        there = os.path.lexists(self.root / inside)
        if path.startswith(":") and not (
            given == path.rstrip("/") and (there or given in self.names(given))
        ):
            raise Unmeasured(
                f"{path} starts with `:`, which git reads as an instruction, and no file or folder "
                "has exactly that name: name each file or folder itself, such as src/a.py or docs"
            )
        goes_up = ".." in Path(path).parts and (there or os.path.lexists(self.root / path))
        if goes_up and not same_entry(self.root / path, self.root / inside):
            raise Unmeasured(
                f"{path} goes up with `..` from a link or from a folder that is not there, so the "
                "disk and git read two different paths: write it without `..`"
            )
        listed_so = self.as_listed(inside) if there else given
        if given in self.held:
            renamed = listed_so not in self.held  # in letter case, and git lists that name as new
            return given, [given, listed_so] if renamed else [given]
        opened = [
            held
            for held in self.names(given)
            if self.ignores_case or same_entry(self.root / held, self.root / inside)
        ]
        return path if listed_so == given else listed_so, [given, listed_so, *opened]

    def names(self, path: str) -> set[str]:
        """What git holds, files and the folders above them, that differs from the path in letter
        case or in how an accent is written, if at all."""
        return self.alike.get(folded(path), set())

    def as_listed(self, inside: Path) -> str:
        """A path that is on disk, each part as its folder lists it. The part inside a repository
        below the root stays as given: that repository spells it."""
        listed_so = Path()
        for depth, name in enumerate(inside.parts, start=1):
            listed_so /= self.name_in(listed_so, name)
            if os.path.lexists(self.root / listed_so / ".git"):
                return listed_so.joinpath(*inside.parts[depth:]).as_posix()
        return listed_so.as_posix()

    def name_in(self, folder: Path, name: str) -> str:
        """The name `folder` lists for the entry that `name` opens in it."""
        here = self.root / folder
        if folder not in self.listings:
            try:
                self.listings[folder] = frozenset(os.listdir(here))
            except OSError as exc:  # `os.access` said yes, as it can on a network share
                why = f"{folder.as_posix()} is a folder that cannot be listed"
                raise Unmeasured(why) from exc
        if name in self.listings[folder]:
            return name
        for each in self.listings[folder]:
            if folded(each) == folded(name) and same_entry(here / each, here / name):
                return each
        raise Unmeasured(f"{(folder / name).as_posix()} is not a name its folder lists")


def spelled_task_paths(
    root: Path, paths: list[str], held: str
) -> tuple[list[str], list[str]]:
    """The task's paths, one name for each, and what status is asked about for them, `held` being
    the output of `held_paths`. A lessons path is left out in any spelling, and before its folder is
    read: one that cannot be read is the lessons note's to say."""
    spelling = Spelling(root, held.split("\0"))
    names: list[str] = []
    asked: list[str] = []
    for path in paths:
        if is_lessons_path(root, path):
            continue
        name, spellings = spelling.of(path)
        if not is_lessons_path(root, name):
            names.append(name)
            asked += spellings
    return list(dict.fromkeys(names)), list(dict.fromkeys(asked))


def nested_repository(root: Path, path: str) -> tuple[Path, str] | None:
    """The repository below `root` that holds the task path, and the path relative to it, `.` for
    its own folder: the nearest folder with a `.git`, a folder or the file of a worktree or a
    submodule. None for a path of the root's own repository."""
    here = root / (from_root(root, path) or ".")
    for folder in (here, *here.parents):
        if folder == root:
            break
        if os.path.lexists(folder / ".git"):
            return folder, here.relative_to(folder).as_posix()
    return None


def repository_around(path: Path) -> Path | None:
    """The nearest folder with a `.git` that is or holds `path`, its links resolved."""
    here = Path(os.path.realpath(path))
    around = (each for each in (here, *here.parents) if os.path.lexists(each / ".git"))
    return next(around, None)


def repositories_inside(folder: Path) -> tuple[list[Path], str]:
    """The repositories in `folder`, a link to one included, and what the search did not see. What
    is directly inside comes first; no repository and no link is entered."""
    found: list[Path] = []
    unlisted: list[OSError] = []
    for visited, (here, names, _) in enumerate(os.walk(folder, onerror=unlisted.append)):
        if visited == SEARCHED_FOLDERS:
            return found, f"only its first {SEARCHED_FOLDERS:,} folders searched for repositories"
        below = [Path(here, name) for name in sorted(names) if name != ".git"]
        found += [each for each in below if os.path.lexists(each / ".git")]
        names[:] = [
            each.name
            for each in below
            if each not in found and not _kp_is_link(str(each))
        ]
    if unlisted:
        return found, f"{len(unlisted)} {UNLISTED}"
    return found, ""


def reached_through_a_link(root: Path, inside: Path) -> list[Path]:
    """The repositories that a task path can reach through a link, besides the one that the link
    stands in; none for a path with no link in it."""
    steps = [root / each for each in (*reversed(inside.parents), inside)]
    for link in (step for step in steps if _kp_is_link(str(step))):
        around = repository_around(link)
        if around is not None and around != repository_around(link.parent):
            return [around]
        found, _ = repositories_inside(Path(os.path.realpath(link)))
        if found:
            return found
    return []


def nested_groups(
    root: Path, paths: list[str], *, measure: bool = True
) -> tuple[dict[Path, list[str]], list[str], list[Path], list[str]]:
    """The task paths of each repository below `root`, relative to it, the notes on what was not
    measured, the repositories inside a given folder that those notes name as not measured, and
    the notes on a given folder in which a folder cannot be listed. With `measure` off, for a root
    that is itself below another, the repositories inside a given folder are only named. Raises
    `Unmeasured` for a path that can reach another repository through a link."""
    nested: dict[Path, list[str]] = {}
    notes: list[str] = []
    unmeasured: list[Path] = []
    unlisted: list[str] = []
    refused: list[str] = []
    for path in paths:
        inside = from_root(root, path)
        if inside is None:
            continue
        reached = reached_through_a_link(root, inside)
        if reached:
            names = [shown_path(str(each), str(root)) for each in reached]
            refused.append(
                f"{path} goes through a link and can reach another repository: "
                f"{listed(names)} (name the files or folders themselves, or give that repository "
                "its own --repo)"
            )
            continue
        held = nested_repository(root, path)
        if held is not None:
            nested.setdefault(held[0], []).append(held[1])
            continue
        folder = root / inside
        if not os.path.isdir(folder):
            continue
        found, unseen = repositories_inside(folder)
        named: list[str] = []
        for each in found:
            if measure and each.parent == folder and not _kp_is_link(str(each)):
                nested.setdefault(each, []).append(".")
            else:
                named.append(each.relative_to(root).as_posix())
                unmeasured.append(each)
        if named:
            notes.append(
                f"{len(named)} repository(ies) inside {path} not measured: {listed(named)}"
            )
        if unseen:
            notes.append(f"{path}: {unseen}")
        if unseen.endswith(UNLISTED):
            unlisted.append(notes[-1])
    if refused:
        raise Unmeasured("; ".join(refused))
    nested = {key: list(dict.fromkeys(nested[key])) for key in nested}
    return nested, notes, list(dict.fromkeys(unmeasured)), unlisted


def nested_states(
    root: Path, nested: dict[Path, list[str]], prefix: str = ""
) -> tuple[list[str], list[str]]:
    """The reasons and notes of the repositories below `root`, each measured as a group is."""
    reasons: list[str] = []
    notes: list[str] = []
    for repository, paths in nested.items():
        name = f"{prefix}{repository.relative_to(root).as_posix()}"
        found, noted = group_state(str(repository), name, paths, below=True)
        reasons += found
        notes += noted
    return reasons, notes


def measured_inside(root: Path, line: str, nested: dict[Path, list[str]]) -> bool:
    """Whether a status line of the root only says that a repository below it, measured on its
    own, is untracked there: the root's git has nothing else to say about it. Git may write the
    folder's name in other letters, or its accent in another way, than the folder above lists it."""
    return line.startswith("?? ") and any(
        same_entry(root / line[3:], repository) for repository in nested
    )


def group_state(
    folder: str,
    name: str,
    paths: list[str],
    *,
    below: bool = False,
    base: tuple[str | None, str] | None = None,
) -> tuple[list[str], list[str]]:
    """One group's reasons and notes: its git-ignored task paths, as `report` names them, and its
    push note when git could read the repository. A task path in a repository below the folder adds
    that repository's own, unless the folder is one that `nested_states` measures (`below`).

    The repository is named `name`. A lessons path is left out as `report` leaves it out; with
    only lessons paths, status still runs over them, unread, so a repository git cannot read is
    still named. A repository git cannot read, or one whose status passes its limit, is
    `state unknown` and gives no note: an unknown is never a `yes`, and nor is a task path that
    cannot be measured. At the task's close `base` is the group's `--base` and the slug: a name
    that matches nothing but the commit the size is measured from holds is taken (`held_at_base`)."""
    real = os.path.realpath(folder)
    ceiling = os.path.dirname(real)
    try:
        held, index = held_paths(folder, ceiling), index_records(folder, ceiling)
    except subprocess.TimeoutExpired:
        return [f"{name}: state unknown: git ls-files passed its limit"], []
    for listing in (held, index):
        if listing.returncode != 0:
            return [f"{name}: state unknown: {first_error_line(listing)}"], []
    try:
        task_paths, asked = spelled_task_paths(Path(real), paths, held.stdout)
        nested, unread, _, _ = nested_groups(Path(real), task_paths, measure=not below)
        status = group_status(folder, ceiling, asked if task_paths else paths)
    except Unmeasured as exc:
        return [f"{name}: could not measure: {exc}"], []
    except subprocess.TimeoutExpired:
        return [f"{name}: state unknown: git status passed its limit"], []
    if status.returncode != 0:
        return [f"{name}: state unknown: {first_error_line(status)}"], []
    found = status_entries(status.stdout) if task_paths else []
    dirty = [
        line[3:]
        for line in found
        if not line.startswith("!! ") and not measured_inside(Path(real), line, nested)
    ]
    try:
        dirty += unlisted_changes(folder, asked, held.stdout, index.stdout, dirty, ceiling)
        unmatched = [
            path
            for path in task_paths
            if not on_disk(Path(real), path)
            and nested_repository(Path(real), path) is None
            and not any(names_path(entry, path) for entry in dirty)
            and not is_held(Path(real), path, ceiling)
        ]
        if base is not None:
            gone = held_at_base(Path(real), unmatched, *base)
            unmatched = [path for path in unmatched if path not in gone]
    except Unmeasured as exc:
        return [f"{name}: could not measure: {exc}"], []
    except subprocess.TimeoutExpired:
        return [f"{name}: state unknown: git ls-files passed its limit"], []
    ignored_entries = [line[3:] for line in found if line.startswith("!! ")]
    reasons: list[str] = []
    if dirty:
        reasons.append(
            f"{name}: {len(dirty)} uncommitted task path(s): {listed(dirty)}{skipped_hint(dirty)}"
        )
    if unmatched:
        reasons.append(f"{name}: {nothing_matches(unmatched)}")
    ignored = [
        path
        for path in task_paths
        if on_disk(Path(real), path)
        and nested_repository(Path(real), path) is None
        and any(ignored_by(entry, path) for entry in ignored_entries)
    ]
    notes = (
        [
            f"{name}: {len(ignored)} task path(s) git-ignored "
            f"(kept on disk, never committed): {listed(ignored)}"
        ]
        if ignored
        else []
    )
    try:
        notes.append(group_push_note(name, folder, ceiling))
    except subprocess.TimeoutExpired:
        notes.append(f"{name}: push state unknown (rev-list passed its limit)")
    below_reasons, below_notes = nested_states(Path(real), nested, f"{name}/")
    notes += [f"{name}: {what}" for what in unread]
    return reasons + below_reasons, notes + below_notes


def group_kit(slug: str) -> tuple[Path, str, str | None]:
    """For groups: the kit project of the working folder (the working folder itself when it has
    none or it cannot be measured), the lessons note counted in its store, and the reason when it
    cannot be measured or by `no_regular_file`. Only files are read here: no git."""
    try:
        found = kit_project(str(Path.cwd()))
    except KitProjectUnknown as exc:
        unknown = (
            f"lesson count for {slug} unknown: the kit project could not be measured"
        )
        return Path.cwd(), unknown, f"kit project unknown: {exc}"
    kit = Path(found) if found is not None else Path.cwd()
    try:
        count = kit_lessons(kit, slug)
    except Unreadable as exc:
        return kit, f"lesson count for {slug} unknown: {exc}", no_regular_file(exc)
    note = f"{count} lesson(s) for {slug} in {LEGACY} and {STORE}/ of the kit project {kit}"
    return kit, note, None


def group_nested(
    folder: str, paths: list[str]
) -> tuple[dict[Path, list[str]], list[Path], list[str], list[str], str]:
    """For the size, as `report` takes them for one repository: the repositories below a group
    that `group_state` measures, with their task paths; those inside its task folders that it
    names as not measured; its task paths as git spells them, the lessons left out; the notes on a
    folder in them that cannot be listed; and why git cannot read the group ("" when it can).
    Where git cannot read the group, which `group_state` names `state unknown`, that reason and
    nothing else, so that the size of a folder inside another repository is never measured as
    that repository's; where the listing fails otherwise, the paths as given and nothing else."""
    real = os.path.realpath(folder)
    try:
        held = held_paths(folder, os.path.dirname(real))
        if held.returncode != 0:
            return {}, [], paths, [], f"state unknown: {first_error_line(held)}"
        task_paths, asked = spelled_task_paths(Path(real), paths, held.stdout)
        nested, _, unmeasured, unlisted = nested_groups(Path(real), task_paths)
    except (Unmeasured, subprocess.TimeoutExpired):
        return {}, [], paths, [], ""
    return (
        {Path(folder) / each.relative_to(real): inside for each, inside in nested.items()},
        [Path(folder) / each.relative_to(real) for each in unmeasured],
        asked,
        unlisted,
        "",
    )


def same_folder(first: Path | str, second: Path | str) -> bool:
    """Whether two paths open one folder, links followed."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def one_folder_once(
    groups: list[Group], names: list[str], bases: dict[int, str]
) -> list[tuple[Group, str, list[str]]]:
    """The groups with those of one folder joined, so that a repository given twice is counted
    once: the union of their task paths, the first one's name, and every `--base` they were given."""
    joined: list[tuple[Group, str, list[str]]] = []
    for number, ((folder, paths), name) in enumerate(zip(groups, names, strict=True)):
        given = [bases[number]] if number in bases else []
        for (first, held), _, its in joined:
            if same_folder(first, folder):
                held.extend(paths)
                its.extend(given)
                break
        else:
            joined.append(((folder, [*paths]), name, given))
    return joined


def group_sizes(
    groups: list[Group], names: list[str], bases: dict[int, str]
) -> tuple[list[list[Place]], list[str], list[str]]:
    """The size's families of a run with groups, the repositories inside a task folder that cannot
    be measured, named as the close names them, and the notes on a folder in a task folder that
    cannot be listed. A group whose folder is a repository below another group's task folder is
    measured with its own task paths and base, once, in the family of that group, and left out of
    its top's count; groups of one folder are joined first (`one_folder_once`)."""
    joined_groups = one_folder_once(groups, names, bases)
    groups = [group for group, _, _ in joined_groups]
    families: list[list[Place]] = []
    elsewheres: list[list[Path]] = []
    unmeasured: list[str] = []
    unlisted: list[str] = []
    for number, ((folder, paths), name, given) in enumerate(joined_groups):
        nested, deeper, spelled, closed, unread = group_nested(folder, paths)
        others = [
            other
            for index, (other, _) in enumerate(groups)
            if index != number and not same_folder(other, folder)
        ]
        elsewhere = [
            each
            for each in (*nested, *deeper)
            if any(same_folder(each, other) for other in others)
        ]
        elsewheres.append(elsewhere)
        if len(set(given)) > 1:
            twice = f"{name} is given twice with two --base: give it once"
            families.append([Place(name, Path(folder), [], [], None, twice, TOP)])
            continue
        if unread:  # cannot be measured, so the task's size is unknown and a reader is owed
            families.append([Place(name, Path(folder), [], [], None, unread, TOP)])
            continue
        base = given[0] if given else None
        families.append(
            size_family(
                (name, Path(folder), spelled, base), nested, f"{name}/", elsewhere
            )
        )
        unmeasured += [
            f"{name}/{each.relative_to(folder).as_posix()}"
            for each in deeper
            if each not in elsewhere
        ]
        unlisted += [f"{name}/{note}" for note in closed]
    owner = {
        number: index
        for number, (folder, _) in enumerate(groups)
        for index, elsewhere in enumerate(elsewheres)
        if any(same_folder(each, folder) for each in elsewhere)
    }

    def outermost(number: int) -> int:
        while number in owner:
            number = owner[number]
        return number

    joined = {number: families[number] for number in range(len(groups)) if number not in owner}
    for number in sorted(owner):
        joined[outermost(number)] = [*joined[outermost(number)], *families[number]]
    return [joined[number] for number in sorted(joined)], unmeasured, unlisted


def report_groups(args: argparse.Namespace, groups: list[Group]) -> int:
    """The line over several repositories: each group's reasons first, then the declared running
    work, the team usage check and the kit project, as `report` orders them; then each group's
    push note, the lessons note and the scratch notes."""
    slug, running, scratch = args.slug, args.running, args.scratch
    refuse_bad_slug(args.finished, slug)
    reasons: list[str] = []
    notes: list[str] = []
    names = group_names([folder for folder, _ in groups])
    for number, ((folder, paths), name) in enumerate(zip(groups, names, strict=True)):
        base = (args.bases.get(number), slug) if args.finished else None
        found, noted = group_state(folder, name, paths, base=base)
        reasons += found
        notes += noted
    reasons += [f"still running: {what}" for what in running]
    kit, lessons, unknown = group_kit(slug)
    reasons += team_reasons(kit)
    if unknown is not None:
        reasons.append(unknown)
    notes += [lessons, *map(scratch_note, scratch)]
    families, unmeasured, unlisted = (
        group_sizes(groups, names, args.bases) if args.finished else ([], [], [])
    )
    size = settings_lines(
        size_lines(args.finished, slug, families, unmeasured, kit=kit, unlisted=unlisted)
    )
    first = Path(groups[0][0])
    report_file = report_place(first, kit, slug) if size.checked else first
    reader, missing_pass, finished = reader_state(
        size, report_file, shown_place(report_file, Path.cwd())
    )
    listed_at = report_place(first, kit, slug, FAULTS) if size.checked else first
    folders = [*(Path(folder) for folder, _ in groups), *([kit] if kit else [])]
    faults, held = faults_state(
        size, listed_at, shown_place(listed_at, Path.cwd()), folders
    )
    checks, red = check_state(size, slug)
    # they come before the reasons given before they existed
    reasons[:0] = [reason for reason in (missing_pass, held) if reason is not None]
    if finished is not None:
        notes[:0] = [finished, *red]
    for line in [*size.lines, *checks, *size.beside, *reader, *faults, *project_step_lines(size)]:
        print(line)
    if reasons:
        print(f"Safe to close: no - {'; '.join(reasons)}; {'; '.join(notes)}")
    else:
        print(f"Safe to close: yes - {'; '.join(notes)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    # The kit prints this script with `python -E`, which ignores PYTHONUTF8: text that the
    # console's character set cannot show must not stop the run, and neither must a byte of a file
    # name that is not UTF-8, which git's output keeps as it is (`review_weight.text`).
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--slug",
        required=True,
        action=Once,
        help="the task's slug; a session with no task passes its lessons file's stem",
    )
    parser.add_argument(
        "--paths",
        nargs="+",
        action=InOrder,
        const="--paths",
        dest="given",
        default=[],
        help="the task's own files or folders by name, a deleted file until its removal is "
        "committed, repository-relative; after a --repo, that repository's; no pattern: without "
        "quotes the shell leaves deleted files out",
    )
    parser.add_argument(
        "--repo",
        action=InOrder,
        const="--repo",
        dest="given",
        help="a repository's top folder; the --paths after it are its task paths; repeatable",
    )
    parser.add_argument(
        "--running",
        action="append",
        default=[],
        help="work this session started that still runs; repeat for each",
    )
    parser.add_argument(
        "--scratch",
        action="append",
        default=[],
        help="a folder you made copies in; a note says what it still holds; repeat for each",
    )
    parser.add_argument("--no-fetch", action="store_true", help="skip the fetch before the push note")
    parser.add_argument(
        "--finished",
        action="store_true",
        help="the task is finished: measure its size in lines outside tests",
    )
    parser.add_argument(
        "--base",
        action=InOrder,
        const="--base",
        dest="given",
        metavar="COMMIT",
        help="the commit before the task's work, for the size; after a --repo, that repository's",
    )
    args = parser.parse_args(argv)
    try:
        given, args.bases = split_bases(args.given)
        args.paths, groups = split_groups(given)
    except ValueError as exc:
        parser.error(str(exc))
    if not groups and args.paths is None:
        parser.error("the following arguments are required: --paths")

    try:
        if groups:
            return report_groups(args, groups)
        return report(args)
    except (Unmeasured, subprocess.TimeoutExpired) as exc:
        print(f"close_state: could not measure: {exc}", file=sys.stderr)
        return 2


def report(args: argparse.Namespace) -> int:
    """Measure and print the line; every refusal is exit 2 with nothing on stdout."""
    refuse_bad_slug(args.finished, args.slug)
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Unmeasured("not a git repository")
    root = Path(top.stdout.strip())
    held, index = held_paths(str(root)), index_records(str(root))
    for listing in (held, index):
        if listing.returncode != 0:
            raise Unmeasured(f"git ls-files failed: {first_error_line(listing)}")
    task_paths, asked = spelled_task_paths(root, args.paths, held.stdout)
    nested, unread, unmeasured, unlisted = nested_groups(root, task_paths)
    missing, ignored, measurable = classify_paths(root, task_paths)
    missing = [path for path in missing if nested_repository(root, path) is None]
    if missing and args.finished:
        gone = held_at_base(root, missing, args.bases.get(-1), args.slug)
        missing = [path for path in missing if path not in gone]
    if missing:
        raise Unmeasured(nothing_matches(missing))
    ignored = [path for path in ignored if nested_repository(root, path) is None]
    dirty: list[str] = []
    if measurable:  # an empty pathspec would make `git status --` scan the whole repository
        status = git(
            root,
            "--no-optional-locks",  # a run cut short here would leave the index's lock behind
            "status",
            "--porcelain",
            "-z",
            "--untracked-files=all",
            "--",
            *map(literal, asked),
            *LESSONS_EXCLUDED,
        )
        if status.returncode != 0:
            raise Unmeasured(f"git status failed: {status.stderr.strip()}")
        dirty = [
            line[3:]
            for line in status_entries(status.stdout)
            if not measured_inside(root, line, nested)
        ]
        dirty += unlisted_changes(str(root), asked, held.stdout, index.stdout, dirty)
    reasons: list[str] = []
    if dirty:
        shown = ", ".join(dirty[:3]) + (f" and {len(dirty) - 3} more" if len(dirty) > 3 else "")
        reasons.append(f"{len(dirty)} uncommitted task path(s): {shown}{skipped_hint(dirty)}")
    nested_reasons, nested_notes = nested_states(root, nested)
    reasons += nested_reasons
    reasons += [f"still running: {what}" for what in args.running]
    kit, unknown = kit_store(root)
    reasons += team_reasons(root, kit)
    if unknown is not None:
        reasons.append(f"kit project unknown: {unknown}")
        lessons = (
            f"lesson count for {args.slug} unknown: the kit project could not be measured"
        )
    else:
        lessons, refused = lessons_note(root, args.slug, kit)
        reasons += [refused] if refused is not None else []
    pushed = push_note(root, fetch=not args.no_fetch)
    size = settings_lines(
        size_lines(
            args.finished,
            args.slug,
            [size_family((root.name, root, asked, args.bases.get(-1)), nested)],
            [each.relative_to(root).as_posix() for each in unmeasured],
            kit=kit,
            unlisted=unlisted,
        )
    )
    report_file = report_place(root, kit, args.slug) if size.checked else root
    reader, missing_pass, finished = reader_state(
        size, report_file, shown_place(report_file, root)
    )
    listed_at = report_place(root, kit, args.slug, FAULTS) if size.checked else root
    faults, held = faults_state(
        size, listed_at, shown_place(listed_at, root), [root, *([kit] if kit else [])]
    )
    checks, red = check_state(size, args.slug)
    # they come before the reasons given before they existed
    reasons[:0] = [reason for reason in (missing_pass, held) if reason is not None]
    notes = [
        *nested_notes,
        *unread,
        f"{root.name}: {pushed}" if nested else pushed,
        lessons,
        *map(scratch_note, args.scratch),
    ]
    if ignored:
        shown = ", ".join(ignored[:3]) + (
            f" and {len(ignored) - 3} more" if len(ignored) > 3 else ""
        )
        notes.insert(
            0,
            f"{len(ignored)} task path(s) git-ignored (kept on disk, never committed): {shown}",
        )
    if finished is not None:
        notes[:0] = [finished, *red]
    for line in [*size.lines, *checks, *size.beside, *reader, *faults, *project_step_lines(size)]:
        print(line)
    if reasons:
        print(f"Safe to close: no - {'; '.join(reasons)}; {'; '.join(notes)}")
    else:
        print(f"Safe to close: yes - {'; '.join(notes)}")
    return 0


def split_bases(
    given: list[tuple[str, str | Sequence[str] | None]],
) -> tuple[list[tuple[str, str | Sequence[str] | None]], dict[int, str]]:
    """The options without `--base`, and each base by the group it belongs to: the number of the
    `--repo` before it, or -1 with no `--repo` before it. ValueError for a second base of one."""
    rest: list[tuple[str, str | Sequence[str] | None]] = []
    bases: dict[int, str] = {}
    group = -1
    for option, values in given:
        if option == "--base":
            if group in bases:
                raise ValueError("--base is given twice for one repository: give it once")
            bases[group] = str(values)
            continue
        if option == "--repo":
            group += 1
        rest.append((option, values))
    if -1 in bases and group >= 0:
        raise ValueError("--base before the first --repo: give each repository its own after it")
    return rest, bases


Top = tuple[str, Path, list[str], str | None]
# Who a place is (`Place.role`), which decides whether "no change" there is said (effort-weights.md
# section 3, the table of the `Size:` line): the repository of the call or a group; a repository below
# that a task path lies in or names; one merely found directly in a task folder.
TOP, NAMED, FOUND = "top", "named", "found"
NOT_CHECKED = "Not checked: size and reader. Add --finished when the task is finished"


class Place(NamedTuple):
    """A place the size measures: its name, its folder, its task paths relative to it as given (the
    lessons left out), its pathspecs, its base by hand, a note and its `role`. With pathspecs the
    note is the advice that stands for `review_weight.GIVE_BASE` ("" keeps it); without, why it
    cannot be measured ("" for none)."""

    name: str
    folder: Path
    paths: list[str]
    pathspecs: list[str]
    given: str | None
    note: str
    role: str


def size_family(
    top: Top,
    nested: dict[Path, list[str]],
    prefix: str = "",
    elsewhere: Sequence[Path] = (),
) -> list[Place]:
    """What the size measures for one top folder (name, folder, task paths as given, base by hand):
    the top with its task paths that no repository below it holds, those repositories left out,
    then each repository below it that the close measures, named as the close names it, from its
    own default branch. A `--base` is the top's; where the top holds no task path of its own it is
    the one repository's below, and with several it is nobody's, which cannot be measured. A
    repository in `elsewhere`, measured as a group of its own, is left out of the top and not
    measured here; none when nothing is left."""
    name, folder, paths, given = top
    own = [path for path in paths if nested_repository(folder, path) is None]
    entered: list[Path] = []
    for path in paths:
        held = nested_repository(folder, path)
        if held is not None:
            entered.append(held[0])
    apart = [
        f":(exclude,literal){each.relative_to(folder).as_posix()}"
        for each in dict.fromkeys([*nested, *elsewhere])
    ]
    below: list[Place] = []
    for each, inside in nested.items():
        if each in elsewhere:
            continue
        shown = f"{prefix}{each.relative_to(folder).as_posix()}"
        advice = (
            f"give it its own --repo {os.path.abspath(each)} --paths … "
            "--base <commit before the work>"
        )
        role = NAMED if any(same_folder(each, other) for other in entered) else FOUND
        below.append(
            Place(shown, each, inside, [*map(literal, inside)], None, advice, role)
        )
    if not own and not below and nested:
        return []
    if given is not None and not own and below:
        if len(below) > 1:
            names = listed([each.name for each in below])
            whose = f"--base belongs to {name}; give {names} each its own --repo"
            return [Place(name, folder, [], [], given, whose, TOP)]
        below = [below[0]._replace(given=given, note="")]
    specs = [*map(literal, own), *apart] if own else []
    return [Place(name, folder, own, specs, given, "", TOP), *below]


def one_line(name: str) -> str:
    """A text of the size line, its control characters escaped: a name with a line break must not
    print a line of its own, such as a false last line."""
    return "".join(
        f"\\x{ord(each):02x}" if ord(each) < 0x20 or ord(each) == 0x7F else each
        for each in name
    )


def said(place: Place, family: list[tuple[Place, bool]]) -> bool:
    """Whether "no change" (or uncommitted tests alone) in `place` makes the task "could not
    measure", among several places: never for a repository merely found in a task folder, always
    for one a task path lies in, and for the repository of the call or a group unless a repository
    in its folder, found there, given as a group or standing directly in one of its task folders,
    has counted lines or a commit since its base (`family` holds each place with that answer)."""
    if place.role != TOP:
        return place.role == NAMED
    here = os.path.realpath(place.folder)
    return not any(
        changed
        and other is not place
        and (
            other.role != NAMED
            or any(
                same_folder(other.folder.parent, place.folder / path)
                for path in place.paths
            )
        )
        and os.path.realpath(other.folder).startswith(here + os.sep)
        for other, changed in family
    )


class Finished:
    """What `--finished` found: the lines above the last one that the size prints, why a reader is
    owed by names and size (None for none), whether a spec takes the size and the reader away,
    each changed path, as the lines name it and where it lies, for the age of the reader's report,
    and each measured place with its changed files and its task paths from its top and the name the
    lines give it, for the project's settings (`settings_lines`); and the question on changed files that
    no task path names (`beside_the_paths`). Without `--finished` only the line
    `Not checked: …`, and nothing else is checked."""

    def __init__(
        self,
        lines: list[str],
        *,
        checked: bool = True,
        owed: str | None = None,
        spec: bool = False,
        changed: Sequence[tuple[str, Path]] = (),
        places: Sequence[tuple[Path, list[str], list[str], str]] = (),
    ) -> None:
        self.lines = lines
        self.checked = checked
        self.owed = owed
        self.spec = spec
        self.changed = list(changed)
        self.places = list(places)
        self.beside: list[str] = []


def size_lines(
    finished: bool,
    slug: str,
    families: list[list[Place]],
    unmeasured: Sequence[str] = (),
    *,
    kit: Path | None = None,
    unlisted: Sequence[str] = (),
) -> Finished:
    """The lines above the last one: the size of a finished task, measured by the neighbour
    `review_weight.py` in each place, or the note that it was not checked, every name escaped
    (`one_line`); and what the reader needs (`Finished`). Each family is a top folder and the
    repositories below it (`size_family`). The rule, place by place, is the table of the `Size:`
    line in section 3 of effort-weights.md; a size that could not be measured owes the full closing
    review and a reader. A `.specs/<slug>/` with a spec in a measured folder or in the kit project
    takes the line and the reader away; the start record is looked for in each of them too. Loaded
    only here, because two test files load this script alone."""
    if not finished:
        return Finished([NOT_CHECKED], checked=False)
    import review_weight  # the neighbour in this folder, which Python searches first

    looked = [place.folder for family in families for place in family]
    looked = list(dict.fromkeys(looked + ([kit] if kit else [])))
    # A top whose task paths all stand in repositories below it is no place of its own.
    families = [
        [place for place in family if place.pathspecs or place.note] or family[:1]
        for family in families
        if family
    ]
    places = [place for family in families for place in family]
    if any(
        os.path.isfile(folder / ".specs" / slug / name)
        for folder in looked
        for name in ("spec.md", "requirements.md")
    ):
        many = len(places) > 1
        return Finished(
            [],
            spec=True,
            places=[
                spec_place(place, many or place.role != TOP, slug, looked)
                for place in places
            ],
        )
    if unmeasured:
        many = len(unmeasured) > 1
        line = (
            f"Size: could not measure: {listed(list(unmeasured))} "
            f"{'are other repositories' if many else 'is another repository'}: "
            f"give {'each' if many else 'it'} its own --repo"
        )
    elif unlisted:
        them = "them" if len(unlisted) > 1 else "it"
        line = (
            f"Size: could not measure: {'; '.join(unlisted)}; "
            f"give --paths that leave {them} out"
        )
    else:
        based: dict[int, str] = {}
        found = measured_size(review_weight, slug, families, places, looked, based)
        known = {path for _, path in found.changed}
        found.beside = beside_the_paths(review_weight, slug, places, looked, based, known)
        return found
    return reader_needs(review_weight, places, {}, line, unknown=True)


def beside_the_paths(
    review_weight: ModuleType,
    slug: str,
    places: list[Place],
    looked: list[Path],
    based: dict[int, str],
    known: set[Path],
) -> list[str]:
    """For each measured place the question on its changed files that the reader's list knows by a kind
    and that are not `known`, neither in the task paths nor a team's file, which has a line of its own;
    the likeliest first (`likeliest_first`). It asks and decides nothing: whose a file is cannot be seen
    here, and where git cannot tell there is no line. `based` holds the base of each place that the size
    was measured from, by `id`; git is asked for the others, and there also for what was deleted in a
    folder that a task path names, which no listing of that folder holds any more."""
    lines: list[str] = []
    for place in places:
        if not place.pathspecs:
            continue
        own = known
        try:
            base = based.get(id(place))
            if base is None:
                base, _ = review_weight.size_base(place.folder, place.given, slug, looked)
                named = review_weight.diff_paths(
                    place.folder, base, "HEAD", "--", *place.pathspecs
                )
                own = known | {place.folder / path for path in named}
            changed, committed = likeliest_first(review_weight, place.folder, base, own)
            prompts = review_weight.prompt_folders(place.folder)
        except review_weight.Unmeasured:
            continue
        found = [
            (path, kind)
            for path in changed
            if place.folder / path not in own
            and review_weight.tried_by_name(path)
            and (kind := review_weight.reader_kind(path, prompts)) is not None
        ]
        if not found:
            continue
        where = f"{place.name}/" if len(places) > 1 or place.role != TOP else ""
        shown = ", ".join(f"{where}{path} ({kind})" for path, kind in found[:3])
        more = f" and {len(found) - 3} more" if len(found) > 3 else ""
        whose = "Whose is it? If it is this task's, name it and run this again"
        if len(found) > 1:
            whose = "Whose are they? If they are this task's, name them and run this again"
        earlier = place.given is None and any(path in committed for path, _ in found)
        hint = "; for earlier work give --base <commit before this task>" if earlier else ""
        lines.append(
            one_line(f"Not in --paths, changed since {base[:8]}: {shown}{more}. {whose}{hint}")
        )
    return lines


def likeliest_first(
    review_weight: ModuleType, folder: Path, base: str, known: set[Path]
) -> tuple[list[str], set[str]]:
    """The files of a repository that differ from `base`, and which of them are committed. First stands
    what a commit holds together with a `known` file, then what nobody committed, then the rest, and in
    each the file that was changed last: on a branch that holds earlier tasks, an order by kind named
    the same three files of theirs at each close and hid the one that was forgotten."""
    committed = {*review_weight.diff_paths(folder, base, "HEAD")}
    edited = review_weight.status_paths(folder)
    log = ("log", "-z", "--format=%x01", "--name-only", "--no-renames", "--no-show-signature")
    together: list[str] = []
    others: list[str] = []
    for commit in review_weight.text(
        review_weight.git(folder, *log, f"{base}..HEAD")
    ).split("\x01\0"):
        files = [path.removeprefix("\n") for path in commit.split("\0") if path]
        beside = any(folder / path in known for path in files)
        (together if beside else others).extend(files)
    order = dict.fromkeys([*together, *edited, *others, *sorted(committed)])
    changed = {*committed, *edited}
    return [path for path in order if path in changed], committed


# What `measured_size` found in each place for the reader (`reader_needs`), by `id` of the place:
# the place's `review_weight.Size` and the prompt folders its `AGENTS.md` names.
Seen = dict[int, tuple[Any, list[str]]]
# The team's files (`.ai/team-kit.toml`) that changed since a place's base, whatever its task paths
# name, by `id` of the place: they count for the settings (`settings_lines`).
Teams = dict[int, list[str]]


# What to do when nothing differs from a base by hand: `--base` was given, so asking for it again
# cannot help, and a task path the task did not change is the other way it comes about.
EARLIER = "give an earlier commit, or leave out what the task did not change"


def measured_size(
    review_weight: ModuleType,
    slug: str,
    families: list[list[Place]],
    places: list[Place],
    looked: list[Path],
    based: dict[int, str],
) -> Finished:
    """The `Size:` line of `size_lines` once nothing stops it before measuring, with what the reader
    needs (`reader_needs`), and in `based` the base of each place it was measured from
    (`beside_the_paths`): each place in the first row of the table that fits it, then the first
    one that cannot be measured, else the first "no change" that is `said`, else the sum. A place
    whose task paths name only files that never count asks git nothing for its size; the reader's
    list is still tried on it (`named_size`), where nothing differs from its base by hand it is
    said as a counted place is, and a folder among them whose base is not known cannot be measured."""
    seen: Seen = {}
    teams: Teams = {}
    lines = 0
    top, top_lines = "", 0
    bases: list[str] = []
    silent: list[tuple[Place, str, list[tuple[Place, bool]]]] = []
    for family in families:
        answers: list[tuple[Place, bool]] = []
        for place in family:
            named = len(places) > 1 or place.role != TOP
            advice = place.note or review_weight.GIVE_BASE
            try:
                if not place.pathspecs and place.note:
                    raise review_weight.Unmeasured(place.note)
                prompts = review_weight.prompt_folders(place.folder)
                if review_weight.named_uncounted(place.folder, place.paths):
                    given = None
                    if place.given is not None:
                        given = review_weight.commit_of(place.folder, place.given)
                        bases.append(given)
                        based[id(place)] = given
                    named_files = named_size(review_weight, place, slug, looked)
                    seen[id(place)] = (named_files, prompts)
                    teams[id(place)] = team_changes(review_weight, place, slug, looked)
                    answers.append((place, False))
                    if given and place.pathspecs and not named_files.touched:
                        # As below: a base by hand from which nothing differs is a wrong base.
                        why = f"nothing differs from {given[:8]}: {EARLIER}"
                        silent.append(
                            (place, f"{place.name}: {why}" if named else why, answers)
                        )
                    continue
                base, against = review_weight.size_base(
                    place.folder, place.given, slug, looked
                )
                based[id(place)] = base
                size = review_weight.measure(place.folder, base, place.pathspecs)
                # A team's file changed outside the task paths still counts for the settings.
                teams[id(place)] = review_weight.team_file_changes(place.folder, base)
                committed = (
                    not size.changed
                    and size.touched
                    and review_weight.committed_since(
                        place.folder, base, place.pathspecs
                    )
                )
            except review_weight.Unmeasured as exc:
                why = str(exc).replace(review_weight.GIVE_BASE, advice)
                why = f"{place.name}: {why}" if named else why
                return reader_needs(
                    review_weight,
                    places,
                    seen,
                    f"Size: could not measure: {why}",
                    unknown=True,
                    teams=teams,
                )
            seen[id(place)] = (size, prompts)
            bases.append(base)
            answers.append((place, size.changed or committed))
            if size.changed:
                lines += size.lines
                if size.top_lines > top_lines:
                    top = f"{place.name}/{size.top}" if named else size.top
                    top_lines = size.top_lines
            elif not committed and (place.given is None or not size.touched):
                # A base by hand from which nothing differs is a wrong base, not 0 lines: the commit
                # of the work itself is an easy mistake where no `origin` names a default branch.
                if place.given is not None:
                    why = f"nothing differs from {base[:8]}: {EARLIER}"
                elif size.touched:
                    why = f"only tests or uncounted files changed against {against}; {advice}"
                else:
                    why = f"no change against {against}; {advice}"
                silent.append(
                    (place, f"{place.name}: {why}" if named else why, answers)
                )
    for place, why, family in silent:
        if len(places) == 1 or said(place, family):
            return reader_needs(
                review_weight,
                places,
                seen,
                f"Size: could not measure: {why}",
                unknown=True,
                teams=teams,
            )
    by_hand = any(place.given is not None for place in places)
    hand = ", given by hand" if by_hand else ""
    line = ""
    if lines >= review_weight.SIZE_LIMIT:
        since = (
            f"in {len(places)} repositories"
            if len(places) > 1
            else f"since {bases[0][:8]}"
        )
        line = (
            f"Size: {lines} lines outside tests {since}{hand}, {top_lines} of them in {top}: "
            f"more than a small task. {review_weight.OWED_FULL}"
        )
    elif by_hand:
        measured = (
            f"in {len(places)} repositories"
            if len(places) > 1
            else f"from {bases[0][:8]}"
        )
        line = f"Size: {lines} lines outside tests, measured {measured}{hand}"
    return reader_needs(review_weight, places, seen, line, lines, teams=teams)


def named_size(
    review_weight: ModuleType, place: Place, slug: str, looked: list[Path]
) -> Any:
    """What the reader's list is tried on in a place whose task paths name only files that never
    count, where the size asks git nothing: what differs from its base when git can tell. Where it
    cannot, or where nothing differs and no base was given (the work is on the default branch), the
    files as named (a test, a lock file or `.ai/review-rules.md` still shows its kind), tried as
    `measure` tries them. A folder's name says nothing of the files in it: `Unmeasured` where git
    cannot tell, and not tried where nothing differs. Nothing for a place with no task path left."""
    if not place.pathspecs:
        return review_weight.Size(False, 0, "", 0)
    files = [path for path in place.paths if not os.path.isdir(place.folder / path)]
    size = None
    try:
        base, _ = review_weight.size_base(place.folder, place.given, slug, looked)
        size = review_weight.measure(place.folder, base, place.pathspecs)
        if size.touched or place.given is not None:
            return size
    except review_weight.Unmeasured:
        if files != place.paths:
            raise
    tests = [path for path in files if review_weight.TEST_FILE.search(path)]
    tried = [path for path in files if review_weight.tried_by_name(path)]
    # No path that differs: the age of the report reads the task paths as given (`reader_needs`).
    ignored = size.ignored if size else ()
    return review_weight.Size(
        False, 0, "", 0, size is None, (), tried, bool(tests), ignored
    )


def team_changes(
    review_weight: ModuleType, place: Place, slug: str, looked: list[Path]
) -> list[str]:
    """The team's files that changed since the base of a place whose task paths name only files that
    never count, where the size asks git nothing (`review_weight.team_file_changes`); where the
    base cannot be told, those that are not committed."""
    try:
        base, _ = review_weight.size_base(place.folder, place.given, slug, looked)
        return review_weight.team_file_changes(place.folder, base)
    except review_weight.Unmeasured:
        return review_weight.uncommitted_team_file_changes(place.folder)


# Why a reader is owed for a size that could not be measured, where no kind is named.
NOT_MEASURED = "not measured"


def reader_needs(
    review_weight: ModuleType,
    places: list[Place],
    seen: Seen,
    line: str,
    lines: int = 0,
    *,
    unknown: bool = False,
    teams: Teams | None = None,
) -> Finished:
    """The `Finished` of the size line `line` ("" for none): the kinds of the list on what each
    place changed (`seen`), each changed path for the age of the reader's report, and why a reader
    is owed. A size that could not be measured (`unknown`) owes the full closing review and a
    reader, `not measured` unless a kind is named; in a place that was not measured, a team's file
    that is not committed still counts."""
    kinds: list[tuple[str, str]] = []
    paths: list[tuple[str, Path]] = []
    # For the settings: each place, its changed files and its task paths from its top, and its name
    # (`Finished.places`).
    touched: list[tuple[Path, list[str], list[str], str]] = []
    teams = teams or {}
    tests = any_changed = False
    for place in places:
        named = len(places) > 1 or place.role != TOP

        def shown(path: str, name: str = place.name, named: bool = named) -> str:
            return one_line(f"{name}/{path}" if named else path)

        spare = [spec for spec in place.pathspecs if spec.startswith(":(exclude")]
        result = seen.get(id(place))
        moved = teams.get(id(place), [])
        # A place with a note and no pathspec is no repository, or is given wrongly.
        if id(place) not in teams and (place.pathspecs or not place.note):
            # What git cannot tell here either is no reason to lose the closing line.
            with suppress(review_weight.Unmeasured):
                moved = review_weight.uncommitted_team_file_changes(place.folder)
        # The task paths as given stand for the change only where it was not measured.
        own = [
            *(place.paths if result is None else ()),
            *(result[0].paths if result is not None else ()),
            *moved,
        ]
        shown_as = f"{place.name}/" if named else ""
        touched.append((place.folder, list(dict.fromkeys(own)), place.paths, shown_as))
        # A team's file changed after the reader's pass is newer than the report, wherever it lies.
        paths += [(shown(path), place.folder / path) for path in moved]
        if result is None or not result[0].paths:
            # Not measured, or nothing differs: the task paths as given stand for the change.
            paths += [
                (shown(each), place.folder / each)
                for path in place.paths
                for each in files_in(place.folder, path, spare)
            ]
        else:
            # A file that a task path names itself is aged too, changed or not: one changed back to
            # its base after the report, or a new one deleted again, differs no more. Inside a named
            # folder only what differs is aged, because a branch switch gives every file a new time.
            paths += [
                (shown(path), place.folder / path)
                for path in place.paths
                if os.path.islink(place.folder / path)
                or not os.path.isdir(place.folder / path)
            ]
        if result is None:
            continue
        size, prompts = result
        tests = tests or size.tests
        any_changed = any_changed or size.changed
        here = review_weight.reader_kinds(size, prompts, place.paths)
        kinds += [(kind, shown(path)) for kind, path in here]
        paths += [(shown(path), place.folder / path) for path in size.paths]
        for path in (path for _, path in here if path in size.ignored):
            # Git lists an ignored folder as `dir/`: the task paths in it, else all of it.
            inner = [
                each for each in place.paths if f"{each.rstrip('/')}/".startswith(path)
            ]
            paths += [
                (shown(each), place.folder / each)
                for named in inner or [path.rstrip("/")]
                for each in files_in(place.folder, named, spare, ignored=True)
            ]
    tests_only = tests and not any_changed
    if unknown:
        owed = review_weight.owed_reason(kinds, 0, tests_only) or NOT_MEASURED
        line = f"{line}. {review_weight.OWED_FULL}"
        return Finished([one_line(line)], owed=owed, changed=paths, places=touched)
    owed = review_weight.owed_reason(kinds, lines, tests_only)
    return Finished(
        [one_line(line)] if line else [], owed=owed, changed=paths, places=touched
    )


def by_kit_project(
    folder: Path, changed: list[str], paths: list[str]
) -> list[tuple[Path, list[str]]]:
    """The changed files of the place `folder` by the folder whose settings they take: the nearest
    one above the file, inside the place, that is a kit project of its own (`_kp_own`), no link and
    no other repository; else the place. Where nothing changed, the task paths say which folders
    count, each with no file."""
    judged: dict[Path, bool] = {Path(): True}

    def owns(up: Path) -> bool:
        if up not in judged:
            here = str(folder / up)
            judged[up] = (
                _kp_own(here) and not _kp_is_link(here) and not _kp_marks(here, ".git")
            )
        return judged[up]

    groups: dict[Path, list[str]] = {}
    for path in changed or paths or ["."]:
        # The path itself too: a task path, and what git ignores, can be the folder.
        own = next((up for up in (Path(path), *Path(path).parents) if owns(up)), Path())
        groups.setdefault(own, []).append(path)
    return [(folder / own, files if changed else []) for own, files in groups.items()]


def settings_project(folder: Path) -> str:
    """The kit project of a place or of a folder in it (`kit_project`); the folder itself when it has
    none or it cannot be measured."""
    try:
        return kit_project(str(folder)) or str(folder)
    except KitProjectUnknown:
        return str(folder)


def settings_lines(finish: Finished) -> Finished:
    """The project's settings at a finished task without a spec, for each measured place and each
    folder in it that is a kit project of its own (`by_kit_project`): its kit project
    (`settings_project`) and its changed files; a kit project outside every measured place is asked
    for a change of its team's file (`kit_team_file_changes`), which then counts for the age of the
    reader's report too. Their
    `Setting` lines come first, each different one once, with one for a team project whose settings
    do not count (`unread_team_project`) and one for the kit project of the place whose settings do
    not count in such a folder; a reader that a setting owes counts only where names and size owe
    none, so a setting can only add. A change of a team's file is named before `not measured`."""
    if not finish.checked or finish.spec:
        return finish
    import review_weight  # the neighbour in this folder, which Python searches first

    lines: list[str] = []
    why = ""
    asked = [
        (each, files, shown_as, folder)
        for folder, changed, paths, shown_as in finish.places
        for each, files in by_kit_project(folder, changed, paths)
    ]
    # A folder inside a place is measured with it: `team_file_changes` finds its file.
    measured = {os.path.realpath(folder) for folder, *_ in [*finish.places, *asked]}
    for folder, changed, shown_as, place in asked:
        project = settings_project(folder)
        if os.path.realpath(project) not in measured:
            # The team project in a repository of its own: a change of its file still owes one.
            measured.add(os.path.realpath(project))
            try:
                moved = review_weight.kit_team_file_changes(Path(project))
            except review_weight.Unmeasured:  # no repository: nothing to compare the file with
                moved = []
            name = os.path.basename(project)
            why = why or next((f"the team's settings: {name}/{p}" for p in moved), "")
            finish.changed += [(f"{name}/{p}", Path(project, p)) for p in moved]
        unread = unread_team_project(project)
        passed = [] if unread is None else [f"the team project {os.path.basename(unread)}"]
        above = settings_project(place)  # the project itself, but for a folder in the place
        if above != project and (unread is None or not same_folder(above, unread)):
            there = review_weight.load_settings(above)
            if there.team or there.unsure:
                passed.append(os.path.basename(above))
        here = os.path.basename(project)
        lines += [
            f"Setting ({here}): the settings of {name} do not count here, because {here} has an "
            ".ai/ folder of its own"
            for name in passed
        ]
        found, reason = review_weight.settings_at_close(project, changed, shown_as)
        lines += found
        why = why or reason
    finish.lines = [*map(one_line, dict.fromkeys(lines)), *finish.lines]
    moved_file = finish.owed == NOT_MEASURED and why.startswith("the team's settings: ")
    if why and (finish.owed is None or moved_file):
        finish.owed = one_line(why)
    return finish


def spec_place(
    place: Place, named: bool, slug: str, looked: Sequence[Path]
) -> tuple[Path, list[str], list[str], str]:
    """A place of a task with a spec, whose size is not measured, as `Finished.places` holds it:
    its changed files from its top, for the project's own close steps, and its task paths; where
    the files cannot be measured, the task paths as given stand for them."""
    import review_weight  # the neighbour in this folder, which Python searches first

    paths = list(place.paths)
    try:
        if place.pathspecs:
            base, _ = review_weight.size_base(place.folder, place.given, slug, looked)
            paths = review_weight.measure(place.folder, base, place.pathspecs).paths
    except review_weight.Unmeasured:
        pass  # the task paths as given stand for the change
    shown_as = f"{place.name}/" if named else ""
    return place.folder, list(dict.fromkeys(paths)), place.paths, shown_as


def project_step_lines(finish: Finished) -> list[str]:
    """The project's own close steps (`close-steps` in the team's file) whose paths a changed file
    of the same kit project matches, by the folder rule of the settings (`by_kit_project`), each
    different line once, with or without a spec. They run nothing and change no other line."""
    if not finish.checked:
        return []
    import review_weight  # the neighbour in this folder, which Python searches first

    lines: list[str] = []
    for folder, changed, paths, shown_as in finish.places:
        for each, files in by_kit_project(folder, changed, paths):
            project = settings_project(each)
            lines += review_weight.project_steps(project, files, shown_as)
    return list(map(one_line, dict.fromkeys(lines)))


def unread_team_project(project: str) -> str | None:
    """The team project whose settings do not count in the kit project `project`: a service that a
    team map lists and that holds `.ai/` of its own, which comes first (`kit_project`). Only when
    that team project has a setting that would count, or a line that cannot be used; None when no
    map lists it or that cannot be told."""
    import review_weight  # the neighbour in this folder, which Python searches first

    chain = [os.path.realpath(project)]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    top = next((up for up in chain if _kp_marks(up, ".git")), None)
    if top is None or not _kp_marks(chain[0], ".ai"):
        return None
    try:
        listed = _kp_listing(top)
    except KitProjectUnknown:
        return None
    if listed is None or os.path.realpath(listed) == chain[0]:
        return None
    there = review_weight.load_settings(listed)
    return listed if there.team or there.unsure else None


READERS = (".ai", "tmp", "readers")
# The report's name: a task's slug, or the stem of the lessons file that a session with no task
# passes, `<YYYY-MM-DD>-<topic>` with a topic of up to 40 characters; no `/`, no `..`.
REPORT_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,50}")
NO_PASS = "the fresh reader's pass is missing"
WAIVED = re.compile(r'Waived: "(.*\S.*)" \((\d{4}-\d{2}-\d{2})\)')
# The words of the page's form, `"<their words>"`, which nobody filled in.
UNFILLED = re.compile(r"\s*<.*>\s*")
OPEN = re.compile(r"Verdict: open - (.*\S.*)")
WAITING = re.compile(r"Waiting for: (.*\S.*)")
MARKS = ("Verdict:", "Waiting for:", "Waived:")
# A line below the verdict that counts which starts so, behind spaces and Markdown signs and in any
# letter case, makes it no verdict; `**Verdict**:`, whose bold ends before the colon, does too.
LATER_MARKS = re.compile(r"(?:[\s*_#>+`-]|\d+[.)])*(?:verdict|waiting for)[\s*_`]*:", re.I)
AT_THE_END = "write the verdict as the last line, at the start of a line"


def unfenced(text: str) -> list[tuple[int, str]]:
    """The lines of a report that can carry its verdict, their ends stripped, each with its index
    in `text.splitlines()`: outside its fenced code blocks, which close as
    `review_weight.unfenced_lines` says, and its HTML comments. A verdict that a block or a comment
    quotes, such as the brief's form, is no verdict, and nor is one that does not start at the margin
    (a line indented by four spaces is code)."""
    import review_weight  # the neighbour in this folder, which Python searches first

    lines: list[tuple[int, str]] = []
    comment = False
    for number, line in review_weight.unfenced_numbered(text.splitlines()):
        if not comment and line.lstrip().startswith("<!--"):
            comment, line = True, line.split("<!--", 1)[1]
        if comment:
            comment = "-->" not in line
            continue
        lines.append((number, line.rstrip()))
    return lines


def a_day(word: str) -> bool:
    """Whether `word`, of the form YYYY-MM-DD, is a day of the calendar."""
    try:
        datetime.date.fromisoformat(word)
    except ValueError:
        return False
    return True


def refuse_bad_slug(finished: bool, slug: str) -> None:
    """With `--finished` the slug names the reader's report file, so it is refused where it is no
    plain file name (`REPORT_SLUG`); without, a call runs as it always did."""
    if finished and not REPORT_SLUG.fullmatch(slug):
        raise Unmeasured("the slug must match [a-z0-9][a-z0-9-]{0,50} in full")


def report_place(
    folder: Path, kit: Path | None, slug: str, shelf: Sequence[str] = READERS
) -> Path:
    """The reader's report: `.ai/tmp/readers/<slug>.md` in the main checkout of the repository
    `folder` is in, beside the start records; for one without a `.ai/` of its own (`_kp_own`), that
    of the kit project. With another `shelf`, the task's file there."""
    import review_weight  # the neighbour in this folder, which Python searches first

    main = review_weight.main_worktree(folder) or folder
    if kit is not None and not _kp_own(str(main)):
        main = review_weight.main_worktree(kit) or kit
    return main.joinpath(*shelf, f"{slug}.md")


CHECKS = (".ai", "tmp", "checks")


def checks_place(folder: Path, slug: str) -> Path:
    """Where `gate_run.py` keeps the records of a task's checks in the repository `folder`: a folder
    beside the reader's report of a task in that repository alone. Its own kit project decides, never
    the working folder's, because the records of one repository are read from another one too."""
    refuse_bad_slug(True, slug)
    kit = Path(settings_project(folder))
    return report_place(folder, kit, slug, CHECKS).with_suffix("")


def shown_place(path: Path, root: Path) -> str:
    """A path as the lines print it: from `root` when it lies there, else whole."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def files_in(
    folder: Path, path: str, spare: Sequence[str] = (), *, ignored: bool = False
) -> list[str]:
    """`path` of the repository `folder`, from its top, as the age of the reader's report reads
    it: a folder by its files, because its own time changes only when a file is added to it or
    taken away, never when one in it is edited. Those files are the ones git holds or sees, the
    lessons and `spare` (pathspecs that leave a repository below out) aside; in a folder that git
    ignores, where git lists none or cannot list it, every file below it and the folder, `.git` and
    other repositories aside. Anything else is itself. `os.path`, because `Path.is_dir` raises before
    Python 3.14 for a path behind a folder that cannot be entered."""
    where = folder / path
    if os.path.islink(where) or not os.path.isdir(where):
        return [path]
    if not ignored:
        import review_weight  # the neighbour in this folder, which Python searches first

        try:
            raw = review_weight.git(
                folder,
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
                "--",
                literal(path),
                *spare,
                *LESSONS_EXCLUDED,
            )
            listed = review_weight.nul_fields(raw)
        except review_weight.Unmeasured:
            listed = []
        if listed:  # else all of it is ignored, or git cannot list it
            return listed
    found = [path]
    for here, names, files in os.walk(where):
        names[:] = [
            name
            for name in names
            if name != ".git" and not os.path.lexists(Path(here, name, ".git"))
        ]
        found += [Path(here, name).relative_to(folder).as_posix() for name in files]
    return found


def changed_at(path: Path) -> int:
    """When `path` changed, in nanoseconds; for one that is gone, the time of the folder it stood
    in, or of the next one above that is still there."""
    for each in (path, *path.parents):
        try:
            return each.lstat().st_mtime_ns if each == path else each.stat().st_mtime_ns
        except OSError:
            continue
    return 0


def reader_state(
    finish: Finished, report: Path, shown: str
) -> tuple[list[str], str | None, str | None]:
    """The `Reader:` line (none or one), the reason for `no` it brings, and the note `finished…`
    that stands first among the notes. The last line of the report outside a fenced block that
    starts at the margin with `Verdict:`, `Waiting for:` or `Waived:` counts (`unfenced`), unless a
    line below it, in a block or a comment too, starts with `Verdict:` or `Waiting for:` in any
    letter case once stripped of spaces and Markdown signs (`LATER_MARKS`): then there is no
    verdict. A waiver counts only with words of a person, not the form's
    `<…>`, and a real day; a pass counts only when the report is newer than every changed file and
    every file `--paths` names, and its line says so when the report names none of them, whatever
    folder or letter case. A report that is there counts where no reader is owed too; one that
    is no regular file is not read."""
    if not finish.checked:
        return [], None, None
    if finish.spec:
        return [], None, "finished"
    try:
        if is_no_file(report):  # a read of a pipe or a device can wait for ever
            return [f"Reader: no verdict in {shown}"], NO_PASS, "finished"
        text = report.read_text(encoding="utf-8", errors="replace")
        written = report.stat().st_mtime_ns
    except FileNotFoundError:
        if finish.owed is None:
            return [], None, "finished, no reader owed by names and size"
        line = f"Reader: owed ({finish.owed}) by a fresh agent, no report at {shown}"
        return [line], NO_PASS, "finished"
    except OSError:
        return [f"Reader: no verdict in {shown}"], NO_PASS, "finished"
    marks = [
        (number, line) for number, line in unfenced(text) if line.startswith(MARKS)
    ]
    number, last = marks[-1] if marks else (0, "")
    # A verdict below the one that counts, indented, marked up, in a block or in a comment, may be the
    # later word of the same reader: which one stands is not known, so neither counts.
    below = text.splitlines()[number + 1 :]
    if marks and any(LATER_MARKS.match(line) for line in below):
        return [f"Reader: no verdict in {shown}: {AT_THE_END}"], NO_PASS, "finished"
    waived = WAIVED.fullmatch(last)
    if waived and a_day(waived[2]) and not UNFILLED.fullmatch(waived[1]):
        words, day = waived[1].strip(), waived[2]
        return [f'Reader: waived by a person: "{words}" ({day})'], None, "finished"
    if last == "Verdict: pass":
        # The report itself is left out, where git does not ignore it.
        newer = [
            (changed_at(path), name)
            for name, path in finish.changed
            if not same_folder(path, report)
        ]
        newer = [each for each in newer if each[0] >= written]
        if newer:
            name = max(newer)[1]
            line = f"Reader: the report is older than the last change ({name})"
            return [line], NO_PASS, "finished"
        line = f"Reader: pass ({shown})"
        names = {path.name.lower() for _, path in finish.changed}
        if names and not any(name in text.lower() for name in names):
            line += ", but the report names none of the changed files: what was read?"
        return [line], None, "finished"
    if opened := OPEN.fullmatch(last):
        return [f"Reader: open - {opened[1].strip()} ({shown})"], NO_PASS, "finished"
    if waiting := WAITING.fullmatch(last):
        why = finish.owed or "what the change does"
        line = (
            f"Reader: owed ({why}) by {waiting[1].strip()}, the review is not written yet "
            f"({shown})"
        )
        return [line], NO_PASS, "finished"
    return [f"Reader: no verdict in {shown}"], NO_PASS, "finished"


FAULTS = (".ai", "tmp", "faults")
SEARCHED = re.compile(r"Searched:(.*\S.*)")
POSTED = re.compile(r"Posted:(.*\S.*)")
READ_BY = re.compile(r"Read by:(.*\S.*)")
LIST_HEADS = ("Searched:", "Read by:", "Posted:")
FAULT_ROW = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+(.*\S)")
FIXED = re.compile(r"fixed `?[0-9a-f]{7,40}\b.*")
NO_FAULT = re.compile(r"no fault:([^|]*).*")
LEFT = re.compile(r'left: "([^"]*)" \((\d{4}-\d{2}-\d{2})\).*')
HOLD_LINE = re.compile(
    r"\s*(?:[-*+]\s+)?(\*\*|__)?Open faults:(?(1)\1)\s*hold\s*(?:[.,;(].*)?"
)


def ended(row: str) -> bool:
    """Whether a row of the list begins with one of the three endings, none of them the page's form
    left unfilled."""
    if FIXED.fullmatch(row):
        return True
    left = LEFT.fullmatch(row)
    if left is not None and not a_day(left[2]):
        return False
    said = left or NO_FAULT.fullmatch(row)
    return said is not None and bool(said[1].strip()) and not UNFILLED.fullmatch(said[1])


def faults_hold(folders: Sequence[Path]) -> bool:
    """Whether the `AGENTS.md` of one of `folders` holds the line `Open faults: hold` outside a
    fenced block. One that is there and cannot be read holds too: what it says is not known."""
    import review_weight  # the neighbour in this folder, which Python searches first

    for folder in folders:
        try:
            text = (folder / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            return True
        lines = review_weight.unfenced_lines(text.splitlines())
        if any(HOLD_LINE.fullmatch(line.replace("`", "")) for line in lines):
            return True
    return False


def faults_state(
    finish: Finished, listed_at: Path, shown: str, folders: Sequence[Path]
) -> tuple[list[str], str | None]:
    """The `Faults:` line of a finished task, below it the list's own line on who read each commit,
    and the reason for `no` that the first brings where the project lets an open fault hold
    (`faults_hold`)."""
    if not finish.checked:
        return [], None
    try:
        # a read of a pipe or a device can wait for ever
        text = "" if is_no_file(listed_at) else listed_at.read_text("utf-8-sig", "replace")
    except OSError:
        text = ""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    searched = SEARCHED.fullmatch(lines[0]) if lines else None
    # what this reader does not know, such as a table, can hold a fault: it is never "none open"
    known = all(
        line.startswith(LIST_HEADS) or FAULT_ROW.fullmatch(line) for line in lines
    )
    if searched is None or UNFILLED.fullmatch(searched[1]) or not known:
        line = (
            f"Faults: no list at {shown}: its first line is `Searched: <the texts read for faults>`, "
            "then `Read by: <each commit, with who read it>`, then one line `- ...` for each fault, "
            "with no table, heading or other line (references/open-faults.md)"
        )
        return [line], "no list of open faults" if faults_hold(folders) else None
    readers = [
        one_line(line)
        for line in lines
        if (said := READ_BY.fullmatch(line)) and not UNFILLED.fullmatch(said[1])
    ] or [
        "Read by: not on the list: each commit that will be merged, with who read it "
        "(references/open-faults.md)"
    ]
    rows = [row[1] for line in lines if (row := FAULT_ROW.fullmatch(line))]
    still = [row for row in rows if not ended(row)]
    if not still:
        line = f"Faults: none open, {len(rows)} ended"
        aside = sum(NO_FAULT.fullmatch(row) is not None for row in rows)
        if aside:  # by the author's own word: the person sees that there are such rows
            line += f", {aside} of them set aside as no fault"
        return [line, *readers], None
    # what the user meets; a row that begins with another word is shown whole: that word is wrong
    first = still[0]
    if first.startswith(("open ", "open|", "open:")):
        first = first[4:].strip(" |:-").split("|")[0].strip() or first
    line = f"Faults: {len(still)} open: {one_line(first)}"
    if not any(
        (posted := POSTED.fullmatch(line)) and not UNFILLED.fullmatch(posted[1])
        for line in lines
    ):
        line += " (no `Posted:` line: only this computer has the list)"
    many = "s" if len(still) > 1 else ""
    held = f"{len(still)} open fault{many}" if faults_hold(folders) else None
    return [line, *readers], held


def check_state(finish: Finished, slug: str) -> tuple[list[str], list[str]]:
    """The `Checks:` lines of a finished task, those of each measured repository (`gate_run.lines_of`),
    and the note for the last line when a recorded check failed on the files as they are or has no
    result. What cannot be read is said and is no reason to lose the closing line."""
    if not finish.checked:
        return [], []
    import gate_run  # the neighbour in this folder, which Python searches first

    lines: list[str] = []
    red = False
    for folder, changed, paths, shown_as in finish.places:

        def of_the_task(
            path: str, changed: list[str] = changed, paths: list[str] = paths
        ) -> bool:
            return path in changed or any(names_path(path, each) for each in paths)

        try:
            found, bad = gate_run.lines_of(
                folder, checks_place(folder, slug), changed or paths, of_the_task
            )
        except Exception as exc:  # whatever a record holds, the closing line stays
            found, bad = [f"could not be read: {exc or type(exc).__name__}"], False
        name = f"Checks ({shown_as.rstrip('/')})" if shown_as else "Checks"
        lines += [one_line(f"{name}: {line}") for line in found]
        red = red or bad
    return lines, ["a recorded check failed or has no result"] if red else []


def stop_run(signum: int, frame: FrameType | None) -> None:
    """Ends the run at a signal as an exception does, so that `git` ends what it started: in a session
    of its own, no signal to this script's process group reaches it. While git starts, the signal is
    kept (`Starting`). Ctrl-C raises what Python raises for it. At any other signal these three are
    ignored from here on, because a second one, as GNU `timeout` sends, could cut the end short."""
    del frame
    if STARTING.now:
        STARTING.kept.append(signum)
        return
    if signum == signal.SIGINT:
        raise KeyboardInterrupt
    for each in (signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
        signal.signal(each, signal.SIG_IGN)
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    if sys.platform != "win32":
        plain = (signal.SIG_DFL, signal.default_int_handler)
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            if signal.getsignal(number) in plain:  # `nohup` has SIGHUP ignored
                signal.signal(number, stop_run)
    sys.exit(main())
