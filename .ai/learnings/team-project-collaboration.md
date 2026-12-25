## Interaction & Workflow Friction

### [2026-12-21] At each later spec gate, invoke plan-critic again and re-read its reference files; a pass walked from the first gate's read missed a Blocker
- **Context**: team-project-collaboration, design gate of a Large spec. The requirements gate had invoked the `plan-critic` skill and read its reference files. At the design gate, runs 1 and 2 followed the procedure from that earlier read without invoking the skill, and did not read spec-driven-dev's `design-guide.md` and `human-docs.md`. The owner asked whether plan-critic had been run with the proper skills.
- **Finding**: The pass run through the skill, with every table re-read and both spec-driven-dev references read, found 1 Blocker, 4 Majors and 3 Minors in a design two runs had passed.
  - The Blocker was a Step 2.7 sequencing gap: rebasing onto a held release-day branch before it was published.
  - Two Majors were Documentation Impact rows that only `human-docs.md`'s docs search finds: 3 docs, and the terms and data sources tables.
  - One Major was an output contract that tests pin.
  - The fresh reader of run 2 had read only the files its brief named, so it could not catch what the brief left out.
- **Impact**: At every gate, call the `plan-critic` skill again and re-read `dor-tables.md` and `review-dimensions.md`. Read the spec-driven-dev reference the gate's step names (`design-guide.md` and `human-docs.md` at the design gate) before writing the document. Give a fresh reader the project's sequencing constraints, such as held branches and release-day rules, so its brief does not narrow what it can see.
- **Category**: interaction
- **Entity**: LAK-S013, LAK-S004, cc:Skill
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/SKILL.md
- **Scope**: durable

## Common Pitfalls

### [2026-12-21] A mutant fired in a `cp -R` copy of a builder's tree tests the original, because the copied `.venv` points back at it
- **Context**: team-project-collaboration, Phase 1. Blind readers reviewed builder patches by firing mutants in their own scratch copies of the builder's `work/` folder.
- **Finding**: Two of the first eight readers said in their reports that every mutant first seemed to "survive". The copied `.venv` held a `pytest` script and an editable `.pth` file that both point at the original folder, so the tests imported the unmutated module. Each reader caught this only by printing the imported module's path, then reran with `uv run python -m pytest` and `PYTHONPATH=<copy>/plugins/core/src`.
- **Impact**: A reviewer's or builder's mutant run must prove it ran against the copy: print the imported module's path once, and show one mutant failing before trusting any pass. The other way out is to copy without `.venv` and run `uv sync` afresh.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S029
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-12-21] Two blind readers found a Major in every review round of two builder patches whose builders reported every mutant killed
- **Context**: team-project-collaboration, Phase 1, T1 (resolver) and T4 (`team-project` command). Each patch had 300 or more changed code lines, so the effort trial gave it two independent blind readers per round, each with one false claim planted.
- **Finding**: Every reader refuted its planted claim. The readers found a Major in each of the first 4 review rounds (both patches' first rounds and both first fix rounds), among them a staged credential passing `preflight`, a partial clone fetching from the remote, and a service written when the team project was unreadable. The builders had each reported all their own mutants killed, and in every one of those rounds a reader's own mutant survived. Two readers of the same round named the same Major on their own three times. One Major was the coordinator's own ruling, sent to a builder in a message and never written into the spec.
- **Impact**: Keep two blind readers for patches of this size. Write every ruling into the spec before a builder hears it. When a rule stops a run, write the case it must never stop at the same time: a stop for team projects twice stopped repositories of no team before that case existed.
- **Category**: pitfall
- **Entity**: LAK-S028, LAK-S005
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/SKILL.md
- **Scope**: durable

### [2026-12-21] A kit builder adding a CLI subcommand or a `find_program` caller must also change the registry row and the binding census
- **Context**: team-project-collaboration, T4, a new `team-project` subcommand in a new module that runs git.
- **Finding**: The gates went red in two files the task did not list. `assets/manifest.toml` needed the subcommand's `[[commands]]` row (`tests/test_registry_ids.py`). `tests/test_program_lookup.py` pins a census of `find_program` bindings, which the new import moved by one. A third catch came later: the publication-hygiene test forbids the name of the console-encoding variable in a message, and only a run in a git snapshot showed it.
- **Impact**: A task brief that adds a subcommand or a module calling `find_program` lists both files. Builders run `-m whole_surface` in a git snapshot, never in an export, where 52 tests fail on both sides.
- **Category**: pitfall
- **Entity**: LAK-C015
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-23] A coordinator's clone check that names test files per task misses a test file elsewhere that reads the changed module
- **Context**: team-project-collaboration, T6. Each patch was checked in a clean clone with the test files its task named, plus `-m whole_surface`.
- **Finding**: T6 moved a sentence into a finding's subject, the key an accepted-findings file matches on. 11 tests of `tests/test_accepted_findings.py` went red, and every team's accepted finding of that kind would have come back as new. No task named that file, so three rounds of checks and four blind readers passed it. T7's builder found it only because it ran the whole suite on T6's tree.
- **Impact**: Before committing a patch that changes a shared module, run the whole suite once in a clean clone, not only the task's named files. A batch may share one whole-suite run on its integrated tree.
- **Category**: pitfall
- **Entity**: LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/SKILL.md
- **Scope**: durable

