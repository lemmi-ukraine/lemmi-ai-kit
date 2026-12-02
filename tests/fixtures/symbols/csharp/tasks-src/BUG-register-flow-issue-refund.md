# Risk register — flow ISSUE-REFUND (fixture, not a real flow)

The C# fixture's register: one conformant entry whose Symbol bullet names a C# method.

### R-issue-refund-01 · a refund issued twice for one order
- **Class:** risk
- **Severity:** Medium
- **Symbol:** `Refunds.RefundService.IssueRefund` in `src/Refunds/RefundService.cs`
- **Observed:** scenario `RF-01` in `docs/flows/issue-refund.md`. `code:` fixture only, not a real claim.
- **Verdict:** confirmed.
- **Reconciled against:** none found by symbol grep.
- **Provenance:** confirmed (author)
- **No fix proposed.**
