## Common Pitfalls

### [2026-12-23] A test that first picks lines and then judges them is only as strong as its picker, and each of three reviews found the picker blind to a likely rewrite
- **Context**: printed-commands-wrapper-test: the test in practice-inventory's `test_source_kinds_commands.py` that holds each printed run of a Prior Art script to its wrapper. A line the picker does not match is never judged, so it passes.
- **Finding**: The one Major of each of three reviews was the picker, never the form it checks. The first pattern wanted options of letters alone, with no value, and `python`, and missed a run with `-X utf8` or `python3`; the second wanted a quoted path through `scripts/`, and missed a quote closed right after the variable, the path in a variable and a second space; the third took an option only when it was letters, digits and underscores, and missed `-Xfrozen_modules=off`. All three picked the same 36 lines of the pack, so the pack itself showed no difference. A picker keyed to today's path is blind to the likeliest regression: a line that loses its `cd` must also make its relative path absolute.
- **Impact**: Let the picker match the shortest text that makes a line a candidate (here the launcher, any options, then anything but an option or a closing backtick) and keep all strictness in the form check, so that an unknown spelling is judged and fails. Before the first review, write the rewrites a maintainer would make (another path spelling, an added option with its value apart and attached, another interpreter name), put each in a real file and require the test to fail.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py `_RUNS_A_SCRIPT`
- **Scope**: durable

### [2026-12-23] A sentence that says what a check leaves alone is a claim too, and twice in one task it was false for lines the check judges
- **Context**: printed-commands-wrapper-test: the test's docstring and its `CHANGELOG.md` entry, which list what the test does not judge.
- **Finding**: "A run printed over several lines is not judged" was false for three runs the pack itself prints, because everything up to the script's path stands on their first line. Its successor, "a program given with `-c` or `-m` is not judged", held for `-c` after plain flags and was false after `-X utf8`, and for `-mjson.tool` and `-Im json.tool`: the same fix had taught the picker attached option values, and the exception beside it still knew one spelling. The test's controls for what it leaves alone held one sentence and one `-c` run, in one spelling, and no run over several lines.
- **Impact**: For each sentence that says a check skips something, search the tree for an instance and run the check on it, then plant the exception in every spelling the rule itself accepts. When the code stays as it is, write the condition into the sentence.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py `_RUNS_A_SCRIPT`
- **Scope**: durable

### [2026-12-23] "Nothing checks this form" was false: a test that parses a printed line in order to run it holds its form as a side effect
- **Context**: printed-commands-wrapper-test: the plan's problem statement, whose claim came from an earlier analysis and not from a search.
- **Finding**: The plan said that no test read the wrapper of the pack's 36 printed runs, and proved the gap by cutting one line and running the two test files it knew. `test_acquire_local.py` parses four of those lines to run them and fails when a part is missing, and the line cut for the proof was one of the four, so the proof showed only that the right test had not been run. A `git grep -l` for the wrapper's parts over `tests` and every skill's `test_*.py` found that third file at once.
- **Impact**: Before a plan says that nothing checks a form, search every test file for the form's parts, the packs' own test files included, and make the gap's proof on a line that no hit covers, with every test file that names the parts in the run.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py `_SUBSHELL`
- **Scope**: durable

### [2026-12-23] A test that scans the folder it lives in reads its own literals, so a weakened copy can fail there before the assertion it was meant to reach
- **Context**: printed-commands-wrapper-test: the script that fires the wrapper test at planted lines and at weakened copies of its patterns.
- **Finding**: The test reads every Python file of the pack, itself included. With the weakened pattern that judges `-c` runs, the test failed on its own control line, a `-c` run written as one string in its source, at the scan of real lines and not at the control's assertion. The firing case expected the second message, so it read as a miss although the weakening was caught.
- **Impact**: For a test whose surface holds its own file, make each firing case name the message or the `path:line` it expects, and either accept the failure at the scan or split the literal so that no source line holds the whole form. Build plants at run time for the same reason.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py `test_every_line_that_runs_a_script_of_the_pack_carries_its_wrapper`
- **Scope**: durable

### [2026-12-23] The marked run that reads every shipped file does not start a pack's own test files, so an edited printed line of Prior Art can pass it without its wrapper
- **Context**: printed-commands-wrapper-test: the guide's targeted run for a change to shipped text is `-m whole_surface`, and the wrapper test ships in the pack.
- **Finding**: pytest collects `tests/` only, and a pack's test files run through `tests/test_skill_script_tests.py`, which has no `whole_surface` marker: the marked selection holds none of its cases. A session that edits a printed line of the pack and runs only the marked tests stays green with the wrapper gone, until the full suite or `tests/test_skill_script_tests.py` runs.
- **Impact**: After an edit to any Markdown file or usage text under `plugins/prior-art/`, run practice-inventory's `test_source_kinds_commands.py` beside the marked tests. A test that scans a whole pack from inside it needs a line in the guide's section on tests that read every shipped file, because the marker cannot reach it.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md section "Tests that read every shipped file"
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] Plants cut at run time from a real judged line guard the picker as well as the form, if they are cut from a plain line
- **Context**: printed-commands-wrapper-test: the wrapper test builds its planted lines from a line the pack prints, and asserts that each plant differs from it, is judged and fails.
- **Finding**: The assertion that each plant is judged caught a narrowed picker by itself, and the assertion that it differs catches a replacement that stopped matching after a rewording. Cut from the first judged line, whatever its shape, the same plants turned the test red on two whole lines it should accept there (one with `-X utf8` after `-I -S`, one that also names the launcher), because one replacement no longer applied and another cut too much. On a later line both passed, so the fault showed only where the plants are cut.
- **Impact**: Choose the source line by its shape (one run, no option beyond the wrapper's) and let the test fail when none is left. Try each form the check accepts on the line the plants are cut from, not only on a later one.
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py `test_every_line_that_runs_a_script_of_the_pack_carries_its_wrapper`
- **Scope**: durable

### [2026-12-23] A pattern with `.*` between a wrapper's parts proves that the parts are on the line, not that one gates the next
- **Context**: printed-commands-wrapper-test: the first form check, which allowed anything between the check of the skill's name and `env -i`.
- **Finding**: `grep -q ... SKILL.md && true; env -i ...` holds every part in order and runs the script whatever the check answers, and it passed. So did a second, unwrapped run after a wrapped one, because the search stopped at the first match. Naming the one insert the pack uses there (a git listing that ends in `&&`) and comparing the number of wrapped runs with the number of runs on the line failed both, and all 36 real lines still passed.
- **Impact**: In a form check over a shell line, spell out what may stand between two parts, count matches instead of asking for one, and plant one line whose parts are all present and gate nothing.
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py `_WRAPPED`
- **Scope**: durable

### [2026-12-23] One edit widened a pattern for the path and narrowed it for the options, and only the old pattern run over the new lines shows such a loss
- **Context**: printed-commands-wrapper-test, the first fix round: the picker was rewritten to take any spelling of the script's path.
- **Finding**: The new pattern also read options more strictly than the old one, so a run with an attached or a long option value, judged before the round, was judged by nothing after it. The round's plants were all new path spellings, and the pack's 36 lines came out the same with both patterns, so every check was green. The next reader found it by running the old and the new pattern over one set of option spellings and listing what only the old one judged.
- **Impact**: In a round that rewrites a pattern, run the old and the new one over one generated set that varies every part of the line, the parts the finding does not name included, and read the list of what only the old one matches before the commit.
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable
- **Repeats**: .ai/learnings/external-lessons-plugin.md: A fix that widens or narrows a rule must be replayed through everything that reads its output, and each class of fail-open compared with the previous tip
