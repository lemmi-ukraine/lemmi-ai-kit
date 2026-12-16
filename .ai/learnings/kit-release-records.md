## Common Pitfalls

### [2026-12-16] A test that drives git on a temporary repository must shut out the global config and a hook's GIT_DIR, and plant both
- **Context**: kit-release-records (layer R1): `tests/test_release_entries.py` builds a tagged temporary repository and reads it with `git -C <dir>`; review 2 of the fix round found two ways the run outside the test could fail it, after review 1 had passed the same fixtures.
- **Finding**: The fixture helper dropped every `GIT_*` variable, which also dropped any `GIT_CONFIG_GLOBAL` set outside it, so a global `core.hooksPath` whose pre-commit refuses made the fixture's `git commit` fail. And `git -C <dir>` does not override a `GIT_DIR` in the environment, which a git hook sets (absolute in a linked worktree), so the reader under test read the hook's repository instead of the temporary one. Both scenarios failed the 2fcc0a12 copy of the test and pass after the fix. Two kit modules already isolate this (`_isolated_env` in `tests/test_check_staged.py`, `isolated_git` in `tests/test_close_state.py`), and a third module was written without it.
- **Impact**: In a test that runs git on a temporary repository, drop every `GIT_*` variable both for the fixture's own git and for the code under test, then set `GIT_CONFIG_GLOBAL` to an empty file in `tmp_path` and `GIT_CONFIG_NOSYSTEM=1` after the strip. Plant what you shut out (a global config with a refusing `core.hooksPath`, a `GIT_DIR` that names no repository), so a mutant that drops either isolation fails: without the plants neither mutant can fail on a clean machine.
- **Category**: pitfall
- **Entity**: none
- **Home**: doc:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_release_entries.py:isolated_git
- **Scope**: durable

## Convention Clarifications

### [2026-12-16] A change row whose code makes an approved sentence false is design, even when that sentence was not edited
- **Context**: kit-release-records (layer R1): CH-01 grew T-1's planted texts from two to six in the test and was logged `detail` at the build, with the plan still saying "two planted texts"; review 1 (F1) made it `design`.
- **Finding**: The row edited no approved text, so the "edits an approved document" trigger did not fire, yet the approved T-1 now described a test that no longer existed: the approved meaning had changed, which is what `design` covers. The row and the plan disagreed until the fix round edited T-1 under a `> Changed after approval: CH-01` line.
- **Impact**: Before logging a `detail`, grep the approved documents for each number, name or list the change alters (here "two planted texts"); a hit means the change is `design`, and the approved sentence gets its edit under the marker line.
- **Category**: convention
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/overview-and-changes.md
- **Scope**: durable
