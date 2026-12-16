## Pattern Discoveries

### [2026-12-16] A red run with the whole change reverted proves the change, not each part of its condition
- **Context**: Completion review of resumed-session-token-count: the session extractor's kit-usage pass skips each user and assistant record that a forked session copied (marked `forkedFrom`, any value but null).
- **Finding**: The builder's red-before-fix run (the old extractor) failed all 6 new tests, yet 2 of the 4 narrowed mutants of the one-line skip, fired by a script at the same 6 tests, survived: skipping assistant records only, and taking a null `forkedFrom` as a mark. The user-record half matters on real data: the maintainer machine's transcripts of 2026-12-16 held 16 copied load-version records, 2 copied slash commands and 32 copied error results that only it leaves out. One copied operator command and one own response with a null marker in the extractor case killed both, 5 of 5 with the no-skip control.
- **Impact**: For a new filter or skip condition, fire one mutant per part of it (narrow each half of an `and`, widen each value test) beside the whole-revert control before calling its tests adequate; the revert alone shows only that the change matters somewhere.
- **Category**: pattern
- **Entity**: LAK-S006, cc:Bash
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py:test_kit_usage_counts_what_a_fork_copied_only_in_the_session_it_came_from
- **Scope**: durable

## External Service Quirks

### [2026-12-16] Claude Code marks a fork's copies with the immediate source only, so a fork of a fork names the middle session for records the middle copied
- **Context**: Completion review of resumed-session-token-count, a count-only pass over a frozen copy of the maintainer machine's transcripts on 2026-12-16 (84 top-level transcripts, 6 forks, two chains of three sessions).
- **Finding**: Every copied record carries `forkedFrom` naming the session it was forked from directly, including the records that session had itself copied from an earlier one (all 2,816 copies in a third-generation fork named the second session). The copies lead the fork's file (none after the fork's first own turn), keep the source's timestamps and message ids, take new uuids, and include attachments and system records; helper transcripts are never copied (0 of 55,435 helper ids in two sessions). So skipping every marked user and assistant record counts each response exactly once along a chain: the extractor's figures then equalled those of a copy with the marked records removed, for every token quantity, load and tool call.
- **Impact**: To de-duplicate across sessions, skip the marked records of each file rather than follow `forkedFrom` to its source; a fork's first record dates from its source's start, so window or date logic that reads the first record of a fork reads the source's time.
- **Category**: external-api
- **Entity**: LAK-S008, cc:Bash
- **Verify-at**: plugins/core/skills/session-retrospective/scripts/extract_sessions.py:FORKED_FROM
- **Scope**: durable
