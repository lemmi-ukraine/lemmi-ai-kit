## Common Pitfalls

### [2026-12-16] A replay of a document's steps runs only the commands its patterns read: a command added later passes unrun
- **Context**: release-pinned-install-docs, the close step's fix round. The section's replay (`.specs/release-pinned-install-docs/research/replay.py` in the workspace) read two commands from the guide by fixed patterns: a line-start `marketplace add` in the code block and one backticked `marketplace remove`. Review 1 asked for two more commands in step 2, written inline: the add without a tag (back to `main`) and `claude plugin disable <pack>@lemmi`.
- **Finding**: With the text edited and the replay unchanged, the replay still exited 0 with 84 rows: neither new command was read, so neither ran. A green replay said nothing about the two steps the fix added. Extended to read both from the text (and to stop when it finds other than one of each), the replay grew to 100 rows, and two planted mutants (`@1.3.0` in the inline add, `enable` for `disable`) each failed their rows.
- **Impact**: When a fix adds a command to a section that a replay backs, extend the replay to read that command from the text and run it as printed, make it stop when the count of commands it finds changes, and plant one mutant per new command before you call the step checked. Before trusting a green replay, count the commands in the section against the ones the replay parses.
- **Category**: pitfall
- **Entity**: none
- **Enforce-via**: script
- **Scope**: durable

### [2026-12-16] An operator-file hash changed during an isolated replay: again another session's refresh of the official marketplace
- **Context**: release-pinned-install-docs, the close step's four isolated replays (18:50:20Z to 18:51:28Z), with the operator's settings, installed-plugin and marketplace files, `~/.gitconfig` and `~/.claude.json` hashed before and after.
- **Finding**: `known_marketplaces.json` changed. Its mtime was 18:51:56Z, 28 seconds after the last replay ended, and the only difference from the run's own concern was the `claude-plugins-official` entry's `lastUpdated` (18:51:56.250Z); the `lemmi` entry kept its 2026-12-15 time. One check of the per-entry times settled it; a whole-file hash could not.
- **Impact**: As the earlier entry says: read the changed key and the mtime against the run's window before blaming the run, and record both beside the hashes.
- **Category**: pitfall
- **Entity**: none
- **Repeats**: .ai/learnings/adoption-docs-exit-own-skills.md: A hash check of the operator's Claude Code files failed on another session's marketplace refresh, not on the run it guarded
- **Enforce-via**: script

### [2026-12-17] A rule for a second kind of adopter left a sentence about all adopters false: the sweep searched only the replaced wording
- **Context**: release-pinned-install-docs, the fix after acceptance for the wave 2 cold read's V2-m1. The layer added the pinned install and the rule that a pinned install gets only what its tag names. R2's release profile, about 30 lines below that rule in `docs/working-on-the-kit.md`, said "a merge reaches adopters at their next update, and the way back is a revert on `main`".
- **Finding**: The plan's Documentation Impact search looked for the phrases the layer replaced or qualified (`release channel`, `is the release`, `on the next plugin update`, `supported` and others), and the close's Step 0 counted quotes of R2's replaced sentences (0). Neither could find a sentence that used none of those words yet spoke of every adopter. It passed the build, review 1 and the close; only the cold read found it.
- **Impact**: When a change adds a second kind of user (pinned or following `main`, local or shared, one host or another), search the documents it touches for every sentence about the whole population (`adopters`, `reaches`, `next update`, `everyone`), read each, and qualify it or say why it holds for both kinds, besides searching for the wording you replace.
- **Category**: pitfall
- **Entity**: LAK-S004, LAK-S006
- **Repeats**: .ai/learnings/single-session-coordinator-practice.md: A rule that grants a new permission passed a sweep for the old wording, while a sibling skill forbade that action by default
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md "Release profile", the Safety net item
- **Scope**: durable

### [2026-12-17] A drafts script's mode that inserts a sibling layer's draft broke: the sibling's review fix never went back into its draft
- **Context**: release-pinned-install-docs, the same fix. `apply_drafts.py` (workspace spec folder, `research/`) gained an edit anchored on R2's shipped Safety net line. Its `--with-r2` mode first inserts R2's own draft, for a tree without R2.
- **Finding**: R2's draft still holds the line R2's CH-04 replaced in the document, so `--with-r2` on an export of 8815bf5f stopped with "0 matches" on the new anchor, while the default mode reproduced all five documents byte for byte. Only running each mode of the script showed it; the anchor now follows the mode, and both modes exit 0.
- **Impact**: After editing a drafts script, run every mode it has, each on the tree that mode is for. A sibling's draft is not its shipped text: anchor on the form each mode will meet, and tell the sibling's owner that their draft lags their document.
- **Category**: pitfall
- **Entity**: none
- **Repeats**: .ai/learnings/release-pinned-install-docs.md: Text shipped from a drafts script stays the record only if every later hand edit goes back into the script
- **Enforce-via**: script
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] Text shipped from a drafts script stays the record only if every later hand edit goes back into the script
- **Context**: release-pinned-install-docs: `apply_drafts.py` (workspace spec folder, `research/`) writes the layer's text into five documents. The build rewrapped two paragraphs by hand after applying it (CH-03, same words), so the script no longer produced the shipped bytes. Review 1 then asked for six text fixes "in the drafts, with `apply_drafts.py` re-run, so the docs and the drafts stay identical".
- **Finding**: Re-running the script over the shipped docs was impossible (its anchors match the base text, not the applied text), and running it over the base would have undone the rewrap. Folding the rewrap into the script's replacement strings made it reproduce all five documents byte for byte from the base: the documents were reset to the base in the worktree, the script was run, and a fresh export of the base with the drafts applied compared identical with `cmp` (a one-word planted change was caught).
- **Impact**: When a layer's text comes from a drafts script, put every later edit, whitespace included, into the script or the draft files, never only into the document. Check identity by applying the drafts to an export of the base and comparing with `cmp` against the tip, with a planted difference as the control, not by reading.
- **Category**: pattern
- **Entity**: none
- **Enforce-via**: script
- **Scope**: durable
