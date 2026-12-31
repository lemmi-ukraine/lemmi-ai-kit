# Runtime hazards of scripted runs and sub-agents

Read this before you message a sub-agent that a scripted run is driving, hand a stage of such a run
to another session, let a worker wait on a background run, launch helpers from inside a sub-agent,
set a run's width, wait for its end, read its result, stop or resume a run, write a loop in which one
stage fixes and another verifies, or trust a run's final summary. A workflow here is the harness
feature that runs scripted sub-agents and keeps a journal of what each stage returned.

- **Never message a running workflow agent.** A message to a sub-agent that a workflow was still
  running started a second live copy of it, so two writers worked at once (observed once). To change
  course, let the run return and brief again; to end its agents, stop the run and never one agent by its
  id: the originals ended, the copies worked on, and the run took their results. A sub-agent that has stopped is a different case: the
  bullets of the "Resuming a worker" section of the skill cover a native one, and the journal bullet
  below covers a run.
- **Hand a last stage over as a standalone script with its arguments, never a resume id.** A resume
  id works only in the session that ran the workflow, so a stage handed to another session by id has
  nothing to resume (observed once). Write the stage as a script that takes what it needs (the
  commit, the paths, the report folder) as arguments. A workflow script re-invoked by path runs its
  own hard-coded text, and `args` it never reads do not reach it: passing them would have re-run
  round 1's contract as round 2 (stopped within a minute; the build diffed clean), so write a new
  script for the next round, or make the script read `args`.
- **Before you wait for a job that another session handed over, look whether it still runs:** when its
  agents' transcripts last changed, whether the session that launched it lives, and whether its journal
  already holds the results you need. Two coordinators waited about ten minutes for agents that were dead.
