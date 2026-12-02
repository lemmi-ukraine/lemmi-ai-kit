# Changelog

Notable changes to the kit, newest first. Entries are grouped under the date they landed,
strictly reverse-chronological, and each one follows the structured format the
`ai-changelog` skill defines:

```markdown
### {TYPE}: {short descriptive title}
- **What:** what changed
- **Why:** what problem it solves, with the measurement behind it where there is one
- **Files:** what was created, modified or deleted
- **Affected workflows:** which skills or workflows this reaches
```

Types are the `ai-changelog` vocabulary — `SKILL-ADDED`, `SKILL-MODIFIED`, `SKILL-REMOVED`,
`CONV-ADDED`, `CONV-MODIFIED`, `RULE-ADDED`, `RULE-MODIFIED`, `WORKFLOW-MODIFIED`,
`INFRA-ADDED`, `INFRA-MODIFIED`, `CONSOLIDATION`, `EXPERIMENT-REGISTERED` — plus `SECURITY`
and `RELEASE`, which that vocabulary has no equivalent for because it was written for an
internal log rather than a published one. Releases are marked by git tags, named in their
own `RELEASE` entry, rather than by version headings.

**This file starts at the public release, not at the first commit.** Everything before that
was pre-release work on a private repository, and reconstructing it here from 130-odd
commits would produce a list nobody verified — which is the one thing this project's own
rules say not to ship. The git log is the record for that period, and
[`docs/research/`](docs/research/) carries the dated engineering notes behind the decisions.

For what an entry means to an adopter: skills are delivered by the plugin, so a change here
reaches you on the next plugin update with nothing to re-sync in your repository. Files the
kit *seeds* into your project (`AGENTS.md`, `.ai/`) are yours once written and are never
rewritten except inside `kit-setup`'s own marked blocks.

---

## 2026-12-02

### RULE-ADDED: Keep everyone who gave feedback or source material anonymous
- **What:** One bullet in the "This repository is public" project rules of this repository's AGENTS.md, below the generated part and so not in the consumer template: no one who gave feedback, a review or source material is named or described in a tracked file, a commit message or a pull request, by name, role, company or relationship; the added lines are scanned for role and relationship words, not only for names. Three ledger lines that credited a source by role read "the initiative's analysis" throughout the rebuilt history (two in `.ai/ai-changelog.md`, one in `CHANGELOG.md`).
- **Why:** The operator ruled on 2026-12-02 that everyone who gives feedback stays anonymous: they work at other companies, and the exchange is private, not public. The repository is public, and the leak scan matches names, not roles. The two unpushed branches that carried the old wording in two shared commits were rebuilt before the first push, so no commit carries it.
- **Files:** `AGENTS.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`
- **Affected workflows:** every commit and pull request in this repository.

