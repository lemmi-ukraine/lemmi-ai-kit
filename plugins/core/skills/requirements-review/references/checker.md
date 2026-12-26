# Checker — the contract of scripts/check_report.py

Read Invocation, Exit codes, What it prints, The verdict and The export file at Steps 5 and 7,
when you run the checker and quote its lines; the other sections are the implementer's contract.

Contents:

- Invocation: the commands and their options
- Reading the file: fences, comments, headings, sections, fields and list items
- What looks like a finding
- Structure checks
- Gate checks
- Exit codes, and the conditions under which the checker cannot measure
- What it prints
- The verdict: the verdict word, the probe line and the not-checked list
- The export file
- The vocabulary file
- Fired at planted reports first

`scripts/check_report.py` uses only the Python standard library. It reads the vocabularies from
`scripts/vocabulary.json` beside it, or from a team's copy (Invocation), reads the report, and never
writes to the report. The grammar it checks is section 3 of [report-format.md](report-format.md);
where that grammar leaves a reading open, this file fixes it.

## Invocation

Run it from the project root, with the report and the export file given by their paths relative
to it, so that no folder of the machine, such as a home folder that names a person, reaches the
export (The export file):

```text
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --mode structure "<report>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --mode gate --export "<export file>" "<report>"
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --hash "<file>"
```

`--mode` is required unless `--hash` is given. `--export` is required in gate mode, refused in
structure mode, and may not name the report itself.

**Which vocabulary.** A team that needs a key the shipped file lacks, such as another role, keeps
its own copy of [vocabulary.json](../scripts/vocabulary.json) outside the plugin, because an edit
inside the installed plugin is lost at the next update, and names it in the Review header's
`Vocabulary` field as a path relative to the project root, which is the working directory the
checker runs from. When the header names one, the checker reads that file in both modes, and the
printed commands stay as they are. It judges the value before it opens it: a value that is not a
one-line relative path is R2's problem in the report, and the checker reads the file beside the
script instead, so a value of the wrong shape never stops the run at C3. `--vocabulary <path>`
overrides the header; the tests use it to plant broken vocabularies. Without either, the checker
reads the file beside the script. The copy still needs every key the grammar names, and a file
that is named and cannot be read is C3; when the header names a file that does not exist, the
path in the report is what is wrong, and it is corrected there (C3, below). The scan line on
standard error says which file was read, and from where (What it prints).

**`--hash <file>`** prints the file's version marker exactly as the source register writes it,
`hash:` and the first 12 hex characters of the SHA-256 of its bytes, and exits 0; it checks no
report and takes no other option. Compute a `file:` source's marker with it when you read the file
and again at Step 7, never by hand. A file it cannot read is exit 2 (C2).

- **Structure mode** (Step 5, and on resume) checks the grammar and every structure check below.
  Empty decisions are allowed. It prints the derived counts and a provisional verdict.
- **Gate mode** (Step 7) adds the gate checks: every finding decided, the source check complete. On
  exit 0 it writes the export file; on exit 1 or 2 it writes nothing.

## Reading the file

1. Read the file as UTF-8; a leading byte-order mark is ignored. A line ends at a line feed, a
   carriage return, or both. Lines are numbered from 1.
2. **Fences.** A line whose first characters, after at most three spaces, are three or more
   backticks or tildes opens a fence. The fence closes at a line holding, after at most three
   spaces, the same character at least as many times, and nothing else but trailing spaces; an
   unclosed fence runs to the end of the file. Fenced lines are never headings, fields or list
   items.
3. **Comments.** Outside fences, everything from `<!--` to the next `-->` is removed, across lines,
   before anything else is read, and line numbers do not change. An unclosed `<!--` runs to the
   end of the file. This is how the report carries hints, such as the fill-in instructions, that
   the checker ignores.
4. **Headings** are ATX headings that start in the first column: one to six `#` characters and a
   space. An indented line is never a heading here, so a field's continuation cannot become one.
5. **Sections** start at a level-2 heading and end at the next level-1 or level-2 heading. Only the
   sections in the table under Sections in report-format.md are read, and of those not
   everything: the text between `## Findings` and its first finding heading, all of
   `## Done well`, and the lines of `## Sources` outside its first table are ignored, as is any
   other section, such as `## Probe merge`, which the skill writes and the checker does not
   require.
