---
name: change-walk
description: >
  Walk through a visible change in the running app before its merge. Somebody who did not build it
  goes through its list of screens row by row, on a build proved to be of that commit and on
  invented data; a second reader judges the pictures; the record says who looked, at which commit,
  and what nobody saw. Not for planning tests (test-planner), for a part of a shared library
  (component-stories), or for deciding a release (release-readiness).
when_to_use: >
  "walk through the change before we merge", "somebody should look at the new page in the browser",
  "check the fix on the screen", "does it really look right in the app?"; or a change that users
  will see is about to be merged, was fixed after a walk, or is about to be released, and no record
  of a walk names its commit. Never on a request to write or run tests, to build a screen, to say
  whether a release may go out, or to look at a production site.
argument-hint: "[the branch, pull request or commit, and where its list of screens stands]"
metadata:
  type: task
---

# Change Walk: somebody else looks at the change before the merge

A test answers the question that its author thought of. A walk has a person or an agent who did not build the change
use it, and look. It finds other faults than tests do, and it misses some too: it stands beside the tests and the
review and replaces neither.

Needs the Core plugin. `KIT_CORE_PLUGIN_ROOT` is its installed folder: in Claude Code the `installPath` of the enabled
`lemmi-ai-kit-core@lemmi` in `claude plugin list --json`, from the entry without `projectPath`, else from this project's; in
Codex the path of the `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end.
The pages named here as "in the `post-task-review` skill" lie in `${KIT_CORE_PLUGIN_ROOT}/skills/post-task-review/`.

| Word | Here it means |
|---|---|
| **row** | one line of the change's list of screens: an action, what appears after it, what may no longer be there |
| **walker** | who opens the app and goes through the rows. Did not build the change |
| **reader** | who judges the pictures afterwards. Neither built the change nor walked it |
| **project page** | `.ai/screen-walk.md`: how this project builds and starts a commit, and where a browser may run |
| **record** | the written result, posted where the merge is decided |

## Where a walk may go

These five hold on every page of this skill, for a small fix and under time pressure too. Where one cannot be kept,
the walk ends as **not run**, with the reason: a walk that did not happen is a smaller loss than one that touched a
real person's account.

1. **Never a production server.** Not to look, not only to read, not for one call. The app under the walk talks to
   invented answers, or to a test server that the project page names.
2. **Never a real person's data.** Every name, address, text and record is made up, also on a test server, and so is
   the account that signs in there. A made-up mail address ends in `example.com`: any other may be somebody's. A copy
   of production data is production data.
3. **Never a browser that somebody is signed in with.** The browser starts with an empty profile, in a container
   unless the project page names another place. A tool that attaches to a person's own browser acts in every account
   that is open there, so no walk uses it, whatever the project allows for other work.
4. **Every address that nobody named is refused,** not only left unused: counters, error reports and payment pages
   of a real service are called by the app itself, without a click.
5. **A control that deletes, sends or pays is pressed only on invented answers,** or on a record that this walk made
   on the named test server. Such a server can send real mails and take real money: unless the project page says
   where both end, nothing that sends or pays is pressed on it.

**Read [Servers and data](references/stand-in.md) before the app is started for a walk:** how production is locked
out and how that is shown, the one file of invented answers, the switches, and what a camera, a live connection or a
payment needs.

## When this skill activates

- Before each merge of a change that alters what users see or can do on a screen, a changed text included.
- After each fix to such a change, for the rows that the fix can reach (Step 8).
- Before a release, for everything visible that goes out and has no record.

Do NOT activate for a change that no screen shows: say in one line where you searched for a visible effect. Writing
the tests is `test-planner`'s work; a state of a shared part is looked at in its catalogue; whether a version goes
out is `release-readiness`'s question, which can cite a record of this skill.

**A small fix, one to three rows,** needs this page, Servers and data, The pictures, and from Free probes the moves on
the control or message that changed; the other probes stand under "Left out". The rest falls away by itself: the page on
the script without a script, the traps while every result can be explained, the second window size when the look is as
before, the switches that the changed code does not look at. What stays: the five rules, the proof of the build, the build
before the fix, the reader and the record.

**You built the change yourself?** Then you prepare Steps 1 to 3 and hand the walk to a fresh agent or to a person.
Give the walker the rows, the build and this skill's path, and leave out how you made it and that you think it works.
What your report says about the screen goes in as claims to check. The walker reads the commit from the running app
once more, and does not take your word for it. Nobody else can be had: walk it yourself, and the
record says `walked by its author only`, which does not count as a walk by somebody else.

## Step 1: Read the project page

`.ai/screen-walk.md` says what differs from project to project. No such page: draft it from the project's own build
files, scripts and rules, mark what you did not find, and show it to the person before you write it. A line that is
missing is asked for, never guessed. A line `Browser for agents:` in the project's `AGENTS.md` answers the one on the
browser, unless it names the person's own: that one is no place for a walk.

```markdown
# Screen walk

