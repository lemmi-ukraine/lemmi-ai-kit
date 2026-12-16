## Common Pitfalls

### [2026-12-15] A residue sweep built from the words already found left more in the same files, and three readers in a row each found some
- **Context**: orchestration-skill-residue, removing one consumer's names from skills that ship in a public repository.
- **Finding**: The plan's sweep pattern was the list of names found so far. It printed its lines at the base and only two generic ones at the tip, so the criterion read as met. The builder, reading one passage whole, then found a branch pair and a commit id the pattern did not hold, and a fresh reader given the touched files found more: a feature name, a branch name in three table rows, a fragment of a session id and two names in a script's comments, some in passages the same patch had already edited. The completion review, searching by kind of name, then found two folder names in that script's text, after the changelog already said the details were gone. None could match the pattern.
- **Impact**: Treat a pattern of known names as a check that the known ones are gone, never as the search for the unknown ones. Give a reader each touched file whole with the question "which words here could only come from one project?", and name the classes to look for: branch and commit ids, feature names, container and port values, class names, session ids. Then search the whole pack for each new name, because two of these also stood in files the change did not touch.
- **Category**: pitfall
- **Entity**: LAK-S013
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md section "This repository is public"
- **Scope**: durable

## Convention Clarifications

### [2026-12-15] "One worktree each, else a declared file set" reads as a choice between the two, and drops the file set for those who chose worktrees
- **Context**: orchestration-skill-residue, rewriting a ban on worktrees into "the project's isolation rule" at fourteen places in two packs.
- **Finding**: Five of the rewritten places, and the section they point to, said a worktree where the project chooses one, *else* a declared disjoint file set. The planner skill still asked every project for disjoint sets. An agent in a project that chose worktrees would have read that two sessions may edit the same file, and met it as a merge conflict. Each sentence was right alone; the contradiction showed only when one reader compared all the places.
- **Impact**: When one rule is restated in several files, write down what holds in both branches of the choice before editing, and have one reader compare every restated place for a project on each side of the choice. Use "either way" for the part that always holds, never "else".
- **Category**: convention
- **Entity**: LAK-S031
- **Home**: skill:parallel-session-safety
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/parallel-session-safety/SKILL.md section 11
- **Scope**: durable
