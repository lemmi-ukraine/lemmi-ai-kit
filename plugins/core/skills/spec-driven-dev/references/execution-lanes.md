# Execution Lanes (optional)

> Optional, and run on two real features so far: end to end over three tasks (all 40 new tests red on
> their own assertion at the first run, and nothing to settle at the join), and over a stack of four
> layers (99 of 99 new tests red on the parent and green on the tip). Treat the steps as a starting
> point. Nothing else in the skill depends on it.

When the approved requirements, design and test plan are enough to write tests without seeing the
implementation, a task may run in two execution lanes. An execution lane is not a review lane: it
decides who writes what, not who checks it.

## The lanes

- **Lane field.** Every task in `tasks.md` carries a Lane field: D (development: writes the
  implementation) or T (tests: written from the requirements, design and test plan only, in new
  files).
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

## Join gate

Run by whoever owns the plan, after both lanes report. The T lane's tests are new files, so an
export of the pre-feature commit does not hold them: copy them in. Make the export with
`git archive`, which writes a plain tree with no history, and unpack the archive in the scratch
folder (`<scratch>` below; `<start commit>` is the pre-feature commit). On Windows write it as
`git -c core.autocrlf=input archive ...`: with `core.autocrlf=true` each text file that no attribute
holds at LF is exported with CRLF, and a test can be red for its line ends alone:

```bash
git archive --format=tar --prefix=pre-feature/ --output=<scratch>/pre-feature.tar <start commit>
```

1. Run only the T lane's tests in `<scratch>/pre-feature`: every one must fail, for the reason the
   test plan gives. Where that reason is the test's own assertion, add the code blocks of the D
   lane's answers to the export first, since a missing name or column makes a test red for the
   wrong reason. A test that passes there proves nothing about the feature: send it back to the
   T lane, unless the red plan names it as a guard of today's behaviour. A guard is proven when its
   mutant fails it on a throw-away copy, which needs no feature code.
2. Run the same tests on the D lane's tree. Every one must pass. Before you run a mutant there,
   trace its literal wording against the order of commits in the real code, and run the effective
   variant beside the literal one: "the lock is taken at the start of the step" changed nothing,
   because the step's first write commits and releases that lock.
3. A failure at step 2 is settled against the requirements, never by editing the test to fit the
   code. Record it: the lane reports the change in its hand-back, and the session that holds the
   spec logs it as a CH row in the overview's Changes after approval, because only that session
   writes the overview and gives out its ids
   ([overview-and-changes.md](overview-and-changes.md#ids-and-the-one-writer)).

## Joining into a stack of layers

When the feature lands as stacked pull requests, the join runs once per layer, from the bottom:

- **Build each layer by script** from the lanes' final commits, in a clone no lane uses: a code
  commit (the paths the D lane changed for that layer's tasks), then a tests commit (the T lane's
  files for it).
- **Declare each layer's files as patterns and check the layer against them:** no undeclared path,
  no protected file, no existing test changed.
- **Prove the layer's new tests** red on its parent's tip, with the tests copied in, and green on
  its own tip, and run the project's static checks on each tip.
- **Plan the cases for it in the test plan.** A case that needs the routes of several layers is
  split into one test per route, so that each rides the layer of its route, and a shared test file
  that gains tests per layer is built in one version per layer, with no line of it deleted.
- **A change to the layer table** that the join forces is logged as a CH row, never made silently.

## What the split does not do

The split changes who writes the tests, not whose list of properties they come from, so it does
not replace an independent mutation pass or the review.
