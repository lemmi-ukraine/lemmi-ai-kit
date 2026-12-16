## Common Pitfalls

### [2026-12-16] A replay of recorded merges proves a merge tool only on the shapes history happens to hold
- **Context**: append-log-merge-driver, a tool that resolves a conflict in a dated log by keeping both sides.
- **Finding**: The first version resolved all 12 conflicts of the four recorded merges the plan named, and later every recorded conflict it accepted, with none wrong. Yet an ordinary one came out wrong and was reported as resolved: both sides add entries under the newest date and one side also adds an older date, so the other side's entry landed under the older date. Two readers found it by merging any two commits of the repository, not only those someone had merged (15 wrong of 467 resolutions), and with random logs whose right result is known.
- **Impact**: Before you trust a replay, list the shapes the input can take and count how often each occurs in the sample: a shape with a count of zero is untested, however many cases passed. Merge pairs nobody merged, and generate inputs from parts, so that the right answer is known without the tool.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_resolve_logs_by_date.py
- **Scope**: durable

### [2026-12-16] A check that counts what its tool counts shares its blind spot
- **Context**: append-log-merge-driver, the proof inside the tool and the counter in its tests.
- **Finding**: Both counted lines, so both passed a result with an entry under the wrong date. After the fix both counted a line with its date, so both passed a result where one new entry had lost its last line, which both sides had taken out of an older entry of that date. Each time the second check was written apart from the first and still had the same key, because both were derived from the same sentence of the plan ("every line of both sides kept").
- **Impact**: For a second check, ask what the first one cannot tell apart, and key the second on that. For a log, that is the date and the entry a line stands under, not only the line. Then plant one wrong result for each part of the key and see both checks refuse it.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: test
- **Verify-at**: tests/test_resolve_logs_by_date.py `_pairs`
- **Scope**: durable

## Pattern Discoveries

### [2026-12-16] Git keeps a last line that two new entries share once, below the conflict, so joining the two sides of a conflict can drop it
- **Context**: append-log-merge-driver, two branches that each add an entry at the top of one log.
- **Finding**: When both new entries end with the same line (the same closing bullet, word for word) or the same blank line, git leaves that line below the conflict, once. Joining the two sides of the conflict then gives the first entry without its last line, or two entries with no blank line between them. Nothing in the conflicted file shows it. The three versions in git's index do: ours plus theirs less the base says how often each line must stand where.
- **Impact**: Prove a resolution against the index (`git ls-files --unmerged`, `git cat-file blob`), never against the two sides of the conflict alone. By hand, look at the first line below the conflict and ask whether it also ends the upper entry.
- **Category**: pattern
- **Entity**: cc:Bash
- **Home**: none
- **Enforce-via**: script
- **Verify-at**: tests/resolve_logs_by_date.py `check_stages`
- **Scope**: durable
