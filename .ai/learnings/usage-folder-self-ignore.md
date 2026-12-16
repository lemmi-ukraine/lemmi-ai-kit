## Common Pitfalls

### [2026-12-16] A remedy that sends the user to the scaffold fixes a kit-managed file only where it is absent: the scaffold keeps a present copy unless given `--force`
- **Context**: usage-folder-self-ignore (layer A2 of kit-safety-and-host-hardening), review 1's M1 on `af73ead4`: the ledger's refusal said "run the kit's scaffold, which places .ai/usage/.gitignore"; with a project's own `.ai/usage/.gitignore` that ignored only `ledger.jsonl`, the check refused the lock, and a plain scaffold run kept that file, so the advice changed nothing
- **Finding**: `scaffold` writes a kit-managed file when it is absent and overwrites one that differs only with `--force` (`_decide` in `scaffold.py`), so a message that names a scaffold run as the fix for a managed file covers the absent case alone. Every test the build wrote (T-2, T-3) started from a repository with no such file, so all passed; the reviewer's repro was the first case with a file present but wrong. It cost one review finding, one fix commit and a second Core restamp (`f59483ea`): the refusal now names `--force` where the file exists, and a test shows the plain run keeps the copy and the forced run fixes it
- **Impact**: when a message, doc or skill names a scaffold run as the remedy for a kit-managed file, test it from three starting states (absent, present and right, present and wrong) and name `--force` for the last; `--force` also refreshes every other kit-managed file, `.ai/templates/` among them, so say so wherever a user may have edited those
- **Category**: pitfall
- **Entity**: LAK-C012, LAK-C001
- **Home**: comment:plugins/core/src/lemmi_ai_kit/scaffold.py:_decide
- **Enforce-via**: test
- **Verify-at**: tests/test_usage_ledger.py `test_an_own_usage_ignore_file_that_misses_the_lock_is_fixed_by_the_scaffold_with_force`
- **Scope**: durable

### [2026-12-16] A plan that changes a user-facing message left out the files that paraphrase it, so the layer's declared file set barred the fix the review asked for
- **Context**: usage-folder-self-ignore (layer A2), review 1's M2: plan item 2 changed the ledger's refusal, while `cli.py`'s `usage` help text ("they print the line to add to .gitignore") and the docstring of `_refused` in `usage_commands.py` describe that refusal; A2's declared regex (the initiative's topology, Step 6) holds neither file, so the close left both as known limits instead of fixing them
- **Finding**: the plan's citation re-check searched for the code's readers (`check_ignore`, `_trackable`), not for text that describes the message; a search for the old message's own words ("line to add", "would track") across `plugins/` finds both paraphrases. For a build session a file outside its declared regex is a collision, so a gap that a review finds there cannot be fixed in that layer: one Minor finding became a follow-up for another layer
- **Impact**: before approving a plan that changes a refusal, help or report text, grep `plugins/` and `docs/` for the old message's key words and put each hit's file in the layer's declared regex, or name it as left out on purpose
- **Category**: pitfall
- **Entity**: LAK-S037, LAK-C012
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cli.py (the `usage` subcommand's help text)
- **Scope**: durable

### [2026-12-16] Only a dry run without `--force` names the managed files `scaffold --force` would overwrite: a forced dry run and a forced run print a count alone
- **Context**: usage-folder-self-ignore (layer A2), review 2's Minor on `f59483ea`: the ledger's refusal advised `--force` for a project's own `.ai/usage/.gitignore` without saying that `--force` also overwrites the other managed files the project edited, although this slug's first lesson, written in the same close, said to say so; fixed in `22a84c9e`
- **Finding**: on a scratch project with three managed files edited (a template, the stacked-PR guide, `.ai/usage/.gitignore`) and the hand-off template edited, `scaffold --dry-run` listed the three by name under "skipped 3 locally modified managed file(s) (use --force to overwrite)", while `scaffold --force --dry-run` and `scaffold --force` printed only `overwritten: 3`: `_cmd_scaffold` prints the managed-file list only for the `skipped-exists` action. `--force` kept the hand-off template and reported it in its own block. So adding `--dry-run` to the destructive run, the obvious preview, names no file. The miss cost one review finding, one fix commit, a third Core restamp and a full gate run
- **Impact**: wherever a message, doc or skill advises `--force`, say in the same clause that it also overwrites the other edited managed files, and name a run with only `--dry-run` as the preview that lists them; a forced dry run that listed what it would overwrite would remove the trap (a `cli.py` change and its test, work for a layer whose file set holds `cli.py`)
- **Category**: pitfall
- **Entity**: LAK-C001, LAK-C012
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cli.py `_cmd_scaffold`
- **Scope**: durable
