# Multi-service streams: reading the graph to plan, dispatch and branch

Read this when the plan in front of you is a multi-service one: its `tasks.md` has a `## Streams`
table and a `## Merge and deploy order` table, and a team map names the service repositories. A plan
for one repository needs none of it. `SKILL.md` § 2 (Default 2) points here, and `initiative-planner`
and `stacked-pr-planner` read the same tables for the concurrency cap and for the branches.

- **"Workspace" on this page** is the parent folder that holds the team's service repositories, the
  folder the team map describes. This skill uses the word for two other things, an external agent's
  working directory and Codex's write sandbox ([external-agents.md](external-agents.md)), and
  neither is meant here. A worker's sandbox stays its own repository: every path in a brief starts
  with the service as the team map names it (`billing`, or `apps/web` in a monorepo). A worker
  started inside that folder drops that name, and one started at a monorepo's top folder keeps the
  path as written.
- **The spec side needs no Orchestration skill.** The sections of `design.md`, the task fields, the
  two tables and `spec-check` are written and checked with the Core and Planning packs. Spec-driven-dev's
  multi-service reference describes them; this page names that reference and never links it,
  because the packs install apart. This page is the part that hands the streams to sessions.

## Streams from the graph

A stream is the tasks whose Stream field names it, and one session runs it. Its repositories, write
paths and contracts are computed from those tasks and never restated. Every row of `## Streams`
names exactly one owner session and a State: `not started`, `running` or `done`. The example is a
workspace of orders, billing and shipping, where orders produces C1, billing and shipping consume
it, and C1 moves from v1 to v2.

- **The contract-first stream is a stream of its own.** For a contract that changes, one stream
  agrees the new version and publishes the contract test: consumer-driven, written by the consumers
  and run by the producer, or a mock. Every stream that produces or consumes that contract has it as
  a predecessor, directly or through others, and starts only after it is done. In the example S1 is
  that stream, and S2 orders, S3 billing and S4 shipping each have S1 as their only predecessor.
- **Side by side.** Two streams run side by side when neither is a predecessor of the other, directly
  or through others. S2, S3 and S4 do, because their write scopes are disjoint and only orders
  changes C1.
- **Tasks that collide are not side by side.** Two tasks that change one contract, or write one
  path, never run side by side. Put them in one stream, or order their streams by predecessor, and
  have the plan say which.
- **A contract cycle that holds an incompatible change has no safe order.** Emit no order for it,
  report the cycle as a Blocker that names its contracts, and send the plan back to its spec author.
- **Merge and deploy follow the contract's direction.** The producer's addition of the new version
  merges and deploys before a consumer moves to it, and the removal of the old version comes last.
  Every row of `## Merge and deploy order` names the pull requests it waits for. The Predecessors
  column gates when a stream's session starts and the Waits for column gates when its pull request
  merges: S3 starts once S1 is done, and its pull request merges only after the one that adds C1 v2.

## A changed contract is a chokepoint (`initiative-planner`)

A changed cross-repository contract is a chokepoint in `initiative-planner`'s sense and a named
contended input in Default 2: every stream that produces or consumes it waits for the one thing the
contract-first stream settles, the agreed new version. Name the contract in the chokepoint
derivation (C1 in the example) and put its contract-first stream first. The streams under the cap
are the streams of the graph, the rows of `## Streams`: S1, S2, S3 and S4 in the example. Derive the
cap from its three inputs as Step 4 of `initiative-planner` does. The graph fixes the streams and
their order, and it asserts no number.

## Before a wave: check, then dispatch only what is ready

Both checks are report-only until the kit's maintainers rule on blocking, and both run with
`--baseline`, judged by the accepted-findings file in the tracked location. Show each finding line as
a Major marked with the check's name (`spec-check` or `brief-check`), whatever severity the check
printed: it is shown, and it does not stop the dispatch. A line that starts `pre-existing:` is a
finding the team accepted as already there, and one that starts `stale:` an accepted finding that
is gone: count each kind in the dispatch note and show neither as a Major. With no file, every
finding prints as a finding line. Never pass `--write-baseline`: only a person accepts findings, in
the pull request of the repository that holds the file. Set `KIT_CORE_PLUGIN_ROOT` as the pack
README says. Every path is absolute, because the command runs from the `src/` folder of Core.

```bash
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit spec-check --workspace "<absolute workspace folder>" --spec "<absolute spec folder>" --baseline
uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit brief-check "<absolute brief file>" --workspace "<absolute workspace folder>" --baseline
```

