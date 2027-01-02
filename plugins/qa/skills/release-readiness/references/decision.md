# Decision — criteria, waivers, the safety net, the follow-up plan, the stop, the gate and resume

Read this at Step 6, when you evaluate the criteria; at Step 8, before you stop; at Step 9; and on
resume. The closed values are in [report-format.md](report-format.md) (The Criteria table, The
Waivers table, The Safety net, The Signals, Follow-up entries, The Decision); how the checker
derives the outcome and which waivers count is under The outcome and Waivers: which ones count in
[checker.md](checker.md). requirements-review's gate is the model for the stop and the export,
linked where the mechanics are the same; this file holds the deltas.

## Evaluating each criterion and trigger

- **Against the standard's own pass condition,** with the parameters intake checked. A criterion
  is `met` only when admissible evidence shows it holds, `not-met` when evidence on the candidate
  fails its pass condition, and `unknown` when the evidence cannot show either, with one reason
  from the `unknown_reasons` table and that reason's action. A required tier with no run at all is
  `unknown`, `tier-not-run`, and one that ran only on another build is `unknown`,
  `not-on-candidate`, citing that run; never `not-met` ([evidence.md](evidence.md), Skips). A
  trigger is written as the condition that fires it (`fired`, `not-fired`, `unknown`). Only `met`
  and `not-fired` pass: the checker counts a state a team's own vocabulary adds as `unknown`.
- **Its Evidence cell cites every row its pass condition judges,** and nothing it does not rest
  on: the runs and pulls, every change and area the condition covers whatever its verdict, `net`
  for the safety net, `range` for the freeze. The checker judges only the rows cited (R21 in
  [checker.md](checker.md)), so a criterion over every change that cites only the verified ones
  reads met on rows chosen to pass.
- **A known failure decides** whatever criterion is unknown: a short pull that already shows an
  open blocking defect is `not-met`, not `unknown`. An unknown row never softens a failure, and a
  failure never hides an unknown: the checker's detail lists both. Only a standard or a membership
  not established comes first: the outcome is then `not-assessed`, its detail still naming the
  failure (The outcome).
- **A waiver changes the decision, never the evidence:** the state stays what the evidence shows,
  and a waiver sits beside it in the Waiver cell.
- **Unknown is never met with a caveat:** a limitation that would change the conclusion gates it
  (3. A stated limitation, `references/claim-boundaries.md` in the `post-task-review` skill).
- **A gap no criterion cites gates nothing, and is still shown:** the checker lists the gap rows
  no criterion cites (a `CH-` row `partial`, `not-verified` or `unknown`; an `AR-` row
  `not-exercised` or `unknown`) on its report-only line `gaps no criterion cites`, because the
  standard decides what gates and this skill adds no criterion. Steps 8 and 10 quote that line, so
  such a gap is read as outside every criterion, never as verified.

## The freeze and the late change

- A change after the cut-off is found by topology ([membership-impact.md](membership-impact.md)).
  Outside the standard's exception class it breaks the freeze: a trigger `fired`, or a criterion
  `not-met` where the standard writes the freeze as one.
- **Inside the exception class** it needs three things before it is `exception-confirmed`: a
  person's confirmation, by the role the standard names, recorded in the row's Notes; its own result
  on the candidate's build (the change `verified`, or, for a reverted pair, the row `reverted`); and
  every area it touches exercised again on that build. The type field never stands in for the
  confirmation, and a late fix is never free.
- **A late reverted pair is confirmed the same way.** A change and its revert ship nothing, but
  whether a late pair is inside the exception class is the standard's call, not this skill's: a
  person confirms each late row of the pair, which then reads `exception-confirmed` with the
  Verdict `reverted`.
- **The freeze passes only when no change is late:** while any Changes row is `after-cut-off`,
  `range` supports no `met` or `not-fired` row (R21), so the freeze reads the same whether the
  standard writes it as a criterion or as a trigger. A late change inside the exception class keeps
  the freeze `unknown` until it is `exception-confirmed`; while its confirmation is missing, the
  reason is `input-not-provided`, the Notes naming the confirmation asked for.
- A late fix re-cuts the candidate: the runs on the earlier build become another build's runs
  ([evidence.md](evidence.md), Binding to the candidate).

## Waivers

