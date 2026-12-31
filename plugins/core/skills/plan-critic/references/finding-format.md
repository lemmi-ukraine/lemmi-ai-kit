# Finding Format & Severity Definitions

## Severity Definitions

| Severity | Meaning | Required Action |
|----------|---------|-----------------|
| Blocker | Risk of data loss, security breach, system failure, or the plan cannot be implemented as written | Self-Refine loop; must be resolved or marked `[UNRESOLVED]` before presenting |
| Major | Significant instability, design flaw, or unjustified complexity | Resolve in the document, or mark `[UNRESOLVED]` with explicit justification |
| Minor | Suboptimal but not dangerous — technical debt risk | Fix silently in the document |
| Minor, report-only | A criterion still on trial, marked so in the references | Do not fix; list it with its anchor under "Report-only" (SKILL.md Step 4) |
| Question | Missing clarity that may reveal a deeper problem | Surface to the user; cannot proceed until answered |

A severity that the project has written down for a fault of its own decides, above or below this
table, and its required action follows it. The finding names that rule. Where the rule lowers a Blocker or a
Major, the finding is listed with both severities at the top of the presented document, never fixed or
dropped in silence, in a later run too.

In a later run only the classes named by the run cap (Step 4) are acted on; every other finding is dropped, but one
that a project's rule lowered from Blocker or Major.

A report-only criterion is on trial. The kit's maintainers end the trial after five real reviews in
which it could fire, or on 2027-02-28, whichever comes first (starting values, not calibrated): a
criterion whose findings were judged a real gap at least half the time takes its intended severity,
and the rest are narrowed or retired. The counts live in the improvement-hypotheses ledger, not in a
spec's `reviews/`, which may be deleted with the spec.

A review of a spec older than a trial row does not count toward the five: its `overview.md` holds
an approval event dated before the row's start date, or it has no `overview.md`. The row still
raises its finding on such a spec. The `Covered by` row's start date, 2026-12-09, is the day its one
question, whether a named check could fail, was added.

## Finding Format

For each issue found, record it internally during review (not shown to user unless unresolved):

```
[SEVERITY] Category — Title
Anchor: {the document's own words the finding is about, quoted with their section; for a gap,
  "absent:" and where the document should say it; for a contradiction, both quotes}
Problem: {specific issue and realistic failure or cost}
Reasoning: {grounded in concrete logic, not preference}
Resolution: {the fix as exact replacement text: the line or paragraph as it must read once the
  fix is applied, not a description of a change, OR "UNRESOLVED — requires user input"}
Alternative: {if rejecting an approach, what is proposed instead and with what trade-offs}
```

**Good finding** (grounded, actionable — use this as a calibration anchor):

```
[Major] Stability — No retry on AI provider rate limit
Anchor: Design, service layer: "The generation flow calls the provider and parses the answer."
Problem: The generation flow calls the AI provider without retry logic. The provider returns 429
  at ~10 req/min sustained. At peak load with 5 concurrent users this threshold is reachable.
Reasoning: An existing flow already handles this with 3-retry exponential backoff in
  retry_with_backoff(). This flow lacks parity and will fail silently under production load.
Resolution: Design, service layer section, the line now reads: "Every provider call in the
  generation flow goes through retry_with_backoff(max=3, backoff_base=2)." Task acceptance
  criteria, new line: "A 429 from the provider is retried up to 3 times with exponential backoff."
```

A finding with no anchor is an impression, not a finding: the quote is what lets the author find the
line, and what shows the finding read the document rather than a memory of it.

A DoR row is cited by its bold label (`Covered by`, `Documentation Impact`), or by its row number
in its table when it has no label, never by its opening words, which two rows can share.

**Bad finding** (vague, preference-based — do not produce findings like this):

```
[Major] Overengineering — Too complex
Problem: This design seems overly complicated.
Reasoning: It could be simpler.
Resolution: Simplify it.
```

Cite a review's findings in the documents it reviewed as "review F-n", never a bare F-n: the kit's
analyses and review skills all number from F-1, and a bare F-5 written into a spec's log collided
with the spec's own F-5. Before the close, grep the spec folder for a bare F-n.

## The saved review

A file that holds findings only cannot tell a part of the review that found nothing from one that nobody went through.
So it opens with this block:

```
Read: {document}, version {first 8 characters of `git hash-object <document>`, taken before the first fix or from Step 4's copy, or the commit that holds this text}, run {1 or 2, and for 2 who read: a fresh reader or yourself}, {date}
Walked: {each DoR table, dimension and step that you went through with its page open}
Left out: {each of the others, with why, or "none"}
Claims of the document that fell or shrank: {each with what refuted it, or "none"}
Against this verdict: {the best argument that it is wrong}
Checked after the fixes: {the result of Step 4's diff, and what Steps 2.8 to 2.10 ask to be recorded, or "none"}
```

A part whose questions you did not put stands under `Left out`, also when it seemed to have nothing to find. The findings
follow in the format above (one that was fixed in this run may be one line: what was wrong, and its new text), then the report-only ones,
then the record line, for a document that is not approved too, with `NOT APPROVED` before its first word:
`> NOT APPROVED. Plan self-review complete: run 1. ...`

## Output Format

### When APPROVED (no unresolved Blockers or Questions)

Present the document normally, and always end it with this record line, the record Step 5's
"Name the gates" bullet cites:

```
> Plan self-review complete: run {1 or 2}. N issues found, M resolved, K unresolved. This run still found: {the kinds of finding, or "nothing"}; its fixes were read by {who, or "nobody else"}. Saved review: {its path in the spec's reviews/, or "none" for a plan outside a spec folder}.
```

M counts the findings fixed in the document and K those left open: marked `[UNRESOLVED]`, or a
`spec-check`, `cite-check` or `spec-lists` Major shown at the gate unfixed (SKILL.md Steps 2.8 to 2.10); N is M plus K.
A finding the run cap drops (SKILL.md Step 4) and a report-only finding are in none of the three. A Blocker or
Major that a project's rule lowered is in none of the three and is listed, with both severities, at the top.

A Major left `[UNRESOLVED]` with its justification, or a `spec-check`, `cite-check` or `spec-lists` Major
shown at the gate unfixed, does not by itself make the document NOT APPROVED (SKILL.md Steps 2.8 to 2.10 and 5).
Put this block at the top of the presented document, before its own heading, with one line for each
finding K counts, so the unresolved count in the record line has its list:

```
## Plan Review — Unresolved Majors

- [M1] {Category} — {Title}: {why it stays open} | {what would close it}

These Majors alone do not make this document NOT APPROVED.
```

### When NOT APPROVED (unresolved Blockers or Questions)

Prepend this block to the document before presenting to the user, and end the document with the record line, opened by `NOT APPROVED`:

```
## Plan Review — Action Required

The following issues must be resolved before this plan can proceed:

### Blockers
- [B1] {Category} — {Title}: {Problem} | {Resolution needed}

### Open Questions
- [Q1] {Category} — {Title}: {Question that must be answered}

These Blockers and Questions prevent implementation from starting. Please address them or
provide clarification so the plan can be updated.

### Unresolved Majors (only when there are any; they alone do not block)
- [M1] {Category} — {Title}: {why it stays open} | {what would close it}
```