6. **Fields and list items.** A field is a line that starts in the first column with
   `- **<Name>:**`; a list item is any other line that starts in the first column with `- `. Each
   continues on the lines after it that are blank or indented by at least two spaces or a tab, and
   its value is built as report-format.md says (Findings: the fields): the lines joined with line
   breaks, their indentation removed, blank lines at the start and the end dropped. In Source
   notes, Not checked and Corrections, a field line is a list item whose text is
   `<Name>: <value>`; so is a field line in the Source check whose name is neither `Checked` nor
   `Choice`. In a section of fields or items (every named section but Sources and Done well), any
   other non-blank line is a stray: a problem under that section's structure check.
7. **Fences in a section of fields or items.** A fence opened on a line indented by two or three
   spaces, while a field or list item is open, belongs to that value, every fenced line with it,
   and the value goes on after the fence closes. Any other fence (opened in the first column or
   after one space, or with no field or item open) ends the open value and is one stray, however
   many lines it holds. A heading inside a fence is therefore never seen: before the first finding,
   in Done well and in an ignored section it is ignored, and inside a finding it is part of a
   field's value or of one stray.

## What looks like a finding

- Inside `## Findings`, every heading of level 3 or deeper is a finding heading. One that is not
  level 3, or does not parse, is cannot-measure condition C6. A heading parses when its text, split
  on `|` and trimmed, has three or four parts, the first is an id (`F-` or `P-` and a number from 1
  without leading zeros: Ids in report-format.md), and the fourth, when present, is not empty. So
  `F-01`, a heading written with dashes for pipes and an empty title are C6, while an unknown
  criterion or severity, or an id used twice, parses and is a structure problem (R6).
- Outside `## Findings`, a heading of any level whose text begins with `F-` or `P-` and a digit is
  a misplaced finding: C6 again.

A finding is its heading and the lines up to the next heading.

## Structure checks

Each failed check is one problem.

- R1. Each required section is present (`## Source check` only in gate mode, under G2).
- R2. Each Review field is present once with a valid value (`Vocabulary` may be absent, and when
  present is a relative path), and the section holds no stray and no list item. `Next activity` is
  required, because every severity is graded against it, and is a `next_activities` key, which a
  team's copy of the vocabulary may add to. A `- **Name:**` line with an unknown name is a problem
  here, in the Probe and in a finding.
- R3. The Sources table has the six header cells and a delimiter row; each row has six cells and
  valid values; ids are unique; exactly one row has the tier `main`, and `Item` equals its
  Reference; the pairing of the kind `verbal`, the tier `verbal` and the status `relayed` holds;
  no row has the tier `image`; Notes is present where required. A Reference is `<kind>:<value>` for
  a `source_kinds` key whose `takes_value` is true, and the key alone for one whose `takes_value` is
  false.
- R4. Source notes hold `- none` alone, or items that each start with an existing `S-` id, and no
  stray.
- R5. The Probe fields its State needs are present and valid, no other probe field is present, the
  section holds no stray and no list item, and the state agrees with the findings' provenance.
  Unless it is `none`, each line of `Discarded` is one entry, so an entry cannot wrap: a `D-` id not
  used before in it, a space, an `S-` id from the register, then detail.
- R6. Each finding heading has a unique id and a valid criterion and severity.
- R7. Each finding's fields have known names, appear at most once and in order, are present or
  absent as the field table says, and are not empty where required. A stray inside a finding (a
  paragraph, `- **Decision**:` with the colon outside the bold, a fence opened in the first
  column) is a problem.
- R8. Each field value is valid (Field values in report-format.md), and every rule across fields
  holds. In structure mode only, a quote tagged `missing` in a finding not declined is a problem
  unless the Source check marks its source `changed`: it is fixed before the report is shown. A
  declined finding is never exported, and fixing its quote would clear the decline, so its quote
  is left as found. Gate mode leaves the tag to G4, which judges the approved findings, the only
  ones exported.
