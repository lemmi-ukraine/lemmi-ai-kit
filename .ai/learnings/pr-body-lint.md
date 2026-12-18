## Common Pitfalls

### [2026-12-16] A new target's exit-2 tests pass on the base through the parser's own exit 2
- **Context**: pr-body-lint (part 2 of push-hygiene-gate), the tests of `lint body`: two cases expect exit 2 for a body file or a list that cannot be read.
- **Finding**: At the base `body` is no `lint` target, and argparse refuses it with exit 2, the code those cases expect, so a helper that returns `main`'s code shows them green on the old tree for the wrong reason. The helper now catches `SystemExit` and fails with the parser's stderr; every case went red with `invalid choice: 'body'` (or `unrecognized arguments`), and each exit-2 case names the words of its own stop (the file, the list's name, git) and asserts the parser's `usage:` text is absent.
- **Impact**: For a new target or option, make the test helper turn a `SystemExit` into a failure that quotes stderr, read the red run for its reason and not its count, and give each could-not-measure case the words of its stop; an exit-code check alone cannot tell the check's stop from the parser's refusal.
- **Category**: pitfall
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_lint_body.py (`_lint`)
- **Scope**: durable

### [2026-12-16] Two tests that only the full suite runs failed a change to a shipped module that every targeted test passed
- **Context**: pr-body-lint (part 2 of push-hygiene-gate), adding `--strict` and `--no-attribution` to the `lint` parser, and in fix round 2 taking part 1's `%XX` decoding.
- **Finding**: `extract_sessions.py` mirrors the `lint` parser's options in `KIT_LINT_OPTIONS`, and `test_kit_lint_options_are_the_cli_parsers_own` holds the two equal; it runs only through `tests/test_skill_script_tests.py`, so the first full run failed 1 of 7,209 tests after 572 s while every targeted file passed. In fix round 2, `from urllib.parse import unquote` failed `tests/test_content_safety.py`, which bans every network module in a shipped script by its import root; again the targeted run was green and the full run (9 min 35 s) was the first to fail. A regex over `%XX` runs read with `bytes.fromhex` replaced it.
- **Impact**: Before adding an option to a kit parser, search for the names of the options already there (`--check-digests` finds the table) and change both in one patch; add the skill test file of any script that holds such a table, and `tests/test_content_safety.py` for any new import in a shipped module, to the targeted run.
- **Category**: pitfall
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_content_safety.py (`test_no_shipped_script_imports_a_network_module`)
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] A new rule that covers an old test's fixture makes that test blind: re-fire the first round's mutants after a fix round
- **Context**: pr-body-lint (part 2 of push-hygiene-gate), fix round 1 (an indented-code rule, a names rule with separators removed, a list path shown relative).
- **Finding**: The 64 mutants of the first round, re-run on the fixed module, gave 41 killed, 3 survived and 20 no longer applied (their anchors had moved). The three survivors were old tests a new rule had emptied: a fence nested in a list item six spaces in, after a blank line, was now also an indented code block; the ASCII-report test printed no non-ASCII path any more, because the list path became relative; and trimming a list line became equivalent once names are compared with spaces removed. Each needed a new fixture; with them the same script gives 44 killed, 0 survived and 20 no longer applied.
- **Impact**: After a fix that adds a rule overlapping an old case, re-run the old mutants first, as a script that counts each anchor once; a survivor there means the old fixture lost its power, not that the mutant is harmless.
- **Category**: pattern
- **Home**: none
- **Enforce-via**: script
- **Verify-at**: tests/test_lint_body.py
- **Scope**: durable