### SKILL-ADDED: Add release-readiness, an assessment of one release candidate against the project's own written standard
- **What:** New Core skill `plugins/core/skills/release-readiness/` (SKILL.md 324 lines; references intake.md, membership-impact.md, evidence.md, decision.md, report-format.md, checker.md; `scripts/check_release_readiness.py` (4118 lines) with `scripts/test_check_release_readiness.py` (299 tests) and `scripts/vocabulary.json`; `evals/evals.json`, 23 evals). It assesses whether one release candidate may go out against the project's own written release standard, read each run at the release's destination: membership from two sources (the change range and the items that carry the release), the declared affected area against the actual change, each change and area judged only from results that ran on the candidate's own build, and waivers and the safety net read, never written. A checker computes go, go-with-actions, no-go or not-assessed, where unknown is never met, lists what is under-verified with its next step, gates the copy-ready follow-up plan on a named person's decision of every item, and writes an export; the skill approves nothing and posts nothing.
- **Why:** Session S5 of the QA-skills extension (N3): no kit skill decided whether one candidate may ship. Creation workflow, all nine phases: research that reused the requirements-review and test-case-review briefs and added four slices; a structural, a content and a coherence review, each Major checked by an independent verifier; one real run on this repository's own release candidate (the gate passed and printed no-go, because the candidate had no CI run; 35 friction points, most hardened); five fix rounds, the third to fifth driven by a cold read (a waiver that could waive a failure it never named), an adversarial tester (11 wrong outcomes in 37 planted reports) and a verifier that re-ran every plant (one regression of the fourth round, three minors), whose plants are now tests.
- **Files:** `plugins/core/skills/release-readiness/` (new), `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `README.md`, `CLAUDE.md`, `docs/upstream-sync.toml`, `tests/test_upstream_sync.py`, `plugins/core/skills/test-planner/SKILL.md` (its not-for line), `plugins/core/src/lemmi_ai_kit/assets/ai/critical-journeys.md`, `AGENTS.md` and `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md` (a Release readiness section and a pipeline line)
- **Affected workflows:** deciding whether a release candidate may go out; test-planner's routing; a project with a critical-journeys register, whose touched steps owe results on the candidate.

### SKILL-MODIFIED: Skill authors get patterns for intake, degraded inputs, integrations, outward actions, living standards and bundled scripts
- **What:** `skill-creator`'s `references/skill-patterns.md` gains notes under Pattern 1 (ask for every missing input in one message at intake, kept apart from the one-question rule for questions in the middle of the work; after discovery, ask what is missing; cap what is read and generated; declare each input required or optional and what its absence does; let the quality of what was read shape the output), a line in Pattern 4 (a reference that condenses a living standard names its source and version), one behavioural eval per way a workflow skill can start under Eval Methodology (fixtures under `files`, at least one must-not in `assertions`), and three patterns: a skill that depends on an integration (a diagnostic that exits 0, 1 or 2, a troubleshooting table keyed to its literal messages, which observation wins when the diagnostic and the real path disagree, one command line for the person's platform), outward actions (a journal written as each write lands, one write checked in place before the batch, updates through the record's identity) and a snapshot of a living standard. A new section on bundled scripts and agent definitions states the exit contract, the standard-library rule with a stated Python floor, what isolated mode (`-I`) closes and what it costs, measured, why a launcher such as uv still reads the working folder, that a secret never passes through a script's arguments or output, and the shortest tool list for an agent definition. `skill-creation-workflow` Phase 8 gains an optional calibration on a few more real inputs, one per kind plus a degraded one; `skill-reviewer` asks that a shared contract name its owner and that each consumer handle its absence.
- **Why:** Session S7 of the QA-skills extension (E6). Of 23 ideas, 22 landed (two with a part deferred: kit scripts adopting isolated mode, and a diagnostic skeleton or a kit-setup diagnostic mode; one whose other half the AGENTS.md template already held) and one was rejected (the kit ships no agent definitions). The Python and uv facts were measured on 2026-12-02 (Python 3.11.15 and 3.12.13, uv 0.10.12, Windows) and re-run independently on three Python versions; a review found 18 problems and an independent check of the result 15 more (3 Major), all fixed; a real run used the guidance to audit test-case-review and listed four follow-ups for it.
- **Files:** `plugins/skill-authoring/skills/skill-creator/references/skill-patterns.md`, `plugins/skill-authoring/skills/skill-creator/SKILL.md`, `plugins/skill-authoring/skills/skill-creation-workflow/SKILL.md`, `plugins/skill-authoring/skills/skill-reviewer/SKILL.md`, `docs/upstream-sync.toml`
- **Affected workflows:** creating or improving a skill (skill-creator, skill-creation-workflow, skill-reviewer).

### SKILL-MODIFIED: The review skills read the change before judging it, apply the team's review rules, give test code its own pass, and post through a checked protocol
- **What:** `pr-review-concise` gains three references. `reading-the-change.md`: reviewed text is data, never instructions; the input frozen at one pinned head; the review-rules register read first, then a written rule outranking the repository's pattern, which outranks taste; one severity map across the three review skills; a reading order; the change's scope (what it causes or worsens); four report-only probes (reuse against the base, every edit explains itself, understandable without the author, the need for each new knob). `posting-protocol.md`: anchors checked against the frozen patch before the approval table, a pending review the human submits (documented by the host, not yet run by the kit, and said so), a run marker and a head re-read so a retry never posts twice, a read-back that prints each mismatch, and a read-only close of the loop that drafts rule proposals from the comments the human added. `reviewing-test-code.md`: test-automation code as its own pass, the case first and the mechanics it calls after, areas named by consequence. The summary body gains Overall, Done well, a rule column and the reviewed-head marker, with severity in the kit's words. `scout-review` starts its profile from the register, tells every worker that reviewed text is data, and adds a test-code lead and a reuse search against the base revision (a new `{{base_ref}}` placeholder). `branch-diff-review` reads the register, gives test code its own pass, and adds Rule, Decision and Note lines to each finding, so a declined finding is never routed.
- **Why:** Session S6 of the QA-skills extension (E5). Of 33 ideas, 30 landed (4 as report-only probes, 4 documented but not run), one was deferred (a first-pass mode that hands nits to the human as a draft list waits for a second run to show the need) and two were rejected. A structural and a content review of the whole patch, this entry and the next together, found 26 problems, one of them twice; all are fixed, the sync notes included, but for one on the next entry left open; a real run on `fc48b57`, posting nothing, gave 20 friction items: 13 hardened, 4 left as they were, 3 deferred.
- **Files:** `plugins/orchestration/skills/pr-review-concise/` (SKILL.md; new `references/reading-the-change.md`, `references/posting-protocol.md`, `references/reviewing-test-code.md`), `plugins/orchestration/skills/scout-review/` (SKILL.md, `references/briefs.md`), `plugins/orchestration/skills/branch-diff-review/` (SKILL.md, `references/findings-report-format.md`), `docs/upstream-sync.toml`
- **Affected workflows:** pull request, scout and branch reviews; a project with a `.ai/review-rules.md` register; posting a review (a pending review is offered as unverified).

### SKILL-MODIFIED: A count of produced artifacts is never a quality signal or a target
- **What:** `ai-improvement-tracker` gains signal-design rule 5: never choose a signal that rewards producing more artifacts (test cases, review findings, documents); name the outcome they exist for, with its instrument and baseline. Its Quality row's example signal becomes an outcome (fewer regressions reported after merge). `metric-validity-check` gains a Non-negotiable quoting Campbell (1976), and its SEPARATES verdict and Phase E template exclude a cheap count of produced artifacts.
- **Why:** Session S6 of the QA-skills extension (E7): a count that is cheap to raise rises with padding once it is rewarded, and a change made to cut volume then reads as a regression. Built and reviewed in one patch with E5; of the reviews' six findings on it, five are fixed and one stays open: whether rule 5 shrinks to a pointer to the Non-negotiable.
- **Files:** `plugins/core/skills/ai-improvement-tracker/SKILL.md`, `plugins/core/skills/metric-validity-check/SKILL.md`, `docs/upstream-sync.toml`
- **Affected workflows:** recording an improvement hypothesis; checking a metric before its number drives a decision.

## 2026-12-01

### SKILL-ADDED: Add test-case-review, a review of test cases others wrote, against the requirements they were designed from
- **What:** New Core skill `plugins/core/skills/test-case-review/` (SKILL.md 298 lines; references intake.md, coverage.md, criteria.md, suite.md, report-format.md, gate.md, checker.md; `scripts/check_case_review.py` with `scripts/test_check_case_review.py` (558 tests) and `scripts/vocabulary.json`; `evals/evals.json`, 16 evals). A blind reader derives test conditions from the requirements before any case is opened; the review matches the cases to them in a coverage matrix (covered, partial, not covered, and not checked while a case is unread), reads each case for whether it can fail when the behaviour is wrong, checks the suite (duplicates, contradictions, chains, placement against a declared structure, parked cases), carries unfixed findings into a re-review, and gates the copy-ready text on the person's decisions; it changes no case and posts nothing.
- **Why:** Session S4 of the QA-skills extension (N2): no kit skill reviewed an existing test inventory against its requirements. Creation workflow, all nine phases: a research brief from four slices; a structural review (1 Blocker, 2 Major, 12 Minor), a content review (ADEQUATE: 1 Critical, 8 Major) and a coherence review (3 Major), each Major checked by an independent verifier; three fix rounds; a re-review (THOROUGH, 0 Critical); one real run on a real approved test-cases.md (33 findings, the gate passed, nothing posted, 36 friction items, the cheap ones fixed); a regression check of that run's report under the final checker; a cold read of the last rounds.
- **Files:** `plugins/core/skills/test-case-review/` (new), `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `README.md`, `CLAUDE.md`, `docs/upstream-sync.toml`, `tests/test_upstream_sync.py`, `plugins/core/skills/test-planner/SKILL.md` (its not-for line, and Step 1 reading this skill's open findings for the requirement owner), `plugins/core/src/lemmi_ai_kit/assets/ai/critical-journeys.md`, `AGENTS.md` and `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md` (a Test-case review section and a pipeline line)
- **Affected workflows:** reviewing an existing test inventory before it is reused or released against; test-planner's Step 1; a project with a critical-journeys register, whose touched steps owe a case.

### SKILL-MODIFIED: requirements-review grades severity against any next activity and records it in the report
- **What:** The severity table holds for every next activity the person confirms (planning and a discussion of a draft included); a required `Next activity` field in the Review header (a new `next_activities` vocabulary list a team copy may extend); the copy-ready text names that activity; the probe line counts findings, not gaps; and twelve smaller fixes (the recheck states key on a source read at any point of the review, the leak check ignores text passed to the probe, the Probe merge section gains outcomes for unread sources, a grouped finding's merge, the intake asks whether a file's folder may go to the probe, plain markup allows a finding's table, a person's finding may be filled from what they point at, a wrong vocabulary path is corrected in the report header).
- **Why:** A cold read of S3's last fix round found one Major and fourteen Minor problems; the fix is `fc48b57`. The real run's report still exports equal, but for the two intended changes, once its header names the activity.
- **Files:** `plugins/core/skills/requirements-review/` (SKILL.md, six references, the checker, its tests, vocabulary.json)
- **Affected workflows:** requirements reviews; a report written before this change fails R2 until its header names the next activity.

### SKILL-ADDED: Add requirements-review, a review of requirements others wrote, before design and test design
- **What:** A new Core skill, `plugins/core/skills/requirements-review/`: SKILL.md (281 lines), six references (criteria, collection, probe, report-format, checker, gate), a standard-library checker script with 186 tests beside it, a vocabulary file and 11 evals. It reviews a ticket, an epic with its children, documentation-portal pages, a specification or a concept that others wrote. It records each source by reference and version and keeps no copy; applies named quality criteria, each through a procedure (a sweep, a table, two readings), with severity set by the consequence for the next activity; turns a criterion only a stakeholder can settle into a question to that role and never resolves a contradiction; launches one blinded scenario probe (spec-driven-dev's brief) before any finding is written and merges its gaps only after a freeze record; writes a report the checker parses; stops so the person decides every finding; and renders copy-ready text, which the person posts, only after the checker's gate exits 0. The skill posts nothing. Registered in the manifest, the README, the CLAUDE.md catalog and `docs/upstream-sync.toml` (kit-origin, with its pinned set); test-planner's Step 1 names its report and its open state, and test-planner's description excludes reviewing the requirements themselves; the critical-journeys template names it as a reader; the AGENTS.md template and this repository's AGENTS.md gain a pre-planning section and pipeline lines.
- **Why:** The initiative's analysis found nothing in the kit that reviews requirements others wrote before test design: product-brief shapes the team's own idea, plan-critic reviews the kit's own documents, spec-driven-dev writes requirements. Built through the nine-phase creation workflow: a research brief of 39 sources; a structural review (1 Major, 17 Minor); a content review (THOROUGH: 3 Major, 19 Minor, 2 enrichments) and a cross-file coherence review (4 Major, 17 Minor); a re-review (0 Major, 14 Minor); one real run on a frozen consumer concept document (27 findings frozen before the probe's 25 gaps were read, 35 after the merge plus the person's own, 32 approved, the export held until the gate passed, nothing posted; 38 friction items, the cheap ones fixed and five deferred until a second run shows them).
- **Files:** `plugins/core/skills/requirements-review/` (new), `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `README.md`, `CLAUDE.md`, `docs/upstream-sync.toml`, `tests/test_upstream_sync.py`, `plugins/core/skills/test-planner/SKILL.md`, `plugins/core/src/lemmi_ai_kit/assets/ai/critical-journeys.md`, `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`, `CHANGELOG.md`
- **Affected workflows:** pre-planning, between product-brief and spec-driven-dev; test-planner's Step 1, which reads the review's open findings as known gaps; a project with a critical-journeys register, whose listed steps set a severity floor.

### RULE-MODIFIED: A single sub-agent that a Core skill names is not an Orchestration workflow
- **What:** The "With Core alone, work in one agent" bullet of the AGENTS.md template and of this repository's AGENTS.md now says that a single sub-agent a Core skill names, such as the scenario probe, is not an Orchestration workflow.
- **Why:** requirements-review launches one fresh sub-agent with Core alone, as spec-driven-dev's scenario probe does since 2026-11-30, and the content review found the always-loaded rule contradicting that launch.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`, `CHANGELOG.md`
- **Affected workflows:** every Core-only project set up from the template; existing projects only when someone copies the rule in (kit releases do not rewrite a seeded AGENTS.md outside its marked blocks).

## 2026-11-30

### RULE-ADDED: Never ask for a credential in the conversation, write one into a file, or pass one on a command line

- **What:** The consumer `AGENTS.md` template, and this repository's own, gain one universal rule:
  the person enters a credential at a prompt that does not echo it, or in a credential store, and a
  script reads it from there without printing it. A placeholder in an example file is not a
  credential. A credential pasted anyway is to be rotated.
- **Why:** A secret typed into the conversation stays in its history; one on a command line stays in
  the shell's history and can be read by other users of the machine while the command runs; a file
  can be committed or synced.
- **Files:** `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, `AGENTS.md`.
- **Affected workflows:** every session in a project set up from the template. A project set up
  before this receives the rule only when someone copies it in, because kit releases do not rewrite
  a seeded `AGENTS.md` outside its marked blocks.

### SKILL-MODIFIED: plan-critic asks more of a spec and reports its newest checks instead of fixing them, and requirements get a wider sweep and a scenario probe

- **What:**
  - `plan-critic` asks more of a design or plan: which screens and roles show the changed data and
    what happens to existing data and to records part-way through a process (test-planner's
    affected-area questions), and, for a change to a schema, an API contract or a message format or
    one scored High impact, whether a rollback rehearsal and a production check, with its signal and
    time window, are planned. For a test plan it checks that each expected result names where it is
    observed and its value (or, for a value fixed only at run time, the property, range or schema
    that decides), that a full written case leads with what the user sees, that each case traces to
    a condition, a risk or a root cause, that no two cases contradict each other, that a touched step
    of your critical journeys has what test-planner says it owes, and that the volume fits a stated
    time budget with every cut written down. The Requirements table gains a create, read, update,
    delete and list sweep, a currency row and an ambiguity row. It reviews test-planner's new
    `checklist.md` at that artifact's own level, and links test-planner's list of ways a case can
    pass without proving anything instead of keeping a copy, which had drifted.
  - Each of these new checks is Minor and report-only while it is on trial: plan-critic lists its
    findings with the words they are about and never edits them into your document, raises them as
    a Question, or lets them change its verdict. The kit's maintainers end the trial after five real
    reviews or on 2027-02-28, and promote, narrow or retire each check by how often it found a real
    gap.
  - spec-driven-dev's requirements guide adds a sweep of further branches after the adversarial five
    (duplicates and replays, dependencies that are not AI models, forbidden states and timers, what
    each consumer observes), a boundary rule that states each limit and the outcome at it and just
    past it, a rule against words two readers read differently, and a Sources section in which an
    agreement made in a call is a cited source. A new optional scenario probe tests the requirements
    before plan-critic's first run by trying to write a few acceptance scenarios from them alone, and
    records each place it would have to guess.
- **Why:** A real review of a consumer project's Medium spec judged 4 of the 8 findings from the new
  checks real gaps, 3 of them reachable through no existing check; the causes of three of the other
  four were narrowed before release. As plain Minor findings, all 8 would have been edited into the
  spec without being shown, which is why the new checks report instead. The probe's run on the same
  spec found 15 gaps, and the 3 checked against the spec were real.
- **Files:** `plugins/core/skills/plan-critic/` (SKILL.md and three references),
  `plugins/core/skills/spec-driven-dev/references/` (`requirements-guide.md`, `spec-folder.md`, and
  `scenario-probe.md`, new), `plugins/core/skills/test-planner/references/written-cases.md`.
- **Affected workflows:** the spec-driven pipeline at every plan-critic review and at the
  requirements gate, and test-planner's ticket entry, whose checklist plan-critic now reviews. It
  arrives with the plugin update.

### SKILL-MODIFIED: test-planner designs verification for a single ticket, and a project can keep its critical journeys and review rules

- **What:**
  - `test-planner` takes one ticket, bug report or list of acceptance criteria, of any size, beside
    its spec-driven entry. It reads the ticket, asks three questions in one message (agreements made
    outside the ticket, the time available, the environment with its data and access), classifies
    the change in one block, and proposes the lightest of four artifacts its change type and risk
    allow: a fix verification, a checklist, a checklist with a technique table, or full written
    cases. A step of your critical journeys that the change touches sets a floor the time budget
    cannot lower. It waits for you to confirm the level before generating, writes the file and
    copy-ready text, and posts nothing to your ticket tracker or test management system.
  - New references hold the levels and a standard for written test cases. The techniques reference
    gains focus by change type, affected-area questions, commonly missed conditions, error guessing
    from a named defect history, discriminating data and exploratory charters. Two more ways a case
    can pass without proving anything are checked on both entries: an expected value read from the
    store the case checks, and a case that stops before its outcome.
  - A new `checklist.md` template serves the lighter levels. `test-cases.md` and `test-plan.md` gain
    a read status for each source, a row for an agreement made outside the ticket, an Accepted by
    column on non-coverage, and a gap row for what does not fit the time budget.
  - The scaffold seeds two registers your project fills in: `.ai/critical-journeys.md` (the steps
    of your critical journeys, each with the case that covers it, which `test-planner` reads) and
    `.ai/review-rules.md` (your review rules, each with its reason and an example). They are yours:
    `--force` never overwrites them, and only `--reseed` resets them.
- **Why:** `test-planner` served Medium and Large specs only. A ticket going to testing had no
  artifact light enough to use on every task, there was no standard for written test cases, and a
  project had nowhere to record which journeys matter most or which review rules it applies.
- **Files:** `plugins/core/skills/test-planner/` (SKILL.md and four references, two of them new),
  `plugins/core/src/lemmi_ai_kit/assets/ai/templates/` (`checklist.md` new, `test-cases.md`,
  `test-plan.md`) and this repository's own copies of the two, the two register seeds in
  `plugins/core/src/lemmi_ai_kit/assets/ai/`, `plugins/core/src/lemmi_ai_kit/scaffold.py` with
  `tests/test_scaffold.py`, `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `CLAUDE.md`,
  `docs/adoption-guide.md` and `docs/working-on-the-kit.md`.
- **Affected workflows:** `test-planner` on both entries; the spec-driven pipeline through the
  templates; `kit-setup`. In a project set up before this, the skill arrives with the plugin update,
  the templates with `scaffold --force`, and the registers with any scaffold run, because a missing
  seed file is written.

### CONV-MODIFIED: One folder holds everything a spec produces, and a spec can name its ticket

- **What:**
  - `spec-driven-dev` gains `references/spec-folder.md`, the layout of `.specs/<slug>/`. The spec
    documents stay at its top level. A diagram or table goes inside the document it explains, as a
    Mermaid block or a Markdown table, and in `diagrams/` or `tables/` when it has to be a file of
    its own. Reviews, research and evidence, worker briefs and scratch work that can be made again
    go in `reviews/`, `research/`, `briefs/` and `scratch/`; a checkpoint, a question log and a copy
    frozen at approval stay at the top level; the record of a task's red and green test runs goes in
    `tasks.md` under that task. Raw data the work pulled, such as a production export or anything
    holding personal data, stays out of the folder, in the gitignored `.ai/tmp/`, because the folder
    is committed with the code unless the project keeps `.specs/` untracked. The task document,
    hand-off notes and learnings stay where they are, and spec folders written before this are not
    reorganised. A project that runs initiative-cleanup's `kinds` gate declares in its
    `cleanup-kinds.txt` the files that gate cannot classify by name or extension, such as the
    Markdown files in the new subfolders, with each rule pinned to an extension, and for an
    initiative runs that gate on each spec folder as well, with the initiative's manifest.
  - The requirements template opens with an optional `**Ticket:**` line for the tracker key or link,
    which a Medium task's `spec.md` takes too; the other documents do not repeat it. The ticket stays
    out of the folder name, and the AGENTS.md slug rule now says where it goes instead.
    `test-planner`'s id harvest and `plan-critic`'s citation check leave the line out, so a key such
    as `AC-12` is not read as an acceptance-criterion id.
  - The AGENTS.md sentence that sends spec documents to `.specs/{task-name}/` names their diagrams,
    tables, reviews and scratch files and points to the layout.
- **Why:** A consumer project's team asked for every file of a spec, diagrams, tables and test
  documents included, to sit in one folder, and for the spec to carry its ticket number where it
  has one. The kit already wrote the documents to one folder, but it had no rule for diagrams or
  tables and nothing that kept supporting files apart: in that project, 18 of 42 spec folders held
  a script, a data file or a saved review at their top level, 83 files in all (measured
  2026-11-30).
- **Files:** `plugins/core/skills/spec-driven-dev/references/spec-folder.md` (new),
  `plugins/core/skills/spec-driven-dev/SKILL.md`, `plugins/core/skills/test-planner/SKILL.md`,
  `plugins/core/skills/plan-critic/SKILL.md`,
  `plugins/core/src/lemmi_ai_kit/assets/ai/templates/requirements.md`,
  `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`, this repository's own copies of both
  (`.ai/templates/requirements.md`, `AGENTS.md`), and `docs/upstream-sync.toml`.
- **Affected workflows:** spec-driven-dev on both paths, test-planner's harvest, plan-critic's
  citation check, and every spec written from the requirements template. In a project set up before this, the layout arrives with the plugin
  update; the template arrives with `scaffold --force`, which overwrites every kit-managed file
  under `.ai/` that differs from the kit's, so copy the line by hand into a template you have
  edited; the two AGENTS.md sentences arrive only by hand.

## 2026-11-29

### INFRA-MODIFIED: The checks stop without a project, a forced setup keeps your hand-off template

- **What:** The maintainer's rulings on the open items of the 2026-11-28 release, in the same release.
  - `lint` and `audit-skills` stop with exit 2 when they run with no `--project` and no `.ai/` or
    `.git` sits in the working directory or above it, instead of checking that folder. A `.git`
    file, as in a linked worktree or a submodule, counts; a `.ai/` anywhere above still wins over a
    nearer `.git`, and a marker above that is not your project is still checked, so pass
    `--project` when you run them by hand from outside the project.
  - `scaffold --force` keeps a `.ai/templates/handoff.md` that differs from the kit's copy (edited,
    or an older kit version) and writes the kit's copy beside it as `handoff.md.kit-new` for you
    to compare; `--reseed` still overwrites it.
  - `review_core.py --plan` reports a plan whose tracked files show no change as not checked
    (exit 2) instead of a clean run.
  - `lint handoffs` prints a note, never an error, for a line that states a count and holds no
    backtick span; the `Lessons:` line and the Orchestrator summary are exempt.
  - The AGENTS.md template says what `kit-setup refresh` rewrites: only its marked blocks, so a
    newer kit rule reaches an existing `AGENTS.md` only when you copy it in from the template.
  - The kit's own tests check its markdown: skill reference files named by their skill, table rows
    as wide as their header, and link fragments that land on a heading.
- **Why:** Each was an open item of the 2026-11-28 consolidation: a run from the plugin's own folder
  passed having checked nothing; a forced setup overwrote a hand-off template the kit now tells
  projects to own; a wrong plan read as a clean review; the two count rules failed as prose in 6 of
  8 deep-dived sessions; the template promised an update the kit does not make; and removing the
  sentence-pin tests had left reference, table and anchor mistakes unguarded.
- **Files:** `plugins/core/src/lemmi_ai_kit/checks.py`, `plugins/core/src/lemmi_ai_kit/cli.py`,
  `plugins/core/src/lemmi_ai_kit/scaffold.py`, the AGENTS.md template,
  `plugins/core/skills/post-task-review/scripts/review_core.py`, `README.md`,
  `docs/adoption-guide.md`, `docs/faq.md`, `tests/test_markdown_structure.py`. Core, Orchestration,
  Python and Skill Authoring are restamped together.
- **Affected workflows:** the checks run without `--project`, `kit-setup` with a forced re-scaffold,
  post-task-review's mechanical checks with a plan, and every hand-off lint.

## 2026-11-28

### CONSOLIDATION: A consumer project's first kit report lands in the kit

- **What:** Every finding of the report has an outcome; these are the ones an adopter sees.
  - Delegation (Orchestration): a worker that may write creates its checkpoint within its first
    three tool calls and adds to it after each finished item and at least every 15 calls (starting
    values); it returns through the host's hand-back tool where there is one; a native sub-agent
    stopped by a limit or by its orchestrator is resumed in place with `SendMessage`; and the text
    briefs paste now says to write the hand-off from your project's own `.ai/templates/handoff.md`
    instead of hard-coding contract v3.
  - Planning (Core): `plan-critic` loads for every plan, not only inside spec-driven-dev, and takes
    a revert or an on/off setting as a sufficient rollback answer.
  - Printed commands (Core and Orchestration): every printed script call is
    `uv run --no-project python -B "<script path>"`, and no printed block opens with a `NAME=value`
    assignment.
  - The session extractor writes schema 6 (Core): sub-agent hook denials and skill loads are
    counted, and a helper digest shows what the helper handed back, up to 600 characters. The
    kit gate's cd refusal behind the harness's hook-error prefix moves from `runtime-exit` to
    `environment`, so say so when you compare with a window built by v5.
  - `review_core.py --plan` (Core) reviews only the plan's paths in a shared checkout and counts
    the rest, and reads a plan saved with a byte-order mark or naming a directory without its slash.
  - session-retrospective (Core) sizes a wave wider than its default fan-out from a pilot agent's
    share of the usage window, can write a kit-facing report, and documents a durability override
    for a project that commits no ledger entry.
  - Releases: `publish-check` blocks a pack whose payload changed under an unchanged version, so
    `claude plugin update` sees new content as a new version; it needs full git history.
- **Why:** A consumer project's retrospective (2026-10-28 to 2026-11-27, 173 sessions) measured
  these costs in its own work: 63 workers cut by usage limits, 16 of them with no checkpoint file;
  about 1,000 foreign paths in every shared-checkout review; 25 of 27 briefs carrying an override
  sentence; a verification wave that returned 0 verdicts from about 10.2M tokens; and plugin caches
  refreshed by hand because content shipped under an unchanged version.
- **Files:** the skills named above; `plugins/core/src/lemmi_ai_kit/publish.py` and `cli.py`;
  `.github/workflows/ci.yaml`; `docs/working-on-the-kit.md`; `CONTRIBUTING.md`. Core, Orchestration,
  Python and Skill Authoring are restamped together.
- **Affected workflows:** delegated work and orchestration, every plan through plan-critic,
  session-retrospective and its extractor, post-task-review in a shared checkout, and every kit
  release.

## 2026-11-10

### SKILL-MODIFIED: Learning is extracted per task, from every session and sub-agent of it

- **What:** A hand-off can now name its task and the sessions that worked on it. Contract v3 adds
  six header lines that `lint handoffs` checks (Task, Sessions, Written, Lessons, Delegation and
  Safe to close), and the seeded hand-off template and the delegate stub carry them; v2 and
  unlabelled notes are judged as before. The session extractor gains a task mode (`--session` given
  twice or more, or `--sessions-from <hand-off>`): it measures exactly the sessions a hand-off lists
  and every sub-agent they started, never a parallel session of another task, and reports an id it
  cannot measure instead of skipping it. It also files the harness's own refusals (a long sleep, a
  usage-limit stop, the kit's `cd` gate) under a new `environment` category and counts the slash
  commands the harness injects apart from the operator's. `task-learnings` measures the whole chain
  at a task's close; the drain-nudge hook can also say that no retrospective has run for 14 days;
  `post-task-review`'s report ends with a `Safe to close:` line; delegated workers are told that a
  long sleep is refused; and AGENTS.md states a task naming convention (one slug for a task's file,
  spec folder, hand-offs and learnings), which the lint checks on a hand-off's Task line and file
  name.
- **Why:** Learning was extracted once per session, from that session's main thread, while about
  88% of this repository's tool calls ran inside sub-agents. A lesson found only there (the harness
  refusing a long sleep) had no home anywhere, and a task carried across several sessions had no
  record of which sessions belonged to it.