A waiver is read from where the profile says waivers live, or, for a no-test label, where the
profile says labels live; the skill never writes, completes or excuses one, and the expiry default
below is a reading of the standard, not a completion. When the person says "waive it", ask for the
record: the waiver exists when the role the standard names has recorded it, and only then does it
become a row. The Waivers table holds one row per waiver the store returned, so its rows whose
Record is not a label number the received count of the `waivers` Sources row, or the checker cannot
measure (C12, as C9 is for the Items rows): a row added by hand would otherwise count like one read
from the store.

- **What a waiver needs:** the criterion it covers, and the rows it is scoped to when it covers
  part of one; the candidate it names; the reason, from the standard's list, and its free text; the
  condition it rests on; every approving role the standard requires for its criterion at this
  release's risk level, which the criterion's Waiver rule cell holds ([intake.md](intake.md), The
  standard, read live), with a reference to the approval record; a date and an expiry. People
  appear by role; whether the approver is the release owner is read from the record as yes, no or
  unknown, never as a name. A no-test label is read as a waiver of its change's row, so its Covers
  names that `CH-` row; a label whose Covers names no `CH-` id is a form problem (R12), and not
  valid ([evidence.md](evidence.md), The verdicts of changes and areas).
- **A placeholder fills nothing:** `none`, `-` and `n/a`, whatever their case, read as empty in
  the seven cells a complete waiver fills (Candidate, Reason, Condition, Approver, Record, Date,
  Expiry), so a record that holds one there is incomplete. The Record is a reference as the Sources
  table writes one (`<kind>:<value>`, such as `ticket:REL-412, comment of 2026-12-03`), or a no-test
  label's `S-<n>, label on <key>`, so that the approval can be found again; any other Record is a
  form problem (R12).
- **The candidate it names** counts only when the record names the candidate as the header does:
  the build id, the digest, the tag with its digest, the commit, or the bare tag, which the header
  holds exactly when the profile states tags immutable. A record that names only a tag the
  registry can move names no build, so it reads `other-candidate`, and the before-release entry of
  the criterion it covers asks the approver to restate it for the candidate's identity.
- **Defaults:** a criterion whose waivability the standard leaves unstated is not waivable
  (`undefined`); so is one whose Waiver rule names no approving role, which is how the checker
  reads a rule key a team's vocabulary adds. The criterion is still evaluated on its evidence. A
  waiver whose record names no expiry, under a standard that sets no expiry rule, expires with this
  candidate: its Expiry cell holds `this-candidate`, and the Notes of the `waivers` Sources row
  name each waiver whose Expiry came from this default, so the approver can tell it from a
  recorded one. The cell stays empty only where the standard requires an expiry, or sets an expiry
  rule, that the record does not meet: the waiver is then incomplete, and where the record names an
  expiry the rule does not allow, those Notes name the waiver and the rule it breaks. A waiver
  store that could not be read, or was read short, yields no waiver for what was not read.
- **Which ones count is derived:** the checker judges every row and prints why a waiver does not
  count. An incomplete waiver leaves the gap standing. Waivers scoped to rows waive a criterion
  only when every entry of the criterion's Evidence is a `CH-` or `AR-` id and each gap row among
  them is in the scope of a valid waiver its Waiver cell names, so a waiver covering some of the
  gap rows waives nothing until the rest are covered. A criterion whose Evidence cites anything
  else (a `RUN-` or `S-` row, `net` or `range`) is waived only by a waiver of the whole criterion:
  a failure there is no gap row, so a scoped waiver never names it. So is an `unknown` row whose
  Reason needs no citation (`input-not-provided`, `parameter-undefined`, `tier-not-run`): no scope
  can name a missing input, parameter or tier, and the checker prints
  `not waived: <id>: unknown for <reason>, so only a waiver of the whole criterion waives it`.
- **Recurrence is history:** read it from the earlier report the person names, or from the query
  the profile binds; without either, `recurring-waiver` is `not-evaluated`. In one accident review,
  over a third of the waivers on the most critical items had not been reviewed in ten years: the
  expiry and the recurrence signal are the guard against the rolling waiver.

## The safety net

Fill one item per element whether or not the standard has a safety-net criterion; it is a
criterion only when the standard names one, and then its Evidence is `net`. The profile lists the
elements that apply; an element is `not-applicable` only where the standard or the profile says
so, its detail saying which. An element is `unknown` in one case only: its source could not be
read or was not opened, so nothing shows whether it is in place. One read and not shown on the
candidate is `not-met` (the flag below).

