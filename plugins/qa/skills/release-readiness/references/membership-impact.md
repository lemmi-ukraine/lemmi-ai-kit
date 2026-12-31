# Membership and impact — what the candidate contains, and what it touches

Read this at Steps 2 to 4. The rows this file fills are The Changes table, The Areas table, The
Ranges table and The Items section in [report-format.md](report-format.md); their closed values
and what each means are listed there.

## Two enumerations, by topology

What goes out is the candidate's range; what was intended is the work items that carry the
release. Neither stands in for the other: in open-source studies only about 60% of commits were
linked to an issue, and a third or more of resolved issues slipped by a release or more, so the
item list overstates membership and the range alone cannot say what was meant.

- **The range** is `<base>..<head>` per repository: the base is the previous release's tag
  resolved to a revision and confirmed at intake (a hotfix or backport base as the profile names
  it), the head is the revision the candidate was built from. A release that ships from several
  repositories has one Ranges row each.
- **The cut-off** is a recorded revision or tag, never a date: a commit's date is set by whoever
  wrote it, so only reachability from the cut-off revision says whether a change came in late.
- **The items** come from the profile's item query, one Items row each, its Sources row carrying
  the received and declared counts and the known-item control.

For a git repository the agent runs these, and records what they print; another version-control
system has the same operations under other names:

```text
git rev-parse --verify "<base>^{commit}"
git log --first-parent --format="%H %s" "<base>..<head>"
git merge-base --is-ancestor "<change>" "<cut-off>"
git cherry -v "<other line>" "<head>"
git diff --name-status "<change>^1" "<change>"
git show "<change>:<path>"
git diff "<change>^1" "<change>" -- "<path>"
```

- The second command lists the changes merged to the release line, one line each: one Changes row
  per line, written `<repository>@<revision>`, and their number is the Ranges row's `Changes`.
  `--first-parent` keeps a merged branch to one change; a team that squash-merges gets the same
  list either way. A team that rebase-merges lands each commit of a request as its own change,
  usually without the item's key: each is a Changes row, `matched` through the code host's
  pull-request link or the key the request carries, so one request's commits are not read as
  changes without an item.
- The third sets Late: exit 0 means the change is reachable from the cut-off (`before-cut-off`),
  exit 1 that it is not (`after-cut-off`). A cut-off that cannot be resolved leaves every Late
  `unknown`.
- The fourth finds, on a release line that takes picked changes, a change already present under
  another revision, before an item is called without a change.
- The fifth lists the paths a change touched against its first parent, which Step 3 reads; for a
  merge change that is everything its branch brought in. `git show` on a merge prints a combined
  diff, which lists only the paths that differ from every parent: it leaves out every path the
  branch alone changed and every conflict resolved to one side, often everything for a clean merge,
  so it never stands in for this command.
- The sixth and seventh read one file a change touched, for the files Steps 3 and 4 read by
  content: its content at the change, and its diff against the first parent. A merge's file is read
  the same way, because `git show "<change>" -- "<path>"` prints no diff for a path only its branch
  changed.

A range that cannot be resolved is `unknown` in the Ranges row: membership is not established, and
the outcome is `not-assessed` until someone names the revision. Until then the Changes and Areas
sections may hold `- not obtained`, since an empty table would read as a range that holds no
change; the Changes section only while every Ranges row whose Changes is a number reads `0`. A
resolved range that holds changes, such as a second repository's, lists them in the Changes table,
because each resolved range lists its own (C8 in [checker.md](checker.md)), and their areas in the
Areas table. Either way the changes, late changes, membership, areas, impact and journeys lines
print `not established (range unknown)` in place of their counts.

## Linking each change to an item

- **`matched`**: a formal link from the code host or the tracker, or a key in the change's message
  or branch that resolves to an item in the Items table. A squash merge that carries the key is
  matched.
- **`weak`**: found by name or text only, such as a title that resembles an item's, or a squash
  merge without a key. It is never counted as membership until a person confirms it: in one study,
  links recovered from text reached 96% recall at 33% precision, so two in three were wrong.
- **`change-without-item`**: in the range with no item that carries the release. It is unlinked,
  never "not in the release": it ships whatever the tracker says.
- **`item-without-change`** is derived by the checker for an item no change names: a resolved item
  is a plan until its change is in the range.

The convention the team links by is the profile's. A tangled change, which carries more than one
concern, is attributed to every area it touches. A change reverted inside the range is `reverted`,
and so is its revert, each citing the other in Evidence. A late change whose item is typed as a
defect reads "late change; type says defect; not confirmed" in Notes until a person confirms it in
the standard's exception class: a third of the bug reports in one study were misclassified, so the
type field never decides. A late reverted pair is confirmed the same way, each late row then
`exception-confirmed` with the Verdict `reverted` ([decision.md](decision.md), The freeze and the
late change).

## The touched set, before the summary (Step 3)

