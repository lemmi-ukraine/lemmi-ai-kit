# The catalogue format and its checker

This file owns the catalogue format of the `prior-art` pack: an area file (`areas/<letter>-<area>.md`)
and the merged `catalogue.md` both carry it, and `scripts/check_catalogue.py` reads it. The meaning
of each status, action and grade value, the seven consistency rules and the onboarding outcomes are
in [verdicts.md](verdicts.md).

## The format

````markdown
# Catalogue: <slug>

| Field | Value |
|---|---|
| Source | <repository | harness | text>: <locator> |
| Source pin | <pin> |
| Target | <locator> (<packs or "all">) |
| Target pin | <pin> |
| Taxonomy | prior-art 1 |

| Id | Area | Kind | Carrier | Practice | Source evidence | Grade | Kit status | Kit evidence | Action | Reason | Reopen trigger | Lands in |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A.01 | <area> | rule | hook | <one line> | <citations> | B2 | partial | <citations> | adapt | <why> | | <a Lands in form> |
````

- **Pins:** a commit, 7 to 40 hex characters, for a repository; `snapshot:sha256:<12 hex>` for a
  harness or a team's configuration, always a copy, even one that is a git repository (its
  uncommitted files are what runs; `practice-inventory`'s `references/source-kinds.md`);
  `fetched:<YYYY-MM-DD> sha256:<12 hex>` for a text source. One `Field | Value` table holds them,
  each once.
- **Source window** (optional field, a release window only): `<old release> (<old pin>) -> <new
  release> (<new pin>), <N> releases`. A release is a commit that carries one or more version tags,
  named by its highest version without a `v` (`1.4.0`, not its tag `v1.4.0`), as `rescan-compare`'s
  `references/delta.md` section 7 defines it. The checker reads only the two pins and Source's
  kind, so any other field is free text.
- **Id:** an area letter, a dot, two or three digits (`A.01`), unique in the file. An area file holds
  only its letter; the merged catalogue holds all.
- **Kind and Carrier:** the taxonomy of `practice-inventory`, in its `references/taxonomy.md`, the
  one place the six kinds and the carriers are defined.
- **Source evidence:** one or more citations separated by `; `: `<path>:<line>` or
  `<path>:<start>-<end>` relative to the source root (no leading `/`, no drive letter, no `..`,
  forward slashes, the tree's own letter case); `commit:<hex>`; `issue:<number>`; `pr:<number>`;
  `para:<number>`; `quote:"<1 to 25 words>"`. A quote may hold `; ` but no `"`. Prefixes are lower
  case and singular: `PR:12` or `issues:9` would be read as a file named `PR` or `issues`, so the
  checker refuses them. A `text:` source takes only `para:` and `quote:`.
- **Kit evidence:** the same path forms relative to the target root, or `pr:<number>`,
  `branch:<name>`, `spec:<slug>` for work in flight (a task file is cited by its slug as `spec:`);
  `searched: <phrasing>; <phrasing>` for `absent`, as the whole cell, two different phrasings at
  least; empty for `n/a`. A `have` or `better` row also holds one coverage clause or more,
  `covers: <kit citation> <the surface it handles>`, separated from the other citations by `; `
  like them: the citation is a path citation, `pr:` or `branch:` (never `spec:`, which only plans),
  written as the clause's first word, or between two backticks when the path holds a space; the
  surface is free text naming the files, events, inputs or outputs it handles, the same as the
  source practice's, and holds no `; `. Example, a synthetic target:
  `covers: tool/setup.py:184 the local-only folders tmp and notes`. A `partial` row may hold
  one too, naming the part the target covers, with Reason naming the rest. The clause's citation counts as a kit citation everywhere (rule 5 and
  rule 7, resolution, the onboarding counterpart). Its prefix is lower case and plural: `Covers:`
  and `cover:` are `citation` problems.
