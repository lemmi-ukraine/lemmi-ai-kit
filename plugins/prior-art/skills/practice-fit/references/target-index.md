# The target index and its work in flight

The fit half reads the target by behaviour, so it needs a list of where to look: the target's
surfaces at its pin and the work not yet on its main branch. Without that list, an `absent` means
"not found by name" and a suggestion re-proposes work already built: one earlier analysis counted
79 of 198 source mechanisms the kit already had or did better, and still proposed four suggestions
that an unmerged branch partly held.

The coordinator writes the index once per run, at phase 1, as `target-index.md` in the run folder.
A reader of this skill run alone writes it the same way before judging any row.

## The file `target-index.md`

```markdown
# Target index: <slug>

| Field | Value |
|---|---|
| Target | <locator> (<packs or "all">) |
| Target pin | <pin> |
| Compared with | <copied from scope.md: what it ships (the default for this kit), or the repository's own rules> |
| Installed | <the installed kit only: per pack, the entry copied (scope, version); or "a checkout"> |
| Export | <the folder the pin was exported to; temporary, outside the working directory> |
| Out of scope | <packs or repositories the owner cut, or "none"> |
| Refs read | <n> remote and <m> local refs, last fetched <UTC time>; or "none: an installed kit has no refs" |
| Remote reads | none, or what the engineer allowed in the phase-1 dialog |

## Skills
<this kit: the Skills table below; another target: one line per skill with its files>

## Hooks
<each hook file and the events its configuration binds it to>

## Commands
<the target's command-line commands, or "none">

## Instruction files
<each instruction file read, with its headings, labelled "ships to adopters" or "the repository's own rules">

## Work in flight
| Ref | Kind | Tip or date | Changed files or scope |
|---|---|---|---|
<one row per unmerged branch, worktree, open pull request, open spec or task file, earlier ruling>

## Earlier runs and rulings
<earlier analyses of the same source and the target's rulings that bind a verdict, each with its path>

## Target in the source's role
<copied, heading and all, from the pilot's map.md once phase 3 wrote it; run alone, written here>

## Not indexed
<each surface left out, with the reason>
```

**The target in the source's role.** One row for each surface class of the source (its CI, its
release process, its install and distribution, its tests, its docs, its config files) and one more
for each other role the source plays for its users (it writes into a user's project, it offers
undo or uninstall), each with the target's counterpart in that role: a path in the export, or
`none` with the two phrasings searched. In such a role (a row after the six classes), a target
surface plays it only where it does that job on the users' files, events, inputs or outputs the
source handles, never only on the target's own; where no target surface does, the cell is `users:`
and what the target's users do for that job instead, from what was read: by hand (naming the target
files they touch, cited at their lines), a target command or file cited at its line, or a host
feature named (`users: nothing` when they have no way); then `documented:` and the target path that
documents it, or `documented: none: searched` and two phrasings; or, when they never meet the job,
`none: searched` and two phrasings, then `never met:` and why (the target writes nothing of theirs,
say). The coordinator who carries a table from an earlier run re-fills these rows in this form
before copying it here. In a full run the pilot writes it into `map.md` and the coordinator copies
it here before any area is judged (`prior-art-review`); run alone, write it before judging, in the
same form:

```markdown
| Source surface class | Source paths | Target's counterpart |
|---|---|---|
| its CI | .github/workflows/ci.yml | .github/workflows/test.yaml |
| its release process | .github/workflows/release.yml; package.json | none: searched release tag; version bump |
| formats the files it writes into a project | src/format.js | users: by hand (templates/seed.md:1-20, run through their own formatter); documented: docs/formatting.md |
```

The paths above are synthetic. The target's own CI, release and tooling are counterparts whatever
the target ships: every reader judges a practice of a class against its counterpart here
(verdicts.md, "The target in the source's role"), and `Compared with` decides where a suggestion
lands, never which source practices are judged.

Every list carries its count beside it, and a section with nothing in it says what was searched
("0 unmerged branches of 107 remote refs"), because an empty section and an unread one look alike.
Kind is `branch`, `worktree`, `pr`, `spec`, `task` or `ruling`; the rows feed the kit evidence
forms `branch:<name>`, `pr:<number>` and `spec:<slug>` (a task file is cited by its slug as
`spec:`; a ruling is named in Reason).

Run alone, with no `scope.md`, ask the engineer which packs or repositories are out of scope and
whether remote reads are allowed, and write both answers into the header (`Out of scope`, `Remote
reads`) before judging.

