# The Overview and Changes After Approval

Every Medium and Large spec has an overview, `.specs/{task-name}/overview.md`. The reviewer, the
person who approves each gate and agrees to changes after approval, reads it before any other
document of the spec, and it holds the spec's one log of changes after approval. A Small task gets
none, and neither does test-planner's ticket-entry checklist: neither has spec documents to index.

These terms have one meaning here and in every skill that points to this file:

| Term | Meaning |
| --- | --- |
| the change log | the overview's Changes after approval. "The Deviations Log" names only the old table at the end of `tasks.md` |
| the spec's Documentation Impact table | the table in `design.md`, or in a Medium `spec.md`. It is not the matrix of post-task-review's Step 7, which is the project's code-to-docs matrix |
| the closing report | post-task-review's report when the spec closes |
| touches an id | the change alters that scenario's text or what satisfies it |

## The overview

### When it is written, refreshed and shown

| Moment | What to do |
| --- | --- |
| The first gate | Write the overview from the template before the plan-critic step, so plan-critic reads it with the document, with a D row for each decision and a Q row for each open question the document raises |
| Every later gate | Refresh it before the plan-critic step: a D row for each decision and a Q row for each open question the document under review raises, and the approval events since the last gate |
| After the plan-critic step | Update it for anything that review changed |
| Each STOP | Show the overview first and name what is new since the last gate, then show the document under review |

**New since the last gate** means the rows whose Gate is the current gate, plus the CH rows dated
since the last gate, plus any Answer or Approval cell filled since. Naming them spares the reviewer
a comparison of two versions. When the reviewer asks for a revision at a gate, update the overview
together with the document before you show them again, because the reviewer reads the overview
first and takes it as current.

### The seven sections

The file opens with the title `# Overview: {task-name}` and one lead line,
`> Read this first. It indexes the spec: one-line gists and links, never the content itself.`
Seven sections follow, with these headings, in this order, and no eighth:

| # | Heading | Holds |
| --- | --- | --- |
| 1 | `## What and why` | at most five plain lines, the last one the task's size: `Size: {Medium or Large}, judged {date} by {who}, because {the answers or the score that decided it}`; a size the person changed names them |
| 2 | `## Documents` | `\| Document \| What it holds \| Approval \|`, one row per spec document other than the overview itself, in reading order |
| 3 | `## Key decisions` | `\| Id \| Decision \| Detail \| Gate \| Approval \|` |
| 4 | `## Main risks` | `\| Id \| Risk \| Detail \|`, up to five R- ids from the risk table |
| 5 | `## Open questions` | `\| Id \| Question \| Who answers \| Blocks \| Gate \| Answer \|` |
| 6 | `## Changes after approval` | `\| Id \| Date \| Was → now \| Why \| Kind \| Agreed \| Updated \|` |
| 7 | `## Human docs to update` | one line linking the spec's Documentation Impact table |

- **Rows are one line each.** The Detail column links the section that holds the detail. The
  overview never restates a section: a second copy drifts on the first edit.
- **Gate** is the gate that proposed the decision or raised the question, named by the document
  under review: `requirements`, `design`, `tasks`, `test-cases` or `test-plan`; `spec` for the
  single Medium gate; `implementation` for one taken after approval.
