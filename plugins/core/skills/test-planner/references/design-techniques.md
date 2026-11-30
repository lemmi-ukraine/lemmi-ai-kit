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

What changed is half the picture; who consumes it is the other half. Answer seven questions, and
write "not affected" as an answer rather than skipping one:

1. Data: which tables and fields change, and who else reads them?
2. Events: which topics or streams are written or read, does a message's shape change, and who
   consumes it?
3. Interfaces: does a contract change, and which clients use it?
4. User interface: which screens show this data?
5. Roles: which groups of users are affected?
6. Critical journeys: which registered step is touched, directly or indirectly?
7. Backward compatibility: existing data, files already uploaded, records part-way through a
   process.

Never guess a consumer: ask the developer who owns the change. Write the answers as three lists,
direct, indirect and critical steps, and derive the regression checks from them.

### Commonly missed conditions

Happy-path coverage misses the same few things again and again. Look for each:

- **An external integration:** the direct flow, a retry after a rejection, the same request twice or
  two at once, and the branch where the integration must not be called at all.
- **Permissions:** each new action with and without the permission it needs.
- **States:** each action in a state that allows it and in one that forbids it.
- **Side effects elsewhere:** the state after the action as other surfaces show it: lists, change
  history, comments, emitted events, stored data.

### Error guessing from a named defect history

For a fix, and for behaviour that has failed before, take conditions from the area's defect history:
the same input submitted twice, an empty input, a duplicate key, the failures the area has already
had. Name the history you used (defect links, or the search that found them), so the case count
stays as traceable as a technique's. A guess with no named history is invention, not error guessing.

---

## Discriminating Data

A case is only as strong as its data's power to tell the right rule from a plausible wrong one. Ask
of every expected value: would a wrong implementation produce a different value from this data? If
not, the case passes on broken code.

Two shapes recur. **Rounding:** whole-unit inputs never exercise it, so pick an input whose
intermediate value lands exactly on a tie. **Precedence:** a specific setting equal to the default
proves nothing about which one wins, so give the specific setting a different value. Then add a
negative control: the value the wrong rule would produce, which the result must not be.

```text
Condition: the average rating is shown to one decimal, rounding half up (AC-04)
GOOD  data: ratings 4, 4, 5, 4, mean 4.25
      expected: "4.3" (AC-04); must not be "4.2" (rounding half to even)
BAD   data: ratings 4, 5, mean 4.5, which needs no rounding at all

Condition: a project's retention period overrides the global default (AC-07)
GOOD  data: global 30 days, project 90 days, a file 60 days old
      expected: the file is kept (AC-07); must not be deleted (the global default applied)
BAD   data: global 30 days, project 30 days, where both rules give the same answer
```

---

## Exploratory Charter

Scripted cases need a specification to script from. Where it is thin (a new screen whose criteria
are still moving), or where the time budget is generous, add an exploratory charter: a `manual` row
in Step 5 that a tester runs as one time-boxed session.

```text
Explore    <the target: a screen, a flow, an interface>
With       <the kinds of input or conditions to probe>
To find    <the information sought: defects, gaps in the requirements, risks>
Time box   <minutes; 30 to 60 is a common starting value, not a calibrated one>
```

The session ends with notes: what was covered, what was found, and the cases or questions it
produced. A charter replaces no case the requirements can ground; it finds the ones they did not.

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
