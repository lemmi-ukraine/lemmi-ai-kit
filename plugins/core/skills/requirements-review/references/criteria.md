# Criteria — applying the named criteria, each through a procedure

Read this at Step 3, before the criteria pass, and again whenever you cannot tell whether something
is a finding.

Contents:

- How the pass works
- The criteria, with what each criterion asks and its usual false positive
- Severity
- Focus by level
- Procedures: the linguistic screen, then two readings; the four tester questions and number
  hygiene; decision and state tables; the operation sweep; the failure and boundary sweep;
  non-functional demands in proportion; currency; traceability and scope across levels; the set
  pass; validation questions
- plan-critic's requirements rows, used by reference

## How the pass works

The base pass is the criteria table below, and every row is applied through a named procedure: a
sweep, a written table, two written readings, a read-back. Never apply a criterion by asking it as
a question of the whole text ("are these requirements complete and clear?"): generic checklist
questions do no better than reading without one, because they give no way to answer them, while a
procedure run over each object, condition and event finds the omissions a reader does not notice.

Run the pass twice:

1. **Over each requirement**, starting where the item's level points (Focus by level, below), then
   where its change type points (the focus-by-change-type table in
   [design-techniques.md](../../test-planner/references/design-techniques.md)). An item with no
   numbered requirements or acceptance criteria, such as a concept, has as its requirements each
   statement of behaviour it makes (a rule, a flow, a goal, a hypothesis): apply the procedures to
   each, and cite it in `Source` by its section.
2. **Over the set**: the same fact stated in several places, one term per concept, the parent's
   scope against its children's, the goal against everything stated (The set pass, below).

A screen hit, a sweep question or an empty table cell is a candidate, not a finding. It becomes a
finding only when its procedure holds up: a second reading you can write down, a row with no stated
outcome, an operation the change actually touches. Expect most candidates to fall away, and expect
some noise among the findings that remain: the person declines it at the gate, and the declines per
criterion are how these criteria get tuned.

One problem is one finding, however many procedures it trips. A quality word with no measure
("quickly") is filed once: under unambiguity when you can write two readings of it, otherwise
under testability, and never again as a missing non-functional target (Non-functional demands in
proportion, below).

A large item can still yield dozens of findings, and each costs the person a decision, which
invites the rubber-stamping the gate is built against. So minor points under one criterion about
one section of the main item, with one anchor type, may share one `minor` finding: one numbered
question per point in `Ask`, and each point's place in `Source`, with its quote in `Quote` or,
for a gap, its place in `Belongs`; in an unambiguity finding, the readings go in order, A and B
for the first point, C and D for the next. The person decides the group once, as the failure and
boundary sweep groups an item's branches of low consequence. A blocker or major point is never
grouped, and there is no cap on the number of findings.

What the text settles produces a finding about the text. What only a stakeholder can settle
produces a question to that role, with the evidence that raised the doubt, never a verdict.

## The criteria

The Confirms column is the default addressee. When Step 1's answer names someone else as the one
who answers, the addressee is the role key of whoever the person named: wording questions go to
`product-owner` when the product owner writes and keeps the text. The roles table's keys never
change.

<!-- vocabulary: criteria -->
| Key | Standard term | Settled by | Confirms | Procedure |
|---|---|---|---|---|
| `completeness` | complete, for each requirement and for the set | text | `analyst` | The level's focus list, the operation sweep, the failure and boundary sweep, coverage of a written table |
| `consistency` | consistent, a property of the set | text | `product-owner` | Compare every fact stated twice; one term per concept; disjointness of a written table |
| `unambiguity` | unambiguous | text | `analyst` | The linguistic screen, then two written readings |
| `testability` | verifiable | text | `analyst` | The four tester questions; number hygiene |
| `atomicity` | singular | text | `analyst` | Read each "and" and "or" for parts that pass or fail apart |
| `traceability` | derivation and flow-down between levels | text | `product-owner` | Trace each item up to its parent or decision, and each parent scope item down to a child |
| `currency` | a house criterion on the attributes status, date of last change and version | text | `product-owner` | Compare later comments, newer versions and agreements with the authoritative text |
| `correctness` | correct, with necessary and appropriate (free of an unneeded solution) | role | `domain-expert` | Read back: "we read X as Y; source Z says W; is X as intended?" |
| `feasibility` | feasible | role | `developer` | List what the requirement depends on that the team does not control |
| `prioritization` | a house criterion on the attribute priority | role | `product-owner` | Where scope items compete, check that their order is stated |
| `exposure` | not a quality criterion: a secret or an end user's personal data written into a source | text | `source-owner` | Note where it sits while reading; never quote it |