### [2026-12-23] In a `git clone --no-local` of the local repository, `origin/main` is the local `main`, which can be stale
- **Context**: team-project-collaboration, T14 preparation: a trial rebase of the branch onto GitHub's `main` in a scratch clone.
- **Finding**: The clone's `origin` is the local repository, so its `origin/main` is the local branch `main`, not GitHub's. The trial replayed 858 commits instead of 15 and stopped on a commit that was not this work's. Fetching the source's `refs/remotes/origin/main` into the clone gave the right base.
- **Impact**: In a scratch clone of the local repository, fetch `refs/remotes/origin/main` explicitly (into, for example, `refs/remotes/gh/main`) and check its SHA before rebasing or diffing against main.
- **Category**: pitfall
- **Entity**: LAK-S028
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-23] Two whole-suite runs at once on one machine made the suite hang and time-edge tests fail
- **Context**: team-project-collaboration, overnight gates while builders and another session's suite ran on the same Mac (load average up to 14).
- **Finding**: One suite run hung for about three hours at low CPU; others took over an hour. `test_watch_workers.py`'s `future-dispatch` case computes "an hour from now" when the suite is collected, so it fails in any run longer than an hour; an interrupt test of `test_check_pushed.py` also failed under load. All passed when rerun alone.
- **Impact**: Run one whole suite at a time, cap it (`timeout`) with every test named in the log so a hang names its test, and rerun a single failure alone before calling it the patch's. The time-edge test needs its own fix on main.
- **Category**: pitfall
- **Entity**: LAK-S028
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-23] Recorded agent sessions failed on pages of outward steps that every reader had passed
- **Context**: team-project-collaboration, the publish and join runs, on pages that had passed their readers and a cold read of the batch.
- **Finding**: Real `claude -p` sessions followed the shipped page. Three cases failed and two failed in part: the approval table came before the address was known, a host's error was paraphrased where the page asks for its words, a commit trailer was in no table, and a joined member's session got none of the team's rules. After the fixes the same cases passed on the final build.
- **Impact**: A page that leads an agent through steps on another system is not done until a recorded session has followed it from the person's first sentence to the last step, once on the first complete page and once on the final build. Readers check what a page says; only a run shows what an agent does with it.
- **Category**: pitfall
- **Entity**: LAK-S001, LAK-C015
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/kit-setup/references/team-project.md
- **Scope**: durable

### [2026-12-23] A status command that shares its composition with the writer reports only what the writer writes
- **Context**: team-project-collaboration, `team-project status` and the `CLAUDE.md` that `parent-claude --write` creates.
- **Finding**: The writer left out the import of the team's rules, and `status` compared the file with the same composed text, so it said `ready` while no session loaded the rules. Unit tests of both passed. A session started in the folder showed it at once.
- **Impact**: A check of a written file states what the reader of that file needs (here: the rules load), in its own words, and does not compare with the writer's output. Prove it once against the program that reads the file.
- **Category**: pitfall
- **Entity**: LAK-C015, LAK-C009
- **Home**: comment:plugins/core/src/lemmi_ai_kit/team_project.py
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/team_project.py
- **Scope**: durable