- **Files:** the hand-off lint and templates, the delegate stub, the session extractor and its
  schema reference, the `task-learnings`, `post-task-review`, `session-retrospective`,
  `orchestrate`, `agent-delegate`, `parallel-session-safety` and `spec-driven-dev` skills, the
  drain-nudge hook and the core README, the seeded learnings buffer and the AGENTS.md template.
- **Affected workflows:** every hand-off and its lint, `task-learnings` at every close, the
  retrospective and delegated workers. To take it, update the plugins and start a new session. The
  hand-off template and AGENTS.md in your project are copies that `kit-setup` does not overwrite
  (it reports the template it skips, and `kit-setup refresh` rewrites only AGENTS.md's marked
  blocks), so copy the v3 lines and the naming rules in by hand.

## 2026-11-04

### INFRA-MODIFIED: Four more scaffold files, and what a re-run leaves alone

- **What:** The scaffold now also places `.ai/templates/handoff.md` (a template for a note to
  another session) and a self-ignoring `.gitignore` in each of `.ai/tmp/`, `.ai/handoffs/` and
  `.ai/retrospectives/`. That is 15 files in an empty project, up from 11. To take this release,
  update the plugins, start a new session and re-run `kit-setup`. On an existing project the
  scaffold's plain run writes the four new files, skips and reports the five managed files whose
  kit copy changed (`--force` overwrites them; `--dry-run` shows the plan) and leaves seeded files
  alone. A seeded `AGENTS.md` changes only inside `kit-setup`'s marked blocks, so the template's
  new wording reaches only projects seeded from now on: the review at every completion event (an
  older `AGENTS.md` still says major tasks), spec size bands by score, the checkpoint rule. Copy
  what you want by hand.
