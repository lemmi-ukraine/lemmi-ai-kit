---
name: component-stories
description: >
  Add, change or review a part of a project's shared library of screen parts (a UI kit or design
  system that people browse in a catalogue, such as Storybook). Lists the part's states first, gives
  each state one example that serves as catalogue entry, documentation and test in a real browser,
  and reports every state that has none. Also for the library's own checks and the runner of its
  tests. Not for a page that only uses a part, for a project without such a library, or for
  end-to-end tests.
when_to_use: >
  "add a loading state to our button", "write stories for the menu", "our design system has no chip,
  add one", "a part changed and its stories did not", "run the story tests"; or a spec's table of
  elements orders an addition to the library. Never on a request to build or restyle a page from
  parts that exist.
argument-hint: "[the part, and the states or the change you want]"
metadata:
  type: task
---

# Component Stories: one example for each state of a shared part

Needs the Core plugin. `KIT_CORE_PLUGIN_ROOT` is its installed folder: in Claude Code the `installPath` of the enabled
`lemmi-ai-kit-core@lemmi` in `claude plugin list --json`, from the entry without `projectPath`, else from this project's; in
Codex the path of the `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end.
The pages named here as "in the `post-task-review` skill" lie in `${KIT_CORE_PLUGIN_ROOT}/skills/post-task-review/`.

Four words, used the same way on every page of this skill:

| Word | Here it means |
|---|---|
| **library** | the code that holds the screen parts several pages share: buttons, fields, dialogs |
| **part** | one element of the library that a page can place |
| **example** | one state of one part, written as code that draws it. Storybook, for example, calls it a *story* |
| **catalogue** | the pages, built from the examples, on which people browse the parts |

An example does three jobs at once: it is the catalogue's entry, it is what the part's documentation page shows, and
it is a test. So a state without an example is a state that nobody can look up and nothing tests.

## When this skill activates

- A part is added or changed, or its examples, the library's shared styles or the catalogue's settings are.
- A spec or a plan orders an addition to the library.
- Somebody asks for a review of such a change, or for one of the library's checks.

Do NOT activate for a page that places a part as it is, or for a journey through several pages (`test-planner` gives
that its level). The project has no shared library: say where you searched and stop. It has a library and no
catalogue: say so and ask whether to set one up, as a task of its own.

## Rules that hold throughout

1. **A change to a part changes every page that shows it.** Edit only what the person asked for or an approved plan
   names. Work that turns out to need more, another part or a new look, stops for their answer.
2. **States first, examples second.** A list made afterwards describes what was written, not what is missing.
3. **An example that a person can operate checks something they would notice.** Drawn without an error is not a check.
4. **No example switches a check off.** An exception needs the person's yes and a reason. It stands in one list that
   names the example and the element; only a skipped picture stands in the example itself.
5. **"Not run" is a result of its own.** The report gives it with the reason, and never as passed.
6. **Facts stay where they are defined.** Name the file that holds a color, a size or a part's inputs; copy none of
   them into a plan or a document.

The project's own rules for its library win over this skill where the two differ.

## Step 1: Find the library's places

Write down where each lies: the parts and the file that exports them, the examples, the catalogue's settings, the
design tokens (the named values for color, type and spacing), the commands that start the catalogue and run its
tests, and the project's rules for changing the library. A place you did not find is named, not guessed. Where the
rules name a place for browsers and for the catalogue's server, start neither anywhere else, and start the server
with the setting that keeps it from opening a browser by itself.

## Step 2: Read the order

**A spec's table of elements is the order.** It stands in `spec.md` or `design.md` under "Elements of the Screen". A
row "an addition to the library" says what the nearest part has and lacks, which inputs the addition needs and which
examples will show its states. The line **New for the library** above the table says what becomes of it: add it,
change the nearest part, or style it on this page only. Once the person has approved that page, the line is the
decision; before that, ask. For a style on the page only, nothing is built here.

- Look once more whether the library has the part by now: in its exports and in the catalogue, today, not from memory.
- An addition comes **before** the screen that uses it, as a task of its own, and is done when its examples stand in the
  catalogue. A test of theirs that fails keeps it open. Tests that could not run are named in the report, and the
  person says whether the screen starts all the same. The screen uses the part by the name the catalogue gives it.
- A row that leaves an input or a state open goes back to the person, before a file is written.

**Without a spec,** put the same facts to the person in a few lines and wait for the answer: the part, each new or
changed input, the states, and what will look different on pages that exist.

## Step 3: List the states

Read the part's inputs, then fill this table before you write an example:

| State | What brings it about | Example | What its steps check |
|---|---|---|---|

- Every value of an input that alters the look: a kind, a size, a tone.
- Disabled, failed, loading, selected, open, empty and very long text, each where the inputs allow it.
- What a parent adds, when the part only works inside one: a choice inside its group.
- A state that only a click, a key or typing reaches. It gets steps that go there and check what they find.
- Focus and the look under the pointer: steps bring them about and check them, inside an example you have already. They
  become entries of their own only where the library shows such states that way.

One row, one example. Values of one input that need no steps may stand side by side in one example. At least one
example of each part has steps; where nobody can operate the part, they check its text or its name. When the code
draws a state wrongly or not at all, ask whether to repair it now; an example must not show the fault as if it were
meant. A state you leave out keeps its row, with the reason.

## Step 4: Build the part and its examples

1. **Changing a part?** First list who shows it, with the seven questions of `references/affected-area.md` in the
   `post-task-review` skill. Search for its tag or class, for styles and end-to-end tests that reach into it, for a
   service that opens it, and for other parts that contain it, whose users count too. Inputs and defaults stay as
   they are unless the order names them, because pages that never set an input show its default.
2. **A new part?** Build it like its nearest neighbour and export it where the others are exported: the coverage check
   sees only what the library exports.
3. **The look comes in through inputs.** A page spaces and places a part by an element it wraps around it, and sets no
   margin, width or layout on the part's own element. Examples do the same.
4. **Read [Writing an example](references/writing-examples.md) before you write the first example,** and before you
   change the steps of one that fails.
5. **Read [New style lines](references/new-style-values.md) before you write a style:** its values come from the
   library's tokens, and a check reads the lines you add.
6. **Write the documentation in the example file:** what the part is for, when to take it, and which part to take
   instead when it does not fit.
7. The part, its examples and its documentation go into one pull request.

## Step 5: Run the checks

Run the tests of the whole library after a change to a part, to the examples or to the shared styles: other parts may
contain the one you changed, and every example is drawn with those styles. Build the catalogue as well when its
settings or its packages changed: tests that draw the examples by themselves say nothing about that build.

**Read [The runner](references/runner.md) before you start these tests** or change the script that does: they belong in
one fixed container, which is looked at before anything is written. The project has no such script: use its own test
command, unless its rules forbid a browser there; then report the tests as not run. Writing the script is a task of
its own. **Before you write or change the pipeline's job** for them, read
[the library's check in the pipeline](references/pipeline-check.md).

**A part was added, renamed or left out of the count?** [Every public part has an example](references/coverage.md) says
what the project's coverage test reads and what it must fail on.

**A stored picture is new, should change, or differs for no reason you know?** Read
[Stored pictures](references/stored-pictures.md) before you renew or delete one.

When an example fails, find out first which side is wrong. The part stopped doing what the steps expect: repair the
part. The steps wait for a fixed time, or check what a browser cannot show: repair the steps. What an example
*checks* changes only where the order changes the behavior.

**Where the built catalogue is served** is the project's decision, written in its rules. One of internal parts goes
out with a development or preview site and not with the product. Its build fails when it wrote no entry page: a build
that ends well and leaves an empty folder is found by the first visitor otherwise.

## Step 6: Report

- The table of Step 3, complete: each state beside its example, and each state without one beside its reason.
- Each change of look that was meant, with the examples that show it and the pages where the part appears.
- Each exception that was added, with who said yes.
- What ran and how many examples it ran, and what did not run.

## Reviewing a change to the library

Make the table of Step 3 yourself from the part's inputs, before you open the examples; then compare. Findings are:

- a state without an example and without a reason
- steps that would pass with the behavior taken out
- a changed look, a changed default or a switched-off check that the report does not name
- a page that lays out a part on its own element
- an addition that the order does not hold
