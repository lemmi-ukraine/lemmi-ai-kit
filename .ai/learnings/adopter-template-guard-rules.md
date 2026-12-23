## Common Pitfalls

### [2026-12-23] "Only in the optional pack" is an absence claim: search every pack for the rule at the commit the entry lands on
- **Context**: adopter-template-guard-rules: the `CHANGELOG.md` entry said why the seeded template gains its go-ahead and question rules.
- **Finding**: The sentence said that both rules were only in the optional Orchestration pack. It stood in the plan through two plan reviews and in the build, and it was false twice at the landing commit: the question rules are also in the Prior Art pack, and the half of the go-ahead rule that covers a document's approval is in Core's `spec-driven-dev`. The patch reader found it by searching all packs for the rule's words.
- **Impact**: Before a changelog, a plan or a pull request says that a rule is "only in" or "nowhere in" a place, search every folder under `plugins/` for the rule's words, with a control that finds the known copy, and search again at the commit the text lands on.
- **Category**: pitfall
- **Entity**: LAK-S015, LAK-S013
- **Home**: skill:ai-changelog
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/SKILL.md
- **Scope**: durable

### [2026-12-23] An Adopter action keyed to the release a project was seeded from goes wrong: name the line by its first words and key the step to what the file holds
- **Context**: adopter-template-guard-rules: the Adopter action of an entry that changes the seeded `AGENTS.md`, corrected in two rounds.
- **Finding**: "Copy the new lines" named none of them, and the section one line belongs to is missing from the templates of 1.0.0, 1.1.0 and 1.2.0. The first correction said that a project seeded before 1.3.0 has no such section and copies it whole. That is false for a project that followed the 1.3.0 entry, which had told earlier projects to copy the section, so the step would have put a second copy in. "A project without that section copies it whole" holds for all of them.
- **Impact**: Write a copy step with each line's first words and its section, and with a condition the adopter can see in the file, never the release it was seeded from. Try the step by hand on a project seeded by each release whose template differs.
- **Category**: pitfall
- **Entity**: LAK-S015, LAK-C001
- **Home**: skill:ai-changelog
- **Enforce-via**: prose
- **Verify-at**: CHANGELOG.md (the entry of 2026-12-23 on the seeded AGENTS.md template)
- **Scope**: durable

### [2026-12-23] A clause cut to fit a byte budget carried half of the decision it stood for, and its size was checked while its meaning was not
- **Context**: adopter-template-guard-rules: the clause on changes to CI, code-owner, hook and agent-settings files.
- **Finding**: The decision had two halves: the change waits for the user's yes, and the pull request lists those files first. The 77-byte clause that the plan carried through two plan reviews held only the second half. It was found when the clause was to be built and someone read it against the decision's own words.
- **Impact**: When a rule is shortened to fit a limit, list what the decision asks, one item a line, and mark which words of the clause carry each item before you measure its bytes.
- **Category**: pitfall
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md ("Change CI, code-owner, hook or agent-settings files only on the user's yes")
- **Scope**: durable

### [2026-12-23] A cap met with a few bytes to spare turns every later review fix into a budget decision, and the old margin stays behind in the plan
- **Context**: adopter-template-guard-rules: the seeded template under a cap of 30,626 bytes.
- **Finding**: The plan left 4 bytes with every rule in, then 10 after a tightening. Two rounds of review wording took that to 3 and to 1, and one Minor of the second plan review stayed open because its fix would have crossed the cap. After the first round the plan still gave the old margin and the old line sizes in several rows, among them the risk row that says how much room the next rewording has.
- **Impact**: Set a text budget with room for one review round, about 50 to 100 bytes for five rule lines (a starting value, uncalibrated). Size each fix with every other fix applied, and after each round search the plan for the old total and the old margin.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S004
- **Home**: skill:plan-critic
- **Enforce-via**: script
- **Scope**: durable

## External Service Quirks

