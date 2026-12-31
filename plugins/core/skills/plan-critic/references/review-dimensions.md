# Review Dimensions — Detailed Criteria

## Dimension 1 — Security

Applies when the plan introduces: new endpoints, new auth flows, new service integrations, data writes, or external API calls.

**Auth & Access**
- Is authentication explicitly stated — not just inherited by assumption?
- Are authorization boundaries defined per operation (not just at the entry point)?
- Is authentication between services stated for every new service-to-service call, in the form the project's conventions require?
- Are internal endpoints excluded from public OpenAPI docs?

**Input & Data**
- Where does untrusted input enter the system? Is it validated before use?
- Is sensitive data masked in logs, error responses, and API payloads? In the text of an exception too: a handler logs it, and a parser, a validator or a database driver repeats in it the very input that it refused.
- Are secrets loaded through the project's own configuration mechanism — not hardcoded, and not read ad hoc inside business logic?

**Surface Area**
- Are new public endpoints accompanied by a threat model or at least a note on rate limiting?

> Automatic flag: any plan that defers security to a later phase is incomplete.

---

## Dimension 2 — Overengineering

**Abstraction Justification**
- Does each new interface, protocol, or abstraction layer have a concrete justification beyond "best practice"?
- Is an external library or service being added for functionality achievable in 5–10 lines?

**Async / Event / Distributed**
- Is async, event-driven, or distributed architecture proposed where a simple synchronous call suffices?

**YAGNI**
- Is the plan solving the stated problem — or a generalized future version of it?
- Are "nice to have" features bundled into the core implementation without acknowledgment?
- Does every requirement, task and work slice trace back to the request, or to a line of a source document that asks for it? One that does not is a proposal for the user to confirm, not scope.

> Challenge trigger: "What breaks if we remove this component?" — if nothing breaks today, justify its presence.

---

## Dimension 3 — Stability & Resilience

**Failure Modes**
- What happens when each external dependency (AI provider, DB, internal service) is unavailable?
- Is retry logic bounded — max attempts, backoff, timeout defined?
- Does the feature degrade gracefully, or does it fail completely?
- A planned wait: which measured intervals does it fall into (a poll, a timeout, the end of a session), and should it?

**Concurrency & Data Integrity**
- Are there race conditions in the proposed flow (e.g., concurrent events or messages, parallel task creation)?
- Is idempotency required and designed for where operations may be retried?
- Are DB transactions scoped correctly — not too broad (locking hot rows), not too narrow (partial writes)?

**Observability**
- Are structured logs, metrics, or traces part of the plan for new async or background flows?
- Can an on-call engineer diagnose a production failure from what this plan produces?

> Automatic flag: any external I/O with no failure handling is an incomplete plan. A stated failure
> behavior counts: a step that fails as a whole and logs the failure has failure handling and a failure
> contract. Per-part fallbacks and extra checking or corrective AI calls are themselves a Dimension 2
> finding unless a measured failure rate supports them.

---

## Dimension 4 — Impact & Affected Areas

**Breaking Changes**
- Does this modify an existing API contract (request shape, response shape, HTTP status, message or event type)?
- Are there consumers of changed interfaces outside the stated scope? (frontend, other backend features, internal clients)
- Does this change the wire format of any message or event its consumers parse? Stale-client behavior must be defined.
- Does the change say that a skill or a tool works on a host, a platform or a version? Run each of
  its commands there, the untouched ones too (`git grep -n 'gh ' -- <skill folder>`), or name what
  was not run: the older `gh api` calls of one skill went to the wrong host, past two plan reviews.
- Did another plan, whose work is not finished, promise to leave alone a file or test file that this
  one changes? Search the specs and tasks of the project and of its workspace for each file's name,
  and for its folder's (`find -H .specs tasks -maxdepth 2 -name '*.md' -exec grep -lF '<name>' {} +`).
  The search lists finished plans too. A plan is finished when the main branch holds all its work:
  read that in `git log` and `git grep`, not in the plan's status line, which goes stale; when you
  cannot tell, count it unfinished. In each unfinished plan it lists, read the "Files NOT to modify"
  entries and the requirements that promise unchanged output. A clash this document does not name is
  Major: a yes to it changes the other plan too. A paper with ten repairs named one such plan; a
  fresh reader found a second.
