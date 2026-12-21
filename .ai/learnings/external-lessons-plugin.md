## Architecture Decisions

### [2026-12-21] The verdict bar decided how much an outside-source analysis built more than the source did, so account for every practice separately from deciding what to build
- **Context**: external-lessons-plugin: the design read the earlier hand-made analyses of outside sources to choose how the plugin's verdicts feed its plan.
- **Finding**: analyses that required "a measured kit problem" before building built 0 to 6 items from 14 to 20 verdicts each, and the person deciding twice overrode a recommended subset to take every suggestion; schemes that routed every item first and let a later measurement close the weak ones lost nothing. A taxonomy "validated" by the reader who used it as working rules is circular evidence.
- **Impact**: keep "account for every source practice" (one cited row each) apart from "decide what to build", and let measurement close weak items after the reviewing person has chosen the scope. Call a taxonomy "usable", not "sufficient", until a second reader agrees.
- **Category**: architecture
- **Entity**: LAK-S044
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/SKILL.md
- **Scope**: durable

## Common Pitfalls

### [2026-12-21] A typed backslash-u escape in a Write or Edit call reaches the file as the character itself, and every gate stays green until the whole-surface content-safety test or `cat -v` shows it
- **Context**: external-lessons-plugin: builders and fix rounds across the pack's units typed examples of hidden characters into scripts, tests and Markdown.
- **Finding**: the Write and Edit tools decode a backslash, the letter u and four hex digits into the character, in code, in Markdown prose and in code spans (a zero-width space, U+202E, U+2028, even visible dashes); an escape with eight hex digits stayed text. One round put 13 invisible characters into two scripts and a commit already picked, and no gate but the whole-surface test noticed.
- **Impact**: build such characters with `chr()` in the code that needs them, write an example in prose as "a backslash-u escape", and read the bytes (`cat -v`) after any edit that typed one. A test that fails on any hidden character in a shipped file is the seam.
- **Category**: pitfall
- **Entity**: cc:Write
- **Home**: agents-rule
- **Enforce-via**: test
- **Verify-at**: tests/test_content_safety.py
- **Scope**: durable

### [2026-12-21] `str.splitlines()` and `str.strip()` read more line breaks and blanks than an editor or a renderer, and `Path.resolve()` raises on a symlink loop
- **Context**: external-lessons-plugin: the readers of the catalogue and the score tables, reviewed over several rounds.
- **Finding**: `splitlines()` also splits on U+2028, NEL, form feed, VT and the file separators, and `strip()` calls U+00A0 and U+3000 blank, so a checker's row numbers drift from the editor's and the renderer's. On Python 3.11 `Path.resolve()` raises on a symlink loop and `is_file()` on ENAMETOOLONG, so a checker that resolves citations into an untrusted tree dies with a traceback instead of exit 1 ("problems").
- **Impact**: split a list that one tool writes line by line and another reads the same way in both (`newline=""` and `split("\n")`, or NUL-separated lists), call a line blank with `[ \t]*`, and catch both resolution errors to exit 2.
- **Category**: pitfall
- **Entity**: LAK-S046
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] An unregistered pack is invisible to both kit gates, and Core's restamp after a registration is caught only by `publish-check`
- **Context**: external-lessons-plugin: the first integrated tree of the new pack, and the survey of how the kit registers a pack.
- **Finding**: `audit-skills --fail-on major` walks the registered packs, so a new folder gives exit 0 with no audit, and `publish-check` passes with the pack outside its payload; only `test_registry_ids` and `test_content_safety` notice the folder. Leaving out Core's restamp after a registration passes every test (263 passed) and fails only `publish-check`, so a builder who runs pytest alone ships a Core change that installed copies never see.
- **Impact**: read the audit's folder list before reading a 0 as a pass, and expect the first integrated tree of a new pack to fail `publish-check` until the restamp, the batch's last commit, lands.
- **Category**: pitfall
- **Entity**: LAK-C004, LAK-C005
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: tests/test_registry_ids.py
- **Scope**: durable

### [2026-12-21] A pack with scripts needs its folder in the basedpyright `include`, and the registration unit owns that edit
- **Context**: external-lessons-plugin: the design listed `pyproject.toml` under "Files NOT to modify", and three builders of script-carrying skills each found it independently.
- **Finding**: `tests/test_type_check_surface.py` puts every tracked Python file in checked, excluded or exempt, and a new pack's scripts fall in no class until `pyproject.toml` names the pack's `skills` folder, so such a design cannot add a script-carrying pack. basedpyright given files by path checks them even before the root exists and still applies the strict mode, so a builder can show a script clean early.
- **Impact**: a registration task lists the `pyproject.toml` edit, and a design that adds scripts never lists that file as untouchable.
- **Category**: pitfall
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: test
- **Verify-at**: tests/test_type_check_surface.py
- **Scope**: durable

### [2026-12-21] Builders in a worktree have no review-weight start record, so every stop computes as full
- **Context**: external-lessons-plugin: two builders closed their units in worktrees created after the coordinator's start line.
- **Finding**: `review_weight.py check` needs `--slug` and exits 2 ("no start record") for a builder started without one; without `--slug` it fails on arguments and also prints full, which hides the reason.
- **Impact**: record a start per slug before the builders begin, or every builder close runs the full review whether it is light or not.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/review_weight.py
- **Scope**: durable

### [2026-12-21] `cite-check` reads a fixture's synthetic `path:line` cells as the document's own citations
- **Context**: external-lessons-plugin: the plan-critic run on one test-cases file.
- **Finding**: the file produced 18 false findings from `path:line` cells inside fixture tables and literal lists. The check skips fences.
- **Impact**: fence a fixture's tables and literal lists, and give fixture files no extension.
- **Category**: pitfall
- **Entity**: LAK-C011
- **Home**: skill:plan-critic
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cite_check.py
- **Scope**: durable

### [2026-12-21] A CI job that never gates verifies nothing, so a requirement marked "automated" on it is verified only when someone reads its cells
- **Context**: external-lessons-plugin: the verification plan assigned "passes on Windows" to the portability job.
- **Finding**: the portability job runs with `continue-on-error: true`, so its red cells block no merge and a requirement that cites it as "automated" has no gate behind it.
- **Impact**: mark such a requirement observability or manual, or read the cells at release.
- **Category**: pitfall
- **Entity**: LAK-S005
- **Home**: skill:test-planner
- **Enforce-via**: prose
- **Verify-at**: .github/workflows/ci.yaml
- **Scope**: durable

### [2026-12-21] A name check after `cd "${VAR}"` is not a folder check, because an unset variable makes the `cd` a silent no-op
- **Context**: external-lessons-plugin: the guard that stops a printed script line unless the working folder is the skill's own.
- **Finding**: with the variable unset, `cd "${VAR}"` exits 0 and stays put in sh, zsh and bash, and any working folder can hold a `SKILL.md` of the same name, so a `grep -q '^name: x$' SKILL.md` passes there (13 of 25 lines got past it before the fix, 0 after). Writing `cd "${VAR}/"` lands the unset case in `/`, where no source can write; a sibling form `${CLAUDE_SKILL_DIR}/../<skill>` fails at the `cd` for the same reason. Claude Code fills `${CLAUDE_SKILL_DIR}` by the literal pattern `${CLAUDE_SKILL_DIR}`, so a guard inside the braces (`${VAR:?}`) is never substituted and stops every run; an earlier round's advice to use it was wrong.
- **Impact**: guard the substituted text from outside the braces. Because `cd` into the skill folder makes every path argument absolute-only, each script must refuse a relative path (a scanner given `.` would scan the skill and report clean).
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S044
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/SKILL.md
- **Scope**: durable

### [2026-12-21] Compare folders by identity with every spelling of both sides: `cd -P` and `pwd -P` do not fold letter case under bash, and `mktemp` on macOS ignores `TMPDIR`
- **Context**: external-lessons-plugin: the environment check that stops a run when a folder of the source is on the search path or is the active environment.
- **Finding**: a text comparison passes for a folder spelled in another case on a case-insensitive volume (zsh prints the stored case, bash does not). `uv venv` and `python -m venv` write the folder as given, so a venv made through a link carries a spelling the session never prints. On macOS `mktemp` takes its folder from `confstr`, not `TMPDIR`; a cleanup fired at the path a test plants (`/var`) is not the path the producing program prints (`/private/var`); and `cd -P ""` and `dirname ""` both resolve to the session's own folder, so a path guard needs a probe where its producing program fails. Walking each path up with `[ a -ef b ]` and `<path>/..` gives identity and the physical parent with no `cd`: the kernel resolves links, `..`, `//`, letter case on a case-blind disk, Unicode normalisation (NFD against NFC) and the macOS Data-volume firmlink (`/System/Volumes/Data/...`), of which bash's `cd -P` and `pwd -P` resolve the first three and keep the last three as typed. The firmlink spelling, which no review had listed, was a gap of the earlier text comparison, and a text comparison kept beside an identity check brings the spelling problem back.
- **Impact**: compare with `-ef` or fold the case; resolve each candidate (`VIRTUAL_ENV`, `CONDA_PREFIX`, every `PATH` entry) by identity, with `cd ... && pwd -P` or, better, a form that changes no folder (the pack's later check compares by identity and never changes folder, which also keeps a profile's `cd` hook out of it); build at least one probe world where only the venv goes through the link; fake the temporary area with a wrapper first on `PATH`; fire spellings nobody listed as well as the findings' own.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S044
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/SKILL.md
- **Scope**: durable

### [2026-12-21] A shell guard inherits the session's profile, `PATH` quirks and zsh/bash differences
- **Context**: external-lessons-plugin: the same environment check, fired in bash, zsh and sh by later review rounds.
- **Finding**: a `cd` function or a zsh `chpwd` hook runs on each call and its output lands in the captured path. Bash takes programs from a `~`-led `PATH` entry (zsh does not), a relative or empty entry names the session's folder, and an empty `VIRTUAL_ENV` must not become one. `IFS=:; for p in $PATH` does not split in zsh, and in zsh a variable named `path` is `PATH`. macOS's `sh` is bash and reads a `~`-led entry as bash does; dash, the usual `sh` on Linux, does not.
- **Impact**: prefer a guard that changes no folder, so no `cd` hook runs; where it must change folder, unset the hooks first (`unset -f cd chpwd; chpwd_functions=`), write `\cd`, fire the guard in a shell with a hook and not only with `-f`, split `PATH` with a `while` over `${rest%%:*}` and `${rest#*:}`, and let a guard that judges the programs on `PATH` use shell built-ins only (`case ":${PATH}:" in ...`) so it runs no program a hostile `PATH` replaces. Plant every shell the text names and one it does not (dash beside sh).
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/SKILL.md
- **Scope**: durable

