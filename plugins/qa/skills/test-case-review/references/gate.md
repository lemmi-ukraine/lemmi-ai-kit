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
text).

A clean structure check proves the report's form, not its findings: all 10 findings of one review
that had passed it held a wrong fact, a wrong citation or an ungrounded value. So once structure
mode exits 0, give the report to one fresh reader, who tries to refute each finding from the
sources and the code and then looks in the cases for what the review missed (there, one reader for
each finding and one for the cases found five more problems). Before you change a finding on the
reader's word, open the cited file and check it yourself; then correct the report and run structure
mode again. As soon as the read ends, write it down for a session that resumes, as the first item
under `## Corrections`, in place of `- none`: `- refuting read: <date>, changed <ids, or none>`, or
`- refuting read: not run, <reason>`. The message below also says, after its item 2, whether this
read ran.

Then send one message:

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
8. Last, how many findings wait, and that they can be decided in the file or here, three at a time, as
   requirements-review's stop says.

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
([The hash](checker.md#the-hash)). Case-side shared text inside the reviewed file is the
exception: its marker is that of its named section, so cut that section again as a case in a file
is cut, pipe it to `--hash -` and compare; a section that can no longer be found is `read-failed`
([intake.md](intake.md), The requirement sources). Re-check every case an approved finding cites in
`Case`, `Quote` or `Location` as follows:

1. **Read its stamp again, and hash its body again,** piped to `--hash -` as at Step 4. A fresh read
   that fails or cannot be attempted is `read-failed`, with the reason: the case may have changed, so
   never call it unchanged.
2. **Same stamp and same hash:** look for each quote from it again. All found: `unchanged`. A quote
   missing from an unchanged case was never its text: fix it and record it under Corrections, which
   clears that finding's decision, or ask the person to decline it.
3. **Stamp or hash moved:** `changed`, with the new stamp and hash. Read what changed, look for each
   quote again and update its tag, and say in the item's detail, for each finding that cites the
   case, whether the change fixes it, alters it or leaves it standing.
4. **Gone:** the fresh read worked and the tool or file no longer holds the case's id: `removed`,
   with what the read found. Look for none of its quotes and tag each `unchecked`, which the
   not-checked list names, and say in the detail, for each finding that cites the case, whether
   the removal settles it (a duplicate deleted as asked) or leaves it without a case. A source that
   cannot be found is never `removed`: it is `read-failed`, since it may have moved.
5. **A quote you fix or re-anchor clears its finding's decision,** and the finding goes back to the
   person (Step 7) before anything is exported.
6. **A changed, read-failed or removed row cited by an approved finding:** show the person the rows,
   the findings that cite them and what the change does to each, and ask: continue (export, with
   those findings marked), review again, or drop findings (decline them, then continue). Record the
   answer as `Choice`, and wait for it.

Write the `## Recheck` section (grammar under The Recheck in [report-format.md](report-format.md)),
then run gate mode from the project root, both paths relative to it:

```text
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode gate --export "<export file>" "<report>"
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
- A finding marked `changed` that cites a case whose `cases` row in the export has the `recheck`
  `removed`, in place of the line above: "Written against version <stamp>; the case was removed
  after this review read it, so please check whether this still applies." A `case:` group of a
  removed case is posted where that case's content now lives, or not at all, as the person decides.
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
hash:5be8d1f04a62, against ticket LIB-210, version updated:2026-11-25T08:30Z.

Must fix
1. F-1, blocker, "The due date is checked against the table the renewal writes", a proposal for
   the case author. Expected result 2: "the new due date equals the value in the loans table".
   The expected due date is read from the table the case verifies, so the case passes whatever
   date the renewal writes there. It misses a renewal to the wrong due date, because expected
   and actual come from the same table. Replace expected result 2 with values taken from the loan
   and from criterion 2? Proposed: Expected result 2 reads: "The loan page shows Renewals: 1 of 2
   (criterion 3), and the due date stored for the loan is 15 December 2026, its due date of
   1 December 2026 in precondition 3 plus the renewal period of 14 days in precondition 4
   (criterion 2)." Written against version updated:2026-11-21T14:05Z; the case has changed since,
   so please check that this still applies.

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

Resume from the files present and the checker's exit code, never from memory. Before going past any
stop, read again the marker of every source row and the stamp and hash of every case an approved
finding cites, as Step 8 does: a `file:` source's against both forms of the file as
[The hash](checker.md#the-hash) says, and case-side shared text inside the reviewed file by its
section. That is the one scope of a resume's re-read, and each row below says what it does with
it. Rows 2 to 4 are drafts, told apart by reading the report itself, its Baseline's `Reader` and
`State` and whether a `## Coverage` heading is there; structure mode runs from row 5 on.

| Files in `reviews/` for the latest review of these cases | Resume at |
|---|---|
| None | Step 1. The registers and Step 1's answers lived only in the session until the draft: collect again and re-confirm the answers before the baseline launch, with the case bodies still closed, and on a re-review the earlier report still unread. First ask whether a reader a person runs, launched before the session ended, is still running, and wait for it rather than launch a second |
| A report draft whose Baseline names a `Reader` but no valid `State`, beside a saved `case-baseline-<YYYY-MM-DD>.md` of this review | Step 5, at its stop: the reader's result was verified and saved, so it is neither lost nor relaunched. Put each hit the draft's `Leak check` lists, with its words read again from its case as [The leak check](coverage.md#the-leak-check) says, and any case that stays unread, to the person again and wait for the rulings; then write the `State` and go on to the matrix |
| A report draft whose Baseline names a `Reader` but no valid `State`, with no such file | The reader's result was not verified. A reader a person runs: ask for its result to be pasted back, and wait. A sub-agent's result that was lost: record `did-not-run` (result lost before verification), or relaunch it with the text inline and no folder path, told nothing about the draft, noting in `Reader` that the draft was reachable and giving the leak check the draft's ids in `earlier-ids.txt`. Then Step 5 |
| A report draft with a valid `State` and no `## Coverage` section | Step 5, from the matrix: the rulings were made. Build the matrix and the backward pass, and run the control, where the state keeps conditions; then Step 6. Structure mode is not run on the draft, which has no Coverage section until then |
| A report that structure mode does not pass | Step 6: fix the report |
| A report that passes, with a decision empty | Re-read the markers (the scope above), run the refuting read of The stop unless a `refuting read:` item under Corrections carries a date or says that the person declined it, or the person says that it ran (an item `not run` for any other reason, such as a usage limit: run the read now and replace the item), tell them what moved, and stop (Step 7) |
| A report with every decision made and at least one approved finding with an `Answer`, whose structure-mode `state:` line reads `undecided 0` and `answered` 1 or more, beside its export file | Closed, or posted when approved findings are still open: the comments were posted and the answers written after the export, so the report is newer than it by design. Follow Closed and posted reviews, below: never Step 8 for its answers, never a `Choice` |
| A report with every decision made, and no export or an export older than the report | Step 8: the gate never removes an earlier export, so one older than its report is stale |
| An export newer than its report | Run gate mode on the report as it stands. On exit 0, show the export it writes, with the Recheck's `Checked` date when the report has one, since its rows were last read then; on exit 1 or 2, show no export as current, quote what the gate printed, and handle it as Step 8 handles its gate run. After an exit 0, run Step 8 again only when the person asks |

Take the first row that fits, from the top. Older and newer compare the two files' modification
times. A copy, a move or a checkout can reorder them, since git keeps no file times, so when the
person says the files were copied, moved or checked out, or the two times are equal to the second,
take the export as older (Step 8). The rows for an older and a newer export show an export only
after gate mode exits 0, so a
wrong order costs a re-check, never a stale export shown. The cost of keeping the reader blind is
that nothing is on disk until the draft (written at launch when the reader is a colleague), so a
session that ends before it collects again; the draft is the checkpoint after that.

### Closed and posted reviews

The comments were posted from the export beside the report. Check that the export a gate run
writes now is still the one they were posted from, without overwriting it:

1. Take the export's marker: the file piped to `--hash -`, so line ends and a byte-order mark do
   not count ([The hash](checker.md#the-hash)):

   ```text
   uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --hash - < "<export file>"
   ```

2. Run gate mode as Step 8 does, from the project root with the same report path, but with
   `--export` naming a new file in a new temporary folder outside the project, never the export the
   comments were posted from. The export records the report's path, not its own, so the new file
   holds the bytes the posted one would:

   ```text
   uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode gate --export "<temporary folder>/export.json" "<report>"
   ```

   On exit 1 or 2, show no export as current, quote what the gate printed, and handle it as Step 8
   handles its gate run: a missing Recheck item is that row's re-check, an undecided id goes back to
   the person, and C3, C8 or C9 stops you as it does there.
3. On exit 0, take the new file's marker the same way. The same marker: the export is the one the
   comments were posted from; delete the new file and its folder. A different marker: the export
   the gate writes now differs from the one posted, because a decision changed after posting or the
   checker or its vocabulary changed since. Say so, show the new file, ask the person which, and
   delete the new file and its folder once they answer. A changed decision sends the report to Step
   8, whose gate run writes the export; otherwise the posted export stays as it is.
4. Quote the gate's `state:` and `verdict:` lines as printed, and name the export the comments
   were posted from (the gate's `export:` line names the new file). Unless the report went to Step
   8, the review is closed when `state:` reads `open 0`; otherwise it is posted, and you name each
   approved finding still without an `Answer`, whose comment still waits for one.
5. Say what moved since the Recheck's `Checked` date, from the re-read above: each source and each
   cited case whose marker moved, and the approved findings that cite it. A moved row is judged by a
   re-review, a new iteration ([Re-review in suite.md](suite.md#re-review)). A `file:` source whose
   recorded marker equals neither form of the file, whose Notes say only part of it was read and
   which is not case-side shared text compared by its section, reads as changed because that
   marker covered only that part; say so: the next Step 8 or re-review records the whole-file
   marker.
6. Write nothing into the report, and never send it to Step 8 for its answers or ask for a
   `Choice`: an `Answer` is never exported, so the report is newer than its export by design.

## Two edits that move a review's ground

- **An approved case fix can break a shared fixture's oracle.** Before applying one, list every case
  that shares the fixture or step it touches and check the fixture's stated invariants; apply a
  variant that keeps them, and write both readings in the finding's Answer so the person sees the
  deviation.
- **An edit to a source during an open review can turn one of its quotes repeated.** After any edit
  to a file an open review quotes, re-run the quote check and structure mode and say in the Recheck
  which edit moved the source's marker; holding the source files until the readers return is the
  cheap control.