- **`flag`:** a flag exists, and its off configuration was tested on the candidate. A flag nobody
  ran off is `not-met`: the system ships in both configurations, so both are tested. An element is
  in place only when it is shown on the candidate, so one not shown there (a flag whose off
  configuration ran only on another build) stays `not-met`, never `unknown`: the net is a
  precondition the team provides, not a measurement of the candidate, so the rule that leaves a
  criterion `unknown` on another build's run does not reach it. A flag is never repurposed: a
  reused flag switched on old code on a server the deployment had missed, and caused a trading
  failure.
- **`rollback`:** a plan exists, with a rehearsal record for a high-risk change, and it says what
  each flag the change uses does after the rollback: in that same failure, rolling the new code
  back while the flag stayed on made the old code run on every server.
- **`monitoring`:** it names the change's own signal.
- **`on-call`:** a role is named for the release window.
- **`post-deploy-check`:** planned, and covering every deployment target, since that failure began
  on the one server the deployment had missed.

**The net as a waiver's reason** (`Relies on net: yes`) needs five things: the standard's reason
list allows it; the net can reverse the change (no destructive migration, no irreversible external
effect, no contract change a consumer already uses); its own evidence exists on this candidate,
which the checker holds by requiring every element `met` or `not-applicable`; its detection names
the failure the missing test would have caught; and a named approver accepts. A migration that
drops a column cannot be reversed by a rollback, so the net cannot stand in for its untested path.

## Signals

Each signal is one item, `raised`, `clear` or `not-evaluated`, and the checker prints the raised
ones on lines of their own and never lets them move the outcome. The run heuristics are in
[evidence.md](evidence.md) (Two classes of flag). The waiver signals are habits, not faults:
`recurring-waiver`, the same criterion waived in N consecutive releases with N from the profile;
and `rolling-reason`, a reason that rests on an earlier release's result ("it passed last time":
success is not evidence of safety for a known deviation). An expired waiver and an approver who is
the release owner where the standard requires separation are faults, which stop the waiver from
counting.

## The outcome

The checker derives it (keys, precedence and detail under The outcome in checker.md): `not-assessed`
when the standard or the membership cannot be established; else `no-go` when a blocking row is not
waived; else `not-assessed` when an unknown row is not waived; else `go-with-actions` when a row is
waived; else `go`. For the approver it means:

- **`no-go`:** a known failure stands; the before-release entries say what would change it.
- **`not-assessed`:** the assessment cannot tell; each unknown carries its action, and nothing in
  it reads as a pass.
- **`go-with-actions`:** every gap a criterion judges is covered by a waiver that counts; a gap no
  criterion cites is on the checker's report-only line. The waivers' conditions and expiries are
  the after-release entries.
- **`go`:** every criterion met and no trigger fired, with nothing waived.

There are two ways forward from `no-go` or `not-assessed`: close the before-release entries with
evidence on the candidate (or, for an undefined parameter, by defining it), or, where the
criterion's Waiver rule allows one, the role it names records a waiver. The skill takes neither on
its own. Where a deciding row rests on an earlier candidate's results that the standard lets
stand, a third applies: the approver's decision, its reasoning kept in the approval record
([evidence.md](evidence.md), Binding to the candidate).

## The follow-up plan

Each entry cites what it is about, says the gap in the literal details of the rows, the action,
what closes it, the owner's role and where its text goes. Keep entries coarse enough to decide one
by one: one per deciding subject, with the rows inside it, never one per result. `new-item` is
offered only where the profile says where new items go; without that, the entry goes to
`discussion`.

- **`before-release`:** exactly one entry per deciding subject, priority `blocker`, reconciled by
  the checker: each criterion that blocks or is unknown without a waiver, and `standard` or
  `membership` when it could not be established.
- **`after-release`:** each waiver that waives a criterion (its condition, and its expiry as a
  decision to take again with its due trigger), the post-deploy check, a staged-rollout evaluation,
  a requirement verified by observability, a flag to widen, a consumer team's confirmation that no
  deciding row waits on, a membership to correct. Priority `major` or `minor`.
- **`later`:** test-asset debt typed by `Debt` (write, update, archive, delete, link, move a check
  to its level, make the runs record their evidence), then automation debt, each automation entry
  citing a reason from the data read (a journey step, a defect area, a case skipped again) with no
  ranking claimed.

