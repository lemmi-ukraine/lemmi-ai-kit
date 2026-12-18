## Common Pitfalls

### [2026-12-16] A runner built to run other projects' tests was checked only on a fixture that never used `tmp_path`, so it could not measure any real suite until its own self-use run
- **Context**: mutation-probe-runner: 33 script-level tests, the builder's own checks and two blind readers all passed a first version that fails the baseline of any project whose tests take `tmp_path`. It passed pytest `--basetemp=<work>/bt/<label>` and never made `<work>/bt`, and pytest makes that folder without `parents`. The self-use run, which fires the runner at mutants of itself and runs the kit's own runner tests as the project, exited 2 with a red baseline in 2 s.
- **Finding**: the fixture project had two tests and no fixture that touches the temp folder, so the most common pytest fixture shape was outside every case, and both readers' reproduction projects had the same gap (one noticed pytest's temp folder and still missed it). The instrument that found it was not a reader: it was the runner run on a real suite through its default interpreter path.
- **Impact**: before a reader sees a new tool that runs other projects' tests, fire it once at the kit's own suite (a real project that uses `tmp_path`, `monkeypatch`, parametrize, skips and conftest files) and read its verdict, and build the fixture project with the common fixtures, not the smallest project that passes.
- **Category**: pitfall
- **Entity**: post-task-review
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: tests/test_mutant_run.py (test_a_project_whose_tests_use_tmp_path_is_measured)
- **Scope**: durable

### [2026-12-16] A check that a path lies outside the project compares strings, and on a case-insensitive disk the same folder in another letter case passes it
- **Context**: mutation-probe-runner: in the last review round both blind readers reproduced on this Mac's default disk that `--json <PROJECT>/out.json` and `--work <PROJECT>/w`, written in another letter case than the project's real path, got past the runner's `inside()` check and wrote into the project (17 paths), and that `--json MUTANTS.TOML` deleted the definitions file `mutants.toml`.
- **Finding**: `inside()` compares `Path.resolve()` results as strings, and `resolve()` does not fold case, so a containment or same-file test built that way is case-sensitive on a disk that is not. The planted tests and two earlier rounds of readers used same-case paths. The shipped scripts hold 6 containment-style checks in 6 files (`git grep -n -E 'is_relative_to\(|in [a-z_.]*\.parents|commonpath\('` over the script folders, the hooks and the support package, 2026-12-16; this runner's is one) and 22 mentions of `samefile` across plugins and tests.
- **Impact**: write a containment or same-file test with `os.path.samefile` on the nearest existing ancestor (and on the file itself when it exists), never by string equality of resolved paths, and add a planted case that differs only in letter case; on a case-insensitive disk it can fail for real.
- **Category**: pitfall
- **Entity**: none
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/mutant_run.py (inside)
- **Scope**: durable

### [2026-12-18] A reviewer's one-line fix, applied where the finding put it, would have undone every mutant
- **Context**: mutation-probe-runner, fix round 3, finding O2: the round-3 notes proposed `self.restore()` at the top of `execute()` so the baseline would run on the snapshot's files. `play()` writes the mutant into the copy and then calls `execute()`, so a restore there puts the original back before each mutant's run.
- **Finding**: run once on a copy of the runner with a plain plant, the proposed line made the plant read "not killed by test_mod.py::test_add", exit 2: every mutant would have been undone. The same line at the top of `baseline()` was the fix. A reader proposes a fix from the lines it read, not from the call order around them, and the finding's own reproduction did not exercise a mutant after the change.
- **Impact**: before building on a reviewer's proposed fix, apply it to a copy and run one plain case that the fix must not change (a real mutant that must still be killed), then the finding's case. Write in the fix round's record where the line went when it differs from the proposal.
- **Category**: pitfall
- **Entity**: post-task-review
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-12-18] `ast.parse` accepts code that only the compiler refuses, and `compile()` is banned in shipped scripts: check a mutant's Python in the interpreter that runs the tests
- **Context**: mutation-probe-runner: the last round marked a mutant unusable when its `.py` file no longer parsed, through `ast.parse`, after a first build with `compile()` failed `tests/test_content_safety.py::test_no_shipped_script_turns_data_into_code` in the whole-surface run. The final reader then showed `return` and `break` at module level reading "killed", exit 0.
- **Finding**: `ast.parse` accepts `return`, `yield` and `await` outside a function, `break` and `continue` outside a loop, `nonlocal` at module level, a duplicate argument and `global` after use; only the compiler refuses them. The kit's shipped scripts may not call `compile`, `exec` or `eval`. Running `compile` in the test interpreter as a child process, as the runner's provenance check already imports there, refuses all eight shapes the tests plant and costs about 18 ms per `.py` mutant (median of 11 runs on a 1,300-line file).
- **Impact**: to ask whether text a project will run is valid Python, compile it in the project's own interpreter (a child process), never with `ast.parse` alone in a shipped script. Run the whole-surface tests (`-m whole_surface`) before the commit of any shipped script that runs or parses code.
- **Category**: pitfall
- **Entity**: post-task-review
- **Home**: comment:plugins/core/skills/post-task-review/scripts/mutant_run.py:BROKEN_CODE
- **Enforce-via**: test
- **Verify-at**: tests/test_mutant_run.py (test_a_mutant_that_is_no_longer_python_is_unusable_not_killed)
- **Scope**: durable

