## Common Pitfalls

### [2026-12-21] Rewriting one project's "do not flag" rows in general words widens each exemption to every adopter, so each rewritten row needs the limit clause the old one never had
- **Context**: false-positive-table-scrub, the patch review of `pr-review-concise` Step 7, whose table of known false positives sits under "Do not flag these".
- **Finding**: While the rows named one repository's folders and settings, an adopter's reviewer applied them only by analogy. Rewritten in general words, the lint-scope and type-check-scope rows exempt every uncovered path in every repository, so a defect the change itself adds there (a type error that fails at runtime) reads as one not to flag. The plan gave the untracked-file row a closing limit ("an absence the project does not document is still a finding"); the two scope rows got none, and only the reviewer, reading each Pattern cell against the instruction above the table, caught it (one Minor).
- **Impact**: When a scrub generalises an exemption (a known-false-positive row, an allow-list entry), give every generalised row the clause that keeps a real defect reportable, and read each Pattern cell together with the instruction above the table, not only its Why cell.
- **Category**: pitfall
- **Entity**: LAK-S035
- **Home**: skill:pr-review-concise
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/pr-review-concise/SKILL.md section "Known false positives in this codebase"
- **Scope**: durable

### [2026-12-21] A removed-string scan of a scrub patch hits strings the record files held at the base and the generic phrase the new entries quote to say what went
- **Context**: false-positive-table-scrub: the plan's privacy check (fixed strings taken from the removed lines), as the spec writer, the builder and the reviewer each ran it.
- **Finding**: Two kinds of false hit came from the records, not the skill. The records already held a generic folder name from the list at the base, so a whole-file scan of a record reads red before any edit. And the approved changelog entries and sync note quote the deleted lead-in's own label to say it is gone, so the builder's first run read NOT CLEAN on that one string in the added lines and in the message, and the reviewer met the same hit. Neither was an identifier.
- **Impact**: Scan the edited shipped file whole at the tip and the records only through their added lines; before the build, check each candidate string against the planned record text too and drop a generic phrase with a stated reason, so a clean patch does not read red and nobody rewords around a false hit.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md section "This repository is public"
- **Scope**: durable

### [2026-12-21] `pgrep -fl pytest` also lists a peer's shell loop that waits for pytest to end, so a "no other suite runs" check reads a waiting shell as a running suite
- **Context**: false-positive-table-scrub, the builder's wait for a free suite slot before its whole-surface test run, in a worktree beside a peer's release gates.
- **Finding**: A peer's `zsh -c` loop that repeats until `pgrep -f` finds no pytest holds the word pytest in its own command line, so `pgrep -fl pytest` printed it while no suite ran. Matching the program's path (`pgrep -f 'bin/pytest'`) and reading the count told the two apart.
- **Impact**: Check for a running suite by the pytest program's path, not the bare word, and read the printed command lines before treating a match as a suite; a brief that gates a full suite on `pgrep -fl pytest` should say so.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S031
- **Home**: skill:parallel-session-safety
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/parallel-session-safety/SKILL.md
- **Scope**: durable

### [2026-12-21] `cite-check --tasks` quotes every line a plan cites as `path:line` into its reading-task file, so a plan that must not repeat a file's lines cites them in prose
- **Context**: false-positive-table-scrub, the plan of a privacy scrub whose rule was that no identifier from the skill's changed lines appears in the spec folder.
- **Finding**: Each claim that cites something becomes a reading task with the cited lines quoted as they are, so a `path:line` citation of a line that holds an identifier copies the identifier into the review folder the plan was keeping clean. The spec writer cited those lines in prose ("`<path>`, line N"), which the check does not read, and kept `path:line` for lines that are safe to copy.
- **Impact**: In a plan about text that must not spread (a scrub of one project's identifiers), cite the lines to be removed in prose and keep `path:line` for lines that may be copied; the check then verifies only the safe citations, so say which ones it did not read.
- **Category**: pitfall
- **Entity**: LAK-C011
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cite_check.py
- **Scope**: durable

### [2026-12-21] A tree-wide search for each removed string and each kind of sentence fixed finds lines that a scrub author's own scans miss
- **Context**: false-positive-table-scrub, the patch review of a scrub that took one project's identifiers out of shipped text.
- **Finding**: An author's scans cover the file being edited and the places the author already knows of. The reviewer instead searched the whole tree for each string the patch removed and read for each kind of sentence the patch rewrote, and that found lines of the same kind the author's own scans had missed.
- **Impact**: After a scrub of one file, search the whole tree for each removed string and for each kind of sentence rewritten, and add every hit to the follow-up list by file and line before the patch is accepted.
- **Category**: pitfall
- **Entity**: LAK-S035
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md section "This repository is public"
- **Scope**: durable
- **Repeats**: .ai/learnings/orchestration-skill-residue.md: A residue sweep built from the words already found left more in the same files, and three readers in a row each found some

## Pattern Discoveries

### [2026-12-21] A reviewer can check a plan that gives its new lines whole against the diff without running the plan's edit script
- **Context**: false-positive-table-scrub, the patch review, whose brief did not name the plan's edit script.
- **Finding**: The reviewer extracted the plan's fenced new-text blocks and required both directions: every added line of the skill's diff is one of the blocks, and every block is an added line. 11 of 11 matched and no added line fell outside; with `git diff --numstat` and `wc -l` agreeing, the "skill equals the plan's text" criterion had two instruments. The first run crashed on indented code blocks in a later section of the plan and was rerun with a pattern scoped to the new-text section.
- **Impact**: When a plan gives each new line whole, check the patch both ways against the fenced blocks of its new-text section instead of rerunning the builder's script: it needs no file outside the brief and catches an extra line.
- **Category**: pattern
- **Entity**: cc:Bash
- **Enforce-via**: script
- **Scope**: durable
