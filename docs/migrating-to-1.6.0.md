# Migrating to 1.6.0: small tasks

This release gives a small task a short way: a few plan lines in the reply, six checks at the close,
and a fresh reader only where the change carries a risk. A typo, a comment or formatting takes three
steps. The rules stand once, on the first page of the `post-task-review` skill. A new project gets
everything from `kit-setup`; a project that has the kit already needs one line by hand, below.

## The pointer

Paste this line into the project's `AGENTS.md`:

```
**Small tasks.** Load the `post-task-review` skill before the first edit of any task. If its first page has rules for a small task, they replace the sentences above for that task; if it has none, the sentences above hold.
```

It holds no number, no list and no kit version. Two people on one project can have different kit
versions, and each follows the kit they have: on an older kit the older sentences hold. It replaces,
for a small or tiny task, the sentences above it on plans, the yes before the edit and closing. Every
other rule holds, and so does each rule below it. No command writes it: `kit-setup refresh` rewrites
only its own marked blocks. Until it is there, the plan, the yes and the full review that the
project's `AGENTS.md` asks for stay, and the closing command asks for the fresh reader all the same.

**Where it goes: directly below the last rule on closing,** a rule that asks for the full review, the
checklist, a closing line or a lesson before work is called finished.

- Such a rule stands below the line `### Project rules`: right after the last one.
- None stands there: the first paragraph below that line.
- The file has no such line: its last paragraph.

**Three looks go with it.**

1. A rule above the new place that small tasks shall still meet: move it below the pointer.
2. A `CLAUDE.md` that loads `AGENTS.md` in its first lines comes after it, so its rules hold too: move
   a rule on closing there into `AGENTS.md`, above the pointer. To find such rules, search both files
   for "clos", "finish", "complet", "review" and "lesson".
3. A document that `AGENTS.md` sends the agent to can ask for the full review as well, and the pointer
   does not reach it: give it the sentence "A small task follows the first page of `post-task-review`."

## Prompt folders

A project whose product prompts live in files names their folders in one line of its `AGENTS.md`,
anywhere outside a code block, with paths from the top of the repository:

```
Prompt folders: prompts/, api/prompts/
```

A small change to a file there owes a fresh reader, as a change to `AGENTS.md` or a skill does, also
when git does not hold the file. Uploading a prompt is a yes to question 4 of the small-task page: a
revert in git does not take it back.

**Try it once:** change one word in one prompt, run the closing command of `post-task-review` with
`--finished` and that file in `--paths`; it must print `Reader: owed (…: <that file, or the ignored folder that holds it>)`. Then
take the word back. A wrong folder name gives no warning.

## Switching the short way off

For a team or a person that does not want it, or when it goes badly, one line switches it off, with
no change in the kit:

```
**The short way for small tasks is off.** Every task, a typo too, keeps the plan, the yes before the edit and the closing that the other rules ask for, and gets the full review of the `post-task-review` skill. This line wins over the first page of that skill and over the pointer to it.
```

- **For everybody in a project:** in its `AGENTS.md`, directly below the pointer. Without a pointer it
  stands below the last rule on closing.
- **For one person, in all projects:** in their own `~/.claude/CLAUDE.md`, or `~/.codex/AGENTS.md` on
  Codex.

It counts from the next session on; take the line out, and the short way is back. It only adds
checks. The closing command does not read it: it can still say `yes` without a full review, so look
for the ten steps in the report.

## What changes for you

- A small fix no longer waits for a plan review or a yes, unless the four questions of the page say
  wait: a doubt about the cause or the way, a risk, or something that depends on the change and was
  not opened.
- The closing command at a task's close takes `--finished`. It prints `Reader: owed (…)` where a fresh
  reader is owed, and the last line says `no` until the reader's report passes or a person waives it.
  A pull request review by somebody else counts once it is written.
- A small fix also corrects the tests, test cases and test plans it makes untrue. A project that keeps
  written cases outside `.specs/` says where, in one sentence of its `AGENTS.md`.
- **The session retrospective and the lesson consolidation are a pack of their own.** On Codex and on Claude Code before 2.1.331
  update Core, then install it once. [What else to change](faq.md#where-did-the-retrospective-and-the-consolidation-go-after-an-update)

**If the short way is too light for your project,** you need no new version of the kit: `small-tasks = "reader"` below `[settings]` in
`.ai/team-kit.toml` gives every small task a second reader, `"full"` the full closing review as well. `risk-paths` names files of yours that always need
a reader. Type `/lemmi-ai-kit-core:kit-setup settings`. A mistake in that file, also an old one, now makes small tasks strict until it is repaired.
Any change of that file, raising `release` too, now owes a second reader at the close of the task that makes it.
