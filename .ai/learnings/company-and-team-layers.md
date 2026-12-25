## Common Pitfalls

### [2026-12-24] The public pages promised an instruction precedence that no host gives
- **Context**: company-and-team-layers, writing which rule wins between a company, a team and a service
- **Finding**: The README, the adoption guide and the FAQ had said that a project's rules win over the kit's because they come last in `AGENTS.md`. Claude Code's memory page says that of two contradicting instructions it may pick either one. Only the Codex page gives an order. The sentence had no link and no run behind it, and it was one of the kit's selling points.
- **Impact**: Write how a host loads or ranks instructions only with the vendor page linked beside it, or a run that shows it. Where the hosts differ, say so for each.
- **Category**: pitfall
- **Entity**: none
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: README.md "When two levels disagree"
- **Scope**: durable

## Architecture Decisions

### [2026-12-24] A level that reaches rules may not reach skills
- **Context**: company-and-team-layers, the pages that say what belongs to a company, a team and a service
- **Finding**: A first draft and two reads of it passed "put each rule and skill on the lowest level that covers everybody" without saying where one team's shared skill goes. In a team folder above service repositories, the team block in `CLAUDE.md` loads in a service session, but the folder's `.claude/skills` does not: Claude Code looks for project skills only up to the repository root. A third reader and a fact check found it, as the one Major.
- **Impact**: When a page or a design places something on a level, say for each kind (rules, skills, settings, plugins) how it reaches a session in a nested repository.
- **Category**: architecture
- **Entity**: kit-setup
- **Home**: readme:docs/working-as-a-team.md
- **Enforce-via**: prose
- **Verify-at**: docs/adoption-guide.md "A plugin for the whole company"
- **Scope**: durable
