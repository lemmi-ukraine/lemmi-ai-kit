## Common Pitfalls

### [2026-12-16] An entry copied word for word into both changelogs says false things about the file it sits in
- **Context**: changelog-adopter-action, the entry this layer wrote into `CHANGELOG.md` and copied into `.ai/ai-changelog.md`.
- **Finding**: The kit writes each entry into both files, and 57 of 81 shared entries are identical (the builder's count at `5fbb821b`). This entry spoke of "this file": its headings, its format block, its other entries carrying the field, its 130 entries. In `.ai/ai-changelog.md` each of the four was false (that file has 141 `### ` lines and no format block), and the copy also carried a field the plan puts in `CHANGELOG.md` only. The lints passed, because `lint changelog` checks fields, not what a sentence claims; a reviewer found it.
- **Impact**: When an entry goes into both changelogs, name the file instead of writing "this file", and re-read the copy as a reader of the second file before committing; a count or a structure claim about one file is never copied into the other.
- **Category**: pitfall
- **Entity**: LAK-S015
- **Home**: skill:ai-changelog
- **Enforce-via**: prose
- **Verify-at**: .ai/ai-changelog.md (the `Adopter action` entry of 2026-12-16)
- **Scope**: durable

### [2026-12-16] A checker of Markdown headings must read them as CommonMark does, or an indented heading escapes it
- **Context**: changelog-adopter-action, the repository test that requires the field in entries from a date on; the same day the `board` command (plan-progress-board) met the same class.
- **Finding**: The first build matched `## ` and `### ` at the margin only. Markdown also renders a heading indented one to three spaces, or with a tab after the hashes, so an indented entry with no field passed and an indented later date left the entries under it with the older date. In the board, task headings inside a list item and under a setext underline escaped the same way, through two fix rounds. Here, two planted defects the first reviewer ran (a fence closed by the other character, a non-date `##` keeping the date) survived the suite until a case was added for each; a heading inside a list item or a quote still escapes the check after the second fix round (review row 9).
- **Impact**: A checker that judges Markdown structure matches headings and fences as CommonMark does (zero to three spaces, a tab, both fence characters, setext, list items), fails safe on what it cannot place, and is checked against a renderer's output with a planted case for each shape.
- **Category**: pitfall
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_changelog_adopter_action.py (`scan`; its list-item and quote headings still open, review row 9)
- **Scope**: durable
