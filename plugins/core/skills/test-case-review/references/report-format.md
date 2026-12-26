# Report format — findings, the report grammar and a complete example

Read section 1 at Step 4, when you form findings, and the rest at Steps 5 and 6, when you write the
report, and whenever the checker reports a problem in the report. How the checker reads the file,
what it prints and what it exports are in [checker.md](checker.md). What each criterion means is in
[criteria.md](criteria.md); the baseline and matrix values in [coverage.md](coverage.md); the case
register's values and the requirement register's in [intake.md](intake.md); the parked and
earlier-finding states in [suite.md](suite.md).

Contents:

1. What makes a finding: anchors and quotes; form, addressee, destination and provenance
2. Wording that authors act on
3. The report file: where it lives, a complete example, the grammar of each section, the person's
   fields, the Recheck and ids

## 1. What makes a finding

A finding cites rows of the report's registers (cases as `RC-`, requirement sources as `S-`,
baseline conditions as `BC-`) and has exactly one typed anchor. Without both it is an impression,
for the reasons requirements-review gives in
[its section 1](../../requirements-review/references/report-format.md#1-what-makes-a-finding). One
problem in several cases is one finding that cites each. Severity follows the case's job
([criteria.md](criteria.md)), and a finding blocks exactly when its severity is `blocker`.

### Anchors

<!-- vocabulary: anchor_types -->
| Key | Use it when | Requires |
|---|---|---|
| `case` | Case text shows the problem: one case, or two or more for a duplicate, a contradiction or a chain; a requirement quote may stand beside the case's | `Case`, and `Quote` with at least one entry from a cited case |
| `unmatched` | A case asserts something nothing else supports: an orphan no source states, a precondition nothing in scope produces, a parked case with no trigger | `Case` naming one case, its `Quote`, and `Searched`: what was searched and found silent |
| `condition` | A baseline condition is not covered or partly covered, so there is no case text for what is missing | `Condition`; for a partly covered condition also the covering case in `Case` and its words in `Quote` |
| `source` | Requirement text alone shows the problem: a question for its owner | `Source`, and `Quote` with source entries only |
| `absent` | A rule the baseline needed is stated in no source | `Source` and `Belongs`: where the missing statement belongs |
| `field` | A secret, personal data or a production record, which may not be quoted (exposure only) | `Location`: the case or source and its field; nothing quoted |

Choose in this order. A secret, personal data or a production record: `field`. A coverage gap:
`condition`. A case nothing supports, or a precondition nothing produces: `unmatched`. Case text:
`case`. A question only the requirements' owner can answer: `source` when their text shows it,
`absent` when it is missing. A rule that every finding needs a case quote would delete the gap
findings, which have no case text to quote.

**Quotes** follow requirements-review's rules (Quotes, under
[Anchors](../../requirements-review/references/report-format.md#anchors)): the exact text, never
paraphrased, the shortest span that locates the problem, about ten words at most (a starting
value), no double-quote character, no secret or personal data, and one space where the text breaks
a line. A quote matches the raw text as the read returned it, markup included, never a rendered
form of it. A quote found more than once takes the words just before it or just after it:
`before "<words>"` means the words immediately before the quote in the text it quotes, the case
or the source, and `after "<words>"` the words immediately after it. A case quote is looked for
again in a fresh read of the case, a source quote in a fresh read of the source, before the report
is shown (Step 6) and again before export (Step 8), and is tagged:

<!-- vocabulary: quote_checks -->
| Key | Meaning | What follows |
|---|---|---|
| `unique` | Found exactly once | It can anchor an inline comment on a page |
| `repeated` | Found more than once | Add the words immediately `before` or `after` it in the text it quotes, the case or the source, so a reader can tell the copies apart |
| `missing` | Not found | Before the report is shown: fix the quote, unless the Recheck marks its row `changed`. Before export: gate check G4 ([checker.md](checker.md)). A declined finding's quote is left as found |
| `unchecked` | It cannot be looked for again: a paste, an agreement, a row whose fresh read failed, or a case checked `removed` | Listed under not checked when a counted finding holds it |

The checker cannot read cases or sources, so these tags are the reviewer's claim, and the person
can spot-check any of them.

### Form, addressee, destination and provenance

<!-- vocabulary: forms -->
| Key | Use it when |
|---|---|
| `question` | The addressee must answer, and the review does not know the answer: always for a criterion a role settles, for an orphan, and for a coverage gap put to the QA owner as possible non-coverage |
| `proposal` | The review proposes an edit the addressee applies or declines: exact text, a merge, a move, a parking or a new case's place (section 2) |
| `issue` | The quotes or the location prove the defect and no edit is proposed: two cases that contradict, an exposure |

<!-- vocabulary: roles -->
| Key | Who it is | Usually answers |
|---|---|---|
| `case-author` | Whoever wrote and keeps the case | A case's values, preconditions, steps and wording |
| `qa-owner` | Whoever owns the suite or the test inventory | Merges, deletions, parking, placement, a new suite, accepted non-coverage, an orphan |
| `requirement-owner` | Whoever writes and keeps the requirement text | A requirements question; which of two contradicting cases is right where no requirement settles it |
| `domain-expert` | Whoever knows the business rules | Whether an inferred domain fact holds |
| `developer` | Whoever owns the change under test | What the change touches, when a critical step's touch is unknown |
| `source-owner` | The owner of a cited source outside the team | That source's content, and an exposure in it |

A team that needs another role keeps its own copy of [vocabulary.json](../scripts/vocabulary.json)
outside the plugin and names it in the header's `Vocabulary` field, which the checker then reads
([checker.md](checker.md), Invocation). The report and the export name roles, never people.

<!-- vocabulary: destinations -->
| Key | Written as | Becomes |
|---|---|---|
| `case` | `case:<the case's id in its tool>` | Part of one comment on that case, which the person posts in the test management system |
| `suite` | `suite:<the suite's path>` | Part of one note for the suite's owner: a new case, a merge, a move or a parking |
| `ticket` | `ticket:<key>` | Part of one comment on that ticket, for the requirements' owner |
| `page` | `page:<link>` | An inline comment where a quote from that page is unique, otherwise part of one comment on the page |
| `discussion` | `discussion` | An item on the person's agenda, grouped by role; the skill never posts it. Always the destination of an exposure |

<!-- vocabulary: provenance -->
| Key | Meaning |
|---|---|
| `review` | Found by the per-case or the suite pass |
| `baseline` | Found by the coverage pass: a matrix row, the backward pass, or a baseline condition that raised a requirements question |
| `person` | Added by the person, with a `P-` id |

## 2. Wording that authors act on

requirements-review's wording rules hold
([its section 2](../../requirements-review/references/report-format.md#2-wording-that-authors-act-on)):
write about the text, never its author; give the consequence in one clause; ask one question per
gap; name roles, never people; keep markup plain. Three deltas:

- **A proposal may be the exact edit.** It is exact replacement text when every value in it is
  cited (the requirement, the case's own preconditions, the triggering input), with `[UNGROUNDED]`
  and a question in place of any value no source gives; a complete rewritten case only for an
  `oracle` or `data` blocker; and for a coverage gap only the condition, the layer to observe and
  the target case or suite, leaving the case's design to test-planner. requirements-review gives a
  direction only, because its addressee writes the requirement; here the case is what is fixed,
  and an exact line is faster to apply and just as checkable when every value in it is cited.
- **Every number says where it comes from, what it belongs to and its unit**, in findings and in
  proposals alike: 14 days from precondition 4; at most 10 seconds; a time in UTC. Counts are
  quoted from the checker.
- **A merge, a deletion, a move or a parking is a proposal** the person or the case's owner carries
  out in their own tool. The skill edits no case.

## 3. The report file

### Where it lives

`.specs/<slug>/reviews/test-case-review-<YYYY-MM-DD>.md`, where spec-driven-dev's
[spec-folder.md](../../spec-driven-dev/references/spec-folder.md) puts reviews, with `-2`, `-3`
before `.md` for a second run that day. Beside it go the checker's export (`-export.json` in place
of `.md`), the copy-ready text (`-export.md`) and the baseline reader's result,
`case-baseline-<YYYY-MM-DD>.md`.

The draft written at Step 5 is this file without its Coverage section, which waits for the
matrix. Structure mode first runs at Step 6, so nothing checks the draft before then.

A long report may be assembled by a scratch script that holds nothing the report does not. Keep
it in the spec folder's `scratch/` and delete it once structure mode passes, so that no rerun, a
resumed session's included, can overwrite the person's decisions.

### A complete example

A valid report at Step 7, every decision still empty: a first review of one suite against one
ticket. Every rule in this file holds for it, and it is the template a report starts from: keep its
fill-in comment as it is, and replace the rest. The data is synthetic.

```markdown
# Test case review: Loans/Renewal against ticket:LIB-210

<!--
How to fill this in. The checker ignores this comment.
- Write approve or decline after "Decision:" in each finding. Neither needs a reason.
- Rewrite, Note and Private note go after Decision, in that order. Rewrite: your wording, which
  replaces the review's text in the export; quotes and the Table stay as they are. Note: a line
  added to the exported item. Private note: yours only, never exported.
- To drop a finding, decline it; do not delete it. A deleted finding makes the declared count
  wrong, and the checker then refuses the whole file.
- The skill changes no case. Each approved proposal is applied by you or the case's owner in the
  test management system.
- To add a finding, copy the template below, number it P-1, P-2 and so on, and cite a row of the
  Cases or Sources table.
- When every finding has a decision, tell the reviewer you are done.

### P-1 | steps | major | short title
- **Case:** RC-1 where in the case
- **Anchor:** case
- **Quote:** RC-1: "the exact words" [unchecked]
- **Problem:** what the case says or lacks
- **Reason:** why it matters, in one clause
- **Form:** proposal
- **Ask:** what the addressee decides
- **Proposal:** the edit, as exact text where every value is cited
- **Addressee:** case-author
- **Destination:** case:QA-301
- **Provenance:** person
- **Decision:**
-->

## Review

- **Scope:** the suite Loans/Renewal, read through the test management system's read-only connector; bands: impact-only
- **Designed from:** ticket:LIB-210
- **Slug:** loan-renewal
- **Date:** 2026-12-03
- **Iteration:** 1
- **Earlier review:** none
- **Change type:** back-end, user-interface
- **Critical steps:** direct: Loan renewal, step 1
- **House standard:** none
- **Structure:** S-4
- **Duplicate scan:** Loans/Renewal and the related suite Loans/Holds that S-4 names: 21 titles listed, 2 pairs compared body to body; a pair whose titles differ can be missed
- **Findings declared:** 7

## Sources

| Id | Reference | Tier | Version read | Read | Notes |
|---|---|---|---|---|---|
| S-1 | ticket:LIB-210 | main | updated:2026-11-25T08:30Z | full | |
| S-2 | page:https://portal.example/pages/renewal-rules | page | rev:7 | full | |
| S-3 | verbal:product-owner, 2026-11-26, relayed by tester | verbal | none | relayed | partial renewal, renewing only some copies of a loan of several, is planned for the next release |
| S-4 | file:.ai/critical-journeys.md | given | hash:3f9c2a71b0de | full | the touched step and the Components and Suites table |

## Source notes

- none

## Cases

| Id | Case | Suite | Kind | Status | Version read | Hash | Read | Notes |
|---|---|---|---|---|---|---|---|---|
| RC-1 | QA-301 | Loans/Renewal | concrete | active | updated:2026-11-20T09:12Z | hash:a41c0e9b27d3 | full | |
| RC-2 | QA-302 | Loans/Renewal | concrete | active | updated:2026-11-21T14:05Z | hash:5be8d1f04a62 | full | |
| RC-3 | QA-303 | Loans/Renewal | concrete | active | updated:2026-11-21T14:40Z | hash:c07f3a9e1d58 | full | |
| RC-4 | QA-304 | Loans/Renewal | concrete | active | updated:2026-11-22T10:01Z | hash:19d6b2e8f0a4 | full | |
| RC-5 | QA-305 | Loans/Renewal | concrete | active | updated:2026-11-22T10:30Z | hash:e2a95c7d4b10 | full | |
| RC-6 | QA-306 | Loans/Renewal | concrete | active | updated:2026-10-02T16:20Z | hash:7c3e0f2a9b81 | full | |
| RC-7 | QA-307 | Loans/Renewal | concrete | not-built | updated:2026-11-26T11:00Z | hash:0b8d4e6f2c97 | full | |
| RC-8 | test_renewal_by_another_member_is_refused | tests/lending | automated | active | rev:4f2a9c1 | hash:d5f1a3c8e602 | full | counted as coverage, not reviewed case by case |

## Baseline

- **State:** built
- **Reader:** a fresh sub-agent with an explicit model of the same family as this session; the cases were reachable through the same read-only connector; the touched step's register row went to it without its Case column; the host attached the project's instruction files, which the leak check does not cover
- **Independence:** some-independence
- **Leak check:** clean
- **Requirement ids:** S-1 criterion 1; S-1 criterion 2; S-1 criterion 3; S-2 section "Availability"; S-4 Loan renewal, step 1
- **Discarded:**
  D-1 unsourced: the renew button is green; no source states a colour, and no rule needs one
  D-2 not-a-condition: a step, select Renew and confirm, whose condition BC-1 already states

| Id | Requirement | Condition | Class | Technique | Quote | Band |
|---|---|---|---|---|---|---|
| BC-1 | S-4 Loan renewal, step 1 | The member renews their own loan before a hold notice is printed | stated | | S-4: "renews a loan before a hold notice is printed" [unique] | high |
| BC-2 | S-1 criterion 1 | A renewal after the hold notice is printed is refused | derived | boundary: the first moment past the stated limit | S-1: "until a hold notice is printed for it" [unique] | high |
| BC-3 | S-1 criterion 2 | The renewal extends the current due date by the renewal period | stated | | S-1: "extends the current due date by the period" [unique] | high |
| BC-4 | S-1 criterion 2 | A loan past its due date can still be renewed within 3 days | stated | | S-1: "within 3 days" [unique] | medium |
| BC-5 | S-1 criterion 3 | The loan page shows the status Renewed and the renewals used | stated | | S-1: "shows the status Renewed and the renewals used" [unique] | medium |
| BC-6 | S-2 section "Availability" | The item page shows the renewed copy as on loan until the new due date | stated | | S-2: "shown as on loan until the new due date" [unique] | medium |
| BC-7 | S-1 criterion 1 | Another member cannot renew the loan | derived | role: anyone but the member whose loan it is | S-1: "renew their own loan" [unique] | medium |

## Coverage

- **Control:** not-required

| Condition | State | Cases | Missing | Annotation | Finding |
|---|---|---|---|---|---|
| BC-1 | covered | RC-1: "the loan status changes to Renewed" [unique] | | | |
| BC-2 | not-covered | | | | F-2 |
| BC-3 | partial | RC-2: "the new due date equals the value in the loans table" [unique] | value | | F-1 |
| BC-4 | not-covered | | | blocked: F-5 | F-5 |
| BC-5 | covered | RC-4: "the loan page shows Renewed and Renewals: 1 of 2" [unique]; RC-5: "the loan page shows Renewed and Renewals: 1 of 2" [unique] | | | |
| BC-6 | partial | RC-3: "copies[copy].due_back = the new due date" [unique] | layer | | F-3 |
| BC-7 | covered | RC-8: "assert response.status_code == 403" [unique] | | | |

## Parked

| Case | Waits on | Trigger | Trigger state |
|---|---|---|---|
| RC-7 | partial renewal, planned for the next release (S-3) | ticket LIB-230 is done | stated |

## Findings

### F-1 | oracle | blocker | The due date is checked against the table the renewal writes
- **Case:** RC-2 expected result 2
- **Condition:** BC-3
- **Source:** S-1 criterion 2
- **Anchor:** case
- **Quote:** RC-2: "the new due date equals the value in the loans table" [unique]
  S-1: "extends the current due date by the period" [unique]
- **Problem:** The expected due date is read from the table the case verifies, so the case passes whatever date the renewal writes there.
- **Reason:** the expected value has no source of its own.
- **Misses:** a renewal to the wrong due date, because expected and actual come from the same table.
- **Form:** proposal
- **Ask:** Replace expected result 2 with values taken from the loan and from criterion 2?
- **Proposal:** Expected result 2 reads: "The loan page shows Renewals: 1 of 2 (criterion 3), and the due date stored for the loan is 15 December 2026, its due date of 1 December 2026 in precondition 3 plus the renewal period of 14 days in precondition 4 (criterion 2)."
- **Addressee:** case-author
- **Destination:** case:QA-302
- **Provenance:** review
- **Decision:**

### F-2 | coverage | blocker | No case tries to renew after the hold notice is printed
- **Condition:** BC-2
- **Source:** S-1 criterion 1
- **Anchor:** condition
- **Problem:** No case in scope renews a loan whose hold notice is printed, so the refusal is never checked.
- **Reason:** BC-2 is High band and lies on a directly touched critical step.
- **Misses:** a renewal accepted after the hold notice is printed, which keeps the copy from the member waiting to pick it up at the desk.
- **Step:** Loan renewal, step 1
- **Form:** proposal
- **Ask:** Add a case for BC-2 to Loans/Renewal?
- **Proposal:** A new case in Loans/Renewal for BC-2, observed where the member sees the refusal and in the loan's status; test-planner designs it from criterion 1.
- **Addressee:** qa-owner
- **Destination:** suite:Loans/Renewal
- **Provenance:** baseline
- **Decision:**

### F-3 | coverage | major | The new due date is checked in a table, not on the item page
- **Case:** RC-3 expected result 1
- **Condition:** BC-6
- **Source:** S-2 section "Availability"
- **Anchor:** condition
- **Quote:** RC-3: "copies[copy].due_back = the new due date" [unique]
- **Problem:** RC-3 checks the copy record only; BC-6 asks for the copy shown as on loan until the new due date on the item page.
- **Reason:** the item page can still show the old due date while the record holds the new one.
- **Form:** proposal
- **Ask:** Add an item-page result to RC-3?
- **Proposal:** RC-3, a new first expected result: "The item page shows the renewed copy as on loan until the new due date (S-2, section Availability)", its exact text [UNGROUNDED]: which wording does the item page use?
- **Addressee:** case-author
- **Destination:** case:QA-303
- **Provenance:** baseline
- **Decision:**

### F-4 | traceability | minor | RC-6 checks an archive rule no source states
- **Case:** RC-6
- **Anchor:** unmatched
- **Quote:** RC-6: "archived 30 days after the loan ends" [unique]
- **Searched:** S-1, S-2 and S-3: none states an archive rule
- **Problem:** RC-6 checks that an ended loan is archived after 30 days, and no collected source states an archive rule.
- **Reason:** the case is obsolete, redundant, or the only record of a requirement missing from the sources, and each reading needs a different action.
- **Form:** question
- **Ask:** Is the 30-day archive rule current, and if so, where is it written? If it is not, should RC-6 be parked or retired?
- **Addressee:** qa-owner
- **Destination:** case:QA-306
- **Provenance:** baseline
- **Decision:**

### F-5 | requirements | major | Criterion 2 does not say which 3 days
- **Condition:** BC-4
- **Source:** S-1 criterion 2
- **Anchor:** source
- **Quote:** S-1: "within 3 days" [unique]
- **Problem:** Criterion 2 does not say whether the 3 days are calendar or opening days, or when they start, and no case covers BC-4.
- **Reason:** a case for BC-4 designed now would guess the deadline it checks.
- **Form:** question
- **Ask:** Are the 3 days calendar or opening days, and do they start on the due date or on the day after it?
- **Addressee:** requirement-owner
- **Destination:** ticket:LIB-210
- **Provenance:** baseline
- **Decision:**

### F-6 | exposure | major | A precondition holds a password
- **Case:** RC-2
- **Anchor:** field
- **Location:** RC-2 preconditions, item 2
- **Problem:** The item holds what looks like a working password for the staging librarian account.
- **Reason:** anyone who can open the case can use it.
- **Form:** issue
- **Ask:** Please remove it from the case, have it rotated, and name where testers get the account instead.
- **Addressee:** case-author
- **Destination:** discussion
- **Provenance:** review
- **Decision:**

### F-7 | duplicate | minor | RC-5 repeats RC-4 and adds one check
- **Case:** RC-5; RC-4
- **Anchor:** case
- **Quote:** RC-5: "the loan page shows Renewed and Renewals: 1 of 2" [unique]
  RC-4: "the loan page shows Renewed and Renewals: 1 of 2" [unique]
- **Problem:** RC-5 has RC-4's role, preconditions and steps; only its confirmation check is its own.
- **Table:**
  | Check in RC-5 | In RC-4 | Proposal |
  |---|---|---|
  | the loan page shows Renewed | yes, expected result 1 | none |
  | the loan page shows Renewals: 1 of 2 | yes, expected result 1 | none |
  | the member receives the confirmation message | no | add to RC-4 as expected result 2, moved from RC-5 |
- **Reason:** two copies of one case drift apart, and every run counts the behaviour twice.
- **Form:** proposal
- **Ask:** Move RC-5's confirmation check into RC-4? Deleting RC-5 is a separate decision, once the check has moved.
- **Proposal:** RC-4, a new expected result 2: "The member receives the confirmation message (moved from QA-305)."
- **Addressee:** qa-owner
- **Destination:** suite:Loans/Renewal
- **Provenance:** review
- **Decision:**

## Not checked

- none

## Corrections

- none

## Done well

- RC-1 names the role, the starting state and the exact status the member sees.
```

After the person decides, a finding's last lines read like this; `Answer` is added later, once the
addressee has answered or applied it:

```markdown
- **Decision:** approve
- **Rewrite:** Expected result 2 reads the due date from the loans table it checks. Please take the
  date from preconditions 3 and 4 instead: 15 December 2026.
- **Private note:** the same pattern may be in the Loans/Holds suite
- **Answer:** case:QA-302, updated 2026-12-06: expected result 2 rewritten as proposed
```

### Sections

Level-2 headings name the sections, matched on their exact text.

| Section | Required | Holds |
|---|---|---|
| `## Review` | Yes | The header fields |
| `## Sources` | Yes | The requirement source register |
| `## Source notes` | Yes | Instruction-like text found in a source or a case, described; or `- none` |
| `## Cases` | Yes | The case register |
| `## Baseline` | Yes | The baseline fields, then its condition table when it has conditions |
| `## Coverage` | Yes | `Control` and the coverage matrix; or the single item `- not measured` |
| `## Parked` | Yes | One row per parked case; or `- none` |
| `## Earlier findings` | When `Iteration` is 2 or more, and only then | The status of the earlier review's findings, each `not-fixed` or `partly-fixed` one carried by a finding's `Earlier`; or `- none` |
| `## Findings` | Yes | The findings, possibly none |
| `## Not checked` | Yes | What the review did not check; or `- none` |
| `## Corrections` | Yes | The refuting read of Step 7, then changes made after the person first saw the report; or `- none` |
| `## Recheck` | In gate mode, once a finding is approved | The re-check of sources and cases before export |
| `## Done well` | No | What the cases do well; not parsed |

Any other level-2 section is allowed and ignored. A level-1 title is optional.

A field is a line that starts in the first column with `- **<Name>:**`, then its value; a list item
is any other line that starts in the first column with `- `. Both continue on the lines after them
that are blank or indented by at least two spaces or a tab: the lines are joined with line breaks,
their indentation removed, and blank lines at the start and the end dropped, so a value may begin on
the line after its field. A field line with nothing after it and no continuation is empty, and an
empty field counts as absent. In a section that holds list items (Source notes, Not checked,
Corrections, and the items of the Recheck), a field line is a list item whose text is
`<Name>: <value>`. A table is a run of lines that each begin with a pipe in the first column: a
header row, a delimiter row, then one row per entry, cells split at every pipe not written `\|`, and
each cell trimmed. In a table cell, a pipe is written `\|`.

### The Review header

One field per line, in any order. Every field is required but `Vocabulary`.

| Field | Value |
|---|---|
| `Scope` | The cases under review, by reference: the suites, labels, ids or file, and how they were read, for cases in a file how they were sliced (the case register's rule in [intake.md](intake.md), or the command used when the file has another shape), the artifact's own gap rows (Non-Coverage, Open Gaps, verification methods) among them when it has any; and each thing the review narrowed or set aside, in a short phrase: cases designed from other sources, a group whose own trace names a source this review did not collect, cases that trace to the design, parts of an inventory left out of `Requirement ids`, a case taken out of scope because its body stayed unread, and `bands: impact-only` when no design scores the conditions, or `bands: design and impact` when a design scores some and the impact anchors band the rest. Free text |
| `Designed from` | The Reference of the Sources row whose tier is `main` |
| `Slug` | The task slug, with no whitespace |
| `Date` | The review date, `YYYY-MM-DD` |
| `Iteration` | `1` for a first review; `2`, `3` and so on for a re-review. A whole number, no leading zero |
| `Earlier review` | `none` when `Iteration` is 1; otherwise where the earlier review is: its report's path, or the posted comment the status table is rebuilt from. Not empty, and not `none` |
| `Change type` | One or more `change_types` keys, separated by commas, none twice |
| `Critical steps` | `none-registered`; or `not-touched`; or entries separated by `;`, each `<touch>: <step>` with the touch `direct`, `indirect` or `unknown`, the step named as the register names it, no step twice (steps compare as `Step` does: Field values) |
| `House standard` | `none`; or one or both of `kit` and `team`, separated by a comma |
| `Structure` | The `S-` id of the source that declares the suite structure; or `none` |
| `Duplicate scan` | The duplicate scan surface: what was listed and compared, in numbers, and its recall limit. Free text |
| `Findings declared` | How many `F-` findings the report holds, in digits. A parse control only: every count shown to people is derived by the checker |
| `Vocabulary` | Optional. A team's own copy of the vocabulary file, as a path relative to the project root, on one line, with no drive, root or `~` at its start |

<!-- vocabulary: house_standards -->
| Key | Meaning |
|---|---|
| `none` | No house standard was adopted: a house check ([criteria.md](criteria.md), General and house checks) does not fire |
| `kit` | The team adopted the kit's written-case standard: its rules that no procedure in criteria.md names apply as house checks |
| `team` | The team's review-rules register holds rules this review applies |

### The Sources table

The requirement register: the first table in `## Sources`, its header exactly `Id`, `Reference`,
`Tier`, `Version read`, `Read`, `Notes`. Lines outside it are ignored. The meanings are
requirements-review's ([The source register](../../requirements-review/references/collection.md#the-source-register)).

| Cell | Value |
|---|---|
| `Id` | An `S-` id, unique |
| `Reference` | `<kind>:<value>`: a `source_kinds` key, a colon and a value that is not empty |
| `Tier` | A `tiers` key |
| `Version read` | `<marker>:<value>` with a `version_markers` key that takes a value, or `none`; `none` only for the kinds `paste` and `verbal`, or when Read is `not-opened` or `could-not-read` |
| `Read` | A `read_statuses` key |
| `Notes` | Free text; required when Read is `partial`, `not-opened`, `could-not-read` or `relayed` |

Exactly one row has the tier `main`. A row of kind `verbal` has the tier `verbal` and the Read status
`relayed`, and no other row has either. No row has the tier `image`.

### The Cases table

The case register: the first table in `## Cases`, its header exactly `Id`, `Case`, `Suite`, `Kind`,
`Status`, `Version read`, `Hash`, `Read`, `Notes`, with at least one row. Lines outside it are
ignored. A case is recorded by its id, its version and a hash of its body as read, never by its
text.

| Cell | Value |
|---|---|
| `Id` | An `RC-` id, unique |
| `Case` | The case's id in its tool or file, verbatim (an external `TC-07` or `C-12` stays as written); not empty, no whitespace, unique |
| `Suite` | The suite's path as the tool gives it; or `none` when the inventory has no suites |
| `Kind` | A `case_kinds` key |
| `Status` | A `case_statuses` key: `active`, or the parked bucket the case sits in |
| `Version read` | The tool's stamp, `rev:<value>` or `updated:<value>`; or `none` |
| `Hash` | `hash:` and 12 lowercase hex characters, from the checker's `--hash -` with the case body as read piped to it; or `none`. `hash:` when Read is `full`, `partial` or `unchanged`; `none` when it is `listed` or `could-not-read` |
| `Read` | A `case_reads` key; `unchanged` only when `Iteration` is 2 or more |
| `Notes` | Free text; required when Read is `partial`, `listed` or `could-not-read` |

### The Baseline section

Fields first, one per line, in any order; then, in the states that keep conditions, the condition
table.

| Field | Value | Present when State is |
|---|---|---|
| `State` | A `baseline_states` key | Always |
| `Reader` | Who derived the baseline, by kind and never by name, with the model family; whether the cases were reachable; any context the host attached, which the leak check cannot see; when one message was relaunched after a usage limit, both launches and which one returned | Always |
| `Independence` | An `independence` key | `built` |
| `Why not` | Why it did not run, or did not measure | `not-measured`, `did-not-run` |
| `Leak check` | A `leak_results` key, then a comma and detail, required after `explained` and optional otherwise; after `explained` the detail names each hit by signal, location and `RC-` id, never by its words, and the derivation from the reader's input that explains it, and after `not-run` why it did not run or could not | `built`, `not-blinded` |
| `Requirement ids` | The harvested requirement ids, entries separated by `;`, each `S-<n> <place>`: an `S-` id of the register and the place, not empty; the place may name an id of that source and a part of it (`S-1 UC-01 main flow`); no entry twice | `built`, `not-blinded`, `all-rejected` |
| `Discarded` | `none`, or one entry per line: `D-<n> <reason>: <detail>`, the reason a `discard_reasons` key and the detail not empty | `built`, `not-blinded`, `all-rejected` |

A field present outside its states is a problem. The state `built` needs the leak check `clean` or
`explained`, and `leak` and `not-run` need the state `not-blinded`. The state `all-rejected` needs
at least one `D-` entry.

A review scoped to part of an inventory narrows `Requirement ids` to the parts its cases are meant
to cover, one entry per part, such as
`S-1 UC-01 main flow; S-1 UC-01 alternative A2; S-1 NFR-02 first bullet`. The parts left out are
named in `Scope` only: the person scoped them out, so they add no Not checked item.

The condition table follows the fields in the states `built` and `not-blinded`, and in no other
state: its header exactly `Id`, `Requirement`, `Condition`, `Class`, `Technique`, `Quote`, `Band`,
with at least one row.

| Cell | Value |
|---|---|
| `Id` | A `BC-` id, unique |
| `Requirement` | One of the `Requirement ids` entries, compared as `Step` is |
| `Condition` | What must be proven, in the review's own words; not empty |
| `Class` | A `condition_classes` key |
| `Technique` | The technique that yields a derived condition, not empty when Class is `derived`; empty when it is `stated` |
| `Quote` | Exactly one quote entry from a source (Field values, `Quote`): the rule the condition states or derives from |
| `Band` | A `bands` key |

### The Coverage section

When the Baseline State is `built` or `not-blinded`, and at least one `active` row of the case
register is read `full`, `partial` or `unchanged`, the section holds the field `Control`, then the
matrix. Otherwise it holds the single item `- not measured`, and nothing else.

`Control` is a `control_results` key, then optionally a comma and detail. It is `not-required`
unless every matrix row is `covered`; then it is `reported`, `missed` or `not-run`.

The matrix's header is exactly `Condition`, `State`, `Cases`, `Missing`, `Annotation`, `Finding`, with
one row per baseline condition.

| Cell | Value |
|---|---|
| `Condition` | A `BC-` id of the condition table; each appears in exactly one row |
| `State` | A `coverage_states` key |
| `Cases` | For `covered` and `partial`: one or more quote entries from cases (Field values, `Quote`), separated by `;`, each from a row whose Status is `active` and whose Read is `full`, `partial` or `unchanged`. Empty otherwise |
| `Missing` | For `partial`: one or more `partial_missing` keys, separated by commas, none twice. Empty otherwise |
| `Annotation` | Empty; or, for `not-covered` only, one `annotations` entry: `parked: <RC- ids>`, separated by commas, each a row with a parked Status; or `blocked: <the open question>`, not empty; or `accepted: <the artifact's row, by its own words or id>, <the accepting role>`, the role `none named` when the row names none, split at its last comma, neither part empty |
| `Finding` | For `partial` and `not-covered`: one or more `F-` or `P-` ids, separated by commas, each a finding whose `Condition` lists this row's id and whose form is `proposal` or `question`. Empty otherwise |

- `not-covered` is allowed only when every `active` case row is read `full` or `unchanged`;
  `not-checked` only when one is not.
- A finding whose `Condition` lists a condition sits in that condition's row, which is `partial`
  or `not-covered`.
- A `not-covered` row whose condition's Band is `high` names only `blocker` findings, unless it is
  annotated `accepted`: the artifact records the gap as accepted, and the row's finding is the
  question to `qa-owner` whether that still holds after the change, `minor` off every critical
  step, and `major` on a touched one, carrying the step in `Step`
  ([coverage.md](coverage.md), The matrix).

### Parked

The single item `- none` when no case row has a parked Status. Otherwise one table, its header
exactly `Case`, `Waits on`, `Trigger`, `Trigger state`, with one row for each parked case row and no
other row: `Case` its `RC-` id, `Waits on` and `Trigger` free text, not empty, and `Trigger state` a
`trigger_states` key. A parked case whose trigger state is `none` or `fired` is cited in the `Case`
of at least one `parking` finding. The section holds nothing else.

### Earlier findings

Present when `Iteration` is 2 or more, and only then. The single item `- none` when the earlier
review had no findings; otherwise one table, its header exactly `Finding`, `Title`, `State`,
`Evidence`, with one row per finding the earlier review exported (one the person declined was never
exported and is not a row). The section holds nothing else.

| Cell | Value |
|---|---|
| `Finding` | The earlier finding's `F-` or `P-` id, unique in the table |
| `Title` | Its short title; not empty |
| `State` | An `earlier_states` key |
| `Evidence` | For `fixed`: one or more quote entries from cases, separated by `;`, quoting the new text. For `partly-fixed` and `no-longer-applicable`: free text, not empty, saying what remains or why (for a question since answered, the source place that answers it). For `not-fixed`: free text, or empty |

The findings of this review continue the numbering: every `F-` finding id in `## Findings` is
greater than every `F-` id in the table, and every `P-` id greater than every `P-` id there.

A settled finding is never raised again, and an unsettled one is carried once. A row whose State is
`fixed` or `no-longer-applicable` is named by no finding. A row whose State is `not-fixed` or
`partly-fixed` is carried into this review as a new finding, with a new id as above, whose `Earlier`
field names the row's id. The carried finding is judged afresh on the current case: its severity,
anchor and quotes are this review's, its Problem says what still stands, and it counts in the
verdict like any other finding. Every such row is named by exactly one finding. A coverage gap that
is still open is carried the same way, so that its matrix row still names a finding of this report.

A re-review of the example, its header changed to `Iteration: 2` and
`Earlier review: .specs/loan-renewal/reviews/test-case-review-2026-11-20.md`, every `F-` id in
its body raised by 8, and the line `- **Earlier:** F-3` added after the `Provenance` of the finding
that was F-3 and is now F-11, holds:

```markdown
## Earlier findings

| Finding | Title | State | Evidence |
|---|---|---|---|
| F-1 | RC-1 waits with no bound | fixed | RC-1: "until the dialog closes (at most 10 seconds)" [unique] |
| F-2 | RC-4 expects "successful" with no value | fixed | RC-4: "the loan page shows Renewed and Renewals: 1 of 2" [unique] |
| F-3 | RC-3 checks nothing about the new due date | partly-fixed | expected result 1 checks the copy record now; the item page is still not checked |
| F-4 | No case for a partial renewal | no-longer-applicable | partial renewal moved to the next release, and RC-7 is parked |
```

### Findings: the heading

Each finding starts with a level-3 heading inside `## Findings`, in the form
`### <id> | <criterion> | <severity>`, optionally followed by ` | <title>`. Split on `|` and trimmed,
it has three or four parts: the id is `F-` (the review) or `P-` (the person) and a number (Ids),
unique in the report; the criterion is a `criteria` key; the severity a `severities` key; the
title, when present, is not empty.

### Findings: the fields

Fields appear in the order below, each at most once. A field the table does not allow must be
absent or empty. The order puts what is cited and the anchor before the reasoning, so the person
meets the case's or the source's words before the review's argument.

| Order | Field | Filled by | Present |
|---|---|---|---|
| 1 | `Case` | review | With the anchors `case` and `unmatched`; optional with `condition` and `field`; otherwise not allowed |
| 2 | `Condition` | review | With the anchor `condition`; optional with `case`, `unmatched`, `source` and `absent`; not allowed with `field` |
| 3 | `Source` | review | With the anchors `condition`, `source` and `absent`; optional otherwise |
| 4 | `Anchor` | review | Always |
| 5 | `Quote` | review | With the anchors `case`, `unmatched` and `source`; with `condition` when `Case` is present, and not allowed when it is absent; not allowed with `absent` and `field` |
| 6 | `Searched` | review | With the anchor `unmatched`; otherwise not allowed |
| 7 | `Belongs` | review | With the anchor `absent`; otherwise not allowed |
| 8 | `Location` | review | With the anchor `field`; otherwise not allowed |
| 9 | `Problem` | review | Always |
| 10 | `Table` | review | With the criterion `duplicate` and the form `proposal`; optional otherwise |
| 11 | `Reason` | review | Always |
| 12 | `Misses` | review | When the severity is `blocker`; otherwise not allowed |
| 13 | `Step` | review | Optional |
| 14 | `Rule` | review | With the criterion `house`; optional otherwise |
| 15 | `Form` | review | Always |
| 16 | `Ask` | review | Always |
| 17 | `Proposal` | review | When the form is `proposal`; optional with `question`; not allowed with `issue` |
| 18 | `Addressee` | review | Always |
| 19 | `Destination` | review | Always |
| 20 | `Provenance` | review | Always |
| 21 | `Earlier` | review | Optional when `Iteration` is 2 or more, to carry a row of the Earlier findings table; not allowed otherwise |
| 22 | `Decision` | person | Always, as a line; empty until decided |
| 23 | `Rewrite` | person | Optional |
| 24 | `Note` | person | Optional |
| 25 | `Private note` | person | Optional |
| 26 | `Answer` | person | Optional; only when the decision is `approve` |

In a `P-` finding the person fills every field, under the same rules.

### Field values

- `Case`: entries separated by `;`, each an `RC-` id of the register, then optionally a space and
  where in the case (`RC-2 expected result 2`, `RC-6 preconditions, item 1`). An id may appear
  twice.
- `Condition`: `BC-` ids of the condition table, separated by commas, none twice.
- `Source`: entries separated by `;`, each an `S-` id of the register, a space, and where in that
  source (a criterion number, a section, a field, a comment's date).
- `Anchor`: an `anchor_types` key.
- `Quote`: one entry per line: `<id>: "<exact text>"`, the id an `RC-` id that `Case` cites or an
  `S-` id that `Source` cites; then optionally ` before "<words>"`, the words immediately before
  the quote in the text it quotes, the case or the source, then optionally ` after "<words>"`,
  the words immediately after it; then a space and a `quote_checks` key in square brackets.
  `repeated` needs `before` or `after`. The same entry form, with the ids the cell names, is a
  quote entry in the condition table, the matrix and the Earlier findings table, where several
  entries are separated by `;`.
- `Searched`: free text, not empty; every `S-` and `RC-` id in it is a row of a register.
- `Belongs`: free text that starts with an `S-` id `Source` cites, then where the missing
  statement belongs: `S-1, after criterion 2`.
- `Location`: an `RC-` id `Case` cites or an `S-` id `Source` cites, a space, then the field, not
  empty: `RC-2 preconditions, item 2`.
- `Problem`, `Reason`, `Misses`, `Rule`, `Ask`, `Proposal`: free text, not empty.
- `Table`: free text, a Markdown table on the continuation lines, each indented by two spaces so
  that it stays inside the field. For a duplicate proposed for merging it is the check-level merge
  diff: one row per check of the case to be absorbed, saying where the surviving case holds it, or
  proposing it as an addition with where it came from. A duplicate candidate seen from titles
  alone is a `question` and needs no table.
- `Step`: the step of a `direct`, `indirect` or `unknown` entry in `Critical steps`, compared with
  every run of whitespace, line breaks included, read as one space and case ignored.
- `Form`: a `forms` key. `Addressee`: a `roles` key. `Provenance`: a `provenance` key.
- `Earlier`: one `F-` or `P-` id of the Earlier findings table, the id of a row whose State is
  `not-fixed` or `partly-fixed`: `F-3`.
- `Destination`: entries separated by commas, each `discussion` or `<key>:<value>` with a
  `destinations` key that takes a value and a value that is not empty and holds no comma (write a
  comma in a link as `%2C`); no entry twice. A `case:` value is the `Case` cell of a register row.
- `Decision`: empty, or a `decisions` key.
- `Rewrite`, `Note`, `Private note`, `Answer`: free text.

### Rules across fields

- The anchor is one the criterion's `anchors` allows ([vocabulary.json](../scripts/vocabulary.json)).
- A criterion whose `settled_by` is `role` takes the form `question`.
- A `traceability` finding with the anchor `unmatched` (an orphan) takes the form `question`; one
  with the anchor `case` (a false link) quotes at least one case and at least one source.
- A `duplicate` or `contradiction` finding, and a `chain` finding with the anchor `case`, quotes at
  least two different cases.
- A `coverage` finding takes the form `proposal` or `question`, and the provenance `baseline` or
  `person`. The provenance `baseline` goes with the criteria `coverage`, `traceability` and
  `requirements` only.
- A finding under a criterion whose `scope` is `case` cites in `Case` at least one row whose Kind is
  not `automated`: automated tests count as coverage and are not reviewed case by case.
- With the anchor `unmatched`, `Case` names exactly one case. With the anchor `condition`,
  `Quote` holds at least one entry for each case `Case` cites, and `Source` cites the source of the
  quote of each condition `Condition` lists.
- The criterion `exposure` needs the severity `major`, the anchor `field` and the destination
  `discussion` alone; the anchor `field` is used by `exposure` only.
- The form `issue` needs the anchor `case`, `source` or `field`.
- The criterion `house` needs a `House standard` other than `none`. The criterion `placement` needs
  a `Structure` other than `none`.
- A finding with a `Step` has the severity `blocker` or `major`.
- The provenance `person` goes with a `P-` id, and a `P-` id with `person`.
- An `Earlier` needs an `Iteration` of 2 or more. Each row of the Earlier findings table whose State
  is `not-fixed` or `partly-fixed` is named by exactly one finding, and no other row is named.
- An `Answer` needs the decision `approve`.

### The person's fields and the open state

<!-- vocabulary: decisions -->
| Key | Meaning |
|---|---|
| `approve` | Export this finding |
| `decline` | Do not export it; no reason is required, as none is for approving |

- `Rewrite` replaces the review's wording in the export (Problem, Reason, Misses, Ask and
  Proposal). The id, severity, form, quotes and Table stay, and a quote is never altered.
- `Note` adds a line to the exported item.
- `Private note` is the person's own and never leaves the report: not into the export or any
  summary. A reason for declining, if the person writes one, goes here.
- `Answer` is written after export: what the addressee answered or applied, briefly, and where.

A finding's state is derived, never written:

<!-- vocabulary: finding_states -->
| Key | When |
|---|---|
| `undecided` | The decision is empty |
| `declined` | The decision is `decline` |
| `open` | The decision is `approve`, and there is no Answer |
| `answered` | The decision is `approve`, and there is an Answer |

test-planner reads a finding addressed to `requirement-owner` as a known requirements gap while it
is undecided or approved with no Answer (the states `undecided` and `open`), and no other finding
of this report.

### Not checked, Corrections, Done well

`## Not checked` and `## Corrections` hold list items only, at least one, or the single item
`- none`. Not checked lists what the review knows it did not check beyond what the checker derives:
a pass not run and why, a suite inside Scope that the duplicate scan did not reach, a case taken
out of scope because its body stayed unread, a check the person ruled out. Parts the person scoped
out before the review (excluded case groups, narrowed requirement parts) are named in `Scope`
only. The checker adds the sources and cases that were not read in full, the requirement ids with
no baseline condition, the conditions not checked, the quotes not looked for again and, at
export, the rows whose fresh read failed ([checker.md](checker.md), The verdict). The baseline,
the coverage and the duplicate scan never go here: their own lines (`duplicates:` among them)
travel with every verdict. Corrections opens with the `refuting read:` item that Step 7 writes
([gate.md](gate.md), The stop) and lists each change made after the person first saw the
report; a finding whose quote is fixed or re-anchored after the person decided it has its
`Decision` cleared and goes back to the person.
`## Source notes` holds `- none` alone, or items that each start with the `S-` or `RC-` id of the
row they describe. A note in the reviewed artifact outside every case in scope, such as its header,
has no row to start with: it is reported in the intake message ([intake.md](intake.md)) and not
recorded here. `## Done well` is free text and is not parsed.

### The Recheck

Written at Step 8, before the gate runs. For the example, with F-1, F-2 and F-6 approved:

```markdown
## Recheck

- **Checked:** 2026-12-04 09:20
- **Choice:** continue
- S-1: unchanged
- S-2: unchanged
- S-3: not-rechecked, an agreement cannot be read again
- S-4: unchanged
- RC-2: changed, updated:2026-12-03T16:40Z hash:9d41c07e2b55; step 3 was reworded, and the text F-1 and F-6 rely on stands
```

- `Checked` starts with a date, `YYYY-MM-DD`, no earlier than the review's Date.
- One list item per row re-checked: `<id>: <state>`, then optionally a comma and free detail, the
  state a `recheck_states` key, no id twice. Every source row has an item, and so does every case
  row an approved finding cites in `Case`, `Quote` or `Location`; other case rows may have one.
- The state fits the row. A `ticket`, `page` or `file` source read `full`, `partial` or
  `title-only` takes `unchanged`, `changed` or `read-failed`, and a case read `full`, `partial` or
  `unchanged` takes those or `removed`. Every other row takes `not-rechecked`: a paste, an
  agreement, a source or case never read.
- `Choice` is a `recheck_choices` key: the person's answer when an approved finding cites a row
  checked `changed`, `read-failed` or `removed`.

<!-- vocabulary: recheck_states -->
| Key | Meaning |
|---|---|
| `unchanged` | The marker is the one read (for a case, its stamp and its hash), and every quote from it was found again |
| `changed` | The marker moved; the detail says to what |
| `read-failed` | A row read during the review whose fresh read failed or could not be attempted; it may have changed |
| `removed` | A case read during the review that its tool or file no longer holds, while the fresh read itself worked; the detail says what the read found. Never a source: one that cannot be found is `read-failed` |
| `not-rechecked` | No later version to compare: a paste, an agreement, a row never read |

<!-- vocabulary: recheck_choices -->
| Key | Meaning |
|---|---|
| `continue` | Export, marking each finding that cites a changed, removed or unreadable row |
| `review-again` | Do not export; review those rows again first |

### Ids

<!-- vocabulary: id_prefixes -->
| Key | Prefix | Names |
|---|---|---|
| `finding` | `F-` | A finding the review wrote |
| `person` | `P-` | A finding the person added |
| `source` | `S-` | A row of the requirement register |
| `case` | `RC-` | A row of the case register |
| `condition` | `BC-` | A condition of the baseline |
| `discard` | `D-` | A baseline condition the verification rejected |

An id is its prefix and a number from 1, written without leading zeros. Ids are local to the
report; a case's own id in its tool stays in the register's `Case` cell, and a requirement's own id
(`AC-3`, `C-01`, `TC-07`) stays text inside a cell. The review never mints a `TC-` or `C-` id:
test-planner gives `TC-` to a test case and `C-` to a test condition, and a baseline condition is a
`BC-`.
