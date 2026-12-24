## External Service Quirks

### [2026-12-23] `claude plugin list` also lists packs that are off here, and reads a project's own settings only at its root, so a text that uses it as a test asks for "enabled" and says "at the project's root"
- **Context**: skill-copy-drift-audit: the audit's new NOTE names this command as the test for "may this old copy of a kit skill be deleted". The readers of both fix rounds ran it (Claude Code 2.1.357, an isolated configuration, a local marketplace).
- **Finding**: A pack installed at project scope for another project, and a pack installed for the user and then disabled, are both in the list, as `✘ disabled`. With a pack on for the user and off in the project's committed `.claude/settings.json`, the list says `✘ disabled` at the project's root and `✔ enabled` one folder down. So the NOTE's first test, "installed (`claude plugin list` shows it)", passed for a pack that does not supply the skill, and its second, "run in it, must say enabled", passed one folder below the root. Each cost one more change to the text.
- **Impact**: Write "run at the project's root, must say enabled", and say that it shows only the reader's own set-up, never a teammate's. Before a text names a command as the test of a condition, run the command in every state where the condition is false, and once from a subfolder.
- **Category**: external-api
- **Entity**: LAK-C004, cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/checks.py (`_kit_name_findings`)
- **Scope**: durable

## Common Pitfalls

### [2026-12-23] A report-only finding is still an order to an agent told to fix the output, so advice that deletes something carries its whole condition in the same sentence
- **Context**: skill-copy-drift-audit: the text of the shared-name NOTE of `audit-skills`, over the patch review and two fix rounds.
- **Finding**: The first text said "Delete a copy of a kit skill" and kept the condition, that the kit pack is installed, in the sentence before. A project with Core alone that followed it would have deleted its only copy of another pack's skill. The next text also sent the reader through a link to the folder behind it, under a condition that asked only about Claude Code's packs, although Codex or another project may read that folder. No test can hold this: three mutants that dropped or loosened the condition passed the test files, and the testing model bars pinning a sentence.
- **Impact**: Put every condition of a destructive step in the sentence that names the step, and ask the question again for each thing the advice newly reaches. Then give the printed text alone to a reader who has not seen the code, with planted cases where deleting is wrong, and record what the reader would delete.
- **Category**: pitfall
- **Entity**: LAK-C004
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/checks.py (`_kit_name_findings`)
- **Scope**: durable

### [2026-12-23] A test that sets by hand two inputs the program takes from one source can run a state the program never reaches, and a silent check then passes it
- **Context**: skill-copy-drift-audit: the test that an unreadable skill catalog makes the audit say that shared names are unchecked.
- **Finding**: The test broke `load_manifest` and still passed `shipped=frozenset({"orchestrate"})` to `audit_skills`. On the command line both come from `load_manifest`, so `shipped` is `None` whenever the catalog cannot be read. A mutant that ran the check only when `shipped` is known passed `tests/test_checks.py` and `tests/test_cli.py`, and on the command line it said nothing about shared names in a project with no `CLAUDE.md`. With `shipped=None` and both notes expected, the test fails on that mutant.
- **Impact**: For each argument a test sets by hand, look up where the real caller gets it, and when two come from one source, break or set them together. Add the mutant that skips the check in the state the real caller produces.
- **Category**: pitfall
- **Entity**: LAK-C004
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_checks.py (`test_an_unreadable_catalog_leaves_kit_names_unchecked`)
- **Scope**: durable

### [2026-12-23] In a `git archive` export, basedpyright reads the kit's package from the editable install of the environment it finds, so its errors there are about another tree
- **Context**: skill-copy-drift-audit: the plan's prototype was type-checked in an export with another checkout's environment, and the errors named an attribute the export does have.
- **Finding**: Reproduced on 2026-12-23: a name added only to the export's `manifest.py` and imported by a file beside it is an "unknown import symbol" (3 errors, exit 1), also with `--pythonpath` naming a clone's own environment, because that environment's editable install points at the clone. With `PYTHONPATH=<export>/plugins/core/src` the same file has 0 errors. Ruff reads the export either way.
- **Impact**: Type-check in a clone with its own `uv sync --dev`, or set `PYTHONPATH` to the export's `plugins/core/src` and first show, with a name that only the export holds, that the export is the tree being read.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: pyproject.toml (`[tool.basedpyright]`)
- **Scope**: durable

### [2026-12-23] `audit-skills` takes every skills folder with no plugin manifest beside it for a project's folder, a personal skill root and a pack copied without its manifest included
- **Context**: skill-copy-drift-audit: where the new shared-name check runs, tried by the patch reader and again at the freeze.
- **Finding**: The command passes `claude_md=None` only when `.claude-plugin/plugin.json` or `.codex-plugin/plugin.json` lies beside the skills folder. So `--skills-dir` on a folder laid out as a personal skill root, with one kit-named skill, prints the project's NOTE ("1 project skill(s) share a name with a kit skill"), and a pack's `skills/` copied without its manifest prints every name in it.
- **Impact**: When a check is meant for projects only, gate it on `claude_md is not None`, and read its text against these two folders as well, because it is printed for them too.
- **Category**: pitfall
- **Entity**: LAK-C004
- **Home**: comment:plugins/core/src/lemmi_ai_kit/checks.py:audit_skills
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cli.py (`_cmd_audit_skills`)
- **Scope**: durable

### [2026-12-23] A planted project for `audit-skills --fail-on minor` needs `metadata.type` in every hand-written skill, or the plant's own MAJOR sets the exit code
- **Context**: skill-copy-drift-audit: the planted projects that show the shared-name NOTE failing no `--fail-on` level.
- **Finding**: A fix builder's first plant and a fix reader's plant both exited 1, for `metadata.type missing` in the skills they had written by hand (the reader's plant also held links to files it had not copied), not for the NOTE under test. Run again at the freeze, one plant exits 0 with the field and 1 without it.
- **Impact**: Give each planted skill the frontmatter the audit asks for, read the list of findings before the exit code, and run the same plant at the base: only a difference between the two runs is about the change.
- **Category**: pitfall
- **Entity**: LAK-C004
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/checks.py (`audit_skills`)
- **Scope**: durable