- **Build one commit:** `<command>`. The build names its commit in: <page, file or label>
- **Start and stop it:** `<command>`, then <local address>; stop with `<command>`
- **Browser:** <container image or command>, empty profile
- **How the rows are walked:** <path of the project's script>, or by hand with <tool>
- **Window sizes:** <width x height for every row>; <a second size for rows whose look changed>
- **Switches:** <each one that hides or shows something>; production's values are read from <place in the project's settings, never the live site>, by name
- **Servers the walk may reach:** <invented answers: path>; <test server: address, data invented by whom, where its mails and payments end>
- **Refused:** everything else. Production is: <host names, so that a walk recognises them>
- **Traps of this app:** <what looked like a fault and was none; what looked fine and was not>
```

## Step 2: Settle the rows

Take the list of screens that was agreed before the code, word for word. There is none: write the rows now, from the
request and the ticket, **before you open the app**. Rows written from the finished screen repeat its faults. The
record says that they came after the code. How a row is written, and the questions that find the forgotten ones, are in
`references/screen-list.md` in the `post-task-review` skill. What its list names under "Stays odd" was accepted and is
no new finding; what it names under "On no screen" is not walked.

Then add what the list may not know. Read the diff and write one line for each thing that can differ when the page
opens:

- a part of the server's answer that can be absent or blank
- a value that the browser remembers from an earlier visit
- a switch, on and off
- each way into the screen: a link, a button elsewhere, the address typed in, an old bookmark
- another window or message that can be due at the same moment

A line that no row covers becomes a row, marked `added`. Every claim that the change's author makes about the screen
becomes one too ("the message goes away by itself").

An agreed row is not changed to fit what you see. A row that turns out wrong is a finding, and whoever approved the
list decides.

## Step 3: Prove the build

Build the commit that will be merged, from a clean checkout of it and not from a folder with open changes. Before the
first row, read from the **running app** which commit it was built from. A build that cannot say so has to show a
text that this commit holds and the one before it does not.

A tag, a file name or "I have just built it" is no proof. Without proof the walk is **not run**: a careful look at
yesterday's build says nothing about today's.

**The rows are walked by the project's script, or it is about to get one?** Read
[What the script has to do](references/runner-contract.md) before you write, change or trust it. It has the three
planted cases that a new script must catch, and what a green run does not show.

## Step 4: Walk row by row

In the order of the list, for each row:

1. Do what the row says, as a user would: click, type, wait. No call to the program's inside.
2. Check what must be there. Then check what must be gone; asked the other way round, an empty page passes.
3. Let the page come to rest, and count the windows and messages on it. Whatever opened without a row that asks for
   it goes down as a finding.
4. Take a picture, above all of a row that failed: nobody can check the finding without it. Read
   [The pictures](references/pictures.md) before the first one: where they lie, their names, and what is never sent.
5. Write the outcome at once, before the next row:

| Outcome | When |
|---|---|
| `holds` | everything the row names was seen, and nothing else is wrong on that screen |
| `fault` | something differs, or the row holds and the screen is wrong all the same |
| `needs a person` | nobody in this walk can judge it, such as how a screen reader sounds. Name the one person who can |
| `not walked` | the row could not be brought about, or was left out. Say why |

**At the end of each path stay some ten seconds (a starting value) and look a second time.** What arrives late,
closes by itself or opens over the page is not there at the first look.

**Look past the rows.** On each screen ask what somebody would do next, and do it. Read each sentence and ask
whether it is true right now, for this user. In one project the walks of four repairs found five faults this way,
after tests and a reviewer had passed them; an earlier walk there, of one large change, found two faults of seven. After
the rows of the first changed screen read [Free probes](references/probes.md), and try them there and on every other
changed screen.

An error in the browser's console is a finding even when the page looks right. One that only says that the lock
refused an address is none: it is listed with that address. A row that changes with a switch is walked once more with
the switch turned over.

**A row fails or holds and you cannot say why?** Read [Traps](references/traps.md) before you call it a fault of the
app, and the traps on the project page.

## Step 5: For a fix, the same rows on two builds

A check that passes with the fix proves something only when it fails without it. So take the older build, without
the fix, through the rows as well. Which build may serve as the older one, and the commands that show it, are in
section 7 of `references/artifact-levels.md` in the `test-planner` skill. It is started behind the same locks and shows
them for itself: it may have been built for production, or read a setting by another name.

| Row | Build before the fix | Build with the fix |
|---|---|---|
| shows the fault | must fail | must pass |
| was right before and should stay so ("as today") | must pass | must pass |

- **A row of the first kind that passes on the old build** does not test the fix. Say so, and find a check that fails.
- **Read why each row failed there.** It has to be the fault itself. A gap in the invented answers, or an earlier row
  that failed first, looks just as red.
- **Only the look changed:** no script tells the two apart. The reader compares both pictures, and the record says
  that this comparison was the check.
- **The fault cannot be brought about:** follow the path through the code from the action to the wrong state, name
  the lines, and record the row as `not walked`, with that path.
- **Both builds stop at the same place:** look at your switches and your invented data before you look at the app.

## Step 6: Have the pictures read

The reader gets the rows, the pictures and, where one exists, the design; not the outcomes. The reader opens every
picture and says three things of each, in this order: what is drawn where and which areas are blank, whether the row
holds, what else is wrong. Section 3 of [The pictures](references/pictures.md) has the full order; name it in the
reader's brief by its path. Asked only whether the rows hold, two readers in one project passed a window whose half
was empty.

**Plant one false claim** among the rows, something that the pictures plainly refute, and note it before you send
them. A reader who lets it pass has not looked: discard that report and take another reader. Take the planted claim
out of the record afterwards.

Where the reader finds a fault, or disagrees with your outcome, look at that picture yourself.

## Step 7: Write the record, where the merge is decided

```markdown
**Walked** <n> of <m> rows at `<commit>` on <date> by <who; built none of it>. Pictures read by <who>.
Fix: the same rows at `<commit before>`. Added: <rows>. Left out: <rows, each with why>.
Invented: <answers, sign-in, data>. Switches: <names and values>. Kept away: <what the set-up hides>.

