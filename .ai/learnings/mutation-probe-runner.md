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
