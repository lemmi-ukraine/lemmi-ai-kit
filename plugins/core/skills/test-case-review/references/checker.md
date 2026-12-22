# Checker — the contract of scripts/check_case_review.py

Read Invocation, Exit codes, What it prints, The verdict and The export file at Steps 6 and 8, The
leak check at Step 5, and The hash at Steps 1 and 2 for a `file:` source, which `--hash <file>` of
this script hashes whole even when only part of it was read, at Step 4 for a case body, piped to
`--hash -`, and at Step 8 and on resume again, over the one scope Resume in
[gate.md](gate.md#resume) states; the other sections are the implementer's contract.

Contents:

- Invocation: the commands and their options
- Reading the file
- What looks like a finding
- Structure checks
- Gate checks
- Exit codes, and the conditions under which the checker cannot measure
- What it prints
- The verdict and the lines that travel with it
- The export file
- The leak check
- The hash
- The vocabulary file
- Fired at planted reports first
- The link test

`scripts/check_case_review.py` uses only the Python standard library. It reads the vocabularies from
`scripts/vocabulary.json` beside it, or from a team's copy (Invocation), reads the report, and never
writes to the report. The grammar it checks is section 3 of [report-format.md](report-format.md),
with the anchors and the closed values of sections 1 and 3 there; where that grammar leaves a reading
open, this file fixes it. It shares no code with requirements-review's checker and follows that
checker's contract (reading the file, exit codes, planted reports first) where this file does not
say otherwise.

## Invocation

The script needs Python 3.11 or newer. Run it from the project root, with every path relative to
it, so that no folder of the machine, such as a home folder that names a person, reaches the
export:

```text
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode structure "<report>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode gate --export "<export file>" "<report>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --hash "<file>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --hash -
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --leak-check
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --leak-check --input "<input file>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --leak-check --input-dir "<input folder>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --locate "<location>"
```

- `--mode` is required unless `--hash`, `--leak-check` or `--locate` is given. `--export` is
  required in gate mode, refused in structure mode, and may not name the report itself.
- `--hash` takes one path, or `-` for standard input, and no other option or report (The hash).
- `--leak-check` reads one JSON object from standard input or from the file `--input` names, or
  the plain text files of the folder `--input-dir` names, and takes no other option but
  `--show-text`, and no report (The leak check). `--input` and `--input-dir` go with `--leak-check`
  only, and never together. The input holds case text and the skill keeps no copies: through
  standard input it reaches no file; the folder, the route the skill uses, is made new and empty
  outside the project and the spec folder, read by one run, and deleted at once
  ([coverage.md](coverage.md#the-leak-check) tells how it is written without typing a case body
  again).
- `--show-text` goes with `--leak-check` only. A sequence or value line then shows the words it
  found in place of where they stand in the case, so its output holds case text; the skill runs
  the check without it.
- `--locate` takes one location as a sequence or value line prints it after the part,
  `words <first> to <last>` or `token <n>`, and that part on standard input, and no other option
  or report (The leak check).
- `--vocabulary <path>` names a vocabulary file in place of the header's and the shipped one; the
  tests use it to plant broken vocabularies. It goes with `--mode` only.

**Which vocabulary.** A team that needs a key the shipped file lacks keeps its own copy of
[vocabulary.json](../scripts/vocabulary.json) outside the plugin, because an edit inside the installed
plugin is lost at the next update, and names it in the Review header's `Vocabulary` field as a path
relative to the project root. When the header names one, the checker reads that file in both modes.
An empty `Vocabulary` counts as absent: no problem, and the file beside the script is read. A value
that is there is judged before it is opened: one that is not a one-line relative path (holding a
line break, starting with a drive, a root or `~`) is an R2 problem, and the checker reads the file
beside the script instead. `--vocabulary` overrides the header. Without either, the checker reads the file
beside the script. A file that is named and cannot be read is C3; when the header names a file
that does not exist, the path in the report is what is wrong, and it is corrected there.

- **Structure mode** (Step 6, and on resume of a report that has reached Step 6; a Step 5 draft is
  never run through it, [gate.md](gate.md), Resume) checks the grammar and every structure check
  below. Empty decisions are allowed. It prints the derived counts and a provisional verdict.
- **Gate mode** (Step 8) adds the gate checks. On exit 0 it writes the export file; on exit 1 or 2
  it writes nothing.

## Reading the file

1. Read the file as UTF-8; a leading byte-order mark is ignored. A line ends at a line feed, a
   carriage return, or both. Lines are numbered from 1.
2. **Fences.** A line whose first characters, after at most three spaces, are three or more
   backticks or tildes opens a fence. It closes at a line holding, after at most three spaces, the
   same character at least as many times and nothing else but trailing spaces; an unclosed fence
   runs to the end of the file. Fenced lines are never headings, fields, list items or table rows.
3. **Comments.** Outside fences, everything from `<!--` to the next `-->` is removed, across lines,
   before anything else is read, and line numbers do not change. An unclosed `<!--` runs to the end
   of the file.
4. **Headings** are ATX headings that start in the first column: one to six `#` characters and a
   space.
5. **Sections** start at a level-2 heading and end at the next level-1 or level-2 heading. Only the
   sections in the table under Sections in report-format.md are read, and of those not everything:
   the text between `## Findings` and its first finding heading, all of `## Done well`, and the lines
   of `## Sources` and `## Cases` outside their first table are ignored, as is any other section.
6. **Fields and list items.** A field is a line that starts in the first column with
   `- **<Name>:**`; a list item is any other line that starts in the first column with `- `. Each
   continues on the lines after it that are blank or indented by at least two spaces or a tab, and
   its value is built as report-format.md says (Sections): the lines joined with line breaks, their
   indentation removed, blank lines at the start and the end dropped. In Source notes, Not checked
   and Corrections, a field line is a list item whose text is `<Name>: <value>`; so is a field line
   in the Recheck whose name is neither `Checked` nor `Choice`.
7. **Tables.** A table is a run of consecutive lines that each start with `|` in the first column.
   A row's cells are split at every `|` not preceded by a backslash, the empty cells before the
   first pipe and after the last are dropped, each cell is trimmed, and `\|` in a cell becomes `|`.
   The first row is the header, matched cell by cell against the grammar's exact names; the second
   is a delimiter row, whose cells hold only `-` and `:`; every further row is an entry with as many
   cells as the header. In `## Sources` and `## Cases` the section's first table is read. In
   `## Baseline` and `## Coverage` the fields come first, and the first line starting with `|` opens
   the table, which ends at the first line that does not start with `|`; after it, any non-blank
   line is a stray. `## Parked` and `## Earlier findings` hold exactly one table or exactly the item
   `- none`; any other non-blank line there is a stray.
8. **Strays.** In a section of fields, items or a table (every named section but Done well, and the
   lines of Sources and Cases inside their table), any other non-blank line is a stray: one problem
   under that section's structure check. A fence opened on a line indented by two or three spaces
   while a field or list item is open belongs to that value, every fenced line with it. Any other
   fence ends the open value and is one stray, however many lines it holds, so a heading inside it
   is never seen.

## What looks like a finding

- Inside `## Findings`, every heading of level 3 or deeper is a finding heading. One that is not
  level 3, or does not parse, is cannot-measure condition C6. A heading parses when its text, split
  on `|` and trimmed, has three or four parts, the first is an id (`F-` or `P-` and a number from 1
  without leading zeros), and the fourth, when present, is not empty. An unknown criterion or
  severity, or an id used twice, parses and is a structure problem (R10).
- Outside `## Findings`, a heading of any level whose text begins with `F-` or `P-` and a digit is
  a misplaced finding: C6 again.

A finding is its heading and the lines up to the next heading.

## Structure checks

Each failed check is one problem, printed with the line where its field, item, row or heading
starts. Where report-format.md states a rule, the check holds that rule; the summary below names
which check owns which part.

- **R1. Sections.** Each required section is present. `## Earlier findings` is present when the
  header's `Iteration` is 2 or more and absent when it is 1 (not judged when `Iteration` is not
  valid). `## Recheck` is required only by G2.
- **R2. The Review header.** Each field of The Review header is present once with a valid value,
  `Vocabulary` excepted, and the section holds no stray and no list item. `Designed from` equals the
  Reference of the `main` Sources row; `Earlier review` is `none` exactly when `Iteration` is 1;
  `Structure`, when not `none`, is an `S-` id of the register. A `- **Name:**` line with an unknown
  name is a problem here, in the Baseline, in the Coverage, in the Recheck and in a finding.
- **R3. The Sources table.** The header cells and a delimiter row; each row valid (The Sources
  table); ids unique; exactly one `main` row; the pairing of the kind `verbal`, the tier `verbal`
  and the status `relayed`; no `image` tier; Notes where required. A Reference is
  `<kind>:<value>` for a `source_kinds` key whose `takes_value` is true, and the key alone for one
  whose `takes_value` is false.
- **R4. Source notes.** The item `- none` alone, or items that each start with an existing `S-` or
  `RC-` id; no stray.
- **R5. The Cases table.** The header cells, a delimiter row and at least one row; each row
  valid (The Cases table): `RC-` ids unique; `Case` not empty, without whitespace, unique; `Suite`
  not empty; `Kind`, `Status` and `Read` keys; `Version read` `rev:<value>`, `updated:<value>` or
  `none`; `Hash` `hash:` and 12 lowercase hex characters when Read is `full`, `partial` or
  `unchanged`, and `none` when it is `listed` or `could-not-read`; `unchanged` only when `Iteration`
  is 2 or more; Notes where required.
- **R6. The Baseline.** `State` is a `baseline_states` key, and the fields its state needs are
  present and valid while no other baseline field is (The Baseline section). `Leak check` fits the
  state: `built` needs `clean` or `explained`, and `not-blinded` needs `leak` or `not-run`, which
  also records a reader the person knowingly let see the cases, its detail saying so; one problem
  for a mismatch, and one for `explained` with no detail after its comma, because the detail is
  where each hit and its derivation are written down. `all-rejected` holds at least one `D-`
  entry. Each line of `Discarded`, unless it is `none`, is one entry, so an entry cannot wrap: a
  `D-` id not used before in it, a space, a `discard_reasons` key, a colon and a detail that is not
  empty. `Requirement ids` entries are `S-<n> <place>` with an `S-` id of the register and a place
  (a part of an id is a place too: `S-1 UC-01 flow A2`), none twice. The condition table is
  present in the states `built` and `not-blinded` and absent in the others; it has its header
  cells, a delimiter row and at least one row; each row is valid (The Baseline section), its
  `Requirement` equal to an entry of `Requirement ids`, its `Quote` exactly one source quote entry.
- **R7. The Coverage.** The section's form fits: `Control` and the matrix when the Baseline State is
  `built` or `not-blinded` and at least one `active` case row is read `full`, `partial` or
  `unchanged`; otherwise the single item `- not measured`. `Control` is a `control_results` key that
  fits the matrix. The matrix has its header cells and a delimiter row; each condition-table id
  appears in exactly one row and no other id appears; each row's cells fit its state (The Coverage
  section), including the `Annotation` forms, each of them, `accepted` too, only on a `not-covered`
  row; each id in `Finding` is a finding whose `Condition` lists the row's id and whose form is
  `proposal` or `question`; `not-covered` only while every `active` case row is read `full` or
  `unchanged`, `not-checked` only while one is not; a `not-covered` row of a `high` band condition
  names only `blocker` findings, unless it is annotated `accepted`: the artifact records that gap as
  accepted, and its finding is the question whether that still holds, `minor` off every critical
  step and `major` on a touched one, where it carries the step: there R12's `major` floor for
  every finding with a `Step` is the whole rule the checker holds.
