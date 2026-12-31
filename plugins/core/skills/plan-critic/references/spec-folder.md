# The Spec Folder

One folder holds everything a spec produces: `.specs/{task-name}/`. Whoever opens it, a person or
an agent, finds the whole spec there: the documents, the diagrams and tables they draw on, the test
documents, and the reviews, research and scratch work behind them. What the work needs but keeps
elsewhere is listed under What Stays Outside, with the reason.

## What Goes Where

| What | Where in `.specs/{task-name}/` | Why there |
|------|--------------------------------|-----------|
| The spec documents: `overview.md` (Medium and Large specs), `requirements.md` or `spec.md`, `design.md`, `tasks.md`, `test-cases.md`, `test-plan.md`, and the `checklist.md` test-planner's ticket entry writes | the top level | spec-driven-dev, test-planner and the phased-execution re-reads open them by these names, and the reviewer reads `overview.md` before the rest (`references/overview-and-changes.md` in the `spec-driven-dev` skill) |
| A record kept across the work's sessions: a checkpoint of where the work stands (each task's status stays in `tasks.md`; the open questions and the answers given are the overview's Open questions), and, if the team wants one, a copy of a document frozen when it was approved (such as `requirements.approved.md`) | the top level, named for what it holds | a resumed session opens them first, by the name its hand-off gives, and a frozen copy is what a later change to its document is compared with; a checkpoint can list the author's findings, so a brief for a fresh reader of the spec names the files to read, never the spec folder, and names the checkpoint and the session's notes as not to be opened, because a reader who has seen the author's list is no longer independent (section 2 of `references/fix-rounds.md` in the `post-task-review` skill) |
| For work with no initiative folder of its own, a file another kit skill writes under a fixed name in the folder it works in: stacked-pr-planner's `topology.md`, initiative-cleanup's `cleanup.md`, `cleanup-plan.md`, `forward-plan.md` and `cleanup-kinds.txt`, skill-creation-workflow's `research-brief.md` | the top level, under the name that skill gives it | that skill, and every skill that reads its file after it, finds the file by that name and place |
| A diagram | inside the document it explains, as a `mermaid` fenced block; a diagram meant for a project doc is finished in that doc, as built, and the spec keeps the draft or a link ([human-docs.md](../../post-task-review/references/human-docs.md)) | it changes in the same diff as the text it explains, and GitHub renders it |
| A table | inside the document it explains, as a Markdown table | the same, and test-planner's case table and the tasks template's tables are read where they stand |
| A diagram that cannot be a Mermaid block: an image, a draw.io file, an export from another tool | `diagrams/`, linked from the document it explains; one meant for a project doc is finished in that doc, as built, and `diagrams/` keeps the draft or a link | a document stays readable as text, and the link says which diagram it relies on |
| A table a document presents that is too large for it, or that is kept as a CSV or a spreadsheet; measurements and baselines go in `research/` whatever their format | `tables/`, linked from the document it explains | the same |
| The record of the test runs that prove a task: the command and summary line of the red run before its change and of the green run after it | `tasks.md`, under that task, beside its Status; a full output kept as proof in `research/`, linked from that record | a Done in `tasks.md` is a claim, and the recorded command is what a resumed session runs again to check it |
| A review of the spec: a saved plan-critic report, a cold read, a reviewer's notes, a scenario probe's result, and the findings, verdicts and editors' records of a review that a workflow wrote under the session's temporary scratchpad, copied here before the stage ends | `reviews/` | the documents stay apart from the comments made on them, and a reboot or a cleanup can clear a scratchpad, which would leave the stage with no review evidence |
| Pictures of a walk through the running app | not in this folder: the place that the project's page `.ai/screen-walk.md` names, else `.ai/tmp/walks/{task-name}/`; the walk's record names them by file name | a spec is committed and shared, and a picture leaves the computer only on the person's word (`references/pictures.md` in the `change-walk` skill of the QA pack; without that pack the rule is the same) |
| Research and evidence: notes, sources, measurements, a baseline captured before a change, and the source manifest of a research run made for the spec; pictures of a walk have the row above | `research/`; a rerun's output goes beside the file that a document cites, under its own dated name, never over it | a later reader can tell evidence from decision, and evidence is kept until the claim it supports is closed: a baseline cannot be taken again once the change has landed, so initiative-cleanup relocates one still needed before it deletes a shipped spec |
| A brief handed to a worker for one of the spec's tasks | `briefs/` | initiative-cleanup counts briefs there |
| Scratch work that can be made again and that no other file cites: a one-off script, probe or query, and its output | `scratch/` | it can be deleted without losing anything; one that another file cites or a later check re-runs, or that could not be made again, is evidence and goes in `research/`, unless it is raw data, which stays outside (below) |