| Row | Outcome | What the picture shows |
|---|---|---|
| 03 | fault | After the second press two bookings stand in the list |
| 04 | needs a person: <name> listens to it with a screen reader | The message is drawn |
```

- **It goes to the place where the merge is decided:** a comment on the pull request, or the tracker. A record that
  stays on the walker's computer counts as none for everybody who decides elsewhere. Posting is the person's to allow;
  until then it stands whole in your report. The pictures stay off the code host.
- **A fault that lets strangers in is not described where others can read it,** neither in the record nor on the list of
  open faults: its row says that there is one, and who was told.
- **Each fault goes on the change's list of open faults,** `references/open-faults.md` in the `post-task-review`
  skill, also one that you think is old or small.
- **So does each row that nobody walked:** its fault is `nobody has looked at: <the row>`, and right would be that
  somebody walks it. The record names it too.
  `needs a person` goes to one person by name.
- **The builder's claims:** each one confirmed, refuted or not looked at.
- **Say "not run" when it was not run.** One sentence with the reason, in the same place. Silence reads as a pass.

**However the walk ended, also when it broke off or was not run,** stop the app, the invented answers and the browser.
Then list the containers by the names that you gave them, the stopped ones too, and put the empty list in your report: a
command that removes a container can report success for one that never existed. What ran without a container is gone when
its address no longer answers. What the walk made on a test server it deletes, or the record names it.

## Step 8: After a fix, or after the base moved

Prove the new build as in Step 3. Walk again only the rows that the new commits can change, and say in the record
which those are and why the others stand; they keep the commit at which they were seen. When you cannot say what the
new commits reach, walk all rows.

## When a project makes the walk a condition of its merges

The report says what was found, and the person decides about the merge. A project that wants the walk to hold a merge
writes one line below `### Project rules` in its `AGENTS.md`, with its reason on the next line:

`Screen walk: hold; waived by <role>`

Then a visible change is merged only with a record that names the commit to be merged, or names an earlier one and
says why its rows still stand. `not run`, `walked by its author only`, "unknown" and no record at all count as no, and
so does every row with another outcome than `holds`, until it is settled. Only the named role waives it, after being
told in plain words that the walk is missing and which rows nobody saw; a general yes to the merge is no waiver. The
record keeps the waiver with name and date.

No program of the kit reads this line. Whoever prepares the merge does. Without the line nothing is held.
