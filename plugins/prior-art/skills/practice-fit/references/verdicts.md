# Verdicts: kit status, action and grade

This file owns the verdict contract of the `prior-art` pack and the onboarding outcomes. The
catalogue format that carries it is [catalogue-format.md](catalogue-format.md);
`scripts/check_catalogue.py` holds the same vocabularies as constants and enforces the seven rules
below. Every other skill of the pack links here and restates none of it.

A row gets two separate judgements: how the target already meets it (the **kit status**) and what
to do about it (the **action**). A third cell, the **grade**, rates the evidence that the source's
mechanism works at all. Keeping the three apart is the point: a mechanism the target lacks can still
be a reject, and one with excellent evidence can still be n/a here.

## Kit status

| Kit status | Meaning | Kit evidence cell |
|---|---|---|
| `have` | the target does the same job on the same surface, read at a cited line | a `covers:` clause (below) |
| `better` | the target does it better on the same surface; the row bounds what is worth copying | a `covers:` clause, at the target's pin |
| `partial` | the target does part of it, does it on some paths, hosts or surfaces only, or has a similar mechanism on another surface | at least one kit citation; a `covers:` clause allowed |
| `absent` | not in the target or its work in flight, after at least two phrasings were searched | `searched: <phrasing>; <phrasing>` |
| `n/a` | the job does not exist in the target's context (another domain, scale or host), with the reason | empty; the reason goes in Reason |

**Coverage, not existence.** A row is `have` or `better` only when the target handles the same
surface as the source's practice: the same files, events, inputs or outputs. Its kit evidence holds
a coverage clause, `covers: <kit citation> <the surface it handles>`, the citation being the line
(or a branch or pull request, below) that handles that surface; the clause is the row's coverage
claim, `<kit citation> covers <surface>`, which the claim check reads. A mechanism that exists under
a similar name, or does the job on another surface (another file, folder, block, output or host),
makes the row `partial` at most, with Reason naming the surface it leaves out. In a scored rescan of
a repository, 5 of 12 missed findings were `have`, `better` or `met` rows whose cited mechanism was
real and handled another surface: other files, other blocks, a coarser output, all folders but one,
or one host's file.

Work in flight counts as the target. A mechanism that an unmerged branch or an open pull request
builds in code is `have` or `partial`, cited as `branch:<name>` or `pr:<number>`, never `absent`;
a `have` whose only kit evidence is such work writes `<ref> closed unmerged` as its Reopen trigger,
so the practice is not lost if that work dies. An open spec or task file is a plan with no code: it
makes a row `partial` at most, cited as `spec:<slug>`, so the plan's Overlap field sends the work to
it. `better` needs the target's lines at its pin: work in flight alone never makes it. The coverage
clause follows the same caps: a `better` cites a line at the pin in it, a `have` whose clauses cite
only a branch or pull request writes that trigger, and an open spec is never a coverage citation,
since it only plans the job. Rule 5 checks all of them.

**Read, or run.** A `have` or `better` row's Reason also says whether anybody ran the target's
mechanism, in a part of its own set off by `; `: `ran: <what was run, and what it showed>` or
`not run`. Reading shows what a line is meant to do: one analysis that ran nothing of its target had
set aside ten of fourteen real faults and gaps as rejected, postponed or already there, and most
needed one run to show. Run the target, never the source, on a throwaway project in a temporary
folder, in each layout the target supports; a gap the run shows makes the row `partial`, and no run
changes a grade. Write `not run` where your brief lets you write one file only, and where nothing
can be run (a rule an agent reads). The checker counts both marks, so a second look can start with
the rows nobody ran.

Rows whose job would land only in a target pack or repository the owner put out of scope
(`scope.md`) are `n/a`, with the ruling in Reason. A source area the owner cut is not inventoried
at all, so it has no rows.

## Action

| Action | Meaning | Required cells |
|---|---|---|
| `adopt` | take it as it is | Lands in |
| `adapt` | take it changed to fit the target | Lands in |
| `measure` | measure first: a falsifier-first slice that closes with a record when it finds nothing | Lands in |
| `depend` | use the source itself as a dependency | Lands in (who installs it, where, when) |
| `recommend` | recommend it alongside the target | Lands in (who installs it, where, when) |
| `defer` | wanted only when a named event happens | Reopen trigger |
| `reject` | do not copy | Reopen trigger |
| `keep` | the target already has it or is ahead | Reason, with `ran: ...` or `not run`; Reopen trigger when the kit evidence holds no path citation and names a branch or pull request (rule 5) |

