## Common Pitfalls

### [2026-12-16] A parser of a hand-written field is run over every real file before the spec's grammar is frozen
- **Context**: plan-progress-board, the reader of `tasks.md` `Depends on` values. The approved spec said the value is split at commas.
- **Finding**: Run over the 136 real plans at the build, commas alone refused 10 files that a semicolon separates (`T3; the owner's word`), and an indented `> Changed after approval` quote under a bullet, which the shared bullet reader joins to the bullet's value as a continuation, put a change note's task references into the value. At the first fix round the same run showed that the review's narrower rule for text after `None` would refuse a correct plan that writes `None. <sentence>; <sentence>`; the second fix round refused it after all, because a note that runs on past a separator also swallowed a real dependency (`None. Docs only; Task 1`), and the run named the one plan the change costs. Each came from grouping the run's refusals by reason, not from the cases the test plan derived from the spec.
- **Impact**: Before freezing a parser of hand-written text, run it over every real instance, group its refusals by reason and read each group: a group of plain, correct text is a grammar gap to close, a group of ambiguous text is a refusal to keep.
- **Category**: pitfall
- **Entity**: LAK-C014
- **Home**: skill:test-planner
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/plan_board.py (`SEPARATORS`, `_below`, `NONE_NOTE_RE`)
- **Scope**: durable

### [2026-12-16] A reader of one Markdown bullet refuses what Markdown attaches to the bullet that the reader does not parse
- **Context**: plan-progress-board, the fix rounds after two pairs of blind reviews of the board.
- **Finding**: The first build read a `Depends on` bullet's own line and its indented continuation, and read past the rest: a list nested under the bullet, a line at the margin that Markdown joins to it (a lazy continuation, a table row, HTML), a note in parentheses that names a task, task headings under a later `##` heading or indented or quoted, a None note that ran on past a comma, and a task inside an HTML comment. Each hid a dependency or a task, and the board printed a ready task or a count that the file does not support, with exit 0. A pattern that took a note from the first parenthesis to the last also read `Task 6 (...) and Task 3 (...)` as task 6 alone, on a real plan.
- **Impact**: For each line below a parsed field, classify it as Markdown does (continues, ends, nested, joined) and refuse every case the reader does not parse, rather than reading past it; match headings as a CommonMark renderer does, which the second fix round's readers showed is wider than up to three spaces and a quote (a heading inside a list item, four spaces inside a bullet, a setext underline) and is best checked against a renderer's output; split a value at its separators before judging any part; match a note to its own closing parenthesis, not the last one.
- **Category**: pitfall
- **Entity**: LAK-C014
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/plan_board.py (`_below`, `_fields`, `_outside_the_list`, `_closes_at_end`)
- **Scope**: durable

### [2026-12-16] A median of the gaps between closing times reads 0 h when tasks close in one batch
- **Context**: plan-progress-board, the estimate from `[x] Done <UTC stamp>` closing times.
- **Finding**: The one real plan with several closing stamps had all 7 at the same minute, a batch closed at once, so every gap was 0 and the median times the open tasks would print "about 0 h left" for any work left. A zero gap measures no work; dropping it (the first fix) left a batch closed after a gap counted as one task, and a gap of a minute or two still rounded to "about 0 h left" until the fix round set a floor of 0.1 h while a task is open.
- **Impact**: Let tasks closed together share the gap before them, each counted once in the median, rather than add zero gaps or drop them; give no estimate without one non-zero gap, never print zero time left while work is open, and print the median gap and the open count on a line after the estimate so a reader can see what it rests on; pin each with a test. A field that holds two times cannot be read by picking one: the first stamp read a start time and the latest a due date, each giving a wrong estimate, so refuse such a field or have the template name which time closes it.
- **Category**: pitfall
- **Entity**: LAK-C014
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/plan_board.py (`_estimate`)
- **Scope**: durable

### [2026-12-16] In a build that commits nothing, a whole-surface test fails on a new file until git lists it
- **Context**: plan-progress-board, a builder's patch made in a scratch clone with no commit.
- **Finding**: The `-m whole_surface` run failed one test, the payload walk that `tests/test_program_lookup.py` checks against `git ls-files`, only because the new module was untracked. `git add -N` on the new files, intent to add and no commit, made git list them; the run passed, and `git diff <base>` then carried both new files into the patch with mode 100644. In a fresh clone, `git apply --index` does the same.
- **Impact**: In a scratch clone, mark new files intent-to-add before the whole-surface run and before cutting the patch, rather than reading the failure as a defect of the change.
- **Category**: pitfall
- **Entity**: LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: tests/test_program_lookup.py (`test_every_start_in_the_payload_takes_its_program_from_a_resolver`)
- **Scope**: durable

### [2026-12-18] A refusal rule for hand-written text is measured on the wordings authors use, not only on the real files
- **Context**: plan-progress-board, fix round 5: the board refused any number in a `Depends on` note that was not on a short list of known things (a date, `wave 2`, `2 hours`), so that a join it does not know (`Tasks 1 through 3`) fails safe.
- **Finding**: The builder measured no new refusal over the real plans before choosing the rule. The round's second blind reader wrote 160 usual notes (estimates, dates, counts, versions, references) and 15 plans as an author would: the rule read 50 of the 160 where the build before read 159, and 3 of the 15 plans where it read 8, while the real `tasks.md` texts moved only from 169 to 167 of 245 read, because few authors wrote them. Following the refusal's own advice did not help: the natural rewrites (`2 to 3 hours`, `needs 3 reviewers`) were refused too. Round 5b applied the check only to a note that speaks of tasks (a task word, a `T<digit>` id, or a leading join such as `and 3`): 158 of the 160 read, and the one real note that meant a task, `(and 3 when built)`, is still refused.
- **Impact**: Before shipping a rule that refuses hand-written text, write the wordings an author would use for each thing the field holds and measure the false refusals on them beside the real corpus; follow each refusal's advice once and check that the rewrite passes; narrow the rule to the text where the danger is rather than listing the safe words.
- **Category**: pitfall
- **Entity**: LAK-C014
- **Home**: skill:test-planner
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/plan_board.py (`SPEAKS_OF_TASKS_RE`, `_unread_number`)
- **Scope**: durable

### [2026-12-18] A restamp takes its release part from the branch's own pyproject.toml, not from the release the series is heading for
- **Context**: plan-progress-board, the restamp of Core as the branch's last commit; the request named `1.4.0+codex.<UTC time>`, the release of the rows above it, while this branch was forked below the row that sets 1.4.0 and its `pyproject.toml` says 0.2.0.
- **Finding**: `tests/test_plugin.py` asserts that each pack's stamp, up to the `+`, equals the version in `pyproject.toml`: with Core stamped 1.4.0 in a scratch clone, 2 of its 8 tests failed (`test_pack_plugin_json_paths_resolve`, `test_claude_native_pack_dependencies`). The release part changes with the merge of the row that sets it, and the stack session restamps each row it merges.
- **Impact**: Read the release part from the branch's `pyproject.toml` before a restamp, and tell whoever asked for another number why the stamp differs.
- **Category**: pitfall
- **Entity**: none
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_plugin.py (`_assert_plugin_identity`)
- **Scope**: durable