The table sorts files by their role, not their format: data the tests load is a fixture and lives
with the tests, and raw data the work pulled stays out of this folder altogether (What Stays
Outside), with `research/` keeping what was derived from it.

An initiative planned with initiative-planner has a folder of its own, `.specs/{initiative}/`, for
its `topology.md`, `roadmap.md` and `execution-plan.md`, and at its end for initiative-cleanup's
`cleanup.md`, `cleanup-plan.md`, `forward-plan.md` and `cleanup-kinds.txt`. That folder holds no
spec documents: each spec of the initiative gets a sibling folder, laid out as above, and names its
layer in the initiative's `topology.md`.

Name a file inside a subfolder by what it holds (`reviews/plan-critic-2026-11-30-run1.md`, not
`reviews/report.md`), so a listing of the folder reads as a record.

initiative-cleanup's per-file `kinds` gate classifies by name and extension wherever a file sits:
`topology.md`, `roadmap.md`, `execution-plan.md` and `forward-plan.md` (decision records), the
slice-spec files `requirements.md`, `design.md`, `tasks.md`, `spec.md`, `overview.md`,
`test-plan.md`, `test-cases.md` and `checklist.md`, the Markdown briefs in `briefs/`, `.py`
and `.sh` files (instruments), `.json`, `.sql` and `.csv` files (results) and `.txt` files
(rollback anchors). Everything else fails it as unclassified: the records, `cleanup.md`,
`cleanup-plan.md` and `research-brief.md` at the top level, and the Markdown, image and
spreadsheet files in the other subfolders. Declare those in a
`cleanup-kinds.txt`, one `kind: glob` line each, pinned to an extension, such as
`result: research/*.md`: the first matching line wins, so a bare `research/*` would make a script
kept there a result and take it out of the instrument checks. The gate reads the manifest at the top
of the folder it runs on, and for an initiative that folder is `.specs/{initiative}/`, which holds
none of its specs' files, so also run it on each spec folder with the initiative's manifest:
initiative-cleanup's Step 3b command with `--root .specs/{task-name}` and
`--manifest .specs/{initiative}/cleanup-kinds.txt`.

A research run made for the spec with research-source-planner or parallel-deep-research keeps its
`source-manifest.md` in `research/`: give the run `.specs/{task-name}/research/source-manifest.md`
as its manifest path instead of the default `.specs/<short-topic>/source-manifest.md`, which would
put the spec's research in a second folder.

**Scripts that edit the folder.** Apply edits all or nothing, with a backup first, and after any edit
of a machine-read line rerun the instrument that reads it; derive a relation's edges from the text
and check connectivity instead of assuming a chain. A script that writes a spec table from
hard-coded texts puts approved edits back: update such a generator in the same change as the text it
emits, or run it on a copy and diff before writing.

**Each backup round gets a new folder,** named by `date +%H%M%S` and made with `mkdir` without `-p`, so
that a reused name fails; or copy with `cp -n`, which overwrites nothing. Put one backup command on a
line, and name the folder in the checkpoint: a second round's command line still held a copy to the
first folder, and 3 of its 5 files were overwritten with edited ones while nothing failed.

## What Stays Outside

- **The code, and the tests and fixtures the work ships**: they live where the project keeps them,
  and the spec cites them by path. A test that only checked the spec, never shipped, is scratch.
- **The task document** (`tasks/<PREFIX>-<slug>.md`, the file product-brief writes): it is the work
  item, and many have no spec. The shared slug ties the two, so one search finds both.
- **Hand-off notes** (`.ai/handoffs/<date>-<slug>.md`): one per session, not one per spec.
- **Learnings** (`.ai/learnings/<slug>.md`): the learnings store, one file per task across the
  whole project, named by the same slug so one search finds it with the spec.
