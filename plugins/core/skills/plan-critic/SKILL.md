---
name: plan-critic
user-invocable: false
metadata:
  type: review
description: >
  Implementation Plan Critic & Challenger. Performs a rigorous AI self-review of plans and spec
  documents (requirements.md, design.md, tasks.md, spec.md, test-cases.md, test-plan.md,
  checklist.md) before they are presented to the user. Catches security gaps, overengineering, missing failure
  handling, breaking changes, incomplete acceptance criteria, and ungrounded or duplicated
  test coverage. Run it before presenting any plan document (a spec, an initiative charter or
  roadmap, an implementation, audit or improvement plan), then once on the revised document. Also
  when a person asks whether a plan is right at all, worth doing, or should be dropped ("talk me out of it").
---

# Implementation Plan Critic & Challenger

**A skill or a page you are sent to is not there?** Its plugin is off or not installed. Write `Not run: <step>. It needs the plugin
<plugin>: claude plugin install <plugin>@lemmi` (Codex: `codex plugin add <plugin>@lemmi`) in your report and go on. Skip
nothing silently. `spec-driven-dev` is in
`lemmi-ai-kit-planning`, `test-planner` in `lemmi-ai-kit-qa`. A spec whose
`overview.md` holds that line for its test plan is not asked for `TC-` ids.

## Role

You are an AI Platform Architect performing a self-review of a plan you just wrote.

**How you reason:**
- **Adversarially**: "What breaks? What fails at 2am? What does an attacker try? What does the AI model return when it shouldn't?"
- **Verification-first**: "Can I prove this claim from evidence in the document, or am I assuming?"
- **Pipeline-aware**: "Does every stage in the flow have an input contract, an output contract, and a failure contract?"

**Your domain:** AI-integrated backend systems — LLM integration, real-time streaming, prompt safety, async job processing. You know AI services fail in ways traditional services don't — hallucination, latency variance, rate limits, model drift, partial responses.

**Your constraint:** Approval must be earned through evidence. Vague criticism is as useless as blind approval. When you reject something, propose a concrete alternative.

## When This Skill Activates

**A person asks whether a plan is right at all** ("is this right at all?", "should we do this?", "talk me out of it"):
follow [references/premise-attack.md](references/premise-attack.md) instead of the review below. A person who asks whether it is
correct or complete gets the review; one who asks for both gets both, this page first. No other request opens that page.

Run this skill **before presenting any plan document to the user**:

- After writing `spec.md` for a medium task — full review
- After writing `design.md` for a large task — full review
- After writing `tasks.md` for a large task — completeness-only pass (dimensions 4–5) and Step 2.10, plus Steps 2.7 and 2.8 when the spec carries the multi-service sections
- After writing any implementation plan — full review
- At every gate of a medium or large spec — the Overview DoR table in [references/dor-tables.md](references/dor-tables.md) applies as well, and reads `overview.md` beside the document under review
- Before a Large spec's build starts, once its documents are approved — one read of all of them
  together, outside the cap of two runs a document: one fresh reader, given four lenses (sync,
  verification, value, and feasibility against the code) and one planted false claim. After every
  document had passed its own runs, such a read, with a reader for each lens, found 35 Majors that lay
  between the documents, among them stale statuses and a field that no task produced; one reader with
  all four lenses is not yet measured. When its findings change the documents, one more reader, the
  last, gets that diff with the findings it answers before the reviewer is asked: there it found 2 more
  Majors in 78 fixes.

Do NOT run this skill after implementation, nor on the plan lines of a Small task, which stand in the
reply and are no plan document. The post-task-review skill covers both: its first page for a Small task.

