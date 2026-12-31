---
name: test-planner
description: >
  Derive a verification plan from an approved requirements/design pair, or from a single
  ticket. Harvests test conditions from acceptance-criteria ids, expands them into grounded
  test cases using an explicit design technique, assigns each case one owning test level and
  a verification method, states deliberate non-coverage, and reconciles the result against
  the task breakdown. Runs parallel to tasks.md in the spec-driven pipeline; a ticket of any
  size gets the lightest of four artifacts its risk and time budget allow (a fix
  verification, a checklist, a checklist with a technique table, or full written cases).
  Use when the user says "test plan", "test cases", "QA step", "verification plan", or
  "what should we test". Not for running tests, for checking your own change or a small task's case, for
  reviewing the requirements themselves before design (requirements-review), for reviewing
  test cases someone already wrote (test-case-review), or for deciding whether a release
  candidate may go out (release-readiness).
argument-hint: "[task-name or ticket]"
when_to_use: >
  "write a test plan", "create test cases", "add a QA step", "verification plan",
  "what should we test", "test scenarios"; "test this ticket", "write a fix verification",
  "write a test checklist", "write manual test cases"; or automatically after design.md is
  approved in the spec-driven-dev pipeline for a Medium or Large task.
metadata:
  type: task
---

# Test Planner — verification planning from a spec or a ticket

Needs the Core plugin. `KIT_CORE_PLUGIN_ROOT` is its installed folder: in Claude Code the `installPath` of the enabled
`lemmi-ai-kit-core@lemmi` in `claude plugin list --json`, from the entry without `projectPath`, else from this project's; in
Codex the path of the `kit-setup` skill's `SKILL.md` in its list of skills, without `/skills/kit-setup/SKILL.md` at its end. Write that folder into each command in place of `${KIT_CORE_PLUGIN_ROOT}`. A page "in the `x` skill" lies in that skill's own folder.

ultrathink

## Vocabulary (read this first)

Two incompatible definitions of "test scenario" are in live industry use. This kit uses the ISTQB one. Pin it before writing anything, or the document will be misread.

| Term | Definition used here | Not this |
|---|---|---|
| **Test condition** | An item or event that *could* be verified by one or more test cases — a function, rule, quality attribute, or boundary. Answers "what must be proven". | Not a test. It has no inputs and no expected result. |
| **Test case** | Preconditions + inputs + actions + **expected result** + postconditions, derived *from* a condition. Carries a `TC-` id. | Not a restatement of the requirement. |
| **Test scenario** | A *sequence of actions for the execution of a test* — synonymous with test script / test procedure. It sits **downstream** of the case and groups several into one runnable flow. Carries a `TS-` id. | **NOT** an umbrella above test cases. That is the colloquial vendor usage and it inverts the hierarchy. |
| **Test plan** | The management wrapper: scope, levels, environments, entry/exit criteria, risk banding, non-coverage. | Not a list of tests. |

Hierarchy: **condition → case → scenario**, with the plan wrapping all three.

## When This Skill Activates

Two entries share the method below.

**The spec-driven entry** is invoked after `design.md` is approved, running **parallel to
`tasks.md`** — both derive from the same frozen requirements/design pair. Activate it for:

- Any **Medium** or **Large** task in the spec-driven pipeline
- A direct request for a test plan, test cases, or a QA step
- A feature whose acceptance criteria have never been mapped to test levels

**The ticket entry** takes one ticket, bug report or list of acceptance criteria that goes to
testing, of any size, with or without a spec: see Ticket Entry below.

Do NOT activate for:

- **Small** tasks. The first page of `post-task-review` asks for their tests, and sends a new or
  corrected written case to its own short form: follow that, not this skill. It asks nobody and
  waits for nobody. A Small change a tester must verify from its ticket takes the ticket entry.
- Documentation-only changes, and in the spec-driven pipeline pure-config changes where the design
  touches no executable code.
- Writing the tests themselves. This skill plans; it does not implement.

## Inputs and Preconditions

| Input | Required | Used for |
|---|---|---|
| `.specs/{task-name}/requirements.md` | Yes | Harvesting conditions from `AC-`/`UC-`/`NFR-` ids |
| `.specs/{task-name}/design.md` (or the design section of `spec.md`) | Yes | Component boundaries, integration points, and the Risk Assessment's Likelihood/Impact scores |
| `.specs/{task-name}/tasks.md` | No — may not exist yet | The reconciliation pass (Step 7), once it does |