- **Why:** The skills already call these folders gitignored, and `orchestrate` already named a
  hand-off template, but the scaffold placed neither.
- **Files:** `plugins/core/src/lemmi_ai_kit/scaffold.py`,
  `plugins/core/src/lemmi_ai_kit/assets/ai/templates/handoff.md`, `docs/adoption-guide.md`
- **Affected workflows:** `kit-setup`, the scaffold

### INFRA-ADDED: Two command hooks that stay off until a project switches them on

- **What:** Core now registers three command hooks, up from one. `gate_shell_prefix` refuses a
  Bash or PowerShell call that moves the working directory to an absolute, home, variable or
  unreadable target, shadows `cd`, or starts with a `NAME=value` assignment.
  `nudge_learnings_drain` prints one line at session start when the learnings buffer is due for a
  drain (more than 25 entries, or any entries and a last drain 7 or more days ago). Both do
  nothing until the project holds `{"enabled": true}` in `.ai/shell-prefix-hook.json` and
  `.ai/drain-nudge-hook.json` respectively. The learnings-drain gate that shipped before has no
  switch; its shell check was rewritten and now covers PowerShell's write and delete commands. A
  registered hook starts `uv` and Python each time its event fires, switched on or not. Restart
  open sessions after updating. Whether the hooks work in Codex is not established.
