## Common Pitfalls

### [2026-12-17] A fresh-agent trial run as a native sub-agent is not fresh: the host hands it the parent's instructions, memory and plugins
- **Context**: kit-block-lint, TC-18 (a fresh agent follows kit-setup's refresh on three scratch projects), run in the build on 2026-12-16 as three Sonnet sub-agents of the build session; the review found it (M1) and the close saved the record.
- **Finding**: The three sub-agents' transcripts show the host attached, before the prompt, the workspace's CLAUDE.md and AGENTS.md with the operator's memory index (one reminder of about 470 lines) and the git status (65 lines), and the session's installed plugins were theirs. So the trial watched an agent that had read the workspace's rules, not one with only the skill. No prompt, reply or checksum list was kept at run time; the close recovered them from the sub-agent transcripts under the parent session's folder (`subagents/agent-*.jsonl`) and from the scratch folder, which a cleanup would have removed.
- **Impact**: When a test plan asks for a fresh agent, run `claude -p` with its own `HOME` and `CLAUDE_CONFIG_DIR` (plan its missing login, as hook-coverage-per-host's lesson says), or write "not isolated" into the trial's evidence when it runs. Copy each prompt, reply and checksum list into the spec folder as the run ends, not an account of them.
- **Category**: pitfall
- **Entity**: cc:Agent, LAK-S005
- **Home**: skill:test-planner
- **Enforce-via**: template
- **Verify-at**: plugins/core/skills/test-planner/SKILL.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-17] In a close step, stamp the pack after the post-task review's sibling sweep, not with the reviewer's fixes
- **Context**: kit-block-lint close: review 1's four Minors were applied and Core restamped; the post-task review's sweep of each corrected claim then found the claim of one Minor again in `cli.py`'s module docstring, inside the Core payload, which took a second fix commit and a second restamp.
- **Finding**: `publish-check` blocks a pack changed after the commit that set its version, so every payload fix after a stamp costs another stamp commit. A corrected claim usually stands in a sibling too (a guide row and a module docstring here), and the close review is what finds it.
- **Impact**: In a close step, apply the findings, run the post-task review through Step 7 (grep each corrected claim across docs, skills and docstrings), then stamp once, then the lessons commit and the gates.
- **Category**: convention
- **Entity**: LAK-C005, LAK-S006
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md (the paragraph "When a batch of builders' patches is integrated, set the stamp once, last")
- **Scope**: durable
