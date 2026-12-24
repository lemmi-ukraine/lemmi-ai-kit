## Common Pitfalls

### [2026-12-23] When a review step grows, a checklist line nobody edited can start to demand something else, and a reader who knows the main text clears it
- **Context**: review-shebang-lint-and-commands: post-task-review's Step 6 went from the project's lint command to every check command it marks, the test suite included.
- **Finding**: The line under it, "All remaining issues resolved", was not touched. It used to close a lint of the changed files; after the change it closed whole commands, so a repository with one old failing test in a file the change never opened either had that test repaired unasked or could not tick the line. The reader first cleared the question, because `SKILL.md` says to report each command with its result, and found the fault only by asking what the checklist alone tells an agent that works from it.
- **Impact**: When a step takes in more, read every neighbouring line of its checklist as an agent that has only the checklist, on a project where the new part fails for an old reason, and compare the answer with the main text's.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:skill-creator
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/review-checklist.md (Step 6: Linting)
- **Scope**: durable

### [2026-12-23] A first-line pattern for `env` whose name or path part admits an equals sign takes `env SHELL=/bin/bash python3` for a shell script and stalls on a row of assignments
- **Context**: review-shebang-lint-and-commands: the pattern in `review_core.py` that finds a shell script with no extension by its first line, widened in review so that `env -S A=1 bash` counts.
- **Finding**: With `\S+=\S*` for an assignment and `\S*/` for the path before the shell, the path part read `SHELL=/bin/` as a folder, so a Python script got the shell row. The same `\S+` can split `a==` in two places, so the time doubles with each `a== `: 0.04 s at 18 of them, 0.16 s at 20 and 0.64 s at 22, on a line any repository may hold. Taking `=` out of both parts (`[^\s=]+=\S*`, `[^\s=]*/`) fixes both, and 22 take no measurable time.
- **Impact**: In a pattern that reads a file somebody else wrote, leave a part's separator out of that part's own characters, and give a widened pattern two controls the finding did not name: the nearest line that must still not match, and a long repeat of the new part before a mismatch.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:python-conventions
- **Enforce-via**: test
- **Verify-at**: tests/test_review_core.py (test_an_extensionless_shell_script_gets_its_own_row_and_no_tool)
- **Scope**: durable

### [2026-12-23] What post-task-review's Step 6 runs is also what every Standard phase gate of spec-driven-dev runs, because the gate names the steps by number
- **Context**: review-shebang-lint-and-commands: the blast radius of a change to one step of one skill.
- **Finding**: `spec-driven-dev` sends its Standard gate to steps 1–6 of `post-task-review` in its `SKILL.md` and in `references/phased-execution.md`, and its Full gate to the whole review. A search for the step's own words misses `SKILL.md`, and in `references/phased-execution.md` it hits the Light gate's lint command and a copy of the step's title, not the lines that send a gate to the skill. So a Step 6 that runs the test suite makes each Standard or Full gate run it with no line changed there.
- **Impact**: Before changing what a numbered step of post-task-review does, search the packs, in any letter case, for `steps 1.6` and for the step's number beside the skill's name, and name the workflows found in the changelog entry's Affected workflows line.
- **Category**: pitfall
- **Entity**: LAK-S006, LAK-S004
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/phased-execution.md (Standard Gate)
- **Scope**: durable

### [2026-12-23] `git apply` run from a subfolder skips every path outside it, prints nothing and exits 0, so a check of a patch there passes whatever the patch holds
- **Context**: review-shebang-lint-and-commands: checking that a saved patch applies, and that it is in place.
- **Finding**: From a sibling folder of the patched file, `git apply --check`, `git apply -R --check` on a tree that never had the patch, `--numstat` and the apply itself all exited 0 with no output, and the file did not change. From the root, the same reverse check exits 1 with "patch does not apply" (git 2.54).
- **Impact**: Run it as `git -C <root> apply ...`, and fire the reverse check at the unpatched base first: it must exit 1 before its 0 counts.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md (Git refs and clones)
- **Scope**: durable

### [2026-12-23] `uv pip install -e .` in a scratch copy, with the project's own environment active, points that environment at the copy, so the original's tests then run the copy's code
- **Context**: review-shebang-lint-and-commands: running a project's install command in a second copy of the project, to run its checks there.
- **Finding**: After the install in the copy, `import` in the original checkout, with the original's own interpreter, returned the copy's module. A red suite can turn green that way, and once the copy is deleted the import fails. `uv sync` in the copy made the copy's own `.venv` and left the original as it was.
- **Impact**: In a scratch copy, make the environment first and clear `VIRTUAL_ENV`, or use `uv sync`; afterwards print the package's `__file__` from the original checkout before trusting any run there.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md (Load and disk)
- **Scope**: durable

