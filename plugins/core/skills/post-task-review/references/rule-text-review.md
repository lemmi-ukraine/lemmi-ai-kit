# How to read rule text before it ships

Open this when a change adds or rewords text that a person or an agent will act on: a rule, a step, a
checklist line, an exit check, a tool's guide, a printed message. Tests and gates stay green whatever such
text makes its reader do. So the author carries the cases below through the text before the review, and
the review's reader gets them in the brief ([effort-weights.md](effort-weights.md), section 2) and
takes them before it opens the diff, so they need no further agent. An agent that built its own change
has no such reader: the fresh reader of its fix round takes them, and with none its own pass
stands alone, and the report says so.

## Cases for the reader

- **Named cases, and no plan.** Give the text to a reader who has seen neither the plan nor the diff, and
  ask what it tells them to do in the plain case, in the neighbouring case the line does not name, the
  second time the same thing happens, and for the file the line itself lives in. For a tool's guide, ask
  it at each stage of the tool's life: not started, running, ended, replaced, after a pause, two of them
  sharing something. The reader acts each case out and writes down every guess; a case with two possible
  answers is a finding, and so is one clear answer that is not the intended one. So is a figure beside a
  rule with no factor, no unit or no place to write the result, unless the text says that the rule leaves
  it out. Two such reads of five approved rule lines led to five wording fixes that two plan reviews had
  not asked for. A fix round's table says for each finding whether it was fired at a planted case or only
  read.
- **The way to the rule, not only the rule.** For a rule kept in a reference, plan two reads: one with
  the reference in hand, and one with only `SKILL.md` and a user's question, the reader noting which step
  opens which file. The first kind passed a rule that no step led to. One reader can do both when the read
  with only `SKILL.md` comes first.
- **Who does it.** In a protocol an agent follows, a sentence with no actor is the agent's own next step:
  "Start the run again in the auto mode", meant for the person, showed a refused agent the way past the
  refusal. Write "the person, never you" in that sentence, and act the line out as the agent it stops.
- **Every path to the outward command.** When an approval step changes, list each path that reaches the
  push, the post or the publishing, and walk it from the state the step before it leaves, a new session
  with nothing to approve included. Three rounds each closed a hole on one path, and the next reader
  found the same hole on another.

## Limits and exceptions

- **Obey the letter twice before you approve a wording:** once with the failure that prompted it, once with
  the smallest input outside its case. When the failure still passes, name the thing itself: "a count
  printed by a command run there" let the same wrong count through, so the rule had to say what the command
  counts. Try an exception on what the rule exists to catch, not only on the false alarms that asked for
  it. A limit that stands only in the ruling or the plan does not ship, so move it into the sentence. One
  that lists allowed differences also states the property that must still hold, such as that the quote says
  the same.
- **Every "ask" has an answer for a run with nobody to ask,** and the fallback repeats, word for word,
  every condition that allows the act: one line allowed a branch the user "asks for", then asked again
  because none "was agreed".
- **An exit check names its own step's evidence and keeps its escape inside one clause.** Ask for the line
  that carries the step's label ("a `phase 7:` line"), never for a count of lines: an extra run one step
  earlier met "a second `read:` line", so the run that mattered could be skipped. "A is settled and B is
  recorded, or the plan says not measured" waives A as well; write "A is settled, and B is recorded or the
  plan says not measured". Run a rewritten exit check, old wording and new, on a few cases whose outcomes
  the rule itself gives, then drop each part of the new wording in turn: each time a different case must
  come out wrong.
- **A rule that allows its listed items one at a time** is tried on a pair where one item needs the other
  and on an item that is already running, and says which of the two counts: one such rule never let a
  test suite start, because the containers the suite needs were on its own list.
- **A rule that sorts commands, such as those an agent may run unasked,** starts from what the project
  says a command is for, never from what it does to the machine. "Installs, rewrites files or serves",
  read strictly, allowed nothing (`uv run` syncs the environment, a linter writes a cache) and, read
  loosely, anything (`make check` does not say what it starts). Then list the effects that forbid a run
  and those that do not count, and try the rule on a wrapper (`make check`), a runner (`uv run`) and a
  section with no labels. Step 6 of [review-checklist.md](review-checklist.md) is a rule written so.
- **A rule by which sessions claim a task in a shared file** is walked through a lost race, its winner's
  next check, a loser that waits and a second takeover, not only the first claim: as first written, one
  such rule let a loser's line lock the task for good, or stop the winner.