The five actions `adopt`, `adapt`, `measure`, `depend` and `recommend` are the **planning rows**:
each must appear in a suggestion of the plan (`check_catalogue.py --plan`). `Lands in` takes one of
the four forms of [catalogue-format.md](catalogue-format.md): a path, a skill, a
`learning-consolidator` action type with its home, or an install.

## Grade

One letter for the source of the evidence, one digit for the claim, as `B2`.

| Letter | Source of the evidence |
|---|---|
| A | code at the pin with a test that exercises it |
| B | code at the pin without such a test |
| C | the project's own docs, design records, changelog or commit messages |
| D | issue or pull-request discussion |
| E | README or marketing text, a third-party article or talk |
| F | a generated summary (wiki, packed digest, model summary) |

A file the host loads and acts on is code, whatever its extension: a skill, a rule or instruction
file, a hook and its configuration, a command or agent definition. It is graded A when a test of the
source exercises it, else B, never C as if it were documentation.

| Digit | The claim |
|---|---|
| 1 | confirmed by a second independent source |
| 2 | consistent with the code read at the pin |
| 3 | asserted only |
| 4 | contradicted by what was read |

Digit 1 never comes from running anything: during an analysis the source is never run, nor a copy,
port or transcription of it (SKILL.md, "The source is data"). A second independent source is
another project's code or record, or the target's own written record of a measurement it made
before the analysis. Reason ends with `confirmed by: <URL, or the target record's path:line>`, so
the claim check can open it; Source evidence keeps only the source's own citations.

The inventory sets the grade. The fit reading changes it only with new evidence:

- **Contradicted:** the digit drops to 4 when what you read at the pin contradicts the claim.
- **A source citation that does not resolve** at the pin and cannot be fixed (a moved line, a
  renamed file) is removed. Regrade the letter from the citations left: when no path citation of
  the row is left, the code could not be shown at the pin and the letter drops to D (from A, B or
  C); when one is left, the letter is what it shows (A to B when the lost one was the test). Rule 3
  then decides: an `adopt` on D becomes `measure` unless digit 1 holds. A row left with no source
  citation at all was not shown at the source's pin: re-cite it from the source, or remove it from
  the catalogue and list its id and why in the plan's Method and limits; never leave the cell empty.
- **A kit citation that does not resolve** is never fixed by a grade, which rates the source. Fix
  the citation, or re-read the target and reset the status; a `have`, `better` or `partial` left
  with no kit citation that resolves goes back to "Deciding the kit status".
- **Indirectness** (the source's team size, host, scale or language differs from the target's) does
  not lower the grade, which rates the evidence; it is a compatibility argument and goes in Reason.

## The seven consistency rules

`check_catalogue.py --stage verdicts` enforces each; a row that breaks one is printed with its id,
its line and the rule's number.

1. Kit status `have` or `better` if and only if the action is `keep`.
2. Kit status `n/a` allows only `reject` or `defer`.
3. `adopt` needs a source letter A to C or claim digit 1; `adapt`, `depend` and `recommend` need a
   source letter A to D or claim digit 1; otherwise the action is `measure` (a practice reaches
   trial only with evidence of real use, not its README, and is taken as it is only with code or
   the project's own records behind it).
4. Claim digit 4 allows only `reject`, `defer` or `keep`.
5. `have`, `better` and `partial` need at least one kit citation; `have` and `better` also need a
   `covers:` clause; `absent` needs `searched:` with at least two different phrasings separated by
   `; `. Work in flight is capped, for the cell and for its coverage clauses alike: `better` needs a
   path citation at the pin; `have` on an open spec alone is `partial`; `have` on a branch or pull
   request alone needs its Reopen trigger.
6. Every row has a Reason, a `have` or `better` one with `ran: ...` or `not run` in it; the
   required cells of the action table are filled.
7. A Reason that starts with `conflict: ` marks a row whose mechanism contradicts a target rule that
   would load in the same sessions; it needs kit status `have`, `better` or `partial` and a path
   citation in Kit evidence, the rule at the target's pin (work in flight alone loads in nobody's
   sessions yet: name it in Reason without the prefix). The prefix is
   read as a reader sees it (any case, any spacing, behind characters nobody sees), and no other
   single word followed by a colon, nor a first word that starts like the prefix, may open a
   Reason, so a mistyped marker is reported, never read as no conflict. Checked in every mode.

