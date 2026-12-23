## Common Pitfalls

### [2026-12-23] A rule about a folder's name must read the path as typed and the resolved path, and its error must show the one that broke the rule
- **Context**: cli-repeated-option-refusal: `scaffold` refuses a target that is a `.ai` folder or lies inside one; the patch reader and the fix-diff reader fired links at it.
- **Finding**: The first version read `Path(target).resolve()` alone. A `.ai` that is a link to a folder of another name passed it, and 20 files were written into the linked folder, because the resolved path holds no `.ai`. The path as typed alone misses the other direction, a link with an ordinary name that leads into a `.ai` folder. Once both were read, the error printed only the typed path, so for that second link it called an ordinary folder a `.ai` folder and gave no reason.
- **Impact**: Check both paths, plant one link in each direction, and print the typed path first, adding where it leads when only the resolved one breaks the rule.
- **Category**: pitfall
- **Entity**: LAK-C001
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cli.py (`_cmd_scaffold`)
- **Scope**: durable

### [2026-12-23] `Path.absolute()` keeps `..` where `os.path.abspath` folds it, so a check on the parts of a typed path changes its answer with a tidy-looking rewrite
- **Context**: cli-repeated-option-refusal: `scaffold` reads the parts of the target as typed and refuses one that is `.ai`; the fix-diff reader's mutants.
- **Finding**: `scaffold ..` run from inside `.ai/`, and `scaffold .ai/..` from the project root, name the root and are taken, because `os.path.abspath` folds the `..`. With `Path(args.target).absolute()`, the usual pathlib replacement, the parts still hold `.ai` and both are refused; `tests/test_cli.py` and nine more test files stayed green on that mutant until a test walked out of the folder.
- **Impact**: Fold `..` before reading the parts of a typed path, and give every such check a control that starts inside the refused folder and walks out of it.
- **Category**: pitfall
- **Entity**: LAK-C001
- **Home**: comment:plugins/core/src/lemmi_ai_kit/cli.py:_cmd_scaffold
- **Enforce-via**: test
- **Verify-at**: tests/test_cli.py (`test_scaffold_takes_a_target_that_walks_out_of_a_kit_folder`)
- **Scope**: durable

### [2026-12-23] A doc warning that says "another `--x`" means a second one or a different one, and a fix that ends one reading does not end the other
- **Context**: cli-repeated-option-refusal: the team usage page warned against `|| true`, `continue-on-error` or "another `--base`" in the job that runs `usage check`; the patch made a repeated option exit 2 and removed the third warning as out of date.
- **Finding**: Only the repeat had stopped working. One `--base` pointed at `HEAD` still passed a change that `--base main` refuses, so the page had lost a true warning on the subject it exists for. Each new sentence was true, so a check of the new text alone found nothing; the patch reader found it by running both readings.
- **Impact**: Before a fix deletes a warning, write down each reading of its words, run each one on the patched tree, and keep the warning for every reading that still holds.
- **Category**: pitfall
- **Entity**: LAK-C012, LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: docs/sharing-usage-with-a-team.md ("The verdict")
- **Scope**: durable

### [2026-12-23] A census of commands and a line-based search both miss the doc that describes a behaviour, once by its words and once by a line break
- **Context**: cli-repeated-option-refusal: the plan looked for docs that the refusal of a repeated option would make false; plan-critic run 2 found two it had missed.
- **Finding**: The census listed every command that repeats an option (none) and could not see prose that says what a repeat does. The regex beside it had no "only", so it missed "keeps only the last", and it read line by line, so it missed "another `--base`" split over two lines. A search for the behaviour's result in nine phrasings, with every run of whitespace read as one space and planted hits and near misses fired first, listed both.
- **Impact**: When a change alters a documented behaviour, search the docs for what the behaviour does, not only for its commands, and fold whitespace, line breaks included, before matching.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S013
- **Repeats**: .ai/learnings/cold-read-wave-1-fixes.md: A sweep for a corrected claim by its phrases, then in other words, missed the same claim in a third shape; a search by its subject finds it
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: docs/authoring-a-pack.md (`--skill` takes one name)
- **Scope**: durable

### [2026-12-23] pytest heads a failure section with a single underscore when the test id is long, so a parser that expects a run of them reads a few sections and reports them as all
- **Context**: cli-repeated-option-refusal: sorting 48 red cases by the reason each failed, from the saved log of the run on the base.
- **Finding**: pytest pads the section title to the terminal width and falls back to one underscore on each side when the id fills the line. A pattern that asks for five or more read 2 of the 48 sections; one that takes one or more read 48. Nothing in the short output says that sections are missing.
- **Impact**: Match a section head with one or more underscores, and compare the section count with the count of `FAILED` lines in the same log before reading any figure from it.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Scope**: durable