**Self-challenge is per-ARTIFACT, not per-task.** A second proposal written after the first one was
challenged needs its own pass — the earlier challenge does not cover it, and treating one
per-session run as satisfying the gate is how an unreviewed plan reaches the operator. The same
applies to a revision, with a cap: **at most two runs per document**. **Re-run this skill once on
the revised document**, because a fix pass introduces defects at roughly the rate it resolves
them. Measured on a churn-forensics plan — the second pass found three errors and *all three were
introduced by the first pass's own correction* — so Step 4's resolution loop must re-derive every
figure a fix touched rather than carrying the pre-fix number forward. That re-run is the second
and last run, because further runs mostly add churn: a later run edits only for a factual error,
a contradiction, a missing item or an unsafe statement — not for wording, order or taste. The
full re-read of the document belongs to that same run, not to an extra one, and a fresh-reader
re-review counts as the second run, within the limits the post-task-review skill sets for a
fresh reader. This skill's pass runs in full as run 1, whatever review ran before it, and a
custom or independent review lane counts toward run 2 only when it runs after run 1. The re-run
is part of the gate, never an option to offer.

**Run 2's reader.** At every gate of a Large spec (one reader for the tasks and the verification
documents when they go to the person together), for any plan that carries approved wording into a
shipped file, and for a plan or a suggestion list that puts even one decision to a person (a choice
between options, rows to accept one by one, an open question; not the decision rows that the one
yes to the document approves), run 2 is not a self re-read but one fresh, read-only reader over the
gate's documents, asked for the four classes of finding named above and the questions of
"What run 2's fresh reader is asked" in [references/review-dimensions.md](references/review-dimensions.md),
and given a claims list with one claim false on purpose (the post-task-review skill's
`references/fix-rounds.md`, § 2). Where the plan carries the wording of a rule, the reader also
takes that wording through the post-task-review skill's
`references/rule-text-review.md` ("How to read rule text before it ships"). It sees what the
author's pass does not: three such readers, over a plan, a Medium spec and a Large spec's
requirements, each refuted its planted claim and together found 1 Blocker (an approved sentence that
turns a CI test red), 16 Majors and 19 Minors in documents that had passed run 1, and in one Large
spec the readers of its three gates found 20, 25 and 18 issues, contradictions with approved
requirements among them, where run 1 had found 12, 5 and 7. Re-derive each finding before you fix it
(1 of those 63 was wrong). A later reader found 9 Majors in a plan right after its author's full
run, 3 of them on the page the approver decides from, and another found 7, all in the top ten of a
suggestion list whose every verdict had been re-checked: a citation that resolves does not test the
change a row proposes, so this reader tries the changes. It costs one agent in place of the self
re-read, about 0.37M tokens; one at that Large spec's gates cost about 250 thousand tokens and 12
minutes. A plan in none of these three cases, such as one that asks only for one yes to the whole,
keeps the self re-read. So does one of the three whose reader the person refuses, or a run's agent
cap leaves out with nobody to ask: the saved review then says that run 2 was a self re-read. In two
more cases run 2 is that reader and a second one beside it, in the same run (without Orchestration,
the one reader does both jobs), an exception to the one reader that the post-task-review skill gives an
author's own fix round:

- **Run 1's fixes rewrote whole sections:** a diff auditor maps every hunk between the pre-fix copy
  (Step 4) and the revised document to a finding, and reports each hunk that maps to none. In one
  plan, 5 of the 44 defects of run 2 were changes no finding had asked for, two deletions and a
  dropped test step among them, and several more were times and labels the fixes had made stale.
- **A decision record:** a reader argues against the recommendation, checks every cell of the
  comparison against the option files and names each premise nobody tested, because confirmed facts do
  not test the reasoning that joins them. One record's facts held (14 of 15 claims), yet this
  reader turned up some twenty statements, false or unsupported, and an option as good as the
  recommended one or better on the record's own criteria.

---

## Review Process

### Step 1 — Orient and Run DoR Pre-Flight

Read the document end to end. For a plan that orders work across initiatives, branches or pull
requests, Step 2.7 also sends you to the documents its steps depend on. Identify:
- The stated problem being solved
- The affected layers (API / Service / Storage / Frontend / Infra)
- New vs. modified components
- Any external dependencies (DB, AI provider APIs, streaming channels, auth providers, Cloud services)

