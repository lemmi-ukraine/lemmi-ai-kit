## Common Pitfalls

### [2026-12-16] A status a command prints itself (`; echo "exit code: $?"`) is no failure to the harness, and since the exit-code fix none to the session extractor either
- **Context**: extractor-exit-code-errors, the close review. `classify_error` now reads a shell exit code only where it opens the result; the review counted, over one transcript store on 2026-12-16 (counts only, each result once by its `tool_use_id`), what the narrower rule drops.
- **Finding**: A failed shell call comes back marked `is_error` and opening `Exit code N`: 625 marked results held a code, every one at the opening, and no unmarked result opened with one. The rule drops 211 unmarked results that hold the words further in, most of them reads of files and logs. 16 of the 211 came from a command that printed an inner status itself (`$?`, `PIPESTATUS`), 3 with the code on the last line: an inner failure the agent captured, which the harness calls a pass and the error taxonomy no longer counts. The figures are the "deduplicated by tool_use_id" and `count3.py` blocks of the review's kept log `review-store-counts.log` (taken 2026-12-16T07:45:58Z by the review's `count.py` and `count3.py`, which print counts only), held in the task's local records, not in this repository.
- **Impact**: Read the error taxonomy as the harness's verdict. A failure hidden behind a captured status is in no category; a report that needs it counts the commands that print `$?` itself, and says so beside the error rows.
- **Category**: pitfall
- **Entity**: LAK-S008, cc:Bash
- **Home**: readme:plugins/core/skills/session-retrospective/references/extractor-output-schema.md
- **Enforce-via**: prose
- **Verify-at**: classify_error in plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

## Convention Clarifications

### [2026-12-16] The extractor's schemaVersion moves with keys, not with counts: two fixes of one day changed counts inside schema 11, and an aggregate does not say which build wrote it
- **Context**: extractor-exit-code-errors, the coordinator's question whether the new meaning of the error counts needs schema 12.
- **Finding**: Outside the extractor's own tests, one reader takes `schemaVersion`: the usage command's aggregate check, which asks only `>= 10`, for `kitUsage`. A report compares its error counts with the prior report's Pipeline Health text, which records no schema version, so a bump would not reach that comparison; the template's dated sentence does, as the .NET reclassification's did (2026-11-03, no bump). The forked-session token fix of the same day also changes counts "within schema 11", so a bump on one of the two branches would make the other's text wrong.
- **Impact**: Decide a schema bump once per integration batch, for every count change in it, never on one branch. Until `aggregate.json` records the build that wrote it, compare two aggregates' counts by the run's date against the changelog, never by `schemaVersion` alone.
- **Category**: convention
- **Entity**: LAK-S008
- **Home**: comment:plugins/core/skills/session-retrospective/scripts/extract_sessions.py:SCHEMA_VERSION
- **Enforce-via**: prose
- **Verify-at**: SCHEMA_VERSION in plugins/core/skills/session-retrospective/scripts/extract_sessions.py
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-12-16] Three builders appending to one checkpoint file with a heading each left 6 of their 10 progress lines under another builder's heading
- **Context**: extractor-exit-code-errors, the close review of a batch of three fix branches whose builders shared one checkpoint file, one `###` heading per task, each line added with an append.
- **Finding**: An append lands at the end of the file, so after the third start line every later line of all three builders sat under the last heading: 4 of the 10 progress lines were this task's, 2 another fix's (they name a change to a different script), and only 4 the heading's own. Read by heading, the section credits this task with a change to that other script, and `git show --name-only` on the commit says it never made one.
- **Impact**: Give each worker of a batch its own checkpoint file, or start every line of a shared one with its task slug; a reader attributes a line by its slug and a commit by `git show --name-only`, never by the heading above the line.
- **Category**: interaction
- **Entity**: LAK-S029, LAK-S028
- **Home**: skill:agent-delegate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md ("Write it where your brief says")
- **Scope**: durable