- **A sub-agent stays in its turn while its background run, or a worker it resumed, finishes.** A
  sub-agent that ended its turn to wait for a background run was not woken when the run finished
  (observed once), and one that ended it to wait for a worker it had resumed with a message handed
  back an in-progress result early, three times. It waits inside its turn, with a command that exits
  when the run or the worker does or at a time limit (its brief's, else its own), and returns either
  way, saying which.
- **Inside a sub-agent, an `Agent` call can return only when its helper hands back.** Only calls
  issued together in one message overlapped (observed once; re-check after a harness upgrade), so a
  coordinator that runs as a sub-agent issues the helpers that may overlap as several `Agent` calls
  in one message and plans none of its own work beside them.
- **A pipeline has no width, so limit the agents yourself.** `pipeline()` starts every item's first
  stage at once, up to the harness's own cap on concurrent agents. A width rule in a brief ("at most
  two agents") needs a limiter that you write in front of each agent call, and a count of the
  agents running in the first minute (observed twice in a consumer project: two ran at once only
  behind a limiter; re-check after a harness upgrade).
- **Size the rest of a run from what its first helper really ran with,** not from the script's options: its
  transcript holds the model, the prompt as delivered, the times and, as `perTurnEffort`, the effort. In 353
  scripts of one machine that asked for less, all 2,163 helpers ran at the highest level, because
  `CLAUDE_CODE_EFFORT_LEVEL` outranks a script (Claude Code 2.1.358, 2026-12-30).
- **Give a headless run on Windows its scratch folder as a full path with its drive letter,** with either kind of
  slash or in Git Bash's form. The short form with a tilde (`NAME~1`, which `%TEMP%` can hold) is refused, a path
  that opens with two slashes is read as a network path, and `/tmp` is one folder for the file tools and another in Bash (2.1.358, 2026-12-30).
- **A run's completion notice shows only the start of a large result, so read the rest from the
  task's output file or the journal.** The notice was cut with a truncation marker on results of
  80 to 180 KB, and at about 5 KB where it was measured against results up to 300 KB (observed
  twice in a consumer project). The whole return is the `result` key of the task's output JSON,
  and each agent's own return is in the run's `journal.jsonl`. Read that journal,
  also when the file is empty or has no `result`, with
  `uv tool run --python "~=3.11" python -B -E "${CLAUDE_PLUGIN_ROOT}/skills/orchestrate/scripts/workflow_results.py" RUN_FOLDER`,
  not with a reader of your own: RUN_FOLDER is the transcript folder the launch named, and you get one
  line per agent with the size and the start of its result, or "no result". `--result AGENT_ID` prints
  one result whole. Exit 2 means that the journal could not be read, never that nothing is missing.
- **Only the completion notice says that a run is over, never a count of `result` rows.** The journal
  has no row for the end (724 journals on one machine held `launched`, `started`, `result` and
  `failed` rows and no other), an agent can leave no closing row (of about 4,000 agents in one
  machine's journals 88 left a `failed` row and about 950 nothing after `started`), and a later stage
  may depend on a condition, so how many results will come is not known ahead: a loop that waited for
  two ended while a later agent still worked, and two more waits ran into their time limit (observed once).
  Do other work until the notice comes; a wait that must be a command watches the task's output file,
  with a ceiling. For an early result run that script once, with no loop around it.
- **Check the journal for a stage with no result.** A verifier stage that returned no commit id
  was skipped without an error, so nothing flagged it (observed once). A restart of the Claude
  Code process ends a background run even when the session goes on, and the journal then keeps
  `started` with no result for each stage in flight (observed on four days in two projects, not
  re-checked since). After every run, and after any restart, run the script of the bullet on a
  large result, which names every stage with no result, before you decide anything. Run a named stage as a standalone
  script, as the second bullet says. When its files are on disk and its brief does not make a
  resume continue from its checkpoint, let that script finish from them with a fresh agent that
  re-checks them: a resume runs the stage again from its first step (next bullet).
- **A resume replays only the unbroken prefix of cached calls.** The run's agent calls come back
  from the cache in script order while each is unchanged; the first call that changed, failed or
  never finished, and every call after it, runs again from its first step (the harness's own rule;
  observed twice, once when an editor whose prompt listed earlier results in a new order started
  again over files it had edited). Before a resume, read the journal and name the first call with
  no result: everything after it runs again. Sort whatever a call's prompt embeds from earlier
  results by a stable key (an id, never the order they finished in), so a resume builds the same
  prompt and the cached call still matches. Replace each finished call that wrote files with a stub
  that points at its saved record before you resume, so a resume can never re-apply an edit.
  Behind a `pipeline()` or a limiter a later stage is called when an earlier agent ends, so the
  order of the calls differs from run to run: a stopped review got 6 of its 18 saved results back,
  the scouts called in a fixed order, and eight finished deep reviews ran again (observed once). In a
  fan-out that could run past a usage window, fix each agent's label at launch and carry the run on
  by label instead: find in the journal the labels with no `result` (a `started` row carries the
  label and the agent id, a `result` row the id), and launch a script that runs only those, each with
  its brief unchanged, from its file or else from the agent's transcript (look in one of its first
  two user rows for `The computed task text follows:`; below it each line is indented two spaces).
- **Never stop a running workflow to change its pace.** A stop ends every agent in flight (observed
  once in a consumer project: six agents ended within 0.07 s of each other with no result, about an
  hour of agent time), and the bullet above says what a resume then repeats. Choose the pool, the
  number of agents the script runs at once, before launch. To go faster, start more runs on items
  no other run holds: each item's first write is its checkpoint file, made by an operation that
  fails if it exists (as [the return-note rule](../../orchestrate/references/brief-template.md)
  makes the return note), and the item's brief makes an existing file a stop, so a second run skips
  an item a live run holds; a cut run's items are finished from their files, as the journal bullet
  says. Stop a run only when nothing unique is in flight, that is, no agent holds work that is not
  yet in a file, and say first what the stop would lose.
- **In a fix-and-verify loop, pin each stage to the revision it reads, and escalate a verifier's
  stop.** A verifier can read a revision other than the one the writer produced, and a verifier
  that stops because it cannot read what it was pointed at looks, to a loop that counts what comes
  back, like one more finding (observed once). Put the id of the revision to read in each stage's
  prompt (a commit id, or a content hash such as `git hash-object <path>` when nothing is
  committed), have the writer return the id of what it wrote, and point the verifier at that id. A
  verifier's stop goes to the orchestrator as an escalation and is never counted as a finding.
