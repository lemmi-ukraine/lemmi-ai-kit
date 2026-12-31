# Operator questions: ask last, at most three at a time, and keep the independent work running

Read this before you ask the operator anything in the middle of the work, and before you write a
hand-off that waits on an answer. It adds to the operator-interface rules in item 9 of the brief
contract in `SKILL.md` and does not repeat them.

## Before you ask

- **Start every background job that does not depend on the answer first, and ask last.** A question
  holds your turn until it is answered: one question dialog held a session's turn for about an hour
  while its three background jobs, which took about half an hour, had long finished, and the three
  questions after it took seconds (observed, 2026-11-04). With several questions waiting, ask first
  the ones whose answers free the most blocked work, at most three in one dialog.
- **While a helper you supervise is running, ask in a plain message, not the question dialog, and
  save your checkpoint first.** The dialog holds your turn, so neither the helper's completion
  notice nor a stop rule you must act on reaches you until it is answered; a plain message ends
  the turn, and the notice wakes you ([limit-recovery](limit-recovery.md)). In a consumer project
  about 45 minutes of two workflow agents' work was redone after a dialog asked while they ran came
  back rejected (observed once; whether the dialog or the end of the process lost it is unknown).
- **Ask nothing that a command can answer or that the brief already ruled.** Run the command or
  quote the ruling instead, and keep the operator's attention for what only the operator decides.
- **Bring a long queue down before any of it reaches the person.** Settle, fold into another point or turn
  down with a reason whatever the record lets you; put the rest in rounds of three, the next round straight
  after an answer. One such pass over 112 points left 2 for the person (observed once).
- **With a job scheduled in this session, put your questions into the message and end the turn.** The job
  waits until the session has nothing to do, and an open dialog keeps it busy.
- **Before you make something that costs more than minutes, name its form, its length and the number of
  versions,** and begin once the person agrees: two finished pieces were thrown away over a question that
  could have come first (observed).
- **Say how far the work is before anybody asks,** each time you end a turn while work of several steps goes
  on: steps done of the total, what runs, by when and which measured run that rests on (else "a guess"), and
  after a restart first what was lost. In one look back the person had to ask for it in 17 sessions. Asked how
  long something takes, say beside the time which part could go, while the next wave has not started yet.
- **Answer "how far along" from the plan, not from memory.** The board prints each plan's closed,
  ready and blocked tasks and `Progress: <n> of <N> plan tasks closed` with an estimate only from
  measured closing times, and no figure for a file it could not read (exit 2):
  `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit board "<tasks.md or spec folder>" --project "${KIT_PROJECT_ROOT}"`
  Paste its `Progress:` line into the reply as printed, and name the ready tasks when the
  operator asks what is next. On exit 2 give no figure: fix the lines it names (each says how)
  and run it again, or say which plan could not be read. On exit 1 the figure stands, but name
  the broken dependency it prints. A `may be stale` note means the Status fields may lag a
  newer hand-off: say so beside the figure.

## How to ask

- **Ask at most three questions a dialog, in one call, each standalone, leading with what goes wrong
  and defining in one plain sentence every id or name the operator may not know (a package, a
  project, a version).** Before the dialog, post the build list in text (each item: what it changes,
  where it lands, its status). The operator may see only the dialog, so name the items and say what
  you found instead of pointing at earlier text. Before a step that needs more than a yes, name
  every input it needs in its question, each path and choice and where a credential will be
  entered, never the credential itself, so that one reply can start it.
- **Mark the recommended option, which item 9 already puts first.** Offer two to four options, each
  with its consequence, so the operator chooses between outcomes, not between labels.
- **What follows on "I do not know" depends on what is at stake.** For money, law, a standing rule or a step
  that is hard to undo the point stays open, with who can tell and by when, and what hangs on it waits. For
  anything else go on with the option you would defend, marked as assumed, with what would settle it.