### [2026-12-23] The agent shell's `grep` refuses a pattern with bounded context on both sides of an alternation, and a count piped from it reads 0
- **Context**: review-shebang-lint-and-commands: comparing how often a few phrases stand in two versions of a file, with some text around each.
- **Finding**: `grep -o -E '.{0,60}(a|b|c).{0,60}'` stops with "exceeds complexity limits" and exit 2, because that `grep` is ugrep; with `| wc -l` behind it every input counts 0, the version that holds the phrases included. `/usr/bin/grep` ran the same pattern. Only the control that had to be above zero showed it.
- **Impact**: Call `/usr/bin/grep` for a pattern with `{0,n}` context, read the exit code before the pipe, and count a version known to hold the phrase first.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md (The Mac agent shell)
- **Scope**: durable

### [2026-12-23] A skill's sync note in `docs/upstream-sync.toml` is one line of text, so a search by line reports its old words as new, and two branches that add to one note always conflict
- **Context**: review-shebang-lint-and-commands: showing that a patch adds none of a list of phrases, and trying its merge with another open branch.
- **Finding**: The patch appended seven sentences to the note, so the whole note came back as an added line and an old phrase in it as a new hit; compared match by match, the counts were equal (4 and 4). A trial merge with a branch that had added to the same note gave one conflict there, both sides appending at the same place.
- **Impact**: Compare matches (`/usr/bin/grep -o` with a little context) and not lines when a file holds long lines, and tell whoever merges that the note's conflict keeps both additions.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/upstream-sync.toml (the post-task-review row)
- **Scope**: durable

### [2026-12-23] A script compared at two commits needs its whole skill folder on both sides: copied out alone, `review_core.py` exits 2 where the same code in place exits 0
- **Context**: review-shebang-lint-and-commands: two readers, one after the other, ran the base's script beside the patched one.
- **Finding**: The script reads its sample matrix from the skill's `references/`, so a copy of the one file reports the documentation matrix as not checked and exits 2. Beside the patched script in its folder that reads as a changed exit code. Both readers hit it.
- **Impact**: Export the skill's folder at each commit (`git archive <commit> <skill folder>`) and run the script inside it; a difference in the exit code is first checked against the NOT CHECKED lines.
- **Category**: pitfall
- **Entity**: LAK-S006, cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_core.py (sample)
- **Scope**: durable

### [2026-12-23] A test count written into a plan as a pass value goes stale when the base moves, and only the collected ids say whether the difference is the patch's
- **Context**: review-shebang-lint-and-commands: acceptance checks that quoted counts measured on an earlier commit than the one the work forked from.
- **Finding**: `-m whole_surface` was 350 in the plan and 383 in the build. The ids listed by `--collect-only` on both commits showed 33 added, none removed, all in one test module that had landed between them, so none was the patch's.
- **Impact**: Give the command and what it must show, not a total; where a total is needed, name its commit, and settle a difference by comparing the two id lists.
- **Category**: pitfall
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md (Tests that read every shipped file)
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] A rule that sorts commands by what they do to the machine cannot place `uv run`, `npm run` or a make target; let the project's own words mark the checks
- **Context**: review-shebang-lint-and-commands: which commands of a project's Commands section a completion review may run by itself.
- **Finding**: The first wording left out any command that "installs, rewrites files or serves". `uv run` syncs the environment before every run, a linter writes a cache, and `npm run lint` or `make check` says nothing of what it starts, so the rule read strictly ran nothing and read loosely ran anything. What held in review was the reverse: a command counts as a check only when the section's words say so, a target is read down to the tools it starts, a cache git ignores and the runner's own sync do not count as effects, and a suite that starts containers or reaches a network needs the project's word that this is safe unattended.
- **Impact**: Write such a rule from the purpose the project states, then list the effects that forbid a run and the ones that do not count, and try it on a wrapper (`make check`), a runner (`uv run`) and a section with no labels.
- **Category**: convention
- **Entity**: LAK-S006
- **Home**: skill:skill-creator
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/review-checklist.md (Step 6: Linting)
- **Scope**: durable

### [2026-12-23] An acceptance check belongs at the step where all its inputs exist: one that expects every changed file, placed where half of them are written, stops a builder who follows the plan to the letter
- **Context**: review-shebang-lint-and-commands: ordering the acceptance checks of a plan whose files arrive in several steps.
- **Finding**: The draft ran the check on the set of changed files at a step where four of its seven files existed. A builder told to stop at any difference would have stopped there on a correct tree.
- **Impact**: For each acceptance check name the step after which it must hold, and read the builder's steps once in order, asking at each check which files exist by then.
- **Category**: convention
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/plan-critic/references/review-dimensions.md
- **Scope**: durable
