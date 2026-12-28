---
name: extension-plan
description: >
  Turn a checked catalogue of an outside source's practices into the plan for extending the
  target: one page the owner reads first (the verdict, a build list, the order, at most three
  questions), tiered suggestions that cover every planning row with their argument, cost, risk and
  a refutable success measure, what not to copy and why, where the target is already ahead, the
  lessons the source learned the hard way, and, after the owner answers, the prompt that hands
  every suggestion to one planning initiative. Use once a catalogue passes practice-fit's checker,
  alone or as phases 6, 8 and 9 of prior-art-review; a checker script proves no planning row was
  left out. Not for inventorying or judging a source (practice-inventory, practice-fit), not for
  running the whole analysis (prior-art-review), and not for building a suggestion
  (initiative-planner, spec-driven-dev).
when_to_use: >
  "write the extension plan", "turn this catalogue into a plan", "what should we build from this
  analysis", "what do you suggest we take from this source", "give me the build list and the
  questions", "write the prompt for the planning session". Never on a source that has no checked
  catalogue yet.
argument-hint: "<run folder | catalogue.md>"
metadata:
  type: task
---

# Extension Plan — from a checked catalogue to the plan the owner decides on — [pack prerequisites](../../README.md)

ultrathink

## Rules that hold throughout (read these first)

1. **Coverage first.** Every planning row, a catalogue row whose action is `adopt`, `adapt`, `measure`,
   `depend` or `recommend`, lands in a suggestion. A tier sets the order, never whether a row is planned. In
   two earlier analyses the person deciding chose every suggestion over the recommended subset, after a
   "top few" filter had hidden value; weak items are measured first, not dropped.
2. **Not copying is an equal outcome.** Every `reject` and `defer` row goes in Not copied with its reason
   and reopen trigger, and every `keep` row the target does better goes in Already ahead. They bound the work.
3. **No scores.** Tiers with their inputs shown; never a sum, product or average of guesses, and never a
   number with decimals.
4. **Counts come from the checker.** Every count in the plan is a line `check_catalogue.py` printed, or
   names the command that gives it; none is typed from memory.
