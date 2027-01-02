# Lemmi AI Kit Learning

Turns saved lessons into rules: the session retrospective, the lesson consolidation and the two
skills they run. Requires core, which saves the lessons with `task-learnings` at every task close,
with or without this pack.

| Skill | What it gives you |
|---|---|
| `session-retrospective` | the mistakes that came back since the last retrospective, or over a period you name, read from your Claude Code sessions, and which kit skills those sessions used |
| `learning-consolidator` | saved lessons turned into rules, skills and docs, after your yes to the plan; for a fault, the sentence that asked for it is changed or deleted, and a new one comes only where none covers the step |
| `consolidation-critic` | a check that no lesson was lost and no rule says too much; the consolidation runs it |
| `hypothesis-validator` | whether an earlier change to the rules did what was expected of it; the consolidation runs it |

Install `lemmi-ai-kit-learning@lemmi` with the host plugin manager. On Claude Code 2.1.331 or newer
an update of core brings this pack along; on an older one, and on Codex, install it once. Skills are
canonical under this pack's `skills/`; do not copy them into a consuming project.

## Core prerequisite and shared checks

Claude declares core as a native plugin dependency. On Codex, install and enable
`lemmi-ai-kit-core@lemmi` before this pack. No custom dependency resolver runs.

The skills run core's checks and core's session reader. Locate core through its installed
`kit-setup` skill and set `KIT_CORE_PLUGIN_ROOT` to that plugin root. Do not use a sibling path
across plugin roots, and never assume that this pack's root holds core's `src/`:

```sh
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --list-entries --project "${KIT_PROJECT_ROOT}"
```

`KIT_PROJECT_ROOT` is the absolute consuming-project directory. Run each command as printed, with
nothing set in front of it.