- **Open questions** keeps a question after it is answered: the Answer cell stays empty while the
  question is open, and then holds the answer, who gave it and when. Only an explicit pick fills it (at
  a gate the person handed over, an answer in the form SKILL.md's Stage Approval Protocol gives):
  a bare "proceed" is permission to continue work that needs no decision, not the recommended
  option of every open question, so ask each one in the dialog and record only the pick. Asked that
  way in one task, the reviewer chose a non-recommended option for one question, and it reopened
  five tasks.
- **Human docs to update** is one line: a link to the spec's Documentation Impact table.
  `references/human-docs.md` in the `post-task-review` skill says how that table is filled, built and closed.
- **Before a design exists** (the requirements gate of a Large spec), Main risks and Human docs to
  update each read `Set at the design gate.`

### Approvals are events

An Approval cell records events, never a state: a state has to be kept true by hand and goes stale,
while a dated event stays true.

- The form is `approved <YYYY-MM-DD> by <who>`. A later event is appended to the same cell, as in
  `; re-approved <date> by <who> (CH-03)`.
- The cell stays empty until its event: a decision's Approval cell is empty while the decision is
  proposed.
- Approving a document approves the decisions that carry its gate, so their Approval cells get the
  same event. A big decision that was asked by itself (SKILL.md, Stage Approval Protocol) gets the
  event of its own pick, and stays empty without one.
- **A stop that the person waived is recorded as waived:** `waived <YYYY-MM-DD> by <who>: "<their
  words>"`, in the document's cell and in those of the decisions that carry its gate. It says that
  nobody approved the text, which a later reader has to know, so it never becomes `approved` unless
  the person approves the document after all: then that event is appended.
- **A yes with a condition ("yes, once the review has run") is no approval yet.** It counts when
  somebody other than the document's writer has seen the condition met: `approved <date> by <who>,
  on the condition that <it>; met <date>, seen by <whom or which check>`. Two gates in one day got
  a yes of this kind.
- **Fill an empty last cell, an approval or an answer, by replacing the row's trailing `| |` with
  `| <text> |`,** then run the check below, as after any other change to a row. Text typed after the
  empty cell doubles the pipe, and a pipe inside code splits its cell unless it is written `\|`: a
  page drops every cell past the last column. A blank line above a row takes it out of its table.
  Correct each row that the check names, until it prints `OVERVIEW OK`. It does not see a row that
  stands in a quote, or in a list from four columns on.

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint overview "<absolute path of overview.md>" --project "<absolute project root>"
```

### Ids and the one writer

- **Where an id is defined.** D- (decisions), Q- (questions) and CH- (changes) only in the
  overview; R- (risks) only in the risk table, which is in `design.md`, or in `spec.md` for a Medium
  spec. A cited id with no definition, or with two, is a plan-critic finding.
- **How an id is written.** Two digits: `D-01`, `Q-01`, `CH-01`, `R-01`. Bare inside the spec's
  documents and `<slug>#D-01` anywhere else, because every spec numbers its own.
- **Never renumbered, never reused.** Hand-offs, commits and reviews cite these ids, and a number
  given to a second thing would point every older citation at it.
- **One writer.** Only the session that holds the spec writes `overview.md` and gives out D-, Q-
  and CH- ids. A lane, a phase worker or a sub-agent reports its change in its hand-back instead,
  because two writers would give out the same number.
- **The builders land while the spec's documents are being updated** (three units wrote change lists
  during one pass, and four fixes landed in the 20 minutes of another): count their build reports again
  at the close (`wc -l`), and put what landed late into the next pass's rows. A pass that leaves
  something open says so in its report; the next pass starts from that, then takes the list in its
  brief. A builder's list of the cases a change touches is only a start: search `test-cases.md` for the
  changed line's own name before the pass closes. A script that counts ids reads a range
  (`TC-80 to TC-83`) and a three-digit id, tells `S01` from `S-01`, and is fired at a planted one first.
- **A changed contract reaches the shared fixtures before the rows,** or one new required input turns
  every case on them red for an unnamed reason. A case whose Source cell gains a requirement id gets
  its matrix row in the test plan in the same pass.

### Size

The part above `## Changes after approval` stays within about 60 lines, so that it stays an index
and does not become one more document to review. When a refresh would pass 60, shorten the gists of
approved rows first, and never drop a row: a dropped row hides a decision, a risk or a question.
The change log is not counted, because it grows with the work.

### A project with no overview template

The template is `.ai/templates/overview.md`. A project set up before the kit shipped it has none:
start from the kit's own copy,
`${KIT_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/ai/templates/overview.md`, never from an earlier
spec, and say so when you show the overview, so the user can run kit-setup again, which adds the
missing template and leaves the project's other templates as they are. The seven sections above are
the whole structure, so a missing or older template still yields the same file.

## Changes after approval

Once a document is approved, every difference between the work and the approved text is a change
after approval, and each one gets a CH row in the change log: its id, the date, what was and what
is now in one line, why, the kind, who agreed and when (or the delegation it went ahead under),
and what was updated (documents and sections, tasks, tests). The log lives in the overview because
the overview exists from the first gate and is the file the reviewer already reads; `tasks.md`
keeps only a pointer to it. Ticking a
task's Status, or a Done cell of the spec's Documentation Impact table, is progress, never a change
after approval.

### The three kinds

Sort every change into one kind before the work goes on:

| Kind | Meaning | Example | What happens |
| --- | --- | --- | --- |
| `detail` | the approved meaning is unchanged | an extra file, a helper, a different test layout | log a CH row; approved documents are not edited; Agreed reads `none needed` |
| `design` | how, inside the approved scope | a different approach, component or interface; a model, version or default downgraded from the design | edit the approved section in place under the line `> Changed after approval: CH-nn`; log a row; the reviewer agrees before the tasks that depend on it go on, unless it falls in a class of decisions the reviewer delegated (Agreed reads `delegated (<ruling, date>)`); re-reconcile the test plan if the change reaches it |
| `scope` | what is delivered | an AC-, UC- or NFR- id added, dropped or changed | STOP and ask the reviewer; record the answer; retire or add ids, never renumber; re-run test-planner's Step 1 (harvest) for the affected ids, then its Step 7 (reconcile); log a row |

**Never a detail.** Two triggers are mechanical: a change that touches an AC-, UC- or NFR- id, or a
"Files NOT to modify" entry, is never a `detail`. When unsure, take the higher kind: a change
logged too low goes on without the agreement it needed, while one logged too high costs only a
question. Give each change that touches such an id a row of its own; a row holding several
changes takes its most serious one's kind. One `detail` row of six loose ends, judged by its gist,
hid two that needed the reviewer: how an AC is checked, and a stop rule an NFR bounds. A row whose
Updated cell names a spec document (spec, design, tasks, test plan) is
`design` or `scope`, never `detail`, and each document it names carries a
`Changed after approval: CH-nn` line for it: in one spec 6 of 15 `detail` rows had edited approved
text. After writing a row, grep each document its Updated cell names for the row id. A row that
swaps an approved rule for a record to be kept (a table, a file, a count) names who writes it and
where, and the same step puts it into every brief that copies the old text: grep the briefs for the
record's name before dispatch, and use `grep -E` when a pattern holds `{}` or `()`.

**Search before you log a `detail`.** Search the approved documents for each number, name and answer
the change alters. A hit makes the row at least `design`, even when you did not edit that sentence:
correct each criterion that holds the old answer (one still expected "4 of 4 dropped" after the rule
had changed), and run any reader trial of the old text again. In the same commit correct each pass
value that measures the text itself (its line count, `numstat`, a hunk header).

### The marker line and the Agreed cell

A `design` change edits the approved section in place, under the line
`> Changed after approval: CH-nn` with the row's own number. The line tells a reader of that
document that the text under it is not what was approved, and the CH row keeps what it was. The
Agreed cell records the reviewer's answer as an event:

| Agreed cell | When |
| --- | --- |
| `none needed` | a `detail` |
| `agreed <date> by <who>` | the reviewer agreed to a `design` or `scope` change |
| `refused <date> by <who>` | the reviewer refused the change: the row stays as the record, and the work follows the approved text or stops |
| `delegated (<ruling, date>)` | a `design` change in a class of decisions the reviewer delegated: it goes ahead as "stated, work continues", and it is not the reviewer's agreement |
| empty | the reviewer has not answered yet and no delegation covers the change: the tasks that depend on a `design` change wait, and a `scope` change has stopped the work |

**Refute a row's facts before a person reads it,** because a person approves the words, not any
check behind them. Before a change row, the answer to a question or a request to approve a change goes
to them, have a fresh reader attack its facts (taste aside) and list what it omits, such
as a commit no review has read; cite the file or command beside each precedent, lifetime and
mechanism it rests on; and read the repository that holds an "unknown" before you write the word. In
one round of six rows and a question, such readers corrected a fact in five of the seven: a
precedent, a lifetime, an "unknown" that a checkout in the workspace answered, a cause and a
premise. A commit message slips the same way (one subject put behind a flag what the spec's scope
sentence leaves outside it): compose the subject last of all; test its noun phrases against those
sentences, one by one, ahead of the first push, since later a fix needs an amend and a forced push.

**A delegation is never an agreement.** When the reviewer delegates a class of decisions, record
it in the decision or question row it answers: their words quoted, the date, the decision and its
reason. A `design` change inside that class goes ahead as "stated, work continues", and its Agreed
cell reads `delegated (<ruling, date>)`, naming that ruling; never write it as `agreed` or show it
as the reviewer's agreement. `agreed <date> by <who>` records only the reviewer's own answer, with
its source named when it was relayed, and that answer, or a refusal, replaces the `delegated` cell
when it comes. A `scope` change never goes ahead under a delegation: it stops the work until the
reviewer answers. The next reply to the reviewer and the pull request text give one plain line per
`delegated` row, saying what a user will see differ. Where a plan makes such rows a gate or close
precondition, ask them as one question when they are stated, and have the close request name the
record of each answer.

