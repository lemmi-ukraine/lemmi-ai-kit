# Post-Task Review — Comprehensive Completion Process

`${CLAUDE_SKILL_DIR}` in the commands of this page is this skill's folder, the one that holds its `SKILL.md`: this page is read
by path, so the host fills the name in nowhere here; write that folder in its place. `${CLAUDE_PLUGIN_ROOT}` in the lesson command of
`SKILL.md` is the folder two levels above it: write that path where the shell does not know the name.

## When This Skill Activates

Run this review at every completion event but that of a Small task or a tiny change, which the first page of `post-task-review` closes, at the weight `scripts/review_weight.py` prints ([effort-weights.md](effort-weights.md) § 3):

- A task that is not small is finished (code, a plan, an audit, a report, a migration)
- A session worked on past its latest review (fixes, lessons, pushes or merges), and that part has
  had no review (seen twice: one late review found 26 gaps in such work, 4 of them blocking)
- A task stops at a precondition it could not meet
- A gate report or a hand-off is about to be written; inside a workflow skill, the review runs as
  its own top-level step after that workflow ends, since a workflow skill is never invoked from
  inside another
- The human explicitly requests a review
- A person asks to close the session, also as a question: [closing-a-session.md](closing-a-session.md) holds the steps, and this review is one of them

A close with no changed files still runs every step at the task's close, reading the report's claims where there is no
diff, and always Step 9; a stop before it whose weight prints light runs Step 9, the checkpoint and the close line only. A stage report may defer a gate only as the staged-delivery note under
Important Notes allows. At a phase gate inside a workflow, Step 9 runs inline, as a step of the
gate; the full review runs as its own top-level step after the workflow ends, and that run is the one
that counts for any step a gate left out. Open this page anew for each review, one asked for again too, and once a
compaction hits this one: a review done from memory counts as not run.

## Review Pipeline

The review consists of 10 steps, executed in order. Step 0 establishes the blast radius. Steps 1–6
cover code review and convention compliance. Steps 7–8 are documentation and learnings extensions.
Step 9 is the close self-challenge, and it runs last. Run `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/review_core.py" --plan <file-list> --matrix <project-matrix>`
first: it prints Step 0's lists, the diff stat, the test changes (Steps 1 and 2), line endings, lint scope and Step 7b's matrix lookups, each ending with what it did not check
(exit 2 means a check could not run, never a pass). It compares the files as they lie, committed and uncommitted work together, with the commit where the branch left the default branch of `origin`, and its first line names that commit. Add `--base <commit before the work>` where the work began elsewhere (the branch stands on another branch, such as `dev`, or holds earlier tasks, or the default branch of `origin` holds the work already), and where the first line says that the commit is not known. `NOT CHECKED: nothing to compare` is the right answer at a close with no changed file; at any other the work lies elsewhere: behind another base, in another repository, in a commit that is not checked out, or in files that git ignores, which are read only where the `--plan` list names them. Before a change is made, `--symbol <name>` lists the readers of that name all the same. In the file list each path stands first on its line or in backticks; a bullet, a number, a checkbox or a table cell before it is fine, and a line that names no path covers nothing. Every path in backticks that is there is read (a folder behind the first one is written `docs/`), but only the first path of a line, with the list that goes on from it, shows that the plan's work was done. Neither does a file right behind or directly below a label of its own, `Files NOT to modify:`: a change there is reviewed and named with the plan's line. Other wording (`(read only)`, a sentence) decides nothing, and a NOTE names the line to check; put a heading or `Files to modify:` over what follows such a list. Where other sessions work in the folder too, add `--tip <commit or tree id>` with `--base <commit before the work>` (`--tip` alone starts at HEAD): the script then reviews the change from the base to it and nothing of the folder (one session had committed 9 files, and the comparison with the folder listed 625). It counts and names the uncommitted paths it left out; a file of yours among them is not reviewed. The script reads nothing for you: every UNKNOWN it prints is still yours to open. A session short of context runs the review in a fresh context instead: [fresh-context-review.md](fresh-context-review.md).

### Step 0: Dependency & Blast Radius (produces a LIST, not an opinion)

**Run this before steps 1–6 — and ideally before the change itself.** Step 7 is *documentation*
impact: which docs to update afterwards. This step is the other question entirely: **what does this
change break?** Nothing else in this pipeline asks it. For consumers that no symbol names
(readers of a table, screens, roles), ask the questions of [affected-area.md](affected-area.md).

