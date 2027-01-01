# Reading returns: what a note says about itself, what a worker says it did, what a workflow's failures mean, and what a push would publish

A return can claim more than it has earned. Each case below is worth a check before you act on it.

## A status line, an "updated" time and a "nothing done yet" are claims

The session that wrote a note may have kept working after it did. Before you act on a status line,
a "last updated" time or a "nothing done yet", compare the note's file time with the newest file or
commit in the paths it owns and with the host's live-session list. A note older than the work it
describes is stale: say so, and correct it in place with a dated line, never by rewriting it.

Before you report a task open or done, derive its state from what it produced: its tip in the default
branch, its pull request, the files it was to place, a `Superseded` line. In one plan 14 of 16 status
cells still read "acceptance pending" after every one had been accepted. Before you call a question
open, look in the initiative's roadmap or overview for a dated answer; a "Blocked on" line is no
status. Rewrite a task's status cell in the same step that reads its acceptance.

## A worker's account of its method or its coverage is read from its transcript

A worker's "loaded the skill" or "read every reference", and a checker's "rows read" or "no
support", are claims about what it did, and a copied number looks the same as a read. Read the
worker's transcript instead. This lists each distinct Read input that names the folder, where an
`offset` or a `limit` marks a partial read; its count is not a call count, because a request record
can repeat a call already logged:

```sh
grep -o '"name":"Read","input":{[^}]*FOLDER[^}]*}' TRANSCRIPT | sort | uniq -c
```

A file read through `cat` or `sed` in a Bash call, or reached by a search or a glob, leaves no Read
entry, so a zero means "not read" only after you have read the Bash, Grep and Glob calls that name
the folder. Run the line once on a path the worker is known to have read before you trust a zero,
and read a missing transcript as UNKNOWN, never as "not read". The field names are those of the
transcript format seen on 2026-12-03.

