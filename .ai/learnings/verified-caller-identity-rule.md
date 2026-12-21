## Common Pitfalls

### [2026-12-21] `lint changelog` reads `.ai/ai-changelog.md`, never `CHANGELOG.md`, so it says nothing about a published changelog entry
- **Context**: verified-caller-identity-rule: the plan's AC-07, the builder, the patch reader, the fixer and the fix-diff reader each ran `lint changelog` as the check of the new `CHANGELOG.md` entry; the branch held no `.ai/ai-changelog.md` entry until the freeze.
- **Finding**: The lint's target map (`_FILE_TARGETS` in `checks.py`) sends `changelog` to `.ai/ai-changelog.md`. In exports of the tip, a `CHANGELOG.md` entry with its `Why` line removed still printed `LINT PASSED (0 finding(s))` (exit 0), and the same removal in `.ai/ai-changelog.md` printed `LINT FAILED (1 finding(s))` (exit 1). The published file is read by tests instead (`tests/test_changelog_adopter_action.py`, `tests/test_release_entries.py`).
- **Impact**: Name the tests that read `CHANGELOG.md` as the check of an entry there, and cite `lint changelog` only for an `.ai/ai-changelog.md` entry: an acceptance row that cites the lint for `CHANGELOG.md` measures nothing.
- **Category**: pitfall
- **Entity**: LAK-C003, LAK-S015
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: lint
- **Verify-at**: plugins/core/src/lemmi_ai_kit/checks.py (`_FILE_TARGETS`)
- **Scope**: durable

### [2026-12-21] Acceptance commands that read `.specs/` or `tasks/` must name the main checkout: a worktree has neither, and `grep -f` on the missing list prints nothing
- **Context**: verified-caller-identity-rule: plan-critic run 1 found the plan's held-file check pointing into a `.specs/` folder the build worktree lacks.
- **Finding**: Both folders are in `.git/info/exclude`, so they exist only in the checkout that wrote them (45 of 46 worktrees lacked them when the plan was written). `grep -x -F -f <missing file>` exits 2 with no output, which a reader of the output takes for "0 held".
- **Impact**: In any command a worktree runs, give the main checkout's path to a `.specs/` or `tasks/` file, plant a control line in a copy of the list, and read an exit 2 as not measured.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: AGENTS.md (Layout: `tasks/` and `.specs/` are in `.git/info/exclude`)
- **Scope**: durable

### [2026-12-21] A gate clone at a pinned commit fails a release test until it holds the tags, and a hard-linked local clone can fail outright
- **Context**: verified-caller-identity-rule: the spec writer's clone at a pinned commit for the plan's gates, and the readers' clones of the branch.
- **Finding**: A clone made with `--revision=<sha>` holds no tags, and `test_every_version_tag_has_its_release_entry` then fails with "could not measure", which reads like a defect of the change under test; fetching `'refs/tags/*:refs/tags/*'` from the local repository cleared it. In a scratch folder that refuses hard links, `git clone --local` failed and `--no-hardlinks` worked.
- **Impact**: Make a gate clone with `git clone --no-local`, compare its tag count with the source's before the suite runs, and fetch the tags from the local repository when they differ.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: tests/test_release_entries.py (`test_every_version_tag_has_its_release_entry`)
- **Scope**: durable

### [2026-12-21] A fragments-joined scan over a list of short or common words reports ordinary prose
- **Context**: verified-caller-identity-rule: the builder's extra scan of the branch's added lines and commit messages against a list of 66 forbidden terms, with every non-alphanumeric character stripped from both sides.
- **Finding**: 5 terms of 2 to 10 normalised characters matched ordinary words and phrases across word boundaries, while the plain count of each in the original text was 0. Joining fragments is sound for a long identifier, such as a 32-digit session id, which the public-repository rule asks to be scanned that way.
- **Impact**: Give a joined scan a length floor, or word-boundary rules, for terms made of common words; keep the plain scan as the gate, and read each joined hit before acting on it.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: AGENTS.md (This repository is public)
- **Scope**: durable

### [2026-12-21] A probe kit whose mutants anchor on the text it probes stops at the first fix to that text, and its runner hides why
- **Context**: verified-caller-identity-rule: the plan's probe kit for the route-walk test, run on the fix round's text.
- **Finding**: One mutant's anchor, a clause the fix rewrote, no longer occurred. The controls script asserts that each anchor occurs once and stops; the assertion goes to stderr, and the runner prints only stdout, so the summary read `controls 8 of 8 (exit 1); mutants 1` with no reason given.
- **Impact**: Ship a probe kit's anchor update in the same round as the fix that moves its text, and make a probe runner print the tail of a failed control's stderr.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-21] `echo "... $(cmd) ... rc=$?"` prints the exit code of the substitution, not of the command before the line
- **Context**: verified-caller-identity-rule: the patch reader's control of the skill audit's 500-line cap.
- **Finding**: The first control printed the code of a command substitution inside the `echo`, not the audit's. Captured on the audit's own line, a 500-line `SKILL.md` gave 0 and a 501-line one gave 1.
- **Impact**: Capture `rc=$?` on its own line straight after the command it reports.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable
- **Repeats**: .ai/learnings/external-lessons-plugin.md: A pipeline's exit code is its last stage, so read each command's own code and print the denominator beside every zero

