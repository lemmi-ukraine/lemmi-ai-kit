# Join diagnostics — proving the labelled set is not a biased sample

Loaded on demand from `metric-validity-check` Phases B and C. Read this when there is no foreign key
between the outcome label and the artifact, when the match rate is below ~90%, or before you test a
model judge's score ("Measurement traps from past runs" below). (That 90% and the ~50% floor near
the end are **chosen, not derived** — no source sets them. Treat them as prompts to think, not
thresholds to pass.)

## Why this is not paperwork

Joining a label to an artifact by anything other than a key is **record linkage**. Its defining
hazard is that linkage error is *not random*: the records that fail to link differ systematically
from the ones that succeed, so the joined set is a biased sample and every downstream comparison
inherits the bias.

Measured magnitudes from the linkage literature (Harron et al. 2014, *BMC Med Res Methodol* 14:36 —
<https://pmc.ncbi.nlm.nih.gov/articles/PMC4015706/>):

> estimates of difference in rates were biased by up to 38% for a match rate of 70%, rising to 53%
> for a match rate of 10%

and ~112% when the error was non-randomly distributed with respect to the outcome. Harron et al.
2017 (*IJE* 46(5):1699–1710) name the three mechanisms — **attenuation**, **reduced power**, and
**selection bias** — and state the reason plainly:

> linkage errors do not always occur randomly, meaning that particular subgroups of individuals are
> often over- or under-represented amongst records affected by linkage error

The audit this skill comes from lost a headline finding to exactly this and nothing else.

## The nearest-match join, written out

Within each user (never across users), for each label event, choose the artifact with the smallest
positive gap `label_time − artifact_time`, subject to a stated maximum window.

Three decisions must be *written down*, because each silently changes the result:

1. **The window.** Derive it from the product's timing — where does the app fire the survey? — not
   from what makes the numbers work.
2. **The tie rule.** What happens when two artifacts are equidistant, or when two labels claim the
   same artifact. State it even if it never fires; a rule that fired zero times is a fact, a rule
   that was never defined is a gap.
3. **Direction.** Labels almost always follow artifacts. If you allow negative gaps you are matching
   a rating to a session that had not happened yet.

## The seven diagnostics, with the write-up format

> **Emit the diagnostics from the join itself, or three of them become unrecoverable.**
> Measured while validating this skill: a join artifact that stores only the *chosen* match and its
> gap cannot afterwards answer #1 (labels that matched nothing), #3 (how many candidates were in the
> window, and which tie rule fired) or the label half of #4 — the losing candidates and the orphan
> labels are simply not in the file, and re-deriving them means re-running the join.
>
> So the join script must write, per label event: the chosen artifact, the gap, **the candidate
> count**, **the tie rule applied**, and a separate list of **unmatched labels**. Two minutes at
> write time; otherwise the numbers are gone.

Report all seven. Copy this block into the report and fill it.

```text
JOIN: {nearest-match within user | FK | fuzzy on <fields>}
window: {W}    direction: {label after artifact}    ties: {rule}

1. match rate          labels {a}/{b} = {p}%      artifacts {c}/{d} = {q}%
2. gap distribution    median {m}  p90 {n}  max {x}    (n={N})
                       tail read: {what the longest few look like on inspection}
3. multi-candidate     {k} label events had >1 artifact in window; resolved by {rule}
4. unmatched           labels {b-a} — spot-read cause: {...}
                       artifacts {d-c} — spot-read cause: {...}
5. linked vs unlinked  compared on {covariates}: {difference or "none detectable"}
6. window sensitivity  {W/2}: {result}   {W}: {result}   {2W}: {result}
7. coverage per arm    worst arm {x}%   best arm {y}%   overall {z}%
```

### 1 — Match rate, both directions

An asymmetric rate is informative. Labels-matched far below artifacts-matched means labels are being
dropped (window too tight, or a population mismatch). The reverse means most artifacts never get
rated, which is normal but means the labelled set is self-selected — say so.

### 2 — The full gap distribution

**Never report a mean alone.** The mean hides the tail, and the tail is where the false matches are.
Report median, p90 and max. Then actually look at the longest few matches and say what they are.

Worked numbers from the source audit (162 label rows): median **15.2 min**, mean 16.8, min 6.0, max
**74.3**. The tight distribution is what licensed the join — a survey that fires minutes after the
session leaves little room for a wrong nearest neighbour. A distribution with a fat tail would not
have.

### 3 — Multi-candidate events

Count them. If a meaningful share of label events had more than one candidate artifact in the
window, "nearest" is doing real work and you need the sensitivity analysis in #6 to be convincing.

### 4 — Unmatched on both sides