Which model answered stands there too. A host can run a worker on another model than its call named.
In Claude Code a worker that switched because its model could not be used says so in the first line of
its report. One whose model the settings do not allow runs on another as well, and the page names a
warning for an interactive session only ([subagents](https://code.claude.com/docs/en/sub-agents), read
2027-01-02). Where the model matters, in a review or a measurement above all, list the models that
answered. Nothing printed means another format of the transcript, not that none answered:

```sh
grep -o '"message":{"model":"[^"]*"' TRANSCRIPT | sort | uniq -c
```

## That a read-only brief held is shown from the transcripts, not from `toolsUsed` or a listing

A journal's `toolsUsed` names tools, not what a Bash call did, so a file written through a heredoc
(`cat > file`) is not in it. A listing misses writes too: a `find` over the scratch area, cut short
with `head` and filled with a clone's own files, showed one stray file. In one audit of 7 read-only
workers the two together reported one deviation, and the transcripts showed 4 files from 2 workers.

Take the path of every Write and Edit call and the target of every Bash redirect, per agent, and
read the git subcommand as the first word that is not an option. A redirect is not the only shell
write: list `cp`, `mv` and `tee` and the calls that edit in place too (`sed -i`, `perl -i`, a Python
script that writes), with the files each one matched. Read each hit, because the first patterns
over-matched: `merge` matched inside `merge-base`, and 4 of 7 redirect hits were `>` operators inside
Python heredocs. Print the denominator beside every zero, as that audit did: no git write among 534
git invocations, inside the 318 Bash calls of 351 tool calls in 7 transcripts.

A worker that needs a helper script writes one anyway, so give each worker a scratch folder in its
brief (the `Scratch folder` line of the Context section in [brief-template.md](brief-template.md))
instead of "write nothing".

## After a wave that read secrets, scan its kept transcripts

A worker told never to print a key can still print one, and its transcript is kept. In each of two
waves of seven read-only workers one transcript held key-shaped values, although the brief and the
preamble said to count and never to print, and a masking read command given out after the first wave
did not prevent the second (observed once). Where the files of a wave hold credentials, or values
shaped like them:

- Name those files in every brief, each with the line ranges that hold no key: only those are opened. A mask
  is an extra and no way in ([worker preamble](../../agent-delegate/assets/worker-preamble.md), section 1).
- After every wave scan the folder of its transcripts
  ([where they lie](../../agent-delegate/references/hand-back-and-stamps.md)) and not only the notes
  and the journals, which were clean both times: the values stand in the tool outputs. Fire the
  scanner at planted values and at clean files first, and print file names and counts only.
- A hit is a question to the value's owner, whether to rotate it: name the file, never the value.

## Read a workflow's failures before its findings

Read a workflow's failures before its findings. A run whose verifier stage did not finish returns
findings without verdicts: treat every finding as unverified, and verify the load-bearing ones
before you act on them.

Count before you read. A collector that merges what came back cannot see what did not, so once the
run has finished, list its agents with
`uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/workflow_results.py" RUN_FOLDER`
([runtime hazards](../../agent-delegate/references/runtime-hazards.md)), and stop when one has no
result, unless its line says that another start of the same step returned one, or when the exit is 2, which means not counted:
a flat map over dead reviewers' findings is an empty list, which reads as a clean review.
Take each agent's result from the journal (`--result AGENT_ID`), not from the last text of its transcript, which can be
an API refusal that a collector then records as an invalid answer (each failure seen once). Before
a wave, run the collector once on a copy of a journal in which one agent's result is removed or
replaced by the text of a refusal or a limit, and check that it names the missing one, as you would
fire any guard at a known positive. Run it on one real answer too, and read what it pulled out: a
collector that expected another format read 0 of 54 verdicts.

A list that the person decides on is counted twice, once from a file and not from what a console
printed: one print stopped at the fourth of eleven findings, and the other seven came up three hours
later, after the decision.

A read that is split between agents gets the same count. Print three numbers that must add up, the full
list, the rows returned and the rows still to do, and build the last from the list less the ids in
result rows, never from names a report mentions: print them before the dispatch and again when the
readers return. 7 of 336 entries went unread while the record said all were covered.

Evidence level: preventive. No rule here was measured for frequency; the cases behind the
status-line and verifier-stage rules were caught by the reader before they cost anything.

## A reader of a part files what points outside it

Where a judge or a reader gets a slice of a longer record, its brief has it file each reference to
something outside the slice as a kind of its own, with the words. You settle those against the whole
record before one counts as invented: in one trial 7 of 8 such severe findings were true references.

## A returned text is read against the file it lands in

- After a script integrates a worker's draft, `diff` the result against the returned draft and read
  every hunk: each is a documented integration step or a defect. An integration script that added a
  field to every task also rewrote all 15 task headings.
- Before applying a returned old-and-new pair, compare the end of its new text with the text that
  follows its old text in the file, or apply it to a copy and read the changed line whole: a new text
  that runs past the end of its old text doubles the words that follow, and a once-only check cannot
  see it.
- Check a worker's quotes by command, in its return and once more in the text that goes out:
  `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit cite-check "<return file>" --quotes --project "${KIT_PROJECT_ROOT}"`,
  with `--texts "<folder>"` for quotes of saved pages or sessions. Judge the sentence beside a quote
  apart from the quote: true words can stand beside a conclusion they do not carry. Many misses at
  once are first a doubt about the command: try it on a quote you have seen in its source yourself.
- When several shipped texts describe one feature, build the evidence transcript from the list of
  claims they will make (each sentence that states an output, an exit or a refusal gets a run), give
  each fix round its own reviewer, and run one cold read across all the texts that compares their
  definitions, exceptions and exit codes with each other as well as with the code.
- Before you pick several workers' commits onto one branch, check that each unit's files at its
  range base equal the target's blobs: "no conflict" says only that git found no clash, and ancestry
  does not show it on a branch built from earlier picks.
- After the picks, check with two instruments, because each misses what the other sees: blob
  equality of every file with its unit's tip (it misses a commit dropped and added again), and
  `git patch-id --stable` plus the subject of every picked commit (it misses the end state). One
  integration agreed on 40 of 40 files and 39 of 39 commits.
- Give each such check a control that must print "no": one that compares a value with itself prints
  "yes" whatever happened. A commit that removed bad content is the positive control of the scanner
  meant to catch it. Run a unit's script from `git show <sha>:<path>`, never from a worktree that
  may hold uncommitted edits.

## Before a batch of delegated branches is pushed, read what the push publishes

A push publishes every commit, its message and its removed lines, and an amend after it rewrites ids
that others have noted. When the operator has allowed the push of branches that workers wrote, take
these steps yourself, all but the reading of step 3:

1. Extract for each branch the commit messages (authors by name only), the changed files and the diff
   without context. For a branch that deletes a secret, keep just the additions, masked, since what it
   deletes is that secret.
2. Look for keys once in each branch: `uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit leak-check --commits "<remote base>..<branch>" --project "${KIT_PROJECT_ROOT}"`
   (both variables as the pack README says) reads every commit with its message and names file, line and
   kind of a key whose form it knows, never the value. It must say that it read as many commits as the
   branch carries; exit 2 is no pass. Then search the extracts for what it does not know: e-mail addresses, local paths, names that only
   your workspace uses, spec ids and an attribution line the project bars, with a search fired at planted cases first.
   A value without the shape of a key slips past that search. So a script reads the removed values from
   git into its memory, where no command line and no file of yours holds them, hunts for each, and for
   every ten-character piece of it, in all messages and added lines, and prints only counts.
3. Give read-only readers the extracts and nothing else. Each returns a verdict per branch, every
   sentence that the push itself makes wrong ([brief-template.md](brief-template.md), "A commit message
   holds nothing that the push makes wrong") and the last line it saw: when that is not the extract's
   last line, the read is unfinished. Check in git each note that names a file, and decide every note
   in writing.
4. Check the git config for push settings, and prove you have write access with one dry-run push of a
   single branch in each repository (it sends nothing). Then push by a script that stops when the branch tip, the remote
   base or the absence of the name on the remote is not as expected, pushes one full ref with no force,
   no tag and no upstream, and reads the remote tip back.

Observed once, over eight branches: about 25 calls and three readers (390K tokens together), no
secret, 23 notes on wording and no amend.
