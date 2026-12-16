## Common Pitfalls

### [2026-12-16] A process test that sets Python's console-encoding variable can only live in a test file on the hygiene scan's allowlist
- **Context**: scaffold-report-names-files (layer A3), build. The spec put TC-09, a cp1252 process case of `scaffold --diff`, in the new `tests/test_scaffold_report.py`.
- **Finding**: `tests/test_publication_hygiene.py` forbids the variable's name (its class "machine-specific console workaround") in every tracked file but those on its allowlist, so the case failed the hygiene test in its planned file. It moved beside the allowlisted `--print-skills-index` process case in `tests/test_scaffold.py` (CH-04, a `design` row), and that allowlist entry's reason now names only `--print-skills-index` while the file sets the variable for two cases (review 1, M4), a test file A3 could not edit. The first draft of this lesson named the variable and failed the same test at the close's gate run: the scan reads every tracked file, the learnings store included.
- **Impact**: When a spec plans a test that sets an environment variable, grep `tests/test_publication_hygiene.py` for the variable while writing the file table: put the case in an allowlisted file and plan the allowlist reason's edit, or list the hygiene test among the layer's files. Found at build time, it costs a change row and leaves a stale reason in a file outside the layer. In any other tracked text, a lesson or a doc, describe the variable instead of naming it.
- **Category**: pitfall
- **Entity**: spec-driven-dev, test-planner
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_publication_hygiene.py
- **Scope**: durable

### [2026-12-16] A doc sentence that adds a flag to the command named just before it is a command too, and must be run
- **Context**: scaffold-report-names-files (layer A3), review 1, M1. `docs/faq.md` said "`--dry-run` shows the plan first ...; add `--diff` to see" the lines a copy would lose.
- **Finding**: Read in order, the sentence composes `scaffold --dry-run --diff`, which exits 2 because `--diff` needs `--force` or `--reseed`. Every command written out whole in the docs had been run (AGENTS.md, Documents: run every command before you write it into a document); the composed one never existed as text, so nobody ran it until the reviewer did. Fixed in `4ade2daa` as "add `--force --diff` or `--reseed --diff` to that dry run".
- **Impact**: Where prose says "add `<flag>`", write out the whole command the reader will type and run it, the same as a command in a code block. A flag with a precondition (here: needs `--force` or `--reseed`) needs that precondition in the same sentence.
- **Category**: pitfall
- **Entity**: kit-setup
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: docs/faq.md
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-12-16] The rule counter for unprefixed uv runs counts `python -B` runs, including the kit's own Commands lines and the review skill's own command
- **Context**: scaffold-report-names-files, task-learnings Step 0 at the close: the digest of the task's two sessions (build and close) counted `uv-run-without-no-bytecode` 2 times in the build and 3 in the close.
- **Finding**: Of the 4 samples the digest shows, 3 run `python -B`, which writes no bytecode (two of them `review_core.py` runs, one being the command the post-task-review skill tells the reviewer to run); 1 is a real miss, an unprefixed `uv run --no-sync python -c` in the build that put `.pyc` files into the payload and failed publish-check in gate run 1. The rule in `.ai/rule-actions.json` has no `unless`: fired with `re.match`, as the extractor applies it, it counts `uv run python -B -m lemmi_ai_kit audit-skills --fail-on major` and `... publish-check`, the AGENTS.md Commands lines, and does not count `PYTHONDONTWRITEBYTECODE=1 uv run pytest ...` (the negative control).
- **Impact**: Read the samples before reading the count as misses. The rule needs an `unless` that accepts a `python -B` invocation, with a test that fires it at both Commands lines and at an unprefixed `python -c` (work, not knowledge: no task file was written, because this layer may not write the main checkout's `tasks/`; the hand-over names it for the coordinator).
- **Category**: interaction
- **Entity**: session-retrospective, post-task-review
- **Home**: tasks:tasks/BUG-rule-action-python-b-unless.md
- **Enforce-via**: test
- **Verify-at**: .ai/rule-actions.json
- **Scope**: durable
