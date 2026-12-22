## Common Pitfalls

### [2026-12-17] From Python 3.14 the JSON parser's refusal depth is a stack measure that moves between runs, so a deep-nesting guard sits far past it and checks its premise
- **Context**: newest-python-test-fixes, the close step's post-task review: the CHANGELOG entry gave 3.15.2's first refused level on macOS as exactly 130,747, the figure of the spec's bisection script
- **Finding**: From 3.14 `json.loads` refuses at the stack it has used, not at a count, so the level moves with whatever sits on the stack before the parse: the same bisection on the same Mac and Python printed 130,747 (the spec's run), 130,748 (twice, this session) and 130,776 (with an empty environment). A guard whose depth sits near a measured limit, or a document that cites the limit as one exact number, is right only for the run that measured it
- **Impact**: Give a new deep-nesting guard a depth far past every measured limit (the suite's guards use a million levels) and a `pytest.raises(RecursionError)` check of `json.loads` on its text, run on the Python that runs the test, so a Python that reads the text fails at the premise and not with a reader's message; cite a measured limit as "about"
- **Category**: pitfall
- **Entity**: none
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_cite_check.py `test_the_deep_case_is_nested_past_the_running_parsers_limit`
- **Scope**: durable

### [2026-12-17] With `UV_PROJECT_ENVIRONMENT` set, `tests/test_check_staged.py` fails one test on any Python, so a whole-suite run on a second Python uses the worktree's own `.venv`
- **Context**: newest-python-test-fixes, the spec's measurements and the build's TC-09: one uv environment per Python (`UV_PROJECT_ENVIRONMENT`, `--python <v>`) for the per-Python case runs
- **Finding**: `test_a_clone_without_an_environment_is_refused_without_creating_one` fails whenever `UV_PROJECT_ENVIRONMENT` is set, on 3.11 as on 3.15: `_isolated_env` drops `GIT_*` and `VIRTUAL_ENV` from the child's environment and passes this variable through. Run alone in the checkout's own `.venv` it passes
- **Impact**: For a whole-suite run on another Python, `uv sync --dev --locked --python <v>` in the worktree's own `.venv` and `uv run --locked --python <v> pytest`, then sync back to the pinned Python; keep per-Python environments for targeted case runs. Until `_isolated_env` drops the variable too (a test fix, not filed yet), read that one failure in a run with the variable set as the variable's, not the change's
- **Category**: pitfall
- **Entity**: cc:Bash
- **Enforce-via**: test
- **Verify-at**: tests/test_check_staged.py `_isolated_env`
- **Scope**: until:`_isolated_env` drops UV_PROJECT_ENVIRONMENT