### [2026-12-21] "First command" must hold in the outermost run and at every way into it, including a resume
- **Context**: external-lessons-plugin: the environment check placed first in one section of the workflow.
- **Finding**: the check still ran after a step the outer workflow ran earlier (`date`, `grep`, `git`, a slug search), and the `--resume` and re-acquisition entries have their own first commands. A resume's guard also has to check what the run's record names (its source folder), not only where the new session happens to be.
- **Impact**: place the guard at the first command of the whole run, test the order by running the printed fences in print order up to the guard with a probe for every `PATH` program, and probe each documented entry with the planted environment.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Home**: skill:prior-art-review
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md
- **Scope**: durable

### [2026-12-21] A deletion guard built from a `case` pattern also matches a traversal path, so fire it at a traversal plant and at the real recorded paths
- **Context**: external-lessons-plugin: the cleanup step that removes the run's temporary folder.
- **Finding**: a `case` pattern's `*` matches `/`, so `"$T"/tmp.*) rm -rf` also matched `$T/tmp.x/..` and deleted the temporary area. Refusing `tmp.*/*` first fixed that but also refused every legitimate nested path the workflow records.
- **Impact**: fire a deletion guard at a traversal plant before it ships and at the exact paths the workflow writes, with `echo` in place of `rm` for every plant but a throwaway folder.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md
- **Scope**: durable

### [2026-12-21] `uv run --no-project` is not an isolated interpreter, and `python -I` does not keep an active environment out
- **Context**: external-lessons-plugin: the printed script lines of the pack's skills were reworked in five rounds (`env -u VIRTUAL_ENV`, `--isolated`, `--python <ver> --no-config`, `python -I`, `python -I -S` with the variables unset), each shown insufficient by the next round's readers.
- **Finding**: uv takes the interpreter from `VIRTUAL_ENV` and `CONDA_PREFIX`, honours `UV_PYTHON`, a `.python-version` (a path there is run) and the folder's `.venv`, and runs each new interpreter once with `site`, so its `.pth` files load whatever flags the line carries. `python -I` drops environment variables and the per-user site folder but not an activated environment's `.pth` files (`-I -B -c` fired a planted one, `-I -S -B -c` did not), and `PYTHONPATH` reaches the interpreter before the standard library. `env -i PATH="$PATH"` is no allowlist either: with no uv-managed Python, uv takes the first `python3` on the path, which an activated environment puts first (25 of 25 lines fired).
- **Impact**: read the principle, not one flag set, and plant an activated venv and a conda environment, unset each variable alone, give each plant a control with the option removed, and keep "no uv-managed Python" as its own probe world. The shipped form is whatever the Prior Art pack's SKILL.md prints at the branch tip.
- **Category**: pitfall
- **Entity**: LAK-S044, cc:Bash
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py
- **Scope**: durable

### [2026-12-21] A printed `uv run --no-project python` line lets uv choose the interpreter, so an old `python3` fails a guard script at import with exit 1, which reads as "problems found"
- **Context**: external-lessons-plugin: the checker scripts of the pack, run from a skill folder outside any repository.
- **Finding**: where uv never installed a Python, uv takes the first `python3` on `PATH` (the macOS Command Line Tools one is 3.9.6), and module-level syntax of 3.10 then fails at import, outside `main`'s catch-all, and exits 1, which a guard's contract reads as "problems found". A version stop placed after `from __future__ import annotations` cannot stop 3.6, works only while every file still compiles on the old interpreter, and needs a `noqa: UP036` with its reason.
- **Impact**: put the version stop at the top of every guard script, or ask uv for the version in the printed line; run a printed uv line from a copy of the skill outside any repository (inside the checkout uv finds the checkout's `.python-version` or venv); and put a script loaded with `importlib` in `sys.modules` before `exec_module` when its dataclasses sit under `from __future__ import annotations`.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] A strict table reader that finds tables by their first visible character or first line of a `|` run silently ignores tables a renderer shows
- **Context**: external-lessons-plugin: the catalogue checker and the score reader, over five rounds of blind readers.
- **Finding**: finding a table by its first visible character misses a `|` behind a zero-width space; taking the first line of each `|` run as a header turns any interruption (a blank line, a comment, a wrapped last cell, a row without its leading pipe) into a silently ignored "other table"; a pipe-less row right after a table is still a row in GFM; a table written without outer pipes is still a table. The cheap exact signal that a renderer saw a table is the delimiter row (cells all `:?-+:?`), and a "two `|` a line" rule is really a three-column rule. Only a lost denominator row raised a score with no message. A reader that normalises invisible characters for detection and hands the normalised text to resolution lets the hidden character through.
- **Impact**: fire a planted split table, a lost row (matched and unmatched) and a lost denominator row at every table checker, key detection on the delimiter row, and never hand normalised text to resolution.
- **Category**: pitfall
- **Entity**: LAK-S046
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] A fence or container rule that fails closed line by line can fail open across lines, and per-shape patches kept opening new shapes
- **Context**: external-lessons-plugin: the same readers, in the later review rounds and the final readers.
- **Finding**: ending a fence early reads more lines, but the renderer's real closing line then opens a fence for the reader and hides the next table; a fence opened in a list item ends with the item, so "the region's own nesting" is not the first line's indentation. A backstop built from a second, simpler reading shares that reading's blind spots wherever both start from the same wrong line, and one that borrows the main reading's "this line ends a table" list inherits its gaps. HTML starts a block only under conditions 1 to 6 or as a lone tag, and `<!-->` is a whole comment.
- **Impact**: derive terminators from the renderer's rules and list every table a run reads, not only those a finder looks up. Close the class with an invariant that shares none of the reading's state (every table-shaped line is placed, else a problem), or track both readings and skip a line only when every reading hides it; a pre-score grep for a known odd layout lets the numbers be used while the fix waits.
- **Category**: pitfall
- **Entity**: LAK-S046
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] A strict reading ported from prose drops what the code decides, so port from the code and make a "buildable from this alone" contract list every class it names
- **Context**: external-lessons-plugin: the shared strict-reading text of the pack, ported to a second script.
- **Finding**: the prose left out the block-start list, the header-only run's position rule, the closing fence's indent and `<!-->`, so a port built from the text alone diverged from the checker. An undefined "block start" is where a port fails open.
- **Impact**: port from the code with the text as the index, pin each point with a test, and make a contract that says "a script can be built from it alone" enumerate every class it names.
- **Category**: pitfall
- **Entity**: LAK-S046
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/rescan-compare/scripts/score_rescan.py
- **Scope**: durable

### [2026-12-21] A gate that checks a sentinel, a total or an empty set passes the wrong things
- **Context**: external-lessons-plugin: the checker contracts of the fit and plan skills, and the claim check.
- **Finding**: a sentinel check passes every other wrong value; a count check compares totals, so a cut that removed the wrong section passes; and "every row is have or better" holds of no rows, so an empty set derived "replace" (a requirement's quantifier read against the verdict rules can name an empty set, which makes a claim check check nothing). A spec's consequence rule ("drop the claim digit to 3") had no effect because another rule accepts A to D with any digit.
- **Impact**: compare each value with the set it must belong to and plant a blank and a foreign value beside the sentinel; compare sorted number lists, not totals; and fire a spec's consequence rule at the checker before writing it into a skill.
- **Category**: pitfall
- **Entity**: LAK-S046
- **Home**: skill:practice-fit
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] An allowlist copy must resolve and contain every path, and every program that opens a listed path needs the check
- **Context**: external-lessons-plugin: the program that copies a local folder's Markdown for the readers, and its review rounds.
- **Finding**: a copy that keeps links (`cp -P`, `find -type l`) carried a credential file and a linked skill folder's `.env`; one that writes `join(<to>, path)` opened the source for writing and emptied it when a line break in a name made the second path absolute; and the sibling program that reads the same list needs the same check, since `realpath` in one does not cover the other. A case-insensitive grep beside a case-sensitive one let an upper-case host file through, `git ls-files` quotes non-ASCII names unless given `-c core.quotePath=false`, and deduplicating by `(st_dev, st_ino)` fails where ids are not unique (Python 3.11 on ReFS), turning a collision into an unread file.
- **Impact**: resolve and contain every path at the call that opens it, give pattern files that must agree the same flags, read names with `core.quotePath=false`, and never deduplicate by device and inode alone.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py
- **Scope**: durable

### [2026-12-21] A frontmatter reducer must cut where the host cuts, and a YAML line-shape deny list cannot stand in for a parser
- **Context**: external-lessons-plugin: the copy program keeps only a skill's name and description from its frontmatter.
- **Finding**: the host's `\r?\n---` needs a line feed of its own, so `---` right after the opener is inside the host's frontmatter, and a lone carriage return (a YAML line break) closed the copy's frontmatter while the host read on. Anchors, aliases, tags, escaped and explicit keys, indented roots and flow text continued at the key's indent each carry a live `hooks` or `mcpServers` value past line patterns. A byte-level reducer copied a UTF-16 file whole, and a bracket count that ignores ` #` misreads YAML flows, because a comment can hide the closing bracket.
- **Impact**: allow known lines and refuse the rest, fail closed on any YAML feature outside a plain subset, test with a real YAML parser on files cut with the host's own regex, and decide the encoding once, at the allowlist, refusing what is not UTF-8.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py
- **Scope**: durable

