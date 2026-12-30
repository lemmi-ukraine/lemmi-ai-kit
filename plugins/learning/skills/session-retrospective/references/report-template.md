# Session Retrospective Report Template

Behavioral findings lead. Every finding carries: session id(s), a redacted quote or metric, an
occurrence count (≥2 to be a pattern), and whether it's already captured in a rule/learning.

---

```markdown
# Session Retrospective: {date_range}

Generated: {current_date}
Sessions analyzed: {count}  (deep-dived: {n}, JSON-only: {m})
Sub-agents: {totalAgents} ({agentsWithErrors} with errors, {subDeepDived} deep-dived)
Period: {from_date} to {to_date}
Read: {the host whose sessions these are, and the machine: Claude Code on this laptop}. Not read: {each other
host and machine the team worked with in the period: Codex, a colleague's laptop; or "none"}

## Executive Summary

{3-5 bullets — the highest-impact BEHAVIORAL findings, each with its occurrence count}

## Prior-Report Reconciliation

{REQUIRED when a prior report exists (Phase 4h) — one row per prior P1–P5 recommendation.
Calibration: the 2026-06-22 report's "What Changed Since the 2026-06-21 Report" table.}

| Prior recommendation | Status now | Check performed |
|----------------------|-----------|-----------------|
| {P1: rule text} | applied {date} ({file § section}) / still open / superseded by {what} | {grep/read evidence} |
{still-open P1/P2 items are carried into this report's Recommendations explicitly}

## Behavioral Findings

### Recurring-Mistake Taxonomy
{Cross-session error patterns from errorTaxonomy + deep-dives. A mistake recurring across multiple
sessions is the highest-value finding.}

| Category | Count | Sessions | Sample (redacted) | Already covered? (effect join) |
|----------|-------|----------|-------------------|------------------|
| edit-stale-read | 20 | 0f65932c, 640fb5dd, … | "File has been modified since read" | Rule since {date} — 20 occurrences AFTER → prose failing, escalate Enforce-via |
{`edit-stale-read`: clients from 2.1.356 on no longer send "modified since read" (the count:
`parallel-session-safety`, section 3), and "not been read yet" only for whole-file saves, so a count that falls
across that version is no gain: name the clients of both windows}
{one row per recurring class; the last column carries the 4a effect join — covered-since date +
post-date occurrence count, and the escalation verdict when the trap recurs despite coverage}

### Tool Thrash / Wasted Effort
{From behavior.reReads / repeatedCommands / buildTestLoops / staleReadEdits + deep-dive thrash.}

| Signal | Evidence (session × count) | Interpretation |
|--------|----------------------------|----------------|
| File re-read ≥3× | learnings.md 7× (0f65932c), default.txt 6× (a45a6445) | Agent loses place in large files |
{one row per thrash signal}

### Workflow Friction
{Blocked skills, repeated questions, permission denials.}

| Friction | Occurrences | Evidence | Likely cause |
|----------|-------------|----------|--------------|
| Blocked skill invocation | plan-critic, branch-switch, commit-message | stats.skillsBlocked | Agent tried to call disable-model-invocation skills directly |

### Repetitive Questions
{Same AskUserQuestion theme across ≥2 sessions → a missing default/config/rule.}

| Question theme | Sessions | Suggested default to encode |
|----------------|----------|-----------------------------|
{one row per repeated question}

## User Feedback Analysis

### Corrections (user told AI it was wrong)
| Session | Quote (redacted) | Category | Captured in Rules? |
|---------|------------------|----------|--------------------|
{each correction — existence-verified}

### Preferences (how things should be done)
| Session | Quote (redacted) | Category | Captured in Rules? |
|---------|------------------|----------|--------------------|
{each preference}

### Redirections (approach changed mid-task)
| Session | What AI was doing | What user wanted instead |
|---------|-------------------|--------------------------|
{each redirection}

## Convention Gap Analysis

### Rules Enforced by User but Not in AGENTS.md
{Conventions the user stated that aren't captured}

### Rules in AGENTS.md That AI Violated
{Cases where AI broke an existing rule. PER FINDING: verify the rule's date predates the violations
(Phase 5 causation check) — quote the rule date. If the rule post-dates, mark "now covered" instead.}

## Skill Effectiveness

### Skills Used
| Skill | Times Invoked | Blocked? | Effective? |
|-------|---------------|----------|------------|
{from stats.skillsUsed / skillsBlocked}

### Skills Never Used
{Exist but not invoked in the period; for one whose `SKILL.md` was read as a file, the sessions that read it (`skillFiles` in `knowledgeUse.homeReads`): followed by hand, reviewed or edited}

### Missing Skills (Repeated Manual Work)
{Tasks done manually ≥2× that could be a skill}

### Usage Table (Phase 6)

{The window's usage table, pasted as printed after the window's one usage sweep and its usage table run
(references/kit-usage.md prints both and says how to read each part). Its parts follow here under their own
headings: Kit entities, Mandated skills, Never used, Unregistered names, Context tables, Tokens and Coverage,
with the join diagnostics of Coverage beside them. A cell that reads "not measured" stays so, never 0. No
count is a ranking, and low use alone is no reason to retire a skill. When the sweep or the table failed,
write "not measured" and the reason here.}

## Sub-Agent Behavioral Findings
{REQUIRED (Phase 3b) — never omit. If clean, state "sub-agents ran clean ({totalAgents} agents, 0 with errors)".
Volume: {stats.subAgent.files} agents, {bytes}, {msgs} msgs.}

### Sub-Agent Error Taxonomy (from `subAgentErrorTaxonomy`)
| Category | Count | Sessions | Sample (redacted `[id/sub]`) |
|----------|-------|----------|------------------------------|
{one row per non-zero category — same classify-by-origin-tool rules as the main taxonomy}

### Sub-Agent Deep-Dive (top ≤6 high-signal)
{Findings from the bounded deep-dive of emitted `sessions/sub/<id>/*.md`: errors hit, any
WRONG/FABRICATED result returned to the orchestrator, internal thrash — each with the sub-agent
transcript as evidence. State how many were scanned via taxonomy only (beyond the ≤6 cap). A
sub-agent digest shows what a helper handed back (a hand-back or structured-output call's input up to
`RETURN_PREVIEW_CAP` characters, a plain-text final report up to `PER_MESSAGE_TEXT_CAP`) and cuts every
other tool call's return to `ok` or an error line, so when a finding turns on text past those cuts,
say the digest could not show it rather than judging it.}

## Absence Sweep (Phase 4i)

{REQUIRED — the dog that didn't bark. Everything above is built from things that HAPPENED; the
extractor cannot emit an event for a thing that never occurred. Answer each ask explicitly.
"Nothing found" is a valid answer; silence is not. The last row also feeds the Pipeline Health
table's final row.}

| Ask | Answer |
|---|---|
| Which skills never fired while their job was done by hand? | {cause, not a list} |
| Which quality gate was never run in a window that shipped code? | {n} |
| What did the user approve repeatedly that never needed approving? | {n} |
| Which recommendation from the last report produced no evidence either way? | {INCONCLUSIVE, not "applied"} |
| What did the user have to ask for that the pipeline should have offered? | {n — list them} |

## Hypothesis Evidence (feeds hypothesis-validator)

{CONDITIONAL (4g) — include only when ≥1 PENDING hypothesis's Signal window overlaps this
period AND the data speaks. Report-only: statuses are the hypothesis-validator's to change.}

| Hypothesis (title + ref date) | Window state | Evidence FOR | Evidence AGAINST |
|-------------------------------|--------------|--------------|------------------|
{session ids / metrics per cell; "none observed" is a valid cell value}
{When the entry names `scripts/memory_routing_join.py`, its counts come from that script, run by the command on the entry.}

## Pipeline Health

{REQUIRED — fixed per-window trend table; consumed by hypothesis-validator and the
learning-consolidator. Data: aggregate.json, git history of `.ai/` data files,
`uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint learnings --list-entries --project "<absolute project root>"`; its exit 2 (a NOT CHECKED line, a store file or folder it cannot read; an `error:` line, `error: no such file: .ai/learnings.md, and no .ai/learnings/ folder`, no store at all) is a count not known, so the intake cells read "not measured", never 0. One table — not a dashboard.}

| Metric | This window | Prior window |
|--------|-------------|--------------|
| Sessions analyzed (deep-dived) | {n} ({m}) | {n} ({m}) |
| Main-thread errors — top categories | {cat: n, cat: n} | {…} |
| Sub-agent errors (agents with errors / total) | {n}/{N} | {…} |
| Knowledge use (`knowledgeUse`, summed over sessions): home reads README / skill / rule over tool calls, main · sub-agents; each rule's count (unlocated), main · sub-agents | {n}/{n}/{n} over {N} · {n}/{n}/{n} over {N}; {rule}: {n} ({n}) · {n} ({n}) | {…} |
| Learnings intake: added / drained since last window | {n} / {n} | {…} |
| Hypotheses: opened / validated since last window | {n} / {n} | {…} |
| **Findings the USER supplied that this data already contained** | {n} — list them | {…} |

{The last row is the pipeline's own error rate (§4i Absence Sweep). A finding the user had to
point out, which the extractor data already supported, is a defect in THIS skill — name it and
fix the step that should have caught it. The 2026-08-01 run scored 2: a zero-invocation skill
whose cause sat one join away in its own model-distribution data, and a permission-economy
question it never asked despite measuring the friction.}

{.NET build failures (MSBuild, C# compiler errors) count as `build-compile`; a report made before
that rule had them in `test-failure` or `runtime-exit`, so its counts move against this window.}

{Error counts from the Core build of 2026-12-16 on are not comparable with earlier reports: an
earlier build counted a shell result that only quoted "exit code N" (a search of a test file, a
digest) as an error, so its shell error counts read higher, and a report that compares says so.}

{Since v13 the sub-agent transcripts a fork's folder holds as copies count once: in the sub-agent
figures in the session that ran them or, when the run was not given that one's transcript, in one fork,
and in the kit usage and its tokens in the session that ran them alone; the copies of a session that the
window leaves out count nowhere. A window built by an earlier version reads
higher there: do not compare the two.}

{Since v12 a run counts what a fork's main transcript copied once, in the session it came from or,
when the run was not given that one's transcript, in one fork, and a digest marks text the host put into a session `HOST:`, not `USER:`.
A window built by an earlier version reads higher in calls, errors, messages and correction
candidates: do not compare the two.}

{Since v5, results the harness or a hook refused or stopped count as `environment`, and `user` in
`stats.skillInvocationModes` no longer counts harness-typed commands; a report that compares with a
window built by the v4 extractor says so, because that window's counts move against this one.
Since v6 the kit gate's move text behind the hook-error prefix counts as `environment`, not
`runtime-exit`, and sub-agent hook denials have a count of their own; a report that compares with a
window built by v5 says so. Since v16 the gate's other refusals count there too, no longer as
`test-failure` or `runtime-exit`; a report that compares with a window built by v15 says so. Since v17
what the host refused or stopped counts there and a usage limit once for each reset: no error count
compares with a window built by v16 or earlier, so this one starts a new base.}

{The Knowledge use row needs v7: a window built by v6 has no such counts, so write "not measured"
there, never 0. A session whose home reads are not counted adds its reason to the cell and none of
its tool calls to the sum, so the reads and the tool calls cover the same sessions; each home-read
count is a floor, and a rule's count can miss a shape or take one in (see `knowledgeUse` in
extractor-output-schema.md). The rule counts need v9: a window built
before version 9 has none, so write "not measured" for them there, never 0; a window whose rule
actions are not configured or not counted writes that reason instead of the counts. Since v15 a session
started above the project of the run counts only that project's READMEs, skill and rule files as inside:
do not compare its home reads with those of a window built by an earlier version. The same holds
between v15 and v16 for a run from a service of a specs layout or from a linked worktree.}

## Recommendations

### Priority 1: New/Strengthened Rules for AGENTS.md
{Specific rule text. Tie each to a recurring behavioral finding above.}

### Priority 2: Skill Updates
{Existing skills to modify, with specific changes}

### Priority 3: New Skill Candidates
{Repeated manual tasks warranting a new skill}

### Priority 4: New Learnings
{Findings recorded in this run's own store file under .ai/learnings/ (SKILL.md, Phase 7 step 2) — these feed /lemmi-ai-kit-learning:learning-consolidator. When `learnings-file` refused (exit 1 or 2), list each item here as not recorded}

### Priority 5: Workflow Changes
{Changes to the overall AI development workflow}

## Method note
Errors classified by origin tool (no content false positives). Deep-dive quotes existence-verified
against per-session transcripts. "Recurred despite rule" claims date-checked. Raw transcripts and
absolute paths are NOT included — only redacted synthesized findings.
Read for names: {date, places changed; or "not read for names"}. Extracts deleted: {date and time; or who
deletes them, and when} (both in references/report-gate.md).
```