- R9. Not checked and Corrections hold list items only, at least one, with `none` only alone.
- R10. The Source check, when present, has a valid `Checked`; each item names an existing `S-` id
  with a `recheck_states` key that fits its row, no id twice; `Choice`, when present, is a
  `recheck_choices` key; and the section holds no stray. A row of kind `ticket`, `page` or `file`
  whose Read is `full`, `partial` or `title-only` (read during the review, at Step 1 or later)
  takes `unchanged`, `changed` or `read-failed`, the last when its fresh read failed or could not
  be attempted; every other row (a paste, an agreement, a source never read: `not-opened` or
  `could-not-read`) takes `not-rechecked`, even when it still cannot be read. A row whose kind or
  Read is not a key is R3's problem, and its state is not judged. A `Checked` that is present but
  not valid, or earlier than the review's Date, is a problem here and still counts as set for G2.
  In an item, the state is the text after the colon up to the first comma, trimmed.

Two readings hold across the checks:

- A value made of entries is split at every separator: `;` in Source, Readings, Paths probed and
  Critical steps, `,` in Change type and Destination. No entry can hold its separator, so a reading
  that contains `;` fails.
- `Step` and the steps of `Critical steps` are compared after every run of whitespace, line breaks
  included, becomes one space, and with case ignored. Two steps of `Critical steps` that differ
  only so are one step named twice.

## Gate checks

Every structure check, plus:

- G1. Every finding has a decision; the problem lists every undecided id.
- G2. When at least one finding is approved, `## Source check` is present, `Checked` is set, and
  every register row has exactly one item.
- G3. When an approved finding cites a source checked `changed` or `read-failed`, `Choice` is set;
  the problem names each such finding. `review-again` is a problem whenever a finding is approved,
  even when none cites such a source: the person chose to review those sources again before export.
- G4. An approved finding with a quote tagged `missing` is a problem unless that quote's source is
  checked `changed` and `Choice` is `continue`. The problem names its case. Either the source is not
  checked `changed`: a quote missing from a source that did not change was never its text, and in a
  source that could not be read again it could not have been looked for (that quote is
  `unchecked`), so the message reads "fix the quote (its decision is then cleared and the person
  decides it again) or ask the person to decline it": a quote fixed after approval sends its
  finding back to Step 6. Or the source changed and `Choice` is not `continue`.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | Clean. Structure mode: every structure check holds. Gate mode: every check holds and the export file is written; with no finding approved it prints "nothing to export". A report that declares 0 findings and holds 0 is complete. With `--hash`: the marker is printed |
| 1 | Problems, each printed on its own line |
| 2 | Cannot measure: the checker cannot tell whether the report is good, and that is never a pass |

Exit 2 takes precedence over exit 1. Its conditions:

- C1. The invocation is wrong: no report path, no mode or an unknown one, `--export` missing in
  gate mode or given in structure mode, `--export` naming the report itself, `--hash` given with
  another option or a report, or an option that takes a value given twice, whose last value would
  otherwise win silently.
- C2. The report cannot be read: it is missing, is not a file, or is not UTF-8. With `--hash`, the
  file it names cannot be read.
- C3. The vocabulary file is broken: it is missing or not JSON, whether `--vocabulary` or the
  Review header names it; has no `vocabularies` object; lacks a vocabulary the references list (The
  vocabulary file), or holds one empty; holds a vocabulary missing a key the grammar names, such as
  `discussion` in `destinations`; has an entry without a string `key`, or a key twice in one
  vocabulary; has a `criteria` entry whose `settled_by` is neither `text` nor `role`, a
  `destinations`, `source_kinds` or `version_markers` entry without a boolean `takes_value`, or an
  `id_prefixes` entry without a `prefix`. Stop, quote the line to the person, and edit nothing
  outside the spec folder: a broken vocabulary is never fixed by editing the installed plugin, and
  a team's copy is fixed by its owner. The exception is a file the Review header names that does
  not exist: the report's path is wrong, so ask the person for the right one, correct
  `Vocabulary`, and run again.
- C4. `## Review` is missing, or `Findings declared` is missing or not a whole number.
- C5. The declared count differs from the number of `F-` findings parsed.
- C6. A heading looks like a finding and does not parse, or is misplaced (What looks like a
  finding).
- C7. A section in the table under Sections in report-format.md appears more than once.
- C8. In gate mode, an approved finding reaches no destination group and not the agenda. This is
  the checker's own invariant: failing it means the export would lose a finding, and nothing in the
  report fixes it. It is checked only when the export would be written, in gate mode with no
  problem and no other condition, so a destination that is not valid is an R8 problem, never C8.
  Stop, quote the line to the person, and edit nothing outside the spec folder.
