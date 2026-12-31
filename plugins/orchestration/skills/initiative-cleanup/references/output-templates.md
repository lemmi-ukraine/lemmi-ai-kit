# Output templates — Step 6 approval gate and Step 7 completion report

## Step 6 — the approval gate

Present this, then wait. Nothing is removed before it returns.

Under `inbound refs (4b)` write how many there are and why they are expected, in the words of Step 5.5a. Only
`expected, goes too: <file>` names a file, one with a delete row of its own in this plan. Every other cell of that
column leaves out the name of a page and of another file: `coverage` takes each name in the plan for a row of that
file.

```markdown
## Cleanup plan — <initiative>

**Gates:** census exit <n> · coverage exit <n> · refs exit <n> per target · evidence exit <n> per symbol
**plan-critic:** reference files read — dor-tables.md, review-dimensions.md, finding-format.md
**Self-review (S-1..S-5):** <one line each, per references/self-review-gate.md>

**Board:** <n> rows settled, each with its verification command · <n> already terminal
**Forward plan:** .specs/<initiative>/forward-plan.md — <n> open decisions, <n> dated verifications

**Deletion set, partitioned PER FILE:**
| file | tracked? | 4a evidence (CODE symbol + path) | inbound refs (4b) | regenerable? (4c) | action | recovery |
|---|---|---|---|---|---|---|

**Nothing appears in this table as a deletion until 4a to 4d all pass.** A blank 4c cell on a
`.ai/tmp/` row is a stop, not a default. A DOC-ONLY or SHARED 4a verdict is not a deletion.
**Other copies (4d):** <each commit that says more, and where its lines went | none in this repository>
**Single-copy artifacts:** <untracked targets whose removal is permanent — name each>

**Retained deliberately:** <parked specs + revival triggers, decision records, corpora>
**Shipped specs line:** <the quoted line | none recorded>
**D and CH rows copied to:** <PR or commit | no overview>
**Spec-only diagrams and domain tables:** <each one: moved to <doc> | dropped on purpose | none>
**Sequencing:** <before / after / with the open PRs — as answered by the operator in Step 0>
**Comment pass:** <n> files in scope · KEEP <n> · CUT <n> · SHORTEN <n> · RELOCATE <n>
**Not touched (other sessions' uncommitted work):** <list>

Proceed?
```

## Step 7 — the completion report

```markdown
## Cleanup complete — <initiative>

**Board:** <n> rows settled → <terminal states>, each citing its command
**Removed:** <n> tracked (git rm) · <n> untracked (copied to <backup-root>/<date>-<initiative>/ first)
**Implementation verified (4a):** <per file — the symbol, the CODE path it was found on, after `git fetch`>
**References repointed (4b):** <n> citations across <n> files → code-adjacent home / recovery command
**Inputs preserved (4c):** <what was classified INPUT and therefore NOT swept>
**Other copies (4d):** <each commit that says more, and where its lines went | none in this repository>
**Post-delete sweep:** `command grep -rIn --exclude-dir=.git '<basename>' . | grep -v '/\.ai/tmp/'` -> 0 hits outside recovery commands
  (working-tree grep, same scope as the pre-delete sweep, files of every type — `git grep` cannot see untracked files)
**Single-copy warnings:** <artifacts now existing in exactly one untracked place, named>
**Left untouched:** <another session's uncommitted work, listed not swept>
**Retired with pointers:** <spec → changelog entry / parked spec → revival trigger>
**Shipped specs line:** <the quoted line | none recorded>
**D and CH rows copied to:** <PR or commit | no overview>
**Spec-only diagrams and domain tables:** <each one: moved to <doc> | dropped on purpose | none>
**Comments:** −<n> lines cut, <n> shortened, <n> relocated to <the page that stays>; <n> kept and why
**Preserved:** <corpora, decision records, and where they now live>
**Next initiative inherits:** .specs/<initiative>/forward-plan.md
```

Report **what was preserved and where**, not just what was removed. A cleanup report that lists only
deletions is unauditable.
