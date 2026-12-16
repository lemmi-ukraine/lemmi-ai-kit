## Common Pitfalls

### [2026-12-16] A git recipe in a document held only in the repository layouts it was run in: finding the setup commit failed in four others
- **Context**: adoption-docs-exit-own-skills, the FAQ's undo, step 1 (find the commit that setup went in with). The replay ran every printed command, first in a new project only. Review 1 found `git log --oneline -- CLAUDE.md` listing the project's own commit where a `CLAUDE.md` link came before the kit (Major). Review 2 found that its replacement, `git log --oneline --diff-filter=A -- .ai/ai-changelog.md`, lists the project's first commit when the kit went in with it, nothing when `.ai/` is ignored, and a commit of `.ai/` files alone when setup was committed in pieces. The close's own scratch run then showed that last commit holds all 17 files setup writes under `.ai/`, not only the logs that the suggested wording named.
- **Finding**: A recipe that finds "the commit that did X" through a file's history depends on how the reader committed, and each new layout gave a wrong answer: three rounds in a row (two reviews and the close's self-challenge). Running the command proved it runs. It did not prove that it answers the question in the reader's repository.
- **Impact**: Before a git recipe goes into a document, list the layouts a reader can have: setup in one commit, before the first commit, in pieces, a folder git ignores, files that came before the kit, a refresh from an older kit. Run the recipe in a scratch project for each one, built with the kit's own scaffold. Then write which layout the recipe needs and what to do in the others.
- **Category**: pitfall
- **Entity**: kit-setup
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: docs/faq.md
- **Scope**: durable

### [2026-12-16] A hash check of the operator's Claude Code files failed on another session's marketplace refresh, not on the run it guarded
- **Context**: adoption-docs-exit-own-skills, the spec's replay: it hashes the operator's settings, installed-plugin and marketplace files before and after its isolated runs. Its plant run exited 1 twice (at the build and at the close), with every plant caught both times (12 of 12 at the build, 13 of 13 at the close), on `known_marketplaces.json`, while other headless sessions ran with the operator's real configuration.
- **Finding**: Both times the only change was the `lastUpdated` time of the `claude-plugins-official` entry, which a session with the real configuration refreshes on its own. Every replay command ran with a scratch `CLAUDE_CONFIG_DIR` and `HOME` and never names that marketplace, and a re-run with no refresh in its window exited 0 with the same files. A hash cannot tell the run under test from a concurrent writer.
- **Impact**: When an operator-file hash check fails, find out which key changed before you blame the run. Keep a copy of each file from before the run, not only its hash, and compare the parsed JSON. Then re-run, and keep the failed log beside the passing one. A check of this kind should report the changed keys, so that a refresh of an unrelated marketplace reads as one and is never silently exempted.
- **Category**: pitfall
- **Entity**: none
- **Enforce-via**: script
- **Scope**: durable