- C9. In gate mode, the export file cannot be written: its folder is missing, the path is a folder,
  or the write is refused. Stop, quote the line to the person, and edit nothing outside the spec
  folder; the export file belongs in the report's own `reviews/` folder.

## What it prints

To standard output, in this order:

```text
mode: <structure or gate>
findings: declared <n>, parsed <n>, person <n>
severity: blocker <n>, major <n>, minor <n>
state: undecided <n>, declined <n>, open <n>, answered <n>
provenance: review <n>, probe <n>, both <n>, person <n>
probe: <the probe line>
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
findings: declared 5, parsed 5, person 0
severity: blocker 1, major 3, minor 1
state: undecided 5, declined 0, open 0, answered 0
provenance: review 3, probe 1, both 1, person 0
probe: probe merged: findings it found 2, gaps discarded 1; paths probed: full renewal granted; partial renewal of one copy; renewal over the limit
verdict (provisional): not-ready (F-2 blocks)
not checked: the operation sweep for loan periods: the person said periods are configured elsewhere
not checked: S-5 (page:https://portal.example/pages/renewal-faq): could not read
problems: 0
```

For the same report with the Source check shown in report-format.md, F-2 and F-5 approved and the
rest declined, gate mode, run from the project root with the paths of the example under The
export file, prints:

```text
mode: gate
findings: declared 5, parsed 5, person 0
severity (approved): blocker 1, major 1, minor 0
state: undecided 0, declined 3, open 2, answered 0
provenance: review 3, probe 1, both 1, person 0
probe: probe merged: findings it found 2, gaps discarded 1; paths probed: full renewal granted; partial renewal of one copy; renewal over the limit
verdict: not-ready (F-2 blocks)
not checked: the operation sweep for loan periods: the person said periods are configured elsewhere
not checked: S-5 (page:https://portal.example/pages/renewal-faq): could not read
problems: 0
criteria: completeness approved 1 declined 0; consistency approved 0 declined 1; unambiguity approved 0 declined 1; currency approved 0 declined 1; exposure approved 1 declined 0
export: .specs/partial-renewals/reviews/requirements-review-2026-12-02-export.json
```

- Every count is derived from the parsed report. `parsed` counts `F-` findings and `person` counts
  `P-` findings; severity, state and provenance count both, keys in vocabulary order.
- The severity line counts every finding in structure mode, under `severity:`. Gate mode counts
  only the approved findings, the ones its verdict and the export count, and labels the line
  `severity (approved):`, so its numbers match the export's `severity` and are never read as the
  whole report's.
- One `not checked:` line per item, or the single line `not checked: none`. An item that wraps is
  printed on one line, its lines joined with one space.
- One `problem:` line per problem, after `problems:`, in line order, with line 0 where no line
  applies. A problem names the line where its field, item, row or heading starts, except that a
  problem in one entry of `Quote` or `Discarded`, which hold one entry per line, names that entry's
  own line.
- Gate mode prints `verdict:` without "(provisional)", and only when the gate passes: on exit 1 or
  2 the line reads exactly `verdict: none (the gate did not pass)`, because the counted findings are
  final only then. It also prints two last lines that structure mode omits: `criteria:`, with each
  criterion that has findings, in vocabulary order, or `criteria: none`; and `export: <path>` on
  exit 0, `export: nothing to export` on exit 0 with no finding approved (the file is still
  written), or `export: not written` on exit 1 or 2.
- On exit 2, one `cannot measure: <condition>: <what was found>` line per condition comes first,
  then whatever else could still be printed: nothing more after C1, and only the `mode:` line (in
  gate mode also `export: not written`) after C2 or C3. A C3 line names where the vocabulary came
  from: `cannot measure: C3: the vocabulary from <origin>: <what was found>`.
- Standard error carries one line once the report and the vocabulary file are read, the scan
  surface: `read: <report>, <n> lines; vocabulary: <file>, from <origin>`. The origin is
  `--vocabulary` or `the Review header`, with the file named by the path as given, or
  `the file beside the script`, with the file named `vocabulary.json` alone, because its full path
  names the machine's folders. A C3 line about a file that cannot be read as JSON or has no
  `vocabularies` object names that file by the path the checker opened, the shipped file's full
  path included; any other names the list it is about. It is for whoever runs the checker by hand;
  the skill does not quote it.