- **Reason:** one line: the behaviour compared (what the target does, on which paths or hosts,
  against what the source does) and the attribute that decided the action. Fixed labels where they
  apply: a `measure` row ends with `falsifier: <what is measured, and the result that refutes
  it>; closes with: <the record written when it finds nothing>`; a row whose claim digit is 1 ends
  with `confirmed by: <URL, or the target record's path:line>`, so the claim check can open the
  second source; a `have` or `better` row holds `ran: <what was run, and what it showed>` or
  `not run` (verdicts.md, "Read, or run"); an `n/a` row of a scope the owner cut names the ruling.
  **`conflict: `** at the start is reserved: it marks a row whose mechanism contradicts a target rule
  that loads in the same sessions (rule 7), in every mode, so its Kit evidence holds a path citation
  of that rule at the target's pin (work in flight alone is no conflict yet). It is read as a reader
  sees it: in any case, with any spacing around the colon, behind characters nobody sees
  (`Conflict:x` is a conflict). No other single word followed by a colon may open a Reason (`Confict:`,
  `falsifier:`), nor a first word that starts like the prefix (`Conflicts with ...:`, `conflict
  with ...`): the checker reports each under rule 7, so a mistyped marker never turns a conflict
  into a `replace`. A colon followed by `/` or `\` opens a URL or a path, not a label.
- **Reopen trigger:** an observable event or evidence ("a second host is supported", "`pr:41`
  closed unmerged"), never "later" or "if needed". Required for `defer` and `reject`, and for a
  `have` whose only kit evidence is a branch or a pull request (rule 5); allowed on any row.
- **Lands in:** one home, in one of four forms, so the plan can group rows that change the same
  place and the owner page can say it in plain words:

  | Form | Written | When |
  |---|---|---|
  | a path | `<path>` relative to the target root, with the path rules above and no line number; a file that does not exist yet is written as the path it will have | the change lands in a file or a folder |
  | a skill | `skill:<name>` for a skill of the target index; `new skill:<name>` for one to create | the change lands in a skill as a whole |
  | an action type | `<ACTION_TYPE>: <home>`, the type one of the `learning-consolidator`'s `PROMOTE_TO_RULE`, `PROMOTE_TO_SKILL`, `UPDATE_SKILL`, `PROMOTE_TO_README`, `PROMOTE_TO_COMMENT`, the home a path or a skill name (`UPDATE_SKILL: post-task-review`; for this kit, `PROMOTE_TO_RULE: <Core's AGENTS.md template>`, written as its path in the target) | the change is a rule, a skill update, a README gotcha or a code comment, placed where it reaches the people the row serves |
  | an install | `installs: <who>; where: <scope or path>; when: <event>` | `depend` and `recommend` only, and always for them |

  For `measure`, Lands in is where the measurement and its record live. A row whose change lands in
  two places names the main one here and the other in Reason.

  **Homes that reach adopters.** For a target that ships instructions to others (verdicts.md, "What
  the target ships"), a change for its adopters lands where they receive it: a skill and its files,
  which every adopter gets with the release, or the instruction templates Core's `kit-setup` seeds
  (Core's `AGENTS.md` and `CLAUDE.md` templates, whose path in the export
  [target-index.md](target-index.md) gives). A template reaches only the projects seeded after the
  release: `kit-setup refresh` rewrites only the template's marked blocks, and only with approval,
  so an existing adopter, the engineer's own team included, gets a rule outside them when someone
  copies it in. A rule that must reach every current adopter lands in a skill, or its suggestion
  names that copy step. The kit repository's own root `AGENTS.md` and `CLAUDE.md` reach no adopter:
  name them only for a rule for the kit's maintainers, and say so in Reason. For a target that is one team's project, a rule lands in that project's `AGENTS.md`,
  under its `### Project rules` heading, where no kit release rewrites it.
- **Cells** hold no line break. A literal pipe inside a cell is written `\|`, GitHub's escape, so
  a hook matcher reads `Edit\|Write`; the checker, and every table of the pack it reads (the plan's
  and the target index's too), takes `\|` as part of the cell and an unescaped `|` as a column
  break. Any number of rows; columns in this order.
- **Other tables** in the file are ignored: an area file also holds cards, lessons and the
  inherited-claims results. A card written as a table never uses the catalogue header, nor one
  close to it (see "Read strictly" below). Every table the checker reads sits at the margin,
  never in a list item, a quote or an HTML comment. Tables inside fenced code blocks are ignored,
  so this file's example is not read as a catalogue.
- **Stage `inventory`:** the six fit cells (Kit status, Kit evidence, Action, Reason, Reopen trigger,
  Lands in) may be empty; a filled cell is still checked against its vocabulary. **Stage
  `verdicts`:** every rule applies, and Kit status, Action and Reason are required.

## Running the checker

Each line runs in this skill's folder and starts the script in Python's isolated mode (`-I -S`), with
only the search path and the home folder passed on (`env -i PATH="$PATH" HOME="$HOME"`); the script
imports the standard library only. The name check,
`grep -q` on this skill's `name:` line, stops the line before uv runs when `cd` did not reach this
skill's folder: a `${CLAUDE_SKILL_DIR}` nobody filled in is empty, and `cd "/"` lands where no
`SKILL.md` is, even when the folder you work in holds one with this skill's name.
Each line gives every path whole: `<run>` is the run folder's absolute path, and the roots are
absolute too. A relative path is `cannot measure` (exit 2), since it would name a file in the
skill's folder.

```text
(cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage inventory "<run>/areas/<letter>-<area>.md")
(cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage verdicts "<run>/areas/<letter>-<area>.md")
(cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage verdicts "<run>/areas/<letter>-<area>.md" --source-root "<source tree at its pin>" --target-root "<target tree at its pin>")
(cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage verdicts "<run>/catalogue.md" --plan "<run>/plan.md" --source-root "<source tree at its pin>" --target-root "<target tree at its pin>")
(cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage verdicts "<run>/catalogue.md" --plan "<run>/plan.md" --onboard --target-index "<run>/target-index.md" --source-root "<source tree at its pin>" --target-root "<target tree at its pin>")
```

The lines follow the run's phases: an area file at stage `inventory`, then `verdicts`, by its reader
(phase 4), and with both roots after the claim check (phase 5); the merged catalogue with the plan
and both roots (phase 6), with `--onboard` in onboarding.

Where uv is absent, run the same line with `python3 -B -E -I -S` (Python 3.11 or later) in place of
`uv tool run --python "~=3.11" python -B -E -I -S`, keeping the folder, the `env -i` part and the arguments. Where
the host does not set `${CLAUDE_SKILL_DIR}`, use this skill's installed folder; a sub-agent's brief
names the folder. The script uses the Python 3.11 standard library only, starts no program and
writes no file.

`--source-root` and `--target-root` take the folders the pins were checked out or exported to (the
source clone, the target export), never a session's working tree at another commit. `--onboard`
checks plan section 11, the onboarding view; it needs `--plan`, `--target-index` and stage
`verdicts`, and `--target-index` is read only with it.

## Read strictly

A guard should not fail open, so the checker reads Markdown the way a renderer shows it and reports
what it cannot place. Four shapes still pass with exit 0 (the known limits, last bullet of this
section); a catalogue written in this format produces none of them.

- A table is a run of lines that start with `|`, whose second line is a delimiter row with as many
  cells as the header. A delimiter row of another length is a `table` problem: a renderer shows the
  block as text.
- A line that starts with `|` and is in no table (a blank line, a comment or a wrapped cell cut it
  off from the table above) is a `table` problem, one per line, never dropped.
- A line whose first visible character is `|`, behind characters a reader does not see (a
  zero-width space, a joiner, a bidirectional mark, a variation selector) or behind a space that is
  no indentation to a renderer (only a space and a tab are; a no-break or ideographic space and a
  line separator are not), is read as a table line, as an agent reads it, and is also a `table`
  problem naming the line.
- The line that ends a table is blank or starts another block: a heading, a fence, a quote, a list
  item, a rule, or an HTML block as CommonMark starts one (a comment, a block tag such as `<div>`,
  or a tag alone on its line). Any other text there, a row without its leading `|`, the rest of a
  wrapped cell, or a line that opens with an inline tag and goes on (`<b>B.09</b> | ...`), would
  render as one more row: a `table` problem.
- A line indented four or more columns opens an indented block after a blank line, a heading (`#`
  to `######`, or a `=` underline under a line of text), a thematic break, a closed fence, or a
  table (four columns past the table's own indentation, which ends the table) or an HTML comment,
  never after paragraph text; the block runs while the lines stay indented or blank. At the margin
  it is code; inside a list item the same lines are the item's content, where a renderer shows a
  table. An HTML comment (CommonMark's HTML block 2, from a line opening with `<!--` to the first
  line holding `-->`, the opening line included, so `<!-->` closes at once, blank lines included)
  renders as nothing; a `<!--` that opens a line of an indented block, at most three columns past
  the block's least indentation, starts one too, which runs to its `-->` even past the item's less
  indented lines. So the checker never reads a table in any of these places, and fails closed
  there, in a blockquote too: a run of `|` lines in an indented block, a quote or a comment
  (outside a fence inside it) whose header is, or could be, a header the run reads is a `table`
  problem naming the header's line, and a line there with as many cells as such a header could be
  its row and is a `table` problem naming its line. Any other such `|` line (an example `| A.99 |
  x |`, a table with a header of its own) is left alone. When no exact table is at the margin, the
  exit-2 line names where the nested one sits.
- Lines split where CommonMark splits them: `\n`, `\r\n` and a lone `\r` each end a line; a
  U+2028, U+0085 or form feed stays inside its cell.
- Fences follow CommonMark: three or more backticks or tildes, at most three columns past their
  container's content (the margin, the last quote marker, an indented block's least indentation),
  open one (a backtick opener's info string holds no backtick, so a line that starts with an inline
  code span opens none); a line of the same character, at least as long, at most three columns
  past the opener, closes it. A fence also ends with the quote or list item that holds it: at a
  line with fewer quote markers, or one indented less than the opener. Inside an HTML block (a
  `<div>` to its blank line, a `<pre>` to its `</pre>`) a fence-like line opens none. The checker
  does not track list items, so this reading can end a fence a renderer keeps (a line left of a
  fence opened one to three columns in, at the margin), and the renderer's closer then opens a
  fence for it; the backstop below names what that hides. A fence never closed hides the rest of
  the file: exit 2, and so does an HTML comment never closed.
- The backstop: a line a renderer or an agent may read as a table row (one that starts with `|`
  once its indentation, quote markers, list markers and invisible characters are stripped and
  holds two or more unescaped `|`; or a line of a table as GFM builds one, with or without outer
  pipes: a delimiter row holding a `|`, the line above it, and each line after it that holds one,
  up to the first that holds none or starts another block) must be a line the reading above
  judged or named, or sit in a fenced block that every reading of the list items closes: one
  opened at most one column in; one opened two or three columns in whose lines all stand at or
  right of its opener and that closes between its opener's column and three; one opened four or
  more columns in right after a blank line, every line at or right of it, closed at its own
  column; or one in a blockquote whose markers stand at most one column past the margin and past
  each other, closed before a line drops a marker. Any other is a `table` problem naming its line
  (exit 1). Where the readings part (a line left of a fence opened two or more columns in, a
  fence-like line in what may be an HTML block, a fence after a list marker or after paragraph
  text four or more columns in), no fence counts again until a line left of every list item that
  could hold the fence settles them, or, when a reading may be the margin's, to the end of the
  file: valid files of those shapes fail closed, with their fenced `|` rows named.
- Known limits, where a renderer shows a table the checker did not read and the run exits 0.
  Each needs a line no catalogue in this format holds, and each was found only in a file planted
  to find it:
  - a line holding only a tag (`<br>`, `<span>`) or a backtick line that opens no fence (an info
    string with a backtick), right under a table: both readings end the table there, a renderer
    does not, so a following row without its leading `|`, or a second `|` table, goes unread;
  - odd HTML inside a blockquote (a tag whose quoted attribute holds `>`, a tag followed by a
    no-break space, `<source>` with text, a `> >` line inside an HTML block), then a fence-like
    line in the quote: both readings pair it with the next fence-like line and hide a table
    that lies between;
  - a line of paragraph text, then a line holding only a tag, then a line opening a `<pre>`,
    `<script>` or `<!DOCTYPE` block: the renderer's HTML block runs past the blank line, both
    readings end it there and can read a fence-like line in it as a fence;
  - a one-column table whose delimiter row holds no `|` (`Id |` over `---`): the backstop looks
    for a delimiter row with a pipe. No catalogue row renders from it, since a renderer drops the
    cells past the header's one.
- No table that could be the catalogue, the Suggestions, the Lessons, the local-items, the
  kit-skills or the target index's Skills table is skipped. Each header is compared as a reader sees it: without HTML
  tags, invisible characters, emphasis, punctuation, case or spacing; a column counts as shared
  when its words are the expected column's, or hold them, or are part of them (`Status` for `Kit
  status`), in the singular or the plural (`Skills` for `Skill`, `Kit skills` for `Kit skill`).
  Any table other than the first one with the exact header that shares more than half
  of an expected header's columns (at least half for the 13, 7 and 5 columns; 3 of the 4 of the
  Skills and kit-skills headers, the key column Skill among them, since Pack, Folder and Read head
  many inventory tables; 2 of the 3 of the Lessons header, Lesson among them), and a second table
  with the exact header, is a `table` problem naming its
  line (exit 1): its rows would go unchecked. A second `Field | Value` table holding a pin, at the
  margin or nested, is exit 2. The other tables the same run reads (the plan's Suggestions,
  Lessons, local-items and kit-skills tables, each against the others) are never compared with
  each other. Only a file with no table of the exact header is exit 2, since nothing can be
  checked; its line names the table closest to it. The Lessons table alone may be missing, since
  its section may say `None:`: the run then says so in a `not checked:` line.

## What it prints

Standard error carries the scan surface:

```text
read: catalogue.md, 212 lines, 87 rows
read: plan.md, 140 lines, 14 suggestions
read: target-index.md, 96 lines, 48 skills
```

Standard output carries the result, in this order: `stage:`; each `cannot measure:` line; the
counts; each `not checked:` line; `problems: <n>`; one line per problem. Every vocabulary count line
names every value, zeros included, then `other` (a value outside the vocabulary), `empty`, and its
denominator:

```text
stage: verdicts
kind: rule=21, flow=6, process=14, concept=9, approach=17, practice=20, other=0, empty=0 (of 87 rows)
carrier: skill=30, instruction-file=4, ... , text=0, other=0, empty=0 (of 87 rows)
kit status: have=19, better=11, partial=28, absent=20, n/a=9, other=0, empty=0 (of 87 rows)
action: adopt=6, adapt=14, measure=9, depend=0, recommend=1, defer=8, reject=19, keep=30, other=0, empty=0 (of 87 rows)
grade source: A=12, B=40, C=21, D=4, E=10, F=0, other=0, empty=0 (of 87 rows)
grade claim: 1=5, 2=61, 3=20, 4=1, other=0, empty=0 (of 87 rows)
have or better rows: 30, with a covers clause: 30, run: 4, not run: 26
tier: 1=4, 2=5, 3=3, M=2, other=0, empty=0 (of 14 suggestions)
cost: S=7, M=5, L=2, other=0, empty=0 (of 14 suggestions)
planning rows: 30, in suggestions: 30
met lessons: 6, with a covers clause: 6 (of 21 lessons)
local items: 12 (replace 3, merge 4, keep 4, conflict 1)
kit skills indexed: 48, cited: 21, listed as lacking: 27
plan path citations: 118, resolved: 118 (under --source-root, --target-root or the plan's folder)
plan citations of a path both trees hold: 26; which tree each means is not checked
not checked: citations of the forms commit, issue, pr, para, quote, branch and spec are never resolved
not checked: whether a cited line says what its row claims (the claim check reads it)
not checked: whether each local item is a Path of the pilot's map.md (its local-items table)
not checked: in the plan, a path with neither a '/' nor an extension (Makefile:12), a URL, and the prefixed forms are not read as path citations
problems: 0
```

The numbers above are an illustration, not a run. The `tier`, `cost`, `planning rows`, `met
lessons` and `plan path citations` lines appear only with `--plan`, the `local items` and `kit
skills` lines only with `--onboard`. With `--plan`, every `path:line` citation anywhere in the
plan, in any section and inside backticks or not, must resolve under `--source-root`,
`--target-root` or the plan's own folder (its run files, `catalogue.md:41`); without a root the
citation may name, it is counted in `not checked: <n> plan path citations that resolve under no
root given (no --source-root)`, never passed. A plan with no table with the Lessons header (`| Lesson | Source evidence | Target |`,
extension-plan's section 6, which may say `None:`) adds `not checked: <plan> holds no table with
the Lessons header ...` in place of the `met lessons` line; a table close to that header is a
`table` problem. Without a
root the checker says so with its count: `not checked: 52 source path citations (no
--source-root)`; with one, it says it did not check that the root is at the header's pin. At stage
`inventory` it adds `not checked: the consistency rules 1 to 7 (stage inventory)`. A header whose
Source is not `repository:`, `harness:` or `text:` adds a `not checked:` line for the forms a text
source allows.

A problem line is `<file>:<line>: <row id, suggestion number or local item>: <rule>: <message>`:

```text
catalogue.md:41: B.07: rule 3: adopt needs a source letter A to C or claim digit 1, and the grade is E3; the action is measure
catalogue.md:58: C.02: plan coverage: a planning row (adapt) is in no suggestion's From cell
plan.md:33: 9: plan from: D.11 has action reject, which no suggestion takes
plan.md:71: project/hooks: onboard outcome: the outcome is merge, and its rows (A.01, A.02) make it conflict
plan.md:67: -: plan citation: 'scaffold.py:414-425' names no file under --source-root, --target-root or the plan's folder: ...; the whole path may be src/kitcli/scaffold.py (under --target-root)
```

## Exit codes

| Exit | Meaning | What to do |
|---|---|---|
| 0 | clean: every rule holds for every row read | quote the count lines and `problems: 0` |
| 1 | problems: each printed with file, line, row and rule | fix each, run again |
| 2 | cannot measure: the run could not see what it was asked to check | never a pass, even with `problems: 0`; fix the cause in the `cannot measure:` line, run again |

Exit 2 takes precedence over 1: a run that cannot measure still lists the problems it found.

## The rules it reports

| Rule label | What breaks it |
|---|---|
| `table` | a line that starts with `\|` in no table; a `\|` behind invisible characters; text that would render as one more row; a delimiter row of another length than its header; a second table with an exact header the checker reads, or one sharing more than half of its columns; such a table, or a line as wide as its header, indented four columns, in a blockquote or in an HTML comment |
| `cells` | a row with more or fewer cells than its header (a pipe inside a cell not written `\\|`); a target index's Skills row with no Folder |
| `required cell` | an empty Id, Area, Kind, Carrier, Practice, Source evidence or Grade; at stage `verdicts` also an empty Kit status or Action; an empty Local item |
| `id` | an id that is not an area letter, a dot and two or three digits |
| `duplicate id` | an id an earlier row holds |
| `vocabulary` | a kind, carrier, kit status, action or grade outside its list |
| `citation` | a citation of no known form, an absolute, drive-letter, backslash or climbing path, a misspelt prefix, a backward range, a quote of 0 or over 25 words or holding a `"`, a form the cell or the source's kind does not take, or kit evidence on an `n/a` row; a coverage clause with no citation, a `spec:` or other form it does not take, no surface, a backtick never closed, or a misspelt `covers:` |
| `rule 1` to `rule 7` | the consistency rules of [verdicts.md](verdicts.md), at stage `verdicts` only; rule 5 also reports a `have` or `better` with no coverage clause (checked once its Kit evidence holds no `citation` problem), and one whose clauses cite only work in flight past rule 5's caps; rule 6 also reports a `have` or `better` whose Reason holds neither `ran: <...>` nor `not run` (a `ran:` that holds only a placeholder, or only says that nothing ran, is neither); rule 7 also reports a Reason opened by any single word and a colon other than `conflict:`, or by a first word that starts like it, and a `conflict:` row whose Kit evidence holds no path citation |
| `lesson coverage` | with `--plan`: a lesson of the Lessons table whose Target opens with `met` (any case) and holds no coverage clause, or a malformed one; the row's label is `lesson <n>`, its place in the table |
| `resolution` | with a root: a path citation whose file is not there, leaves the root through a link, is written in another letter case than the tree's, or whose line is past the file's end |
| `plan coverage` | with `--plan`: a planning row (adopt, adapt, measure, depend, recommend) in no From cell |
| `plan from` | with `--plan`: an empty From cell, a From id not in the catalogue, or one whose action is reject, defer or keep |
| `plan vocabulary` | with `--plan`: a No. that is not a whole number, or a Tier, Cost or Urgent value outside its list |
| `duplicate suggestion` | with `--plan`: a suggestion number used twice |
| `plan citation` | with `--plan`: a `path:line` anywhere in the plan that no root given resolves: a shortened path (`scaffold.py:414-425`, `SKILL.md:30-31`), a missing file, a line past the file's end, another letter case than the tree's; with or without a root, a line with no path (`:115`), a line written as a link anchor or with an `L` of either case (`scaffold.py#L12`, `scaffold.py#12`, GitHub's `scaffold.py#L12C3-L15C9`, `scaffold.py:L12`), a further line behind the first (`scaffold.py:414, 425`, `scaffold.py:414-L425`; a number in prose there reads as one too, as in `scaffold.py:414, 500 ms` and ``scaffold.py:414, 3 `Edit` calls``: put the citation alone in backticks), one directly inside underscores (`_docs/a.md:3_`, where the first may be the file's own: write it in backticks), an absolute or climbing path, a backward range. The message names the whole paths under the pinned roots that end in the shortened one (up to three, else their count); the row is `-`. A line written in words or after a query (`scaffold.py line 12`, `scaffold.py (L12)`, `guide.md?plain=1#L30`) is neither read nor named: the `plan path citations:` count leaves it out. A link to a heading (`guide.md#3-install`, `notes.md#l1-cache`, a date `changelog.md#2026-12-21`) and an issue reference (`owner/repo#7`) are no citation; one to a repository named like a file (`owner/tool.js#7`) still reads as a line. A bare `#<n>` after a path with no extension (`scripts/run#12`, `docker/Dockerfile#12`) is a line written as an anchor, a problem, when a root given holds a file at that path, and an issue reference when none does; with a root not given it is counted in `not checked: <n> '<path>#<n>' references ...`, never passed |
| `onboard coverage` | with `--onboard`: a catalogue row in no local item's From, or in two; a local item with an empty From, which no other onboarding rule then reads |
| `onboard from` | with `--onboard`: a From id not in the catalogue |
| `onboard outcome` | with `--onboard`: an outcome outside conflict, replace, keep, merge, or not the one its rows derive |
| `onboard counterpart` | with `--onboard`, judged against the derived outcome: for replace, merge or conflict a counterpart that is not one kit path citation of the item's own rows; for keep anything but `-`; nothing when the given outcome is outside the four |
| `onboard upstream` | with `--onboard`: an Upstream other than the suggestions whose From holds the item's planning rows (`-` for none) |
| `kit skills lacking` | with `--onboard`: an indexed skill no row cites that the kit-skills table leaves out, a listed one that a row cites or the index does not hold, or one listed twice (a Folder may be written in backticks) |

A rule that depends on a cell outside its vocabulary is skipped for that row, so one bad value is
reported once. The plan's format, with its Suggestions header and section 11's two tables, is
`extension-plan`'s `references/plan-format.md`; the checker holds those headers as constants, and
where the two differ plan-format.md is right and the script is the one to fix.

## When it cannot measure (exit 2)

- a path it was given (catalogue, plan, target index, either root) is relative: the printed line
  runs in the skill's folder, so it would name a file there; nothing is read;
- a file it was given (catalogue, plan, target index) cannot be read: missing, a folder, a name too
  long, not UTF-8;
- no table has the catalogue header, or the header has no delimiter row under it (a table close to
  it, one with the same columns in another order, or one whose first column is `Id` is named, so a
  renamed column is found); a second table, exact or close, is a `table` problem instead;
- the `Field | Value` table has no Source pin or Target pin, holds one twice, or a pin is malformed;
  or two `Field | Value` tables hold pins, one of them in a list item, a quote or a comment too (the
  line names where it sits);
- the catalogue table has 0 rows;
- a code fence or an HTML comment is never closed;
- `--plan` names a file with no table with the Suggestions header;
- `--plan` is given with `--stage inventory`: a plan is checked against verdicts;
- `--onboard` without `--plan`, `--target-index` or stage `verdicts`; `--target-index` without
  `--onboard`; a plan with no local-items or no kit-skills table; a target index with no Skills
  table (as for a target that is not this kit), or one with 0 rows (an index is never written
  empty: its manifest was not read);
- `--source-root` or `--target-root` is not a folder;
- a path citation the checker cannot resolve or read under its root: a link loop, a name too long,
  a file it may not read; for a plan citation, when no root resolves it and one could not read it;
- anything the checker did not foresee stops it: `cannot measure: the checker stopped on <error>`,
  never a traceback's exit 1;
- the interpreter is older than 3.11 (`stopped: Python 3.11 or later is needed` on standard error,
  before anything is read): no edit of the file fixes it; install Python 3.11 or later, then run
  the line again; if the same stop prints again, put `<that Python's path> -B -E -I -S` in place of
  `python3 -B -E -I -S`.

## What it does not check

- Whether a cited line says what its row claims. A citation that resolves proves only that the line
  exists; the claim check reads the lines of every load-bearing claim.
- Whether the run that a `ran:` names took place. `ran: n/a, <why>`, `ran: none, <why>` and
  `ran: nothing was run, <why>` count as a run too, and so does `ran: not run` with a word behind it
  other than because, since, yet, here or at all: write `not run`.
- Whether a coverage clause's surface is the source practice's surface, or the only target surface
  that does the job: the checker holds the clause's form, the claim check reads `<kit citation>
  covers <surface>`, and the reader's search for the source's tokens finds what the clause leaves
  out. It reads the plan's Lessons only for a `met` lesson's clause, never a `gap` lesson's.
- A further line of a plan citation written `` `a.py:414`, `425` ``, `a.py:414 , 425`,
  `a.py:414/425`, `a.py:414; 425` or `a.py:414 and 425`: only the first is looked up, and nothing says so.
- Citations of the forms `commit`, `issue`, `pr`, `para`, `quote`, `branch` and `spec`, which it
  never resolves.
- Whether the roots are at the header's pins: point each at the pin's clone or export.
- Which tree a plan citation means: one that resolves under any root passes, so a path both trees
  hold (`AGENTS.md:40`) passes when either has the line; with two different roots given, the line
  `plan citations of a path both trees hold: <n>` counts such citations. In the plan, a path with
  neither a `/` nor an extension (`Makefile:12`) and a line named by a URL are not read as citations.
- Whether a bare `#<n>` after a path with no extension that no root given holds is an issue
  reference or a line of a file missing from the trees: the two are written alike, so it is read as
  an issue reference, neither read nor named as a line.
- Whether Source and Target are filled beyond Source's kind, the Taxonomy line's value, or the
  Lands in and Reopen trigger forms.
- Whether each local item is a Path of the pilot's `map.md`, and whether a row's first citation
  lies within its item (the cold read's).
- Whether the kind or the verdict is right. That is the reader's and the claim checker's work; the
  checker only refuses a combination that cannot be right.

## Troubleshooting

The steps named below are SKILL.md's.

| Checker line | Cause | Fix |
|---|---|---|
| `cannot measure: ... holds no table with the catalogue header` | a renamed or missing column, or the table sits inside a code fence | restore the header exactly as the format gives it |
| `table: a second table with the catalogue header`, or `table: the header shares <k> of the 13 columns` | a card or an example copied the header, an area's header was edited by hand, or two area files were pasted with their headers | merge the rows into the one table; write cards as field lists or with a header of their own |
| `rule 7: the Reason opens with '<word>:'`, or `... a near miss of the reserved prefix` | a mistyped `conflict: ` (`Conflicts with ...:`), or a label such as `falsifier:` at the start | write the reserved prefix exactly, or move the label to the Reason's end |
| `rule 7: a Reason that starts with 'conflict: ' needs the target's rule at its pin` | a conflict cited by a branch, pull request or open spec alone, which loads in no session yet | cite the target's rule at its pin; else drop the prefix and name the work in flight in Reason |
| `rule 5: kit status better rests only on work in flight`, or `... have rests only on ...` | `better` or `have` cited by a branch, pull request or open spec alone | cite the target's lines at its pin; else `partial`, or, for a branch or pull request that does the whole job, `have` with the `<ref> closed unmerged` trigger |
| `table: a table indented four or more columns ...`, or `... in a blockquote`, `... in an HTML comment` | a table or a row the checker reads, nested in a list item, a quote or a comment | move it to the margin into its table; fence an example |
| `table: the line starts with '\|' but is in no table` | a blank line, a comment or a wrapped cell inside a table | join the rows to their table; keep each row on one line |
| `table: the line's '\|' stands behind characters a reader does not see` | a zero-width space or a mark pasted in front of a row | delete them; the row was read as it stands |
| `table: the line holds <n> '\|' but sits in no table the checker read and in no fenced block ...` | a row behind a list marker, a table without its outer pipes, or a fence the checker cannot prove (a line left of its opening fence, a fence after a list marker, in a quote a list item may hold, or in what may be an HTML block) | put the table at the margin with its header and delimiter row; keep a fence's lines at or right of its opening fence, at the margin or after a blank line; escape a `\|` meant as text |
| `cannot measure: ... the code fence opened at line <n> is never closed` | a fence left open hides every line after it | close the fence |
| `cannot measure: ... the HTML comment opened at line <n> is never closed` | a `<!--` with no `-->` hides every line after it | close the comment |
| `cannot measure: two Field \| Value tables hold pins` | a second pins table, at the margin or in a list item, a quote or a comment | keep one header table; delete the old pins |
| `cannot measure: the header's Source pin ... is malformed` | a branch name or a short hash as the pin | a commit of 7 to 40 hex characters, or the snapshot or fetched form |
| `cannot measure: --plan needs --stage verdicts` | a plan checked against an inventory | finish the verdicts first |
| `rule 5: kit status absent needs 'searched: ...'` | one phrasing, the same one twice, or citations in an absent row | search a second phrasing; if a citation does the job, the status is not absent |
| `rule 5: kit status have needs a coverage clause ...` (or `better`) | a `have` or `better` cites a mechanism and names no surface it handles | write `covers: <kit citation> <surface>` for the same surface as the source's practice; if no line handles it, the row is `partial` |
| `lesson coverage: a met lesson needs a coverage clause ...` | a plan lesson marked `met` with no `covers:` clause | copy the clause from the lesson's catalogue row; a row with none goes back to Step 3 |
| `cannot measure: give every path whole (absolute) ...` | a path given relative to the folder you work in | give each path whole; the printed line runs in this skill's folder |
| `resolution: ... is not a file under --target-root` | the root is the working tree at another commit, or the path moved | point the root at the pin's export; re-read the row |
| `plan citation: '<path:line>' names no file under ...` | the plan shortened a path after its first mention (`scaffold.py:414-425`), or cites a file of neither tree | write the path whole from its tree's root, every time; the message names the whole paths that end in it |
| `cannot measure: ... holds no table with the Skills header` | `--onboard` against a target that is not this kit, or an index written before the Skills table | index this kit as Step 1 says, or drop `--onboard` |