- **R8. Parked.** `- none` exactly when no case row has a parked Status; otherwise the table, with
  one row per parked case row and no other, each row valid; a row whose trigger state is `none` or
  `fired` is cited in the `Case` of at least one finding under the criterion `parking`.
- **R9. Earlier findings.** The table or `- none`; each row valid (Earlier findings): ids `F-` or
  `P-`, unique; `Title` not empty; `State` an `earlier_states` key; `Evidence` one or more case quote
  entries and nothing else for `fixed`, not empty for `partly-fixed` and `no-longer-applicable`.
- **R10. Finding headings.** Each finding heading has a unique id, a `criteria` key and a
  `severities` key. When `## Earlier findings` holds a table, each finding whose id is not greater
  than the largest earlier id of its prefix is one problem.
- **R11. Finding fields.** Each finding's fields have known names, appear at most once and in
  order, are present or absent as the field table in report-format.md says (by the anchor, the
  criterion, the severity and the form), and are not empty where required. A stray inside a finding
  (a paragraph, `- **Decision**:` with the colon outside the bold, a fence opened in the first
  column, a table written in the first column) is a problem.
- **R12. Field values.** Each field value is valid (Field values in report-format.md), and every
  rule under Rules across fields holds. In structure mode only, a quote tagged `missing` in a finding
  not declined is a problem unless the Recheck marks its row `changed`. Gate mode leaves the tag to
  G4, which judges the approved findings, the only ones exported.
- **R13. Findings and the matrix.** Each condition a finding's `Condition` lists has a matrix row
  that is `partial` or `not-covered` and names that finding in its `Finding` cell. Without a matrix
  (the item `- not measured`), no finding has the criterion `coverage`, because coverage was not
  measured; a finding under another criterion may still list condition-table ids in `Condition`.
- **R14. Not checked and Corrections.** List items only, at least one, with `none` only alone.
- **R15. The Recheck,** when present: `Checked` starts with a valid date no earlier than the review's
  `Date`; each item names an existing `S-` or `RC-` id, no id twice, with a `recheck_states` key that
  fits its row (The Recheck in report-format.md): a source read during the review takes
  `unchanged`, `changed` or `read-failed`, a case read during the review those or `removed`, and
  the problem names the states the row takes; `Choice`, when present, is a `recheck_choices` key;
  no stray. In an item, the state is the text after the colon up to the first comma, trimmed.
  A row whose kind or Read is not a key is R3's or R5's problem, and its state is not judged. A
  `Checked` that is present but not valid still counts as set for G2.
- **R16. Carried findings.** A finding's `Earlier`, when present, is exactly one `F-` or `P-` id,
  the `Finding` of a row of the Earlier findings table whose `State` is `not-fixed` or
  `partly-fixed`. Each such row is named by exactly one finding: a row no finding names, a row two
  findings name, an id that is no row, a row in the state `fixed` or `no-longer-applicable`, and an
  `Earlier` in a report with no table (a first review, or the item `- none`) are one problem each.
  The carried finding is a new finding: R10 numbers it above every earlier id, and its severity,
  anchor and quotes are this report's.

Quote entries outside findings (the condition table, the matrix, the Earlier findings) are judged by
the check that owns their table: the id names an existing row of the right register (`S-` in the
condition table, `RC-` in the matrix and the Earlier findings), `repeated` needs `before` or `after`,
and `missing` is a problem in both modes unless the Recheck marks that row `changed`.

Two readings hold across the checks:

- A value made of entries is split at every separator: `;` in `Case`, `Source`, `Requirement ids`,
  `Critical steps` and between quote entries in a cell; `,` in `Condition`, `Change type`,
  `House standard`, `Destination`, `Missing`, the matrix's `Finding` and a `parked:` annotation. An
  `accepted:` annotation is split at its last `,` only: the artifact's row before it, which may
  hold commas, and the accepting role after it, neither empty.
  Quote entries are matched by their form (`<id>: "<text>"`, optional `before` and `after`, the tag
  in brackets), so a separator inside the quoted text does not split an entry, and a cell that
  holds anything but entries and separators is a problem.
- `Step` and the steps of `Critical steps`, and a condition's `Requirement` and the entries of
  `Requirement ids`, are compared after every run of whitespace, line breaks included, becomes one
  space, and with case ignored.

## Gate checks

Every structure check, plus:

- **G1.** Every finding has a decision; the problem lists every undecided id, in report order:
  `Findings: undecided: F-4`.
