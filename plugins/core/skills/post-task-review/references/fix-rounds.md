# Reviewing a fix round

Step 5 of the review says to re-run the review over the diff the fixes produced. Three rules say how,
for a round of fixes to a document, plan, rule or report that others will act on, and the third also
for the checks of any change. The first costs only reading order and the third only running order.
The second is one more agent run, so it is kept for a round that rewrote claims; how many such readers
a round gets is in section 2 of effort-weights.md (one, for an agent that built its own change; none, for a
round that only fixes the Minors of a clean return). Notes under it
say what the reader's brief adds (2a), when a peer's landing calls for the review again (2b), who
each fresh agent is when the round changed a checker (2c), what a reader cannot show about a test,
and what to leave when no test can run (2d), when rounds over a parser stop and how to close a class
of its misses (2e), who reads a text that sessions will obey, with the number of rounds a
document gets (2f), and the script that plants faults, with a file to copy (2g). Section 4 is a fourth rule of another kind: it says how a text that goes outward
is written and read, so that it needs few rounds.
A Small task closed by the first page of SKILL.md owes none of this: its fresh reader writes a new
verdict after each fix, and after two rounds the open findings go to the person. A tiny change owes no
review and so no round.

## Before the first fix: the author's part

Whoever repairs a finding answers these before the reader of section 2 reads:

1. The fault said back in one line, as what a user meets, and beside it the behaviour that the fix must keep.
2. The check that fails on it, seen red before the fix ([tests-that-can-fail.md](tests-that-can-fail.md)).
3. The place where the cause lies. A finding names where the fault was noticed, which can be another.
4. The sibling places, as three numbers: looked at, faulty, fixed (note 2a says how the list is built).
5. Each choice that you made because the finding left it open, and each part you left unchecked.

Then set the finding's row on the change's list ([open-faults.md](open-faults.md)).

## 1. Order: the dense spots first, and every new clause against the rest of the document

Review first, and whole, any row or section where one pass applied several findings, and check each
new clause against claims elsewhere in the document.

A fix is usually a general clause, and a general clause is what the rest of the document
contradicts. Findings applied one to a row leave a small diff that is easy to check; findings
applied several at once into one row or section leave the broadest clauses, so that is where the
defects of a fix round tend to concentrate. Read that place whole, because the contradiction sits
in text the diff does not show. A clause that makes a checker refuse more is also checked against
the inputs the skill's own references give it: grep them for inputs of the refused shape and keep
one as a control that must still pass (observed once: a clause that refused every query source whose
use was not a pull also refused the history query the skill's own intake step asks for, and 295
tests stayed green because none built that input).

Build each fix from the design's own block at its present tip, not from the finding's quote, which is
as old as the day it was copied, nor from a change file still under review, whose cells are drafts.
Five points of one design changed after the first build, and a fix round that closed every listed
finding built a late rule backwards. Read a file that another unit is fixing at its tip too.

## 2. A fresh reader, given a planted false claim

When a fix round rewrote claims others will act on, a fresh reader runs the re-review (a document gets
at most two rounds, note 2f): a new agent that re-derives each claim from the pinned source, not from
the artifact's own citations, and is given one planted false claim to reject. A round that only fixes
the Minors of a clean return, one that leaves open no Blocker or Major the operator has not ruled on,
needs no new reader, whoever built the change: its author checks each claim it changed again by
command and writes that beside the commit ([effort-weights.md](effort-weights.md), section 1, step 7).

