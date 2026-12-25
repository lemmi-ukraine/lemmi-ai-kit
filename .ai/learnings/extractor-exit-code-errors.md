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

