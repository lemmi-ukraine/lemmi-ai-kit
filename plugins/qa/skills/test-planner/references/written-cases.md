# Written Cases — a standard for cases a person executes

A written case is run by a person, often not its author: a tester from another group, months later,
short of time. It meets this standard when that person can run it without asking anyone, and two
people running it reach the same verdict.

Use it for the ticket entry's full written cases (level 4) and for any case a person, not a test
runner, will execute step by step from the document.

## Before writing one

Look for an existing case that covers the condition, and propose updating it rather than writing a
near-duplicate ([artifact-levels.md](artifact-levels.md), Section 5). Two copies of one case drift
apart, and the suite then holds two answers to one question.

## Title

Who acts, what they do, and the condition or state change under test:
`<actor> <action> <condition or transition>`.

- **One behaviour per case.** Two changed fields are two behaviours, unless the preconditions and the
  results name both on purpose. A case that bundles behaviours fails without saying which one broke.
- **No ids or ticket keys in the title**; they belong in the case's fields. Tags go last.

```text
BAD   Check renewal
BAD   TC-12 Renewal works and history is updated
GOOD  Member renews an active loan five days before its due date
```

## Preconditions

Numbered. They hold everything the steps assume, and the steps assume nothing else:

1. **The actor's role and permissions**, never a credential: name where the tester gets the account.
2. **The starting state with its concrete values**, and the case or script that creates it where one
   exists.
3. **All test data preparation.** Preparing data inside the steps is a defect: a failure then cannot
   tell setup from behaviour.
4. **Every setting that changes the outcome**: a mode, a flag, a timer, an environment variable,
   stated even when it is the default.
5. **The parameters the case depends on**, defined once, with concrete numbers only as the worked
   example, and every hidden assumption made explicit: one item or several, which variant, per unit
   or per batch.
6. **For a case on a screen, what the browser has kept and what each service answers:** signed in or not, an
   earlier choice or draft, a window that is due; a service that answers, refuses or is late. Two runs that
   differ in one of these see different screens.
7. **The environment.**

An attachment the case needs is described in words (what it contains), not only linked. A start
location's name matches its address. A value nobody has decided is marked `[UNGROUNDED]`, with
what is missing and who decides, never filled with a plausible guess.

## Steps

- **One action per step**, naming the interface element exactly as it reads on screen.
- **An intermediate check sits in its step, after an arrow:** `2. Select "Renew" → a dialog asks
  "Renew until 24 Mar?"`. A failure then names its step.
- **A wait names what it waits for**, a visible condition or a time limit: "until the dialog closes
  (at most 10 seconds)", never "wait a little". An unbounded wait means something different to each
  tester.
- **No step repeats a precondition, and no action hides inside an expected result.**
- **Numbering is continuous**, and no step relies on a record number or a person's name that will not
  exist next month: link the case or script that creates the data instead.

## Expected results

- **The user-visible outcome first.** The first line says what the end user can see; the internal
  layers follow. A case whose results are all internal can pass while the user sees a broken page,
  so a full case without a user-visible line is incomplete. The exception is a system case with no
  user interface, which says so ([level-assignment.md](level-assignment.md)).
- **Each line names its layer, its place and the exact value**, under a layer label: `UI`; `API`,
  the response as the client sees it; `Data`, the store down to the field; `Events`, the topic or
  stream with the key fields; `Logs`; or another place the outcome shows, labelled the same way,
  such as a container's or a job's status. For a value the system cannot fix in advance (generated
  text, an id, a timestamp), the line gives the property, range or schema that decides pass or fail.
- **A word without a value is not a result**: "correctly", "successfully", "saved", "sent",
  "updated". Say what, where, and the value.
- **A state change gives the value before and after** for every quantity it touches.
- **No undefined variables:** write a formula over the parameters named in the preconditions. Units
  and time zones are explicit; text the user sees is quoted exactly.
- **Evidence is a query plus a few key fields**, not a full-row dump. Fields not checked by value go
  together on one line, so nobody reads them as asserted.
- **Locators that last:** link to the application and give a search key, not the name of a
  short-lived instance. Where tooling limits a check, one line says how to make it today.
- **The expected value comes from the requirement or the triggering input**, never from the store
  the case checks (the sixth shape in Step 4 of SKILL.md), and each line cites its source.

## Postconditions

The state the case leaves behind, and how to restore it where the environment is shared: the record
it created and the script that removes it, the setting it changed and the value it had before. A case
that changes a shared environment without saying so breaks the next tester's preconditions.

## An annotated pair

The data is synthetic.

```text
BAD
Title     Check renewal
Steps     1. Log in as the test librarian (password in the team chat) and create a loan, then renew it.
          2. Wait.
          3. Check the loan.
Expected  Renewal works correctly.

Why it fails the standard: the title names no actor or condition; a credential's location sits in
a step; data is prepared inside the steps; the wait names nothing; "correctly" has no value; nothing
the user sees is asserted; no source is cited.

GOOD
Title     Member renews an active loan five days before its due date
Preconditions
  1. Role: library member, an account from the project's test-accounts page.
  2. Loan L exists for that member: item "Field Guide to Ferns", due date = run date + 5 days,
     renewals used 0 of 2 (created by the loan-setup script).
  3. Setting: renewal period 14 days (the default, stated).
  4. Environment: staging.
Steps
  1. Open "My loans" → loan L shows "Due <run date + 5 days>".
  2. Select "Renew" on loan L → a dialog asks "Renew until <run date + 19 days>?".
  3. Select "Confirm" and wait until the dialog closes (at most 10 seconds).
Expected (criterion 2: "a renewal extends the current due date by the period"; criterion 3: "a loan
can be renewed twice")
  UI      Loan L shows "Due <run date + 19 days>" (criterion 2) and "Renewals: 1 of 2" (criterion 3).
  Data    loans[L].due_date: run date + 5 days → run date + 19 days (criterion 2);
          loans[L].renewals_used: 0 → 1 (criterion 3).
  Events  one loan.renewed event with loan_id L and new_due_date = run date + 19 days (the events
          contract's loan.renewed entry).
  Not     the due date is not run date + 14 days (the period counted from the run date, the
          plausible wrong rule).
Postconditions
  Loan L is renewed once; the loan-setup script's cleanup removes it.
```