The agent that applied the fixes reads its own new wording as correct, and a second pass in the same
context inherits that reading. A new agent has the source and the claims to check, not the author's
memory of what each clause was meant to say. Its brief starts by saying it is the whole job, and
that the user's request, which may reach the reader relayed, is meant for another (observed once: a
Workflow probe told only to reply "ok" followed that request instead).
It carries at most four real claims, plus the
planted one, so that the extra run stays short. First among them are the claims without which the
whole request falls, not those that are easiest to check: an audit of one aged document found four
of its main conclusions false. The planted claim (a real claim with one fact
changed, left unmarked) is the control: trust the reader's confirmations only if it rejected the
planted claim, and treat a return that says nothing about it as unverified. Weigh a verdict by its
evidence line, whatever its word (observed once: a reader wrote TRUE to the planted claim, and its
evidence gave the true value). When the control came back confirmed, re-derive the reader's other
confirmations yourself, and check its findings one by one instead of dropping them (all ten of that
reader's findings held). Make the control false
in every part, one fact changed, no consequence drawn from it and nothing else claimed, so that a
plain rejection (REFUTED) is the one verdict expected; when a control still comes back PARTLY, read
its evidence before dropping the batch (observed once: both verifiers that drew a control with a true
consequence rejected the false fact, kept the true point and answered PARTLY, so the control test
flagged two sound batches). Keep the key, which
claim is false, out of the artifact, so that the verdict on the control cannot become an edit,
and out of every other file the reader can open while it runs (its brief, a status file or ledger
in the run folder, another reader's notes), so that the control stays blind: hold the key in the
launching script or in a file no brief names. Tell the reader to open nothing in the run folder but
the files its brief names and its own return (observed twice: a reviewer read the key in a status
file in its scratch folder, and a verifier read another reader's notes in a shared run folder).
Name files in the brief, never a folder, since a reader opens whatever its paths reach: keep the
author's checkpoint and notes outside the folder the readers read, or name each as not to be opened,
because a reader that has seen the author's list of findings is no longer an independent reader
(observed once: a verifier cited the session's checkpoint, which sat in the folder its brief named,
as evidence for a finding recorded there).

Before the reader starts, search every path it was given, its brief included, for the word
"planted", for any other word you used for the plant, and for the planted claim's id: the words
must have no hit outside text the brief must carry unedited (a source entry copied whole, a claim
whose subject is a plant), and the id may appear only on its own line among the brief's claims.
Print the number of files searched beside the hits, list each hit in unedited text with its file and
line, and fix any other hit first. The search cannot see a key worded some other way, so it checks
the rule above and does not replace it: keep the launching script outside those paths.

Search the reviewed document for the plant's subject too (its symbol or phrase), and each input (the
brief with its sweep list of old claims, the diff, that batch's real claims) for the plant's value,
words and phrasing. A hit outside the plant's own line means that a text speaks to the
plant, and a plant that a text answers is refuted by comparing two texts, which does not show the
reader opened the source: reword it or move it to another batch (observed once: a real claim beside
the plant said the opposite). Choose a plant whose deciding line is in the source, whose subject the
document is silent on, and whose false value the document never held, before the fix included: the
sweep list names that old value as the old claim and the diff shows it as a removed line (observed
once: the reader rejected such a plant, which proved little).

A round that claims to change words only gets a command before a reader: compare `ast.dump` of each
Python file before and after, docstrings and string constants masked, beside a pair that does differ, and
list the constants that changed. It settles the whole file, where planted cases only sample it.

### 2a. The reader's brief reaches past the diff

A fresh reader's brief asks for more than the claims. These asks are not claims, so the cap on real
claims stands.

- **A contradiction and pointer sweep over the files the change did not edit.** The reader searches
  every skill, reference, README and rule file that cites the changed place for the old claim, as
  [rule-text-review.md, Searching for the old wording](rule-text-review.md#searching-for-the-old-wording) says. A fix round's contradictions sit in text the diff does not show, so a reader given
  only the diff cannot find them (observed once: a review found blocking contradictions in skills
  that the change had not edited).
  The brief lists every copy of the changed rule that has to stay, as the last point of that section says.
- **The changed document against itself.** A search for old words cannot find two places of one text that
  disagree. The reader lays seven pairs side by side: a task and its owner, wherever both are named; a
  title and the text under it; a count and the list it counts; a label and the sentence beside it; a term
  and the place that explains it; the next step and the drawing or plan that shows it; a summary and what
  it sums up. In one count at least ten of 26 faults had come in with fixes, on pages that had
  each been read and found right.
- **A list of what a script changed comes from the script or from a diff,** never from memory: of 17
  objections to one such change 15 were gaps in the list that somebody had written by hand.
- **A list of every other function that implements or reads the rule the fix changed.** Build it by
  search, put it into the brief and have the reader check each one (observed once: two fixes each reached
  only one of two twin functions, and both Blockers of that build came from fix rounds). When a git call
  or another program fails on a path the caller gives, that list is every call that takes the same path:
  fix them together, and plant the depth an ordinary file has, not the shortest path that shows the error
  (a fix tried one level down was green while a source file two levels down still crashed).
- **Every pointer carries a section number or a stable heading name, never only a line number or a
  commit id.** A line number moves with the next edit above it, and a squash merge makes a commit id
  unreliable. The reader checks that each pointer to a changed place carries one of the two, still
  resolves, and names a place that still says what the pointer claims.
- **A reader that plants mutants saves them as data.** Each is a (file, old text, new text) triple in
  one definitions file, so a fix round that only adds tests proves each new test by planting its
  mutant in the round's work copy and running the test, which a check that the test is red on a clone
  before the fix cannot do when the code was already right. The mutant is the defect its finding
  names: run the older tests on it first, because one that they already catch proves nothing about
  the new test (observed once). Before calling a test weak because its
  mutant survived, re-plant the mutant against every test that names the case (observed once: the new
  tests caught 15 of the 16 testable mutants at once; the 16th survived because a second new test
  also named its case, and a stronger plant that renamed both tests was caught).
  One script runs them, `mutant_run.py`, and it runs pytest only: note 2g has its file, its command and what
  its lines mean. With another test runner, put each file back from a saved copy. A script that swaps the text back
  cannot undo a deletion, because an empty text matches everywhere, nor two mutants applied together
  that share text (observed once each): so anchor each mutant in untouched text before and after its
  change, let mutants applied together share none of it, and first apply and undo each once, the tree
  clean before and after.
- **The saved mutants and plants run again at each new tip: first thing in a later round, and on the
  final tree after the fix pass's last edit to the code.** A later fix can move a symptom or put a
  filter in front of an older guard. Update the anchors, and cross any new dimension (a hook in the
  shell's profile) with each old case. A mutant that survives, that another test than the one it names
  (`expect_tests`) kills, or whose named test is not found is a test gap until a test pins it or you
  have shown it equivalent ([claim-boundaries.md](claim-boundaries.md)). The reader gets the list of those
  that the author calls harmless, each with its reason, and settles each by a command: the author gains by
  that word. Those marked `kind = "harmless"` are on it too, because with that mark the script of note 2g
  ends with 0 over a survivor. Before you call a survivor
  harmless, suspect a fixture the fix emptied: three new rules of one round had each emptied one, so 3
  of the 44 mutants that still applied survived. Observed once on a final tree: 2 of 86 mutants were
  such gaps, and the gate and five reviews had shown neither (all 86, one after the other, took 34
  minutes). Write each plant's expected figure into the script before the first run, and find a planted
  row by its text, not its index. Compare a planted hook's counts with and without it, because a hook
  that never loaded also prints zero.
- **A fix with parts is answered part by part, and a probe run again gets new cases.** Apply or narrow
  each part of a suggested fix on its own, and write the words that narrow it into the change row: the
  coordinator's wording had named one of a fix's two clauses. Keep the probe's old cases, which test
  only the old scope, and add two for each finding the fix answers: one the new clause must catch and
  one its exemption must let through.
- **A clean verdict names its reader and the commit it read, and holds for that commit only.**
  "One independent reader, no findings" hides how much it is worth: in a replay one blind reader found two
  of four known faults and two readers three ([effort-weights.md](effort-weights.md), section 4).
- **The return ends with what the reader did not check.** Step 9 of the review asks the same of its
  author. The reader lists the files, claims and places it did not reach and says how it knows the
  list is complete, or says UNKNOWN. A return with no such list does not say how far the reader got,
  so read it as unverified beyond what it names.
- **A verdict on a claim that names a number of runs says how many the reader ran** (rounds of a race,
  seeds, repeats). Fewer than the claim names is UNKNOWN, never confirmed.
- **Beside each severity, how likely the input is, and beside each defect its one-line fix.** A
  severity says how bad the defect is if its input arrives. A brief that called any reachable false
  verdict a Blocker turned unlikely inputs (a path in another letter case, `--help` with `--json`)
  into stops under the rule that a Major or worse after the second fix round goes to the operator
  ([effort-weights.md](effort-weights.md), section 1, step 7): 5 findings stayed open, each with a
  one-line fix the readers had named, and "low likelihood" stood only in their prose, where no rule reads it. Likelihood changes no severity, so
  an unlikely Major still stops the rounds, and the operator gets it with both beside it. A project
  that wants fewer such stops writes both values into its stop rule.

### 2b. What a round of fixes stands on: a copy of what git does not hold, and one base

Before each round of fixes, copy every text of the change that git does not hold (a spec, a plan, a page in an
ignored folder) and write its checksum beside it (`git hash-object --no-filters <file>`): with no copy, nobody can show later what a fix
changed, or take one back.

A reader's verdict covers the base it read. When a peer's chain of commits lands first on the branch
a change will land on, re-review the change's ledger commits (the commits that add dated entries to
a shared changelog, board or log) on the new base before they land. Their entries, the order of
those entries and the counts they quote were checked against a tree that has since moved, and the
peer's entries now sit beside them. A fresh reader reads the commit as rebuilt on the new base, not
the commit that was reviewed before (observed more than once in one release: each rebuild called
for its readers again).

### 2c. A round that changed a checker gets a tester, not a reader

When the round changed a checker (a script that reads a record and prints an outcome), each fresh
agent of section 2 is a tester, not a reader: it takes a reader's place and is not a further check.
After the item verifiers, which check the fixes they are handed, it plants inputs nobody listed and
runs the checker on each (observed once: three fix rounds passed their item verifiers and a cold
read, and a tester then made the checker print a wrong outcome in 11 of 37 planted reports; the two
more fix rounds that followed cost about 2.5 hours and 2.2M agent tokens).
When the round rewrites a pattern, the tester runs the old and the new one over one set that varies every
part of the line, and reads what only one of them matches: a pattern widened for paths stopped judging
options with attached values, while every check stayed green. A line the new one lets through is a
regression only when the previous tip stopped it; else it is a gap. For a pattern other code reaches
through helpers, the set is every tracked file it applies to (Step 0 records those readers as checked by
this replay, because a search by name misses them), and the comparison is first shown to fail on a
planted line that the two patterns treat differently. A status whose meaning changed is followed through
every rule that reads it.

**A finished program whose planted faults are all caught can still have tests that miss much.** Where a brief
asks for it, give one fresh reader the code and the list of faults planted so far, never the tests or their
assertions. It proposes ten more wrong versions as (file, old text, new text), and each is run on a copy, the
untouched copy first. One that changes what the program does while every test passes names a missing test. Tried
once (2026-12), on five finished changes of this kit: 25 of 40 such versions passed every test, about six of
them light ones; the fifth change is left out, because its reader had been given the wrong list. Each reader took
78,000 to 96,000 tokens. No close owes this step.

### 2d. A reader cannot show that a test can fail

A reader's "no test is vacuous" is a reading, not a result; that a test can fail is a claim only a
mutant settles. For each guarded behaviour, plant its inversion (the order of two writes, the copy
chosen, the message matched) and keep the mutants as data for the fix round (section 2a). When a
finding says a rule has no test, first list the places that call the rule
(`git grep -n '<function>('`) and plant one fault at each: a fix with five of five mutants red at one
call left the other call with no test at all. Observed
once: a cold reader read every new test and found none vacuous, while 18 mutants planted in a copy of
the same tree found four behaviours no test could fail on: the write order of a two-file move and
again of its way back, the copy chosen from an interrupted pair, and the message a refusal test
matched, which a second message also fitted. How to see a new test red for
its own reason: [tests-that-can-fail.md](tests-that-can-fail.md).

When no test can run (the test environment will not start), run the gates that start no test (lint,
types, test collection) and leave the proof of the tests ready: commit each test apart from its fix,
the test first, mark both unverified, and write each owed run as a command with its expected result
(the red test, then the green run) that a later session runs as is. Where the finding was a
missing test, the new test is the whole fix, and its red run is a mutant that puts the defect back.

### 2e. When every round finds one more input shape

Before another round over a parser of free text, count the last Major's shape in the real files, finding a
planted one first. A shape that occurs nowhere goes on the operator's list with its tested fix, and the
rounds stop: four rounds of two readers each found new shapes, and the last Major's had 0 places in 5,578
files. A test of a class of text states that its list is no proof and shows that dropping any alternative
lets a planted line through; a further spelling is then a planted line, not a round. Plant a negative for
each exemption and combine it with the forbidden flags: an exempt `-b` let `git checkout -b x -f` through.
An exemption keyed on what a form lacks also passes everything else that lacks it: "no extension, so
an issue reference" let `scripts/run#12` and `bin/check#12` through. Plant those neighbours, decide
with a second fact the tool already has (does a root hold a file at that path?), and write what stays
undecidable (a path absent from every tree) down as a limit, never pass it in silence.

To close a class of misses instead of patching each new shape, add a check that shares none of the
parser's state (every table-shaped line of the file lies in a table that was read, else it is a
problem), or parse the file in two ways and skip a line only when both hide it. A second, simpler
parser alone is no such check: it shares the blind spots wherever both start from the same wrong line,
and one that borrows the main parser's list of lines that end a table inherits its gaps. A rule that
fails closed line by line can fail open across lines: end a fence early, and the real closing line
opens a new one that hides the next table. So take what ends a block from the renderer's rules, and
list every table a run reads, not only those it looks up. While the fix waits, a `grep` for the known
odd shape before each run lets the run's numbers be used.

### 2f. A text that sessions will obey gets a reader who obeys it

An order that nobody can carry out, a word that closes a matter the operator never heard of and a case
that no rule covers are not false claims, so a claim reader does not see them. A text that sessions
follow (rules, a skill, a brief) gets one reader more, with a planted claim of its own, who plays such
a session. It walks the text on paper through commit, push, a stack, merge,
release and the time after the merge, runs the quoted read-only commands on real history, and returns
each place where it would slip as a scenario with a replacement text (observed once: it rated 23 holes
Major in a rules page that had passed three claim readers and two plan reviews; one was a command to
list a merge's files that named none on five real merges).

This adds a question, not a round. A document gets at most two rounds, with two different questions:
for a text that sessions obey, first this reader, then the claim reader on the fixed text and its
copies. Later rounds mostly find the copies the last fix left behind (observed in one project: 7
rounds beyond the second, in 3 sessions and about 2 h 10 min). When the second round finds only
Minors, fix them, re-derive each by command, and say in the report that nobody else read those fixes;
when it still finds a Major or worse, stop and hand the operator the open findings, and start a third
round only on their word ([effort-weights.md](effort-weights.md), section 1, step 7). The limit costs:
there, at least three Majors would have passed it, so give the second reader a new question, not the
first again. Plan-critic's two runs, section 4's limit for outward texts and the
consolidation critic's fidelity read (a promoted paragraph passes only when its read lists no changed
claim) stay as they are.

### 2g. The script that plants faults, and whether the new test would have caught the bug

`mutant_run.py` copies the project, puts one fault after another into the copy, runs the pytest tests that you name and says
which of them failed. It never writes into the project. You fixed a bug and wrote a test for it: save this file in your scratch
folder, with your own names in it.

```toml
[run]
# The test that came with the fix, and an older one that goes through the same file and has to stay green.
tests = ["tests/test_bill.py::test_tax_is_added_once", "tests/test_bill.py::test_two_parts_are_summed"]
new_tests = ["tests/test_bill.py::test_tax_is_added_once"]

# The control, which every file needs: a fault so gross that each of these tests has to notice it.
[[mutant]]
id = "control"
kind = "plant"
file = "garage/bill.py"
old = "    return round(total, 2)"  # stands once in the file
new = "    return -1"
reason = "every bill is -1"

# The bug itself: this file comes back as it stood before the fix, and your tests stay as they are.
[[mutant]]
id = "before-the-fix"
file = "garage/bill.py"
commit = "HEAD"  # while the fix is not committed; once it is, "<id of the fix>~1"
reason = "tax was added twice to the parts"
```

Run it in the project's folder. `<python>` is the one that runs the project's tests, such as `.venv/bin/python`, on Windows
`.venv/Scripts/python.exe`. With a `uv.lock` in the project leave out the last `--python`: the script then has uv build an
environment in the copy, for which uv may fetch packages.

```sh
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/mutant_run.py" --defs <file> --python <python>
```

| It says | It means |
|---|---|
| `mutant before-the-fix: killed by ...` | The test would have caught the bug, if the next line, `first message under before-the-fix`, shows the bug's own wrong result, such as `assert 144.0 == 120.0`. Read it: `assert 2 == 0` can be an old script that does not know a new option. |
| `mutant before-the-fix: survived` | The test passes on the old file too. First look whether that file has the bug: `git diff <commit> -- <file>` has to show the fix. (After a later commit to the same file `HEAD~1` holds the fix already, which the script cannot see.) If the fix changed a second file, give that one a table of its own. Where both survive, run today's test in a copy of the whole commit (`git archive -o <scratch>/before.zip <commit>`): each part of the fix may be enough alone. A test that passes there too does not hold the fix: mend it. |
| `mutant before-the-fix: killed, not for its reason`, and `failed at no assertion` | The test broke, which says nothing yet. Read the first message. A name, a field or a parameter that the old file does not have says nothing of the bug: give the fault as `old` and `new` text in today's file. Only when it is the very crash that you fixed, or a line of the test that could not take the wrong result apart, put its words into that table, such as `expect_message = "KeyError: 'vat'"`, and run again. |
| the same, and `older tests fail under before-the-fix too` | Most often the old file does not fit today's code: the fix changed its neighbours too, or weeks have passed. Then give the fault as `old` and `new` text. Tests that were red before the fix as well, or that it changed, belong under `new_tests`. |
| `mutant before-the-fix: unusable: ...` | `collection error`: the missing name again, at the test file's import. `errors, not failures`: the same, or the bug, in a fixture. `timed out`: if the bug was that it hangs or crawls, this is it (`--timeout 60` shortens the wait of 600 s). In the other cases give the fault as `old` and `new` text. |
| `plant control: not killed by ...` | These tests do not see even the gross fault. If one never reaches that line, name the others in the control's `expect_tests`. Else they import the project from elsewhere: under `[run]` add `import_roots = ["src"]`, the folder that holds your packages, or `["."]`. |
| `old text found 0 times`, or 2 | `old` has to stand in the file letter by letter, once. Over several lines of a file with Windows line ends it needs `\r\n`. |
| `baseline: ...`, and it is not green | The tests do not pass in the copy; `--keep` keeps the folder behind `logs:`, where the reason stands. If they pass in the project, the copy lacks a file that git ignores, or needs `import_roots`. With `No module named pytest`, `--python` names another Python than the one that runs them. |

- **After a bug fix** use `commit`, and at once: of three old files of this kit one still showed its bug a week later. A fault that you
  want to keep for good is written as `old` and `new` text.
- **When a reader doubts a strict test,** write another version that is right too (another order, another name inside, the file
  before a change that only tidied up) and give it `kind = "harmless"`, with the control on the lines that you rewrote, because a
  version that no test runs is `green` too. `green`: the test holds what the code does. `red`: it holds how the code is written, so
  loosen it or say why it has to be so strict; or your version is not harmless after all. A fault that no test caught does not
  become one by this word, which makes the exit code 0: it stays a fault, and a reader settles why it does no harm (2a).
- **Keep each file small.** Every test under `tests` runs again for every fault, so name only those that have to notice it, and
  beside a `commit` the older one. 17 faults took 13 to 18 minutes here with all 14 tests for each, and would take about eight in
  small files.
- **Which faults to write.** Move the number at a boundary by one (`if at < 0` to `if at < 1`) before you turn a comparison round:
  the tests of eight finished changes here caught all 87 loud faults (a comparison turned round, a word swapped, a condition
  negated), and the only missing tests showed at such a number.
- **In a round of fixes** list its tests under `new_tests` too: the report ends with each one that no fault failed. Keep the file,
  because its faults run again at each new tip (2a). `--help` has every key.

## 3. Order the checks by cost: the long validation last, once, on frozen files

A fix made after a check voids that check. So run the change's checks from the cheapest to the
dearest, and fix what each one finds before you start the next:

1. lint and format;
2. each claim in the change's documents and in its commit message, against the code, by command; a
   claim of coverage, by a test or by a manual case, against that test's assertions or that case's
   steps, with a gap named as a gap and a run that has given no verdict called planned, never a check
   (observed once: the messages of 4 of 23 fix commits claimed more coverage than there was, and a
   fresh reader who got the messages as claims found them; the next reader found a fifth such claim, in
   a message reworded to mend one of the four). Do it before the push: a pushed message changes only by
   a force-push;
3. the documentation and count sweeps: stale names, and every number recomputed;
4. the fresh reader of section 2, for a round that rewrote text others act on and that section 2 does
   not let go without one, so that its findings are fixed on files the later checks then judge once:
   mutants and gates prove the code, not the sentences (observed once: a round proven by eight
   mutants, two full gate runs and a stale-text sweep still held six defects, each of which passed all
   of those checks, that a fresh reader then found; fixing them took two more commits and a second gate run on each system, about 45 minutes);
5. the acceptance run;
6. the long validation (the tests that [tests-by-area.md](tests-by-area.md) asks for before "done", the full probe, the whole-tree gate), last and once, on
   frozen files: files that no longer change.

A review fix made after the long validation sends you back to it, which is why the cheap checks
come first. When the validation has finished, compare each touched file's modified time with the
run's start time (`reading-gate-output.md`, section 3).

## 4. A text that goes outward: written after the freeze, its facts generated, one reader

A pull-request body, a runbook or a review guide written while the code is still moving holds counts,
ids and ranges that go stale, and each re-read of the stale text costs a round (observed once, in a
sample of eight Major findings from reviews of such texts: four were stale hand-written facts or
references).

1. Write it after the batch's code is frozen, never before. A draft written earlier is rewritten from
   the frozen tree, not patched.
2. Every count, commit id and range in it comes from a command run when the text is written, or the
   text names the command and gives no number. What was checked, and how, comes from the review records,
   never from the plan's acceptance criteria: one text described a planted case that nobody had planted.
   A measured range (`-0.5 to +0.7 ms`) stays out even when a command prints it:
   [claim-boundaries.md](claim-boundaries.md), the bullet on a range from a few runs. Where a script
   writes the file, a correction goes into the script, which then writes the file again; never edit the
   generated file. After each correction, compare every block copied from an approved document with its
   source, byte for byte.
3. One reader checks it, given a planted false claim as in section 2. Section 2's cap of four real
   claims in a brief applies to the claims the reader re-derives; the generated facts need none, since a
   command produced them. The reader of a pull-request body is also asked what the text leaves out, such
   as a commit that no review has read. A runbook's reader also gets the cases as approved and its
   proof files, and is asked for each step that destroys data (and whether the parts agree on when it runs), each
   approved precondition the runbook restates, each command that, as it expands where the runbook runs
   it (the folder, the `.env` read there, a pipe escaped for a table), differs from the line that was
   proved, each check that would also pass on the wrong settings, and each alternative branch, walked
   against what the tool expects (observed once: 19 gaps in a runbook of 37 command lines and some
   120 claims, written from proved lines; none was in the blocks copied byte for byte, and one was a
   re-seed that also deletes real rows).
4. A second round runs only when the first found a Major or worse. For an outward text this replaces
   section 2's re-review: after a first round that found only Minors, the author re-derives by command
   each fact a fix changed. When the second round still finds a Major or worse, stop and hand the
   operator the open findings: a third round is not started.
5. A new statement put in after the last read, not the fix of a finding (item 4 covers that), sends the
   whole text back to the reader: "the full suite was not run" stood beside a new line that said it had
   passed. When a layer of the stack moves, derive the range in every published text again
   (`git merge-base --is-ancestor`): one move made "includes #82 to #N" false in 11 of them.
6. An agent asked to draft such a text gets the gate results and the merge facts word for word. It
   returns two lists beside the text, the claims it dropped because it could not verify them and its
   questions for the author, and leaves unticked each checklist box that is the author's judgement
   (observed once, over 17 drafts: none claimed a check that had not run, and the lists caught two
   errors in the coordinator's own notes). After the last push to the branch, read each draft again
   against that push and the checks the host really runs, because either can make a sentence false.
   Before anything is created, scan the drafts for machine paths, names of sessions, key-like
   strings, a barred attribution line and cross-reference markers left unresolved.
