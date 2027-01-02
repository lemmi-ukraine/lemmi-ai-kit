# The report completeness gate — what it checks and why each check exists

`scripts/check_report.py` is the mechanical half of Phases 5–7. Every check below encodes a failure
**measured on the 2026-08-29 run of this skill**, where all three requirements were already written
in `SKILL.md` and all three were violated by the session that had just read them.

```
uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" \
  --report .ai/retrospectives/{date}-retrospective.md [--check sections|workers|durability|all] \
  [--journal <path to a Workflow journal.jsonl> ... | --no-background-workers]
```

Exit 0 = the checks that the summary names found nothing. Exit 1 prints one finding per line (stdout), summary to stderr. Exit 2 = bad
invocation, or the worker check could not measure. Never present a report, or claim the
retrospective is finished, under exit 1 or 2, with one exception: a run that nobody asked for does
not commit, so when the only finding is that its changelog entry is not reachable from `HEAD`,
present the report, say that the entry waits for a commit, and do not call the run complete.

## `--check sections`

Asserts every Phase-6 required section is present, matched against **heading lines only**.

*Why:* the 2026-08-29 report shipped without "Pipeline Health" — which Phase 6 names a Required
section — and without the template's User Feedback Analysis (4e) and Repetitive Questions (4d).
Three required analyses absent with no signal, because **a missing section reads exactly like a
section with nothing to report**. Unlike every other gate in this repo, it fails by looking finished.

*Why headings only:* the negative fixture (`fixtures/report_complete.md`'s sibling,
`report_missing_sections.md`) deliberately names "pipeline health" and "repetitive questions" in
prose. A whole-file substring checker scores it clean and cannot pass the probe.

## `--check workers`

