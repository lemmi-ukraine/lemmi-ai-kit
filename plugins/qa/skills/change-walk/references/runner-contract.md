# What a project's own walk script has to do

For Steps 3 to 5 of [change-walk](../SKILL.md): read it before you write or change the script, and before you trust a
result of it. The kit ships no program that drives a browser, because each project has its own language, app and
servers. This page says what such a script owes. No script yet, and only a few rows: walk them by hand in the browser
that the project page names, in the same order and with the same outcomes.

**First [servers and data](stand-in.md):** the script starts nothing before its section 1 holds.

## 1. What it runs with

- A browser library in the project's own language. Has the team one in use, take that one.
- A container, by sections 1 to 3 of [The runner](../../component-stories/references/runner.md): what the script looks
  at before it writes anything, the one fixed image with the browser that the library's version expects, and the exit
  codes. Its row on stored pictures does not concern a walk, which compares with none.
- One commit as its input. It builds from a clean checkout of it, reads the commit back from the running app, and
  stops when the two differ.

## 2. How it treats the list

- **It reads the agreed list as it stands.** What a row expects comes from the row and stands nowhere in the code;
  the code says only how to get there. An expectation that stands in the list and again in the script
  drifts apart, and then the script checks itself.
- **It judges only what a row says exactly:** a text in quotation marks, and a number ("exactly 2", "at least 1"). A
  row that says "looks tidy" it marks `needs a person`, and the reader of the pictures decides.
- **A row that it cannot find in its steps, or a step without a row,** ends the run. It does not skip either.

For each row the same order: act, check what must be there, check what must be gone, wait until the page is at rest,
note the windows, take the picture, write the outcome. Every wait has an end. Rows that go on from one that could not
be done become `not walked`; other paths go on.

## 3. What makes a row fail

| Seen | Outcome |
|---|---|
| Something the row names is missing, or something it rules out is there | `fault` |
| An error in the browser's console, unless the script names it for that row as brought about on purpose, or it only says that the lock refused an address | `fault` |
| A window or message that opened and that no row names | reported by its title and the row in which it stood |
| A request that the invented server does not know | reported, and the row is not `holds` before somebody has looked |
| A request to an address that is not allowed | refused and reported |
| Nothing in the row can be judged by a script | `needs a person`, never `holds` |

An app often catches its own errors and only writes them to the console. A script that listens for crashes alone
hears nothing of these.

## 4. What it writes

One result file for each run, in a new folder beside its pictures, written row by row, so that a run that breaks off
still shows how far it came:

- the commit that the running app named, and the commit that was asked for
- the switches with the values that the app really had, not those that were meant
- for each row its outcome, the reason in words, the name of its picture and the open windows
- unknown requests, refused addresses, console errors, each with its row
- the exit code: `0` every row judged by the script holds, `1` a fault, or a row held
  back by a window or an unknown request, `2` could not run. A run with no row is a `2`

## 5. What a green run does not show

It shows that the quoted words and the numbers were right. It does not show that the page looks right, that a
sentence is true, that something is not covered or cut off, or that nothing else went wrong on that screen. It is the
reader's turn after it (Step 6), and the record says which rows only a script has seen.

## 6. Three planted cases before the first real walk

A script that has never failed has not been tried. Give it a small page of your own with three rows, and look for the
right answer to each:

1. The page looks right and writes an error to the console: `fault`.
2. A window opens by itself, and no row names it: it stands in the result by its title.
3. A row that no script can judge ("the picture is friendly"): `needs a person`.

Add a fourth row that is right in every respect. When that one fails too, the script fails everything, and the three
have proved nothing. Repeat all four after each change to the script's checks.
