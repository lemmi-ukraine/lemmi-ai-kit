# Lemmi AI Kit QA

For whoever has to say what is tested and what is not.

| Skill | What it gives you |
|---|---|
| `test-planner` | a test plan from a spec, or a checklist from one ticket, each case with its source; where the tests stand in for somebody else's service, also who has seen the real one do what they claim |
| `requirements-review` | the gaps and contradictions in requirements somebody else wrote, with questions ready to send |
| `test-case-review` | which requirements have no test case, and which cases cannot fail |
| `change-walk` | what somebody who did not build a visible change saw in the running app, at which commit, and what nobody looked at |
| `release-readiness` | go, go with actions, or no-go for one candidate, computed from your own release standard; without one no verdict, only what would go out now |
| `component-stories` | one example for each state of a shared screen part, tested in a real browser, and the states that have none |

A person decides every finding, and no skill posts anything. Which tests a code change needs is core's: the closing review finds
the affected area and runs its tests, also without this pack.

## What it needs

Requires core 1.5.0 or newer. Claude Code installs it with this pack. On Codex, install and enable
`lemmi-ai-kit-core@lemmi` before `lemmi-ai-kit-qa@lemmi`. The skills run core's commands and read core's pages: set
`KIT_CORE_PLUGIN_ROOT` to core's installed folder: in Claude Code the `installPath` of the enabled `lemmi-ai-kit-core@lemmi` in
`claude plugin list --json`, from the entry without `projectPath`, else from this project's; in Codex the path of
core's `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end. Write that folder
into each command. Never assume that this pack's
root holds core's `src/`. The pack Planning is not needed: requirements and cases can come from any tool.
