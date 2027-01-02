# Test Design Techniques — turning one condition into the right cases

A condition says what must be proven. A technique says how many cases that takes and which ones.
Without a named technique the case count is arbitrary, and arbitrary coverage is the failure mode
that looks most like success — a tidy table of plausible cases that misses the branch that breaks.

Name the technique on every condition. If you cannot name one, you have not analysed the input.

## Selection

Work down this list and stop at the first match.

| Ask | If yes | Technique |
|---|---|---|
| Does the response depend on what happened *before* this input? | State transition | Cases per transition |
| Do several conditions combine into rules with different outcomes? | Decision table | Cases per reachable combination |
| Is the input an ordered range (numeric, date, length, size)? | EP + BVA | Cases per partition and boundary |
| Are there many independent parameters with small value sets? | Pairwise | Cases per covering pair |
| Is it a fixed set of unordered values (enum, boolean, flag)? | Decision table | One per value or rule |

The first question is deliberately first. Event-history dependence is the property people miss,
because a stateful condition reads exactly like a stateless one in a requirements document.

---

## Equivalence Partitioning + Boundary Value Analysis

**Use when** the input has a natural order: a numeric range, a string length, a date window, a
page size, a retry count.

Split the domain into classes that the system should treat identically, then probe the edges —
defects cluster where the comparison operator lives.

**Worked example.** Condition: *"upload size must be between 1 byte and 10 MB"* (cites `AC-05`).

| Partition | Representative | Boundaries |
|---|---|---|
| Below valid | 0 bytes | 0, 1 |
| Valid | 4 MB | 1, 10 485 760 |
| Above valid | 12 MB | 10 485 760, 10 485 761 |

Six cases, and every one is derivable — not chosen. Note the boundary values are the exact
integers, not "about 10 MB": a case that cannot distinguish `<=` from `<` tests nothing.

**Odd values.** Beside the edges of a number goes one row for each odd value that a person or a
program can send: `NaN` ("not a number": it is neither below the lowest value nor above the highest,
so a check for both lets it pass), `Infinity`, `1e2` (100), `true`, digits of another alphabet
(`४२`), a comma for the point, empty, missing. Where no requirement says what has to happen, ask its
owner once for all of them.

**Between the edges, a few draws.** The table tries the edges that the requirement names. No row
meets a stretch in the middle that the code treats in another way (prices from 1000 to 1100), or a
limit somebody built in where the requirement names no highest value. So where the outcome changes
with the value over a wide range, add one case of draws: twenty allowed inputs, some from each part
of the table, held to a rule that is true of every one and needs no second calculation: two parts
make up the whole, nothing falls below 0 or above the price, a longer stay never costs less.

```text
TC-08 | 20 orders drawn with seed 7: price 1 to 1500, voucher 0 to 500, five of them above the price
      | what is paid and the voucher make up the price; with a voucher above the price nothing is paid (AC-09)
```

The seed, which makes the same inputs again, stands in the test; a failure prints it with the input,
and that input becomes a row of the table. A Python project that has `hypothesis` already uses that.
**No draws** where the table holds every value (a list, a switch), where the whole range gets one
answer (the upload above), or where only a second copy of the rule could check them. And a single
special value is rarely met: one price among 1500 with one seed in 75.

**A command as the owner.** When a boundary row is assigned to a command (a checker, a validator, a
script), the command must exercise the comparison that decides accept or reject, not only the
threshold table it reads: printing the bar proves the bar, not the `<` that consumes it. Run it
once on the pre-change tree; identical output before and after means it cannot see the change. Name
the edges that stay review-only.

**Trap.** Applying BVA to something with no order. See below.

---

## Decision Table

**Use when** two or more conditions combine and the outcome depends on the combination — most
permission rules, pricing rules, eligibility rules, and validation cascades.

**Worked example.** Condition: *"only the owner may delete, and only while the record is
unlocked"* (cites `AC-11`).

| # | Is owner | Is locked | Expected |
|---|---|---|---|
| 1 | yes | no | Deleted (`AC-11`) |
| 2 | yes | yes | Rejected, locked (`AC-11`) |
| 3 | no | no | Rejected, forbidden (`AC-12`) |
| 4 | no | yes | Rejected, forbidden (`AC-12`) |