### Re-baselines and change-row upkeep

Each of these left an approved spec saying something false while every checker passed.

- **When a fix adds an id,** grep every document of the spec for ranges and lists that end at the
  previous last id (`grep -n 'CH-[0-9]* to CH-'` plus each marker line) and update them in the same
  pass.
- **When writing an option's exact edits,** grep the whole spec folder for each answered id and the
  old value's key words, and list every hit as changed or deliberately kept; run the same sweep when
  applying, change the condition table that owns a changed case in the same edit, and rebuild each
  CH row's Updated cell from a grep of `Changed after approval: CH-nn` across the documents, not from
  the apply's list.
- **When a row alters a rule, a default, or the name or meaning of a term,** sweep the whole spec folder
  before you write the markers, not only the documents the decision names: for the symbol and the term
  itself, for every old wording (tasks and test cases put design text in words of their own), and for each
  requirement that speaks of all, both or any of the term (In Scope lines, ACs, NFRs). The row's Updated cell
  lists each marked document, and each such requirement as revisited or as unchanged with the reason:
  a document named for one passage hides its others. Walk a new trigger to its end state on success,
  and have a brief that narrows the scope cite the row that says so. One new default left the old
  rule in two tasks and three test cases, one of them the result a tester checks against; one widened
  term left an In Scope line and an AC behind, and nobody had said where its new trigger ends.
- **Before you call a change that touches many places applied,** reconcile by script (a live task
  cites each live case; a dropped id stands only beside its dropped note) and have a reader who
  edited nothing sweep the folder with two questions: what is left over (index rows, counts, stream
  states and ticked boxes too), and where do two documents disagree. When several editors apply it,
  compare your brief's wording with the design before dispatch, because each editor copies its
  paraphrase, and give them the facts as they stand after the last code commit, or check those facts
  again at the end. Three editors accounted for each of 264 grep hits, and two such readers still
  returned 30 overlapping findings, 7 of them major, over six documents, as accounting only
  checked that hits were dealt with.
- **Before editing a passage under a marker,** search the overview and the Deviations Log for every
  id that names that passage and reconcile them all in the one edit: an edit for one change can
  re-assert an earlier ruling's superseded wording.
- **Write a marker bare** (`> Changed after approval: CH-nn`) or with a dated event once it has
  happened ("agreed by the owner <date>"), never with a pending state; when an agreement is
  recorded, grep the spec folder for that marker and update each one. A marker over dropped text
  also says where that text ends ("the dropped text ends here"): one without an end made the live
  list items below it, a task's criterion and three checks, read as dropped.
- **Fixes from a cold read or a route review after an approval gate are changes after approval:**
  write the CH row in the same step as the fix, citing the finding, and before calling the table
  complete at the close, diff the commits after the last approval against the spec's ACs and
  decisions.
- **Check was/now quotes whole:** run the quote check on the exact text the draft prints, a line wrap
  read as one space, and treat 0 or more than 1 hits as a failure, with a planted control on each
  side. A checker of "old text absent" counts the old text outside the new text's occurrences
  (an insertion keeps it inside) and prints both counts; a log names an old phrase by paraphrase.
  Quote a replaced passage by its first and last sentence and check that the last one ends it, and
  re-run the quote check after every fix pass that edits a quoted document. Fire the checker's two
  planted pairs (an absent old text with a present new one, and a present old text) in the same
  run, and mark a pair that a later edit reshapes on purpose as superseded where the pairs are
  listed.
