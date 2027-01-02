# Lemmi AI Kit Planning

Work before code: an idea becomes a task the team can read, and a larger task becomes a short reviewed spec.

| Skill | What it gives you |
|---|---|
| `product-brief` | your idea with its assumptions challenged, written as a task with the texts a user will see |
| `spec-driven-dev` | for a change of medium size a spec, tasks and a test plan in `.specs/<task>/`, shown to you together; for a large one requirements, design, tasks and a test plan, each shown before the next step. The first document lists the screens that people will see differently |

A small task needs neither.

## What it needs

Requires core 1.6.0 or newer. Claude Code installs it with this pack. On Codex, install and enable
`lemmi-ai-kit-core@lemmi` before `lemmi-ai-kit-planning@lemmi`. The skills run core's commands and read core's pages: set
`KIT_CORE_PLUGIN_ROOT` to core's installed folder: in Claude Code the `installPath` of the enabled `lemmi-ai-kit-core@lemmi` in
`claude plugin list --json`, from the entry without `projectPath`, else from this project's; in Codex the path of
core's `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end. Write that folder
into each command. Never assume that this pack's
root holds core's `src/`.

Without the pack QA, a spec has no test plan: each task says in words what its test must show, and `overview.md` holds a line
`Not run` with the command that installs it.