- **G2.** When at least one finding is approved, `## Recheck` is present, `Checked` is set, every
  Sources row has exactly one item, and so has every case row an approved finding cites in `Case`,
  in a `Quote` entry or in `Location`. A row has its item when an item names it, whatever its
  state: a state that is not a `recheck_states` key is R15's problem alone, so no row is reported
  twice.
- **G3.** When an approved finding cites (in `Case`, `Source`, a `Quote` entry or `Location`) a row
  checked `changed`, `read-failed` or `removed`, `Choice` is set; the problem names each such
  finding.
  `review-again` is a problem whenever a finding is approved: the person chose to review those rows
  again before export.
- **G4.** An approved finding with a quote tagged `missing` is a problem unless that quote's row is
  checked `changed` and `Choice` is `continue`. The message reads "fix the quote (its decision is
  then cleared and the person decides it again) or ask the person to decline it" when the row is
  not checked `changed`.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | Clean. Structure mode: every structure check holds. Gate mode: every check holds and the export file is written; with no finding approved it prints "nothing to export". A report that declares 0 findings and holds 0 is complete. `--hash`: the marker is printed. `--leak-check`: no leak was found. `--locate`: the words or the token are printed |
| 1 | Problems, each printed on its own line. `--leak-check`: at least one leak, each printed |
| 2 | Cannot measure: the checker cannot tell whether the report is good, and that is never a pass |

Exit 2 takes precedence over exit 1. Its conditions:

- **C1.** The invocation is wrong: no report path, no mode or an unknown one, `--export` missing in
  gate mode or given in structure mode, `--export` naming the report itself, `--hash`,
  `--leak-check` or `--locate` given with another option or a report (`--leak-check` takes
  `--input` or `--input-dir`, and `--show-text`), a `--locate` location of neither form or with a
  number 0, `--input`, `--input-dir` or `--show-text` without `--leak-check`, `--input` and
  `--input-dir` together, `--vocabulary` without `--mode`, or an option that takes a value given
  twice (a second `--input`, say), whose last value would otherwise win silently.
- **C2.** The report cannot be read: it is missing, is not a file, or is not UTF-8. With `--hash`,
  the file it names cannot be read, or `-` finds nothing on standard input once the trailing
  newlines are removed. With `--leak-check --input`, the file it names cannot be read; with
  `--input-dir`, the folder it names is missing or is not a folder, or a file in it cannot be read.
  With `--locate`, standard input holds nothing once whitespace is removed, or is not UTF-8.
- **C3.** The vocabulary file is broken (The vocabulary file lists how). Stop, quote the line to the
  person, and edit nothing outside the spec folder: a broken vocabulary is never fixed by editing
  the installed plugin, and a team's copy is fixed by its owner. The exception is a file the Review
  header names that does not exist: ask the person for the right path, correct `Vocabulary`, and
  run again.
- **C4.** `## Review` is missing, or `Findings declared` is missing or not a whole number.
- **C5.** The declared count differs from the number of `F-` findings parsed.
- **C6.** A heading looks like a finding and does not parse, or is misplaced.
- **C7.** A section in the table under Sections in report-format.md appears more than once.
- **C8.** In gate mode, an approved finding reaches no destination group and not the agenda. It is
  the checker's own invariant, checked only when the export would be written, so a destination that
  is not valid is an R12 problem, never C8. Stop, quote the line, edit nothing outside the spec
  folder.
- **C9.** In gate mode, the export file cannot be written: its folder is missing, the path is a
  folder, or the write is refused. Stop, quote the line, edit nothing outside the spec folder.
- **C10.** `--leak-check`: standard input, or the `--input` file, is not one JSON object of the
  shape under The leak check (not JSON, not an object, a key missing or of the wrong type, `format`
  not 1); or the `--input-dir` folder is off its layout: `reader-input.txt` or `reply.txt` missing,
  `cases/` missing or empty, an entry of `cases/` that is not a file named `RC-<n>.txt`, a case
  file whose first line holds no id, a file that is not UTF-8, or a line of `earlier-ids.txt` that
  holds more than one id.
- **C11.** `--leak-check`: there is nothing to scan: `baseline` (`reply.txt`) is empty or only
  whitespace, or `cases` is an empty list.
- **C12.** `--locate`: the location is not in the text on standard input: its last word or its
  token lies past the text's last one, or its first word comes after its last. The text piped is
  then not the part the leak check read, so no word is printed.

## What it prints

To standard output, in this order:

```text
mode: <structure or gate>
findings: declared <n>, parsed <n>, person <n>
severity: blocker <n>, major <n>, minor <n>
state: undecided <n>, declined <n>, open <n>, answered <n>
provenance: review <n>, baseline <n>, person <n>
cases: listed <n>, read in full <n>, partly read <n>, unchanged <n>, listed only <n>, could not read <n>; parked <n>; automated <n>
baseline: <the baseline line>
coverage: <the coverage line>
control: <the control line>
earlier: <the earlier line>
duplicates: <the Duplicate scan field>
verdict (provisional): <key> <detail>
not checked: <item>
problems: <n>
problem: line <n>: <id or section>: <what is wrong>
criteria: <key> approved <n> declined <n>; <key> approved <n> declined <n>
export: <path>
```

For the example report in structure mode, that is:

```text
mode: structure
findings: declared 7, parsed 7, person 0
severity: blocker 2, major 3, minor 2
state: undecided 7, declined 0, open 0, answered 0
provenance: review 3, baseline 4, person 0
cases: listed 8, read in full 8, partly read 0, unchanged 0, listed only 0, could not read 0; parked 1; automated 1
baseline: built (some independence); leak check clean
coverage: 3 of 7 detailed conditions covered under 5 requirement ids (5 stated, 2 derived); partial 2; not covered 2 (parked 0, blocked 1, accepted 0); not checked 0; rejected 2
control: not required (a condition is partial, not covered or not checked)
earlier: none
duplicates: Loans/Renewal and the related suite Loans/Holds that S-4 names: 21 titles listed, 2 pairs compared body to body; a pair whose titles differ can be missed
verdict (provisional): needs-rework (blockers: F-1, F-2)
not checked: none
problems: 0
```

For the same report with the Recheck shown in report-format.md, F-1, F-2 and F-6 approved and the
rest declined, gate mode, run from the project root with the paths of the example under The export
file, prints:

```text
mode: gate
findings: declared 7, parsed 7, person 0
severity (approved): blocker 2, major 1, minor 0
state: undecided 0, declined 4, open 3, answered 0
provenance: review 3, baseline 4, person 0
cases: listed 8, read in full 8, partly read 0, unchanged 0, listed only 0, could not read 0; parked 1; automated 1
baseline: built (some independence); leak check clean
coverage: 3 of 7 detailed conditions covered under 5 requirement ids (5 stated, 2 derived); partial 2; not covered 2 (parked 0, blocked 1, accepted 0); not checked 0; rejected 2
control: not required (a condition is partial, not covered or not checked)
earlier: none
duplicates: Loans/Renewal and the related suite Loans/Holds that S-4 names: 21 titles listed, 2 pairs compared body to body; a pair whose titles differ can be missed
verdict: needs-rework (blockers: F-1, F-2)
not checked: none
problems: 0
criteria: coverage approved 1 declined 1; traceability approved 0 declined 1; requirements approved 0 declined 1; oracle approved 1 declined 0; duplicate approved 0 declined 1; exposure approved 1 declined 0
export: .specs/loan-renewal/reviews/test-case-review-2026-12-03-export.json
```

- Every count is derived from the parsed report. `parsed` counts `F-` findings and `person` counts
  `P-` findings; severity, state and provenance count both, keys in vocabulary order. The `cases:`
  line counts the case register's rows: `listed` all of them, then each Read key, then the rows
  with a parked Status and the rows of Kind `automated`.
- The severity line counts every finding in structure mode, under `severity:`. Gate mode counts only
  the approved findings and labels the line `severity (approved):`, so its numbers match the
  export's `severity`.
- `duplicates:` is the header's `Duplicate scan`, its lines joined with one space, or `not given`.
  The checker does not derive it: it is the scan surface the reviewer reports, printed so that it
  travels with the counts.
