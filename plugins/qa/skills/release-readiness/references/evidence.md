# Evidence — when a result counts for this candidate

Read this at Step 5, before you judge any change or area, and whenever a run or a pull is read
again. The rows it fills are The Runs table and The Sources table in
[report-format.md](report-format.md); which evidence may support `met`, `not-fired`, `verified` or
`exercised` is the rule under The Evidence cell there, which the checker holds (R21 in
[checker.md](checker.md)).

## A run and what it counts

- **One Runs row per execution that reports its own result:** a job, a suite, a gate.
- **A run's Count counts results of one unit:** a test case's result, or one result for a gate
  that reports only its exit code (`1 of 1`, passed or failed by that code); never files, probes or
  lines, so the checker's results line sums one unit.
- **A run that reports only totals** (counts, and no result per case) has the Attempts
  `totals-only`, a cell the checker reads. It supports a criterion that reads the run as a whole,
  never a change's or an area's verdict, because totals cannot show which case reached which
  change: R21 refuses it behind `verified` and `exercised` ([checker.md](checker.md)). Its totals
  show no attempt history either, so a criterion that needs every result passed, or counts a red
  attempt, reads it as Hidden attempts below says.
- **A run with no passed result** supports nothing `met`, `not-fired`, `verified` or `exercised`:
  a run of skips, of `unknown` or `not-run` statuses, or of no result at all (`0 of 0`) shows
  nothing passing, and R21 refuses it (`RUN-<n>: no passed result`).

## Binding to the candidate

A result is evidence about the build it ran on. The same version label, the same revision or a run
inside the release window does not make another build the candidate: the same source gives another
artifact unless the build is reproducible, and the candidate is built once and promoted. Each run
takes one binding, strongest first (the `bindings` table in report-format.md):

- **`attested`** and **`recorded`** count: an attestation whose subject digest is the candidate's,
  or the candidate's identity recorded by the run (its build id or digest, or its commit where the
  release is the source itself). This floor is this skill's admissibility rule, not a parameter the
  standard must define; the profile names which identity the candidate carries, and the standard
  may require the stronger level for a criterion: one that requires `attested`, resting on a run
  only `recorded`, reads `unknown`, `input-not-provided`, with the attestation asked for.
- **A name the registry can move** (a tag, a version label) is no identity: a tag is the
  candidate's identity only as `<tag>@<digest>`, the digest read at intake, or as the bare tag
  exactly when the profile states that the registry makes its tags immutable, so that it compares
  equal to the tag a run records. A run that recorded only the tag is bound `recorded` when the
  profile states the registry's tags immutable, and otherwise by what else it recorded
  (`source-only`, `inferred` or `none`), its Notes naming the tag.
- **`source-only`** never verifies: a change whose cases passed only there is `partial` with
  `build` missing, and a criterion that needs the candidate reads `unknown`, `not-on-candidate`.
- **`inferred`** (only the environment and the time fall inside a deployment of the candidate) and
  **`none`** read `unknown`, `not-on-candidate`: a time window is a flag, never an identity.
- **A run whose own record contradicts its build** is bound `none` even when its Build equals the
  Candidate: results stamped before the candidate's build existed, or a working tree that differs
  from the candidate's revision. Its Notes name the contradiction, and the rows resting on it read
  `unknown`, `not-on-candidate`, until a person explains it: the explanation goes in the Notes, by
  role and with its record, and the run is then bound by the build it recorded. The candidate's
  build began to exist at the first record of its identity: a build record's start, or, for a
  commit identity, its committer date, which its author can set.
- **A run on a pull request's merge ref** ran on the merge result, which is another build (Binding
  `none`), unless the profile names the merge commit as the candidate.
- **A run with no recorded environment** supports no `met`, `not-fired`, `verified` or `exercised`
  row, since nearly every check depends on where it ran: the rows resting on it read `unknown`,
  `input-not-provided`, with the environment asked for. What identifies an environment (a CI job, a
  runner image, an OS and interpreter) is the profile's Environment line, and a run whose record
  shows none has the Environment `none`.
- **A re-cut candidate** is a new build even when its name is reused: compare the digest its
  identity resolves to now with the one recorded, never the name alone. Every run bound to the old
  build becomes another build's run, and the rows resting on it are judged again before export (the
  Recheck).

