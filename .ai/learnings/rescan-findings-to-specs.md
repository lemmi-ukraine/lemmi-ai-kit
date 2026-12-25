## Common Pitfalls

### [2026-12-24] A working copy on an old branch hides most of the lessons, and one of the hidden ones named the defect the plan then carried
- **Context**: rescan-findings-to-specs, planning the change to how the session extractor names a project's folder. The working copy stands on an old branch with 12 files in `.ai/learnings/`; the tip the plan is built on (`0b9e1ac1`) holds 74.
- **Finding**: `extractor-dotted-folder-names.md`, one day old and only at the tip, says that Python's `mkdtemp` puts an underscore into a folder name by chance and that a test must name the planted store by the whole measured rule. The plan's edit left the fixtures on the old rule. Its tests passed (1,023 of them) and failed in the next whole run, and the edit had also missed a second script that holds a copy of the same rule. By the draw alone (8 characters out of 37) about one temporary folder in five holds an underscore, so the change would have made CI fail at random.
- **Impact**: when a plan is pinned to a commit, search the lessons and the code for the changed rule at that commit (`git grep <pattern> <commit> -- .ai/learnings plugins tests`), not in the working copy. Search for the rule's own expression as well as the function's name, since a copy has another name.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S008
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/memory_routing_join.py (project_folder_names)
- **Scope**: durable

### [2026-12-24] "No case known" in a list of suggestions meant that nobody had searched our own records: for at least 15 of 94 rows they held one
- **Context**: rescan-findings-to-specs: five research runs over outside repositories gave 94 suggestions, each with a harm column, and the ranking used that column.
- **Finding**: the challengers and a skeptic searched our records (lessons, retrospectives, hand-offs) for each row and found a recorded case or a measurement for at least 15 rows that the list marked as having none. The citations of the outside code held; the statement about our own side did not, and the ranking fell with it.
- **Impact**: a harm column says what was searched and with which control word, or reads "not searched". Search our own records for every row before ranking, because that costs one command a row, and do not read "no case" from a run whose subject was somebody else's code.
- **Category**: pitfall
- **Entity**: none
- **Home**: skill:practice-fit
- **Enforce-via**: template
- **Verify-at**: none
- **Scope**: durable

### [2026-12-25] Test folders that no run cleared filled the disk in the middle of a build, and the first sign was a git command that failed
- **Context**: rescan-findings-to-specs, building two plans on a disk with little room: three whole-suite runs in eight parallel parts and two builders, each run with a fresh `--basetemp` folder, none cleared afterwards.
- **Finding**: the three suite runs left 20 folders of 90 to 940 MB each (5.4 GB together by `du`), the builders six more (2.6 GB), and each scratch clone with its own `.venv` counted 396 MB. With 0.9 GB free, `git checkout` in a new clone failed on `index.lock: No space left on device`, the next command of the loop ran on the half-made clone, and the shell tool itself then refused to start, so the state had to be read back before anything was trusted. The guide's rule to clear a green run's folder in the same command was in the brief's sources and in no brief.
- **Impact**: a brief or a script that makes test folders clears each one in the command that ends green, and a script in parts does it part by part. Read `df -h` before a wave and before a suite in parts, and count about 2 GB for one whole run in eight parts. After a full disk, check the last commands' results before going on: a loop without `set -e` had carried on.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: docs/working-on-the-kit.md (Tests that read every shipped file)
- **Scope**: durable

### [2026-12-25] A script that starts test parts with `&` makes every test that sends an interrupt fail, and four runs in a row were read as "depends on timing"
- **Context**: rescan-findings-to-specs: the whole suite in eight parts, started side by side by one bash script. One test (`tests/test_check_pushed.py`, the interrupt while the remote is asked) failed in each of four runs and passed alone, 3 of 3, so three records called it a timing test.
- **Finding**: a shell without job control starts a background job with the interrupt signal ignored, and every child inherits that, so the program under test never saw the interrupt the test sends. The same test on the same commit passed in the foreground (2 s) and failed as a background job (31 s); with `set -m` at the top of the script it passes both ways.
- **Impact**: put `set -m` into a bash script that runs tests in the background. When a test fails in every parallel run and passes alone, compare how it was started before calling it flaky: run it once in the foreground and once as a background job, which takes under a minute.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: tests/test_check_pushed.py (test_an_interrupt_while_the_remote_is_asked_leaves_nothing_running)
- **Scope**: durable

## External Service Quirks

### [2026-12-24] `gh pr diff` refuses a pull request of more than 20,000 changed lines, so a loop that hides its errors skips exactly the largest one
- **Context**: rescan-findings-to-specs, listing which open pull requests touch the files a plan would change: a shell loop over 22 requests with `gh pr diff <n> --name-only` and the error stream thrown away.
- **Finding**: #152 (70 files, 23,098 added lines) answered `HTTP 406: Sorry, the diff exceeded the maximum number of lines (20000)` with exit code 1, also with `--name-only`, and the loop printed nothing for it. The list looked complete.
- **Impact**: list files with `gh pr list --state open --limit 100 --json number,changedFiles,files` and compare the length of `files` with `changedFiles` for each request (22 of 22 equal on 2026-12-24). In any loop over requests, print each exit code and count the answers against the requests.
- **Category**: external-api
- **Entity**: cc:Bash
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: script
- **Verify-at**: none
- **Scope**: durable

## Pattern Discoveries

### [2026-12-24] A plan made of exact old and new texts can be tried before it is presented: applying it in a clone and running the suite found what two readings had not
- **Context**: rescan-findings-to-specs: three plans, 18 rows, every edit held in one script that refuses an old text not present exactly once, applied to a scratch clone of the pinned commit.
- **Finding**: before any reader saw the plans, the runs showed a missing import, a test stub that takes its argument by position only, five tests that state the old behaviour, two wrong line counts, a second copy of a changed rule, and tests that would fail at random. The whole suite in eight parallel parts took 4 to 9 minutes a run. (Counted again the same day: the script holds 22 rows, not 18, and only the touched test files were run under the oddly named temporary folders, which took 15 seconds; the whole suite was not.)
- **Impact**: when a plan's changes are small enough to write out, keep them in a script beside the plan, apply it to a clone, run the whole suite twice (the second time with the temporary folder under a name with an underscore and a dot), and name in the plan every test that changes. Claim "no other test turns red" only from the final run.
- **Category**: pattern
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: script
- **Verify-at**: none
- **Scope**: durable
