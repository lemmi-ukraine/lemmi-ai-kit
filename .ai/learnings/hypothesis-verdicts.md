## Common Pitfalls

### [2026-12-15] Two refuted rules were explained by "the sessions had not loaded them", and the transcripts showed the rules in context in 5 of 6 and 4 of 5 of those sessions
- **Context**: hypothesis-verdicts, the close review of eighteen verdicts. The reason passed from the retrospective's finding into two Resolution lines, the meta-synthesis and a suggested skill change; the claim check had re-derived every count, not the reasons.
- **Finding**: The true half was that a session started in the parent workspace does not load this repository's `AGENTS.md` at its start. The session loads it as soon as it reads a file here, which most did within minutes. Claude Code's transcript records both kinds of load, each as an entry with an `attachment`: the files loaded at the start have the type `instructions` (a `files` list, each with its path and text), and a file loaded later, by reading in its folder, has the type `nested_memory`. Startup files are recorded again after each compaction. The synthesis had drawn "not delivered" for 3 of 6 refuted entries; it held for 1. So the finding turns round: the rules were loaded and did not suffice, which asks for a mechanical check, not for another copy.
- **Impact**: Before a verdict or a synthesis says that a rule was not read, search each measured session's transcript for the rule's own words in an `instructions` or a `nested_memory` attachment, from the last compaction on and before the event counted (a search for `nested_memory` alone reports a session started inside the repository as never having loaded the rule), and write "in context in N of M". When you brief a claim check of verdicts, give it the reasons as claims too, not only the counts.
- **Category**: pitfall
- **Entity**: LAK-S017, LAK-S008
- **Home**: skill:hypothesis-validator
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/hypothesis-validator/SKILL.md ("Step 3: Gather evidence per elapsed hypothesis")
- **Scope**: durable

### [2026-12-15] Six of nineteen proposed verdicts could not be held, because the proposal did not save which cases it had counted, or the result hung on a judgement
- **Context**: hypothesis-verdicts, a second reader re-deriving nineteen proposed verdicts before the owner's approval.
- **Finding**: Two entries stayed PENDING because the cases counted were not shown to be the first ones the Signal asks for (about 28 earlier briefs and one earlier roadmap turned up). One went from REFUTED to INCONCLUSIVE because it sat on its bar, 5 of 8, and one of the five cases could not be found again. Three more went the same way because the Signal does not say which workers or runs count, or lets one reader's judgement decide. The arithmetic was not the problem.
- **Impact**: Save the counted cases with the verdict: the command that lists the candidates in date order, then one line per case with its date, the words that qualify it and the side it falls on. When a result sits on its bar, or turns on one doubtful case or one reader's judgement, propose INCONCLUSIVE and say what would settle it.
- **Category**: pitfall
- **Entity**: LAK-S017, LAK-S018
- **Home**: skill:hypothesis-validator
- **Enforce-via**: template
- **Verify-at**: plugins/core/skills/hypothesis-validator/SKILL.md ("Step 4: Propose verdicts (closed vocabulary)")
- **Scope**: durable
