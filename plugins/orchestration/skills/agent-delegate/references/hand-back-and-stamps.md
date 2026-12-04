# Hand-back reports and dated stamps

Two ways a delegated report, or a stamped hand-off, ends up recording something that did not happen.

**Save the hand-back report verbatim, at once, labelled as model output.** A sub-agent's report is
the only full copy of its findings. Write it unedited, next to the record, the moment it arrives. A
digest is not a durable copy: it is where misstatements enter, so pair each digested finding with
the report's own words. A native sub-agent's hand-back can be read in three places, and each can
come back empty: the task's output file (it can be 0 bytes), the sub-agent's own transcript file
(`<session folder>/subagents/agent-<id>.jsonl`), and the parent session's transcript, where the
report is a record that contains the agent id. Copy the message from the first place that holds it,
by command or script and never retyped, and write into the saved file which place it came from.
Extract it from there rather than rebuilding it from the digest.
Where the sub-agent returned through `SubagentHandback`, its own transcript holds the report as the
`message` input of its last call to it, not in its last text block, which can be a short line or
nothing.

**Write "done", "last" or "re-stamped" only after the action.** In a prompt, hand-off or record with
dated blocks, a sentence that says the stamp was refreshed has to be written after the refresh. Take
the clock reading (`date -u`) immediately before the stamp edit and make that edit the last write;
take it again after any later patch. The rule covers every write that carries a time, not only a
stamp edit (a board entry, a label, a header's "updated" time): the same slip has been seen outside
stamp edits. When one reading cannot pin the time, write the bound between two clock readings,
never a guessed minute or a masked label. Correct a guessed stamp with a script that asserts exactly
one match per replacement and prints how many it made. A command that fails when a timestamp cited
in the document is later than the stamp would catch this mechanically; it is not built here.
