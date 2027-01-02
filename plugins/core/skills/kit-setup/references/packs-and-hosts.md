# Optional packs and native installation

Use the host plugin manager. Recommend only capability groups the user needs;
there is no kit selection file, preset engine, or separate installer.

| Plugin | Provides | Prerequisite |
|---|---|---|
| `lemmi-ai-kit-core` | Setup, review of plans and finished work, project learnings | None |
| `lemmi-ai-kit-planning` | Turning an idea into a task, and a larger task into a reviewed spec before code | Core 1.6.0 or newer |
| `lemmi-ai-kit-qa` | Test plans, reviews of requirements and test cases, and what a release has not verified | Core 1.6.0 or newer |
| `lemmi-ai-kit-operations` | Finding a cause in logs, mapping how a flow runs, testing whether a metric means anything | Core 1.6.0 or newer |
| `lemmi-ai-kit-team` | One page with the status of every task of a team, and shared docs checked against the code | Core 1.6.0 or newer |
| `lemmi-ai-kit-learning` | Session retrospective, and saved lessons turned into rules | Core 1.6.0 or newer |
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

**What a committed settings file brings a colleague.** On Claude Code, a `.claude/settings.json` that names the
marketplace (`extraKnownMarketplaces`) and turns packs on (`enabledPlugins`) brings the marketplace with the first session
in the trusted clone, but no pack: each person then installs each pack once there, with `--scope project` (seen in
scripted sessions on Claude Code 2.1.358, 30 December 2026; whether an interactive session offers the install was not seen).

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

## Retire a project's old copy of a skill

A copy under `.claude/skills/<name>/` can hold edits that nobody remembers, and rules, settings and other skills
call it by its bare name. Deleted first, it takes both along. So in this order, and only where the pack that
ships the skill is on for everyone who works in the project:

1. **Find the release it came from.** The nearest one is its origin. In a full clone of the kit, with its tags
   (`git clone https://github.com/lemmi-ukraine/lemmi-ai-kit.git "<kit clone>"`), count for each release the lines in
   which the copy differs; the search prints every release with the smallest number, the newest last. Run it in the
   project's top folder, on Windows in Git Bash:

   ```bash
   for tag in $(git -C "<kit clone>" tag --sort=creatordate); do
     page=$(git -C "<kit clone>" ls-tree -r --name-only "$tag" | grep "/skills/<name>/SKILL.md$") || continue
     lines=$(git -C "<kit clone>" show "$tag:$page" | diff --strip-trailing-cr - ".claude/skills/<name>/SKILL.md" | grep -c '^[<>]')
     printf '%s\t%s\t%s\n' "$lines" "$tag" "$page"
   done | sort -s -n | awk -F'\t' 'NR==1{m=$1} $1==m'
   ```

   Several may tie: take the last line. No line at all, while `git -C "<kit clone>" tag` lists the releases: none of them holds
   a skill of that name, so the copy is a skill of the project, or a renamed one.
2. **List what is the project's own:** each line in which the copy differs from that release
   (`git -C "<kit clone>" show "<tag>:<page>" | diff --strip-trailing-cr - ".claude/skills/<name>/SKILL.md"`), and the same for
   every other file in its folder. A file that the release does not have is the project's own, whole.
3. **Give each of them a place.** The installed skill says the same today, or better: it can go. It does not: it
   becomes an exception of the project ([project-overrides.md](project-overrides.md)). What no sentence can
   carry, a script for example, keeps the copy: it stays as long as it holds something that the plugin lacks.
4. **Move every caller to the full name first,** `lemmi-ai-kit-core:<name>` with the pack that ships it. This finds
   them in this repository, files that git ignores included, and leaves out those that have the full name:

   ```bash
   git grep -nE --untracked --no-exclude-standard "(^|[^[:alnum:]_:-])<name>([^[:alnum:]_-]|$)" -- . ":(exclude).claude/skills/<name>/"
   ```

   It does not look into a folder that is a repository of its own (a team project's services, a submodule): run it
   in each of those too. Read every hit: a common word can stand there as itself. A permission such as `Skill(<name>)` is a caller too, and
   so is a path into the copy's folder. Search the person's own `~/.claude/` and scheduled jobs outside the project as well.
5. **Then delete the copy,** once the person has seen the list of steps 3 and 4 and said yes, in a commit of its
   own. Run the search again, and in a new session check that only the full name is offered.

## A `CLAUDE.md` the scaffold kept

The steps named here are those of [kit-setup](../SKILL.md).

**CLAUDE.md** and **`.ai/`** need no filling — the scaffold already rendered
them. If the user had a pre-existing CLAUDE.md the scaffold kept, offer the kit's
skill index as a marked `skills-index` block instead, unless that `CLAUDE.md` is the
same file as `AGENTS.md` (a symlink or a hard link, which Step 0 accepts): then offer
nothing and say why, since the block would land in `AGENTS.md`, which Codex reads too.
Print the block, never type it:

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit scaffold "$(pwd)" --print-skills-index
```

Take the first case that fits the kept file (a section runs from its heading to the
next heading of the same or a higher level):

- **It already has a `skills-index` block:** Step 5 refreshes it; offer nothing here.
- **Its `## Skills` section is the kit's own rendering**, which its first paragraph
  shows by opening with the printed block's first sentence, *This is a catalog, not an
  installation record.* Offer the block in its place, but first show each list item
  there that names no skill in the kit's full catalog, the `name` of every `[[skills]]`
  table in `${CLAUDE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/manifest.toml` (an installed
  Core ships that file whole but prints only itself and the packs that come with it, so a
  line for another pack's skill, which a `CLAUDE.md` seeded from a clone of the kit holds,
  is the kit's and is replaced, not carried), because a project adds its own skills to this
  section, and `audit-skills` reports a project-local skill missing from it as MAJOR
  registration drift. Compare names as `audit-skills` reads them (an item's first word,
  backticks and a leading `/` removed, the part after its last colon), not whole lines:
  an older kit catalog words a line differently for a skill the kit still ships, and
  that line is replaced, not carried. Carry the shown items over, unless the user drops
  one, directly below the block's end marker under a heading of their own,
  `### Project skills`, written only when an item is carried: there they stay inside the
  section, before any heading that ends it, and a skill the user invokes does not read
  as one of the block's hidden internal skills. `audit-skills` reads the section on to
  the next level-1 or level-2 heading outside a code block, so it still counts them, and
  Step 5 regenerates only the text between the markers, so it never removes them. Show
  the replacement and the carried items as one diff.
- **It has any other `## Skills` section:** show that section beside the block and let
  the user pick: keep it and write nothing, replace it with the block, or add the block
  after it. Nothing of theirs is deleted unless they pick replace.
- **It has no `## Skills` section:** offer to append the block at the end of the file.

Show every write as a diff and make it only on a yes, keeping the file's own line
endings: the printed block has LF line endings only.

## Verify

Read the native plugin inventory after installation. Claude's component inventory
is available with `claude plugin details lemmi-ai-kit-research`; Codex reports
installed and enabled plugins with `codex plugin list`. Verify expected skill files
in the path returned by the host. Installation/update does not refresh an already
running model's skill catalog; use a fresh session for the new groups.