Do not just count. Read a handful. Systematic unmatching is usually a **finding about the product**
(a flow that never fires the survey, a cohort excluded from the artifact table), and it tells you
who is missing from your labelled set.

### 5 — Linked vs unlinked comparison

Take any covariate you have for both linked and unlinked records — tenure, plan, platform, duration,
locale — and compare. If they differ, **the labelled set is not the population**, and that sentence
belongs in every downstream claim, not just here.

If you have no shared covariate, say that. "Could not compare" is a real limitation; "no difference"
is a claim you did not earn.

**This is the diagnostic most often skipped and the one that most often bites.** Measured while
validating this skill, on the corpus the source audit used — a comparison that audit never ran:

| measure | linked (rated) | unlinked (unrated) |
| --- | --- | --- |
| n | 161 | 217 |
| median duration | 876 s | **219 s** † |
| median turns | 19.0 | **7.0** |
| completed | 99% | **38%** |

† 2 of the 217 unlinked rows carry no duration and are excluded from that median; counting them
as zero gives 215 s. Say which you did — an unstated exclusion is an unnamed denominator wearing a
different hat.

Only 43% of artifacts carried a label, and the ones that did were four times longer and almost
always finished. Users who abandoned early essentially never rated. That does not invalidate the
audit's findings — but it bounds them: **every conclusion drawn from those labels describes long,
completed sessions**, and the worst experiences in the product are systematically absent from the
labelled set. One `git`-free command produced this; not running it left the bound unstated in a
five-day audit.

### 6 — Window sensitivity across ≥3 widths

Re-run the whole analysis at half, nominal, and double the window. Report the headline number at
each.

**Read the result correctly.** If the answer is stable, the join is not driving it. If the answer
moves, the honest conclusion is usually *not* "pick the best window" — when the matching variable
correlates with the outcome, window width is an **effect modifier**: different widths select
genuinely different populations. Report the instability as a limit rather than tuning it away.

### 7 — Coverage per arm, never overall

This is the one that inverted a headline. A derived covariate available on 40% of records overall
sounds like a coverage caveat. Available on **5 of 22 records in the arm the finding is about**, it
is a selection artifact — and the direction of the bias is unknowable without a higher-coverage
substitute.

**Rule: any covariate whose availability differs by arm is itself an outcome.** Report its coverage
per arm before you report any comparison that uses it. If the imbalance is large, either find a
higher-coverage estimator and validate it against labels you did not produce, or drop the claim.

## When the join is not worth it

Skip the nearest-match join and say so if any of these hold:

- Labels arrive hours-to-days after the artifact and users have several artifacts per day — the
  nearest neighbour is a coin flip.
- The match rate would be under ~50% and you have no way to characterise who is missing.
- There is a queryable key one team away. Ask for it. One request beats three passes of inference —
  and an inferred join that is later falsified propagates into every document built on it.

In those cases the fallback is an aggregate before/after comparison, which is far weaker but honest.
Say which you used and why.

## Counting recorded commands, and reading a zero

A count of commands in recorded sessions (how many runs used a tool, how many sessions touched a
path) goes wrong in four ways that none of the seven diagnostics above can see:

- **The counter counts the investigator's own probes.** They are recorded in the same store being
  searched. Count per session, and report the figure that predates the investigating session's own
  probes ("0 before the investigating session's own probes"), with the matching lines as samples.
- **A zero is not a finding until the probe has seen something.** Test it on a fixture pair built
  from real output: one copy as it is (expect 0) and one with a single planted matching row (expect
  1). A probe that reads 0 on both cannot see.
- **A fixed-string grep whose pattern holds both quote kinds can return a silent 0.** The shell
  resolves the quotes before grep runs, so the string searched for is not the one typed. Count with a
  search tool that takes the pattern as data, or from a script file.
- **In a command that a probe runs through a shell, a bare `|` is a pipe**, not part of the
  pattern: it splits the command, so the probe measures a different command from the one meant.
  Quote it, or keep the pattern in a script file.

**A sum of two presence counts is not their union.** "Sessions that used tool A" plus "sessions
that used tool B" counts a session that used both twice: say 6 sessions used A, 5 used B and 4
used both, and the sum is 11 where the union is 7. Take the union from the per-session records,
counting a session once when either is present, or subtract the overlap and report it beside the
figure. The same holds for any per-entity presence count: files touched, users affected, runs
that hit a signal.

**A count by kind does not give the form to quote.** A classifier that answers "which kind"
drops the options a quoted command shows. Before a text quotes a command, print the forms the
counted calls hold (the options between the verb and its target, and where each target points)
and quote one of them. Observed once: 24 of 24 calls were rightly sorted as `python -B` runs,
three drafts quoted them as `uv run python -B`, a form that none of the 24 had, and 14 pointed
outside the repository or at a variable. Two verifiers of each draft passed it; a reader that
ran its own script over the calls found it. A signal counted later by a form no call has reads
zero.

