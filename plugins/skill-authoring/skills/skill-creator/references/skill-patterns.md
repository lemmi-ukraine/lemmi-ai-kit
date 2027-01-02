# Skill Patterns Reference

Patterns derived from the Agent Skills open standard (agentskills.io/specification),
the Claude Code skills documentation (code.claude.com/docs/en/skills), and project
experience.

## Pattern 1: Sequential Workflow Orchestration

**Use when:** Multi-step processes in a specific order.

Key techniques:
- Explicit step ordering with numbered steps
- Dependencies between steps (output of step N feeds step N+1)
- Validation gates at each stage
- Rollback instructions for failures
- Clear "STOP" points for user approval

Example structure:
```markdown
### Step 1: Gather Context
{Collect information needed for the workflow}

### Step 2: Validate Inputs
{Check prerequisites before proceeding}

### Step 3: Execute Core Action
{The main operation}

### Step 4: Verify Results
{Confirm the action succeeded}
```

The notes below go by what each step does, whatever a skill calls its steps.

In Step 1, Gather Context:
- **Ask for every missing input in one message at intake**, when no question depends on another's
  answer and nothing runs in the background. What is missing depends on the skill; a review, for
  example, may lack its scope, sources the agent has no access to, agreements nobody wrote down, who
  answers the questions it raises, how long it may take, an environment with test data, and what it
  leaves out. Skip what the request or an upstream artifact already holds, and name the artifacts
  reused. One question at a time turns intake into ping-pong, and work started before the answers are
  in builds on a partial picture. A blocking question in the middle of the work follows the
  operator-question rule instead, at most three questions a dialog (Orchestration pack: `orchestrate`
  skill, `references/operator-questions.md`), because it comes while work is under way and its answer
  can change what is asked next.
- **After discovery, list the sources found and ask what is missing**: pages out of reach, unlinked
  items, other repositories. Record the answers as sources. Discovery finds only what is linked, so a
  list nobody checked reads as complete.
- **Cap what is read.** Read related items whole only up to a small number and let the person choose
  among the rest; of the links found inside linked items, read only the titles. Unbounded reading
  costs tokens and buries the findings in noise.

In Step 2, Validate Inputs:
- **Declare each input required or optional, and say what its absence does.** A missing required
  input stops the run: with no access to the requirements there is no review. A missing optional
  input lets the run go on, and the output names the gap: an item that could not be fetched is marked
  not reviewed, a step whose sibling skill is not installed is skipped with a note. Send an access
  failure to the person (to connect, sign in or open the page) rather than working around it, and
  never weaken transport security to get through. A half-done analysis presented as complete
  misleads; a named gap does not.
- **Before a skill stops for a missing file, name what else may hold that knowledge and accept it,
  quoted with file and lines.** One gate stopped a session that had just read the facts in the
  project's `AGENTS.md`. Try the skill once in a project that never ran its setup.
- **Let the quality of what was read set the shape of the output.** Use a concrete input as given.
  Turn a vague one into a draft with TODO markers where the values belong, plus a question list. When
  the part the output is built from is missing (a ticket with no acceptance criteria), produce only
  the questions and a list of what is needed. A draft built on a guess reads as finished unless the
  guess is marked.
- **Say what happens when two inputs contradict each other or one has the wrong shape:** which one counts,
  with both named in the output, or that the run stops there. The kit's first real runs of new skills met
  such inputs with no verdict written for them.

In Step 3, Execute Core Action:
- **Cap what the person reads, not what is derived.** Order generated items (scenarios, conditions,
  nits) by consequence and group minor points of one kind into one item decided once; never group a
  blocker or a major, and never drop or merge derived conditions to fit a number: a merged condition
  reports a partly covered check as covered. A long list of near-duplicates hides the few items that
  matter.
- **A long job over like items stops once, after its first batch** (files, prompts, tickets; about ten
  is a starting value). It shows that batch and asks whether the aim and the form are right, then does
  the rest without another stop. A new aim is cheap at that point and dear at the end, and a question
  after every batch only tires the person. With nobody to ask, it goes on, and the report opens with
  what the first batch took for granted. A write outside the repository keeps its own yes (Pattern 9).

## Pattern 2: Iterative Refinement

**Use when:** Output quality improves with iteration.

Key techniques:
- Initial draft generation
- Quality check against explicit criteria
- Refinement loop with re-validation
- Termination condition (quality threshold or max iterations)

## Pattern 3: Context-Aware Decision

**Use when:** Same outcome, different approaches based on context.

Key techniques:
- Decision tree with clear criteria
- Fallback options for edge cases
- Transparency about which path was chosen and why

## Pattern 4: Progressive Disclosure Reference

**Use when:** Background knowledge that Claude applies contextually.

Key techniques:
- SKILL.md contains overview and navigation
- Detailed rules/patterns in `references/` files
- Claude reads references only when working on relevant code
- No task steps — just knowledge and examples
- A reference that condenses a living external standard names the source and its version or date,
  so its age shows; a skill that gates on it re-reads the source on each run (Pattern 10 below)