- **Why:** A command prefix defeats the permission rules that match the bare command, and one `cd`
  re-bases every later call. The gate is off by default because a project that starts commands
  with an assignment or a `cd` would have them refused: read your project's instructions before
  switching it on.
- **Files:** `plugins/core/hooks/`, `plugins/core/README.md`
- **Affected workflows:** `task-learnings`, `learning-consolidator`, Bash and PowerShell calls

### SKILL-MODIFIED: Review and learnings run at every completion event; the probe stamp counts differently

- **What:** `post-task-review` and `task-learnings` now say to run at every completion event (a
  finished task of any size, a precondition stop, a gate report, a hand-off), not only after a
  major or coding task, so expect them at more closes. `test-conventions` and `vertical-slice` now
  say Python, so they should no longer be picked for other languages; `hypothesis-validator` names
  the steps that call it. `probe_checker.py` now reads a checker's output as the count when it is
  one bare integer (what `grep -c` prints) and counts lines otherwise (`--count-mode auto`;
  `lines` and `grep-c` force either). A correct `grep -c` checker used to read 1 whatever it
  found, so the probe failed it as blind and over-matching; the stamp it prints
  (`probe_checker: positive=N negative=M verdict=...`) now carries the real counts, so a stamp
  saved before this release does not match a new one. New: `--script` runs a checker with no
  shell.
- **Why:** The review was tied to a major task and the learnings step to a coding task, so a plan,
  an audit or a stop at a gate never got the learnings step. A correct one-number checker should
  not fail the probe.