## Measurement traps from past runs

- **A before-run already at its ceiling can only show no harm.** When a change must show an
  improvement, pre-register at least one question the old version cannot answer beside the planted
  control, and keep the reader model and prompt identical across runs.
- **Measure a planned guard on its known positives before building it.** One id detector flagged 3 of
  the 8 known positives and 149 of 247 others (one-sided Fisher p 0.95): run the detector over the
  lesson's own positives and the rest, controls first, and build only if it separates them.
- **A corpus score is a floor, not a ranking.** A rule that scored 41 of 41 on a labelled corpus lost
  48 of 65 shapes blind agents invented: score with a second instrument for the label, let blind
  agents attack it with each claimed pick recomputed by script, and replay the shipped code over all
  inputs with a control run against the old code.
- **Judge a method only on cases it was not written from**, held out from it or seeded after its
  text is frozen. A search method found the 3 misses that shaped it in both of its runs, where the
  old text found 1 of the 6; on places held out from it, neither did better. Decide who labels the
  results before the first run.
- **A measurement carries to a moved base only when its instruments and inputs are byte-equal
  there:** diff the trees and compare the digest of every instrument and input the run read; any
  difference re-runs it. **When the instrument itself changes**, run the old and the new one on one
  corpus and write both numbers, and what changed, in one bridge entry in the series' own record
  before the series goes on: numbers from two instruments with no bridge between them are not one
  series.
- **Settle what a replay must find before it runs.** For each expected answer, quote the sentence of
  the source that meets the rule under test, and drop an answer with none: a bar copied from an
  older analysis cost a ruling after a replay of 133,590 tokens. For a trial on a past state, export
  the parent of the feature's first commit, code and docs both (`git log --diff-filter=A`), and list
  the answers with `git grep` at that commit: a key copied from one review finding missed four. Give
  each arm any rule or file it needs that the export predates. Give the new reader what the old one
  was handed, noted for each kind of finding, and state each old reader's own recall of the known
  set. Where the older record counts a thing in more than one place, compare those places first. To
  show that the replay's input folder gives no answer away, compare the files that hold the answers,
  line by line, with every file of that folder, one planted line included, and print how many lines
  were compared: any other match is a leak, unless the line is blank or the match stands in the
  source itself. A search for the output format's phrase shows nothing, because the brief quotes it.
- **A detector of several patterns reports each pattern's count in the target group and in the
  control group (the inputs known not to carry what it detects), each as `k of n`, not only the
  total.** A total that separates the groups can carry a pattern that fires at the same rate in
  both: that pattern is noise, and only its own counts show it. With no control group, say so: a
  pattern cannot then be told from noise.
- **Picked options and typed words in one field are told apart by a kept list of the options, never by
  how often a value occurs.** A report that took frequent values for options failed both ways: an option
  that one person had picked was printed as a comment, and a scribble that two people had typed was
  charted as an option. A value the list does not hold counts as typed and is shown, so that an option
  nobody added to the list is seen there.
- **An exclusion list kept by id goes stale.** Before the count, check each excluded id against its
  own records for the whole window, exclude one that changed its role by time range, and print how
  much of the total the list removes: one list, followed as written, dropped 45% of the output it
  was to measure, and nothing showed it.
- **Find a model judge's quotes again before you test its score.** When the metric is built from a
  judge's findings, search the source for every quote each finding cites, verbatim once whitespace
  and line breaks are folded, and drop a finding when any quote it cites is not there or when it
  cites none. Read each quote that was not found once: one that says the same and differs only in
  quote marks, letter case, an ellipsis or its language keeps its finding and is counted apart.
  Recompute a score that is counted from the findings; one the judge gave as a whole stands.
  Report each judge's share dropped, overall and per arm, beside every number from it (`7 of 40
  dropped, 3 of them citing no quote; 6 of 20 in the worst arm, 1 of 20 in the best`): a large
  share, or one that differs by arm, is a finding about the judge, stated before any verdict on
  its score. A judge whose findings never cite a quote, or that gives only a score or a label,
  cannot be checked this way: drop and recompute nothing, say so beside its verdict, and test its
  score as given. One kind of row is no score: a 0 written where the judge never answered (a
  timeout, a crash, a usage limit). Leave those rows out and print how many there were in each arm.
- **A verdict is withdrawn or replaced by a mark, never by deletion.** Mark one withdrawn
  `RETRACTED` and one a later run replaced `SUPERSEDED`, each with its date and reason, and a
  replaced one with where its successor is: a deleted verdict leaves every document built on it
  citing nothing.