- `--hash` prints one line, `hash:<12 hex characters>`, and nothing else; on exit 2, only its
  `cannot measure: C2:` line.

The skill quotes these lines as printed and never recounts them.

## The verdict

The counted findings are the approved ones in gate mode, and in structure mode every finding not
declined, which makes that verdict provisional. Gate mode prints its verdict only when the gate
passes (What it prints).

<!-- vocabulary: verdicts -->
| Key | When | Printed detail |
|---|---|---|
| `not-ready` | At least one counted finding is a `blocker` | Every counted blocker id in report order: `(F-2 blocks)`, `(F-2, F-7 block)` |
| `ready-with-questions` | No counted blocker, and at least one counted finding | `(<n> counted, none blocks)` |
| `unconfirmed` | No counted finding, and something was not checked | `(no finding; see not checked)` |
| `ready` | No counted finding, and nothing was left unchecked | `(no finding; everything listed was checked)` |

The probe line comes from the Probe section, with `<paths>` the paths probed joined by `; `, `<k>`
the number of findings with provenance `probe` or `both`, and `<d>` the number of discards: every
non-blank line of `Discarded`, or 0 when it is `none`. `<k>` counts findings, not gaps: one gap
can make several findings and several gaps can match one finding ([probe.md](probe.md), Merging),
so `<k>` and `<d>` need not add up to the gaps the probe reported; the Probe merge section maps
each gap.

| State | Probe line |
|---|---|
| `merged` | `probe merged: findings it found <k>, gaps discarded <d>; paths probed: <paths>` |
| `no-gaps` with control `reported` | `no gaps on the paths probed: <paths>` |
| `no-gaps` with control `missed` | `probe zero not trusted (the planted gap was missed); paths probed: <paths>` |
| `no-gaps` with control `not-run` | `probe zero not trusted (control not run); paths probed: <paths>` |
| `not-blinded` | `probe not blinded: its gaps were checked but are not independent evidence; paths probed: <paths>` |
| `not-measured` | `probe did not measure: <Why not>` |
| `did-not-run` | `probe did not run: <Why not>` |

Without a valid State the line reads `unknown: the Probe section did not give a valid State`, next
to the problem that says why.

The not-checked list is the section's items other than `none`, then, in register order, one item
per row whose Read is `could-not-read` (`<S-id> (<reference>): could not read`) or `not-opened`
(`<S-id> (<reference>): not opened`); then one per quote tagged `unchecked` in a counted finding
(`<id>: quote in <S-id> not looked for again`); then, in gate mode and in register order, one per
row checked `read-failed` (`<S-id> (<reference>): could not be read again before export`), which
R10 allows only for a ticket, page or file read during the review whose fresh read failed or could
not be attempted. A row checked `not-rechecked` adds no item: a paste or an agreement has no later
version to compare, and a row never read is listed already.

The verdict is advisory and for the person; authors never see its word ([gate.md](gate.md)). The
probe's absence does not change the word, because the probe is optional, but its line travels with
every verdict, so "probe did not run" is never read as "no gaps". For the same reason the probe
never goes in the report's Not checked section.

## The export file

Written in gate mode on exit 0, as UTF-8 JSON with LF line ends on every system, to the `--export`
path. The example is the export of the example report in report-format.md with the Source check
shown there, F-2 and F-5 approved, and the rest declined.