1. **Pick the ready streams.** Read State and Predecessors off `## Streams`. A stream is ready when
   it is `not started` and every predecessor is `done`. While S1 is `running`, none of S2, S3 and S4
   is dispatched. While S1 is `not started`, only S1 is, because the contract-first stream has no
   predecessor. Once S1 is `done`, S2, S3 and S4 go together.
2. **Cut one brief per ready stream** from [brief-template.md](brief-template.md), its Service block
   filled in, and write it to `<spec>/briefs/`. Print the stream's row with the lookup,
   `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit team-map --workspace "<absolute workspace folder>" --service <service>`,
   and copy that row whole into the brief, with the lookup line beside it: a worker started inside a
   repository reads no file of the parent folder, so the brief is the only way the row reaches it,
   and the lookup line is a convenience for a worker that can run the kit's commands, never the
   only copy.
3. **Run `spec-check` with the spec folder** (the first command) now that the briefs exist. It reads
   every brief under `<spec>/briefs/` that has a Service section, and finds one whose repository is
   no node of the graph. Show what it prints. Exit 2 means it could not measure: record that as
   unresolved. A `no verdict` from it means the design is not a multi-service one.
4. **Run `brief-check` on each brief** (the second command) and show what it prints. It prints every
   finding as `BLOCKER`; the rule above records each finding line as a Major marked `brief-check`.
   Read the run as the table below says.
5. **Dispatch** the ready streams as § 2 says. Put the results in each stream's dispatch note: the
   `spec-check` run, then one line for its brief with the exit code and what the run is shown as,
   each with its counts of `pre-existing:` and `stale:` lines when it printed any.

| Run | Show it as | The stream |
|---|---|---|
| exit 0 | a pass | dispatched |
| exit 1 | each new finding as a Major marked with the check's name | dispatched |
| exit 2, `could not measure` | unresolved, never as a pass | dispatched while the checks are report-only |
| exit 2, `no verdict` | no verdict | not dispatched |

A brief with no Service section is an ordinary brief of one repository, and `brief-check` answers
it with `no verdict`. Every brief a multi-service plan dispatches is a service-scoped one, so write
the Service block into it and run `brief-check` again. A run that could not measure does not hold
its stream while the checks are report-only: that was decided on 2026-11-30, and holding the stream
until the run can measure was declined. A dispatch note for the wave of S2, S3 and S4 reads:

```text
wave: S2, S3, S4 (S1 done)
spec-check: exit 0, pass; 1 pre-existing, 0 stale
brief-check S2: exit 0, pass
brief-check S3: exit 1, no-scratch shown as a Major marked brief-check; dispatched
brief-check S4: exit 2, could not measure, unresolved, never a pass; dispatched
```

## A changed input makes a new brief

A dispatched brief is never edited. When an input it pins changes after dispatch, as when C1 moves
from v2 to v3 in the spec (a new spec commit), three rules hold:

- **A new file name.** The changed input gets a new brief under a new name in `<spec>/briefs/`. It
  carries the new version and the new spec revision, and it passes the checks above before dispatch.
- **No edit after dispatch.** The running session read its brief once, and a file changed under it
  reaches only a session that reads it again, so the dispatched brief stays as it was.
- **A message to the running session.** Tell it by message and name the new brief in it. The brief
  template's rule on a change made while workers run says the same.

## One layer table per repository (`stacked-pr-planner`)

A pull request is based on a branch of its own repository, so a dependency between repositories is
a contract edge and never a stacked layer. The planner asks its Step 3 question once per contract
edge, and one file holds the whole plan:

- `<tracked location>/.specs/<initiative>/topology.md` is at the tracked location, never inside a
  service repository. It holds one `### <repository>` heading with a layer table under it for each
  repository. A Branch cell reads `<repository>:<branch>`, so a row read alone keeps its repository.
  The file keeps the name `topology.md`, because `initiative-cleanup` recognises it by name.
- A repository that consumes a changed contract names, as the predecessor of its first pull request,
  the producer's pull request that adds the new version: billing's and shipping's first rows name
  the orders pull request that adds C1 v2. The producer's removal of the old version names the
  consumers' pull requests in turn.
- A pull request in a repository that neither produces nor consumes a changed contract names no
  predecessor in another repository (payments, when the plan has a task there).
- The file is committed with the spec, once, when every spec document is approved and the user
  asks for the commit, before development starts, because the code lands in other repositories.
  Spec-driven-dev's multi-service reference, in the Planning pack, has that rule.