Evidence from an earlier candidate of the same release is another build's evidence too, and this
version of the skill never carries it over, even where the standard lets it stand outside a late
fix's reach. There the assessment is stricter than the standard. Name the standard's clause in the
Notes of each row it affects, and, when a deciding row rests on it, give three ways forward in the
pause message and the reply: the cases run on the candidate; a waiver, only where the criterion's
Waiver rule allows one (`not-waivable` and `undefined` allow none); or the approver's decision, its
reasoning kept in the approval record, which the checker prints as differing from the outcome.
Never carry it over silently, and never set a row `met`, `not-fired`, `verified` or `exercised`
on it.

## Attempts and flaky results

Read every attempt on the candidate's build, never the latest status per test.

- **A failure followed by a pass** on the same build is flaky on the candidate, never a pass: the
  change it covers is `partial` with `flaky` missing, and a criterion that counts any red attempt
  as a failure reads `not-met`. In one survey, almost half of restarted failing builds then passed,
  and flakiness also comes from how components and infrastructure interact, so a flaky result can
  be a real defect.
- **A rerun stored as another run** on the same build is a later attempt of the same case. Count
  the case once, in the flaky number of the run that holds its first failing attempt, and not again
  in a later run where it fails again: a run's flaky number counts only the cases whose first
  failure is in it. Cite both runs in the change's Evidence, and name the rerun's run id in the
  failing run's Notes. A failing run that is `final-only` has no flaky number: the change is still
  `partial` with `flaky` missing, citing both runs, and the run stays `final-only`; never rewrite
  `final-only` as `all`, since its other attempts are still not visible.
- **Setting a failing attempt aside** needs a recorded non-product cause and a named approver,
  through a waiver the standard allows ([decision.md](decision.md), Waivers). The agent never sets
  one aside, and never drops a run to decide on the rest.
- **Hidden attempts:** a tool that shows final statuses only is `Attempts: final-only`, listed as
  not checked ("attempt history not visible", never "no retries"). A criterion that needs every
  result passed, or counts a red attempt, reads `unknown`, `input-not-provided`, with an export of
  every attempt asked for, while the final statuses show no failure; a failure they show is known,
  and decides. Detecting flakiness by reruns belongs in the team's own pipeline, not in this read.

## Skips

Count skips from each result's own status, never from the harness's summary: harnesses report
skips and expected failures as non-failures by design.

- Give each skip one reason from the `skip_reasons` table; a skip with no recorded reason is
  `no-reason`, and those inside a `touched` or `reached` area are counted apart. The checker sums
  the three counts over the runs bound to the candidate: all skips, skips with no reason, and those
  inside the affected area. The ones inside the area are gaps in the changes and areas they cover,
  named in the Notes of each such row, or counted there when the run shows no ids; the rest are
  counted.
- **A known-defect skip** is an expected failure that cites its defect, which then enters the
  defect criterion through its link. **An expected failure that passed** is a question (fixed, or a
  wrong test), never a pass.
