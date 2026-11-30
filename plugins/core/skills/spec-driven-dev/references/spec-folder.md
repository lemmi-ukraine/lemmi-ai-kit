# The Spec Folder

One folder holds everything a spec produces: `.specs/{task-name}/`. Whoever opens it, a person or
an agent, finds the whole spec there: the documents, the diagrams and tables they draw on, the test
documents, and the reviews, research and scratch work behind them. What the work needs but keeps
elsewhere is listed under What Stays Outside, with the reason.

## What Goes Where

| What | Where in `.specs/{task-name}/` | Why there |
|------|--------------------------------|-----------|
| The spec documents: `requirements.md` or `spec.md`, `design.md`, `tasks.md`, `test-cases.md`, `test-plan.md`, and the `checklist.md` test-planner's ticket entry writes | the top level | spec-driven-dev, test-planner and the phased-execution re-reads open them by these names |
| A record kept across the work's sessions: a checkpoint of where the work stands (each task's status stays in `tasks.md`), a log of the open questions and the answers given, a copy of a document frozen when it was approved (such as `requirements.approved.md`) | the top level, named for what it holds | a resumed session opens them first, by the name its hand-off gives, and a frozen copy is what a later change to its document is compared with |
| For work with no initiative folder of its own, a file another kit skill writes under a fixed name in the folder it works in: stacked-pr-planner's `topology.md`, initiative-cleanup's `cleanup.md`, `cleanup-plan.md`, `forward-plan.md` and `cleanup-kinds.txt`, skill-creation-workflow's `research-brief.md` | the top level, under the name that skill gives it | that skill, and every skill that reads its file after it, finds the file by that name and place |
| A diagram | inside the document it explains, as a `mermaid` fenced block | it changes in the same diff as the text it explains, and GitHub renders it |
| A table | inside the document it explains, as a Markdown table | the same, and test-planner's case table and the tasks template's tables are read where they stand |
| A diagram that cannot be a Mermaid block: an image, a draw.io file, an export from another tool | `diagrams/`, linked from the document it explains | a document stays readable as text, and the link says which diagram it relies on |
| A table a document presents that is too large for it, or that is kept as a CSV or a spreadsheet; measurements and baselines go in `research/` whatever their format | `tables/`, linked from the document it explains | the same |
| The record of the test runs that prove a task: the command and summary line of the red run before its change and of the green run after it | `tasks.md`, under that task, beside its Status; a full output kept as proof in `research/`, linked from that record | a Done in `tasks.md` is a claim, and the recorded command is what a resumed session runs again to check it |
| A review of the spec: a saved plan-critic report, a cold read, a reviewer's notes, a scenario probe's result | `reviews/` | the documents stay apart from the comments made on them |
| Research and evidence: notes, sources, measurements, a baseline captured before a change, and the source manifest of a research run made for the spec | `research/` | a later reader can tell evidence from decision, and evidence is kept until the claim it supports is closed: a baseline cannot be taken again once the change has landed, so initiative-cleanup relocates one still needed before it deletes a shipped spec |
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

Name a file inside a subfolder by what it holds (`reviews/plan-critic-2026-11-30.md`, not
`reviews/report.md`), so a listing of the folder reads as a record.

initiative-cleanup's per-file `kinds` gate classifies by name and extension wherever a file sits:
`topology.md`, `roadmap.md`, `execution-plan.md` and `forward-plan.md` (decision records), the spec
documents other than `test-cases.md` and `test-plan.md`, the Markdown briefs in `briefs/`, `.py`
and `.sh` files (instruments), `.json`, `.sql` and `.csv` files (results) and `.txt` files
(rollback anchors). Everything else fails it as unclassified: `test-cases.md`, `test-plan.md`,
`checklist.md`, the records, `cleanup.md`, `cleanup-plan.md` and `research-brief.md` at the top
level, and the
Markdown, image and spreadsheet files in the other subfolders. Declare those in a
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

## What Stays Outside

- **The code, and the tests and fixtures the work ships**: they live where the project keeps them,
  and the spec cites them by path. A test that only checked the spec, never shipped, is scratch.
- **The task document** (`tasks/<PREFIX>-<slug>.md`, the file product-brief writes): it is the work
  item, and many have no spec. The shared slug ties the two, so one search finds both.
- **Hand-off notes** (`.ai/handoffs/<date>-<slug>.md`): one per session, not one per spec.
- **Learnings** (`.ai/learnings.md`): one buffer for the whole project.
- **Raw data the work pulled**: a production export, a log or transcript download, anything holding
  personal data or secrets. This folder is committed with the code unless the project keeps
  `.specs/` untracked (SKILL.md, Spec Storage Convention), and a file deleted later stays in git
  history, so the data stays in the gitignored `.ai/tmp/`, where initiative-cleanup never sweeps an
  input. `research/` records what was derived from it, where it came from and when it was pulled.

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

## Older Folders and Project Rules

- A spec folder written before this layout is not reorganised: hand-offs, reviews and commit
  messages cite its files by path, and moving them breaks every citation. New files follow the
  layout.
- A project whose AGENTS.md lays out its spec folder differently follows its own rule. Say which
  one you are following.
