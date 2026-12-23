## Common Pitfalls

### [2026-12-23] A scan with several matching methods vouches only for the methods the run used, and the plan's evidence had run one mode of two
- **Context**: neutral-worked-examples, a rewrite of worked examples whose plan gated on its own term scan, in a whole-tree mode and an added-lines mode.
- **Finding**: The joined-text method, which reads a file's text with every separator taken out, ran only in the added-lines mode. The plan was approved on whole-tree runs that read 0, and the first added-lines run came after the builder's commit: 2 of the plan's approved new lines hit. Two lines were reworded, and the branch was built again from its base, because a fix on top would have left the first wording in a commit that a push sends. The second build ran the added-lines mode on the staged tree (`git write-tree` prints a tree the scan can diff) before the commit, and `HEAD^{tree}` equal to that tree tied the scan to what was committed.
- **Impact**: List a scan's methods against its modes, and run every mode over the plan's new text before the plan is approved. In the build, run the added-lines mode on the staged tree and compare its id with the commit's tree: a hit found after the commit costs a rebuild.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S004
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: docs/working-on-the-kit.md section "Scanning before a push"
- **Scope**: durable

### [2026-12-23] A scan that hashes runs of words matches a term only in the separator form it was hashed in, so its planted control must hold the other forms too
- **Context**: neutral-worked-examples, plan-critic run 2 on a scan that keeps its term list as hashes, so that the list itself names nothing.
- **Finding**: The control plant was the original lines, so every control fired while the snake_case form of a term passed both the line method and the joined method (the underscore counted as a word character), and a term split across two lines passed the whole-tree mode. The fixed scan builds four variants from each plant (spaces as underscores, wrapped over lines, a word cut in two at a line end, quoted fragments) and fails when a variant has no hit.
- **Impact**: Fire a term scan at variants of each planted line, not only at the line as it was found, and make a variant with 0 hits a failed run. State the claim as "gone in these forms", never "gone".
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S013
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: docs/working-on-the-kit.md section "Scanning before a push"
- **Scope**: durable

### [2026-12-23] Renaming the text in a clean test probe can leave the guard nothing to hold back, and the test stays green
- **Context**: neutral-worked-examples, the patch review of a one-line rewording in the clean probes of `tests/test_consolidation_text.py`.
- **Finding**: The guard there is a pattern plus a filter: the pattern finds a file name, and the filter keeps a table cell from counting as a command. The old clean probe matched the pattern, so only the filter kept it clean. The reworded probe no longer matched the pattern, so it would have passed with the filter removed. The suite, the lint and the builder's checks were green; the reviewer found it by running the pattern alone over each clean probe.
- **Impact**: After any edit to a clean probe, run the pattern under test over it alone: it must still match, so that only the filter keeps it clean. Where the guard allows it, have the test assert that match.
- **Category**: pitfall
- **Entity**: cc:Edit
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_consolidation_text.py (`_BUFFER`, `_buffer_on_a_shell_line`)
- **Scope**: durable

### [2026-12-23] A mutant that flags everything turns a loop of clean probes red at the first probe, so it cannot show that a later probe guards its case
- **Context**: neutral-worked-examples, the read of the fix that put a clean probe back in reach of its filter.
- **Finding**: With the filter removed altogether, the test failed on the old text and on the fixed text alike, each time on whichever clean probe matched first. A mutant that lets through only the case in question (a table row counted as a command) passed on the old text and failed on the fixed one, at the changed probe: that pair is the proof.
- **Impact**: To prove one probe of a loop, mutate the filter for that probe's case alone, run it on the text before and after the fix, and read which probe the failure message names.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md section "Mutants and planted controls"
- **Scope**: durable

### [2026-12-23] An edit script that calls an edit "already applied" when its new text sits anywhere in the file skips a block another task changed
- **Context**: neutral-worked-examples, plan-critic run 2 on a script that finds each old block by its hash and replaces it.
- **Finding**: With the old block found 0 times, the script looked for the new text in the whole file and reported `already`, exit 0. A planted case, the old block altered and the new text elsewhere in the file, was skipped with a clean exit. The fixed script accepts `already` only where the new lines stand beside the old block's own neighbours, whose hashes it stores with the block's. The same design has a second limit: once an edit is applied, a new wording for it reads as neither applied nor applicable, so a fix round writes its lines with a script of its own that asserts each old line's position.
- **Impact**: Tie an "already applied" answer to the place (the lines before and after), and plant an altered block with the new text elsewhere before trusting a clean exit. Plan the fix round's edits apart from the first build's script.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md (the paragraph on an unprobed mutator)
- **Scope**: durable

### [2026-12-23] `review_weight.py check` answers for every branch of the recorded repositories, so on a shared machine it prints `full` whatever this task did
- **Context**: neutral-worked-examples, the builder's close in a worktree beside other sessions' worktrees of the same repository.
- **Finding**: The check lists a path that any branch, tag or worktree changed since the start time, so it counted 300 paths, most of them other sessions' commits. `full` was right here, because the task's own files also counted, but the line would have read the same for a task that changed nothing outside `.ai/`.
- **Impact**: Read `full` as "something in the recorded repositories changed", and look for the task's own paths among the listed ones before reporting the reason. A close that expects `light` on a shared machine will not get it.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py
- **Scope**: durable

### [2026-12-23] A list of the tests that read a skill, taken by searching `tests/` for the file's path, left out most of them: 15 files by path, 56 by the skill's folder name
- **Context**: neutral-worked-examples, plan-critic run 1 on the plan's list of tests to run after rewording 20 files.
- **Finding**: Many tests build a skill's path from parts or name the skill alone, so a search for `<skill>/SKILL.md` or the full path does not find them. Searching for the folder name of each touched skill, and for the base name of every other file, gave 56 test files at the same commit.
- **Impact**: Build a targeted test list from the skill's folder name, never from its path, and add the tests marked `whole_surface`, which name no file at all.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S004
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: docs/working-on-the-kit.md section "Tests that read every shipped file"
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] The names a source project's code defines, minus the names the kit defines, find borrowed examples that a list of known names cannot hold
- **Context**: neutral-worked-examples, plan-critic run 2 beside the three search methods of the plan's author.
- **Finding**: The author's methods and the classes of name they kept came from one reader, and all three passed over one worked example inside a file the plan already edited. The second reader built a list from the other side: every class, function and field name the source project defines, read as data, minus every name the kit defines, matched against the patched tree. The list is long and holds generic words, so it is a reading list, not a gate, but it held the example that the others had missed.
- **Impact**: When examples were borrowed from a project whose code can be read, build one list from that code and join its hits to the author's by file and line before claiming that every remaining hit was read. Keep the list and its hits outside the tracked tree.
- **Category**: pattern
- **Entity**: LAK-S013, cc:Bash
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md section "This repository is public"
- **Scope**: durable
- **Repeats**: .ai/learnings/orchestration-skill-residue.md: A residue sweep built from the words already found left more in the same files, and three readers in a row each found some