Fails when any `.ai/dispatch/logs/*.out` has an mtime later than the report's. A run that fans out
through the Workflow tool writes no dispatch logs: pass each run's journal with `--journal PATH`
(the workflow's transcript folder holds `journal.jsonl`). A journal written after the report is a
finding, and so is a report whose `dispatched N == returned M + dropped K` line disagrees with the
journals' started and returned counts. When every worker returned inside the session before the
report was written, say so with `--no-background-workers`. A report that records a fan-out with no
logs of the date, no journal and no such statement makes the check exit 2: it could not measure.
The report records a fan-out when it says "dispatched" in any form (`**dispatched** 39` and
`dispatched: 39` included), and every `dispatched N == returned M + dropped K` line it holds is
summed against the journals, one line per wave.

*Why the exit 2:* on 2026-12-03 a retrospective fanned out 39 Workflow agents, its report recorded
`dispatched 39 == returned 16 + dropped 23`, and `--check workers` printed "0 finding(s) -- report is
complete" because `.ai/dispatch/logs/` did not exist: it had read nothing. Cannot-measure is never a
pass.

*Why:* W2 — the Phase-4e operator-correction sweep, which classified all 366 candidate messages into
24 CORRECTION / 18 PREFERENCE / 23 REDIRECTION with a grep-verified capture join per theme — was
dispatched at 16:47 and returned at **17:17**. The report was written at 17:04 and never mentions
it. No error, no timeout, no visible gap. Three of its seven themes were captured **nowhere** and one
was **contradicted** by `spec-driven-dev/SKILL.md:373`; all of it was lost until a later pass looked.

The general form matters beyond this skill: any workflow that fans out and synthesizes owes a
`dispatched N == returned M + dropped-with-reason K` reconciliation before the synthesis is written.
Otherwise the moment the writing starts silently decides the corpus.

## `--check durability`

Asserts the date's `.ai/ai-changelog.md` entry is reachable from `HEAD` — not merely present on
disk — and that it is this run's: a `### ` title under the date's `## ` heading names the
session retrospective ("Record the session retrospective of <since> to <until>": the skill asks for the window, which the next run's start reads, and the gate checks only the two words; an entry about the
`session-retrospective` skill does not count), because any same-day heading used to pass, so another session's entry of the same
day stood in for this run's record. Unless `--proposals-only` says the run applied nothing, it also
asserts that a companion hypothesis
exists for the same date. A run that nobody asked for, or any run in a project that keeps P1/P2 as
proposals, registers them in the entry and has no prediction to make, so `check_report.py --check durability --proposals-only` drops the
hypothesis requirement and only that one: the entry is still required and still has to be
reachable, because it is the only durable record of the proposals. A project whose own rule gives a
proposal no ledger entry and lets the session commit nothing, or an asked-for run without a yes to
Phase 0's commit question, runs `--check sections` and `--check workers` in place of `--check all`,
and its report says that durability was not checked and why: a check left out is stated, never
implied by a zero, and the next run's Phase 4h then has only the local report to reconcile against.

*Why:* on 2026-08-29 the changelog entry and 15 learnings existed **only inside a stash**.
`git show HEAD:.ai/ai-changelog.md | grep -c '## 2026-08-29'` returned **0**, while the report's own
header stated that this file "is what the next run's Phase 4h reads" and §7 pointed at that entry as
its durable record. Both statements were true about a file that did not contain it. "Wrote the
entry" and "the next run can read the entry" are different claims; the skill only ever checked the
first, by not checking at all.

The hypothesis half exists because that run wrote none — while its own P1-2 recommended giving
`ai-improvement-tracker` a firing seam *because* it has zero invocations across 191 sessions.

### When a peer holds the tree

Do not append to a reverted baseline. If HEAD is detached, paths are unmerged, `.git/rebase-merge`
exists, or a peer has just stashed your files, stage the ledger blocks under
`.ai/handoffs/{date}-retro-finalization/` with an explicit apply order and record that in the report's
completion-state section. Note that this check asserts *reachability*, not correct branch placement —
committing the ledger onto whichever branch happens to be checked out satisfies it and is still wrong.

## By hand: read the report for names

No check above sees a person. The extractor hides keys and e-mail addresses, because they have a shape; a
name has none, and `--check-file` passes it. So before the report or a part of it goes to anybody else (a
pull request, a message, a file that git holds), read it once from the first line to the last for that
alone: a person, a customer's company, a street, a phone number, a quote that gives its speaker away. Write
the role instead ("a guest", "the reviewer"), and say in the Method note that it was read and how many
places were changed. A report that stays on this machine says "not read for names" there, so that nobody
sends it on by mistake.

## Last step: delete the extracts

The folder that Phase 1 wrote into (`.ai/tmp/retro/`, or `.ai/tmp/retro/<service folder name>/`) holds what
people typed over weeks, and no later step opens it. Once every quote has been found (Phase 5) and this gate
has ended with 0, or with only the finding that the exception above allows, delete it, all but a service's
folder inside it, which is another run's, and write into the Method note that it is gone. A question that
comes later is answered from a new run, for as long as the host keeps the transcripts. A run that ends before
its report is done deletes its folder in the same way, or names it in the hand-off with the session that will.

## Probing the gate

The probe caught this checker **blind on first write**: a date guard made `--check sections` exit 2
with empty stdout, which a caller reads as "no findings". Re-probe after any change to
`REQUIRED_SECTIONS`:

```
uv tool run --python "~=3.11" python -B -E "${KIT_CORE_PLUGIN_ROOT}/skills/post-task-review/scripts/probe_checker.py" \
  --cmd 'uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --check sections --report {file}' \
  --positive "${CLAUDE_SKILL_DIR}/scripts/fixtures/report_missing_sections.md" \
  --negative "${CLAUDE_SKILL_DIR}/scripts/fixtures/report_complete.md"
```

Recorded verdict: `probe_checker: positive=4 negative=0 verdict=CAN-SEE`.

**Known residual.** `REQUIRED_SECTIONS` duplicates `references/report-template.md` instead of
deriving from it. If the template gains a section the gate does not, the gate returns a clean zero
for an incomplete report — the exact defect it was built to catch, one level up. Deriving the list
from the template is the right fix and is not yet done.