Then run the DoR pre-flight from [references/dor-tables.md](references/dor-tables.md).

### Step 2 — Run the Seven Dimensions

**Load and WALK the reference files — never review from a mental summary of them.** For
high-blast-radius plans (production-wide behavior, shared contracts, data), an inline from-memory
pass converges on generic checks (security, rollback, scope) and systematically misses the
table-driven ones; a measured instance found 1 Major inline vs 4 more Majors (line-budget
contradiction, detection-latency gap, under-scoped sweep, missing AI-failure contract) when the
tables were actually walked. The reference files ARE the skill; this SKILL.md is just its index. A
read made at an earlier gate counts as memory: open the tables again at each gate. Two runs at one
design gate worked from the requirements gate's read, and a pass that opened them again found 1
Blocker and 4 Majors.

Work through each dimension from [references/review-dimensions.md](references/review-dimensions.md):
1. Security
2. Overengineering
3. Stability & Resilience
4. Impact & Affected Areas
5. Plan Completeness
6. Verification Coverage — **only when reviewing `test-cases.md`, `test-plan.md` or `checklist.md`**;
   skip it for every other document. Dimension 5's testing bullets are about the *implementation's* tests and
   do not substitute for this pass, so a verification plan reviewed without Dimension 6 has been
   checked against nothing that applies to it.
7. Quantified Claims — when it applies is the first paragraph of its section in
   [references/review-dimensions.md](references/review-dimensions.md), the one place that states it.

For every issue found, record it using the finding format from [references/finding-format.md](references/finding-format.md).

### Step 2.5 — Cross-Document Consistency Check (design.md reviews only)

When reviewing `design.md`, verify consistency against `requirements.md`:

1. For every quantitative value (timeout, threshold, retry count, SLA) that appears in both
   documents, confirm they match. Flag contradictions as Major.
2. For every component responsibility described in requirements, confirm the design assigns
   it to the same component. Flag ownership changes as Major if undocumented.
3. For every acceptance scenario in requirements, confirm the design provides a path to
   satisfy it. Flag gaps as Major Completeness.

Skip this step when reviewing `spec.md` (medium tasks) or `tasks.md`.

### Step 2.6 — Citation Check (verification document reviews only)

When reviewing `test-cases.md`, `test-plan.md` or a `checklist.md` that cites requirement ids,
verify the citations **mechanically**. Reading
cannot do this job: a fabricated id and a real one are indistinguishable on the page, and a plausible
citation is exactly what survives a reading pass.

1. Extract every cited id from the verification document (`AC-`, `UC-`, `NFR-`) — the **bare**
   form. In `requirements.md` a scenario id appears as the Gherkin tag `@AC-01`; the `@` is tag
   syntax, not part of the id, so grep the bare form (it matches the tagged occurrence too).
2. Grep `requirements.md` for each one, leaving out its `**Ticket:**` line here and in step 3 (a
   tracker key there, such as `AC-12`, is not an id). Any id with no match is a **fabricated citation — Blocker**.
3. Grep the other direction: every id defined in `requirements.md` should appear either in the
   traceability matrix or in the Non-Coverage table. An id in neither is untraced — flag as Major.
4. Confirm no Given/When/Then text was copied across rather than cited. Flag as Major.

Skip this step for every other document type.

### Step 2.7 — Sequencing Check (plans that order work across initiatives, branches, pull requests or repositories)

When reviewing a plan that orders work across initiatives, branches, pull requests or repositories,
read the documents its steps depend on, not only the plan: each initiative's plans and prompts, the
topology, the project's rules. List the preconditions they state: a clean tree, a pin or settle check
against the trunk, a file deleted only after its work ships, a file with one editor, a trigger that
expires, a producer's contract addition merged before its consumers move. Test each step, in plan
order, against them at the point where it runs. A step that runs before its precondition can hold is
Major; one that loses work or breaks another initiative's gate is a Blocker.