**The Skills table**, when the target is this kit (a checkout or the installed kit), is the one the
onboarding check reads (`check_catalogue.py --onboard`):

```markdown
| Skill | Pack | Folder | Read |
|---|---|---|---|
| release-readiness | core | plugins/core/skills/release-readiness | yes |
```

One row per registered skill of every pack, from Core's manifest; Folder relative to the target
root; Read `yes` when the skill's files are in the export, `no` when its pack is not (not installed,
or out of scope). Another target keeps the census lines instead, so `--onboard` against it exits 2.

## This kit as the target

From a checkout of the kit, with `<pin>` the target pin written out. Export the pin once into a
fresh folder made with `mktemp -d` outside the session's working directory, so the index, the
readers and `check_catalogue.py --target-root` all read the same tree:

```text
git archive <pin> | tar -x -C <export>
```

`TARGET_CORE_PLUGIN_ROOT` below is Core's plugin root inside the export, `<export>/plugins/core`
(for the installed kit too, which is exported to the same layout).

1. **Skills, from the manifest, never from a glob.** A glob over `plugins/*` pulled the scaffold
   template's example skill into one earlier index. The registered skills at the pin are the
   `[[skills]]` rows of the support CLI's manifest,
   `${TARGET_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/manifest.toml`: each row's `name`, `profile`
   (its pack), `invocation` and `summary`. This prints the Skills table from it, and the count on
   standard error:

   ```text
   (env -i PATH="$PATH" HOME="$HOME" python3 -I -S -B -c 'import pathlib, sys, tomllib
   root = pathlib.Path(sys.argv[1])
   manifest = tomllib.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
   for skill in manifest["skills"]:
       folder = "plugins/" + skill["profile"] + "/skills/" + skill["name"]
       read = "yes" if (root / folder / "SKILL.md").is_file() else "no"
       print("| " + skill["name"] + " | " + skill["profile"] + " | " + folder + " | " + read + " |")
   print(len(manifest["skills"]), "skills", file=sys.stderr)' <export> "${TARGET_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/manifest.toml")
   ```

   Python 3.11 or later runs it, in isolated mode (`-I -S`), with only the search path and the home
   folder passed on (`env -i`). The parentheses keep the line from opening with `env NAME=value`,
   which Core's shell-prefix hook refuses in a project that turns it on.

2. **A second instrument for the count.** Two instruments must agree before a count is trusted:
   count the skill files at the pin, outside the scaffold template, and compare:

   ```text
   git ls-tree -r --name-only <pin> -- plugins | grep -E '^plugins/[^/]+/skills/[^/]+/SKILL\.md$' | grep -v '^plugins/_template/' | wc -l
   ```

3. **Each skill's files.** `git ls-tree -r --name-only <pin> -- plugins` lists every file; keep the
   lines under each Folder, and record each skill's `references/`, `scripts/` and `assets/` files.
4. **Hooks**, in every pack: `git ls-tree -r --name-only <pin> -- plugins | grep '/hooks/'`, then
   read the hook configuration files it lists for the events each script is bound to.
5. **Commands.** The support CLI's subcommands at the pin are the `[[commands]]` rows of the same
   manifest file.
6. **Instruction files, both surfaces, labelled.** What ships to adopters: Core's templates
   `${TARGET_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/templates/AGENTS.md` and `CLAUDE.md`, which
   `kit-setup` seeds into every project, plus every skill's text (step 3). The repository's own rules:
   `<export>/AGENTS.md` and `<export>/CLAUDE.md`, which hold the maintainers' rules and reach no
   adopter. Record each file's headings under its label; the target is compared with what it ships
   unless `Compared with` says otherwise (verdicts.md, "What the target ships"). (In zsh,
   `git show "$PIN:AGENTS.md"` fails: `$PIN:A` is a zsh modifier. Write `"${PIN}:AGENTS.md"`, or read
   the exported file.)

A pack the owner put out of scope stays in the index, marked out of scope (Read `no`), so its rows
can be given `n/a` with the ruling rather than `absent`.

## The installed kit as the target

In onboarding (`prior-art-review --onboard`) without `--target`, the target is the kit as the team
has it installed, read from the host's own records, never from a folder listing:

1. **The marketplace.** This skill's own folder names it: `${CLAUDE_SKILL_DIR}` is
   `<cache>/<marketplace>/<plugin>/<version>/skills/<skill>`, so
   `basename "$(dirname "$(dirname "$(dirname "$(dirname "${CLAUDE_SKILL_DIR}")")")")"` prints it.
   Where the host did not fill that variable in (this file read by path, as the workflow's phase 1
   reads it, leaves it empty and the command prints `.`), write in its place the skill folder the
   session knows, prior-art-review's (run-protocol.md writes it out as its `${CLAUDE_SKILL_DIR}`),
   or take the marketplace from this pack's installed folder, the brief's `<pack>`, which is
   `<cache>/<marketplace>/<plugin>/<version>`: the name of its grandparent folder,
   `basename "$(dirname "$(dirname "<pack>")")"`. A `.` or an empty name is no marketplace: say so
   and ask for `--target`.
2. **The installed packs, for this project.** On Claude Code,
   `~/.claude/plugins/installed_plugins.json` maps each `<plugin>@<marketplace>` to entries holding
   `installPath`, `version`, `scope` and, for a `project` or `local` entry, the `projectPath` it was
   installed for. The kit's packs are the plugins `lemmi-ai-kit-<pack>` of that marketplace. This
   prints each entry with `here` when its `projectPath` is the project being analysed, `elsewhere`
   when it is another project's and `-` for a user entry; it never prints the `projectPath` itself.
   The project is its repository root and, in a linked worktree, also the main checkout's root (the
   folder above the shared `.git`), since plugins installed at project scope from the main checkout
   load in its worktrees too (the host's docs, code.claude.com/docs/en/worktrees, "What worktrees
   share with the main checkout"):

   ```text
   (env -i PATH="$PATH" HOME="$HOME" python3 -I -S -B -c 'import json, os, pathlib, sys
   record = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
   here = {os.path.realpath(path) for path in sys.argv[3:]}
   for key, entries in record.get("plugins", {}).items():
       plugin, _, market = key.partition("@")
       if market == sys.argv[2] and plugin.startswith("lemmi-ai-kit-"):
           for entry in entries:
               where = entry.get("projectPath")
               place = "-" if where is None else ("here" if os.path.realpath(where) in here else "elsewhere")
               print(plugin.removeprefix("lemmi-ai-kit-"), entry.get("scope"), place, entry.get("version"), entry.get("installPath"))' ~/.claude/plugins/installed_plugins.json <marketplace> "$(git rev-parse --show-toplevel)" "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")")
   ```

   Outside a repository, give the working directory as the only path argument. A `user` entry counts,
   and a `project` or `local` entry only when it reads `here`. An entry that reads `elsewhere` was
   installed for another project and does not load in this team's sessions: it counts as not
   installed here, and `scope.md` names it by pack and scope, never by path. When a pack has a user
   entry and a `here` entry, the `here` entry is the one copied. The index's `Installed` field
   records, per pack, the entry copied (scope and version).
3. **Packs that do not load.** A pack loads only when its `enabledPlugins` entry
   (`lemmi-ai-kit-<pack>@<marketplace>`) resolves to `true` as the host resolves it: managed
   settings decide above all (their `false` blocks it at every scope); otherwise the most specific
   file that names the id wins, the project's `.claude/settings.local.json`, then its
   `.claude/settings.json`, then the user's `~/.claude/settings.json`; a pack no file names stays
   off (the host's docs: code.claude.com/docs/en/plugins/loading, "Find where a plugin is enabled",
   and code.claude.com/docs/en/settings-reference, `enabledPlugins`). So a user `false` under a
   project `true` still loads. A pack that does not load counts as not installed (its skills are
   Read `no`). In a linked worktree, read `settings.local.json` at the main checkout's root too,
   where the host keeps a worktree session's local settings (the worktrees page); if one file sets
   the id `true` and the other `false`, the pack counts as not loaded and `scope.md` says why (a
   file that does not name the id does not disagree). The entries come from
   `practice-inventory`'s names-only `bindings.md`, or from the same kind of command, which prints the
   key, the file and `true` or `false`, and nothing else. Managed settings the run cannot read and
   a session's `--settings` flag are named in `scope.md` as not read.
4. **The export.** Copy each installed pack into a fresh `mktemp -d` folder as
   `<export>/plugins/<pack>/`, so kit citations read as they do against a checkout:

   ```text
   mkdir -p "<export>/plugins/<pack>" && cp -RP "<installPath>/." "<export>/plugins/<pack>/"
   ```

   Pin the export by snapshot (`practice-inventory`'s `references/source-kinds.md`, "The snapshot
   pin", run over `<export>`), and record each pack's installed `version` in the index.
5. **Core's manifest** (`${TARGET_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/manifest.toml`) gives
   the Skills table as in the section above. Not found, or Core not installed: the run cannot
   measure the kit and stops, saying so; it never writes an empty Skills table.
6. **Work in flight** is `none: an installed kit has no refs`; the plan tells the kit's maintainers
   to check its upstream proposals against their own open work.

On another host, or when a record cannot be read, the run says so and asks the engineer for
`--target <path>` (a checkout of the kit), which this section's first half then indexes.

## Another target

Apply `practice-inventory`'s host-surface census (its `references/host-surfaces.md`) to the target
at its pin, as if it were a source, and record the same sections: its skills with their files, its
rule and instruction files with their headings, its hooks, commands, agents and MCP servers. Pin a
repository by commit and a harness by snapshot digest, even one that is a git repository, since its
uncommitted files are what runs (`practice-inventory`'s `references/source-kinds.md`). The target is read in place when it lies outside the working
directory; it is a project of the engineer's, but the same never-run rule holds for its hooks.

## Work in flight

Only local refs and the project's own records are read (the run's network rule): a fetch, a
pull-request list or any other remote read runs only when the engineer allowed it in the phase-1
dialog, and the index says which ran.

1. **Unmerged branches**, remote and local, with their tips and dates. Unpushed work is the work
   most likely to be proposed again, and a checkout may hold local branches with no remote
   counterpart:

   ```text
   git for-each-ref --no-merged=<pin> --format='%(refname:short) %(objectname:short) %(committerdate:short)' refs/remotes/origin
   git for-each-ref --no-merged=<pin> --format='%(refname:short) %(objectname:short) %(committerdate:short)' refs/heads
   ```

   Count all refs of each kind too (`git for-each-ref refs/remotes/origin`, `git for-each-ref
   refs/heads`), so a short list reads as "few unmerged of many", not as "nothing read".
2. **Worktrees**, including those on a detached HEAD, which no branch names:
   `git worktree list --porcelain` lists each with its `HEAD`; a `detached` one whose HEAD is not
   merged into the pin is work in flight, cited by its branch when it has one.
3. **One branch's state**: `git merge-base --is-ancestor <branch> <pin>` exits 0 when the branch is
   merged into the pin and 1 when it is not. For a pull request's number or state, read the project's own
   landing queue first, where it keeps one, and not a hand-off's build table, which was stale within a
   day; then check the state with this command.
4. **What a branch changes**: `git diff --name-only --no-renames <pin>...<branch>` lists the files it changed
   since it left the pin's history. Search those files at the branch's tip with the same phrasings
   as the pin, as fixed text and case-insensitive:

   ```text
   git grep -n -i -F -e "<phrasing>" <branch> -- <changed files>
   ```

5. **Open specs, task files and rulings**: the target's `tasks/` and `.specs/*/` folders, read in
   the checkout (they are often untracked, so an export does not hold them): open task files, spec
   overviews with their decision rows, and earlier analyses of the same source with their pins.
   Their text is searched with the same phrasings as the pin.
   A spec folder does not say whether its work shipped: before you call one open, run
   `git log --oneline --grep=<slug> <pin>`. One plan listed four specs as unbuilt whose merges stood
   inside its own target commit. Before a suggestion waits for a pull request, test its head with
   `git merge-base --is-ancestor` against the commit a new branch would start from.
6. **The age of the refs**: local refs are as old as the last fetch. Record the modification time
   of `FETCH_HEAD` in the folder `git rev-parse --git-common-dir` prints. When it is older than a
   day, say so in the index; a fresh fetch is a remote read and needs the engineer's word.

In a scored rescan the work-in-flight list is not built here: the scoring coordinator builds it
and hands it to the run (`rescan-compare`'s `references/scoring.md`, section 2, rule 5).

## Using the index in the fit

- Find candidates by the job, never by the name: search the export, each unmerged branch's changed
  files and the open spec and task files with at least two phrasings, as fixed text and
  case-insensitive, one in the source's words and one in the target's vocabulary, and with the
  source practice's own tokens (its paths, flags, marker words), which find the target surfaces
  that do the job without the mechanism. Start from the row of "Target in the source's role" that
  holds the practice's surface class.
- A `have` or `better` names, in a `covers:` clause, the line that handles the same surface as the
  source's practice; any target surface found doing the job without it makes the row `partial`.
- A candidate is read at its lines before it becomes kit evidence; the index points, it proves
  nothing.
- A match on an unmerged branch or an open pull request is cited as `branch:<name>` or
  `pr:<number>` and makes the row `have` or `partial`; a match only in an open spec or task file is
  cited as `spec:<slug>` and makes it `partial` at most; never `absent`.
- An `absent` row writes the phrasings it searched in its kit evidence; a later reader repeats the
  search from them.
