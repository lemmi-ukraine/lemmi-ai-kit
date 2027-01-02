# Adoption guide

How to put this kit into your own repository, keep your own conventions, and never fork.

This guide assumes you have installed nothing and that you have never used an
"agent skill" before. Every command is copy-pasteable from a clean checkout of
your own project. Where the kit has no good answer yet, this guide says so
instead of inventing one — those places are collected in
[What is not built yet](#what-is-not-built-yet-and-what-is-not-verified) at the end.

---

## Contents

1. [What the kit actually is](#1-what-the-kit-actually-is)
2. [You probably do not need to author a pack](#2-you-probably-do-not-need-to-author-a-pack)
3. [Install](#3-install)
4. [Set up a project](#4-set-up-a-project)
5. [The seam — where your conventions attach](#5-the-seam--where-your-conventions-attach)
6. [Four situations](#6-four-situations) — start here if you already have an `AGENTS.md`
7. [Staying up to date](#7-staying-up-to-date)
8. [Your project's own skills](#8-your-projects-own-skills-on-both-hosts), and
   [a plugin for the whole company](#a-plugin-for-the-whole-company)
9. [What is not built yet](#what-is-not-built-yet-and-what-is-not-verified)

---

## 1. What the kit actually is

### What a skill is

A **skill** is a markdown file of instructions that your AI coding agent loads
when it is relevant. It is not code, it does not run on its own, and it is not a
library your project depends on. `commit-message`, for example, is a document
that tells the agent how to read a diff and write a conventional commit message.

Skills come in three kinds, and the difference matters for what you will see:

| Kind | How it is used | Example |
|---|---|---|
| **User-invocable** | you type it as a slash command | `/lemmi-ai-kit-core:commit-message` |
| **Auto-loaded** | the agent pulls it in as background knowledge when the topic comes up; you never type its name | `python-conventions` |
| **Internal** | invoked by another skill in a pipeline; hidden from your `/` menu | `plan-critic` |

The table says how it works in Claude Code. In Codex, ask for the skill you want by its full name, an
auto-loaded one too: [how, and why](../README.md#in-codex-name-the-skill-you-want).

### What you get

The kit ships native plugins ("packs"). Install one, several, or all of
them with your host's plugin manager. How many skills you end up with depends
on that choice; ask your client for its installed inventory as
**Check that it worked** below shows.

| Pack | Plugin name | What is in it |
|---|---|---|
| Core | `lemmi-ai-kit-core` | Project setup, plan review, post-task review, learnings, commit messages and branch handling |
| Planning | `lemmi-ai-kit-planning` | `product-brief` and `spec-driven-dev`; requires Core |
| QA | `lemmi-ai-kit-qa` | `test-planner`, `requirements-review`, `test-case-review`, `release-readiness`, `component-stories` and `change-walk`; requires Core |
| Operations | `lemmi-ai-kit-operations` | `analyze-logs`, `flow-mapping` and `metric-validity-check`; requires Core |
| Team | `lemmi-ai-kit-team` | `team-progress` and `team-docs`; requires Core |
| Learning | `lemmi-ai-kit-learning` | Session retrospective, and saved lessons turned into rules; requires Core, and comes with it on Claude Code 2.1.331 or newer |
| Research | `lemmi-ai-kit-research` | Source planning, ownership and parallel research; stands alone |
| Orchestration | `lemmi-ai-kit-orchestration` | Delegation, initiative coordination and stacked-work review; requires Core |
| Skill Authoring | `lemmi-ai-kit-skill-authoring` | Create, research and review reusable skills; requires Core |
| Python | `lemmi-ai-kit-python` | `python-conventions`, `test-conventions` and `vertical-slice`; all auto-loaded, and the pack stands alone |
| Prior Art | `lemmi-ai-kit-prior-art` | Analyse an outside repository, agent harness or article against your kit or project and plan what to take; requires Core |

Core has no dependency on another family. Where a core skill needs language
conventions it refers to the installed convention by role. The manifest and
pack-boundary tests check which native plugin owns each skill. A pack that
requires Core names the oldest Core it works with in its Claude manifest; the
[README's table](../README.md#what-you-get) shows each. Install or
upgrade Core before a dependent pack on both hosts. Fresh Claude installation of
Orchestration or Skill Authoring was verified to install Core automatically on
2026-09-14, and of Prior Art on 2026-12-27; the others have not been through that
check. Update an existing Core to the version
the pack names first; Codex uses the explicit Core-first installation commands.

**A team that already keeps its own skills.** If your team starts with the kit
while it already has skills, rules, hooks or commands of its own, Prior Art can
compare them with the installed kit first:
`/lemmi-ai-kit-prior-art:prior-art-review --onboard` reads the project's agent
configuration (`--onboard user` reads your personal configuration instead, and
`--onboard both` reads the two). It leaves out every installed plugin folder
(each is a source of its own) and, in an instruction file kit-setup seeded, each
line outside its marked blocks that appears character for character in the
installed Core plugin's template; the marked blocks, which kit-setup filled in
from your project, and every other line are read as your own. It writes a plan
addressed to the team: which of your items a kit skill replaces, which to keep,
which to merge, which conflict with a kit rule, and which kit skills you do not
have yet. It changes nothing in your configuration and posts nothing; anything
it suggests for the kit itself is a proposal you may send. Start the session at
the repository's root: a session started below it stops, since the run reads and
guards that folder. This use has run end to end once, at the project scope, on
a snapshot of one consumer project's own skills and instruction files with no
settings file in it, so no team's hooks or settings have been read yet. That
run named the kit with `--target` (an export of it) and loaded the packs with
`--plugin-dir`, so the default target, the kit as installed, has not been read
in a real run; its gate decision is pending (see the Prior Art README's
[known limits](../plugins/prior-art/README.md#known-limits)).

### What the kit does not do

- It does not touch your source code.
- It adds no runtime dependency to your project — nothing to `pip install`, no
  entry in your lockfile.
- It does not require you to change how you build, test, or deploy.
- Its own code takes no outward action. It never creates a remote repository, pushes, grants
  access or clones. For a team, the kit writes the steps, and your agent runs each one only after
  you say yes to a table that names the action and its target. That holds for a pull request too, which your
  agent opens in the team project only, when you ask it to change a task or a shared doc. Merges, deploys, pull
  requests in the services and access to them stay with your team.

The only files that set-up ever puts in your repository are
[listed in section 4](#what-it-writes-and-who-owns-it), those of a team project too. The same list
says which of them you own and which the kit manages.

---

## 2. You probably do not need to author a pack

Read this before anything else, because it saves most readers the rest of the
document.

Most adopters want one thing: **their own conventions sitting alongside the
kit's, in their own repository, visible to nobody else.** That needs no pack, no
fork, and nothing published. It is a section in one file, and it is described in
[section 5](#5-the-seam--where-your-conventions-attach).

The test for when you need more:

> **One repository → write your rules into `### Project rules`.**
> **Several repositories of one team → write the shared rules into the
> [team project's](working-as-a-team.md#set-up-the-lead) `.ai/team-rules.md`.**
> **Several teams of one company → make a
> [plugin for the whole company](#a-plugin-for-the-whole-company).**
> **A language's conventions, for any project in that language → then think about a pack.**

Keep a team's rules short: the team block that carries them holds at most 40 lines and 4,000 bytes,
the kit's own lines included, and it is written for Claude Code (for Codex, see
[Working as a team](working-as-a-team.md#codex)).

That is the whole decision. A pack is a part of this kit, so authoring one earns its
cost only for conventions that are not your team's or your company's own.

Contributing a pack *back* to this repository so other companies get it is a
third, separate, entirely optional step. It **is** documented now: [CONTRIBUTING.md](../CONTRIBUTING.md)
for where a pack goes and what this repo does and does not check, and
[docs/authoring-a-pack.md](authoring-a-pack.md) for the mechanics.

---

## 3. Install

Skills are managed by the plugin and update with it. Nothing is copied into your
project by installing.

**Before you install.** Core needs uv 0.5.26 or newer (it fetches Python 3.11 if
none is installed), Git, and Claude Code or Codex. With an older uv, no hook of
Core runs; see the FAQ's
[A session starts with a hook error](faq.md#a-session-starts-with-a-hook-error-python-was-not-found-in-the-package-registry).

Three more things are needed only for some work:

- **The GitHub CLI (`gh`), signed in,** for Orchestration's pull request work (reviewing a pull request or
  resolving its comments, planning a stack, checking pull requests at an initiative's cleanup, seeing whether
  `origin` is a fork when a branch is reviewed); for publishing or sharing a team project on GitHub, unless the
  lead uses the web interface; and for Core's two team skills, which open the pull request for a changed task or
  team doc and compare the tasks with their pull requests. `pr-comment-resolver` and `pr-review-concise` need
  `gh` 2.48 or later.
- **Node.js with `npx`,** only for an API request collection kept with Bruno.
- **A network on first use,** for flow-mapping's C#, Go and TypeScript parsers (about 9 MB, through uv) and
  Bruno's command line tool (through npx). Each is fetched once.

### Two looks before you install

```sh
uv tool run --python "~=3.11" python -V
claude plugin marketplace list
```

1. **Will your `uv` do?** The first line starts Python the way Core's hooks do. It prints a version, such as
   `Python 3.12.13`, or `uv` is missing, too old or cannot fetch a Python
   ([which one](faq.md#i-see-a-message-or-nothing-happens-what-do-i-do)). Without it that shows later, or never.
2. **Is a marketplace named `lemmi` there already?** The second line lists them. In Codex it is
   `codex plugin marketplace list` (run once, with no marketplace added).
   - None: go on.
   - One whose source names `lemmi-ukraine/lemmi-ai-kit` or the folder of your own clone: it is the kit's. Go on, and
     leave out the line that adds it.
   - One from anywhere else, such as a copy that your company keeps: ask whoever added it. While it is there, Claude
     Code can refuse the kit's address (`Cannot add marketplace "lemmi": its source doesn't match …`), and the install
     lines then bring the other source's plugins, under the kit's names and with a message of success. The line with
     `./` below puts your clone in its place without asking.
   - To change over, run `claude plugin marketplace remove lemmi` outside your projects. It uninstalls every plugin that
     came from there ([what else it erases](#stay-on-a-numbered-release)).

   Tried on 2027-01-01 with Claude Code 2.1.358.

### Claude Code

From a clone of the kit repository:

```sh
claude plugin marketplace add ./
claude plugin install lemmi-ai-kit-core@lemmi
claude plugin install lemmi-ai-kit-planning@lemmi
claude plugin install lemmi-ai-kit-qa@lemmi
claude plugin install lemmi-ai-kit-operations@lemmi
claude plugin install lemmi-ai-kit-team@lemmi
claude plugin install lemmi-ai-kit-learning@lemmi
claude plugin install lemmi-ai-kit-research@lemmi
claude plugin install lemmi-ai-kit-orchestration@lemmi
claude plugin install lemmi-ai-kit-skill-authoring@lemmi
claude plugin install lemmi-ai-kit-python@lemmi
claude plugin install lemmi-ai-kit-prior-art@lemmi
```

The install lines show every choice; run only those you want. Research and
Python can be installed alone. Install Core when you want project setup or the
shared learnings workflow. Install or upgrade Core before a
pack that requires it, to the version in the [README's table](../README.md#what-you-get).
Their Claude manifests declare that minimum version; fresh Claude installs of
Orchestration or Skill Authoring automatically installed Core in the 2026-09-14
check, and one of Prior Art did on 2026-12-27; the others have not been through it. For an existing Core install, use `claude plugin update
lemmi-ai-kit-core@lemmi` with its original scope before installing the new packs.

### Codex

```sh
codex plugin marketplace add .
codex plugin add lemmi-ai-kit-core@lemmi
codex plugin add lemmi-ai-kit-planning@lemmi
codex plugin add lemmi-ai-kit-qa@lemmi
codex plugin add lemmi-ai-kit-operations@lemmi
codex plugin add lemmi-ai-kit-team@lemmi
codex plugin add lemmi-ai-kit-learning@lemmi
codex plugin add lemmi-ai-kit-research@lemmi
codex plugin add lemmi-ai-kit-orchestration@lemmi
codex plugin add lemmi-ai-kit-skill-authoring@lemmi
codex plugin add lemmi-ai-kit-python@lemmi
codex plugin add lemmi-ai-kit-prior-art@lemmi
```

Run only the install lines you want. For a pack that requires Core,
install or upgrade Core first; Codex does not automatically install dependencies. Research
and Python can be installed alone.

You can also add the marketplace and then install from Codex's plugin directory
UI by selecting the **Lemmi** marketplace.

### If the `owner/repo` shorthand does not resolve

Clone the repository and add it as a local marketplace:

```sh
git clone https://github.com/lemmi-ukraine/lemmi-ai-kit
cd lemmi-ai-kit
```

The Codex and Claude commands above add that clone. If you want just one pack,
for example Research, run only its install line after the marketplace command.
In Codex:

```sh
codex plugin marketplace add .
codex plugin add lemmi-ai-kit-research@lemmi
```

Or in Claude Code:

```sh
claude plugin marketplace add ./
claude plugin install lemmi-ai-kit-research@lemmi
```

**The two clients do not spell "here" the same way, and the difference is not
cosmetic.** Claude Code rejects a bare `.` outright with `Invalid marketplace
source format`; the run that installed it used `./`, and that is the form above.
The Codex run used a local directory path, but the record of it does not pin
which spelling was typed, so treat the Codex line as the documented form rather
than as a transcript. Either way, use the line matching your client and do not
assume the trailing slash is optional — on one of these clients it is the
difference between an install and an error.

### Stay on a numbered release

An install from GitHub follows `main`, and one from a clone, as above, runs whatever the clone holds. On
Claude Code you can install one numbered release instead. Pick a tag on the
[releases page](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases) and put it in place of `<tag>`.
Pick 1.4.0 or later: tags up to 1.3.0 carry the interpreter issue in item 5 of
[SECURITY.md's "If you install this kit"](../SECURITY.md#if-you-install-this-kit).

```sh
claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit@<tag>
```

Then run the `claude plugin install` lines you want from [Claude Code](#claude-code), but not the
`marketplace add ./` above them: run in a clone, it replaces the pin without asking.

The pin holds for you in all your projects, not for your team: each teammate who wants the release pins their
own install. Only the current `main` is [supported](../SECURITY.md#supported-versions), so you get no fix, a
security fix included, until you change it. To change it, or to pin an install you already have, start again.
First save what `claude plugin list --json` prints in each of your projects: each pack's scope and project, and
whether it is on there. Step 1 erases that record.

1. Run `claude plugin marketplace remove lemmi` outside your projects. It uninstalls every pack in all of them,
   forgets which ones you had turned off and whether auto-update was on, and deletes their saved options and
   data. Run inside a project, it also deletes the kit's lines from the `.claude/settings.json` your team shares.
2. Add the new tag, or, to follow `main` again, the repository without one:
   `claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit`. Then install each pack again at the scope it had
   (`--scope project` or `--scope local` from that project's folder). An install turns the pack on, in the
   team's file too, so turn off again what was off: `claude plugin disable <pack>@lemmi` with the same `--scope`.
   Then start a new session: by Claude Code's documentation (not run here), an open one keeps the packs it
   loaded.

Claude Code documents
[a change in place](https://code.claude.com/docs/en/plugins/troubleshooting#cannot-add-marketplace-source-doesnt-match)
too. This guide has no steps for it, because they depend on how you added the marketplace.

**A team on one release.** A team project (the repository that holds the team map, set up in
[workspace mode](#several-service-repositories-workspace-mode)) records the team's release in
`.ai/team-kit.toml`: `release`, the Core version the team runs, and `packs`, the packs it uses.
kit-setup writes the file once, at team setup, from your installed kit. To move the team, the lead
edits `release`, runs workspace mode again and commits both
([in which order](working-as-a-team.md#move-the-team-release)). The file pins no one's install: each
member still moves their own, with the steps above. The kit's `team-project status` command compares a member's installed release
with the file. When they differ, it prints these steps with the team's tag, then Codex's command,
which pins the tag with `--ref <tag>` and is marked unverified, then the line "this applies to all
your projects". It never reads a release it cannot check as a match. The team project's steps
arrived in release 1.5.0, so every machine of the team needs 1.5.0 or later.

### How verified each of these is

Be aware of what has and has not been proven:

- **Codex, from a local clone — older two-pack baseline verified.** Run on
  2026-08-22 with codex-cli 0.149.0 against an isolated `CODEX_HOME`. Core and
  Python installed and enabled, and their then-listed skills materialized.
- **Claude Code, from a local clone — older Core baseline verified.** Run on 2026-08-23:
  `claude plugin marketplace add ./`, then `claude plugin install
  lemmi-ai-kit-core@lemmi`, then `claude plugin details lemmi-ai-kit-core`,
  which listed the installed core skills by name. The `.` form of
  `marketplace add` was rejected by this client; see above.
- **The `owner/repo` shorthand — verified against the public repository.** The
  README's public-repository marketplace commands, which use this shorthand
  (`lemmi-ukraine/lemmi-ai-kit`), were verified from clean temporary client
  configurations with Claude Code 2.1.278 and Codex 0.155.1 on 2026-09-21, before
  Prior Art existed. On 2026-12-27 the README's Claude Code lines but those of
  Planning, QA, Operations, Team and Learning, Prior Art's among them, ran on
  macOS with Claude Code 2.1.357 in a clean configuration,
  and the installed files matched the repository. The clone-and-add-local path above
  is the fallback if the shorthand does not resolve.
- **Five-pack 0.2.0 local install — verified on 2026-09-14.** Claude Code 2.1.266
  and Codex 0.154.0 installed all five payloads; installed bytes matched source.
  Fresh Claude configurations installed Research and Python independently, and
  Orchestration and Skill Authoring with their declared Core dependency. A native
  Codex configuration override selected Research alone without changing the saved
  enabled set. That run installed from a local checkout. On 2026-12-09,
  `git ls-remote --tags origin` listed the tags `1.0.0`, `1.1.0`, `1.2.0` and
  `v0.1.0-preview.1`, and `git log` dated their tagged commits 2026-09-14,
  2026-12-04, 2026-12-04 and 2026-07-03. For the tags today, run
  `git ls-remote --tags origin` in a clone, or read the releases page.
- **A pinned install on Claude Code — verified on 2026-12-16** with Claude Code 2.1.341 in clean
  configurations. All five packs, pinned to `1.3.0` from GitHub, matched the tag byte for byte. With a copy of
  the repository standing in for GitHub, the steps in [Stay on a numbered release](#stay-on-a-numbered-release)
  took an install pinned to `1.2.0`, one from GitHub, one added by the repository's URL and one from a clone to
  `1.3.0`, and one pinned to `1.2.0` back to `main`. Codex: not run.
- **Measured trials — agent-led installation.** Four agent sessions completed installation and
  setup in 2m 50s–7m 12s on an authenticated warm host. File and plugin checks passed in all
  four; manual review found one minor error in generated project notes. See the
  [test conditions, exact results and limits](research/2026-09-14-agent-installation.md) before
  treating these times as an expectation for your project.
- **Every Claude Code line of the README, without an account: tried in a container on 2027-01-01.** On Linux, with
  Claude Code 2.1.358, an empty home folder and a copy of the repository in the place of GitHub, all eleven packs
  installed and matched that copy file by file. The installed hooks answered, and the installed file search started.
  The workflow [Weekly](https://github.com/lemmi-ukraine/lemmi-ai-kit/actions/workflows/weekly.yaml) is there to do
  this again each week, with the newest Claude Code, on Linux, Windows and macOS. Look there, and not on this page,
  for how the lines do today ([what a red run means](working-on-the-kit.md#the-weekly-run)).
- **Prior Art — installed on Claude Code, not on Codex.** On 2026-12-27, with Claude Code 2.1.357 in a clean
  configuration, its line installed the pack and brought Core with it. Its Codex line follows the same form as
  the others and has not been run.

### Check that it worked

```sh
codex plugin list      # Codex
claude plugin list     # Claude Code
```

You should see each pack you selected installed and enabled.

That only tells you the install did not error, which is weaker evidence than it
looks: an earlier probe of this kit showed a client will report a plugin as
installed when it carries no manifest at all. So ask for the inventory by name:

```sh
claude plugin details lemmi-ai-kit-core
claude plugin details lemmi-ai-kit-research
```

Ask for the details of each pack you installed; the two lines above are examples.
Claude prints `Skills (N)` followed by every skill name. Read the names. That is the
step that separates a real install from a green message, and it is also the only
count worth trusting — it is the one your machine actually has.

**Most of these do appear in your `/` menu — but not all of them, and that is
correct.** The user-invocable ones show up; the rest are auto-loaded or internal by
design, so the menu is always the shorter list. `plugin details` prints the full
inventory by name, and the `CLAUDE.md` that [section 4](#4-set-up-a-project) writes
sorts that same inventory under three headings — User-Invocable, Auto-Loaded, and
Internal Pipeline Skills — so you can see which is which. That is the answer for your
install, rather than a number this page would have to keep
true. The Python pack is the clean illustration: all of its skills are auto-loaded, so
it adds **no** new menu entries — a `/` menu that does not change after installing it is
a successful install, not a failed one.

**Then try it once,** in a new session in a project that has some files:

```text
Use the kit's file search, fff, to find the README of this project, and name the tool that answered.
```

Say yes when Claude Code asks whether it may use the tool. A right answer gives a path of your project and names a tool
that begins with `mcp__plugin_lemmi-ai-kit-core_fff__`. That shows three things at once: this session has loaded Core,
`uv` starts a Python as the hooks need it, and the search program runs on your computer. An answer by another tool
shows none of them. Then run `claude mcp list` in the project's folder. Behind `plugin:lemmi-ai-kit-core:fff` it says
`Connected`, or `Failed to connect`, and the FAQ has
[the next step](faq.md#i-see-a-message-or-nothing-happens-what-do-i-do). It looks only in a folder that you have opened
in Claude Code and trusted. Leave this out on Codex: nobody has run the search there yet.

---

## 4. Set up a project

Open the project you want to configure and run:

```
/lemmi-ai-kit-core:kit-setup
```

(In Codex, invoke the `kit-setup` skill.)

`kit-setup` reads your project — manifests, lockfiles, `Makefile`/`justfile`,
and your CI workflows — and writes a small set of files, each marked below as
**yours** or kit-managed, with the placeholders filled from what it found. It is
told to establish every fact from a real file and to leave an honest
`TODO(project)` stub where it cannot, rather than guessing.

### What it writes, and who owns it

| File | What it is | Ownership |
|---|---|---|
| `AGENTS.md` | Your AI workflow rules. Commands, conventions, restart steps and project rules detected from the project | **yours** — edit freely |
| `CLAUDE.md` | `@AGENTS.md` plus the skill index, pre-rendered | **yours** — edit freely |
| `.ai/learnings/README.md`, `.ai/ai-changelog.md`, `.ai/improvement-hypotheses.md` | The learnings store's README, beside which sessions write one lesson file per task, and the empty log files the learnings loop adds to | **yours** — never overwritten |
| `.ai/critical-journeys.md`, `.ai/host-rules.md`, `.ai/release-steps.md`, `.ai/review-rules.md` | Four registers your project fills in, all starting empty: its critical journeys, step by step with the case that covers each step, which `test-planner` reads; the traps of its computers, a section for each system, which a session reads before shell work; the steps that a release needs and no merge does, which the closing review writes and `release-readiness` reads; and the team's own review rules, each with its reason and an example. Where git holds that file, a new rule counts from the change after the one that brings it | **yours** — never overwritten |
| `.ai/templates/design.md`, `overview.md`, `requirements.md`, `spec.md`, `tasks.md`, `test-cases.md`, `test-plan.md`, `checklist.md`, `handoff.md`, `task.md` | Spec and verification templates used by `spec-driven-dev` and `test-planner` (`spec.md` is the one page of a Medium task, `checklist.md` for a ticket's lighter verification levels), the hand-off template to copy when writing a note for another session, and the form for one task: a bug, a debt or any other piece of work | **yours** once you edit it: `--force` keeps a copy that differs from the kit's (an older kit version too) and writes the kit's text beside it as `<name>.kit-new` |
| `.ai/git-stacked-pr-workflow.md` | Reference doc for the stacked-PR workflow | the same as the templates |
| `.ai/tmp/.gitignore`, `.ai/handoffs/.gitignore`, `.ai/retrospectives/.gitignore`, `.ai/usage/.gitignore`, `.ai/consolidation-gates/.gitignore` | One self-ignoring file (`*`, then `!.gitignore`) in each local-only folder, so git ignores the scratch files, hand-offs, retrospective reports, usage ledger and records of approved lesson clean-ups kept there. No other ignore file is touched | kit-managed — refreshed with `--force` |
| `.ai/.ignore`, `.ai/ruff.toml` | [What an agent's search finds](#what-an-agents-search-finds-in-the-local-folders) in those folders: the hand-offs and the retrospective reports and, in a search without a file pattern, no file named like one with keys. The second file keeps the Python formatter ruff, which reads the first one too, out of both folders | **yours** — never overwritten |

**In a team project,** the repository that holds the [team map](#several-service-repositories-workspace-mode), set-up
writes these too:

| File | What it is | Ownership |
|---|---|---|
| `.ai/team-map.md` | The team map, one row per service, with an overview and a record of what was read in each service | the cells of the table are **yours**: what you write there stays. The overview and the record are written anew each time |
| `.ai/team-kit.toml` | The kit release and the packs the team uses, the folder of its docs, its settings | **yours**, written once |
| `.ai/team-rules.md`, and in a monorepo `.ai/service-folders.txt` | The rules for every session of the team; your own list of service folders | **yours**, written only when you say so |
| The marked blocks `team-map` in `AGENTS.md`, and `team-block` in the `CLAUDE.md` of the folder that holds the services; beside a specs repository that folder is in no repository | A short pointer to the map; the pointer with the team's rules, for a session that starts in a service | the kit's: an edit in `team-block` is lost at the next write, and a line of yours in the pointer stops that write. Change `.ai/team-rules.md` or the map instead |
| `CONTRIBUTING.md`, `tasks/`, and the docs home with `flows/`, `journeys/`, `reference/` and `decisions/` | How a member changes a task or a doc, also without the kit; the places for both, with a `.gitkeep` in each new one | **yours**: what you have already stays as it is |
| `.gitignore` at the top | The lines that hide the service folders from a team folder, or bring back a place that git would hide | **yours**: lines are added when you say so, none is replaced |
| `PROGRESS.md`, once a member asks for it | The page with the status of every task | the kit's: built from the task files, never edited by hand |

Every file in these tables, all additive. Nothing else in your repository is
touched, and this page prints no total for the same reason it prints no skill
count: the set is whatever the scaffold reports when you run it.

The skills stay in the plugin, and what they write stays in your repository:

```mermaid
flowchart RL
    subgraph plugin["The plugin · updated by your plugin manager"]
        skills[Skills]
        cli[Checks and the support CLI]
        hooks[Hooks]
    end
    subgraph repo["Your repository"]
        agents["AGENTS.md and CLAUDE.md · yours, with your own rules"]
        templates[".ai/templates/ · yours once you edit one"]
        logs[".ai/ logs and registers · yours"]
        specs[".specs/ · the plans the workflows write"]
    end
    plugin -- "kit-setup seeds" --> agents
    plugin -- "kit-setup refreshes when asked" --> templates
    plugin -- "workflows add as you work" --> logs
    plugin -- "workflows write" --> specs
```

### What an agent's search finds in the local folders

A search program skips what git ignores and then answers "no files found", so an agent's search passed over
hand-offs that were there. `.ai/.ignore` opens `.ai/handoffs/` and `.ai/retrospectives/` to it. ripgrep reads that
file, and git does not, so both folders stay out of your commits. Tried on 2026-12-31: the search tool of Claude Code
2.1.358, ripgrep 14.1.1 and 15.0.0 with `--hidden`, and
[the kit's own file search](../plugins/core/README.md#fff-file-search). Codex: not tried.

- **What still finds nothing.** A plain `rg word` from the project's top passes over `.ai/`, because the name begins
  with a dot: add `--hidden`. A rule of your own for `.ai/` as a whole, in the root `.gitignore` or in
  `.git/info/exclude`, keeps both folders shut to every search from above. One line in a `.ignore` at the project's
  top, `!/.ai/`, mends both, and ruff then goes through the rest of `.ai/` too. Setup writes no file there; add it
  yourself if you want it.
- **What stays shut.** In both folders, files named like one that holds keys, such as `.env` or `*.pem`; a key in a file
  with any other name is found. `.ai/tmp/`, `.ai/usage/` and `.ai/consolidation-gates/` stay shut too, so a clone or a
  worktree in `.ai/tmp/` keeps its own ignore rules. In one that lies among the hand-offs they do not count: there only
  the key files, `.git/`, `node_modules/` and `.venv/` stay out. **A search with a file pattern (`glob`) outranks this
  file:** `*.json` finds a `credentials.json` in a hand-off's folder, and `.ai/**` reads a folder that two lines of
  yours shut. So keep keys and people's data out of both folders.
- **A folder with people's data** that lies in `.ai/` all the same is shut to a search without a file pattern by two
  lines of yours at the end of `.ai/.ignore`, here for a folder named `survey-answers`, wherever in `.ai/` it lies:

  ```text
  survey-answers/
  **/survey-answers/**
  ```

  The first keeps out a search from above, the second one that starts in the folder.
- **ruff reads `.ai/.ignore` too,** so its format command would rewrite Python files in the two folders;
  `.ai/ruff.toml` keeps it out of them. ruff follows only the settings file nearest to a Python file. So the line
  `extend` in this one names your project's own, `.ruff.toml`, `ruff.toml` or `pyproject.toml`, and every other Python
  file in `.ai/` keeps your style. Change the line when that file gets another name: while it names a file that is not
  there, every run of ruff in the project stops with an error. Setup names what it finds at the project's top: settings
  that you write later, a `ruff.toml` added beside a `pyproject.toml`, and settings in a folder above the project reach
  those files once the line names them, and a later setup run leaves it as it is. A run with `--config <file>` does not
  read `.ai/ruff.toml`, so put `extend-exclude = [".ai/handoffs", ".ai/retrospectives"]` into that file. Any other
  program that reads `.ignore` files sees the two folders as well.
- **An older project** gets both files from a plain run of the helper below, which writes only what is missing, or by
  hand: copy them from a run on an empty folder and, if your project has settings for ruff, take the `# ` off the
  `extend` line in `.ai/ruff.toml` and name your settings file in it. Put neither file into the `.ai/` of a service that
  holds only working folders (`tmp`, `handoffs`, `retrospectives`, `tasks`): with any other file in it, the kit takes
  that service for a project of its own, and its lessons no longer go to your team project. There, write the lines into
  a `.ignore` at the service's top, each folder with `.ai/` in front (`!/.ai/handoffs/`, `!/.ai/handoffs/**`), and below
  them the key names, each behind its folder too (`/.ai/handoffs/**/.env`, `/.ai/retrospectives/**/.env`): a bare name
  would hide the service's own files, such as its `appsettings.json`. The `extend-exclude` line above goes into the
  service's own settings for ruff.

### Running it without an agent

`kit-setup` shells out to a small Python helper for the deterministic part. You
can run that yourself from a clone — useful in CI, or if you just want to see
the output before letting an agent near your repo:

```sh
# from a clone of lemmi-ai-kit
PYTHONPATH=plugins/core/src PYTHONDONTWRITEBYTECODE=1 uv run --no-project python -m lemmi_ai_kit scaffold /path/to/your/project --dry-run
```

`--dry-run` writes nothing. Drop it to actually place the files. The helper
places files and applies seed semantics; it does **not** do the detection —
filling in your real commands and conventions is the agent's half of the job.

> **Needs Python 3.11 or newer** (it reads TOML with `tomllib`). The `uv run`
> command above selects a Python interpreter. You do not need to run the helper
> yourself when using `kit-setup`; the skill selects a working interpreter.

### Which tests an agent runs

An agent does not run your whole test suite for every change. It finds out who uses the code it changed, runs the tests that
reach it, and leaves the rest to your CI, on GitHub, GitLab or elsewhere. The report says what ran on the machine and which
check runs the rest. So merge only when that check is green: a mistake outside the chosen tests shows up there and not before.

`kit-setup` looks at your CI files and writes what it found below the test command in `AGENTS.md`:

    Tests in CI: all, by tests in .github/workflows/ci.yml (looked 2026-12-27). Here run only the tests a change can reach.

When no CI runs your tests, or only some of them, the line says that, and the agent runs what is missing once before it calls a change
done. An older project gets the line with `/lemmi-ai-kit-core:kit-setup refresh`; without it each session looks for itself. Correct the
line when it is wrong: the kit cannot see a CI server that has no file in the repository. For text that nothing reads, such as a
README, no test runs.

To decide it for your team, write one sentence at the end of `### Project rules` in `AGENTS.md`; it wins over the kit's own way:

- "Before any change is done, run the whole test suite here, whatever the line `Tests in CI:` says."

For yourself alone, in every project, put the sentence into your own `~/.claude/CLAUDE.md` (Claude Code) or `~/.codex/AGENTS.md`
(Codex) instead.

The rule in full: `plugins/core/skills/post-task-review/references/tests-by-area.md`.

### Where the checks look

The kit's skills always tell its checks (the lint of the `.ai/`
files and the skill audit) which project to read, with `--project <path>`. Run by hand
without it, the checks look up from the folder they run in: first for the nearest folder
holding `.ai/`, then, if there is none, for the nearest holding `.git` (a folder, or the
`.git` file of a worktree or a submodule). With no such folder they stop with exit 2. If
one is found but it is not your project, such as a home folder kept in Git, they check that
folder instead, so pass `--project <path>` whenever you run them from outside the project.

### Several service repositories: workspace mode

A team whose services live in separate repositories under one parent folder (the
*workspace*) sets them up together. So does a team whose services are folders of one repository,
a monorepo ([below](#one-repository-with-several-services)). Run this in that folder:

```
/lemmi-ai-kit-core:kit-setup workspace
```

(In Codex, invoke the `kit-setup` skill and ask for its workspace mode.)

The repository that holds the team map is the *team project*: the one repository the team shares
for its kit files, specs and lessons. Publishing it, sharing it and joining it are steps the agent
runs on your yes; [Working as a team](working-as-a-team.md) walks through them for all three
layouts, with what to protect before a second person can push, and how the team keeps its tasks, its
progress page and its shared docs.

When a repository has to move into that folder, or to get another name there, read
[moving a repository](../plugins/core/skills/kit-setup/references/moving-a-repository.md) first: a database
and your past sessions can hang on the old path.

The skill asks before it writes, in this order:

1. **Where the team map and the specs live.** Unless a team map already says, you choose one
   git repository, the *tracked location*: the parent folder itself, made a repository with a
   `.gitignore` that ignores every service folder (a service added later needs no edit), or a
   specs repository you name inside it. Specs live there once, never as a copy in each service.
   Its `.ai/` folder also holds the team's own files: `.ai/team-kit.toml`, the team's kit release
   and packs, which the setup writes; `.ai/team-rules.md`, rules you write for every session, if
   you want any; and, in a monorepo, `.ai/service-folders.txt`.
2. **A proposal.** It reads what each service declares (its build file, its `AGENTS.md` or `README.md`,
   its OpenAPI, `.proto` and GraphQL files, and its route tables) and shows the team map, the workspace
   overview, the provenance block that records which values are the kit's and each service's source
   files, the pointer the tracked location's `AGENTS.md` would hold, every command a row would
   carry, every value of the kit's own that it would now rewrite or remove and every interface it
   would add beside others, which your yes also
   approves, the fields left for your team (each service's owner and consumed interfaces, always,
   because no file it reads declares them) and each source it could not read. For those fields the
   agent first reads the `AGENTS.md` and `CLAUDE.md` your team already has: a value written there is
   proposed with its file and line, and you are asked only for the rest. The map's last column, Clone
   URL, holds each service's clone address, read from the service's `.git/config` with no git
   run. A user name or password in an https address is never written, and an ssh address keeps
   its user but loses any password. A service with no remote, a local path, or an address that
   fails the kit's checks gets `-` and is listed. It also names the git repositories one folder too
   deep to be services (`not indexed: nested`), and lists what this release would add to a
   map an earlier release wrote.
3. **One question about `CLAUDE.md`.** Once the parent folder has a `CLAUDE.md`, Claude Code
   stops reading each service's own `AGENTS.md` by default. The skill lists the services that
   affects, then asks one yes before it sets up the tracked location and gives the parent
   folder a `CLAUDE.md`, or a marked block in one you wrote, that imports the tracked location's
   `AGENTS.md`, which holds the pointer to the team map. That import reaches a session started
   in the parent folder. A session started inside a service loads the parent `CLAUDE.md` too,
   but not what it imports: Claude Code counts an import outside the session's folder as
   external, and in a terminal it asks once per repository whether to allow it. So the write also
   puts a *team block* into that `CLAUDE.md` (step 6), which loads whatever the answer is. On a no to
   this question, that write still puts the team block into a parent `CLAUDE.md`.
4. **The places for tasks and docs, and the team's rules.** The skill lists what is missing and makes it on
   your yes: `tasks/`, a docs home with `flows/`, `journeys/`, `reference/` and `decisions/`, and
   `CONTRIBUTING.md`, the page for a member without the kit. The docs home is `docs/`; only when you have a
   `docs/` of your own does it ask which folder to take. A folder or a contribution page of yours stays as it
   is. Where git ignores one of these places, it shows you the line for `.gitignore` before it adds it; on a
   first set-up that is after the map is written (step 6). On a no to question 3 none of this is made. It also offers a
   draft of rules for tasks, docs and git, says how large the team block would be with it, and adds to
   `.ai/team-rules.md` only what you say yes to.
5. **One question about an API request collection.** Once the tracked location is set up, the skill
   asks once, for the whole project and not for each service, whether its services use one. On a
   yes it writes one line in the tracked location's `AGENTS.md` that every service without a line
   of its own uses; on "not now" it writes nothing, and asks again the next time you run the setup.
   It writes nothing into a service.
6. **The map file and the pointer.** On a yes, the team map and the overview go into
   `.ai/team-map.md` of the tracked location, and its `AGENTS.md` gets a short pointer to that
   file, ahead of the kit's rules. Later runs keep each value your team put in a cell, though one
   that equals what its source declares becomes the kit's; a value of the kit's follows its source,
   and a cell you clear is filled again. In the old layout, on the run that moves a map (below) and
   for a service with a source the run could not read, they keep every value and only fill empty
   cells. A service whose source files read differently from what the map last recorded is held,
   before any of these rules: its row stays as it is until a write names it with
   `--accept "<service>"`. The same write puts the team block, a kit-marked block,
   into the `CLAUDE.md` of the folder that holds the services, beside its import. It holds the
   pointer's lines, the kit's `team-map` command to print the table, a sentence that asks each
   session to say when a task has made a service's row out of date, one that keeps a service with no
   `.ai/` folder from getting one, a `Team kit: <release>, packs <list>` line from
   `.ai/team-kit.toml`, and the text of `.ai/team-rules.md` word for word. It is written only from the
   team project's own files, so two members writing from the same commits write the same bytes. It
   never holds a machine path. Its
   limit is 40 lines and 4,000 bytes: over that, the Services line first shrinks to a count, and if
   it is still over, the write stops and names the part that is too long. The kit never writes
   through a `CLAUDE.md` that is a link. The pointer in `AGENTS.md` gets the same `Team kit:` line.
   Every run that finds its team project prints the release check that `team-project status` prints,
   and only reports a difference.
7. **The services.** Nothing is written into a service you do not approve. For each one whose
   `AGENTS.md` nothing imports, it prints the one-line `CLAUDE.md` (`@AGENTS.md`) that keeps it
   loading. A service already set up gets its refresh command, and one never set up gets an
   offer of its own setup, which you can decline. A service set up on its own yes gets its own
   `.ai/` and is its own kit project: its lessons stay in it. Every other service's lessons and
   usage records go to the team project, because the kit finds the team map beside it.

Only the pointer loads in every session; in a session started inside a service, the team block
carries it. The table sits in a file that no instruction file loads, so a session reads it when
it needs it: the pointer says where it is, and the kit's `team-map` command prints the whole
table or one service's row and writes nothing. Below the table it gives each printed service's
freshness: whether the files the kit read to fill the row still match the map. It looks at two
copies of the service: your clone, and the *shared branch*, the one that the remote named `origin`
calls its default, such as `origin/main`, as your machine last fetched it. It reads that branch
through git and fetches nothing. The line starts with one of these:

- `unchanged`: your clone matches the map, and so does the shared branch when the line says
  `also on` it. When the shared branch could not be compared, the line says
  `shared branch not known` and why.
- `only your clone differs`: the shared branch matches the map. The row still holds, and you write
  nothing.
- `only the shared branch differs`: your clone matches the map and the shared branch does not.
- `changed since read`: both differ, or your clone does and there is no shared branch, or none that
  could be compared.
- `unknown`, with the reason it could not compare.

The line names the files that differ and, when it compared the shared branch, the day of its last
fetch, or `day not known`. One sentence follows on what freshness cannot see, such as a change to
the service's code. At `only the shared branch differs`, and at `changed since read` with a branch
named, pull the team project first, because a colleague may have updated the row already. Then run the
two git commands the line prints in the service, or let your agent run them on your yes, and look
again. The second one matters after your team has moved its default branch on the host: until it has
run, the line goes on naming the old branch. If the line stays, the row may be out of date. Read the named files on that
branch (`git show 'origin/main:./<file>'` in the service, without the service's name in front of the
file), not on your disk, and update the map from a clone that stands on that branch:
`git status --ignored` there shows the branch, up to date, with no edits and no untracked or
ignored file that the kit would read, such as a generated `openapi.yaml`.

A file that differs is one the kit read to fill the row; a value need not have changed. In a
service's root `AGENTS.md` or `README.md` only the command on the first `Test command:` line that
gives one and the sections whose heading holds `Routes` count, and in a `package.json` only whether
it parses as a JSON object, whether it declares `typescript` in `dependencies` or `devDependencies`
and the root one's `scripts.test`: an edit of any of these, such as a row added to a Routes table,
is a difference, and so is every edit of an OpenAPI document, a `.proto` file or the root `Makefile`
that changes more than its line endings (a CRLF reads as LF), and a root `README.md` left with a
code block that never closes or with bytes that are not UTF-8 text; a root `AGENTS.md` left so in
your clone gives no verdict: the lookup, the workspace scan and `service-index` stop with exit 2 at
its line. A Routes section runs to the next heading of its level or above, so a line added at its
end, even the blank line above a new heading placed directly below it, counts. A prose-only edit of
a service's root `AGENTS.md` or `README.md`, outside the first `Test command:` line that gives one
and its Routes sections, is no difference. An edit in your own clone reads `only your clone differs`
and needs no write. Once it is on the shared branch, a clone without it reads
`only the shared branch differs`, until the map is written from a clone that stands on that branch.

The cost of keeping the table out of every
session is that a session which does not look may plan without facts the table holds, which is why
spec-driven-dev's multi-service reference tells a session to print the whole table before it
classifies a task under the workspace. If the tracked location has no `.ai/` folder yet, the write
creates it and says so.

A team map that an earlier version of the kit wrote into `AGENTS.md` moves into the file, with
every value your team wrote, on the next write, and the proposal shows the move first. Adding
`--in-agents-md` to the `service-index` command keeps that old layout, or returns to it and
removes the file. The old layout records no provenance block: while it lasts, every service's
freshness reads `unknown`, `spec-check`'s workspace scan exits 2 with no finding left, and its
`--write-baseline` writes nothing. Have every teammate update the kit before anyone writes with a
newer version, whether or not that write moves a map: an older kit stops on a moved map and writes
nothing, and once a write has added the provenance block, an older kit's way back (`--in-agents-md`
with `--write`) stops at that block and writes nothing. The same holds before anyone adds a `reason`,
one line on why the team accepts a finding, to an entry of `accepted-findings.json`: an older kit's
`brief-check` and `spec-check` stop at a file that holds one. The old layout writes no team block and
says so; its way back takes out a team block an earlier write left. Release 1.3.0 reads a map this
release wrote: the Clone URL column as one more column, and a monorepo row as a service named by
its path. The team block's `Team kit:` line shows every session the team's release, so a member
still on an earlier one can see it and move.

**Several members writing the map.** Any member the lead allows may run the write. Each run keeps
what it cannot see and changes nothing silently:

- **A service whose clone differs from the last write's is held.** Its row and recorded values stay
  as they were. The dry run lists each value your clone would change, with the file and line it read
  it from, and says why: your clone may be at another commit than the last writer's, or hold
  uncommitted edits, or a file git ignores, such as a generated document. Run the lookup it names
  first, and take its steps: when it says that only your clone differs, and your whole team merges
  into the branch it names, accept nothing. In every other case accept only if your clone stands on
  the branch your whole team merges into, pulled, checked out whole, with no commit of your own, and
  `git status --ignored` there shows neither a file named above nor a folder that holds one; else
  accept nothing. In a monorepo the map goes to the team on your branch, with the change: accept only
  when each file named above is as your branch brings it or as the branch your whole team merges into
  has it, since accepting takes them all; else set the other edits aside first. For a service with no
  git remote and no Clone URL in the map, accept nothing if your team shares it; else accept only when
  the map is to say what each file named above holds.
  The write runs no git in a service, so this check is yours: `git fetch`, then
  `git status --ignored`, in the service. To apply the values, write again with `--accept <service>`.
- **A service with no folder on your machine keeps its row** and its recorded values. Missing
  clones are fine.
- **A repository the map has no row for** is listed as `not in the team map`, and gets a row
  only when you name it: `--add <name>`. On the first write, every child repository becomes a row.
- **A merge conflict in the map** stops the lookup, the write and `spec-check` with exit 2. Each
  names the lines and prints the recovery: keep the version of `.ai/team-map.md` the team pushed,
  write the map again, read its dry run, redo any cell you had edited by hand, then finish the
  merge or rebase. In `AGENTS.md` or `CLAUDE.md`, which your team also edits by hand, only a
  conflict inside a kit block stops a run, and you resolve it by hand.
- **Every dry run prints one line per file,** `no change` or `changes`, so two members
  writing from complete clones at the same commits can see that they agree.

Pull the team project before you write, commit the map on its own, and share it soon: once the team
project is on its host, on a branch and by a pull request.

#### One repository with several services

A monorepo is the third layout: one repository, which is the team project, holds the services as
folders. Run workspace mode at its root. The kit reads the service folders from one of two sources.
Where a repository sits directly inside the root, a submodule for example, only the first counts, and
it must be committed:

- **Your own list,** `.ai/service-folders.txt`: one relative path or pattern per line, with `#`
  comments and `!` exclusions. When it is there it is the only source.
- **The repository's own workspace declarations:** `package.json` `workspaces` (npm, Yarn, Bun,
  and the Lerna, Nx and Turborepo repositories that use it), `pnpm-workspace.yaml`, `lerna.json`,
  uv's `[tool.uv.workspace]`, Cargo's `[workspace]` and `go.work`, each with its own exclusions.
  Gradle, Maven, `.sln`, Nx `project.json`, Bazel and Pants are not read: write the list instead.

With neither, the run stops with exit 2 and names the file to write. A declaration lists
candidates, libraries too, so the first dry run lists every declared folder with its source, and
you narrow them with the list. Only files git tracks count, so a member's untracked folder or list
adds no row. Each folder becomes a row named by its path (`apps/web`), with Clone URL `-`. The
team block goes into the repository's own `CLAUDE.md`, and `team-project status` checks the
release and the team block only, since the one clone is the team project. Workspace mode then
offers each service folder its own setup, on your yes: that folder's `AGENTS.md` and `CLAUDE.md`,
and no `.ai/`, so its lessons go to the repository's one store.
[Situation D](#one-monorepo--supported) says what each host loads there.

[The skill's reference](../plugins/core/skills/kit-setup/references/workspace-mode.md) holds
the detail and quotes each host's own documentation for what it loads; hosts change, so read
those pages again before you rely on a quote.

### A map of your app for people (optional): floorplan

The kit gives agents instructions and, in workspace mode, a team map; it draws no map of your
app for people to read.
[floorplan](https://github.com/haydenschmitty/floorplan/blob/94f81b463b7617e06d873ac71323ce71644c8399/README.md)
is a separate, MIT-licensed plugin for Claude Code and Codex that does: it draws an
interactive, plain-English map of one app, keeps it out of git, and lets agents look things up
in it when they need to. It is optional and never a dependency of the kit: nothing in the kit
installs it, calls it or needs it. This section was written against its release 0.11.0 (commit
`94f81b463b7617e06d873ac71323ce71644c8399`), whose README says how to install it. It needs Node
18 or newer and git, and it bundles the elkjs layout engine under EPL-2.0 and the Inter and
JetBrains Mono fonts under SIL OFL 1.1.

The kit's analysis of that release found these against it, as well as the map it gives you:

- In Claude Code its optional session note goes into a `CLAUDE.local.md`, and that file stops
  Claude Code reading `AGENTS.md` in a project that relies on `AGENTS.md` alone. Steps 1 and 2
  below avoid this.
- It finds few of a .NET service's calls to other services: a typed or factory HTTP client
  calling a relative path yields none. For such a service an empty "who calls whom" proves
  nothing.
- Its note's start and end markers must stay in pairs (step 5).
- Its map stays out of git and holds your machine's absolute paths, so a team shares it as an
  export rather than through git.
- It brings an EPL-2.0 layout engine and a Node requirement, which the kit has only for its optional
  Bruno request collections.

To use it in a kit project:

1. Make sure `CLAUDE.md` imports `AGENTS.md`. kit-setup's seed does, and kit-setup offers to
   add the import to a `CLAUDE.md` it keeps. With the import, Claude Code reads `AGENTS.md`
   whatever other files are present.
2. In a project with an `AGENTS.md` and no `CLAUDE.md`, decline floorplan's session note until
   a `CLAUDE.md` imports `AGENTS.md`, or until each person sets **Project instructions** to
   `claude-md-and-agents-md`, a personal setting a project cannot ship. Otherwise the new
   `CLAUDE.local.md` stops Claude Code reading `AGENTS.md`.
3. Leave its map folder untracked; floorplan ignores the folder by itself.
4. In a workspace: when the workspace folder is itself a git repository, floorplan maps it as
   one repository and does not go into the services, so run it in each service; when it is not,
   running it in the workspace folder maps every repository side by side, the specs repository
   included.
5. Keep its note's markers in pairs: a start marker without its end marker in `CLAUDE.local.md`
   can cost you the text after it on the next build.
6. Under Codex nothing changes: floorplan writes no note there, and Codex reads `AGENTS.md` as
   before.
7. After the first map, check once: `git status` shows `AGENTS.md` and `CLAUDE.md` unchanged
   (and no `CLAUDE.local.md`, which floorplan hides through `.git/info/exclude`), and
   `CLAUDE.md` still imports `AGENTS.md`.

These steps were checked against Claude Code's documentation and the code of both tools;
floorplan itself was not run for this guide.

---

## 5. The seam — where your conventions attach

This is the part that makes forking unnecessary, and it is the reason the rest of
the guide is short.

### `### Project rules`

The `AGENTS.md` that `kit-setup` writes ends with a section that exists purely
for you. It is not a `TODO` stub: it explains what belongs there, and then states
its own empty state and stops.

```markdown
*None recorded yet. That is a legitimate state: it means none have been
established, which is not the same as nobody having looked.*
```

Write your rules under that heading, and replace that italic line once you have a
real one. The section sits directly beneath the kit's own rule sections, so your
agent reads the kit's conventions and yours as one document, with yours last.
Where one of yours disagrees with the kit's, say in it which kit rule it replaces.
Its place in the file does not settle that: see
[which rule wins](#which-rule-wins-when-two-levels-disagree).

There is nothing to register and no schema to satisfy. It is a markdown section
in a file you own.

```markdown
### Project rules
- Never call the payments client directly from a handler — go through
  `PaymentsService` so retries and idempotency keys are applied.
- Do not add a new top-level package without an ADR in `docs/adr/`.
- Integration tests talk to the real database via testcontainers; unit tests
  never touch I/O.
```

`AGENTS.md` is also where the kit's own learnings loop deposits rules over time:
`task-learnings` collects observations into `.ai/learnings/`, one file per task, and
`/lemmi-ai-kit-learning:learning-consolidator` periodically promotes the durable ones
into this section. So the section fills itself as you work, whether or not you
seed it by hand.

### The marker blocks

Sections that `kit-setup` *generates* are wrapped in HTML comments:

```markdown
<!-- lemmi-ai-kit:begin commands (generated from project detection — edit freely; kit-setup refresh updates this block) -->
...generated content...
<!-- lemmi-ai-kit:end commands -->
```

Ten block ids are used: `commands`, `conventions`, `restart`, `project-rules`
and `skills-index`, and the five that
[workspace mode](#several-service-repositories-workspace-mode) adds: `team-map`,
`workspace-overview` and `workspace-provenance`, which the kit's `service-index` command writes
into `.ai/team-map.md`, with a pointer under the id `team-map` in the tracked location's
`AGENTS.md`; `workspace-import`, which imports that `AGENTS.md`, the one that holds the
pointer, into a parent `CLAUDE.md`; and `team-block`, which `service-index` writes into the
`CLAUDE.md` of the folder that holds the services, so a session started inside a service gets
the pointer and the team's rules with no import.

The markers exist so that re-running setup can find a generated block and update
*it* without disturbing anything else in the file. Content inside a block is
still plain markdown you may edit, except in four blocks of workspace mode. In
`team-map` you may edit the table's cells; text of your own beside the table or
in the pointer stops the next write, which names the line, until you move it
below the block. The kit composes the pointer's `Services:` and `Team kit:`
lines from the map and `.ai/team-kit.toml`, so a one-word name added there, or a
value changed, is lost and stops nothing. A write composes `workspace-overview`
and `team-block` anew too, so an edit there is lost. Only `service-index` writes `workspace-provenance`: a hand
edit there can make every service's freshness `unknown` and stop the next write
until the block is deleted. Content **outside** every block is never touched by a
refresh.

To re-run detection later — you changed package manager, added CI, renamed your
test command:

```
/lemmi-ai-kit-core:kit-setup refresh
```

Refresh compares each marked block against what detection would produce now, and
where a block has been hand-edited it says so and asks you per block whether to
keep, replace, or merge. The workspace blocks and the map file are the exception:
refresh leaves them unchanged and prints the command that shows what a new write would
change in them. That command writes only with `--write`, and changes the row of a service
that is [held](#several-service-repositories-workspace-mode) only with `--accept "<service>"`.

### An honest note on how the seam is enforced

Worth knowing before you rely on it: **the marker mechanism is instructions to
the agent, not a deterministic transform.** `kit-setup` is a skill — a document
telling the agent to write marked blocks, to show a diff before applying, to fold
in rather than delete, and to touch nothing outside markers on a refresh. Before a
refresh it runs `lint blocks`, which reads the markers and reports a broken or repeated
block with its line; no code splices content between them.

In practice this means the seam is as reliable as the agent following the skill,
which is good but is not the same as a guarantee. Two things follow:

- **Review the diff `kit-setup` shows you** before approving it. It is instructed
  to show one.
- **Keep `AGENTS.md` in version control.** Then a bad refresh is a `git diff`
  away from being spotted and a `git checkout` away from being undone.

The Python helper underneath is deterministic and is conservative in the other
direction: it will refuse to overwrite `AGENTS.md` entirely rather than risk
merging (see the next section).

---

## 6. Four situations

Find yourself in this table and read that section. They are ordered by how common
they are, not by how simple they are.

| You are | Go to |
|---|---|
| A team that already has `AGENTS.md` / `CLAUDE.md` and conventions written down | [A](#a-you-already-have-agentsmd-and-written-conventions) |
| A single-language team starting fresh | [B](#b-single-language-team-starting-fresh) |
| A team on a language the kit ships no pack for — Go, Rust, TypeScript | [C](#c-your-language-has-no-pack) |
| A frontend org running two frameworks over one core | [D](#d-two-frameworks-over-one-core) |

---

### A. You already have `AGENTS.md` and written conventions

**This is the most common case and the one most likely to be skipped, so it is
first.** You are not a greenfield adopter. You have accumulated conventions, they
are written down, and your reasonable fear is that installing something called a
"setup skill" will flatten them.

**It will not, and this is mechanical rather than a promise.**

#### What actually happens to your existing files

The scaffold classifies `AGENTS.md`, `CLAUDE.md`, the `.ai/` state logs, the
four `.ai/` registers, `.ai/.ignore` and `.ai/ruff.toml` as *seed* files: it writes them **only if they do not already exist**. If yours
exists and differs from the template, it is left byte-for-byte alone and reported
as kept.

Verify that on your own repository before letting anything write, with `--dry-run`:

```sh
# from a clone of lemmi-ai-kit
PYTHONPATH=plugins/core/src PYTHONDONTWRITEBYTECODE=1 uv run --no-project python -m lemmi_ai_kit scaffold /path/to/your/project --dry-run
```

Against a project that already has an `AGENTS.md` of its own, that prints:

```text
[dry-run] lemmi-ai-kit <version> scaffold -> /path/to/your/project
[dry-run] written: 16  seeded: 10  overwritten: 0  unchanged: 0

[dry-run] written 16 new kit file(s):
  - .ai/git-stacked-pr-workflow.md
  - ...

[dry-run] seeded 10 new project-owned file(s):
  - .ai/ai-changelog.md
  - ...

[dry-run] kept 1 instruction file(s) that lack the kit's sections or import, or could not be read; --reseed would overwrite them, so follow kit-setup's "Instruction files without the kit's sections" instead:
  - AGENTS.md: holds none of the kit's sections (no "### Project rules" heading, no lemmi-ai-kit:begin marker of a block kit-setup fills, no TODO(project) stub)
```

Each file the run would write is named under what would happen to it (each block
is cut here to its first file). `overwritten: 0`, and your file named explicitly
as kept, with what it lacks of the kit's sections. Nothing was written —
`--dry-run` only reports. A kept seed
that has the kit's sections, or a `CLAUDE.md` that imports `AGENTS.md`, is listed
under `kept N project-owned seed file(s)` instead.

> **The one destructive flag:** `--reseed` *does* overwrite `AGENTS.md`,
> `CLAUDE.md`, your `.ai/` state logs, your four `.ai/` registers, your `.ai/.ignore` with the lines that
> keep a folder shut, your `.ai/ruff.toml` and each template and stacked-PR page that
> differs from the kit's, with fresh templates. It skips a file it would write through a
> link (a `CLAUDE.md` that links to `AGENTS.md`, say) or outside the project, and lists it in
> the report's last block. There is no reason to pass it during adoption. Before either flag,
> the same command with `--dry-run --diff` added names each file it would replace and shows,
> line by line, what it would lose. (`--force` is
> milder — it touches only the kit-managed files, which are everything the scaffold
> places under `.ai/` except the files above: today the self-ignoring `.gitignore` in each of
> `.ai/tmp/`, `.ai/handoffs/`, `.ai/retrospectives/`, `.ai/usage/` and
> `.ai/consolidation-gates/`. It never touches a seed
> file, and it keeps a template or stacked-PR page that differs from the kit's (edited, or an
> older kit version), writing the kit's copy beside it as `<name>.kit-new` instead.)

#### So how do you get the kit's content into a file it refuses to write?

That is `kit-setup`'s job, and it is the reason the skill exists on top of the
helper. It is instructed to:

1. Read what you already have — `README.md`, `CONTRIBUTING.md`, your existing
   `AGENTS.md` / `CLAUDE.md` / `.cursorrules` — and treat it as source material.
2. Where your `AGENTS.md` holds none of the kit's sections, offer to append the
   kit's template below your content, showing the diff first, and append only
   on your yes; once it has written `AGENTS.md`, it reports the file's size against
   Codex's byte budget with `lint instructions`. Beside the two remedies it names for a file
   past the budget there is a third: move a long section that few sessions need to a page
   of its own, and leave its heading in place with a pointer to that page.
3. Mine your existing conventions into the `project-rules` block rather than
   discarding them.
4. Show you which blocks it would add or change **as a diff**, and apply only
   what you approve.
5. Fold in, never delete. Your content is not dropped to make room.

For an existing `CLAUDE.md`, it offers to insert the kit's skill index as a
marked `skills-index` block rather than replacing your file.

#### The recommended order for this case

```sh
# 1. See exactly what would be touched. Writes nothing.
# from a clone of lemmi-ai-kit
PYTHONPATH=plugins/core/src PYTHONDONTWRITEBYTECODE=1 uv run --no-project python -m lemmi_ai_kit scaffold /path/to/your/project --dry-run
```

```sh
# 2. In your project: make sure your existing files are committed, so any change is reviewable.
git add -A && git commit -m "checkpoint before lemmi-ai-kit adoption"
```

Then, in your agent:

```
/lemmi-ai-kit-core:kit-setup
```

Review the diff it proposes. Approve the blocks you want. `git diff` afterwards
is the real check — and because you committed first, `git checkout -- AGENTS.md`
restores that file, as long as you have not staged the change. It restores that one file
only. A `CLAUDE.md` you had before needs the same command, and for a file that setup
created, `AGENTS.md` included, the command fails (`did not match any file(s) known to
git`), because your commit does not hold it. `git status --short` marks the created files
and folders, `.ai/` among them, with `??`: delete the ones you do not want. For a setup you
have committed already, see
[How do I remove the kit from a project?](faq.md#how-do-i-remove-the-kit-from-a-project).

#### Where your existing conventions end up

You have a choice, and it is worth making deliberately:

| Your existing rule | Put it in |
|---|---|
| Specific to this repository | `### Project rules` |
| A language-wide rule your whole org follows | still `### Project rules` for now — until a second repo needs it, at which point see [section 2](#2-you-probably-do-not-need-to-author-a-pack) |
| Contradicts something the kit says | `### Project rules`, with the name of the kit rule it replaces |

That last row is the important one. You do not need to edit or fork the kit's
rules to disagree with them. State your version in `### Project rules`, and say
there which kit rule it replaces. `kit-setup` does not write that name beside a
rule it takes from your own documents, so add it when you review its diff.

---

### B. Single-language team, starting fresh

The straightforward path.

```sh
claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit
claude plugin install lemmi-ai-kit-core@lemmi
```

If you are a Python project, add the Python pack:

```sh
claude plugin install lemmi-ai-kit-python@lemmi
```

Then, in the project directory:

```
/lemmi-ai-kit-core:kit-setup
```

Answer its questions, let it write the files from
[section 4](#what-it-writes-and-who-owns-it), and commit them:

```sh
git add AGENTS.md CLAUDE.md .ai/
git commit -m "Adopt lemmi-ai-kit"
```

You are done. `### Project rules` starts as a stub and fills in over time — as
you work, `task-learnings` writes observations to `.ai/learnings/`, and running
`/lemmi-ai-kit-learning:learning-consolidator` every week or so promotes the durable
ones into `AGENTS.md`. You do not have to seed it up front.

If you are **not** on Python, omit the Python pack and read [C](#c-your-language-has-no-pack)
— it is short, and it is the answer to "where do my language's rules go".

---

### C. Your language has no pack

You write Go. Or Rust, or TypeScript, or C#. The kit ships no conventions pack
for your language.

**You do not need one.** For the shared project workflow, install Core:

```sh
claude plugin install lemmi-ai-kit-core@lemmi
```

Core works on a Go repository, and so do Planning, QA, Operations, Team and Learning, which Claude Code 2.1.331 or newer
installs with Core (on Codex or an older Claude Code, install them as well):
commit messages, specs, post-task review, the learnings loop and branch handling are language-neutral. Add the
Research pack if you want source planning or parallel research. That is the boundary from
[section 1](#what-you-get), not an aspiration.

Then put your Go conventions in `### Project rules`, exactly as in
[section 5](#5-the-seam--where-your-conventions-attach). That is the entire path.
No fork, no pack, nothing published, and you keep receiving core updates.

The `AGENTS.md` template is the same for every language and holds a
`### Python rules (Python projects)` section. `kit-setup` takes it out of a new file,
in the diff it shows you, once you have confirmed languages without Python; a team
project keeps it, because a service may hold Python. A file that an earlier release set
up still has the section. Delete it yourself: no core skill depends on it, and neither a
refresh nor a later setup run puts it back. If the project takes up Python later, copy it from the
[template](../plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md).

#### When to author a pack instead

Author one when **a second repository needs the same language conventions, and they are not
your team's or your company's own**. Rules that one team or one company shares have a shorter
way: [section 2](#2-you-probably-do-not-need-to-author-a-pack) names the place for each.

The kit has two kinds of optional families: shared workflow packs (such as
Orchestration and Research) and language conventions packs
(currently Python). A `-go` pack would carry reusable Go conventions, while framework rules
normally stay in each project's `### Project rules` section, and a team's or a company's own
rules go where section 2 says.

**Authoring is documented, and it assumes you have cloned this repository.** There is a
pack template (`plugins/_template/`), a scaffolding command (`new-pack`), and
[docs/authoring-a-pack.md](authoring-a-pack.md). What that document does not do is state
the contents of the files it tells you to create — it points at the template and at the
existing packs — so it works as a checklist beside a clone and not as a specification on
its own. The assumption is enforced rather than merely implied: run `new-pack` outside a
git checkout and it exits non-zero with `not inside a git checkout`, and no prose in the
document recovers you from there.

None of which you need. **If you are not sure you want a pack, stay in `### Project rules`**
— it costs you nothing to move the rules later, since a pack skill is the same markdown in
a different file.

---

### D. Two frameworks over one core

An Angular team and a Vue team, sharing an organisation and wanting shared
workflow without carrying each other's framework rules.

Both teams install Core:

```sh
claude plugin install lemmi-ai-kit-core@lemmi
```

Then the answer depends on one thing: **do the two apps live in separate
repositories, or one?**

#### Separate repositories — solved

Each repository gets its own `AGENTS.md`, so each team's `### Project rules`
is private to it by construction. The Angular team writes Angular rules; the Vue
team writes Vue rules; neither sees the other's. Nothing further is needed.

If the two teams share TypeScript conventions that would hold for any TypeScript
project, those are a candidate for a single `-typescript` pack later — one pack on the language axis,
with the framework differences staying in each repository's `### Project rules`.
There is no `-angular` and no `-vue` pack, and there is not meant to be: the axis
is language.

Such a pack holds a language's conventions. Rules that are your company's own go somewhere
else: see [Rules both teams share](#rules-both-teams-share).

#### One monorepo — supported

Run workspace mode at the repository's root, as
[One repository with several services](#one-repository-with-several-services) describes. The
two apps, `apps/angular` and `apps/vue`, become two rows of the team map. Workspace mode then
offers each folder its own setup, on your yes, through the installed plugin: kit-setup detects
that folder's own language and commands, and writes its `AGENTS.md` and `CLAUDE.md`. So each
team's `### Project rules` sits in its own folder. No folder gets an `.ai/` of its own, so the
repository keeps one learnings store at its root, and a lesson written in either folder lands
there. If one team wants a store of its own, run kit-setup in its folder on its own: a folder
that holds an `.ai/` of its own is its own kit project. An `.ai/` that holds only working files
(`tmp`, `handoffs`, `retrospectives`, `tasks`) does not count, so a scratch folder left in a
service folder does not take its lessons from the root's store.

What each host loads in a folder:

- **Claude Code, a session started in the folder** loads the folder's rules at launch. It also
  loads the root `CLAUDE.md`, with its team block, but not the root `AGENTS.md` that file
  imports, unless you allow it: in a terminal Claude Code asks once per repository. No is safe,
  because the team block is written inline and loads either way.
- **Claude Code, a session started at the root** loads a folder's rules only once it reads,
  writes or edits a file in that folder. A new file it creates there before it has read anything
  there is written without them. So a session at the root reads a file in a service folder
  before it creates one there. Both were measured on Claude Code, and its documentation says the
  same.
- **Codex** reads `AGENTS.md` from the repository's root down to the folder it starts in, so a
  session started in `apps/angular` gets the root's and the folder's, and one started at the
  root gets only the root's. Codex never reads `CLAUDE.md`, so it never gets the team block: a
  Codex member reads `.ai/team-rules.md` for the team's rules. This is from Codex's
  documentation and was not run on Codex (unverified).

#### Rules both teams share

Some rules hold for both teams because they belong to one company: a format for API errors, or a
skill that both use. If both teams work in one monorepo and nobody else needs them, the rule goes in
the root's `.ai/team-rules.md` and the skill in the root's `.claude/skills` (Codex reads
`.agents/skills/<name>/`: see [section 8](#8-your-projects-own-skills-on-both-hosts)). Otherwise keep them in
one place, a
[plugin for the whole company](#a-plugin-for-the-whole-company), which everybody installs beside
the kit's packs. A rule that only one team needs stays with that team, and a rule for one app stays
in that app's `### Project rules`. The README's
[Company, team and service](../README.md#company-team-and-service) shows the three levels side by
side.

---

## 7. Staying up to date

Skills live in the plugin, not in your repository, so they update when the plugin
updates. Your `AGENTS.md` and `CLAUDE.md` outside their marked blocks, your
`.ai/` state logs, your four `.ai/` registers, `.ai/.ignore` and `.ai/ruff.toml` are yours and are never updated behind
you. The templates in `.ai/templates/` and `.ai/git-stacked-pr-workflow.md` are yours once your
copy differs from the kit's (edited, or an older kit version): `--force` keeps it and writes
the kit's text beside it as `<name>.kit-new`. Merge what you want into yours, or replace yours
with it, and delete the `.kit-new` file; only `--reseed` overwrites yours. Merge into your own
file, not into the `.kit-new` file: the next `--force` writes that one again, and before it does,
it names each one whose text is not the kit's (`--dry-run --force` does too). So a copy that you
never edited does not renew itself either: the report counts the files it kept. The
`.gitignore` files in the local-only folders are the kit's: `--force` overwrites one that
differs, and a plain run skips it. `--dry-run` shows the plan first, naming each file, and
`--dry-run --force --diff` also what each overwritten copy would lose. A file may also be a link: where `--force` or
`--reseed` would write to one, it leaves the file as it is and names it in its report, for
you to resolve by hand.

Enable, disable and update each installed pack through your host's plugin
interface. Research and Python remain usable by themselves; if you disable
Core, every pack that requires it loses that dependency. For an
existing project-scoped Claude install, `claude plugin update
lemmi-ai-kit-core@lemmi --scope project` refreshed Core in the 2026-09-14
check. Use the original installation scope; `claude plugin install` alone
reported that the existing pack was already installed. On Codex,
`codex plugin add lemmi-ai-kit-core@lemmi` refreshes Core. Native plugin
controls also manage each pack's enabled state. On Claude Code one update command
moves one install of one pack: to bring every install up to date, ask a session to
"update the kit" ([the steps](../plugins/core/skills/kit-setup/references/updating-plugins.md)).

**Updating to 1.4.0 or later.** Releases up to 1.3.0 let a project choose the Python
that runs Core's hooks, its file-search server and the skills' scripts; item 5
of [SECURITY.md's "If you install this kit"](../SECURITY.md#if-you-install-this-kit)
says what changed and what can still run a project's program. When you update,
check that `uv --version` prints 0.5.26 or newer. If you approved
`Bash(uv run *)`, add the block from the FAQ's
[Can a skill run commands on my machine?](faq.md#can-a-skill-run-commands-on-my-machine).
On Codex, review Core's hooks again. On a pinned install, change the pin as
[Stay on a numbered release](#stay-on-a-numbered-release) says. The
[1.4.0 release notes](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases/tag/1.4.0) say what is in it
and list the rest of the steps.

**The learning skills moved.** The session retrospective and the lesson consolidation moved from Core to the Learning
pack. The FAQ says [who gets it with the update, who installs it once, and what to change by hand](faq.md#where-did-the-retrospective-and-the-consolidation-go-after-an-update).

**A skill is missing from Core after an update?** Core is split into several packs:
[what to install and to change](migrating-to-1.6.0.md#the-core-plugin-is-split).

After an update that changed detection or templates, optionally re-run:

```
/lemmi-ai-kit-core:kit-setup refresh
```

which touches only marked blocks and asks before changing any block you have
hand-edited. It adds no file: a plain `/lemmi-ai-kit-core:kit-setup` run writes those that a
newer kit brings and your project lacks.

The marketplaces serve `main` by default; each release is a tag on `main` whose
number the packs carry. On Claude Code you can [install a numbered release](#stay-on-a-numbered-release) instead.

If you installed Core before 0.2.0, read [Migrating to 0.2.0](migrating-to-0.2.0.md):
Research, Orchestration and Skill Authoring moved out of Core, so install those
three packs to keep all formerly bundled capabilities. Existing project rules
and `.ai/` data stay in your repository.

To leave the kit, follow
[How do I remove the kit from a project?](faq.md#how-do-i-remove-the-kit-from-a-project)

---

## 8. Your project's own skills, on both hosts

How such a skill becomes a step of your work: [Switch off, add or change a step](changing-steps.md#add-a-step-of-your-own).

The kit's skills stay in the plugin; do not copy them into your repository. Skills you
write for your own project are the opposite case: they belong in the repository, and the
two hosts look for them in different folders. Claude Code reads
`.claude/skills/<name>/SKILL.md`. Codex reads `.agents/skills/<name>/SKILL.md`. Neither
host's documentation says that it reads the other's folder.

Keep one real copy of each skill, and choose how the second host reaches it:

| Shape | Choose it when | What it costs you |
|---|---|---|
| [Committed links](#committed-links) | One repository, and everyone's git checks out symbolic links | A checkout without symbolic links loses the skill on Claude Code |
| [Pointer files](#pointer-files) | One repository, and someone's git cannot check out links | You write and maintain a script and a CI check; the kit ships neither |
| [A plugin of your own](#a-plugin-of-your-own) | Several repositories need the same skills, or hooks ship with them | Two catalogs, two manifests, and an install per person, who also runs each update |

**How verified this is.** The Claude Code commands below were run on 2026-12-16 with
Claude Code 2.1.341 in a clean configuration. The skills were not called in a session: what
a session loads in a worktree, or when two skills share a name, comes from Claude Code's
documentation. Every Codex step follows Codex's documentation, read the same day, and is
unverified. [A plugin for the whole company](#a-plugin-for-the-whole-company) was run later and
has a note of its own.

### Committed links

The real folder is the one Codex reads, and Claude Code follows a link to it:

```sh
mkdir -p .agents/skills .claude/skills
# write .agents/skills/release-notes/SKILL.md here, or move a skill you have: see below
ln -s ../../.agents/skills/release-notes .claude/skills/release-notes
claude plugin validate .agents/skills
git add .agents/skills/release-notes .claude/skills/release-notes
```

- **Move a skill you already have.** If the skill is in `.claude/skills` today, run
  `git mv .claude/skills/release-notes .agents/skills/release-notes` before the `ln` line.
  With the old folder still there, `ln` puts the link inside it and reports no error.
- **Commit the link.** A link that git ignores is missing from every new clone, so a
  session there does not have the skill. In a git worktree, Claude Code 2.1.277 or later
  uses the main checkout's skills when the worktree has no `.claude/skills` folder; a new
  clone has nothing to fall back on.
- **Check a Windows clone.** With `core.symlinks` set to `false`, git writes the link as a
  small text file that holds the path, and Claude Code finds no skill in it. Use pointer
  files if your team has such a checkout.
- **Validate the real folder.** `claude plugin validate .claude/skills` does not read
  through links. It passes with a warning even when the real skill is broken.

### Pointer files

Keep the real skills in `.claude/skills`. A script of yours writes a short `SKILL.md` for
each one under `.agents/skills/<name>/`, with the same `name` and `description` and one
line that sends the agent to the real file. Two rules keep the pointers true:

- **CI runs the script, then fails if its check prints anything:**
  `git status --porcelain --ignored -- .agents/skills`. `git diff --exit-code` is not
  enough: it does not see the pointer of a skill that is new. Without `--ignored`, the check
  passes when a `.gitignore` line hides the pointers, and a new clone has none of them.
- **The script marks each pointer it writes, and changes no file without its mark.** The
  mark is the first line with text after the frontmatter's closing `---`, whatever the line
  endings, such as
  `<!-- written by scripts/skill-pointers.sh: edit .claude/skills/<name>/SKILL.md -->`. It
  counts only in the folder it names: someone who starts a skill of their own from a copied
  pointer copies the mark too, and that file is theirs. So the script deletes the pointer of
  a skill that is gone, and leaves a skill that someone wrote there by hand. To keep text of
  your own in a pointer's file, take the mark out.
  - **A name used twice.** If `.agents/skills/<name>/SKILL.md` has no such mark and the
    folder name `<name>` is also in `.claude/skills`, the script leaves that file, still
    writes and deletes the others, prints every such path and exits non-zero, so CI fails
    until a person settles it. A pointer from before the script marked them, or one moved
    here with its renamed skill: delete it and run the script again. A skill of its own:
    rename or remove one of the two. An old unmarked pointer whose skill is gone is not
    listed: delete it by hand.
  - **Whole copies.** If you copy whole skills for each host instead, the mark in a copy's
    `SKILL.md` marks its whole folder as the script's, so the script also deletes a file
    there that the real skill no longer has. A file you add there is deleted too.

### A plugin of your own

A folder in your repository can be a plugin, and the repository its marketplace:

```text
.claude-plugin/marketplace.json                   catalog for Claude Code
.agents/plugins/marketplace.json                  catalog for Codex
tools/team-skills/.claude-plugin/plugin.json      manifest for Claude Code
tools/team-skills/.codex-plugin/plugin.json       manifest for Codex
tools/team-skills/skills/release-notes/SKILL.md   the skill, once
```

The catalog for Claude Code names the plugin and its folder:

```json
{
  "name": "your-team",
  "owner": { "name": "Your team" },
  "plugins": [{ "name": "team-skills", "source": "./tools/team-skills" }]
}
```

Its manifest needs little more than a name. It has no `version` on purpose: see the last
point of this section.

```json
{ "name": "team-skills", "description": "Skills of this project" }
```

For the two Codex files, copy the shape of this kit's own
[catalog](../.agents/plugins/marketplace.json) and
[manifest](../plugins/python/.codex-plugin/plugin.json), and leave out the manifest's
`version`. Codex's documentation still
supports this manifest, recommends a `plugin.json` at the plugin's root for new plugins, and
says that the Claude Code form is accepted too (all unverified). Then, from the repository
root:

```sh
claude plugin validate .
claude plugin marketplace add ./
claude plugin install <your-plugin>@<your-marketplace> --scope project
```

Here that is the plugin `team-skills` from the marketplace `your-team`. Commit the
`.claude/settings.json` this writes. Each teammate then runs the last two lines once in
each clone. On Codex the steps are `codex plugin marketplace add .` and
`codex plugin add <your-plugin>@<your-marketplace>` (unverified).

- **A local marketplace belongs to a person, not to a clone.** In a second clone or a
  worktree, Claude Code goes on reading the skills of the clone you added last, until you
  run `claude plugin marketplace add ./` there.
- **Give the marketplace a name that no other project of yours uses.** Adding a second one
  with the same name replaces the first, and the first project's plugin stops loading.
- **Do not share a local marketplace through the project's settings.**
  `claude plugin marketplace add ./ --scope project` writes the absolute path of your
  machine's folder into the shared `.claude/settings.json`.
- **For several repositories**, give the marketplace a repository of its own, which each
  person adds by its `owner/repo` name or its git address. The git address was run here
  with a repository on the same machine; a private repository on a host was not.
  [A plugin for the whole company](#a-plugin-for-the-whole-company) has the steps.
- **In a git marketplace, leave `version` out of the manifest, or raise it with every
  change.** Claude Code keeps the copy it installed for as long as the `version` is the
  same, so a teammate would not get an edited skill. With no `version`, each commit counts
  as a new one. To take an update, each person runs
  `claude plugin marketplace update <your-marketplace>`, then
  `claude plugin update <your-plugin>@<your-marketplace> --scope <scope>`, with the scope the
  plugin was installed at (`user` unless you named another). A marketplace added from a local
  folder is read in place and needs neither. The Codex commands are under
  [When the base plugin changes](#when-the-base-plugin-changes).

### A plugin for the whole company

When several teams need the same rules and skills, keep them in one plugin repository of the
company's own. It is a marketplace, as in [A plugin of your own](#a-plugin-of-your-own), with a
repository to itself. It holds a **base plugin**, which everybody installs beside this kit's packs,
and any optional plugins that only some teams want. Do not fork the kit for this: the two
marketplaces sit side by side, and each updates on its own. What belongs here, in a team's
repository or in one service is in the README's
[Company, team and service](../README.md#company-team-and-service).

**How verified this is.** The commands were run on 2026-12-24 with Claude Code 2.1.357 in a clean
configuration, with git sending the example address to a repository on the same machine. **A plugin
repository on a real private git host was never run here:** creating it, giving people access to it
and installing from it are unverified. So is every Codex step.

**The order is from the top down.** The company does its part once
([below](#the-company-once)). Then each team's lead installs the kit's packs and the base plugin, sets the
team project up, publishes and shares it, and sends each member the sentence that joins it, with the team's
kit release, its pack names and the install command of each plugin of yours
([all the steps](working-as-a-team.md#set-up-publish-share-and-join)). Each member installs the same
plugins, then joins with that sentence.

#### What belongs on which level

The README's [table of the three levels](../README.md#company-team-and-service) says what belongs on each,
where it lives and who changes it. Put a rule on the lowest level that covers everybody who needs it.

```mermaid
flowchart LR
    kit["This kit's packs"] -- "each person installs them" --> session["A session in one service"]
    base["Company · the base plugin"] -- "each person installs it" --> session
    team["Team · the team block in the team folder's CLAUDE.md"] -- "loads in the team folder and below it" --> session
    service["Service · its own AGENTS.md"] -- "loads in that service" --> session
```

How a change reaches people:

- **Company:** each person updates the plugin, or has turned auto-update on.
- **Team:** the lead runs workspace mode again when the team rules change, and pushes, by a pull request once the
  team project is on its host. Each member pulls. In the specs layout their agent also rewrites the team
  folder's `CLAUDE.md`. The team lead approves a change to the rules, the map or the kit's release; a doc's
  owner or another member approves the rest.
- **Service:** with the service's code, on the next pull.

**Outside a monorepo, a skill that one team shares goes in a plugin** that each person installs at the default
scope, `user`, such as an optional plugin in the company's repository. A team with no such repository can make
one the same way. A skill in the team folder's `.claude/skills` does not load in a service that is a repository
of its own: [Claude Code's documentation](https://code.claude.com/docs/en/skills) says it looks in parent
folders only up to the repository root. In a monorepo the root's `.claude/skills` serves every folder in Claude
Code; Codex reads `.agents/skills/<name>/` ([both hosts](#8-your-projects-own-skills-on-both-hosts)).

#### The company, once

Create an empty private repository on your git host and give every developer read access to it
(unverified). Then write three files in an empty folder on your machine:

```text
.claude-plugin/marketplace.json                     the catalog
plugins/company-base/.claude-plugin/plugin.json     the base plugin's manifest
plugins/company-base/skills/error-format/SKILL.md   a skill that every team gets
```

The catalog names the marketplace and each plugin in it. An optional plugin is one more entry, with
a folder of its own under `plugins/`:

```json
{
  "name": "your-company",
  "owner": { "name": "Your company" },
  "plugins": [{ "name": "company-base", "source": "./plugins/company-base" }]
}
```

The manifest has no `version`, on purpose:

```json
{ "name": "company-base", "description": "Rules and skills every team uses" }
```

The skill holds one company rule, for example which fields every API error returns. A `SKILL.md`
opens with its `name` and `description` between two `---` lines, and the rule follows. In Claude
Code the description tells the agent when to load it. Codex by default shows its model only the
name and location ([more](../README.md#in-codex-name-the-skill-you-want), unverified), so choose a
name that says what the rule is about. The Skill Authoring pack's
`/lemmi-ai-kit-skill-authoring:skill-creator` helps you write one.

**In the plugin, write a company rule as a skill, not as a `CLAUDE.md`.** Claude Code does not load a
`CLAUDE.md` that a plugin holds. A rule that every session must read can go in your organisation's
managed `CLAUDE.md` instead
([Claude Code's documentation](https://code.claude.com/docs/en/memory); not run here). For a
rule that must hold every time,
[the plugin documentation](https://code.claude.com/docs/en/plugins/components#skills) says to use a
hook.

Check the files and push them, with your repository's address in place of the example one:

```sh
git init -b main
claude plugin validate .
git add .claude-plugin plugins
git commit -m "Add the company base plugin"
git remote add origin https://git.example.com/your-company/company-plugins.git
git push -u origin main
```

The check passes with warnings. One asks for a `version`: leave it out. For Codex, also add
`.agents/plugins/marketplace.json` and, in the base plugin's folder, `.codex-plugin/plugin.json`, as
[A plugin of your own](#a-plugin-of-your-own) describes them, and commit and push both (unverified).

#### Each lead and each member

Install the kit's packs with the README's [install commands](../README.md#claude-code), then the
base plugin:

```sh
claude plugin install company-base --marketplace https://git.example.com/your-company/company-plugins.git
```

The command adds the marketplace, then installs the plugin from it. By Claude Code's documentation
it needs version 2.1.292 or later.

- **Keep the default scope, `user`.** The plugin then loads in every folder on that person's
  machine, their own projects included. Installed with `--scope project` in the team folder, it did
  not load in a session started in a service repository inside that folder. A service's worktree
  outside the team folder got nothing from the team's files, so there the plugin is the only shared
  level. All three were measured on 2026-12-24 with Claude Code 2.1.357, in non-interactive sessions.
- **Sign in to your git host first.** By
  [Claude Code's documentation](https://code.claude.com/docs/en/plugins/host-marketplace#grant-access-to-a-private-marketplace),
  it runs git with prompts turned off and uses the sign-in your machine already holds. On GitHub the
  short form `<owner>/<repository>` works in place of the address. Neither was run here with a
  private repository (unverified).
- **On Codex,** run `codex plugin marketplace add` with the repository's address after it, then
  `codex plugin add` with company-base@your-company after it (unverified).

The lead then runs `/lemmi-ai-kit-core:kit-setup workspace` in the team folder or the monorepo, and
each member joins the team project: [Working as a team](working-as-a-team.md) has both.

#### When the base plugin changes

A change is a commit in the plugin repository. Review it as you would review code: it changes what
every developer's agent reads, and a hook in the plugin runs on their machines. It reaches a person
when they run these and start a new session:

```sh
claude plugin marketplace update your-company
claude plugin update company-base --scope user
```

- **With a fixed `version` in the manifest, an edit stays hidden.** In the run, the second command
  answered that the plugin was already at the latest version, and the old text stayed.
- **A person can turn auto-update on** for this marketplace
  ([the host's instructions](https://code.claude.com/docs/en/plugins/install#turn-auto-update-on-or-off-for-a-marketplace)),
  and an administrator can require the marketplace and its plugins on every machine through
  [managed settings](https://code.claude.com/docs/en/plugins/org). Neither was run here.
- **On Codex,** run `codex plugin marketplace upgrade` with your-company after it, then
  `codex plugin add` with company-base@your-company after it again, and start a new session
  (unverified). [Its documentation](https://learn.chatgpt.com/docs/developer-commands) says that the
  first command refreshes the marketplace, and does not say whether installed plugins follow.

#### Which rule wins when two levels disagree

In Claude Code, do not count on either one winning. Codex has an order, for the files it reads.

- **Claude Code** joins the instruction files it finds, from the highest folder down to the one you
  started in, and none replaces another. When two instructions contradict each other, it may pick
  one arbitrarily ([its documentation](https://code.claude.com/docs/en/memory)). The pages read for
  this guide give a plugin's skill no rank above or below those files. By default an `AGENTS.md` is
  read by itself only where no `CLAUDE.md` sits in your folder or above it. So below a team folder,
  a service needs the one-line `CLAUDE.md` (`@AGENTS.md`) that workspace mode prints, or its own
  rules do not load at all.
- **Codex** joins the `AGENTS.md` files from the project root down to the folder you started in, and
  a file closer to that folder overrides the ones before it
  ([its documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md), not run here).
  The project root is usually the git root. So by default a session started in a service repository
  does not read the files of the team folder above it, and no team rule reaches it that way.
  [Working as a team](working-as-a-team.md#codex) has two ways to reach the team's `AGENTS.md`, both
  unverified; neither brings the rules in `.ai/team-rules.md`.

So keep each rule on one level. When one service needs an exception, say in its `### Project rules`
which rule it replaces and why. When most services need the same exception, change the rule instead.
Do the same inside one `AGENTS.md`, where a rule of yours disagrees with one of the kit's. This takes
the contradiction out of the text. How often a session then follows your rule was not measured.

#### What the kit does not know about it

`.ai/team-kit.toml` can name a company plugin in its `packs` list, by its bare name: with
`@<marketplace>` after it the kit leaves that name out and says so. The kit does not know where
the plugin comes from. The release check and a member's join name it apart from the kit's packs and
print no command that installs it, so the lead tells the members to install it.
[Working as a team](working-as-a-team.md#set-up-the-lead) says how.

### Names

Claude Code puts a plugin's skills under the plugin's name, as in
`/lemmi-ai-kit-core:kit-setup`, so a skill of yours with the same name as one of the kit's
still loads beside it. Codex does not merge two skills with one `name` and can list both
(unverified), so give your skills names the kit does not use.

---

## What is not built yet, and what is not verified

Collected honestly, because a guide that quietly routes around its own gaps
wastes your afternoon.

### Not built

| Gap | What it means for you |
|---|---|
| **Pack authoring assumes a clone** | The template, the `new-pack` command and [the authoring document](authoring-a-pack.md) all exist. What the document does not carry is the contents of the files it asks you to create, so it reads as a checklist next to a checkout rather than a standalone spec. The assumption is hard: `new-pack` exits non-zero outside a git checkout. Fine if you are working from a clone; a wall if you are not |
| **A pack served from a private repository is untested** | [Section 8](#a-plugin-of-your-own) walks through a plugin of your own from a local folder on Claude Code, and [a plugin for the whole company](#a-plugin-for-the-whole-company) from a git address that led to a repository on the same machine. Serving either from a private git host should work, because both hosts document it, but nobody has run it here |
| **The kit does not install a company plugin** | `packs` in `.ai/team-kit.toml` can name your company's base plugin, and the release check and a member's join print the name, but no command that installs it. The lead tells members to install it: see [Working as a team](working-as-a-team.md#set-up-the-lead) |
| **No Go, TypeScript or Rust conventions pack** | Those languages use project rules or a contributed language pack. See [C](#c-your-language-has-no-pack) |
| **No pre-merge review of contributed packs** | The path itself is now documented — see [CONTRIBUTING.md](../CONTRIBUTING.md) for where a pack goes, how first-party packs are named, and what to do about a merged pack that turns out to be harmful. What does **not** exist is a review bar: **merged does not mean vetted.** Since a skill is instructions an agent follows — and can direct shell commands inside whoever installs it — read a third-party pack before you install it, exactly as you would a dependency |
| **No guided onboarding interview** | `kit-setup` does the *detection* half well — it reads your manifests, lockfiles and CI. It does not yet do the *interview* half: asking you about your project, your existing conventions, and your architecture, then producing a project map and derived conventions from your actual code. Today you get detection plus whatever you write into `### Project rules` yourself |

### Not verified

| Gap | What it means for you |
|---|---|
| **The Codex route for a team project** | Codex was not run for any team step. A Codex session started in a service reads only that service's `AGENTS.md`: Codex's project root is the nearest `.git`, and a committed setting cannot change that. The two routes, starting Codex in the team folder (parent layout) or a member's own `project_root_markers` setting, come from Codex's documentation and source. Codex never reads `CLAUDE.md`, so it never gets the team block; a Codex member reads `.ai/team-rules.md`. The Codex command to move a release (`--ref <tag>`) is unverified too. See [Working as a team](working-as-a-team.md) |
| **Publishing and sharing on a real git host** | Publishing and sharing a team project have GitHub commands and generic web steps. Their `git` and kit commands were run with a local repository standing in for the git host. On GitHub, creating a private repository for an organisation, reading it back and pushing to it were run on 2026-12-23, and joining from it on 2026-12-26, by one person on one Mac. GitHub's commands for sharing were not run on GitHub. For a change to a task or a doc, the commands that read were run on GitHub on 2026-12-25, and the one that opens a pull request, in its printed form, on 2026-12-26; the one that asks for a review was not. The roles and steps for GitLab, Azure DevOps and Bitbucket come from each host's documentation and were not run. Each git-host step the kit prints that was not run on that host before the release says "unverified" on its own line |
| **Team projects on Windows** | Team setup, the team block, the clone plan and the monorepo service folders were built and run by hand on macOS only. On Windows only the test suite runs them, in CI's portability report, which reports and never gates |

If you hit one of these, an issue naming your language or framework is the most
useful thing you can send — it is the signal that decides which pack gets built
next.
