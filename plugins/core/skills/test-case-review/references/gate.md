# Gate — the stop, the re-check, the export, the copy-ready text, the verdict and resume

Read this at Step 7, before you stop for the person's decisions, again at Steps 8 and 9, and on
resume. The checker's modes, exit codes and export file are under Invocation, Exit codes and The
export file in [checker.md](checker.md). requirements-review's gate is the model, linked where the
mechanics are the same; this file holds the deltas.

## The stop (Step 7)

requirements-review's stop holds
([The stop](../../requirements-review/references/gate.md#the-stop-step-6)), and so does its design
against rubber-stamping
([Designed against rubber-stamping](../../requirements-review/references/gate.md#designed-against-rubber-stamping)):
the source's words before the review's argument, nothing decided in advance, declining as cheap as
approving, an undecided finding blocking the export, "approve all" not a decision on each finding,
and the full export shown before anything is posted, a long one through its file (The copy-ready
text). Once structure mode exits 0, send one message:

1. The report's path.
2. The checker's lines, quoted as printed: `findings:`, `severity:`, `cases:`, `baseline:`,
   `coverage:`, `control:`, `earlier:`, `duplicates:`, `verdict (provisional):` and every
   `not checked:` line. Never recount or restate them in your own numbers.
3. The three most serious findings, one line each: by severity; among equal severity first one on a
   critical step, then one other findings depend on (a requirements question a blocked gap waits
   on), then by id. Each line gives the id and severity, then the anchor (the case's words and
   place, or the condition and its requirement's words for a gap), then the ask.
4. The case kinds as Step 4 set them from the bodies, and each one that differs from the kind shown
   at Step 1, because the kind decided which checks ran. A kind the person changes puts that case
   through Step 4's checks again, and the changes go under Corrections.
5. How to decide: `approve` or `decline` after `Decision:` for every finding, or by id in a message;
   `Rewrite`, `Note` and `Private note` as the fill-in comment says; a finding of their own as
   `P-1`. A severity, destination or addressee they change gets a line under Corrections.
6. That approving a proposal approves it for the person or the case's owner to apply in their own
   tool: the skill changes no case. Approving a merge does not approve a deletion, which is a
   finding of its own, decided once the moved checks are confirmed.
7. That nothing is exported until the gate passes, and that the skill posts nothing.

Then wait. A finding the person gives in the conversation is written in as given, as the next `P-`
finding, and they confirm it before it counts; its `Decision` stays empty until they state one. A
reason the person gives for a decline is written as that finding's `Private note`, never on the
`Decision` line: a declined finding is never exported, so the reason stays in the report.

## Re-check the sources and the cases (Step 8)

Sources and cases move while a review waits, and an author's time is wasted by a comment about text
they have already changed. Re-check every source row as requirements-review does
([Re-check the sources](../../requirements-review/references/gate.md#re-check-the-sources-step-7)),
with this skill's script in place of the one its command names: a `file:` source is hashed with
`--hash <file>` over the whole file, even when only part of it was read (its Notes cell says which
part), and the re-check computes both forms of the file as it is now, `--hash <file>` and the file
piped to `--hash -`, and reads the source as unchanged when the recorded marker equals either
([The hash](checker.md#the-hash)). Re-check every case an approved finding cites in `Case`,
`Quote` or `Location` as follows:

1. **Read its stamp again, and hash its body again,** piped to `--hash -` as at Step 4. A fresh read
   that fails or cannot be attempted is `read-failed`, with the reason: the case may have changed, so
   never call it unchanged.
2. **Same stamp and same hash:** look for each quote from it again. All found: `unchanged`. A quote
   missing from an unchanged case was never its text: fix it and record it under Corrections, which
   clears that finding's decision, or ask the person to decline it.
3. **Stamp or hash moved:** `changed`, with the new stamp and hash. Read what changed, look for each
   quote again and update its tag, and say in the item's detail, for each finding that cites the
   case, whether the change fixes it, alters it or leaves it standing.
4. **A quote you fix or re-anchor clears its finding's decision,** and the finding goes back to the
   person (Step 7) before anything is exported.
5. **A changed or read-failed row cited by an approved finding:** show the person the rows, the
   findings that cite them and what the change does to each, and ask: continue (export, with those
   findings marked), review again, or drop findings (decline them, then continue). Record the answer
   as `Choice`, and wait for it.

Write the `## Recheck` section (grammar under The Recheck in [report-format.md](report-format.md)),
then run gate mode from the project root, both paths relative to it:

```text
uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode gate --export "<export file>" "<report>"
```

The export file is the report's name with `-export.json` in place of `.md`, in the same `reviews/`
folder. Exit 1: fix what it lists; an undecided id goes back to the person in one short message, and
you wait. Exit 2: nothing is exported. A condition in the command or the report (C1, C2, C4 to C7,
or a C3 for a header `Vocabulary` path that names no file): resolve it and run again. Any other C3,
or C8 or C9: stop, quote the line, and edit nothing outside the spec folder. Exit 0 with
`export: nothing to export` (no finding approved): on a first review, or when the export's
`earlier` is empty, write no copy-ready file and say so at Step 9; when `earlier` has rows, write
the status note (The copy-ready text).

## The copy-ready text

Render it from the export file alone, never from memory or the report's prose, and copy every count
from it. Two things come from elsewhere, both below: where a status note goes, read from the
earlier report, and a status-note row restated because its case moved after the review read it.
Write it to the report's name with `-export.md` in place of `.md`, and show it in full; when it is
long, show its file, the sections it holds and its first comment in full, then the rest on
request. The person posts it or applies it. Plain markup, roles in words, no @-mentions, and never
the verdict word. A grouped coverage finding names each of its conditions by its id and a short
phrase, never the requirement's full words.

**On an iteration**, the text opens with the status table, from `earlier`: one line per earlier
finding, its id, its short title and its state, with the quoted new text for a fixed one, what
remains for a partly fixed or not fixed one, and why for a no longer applicable one. The table says
"as read on <the review's Date>" and names the case each quote comes from, and the row of a carried
finding points to its new id. Post it where the authors saw the earlier review; each comment below
starts with "the status of the earlier findings is in the table above".

**With nothing approved on an iteration**, the copy-ready file is that table alone, as a status
note. Before writing it, read again the cases its rows quote, and restate a row whose case has moved
since the review read it. The note has an opening line with the date those cases were read again
and `earlier_review`, the table, whose "as read on" names that date rather than the review's, and
a closing line asking the authors to reply where a row is wrong. Write one note per destination
the earlier findings were posted to (read from the earlier report, or from where its comment
stands), or one note for the QA owner when that cannot be told. It tells the authors which fixes
landed when the review raises nothing new, and the export carries what it needs: `earlier` is
written even when nothing else is. A first review with nothing approved writes no copy-ready file,
and nor does a re-review whose earlier review had no findings.

**A `case:` group** becomes one comment on that case, for its author:

- An opening line: the date, the case's id and the version and hash the review read, and each
  source in `reviewed_against` by reference and version.
- The items, numbered continuously, under "Must fix" (blockers), "Should fix" (majors) and "Minor",
  leaving out a heading with no item.
- Each item: its report id, severity and short title, which is what lets a later re-review rebuild
  the status table, severity included, after the spec folder is gone; its form and the role it is
  for, in words; the anchor (the case's words and where, or the condition and its requirement's
  words for a gap); the problem; what it misses, or its reason; the ask; the proposal, as exact text
  where the finding gives one; the person's `Note`. A `Rewrite` takes the place of the finding's
  text; quotes and a `Table` stay. A carried finding opens with "carried from F-<n>", from its
  `earlier` in the export.
- A finding with several `case:` destinations is rendered whole in each comment it belongs to, all
  its quotes included, never cut down to the quotes from that comment's case.
- A finding marked `changed`: "Written against version <stamp>; the case has changed since, so please
  check that this still applies." Marked `not_rechecked`: "Could not be re-checked before posting."
- A blocker rework too large for the author to absorb: say so, and propose it as its own task.

**A `suite:` group** becomes one note for the suite's owner, built the same way: new cases for
uncovered conditions (each naming the condition, the place to observe and the target suite), merges
with their check-level table, moves and parking proposals.

**A `ticket:` or `page:` group** holds questions for the requirement owner, rendered as
requirements-review renders its ticket and page comments
([The copy-ready text](../../requirements-review/references/gate.md#the-copy-ready-text)), with
"the cases for its conditions" as what a blocking question holds up.

**The agenda** holds the findings whose destination is `discussion`, exposures among them: one
message per role, as requirements-review renders it. An exposure item says where the secret or the
record sits and asks for its removal, and for a secret its rotation; it never repeats the value.

For the export example under The export file in [checker.md](checker.md), the case comment reads:

```text
Test case review of QA-302, 2026-12-03. Reviewed QA-302 at updated:2026-11-21T14:05Z,
hash:5be8d1f04a62, against ticket SHOP-210, version updated:2026-11-25T08:30Z.

Must fix
1. F-1, blocker, "The refund is checked against the table the cancellation writes", a proposal for
   the case author. Expected result 2: "the refund amount equals the value in the refunds table".
   The expected refund is read from the table the case verifies, so the case passes whatever
   amount the cancellation writes there. It misses a refund of the wrong amount, because expected
   and actual come from the same table. Replace expected result 2 with values taken from the order
   and from criterion 2? Proposed: Expected result 2 reads: "The order page shows Refund: EUR 25.00
   (criterion 3), and the refund stored for the order is EUR 25.00, the total of its two lines at
   EUR 10.00 and EUR 15.00 in precondition 3, paid back to the card used for the order (criterion
   2)." Written against version updated:2026-11-21T14:05Z; the case has changed since, so please
   check that this still applies.

Please reply here once it is changed, or say if it should stay as it is.
```

## The verdict and the summary (Step 9)

Give the person, in this order:

1. The checker's `verdict:`, `baseline:`, `coverage:`, `control:`, `earlier:`, `duplicates:`,
   `not checked:` and `criteria:` lines from the gate run, quoted.
2. What was exported: each destination with its number of items, the agenda's number, and the number
   declined, all from the export file; with nothing approved, say so, and on an iteration with
   `earlier` rows say that the status note was written.
3. The declines per criterion, from the `criteria:` line: they are how the criteria get tuned. The
   spec folder may not outlive the spec, so the person may record them as evidence under an existing
   entry of the project's improvement-hypotheses ledger, as requirements-review suggests
   ([The verdict and the summary](../../requirements-review/references/gate.md#the-verdict-and-the-summary-step-8)).
4. What comes next: answers and applied fixes go into each finding's `Answer`; once the requirement
   owner has answered, test-planner designs the cases for the uncovered conditions, and it reads the
   findings of this report addressed to `requirement-owner` that are undecided or approved with no
   Answer as known gaps; any change the critical-journeys register needs goes to its owner as a
   proposal; a re-review after the authors have applied the fixes builds the status table and
   carries every finding still open ([suite.md](suite.md), Re-review).

The verdict (keys and details in [checker.md](checker.md#the-verdict-and-the-lines-that-travel-with-it))
is advisory and for the person: `needs-rework` means an approved blocker, so a case cannot catch what
it targets or a High condition has no case; `ready-after-fixes`, approved majors and no blocker;
`unconfirmed`, nothing that serious but not everything checked, the coverage included; `ready`,
everything checked and nothing above minor. The coverage line travels beside it, and no coverage
share decides it. It is never posted and never a stage gate.

## Resume

Resume from the files present and the checker's exit code, never from memory, and read the markers
of sources and cited cases again before going past any stop, a `file:` source's against both forms
of the file as [The hash](checker.md#the-hash) says.

| Files in `reviews/` for the latest review of these cases | Resume at |
|---|---|
| None | Step 1. The registers and Step 1's answers lived only in the session until the draft: collect again and re-confirm the answers before the baseline launch, with the case bodies still closed, and on a re-review the earlier report still unread. First ask whether a reader a person runs, launched before the session ended, is still running, and wait for it rather than launch a second |
| A report draft whose Baseline names a `Reader` but no valid `State`, beside a saved `case-baseline-<YYYY-MM-DD>.md` of this review | Step 5, at its stop: the reader's result was verified and saved, so it is neither lost nor relaunched. Put each hit the draft's `Leak check` lists, with its words read again from its case as [The leak check](coverage.md#the-leak-check) says, and any case that stays unread, to the person again and wait for the rulings; then write the `State` and go on to the matrix |
| A report draft whose Baseline names a `Reader` but no valid `State`, with no such file | The reader's result was not verified. A reader a person runs: ask for its result to be pasted back, and wait. A sub-agent's result that was lost: record `did-not-run` (result lost before verification), or relaunch it with the text inline and no folder path, told nothing about the draft, noting in `Reader` that the draft was reachable and giving the leak check the draft's ids in `earlier-ids.txt`. Then Step 5 |
| A report draft with a valid `State` and no `## Coverage` section | Step 5, from the matrix: the rulings were made. Build the matrix and the backward pass, and run the control, where the state keeps conditions; then Step 6. Structure mode is not run on the draft, which has no Coverage section until then |
| A report that structure mode does not pass | Step 6: fix the report |
| A report that passes, with a decision empty | Re-read the markers ([The hash](checker.md#the-hash) for a `file:` source), tell the person what moved, and stop (Step 7) |
| A report with at least one approved finding and an `Answer` on every approved finding, whose structure-mode `state:` line reads `undecided 0`, `open 0` and `answered` 1 or more | Closed: the answers were written after the export, so the report is newer than it by design. Run gate mode. On exit 0, report the review closed and its export current, because an `Answer` is never exported, and neither send it to Step 8 nor ask for a `Choice`: a re-review is a new iteration ([Re-review in suite.md](suite.md#re-review)). On exit 1 or 2, show no export as current, quote what the gate printed, and handle it as Step 8 handles its gate run: a missing Recheck item is that row's re-check, an undecided id goes back to the person, and C3, C8 or C9 stops you as it does there |
| A report with every decision made, and no export or an export older than the report | Step 8: the gate never removes an earlier export, so one older than its report is stale |
| An export newer than its report | Run gate mode on the report as it stands. On exit 0, show the export it writes, with the Recheck's `Checked` date when the report has one, since its rows were last read then; on exit 1 or 2, show no export as current, quote what the gate printed, and handle it as Step 8 handles its gate run. After an exit 0, run Step 8 again only when the person asks |

Take the first row that fits, from the top. The cost of keeping the reader blind is that nothing is
on disk until the draft (written at launch when the reader is a colleague), so a session that ends
before it collects again; the draft is the checkpoint after that.