### [2026-12-23] Codex's default for `project_doc_max_bytes` can be read in its repository, in `codex-rs/config/defaults.toml`, and not in its `docs/config.md`
- **Context**: adopter-template-guard-rules: the template's budget rests on Codex reading an instruction file only up to 32,768 bytes, a number the plan had taken from the kit's own files.
- **Finding**: `gh api` with a GET on `repos/openai/codex/contents/codex-rs/config/defaults.toml` returned `project_doc_max_bytes = 32768` on 2026-12-21 and again on 2026-12-23. `docs/config.md` in that repository does not name the setting and points to the documentation site.
- **Impact**: Before a change relies on the 32,768 default, read it in that file and note the date. If it has moved, change the kit's own constant first.
- **Category**: external-api
- **Entity**: LAK-C003, LAK-S001
- **Home**: comment:plugins/core/src/lemmi_ai_kit/service_index.py:SIZE_LIMIT
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/service_index.py (`SIZE_LIMIT`)
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] Check a rule line for an always-loaded file by asking a reader who has not seen its plan what to do in named cases
- **Context**: adopter-template-guard-rules: five rule lines for the seeded `AGENTS.md`, approved after two plan reviews, green in every test and equal to the plan byte for byte.
- **Finding**: The patch reader wrote down what the lines told it to do in ten cases before it opened the plan, and the fix reader did the same in five. The two reads led to five wording fixes that the plan reviews had not asked for. Over all rounds of the task the same shapes came back. An exception written for one case ("a spec's approval stop") reads as a ban in the cases it does not name, here the approval of a bug-fix plan. "Do not retry in another form" also bans the remedy a refusal names. A list of remedies after a colon binds every trigger before it. A rule on generated files covers the file it is seeded into, whose footer says it is generated. A literal to copy has to parse as it stands.
- **Impact**: Give the reviewer of a rule line cases and no plan: the plain case, the neighbouring case the line does not name, the second time the same thing happens, and the file the line itself lives in. Compare the answers with the intent, and count a case with two possible answers as a finding.
- **Category**: pattern
- **Entity**: LAK-S006, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: template
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md ("Ask only what you cannot settle")
- **Scope**: durable

### [2026-12-23] A plan that gives its new lines whole needs a check that reads those lines from the plan, not from a second copy in the script
- **Context**: adopter-template-guard-rules: the script that applies the approved lines to the base template and prints the size.
- **Finding**: The first script held the lines as strings, and its check failed at the first rewording. The second reads the fenced blocks under the plan's approved-text heading and fails when a block or an anchor line is missing. Through three rounds of approved wording the builder, the fixer, two readers and the freeze each compared the committed file with its output by `cmp`, and only the plan had to change.
- **Impact**: Keep approved text in one place, the plan, and have the script parse it from there. Fire the script once at a copy of the plan with a block removed, and fire `cmp` once at the old file, before you trust either.
- **Category**: pattern
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-23] Run the whole-surface tests on a plan's approved text before the approval, because reading the plan does not show what those tests forbid
- **Context**: adopter-template-guard-rules: the plan's trial in a clone with its own `uv sync --dev`.
- **Finding**: Reading the changelog text in the first plan review did not show its one Blocker. A run of the tests marked `whole_surface` on a clone with the text applied, about one minute long, did: a package path written without its pack's folder. Found then, it cost one edit of the plan. Found after the approval, it would have needed a change row and a second agreement.
- **Impact**: For a plan that gives shipped text whole, apply the text in a scratch clone and run `pytest -m whole_surface` before you ask for the approval.
- **Category**: pattern
- **Entity**: LAK-S013
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_repo_path_references.py
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] In the seeded `AGENTS.md`, "workflow" means a skill workflow, so a rule about pipelines says "CI"
- **Context**: adopter-template-guard-rules: the wording of the rules on CI files.
- **Finding**: All 16 lines of the template that held "workflow" before this change meant a skill or an AI workflow. A draft rule on "workflow files" would have read as a rule about skills.
- **Impact**: Write "CI workflow" or "CI files" in the template when you mean a pipeline, and search the template for a word's present sense before you use it in a new line.
- **Category**: convention
- **Entity**: LAK-S001
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md
- **Scope**: durable