```json
{
  "format": 1,
  "report": ".specs/partial-renewals/reviews/requirements-review-2026-12-02.md",
  "item": "ticket:ABC-123",
  "slug": "partial-renewals",
  "date": "2026-12-02",
  "checked": "2026-12-03 10:15",
  "choice": "continue",
  "verdict": {
    "key": "not-ready",
    "blocking": ["F-2"],
    "counted": 2,
    "probe": "probe merged: findings it found 2, gaps discarded 1; paths probed: full renewal granted; partial renewal of one copy; renewal over the limit",
    "not_checked": [
      "the operation sweep for loan periods: the person said periods are configured elsewhere",
      "S-5 (page:https://portal.example/pages/renewal-faq): could not read"
    ]
  },
  "counts": {
    "findings": 5,
    "approved": 2,
    "declined": 3,
    "severity": {"blocker": 1, "major": 1, "minor": 0},
    "criteria": {
      "completeness": {"approved": 1, "declined": 0},
      "consistency": {"approved": 0, "declined": 1},
      "unambiguity": {"approved": 0, "declined": 1},
      "currency": {"approved": 0, "declined": 1},
      "exposure": {"approved": 1, "declined": 0}
    }
  },
  "sources": [
    {"id": "S-1", "reference": "ticket:ABC-123", "tier": "main", "version": "updated:2026-12-01T09:40Z", "read": "full", "recheck": "changed"},
    {"id": "S-2", "reference": "ticket:ABC-100", "tier": "parent", "version": "updated:2026-11-20T14:02Z", "read": "partial", "recheck": "unchanged"},
    {"id": "S-3", "reference": "page:https://portal.example/pages/renewal-rules", "tier": "page", "version": "rev:12", "read": "full", "recheck": "unchanged"},
    {"id": "S-4", "reference": "verbal:product-owner, 2026-11-28, relayed by tester", "tier": "verbal", "version": "none", "read": "relayed", "recheck": "not-rechecked"},
    {"id": "S-5", "reference": "page:https://portal.example/pages/renewal-faq", "tier": "page", "version": "none", "read": "could-not-read", "recheck": "not-rechecked"}
  ],
  "destinations": [
    {
      "destination": "ticket:ABC-123",
      "kind": "ticket",
      "value": "ABC-123",
      "total": 1,
      "blocking": 1,
      "reviewed_against": ["S-1", "S-3"],
      "findings": [
        {
          "id": "F-2",
          "criterion": "completeness",
          "severity": "blocker",
          "title": "The outcome of a partial renewal is stated nowhere",
          "form": "question",
          "addressee": "analyst",
          "provenance": "probe",
          "sources": [
            {"id": "S-1", "location": "acceptance criteria"},
            {"id": "S-3", "location": "section \"Renewal periods\""}
          ],
          "anchor": {"type": "absent", "quotes": [], "belongs": "S-1, after criterion 3", "image": null},
          "problem": "No source read says which copies a partial renewal covers, or what the member sees.",
          "readings": [],
          "table": null,
          "reason": "the partial renewal is the case this story adds.",
          "blocks": "test design: no expected result can be written for a partial renewal.",
          "step": "Renewal request, step 2",
          "ask": "For a renewal of some copies on a loan, which copies are renewed (those without a hold,\nthose the member picks, none), and what does the member see?",
          "proposal": null,
          "rewrite": null,
          "note": null,
          "placement": "whole-item",
          "inline_quote": null,
          "source_changed": true,
          "not_rechecked": false
        }
      ]
    }
  ],
  "agenda": [
    {
      "id": "F-5",
      "criterion": "exposure",
      "severity": "major",
      "title": "A page section holds a credential",
      "form": "issue",
      "addressee": "source-owner",
      "provenance": "review",
      "sources": [{"id": "S-3", "location": "section \"Sandbox access\""}],
      "anchor": {"type": "section", "quotes": [], "belongs": null, "image": null},
      "problem": "The section holds a working credential for the lending sandbox.",
      "readings": [],
      "table": null,
      "reason": "anyone who can open the page can use it.",
      "blocks": null,
      "step": null,
      "ask": "Please remove it from the page and have it rotated.",
      "proposal": null,
      "rewrite": null,
      "note": null,
      "placement": "agenda",
      "inline_quote": null,
      "source_changed": false,
      "not_rechecked": false
    }
  ],
  "nothing_to_export": false
}
```

Had F-1 been approved, it would also stand in a group for
`page:https://portal.example/pages/renewal-rules` with `"placement": "inline"` and
`"inline_quote": 1`, because its second quote comes from that page, is `unique`, and the page is
`unchanged`.

The rules behind the example:

- **Top level.** `report` is the report's path relative to the working directory, its parts
  joined with `/`, when the report lies under that directory (run from the project root, its path
  from the root, however it was given), and otherwise the path as given; `item`, `slug` and `date`
  come from the Review header; `checked` and `choice` from the Source check, or `null`; `verdict`
  as printed, with `blocking` the counted blocker ids and `counted` the number of counted
  findings; `counts` over every finding, with `severity` counting the approved ones and `criteria`
  each criterion that has findings, in vocabulary order; `sources` every register row, `recheck`
  being `null` without a Source check; `nothing_to_export` true when no finding is approved.