- **A change to approved documents that someone else is editing** lands as an anchored edit script
  (each anchor must occur exactly once, all or nothing, the spec's own checkers as its verdict) with
  a selftest, for the owner to apply between builds; one reviewer re-derives every restated count.
- **When re-baselining,** diff the project's rule documents between the two bases
  (`git diff <old-base>..<new-base> -- AGENTS.md CONTRIBUTING.md <maintainers' guide>`) and test each
  added rule against every task's landing, not only against the files the spec names; rerun the
  Documentation Impact searches and compare their hits, and sweep the files the base move changed
  for the claims the change alters (a count, a timing, a scope). Whether a file the plan edits moved is
  asked of its blob ids (`git rev-parse <base>:<path>` on both bases), never of its line count: two files
  had changed by 16 lines added and 16 removed.
- **A re-baseline's "added since approval"** is checked at the approval commit
  (`git cat-file -e <approval-base>:<path>` and a grep there) before it is written: a test that
  changed is not a test that was added.
- **After a re-baseline, diff each document against its `*.approved.md` copy** and require every
  changed hunk, progress ticks aside, to sit under a marker, with each marker's CH row naming the
  passage in its Updated cell. A hunk that only a `detail` row covers was sorted too low: raise the
  row to `design` or `scope` and add the marker. Work from the diff, never only from the change list:
  passes that worked from the list missed three changed passages that only the diff showed.
- **Name a version or schema step as "the next after the base's", never a number,** and at build
  start search every origin ref for the next number with a control hit on the current one.
- **Keep the exact text of a planned edit in the plan only,** fenced with `~~~` so that a code fence
  inside it cannot cut it short, and have the apply script read it there. Put every later edit of
  that text, a rewrap included, back into the plan, or a restack that applies the plan again drops
  the fixes. To prove it, apply the plan to an export of the base and `cmp` the result with the tip,
  once the check has caught a removed block and a changed word. That proof reads the plan with the same
  parser, so a block cut short is cut again and passes: compare each applied block with the plan's own
  read another way (its line count), not with the script's "applied". After you edit such a script, run
  every mode it has on the tree that mode is for, and anchor on the text each mode will meet. When a
  sibling layer's draft lags its shipped document, tell its owner, naming both: a review fix that never
  went back into the draft broke the script that inserts it, and a restack from the draft drops the fix.
- **When a plan gives each new line whole, a reviewer needs no apply script.** Compare the patch with the
  plan both ways: each added line of the diff stands in a fenced new-text block, and each line of those
  blocks is an added line, so an extra line shows too. Read the blocks of the new-text section only: an
  indented code block in a later section crashed one such check.

### Retiring an id

The requirements template's rule holds after approval too: never renumber, and retire an id rather
than reusing it. To retire one, remove the scenario and its tag (or the use case, or the NFR row)
from `requirements.md`, or from `spec.md` in a Medium spec, and name the retired id in the CH row.
The same change removes its rows from the test plan and its citations from the tasks, and the
number is never used again.

### A user override at a gate

At a gate, the Challenge Protocol can end with the reviewer insisting without new information. That
is a decision, not a change after approval: add a D row whose Approval cell reads
`user override <date>`. The decision list exists from the first gate, so the override has a home
even before `tasks.md` is written.

### A downgrade is a design change

A model, a version or a default downgraded from the design at implementation time is a `design`
change, however small it looks: the design named the value and the reviewer approved it. Log the CH
row, and give any config the downgrade leaves unused a comment that says in words why it is unused, so
it does not read as a bug.

### The parallel drafts are a review of the design

`tasks.md` and the verification plan are drafted in parallel by readers who must implement the
design, each reading the code to plan its half, so the drafts are also a review of it. In one task
the two drafters listed 24 and 19 defects with `path:line` evidence in a design that had passed two
plan-critic self-review runs, and five became `design` changes for the operator. Give each drafting
brief, the reconciling one included, a return field for the defects it finds in the spec
(`specDefects`), and bar it from editing the design: in another task three such returns held 22
distinct defects, missed by four review runs, an open redirect among them. So expect `design`
changes at the tasks gate, plan one decision round with the operator after the two drafts, and set
the build's estimate after that round, not before it.

### A spec that was already under way

A spec that had passed a gate before its project got this rule (its folder holds an approved
document and no `overview.md`) finishes under the old rule. Its changes keep going to the Deviations
Log at the end of its `tasks.md`, and no overview is added mid-way, so that one spec's changes stay
in one log. If its `tasks.md` is written from the new template, put the old table back under its
Deviations Log heading, `| Task | Deviation | Rationale |`, in place of the pointer. A re-baseline
that adds an overview anyway records the departure as a decision, and its CH rows cite the Log's
entries.

### The close

Before the spec closes, check the change log: every CH row has its Kind, its Agreed cell
(`none needed` for a `detail`) and what was Updated. The closing report lists the CH rows, so the
reviewer sees every change once more.

Under the `delete` choice the spec leaves the tree when its work ships: its record stays in git
history if it was ever committed, and nowhere if it was kept untracked, unless its decisions and
changes were first copied into the PR description. So under that choice, and when the project
records none (cleanup then deletes the spec too), copy the D and CH rows into the description of the
PR that ships the work (or its commit body when there is no PR) before the spec is retired.
`references/spec-folder.md` in the `plan-critic` skill names the choices a team has and where a project records its own.
