## Pattern Discoveries

### [2026-12-23] A rule that says where a count's command runs, not what it counts, lets through the wrong count it was written for: replay the original failure under the rule's letter before approving the wording
- **Context**: catalogue-consistency-rules: plan-critic run 2, by a fresh reader, on the planned wording of prior-art-review's rule for a count in an onboarding run's scope file, written after one run gave a skills folder 13 skills where the snapshot held 11.
- **Finding**: the first wording asked for a count "printed by a command run on that surface, the command beside it". The acquisition command had run over that surface and its summary printed a 13 of another kind, and an `ls` of the folder counts entries, not skills, so a writer could follow every word and record the wrong number again. The plan's self-review (run 1) resolved 5 findings and not this one; the fresh reader found it by asking what a writer could put beside the 13. The shipped text names what the command counts ("counts those items in that surface (for skills, its `SKILL.md` files)").
- **Impact**: before approving a rule about a count, a figure or a source, comply with its letter using the exact failure that prompted it; when the failure still passes, make the rule name the thing counted, not only the command or the place.
- **Category**: pattern
- **Entity**: LAK-S013, LAK-S044
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md ("Copied and left out")
- **Scope**: durable