### [2026-12-21] Route configuration by content and folder, not by one file name, and print `unread` for a shape the parser does not know
- **Context**: external-lessons-plugin: the census of a harness's hook and MCP bindings, in a copy that records names only.
- **Finding**: hook and MCP bindings live under many names (a manifest's own path, `*.kiro.hook`, a flat `hooks.json`, `hooks.json.bak`, `.mcp.json.example`, a file with no extension) and in the frontmatter of skill and agent files (`mcp-servers` in one host, `mcpServers` in another). A parser that reads one host's shape returns an empty list for another's, and an allowlist of inert keys survives the next host where a deny list does not. A path prefix that carries the source's own name (a harness named `tools`) takes part in every pattern match. A bindings row whose name is `-` is either a redacted name or a manifest's `in <path>` pointer, told apart by the Detail column.
- **Impact**: print `unread` for an unknown shape and for a file with nothing found, so the census counts it; match rules against the path below the root; and plant config-shaped text in each format a team writes (strict JSON, JSONC, JSON5, env-only settings).
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/references/host-surfaces.md
- **Scope**: durable

### [2026-12-21] A local git folder is not safe to read as a clone, and a history clone is a second unfiltered copy
- **Context**: external-lessons-plugin: the acquisition step for a source that is a local repository.
- **Finding**: a repository's own `.git/config` runs commands on `git status` and `git grep` (`core.fsmonitor`) and on `git log -p` and `show` (`textconv`) even with `-c core.fsmonitor= -c core.hooksPath=/dev/null` on the command line; only a fresh `git clone --no-local`, whose config the run wrote, is safe, and the same flags given to `git clone -c` persist into it. A copy of a local git folder carries its `.git/config`. A names-only design must also cover what readers run in the history clone: `git show` of a revert prints the reverted configuration.
- **Impact**: leave `.git` out of a copy, read history only in a fresh `--no-local` clone, and for clone evidence do not use `--no-tags` when the brief asks for the tag and record `git rev-list --count HEAD` beside `--all` for a squashed repository.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S044
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/references/source-kinds.md
- **Scope**: durable

### [2026-12-21] A names-only printer and a redactor can still print the secret, and detection built from one shape misses the others
- **Context**: external-lessons-plugin: the hook and MCP name printer and the credential-shape warnings, over many reviewers' plants.
- **Finding**: a key-only printer that drops words holding `=` prints `AUTH="Bearer <token>"`; one that calls `str()` on a field of the wrong type prints it; a redaction built from a detection pattern inherits its span (17 of 20 characters of a `password=...` value stayed listed while every whole-value test passed); a marker inside text the check rewrites escapes the warnings map; and copying a settings or MCP file into a folder agents read is already the leak. `\b` before a token's own prefix lets a glued `%20ghp_...` pass, one zero-width character inside a token defeats every shape, Unicode tag characters spell the ASCII they stand for, "not all digits" lets `4096.` through, and ASCII-range UTF-16 can be valid UTF-8.
- **Impact**: split with `shlex` and print only an allowed shape; redact to the boundary and test 3-character windows; search with default-ignorables removed and percent escapes decoded and decode tag characters first; require a letter in a token (plant `max_tokens: 4096.`); test "no NUL and decodes". Plant credentials the way teams write runbooks (bold labels, table rows, `-u user:pass`, `redis://:pass@`, netrc lines, digits-only passwords, `=>`), one plant per shape the contract names, because a list that caught every `KEY=value` control missed each of them.
- **Category**: pitfall
- **Entity**: LAK-S045
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/acquire_local.py
- **Scope**: durable

### [2026-12-21] A run folder is a spec slug, so its name, state lines and file lists must survive a second run and a stop
- **Context**: external-lessons-plugin: the run folders of the pack's workflow, from the review rounds and the measured runs.
- **Finding**: under the kit's `.specs/<slug>/` rule a name with the date and mode added to keep reruns distinct was refused by `learnings-file --task`, `usage append --slug` and, past 40 characters, `review_weight.py`; a rule keyed to the subject ("names what the source is") collides on the second run of the same subject. A checkpoint whose state line is replaced in place at the top cannot be read as "last line", a run that died never writes its end (a stale running line is the only sign), and a file list a later run compares against must live in the run folder, not the temporary one. A run folder with no commit, no `.ai/usage/` ignore or a dot in its name leaves the close unable to read git.
- **Impact**: give each run a slug of at most 40 characters with no date and no dot, write state as appended lines, keep compared lists in the run folder, and make a run home with one empty commit and `.specs/`, `.ai/usage/` and `.ai/tmp/` excluded so the close has a commit to read. An onboarding run in an allowlist snapshot needs the same, since its first line stops without `.git`: one commit plus `.specs/`, `.prior-art/`, `.ai/usage/` and `.ai/tmp/` in `info/exclude` serve both the copy step and the close, and leaving the snapshot's settings files out keeps the team's hooks from running in the session that analyses it.
- **Category**: pitfall
- **Entity**: LAK-C013, LAK-S006
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md
- **Scope**: durable

### [2026-12-21] A mode that drops a phase must carry its jobs, and every mode needs the inputs in each brief
- **Context**: external-lessons-plugin: the rescan and release modes of the workflow, in the cold read and the docs review.
- **Finding**: dropping the pilot from a rerun also dropped two jobs (unmapped paths get no area; no control tests the readers' reading of the source), and neither the render nor the sum check could show it because both read only what the briefs name. A delta step told readers what to do while no brief carried the line; a table "copied from map.md" was one map.md did not hold; a rule moved to an earlier artifact (quick depth) was no longer computable from it.
- **Impact**: check each mode's "what changes" against each role's bracket lines, make each pointer's target exist, let a role that takes over another's work at another setting carry that role's inputs in its template, keep a rule computable from the artifact it moved to, and prove a fallback command by running it and the primary on one input and diffing the output.
- **Category**: pitfall
- **Entity**: LAK-S048, LAK-S044
- **Home**: skill:rescan-compare
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/delta.md
- **Scope**: durable

### [2026-12-21] Pin a source by SHA and by time, and check whether its default branch can serve the mode
- **Context**: external-lessons-plugin: the scope and pin step, rehearsed on clones of public repositories and on a scratch repository.
- **Finding**: a release label is weaker than a SHA (the kit's "1.3.0" is a tag and a changelog label while every plugin manifest reads another version); "as of the pin's date" is a same-day hole when the analysis, the plan and the pinned commit share a date; a `--releases` window needs default-branch-reachable tags, which a squashed default branch (1 commit, 1 of 6 tags reachable) cannot give. A local `git clone` of a working checkout points `origin/HEAD` at that checkout's branch, `git symbolic-ref --short HEAD` exits 0 on an unborn branch, and a plain fetch creates `refs/remotes/origin/HEAD` in current git.
- **Impact**: pin by SHA and time, rehearse on a clone of the remote, verify an unborn branch with `rev-parse --verify --quiet "<name>^{commit}"`, build a "no origin/HEAD" case with `git remote set-head origin --delete`, and give a clone-scanning mode that selects 0 files its own independent name search before "clean" is believed.
- **Category**: pitfall
- **Entity**: LAK-S044
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/SKILL.md
- **Scope**: durable

### [2026-12-21] A pipeline's exit code is its last stage, so read each command's own code and print the denominator beside every zero
- **Context**: external-lessons-plugin: the builders' and readers' probe scripts and the clone-evidence commands.
- **Finding**: `echo "rc=$?"` after a pipeline reports the last stage (a `git fsck | tail` printed 0 for `tail`), three `grep | cut` lines reported `cut`'s 0 as "a hit", `grep -c` prints 0 and exits 1, and a printed pipeline that ends in `grep` exits 1 on an empty list, which reads as a failed step. A multi-line phrase defeats `grep -F` (join with `tr '\n' ' '`), `xargs stat` on `git ls-files` needs the clone as the working folder (a size command that prints no total looks like a zero), and a probe that writes files can write into the repository above its temporary folder (a relative `git rev-parse --git-path info/exclude` appended a line to the workspace's exclude file).
- **Impact**: redirect a gate to a file and read its own code, give a "must print 0" check its own note, and use an absolute path and a fresh `mktemp -d` repository for any probe that writes.
- **Category**: pitfall
- **Entity**: cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-12-21] At integration, search across units for what one unit's change broke in another
- **Context**: external-lessons-plugin: the integrator's passes over six units built in parallel.
- **Finding**: a pack whose scripts refuse a relative path breaks every other unit's printed line that calls them, and no unit test sees it (all 15 quick checks were green); a script that changes what it prints (a tag character as `U+E00xx TAG CHARACTER`) breaks the units that quote the old shape. Per-file test counts changed legitimately (223 was 216 + 7), and `review_core`'s census counts a docstring line holding "asserted" as an assertion while its "MOVED?" can hide a changed expected exit (2 to 1).
- **Impact**: grep every printed line of each changed script across the pack and run the odd one out once, grep other units for the quoted old shape, read a unit's worktree for uncommitted work (`git status --porcelain`, `git diff -- <file>`) before editing its file, compare per-file test counts before calling a count changed, and read the test at the base when the census says "moved".
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/SKILL.md
- **Scope**: durable

### [2026-12-21] A pointer into a sibling's file is a contract no test checks, because tests prove that a link resolves and not that the file holds what the sentence promises
- **Context**: external-lessons-plugin: the cold reads and the docs review of the pack's units.
- **Finding**: `test_pack_isolation` and the audit passed a sentence that sent the reader to "the forms catalogue-format.md allows" while the forms were in verdicts.md, a field "copied from scope.md" that does not exist in that template, and section numbers in a reference that named the wrong numbering. A step that applies a decision's answer must list every section keyed by the same number, and a fix that adds a mode-specific edit must say which checker form re-checks it.
- **Impact**: grep the promised term in the target, name the grep as an open item when the sibling has not written it yet, point to a reference's own sections by name, and run a shared format's fixtures against the sibling's checker before integration (one command then, a cold-read finding and a fix round after).
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: tests/test_pack_isolation.py
- **Scope**: durable

### [2026-12-21] A fix round can build a late contract row backwards while it closes every listed finding
- **Context**: external-lessons-plugin: the second plan-critic run changed what onboarding leaves out, and one docs unit kept the reversed wording although the change row listed nothing for it.
- **Finding**: a table closed 12 of 12 findings yet wrote the one new rule as its opposite. A fix against a quoted reviewer's quote inherits the quote's date, and a fix round that starts from a change file under parallel review must build from the design's blocks, not the draft cells (five points of a release window changed after the first build).
- **Impact**: have the fix-round reader check the change file's late sections (not only the finding ids) against the text, search the docs units for the old wording when a plan review changes a contract, and read a file another unit is fixing at its tip.
- **Category**: pitfall
- **Entity**: LAK-S006, LAK-S013
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-12-21] A known limit is a claim: re-fire it at the tip before copying it into a README, because limits go stale in both directions in one round
- **Context**: external-lessons-plugin: the pack README's known limits, rewritten over the last review rounds.
- **Finding**: three limits were removed and fifteen added in one evening, a limit recorded against an old command form was gone once the form gained a trailing slash, and two of 25 rows were settled by a later commit or a measured run. A limit sentence can over-claim ("no real run has used X yet on Windows" implies one did elsewhere) or name a remedy that cannot reach its gap ("deactivate every environment" for a profile's `PATH` line). A fix that resolves a limit can leave part of it standing: one limit's text also covered the stopped copy's deletion, whose `cd -P` the fix did not touch.
- **Impact**: read or re-fire each limit at the tip before it enters a README, fire the remedy at the gap it names, and give a measured-results README each run's own figures beside any range. When a fix resolves a limit, keep what it did not reach as a row of its own.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/README.md
- **Scope**: durable

### [2026-12-21] A spec's citations and a verdict's evidence need the resolution the catalogue's cells get, and a spec under review can move under its reviewer
- **Context**: external-lessons-plugin: the cite-check runs on the plans of blind runs, and the verification plan during a scope change.
- **Finding**: a checker that read only tables passed 28 shortened paths in one blind run and 4 in another, and only the two cite-check runs (one per tree) caught them; resolving under every root at once, with the plan's folder as a third, gave 0 false alarms over 355 valid citations. A rule moved from line 288 to 369 in an hour. A scope change that lands during review of a verification plan re-opens its traceability silently, and only a count that re-reads requirements.md rather than the matrix saw the 11 new ids.
- **Impact**: resolve citations under every root at once, cite a spec's rules by section and number, compare modification times with the time of reading, and recount ids from the requirements file when scope changes mid-review.
- **Category**: pitfall
- **Entity**: LAK-C011, LAK-S013
- **Home**: skill:plan-critic
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cite_check.py
- **Scope**: durable

### [2026-12-21] Several kit commands read as success or failure when they are neither
- **Context**: external-lessons-plugin: the close steps and the fix rounds of the units, across builders, readers and the coordinator.
- **Finding**: `usage append` exits 0 when it refuses (it prints "usage not recorded: ..." for a bad slug as for a missing aggregate); the learnings-store guard reads command text, not effect, so an in-place `sed` on a scratch script whose text names the store was blocked; and the harness may refuse a report-named file from a sub-agent, which then returns the text instead.
- **Impact**: read the printed reason after `usage append`, rewrite such a scratch file with the file tool, and treat a refused report write as a return in text (a lesson in it is then in no file until the coordinator saves it).
- **Category**: pitfall
- **Entity**: LAK-C012, cc:Bash
- **Home**: skill:task-learnings
- **Enforce-via**: prose
- **Verify-at**: plugins/core/src/lemmi_ai_kit/usage_commands.py
- **Scope**: durable

### [2026-12-21] A heading extractor that tracks code fences by parity loses a lessons section in a file that quotes fences, so count the drafts two ways
- **Context**: external-lessons-plugin: gathering 133 lesson-draft sections from 112 report files at the close.
- **Finding**: one report holds a four-backtick block and indented fence lines in prose, and the extractor skipped its "Lesson drafts" section until a second count (`grep -rlE '^#+ .*[Ll]esson draft'`: 110 files against the extractor's 109) showed the difference. One more draft sat in a bullet with no heading, which no heading search finds.
- **Impact**: count files two ways, by the extractor and by a plain grep, and read every file where the counts disagree, before saying all drafts were read.
- **Category**: pitfall
- **Entity**: LAK-S014
- **Home**: skill:task-learnings
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/task-learnings/SKILL.md
- **Scope**: durable

### [2026-12-21] A walk up a path by `$d/..` strings must tell "no folder" from "cannot go on", and a stop rule names every reason it stops
- **Context**: external-lessons-plugin: the environment check's walk of each `PATH` entry up to `/`, and its last readers.
- **Finding**: the walked string grows by three characters a step, so a deep entry passes the system's longest path before it reaches the folder it lies in, and the old loop counted that as clean. The fix (skip an entry whose first `[ -d ]` fails, as the shell finds no program there either; stop on any later failure) also stops on a folder on the way that the session may not search, a case its motivating finding did not name.
- **Impact**: plant the deep entry from `pathconf(PC_PATH_MAX)` so the test holds on 1024 and 4096, fire a stop rule at every case it catches and not only the one that motivated it, and give every reason wherever the stop is explained.
- **Category**: pitfall
- **Entity**: cc:Bash, LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py
- **Scope**: durable

### [2026-12-21] An exemption keyed on a missing feature exempts everything else that lacks it, so decide it with a second fact
- **Context**: external-lessons-plugin: the catalogue checker's plan-citation check, which exempts an issue reference written like a line anchor.
- **Finding**: "no extension, so an issue reference" also exempted `scripts/run#12` and `bin/check#12`. The checker already had the roots, and "does a root hold a file at that path" split the two readings, leaving only a path absent from every tree undecidable.
- **Impact**: probe such a rule with the neighbours of the form it targets, not only with that form, decide it with a fact the tool already has, and state what stays undecidable as a written limit, never a silent pass.
- **Category**: pitfall
- **Entity**: LAK-S046
- **Home**: skill:practice-fit
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] A remedy is a command: fire it as written, and when one copy is rewritten, search the pack for every copy
- **Context**: external-lessons-plugin: the version-stop remedy of the pack's guard scripts, rewritten in one skill and read by the last readers.
- **Finding**: a remedy helps only when it names an action the reader can take with what the text gives them. The same remedy sat in three places of one SKILL.md, and a rewrite fixed the first while the other two contradicted it and the commit message.
- **Impact**: reproduce the stop, follow the remedy as written and show the stop gone; after rewriting a remedy, `git grep` its old words over the whole pack, not over the diff.
- **Category**: pitfall
- **Entity**: LAK-S045, LAK-S020
- **Home**: skill:skill-creator
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/SKILL.md
- **Scope**: durable

### [2026-12-21] When a status changes or a qualifier goes, search every claim that leaned on it, not only its phrase
- **Context**: external-lessons-plugin: the pack README after the first onboarding run, and a fix that rewrote the environment check's open gaps.
- **Finding**: the phrase "not been run end to end" found 4 passages; three more ("no measured run has taken ...", "not yet in a measured headless session", "has run only in its own tests") were found only by reading the sections around them, and the kit README's cost figures needed the new run too. A fix that deleted "but for section 1's three open gaps" turned that sentence into an unconditional claim in the same commit that gave section 1 a new list of misses.
- **Impact**: search by the subject (the run, the list of gaps) as well as the phrase, read the sections around each hit, and re-read every sentence that carried a deleted qualifier.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Repeats**: .ai/learnings/cold-read-wave-1-fixes.md: A sweep for a corrected claim by its phrases, then in other words, missed the same claim in a third shape; a search by its subject finds it
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/README.md
- **Scope**: durable

### [2026-12-21] A scan helper is a gate only when it fails on a hit and reads every input shape it is given
- **Context**: external-lessons-plugin: the readers' own search scripts over the pack in the last rounds.
- **Finding**: `Path.rglob` on a file yields nothing, so a scan given file paths as roots reported a clean zero over 5 files it never opened; a fence scanner anchored at column 0 missed the fences inside a numbered list (indented three spaces), so a removed command went unseen; and `scan && commit` commits whatever the scan prints when it exits 0 on hits.
- **Impact**: fire a scan at a file passed as a root as well as at a folder, count fences with optional leading blanks, print the files scanned beside the hits, and make the scan exit non-zero on an unread hit or read its output before the commit line.
- **Category**: pitfall
- **Entity**: LAK-S029, cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-12-21] A review-size count that leaves out Markdown misses a guard written as a printed shell fence
- **Context**: external-lessons-plugin: the environment check, whose logic moved from shell lines into a Markdown fence.
- **Finding**: the changed-code-line count that decides how many readers a patch gets excludes `':!*.md'`, so it counted only the fix's tests (100 lines, all of them test lines) and none of the check itself.
- **Impact**: when a skill prints its logic as a shell or script fence, count those fence lines as code when sizing the review.
- **Category**: pitfall
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/effort-weights.md
- **Scope**: durable

