# Human Docs: When and How to Update Them

A spec changes code, and the docs people read must change with it. This guide says when a doc
update is planned, made and checked, and how a diagram or a status table stays true.

## Scope

Every project doc a person reads: the README, `docs/`, ADRs, runbooks, onboarding pages. AI
instruction files (AGENTS.md, CLAUDE.md, skills, rules) are out: they have their own rules.

## When: the five moments

Each moment has a step that owns it, because a doc update that no step owns is left to the
review at the end, or to nobody.

| Moment | Step | Who acts | What happens |
| --- | --- | --- | --- |
| Design | the Design step of a Large spec (`design.md`), or the section list of a Medium `spec.md` | the authoring agent; the reviewer approves the plan at the gate | The spec's Documentation Impact table plans every doc update (next section), so a missing one can still be added at the gate. |
| Task | the Tasks step (`tasks.md`) | the authoring agent | Each row becomes a task, or an acceptance criterion of the code task, and lands in the same PR as the code, because a doc update left for a later PR is the one that never gets made. plan-critic reports a row with no task. |
| Implementation | implementation, in the task that carries the row | the implementing agent or session | The doc is updated as built, not as designed: the design is a plan, and the doc must match the code. A diagram meant for a project doc is finished in that doc, as built; the spec keeps the draft or a link. |
| Close | post-task-review Step 7a | the session that runs the review | Step 7a ticks the rows that are done, before Step 7's matrix sweep looks for what the plan missed. An unticked row is a finding, never skipped: the update was approved with the spec. Ticking Done is progress, never a change after approval. |
| Retirement | initiative-cleanup, when the work ships | whoever runs the cleanup | A diagram that exists only in the spec is moved to the project doc or dropped on purpose and named in the cleanup report. It is never deleted silently, because the spec may hold its only copy. |

### Design: the spec's Documentation Impact table

The table is the `## Documentation Impact` section of `design.md`, or of a Medium `spec.md`, one
row per doc update:

| Doc | What changes | Task | Done |
| --- | --- | --- | --- |
| `docs/orders.md` | the status table and its state diagram gain `refunded` | Task 4 | [ ] |

"Doc" is the doc's path, and "What changes" names the diagram, table or section. "Task" is
filled when `tasks.md` is written, and "Done" is ticked at the close. Find the rows in two ways,
because each misses what the other finds:

1. **The project's doc map.** Look up each file the design creates or modifies in the project's
   code-to-docs matrix (Step 7's matrix) if the project keeps one, else in the sample in
   `references/doc-impact-matrix.md` in the post-task-review skill, read for its shape and not
   its paths.
2. **A search of the docs** for each changed path and name: a file, a symbol, a status, an
   endpoint, a setting. The pathspec below covers Markdown; add one for any other doc format:

   ```bash
   git grep -n -i -F -e "<changed path or name>" -- "*.md"
   ```

A spec with nothing to update writes one line in place of the table:
`None: searched <where> for <what>.` A bare "none" is a finding, because it reads the same as a
search nobody ran. The overview's `## Human docs to update` section is one line that links this
table and never restates it ([overview-and-changes.md](overview-and-changes.md)).

## How: diagrams and status tables

Draw a diagram as a `mermaid` fenced block inside the document it explains, so that it changes
in the same diff as its text. An image or an export from another tool is the exception: in a
spec it goes in `diagrams/`, linked from that document
([spec-folder.md](spec-folder.md#what-goes-where)).

1. **Choose the diagram by its question.** A sequence diagram answers who calls whom, in what
   order. A flowchart answers which branch is taken. A state diagram answers which statuses
   exist and how one becomes another.
2. **For statuses, a table is the master and the state diagram a view of it.** The table's
   columns are state, meaning, entered when, leaves to. Change the table first and redraw the
   diagram from it, and where the two disagree the table is right: its "leaves to" column gives
   every arrow, while a drawing cannot say what a status means. A multi-service design does the
   same with its tables ([multi-service.md](multi-service.md#the-three-sections-of-designmd)).
3. **One question per diagram.** A diagram that mixes two is hard to read and has two reasons to
   go stale: draw two.
4. **About a dozen nodes at most.** Past that it is neither read nor kept up: split it, or draw
   it one level up.
5. **Names as they appear in the code.** Spell a status, a class, a service or an endpoint as
   the code does, so that the search for a changed name finds every diagram and table showing it.
6. **An "as of" line** above each diagram, or above a status table and its view, naming the
   commit or date it reflects: `As of: <commit or date>`. It tells the reader how far the code
   may have moved since, and it changes whenever the diagram or table does.
7. **One copy only.** The project doc holds the finished diagram or table, and every other
   document links to it: two copies drift, and a reader cannot tell which one is true.

### The two kinds of status table

"A table with statuses" can mean either of two tables. An update to either is planned as a row
of the spec's Documentation Impact table, and each stays current in its own way:

| Kind | What it is for | Columns | How it stays current |
| --- | --- | --- | --- |
| Lifecycle table | the statuses one entity can have (an order, a job) and how one becomes another | state, meaning, entered when, leaves to | It changes in the same PR as the code that adds, renames or removes a status or a transition, and its state diagram is redrawn from it (item 2). |
| Progress table | how far a rollout or a migration has got, item by item (a service, a table, an endpoint) | item, status, as of | The task that moves an item updates its row, and that row's "as of", in the same PR. It has no transitions, so it gets no state diagram. |

### Example: a lifecycle table and its view

As of: `<commit or date>`

| State | Meaning | Entered when | Leaves to |
| --- | --- | --- | --- |
| `pending` | placed, not yet paid | the order is placed | `paid`, `cancelled` |
| `paid` | payment confirmed | the payment succeeds | none (final) |
| `cancelled` | closed unpaid | the buyer cancels, or the payment times out | none (final) |

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> paid
  pending --> cancelled
  paid --> [*]
  cancelled --> [*]
```