Fill each area's Tier and Changes from the range alone, before reading the summary or the items'
own impact fields, so the comparison at Step 4 is not anchored on the author's account. Read the
diffs as paths and metadata; read contents, by reference, only for contract, schema, migration,
configuration and flag files, with the sixth and seventh commands above.

- **`touched`**: a change modifies the area's code, schema, configuration, flag, contract or
  infrastructure definition. A data-layer change in a service (an index, a migration) puts the
  service in `touched`: its regression is in scope.
- **`reached`**: it consumes an element a change touches, one hop out, per kind of dependency (a
  caller, a reader of a table, a subscriber to a topic, a consumer of a contract); a further hop is
  `suggested`, since each hop over-estimates. Another team's consumer stays `reached`, and its
  verdict `unknown` (`input-not-provided`) until that team confirms; a contract change is found in
  the diff, never inferred from a version number.
- **`suggested`**: the history says it usually changes with a touched area. A prompt to look, never
  a verdict, and in none of the impact line's lists.
- **A new setting in the range** (a name that the code reads and the base does not): name who sets it, in which
  environment, and whether it was read there. One that nobody has read in the target environment is an open step of
  this release.
- **Never guess a consumer:** the affected-area questions apply here
  (`references/affected-area.md` in the `post-task-review` skill).
- **The area map** is the profile's entry. Without one, areas are paths (`Kind: path`), and the
  missing map is noted as an undefined parameter.

## Critical journeys

Read `.ai/critical-journeys.md` when it has rows, and never edit it; a change it needs goes to its
owner as a proposal in the reply.

- **Re-classify every registered step against the actual change**, not against the summary: a step
  touched directly is a `step` row in the tier `touched`; one touched indirectly (something it
  consumes changes: data, a status, an event, a table) is `reached`; a step whose touch nobody
  could establish is `reached` too, its Notes saying the touch is unknown, because it owes what an
  indirect touch owes until the change's owner answers. A step nobody examined is never "not
  touched".
- **What each touch owes** is test-planner's rule, never restated here
  ([Step 6](../../test-planner/SKILL.md#step-6--state-deliberate-non-coverage) and
  [the critical-step floor](../../test-planner/references/artifact-levels.md#5-the-critical-step-floor)).
  At release the question is whether each check test-planner's floor names for the touch has a
  passed admissible result on the candidate's build. A `step` row is `exercised` only when every one
  of them has, because one passed check of several does not show the step works with the change.
  Otherwise it is `not-exercised`, its Notes naming the missing check, or `unknown` with its reason
  when that check's run is short, unreadable or not on the candidate, since such a run may hold the
  check's result.
- **An empty register** is `Journeys: none-registered`: no journey is registered, which is never
  "no journey touched".
- **A hot spot** in the register raises the Likelihood of a change that touches it, as the register
  says; this release's own defect areas are hot spots too ([evidence.md](evidence.md), Defects).

## The summary and the impact line (Step 4)

- **Which document is the summary** the person said at intake. An internal summary with a change
  table is audited; a public release note is never a membership source and gets no completeness
  audit, since public notes listed a small share of the addressed issues.
- **Identity first:** the summary names this release and this candidate (its version, and its
  revision or build). One that names another, or none, is noted, and a trigger the standard names
  for it may fire.
- **From the changes to the summary first:** look for contract, schema, dependency, configuration
  and flag changes the summary does not declare. Release-note writers miss information more often
  than they include wrong information, breaking changes most of all.
- **The summary's change table** owes one row per member item, audited against the profile's
  summary template with each question answered Yes, No or Unknown, Unknown read as No, as
  plan-critic's ready tables answer
  (`references/dor-tables.md` in the `plan-critic` skill, "Requirements DoR Table").
- **Then Declared,** for each area row: whether the summary declares it affected. An area it
  declares that no change touches is its `reached` row when a change reaches it through a consumer.
  Otherwise first look for another member item that touches it (it may be the change of an item
  without one); then write a `not-found` row and ask, since it is the sign of a missing change. A
  `suggested` area the summary declares is such an area: it becomes the `not-found` row, never a
  `suggested` row declared `yes`, which no list of the impact line would show.
- **The impact line** is the checker's `impact:` line, and its lists are: declared and touched;
  touched, not declared, the risk list, which is expected not to be empty (in one industrial study
  most requirements' impact was under-predicted); declared, reached, which the change reaches
  through a consumer; declared, not found, the sign of a missing change; and declaration unknown.
  A `suggested` row is in none of them. When an undeclared area belongs to another team, ask
  whether that team's QA is engaged.
- **The declared risk level against the derived one:** apply test-planner's anchors to the touched
  set ([Risk: the same two scores, anchored](../../test-planner/references/artifact-levels.md#3-risk-the-same-two-scores-anchored)),
  never a second scoring scheme. A schema or data migration, a core transaction path or a changed
  contract weighs as the anchors say whatever the summary declares. A declared level below the
  derived one is written in the change row's Notes, and the criterion that judges risk depth reads
  it.