## External Service Quirks

### [2026-12-21] Core's shell-prefix hook refuses a printed line that opens with `env NAME=value`, and a don't-ask permission mode cannot run the `(cd ... && env ...)` lines at all
- **Context**: external-lessons-plugin: the guarded script lines of the pack, run headless in the evaluation runs and probed in the build rounds.
- **Finding**: the hook refuses a line that opens with `env NAME=value` (the same line inside `( ... )` passes, and a docstring usage line wrapped between `env -i` and `PATH="$PATH"` fails `assignment-led`); it allows everything unless the project holds its config file, so a probe from a bare folder reads "allowed". A printed-line change is also an allowlist change: the evaluation launchers allowed `cd`, `grep` and `uv` but not `env`. A line that writes before its own guard leaves the write behind when the guard stops it, and a test that looks for an injected command's marker in its own folder is blind once the line moves with `cd`.
- **Impact**: run a headless session in the auto permission mode, probe a printed line from a folder that holds the hook's config, update the launcher's allowlist with any printed-line change, and use the host's own validator (`claude plugin validate` on a synthetic fixture) as a cheap oracle for "does the host read this".
- **Category**: external-api
- **Entity**: cc:Bash, LAK-S044
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/core/hooks/gate_shell_prefix.py
- **Scope**: durable

### [2026-12-21] Where a session starts decides what it loads, and a coordinator cannot start a session in another folder
- **Context**: external-lessons-plugin: the design of the blind run, the review of its start protocol, and the measured onboarding run.
- **Finding**: a sub-agent's working directory is not the folder whose nested `CLAUDE.md` and `AGENTS.md` load: they follow the top session's project folder (one observation), and a sub-agent is also given the parent's project memory index, so a blind participant is chosen by where its session started. A run moved into a fresh folder outside every project also moves its close out of git (`close_state.py` exits 2), and a placeholder that names no real host folder is read in its broadest form (a user-level memory folder held hundreds of files naming the old analyses). An onboarding run starts at the team's repository root, so the team's own instruction files load as the analysing session's instructions: the configuration under review also instructs the analyst (the measured run closed itself unprompted).
- **Impact**: clone an outside source outside the working directory so its instructions do not reach the analyst, and start a blind run in a new session opened in a fresh folder: write a file in the run home plus a line telling the person running the workflow to open a session there, on the named model, and paste a given line. In onboarding, record in `scope.md` that the team's instruction files were loaded, and read the run's behaviour with that in mind.
- **Category**: external-api
- **Entity**: LAK-S044, LAK-S029
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md
- **Scope**: durable

### [2026-12-21] Headless `claude -p` runs of the workflow end at the last phase, stop for hours, and need a plan for cost, permissions and a resume
- **Context**: external-lessons-plugin: the measured runs of the pack, started headless on public repositories.
- **Finding**: a run ends at its last phase and names the close as the next step, so a launcher plans a second `--resume` turn for it (a score-mode run needs its own second prompt). `total_cost_usd` after `--resume` is cumulative, and a session's transcripts (main plus `subagents/`) sum to its `modelUsage` exactly, so a run that died still has its usage on disk; a run started from a Bash job dies with the host process and leaves its JSON output empty. A permission rule needs both spellings of the macOS temporary folder (with and without its `/private` prefix); `--allowedTools` and `--add-dir` are variadic and swallow a following prompt; `--bare` cannot serve an OAuth login. Three of four runs were stopped by the host or a usage limit for about 3.5 hours each.
- **Impact**: plan a stop and a resume, report work time apart from waiting time, state the coordinator's decisions in the prompt, say "never the session's scratch folder" in words (`mktemp -d` with no template ignores `TMPDIR` on macOS), and read a dead run's cost from its transcripts.
- **Category**: external-api
- **Entity**: cc:Bash, LAK-S044
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/README.md
- **Scope**: durable

