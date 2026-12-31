# Artifact Levels — the ticket entry

The ticket entry designs verification for one ticket: a story, a bug report, a change request or a
bare list of acceptance criteria, of any size, with or without a spec. Its rule is proportion.
Depth follows the change's risk and the time actually available, and complete coverage is not the
goal: a case written "just in case" costs the next reader the attention the risky case needed, and
an artifact too heavy for its task is the one people stop writing.

## 1. Intake: one message, three questions

Read the ticket first, so the questions can name what it leaves open. Then, before designing
anything, ask in one message the three things no written source holds:

1. **Agreements made outside the ticket**, in a call, a chat or a meeting: what was agreed, who
   agreed it (by role) and when. Each one becomes a source in its own right (Section 6).
2. **The time available** for testing this ticket.
3. **The environment** the tester will use, and whether the test data and the access the checks
   need exist there: the data store, the event or message viewer, the deployment console, an
   account for each role.

In the same message, name the sources the ticket links that you cannot read, and ask for them.
Then read the sources, from the most detailed down: the business description the ticket links to
(its documentation-portal pages), the ticket with its acceptance criteria, its parent, the items it
links, its comments and attachments, and last the agreements from the intake. Read them from the
files or pastes the tester provides, or read-only through a connector the session already has. A
source nobody provides is recorded as not opened; never fill a gap from memory.

Where the requirements were reviewed and the review's findings are still open, read the review
first: Step 1 of SKILL.md turns each open finding into a gap.

## 2. Classify in one block

Show the classification as one block before choosing a level:

```text
Change type   fix | user interface | back end | integration | configuration or flag (several may apply)
Component     <owning component>; suite <its exact name, where the project keeps a suite map>
Requirements  concrete | vague | absent                      (Section 4)
Time budget   <what the tester said>
Likelihood    Low | Med | High - <the anchor that matched>   (Section 3)
Impact        Low | Med | High - <the anchor that matched>
Band          Low | Medium | High
Critical step none registered | not touched | direct: <journey, step> | indirect: <journey, step> | unknown: <journey, step>
Environment   <where the checks run, with the test data and access they need>
Level         1 | 2 | 3 | 4 - <one-sentence reason>          (Section 4)
```

## 3. Risk: the same two scores, anchored

A ticket has no `design.md`, so score the same Likelihood and Impact its Risk Assessment uses, on
the same Low/Med/High scale, against these anchors. They make two people score one change the same
way; they are not a second risk scheme.

| Score | Impact if it fails in production | Likelihood of failing |
|---|---|---|
| High | A user's transaction or money is lost; users see wrong data; data or secrets are exposed to someone who should not see them; a group of users cannot work; a critical-journey step breaks; data is lost or corrupted | New logic; many conditions; a changed contract or schema; several components; asynchronous processing; a hot spot from the register with a defect history |
| Med | A workaround exists; part of the audience is affected; data needs manual repair | Changed logic inside one component |
| Low | Cosmetic or rare, with no effect on data | An isolated change to what is displayed |

The highest anchor that matches decides each score. Band them as Step 6 of SKILL.md does: High when
both scores are High, Low when both are Low, Medium otherwise. The anchors and the banding are the
kit's starting convention, not a standard (risk-based testing fixes no matrix): a project that weighs
risk differently writes its own in its `AGENTS.md`, as it may the level matrix below. Because this
banding puts High impact with Medium likelihood in the Medium band, a High Impact always brings its
adversarial checks, and the level is at least 2. The costly class of Core's
`post-task-review` skill (`references/open-faults.md`, section 3) lies within the High row for Impact,
which holds more: change both together.

The ticket's band picks the level. When priorities or cuts need one, each condition takes its own
band from the same anchors.

## 4. Choose the level

Four levels, lightest first. Each is a complete artifact, not a stage of a larger one.

| Level | Writes | Holds |
|---|---|---|
| 1. Fix verification | `checklist.md`, its Fix Verification section | The reproduction, the corrected outcome, a few regression checks next to the fix, and the build and environment it was verified on |
| 2. Checklist | `checklist.md` | One-line checks grouped by area, each with a concrete expected result and its source |
| 3. Checklist and technique table | `checklist.md` with its table | A checklist, plus one decision, state-transition or boundary table where the logic has more combinations than a few lines can hold. One table replaces dozens of near-identical lines |
| 4. Full written cases | `test-cases.md` | Cases written to the written-case standard ([written-cases.md](written-cases.md)) |

In ISTQB's terms, level 1 is confirmation testing plus regression testing scoped by impact, and
level 2 is checklist-based testing with a low-level checklist: repeatable, and narrower than a
high-level one.

