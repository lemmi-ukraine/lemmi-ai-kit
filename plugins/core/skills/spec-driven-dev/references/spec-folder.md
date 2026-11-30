# The Spec Folder

One folder holds everything a spec produces: `.specs/{task-name}/`. Whoever opens it, a person or
an agent, finds the whole spec there: the documents, the diagrams and tables they draw on, the test
documents, and the reviews, research and scratch work behind them. Nothing a spec needs is in a
second place that a reader has to know about.

## What Goes Where

| What | Where in `.specs/{task-name}/` | Why there |
|------|--------------------------------|-----------|
| The spec documents: `requirements.md` or `spec.md`, `design.md`, `tasks.md`, `test-cases.md`, `test-plan.md` | the top level | spec-driven-dev, test-planner and the phased-execution re-reads open them by these names |
| A planning file another kit skill writes for this work: stacked-pr-planner's `topology.md`, initiative-planner's `roadmap.md`, orchestrate's `execution-plan.md` | the top level, under the name that skill gives it | that skill, and initiative-cleanup after it, find the file by its name |
| A diagram | inside the document it explains, as a `mermaid` fenced block | it changes in the same diff as the text it explains, and GitHub renders it |
| A table | inside the document it explains, as a Markdown table | the same, and test-planner's case table and the tasks template's tables are read where they stand |
| A diagram that cannot be a Mermaid block: an image, a draw.io file, an export from another tool | `diagrams/`, linked from the document it explains | a document stays readable as text, and the link says which diagram it relies on |
| A table too large for its document, or data in another format: CSV, a spreadsheet | `tables/`, linked from the document it explains | the same |
| A review of the spec: a saved plan-critic report, a cold read, a reviewer's notes | `reviews/` | the documents stay apart from the comments made on them |
| Research done for the spec: notes, sources, measurements | `research/` | a later reader can tell evidence from decision |
| A brief handed to a worker for one of the spec's tasks | `briefs/` | initiative-cleanup counts briefs there |
| Scratch work: a script, probe, query, baseline or output made while writing or checking the spec | `scratch/` | it can be deleted without touching anything the spec decides |

Name a file inside a subfolder by what it holds (`reviews/plan-critic-2026-11-30.md`, not
`reviews/report.md`), so a listing of the folder reads as a record.

## What Stays Outside

- **The code, and the tests and fixtures the work ships**: they live where the project keeps them,
  and the spec cites them by path. A test that only checked the spec, never shipped, is scratch.
- **The task document** (`tasks/<PREFIX>-<slug>.md`, the file product-brief writes): it is the work
  item, and many have no spec. The shared slug ties the two, so one search finds both.
- **Hand-off notes** (`.ai/handoffs/<date>-<slug>.md`): one per session, not one per spec.
- **Learnings** (`.ai/learnings.md`): one buffer for the whole project.

## The Ticket Line

The first document, `requirements.md` for a Large task or `spec.md` for a Medium one, may carry one
`**Ticket:**` line under its title: the tracker key or link of the work, such as `ABC-123`, with
several separated by commas. Delete the line when the work has no ticket. The other documents do
not repeat it, so there is one copy to keep right, and a search for the key finds the spec through
that line.

The ticket never goes in the folder name. AGENTS.md keeps ticket numbers out of a slug, because the
folder name is fixed at the first artifact and hand-offs and learnings cite it, while a ticket can
be moved, split or renumbered.

## Older Folders and Project Rules

- A spec folder written before this layout is not reorganised: hand-offs, reviews and commit
  messages cite its files by path, and moving them breaks every citation. New files follow the
  layout.
- A project whose AGENTS.md lays out its spec folder differently follows its own rule. Say which
  one you are following.