## Deciding the kit status, by behaviour

1. **Name the job and its surface.** Say in one line what the source's mechanism does, from its
   Practice cell and its cited lines, not from its name, and which surface it handles there: the
   files, events, inputs or outputs it reads or writes (every host's instruction file, every path
   it generates, every line an apply prints, its own CI workflow).
2. **Find the target's surfaces in that role.** The table `## Target in the source's role` in
   `target-index.md` gives, for each of the source's surface classes (its CI, release process,
   install and distribution, tests, docs, config files, and each other role it plays for its users),
   the target's counterpart; judge the practice against that counterpart ("The target in the
   source's role", below). Then list every target surface that does the same job: search the job
   with at least two phrasings, one in the source's words and one in the target's own vocabulary
   (the target may call the same thing a gate, a guard, a check or a lint), and search the source
   practice's own tokens too, its paths, flags and marker words (`.cursor/rules`, `.gitignore`,
   `--dry-run`, `begin`/`end`), which find the target surfaces that do the job without the
   mechanism. Search the work in flight as well as the pin: each unmerged branch's changed files,
   and the open spec and task files.
3. **Read each candidate at its line** and state the behaviour compared in Reason: what the target
   does, on which paths, hosts or surfaces, against what the source does. A shared name proves
   nothing: one earlier analysis found 16 skills that shared a name across two kits, and their
   procedures differed.
4. **Set the status** from what you read. `have` or `better` only when every target surface found
   in step 2 is handled, each written as a `covers:` clause; one surface that does the job without
   the mechanism, or a mechanism on another surface, makes it `partial`, and Reason names that
   surface with its line. Partial is common and honest: one earlier analysis marked 59 of 198
   mechanisms partial, against 51 have and 28 better.

**The target in the source's role.** The source plays roles for its own users and for itself: it
writes into a user's project, it releases versions, it tests itself on runtimes, it offers undo.
Where the target plays the same role, that surface is the counterpart, whatever the target ships:
the target's own CI against the source's CI, its tags and manifests against the source's release
process, the text it seeds into projects across its releases against the files the source writes
into a user's project. "What it ships" decides where a suggestion lands, never which source
practices are judged: a reject that says the target does not ship the thing while the role table
names a counterpart is no reason. In the rescan above, three missed findings were judged on another
axis than the role the target plays.
Run alone with no role table, write it into `target-index.md` first, as
[target-index.md](target-index.md) shows.

**What the target ships, not only what its repository does.** A target that ships instructions to
others (this kit ships its skills, and Core's `AGENTS.md` and `CLAUDE.md` templates, which
`kit-setup` seeds into a project when it is set up; a project seeded earlier gets a later template
rule only when someone copies it in) is compared with what it ships, for the rules and instructions
a source gives its users. A rule only the target repository's own
`AGENTS.md` or `CLAUDE.md` holds reaches nobody who installs it: such a row is `partial`, Reason
"repository only", unless `target-index.md`'s `Compared with` field says the repository's own rules.
That field is the one switch for rules and instructions: it is copied from `scope.md` when the index
is written, and every reader reads it there. It never filters out a practice of the source's own CI,
release process, tests or tooling: those are judged against the target's own counterpart from the
role table above, and "repository only" is no verdict for them.

## Deciding the action

Start from the status: `have` and `better` are `keep`; `n/a` is `reject` or `defer`. For `partial`
and `absent`, argue the value with the five adoption attributes, each against the target, not
against nothing, and read SKILL.md's usual-outcome table (Step 4) for the action they usually lead
to:

| Attribute | The question for this target |
|---|---|
| Relative advantage | better than the named target practice the status cited, or than none, by what measure? |
| Compatibility | consistent with the target's hard constraints (for this kit: a public repository, two hosts, Windows, the 500-line SKILL.md cap, the testing model, no machine paths, Core as the only dependency of a pack)? |
| Complexity | its build cost plus its upkeep, in S, M or L |
| Trialability | can it ship report-only or opt-in first? |
| Observability | which success measure, against which baseline, and what result would refute it? |

The attributes structure the argument; they are not a score. The catalogue carries the short form:
Reason names the behaviour compared and the attribute that decided, and a `measure` row ends its
Reason with `falsifier: <what is measured, and the result that refutes it>; closes with: <the
record>`, so the falsifier comes from the reader who judged the evidence. The full five-line
argument is the plan's ("Why it fits" in `extension-plan`), written from Reason, the source card's
Forces and When not to use, and the kit evidence.

- **Value on evidence and fit, never only on a measured target problem.** Requiring a recorded
  problem in the target rejects whole classes by construction (a domain practice is never in a
  tooling project's records), and earlier analyses that held that bar built 0 to 6 of 14 to 20
  verdicts each, and their reader asked why so few. A row with strong evidence and a good fit is
  `adopt` or `adapt` without a measured problem; one with weak evidence is `measure`. No measured
  problem in the target is never, on its own, a reason to reject or defer.
- **Do not ask a reader who knows a bug whether a document "would have prevented it".** Told to assume
  the document was kept current, readers said yes for 20 lessons, and a re-read without that
  assumption kept about 6. Ask whether a document written before the bug, by the process that writes
  such documents, would have held the fact.
- **Cost alone never makes a reject.** Cost sets the plan's tier and order (`extension-plan`); a
  costly practice worth having is tier 2 or 3, not a reject.
- **A reject is a claim too.** Its Reason names one reason of the list below, in its words, with the
  evidence that reason needs, so the claim check and the owner can test it. "Out of scope" and
  "cost" alone are none of them, and no measured problem in the target is none either.

  | Reject reason | When | Its evidence |
  |---|---|---|
  | no advantage | the target practice the row cites already gives what the source's practice would add, on the surface it would add it to | the target practice cited in Kit evidence (a `partial` row), and the part the source adds, named |
  | hard constraint | the practice breaks a hard constraint of the target (the compatibility list above) and no change keeps its advantage | the constraint named, with where the target writes it |
  | no counterpart | the target plays no role where the practice works: the role table maps its surface class to `none` (status `n/a`) | the role table's row, with the two phrasings it searched |
  | owner's ruling | the owner put the pack, repository or host out of scope (status `n/a`) | the ruling, as `scope.md` records it |
  | the local side goes | in onboarding, a `partial` conflict row whose local side should change | the target's rule at its pin, cited in Kit evidence |

  A defer names its event as its Reopen trigger already; a reject's trigger is the event that would
  void its reason.
- **What the target's users do instead.** A row in a role the source plays for its users (a
  role-table row after the six classes) that no target surface plays is argued against what the
  target's users do for that job, from the role table's row: Reason names that way and whether it
  serves them (the role alone does not make it `n/a` while they meet the job), and the five
  attributes weigh the practice against it. Where nothing of the target but the way's doc does any
  of the job, the row is `partial`, citing that doc, or, with no doc, `absent` with the search; a
  doc alone never makes it `have`. A way no target file documents is a gap even where it would
  serve: the row whose practice is the role's job as a whole becomes the role's doc row, `adapt`,
  Lands in the target's doc for its users; the role's other rows, a tool row among them, keep their
  verdicts, argued against the documented way, and name that row in Reason; the doc row's Reason
  says what its own practice would add over the documented way. Where they have no way
  (`users: nothing`), the practice is weighed against having none, and no doc row is made. Where a
  role's rows sit in two areas, prior-art-review's writer (phase 6) keeps at most one doc row per
  such role across the whole catalogue when it merges the areas, recording the merge in its merge
  record. In such a role, "a role the target does not play" is the `no counterpart` reason, which
  only the role table's `none` with its `never met:` reason supports; a `no advantage` reject that
  rests on the users' way cites the target file that documents it.
- **Not copying is an equal outcome.** `reject`, `defer` and `keep` bound the work: rejects and
  defers fill the plan's "Not copied", `better` keeps its "Already ahead", and `have` keeps stay in
  the catalogue. Turning every source practice into a suggestion is pro-innovation bias, a named
  failure of adoption research.
- **A reopen trigger is an observable event**: "a second host is supported", "a reversal ships
  without its reason". "Later" and "if needed" are not triggers.
- **`measure`** names its falsifier and the record that closes it when the measurement finds
  nothing; it is not a polite reject.
- **`depend` and `recommend`** say in Lands in who installs it, where and when, and name in Reason
  the alternatives weighed. A read-only analysis cannot check a recommendation nobody installs.
- **Copy the forces, not only the solution.** If the source needs the mechanism because of a force
  the target lacks (a database, a team, one host), say so in Reason; the status may be `n/a`.

## Conflicts (rule 7)

A row is a conflict when the source's mechanism and a target rule would both load in the same
sessions and disagree: a local hook that blocks what a kit skill tells the agent to do, a local
rule that forbids what the kit's template requires. Reason starts with `conflict: `, says what each
side does, and the kit evidence cites the target's rule at its pin, a path citation, so the status
is `have`, `better` or `partial` (rule 7). A rule that only a branch, a pull request or an open spec
adds loads in no session yet: no conflict until it merges, so its row names it in Reason without
the prefix, and its onboarding item can be `keep` (below). A `have` or `better` conflict row is
`keep` (rule 1): the team retires its own side. A `partial` one names in Reason the side that
should change: `adapt` when the kit should, its Lands in the kit's home, so it becomes an upstream
proposal; `reject` when the local side should go, its trigger the event that would make the local
rule right.

A conflict with this kit is judged against what loads in a team's sessions: the kit's skills and
the instruction-file templates Core's `kit-setup` seeds (its `AGENTS.md` and `CLAUDE.md` templates,
whose path in the export [target-index.md](target-index.md) gives), never the kit repository's own `AGENTS.md` or `CLAUDE.md`, which hold its maintainers' rules and
load in nobody else's sessions.

## Onboarding outcomes (a team's own configuration against the kit)

When the source is a team's own skills and configuration (`prior-art-review --onboard`), the plan's
section 11 gives the team its view: one row per local item (a skill folder, an instruction or rule
file, a hook binding, a command, an agent, an MCP server, a command rule, from
the pilot's `map.md`), with what to
do about it. Its tables' format is `extension-plan`'s `references/plan-format.md`; the outcomes
below are derived, never chosen, and `check_catalogue.py --onboard` derives them again.

An item's outcome follows from the catalogue rows in its From cell; the first line that fits wins.
A row whose kit evidence holds no path citation rests only on work in flight (a branch, a pull
request, an open spec), which the team does not have yet: for the outcome it counts as `absent`,
so its item can be `keep`, and Reason names the work in flight for when it merges.

| Outcome | When | Means for the team |
|---|---|---|
| `conflict` | a row's Reason starts with `conflict: ` | settle it first: both would load in the same sessions and disagree |
| `replace` | every row is `have` or `better` | use the kit's counterpart and retire the local item |
| `keep` | no row is `have`, `better` or `partial` | keep it; its planning rows are upstream proposals |
| `merge` | otherwise | use the kit's counterpart, and keep or propose upstream the parts it lacks |

- **Local item** is a Path of the pilot's `map.md`. A hook binding, server or
  command rule is cited as
  `<folder>/bindings.md#<name>`. A `bindings.md` row whose name was redacted (printed `-`, as a
  value that looked like a key) is still a hook, server or command rule: its
  item is cited by that row's line, its name as printed (`-`) and its File cell,
  `<folder>/bindings.md:<line> (<name>, <file>)`, and so is one whose name another row of the same
  `bindings.md` also has, as in `project/bindings.md:3 (PreToolUse Bash, .claude/settings.json)`.
  Only a manifest's `in <path>` row is no item: the hooks it points to are items of the file it names.
