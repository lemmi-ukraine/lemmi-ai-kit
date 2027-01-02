# Planted faults: several at a time, and chosen by a program (2027-01-01)

`mutant_run.py` of the closing skill plants faults in a copy of a project and says whether the tests notice. People write the
faults, and the script takes one after the other. Two trials asked whether it should take several at a time, and whether a program
should choose them. The bars stood in writing before the first run, and so did the rule by which the changes were drawn.

| Question | What ran | Refuted if | Result |
|---|---|---|---|
| Do several faults at a time take less time and give the same verdicts? | 17 faults in this script's own newest code, with 14 of its tests, by 1, 2 and 4 workers | 4 workers save less than a third of the time, or one verdict differs | **held:** 47 % less over two rounds, every verdict the same |
| Do faults that a program chooses lead to new tests? | 101 faults of five kinds, in the changed lines of eight finished changes of this kit | fewer than one in ten of those that pass every test does | **held, and no more than that:** 7 passed, and 2 of them, at one place, show a missing test each |
| Does one fault a line, in a fixed order of kinds, find more than a draw? | the same changes, 64 faults each way, 27 of them in both | the order leads to fewer new tests than the draw | **refuted:** none, against two at one place |

Nothing became an option of the script. What did change is said below each trial.

## Several at a time

Each worker had a copy of the project of its own, took the next fault from one list, and ended with the unchanged tests. A fault that
could not be judged beside others was to run again alone; none had to. Other builds were at work on the computer all the time, so the
runs of one round were taken in turn.

| Way | First round | Second round |
|---|---|---|
| 1 worker | 776 s | 1,107 s |
| 2 workers | 480 s | not run |
| 4 workers | 455 s | 546 s |
| the faults in four files, the script as it is started once for each, all at the same time | not run | 796 s |
| in eight small files that name only the tests that have to notice, one file after the other | not run | about 450 s, reckoned from two of them: 6 faults in 102 s, 2 faults in 53 s |

```text
computer: AMD Ryzen 7 5800H with Radeon Graphics, 16 processors, 16.5 GB of memory, 5.5 GB of it free, files on NTFS
system: Windows-10-10.0.26300-SP0, Python 3.11.15
load: 53 % before, 15 % after the first round; 21 % before, 22 % after the second (the processors' time in use, over a second)
```

**What took the time** is that all the tests of a file run again for every fault, though one or two of them have to notice it. One such
run took 37 s alone and 53 s beside three others, in the second round 54 s and 74 s. Small files that name few tests save as much as
four workers do, one run at a time and with no code.

**What was decided:** no option. Workers inside the script would bring a copy for each, an environment for each where uv builds it, and
a stop from outside that has to end several test runs at once, whose tests do not run on Windows. The page says instead to keep each file
small ([fix-rounds.md](../../plugins/core/skills/post-task-review/references/fix-rounds.md), note 2g). If a list that cannot be
split so takes longer than somebody can wait, the numbers above say what workers would save.

## Chosen by a program

The changes came out of a draw with the seed 20270102 over the 326 features and fixes up to `770d85d6` that add 10 to 150 lines to one
Python program and change one test file. They were taken in the order of the draw, where that test file was green here and took less
than 40 seconds: of the first fourteen eight were too long and one was red here, which left the five that were planned. Time was left,
so three more of the next sixteen followed, picked because their test files are quick: `381462002`, `906a1ac2e`, `fc48b575a`, `75d6c94f6`,
`27e0f5d41`, then `335c39df8`, `4c5d744a5`, `af4cd8832`. A throwaway program made the faults in the changed lines. One way took the
first kind of the table below that fits a line, from the top, at most twelve a change; the other drew as many from all possible
places. Each fault ran against the change's own test file. What passed was judged from the code, before the list was opened that says
which way each fault came from.

| Kind, in the fixed order | Planted | Passed every test | Led to a new test |
|---|---|---|---|
| a comparison turned round | 47 | 0 | |
| a word swapped, such as `and` for `or`, `True` for `False`, `startswith` for `endswith` | 18 | 0 | |
| a condition negated | 22 | 0 | |
| a default changed | 3 | 2 | 0 |
| a number off by one | 11 | 5 | 2, at one place |

**The one place:** `if nul < 0` in `task_header.py`, moved to `nul < 1`, lets a file pass whose first byte is a NUL, as text in UTF-16
with the high byte first has. At `770d85d6` all 323 tests of that program still pass with it. Four lines above, the same number moved
in `at = error.start if nul < 0 else min(nul, error.start)` takes a test of its own: a file that begins with a NUL and holds a byte that
is no UTF-8 on a later line, for which the message then names that line and not the first. The other five that passed cut a
title in a message at 61 characters in place of 60 (twice), emptied a word or a sentence of a help text (twice), and changed a default
that nothing reads.

**What the order did:** it puts the loud kinds first, and the tests caught all 87 of those. On the line with the gap it turned the
comparison round, which was caught, and stopped there. For 207 of the 300 changed lines of code none of the five kinds fits.

**What was decided:** no such program. Two missing tests at one place for 101 faults do not pay for a reader of one language in a
shipped script.
Fresh readers who proposed wrong versions of finished changes did better: of 40 such versions 25 passed every test (note 2c of the page
above). The page now says which faults are worth writing by hand: move the number at a boundary by one before you turn a comparison
round.

## What it does not show

- How it is elsewhere. This was one busy Windows computer, and the tests start programs and repositories of their own. Lighter tests, or
  a computer with nothing else to do, can gain more or less.
- That several at a time are safe in every project. These tests share no port, no database and no file outside their folders.
- The whole time of the eight small files: two were run, and six were reckoned from them.
- A firm share. Seven faults that passed are few. The five planned changes alone had 43 faults, of which 3 passed and none led to a test,
  so by them the idea would be refuted.
- That a fixed order is worse than a draw in general. One place decided it. The draw took 12 of the 35 possible faults of that change,
  so with another seed it would have missed both in about four of ten cases.
- How tests do at a boundary. Of the 11 numbers that were moved only the two at that place are compared with something; the others
  are places in a list, lengths of a cut, the start of a count and a default.
- What loud faults find where the tests are weaker. Most tests here were themselves tried with planted faults when they were written.
- Changes whose tests take long, which were most of those drawn. Their times were reckoned from eight tests each, and too high for
  files of many quick tests: one that was reckoned at 108 seconds took 16.
- A second opinion: one person wrote the program that made the faults and judged what passed.