- **A question on how something looks carries a picture:** how it looks now beside each option, to be
  opened from the message, and one sentence on where to look. Asked in words, and then with only the name of a
  file, one such question was not understood either time.
- **Take the facts a question states from the record, never from a summary or a guess.** Count the open
  findings it names in the review record, by severity: a summary counts one round, and one question
  said two serious faults where the record held four, so the operator, asked again, chose a fix round
  instead. Before a question offers remedies, write the cause and the line of the record that proves
  it; with no proof, make one option a trial that would show it. Before publishing, run the case of
  each finding still open on the built tip; one that still gives a wrong result and that the operator's
  answer did not name goes back to the operator, and the publishing waits.
- **When a step only the operator can take blocks the work, hand it over alone.** One message: the file, its
  target by name, the text to paste, and what to bring back. Checks and other news wait for the next message, a
  danger excepted, and the next file for the first one's result. A step inside a long report was overlooked, and
  two files for two targets were not understood until one was sent by itself.
- **A bare "proceed" is not an answer to a question.** Handle it by the rule in section 8 of the
  [dispatch gates](dispatch-gates.md); a worker finds the same rule in its
  [worker preamble](../../agent-delegate/assets/worker-preamble.md).
- **End every question with its exact action and target (for a push the branch, the commit and the
  repository), and count only a reply given after it that names the act or picks its option.** The
  host's permission check refused a push that rested on an earlier, general "proceed".
- **Name an option with the operator's own word for what they asked.** An option named "examples"
  won a choice while the operator meant the diagrams they had asked for: when an option offers
  something different, say so in its label ("example outputs, not diagrams").
- **When the operator talks past a standing ask, rewrite it whole.** One ask stood in the "Needed
  from you" line of 7 later replies, 4 of them pointing back to an earlier message, until the operator
  said the questions were not understood. After one turn that ignores it, write the ask again with
  no "see above": what was tested, one unit, each option's consequence, and the reply to type.

## When no answer can arrive

- **Before the person leaves, ask everything that later work will wait for, sign-ins included.** Go through
  the steps ahead one by one: a single sign-in that nobody had asked for held up every merge of a night
  (observed once).
- **A session that cannot ask writes the question under "Blocked on" in its hand-off, with the
  default it takes.** It stops the work that depends on the answer and lets the independent work go
  on.
- **Record in your checkpoint which default you took for an absent operator.** Section 8 of the
  dispatch gates says to take exactly the default you offered; the record lets the next reader see
  that a default, not an answer, decided it.

## After the answer

- **Write the question and the answer, word for word, into your checkpoint at once, before you act
  on it.** A compaction leaves a summary, not the words: one session, cut right after a dialog's
  answer, searched its raw transcript three times for them (observed once). Keep beside it what each option
  said, the declined ones too, and copy all of it from the record: a summary writes quotes anew.
- **Hold a rule or a decision that you make from an answer against its words:** who it speaks of, whether it
  says must or may, and each "not". In one round five of six such sentences had shifted, and each still named
  the answer as its source (observed once). Take a shift back to the person.
- **An answer that says it did something ("done", "merged", "rotated") is a claim.** Re-read the
  state by command before you rely on it. An approval covers only the facts the operator was shown:
  before an irreversible step, re-read them, and if one has changed, ask a new question that shows
  the changed facts.
- **Look in a free-text answer for a ruling wider than the question.** Where it stops or defers work,
  hold every item it could cover and confirm the reading in your next message; never read a permission
  wider than what was shown. Asked about 16 skills, an operator ruled a whole repository out, which
  deferred five planned layers. When the answer is itself a question, answer it in plain words and ask
  yours again: a question decides nothing.
- **When a short follow-up fits more than one answer just given and the readings lead to different
  edits, ask once with each reading as an option,** and change nothing before the reply. One
  reply, that something must never be published, meant a token, not the text approved minutes before.
  Only where a minute undoes the edit, take the likelier reading and open your reply with it and with how
  to change it; that never covers a deletion, a merge or anything that leaves the machine.