- **A rule that offers a choice says "either way" for what always holds, never "else".** Before one rule is
  restated in several files, write down what holds on both sides of the choice, and have one reader compare
  every restated place, across the files, for a project on each side. "One worktree each, else a declared
  file set" stood in 5 of 14 rewritten places and dropped the separate file set for those who chose
  worktrees, who would have met it as a merge conflict; each sentence was right alone.
- **An exception is carried through every other rule that uses its noun,** and every restatement of the
  rule in the file is qualified; when one round adds two exceptions, walk one item through each
  combination. Word it by the act ("no lane to wait for"), never as a new definition: "not a lane" also
  took those containers out of the rule for what to stop. Ask the reader too for every behaviour the
  changed text now has that no approved criterion states.
- **A review rule, or a row under "do not flag", is read one sentence at a time** (the known false positives
  of a review skill, a project's `.ai/review-rules.md`, an allow-list). When you put one project's exemption
  into general words, give every such row the clause that keeps a real defect reportable ("a defect the
  change introduces there is still a finding"), and read the row together with the instruction above its
  table, not only its reason: "type errors outside the checker's paths", so reworded, exempted every
  uncovered path of every repository, a defect the change itself adds there included. A rule that asks for a
  finding names what goes wrong and its exemption in one sentence, and every sentence of evidence counts
  only under that same condition: "a sibling method that takes the owner id proves the omission", read
  alone, flagged code that checks the owner in the route. Probe it with a safe change whose flagged part
  equals the unsafe one's.
- **The lines around a change.** When a rule or a step comes to cover more, search its file and those that
  cite it for older lines that still let a step go on or ask for less ("or write", "not measured"), and
  read its checklist alone, for a project where the new part already fails for an old reason, looking for
  a line that now demands more: a new rule to stop left a line, 320 lines above it, that still said to
  write "not measured" and go on. The exception goes to that older line too, where the reader stands.
  After an insert, read the sentence that follows it. One that opens with "otherwise", "then", "in that
  case" or "it" now points at the insert, so write its condition out ("When the check fails, ...").
  Read the line with the heading above it too: below a list of bans, a sentence that says what to do
  reads as one more ban, and the rules file that the kit writes into projects once had such sentences there.

## Printed messages and lists

- **Do what each message says, to the end,** on the most ordinary bad input and from the likeliest wrong
  place (a feature branch, say), in a made-up repository and never the real one, and read the figure or
  the state that comes out: one repair message, followed as written, put a second score of 4 of 4 beside
  the headline's 4 of 6, with exit 0 and green tests. Keep each walk as a test that asserts the promised
  state. When you reword a remedy, search for its old words as [Searching for the old wording](#searching-for-the-old-wording) says. A list
  that leaves an item out by design names that item in the sentence that says what to do with the list.
  An input that counts only when it is written before an event is named in the step that runs before that
  event, because its absence prints nothing; the report also gets a line that says there was none. The
  repair message of a failed score or gate never says "write what is missing", which invites an invented
  value: it names the rule's section, or a step that cannot raise the score (take the row out).
  Where the reader is told to copy a printed path back in (an exclude list), the tool reads its own escapes
  back, and a test copies one such path.
- **A destructive step carries its whole condition in its own sentence.** "Delete a copy", with the
  condition one sentence earlier, would have removed a project's only copy. No test holds this: give the
  printed text alone to a reader, with cases where deleting is wrong. When the advice comes to reach
  something new (a link's target, a folder another host reads), ask its condition again for that.
- **A refusal's cause says what the evidence shows** ("records", "names", "readable"), not what happened,
  and is checked against every mix of the kinds the code tells apart: "holds only sessions started
  elsewhere" was false beside an unreadable file, while tests with one kind each stayed green. Test for
  the most specific fault first, so that the message names the fault and not the place where it shows,
  and let a run that stops early print what it had found. Print advice only for the cause it can help
  with. A scan counts the files it skipped on its summary line, and exits non-zero when it skipped a path
  named on the command line.

## Sentences that cite or sum up a rule

- **Relay every condition of a rule or none** ("the limits in X apply"). Open the cited passage, find the
  promised term in it, and compare condition by condition (a term its owner has not written yet stays an
  open item, with this search as its check); carry the input an exclusion was written for through each
  summary, not the main case. Read titles and commit subjects the same way, because each is read alone. A
  check that the link resolves passes a rule relayed by half, and a reader who trusts the sentence does
  not open the link. Point to a section by its number or its name, never by a line number alone, and when
  a fix adds a pointer to one item of a list, look at each item beside it.
- **A rule that must stand in two files names the other file in each copy,** in the same commit: "change
  both together" guards only an edit that starts at the copy that says it. Where the words must match,
  compare the two in a test. Run a shared format's fixtures against the sibling's checker before the two
  are integrated.
- **A figure that several files need stands in one table; every other place names that table and gives no
  number.** A fix in one file does not reach a paraphrase in another: agent counts stated in four places had
  drifted into three answers. Check a comment pasted into several files in each of them (`grep -c`), not
  only in the first, and a table moved out of a file with `cmp`: its lines that start with `|`, taken from
  `git show <base>:<path>`, against the same lines of the new file. When a unit rewrites a rule that
  scripts cite, check each of those scripts in the same round: they copied the text and do not follow it.
  Across the units of a batch, search for the old wording as [Searching for the old wording](#searching-for-the-old-wording) says.

## Searching for the old wording

Other pages add their own triggers, places, keys and actors to this search where their reader stands,
and point here for the rest. With no actor named, the author of the change runs it, and a reader of the
change checks the commands and counts it wrote, after reading the diff.

- **When.** A change rewords, corrects, renames or removes text that people or agents read or act on:
  a rule, a step, a remedy, a printed line or message, what a command or a page promises, a claim, a
  name. Search in the same change, never after it: a line that became false without being changed is
  in no diff.
- **Where.** The whole tree, never only the diff: every text file, untracked ones included, the
  ignored folders that hold specs, plans and briefs (`git grep` does not read them), and above all the
  files the change did not edit that cite the changed place (skills, references, READMEs, rule files,
  docs, tests, specs, plans and prompts). In a batch, search every unit, not only your own: a reader of
  one unit does not see an old wording left in another, and two changed rules outlived two fix rounds
  in a sibling's text.
- **What.** The old text, not the new one: the stale copy is what you hunt. Search its wording family
  (its key words and their paraphrases), case-insensitively and with whitespace collapsed across
  lines, and fire the search first at the text before the change, where the old wording is known to
  stand, and at an occurrence a line wrap splits (wrap a copy in a scratch file where none does),
  because a line-based search cannot see such a phrase ([fixture-design.md](fixture-design.md), section 15).
  Search too for each name and id that a text can use in place of the words (a row, a file, a pair of
  branches, a command, a renamed symbol): a text that names the thing by id holds none of the old
  words. Search a claim that fell by its figures too, and a name that code puts together (`"key_" + kind`) in
  the code that builds it. In a shared checkout, run the whole search on one fixed commit.
- **Then.** Fix each hit in the same change, or name it as left out and why, and write each command
  beside its count. Replace a changed value everywhere before a sentence names the old one, else that
  sentence is a hit for ever. Search once more after the fix, and read the correction itself: a list of
  places is only a start, and a correction can carry the old claim in new words. Try a new ban on the page
  that states it first.
- **One place for each rule.** State a rule once and point to it from the others. Where a copy has to stay
  (another repository wants its own wording), search all copies for the changed clause's topic before the
  round ends, and give the reader of the fix the list of them: a fix changes only the copies its finding
  names (observed once: a rule written out in five places differed again for each of three readers in a row).

## Values that can be none or not measured

List the states a file can be in (values, an explicit none, neither, corrected later), and walk every
sentence that writes the value or acts on it through each, again after every rewording: in one text three
such sentences were wrong while the rule itself was right. Tie a repair to what the person did ("if you
took out the last one"), never to what the file lacks, because a file nobody looked in lacks it too.
Where a rule drops an item because its quote or its link does not check out, say what happens to an item
that has none, and carry that item as far as the line that reports it. For a rule that knows its own
files by a mark it starts writing now, say what its first run does with the files from before the mark:
which it reports, which it passes in silence, and the one step that settles each.

A mark is copied with its file. Where a script may overwrite or delete by one, it compares the mark with the
file's own place, and the rule is run on five planted steps before it is approved: copy the file, move it,
rename it with its subject, replace the name everywhere in it, remove the subject. A script written from a
wording that two plan reviews had passed deleted a skill that a person had started from a copied pointer,
printed nothing about it and exited 0; with the mark tied to its folder, a pointer moved with its renamed
skill then read as somebody else's file and stopped the script. No comparison sees a copy whose mark was
renamed too, so the text says what a person does to keep a marked file. (A list of the written paths has no
such hole: a copy is not on it.)

When a rule changes how something is recorded (a list to a mark, a name to a hash, a folder to a file), read
again every sentence that the old record covered, and name the kinds of file the new one cannot reach: the
scripts, JSON and binaries of a copied folder cannot hold a comment mark and would have gone stale for good.
The way out there was to let one marked file own its folder, and to say that the script deletes in that
folder what the source no longer has.
