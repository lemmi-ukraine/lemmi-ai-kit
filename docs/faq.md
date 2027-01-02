# FAQ

Short answers. Where an answer needs more than a paragraph it links to the
[adoption guide](adoption-guide.md), which is the long-form version.

Every answer here is either checkable in this repository or marked as unverified.
Where the kit has no answer yet, this page says so rather than inventing one.

---

## What is an "agent skill"?

A markdown document your AI coding agent loads when it becomes relevant. It is not
code, it does not run on its own, and it is not a library your project depends on.
`commit-message`, for example, is a document telling the agent how to read a diff
and write a conventional commit message.

Skills come in three kinds: **user-invocable** ones you type as a slash command,
**auto-loaded** ones the agent pulls in as background knowledge when the topic comes
up, and **internal** ones another skill calls in a pipeline. Only the first kind
appears in your `/` menu, so that menu is always shorter than the catalog. That is
Claude Code; in Codex, ask for the skill you want by its full name, an auto-loaded one
too ([how, and why](../README.md#in-codex-name-the-skill-you-want)).

## How is this different from a folder of prompts I copy into my repo?

Three differences that matter in practice.

**Nothing is copied.** The plugin owns the skills and updates them. A prompt folder
is a fork of someone else's text that you re-merge by hand every time it changes.

**The skills hand off to each other.** A spec gates the code, the post-task review
feeds the learnings store in `.ai/learnings/`, and a consolidator promotes the
durable observations into your `AGENTS.md`, where every later task reads them. A
prompt starts from nothing and ends where it ends.

**Your conventions are not in competition with the kit's.** They attach at a
documented seam in a file you own, and a rule there says which of the kit's it
replaces. That is the reason nobody needs to fork this.

Four more differences:

- **What is read.** A pasted prompt goes into the context whole. A skill is one `SKILL.md`, and the
  detail of most sits in `references/`, read only when a step needs it.
- **How much checking.** Review effort follows risk: the size decides how long the close is, so a small task
  gets the first page's written checks and a reader only where it touches a risk, a script decides whether a stop gets the full review
  or a light close, a code patch of 300 or more changed lines gets two readers who do not see each other's
  findings, and a research run asks before it goes past its cap of agents.
- **Which skills get used.** The kit counts its own use per task in a file on your machine that git ignores.
  It holds no message text. Low use alone is never a reason to retire a skill.
- **What is tested.** CI checks that no pack depends on one it should not, that the skills name no path of
  one person's machine, that the links between these pages resolve, and the skill count in the README. It does
  not check that a skill's advice is right, nor that a drawn flow still matches its skill.

## Does it work with Codex?

Yes. Every pack carries a Codex manifest alongside the Claude Code one and
installs from the same catalog. Research and Python stand alone. The
others require Core in the version that the [README's table](../README.md#what-you-get)
names. Their Claude manifests declare that minimum version. Fresh installs of
Orchestration or Skill Authoring automatically added Core in the 2026-09-14
local check, and one of Prior Art did on 2026-12-27; the others have not been through that check. Upgrade
an existing Claude Core first. Codex users add or refresh Core explicitly.

The five packs that existed then were installed locally from source on Claude Code 2.1.266 and
Codex 0.154.0 on 2026-09-14, with installed bytes matching source. That run
installed from a local checkout. The repository is public and publishes its
releases, and its public-repository marketplace commands, which use the
`owner/repo` shorthand, were verified from clean temporary client configurations
with Claude Code 2.1.278 and Codex 0.155.1 on 2026-09-21, and the packs of that day with Claude
Code 2.1.357 on 2026-12-27 (README, [How far these
have been proven](../README.md#how-far-these-have-been-proven)). The
[install section](adoption-guide.md#3-install) shows the local commands and
distinguishes the two clients' path spellings.

## Does it work with Cursor, Copilot, or some other agent?

The skills do not — they install through the plugin systems of Claude Code and
Codex, and no other host is supported today.

Your project conventions do carry over, though, and that is most of the value.
`kit-setup` writes [`AGENTS.md`](https://agents.md/), a cross-tool convention
stewarded by the Agentic AI Foundation under the Linux Foundation and read by 20+
agents and platforms. Another agent opening your repository will find and follow
that file. It simply will not have the workflow skills that maintain it.

## Do I have to be a Python project?

No. The core pack does not depend on the Python pack, and that is enforced rather
than promised: no core skill references a Python-pack skill, and where a core skill
needs language conventions it refers to them by role — "the installed coding
conventions skill" — never by name. `tests/test_pack_boundaries.py` fails if that
stops being true. The skill about
Python backends laid out by feature, `vertical-slice`, is in the Python pack too.

Install Core on its own and skip the Python pack entirely, or add one of the
optional workflow families you need.

## My language has no pack. Can I still use this?

Yes, and you probably do not want a pack anyway. Install core, then put your Go,
Rust, TypeScript or C# conventions in the `### Project rules` section of your
`AGENTS.md`. Every core skill works
unchanged, and none of them will point you at a Python-pack skill.

A second repository does not mean a pack either. One team's shared rules go in its team
project, and a company's go in a plugin of its own. A pack is for a language's conventions
that are neither. See
[which place fits](adoption-guide.md#2-you-probably-do-not-need-to-author-a-pack) and
[the adoption guide's walkthrough](adoption-guide.md#c-your-language-has-no-pack).

## Do I have to fork it to add my own rules?

No, and this is the design decision the rest follows from. The `AGENTS.md` that
`kit-setup` writes ends with a `### Project rules` section that exists purely for
you, with nothing to register and no schema to satisfy. Where one of your rules
disagrees with the kit's, say in it which kit rule it replaces: a place later in the file
[does not settle that](adoption-guide.md#which-rule-wins-when-two-levels-disagree).
Where the exceptions stand once there are many, and when each can go, is
[a page of its own](../plugins/core/skills/kit-setup/references/project-overrides.md).

The [seam section](adoption-guide.md#5-the-seam--where-your-conventions-attach) of
the adoption guide covers it, including what to do when you already have conventions
written down somewhere else.
Skills of your own have a place too: see [your project's own skills](adoption-guide.md#8-your-projects-own-skills-on-both-hosts).

## Can I change how the kit behaves?

Yes. Type `/lemmi-ai-kit-core:kit-setup settings` and say what you want, for the whole team or only
for yourself. You see every setting, its value, whose it is and what it changes. The team's settings stand in
`.ai/team-kit.toml`, yours in `~/.lemmi-ai-kit.toml`; yours count, unless the team locked that one.

Switching a pack or one skill off, and adding a step of your own, is [another page](changing-steps.md).

## What does it actually put in my repository?

Core's `kit-setup` writes `AGENTS.md`, `CLAUDE.md` and an `.ai/` directory.
Your project owns the first two files, the `.ai/` intake and logs, and four
registers it fills in, `.ai/critical-journeys.md`, `.ai/host-rules.md`,
`.ai/release-steps.md` and `.ai/review-rules.md`. Yours too are
`.ai/.ignore`, which lets an agent's search find the hand-offs and retrospective reports that
git ignores, and `.ai/ruff.toml`, which keeps the Python formatter ruff out of them. Keep keys
and people's data out of both folders:
[what a search finds there](adoption-guide.md#what-an-agents-search-finds-in-the-local-folders)
says why. An older project gets both files when you run setup again, or by hand. The kit
supplies the spec templates, the hand-off template and the stacked-PR workflow note, which
are yours once you edit them, and a self-ignoring `.gitignore` in each of `.ai/tmp/`, `.ai/handoffs/`,
`.ai/retrospectives/`, `.ai/usage/` and `.ai/consolidation-gates/`, so git ignores the scratch files,
hand-offs, retrospective reports, usage ledger and records of approved lesson clean-ups kept there.
Installing a plugin does not touch your source code.

## Will it overwrite my existing `AGENTS.md`?

No. The deterministic helper underneath refuses to overwrite `AGENTS.md` outright
rather than risk a bad merge, and the `kit-setup` skill is instructed to read what
you already have, mine your existing conventions into the generated blocks, show you
a diff, and fold in rather than delete.

**One honest caveat, worth knowing before you rely on it.** The generated blocks are
delimited by HTML-comment markers, but the mechanism that respects them is
*instructions to an agent, not a deterministic transform*. Before a refresh, code checks
that every marker has its pair (`lint blocks`), but no code splices content between
them. In practice that means: keep `AGENTS.md`
in version control, and read the diff `kit-setup` shows you before approving it.
Then a bad refresh is one `git diff` away from being spotted.

## Does installing it add a dependency to my project?

No. There is nothing to `pip install`, no entry in your lockfile, and no change to
how you build, test, or deploy. The Python package in this repository is not an
installer — it is the helper `kit-setup` shells out to for the deterministic part of
scaffolding, and it runs from the plugin's own cache.

## How do I remove the kit from a project?

Uninstall the packs from your client, then decide which of the files the kit wrote you
want to keep. Uninstalling leaves all of those files where they are.

**1. Uninstall the packs.** On Claude Code, list what you have, then run one line for
each pack in the list, Core last because other packs need it:

```sh
claude plugin list
claude plugin uninstall lemmi-ai-kit-orchestration@lemmi
claude plugin uninstall lemmi-ai-kit-core@lemmi
```

Without `--scope`, uninstall looks only at your user scope, where an install without
`--scope` puts a pack, and it takes the pack out of every project; to switch a pack off in
one project only, use the `--scope local` lines below. For a pack the list shows with
another scope, name that scope and run the line inside the project:

```sh
claude plugin uninstall lemmi-ai-kit-core@lemmi --scope project
```

At project scope this also takes the pack out of the `.claude/settings.json` your team
shares, so commit the change. If that file also declares the marketplace, under
`extraKnownMarketplaces`, the uninstall leaves that entry: delete it in the same commit.
To switch the packs off in this project for yourself only, run these lines instead, one
for each pack, Core last:

```sh
claude plugin disable lemmi-ai-kit-orchestration@lemmi --scope local
claude plugin disable lemmi-ai-kit-core@lemmi --scope local
```

Keep `--scope local` on every line, even where Claude Code suggests a command without it:
without it, the change can go into the file your team shares.

One command leaves the kit everywhere: it uninstalls every pack, in all your projects.

```sh
claude plugin marketplace remove lemmi
```

It edits a shared `.claude/settings.json` only in the project you run it in; in any other
project that turns a pack on, the entry stays until you delete it.

Core's hooks and file-search server go too, so nothing stops an agent from removing entries
from your lesson files any more. Then start a new session: by Claude Code's documentation
(not run here), an open one keeps the packs it loaded.

On Codex, `codex plugin remove lemmi-ai-kit-core@lemmi` removes one pack and
`codex plugin marketplace remove lemmi` removes the marketplace. Both lines come from
Codex's documentation and are unverified: nobody has run them here.

**2. Decide what to keep.** The adoption guide lists
[every file setup writes](adoption-guide.md#what-it-writes-and-who-owns-it).

- **`CLAUDE.md`**: delete the `## Skills` section, or the marked block with the skill
  index if the file was yours before the kit. It lists skills that no longer load. Keep
  the lines for skills of your own, if you added any.
- **`AGENTS.md`**: the `## AI Development Workflows` section sends work to the kit's
  skills, so delete it, but first move out what is yours: the rebuild or restart command
  that setup wrote in item 4 of its task completion checklist, and any rule you added
  there. Then search the rest of the file for `lemmi-ai-kit`, for skill names such as
  `ai-docs-lookup`, and for `.ai/` if you delete that folder. Your commands, conventions
  and `### Project rules` work without the kit.
- **`.ai/`**: your lessons, logs and templates are plain markdown, so keep them or delete
  them. The same goes for specs and task files you wrote with the kit's skills. **Before
  you delete the folder, look inside it.** Some folders, such as `.ai/handoffs/`,
  `.ai/retrospectives/`, `.ai/consolidation-gates/`, `.ai/tmp/` and `.ai/usage/` (it
  holds the usage ledger, with session ids and task slugs), hide their files from git with a `.gitignore` of their
  own, so git holds no copy of those files. `git rm -r .ai` deletes that
  `.gitignore` and leaves the hidden files on your disk, where the next `git add -A` would
  commit them. Move or delete those files first.

**There is no revert command, because git already is one.** Setup only writes files in
your repository, and git restores those better than backup copies would. If you committed
before setup, [as the adoption guide recommends](adoption-guide.md#the-recommended-order-for-this-case),
git can undo it:

1. Find the commit that setup went in with:
   `git log --oneline --diff-filter=A -- .ai/ai-changelog.md`. Setup writes that file in
   every project, and the command lists the commit that added it: the setup commit, if
   setup went in as one commit. If it prints nothing, or a commit that is not setup (your
   first commit, or one with only `.ai/` files), remove the kit's parts by hand, as above.
2. Read what else is in it: `git show --stat <commit>`. The revert undoes the whole
   commit, other work included.
3. Move or delete the hidden files, as for `.ai/` above. The revert deletes the same
   `.gitignore` files, so the next `git add -A` would commit them.
4. Run `git revert <commit>`. If someone has edited the same files since, git stops with a
   conflict: run `git revert --abort` and remove the kit's parts by hand, as above, so that
   the rules you added later stay.

## How many skills are there?

Ask your client rather than a document, because the answer depends on which packs
you installed:

```sh
claude plugin details lemmi-ai-kit-core
```

That prints the inventory by name, which is the only count that describes the
machine you are on. `codex plugin list` is the equivalent starting point on the other
host. From a clone of this repository:

```sh
PYTHONPATH=plugins/core/src PYTHONDONTWRITEBYTECODE=1 uv run --no-project python -m lemmi_ai_kit list
```

The README states exact totals because a test in this repository checks them against
the manifest on every run. This page states none, because nothing would check them
here — and a hand-written count in a document is wrong the first time the catalog
changes.

## How do skills get updated?

Enable, disable and update each installed pack through your host's plugin
interface. For an existing project-scoped 0.1 Core install, the tested command
is `claude plugin update lemmi-ai-kit-core@lemmi --scope project`; the same
update verb refreshed an existing Python pack. Use the scope of your actual
installation. `claude plugin install` alone reports an already installed pack
without refreshing it. On Codex, `codex plugin add <plugin-id>@lemmi` refreshes
the pack. Check your client's `plugin --help` for other scopes and versions.

On Claude Code one such command moves one install of one pack. Only that of Core adds packs, those
[split off from it](migrating-to-1.6.0.md#the-core-plugin-is-split), and none takes a step that a
change asks of your project. To bring everything up to date, ask a session to
"update the kit": `kit-setup` then follows
[its update page](../plugins/core/skills/kit-setup/references/updating-plugins.md).

Claude Code does not update the kit by itself until you turn auto-update on for its
marketplace: in a session in the terminal, run `/plugin`, go to the **Marketplaces**
tab, select `lemmi` and turn auto-update on ([the host's
instructions](https://code.claude.com/docs/en/plugins/install#turn-auto-update-on-or-off-for-a-marketplace)).

Your `AGENTS.md` and `CLAUDE.md` outside their marked blocks, your `.ai/` intake
and logs, your `.ai/critical-journeys.md`, `.ai/host-rules.md`, `.ai/release-steps.md` and `.ai/review-rules.md`, and your
`.ai/.ignore` and `.ai/ruff.toml` are yours and
are never updated behind you. The templates in `.ai/templates/` and the page on stacked pull
requests are yours once your copy differs from the kit's (edited, or an older kit version):
`--force` keeps it and writes the kit's text beside it as `<name>.kit-new`, for you to merge.
The `.gitignore` files in the local-only folders are the kit's, and `--force` overwrites one
that differs. `--dry-run` shows the plan first, naming each file under what would
happen to it; add `--force --diff` or `--reseed --diff` to that dry run to see, for each
file it would overwrite, the lines your copy would lose. A file may also be a link: where
`--force` or `--reseed` would write to one, it leaves the file as it is and names it in its
report, for you to resolve by hand. The marketplaces serve `main` by default; each
release is a tag on `main` whose number the packs carry.
On Claude Code you can [install a numbered release](adoption-guide.md#stay-on-a-numbered-release) instead.
`claude plugin update` keeps such an install on its release and reports it as already at the latest
version; to move to another release, change the pin.

An update does not change your `AGENTS.md`, so the short way for small tasks of 1.6.0 needs one line
there by hand: the pointer, which begins "Small tasks. Load the post-task-review skill", whole in
[Migrating to 1.6.0](migrating-to-1.6.0.md#the-pointer). It goes directly below the last rule on
closing (a rule that asks for the full review, the checklist, a closing line or a lesson); with none below `### Project rules`, as the first paragraph there; with no
such line, at the end of the file. Then look for a rule above it that small tasks shall still meet, a
rule on closing in a `CLAUDE.md` that loads `AGENTS.md`, and a document that `AGENTS.md` sends the agent
to: [Migrating to 1.6.0](migrating-to-1.6.0.md) says what to do with each. A project whose product
prompts live in files also adds `Prompt folders: <folder>/, <folder>/`; to try it once, change one
word in one prompt and run the closing command with `--finished` and that file in `--paths`: it must
print `Reader: owed (…: <that file, or the ignored folder that holds it>)`. Take the word back afterwards.

Four more lines with newer rules, one of them on a package that is new to the project, come into your `AGENTS.md` by
hand too: [which, and where each goes](migrating-to-1.6.0.md#new-sentences-for-your-rules).

## Where did the retrospective and the consolidation go after an update?

They were in Core. Now `session-retrospective`, `learning-consolidator` and the two skills they run,
`consolidation-critic` and `hypothesis-validator`, are in a pack of their own, Learning. Claude Code 2.1.331 or newer installs
it when it updates Core; where Core is installed for one project only, it does so once you have trusted that folder, and for
you alone: the pack goes into your local settings, and the project's `.claude/settings.json` does not change. On Codex, and
on an older Claude Code, update Core and then install it once:

```sh
claude plugin install lemmi-ai-kit-learning@lemmi   # Claude Code
codex plugin add lemmi-ai-kit-learning@lemmi        # Codex
```

Saving lessons stays in Core and works without the pack. If you do not want the pack, switch it off or uninstall it: an
update does not bring it back. On Claude Code a later update of Core leaves the pack at its version, so update it too:
`claude plugin update lemmi-ai-kit-learning@lemmi`. Look in your project for five things that you change by hand:

- **A project that lists its plugins** under `enabledPlugins` in `.claude/settings.json`: add
  `"lemmi-ai-kit-learning@lemmi": true` beside Core's line.
- **Permission rules that name one of the four.** The prefix is now `lemmi-ai-kit-learning:`. A `deny` or `ask` rule
  with the old prefix `lemmi-ai-kit-core:` matches nothing after the update, and no message says so: the skill runs.
  To stop a skill, write `Skill(session-retrospective)` under `deny`, which stops its short and its full name. To be
  asked before a run, write two `ask` rules for each skill, `Skill(skill:learning-consolidator)` and
  `Skill(skill:lemmi-ai-kit-learning:learning-consolidator)`: `Skill(<name>)` without `skill:` asks nobody under `ask`.
- **Your own texts and scripts** that have the prefix `lemmi-ai-kit-core:` before one of the four names, including the
  lines that kit-setup wrote into your `AGENTS.md` (two to five of them) and any scheduled prompt: change it to
  `lemmi-ai-kit-learning:`. The skill list that kit-setup wrote into your `CLAUDE.md` names two of them with the prefix
  too: `scaffold <your project> --print-skills-index` prints the kit's current list with the new names, and
  `/lemmi-ai-kit-core:kit-setup` offers it in place of yours, as the next answer says.
- **A call of `extract_sessions.py` by its path:** it is now in Core's `skills/task-learnings/scripts/`.
- **A team project:** add `"learning"` to `packs` in `.ai/team-kit.toml`.

## My `/lemmi-ai-kit:...` commands stopped working. What happened?

The kit used to install as one plugin called `lemmi-ai-kit`. It now installs as
several packs, so the prefix you type comes from the pack that owns the skill: for
example, `/lemmi-ai-kit-core:kit-setup` or
`/lemmi-ai-kit-orchestration:orchestrate`. The old plugin id is gone from both marketplace catalogs:
it cannot be reinstalled and will never be updated again.

The original single-plugin-to-pack split kept version `0.1.0` on both sides.
A pack's version now reads `<release>+codex.<stamp>`: the part before `+` is the
kit's release, the same number as its tag on the
[releases page](https://github.com/lemmi-ukraine/lemmi-ai-kit/releases), and the
stamp is the UTC time of the build, which tells two builds of one release apart
(the packs follow `main`, so most builds come between two releases). Packs from
`0.2.0` until release `1.4.0` show `0.2.0`, most of them with a stamp after it,
and older packs `0.1.x`. `claude plugin list` prints
the version of each installed pack. Check the plugin name, then the release,
when deciding which migration applies.

**And your own repository does not fix itself.** The `CLAUDE.md` in your project
still carries the old prefixes, and re-running scaffolding will not touch it: seed
files are never overwritten, so it reports the file kept and changes nothing. Do
**not** reach for `--reseed` to force it — that resets seed files to their
templates, and it will take a customized `AGENTS.md` and a non-empty `.ai/` log with
it. To re-render only the index, run `/lemmi-ai-kit-core:kit-setup`. For a `CLAUDE.md`
it kept, it offers the kit's current skill index as one marked block, shows the change
as a diff, and writes only on your yes; a `## Skills` section it does not recognise as
its own rendering stays unless you pick replace.
`scaffold <your project> --print-skills-index` prints the same block and writes
nothing. A find-and-replace of the old prefix works too.

[Migrating from 0.1.0](migrating-from-0.1.0.md) covers the original single
plugin, including four renamed skills and one removed skill. Then use
[Migrating to 0.2.0](migrating-to-0.2.0.md) to retain the skills moved out of Core.

## I see a message, or nothing happens. What do I do?

Look for the words that you see. `…` stands for what differs from case to case. Many messages say themselves what to
do, and not all of those are here. The last three rows are for when there is none.

| You see | What it is | What you do |
|---|---|---|
| `uv: command not found`, `uv: not found` or, on a Mac, `command not found: uv`; in PowerShell `The term 'uv' is not recognized` | `uv` is not installed, or your terminal was open before it came | [install it](https://docs.astral.sh/uv/getting-started/installation/), then open a new terminal and restart your editor |
| `python was not found in the package registry`, without a network `python was not found in the cache` | `uv` is older than 0.5.26, and no hook of the kit runs | update it: [the next answer](#a-session-starts-with-a-hook-error-python-was-not-found-in-the-package-registry) |
| `No interpreter found for Python ~=3.11`, or after a while `Failed to download …/cpython-…` | `uv` has no Python 3.11 or newer and cannot fetch one | run `uv python install 3.11` once, with a network |
| `blocking because Git Bash wasn't found` | on Windows without Git Bash Claude Code refuses a call whose guard did not end in time, or ended badly | look for the two causes at the end of [the next answer](#a-session-starts-with-a-hook-error-python-was-not-found-in-the-package-registry) |
| `claude: command not found`, in PowerShell `The term 'claude' is not recognized` | Claude Code's command is not on your path. Its extension for an editor puts none there | type `/plugins` in the editor's panel, add the marketplace `lemmi-ukraine/lemmi-ai-kit` there and install Core ([Claude Code's page](https://code.claude.com/docs/en/plugins/install), not tried here) |
| `Cannot add marketplace "lemmi": its source doesn't match …` | Claude Code holds a marketplace of this name from another source | stop, because an install line would bring that one's plugins, and [see whose it is](adoption-guide.md#two-looks-before-you-install) |
| `Invalid marketplace source format` | the address after `marketplace add` has no form that Claude Code takes: a bare name such as `lemmi-ai-kit` lacks its owner, and a bare `.` is no folder to it | write `lemmi-ukraine/lemmi-ai-kit`, or `./` in your own clone of the kit |
| `Plugin "lemmi-ai-kit-…" is on in project settings but isn't installed here`, or at an install `No marketplace by that name has been added` | a colleague turned the pack on for this project. Each person installs it on their own computer, and Claude Code has to know the kit's address there | run `claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit`, which changes nothing where it is known, then `claude plugin install <pack>@lemmi --scope project` in the project, and start a new session |
| `Unknown command: /lemmi-ai-kit-…` | the pack is not installed or is off, or it came after this session began. A name that begins with `/lemmi-ai-kit:` is [an old one](#my-lemmi-ai-kit-commands-stopped-working-what-happened) | look at `claude plugin list`, install what is missing with [these lines](../README.md#claude-code), the first one too, and start a new session |
| `… is already at the latest version` | nothing newer is there, or your install stays on one release | nothing, or [change the release](adoption-guide.md#stay-on-a-numbered-release). When a file of the pack is missing or damaged, an update keeps the copy that you have: uninstall the pack and install it again |
| `Requires "lemmi-ai-kit-core@lemmi" …, installed …` | this pack needs a newer Core, and does not load until then | run `claude plugin update lemmi-ai-kit-core@lemmi`, with the `--scope` that `claude plugin list` shows for Core |
| `lemmi-ai-kit-…: this hook does nothing, because its script is missing.` | the script is gone, as when an update moved the plugin while your session was open | start a new session. If the message comes back, update or reinstall the plugin |
| `lemmi-ai-kit-…: this hook did nothing, because its script failed (…)` | a fault of the kit. Your call went on, unchecked | the same. If it comes back, [report it](../.github/ISSUE_TEMPLATE) with the word in the brackets and the name of the script at the end, without the folders before it, which can hold your name |
| `… hook: … is not usable (…)` | the file that switches this hook on has a fault, or a key that your Core is too old for. Until then the hook does nothing | repair what the brackets name. For a key that it does not know, update Core on each computer that shares the file |
| `BLOCKED: this call …, and no approved consolidation plan exists for today.`, `BLOCKED: this shell call may rewrite or delete …` | Core's guard at work, and you have approved no plan for that today. The first stopped a call that would remove saved lessons. The second stopped one that looks as if it could, and may be harmless, such as a script that reads them and writes a report | nothing. To have the lessons sorted, ask for the skill `learning-consolidator` and say yes to its plan |
| `Do not move the shell's working directory …`, or another refusal that says how to write a shell call | a rule that your project switched on in `.ai/shell-prefix-hook.json` | nothing: the text tells the session how to write the call |
| `Do not read a stored sign-in.`, `Do not skip a git hook.` | rules of the same file, and here the session cannot go on without you | sign in yourself, in a terminal. Or read what the git hook printed, and decide whether its fault is repaired or you skip the hook |
| `Failed to connect` behind `plugin:lemmi-ai-kit-core:fff`, and in Claude Code's log `Cannot start bundled FFF: …` | Core's file search does not start. Your agent's own search still works | run `uv tool run --python "~=3.11" python -V`. When it prints a version, update or reinstall Core |
| `NOT CHECKED: …` | a check of the kit could not read what it names. That is no pass | repair what it names and run it again |
| `NOTHING TO CHECK: …` | the log, the lessons or the folder that it names are still empty, as in each new project. That is no fault, and no pass either | nothing |
| **Nothing:** no skill loads, no hook says a word, as in a project that a colleague set up | look first whether the pack is there and on: each person installs the packs on their own computer. Most hooks are silent, or off until a project switches them on | run `claude plugin list` in the project's folder (Codex: `codex plugin list`). When it names no pack of the kit, [install them](../README.md#install). Then start a new session. Whether the hooks work, [two steps](../plugins/core/README.md#after-an-update-of-the-host) show |
| **Every edit and shell call is slow** | each one waits for Core's guards, about one and a half seconds on [one busy Windows computer](../plugins/core/README.md#the-time-the-two-guards-take). Much longer means that `uv` looks for a Python each time | run `uv tool run --python "~=3.11" python -V`. When that is slow too, run `uv python install 3.11` once, with a network |
| **A check was left out** when the agent closed a task | look first at its closing lines. `Checks:` names each check that `AGENTS.md` marks, with `# tests` or `# lint` above the command in its section `## Commands`, and that nobody recorded | without such lines, or to have it made good, type `/lemmi-ai-kit-core:post-task-review` |

## A session starts with a hook error: "python was not found in the package registry"

Your uv is too old: Core's hooks need uv 0.5.26 or newer. Update uv the way you installed it
([uv's installation page](https://docs.astral.sh/uv/getting-started/installation/)), check that
`uv --version` prints 0.5.26 or newer, and start a new session. Until then your calls run and the hooks
guard nothing: the learnings guard does not stop a call that would remove lessons.

**In the VS Code panel you do not see this error.** The panel has no place for it: that was read in the code
of the extension 2.1.358, and no session was started there. If you work in the panel, run
[this check](../plugins/core/README.md#after-an-update-of-the-host) once, or have the session run it. It says
of each hook whether it works. Where it does not start, look at `uv --version` first.

In the terminal Claude Code shows the error when a session starts, as a hook that failed, with uv's message
under it:

```text
  × No solution found when resolving tool dependencies:
  ╰─▶ Because python was not found in the package registry and you require
      python, we can conclude that your requirements are unsatisfiable.
```

Offline the message says "was not found in the cache" instead. The hooks start Python with
`uv tool run --python "~=3.11" python`, and an older uv reads `python` there as the name of a package to
install, finds none and exits 1.

Another error of uv's at the start of a session, such as `No interpreter found for Python ~=3.11`, or a
shell that does not find `uv`, means the same: no hook runs until `uv` works. Where uv finds no Python, run
`uv python install 3.11` once while you have a network. Seeing no error does not prove that the hooks run:
the terminal shows one only if uv gives up within ten seconds
([what is off, and where you do not see it](../plugins/core/README.md#when-uv-does-not-work)).

**Every edit and shell call is refused, or shows the error too?** That has one of two causes:

- **Core is of release 1.5.0 or older.** There the hooks refuse each of these calls while uv finds no Python.
  A uv that is too old shows its error at each call, and on Windows without Git Bash it stops the call. Set uv
  right and update the plugin.
- **You are on Windows without Git Bash, with no Python 3.11 or newer and no network.** There uv can look for
  one for longer than the ten seconds that a hook may take, and then Claude Code refuses the call, by
  [its hooks page](https://code.claude.com/docs/en/hooks#failed-hooks-on-windows-without-git-bash) with the words
  `blocking because Git Bash wasn't found`. Run `uv python install 3.11` once while you have a network. An update
  of the plugin does not help here.

## Our scan for machine paths reports `AGENTS.md`. Is something wrong there?

No. The seeded rules hold one line that forbids such paths, and it names their shapes (a drive letter, the
folder of a user on macOS or on Linux), so a scan for the shapes finds the line that forbids them. Exempt that one line, by its words
"Hardcode an absolute local path". Do not exempt the whole file: a real path can land in it one day.

## Our private repository becomes public. Are there keys in its old commits?

Look before you switch it. A key that somebody took out of a file still stands in the commit that held it, and
whoever can read the repository can read that commit. Ask a session to look, or run these two lines yourself. In
place of `${CLAUDE_PLUGIN_ROOT}` goes the folder of the installed Core plugin, the one that holds `hooks/` and `src/`:

```sh
git fetch --all --tags
uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit leak-check --history --project "<absolute project root>"
```

The second one reads every commit that a branch or a tag holds, the first ones too, and names each key once for each
file, with the oldest commit that holds it, never the key itself. It says on the way how far it is: 4,200 commits took
eight minutes on one busy computer.

- **A line that begins with `not looked at:`** comes first: no answer is clean beside it. A clone that was made with
  `--depth` or `--single-branch` fetches one branch, and `git fetch --all` does not bring the others; the line names
  the commands that do. Then look again.
- **After a hit** the owner of the key replaces it, before anything else. Then the old commit can stay: once a secret
  can no longer be used, GitHub says, "you generally don't need to rewrite repository history"
  ([removing sensitive data](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository),
  read on 2027-01-01).
- **It does not see** a key in a form that it does not know, such as a plain password; the message of a tag itself; a
  commit that only the host still has, such as one of a closed pull request; the text of issues, comments and releases;
  and the logs of old workflow runs, which everybody can read from then on
  ([GitHub's page](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility),
  read the same day).

## A session's `git push` or `git fetch` hangs and says nothing. What is it waiting for?

Most often for a sign-in window that opens on your desktop, or for a question in a terminal that nobody sees. Sign in
once yourself with your git host's own tool (on GitHub `gh auth login`), and give the sessions a git configuration of
their own that asks this tool. Make a file, say `~/.claude/git-sessions.gitconfig`:

```ini
[include]
    path = ~/.gitconfig
[credential "https://github.com"]
    helper =
    helper = !gh auth git-credential
```

Then name it with its full path in `~/.claude/settings.json`: `"env": { "GIT_CONFIG_GLOBAL": "<path of that file>" }`.
Your own terminals keep your settings. If you keep them in `~/.config/git/config`, name that file in a second `path` line.
The empty `helper =` line switches the helpers above it off, the one with the
window among them. The session still sees no token: git asks the tool, and the tool answers git. Seen working on
Windows with Claude Code; other systems and hosts were not tried.

## What happens if I run setup again later?

`/lemmi-ai-kit-core:kit-setup refresh` re-runs project detection and compares each
generated block against what detection would produce now. Where a block has been
hand-edited it says so and asks you, per block, whether to keep, replace, or merge.
Content outside every marked block is not touched by a refresh. In your `AGENTS.md`
and `CLAUDE.md`, a plain `/lemmi-ai-kit-core:kit-setup` run can change three kinds of
unmarked text the kit wrote, each shown as a diff and changed only on your yes: the
placeholders left in `AGENTS.md` (a `TODO(project)` stub, the example commands, the
empty-state line under `### Project rules`), which marked blocks replace; the Python
rules beside those placeholders, which it takes out when you confirm languages without
Python; and the kit's own skill list in a `CLAUDE.md` it kept, which a marked block of
the current skill index replaces, with any skills you added carried over.

For a refresh, the blocks that belong to workspace mode (below) are the exception: the team map, the
workspace overview and the provenance block in `.ai/team-map.md`, the pointer to that file in
the parent's `AGENTS.md`, the import block that workspace mode adds to a `CLAUDE.md` you
wrote, and the team block in that `CLAUDE.md`. Refresh leaves them unchanged and prints the
command that shows what a new write of the team map, the overview and the provenance block would
change, from what your services declare now. In `.ai/team-map.md` a write keeps each value your
team put in a cell, though one that equals what its source declares
becomes the kit's, and a value of the kit's follows its source; with the table still in
`AGENTS.md`, the older layout, on the run that moves it, or for a service with a source it could
not read, it keeps every value and only fills empty cells. A service whose source files read
differently from what the map last recorded keeps its row as it is until you run
the command with `--write --accept "<service>"`. The run says who may: a clone that stands on
the branch your whole team merges into, pulled, checked out whole and with nothing of its own; in
a monorepo, the branch that brings the change; and any clone of a service with no git remote that
your team does not share.

Run it after you change package manager, add CI, or rename your test command.

## Can a skill run commands on my machine?

Yes, and you should decide about this on purpose rather than by default.

A skill is instructions an agent follows. Several skills in these packs instruct the
agent to run commands — `git`, `ruff`, `pytest`, a script over your session logs —
and some ship scripts of their own. An agent following a malicious skill would run
whatever that skill told it to, with whatever permissions your agent has, in your
repository. There is no sandbox between a skill and your working tree.

That is the premise of the tool rather than a defect in it, but it is the reason
[SECURITY.md](../SECURITY.md) exists and is worth reading before you install. It
states what is in scope for a report and how to send one privately.

The skills print their own scripts as
`uv tool run --python "~=3.11" python -B -E "<script path>"`. If you approve commands
by hand in Claude Code, a rule such as `Bash(uv run *)` does not cover that form, so
each script asks. These rules let the kit's own scripts run without a question and
nothing else. Put the whole block in your settings file, with your home folder written
out in place of `<your home>`:

```json
{
  "permissions": {
    "allow": [
      "Bash(uv tool run --python \"~=3.11\" python -B -E \"<your home>/.claude/plugins/cache/lemmi/*)",
      "Bash(uv tool run --python \"~=3.11\" python -B -E <your home>/.claude/plugins/cache/lemmi/*)"
    ],
    "ask": [
      "Bash(uv tool run *..*)",
      "Bash(uv tool run *--cor*)",
      "Bash(uv tool run *probe_checker.py*)",
      "Bash(uv tool run *mutant_run.py*)",
      "Bash(uv tool run *launch_session.py*)"
    ]
  }
}
```

The two `allow` rules are one rule, with the script path quoted and without, because
the agent writes it both ways. Each stops at the kit's own folder: never shorten one to
end at `-E *` or `python *`, which lets the agent run any Python. The `ask` rules keep
what runs a program that the kit does not choose: a path with `..`, which can leave the
kit's folder; the option `--core-root`, in any short form, which starts a script in the
folder it names; and three kit scripts, one that runs the command it is given, one that
runs your project's tests with the interpreter it is given, and one that starts another
session. An `ask` rule wins over an `allow` rule, and where nobody can answer, as in
`claude -p`, it refuses, so keep the whole block, never the `allow` rules alone. When the
agent offers "don't ask again" with a rule that ends before the kit's folder, say no, for
the same reason. The block was tried in Claude Code 2.1.341 on macOS before it had the
rules for `--core-root` and `mutant_run.py`, and with them in 2.1.358 on Windows, with the
home folder's path written out, its drive letter and forward slashes included: a plain call
of a kit script ran there, and a call with `--core-root`, one of `mutant_run.py` and one of
`probe_checker.py` were refused.

These rules do not cover the Prior Art pack's script lines, which first change into the
skill's folder and check it before uv starts: approve those by hand, or run a headless
session in the auto permission mode, as that pack's README says. Nor do they cover the
support CLI's lines, `uv run --no-project --directory "<plugin>/src" python -B -m lemmi_ai_kit ...`,
which `kit-setup`, `plan-critic` and other skills print: those still ask. Do not add a rule
for them here; approve each when it asks.

In Codex no rule is advised. Codex matches a rule's words from the start of the command,
so a rule for this form would either name one script of one kit version or allow any
Python. After an update that changes Core's hooks, review them in Codex again.

## Can the kit read our tickets and documents?

Four skills of the QA pack can: `requirements-review`, `test-case-review`, `test-planner` and `release-readiness`. They read
through a connection that your host already has, for example a connector you switched on there, and only read: what they
want to say in a ticket they write as text for you to post. No skill of the kit makes the connection or asks for a
password. Without one, give the skill an export, a file or the pasted text.

## What is "spec-driven development" here, exactly?

Writing the specification before the code, as artifacts the agent produces and you
approve: **requirements**, then **design**, then a **task breakdown**, with a gate at
each step and a critic pass over the result. The kit scaffolds templates for all
three plus test cases and a test plan.

The term was popularized by [GitHub Spec Kit](https://github.com/github/spec-kit);
this particular triad matches [Kiro's spec artifacts](https://kiro.dev/docs/specs/).
The kit's version is smaller than either and is designed to sit inside a normal task
rather than replace your process.

## How does a small task close?

With the first page of `post-task-review`: four questions before the first edit decide whether a task
is small and whether it may start at once, a few plan lines stand in the reply, and the checks of that
page and the closing command end it. A typo, a comment or formatting takes three steps and one line `Tiny: …`.

- **It waits for your yes** when the cause or the way is open, the change touches sign-in,
  permissions, secrets, money, personal data, deletion or stored data, a plain revert would leave
  something behind, or something that depends on it was not opened.
- **It starts one more agent,** a fresh reader of the finished change, for those kinds of change; for a
  change to text that agents or review bots follow, a hook or another file that starts something by
  itself, a pipeline, a deploy or a dependency file, or the settings of a check, such as `conftest.py`,
  `ruff.toml` or `tsconfig.json`; for a weakened test or check, a silenced one too, and for a new call
  that starts a program, or runs text or data as code, as `pickle.loads` does; for more than 100 lines
  outside tests, and when only tests changed. That costs one agent run; a pull request review by somebody
  else counts once it is written, and you may waive the reader for one task: the words and the date stand
  in its report, `Waived: "<your words>" (<date>)`. No setting takes the reader away for good.
- **It corrects the tests, test cases and test plans it makes untrue,** and adds the test or written
  case that is missing. A project that keeps written cases outside `.specs/` says where in one sentence
  of its `AGENTS.md`; a case in a tool outside the repository is not changed, its new words stand in the
  report for a person to enter.
- **To switch the short way off,** for a team put this line into the project's `AGENTS.md`, directly
  below the pointer; for one person, into `~/.claude/CLAUDE.md`, or `~/.codex/AGENTS.md` on Codex. It
  counts from the next session on ([Migrating to 1.6.0](migrating-to-1.6.0.md#switching-the-short-way-off)):

  ```
  **The short way for small tasks is off.** Every task, a typo too, keeps the plan, the yes before the edit and the closing that the other rules ask for, and gets the full review of the `post-task-review` skill. This line wins over the first page of that skill and over the pointer to it.
  ```

## Can I use it in a monorepo?

Yes. Run `/lemmi-ai-kit-core:kit-setup workspace` at the repository's root. Each service
folder becomes a row of the team map, named by its path, such as `apps/web`. The kit reads
the folders from your repository's own workspace declarations (`package.json` `workspaces`,
`pnpm-workspace.yaml`, `lerna.json`, uv, Cargo or `go.work`), or from a list you write,
`.ai/service-folders.txt`. Each folder can then get its own `AGENTS.md` and `CLAUDE.md`,
on your yes, while the repository keeps one learnings store at its root.

Nested rules load on Claude Code, measured: a session started in a folder loads that
folder's rules at launch, and a session started at the root loads them once it reads a file
there. So a session at the root reads a file in a service folder before it creates one
there. [Situation D](adoption-guide.md#one-monorepo--supported) in the adoption guide has
the detail, and what Codex loads (from its documentation, unverified).

## My services live in several repositories. Can the kit set them up together?

Yes, if your team keeps them under one parent folder. Run
`/lemmi-ai-kit-core:kit-setup workspace` in that folder. It reads what each service
repository declares and proposes one team map, a row per service, and a short workspace
overview. They go into one file, `.ai/team-map.md`, in the parent folder itself, made a git
repository that ignores the service folders, or in a specs repository you name inside it.
That repository is the *team project*. The `AGENTS.md` beside the map file gets a short
pointer to it, so a session reads the table when it needs it. The parent folder's `CLAUDE.md`
imports that `AGENTS.md`, and also holds a *team block*: the pointer, the team's kit release
and the rules you write in `.ai/team-rules.md`, written inline. A session started inside a
service loads the parent `CLAUDE.md` but, unless you allow it, not what that file imports, so
the team block is what reaches it. A value the kit cannot find stays empty and is listed for your team to fill,
never guessed. The map's Clone URL column records where each service is cloned from.

It asks before it writes and shows you every command a team-map row would carry. A service
repository is written only if you approve setting that service up. For every other one it
prints the one-line `CLAUDE.md` that keeps its own `AGENTS.md` loading under the parent's
`CLAUDE.md`, for you to add. The
[adoption guide](adoption-guide.md#several-service-repositories-workspace-mode) walks
through the steps. A lesson written in a service that has no `.ai/` of its own lands in the
team project, where the whole team sees it. An `.ai/` that holds only working files (`tmp`,
`handoffs`, `retrospectives`, `tasks`) does not count; `.ai/learnings/` keeps the lessons in the
service.

## How does the rest of my team get the team project?

The lead publishes it, shares it, and each member joins, all through their agent.
[Working as a team](working-as-a-team.md) has the steps. In short:

- **Publish.** The agent checks what the first commit would hold, creates a private remote
  repository unless the project has one already, reads its visibility back, and pushes one branch.
- **Share.** The agent gives the members you name write access to the team project. It
  grants no access to the service repositories: it lists the ones each member needs, for
  their owners to grant.
- **Join.** A member asks their agent to use lemmi-ai-kit's kit-setup to join the team project
  at its address. The agent clones it, then the kit's `team-project status` command checks the
  member's kit release against the team's, lists each service as present or missing, and prints a
  `git clone -c core.longpaths=true -- <url> <folder>` line for each missing one; the setting is
  for the long file names that git on Windows refuses without it. On the member's yes, the agent
  clones those.

Each of these steps runs only after a yes to a table that names the action and its target.
The kit's own code never pushes, clones or grants anything, and never asks for a token:
sign-in goes through your git host's own tool. The `git` and kit commands were run with a
local repository standing in for the git host. On GitHub, creating a private repository for an
organisation, reading it back and pushing to it were run on 2026-12-23, and joining from it on
2026-12-26, by one person on one Mac. GitHub's `gh` commands
for sharing, and the web steps for GitHub, GitLab, Azure DevOps and Bitbucket, were not run on
those hosts and are marked unverified.

## Do hand-offs reach the team?

No. Hand-offs stay local by design. `.ai/handoffs/` carries a self-ignoring `.gitignore`,
and the kit's check before the first push refuses a file under it, as it refuses one under
`.ai/tmp/`, `.ai/retrospectives/`, `.ai/usage/` or `.ai/consolidation-gates/`. Lessons,
specs and the team map are what the team shares through the team project.

## Is this free? What is the license?

MIT — see [LICENSE](../LICENSE). Contributions are inbound-equals-outbound: opening a
pull request licenses your contribution under the same terms. There is no CLA to
sign and no `Signed-off-by` trailer to remember.

## Can I contribute a skill, or a pack?

Yes. [CONTRIBUTING.md](../CONTRIBUTING.md) covers reporting an issue, setting up the
development environment, the gates CI runs, the hygiene contract that can fail
a documentation-only pull request, adding a skill, and contributing a language or
domain pack.

If you are here because your language has no pack, the most useful thing you can send
is an issue naming that language and framework — it is the signal that decides which
pack gets built next.

## Who maintains this, and where do I report a problem?

Lemmi maintains it, with one reviewer, so expect days rather than hours.

- **A bug, or a skill that misbehaves** — open one of the
  [issue forms](../.github/ISSUE_TEMPLATE).
- **A security problem** — email **andrii.shafar@lemmi.io**, and do not open a public
  issue. [SECURITY.md](../SECURITY.md) has the scope and the response expectations.
- **A code-of-conduct concern** — the same address; see
  [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md).

## What is not built yet?

The adoption guide keeps that list, collected in one place and updated as things
land: [What is not built yet, and what is not verified](adoption-guide.md#what-is-not-built-yet-and-what-is-not-verified).
It is worth a minute before you plan around a capability — a guide that quietly
routes around its own gaps wastes your afternoon.
