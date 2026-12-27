# Layer triggers — guards, counters and the target's delta

Each trigger is a command with an expected result, run at every dispatch round; one that fires
re-opens the topology that day.

## A declared-file guard exempts the checklist's logs

A trigger that fires when a layer changes a path outside the files its row declares must exempt the
tracked logs the project's completion checklist appends to (the learnings store, the AI changelog),
as a stage of its own, or it fires on every compliant branch. The store's `README.md` is not a log,
so the stage keeps it a stray path:

```bash
git -c core.quotePath=false diff --name-only --no-renames <base>...<layer> | grep -vE '<declared files regex>' | awk '!/^\.ai\/(learnings\.md|learnings\/[^\/]+\.md|ai-changelog\.md)$/ || /^\.ai\/learnings\/README\.md$/'
```

Fires when the output is non-empty. A correction to one layer's guard is a topology revision: grep
every other layer's guard and the table's rows for the old pattern in the same edit.

Before a layer that rewords a message is approved, search for the old message as the `post-task-review`
skill's `references/rule-text-review.md` says in its section "Searching for the old wording" (Core pack, in a release that carries it),
and declare each hit's file, or name it as left out: a review found two paraphrases outside the declared set, so that layer could not fix them.

## The class counters have an accepted mixed reading

Step 6's sample counts `.ai/` as DOCS and `tests/` as TOOLING, while Step 2 defines BACKEND as
production code and the tests that gate it, so a healthy BACKEND layer that carries its tests or
follows the checklist reads mixed. Record that reading in the layer's row and do not reopen the
plan; a count in a class the row does not accept still fires.

## A task conditional on the base's contents re-fires at every merge from the base

A task written "once the base has X, do Y" is not settled when its condition first reads false: a
merge from the base, a rebase or a cascade can make it true with the layer's own diff untouched, and
the layer then fails the base's tests. Write the condition as a command the cascade step runs:

```bash
git ls-tree -r --name-only <base-tip> -- <file>
```

Non-empty output means the condition now holds. An empty result still exits 0: read the output.

## The target's delta since the pin

A kickoff that pins the target by hash shows that the target moved, not what moved. At every
dispatch round, list what the target changed in each layer's paths, and read its change to the file
that holds the project's branch and testing rules (a replaced rule can invalidate a layer the delta
never touches). Fetch first; in a fork's clone, read the target on this page from the repository the pull
requests go to, as [layer mechanics](layer-mechanics.md) reads the trunk.

```bash
git diff --name-only -z --no-renames <base>...<layer> | xargs -0 -r git --literal-pathspecs diff --name-status <pin> origin/<target> --
git diff <pin> origin/<target> -- <rules file>
```

Output of the first command re-opens that layer (a `D` row first); a layer with no changed path prints
nothing. Run it from the repository's root and read its errors: from a subfolder it can miss a row or
print another file's, and with a base or layer git does not know it prints none, each time with exit 0.
Both commands compare endpoints, so a rebase of the target does not inflate them the way it inflates a
commit count.

When a pull request merges into the target, read the tests and rules it adds too
(`git diff --diff-filter=A --name-only --no-renames <pin> origin/<target> -- <tests>`): a
repository-wide test binds layers that share no path with it. One new census made three planned layers
edit its counts. When it binds a layer, add that test to the layer's declared files, log the change,
and derive again how many layers can be built in parallel.

Open pull requests are the other delta. List their files with
`gh pr list --limit 1000 --json number,changedFiles,files` and compare the length of `files` with
`changedFiles`: `gh pr diff` refuses a pull request above 20,000 changed lines, so a loop that hid its
errors skipped exactly the largest. List a pull request whose `files` is shorter, or holds a
`changeType` of `RENAMED` (its `path` is the new name only), or prints no `changeType` (`gh` before
2.88), with
`gh api --paginate repos/<owner>/<repo>/pulls/<n>/files --jq '.[] | .filename, .previous_filename // empty'`,
and count the answers
against the pull requests you asked about. On an Enterprise host add `--hostname <host>`, the host in
the link that `gh pr view <n> --json url` prints: `gh pr` takes its host from the remote, while `gh api`
without it goes to github.com when the user is signed in to both (gh 2.106.1). `--hostname` takes an ssh
alias literally: `gh auth status` then answers that you are not logged in, and `gh api` fails with
`error connecting to <alias>`. A `GH_TOKEN` is not sent to an Enterprise Server: that takes
`GH_ENTERPRISE_TOKEN`, with `GH_HOST`.

## A claim that the target did not move lists every path class

A hand-off's "main did not move under our paths" named the code folders and missed both plugin
manifests, so two re-plan triggers fired at the first check. The claim lists every path class the
work touches, manifests and cited prose included, and is backed by
`git diff --name-status <pin> origin/main -- <those paths>`; run the topology's triggers and the
`merge-tree` preview at the first dispatch round of a session, not only when the branch is forked.