## The stop (Step 8)

requirements-review's stop holds
([The stop](../../requirements-review/references/gate.md#the-stop-step-6)), and so does its design
against rubber-stamping
([Designed against rubber-stamping](../../requirements-review/references/gate.md#designed-against-rubber-stamping)):
nothing decided in advance, declining as cheap as approving, an undecided entry blocking the
export, "approve all" not a decision on each entry, and the full plan shown before anything is
posted. Once structure mode exits 0, send one message:

1. The report's path.
2. The checker's lines, quoted as printed: `outcome (provisional):`, `standard:`, `criteria:`,
   every `unknown:` line, `waivers:`, every `waiver not valid:`, `not waived:` and
   `waiver not named:` line, `changes:`, `late changes:`, `membership:`, `impact:`, `safety net:`,
   `gaps no criterion cites (report-only, never move the outcome):`, `follow-up:` and every
   `not checked:` line. The `late changes:` line goes in every time: the checker cannot tell which
   criterion is the freeze, and a freeze row that does not cite `range` can pass beside a late
   change. Never restate them in your own numbers. In the message, a list of more than 20 ids shows
   its first 20 and then the report section that holds the rest; the count before it stays the
   checker's, and you count nothing yourself. The report keeps every line as printed.
3. The before-release entries, one line each, in the order of the deciding subjects: the id, the
   subject, the first literal detail of the gap, the action. When the `standard:` line names
   criteria changed since the cut-off, say that the live standard applies to them, and that
   exempting this candidate from one takes a waiver the standard allows. When a deciding row rests
   on an earlier candidate's results that the standard lets stand, say that this version of the
   skill does not carry them over, and give the three ways forward ([evidence.md](evidence.md),
   Binding to the candidate).
4. The questions for the release owner before the decision: each item without a change and each
   area declared and not found, as the `membership:` and `impact:` lines name them, since either
   can be a change missing from the candidate. While a range is unknown, ask for its base or head
   instead, since a range nobody measured cannot show an item without a change.
5. How to decide: `approve` or `decline` after `Decision:` for every entry, or by id in a message;
   `Note` and `Private note` as the fill-in comment says; an entry of their own as the next `FU-`
   id, in `after-release` or `later`, with the declared count raised and a line under Corrections.
6. That a decision decides only what is exported: a declined before-release entry still leaves its
   criterion deciding, and the outcome moves only through new evidence or a waiver read from its
   record.
7. That nothing is exported until the gate passes, the skill posts nothing, and the decision block
   is the approver's.
8. Last, how many entries wait, and that they can be decided in the file or here, three at a time, as
   requirements-review's stop says.

Then wait. Evidence the person brings (a run on the candidate, a record of a waiver) is read like
any other: a row added or updated, structure mode run again, the change under Corrections, and the
entries reconciled again. A reason for a decline goes in that entry's `Private note`.

## Re-check, gate, export (Step 9)

Standards, candidates and runs move while an assessment waits: a manual result can be edited, an
attempt added, a candidate re-cut. Read again, and write the Recheck (its grammar under The Recheck
in report-format.md); a row is `unchanged` only when it reads as recorded:

1. **The standard's version marker,** read where Step 1 read it: for a standard kept in the
   candidate's repository, fetched again first and read at the destination's tip again, or at the
   range's base when Step 1 read it there ([intake.md](intake.md), The standard, read live). A
   moved standard is `changed`, and since the live one applies, its criteria are counted again in
   the standard, into `Criteria declared`, and evaluated again; a file whose content the tip left
   alone is `unchanged`, however far the tip moved. Read at the base, it reads `unchanged`, since an
   edit after the candidate's head applies from the next release.
2. **The candidate's identity:** for a tag, the digest it resolves to now against the one recorded,
   never the name alone. A re-cut is `changed`: every run bound to the old build is now another
   build's, and the rows resting on it are judged again.
3. **Every pull and every run as recorded.** A pull: its declared total and the records the report
   holds from it (the Items keys, every waiver's cells, each no-test label still where it was read,
   the open defects at the priorities a criterion counts, by id and priority). A run: its Build,
   Binding, Environment, Count, Results, Skips and Attempts, and every case a row rests on, still
   at the status it was judged on. A moved total, an edited result or record, or a new attempt is
   `changed`, and its rows are judged again.
4. **A `changed` row is never exported over:** read it again, update the report, run structure mode,
   take any entry whose subject moved back to the person (Step 8), then write the Recheck again.
5. **A row that could not be read again** is `read-failed`, never unchanged. Ask the person to
   continue (it is listed as not checked) or to assess again, record the answer as `Choice`, and
   wait.

Then run gate mode from the project root, both paths relative to it:

```text
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_release_readiness.py" --mode gate --export "<export file>" "<report>"
```

The export file is the report's name with `-export.json` in place of `.md`, in the same `reviews/`
folder. Exit 1: fix what it lists; an undecided entry goes back to the person in one short message,
and you wait. Exit 2: nothing is exported. On C10, C11 or a C3 (a header `Vocabulary` path that
names no file excepted): stop, quote the line, and edit nothing outside the spec folder. Every other
condition is in the command or the report: resolve it and run again. Exit 0 with
`export: nothing to export`: write no copy-ready file, and say so in the reply.

## The copy-ready plan

Render it from the export file alone, never from memory or the report's prose, and copy every
count from it. Write it to the report's name with `-export.md` in place of `.md`, and show it in
full; a long one by its file, its sections and its first entry, then the rest on request. The
person posts it; the skill creates nothing in any tool. Plain markup, roles in words, no
@-mentions.

- **An opening line:** the candidate, the release, the date and the standard's version, and that
  this is an assessment, not a decision. Never the outcome key: the outcome goes to the approver
  through the report and the reply.
- **The buckets in order** (Before release, After release, Later), each holding its groups in the
  export's order.
- **A `new-item` group:** one block per entry, ready to create as a tracker item: the title; the
  gap, the action and what closes it; the owner's role; the priority; the report id, so a later
  assessment can find it.
- **A `ticket:` group:** one comment for that item, its entries numbered, each built like a
  `new-item` block.
- **A `discussion` group:** an agenda the person raises with the roles involved; never posted by
  the skill.
- **The person's `Note`** is added to its entry; `Private note` never leaves the report.

For the export example in checker.md, the first block reads:

```text
Before release

FU-1, blocker. Verify CH-2 to CH-5 on B-311.
CH-3's partial-renewal case stops at the renewal screen and never checks the new due date; CH-4's
index migration ran in no case; CH-2's cases ran only on B-305; the export of RUN-3 stopped before
CH-5's cases.
Do: extend the partial-renewal case to the new due date and run it on B-311; ask the notices team's
QA to run their store regression on B-311; run CH-2's cases on B-311; export RUN-3 in full.
Done when: each of CH-2 to CH-5 has a passed result on B-311 in a complete run.
Owner: QA engineer.
```

## The decision block

The reviewer writes `Role` (the decider's role the standard names, or, where it names none, the
role the person names at intake; the profile names only who holds it), `Candidate` and
`Standard version` before the gate; the approver fills in `Decision`, `Record`, `Date` and
`Conditions` after reading the report, each condition with its end date. Acceptance of risk cannot
be delegated to a tool: the skill never writes a decision, and the checker prints
`decision: pending (<role>)` until the approver has written one, and says when the decision differs
from the outcome.

## Resume

Resume from the files present and the checker's exit code, never from memory. Before going past any
stop, read again what the Recheck reads (Step 9): the standard's version, the candidate's identity,
and every pull and run as recorded.

| Files in `reviews/` for the latest assessment of this candidate | Resume at |
| --- | --- |
| A report whose `Decision` is set | Closed: report the decision as the block holds it, and run nothing |
| None | Step 1: collect again and re-confirm the intake answers with the person |
| A draft that structure mode does not pass | The first step whose rows are missing; then Step 7 |
| A report that passes, with an entry undecided | Read again what the Recheck reads, tell the person what moved, and stop (Step 8) |
| A report with every entry decided, and no export or one older than the report | Step 9: the gate never removes an earlier export, so one older than its report is stale |
| An export newer than its report | Run gate mode on the report as it stands, and on exit 0 show the export it writes with the Recheck's `Checked` date, since its rows were last read then. Export again with a fresh Recheck only when the person asks; the decision block stays the approver's |

Take the first row that fits, from the top. A re-cut found before export is written into this
report, every run bound again and each change under Corrections; a new candidate after an export
gets a new report, because the identity everything was bound to has changed.
