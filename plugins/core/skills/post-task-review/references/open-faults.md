# The list of a change's open faults

A fault that a check, a reviewer or a walk through the product wrote down about a change stands in one list until something ends it.
Written down is not enough: in one project 22 of the 44 faults that got past review in a month had been written down before the merge, then
accepted, called small or dropped, and at least 20 of the 44 reached production. So `close_state.py --finished` asks for the list at every
finished task and prints a `Faults:` line.

## 1. Draw the list

Read every text about the change: reviews and readers' reports, comments on the pull request, notes of tests and walks, task files, hand-offs,
commit messages. Read above all what such a text sets aside, as small, as old, as not counted, or for later: that is where faults disappear.
Then write `.ai/tmp/faults/<slug>.md`, at the path that the `Faults:` line prints:

```
Searched: <each text you read, by name>
Read by: <each commit that will be merged, by its id, with who read it and did not write it, "only its author", or "no commit to merge">
Posted: <link to where others can read this list>
- open | <what the user meets> | <costly or not> | <what would be right, and what must survive the fix> | <the text that names it>
- fixed <commit> | <what the user meets>
- no fault: <proof>; <for a costly one, the second reader who agrees> | <what the user meets>
- left: "<the person's words>" (<YYYY-MM-DD>) | <what the user meets>
```

- **The first line is what makes it a list.** Without it nobody looked. With it and no row, somebody looked and found none: for most small
  changes that line and `Read by:` are the whole list.
- **`Read by:` leaves out no commit** that `git log --format=%h <base>..HEAD` prints, all on one line. A reader's report says
  which commits it covers; you are a reader only of what you did not write. The script prints this line below `Faults:`,
  and the report of the review repeats it as it stands. Which readers count, and what "only its author" leads to:
  [effort-weights.md](effort-weights.md), section 1, "Before a merge".
- **Put it where the merge is decided:** a comment on the pull request, or the tracker, as the project says. Git ignores `.ai/tmp/`, so a list
  that only lies there is unknown to everybody else (seen: seven walks had been made and written up on one computer, while the merges were
  decided on another from texts that said "not yet walked"). Posting it is the person's to allow. One yes covers this list and its later
  edits. Until then, give its rows in the report, and leave the `Posted:` line out.
- **One line for each fault, no sub-points,** however long the line gets. The script reads these lines and no others: with a table, a
  heading, a comment or a wrapped line in it the file counts as no list, and a sub-point counts as a fault of its own.
- **A fault that lets strangers in is not described in public.** Its row says that there is one and who was told.
- **Draw it again right before the merge.** An older one misses what was written since.

## 2. Whose fault it is

| The fault was brought by | It stands in |
|---|---|
| this change, or it is older and this change shows it in a new place, copies it or makes it worse | this change's list |
| an unmerged branch below this one | that branch's list; tell its owner |
| a change that is merged and not released yet | the list of that change, for whoever decides the release |
| older code | a task file; a costly one stands at the top of the report too |

## 3. The costly class

Money, a person's data, access and rights, or work that a person loses. In doubt it is costly. A costly fault counts as old, or as none, only
once a second reader agrees. The costly class lies within the row "High" for Impact in section 3 of the `test-planner` skill's
`references/artifact-levels.md`, which holds more: change both together.

## 4. What ends a fault

A written-down fault ends in one of three ways: **fixed** in the commit that will be merged; **no fault**, by a proof that it is none or
cannot be reached; or **left** by the person's own word on that one fault. A failed try to reproduce it ends nothing, and neither does
"small", "old" or "known". That the approved text asks for it is no proof either: what a user meets as untrue or as a loss stays open until the
person who approved the text has ruled on it. A proof is something you ran or read at the commit that will be merged, and it shows that no
user can meet the fault; a text that says how it should be is none. A yes to the merge, or to a list as a whole, is no word on one fault.

## 5. What an open fault holds

The report names each open fault that a user can meet, and the person decides. The kit holds no merge by itself. A project that wants it to
writes the line `Open faults: hold` below `### Project rules` in its `AGENTS.md`: then a missing list or an open fault makes the last line of
`close_state.py` read `no`.

## 6. Repair without asking

A fault in the task's own change is repaired, with no new plan and no new yes, unless the repair alters what was agreed, outgrows the change,
or the fault is still open after two rounds: then ask, with the fault's row. An older fault is not repaired on the way: section 2 says where
it goes.
