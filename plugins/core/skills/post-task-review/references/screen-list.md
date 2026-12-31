# The list of a change's screens, before the code

What a person will do and see, one row for each state they come to, written while the change is planned and shown before the code. Whoever
approves a change in words meets its screens only once they are built, and the state that nobody named comes out there. "Screen" here is
anything the person sees: a page, a dialog, a message, a part of a page that changes.

## When it is due, and where it stands

| The change | The list |
|---|---|
| nobody can see or meet a difference | one line in its place: `Screens: none changes, searched <where> for <what>.` |
| a fix, a wording, a look | one to three rows: the step that was wrong, now right, and beside it what must not change |
| a part that several screens show | the rows of the change; every other way the part is used adds one, marked `as today`, that names the screens with it |
| a new or changed flow | the main path, often 3 to 9 rows (a habit of authors, nobody has measured it), then its branches |
| several goals | a list of its own for every goal, in the order of their weight |

A spec has the section "Screens" for it, in `requirements.md` or `spec.md`. A small task has it below its plan lines. Somebody who only asks
which screens a change will show gets it as the reply. A row replaces no scenario and no test case: it names the scenario it shows by its id.

## The form

```markdown
- **Goal:** <who gets what done, in one sentence>
- **Today:** <each screen that changes, as it is now, in one line; `new` for one that is not there yet>
- **Start:** A: <role, data, settings; what the browser has kept; what the server will answer>. B: <the differences to A>.
- **Ways here:** <all that leads to the first screen: menus, links, mails, addresses>. Search: <what you searched for, and where>
- **Comes up unasked:** <windows, messages and banners that can be due on these screens, and which goes first>. Search: <the same>

| # | The person | The screen then shows | No longer there | Asked for by |
|---|---|---|---|---|
| 01 | Start A: <one action, the control by its label> | **<Screen>:** "<words on it>", exactly <n> <things> | "<old words>" | <`AC-01`, the person's words, `as today` or `guess`> |

- **Stays odd:** <a known fault that a person will still meet, and who accepted it | nothing known>
- **On no screen:** <what no row can show, and where it is checked | nothing>
```

**A fix, a wording or a look** writes the start, its rows and the line "Built from" (below). Each other line stands there only when it says more
than "nothing".

## What a row holds

Later somebody who did not build the change goes through the running product along this list, row by row, with nothing else in hand. So:

- **A start they can set up,** as many of them as the rows need. Each row goes on from the one before it, unless it opens with `From 03:` or
  `Start B:`.
- **One step into one state.** The action and what follows it, not a still picture. A dialog that opens and a part of a page that changes are
  states too. Steps between which nothing looks other than today may share a row; a wait that this change touches is two, the waiting screen
  and what comes after it.
- **Facts that are answered with yes or no.** The screen's name, then words in quotes, letter for letter, and counts in digits with "exactly" or
  "at least". Never "works", "correct" or "as expected". Words that nobody has decided yet stand in [square brackets]; none are left when the
  code starts.
- **Something that is there, beside each thing that is gone.** A page that is still empty lacks the old words too.
- **A difference from today.** Every row but those marked `as today` fails on the build before the change. One that passes there shows
  nothing about this change: sharpen its words.
- **What cannot be seen, at the place where it shows.** "The choice is saved" is nothing to look at; "reloads the page: still `Weekly`" is.
- **A number that stays.** Two digits. Nobody numbers the rows again, and the number of a dropped one is not used for another.

## Find the rows that nobody named

Write the main path first, from the request and from today's screens, never from finished code, whose faults the list would copy. Then, as a step
of its own, put these questions to each screen in the list; for a fix, a wording or a look, to the step that changes. An answer that a person
can meet becomes a row:

| Ask | Look for |
|---|---|
| What stands here before the answer is there? | the wait; an answer so late that the person has gone on; a second answer after the first |
| What if there is nothing, or something is missing? | no entries yet; one value absent; a text much longer than its place |
| What if it is refused or breaks? | what the person reads, what they can do next, and whether what they typed is still there |
| Who else comes here? | the first visit, another role, somebody signed out, a setting switched off |
| What happens on the way back? | a reload, the browser's Back, a link saved before the change, what is due again after them |
| What opens without being asked for? | on a timer or after an event; two at once, and which goes first; the screen under it once it is closed |
| How do people leave? | each way out: a row at least for the usual one and for the control that goes one step back |
| Does it work with the keyboard alone? | each control can be reached and used, the focus can be seen, and it lands somewhere sensible when a window closes |
| In which case is this sentence untrue? | asked of every sentence on the screen; that case gets a start of its own |

Four things are searched for, because memory leaves them out. Write the search beside the answer:

- **The ways here:** the screen's address and the code that opens it, menus, mails and redirects included.
- **What comes up unasked:** the calls that open a window or a message, in the whole product and not only in this screen's folder.
- **Other screens with the same part:** the part's name, then each page that places it.
- **A drawing:** go down it from its first line to its last. No text and no control of it is without a row. How its parts
  are matched with the library, and the finished page with the drawing: `references/screens.md` in the `spec-driven-dev` skill (Planning pack;
  without it, name each part that the library cannot draw, and lay the finished page beside the drawing yourself).

Then hold the list against the plan. A line of the plan that a person should notice and that no row shows is a gap in the plan: a reason that
only a program receives has told the person nothing. A row without anybody behind it is a `guess`.

## What its elements are built from

A spec says it in its table "Elements of the Screen", and the list does not repeat it. A small fix has no such table and writes one line under its rows:

`- **Built from:** <the part's name in the catalogue of the project's library, and the input that shows this state>`

Look it up in the catalogue now, or in the library's code when it has no catalogue. A part that only looks close is no match: say what it
lacks, and ask whether the library gets it before you style it on the page. "Add it" is a task of its own that comes first,
done when the catalogue shows the new part in each of these states: `lemmi-ai-kit-qa:component-stories` writes those examples; without the QA
pack, write them as the library's other parts have them.
No library: `No library of screen parts: searched <where>.`

## Show it, and get the yes

- **What needs a choice comes first:** each wording still in brackets, and each `guess` for which two sensible answers end differently for the
  person, with today's screen beside tomorrow's and what you recommend. A recommendation that leaves a fault in sight says so in the same
  sentence. Then the other rows.
- **Every other `guess` is built as you recommend** and keeps its mark. One line says how many there are, so that the person can ask for them.
- **More than about ten rows** (a starting value, not a measured one) get approved unread: show the rows with a choice, one line for each screen,
  and a link to the whole list.
- **The list adds no stop of its own.** In a spec it is approved with its document. In a small task the go-ahead that covers the plan lines covers
  it; only what needs a choice waits for its answer.
- **Before you show it, go through the questions again** for what is missing. In a spec the plan review does so too, on trial, and only lists what
  it finds.
- **The yes covers what the rows say, and nothing else.** The list is the least that is checked. A state without a row has not been accepted,
  and a fault you know of is named under "Stays odd", not left out.
- **Afterwards a row changes only with the person's agreement,** in a spec with a `CH-` row in the overview.

**On trial, for the first five changes with a list:** one picture of the finished screen for each row, made as the project allows and read by somebody
who did not build it; `lemmi-ai-kit-qa:change-walk` says how, where that pack is installed. When none of the pictures has shown a fault, the pictures go again.

## Two short lists

**A fix:** a report can be exported only once, because "Export" stays grey.

```markdown
- **Goal:** somebody exports the same report a second time.
- **Today:** Report: once pressed, "Export" stays grey under "Preparing your file".
- **Start:** A: an account with the finished report "March"; the file service answers. B: as A, but it refuses.
- **Ways here:** the list of reports, the link in the mail "Your report is ready". Search: `git grep -n "reports/"`

| # | The person | The screen then shows | No longer there | Asked for by |
|---|---|---|---|---|
| 01 | Start A: opens "March", presses "Export", waits for the file | **Report:** "Export" can be pressed again | "Preparing your file" | "it only works once" (the request) |
| 02 | Start B: the same | **Report:** "The file could not be made. Try again."; "Export" can be pressed | "Preparing your file" | guess |

- **On no screen:** that both files hold the same figures: the test of the export
- **Built from:** Button, its input `busy`; Message, its kind `error`
```

Row 02 came from the question on what is refused. Today "Export" stays grey there too, and the request does not name it.

**A new flow:** a folder is shared by a link. Only the rows; the lines around them are as above.

```markdown
| # | The person | The screen then shows | No longer there | Asked for by |
|---|---|---|---|---|
| 01 | Start A: opens the folder "Plans", presses "Share" | **Share:** "Anyone with the link can read"; exactly 1 button, "Create link" | | AC-01 |
| 02 | Presses "Create link" | **Share:** the link; "Copy", "Switch off" | "Create link" | AC-01 |
| 03 | Closes the window | **Folder:** "Shared" beside the name "Plans" | the window "Share" | guess |
| 04 | From 02: somebody without an account opens the link | **Shared folder:** "Plans"; exactly 3 files | "Share", "Delete" | AC-02 |
| 05 | From 02: the owner presses "Switch off"; then as 04 | **Link ended:** "This link no longer works" | "Plans" | AC-03 |
| 06 | Start B, a folder that holds other people's files: as 01 | **Share:** "Anyone with the link can read your files"; "2 files of others stay hidden" | "Anyone with the link can read" | guess |
```

Row 06 came from asking when the sentence in row 01 is untrue.
