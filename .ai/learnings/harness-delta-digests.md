## Common Pitfalls

### [2026-12-23] A list kept so that a later run can compare with it can go wrong left alone and written again once what it lists has changed, so the rule must delete it and say that it stays deleted
- **Context**: harness-delta-digests: practice-inventory's snapshot pin now leaves each copied file's digest in the run folder, and a resumed run runs the same two lines again.
- **Finding**: A file changes while a run is stopped. Written again with its pin at the resume, the list matches the changed folder, so if the file stays changed a later rescan keeps the rows judged before the stop. Left alone, it matches the folder's first state, so if a row is judged on the changed text and the file then changes back, the rescan keeps that row. Each printed "changed: nothing" in the probe, where a run with no list only costs a second reading. Deleting the list is the one safe answer, and it took a second correction: "the list stays as it is" at the next resume did not say what to do when no list is there, and a session that put one back brought the wrong verdict back.
- **Impact**: For a baseline a later step trusts, list who can write it again (a resume, a second caller, a repair), and play three states, not one: changed, changed and back, and deleted. Write the rule for the missing file beside the rule for the present one.
- **Category**: pitfall
- **Entity**: LAK-S045, LAK-S048
- **Home**: skill:rescan-compare
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/references/source-kinds.md section "The snapshot pin"
- **Scope**: durable

### [2026-12-23] A printed command that two sections send readers to changes for both when its output path moves, and a probe that lays out its own folders does not show it
- **Context**: harness-delta-digests: a one-line change planned for the snapshot-pin fence in `source-kinds.md`, from the temporary folder to the run folder.
- **Finding**: The same fence pins the target of a review, through a sentence in `target-index.md` and one in prior-art-review's `run-protocol.md`. With the path moved and nothing else said, the target's list and the source's take one name and the later replaces the earlier. The first answer, a list in the folder that holds the target's export, passed a probe whose script had made that parent folder itself; with the shipped commands the export is a `mktemp -d` folder, so its parent is the system's temporary area, where nothing deletes the list. The target now keeps no list.
- **Impact**: Before a printed command's input or output moves, search the pack for the section title that readers are sent to, not for the command, and answer for each sender. Build a probe's folders with the commands the shipped text prints.
- **Category**: pitfall
- **Entity**: LAK-S045, LAK-S046, LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/references/target-index.md
- **Scope**: durable

### [2026-12-23] A test that runs a printed command with an environment of `PATH` alone runs it in the C locale, so it stays green when the command loses its `LC_ALL=C`
- **Context**: harness-delta-digests: the test of the snapshot-pin fence, which promises the same pin in any locale; two readers of the plan and the patch each saw the mutant without `LC_ALL=C` survive.
- **Finding**: With no `LANG`, `sort` orders bytes anyway. A UTF-8 `LANG` alone did not kill the mutant either, because the planted names sorted alike in both locales: on macOS `en_US.UTF-8` puts `bindings.md` before `README.md` and the C locale after it, while `AGENTS.md` comes first in both. The quotes round a placeholder hid in the same way, behind a temporary folder with no blank in its name.
- **Impact**: Give a test of a locale-fixed command a UTF-8 `LANG` and two names that the two locales order differently, give every folder that fills a placeholder a blank in its name, and fire one mutant for each. Where the system lacks that locale, `sort` falls back to the C order and the mutant survives, so read the kill on a machine that has it.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py
- **Scope**: durable

### [2026-12-23] A backlog row can carry half of a defect's harm, and the plan, the README and the changelog then repeat the half
- **Context**: harness-delta-digests: the row and its challenge said that a rescan with no old digest list judges every row again, "a cost, never a wrong verdict".
- **Finding**: Without the list a rescan also cannot tell which files the folder added, so nobody looks for a new practice in a new file. An earlier review of the same plugin had named both harms; the row had kept one. The first draft of the plan, of the README's limit and of the changelog entry said the half to adopters, and a search of the specs for the defect's own file name found the other half.
- **Impact**: Before a problem section is written from a backlog row, search the earlier reviews and specs for the name of the file or function at fault, and read each hit's own harm sentence beside the row's.
- **Category**: pitfall
- **Entity**: LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/README.md section "Known limits"
- **Scope**: durable

## Pattern Discoveries

### [2026-12-23] The Linux form of a printed digest command can be fired on a Mac, because macOS ships `/sbin/sha256sum`
- **Context**: harness-delta-digests: the reference tells a Linux reader to write `sha256sum` where the fence has `shasum -a 256`, and the test makes that change only when `shasum` is missing, which it never is on a Mac.
- **Finding**: `/sbin/sha256sum` lies outside the test's `PATH` of `/usr/bin:/bin`. A scratch copy of the test with `/sbin` added and the branch forced ran the command in its Linux form and passed, with an assertion that no `shasum` was left in it. It shows that the change of words and the list's format hold; it is not GNU's program, so it does not replace the Linux run in CI.
- **Impact**: For a branch that a missing program selects, force it in a scratch copy with the other program on the `PATH`, and assert that the first program's name is gone from the command, before calling the branch read but not run.
- **Category**: pattern
- **Entity**: cc:Bash, LAK-S045
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py
- **Scope**: durable
