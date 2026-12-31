# Execution Lanes (optional)

> Optional, and run on two real features so far: end to end over three tasks (first run: all 40 new tests
> failed on their own asserts; nothing to settle at the join), and over a stack of four
> layers (99 of 99 new tests failed on the parent and passed on the tip). Treat the steps as a starting
> point. Nothing else in the skill depends on it.

When the approved requirements, design and test plan are enough to write tests without seeing the
implementation, a task may run in two execution lanes. An execution lane is not a review lane: it
decides who writes what, not who checks it.

## The lanes

- **Lane field.** Every task in `tasks.md` carries a Lane field: D (development: writes the
  implementation) or T (tests: written from the requirements, design and test plan only, in new
  files). An old test that the change breaks, as the task names it, is the T lane's too: it moves to
  the new behaviour there, and the D lane leaves it alone.
- **Disjoint file sets.** The two lanes never edit the same file. A shared helper or fixture file
  belongs to exactly one lane.
- **Contracts first.** The T lane opens by writing each contract the two lanes share (a name, a
  signature, an error, a format) as a question, and the D lane answers every one before its first
  code edit, in a table of names and values with the exact code blocks the tests need to load (a
  migration, a type, a method without its behaviour): a script can then check the D lane against the
  table, and the join builds its red tree from the blocks. A format's answer names every field and
  the place where a null's reason goes: an unnamed `{}` slot is where two outputs built blind from
  one spec, such as two builds of one measurement compared field by field, differ without
  disagreeing. A practice, not a rule.
- **A red plan.** For each case the T lane hands over the assertion it must fail on before the
  feature exists or, for a case that guards today's behaviour, the mutant that must fail it.
- **Compare the two lanes' briefs before dispatch.** One pair disagreed on whether a test names its
  case id, and the T lane had to settle it alone.

## A start prompt for each lane

Fill the placeholders and send each prompt to a session or sub-agent of its own, working where the other
lane's files are not to be found.

```text
You write the tests of tasks <ids>, before their code exists. Read <requirements>, <design>, <test plan>,
the tasks' field "Test requirements" and the answers in <table of shared names>. Open nothing of the code
lane: no folder, no branch, no message of it. Write no feature code.
Each test fails today on the assertion that its task names, with the value named there. How to get that
red: <path of tests-that-can-fail.md>.
Your files: <new test files and helpers>. Old tests that the change breaks: <list, or none>; they are
yours too. Move each to the new behaviour and never loosen it.
Return: your files, one line for each case (its assertion and today's value, or the wrong version that
turns a guard red), and every question that the documents left open. Do not answer one yourself.
```

```text
You write the code of tasks <ids>. Read <requirements>, <design> and <tasks>. Before your first edit answer
every question in <table of shared names>, with the names, signatures, errors and formats you will use.
Open nothing of the test lane. When its tests fail on your code later, the requirements decide who is
right, and you never change a test.
Your files: <list>. Not yours: <list>.
Return: your commit, the table, and each place where you left the documents, with the reason.
```

## Join gate

Run by whoever owns the plan, after both lanes report. An export of the pre-feature commit holds no new
test, and of a changed old one the old version: copy the T lane's files over it, old tests included. A
test file that the D lane changed as well stops the join before anything is copied. Make the export with
`git archive`, which writes a plain tree with no history, and unpack the archive in the scratch
folder (`<scratch>` below; `<start commit>` is the pre-feature commit). On Windows write it as
`git -c core.autocrlf=input archive ...`: with `core.autocrlf=true` each text file that no attribute
holds at LF is exported with CRLF, and a test can be red for its line ends alone:

```bash
git archive --format=tar --prefix=pre-feature/ --output="<scratch>/pre-feature.tar" <start commit>
```

At each of the two runs below note, in the folder of that run, how many tests it reports, and the checksum
of every test, helper, fixture and snapshot, each path in quotes and always in the same order:

```bash
git hash-object -- "<test file>"
```

1. Run only the T lane's tests in `<scratch>/pre-feature`: every one must fail, for the reason the
   test plan gives; in an old test file only the changed cases have to. Where that reason is the test's
   own assertion, add the code blocks of the D lane's answers to the export first, since a missing name or column makes a test red for the
   wrong reason. A new or changed case that passes there proves nothing about the feature: send it back to the
   T lane, unless the red plan names it as a guard of today's behaviour. A guard is proven when its
   mutant fails it on a throw-away copy, which needs no feature code. **A red run proves no more than
   its first failing step:** what stands below that step in the test has neither run nor failed.
2. Run the same tests on the D lane's tree. Every one must pass, with the names, the order, the checksums
   and the number of tests of step 1. A difference stops the join, however green the run: a test that was
   loosened, or that the runner no longer finds, turns nothing red. Line ends alone are none
   (`git diff --no-index --ignore-cr-at-eol "<one>" "<other>"` prints no change). A test that
   really has to change (step 3) goes back to step 1 and is seen red again first, under its new checksum. Start the wider run as soon as the first failing step of step 1
   passes, because everything behind that step runs for the first time now. Before running a mutant there,
   follow what it says literally through the order of the real code's commits, and next to it run a
   variant that does take effect: "take the lock as the step begins" changed nothing, because the step
   commits at its first write, which releases that lock.
3. A failure at step 2 is settled against the requirements, never by editing the test to fit the
   code. Record it: the lane reports the change in its hand-back, and the session that holds the
   spec logs it as a CH row in the overview's Changes after approval, because only that session
   writes the overview and gives out its ids
   ([overview-and-changes.md](overview-and-changes.md#ids-and-the-one-writer)).
4. Where the host keeps the T lane's record (Claude Code keeps a transcript of each sub-agent), search
   its tool calls for the D lane's folder, branch and file names. A read of one means that this test was
   not written blind: a fresh T lane writes its cases again, or the report says so. No record: the report
   says "not checked".

Whether a throwaway build of the interfaces before the join finds faults of the tests earlier is not known.
It is no step here until two joins have counted it; how to count yours stands in the kit's own repository,
`docs/research/2027-01-throwaway-build-before-a-lane-join.md`.

## Joining into a stack of layers

When the feature lands as stacked pull requests, the join runs once per layer, from the bottom:

- **Build each layer by script** from the lanes' final commits, in a clone no lane uses: a code
  commit (the paths the D lane changed for that layer's tasks), then a tests commit (the T lane's
  files for it).
- **Declare each layer's files as patterns and check the layer against them:** no undeclared path,
  no touched protected file, no altered old test but those that a task names as broken by the change.
- **Prove the layer's new tests** red on its parent's tip, with the tests copied in, and green on
  its own tip, and run the project's static checks on each tip.
- **Plan the cases for it in the test plan.** Where one case calls for routes of several layers,
  write a test for each route and let it travel with that route's layer; a test file the layers share
  and add to exists in one version per layer, and no version deletes a line of it.
- **A change to the layer table** that the join forces is logged as a CH row, never made silently.

## What the split does not do

The split changes who writes the tests, not whose list of properties they come from, so it does
not replace an independent mutation pass or the review.
