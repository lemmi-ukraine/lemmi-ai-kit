# Hand-back reports and dated stamps

Three ways a delegated report, or a stamped hand-off, ends up recording something that did not
happen.

**Save the hand-back report verbatim, at once, labelled as model output.** A sub-agent's report is
the only full copy of its findings. Write it unedited, next to the record, the moment it arrives. A
digest is not a durable copy: it is where misstatements enter, so pair each digested finding with
the report's own words. A native sub-agent's hand-back can be read in three places, and each can
come back empty: the task's output file (it can be 0 bytes), the sub-agent's own transcript file
(`~/.claude/projects/<project>/<session id>/subagents/agent-<id>.jsonl`; a Workflow's agents lie in
`workflows/<run id>/` below `subagents/`), and the parent session's transcript, where the
report is a record that contains the agent id. Copy the message from the first place that holds it,
by command or script and never retyped, and write into the saved file which place it came from.
Extract it from there rather than rebuilding it from the digest.
Where the sub-agent returned through `SubagentHandback`, its own transcript holds the report as the
`message` input of its last call to it, not in its last text block, which can be a short line or
nothing.

**Write "done", "last" or "re-stamped" only after the action.** In a prompt, hand-off or record with
dated blocks, a sentence that says the stamp was refreshed has to be written after the refresh. Make
the stamp the last write, by a command that reads the clock itself (below), and stamp again after
any later patch. The rule covers every write that carries a time, not only a
stamp edit (a board entry, a label, a header's "updated" time): the same slip has been seen outside
stamp edits. When one reading cannot pin the time, write the bound between two clock readings,
never a guessed minute or a masked label. Correct a guessed stamp with a script that asserts exactly
one match per replacement and prints how many it made. A command that fails when a timestamp cited
in the document is later than the stamp would catch this mechanically; it is not built here.

**Let a command write the time, never type it.** A brief that says "take every time from `date`" is
not enough: three workers had that sentence and still typed, one of them four wrong times in an
hour. Of 48 typed checkpoint headings, 30 showed a time ahead of the clock (up to 43 minutes
ahead); a worker that switched to `date` then got its next two right. The command that writes
the text reads the clock:

- an entry of a checkpoint or a log: `echo "## $(date '+%Y-%m-%d %H:%M')" 'ITEM' >> FILE`, where
  ITEM sits in single quotes and holds no apostrophe (inside double quotes the shell would run
  whatever stands in backticks);
- a hand-off's line:
  `sed -i.bak "s/^Written: .* by /Written: $(date '+%Y-%m-%d %H:%M') by /" FILE && rm FILE.bak`;
- a commit's time: `git log -1 --format=%ci`; a saved file's: its modification time; a count: the
  script that counted.

Before handing over, hold each time in the hand-off against `date` and the files' modification times.

## What some rules of the worker preamble rest on

For whoever changes [the preamble](../assets/worker-preamble.md); a worker does not need it. Why no
general stop line stands there: [fan-out budget](../../orchestrate/references/fan-out-budget.md), section 3.
The refused sleeps: [limit recovery](../../orchestrate/references/limit-recovery.md), "Waiting on
background work". The typed times: above.

- **A script writes a repository file as bytes:** whole LF files became CRLF six times in two weeks in
  one project.
- **Checkpoints follow events:** no worker is shown a counter of its calls, and 1 of 165 kept a rule of
  "every 15 calls". Of three workers resumed after one limit stop, two found files that their
  checkpoint did not know, and the third had written over its own.
- **A designed change is finished at the stop line:** one session stopped with the test red and the
  fix only described, and another had to build it three days later.
- **The operator is asked before a hand-over:** in three of three cases they lifted the limit.
- **A compaction is no stop line:** a Workflow worker has no successor, and of 103 workers that had
  been told to stop there 99 went on without harm (5.2 errors in 1,000 calls after the first
  compaction, 7.5 before it).
