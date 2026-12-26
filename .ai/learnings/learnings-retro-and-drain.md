## Common Pitfalls

### [2026-12-15] One promotion in six dropped a clause of its lesson while the landing audit reported 0 losses, and reading the entry in full at triage did not lower the rate
- **Context**: learnings-retro-and-drain: fidelity reads of 329 removed entries (a sample of 50, then 4 readers over 279), made after the removals.
- **Finding**: Of 296 promotions read, 49 had dropped a clause and 1 its rule; of 33 archive verdicts, 7 were wrong. `drain_audit.py` and its adjudication had called the same run 0 losses, because it asks whether a phrase of the entry landed, not whether each rule of its Impact did. Triage from the title and Home alone was the suspected cause and was not: 20 of those 147 promotions were short (14%), against 30 of the other 149 (20%). The clauses went when an entry was condensed to a sentence. The restore point made all 57 repairable.
- **Impact**: Run the fidelity read between the promotions and the removals, over every entry, clause by clause of its Impact, and give every archive verdict a second reader. Budget it: 4 readers of about 70 entries each found 48 of the 57, so the shipped size of one reader per four paragraphs (about 70 readers here, past a run's cap) is not the only workable one. Never quote the landing audit's 0 as "nothing lost".
- **Category**: pitfall
- **Entity**: LAK-S007, LAK-S016
- **Home**: skill:learning-consolidator
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/learning-consolidator/scripts/drain_audit.py
- **Scope**: durable

### [2026-12-15] A promoted setup lesson moved a token into a command argument, against a rule every session loads, and the first fix still showed it in the process list
- **Context**: learnings-retro-and-drain, the promotions into a sibling repository's setup pages for tool connections.
- **Finding**: The lesson gave a newer way to register a connection, and the promotion rewrote three setup pages with it, so a token that had sat in a configuration file became an argument of a command. A blind reviewer found it. The fix read the token without echo into a variable, yet `"$VAR"` still expands into the command's arguments, where `ps` shows it to other users while the command runs. A second round restored the old steps and kept the lesson for a later drain.
- **Impact**: When a promotion touches a step that handles a credential, search its added lines for a token, key or bearer variable before the commit, fired first at a planted line, and judge the step by what `ps` shows, not only by what the shell history keeps.
- **Category**: pitfall
- **Entity**: LAK-S007
- **Home**: skill:consolidation-critic
- **Enforce-via**: script
- **Scope**: durable