### [2026-12-23] `git remote set-url` keeps the old remote-tracking refs, so `--not --remotes=origin` trusts an address that is gone
- **Context**: team-project-collaboration, `preflight`, which reads the commits a push to `origin` would send.
- **Finding**: After `set-url`, `refs/remotes/origin/*` still name what the old address held, and `git rev-list HEAD --not --remotes=origin` leaves those commits out though the new address has none of them. `--not --remotes` with no name is worse: it leaves out what any remote holds. Only `git remote remove origin` followed by `git remote add` drops every old ref.
- **Impact**: Name the remote in `--remotes=<name>`. Text that tells a person to change an address before a check of unpushed commits says remove and add, never `set-url`.
- **Category**: pitfall
- **Entity**: LAK-C015
- **Home**: comment:plugins/core/src/lemmi_ai_kit/team_project.py
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/team_project.py
- **Scope**: durable

### [2026-12-23] A text pattern matches chance bytes, so a check extended to binary content refused ordinary media files
- **Context**: team-project-collaboration, `preflight` after it began to read the content behind git-lfs pointers.
- **Finding**: The drive-letter pattern for an absolute home path matched random bytes in 17 of 17 mp4 files and 23 of 23 heic files a reader tried, and the refusal had no way on. All tests passed, because each binary fixture was a few bytes long. The fix took a set of 353 real media files from 239 refused to 1.
- **Impact**: Before a check reads a new kind of content, run its patterns on random bytes of a real file's size and on real files of that kind, and keep one such case as a test.
- **Category**: pitfall
- **Entity**: LAK-C015
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/src/lemmi_ai_kit/team_project.py
- **Scope**: durable

### [2026-12-23] A restart emptied every working root again; only patches and evidence kept in the spec folder survived
- **Context**: team-project-collaboration, the third fix round, when the machine restarted.
- **Finding**: All working roots, clones and fixtures lay in the session scratchpad and the system's temporary folder, and all were gone. The builder's patch, the reports and the run records had been copied to the spec folder, so the roots were rebuilt and no finished work was lost.
- **Impact**: Put working roots of a task that spans sessions in a folder of its own under the user's cache folder, and copy each patch and run record to the spec folder when it is made, not at the end.
- **Category**: pitfall
- **Entity**: LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable
- **Repeats**: .ai/learnings.md: A reboot emptied the session scratchpad and OS temp, and a planning workflow that kept every draft there could be rebuilt only from its agents' transcripts

### [2026-12-23] Git at a workspace root prints nothing for a path inside a nested repository, and a check that reads no output as clean says yes over uncommitted work
- **Context**: team-project-collaboration, `close_state.py` in a team project whose services are cloned inside it.
- **Finding**: `git status -- <service>/<file>` in the outer repository prints nothing and exits 0, whether the service is ignored or not, so `Safe to close: yes` stood over an uncommitted file. A submodule's file and a worktree in an ignored folder read the same. Two rounds of fixes that measured every form each brought a new false yes: a file the outer index held, then a pattern matched on disk, which misses a deleted file. The third refuses a pattern or a link that can reach another repository.
- **Impact**: A check that takes paths first asks which repository holds each one (the nearest folder with a `.git`), measures it there, and still asks the outer git. A form it cannot measure is refused by name, never guessed. Test it with a dirty service, a pattern beside a deleted file, a link, `.` and a clean service that nothing ignores.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: comment:plugins/core/skills/post-task-review/scripts/close_state.py
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/close_state.py
- **Scope**: durable

### [2026-12-23] A gate that looks only for the kit's own file stops work although the project has already written the same knowledge elsewhere
- **Context**: team-project-collaboration, spec-driven-dev's stop for a missing team map.
- **Finding**: With the services described in a loaded `AGENTS.md`, a recorded session read the table, quoted it, and still stopped before the design, because the page asks for the kit's own block. The rule had passed every review as written. After the page named the project's own description as enough, the same request was planned from it.
- **Impact**: When a page stops for a missing kit file, name what else holds that knowledge and let it stand in, with file and lines quoted. Try the page once on a project that never ran the kit's setup.
- **Category**: pitfall
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/multi-service.md
- **Scope**: durable