- **From** names catalogue ids separated by `, `, and is never empty: "every row is have or better"
  holds of no rows and would derive `replace`. Every catalogue row is in exactly one item's From. An
  item no row came from (an area reported unread, a file in which the readers found no mechanism)
  is not a row of the table; the plan's Method and limits lists it by Path as not judged, with why.
- **Kit counterpart:** for `replace`, `merge` and `conflict`, one kit path citation taken from the
  Kit evidence of the item's own rows (the kit's lines that do its job, or the rule it conflicts
  with); `-` for `keep`.
- **Upstream:** the numbers of the suggestions whose From holds any of the item's planning rows,
  separated by `, `, or `-`. These are proposals to the kit's maintainers; the run never posts them.
- **Kit skills the team lacks** (the second table): every row of `target-index.md`'s Skills table
  whose Folder is not a path prefix, by whole segments, of any catalogue row's kit citation. Folder
  is the join key.
- **A skill the target index lists but did not read** (Read `no`: its pack is not installed) can
  only be matched by its manifest summary. Such a row is `partial`, citing the manifest line, never
  `have`; the skill stays in the lacking table, its Why cell naming the item it may cover.

## Good and bad pairs

The examples use a synthetic source, a task-tracker command-line tool, against a synthetic target
harness; every path in them is made up.

