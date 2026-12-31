# Optional packs and native installation

Use the host plugin manager. Recommend only capability groups the user needs;
there is no kit selection file, preset engine, or separate installer.

| Plugin | Provides | Prerequisite |
|---|---|---|
| `lemmi-ai-kit-core` | Setup, review of plans and finished work, project learnings | None |
| `lemmi-ai-kit-planning` | Turning an idea into a task, and a larger task into a reviewed spec before code | Core 1.5.0 or newer |
| `lemmi-ai-kit-qa` | Test plans, reviews of requirements and test cases, and what a release has not verified | Core 1.5.0 or newer |
| `lemmi-ai-kit-operations` | Finding a cause in logs, mapping how a flow runs, testing whether a metric means anything | Core 1.5.0 or newer |
| `lemmi-ai-kit-team` | One page with the status of every task of a team, and shared docs checked against the code | Core 1.5.0 or newer |
| `lemmi-ai-kit-learning` | Session retrospective, and saved lessons turned into rules | Core 1.5.0 or newer |
| `lemmi-ai-kit-research` | Source planning, ownership and parallel research | None |
| `lemmi-ai-kit-orchestration` | Delegation, initiatives, stacked-work coordination and reviews | Core 1.4.0 or newer |
| `lemmi-ai-kit-skill-authoring` | Research, create and review reusable skills | Core 0.2.0 or newer |
| `lemmi-ai-kit-python` | Python coding and testing conventions | None |
| `lemmi-ai-kit-prior-art` | Analyse an outside repository, agent harness or article against the project and plan what to take | Core 1.4.0 or newer |

Language packs remain optional. A project with another language can use core,
research or orchestration without installing Python conventions. Do not invent
an unavailable language pack.

## Commands

Register the marketplace once. In a local checkout of the kit use `./` for Claude
and `.` for Codex. Git-based registration uses the kit repository URL. Then print
only the installation lines for the chosen groups; all groups means every line.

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

Claude declares core as a native versioned dependency of each pack that needs it. On Codex install or update core first; no custom resolver does it.
Research and Python do not require core. Use the host's native project/user scope
and enable/disable controls instead of copying skills into a project.

## Stay on the team release

A team project records the release its members work on, and the packs, in `.ai/team-kit.toml`
(`release = "<release>"`, `packs = [...]`). Workspace mode's scaffold seeds it at team setup
([workspace-mode.md](workspace-mode.md), step 4); the lead edits `release` to move the team.

**Never move the team to 1.4.0 or an earlier release.** The team project's steps arrived in release
1.5.0, so every machine of the team needs 1.5.0 or later; tags up to 1.3.0 also carry the
interpreter issue that the kit's SECURITY.md describes.

The `status` action of `team-project` compares a member's installed kit with it and, when they
differ, prints the commands below with the team's release and packs filled in. Committed project settings cannot hold
a team to one release on either host, so each member moves their own install, and the move applies
to all of that member's projects: a host keeps one copy of a marketplace per person.

On Claude Code, the steps of the kit's adoption guide, "Stay on a numbered release". They were run
there with a local repository standing in for GitHub; not run again for this page (unverified):

1. Save what `claude plugin list --json` prints in each of your projects: each pack's scope and
   project, and whether it is on. Step 2 erases that record.
2. Outside your projects: `claude plugin marketplace remove lemmi`. It uninstalls every pack and
   forgets whether auto-update was on.
3. `claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit@<release>`
4. Install each pack again with its own scope, from that project's folder for a project or local
   scope, and turn off again what was off:
   `claude plugin install lemmi-ai-kit-core@lemmi --scope <the scope it had>`, one line per pack,
   then `claude plugin disable <plugin>@lemmi` with the same `--scope` for each that was off.

On Codex (unverified: not run on Codex; the `--ref` pin is from Codex's documentation):

```sh
codex plugin marketplace add lemmi-ukraine/lemmi-ai-kit --ref <release>
```

Then start a new session: a running one keeps the packs it loaded.

**The team block on Codex.** Codex never reads `CLAUDE.md`, so a Codex member gets the team map's
pointer and the `Team kit:` line from `AGENTS.md`, never the team block's rules, and reads
`.ai/team-rules.md` instead. A Codex session inside a service reads only that service's
`AGENTS.md`; start it at the team folder, or set `project_root_markers` in your own Codex
configuration (both unverified: not run on Codex). No Codex hook is added for this: a new hook goes
to Claude Code only until it has run on Codex. [team-project.md](team-project.md) gives the Codex
route of each publish, share and join step.

## A set for one role

On Claude Code 2.1.331 or newer, installing or updating core brings its companions along: Planning, QA, Operations, Team and Learning,
but not where core is off, in the project or for the person, when the update runs. There, and on Codex or an older Claude
Code, print the lines of the packs the person needs: core, planning and qa for somebody who builds,
with python in a Python project; core and qa for a tester; team also for each member of a team project. All of them cost no
more context than core did before the split; a pack that nobody uses is switched off, not uninstalled.

## Upgrade from the previously bundled core

Version 0.2.0 moves research, orchestration and skill-authoring out of core. A user
who wants all previously bundled capabilities installs those three plugins too.
Moved skill invocations now use their owning plugin namespace, for example
`/lemmi-ai-kit-research:parallel-deep-research`. Do not leave local duplicates as
aliases for the old core namespace.

## Verify

Read the native plugin inventory after installation. Claude's component inventory
is available with `claude plugin details lemmi-ai-kit-research`; Codex reports
installed and enabled plugins with `codex plugin list`. Verify expected skill files
in the path returned by the host. Installation/update does not refresh an already
running model's skill catalog; use a fresh session for the new groups.