- One `not checked:` line per item, or the single line `not checked: none`. An item that wraps is
  printed on one line, its lines joined with one space.
- One `problem:` line per problem, after `problems:`, in line order, with line 0 where no line
  applies. A problem in one entry of `Quote` or `Discarded`, which hold one entry per line, names
  that entry's own line.
- Gate mode prints `verdict:` without "(provisional)", and only when the gate passes: on exit 1 or 2
  the line reads exactly `verdict: none (the gate did not pass)`. It also prints two last lines that
  structure mode omits: `criteria:`, with each criterion that has findings, in vocabulary order, or
  `criteria: none`; and `export: <path>` on exit 0, `export: nothing to export` on exit 0 with no
  finding approved (the file is still written), or `export: not written` on exit 1 or 2.
- On exit 2, one `cannot measure: <condition>: <what was found>` line per condition comes first,
  then whatever else could still be printed: nothing more after C1, C10, C11 or C12, or after a
  C2 of `--hash`, `--leak-check` or `--locate`, and only the `mode:` line (in gate mode also
  `export: not written`) after a report's C2 or a C3. A C3 line names where the vocabulary came
  from: `cannot measure: C3: the vocabulary from <origin>: <what was found>`.
- Standard error carries one line once the report and the vocabulary are read, the scan surface:
  `read: <report>, <n> lines; vocabulary: <file>, from <origin>`. The origin is `--vocabulary` or
  `the Review header`, with the file named by the path as given, or `the file beside the script`,
  with the file named `vocabulary.json` alone, because its full path names the machine's folders.
  A C3 line about a file that cannot be read as JSON or has no `vocabularies` object names that
  file by the path the checker opened, the shipped file's full path included; any other names the
  list it is about.

The skill quotes these lines as printed and never recounts them.

## The verdict and the lines that travel with it

The counted findings are the approved ones in gate mode, and in structure mode every finding not
declined, which makes that verdict provisional. A carried finding (R16) counts like any other.

<!-- vocabulary: verdicts -->
| Key | When | Printed detail |
|---|---|---|
| `needs-rework` | At least one counted finding is a `blocker` | Every counted blocker id in report order: `(blockers: F-1)`, `(blockers: F-1, F-2)` |
| `ready-after-fixes` | No counted blocker, and at least one counted `major` | `(<n> major, no blocker)` |
| `unconfirmed` | No counted blocker or major, and not everything was checked | `(no blocker or major; not everything was checked)` |
| `ready` | No counted blocker or major, and everything was checked | `(no blocker or major; everything listed was checked)` |

Not everything was checked when the not-checked list has an item, when the coverage line reads
`not measured` or `unknown`, or when the control line reads `all covered: not trusted` or `unknown`.
The verdict is advisory and for the person; the coverage line travels beside it, and no coverage
share decides it: a gap counts through its finding's severity.

**The baseline line**, from the Baseline section:

| State | Baseline line |
|---|---|
| `built` | `built (<independent or some independence>); leak check <clean or explained>`, with `independence not given` in the brackets when `Independence` is missing or not a key |
| `not-blinded` | `not blinded (leak check <leak or not-run>); its conditions are not independent evidence` |
| `all-rejected` | `every condition was rejected (<r> rejected)` |
| `not-measured` | `not measured: <Why not>` |
| `did-not-run` | `not built: <Why not>` |
| no valid State | `unknown: the Baseline section did not give a valid State` |

`<Why not>` reads `not given`, and so does the leak check's key, when the field is missing or not
valid; R6 reports the problem.

**The coverage line.** With `<m>` the condition table's rows, `<s>` and `<d>` those whose Class is
`stated` and `derived`, `<k>` the entries of `Requirement ids`, `<r>` the `D-` entries, `<c>`, `<p>`,
`<u>` and `<z>` the matrix rows whose State is `covered`, `partial`, `not-covered` and
`not-checked`, and `<x>`, `<y>` and `<w>` the `not-covered` rows annotated `parked:`, `blocked:`
and `accepted:`:

| When | Coverage line |
|---|---|
| State `built`, and the Coverage holds the matrix as R7 requires | `<c> of <m> detailed conditions covered under <k> requirement ids (<s> stated, <d> derived); partial <p>; not covered <u> (parked <x>, blocked <y>, accepted <w>); not checked <z>; rejected <r>` |
| State `not-blinded`, and the Coverage holds the matrix as R7 requires | `not measured: baseline not blinded; as information, <c> of <m> covered, partial <p>, not covered <u>, not checked <z>` |
| State `built` or `not-blinded`, and the Coverage holds `- not measured` as R7 requires | `not measured: no case bodies read` |
| State `all-rejected` | `not measured: every baseline condition was rejected` |
| State `not-measured` | `not measured: the baseline reader did not measure` |
| State `did-not-run` | `not measured: baseline not built` |
| No valid State | `unknown: the Baseline section did not give a valid State` |
| The Coverage's form does not fit (R7) | `unknown: the Coverage section does not fit the Baseline and the case reads` |

**The control line**, from `Control`:

| When | Control line |
|---|---|
| The Baseline State is not `built` (a `not-blinded` baseline included, whatever its `Control`), or the coverage line reads `not measured: no case bodies read` or `unknown` | `not applicable (coverage not measured)` |
| `not-required` | `not required (a condition is partial, not covered or not checked)` |
| `reported` | `all covered: trusted (the withheld case's condition came back not covered)` |
| `missed` | `all covered: not trusted (control missed)` |
| `not-run` | `all covered: not trusted (control not run)` |
| Missing, not a key, or not fitting the matrix (R7) | `unknown: the Coverage section did not give a valid Control` |

A `not-blinded` baseline still records its `Control`, and R7 judges it, but the line never reads
`trusted`: its coverage is not measured, so there is no measured coverage for the control to vouch
for.

**The earlier line:** `none` when `Iteration` is 1; otherwise `iteration <n>; fixed <a>, partly
fixed <b>, not fixed <c>, no longer applicable <d>`, counting the Earlier findings rows by State
(all zero for `- none`); `unknown: the Review header did not give a valid Iteration` when it is not
valid.

**The not-checked list** is, in this order:

1. The section's items other than `none`.
2. In register order, one item per source row whose Read is `could-not-read`
   (`<S-id> (<reference>): could not read`) or `not-opened` (`<S-id> (<reference>): not opened`).
3. In register order, one item per case row whose Read is `partial`
   (`<RC-id> (<case>): partly read`), `listed` (`<RC-id> (<case>): listed, body not read`) or
   `could-not-read` (`<RC-id> (<case>): could not read`).
4. When the condition table is present, one item per `Requirement ids` entry no condition names:
   `<entry>: no baseline condition`.
5. One item per matrix row whose State is `not-checked`:
   `<BC-id>: not checked: an active case is not read in full`.
6. One item per quote tagged `unchecked` in a counted finding: `<id>: quote in <row id> not looked
   for again`.
7. In gate mode, in register order (sources, then cases), one item per row checked `read-failed`:
   `<id> (<reference or case>): could not be read again before export`.

The baseline and the coverage never go in the not-checked list, so "baseline not built" is never
read as "no gaps": their lines travel with every verdict. Placement is judged only against a
declared structure: with `Structure` `none` there is nothing to judge it against, the header says
so, and it adds no item here. The duplicate scan's surface travels in the `duplicates:` line, so a
suite outside it adds no item either; only a suite inside Scope that the scan did not reach does.

## The export file

Written in gate mode on exit 0, as UTF-8 JSON with LF line ends on every system, to the `--export`
path. The example is the export of the example report with the Recheck shown in report-format.md,
F-1, F-2 and F-6 approved, and the rest declined, run from the project root with the report at
`.specs/loan-renewal/reviews/test-case-review-2026-12-03.md`.