### [2026-12-21] macOS and zsh behaviours silently change what a command means, and `git grep -E` does not read `\b`
- **Context**: external-lessons-plugin: probes and evidence commands written by builders, readers and researchers on one Mac.
- **Finding**: `git grep -E` did not read `\b` (a search ending in it found nothing); `/bin/bash` is 3.2 (no `mapfile` or associative arrays, so a script fails at its first loop and runs on with empty variables); BSD `sort` drops the global `-r` when a key has flags; zsh keeps `$FILES` as one word, reads `"$PIN:AGENTS.md"` as a `:A` modifier and `"$n[(]"` as a subscript, and interprets `\b` in `echo`. `set --` with a `while IFS= read -r` loop passes a file of paths as arguments in POSIX sh with spaces kept, where `$(cat list)` splits them and `xargs` may run nothing or twice. `git show :<path>` returns the staged copy, a free "before" version with no stash or checkout, and `gh pr list` returns 30 items unless given `--limit`.
- **Impact**: use `[(]` or a fixed string for a boundary, give every count a control name known to exist, write `"${PIN}:path"`, record the regex that ran with `print -r --`, and print the count beside any list.
- **Category**: external-api
- **Entity**: cc:Bash
- **Home**: agents-rule
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/agent-delegate/assets/worker-preamble.md
- **Scope**: durable

### [2026-12-21] Host documentation pages move and fetched summaries drop or invent detail, so store URLs with a fetch date and quote from the fetched section
- **Context**: external-lessons-plugin: the research on other hosts' rule, skill and hook surfaces.
- **Finding**: in one day of reading, one host's rules page redirected to another product's docs, another host's docs changed domain, a third's CLI page announced its replacement. WebFetch summaries of long pages drop or invent detail (one page was cut at 100,000 of 303,000 characters).
- **Impact**: a skill that tabulates host surfaces stores doc URLs with a fetch date and re-reads them per run; quote from a fetched section or grep a `curl` copy before carrying a figure.
- **Category**: external-api
- **Entity**: LAK-S019, LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/references/host-surfaces.md
- **Scope**: durable

### [2026-12-21] What counts as "the project's" configuration is narrower than it looks
- **Context**: external-lessons-plugin: the survey of a team's own configuration for the onboarding use.
- **Finding**: `git rev-parse --show-toplevel` in a folder that a parent repository ignores names the parent; a worktree counts as its main checkout for project plugins and settings (compare against the folder above `--git-common-dir` too); `enabledPlugins` resolves per plugin id from the most specific source that mentions it (no entry anywhere means off); an install record lists project-scope entries for other projects (5 of 5 here), so a filter on the project path is needed. A user-level skills folder can hold copies synced from a web app and duplicated across bucket folders (467 files against 13 distinct), and a project's `.ai/` can hold a hundred stale `SKILL.md` copies that a host-surface pattern matches at any depth. A pack that declares a minimum Core version meets an installed Core of another version scheme. No row of `host-surfaces.md` names Codex's `.codex/rules/` (its Codex rows cover `AGENTS.md` and `.codex/config.toml`), so onboarding does not read a team's Codex command rules as rules.
- **Impact**: filter install records on the project path, state in each count what it excludes, copy by allowlist, and settle what a session-only `--plugin-dir` load does with an unmet dependency before any blind run, and add each host's rule folders (Codex's `.codex/rules/`) to the census before onboarding a team on that host.
- **Category**: external-api
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-inventory/references/host-surfaces.md
- **Scope**: durable

## Performance Insights

### [2026-12-21] Plan a gate run from its recorded wall time, run the right pytest mode, and clean what the run leaves
- **Context**: external-lessons-plugin: the integrated-tree gate runs of the batch, on one Mac with parallel agents.
- **Finding**: pytest printed "8517 passed in 728 s" while the process ran 44 m 46 s, and another full run printed 791.6 s (13.2 minutes) against 28.5 minutes of wall time; the cause is unknown (load from parallel agents, or work outside pytest's timed session). A marker-selected run (`-m whole_surface`) covers only tests carrying the marker; in a kit worktree `--no-project` imports another checkout's editable install and fails nine printed-command tests; a hidden-character scan run after pytest in the same folder trips on `__pycache__`.
- **Impact**: give the person waiting an estimate from timestamps the gate script records, list the selection before writing "test X ran inside run Y", use project mode (`uv sync --dev`, `uv run pytest`) in a kit worktree, and clean the folder before a scan.
- **Category**: performance
- **Entity**: LAK-S028, cc:Bash
- **Home**: readme:docs/working-on-the-kit.md
- **Enforce-via**: prose
- **Verify-at**: docs/working-on-the-kit.md
- **Scope**: durable

### [2026-12-21] Time a regular expression at two sizes: five harmless-looking shapes were quadratic
- **Context**: external-lessons-plugin: the hidden-character scan and the shape checks run on every file of a source.
- **Finding**: `(?m)^\s*` (it crosses line ends), a word pattern searched from every letter of a long word, `!\S*\s` over a run of `!`, `"[^"]*\\[^"]*"` over backslashes, and a lazy value before `[ \t]*` under `fullmatch` were each quadratic; four times the time per doubling is the sign (28 s at 40,000 blank lines, 2 ms after the fix).
- **Impact**: use `[ \t]*` for blanks within a line, and time any check that runs on every file of a source at two input sizes before it ships.
- **Category**: performance
- **Entity**: LAK-S045
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/scan_hidden_text.py
- **Scope**: durable

### [2026-12-21] Refute-first verification waves change a claim's wording far more than its verdict, so size verification to one wave
- **Context**: external-lessons-plugin: the survey of how earlier outside-source analyses verified their claims.
- **Finding**: "partly" was 26% to 36% of real claims per first wave, 0 to 5 real claims per wave were refuted outright, three verdicts moved one step toward caution and none moved from reject to adopt.
- **Impact**: run one wave with a facts lens and a judgment lens, and keep a second wave for revised claims only.
- **Category**: performance
- **Entity**: LAK-S027
- **Home**: skill:parallel-deep-research
- **Enforce-via**: prose
- **Verify-at**: plugins/research/skills/parallel-deep-research/SKILL.md
- **Scope**: durable

## Pattern Discoveries

### [2026-12-21] Keep one list of what a human reader cannot see and share it between the scanner, the checker and the scorer
- **Context**: external-lessons-plugin: the hidden-character scanner and the readers of the catalogue and score files, reviewed by several blind readers.
- **Finding**: Unicode category Cf is not the invisible set: variation selectors, U+034F, Hangul fillers, the line and paragraph separators (category Zl) and blank-looking letters fall outside it. `Default_Ignorable_Code_Point` is closer, but `unicodedata` does not expose it, so a scanner carries its own ranges. In this pack the scanner, the checker and the scorer each used a different set, and the scanner, the one meant to hide nothing from a reviewer, ignored controls. A name-based rule ("VERTICAL BAR or VERTICAL LINE in the name") matched over 50 code points.
- **Impact**: use one list plus one structural rule, print the Unicode version the scanner used, measure a name-based rule before shipping it, and use a commit that removed bad content as the positive control (the scanner gave 12 hits on its parent and 0 on the tip).
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/scan_hidden_text.py
- **Scope**: durable

### [2026-12-21] A pack's units cannot build blind in parallel until the registration lands, and sibling links belong in `references/`
- **Context**: external-lessons-plugin: the wave plan for six units, and the builders' first audits.
- **Finding**: an unregistered skill folder turns two tests red, and manifest rows with no folder make `load_manifest()` raise. `audit-skills` reports a SKILL.md link to a missing sibling file as MAJOR in each isolated worktree, so a per-builder "audit exits 0" criterion cannot hold (two of six builders dropped the links the design asked for).
- **Impact**: land one registration commit with a stub SKILL.md per skill first and start the unit builders from it; link a sibling's not-yet-written file from a reference file, which keeps each audit green and turns the integrated `test_pack_isolation` into a free check that the units used the design's file names.
- **Category**: pattern
- **Entity**: LAK-C004, LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: test
- **Verify-at**: tests/test_pack_isolation.py
- **Scope**: durable

### [2026-12-21] Test a printed command like code: extract it from the shipped file and fire it at planted values from where an adopter runs it
- **Context**: external-lessons-plugin: the fixes of the units that print commands, and the tests that were added for them.
- **Finding**: with each fence given a first-line `# <name>` comment, a test took the fence as printed, filled only its placeholders and ran it against plants: 12 planted defects of the text each turned that test red, and two commands that no test ran regressed twice in one unit. A runner that puts each line in its own subshell creates shared temporary folders at the top level. A classifier of printed lines needs a class for documented variants and a plant one flag away from the form, or "0 mismatches" means the variants were hidden.
- **Impact**: run the command from the shipped file after writing it, not from the probe that preceded it, from a copy of the skill outside any repository with an empty `UV_PYTHON_INSTALL_DIR` (the kit's `.venv` hides missing pytest), in a planted layout (main checkout plus linked worktree, a record with trailing slashes and other projects), and use a scratch repository in `mktemp -d` to run every git and shell command a skill prints with no network.
- **Category**: pattern
- **Entity**: LAK-S020, cc:Bash
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-inventory/scripts/test_source_kinds_commands.py
- **Scope**: durable

### [2026-12-21] Mutate each layer of a guard and each clause of a compound condition, assert which layer refused, and read a survivor before calling it weak
- **Context**: external-lessons-plugin: the mutant rounds on the copy program and the checkers, and the fix rounds after them.
- **Finding**: two layers of one guard (a type check before opening and an `fstat` after, or a walk check and a read check) each hide the other's mutant, and a test that only asserts "refused" passes with either layer removed. A fail-closed fallback hides a wrong primary rule the same way: when both report the same rows, a mutant that breaks the primary passes every exit-code test, and only a test that asserts the specific message and the problem count (or a closing fence line placed after the table) separates the cases. A surviving mutant is a finding only with a shape that kills it: it may mark dead code (a bidirectional control is already category Cf), an equivalent mutant, or an untested branch. Guards that only a race reaches (identity, `O_NOFOLLOW`, `O_NONBLOCK`) could each be deleted with the suite green.
- **Impact**: mutate both layers at once to show the pair is tested and name such pairs so nobody drops one, fire one mutant per layer and per clause, assert the message and the count, give a race-only guard a race test, and pin the case that makes a "fix" tempting; two readings with different blind spots beat either one tightened.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/scripts/mutant_run.py
- **Scope**: durable

### [2026-12-21] A mutant runner prints what did not apply and tells failed from error, and a mutant run is best done in a fresh `mktemp -d` copy
- **Context**: external-lessons-plugin: the mutant runs of the units' scripts, which reused the kit's runner.
- **Finding**: a mutant keyed on exact source text goes stale when the code is renamed; the line `NOT APPLIED (0 matches)` kept a 35-of-36 run from passing as clean. A basetemp that could not be created made 47 errors read as 6 kills, because "failed" and "error" are different in pytest's last line.
- **Impact**: keep the match-count check, copy the script and its test into a fresh `mktemp -d` folder and run pytest there (the worktree stays clean, and a baseline and a planted control run in one go), and read "failed" against "error".
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/scripts/mutant_run.py
- **Scope**: durable

### [2026-12-21] A control must be able to fail: plant it, print it, and state the expected figure before the first run
- **Context**: external-lessons-plugin: the readers' and builders' plant scripts over the later rounds.
- **Finding**: a uniform exit 2 across a probe run was the instrument failing (relative checker paths with `cwd=` set); a plant built from list indexes was mis-built in two of 50 cases, and a fixture joined with a trailing empty element ends in blank lines; a plant meant as "outside the temporary area" was `tmp_path`, which lies inside a `mktemp -d` folder under the kit's own basetemp. A rewritten test that does not follow the old text exactly reports leaks the old text never had, a grep control must share the pattern's shape and occur in the tree, and a fragment search needs windows only the plant holds.
- **Impact**: print each plant before trusting its exit code and find a planted row by its text, write the hand figures into the plant script before the first run, and rerun the reviewers' own plant scripts and the previous round's plants at the new tip, because they are the findings' regression suite.
- **Category**: pattern
- **Entity**: LAK-S006, LAK-S029
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

### [2026-12-21] A near-miss rule has a cliff at its tolerance, so size it by agreeing columns and fold markup before comparing headers
- **Context**: external-lessons-plugin: the stray-table and reserved-marker checks of the catalogue checker.
- **Finding**: a rule that accepts "one deviation" catches one and drops two with their rows; "at least half the columns" flags every two-column reasons table, "more than half" still catches a three-column header with one column changed, and word containment (`Status` within `Kit status`) separates a renamed table from one that merely shares generic columns. A reserved prefix in a free-text cell (`conflict: `) needs its own near-miss check, and narrowing a rule to cut false alarms let a plural key pass silently.
- **Impact**: compare headers after dropping invisible characters, emphasis and code marks and HTML tags (`<b>Id</b>` renders as `Id`), judge a stray table by its rows too (cell count, ids), check a reserved prefix for case, spacing and another single word plus a colon, make every step that rewrites the cell say to keep it, and plant the likeliest typo of a narrowed rule.
- **Category**: pattern
- **Entity**: LAK-S046
- **Home**: skill:practice-fit
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] A checker's message and exit code are part of its contract
- **Context**: external-lessons-plugin: the review of the checkers' exit paths in the units' fix rounds.
- **Finding**: an exit-2 path that printed no problem lines carried nothing of what it found (a nested-table problem was recorded but printed as "problems: not counted"); an exit-1 message that names where the symptom shows rather than the cause turned the skill's documented remedy ("the matcher fixes the mapping") into a route to an exit-0 error; a scan that exits 2 only when it read nothing still failed open when it read something.
- **Impact**: put what an exit-2 path found in its one line, order checks from the most specific to the most general so the message names the real fault, count skips on the summary line and give a skipped path named on the command line its own non-zero exit, and un-escape a one-to-one output escape when the printed path is copied back as input (an exclude list).
- **Category**: pattern
- **Entity**: LAK-S046
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/check_catalogue.py
- **Scope**: durable

### [2026-12-21] Prove a fail-closed rule against real files, a second renderer and a differential fuzzer, and write expectations from the renderer
- **Context**: external-lessons-plugin: the final readers of the table checkers.
- **Finding**: measuring false alarms on the house's own Markdown (about 5,500 files across the kit and the task's specs gave 0 backstop false alarms) was better evidence than any list of valid plants, and a candidate rule run over the producing units' realistic valid files showed that "two or more `|`" named a hook matcher in inline code. A second independent renderer settled "a renderer shows it as" claims cheaply: markdown-it-py from the uv cache, loaded by path with `-I` (CommonMark preset, `.enable("table")`, `html: True`), rendered a dozen plants in one call. A differential fuzzer that ran the checker's functions in process over 500,000 random documents found what plant lists miss when its oracle is split by owner.
- **Impact**: run a candidate fail-closed rule over real valid files before shipping it, use a second renderer for rendering claims, and write expectations from the renderer, not from the scorer's own rules.
- **Category**: pattern
- **Entity**: LAK-S046
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/skills/practice-fit/scripts/test_check_catalogue.py
- **Scope**: durable