**Fit by name against fit by behaviour.**

| | Kit status | Kit evidence | Reason |
|---|---|---|---|
| Bad | have | `skills/close-review/SKILL.md:1` | the target has a close-review skill |
| Good | partial | `skills/close-review/scripts/close_line.py:40-72` | the target computes a close line from git and its lessons; the source also blocks the close on an open sub-task, which the target does not |

The bad row cites a file's first line for a name match. The good one cites the lines that do the
job and states the difference, which is what makes it partial.

**Existence against coverage.** The source previews every file an apply would write, one line each.

| | Kit status | Kit evidence | Reason |
|---|---|---|---|
| Bad | have | `tool/setup.py:80-92` | the target's setup takes a dry-run flag and writes nothing |
| Good | partial | `covers: tool/setup.py:80-92 the writes a dry run skips; tool/cli.py:210-214` | the target skips every write in a dry run, and its report prints counts (cli.py:210-214), never the files a run would write |
| Good | have | `covers: tool/cli.py:210-230 one line per file a dry run would write` | the target names each file it would write, as the source does; ran: a dry run in an empty project, it named the 3 files a real run then wrote |

The bad row proves that a flag exists. The first good row names the surface its line covers, and
the source's surface it does not (the printed file names), which makes it partial; the second
covers the same output.

