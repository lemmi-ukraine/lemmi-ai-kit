# Every public part has an example

For Step 5 of [component-stories](../SKILL.md), when you write, change or read the library's coverage check. It is one
test of the project, in the project's language, beside the other tests of the library. The kit ships no program for it.

## What it reads

- **The parts:** everything that the library exports and that draws something, read from its export files. A list
  kept by hand would leave out exactly the part that was forgotten.
- **The examples:** a part is covered when an example draws it or names it as its subject, takes part in the test run,
  and has steps that check something: for a part that nobody can operate, its text or its name. An import alone
  covers nothing.

## What it must fail on

| Case | What it prints |
|---|---|
| Public parts without such an example | all of them at once, each with its name and its file |
| An exemption that names no exported part | the entry: the part was renamed or removed |
| Where the project stores pictures: a part whose every example skips its own | the part and the reasons given |
| An export written in a form the check cannot read | the line. Skipping it would hide a part |
| No part found at all | "could not measure", which is not a pass |

An exemption is for a piece that only other parts of the library use. It stands in one file with its reason and is
added on the person's yes, never to turn the check green.

Plant each case once and see the check fail, then see it pass without them.

## What it does not say

It counts parts, not states: a part with one good example passes while four of its states have none. The table of
states in Step 3 of the skill shows those. And it is about the library as a whole; whether one task's planned
conditions each have a test is `test-planner`'s question.
