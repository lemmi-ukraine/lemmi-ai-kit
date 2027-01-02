# How to read a product's prompt

For one reader, when a change touches text that a product sends to a model or the code around that call
(section 3), or a plan, a spec or a review holds the draft of such text. The sweep (step 7c-extra of
[full-review.md](full-review.md)) finds what a change left behind; this page asks whether the prompt works. For text
that agents follow, such as skills and rules files, open [rule-text-review.md](rule-text-review.md) instead.

You change no prompt. You hand over findings, and a person decides each one.

## 1. Before the first line

- **Did a complaint start this? Sort it first.** Take one case of it, with what went into the model and what
  came out. The input was already wrong, or the answer was right and got lost afterwards: the system. The answer
  was right and shown badly: the screen. Only what is left is the prompt's, and a prompt edited for a fault of
  the code gains a fault of its own. With no such case to look at, write "not sorted" and why.
- **Note in a few lines what you are reading.** What the product uses the model for, and who reads the answer.
  For each prompt: its parts and the order in which they are joined, the code that fills each variable, the
  model and its settings, the code that reads the answer, and the other prompts that share a part with it. What
  neither the code nor the documents say is a question to the prompt's owner, never a guess.

## 2. Read it as the model receives it

Build the text through the product's own code, as check 7 of
[the checklist](review-checklist.md#7c-extra-checks-of-a-products-prompt) says. Where that cannot run, join the parts by
hand in the order of the code; the report names it. A part that several prompts share is read once alone,
and again inside each prompt that takes it. Then read the whole text twice.

**First reading, the form.** Answer each row in writing, also with "none".

| Ask | A fault, when |
|---|---|
| Can the model follow it from top to bottom? | two steps ask for opposite things, or a later passage takes back a governing rule without naming it |
| Is the answer's form defined, with its empty cases? | nothing says what to return when there is nothing to report, or the code that reads the answer accepts another form |
| Do the variables match the fields that fill them, in both directions? | a variable has no field, a field is used nowhere, a missing optional value leaves a hole in a sentence, or a list is read as one value |
| Would two runs read each instruction alike? | it rests on something the model cannot see or weigh: "when it fits", the time, another conversation. The guide for skill authors has the rule: "Let each condition rest on something the agent can see", Step 3 of `skill-creator` (Skill Authoring pack) |
| What would the answer lose without this passage? | nothing that you can name. A governing rule said again at the end is no such passage, as long as both places say the same |
| What happens on missing, cut or hostile input? | the prompt is silent on it, or a user's text stands among the instructions with no mark around it |
| Does the model get something that the answer's reader must not see? | an internal note, another person's data or a cost goes in, and nothing says that it stays out of the answer |
| Do the sibling prompts agree? | the same thing has another name, field or scale in a prompt whose answers the same code or person reads |
| What does the provider's page say of this model today? | the prompt or a setting goes against it. Open the page (`ai-docs-lookup`): memory is no source |

**Second reading, the subject.** Name the prompt's job first: it judges, teaches, writes, analyses, sums up or
plays a part. The job says what weighs most, the scale for a judge, the method for a teacher.

- **Terms and methods.** Is each method that the prompt names given whole, with its real parts, and used where it
  belongs? Hold it against a source outside the project and name that source: the project's own pages can carry
  the same mistake.
- **Odd cases of the subject.** Does the prompt say what to do with them, and does nobody get a worse answer for
  something that is not the matter?
- **Facts and limits that the model needs.** Do they stand in the prompt, or are they left to its memory?
- **A scale.** Does each level name something that can be seen in the item?

Where you do not know the subject, say so, and name what somebody who does has to look at.

**Then the checks that search and count,** which no reading replaces: open
[the checklist](review-checklist.md#7c-extra-checks-4-and-5) and go through checks 4 to 10 one by one. When the change
took a behaviour out, put one in or changed one, go through the sweep too, step 7c-extra of [full-review.md](full-review.md).

## 3. The code around the call

**Open this part only when the change touches that code:** what builds the call, reads its answer or runs its
tools, the model's name or settings, or a new place that the answer goes to. A new call gets every row; in one
that was there before, the rows that the change touches are enough. Did only words of a prompt change, with no new
field, tool or reader of the answer? Then write "code around the call: not opened, only wording changed" and go on
with section 4. Did only the code change? Then section 1 and this part are enough; for another model or setting,
also the row on the provider's page in section 2.

A diff shows what the code does, not what it lacks. So answer a row with the place in the code that settles it,
with the place elsewhere (a gateway that counts requests), or with the last column. No such place: a finding.

| Ask | A fault, when | Left out, when |
|---|---|---|
| Where does the answer go? | it reaches a shell, a query, a page, a file's name, an address that is opened or code that is run, and is not bound, escaped or held against a list there | people read it as plain text and no program takes it |
| How is it read? | a part is cut out of the text by a search, a value outside the allowed ones goes on, or an answer of another form has no way out, or one that nobody notices (a 0, an empty list) | it is shown as it came |
| What can each tool do? | its arguments have no schema, it reaches more than the task needs, the model says whose record it is, and not the sign-in, it cancels, pays or sends before the person said yes to exactly that, or it reports a refusal as done | the call offers no tool |
| How long may both sides be? | nothing caps the input, the answer or the rounds of calls, or an answer that was cut off is used as a whole one | the product writes the input itself and the answer's form caps it |
| Which model answers? | its name can lead to another model tomorrow. Look it up at the provider | the provider says that the name never moves |
| How often may one person ask? | nothing stops one person, or a loop, from starting calls | only a timer or the team itself starts it, and one run has a greatest number of calls |
| What stays behind? | a log, a trace or a stored talk keeps somebody's data, or a key, that nobody needs there | nobody's data goes in or comes out |

## 4. What goes into the report

- **The form** is that of the `plan-critic` skill, [Finding Format](../../plan-critic/references/finding-format.md#finding-format),
  with the prompt's own words as the anchor (for section 3 the line of the code) and the exact new text as the
  resolution, written by [writing-a-prompt.md](writing-a-prompt.md). Take only the fields from there. That page is made for plans, whose author
  mends small faults in silence: here every finding is shown, and its severity goes by what the wrong answer does to
  the person who gets it. The problem is told as what the model will do: "Given an
  empty list, it makes up an entry." Say whether you saw that in an answer or expect it.
- **Taste is dropped.** When you cannot finish the sentence "Given ..., the model will ...", or for section 3 "the code
  will ...", the finding is a preference: a nicer word, another order, a shorter text.
- **Missing knowledge stands apart** from the faults, under a heading of its own, each piece with its source and
  the change in the answers that it should bring.
- **Read the prompt once more with every new text in it,** before you hand anything over. Two repairs can
  contradict each other or a rule that was there: in one review of a prompt the repairs brought in about as many
  faults as they took out. Reword or drop what does.
- **What a person accepts is a change of the prompt,** so the sweep and its checks run on it again.
