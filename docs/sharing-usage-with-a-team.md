# Sharing usage with a team

The kit counts its own use in a ledger on each member's machine, `.ai/usage/ledger.jsonl`, which git
never tracks. A team can also keep every member's records in one git repository, its **team
repository**, so that the usage table of the session retrospective shows the whole team. This page
is for the team lead who sets that up: what to tell the members first, the line that switches it on,
the CI job that checks every change to the shared records, the host settings that protect the job,
and how to stop.

Sharing is off until a team switches it on. Nothing on this page changes a project that does not.

## Before you switch it on

**The team repository must be private.** Every member's records go there, and everyone who can read
the repository can read them.

**Tell the members first.** Before you commit `share = true`, tell every member:

- What a team file holds. Each line is a copy of a line of their own ledger: one record per session
  and task (the session's id, the task's slug, its day and time, the kit and Claude Code versions,
  and counts of skills and commands, tools, shell programs, Workflow kinds and tokens), and
  one record per learnings entry (its key, its task's slug, its date and the kit ids it names). No
  message text, no user name, and no path but a skill script's own `<skill>/<file>.py`. The names of
  the project's own skills and commands are kept as they are, those that name a person or a client
  too, and so is a script of a project's own skill as `<skill>/<file>.py`.
  A tool's name holds the name of its MCP server, which can name a client. But a program's name can
  be a password, when somebody typed one where a command stands in a form the masking does not know,
  such as alone on a line of its own. So before each commit of a team file, not only the first, the
  member who commits it looks over the names under `programs` in it: each share now takes sessions
  that nobody closed or read. Where one is a password, change that password; in your ledger change
  the word in its line, to `removed` for example, and keep the line; and delete the team file before
  it is committed, so that the next share writes it again from your ledger. Never delete the ledger
  line: the counter takes a session with no record for one not yet counted, writes the line back at
  the next start, and the next share sends it to the team. A session that goes on after the change, or
  that a hand-off, a close or a sweep records again, is counted anew, its line with the word again, so
  look once more after it. One already shared goes as
  [Removing records](#removing-records) says.
- Which sessions: in Claude Code every session in the team's folders, closed or not, because Core
  [counts each one by itself](../plugins/core/README.md#the-session-counter) after it ended. A team
  that shared before this release tells its members again. A member can switch that off for
  themselves with `collect = false` in `.ai/kit-usage.toml` in their own copy of the main folder, or of
  the team project where the team has services, left uncommitted. A line in a worktree or in a service
  is not read, and they make no `.ai/` there for it. What they hand off or sweep is still recorded and
  shared, and so is the close of a task with a spec or a hand-off; the close of a smaller task records
  nothing there.
- Who can read it: everyone with access to the team repository, and its git host. The commit that
  adds a file names its author, so the file's records are tied to the member who committed it.
- What the first share takes: each member's records of this month and the month before. Older
  records stay on their machine.
- That the switch is the team's, not each member's: every member's runs in the team's folders share.
- How a record is removed: see [Removing records](#removing-records).

## Switch it on

**1. Choose the team repository.** For a team that works in one repository, it is that repository.
For a team workspace (kit-setup's workspace mode), it is the team map's tracked location: the
workspace folder when it is a git repository, else the specs repository inside it. The team folder
is always `.ai/team-usage/` at the top of the team repository. [Where the records come
from](#where-the-records-come-from) has the details and the limits.

**2. Track the team folder and ignore the ledger.** Git must track `.ai/team-usage/` in the team
repository, or the share writes nothing, and it must ignore `.ai/usage/`, or the ledger records
nothing there. The kit's scaffold ignores `.ai/usage/` with a self-ignoring `.ai/usage/.gitignore`
it places in that folder; a scaffold from an earlier kit release did not place it. The `.gitignore`
kit-setup gives a workspace folder re-includes `.ai/` and does not ignore `.ai/usage/` itself, and
its `/*/` line also hides `.github/`, where the CI job lives. Add `!/.github/` after its `!/.ai/`
line, and `/.ai/usage/` too in a folder that has no `.ai/usage/.gitignore`:

```text
/*/
!/.specs/
!/.ai/
!/.github/
/.ai/usage/
```

In a team workspace this holds before sharing is on, too. A session in a service the team map lists
that has no `.ai/` folder of its own records its usage in the team project's ledger (see [Where the
records come from](#where-the-records-come-from)), so until git ignores `.ai/usage/` in the team
project, those sessions record nothing: each run prints `usage not recorded:` with the team
project's folder and the fix, its `.ai/usage/.gitignore`.

A team repository of any other layout needs `/.ai/usage/` too, if neither its `.gitignore` nor an
`.ai/usage/.gitignore` ignores that folder yet. So does every other repository whose sessions count
in its own ledger, a service set up with its own `.ai/` folder among them: its ledger records
nothing until git ignores it, and a run of the kit's scaffold there places the folder's own file.
To check a repository, run this in its top folder. It prints one line, for the ledger, and nothing
for the team file:

```bash
git check-ignore -v .ai/usage/ledger.jsonl .ai/team-usage/2026-01/x.jsonl
```

**3. Add the CI job and protect it**, as [The CI job](#the-ci-job) and [Protect the
job](#protect-the-job) say, before any member's records arrive.

**4. Switch it on** with one line in the team repository's `.ai/kit-usage.toml`, merged like any
other change:

```toml
share = true
```

Only the boolean `true` switches it on. `false` and no `share` at all share nothing, and a value
that is no boolean shares nothing and makes each run print a line that says so. The file may also
hold the `mandated` list of the usage table; without one, the table uses the kit's default list.

From then on, every member's hand-offs, task closes, lessons runs and sweeps in the team's folders
share.

## Where the records come from

A run that shares (`usage append` at a hand-off or a task's close, `usage lessons`, `usage sweep`)
looks for one team repository from the folder it runs in:

| A session runs in | Its records go to |
|---|---|
| the team repository itself: a team's one repository, or a workspace folder that is a git repository | that repository |
| a workspace folder that is no git repository (the specs layout) | the specs repository, the team map's tracked location |
| a service repository directly inside the workspace folder, in either layout | the team map's tracked location, when the map lists that service |

**A session in a service.** `usage append` and `usage lessons` record in the session's kit project,
`learnings-file` picks the lessons file there and `lint learnings` checks that store: the
nearest folder holding an `.ai/` folder of its own from the folder they are given up to the top of
its repository. An `.ai/` whose every entry is `tmp`, `handoffs`, `retrospectives` or `tasks`
(a `.DS_Store` aside) holds only working files, such as the scratch folder a kit script makes, and
is not one of its own: it is passed over. An empty one, one that cannot be listed and one with any
other entry, `usage` or a lessons folder among them, count. To keep a listed service's lessons and
usage in it, make the folder `.ai/learnings/` there, and in each linked worktree of it, since git
does not carry an empty folder; when `learnings-file` passes a folder over, it says so on a
`passed over:` line that names the folder to make. A service the team map lists that has no `.ai/`
folder of its own has none, so its kit project
is the team project, the team map's tracked location; the same holds for a linked worktree of
that service, unless the service is a bare repository, a submodule or one whose git folder lies
elsewhere: such a worktree keeps its own usage records, and from its first record on, which gives it
an `.ai/`, its lessons too; before that they go to the nearest folder above it that holds `.ai/`, as
in the parent layout. There are two exceptions, whose kit project is the team project: a worktree
that is itself the folder the map lists (`orders.git` with its worktree at `orders`), and a worktree
of a bare repository kept as that folder's `.git` (`orders/.git`). One more does not keep its own
records: where a repository that is not bare keeps its git folder elsewhere under the name `.git`, a
worktree that holds no `.ai/`, below a folder that holds one, records its usage in the folder that
holds that `.git`, and its lessons stay with the folder above.
Every team map that counts for the folder
holding the service is read: the folder's own map, and the map of each repository in it whose
services sit in that folder, as in the specs layout. So two team repositories side by side each serve the services they list, and
the map of a team folder whose services sit inside it (the parent layout, a monorepo) does not
count from beside it. Such a session's usage goes to the team project's ledger and its lessons
to the team project's `.ai/learnings/`, the run shares from there, and nothing is written in the
service. A service set up with its own `.ai/` folder keeps its own ledger and lessons, and
shares as the table says. A repository that no team map lists records its sessions in its own
ledger, also when a team folder above it is its kit project. A linked worktree of it that holds
no `.ai/`, below a folder that does (the repository itself or a team folder), records in the
repository's main folder, so the records outlive the worktree. A worktree with an `.ai/` of its own,
as where git tracks that folder, keeps its records, and they go when the worktree is removed; Core's
session counter records its sessions in the main folder all the same.

`learnings-file` and `lint learnings` stop with exit 2, naming what stopped them, and the `usage`
runs print `usage not recorded:` naming it and exit 0, writing nothing, when:

- two team maps that count for the folder holding the service both list it;
- the kit refuses such a map (a broken marker, a malformed table). A map the kit refuses is still
  read row by row for its service names, to tell whether it counts for that folder;
- a folder beside the service, its `.ai/` or its team map cannot be read, or the kit refuses a team
  map there whose service names cannot be read either (its bytes are not UTF-8, or it has no
  `Service` column), and the folder holding the service shows a team: it holds `.ai/`, a readable
  team map that counts for it, or a `CLAUDE.md` with the kit's team block.

In a folder that shows no team, a folder you cannot read stops nothing, and a folder whose name
starts with `.` (such as a desktop's trash) is never looked at.

Keep `share = true` in one of them. When two of them hold it for the folder a run works in, the run
shares nothing and prints a line that names them:

```text
usage share: nothing shared: the folders . and .. each opt in for this one; keep share = true in only one of them
```

A sweep also reads the repositories directly inside its folder. When two places hold it for one of
those, the line names that folder, whose records are held back, and the sweep's other folders still
share:

```text
usage share: nothing shared from orders: the folders orders and . each opt in for it; keep share = true in only one of them
```

These share nothing, and print nothing:

- A repository nested deeper than directly inside the workspace folder. A task closed there can also
  read `Safe to close: yes` while a team file waits uncommitted, because its close line does not look
  that far up. One kind without an `.ai/` folder of its own does share, since its kit project is the
  team project: a linked worktree of a service the team map lists, wherever the worktree sits, with
  the exceptions that "A session in a service", above, names.
- In the specs layout, the workspace folder itself when no service is cloned beside the specs
  repository: a member who cloned only the specs repository shares nothing from there.
- The folder that holds a team workspace kept inside it, such as a personal code folder, and a
  repository there named like one of the workspace's services. In the parent layout this holds once
  at least one service is cloned inside the workspace folder.
- A repository the team map does not list: a personal one in the workspace folder, or a service not
  indexed yet. Its sessions stay in its own ledger. Its lessons do not: in the parent layout, those
  of one with no `.ai/` folder at all go to the team project's `.ai/learnings/`, so give a
  personal repository its own `.ai/learnings/` folder to keep them out of the team's files. With
  only working files in its `.ai/`, it keeps its lessons too, but meets the stops listed above as
  one with no `.ai/` does: where the folder holding it shows a team, which an `.ai/` there does with
  no team map at all, a folder beside it or a team map there that cannot be read stops
  `learnings-file`, `lint learnings` and `session-retrospective`'s extractor with exit 2, turns its
  close line to `Safe to close: no - kit project unknown`, and leaves the `usage` runs recording
  nothing. Its own `.ai/learnings/` folder ends that as well.
- Every folder but the team repository itself while the team map is still kept in `AGENTS.md` (the
  old layout), until `service-index --write` moves the map into `.ai/team-map.md`.

Where the usage table reads such a folder, its line of this machine's records that no team folder
holds counts what stayed behind.

## Committing the files

A run that shares prints one line per team repository after its own lines, naming the repository
relative to the folder the run records in, its kit project (`.` for that folder itself, `..` for the
one above it; a session in a listed service with no `.ai/` of its own records in the team project,
so its line names `.`):

```text
usage share: <folder>: wrote <N> record(s) to .ai/team-usage/<YYYY-MM>/<file>.jsonl, to be committed there
```

Commit that file in the team repository through a pull request, like any other change. Until it is
committed, a task's close line in the team's folders reads no and names it:

```text
Safe to close: no - <N> uncommitted team usage file(s) in <folder>: <file>; <notes>
```

A file left uncommitted never reaches the team, and the next share takes its records as already
there.

The line reads `nothing new` when the team folder holds every record already, and `not shared:` with
the reason and the number of records that wait for the next run when the share could not write: for
example `git ignores the new file; let it track .ai/team-usage/ there`. A share that fails changes
nothing else: the run's own lines, its exit code and the member's ledger are what they would be
without it, and the next run writes what it left.

Each file is named for the share's time in UTC, the kind of run (`handoff`, `close`, `sweep` or
`lessons`) and a random suffix, `<YYYYMMDD>T<HHMMSS>Z-<event>-<8 hex>.jsonl`, in the folder of its
month. A share that writes always makes a new file, so two members' pull requests never touch one
file, and the kit never edits, renames or deletes a team file.

The share looks at the records of this month and the month before, by the UTC time each was written.
A member whose runs have not shared for longer than that keeps the older records on their machine.

## The CI job

The job runs `usage check` on every pull request and on every push to the default branch. The check
reads git only: it compares the team folder at the merge base of the change and its base with the
team folder after the change, writes nothing, and its exit code is its verdict. Put this file in the
team repository as `.github/workflows/team-usage.yml`:

```yaml
name: Team usage

on:
  pull_request:
  push:
    branches: [main] # the team repository's default branch

permissions:
  contents: read

jobs:
  usage-check:
    name: usage-check
    runs-on: ubuntu-latest
    steps:
      - name: Check out the team repository with its full history
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          path: team
          fetch-depth: 0
          persist-credentials: false

      - name: Check out the kit at the pinned commit
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          repository: lemmi-ukraine/lemmi-ai-kit
          ref: <the kit commit every member installs, 40 hex digits>
          path: kit
          persist-credentials: false

      - name: Set up Python
        uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: "3.11"

      - name: Fail when a push rewrote the branch
        if: github.event_name == 'push'
        working-directory: team
        env:
          CREATED: ${{ github.event.created }}
          BEFORE: ${{ github.event.before }}
          AFTER: ${{ github.event.after }}
        run: |
          if [ "$CREATED" = true ]; then
            echo "This push created the branch: there is no commit before it to compare."
          elif git merge-base --is-ancestor "$BEFORE" "$AFTER"; then
            echo "The commit before the push is an ancestor of the one after it."
          else
            echo "::error::The commit before the push ($BEFORE) is not an ancestor of the one after it ($AFTER): the branch was rewritten."
            exit 1
          fi

      - name: Check the change to the team's usage records
        working-directory: kit/plugins/core/src
        env:
          CREATED: ${{ github.event.created }}
          BEFORE: ${{ github.event.before }}
        run: |
          if [ "$GITHUB_EVENT_NAME" = pull_request ]; then
            base="origin/$GITHUB_BASE_REF"
          elif [ "$CREATED" = true ]; then
            echo "This push created the branch: there is no commit before it to compare."
            exit 0
          else
            base="$BEFORE"
          fi
          python -B -m lemmi_ai_kit usage check --project "$GITHUB_WORKSPACE/team" --base "$base"
```

What each part does, and what to keep:

- **Triggers.** `pull_request` runs the job on every pull request, against the branch it targets.
  Never use `pull_request_target`, which runs a pull request's workflow with the team repository's
  own token and secrets. `push` runs the job on every push to the default branch: if that branch is
  not `main`, write its name in `branches`.
- **Permissions.** `contents: read` and nothing more: the job only reads. GitHub sets every
  permission the block does not list to none.
- **Pinned actions.** Each `uses:` names a commit, 40 hex digits, with its release in a comment,
  because a tag can be moved and a commit cannot. To move to a newer release, look its commit up
  first. When `git ls-remote` prints two lines, the one ending `^{}` is the commit:

  ```bash
  git ls-remote https://github.com/actions/checkout refs/tags/v7.0.1 'refs/tags/v7.0.1^{}'
  ```

- **Full history.** `fetch-depth: 0` fetches every branch with its history: the check needs the
  merge base of the change and its base, and the commit that added each file.
- **The kit, pinned.** The second checkout clones the public kit repository at one commit, the
  `ref`; [The kit pin](#the-kit-pin) says which. The check runs from the clone's `plugins/core/src`
  folder, where `python -m lemmi_ai_kit` finds the kit's command line with nothing installed, since
  it needs only Python's standard library; `-B` keeps Python from writing bytecode into the clone.
- **Python 3.11 or newer**, which the kit needs.
- **The base.** A pull request is checked against the branch it targets, a push against the commit
  before it. A push that created the branch has nothing before it: both steps say so and pass.
- **The verdict.** The step's exit code is the check's: 0 passes, and 1 (a finding) or 2 (could not
  measure) fails the job, from the first run. Never add `|| true` or `continue-on-error`, and never
  point `--base` at `HEAD` or at the change's own branch or commit: each one switches the check off.
- **The push step.** On a push, the step before the check fails when the commit before the push is
  not an ancestor of the one after it: the default branch was rewritten, as a force-push does. The
  check alone never names that. It passes such a push when the merge base moved, and it cannot
  measure one whose old commit is gone.

A pull request from a fork of the private team repository runs the job only when the repository's
Actions settings let workflows run from fork pull requests. The job needs no write token and no
secret, so leave the settings that send them off.

To see the check's verdict before you push, run it from a clone of the kit at the pin, in its
`plugins/core/src` folder, with the team repository's absolute top folder and the branch your pull
request will target:

```bash
uv run --no-project python -B -m lemmi_ai_kit usage check --project "<absolute team repository root>" --base origin/main
```

## The kit pin

The job runs the check from a clone of the kit at one commit, not from what the members install. Keep
that commit at the kit every member installs, and move it in the same change that updates their
installs: a newer kit can write records that an older pinned check refuses, so a member who updates
before the pin moves can turn the job red.

Installs and updates take the kit's published `main` (see [How do skills get
updated?](faq.md#how-do-skills-get-updated)). When the team updates the kit, read the commit an
update takes now, write it as the `ref` of the kit checkout in a pull request of the team repository,
and have every member update once it is merged:

```bash
git ls-remote https://github.com/lemmi-ukraine/lemmi-ai-kit refs/heads/main
```

If the team [pins a numbered release](adoption-guide.md#stay-on-a-numbered-release) instead, set
`ref` to the commit of that release's tag, and move it in the same change that moves the pin. Read it
with the tag's name, such as `1.5.0`, in place of `<tag>`:

```bash
git ls-remote --exit-code https://github.com/lemmi-ukraine/lemmi-ai-kit 'refs/tags/<tag>' 'refs/tags/<tag>^{}'
```

When two lines print, the tag is annotated: take the commit on the `^{}` line. When one line prints,
take that one. When the tag does not exist, nothing prints and the command exits 2; without
`--exit-code` it would exit 0.

A member reads the Core version installed as [the README's Install section](../README.md#install)
says. It should be the `version` in `plugins/core/.claude-plugin/plugin.json` at the pinned commit.

## Protect the job

The job's workflow file is part of every change it judges: GitHub runs a pull request's workflow from
the merge of that pull request, so the job runs as the pull request leaves it, and so does the push
that merges it. A change to the file, such as a step dropped, `|| true` added or `--base` pointed at
`HEAD` or at the change's own branch, switches the check off and passes its own job. Protect the file
in one of two ways:

- **Code owners.** Give `.github/` to named owners in `.github/CODEOWNERS`, a file that then owns
  itself too, and require a code owner's review on the default branch (on GitHub, the branch
  protection setting "Require review from Code Owners"). Give them the `.gitattributes` and
  `.gitignore` files at the top of the team repository and in its `.ai` folder as well: the check
  does not judge them, and they decide how git treats the team files ([What the check cannot
  do](#what-the-check-cannot-do)). A change to the job or to those files then waits for a named
  person's approval. Code owners need write access to the repository.

  ```text
  /.github/ @<a code owner's user name>
  /.gitattributes @<a code owner's user name>
  /.gitignore @<a code owner's user name>
  /.ai/.gitattributes @<a code owner's user name>
  /.ai/.gitignore @<a code owner's user name>
  ```

- **A required workflow** that no pull request of the team repository can edit, where your host
  offers one: on GitHub, a ruleset of the organization that requires a workflow kept in another
  repository to pass before merging (GitHub's documentation of rulesets, read 2026-12-14).

## Branch protection

Branch protection is a setting of the git host, not of the kit. On the default branch:

- **No force-push and no deletion.** A protected branch on GitHub blocks both by default.
- **The check required** before a merge: the job's check, named `usage-check` by the job's `name`.
  The job blocks a bad change from its first run, so require it from the start. **Name the app that may
  report it, GitHub Actions,** and not any source: everybody and every app with write access can report a
  check of that name. With an app named, "If the status is set by any other person or integration, merging
  won't be allowed" ([GitHub's page on rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets), read 2027-01-01; not
  tried here). GitHub offers an app only once it has reported a check lately and the check is required already
  (same page): let the job run once, require the check and save, then name the app. And give no other job of the repository the name `usage-check`: GitHub warns that one job name in
  several workflows can block a pull request.
- **Pull requests required**, if the team wants every change to pass the check before it lands. That
  is the team's call: without it, the job's run on a push is a signal after the fact.
- **Code-owner review**, as [Protect the job](#protect-the-job) says.

These need a host plan that offers them for a private repository. On GitHub, protected branches and
code owners in private repositories come with the paid plans: GitHub Pro and GitHub Team list both,
and GitHub Free does not (GitHub's plans page, read 2026-12-14). A team without them keeps the job,
which still runs on every pull request and every push and shows its result. But no setting then
stops a merge over a failed check, a force-push of the default branch, or a pull request that edits
the job, and while the job's file stands, its push step is the only sign of a rewritten default
branch.

On GitHub a repository admin can merge over a failed required check unless the rule's "Do not allow
bypassing the above settings" is on. Name the admins who may do it: [a rule 3
conflict](#what-a-finding-means) and [a removal](#removing-records) each need one such merge.

## What the check catches

Every path under `.ai/team-usage/` that the change touches, that path itself, and every path under
a spelling of it that differs only in letter case, against three rules:

1. **Only additions.** Every change is an added regular file. No team file is changed, deleted or
   renamed (seen as a deletion and an addition), nothing is added as or turned into a link, a
   submodule or an executable file, and nothing takes the folder's place. Nothing is added, changed
   or deleted under a spelling of the folder that differs only in letter case, such as
   `.ai/Team-Usage/` or `.AI/team-usage/`, and nothing in it is read as a team file: git keeps such
   a folder apart, but on a file system that ignores case, as macOS's and Windows' do by default, a
   member's clone reads it as the team folder, and `git add` records the member's new team files in
   it.
2. **Only team files of records.** An added file has a team file's name in the folder of the month
   its time names. It is not empty and has no byte-order mark, and every line ends with a line feed
   and is a record the ledger accepts. A share's temporary file is a finding, and so is any other
   file.
3. **Dates and identity.** A record's `at` names a real time no later than its file's time, and a
   session record's `date` names a real day no later than the UTC day of its `at`. A file's time is
   at most an hour after the commit that added it, and that commit at most an hour after the check's
   own clock. No added session record shares its identity (its session, task slug, event and `at`)
   with a different record in the team folder.

It prints one line per finding, then a summary of the regular files the change adds under
`.ai/team-usage/`, the records read in them and the findings, and no line holds a record's text:

```text
usage check: rule <n>: .ai/team-usage/<YYYY-MM>/<file>.jsonl, line <n>: <what broke>
usage check: <N> file(s) added, <N> record(s) read, <N> finding(s)
```

It exits 0 with no finding, also when the change touches no team file; 1 with a finding; and 2 when
it could not measure, printing `usage check: could not measure: <reason>`: git missing, failing or
slower than its limit, a `--base` the repository does not hold, no merge base, an object it cannot
read.

## What a finding means

- **A rule 1 or rule 2 finding** means the change edits, deletes or renames a team file, adds a
  file that is not one a share wrote, or touches a folder whose name differs from `.ai/team-usage`
  only in letter case. Take it out of the branch: restore the team file as it was committed, or drop
  the stray file. A file named `.<name>.jsonl.tmp` is a share's temporary file, committed by mistake.
- **A rule 3 finding on a date** means a record or a file names a time that cannot be right: a clock
  far off, or an edited file. Find out which, and delete the file from the branch and from the
  member's checkout. Their next share writes those records again from their ledger, if they are of
  this month or the month before.
- **A rule 3 finding on an identity**, between an added file and a file the default branch already
  holds, means that a team file was changed before its first commit, so it differs from its writer's
  own copy, and the added record is the writer's original. Deleting the new file only brings it back,
  because the writer's next share writes it again. One merge of that pull request over the check ends
  it: a named admin merges it, with the reason in the merge message. Both copies are then on the
  default branch, the check prints their conflict as a note, never a finding, and the usage table
  leaves the conflicting team copies out and counts them on its team line. The job's run on the push
  of that merge fails too, once, for the same finding.
- **Could not measure (exit 2).** Read the reason. On a push, `--base names no commit the repository
  holds` means the commit before the push is gone from the history: the branch was rewritten, as the
  push step says. On a pull request, check that the job still fetches the full history.

## Removing records

The check refuses every deletion, so a record the team must remove (a member who leaves, a retention
limit the team sets; the kit keeps none of its own) goes the same way: a pull request that deletes
its files, merged over the check by a named admin with the reason in the merge message. The job's
run on the push of that merge fails too, once, for the deletions.

A removal holds only for records no share looks at any more: records older than the month before
the current one, or records of a member who no longer runs in the team's folders. For any other
record, the writer's next share finds it missing and writes it back.

## A leftover temporary file

The share writes each file under a temporary name, `.<name>.jsonl.tmp`, then links it to its own
name. A crash can leave the temporary file behind. A later share removes one older than an hour from
the folders of this month and the month before; one in an older month folder stays until you delete
it by hand. Until then, the close line names it among the uncommitted team usage files, and the
check refuses it if anyone commits it.

## What the check cannot do

The check makes a change to past records, and a record no kit would write, visible. It does not
prevent either. It cannot see numbers that a member's own machine counted wrongly, or that were
edited before their first commit: only a trusted collector could, and the kit has none. Nor does it
guard its own job: a change to the job's workflow file shows in the pull request that carries it, and
with code-owner review a named person must approve it, but no check refuses it.

The check judges only the paths [What the check catches](#what-the-check-catches) names, so it does
not judge `.gitattributes` or `.gitignore`, at the top of the team repository or in its `.ai`
folder, though they decide how git treats the team files. A change to either passes the check and can stop or hide sharing. An
attribute set on the team files, such as a filter or an encoding, changes how git checks them out
and adds them: with `working-tree-encoding=UTF-16LE`, for example, a new clone's usage table reads
every team line as malformed, and git can refuse to add the file a share writes. An ignore line for
`.ai/team-usage/` makes every share write nothing and say that git ignores the new file. Give these
files to the job's code owners, as [Protect the job](#protect-the-job) shows. On a file system that ignores
letter case, git also obeys these files under another case, at least in part (a `.GITIGNORE`, for example), which those
code owners lines do not name: read a pull request that adds one as you would a change to the files above.

What removes the motive is the data's shape: no record names a person, and the usage table ranks
nothing.

## Stop sharing

Remove `share = true` from `.ai/kit-usage.toml`, or set it to `false`. From then on the runs share
nothing. The files already committed stay as plain JSONL lines, no member's ledger changes, and the
job can stay: it still judges every change to the team folder. A file a run wrote before the switch
went off is still named by the close line until it is committed or deleted.

To stop the automatic counting as well, write `collect = false` in the same file of the project whose
ledger it is. A hand-off, a close and a sweep still record there.

When the team moves its kit pin to a release that has no `usage check`, remove the job and
`share = true` in the same change. A job left in place exits 2, since the kit's command line then
knows no `check`, and fails.
