# Criteria — reading each case, and the severity of what you find

Read this at Step 4, before the per-case pass, and again whenever you cannot tell whether something
is a finding. The suite-level criteria are in [suite.md](suite.md), coverage and traceability in
[coverage.md](coverage.md).

Contents:

- How the pass works: the kind first, the check order, general and house checks, smell names
- The criteria
- Severity: the case's job
- Procedures: expected results; the oracle; discriminating data; passes that prove nothing;
  currency; preconditions and steps; granularity; test type; hygiene and house checks; exposure;
  domain facts; proposals

## How the pass works

The standard a case is read against is test-planner's, linked and never copied here: two copies of
one standard drift apart on its first change. This file says only how a breach becomes a finding,
with what severity and what proposal.

- **The kind first.** Each case's kind is set from its body at Step 4, from the provisional one the
  listing gave ([intake.md](intake.md)). Two checks apply to every kind: a trace to what the case
  verifies, and an expected result that decides pass or fail. Two kinds are the exceptions: a
  `charter` has no expected result by design, so it is checked for its target and the information
  it seeks (and cites a risk or defect where it traces to no requirement), and an `automated` test
  gets no per-case review: it counts as coverage when it traces, and its code belongs to code
  review and the language pack's testing conventions. A `concrete` case is read against the
  sections of the written-case standard that the procedures below link
  ([written-cases.md](../../test-planner/references/written-cases.md)); the rest of that file is
  house (General and house checks, below). A `logical` case without concrete values is no finding
  unless the team's rules or the case's use (a regression run by a stranger, evidence a rule
  requires) need the values.
- **The check order** goes by what a defect costs, most costly first (the order is reasoning, not a
  measurement): (a) an expected result decides pass or fail; (b) the case traces to a source and
  uses current names; (c) the oracle is independent; (d) the data separates a plausible wrong rule;
  (e) the case can be executed alike (preconditions, steps); (f) granularity and test type; (g)
  hygiene and house checks. Stop at a finding among (a) to (d) that leads to a rewrite proposal (a
  full rewrite is for an `oracle` or `data` blocker only): style points on a case proposed for
  rewrite are noise.