**Base level** from change type and band. The values are a starting default, not calibrated on real
runs; a project that disagrees writes its own matrix in its `AGENTS.md`.

| Change type | Low band | Medium band | High band |
|---|---|---|---|
| Fix | 1 | 1 | 2 |
| User interface | 2 | 2 | 3 |
| Back end | 2 | 3 | 4 |
| Integration | 2 | 3 | 4 |
| Configuration or flag | 2 | 2 | 3 |

Where several types apply, take the heaviest. A fix counts as a fix alone, although every fix lives
in some layer: add its layer's type only when the fix also changes behaviour beyond restoring what
was intended, such as a new field or a new rule. A configuration or flag change checks the
behaviour with the setting on, with it off, and the switch between them, at any level.

**Adjust for the time budget.** It caps the level; it never removes the floor (Section 5). Grade
the budget against the time the base level's checks take to prepare, run and report, plus one
retest of a fix: short when that does not fit, generous when it fits with time left for an
exploratory charter, medium otherwise.

- Short: level 2 at most (a starting value, not calibrated), plus at most one time-boxed
  exploratory charter on the riskiest area, since exploration pays most under time pressure. A
  touched critical step is covered by updating and rerunning its existing case; everything else the
  bands call for moves to Non-Coverage with the reason "does not fit the time budget".
- Medium: technique tables only for the riskiest groups; at level 4, full cases only for the
  riskiest conditions and one-line checks for the rest.
- Generous: add a time-boxed exploratory charter (design-techniques.md).
- If even the floor does not fit, say exactly what does not fit and who it was raised with (the
  product owner, or whoever set the deadline): under Questions in `checklist.md`, under Open Gaps in
  `test-cases.md`. Nothing is cut silently.

Estimate how long the planned checks take to run, from the steps they need, and compare that with
the budget the tester gave; say it is an estimate, and correct it in the artifact once the checks
are final.

**Priorities.** Each check is "must" (the task cannot move on without it) or "if time allows".
When more than half are "must" (a starting value, not calibrated), re-examine them: demote what the
task can move on without, but a check the band or the floor makes mandatory stays "must", and the
artifact says why the tier is large.

**Adjust for the requirements quality.** Grade what the sources give:

| Grade | The sources give | The level produces |
|---|---|---|
| Concrete | Each criterion names an observable outcome with its values | Checks and cases as written |
| Vague | Criteria exist, but values, states or outcomes are missing | Drafts: `[UNGROUNDED]` wherever a value belongs, with what to clarify and with whom, full cases kept as drafts, and a question list. Propose reviewing the requirements with their owner before the design goes further |
| Absent | No acceptance criteria | No checks and no cases: a question list, a checklist of what must be known before testing can start, and at most one exploratory charter whose output is questions and candidate conditions, judged only by implicit oracles (a crash, an error page, lost data, data shown to the wrong role). A fix with a clear reproduction is the exception and gets level 1, and a touched critical step still gets its floor, with the register's expected state as the source |

**Adjust for reuse and audience.** Checks that will be rerun as regression, run by someone other
than their author, or kept as evidence a rule requires are written as full cases (under Cases to
Write or Update), within the budget; a one-off check its own author runs may stay one line.

**Confirm before generating.** Show the classification block with the chosen level and its reason,
and wait for the tester to confirm or correct it. Generate nothing before the answer: an artifact of
the wrong weight spends the budget it was meant to protect.

## 5. The critical-step floor

When the project's `.ai/critical-journeys.md` has rows, examine every step the change could reach
and mark it `direct`, `indirect`, `not touched` or `unknown`. An unexamined step is `unknown`, never
`not touched`. Then, at every level and whatever the budget:

- **Direct** (the step's own logic changes): a full written case for the step, new or updated.
  Under a short budget, updating and rerunning the step's existing case meets this.
- **Indirect** (something the step consumes changes: data, a status, an event, a table): at least
  one check that drives the step with the changed input (the new value, status, field or event
  shape), and a rerun of its existing case, which on its own would only replay the old data.
- **Unknown**: what an indirect touch owes, until the developer who owns the change answers; the
  question goes under Questions (Open Gaps in `test-cases.md`).
- **A touched step marked `no case`**: its case is written now, or a Non-Coverage row names who
  accepted the gap. Gaps close as work passes through them.
- **Nothing touched**: the classification block says so.

A technique-table row that is High band and lies on a critical step is promoted to a full written
case; every other row stays a row.

**Update before creating.** Before writing a case, look for an existing one (the register links the
critical steps' cases; the project's suite or test management system holds the rest) and propose
updating it rather than writing a near-duplicate. A new case goes into the suite the register's
Components and Suites table names, spelled exactly; a new suite needs the register owner's approval.

**The register's owner applies its changes.** When a case is written or updated for a registered
step, hand the owner the proposed row change (journey, step, case, new expected state). Never edit
the register: a register many hands edit stops being anyone's.

## 6. Sources, agreements and conflicts

- List every source with the version or date read and its read status: fully read; partly read
  (name what was skipped); not opened; relayed by a person.
- An agreement from the intake is a source row of its own: `verbal: <who, by role>, <date>`, relayed
  by whom, and what was agreed. Ask the tester to write it back to the ticket, so it stops living in
  one person's memory, and to raise the design's open questions where the work is refined, not in
  private messages.
- Two sources that disagree are not settled here: quote both, name who decides, and keep the
  dependent checks `[UNGROUNDED]` until the answer arrives (Step 4 of SKILL.md).
- Expected results come from the requirements and their owners' answers. The code and the change
  request show what changed (components, contracts, migrations, flags), never what is right; a
  consumer of the change is never guessed: ask the developer.

## 7. The fix verification recipe (level 1)

- **Reproduce** the ticket's steps on a build without the fix, so the check is shown able to fail. A
  check that passes there too says nothing about the fix: replace it.
- **For a fault that a user sees, capture the wrong state in the running app before anything is
  changed,** and the same view after the fix, with made-up data and never a real user's. Look at what
  the person can do next in that state: a repair of the visible fault alone can leave them stuck there.
- **An older build may stand in for the unfixed one** when these commands say so, run from the
  repository's top folder. `<build commit>` is the one that the build itself reports, `<fix commit>` the first
  commit of the fix; a tag or a version proves neither.

  ```bash
  git merge-base --is-ancestor <fix commit> <build commit>
  git ls-files -- <paths>
  git diff --name-only <build commit> <fix commit>~1 -- <paths>
  ```

  The first has to end with exit code 1: the fix is not in that build (0: it is; 128: a commit is not
  known here). `<paths>` are the page, data and settings that the check reads and the files that the fix
  changed: the second has to list each of them, because a mistyped path is silent in the third. The third
  has to print nothing: the build holds them as they were just before the fix. No such build: take the
  change back in a scratch copy and run that.
- **A visible fix with more than one row to look at:** walk the same rows on both builds, as the `change-walk` skill says
  under "For a fix, the same rows on two builds". It also says what a row means that passes on both.
- **Confirm** the outcome the problem describes, the downstream effect the fix exists for, not only
  the screen or step that was edited (the seventh shape in Step 4).
- **Regression next to the fix**: a few checks (three to five is a starting value, not calibrated),
  placed where the root cause points and on the changed code's dependents, from post-task-review's
  Step 0 dependents list where one exists.
- **Verified on**: the build or version, and the environment (the checklist's Verified on row, which
  every level fills in when its checks run).

## 8. What each level writes, and where it lives

The artifact goes in the task's spec folder, `.specs/{task-name}/`, never with the ticket key in
the folder name.

- **Levels 1 to 3** write `checklist.md` from `.ai/templates/checklist.md`. It belongs to its task
  and is kept or deleted with it.
- **Level 4** writes `test-cases.md` from `.ai/templates/test-cases.md`, each case to the written-case
  standard. Cases worth keeping live in the team's test management system: give them as copy-ready
  text, and a person enters or updates them there. That copy is the durable one; the spec folder's
  copy is kept or deleted with the task.
- **A folder that already holds the spec-driven entry's documents** gets no second case set. Add
  the ticket's conditions and cases to its `test-cases.md`, or to the inline cases of its Medium
  `test-plan.md`, citing the ticket, then rerun that document's reconciliation and present it at
  its own gate. Where the ticket needs only lighter checks, write `checklist.md` beside them.
- **The `**Ticket:**` line** goes under the title of the folder's first document. With no spec
  documents there, the artifact is that document; beside a spec, the spec's first document already
  carries the line and the artifact does not repeat it.
- The skill posts nothing to the ticket tracker or the test management system. It writes the file
  and the copy-ready text; a person posts.

**Keep the light levels light.** Levels 1 and 2 should take minutes to write and to read (a
starting value, not calibrated). Longer means the level is wrong or the artifact is padded: every
check traces to a source, a risk, or a regression point the change creates.

**Which Output Contract items apply.** Items 5, 7 and 9 hold at every level, and items 1 and 4 hold
as "every check and every expected result cites its source": a criterion, a section of the ticket,
or a verbal source, which ticket criteria with no ids satisfy. Item 2 applies from level 3, where
the table names its technique; item 3 applies at level 4 to cases that will be automated; items 6
and 8 apply when an NFR is in scope or a `tasks.md` exists.