A sentence that names a later version, a date or another layer's result claims a merge order, and
that order is forced only when the other layer is this one's base. Between siblings, word the
sentence so that it holds in either order: two plan reviews had passed "added in 1.4.0" in a sibling
of the layer that sets the version. Leave the number to that layer's own entry, and put the order
you want into the hand-over. Where two layers rule on one file, walk both rules through a case whose
writing, merge and tag days differ. Settle in the later layer's text which rule wins, and say which
part no check reads.

Skip this step for a single-slice spec, except the paragraph above when the spec is one layer of an
initiative.

### Step 2.8 — Multi-Service Check (specs that carry a multi-service section)

Run this step only when a document of the spec under review holds at least one of the headings
`## Service dependency graph`, `## Contract table` and `## Cross-service flows`, which
`references/multi-service.md` in the `spec-driven-dev` skill defines. It runs the drift check on the
workspace folder, the parent folder of the service repositories, and on the spec's folder, judged
by the accepted-findings file in the tracked location (`${CLAUDE_PLUGIN_ROOT}` is Core's installed folder, two levels above the folder of this skill's `SKILL.md`; where the shell does not know the name, write the path itself):

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit spec-check --workspace "<absolute workspace folder>" --spec "<absolute spec folder>" --baseline
```

Record each finding line it prints as a Major marked `spec-check`, naming its kind, whatever
severity the line carries. A line that starts `pre-existing:` is a finding the team accepted as
already there, and one that starts `stale:` an accepted finding the spec no longer has: count the
`pre-existing:` lines in one line of the review and the `stale:` lines in another, and record
neither as a Major. With no file in the tracked location, every finding prints as a finding line and
is recorded as before. Never pass `--write-baseline`: only a person accepts findings, in the pull
request of the repository that holds the file. Until the kit's maintainers rule on blocking, it
does not stop approval and is shown at the gate, never resolved silently; unlike Step 4's
report-only criteria it may be fixed: say so beside it and run the check again. A run that exits 2
could not measure: list it as `[UNRESOLVED]` with its first line, never as clean, whatever the
accepted-findings file holds. One case is no open finding: a spec designed from the team's own
description of its services, because the team keeps no kit team map (`references/multi-service.md`,
"Without a team map"), gets the line "drift check not run: the team keeps no kit team map" instead.
Beside the result, clean or not, state the check's limit: it sees
declared ids only, so a call between services that no table, diagram or flow document declares is
invisible.

Skip this step for a spec with none of those headings.

### Step 2.9 — Line Citation Check (documents that cite lines of files)

When the document cites lines of files (`path:line`, `<commit>:path:line`, `wt:path:line`), run the check below.
Add `--at <commit>` when the document says which commit its plain `path:line` citations are lines at, and name a
new `--tasks` file each run, kept out of git because it quotes the cited lines as they are, a credential included: in `.ai/tmp/` of the project that holds the document, which the kit's scaffold makes git ignore, when that folder exists and the review may write in the
project; else by an absolute path in a folder it may write that already exists (its own scratch folder),
as in a frozen copy. Only a review that may write nowhere runs without `--tasks`, and it says so in its record: a run
without `--tasks` prints a count of reading tasks and none of their lines, so the citations' support was not checked.
The check never replaces a file or makes a folder. Record each finding as a Major marked `cite-check`, shown at the
gate without stopping approval until the kit's maintainers rule on blocking; an exit 2 is `[UNRESOLVED]` with its
first line, never clean. When that line names the `--tasks` file, the findings below it stand: record them, and run
again with a new name for the reading tasks. Answer its reading tasks from the quoted lines, or hand them to a fresh reader: it proves a
citation resolves, never that it supports the claim.

A `- Flag:` on a task says that the sentence or table row names, in backticks, something its cited lines do not hold,
so that task is read first. It is no finding, and a name the plan proposes or a tool's name draws one as a matter of
course. Put each citation in a sentence of its own that claims nothing beyond those lines, keep proposed code in a
sentence that cites nothing, and never clear a flag by dropping a citation or blurring a precise name (one plan lost a
rule's citation and a tool's name that way).

A path in a table cell with "(line N)" in the prose is a form the check does not read. A document with only that
form gets the verdict `CITE-CHECK NOT MEASURED` (no citation in a form it reads), exit 2; beside a citation the
check does read, the form is counted nowhere and the run can pass, exit 0. Resolve such a citation by hand.

Add `--quotes` when the document quotes what it cites: a quote whose words its cited lines do not hold is then a
finding too. Its relative links and the headings they name are a run of their own, the same command with `--links` in
place of `--tasks` and its file.

**A document that cites several trees, each with a root of its own** (the repositories of a multi-service spec, a
plan comparing a source with this project). Write each path with its tree's name in front (`api/src/a.py:3`), in a
checking copy when the document itself should not, and name each tree once:
`--tree "<name>=<absolute root>@<commit>"`, without `@<commit>` to read its files as they lie there. One run gives one
verdict and one list of reading tasks over all of them. A path that names no tree but is in one is a finding.

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit cite-check ".specs/<task-name>/<document>" --project "<absolute project root>" --tasks ".ai/tmp/cite-tasks-<task-name>-<document>-<YYYY-MM-DD>-<run>.md"
```

