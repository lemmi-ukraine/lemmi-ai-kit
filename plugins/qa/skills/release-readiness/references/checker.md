# Checker — the contract of scripts/check_release_readiness.py

Read Invocation, Exit codes, What it prints, The outcome and The export file at Steps 7 and 9, when
you run the checker and quote its lines; the other sections are the implementer's contract.

Contents:

- Invocation: the commands and their options
- Reading the file
- What looks like a follow-up entry
- Structure checks
- Gate checks
- Exit codes, and the conditions under which the checker cannot measure
- What it prints
- The outcome
- Waivers: which ones count
- The derived lines
- The not-checked list
- The export file
- The vocabulary file
- Fired at planted reports first
- The link test

`scripts/check_release_readiness.py` uses only the Python standard library. It reads the
vocabularies from `scripts/vocabulary.json` beside it, or from a team's copy (Invocation), reads the
report, and never writes to the report. It runs no tool and no git command: the agent runs the
commands the skill prints and records what they returned as rows, and the checker judges the rows.
The grammar it checks is [report-format.md](report-format.md); where that grammar leaves a reading
open, this file fixes it. It shares no code with requirements-review's or test-case-review's checker
and follows test-case-review's contract (reading the file, exit-code precedence, planted reports
first) where this file does not say otherwise. It has no probe, no baseline, no leak check, no
re-review and no hash: a `file:` source's marker comes from requirements-review's `--hash`
([report-format.md](report-format.md), The Sources table).

## Invocation

Run it from the project root, with every path relative to it, so that no folder of the machine,
such as a home folder that names a person, reaches the export:

```text
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_release_readiness.py" --mode structure "<report>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_release_readiness.py" --mode gate --export "<export file>" "<report>"
```

- `--mode` is required. `--export` is required in gate mode, refused in structure mode, and may not
  name the report itself.
- `--vocabulary <path>` names a vocabulary file in place of the header's and the shipped one; the
  tests use it to plant broken vocabularies.