- **A tier whose results are all skipped** did not run. A tier the standard requires with no run at
  all makes its criterion `unknown`, `tier-not-run`, its Notes naming the tier. One that ran only on
  another build makes it `unknown`, `not-on-candidate`, citing that run, so the row names the run to
  repeat on the candidate. Either way `not-met` needs evidence on the candidate that fails the pass
  condition. Runs of another tier are recorded and never stand in for the required one; a run of it
  that cannot be read makes the criterion `unknown` with the pull's reason. The tier a criterion
  reads is the standard's, and the queries that select each tier's runs are the profile's: this
  skill imposes none. What smoke and sanity sets mean is test-planner's
  ([Smoke and sanity](../../test-planner/references/level-assignment.md#smoke-and-sanity)); whether
  a smoke run is an exit criterion is the standard's.

## Quarantine and admissible tests

- **A quarantined or disabled test is no evidence about the candidate.** Inside the affected area
  it is a gap, listed in its change's or area's Notes with its owner, since when, and its linked
  defect; an area covered only by quarantined tests is not exercised. Many disabled tests are never
  brought back, which is why it stays visible.
- **Admissible tests** are current, deterministic on the candidate, and ran on its build and
  environment. A case the team flags as never re-verified, or as needing an update, does not
  certify the candidate: count it as test-asset debt in a `later` entry.

## Two classes of flag

- **Deterministic flags are facts,** and hold the rows they touch until a person resolves them: a
  declared total that differs from the results read (the pull is `short`, its rows `unknown`); a
  build not recorded (Binding `none`, its rows `unknown`, `not-on-candidate`); an environment not
  recorded (its rows `unknown`, `input-not-provided`, the environment asked for); results stamped
  before the candidate's build existed (another build's run until a person explains it: Binding
  `none`, the contradiction in Notes); several attempts on one build with the last one green
  (flaky: the change `partial`, and `not-met` where any red attempt counts as a failure, since a
  known failure is never softened to unknown).
- **Threshold heuristics are signals,** report-only until the maintainers rule otherwise: a high
  skip share with no failure, a tier much shorter than its recent runs, manual results stamped
  seconds apart (a question asking for the source run, never a finding of copying: bulk imports
  exist). Their thresholds live in the profile, labelled uncalibrated; a missing one makes the
  signal `not-evaluated`. They go in the Signals section, and the checker never lets them move the
  outcome.

## Pulls and the known-item control

A pull is complete only when the requested window covers the candidate's window within the
source's retention, and its pages reached their declared end with the received count equal to the
declared total. A pull that declares no total is complete when its pages reached their end or the
person confirmed the export whole: its Count reads `<received> of none`, and its Notes say which. A
results export capped at a page size is a short pull, so "all passed" never rests on a capped read.
Anything less reads `short`, `beyond-retention` or `could-not-read`, with the received count against
the declared one in its Count cell, and every row resting on it reads `unknown` with the matching
reason.

**A zero counts only after the probe was shown able to see.** A zero that supports a criterion (no
open blocking defect, no waiver for this candidate) is counted from the records of a pull wider
than that zero: the query without the filter that would produce it (every state of the blocking
priorities, or every waiver in the store), which returns among its records an item known to match
the rest of its filter, such as a closed defect of a blocking priority: its Control is `returned`.
A query filtered to the zero itself can return a known item only by failing the criterion. Without
that, its zero is "could not see", never "nothing there", and every row resting on it reads
`unknown`, `control-not-returned`
(A zero with no denominator, `references/reading-gate-output.md` in the `post-task-review` skill).
For that reason a query is recorded as a pull: its `query:` row is read as a pull whatever its
Use, so its Count and its Control are required (R10), and a list of records a criterion rests on,
pasted, exported to a file or copied from a page, takes the Use of the pull it stands for,
since under a document's Use its zero would count with no control.

## Defects

- **Open defects block as the standard says,** counted only from a complete pull with its control
  returned, and cited by id and by priority as read.
- **This release's defect areas are hot spots:** their retests, and a rerun of the journey steps
  they affect, must have run on the candidate's build. A hot spot raises Likelihood as the
  critical-journeys register says.
- **A merged change without a list of its open faults** (Core's `post-task-review` skill,
  `references/open-faults.md`) is a source nobody read: its row says so, unless the change is older than
  the team's first list or no user can meet it. A list that is there is read like any source, and each row
  still open is a known fault of this release.
- **No defect-density threshold ships, and no defect count is compared across releases as a
  verdict:** whether pre-release faults predict post-release ones is mixed across studies, and
  counts are easily misread. A production-defect query is context only.

## Coverage claims

- **A change is verified only when a result reaches the outcome it exists for,** not the step that
  was edited: a pass that stops before it is `partial` with `goal` missing, the shape test-planner
  names "A case that stops before its outcome"
  ([its Step 4](../../test-planner/SKILL.md#can-this-case-pass-without-proving-anything)). The fix
  verification recipe's Confirm line asks the same
  ([7. The fix verification recipe](../../test-planner/references/artifact-levels.md#7-the-fix-verification-recipe-level-1)).
- **The change set gives the scope, never the expected result:** an expected result comes from the
  requirements, because one read from the change is circular
  ([Step 4](../../test-planner/SKILL.md#step-4--ground-every-expected-result-in-a-cited-id)).
- **A pass at the user interface alone is journey evidence:** an interface criterion stays `unknown`
  until a passed case also checks the interface's response and its downstream state (stored data,
  emitted events).
- **The commonly missed conditions** are the release-time probe of an affected area: whether a
  passed admissible result on the candidate reached each one
  ([Commonly missed conditions](../../test-planner/references/design-techniques.md#commonly-missed-conditions)).
- **A coverage figure is never a verdict:** coverage correlates only weakly with a suite's
  effectiveness once its size is controlled. Counts read "n of m", never a percentage.

## The plan is not evidence

test-planner's plan is a build-time document, kept or deleted as the team records, and the tests
are the truth ([State Contract](../../test-planner/SKILL.md#state-contract)). Read the durable
traces the team's tools hold, never the plan, and ask at intake where the lighter levels left
theirs. Each verification method reaches release time as something different
([Step 5](../../test-planner/SKILL.md#step-5--assign-a-verification-method-not-just-a-level)):

- `automated`: results in a run, bound to the candidate.
- `manual`: a recorded manual run or a signed checklist with its Verified on line naming the
  candidate's build and the environment. A checklist is recorded as a Runs row: its items as
  results, the build and the environment from its Verified on line, and Attempts `final-only`
  unless its reruns are recorded. A walk through everything people see that changed since the last
  release, on the candidate's build, is such a run once each place stands in it with its result.
- `observability`: an `after-release` entry that names the metric and its window, never a
  substitute for a result.
- `accepted-unverified`: counts only through a waiver read from the waiver store, or a no-test
  label read as one (The verdicts of changes and areas), recorded by the role the standard names,
  with every cell a waiver needs for this candidate ([decision.md](decision.md), Waivers); the
  plan's Non-Coverage row is never read. Without such a waiver the change is `not-verified`, and a
  posted acceptance is cited in its Notes.

## The verdicts of changes and areas

Write them last, from the runs and pulls as read:

- **A change** is `verified` when an admissible passed result reaches its outcome at the depth its
  risk needs; `partial` when admissible results pass and something it needs is not reached, the
  Missing cell naming it; `not-verified` when no case ran on it, every case was skipped, or only
  quarantined cases cover it; `unknown` when the evidence cannot show which, with its reason.
- **A change with nothing to test** (documentation, comments, a pipeline file) is `not-verified`
  like any change no case ran on, and an unrelated run is never cited as its evidence: the checker
  cannot see that a run did not reach a change. Whether a criterion covers such changes is the
  standard's choice. When its pass condition leaves a class of change out, its Evidence cites none
  of those rows, nor an area only they touch, and its Notes name the clause. When it covers them, a
  no-test label the team keeps on the change or its item is a waiver of that change's row only
  (Covers `EC-<n>; CH-<m>`), since a row records a waiver as read: a label whose Covers names no
  `CH-` id is a form problem (R12), and an area only such changes touch is judged like any other.
  The Waivers table holds a row for the label, and that row's Record cites the Sources row the
  label was read from, as `S-<n>, label on <key>`: the `items` row when labels sit on items,
  otherwise an `other` row. The label counts only when its record holds every cell a waiver needs
  ([decision.md](decision.md), Waivers): a label with only a closed reason, an approver role and a
  scope is an incomplete waiver. Without a complete one the change stays a gap, and the
  before-release entry asks the approver to record a complete waiver, or, where the Waiver rule is
  `not-waivable` or `undefined`, asks the standard's owner whether the criterion covers such
  changes.
- **An area** is `exercised` by a passed admissible result on the candidate, whatever the verdicts
  of the changes that touch it: change verdicts judge goals, and area verdicts judge blast radius.
  A touched area no passed result exercises stays open even when every change touching it is
  verified. A `step` row needs a passed admissible result for every check test-planner's floor
  names for its touch: one missing makes it `not-exercised`, and one whose run is short,
  unreadable or not on the candidate makes it `unknown` with that reason
  ([membership-impact.md](membership-impact.md), Critical journeys).
- **Every number** says where it comes from, what it counts and its unit, and names its run or pull
  and its build; the counts people read are the checker's. A threshold the standard states is read
  for its unit, scale, bound and rate, as requirements-review's number hygiene reads any number
  ([The four tester questions and number hygiene](../../requirements-review/references/criteria.md#the-four-tester-questions-and-number-hygiene-testability)).