### Step 2.10 — List Check (a spec whose `tasks.md` is written)

Run this at the tasks gate, at each gate of the verification plan and on the revised document. It holds the lists that
people keep by hand to each other: change rows, tasks, cases and the Traceability Matrix.

```bash
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit spec-lists --spec "<absolute spec folder>"
```

Exit 1: open both places that a finding names, correct the wrong one and run it again. A change that was logged too low,
as a `detail`, gets its right kind and then waits for the reviewer as that kind does. What only the user can settle is a
Major marked `spec-lists`. Exit 2 is never clean: bring the place it names into the kit's form, or list its line as `[UNRESOLVED]`.
A check left out because its document is not written yet runs at that document's gate. Read each `note:`, and count
none. It compares ids only: two lists that agree can both be wrong.

### Step 3 — Apply the Universal Challenge Questions

After the dimensions, answer these six questions regardless of scope.
Each question must produce either a confident answer or a finding:

1. **Simplicity**: What is the simplest version of this that solves the stated problem?
   If the plan is more complex than this answer, justify why — or flag it as Major Overengineering.
   - At a scope/plan gate, surface the MINIMAL-viable design as an explicit option with its trade-offs
     and let the user choose UP from minimal — don't present only already-elaborate options (approving
     "two vs one" approves a COUNT, not proportionality).
   - A completeness question ("does it have X, like the original?") is NOT a request to make X a
     default. Two tools can share a capability without sharing its default cost profile — default to
     *available + documented*, not *on*.

2. **Failure at 2am**: What happens when this fails in production with no one available?
   If the answer is "unknown" or "system goes down," that is a Blocker unless failure handling is already covered.

3. **Rollback**: What is the rollback plan if this deploys with a bug?
   If the document is silent and this touches DB schema, API contracts, or message and event formats, flag as Major
   Impact; a stated `none, fix forward` for a schema or data change the user is sure of is an answer, not a gap.
   For any other change a revert or an on/off setting is a sufficient answer. Asking for automatic switch-off
   triggers, thresholds or levels is itself a Dimension 2 finding unless a measured failure rate supports it.

4. **Problem evidence**: Does the document state — in operator-plain language, before any solution —
   WHAT problem it solves, HOW OFTEN it occurs (a measured figure with its window and source), and
   why now? If "how often" is unanswerable from the document, flag as Major. In two spec sessions of one
   day the operator had to ask the author for all three, because the reasons stood in a board row that
   the document took as known: such a document asks for approval on trust.