### [2026-12-18] In zsh, `"$REV:tests/x"` reads `:t` as a modifier and drops the variable's path, so `git show` asks for a revision that does not exist
- **Context**: mutation-probe-runner, the merge forecast and the landing set: three `git show`/`git grep` calls of the form `"$r:tests/..."` and `"$T:tests/..."` failed with `unknown revision or path not in the working tree`, the argument printed as `<sha>ests/...`. Each cost a rerun; the third was in a loop whose other output looked normal.
- **Finding**: zsh, the agent's shell on this Mac, applies history modifiers to a plain `$name:` followed by a letter (`:t` keeps the tail, `:h` the head, `:r` drops an extension), also inside double quotes, so a `<rev>:<path>` argument built from a variable loses its first letters. Braces end the name: `"${T}:tests/x"` passes the path whole.
- **Impact**: write every `<rev>:<path>` argument built from a variable as `"${REV}:path"`, in commands and in scripts a zsh session runs; a git error naming `<sha>` glued to a cut path is this, not a missing file.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md (the agent's shell on this Mac, in the workspace rules)
- **Scope**: durable

### [2026-12-18] Before a merge's conflicts are staged, `git ls-files` lists each conflicted file once per stage, and the payload-surface test fails on the merge's own state
- **Context**: mutation-probe-runner, the merge of `origin/docs/cold-read-wave-1-fixes`: with every conflict resolved in the working tree but the two `plugin.json` files not yet staged, `tests/test_content_safety.py::test_the_payload_surface_is_not_empty` failed: git listed 326 payload files, 322 on disk.
- **Finding**: an unmerged path has three index entries (base, ours, theirs), and `git ls-files` prints each, so a test that compares git's listing with the disk reads a merge in progress as an enumeration reaching outside the payload. After `git add` of the resolved files the same run passed (348 whole-surface tests).
- **Impact**: stage the resolved files before running the tests that read every shipped file on a merge, and read a listing-larger-than-the-disk failure during a merge as its unstaged conflicts first.
- **Category**: pitfall
- **Entity**: none
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: tests/test_content_safety.py (test_the_payload_surface_is_not_empty)
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] An output file that is deleted when its flag is accepted needs one writer for every exit path, and review named a new exit path in each of three rounds
- **Context**: mutation-probe-runner, the `--json` report: the runner removes an earlier file at that path when it accepts the flag, so a run that ends early never leaves an earlier "exit 0" behind. Round 1 readers found a stale file after a refusal (fixed: write on every exit). Round 2 readers found it after an argument-parsing refusal such as `--timeout abc`. Round 3 readers found it after `--project` with no value, and found a file written as exit 0 for `--help`.
- **Finding**: each fix added the exit path the readers had named, and the next round named the next one (a refusal, argparse's own exit, a flag with no value, help), 4 exits over 3 rounds, because the writer was reached from the paths the author listed and not from the one place every exit passes.
- **Impact**: when a tool deletes or rewrites a report file for each run, send every exit (arguments, help, refusals, signals, unexpected errors) through one function that writes it, and test the exits by enumerating the parser's own: an unknown flag, a missing value, `--help`, a bad value. A test per exit a reviewer named is the floor, not the set.
- **Category**: pattern
- **Entity**: none
- **Home**: comment:plugins/core/skills/post-task-review/scripts/mutant_run.py:main
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/mutant_run.py (main)
- **Scope**: durable

## Convention Clarifications

### [2026-12-16] A reader brief whose severity scale counts any reachable false verdict as a Blocker turns every unusual-input defect into a stop under a "Major or worse after the second fix round" rule
- **Context**: mutation-probe-runner review: the readers' brief defined a Blocker as "a false verdict or a write to the project is reachable", and the stop rule sends a Major or worse still found after the second fix round to the operator instead of a third round. In that round one reader rated 1 defect and the other 3 as "Blocker by the brief's wording, low likelihood" (a differently-cased path, `--help` with `--json`, a skipped test that a mutant un-skips), beside 2 Majors. Each had a one-line fix the readers named, and the layer stopped with 5 findings open.
- **Finding**: the scale measures impact if the input arrives and says nothing of how likely it is, so the stop rule fired on the wording and not on the risk, and the readers themselves marked "low likelihood" in prose only, where no rule reads it.
- **Impact**: give a reader brief a scale with two axes (impact if reached, how likely the input is) and let a stop rule use both; ask each reader to list a defect's one-line fix beside it, so a stop for the operator arrives with the cheap options already written.
- **Category**: convention
- **Entity**: orchestrate
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-18] A changed-line limit counted with `git diff --numstat` counts a script's help text, which lives in its docstring, as code
- **Context**: mutation-probe-runner, the final round: the coordinator set a stop at 40 changed code lines and asked for every help line to fit 80 columns. The two code fixes took 38 lines; rewrapping the module docstring that `--help` prints took 229 (136 added, 93 deleted), all counted by the trial's command (`git diff --numstat -- . ':!tests' ':!docs' ':!*.md'`).
- **Finding**: the count cannot tell a docstring from code in a `.py` file, so a limit meant for code risk fires on a text-only rewrap, and the builder has to guess which was meant. This round split the count by the docstring's line range and reported both numbers beside each other.
- **Impact**: a limit on a patch's size says whether help text and docstrings count; a builder reports code and text apart (lines inside the module docstring range, from the diff's hunk headers) whenever a patch touches both.
- **Category**: convention
- **Entity**: post-task-review
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/effort-weights.md
- **Scope**: durable
