# The library's check in the pipeline

For Step 5 of [component-stories](../SKILL.md), when you write or change the job that runs the library's tests on a
pull request. It starts the same command in the same image as [the runner](runner.md).

## When it runs

The job is slow, so it runs only when something it depends on changed. A first, quick job compares the pull request
with its base over one list of paths:

- the parts, their examples and the catalogue's settings
- the shared styles, the design tokens, the fonts and the icons
- the package file and its lock file
- the job's own definition, its scripts and their self-tests

A path missing from this list lets a break through unseen. So whoever makes the library depend on a new place adds the
place to the list in the same change.

**Nothing on the list changed:** the check passes, and its log names the paths it compared and the two commits. That
line is needed because a job that was skipped is green as well, and nobody could tell the two apart
(`references/tests-by-area.md` in the `post-task-review` skill). Make the choice
inside the workflow and not in its trigger: on GitHub, for example, a required check whose whole workflow was filtered
out by path stays pending and blocks the merge.

## How it runs

| Rule | Because |
|---|---|
| It tests the pull request merged with its base | two changes that are each fine alone can break each other |
| After the base has moved, it runs again on a new merge | a repeated run may take the old merge commit once more |
| It stops at a time limit | a browser that hangs holds the machine for hours |
| A newer push cancels the run still going | its result is about code that nobody will merge |
| It writes no stored picture | a check that repairs what it compares cannot fail |
| A failed run keeps three pictures for a set number of days: the stored one, the new one and their difference | the reader decides from them whether the change was meant |

## Show that it chooses

Two trial changes: one that touches nothing on the list passes without starting a browser, and its log says so; one
that touches only the job's own definition runs the tests. A self-test reads the list and fails on an entry that
matches no file in the repository, because a folder that was renamed drops out of the list without a word.
