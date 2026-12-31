# Lemmi AI Kit Orchestration

Delegation, initiative coordination, branch reviews and stacked-work workflows. Requires core.

Install `lemmi-ai-kit-orchestration@lemmi` with the host plugin manager. Skills are
canonical under this pack's `skills/`; do not copy them into a consuming project.
The skills' script lines start with `uv tool run`, which needs uv 0.5.26 or newer (`uv --version`).

## Core prerequisite and shared checks

Claude declares core 1.4.0 or newer as a native plugin dependency: 1.4.0 is the first release
with the plan board (`board`) that `orchestrate` and `initiative-planner` print. On Codex, install
and enable `lemmi-ai-kit-core@lemmi` 1.4.0 or newer before this pack. No custom dependency
resolver runs.
Check the host inventory before a core-dependent workflow; if core is missing,
report the prerequisite rather than skipping its required steps.

`product-brief` and `spec-driven-dev`, which `initiative-planner` hands work to, are in the pack Planning. **A skill or a page you are sent to is not there?** Its plugin is off or not installed. Write `Not run: <step>. It needs the plugin
<plugin>: claude plugin install <plugin>@lemmi` (Codex: `codex plugin add <plugin>@lemmi`) in your report and go on. Skip
nothing silently. The plugin is the part of a skill's full name before the colon.

Resolve a namespaced skill through the host catalog, then read any named resource
relative to that installed skill. Do not use a sibling path across plugin roots.
For the core support CLI, locate core through its installed `kit-setup` skill and
set `KIT_CORE_PLUGIN_ROOT` to that plugin root. Keep `KIT_PROJECT_ROOT` as the
absolute consuming-project directory and `KIT_SKILLS_DIR` as the skill tree under review:

```sh
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit audit-skills --project "${KIT_PROJECT_ROOT}" --skills-dir "${KIT_SKILLS_DIR}" --fail-on major
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint all --project "${KIT_PROJECT_ROOT}"
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit board "<tasks.md or spec folder>" --project "${KIT_PROJECT_ROOT}"
```

The third line prints each plan's closed, ready and blocked tasks and a `Progress:` line, and
writes nothing.

Run each command as printed, with nothing set in front of it. `--project` names the consuming
project: under `uv --directory` the working directory is core's `src/`, so without it discovery
starts inside the plugin. It stops with exit 2 when no folder above holds `.ai/` or `.git/`, and
otherwise measures the folder above the plugin that does, not the project. Under `--fail-on`, the
skill audit also exits 2 when it found no skill folder under `--skills-dir` (it could not
measure), unless a finding at the threshold has already made it exit 1. A checkout of the kit can run the same
subcommands from its repository root. Installing a plugin does not install a Python package into
the consumer's environment. Never assume the current plugin root contains core's `src/`.
