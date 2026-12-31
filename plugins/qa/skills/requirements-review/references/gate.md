# Gate — the person's decisions, the source check, the export, the verdict and resume

Read this at Step 6, before you stop for the person's decisions, again at Steps 7 and 8, and on
resume. The checker's modes, exit codes and export file are specified under Invocation, Exit codes
and The export file in [checker.md](checker.md); this file says how the skill uses them.

## The stop (Step 6)

Once structure mode exits 0, stop and send one message:

1. The report's path.
2. The checker's lines, quoted as printed: `findings:`, `severity:`, `verdict (provisional):`,
   `probe:` and every `not checked:` line. Never recount or restate them in your own numbers.
3. The three most serious findings, one line each: by severity, and among equal severity first a
   finding with provenance `both`, then one whose answer other findings depend on, then by id.
   Each line gives the id and severity, then the anchor (the quote and its source, or where the
   statement belongs), then the question.
4. How to decide, with three ways out for each finding: settle it now (with your `Proposal`, when
   it has one, or an answer of their own), send its owner a question about it, or drop it. The first
   two are `approve`, the last `decline`, written after `Decision:` or told to you by id in a
   message; `Rewrite` replaces the wording, `Note` adds a line, `Private note` stays in the
   report. To change a severity, a destination or an addressee, they edit the field and add a line
   under Corrections, or tell you and you do both. A finding of their own goes in as `P-1`, `P-2`
   from the template in the comment at the top of the file, or they tell you and you write it in.
   Then they tell you they are done.
5. That nothing is exported until the gate passes, and that the skill posts nothing.
6. Last, what they do next: how many findings wait for them, and that they can decide in the file or
   here in the conversation, three at a time.

Then wait. Do not start Step 7 on a guess that the person has finished.

**Deciding here goes in rounds of three,** the most serious first, until none is open. Ask one
question for each finding: the source's words, what happens if they stay as they are, the ways out
of item 4. Write each answer under its finding before the next round; "I do not know" leaves
`Decision` empty and names who can tell. One person asked twice in a day where the questions were,
and then settled 34 and 20 findings in rounds of three. A long text that this procedure has you print
opens with whether the person has anything to do about it yet.

**A finding the person gives in the conversation** (a question, a reason, a destination) is
written in as given, as the next `P-` finding with provenance `person`. Fill only the fields that
restate what they said or point at: a `Problem` drawn from their question, the source row and
place they named, the quote you find there. Then show them the finding with those fields marked as
yours, to confirm or change, run structure mode again, and leave its `Decision` empty until they
state one: giving a finding is not deciding it.