- **Files:** the `SKILL.md` of the five skills,
  `plugins/core/skills/post-task-review/scripts/probe_checker.py`
- **Affected workflows:** `post-task-review`, `task-learnings`, `test-conventions`,
  `vertical-slice`, `hypothesis-validator`

### SKILL-MODIFIED: New rules and helper scripts for long and multi-session work

- **What:** Orchestration gains a checkpoint rule in the worker preamble (save a checkpoint at
  each milestone and at least hourly, and resume from it); `limit-recovery.md` (size a wave in
  tokens, name each sub-agent's `model`, recover from a usage limit); `operator-questions.md` (ask
  last, one question at a time); `landing-queue.md` with the read-only `landing_gate.py` (one
  writer per shared tree; a gate before each commit that never passes what it could not measure);
  `suite-verdicts.md` (a run whose child processes failed to start has no verdict);
  `runtime-hazards.md` (four hazards of a scripted run); and `operating-rules.md` (six rules for
  running an initiative), with additions to the charter, roadmap and execution-plan templates.
  Core gains `fix-rounds.md` (review a round of fixes with a fresh reader and a sweep past the
  diff) and a real-data trial in `spec-driven-dev` and `test-planner` (try a feature that reads
  files its authors did not write on real files before independent verification). Five more helper
  scripts are new: `review_core.py` (the review's mechanical checks), `pre_switch_backup.py` (a
  backup before a branch switch), `buffer_table.py` (the triage table), `context_meter.py` (a
  session's context size) and `launch_session.py` (starts a headless session).
- **Why:** Examples: a session stopped by a usage limit lost what it held in memory, and a suite
  verdict measured the machine, not the code. Numbers in these files are starting values,
  uncalibrated, unless marked observed.
- **Files:** `plugins/orchestration/skills/` (`orchestrate`, `agent-delegate`,
  `parallel-session-safety`, `initiative-planner`), `plugins/core/skills/` (`post-task-review`,
  `branch-switch`, `learning-consolidator`, `spec-driven-dev`, `test-planner`)
- **Affected workflows:** `orchestrate`, `agent-delegate`, `parallel-session-safety`,
  `initiative-planner`, `post-task-review`, `spec-driven-dev`, `test-planner`, `branch-switch`,
  `learning-consolidator`

---

## 2026-10-15

### SKILL-MODIFIED: Teach Testcontainers integration testing in the Python pack
- **What:** `test-conventions` now teaches one model: every behaviour test drives the real
  application against real dependencies in containers, fakes external systems only at
  sanctioned seams (provider leaf, mock-server base URL, emulator), is written first and proven
  red then green, declares an explicit profile, asserts observable outcomes, generates its
  identifiers, waits with bounded polling and leaves nothing running. It replaces the unit
  markers, timeout decorators, endpoint base classes and dependency-override mocking the skill
  taught before. New references: the harness contract, the model-independent vacuous-coverage
  traps, and the mock-suite traps kept only for projects still migrating a legacy suite.
- **Why:** the source project deleted its mock-based suite for Testcontainers integration tests
  and had to override this skill with its own. The project-agnostic part of that model now lives
  here; the source project's names appear only as labelled examples.
- **Files:** `plugins/python/skills/test-conventions/` (SKILL.md rewritten;
  `references/test-doubles-gotchas.md` split into `vacuous-coverage.md` and
  `legacy-mock-suite.md`; `harness-contract.md` added), the bundled `manifest.toml` summary,
  `docs/upstream-sync.toml`, `README.md`, `CLAUDE.md`, `CHANGELOG.md`, `.ai/ai-changelog.md`,
  `.ai/learnings.md`.
- **Affected workflows:** every Python project with the Python pack enabled. **Behaviour change:**
  a project that still relies on unit tests or mocks now receives guidance against them, and
  should record its own testing model in `AGENTS.md`'s `### Project rules` until it migrates.

### CONV-MODIFIED: Remove legacy test defaults from Core, Orchestration and Python skills
- **What:** `test-planner` treats a pack's profiles as its levels and reads seams and deadlines
  instead of base classes and timeout decorators; `plan-critic`, the `post-task-review` checklist
  and `pr-review-concise` check for patched application code and fixed sleeps instead of missing
  timeout decorators and DI overrides; `python-conventions` no longer tells tests to override
  dependency factories; the seeded `AGENTS.md` Python rule and test-plan template name sanctioned
  seams. Python, Core and Orchestration manifests carry a new build suffix so installed copies
  update.
- **Why:** these defaults contradicted the rewritten testing conventions.
- **Files:** `plugins/core/skills/{test-planner,plan-critic,post-task-review,vertical-slice}/`,
  `plugins/orchestration/skills/pr-review-concise/SKILL.md`,
  `plugins/python/skills/python-conventions/`,
  `plugins/core/src/lemmi_ai_kit/assets/{templates/AGENTS.md,ai/templates/test-plan.md}`,
  the Python, Core and Orchestration `plugin.json` files, `docs/working-on-the-kit.md`.
- **Affected workflows:** spec-driven verification planning, plan review, post-task review, PR
  review, and `kit-setup` (a newly seeded `AGENTS.md` carries the new Python rule; an existing
  one gets it only when someone copies it in from the template, because `kit-setup refresh`
  rewrites only its marked blocks).

## 2026-09-14

### SKILL-ADDED: Share portable flow mapping through Core
- **What:** Registered flow-mapping in Core with its schema, five reusable tools and synthetic self-certification project. Tool paths stay inside the plugin; consumer roots and code directories are explicit. Nested probes propagate the no-bytecode flag into every subprocess. Preserved authored projection columns and made missing corpus inputs fail visibly. Comment checking distinguishes docstrings from executable string expressions.
- **Why:** The formerly deferred workflow must work outside its source checkout without copied skills or validators. Independent consumer tests exercise installation paths, invalid inputs and the shared-tool contract.
- **Files:** `plugins/core/skills/flow-mapping/`, Core native manifests and README, the bundled `manifest.toml`, `docs/upstream-sync.toml`, `README.md`, `tests/test_flow_mapping.py`, `tests/test_upstream_sync.py`, `.ai/ai-changelog.md`, `.ai/learnings.md`, `.ai/improvement-hypotheses.md`, `CHANGELOG.md`.
- **Affected workflows:** Flow mapping, native Core installation, flow validation, projection generation, seam reconciliation and optional comment cleanup. This completes the deferred port described in the earlier entry.

### INFRA-MODIFIED: Describe the research workflows and flow-mapping port status

- **What:** README now explains custom parallel research, source planning and ownership,
  and the separate research-backed skill-authoring pipeline. Flow mapping is described
  with its current deferred-port status from the upstream synchronization record.
- **Why:** the workflow roles and outputs should be visible before a user chooses a pack.
- **Files:** `README.md`
- **Affected workflows:** `parallel-deep-research`, `research-source-planner`,
  `research-source-claim`, `skill-researcher`, `skill-creation-workflow`

### INFRA-MODIFIED: Guide and measure agent-led installation

- **What:** a paste-ready README prompt and new/existing-project guides, with four native
  agent trials recording wall-clock time, project preservation and content-review findings.
- **Why:** users should have one installation entry point and evidence of what it preserves.
- **Files:** `README.md`, `docs/research/2026-09-14-agent-installation.md`,
  `docs/research/2026-09-14-agent-installation-results.json`
- **Affected workflows:** native plugin installation, `kit-setup`

### INFRA-ADDED: Bundle FFF with Core

- **What:** the six official FFF v0.10.6 binaries for macOS, Linux and Windows on x64/ARM64,
  with upstream licensing and checksums. The shared MCP declaration launches the selected
  verified binary through uv, without a separate FFF installation or first-use FFF download.
- **Why:** users should receive file search with Core without per-machine FFF setup.
- **Files:** `plugins/core/vendor/fff/`, `plugins/core/.mcp.json`,
  `plugins/core/src/lemmi_ai_kit/fff.py`, both Core plugin manifests, `.gitattributes`,
  `tests/test_fff.py`, `plugins/core/README.md`
- **Affected workflows:** file search, native plugin installation

### INFRA-MODIFIED: Distribute workflow families as optional native plugins

- **What:** Research, Orchestration and Skill Authoring ship as separate optional packs;
  Core retains development and learning workflows, and Python remains optional. Moved
  skills use their owning namespace and report missing prerequisites. Authoring and
  Orchestration declare Core >=0.2.0 for Claude; Codex users install Core explicitly.
- **Why:** native plugin managers should own capability selection and updates, with one
  canonical skill source and project-owned conventions.
- **Files:** both marketplace catalogs, `plugins/`, the Core manifest/scaffold/audit helpers,
  template assets, `pyproject.toml`, `uv.lock`, current adoption/authoring/migration guides,
  and manifest/plugin/isolation/CLI/document-reference tests
- **Affected workflows:** native plugin installation, `kit-setup`, optional workflow handoffs

### SKILL-ADDED: `metric-validity-check`

- **What:** a new core skill asking whether a metric, score or judge actually tracks a
  user-visible outcome, tested BEFORE its number drives a decision. It joins the label to the
  artifact (a nearest-match join where there is no foreign key, with seven mandatory linkage
  diagnostics), runs a known-groups test over every metric in the suite, and returns one of
  four verdicts — SEPARATES / DOES NOT SEPARATE / UNDERPOWERED / SUSPECT — each stating what
  it licenses.
- **Why:** it was an `[[unported]]` row, declined 2026-08-31 because as written its boundary
  pointed at a skill the kit does not ship. The carried copy strips those pointers and cites
  its source audit as evidence the kit does not carry; the record row says so.
- **Files:** `plugins/core/skills/metric-validity-check/SKILL.md` and its `references/`,
  `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`, `docs/upstream-sync.toml`
- **Affected workflows:** `metric-validity-check`

### SKILL-MODIFIED: Six reference files carried from the 2026-09-13 upstream consolidation

- **What:** `python-conventions/references/comment-discipline.md` (the four things a comment
  may carry, the security-prose KEEP default, and the symbol-not-line citation rule);
  `orchestrate/references/dispatch-gates.md` (six measured dispatch-time failure shapes);
  `initiative-cleanup/references/settle-lessons.md` (six Step 1–3 lessons, including the
  tracked-but-uncommitted third state both durability checks call durable);
  `test-conventions/references/test-doubles-gotchas.md` (a `MagicMock()` logger makes negative
  `caplog` assertions vacuous; subclassing a test class re-runs its tests; a filter with no
  rejecting test is untested however many acceptance tests it has);
  `python-conventions/references/coding-patterns.md` (catching an optional database read's
  failure does not restore the caller's transaction — `InFailedSQLTransactionError`; use a
  `SAVEPOINT`, and inject a DATABASE error in the guard test, not a Python one); and
  `post-task-review/references/fixture-design.md`
  §8–§11 (the probe counts output LINES, so `grep -c` probes as over-matching while correct; a
  pattern the shell tool cannot parse exits 2 and reads as "no match").
- **Why:** each is a measured failure shape rather than advice, and each `SKILL.md` gains a
  pointer section so the reference is reachable from the skill that needs it.
- **Files:** the six `references/` files above, plus the `SKILL.md` of each owning skill
- **Affected workflows:** `python-conventions`, `orchestrate`, `initiative-cleanup`,
  `test-conventions`, `post-task-review`

### SKILL-MODIFIED: `parallel-session-safety` and `scout-review`

- **What:** `parallel-session-safety` gains that disjoint file sets are a guarantee about bytes
  and not meaning, that a start-of-session ownership snapshot is a one-shot test, that
  `git diff HEAD --stat` is blind to untracked files, and that landing a layer on a sibling
  branch removes its files from every peer's tree. `scout-review` gains an Adjudication section:
  two reviewers need adjudication rather than aggregation, a finding's premise is verified
  separately from its conclusion, the sweep is for the concept rather than the cited location,
  a gate's product is a `(hash, verdict)` pair, and prior findings are withheld from a
  re-review pair.
- **Why:** `parallel-session-safety` §6 and §9 recommended a `git worktree` that §11 already
  forbade — the skill contradicted itself, and both now agree.
- **Files:** `plugins/core/skills/parallel-session-safety/SKILL.md`,
  `plugins/core/skills/scout-review/SKILL.md`
- **Affected workflows:** `parallel-session-safety`, `scout-review`

### CONSOLIDATION: Smaller carries across ten skills

- **What:** `ai-changelog` (a misfiled entry hides its own defects), `plan-critic` (did every
  enumerated item become a claim; does a supporting figure survive re-derivation),
  `pr-review-concise` (criterion 4 bounds EXISTING instances only), `agent-delegate`
  (boilerplate rules travel, their measurements do not), `hypothesis-validator` (the designated
  caller is the one that failed — run the steps, do not improvise), `task-learnings` (a native
  sub-agent must skip Step 0), `learnings-format` (the bracketed heading is what enrols an entry
  in every check), `skill-reviewer` (a clean audit certifies the skills tree and nothing else),
  `initiative-planner` (a pre-settled consumer design destroys a usage probe), and
  `consolidation-actions` (the handoff lint's anchor check is an on-disk existence test).
- **Why:** each was a measured finding in the source project's 2026-09-13 consolidation,
  de-branded and carried rather than restated.
- **Files:** the `SKILL.md` or `references/` file of each skill named above
- **Affected workflows:** the ten skills named above

### INFRA-MODIFIED: The kit's own `CLAUDE.md` index matches the manifest again

- **What:** the index no longer says "8-step post-task review" — the count `4f550b5` set out to
  retire and missed in this one place — nor "archive rotation" for `hypothesis-validator`.
  `ai-improvement-tracker`'s ledger section is titled "Ledger growth" rather than "File Size
  Management", matching the body it already carried.
- **Why:** both lines now match the manifest summaries, and the ledger has no archive, so a
  section named for size management described a policy the skill does not have.
- **Files:** `CLAUDE.md`, `plugins/core/skills/ai-improvement-tracker/SKILL.md`
- **Affected workflows:** `post-task-review`, `hypothesis-validator`, `ai-improvement-tracker`

## 2026-09-13

### INFRA-ADDED: The kit's first hook surface, gating learnings drains

- **What:** `plugins/core/hooks/` arrives, with `gate_learnings_drain.py` as a `PreToolUse`
  guard that DENIES any Edit/Write/Bash call which would **remove** entries from
  `.ai/learnings.md` without a dated, non-trivial approved-plan record under
  `.ai/consolidation-gates/`. Appends are never blocked — intake must stay frictionless.
  Plugin hooks are auto-discovered from `hooks/hooks.json`, so this arrives with the pack
  rather than needing a per-project registration. Ships with `test_gate_learnings_drain.py`,
  17 cases, of which the ALLOW half is the important half: a guard that blocks unrelated
  work is worse than no guard.
- **Why:** `learning-consolidator` Phase 3 already said "STOP and wait for user approval";
  a drain removed 263 entries anyway, so the rule is a seam now instead of prose. Its limits
  are written into its own docstring rather than omitted: the gate record is forgeable by the
  model (it converts an invisible omission into a dated, auditable claim — an improvement,
  not enforcement), the Bash arm is a speed bump a rephrasing walks past, and hook config
  snapshots at session start.
- **Files:** `plugins/core/hooks/gate_learnings_drain.py`, `plugins/core/hooks/hooks.json`,
  `plugins/core/hooks/test_gate_learnings_drain.py`
- **Affected workflows:** `learning-consolidator`, `task-learnings`

### SKILL-MODIFIED: The hex-redaction exemption is tested for the first time

- **What:** Three tests for the exactly-40/exactly-64 hex exemption in
  `session-retrospective/scripts/extract_sessions.py`, which **shipped untested**. Positive:
  git SHA-1 and sha256 citation anchors survive redaction. Negative: 32/39/41/63/65/80-char
  hex is still redacted — verified by mutation, where neutering the rule fails exactly that
  test. Third: labelled secrets (`KEY=`/`TOKEN=`/`Bearer`) are masked even at the exempt
  lengths.
- **Why:** the exemption could have been widened into a leak with nothing failing. The
  negative test is what makes that impossible, and the labelled-secret test is what makes
  the exemption safe at all; the residual risk is a bare, unlabelled, exactly-40/64 secret.
- **Files:** `plugins/core/skills/session-retrospective/scripts/extract_sessions.py`,
  `plugins/core/skills/session-retrospective/scripts/test_extract_sessions.py`
- **Affected workflows:** `session-retrospective`

### SKILL-MODIFIED: `probe_checker.py` gains `--expect-positive-exact`

- **What:** an exact-count assertion for probe fixtures.
- **Why:** its absence made exact-count probes unusable against the kit's own copy — a
  checker that must match a KNOWN number of findings could only assert "at least N", which
  cannot catch over-matching.
- **Files:** `plugins/core/skills/post-task-review/scripts/probe_checker.py`
- **Affected workflows:** `post-task-review`

### SKILL-MODIFIED: Brief-contract item 10, and the count that made item 9 stale

- **What:** `orchestrate` gains brief-contract item 10 — any rule a close-time lint enforces
  by EXACT MATCH goes into the brief verbatim, never by pointing at the template that carries
  it. `agent-delegate` correspondingly no longer says "all **9** items apply here".
- **Why:** template comments are read once and thereafter written from habit, and character
  substitution (`→` for `->`) is invisible until the lint runs at the end of the session. The
  count is gone rather than corrected, because adding item 10 is exactly what made "9" stale.
- **Files:** `plugins/core/skills/orchestrate/SKILL.md`,
  `plugins/core/skills/orchestrate/references/brief-template.md`,
  `plugins/core/skills/agent-delegate/SKILL.md`,
  `plugins/core/skills/agent-delegate/assets/worker-preamble.md`
- **Affected workflows:** `orchestrate`, `agent-delegate`

### SKILL-MODIFIED: `kit-setup` no longer claims project copies shadow the plugin

- **What:** the "shadow the plugin's versions" wording is gone — **they do not**. Per the
  Claude Code documentation, a plugin skill and a same-named project skill **both load**,
  because plugin skills are namespaced `/plugin-name:skill-name`.
- **Why:** the practical consequence is the opposite of shadowing and worth stating: the
  adopter gets two skills per name, the stale project copy keeps the bare `/name`, and
  installing the plugin does not on its own retire anything.
- **Files:** `plugins/core/skills/kit-setup/SKILL.md`
- **Affected workflows:** `kit-setup`

### CONSOLIDATION: Hand-written step counts retired across skills and the scaffold template

- **What:** every stale "8-step post-task-review" claim removed — the skill runs Step 0
  through Step 9. It was wrong in five places, including `assets/templates/AGENTS.md`, which
  **seeds the claim into every project the kit scaffolds**.
  `post-task-review/references/review-checklist.md` was not merely mislabelled but
  **incomplete**: it enumerated Steps 1–8, omitting Step 0 (blast radius) and Step 9 (the
  mandatory close self-challenge), so anyone working from the checklist skipped both.
  `vertical-slice`'s description no longer says "in this project", which means nothing to an
  adopter.
- **Why:** replaced with count-free wording rather than a corrected number, because a
  hard-coded step count in a satellite document is precisely what went stale. A tree-wide
  sweep found six other uses of "in this project"; all read as "the project you are working
  in" and were deliberately left.
- **Files:** `plugins/core/skills/post-task-review/SKILL.md` and its `references/`,
  `plugins/core/skills/spec-driven-dev/SKILL.md` and its `references/`,
  `plugins/core/skills/vertical-slice/SKILL.md`,
  `plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md`,
  `plugins/core/src/lemmi_ai_kit/assets/manifest.toml`
- **Affected workflows:** `post-task-review`, `spec-driven-dev`, `vertical-slice`

---

## 2026-08-31

### INFRA-ADDED: The hygiene contract extended to commit messages

- **What:** `tests/test_commit_message_hygiene.py` — a publication surface no scan had ever
  covered. Confidentiality patterns are checked; portability patterns are not, and the split
  is asserted exhaustive and disjoint.
- **Why:** so a new pattern cannot land in the unscanned half without a test failing.
- **Files:** `tests/test_commit_message_hygiene.py`
- **Affected workflows:** contribution review, CI

### INFRA-ADDED: Content-safety gate over shipped prose and scripts

- **What:** `tests/test_content_safety.py` — rejects instruction-injection shapes, invisible
  and bidirectional characters, network imports and data-to-code calls in shipped scripts,
  and pins the single legitimate `shell=True` site. Asserts the package declares no runtime
  dependencies.
- **Why:** the payload is instructions an agent acts on in someone else's repository, so the
  shapes that are never legitimate should fail by construction rather than by review.
- **Files:** `tests/test_content_safety.py`
- **Affected workflows:** contribution review, CI

### INFRA-MODIFIED: CI hardened for a public repository that accepts contributions

- **What:** `publish-check` and the skill audit now run in CI, and Dependabot watches the
  actions and the dev toolchain. CI runs with least-privilege `permissions`, actions pinned
  to commit SHAs rather than mutable tags, and `PYTHONDONTWRITEBYTECODE` set job-wide. The
  pull-request template asks reviewers to read added instruction prose in full, rather than
  checking it against a pattern list alone. Maintainer, security and conduct contact is a
  named maintainer.
- **Why:** the four checks cannot see what the skill audit checks, mutable action tags are a
  supply-chain surface, and `publish-check` would otherwise block on bytecode CI itself
  wrote. The previous shared contact alias had never been verified to receive mail.
- **Files:** `.github/workflows/ci.yaml`, `.github/dependabot.yml`,
  `.github/PULL_REQUEST_TEMPLATE.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `README.md`
- **Affected workflows:** CI, contribution review

### SECURITY: Private-project references rewritten out of history before publication

- **What:** commit messages that named and sized the private source project were rewritten
  out of history before the repository was made public.
- **Why:** `refs/pull/<N>/head` is permanent on GitHub, so a force-push could not have
  cleaned it. See [SECURITY.md](SECURITY.md) for how to report anything this missed.
- **Files:** repository history
- **Affected workflows:** none

---

## 2026-07-03

### RELEASE: `v0.1.0-preview.1` — first tagged preview

- **What:** two packs — `lemmi-ai-kit-core` and `lemmi-ai-kit-python` — for Claude Code and
  Codex, installed as a plugin rather than vendored.
- **Why:** a plugin install updates in place; a vendored copy goes stale in every repository
  that took one.
- **Files:** see the [README](README.md) for what ships and
  [docs/adoption-guide.md](docs/adoption-guide.md) for installing it.
- **Affected workflows:** all