```json
{
  "format": 1,
  "report": ".specs/loan-renewal/reviews/test-case-review-2026-12-03.md",
  "scope": "the suite Loans/Renewal, read through the test management system's read-only connector; bands: impact-only",
  "designed_from": "ticket:LIB-210",
  "slug": "loan-renewal",
  "date": "2026-12-03",
  "iteration": 1,
  "earlier_review": null,
  "checked": "2026-12-04 09:20",
  "choice": "continue",
  "verdict": {
    "key": "needs-rework",
    "blocking": ["F-1", "F-2"],
    "counted": 3,
    "baseline": "built (some independence); leak check clean",
    "coverage": "3 of 7 detailed conditions covered under 5 requirement ids (5 stated, 2 derived); partial 2; not covered 2 (parked 0, blocked 1, accepted 0); not checked 0; rejected 2",
    "control": "not required (a condition is partial, not covered or not checked)",
    "not_checked": []
  },
  "counts": {
    "findings": 7,
    "approved": 3,
    "declined": 4,
    "severity": {"blocker": 2, "major": 1, "minor": 0},
    "criteria": {
      "coverage": {"approved": 1, "declined": 1},
      "traceability": {"approved": 0, "declined": 1},
      "requirements": {"approved": 0, "declined": 1},
      "oracle": {"approved": 1, "declined": 0},
      "duplicate": {"approved": 0, "declined": 1},
      "exposure": {"approved": 1, "declined": 0}
    }
  },
  "sources": [
    {"id": "S-1", "reference": "ticket:LIB-210", "tier": "main", "version": "updated:2026-11-25T08:30Z", "read": "full", "recheck": "unchanged"},
    {"id": "S-2", "reference": "page:https://portal.example/pages/renewal-rules", "tier": "page", "version": "rev:7", "read": "full", "recheck": "unchanged"},
    {"id": "S-3", "reference": "verbal:product-owner, 2026-11-26, relayed by tester", "tier": "verbal", "version": "none", "read": "relayed", "recheck": "not-rechecked"},
    {"id": "S-4", "reference": "file:.ai/critical-journeys.md", "tier": "given", "version": "hash:3f9c2a71b0de", "read": "full", "recheck": "unchanged"}
  ],
  "cases": [
    {"id": "RC-1", "case": "QA-301", "suite": "Loans/Renewal", "kind": "concrete", "status": "active", "version": "updated:2026-11-20T09:12Z", "hash": "hash:a41c0e9b27d3", "read": "full", "recheck": null},
    {"id": "RC-2", "case": "QA-302", "suite": "Loans/Renewal", "kind": "concrete", "status": "active", "version": "updated:2026-11-21T14:05Z", "hash": "hash:5be8d1f04a62", "read": "full", "recheck": "changed"},
    {"id": "RC-3", "case": "QA-303", "suite": "Loans/Renewal", "kind": "concrete", "status": "active", "version": "updated:2026-11-21T14:40Z", "hash": "hash:c07f3a9e1d58", "read": "full", "recheck": null},
    {"id": "RC-4", "case": "QA-304", "suite": "Loans/Renewal", "kind": "concrete", "status": "active", "version": "updated:2026-11-22T10:01Z", "hash": "hash:19d6b2e8f0a4", "read": "full", "recheck": null},
    {"id": "RC-5", "case": "QA-305", "suite": "Loans/Renewal", "kind": "concrete", "status": "active", "version": "updated:2026-11-22T10:30Z", "hash": "hash:e2a95c7d4b10", "read": "full", "recheck": null},
    {"id": "RC-6", "case": "QA-306", "suite": "Loans/Renewal", "kind": "concrete", "status": "active", "version": "updated:2026-10-02T16:20Z", "hash": "hash:7c3e0f2a9b81", "read": "full", "recheck": null},
    {"id": "RC-7", "case": "QA-307", "suite": "Loans/Renewal", "kind": "concrete", "status": "not-built", "version": "updated:2026-11-26T11:00Z", "hash": "hash:0b8d4e6f2c97", "read": "full", "recheck": null},
    {"id": "RC-8", "case": "test_renewal_by_another_member_is_refused", "suite": "tests/lending", "kind": "automated", "status": "active", "version": "rev:4f2a9c1", "hash": "hash:d5f1a3c8e602", "read": "full", "recheck": null}
  ],
  "earlier": [],
  "destinations": [
    {
      "destination": "case:QA-302",
      "kind": "case",
      "value": "QA-302",
      "total": 1,
      "blocking": 1,
      "reviewed_against": ["S-1", "RC-2"],
      "findings": [
        {
          "id": "F-1",
          "criterion": "oracle",
          "severity": "blocker",
          "title": "The due date is checked against the table the renewal writes",
          "form": "proposal",
          "addressee": "case-author",
          "provenance": "review",
          "earlier": null,
          "cases": [{"id": "RC-2", "location": "expected result 2"}],
          "conditions": [
            {
              "id": "BC-3",
              "requirement": "S-1 criterion 2",
              "condition": "The renewal extends the current due date by the renewal period",
              "class": "stated",
              "technique": null,
              "quote": {"source": "S-1", "exact": "extends the current due date by the period", "before": null, "after": null, "check": "unique"},
              "band": "high",
              "state": "partial",
              "covering": [{"source": "RC-2", "exact": "the new due date equals the value in the loans table", "before": null, "after": null, "check": "unique"}],
              "missing": ["value"],
              "annotation": null
            }
          ],
          "sources": [{"id": "S-1", "location": "criterion 2"}],
          "anchor": {
            "type": "case",
            "quotes": [
              {"source": "RC-2", "exact": "the new due date equals the value in the loans table", "before": null, "after": null, "check": "unique"},
              {"source": "S-1", "exact": "extends the current due date by the period", "before": null, "after": null, "check": "unique"}
            ],
            "searched": null,
            "belongs": null,
            "location": null
          },
          "problem": "The expected due date is read from the table the case verifies, so the case passes whatever date the renewal writes there.",
          "table": null,
          "reason": "the expected value has no source of its own.",
          "misses": "a renewal to the wrong due date, because expected and actual come from the same table.",
          "step": null,
          "rule": null,
          "ask": "Replace expected result 2 with values taken from the loan and from criterion 2?",
          "proposal": "Expected result 2 reads: \"The loan page shows Renewals: 1 of 2 (criterion 3), and the due date stored for the loan is 15 December 2026, its due date of 1 December 2026 in precondition 3 plus the renewal period of 14 days in precondition 4 (criterion 2).\"",
          "rewrite": null,
          "note": null,
          "placement": "whole-item",
          "inline_quote": null,
          "changed": true,
          "not_rechecked": false
        }
      ]
    },
    {
      "destination": "suite:Loans/Renewal",
      "kind": "suite",
      "value": "Loans/Renewal",
      "total": 1,
      "blocking": 1,
      "reviewed_against": ["S-1"],
      "findings": [
        {
          "id": "F-2",
          "criterion": "coverage",
          "severity": "blocker",
          "title": "No case tries to renew after the hold notice is printed",
          "form": "proposal",
          "addressee": "qa-owner",
          "provenance": "baseline",
          "earlier": null,
          "cases": [],
          "conditions": [
            {
              "id": "BC-2",
              "requirement": "S-1 criterion 1",
              "condition": "A renewal after the hold notice is printed is refused",
              "class": "derived",
              "technique": "boundary: the first moment past the stated limit",
              "quote": {"source": "S-1", "exact": "until a hold notice is printed for it", "before": null, "after": null, "check": "unique"},
              "band": "high",
              "state": "not-covered",
              "covering": [],
              "missing": [],
              "annotation": null
            }
          ],
          "sources": [{"id": "S-1", "location": "criterion 1"}],
          "anchor": {"type": "condition", "quotes": [], "searched": null, "belongs": null, "location": null},
          "problem": "No case in scope renews a loan whose hold notice is printed, so the refusal is never checked.",
          "table": null,
          "reason": "BC-2 is High band and lies on a directly touched critical step.",
          "misses": "a renewal accepted after the hold notice is printed, which keeps the copy from the member waiting to pick it up at the desk.",
          "step": "Loan renewal, step 1",
          "rule": null,
          "ask": "Add a case for BC-2 to Loans/Renewal?",
          "proposal": "A new case in Loans/Renewal for BC-2, observed where the member sees the refusal and in the loan's status; test-planner designs it from criterion 1.",
          "rewrite": null,
          "note": null,
          "placement": "whole-item",
          "inline_quote": null,
          "changed": false,
          "not_rechecked": false
        }
      ]
    }
  ],
  "agenda": [
    {
      "id": "F-6",
      "criterion": "exposure",
      "severity": "major",
      "title": "A precondition holds a password",
      "form": "issue",
      "addressee": "case-author",
      "provenance": "review",
      "earlier": null,
      "cases": [{"id": "RC-2", "location": null}],
      "conditions": [],
      "sources": [],
      "anchor": {"type": "field", "quotes": [], "searched": null, "belongs": null, "location": "RC-2 preconditions, item 2"},
      "problem": "The item holds what looks like a working password for the staging librarian account.",
      "table": null,
      "reason": "anyone who can open the case can use it.",
      "misses": null,
      "step": null,
      "rule": null,
      "ask": "Please remove it from the case, have it rotated, and name where testers get the account instead.",
      "proposal": null,
      "rewrite": null,
      "note": null,
      "placement": "agenda",
      "inline_quote": null,
      "changed": true,
      "not_rechecked": false
    }
  ],
  "nothing_to_export": false
}
```