- A skill that sends its reader to a page of the repository copies nothing from it and first checks that
  the page is there. A path, value or list that a project file holds is named by that file, never copied:
  of 127 paths copied into one project's skill, 10 led to no file

## Pattern 5: Pipeline Stage

**Use when:** Skill is one step in a larger workflow (internal skill).

Key techniques:
- Clear input contract (what must exist before this skill runs)
- Clear output contract (what this skill produces)
- `user-invocable: false` since users invoke the parent workflow
- Do NOT set `disable-model-invocation: true` — Claude needs to invoke via Skill tool
- Focused scope — does one thing well
- Returns structured results for the parent to consume

## Invocation Model Quick Reference

| Skill Type | `disable-model-invocation` | `user-invocable` | Example |
|------------|---------------------------|-------------------|---------|
| Outward/destructive, timing-critical action | `true` | `true` (default) | commit-message, deploy |
| Repo-internal writes or orchestration | `false` (default) | `true` (default) | task-learnings, post-task-review |
| Background knowledge | `false` (default) | `false` | conventions, style-guide |
| Internal pipeline step | `false` (default) | `false` | plan-critic, skill-researcher |
| General purpose | `false` (default) | `true` (default) | explain-code, research |

**IMPORTANT:** Never set both `disable-model-invocation: true` AND `user-invocable: false`
on the same skill — this makes the skill unreachable by anyone. Internal pipeline skills
need `user-invocable: false` only so Claude can still invoke them via the Skill tool.

**Policy:** only outward/destructive, timing-critical skills are user-only — in the
kit, for example `commit-message`. Repo-file-writing skills and workflows stay
model-invocable; the AGENTS.md "don't auto-invoke side-effect skills without an explicit user
request" rule governs behavior, not the flag. Note `disable-model-invocation: true` also removes
the description from context (a budget saver for rare user-only utilities), blocks subagent
preloading, and blocks scheduled-task prompts (v2.1.196+).

## Description Formula

```
[What it does — 1 sentence] + [When to use it — 1 sentence] + [keywords/trigger phrases]
```

The Agent Skills spec requires: keywords that help agents identify relevant tasks.
This project also uses: quoted trigger phrases users would say, where people ask for the skill. A skill
that only the agent loads (`user-invocable: false`) names the act just before which it loads instead.

Good: "Generate conventional commit messages from staged changes. Use when the user
says 'commit', 'create commit message', or 'finalize changes'."

Bad: "Helps with commits." (too vague, no keywords or triggers)

**Where the skill helps and nobody asks for it by name, name the agent's own moment as well:** the act
just before which it has to load, such as "and yourself, before you launch several sub-agents". Five of
the kit's skills had started 0 times while their jobs were done by hand. In the four weeks after their
descriptions named that moment they started 48, 16, 3, 1 and 0 times (a count, not a trial: rules files
came to name some of them too).

## Description Budget

(facts verified 2026-07-02 against code.claude.com/docs/en/skills — re-fetch before editing)

Skill descriptions share a listing budget that defaults to **1% of the model's context window**.
On overflow, descriptions of the LEAST-INVOKED skills are dropped first — names always survive,
so `/skill-name` keeps working while model-side auto-invocation degrades silently. Each entry's
combined `description` + `when_to_use` is capped at **1,536 characters**
(`skillListingMaxDescChars`), cut from its end, so the trigger that matters most stands first. **Before
you reword a trigger that does not fire, look whether the description is listed at all:** in one session
of 2026-12-30, 18 of the kit's 49 listed skills stood there by name alone, and no wording repairs that.
Diagnose with `/doctor` (shows shortened/dropped skills). Raise
the budget via the `skillListingBudgetFraction` setting (e.g. `0.02` = 2%) or a fixed character
count in the `SLASH_COMMAND_TOOL_CHAR_BUDGET` environment variable. Free budget by setting
low-priority personal or project skills to `"name-only"` in the `skillOverrides` setting (also
usable to silence a noisy skill without editing its shared SKILL.md); it does not apply to plugin
skills, so disable an unused plugin with `/plugin` instead.

## SKILL.md Size Guidelines

| Content Type | Target | Move to references/ when |
|-------------|--------|------------------------|
| Core instructions | 100-300 lines | N/A — always in SKILL.md |
| Detailed tables | Inline if <50 lines | >50 lines |
| Code examples | Inline if <5 examples | >5 detailed examples |
| Templates | Always in references/ or assets/ | Always |
| API documentation | Always in references/ | Always |

**Content lifecycle:** an invoked skill body stays in context UN-RE-READ for the whole session. What
auto-compaction brings back differs: Claude Code 2.1.358 cut each skill at 20,000 characters (about 5,000
tokens) and brought back the five newest when it ran without the settings it fetches at its start, and
whole skills in ordinary sessions (measured 2026-12-30; so since 2.1.346). Count on the smaller: put
load-bearing rules early; workflow skills must keep phase state in files (`.specs/`), not in the skill body.

## Newer Frontmatter Fields (Claude Code)

(verified 2026-07-02 against code.claude.com/docs/en/skills — re-fetch before editing)

