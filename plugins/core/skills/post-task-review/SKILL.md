---
name: post-task-review
metadata:
  type: workflow
description: >
  Post-task review of code, conventions, documentation and learnings. Use before the first edit
  of a task, and at every completion event but a tiny change's: a finished task, a precondition
  stop, a gate report, a hand-off.
---

# Close a task

Project rules hold; for a tiny or small task, not those on plans, the yes before the edit, and closing above the pointer to this page.

**Tiny? Read only this.** A typo, a comment or formatting, not part of another task. Nothing behaves differently: no name, value, setting, log line or
message to another program changes, and a search finds no program or test that reads the old words. Nobody follows the text as an instruction: no
skill, rule, prompt or command. Unsure means no. Change it, read the diff (more in it? go on below), say in one line `Tiny: <what changed>`. Nothing
else is owed, but a lesson if there was one. Commit only when asked.

- Small, fewer than 3 "yes" below: this page.
- No small task, a plan or report without a changed file, or a line `Owed: the full closing review`: [the full review](references/full-review.md).
- A stop, gate report or hand-off before the task is finished: [its weight, section 3](references/effort-weights.md).

## Before the first edit

Four questions. "Not sure" is a yes. A count of files or lines is only a hint.

1. Area: does more than one part (page, service, skill) behave differently, or is a part new?
2. Blast radius: will anything outside the parts of 1 break, surprise somebody or have to follow? List it as in check 1. Unknown is what you did not open, other people's scripts, and whoever must follow later. Tests and texts that only follow count in neither.
3. Uncertainty: is the cause not shown (a failing test, a log line, the line of code)? Or do two sensible ways end differently for the person, and neither the request nor the code beside it decides? ("Who settles it?" is one; a name, a message or a retry count is not.)
4. Risk: is it in the first point of "The fresh reader", or would a plain revert leave something behind (changed data, a sent message)?

| First that fits | Then |
|-|-|
| 3 or 4 "yes", or five lines cannot hold it | no small task. Ask: a spec (`spec-driven-dev` sizes it), a smaller change, or no documents? |
| uncertainty, risk, something unknown, or a project rule asks for it | show the lines and wait for a yes |
| none of these | show the lines and start |

Another row fits later: stop, show the new lines.

The plan lines, 2 to 5: what will be different, in the person's words; files, repository and branch; the four answers in one line, each yes with
its reason, and the list of 2; what could break; the test or search for it; what you leave out of a wider reading. No plan file or plan review.
Task slug: 2 to 5 lowercase words with hyphens.

- "Fix it", or a ticket link with "please do this one", is the go-ahead where the table says start. A bare link, a task file or the answer to your question is none: wait. With nobody to ask, the lines are the result.
- Use the branch the person named, else the checked-out one; if that belongs to other work, ask.

## The six checks

For changed behaviour, show a test that fails without your change and passes with it. Then run each command the project marks as a check, once, after
your last edit; one that starts containers, reaches a network or costs money only when the project calls it safe without a person. Of the
tests run those that reach the change, through every file between, and what `Tests in CI:` in `AGENTS.md` asks for. No such line, or set-up,
dependencies or data changed: [which tests](references/tests-by-area.md). Say what ran, what did not, and which check runs it. Answer the six in
writing; "none" is an answer.

1. Who depends on it? For each name, option, message or file you changed, run `git grep -nF --untracked -e "<it>"` at the top of the repository and open every hit. Each is fine, updated or unknown.
2. Does the change match the request? Read the whole diff, new files too, line by line beside the person's words: all is there, nothing else. Try each new condition with an empty, a wrong and a repeated input. Run each command your text prints.
3. Which text still promises the old behaviour? Search docs, help texts, comments and agent instructions for the old words. Fix them now.
4. Which tests, test cases and test plans describe this behaviour? Search by name and in the person's words: the tests; `grep -rlF --include="test-*.md" --include=checklist.md -- "<it>" .specs` in the main checkout; where `AGENTS.md` says cases are kept. Correct what the request makes untrue, to the result it gives, never to what your code prints. In other tests only names and set-up may follow; one still red shows a fault in your change, or was red before: say which. Written cases: correct or add one by [the short form](references/small-task-case.md). Name each: changed, added, right, left; or "none, because ...".
5. What did I not look at? Name it and what would settle it. Run again the command behind every number you report.
6. A lesson? Did something cost you time that will cost others? Ask for your file:
   `uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit learnings-file --task <slug> --project "<absolute project root>"`
   Under its `## Common Pitfalls`: `### [YYYY-MM-DD] <finding in one line>` and five items: `- **Context**: <slug>`, Finding, Impact (what to do next time), Category (pitfall), Entity (none). Run `lint learnings` the same way, with `--project`.

## The fresh reader

Owed only for:

- What the change does: sign-in (a check of a session token too), permissions, secrets, money (a price too), personal data, deletion, a change of already stored data; or it prints a step that deletes, gives a right or shows a secret.
- A file it touches: text that agents follow (AGENTS.md, CLAUDE.md, skills, rules, product prompts); a hook, pipeline, deploy or dependency file.
- Its size: more than 100 lines outside tests, or nothing but tests.

What the change does outranks the closing command, which knows only names and size. A reader it asks for stays owed. A pull request review by
somebody else counts once it is written: put its link and verdict in the report file. If one is promised, write `Waiting for: <who>` there and start no
agent.

Start one agent that took no part in the work. Give it the person's words, the base commit, the changed files and the path of its report,
`.ai/tmp/readers/<slug>.md` in the main checkout. Add no opinion. Its brief:

> List the changed files yourself (`git diff --name-only <base>`, and untracked ones); one the author did not name is a finding. Read the diff and the code around it against the request. Try to show that it is wrong, unsafe or incomplete: run it, follow every printed step in a scratch folder, look for what is left out, and for a test or case left old, weakened or bent to the code. Text that people or agents follow: act it out in the plain case, in a neighbouring case it does not name, and a second time. Change nothing. Report for each changed file what you checked; each finding with its proof and who it hurts; as the last line `Verdict: pass`, or `Verdict: open - <what is wrong>` when a defect would make someone do the wrong thing.

Cannot start one? Ask for a new session or a waiver. Fix what it proves, or send it your proof against a finding. Only the reader writes the verdict,
and a new one after every later edit. After two rounds the open findings go to the person. Only a person may waive the reader:
`Waived: "<their words>" (<date>)` in that file.

## The closing lines

`uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/close_state.py" --slug <slug> --paths <changed files> --finished [--base <commit before your work>] [--running "<what still runs>"]`

Give `--base` when it could not measure or counted the work of others, or part of the task is on the default branch. Several repositories: each
gets its own `--repo <folder> --paths <files> [--base <commit>]`. The whole report, in this order: the plan lines, also where you started at once;
the six answers; the closing lines as printed, never your own. Do what a line says is owed, then run it again. A `Size:` line stays: the full
review's report answers it. An uncommitted file makes the last line `no`: commit or push only when the person or a project rule asks. Nothing
printed? Write `Close state unknown:` and the error's first line.

## State Contract

- State location: the reply; a reader's report
- Side effects: may correct docs, save a lesson
- Idempotency: safe to re-run