- The vocabulary is chosen as test-case-review's checker chooses it
  ([Invocation](../../test-case-review/references/checker.md#invocation), Which vocabulary), with
  the header field read from `## Release`: `--vocabulary`, else the header's `Vocabulary` when it
  is a one-line relative path, else the file beside the script. A `Vocabulary` value of another
  shape is an R2 problem, and the file beside the script is read.
- **Structure mode** (Step 7, and on resume) checks the grammar and every structure check below,
  with empty follow-up decisions and a pending decision block allowed. It prints the derived lines
  and a provisional outcome.
- **Gate mode** (Step 9) adds the gate checks. On exit 0 it writes the export file; on exit 1 or 2
  it writes nothing.

## Reading the file

The report is read as test-case-review's checker reads its report
([Reading the file](../../test-case-review/references/checker.md#reading-the-file), rules 1 to 8:
encoding and line ends, fences, comments, headings, sections, fields and list items, tables,
strays), with these readings in place of its section names:

- The sections read are those in the table under Sections in [report-format.md](report-format.md);
  any other section, and the text before the first level-2 heading, is ignored.
- **Field sections:** `## Release`, `## Outcome` and `## Decision` hold fields only. `## Recheck`
  holds the fields `Checked`, `Candidate` and `Choice` and list items; any other field line there
  is an item whose text is `<Name>: <value>`.
- **Item sections:** `## Source notes`, `## Safety net`, `## Signals`, `## Not checked` and
  `## Corrections` hold list items only; a field line there is an item whose text is
  `<Name>: <value>`.
- **Table sections:** `## Criteria`, `## Changes`, `## Areas`, `## Ranges`, `## Items`, `## Runs`,
  `## Sources` and `## Waivers` hold one table and nothing else, or a single item Sections in
  report-format.md allows the section in its place; any other non-blank line is a stray, one
  problem under that section's check.
- **`## Follow-up`:** the text before its first entry heading is ignored, and an entry is read as
  test-case-review reads a finding: its fields, their continuation lines and its strays.
- A delimiter row's cells are trimmed before they are read, so `| --- |`, the form the report's
  tables use because the host's Markdown lint accepts it, and `|---|` read the same.
- A table row that holds `<!--` is a problem under its section's check, whatever its cells read:
  the checker drops a comment up to the next `-->`, while a reader still sees that text, in a code
  span or in a cell, so the two would read different cells. A comment on a line of its own is
  read as rule 3 says.
- A cell is trimmed. A value made of entries is split at every separator, each entry trimmed, and an
  empty entry is a problem: `;` in Evidence, an area's Changes, Covers and Subject; `,` in Item,
  Waiver, Missing and `Changed since cut-off`; ` + ` between roles.
- Roles (in a Waiver rule, an Approver and the Decision's Role) are compared with case ignored and
  every run of whitespace read as one space. The Outcome is compared with the derived outcome after
  every run of whitespace, in both, becomes one space.
- A date is `YYYY-MM-DD`, a real calendar date.

## What looks like a follow-up entry

- Inside `## Follow-up`, every heading of level 3 or deeper is an entry heading. One that is not
  level 3, or does not parse, is cannot-measure condition C6. A heading parses when its text, split
  on `|` and trimmed, has exactly four parts, the first is an `FU-` id (a number from 1 without
  leading zeros) and the fourth is not empty. An unknown bucket or priority, or an id used twice,
  parses and is a structure problem (R16).
- Outside `## Follow-up`, a heading of any level whose text begins with `FU-` and a digit is a
  misplaced entry: C6 again.

An entry is its heading and the lines up to the next heading.

## Structure checks

Each failed check is one problem, printed with the line where its field, item, row or heading
starts. Where report-format.md states a rule, the check holds that rule, and the list below names
which check owns which part.

- **R1. Sections.** Each required section in the table under Sections is present. `## Recheck` is
  required only by G3.
- **R2. The Release header.** Each field of The Release header is present once with a valid value,
  `Criteria declared` (C13) and `Vocabulary` excepted; the section holds no stray and no list item.
  `Standard`, `Profile` and `Journeys` name `S-` rows of the Use their row requires. `Profile` reads
  `none` only while no Sources row's Use is `profile`, because a profile given at intake is a
  `profile` row. `Changed since cut-off` names Criteria rows. `Candidate` is not `none`, in any
  letter case, because a run whose Build is `none` would then read as bound to it. A `- **Name:**`
  line with an unknown name is a problem here, in the Outcome, the Decision and an entry; in the
  Recheck it is an item (Reading the file), which R20 judges.
- **R3. The Outcome.** The field `Outcome` once and nothing else; when it is not empty, its value
  equals the derived outcome (The outcome).
- **R4. The Criteria table.** As The Criteria table says: its header, its cells, a Waiver cell only
  on a row whose State allows one and naming only waivers that cover that row, at least one row,
  and `- standard not read` only while the Standard row is not read `full`.
- **R5. The Changes table.** As The Changes table says, its cells and its rules across cells: the
  Change's repository a Ranges row, the Link against the Items table, the Late against the
  repository's Cut-off, the Missing keys against the runs cited, `exception-confirmed` against the
  Verdict and the touched areas, and a `reverted` row's pair. `exception-confirmed` needs the
  Verdict `verified`, or `reverted` for a late pair that reverts itself, so that the standard's
  exception class decides the pair and not the freeze alone. `- none` stands only while every
  Ranges row's Changes is `0`, and `- not obtained` only while a Ranges row's Base or Head is
  `unknown` and every Ranges row whose Changes is a number reads `0`, since a range that could not
  be resolved lists no change and a resolved one lists its own (C8). `flaky` in Missing needs a
  cited run that reads `all, flaky <n>` with `<n>` at least 1. Or, when the run that holds the
  first failure shows final statuses only, it needs that cited `final-only` run with a failed or
  errored count above 0 and another cited run on the same Build with a passed count above 0: the
  rerun its tool stored as another run. The checker reads counts, not which case passed. A
  `final-only` run is never rewritten `all` to pass this, because it would then drop out of the
  not-checked item `attempts not visible`, which is true of it.
- **R6. The Areas table.** As The Areas table says, including that every Changes row is named in the
  Changes of a `touched` area, that no row is of Kind `step` while Journeys is `none-registered`,
  and that no `suggested` row is declared `yes`: an area the summary declares that no change
  touches or reaches is a `not-found` row ([membership-impact.md](membership-impact.md)). `- none`
  stands only while the Changes section holds `- none`, and `- not obtained` only while a Ranges
  row's Base or Head is `unknown`.
- **R7. The Ranges table.** As The Ranges table says, at least one row. `unknown` and `none` are
  read in any letter case in Base, Head and Cut-off, each meaning unknown. A Cut-off that starts
  with a date in a common form is a problem, because a date cannot be compared with a revision: a
  tag that reads as one is recorded by its revision. The forms are year first (`2026-12-03`,
  `2026/12/03`, `2026.12.03`), year last (`03.12.2026`, `12/03/2026`), the short form with
  slashes (`12/03/26`), eight digits (`20261203`) and a month's name (`Dec-3-2026`,
  `3 December 2026`). Laid out as a full date (year first or year last with `-` or `/`, or the
  short form with slashes) with two digits in each of its month and day fields, a value is a date
  whatever its numbers, so `2026-13-45` and `13/45/26` are refused. In any other numeric layout
  the numbers must read as a month and a day, so a version such as `2026.12.0` and a tag such as
  `2026-49-1` are no date. Eight digits must also start with a year from 2000 to 2099, so a build
  number such as `48210915` is no date, and eight digits followed by a hex letter are a commit id. A
  month's name makes a date whatever its day.
- **R8. The Items section.** As The Items section says: the table, or `- not obtained` only while no
  `items` source is read `full`, `short` or `beyond-retention`.
- **R9. The Runs table.** As The Runs table and Reads and counts say: the Binding against the Build
  and the Candidate, the Read against the Count, the Results adding up to the received count, the
  Skips adding up to the skipped count with the in-area count at most the no-reason count, the
  Attempts form (`all, flaky <n>`, `final-only` or `totals-only`) with its flaky count at most the
  failed and errored counts together. `unknown` and `none` in Environment are read in any letter
  case, each meaning that the run recorded no environment, which R21 refuses. `attested` and
  `recorded` need the Build to be the Candidate. With that Build, any other Binding is a problem
  except `none`: a run whose own record contradicts its build (results stamped before the
  candidate's build existed, a working tree that differs from the candidate's revision) is bound
  `none`, and its Notes name the contradiction. A pull read `full` receives every record it
  declares; one whose tool declares no total may be read `full`, its Count `<received> of none`,
  only when its pages reached their end or the person confirmed the export whole, and its Notes say
  which, so an empty Notes is a problem.
- **R10. The Sources table.** As The Sources table and Reads and counts say, including the counts of
  each Use and which rows may record no version; a `hash:` marker is 12 lowercase hex characters. A
  pull read `full` with the Count `<received> of none` needs its Notes, as in R9. A pull whose
  Control is `returned` and whose received count is 0 is a problem: `returned` means the known item
  is among the records received, so a pull that received none cannot have returned it. A `query:`
  reference is read as a pull whatever its Use: a query returns records, so its Count and Control
  are required, and a zero it counts needs its control to count.
- **R11. Source notes.** The item `- none` alone, or items that each start with an `S-` or `RUN-` id
  of the report; no stray.
- **R12. The Waivers table.** The forms of its cells only. An empty `Candidate`, `Reason`,
  `Condition`, `Approver`, `Record`, `Date` or `Expiry` is no problem: it makes the waiver
  incomplete, and whether a waiver counts is derived (Waivers: which ones count), never a problem in
  the report. In those seven cells `none`, `-` and `n/a`, in any letter case, read as empty, since
  a placeholder completes nothing. `Id`, `Covers`, `Same person` and `Relies on net` are required.
  A `Covers` whose first entry is not the `EC-` id of a Criteria row, or that names a `CH-` or
  `AR-` id its criterion's Evidence does not cite, is a form problem, and that waiver is not valid.
  So is a `Record` that is neither a reference, `<kind>:<value>` as the Sources table writes one
  (`ticket:REL-412, comment of 2026-12-03`), nor a no-test label, `S-<n>, label on <key>`; a
  label's `S-` id is a Sources row, and its Covers names a `CH-` id, because a label waives a
  change's row and never a whole criterion.
- **R13. The Safety net.** Exactly one item per `safety_elements` key, each with a `safety_states`
  key and a detail; no other line.
- **R14. The Signals.** Exactly one item per `signals` key, each with a `signal_states` key and the
  detail its state requires; no other line.
- **R15. Not checked and Corrections.** List items only, at least one, with `none` only alone.
- **R16. Follow-up headings.** A unique id, a `buckets` key and a `priorities` key; the bucket
  `before-release` exactly when the priority is `blocker`.
- **R17. Follow-up fields.** Known names, each at most once and in order, present or absent as the
  field table in report-format.md says (`Debt` only in a `later` entry), not empty where required.
  A stray inside an entry is a problem.
- **R18. Follow-up values.** Each value valid as Follow-up entries says: the Subject's entries name
  rows, Items rows or the three words; the Debt, the Destination and the Decision their forms.
- **R19. The Decision.** Every field of The Decision present as a line, once, and nothing else; the
  Decision empty or a `release_decisions` key; `Record` and a valid `Date` when the Decision is set;
  `Candidate` and `Standard version`, whenever set, equal to the header's Candidate and to the
  Version read of the header's Standard row.
- **R20. The Recheck,** when present: `Checked` a date no earlier than the report's Date;
  `Candidate` a `recheck_states` key other than `not-rechecked`; `Choice`, when present, a
  `recheck_choices` key; each item naming an existing `S-` or `RUN-` id, no id twice, with a state
  that fits its row (The Recheck). In an item, the state is the text after the colon up to the
  first comma, trimmed. A row whose Read is not a key is R9's or R10's problem, and its state is
  not judged.
- **R21. Admissible evidence.** Each criterion `met`, trigger `not-fired`, change `verified` and area
  `exercised` rests only on admissible evidence, as The Evidence cell says. A run cited behind
  `met`, `not-fired`, `verified` or `exercised` holds at least one passed result, since a run that
  passed nothing (every result skipped, an empty run, statuses that map onto none) shows nothing
  that holds. Behind `verified` or `exercised` its Attempts is not `totals-only` either, since
  totals cannot show which case reached which change or area; a criterion that reads the run as a
  whole may cite it. `range` supports a `met` or `not-fired` row only while no Changes row is
  `after-cut-off`, whether the standard writes the freeze as a criterion or a trigger: a late
  change outside the exception class fails the freeze, and one inside it that is not yet
  confirmed leaves it `unknown`, `input-not-provided`, the confirmation being the input. A
  criterion `not-met` or a trigger `fired` is a problem unless at least one of its citations could
  show a failure on the candidate: a run bound `attested` or `recorded`, a pull, a gap row whose
  verdict is not `unknown`, `net` with an element `not-met`, `range` with a Changes row
  `after-cut-off`, or, when the row cites no run, a document read `full`. Another build's run, a
  document beside a run or a row that passes never shows that the candidate fails, and an unknown
  never does either, a run or pull read `could-not-read`, `not-opened` or `beyond-retention` among
  them, since it received nothing: a row that rests only on unknowns is written `unknown`, so it
  makes the outcome `not-assessed`, never `no-go`. A short pull that already shows an open
  blocking defect does show one. One problem per row, naming every citation that is not
  admissible and why
  (`RUN-4: bound source-only`, `RUN-1: no passed result`, `RUN-1: attempts totals-only`,
  `CH-3: partial`, `net: flag not-met`, `range: CH-6 after-cut-off`), and the row that cites no
  run where it must; for a failure, every citation and why it cannot show one
  (`RUN-4: bound source-only; S-3: not a pull`, `S-3: read partial`, `S-6: read could-not-read`,
  `CH-1: verified`, `CH-5: unknown`, `net: in place`, `net: flag unknown`).
- **R22. A reason names its evidence.** Each `unknown` row, in the Criteria, Changes and Areas
  tables, cites what its Reason requires, as The Evidence cell says.
- **R23. Reconciliation.** As Follow-up entries says, over the deciding subjects of The outcome:
  one problem per deciding subject in no `before-release` entry or in more than one, naming it; one
  per `before-release` entry whose Subject holds no deciding subject or more than one; and one per
  waiver that waives a row and is in the Subject of no `after-release` entry.

A value whose key is not valid fails its own check once and is then read conservatively by every
other: a Criteria row whose Kind is not a key counts as an unknown criterion, so the criteria and
trigger counts add up to the row count, and one whose State is not a key for its Kind counts as
`unknown`; a change or area row whose Verdict is not a key counts as `unknown`; a run or source
whose Read or Binding is not a key is not admissible; a waiver row whose cells cannot be read is not
valid. A key a team adds is read the same way where a rule names the keys: a Criteria row whose
Kind is neither `criterion` nor `trigger` counts as an unknown criterion, a criterion or trigger
State other than the three the rules name counts as `unknown`, so only `met` and `not-fired`
pass, and a Waiver rule key other than `not-waivable` reads `undefined`, since it names no role.

## Gate checks

Every structure check, plus:

- **G1.** Every follow-up entry has a decision; the problem lists every undecided id, in report
  order: `Follow-up: undecided: FU-6`.
- **G2.** The Decision's `Role`, `Candidate` and `Standard version` are set.
- **G3.** `## Recheck` is present, `Checked` and `Candidate` are set, and every Sources row and every
  Runs row has exactly one item. A row has its item when an item names it, whatever its state: a
  state that is not a key is R20's problem alone.
- **G4.** Neither the `Candidate` nor any item is `changed`. The problem names each and reads "read
  it again, update the report, and write the Recheck again": nothing is exported over a re-cut
  candidate, a moved standard, a pull whose total or held records moved, or a run whose recorded
  cells changed or that gained attempts.
- **G5.** When the `Candidate` or an item is `read-failed`, `Choice` is set. `assess-again` is a
  problem whenever it is set: the person chose to read those rows again before export.
- **G6.** The `Outcome` is set; R3 holds its value.

## Exit codes

| Exit | Meaning |
| --- | --- |
| 0 | Clean. Structure mode: every structure check holds. Gate mode: every check holds and the export file is written; with no entry approved it prints `export: nothing to export`. A report that declares 0 entries and holds 0 is complete |
| 1 | Problems, each printed on its own line |
| 2 | Cannot measure: the checker cannot tell whether the report is good, and that is never a pass |

Exit 2 takes precedence over exit 1. Its conditions:

- **C1.** The invocation is wrong: no report path, no mode or an unknown one, `--export` missing in
  gate mode or given in structure mode, `--export` naming the report itself, an unknown option, or
  an option that takes a value given twice, whose last value would otherwise win silently.
- **C2.** The report cannot be read: it is missing, is not a file, or is not UTF-8.
- **C3.** The vocabulary file is broken (The vocabulary file lists how). Stop, quote the line to the
  person, and edit nothing outside the spec folder: a broken vocabulary is never fixed by editing
  the installed plugin, and a team's copy is fixed by its owner. The exception is a file the
  Release header names that does not exist: ask the person for the right path, correct
  `Vocabulary`, and run again.
- **C4.** `## Release` is missing, or `Follow-ups declared` is missing or not a whole number.
- **C5.** The declared count differs from the number of entries parsed.
- **C6.** A heading looks like a follow-up entry and does not parse, or is misplaced.
- **C7.** A section in the table under Sections in report-format.md appears more than once.
- **C8.** For a Ranges row whose `Changes` is a number, the Changes rows whose Change names its
  repository differ in number from it. Judged only while both tables can be read, `- none` and
  `- not obtained` reading as no row; a Change naming no Ranges repository is R5's problem.
- **C9.** The Items table's rows differ in number from the received count of the Sources row whose
  Use is `items`. Judged only while the Items section holds a table and that row's Count is valid.
- **C10.** In gate mode, an approved entry reaches no group of the export. It is the checker's own
  invariant, checked only when the export would be written, so a Destination that is not valid is
  an R18 problem, never C10. Stop, quote the line, edit nothing outside the spec folder.
- **C11.** In gate mode, the export file cannot be written: its folder is missing, the path is a
  folder, or the write is refused. Stop, quote the line, edit nothing outside the spec folder.
- **C12.** The Waivers rows other than no-test labels differ in number from the received count of
  the Sources row whose Use is `waivers`, the waiver store's pull; a label is read from another
  source, and its Record reads `S-<n>, label on <key>`. Judged only while that row's Count is
  valid and the Waivers section holds a table or `- none`, which reads as no row.
- **C13.** `Criteria declared` is there and is not a whole number, or differs from the number of
  Criteria rows; it is held to the rows only while the Criteria section holds a table. Count again
  in the standard, never in the table, and mend the one that is wrong.

C5, C8, C9, C12 and C13 are the declared-against-parsed checks: an entry, a change, an item, a
waiver or a criterion deleted or added by hand would change every count and outcome derived from
them, so the file cannot pass (exit 2), and no count it prints may be quoted.

## What it prints

To standard output, in this order:

```text
mode: <structure or gate>
candidate: <the candidate line>
standard: <the standard line>
outcome (provisional): <key> (<detail>)
criteria: <the criteria line>
unknown: <reason> <n> (<ids>): <action>
unknown: state not read <n> (<ids>): <action>
waivers: <the waivers line>
waiver not valid: <id> (<criterion>): <fault> (<detail>); <fault>
not waived: <criterion>: unknown for <reason>, so only a waiver of the whole criterion waives it
not waived: <criterion>: cites <entries>, so only a waiver of the whole criterion waives it
not waived: <criterion>: <ids> in the scope of no valid waiver
not waived: <criterion>: no gap row for its scoped waivers to cover
waiver not named: <id> (<criterion>)
changes: <the changes line>
late changes: <the late line>
membership: <the membership line>
areas: <the areas line>
impact: <the impact line>
journeys: <the journeys line>
runs: <the runs line>
results on the candidate: <the results line>
skips on the candidate: <the skips line>
flaky on the candidate: <the flaky line>
safety net: <the safety-net line>
signals (report-only, never move the outcome): <the signals line>
signal: <key>: <detail>
gaps no criterion cites (report-only, never move the outcome): <the uncited gaps line>
follow-up: <the follow-up line>
declined: <id>; <subject> still decides
decision: <the decision line>
not checked: <item>
problems: <n>
problem: line <n>: <id or section>: <what is wrong>
export: <path>
```

For the example report in structure mode, that is:

```text
mode: structure
candidate: B-311, release 4.12.0
standard: S-1 rev:7 applies; the profile pins rev:6: divergence; revisit 2027-03-01; changed since the cut-off: EC-5, for the person's ruling
outcome (provisional): no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)
criteria: 8 rows; criteria 6: met 2, not met 3, unknown 1; triggers 2: fired 0, not fired 2, unknown 0
unknown: pull-short 1 (CH-5): pull again to the declared end, or ask for an export
unknown: parameter-undefined 1 (EC-3): define the parameter in the profile, or in the standard for a role the standard owns
unknown: not-on-candidate 1 (AR-4): run again on the candidate, or record the build the run used
waivers: read 2; valid 1 (WV-1); not valid 1 (WV-2); waived rows 1 (EC-5 by WV-1)
waiver not valid: WV-2 (EC-2): incomplete (Condition, Record, Expiry); wrong-approver (QA lead)
changes: 6 (lending-api 6 in r118..r152); verified 2, partial 2, not verified 1, unknown 1, reverted 0
late changes: after the cut-off 0, exception confirmed 1 (CH-6), unknown 0
membership: matched 4, weak 1 (CH-5), without an item 1 (CH-4); items 6 of 6 (S-5): with a matched change 4, weak only 1 (LIB-105), without a change 1 (LIB-104)
areas: touched 3 (exercised 1, not exercised 1, unknown 1); reached 1 (exercised 1, not exercised 0, unknown 0); suggested 0; declared, not found 1
impact: declared and touched 1 (AR-1); touched, not declared 2 (AR-3, AR-4); declared, reached 0; declared, not found 1 (AR-2); declaration unknown 0
journeys: S-4; steps touched 0 (exercised 0, not exercised 0, unknown 0); steps reached 1 (exercised 1, not exercised 0, unknown 0)
runs: 5; bound to the candidate 4 (RUN-1, RUN-2, RUN-3, RUN-5); source-only 1 (RUN-4); inferred 0; none 0
results on the candidate: 669 of 729 (RUN-1, RUN-2, RUN-3, RUN-5 on B-311): passed 623, failed 1, errored 0, skipped 45, cancelled 0, not-run 0, unknown 0
skips on the candidate: all 45; no reason 9; no reason in the affected area 4
flaky on the candidate: 1 (RUN-2)
safety net: met 4, not met 1 (flag), unknown 0, not applicable 0
signals (report-only, never move the outcome): raised 1 (recurring-waiver), clear 3, not evaluated 1 (skip-share)
signal: recurring-waiver: EC-5 was waived for the previous release too (S-8); the profile sets N at 2, uncalibrated
gaps no criterion cites (report-only, never move the outcome): AR-3, AR-4
follow-up: before-release 3, after-release 2, later 1; undecided 6, approved 0, declined 0
decision: pending (release owner)
not checked: the notices team's own regression runs for the shared store: not reachable from this session; FU-1 asks for them
not checked: RUN-3 (run-5520): short, 180 of 240
not checked: RUN-3 (run-5520): attempts not visible
problems: 0
```

For the same report with the Recheck shown in report-format.md inserted before `## Decision`, FU-2
declined and every other entry approved, gate mode, run from the project root with the paths of
the example under The export file, prints the same lines but these:

```text
mode: gate
outcome: no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)
follow-up: before-release 3, after-release 2, later 1; undecided 0, approved 5, declined 1
declined: FU-2; EC-6 still decides
export: .specs/lending-releases/reviews/release-readiness-2026-12-04-export.json
```

`declined:` follows the `follow-up:` line, and `export:` is the last line, after `problems: 0`.

- Every count is derived from the parsed report, and the skill quotes the lines as printed and never
  recounts them.
- A bracketed list follows a count only where the format under The derived lines shows one, and
  only when that count is above zero. Ids and keys in a list are in report order, or vocabulary
  order for keys, and are joined by `, `.
- One `unknown:` line per reason that has rows, in vocabulary order, then one
  `unknown: state not read` line when a Criteria row counts as `unknown` while its State is not
  `unknown` (The derived lines); or, when there is neither, the single line `unknown: none`.
  One `waiver not valid:`, `not waived:` or `waiver not named:` line per case, and
  none when there is none. One `signal:` line per raised signal, in vocabulary order, then the
  `gaps no criterion cites` line once, `none` when it lists no row. One `declined:` line per
  declined entry: `declined: <id>` alone outside `before-release`.
- An item or a detail that wraps is printed on one line, its lines joined with one space.
- One `not checked:` line per item of The not-checked list, or the single line `not checked: none`.
- One `problem:` line per problem, after `problems:`, in line order, with line 0 where no line
  applies.
- Gate mode prints `outcome:` without "(provisional)", and only when the gate passes; on exit 1 or 2
  the line reads exactly `outcome: none (the gate did not pass)`. It also prints the last line
  structure mode omits: `export: <path>` on exit 0, `export: nothing to export` on exit 0 with no
  entry approved (the file is still written), or `export: not written` on exit 1 or 2.
- On exit 2, one `cannot measure: <condition>: <what was found>` line per condition comes first,
  then whatever else can still be printed: nothing more after C1, and only the `mode:` line (in gate
  mode also `export: not written`) after C2 or C3. A C3 line names where the vocabulary came from:
  `cannot measure: C3: the vocabulary from <origin>: <what was found>`.
- Standard error carries one line once the report and the vocabulary are read, the scan surface:
  `read: <report>, <n> lines; vocabulary: <file>, from <origin>`. The origin is `--vocabulary` or
  `the Release header`, with the file named by the path as given, or `the file beside the script`,
  with the file named `vocabulary.json` alone, because its full path names the machine's folders.
  A C3 line about a file that cannot be read as JSON or has no `vocabularies` object names that
  file by the path the checker opened, the shipped file's full path included; any other names the
  list it is about. The skill does not quote it.

## The outcome

The checker derives the outcome from the report and from nothing else: not from a follow-up
decision, not from a signal, not from the decision block. Structure mode prints it as provisional,
because the Recheck can still move a row; gate mode prints it only when the gate passes.

**Deciding subjects**, in this order:

1. `standard`, when the header's Standard row is not read `full`;
2. `membership`, when a Ranges row's Base or Head is `unknown`;
3. each Criteria row, in table order, that is not waived and whose State is `not-met` or `fired`:
   the blocking rows;
4. each Criteria row, in table order, that is not waived and whose State is `unknown`.

A row is waived as Waivers: which ones count says. The precedence, first match wins:

1. a subject `standard` or `membership`: `not-assessed`;
2. a blocking row: `no-go`;
3. an unknown row: `not-assessed`;
4. a waived row: `go-with-actions`;
5. otherwise: `go`.

So a known failure decides, except while the standard or the membership is not established: the
outcome is then `not-assessed`, and its detail still names the failure under `not met:`. An
unknown is never hidden inside `no-go`, since the detail lists both, and `go` needs every
criterion met and no trigger fired, with nothing waived.

<!-- vocabulary: outcomes -->
| Key | When | Printed detail |
| --- | --- | --- |
| `go` | No deciding subject, and no row waived | `(every criterion met, no trigger fired)` |
| `go-with-actions` | No deciding subject, and at least one row waived | `(waived: <waived>)` |
| `no-go` | No subject `standard` or `membership`, and at least one blocking row | `(<ids> decide[; unknown: <ids>][; waived: <waived>])` |
| `not-assessed` | A subject `standard` or `membership`; or no blocking row and at least one unknown row | From the header: `(<header parts>[; not met: <ids>][; unknown: <ids>][; waived: <waived>])`. From the criteria: `(<ids> unknown[; waived: <waived>])` |

- A part in square brackets is printed only when it has rows, inside the one pair of parentheses;
  `decide` reads `decides` after a single id.
- `<ids>` are the rows' ids in table order, joined by `, `: the blocking rows before `decide` and
  after `not met:`, the unknown rows before `unknown` and after `unknown:`.
- `<waived>` is each waived row as `<id> by <waiver ids joined by " and ">`, the rows joined by
  `, `: `EC-5 by WV-1`, `EC-5 by WV-1, EC-7 by WV-3 and WV-4`.
- `<header parts>` are `standard not read in full: <S-id>` and `membership not established:
  <repositories whose Base or Head is unknown, joined by ", ">`, joined by `; `.

The example's outcome reads `no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)`, and
its deciding subjects are EC-2, EC-3 and EC-6: the three `before-release` entries.

## Waivers: which ones count

The date of the computation is the Recheck's `Checked` date when that section is present with a
valid date, and otherwise the report's Date; when neither is a valid date, no expiry is judged.
Each Waivers row is judged against the criterion its Covers names, and is valid when it has none of
these faults:

<!-- vocabulary: waiver_faults -->
| Key | When | Printed detail |
| --- | --- | --- |
| `incomplete` | `Candidate`, `Reason`, `Condition`, `Approver`, `Record`, `Date` or `Expiry` is empty, or holds `none`, `-` or `n/a` in any letter case, which read as empty | The empty cells, in column order |
| `other-candidate` | `Candidate` is set and is not the header's Candidate | The candidate it names |
| `expired` | `Expiry` is a date earlier than the date of the computation | The expiry |
| `not-waivable` | Its criterion's Waiver rule is `not-waivable` | None |
| `rule-undefined` | Its criterion's Waiver rule is `undefined`, cannot be read, or is a key other than `not-waivable`, which names no role | None |
| `wrong-approver` | `Approver` is set, and a role the criterion's rule names is not among its roles | The missing roles |
| `not-separate` | The rule ends `; separate`, and `Same person` is not `no` | None |
| `net-not-in-place` | `Relies on net` is `yes`, and a safety-net element is neither `met` nor `not-applicable` | The elements |

A Criteria row is **waived** when its State is `not-met`, `fired` or `unknown` and the valid waivers
its Waiver cell names cover it: one of them covers the whole criterion (its Covers holds only the
`EC-` id); or the scoped ones cover it by themselves: the row is not `unknown` for a Reason that
needs no citation, every entry of its Evidence is a `CH-` or `AR-` id, at least one of them is a
gap row, and each gap row is in the scope of one of them. The row's gap rows are the `CH-` rows its
Evidence cites whose Verdict is `partial`, `not-verified` or `unknown`, and the `AR-` rows it cites
whose Verdict is `not-exercised` or `unknown`. A scoped waiver never waives a failure it does not
name: a `RUN-`, an `S-`, `net` or `range` can fail with no gap row to show it, and no scope can
name a missing input, parameter or tier, so a row that cites one of the four, or that is `unknown`
for `input-not-provided`, `parameter-undefined` or `tier-not-run`, is waived only by a waiver of
the whole criterion. A waiver **waives** a row when it is valid, the row's Waiver cell names it,
and the rule above holds for it: a waiver of the whole criterion always, a scoped one only when
the scoped waivers cover the row by themselves. Only such a waiver enters the outcome's detail and
needs an `after-release` entry (R23), so a scoped waiver named beside a whole one is not credited
for what the whole one waives.

Printed: one `waiver not valid:` line per waiver with a fault, its faults in vocabulary order, each
followed by its detail in brackets when it has one; and one `not waived:` line per row whose State
is `not-met`, `fired` or `unknown`, whose Waiver cell names a valid waiver, and that is still not
waived. Its Waiver cell then names only scoped waivers, and the line gives the first reason that
holds: an `unknown` row's Reason that needs no citation, `not waived: <id>: unknown for <reason>,
so only a waiver of the whole criterion waives it`; the entries of its Evidence that are not `CH-`
or `AR-` ids, `not waived: <id>: cites <entries>, so only a waiver of the whole criterion waives
it`; its gap rows in the scope of none; or, with no gap row, `not waived: <id>: no gap row for its
scoped waivers to cover`. Then one `waiver not named:` line per valid waiver whose criterion is
`not-met`, `fired` or `unknown` and does not name it.

## The derived lines

Each line's format, with the counts it takes. `<x>` is a count, and a bracketed list after it is
printed only when it is above zero.

| Line | Format |
| --- | --- |
| `candidate:` | `<Candidate>, release <Release>` |
| `standard:` | With the Standard row read `full`: `<S-id> <Version read> applies; <pin>; <revisit>; <changed>`. `<pin>`: `no pinned version`, `the profile pins it` when Pinned equals the Version read, else `the profile pins <Pinned>: divergence`. `<revisit>`: `no revisit date`; `revisit <date>`; or, for a date earlier than the date of the computation, `revisit <date> has passed: a finding for its owner; the standard still applies`. `<changed>`: `changed since the cut-off: none`, `changed since the cut-off: not compared`, or `changed since the cut-off: <ids>, for the person's ruling`. With the row not read in full: `<S-id> not read in full (<Read>): the outcome is not-assessed until it is read`, as the subject `standard` makes it (The outcome); the rows keep the states written. With no valid Standard in the header: `unknown: the Release header did not name a valid Standard row` |
| `criteria:` | `<x> rows; criteria <x>: met <x>, not met <x>, unknown <x>; triggers <x>: fired <x>, not fired <x>, unknown <x>`; with `- standard not read`: `none listed (standard not read)` |
| `unknown:` | `<reason> <x> (<ids>): <action>`, the rows in table order, Criteria, then Changes, then Areas; then `state not read <x> (<ids>): <action>` for the Criteria rows that count as `unknown` while their State is not `unknown`, which have no Reason, reached four ways: a State a team added, a State its Kind does not take, a row whose Kind is not a key, and a row whose Kind a team added. Its action is `write criterion or trigger in the Kind column` for the last two and `write the row met or not-met, fired or not-fired for a trigger, or unknown with its reason` for the first two; a line that holds both reads `<ids>: <the Kind's action>; <ids>: <the State's action>` after its colon |
| `waivers:` | `read <x>; valid <x> (<ids>); not valid <x> (<ids>); waived rows <x> (<waived>)`; with `- none`: `none read` |
| `changes:` | `<x> (<repository> <x> in <Base>..<Head>, ...); verified <x>, partial <x>, not verified <x>, unknown <x>, reverted <x>`; with `- none`: `none (every range holds 0 changes)` |
| `late changes:` | `after the cut-off <x> (<ids>), exception confirmed <x> (<ids>), unknown <x> (<ids>)` |
| `membership:` | `matched <x>, weak <x> (<ids>), without an item <x> (<ids>); items <received> of <declared> (<S-id>): with a matched change <x>, weak only <x> (<keys>), without a change <x> (<keys>)`. An item is with a matched change when a `matched` row's Item names it, weak only when only `weak` rows name it, and without a change when no row names it. With `- not obtained` in Items, the part after `;` reads `items not obtained: membership from one source only` |
| `areas:` | `touched <x> (exercised <x>, not exercised <x>, unknown <x>); reached <x> (exercised <x>, not exercised <x>, unknown <x>); suggested <x>; declared, not found <x>`; with `- none`: `none` |
| `impact:` | `declared and touched <x> (<ids>); touched, not declared <x> (<ids>); declared, reached <x> (<ids>); declared, not found <x> (<ids>); declaration unknown <x> (<ids>)`: the touched rows declared `yes`; the touched rows declared `no`; the reached rows declared `yes`; the not-found rows declared `yes`; the rows whose Declared is `unknown`. Suggested rows are in none of them. A declared area that a change reaches through a consumer is kept apart from one that no change touches or reaches, which is the sign of a missing change |
| `journeys:` | `<S-id>; steps touched <x> (exercised <x>, not exercised <x>, unknown <x>); steps reached <x> (exercised <x>, not exercised <x>, unknown <x>)`, over the rows of Kind `step`; with `none-registered`: `not registered` |
| `runs:` | `<x>; bound to the candidate <x> (<ids>); source-only <x> (<ids>); inferred <x> (<ids>); none <x> (<ids>)`, bound meaning `attested` or `recorded`; with `- none`: `none read` |
| `results on the candidate:` | `<received> of <declared> (<ids> on <Candidate>): ` and each `result_statuses` key with its sum, over the bound runs. Every number sums results of one unit, because a run's Count counts results of one unit: a test case's result, or one result for a gate that reports only its exit code (`1 of 1`, passed or failed by the exit code); never files, probes or lines. When a bound run declares no total, `<declared>` reads `unknown` and `; no total from <ids>` follows `<ids> on <Candidate>` inside the brackets: `10 of unknown (RUN-1 on B-1; no total from RUN-1)`. With no bound run: `none (no run is bound to the candidate)` |
| `skips on the candidate:` | `all <x>; no reason <x>; no reason in the affected area <x>`, summed over the bound runs; with no bound run: `none (no run is bound to the candidate)` |
| `flaky on the candidate:` | `<x> (<ids>)`, summed over the bound runs whose Attempts is `all`, the ids those whose flaky count is above zero; with no bound run: `none (no run is bound to the candidate)`. A case whose first failure is in a `final-only` or `totals-only` run counts in no run's number, because that run's attempts are not visible; the not-checked list names the run |
| `safety net:` | `met <x>, not met <x> (<keys>), unknown <x> (<keys>), not applicable <x> (<keys>)` |
| `signals (report-only, never move the outcome):` | `raised <x> (<keys>), clear <x>, not evaluated <x> (<keys>)` |
| `gaps no criterion cites (report-only, never move the outcome):` | `<ids>`, or `none`: the gap rows no Criteria row's Evidence cites, Changes rows first, in report order. A gap row is a change `partial`, `not-verified` or `unknown`, or a `touched` or `reached` area `not-exercised` or `unknown`; a `reverted` change ships nothing, and a `suggested` or `not-found` area holds no Verdict. The standard decides what gates, so such a row gates nothing: it is listed here, and the checker never adds it to a criterion |
| `follow-up:` | `before-release <x>, after-release <x>, later <x>; undecided <x>, approved <x>, declined <x>` |
| `declined:` | `<id>; <subject> still decides` for a `before-release` entry, its deciding subject named; `<id>` for any other |
| `decision:` | Pending: `pending (<Role>)`, or `pending (role not named)`. Set: `<key> by <Role>, record <Record>, <Date>`, then `; differs from the outcome <outcome key>` when the key is not the derived outcome's |

While a Ranges row's Base or Head is `unknown`, the range's members are not established, so each
line that counts them reads `<label>: not established (range unknown)`: `changes:`,
`late changes:`, `membership:`, `areas:`, `impact:`, and `journeys:` unless it reads
`not registered`. That holds whatever the Changes and Areas sections hold: `- not obtained`, a
table of the changes found some other way, or a table with no row. A count from a range nobody
measured would read as a measured zero, and an item it shows "without a change" would become a
question for the release owner. The rows a table lists stay in the report.

## The not-checked list

In this order:

1. The items of `## Not checked` other than `none`; then, when the header has no `Criteria declared`
   beside a Criteria table, `the number of criteria: the header declares none, so a criterion that
   is missing from the table does not show`.
2. In register order, one item per Sources row whose Read is not `full`:
   `<S-id> (<reference>): <how>`, where `<how>` is `read in part`, `short, <received> of
   <declared>`, `beyond retention`, `could not read` or `not opened`.
3. In table order, one item per Runs row whose Read is not `full` (`<RUN-id> (<run>): <how>`, as
   above); then one item for every Runs row whose Attempts is `final-only` or `totals-only`, the
   runs in table order:
   `<RUN-id> (<run>), <RUN-id> (<run>): attempts not visible`, which reads
   `<RUN-id> (<run>): attempts not visible` for a single run.
4. In gate mode: `the candidate (<Candidate>): could not be read again before export` when the
   Recheck's `Candidate` is `read-failed`; then, in register order, sources then runs, one item per
   Recheck item `read-failed`: `<id> (<reference or run>): could not be read again before export`.

A signal never enters the list: its own line travels with every outcome.

## The export file

Written in gate mode on exit 0, as UTF-8 JSON with LF line ends on every system, to the `--export`
path. The example is the export of the gate run under What it prints, run from the project root
with the report at `.specs/lending-releases/reviews/release-readiness-2026-12-04.md`.

```json
{
  "format": 1,
  "report": ".specs/lending-releases/reviews/release-readiness-2026-12-04.md",
  "candidate": "B-311",
  "release": "4.12.0",
  "slug": "lending-releases",
  "date": "2026-12-04",
  "recheck": {"checked": "2026-12-04 15:20", "candidate": "unchanged", "choice": null, "read_failed": []},
  "standard": {
    "source": "S-1",
    "reference": "page:https://wiki.example/quality/release-standard",
    "version": "rev:7",
    "pinned": "rev:6",
    "divergence": true,
    "revisit": "2027-03-01",
    "revisit_passed": false,
    "changed_since_cut_off": ["EC-5"]
  },
  "outcome": {
    "key": "no-go",
    "line": "no-go (EC-2, EC-6 decide; unknown: EC-3; waived: EC-5 by WV-1)",
    "header": [],
    "not_met": ["EC-2", "EC-6"],
    "unknown": ["EC-3"],
    "waived": [{"criterion": "EC-5", "waivers": ["WV-1"]}],
    "subjects": ["EC-2", "EC-6", "EC-3"]
  },
  "unknowns": [
    {"reason": "pull-short", "action": "pull again to the declared end, or ask for an export", "rows": ["CH-5"]},
    {"reason": "parameter-undefined", "action": "define the parameter in the profile, or in the standard for a role the standard owns", "rows": ["EC-3"]},
    {"reason": "not-on-candidate", "action": "run again on the candidate, or record the build the run used", "rows": ["AR-4"]}
  ],
  "waivers": [
    {"id": "WV-1", "covers": "EC-5", "scope": [], "valid": true, "faults": [], "named": true, "waives": true},
    {"id": "WV-2", "covers": "EC-2", "scope": [], "valid": false, "faults": ["incomplete", "wrong-approver"], "named": true, "waives": false}
  ],
  "counts": {
    "criteria": {"met": 2, "not-met": 3, "unknown": 1},
    "triggers": {"not-fired": 2, "fired": 0, "unknown": 0},
    "changes": {"verified": 2, "partial": 2, "not-verified": 1, "unknown": 1, "reverted": 0},
    "late": {"before-cut-off": 5, "after-cut-off": 0, "exception-confirmed": 1, "unknown": 0},
    "links": {"matched": 4, "weak": 1, "change-without-item": 1},
    "items": {"received": 6, "declared": 6, "matched": 4, "weak-only": 1, "item-without-change": 1},
    "areas": {
      "touched": {"exercised": 1, "not-exercised": 1, "unknown": 1},
      "reached": {"exercised": 1, "not-exercised": 0, "unknown": 0},
      "suggested": 0,
      "not-found": 1
    },
    "bindings": {"attested": 0, "recorded": 4, "source-only": 1, "inferred": 0, "none": 0},
    "results": {"received": 669, "declared": 729, "passed": 623, "failed": 1, "errored": 0, "skipped": 45, "cancelled": 0, "not-run": 0, "unknown": 0},
    "skips": {"all": 45, "no-reason": 9, "no-reason-in-area": 4},
    "flaky": 1,
    "safety_net": {"met": 4, "not-met": 1, "unknown": 0, "not-applicable": 0},
    "signals": {"raised": 1, "clear": 3, "not-evaluated": 1},
    "follow_up": {"before-release": 3, "after-release": 2, "later": 1, "approved": 5, "declined": 1}
  },
  "membership": {
    "changes_without_item": ["CH-4"],
    "weak": ["CH-5"],
    "items_without_change": ["LIB-104"],
    "items_weak_only": ["LIB-105"],
    "after_cut_off": [],
    "exception_confirmed": ["CH-6"],
    "late_unknown": []
  },
  "impact": {
    "declared_and_touched": ["AR-1"],
    "touched_not_declared": ["AR-3", "AR-4"],
    "declared_reached": [],
    "declared_not_found": ["AR-2"],
    "declaration_unknown": []
  },
  "signals": [
    {"signal": "skip-share", "state": "not-evaluated", "detail": "the profile sets no threshold"},
    {"signal": "short-tier", "state": "clear", "detail": "RUN-2 is as long as the tier's recent runs (the profile's threshold, uncalibrated)"},
    {"signal": "result-burst", "state": "clear", "detail": "RUN-5 is the only manual run, and its results span 40 minutes"},
    {"signal": "recurring-waiver", "state": "raised", "detail": "EC-5 was waived for the previous release too (S-8); the profile sets N at 2, uncalibrated"},
    {"signal": "rolling-reason", "state": "clear", "detail": "neither reason rests on an earlier release's result"}
  ],
  "uncited_gaps": ["AR-3", "AR-4"],
  "not_checked": [
    "the notices team's own regression runs for the shared store: not reachable from this session; FU-1 asks for them",
    "RUN-3 (run-5520): short, 180 of 240",
    "RUN-3 (run-5520): attempts not visible"
  ],
  "follow_up": [
    {
      "bucket": "before-release",
      "total": 2,
      "groups": [
        {
          "destination": "new-item",
          "kind": "new-item",
          "value": null,
          "entries": [
            {
              "id": "FU-1",
              "priority": "blocker",
              "title": "Verify CH-2 to CH-5 on B-311",
              "subject": ["EC-2", "CH-2", "CH-3", "CH-4", "CH-5"],
              "gap": "CH-3's partial-renewal case stops at the renewal screen and never checks the new due date;\nCH-4's index migration ran in no case; CH-2's cases ran only on B-305; the export of RUN-3\nstopped before CH-5's cases.",
              "action": "Extend the partial-renewal case to the new due date and run it on B-311; ask the\nnotices team's QA to run their store regression on B-311; run CH-2's cases on B-311; export\nRUN-3 in full.",
              "closes_when": "each of CH-2 to CH-5 has a passed result on B-311 in a complete run.",
              "debt": null,
              "owner": "QA engineer",
              "destination": "new-item",
              "note": null
            }
          ]
        },
        {
          "destination": "ticket:REL-412",
          "kind": "ticket",
          "value": "REL-412",
          "entries": [
            {
              "id": "FU-3",
              "priority": "blocker",
              "title": "Name the critical-interface inventory in the profile",
              "subject": ["EC-3"],
              "gap": "The profile names no interface inventory, so EC-3 cannot be evaluated.",
              "action": "Add the inventory's location to the profile; the assessment then evaluates EC-3.",
              "closes_when": "EC-3 has a state from evidence.",
              "debt": null,
              "owner": "QA lead",
              "destination": "ticket:REL-412",
              "note": null
            }
          ]
        }
      ]
    },
    {
      "bucket": "after-release",
      "total": 2,
      "groups": [
        {
          "destination": "ticket:REL-412",
          "kind": "ticket",
          "value": "REL-412",
          "entries": [
            {
              "id": "FU-4",
              "priority": "major",
              "title": "Confirm the loan-title case in the post-deploy check",
              "subject": ["WV-1", "EC-5"],
              "gap": "EC-5 is waived on the condition that the case passes in the post-deploy check, and the\nwaiver expires with B-311.",
              "action": "Run the case in the post-deploy check; if it fails, the QA lead decides EC-5 again.",
              "closes_when": "the post-deploy check records the case passed, or the QA lead records a new\ndecision.",
              "debt": null,
              "owner": "QA lead",
              "destination": "ticket:REL-412",
              "note": null
            }
          ]
        },
        {
          "destination": "ticket:LIB-104",
          "kind": "ticket",
          "value": "LIB-104",
          "entries": [
            {
              "id": "FU-5",
              "priority": "minor",
              "title": "Settle LIB-104, whose change is not in the candidate",
              "subject": ["item:LIB-104", "AR-2"],
              "gap": "LIB-104 carries the release field, and no change in the range carries its key; the\nsummary declares the holds screen, which no member change touches or reaches.",
              "action": "Ask the item's owner whether its change ships later or its release field is wrong.",
              "closes_when": "the item's release field names the release its change ships in.",
              "debt": null,
              "owner": "release owner",
              "destination": "ticket:LIB-104",
              "note": null
            }
          ]
        }
      ]
    },
    {
      "bucket": "later",
      "total": 1,
      "groups": [
        {
          "destination": "new-item",
          "kind": "new-item",
          "value": null,
          "entries": [
            {
              "id": "FU-6",
              "priority": "minor",
              "title": "Give the reasonless skips of the team regression a reason",
              "subject": ["RUN-2", "AR-1"],
              "gap": "Skips with no reason in the team regression, some of them inside the lending API.",
              "action": "Record a reason for each, or fix the case so that it runs.",
              "closes_when": "the tier's next run on a candidate holds no skip without a reason.",
              "debt": "update",
              "owner": "QA engineer",
              "destination": "new-item",
              "note": null
            }
          ]
        }
      ]
    }
  ],
  "declined": [
    {"id": "FU-2", "bucket": "before-release", "title": "Run the renewal flag's off configuration on B-311", "still_decides": "EC-6"}
  ],
  "decision": {
    "state": "pending",
    "decision": null,
    "role": "release owner",
    "record": null,
    "date": null,
    "candidate": "B-311",
    "standard_version": "rev:7",
    "conditions": null,
    "differs_from_outcome": false
  },
  "nothing_to_export": false
}
```

The rules behind the example:

- **Top level.** `report` is the report's path relative to the working directory, its parts joined
  with `/`, when the report lies under that directory, and otherwise the path as given.
  `candidate`, `release`, `slug` and `date` come from the Release header. `recheck` holds the
  Recheck's `Checked` as written, the `Candidate` state, `Choice` or `null`, and the ids of the
  items checked `read-failed`. `standard` holds the header's Standard row, `Pinned` (`null` for
  `none`), whether they differ, `Revisit` (`null` for `none`), whether it has passed, and
  `Changed since cut-off` as a list (empty for `none`, `null` for `not-compared`). `nothing_to_export`
  is true when no entry is approved; the file is still written.
- **`outcome`.** The key and the detail as printed (`line`), the header parts' words
  (`"standard"`, `"membership"`), the blocking and unknown rows that are not waived, each waived row
  with the waivers that waive it, and `subjects`: the deciding subjects in the order The outcome
  gives them.
- **`unknowns`, `waivers`, `counts`, `membership`, `impact`.** What the derived lines print, as
  lists and numbers: a count keyed by its vocabulary key where it has one, every list in report
  order, `scope` the `CH-` and `AR-` ids of a waiver's Covers, `named` whether its criterion's
  Waiver cell names it and `waives` whether it waives that row. The `unknowns` entry whose
  `reason` is `null` holds the rows of the `unknown: state not read` line, after the entries
  with a reason. A count that was not made is
  `null`, never 0, so no reader takes it for a zero: `counts.items` when the items were not
  obtained, and its `declared` for a Count `<received> of none`; `counts.results`, `counts.skips`
  and `counts.flaky` when no run is bound to the candidate; `counts.results.declared` when a bound
  run declares no total; and, while a Ranges row's Base or Head is `unknown`, `counts.changes`,
  `counts.late`, `counts.links`, `counts.areas`, `membership`, `impact`, and the `matched`,
  `weak-only` and `item-without-change` of `counts.items`, whose received and declared counts stay.
- **`signals`** holds every Signals item in vocabulary order, its detail joined with one space, or
  `null` when it has none; **`uncited_gaps`** holds the ids the `gaps no criterion cites` line
  prints, empty for `none`; **`not_checked`** holds the not-checked items as printed.
- **`follow_up`.** One object per `buckets` key, in vocabulary order, each with `total`, its
  approved entries, and `groups`: one per destination of an approved entry in that bucket, in the
  order the destinations first appear in the report, read over every entry, declined and undecided
  ones included. `kind` and `value` split the destination at its first colon, `value` being `null`
  for a key that takes none. Within a group, entries are in id order. A bucket with no approved
  entry keeps its object, with `total` 0 and no groups.
- **An entry.** Its id, priority and title from the heading, then each field as parsed, multi-line
  values joined with `\n`, `subject` as a list, and `null` for an absent field.
- **`declined`** lists each declined entry by id, bucket and title, with `still_decides` its deciding
  subject for a `before-release` entry and `null` for any other.
- **`decision`** holds `state` (`pending` while the Decision is empty, else `decided`) and every
  field of The Decision as written, `null` when empty, with `differs_from_outcome` true when a set
  Decision is not the outcome's key.
- **Never exported:** undecided and declined entries (beyond their line in `declined`), `Decision`
  and `Private note` of an entry, and every row's Notes.
- **A file older than its report is stale.** A run that exits 1 or 2 writes nothing and leaves an
  export file from an earlier run as it was, so a file is current only when the latest gate run on
  the report as it stands exited 0 and wrote it. After any edit to the report, and on resume, run
  gate mode again before an export is shown or used.

## The vocabulary file

`scripts/vocabulary.json` holds every closed vocabulary this skill uses, under `vocabularies`: a list
per vocabulary, each entry with a stable `key` and a display `label`, in display order, plus
`action` on unknown reasons, `pull` on source uses, `takes_value` on destinations, source kinds and
version markers, and `prefix` on id prefixes. A project may change labels and add keys in its own
copy; it never renames or removes a key, because reports and the rules refer to keys. A key a team
adds takes effect wherever the grammar reads the whole list: a safety-net element or a signal then
needs its item, a result status or a skip reason its count in every run's cell. Where a rule names
the keys, a key a team adds never passes: a criterion or trigger state counts as `unknown`, a
criterion Kind other than `criterion` and `trigger` counts as an unknown criterion, and a Waiver
rule key other than `not-waivable` reads `undefined` (Structure checks).

The file is broken (C3) when it is missing or not JSON; has no `vocabularies` object; lacks a
vocabulary this file or report-format.md names, or holds one empty; has an entry without a string
`key`, or a key twice in one vocabulary; has an `unknown_reasons` entry without a string `action`
that is not empty, a `source_uses` entry without a boolean `pull`, a `destinations`, `source_kinds`
or `version_markers` entry without a boolean `takes_value`, or an `id_prefixes` entry without a
string `prefix`; or lacks a key a rule names:

| Vocabulary | Keys the rules name |
| --- | --- |
| `outcomes`, `criterion_kinds`, `criterion_states`, `trigger_states`, `unknown_reasons`, `waiver_rules`, `change_verdicts`, `link_states`, `late_states`, `area_tiers`, `area_verdicts`, `answers`, `bindings`, `read_statuses`, `result_statuses`, `skip_reasons`, `attempt_views`, `version_markers`, `waiver_faults`, `safety_states`, `signal_states`, `buckets`, `recheck_states`, `id_prefixes` | every key |
| `partial_missing` | `build`, `flaky` |
| `area_kinds` | `step` |
| `source_kinds` | `query`, `paste` |
| `source_uses` | `standard`, `profile`, `summary`, `items`, `waivers`, `journeys` |
| `control_results` | `returned` |
| `priorities` | `blocker` |
| `decisions` | `approve`, `decline` |
| `recheck_choices` | `continue`, `assess-again` |
| `destinations`, `release_decisions`, `safety_elements`, `signals`, `debt_types` | none; their keys are read from the file |

Each vocabulary is listed in exactly one table in this skill's references, marked by the comment
`<!-- vocabulary: <name> -->` on the line before the table, with its keys in backticks in the first
column, in the file's order. The marked table of `unknown_reasons` also has the column `Action`,
equal to each entry's `action`, and that of `source_uses` the column `Pull`, reading `yes` exactly
when the entry's `pull` is true. A test compares every marked table with the file and fires first
at a planted extra key. It reads a table's second row as its delimiter row, in either style,
`| --- |` or `|---|`, and reports any other second row. Two more tests compare copies of one fact
across skills, key by key and in order: the first six keys of `partial_missing` with
test-case-review's `partial_missing`, and `version_markers`, with its `takes_value`, with
requirements-review's `version_markers`, whose `--hash` writes the markers this register records;
a third runs that `--hash` on a file and puts the line it prints in a Sources row. Other lists may
share keys with the siblings' today (`decisions`, `recheck_states`) and no test pins them: they are
this skill's own.

## Fired at planted reports first

Before its outcome on a real report is trusted, the checker is run on reports whose right answer is
known, made from the example in report-format.md, the first `markdown` fence under A complete
example. The tests sit beside the script in `scripts/test_check_release_readiness.py`, drive the
real script against real temporary folders, use no mock, and pin no wording of the skill's text. A
plant that adds a Waivers row other than a no-test label raises S-7's Count by one, as the waiver
store would have returned it, because C12 holds the two to one count.

- The example, unchanged, in structure mode: exit 0, printing the lines shown under What it prints.
- The example with every delimiter row written `| --- |`, and again written `|---|`: the same exit
  and the same lines.
- The example with the Recheck inserted before `## Decision`, FU-2 declined and every other entry
  approved, in gate mode from the project root with relative paths: exit 0, printing the gate lines
  and writing the export shown under The export file; given by its full path, the same `report`;
  run from a folder that does not hold it, `report` is the path as given.
- The same with FU-6's decision emptied: exit 1, `Follow-up: undecided: FU-6`.
- `Follow-ups declared: 6` with FU-6 deleted: exit 2, C5.
- A heading `### FU-7 - later - minor` added before `## Corrections`: exit 2, C6.
- CH-6's row deleted: exit 2, C8. LIB-104's row deleted from the Items table: exit 2, C9. A WV-3
  row added with S-7 left at `2 of 2`: exit 2, C12. Any one of the eight Criteria rows deleted:
  exit 2, C13.
- The gate example without `Criteria declared`: exit 0, and one not-checked item more, on the number
  of criteria.
- FU-3 deleted and `Follow-ups declared: 5`: exit 1, with exactly one problem, R23 naming EC-3.
- EC-2's State changed to `met` and its Waiver emptied: exit 1, with exactly three problems: R21 on
  EC-2 naming CH-2, CH-3, CH-4 and CH-5; R23 on FU-1; R3, the Outcome no longer the derived
  `no-go (EC-6 decides; unknown: EC-3; waived: EC-5 by WV-1)`.
- EC-6's State changed to `met`: exit 1, with exactly three problems: R21 on EC-6 naming `net`
  (flag), R23 on FU-2, and R3.
- RUN-3's Read changed to `full`: exit 1, with R9 on RUN-3 (180 of 240) and R22 on CH-5.
- RUN-4's Attempts changed to `final-only`: exit 0, and one not-checked item for both runs,
  `RUN-3 (run-5520), RUN-4 (run-5490): attempts not visible`.
- S-6's Control changed to `not-run`: exit 1, with exactly one problem, R21 on EC-4.
- S-6's Control changed to `not-returned`, and EC-4 made `unknown` with the Reason
  `control-not-returned` citing S-6: exit 1, the line `unknown: control-not-returned 1 (EC-4): fix
  the query, or name an item it must return`, with exactly two problems, R3 and R23 on EC-4; with
  S-6's Control left `returned`, a third, R22 on EC-4.
- S-6's Count changed to `0 of 0`, its Control left `returned`: exit 1, the outcome unchanged, with
  exactly one problem, R10 on S-6 (Control returned with no record received); with the Control
  `not-run` instead, exactly one problem, R21 on EC-4.
- EC-3's Reason changed to `tier-not-run`, its Notes naming the tier: exit 0, the line
  `unknown: tier-not-run 1 (EC-3): run the tier on the candidate`; with its Notes emptied, exit 1
  with exactly one problem, `EC-3: Notes is empty`.
- WV-2 completed (Condition `the due-date case passes on B-311`, Approver `QA lead`, Record
  `ticket:REL-412, comment of 2026-12-04`, Expiry `this-candidate`): exit 1, the provisional outcome
  `no-go (EC-6 decides; unknown: EC-3; waived: EC-2 by WV-2, EC-5 by WV-1)`, with exactly three
  problems: R3, R23 on FU-1, and R23 on WV-2, which waives EC-2 and is in no `after-release`
  Subject.
- WV-1's Approver changed to `QA`: exit 1, the line `waiver not valid: WV-1 (EC-5): wrong-approver
  (QA lead)`, the provisional outcome `no-go (EC-2, EC-5, EC-6 decide; unknown: EC-3)`, and exactly
  two problems: R3, and R23 on EC-5, now deciding and in no `before-release` entry. FU-4 still
  citing WV-1 is no problem: an `after-release` entry may cite any row.
- WV-1's Expiry changed to `2026-12-01`: the line `waiver not valid: WV-1 (EC-5): expired
  (2026-12-01)`, and the same outcome and problems as the case above.
- A WV-3 row covering `EC-2; CH-3`, every cell filled and valid, and `WV-3` added to EC-2's Waiver:
  exit 0, the line `not waived: EC-2: CH-2, CH-4, CH-5 in the scope of no valid waiver`, and the
  outcome unchanged.
- EC-6 citing `AR-1` alone and naming a WV-3 that covers `EC-6; AR-1`, every cell filled and
  valid: the line `not waived: EC-6: no gap row for its scoped waivers to cover`, the outcome
  unchanged, and exit 1 with exactly one problem, R21 on EC-6 (`AR-1: exercised`), since a row
  that passes shows no failure.
- RUN-1 reading `passed 63, failed 1`, EC-1 `not-met` citing `RUN-1; AR-3` and naming a WV-3 that
  covers `EC-1; AR-3`, every cell filled and valid: the line `not waived: EC-1: cites RUN-1, so
  only a waiver of the whole criterion waives it`, and the outcome `no-go (EC-1, EC-2, EC-6 decide;
  unknown: EC-3; waived: EC-5 by WV-1)`; with WV-3 covering `EC-1` alone, EC-1 is waived by WV-3.
  EC-6 citing `net; AR-4` and naming a WV-3 that covers `EC-6; AR-4`: exit 0, the line
  `not waived: EC-6: cites net, so only a waiver of the whole criterion waives it`, and the outcome
  unchanged. The control: a WV-3 covering `EC-2; CH-2; CH-3; CH-4; CH-5`, named in EC-2's Waiver,
  waives EC-2, the outcome `no-go (EC-6 decides; unknown: EC-3; waived: EC-2 by WV-3, EC-5 by
  WV-1)`.
- CH-6's Late changed to `after-cut-off`: exit 1, with exactly one problem, R21 on EC-7 (`range:
  CH-6 after-cut-off`); with EC-7 then `unknown`, `input-not-provided`, its Notes naming the
  confirmation, no R21 problem on it, and `unknown: EC-3, EC-7` in the outcome.
- EC-1 `not-met` citing `RUN-4` alone: exit 1, with exactly three problems, R21 on EC-1
  (`RUN-4: bound source-only`), R3, and R23 on EC-1; EC-8 `fired` citing `RUN-4` alone, R21 on it
  too. EC-1 citing `RUN-4; RUN-1`: no R21 problem, since RUN-1 is on the candidate. EC-1 citing
  `RUN-4; S-3`, and again `CH-1; AR-1`: exactly three problems, R21 naming every citation
  (`RUN-4: bound source-only; S-3: not a pull`, `CH-1: verified; AR-1: exercised`); citing
  `RUN-4; CH-2` (a gap row) or `RUN-4; S-6` (a pull): no R21 problem.
- CH-6's Late changed to `exception-confirmed` with the Verdict `partial`: R5 on CH-6. CH-7 and
  CH-8 added, a pair that reverts itself, both `after-cut-off`, AR-1 naming them and the Ranges row
  counting 8: exit 1 with exactly one problem, R21 on EC-7 (`range: CH-7 after-cut-off, CH-8
  after-cut-off`); both `exception-confirmed` instead: exit 0.
- EC-2 `met` citing `CH-1; CH-6` alone, FU-1 moved to `later` with a Debt, and the Outcome copied:
  exit 0, and the line `gaps no criterion cites (report-only, never move the outcome): CH-2, CH-3,
  CH-4, CH-5, AR-3, AR-4`; the example lists `AR-3, AR-4`, and the report with one change below
  lists `none`.
- The Ranges row's Base and Changes `unknown` from the start, with Criteria EC-1 `met` and EC-2
  `unknown`, `input-not-provided`, Waivers `- none` with S-7 `0 of 0` and the Control `not-run`
  (the store returned no waiver), and two `before-release` entries for
  `membership` and EC-2: with `- not obtained` in Changes and Areas, and again with a table of no
  row in each, exit 0 and the six lines that count the range's members reading `not established
  (range unknown)`; with `- none` in each, exit 1 and R5 on Changes; with the Base `r118` and
  Changes `0`, R5 and R6 on `- not obtained`. Its gate run exports `null` for `counts.changes`,
  `counts.late`, `counts.links`, `counts.areas`, `membership`, `impact` and the item classes of
  `counts.items`, and `6` for its received and declared counts.
- `recurring-waiver` changed to `clear` and `skip-share` to `raised` with a detail: exit 0, the
  outcome line unchanged; a signal never moves the outcome.
- S-1's Read changed to `could-not-read`, its Version read to `none` and a Note added: exit 1, the
  standard line `S-1 not read in full (could-not-read): the outcome is not-assessed until it is
  read`, the outcome `not-assessed (standard not read in full: S-1; not met: EC-2, EC-6; unknown:
  EC-3; waived: EC-5 by WV-1)`, with R3, R19 (the Decision's Standard version is not the row's)
  and R23 (`standard` in no `before-release` entry); then, with an entry whose Subject is
  `standard` added as `before-release`, the R23 problem goes.
- The Ranges row's Base and Changes changed to `unknown`: C8 not judged; the outcome
  `not-assessed (membership not established: lending-api; not met: EC-2, EC-6; unknown: EC-3;
  waived: EC-5 by WV-1)`, with R3, R21 on EC-7 (`range`) and R23 (`membership`).
- AR-5's Declared changed to `yes`, and an AR-6 row added, `suggested` and declared `no`: exit 0,
  the impact line `declared and touched 1 (AR-1); touched, not declared 2 (AR-3, AR-4); declared,
  reached 1 (AR-5); declared, not found 1 (AR-2); declaration unknown 0`, AR-6 in no list. With S-3
  read `partial` and AR-5's Declared `unknown` instead: `declaration unknown 1 (AR-5)`, and exactly
  one problem, R21 on EC-8 (S-3 read partial).
- An AR-6 row added alone, `suggested` and declared `yes`: exit 1, the outcome unchanged, with
  exactly one problem, R6 on AR-6 (a suggested row is declared yes).
- `Profile` changed to `none` while S-2 stays the `profile` row: exit 1, the outcome unchanged, with
  exactly one problem, R2 on Profile. The report with one change below, whose Profile is `none` and
  which holds no `profile` row, passes.
- The fill-in template's FU-7 taken out of the comment and added before `## Corrections`, with
  `Follow-ups declared: 7`: exit 0, `after-release 3` in the follow-up line.
- A report with one change, one area, one criterion and nothing waived: one Ranges row with Changes
  `1`, one Changes row `verified` citing a `RUN-1` bound `recorded`, one `touched` Areas row
  declared `yes` and `exercised` citing `RUN-1`, one Items row matched by the change with its
  `items` source `1 of 1` and Control `returned`, one Criteria row `met` citing `RUN-1`, `- none`
  waivers, five `met` safety-net items, five `clear` signals, no entry and `Follow-ups declared: 0`:
  structure mode exit 0 with `outcome (provisional): go (every criterion met, no trigger fired)`;
  with a Recheck naming the candidate and every row `unchanged`, gate mode exit 0, `export: nothing
  to export`, and an export whose three buckets have `total` 0.
- That report with RUN-1 bound `none`, its Notes naming the contradiction, and EC-1 `unknown` with
  `not-on-candidate` citing RUN-1: no R9 or R22 problem, `none 1 (RUN-1)` in the runs line, the
  outcome `not-assessed (EC-1 unknown)`, and exactly three problems: R21 on CH-1 and on AR-1
  (`RUN-1: bound none`), and R23 on EC-1, which is in no `before-release` entry. With its Notes
  empty, R9's Notes problem; bound `source-only` with the Build `B-1`, or `recorded` with another
  Build, an R9 problem.
- That report with RUN-1's Count `10 of none` and S-2's `1 of none`, both read `full`, each Notes
  saying how the pull was shown whole: exit 0 and `go`, the results line reading `10 of unknown
  (RUN-1 on B-1; no total from RUN-1)`; with either Notes empty, exit 1 and that row's Notes
  problem.
- That report with RUN-1 `final-only` and failed 1, a RUN-2 on `B-1` that passed its one case, and
  CH-1 `partial` with Missing `flaky` citing both: exit 0 and `go`, RUN-1 still in `attempts not
  visible`; with RUN-1 read `all, flaky 1` instead, exit 0 and `go` too. Exit 1, with exactly one
  problem, R5 on CH-1, when RUN-1 reads `all, flaky 0`, when the `final-only` RUN-1 holds no
  failure, when CH-1 does not cite RUN-2, when RUN-2 ran on another build, or when RUN-2 passed
  nothing.
- That report with RUN-1 passing nothing (every result skipped, `0 of 0`, or `unknown 10`): exit 1,
  with exactly three problems, R21 on EC-1, CH-1 and AR-1 (`RUN-1: no passed result`). With RUN-1
  `totals-only` and EC-1 citing `CH-1; AR-1`: exactly two problems, R21 on CH-1 and AR-1
  (`RUN-1: attempts totals-only`), and RUN-1 in `attempts not visible`; with CH-1 and AR-1 citing a
  RUN-2 that shows its one result and EC-1 citing RUN-1: exit 0 and `go`.
- That report with an EC-2 `unknown` for `parameter-undefined`, `tier-not-run` or
  `input-not-provided`, citing AR-1 `not-exercised` and naming a WV-1 valid in every cell that
  covers `EC-2; AR-1`, with FU-1 its `after-release` entry: exit 1, the line `not waived: EC-2:
  unknown for <reason>, so only a waiver of the whole criterion waives it`, the outcome
  `not-assessed (EC-2 unknown)`, and exactly one problem, R23 on EC-2; with WV-1 covering `EC-2`
  alone: exit 0 and `go-with-actions (waived: EC-2 by WV-1)`.
- That report with an EC-2 criterion `met` citing `range` (the freeze written as a criterion):
  exit 0; with CH-1 `after-cut-off` and the Cut-off `r1`: exit 1, with exactly one problem, R21 on
  EC-2 (`range: CH-1 after-cut-off`).
- That report with the Base `Unknown`, its Changes `0` and `- none` in Changes and Areas: R7 on
  the Ranges row and the outcome `not-assessed (membership not established: app)`. With the Cut-off
  `2026/12/03`, `03.12.2026`, `12/03/2026`, `20261203`, `Dec-3-2026` or `3 December 2026`, or laid
  out as a full date whose numbers are no month and day, `2026-13-45`, `2026/13/45`, `2026-25-12`,
  `13/45/2026`, `45-13-2026`, `13/45/26` or `2026-12-00`: exactly one problem, R7; with `4.12.0`,
  `2026.12.0`, `20261203ab`, `2026.13.45`, `45.13.2026`, `20261345`, `v2026-13-45`, `2026-49-1`,
  `10231225` or `48210915`: exit 0. With the Environment
  `unknown`, `Unknown` or `NONE`: exactly three problems, R21 (`RUN-1: no environment`). With the
  Candidate `none` or `None`, RUN-1's Build too: exactly one problem, R2 on Candidate.
- That report with EC-1's Criterion ending in a code span that holds `<!--` and a later cell
  holding one with `-->`, so that a reader sees the State `not-met` and the checker drops it:
  exactly one problem, `the row holds <!--`; a comment on its own line before the table: exit 0.
- That report with a team vocabulary adding the criterion state `accepted` and the trigger state
  `cleared`, EC-1 `accepted` and a freeze EC-2 `cleared` on `range` beside a late CH-1: the outcome
  `not-assessed (EC-1, EC-2 unknown)` and the criteria line counting both unknown; `met` and
  `not-fired` with no late change: exit 0. With only `accepted` added to the vocabulary and EC-1
  `met`: the line `unknown: none`. With EC-1 `accepted`, its `before-release` entry, the Recheck and the Outcome:
  exit 0 at the gate, the outcome `not-assessed (EC-1 unknown)`, the line
  `unknown: state not read 1 (EC-1): <action>` and no `unknown: none`, and an export `unknowns`
  entry whose `reason` is `null`; with an EC-2 `unknown` for `tier-not-run` beside it, its Notes,
  its entry, the count and the Outcome naming both: the `tier-not-run` line first, then the
  `state not read` line. With a team vocabulary adding the Kind `gate` and EC-1 written `gate`
  with the State `met`: the outcome `not-assessed (EC-1 unknown)`, the criteria line counting EC-1
  as one unknown criterion, and the line `unknown: state not read 1 (EC-1): <the Kind's action>`;
  with the State `unknown` for `tier-not-run` instead: the `tier-not-run` line alone. With EC-1's
  Kind `gaet` or empty and no team vocabulary: the line with the Kind's action; with the Kind
  `criterion` and the State `not-fired`: the line with the State's action.
- The example with WV-2's Condition and Record `none`, `-`, `n/a` or `None`, its Approver `QA lead`
  and its Expiry `this-candidate`: exit 0, the line `waiver not valid: WV-2 (EC-2): incomplete
  (Condition, Record)`, and the outcome unchanged; with the Record `an email from the QA lead`:
  exactly one problem, R12 on WV-2.
- The example with a valid WV-3 over EC-6 added by hand, FU-2 made its `after-release` entry and the
  Outcome copied, S-7 left at `2 of 2`: exit 2, C12, in both modes; with S-7 `3 of 3`: exit 0 and
  `no-go (EC-2 decides; unknown: EC-3; waived: EC-5 by WV-1, EC-6 by WV-3)`. A no-test label
  added instead (Record `S-5, label on LIB-104`): exit 0, no C12. Waivers `- none`: exit 2, C12.
- The example with S-6 written `query:blocking-defects-open`, Use `other`, Count and Control
  empty: exit 1, with exactly three problems, R10 twice on S-6 and R21 on EC-4 (`S-6: control
  not given`); a `paste:` row the same way: exit 0, since a paste may be a document. An S-9
  `query:earlier-waivers` with the Use `history`, `4 of 4` and `returned`, and again a
  `query:deployments-lending` with the Use `deployment`, `1 of 1` and `returned`: exit 0; with its
  Count and Control empty, exactly two problems, R10 twice on S-9.
- The example with a team vocabulary adding the Waiver rule key `waivable`, EC-6's rule `waivable`
  and a WV-3 over EC-6 approved by `intern`: the line `waiver not valid: WV-3 (EC-6):
  rule-undefined`; with the rule `by intern`: EC-6 waived by WV-3.
- The example with EC-2 naming a WV-3 whose Record is `S-5, label on LIB-104` and whose Covers is
  `EC-2` alone: exactly one problem, R12 on WV-3, and the outcome unchanged; the Record naming
  `S-9`: R12 too; Covers `EC-2; CH-4`: exit 0, the label valid, and `not waived: EC-2: CH-2, CH-3,
  CH-5 in the scope of no valid waiver`.
- Plant H with a WV-4 over the whole of EC-1 beside the scoped WV-3, both named: `waived: EC-1 by
  WV-4`, and R23 on WV-4 alone; WV-3 over every gap of EC-2 beside a whole WV-4: `EC-2 by WV-3 and
  WV-4`.
- The example with EC-8 `fired` citing S-3 alone: no R21 problem, since S-3 is read `full` and the
  row cites no run, and exactly two problems, R3 and R23 on EC-8; with S-3 read `partial`, R21 on
  EC-8 too (`S-3: read partial`). EC-1 `not-met` citing `RUN-4; S-3` keeps its R21 problem.
- The report with one change above, with a RUN-2 on `B-1` that passed nothing (every result
  skipped, `0 of 0`, or `unknown 10`) and an EC-2 trigger `not-fired` citing it alone: exit 1,
  with exactly one problem, R21 on EC-2 (`RUN-2: no passed result`); with RUN-2's ten passes:
  exit 0 and `go`.
- The example with the flag item `unknown`: exit 1, with exactly one problem, R21 on EC-6
  (`net: flag unknown`); with EC-2 `not-met` citing CH-5 alone: exactly one problem, R21 on EC-2
  (`CH-5: unknown`), and citing CH-2 alone, a gap row whose verdict is known, none. The report
  with one change above, with a freeze EC-2 `fired` citing `range` and the Cut-off and CH-1's
  Late `unknown`: exactly two problems, R21 on EC-2 (`range: app Cut-off unknown`) and R23; with
  CH-1 `after-cut-off` and the Cut-off `r1`, R23 alone.
- The example with EC-4 `not-met` on S-6 read `could-not-read`, `not-opened` or
  `beyond-retention`: R21 on EC-4 (`S-6: read could-not-read`); with RUN-2 read `could-not-read`,
  R21 on EC-5 (`RUN-2: read could-not-read`); with S-6 read `full`, no R21.
- One change for each structure check R1 to R23, and `## Release` renamed (C4): each gives its exit
  code and its problem text.
- Every gate check and every other cannot-measure condition, at a planted report, invocation or
  vocabulary file, except C10: no input reaches it while the export code is right, so it guards the
  checker against its own mistakes.

A check never shown to fail has not been shown to work.

## The link test

The script tests include test-case-review's link test, unchanged in what it does
([The link test](../../test-case-review/references/checker.md#the-link-test)): it resolves the
heading behind every link in `SKILL.md` and in `references/*.md` whose target is a `.md` path with
a `#` fragment, outside fences and inline code spans, cross-skill links such as
`../../test-case-review/references/coverage.md#the-matrix` included, from the folder of the file
that holds the link as installed, and requires a heading whose slug equals the fragment. It asserts
that the number of links it resolved equals the number of `.md#` occurrences a plain count finds in
the same text, with fences and code spans removed, and that the number is above zero, and it fires
first at a planted link with a wrong fragment and at a planted link to a missing file, each named in
its failure. A second test keeps every inline code span of those files free of a closing bracket
followed by an opening parenthesis, fires first at a planted span, and asserts the number of spans
it read.