**An adopt on a README against an adopt on real use.**

| | Grade | Action | Reason |
|---|---|---|---|
| Bad | E3 | adopt | the README says it halves retries |
| Good | E3 | measure | only the README claims it; falsifier: retries on one hook before and after, refuted if they do not fall; closes with: a record of the two counts |
| Good | A2 | adopt | its test at the pin exercises the retry path, and two reverted commits show the earlier design failed; the target retries the same call by hand today |

Rule 3 makes the first row a problem the checker prints.

**An absent without a search against one with it.**

| | Kit status | Kit evidence |
|---|---|---|
| Bad | absent | (empty) |
| Good | absent | `searched: release tag on main; tag only from the default branch` |

The good row also searched the unmerged branches and the open specs: one of them could have
planned it.

**A `better` that bounds the work.** The source scans pasted text for credentials with a list of
patterns after the text is saved; the target's hook refuses the write and tells the person to
rotate the credential. Status `better`, action `keep`, kit evidence `covers: <the hook's line> the
write of pasted text`, the same input the source scans, Reason "the target stops the write, the
source reports after it; not run": the plan's "already ahead" list shows it, and no suggestion copies the
weaker mechanism.

## Edge cases

| Case | Usual verdict |
|---|---|
| A practice that pays only at team scale (a review rota, an on-call handover) for a solo maintainer | `n/a` with the scale in Reason, or `defer` with a trigger such as "a second maintainer joins" |
| A practice for one host the target does not run (one editor's rule-file format) for a two-host kit | `n/a`, or `partial` when the target serves that host through a shared file such as AGENTS.md |
| An article's claim with no code behind it | grade E3, so `measure` or `defer`, until a second independent source confirms it (E1, Reason ending `confirmed by:`), which rule 3 lets reach `adopt` |
| A source practice the target is already ahead on | `better` and `keep`, with the target's lines cited |
| The source does a job the target does, with more cases or a stronger guarantee | `partial`, Reason naming what the target lacks; never `have`, which would hide the gain behind rule 1 |
| The target has the mechanism, and a search for the source's own tokens finds another target surface doing the job without it | `partial`, Reason naming that surface with its line; the `covers:` clause names only what the mechanism handles |
| A practice of the source's own CI, release or tooling, which the target does not ship | judged against the target's own CI, release or tooling from the role table; never `n/a` or `reject` for "not shipped" |
| A mechanism an open pull request of the target already builds | `have` or `partial` with `pr:<number>`; `keep` when the pull request does the whole job, with Reopen trigger `pr:<number> closed unmerged` |
| A mechanism only an open spec or task file of the target plans | `partial` at most, with `spec:<slug>` |
| The target repository follows the practice, but nothing it ships carries it | `partial`, Reason "repository only" |
| A source rule that contradicts what its own code does at the pin | claim digit 4, so `reject`, `defer` or `keep` |
