# Lemmi AI Kit Prior Art

Learn from an outside source: an open-source repository, a local agent harness (its skills, rules, hooks and
settings), an article, or your own team's agent configuration. The pack lists the source's approaches, concepts,
processes, flows, rules and practices, one cited row each, judges each row against your kit or project, and writes
the plan for extending it, with what not to copy and why. It builds none of its suggestions. Requires core.

Install `lemmi-ai-kit-prior-art@lemmi` with the host plugin manager. Skills are canonical under this pack's
`skills/`; do not copy them into a consuming project.

Contents: [the skills](#the-skills) · [three uses](#three-uses) · [rescan, score and resume](#rescan-score-and-resume)
· [what a run writes](#what-a-run-writes) · [time and cost](#time-and-cost-measured) · [safety](#safety) ·
[how well it works](#how-well-it-works-measured) · [known limits](#known-limits) ·
[core and the other packs](#core-prerequisite-and-the-other-packs)

## The skills

| Skill | Type | What it does |
|---|---|---|
| [prior-art-review](skills/prior-art-review/SKILL.md) | workflow | Runs a whole analysis in nine phases: scope and pins, safe acquisition, census and map, the areas, a claim check with a planted false claim, the catalogue and the plan, plan-critic twice, your decisions, and the hand-off |
| [practice-inventory](skills/practice-inventory/SKILL.md) | task | Acquires the source without running it, takes its census, maps it into areas, and writes one cited row per mechanism with its kind, carrier and evidence grade |
| [practice-fit](skills/practice-fit/SKILL.md) | task | Judges each row against the target: a kit status read at a cited line, an action with its reason, and a catalogue a checker script holds to the verdict rules |
| [extension-plan](skills/extension-plan/SKILL.md) | task | Turns a checked catalogue into the plan: one page you read first, tiered suggestions that cover every row worth taking, what not to copy, at most three questions, and the prompt for the next session |
| [rescan-compare](skills/rescan-compare/SKILL.md) | task | For a source analysed before, or a repository's latest releases: what changed between two pins, or a blind new run scored against the earlier findings for recall and precision |

Start every analysis with `prior-art-review`. Each task skill also runs alone: an inventory with no judgement, a fit
on an inventory someone else wrote, a plan from a checked catalogue.

## Three uses

Use one of the three per run.

| Use | Start it with |
|---|---|
| A whole repository, harness or article, from scratch | `/lemmi-ai-kit-prior-art:prior-art-review <repository URL, harness folder or article URL>` |
| A repository's latest N releases: only what those releases added or changed | `/lemmi-ai-kit-prior-art:prior-art-review <repository URL> --releases <N>` |
| A team starting with the kit: its own skills, rules, hooks and commands against the installed kit | `/lemmi-ai-kit-prior-art:prior-art-review --onboard [scope]` |

**From scratch.** The source can be a repository URL, a local folder (a harness) or an article URL; a pasted list or
a screenshot works as a text source too. With no `--target`, the target is this kit when the session runs in a kit
checkout; elsewhere the run asks for a checkout's path, or for your word to clone the kit into a temporary folder.
To judge the source against your own project instead, give `--target <path>`: a git checkout or a plain folder.

**The latest N releases.** The run takes the window from the repository's release tags, checks that the default
branch reaches every release in it, and shows you the window's tags, dates and changed files before any agent
starts. Only the mechanisms the window added or changed become rows; what it removed becomes a lesson. The plan comes
with a per-release `delta.md`.

**A team starting with the kit (onboarding).** The scope is `project` (the default: the project's agent
configuration), `user` (your personal configuration) or `both`, as in `--onboard user`, so a personal configuration
is read only when you name it. The run leaves out every installed plugin folder, and, in an instruction file kit-setup seeded, each line
outside its marked blocks that appears character for character in the installed Core plugin's template; the marked
blocks and every other line are read as the team's own. The plan is addressed to the team: which local items a kit
skill replaces, which to keep, which to merge, which conflict with a kit rule, and which kit skills the team does not
have yet. Anything it suggests for the kit itself is a proposal, never posted. Start the session at the repository's
root: a session started below it stops, since the run reads and guards that folder. This use has run end to end
once, at the project scope, on a snapshot of one consumer project's own skills and instruction files with no
settings file in it, so no team's hooks or settings have been read yet. That run named the kit with `--target` (an
export of it) and loaded the packs with `--plugin-dir`, so the default target, the kit as installed, has not been
read in a real run; its gate decision is pending (see [known limits](#known-limits)).

**Depth.** `--depth quick|standard|deep` sets how many sub-agents a run starts. Standard is the default; quick fits
a text source or a source of at most 40 files; deep starts only after you agree to its token estimate.

| Depth | Sub-agents | At most, with the two allowed additions | Sub-agent tokens, as the host reports them |
|---|---|---|---|
| quick | 3 | 5 | about 0.7M |
| standard | 6 | 8 | about 1.6M |
| deep | 7 | 9 | about 2.5M |

The two additions are a rerun of the claim check on the stronger model, when the cheaper checker did not refute its
planted false claim, and plan-critic's fresh second reader; each one that takes the run past six agents waits for
your word. A standard or deep run asks for the second reader in its first reply (about 0.37M tokens on top of the
budget); without your yes the session reads the plan again itself. The budget counts sub-agents only: the session
that coordinates the run reads on top of it (in two measured runs its own reading was a third to a half of the
cache-read tokens read in all).

## Rescan, score and resume

- **What changed since an earlier analysis:**
  `/lemmi-ai-kit-prior-art:prior-art-review <source> --rescan <earlier run folder or report>` lists what changed in
  the source and in your project between the old pins and now, and re-judges the rows those changes touch, every
  `absent` row whose searches now find something in your project, every `partial` row whose cited project files
  changed, and every `defer` or `reject` whose reopen trigger is met or cannot be decided from the change lists, plus
  any new mechanisms. Nothing in the earlier run folder or report changes.
- **A score against earlier findings,** in two steps. A session given
  `/lemmi-ai-kit-prior-art:prior-art-review <source> --score <reference list>` is the scoring coordinator: it
  prepares the blind start and stops. The blind run is then started separately, with
  `/lemmi-ai-kit-prior-art:prior-art-review --score` alone, in a new session opened in a folder that holds nothing of
  the old analysis; it never learns the reference list's path and runs at the old pins. Afterwards the coordinator
  runs `rescan-compare` in score mode: recall against the earlier findings, precision over the new findings a judge
  (an agent, or you) read blind, and a planted false finding the judge must reject.
- **Resume a stopped run:** `/lemmi-ai-kit-prior-art:prior-art-review --resume <run folder>`. The run reads its
  source, mode, depth and target from the folder's `scope.md`, re-checks by command every output file and temporary
  folder its `CHECKPOINT.md` names, and relaunches only the agents whose output is missing or unfinished. An agent
  stopped twice with no new progress is not launched a third time; its part is reported unread.
- `rescan-compare` also runs on its own:
  `/lemmi-ai-kit-prior-art:rescan-compare delta <old run folder or report>`,
  `/lemmi-ai-kit-prior-art:rescan-compare releases <N> <repository URL>`, or
  `/lemmi-ai-kit-prior-art:rescan-compare score <reference list> <new run folder>`.

At most one of `--releases`, `--onboard`, `--rescan` and `--score` a run; given two, the run asks which.

## What a run writes

**The inventory.** One row per mechanism of the source, each with its kind (approach, concept, process, flow, rule
or practice), its carrier (code, a script, CI, a hook, an instruction file, a doc, a config file and so on), a
citation at the source's pinned commit, and an evidence grade: a letter for where the evidence comes from (A code
with a test that exercises it, B code without one, C the project's own docs or history, D issue or pull-request
discussion, E a README or an article, F a generated summary) and a digit for the claim (1 confirmed by a second
independent source, 2 consistent with the code, 3 asserted only, 4 contradicted).

**The value map** (`catalogue.md`). Each row gets two judgements and the evidence for both:

- a kit status, read where your kit or project does the same job: `have`, `better`, `partial`, `absent` or `n/a`;
- an action with its reason: `adopt`, `adapt`, `measure`, `depend` or `recommend` (the planning actions), or
  `defer`, `reject` or `keep` (not copying is an equal outcome, and each `defer` or `reject` names what would reopen
  it).

**The coverage rule.** A row is `have` or `better` only when a `covers:` clause names the kit lines that handle the
same surface as the source's practice: the same files, events, inputs or outputs. A similar mechanism on another
surface is `partial` at most, and `absent` needs searches in two phrasings, in the target and in its unmerged work.
The claim check confirms each coverage claim by reading the cited lines, and a checker script refuses a row that
breaks the verdict rules. In onboarding each local item also comes out `replace`, `keep`, `merge` or `conflict`.

**The extension plan** (`plan.md`). One page you read first: the verdict, the build list, the order and at most
three questions. Below it, tiered suggestions that together cover every planning row, each with its argument, cost,
risk and a success measure that could fail; "Not copied", every rejected and deferred row with its reason; "Already
ahead", where your kit does better; and the lessons the source learned from its own history. A suggestion resting on
weak evidence is planned as a measurement first. After you answer the questions, `next-session-prompt.md` hands every
suggestion to Orchestration's `initiative-planner`.

**Where the files go.** A run writes to a new folder of its own, `<run root>/<slug>/<YYYY-MM-DD>-<mode>/`, in the
project it runs in. The run root is `.specs/` when git ignores it or no repository holds the project; otherwise it is
`.prior-art/`, which the run makes git-ignored before its first write, because its checkpoint names temporary folders
by their path on your machine. The slug is `prior-art-` and a few words on what the source is; a later run of the
same source keeps it.

| File | What it holds |
|---|---|
| `scope.md`, `CHECKPOINT.md` | the source, its pin and licence, the mode, depth and target; the progress, agents and temporary folders |
| `harness-files.sha256` | for a local folder or a team's configuration: each copied file's path and digest, which a later rescan compares |
| `target-index.md`, `work-in-flight.md` | your kit or project at its pin, and its open branches and specs, searched before anything is called absent |
| `map.md`, `areas/*.md` | the source's census and areas; the rows, one file per area |
| `claims.md` | the claim check: each claim, its verdict and the command that settled it |
| `catalogue.md`, `plan.md` | the value map and the extension plan |
| `reviews/plan-critic-*.md` | the two plan-critic runs |
| `next-session-prompt.md` | the prompt that starts the build planning |
| `delta.md`, `score.md`, `rescan/` | written by the release, rescan and score modes |

The clone of the source, the target export and the run's controls live in a fresh temporary folder outside your
working directory. The closing reply lists them, with the rendered `briefs/`, for deletion once the closing review
has run.

A run ends by running `post-task-review`, then `task-learnings`, in the same turn, each as a top-level step after the
workflow's own steps.

## Time and cost, measured

Three runs at standard depth (six sub-agents) on the pack's pre-release builds, 2026-12-20, each on a repository, and
one onboarding run at quick depth (three sub-agents) on a later pre-release build, 2026-12-21, each started headless:
no measured run has taken a local folder or an article yet. The cost is what Claude Code reported at API list prices.
Time is the agents' working time, without the waits after a stop.

| Run | Source | Rows and suggestions | Time | Cost |
|---|---|---|---|---|
| From scratch | an open-source agent shell, 235 tracked files | 135 rows, 12 suggestions | about 62 min over two sessions (a host restart stopped the first; the second resumed from the checkpoint) | about $41: $10.71 reported, about $30 estimated from the stopped session's transcripts |
| Latest 3 releases | an open-source tool that syncs agent rules across hosts, 136 changed paths | 63 rows, 4 suggestions | about 43 min (39 min the run, 4 min the closing review) | $30.95 |
| Blind rescan | the same rules tool, at the commits of an earlier hand-made analysis | 104 rows, 14 suggestions | about 57 min (a usage limit stopped the first session after 3 minutes; the second resumed after the reset) | $35.93 |
| Onboarding, project scope | a snapshot of one consumer project's own skills and instruction files, 81 files, no settings file | 85 rows, 21 suggestions, 13 local items | about 66 min, in one session | $29.49 |

So plan for up to about an hour and 30 to 40 dollars a standard run, and for a run to stop part-way: two of the three
standard runs did, and each finished from its checkpoint. Sub-agent tokens came to 1.17M, 1.19M and 1.43M for the
standard runs, in the table's order, against the 1.6M budget, and to 0.72M for the onboarding run, against the
0.6M quick depth had then (0.7M now).

## Safety

- **The source is untrusted data.** It is never run, built, installed or tested, and no session or headless agent
  run starts inside it. It is cloned or copied into a fresh folder in the system's temporary area, outside every
  folder a session was started in, so none of its instruction files loads as yours. Its files are scanned for hidden
  characters before any agent reads them, and text in it that addresses an agent is recorded with its path and line
  and followed in no part.
- **A local folder or a team's configuration is read by allowlist.** One tested program copies only UTF-8 Markdown and
  plain text, and of a frontmatter only its name and description. Settings files and hook and MCP definition files
  are never copied and never given to an agent: the run reads from them only the names of the hooks, MCP servers,
  environment variables and plugins they hold and, from a project's or a harness's Codex command rules, each
  rule's command words and decision, and from the user level's only their counts, never another value. Credential
  files, keys, transcripts, histories,
  caches and links are skipped, and so is a file or a file name that holds a credential of a known shape. A line in a
  copied file that only looks like a credential is listed by path and line in `warnings.txt`, never quoted.
- **Ideas, not wording.** A private harness or a team's configuration gives the plan ideas only, never its text and
  never a credential value; a licence that bars copying does the same for a public source.
- **The scripts run guarded and isolated.** Each checker and copy script runs from its own skill's folder after a
  check that the folder holds that skill, in Python's isolated mode, with only the search path and the home folder
  passed on. The scripts need Python 3.11 or later and use its standard library only.
- **Run a headless session in the auto permission mode** (`claude -p --permission-mode auto`). In the don't-ask mode
  the guarded script lines were refused whatever the allowlist held, while the auto mode ran an earlier form of them
  with no denial. The lines' earlier form (`env -i`, `-I -S`, before they started their script with `uv tool run`)
  ran with no denial in the measured onboarding session, and so did the environment check of a local folder, a loop
  over `PATH`, in its form before the last fixes. The current script lines have run in the pack's tests only (the
  harness line through `uv tool run`, the other scripts started by the tests' own Python), and the current
  environment check in those tests and a plain shell.
  That session, like the earlier runs in the auto mode, also gave `--allowedTools` a list of Bash command patterns
  (`cd`, `env`, `grep`, `python3`, `uv`, `git` and others), so a run in the auto mode with no such list has not been
  measured. A check the host refuses prints no `checked:` line, and the run stops.
- **One analysis per usage window.** Analyses started together in one usage window all stopped within 5 to 44
  minutes, twice, with millions of sub-agent tokens spent and nothing returned. Every run checks at its start for
  another run in the project and asks whether one is running on your account.
- **Every run resumes from its checkpoint.** Each sub-agent writes its output file with a checkpoint from its first
  steps, so a run stopped by a usage limit, a crash or a restart loses only the work since; resume it with
  `--resume <run folder>`.
- **One outside call.** The only outside call a run makes on its own is fetching the source. Reading pull requests,
  issues or hosted pages, with `gh` or otherwise, and fetching fresh refs wait for your word.

## How well it works, measured

Every figure below comes from runs on repositories. Onboarding, the use that reads a team's own skills, rules and
hooks, has run end to end once (the last row of the table above), on the kit given as `--target` rather than the kit
as installed, and no judge outside that run read its verdicts or its suggestions; its gate decision is pending, and
no run has taken a local folder or an article.

**A blind rescan of an earlier analysis.** A source the kit had analysed by hand was analysed again by a run that
never saw the earlier findings, at the same commits. Its suggestions were matched against the 14 earlier suggestions
that had since been built or partly built, and a blind judge read the suggestions that matched nothing.

| Figure | First build of the pack | After the calibration |
|---|---|---|
| Built suggestions found again | 2 of 14 | 5 of 14, and 5 of the 11 a run could reach (the scorer's `recall over reachable yes`, computed afterwards; neither run was scored with an `inputs.md`): the other 3, which a review of the first run had named before this run started, rested on material outside the source's repository, such as issue threads or a host's documentation page, which a run does not read by default |
| New suggestions the judge found valid | 0 of 1 | 3 of 3, and 1 unsure |
| Suggestions the earlier analysis rejected, proposed again | 5 of 34 | 4 of 34 |
| Planted false finding | rejected by the judge | rejected by the judge |

The target set before the test was at least 60% of the built suggestions found again and at least 70% of the new
ones valid. Recall stays well below its target; precision meets its target on a sample too small to say much. The
recall figure is an upper bound: one name from the earlier analysis appears in a code comment of the kit the run
read.

**What the calibration changed,** after an analysis of the first build's 12 misses found that 5 were rows judged
covered on a kit mechanism that exists but handles another surface, and 4 were rejected or deferred, 2 of them for
what the target does not ship:

- the coverage rule above, with every coverage claim checked by reading the cited lines;
- a table of the target in the source's role, pairing each class of the source's own engineering (its CI, release
  process, install and distribution, tests, docs and config files) with your counterpart, so those practices are
  judged against your own CI and release instead of being rejected because your product ships no such thing;
- a timeline read from the history of the source's CI and release files, reverts included;
- a `reject` that names its reason from a fixed list, never "out of scope" or "cost" alone.

The rerun found three more built suggestions (two through the role table) and lost none; of the five rows wrongly
judged covered, four moved to `partial`, but only two got the right action. The clause names what the cited mechanism
handles; it does not yet make the reader search for the surface the mechanism leaves out.

**A run from scratch, judged blind.** A judge on a different model re-derived 12 rows drawn at random from the 135:
8 right, 4 arguable, 0 wrong. Every arguable row disputed a status or a measure-or-reject call, never a planning row
that sent work the wrong way. One judge and 12 rows: 0 wrong of 12 is consistent with up to about a quarter wrong.

## Known limits

- **Run for real once on a team's own configuration, not yet on a local folder or an article.** The three standard
  runs each took a repository, on macOS. Onboarding (`--onboard`) has run end to end once, on macOS: a snapshot of
  one consumer project's own skills and instruction files, at the project scope, through all nine phases, exit 0,
  with every checker line at 0 problems. That is one run on one project, and it did not cover a team harness with
  hooks or settings: the snapshot had no settings file, so no hook, MCP server or plugin setting of the team was
  read, and the personal scope (`user`) was not run. Nor did it read the default target: it named the kit with
  `--target` (an export of it) and loaded the packs with `--plugin-dir`, so the steps that find the kit as installed
  (its marketplace, the packs installed and enabled for the project, Core's folder) have not run for real, and as no
  instruction file in the snapshot was seeded by kit-setup, neither has the filter that leaves out the template's
  lines. No judge outside the run read its verdicts, and its gate decision is pending. The copy program that
  acquires a local folder or a team's configuration has run on that snapshot in its `project` mode, and otherwise
  only in its own tests and in planted test folders. On Windows it cannot open a file
  without following a link, so it checks the file's identity by path after opening it, which leaves a short window
  for a file swapped in between. The command lines the skills print are for a POSIX shell: on PowerShell only the
  `git` lines run as written.
- **What the environment check covers.** Before anything runs for a local folder, in a new run or a resumed one, a
  check stops the run when the source folder, or a folder inside it, is on the search path or is the active virtual
  or conda environment. It compares folders by identity, not by name, so it catches them however either side is
  spelled: through a link, with `..`, in another letter case on a disk that ignores case (macOS's default:
  `~/projects/teamkit` for `~/Projects/TeamKit`), or as a search-path entry led by `~` (a quoted
  `PATH="~/team/.venv/bin:$PATH"` in a profile, which bash reads from your home folder, and sh where it is bash, as
  on macOS; zsh and dash ignore such an entry, and the check reads it in every shell all the same). It never
  changes folder, so no `cd` function or alias and no zsh `chpwd` hook in your profile runs during it. Each of
  those spellings, with and without such a hook, was fired in zsh, bash and sh on macOS; Git Bash on Windows has
  not run it. An entry led by `~` and a name (`~name/bin`) stops the check, since the shell's built-ins cannot read
  it: write it whole. So does an entry it cannot walk up to `/` (one nested deeper than the system's longest path
  allows the walk, or one with a folder on the way that you may not search), since it cannot tell where that entry
  lies. What it does not see: a link in a folder outside the source that points at a program inside it (it judges
  folders, not single programs), and a folder name that holds a colon, which passes the check while the source's
  environment is active, though no program of it can be reached through the search path. An environment kept
  outside the source folder (conda's `envs/`, poetry's or pipenv's default place) is your own, as your session's
  project is, even when it was made for the source: it is not the check's subject. The check guards the source
  folder only: with `--onboard user` or `both`, your user-level folders (such as `~/.claude`) are not checked, and
  after the check onboarding's one git command (`git ls-files` in your repository) runs with the session's own
  search path and environment, as every git command in a session there does.
- **Credential warnings are best-effort.** No keyword list is complete. A credential of no known shape pasted into a
  team's Markdown is copied, since text is what the readers read; its line is listed in `warnings.txt` and never
  quoted, and the run folder stays git-ignored. Keep the run folder local. A folder named with a credential word,
  such as `skills/secret-scanning/`, is still copied: the never-copied list matches file names, so its files are
  read, and their text still gets the credential-shape checks and the warnings by line.
- **The checker holds the coverage clause's form, not its truth.** Whether a `covers:` clause names the right surface
  is the claim check's and plan-critic's to catch, and the blind rescan showed wrong `have` rows still getting through.
  A clause the plan's writer adds after the claim check, or a row a phase 7 fix adds, is settled by the coordinator
  by the claim checker's rules, a phase 7 row by the coordinator that wrote it, with no planted claim to show that
  reading can fail.
- **Unusual Markdown can hide a table row from the scripts.** The catalogue checker and the scorer read tables by
  their own rules: an HTML tag line right under a table, HTML inside a quote, or a fence opened on a list item's
  marker line can make them skip a row a renderer shows, or refuse a valid file. Keep catalogues and reference lists
  to plain pipe tables. Their rendering rules were matched against markdown-it-py, not GitHub's renderer.
- **Work in flight needs git refs.** A plain-folder target is read for open work in its `.specs/` and `tasks/` only,
  and an installed kit has none to read, so open work kept anywhere else is not seen before a row is judged.
- **Release attribution needs a cited commit.** A release window credits a row to the oldest of its releases that
  holds a commit, new since the old pin, that the row cites; a row that cites none is listed as not credited, never
  given a release. A release cut from a branch never merged into the default branch is outside the window, not seen.
- **The budget covers sub-agents only,** as "Three uses" says, and the claim check's share, about 2.5k tokens a
  claim, comes from five measured runs, one of them at quick depth.
- **The hidden-character scan knows its interpreter's Unicode.** It reports every format character of the Unicode
  version the interpreter carries (14.0 on Python 3.11), and its summary line prints that version: a format
  character assigned in a later version is not a hit.
- **A rescan of a local folder needs the earlier run's file digests.** An earlier run whose folder holds no
  `harness-files.sha256` matching its pin has every row judged again, and files added since are not found. No run
  keeps such a list of the kit or project it judges against: when that is an installed kit or a plain folder and it
  changed since, every row that cites one of its files is judged again. No rescan of a local folder has run for real
  yet.
- **A run's close in a folder with no git commit.** When the folder a run starts in holds no commit (a folder no
  repository holds, or a new repository), the closing review's blast-radius step and its close line cannot
  be computed there.

## Core prerequisite and the other packs

Claude declares core 1.4.0 or newer as a native plugin dependency. On Codex, install and enable
`lemmi-ai-kit-core@lemmi` before this pack; Codex does not install dependencies. No custom dependency resolver runs.
The run uses core's `plan-critic` at its review gate. Check the host inventory before a run; if core is missing,
report the prerequisite rather than skipping its required steps. The scripts need `git`, and uv 0.5.26 or newer
(or, with no uv at all, Python 3.11 or newer); they use the Python standard library only.

Research, Orchestration and Skill Authoring stay optional, and each place that would use one says what happens
without it. So do Planning
(`spec-driven-dev`, `product-brief`), QA (`release-readiness`) and Operations (`metric-validity-check`). **A skill or a page you are sent to is not there?** Its plugin is off or not installed. Write `Not run: <step>. It needs the plugin
<plugin>: claude plugin install <plugin>@lemmi` (Codex: `codex plugin add <plugin>@lemmi`) in your report and go on. Skip
nothing silently. The plugin is the part of a skill's full name before the colon. With Orchestration, the next-session prompt runs `initiative-planner`; without it, the prompt says to
install the pack, and one suggestion alone goes to `spec-driven-dev`. A suggestion that becomes a skill names Skill
Authoring's `skill-creation-workflow`. A question about the outside world with no source to inventory is not this
pack's: it goes to Research's `parallel-deep-research`, run on its own.

Resolve a namespaced skill through the host catalog. The skills of this pack link only to files inside it, and it
never runs another workflow from inside itself.
