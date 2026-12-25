## Common Pitfalls

### [2026-12-25] A sentence on what a count leaves out was corrected twice from the reviewer's example and was wrong twice: list the functions that read the input first
- **Context**: rescan-findings-to-specs, building the plan `session-report-counting`: the session report stopped counting what a forked session copied, and the shipped text said "in every count".
- **Finding**: the first reviewer showed that copied sub-agent transcripts still counted, with the sub-agents' errors as the example. The correction named exactly that place, "two places still hold copies". The second reviewer showed that the kit usage with its tokens and the knowledge figures read the same files, so the corrected sentence was a Major again, and two older pages had the same gap. Two functions open those files (`walk_subagents`, `_kit_helpers`); a search for them would have given the whole list the first time. The second correction cost one more review (about 200,000 tokens).
- **Impact**: before writing "every", "only" or "N places" about what a script counts, search for the functions that read the input in question and write the sentence from that list. When a reviewer refutes such a sentence, take the example as one member of a set, and search the older pages for the same claim in the same round.
- **Category**: pitfall
- **Entity**: LAK-S008, cc:Edit
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py (walk_subagents, _kit_helpers)
- **Scope**: durable

### [2026-12-25] Sixteen copies of the tree for a mutant run filled the disk for every session on the machine; 78 of the 94 MB in each copy were vendor binaries no test read
- **Context**: rescan-findings-to-specs, a home-made mutant script that gave each of 16 cases a full export of `plugins/` and `tests/`, six at a time, on a disk with little room and five other sessions at work.
- **Finding**: the script stopped with "No space left on device" and left its 1.6 GB behind, because the folder was removed on its last line and not in a `finally`. Four cases had by then reported failures that came from the full disk and not from the mutant, so their "caught" was worth nothing. The second version exports one base without `plugins/core/vendor`, clones it with `cp -c` (no space on APFS), deletes each copy when its case ends, and removes the folder in a `finally`: no measurable space, the same 15 of 15 caught, the control green.
- **Impact**: a script that copies the tree leaves `plugins/core/vendor` out, clones where the disk can, deletes each copy at once and its folder in a `finally`. A mutant counts as caught only when the named test failed for the mutant's reason: read the failures' names, and throw the run away when the disk was full at any point of it.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/mutant_run.py
- **Scope**: durable
- **Repeats**: .ai/learnings/rescan-findings-to-specs.md: Test folders that no run cleared filled the disk in the middle of a build, and the first sign was a git command that failed