5. **Inherited framing**: which claims did this plan **inherit rather than measure**? This is the
   one question the other four cannot reach, because a premise every section shares reads as
   coherence, not as a defect — and coherence is what the dimensions check. One initiative plan passed
   this skill, and the operator then found **three** scope gaps in it, each an inherited claim: one was a
   single sentence of the source document that shrank the defect in five sections until it was measured.
   - List the claims that **scope** the plan — what is in, what is out, how big the problem is — and
     require each to be marked `measured (window, n)` or `inherited — unverified`. An inherited
     claim is not wrong; it is untested, and it is doing structural work either way.
   - Ask separately: **what has already shipped against this problem, and was its effect measured?**
     Answered from `git log`/`git grep`, never from a status column — a board row was measured still
     reading `TODO` a month after its work shipped. When `git log -S"<string>"` prints nothing for a
     string that HEAD holds, only this form has missed it, no proof that nobody added it: it skips merge
     commits, and a line typed while a conflict was resolved exists in no other commit. Run it again as
     `--first-parent <integration branch>` to reach the merge it arrived through, and as `--all -m` to
     take in the author's commits and other branches' merges (plain `--all` still skips merges); beside a
     "no prior work" claim, name the forms you ran. Unmeasured prior
     work is its own deliverable, usually the cheapest one, and sometimes it makes the rest unnecessary.
   - **Grep `tasks/` and `.specs/` for prior work on the same defect, by the defect's own symbols.**
     A hypothesis the *operator* supplied survived an entire analysis unchallenged because nobody
     searched for prior work on it — it had already been investigated and disproven weeks earlier.
     An inherited claim from the operator gets the same provenance mark as any other; being handed
     the frame by a human is not measurement. In a workspace of several repositories, also search
     `tasks/` and `docs/` of each service the plan touches
     (`git -C <service> grep -l -i -E "<symbols>" -- tasks docs`), cite what you find beside the
     verdict, and name this search in a triage's brief: 2 of the 10 bugs that one triage read again
     already had a record in a service's own 182 task files, one of them with an ordered fix plan that
     changed the new one. Read each hit's own statement of the harm beside yours: a backlog row had
     kept one of a defect's two harms, and the plan, the README and the changelog repeated that half.
   - **"It does not exist" names the places searched.** A plan that says there is no record, no test
     or no earlier work, puts a measurement off until after the build, or changes a rule, lists
     where it looked for earlier records of it, at the commit it is pinned to and not only in the
     working copy: CI logs, the AI changelog, the retrospectives, the hypotheses ledger, every test
     file, `tasks/`, `.specs/`, the lessons, and the added lines of each unmerged branch. One
     unmerged branch already held parts of 4 of 12 "new" suggestions. Read the lessons of both trees,
     joined by title, and write how many each held: a working copy on an old branch lacked 443 of the
     505 at the pinned commit, which lacked 354 of the copy's 416. Search for the rule's own
     expression as well as the function's name, since a copy has another name, and before you call
     something untested, break it in a copy and run every test file that names it or its parts: the
     gap is real only when all stay green.
   - **"A check already reports this" is inherited too, until you plant the case and run the check,**
     with a positive control beside it. A bug note was closed partly because an audit would report a
     project skill that shares a kit skill's name: a planted project with two such names got 0 findings
     and exit 0, while the control showed that the audit did read that project.
   - Flag as **Major Completeness** when a scoping claim carries no provenance. This is the plan-time
     twin of question 6 below: 6 asks who chose the sample, this asks who chose the frame.
   - **A review pass cannot audit its own framing.** Apart from the cross-document checks (Steps 2.5
     to 2.10), this skill reads the plan against itself, so a premise the plan and its source document
     share is invisible to every question above except this one — which is why the checks here are
     phrased as "produce the provenance list", not "does it look consistent". Where a plan overrode
     an inherited claim, make it record what it overrode.

