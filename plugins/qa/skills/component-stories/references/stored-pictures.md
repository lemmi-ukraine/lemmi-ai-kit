# Stored pictures that come out the same

For Step 5 of [component-stories](../SKILL.md), when a picture is new, was meant to change, or differs without a
reason. A stored picture is the drawing of an example that later runs are compared with. A check that differs by
itself from day to day is soon switched off, so an unchanged library has to draw the same pictures every time.

## Hold still what moves

| What | How |
|---|---|
| The machine | pictures are drawn and compared only in the container of [the runner](runner.md) |
| The clock | the date stands at one fixed moment, and an expected date is worked out from that clock in the steps, never typed. Code that waits by comparing two readings of the clock never gets on while it stands: let such an example move the clock itself |
| Motion | stop every animation and transition before the picture is taken. A tool that stops those of the styles may leave a moving SVG, a canvas or a video running |
| The pointer and the text cursor | the pointer is parked away from the part, the cursor is hidden |
| The font | the picture fails when the font did not load. Look for the font's own entry with the state "loaded": the browser's "fonts are ready" also comes after a failed load, and its `check()` says yes to a font it has never heard of |
| Data | the example brings its own. Nothing random, nothing from the network |
| The frame | one size for all. What lies below its edge is not in the picture: give a long example a taller frame |

The steps end in the state that the example shows, after everything they started has arrived. A picture counts once two
taken one after the other are equal; when that does not happen within a time limit, the example fails as "still moving".
A tolerance for differing pixels is set once, small, for the whole library, and is not raised to get one example through.

What cannot be held still is left out of the example. Only when that is impossible does the example skip its picture,
on the person's yes and with the reason beside it; [the coverage check](coverage.md) reads these skips.

**A check that needs the tests' own frame** goes into a twin of the example that the catalogue hides and the tests
still run. In Storybook, for example, the tag `!dev` does that.

## One command writes them

- Only the refresh writes a picture. A test run writes none, not even a missing one: it fails and names the refresh.
  Some tools write a missing picture on the first run by themselves; turn that off.
- Refresh when a look was meant to change or an example is new, renamed or gone. Look at each changed picture, and name
  each in the report. A changed picture that you cannot explain is a finding about the part.

## Clean up only after a refresh that passed

A picture whose example is gone is deleted by the refresh, from the report of that very run. The clean-up deletes
nothing and says why when:

1. an example failed, or the report does not say that the run succeeded
2. no example recorded a picture
3. a picture that the report names is not on the disk
4. two examples recorded the same file

One function says where a picture lies, and the test's settings and the clean-up both call it. With two copies of that
rule, the first change to one of them makes the clean-up delete good pictures. A test fails on a path that is too long:
on Windows a path ends at 259 characters, the folder of the checkout included, unless long paths are switched on.

## Show that it holds

- Two runs on an unchanged library change no picture.
- An example that is still moving fails.
- Each of the four cases above deletes nothing, and a stale picture after a full pass is deleted.
