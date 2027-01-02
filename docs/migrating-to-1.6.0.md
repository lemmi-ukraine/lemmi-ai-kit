# Migrating to 1.6.0: small tasks, and Core in several plugins

This release gives a small task a short way: a few plan lines in the reply, six checks at the close,
and a fresh reader only where the change carries a risk. A typo, a comment or formatting takes three
steps. The rules stand once, on the first page of the `post-task-review` skill. A new project gets
everything from `kit-setup`; a project that has the kit already needs one line by hand, below.
Core is also split into several plugins: [a section of its own](#the-core-plugin-is-split) says what each person updates and installs,
and which names to change. What came after this release stands at the end, under [After 1.6.0](#after-160).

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
- The same command prints `Faults: …`: whether the change has a list of the faults that somebody wrote down
  and nobody ended, and what stands open on it. It never makes the last line `no`, unless your `AGENTS.md`
  holds the line `Open faults: hold`.
- A small fix also corrects the tests, test cases and test plans it makes untrue. A project that keeps
  written cases outside `.specs/` says where, in one sentence of its `AGENTS.md`.
- **The session retrospective and the lesson consolidation are a pack of their own.** On Codex and on Claude Code before 2.1.331
  update Core, then install it once. [What else to change](faq.md#where-did-the-retrospective-and-the-consolidation-go-after-an-update)

**If the short way is too light for your project,** you need no new version of the kit: `small-tasks = "reader"` below `[settings]` in
`.ai/team-kit.toml` gives every small task a second reader, `"full"` the full closing review as well. `risk-paths` names files of yours that always need
a reader. Type `/lemmi-ai-kit-core:kit-setup settings`. A mistake in that file, also an old one, now makes small tasks strict until it is repaired.
Any change of that file, raising `release` too, now owes a second reader at the close of the task that makes it.

## The Core plugin is split

**Why.** Core had grown to more than twenty skills for very different work. Now you can switch off what you do not use, and each part has its
own page. No skill is lost. One works differently: the self-check of `flow-mapping` (`--probe-stamps`) now asks for Core's folder
with `--core-root`.

| Skills | Was in | Is now in |
|---|---|---|
| `product-brief`, `spec-driven-dev` | Core | `lemmi-ai-kit-planning` |
| `test-planner`, `requirements-review`, `test-case-review`, `release-readiness` | Core | `lemmi-ai-kit-qa` |
| `analyze-logs`, `flow-mapping`, `metric-validity-check` | Core | `lemmi-ai-kit-operations` |
| `team-progress`, `team-docs` | Core | `lemmi-ai-kit-team` |
| `session-retrospective`, `learning-consolidator`, `consolidation-critic`, `hypothesis-validator` | Core | `lemmi-ai-kit-learning` |
| `vertical-slice` | Core | `lemmi-ai-kit-python` |

**1. Update every kit plugin you have, not only Core.** An old Python plugin has no `vertical-slice`, and an old Orchestration or Prior Art
names skills that Core no longer has. For somebody with Core, Python and Orchestration:

```sh
claude plugin marketplace update lemmi && for p in core python orchestration; do claude plugin update "lemmi-ai-kit-$p@lemmi"; done
codex plugin marketplace upgrade lemmi && for p in core python orchestration; do codex plugin add "lemmi-ai-kit-$p@lemmi"; done
```

**2. Install what does not come by itself,** then start a new session.

- **Claude Code 2.1.331 or newer** has brought all new packs with Core, if Core is on where the update ran. A pack that you switch off
  or uninstall stays away at later updates. With Core installed for a project (`--scope project`) they come at local scope, for you
  alone: each member gets them with their own update.
- **Core is off where the update ran** (the project's settings switch it off, or it is off for you and on only in some projects): the
  update brings none of them and says nothing. Run the update again in a project where Core is on, or install them once as below.
  `claude plugin list` shows what you have.
- **An older Claude Code, and Codex:** install once what you use.

  ```sh
  for p in planning qa operations team learning; do claude plugin install "lemmi-ai-kit-$p@lemmi"; done
  for p in planning qa operations team learning; do codex plugin add "lemmi-ai-kit-$p@lemmi"; done
  ```

- **You used `vertical-slice` and have no Python plugin:** `claude plugin install lemmi-ai-kit-python@lemmi`, or `codex plugin add lemmi-ai-kit-python@lemmi`.

**3. A project that lists its plugins** in `.claude/settings.json` gets the new ones beside Core; a team project also adds their names,
`"planning"` and so on, to `packs` in `.ai/team-kit.toml`, as far as the team uses them, and raises `release` there to 1.6.0 in the same
change (only once the releases page shows 1.6.0. Until then leave `release` as it is, because no member can install `@1.6.0`; a team
pinned to 1.5.0 leaves `packs` as it is too, because that tag has none of the new packs). Each member updates Core (step 1) before installing a new pack that the project lists, because Core 1.5.0 still holds these
skills: beside it the moved skills would be there twice. A project that switches Core off switches the new ones off there too:
each of them needs Core, and a session there would start with one error for each.

```json
"enabledPlugins": {
  "lemmi-ai-kit-core@lemmi": true,
  "lemmi-ai-kit-planning@lemmi": true,
  "lemmi-ai-kit-qa@lemmi": true,
  "lemmi-ai-kit-operations@lemmi": true,
  "lemmi-ai-kit-learning@lemmi": true,
  "lemmi-ai-kit-team@lemmi": true
}
```

**4. Change old names in your own files.** An old name finds nothing, and a permission rule with it matches nothing. Five pages have moved as
well, and your `AGENTS.md` and `.ai/templates/requirements.md` name some of them:

| Page | Was in the skill | Is now in the skill |
|---|---|---|
| `human-docs.md`, `bruno-collection.md` | `spec-driven-dev` | `post-task-review` |
| `spec-folder.md`, `scenario-probe.md`, `requirements-guide.md` | `spec-driven-dev` | `plan-critic` |

The first line finds skills, paths and pages in your project; the second looks into your own files, which git does not see:

```sh
git grep -nE 'lemmi-ai-kit-core[^ ]*[:/](product-brief|spec-driven-dev|test-planner|requirements-review|test-case-review|release-readiness|analyze-logs|flow-mapping|metric-validity-check|team-progress|team-docs|vertical-slice|session-retrospective|learning-consolidator|consolidation-critic|hypothesis-validator)|(human-docs|bruno-collection|spec-folder|scenario-probe|requirements-guide)\.md'
grep -n 'lemmi-ai-kit-core[:/]' .claude/settings.local.json ~/.claude/settings.json ~/.claude/CLAUDE.md
```

Put the new part in each place by the two tables, or ask your agent to do it and show you the diff. For the skill list in `CLAUDE.md`
run `/lemmi-ai-kit-core:kit-setup`, which offers the kit's current list in place of yours; where yours already stands between the kit's
`skills-index` markers, run `/lemmi-ai-kit-core:kit-setup refresh`. To be asked before a skill runs, write two `ask` rules,
`Skill(skill:release-readiness)` and `Skill(skill:lemmi-ai-kit-qa:release-readiness)`; the form without `skill:` asks nobody under `ask`.

## After 1.6.0

Release 1.6.0 does not hold this part. It came to the main branch on 2 January 2027, which an install without a release number
follows, and comes with the next release for everybody who [stays on a numbered one](adoption-guide.md#stay-on-a-numbered-release).

- The closing command prints `Checks: …`: each check that the session recorded, whether your files are still those
  it ran on, and each check that your `AGENTS.md` marks and nobody recorded. None of these lines makes the last
  one `no`. To mark a command write `# lint`, `# type check` or `# tests` above it,
  in the section `## Commands`: nothing else of the file is read for this.
- Where a changed hook, rules file or another file that calls for a reader stands in none of the paths you gave, the closing
  command prints `Not in --paths, changed since …` and asks whose it is: yours and forgotten, another session's, or an earlier
  task's on the same branch, which `--base <commit before this task>` leaves out. It never makes the last line `no`.
- The release check holds the table of criteria to a new line of its report, `Criteria declared`. A report without that line
  still passes and says that nobody counted. An older kit refuses a report that has the line: update it first.
- The form for review rules asks how the author of a change can try each rule before the review, and says that a new rule counts
  from the change after the one that brings it. Your own `.ai/review-rules.md` stays as it is: to have this, add a line `- **Check:**`
  to each rule, and take the paragraph "How a rule arrives" over from
  [the kit's form](../plugins/core/src/lemmi_ai_kit/assets/ai/review-rules.md). The form for a bug and the page on stacked pull
  requests say more too: [a run with `--force`](faq.md#how-do-skills-get-updated) lays the kit's text beside yours.

### New sentences for your rules

`kit-setup refresh` changes none of your own lines in `AGENTS.md`, so these sentences come in by hand. Copy each whole line from
[the file that set-up seeds](../plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md) in place of your line that begins so; what your
project added to that line goes behind it. Where you have no such line, it is a new one in that section. **The lines under "AI workflow
rules (universal)" are bans: they stand below the heading `## Do not`, and without it they read as orders.** Where that section is missing,
bring both headings along. Update Core first: the last line leads to a page that comes with it. At the end run the kit's `lint instructions`:
Codex reads 32,768 bytes, and a file that came from 1.3.0 or 1.4.0 has about 1,800 left after this, before your own rules. What else the
seeded file has gained since 1.5.0 stands in the [changelog](../CHANGELOG.md), field `Adopter action`, 2026-12-29 and later.

| Section of your `AGENTS.md` | The line begins | New in it |
|---|---|---|
| AI workflow rules (universal) | `- Repeat an outside act` | a post or a deploy whose answer never came is looked at before it is sent again |
| AI workflow rules (universal) | `- Name an outside action` | in a CI file a title or a comment of a stranger never stands in a command, a job with a fork's files holds no secret, and a tool has an exact version. The sentence on CI files that change only on your yes has moved to the next line |
| AI workflow rules (universal) | `- Change a CI, code-owner` | outside the project a start-up file, a scheduled job, a login key and a global git setting, too, change only on your yes, and a request that names the change is that yes |
| AI workflow rules (universal) | `- Install a package` | a new package, installer or MCP server is looked up before it comes in, and one that nobody can place waits for your yes |
