# Host surfaces: the census of a repository or an agent harness

The surfaces each host or open format defines, as their documentation described them when
read on **2026-12-18** (project level) and **2026-12-19** (user level), Codex's command rules page
on **2026-12-22**. The census in `map.md`
counts every file of the source once, row by row, so a skipped surface shows as a zero beside its
pattern instead of as silence, and nothing falls between the rows.

## Contents

1. Re-read the pages first
2. The surfaces by host, and the user level
3. Surfaces of every repository
4. Taking the census: every file once
5. The census table in map.md

## 1. Re-read the pages first

Host formats move within months: on the day this table was read, one tool's rules page
redirected to another product's documentation, one guide had moved domain, and one page
announced that its tool had been replaced. So the tables are a starting set, not the truth.

- When the engineer allowed outside reads in the run's first dialog, re-read each page of
  section 2 before the census, add any surface a page now lists, and write in `map.md` the date
  read and what changed. Fetching the source is the only outside call a run makes unasked.
- Otherwise take the census from these tables and write in `map.md`:
  `host pages not re-read; surfaces as read on 2026-12-18, 2026-12-19 and 2026-12-22`.
- A host fact used in a row's Reason is cited to the page, never stated from memory.

## 2. The surfaces by host, and the user level

| Host or format | Surfaces to enumerate | Doc page (read 2026-12-18) |
|---|---|---|
| Claude Code plugin | manifest `.claude-plugin/plugin.json` (optional); `skills/<name>/SKILL.md`; `commands/` (flat, legacy; the page prefers `skills/`); `agents/`; `hooks/hooks.json`; `.mcp.json`; `.lsp.json`; `output-styles/`; `workflows/`; `themes/`; `monitors/monitors.json`; `bin/` (on the shell's path while the plugin is enabled); manifest-only `userConfig`, `channels`, `dependencies`. A plugin's root `CLAUDE.md` is not loaded as context | code.claude.com/docs/en/plugins-reference |
| Claude Code project | `CLAUDE.md` and `CLAUDE.local.md` up the tree, nested ones loaded on demand; `.claude/rules/*.md` (path-scoped); `.claude/settings.json` and `.claude/settings.local.json` (hooks, permissions, env); `.mcp.json`; `.claude/skills/`; `.claude/agents/` | code.claude.com/docs/en/memory; code.claude.com/docs/en/permissions |
| AGENTS.md (open format) | `AGENTS.md` at any depth; the closest one takes precedence | agents.md |
| Codex | `AGENTS.override.md` or `AGENTS.md` per folder from the root down to the working folder, with fallback names; at most one file per folder; concatenated root down, 32 KiB by default (`project_doc_max_bytes`); `.codex/rules/*.rules` (*settings*: command rules, Starlark `prefix_rule()` calls that allow, prompt for or forbid a command prefix run outside the sandbox; a project's rules load only when its `.codex/` layer is trusted); skills, hooks and sub-agents have pages of their own, not read on that date | learn.chatgpt.com/docs/agent-configuration/agents-md (moved from developers.openai.com/codex/guides/agents-md); learn.chatgpt.com/docs/agent-configuration/rules (read 2026-12-22; moved from developers.openai.com/codex/rules) |
| Cursor | `.cursor/rules/*.mdc` with `description`, `globs`, `alwaysApply`; four rule types (always, intelligently, to specific files, manually); user and team rules outside the repository; `AGENTS.md` | docs.grok.com/build/agents-window/rules (where the Cursor rules page redirected on that date) |
| GitHub Copilot | `.github/copilot-instructions.md`; `.github/instructions/*.instructions.md` with `applyTo`; `AGENTS.md` at any depth; a root `CLAUDE.md` or `GEMINI.md`; agent skills | docs.github.com, the page "Adding repository custom instructions for GitHub Copilot" |
| Agent Skills (open format) | `SKILL.md` with `name` and `description` (required), `license`, `compatibility`, `metadata`, `allowed-tools` (experimental); `scripts/`, `references/`, `assets/` | agentskills.io/specification |
| Gemini CLI | `GEMINI.md` (global, the workspace and its parents); `context.fileName` may name `AGENTS.md`; extensions, custom commands, skills and hooks have pages of their own, not read on that date. The page said the tool was replaced by another CLI on 2026-06-18 (not confirmed on a second page) | geminicli.com/docs/cli/gemini-md |
| Kiro | `.kiro/steering/*.md` with inclusion always, by file match, or manual; `AGENTS.md` always included; hooks and specs not read on that date (read through a search summary) | kiro.dev/docs/steering |

Not read on that date, so not in the table: Windsurf, Cline, Aider, and the Codex, Gemini and
Kiro pages named "not read" above. A source that uses one of them gets its surfaces from that
host's current page, or from the sweep of section 4.

**A plugin's manifest first.** A manifest can move a component away from its default folder or
hold it inline (its component keys include `skills`, `commands`, `agents`, `hooks`,
`mcpServers`, `outputStyles` and `lspServers`), so read it before the census: each path or
inline block it names is a census row of its own, and a zero beside a default folder then means
"not there", not "moved".

**The user level** (read 2026-12-19): where each host keeps a person's own configuration, the
paths relative to the home folder. A copy of a user-level folder keeps these paths (source-kinds.md,
section 3), so the census patterns of section 4 match it. A file marked *settings*
holds hook, MCP or command-rule bindings and values: from any local folder it is never
copied, only read into `bindings.md`.

| Host or format | User level | Doc page (read 2026-12-19) |
|---|---|---|
| Claude Code | `.claude/CLAUDE.md`; `.claude/rules/`; `.claude/skills/`; `.claude/agents/`; `.claude/commands/`; `.claude/settings.json` (*settings*: hooks, permissions, env, `enabledPlugins`); `.claude.json` (*settings*: user and per-project MCP servers, beside account details); a project's `CLAUDE.local.md` and `.claude/settings.local.json` (*settings*) are personal too. Not the harness: `.claude/projects/` (transcripts and memory), `.claude/plugins/` (installed plugins), backups and caches | code.claude.com/docs/en/settings; .../memory; .../mcp; .../skills; .../sub-agents |
| Codex | `.codex/AGENTS.md` or `.codex/AGENTS.override.md`; `.codex/config.toml` (*settings*: MCP servers); `.codex/rules/*.rules` (*settings*: command rules, where the host writes each command the person allowed in its terminal interface; read as counts only, never a word) | learn.chatgpt.com/docs/agent-configuration/agents-md; developers.openai.com/codex/config-basic; learn.chatgpt.com/docs/agent-configuration/rules (read 2026-12-22) |
| Gemini CLI | `.gemini/GEMINI.md`; `.gemini/settings.json` (*settings*). Not the harness: `.gemini/tmp/` (history) | geminicli.com/docs/cli/gemini-md; geminicli.com/docs/reference/configuration |
| Kiro | `.kiro/steering/`; `.kiro/settings/mcp.json` (*settings*). Not the harness: `.kiro/secrets.json` (a credential file, never copied) | kiro.dev/docs/steering; kiro.dev/docs/mcp/configuration |
| Cursor | user rules live in the app's settings, not in files: listed unread with that reason | the rules page still redirected elsewhere on 2026-12-19 |
| GitHub Copilot | personal instructions live in the GitHub account, not in files: listed unread with that reason | docs.github.com, the page "Adding personal custom instructions for GitHub Copilot" |
| AGENTS.md, Agent Skills | none of their own: each host above places them | as above |

## 3. Surfaces of every repository

Whatever its host, a source also carries mechanisms here, each with its carrier from
[taxonomy.md](taxonomy.md):

| Surface | Where | Carrier |
|---|---|---|
| CI | `.github/workflows/`, other CI configuration | `ci` |
| Scripts | `scripts/`, `bin/`, `tools/`, a package manifest's script entries | `script` |
| Tests and evals | `tests/`, `test/`, `evals/`, files named for a test | `test` |
| Configuration | package manifests, settings files, editor and lint configuration | `config` |
| Program code | `src/`, `lib/`, the packages the README names | `code` |
| Docs and design records | `README*`, `docs/`, design or decision records | `doc` |
| History | `CHANGELOG*`, release notes, reverts, removed files, the commit log | `history` |

A package manifest's install-time scripts run when someone installs the source: one more
reason the source is never installed ([source-kinds.md](source-kinds.md), section 5).

## 4. Taking the census: every file once

**The denominator** is the list of every file of the source, one path a line, each once, in
`<tmp>/census/all.txt` (first `mkdir -p "<tmp>/census"`):

| Source | `<tmp>/census/all.txt` from |
|---|---|
| a clone | `git -C "<tmp>/src" ls-files > "<tmp>/census/all.txt"` |
| a harness | every file its listing found, copied or not, each harness's: `cat "<tmp>/lists"/harness-*/listed.txt > "<tmp>/census/all.txt"` |
| a team's configuration | each scope's listing, its label in front (the command below) |
| a release window | the files the window added, changed or renamed: `git -C "<tmp>/src" diff --name-only --diff-filter=ACMR "<old pin>" "<new pin>" > "<tmp>/census/all.txt"`; a file it removed has no census row, only a lesson |

```sh
# census denominator, a team's configuration
mkdir -p "<tmp>/census" && : > "<tmp>/census/all.txt"
if [ -f "<tmp>/lists/project/listed.txt" ]; then sed -e 's|^|project/|' "<tmp>/lists/project/listed.txt" >> "<tmp>/census/all.txt"; fi
if [ -f "<tmp>/lists/user/listed.txt" ]; then sed -e 's|^|user/|' "<tmp>/lists/user/listed.txt" >> "<tmp>/census/all.txt"; fi
if [ -f "<tmp>/lists/personal/listed.txt" ]; then sed -e 's|^|user/project/|' "<tmp>/lists/personal/listed.txt" >> "<tmp>/census/all.txt"; fi
```

**The rows, in this order; the first that matches a path takes the file.** The patterns are
extended regular expressions over the path; `(^|/)` means at any depth. Adjust a pattern to the
source's layout when it needs it (a manifest that moved a component, a host not listed) and
print the pattern used; keep the order and the last row.

| No. | Row | Pattern | Carrier | Agent config |
|---|---|---|---|---|
| 01 | vendored | `(^\|/)(vendor\|node_modules\|third_party)/` | `code` | |
| 02 | generated | `(^\|/)[^/]*\.lock$\|(^\|/)(package-lock\.json\|pnpm-lock\.yaml\|yarn\.lock)$\|(^\|/)(dist\|build)/` | `config` | |
| 03 | skills (a skill takes its whole folder) | `(^\|/)skills/\|(^\|/)SKILL\.md$` | `skill` | yes |
| 04 | instruction files | `(^\|/)(AGENTS(\.override)?\|CLAUDE(\.local)?\|GEMINI)\.md$\|(^\|/)\.github/copilot-instructions\.md$` | `instruction-file` | yes |
| 05 | rule files | `(^\|/)\.(claude\|cursor)/rules/\|(^\|/)\.github/instructions/\|(^\|/)\.kiro/steering/\|(^\|/)\.cursorrules$` | `rule-file` | yes |
| 06 | agents | `(^\|/)\.(claude\|github\|codex\|gemini\|kiro)/agents/\|(^\|/)agents/[^/]+\.md$` | `agent` | yes |
| 07 | commands | `(^\|/)\.(claude\|gemini\|codex)/(commands\|prompts)/\|(^\|/)\.github/prompts/\|(^\|/)commands/[^/]+\.(md\|toml)$` | `command` | yes |
| 08 | hooks | `(^\|/)hooks/\|(^\|/)hooks\.json$` | `hook` | yes |
| 09 | MCP and LSP | `(^\|/)\.?mcp\.json$\|(^\|/)\.lsp\.json$` | `mcp` | yes (*settings*) |
| 10 | host settings and plugin manifests | `(^\|/)\.claude/settings(\.local)?\.json$\|(^\|/)\.claude\.json$\|(^\|/)\.codex/config\.toml$\|(^\|/)\.codex/rules/.+\.rules$\|(^\|/)\.gemini/settings\.json$\|(^\|/)\.kiro/settings/\|(^\|/)\.[a-z]+-plugin/` | `config` | yes (*settings*) |
| 11 | CI | `(^\|/)\.github/workflows/\|(^\|/)\.gitlab-ci\.yml$\|(^\|/)\.circleci/\|(^\|/)Jenkinsfile$` | `ci` | |
| 12 | history | `(^\|/)(CHANGELOG\|CHANGES\|HISTORY\|RELEASE[-_]?NOTES)[^/]*$` | `history` | |
| 13 | tests and evals | `(^\|/)(tests?\|evals?\|__tests__)/\|(^\|/)test_[^/]+$\|(^\|/)[^/]+(_test\|\.test\|\.spec)\.[^/]+$` | `test` | |
| 14 | scripts | `(^\|/)(scripts\|bin\|tools)/\|(^\|/)(Makefile\|justfile)$` | `script` | |
| 15 | docs and design records | `(^\|/)docs?/\|(^\|/)(README\|CONTRIBUTING\|SECURITY)[^/]*$\|(^\|/)(adr\|decisions)/` | `doc` | |
| 16 | configuration | `(^\|/)[^/]+\.(toml\|ya?ml\|json\|ini\|cfg)$\|(^\|/)\.[^/]+rc$` | `config` | |
| 17 | program code | `(^\|/)(src\|lib\|pkg\|cmd\|internal\|app)/\|\.(py\|ts\|js\|go\|rs\|java\|rb\|cs\|kt\|swift\|c\|cpp\|h)$` | `code` | |
| 99 | rest | every file no row took | per file | |

In a table cell `\|` stands for `|`; write the patterns with a plain `|`. The acquisition
program (`scripts/acquire_local.py`) carries rows 03 to 17, which a test keeps equal to this
table: rows 03 to 10 choose onboarding's project files, and each scope's copy rows what it copies.
From any local folder only Markdown and plain text on a copy row is copied: the files of rows 09
and 10 (*settings*), every hook, MCP or LSP definition file, each file a plugin manifest names,
and every script, code or structured file are never copied. They are counted in their rows all
the same; a definition is read only through `bindings.md`, the rest is listed in `skipped.txt`
(source-kinds.md, section 3). The program matches a harness's copy rows on its paths below the
harness folder, while `listed.txt` keeps the folder's name in front, so a harness named as a row's
folder (`tools`, `src`, `docs`) falls whole into that row here and nowhere in the copy: read such
a census row with `copy.txt` beside it.

**The commands**, once per row in table order, then the rest:

```sh
# census rows
mkdir -p "<tmp>/census" && cp "<tmp>/census/all.txt" "<tmp>/census/left.txt"
grep -E '<pattern of the row>' "<tmp>/census/left.txt" > "<tmp>/census/<No.>-<row>.txt"
grep -v -x -F -f "<tmp>/census/<No.>-<row>.txt" "<tmp>/census/left.txt" > "<tmp>/census/next.txt"
mv "<tmp>/census/next.txt" "<tmp>/census/left.txt"
mv "<tmp>/census/left.txt" "<tmp>/census/99-rest.txt"
wc -l "<tmp>/census/"[0-9]*.txt "<tmp>/census/all.txt"
cat "<tmp>/census/"[0-9]*.txt | LC_ALL=C sort | uniq -d | wc -l
```

The second to fourth lines run once per row, in table order; the fifth after the last. The row
files' line counts add up to `all.txt`'s, and the last command prints `0`: every file is in
exactly one row.

**The sweep for what no row named.** List the files of `rest` whose path names agent
configuration, and give each a row it belongs to, the pattern widened and printed, or leave it in
`rest` with why:

```sh
grep -i -E '(agent|claude|gemini|copilot|cursor|kiro|skill|rule|mcp|hook|prompt|instruction|steering|settings|config)' "<tmp>/census/99-rest.txt"
```

**A text source** has no files to count. Its census is the list of practices the text
describes, each with the claims it rests on, tagged `observed`, `measured by the author`,
`quoted from elsewhere` or `asserted`.

## 5. The census table in map.md

```markdown
| No. | Row | Pattern searched | Carrier | Found | To read | Unread, and why |
|---|---|---|---|---|---|---|
| 01 | vendored | (^\|/)(vendor\|node_modules\|third_party)/ | code | 212 | 0 | 212: third-party code the source did not write |
| 03 | skills | (^\|/)skills/\|(^\|/)SKILL\.md$ | skill | 41 | 41 | |
| 05 | rule files | (^\|/)\.(claude\|cursor)/rules/\|... | rule-file | 0 | 0 | |
| ... | (every other row of section 4, a zero included) | | | | | |
| 99 | rest | every file no row took | (per file) | 3 | 1 | 2: images, excluded from the scan |
| all | git ls-files | | | 1180 | 966 | 214 |
```

- **Pattern searched** writes each `|` of the pattern as `\|`, as above, so the cell stays one
  cell; the command line takes the plain `|`.
- **Found** is the line count of the row's file, written after the command ran, never from
  memory; every row of section 4 gets a line, a zero included, so "searched, none" reads apart
  from "not searched".
- **To read plus Unread equals Found** in every row, and the `all` line's Found equals the
  denominator. To read is what the area files will cover: the partition's file sets add up to the
  `all` line's To read (SKILL.md, Step 5). For a local folder, To read is `copy.txt` less
  `skipped.txt`, and each settings file for which `bindings.md` prints a line of another kind than
  `unread`; an `unread` line beside it (one statement of a rules file, one hook entry) is named in
  the Unread cell and not counted. Unread is `left-out.txt`, `skipped.txt` and each settings file
  whose only lines are `unread`.
- **Unread** says why for every file left out: binary, vendored, generated, a `skipped:` or
  `excluded:` line of the hidden-text scan, a surface no reader's time covers. An unread file is
  named in the plan's limits; it is never silently dropped.

**The surface classes, under the census.** The census also names the surfaces through which the
source builds, tests, releases and ships itself, each by the rows and places that hold it, so the
target's own CI, release and tooling get judged against them: prior-art-review's pilot maps each
class to the target's counterpart in the map's `## Target in the source's role`. A file may serve
two classes (a release workflow is CI and release); the census still counts it once.

| Class | Census rows of section 4, and where else |
|---|---|
| CI | 11 |
| release | 12 (changelog, release notes); the release and publish workflows among 11's files; in 10 and 16, the files that set the version or what is published (a package or plugin manifest, release tool configuration such as `.releaserc*`, `.goreleaser.yml`, `release-please-config.json`, `.changeset/`); the tags, `git -C "<tmp>/src" tag --list` |
| install and distribution | in 10 and 16, the package, plugin and marketplace manifests; in 14, the install scripts; in 15, the README's install section |
| tests | 13 |
| docs | 15 |
| config | 16 but the manifests above; 02's lock files; 09 and 10 where they configure the source's own hosts |

```markdown
| Class | Rows used | Found | Paths |
|---|---|---|---|
| CI | 11 | 4 | .github/workflows/ci.yml; .github/workflows/release.yml; ... |
| release | 11, 12, 16, tags | 3 files, 0 tags | .github/workflows/release.yml; CHANGELOG.md; package.json |
| install and distribution | 14, 15, 16 | 3 | scripts/install.sh; package.json; README.md (its install section) |
| tests | 13 | 0 | |
| docs | 15 | 9 | README.md; docs/usage.md; ... |
| config | 02, 16 | 6 | package-lock.json; tsconfig.json; ... |
```

One line a class, all six, with a zero where the source has none, so "searched, none" reads
apart from "not searched"; Found comes from the row files' counts, never from memory. A local
folder has no tags, because its history is never read; a text source has no files, so its classes
stay empty with that reason. The history of the CI and release files is read for the timeline
([area-protocol.md](area-protocol.md), section 5).