For every symbol the diff adds, removes, renames or changes the signature of, enumerate its
dependents and **write the list down** (Step 6 finds the tests by going on from each one to its own users, as [which tests](tests-by-area.md#1-the-area) says; those further files need no entry here):

```bash
git diff --name-only --no-renames <base>                    # the changed files; <base> as the script's first line names it
git ls-files --others --exclude-standard -- <source-roots>  # new files not yet added
git grep -n --untracked "<symbol>" -- <source-roots>        # every reader, per changed symbol
```

Then, for each dependent, record one of: *checked and unaffected* · *checked and updated* ·
**UNKNOWN**. An entry you did not open is `UNKNOWN`, never "assumed fine". When the change alters
what a signal means or when it is set, read each reader of it starting at its function's comment, and
check that comment too: it can describe the old condition without naming the signal, and then a
search for the signal does not list it (seen once: it stayed wrong while the README beside it was
updated). Search the old wording as well; that finds only a comment that repeats it.

**Logic that moved and should behave as before is run, not read.** Name all public functions on the
changed path and feed each the same inputs in its old source (`git show <base>:<path>`, run under its real
module name in a process of its own) and in the new one; compare answers, counters and log records, and
prove the comparator on an equal pair and a planted difference. 49 route tests passed while a public
function had stopped counting one kind of input. Report it even when no route reaches it: a later caller will.

**Why this is a step and not advice.** In one measured window a session changed a flag and reported:
*"Four sites set `<flag>`; I checked two, assumed a third, never opened the fourth."* The outcome
was a live production regression. An impact tool built for exactly this in the same window had its
corpus maintained **738×** and was asked **5×**: *measured and wired in are independent properties, and
only the second changes outcomes.* A dependency check that produces no artifact is not wired in.

**State the instrument's limits next to its answer**, or the list will be read as complete when it
is a floor:

- A caller list derived by grep or by a generated index is typically a **subset** — dynamic
  dispatch, reflection, string-keyed lookup and config-driven wiring are invisible to it.
- Plain `git grep` and `git diff HEAD` see tracked files only: [how to count untracked files](reading-gate-output.md), § 7.
- Any authored (hand-maintained) dependency record is a claim about the tree, and can be stale in
  both directions at once.
- So an impact answer is a **floor, not a complete set**. That is fine — but only if it is said at
  the point of use, not in a caveat elsewhere.

If the project ships a diff-driven impact tool, run it here and paste its output. If it does not,
the three commands above are the minimum.

### Steps 1–6: Code Review and Convention Compliance

Before Step 1 read the team's own review rules, `.ai/review-rules.md`, whole and as they stood before the change:
[where they lie, and which version counts](reader-brief.md#the-teams-review-rules) (only that section: the rest of that page is
another reader's brief). What stands in the file's comment block only shows the form. A finding that a rule backs names the rule's
id, here and in the report, and the report says which version you read.

1. **High-Level Conceptual Review** — Does the solution align with requirements? Any design flaws?
2. **Detailed File-by-File Review** — Check every function for correctness, edge cases, resource cleanup
3. **Project Conventions Review** — Hold the change against what this project has written down (its rules file, its own skills, the installed conventions skill for the language), never against the habits of another stack, and name in the report what was read: [Step 3 of the checklist](review-checklist.md#step-3-convention-compliance).
4. **Self-Challenge** — Ask adversarial questions: "What could go wrong?", "What if input is empty?"
   **The sharpest question is not "is my reasoning correct?" but "what did I not look at, and how do
   I know that list is complete?"** — [claim-boundaries.md](claim-boundaries.md)
   carries four measured cases where the reasoning was right about everything it examined and the
   conclusion was still wrong, so re-reading confirmed it every time: a candidate nobody enumerated,
   two derivations that agreed while **two of the consumer's three inputs** were missing, a coverage
   caveat that did not gate its own headline, and a pytest **collection** error written into a
   hand-off as "the tree does not import". It also holds four shorter cases, where a status word or
   a figure stood in for what it summarises, and what a quoted timing or a sweep's zero has to say.
   Before a count, a sum or a zero goes into the report: [figures-in-a-record.md](figures-in-a-record.md).
   Three further verified traps: (a) any claim grounded in a NAMED config/settings field is
   unverified until the field's description/usage is read — a name that pattern-matches the claim
   ("tolerance" ≈ leniency) is a false friend; (b) every COUNT written into a ledger/changelog entry
   (samples changed, files touched) must be recomputed from the diff at write time — working memory
   reliably holds an earlier edit-pass's number — and a figure CORRECT when written goes stale if
   editing continues afterwards, so write derived numbers in the LAST edit of the task, or scope
   them explicitly ("at the end of the review pass") — and when a change was applied partly by a
   script and partly by hand, **never quote the script's edit-list length as the change's size**:
   a 14-entry `EDITS` list plus 2 hand edits became "15" (neither number) in four documents in one
   pass, and every consistency check passed because the documents agreed with each other and only
   disagreed with the tree. Derive the figure from the backup→live diff, and say which quantity a
   count describes ("14 of the 16 edits are in this script"); (c) if the task appended to a shared `.ai/` data
   file, re-open the file's governing skill and re-validate your own entries against the CURRENT
   rules (a concurrent session may have tightened them mid-task; the lint enforces only a subset).
   Three more, all from reviews that *looked* thorough and were not: (d) **tracing what the logic
   does is not a correctness review** — the trace must be diffed against the FORMAL reference
   (approved Gherkin scenarios / acceptance criteria) **line by line, by name**. An accurate trace
   that is never checked against the letter of an already-approved scenario reads as diligence but
   isn't: one self-review correctly traced that a PATCH route's new fallback let two mutually
   exclusive fields coexist, then documented it as an "accepted trade-off" — it silently violated
   the spec's own scenario (a patch that sets the second field clears the first), and an
   external P1 review caught what the self-review missed. (e) When a fix
   touches an N-boolean interaction, **enumerate the full 2^N truth table** and confirm test
   coverage for every cell — a bug report naming 2 of 4 quadrants tempts a fix-and-test-those-2
   response that leaves the rest unverified. (f) A behavioral claim documented in one place is very
   likely echoed in a sibling doc — **grep the SAME claim across ALL docs** (feature README vs. spec design.md)
   and, when users see it, across every repository of the feature (templates, stubs, browser scripts, test fixtures) before you call its correction or removal done. (g) If the change **relocated a
   validation gate** ahead of a charge/dispatch/side-effect point, enumerate every upstream cause
   that can now reach it and check the existing message still tells the truth for each — a gate that
   absorbs new causes inherits the duty to name them. Moving a completeness check
   pre-dispatch correctly stopped a doomed generation from consuming quota, and simultaneously made
   it the sole speaker for an upstream processing failure, telling a user who had completed the
   whole session that their input was missing: a silent failure became a confidently WRONG
   explanation. Stating a symptom as the cause is a new user-facing defect, not a neutral refactor.
   (h) If the fix landed in ONE implementation of a strategy/protocol seam, enumerate the siblings
   (grep the interface method) and check each before closing — including which implementation is
   the configured DEFAULT, since that is where an unfixed copy hurts most. A review comment naming
   the shared caller is evidence the defect lives at the seam, not in the leaf you opened first
   (the stereo/mono batcher pair: the sibling left unfixed was the default). **"Production doesn't
   run that implementation" is a traffic claim, not a safety argument** — dismiss a sibling by
   MECHANISM, in terms of its own code path, because a traffic-share dismissal expires the next
   time someone flips an env var. Resolve the default from the config's own default AND every
   compose or deploy pin, which disagree here: a pipeline-mode setting defaults to `mono` in both
   `config.py` and `docker-compose.yaml` while only the deploy configs set stereo. The inverse shape
   is the same finding: **a bound/guard present in one implementation and absent in its sibling is
   a half-applied fix** — the local storage fake already had an LRU byte cap commented as "a dev-only
   memory leak" while the production storage backend had none, and the local-storage flag
   defaults to `False`, so the *unfixed* sibling was the one running in production. On finding a
   cap or eviction policy in any protocol implementation, open every sibling; and keep siblings
   behaviourally identical on the contract itself, or a test against the mock proves something
   untrue of production. (i) **Write the source next to any derived rate (X/day, N% of Y) at the
   moment you write it** — the citation is what makes a number falsifiable, and an uncited-but-true
   figure is one review pass away from being "fixed". An uncited "34 End-presses over ~4.5 days" was
   self-reviewed into a *wrong* correction by reconstructing a provenance from the nearest plausible
   neighbour; the real window sat in a task doc one file away, and the original number was right. A
   correction carries more authority than the claim it replaces, so before correcting anyone's
   number (including your own) search the whole artifact set, not the document you happen to have
   open — and read the staged-but-uncommitted diff, which is where the last session's findings sit
   unindexed. (j) **Before acting on a checker you wrote during this task, certify it with the seam** —
   `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/probe_checker.py" --cmd '<check with {file}>' --positive <must-match>
   --negative <must-not-match>` (exit 1 = blind or over-matching; paste its stamp beside the number). `--cmd`
   runs in cmd.exe on Windows, where single quotes are ordinary characters and `|`, `&`, `<`, `>`, `^` and
   parentheses are shell syntax: write the check as a Python script that takes the file path;
   `--script <checker.py>` replaces `--cmd`. An in-session verifier gets less scrutiny than the artifacts
   it judges, yet its verdicts drive the edits. Five of one session's "blocker" findings were its own parsing
   bugs (quote-stripping, a leading `-` parsed as a grep option, an unanchored whole-file substring
   check); the failure is symmetric, since a silently-broken checker's clean pass would bless a
   defect. A zero or a wall of findings from an unprobed checker is unproven either way. **This
   step ran at task END for a month while the blind instrument had already driven the edits** —
   which is why the script exists and belongs at the moment the checker is written. Two shapes the
   probe cannot see for you: a manifest check cannot flag a file that was never in the manifest
   (pair it with a set-difference against the live tree), and a self-check whose fixtures share
   provenance with the code under test measures well-formedness, not validity.
   **The probe answers "can this checker see?" and nothing about whether your FIXTURES model
   anything real — the measured ways a green probe certifies a wrong instrument are in
   [fixture-design.md](fixture-design.md):** a negative fixture that does not
   *resemble* the target; a probe aimed at the pure half while the network-adjacent half held the API
   semantics; fixture **decay**, where the commit that fixes the defect breaks the fixture; **shared
   provenance**, where inverting the match took a live count 16 → 51; a marker-gated linter's silent
   zero for files it never opened; and a text match that never normalised CRLF.
   A positive must resemble the target too: plant the defect on a line shaped like its real lines.
   (k) **Reading your own side of a contract cannot establish what the other side populates.**
   Two claims about a resume-resolution contract were refuted this way: the producing side was never
   opened, and the consuming side's code was consistent with several possible producer behaviours.
   When a finding depends on what another component sends, read that component — or mark the claim
   UNKNOWN with both quotes. (l) **A scoped edit can be unfixable inside its scope, and the fix for a
   scoping finding is what exposes it** — when the correct fix requires a file the task excluded, say
   so and escalate; do not ship the best edit available inside the boundary and report it as the fix.
   (m) **A commit message, or a commit id in a record, is a prediction until the git state is final** — after any
   rebase, amend, or restack re-read the message (a later rebase falsified two claims in one), and check
   each id that a record cites with `git merge-base --is-ancestor <id> <pushed head>`, in that id's repository:
   `git cat-file -e` still finds a reworded commit's old id, and one stood in two records. (n) **In a reply you
   requested, the aside can be the finding** — a cross-repo answer's parenthetical "do not confuse this with X"
   WAS the result, and was nearly missed because the reply was read against the question list instead of read
   whole. Read a delegated answer for what it volunteers, not only for what you asked.
5. **Document Findings and Implement Fixes** — Fix each issue found with clear reasoning.
   A written-down fault ends in one of three ways: **fixed** in the commit that will be merged; **no fault**, by a proof that it is none or cannot be reached; or **left** by the person's own word on that one fault.
   What an earlier reader, test or walk wrote down counts too, also what was set aside as small or old: draw the change's list by
   [open-faults.md](open-faults.md), and give each open row and each row `no fault` with its proof in the report; the line `Read by:` stands there among the closing lines.
   **The fix pass is not safer than the original work, and the review that produced the fixes does
   not certify them.** Measured three times independently: a stacked-PR research round where *each*
   verification pass found defects introduced by the previous pass's fixes (2026-08-04); a prompt
   review whose fixes "introduced defects at roughly the rate they resolved them" (2026-08-19, RG1);
   and a plan revision whose second pass found three errors, **all three introduced by the first
   pass's own correction** (2026-08-19). So: re-run the review over the diff the fixes produced, not
   over the original artifact, and **re-derive every figure a fix touched** rather than carrying the
   pre-fix number forward. A correction carries more authority than the claim it replaces, which is
   what makes an unreviewed fix round expensive: [how to review one](fix-rounds.md). Its reader's brief also sweeps the files the diff did not touch (note 2a). How many readers a patch gets and the order of a batch's close: [effort-weights.md](effort-weights.md). Text that others act on (a rule, a step, a printed message) is read with the cases of [rule-text-review.md](rule-text-review.md) before it ships.
6. **Run Linting and Diagnostics** — `read_lints` on all modified files, and each check command of AGENTS.md § Commands once, after the last fix, on the tree the review reads; of the tests only those of the affected area, and the whole suite where [which tests](tests-by-area.md) asks for it. A check command is one the section labels as a check (`Test command:`) and that only reads and reports; one that starts containers or reaches a network or a paid service also needs the section's word that this is safe unattended. Decide each by the [Step 6 checklist](review-checklist.md#step-6-linting), and list the rest as not run, with the reason. A close runs none only when it changed no tracked file and added no new one, outside `.ai/`, `.specs/` and `tasks/` (`git ls-files --others --exclude-standard`). Inside a batch the gates run at steps 4 and 7 of [effort-weights.md](effort-weights.md) § 1, not per patch.
   **Before quoting any gate result, check you are reading the question you actually asked** —
   [reading-gate-output.md](reading-gate-output.md) carries measured cases
   where the command ran, exited as designed, printed a true statement, and answered the wrong
   question, among them `--stat` bars that rescale, a test that reads another branch's file **off disk**, a gate
   that **started before** the file it judged or ran on another commit than the one meant, an
   `||`-chained redirect that faked a data-loss alarm, a blob-to-worktree comparison that is really a
   **line-ending** test, a zero with no denominator, and a red that the unmodified base shows too: run
   the failing ids there before you write "green", "clean" or "not mine". That page's § 7 lists command shapes that exit 0 and answer another question: look yours up before you quote its output.

### Step 7: Documentation Impact Analysis

After code review is complete, check whether any project documentation needs updating.

#### 7a. Identify Modified Files

List all files that were created, modified, or deleted during this task. When the work implements a spec, first tick each row of the spec's Documentation Impact table against the diff, then run 7b's matrix sweep; an unticked row is a finding, never skipped. Look through the commits the task made for keys, private files and pointers to them ([the commands](../../commit-message/SKILL.md#commits-that-are-made-already)). When a team map lists a service the task changed, check its row too ([Step 7 checklist](review-checklist.md#step-7-documentation-impact)).

#### 7b. Consult the Documentation Impact Matrix

For each modified file, check the project's own code-to-docs matrix, else the sample in
[doc-impact-matrix.md](doc-impact-matrix.md), to determine which docs might be affected.

#### 7c. Read and Evaluate Affected Docs

For each potentially affected documentation file:

1. Read the current content
2. Check for:
   - **Stale information** — Does the doc describe behavior that changed? A documented *platform
     limitation* is a dated fact, not a permanent one: when a provider ships a feature adjacent to a
     documented workaround, re-verify the limitation before planning around it (WebSearch/WebFetch
     the changelog). State precisely which half moved — platform-limitation claims have two
     independently-movable parts, the constraint and the workflow step it forces, and a release can
     invert either alone. GitHub's stacked-PR preview did not remove the base-lock 422; it removed
     the *need* to fight it, so calling the 422 "historical" was wrong in the opposite direction.
   - **Missing information** — Does the doc omit new functionality? For any documented state
     machine or lifecycle, also ask which real-world terminations are ABSENT — omission misleads
     without contradicting: a status lifecycle can be true for every ordinary exception while the
     path that actually kills jobs in production (OOM/SIGTERM ⇒ `CancelledError`, a
     `BaseException`) walks past every documented handler. Document the kill path beside the happy
     path; a contradiction grep finds nothing here, so omission needs its own question.
   - **Contradictions** — Does the doc contradict the current implementation?
   - **Broken references** — Do links or file paths still resolve?
   - **Stale line-number citations** — if the task INSERTED code into any file a doc cites as
     `file.py:NN`, grep the doc for `<filename>:` and re-derive EVERY cited line (grep the symbol);
     "is the new row present?" and "are the existing rows still true?" are different questions, and
     the second is the one that silently breaks. Prefer symbol-anchored refs in new docs.
     **Partition the citations by owner before touching anything** — the re-derive rule says what to
     recompute, not whose file you may edit, and the single-writer rule says you may not touch
     another session's. Three cases: **yours** → fix, and switch to symbol anchors so the next
     insertion cannot break them; **another session's living doc** → do NOT edit, report the
     re-derived numbers so its owner can apply them (one 126-line insertion staled five sibling
     docs, two belonging to a different in-flight workstream); **a dated audit/retro artifact** →
     leave it, it was true at its date and rewriting it falsifies the record. Re-derive by symbol
     (`grep -n "def <name>"`), never by arithmetic on the insertion size — the same insertion moved
     one function 314→435 and another 526→663, different deltas in the same file.
3. If no issues found, move on

#### 7c-extra. Prompt Cross-Reference Sweep (prompt text was modified, in a file of its own or in code, or a plan, spec or review holds a draft of it, or the code of a call to a model was changed)

Is it text that a product sends to a model, or the code around such a call? Open [prompt-review.md](prompt-review.md) first and answer its questions one by one; new or repaired text for it follows [writing-a-prompt.md](writing-a-prompt.md). Then, for every prompt:

1. When a behavioral feature is removed or added, search the whole prompt, with its injected partials and sub-prompt files, for every phrase that implies or enables it, the passages on errors and fallbacks first.
2. A single stale reference in a downstream partial is enough for the model to revert to old behavior — treat every mention as load-bearing.
3. Check newly written sample phrases against the prompt's Prohibited Language and Variety sections to avoid introducing contradictions.
4. Also when a rule is added or strengthened: re-read its exceptions and examples, and find every other rule on the same decision; a pointer between prompt parts must contain the rule it names ([checks 4 and 5](review-checklist.md#7c-extra-checks-4-and-5), and [five more for a product's prompt](review-checklist.md#7c-extra-checks-of-a-products-prompt))

#### 7d. Update Documentation

For each doc that needs updating:

1. Update the content in-place to match the current implementation
2. Preserve the existing style and structure of the document
3. Do not create new documentation files unless the change warrants it (new feature README, new onboarding doc)
4. If a new feature was created, ensure it has a `README.md` in its feature directory
5. Before a part of a prompt, a rule or a doc goes, list its duties: each gets a new place or a decision that it ends. A paragraph cut as a
   duplicate is first laid beside its twin, item by item, because the twin may lack one

#### 7e. Report Results

Fill in section 7 of the report. If no documentation was affected, state: "No documentation updates needed."

### Step 8: Learnings Extraction & Changelog

After the review is complete, extract and record learnings (at a light stop that a later session will close, this waits for that close; a sub-agent runs no `task-learnings` here and drafts as item 4 says).

Invoke the `task-learnings` skill to:

1. Review the entire task for discoveries, surprises, and corrections
2. Include findings from the review itself (steps 1–7) — if the review caught issues, those are learnings too
3. Classify findings as project-level or task-specific
4. Append project-level findings to the session's own file in the learnings store: the one path under `.ai/learnings/` that `learnings-file` printed when the session asked for it, once, at its first lesson, which may be this one. If the brief or the routine that runs this review names
   another writer for the learnings entry, the changelog entry, the hypothesis or a rule change, draft each in your
   return, name that writer, list each as not done, and append or edit none, whether or not infrastructure files changed.
5. Update project rules if any convention gaps were found (unless item 4's other-writer rule applies)
6. **If the task or steps 1–7 changed a rule, a skill, a convention file or another AI infrastructure file**, the task's own
   deliverable included, read the `ai-changelog` skill and append the
   appropriate changelog entry to `.ai/ai-changelog.md` (unless item 4's other-writer rule applies).
7. **After writing a changelog entry**, read the `ai-improvement-tracker` skill
   and evaluate whether the change warrants a testable improvement hypothesis

### Step 9: Close Self-Challenge (MANDATORY — it is not step 4, and it runs LAST)

Steps 1–8 review the work against itself. This step asks the different question, and it must
produce an explicit **findings-or-none** result before you write any handoff or completion report.

**Why this is a separate step and not a rerun of step 4.** In a measured corpus of 303 sessions an
operator hand-pasted an adversarial challenge in **114** of them, and it found a real defect nearly
every time — including **four defects in one session *after* this very review had already passed**.
Sessions that declared themselves done and were then challenged yielded real defects at **65%**
(70 of 107). The mechanism is exact: step 4 asks *is my reasoning correct?*, which **confirms**;
this step asks *what did I not look at?*, which **searches**. A review that grades the work against
its own description cannot see a requirement the description never mentioned.

Run all four, in order, and answer each in writing:

1. **Is it detailed enough? Have you missed something?** Say what the challenge changed —
   including **"nothing"**. A silent pass is not a result.
2. **Re-derive, don't re-read.** For every number and every citation you are about to ship, run the
   command again now. Re-reading confirms; re-running measures. Numbers written from memory and
   citations recalled from an earlier read are two of the most frequent defects in the corpus
   (~49% of sessions each).
3. **Check the gate against its diff, not against your description of it.** For each gate you claim
   passed: did it actually run, over the files you actually changed, and finish? Print the
   denominator beside every zero. A green gate says nothing about a rule it does not encode: before asking for a push, measure each stated operator rule itself.
4. **Name what you did not look at, and say how you know that list is complete.** If you cannot, the honest output is UNKNOWN plus what would settle it.

Then finish what is this session's own and save what the close would lose: the lines on open items, on losses and on this session's own
texts in [Step 9 of the checklist](review-checklist.md#step-9-close-self-challenge-mandatory--runs-last).

Report the outcome in § 9 below. **A challenge that reports no findings is a valid result; a challenge that is skipped is not**,
and nothing else in this pipeline detects the difference — which is precisely why an operator had to type it 114 times.

## Output Format

Present the review results using this structure, and **say each fact once**: a section whose facts stand above names the place ("point 2 above"), and lines with nothing to say share one, `Nothing under: <their names>`. Fill in section 0 last and keep it on top (where the project's rule files set the words that open every report to its operator, that rule stands above this order: those words first; then the reply's status lines, `Needed from you:` before the others; then the close line and the Step Inventory):

```
## Post-Task Review

### 0. Close State and Step Inventory (REQUIRED — the operator reads this first)
{what the person has to do: each act, where, and what waits for it, or "nothing". In the same list at most three places for their own eyes, each with path and line and what could be wrong there: first what the second reader left open, then a refusal that was taken out, a promise to callers that changed, a call that reaches outside, a place where you were unsure. Left out where the reply's own status lines above say it}
{how they see the result themselves, by a command, a page or a file, and what still runs, with the way to stop it; left out where the lines above say it}
{the line `uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/close_state.py" --slug <slug> --paths <task paths> --finished [--base <commit before the work>] [--running "<what still runs>"] [--scratch "<your scratch folder>"]` prints, pasted as printed with the line above it; `--finished` at the task's own close only, never at a stop before it ([effort-weights.md](effort-weights.md) § 3); `--paths` takes plain file or folder names, no patterns; a task that changed several repositories (a team project and its services) gives each one its own group instead, `--repo "<its top folder>" --paths <its task paths>`, repeated, as Step 9 of `review-checklist.md` shows; its lesson count reads the learnings store by slug, so a session with no task passes its lessons file's stem, `<YYYY-MM-DD>-<topic>`, as `--slug`; a lessons path (`.ai/learnings.md`, or `.ai/learnings/` and any file in it) is never a task path, so leave it out of `--paths`: passed anyway, it never makes the line `no`; the line goes above the Step Inventory or above one sentence naming which mandated steps ran and which did not, and never stands for the review}

| Mandated step | Ran? | Evidence / why not |
|---|---|---|
| Dependency & blast radius (step 0) | yes/no | {dependents found / checked / UNKNOWN} |
| Post-task review (steps 1–6) | yes/no | {the record that covers it, what was reviewed, and by whom: this session, or the named reviewer agents} |
| Documentation impact (step 7) | yes/no | {"section 7", or why not} |
| Learnings extraction (step 8) | yes/no | {"section 8", or why not} |
| Close self-challenge (step 9) | yes/no | {"section 9", or why not} |
| Each step of the workflow skill that governed the task, its gates and close steps included (one row each) | yes/no/running/n-a | {the record it left, or what is left} |
| Each step, reader or check, or a part of one, that a sentence of the project put off, made smaller or barred (a row of its own for each, also where something else was done in its place; the step's own row above then reads "in part" or "no", never "yes") | no, by the project | {what was left out; the sentence in its own words, and the file it stands in} |
| Backend restart (if backend touched), or any other gate this task triggered | yes/no/n-a | {command; of a restart also what shows it: a start time later than the last edit, or an answer that only the new code gives} |
| What people should see was looked at on the running app (`lemmi-ai-kit-qa:change-walk`, where that pack is installed; without it anybody's look counts that answers the same) | yes/no/nothing to see | {yes: who, or "its author only"; how many places, at which commit, with which account (its role, never the login) and browser state, and where the record lies; no: who lets it pass, or "nobody looked" with nobody to ask; nothing to see: the search that shows it} |
| Finished artifact read end to end (as it now stands, after the last edit; if this table goes into that artifact, answer this row only in your closing message) | yes/no | {what was read, whole} |

### 1. What Was Asked, and High-Level Assessment
| What the person asked for, or said yes to | State | Where it shows |
|---|---|---|
| {a row for each point of their own messages, and for each part of an offer or a table they agreed to} | {one of the six words of the checklist's Step 1} | {file, commit or output; for an easier way, what it lacks} |

- **Changed in what they had agreed to**: {by their own later word: ...; by this session: ..., or "nothing"}
- **Left out on purpose, or a rule bent**: {what, and why, or "none"}
- **Assessment**: {summary of conceptual review findings}

### 2. Findings and Fixes (steps 2 and 5)
{each issue once, with file:line and how it ended: fixed, in which commit and why so; no fault, with its proof; left or open, and whose it is}

### 3. Convention Compliance
{Any violations of project conventions; for `.ai/review-rules.md`, the version read, and the id of each rule that backs a finding, "no rule applied", or "no such file"}

### 4. Self-Challenge Results
{Edge cases, race conditions, or other concerns identified}

### 6. Checks
{what the lines `Checks:` in section 0 do not say: the result of a check without a record; each command not run, and why; for the tests the line of tests-by-area.md, section 5}

### 7. Documentation Impact
- **Docs checked**: {list}; for a spec, its Documentation Impact rows ticked or reported, and its CH rows listed (CH-nn and kind, or none)
- **Docs updated**: {list with brief description of changes}
- **No updates needed**: {list}

### 8. Learnings Extracted
- **Recorded**: {one line for each lesson: what it says, and the file it stands in, or "none"}
- **Left out**: {one line for each, with the reason, or "none"}
- **Rules updated**: {list of files updated, or "None"}

### 9. Close Self-Challenge Results (REQUIRED — "none" is a valid answer, silence is not)
- **What the challenge changed**: {findings, or "nothing"}
- **Numbers re-derived**: {which commands were re-run at write time}
- **Gates re-checked against the diff**: {gate → files covered → denominator}
- **Taken over from a helper or reviewer**: {each claim this report repeats: run again, by which command, or not run again; or "none"}
- **Still open, named nowhere above**: {the person's: ...; this session's own: done before this report, or why not}
- **Release steps**: {each step this task leaves that no merge does, as it stands in `.ai/release-steps.md`, or "none"}
- **Saved before the close**: {what would have been lost, and where it lies now, or "nothing"}
- **What I did not look at**: {and how I know the list is complete, or UNKNOWN + what would settle it}
```

## Important Notes

- Do NOT skip any step, even if the implementation seems perfect; only a light stop (effort-weights.md § 3) leaves Steps 0 to 8 to the task's close
- **Section 0 exists, and comes first, because prose did not work.** Four surfaces were told on one
  day that this review is mandatory, and the operator's rate of *demanding* it did not move — 27
  sessions before, 27 after. In a later window, with the inventory ninth and the close line last, people
  still typed requests for the review, the lessons or the close 29 times, across 23 of 92 sessions. When a
  task runs under a workflow skill, report both progress and close by that skill's own list of steps, and
  hold each step to its record before calling the task finished. Three rules keep it honest:
  **a "no" row with a reason is a valid result** and far better than a missing table; **"attempted,
  could not run" is its own state** — an environmental failure is neither a pass nor an open
  finding, so record it as blocked with the error, never silently omit the row; and **an informal
  self-review is not this gate** — reporting one as though it were satisfies the gate in name only.
- **A staged delivery never fires the "task complete" event these gates hang off.** When work lands
  in phases behind approval gates, no single moment looks like completion, so the checklist silently
  never runs. Treat each approved stage as a completion for gate purposes, or say in the stage report
  which gates are deferred and to when.
- Be thorough but efficient — focus on real issues, not nitpicks
- If no issues are found in a step, say so: "No issues found", or its name in the line `Nothing under:`
- Always run the check commands as the final step of code review (step 6) before proceeding to docs; a later edit to a file a gate reads voids that gate, so run it again
- **Coverage audit for research/spec-driven tasks** (step 1/4): verify that EACH adopted research or
  spec finding actually shipped in the edited files — not just that what shipped is correct. "Is it
  correct?" and "did everything that should ship, ship?" are different gates; convert a spec's
  reconciliation/finding table into a checklist and tick each row against the diff. **A green suite
  cannot close this gate** — suite verdicts answer "does what exists pass?", never "does everything
  required exist?". Two clean runs, a `--collect-only` proof and a stable-tree bracket all failed to
  detect a task whose `integration_test` requirement had no test at all; the nearest candidate
  mocked out the very collaborator it should have covered, which is the specific shape that makes an
  integration file *look* like coverage of the interaction it disables. Tick each per-task "Test
  requirements" clause against the written tests **by name**, and when a requirement is met by
  construction rather than by assertion, record it explicitly as structural coverage or the next
  reader counts it as tested. Apply this to your OWN prose too: before writing "covered by X" in a
  spec's change log (the overview's Changes after approval) or Status line, grep for the test symbol that actually calls the code — a correct
  trace of current behavior is not evidence a regression test exists. **For a multi-part change with
  a pre-edit backup, the backup→live diff is the scope-complete instrument, not the task's status
  line**: a prompt fix shipped "✅ DEPLOYED" with review and upload both green while an
  operator-approved rider in the same files was silently dropped — `diff backup live | grep '^>'` is
  a complete inventory of what actually changed, checkable against the approved scope item by item.
  When writing multi-part briefs, list scope items as grep-able markers so that check is mechanical.
- **Lint/refactor commits can hide behavioral deletions** (step 2): diff every file with a large
  net-negative line count and read the commit body for buried notes — a "ci: lint" commit can gut a
  feature. Orchestration surfaces (job-dispatch fan-out, executor payloads) need ≥1 test asserting
  the dispatch happened, and any dangling read-side check (e.g. a 425/job-status lookup) must still
  have a writer.
- **"Standardize X across files" tasks** (step 3): after applying the listed changes, grep for ALL
  remaining instances of the OLD pattern (and adjacent variations) — task-doc file lists routinely
  miss edge cases.
- **Rename/deprecation doc sweep** (step 7): after renaming/moving a session method, settings field,
  or flow handler — or marking a module deprecated — search ALL `.md` under `docs/` (including
  `FLOW-*` sequence docs) AND `backend/**/README.md` for the old name/classes, not just the feature's
  own README, as [rule-text-review.md, Searching for the old wording](rule-text-review.md#searching-for-the-old-wording) says. Distinguish a code symbol (stale → update) from a wire/event constant
  (`action.confirm_ai_end` → unchanged). Do the sweep at deprecation time, not at deletion.
- **Summarizer sweep when a doc gains an authoritative section** (step 7): an always-loaded summary
  outranks the doc it summarizes in agent attention, so the moment a doc gains a new authoritative
  section, every restatement of its *superseded* claim becomes the operative (wrong) rule. Search the
  summarizers for the doc's superseded claims as [rule-text-review.md, Searching for the old wording](rule-text-review.md#searching-for-the-old-wording) says and sync them in the same change — and search by the
  **source's own path/name** as well as by topic keywords, because an index line describes a doc
  without using the topic's words (a `.cursor/rules.md` index enumerating a skill's sections omitted
  a newly-added one; the topic grep cleared the file, the name grep caught it). The summarizer class
  is wider than the always-loaded set: `.claude/skills/**` counts too — a skill section enumerating
  a ledger's series is loaded whenever that skill runs, so adding a series leaves it silently
  incomplete for precisely the session that maintains the doc. Treat a spec's "explicitly NOT
  modified" list as a hypothesis to re-verify at implementation time, not an exemption: it was
  written before the doc's new content existed.
- **Published-surface audit on approach change** (steps 1/7): any statement already posted to an
  external surface (PR reply, review comment, task doc, hand-off) is a claim with a timestamp.
  If the approach changed mid-task, grep the published set for the abandoned plan's identifiers —
  the old branch name, "is closed", "still needs" — and post corrections BEFORE reporting
  completion, preferring to edit the superseded text in place (a reader can stop at the first
  reply). A count-based check ("36/36 threads answered") passes while the content is wrong;
  content-matches-final-state is the gate, not count-of-threads-answered.
- **Untracked-dependency check** (step 7): for every file the task created, ask whether a TRACKED file
  now references it — a test asserting its existence, a rule naming its path, a doc linking it. If yes,
  tracking it (or making the reference conditional) is a completion criterion, not a staging preference:
  the pair passes every local gate and breaks on a fresh clone. Cheap check: `git status --porcelain` for
  untracked artifacts, then grep the tracked tree for each one's path. It has two blind spots. (1) It
  **cannot see ignored paths** (`.ai/tmp/`, `.ai/handoffs/`): run `git check-ignore -q <path>; echo $?`
  (0 = ignored ⇒ do not cite as durable) and cite the tracked module or the re-derivation contract, not
  the scratch script that produced the number. (2) "not ignored" is **not** "tracked" — `.specs/` and
  `tasks/` are trackable but routinely left untracked. `git ls-files --error-unmatch` is the durability
  test: run it on every referenced path before reporting completion; a green audit over a dirty tree is
  scope-limited and the report must say so. The real question is "would this reference resolve in a clone
  of HEAD?" **Look the other way too, right before you present a gate:** grep `.specs/` and `tasks/`
  for this task's slug and its run folder's path (`git grep -n --untracked -F "<slug>"`, or
  `--symbol <slug>` for `review_core.py`; ignored folders by hand). Seen once, minutes after the gate's
  first search: a peer session's spec, which the session list did not show, called a figure unknown that
  this task then produced, and cited a file in an ignored folder. Tell its owner, do not edit it; cite a
  figure's value with its window and date, not a path that git ignores.
- **Doc-retirement gate** (step 7): before deleting any doc, enumerate its EXECUTABLE artifacts
  separately from its knowledge — grep it for fenced code blocks and "Reproduce" / "How to find" /
  query sections, and relocate each VERBATIM next to the step that needs it, not into a summary. A
  relocation pass naturally captures claims and obligations and systematically misses queries/repro
  steps; "the checklist survived" and "the means of executing it survived" are two separate gates.
  Partition targets by `git ls-files` first — the untracked half is unrecoverable. Derive the id
  prefixes from the retired file; grep the destination for them and write what each id means there.

See [review-checklist.md](review-checklist.md) for a quick-reference checklist.

## State Contract

- **State location:** Inline output (no persistent files created by default)
- **Side effects:** May update the session's own file in the learnings store (under `.ai/learnings/`), documentation files, project rule files
- **Idempotency:** Safe to re-run; appends to learnings, updates docs to current state
