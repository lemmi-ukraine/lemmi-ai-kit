## Common Pitfalls

### [2026-12-23] A guard that asks several files is tested only when the matching file sits between two that do not match, and a bad value is planted alone as well
- **Context**: extractor-dotted-folder-names: a session folder counts as the project's own when any main-session transcript in it records the project as the first directory it started in. The first tests planted one transcript with at most one recorded directory; the fix round added a neighbour's transcript, always sorted before the matching one, and a damaged value, always beside a good session.
- **Finding**: both sets were green on correct code and blind to wrong code. On the first set two blind readers' mutants survived for "only the first file", "the last directory decides" and "a sub-agent's file counts"; on the second, "only the last file", "only the first record" and "a damaged value counts as a match" survived in both scripts, and a second fix round had to close them. A match that sorts last lets "only the last" pass as "any", and a damaged value beside a good one shows that the search goes on, not that the value matches nothing.
- **Impact**: for a rule over several files or records, plant the match between two that disagree with it, put a record without the field before the one that carries it, and run each bad value once with nothing good beside it, asserting the refusal's words. Then fire one mutant per wrong reading: first only, last only, every one, first record only, bad value matches.
- **Category**: pitfall
- **Entity**: LAK-S008
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/test_memory_routing_join.py
- **Scope**: durable

### [2026-12-23] A mutant run over a copy of one skill's folder can be red before the first mutant, and then every mutant reads as killed
- **Context**: extractor-dotted-folder-names: three of the reviews' own mutant runs copied `session-retrospective/` alone and ran its two test files whole. Tests in them read the pack's hooks (`parents[3] / "hooks"`), so the unchanged copy already failed, 61 tests in one count, and one run's 17 "killed" verdicts were thrown away.
- **Finding**: the store's advice to copy a script and its test into a fresh folder (external-lessons-plugin, 2026-12-21) holds only for a test that reads nothing outside that folder. A skill script's test may read `hooks/`, `src/` or a sibling skill, and nothing in its name says so.
- **Impact**: copy the whole pack, or all of `plugins/`, run the unchanged copy first, and have the harness stop with an error on a red baseline before it fires a mutant.
- **Category**: pitfall
- **Entity**: LAK-S006, LAK-S008
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py
- **Scope**: durable

### [2026-12-23] The temporary folder's own path is an input to a test of a path encoder, so such a test can pass or fail by chance
- **Context**: extractor-dotted-folder-names: the tests plant project folders under pytest's temporary folder and encode their full paths. A mutant that also replaced underscores was killed in 4 of 8 repeats of one reader's run, and the plan's critic had named the cause two days earlier.
- **Finding**: Python's `mkdtemp` draws names from lowercase letters, digits and the underscore, and a user folder may hold a dot (`first.last`), so a planted path carries characters the test never chose. A kill or a failure can then come from the folder and not from the code.
- **Impact**: pin a character's handling with a written-out synthetic path. Where a real folder is needed, name the planted store with the whole measured rule and not with the function under test, and run the file once with the temporary folder under a path that holds a dot. Repeat a kill whose test has nothing to do with the mutant.
- **Category**: pitfall
- **Entity**: LAK-S008
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py
- **Scope**: durable

### [2026-12-23] "The run prints it and the reader confirms" is no answer to a risk when one caller has no reader
- **Context**: extractor-dotted-folder-names: the plan first accepted that a second folder name could find a neighbour's sessions, because the run prints the folder it uses. Its critic found that the usage sweep runs the same script unattended for each project and would have written the neighbour's sessions into the other project's ledger as well; the same plan let a twin of the home directory read the home directory's folder, because the existing rule compared the working directory and not the folder found.
- **Finding**: a printed line protects only the callers a person watches, and a rule that tests the input stops holding once a lookup gains a second route to the same result.
- **Impact**: before accepting a risk on "it is printed", list the callers with `git grep` and mark each attended or unattended; one unattended caller means the script itself must refuse. When a lookup gains a name, a path or a fallback, check the result against the rule, not the input.
- **Category**: pitfall
- **Entity**: LAK-S013, LAK-S008, LAK-C012
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/usage_sweep.py
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] To show that a fix round changed words only, compare the two syntax trees with docstrings and strings masked
- **Context**: extractor-dotted-folder-names, fix round 2: the round was to change the words of one printed cause in two scripts, one of them several thousand lines long, and add tests. Both blind readers, apart, parsed each script before and after, masked docstrings and string values, and compared the trees.
- **Finding**: the trees were equal and one string constant differed in each script. That settles "no behaviour moved" for a whole file in one command, where planted cases only sample it, and it also stands in for the type check on a file that check leaves out.
- **Impact**: when a fix round claims words only, run that comparison (`ast.parse`, docstrings and string constants masked, `ast.dump` of both) before reading further, with a control pair that does differ, and list the constants that changed.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/memory_routing_join.py (STARTED_ELSEWHERE)
- **Scope**: durable

## Convention Clarifications

### [2026-12-23] A refusal's cause says what the record shows, not what happened, or it is false for an item with no record
- **Context**: extractor-dotted-folder-names: the cause a refused session folder prints took three wordings. "Holds only sessions started in another directory" was false beside an unreadable transcript, and "those read started in another one" was false beside a transcript that records no directory.
- **Finding**: the readers of the first two versions planted folders that mix the kinds (not matching, no record, unreadable) and found a cause that was false for one of them, while the tests, one kind each, stayed green. The wording that held names the evidence: "holds no readable session that records this directory as the one it started in".
- **Impact**: write a cause with "records", "names" or "readable", and check it against every mix of the kinds the code tells apart before a review does. Print advice only for the cause it can help with.
- **Category**: convention
- **Entity**: LAK-S008
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/memory_routing_join.py (STARTED_ELSEWHERE)
- **Scope**: durable
