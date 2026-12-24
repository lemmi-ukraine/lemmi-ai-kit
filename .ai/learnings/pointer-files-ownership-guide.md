## Common Pitfalls

### [2026-12-23] An ownership mark written inside a file is copied with it, so a script may delete by the mark only where the mark names the place it stands in
- **Context**: pointer-files-ownership-guide: the adoption guide's rule that a project's own script marks each pointer file it writes and deletes only marked ones. The approved wording passed two plan reviews; the patch review then wrote the script from the words alone and ran it on planted trees.
- **Finding**: A skill that a person starts by copying a pointer carries the mark too, so the script deleted it, printed nothing about it and exited 0. Tying the mark to the folder it names closed that case and opened the next: a pointer moved together with its renamed skill then looked like someone else's file and stopped the script. No comparison sees a copy in which the name was replaced everywhere, the mark included; only a sentence to the person covers it. The list of written paths that the mark replaced has the first hole in no form, because a copied file is not on it.
- **Impact**: When a script may overwrite or delete by a mark, compare the mark with the file's own place, say in the text what a person does to keep a marked file, and run the rule on five planted steps before it is approved: copy, move, rename with its subject, replace-all of the name, and remove the subject.
- **Category**: pitfall
- **Entity**: none
- **Enforce-via**: prose
- **Verify-at**: docs/adoption-guide.md
- **Scope**: durable

### [2026-12-23] Moving ownership from a list of files to a mark in each file drops every file that cannot hold a comment
- **Context**: pointer-files-ownership-guide, the plan's second review: the old rule asked for a list of the files the script wrote and covered copies of whole skill folders in its last sentence.
- **Finding**: A folder copy holds scripts, JSON and binaries, which cannot carry the mark, so "changes no file without its mark" would have left them stale for good, while the sentence about whole copies stayed in place and read as still true. The remedy was to let one marked file own its folder, and to say that the script deletes there what the source no longer has.
- **Impact**: When a rule changes how something is recorded (list to mark, name to hash, folder to file), reread every sentence the old record's scope covered, and name the kinds of file the new record cannot reach before keeping the sentence.
- **Category**: pitfall
- **Entity**: none
- **Enforce-via**: prose
- **Verify-at**: docs/adoption-guide.md
- **Scope**: durable

### [2026-12-23] A rule that leaves unmarked files alone and fails reports every file written before the rule on its first run
- **Context**: pointer-files-ownership-guide: the guide's script leaves an unmarked file whose name is taken, prints it and exits non-zero; run on a folder of pointers written before the mark existed.
- **Finding**: On that run each old file looks like someone else's. Those whose skill still exists were all printed, with the advice meant for two skills of one name (rename or remove one), which on one side loses the real skill. Those whose skill is gone were kept with no word and exit 0, so the stale file stayed for good. The CHANGELOG entry named the first-run step and the guide did not.
- **Impact**: For a rule that tells its own files from others by something it starts writing today, write the first run into the text: what the old files look like, which are reported, which are silent, and the one step that settles each. Try it on a folder in the state the previous rule left.
- **Category**: pitfall
- **Entity**: none
- **Enforce-via**: prose
- **Verify-at**: docs/adoption-guide.md
- **Scope**: durable

### [2026-12-23] A guide that names an adopter's `.agents/skills` path in backticks fails the dead-path test, because `.agents` is a tracked folder here
- **Context**: pointer-files-ownership-guide: wording a rule about `.agents/skills` in the adoption guide, where the adopter's folders and this repository's share a first segment.
- **Finding**: `tests/test_doc_references.py` checks each code span with a slash whose first segment is a tracked top-level entry. This repository tracks `.agents/plugins/` and no `.agents/skills`, so a planted span with a literal skill folder failed 2 of the module's 20 tests, and the same path with `<name>` in it passed. `.claude/skills` passes in any form, because `.claude` is not tracked here.
- **Impact**: In the documents that test reads, write an adopter's path under a folder this repository also tracks (`.agents`, `.ai`, `docs`) with a placeholder segment, and run the module before the wording is approved.
- **Category**: pitfall
- **Entity**: none
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: test
- **Verify-at**: tests/test_doc_references.py
- **Scope**: durable

### [2026-12-23] The close line's `pushed` means some remote-tracking ref holds HEAD, and in a clone of a local checkout that remote is the checkout
- **Context**: pointer-files-ownership-guide: a layer built in a clone of the main checkout, with its close line computed once in the checkout and once in a clone.
- **Finding**: `close_state.py` counts HEAD's commits against every remote-tracking ref of the repository it runs in. Run in the checkout, it judged the branch checked out there and printed `pushed` for a layer that is on another branch and on no server. Run in a fresh clone of the layer's clone, it printed `Safe to close: yes - pushed` with the same commits still only on this machine. In a clone with no remote it says that the branch has no upstream, which is right.
- **Impact**: Run the close line in the folder whose HEAD is the task's tip, read `git remote -v` there first, and take `pushed` as a statement about that remote only: for a layer that waits for its push, check the branch with `git ls-remote --heads <server URL> <branch>`.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/close_state.py
- **Scope**: durable
