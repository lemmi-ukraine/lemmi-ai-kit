# Switch off, add or change a step

A **step** is one skill of the kit. A **pack** is one plugin with several skills. The [process map](process-map.md) shows them all.

Your host (Claude Code or Codex) switches packs. It hardly switches single skills, so a single step is mostly changed by a sentence in
your own rules, and Claude or Codex can overlook a sentence. This page says for each way how strong it is.

**How far this was tried.** Claude Code: run on 2.1.357 with test plugins, without a model. Codex: read in its documentation and in the
source of 0.180.0; only the lines that switch one skill off were run, with a test plugin. Start a new session after each change.

## Which way for which wish

| I want to | For me | For the team | How strong |
|---|---|---|---|
| switch a whole pack off | one command; on Codex two lines in a file | the same, then commit | the host does it |
| switch one skill off | one line in your settings; on Codex three | the same line in the team's settings; not on Codex | Claude cannot start it; a person who types it still can, except a skill that only Claude starts |
| add a step of my own | two files | two files (one repository), then commit | a sentence |
| have something done whenever certain files change | not alone, only as a sentence | three lines in `.ai/team-kit.toml` ([settings](faq.md#can-i-change-how-the-kit-behaves)), then commit | the closing command shows the sentence each time; that it was done is the agent's word |
| add something to a kit step | one sentence | one sentence, then commit | a sentence |
| put my own skill in place of a kit skill | a skill, a sentence and the "off" line | the same, then commit | the kit's skill is stopped (for a team: not on Codex); that yours runs is a sentence |

Sentences go here:

| | Claude Code | Codex |
|---|---|---|
| team, one repository | `AGENTS.md`, under `### Project rules` | the same file |
| team, several repositories | `.ai/team-rules.md` of the team project; then the lead runs `kit-setup workspace` again and commits, because a session reads only the copy that this makes ([everyday work](working-as-a-team.md#everyday-work)) | each member reads that file before starting work ([Codex](working-as-a-team.md#codex)) |
| me, everywhere | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` |
| me, this project only | `CLAUDE.local.md`, if the project has a `CLAUDE.md`. Without one, this file stops Claude Code from reading `AGENTS.md` | no such file |

## Switch a pack off

Core cannot go alone: Learning, Orchestration, Skill Authoring and Prior Art need it and do not load without it. Switching Core off also switches
off its hooks and its file search, so nothing stops an agent from removing entries from your lesson files any more
([FAQ](faq.md#how-do-i-remove-the-kit-from-a-project)).

**Claude Code**

```sh
claude plugin disable lemmi-ai-kit-research@lemmi --scope local     # me, this project
claude plugin disable lemmi-ai-kit-research@lemmi --scope project   # the team: commit .claude/settings.json
```

If you installed the pack with `--scope local`, the team's line stops with an error: write
`"enabledPlugins": { "lemmi-ai-kit-research@lemmi": false }` into `.claude/settings.json` yourself, which is what the line writes, and
use the `local` line for you.

`enable` in place of `disable` switches it on again. Your own file for the project (`local`) wins over the team's file, and the team's file
wins over your general settings. The team sees it on that person's computer: in `claude plugin list --json` a pack that the team's file switches
off then has `"enabled": true` and `"projectEnabled": false`. A pack that the team's file does not name shows the same two values, so read the
list beside that file. The plain list says only "enabled". Keep `--scope` on each line, also where Claude Code suggests a command without it:
without it, the change can go into the file your team shares ([FAQ](faq.md#how-do-i-remove-the-kit-from-a-project)).
Where Core is installed for one project only, commit the line with `false` before your members update: the update can write `true` into a
person's own file, and that wins.

**Codex** (not run here): the team writes this into `.codex/config.toml` in the repository. It counts only for a person who trusts the project:

```toml
[plugins."lemmi-ai-kit-research@lemmi"]
enabled = false
```

One person writes the same into `~/.codex/config.toml`. If both files name the pack, the team's wins.

## Switch one skill off

**Claude Code.** Add the skill's full name to the settings file: `.claude/settings.json` for the team, `.claude/settings.local.json` for you
in this project, `~/.claude/settings.json` for you everywhere.

```json
{ "permissions": { "deny": ["Skill(lemmi-ai-kit-research:parallel-deep-research)"] } }
```

- Claude can no longer start the skill. A person can still type it, and it stays in the list of skills. Not so for a skill that only
  Claude starts, with `user-invocable: false` in its `SKILL.md`, such as `plan-critic`: with the line set, nobody can start it.
- No other settings file lifts the line. If the team sets it, it holds for everybody: this is the nearest thing to a lock today.
- A line with a full name that does not exist does nothing, and nobody tells you. When a skill moves to another pack, keep the old line and add one
  with the new name: which name is right can depend on the versions a person has.
- The short name works too, `Skill(parallel-deep-research)`, wherever the skill lies. It then also stops a skill of your own with that name.
- A skill can also read the files of another one, and the line does not stop that. The map lists the skills that a workflow runs, not the
  files a skill reads.
- The line does not stop Core's session counter, because the counter is a hook, not a skill: `collect = false` in `.ai/kit-usage.toml` of the
  folder whose ledger takes the sessions switches it off ([the session counter](../plugins/core/README.md#the-session-counter)).
- `skillOverrides` does not work for the skills of a plugin.

**Codex.** One person adds these lines to `~/.codex/config.toml`:

```toml
[[skills.config]]
name = "lemmi-ai-kit-learning:session-retrospective"
enabled = false
```

A team cannot do that; it writes a sentence.

**Better not off:** `post-task-review` and `task-learnings`. Without them no task gets its closing check, and no lesson is saved.

## Add a step of your own

Two files. The example is a legal check before a release.

**1. The skill**, `.claude/skills/legal-check/SKILL.md` (for you alone: `~/.claude/skills/legal-check/SKILL.md`). It begins with these two
lines, between two lines of `---`:

```yaml
name: legal-check
description: Checks a release for new personal data, new licences and changed terms. Use before a release goes out.
```

Below them stand the steps in plain sentences:

```markdown
1. List what changed since the last release.
2. For each change, answer: new personal data? a new licence? different terms?
3. Write the answers to `docs/legal/<release>.md`. If one answer is yes, stop and name the person who decides.
```

**2. One sentence** that says when it runs, in the place from the table above:

```markdown
- Before a release goes out, run the `legal-check` skill after `release-readiness`, because a lawyer must see new personal data first.
```

- Name the kit's skill that comes before or after yours, not a number or a phase of the map: those may change.
- Give the skill a name that says what it does and that no kit skill has. Codex by default shows the model only the names, so for Codex write a
  kit skill's full name in the sentence, such as `lemmi-ai-kit-core:release-readiness` ([why](../README.md#in-codex-name-the-skill-you-want)).
- `claude plugin validate .claude/skills` checks the file. If that folder holds a link, run
  `claude plugin validate .agents/skills` instead: through a link a broken skill passes.
- **Codex** reads `.agents/skills/<name>/SKILL.md` instead (for you alone: `~/.agents/skills/<name>/SKILL.md`). For both hosts keep one copy and a link
  ([how](adoption-guide.md#8-your-projects-own-skills-on-both-hosts)): that is one thing more.
- **For several repositories it is more than two files.** The skill goes into [a plugin of your own](adoption-guide.md#a-plugin-of-your-own), which each
  person installs, and the sentence into the team's rules, as the table above says.

## Change a step of the kit

**Add to it.** One sentence that names the skill and what is different, for example: "In `post-task-review`, also check that each new screen
has a German text." If it contradicts a rule of the kit, say which one it replaces.

**Put your own in its place.** Write your skill as above, with a name of its own. Then add the sentence "Use `our-requirements-review`
in place of `requirements-review`", and switch the kit's skill off as shown. Nobody has measured how often Claude then runs yours. On Codex each person
switches the kit's skill off for themselves; a team has only the sentence.

**Put a whole pack in place of the kit's.** Switch the kit's pack off and your own plugin on.

Do not edit the files of an installed pack. The next update overwrites them.

**When two sentences disagree,** Claude Code has no fixed order between yours and the team's. In Codex the file nearer to your folder wins. So
write in your sentence which one it replaces.

## Change the kit itself

A new skill, a changed one or one that goes away is a pull request to the kit: see "Adding a skill" in
[CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-skill). A new skill gets its phase there, and so its place on the map.

## What does not work yet

- **No setting switches a single step off or puts another in its place.** The kit has [a few settings](faq.md#can-i-change-how-the-kit-behaves), for a
  team and for a person, and a lock for them; a step is not among them.
- **No message when a step you chose did not run.**
- **Your own steps are not on the map,** and nothing records that you have filled one of the missing steps.
- **Planning, the reviews of requirements and test cases, the release check, log analysis and the team tools are in Core.** You cannot switch one of these groups off alone.
- **On Codex a team cannot switch one skill off.**