Four rows because two booleans give four combinations. Rows 3 and 4 collapse to one case **only
if** the spec says authorization is checked before lock state — and if it does not say, that is a
requirements gap worth raising, not a judgement call to make silently. The order of the two checks
is observable behaviour.

**Trap.** Collapsing rows to shorten the table hides exactly this kind of ordering question.

---

## State Transition

**Use when** the response to an event depends on prior events. Connection lifecycles, retry and
backoff, session state, upload resumption, anything with an explicit status field.

**Worked example.** Condition: *"a dropped connection resumes without losing buffered events"*
(cites `AC-08`, the resilience answer from the adversarial five).

Enumerate transitions, not states:

| From | Event | To | Case |
|---|---|---|---|
| connected | drop | reconnecting | Buffer retained (`AC-08`) |
| reconnecting | success | connected | Buffered events flushed in order (`AC-08`) |
| reconnecting | timeout | failed | Buffer released, error surfaced (`AC-09`) |
| connected | drop during flush | reconnecting | No duplicate delivery (`AC-08`) |

The last row is the one a case-per-state approach never generates, and it is usually where the
defect is. **Cover the invalid transitions too** — the ones the state machine should refuse. A
state machine that silently accepts an illegal transition fails in production, not in the diagram.

---

## Pairwise

**Use when** several independent parameters each have a small set of values, and the full
cross-product is impractical.

Four parameters with 3 values each is 81 combinations; pairwise covers every *pair* of values in
roughly 9–12 cases. Most combinatorial defects involve two interacting parameters, so this buys
the majority of the value for an eighth of the cases.

**Use it only for genuinely independent parameters.** If the parameters interact through business
rules, the interaction *is* the thing under test — that is a decision table.

---

## More Sources of Conditions

The requirement ids are the first source of conditions and the adversarial five the second. Four
more find what both miss, and each condition they yield still cites what it came from.

### Focus by change type

Each kind of change has its own blind spots. Check the row of every type the change has.

| Change type | Look for |
|---|---|
| User interface | Every state of each screen it touches: empty, loading, error, filled. Validations at their boundaries. What each role can see and do. Layout across screen sizes only where that is a requirement |
| Back end | The processing rules, as a decision table. The interface contract: required fields, types, response codes. What is written where. The events emitted and their key fields. The same call or input received twice. A dependency that fails |
| Integration | Who produces and who consumes. The other side slow, unavailable or rejecting. Whether both sides hold the same data afterwards |
| Fix | The reproduction, the corrected outcome, and regression checks placed by the root cause |
| Configuration or flag | The behaviour with the setting on, with it off, and across the switch |

### Affected areas: who consumes the change

Seven questions find who consumes a change; they are in `references/affected-area.md` in the
`post-task-review` skill. Each consumer they name is a source of conditions.

### What a stand-in claims

A fake, a mock server, an emulator or a saved answer stands in for a service that the tests do not
call. Every case that uses it believes it, so one wrong claim keeps them all green. List what your
cases believe, one line each, and who has seen the real service do it:

```text
Claim of the payment stand-in                Seen on the real service
more than was paid is refused                <date>, TC-31, test mode: of 40.00, 40.01 refused, 40.00 paid out
the same key twice pays out once             not yet: TC-32, test mode, by <who> before <what>
a payment older than 180 days is refused     the provider's page: <address>, <sentence>, read on <date>
the amount is counted in cents               nobody: Open Gaps
```

- **A planned case has seen nothing:** its line says `not yet`, with who runs it and by when, until
  the day and what came back stand there. Did the service do something else? Then correct the
  stand-in, and run each case that believed it again.
- **One check for each claim, at its edge:** the last value that it allows and the first that it
  refuses, in the alphabet, currency and length that your product really sends. A claim with no such
  values gets one of each kind, and "twice" gets its edge in time: after how long is it new?
- **None of them is a test of the suite,** which goes on refusing outside calls. Each is a `manual`
  row, or a script of its own that a person starts, or lets a timer start: when the claim is new,
  and when the stand-in or the provider's version changes. For a service of your own company name
  its contract test instead, where there is one.