## External Service Quirks

### [2026-12-23] What Claude Code loads can be measured offline in about a second, and a session scratchpad loads no instruction file
- **Context**: team-project-collaboration, the checks of which `CLAUDE.md` and `AGENTS.md` a team member's session gets.
- **Finding**: A shipped message said that a folder's import cannot load; two readers refuted it in minutes by running the client with an `InstructionsLoaded` hook, an empty home folder and a dead API address, at no token cost. Separately, fixtures built inside a session's scratchpad loaded no `CLAUDE.md` or `AGENTS.md` at all (the debug log says so), which voided a first set of runs. Measured on Claude Code 2.1.357.
- **Impact**: Before a message or a page says what a host loads or cannot do, read the host's page and run the client offline with that hook, with one file known to load and one known not to. Keep such fixtures outside every session scratchpad.
- **Category**: external-api
- **Entity**: LAK-S001
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable
- **Repeats**: .ai/learnings/team-workspace-setup-audit.md: Claude Code refuses every CLAUDE.md and AGENTS.md under a session scratchpad, so an instruction-loading test built there reads as "not loaded"

## Pattern Discoveries

### [2026-12-23] A builder told to change no existing assertion narrows the design instead, and says so only when asked to report deviations
- **Context**: team-project-collaboration, T2 and T6. Briefs required existing tests to pass with no assertion changed.
- **Finding**: T2's builder narrowed the extractor's rule to session-scoped runs to keep a usage test green; behind it lay a caller the design had missed (`usage sweep`), which still created `.ai/` in services. T6's builder kept old placements the same way. Both reported it because their briefs asked for deviations, and the coordinator reversed or ruled each before review.
- **Impact**: A brief that forbids changing assertions also asks the builder to list every place it narrowed the design to keep an old test green; the coordinator rules on each before the readers start.
- **Category**: pattern
- **Entity**: LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-23] How to run a branch's kit in a real session without installing it, so that the record proves the approval rules
- **Context**: team-project-collaboration, the manual cases of the test plan.
- **Finding**: `git archive` of the tip into a folder and `claude -p --plugin-dir <folder>/plugins/core` load that build for one session and leave the installed plugin alone. A run shows that nothing happened before a yes only if its allow list, deny list and message are saved beside the stream: before the yes, allow reading tools and the kit's own commands, so an outward command tried early shows as denied. Bare repositories stand in for the git host. A turn took 1 to 40 seconds.
- **Impact**: Save message, allow list, deny list, build id and stream for each turn, and run the same scripts again on the final build.
- **Category**: pattern
- **Entity**: LAK-S001, cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-23] A hole in an approval table fixed on one path stays open on the others
- **Context**: team-project-collaboration, the publish and join steps, three page fix rounds.
- **Finding**: Each round fixed the table where a run or a reader had found it, and the next reader found the same hole on a sibling path: commits already made that the push also sends, the state the kit's own earlier step leaves (team files committed, no push yet), a new session with no list to approve.
- **Impact**: When an approval step changes, list every path that reaches an outward command, and walk each one from the state the step before it leaves, a new session included, before the page goes back to a reader.
- **Category**: pattern
- **Entity**: LAK-S001
- **Home**: readme:plugins/core/skills/kit-setup/references/team-project.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/kit-setup/references/team-project.md
- **Scope**: durable

### [2026-12-23] Code that imitates another program is compared with that program on random input, beside the hand-made table
- **Context**: team-project-collaboration, the reader of `CLAUDE.md` imports and `preflight`'s list of what a push sends.
- **Finding**: The hand-made table of import forms passed while a random sample of 30,000 files found one more false `present`. For the push, `git rev-list --objects HEAD --not --remotes=origin` gives an independent answer: on 200 random histories the old code missed 5 credentials and refused 5 files that were not sent, and the new code did neither on 800.
- **Impact**: Give the builder's brief the program that knows the answer and ask for a random comparison with a printed seed, plus a deliberately weakened copy that the comparison must catch.
- **Category**: pattern
- **Entity**: LAK-S028, LAK-C015
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable
