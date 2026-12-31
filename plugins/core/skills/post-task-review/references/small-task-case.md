# One written case for a small task

For the session that check 4 of the `post-task-review` page sent here. You need no other page and no other skill. Ask nobody and wait for nobody: the person
reads the case together with the change.

**Find the cases first,** by each name you changed and in the person's words: `grep -rlF --include="test-*.md" --include=checklist.md -- "<it>" .specs` in
the main checkout (git may ignore that folder), then wherever `AGENTS.md` says cases are kept. None there: say so, and add one only under point 2.

1. **Correct before you add.** A case whose result the request makes untrue gets the new one. A case beside this behaviour that lacks one value or one
   line gets it. The plan of a finished task (merged, or its tasks all ticked) stays as it is and takes no new case: say how many there are.
2. **One new case, at most three,** and only where cases for this part are kept: the person's own example first, then what you tried in check 2 and
   could break again. More than three: say that the ticket entry of `test-planner` fits, and leave them out.
3. **In the form of the cases beside it,** with the next free id. They have no form: `<condition> -> <exact result> [<source>]`.
4. **The result comes from the request, never from your code.** The source is the person's words or the ticket. A value that nobody gave is written
   `[UNGROUNDED]`, and you ask for it in your report.
5. **It must be able to fail:** the result differs from what the old behaviour gave, and it is the outcome the person asked for, not a step before it.
6. **Where:** the file that holds the cases beside it, no new file and no new suite. **Cases in a tool outside the repository:** change nothing there,
   also when you could. Put the id and the new words into your report, ready to copy: a person enters them.
7. **A step in `.ai/critical-journeys.md`** that you changed, or that reads what you changed, gets its case too. Give the owner of that file the changed
   row, and do not edit it.
