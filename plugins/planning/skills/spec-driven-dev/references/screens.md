# Building a screen from a drawing

For a request that comes with a drawing: a wireframe, a mock-up, a page of a design file, a photo of a whiteboard. Every test can pass on a page
that looks unlike its drawing. So the parts are matched before any file is planned, and the finished page is laid beside the drawing.
This page holds what a drawing adds. The states of each screen and the ways to it come from the list of the change's screens
(`references/screen-list.md` in the `post-task-review` skill).

Two words: the **library** is the project's own collection of screen parts, such as buttons, fields and dialogs. The **catalogue** is where people
look these parts up, with an example of each state (Storybook, for one, calls an example a story). A library without a catalogue is read in its
code, and an addition to it is done when it stands there as its other parts do.

## 1. Open it

Open every page of the drawing and look at it. One that you cannot open (no access, a format you cannot read, a link that asks for a login) is
reported as unread, by its name, at the top of what you show the person. Its content is not guessed from its title or from the text around it.
Say which version you read, by its date or its file.

## 2. One row for each part

The table "Elements of the Screen" of the spec is the list of the drawing's parts. Go down the drawing from top to bottom and give each part its row;
then count the parts in the drawing once more, and write above the table: `Drawing: <file, version>, <n> parts, each with its row`. For a drawing
three things are added:

- **In the first column,** the name that the drawing gives the part, so that somebody else finds it there.
- **In "How",** each value that the drawing sets otherwise than the library does (section 5), with both values.
- **In "How" too, the person's answer,** with its date, once there is one. The line "New for the library" above the table then says the same,
  because whoever builds the addition reads the decision there.

A part of the drawing that will not be built keeps its row, with "not built" under "Built from", why, and who said so. A part made of
others, such as a card that holds a button and a badge, is a row, and so is each control in it.

A small task has no table. It writes the same facts under its list of screens, a line for each part.

**A project without a library** writes the line of the form, `No library of screen parts: searched <where>.`, and below it the count and the
drawing's parts by name, a line each. Sections 3 to 5 fall away.

## 3. Does a part of the library fit?

Decide it with the catalogue open, one piece at a time, never by the name and never by the first look:

1. Write down the pieces that the drawing shows for this element: each text, symbol and line, their order, and the form in each state.
2. Open the nearest part in the catalogue and go through its examples and its inputs. A state that has no example there may still exist: read the
   part's code before you call it missing, and say that the catalogue lacks it.
3. Write beside each piece: which input shows it, or "lacks it".

| What you find | It is |
|---|---|
| the inputs show every piece, in the form that is drawn | a part of the library |
| the same, only a size, a color or a distance differs | a part of the library too, and a question of values (section 5) |
| one piece is lacking, or it has another form | an addition to the library, however close the rest looks |
| it only arranges other parts on this page | page layout |

**The page never repairs a part from outside.** A style on the page that reaches into a part, hides a piece of it or adds one is an addition to
the library that nobody was asked about.

## 4. What the library lacks is proposed first

Each addition goes to the person with the plan, before a style for it is written. A proposal names:

- the nearest part, what it has and what it lacks, piece by piece;
- the inputs that the addition needs, each with its values;
- the examples that will show it in the catalogue, one for each state;
- which other screens place the part, when an existing one is to change: they change with it;
- the three ways, with the one you recommend: a new part, a change to the nearest one, or a style on this page only.

| The answer | What follows |
|---|---|
| a new part, or a change | a task of its own, before the screen that uses it, done when its examples stand in the catalogue. `lemmi-ai-kit-qa:component-stories` builds it from this row; without the QA pack, build it the way the library's other parts are built, examples included |
| only on this page | a style in the page, made of the library's own values; the answer stands in the row, so that nobody proposes it again |
| none yet | the row stays open, and no file for this element is written; the other rows can go on |

A gap that shows only while you build is the same case: stop at this element, propose it, and add its row.

## 5. Whose value wins

A drawing and a library often name different numbers for the same thing. The project writes down once, in its rules file, whose value wins. Until it
has, show this order with the plan, and offer to write it there:

1. what the person has decided for this screen;
2. the library's value for the same role;
3. the drawing's value.

"The same role" is what the value is for, not a number that happens to be equal: the color of a warning is no match for a heading of that color.
**Both values stay in the row** where they differ, also when the order has settled it. A value for which the library has no role is a question to the
person, asked with the plan, once for each kind (all the shadows together) and not for each place. A value that wins over the library's and that
no input of the part can take is an addition to the library (section 4).

## 6. What the drawing leaves out

A drawing shows a page on its best day. Put the questions of the list of screens to each part, and three more: the text in its longest form, the
narrowest and the widest window that the project supports, and what is marked when somebody moves by keyboard.

What changes the plan is asked, within the two questions of Step 1.6, or beside the plan lines of a small task. Everything else gets
the library's usual form and the word "assumed" in its row, so that the person can correct it when they read the table.

## 7. The finished page beside the drawing

**Look at the running page with the browser that the project names,** in the place that it names: the line `Browser for agents:` in the project's
rules file. No such line: ask which tool and where, before you start one. A rule that keeps browsers in containers also rules out one that a
tool server starts beside the session. The browser starts with a fresh profile that holds no stored login, and opens only a local or
development build. A tool that attaches to the person's own browser acts in every account they are signed in to there: say so, and use it
only on their yes for this session.

Compare before you report the screen as done, with invented data and no real person's:

- the page at the width of the drawing, and at each width for which there is a drawing;
- one pair for each row of the list of screens that this change made or altered; a state without a drawing stands beside the part's example in the
  catalogue;
- every part of the table, or of the lines in its place, one after the other:

| Part | In the drawing | On the page | Result |
|---|---|---|---|
| <name> | <what is drawn, sizes in one unit> | <the same, measured on the page> | same, different or missing |

Measure on the running page, and turn both sides into one unit before you compare: a drawing made at double size makes every number wrong. Judge
the look by the picture and never by the code: a style that is written can still have no effect. "Different" is right only where the row
of the table says so; every other "different" or "missing" is repaired, or goes to the person.

## 8. Somebody else looks

The builder knows what should be there and sees it. So a reader who took no part in the build gets the drawing, the pictures of the page, the table
with the agreed answers and the comparison of section 7. They judge, in this order: the layout, the first impression, the form of each
part, whether parts of the library were used as planned, the values.

Change one line of the comparison in the copy you hand over, so that it is false, and note for yourself which. A reader who does not report it
has not compared, and their "all the same" does not count: start another. Strike that line from the report before anybody repairs something.

## 9. What the project has to say

This page asks for no particular tool. The project's rules file says where the catalogue is, whose value wins, how a picture of a page is made, and which
browser agents steer and where it may run. An answer that is not there is asked for once and written there.

No way to make a picture, or no browser allowed here: sections 7 and 8 are reported as **not run**, with the reason and what would settle it.
Never as passed, and never replaced by reading the code.
