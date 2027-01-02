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

## The launch gate

The pack registers one hook, `gate_agent_launch`, in Claude Code only and off by default. In a project
that switches it on, it refuses the first start of a helper or a workflow until the session has loaded
the skills that the project names, such as `orchestrate`, so that the brief, the model and the size of
the wave come from the page and not from memory. In the saved sessions of one project over eleven days,
119 of 175 that started a helper had loaded none of the two skills on handing out work by then.

The switch is `.ai/agent-launch-hook.json`, in the folder the session started in or the nearest folder
above it that holds the file. It is read at every call:

```json
{"enabled": true, "skills": ["orchestrate"]}
```

| Key | Meaning | Default |
|---|---|---|
| `enabled` | `true` switches the hook on | `false` |
| `skills` | The skills to load first; the plugin's name in front may stand there and is not compared | none |
| `ask_before_workflow` | `true` also puts each start of a workflow to you, because one can start many helpers at once; in a headless run, where nobody can answer, it is refused | `false` |

- **A skill counts once it was called** in the session or you typed its name as a command, also when the helper
  stands in the same message. The call counts and not its result, so a name that is not installed holds helpers
  back only until the first try.
- **After two refusals a start goes through,** loaded or not, with one line in the log below: a session without the
  Skill tool, such as a headless one with a short list of tools, could never load a skill. The refusal tells it to
  read the skill's page by its path. Helpers started in one message are refused together, and each of these counts.
- **In doubt the call goes on.** When the hook cannot read the call or the session's record, it refuses
  nothing and writes one line, without a word of the call, to `.ai/tmp/hooks.log` beside the switch file, if
  that folder is there. A switch file it cannot use, and a fault of its own, come as a message to you.
  Without `uv`, or with one too old or broken, the gate does nothing and says nothing. Core's `hook-check` tells
  you: where it does not start, or names a `uv` that is too old, this gate is off too. Do not wait for an error:
  a new session shows one in the terminal alone, and not always (Core's README, "When `uv` does not work").
- **Which project.** Unlike Core's hooks it reads no team map. For a service whose team files stand in a
  repository beside it, and not in a folder above, put the switch file into the service.
- **Where it was seen to work:** see the table. In an editor's chat panel it is unknown whether a
  refusal holds. After switching it on, start one helper there and look for the refusal.

| Claude Code, headless | Claude Code in an editor's chat panel | Codex |
|---|---|---|
| verified 2026-12-31, 2.1.358: in three of three sessions the first start was refused, the session loaded the skill and the same start then went through | unknown | not registered |

Core's `hook-check` command does not try this hook, because it starts the hooks of its own plugin only. The
hook starts through `uv` with Core's launcher, so where that command confirms Core's hooks, the runner works
for this one too.
