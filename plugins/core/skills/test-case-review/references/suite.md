# Suite — duplicates, contradictions, chains, placement, parked cases and re-review

Read this at Step 4, for the suite pass after the per-case pass. On a re-review, read Re-review at
Step 1 for what to ask about the earlier review (intake item 5), and again at Step 4, after the
reader is launched, to build the status table. Each check here is a decision rule with one example;
its finding's fields are those of [report-format.md](report-format.md), its severity that of
[criteria.md](criteria.md). plan-critic asks the contradiction and chain questions of the kit's own
test documents
([Dimension 6](../../plan-critic/references/review-dimensions.md#dimension-6--verification-coverage),
case quality); here they apply at their normal strength, to cases others wrote.

## Duplicates and merges (duplicate)

- **Shortlist by titles, confirm by bodies.** List the ids and titles of the cases in the same suite
  and in the suites the declared structure names as related, and read in full only the pairs whose
  titles, preconditions or steps look alike. Same titles alone find almost nothing: in one industrial
  suite, matching by name missed nearly every duplicate that matching steps and names together found.
  With no titles (a file or a tool that gives none), shortlist by what the cases cover: the
  condition each one matches and its preconditions.
- **State the scan surface** in the header's `Duplicate scan`: how many titles were listed, how many
  pairs were compared body to body, and the recall limit (a pair whose titles differ can be missed).
  The checker prints it in the `duplicates:` line beside the counts, and a suite outside the scan
  adds no Not checked item for that reason: an item only when a suite inside Scope was not scanned.
  List about 100 titles before asking the person whether to go on (a starting value, not
  calibrated); compare all pairs only in a small inventory, about 30 cases (a starting value), or in
  a clean-up run the person asked for.
- **A duplicate shares role, preconditions and checks.** Cases that differ in role, preconditions or
  the place they observe overlap and are not duplicates: propose a shared setup, or nothing. The
  same steps under a librarian and under a member are two cases.
- **Two shapes are no duplicate:** a case marked `smoke`, whose assertions are shallow on purpose,
  and a contract pinned on both sides, where each case names its counterpart
  ([Cases that legitimately appear twice](../../test-planner/references/level-assignment.md#cases-that-legitimately-appear-twice)).
  Anything else at two levels is a duplicate.
- **A merge is a check-level diff, and a deletion is a separate decision.** The finding's `Table`
  shows every check of the case to be absorbed: present in the surviving case (where), or proposed as
  an addition to it, with where it came from. Deleting the absorbed case is decided after the moved
  checks are confirmed in the survivor, never in the same breath: near-duplicates often carry a
  check of their own, and a coarse clean-up loses fault detection silently.
- **Across suites, a link.** A duplicate in another team's suite becomes a proposed link to it, not a
  merge.
- **Seen from titles alone** (structure-only, or a pair not yet read), a duplicate is a candidate: a
  `question` to compare the bodies, with no `Table`.

Example: RC-5 and RC-4 share role, preconditions and steps; RC-5's one check of its own, the
confirmation message, is proposed as an addition to RC-4, and RC-5's deletion waits for its own
decision (F-7 in the example report).

## Contradictions (contradiction)

- **A contradiction is the same role, state and input with opposite expected results**, both quoted.
  Check the vocabulary first: "Pending" in one case and "Awaiting approval" in another may be one
  state with two names, a wording question, not a contradiction.
- **Where a requirement settles the point**, the case that disagrees with it has an
  `expected-result` finding (or `currency`, for an outdated name), quoting the case and the
  requirement.
- **Where none settles it**, it is an `issue` to whoever decides, usually the requirement owner, with
  both quotes. The reviewer never picks a winner: the other copy lives on, decided by someone without
  the authority.

## Precondition chains (chain)

- **Classify each starting state:** built by setup data or a script; produced by a named case; or
  produced by nothing in scope.
- **Check a chain pair by pair:** the named case exists, and its final expected state matches the
  dependent case's precondition, both quoted. A mismatch is `major`: a tester following the chain
  starts from the wrong state.
- **A precondition nothing produces** is a finding anchored `unmatched` (the dependent case's quote,
  and what was searched), or a `question` when the setup may live outside the inventory.
- **A chain of three or more cases in one run set** (a starting value) gets a note and a setup-data
  proposal. Real dependent tests mostly show up with two or fewer tests, and about half of those
  reported were only "fixed" by a comment that documents the dependence, which leaves it in place;
  rebuilding the starting state is the usual advice over a declared order.

Example: RC-12's precondition is "hold in state Ready", but RC-11, the case it names as the
producer, ends in "Requested": a `chain` finding quoting both.

## Placement (placement)

Placement is judged only against a structure the project declares: the critical-journeys register's
Components and Suites table, or a note the person gives, recorded as the header's `Structure`. With
`Structure: none` there is nothing to judge against: no placement finding, and nothing is added to
Not checked. No default taxonomy, no order inside a suite and no minimum suite size ships with this
skill: the only property of a suite structure with evidence behind it is that it follows the
structure of the tested functionality, and one team's taxonomy would turn every other adopter red.

- A misplaced case is `minor`, unless it causes a duplicate or a case that never runs.
- A proposal that needs a new top-level suite is a `question` to the structure's owner, who approves
  new suites.
- A new case a coverage finding proposes goes into the suite the declared structure names, spelled
  exactly.

## Parked cases (parking)

Three parked buckets sit outside the run sets and outside the coverage numerator: `not-built`,
`wrong-level` and `out-of-scope` (the case register's Status, [intake.md](intake.md)). The skill
moves nothing: putting a case into a bucket, or bringing one back, is a proposal the person applies.

- **Each parked case says why, what it waits on, and a revival trigger written as an observable
  event:** "ticket LIB-230 is done", "the contract suite exists", never "later". The Parked table
  records them.

<!-- vocabulary: trigger_states -->
| Key | Meaning |
|---|---|
| `stated` | The case names an observable trigger that has not fired yet |
| `none` | The case names no trigger: a `parking` finding proposes one |
| `fired` | The trigger has happened and the case is still parked: a `parking` finding proposes bringing it back |

- **Parked cases never count as coverage.** A condition covered only by parked cases is not covered,
  annotated `parked:` ([coverage.md](coverage.md)).
- **An active case that cannot pass** because its behaviour is not built, or that is permanently
  skipped, inflates the counts: propose parking it, with a trigger. A skip is not a pass.
- **No default cap** on how many cases may be parked or for how long: such numbers are one team's
  facts. Parked analysis rots: a large share of disabled tests are never brought back, which is why
  the trigger is required.

Example: a `not-built` case with no trigger is a `parking` finding anchored `unmatched` (its parked
note quoted, and the case searched for a trigger); the proposal is a trigger such as "the
implementing ticket is done".

## Re-review

A re-review gives every finding the earlier review exported a state against the current cases, so
a fixed point is not raised again, an unfixed one is carried once, and the loop can close.

- **The status table is built at Step 4, after the launch.** Step 1 only locates the earlier report,
  by its path, or the comment posted from it, by reference (a comment in a tool has no path), and
  confirms that it exists: it reads no finding, register or proposal before the reader is
  launched, because a proposal the authors applied word for word is now the case's own text. At
  Step 4, read it and give each finding the earlier review exported a state against the cases as
  you read them, the way a static-analysis exchange format marks a result against its baseline (new,
  unchanged, updated, absent). The table is the Earlier findings section, which sits before the new
  findings:

<!-- vocabulary: earlier_states -->
| Key | When |
|---|---|
| `fixed` | The case now does what the finding asked: quote the new text |
| `partly-fixed` | Part of it is done: say what remains |
| `not-fixed` | The case still reads as it did |
| `no-longer-applicable` | The finding's ground is gone: the case was deleted or parked, the requirement was withdrawn, or the question was answered (name the source place); say which |

- **Carry what is not fixed; never raise what is.** A `fixed` or `no-longer-applicable` finding is
  never raised again. A `not-fixed` or `partly-fixed` one is carried, once, into this report as a
  new finding: its id continues the numbering above every earlier id, its `Earlier` field names the
  earlier id, and it is judged again on the current case, so its severity, anchor and quotes are
  this report's own. Every Earlier findings row in state `not-fixed` or `partly-fixed` is named by
  exactly one current finding's `Earlier`, and a `fixed` or `no-longer-applicable` row by none; the
  checker holds both. A coverage gap that is still open is carried the same way, so every partial
  or `not-covered` row of the matrix still names a finding of this report. A gap whose question
  the owner answered as deliberate is `no-longer-applicable` and is not carried: its row is
  annotated `accepted:`, citing that finding id, and names a new question whether the acceptance
  still holds, `minor` off every critical step and `major` on a touched one, where it carries the
  step ([coverage.md](coverage.md), The matrix). The verdict has no rule of its own for a carried
  finding: it counts like any other, so an unfixed blocker the person approves keeps the verdict
  at `needs-rework`. One the person declines does not, and the
  `earlier:` line, quoted at Steps 7 and 9, still counts its row as not fixed. A finding the person
  declined in the earlier review was never exported and is not a row; a gap it named that is still
  open is a new finding of this report, because the matrix row needs one.
- **An open coverage finding that this baseline does not derive again.** A fresh baseline cuts its
  conditions differently, so an earlier gap can have no condition of this baseline to anchor on
  while no case covers it and its source still stands: it is not `fixed`, its ground has not gone,
  and a coverage finding anchors on a condition only. Relaunch the reader for that requirement id
  alone, as for an id left without a condition ([coverage.md](coverage.md), Verifying the
  conditions), told nothing about the earlier report. If it still derives none, add the earlier
  condition to the condition table as a `BC-` row, taken from the earlier report's row or from the
  posted comment's condition and its requirement's words, and verified against its source quote like
  any reader condition; say in `Reader` that one condition was carried from the earlier review, so
  the baseline is not independent for it; match it like any other, and carry the finding on that
  row. The row is `no-longer-applicable` only when the quote no longer stands in its source, or
  when the owner answered its question as deliberate, the route above.
- **Scope by markers.** Read every case in scope again, because its hash needs its body. Review again
  only the cases whose stamp or hash changed, their chain and duplicate neighbours, and the cases
  covering a condition whose source changed (a `file:` source's recorded marker is compared with
  both forms of the current file, as [The hash](checker.md#the-hash) says); a case whose stamp
  stands while its hash moved is reviewed again, because a shared step expanded into the body can
  change a case without touching its stamp, and so is a case whose Notes name shared text that is a
  source row whose marker moved ([intake.md](intake.md), The case register). Shared text inside the
  reviewed file is compared by its named section's marker, the section cut again as a case is and
  piped to `--hash -`, so an edit elsewhere in the file sends none of the cases that use it back;
  a section that can no longer be found counts as moved. The rest are `unchanged`: read and hashed,
  not reviewed again.
- **A fresh blind baseline, every iteration.** The earlier report and the comments posted from it
  are forbidden input to the reader, who is told nothing about a report on disk: say in `Reader`
  that one was reachable, and prefer a fresh session started outside the project to a sub-agent
  that can open project files. Pass the ids the earlier report uses to the leak check in its
  `earlier-ids.txt` ([coverage.md](coverage.md), The leak check).
- **When the earlier report is gone** (the spec folder was cleaned up after the work shipped),
  rebuild the table from the comment posted from it, which carries each finding's id, severity and
  short title ([gate.md](gate.md), The copy-ready text), and name that comment in `Earlier review`.
  When neither can be found, say so in a source note and run it as a first review.
- **Reading the earlier findings before the cases is mostly harmless** to the reviewer: in a study of
  code review, earlier comments primed reviewers only for an uncommon kind of bug.

Example: iteration 2 opens with F-1 and F-2 fixed (the new text quoted), F-3 partly fixed (the
copy record is checked now, the item page still is not) and F-4 no longer applicable
(partial renewal moved to the next release, and RC-7 is parked). New findings are numbered
above every earlier id (the example report raises every id by 8, so they start at F-9), and the
partly fixed F-3 comes back as F-11, with `Earlier: F-3`.