| Field | Semantics | When to use |
|-------|-----------|-------------|
| `when_to_use` | Appended to description in the skill listing; truncated after it; combined cap 1,536 chars | Trigger phrases / example requests. Prefer this for new skills; migrate existing ones when you touch them |
| `paths` | Comma-separated globs; the skill auto-loads only when working with matching files | Reference skills scoped to a subsystem (e.g. `src/**/*.py`) |
| `disallowed-tools` | Tools REMOVED from the pool while the skill is active; clears on next user message | A tool that must be hard-blocked (e.g. AskUserQuestion in an autonomous loop) |
| `effort` | Effort override while active (low/medium/high/xhigh/max) | Skills needing deeper or cheaper reasoning than the session default |
| `arguments` | Named positional args enabling `$name` substitution | Multi-arg skills where `$0`/`$1` reads poorly |
| `shell` | `bash` (default) or `powershell` for dynamic-context commands; powershell requires `CLAUDE_CODE_USE_POWERSHELL_TOOL=1` | Windows-native dynamic context |

`allowed-tools` is a PRE-APPROVAL grant (listed tools run without permission prompts while the
skill is active) — it does NOT restrict the tool pool; use `disallowed-tools` for restriction.
It accepts permission-rule syntax (`Bash(git add *)`) and, for project skills, is gated by
workspace trust — review grants as a security surface.

The body a session reads starts at the first heading, without the frontmatter, so a scope changed only
in `description` or `when_to_use` leaves the body teaching the old one: in the same edit, search the
whole body for each sentence that states the old scope, its "not for" table and its first step first.

## Eval Methodology (ecosystem awareness)

agentskills.io defines an eval format for skills (verified 2026-07-02): `evals/evals.json`
holds test cases (`{id, prompt, expected_output, files, assertions}`), run with-skill vs
without-skill from a FRESH context, graded per assertion with concrete evidence, aggregated
into benchmark deltas (pass-rate gain vs token/time cost). An official `skill-creator` plugin
(claude-plugins-official) automates that loop.

**This pack's position:** this pipeline is self-contained — do NOT install the official plugin
or add `skills-ref` as a dependency. New tests are saved in the form that Claude Code's own command,
`claude plugin eval`, reads (below), because it runs them with no converter. An `evals/evals.json` that a skill
holds from before is only read: that command does not know the file, and the kit's converter for it
(`tests/eval_suite.py`) is not installed with the pack. If the
official plugin is ever installed, add a disambiguation note to our skill-creator description (plugin skills are
namespaced `skill-creator:...`, but description-level routing can still confuse).

