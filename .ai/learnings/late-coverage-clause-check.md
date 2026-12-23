## Common Pitfalls

### [2026-12-22] A skill test written from a plan's test cases fails `test_spec_check` when its docstrings cite the plan's ids, and only the whole-surface run shows it
- **Context**: late-coverage-clause-check: the builder wrote `practice-fit/scripts/test_late_work_command.py` from the plan's four test cases with `TC-n (AC-nn)` in four docstring lines; the file's own run and `tests/test_skill_script_tests.py` were green.
- **Finding**: `-m whole_surface` failed 1 of 350 on `test_no_shipped_module_cites_an_id_of_the_plan_it_was_built_from`: a skill's test file lives under `plugins/`, so the guard reads it as a shipped module. The ids came out before the first commit, so it cost one extra run, not a commit.
- **Impact**: describe a skill test by its behaviour, never by plan id, and run `-m whole_surface` before the first commit of any new file under `plugins/`.
- **Category**: pitfall
- **Entity**: LAK-C008, LAK-S046
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_spec_check.py `test_no_shipped_module_cites_an_id_of_the_plan_it_was_built_from`
- **Scope**: durable
- **Repeats**: .ai/learnings/scaffold-link-safe-writes.md: A shipped module that cites a plan id (`D-01`, `TC-07`) fails `test_spec_check`, a test a targeted run of the changed module's own tests does not include