### [2026-12-21] A fix that widens or narrows a rule must be replayed through everything that reads its output, and each class of fail-open compared with the previous tip
- **Context**: external-lessons-plugin: the last fix rounds of the table readers and the verdict rules.
- **Finding**: a widened pattern is a new false-positive surface (accepting a bare line-number anchor beside `#L12` also matched `#1-overview` and `owner/repo#N`); a fix that changes what a status means for one consumer (work in flight counted as absent) must be replayed through every rule that reads the same rows, in each derivation order; a fix that turns a false alarm into silence can turn a lucky fail-closed catch into a fail-open (six new shapes went from exit 1 to exit 0 while every ruled plant went green).
- **Impact**: rerun the previous round's positives, grade a fail-open against the previous tip first (all 12 here also exited 0 before, so they were gaps, not regressions), and re-check with the old and new checker beside each other on fresh shapes of the same class.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/post-task-review/references/fix-rounds.md
- **Scope**: durable

### [2026-12-21] A census used as a denominator must partition what it counts and name what it leaves out
- **Context**: external-lessons-plugin: the censuses of the content reviews and of the acquisition step.
- **Finding**: per-surface counts with overlapping, entry-file-only patterns cannot equal the file count of a partition; a census taken over a copy cannot count what the copy leaves out by design, so its zero reads as "searched, none". Of 15 frontmatter values present in a copy, 13 were live for one YAML parser and 2 for none, and printed-step leaks (10) differ from a reader's likely follow-ups (47).
- **Impact**: count every tracked file once, first matching row wins, plus a `rest` row; give a "never copied" class its own derived list and census line; separate "present" from "live" and printed-step leaks from follow-ups; scope a probe that parses a reference's tables to its section.
- **Category**: pattern
- **Entity**: LAK-S045
- **Home**: skill:practice-inventory
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/skills/practice-inventory/references/area-protocol.md
- **Scope**: durable

### [2026-12-21] A blind run is blind by construction, not by instruction, so a second party hands over finished inputs
- **Context**: external-lessons-plugin: the design and the fix rounds of the score mode that rescans a source blind against an earlier analysis.
- **Finding**: handing the blind coordinator an exclusion list of the old analysis's slugs tells it the old topics, and a judge given a file inside the run folder can find a planted control by elimination. A contamination search built from the reference list's own id form fires on the list and on almost nothing a leaking agent writes. A general rendering rule ("every brief into `<run>/briefs/`") overrides a special isolation unless the special case says where its own file goes.
- **Impact**: put the filter with a second party that hands over finished inputs, hand a judge the sheet in a folder that holds nothing else, keep a planted claim's true facts out of the reader's inputs, search the bare old slug and fire the search at a planted leak written as an agent would write it, and re-point any exclusion when a reading side moves to a new file.
- **Category**: pattern
- **Entity**: LAK-S044, LAK-S048
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/rescan-compare/SKILL.md
- **Scope**: durable

### [2026-12-21] Existence is not coverage: check what a cited mechanism covers, and search the source's own tokens for surfaces that do the job without it
- **Context**: external-lessons-plugin: the calibration after the first blind rescan, which analysed 12 misses of the first build.
- **Finding**: a have/better verdict citing a real mechanism passes every line-level check. Naming the surface it handles (`covers: <line> <surface>`) and searching the source practice's own tokens (paths, flags, marker words) for target surfaces separated the two: all 5 false-have rows of one earlier run fell to partial by one token search (a reading, and when the run was repeated the form fixed the verdict on only 2 of 5). A rule that changes what the reader compares against works at once (a role table recovered 2 of 3 misses); a rule that asks the reader to search harder needs a check that the search ran, and the checker's "does not check" list says which half it holds. A catalogue row added after the claim check (a plan-critic fix) lands in no area file and no claims list, and the checker never compares catalogue rows with area rows, so only the run's own note shows it.
- **Impact**: keep the `covers:` clause and the source-token search, settle coverage claims for `met` lessons before the phase that writes them, since a claim check cannot reach lessons the writer maps after it, and read the catalogue's kit-evidence column, not only the practice text, when looking for an old item's nearest row. Name each row added after the claim check where the reader of the plan sees it, since no check reads it.
- **Category**: pattern
- **Entity**: LAK-S046
- **Home**: skill:practice-fit
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/references/verdicts.md
- **Scope**: durable

### [2026-12-21] Timeline commands miss decisions reversed in plain words, so read the history of a file and not only a word search
- **Context**: external-lessons-plugin: the timeline step added by the calibration, tested on a source's CI and release files.
- **Finding**: `git log --grep=revert` found 0 of the 2 matrix commits that dropped and restored a CI matrix, while `git log -- <file>` found 2 of 2. A pathspec with glob magic (`':(glob)**/.github/workflows/**'`) reads the history of files that no longer exist at the pin, where a census list from `git ls-files` cannot (a changelog added and deleted two days apart).
- **Impact**: use a word grep to narrow such a log but read the history of the CI and release files themselves, with the glob pathspec for files gone at the pin.
- **Category**: pattern
- **Entity**: LAK-S044, cc:Bash
- **Home**: skill:prior-art-review
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md
- **Scope**: durable

### [2026-12-21] Score by re-running the scorer, name the denominators, and do not trust hand-written claim lines
- **Context**: external-lessons-plugin: the scoring of two blind rescans against an earlier analysis's items.
- **Finding**: a run's own scorer, re-run on the copied rescan inputs, reproduced the recorded figures exactly; grepping numbered rows for "suggestions per plan" gave 17 where the checker's `<n> suggestions` line gave 8. 3 of 14 old items rested on issue threads, a doc page or an audit that a "source fetch only" run cannot read, so recall over the reachable items belongs beside the headline, and recall is lower where the old suggestions came from lessons applied to the kit's gaps rather than from the source's mechanisms. A uniform judge sample drew 9 of 12 `partial`; per-release delta rows are file-level, so they mean "touched"; a scorer's green says nothing about a rule it does not encode (the reason-line void); `unsure` weighs in the bound as an unjudged finding did.
- **Impact**: re-run the scorer instead of copying `score.md`, take counts from the checker's own line, state a hypothesis's sensitivity with the denominator that decides the verdict, stratify the judge sample, aim the control at the reading step, and check hand-written claim lines against the plan's "Source mechanism" sentence.
- **Category**: pattern
- **Entity**: LAK-S048
- **Home**: skill:rescan-compare
- **Enforce-via**: script
- **Verify-at**: plugins/prior-art/skills/rescan-compare/references/scoring.md
- **Scope**: durable

