## Common Pitfalls

### [2026-12-17] A changelog entry's place under a date does not tell which release holds it: name the git range instead
- **Context**: kit-version-source (layer V1), close step: review 1 (M3, both readers) found that the `RELEASE: 1.4.0` entry's "it holds the entries between this one and `RELEASE: 1.3.0`" was false
- **Finding**: Of the 37 entries between the two `RELEASE` headings, one (the README entry under 2026-12-15) shipped in tag `1.3.0`, and three entries dated 2026-12-14, below `RELEASE: 1.3.0`, landed after that tag (their commit is no ancestor of it). The date headings record the day the work was written, not the day it merged, and entries for older releases are back-filled later (`RELEASE: 1.0.0` to `1.2.0` are not in `1.3.0`'s copy of the file)
- **Impact**: A `RELEASE` entry, release notes or a readiness check states membership by the git range (`git log <previous tag>..<tag>`, `git diff <previous tag> <tag> -- CHANGELOG.md`), never by the entries' position; before writing "between X and Y", check each title against `git show <previous tag>:CHANGELOG.md` and each entry's commit with `git merge-base --is-ancestor`. Cost here: one finding in a two-reader review, one fix commit
- **Category**: pitfall
- **Entity**: none
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: CHANGELOG.md
- **Scope**: durable

### [2026-12-17] A rerun of a manual trial was copied over the output an approved spec cites as the earlier run
- **Context**: kit-version-source (layer V1): the build copied the frozen tip's update-trial output over the spec folder's research output that spec.md cites as the 2026-12-15 prototype run, as Task 4's "its output replaces the saved one" said; review 1 (M6) caught it, and the close restored the prototype run from a copy the build had happened to keep
- **Finding**: The two runs differed in a fact the test plan relied on: the prototype's control listed the pack "enabled", the rerun's "failed to load". With the old file overwritten, the spec's citation silently pointed at different evidence, and only an incidental copy made the restore possible. The spec folder is untracked here, so no git history holds the old file
- **Impact**: A rerun's output goes beside the cited file under its own dated name, and a task line that says "replaces the saved one" gets a change row instead of a `cp`. Before overwriting any file under a spec's `research/`, grep the spec for its name. Cost here: one review finding and two change rows
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Scope**: durable

### [2026-12-17] A way back that reverts one layer's merge goes stale once a later layer imports from it, and a review's proposed rollback failed the gates
- **Context**: kit-version-source (layer V1), fix after acceptance (cold read of wave 3, Minor 2): the maintainers' guide's "The way back from a bump" said to revert the bump's merge, and layer V2 imports `core_manifest` from V1's `__init__.py`
- **Finding**: Simulated on the stack's combined top, a revert of V1's merge alone conflicts in five files, `__init__.py` among them; V2's and V1's merges reverted together conflict only in CHANGELOG and Core's two manifests, and 439 version, changelog, publish, scaffold and hook tests then pass. The review's other proposed way, reverting the number alone, fails the tag test: the old release `0.2.0` is behind the tag `1.3.0`. Neither had been run before it was proposed
- **Impact**: Run a rollback before writing or accepting it, on the stack's top and without touching a checkout: `git merge-tree --write-tree --name-only --merge-base=<the merge's tree> <top> <the merge's first parent>` is the revert of that merge (for an unmerged pull request, its head and its base), then `git read-tree -u --reset <tree>` in a scratch clone and run the tests that read the reverted code. Write the order (each later merge built on the code, then this one), never "revert the merge" alone. Cost here: one review Minor, whose proposed fix would have documented a way back that fails CI
- **Category**: pitfall
- **Entity**: none
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-17] A sentence of an approved rule with no test input of its own: the reviewer's mutant that negates it survives
- **Context**: kit-version-source (layer V2), close step: review 1 fired its own mutants at the built tip; two survived the 114 tests of the files it ran, M1 (the footer rule's "white space after the footer is ignored", Technical Approach 8) and M3 (an `AGENTS.md` whose footer was deleted). In layer V1, review 1's M2 had found the same shape: TC-04's 64-character limit had no input that failed it alone
- **Finding**: The builder's 15 mutants were re-aimed at the code as built and all were caught, yet each of the three gaps was a sentence the approved text states or implies that the code happened to satisfy, so no mutant derived from the code negated it. A suite and a mutant list grown from the implementation inherit its blind sentences
- **Impact**: Before building, split each approved rule into its sentences and give each its own input and a mutant that negates that sentence alone (here `\s*\Z` to `\n?\Z`, and "compare only when a footer is present"); a sentence that gets neither is named as not covered. Cost in this task: three review findings, two change rows (CH-03, CH-07) and a fix commit in each of two close steps
- **Category**: pitfall
- **Entity**: LAK-S005, LAK-C001
- **Home**: skill:test-planner
- **Enforce-via**: template
- **Verify-at**: tests/test_scaffold.py::test_a_later_build_calls_an_unedited_project_unchanged
- **Scope**: durable

## Convention Clarifications

### [2026-12-17] A changelog entry or pull request text in a stacked branch never names that branch's own build stamp
- **Context**: kit-version-source (layer V2): the changelog entry named the branch's stamp `1.4.0+codex.<14 digits>` as "the first build that stamps"; review 1 (M2) found that the stack session restamps Core at acceptance, so the build that reaches main carries another stamp, and an unstamped branch landing later with a later restamp would be newer than the one named
- **Finding**: A build stamp is the one value of a branch that its landing is certain to change: every stacked row is restamped when it is accepted. Text that names it is false from the merge on, and no gate sees it, because the stamp named is well formed. `git grep -n -E '\+codex\.[0-9]{14}' -- CHANGELOG.md` prints nothing at 40e5940e, so no entry relies on one
- **Impact**: Name a build by a relation that the restamp keeps true ("the first build that carries this entry", "the build of the merge commit"), or by the release part alone; a stamp belongs only in the manifests and in evidence logs dated to a commit. A test that fails on `+codex.<14 digits>` in `CHANGELOG.md` would make this mechanical. Cost here: one review finding, one change row
- **Category**: convention
- **Entity**: LAK-C005
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: CHANGELOG.md
- **Scope**: durable

## External Service Quirks

### [2026-12-17] Claude Code 2.1.341 listed a pack with an unmet Core range as enabled in one run and as "failed to load" in another
- **Context**: kit-version-source (layer V1), TC-10's negative control: Orchestration's range raised to `>=1.4.0` with Core installed at `0.2.0+codex.…`, then `claude plugin update` and `claude plugin list` in an isolated configuration
- **Finding**: In both runs `claude plugin update` printed "1 dependency still unresolved: lemmi-ai-kit-core@lemmi". The prototype run (2026-12-15) then listed the pack as "✔ enabled"; V1's run (2026-12-17) listed it as "✘ failed to load" with the line `Error: Requires "lemmi-ai-kit-core@lemmi" >=1.4.0, installed 0.2.0+codex.<stamp>`, which matches the documentation ("the dependent plugin stays disabled"). The runs differed in the pack's own update (a newer stamp of the same release, against a lower release), so the cause is UNKNOWN
- **Impact**: A reader that judges a dependency from `claude plugin list` (the planned build notice, a doc, a test plan) must not take "enabled" as "resolved": the update's "dependency still unresolved" line was the signal both runs printed. The maintainers' guide now says a raised range stops the pack loading until Core updates
- **Category**: external-api
- **Entity**: none
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable
