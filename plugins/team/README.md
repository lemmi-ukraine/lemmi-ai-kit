# Lemmi AI Kit Team

For a team whose services have one [team map](../../docs/working-as-a-team.md).

| Skill | What it gives you |
|---|---|
| `team-progress` | the status of each task, changed by asking, and one page that shows all of them and since when an open one has its status |
| `team-docs` | docs that the whole team shares, checked against the code, and a list of those that are out of date |

Each change is one pull request, after your yes.

## What it needs

Requires core 1.6.0 or newer. Claude Code installs it with this pack. On Codex, install and enable
`lemmi-ai-kit-core@lemmi` before `lemmi-ai-kit-team@lemmi`. The skills run core's commands: set `KIT_CORE_PLUGIN_ROOT` to
core's installed folder: in Claude Code the `installPath` of the enabled `lemmi-ai-kit-core@lemmi` in `claude plugin list --json`, from the entry without `projectPath`, else from this project's;
in Codex the path of core's `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end.
Write that folder into each command. Core's `kit-setup` writes the team map in its workspace mode.