- **Raw data the work pulled**: a production export, a log or transcript download, anything holding
  personal data or secrets. This folder is committed with the code, or to a separate specs
  repository, unless the project keeps `.specs/` untracked (`SKILL.md` of the `spec-driven-dev`
  skill, "Spec Storage Convention", and
  [Shipped specs](#shipped-specs-the-teams-choice) below), and a file that was ever committed stays
  in git history after it is deleted, so the data stays in the gitignored `.ai/tmp/`, where
  initiative-cleanup never sweeps an input. `research/` records what was derived from it, where it
  came from, when it was pulled and on which day the raw data is deleted: four weeks after the pull,
  unless the project names another day.

## The Ticket Line

The first document, `requirements.md` for a Large task or `spec.md` for a Medium one, may carry one
`**Ticket:**` line under its title: the tracker key or link of the work, such as `ABC-123`, with
several separated by commas. Delete the line when the work has no ticket. The other documents do
not repeat it, so there is one copy to keep right, and a search for the key finds the spec through
that line.

A key can read as one of the spec's own ids: a tracker project keyed `AC`, `UC` or `NFR` writes
keys such as `AC-12`, and a link carries the key in its address too. So test-planner's harvest and
plan-critic's citation check leave the `**Ticket:**` line out of their id searches.

The ticket never goes in the folder name. AGENTS.md keeps ticket numbers out of a slug, because the
folder name is fixed at the first artifact and hand-offs and learnings cite it, while a ticket can
be moved, split or renumbered.

## Shipped specs: the team's choice

What happens to a spec when its work ships is the team's choice, and the kit does not make it. The
project records the choice as one line of its AGENTS.md, below its `### Project rules` heading (the
part kit-setup never rewrites), reading `Shipped specs: <label>` and nothing else; a list marker
before it is allowed. The reason for the choice, or the specs repository's name, goes on the next
line, so the record line stays exact. The labels, exactly: `delete`, `commit with the code`,
`separate specs repository` and `keep untracked`. initiative-cleanup reads the line when it reaches a
shipped spec.

| Recorded | During the work | When the work ships (initiative-cleanup) | The record survives in |
| --- | --- | --- | --- |
| no line (today's rule) | committed with the implementing code, never ahead of it; untracked where the project rules `.specs/` untracked | deleted after cleanup's gates | git history if it was ever committed; nowhere if it was untracked |
| `delete` | as above | deleted after cleanup's gates | as above |
| `commit with the code` | committed with the implementing code | kept | the repository |
| `separate specs repository` | the team's own mechanics; the repository is named on the next line | nothing deleted; cleanup reports the spec | the specs repository |
| `keep untracked` | never committed | kept | the local folder only |
| any other text after `Shipped specs:`, or two such lines | (unchanged) | cleanup asks the operator and deletes nothing | (unchanged) |

A multi-service spec, and any spec of a team project, follows `references/multi-service.md` in the `spec-driven-dev` skill:
with no line it lives in the tracked location and is committed there once all its documents are
approved, or with the implementing code in the monorepo layout, except one that streams will build,
which is committed before their briefs are cut. With a line, its
Where the spec lives (`references/multi-service.md` in the `spec-driven-dev` skill) says what
each label changes there: under `keep untracked`, or `delete` where `.specs/` is ignored, the spec
is a single uncommitted copy; under `commit with the code` and `delete` a multi-service spec is
still committed once, and the label decides only cleanup; a team project's specs follow
A team project's specs (`references/multi-service.md` in the `spec-driven-dev` skill).

**Where people outside the team can read the repository, the name of a private folder is private too.**
A tracked ignore file is read by everybody, so a line such as `clients/<name>/` tells them what you keep
from them. Put such a folder into the clone's own exclude file, whose path
`git rev-parse --path-format=absolute --git-path info/exclude` prints, once in each clone, because git
passes that file on to nobody. A name that stood in a tracked ignore file stays in its history.

With no line, today's rule applies: the first row, which `SKILL.md` of the `spec-driven-dev` skill states under "Spec Storage Convention".
The warning for the `delete` choice, in one sentence:

Under the `delete` choice the spec leaves the tree when its work ships: its record stays in git history if it was ever committed, and nowhere if it was kept untracked, unless its decisions and changes were first copied into the PR description.

So before a spec is deleted, under that choice or with no line recorded (the same outcome), copy the
D rows (Key decisions) and the CH rows (Changes after approval) of its `overview.md` into the PR
description, or into the commit body when there is no PR
(`references/overview-and-changes.md` in the `spec-driven-dev` skill, "The close"). A spec written before the overview
existed has no such rows.

## Older Folders and Project Rules

- A spec folder written before this layout is not reorganised: hand-offs, reviews and commit
  messages cite its files by path, and moving them breaks every citation. New files follow the
  layout.
- A project whose AGENTS.md lays out its spec folder differently follows its own rule. Say which
  one you are following.