The rules behind the example:

- **Top level.** `report` is the report's path relative to the working directory, its parts joined
  with `/`, when the report lies under that directory, and otherwise the path as given. `scope`,
  `designed_from`, `slug` and `date` come from the Review header, `iteration` as a number, and
  `earlier_review` as given or `null` for `none`. `checked` and `choice` come from the Recheck, or
  `null`. `verdict` holds the verdict as printed, with `blocking` the counted blocker ids and
  `counted` the number of counted findings, and the baseline, coverage and control lines and the
  not-checked list, each without its label. `counts` is over every finding, with `severity` counting
  the approved ones and `criteria` each criterion that has findings, in vocabulary order. `sources`
  and `cases` hold every register row, `recheck` being the row's Recheck state or `null`. `earlier`
  holds one object per Earlier findings row (`id`, `title`, `state`, `evidence` as written or
  `null` when empty, and `quotes`, its parsed quote entries), or an empty list; it is filled
  whether or not a finding is approved, so a re-review with nothing approved still carries the
  rows its status note is written from. `nothing_to_export` is true when no finding is approved.
- **Groups.** One group per `case:`, `suite:`, `ticket:` or `page:` destination of an approved
  finding, in the order the destinations first appear in the report, read over every finding,
  declined and undecided ones included. `kind` and `value` split the destination at its first colon;
  `total` counts the group's findings and `blocking` its blockers; `reviewed_against` lists the
  register ids the group's findings cite (in `Case`, `Source`, a `Quote` entry or `Location`, and
  the quote and covering cases of each condition they list), sources first and then cases, each in
  register order. Findings whose destination is `discussion` go to `agenda`, and a finding with
  several destinations appears in each.
- **Order.** Within a group and in the agenda: by severity in vocabulary order, then `F-` before
  `P-`, then by number.
- **A finding.** Every field as parsed, multi-line values joined with `\n`, `null` for an absent
  field and an empty list for absent `cases`, `conditions`, `sources` or `quotes`; `earlier` is
  the id the finding's `Earlier` carries, or `null`. `cases` and `sources` hold one object per
  entry, `location` being `null` when the entry names no place.
  `conditions` holds each listed condition: its condition-table row (an empty `Technique` is
  `null`) and its matrix row (`state`, `covering`, `missing` as a list, `annotation` as written or
  `null`), or only the condition-table row, with `state`, `covering`, `missing` and `annotation`
  `null`, when there is no matrix. Each quote is an object with `source` (the row id), `exact`,
  `before`, `after` and `check`.
- **Placement.** In a `page:` group, `inline` when one of the finding's quotes comes from the
  source row whose Reference equals the destination, is tagged `unique`, and that row is checked
  `unchanged`; `inline_quote` is the index of the first such quote, counting from 0. Otherwise
  `whole-item`. Always `whole-item` in a `case:`, `suite:` or `ticket:` group, and `agenda` in the
  agenda.