The last line is a negative control. The case renews five days early on purpose: on the due date
itself both rules give the same answer, and the case could not tell them apart
([design-techniques.md](design-techniques.md), Discriminating Data).

## Cases whose evidence is a run

- **CI output.** Write an expected result about CI only as something the job's log shows, so read
  the workflow file for the command it runs: where that is a bare `pytest` and the pytest
  configuration sets no `-r` option, the log holds a skip count and no names, and nothing that a
  passing test prints. Compare the skip count with the last green run on main, print a figure with
  `capsys.disabled()` (name it in the brief's criterion), and take a per-case skip list from a
  local `pytest -rfEs --no-fold-skipped`.
- **A platform-bound case** names a runner per platform (a CI job or a machine) with its fallback
  (`accepted-unverified`), and a manual measurement's sample is written as a selection rule plus the
  ids it picked, so a lost machine shows as an unrun row.
- **A diff base is the phase's build base, never a commit id;** at a re-baseline, grep the cases for
  commit ids.
- **An expected exit code is checked against today's behaviour first:** run or read the base on the
  same input, and when the code matches today's for another reason, put the message in the expected
  result and today's message among the must-nots, or the case passes on the unchanged base. Where
  the fix leaves the code as it was, take the line that differs as the expected result: one script
  exited 2 before its fix, with 0 of 7 sections run, and exited 2 after it, with 6 of 7.
- **When the base already meets a test-first case, only its control or its guard can turn it red,
  and the plan says which.** A 401, 404 or 422 case on a route the base lacks can pass there (a
  middleware's 401 came before routing, and unknown paths get 404): class it as red on its
  control, a call with a valid token. Class a case whose main claim today's code also meets as red on
  its guard. Let the briefs copy the list: one plan named 2 such cases and left out the rest, so
  correct cases read as defects. Before a probe, open the failing test's artifacts: one
  red run already showed today's query and its statement count, 3 where the case expected 4. Tally failures
  test by test, never case by case: in one frontend suite the names of the tests that failed over 28 planted
  defects, held against the file's 55 tests, showed which tests no defect had reached.
- **A case that cannot be set up on the old code** (its table, field or page is not there yet) has no red
  run to show there. Give it to the first layer of the work where it can be set up, and see it red on
  that layer without the step that it proves.
- **A capture of today's behaviour (a characterization test), taken before a change that must keep
  it, needs three things.** First, begin and end markers where it shares a file with new cases: hash
  the marked block, because the file's own hash moves with each new case, import and formatter pass,
  and compare the formatter's output with the file before it writes, so that no change falls inside
  the block. Second, a harness that has everything the change injects: without that
  provider one unchanged capture failed at injection, and making it pass would have meant editing the
  oracle. Third, one run against a one-defect mutant, because equal hashes prove nothing until the
  harness has seen a change: put a copy with one string changed into a temporary folder inside the
  task's declared paths, delete it in the same command, and quote the key that differed (1 of 14 in
  one case) beside the equal hashes.
- **A case about something a user sees runs on the real page or command, and has been seen failing
  once.** Keep the captured file out of git, since a picture can hold somebody's data, and write the
  commit it shows beside the case. Where an old page is held against its new version, trust the
  comparison only after it has found differences that you planted.
- **A check whose evidence is a script's saved output covers only the tree it ran on:** mark it with
  the files it reads, re-run it at the final-tree gate when a later commit touches one, and save the
  output beside the plan.
- **A run counts as a case's evidence only when it met the case's preconditions:** before you link
  the two, read what drove the run (scope, flags, tree, planted value) against them, never its name.
  One run was linked as "the onboarding run" and met none of them. Write the verdict of a repeated
  run with its commit and, for each command the case runs, whether its result differs from the
  earlier run's; a list of changed files does not show that.
- **A real-data trial's verdict holds for the commit it ran on.** Keep its scratch inputs and scripts
  until the frozen gate; at each later commit, a tests-only change needs no re-check, and code the
  trial read gets the run repeated on the kept inputs with a byte comparison of the output, and a
  re-timing where the trial timed it, written as a section of the trial's record that names the tip
  (`git diff --name-only --no-renames <trial commit> <tip>` decides; tests and documents only need none). Delete
  the kept copies, which hold session ids and transcript text, only after the last re-check.
- **A bar over real data takes its allowed values from the code's own constants,** never a list typed
  from memory: dry-run it on a synthetic store that holds every fixed label first. Where the bar
  compares two instruments, list the shapes they read differently by design (wrappers such as
  `nohup` or `bash -c`, a variable set in the same command) before it says "0 differences".