## External Service Quirks

### [2026-12-21] uv will not install a pinned older release offline even when the release sits in its cache
- **Context**: verified-caller-identity-rule: the offline probe environments for FastAPI 0.166.0 and 0.115.6, built by the builder, the patch reader, the fixer and the fix-diff reader.
- **Finding**: `uv pip install --offline 'fastapi==0.115.6'` refuses ("needs to be downloaded from a registry") while the unpacked release is in uv's cache. The only offline route was copying the cached package folders and their `dist-info` over a newer install, which then runs the newer install's pydantic, not the one the old release shipped with. The cache also lacked a pydantic-core wheel for Python 3.12 and python-multipart, so environments were rebuilt on 3.13 and the missing package copied in.
- **Impact**: Label a copy-over environment as such in every result it produces, list the dependency versions it actually ran, and record a claim about the old release's own dependencies as unmeasured.
- **Category**: external-api
- **Entity**: cc:Bash
- **Enforce-via**: prose
- **Scope**: durable

## Pattern Discoveries

### [2026-12-21] Each branch of a guard needs a planted case that its removal turns red, shown by one mutant per branch
- **Context**: verified-caller-identity-rule: the route-walk test that `python-conventions`' reference ships, in its plan and in its first fix round.
- **Finding**: Twice in one task a branch of the walk had no planted shape: the plan's first walk read the query, header and cookie parameter lists with nothing planted there, and the fix round's subclass case first stood, in scratch, with no subclass plant. Each time a mutant that deleted the branch left the planted test green. Typing one existing planted shape with the subclass killed that mutant and kept the planted-shape count the plan had ruled. The fix-diff reader then ran the old and the new walk over the same variants: each subclass shape the old walk missed and the new one found showed both that the variants hit the defect and that the fix closed it.
- **Impact**: For every branch a guard adds, delete it in a mutant and fire the guard's own test; when a fix adds a branch, re-plant until that mutant dies, and read the fix by running the old and the new guard over one variant set.
- **Category**: pattern
- **Entity**: LAK-S006, LAK-S038
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/mutant_run.py
- **Scope**: durable

### [2026-12-21] A mutant that survives on one release can be equivalent there, so count kills per version
- **Context**: verified-caller-identity-rule: the fix-diff reader's 10 mutants of the route walk, fired on FastAPI 0.166.0 and 0.115.6.
- **Finding**: 10 of 10 died on 0.166.0 and 9 of 10 on 0.115.6. The survivor, "no flatten", is equivalent on 0.115.6, which flattens included routers itself and has no `iter_route_contexts`.
- **Impact**: Report mutant kills per version, and name each equivalent mutant with its reason before calling a test weak.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-21] A copy-ready code block in a pack's reference must pass the gates that pack names for adopter code, which a run-time probe does not show
- **Context**: verified-caller-identity-rule: the route-walk test in `python-conventions`' `references/coding-patterns.md`, proven correct at run time on two FastAPI releases before the patch reader type-checked it.
- **Finding**: basedpyright in standard mode, run over the block as an adopter copies it, reported 1 error (`.path` read on a union-typed route) that every run-time check had passed, and the pack names basedpyright as a gate its test examples pass too. In default mode basedpyright exits 1 on warnings alone (0 errors, 8 warnings), so its exit code does not say whether an error was found.
- **Impact**: Extract each copy-ready block and run the pack's named gates over it (type check, lint) before it ships, and read the error count in the log, not the exit code.
- **Category**: convention
- **Entity**: LAK-S038
- **Home**: agents-rule
- **Enforce-via**: script
- **Verify-at**: plugins/python/skills/python-conventions/references/coding-patterns.md (`walk(getattr(route, "path", ""), dependant)`)
- **Scope**: durable

### [2026-12-21] A brief that moves a pack's stamp out of a plan must restate the plan's acceptance rows that need the stamp
- **Context**: verified-caller-identity-rule: the plan names six files, two of them the Python pack's host manifests; the builder's brief left the stamp to the freeze.
- **Finding**: With the stamp deferred, `publish-check` exits 1 for the changed pack by design (its one blocking probe is "payload changed since its version was set"), and the plan's "exactly the six paths" became four, so the builder's and the patch reader's acceptance tables each marked those two rows partly met; read against the plan alone, they look like failures.
- **Impact**: When a brief moves a step out of a plan, name in the brief the acceptance rows that move with it and the result each should give before the freeze.
- **Category**: convention
- **Entity**: LAK-C005, LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable
