## Architecture Decisions

### [2026-12-23] A release window credits a row by the commits it cites, after the window check and without the old pin's commits; a file diff credits the newest release with an older one's work
- **Context**: release-window-by-commit: the Rows column of the Releases table in rescan-compare's `delta.md`, section 7. It replaces one point of the 2026-12-21 lesson "A release window needs two checks and a rule for ties, forward merges and ordering, ..." in `.ai/learnings/external-lessons-plugin.md`, whose Impact says "diff three-dot for attribution"; the rest of that lesson holds.
- **Finding**: Take a 1.3.1 that is cut from 1.3.0, then tagged and merged after 1.4.0. A window of the two newest releases passes its check with 1.4.0 as the old pin, and the three-dot range from 1.3.1 to 1.5.0 still lists 1.4.0's file, which shipped before the window. A file diff also credits a row for any change to a file it cites. `git tag --contains <commit>` gives the exact set of releases that hold a cited commit, and the oldest of the window's is the credit. That answer is right only under two conditions: the window check has passed, so every release between the pins is in the window, and a commit that a tag of the old pin's release holds is left out first. Every window release holds such a commit too, so "the oldest in the window that holds it" would credit it to the window's oldest release.
- **Impact**: Do not bring a file diff back to fill the Rows column. A change to the credit rule keeps both conditions. Before asking the area readers to cite commits, read the `Not credited:` line of a real run: it says how many rows the rule leaves out.
- **Category**: architecture
- **Entity**: LAK-S048
- **Home**: skill:rescan-compare
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/rescan-compare/scripts/test_release_window.py
- **Scope**: durable
- **Update 2026-12-25**: the maintainer decided not to wait for a real run. The area readers are now told to cite, in each row, the window commit that added or changed its mechanism (`briefs.md` of prior-art-review, `area-protocol.md` of practice-inventory). Keep that line as long as the credit rule stands, because nothing else puts a commit into a row.

## Common Pitfalls

### [2026-12-23] `git rev-parse "<short>^{commit}"` accepts a short id that `git tag --contains <short>` refuses, so a check with the first does not vouch for the second
- **Context**: release-window-by-commit: section 7 of `delta.md` checked a cited commit with the first command and read its tags with the second; the patch review found the gap (F5), and it was run again at the freeze.
- **Finding**: On git 2.54.0, with a 4-digit prefix that one commit and one blob share, `rev-parse --verify --quiet "<short>^{commit}"` exits 0 and prints the commit, because the peel picks the object that is one; `tag --contains <short>` exits 129 ("short object ID ... is ambiguous") and prints nothing on stdout, which a reader who looks only at the output takes for "no tag holds it". With `<short>^{commit}` the second command exits 0 and names the tag. The case is cheap to build: hash blob bodies until the prefix matches (about 65,000 tries on average for 4 digits, well under a second), then write that body with `git hash-object -w --stdin`.
- **Impact**: Give every git command that takes a cited commit the peeled form, or the full id the first command printed, and read each command's own exit code. Test an ambiguous-id path with a built collision, not by reading the manual.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S048
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/delta.md
- **Scope**: durable

### [2026-12-23] Two one-line summaries rewritten to match a corrected rule both lost its exclusion, and so stated the variant the plan had rejected
- **Context**: release-window-by-commit, fix round 1: the inputs-table row of extension-plan's `SKILL.md` and the limit in the Prior Art pack's README were rewritten because they still described the old rule. The reader of the fix found it (M1).
- **Finding**: Both said that a row goes to the oldest release of the window that holds a commit it cites, without "new since the old pin". Read literally, that credits a commit older than the window to the window's oldest release: the option the plan had weighed and turned down. Every check was green (the text matched the approved text block for block, the tests, the whole-surface run), because the approved text had the omission. The reader found it by carrying the exclusion's own input, a commit made before the old pin, through each summary; the main case reads the same with and without the clause.
- **Impact**: When a rule has an exclusion, read each summary of it with the input the exclusion was written for, not with the main case, and name that input in the reader's brief.
- **Category**: pitfall
- **Entity**: LAK-S047, LAK-S048
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/extension-plan/SKILL.md
- **Scope**: durable

### [2026-12-23] A sentence put between a condition and its "Otherwise" changes what the "otherwise" denies
- **Context**: release-window-by-commit: step 3 of `delta.md` section 7 read "... are exactly the window's N. Otherwise a release was tagged out of commit order", and the patch put the new record line, which ends on ties, between the two sentences. The approved plan and its two critic runs passed the text; the patch review found it (F3).
- **Finding**: Read in order, "otherwise" now meant "when there is no tie", so a run whose check passed with `ties: none` would have gone on to the question that is meant for a failed check. The fix names the condition: "When the check fails, a release was tagged out of commit order".
- **Impact**: After an insert, read the sentence that follows it. When it opens with a word that points back ("otherwise", "then", "in that case", "it"), write the condition out in its place.
- **Category**: pitfall
- **Entity**: LAK-S048, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/delta.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] A test that runs a section's printed commands but keeps the section's rule in a helper passes any change to the rule's prose, so weaken the helper once per branch of the prose
- **Context**: release-window-by-commit: `test_release_window.py` reads the git commands from `delta.md`, while the rule that turns their output into a credit is prose there and the helper `_credited` in the test. A plan critic, the patch reviewer and the reader of the fix each met it.
- **Finding**: Changing "oldest" to "newest" in the prose, or dropping the sentence that leaves out the old pin's commits, left all 10 tests green. The patch review named two weakenings of the helper that survived, and the fix round added a case for each; the next reader then found four more survivors, on branches that neither finding had named (the old pin's release matched by its name instead of its tags, a commit that no window release holds credited to the newest or to the oldest, "oldest" taken by version instead of by date). With cases for those, each of the four fails one test.
- **Impact**: Before the first review of such a test, list the branches of the prose and weaken the helper once per branch, instead of answering only the weakenings a review happened to name. Tell the patch reviewer in the brief to read the prose against the helper, branch by branch, because no test does.
- **Category**: pattern
- **Entity**: LAK-S048, LAK-S006
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/scripts/test_release_window.py
- **Scope**: durable
- **Repeats**: .ai/learnings/verified-caller-identity-rule.md: Each branch of a guard needs a planted case that its removal turns red, shown by one mutant per branch