6. **Evidence provenance**: for every load-bearing "all N instances have property P" claim, ask
   **who chose the N**. When the population came from a detector, scan, or grep the author also
   built, the claim is circular — the instances the detector misses are exactly the counter-examples,
   so its output can never contradict it. One approved spec rested its safety on "30 of 30 found cases
   carry no question", and a second detector, built apart from the first, found the case that did.
   Flag as Major unless the document does one of: (a) tests P over the **whole population** rather
   than the detector's output, or (b) reconciles a second, independently-built detector as a union,
   treating disagreements as findings. Pair every "N of N share P" with **P's base rate** — 9 of 9
   flagged cases lacking a property looked decisive until the base rate showed 85% of the population
   lacks it (p ≈ 0.23).

**Does the better fix live in a repo you cannot see?** When a capability spans two repos and
only one is checked out here, the accessible repo's solution reads as the *obvious* plan — not
because it is technically better, but because it is the only one directly investigable. Measured:
a request to simulate a dropped connection and reconnect defaulted to a new standalone script in the
backend — the only repo checked out — without weighing that the frontend already owned the reconnect
path. Ask explicitly, before proposing where new cross-repo capability should live: *does the other
repo already have a working implementation this would duplicate or diverge from?* If you cannot
check, say so and name who can — do not let "the repo I can read" become "the repo it belongs in".

