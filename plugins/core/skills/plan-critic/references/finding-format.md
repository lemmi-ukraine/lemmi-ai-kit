# Finding Format & Severity Definitions

## Severity Definitions

| Severity | Meaning | Required Action |
|----------|---------|-----------------|
| Blocker | Risk of data loss, security breach, system failure, or the plan cannot be implemented as written | Self-Refine loop; must be resolved or marked `[UNRESOLVED]` before presenting |
| Major | Significant instability, design flaw, or unjustified complexity | Resolve in the document, or mark `[UNRESOLVED]` with explicit justification |
| Minor | Suboptimal but not dangerous — technical debt risk | Fix silently in the document |
| Minor, report-only | A criterion still on trial, marked so in the references | Do not fix; list it with its anchor under "Report-only" (SKILL.md Step 4) |
| Question | Missing clarity that may reveal a deeper problem | Surface to the user; cannot proceed until answered |

In a later run only the classes named by the run cap (Step 4) are acted on; every other finding is dropped.

A report-only criterion is on trial. The kit's maintainers end the trial after five real reviews in
which it could fire, or on 2027-02-28, whichever comes first (starting values, not calibrated): a
criterion whose findings were judged a real gap at least half the time takes its intended severity,
and the rest are narrowed or retired. The counts live in the improvement-hypotheses ledger, not in a
spec's `reviews/`, which is deleted with the spec.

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

**Bad finding** (vague, preference-based — do not produce findings like this):

```
[Major] Overengineering — Too complex
Problem: This design seems overly complicated.
Reasoning: It could be simpler.
Resolution: Simplify it.
```

## Output Format

### When APPROVED (no unresolved Blockers or Questions)

Present the document normally, and always end it with this record line, the record Step 5's
"Name the gates" bullet cites:

```
> Plan self-review complete: run {1 or 2}. N issues found and resolved silently. Saved review: {its path in the spec's reviews/, or "none" for a plan outside a spec folder}.
```

### When NOT APPROVED (unresolved Blockers or Questions)

Prepend this block to the document before presenting to the user:

```
## Plan Review — Action Required

The following issues must be resolved before this plan can proceed:

### Blockers
- [B1] {Category} — {Title}: {Problem} | {Resolution needed}

### Open Questions
- [Q1] {Category} — {Title}: {Question that must be answered}

These findings prevent implementation from starting. Please address them or provide
clarification so the plan can be updated.
```
