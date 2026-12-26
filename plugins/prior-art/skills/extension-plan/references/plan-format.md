# Plan format: the contract of `plan.md`

This file owns the format of a run's `plan.md`, including the table formats of the onboarding view. Practice-fit
owns the catalogue and the verdicts, and they are linked here, never restated:
[catalogue-format.md](../../practice-fit/references/catalogue-format.md) holds the catalogue table, its pins, its
citation forms and the forms of its "Lands in" field; [verdicts.md](../../practice-fit/references/verdicts.md) holds
kit status, action, grade, the consistency rules and the onboarding outcome rules. `check_catalogue.py --plan` reads
the Suggestions table, resolves every path citation of the plan under the roots and, with `--onboard`, reads the
onboarding view; people and reviewers read the rest ("The checker, and what it does not check" says which is which).

**Every path citation is written whole**, from the root of the tree it cites, each time it is written: never
shortened after its first mention (`scaffold.py:414-425` for `src/kitcli/scaffold.py:414-425`),
and never a bare `:115` after a citation. Neither a checker nor a reader can tell which `SKILL.md` a shortened one
means; the checker reports each as a `plan citation` problem. Where both trees hold the path, the sentence or the
field says which one is meant ("the source's `README.md:12`"): the checker only counts those citations.

A **planning row** is a catalogue row whose action is `adopt`, `adapt`, `measure`, `depend` or `recommend`. A
**suggestion** is one change someone would build and review as a unit, made of one or more planning rows. The
**run mode** is in `scope.md`: `cold` (a repository from scratch), `releases` (a repository's latest releases) or
`onboard` (a team's own configuration against the kit); a rescan's `delta` mode plans its re-judged and new rows
as a cold run does. The plan's form changes only where this file says so.

## The header and the sections, in order

```markdown
# Plan: <slug>

Decision: <the Decision line of scope.md>
Catalogue: catalogue.md, <the checker's read: line>
Source pin: <pin>. Target pin: <pin>.

## 1. The page to read first
## 2. Suggestions
## 3. Measure first
## 4. Not copied
## 5. Already ahead
## 6. Lessons the source learned the hard way
## 7. Decisions
## 8. Build grouping
## 9. Method and limits
## 10. Traceability
## 11. Onboarding view
```

Section 11 is written in onboarding mode only; sections 1 to 10 keep their numbers in every mode. Keep the headings
as written, so a reviewer, a later rescan and the next session find a section by its name. A section with nothing
in it keeps its heading and one line `None: <why>` ("None: no keep row has kit status better"). Pins are copied from
the catalogue header, in the forms catalogue-format.md defines. The sections of this file below follow the plan's
sections by name.

## The page to read first

The one page the owner reads to decide, without opening the catalogue. Four parts, and one addition (below):

1. **Verdict**, at most five plain lines: what the source is, whether anything is worth taking and what is most
   valuable, what not to copy and why in a phrase, where the target is already ahead, and how many questions
   need the owner.
2. **Build list**, one item per suggestion, under the tier labels (do next, worth doing, narrower or later,
   measure first), each item one line in this form: `- <No.>. <what it changes, in plain words>. Lands in <place,
   in plain words>. Size <S, M or L>. From <ids>.` Copy the size, the place and the ids from the suggestion's row
   in the Suggestions table, so the two cannot disagree.
3. **Recommended order**, the build order with one reason per step (what unblocks what; urgent items first; a
   measurement that decides another item early).
4. **Questions**, at most three, each in the question form of "Decisions, and the questions that lead to them",
   or `None: nothing needs the owner`.

**The one addition:** a review Blocker or Question that only the owner can resolve goes above the verdict, where
plan-critic places it.

Write the page last and place it first. Every id or name the owner may not know is defined in one plain clause
where it first appears ("suggestion 4, the hook that exits quietly when its config is missing"). No catalogue
grades, tier letters or agent shorthand in the verdict.

**In a release window** the verdict names the window (the releases from the oldest to the newest tag in it) and says
what those releases added or changed that is worth taking; the rest of the page is as above. Each block's Source
mechanism names the releases whose Rows cell in `delta.md`'s Releases table holds one of the block's row ids, and
a block with a row of the `Not credited` line says `release not credited: <ids>`, so the plan answers "what is new
since that release" per suggestion. In a release window `delta.md` is therefore
written before the blocks (extension-plan's phase 6 says when).

**In onboarding mode** the page addresses the team that is starting with the kit, in this order:

1. **Verdict**, at most five plain lines, to the team: how much of its configuration the kit already covers, what
   must be settled first, and what is worth proposing to the kit's maintainers.
2. **Your steps**, from the local-items table of section 11, one line per item, in this order: the conflicts to
   settle, then the items to replace, merge and keep: `- <Local item>: <outcome>. <what to do, in plain words>.
   Kit counterpart <place, in plain words>.`
3. **Kit skills worth starting with**, chosen from the lacking table of section 11, each with why it matters here.
4. **Proposals to the kit's maintainers**: the build list, in the item form above, each item marked as a proposal.
   The run never posts or sends them; the engineer decides whether to. A private configuration gives ideas, never its wording,
   and never a settings or MCP value.
5. **Recommended order** and **Questions**, as above, the questions addressed to the team.

**Calibration.** A verdict that fails, then one that passes (a synthetic source):

> **Bad:** A.03/C.07 adapt (B2, partial) -> S1 T1; 14 planning rows, 9 S; Q1-Q3 open.
>
> **Good:** The source is a command-line task tracker for coding agents. Do not adopt the tool: its database
> model does not fit a plugin made of instructions. Worth taking: its rule that every hook exits quietly when
> its config file is missing (suggestion 1) and its release step that compares the shipped files with the
> tagged ones (suggestion 3). The target is already ahead on review gates and lesson capture. Two questions
> need you.

## Suggestions

The table comes first in the section; the checker reads it by this exact header:

```markdown
| No. | Suggestion | Tier | Cost | Urgent | Lands in | From |
|---|---|---|---|---|---|---|
| 1 | <one plain line> | 1 | S | no | <a Lands in form> | A.03, C.07 |
```

- **No.**: whole numbers from 1, unique, increasing down the table; the block, the build list and the
  traceability row use the same number. Once the owner has seen the plan a number never changes: a suggestion
  removed by an answer leaves its number unused.
- **Tier**: `1`, `2`, `3` or `M` (see "Tiers, cost, urgency and order"). **Cost**: `S`, `M` or `L`.
  **Urgent**: `yes` or `no`.
- **Lands in**: one of the four forms catalogue-format.md defines for the catalogue's "Lands in" cell, copied
  from the suggestion's rows: a path in the target; `skill:<name>` or `new skill:<name>`; a learning-consolidator
  action type with its home (`PROMOTE_TO_RULE`, `PROMOTE_TO_SKILL`, `UPDATE_SKILL`, `PROMOTE_TO_README` or
  `PROMOTE_TO_COMMENT`, then `: <home>`); or, for `depend` and `recommend`, who installs it, where and when. When
  the rows land in more than one place, the cell holds the place most of the change lands, and the block's Change
  names the rest.
- **From**: catalogue ids separated by `, `; each is a planning row of the catalogue.
- Cells hold no line break. A literal pipe inside a cell is written `\|`, GitHub's escape, as
  catalogue-format.md's "Cells" rule says for every table of the pack the checker reads: the checker takes `\|` as
  part of the cell and an unescaped `|` as a column break. No number with decimals anywhere in the plan.

**Lands in, in plain words.** The table keeps the catalogue's form; the page's build list writes the place in plain
words, with an action type kept in brackets. Each example is a home that reaches the people the row serves
(catalogue-format.md, "Homes that reach adopters"): `UPDATE_SKILL: post-task-review` becomes "an update to the
post-task-review skill (UPDATE_SKILL)", `new skill:release-check` becomes "a new skill, release-check", and, for
this kit, `PROMOTE_TO_RULE: <Core's AGENTS.md template>` (written as its path in the target, which the target
index gives) becomes "a rule in the AGENTS.md template that Core's kit-setup seeds into each adopter's project
(PROMOTE_TO_RULE)". For a target that is one team's project, `PROMOTE_TO_RULE: AGENTS.md` becomes "a rule under
the Project rules heading of the project's AGENTS.md (PROMOTE_TO_RULE)", where no kit release rewrites it. The kit
repository's own root `AGENTS.md` reaches no adopter: a row that lands there is a rule for the kit's maintainers,
and the plain words say so ("a rule for the kit's maintainers, in the repository's AGENTS.md").

**Grouping rows into suggestions.**

- Every planning row appears in a From cell. A `reject`, `defer` or `keep` row never does: it belongs in Not
  copied or Already ahead.
- Rows that change the same files, or the same behaviour, and would be reviewed together form one suggestion.
  Prefer each planning row in exactly one suggestion; a row that matters to a second suggestion is named under
  that one's Dependencies.
- A row that seems small is not dropped: it becomes tier 3, or tier M when its evidence is thin. A writer who
  thinks a row's action is wrong changes it in `catalogue.md` with the reason in its Reason cell and reruns the
  checker on the catalogue first; the plan never leaves a planning row out without that trace.

**The suggestion block.** One block per suggestion, after the table, in table order, headed
`### Suggestion <No.>: <the Suggestion cell>`, with these fields in this order:

| Field | What it holds |
|---|---|
| Change | the files, skills or rules it changes, by name |
| Already shipped or in flight | what the target holds or has under way: the rows' kit evidence, and the branch, pull request or spec from the work-in-flight list; "none found" with the phrasings searched; for each `partial` row of From, its `covers:` clause (below) |
| Problem in the target | the measured problem with its citation, or the words "no measured evidence" with what was searched in the target's own lessons, retrospectives and hand-offs, and the known word that showed the search can find a hit (or "not searched") and what the value rests on instead; search them for each row before you rank, because of 94 rows at least 15 that were listed without a case had one on record |
| Source mechanism | what the source does, cited at its pin, the forces that make it work there, and each row's evidence grade ("A.03 B2, C.07 C2") |
| Why it fits | the five attributes, one line each: relative advantage against the named target practice; compatibility with the target's hard constraints; complexity, build plus upkeep; trialability, whether it can ship report-only or opt-in; observability, what shows that it worked |
| Counter-argument and answer | the strongest reason not to build it, and the answer |
| Cost | S, M or L, and what makes it that size |
| Risk | what could break, and for whom |
| Success measure | the measure, its baseline, and the result that would refute it |
| Dependencies | other suggestions, owner decisions and packs it needs |
| Overlap | another analysis or work in flight touching the same files, by name; or "none found" |

The source's area cards (problem, forces, solution, when not to use, known uses) feed Source mechanism, Why it
fits and Counter-argument; cite them, do not copy them whole. Why it fits starts from each row's Reason, the
behaviour compared and the attribute that decided, because the reader who judged the evidence wrote it.

**A `partial` row carries its `covers:` evidence.** A suggestion that rests on a `partial` row is built for a
gap: the kit does part of the job, the source does more. Without the gap a reader sees "the kit has one" and
drops the suggestion, or sees the source's practice and builds what the kit already does. The row's Kit
evidence cites the kit's mechanism and its Reason names what it lacks; the block states both in one clause under
"Already shipped or in flight", in the form of the `covers:` clause practice-fit asks of a `have` or `better`
row ([catalogue-format.md](../../practice-fit/references/catalogue-format.md), [verdicts.md](../../practice-fit/references/verdicts.md)):
`covers: <kit citation> <the surface it handles>; the source also handles <the surface only it handles>, which
the kit does not`. Why it fits then names that gap as the relative advantage.
A block whose `partial` row has no clause, or whose clause names no surface the kit lacks, is a Major finding
of the plan review: it says "exists" where the row says "covers part". Copy the clause from the row, never
write it fresh, and when the row has none, send it back to the catalogue (SKILL.md, rule 6) first.

> **Bad:** The kit already has a close line, so this adds a second one. (Existence only: no surface, no gap.)
>
> **Good:** covers: `skills/close-review/scripts/close_line.py:40-72` the close line over git and the
> lessons; the source also handles an open sub-task that blocks the close, which the kit does not. The gain is
> the blocking case alone.

**Calibration, the Problem field:**

> **Bad:** Agents sometimes forget the checklist. (No count, no citation, no denominator.)
>
> **Good:** No measured evidence: no lesson, retrospective or hand-off in the target records a missed checklist
> (searched: "checklist"; "skipped step"). The value rests on the source's own record of the bug class
> (commit:3f2a9c1, grade C2) and on fit.
>
> **Good:** 3 of 12 hand-offs in the target's hand-off folder carry no close line, counted by a grep for the
> line's literal over that folder.

## One number, everywhere

A suggestion number appears in several sections, and the checker reads only the Suggestions table, so the writer
keeps them in step:

- The numbers of the block headings, of the build-list items and of the Traceability rows are each exactly the
  Suggestions table's numbers, and the numbers of the Measure first rows are exactly its tier `M` numbers.
- Build grouping's Suggestions cells, the Lessons' `gap: <No.>` cells and the onboarding view's Upstream cells
  name only numbers of the Suggestions table.

The first bullet is checked by comparing lists of numbers, never totals: a total still matches when the wrong
block was deleted. Each command prints one sorted list:

```sh
awk -F'|' '/^## 2\. Suggestions/{t=1; next} /^## /{t=0} t && $2 ~ /^ *[0-9]+ *$/ {print $2+0}' "<run>/plan.md" | sort -n
sed -nE 's/^### Suggestion ([0-9]+):.*/\1/p' "<run>/plan.md" | sort -n
sed -nE 's/^- ([0-9]+)\. .*/\1/p' "<run>/plan.md" | sort -n
awk -F'|' '/^## 10\. Traceability/{t=1; next} /^## /{t=0} t && $2 ~ /^ *[0-9]+ *$/ {print $2+0}' "<run>/plan.md" | sort -n
awk -F'|' '/^## 2\. Suggestions/{t=1; next} /^## /{t=0} t {gsub(/\\[|]/, "")} t && $2 ~ /^ *[0-9]+ *$/ && $4 ~ /^ *M *$/ {print $2+0}' "<run>/plan.md" | sort -n
awk -F'|' '/^## 3\. Measure first/{t=1; next} /^## /{t=0} t && $2 ~ /^ *[0-9]+ *$/ {print $2+0}' "<run>/plan.md" | sort -n
```

The first list holds as many numbers as the checker's `read: plan.md, <lines> lines, <n> suggestions` line says,
and the second, third and fourth print the same list. The fifth, the tier `M` suggestions, holds as many numbers as
the `M=` of the checker's `tier:` line, and the sixth, the Measure first rows, prints the same list. A difference
names a stale or missing block, item or row: fix it and run the lists again. The fifth drops each `\|` before it
splits a row, so a literal pipe in a Suggestion cell does not move the Tier column. The third command reads the
build-list items, which is why no other list in the plan opens a line with a number and a full stop after `- `.
The cross-references of the second bullet are read, not listed.

## Tiers, cost, urgency and order

A tier sets the order, never whether a planning row is planned: coverage comes first, and the weak items are
measured before they are built instead of being dropped. There are no scores: never add, multiply or average
the inputs, and never show a number with decimals; show the inputs (the five attributes, the rows' grades, the
cost, the urgency) and let the tier follow from them.

| Tier | Meaning | A suggestion goes here when |
|---|---|---|
| `1` | do next | its relative advantage over a named target practice is clear, and the target has a measured problem it removes, or it is urgent |
| `2` | worth doing | the advantage is clear, and the value rests on the source's evidence and fit, with no measured problem in the target yet |
| `3` | narrower or later | it pays only in a case the target does not have yet (a scale, a host, a team size), or the advantage is small against its upkeep |
| `M` | measure first | its From holds a `measure` row, or its value fails without a named fact about the source or the fit that nobody has measured; it is built as a slice that starts with the measurement (see "Measure first") |

No measured problem in the target, on its own, makes a suggestion tier 2, never tier M.

**Cost**, starting values, not calibrated: `S` a few lines in one or two files, within one session; `M` several
files or a new reference file, about one session; `L` a new skill or script, or a change across many files,
more than one session. The target's own measured durations, where it keeps them, replace these.

**Urgent** is `yes` only for the security and data-loss classes: a gap that lets untrusted text run or act as
instructions, a write that can destroy work nobody committed, a leak of private data. Everything else is `no`,
however valuable.

**Order**, in this sequence: urgent items; then a suggestion others depend on, before those others; then a
tier M slice whose result decides a tier 1 or 2 item; then tier 1, tier 2, tier 3 and the remaining tier M
slices. Within a tier, put the smaller cost first when the value is alike, and keep suggestions that share files
next to each other, in one build group.

## Measure first

One row per tier M suggestion:

```markdown
| No. | What is measured | How | Closes with no build when | Record |
|---|---|---|---|---|
| 7 | <the fact the value depends on> | <the command or reading, on which data> | <the result that ends the slice> | <the file that keeps the result> |
```

When the suggestion's From holds `measure` rows, the row is copied from them, never written fresh: each one's
Reason ends with `falsifier: <what is measured, and the result that refutes it>; closes with: <the record>`
(catalogue-format.md, "Reason"), written by the reader who judged the evidence. What is measured and Closes with no
build when come from the falsifier, Record from `closes with:`; How is the writer's, the command or reading that
takes the measurement. Two `measure` rows join their falsifiers with `; `. A `measure` row whose Reason lacks the
label goes back to the catalogue (SKILL.md, rule 6): add it there and rerun the checker before writing this row.
Only a tier M suggestion with no `measure` row (its value rests on a fact nobody has measured) has its row written
by the plan's writer: the fact, and the result that refutes it.

A measure-first slice is falsifier-first: its first task is the measurement, and when the measurement finds
nothing, the slice closes with its record and builds nothing. That outcome is a result, not a failure.

## Not copied, and Already ahead

**Not copied** lists every `reject` and `defer` row of the catalogue:

```markdown
| Id | Practice | Action | Reason | Reopen trigger |
|---|---|---|---|---|
```

The reopen trigger is an event or a piece of evidence someone can observe ("the target adds a second host",
"a lesson records a lost edit"), never "later" or "if needed". Its row count equals the checker's `reject` plus
`defer` counts.

**Already ahead** lists every `keep` row whose kit status is `better`, the rows that bound what is worth
copying:

```markdown
| Id | Practice | Where the target is ahead |
|---|---|---|
```

The third cell names the target practice with its kit citation. Its row count equals the checker's `better`
count, because kit status `better` allows only `keep`. Rows with kit status `have` stay in the catalogue; their
number is in the checker's counts under Method and limits.

## Lessons the source learned the hard way

Every lesson the area files list (what the source changed, dropped or reverted, and why), mapped to the target:

```markdown
| Lesson | Source evidence | Target |
|---|---|---|
| <what the source learned, one line> | commit:<hex>; <path>:<line> | met: <kit citation>; covers: <kit citation> <the surface> |
```

The Target cell is `met: <kit citation>`, `gap: <suggestion No.>`, or `gap, not copied: <catalogue id>` when the
matching row was rejected or deferred. A gap with neither is a missing catalogue row: send it back to the
catalogue before the plan is finished.

**The Target cell ends with the row's `covers:` clause**, copied from the catalogue row the lesson maps to (the
form is the one above, "A `partial` row carries its `covers:` evidence"):

```markdown
| a mirrored rule folder drifted from its source | commit:<hex>; <path>:<line> | met: <kit citation>; covers: <kit citation> <the same surface the lesson is about> |
| a dry run printed counts, never the files | commit:<hex>; <path>:<line> | gap: 4; covers: <kit citation> <the counts>; the source also handles <the file list>, which the kit does not |
```

- `met` needs it: the clause names the kit line that handles the same surface the lesson is about, so a mechanism
  that only shares a name (a file, a folder or a flag) is not `met`. A `met` lesson whose row has no clause goes
  back to the catalogue.
- `gap: <No.>`, where the suggestion rests on a `partial` row, repeats that row's clause, so the lesson shows the
  part the kit handles and the part it does not. A scope cut (SKILL.md, phase 8) rewrites only the `gap: <No.>`
  part into `gap, not copied: <id>`; the clause stays.
- A gap whose row is `absent` has no clause: its kit evidence is the `searched:` phrasings. In a release window, the mechanisms the window removed are lessons too, each
citing the commit that removed it.

## Decisions, and the questions that lead to them

Ask the owner only what the writer cannot settle: a scope cut (another repository, a host, a pack, consumers),
a choice between options that build different things, a cost only the owner can accept (an `L`, a new
dependency, a `depend` row), or a rule only the owner can change. Settle everything else, and log it under
"Choices made without asking" in Method and limits. In onboarding mode the team answers in the owner's place.

Each question stands on its own, at most three a run:

```markdown
**Q1. <the question, one plain sentence>**
- What goes wrong without an answer: <the concrete failure>
- <Option one>: builds <what>, costs <size>
- <Option two>: builds <what>, costs <size>
- My recommendation: <option>, because <reason>
- Defined here: <each id or name the owner may not know, one plain clause each>
```

**Calibration:**

> **Bad:** Q1: S4 vs S7 for host parity? (Recommended: a). No failure named, ids undefined, options are labels.
>
> **Good:** Q1. Should the plan treat the second host as supported? What goes wrong without an answer: two
> suggestions (4, a guard for file edits, and 7, a check that runs at session end) would be built for a host
> nobody tests, or left out where users need them. Supported: build both and add one smoke session per
> release, cost M. Declared but untested: build only the documentation part of 4, cost S. My recommendation:
> declared but untested, because no session on record has run the second host.

The section holds this table from the first draft, each question with Answer `open` until the owner answers:

```markdown
| Id | Question | Answer | Date | What changed in the plan |
|---|---|---|---|---|
```

A question left unanswered stays `open`, with the suggestions it blocks in the last cell; the hand-off carries
it as a parked decision.

## Build grouping

```markdown
| Group | Suggestions | Shared files | Why together |
|---|---|---|---|
```

Below it, **Rules that bind the build**: every rule of the target that each build must follow (line caps,
privacy, the gate commands, commit and branch rules), each with its `path:line`. Read them in the target's
instruction files at the pin (the target export the brief names), under the headings the target index lists; the
index holds headings, not rules, and the working tree at another commit is never the source.

## Method and limits

Bullets, each from a file or a command, never from memory:

- **Pins**: source and target, as in the catalogue header.
- **Mode and depth**: from `scope.md`. In a release window, the window as the catalogue's `Source window` field
  gives it, and the releases with tag, date and commit from `scope.md`. In onboarding, the scope (user, project or
  both), what was left out (installed plugins, the kit's generated blocks, session history) and the installed
  packs' versions, from `scope.md`. In a rescan (delta mode), the old run's plan, where the suggestions of
  the rows not re-judged still live.
- **Agents and tokens**: the agents table of `CHECKPOINT.md` (role, model, tokens as the host reported them) and
  its total.
- **Claim check**: claims checked, with how many were confirmed, partly confirmed and refuted, how many were left
  with no verdict (not checked), and the planted false claim's result, from `claims.md`.
- **Checker**: the command and the lines it printed: `read:`, the counts, `planning rows: <n>, in suggestions:
  <n>`, and in onboarding the `local items:` and `kit skills indexed:` lines.
- **Not read**: the unread surfaces with their reasons, the hidden-text hits, and source text addressed to the
  agent, from `scope.md`. In onboarding, also every local item of `map.md` no catalogue row came from, by its
  Path, as not judged, with why ("Onboarding view").
- **Choices made without asking**: each routine choice and why.
- **Reviews**: the plan-critic record lines and saved review files, added after the review.

## Traceability

```markdown
| No. | From | Spec | Pull request |
|---|---|---|---|
| 1 | A.03, C.07 | | |
```

One row per suggestion, From copied from the Suggestions table, Spec and Pull request left empty: the planning
session fills Spec with the slice's spec folder, the building session fills Pull request. The table answers
"which spec and which pull request came from this analysis" for any later session.

## Onboarding view

Onboarding mode only. Two tables, with these exact headers:

```markdown
| Local item | Outcome | Kit counterpart | Upstream | From |
|---|---|---|---|---|
| project/.claude/skills/deploy | merge | plugins/core/skills/post-task-review/SKILL.md:12 | 2 | A.01, A.02 |

| Kit skill | Pack | Folder | Why it matters here |
|---|---|---|---|
| release-readiness | core | plugins/core/skills/release-readiness | <one line> |
```

- **Local item**: the item's Path from `map.md`'s local-items table, copied as map.md writes it: a folder or a
  file, or `<folder>/bindings.md#<name>` for a hook binding, an MCP server or a command rule,
  the folder `project`, `user` or
  `user/project` (the personal files). A pipe in the name keeps its escape, so a hook whose matcher is
  `Edit|Write` is the one cell `project/bindings.md#PreToolUse Edit\|Write`. A binding whose name was
  redacted to `-`, or whose name another row of the same `bindings.md` also has, is cited by its line
  with its Name and File cells after it, `<folder>/bindings.md:<line> (<name>, <file>)`, as in
  `project/bindings.md:3 (PreToolUse Bash, .claude/settings.json)`: the team reads there which file to change.
- **From**: catalogue ids separated by `, `, never empty; every catalogue row is in exactly one item's From. A row
  came from the item that holds its first Source evidence citation: a citation under a folder or file Path belongs
  to that item, and a citation into `<folder>/bindings.md` belongs to the `#<name>` or `:<line> (<name>, <file>)` item whose
  entry holds the cited line. A `bindings.md` line whose Name was redacted to `-` (it looked like a key) is still a
  hook, server or command rule the team has: it is an item, cited by that line, `<folder>/bindings.md:<line> (-, <file>)`,
  and a citation of that line belongs to it. Only a manifest's `in <path>` line is no item, because the
  hooks and servers it points to are the named file's own lines: a row whose first citation is such a line goes
  back to the catalogue (SKILL.md, rule 6) for a citation that lies within an item before the view is written.
- **An item no row came from** (an area reported unread, a file the readers found no mechanism in, a path the copy
  failed on) is not a row of this table: Method and limits lists it by its Path under "Not read", as not judged,
  with why. An empty From would derive `replace` from no rows.
- **Outcome**: `conflict`, `replace`, `keep` or `merge`, derived from the rows in From, never chosen; verdicts.md
  gives the rules, the first that fits wins, in that order.
- **Kit counterpart**: one kit path citation for `replace`, `merge` and `conflict`; `-` for `keep`.
- **Upstream**: the suggestion numbers whose From holds any of the item's planning rows, separated by `, `, or `-`.
- **Kit skills lacking** (the second table): every row of `target-index.md`'s Skills table whose Folder is not a
  path prefix, by whole segments, of any catalogue row's Kit evidence citation; Folder is the join key. A skill
  whose files were not read, matched only by its manifest summary, stays in this table, its Why cell naming the
  local item it may cover.

The page's "Your steps" and "Kit skills worth starting with" come from these two tables.

## The checker, and what it does not check

```sh
(cd "${CLAUDE_SKILL_DIR}/../practice-fit/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage verdicts --plan "<run>/plan.md" --source-root "<source tree at its pin>" --target-root "<target tree at its pin>" "<run>/catalogue.md")
(cd "${CLAUDE_SKILL_DIR}/../practice-fit/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage verdicts --plan "<run>/plan.md" --onboard --target-index "<run>/target-index.md" --source-root "<source tree at its pin>" --target-root "<target tree at its pin>" "<run>/catalogue.md")
```

The second line is the onboarding form; it adds the count lines `local items: <n> (replace <a>, merge <b>, keep
<c>, conflict <d>)` and `kit skills indexed: <m>, cited: <k>, listed as lacking: <l>`. Both print `plan path
citations: <n>, resolved: <m>`; a root left out leaves its tree's citations `not checked`, never passed.

- **Exit 0**: copy its count lines into Method and limits, and take every count the page quotes from them.
- **Exit 1**: each problem names the file, line, row id and rule (a planning row in no From cell, a From id
  not in the catalogue or not a planning row, a tier, cost or urgent value outside its vocabulary, a duplicate
  suggestion number, a path citation anywhere in the plan that resolves under no root, a shortened one above all,
  a catalogue rule, or in onboarding a local item's coverage, outcome, counterpart or Upstream cell, or the
  lacking list). Fix and rerun: a `plan citation` problem names the whole paths that end in the shortened one.
- **Exit 2**: it could not measure (no Suggestions table, a wrong header, an unreadable catalogue; in onboarding, a
  missing `--target-index`, no local-items table, or an index with no Skills table). Never a pass: fix and rerun.

Code checks the Suggestions table against the catalogue, every path citation against the trees and, with
`--onboard`, the onboarding view; whether a resolved line says what the plan claims stays the claim check's. The page's
form, the blocks, the tier each suggestion got, Not copied, Already ahead, the lessons, the questions and the
numbers of "One number, everywhere" are read by the writer and the reviewers: compare the two row counts of "Not
copied, and Already ahead" with the checker's counts, and compare the number lists of "One number,
everywhere", before handing the plan on.