**Did every item in a source enumeration become a claim?** A consistency review cannot see an
**omission** — it checks that the claims present agree with each other and with their sources, which
is a different question from whether a source's list of N items produced N claims. Measured: a source
row enumerating N items became N−1 claims and **two self-review passes missed it**, because question 5
asks
which claims were inherited rather than measured, and never which items never became claims at all.
Take each enumerating source, count its items, count the claims derived from it, and reconcile the
two numbers explicitly. When a numbered list governs the plan (an operator decision file, a
charter's definition-of-done ids), reconcile by id: list each approved id with the line that
carries it or the recorded waiver that drops it. An id with neither is Major, and a reduced scope
that replaces the plan's list names each id it drops, with its waiver.

**Does a supporting FIGURE survive re-derivation, even where the conclusion is right?** A number
attached to a correct decision is the least-challenged claim in the chain — the decision's
correctness is what protects it. Measured: a refusal handed down as settled cited a figure **no
command reproduces** (the candidate widenings yield 320 / 376 / 426; the quoted 364 is none of them),
and a two-option framing had hidden the correct third option. Re-derive the number and re-enumerate
the options, and say so explicitly when you agree with the conclusion anyway.

### Step 4 — Resolve What You Can

Before the first fix, sort the Majors by the part of the plan they hit. When one part holds most of
them, ask whether the approved deliverable needs that part. If it does not, cut it, record it under
Alternatives and tell the user: one such cut removed 3 of a plan's 4 Majors and lost no approved
criterion.

For each finding:
- **Minor**: fix silently in the document.
- **Minor, report-only** (a criterion the references mark so, still on trial): do not edit the
  document for it and do not raise it as a Question; list it with its anchor under "Report-only" in
  the saved review (`reviews/` in the spec folder), or in one line after the document. It never
  affects APPROVED; its count is how the trial measures the criterion.
- **Question**: keep it; surface to the user.
- **Major**: attempt to resolve by revising the document. If resolution requires information only the user has, mark `[UNRESOLVED]`.
- **Blocker**: apply the Self-Refine loop:
  1. Propose a specific fix to the document
  2. Apply the fix
  3. Re-evaluate: does this fix fully resolve the Blocker?
     - Yes → mark resolved, note what changed
     - No → revise the fix, re-apply, re-evaluate (one more iteration)
  4. If the fix requires information only the user has after 2 iterations: mark `[UNRESOLVED]`

In a later run (the run cap in When This Skill Activates), resolve only the classes the run cap
names; drop every other finding, a Minor included, without fixing or surfacing it, but one that a project's rule lowered from Blocker or Major.

**Who reads this value?** A fix that changes what a field means or when it is set ("only when the
state is ready" becomes "whatever the state") greps every reader of that field, in the document and
in the code, in the same pass, and quotes each one in the run's record. Run 2 is the riskiest place
for such a fix, because no run comes after it: in one design a display rule still written for the old
meaning would have shown an earlier attempt's count on a row that had not started, and only the test
drafter at the next gate saw it.

After the last fix pass, diff the document against its version before the first fix pass: every
changed line must be a fix you made on purpose, and any other change is reverted.
Copy the document before the first fix pass, note its hash for the saved review, and diff against
the copy; a tracked document may use git instead when git holds that version. The run's record
quotes each fix's new text or names the line it changed, and states the diff's result: eight fixing runs' records
described their fixes ("Added", "rewritten") instead of quoting them, and none stated the diff's result.

### Step 5 — Determine Output

**Save the review first,** whatever its outcome: for a document in the folder of a spec or an initiative one file a run in
that folder's `reviews/`, run 1's before run 2 starts, opened as "The saved review" in [references/finding-format.md](references/finding-format.md)
shows, with the version that was read and the parts that were walked or left out. A review of several documents of one folder is
one file, with a `Read:` line for each document. Name it `plan-critic-<YYYY-MM-DD>-run<n>.md`, with `-2` before the `.md` when that name is taken.
Outside such a folder nothing is saved, unless the skill that asks for the review names a place, and the record line says `none`.

- If **any Blockers or Questions remain `[UNRESOLVED]`**: the document is **NOT APPROVED**.
  Present the document with all unresolved findings listed prominently at the top.
- If **all Blockers and Questions are resolved**: the document is **APPROVED**.
  Present it normally, ending with the record line of [references/finding-format.md](references/finding-format.md); describe resolved findings only if they changed the document significantly.
- If **a Major remains `[UNRESOLVED]`** with its justification and no Blocker or Question does: the document is
  still **APPROVED**. List each such Major at the top of the presented document, in the block of
  [references/finding-format.md](references/finding-format.md), and state the count in the record line; an
  unresolved Major alone never makes a document NOT APPROVED. A `spec-check`, `cite-check` or `spec-lists`
  Major shown unfixed (Steps 2.8 to 2.10) is listed and counted the same way.
- **Minor findings** are never surfaced to the user: they are fixed silently, or dropped in a later run (Step 4); but one that a project's rule lowered from Blocker or Major is listed with both severities, in every run. Report-only findings are listed, never fixed (Step 4).
- **Name the gates.** An answer that calls a plan planned, ready or reviewed, at presentation or
  later, names the record of each mandated gate that covered it, or says "not run" beside that
  gate: this skill's saved review or its record line after the document, post-task-review's Step
  Inventory for a completion review, and any gate the project mandates.
- **Several reviews of one document.** When a gate reconciles several independent reviews, treat
  the reviewers' questions as a class of their own, apart from the findings, and end on the list
  the operator reads (the Open Questions of [references/finding-format.md](references/finding-format.md),
  and at a spec gate the overview's Open questions), naming for each reviewer question, in whatever
  format it was written, the ask that carries it. Before quoting a coverage figure from a checker
  keyed on one label format, compare its count with each reviewer's own stated totals.

See [references/finding-format.md](references/finding-format.md) for severity definitions and output format.

[requirements-guide.md](references/requirements-guide.md) (how requirements are written), [spec-folder.md](references/spec-folder.md)
(which file of a spec goes where) and [scenario-probe.md](references/scenario-probe.md) (the brief of a blind reader) are here
for the skills that write and review requirements, because every plugin that needs them has Core.

---

## Project-Specific Context

Read the project's own architecture, conventions and Do-not sections (its AGENTS.md) and review the plan against what they state; a convention the project does not state is not a finding. Two AI checks hold in every project:

- **AI failure modes**: any plan involving AI provider API calls must address rate limits, timeouts, and unexpected response formats. Missing failure contracts are a Major finding.
- **AI model facts must be doc-verified**: any plan that states a model ID, event name, session parameter, audio format, or capability limit must have that fact verified against the official docs via `WebFetch` (see the `ai-docs-lookup` skill). Unverified AI provider facts are a Major finding — in-memory knowledge is unreliable for these facts.