The standard terms are those of the requirements-engineering standard 29148 (its characteristics
of individual requirements and of a set) and of a widely used guide to writing requirements that
keeps the same names. Currency and prioritization are characteristics in neither:
they are the attributes version, date and priority turned into checks, and they are labelled as
house criteria so nobody cites the standard for them. Modifiability is not checked on its own,
because its symptom, one requirement stated in several places, is a consistency finding.

The checker holds the Settled by column: a finding under a `role` criterion must take the form
`question`.

### What each criterion asks, and its usual false positive

- **Completeness.** Is everything the downstream work needs stated somewhere, or explicitly out of
  scope? False positive: asking for an operation, a state or a non-functional target the change
  does not touch. While any register row was not read in full (`partial`, `title-only`,
  `not-opened`, `could-not-read`), a gap says "no source read states", never "no source states".
  Bad: "Refund rules are incomplete." Good: absent after criterion 3 of `ticket:ABC-123`: "No
  source read states the outcome of a partial refund. Which amount is returned, and what does the
  customer see?"
- **Consistency.** Is each fact the same wherever it is stated? False positive: a child item that
  narrows its parent and says so; two wordings with one meaning.
  Bad: "Criterion 3 is wrong; use the page." Good: one finding quoting criterion 3 ("within 24
  hours") and section 2 of the refund page, version 12 ("within 2 working days"): "Which is
  current, and who decides?"
- **Unambiguity.** Would two readers build the same thing? False positive: vague words inside a
  rationale clause ("so that customers trust us"), and a quality word whose measure is given
  elsewhere in the same source.
  Bad: "Vague word: immediately." Good: "'The balance is updated immediately' reads as A: before
  the payment response returns; B: within some seconds, by a background job. Which is meant, and
  if B, what is the bound?"
- **Testability.** Can a test tell pass from fail from what is written? Models flag this criterion
  far more often than people do (in one published comparison, more than any criterion but
  atomicity), so a finding names the check that cannot be written, not the word that looks vague.
  False positives: a criterion that keeps current behaviour and names the test or document that
  pins it; a quality target on an area below the criticality bar, where words, an example or a
  reference system is enough (Non-functional demands in proportion, below).
  Bad: "Not testable." Good: "'The export finishes quickly' gives a test nothing to compare: is 'no
  slower than the current export' enough, or is there a time for a stated number of rows?"
- **Atomicity.** Does one statement hold parts that could pass or fail separately? False positive:
  an "and" that names one feature ("drag and drop", "terms and conditions"). Flags raised on
  conjunctions alone were right about half the time in a published study, so an "and" is a reason
  to read, not a finding.
- **Traceability.** Does each item trace to the scope or decision it serves, and is each scope item
  of a parent covered below it? False positive: a link the team keeps elsewhere and the person
  confirmed at intake.
- **Currency.** Does the authoritative text reflect the latest decision? Never flag a source for
  being old: a stable page is not wrong because nobody edited it.
  Bad: "The page was last edited long ago." Good: "The owner's comment of 2026-11-20 on
  `ticket:ABC-123` sets the limit at 50 items; criterion 4 still says 20. Update the criterion, or
  confirm that 20 stands?"
- **Correctness.** Is this the right requirement, needed, and free of a solution nobody asked for?
  Only a stakeholder can say. False positive: the reviewer's preference stated as an error.
  Bad: "Criterion 2 is incorrect." Good, to the domain expert: "We read criterion 2 as excluding
  archived accounts; section 4 of the accounts page includes them. Is criterion 2 as intended?"
- **Feasibility.** Can it be built as stated? Ask the developer when the requirement depends on
  another team, an external service or data that does not exist yet, or conflicts with behaviour
  documented elsewhere. False positive: "this looks hard".
- **Prioritization.** Where the item or its children compete for scope or time, is their order
  stated? False positive: asking for priorities on a single small story.
- **Exposure.** A credential, token or an end user's personal data written into a requirement
  source. It is a finding of its own, located by its source and section, never quoted, routed to
  the discussion agenda (the person tells the owner directly and asks for the value to be removed,
  and a secret also rotated; personal data has nothing to rotate), and it says nothing that would
  help someone find the value.

## Severity

Severity is the consequence for the activity that uses the requirement next, not how bad the
wording looks. That activity is the one Step 1's classification names and the person confirms
([collection.md](collection.md)), recorded as the Review header's `Next activity`: for a draft
whose next step is a discussion, it may be that discussion rather than the development or test
design further on, and every severity follows from the choice. The definitions below hold for any
next activity: a question without which a discussion cannot reach the decision it is held for is a
`blocker`, and one that leaves a real chance of settling the wrong thing is `major`. The keys are
the kit's severity names, used as vocabulary only and defined here by consequence. The
review-rules register the kit seeds as `.ai/review-rules.md` treats Question as a severity for code
review; here Question is a form, and a question's severity follows its consequence like any other
finding's.

<!-- vocabulary: severities -->
| Key | Consequence for the downstream activity | Typical cases |
|---|---|---|
| `blocker` | The activity (planning, design, development, test design, estimation, acceptance, or a discussion of a draft) cannot reach its purpose without an answer, whether that is to start, decide, estimate or accept, or would have to guess the outcome the item exists for | No acceptance criteria; two requirements that cannot both hold on the key outcome; the key outcome stated nowhere |
| `major` | The activity can go ahead, but there is a real chance it produces the wrong result: building, testing, deciding or estimating the wrong thing | A contradiction on a secondary value; a missing important branch; a touched critical step whose behaviour is not described |
| `minor` | A reader or whoever does the activity would settle it with little risk, or it has no effect on the activity's result | Vague wording with one sensible reading; a missing negative case of low consequence; terminology |

- **A Blocker names what it blocks** in its `Blocks` field: the activity and the consequence, as
  "test design: no expected result can be written for a partial refund". Bad: "Blocker: unclear
  wording".
- **An exposure finding is always `major`,** for a secret and for personal data alike. It stops no
  downstream activity, so it is never a `blocker`, and either left in a page is never `minor`; the
  checker holds this.
- **A team used to four levels** maps Blocker to `blocker`, High to `major`, and Medium and Low to
  `minor`.
- **A registered critical step sets a floor, not a raise.** A finding whose answer would change the
  behaviour of a step the item touches (direct, indirect or unknown in the header's Critical
  steps) is at least `major`, and carries that step in its `Step` field; the checker holds the
  floor. A finding that would not change the step's behaviour, such as a typo in its label, keeps
  its own severity: raising everything near a critical step teaches authors to ignore severity.
- **The probe's ranks** (serious, moderate, minor) are mapped at merge time by these same
  definitions: [probe.md](probe.md).
- **Arguing about a severity costs more than it saves.** Pick by the definition, write the
  consequence, and let the person change it at the gate.

## Focus by level

Classify the item from its content, not from the tracker's label: a "story" that only lists
technical fields reads as a task, and an "epic" with one deliverable reads as a story. Show the
classification in Step 1's message for the person to correct.

<!-- vocabulary: levels -->
| Key | Look first at | Typical blocker |
|---|---|---|
| `epic` | The goal, scope and boundaries; whether each scope item is covered by a child; dependencies on other teams; whether the children agree with the epic and with each other | A stated scope item that no child covers, or a goal with no observable outcome |
| `story` | The acceptance criteria; the user's scenarios, negative cases included; roles and permissions; agreement with the pages it links; a story carrying many rules or many open questions may be offered a split, as a `proposal` to the product owner | No acceptance criteria, or the outcome the story exists for stated nowhere |
| `task` | Inputs and outputs; contract fields with their formats and allowed values; how the result is observed | A field with no format, or no way to see that the task worked |
| `bug` | Steps to reproduce, the environment and the data; an expected behaviour that is stated and not in dispute | No reproduction steps, or two sources expecting different behaviour |
| `document` | A specification, or a concept or brief written elsewhere: its sections against each other; its actors and terms; the flows that cross several steps; for a concept with no acceptance criteria, whether each goal or hypothesis says how it will be judged | A flow whose end state is stated nowhere, or a goal with no observable outcome |

Across levels, requirements flow down. A child may narrow its parent's scope when it says so; one
that narrows or widens it silently is a traceability finding.

## Procedures

### The linguistic screen, then two readings (unambiguity)

Use the screen as a prompt, never as the verdict. Look for:

- quality words with no measure or no reference point: fast, easy, timely, optimal, as needed,
  immediately;
- statements with no actor or no trigger, passive voice above all ("the data is updated"): the
  actor is what the passive hides;
- quantities and references left open: "some fields", "the relevant statuses", "as now" with no
  test or document that pins the current behaviour;
- terms and abbreviations nobody defines, and two names for one concept;
- scope words: what "all", "each", "any" or "a" covers; where "only", "also" or "even" sits;
  whether "and" or "or" binds first; a "this" with no clear referent; an "otherwise" after several
  conditions;
- bounds: whether a minimum or maximum is included; "by" against "until"; a date with no time zone;
  a number with no unit;
- loopholes ("if possible", "where appropriate"), superlatives, comparatives with no baseline,
  negative statements.

For each hit, write reading A and reading B and the question that tells them apart, in the
finding's `Readings` field. If you cannot write a second reading, it is not a finding. Skip
rationale clauses. Ambiguity that comes from missing domain detail does not show on a screen at
all: a reader resolves it without noticing, so domain doubts go to the probe or to the owner as
questions. A clean screen is not evidence of clarity. The kit's own phrasing of these rules for
its specs is the ambiguity row of
[dor-tables.md](../../plan-critic/references/dor-tables.md) and the last bullet of the Declarative
Style Rules in [requirements-guide.md](../../spec-driven-dev/references/requirements-guide.md).

### The four tester questions and number hygiene (testability)

For each requirement, imagine the test and ask:

1. Is there enough information to identify the item under test and its pass criteria?
2. Would another requirement make a similar test give a contradictory result?
3. Would the test yield the right value, in the right unit?
4. Could the implementer read the requirement another way?

For every number: its unit, its scale, whether the bound itself is allowed, the rate it applies
over, and for dates and times the time zone and whether the end day is included. "Timeout 30"
leaves the unit and the bound open; "until 1 June" leaves the zone and the day open.

### Decision and state tables (completeness, consistency)

Write a table when two or more conditions interact, when an item has a status field, or when the
behaviour depends on earlier events (the Selection table of
[design-techniques.md](../../test-planner/references/design-techniques.md) decides, and its
first question is first on purpose). Write it into the finding's `Table` field: a table kept in the
head does not survive the growth in rows, and a written one makes both checks mechanical.

- **Coverage.** Every row has a stated outcome, cited. An empty outcome is one question per
  uncovered row, often a missing "otherwise".
- **Disjointness.** No row gets two outcomes from two rules. A row that does is one question per
  conflicting pair.
- **Order.** When rows collapse only if one check comes before another (permission before lock
  state), and no source states the order, the order is a question: it is observable behaviour.
- **States.** States against events; each empty cell asks three things: is the event allowed or
  refused there, who triggers it, and what the user sees.
- **Size.** When the rows explode, use a minimized or risk-based table and say which rows were
  merged and why.

One table is one finding, whose `Ask` holds one numbered question per open row: an uncovered row,
a conflicting pair, an empty cell. The worked example under the `Table` field in
[report-format.md](report-format.md) shows the shape, and how the table's lines are indented so
they stay inside the field.

Never write the missing outcome in as if the source stated it. A sensible answer you know goes in
`Proposal`, as an option for the owner.

### The operation sweep (completeness)

For each business object the change creates, or whose lifecycle or states it changes, check that
create, read, update, delete or deactivate, and list (filters, sorting, paging) are each specified
or declared out of scope; "existing behaviour unchanged" is a valid answer. An operation neither
specified nor excluded is a question or a proposal, never added scope. Do not sweep objects the
change only reads, and do not ask for paging on a list the change does not touch. The kit states
the same sweep for its own specs in its operation-sweep row of
[dor-tables.md](../../plan-critic/references/dor-tables.md).

### The failure and boundary sweep (completeness)

On the risky items (rules, money, states, integrations, bulk processing), run the adversarial
protocol, its further branches and its limit check from
[requirements-guide.md](../../spec-driven-dev/references/requirements-guide.md) (Adversarial
Scenario Generation Protocol): unauthorized actor, bad input, an unavailable dependency or AI
model (and a model's unexpected output, where the item involves one), concurrent request, dropped
connection, duplicates and replays, forbidden states and expired timers, what each consumer
observes, and every limit at its value and just past it. A case with no answer in any source is a
candidate; "not applicable" is a valid answer. It becomes a finding when the item can reach the
case and design or test design must state its outcome. An item's unanswered branches of low
consequence go into one `minor` finding that lists them, one question each.

### Non-functional demands in proportion (completeness)

First ask whether an area applies to this change at all: permissions and roles, data volume,
processing time, audit and logging, personal data. Ask for a number only above a criticality bar:
the change touches a registered critical step, or its failure would match a High impact anchor in
section 3 of [artifact-levels.md](../../test-planner/references/artifact-levels.md) (money, wrong
data shown, exposed data, a group of users unable to work), or it processes data in bulk. When you
ask, offer the representations a requirement can take: left out on purpose, described in words,
given by example, compared with a reference system ("no slower than the current import"), partly
quantified, fully quantified. A label's wording needs no service level; a new bulk import of
customer records needs questions on volume, time budget and audit.

When the text says another source covers an area (a metrics page, a capacity document) and that
source was not read in full, do not ask for the area's numbers: list the area under Not checked,
naming the source ("data volumes: S-6, the capacity page, could not be read"). The intake asked
for a file or a paste only of a source that could not be read. Nobody has asked yet for one read
in part, by title only or not opened: ask the person for it now, or say in that Not checked item
that nobody asked for it.

This qualifies plan-critic's quantifiable-targets row in
[dor-tables.md](../../plan-critic/references/dor-tables.md) for requirements written by others:
that row suits the kit's own specs, while demanding a number on every change costs authors time
for no value.

### Currency: a later decision, never age

In a ticket, the item together with its later comments is the requirement. Read every comment on
the main item and the newer versions of linked pages, and compare them with the authoritative text
(the acceptance criteria, the specification section). A later decision that the text does not
reflect is a finding asking for an update or a confirmation; so is a decision reversed in a comment
while the old text stands. A relayed agreement that the text does not reflect is the same finding,
anchored `relayed`, and it also asks for the agreement to be written into the criteria.

### Traceability and scope across levels

For an epic, list its scope items and the child that covers each; a scope item with no child is a
finding. For a child, check that it serves its parent's scope and changes it only openly. For any
item, a requirement that cites no decision where the team expects one (a page, a meeting record) is
a question to its owner, not a defect.

### The set pass

After the requirements one by one, read the set: the same value, name and scope wherever they are
stated; a requirement stated twice with differences; one term per concept across every source; the
goal covered by what is stated. One problem in several sources is one finding listing every
reference.

### Validation questions (correctness, feasibility, prioritization)

The reviewer can verify that requirements are well formed; only stakeholders can confirm that
they describe the right system. Word every finding under these criteria as a question to the role
in the Confirms column, attach the evidence that raised it ("source X says otherwise"), and ask
whether you read it correctly. Reading a requirement back to its author in your own words is
among the most effective ways to surface a misunderstanding, and it costs the author one answer.

## plan-critic's requirements rows, used by reference

The requirements table of [dor-tables.md](../../plan-critic/references/dor-tables.md) checks the
kit's own specs. Use its actors, adversarial-coverage, independent-test, operation-sweep, currency,
ambiguity, scope and dependencies rows as procedures here, and its quantifiable-targets row as
qualified above; its AI-behaviour row inside the failure and boundary sweep, where the item
involves an AI model; its problem-rationale row as a question to the product owner when the item
states no goal. Take the rows' questions, not their pre-assigned severities: severity here follows
Severity, above. Its format row (Given/When/Then scenarios or use cases) does not apply: a team's
own format is fine when each criterion names an observable outcome, and the testability procedure
checks that.
The rows plan-critic runs report-only while they are on trial apply here at their normal strength,
because every finding is decided by the person at the gate; findings from this skill do not count
toward plan-critic's trial.