- Does a number that only stands for a place in a list (an enum that the language or a framework numbers, an index)
  leave the process, in a message, an interface or a stored row? One new entry in the middle changes what it means to
  everyone who reads it. The plan sends the name, or a map from name to number that a test pins. Asked of a plan that
  adds or changes such a field. Minor, report-only (trial from 2026-12-30).
- Does the plan answer the affected-area questions on the screens and roles that show or
  use the changed data, on the other screens that place a changed part and the ways to each, and on
  backward compatibility (`references/affected-area.md` in the `post-task-review` skill,
  questions 4, 5 and 7)? Minor, report-only.
- Does a plan that shows somebody a screen say for each element which part of the project's library it is built from,
  which addition the library needs, or that it is page layout? Asked of `spec.md`, of `design.md` (table "Elements of
  the Screen") and of a short plan (one line), not of `requirements.md` or `tasks.md`. Open the library's catalogue and
  look each named part up; where it is silent, the library's code decides. Major: no such table or line, a part that
  neither holds, or one whose inputs cannot show a piece that is asked for. A part that only the code holds is Minor:
  the plan says that the catalogue lacks it. `No library of screen parts: searched <where>.` answers the question, when
  the search holds. Neither can be opened from here: `not checked: <the catalogue> not available`, and no finding.

**Who Reads What Changes**
- Who reads this type? For every call from one task's code into another's, a dialog's close handler
  included, does the plan set the type the producer holds beside the signature the consumer
  declares? One design named `rename(card, name)` for a dialog whose data held an id and a name but
  no card: the builder found it, and the repair was a change to the approved design.
- Who reads this sentence? When a decision removes or rewords a claim that users see, does the plan
  name the claim and each place that shows it, grepped for its wording across all the repositories of
  the feature (templates, stubs, browser scripts, test fixtures), and mark each hit to be fixed, or
  kept with its reason? One decision named a single backend file: the claim stayed in the page's
  own template and in three test copies, and every check passed, because each read only the files the
  decision named.
- Who takes this default? When the plan switches a shared default, a model's most of all, or removes a
  settings key, does it list every caller that takes the default, each with whether it was measured,
  and every place that can still set the key, a deployment's own overrides too? A strict reader of
  settings refuses to start on a key it no longer knows.

**Database & Data Layer**
- Does this add, modify, or remove schema elements? Is there a migration?
- Is the migration reversible? Will it lock tables under production load (e.g., `ALTER TABLE` on a large table), and what bounds the wait for that lock?
- If the project's conventions require it, are queries going through repositories — not called directly from services?

**Deployment & Rollout**
- Does this require infrastructure changes not captured in the plan (env vars, secrets, Docker, cloud deployment config)?
- Is there a rollback path (migration downgrade, feature flag, old endpoint preserved), or a stated
  `none, fix forward` for a schema or data change the user is sure of?
- For a change that touches a schema, an API contract or a message or event format, or that the
  design scores High impact, is a rollback rehearsal planned, and is a production check named, with
  the signal it reads and its time window? Minor, report-only.

**Performance**
- Does this add latency or query overhead to existing hot paths (e.g., message handlers, real-time streams)?
- Are performance assumptions backed by evidence?

> Challenge trigger: "What existing behavior changes — even unintentionally?"

---

## Dimension 5 — Plan Completeness

**Definition of Done**
- Is "done" defined in verifiable, specific terms — not just "feature works"?
- Do acceptance criteria use Gherkin Given/When/Then format (for user-facing scenarios) OR Use Case format with Main Success Scenario + Exception Flows (for system/technical flows)?
- Does every Gherkin scenario or Use Case (including alternative and exception flows) map to at least one task?
  At a Large spec's design gate, with no `tasks.md` yet, it waits for the tasks gate, as the first row of the
  Design/Plan DoR table in `references/dor-tables.md` says; every other review asks it as written.
- Does every row of the spec's Documentation Impact table map to a task, or to an acceptance
  criterion of the code task? Ask it at the gate where `tasks.md` is reviewed and in every later
  full review, reading the table from the spec's `design.md`, or `spec.md` for a Medium spec. A row
  with no task is a doc update nobody makes in the same PR as the code
  (`references/human-docs.md` in the `post-task-review` skill says how the table is filled). Minor,
  report-only (trial from 2026-12-01), until real runs show how often it fires on sound specs.

**Testing Strategy**
- Are happy-path, error and edge cases included, each at the level (or profile) the project's testing conventions assign?
- Do the tests replace only what the project's testing rules let a test replace?
- Do asynchronous outcomes use bounded waits rather than fixed sleeps?
- Is every command the plan prints shown running in the state it exists for (the leak is there, the
  clone failed), in folders that the plan's own commands made? In five patches whose plans had been
  read twice, five of the nine Majors showed only there.
- Can a check that asks a reader fail? Give the reader other numbers than the text's example, one
  case whose right answer is the opposite, files that compete for attention, and raw results without
  the conclusion. Two of five plans reused the example's own figures.
- Does the plan carry the exact text of its edits? Apply them in a clone, run the tests that read
  the touched files (the whole suite only where the project calls it safe to run unattended), and
  name each test that changes. Sort the failures by the rule behind them: 138 failures behind one
  rule meant a wrong rule, not stale tests. Claim "no other test turns red" only from a run of the
  whole suite; after a smaller one, name the test files that ran.
- Does each check read the file its row speaks of? Open what the command reads before you accept the
  row: two plans gave `lint changelog`, which reads only `.ai/ai-changelog.md`, as the check of a new
  `CHANGELOG.md` entry.
- Does each acceptance check name the step after which it must hold? Read the builder's steps once in
  order, and ask at each check which files exist by then: a check on the whole set of changed files
  stood where 4 of 7 existed, so a builder told to stop at any difference would have stopped on a
  correct tree. Ask it of a single-slice plan too, which SKILL.md's Step 2.7 skips.

**Scope Hygiene**
- Is out-of-scope explicitly stated?
- Are cross-team or cross-feature dependencies confirmed — not assumed?
- Are assumptions listed? Is the plan still valid if any assumption breaks?

**Scenario Quality** *(applies when the document contains Gherkin scenarios)*
- Are scenarios declarative (behavior-focused), not imperative (UI-mechanics)?
- Is `Background` used where 2+ scenarios share preconditions, avoiding repetition?
- Are `Scenario Outlines` used instead of duplicated scenarios with different data?
- Do scenarios cover the error boundary (auth, validation, service unavailable, invalid input)?
- Are AI-specific scenarios present where the feature involves AI model interaction?
- Is terminology consistent across all scenarios (same actor names, same domain terms)?

**Use Case Quality** *(applies when the document contains Use Cases)*
- Does every Use Case have at least one Exception Flow? (happy-path-only Use Cases are incomplete)
- Are Postconditions (Failure) stated, enforcing invariants (no partial writes, error logged)?
- Is the Main Success Scenario ≤10 steps? (longer flows should be split into sub-use-cases)
- Are Alternative Flows clearly distinguished from Exception Flows? (alternatives = valid variants; exceptions = failures)
- Does the primary actor match the Actors table and clearly represent a system component (not a human user)?

> Automatic flag: "We'll figure out the details during implementation" is deferred planning, not a plan.
> Automatic flag: A Feature with only happy-path Gherkin scenarios is incomplete.
> Automatic flag: A Use Case with no Exception Flows is incomplete.

---

## Dimension 6 — Verification Coverage

**Applies only when reviewing `test-cases.md`, `test-plan.md` or the ticket entry's `checklist.md`.**
Skip entirely for every other document — the testing bullets in Dimension 5 are about the
*implementation's* tests and do not substitute for this pass. For a ticket-entry artifact
(`checklist.md`, or a level-4 `test-cases.md` written from a ticket), apply a block of this
dimension only where test-planner's `references/artifact-levels.md` ("Which Output Contract items
apply") says its item applies at that level. There, read Grounding as "every check and every
expected result cites its source" (a criterion, a section of the ticket, or a verbal source); run
the fabricated-id grep only when the folder holds a requirements document; and take risk bands from
that reference's anchors when there is no `design.md`.

**Grounding**
- Does every expected result cite the `AC-`/`UC-`/`NFR-` id or named design contract it derives
  from? An uncited expected value is a **Blocker**, not a formatting nit. A model asked to fill an
  expected-result column produces a value that is plausible, specific, and wrong — and plausibility
  is exactly the property that survives review.
- Are cases marked `[UNGROUNDED]` surfaced as open gaps rather than filled with invented values?
- Does any condition cite an id that does not exist in the requirements document? (Fabricated
  citation — Blocker. Check by grep, not by reading.)

**Vacuous passes**
- Can any case pass without proving anything? Check every shape in test-planner's Step 4 list
  ("Can this case pass without proving anything?" in
  test-planner's SKILL.md), read from that skill rather than restated
  here: two copies of the list drifted on their first change. Was each new checker command run once
  where the right answer is fail, and does the plan name that tree? A case that passes for want of a
  reachable precondition is indistinguishable from a correct one and never fails. Minor,
  report-only, for "An oracle read from the place it checks" and "A case that stops before its
  outcome" (added 2026-11-30, until real runs show how often they fire on sound plans); Major for
  every other shape in the list.

**No duplication of the requirements**
- Is any Given/When/Then text copied from `requirements.md` rather than cited? Two copies of one
  scenario diverge on the first requirement edit, and nothing cross-checks them. Flag as Major.

**Case quality** *(added 2026-11-30: each is Minor, report-only, as SKILL.md Step 4 defines, until
real runs show how often it fires on sound plans)*
- Does every expected result name where it is observed and its exact value, or, for a value the
  system cannot fix in advance (generated text, an id, a timestamp), the property, range or schema
  that decides pass or fail, as test-planner's written-case standard asks
  (`references/written-cases.md`)?
- Does every full written case lead with what the end user can see, before the internal layers (a
  system case with no user interface says so instead)?
- Is any case linked to no condition? Regression checks, risk-driven checks and exploratory charters
  cite their risk, dependent or root cause instead, and are not asked. For the rest, report it with
  its three readings (redundant, obsolete, or a requirement missing from the sources); neither
  delete it nor raise it as a Question.
- Do two cases expect opposite outcomes for the same role, state and input? Does a case whose
  starting state another case produces name that case, and does that case end in that state? (A
  setup script that builds the state is often better than a chain: one failure in a chain fails
  every case after it.)
- Where the project's `.ai/critical-journeys.md` has rows, does a touched step get what
  test-planner's Step 6 says it owes? A touched step with neither a case nor an accepted
  Non-Coverage row is still the Non-coverage Major below. A project with no rows is not asked.
- Where the plan states a time budget, does its run-time estimate fit it, with every cut stated where
  a reader of the plan finds it (a Non-Coverage row, or the task that records it)?

**Technique discipline**
- Does every condition name the design technique used to expand it into cases?
- Is Boundary Value Analysis applied to anything without an order — a boolean, enum, or unordered
  set? Those have no boundaries; the cases are noise displacing the rule combinations that matter.
- Is a technique *named* but not actually applied — "Decision table" above three ad-hoc cases with
  no table? That claims a rigour the cases do not have. Major.
- Does a command assigned to boundary rows exercise the comparison that decides accept or reject,
  not only the threshold table it reads? Was it run once on the pre-change tree (identical output
  before and after means it cannot see the change), and are the edges that stay review-only named?

**Level assignment**
- Does every case have exactly **one** owning level?
- Is any case assigned to two or more levels without being a declared smoke case or a contract
  pinned on both sides? That is duplication, not thoroughness — the same assertion maintained in
  several places with no authoritative failure. Major.
- Are upward level moves justified in writing, and are excluded levels named?
- Does the plan let the project's own testing conventions come first for its level names? A
  language pack's testing conventions reference applies only where it matches the code under test,
  so a plan is not wrong for skipping one written for another language; it is wrong when it
  invents level names that the conventions, or a matching table, already define. Major.
- When a level has more than one test form: does every acceptance scenario that CI can verify have
  an owner in the form the repository uses for that kind of flow, per the census? Major.

**Verification method**
- Does every NFR have a method (`automated` / `observability` / `manual` / `accepted-unverified`)?
- Is any category the project's testing conventions **ban** assigned `automated`? Performance and
  load targets in a project that forbids those tests must get observability and a named metric.
  Producing a test the conventions require deleting on sight is a Major.
- Does every `manual` row state which branch the operator's action normally reaches and how often
  (a measured rate, or UNKNOWN), give one step per branch with how to force the rare one, or say
  that only a test or review proves it? Is any value that the common, correct branch produces
  listed as a falsifier?

**Reconciliation**
- Does every `TC-` have an implementing task or a named out-of-scope owner?
- Does every task's `Test requirements` field name `TC-` ids, each with the assertion that fails today
  and the value it gets (for a case that guards today's behaviour, the wrong version that turns it
  red)? A missing name or import is no such assertion: every test is red for it. Does the field name
  each old test that the change breaks, with its new expectation?
- If `tasks.md` does not exist yet, is the reconciliation explicitly marked pending rather than
  silently omitted?

**Non-coverage**
- Is what was deliberately not tested stated with a risk band and a rationale a reader could
  disagree with? Silence is indistinguishable from an oversight.
- Does each Non-Coverage row's reason hold on every path that carries the value or error onward,
  not only for the case it names? A deferral is a claim to check, not a verdict. Minor,
  report-only (trial from 2026-12-03), until real runs show how often it fires on sound plans.
- Are risk bands taken from `design.md`'s existing Likelihood/Impact scores rather than a second,
  freshly-invented scoring scheme? Two risk models in one spec is a Major.

> Automatic flag: an expected result with no citation.
> Automatic flag: a case listed at more than one level with no stated reason.
> Automatic flag: a condition with no named technique.

---

## Dimension 7 — Quantified Claims

**Applies only when a plan or spec states attempts, retries, charges, a field present per caller or
per record, or two limits on one quantity.** Skip it for every document that states no such number.

- Was the set of callers or call sites taken from a full listing that was run, not from memory or
  from a reviewer's wording? A missing row makes the count wrong.
- Is there one executed scenario for each distinct row, with controls taken from the pinned tests?
  A hand trace is not an execution; careful readers can trace the same wrong path.
- Is every column that was derived rather than executed marked as derived?
- Is a field stated per event type, not per group name? "Every record of the group carries it" is
  a claim about each emitter call site.
- Was a sentence copied from a reviewer's report enumerated again? Once written into the plan it is
  the author's claim, and it needs its own listing.
- Do two limits in the document hold the same quantity (a cap per wave and a bar per run, a time
  limit inside another)? Write both in one unit and run the most the inner one allows through the
  outer one: an inner maximum above the outer limit is a finding. Report-only.

> Automatic flag: a count or per-caller claim with no enumerated rows beside it.

## Shapes that passed every gate while the document was wrong

- **Another spec's id in a table cell** still needs `<slug>#<id>`, whatever column names the spec:
  run the bare-id census, fired first at a planted undefined id, before the review.
- **A claim about what CI runs or reads** passed three gates and three fresh readers and was false:
  open the workflow file at the pinned commit and cite its line, and give one reader a CI fact as its
  control claim.
- **A number of the base quoted as a pass value** (a test count, a version stamp) goes stale when a
  sibling branch lands: one test count went from 350 to 383. Write the command and what it must show
  instead. A check that "every other line is unchanged" compares with the commit the branch starts
  from, not the one the plan was read at. Where a total is needed, name its commit, and settle a
  difference by comparing the two commits' `--collect-only` ids.
- **A checker or a query reused by name** reaches no further than the constants inside it, whatever
  its name, its docstring or the design says. One plan relied on an earlier run's two checkers to
  prove a contract on every new file, and three author passes and a fresh reader let it stand, though
  one compared with a fixed list of ten statements and the other ran one fixed set of statements over
  four tables it seeds itself, so neither could take the new shape. A plan may rely on one only after a grep
  of its constants, plus either one trial on a file in the new shape or a list of any shape it cannot handle.
  An exact count on a list that each wave extends needs a list for each wave. Read a query that an
  exploring agent proposed against the approved definitions and limits before a design names it: of 28
  named unrun, one paired records by a rule of its own, one held another threshold and two broke the
  approved query limits. State the rule once in the design, list what the query lacks as additions,
  let the specification rewrite it, and seed the test data with the cases where the two disagree.
- **A sentence that defers a question to a later gate** is false while another pass of the skill
  still asks it at the earlier one: grep for every pass that asks it and defer each, or put the
  leftover to the owner.
- **"The run prints it and the reader confirms"** answers no risk while one caller has no reader:
  list the callers with `git grep`, mark the unattended ones, and make the script itself refuse
  there. An unattended usage sweep would have recorded a neighbour project's sessions.
- **A count identity in an output format** ("N is M plus K") is false unless it covers every end
  state a finding can reach across the skill: list them and write the identity as definitions of its
  terms, and give a fresh reader the identity as a claim to refute.
- **A rule shortened to fit a limit** can lose half of its decision while its size passes: list what
  the decision asks, one item a line, and mark each item in the words that stay.
- **A text planned to a few bytes under its cap** makes every later review fix a budget decision: one
  plan had 10 bytes to spare and 1 after two rounds of review wording, and a Minor stayed open because
  its fix would have crossed the cap. Leave room for one review round, about 50 to 100 bytes for five
  rule lines (a starting value, uncalibrated), or a few lines of a SKILL.md. Size each fix with every
  other fix applied, and after each round search the plan for the old total and the old margin: that
  plan still gave both in several rows, the risk row among them.
- **A stale-copy grep in an acceptance criterion** lists the plant literals its own test plan adds as
  expected hits.
- **A remedy never tried on the failures it answers.** The count of incidents shows that the problem
  is real, never that this tool solves it: run the tool over copies of the same incidents and write
  "resolves n of N" (one approved script resolved 2 of the 12 that justified it). Then find the rule
  that should have stopped them and ask why it did not: one "read first" rule had been skipped
  because it cost about 74 readers for one clean-up, so the plan changed the size of the read. Tell
  the approver any figure that speaks against the cheaper form.
- **Reading cite-check.** It reads `path:line` citations from the repository root. The bare name of a
  file below the root draws `ambiguous` (`missing-file` when git does not track it), and a follow-up
  line number that carries no path (`:220`) draws `bare-line`, so write the full path each
  time: one task file drew 14 findings on its first run, 13 of them for these two. A line cited in
  prose is invisible to it (`CITE-CHECK NOT MEASURED` for a document with none it reads); an
  abbreviated path reads as resolved to a person and as missing to the checker. A plain citation
  resolves at the working tree and passes when that line exists there:
  cite a line at any other commit as `<commit>:path:line`, or run with `--at <commit>` when every
  plain citation is at that commit, and name a second tree with `--tree`, its name in front of each
  path (SKILL.md Step 2.9). It compares the words of a quote only with `--quotes`. An untracked spec file is
  cited as `wt:<path>:<line>`, and a read-only reader runs Step 2.9 with
  `--tasks` in its own work folder. `--tasks` copies each cited line into its file, so a plan about
  text that must not spread (a privacy scrub) cites those lines in prose and says which ones the
  check did not read. A `(@ fork base)` stamp is read at `--at` too and resolves to
  other lines without a word: rewrite each stamped group as `<commit>:path:line` in the checking
  copy. It skips fenced lines, so a test-cases file fences a fixture's tables and literal lists, whose
  made-up `path:line` cells gave one file 18 false findings, and gives a fixture file no extension
  where the case allows it. Record lines the kit prints inside a fixture, where they cannot be fenced,
  as counted false positives rather than rewording the expected output, and have a script that edits
  citations work on whole list items (a
  wrapped item is one logical line, reported at its first line), then run the check again.

## What run 2's fresh reader is asked

Ask these by name in the reader's brief, beside its claims list (SKILL.md, When This Skill
Activates), and tell it what the files do not show: work that is finished and not merged, and the
project's own rules for a release:

- Does each question to the approver cover every command the change touches?
- Can each count be other than zero for the cases it guards against?
- Does the record behind each stated failure say what the plan says?
- Which texts outside the plan does the change make false?
- Does each change work when tried, in a long list of suggestions at least the top items: run the
  command, open the caller, count what the remedy would act on, run a doubted case in a scratch
  export of the base? Most of the 12 Majors that five such readers found came from a run.
  Run each helper and pattern the text names on the live input too, not only read it.
- Do sibling specs' drafts on the same decision contradict this one? Hand them over: one told
  maintainers to re-run a CI job, which another's release standard counts as a failure.
