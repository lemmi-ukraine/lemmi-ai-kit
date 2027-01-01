---
name: scout-review
user-invocable: true
metadata:
  type: workflow
description: >
  High-precision multi-agent code review modeled on DoorDash's production AI reviewer:
  a cheap lead scout flags suspicious areas without verifying, two strong deep reviewers
  investigate the top leads beyond the diff (callers, siblings, tests, deletions), and
  every candidate finding goes through an adversarial disprove-it pass: the report holds
  what survives, and what stayed unsettled as a question. Use when the user asks for a
  "scout review", a "doordash review", a thorough high-signal review of a branch/PR/working diff, or wants to A/B reviewer model combos.
  Do NOT use for a quick single-file glance or style pass — a plain inline review is
  cheaper and faster there.
---

# Scout Review — notice cheaply, verify expensively, report rarely — [pack prerequisites](../../README.md)

Three-stage review pipeline. The design borrows the core lessons from DoorDash's
production code reviewer (careersatdoordash.com engineering blog, 2026):

1. **Separate noticing from verifying.** A cheap scout reads the whole change and
   flags suspicious areas as unverified *leads*. Strong reviewers then dig only into
   the strongest leads — the way a senior engineer reviews: hunch first, then dig
   selectively, never exhaustively line-by-line.
2. **Most bugs worth catching don't live in the diff.** They live in how the diff
   interacts with its dependencies and dependents. Deep reviewers must read beyond
   the hunks: callers, sibling implementations, tests, and what deleted code used
   to guarantee.
3. **Precision over recall.** Before anything is reported, the system attempts to
   falsify its own finding. A reviewer that spams gets muted, and a muted reviewer
   catches nothing. Silence is a valid, successful outcome.

## Usage

```
/lemmi-ai-kit-orchestration:scout-review                 # default combo: sonnet scout + fable deep reviewers
/lemmi-ai-kit-orchestration:scout-review opus            # combo B: sonnet scout + opus deep reviewers
/lemmi-ai-kit-orchestration:scout-review fable base=main # review current branch against main
/lemmi-ai-kit-orchestration:scout-review opus <PR-url>   # review a PR (fetch the diff via `gh pr diff`)
/lemmi-ai-kit-orchestration:scout-review scout=haiku reviewer=opus   # explicit override for experiments
```

## Model combos

| Combo | Scout | Deep reviewers + verifiers | When |
|---|---|---|---|
| `fable` (default) | `model: "sonnet"` | `model: "fable"` | Strongest verification tier |
| `opus` | `model: "sonnet"` | `model: "opus"` | Baseline / cost comparison |

Dispatch every worker through the `Agent` tool with the combo's model override. If a
model name is rejected by the harness (e.g. `fable` unavailable), say so and fall back
to `opus` for that role — never silently downgrade. When the user is comparing combos,
keep everything else identical (same diff, same leads cap, same budgets) and report
per-combo findings, wall-clock, and rough token spend side by side.

## Pipeline

All worker briefs are in [references/briefs.md](references/briefs.md). Fill the
placeholders; do not improvise leaner prompts — the guardrails in them are the product.

### 0. Scope + review profile (you, inline)

- For a pull request, settle its host and repository before the first read. This skill reads
  pull requests from GitHub only (github.com or a GitHub Enterprise host): on another host,
  such as GitLab or Bitbucket, say so and stop. When the name does not show which it is, go
  on if `gh pr view <n or link> --json url` answers, else ask. Take host, owner and repository
  from the link that call prints, also when you were given only a number: it carries a renamed
  repository's current name. Compare all three with the checkout's, which
  `gh repo view --json url` prints. When they differ, that call fails, or `GH_REPO` is set,
  say so, and go on only in a clone of the link's repository or of a fork of it: the reviewers
  read callers, siblings and tests there. Give every later `gh pr` call the link, never the
  number, which `gh` looks up in the checkout's repository or in `GH_REPO`'s, and every
  `gh api` call `--hostname <host>` and the link's owner and repository instead of
  `{owner}/{repo}`.