- **Flags.** `changed` is true when the finding cites a row checked `changed` or `removed` (the
  row's own `recheck` tells the two apart); `not_rechecked` when
  it cites a row checked `read-failed`, or a `ticket`, `page` or `file` source or a case row checked
  `not-rechecked`. A paste or an agreement never sets it.
- **Never exported:** declined and undecided findings, `Decision`, `Private note` and `Answer`.
- **A file older than its report is stale.** A run that exits 1 or 2 writes nothing and leaves an
  export file from an earlier run as it was, so a file is current only when the latest gate run on
  the report as it stands exited 0 and wrote it. After any edit to the report, and on resume, run
  gate mode again before an export is shown or used.

## The leak check

`--leak-check` judges whether the baseline reader's output shows signals of the cases it was not
meant to see. It is partial by design: it catches only a leak that shows in the output, and the
prevention is the order of work and the inline input ([coverage.md](coverage.md)). It writes no
file. Standard input, or the file `--input` names, holds one JSON object:

```json
{
  "format": 1,
  "baseline": "the reader's reply, exactly as it returned",
  "reader_input": "everything passed to the reader: the brief's additions and the requirement text",
  "cases": [
    {"id": "QA-301", "title": "Member renews a borrowed copy before the notice is printed", "body": "the case's preconditions, steps and expected results as read"},
    {"id": "QA-307", "title": "Member renews some copies of a loan of several", "body": null}
  ],
  "earlier_ids": ["F-3", "BC-2"]
}
```

`format` is 1; `baseline` and `reader_input` are strings; `cases` is a list of objects, each with an
`id` (a string, not empty), a `title` (a string, possibly empty) and a `body` (a string, or `null`
when it was not read); `earlier_ids`, optional, is a list of strings: the ids an earlier report on
the same cases uses. Any other key is ignored.

The folder `--input-dir` names holds the same input as plain text files, so nothing is typed as
JSON:

```text
<input folder>/
  reader-input.txt   reader_input: the exact message the reader got
  reply.txt          baseline: the reply as it came back
  cases/RC-1.txt     one case per file, named by its RC- id: the first line the case's own id,
  cases/RC-2.txt       a space and its title; the rest of the file its body as read
  earlier-ids.txt    earlier_ids, optional: one id per line
```

Each file is read as UTF-8, a leading byte-order mark dropped. In a case file, CRLF and CR end a
line as LF does; the id runs to the first whitespace and the title is the rest of the first line,
possibly empty; a file with nothing after its first line has the body `null`. The cases are read
in the order of their `RC-` numbers. Blank lines of `earlier-ids.txt` are skipped. Any other file
beside these is ignored, while every entry of `cases/` must be a case file. A folder off this
layout is C10, as a malformed object is.

Words are the runs of letters and digits in a text, lowercased; tokens are the runs of characters
other than whitespace, with the punctuation `. , ; : ! ? ( ) [ ] { } " '` stripped from both ends,
and a run made only of that punctuation is no token. Both are numbered from 1 within the title or
the body that holds them: in the body "Re-check: shelf 598.20." the value is token 3, `598.20`,
while `598` is word 4, because `re` and `check` are words 1 and 2 and `shelf` word 3.
A signal leaks when it shows in `baseline` and does not show in `reader_input`: whatever also stands
in the reader's own input is no leak. The signals, with their starting values, not calibrated:

1. **A case id:** a case's `id` found in the text with no letter, digit, `-` or `_` directly before
   or after it.
2. **A title:** the words of a case title of 3 words or more, found as a consecutive word sequence.
3. **A sequence:** any 6 consecutive words of a case's title, or of its body, found as a consecutive
   word sequence. Title and body are read separately, so a sequence never spans the two. Sequences
   that leak from one title or body at consecutive word positions are one hit, one copied phrase
   for the person to rule: its line counts the words from the first sequence's first word to the
   last one's last word, and locates them by the part that holds them, `title` or `body`, and
   their numbers, `words <first> to <last>`, both ends included. With `--show-text` it shows the
   words instead, or past 12 words the first 6 and the last 6 with `...` between.
4. **A value:** a token of a case's title or body that holds a digit and is at least 4 characters
   long, found as a token. Its line locates it by its part and its number, `token <n>`, or with
   `--show-text` shows the token.
5. **A review id:** a token of the form `RC-<n>` or `BC-<n>`.
6. **An earlier id:** a token equal to one of `earlier_ids`.

Standard output: first `leak check (partial by design): clean` or
`leak check (partial by design): leak`; then one line per leaking signal, grouped in the order of the
list above and, within a group, in the order of `cases`, each distinct signal once, from the first
case that holds it; a text already reported in an earlier group (a case id that is also a value or
an earlier id) is not reported again. No line copies a sequence or a value from a case:

```text
leak: case id QA-302
leak: title of QA-302
leak: 6-word sequence from QA-305: body, words 3 to 8
leak: value from QA-302: body, token 7
leak: review id RC-3
leak: earlier report id F-3
```

and last the scan surface: `scanned: baseline <n> words; reader input <n> words; cases <n> (titles
<t>, bodies <b>); sequences of 6 words, titles of 3 words or more, values of 4 characters or more`,
with `<t>` the cases whose title is not empty and `<b>` those whose body is a string that is not
empty. Exit 0 when no signal leaks, 1 when one does, 2 under C1, C2, C10 or C11, printing only the
`cannot measure:` line. The skill first compares the `scanned:` counts with the case register
(`cases` with its rows, `bodies` with the rows read `full`, `partial` or `unchanged`), and on a
shortfall builds the folder again and reruns, never recording `clean`
([coverage.md](coverage.md#the-leak-check)); then it copies the first line's key into the
Baseline's `Leak check` field, with the scan surface as its detail where it helps.

A phrase of nine words that QA-305's body holds and the reply copies is one hit, not four:

```text
leak: 9-word sequence from QA-305: body, words 3 to 11
```

With `--show-text`, a sequence or value line shows what it locates, and every other line stays as
it is. For the six signals above, those two lines then read:

```text
leak: 6-word sequence from QA-305: the member receives the confirmation message
leak: value 598.20 from QA-302
```

`--locate` prints what a sequence or value line locates, so a hit's words are never counted by
hand. It takes the location the line prints after the part (`words 3 to 11`, `token 7`) and that
part on standard input, the title or the body as the slicing command appends it to the case file;
it reads the input as a case file is read (UTF-8, a leading byte-order mark dropped, a line end
whitespace like any other), counts words and tokens as above, prints the words, lowercased and
joined by one space, or the token, and exits 0. For a hit of up to 12 words that is the text
`--show-text` shows. A location the text does not hold is C12, an input that is empty once
whitespace is removed or is not UTF-8 is C2, and on exit 2 only the `cannot measure:` line is
printed, with no word of the text. It writes no file.

The checker skips no hit, because a rule for skipping would hide a real leak: it cannot tell a
signal that leaked from one the reader derived from its own input, such as the boundary just past a
limit the input states. The person rules each hit, shown with its likely origin, the hit's words
read in the case at the place its line names ([coverage.md](coverage.md#the-leak-check)). When
every hit is a derivation from the reader's input and the person confirms each, the field is
`explained`, with each hit and its derivation as the detail, and the state stays `built`. A check
that could not run (the input could not be built, or one rerun after fixing what the line named
still exited 2) is `not-run`, and the state is
`not-blinded`, as for `leak`. So is a reader the person knowingly let see the cases: the check has
nothing to show there, and the `not-run` detail says so.

## The hash

`--hash <file>` prints the file's version marker exactly as both registers write it: `hash:` and the
first 12 hex characters, lowercase, of the SHA-256 of its bytes, unchanged, and nothing else. It
prints the same marker as requirements-review's `--hash` for the same file. A file it cannot read is
C2. `--hash -` hashes the body on standard input after a leading UTF-8 byte-order mark is dropped,
and then CRLF and CR become LF and the trailing newlines are removed, so one case body piped two
ways (by a tool that writes the mark, or a shell that ends its lines with CRLF, with a trailing
newline added or not) has one marker. Nothing else is changed: interior blank
lines, spaces and leading newlines are part of the body. A body that is empty once those are
removed is C2, because an empty pipe more often means a failed read than an empty case.
Compute a `file:` source's marker with `--hash <file>`, and a case's `Hash` from the case body
exactly as the tool returned it, piped to `--hash -`, never written to a file and never reckoned by
hand. A case in a file is the block the case register's rule cuts
([intake.md](intake.md#the-case-register)): from its heading to the line before the next heading of
the same or a higher level, or to the end of the file, and a case in a table is its row's one line.

The one `file:` source not hashed whole is case-side shared text inside the reviewed file: its
marker is that of its named section, cut by the same rule and piped to `--hash -`, and its Notes
name the section, so a case edit elsewhere in the file leaves it unchanged. Step 8, a resume and a
re-review cut that section again and compare its piped marker; a section that can no longer be
found is `read-failed` at Step 8, and counts as moved in a re-review.

Every other recorded `file:` marker reads as unchanged when it equals either form of the file as it is now,
`--hash <file>` or the file piped to `--hash -`, at Step 8, at every resume, and when a re-review
compares the earlier report's markers, because a review may have recorded its sources piped; only
a marker that equals neither has moved. A marker recorded over part of a file equals neither, so
that source reads as changed once, and the whole-file marker takes its place: in its Recheck item
at Step 8, and in the re-review's own Sources row. When its Notes say only part of the file was
read, tell the person the old marker may have covered only that part, so the change it shows may
lie outside what the review read.

## The vocabulary file

`scripts/vocabulary.json` holds every closed vocabulary this skill uses, under `vocabularies`: a list
per vocabulary, each entry with a stable `key` and a display `label`, in display order (for
`severities` also the sort order), plus `scope`, `settled_by` and `anchors` on criteria,
`takes_value` on destinations, source kinds and version markers, and `prefix` on id prefixes. A
project may change labels, and add keys in its own copy; it never renames or removes a key, because
reports and the rules refer to keys.

The file is broken (C3) when it is missing or not JSON; has no `vocabularies` object; lacks a
vocabulary the grammar names, or holds one empty; has an entry without a string `key`, or a
key twice in one vocabulary; has a `criteria` entry whose `scope` is not `coverage`,
`requirements`, `case`, `suite` or `exposure`, whose `settled_by` is neither `text` nor `role`, or
whose `anchors` is not a non-empty list of `anchor_types` keys; has a `destinations`, `source_kinds`
or `version_markers` entry without a boolean `takes_value`, or an `id_prefixes` entry without a
string `prefix`; or lacks a key a rule names:

| Vocabulary | Keys the rules name |
|---|---|
| `criteria` | `coverage`, `traceability`, `requirements`, `duplicate`, `contradiction`, `chain`, `parking`, `placement`, `house`, `exposure` |
| `severities` | `blocker`, `major` |
| `forms` | `question`, `proposal`, `issue` |
| `anchor_types` | every key |
| `destinations` | `case`, `discussion` |
| `decisions` | `approve`, `decline` |
| `provenance` | `baseline`, `person` |
| `quote_checks`, `finding_states`, `verdicts`, `recheck_states`, `baseline_states`, `independence`, `leak_results`, `control_results`, `coverage_states`, `case_reads`, `earlier_states`, `house_standards`, `touches`, `source_kinds`, `read_statuses`, `version_markers`, `id_prefixes` | every key |
| `recheck_choices` | `continue`, `review-again` |
| `condition_classes` | `stated`, `derived` |
| `bands` | `high` |
| `annotations` | `parked`, `blocked`, `accepted` |
| `case_kinds` | `automated` |
| `case_statuses` | `active` |
| `trigger_states` | `none`, `fired` |
| `tiers` | `main`, `verbal`, `image` |

Each vocabulary is listed in exactly one table in this skill's references, marked by the comment
`<!-- vocabulary: <name> -->` on the line before the table, with its keys in backticks in the first
column, in the file's order. For `criteria`, the marked table also has the columns `Scope`,
`Settled by` and `Anchors` (anchor keys in backticks, separated by commas), and they match each
entry's attributes. A test compares every marked table with the file and fires first at a planted
extra key. A second test compares `change_types`, `touches`, `source_kinds`, `tiers`,
`read_statuses` and `version_markers` with requirements-review's vocabulary file, key by key and in
order, because both registers follow that skill's grammar: two copies of one fact. Other lists
carry the same keys in both skills today (`severities`, `forms`, `decisions`, `quote_checks`,
`finding_states` and `recheck_choices`) and no test pins them: they are this skill's own, they may
diverge, and a change to one here is not owed to the other. `recheck_states` has diverged already:
`removed` is this skill's own.

## Fired at planted reports first

Before its verdict on a real report is trusted, the checker is run on inputs whose right answer is
known, made from the examples in report-format.md:

- the example, unchanged, in structure mode: exit 0, printing the lines shown under What it prints;
- the example with the Recheck inserted before `## Done well`, F-1, F-2 and F-6 approved and the rest
  declined, in gate mode from the project root with relative paths: exit 0, printing the gate lines
  shown under What it prints and writing the export shown under The export file; given by its full
  path, the same `report`; run from a folder that does not hold it, `report` is the path as given;
- the same with every decision made but F-4's, in gate mode: exit 1, naming F-4;
- `Findings declared: 7` with F-4 deleted: exit 2, C5;
- a heading `### F-8 - coverage - minor` added before `## Not checked`: exit 2, C6;
- every finding removed, `Findings declared: 0`, the Baseline cut to `State: did-not-run`, a `Reader`
  and a `Why not`, and the Coverage cut to `- not measured`: exit 0 in structure mode, with
  `coverage: not measured: baseline not built` and
  `verdict (provisional): unconfirmed (no blocker or major; not everything was checked)`; in gate
  mode exit 0 with `export: nothing to export`;
- F-7 without its `Table`, F-6's `Destination` given a second entry `case:QA-302`, and the
  Baseline's `Leak check` changed to `leak`: exit 1, with exactly three problems;
- F-7's table moved to the first column: exit 1;
- the re-review in report-format.md (header `Iteration: 2` and `Earlier review` set, every `F-` id in
  the body raised by 8, the Earlier findings section added, and an `Earlier` field naming each
  not-fixed or partly-fixed row): exit 0, printing
  `earlier: iteration 2; fixed 2, partly fixed 1, not fixed 0, no longer applicable 1`; the same
  without raising the ids: exit 1, with one problem for each of F-1 to F-4;
- a re-review with one Earlier findings row in each state and an `Earlier` field carrying the
  not-fixed and the partly-fixed row: exit 0; then, one change at a time, an `Earlier` that is not
  one id, that names no row, a fixed row or a no-longer-applicable row, a row another finding
  carries, an `Earlier` removed so a not-fixed row has no finding, and an `Earlier` in a first
  review: each exit 1, with its R16 problem; and the same re-review with every finding declined, in
  gate mode: exit 0, `export: nothing to export`, and an export whose `earlier` holds the rows;
- the fill-in template's P-1, taken out of the comment and added before `## Not checked`: exit 0,
  with `person 1` in the findings line;
- RC-6's Read changed to `listed`, its Hash to `none` and a Note added: exit 1, with one problem for
  each `not-covered` row (BC-2 and BC-4), and the not-checked item
  `RC-6 (QA-306): listed, body not read`;
- F-2 turned into the `minor` question an accepted gap off a critical step takes (to `qa-owner`,
  without `Misses`, `Step` and `Proposal`, its Reason naming no touched step) and BC-2 annotated
  `accepted:` with the artifact's row and a role: exit 0, with `accepted 1` in the coverage line;
  the same with the role `none named`: exit 0; the same without the annotation: exit 1, R7's
  blocker problem; F-2 kept on the directly touched step (its `Step` and Reason kept) as the
  `major` question: exit 0; the same graded `minor`: exit 1, R12's `major` floor; `accepted:`
  with no role, an empty role or no row, or on a `partial` row: exit 1 each;
- one change for each structure check R1 to R16, and `## Review` renamed (C4): each gives its exit
  code and its problem text, among them S-2 checked `removed`: exit 1, R15 naming the three states
  a source takes;
- the example with its Recheck, RC-2 checked `removed` and F-1's quote from RC-2 tagged
  `unchecked`, in gate mode: exit 0, the not-checked item for that quote, the export's RC-2 row
  with the `recheck` `removed`, and F-1 and F-6 marked `changed` while F-2 is not; the same without
  `Choice`: exit 1, naming F-1 and F-6;
- the example with its Recheck in gate mode twice, the second run into another file, and again
  after an `Answer` is added to F-1: the same export bytes three times; with F-2 declined instead:
  other bytes;
- every gate check and every other cannot-measure condition, at a planted report, invocation,
  vocabulary file or leak-check input, except C8: no input reaches it while the export code is
  right, so it guards the checker against its own mistakes;
- `--hash` on a file whose SHA-256 is known: the marker the registers write, which R3 and R5 accept,
  for its bytes unchanged; requirements-review's `--hash` on the same file: the same marker;
  `--hash -` with one body in LF, CRLF and CR line ends, with and without trailing newlines: one
  marker, that of the body with LF ends and no trailing newline; the same body after a leading
  byte-order mark: the same marker, and a mark that is not leading is kept; and a body of nothing
  but line ends: exit 2 (C2);
- `--leak-check` on a clean input: exit 0; with each signal of the list above planted in `baseline`:
  exit 1, naming it; with the same signal also in `reader_input`: exit 0; the same object given
  through `--input`, and as the files of an `--input-dir` folder: the same lines, with and without
  `--show-text`; an `--input` file that is missing or is a folder: exit 2 (C2); a folder without
  `reader-input.txt` or `reply.txt`, with `cases/` missing or empty, or with each other departure
  C10 lists: exit 2 (C10); a blank `reply.txt`: exit 2 (C11); a folder that is missing: exit 2
  (C2); case files read in the order of their `RC-` numbers; a phrase of nine words copied from one
  body: one hit, not four, at words 3 to 11 and with none of its words in the line; a phrase that
  starts a body, one that ends it, one in a title and two apart, and a value in a title and in a
  body: each at its part and its number, counted in words for a phrase and in tokens for a value;
  with `--show-text`, the same hits as their words, one past 12 words as its first 6 and last 6;
  and `--show-text` without `--leak-check`: exit 2 (C1);
- `--locate` with a sequence line's location and its body piped, plain and with a leading
  byte-order mark and CRLF line ends: exit 0, the words `--show-text` shows for that hit; with a
  value line's location: the token; a location past the last word or the last token, or its first
  word after its last: exit 2 (C12); nothing but whitespace piped, or input that is not UTF-8:
  exit 2 (C2); word 0, a location of neither form, the part left in, or `--locate` with a report,
  `--hash`, `--leak-check`, `--mode` or a second `--locate`: exit 2 (C1); each on one line, with no
  word of the text.

A check never shown to fail has not been shown to work.

## The link test

The skill's script tests include one that resolves the heading behind every link in `SKILL.md` and
in `references/*.md` whose target is a `.md` path followed by `#` and a fragment, outside fences and
inline code spans (where such a pattern is an example, not a link), because the kit's isolation
test strips fragments and checks only that the file exists. For each link it resolves the path from
the folder of the file that holds it, opens the file, and requires a heading there whose slug equals
the fragment. A slug is made from the heading's text, outside fences, as a code host makes one: drop
the leading `#` characters and the space after them; drop the syntax of inline code, emphasis and
links, keeping their text; lowercase it; delete every character that is not a letter, a digit, a
space, `-` or `_`; turn each space into `-`; and when the same slug already stands earlier in the
file, append `-1`, `-2` and so on. The test asserts that the number of links it resolved equals the
number of `.md#` occurrences a plain count finds in the same text, fences and code spans removed, and
that the number is above zero; it fires first at a planted link with a wrong fragment and at a
planted link to a missing file, each named in its failure.

A second test keeps every inline code span of those files free of a closing bracket followed by an
opening parenthesis, because the kit's isolation test strips fences but not code spans, and reads
such a span as a link to a file that is not there. It fires first at a planted span, and it asserts
the number of spans it read.
