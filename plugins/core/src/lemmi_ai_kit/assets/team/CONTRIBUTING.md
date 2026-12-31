<!-- lemmi-ai-kit:contributing -->
# How to change something here

This repository holds what the team shares: tasks, docs, decisions and rules. Every change to them is one pull request, also a
small one, and another member reads and approves it before it is merged: the owner for somebody else's doc, the team lead for a rule,
the team map, the `.gitignore` or the kit's release, otherwise any other member. Ask that person when you open it. You need no tool of the kit for all this; the web page of the git host is enough.

On the web page:

1. Open the file. For a new task or doc open the folder it belongs in, on GitHub with *Add file* and *Create new file*, and copy the
   first lines from below. If a pull request for this change is open already, choose its branch first.
2. Choose to edit the file, on GitHub with the pencil. Before you save, compare your change with the tables below: a new status can
   need one more line.
3. Save it as a commit on a new branch, `task/<short-name>` or `doc/<name>`, never on the default branch, and open the pull request that
   the host offers next. In a pull request that is open already, save on its branch.

From a terminal, on a computer that has nothing yet but `git`:

1. Sign git in to the git host, once for each computer: a browser that is signed in does not do it. GitHub's own guide says: install
   its program `gh`, run `gh auth login`, choose HTTPS, and answer its question about git with yes. Git for Windows includes a
   sign-in of its own, so there you can try step 2 first. An address that begins with `git@` needs an ssh key instead.
   And tell git your name and mail address once: `git config --global user.name "<name>"` and
   `git config --global user.email "<address>"`.
2. Clone this repository. The setting lets git on Windows write long file names, and other systems ignore it:

   ```text
   git clone -c core.longpaths=true -- "<address of this repository>" "<folder>"
   ```

3. Clone each service that the change is about in the same way, each time with its own two values from `.ai/team-map.md`: the
   address from the column `Clone URL`, and as the folder the name from the column `Service`. Run it inside the folder of step 2
   when the `.gitignore` there has the line `/*/`, else in the folder that holds it. A service with `-` for its address came with
   step 2 if its folder is there; if it is not, ask the team lead for the address.
4. Make the change on a new branch, `task/<short-name>` or `doc/<name>`, commit it and push the branch. Then open this repository
   in the browser: it offers the pull request for the branch that you pushed.

With the kit, ask your agent: "start the refund task", "add a doc about how a payment runs".

## A task

One file for each task, `tasks/<PREFIX>-<short-name>.md`. `PREFIX` is one of those that `AGENTS.md` lists, `FEATURE` when none
fits; the short name has small letters, digits and hyphens. Before you change somebody else's task, ask its owner. The lines at
the top of the file say where the task stands. Its very first line is `---`: below a title or an empty line they are not read.

```text
---
status: in-progress
services: [api, web]
owner: octocat
depends-on: [refund-table, "the client's answer"]
pull-requests: [https://github.com/example/api/pull/12]
---
```

| Status | When | It also needs |
|---|---|---|
| `idea` | not decided yet | |
| `ready` | can begin; nobody has to own it yet | |
| `in-progress` | somebody works on it | `owner` |
| `blocked` | waits for something | `depends-on`: the short name of a task, or words in double quotes |
| `done`, `dropped` | over | `closed: 2026-12-31`, and for `done` the `owner` |

Every task names its `services`, as `.ai/team-map.md` spells them; work on this project itself has
`services: []`. `owner` is one login of the git host. `pull-requests` holds the addresses of the pull requests that do the work, in
any repository. `status` and `services` always stand there; another line may be left out when the table does not ask for it.

**Never edit `PROGRESS.md`.** It is built from these lines, and the next build overwrites what somebody wrote there.

## A doc

The docs home is the folder `docs/`, or the one that the line `docs-home` in `.ai/team-kit.toml` names.

First look whether a doc says it already, also under another name. What only one service sets and relies on belongs in that service,
except what a user goes through.

| What it is | Where |
|---|---|
| how something runs through several services | `flows/` in the docs home |
| what a user goes through | `journeys/` |
| terms, statuses, tables to look things up | `reference/` |
| a decision that others follow | `decisions/` |
| steps to follow, or something else | the docs home itself |

Three lines under the title, and a list of changes at the end:

```text
# How a payment runs

- Owner: octocat
- Version: 2026-12-24
- As of: api 1a2b3c4 src/orders, src/pay; web not checked

What the doc says.

## Changes

- 2026-12-24, octocat: first version, because three services share this flow
```

- `Version` is the day of the last change, and each change adds a line at the end of the list: the day, who, what and why.
- `As of` says which commit of which service the doc was compared with, and which folders it is about. Write `not checked` for a
  service you did not look at. Never write a commit that you did not read: when you change the wording and no fact, leave this
  line as it is. A doc about no code has only a day there.
- Ask the doc's owner to read your change.
- A decision has only a day in `As of`, and a fourth line, `- Status: accepted`. It is not rewritten: write a new one that names the
  old one, and in the old one change only that line, to `- Status: replaced by <file>`.

## A rule for all agents of the team

It is a line in `.ai/team-rules.md`. Change it by a pull request that the team lead reads. The lead's next set-up run copies it into
the text that every Claude Code session of the team loads. It holds for you after you have pulled; where the services lie beside this
repository and not in it, your agent then also renews the `CLAUDE.md` of the folder above, after your yes.

## A skill that only one team needs

- About one service: into `.claude/skills/<name>/` of that service.
- About several services that are all folders of this repository: into `.claude/skills/<name>/` here.
- Codex reads `.agents/skills/<name>/` instead. Where members use both, keep one real copy and a committed link in the other folder.
- About several services with repositories of their own: into a plugin that each member installs, because a session in such a service
  does not load the skills of this repository.

## What never goes in here

Passwords, keys, customer data; and logs, screenshots or recordings of real use, which can show any of them. What was pushed once
stays readable, also after a later commit deletes it: tell the lead at once, and have the password or key replaced.
