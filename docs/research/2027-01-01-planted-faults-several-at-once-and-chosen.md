# Planted faults: several at a time, and chosen by a program (2027-01-01)

`mutant_run.py` of the closing skill plants faults in a copy of a project and says whether the tests notice. People write the
faults, and the script takes one after the other. Two trials asked whether it should take several at a time, and whether a program
should choose them. The bars stood in writing before the first run, and so did the rule by which the changes were drawn.

| Question | What ran | Refuted if | Result |
|---|---|---|---|
| Do several faults at a time take less time and give the same verdicts? | 17 faults in this script's own newest code, with 14 of its tests, by 1, 2 and 4 workers | 4 workers save less than a third of the time, or one verdict differs | **held:** 47 % less over two rounds, every verdict the same |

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
a stop from outside that has to end several test runs at once, which cannot be tried on Windows. The page says instead to keep each file
small ([fix-rounds.md](../../plugins/core/skills/post-task-review/references/fix-rounds.md), note 2g). If a list that cannot be
split so takes longer than somebody can wait, the numbers above say what workers would save.

## What it does not show

- How it is elsewhere. This was one busy Windows computer, and the tests start programs and repositories of their own. Lighter tests, or
  a computer with nothing else to do, can gain more or less.
- That several at a time are safe in every project. These tests share no port, no database and no file outside their folders.
- The whole time of the eight small files: two were run, and six were reckoned from them.