- **The service may not be called from here?** It costs money, needs a key that nobody has, or
  reaches real people. Take the first of these that you can get, and write down which: the
  provider's test mode; an answer that the running product got, with its date and with nobody's data
  left in it; the sentence of the provider's page, with its address and the day. With none of them
  the claim stands under Open Gaps: what goes wrong when it is false, and who could try it. Tests of
  the stand-in itself prove none of it.

### Commonly missed conditions

Happy-path coverage misses the same few things again and again. Look for each. Where the requirements
do not say what has to happen, that is a question for their owner under Open Gaps, never a Non-Coverage
row that says "no rule for it":

- **An external integration:** the direct flow, a retry after a rejection, the same request twice or
  two at once, and the branch where the integration must not be called at all. Where a stand-in
  answers for it, each thing that [it claims](#what-a-stand-in-claims).
- **Permissions:** each new action with and without the permission it needs.
- **States:** each action in a state that allows it and in one that forbids it.
- **Side effects elsewhere:** the state after the action as other surfaces show it: lists, change
  history, comments, emitted events, stored data.
- **Awkward moves:** the button pressed twice, a key held down, back, reload, the address opened
  directly, a second tab, an answer that is slow or never comes.
- **A late answer:** it arrives when the screen is closed, when a newer change was made here, or when
  the person it belongs to has signed out. Ask first whether the request can still be running then;
  if it cannot, there is no case.

### Error guessing from named sources

Error guessing anticipates the failures likely here, from three kinds of knowledge: how this area
has failed before (its defect history), the mistakes developers tend to make, and the failures seen
in similar products. Typical conditions: the same input submitted twice, an empty input, a
duplicate key, a value at a unit or time-zone seam. Name the source of each guess (the defect links,
or the failure list or product it comes from), so the case count stays as traceable as a
technique's: a guess with no named source cannot be reviewed.

---

## Discriminating Data

A case is only as strong as its data's power to tell the right rule from a plausible wrong one. Ask
of every expected value: would a wrong implementation produce a different value from this data? If
not, the case passes on broken code.

The method: list the plausible wrong rules first, then choose data until each one gives a value
different from the right rule's. One datum rarely does it; usually it takes one input on each side
of the rule. Then add a negative control to each case: the value a wrong rule would produce, which
the result must not be.

**The first wrong rule to list is what the code does today:** a case whose datum gives the same value
before and after the change cannot show the change. Three wordings each ask for one case more: a rule
that counts, for input that must not be counted, beside the input that must; "unconditionally" or
"always", for the condition switched off; an ordered list of checks, for an input that passes the first
check and fails a later one.

Two shapes recur. **Rounding:** whole-unit inputs never exercise it, so pick intermediate values
that land on a tie and just off one. **Precedence:** a specific setting equal to the default proves
nothing about which one wins, so give the specific setting a different value, once above the
default and once below it.

```text
Condition: the average rating is shown to one decimal, rounding half up (AC-04)
Wrong rules to separate: half to even, truncation, always rounding up
GOOD  ratings 4, 4, 5, 4 (mean 4.25)      → "4.3" (AC-04); must not be "4.2" (half to even, truncation)
GOOD  ratings 4 seven times, 5 once (4.125) → "4.1" (AC-04); must not be "4.2" (always rounding up)
BAD   ratings 4, 5 (mean 4.5), which needs no rounding at all

Condition: a project's retention period overrides the global default (AC-07)
Wrong rules to separate: the default applied, the longest period wins, the shortest period wins
GOOD  global 30 days, project 90, a file 60 days old → kept (AC-07); must not be deleted (default, shortest)
GOOD  global 30 days, project 10, a file 20 days old → deleted (AC-07); must not be kept (default, longest)
BAD   global 30 days, project 30, where every rule gives the same answer
```

Each pair separates the right rule from every listed wrong one, where either datum alone lets one
wrong rule pass.

### A second implementation

Where another implementation of the same format or rule exists, run both on the same inputs and
settle each difference by the requirement, never by either program (a silent requirement leaves the
case `[UNGROUNDED]`); never write a second one only to compare.

---

## Exploratory Charter

Scripted cases need a specification to script from. Exploration pays most where that is weak or
time is short: add an exploratory charter, a `manual` row in Step 5 that a tester runs as one
time-boxed session, where the specification is thin (a new screen whose criteria are still moving)
or absent, on the riskiest area when the budget is short, or when the budget is generous. With no
criteria at all, the session is judged only by implicit oracles (a crash, an error page, lost data,
data shown to the wrong role), and its output is questions and candidate conditions, not verdicts.

```text
Explore    <the target: a screen, a flow, an interface>
With       <the resources: test data, tools, techniques, configurations>
To find    <the information sought: defects, gaps in the requirements, risks>
Time box   <minutes, set before the session starts; a starting value, not a calibrated one>
```

The session ends with notes and a short debrief with the ticket's owner: what was covered, what was
found, and the cases or questions it produced. A charter replaces no case the requirements can
ground; it finds the ones they did not.

---

## Traps

**BVA on unordered input.** Booleans, enums, categorical values and unordered sets have no
boundaries. "The boundary of an enum" is not a concept, and cases built on it are noise that
displaces the rule combinations that matter. Use a decision table.

**One case per requirement.** A requirement is a condition, not a case. A condition that expands
to exactly one case is possible but uncommon; a *document* where every condition expands to
exactly one case means no technique was applied at all.

**Cases that differ only in data.** If three cases share every step and differ only in an input
value, they are one parameterized case. Collapse them and list the values — the requirements
template's own `Scenario Outline` guidance follows the same rule.

**The happy path counted five ways.** Enumerate the valid partitions once. Extra happy-path cases
inflate the count and the perceived coverage without adding a single new assertion.

**Technique named but not applied.** Writing "Decision table" above a list of three ad-hoc cases
is worse than naming nothing, because it claims a rigour the cases do not have. The table has to
be present and its rows have to be the cases.

**A label computed over a subset.** When a label is computed over a subset of a log (sessions on one
build), plant one fixture per class and outcome so the rule for rows outside the subset runs, and
keep the subset's split in the output instead of folding it into the label.

**Two instruments with one unit of de-duplication.** Two instruments that de-duplicate by the same
unit cannot see a double count across it: write beside the bar the unit each de-duplicates by, and
count duplicates across the larger unit separately.

**A baseline instrument with the build's defect.** Before comparing a landing measure with a spec's
baseline figures, recompute them with an instrument that has the fixed meaning, and log the
corrected expectation as a design change.

**A negative case an earlier stage already rejects** proves nothing about the later stage: run each
negative case through the real earlier stages, confirm it reaches the stage it claims to test, and
pair it with a positive case that reaches the same stage.

**A family of inputs tested by its first member.** For a rule written as "X, or Y, or anything below
Z", write one case per member, each with the thing the rule must not do planted under that member,
and list one mutant per member in the brief.

**A sentence with no test.** Give each sentence of an approved rule its own input and a mutant that
negates that sentence alone, and name a sentence that gets neither as not covered. Cases grown from
the code or a prototype share its blind spots: 15 of 15 mutants were caught while three sentences
had no test. Where a test keeps its own copy of a prose rule in a helper, weaken the helper once for
each branch and have the reviewer compare the prose with it. Read a prototype against the plan's
acceptance criteria, and run each planted fault against each kind of output the code prints.

**A decision that changes a component's output** stales every case that counts its lines or asserts
its silence: sweep those cases, run the component on the base to see what else it prints, and
neutralise the other cause in the case's preconditions.

**A target of "falls"** needs a nonzero baseline and a stated outcome for a zero one (not measurable,
never met or missed), with the population and the unit recorded beside every count.

**A written scale applied by one scorer.** Before a plan says it applied a written scale, give a
blind second scorer the scale and the items with a few known-scored controls hidden among them, and
show both tables; agreement on the controls is the number that matters.

**A parser or refusal rule for hand-written text.** Before its grammar is frozen, run it over every
real instance and read its refusals grouped by reason: a group of plain, correct text is a gap in
the grammar. Then run it over the wordings an author would use, since few real files hold them: one
rule lost 2 of 245 real texts and refused 110 of 160 usual notes. Narrow such a rule to the text
where the danger is, never by a list of safe words, and follow each refusal's advice once to see
that the rewrite passes.