- **One problem is one finding**, however many checks it trips. A pattern across cases is one
  finding that cites each case; minor points about one case may share one finding, one numbered
  question each, as requirements-review groups them
  ([How the pass works](../../requirements-review/references/criteria.md#how-the-pass-works)),
  and so may `minor` coverage questions that span several cases, so that a large review does not
  hand the person one decision per small gap.
- **General and house checks.** A check on a concrete case is general when a procedure below names
  it. Every other rule of test-planner's written-cases.md is house, whether or not this file lists
  it: the line order of expected results, numbering, a Postconditions section, the form of evidence,
  the title pattern `<actor> <action> <condition>` and ids or tags in a title, layer labels, the
  arrow form for an intermediate check, the "must not be" negative-control line, and any label
  taxonomy. A house check is the kit's style, or the team's, with no evidence that it catches
  defects: it fires only when the header's `House standard` names `kit` (the team adopted the kit's
  written-case standard) or `team` (an adopted review-rules entry, cited in `Rule`). Never apply one
  to another team's format by default: false findings that police a format teach authors to ignore
  the review.
- **Smell names are prompts to read, never findings.** Hard-coded values, long steps, conditional
  tests, a badly structured suite, clones, ambiguous tests, inconsistent wording; eager action,
  misplaced action, misplaced precondition, misplaced verification, tacit knowledge, unverified
  action. A hit becomes a finding only when you can state its consequence for this case: two testers
  could run or judge it differently, the case cannot fail, or setup cannot be told from behaviour.
  Frequency never sets severity. No word list ships with this skill: the one measured screen for
  manual tests was scored against its authors' own labels, and word-list findings were noisy in
  requirements-review's own runs.
- **Full strength.** Every criterion applies at its normal strength, because the person decides
  every finding at the gate. That includes the rows plan-critic runs report-only on test documents
  while they are on trial
  ([Dimension 6](../../plan-critic/references/review-dimensions.md#dimension-6--verification-coverage)):
  findings from this skill never count toward plan-critic's trial. Any heuristic check added later,
  such as a word screen, starts report-only.

## The criteria

The Scope, Settled by and Anchors columns are the checker's: the anchor must be one the criterion
allows, a criterion settled by a role takes the form `question`, and a `case`-scope finding must
cite at least one case that is not an automated test.

<!-- vocabulary: criteria -->
| Key | Scope | Settled by | Anchors | Asks | Where the rule is |
|---|---|---|---|---|---|
| `coverage` | coverage | text | `condition` | Does an active case drive and assert each baseline condition? | [coverage.md](coverage.md), The matrix |
| `traceability` | coverage | text | `unmatched`, `case` | Does each case trace to a requirement that supports it: no orphan, no false link? | [coverage.md](coverage.md), The backward pass |
| `requirements` | requirements | role | `source`, `absent` | A question only the requirement owner can answer: a rule the baseline needed and nobody stated, a value no case can be designed against | [coverage.md](coverage.md), Verifying the conditions |
| `oracle` | case | text | `case` | Does the expected value come from a source independent of what the case checks? | Where the expected value comes from, below |
| `expected-result` | case | text | `case` | Does an expected result decide pass or fail, with a value at a place, in line with its requirement? | Does an expected result decide, below |
| `data` | case | text | `case` | Would a plausible wrong rule give a different result on this data? | Discriminating data, below |
| `vacuous-pass` | case | text | `case` | Can the case pass without proving anything? | Passes that prove nothing, below |
| `currency` | case | text | `case` | Do its names, statuses and messages follow the latest decision, word for word? | Currency, below |
| `contradiction` | suite | text | `case` | Do two cases expect opposite outcomes for the same role, state and input? | [suite.md](suite.md) |
| `chain` | suite | text | `case`, `unmatched` | Does each starting state come from setup, or from a named case that ends in it? | [suite.md](suite.md) |
| `duplicate` | suite | text | `case` | Does a case repeat another's role, preconditions and checks? | [suite.md](suite.md) |
| `granularity` | case | text | `case` | One role, one precondition set, one outcome? | Granularity, below |
| `test-type` | case | text | `case` | Does an end-to-end case drive only what a real actor can do? | Test type, below |
| `preconditions` | case | text | `case` | Do the preconditions hold everything the steps assume, and nothing the steps do? | Preconditions and steps, below |
| `steps` | case | text | `case` | Can a stranger run the steps alike? | Preconditions and steps, below |
| `parking` | suite | text | `case`, `unmatched` | Does each parked case say why, what it waits on and what brings it back? | [suite.md](suite.md) |
| `placement` | suite | text | `case` | Does the case sit where the declared structure puts it? | [suite.md](suite.md) |
| `hygiene` | case | text | `case` | Are its words, terms and locators ones another reader can follow? | Hygiene and house checks, below |
| `house` | case | text | `case` | Does it meet a house rule the team adopted: a written-case rule no procedure here names, or a review-rules entry? | Hygiene and house checks, below |
| `exposure` | exposure | text | `field` | Does a case or source hold a secret, personal data or a production record? | Exposure, below |

## Severity: the case's job

Severity is the consequence for what a case is for: catching the defect it targets, with a verdict
two testers reach alike. That job is the same in every review, so the anchors are stated once, here,
instead of being graded against a next activity as requirements-review grades a requirement
([Severity](../../requirements-review/references/criteria.md#severity)). A finding that is not about
one case's text, such as a requirements question, a duplicate or a parked case, is graded by what it
would let through or hold up for the cases it touches. The keys are the kit's severity names used as
vocabulary, and Question is a form, not a severity.

<!-- vocabulary: severities -->
| Key | A case | Coverage and suite |
|---|---|---|
| `blocker` | It cannot catch the defect it targets, or cannot reach a verdict: no expected result that decides; an oracle read from the place it checks; data that cannot separate a plausible wrong rule; a pass that proves nothing; an expected result that contradicts its requirement or itself; an outdated name that changes the outcome; a case that stops before its outcome | A High-band condition with no covering case; a touched critical step with no case, or a directly touched step without a full one, partly covered or not; a requirements question that a not-covered High-band condition waits on. A gap the artifact records as accepted is none of these, on a touched step or off one ([coverage.md](coverage.md), The matrix) |
| `major` | It runs, but two testers could run or judge it differently: a verdict word with no value; an unbounded wait; a missing, misplaced or contradicting precondition; an action inside an expected result; an undefined term; instance-bound data; mixed mechanisms that hide which one broke; no stated origin for a computed value; any exposure | A High-band condition only partly covered, except a directly touched step's (a blocker); any other uncovered condition with a band; a false link; a precondition nothing produces; an indirectly touched step without its check; the question whether a gap the artifact records as accepted still holds after the change, on a touched critical step; two cases that contradict where no requirement settles it; copies that each hold a check the other lacks; a requirements question that would make a case guess a value or a rule; a parking finding for a case that sits in a run set and fails or skips every run |
| `minor` | Maintainability and style: wording, an unclear title or label, house items where adopted | Placement with no consequence; a partial row whose missing part is of low consequence; an orphan whose worst reading costs little; a duplicate whose merge loses no check; any other parking finding; a requirements question that holds up only wording or a Low-band condition; the question whether a gap the artifact records as accepted still holds after the change, whatever its band, off a touched critical step |

- **A blocker names what passes unnoticed** in `Misses`: the defect the case or the suite would let
  through. "Misses: a renewal to the wrong due date", never "Blocker: weak oracle".
- **An exposure is always `major`.** It stops no run of the case, so it is never a blocker, and a
  secret left in a case is never minor; the checker holds this.
- **A critical step sets a floor, never a raise.** A finding whose fix would change what a touched
  step's case checks carries the step in `Step` and is at least `major`; a typo near a critical step
  keeps its own severity. An accepted gap on a touched step is graded at that floor: the `major`
  question whether the acceptance still holds, carrying the step, never `minor` and never
  `blocker`, because test-planner's Step 6 lets a Non-Coverage row naming who accepted the gap
  stand for the step's case ([coverage.md](coverage.md), Critical journeys). The checker holds
  the `major` floor for every finding that carries `Step`, whatever its form or criterion.
- **A directly touched step's partly covered condition is a `blocker`.** This row wins over the
  High-band partial row: test-planner's Step 6 owes that step a full case, and a partly covered
  condition is not one. The `major` row for a partly covered High-band condition is for every other
  condition.
- **An unscored condition stays unscored.** Its gap is graded by consequence, never by an invented
  band.
- **An orphan's severity follows the consequence of its worst reading.**
- **A requirements question is graded by what waits on it,** never by how unclear the text reads: a
  not-covered High-band condition (`blocker`, which the checker holds), a case that would guess the
  value or the rule its verdict rests on (`major`), or only wording or a Low-band condition
  (`minor`).
- **A duplicate is graded by what a merge loses.** A merge that loses no check is `minor`: one case
  holds all of the other's checks, or the extra ones move with the proposal, as in the example's
  F-7. Copies that each hold a check the other lacks are `major`, because deleting either unmerged
  loses one. A smoke case, or a contract pinned on both sides that names its counterpart, is no
  duplicate ([Cases that legitimately appear twice](../../test-planner/references/level-assignment.md#cases-that-legitimately-appear-twice)).
- **A team used to four levels** maps Blocker to `blocker`, High to `major`, and Medium and Low to
  `minor`.
- **Arguing about a severity costs more than it saves.** Pick by the definition, write the
  consequence, and let the person change it at the gate.

## Procedures

### Does an expected result decide? (expected-result)

Read each expected result against the checks below, which come from
[Expected results](../../test-planner/references/written-cases.md#expected-results). Its line order,
layer labels and evidence form are house checks, never general.

- **No expected result, or none that decides pass or fail:** `blocker`. The case cannot reach a
  verdict.
- **A verdict word with no value** ("successful", "correctly", "saved", "sent", "updated"):
  `major`. Two testers could judge it differently. Propose the value at its place: the response as
  its client sees it, the due date before and after, each value cited or `[UNGROUNDED]`.
- **An expected result that contradicts itself, or contradicts the requirement it cites,** both
  quoted: `blocker`. A contradiction with an outdated name is `currency`.
- **A state change without the value before and after**, or a number without its unit or time zone:
  `major`.
- **A value the system cannot fix in advance** (an id, a timestamp, generated text) needs the
  property, range or schema that decides, not a value: no finding when the case gives one.
- **An expectation nobody has decided yet** carries a marker (`[UNGROUNDED]`, or the team's own) and
  the question that settles it. One without a marker reads as settled: `major`. Where it came from
  (merged from which case, changed after which answer) is proposed as a note, never required.
- **Not a finding:** exact expected values and text quoted verbatim from the requirement. They are
  what make a concrete case decidable, never "hard-coded". A logical case that names its outcome in
  words is no finding unless its use needs values.

### Where does the expected value come from? (oracle)

- **An expected value read from the place the case checks** (the same table, screen or store) is
  test-planner's "An oracle read from the place it checks" shape
  ([Can this case pass without proving anything?](../../test-planner/SKILL.md#can-this-case-pass-without-proving-anything)):
  `blocker`, because the case passes whenever the system agrees with itself. File it under `oracle`,
  not `vacuous-pass`.
- **Legitimate derived oracles are no finding:** a labelled baseline from an earlier version, or a
  requirement that keeps behaviour "as today", cited
  ([Step 4](../../test-planner/SKILL.md#step-4--ground-every-expected-result-in-a-cited-id)).
- **No stated origin** for a computed or state-dependent value, where neither the case nor its cited
  requirement shows where the value comes from: `major`, a lesser finding than a self-referential
  oracle. Static text and navigation need no origin beyond their requirement.
- **Another system's data** is an independent oracle only if that system computed the value itself;
  a copy of what this system wrote is the same place.
- **A formula inferred from stored data** is never an oracle (Domain facts, below).

Calibration: "Expected: the due date equals the value in the loans table's due_date column", for a
case that verifies the date written to that column, is a `blocker`. Propose the date computed
from the loan before the renewal (a due date of 1 December plus a 14-day period makes 15 December),
each value cited. "The expected result is unclear" is not a finding.

### Can the data tell the right rule from a plausible wrong one? (data)

For a case on a calculation, rounding, precedence, a boundary or a state, name a plausible wrong rule
(from the requirement's wording, an earlier version, or a common slip) and check that the case's
data gives it a different result, as
[Discriminating Data](../../test-planner/references/design-techniques.md#discriminating-data)
describes. Data on which both rules agree is a `blocker`: the case passes on broken code. Propose
data that separates them, each value cited; offer the "must not be" line as the team's choice, a
house item, never a requirement of another team's format. Navigation and static text need no
wrong-rule analysis.

Calibration: the rule "show the average rating to one decimal, rounding half up". Name the
plausible wrong rules first: half to even, truncation and always rounding up. Ratings of 4, 4, 5, 4
and 4 average 4.2, shown as 4.2 under the right rule and under every wrong one, so the case cannot
catch any of them: `blocker`. No single set of ratings separates the right rule from all three, so
propose one input on each side of it, each value computed:

| Ratings | Average | Half up (right) | Half to even | Truncation | Always up |
|---|---|---|---|---|---|
| 4, 4, 5, 4, 4 | 4.200 | 4.2 | 4.2 | 4.2 | 4.2 |
| 4 nineteen times, 5 once | 4.050 | 4.1 | 4.0 | 4.0 | 4.1 |
| 4 seven times, 5 once | 4.125 | 4.1 | 4.1 | 4.1 | 4.2 |

4.05 lands on a tie and separates half to even and truncation; 4.125 lands just above a whole
tenth and separates always rounding up. The values are exact decimal arithmetic. Binary floating
point stores 81 divided by 20 as 4.04999999999999982, just under the tie, so an implementation
that rounds the stored value gives 4.0 for those ratings too, and the same input also catches it.

### Passes that prove nothing (vacuous-pass)

Check every shape of test-planner's list
([Can this case pass without proving anything?](../../test-planner/SKILL.md#can-this-case-pass-without-proving-anything)),
read there and never restated here, the oracle shape and the skipped-case shape excepted. Each other
shape is a `blocker`. Two forms are common in written cases:

- **A conditional step or result** where one branch passes without the behaviour ("if the
  confirmation dialog appears, click OK", where the dialog is what is under test): the case cannot
  fail deterministically.
- **A case that stops before its outcome:** it passes the step that changed and never reaches the
  result its condition names.

A permanently skipped case is not a pass: it is a parking question ([suite.md](suite.md)), graded as
the severity table says. The shape of test-planner's list that names it, a precondition that cannot
hold in the target environment, is filed under `parking`, never here.

### Currency: names follow the latest decision (currency)

Statuses, labels, messages and field or event names in a case match the current requirements and
the owner's latest answers, word for word, the relayed ones included. requirements-review's
procedure for spotting a later decision holds
([Currency](../../requirements-review/references/criteria.md#currency-a-later-decision-never-age)).
An outdated term that changes the expected outcome is a `blocker`: the case keeps testing superseded
behaviour. A renamed label with no effect on the outcome is `minor`. Check the vocabulary first: two
words for one state in two cases is a wording question before it is a contradiction.

Calibration: an owner's answer, recorded as a `verbal` row, renamed the status "On hold" to
"Paused", and the case still expects "On hold": `blocker`. A renamed section label in the same case
is `minor`.

### Preconditions and steps (preconditions, steps)

For a `concrete` case, read [Preconditions](../../test-planner/references/written-cases.md#preconditions)
and [Steps](../../test-planner/references/written-cases.md#steps) for the checks below; their layout
rules, such as numbering and the arrow form, are house. For other kinds, read only what would stop a
stranger from running the case.

- **Preconditions** hold everything the steps assume and nothing the steps do. Missing or misplaced
  preconditions, a setting that changes the outcome left unstated, data prepared inside the steps
  (a failure then cannot tell setup from behaviour), and preconditions that disagree with the steps:
  each `major`. A credential in a precondition is an `exposure`, never quoted.
- **Steps:** an unbounded wait ("wait a while, then refresh") is `major`; propose "until the status
  shows Renewed, at most N seconds", with N cited or `[UNGROUNDED]` and a question. An action hidden
  inside an expected result: `major`. Instance-bound data, a record number or a person's name that
  will not exist next month, is `major`, and a person appears by role. Where a check sits in a step,
  and whether every step has one, is never a finding on its own: testers split on it, and the kit
  requires neither.

Calibration: the expected text "Your loan has been renewed", quoted from the requirement, is no
finding. "Log in as user 4711 (a named person)" is: instance-bound data, and a person where a role
belongs.

### Granularity (granularity)

A case is one role, one precondition set and one outcome: the one-behaviour rule of
[Title](../../test-planner/references/written-cases.md#title), the only part of it that is general.
Split by mechanism, so a failure names one cause: mixed mechanisms that hide which one broke are
`major` at most. Several checks on one screen with one role and one precondition set stay one case,
and a variants block where only a parameter changes is fine. Over-splitting (cases that differ only
in data, cloned setup) is `minor`, with one parameterized case as the proposal
([Traps](../../test-planner/references/design-techniques.md#traps)).

### Test type (test-type)

An end-to-end case drives only what a real actor can do through the product
([level-assignment.md](../../test-planner/references/level-assignment.md#an-end-to-end-case-drives-what-a-real-actor-can-do)).
A contract check inside one ("send the request without the token, expect 401") gets a move
proposal, `major` at most, unless a real actor can make that request through the product. A
background case with no user interface is fine when it declares itself a system case and names what
produces its trigger. An API response as one observation layer of a journey is no finding.

### Hygiene and house checks (hygiene, house)

- **hygiene:** an undefined term or an unexplained abbreviation two testers could read differently
  (`major`), a locator that names a short-lived instance, a departure from the suite's language or
  layout (`minor`). Inconsistent wording across cases is hygiene until a contradiction is shown.
- **house:** only with a `House standard`, citing the kit's section or the team's rule in `Rule`,
  and with the team rule's own severity. A title against the pattern, an id or a tag in a title,
  numbering, the line order of expected results, the form of evidence, a missing Postconditions
  section, layer label or "must not be" line, or any other written-cases.md rule no procedure here
  names, is house, never general.

### Exposure (exposure)

A credential, a token, an end user's personal data or a production record in a case or a source is
an `exposure` finding: `major`, anchored `field` with its location (`RC-4 preconditions, item 2`),
never quoted, on the discussion agenda, asking for its removal and, for a secret, its rotation. The
report and the copy-ready text never repeat the value
([Exposure](../../requirements-review/references/criteria.md#what-each-criterion-asks-and-its-usual-false-positive)).

### Domain facts carry a confirmation status

A domain fact the review relies on (a formula, the meaning of a stored field, a known-benign signal)
is either confirmed, by role and date, with a source row, or inferred, from a named observation. An
inferred fact only raises a question to the domain expert: it never grounds an expected value, and
never supports a finding that a case is wrong. A formula worked out from the store under test treats
current behaviour as correct, which is circular for the cases that verify that store. A team's own
checks and their known false positives live in its review-rules register (`.ai/review-rules.md`);
this skill ships no domain checklist.

### Proposals

How exact a proposal may be is in section 2 of [report-format.md](report-format.md). In short:
exact replacement text when every value in it is cited; `[UNGROUNDED]` and a question where no
source gives a value; a complete rewritten case only for an `oracle` or `data` blocker, in the shape
of [An annotated pair](../../test-planner/references/written-cases.md#an-annotated-pair); and for a
gap, only the condition, the place to observe and the target. Never put a better value into a
proposal from memory: a plausible invented value survives review exactly because it looks specific
([Step 4](../../test-planner/SKILL.md#step-4--ground-every-expected-result-in-a-cited-id)). A large
rework of a blocker case may be proposed as its own task.