- **Groups.** One group per `ticket:` or `page:` destination of an approved finding, in the order
  the destinations first appear in the report, read over every finding, declined and undecided ones
  included. `kind` and `value` split the destination at its first colon; `total` counts the group's
  findings and `blocking` its blockers; `reviewed_against` lists the register ids the group's
  findings cite, in register order. Findings with the destination `discussion` go to `agenda`, and
  a finding with several destinations appears in each.
- **Order.** Within a group and in the agenda: by severity in vocabulary order, then `F-` before
  `P-`, then by number.
- **A finding.** Every field of the finding as parsed, multi-line values joined with `\n`; `null`
  for a field that is absent, an empty list for absent `quotes` or `readings`; `readings` as a list
  of objects with `label` and `text`; each quote as an object with `source`, `exact`, `before`,
  `after` and `check`.
- **Placement.** In a `page:` group, `inline` when one of the finding's quotes comes from the
  register row whose Reference equals the destination, is tagged `unique`, and that row is checked
  `unchanged`; `inline_quote` is the index of the first such quote, counting from 0. Otherwise
  `whole-item`. Always `whole-item` in a `ticket:` group, and `agenda` in the agenda.
- **Flags.** `source_changed` is true when the finding cites a row checked `changed`;
  `not_rechecked` when it cites a row checked `read-failed`, or a row of kind `ticket`, `page` or
  `file` checked `not-rechecked` (one never read, which a finding should not cite: Field values in
  report-format.md; the flag marks one that does). A paste or an agreement never sets it: it has no
  later version to compare, so "could not be re-checked" would be noise on every item it backs.
- **Never exported:** declined and undecided findings, `Decision`, `Private note` and `Answer`.

## The vocabulary file

`scripts/vocabulary.json` holds every closed vocabulary this skill uses, under `vocabularies`: a
list per vocabulary, each entry with a stable `key` and a display `label`, in display order (for
`severities` also the sort order), plus `settled_by` on criteria, `takes_value` on destinations,
source kinds and version markers, and `prefix` on id prefixes. A project may change labels, and add
keys in its own copy (Invocation); it never renames or removes a key, because reports and the rules
refer to keys.

Each vocabulary is listed in exactly one table in this skill's references, marked by the comment
`<!-- vocabulary: <name> -->` on the line before the table, with its keys in backticks in the first
column, in the file's order. A test compares each marked table with the file, so the references and
the checker cannot drift apart.

## Fired at planted reports first

Before its verdict on a real report is trusted, the checker is run on reports whose right answer
is known, each made from the example in report-format.md:

- unchanged, in structure mode: exit 0, printing the lines shown under What it prints;
- with its Source check, F-2 and F-5 approved and the rest declined, in gate mode from the project
  root with relative paths: exit 0, printing the gate lines shown under What it prints and writing
  the export shown under The export file; given by its full path, the same `report`; run from a
  folder that does not hold it, `report` is the path as given;
- with its Source check and every decision made but one, in gate mode: exit 1, naming that id;
- with its Source check and F-1's quote from the unchanged S-3 tagged `missing`: exit 1 in
  structure mode while F-1 is undecided, and exit 0 in both modes once F-1 is declined, the rest
  decided as in the gate example (F-2 and F-5 approved, F-3 and F-4 declined);
- `Findings declared: 5` with F-4 deleted: exit 2;
- F-6 added under the heading `### F-6 - completeness - minor`: exit 2;
- every finding removed, `Findings declared: 0`, and the Probe section cut to `State:
  did-not-run`, a `Reader` and a `Why not`: exit 0 in structure mode, and in gate mode exit 0 with
  "nothing to export";
- F-3 without its Readings, F-1's criterion changed to `correctness`, and a page destination added
  to F-5: exit 1, with exactly three problems;
- one change for each rule of the structure checks R1 to R10, and `## Review` renamed (C4): each
  gives its exit code and its problem text;
- the table example under Field values in report-format.md inserted as F-6: exit 0, and with its
  table not indented, exit 1;
- `--hash` on a file whose SHA-256 is known: the marker the register writes, which R3 accepts.

The tests fire every gate check and every other cannot-measure condition the same way, at a
planted report, invocation or vocabulary file, except C8: no input reaches it while the export code
is right, so it guards the checker against its own mistakes.

A check never shown to fail has not been shown to work.