### [2026-12-21] Brief templates are code: render them, feed the consumer a hand-made output, and keep fields apart from formats
- **Context**: external-lessons-plugin: the briefs the workflow renders for its sub-agents, from the calibration build and the cold reads.
- **Finding**: an output template must carry no `<...>` cells (the fill rule makes them placeholders); a brief that ends "Nothing else" can forbid a reason line the consumer's void rule needs; a sequential fill of a repeated `<path>` reached worker rule 6's citation form once the rules were pasted in; and `<slug>` is both a field and a format (`spec:<slug>`). A later unit renamed an input one brief named, and every text test passed.
- **Impact**: write the format in words, name a format differently from its field or fill by context, render a brief from a scratch run with the real folder layout and check each input it names exists, replace the scratch path before a word search over rendered text (the folder was named `delta`), and give a filter only artifacts that exist at that phase.
- **Category**: pattern
- **Entity**: LAK-S028, LAK-S044
- **Home**: skill:orchestrate
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/briefs.md
- **Scope**: durable

### [2026-12-21] A release window needs two checks and a rule for ties, forward merges and ordering, and a linear one-tag-per-commit repository exercises none of them
- **Context**: external-lessons-plugin: the `--releases` mode, built and then fired at a scratch repository and one real repository.
- **Finding**: `merge-base --is-ancestor` catches a forward-merged maintenance release that runs the window backwards but not one used as the old pin, while `git tag --merged <new> --no-merged <old>` matched to the window's releases catches both. Sorting by commit time to fix duplicate tags lets a forward-merged maintenance release become the newest; a three-dot diff fixes attribution for a maintenance release older than the next one, a two-dot diff does not; `git log --simplify-by-decoration` also prints undecorated merge commits; listing with `--merged` first can never find tags that do not resolve; ISO times with offsets do not order as strings; and `--sort=-v:refname` puts every `v`-prefixed tag above unprefixed ones.
- **Impact**: treat "a release is a commit" as the fix for duplicates and give two tags of one version a tie rule, order by epoch `%ct` (`stat -f %B` on macOS, `stat -c %W` on Linux), diff three-dot for attribution, and keep a scratch-repository test of these cases.
- **Category**: pattern
- **Entity**: LAK-S048
- **Home**: skill:prior-art-review
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/rescan-compare/scripts/test_release_window.py
- **Scope**: durable

### [2026-12-21] Integrate cherry-picked ranges with two instruments, base equality first, and give every sanity check a control that would print "no"
- **Context**: external-lessons-plugin: the integrator's passes that cherry-picked six units' commit ranges onto one branch.
- **Finding**: per-file blob equality between the integrated tree and each unit's tip misses a commit dropped and re-added, and `git patch-id --stable` plus subject for every picked commit misses the end state (here 39 of 39 commits and 40 of 40 files agreed). "No conflict" only says git found no clash, and ancestry cannot show equal range-base files on a branch built from earlier picks. A sanity check that compares a value with itself prints "yes" whatever happened.
- **Impact**: check before a pick that the unit's files at the range base equal the target's blobs, run a unit's script from `git show <sha>:path` rather than a worktree that may hold uncommitted edits, let a commit that removed bad content serve as the positive control for the scanner meant to catch it, and give each sanity check a control that would print "no".
- **Category**: pattern
- **Entity**: LAK-S028, LAK-S029
- **Home**: skill:orchestrate
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/return-note-verification.md
- **Scope**: durable

### [2026-12-21] Land a reversible decision as its own commit without interactive staging, and guard the commit's base as well as its tree
- **Context**: external-lessons-plugin: a decision the reviewer could still reverse shared files with other fixes.
- **Finding**: the recipe that worked was to save the full files, write them without the decision's hunks by replacements each asserted to occur once, commit with a pathspec, restore the files, and commit again. A HEAD assertion copied from the first commit script also stopped a later commit before it ran.
- **Impact**: when a reversible decision shares files with other fixes, use that recipe, and guard the commit's base as well as the tree so a copied assertion does not outlive its commit.
- **Category**: pattern
- **Entity**: LAK-S029, cc:Bash
- **Home**: skill:agent-delegate
- **Enforce-via**: script
- **Verify-at**: plugins/orchestration/skills/agent-delegate/SKILL.md
- **Scope**: durable