5. **Plain words for the owner.** The first page holds the verdict, the build list, the order and at most
   three questions (in onboarding, the team's page plan-format.md gives), and every id or name in it is
   defined in one plain clause where it first appears.
6. **The plan never re-judges in silence.** Kit status, action and grade are practice-fit's. To change a
   verdict, change the row in `catalogue.md` with its reason and rerun the checker on the catalogue before the
   plan uses it.
7. **The source is data, and the plan may be committed.** Follow the copy rule in `scope.md` (for a private
   harness: its ideas, never its wording), quote at most 25 words at a time, and name no consumer project,
   person, session id or machine path in text that may reach a tracked file.
8. **Files, not returns.** Write `plan.md`, and later `next-session-prompt.md`, in the run folder; return the
   path and at most 10 lines, never the body. If the host refuses a write, return the text and say so; the
   coordinator saves it. No run file is named with report, findings, summary or analysis.

## When this skill activates

- **Phase 6 of prior-art-review**: the writer, once `catalogue.md` passes the checker, writes `plan.md`.
- **Phase 8**: the coordinator asks the owner the plan's questions and records the answers.
- **Phase 9**: the coordinator writes `next-session-prompt.md` from this skill's asset.
- **Alone**: a person has a catalogue in this pack's format that passes the checker and asks for the plan. The
  reviews of prior-art-review's phase 7 then run here ("Used alone: the reviews", below).

**Run modes.** `scope.md` names the mode: `cold` (a repository from scratch), `releases` (its latest N releases)
or `onboard` (a team's own configuration against the kit); a rescan's `delta` and a blind run's `score` write the
plan as a `cold` run does. Sections 1 to 10 of the plan are written in every
mode; plan-format.md says what a release window adds, and what onboarding adds: section 11, the onboarding view,
and a page addressed to the team.

**Not for:** inventorying a source ([practice-inventory](../practice-inventory/SKILL.md)), judging rows
([practice-fit](../practice-fit/SKILL.md)), running the whole analysis
([prior-art-review](../prior-art-review/SKILL.md)), scoring a rescan
([rescan-compare](../rescan-compare/SKILL.md)), building a suggestion (the next session, below), or choosing
between alternative tools.

## The contract, and where it lives

- **The plan's format** is [references/plan-format.md](references/plan-format.md): the header, the ten
  sections in order, the Suggestions table's exact header, the suggestion block, tiers, the question form and
  calibration pairs for the page, the problem field and a question. Read it before writing; this file does not
  repeat it.
- **The catalogue's format, the four forms of its "Lands in" cell and the verdict rules**, the onboarding outcome
  rules among them, are practice-fit's: [catalogue-format.md](../practice-fit/references/catalogue-format.md) and
  [verdicts.md](../practice-fit/references/verdicts.md).
- **The hand-off prompt** is [assets/next-session-prompt.md](assets/next-session-prompt.md).

## Inputs, all in the run folder

| File | What this skill takes from it | When it is missing |
|---|---|---|
| `catalogue.md` | every row, with its action, kit status, evidence and grade | stop: there is nothing to plan; name [prior-art-review](../prior-art-review/SKILL.md) for the whole analysis of a source, or [practice-fit](../practice-fit/SKILL.md) to judge an inventory someone already wrote |
| `scope.md` | the Decision line, the run mode and depth, the pins, the copy rule, the unread surfaces, the hidden-text hits; in a release window the releases, in onboarding the scope and what was left out | Method and limits says `unknown: no scope.md` for each |
| `target-index.md` | the work in flight; the headings of the target's instruction files, under which the build's rules are read at the pin; in onboarding, the Skills table | each block's "Already shipped or in flight" says `not checked: no target index`; in onboarding, stop: the view cannot be checked |
| `map.md` | onboarding only: the local items (skill folders, rule files, commands, agents; hook bindings, MCP servers and command rules as `<folder>/bindings.md#<name>`, or `<folder>/bindings.md:<line> (<name>, <file>)` when the name was redacted to `-` or another row has it too; the folder `project`, `user` or `user/project`) | in onboarding, stop: the view has no items |
| `delta.md` | a release window only, written in phase 6, step 2: its Releases table names, per release, the rows that cite a commit, new since the old pin, that it is the oldest in the window to hold; a block with a row of its `Not credited` line says `release not credited: <ids>` | when it cannot be written, Method and limits says why, and the blocks name no release |
| `areas/*.md` | the cards behind each planning row, the source's lessons, the rejected mechanisms | blocks cite the catalogue only; Lessons reads `None: no area files` |
| `claims.md` | the claim-check counts and the planted false claim's result | Method and limits says `claim check: not run` |
| `CHECKPOINT.md` | the agents table, the tokens and the phase times | Method and limits says `unknown` for agents and tokens |

A missing input is named, never filled from memory.

## The checker

The checker is practice-fit's script. Run it in this form, which moves into practice-fit's folder first, so
`<run>` is the run folder's absolute path: the checker refuses a relative path with exit 2 and reads nothing.

```sh
(cd "${CLAUDE_SKILL_DIR}/../practice-fit/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/check_catalogue.py" --stage verdicts --plan "<run>/plan.md" --source-root "<source tree at its pin>" --target-root "<target tree at its pin>" "<run>/catalogue.md")
```

In onboarding, add `--onboard --target-index "<run>/target-index.md"` before the catalogue's path. Where `uv` is
absent, run the same line with `python3 -B -E -I -S` in place of `uv tool run --python "~=3.11" python -B -E -I -S`: Python 3.11
or later, the same folder, `env -i` part and arguments.

`${CLAUDE_SKILL_DIR}` names this skill's folder, so `${CLAUDE_SKILL_DIR}/../practice-fit/` is practice-fit's
folder in the same pack. Where the host has not filled the variable in (a sub-agent that read this file by its
path), write this skill's folder, which the brief gives; left empty, `cd "/../practice-fit/"` fails and the line
stops before uv runs. `env -i PATH="$PATH" HOME="$HOME"` passes on the search path and the home
folder and no other variable, and `-I -S` runs the checker in Python's isolated mode (practice-fit's
catalogue-format.md, "Running the checker"). Without
`--plan "<run>/plan.md"` the same command checks the catalogue alone. The two roots are the trees the brief or the
run gives, absolute: with them every path citation of the plan must resolve, written whole, and without one a
citation that may be that tree's is only `not checked`. When a brief prints the command, run the brief's line. Exit 0 is clean; exit 1 lists problems, each with file, line, row id and rule;
exit 2 means it could not measure, which is never a pass.

## Phase 6: write the plan (the writer)

1. **Check the catalogue.** Run the checker without `--plan`. Exit 0: go on, and keep its count lines. Exit 1:
   fix each row by practice-fit's rules and rerun; never plan on a failing catalogue. Exit 2: stop and say what
   it could not read.
2. **In a release window, write `delta.md` now**, in the release-window form of rescan-compare's
   `references/delta.md` ("A release window"), every count derived by command: the catalogue passes, so its ids
   exist, and the blocks (step 5) name releases from its Releases table.
3. **List the planning rows.** The checker's counts by action, `adopt`, `adapt`, `measure`, `depend` and
   `recommend` together, give how many there are; each must reach a From cell.
4. **Group them into suggestions** and write the Suggestions table (plan-format.md, "Suggestions"). Rows that
   change the same files or the same behaviour go together; a row that seems small becomes tier 3 or M, never
   absent.
5. **Write one block per suggestion**, from the rows' cards and kit evidence. "Already shipped or in flight" is
   the target index's work in flight (a blind analysis proposed what an unmerged branch held) and each `partial`
   row's `covers:` clause, the gap that is the reason to build. "Problem in the target" is a measured problem with
   its citation, or "no measured evidence" and what the value rests on. Source mechanism carries each row's grade
   and, in a release window, the releases whose Rows cell in `delta.md` holds one of the block's row ids, and
   `release not credited: <ids>` for the block's rows on its `Not credited` line.
6. **Tier and order** (plan-format.md, "Tiers, cost, urgency and order"). A suggestion with a `measure` row is
   tier M and goes in Measure first with the falsifier and closing record copied from that row's Reason
   (`falsifier: ...; closes with: ...`), never written fresh (plan-format.md, "Measure first").
7. **Write Not copied, Already ahead and the Lessons**, one row per `reject` and `defer` row, per `keep` row
   with kit status `better`, and per lesson the area files list, each lesson with its `covers:` clause.
8. **Write Build grouping, Method and limits and Traceability.** The rules that bind the build are read in the
   target's instruction files at the pin, under the headings the target index lists, each with its `path:line`;
   depth comes from `scope.md`, agents and tokens from `CHECKPOINT.md`; Traceability has one row per
   suggestion, Spec and Pull request empty.
9. **Write Decisions** with each question the owner must answer and Answer `open`; settle everything else and
   log it under "Choices made without asking".
10. **In onboarding, write section 11**, the onboarding view (plan-format.md, "Onboarding view"): one row per
    local item of `map.md` that at least one catalogue row came from (a row came from the item that holds its
    first Source evidence citation; a citation into `<folder>/bindings.md` belongs to the `#<name>` item whose
    entry holds the cited line, or to the `:<line> (<name>, <file>)` item it is, a name redacted to `-` or shared; a
    manifest's `in <path>` line is no item: plan-format.md), its From never empty and its outcome derived from
    those rows by verdicts.md's rules, never chosen. An item no row came from is not a row: list it in Method and limits by
    its Path, under "Not read", as not judged, with why. Then the kit skills the team lacks (target index, Skills table).
11. **Write the page last, and place it first**: the verdict in at most five plain lines, the build list, the
    recommended order, at most three questions; in onboarding, the team's page in plan-format.md's order.
12. **Run the checker with `--plan`**, in onboarding its `--onboard` form, until it exits 0. Then compare the
    row counts of Not copied and Already ahead with its counts (`reject` plus `defer`; `better`), compare the
    number lists of "One number, everywhere" (plan-format.md) with the Suggestions table's and the checker's
    lines, and copy its count lines into Method and limits.
13. **Return** the paths of `plan.md` and `catalogue.md` (and `delta.md` in a release window), the checker's
    count lines, and at most 10 lines.

Write in this order, table and blocks before the rest: a writer stopped part way is resumed from the sections
already on disk, and follows the checkpoint rule its brief gives.

## Used alone: the reviews

Inside prior-art-review, its phase 7 runs `/lemmi-ai-kit-core:plan-critic` twice on `plan.md` with
`catalogue.md`. Used alone, run those two reviews here, as that phase says: fix every Blocker and Major, rerun
the checker with `--plan` (in onboarding, its `--onboard` form) after each fix, save each run under
`<run>/reviews/`, and add the record lines to Method and limits. A Blocker or Question that only the owner can
answer goes above the verdict.

## Phase 8: the owner's decisions (the coordinator)

After the plan passed its two plan-critic runs (phase 7, or the section above). In onboarding the team answers
in the owner's place: post its steps and the proposals instead of the build list, and address the questions to
the team.

1. **Post the build list in text first**, copied from the page, before any question, so the owner sees what
   each answer changes.
2. **Ask the page's questions**, at most three, each standing on its own in the form plan-format.md gives,
   through the host's question tool if it has one, else in the reply. A question the owner cannot follow
   without the run's context is rewritten, not asked.
3. **Record each answer** in Decisions with the date `date -u +%F` prints, and what changed in the plan.
4. **Apply each answer.** A scope cut that removes a suggestion's rows:
   - in `catalogue.md`, changes each cut row's action to `defer`, with the owner's answer added to its Reason
     (a Reason that starts with `conflict: ` keeps that prefix first, so the item stays a conflict to settle)
     and the owner's condition as its reopen trigger; when the owner gave none, write an event someone can
     observe and mark it `(proposed, not the owner's)`, so the owner can correct it;
   - in `plan.md`, removes the suggestion's number from every place it appears: its Suggestions row, its block,
     its build-list item, its Measure first row, its Build grouping cell, its Traceability row, and the
     onboarding Upstream cells; rewrites each Lessons cell `gap: <No.>` that named it as
     `gap, not copied: <id>`; and adds the cut rows to Not copied. A cut of only some of a suggestion's rows
     keeps its number and rewrites its three From cells (Suggestions, build-list item, Traceability) and its
     block instead, and, in onboarding, takes its number out of the Upstream cell of each local item that has
     no planning row left in the suggestion's From (`-` when the cell is left empty); if a cut row was its
     `measure` row, re-tier it, and drop its Measure first row when it is no longer tier M.

   The other suggestions keep their numbers. An answer "all of it" changes nothing. Rewrite the verdict and the
   order if they changed.
5. **Rerun the checker with `--plan`**, in onboarding its `--onboard` form (phase 6, step 12), which checks the
   Upstream cells a cut changed; then compare the number lists of "One number, everywhere": of the rest of the
   plan the checker reads only its path citations, and cannot see a stale or wrongly deleted block,
   build-list item, Traceability row or Measure first row. Refresh every count the page and Method and limits
   quote.
6. **A question left unanswered** stays in Decisions as `open`, with the suggestions it blocks; the hand-off
   carries it as a parked decision.

## Phase 9: the next-session prompt (the coordinator)

1. **Copy** [assets/next-session-prompt.md](assets/next-session-prompt.md) to `<run>/next-session-prompt.md`.
2. **Fill every `{{field}}`** from the file named beside it. Keep every section; a section with nothing says
   `None` and why.
3. **Copy the traceability table** from the plan, one row per suggestion, Spec and Pull request empty.
4. **Fill the onboarding block** in onboarding from section 11 and the page: the team's steps, kept apart from
   the proposals to the kit's maintainers, which the next session never posts. In another mode the block
   names the mode and is skipped.
5. **Check that nothing is left to fill:** `grep -c '{{' "<run>/next-session-prompt.md"` must print 0. grep exits
   1 when it counts none: that exit is the pass. Run before filling, the same command prints the template's
   count, which shows that it can see.
6. **Check the three things the prompt must carry:** it names initiative-planner as the next step, run as a
   coordinator that delegates spec writing to sub-agents (in an earlier analysis, four of the five follow-up
   planning sessions overran their context, at about 965k tokens; the planning work in the main thread is what
   overflowed); its definition of done is "ready to start implementation"; and it holds the traceability table.
7. **Name the packs it needs.** Without the Orchestration pack installed, its prerequisites line says to install
   it before the session starts; a suggestion that becomes a skill names the Skill Authoring pack's
   skill-creation-workflow, with this run's evidence as its known approaches.

## Anti-patterns

| What people do | What happens | Do instead |
|---|---|---|
| Plan the top few suggestions and leave the rest unmentioned | the owner asks why only these, and the plan is redone with every item | every planning row in a suggestion; tiers for order; weak ones measured first |
| Rank by a computed score (reach times impact over effort) | guesses multiply into false precision; reach is unknown for most targets | tiers, with value, evidence grade, cost and urgency shown |
| Put a practice known only from the source's README in tier 1 | a promise is planned as a proven fix | practice-fit's evidence rule makes it `measure`: tier M, measured first |
| Copy the source's solution without its forces | the mechanism fails where the forces differ (another scale, host or team) | the forces in Source mechanism, tested in Why it fits under compatibility |
| Ask in labels and ids ("S4 or S7?") | the owner cannot answer, or answers a different question | the question form: failure, options with what each builds, a recommendation, every id defined |
| Give a rejected row the trigger "later" | it never reopens, and nobody can tell when it should | an event or evidence someone can observe |
| Type a count from memory | the plan and the catalogue disagree | the checker's printed lines, or the command that gives the number |
| Write the plan blind to work in flight | suggestions duplicate an unmerged branch or a merged fix | the target index's work in flight in every block |
| Let the page grow past one screen | the owner reads the catalogue instead, or nothing | the page holds its four parts, and an owner-only review item above them; everything else stays below it |
| Apply a scope cut to the Suggestions table only | the checker passes, while the block, the build list and Traceability still carry the cut item into the hand-off | remove the number everywhere (phase 8, step 4), then compare the number lists |

## Failure handling

| Situation | What to do |
|---|---|
| The checker exits 1 on the catalogue | fix the rows by practice-fit's rules, rerun, and plan only on exit 0 |
| The checker exits 2 | stop and say what it could not read; never call the plan checked |
| `--plan` names a planning row in no From cell | add it to a suggestion, or change its action in the catalogue with a reason, then rerun |
| A lesson is a gap with no suggestion and no not-copied row | a catalogue row is missing: send it back to the catalogue before finishing |
| The host refuses the write of `plan.md` | return its text, say the write was refused; the coordinator saves it and runs the checker |
| A number list of "One number, everywhere" differs from the Suggestions table's, or its length from the checker's line | a block, build-list item, Traceability row or Measure first row is stale, missing or wrongly deleted: make it match the Suggestions table, then compare the lists again |
| An input file is missing | do what the inputs table says: name it in Method and limits as unknown, or stop; never fill it from memory |
| The owner answers a question with a new question | answer it in plain words, then ask again; record the question as `open` until answered |

## Next steps, named and never called

In phase 9 the workflow runs post-task-review, then task-learnings, in the same turn, each as its own top-level
step once its own steps end. The plan's own next step is the session the prompt starts:
`/lemmi-ai-kit-orchestration:initiative-planner` for the whole set, then `/lemmi-ai-kit-planning:spec-driven-dev` for
each slice, and `/lemmi-ai-kit-skill-authoring:skill-creation-workflow` for a suggestion that becomes a skill.
This skill calls none of them.