### [2026-12-22] A skill test file whose tests all skip on one platform fails `tests/test_skill_script_tests.py` there, so keep one case that runs everywhere
- **Context**: late-coverage-clause-check: plan-critic run 1 on the plan, whose three shell cases need `sh` and so skip on Windows, as the sibling test of the printed source-kind commands does.
- **Finding**: the runner fails a discovered skill test file that "exited 0 but no test passed" (`_PASSED` in `tests/test_skill_script_tests.py`), so a file whose every case skips on the Windows portability job fails there while macOS and Linux stay green. The plan added a fourth case with no shell (the fence's body is one line and holds both placeholders), which passes on every platform.
- **Impact**: when every case of a new skill test needs a shell or a tool one platform lacks, add one case that reads the shipped text with no such tool, and count it in the plan's checks.
- **Category**: pitfall
- **Entity**: LAK-S046, LAK-S013
- **Home**: skill:test-planner
- **Enforce-via**: test
- **Verify-at**: tests/test_skill_script_tests.py `_PASSED`
- **Scope**: durable

### [2026-12-22] A docstring copied from a sibling test carries the sibling's facts: it named Git Bash, which the new test's reference never mentions
- **Context**: late-coverage-clause-check: the new test's module docstring, copied from `test_source_kinds_commands.py`, said its shell cases skip on Windows where the reference names Git Bash; the builder's own review (Step 2) found it, and a one-docstring commit fixed it.
- **Finding**: the sibling's reference, `source-kinds.md`, names Git Bash; run-protocol.md and prior-art-review `SKILL.md` name neither Git Bash nor Windows (`git grep -n -i -E 'git bash|windows'`, 0 hits). Every gate passed the false clause, since none reads what a docstring claims.
- **Impact**: re-check each factual clause of a copied docstring or comment against the new subject with a grep before the commit.
- **Category**: pitfall
- **Entity**: LAK-S046, LAK-S044
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/test_late_work_command.py
- **Scope**: durable

### [2026-12-22] zsh's `shift 2` with one argument prints an error and keeps `$@`, so a wrapper handed pytest its log path and a planned red run exited 4 before it read anything
- **Context**: late-coverage-clause-check: the builder's red run (the new test on the base, planned to fail at the fence lookup) went through a zsh wrapper whose `shift 2` met one argument.
- **Finding**: zsh prints `shift: shift count must be <= $#`, goes on, and leaves every argument in place (probed again at the freeze: one argument stays one). pytest took the log path as a test path and exited 4, which a check of the exit code alone reads as red; the planned red (4 failed at the fence lookup, exit 1) came only after the wrapper was fixed.
- **Impact**: read a red run's log for its planned reason, never its non-zero exit alone, and check `$#` before `shift N` in a wrapper script.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-22] An exit check that counts log lines ("a second `read:` line") is met by any earlier extra run; a line that carries its phase lets the check find the run it is about
- **Context**: late-coverage-clause-check: the patch reader's Minor 1; prior-art-review's phase 7 exit check asked for a second `read:` line in `claims.md`, while run-protocol.md writes one each time the late-work line runs.
- **Finding**: a coordinator who ran the line twice in phase 6 met the phase 7 check without the rerun after phase 7's fixes, the only run that finds a row a phase 7 fix added. The fix leads each `read:` line with `phase 6:` or `phase 7:` and has each exit check ask for its own phase's line; on five planted `claims.md` and plan pairs the old rule gave 5 wrong outcomes and the new one 0.
- **Impact**: write an exit check against an artifact labelled by the step that wrote it (a phase or run label), never against a count of lines any run of the same command adds.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md ("Work added after the claim check")
- **Scope**: durable

### [2026-12-22] Adding "or <escape>" after an exit check that reads "A and B" makes the escape waive A too; put it inside the clause it relaxes
- **Context**: late-coverage-clause-check: fix round 1 added "or the plan says `late-work check: not measured`" to prior-art-review's phase 7 exit check; the fix-round reader raised it as Minor N1, and the freeze's integration commit took the reader's wording.
- **Finding**: "each row or clause a fix added is settled and the section holds a `phase 7:` `read:` line, or the plan says ..." reads as "(settled and holds), or not measured", so a run whose line could not run passed phase 7 without settling the row its own fix added. The sibling phase 6 check had the "or" inside "its section holding X or Y", which kept settling required.
- **Impact**: put an escape inside the clause it relaxes ("is settled, and the section holds X or the plan says Y"), and compare a rewritten exit check's structure with its sibling checks before the commit.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/SKILL.md (Phase 7 exit check)
- **Scope**: durable

### [2026-12-22] An awk line that reads every table row opening with an id also reads a run's merge-record table, so its id count is not the catalogue's row count
- **Context**: late-coverage-clause-check: plan-critic run 2 counted the late-work line's catalogue ids on the five recorded runs against the checker's `read:` row counts.
- **Finding**: a run's merge-record table opens its rows with the dropped id or the kept one, so an unscoped line counted one run's 90 catalogue rows as 98 ids, 8 of them merge-record ids. The shipped line sets a flag at the `| Id |` header row and clears it at the first line that is not a table row; a mutant that drops the scope is killed by the test's planted merge record.
- **Impact**: scope a line or script that reads kit tables by id to the table under its header row, and plant a second table whose rows open with an id in its test.
- **Category**: pitfall
- **Entity**: LAK-S044, LAK-S046
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md ("Work added after the claim check", the fenced line)
- **Scope**: durable

### [2026-12-22] A plan certified a new `CHANGELOG.md` entry with `lint changelog`, which reads only `.ai/ai-changelog.md`
- **Context**: late-coverage-clause-check: plan-critic run 2 found that the plan's check of its CHANGELOG entry was `lint changelog`; the build checked it with `tests/test_changelog_adopter_action.py` instead (52 passed).
- **Finding**: the second task in two days whose plan named the lint as the check of a published changelog entry; the lint stays green whatever that entry says.
- **Impact**: an acceptance row for a `CHANGELOG.md` entry names `tests/test_changelog_adopter_action.py`, and plan-critic reads a changelog check's target file before accepting it.
- **Category**: pitfall
- **Entity**: LAK-C003, LAK-S013
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: lint
- **Verify-at**: tests/test_changelog_adopter_action.py
- **Scope**: durable
- **Repeats**: .ai/learnings/verified-caller-identity-rule.md: `lint changelog` reads `.ai/ai-changelog.md`, never `CHANGELOG.md`, so it says nothing about a published changelog entry

### [2026-12-22] A bare `python3` in the agent's shell can be the main checkout's venv, whose editable install imports `lemmi_ai_kit` from that checkout, so a test run in an export tests the wrong tree
- **Context**: late-coverage-clause-check: plan-critic run 2 ran `-m whole_surface` and the changelog test in a `git archive` export of the plan's base with the patch applied.
- **Finding**: `command -v python3` named the main checkout's `.venv`, and `import lemmi_ai_kit` resolved to the main checkout's `plugins/core/src` (re-checked at the freeze), a branch with an older tree. With the export's own `plugins/core/src` first on the path (`-o pythonpath=plugins/core/src`) the run read the export.
- **Impact**: in an export or a clone, run pytest with the tree's own `plugins/core/src` first on `pythonpath` or through the clone's own `uv sync --dev` venv, and print `lemmi_ai_kit.__file__` once to see which tree is imported.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Enforce-via**: prose
- **Scope**: durable

## Pattern Discoveries

### [2026-12-22] A printed command's test that plants only the common shapes lets mutants that narrow to them survive: plant every id width and a row with two clauses
- **Context**: late-coverage-clause-check: plan-critic run 2 emulated the planned cases of the late-work awk line and fired mutants at them; the patch reader fired more at the built test.
- **Finding**: with one clause per planted row, three mutants stayed green (read only a row's first clause, key a clause by its text alone, let a clause run past `;`), and the first prints 25 items in place of 28 on a recorded run. With only two-digit ids planted, a mutant that reads two digits only survived all four tests, though the catalogue format allows three. One row with two clauses and one row `A.100` killed them; the mutant set taken from the plan's own named failure shapes had missed all four.
- **Impact**: derive a printed command's fixtures from every shape its input format allows (id widths, several values in one cell, separators) and fire one mutant per shape before review, not only the failures the plan names.
- **Category**: pattern
- **Entity**: LAK-S044, LAK-S013
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/test_late_work_command.py (`_HUNDRED`, `_SECOND`)
- **Scope**: durable

### [2026-12-22] A prose exit check can be mutation-tested: encode it on fixtures with one known outcome each, taken from the run protocol, and fire mutants at the rule
- **Context**: late-coverage-clause-check: the fix-round reader checked fix round 1's two exit-check rewrites in prior-art-review with five planted `claims.md` and plan pairs whose right outcomes come from run-protocol.md.
- **Finding**: the old rule got 5 outcomes wrong and the new rule 0, and each mutant of the new rule (the phase label dropped, the `not measured` escape dropped) got a different fixture wrong, so each part of the sentence was shown to carry weight. No test pins the wording: the fixtures are a review instrument, not shipped.
- **Impact**: before accepting a rewrite of an exit check or a gate sentence, encode the old and the new rule on a few fixtures with outcomes taken from the governing reference, and report each mutant's wrong fixture beside the verdict.
- **Category**: pattern
- **Entity**: LAK-S044, LAK-S006
- **Enforce-via**: script
- **Scope**: durable