These are the spec-driven entry's inputs. The ticket entry's are the ticket and the tester's intake answers (Ticket Entry, below).

**If the requirements document has no `AC-`/`NFR-` ids** — it predates the id convention —
assign them in place as a first action, report that you did, and proceed. Never invent an id that does not exist in the source, and never cite a scenario by title alone: titles get reworded and the citation dies silently.

## Pipeline by Size

A project with no `.ai/templates/` copy of a template (kit-setup's scaffold never placed one, or
placed the folder before that template shipped) reads the kit's own,
`${KIT_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/ai/templates/test-plan.md`, with `test-cases.md` and
`checklist.md` beside it, never an earlier spec as the model.

### Medium — one document

Create `.specs/{task-name}/test-plan.md` from `.ai/templates/test-plan.md`, carrying the case
table inline. Run Steps 1–7. One STOP gate.

### Large — two documents

1. `.specs/{task-name}/test-cases.md` from `.ai/templates/test-cases.md` — Steps 1–4 and 6, with
   the blind reader below. **STOP.** Present for approval.
2. `.specs/{task-name}/test-plan.md` from `.ai/templates/test-plan.md` — Steps 5 and 7, plus
   the scenarios that group the approved cases. **STOP.** Present for approval.

**The blind reader (Large only, once per spec).** Cases cannot show what they leave out, so a reader
who never sees them lists what must be proven, and you compare the two:

1. **Before you write `test-cases.md`,** put a copy of `requirements.md` alone in a new, empty
   temporary folder outside the project, and launch one fresh sub-agent, never a fork, with an explicit
   model, in the background where the host can. Give it that folder's path and no other. Paste it the
   numbered lines of [The brief](../test-case-review/references/coverage.md#the-brief), then these,
   which win where they differ: open the copy and no other file, by a command where you have no file
   tool; the ids are every `AC-`, `UC-` and `NFR-` id in it, outside its `**Ticket:**` line; look above
   all for what the requirements imply and do not say (states, order, a failed step, a second run, odd
   or hostile input, the person's own settings, what is left behind, what the person is told), and name
   whatever technique fits; when the table is done, read the copy again from its first line and add
   each condition the table lacks, marked `second reading`; then save all that these lines ask for,
   once, as `conditions.md` beside the copy, and reply with the number of conditions only, or with all
   of it where you may not write.
2. **Until it has replied, failed or been stopped, write no condition, case or test requirement to a
   file,** because a running reader can open any file that appears. Work on the other fields of
   `tasks.md` meanwhile. Ended with neither its file nor its list, it did not run: launch it once more,
   or go on. Open its file only in step 3; save a list that came as the reply at step 3's path at once,
   and, unless the cases were already written, end step 5's line with `; list seen before the cases`.
3. **When your cases are finished, and before plan-critic reads them,** save its list as
   `.specs/{task-name}/reviews/blind-conditions-<YYYY-MM-DD>.md`, delete the temporary folder, and write
   beside each condition the `TC-` ids that cover it, by the first two tables of
   [The matrix](../test-case-review/references/coverage.md#the-matrix): only what they call `covered` is
   covered. Here, unlike there, a Non-Functional Conditions row that names a metric or a manual check
   covers each `NFR-` condition it would show broken.
4. **Give each condition not covered one outcome, beside it:** add or widen a case where its Step 6
   band, from the design row that names its behaviour, calls for one; or write a Non-Coverage row, which
   may name several, and may hold one that no design row scores, as `unscored` (never one on a touched
   critical step), instead of Step 6's case and Open Gaps row; or, when the requirements do not decide
   it, an Open Gaps row. Strike one that the requirements do not support, with the reason. An unsourced
   item is never a case nor counted; where its answer would change a case, ask it in Open Gaps.
5. **Write one line under Coverage Summary and show it at the STOP:** `Blind reader: <n> conditions:
   <n> covered (<n> by a case added or widened), <n> in Non-Coverage, <n> open, <n> struck`. When it
   did not run or its file holds no condition, write `Blind reader: did not run (<reason>)`, never that
   there are no gaps.

It adds no stop, and plan-critic still reviews the cases. A resumed spec whose cases are written and
not yet approved runs it the same way; approved cases are not opened again. When the requirements
change after it read them, add `; changed since: <ids>` to the line.

## Ticket Entry — the lightest artifact that fits

A ticket that goes to testing needs verification sized to it: depth follows the change's risk and
the time actually available, never complete coverage (Anti-Patterns, last row).

1. **Intake, in one message.** Read the ticket, then ask the three things no written source holds:
   agreements made in calls or chats (who, when, what), the time available for testing, and the
   environment with its test data and access. Then read every source the ticket links.
2. **Classify in one block:** change type, owning component, requirements quality (concrete, vague
   or absent), time budget, Likelihood and Impact against the anchors, and any registered
   critical-journey step the change touches, directly or indirectly.
3. **Choose one of four levels:** fix verification, checklist, checklist plus technique table, or
   full written cases. Change type and risk give the base level; the time budget and the
   requirements quality adjust it; a touched critical step sets a floor neither adjustment lowers.
   Vague requirements give drafts, with `[UNGROUNDED]` wherever a value is missing, and
   questions; absent ones give questions, and no cases.
4. **Show the level with a one-sentence reason, and wait** for the tester to confirm or correct it
   before generating anything.
5. **Generate at that level**, applying the steps below in proportion (artifact-levels.md says
   which hold at each level): every expected result cited, every vacuous shape checked, every cut
   written down as non-coverage. Check the artifact against the Output Contract items that apply,
   then present it for the tester's approval.

The skill writes files and copy-ready text; a person posts to the ticket tracker or the test
management system. Levels, the type × risk matrix, the anchors, the adjustments, the critical-step
floor and where each artifact lives: [references/artifact-levels.md](references/artifact-levels.md)

## Step 1 — Harvest conditions (never restate)

The requirements document has already done the hard part. Its Gherkin `Scenario:` blocks, its
Use Case Exception Flows, and its adversarial-five answers (auth / malformed input / dependency
unavailable / concurrent race / dropped connection) **are** your test conditions.

Harvest them:

1. List every `AC-`, `UC-` and `NFR-` id in the requirements document, outside its `**Ticket:**`
   line: a tracker key there, such as `AC-12`, is not an id.
2. Write each as one condition heading — a short statement of what must be proven.
3. Cite the source id on the heading. A condition with no source id is either an invention or
   a genuine requirements gap; if it is a real gap, raise it rather than quietly covering it.

**Do not copy the Given/When/Then text into this document** (Anti-Patterns, first row): cite the
id, and add only what the requirement does not already carry.

**Read an open requirements review first.** When the requirements were reviewed and the review's
findings are still open (a saved plan-critic report, a review in the spec folder's `reviews/` such as
a `requirements-review-<date>.md` report, whose findings are open while undecided or approved with no
Answer, the findings of a `test-case-review-<date>.md` report addressed to `requirement-owner` and
open in the same sense, or findings the tester relays), each open finding is a known requirements gap:
list it under Open Gaps (Questions in `checklist.md`), and mark every case that depends on it
`[UNGROUNDED]` until its owner answers. A test-case-review report's other findings are about the
cases, not the requirements. A case designed over a reported defect is wrong on arrival.

## Step 2 — Expand conditions into cases, with a named technique

One condition becomes N cases. **N is not a matter of taste**: it falls out of the design technique
that fits the input's shape. Name the technique on every condition.

| Input shape | Technique | Typical case count |
|---|---|---|
| A numeric or ordered range | Equivalence Partitioning + Boundary Value Analysis | 1 per partition + 2 per boundary |
| A set of business rules that combine | Decision table | 1 per reachable rule combination |
| Behaviour that depends on prior events | State transition | 1 per valid transition + key invalid ones |
| Many independent parameters | Pairwise | 1 per covering pair, not the full cross-product |
| Unordered sets, booleans, enums | Decision table — **never** BVA | 1 per value or rule |
| A model decides: it answers, refuses, asks back or writes | Read [references/model-behaviour-cases.md](references/model-behaviour-cases.md) first: groups, pushes, runs and the bar | Several for each rule, each run several times |
| Files its authors did not write | Real-data trial before the independent verifiers; the bar (for example, no file newly failing) is set before the run, with the instrument that yields its numerator and its denominator and the unit that instrument judges | 1 run over a real sample, which hand-made fixtures cannot replace |

**A changed screen or request: before you close the list of conditions, read "Focus by change type" and
"Commonly missed conditions"** in [references/design-techniques.md](references/design-techniques.md) (awkward moves, late answers). The page
also holds the choice of technique with worked examples, the traps, a defect history as a source, and data that tells the right rule from a plausible wrong one.

## Step 3 — Assign exactly one owning level

Every case gets **one** owning level. Not two, not "all of them".

When teams do not agree the level up front, the same behaviour gets automated at every level
(Anti-Patterns, second row). **Deciding the level here, before any test is written, is the main
reason this stage exists.**

Two rules:

1. **Default downward.** Assign the lowest level that can actually prove the assertion. Moving
   a case *up* a level requires a written reason on the case; moving it *down* never does.
2. **Exclusions are stated, not implied.** When a case plausibly belongs at more than one level,
   name the levels you excluded and why — one clause is enough. Silence reads as "nobody
   considered it" to the next reader.

**The project's own testing conventions come first.** Use its level names, the seams it allows for
faking an external dependency, and its rules for waits, deadlines and required markers in the
plan, so the plan and the suite agree. Where the project ships a language pack with its own
test-type decision table, read the pack's testing conventions reference as well, but it applies
only where it matches the code under test: one written for another language never overrides the
project's own conventions. A pack that runs every behaviour test against real dependencies names
**profiles** instead of levels: default downward then means the narrowest profile that proves the
assertion. Do not hardcode any pack skill's name here; route by role, so the plan stays correct in
a project with a different language pack or none at all.

Level names, the default-downward decision tree, the exclusion phrasing and the style column:
[references/level-assignment.md](references/level-assignment.md)

## Step 4 — Ground every expected result in a cited id

**This is a hard gate, and the highest-value rule in the skill:** every case's expected result
cites the `AC-`/`UC-`/`NFR-` id or the named design contract it comes from. An expected result
with no citation is a defect in the document, not a minor omission.

The reason is specific to how these documents get written. A model asked for an expected value
will produce one that is plausible and specific and wrong — a latency figure, an error code, a
field name that reads exactly like the real one. Plausibility is precisely what makes it survive
review. The citation is the only cheap check that separates "derived from the spec" from
"generated to fill the column".

```
BAD   TC-04 | expected: responds within 200ms          ← invented; no id, no source
GOOD  TC-04 | expected: responds within 500ms (NFR-02) ← traceable, falsifiable
```

If a case genuinely needs a value the spec does not fix, that is a **requirements gap**. Mark
the case `[UNGROUNDED]`, state what is missing, and surface it at the STOP gate. Do not fill it.

Two sources that disagree on a value are a gap of the same kind: quote both, name the owner who
decides, and keep the case `[UNGROUNDED]` until the answer arrives; never pick one. Expected values
come from the requirements, the design's named contracts, a registered critical step's expected
state (`unknown` there leaves the case `[UNGROUNDED]`) and their owners' answers, never from the
code or the system's current behaviour: read the code only to learn what changed, or to find a rule
the work must mirror (next paragraph). The exception is a requirement that keeps behaviour "as
today": cite it, and the existing tests that pin it. Where another implementation of the same format or rule exists, or you think of writing one to compare, read [A second implementation](references/design-techniques.md#a-second-implementation) before you write the value or that implementation.

**A missing value can be a rule the product already has and the work must mirror:** how a label is
derived, what an empty flag means, a column's type. Before you ask anyone, search the code for that
rule at a named revision, write the reading with its file, function and revision into the
requirements or the design (a change after approval, with its `CH-` row in `overview.md`), add a claim
that has a reviewer check it against the code, and cite that document in the case, never the code.
Put to the owner, as one list, only what code cannot decide: a unit, a cut-off moment, a window, a
denominator. In one plan with 22 ungrounded cases, five readings came from the code this way, and two
readers recomputed one case's six seeds from the cited function. Give each seed one reason for its
result: one of the six blurred which half of that rule it was testing, so a mutant dropping a half can pass.

### Can this case pass without proving anything?

Ask it of every case before the gate closes. A case that passes because its precondition was
never reachable is indistinguishable from one that passes because the behaviour is correct — and
it is the shape that survives longest, because nothing ever fails.

Seven shapes to check for:

- **Empty population.** The case iterates over a set that can legitimately be empty. Add an
  assertion that the set is non-empty, and say what it is guarding.
- **A falsy expected result with more than one cause.** `None`, `False`, `[]` or "rejected" that
  two different code paths produce. Assert something that distinguishes them — an error type, a
  message, a field — or neutralize the other causes in the preconditions.
- **A precondition that cannot hold in the target environment.** The case is skipped rather than
  run. A skip is not a pass; plan to count them.
- **An absence check with no positive precondition.** "Nothing is sent" and "no error is raised"
  hold whenever nothing happens at all. Give the check a positive precondition: the handler's own
  evidence that it ran. If a precondition or a task's criterion claims what a file holds at some
  commit, open that commit's copy and quote its line, not the design's phrasing of it:
  one fact, retold from research to design to task and case, named a component the file did not name,
  so the guard could never hold and the criterion was met before any change. Each retelling read as
  accurate, and a check that ids resolve cannot see it.
- **An id-coverage check that reads a region restating the ids.** A closing paragraph or an index
  that lists every id satisfies the check whatever the bodies cite. Exclude such regions, and put
  that shape in the checker's own fixtures.
- **An oracle read from the place it checks.** The expected value is taken from the same table,
  screen or store the case verifies, so the case passes whenever the system agrees with itself.
  Take it from the triggering input, the requirement, or data another system computed itself,
  not a copy of what this one wrote.
- **A case that stops before its outcome.** It passes the step that was edited but never reaches
  the result its condition names, the downstream effect the change exists for. Extend it to that
  result, or name the case that reaches it.

Note the guard on the case itself, so nobody later removes it as redundant. Run every new checker
once where the right answer is fail before trusting its zero, and name that tree beside each checker
command in the plan. The `post-task-review` skill covers how to fire a checker at a known positive.
A red run on the base, a capture of today's behaviour, CI output: their rules are in
[references/written-cases.md](references/written-cases.md), "Cases whose evidence is a run".

## Step 5 — Assign a verification method, not just a level

A level says *where* a case runs. A method says *whether it is an automated test at all* — and
for a whole class of requirements, it must not be.

| Method | Use when | Produces |
|---|---|---|
| `automated` | The assertion is deterministic and cheap to observe in a test | A test case at the assigned level. An `automated` case whose CI job cannot block the merge also names the person who reads that job's result before the release. |
| `observability` | The assertion is about production behaviour under real load — latency percentiles, throughput, error rates | A metric, log field, or alert; no test |
| `manual` | One-off verification at release; automation cost exceeds value | A checklist item with an owner, or a written case when a person follows it step by step |
| `accepted-unverified` | The risk is accepted and stated | A row in Non-Coverage with its rationale |

**NFRs are where this earns its keep.** The requirements template demands numeric NFR targets
("under 500ms at p95"), and many projects — including any whose conventions ban performance and load
tests — have no automated home for them (Anti-Patterns, seventh row). Check the project's testing
conventions for banned test categories **before** assigning `automated` to any performance, load, or
throughput requirement; where they ban it, assign `observability` and name the metric instead. A
numeric target names the instrument that yields its number and the unit that instrument judges (one
request, one note, a pair of notes), and a ratio also names its numerator and denominator: a target
scored afterwards without them needs an instrument invented once the numbers are in.

```
BAD   NFR-01 p95 < 500ms | automated | TC-09 asserts elapsed < 500ms
      ← a latency assertion in a suite that bans performance tests; flaky, and
        the conventions require deleting it on sight
GOOD  NFR-01 p95 < 500ms | observability | metric api.request.duration, p95 alert at 500ms
      ← nothing to run in CI, and the target is actually watched where it is real
```

**A `manual` check names the branch it reaches.** Every `manual` row states which branch the
operator's action normally reaches and how often (a measured rate, or UNKNOWN). It gives one step per
branch with how to force the rare one, or says that only a test or review proves it. Never list as a
falsifier a value that the common, correct branch produces: a correct build would fail the check.

**An exploratory charter is a `manual` row too:** a mission naming the target, the resources, the
information sought and a time box, ended by a debrief. Use one where the requirements are thin or
absent, on the riskiest area when time is short, or when the budget is generous. Format:
design-techniques.md.

### Cases a person executes

A case a person runs rather than a test runner (the ticket entry's full written cases, or a
`manual` row a tester follows step by step) is written to the written-case standard: a title naming
actor, action and condition; numbered preconditions holding all setup; one action per step; and
expected results that lead with what the user sees and name the layer, the place and the exact
value. [references/written-cases.md](references/written-cases.md)

## Step 6 — State deliberate non-coverage

What you decided not to test is an output of this document, not an omission from it.

Band each condition by risk using **the Likelihood and Impact already scored in `design.md`'s
Risk Assessment table** — do not re-derive risk, and do not invent a second scoring scheme. A
condition no row scores is planned at its owning level and marked unscored, and the gap goes to Open
Gaps; never invent its score.

| Band | Coverage |
|---|---|
| High impact × High likelihood | All applicable levels; adversarial cases mandatory |
| Medium | Owning level only |
| Low × Low | Smoke coverage, or an explicit non-coverage row |

Whatever its band, a condition whose Impact is High gets its adversarial cases. Every non-covered
condition gets a row: the condition, its band, and one sentence of rationale, plus who accepted it
where the band is High or the condition is on a critical step. A reader must be able to disagree
with the decision, which means they have to be able to see it.

**A registered critical step overrides the scores.** When the project's `.ai/critical-journeys.md`
has rows, mark each step the change could reach as touched directly (its own logic changes),
indirectly (something it consumes changes: data, a status, an event, a table), not touched, or
unknown; an unexamined step is unknown. A touched step's condition is High whatever its scores, the
one exception to taking them from `design.md`. A direct touch owes a full case for the step (on the
ticket entry, a full written case), new or updated; an indirect touch owes at least one check that
drives the step with the changed input (the new value, status, field or event shape) and a rerun of
its existing case; an unknown step owes what an indirect touch owes until the developer who owns the
change answers, asked under Open Gaps. A touched step marked `no case` gets its case, or a
Non-Coverage row naming who accepted the gap. Propose register changes to its owner; never edit it.

**A cut for time is a stated cut.** When the time available cannot hold every case the bands call
for, cut from the lowest band up, and write each cut as a Non-Coverage row with the reason "does
not fit the time budget" and who it was raised with.

## Step 7 — Reconcile against tasks.md

This stage runs **parallel** to `tasks.md`, so the two documents are written without knowledge
of each other. Left alone they never meet. Reconciliation is this stage's completion gate, and
it runs in **both** directions once `tasks.md` exists:

1. **Every `TC-` has an owner.** Either an implementing task in `tasks.md`, or a named party outside
   this spec's scope. A case owned by nobody is not planned work. Count ids in the task bodies alone,
   never in a closing index that lists them all (the fifth shape in Step 4). A script that counts them
   expands each range ("TC-01 to TC-14"), reads every form that defines an id (table row, heading,
   bullet) and prints how many ids it found defined and how many cited: a script that matched literal
   ids in table rows alone called 81 of 173 cases uncited and 12 cited ids undefined, both false. A
   fresh reader recounts both, as a script blind on one side fails silently.
2. **Every task's `Test requirements` field names `TC-` ids, each with the assertion that fails today**
   and the value it gets, read from the code or a run (the expected one never is). A function not there yet: the value that a
   body answering as today would give, never "not a function". A guard: the wrong version that turns it red. Add each old test the change breaks.
3. **Re-run after any amendment.** Adding a condition, case, or task after reconciliation
   silently re-opens it — the pass was valid only for the state it ran against.
4. **Tick each acceptance criterion against the cases it cites, by name, never a task against a case
   range.** A criterion no case can fail is a missing `TC-`. Write each task's Test requirements
   from the last task whose command or function the case runs ("green at this task", plus "also
   exercised by"), with id intersection only as the cross-check. Check the routing rule itself, not
   only the id partition: for each case, the command its row runs against the task that lists it,
   read from the two documents, never from the script that wrote them; gate, manual and review cases
   go in a hand table. A change after approval that adds a test writes its case in the same edit,
   and any task text that hands work to another task writes the receiving task's criterion in the
   same edit, each receiving task grepped for it before the plan is called reconciled; when a
   criterion or ruling is added, list every reader or file a case expects to follow it and give each
   owning task the criterion in the same edit (a file no task owns gets an owning task first), and
   have a fresh reader ask of every new or changed case which task's code makes it pass. A criterion
   about what a session does names the text the session reads. A green reconcile, or an id-and-file
   census, does not show that none is missing: before the tasks gate, a builder's-eye reader for
   about every seven tasks checks them against the pinned code, each given one claim false by a
   deciding line, and the gate holds on their Blockers and Majors.

The traceability matrix records **verification status**, not just the mapping. A requirement
mapped to a case that was never written or never ran is the appearance of coverage without the
substance of it — and it reads identically to real coverage at a glance, which is what makes it
worth a column rather than a convention.

If `tasks.md` does not exist yet, say so at the STOP gate and mark the reconciliation pending.
Do not report the plan complete without it.

## Output Contract

A test-planning document is READY when all of the following hold:

1. Every condition cites a source id from the requirements document.
2. Every condition names the design technique used to expand it.
3. Every case has exactly one owning level, and any upward move carries a reason.
4. Every expected result cites an id, or is marked `[UNGROUNDED]` and surfaced.
5. No case can pass vacuously — empty populations are guarded, falsy expected results distinguish
   their cause, environment-dependent preconditions are stated, absence checks carry a positive
   precondition, id-coverage checks read the task bodies alone, each new checker command names
   the tree where it must fail, expected values come from an independent source, and every case
   reaches the outcome its condition names.
6. Every NFR has a verification method, and no banned test category is assigned `automated`.
7. Non-coverage is stated with bands and rationale, not left implicit.
8. Reconciliation against `tasks.md` is complete, or explicitly marked pending.
9. No Given/When/Then text is copied from the requirements document.
10. On a Large task, the `Blind reader:` line stands under Coverage Summary, unless the cases were
    approved before this step existed.

On the ticket entry, items 5, 7 and 9 hold at every level, and items 1 and 4 hold as "every check
and every expected result cites its source"; artifact-levels.md says when the others apply.

## Anti-Patterns

| Anti-pattern | What actually happens | Instead |
|---|---|---|
| Restating requirement scenarios as cases | Two sources of truth, nothing in the pipeline cross-checks them; the copy drifts the first time the requirement is edited | Cite the id; add inputs, level, expected value |
| A case listed at three levels | Automated at each level independently, a fat base at each tier rather than a pyramid: duplicated maintenance, slow suites and no authoritative failure | One owning level; state the exclusions |
| Proving behaviour mainly through end-to-end cases | Brittle, slow, and it hides which unit is broken | Default downward; justify upward moves |
| An invented expected value | Reads as specific and survives review; encodes a wrong assertion | The Step 4 citation gate |
| BVA on a boolean, an enum or an unordered set | Meaningless cases, since boundaries exist only where there is an order; the real rule combinations go untested | Decision table |
| A matrix maintained after the spec ships | Requirements move, cases do not: used past its purpose, it rots quietly under deadline pressure and then certifies a dead version, coverage that no longer exists | The plan is build-time only — see State Contract |
| An NFR with a performance test in a project that bans them | A test the project's own conventions forbid and require deleting on sight | `observability` + a named metric |
| A case set sized for completeness rather than risk | Nobody runs or maintains it, an artifact too heavy for its task is the one people stop writing, and the risky case drowns among low-value ones written "just in case" | Depth follows risk and the time budget; the rest is stated non-coverage |

## State Contract

- **State location:** `.specs/{task-name}/`
- **State files:** `test-cases.md` (Large, or the ticket entry's full written cases), `test-plan.md`;
  `reviews/blind-conditions-<date>.md` (Large); `checklist.md` (the ticket entry's lighter levels)
- **State transitions:** harvested → expanded → levelled → reconciled → approved (user); on the
  ticket entry, classified → level confirmed (user) → generated → approved (user)
- **Lifetime — build-time only.** These documents exist to drive test writing. Once the work
  ships, **the tests themselves are the truth**, and `initiative-cleanup` keeps or deletes the plan
  with the rest of the spec, as the team records (`references/spec-folder.md` in the `plan-critic` skill, "Shipped specs: the team's choice")
  (no record: deleted). Do not maintain it afterwards (Anti-Patterns, sixth row). If a durable
  artifact is warranted, relocate it into the test suite's own documentation, never copy it.
- **Ticket entry.** A checklist belongs to its task and is kept or deleted with it. Full written
  cases worth keeping live in the team's test management system, entered there by a person from the
  copy-ready text; the spec folder's copy is kept or deleted with the rest.
- **Not state:** `.ai/critical-journeys.md` is project-owned and outlives every spec. This skill
  reads it and proposes changes to its owner.
- **Cleanup:** owned by `initiative-cleanup`, not by this skill.