**Start with routing cases.** Every skill keeps the trigger cases of skill-creator Phase 5. A case is a
folder with two files (checked 2027-01-01 with Claude Code 2.1.358 against
<https://code.claude.com/docs/en/plugin-evals>), here for a skill `release-notes`. The request,
`evals/what-is-new/prompt.md`:

```markdown
---
tags: [guard]
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

What is new for our users since the last version?
```

And its check, `evals/what-is-new/graders/skill-fired.md`:

```markdown
---
type: tool_used
tool: Skill
input_match: '"skill"\s*:\s*"(?:[\w-]+:)?release-notes"'
---
```

A near miss has the same grader, named `skill-not-fired.md`, with `min: 0`, `max: 0` and `arm: both`.

**The tag says what a case is for.** A `guard` passes today and has to pass after every change; so does a case with no
tag. A `measure` may fail, like a request that the skill should serve and does not yet; once a change has made it pass,
tag it as a guard. Guards that all pass show that nothing broke, and only measures give a figure to quote. Keep the
brackets and add no key of your own: the command loads no case with either mistake.

The cases stand in `evals/` at the root of the plugin, never below its `skills/`, where the command refuses
them; an install of the plugin copies the folder along. It tests plugins only. Without a `plugin.json` it says "none resolved" and runs the cases with no skill at
all, so every near miss passes. For a project's own skills keep the cases in `.claude/evals/`; step 1 of
[Before a change and after it](#before-a-change-and-after-it) makes a plugin of both.

**A behavioural case, an assertion or a fixture waits for a run that can use it.** A workflow skill
regresses on its resume, gate and diagnostic paths, which a trigger case never reaches, but a
run is one prompt in an empty folder: it stops at the skill's first stop for a person's
decision, and fails in both arms on a prompt about a project
it does not hold, while a prompt the base model already answers scores the same in both. So add a
behavioural case, a judge's rubric or a fixture only after one run has shown it can separate the
skill from the model alone, and seed files only through what the runner delivers: a script that a case's
`case.yaml` names in `context.scaffold_script`, run only with `--scaffold`. Before trusting any score, plant a case
the skill must fail and check that it fails (a `measure` that fails on the old text is one), and leave out each
run that nobody graded (step 6 below).

**Build eval content only for a run that will consume it.** Before writing eval data, run one case
through the eval runner with a planted failure and build only what that run reads; when a task asks
for fixtures or assertions, ask first what will run them. Eval content built ahead of any run had
tests that checked it existed as its only readers.

### Before a change and after it

Each run is a session on the person's account, 12 to 63 cents by list price in the kit's two runs on Sonnet (2026-12-02
and 2026-12-07, below `docs/research/` in the kit's repository), more on a larger model. One run shows little: a case
that passes every second time looks repaired in one pair of four. So each case runs three times on the old text and three
times on the new one.

1. **Before the edit,** save the request that goes wrong today as a `measure`, and two guards: a request that starts the
   skill today, unless one is saved, and one that shares the words of your new sentence and needs something else. (An
   edit that should change nothing has no measure, and can only show that no guard was lost.) Then copy the skills as
   they are, on Windows in Git Bash. `<work>` is a new folder outside the project, and `<side>` is `old` here and `new`
   in step 4:

   ```bash
   mkdir -p "<work>/price" "<work>/<side>-results" "<work>/<side>/.claude-plugin"
   echo '{"name": "own-skills"}' > "<work>/<side>/.claude-plugin/plugin.json"
   cp -RL .claude/skills .claude/evals "<work>/<side>/"
   ```

   A plugin of your own needs the first line and `cp -RL "<plugin folder>/." "<work>/<side>/"`. Take an `evals/` folder
   that a skill holds itself out of the copy: it has the expected answers. Edited already: take the old file out of git.
2. **Ask, then run one case once for the price,** a `guard` that starts the skill. It has to pass: else the plugin did not
   load, as one that names `dependencies` may not, or the case is wrong. A `measure` that does not start the skill yet
   gives too low a price: a run in which it loaded cost three to five times one without it (2026-12-02).

   ```bash
   claude plugin eval "<work>/old" --case "<name>" --ablation none --runs 1 --model <model> --output-dir "<work>/price" --no-publish
   ```

   Tell the person the sum, cases × 3 × 2 at that price (four cases at 30 cents: about 7 dollars, 11 at the caps), and
   wait for a second yes. It covers steps 3 and 4. Whatever has to run again after that needs a yes of its own, with its
   price. If the sum is too much, take guards out of both copies and name them: fewer runs settle nothing. Without a yes
   the edit goes in untried, and you say so.
3. **Run every case on the old text.** A `measure` at 100% needs no edit. A `guard` below it was broken before yours:
   mend it first and begin again, or tag it as a `measure` in the project and in the copy.

   ```bash
   claude plugin eval "<work>/<side>" --ablation none --runs 3 --model <model> --max-cost-usd <cap> --output-dir "<work>/<side>-results" --no-publish
   ```

4. **Edit, copy again, run the same line again.** Two looks before it are free:
   `diff -r --strip-trailing-cr "<work>/old" "<work>/new"` shows your edit and nothing else, and
   `claude plugin validate "<work>/new"` ends with exit 0.
5. **See that only the skill differs.** `diff -r` showed it for the cases and their graders. The tables that both lines
   print at their end list the same cases with the same `RUNS`. At the top of both `aggregate-result.json` (names as of
   2.1.358), `partial` is false and `claudeVersion` the same, and so are, under `suite`, `ablation`, `modelOverride` and,
   where you named a judge, `judgeModel`. A pair in which one of these differs, or in which a case is missing on one side,
   shows nothing. A result more than a day old (`startedAt`) is no `old`: run that folder again.
6. **Leave out each run that nobody graded,** say how many, and run its case again on that side: the new runs count in
   place of all its runs there. An ungraded run scores 0 like a real failure: two of them made a gain of 0.67 that was
   gone when the case ran again (2026-12-02). In `aggregate-result.json` such a run lists no grader, as after a usage
   limit, or one of the case's `llm` graders (the case gives the type, a run only the name) holds no `judgeVotes`, with a
   null `error`.
7. **Read case by case,** never the score of the suite: it can rise while a guard is lost. In the column `PASS%` a case has
   turned when it went from 0% to 100% or back. A smaller step to or from 100% counts once a second pair shows it again:
   the line on both sides once more, with `--case "<name>"` and new results folders. Where that pair does not show it, a
   guard has held. A `measure` that turned to 100% is **won**. A `guard` that turned from 100% is **lost**: the edit goes
   back or gets other words, and the next try is another `<side>`, such as `new-2`. Any other step is **not settled**.

"It got better" takes one case won, and no guard lost or unsettled. Say it with its counts, and name each other `measure`
that fell: "starts on <request> in 3 of 3 runs, before in 0 of 3; three guards held; on Sonnet, with these skills alone".
The runner loads no other skill of yours.

`<name>` is the case's folder, `<model>` the one your sessions use; a case with an `llm` grader needs
`--judge-model <model>` in each line as well. `<cap>` is a bare number of dollars, half as much again as the line's runs
cost at the first price: a tight one stops the line, and you pay twice. Exit 1 comes with each case that fails, a
`measure` too; a case that did not load and a run that a limit ended are named above the table. Exit 2 means that the cap
or a refused sign-in stopped the line: ask, and run it again. A line that runs again gets a new results folder, because
the runner writes over an old result without a word. Twelve runs take about 20 minutes: a session starts them in the
background. The command asks once for each folder whether you trust it. A session has no terminal to be asked in: for
skills that the person or their team wrote it adds `--trust-plugin`, else the person starts the line. `--no-publish`
keeps the report on your machine, and `--ablation none` leaves out a round without the plugin, which says nothing of your
edit. A new skill has no old text: steps 1 to 3 are enough. Delete `<work>` once the result is
written down: it is a copy of all that stood there, a `.env` too.

## Pattern 6: Parameterized Skill (Claude Code)

**Use when:** Same skill logic, different inputs each time.

Key techniques:
- `$ARGUMENTS` for the full argument string
- `$0`, `$1`, `$2` for positional access
- `argument-hint` in frontmatter for discoverability
- Graceful fallback when arguments are missing

## Pattern 7: Dynamic Context Skill (Claude Code)

**Use when:** Skill needs live data (git state, API status, env info) to work effectively.

Key techniques:
- `!`command`` preprocessor injects shell output before Claude sees the prompt
- Commands run once at skill invocation, not repeatedly
- Combine with `context: fork` for isolated research with fresh data

Example:
```yaml
---
name: pr-summary
context: fork
agent: Explore
---
## PR Context
- Diff: !`git diff main...HEAD --stat`
- Recent commits: !`git log main..HEAD --oneline`

Summarize what this PR changes and why.
```

## Pattern 8: Skill That Depends on an Integration

**Use when:** the skill cannot run without an external system: a connector, a command-line tool that
calls a service, a credential. A skill that only prefers an integration, and falls back to a file or
a paste without it, needs none of this: declaring that input optional (Pattern 1) is enough.

Key techniques:
- **Ship a diagnostic script with a setup reference.** The diagnostic covers everything the skill
  needs before it can run: the host lists the integration under the name the skill uses, its program
  is found, its address and credential are set, and each service answers an authenticated who-am-I
  call. What a later step needs (a sibling skill, an upload tool) it reports as information and does
  not block on.
- **Give each line a status and each failure its fix.** Every line carries one status (OK, INFO,
  ERROR or NOT MEASURED), and an ERROR names, by number, the setup step that fixes it. The exit
  follows the contract under Bundled Scripts below: 0 when the skill can run, 1 when something needs
  setting up, 2 when it could not check (network, VPN, TLS). Any NOT MEASURED line makes it 2, so an
  offline run, which skips the authenticated calls, never reads as ready.
- **Make the diagnostic testable.** An offline mode and a config-path option let a test plant a broken
  config and see the ERROR line. A config it cannot read is reported as such, never treated as empty.
- **Run it when the integration fails:** when its tool is missing or the skill's first real call to
  it fails, and when the person asks for it by an argument of its own. Stop until every required
  service answers. Running it on every invocation would add its calls to runs that work without it.
- **Key a troubleshooting table to the diagnostic's literal messages.** The setup reference has one
  row for each literal message, from the diagnostic and from the host, with its cause and the setup
  step that fixes it; the cases where the two disagree get rows too. A test can then prove that every
  message the diagnostic prints has a row; the host's rows are kept by hand.
- **Say which observation wins when the diagnostic disagrees with the real path.** The diagnostic
  takes its own way to each service (the certificate store of its own Python, its own network path),
  so it can fail while the integration works, or pass while the integration fails to start. Report a
  failure on that way as NOT MEASURED, name what wins (the host's live status for the integration),
  and say how to check the real path directly. Otherwise a user reconfigures a working setup.
- **Show one command line, for the person's platform.** When the person must run a command, take the
  line for their OS and shell, as the environment reports them, from the setup reference; fill in the
  known values and show only that line. Never fill a secret into it.
- Credentials: see Bundled Scripts below; the diagnostic reads them and prints them nowhere. A script
  shipped in this kit imports no network module (the kit's test
  `test_no_shipped_script_imports_a_network_module`), so in a kit skill the agent makes the who-am-I
  call with the integration's own tool and the script checks only local facts; the skill reports
  ready only when the script exits 0 and each required call succeeded, and reports a call the agent
  could not make as NOT MEASURED. The test matches import names against a fixed list, so a script
  that started a network client as a subprocess, called `asyncio.open_connection` or imported a
  module by name at run time would pass it and still reach the network: that is no way around the
  rule, and it needs the same recorded decision as an import.

## Pattern 9: Outward Actions

**Use when:** the skill writes outside the repository: it posts comments, files tickets or pushes
records into a shared tool.

Key techniques:
- **Write nothing before an explicit yes.** Show the person each item and where it goes; an item
  changed after the yes needs a new one.
- **Journal each write as it happens.** Right after each successful call, append a line with the
  target, the item ids and the time; after a failure, append its reason. A rerun skips the writes
  recorded as done and retries the ones recorded as failed. A stop between a call and its line leaves
  at most one write unrecorded, so before repeating the first write with no line, look for it at the
  target by its identity or a marker it carries. The journal also gives the closing summary its list
  of what landed where. Without a journal, a rerun after a crash posts everything again.
- **Write one item first and check it where it landed.** A bulk push can restructure a shared system,
  and a comment can render differently from its draft, so repeat for the batch only after the first
  write looks right in place. Where the target takes the whole batch in one atomic call, keep it
  whole and read it back once it lands.
- **Update a record through its identity.** Look up the existing record's id first, and keep its
  identity key when the record goes out to a file, is edited and comes back in. An import without the
  key creates a duplicate.

## Pattern 10: Snapshot of a Living Standard

**Use when:** the skill's pass conditions come from a written standard that people own and change (a
team's quality standard, an external specification), and the skill ships a shortened copy of it.

Key techniques:
- **Take the pass conditions from the standard itself.** An agent left to judge invents criteria
  nobody approved.
- **Pin the copy to its source:** its location and its version or date, at the top of the copy.
- **A shortened copy keeps the source's exceptions, or links the passage.** Compare the copy with
  the notes taken from the source before it ships: one reference that cut a host rule to its main
  case lost the exception that mattered, with no recorded decision.
- **Re-read the live source on each run, and let it win.** On a divergence, apply the source and tell
  the person the copy is stale, so it gets refreshed. A copy nobody checks enforces a policy that has
  since changed. When the source ships in the same repository as the copy, a test that compares the
  two at build time does this job, and a run need not re-read it.
- **When the source cannot be reached,** go on with the copy and label the verdict as made against
  the copy of that date, never silently.

## Copy-Installable Kit

When the deliverable is a **copy-installable kit** (a whole loop another workspace installs, not one
skill), four conventions make it safe and maintainable:

1. Inside the kit, skills live under `skills/<name>/` — **never** a nested `.claude/skills/`, or the
   host repo's Claude discovers duplicate skill names and one silently shadows the other.
2. Ship the scaffold as a **mirrored tree** (`scaffold/.ai/…`) copy-able in one step. Root-anchored
   `.gitignore` patterns with an internal slash (`.ai/tmp/`) don't match nested copies, so it commits
   cleanly; give the scaffold's own ignore file the self-ignoring `*` + `!.gitignore` idiom.
3. Keep ported scripts **byte-verbatim except deltas**, each commented `kit delta` AND listed in a
   README "Deltas from upstream" table — that table doubles as the future manual-sync merge guide.
4. Open the README install checklist with a **name-collision check** against the target repo's
   existing skills.

Verify the empty-state tooling passes on the scaffold (a fake-repo install exercise) before
shipping, and remember the fleet audit does not reach the kit path — see the `skill-reviewer` note
on out-of-tree skills.

## Bundled Scripts and Agent Definitions

- **A script that checks something exits 0 when clean, 1 on a finding and 2 when it could not
  measure, and 2 takes precedence over 1.** The skill presents 2 as not measured, never as a pass: a
  check that could not see its subject has not passed (Pattern 8 applies this to a diagnostic). Its
  tests plant an input for each exit, 1 and 2 included.
- **Print a comparison as a command instead of describing it.** "When neither line is the folder
  `scope.md` names" is a step nobody can test; `[ . -ef '<folder>' ]` is the rule and its test subject
  in one, and a mutant of it shows that the test can fail.
- **Import only from the standard library, and name the oldest Python the script supports** in its
  docstring and once in SKILL.md, beside the first line that runs it: the oldest you ran its tests
  under, since a scan of the features it uses gives only a lower bound. A script that needs a package
  fails on the first machine without it, and a stated floor lets the person check before the run.
- **A script whose exit 1 means a finding stops an older Python itself, with exit 2, at the top of the
  file.** Otherwise newer syntax fails at import, outside any catch-all, and that exit 1 reads as
  problems found: a Mac's `python3` can be the Command Line Tools' 3.9.6, and uv can pick it (the
  launcher bullet below). The stop runs only where the whole file still compiles: `X = int | str`
  does on 3.9, a `match` statement does not, and no check in a file that opens with
  `from __future__ import annotations` can stop 3.6. Ruff calls the stop outdated (UP036): add the
  `noqa` with its reason. A printed line that asks uv for the version (`--python "~=3.11"`) also
  closes the hole, for whoever uses that line.
- **Put a script you load with `importlib` into `sys.modules` before `exec_module`,** as its tests may
  have to: with `from __future__ import annotations` in it, a dataclass otherwise fails with
  `'NoneType' object has no attribute '__dict__'` (seen on Python 3.9 and 3.11 to 3.13).
- **Send every end of a script whose exit code or report is read through one guarded function:** a
  crash, a closed pipe, a bad flag, `--help`, a signal. Python exits 1 on a crash and 120 on a closed
  pipe, and exit 1 often means a finding. Flush standard output inside that function, leave with
  `os._exit` after a failed write (a catch-all around the run did not help), and test with a pipe
  whose reader is gone, on a short output and a long one (`sys.exit` in a catch-all still gives 120
  on a short one). Test the exits from the parser's own list (an unknown flag, a missing value,
  `--help`, a bad value): on one script three review rounds each found one more.
- **A free-text line added to a file that a script parses opens with fixed words and holds its ids
  after them.** An id at the start that opens a code fence or an HTML comment changes how the rest of
  the file is read: one scorer ended at exit 2 on such a line, and with the words `Same gap as ` first,
  200 synthetic cases (10 shapes of id, 5 states, 4 endings) left its output and exit code as they
  were. One anchored `grep -c` then counts these lines too. Keep a blank line between the line and any
  table, and fire the parser at ids that open a fence, a comment, a list and a heading.
- **Run a script by its path.** Measured 2026-12-02 (Python 3.11.15 and 3.12.13, uv 0.10.12, Windows)
  with a `json.py` planted in the current folder: a script run by its path had its own folder on the
  import path, not the current folder, and the planted module was not imported. Under `python -c`
  and `python -m` the current folder was on the path and the planted module was imported, and so it
  was when `PYTHONPATH` named the folder.
- **Isolated mode (`-I`) closes most of the rest of Python's import path, at a cost.** It ignores
  `PYTHONPATH`, the other `PYTHON*` variables and the user site: the planted module stayed out of
  every `-I` run (scripts under plain `python` and under `uv run --no-project`, and `-c`). Its costs:
  the script's own folder leaves the path, so a sibling import fails with `ModuleNotFoundError` until
  the script adds the folder first (`sys.path.insert(0, str(Path(__file__).resolve().parent))`);
  `PYTHONDONTWRITEBYTECODE` is ignored, so `-B`, or the script setting
  `sys.dont_write_bytecode = True` before its sibling import, keeps bytecode out (with neither, a run
  wrote the sibling's `.pyc` into `__pycache__` beside the script); and `-m` no longer finds a module in the
  current folder (exit 1). This kit's printed script form leaves `-I` out for the sibling-import
  cost and takes `-E`, which ignores the `PYTHON*` variables and keeps the script's own folder on
  the path; a kit script keeps to that form, unless it reads text you do not trust, or runs in an
  environment you do not trust. Such a script, inside the kit (the Prior Art pack's take `-B -E -I -S`) or outside it, adds
  `-I -S`, and the folder insert when it imports a sibling: `-I` still runs the
  `.pth` files of an activated environment, and only `-S` stops them (a planted one ran under
  `-I -B` and not under `-I -S -B`, 2026-12-21, and again on Python 3.13, 2026-12-25). `-S` also
  takes installed packages away, which a standard-library script does not miss.
- **`-I` does not reach a launcher such as uv, which reads the working folder first.** Measured
  2026-12-02 (uv 0.10.12, Windows), from a folder: `uv run --no-project` ran a `.venv` there or in a
  parent folder when no environment was active, followed a `.python-version` there or in a parent
  naming an interpreter in the folder even with one active, and applied settings from a `uv.toml` or
  a `[tool.uv]` table there or in a parent. `--no-config` stopped the pin and the settings, not the
  `.venv`. `uv run --no-project` also takes the interpreter from `VIRTUAL_ENV`, `CONDA_PREFIX` and
  `UV_PYTHON` (again 2026-12-25, uv 0.13.13), and with
  no Python of uv's own the first `python3` on the path, so `env -i PATH="$PATH"` shields nothing where
  an activated environment stands first there (25 of 25 printed lines ran its `.pth`). `uv tool run`
  reads none of the folder's four: measured 2026-12-17 (uv 0.5.26 to 0.13.13, macOS),
  each planted in front of an empty uv cache, `uv tool run --python "~=3.11" python` ran a Python
  of uv's own or of the system and kept the person's user-level uv settings, such as an index or a
  mirror. So a kit script, but for that exception, keeps the printed script form, `uv tool run --python "~=3.11" python -B -E "<script path>"`,
  which the kit's printed-commands test holds to, and the same form serves outside the kit, from a
  folder you do not trust or one inside it. It needs uv 0.5.26 or newer.
  `uv tool run` followed none of those three variables either (2026-12-25, uv 0.13.13). Yet no form keeps every
  `.pth` out: uv starts an interpreter it has not met before once itself, with `-I -B`, whatever flags
  the line carries, and where it has no Python of its own `uv tool run` does that to an activated
  environment on the path (2026-12-25).
  To test a printed line, plant a `.pth` in an activated venv and in a conda environment, unset
  `VIRTUAL_ENV` and `CONDA_PREFIX` one at a time, give each plant a control with the option removed,
  and run it all once more where uv has no Python of its own. Run it from a copy of the skill outside
  any repository, because inside a checkout uv can find that checkout's `.python-version` or `.venv`:
  five forms of one line each looked safe until the next reader planted another case.
- **Design the script so a secret never passes through its arguments or its output.** It reads the
  secret from where the person entered it, a prompt that does not echo or their entry in a credential
  store (the credential rule in the AGENTS.md template), and prints no line that carries it, the
  diagnostic's included. **Another tool's stored login, such as the one git keeps for a host, is read
  only when the person named that entry**: for this task, in the project's rules, or when they set the
  script up. Calling the tool, which signs in by itself, reads no store. A script that needs an entry
  asks for its name at set-up, says at each run which one it reads, and stops with what the person can
  do when none is named. That it prints nothing is no permission: in two of three trial sessions with
  no sign-in, the session wrote a program of its own that takes the token git had stored. A secret the
  script finds in the data it reads is reported by where it is, never quoted. A variable set on the
  typed command line does not get around the rule: the shell's history keeps that line, variable and
  all.
- **A rule that hides or protects a file compares the file's identity, links followed, never its path,
  its folder or a scope's name:** `os.path.samefile` on the file whose bytes are read and each protected
  one. A privacy rule tied to the scope's name, then to the folder, was got round by three common
  layouts: a repository rooted at the home folder, a package folder of a dotfiles tool, one linked
  file. In the same test put a file beside it that must still print, so that a rule that hides
  everything fails too. Equal device and inode numbers are no proof on every file system (Python 3.11
  on ReFS), so never leave a file unread because its pair was seen.
- **A test script that needs a provider's key reads it by itself, from where the person entered it, and
  stops at a live one,** which it knows by the prefix or the account that the provider gives it: a test
  run can charge a card, send a message or delete a record. The line it stops with names the variable and
  no part of the value.
- **A script that copies or reads the files of a list resolves each path, source and destination, and
  checks that it stays inside its folder, at the call that opens it.** Every program that reads the
  list does so itself: `realpath` in one does not cover its sibling. A copy that keeps links (`cp -P`,
  `find -type l`) carried a credential file and a linked skill's `.env`; `join(<to>, path)` opened the
  source for writing and emptied it, because a line break in a name had made the second path absolute.
  Give pattern files that must agree the same flags (a case-insensitive grep beside a case-sensitive
  one let an upper-case host file through), and read git's names with `-z`: without it `git ls-files`
  quotes a non-ASCII name, which `-c core.quotePath=false` stops, and one with a quote or a line break.
- **Give an agent definition the shortest tool list its job needs** (verified 2026-12-02 against
  code.claude.com/docs/en/sub-agents — re-fetch before editing). In an agent definition that goes
  with a skill (`.claude/agents/` for a project skill, `~/.claude/agents/` for a personal one; the
  plugin's `agents/` folder for a plugin skill, where `hooks` and `permissionMode` are ignored, so
  only `tools` and `disallowedTools` limit what it can call), `tools` is an allowlist, but a listed
  shell can still change files, and the `memory` field adds Read, Write and Edit even when `tools`
  leaves them out (`disallowedTools` removes them). A read-only role is enforced only when the agent
  ends up with no write tool, no shell and no `Agent` tool (by default a sub-agent can start its own,
  up to three layers deep); otherwise it is an instruction, and the definition says so.

## Anti-Patterns to Avoid

1. **Duplicate conventions** — Don't repeat AGENTS.md content in skills.
2. **Both invocation flags set** — Never set `disable-model-invocation: true` AND `user-invocable: false` on the same skill; this makes it unreachable by anyone.
3. **Unnecessary explicit defaults** — Only set `disable-model-invocation` or `user-invocable` when deviating from defaults. General-purpose skills work fine with defaults.
4. **Monolithic SKILL.md** — Keep it at 500 lines or fewer by `wc -l` (spec: <5000 tokens); use references/.
5. **IDE-specific references** — Use environment-agnostic alternatives.
6. **No examples** — Always include good/bad calibration examples.
7. **Vague descriptions** — Must include WHAT + WHEN + keywords (spec) and trigger phrases or the agent's moment (project).
8. **`context: fork` with guidelines-only** — Forked skills need explicit tasks, not just reference content.
9. **Consecutive hyphens in name** — Spec forbids `--` in skill names; use single hyphens.
10. **Ignoring scope precedence** — enterprise > personal > project; same-name skills at higher scopes shadow lower ones.
11. **A cross-cutting pattern, or a ruling on a shared rule, written without opening the sibling skills** — it can teach the opposite of what they do; SKILL.md's composability checklist item says how to check.

## Lessons from the kit's own skills

- **Keep `${CLAUDE_PLUGIN_ROOT}` as the exact token in skill text,** never a parameter-expansion
  variant, and when one snippet sets a variable that a later one reads, tell the agent to repeat the
  assignment, joined to the command with `&&`, in each call: shell state does not carry between calls.
- **A field whose value has to be found, not known, says how to find it** as a command that has been
  run: a "not to be confused with" column described only by what it holds found 1 of 4 senses of a
  term, and one sentence naming the search found 4 of 4. Probe the command on a scratch repository
  against every form it must match before it ships.
- **In a report template, a line that belongs to a table stands above it, with a blank line between.**
  Written directly under the table it renders as one more row: one such line became a row of six empty
  cells, after the verdicts it was meant to precede, while the source looked right, and no gate reads
  the rendered form. Above the table it was a paragraph in 5 of 5 fills. Render a changed template once
  with sample values, the old form as the control, before it is approved.
- **When a mode of a skill skips a phase, list that phase's jobs and name who does each one in that
  mode.** A rescan that dropped the pilot also lost the areas of new files and the only control on
  its readers. Check that each role's brief carries that mode's inputs, that every pointer's target
  exists, that a fallback command prints what the primary one prints, and that a rule moved to
  another artifact can still be computed from what that one holds. When a reference gives a duty to
  an actor that does not load it, write the duty into that actor's brief.