**A finding the person settles at the stop** is `approve` with a `Rewrite` and an `Answer`, both
written now, from what they said: the one case in which `Answer` does not wait for the export
([report-format.md](report-format.md), The person's fields and the open state). `Rewrite` tells the
owner what was decided and asks them to object if it is wrong: the export never carries `Answer`, so
without the `Rewrite` it asks a question that is already settled. `Answer` says who decided and when,
and separates the person's own statements from a suggestion of yours that they merely let stand,
so that no one later takes a default for their decision. The verdict still counts a settled blocker:
say so beside the quoted `verdict` line. A question for the `developer` that the code already
answers is `decline`, with the answer in `Private note`. In one review of 20 findings the person
settled 15 at the stop, sent one on as an open question and dropped four.

## Designed against rubber-stamping

The weak point of a decision gate is the person. Automation bias produces errors of omission and
commission when an aid is imperfect, and training and instructions do not prevent it; in a study
of model-assisted requirements review, people's verdicts moved toward the model's once they had
seen its decision and explanation. The gate is built so that deciding each finding properly is the
easy path:

- **The source's words come before the review's argument** in every finding; the checker holds
  the field order. Decide against the quote, not against the Problem's prose.
- **Nothing is filled in in advance.** Never write a decision the person did not state.
- **Declining costs what approving costs:** one word, and no reason is asked for either.
- **An undecided finding blocks the export** (gate check G1).
- **Few enough decisions to make one by one.** Minor points under one criterion about one section
  of the main item may reach the person as one grouped finding with numbered questions
  ([criteria.md](criteria.md), How the pass works), so dozens of small decisions do not invite a
  blanket one. There is no cap on the number of findings.
- **A decision given in the conversation is transcribed by id**, exactly as stated ("approve F-1
  to F-4, decline F-5"), and structure mode runs again.
- **"Approve all" is not a decision on each finding,** and neither is a range that covers every
  finding ("approve F-1 to F-9" in a report of nine). Answer either by listing every finding in
  one line (id, severity, anchor, question) and asking the person to confirm or change each;
  record only what they then state.
- **The person sees the full export before posting it.** That is the second gate, and the post is
  theirs.

## Re-check the sources (Step 7)

Sources move while a review waits, and an author's time is wasted by a comment about text they have
already changed. Without copies the check cannot show a diff, but it can say which sources moved
and which quotes are gone. Each register row takes one state, by its kind and by what was read:

- A ticket, page or file read during the review, at Step 1 or later (Read `full`, `partial` or
  `title-only`, so its row holds a version marker; a source first read later gets its Read and
  its marker at that read), is read again, by the steps below: `unchanged`, `changed` or
  `read-failed`.
- A paste or an agreement has no later version to read: `not-rechecked`.
- A row never read (Read `not-opened` or `could-not-read`) is `not-rechecked`, with the detail
  "never read", and never `read-failed`, even when it still cannot be read.

For each row read again:

1. **Read its version marker again;** for a file, run the `--hash` command again
   ([collection.md](collection.md)). A fresh read that fails, or that cannot be attempted (the
   session has no connection to the source any more, say), is `read-failed`, with the reason: the
   source may have changed since, so never call it unchanged.
2. **Same marker:** look for each of its quotes again. All found as before: `unchanged`. A quote
   now missing from an unchanged source was never its text: fix the quote and record it under
   Corrections, which clears the finding's decision (step 4), or ask the person to decline it. A
   declined finding's quote is left as found, tag and all: it is never exported, and fixing it
   would clear the decline.
3. **Marker moved:** `changed`, with the new marker. Read what changed since the recorded marker
   (the comments and edits since then, where the source shows them), look for each of its quotes
   again and update their tags, and say in the item's detail, for each finding citing the source,
   whether the change answers it, alters it or leaves it standing.
4. **A quote you fix or re-anchor clears its finding's decision.** The finding goes back to the
   person (Step 6) with the change under Corrections, and nothing is exported before they decide it
   again: the anchor they approved is no longer the one that would be posted.
5. **A changed or read-failed source cited by an approved finding:** a read-failed source needs the
   person's choice as a changed one does. Show the person those sources, the findings that cite
   them, what the change does to each, and any quote now missing, and ask: continue (export, with
   those findings marked), review again, or drop findings (decline them, then continue). Record
   the answer as `Choice` and wait for it. Which findings ask for it follows their `Source`, the
   sources whose text each relies on: a finding about a source never read cites the source that
   names it ([report-format.md](report-format.md), Field values).

Review again means: re-read those sources, update the affected findings (re-anchor, change or
withdraw them, each change under Corrections, and clear the decision of every finding re-anchored
or changed), run structure mode, and return to Step 6 for those findings. Then re-check again. A
source whose read still fails cannot be reviewed again: ask for a file or a paste of it, or for
continue or drop.

Write the `## Source check` section with the time checked (grammar under The Source check in
section 3 of [report-format.md](report-format.md)), then run gate mode from the project root, with
the report's and the export file's paths relative to it, so the export records no folder of the
machine:

```text
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --mode gate --export "<export file>" "<report>"
```

The export file is the report's name with `-export.json` in place of `.md`, in the same `reviews/`
folder. Exit 1: fix what it lists. An undecided id goes back to the person in one short message,
and you wait for the answer:

```text
F-4 has no decision yet, so nothing is exported. Approve or decline it?
F-4, major. S-1 criterion 4: "at most 2 renewals". Should criterion 4 say 3?
```

Exit 2: the checker could not measure, and nothing is exported until it exits 0.

- A condition in the command or the report (C1, C2, C4 to C7: the invocation, the report's path
  or encoding, the header or the declared count, a finding heading, a repeated section): resolve
  it and run the checker again. So is a C3 line from the Review header for a file that does not
  exist: the header's path is wrong, so ask the person for the right one and correct it.
- Any other C3 (the vocabulary file), C8 (the checker's own invariant) or C9 (the export file
  cannot be written): stop, quote the line to the person, and edit nothing outside the spec
  folder. Never edit the installed plugin to mend a vocabulary: the team's own copy is the place
  for a change.

Exit 0 with `export: nothing to export` (no finding approved): write no `-export.md`, and say so at
Step 8.

## The copy-ready text

Render the text from the export file alone, never from memory or from the report's prose, and copy
every count from it. Write it to the report's name with `-export.md` in place of `.md`, and show it
in full in the conversation. The person posts it.

**A ticket group** becomes one combined comment:

- An opening line: the date, and each source in `reviewed_against` as "reviewed against
  `<reference>`, version `<marker>`", so the author can see which text the review read.
- The counts from the group: "N of M questions below block <activity>", or "M questions below;
  none blocks <activity>", where `<activity>` is the report's `Next activity` in words ("test
  design", "the discussion"). Never the verdict word.
- The items, numbered continuously across the comment. Blocking items come first, under "Blocking
  <activity>", then "Other questions"; when nothing blocks, no group headings at all.
- Each item: its report id, its form and the role it is for, in words ("question for the
  analyst"); the anchor (the quote with its place, or where the statement belongs); then the
  finding's text: its `Problem`, its `Readings` and its `Table` when it has them (a question that
  depends on them cannot be answered without them), what it blocks or else its `Reason`, its
  `Ask`, and its `Proposal` as an option; then the person's `Note`. A `Rewrite` takes the place
  of that text, except the `Table`, which stays as the quotes do.
- A finding with `source_changed`: "Written against version `<marker>`; the source has changed
  since, so please check that it still applies." With `not_rechecked`: "Could not be re-checked
  before posting."
- A closing line asking for answers in the comment, or for updates to the criteria in place, and
  naming the page whose own comments carry the page's points.

**A page group** becomes one inline comment per finding placed `inline`, anchored on its exact
quote (the words before and after it, when given, help pick the right copy), plus one comment on
the whole page for the rest, built like a ticket comment. A quote tagged `repeated` is given with
its neighbouring words and "this phrase occurs more than once on the page". A quote that went
missing from a changed source is given as "no longer on the page; it was in version `<marker>`".

**The agenda** holds the findings whose destination is `discussion`: those meant for a
conversation, the exposures, and the findings of a file or a paste that no ticket or page collects
answers for. Render it as one message per role to raise them with, built like a ticket comment so
the person can send it or bring it to the conversation: an opening line naming the item and the
date; the items, blocking ones first under the same headings, each built as a ticket comment's
item is (readings and table included); and a closing line asking for an answer. A role message
has no count line, because the export counts no role.
An exposure item says where the secret or personal data sits and asks for its removal, and for a
secret also its rotation; it never repeats the value.

Plain markup only (a `Table` as the plain Markdown table the export holds:
[report-format.md](report-format.md), Wording that authors act on), roles in words, no @-mentions.
The skill posts nothing, and the person may still change anything before posting.

For the export example under The export file in [checker.md](checker.md), the ticket comment reads:

```text
Requirements review of ABC-123, 2026-12-02. Reviewed against ticket ABC-123, version
updated:2026-12-01T09:40Z, and page https://portal.example/pages/renewal-rules, version rev:12.
1 of 1 question below blocks test design.

Blocking test design
1. F-2, question for the analyst. Missing after criterion 3 of ABC-123: no source read says which
   copies a partial renewal covers, or what the member sees. It blocks test design: no expected
   result can be written for a partial renewal. For a renewal of some copies on a loan, which
   copies are renewed (those without a hold, those the member picks, none), and what does the
   member see?
   Written against version updated:2026-12-01T09:40Z; the ticket has changed since, so please
   check that this still applies.

Please answer here, or update the acceptance criteria in place.
```

An export that holds only an agenda, with no ticket or page group, still gets its copy-ready file:
a heading line, a line saying why nothing goes to a ticket or a page, then one message per role.
The reason is one of two: the item is a file or a paste and no ticket or page was named to collect
its answers (Step 1), or every approved finding is an exposure or meant for a conversation. For
the export example with F-2 declined, the file reads:

```text
Agenda: requirements review of ABC-123, 2026-12-02
Nothing below goes to the ticket or a page: every approved finding is an exposure.

For the owner of the cited source
Requirements review of ABC-123, 2026-12-02.
1. F-5, issue for the owner of the cited source. Section "Sandbox access" of page
   https://portal.example/pages/renewal-rules: it holds a working credential for the lending
   sandbox, and anyone who can open the page can use it. Please remove it from the page and have
   it rotated.
Please reply here once it is done, or say when we can talk it through.
```

## The verdict and the summary (Step 8)

Give the person, in this order:

1. The checker's `verdict:`, `probe:`, `not checked:` and `criteria:` lines from the gate run,
   quoted.
2. What was exported: each destination with its number of items, the agenda's number of items,
   and the number declined, all from the export file; with nothing to export, say so, and that no
   copy-ready file was written.
3. The declines per criterion, from the `criteria:` line: they are how the criteria get tuned, and
   the spec folder may not outlive the spec, so the person may record them as evidence under an
   existing hypothesis entry of the project's improvement-hypotheses ledger
   (`.ai/improvement-hypotheses.md`, kept by ai-improvement-tracker), in that ledger's own format.
   With no such entry, the `criteria:` line stays in this summary.
4. What comes next: answers go into each finding's `Answer` field as they arrive; test-planner
   reads every undecided or open finding as a known gap, so offer it once the blocking questions
   are answered; any change the critical-journeys register needs, as a proposal for its owner.

The verdict is advisory, for the person and the team, never a stage gate and never posted: a
readiness rule tends to harden into a sequential sign-off, and a team may well start work with
open questions it can settle along the way. Authors receive only the count of questions that block
the next activity.

## Resume

Resume from the files present and the checker's exit code, never from memory. Before going past any
stop, read the version markers again: sources move while a review waits.

| Files in `reviews/` for the latest review of the item | Resume at |
|---|---|
| None | Step 1. The register and Step 1's answers lived only in the session until the freeze: collect again, and re-confirm those answers with the person before the probe and the pass |
| A report draft whose Probe section names a `Reader` but no valid `State` | Nothing was merged yet. A probe a person runs (a colleague, a fresh session): ask for its result to be pasted back and wait, which is a stop; the draft's findings are the freeze record, and its header's `Next activity` is what the severities of findings from the merge are graded against. A sub-agent's result was lost before the merge: record `did-not-run` (result lost before the merge), or relaunch it as for a re-review, with inline text and no folder path ([probe.md](probe.md)). Then Step 4 |
| A report that structure mode does not pass | Step 5: fix the report |
| A report that passes, with a decision empty | Re-read the markers, tell the person what moved, and stop (Step 6) |
| A report with every decision made, and no export | Step 7 |
| An export | Show it. Export again only when the person asks, after a fresh source check |

Take the first row that fits, from the top: a draft whose Probe names a Reader but no valid State
also fails structure mode, so its row comes before Step 5's. The cost of keeping the probe blind
is that nothing is on disk until the freeze, so a session that ends before it collects and runs
its pass again; the report draft is the checkpoint after that.
