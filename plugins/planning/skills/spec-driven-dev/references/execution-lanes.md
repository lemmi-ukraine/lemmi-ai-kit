# Execution Lanes (optional)

> Optional, and untried: the practice is reasoned, not run end to end on a real feature. Treat the
> steps as a starting point. Nothing else in the skill depends on it.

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
  code edit. A format's answer names every field and the place where a null's reason goes: an
  unnamed `{}` slot is where two outputs built blind from one spec, such as two builds of one
  measurement compared field by field, differ without disagreeing. A practice, not a rule.

## Join gate

Run by whoever owns the plan, after both lanes report. The T lane's tests are new files, so an
export of the pre-feature commit does not hold them: copy them in. Make the export with
`git archive`, which writes a plain tree with no history, and unpack the archive in the scratch
folder (`<scratch>` below; `<start commit>` is the pre-feature commit):

```bash
git archive --format=tar --prefix=pre-feature/ --output=<scratch>/pre-feature.tar <start commit>
```

1. Run only the T lane's tests in `<scratch>/pre-feature`: every one must fail, for the reason the
   test plan gives. A test that passes there proves nothing about the feature: send it back to the
   T lane.
2. Run the same tests on the D lane's tree. Every one must pass.
3. A failure at step 2 is settled against the requirements, never by editing the test to fit the
   code. Record it: the lane reports the change in its hand-back, and the session that holds the
   spec logs it as a CH row in the overview's Changes after approval, because only that session
   writes the overview and gives out its ids
   ([overview-and-changes.md](overview-and-changes.md#ids-and-the-one-writer)).

## What the split does not do

The split changes who writes the tests, not whose list of properties they come from, so it does
not replace an independent mutation pass or the review.