### [2026-12-21] One source file holds a rule or a count and every other place points to it, because a fix in that file does not reach a paraphrase
- **Context**: external-lessons-plugin: the cold reads of the whole pack and the later fix rounds of the units.
- **Finding**: two change rows survived two fix rounds in the workflow's phase text since each unit's reviewers read one unit (a cross-unit search for each row's "was" wording found them), and agent counts stated in four places drifted into three answers until each place named the table and gave no number. A rule shared by text is copied, not inherited, so every script that cites it is out of contract the moment a unit rewrites it, and a comment pasted into several files must be checked against each file (`grep -c`), not only the first. Two units writing one contract in the same hour each wrote their own form.
- **Impact**: name the one source file and give no number elsewhere, settle a cross-unit item by reading the other unit's tip at the close, check a table moved out of a file with `cmp` of its `|` lines from `git show <base>:`, and give a change row an "Updated" cell that names every edited place.
- **Category**: pattern
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/overview-and-changes.md
- **Scope**: durable

### [2026-12-21] A docs unit that restates a contract goes stale, so give its quotes a checker and not a reading
- **Context**: external-lessons-plugin: the documentation unit, while the skills it quoted moved three times in an hour.
- **Finding**: a script that asserts each quoted clause in the source tip and in every doc, with a mutated control, caught what a re-read would have confirmed. A doc that turns flags into full commands can add an argument the skill's own start line leaves out; a rule copied without its clause after the semicolon is wrong for the case the doc describes next; a pack-list sweep needs a block form beside the line form (lists wrap, and a dependency sentence names only the dependent packs).
- **Impact**: compare the substituted command with the printed start line, check the sentence that introduces a deleted dependency's use, and name the SHA a quoted sibling wording was read at and re-read it before the commit.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: script
- **Verify-at**: plugins/core/skills/post-task-review/references/doc-impact-matrix.md
- **Scope**: durable

### [2026-12-21] "The kit already has it" is the largest class of findings in an outside-source analysis, so compare against main plus work in flight
- **Context**: external-lessons-plugin: the earlier analyses' verdict counts, and a plan review that found suggestions already in unmerged work.
- **Finding**: 79 of 198 mechanisms in one analysis and 72 of 315 concepts in another were already covered, and a plan review still found four suggestions already on an unmerged branch and one already merged. An export of the main branch is blind to work in flight, and a hand-off's build table is stale within a day.
- **Impact**: compare against the default branch plus unmerged branches, open pull requests, open tasks and earlier rulings; search two or three phrasings before calling a practice absent; give the reader the checkout or an export of branches and untracked specs; and for a pull request's number or state read the queue first and cross-check from git refs (`git for-each-ref refs/remotes/origin`, `merge-base --is-ancestor`, the mtime of `.git/FETCH_HEAD`).
- **Category**: pattern
- **Entity**: LAK-S046, LAK-S044
- **Home**: skill:practice-fit
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/references/target-index.md
- **Scope**: durable

### [2026-12-21] For a source that ships instructions, its own `AGENTS.md` is not what its users get, so index the shipped templates apart from the developer rules
- **Context**: external-lessons-plugin: the fit step and the onboarding use, reviewed for what counts as the team's own text.
- **Finding**: a source's own `AGENTS.md` holds its developers' rules, so a fit against it reads them as product features. A rule only in the kit's root `AGENTS.md` reaches no adopter. A seeded `AGENTS.md` has 29 of 319 lines inside markers and the template's rules outside them.
- **Impact**: index shipped templates and the repository's developer rules apart and label both, let a rule's example home follow the comparison rule, and have a tool that wants the team's own text subtract the installed template, not the marked blocks.
- **Category**: pattern
- **Entity**: LAK-S046, LAK-S047
- **Home**: skill:practice-fit
- **Enforce-via**: prose
- **Verify-at**: plugins/prior-art/skills/practice-fit/references/target-index.md
- **Scope**: durable

### [2026-12-21] Print a comparison as a fence instead of describing it, so the rule is its own test subject
- **Context**: external-lessons-plugin: the resume of an onboarding run, which checks that the session runs in the folder `scope.md` names.
- **Finding**: the resume's "when neither line is the folder `scope.md` names" was a step the agent read, so its text comparison could not be tested. A one-line `[ . -ef '<folder>' ]` fence is both the rule and its test subject, and a text-comparison mutant shows that the test can fail.
- **Impact**: replace a described comparison with a printed one and test the printed line with a mutant.
- **Category**: pattern
- **Entity**: LAK-S044
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/prior-art-review/references/run-protocol.md
- **Scope**: durable

### [2026-12-21] Fire a guard's fix at every earlier finding's world with the new dimension crossed in, and give a fired hook a reachability control
- **Context**: external-lessons-plugin: the environment check's fix rounds, re-fired with a `cd` hook in the session's profile.
- **Finding**: at the old text, crossing the hook into every spelling world turned 12 of them from a stop into a pass, the zsh letter-case worlds included, where the separate hook harness had one link world. The after-stop counts with and without the hook (471 against 441) showed it loaded; a zero before the stop alone could not tell a live hook from one never loaded.
- **Impact**: cross each new dimension with every world of the earlier findings, and compare counts with and without a planted hook before reading its zero.
- **Category**: pattern
- **Entity**: LAK-S006
- **Home**: skill:post-task-review
- **Enforce-via**: test
- **Verify-at**: plugins/core/skills/post-task-review/references/fixture-design.md
- **Scope**: durable

### [2026-12-21] A remark that another branch's check will refuse this branch's files is a claim until it is fired
- **Context**: external-lessons-plugin: a branch of a stack whose later neighbour adds a check over the same folders.
- **Finding**: the remark passed from review to review unconfirmed; left so, it would have reached the later branch's merge as a red suite.
- **Impact**: take the other branch's tip, overlay this branch's folder, run that branch's test, and run a control without the overlay.
- **Category**: pattern
- **Entity**: LAK-S037
- **Home**: skill:stacked-pr-planner
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/stacked-pr-planner/SKILL.md
- **Scope**: durable

## Convention Clarifications

### [2026-12-21] A workflow pack's shape is fixed by tests: root contents, one dependency, hyphenated names and the `new-pack` template
- **Context**: external-lessons-plugin: the survey of how the kit registers a pack, and the first unit's build.
- **Finding**: a non-Core pack's root may hold only `.claude-plugin`, `.codex-plugin`, `README.md` and `skills` (no hooks, agent definitions, `src/` or MCP config), so a workflow pack spawns general-purpose sub-agents with a SKILL.md pasted or pointed at. A pack may declare exactly one dependency, Core; a second single-token skill name fails `test_doc_references`; the `new-pack` template is written for a conventions pack, so a workflow pack rewrites its description, keywords, default prompt and "workflow is Core's job" paragraph. A stub registration commit cannot be fully green without the pack README, because `test_pack_isolation` asserts the root listing.
- **Impact**: write a workflow pack's registration commit with its README, and read the template's conventions-pack text as a starting point to rewrite.
- **Category**: convention
- **Entity**: LAK-C006
- **Home**: readme:plugins/prior-art/README.md
- **Enforce-via**: test
- **Verify-at**: tests/test_pack_isolation.py
- **Scope**: durable

### [2026-12-21] The whole-surface tests read shipped text that a builder's own tests cannot see, and one 40-second run found six kinds of leak
- **Context**: external-lessons-plugin: the builders' first runs of the whole-surface tests on each unit's files.
- **Finding**: one run caught a drive-letter path in a fixture, plan ids in test comments (`AC-08`, review ids `R3`), a decision cited as `(D1)`, a repository-layout path (the package's folder written without its `plugins/<pack>/` prefix, or `plugins/core/src/...`), a fenced line opening with `NAME=value`, and a pack short name in backticks. A one-letter YAML key before `\n` trips the audit's drive-letter pattern.
- **Impact**: name plants by their own labels (`H1`, `S2`) with two or more letters, build a forbidden shape from two parts, use a neutral path in fixtures and docs, put a placeholder or `${...PLUGIN_ROOT}` in shipped examples, and say so in the builder brief to save a gate cycle per round.
- **Category**: convention
- **Entity**: LAK-S020
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: tests/test_content_safety.py
- **Scope**: durable

### [2026-12-21] The printed-commands test pins the form of every command a shipped file prints, so a design's fallback command cannot appear in shipped text
- **Context**: external-lessons-plugin: the builders of the units that print commands, and the cold reads of their text.
- **Finding**: the test admits one form for a script call (`uv run --no-project python -B "<path>"` with the path in double quotes), refuses `-I` and `-P` on that form and a bare `python -I -B "<script>"` span, pins every `-m lemmi_ai_kit` line to Core's bare form, parses inline code that starts with a kit command (so `usage append --slug` in a sentence fails for missing flags), and wants `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/scripts/` for a sibling skill's script.
- **Impact**: check a design that names a printed command form against this test before builders copy it, and put a fallback (`python -I -B`) or an environment allowlist in prose.
- **Category**: convention
- **Entity**: LAK-S020, LAK-C003
- **Home**: skill:skill-creator
- **Enforce-via**: test
- **Verify-at**: tests/test_printed_commands.py
- **Scope**: durable

### [2026-12-21] A pipe inside a table cell is `\|`, and every command that splits the table on `|` must be fired on such a row
- **Context**: external-lessons-plugin: the plan format's tables, and a builder's lesson that a fix-round reader corrected.
- **Finding**: a GFM table cell holds a `|` (even in a code span) only as `\|`, so a command with alternatives (`--onboard [user|project|both]`) or a hook matcher (`Edit|Write`) must be escaped there or named in a sentence below. Once a format rule let cells hold `\|`, the printed command that reads the fourth `|`-field moved one column on such a row and the writer was told to delete a valid row. The builder's first lesson, a `[scope]` placeholder, was wrong; the escape is the rule. A table that a program's test parses by cell count cannot take a new column for a text change.
- **Impact**: escape the pipe, fire every splitting command on a row that holds one, and add a separate table for a new column.
- **Category**: convention
- **Entity**: LAK-S047
- **Home**: skill:extension-plan
- **Enforce-via**: test
- **Verify-at**: plugins/prior-art/skills/extension-plan/references/plan-format.md
- **Scope**: durable

### [2026-12-21] Derive each count from its table with a command, compare lists and not totals, and print a skill's planned ceiling beside its size
- **Context**: external-lessons-plugin: the build reports, the cold reads and the integrator's counts.
- **Finding**: a report's count sentence disagreed with its table (31 rows against "29 plus 1"; a brief said 25 suggestions against a true 21); a pack's script count goes stale the moment a unit adds one; and a count check compares totals, so a cut that removed the wrong block passed. Two SKILL.md files stood over their planned ceilings while under the audit's cap of 500, the only number any gate checks. A line-count ceiling is met by rewrapping and shortening the rationale already in the Anti-patterns table, not by dropping content, and the listing cap bounds a description plus `when_to_use` (1,434 of 1,536).
- **Impact**: print `wc -l` beside the planned ceiling in every build report, compare sorted number lists (a set difference in both directions with denominators catches wrong titles), and state the command instead of a number where the count can go stale.
- **Category**: convention
- **Entity**: LAK-S020
- **Home**: skill:skill-creator
- **Enforce-via**: script
- **Verify-at**: plugins/core/src/lemmi_ai_kit/cli.py
- **Scope**: durable

## Interaction & Workflow Friction

### [2026-12-21] A verification plan that lands mid-build arrives after the builder's first red run
- **Context**: external-lessons-plugin: the first unit's builder, whose fixture cases were written against a stub after the test cases landed.
- **Finding**: the fixture cases could only be shown red against a stub afterwards.
- **Impact**: a builder re-reads `test-cases.md` before the first red run when it exists and checks for it again before the commit; the brief says so.
- **Category**: interaction
- **Entity**: LAK-S028, LAK-S005
- **Home**: skill:orchestrate
- **Enforce-via**: template
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable

### [2026-12-21] A spec keeper races the builders it records and must re-measure its inputs at the close
- **Context**: external-lessons-plugin: the spec's overview and change rows, kept while units were built and fixed in parallel.
- **Finding**: three units wrote their change lists while one keeper worked, and four fixes landed in another pass's 20 minutes. One ruled change lands in many approved places (a trigger, run modes, a risk row, three cases), and a contract change must reach the shared fixtures first (a `better` row without `covers:` would have turned every case on it red for an unnamed reason; a new required input moves every old fixture to exit 2). Counting scripts had blind spots: ranges ("TC-80 to TC-83"), three-digit ids, and ids that collide across records (`S01` and `S-01`). A builder's "cases this touches" list is a starting set.
- **Impact**: re-measure the inputs (`wc -l` of the build reports) at the close, put what landed late in the next pass's rows, read the previous keeper's open-gap row before the brief's list, write a pending gate row so the next writer replaces only its verdict cell, give each change one row whose "Updated" cell names every place, decide a "detail" by what the keeper must edit, expand ranges and fire counting scripts at a planted case, qualify ids in shared records with the task slug, add a requirement id's matrix row to the test plan when a case's Source cell gains it, and search the case tables for the changed line's own name before closing a pass.
- **Category**: interaction
- **Entity**: LAK-S004
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/overview-and-changes.md
- **Scope**: durable

### [2026-12-21] Restarting a stopped worker: verify by command, check the file's mtime and list what is on disk
- **Context**: external-lessons-plugin: workers stopped by usage limits and API errors in the fix rounds and the measured runs, and restarted by the coordinator.
- **Finding**: a restart brief's "the worktree is clean" is a snapshot (the stopped worker's last write landed 5 seconds after its successor's first `git status` printed clean); a worker that dies after starting its fresh reader leaves the review on disk but unrecorded. Checkpoint lines that name each edit by block let a resumed worker re-check its edits by `grep` and go on (a run resumed from its checkpoint, told the folder in words, reran only the missing agent and left finished files byte-identical).
- **Impact**: compare the file's mtime with the end of the old transcript (an API-error last line means no second writer is alive), verify a predecessor's claimed fixes by rerunning the reviewer's own plant scripts at the new tip, run an uncommitted draft instead of trusting or redoing it, list `reviews/` before re-running a review, and keep a rehearsal script that a ruling turns into "the tests" in the spec folder, not the scratch folder.
- **Category**: interaction
- **Entity**: LAK-S029, LAK-S028
- **Home**: skill:agent-delegate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-21] Parallel analyses share one usage window and stop together, and workers should write files and return paths
- **Context**: external-lessons-plugin: the earlier analyses' sessions, read for the method, and this task's own wave plan.
- **Finding**: two or three deep analyses started together exhausted a 5-hour window within 6 to 44 minutes, twice, and a hand-off's "run one at a time" did not stop it; a project-local check cannot see a run in another project (one pair started 14 seconds apart). A Workflow sub-agent may be refused when it writes its final report into the spec folder, and workers that write no files return everything into the coordinator's context (about 310,000 characters for 5 agents). Analysis sessions stayed near 550k of context and overflowed in the follow-up planning. A resumed session repeats history in a new transcript file, a session with 0 human messages is a spawned worker, and under a slow safety check Bash calls, not tokens, measure the work.
- **Impact**: have a skill check for or serialise a concurrent run, have the writer return the text when its write is refused and the coordinator save it, delegate spec writing at the hand-off to planning, and count sessions by the first human message's timestamp, not by transcript file.
- **Category**: interaction
- **Entity**: LAK-S027, LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/fan-out-budget.md
- **Scope**: durable

### [2026-12-21] A worker whose report write is refused returns its lesson drafts as text, and then no file holds them
- **Context**: external-lessons-plugin: one builder's report body was refused by the harness, and its lesson drafts reached the coordinator only as text.
- **Finding**: the close cannot tell that unit's "no lessons" from "lessons lost", and later rounds of the same unit repeat its themes without showing whether a lesson of that round is gone.
- **Impact**: have the coordinator save a refused report's text where the worker would have, or list the unit as a gap, so a lesson is never in no file.
- **Category**: interaction
- **Entity**: LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/limit-recovery.md
- **Scope**: durable

### [2026-12-21] A run or a verdict holds for its own inputs: check a run against a case's preconditions before recording it, and write a re-fire's verdict with its SHA
- **Context**: external-lessons-plugin: the spec keeper's passes that linked measured runs and re-fires to test cases.
- **Finding**: a keeper wrote that a test case was running because the run was "the onboarding run"; the run's driver showed another scope, no planted value and another tree. A re-fire's verdict at one commit no longer covered a later fix that changed the fence it fired (one stop line) and added a resume line after it.
- **Impact**: read a run's driver (inputs, flags, tree) against the case's Preconditions and Input cells before linking them, and write a verdict with its SHA and what changed since, compared fence by fence, not file by file.
- **Category**: interaction
- **Entity**: LAK-S004, LAK-S005
- **Home**: skill:spec-driven-dev
- **Enforce-via**: prose
- **Verify-at**: plugins/core/skills/spec-driven-dev/references/overview-and-changes.md
- **Scope**: durable

### [2026-12-21] A brief written before a ruling carries the old ruling, so compare its time with the last ruling before dispatching it
- **Context**: external-lessons-plugin: prepared briefs dispatched late in the task.
- **Finding**: one prepared brief was written five minutes before a ruling that added a step, and dispatched as written it would have skipped that step.
- **Impact**: before dispatching a prepared brief, compare its modification time with the last ruling in the checkpoint, and re-read it against every ruling made since.
- **Category**: interaction
- **Entity**: LAK-S028
- **Home**: skill:orchestrate
- **Enforce-via**: prose
- **Verify-at**: plugins/orchestration/skills/orchestrate/references/brief-template.md
- **Scope**: durable
