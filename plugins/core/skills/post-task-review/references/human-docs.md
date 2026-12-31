# Human Docs: When and How to Update Them

A spec changes code, and the docs people read must change with it. This guide says when a doc
update is planned, made and checked, and how a diagram or a table stays true.

## Scope

Every project doc a person reads: the README, `docs/`, ADRs, runbooks, onboarding pages. AI
instruction files (AGENTS.md, CLAUDE.md, skills, rules) are out: they have their own rules. A
request collection the project records in its AGENTS.md is in scope too: QA and agents call the
API from it ([Request collections](#request-collections)).

## When: the five moments

Each moment has a step that owns it, because a doc update that no step owns is left to the
review at the end, or to nobody.

| Moment | Step | Who acts | What happens |
| --- | --- | --- | --- |
| Design | the Design step of a Large spec (`design.md`), or the section list of a Medium `spec.md` | the authoring agent; the reviewer approves the plan at the gate | The spec's Documentation Impact table plans every doc update (next section), so a missing one can still be added at the gate. |
| Task | the Tasks step (`tasks.md`) | the authoring agent | Each row becomes a task, or an acceptance criterion of the code task, and lands in the same PR as the code, because a doc update left for a later PR is the one that never gets made. plan-critic reports a row with no task. |
| Implementation | implementation, in the task that carries the row | the implementing agent or session | The doc is updated as built, not as designed: the design is a plan, and the doc must match the code. A diagram or table meant for a project doc is finished in that doc, as built; the spec keeps the draft or a link. |
| Close | post-task-review Step 7a | the session that runs the review | Step 7a ticks the rows that are done, before Step 7's matrix sweep looks for what the plan missed. An unticked row is a finding, never skipped: the update was approved with the spec. Ticking Done is progress, never a change after approval. |
| Retirement | initiative-cleanup, when the work ships | whoever runs the cleanup | A diagram, or a terms or data sources table, that exists only in the spec is moved to the project doc or dropped on purpose and named in the cleanup report. It is never deleted silently, because the spec may hold its only copy. |

### Design: the spec's Documentation Impact table

The table is the `## Documentation Impact` section of `design.md`, or of a Medium `spec.md`, one
row per doc update:

| Doc | What changes | Task | Done |
| --- | --- | --- | --- |
| `docs/orders.md` | the status table and its state diagram gain `refunded` | Task 4 | [ ] |
| `api-collection/orders/Refund Order.yml` | the request for `POST /orders/:id/refund` is added | Task 4 | [ ] |

"Doc" is the doc's path, and "What changes" names the diagram, table or section; for a request
file, which gets a row only where AGENTS.md records a collection
([Request collections](#request-collections)), the request added, modified or removed, with its
method and path. "Task" is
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

   With a request collection recorded, also search its folder for each endpoint the design adds,
   modifies or removes, as [Request collections](#request-collections) says.

A spec with nothing to update writes one line in place of the table:
`None: searched <where> for <what>.` A bare "none" is a finding, because it reads the same as a
search nobody ran. The overview's `## Human docs to update` section is one line that links this
table and never restates it (`references/overview-and-changes.md` in the `spec-driven-dev` skill).

When the spec's base moves after approval (at build start, and again when `main` moves before the
landing), rerun these searches on the new base and compare their hits, and sweep the files
`git diff <old base> <new base>` changed for the claims the change alters (a count, a timing, a
scope): a clean `git merge-tree` is textual and says nothing about them. A count that two documents
repeat needs the scan that guards the first.

## Request collections

A repository may keep one API request collection, for QA and AI agents to call its API from. It records the collection as one line of its AGENTS.md, below its `### Project rules`
heading, the part kit-setup never rewrites: `API collection: <tool>, <folder>`. The tool is one
lower-case word. The folder is relative to the repository root and may sit in one pair of
backticks. A list marker before the line is allowed. The line's reason goes on the next line and
states the duty: every change that adds, modifies or removes an endpoint adds, edits or deletes its
request in the same pull request. AGENTS.md is always loaded, so that reason is what reaches Small
work, which has no spec. Read the line with both commands:

```bash
grep -nE '^[[:space:]]*([-*+]|[0-9]+[.)])?[[:space:]]*API collection:' AGENTS.md
grep -n -i 'api collection:' AGENTS.md
```

**Where to read it.** Run both from the repository root of the service whose endpoint changes. A
service with no AGENTS.md counts as having no line there: the last row below is for a file that
exists and cannot be read. Only when the service's own file gives the row "no line", run both again
on the AGENTS.md at the root of the tracked location, giving the commands that file's path: the git
repository that holds the team map and the specs, named as the spec location by the `## Team map`
pointer you loaded (the workspace folder, or a specs repository directly inside it); the map file
that `team-map` names, `.ai/team-map.md`, sits below that root (`references/multi-service.md` in the `spec-driven-dev` skill).
Any other result at the service is answered by its own row, and the tracked location is not read. A
workspace's setup asks once whether to use the collection and, on a yes, writes one line there for
the whole project. A line found there counts as the service's own, with its folder read relative to
the service's repository root. A line in the service's own AGENTS.md always wins, and then the
tracked location's is not read for that service. Apply the rows below to whichever AGENTS.md you
read, and count a folder that does not exist as a folder without `opencollection.yml`. No line at the
service and none at the tracked location is the row "no line". A project with no team map has no
tracked location.

| Recorded | Then |
| --- | --- |
| no line | no step asks for a request file |
| no line at the service, one line at the tracked location | read that line as the service's own and apply the rows below to it |
| one line, tool `bruno`, a folder that holds `opencollection.yml` | these rules and [bruno-collection.md](bruno-collection.md) |
| one line, another tool, a folder | these rules only; the kit has no recipe for that tool |
| one line, tool `bruno`, a folder without `opencollection.yml` | ask the operator whether to run Bootstrap in [bruno-collection.md](bruno-collection.md), and plan no other request file until it has run |
| two or more lines; no folder; any other text; or the second command finds more lines than the first | ask the operator, and plan no request file |
| the first command exits 2 | no answer: ask the operator |

1. **One recorded collection per repository,** in its recorded folder, holding the operations
   the service's OpenAPI document lists. Never in `.specs/`: a spec may be deleted when its work
   ships.
2. **The OpenAPI document is the master and the collection a view of it,** as item 2 of "How"
   sets up for a status table and its diagram, so the collection is not the second copy item 7
   forbids.
3. **One request per operation,** keyed by its HTTP method and its path.
   - A variant of a request is an example inside it, never a second request.
   - An endpoint the OpenAPI document leaves out, such as an internal one, gets no request in the
     recorded collection. A project may keep such requests in a second folder beside it, which is
     never recorded in AGENTS.md and which no rule here plans, searches or runs.
4. **A removed endpoint's request is deleted in the same pull request.**
5. **Search before adding.** Search the recorded folder for the endpoint's full path, as the
   OpenAPI document lists it with every router prefix included, with the base-URL variable left
   out. For a removed endpoint, use the full path the base commit served.
   - **Write path parameters the collection's way.** Write each `{name}` the way the collection
     writes a path parameter (`:name` for `bruno`). This is the exception to item 5 of "How",
     because the tool rewrites path parameters.
   - **Run it from the repository root.** `--untracked` also reads a request file this task wrote
     and has not staged:

   ```bash
   printf '%s\n' "/orders/:id" | git grep -n -F --untracked -f - -- "<folder>/"
   printf '%s\n' "{{baseUrl}}" | git grep -c -F --untracked -f - -- "<folder>/"
   ```

   The pipe hands git the path as it is written. As an argument, Git Bash on Windows turns a path
   that opens with a slash into a folder of its own, and the search finds nothing while the control
   passes.

   - **Trust an empty answer only after the control.** The second command names the request files
     the search can see; for another tool, use its base-URL variable in place of `{{baseUrl}}`. An
     empty answer from the first counts only when the second names some: a misspelled folder makes
     both print nothing. When the control names no file, stop and ask the operator: the folder or
     the variable is not what the line says.
   - **Filter by method and exact path.** The search names every request whose URL contains the
     path, the other methods and the longer paths included. So open each file it names and read
     the request's own method and URL (for `bruno`, the top-level `http.method` and `http.url`),
     never the copies under `examples`. Keep only the
     file whose method is the endpoint's and whose URL, without the base-URL variable and the query,
     is exactly the path.
   - **Act on what is kept.** The row modifies or deletes the kept file, or adds one when none is
     kept. In work with no spec, the post-task-review Step 7 update does the same.
6. **A project with its own code-to-docs matrix** adds the clause that the sample matrix's route
   rows carry ("and the request collection where AGENTS.md records one") to its own route rows,
   because post-task-review reads the project's matrix in place of the sample.

## How: diagrams and tables

Draw a diagram as a `mermaid` fenced block inside the document it explains, so that it changes
in the same diff as its text. An image or an export from another tool is the exception: in a
spec it goes in `diagrams/`, linked from that document
([spec-folder.md](../../plan-critic/references/spec-folder.md#what-goes-where)).

1. **Choose the diagram by its question.** A sequence diagram answers who calls whom, in what
   order. A flowchart answers which branch is taken. A state diagram answers which statuses
   exist and how one becomes another.
2. **For statuses, a table is the master and the state diagram a view of it.** The table's
   columns are state, meaning, entered when, leaves to. Change the table first and redraw the
   diagram from it, and where the two disagree the table is right: its "leaves to" column gives
   every arrow, while a drawing cannot say what a status means. A multi-service design does the
   same with its tables (`references/multi-service.md` in the `spec-driven-dev` skill, "The three sections of `design.md`").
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
8. **Look at it once as its reader will see it,** rendered, and hold a drawing against the code step by
   step. In one form a line right under a table came out as a row of empty cells, and one drawing lacked
   a step that runs; no check had noticed either. If you cannot see it rendered, say so in your report,
   with the page's name.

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

### Two more tables: terms and data sources

A project doc may also keep two tables that no status table holds, each under its own "As of"
line (item 6) and planned, like a status table, as a row of the spec's Documentation Impact
table. A spec that settles what a term means, or where a datum is decided, and finds no project
doc that holds it, plans the row that adds it:

| Kind | What it is for | Columns | How it stays current |
| --- | --- | --- | --- |
| Terms table | each word the code and the specs use, with the one meaning it has here | term, meaning here, not to be confused with, decided by | A change that alters what a term covers, or finds it used two ways, corrects its row in the same PR. |
| Data sources table | where each piece of data is decided, and which copies of it exist | datum, source of truth, copies, written by | A change that adds a copy of a datum, or moves where it is decided, updates its row in the same PR. |

"Not to be confused with" is filled from a search, not from memory: in each repository the spec
touches, from its root, search for the word and its plural as whole words
(`git grep -n -i -w -F -e "<term>" -e "<plural>"`) and for its spellings in code names, which
`-w` does not match (`git grep -n -i -F -e "<spelling>"`), and name each other meaning the hits
show, with the file or symbol that carries it.

"Decided by" and "written by" name the code, spelled as the code spells it (item 5), so a reader
can check a row against the commit they work on. A table that lists the values of an enum or a
catalogue in the code is generated from it, or a project test compares the names, numbers and
membership of the two: a list kept by hand drifts from the code it copies.

### Example: a terms table and a data sources table

As of: `<commit or date>`

| Term | Meaning here | Not to be confused with | Decided by |
| --- | --- | --- | --- |
| active order | an order in `pending` or `paid` | an order the buyer can still cancel, which is `pending` only (`Order.can_cancel`) | `Order.is_active` |

| Datum | Source of truth | Copies | Written by |
| --- | --- | --- | --- |
| order total | the `orders.total` column, set when the order is placed | the invoice; the analytics event `order_placed` | `OrderService.place`; `InvoiceRenderer.render`, `Analytics.track_order` |