- Resolve the diff: working tree vs `HEAD`, branch vs `base=<ref>`, or `gh pr diff <link>`.
  If the diff is empty, say so and stop. Note its base revision for the deep
  reviewers' brief: `HEAD` for the working tree, `git rev-parse <ref>` for a branch,
  `gh pr view <link> --json baseRefOid` for a PR (the base branch's tip, as
  `pr-review-concise` pins it). The reviewers search that commit, and a clone can lack it, a
  fork's above all: `git fetch <url of the link's repository> <baseRefOid>` brings it. In a
  fork's clone, read a branch's `<ref>` as `branch-diff-review` step 1 does.
- Build a **review profile** — the domain-specific bar for this repo. **Start from
  the team's review-rules register** (`.ai/review-rules.md`) when there is one: read it
  whole, as it stood before the change
  ([which version](../pr-review-concise/references/reading-the-change.md#which-version-of-the-rules-counts)),
  and name that version in the report. Each rule block that is not retired enters the profile
  as written, with its id and severity (the commented-out block showing the shape is not a rule). Its
  owner already accepted those rules, so they skip the filter below. Then mine
  `CLAUDE.md`, `AGENTS.md`, the learnings store (`.ai/learnings/`), and nearby docs for invariants the
  register does not cover. Keep a mined candidate only if ALL hold (DoorDash's profile filter):
  - CI / typecheck / linters would NOT already catch violations of it;
  - it is NOT generic knowledge any strong model already applies;
  - you can point at concrete file-and-line evidence of it in this codebase.
- Cap the mined part at ~10 rules. Zero rules is fine; the pipeline still runs. A
  finding a register rule backs cites its id, and the register's severity words map
  to this pipeline's as [the severity table](../pr-review-concise/references/reading-the-change.md#severity-words) shows.

### 1. Lead scout (cheap model, read-only)

One `Agent` call, scout model, with the scout brief + full diff + profile. The scout
flags up to **12 ranked leads** — hunches with locations and a why — and explicitly
does NOT verify anything. High recall is its only job.

### 2. Deep reviewers (strong model, parallel)

Split the top leads between **two** `Agent` calls in a single message (reviewer
model). Each investigates only its assigned leads, reading beyond the diff, and
returns candidate findings with severity, exact `file:line`, a concrete failure
scenario, and evidence snippets — or discards the lead with a stated reason.

When another open change writes a stored state that this one writes too (a status, a flag, a session), add
that state as a lead, whatever the scout said, and give its reviewer both diffs: what does each change leave
there, and what does the other then find? They can share no line, and no diff shows it alone (seen: one
change ended a session that another was built to take up again, the gravest finding of that review).

### 3. Disprove-it pass (strong model, parallel, fresh context)

For every candidate finding, one fresh `Agent` call (reviewer model) whose sole job
is to **refute** it: find the guard clause, the covering test, the caller that never
passes that value. The proof decides: `refuted` names it, `survives` says what was tried. A verifier who
can show neither returns `unsettled` with what would settle it, and the finding becomes a question in the
report.

### 4. Report (you, inline)

- Lead with the outcome: N findings survived out of M candidates from K leads.
- **Critical/High** findings first, each with `file:line`, the failure scenario, the
  evidence, and a suggested fix. Direct language — no "consider possibly maybe".
- **Questions**: each `unsettled` finding in one line, with what would settle it; at most
  five, the costly ones first (money, a person's data, access or lost work), and say how many you left
  out. A question is no finding and no all-clear.
- Medium/Low collapsed into a short appendix list; never more than **10 findings
  total** — drop the weakest, say you dropped them.
- If nothing survived: say exactly that, plus what was checked. Do not pad.
- Close the loop: when the user accepts or rejects findings, record what the
  pipeline got right/wrong in this session's own `.ai/learnings/` file (the path
  `learnings-file` prints) — rejected findings are future
  profile filters, missed bugs (found later) are future scout hints. A miss that a
  human raised and that states a reusable team agreement is drafted for the owner of
  `.ai/review-rules.md` as a rule block, with a bad and a good example from that
  review and its provenance; the owner accepts it and writes it, never this skill.

## Adjudication — when two reviewers disagree, or a re-review must prove fixes landed

Five rules, each paid for in a gated review round:

- **Two independent reviewers need ADJUDICATION, not aggregation.** Merging their findings inherits
  both error sets. One CRITICAL was a third wrong and the disagreement was decidable in a single
  grep (an enum had exactly ten members and none was the one claimed), which dropped it to MAJOR.
  Where two reviewers conflict, run the deciding command; do not average or take the max.
- **Verify a finding's PREMISE separately from its conclusion before applying it.** A stated argument
  can be factually false while its recommendation is right, and the difference changes the shipped
  text: on a false premise the fix *replaces dead prose*, on the true one it *extends a live rule* —
  different wording, different placement, different scope.
- **A finding's cited location is where the reviewer NOTICED the defect, not where it lives.** Sweep
  for the concept, not the cited rule numbers; one fix applied only to the named sites would have
  shipped a block whose exhaustion test counted a new case its routing still could not reach.
  Report "N named / M actually carried it / K found outside the list".
- **A gate's product is a `(hash, verdict)` pair, so editing the artifact during the re-review that
  gates it destroys the review's only output.** The edit produces a third byte set no pair has
  reviewed. Land fixes in a *separate* pass with its own hash, however correct the fix is.
- **Withhold the prior round's findings from a re-review pair, and "did the fixes land?" becomes a
  measurement.** Blinded, one pair re-found **none** of 24 landed fixes; because it could not have
  been anchored to confirm someone else's list, that silence is positive evidence. A primed pair
  returning "all 24 confirmed" is indistinguishable from a pair agreeing with what it was shown.

## What the scout must sniff hardest (from DoorDash's miss analysis)

- **Deletions** — removed struct fields, config defaults, flags, interface methods:
  compiles clean, silently changes runtime behavior. Humans skim deleted code.
- **Cross-boundary drift** — one side of a boundary updated (an enum handler, an
  adapter, a producer/consumer pair) while sibling implementations were not.
- **Silent behavior changes** — same signature, different semantics: error handling
  that swallows more cases, cache misses handled differently, changed defaults.
- **Test code in a mixed change** — test files draw fewer review comments, not fewer
  defects (Spadini et al., ICSE 2018, not DoorDash): a new test that passes with the
  behaviour broken, or one that waits on a fixed delay or on another test. The full
  areas are in
  [reviewing-test-code](../pr-review-concise/references/reviewing-test-code.md).
- Whatever the review profile says has caused incidents here before.
