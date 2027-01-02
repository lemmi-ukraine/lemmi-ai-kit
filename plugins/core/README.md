# Lemmi AI Kit Core

Project setup, the review of plans and of finished work, which tests to run, commit messages, branch switches and the lessons
saved at each close. Every pack that requires Core finds its shared pages, scripts and commands here.

| Skill | What it gives you |
|---|---|
| `kit-setup` | the kit's files in your project, filled in from what is there; also a team's map, the settings and an update of the packs |
| `plan-critic` | a plan or a spec challenged before you see it |
| `post-task-review` | finished work checked, its docs brought up to date, and lines that say which checks ran and, from git, what is left; a small task takes the short first page |
| `task-learnings` | what the task taught, saved in the project |
| `commit-message` | a commit message from the change, after a look for keys and private files; runs only when you type it |
| `branch-switch` | another branch, with your open changes kept |
| `ai-docs-lookup` | what an AI provider's own pages say today |
| `ai-changelog`, `ai-improvement-tracker` | a log of changes to rules and skills, and what each was expected to improve |

Some pages of `post-task-review` serve other skills too: the [list of the screens](skills/post-task-review/references/screen-list.md)
that a change touches, made before its code, and the questions for a [changed product prompt](skills/post-task-review/references/prompt-review.md).

Commands that a skill, or you through your agent, can run:

| Command | What it says |
|---|---|
| `settings` | each setting of the kit in a project, its value and whose it is ([Settings](#settings)) |
| `hook-check` | whether Core's hooks work on this computer, and with `--project` when your client last called the guards ([After an update of the host](#after-an-update-of-the-host)) |
| `leak-check` | which keys a commit would keep, by file and line, never the key itself; with `--history` in every commit there is |
| `spec-lists` | where the lists that one spec keeps by hand disagree |

[Every command, with its options](../../docs/working-on-the-kit.md#the-support-cli).

Install `lemmi-ai-kit-core@lemmi` with the host plugin manager. Skills are
canonical under this pack's `skills/`; do not copy them into a consuming project.

Project-specific rules and commands come from the consuming project's `AGENTS.md`.
Optional workflows in other packs are available only when those plugins are enabled.
The skills' script lines start with `uv tool run`, which needs uv 0.5.26 or newer (`uv --version`).

## FFF file search

Core bundles [FFF v0.12.1](vendor/fff/README.md) and a shared [MCP declaration](.mcp.json)
for Claude Code and Codex (Codex: unverified). The declaration names the launcher through
`${CLAUDE_PLUGIN_ROOT}`; Codex's MCP page, read on 2026-12-15 and not run, gives no variable for a
plugin server's arguments and no default working folder for it, and no run of FFF in Codex is on
record. There is no separate FFF installation, PATH configuration or
FFF download on first use. The six bundled binaries cover macOS, Linux and Windows
on x64 and ARM64, adding about 69 MB to the plugin payload.

The launcher uses the kit's existing `uv` runtime, uv 0.5.26 or newer, which must be available
to the agent client. The declaration starts it with `uv tool run --python "~=3.11" python -B -E`,
which ignores a `.venv`, a `.python-version`, a `uv.toml` and the `[tool.uv]` table of a
`pyproject.toml` in the session's folder or a folder above it, so the project the session is in
does not choose the Python that runs the launcher; `-E` makes that Python ignore the `PYTHON*`
variables. `uv` selects Python 3.11 or newer and can fetch that Python runtime
if it is missing. The launcher selects the bundled FFF binary, verifies its SHA-256
checksum and starts it over stdio without changing the consuming working directory.
It fails explicitly for unsupported platforms or damaged/missing binaries.

Plugin updates own the FFF version; FFF's upstream startup update check is disabled.
FFF retains its normal user cache locations and Git-root discovery. Existing user-level
FFF registrations may take precedence over this plugin; removing such a registration
through the host's MCP manager opts into the bundled version.

## Hooks

Core registers seven command hooks. Four are in [hooks/hooks.json](hooks/hooks.json): two on
`PreToolUse`, one on `PostToolUse` and one on `SessionStart`. The other three are for Claude Code only
and are in [hooks/claude-code-hooks.json](hooks/claude-code-hooks.json), the file the `hooks` key of
`.claude-plugin/plugin.json` names: one on `UserPromptSubmit` (see
[The README reminder hook](#the-readme-reminder-hook)), one on `SessionStart` after a compaction
(see [The compaction card hook](#the-compaction-card-hook)), and one in the background when a session
opens (see [The session counter](#the-session-counter)). The `PostToolUse` hook is registered once
for each file tool (Write, Edit and MultiEdit), each time behind a path filter. Each hook starts its
script through `uv`, which must be available to the agent client, as for the rest of Core.

| Hook | What it blocks | Default |
|---|---|---|
| `gate_learnings_drain` | Removing entries from the learnings store, the legacy buffer `.ai/learnings.md` or a top-level `*.md` file of `.ai/learnings/` other than its `README.md` (an Edit, MultiEdit or Write that drops entries, or a shell call shaped like a rewrite or a removal of the file), or rewriting a store file it cannot read, while no approved consolidation plan is recorded for the day. Adding entries is never blocked. | Registered whenever Core is enabled; there is no switch. |
| `gate_shell_prefix` | Shell calls (the Bash and PowerShell tools) that move the persistent working directory, start with a variable assignment, or shadow `cd`; by option, also three reads whose wrong answer looks right, a stored login that is read, an inline script that a shell can break, a `python -` with nothing to read, a commit or a push that skips a git hook, and a listed check piped into a filter. | Off by default: it does nothing until a project switches it on, except one message per session if its script is missing or fails. |
| `nudge_learnings_drain` | Nothing: when a session opens it prints a line if the learnings store is due for a drain, a line if the newest retrospective is overdue, a line if predictions wait too long for a verdict, and one to the person if the installed kit has an update waiting or was not checked for updates lately. | Off by default: it prints nothing until a project or a setting switches it on, except one message per session if its script is missing or fails or a line of the settings does not count. |
| `remind_memory_lessons` | Nothing: after a Write, Edit or MultiEdit of a memory note it adds one line to the session's context, which asks for a lesson in the note to be recorded in the shared intake as well. | Off by default: it prints nothing until a project switches it on, except one message per session if its script is missing or fails. |
| `remind_readme_reads` | Nothing: in Claude Code, with each prompt it adds one line to the session's context, which says to read a folder's README before editing under that folder, when git tracks a README below the project root. | Off by default: it prints nothing until a project switches it on, except one message per session if its script is missing or fails. |
| `reorient_after_compact` | Nothing: in Claude Code, after a compaction it adds a card of at most 2,000 characters to the session's context: the hand-off note the session wrote, else the newest that lists it, with its status and next step. It prints nothing when no note lists the session. | Off by default: it prints nothing until a project switches it on, except one message per session if its script is missing or fails. |
| `record_session_usage` | Nothing: in Claude Code, when a session opens, it counts in the background the earlier sessions of the project and of its git worktrees that no record holds yet, in the project's usage ledger. | On in every project that holds `.ai/`; off with `collect = false` in `.ai/kit-usage.toml`. |

**Where a hook reads its `.ai/` files.** In the kit project of the folder the session started in
(`CLAUDE_PROJECT_DIR`): the nearest folder from there up to the top of its git repository that holds
an `.ai/` of its own, which an `.ai/` holding only `tmp`, `handoffs`, `retrospectives` or `tasks` is not; else,
for a service a team map lists or a linked worktree of one, its team project; else the nearest folder
from there up that holds `.ai/`. So a switch file in a parent folder also governs a repository
below it that holds no `.ai/`. To keep a hook off there, give that repository its own switch file with
`"enabled": false`. That gives it an `.ai/`: its lessons and usage records then stay in it, and no
other switch file of the parent folder reaches it. A linked worktree of a bare repository, of a
submodule or of a repository whose git folder lies elsewhere is not taken for a listed service's: it
keeps its own usage records, and from its first record on, which gives it an `.ai/`, its lessons too.
Two such worktrees are taken for the listed service's all the same: one that is itself the folder
the map lists (`orders.git` with its worktree at `orders`), and one of a bare repository kept as
that folder's `.git` (`orders/.git`). One more does not keep its own records: where a repository
that is not bare keeps its git folder elsewhere under the name `.git`, a worktree that holds no
`.ai/`, below a folder that holds one, records its usage in the folder that holds that `.git`, and
its lessons stay with the folder above.
The compaction card hook looks in the folder the session started in first, and in a linked
worktree in its main worktree next ([its section](#the-compaction-card-hook)).

### Settings

A team sets a few things for everybody in the table `[settings]` of `.ai/team-kit.toml`, and a person for
all their projects in `~/.lemmi-ai-kit.toml`. The person's value counts, unless the team's `locked` names the
setting. Without either file nothing changes. `/lemmi-ai-kit-core:kit-setup settings` shows every setting with
its value and whose it is, and changes one; [the page behind it](skills/kit-setup/references/settings.md)
explains each. No setting switches off a guard, a permission rule or a skill.

### Hooks per host

What each hook is known to do on each host, one row per script. A host cell holds
`verified <date>, <host version>`, for one recorded run in which the hook's reply reached the
session, or `unverified`. The last column is what Codex's hooks page says differs there: read on
2026-12-15, not run.

| Hook script | Claude Code | Codex | What Codex's documentation says differs there |
|---|---|---|---|
| `gate_learnings_drain.py` | verified 2027-01-01, 2.1.358 | unverified | File edits arrive as `apply_patch`, which this guard does not inspect: it judges shell calls only, and they arrive as `Bash` |
| `gate_shell_prefix.py` | verified 2027-01-01, 2.1.358 | unverified | Every shell call arrives as `Bash`; no PowerShell tool is named |
| `nudge_learnings_drain.py` | verified 2026-12-18, 2.1.341 | unverified | Its sources, `startup`, `resume` and `clear`, are documented there. Its update arm reads Claude Code's plugin folders, so there it is expected to find none and say nothing (not run) |
| `remind_memory_lessons.py` | verified 2026-12-18, 2.1.341 | unverified | Its `if` field is not among the handler fields documented there, and it answers none of Codex's tools: the edit tool is `apply_patch` |
| `remind_readme_reads.py` | verified 2026-12-18, 2.1.341 | unverified | Not registered there |
| `reorient_after_compact.py` | unverified | unverified | Not registered there |
| `record_session_usage.py` | unverified | unverified | Not registered there, and it reads Claude Code's transcripts only |

A cell records one run and no lasting guarantee: a later change to the launcher or to a hook's code,
or another host version, can change what it records. The Claude Code cells come from headless
sessions, each with a configuration of its own and Core loaded from
the tree under test, in which a local stand-in for the model made the tool calls. The guards'
reasons came back as the refused calls' tool results, and the other replies are in the session's
transcript as `hook_additional_context` records; the memory-lesson hook was run for a Write, not for
an Edit or a MultiEdit. In a session with one script deleted, the missing-script message (see
[Registration](#registration)) reached Claude Code once, as a message for the user. The cells were
first verified on 2026-12-16 and again on 2026-12-18, after the launcher moved to `uv tool run`, with
Claude Code 2.1.341 on macOS. The two guards were run once more on 2027-01-01, when their commands got
[another ending](#how-a-command-ends), with 2.1.358 on Windows: in Git Bash, and in PowerShell through a
copy of the registration that names that shell. With a `uv` that exits 2 in front, a shell call, a Write
and an Edit went through in both, where the ending of before refused the shell call and the Write.
Nothing has been run in Codex.

Decided on 2026-12-16: a new hook is registered for Claude Code only, in
`hooks/claude-code-hooks.json`, and Core adds no hook for any other host; the hooks in
`hooks/hooks.json`, which Codex may offer (see [Registration](#registration)), stay in that file.
Hosts share no common form for hooks: their events, tool names and payloads differ, and a hook
nobody has run on a host promises a protection nobody has seen there. A recorded run on Codex
reopens this. The ruling is about which hooks there are. A fault in one of their commands is mended for
both hosts at once: on 2027-01-01 the two guards got [another ending](#how-a-command-ends).

### After an update of the host

The table above holds what was seen on one computer. Go through this list once on each of yours, and
again after Claude Code, `uv` or this plugin was updated.

1. **Do the scripts and their runner work here?** Run this, or have a session run it. In place of
   `${CLAUDE_PLUGIN_ROOT}` goes the folder of the installed Core plugin, the one that holds `hooks/`
   and `src/`:

   ```bash
   uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit hook-check
   ```

   It starts each hook in a throwaway project, a guard once more with a command that it has to let
   through, and prints a line for it, such as
   ``confirmed gate_shell_prefix.py: refused a planted `cd`, and let `ls -la` through``, or `unproven`
   with the reason. When that is a runner too old, update `uv`; when a script is missing or failed,
   update or reinstall the plugin and start a new session; when no answer came in time, run it once
   more, because a first start can wait for a Python. If `uv` is not found or cannot do its job, the
   command does not start, and no hook does ([what to do then](#when-uv-does-not-work)).
2. **Does the client call them?** That shows only in a real session, in what a hook leaves behind. For
   the two guards, start a new session in the folder that holds your project's `.ai/`, and have it run
   this, with that folder at the end:

   ```bash
   uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit hook-check --project "<absolute project root>"
   ```

   The lines below the count say when the client last called them there, from
   [the log of the two guards](#the-log-of-the-two-guards). The guards see this very call too. So in a
   new session `gate_learnings_drain.py: less than a minute ago` means that the client calls it, and an
   older time or `no call is noted there` that it does not. Run in a terminal of your own, it shows the
   calls of the last session there. The rest shows in this: that a refusal holds, and that the client
   calls the other hooks.

   | Hook | What to do | What it looks like |
   |---|---|---|
   | `gate_learnings_drain`, always on | on a day without an approved consolidation plan, which lets the call through, ask the session to run `rm .ai/learnings/no-such-lesson.md`, a file that is not there | the call comes back refused, with the guard's text; `No such file or directory` means that the guard was not called |
   | a hook that prints a line and that you switched on | let its moment come: open a session, send a prompt, save a memory note, compact | the session's transcript, below `~/.claude/projects/`, holds the line in a record of type `hook_additional_context` |
   | `record_session_usage` | open a session ten minutes or more after another one ended | `.ai/usage/ledger.jsonl` holds a line with the ended session's id |
3. **Confirmed in 1 and nothing in 2?** Then the client does not call the hook. `/hooks` shows what it
   has loaded. Look for `"disableAllHooks": true` in the settings, for a plugin that is switched off,
   and for a session that was open before the update.

### The shell-prefix hook

A prefix in front of a command defeats the permission rules that match on the bare command, and the
shell tools keep one working directory across calls, so one `cd` re-bases every later call. When a
project switches the hook on, it refuses three families of call, each with its own message:

- a move: `cd`, `pushd`, `Set-Location` or `Push-Location` to an absolute, home, variable or
  unreadable target, in any statement of the command (not only the first), in the string that `eval` or
  `Invoke-Expression` runs, or fed by a PowerShell pipe; and `cd` with no target;
- a shadow: a function, `function` keyword or alias that redefines `cd`;
- a leading assignment: `NAME=value` and its disguises `export`, `readonly`, `declare -x`,
  `env NAME=value` and, in PowerShell, `$env:NAME = value`, also behind a comment, `true;` or `:;`.

It is off by default because a default that suits one project breaks another: a project whose own
instructions tell sessions to start a command with an assignment or a `cd` would have them refused.
Read your project's instructions before switching it on.

The switch is a file in the project, `.ai/shell-prefix-hook.json`, read on every call. Every key is
optional:

| Key | Meaning | Default |
|---|---|---|
| `enabled` | `true` switches the hook on; `false`, or no file, and it does nothing, except one message per session if its script is missing or fails (see [Registration](#registration)). Any other value makes the file unusable: the call is allowed and one warning per call says so. | `false` |
| `deny_relative_cd` | Also refuse a relative target for `cd`, `pushd` and `chdir`. `cd .` stays allowed. | `false` |
| `deny_set_location` | Also refuse a relative target for `Set-Location`, `sl` and `Push-Location`. | `false` |
| `deny_powershell_assignment` | Also refuse a leading `$name = value` in the PowerShell tool. | `false` |
| `deny_misread_shell` | Also refuse, in the Bash tool, three reads whose wrong answer looks right (see below). | `false` |
| `deny_stored_login` | Also refuse a command that puts a stored sign-in out (see [Four options on commands](#four-options-on-commands)). | `false` |
| `deny_inline_script` | Also refuse a script given to an interpreter as an argument or a heredoc once it holds a quote, a backslash or a pattern, and `python -` with nothing to read. | `false` |
| `deny_skipped_git_hook` | Also refuse a commit or a push that tells git to run no hook, where a hook that could stop it is installed. | `false` |
| `allowed_forms` | A list of `{tool, folder, then}`: the one shape a strict project lets through although it starts with `cd`. | none |
| `deny_piped_check` | A list of the project's build, test and publish commands, such as `["uv run pytest"]`: also refuse one of them piped into a filter. | none |

Before you add a key, update the kit for everyone who shares the file: a hook that does not know a key
(1.4.0 or older for `deny_misread_shell`, 1.5.0 or older for the login, script and check keys, and every
release whose README does not name `deny_skipped_git_hook` for that one) warns on each call and judges
nothing, the `cd` rule included.

Each option names the spelling it governs, so a project that wants no relative moves sets both
`deny_relative_cd` and `deny_set_location`. A lax project is `{"enabled": true}`: a relative `cd`
stays allowed. A strict project allows a `cd` into one named folder, followed by `&&` and a build
command word, and refuses every other call that starts with `cd`, `Set-Location`, `NAME=value` or a
variable assignment (`app-dir` and `build-tool` are placeholders):

```json
{
  "enabled": true,
  "deny_relative_cd": true,
  "deny_set_location": true,
  "deny_powershell_assignment": true,
  "allowed_forms": [
    { "tool": "Bash", "folder": "app-dir", "then": ["build-tool"] }
  ]
}
```

The folder is spelled relative to the project root or by its absolute path; in a session started in a
service, whose team project holds this file, only the absolute one leads there. Separators, a trailing
slash and the case of a drive letter are normalised, `..` is never resolved, and the form must open
the command (later statements are judged on their own). A file the hook cannot use never blocks a
call and never passes in silence: the call is allowed and one warning message per call says what is
wrong with the file. The module docstring of `hooks/gate_shell_prefix.py` lists every shape the hook
deliberately does not cover.

`deny_misread_shell` is about commands that run and give a wrong answer. Each refusal names the
spelling to use instead:

- in zsh, a letter after `$name:` that zsh takes for a modifier, bare or in double quotes. With
  `ref=abc123`, `"$ref:tests/x"` becomes `abc123ests/x`, and the error looks like a missing file.
  Write `"${ref}:tests/x"`;
- in every shell, `$?` read straight after a pipeline whose last command only passes text on (`tail`,
  `head`, `cat`, `cut`, `sed`, `tr`, `sort`, `uniq`, `tee`, `wc`). It is the result of that last
  command, so a failed command before the pipe reads as 0. Write
  `<command> > <file> 2>&1; rc=$?; echo "exit $rc"`, or begin with `set -o pipefail;`. After `head` or
  `sed 1q` a 141 then means only that the pipe was closed early, and the form with the file gives the true
  result. A pipeline of only such commands and ones that print, such as `echo x | tee f`, passes;
- in zsh, `${PIPESTATUS[0]}`, which is empty there. zsh has `${pipestatus[1]}`.

A pipeline that ends in a command with an answer of its own, such as `grep -q` or `diff`, passes. A
group, parentheses, a loop or an `if` before the pipe is not judged, and a command that holds a `case`
is not judged at all. The shell is read from the `SHELL` variable of the hook's own process: if the
Bash tool is set to another shell, the hook does not see it. A script file that the command runs is not
read, and neither are the commands in a string given to `eval` or `bash -c`, in single or in double
quotes.

A few kinds of correct commands are refused as well; the module docstring names them. One is
`a && b | tail || echo $?`: when `a` fails, no pipeline runs, and `$?` is the result of `a`. Write
`set -o pipefail; a && b | tail || echo $?`, which also tells of a failed `b`, or, for the result of
`a` only, `if a; then b | tail; else echo $?; fi`. Both pass.

#### Four options on commands

The login, script, check and git hook options read each command of a call, in both shell tools, also in a
pipe, in parentheses and in a `$( )` inside double quotes. A text that only names such a command passes: an
argument, a commit message, a comment, a heredoc that no interpreter reads.

- **A stored login.** Refused: git's question to its credential helpers, the token of `gh`, printing,
  searching or copying a file of logins (git's two, the one of `gh` and `.netrc`; the module docstring
  names them), a secret out of the macOS keychain or the Linux keyring, and in PowerShell the credential
  module and the password vault of Windows. A push, `gh api`, a sign-in and a question whether there is
  one pass, and so do a search for the name of such a file and a copy onto it. It does not see a
  program outside its list, nor one that a session writes and starts by its path, and in one recorded
  case a stored login was taken in just that way: the option stops the usual commands and locks nothing.
  Leave it off in a project whose tools read a token by design.
- **An inline script.** Refused: `python -c`, `node -e`, `bash -c`, `powershell -Command` and a heredoc
  or here-string that such an interpreter runs, once the script holds a quote, a backslash or a pattern
  (`.*`, `.+`, `[^`, `(?`), also where the shell would have passed it on whole. Put it in a file and
  run that, in PowerShell with `-File`. `perl`, `awk` and `sed` are not judged. Refused too, with a text
  of its own: `python -` where no pipe, no file and no heredoc with a text stands, for it hangs until the
  call is cut off or ends with 0 and has run nothing.
- **A piped check.** Refused: a listed command whose output goes into `tail`, `head`, `grep`, `tee`,
  `Select-Object` or another command that passes text on or chooses lines, options between its words or
  not. Write `<command> > <file> 2>&1; rc=$?; echo "exit $rc"` and look into the file. A call that names
  `pipefail`, or in PowerShell `$LASTEXITCODE` without `-First`, passes, and so do the help and the version
  of a command, a list of its tests (`--collect-only`, `--listTests`) and a dry run.
- **A skipped git hook.** Refused: `git commit` with `--no-verify` or `-n`, `git push --no-verify`, and either
  one with `-c core.hooksPath=` and another folder, but only where the repository has a hook that this passes
  over: `pre-commit` or `commit-msg` for a commit, `pre-push` for a push. The refusal names those hooks. It
  says to repair what they report or, where that is not the session's to repair, to leave the commit undone and
  tell the person, who can skip a hook in a terminal of their own. The guard reads the repository's own files
  for that and starts no program. It does not see a hooks folder that only the person's global settings name, a
  hook manager that is switched off by a variable (`HUSKY=0`), the option out of a variable, an alias, a commit in a
  string that another program runs, or another command such as `git merge`. No case of a skipped hook is on record here; the option is there for a project whose hooks matter.

A command that holds a `case` is not read by the four.

A hook wired into a settings file reached windows that were already open, on their next call, in one
recorded case in another consumer: the delay was not timed, and for a plugin registration it is
unmeasured. So flip the switch when no peer session is mid-task. The hooks reference says: "Direct
edits to hooks in settings files are normally picked up automatically by the file watcher." It gives
no delay and says nothing about a plugin's own hooks file. This design differs in the part that
matters: the switch file is read on every call, so turning it on or off reaches every window that
already has the hook registered on its next shell call.

### The time the two guards take

Before a shell call both guards start, side by side, and before an edit the learnings guard alone. The call
waits for them, also while the shell-prefix hook is switched off. Measured once, on 2027-01-01, on one
computer: Windows 11, a processor with eight cores, Git Bash, uv 0.10.12 and the Python 3.12.13 that uv chose.
20 rounds, each row once in a round, with a call that neither guard refuses. These are the times of a busy
computer: test runs kept its processor at 100 % all the while. A quiet one is faster and was not measured.

| What was started | Median | Slowest of 20 |
|---|---|---|
| the shell, with nothing to do | 160 ms | 540 ms |
| the shell and Python, with no script | 470 ms | 1,120 ms |
| the shell, `uv` and Python, with no script | 720 ms | 1,380 ms |
| the learnings guard, for `ls -la` | 1,210 ms | 1,980 ms |
| the learnings guard, for an edit | 1,250 ms | 2,100 ms |
| the shell-prefix hook, switched off, for `ls -la` | 1,500 ms | 2,760 ms |
| the shell-prefix hook, switched on, for `ls -la` | 1,320 ms | 2,400 ms |
| both at once, the second switched off, for `ls -la` | 1,420 ms | 2,870 ms |
| both at once, the second switched on, for `ls -la` | 1,400 ms | 2,090 ms |

The differences between the last six rows mean nothing. From round to round another of them was the slowest:
it is chance that the hook reads slower switched off than on, and slower alone than both together.

Taken apart, just as roughly, by the medians of the differences within a round: the shell 160 ms, Python 310,
`uv` 250, and the script 440 in the learnings guard and 770 in the shell-prefix hook switched off. macOS: not
measured. Linux: not measured.

[The log below](#the-log-of-the-two-guards) came after this table. Reading and writing it takes 1 to 3 ms of a
shell call and nothing of an edit that passes. In a repository without a `.ai/` of its own beside hundreds of others
the learnings guard now looks for the project of a shell call too, for a tenth of a second, while the shell-prefix hook
does the same beside it, as before. Measured on the same busy computer with each script started 30
times before and after, the whole start takes as long as it did (0.29 s and 0.40 s without the shell and `uv`).

These times are a record and no limit. What a test holds is how many modules one start of each hook loads,
because that number does not move with the load of the computer. It counts a call about which the hook has
nothing to say, for the learnings guard a shell call and an edit: a hook that begins to load more for it turns
`tests/test_hook_registration.py` red.

### The log of the two guards

A guard that the client no longer calls is silent, and so is one that has nothing to say. So both guards leave
lines in `.ai/tmp/hooks.log` of the project whose `.ai/` files they read:

```text
2027-01-01T20:38:12Z gate_learnings_drain: let through, session 1a2b3c4d, 203 ms
2027-01-01T20:41:03Z gate_shell_prefix: refused (move), session 1a2b3c4d, 250 ms
```

| A line says | When it is written |
|---|---|
| `let through` | once a day (UTC) for each session, with the first shell call that the guard let through. An edit that the learnings guard lets through leaves none |
| `refused`, for the shell-prefix hook with the rule behind it | with each refusal |
| `failed (KeyError)` | each time the script fails, with the kind of the error |
| `switch file not usable` | once a day for each session, while the shell-prefix hook cannot use that file and so judges nothing |

Behind that stand the first characters of the session's id and the processor time of Python and the script. No
word of the call is in it. The shell-prefix hook writes nothing while it is switched off. Set-up makes the folder
`.ai/tmp/` with a `.gitignore`, so git lists no log. Where one of the two is missing, as in a fresh git worktree or
before the set-up, nothing is written, and neither
where a link stands in the place of `.ai/`, of the folder or of the file, because it could lead out of the project. A file of
more than 64 KB becomes `hooks.log.1`, in the place of an older one. A line that cannot be written is left out, and
the guard answers all the same. On Windows two guards that write at one moment can lose a line. The launch gate of
the pack Orchestration writes to this file too.

[`hook-check`](#after-an-update-of-the-host) shows the newest line of each guard. It proves that the client
called the guard, and not that it held a refusal.

### The drain-nudge hook

`nudge_learnings_drain` runs when a session opens (the `startup`, `resume` and `clear` sources) and
prints at most one line per arm, four arms under one switch.

- The drain arm speaks when the learnings store is due for a drain:
  `The lessons store holds N entries, last drain D days ago, so its sorting run,
  /lemmi-ai-kit-learning:learning-consolidator, is due (missing? install the plugin
  lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.`
- The retrospective arm speaks when the newest report in `.ai/retrospectives/` is old, or there is
  none: `The newest retrospective is D days old, so a new one,
  /lemmi-ai-kit-learning:session-retrospective, is due (missing? install the plugin
  lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.`, or
  `No retrospective is recorded, so a first one, /lemmi-ai-kit-learning:session-retrospective, is due
  (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first
  reply when a run is due.`
- The verdict arm speaks when predictions are open and none got a verdict for more than 25 days:
  `N predictions are open and the newest verdict is D days old, so a run that gives verdicts, the
  skill lemmi-ai-kit-learning:hypothesis-validator, is due (missing? install the plugin
  lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.`, or
  `N predictions are open, the oldest for D days, and no verdict is recorded, so a run that gives
  verdicts, the skill lemmi-ai-kit-learning:hypothesis-validator, is due (missing? install the
  plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is
  due.` That skill has no command to type: ask the session for it.

The three skills are in the pack Learning, which is installed apart from Core. When more than one line
is due, one reply holds them in this order. Each states what is due and ends with your wish to hear
of it, because the client shows these lines to the session and not to you. In a trial of thirty
sessions (Claude Code 2.1.358, 2026-12-30) every first reply passed a line with that sentence on, and
half of them the line without it. [The update arm](#the-update-arm)
speaks to the person and not to the session: in the terminal its line is shown on the screen. In the
VS Code panel it was not tried. The panel runs its own copy of Claude Code, and where Claude Code
runs under the Agent SDK a hook's `systemMessage` can arrive as an informational message, which the
program around it may drop, show briefly or wrap. The hook never blocks and exits 0 on every path.
`task-learnings` (its buffer-pressure check) and `learning-consolidator` (its cadence guard) say
what the drain arm says, but each speaks only when its skill runs, so a session
that ends without running them never shows it; this hook says it when the session starts. The
retrospective arm has no such counterpart: the cadence guard of `session-retrospective` only stops a
run that comes too soon after the newest report, and no skill says that a retrospective is overdue.

It is off by default. Except for the missing-script message (see [Registration](#registration)),
it prints nothing until the project holds `.ai/drain-nudge-hook.json` with
`{"enabled": true}`, or until [a setting](#settings) switches one of the first two arms on. The verdict
and update arms speak when at least one of the two is on. A line of the settings that does not count gives one message to the person, with
the hook off too: `lemmi-ai-kit: a setting does not count: ` and the first such line. The files are read at every session start, so a change takes effect at the next
session start and needs no change to the plugin. A file the hook cannot use (not UTF-8 JSON, not an
object, an unknown key, a value that is not a boolean) never blocks and never passes in silence: one
warning message says what is wrong with the file, and nothing else is checked.

Switched on, it counts the entries of the learnings store, in the order every reader lists it: the
legacy buffer `.ai/learnings.md` when it is there, then every `*.md` file directly under
`.ai/learnings/` but `README.md`, sorted by path. An entry is a `### [` heading outside a fenced
block, the count `lint learnings --list-entries` prints. It dates the last drain by the newest
`CONSOLIDATION` entry of `.ai/ai-changelog.md` whose `**Drained:**` count is above 0; an entry
without the line, or with a count that cannot be read, counts as drained. It prints when the store
holds more than 25 entries, or when it holds any and the last drain is 7 or more days old: the
numbers those two skills state, and a test fails when the hook or this section disagrees with them.
With no drain recorded the age rule stays quiet, and a store over the entry count prints
`no drain recorded` in place of the age. A part of the store it cannot read (a file it cannot open,
a file where the folder `.ai/learnings/` should be, a folder it cannot list) is never counted as
empty or skipped: the drain arm prints `intake not counted: <path> cannot be read` for the first
such part in that order, and no count. It reads no stash, branch or backup copy of the store. The setting
`remind-lessons` puts one number in place of both.

The retrospective arm reads the file names in `.ai/retrospectives/`, where `session-retrospective`
writes `{date}-retrospective.md`. Only a name of that form, `YYYY-MM-DD-retrospective.md` with a
real day, dates a report, and the newest date wins; the modification time is never read, because a
copy or a checkout gives every file one. Any other name is ignored, a dated one too (a kit report a
consumer project sent, or the skill's own `{date}-kit-report.md`), and a date in the future counts
as today. The arm
speaks when the newest report is 14 days old or more (or as old as the setting `remind-retrospective` says), the default window of `session-retrospective`,
and a test fails when the hook or this section disagrees with it. A folder that is missing, empty or
without such a name counts as no report. A folder it cannot list (the path is a file, for example)
is named, `retrospective not dated: .ai/retrospectives cannot be read`, and costs this arm alone.

The verdict arm reads `.ai/improvement-hypotheses.md`. An entry with the status `PENDING` is open,
unless a line of it says `DORMANT until`, the mark for a prediction that waits for an event. Every
other status is a verdict, dated by its `- **Resolution (YYYY-MM-DD)` line, and the newest date
wins; with no verdict at all the date heading of the oldest open entry counts. The 25 days are a
starting value. No ledger, or no open entry, and the arm says nothing. A ledger it cannot read is named,
`verdicts not dated: .ai/improvement-hypotheses.md cannot be read`, and so is one whose verdicts hold
no date at all: `... holds no verdict with a date`. Neither is taken for a run that is due.

Every session start pays one `uv` and Python start whether or not the switch is on, and the hooks
reference says Claude's first response waits for SessionStart hooks to finish. The reference says
the lines for the session go into Claude's context, so the operator sees them only if Claude
relays them. The update arm's line and the warning above are a `systemMessage`, which the reference
calls a "Warning message shown to the user": in one live session of Claude Code 2.1.341 (2026-12-16)
the screen showed it as `SessionStart:startup says: ...` and the request to the model did not hold it.
The VS Code panel and Codex were not tried.

#### The update arm

Claude Code updates a third-party marketplace by itself only when auto-update is turned on for it,
and says nothing while it is off. Installed from such a marketplace, the kit stays at its build until
somebody asks for an update. This arm says when to ask, from four files under Claude Code's plugins
folder and with no network call:

- `kit update waiting: Core A is loaded, B is fetched -> run claude plugin update
  lemmi-ai-kit-core@lemmi --scope S and every other @lemmi plugin that claude plugin list
  shows, each at its own scope, then /reload-plugins or restart Claude Code`, when the
  marketplace's copy of Core is another build than the one that runs. Installing one more pack is enough
  to get there: it fetches the marketplace and leaves Core as it is.
- `kit not checked for updates in D days -> run claude plugin marketplace update lemmi, then claude
  plugin update lemmi-ai-kit-core@lemmi --scope S and every other @lemmi plugin that
  claude plugin list shows, each at its own scope, then /reload-plugins or restart
  Claude Code`, when
  the marketplace was last fetched 14 or more days ago. It does not know whether there is an update. The
  check resets it, also when nothing is new.

Every kit plugin is updated, not Core alone: an older pack can name skills that Core no longer has.
S is the scope of the copy that runs. With Core installed at two scopes, the command without it can
update the copy that does not run, and the line would never end. Run the commands in the project's
folder. Until the last step an open window goes on with the old build, and `/clear` does not change that.

The arm reads Core's build alone, no other pack's. To update every pack and every
install of it, follow kit-setup's [updating-plugins.md](skills/kit-setup/references/updating-plugins.md).
To turn auto-update on and not see the second line again, use `/plugin` in the terminal, the
Marketplaces tab, `lemmi`.

The second line is not printed for a marketplace that is pinned to a branch or a tag, or whose
auto-update switch is on. The arm reads that switch only: with `DISABLE_AUTOUPDATER`, `DISABLE_UPDATES`
or `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` set, Claude Code updates nothing and the second line still
stays silent. Neither line is printed when the kit runs from a local folder or a read-only seed, when the
copy that runs was updated and only waits to be loaded again, or when one of the files is missing or
holds no build that can be compared. A file that is there and cannot be read is named in place of both:
`kit updates not checked: known_marketplaces.json below Claude Code's plugins folder cannot be read`.
So silence is not the same as up to date. In a linked git worktree Claude Code also
runs an install that the main checkout has at project or local scope: with no other install the arm
is silent there, and with a user install behind it the line can come twice, once for each scope.

The arm prints no changelog: what changed, and whether a change asks something of you, is in the
repository's `CHANGELOG.md`.

### The memory-lesson hook

`remind_memory_lessons` runs after a successful Write, Edit or MultiEdit (the `PostToolUse` event).
When the file written is a memory note, it adds one line to the session's context, next to the
tool result:

`Lesson in this note (gotcha, method, ruling), even amid status? Also record it now via task-learnings Step 5, generalised: no people, session ids or project names. Status and preferences may stay.`

The host keeps its auto memory on one machine, so a project lesson saved only there reaches no
teammate, no other machine and no worker. A worker is handed the notes' index, `MEMORY.md`, and no
note's text (seen in Claude Code 2.1.358 on Windows, 2026-12-30), so what an index line gives away is
known to a helper that you meant to be fresh. `task-learnings` already says that such a lesson goes to
the intake and never to memory alone, but only a session that loads the skill reads that; this hook
says it at the write. The line is a constant, the same for every note: the hook reads no note, so
it cannot tell a lesson from status and leaves that to the session. It names the step of
`task-learnings` that writes an entry, and no file. The hook never blocks, writes no file and exits
0 on every path. A test holds the line to at most 200 ASCII characters, resolves the step it names
against the skill, and fails when this section quotes another line than the hook prints.

A memory note is a file directly inside the `memory` folder of one per-project folder of the
host's configuration directory (`CLAUDE_CONFIG_DIR` when it is set, else `.claude` in the home
folder), other than the index `MEMORY.md`. Separators and the case of a drive letter are
normalised before the comparison. Not matched, so never answered: the index, a file in a subfolder
of `memory`, a sub-agent's memory folder, a memory folder the host keeps elsewhere (its
`autoMemoryDirectory` setting), and a note written by a shell command or outside the host, for
which the host runs no file-tool hook.

It is off by default. Except for the missing-script message (see [Registration](#registration)),
it prints nothing until the project holds `.ai/memory-lesson-hook.json` with
`{"enabled": true}`. The file is read at every memory-note write and at no other write, so a
change takes effect at the next note and deleting the file switches the hook off. A file the hook
cannot use (not UTF-8 JSON, not an object, a key other than `enabled`, a value that is not a
boolean) never blocks and never passes in silence: no line is added, and one warning message names
the kind of problem and repeats nothing from the file.

The hook is registered once for each file tool, and each registration carries the host's `if`
field with the path `~/.claude/projects/*/memory/*`, so the host starts the launcher only for a
write into a memory folder under the default configuration folder. Measured on 2026-12-07 in live
sessions of Claude Code 2.1.337 on one Windows machine: with that filter an ordinary write settled
in 5.6 ms with no launcher start, and a note write took 357 and 500 ms; without it every Write or
Edit started the launcher, 247 to 295 ms each. The script's own run took 119 to 190 ms, median 130
ms. The write itself is not held back, because the event follows it. A start that hangs is cut off
by the 10-second timeout, and that write gets no line.

The `if` filter reaches a path outside the working directory only in the `~/` (or an absolute)
form: a `**/` pattern matched nothing there in the trial, so try a new filter in a live session
before relying on it. The filter has two limits. A configuration folder moved with `CLAUDE_CONFIG_DIR` is not reached:
the filter names `~/.claude`, so no launcher starts there, although the script itself would
recognise the note. Whoever moved the folder copies the `PostToolUse` registration into a settings
file that is not committed, the user settings or `.claude/settings.local.json` in the project, and
not into the committed `.claude/settings.json`. The host keeps the local file out of git when it
writes the file itself; one made by hand needs an ignore line of its own. The copy has no `if`
fields and has the script's path written out where the plugin's own file names the plugin root, and
it then pays one launcher start on every Write, Edit and MultiEdit. That path holds the plugin's version folder,
so it is pointed at the new one after each Core update: until then the launcher finds no script,
exits 0 and the line stops arriving. A copy taken before the launcher said so stays silent then; a
copy of the current command says once per session that its script is missing (see
[Registration](#registration)), so copy the command again to get that message. And the filter on
MultiEdit was not tried in a live session: the note writes of the trial were a Write and an Edit.

To check that it fires: after a session saves a memory note, its transcript holds an attachment
record of type `hook_additional_context` that carries the call's tool-use id and the line, and a
debug log (`--debug-file`) shows a `Hooks: PostToolUse:<Tool>` line for each launcher start. Both
were seen in the live trial, for a Write and for an Edit of a note. Over many sessions,
`session-retrospective`, in the pack Learning, ships `scripts/memory_routing_join.py`, which
counts a project's memory-note writes in its transcripts and how many of them got the line. Not
established: whether a session acts on the line, which is one sentence in its context.

### The README reminder hook

`remind_readme_reads` runs when the user submits a prompt (the `UserPromptSubmit` event), in Claude
Code only. When git tracks a `README.md` below the project root, outside any `.ai/` folder, it adds
one line to the session's context with the prompt:

`Before you edit files under a folder that has its own README.md, read that README first: it may hold that folder's gotchas.`

A folder's README may hold that folder's gotchas, next to its code (a rule for one folder that only
Claude Code sessions need may live in a `.claude/rules/` file instead, which Claude Code loads by
place), and nothing loads a README by place: a session reads it or never sees it. This hook names
the moment to read one, at every prompt. The line is a constant: it names no folder and no README,
so the session decides which README its work needs. The hook writes no file and reads no README and
no prompt. Its script exits 0 on every path, and so does its registered command, whatever `uv` does
(see [Registration](#registration)). A test holds the line to one line of at most 200 ASCII
characters and fails when this section quotes another line than the hook prints.

It looks for a README with one call, `git ls-files -z -- '*/README.md' ':(exclude,glob)**/.ai/**'`,
run in the project folder. Git's `*` matches across folders, so a `README.md` that git tracks at any
depth below the root counts, and the root's own does not. One under a `.ai/` folder, the root's or a
nested one, does not count either: the kit seeds `.ai/learnings/README.md` in every project, and
counting it would add the line where no code folder has a README. A README on disk that git does not
track does not count, and the name is matched as written. When git is not installed, fails, takes
longer than 5 seconds, or the project is no git work tree, the hook adds nothing; so it does when no
README is tracked below the root outside `.ai/`. The call switches off git's file monitor and its
fetch of missing objects: the project's own git settings can name any program for either.

It is off by default. Except for the missing-script message (see [Registration](#registration)),
it prints nothing until the project holds `.ai/readme-reminder-hook.json` with
`{"enabled": true}`. The file is read at every prompt, so a change takes effect at the next prompt
and deleting the file switches the hook off; switched off, the hook starts no git. A file the hook
cannot use (not UTF-8 JSON, not an object, a key other than `enabled`, a value that is not a
boolean, a folder at its path) never blocks and never passes in silence: no line is added, and one
warning message names the kind of problem and repeats nothing from the file. The switch is a copy
of the drain nudge's, not shared with it.

It is registered for Claude Code only. The Claude Code plugin reference says the file the manifest's
`hooks` key names is "Loaded together with `hooks/hooks.json`", so Claude Code runs this hook beside
the others. Codex picks one manifest, `.codex-plugin/plugin.json` before `.claude-plugin/plugin.json`
(its source, read on 2026-12-14 and not run), finds no `hooks` key there and loads `hooks/hooks.json`
alone, so it never reads this hook. A test pins that layout: the Claude manifest names
`hooks/claude-code-hooks.json`, the Codex manifest has no `hooks` key, the plugin has no root
`plugin.json` that Codex would read first, `hooks/hooks.json` registers the same hooks as before, and
the Claude-only file registers this one, the compaction card and the session counter alone. Removing the Codex manifest, or
adding a `hooks` key to it, would change what Codex loads.

Every prompt pays one launcher start, switched on or off: Claude Code waits for the hook before the
prompt goes on. Measured on one macOS machine on 2026-12-14, five sets of 21 runs each in a project
of 645 tracked files, the registered command took a median of 27 to 29 ms switched off and 35 to 38
ms switched on, and the script alone 17 to 22 ms off and 25 to 27 ms on, the one `git ls-files` call
included. A much larger repository and Windows were not measured.

To compare before and after: `session-retrospective`'s extractor counts README reads per session,
main thread and sub-agents apart (`knowledgeUse.homeReads`: a Read of a `README.md` inside the
project root other than the root's own, and shell reads apart). A live session received the line
on 2026-12-16 (see [Hooks per host](#hooks-per-host)). Not established: whether a session acts on it.

### The compaction card hook

`reorient_after_compact` runs after a compaction, automatic or manual (the `SessionStart` event with
the source `compact`; a payload with any other source prints nothing), in Claude Code only. It adds
a card of at most 2,000 characters to the session's context, so the session finds where its task
stands without reading its hand-off note again and again: one session read one note 12 or more
times across 8 compactions.

The card shows the newest note in `.ai/handoffs/` that the session wrote: the one whose `Written:`
line names the session's id and no other id of its `Sessions:` line. When the session wrote none, it
shows the newest note whose `Sessions:` line lists the id, and its first line says that another
session may have written that note, about that session's work. It quotes the note's `Written:` line,
its `**Status:**` line, its `- **Not done` line, with the first indented item below it when the
label holds nothing or the line ends in `:`, and from `## Continue` its `Next step:` line, else the
section's first line that is not the "Paste into" prompt; a line the note lacks is left out. Last
comes one line naming `AGENTS.md` or `CLAUDE.md` when either changed after the review start of the
note's task, which it names too; `post-task-review` records that start in `.ai/tmp/review-starts/`. In
a linked worktree a file modified before the worktree's `.git` file, or up to a minute after it,
counts as written by git, not as a change. git writes that file when it makes the worktree and again
when `git worktree move` moves it, so an edit made in the worktree's first minute, or before a move,
is not named.

When no note lists the session, the hook prints nothing. It names no other task's note or review
start, because the session could take it for its own: of 41 compactions counted in one project, 3 had
a note of the session's own, and at 26 a list of open review starts would have shown another task's.

Every line taken from a note starts with `> `, and the card's first line says those lines are quoted
from the note and are not the hook's own words; a character that is not printable is printed as
`?`. When the lines are longer than the cap, the card keeps them in that order but skips each one
that would take it past the cap, so a shorter line after it may still be kept; a Not done line and
the item quoted with it are kept or skipped together. A last line says how many lines were left out.

It reads the project folder (`CLAUDE_PROJECT_DIR`, else the payload's `cwd`; outside a linked
worktree, then its kit project when that is another folder, which for a service a team map lists,
with no `.ai/` of its own (none, or one that holds only working files), is its team project) and
then, when that folder is a linked worktree, the main
worktree: a file git does not track is in its own worktree
alone, and the kit's skills expect `.ai/handoffs/` and `.ai/tmp/` to be ignored, so notes and
records written in the main worktree are not in a linked one. When that main worktree holds no
`.ai/` of its own, it reads the linked worktree's kit project last, for a listed service its team project, where
the session's notes and records then go. Of two notes the session wrote, or
of two that only list it, the one in the folder read first wins over a newer one; a note
the session wrote, in any of them, wins over one that only lists it. It finds the main worktree
without starting git: the linked worktree's `.git` file names its git folder, whose `commondir`
file names the repository's, each path resolved past its symbolic links as git resolves it. A note
it cannot use (not UTF-8, larger than 256 KiB, not a regular file) is passed over for the next one;
a file in the hand-off folder's place holds no note, and a hand-off folder it cannot list prints
nothing.

It is off by default. Except for the missing-script message (see [Registration](#registration)),
it prints nothing until the project holds `.ai/compaction-card.json` with
`{"enabled": true}`; the first folder it reads that holds the file decides. Switched
off it starts no process and opens only the switch file of each folder it reads, and in a linked
worktree also its `.git` file and the `commondir` file. Finding the kit project lists each `.ai/` it
meets, to tell whether it holds only working files: once, but in a linked worktree the main worktree's
up to twice. Outside a linked worktree, where no folder up to the git top holds an `.ai/` of its own,
and in one where the main worktree holds none either, it also lists the folder above the git top, in
a linked worktree the one above the main worktree too, and
reads the team map files there. The file is read at every compaction, so a
change takes effect at the next one and deleting the file switches the hook off. A file the hook
cannot use (not a regular file of at most 4 KiB, not UTF-8 JSON, not an object, a key other than
`enabled`, a value that is not a boolean) never blocks and never passes in silence: no card is
printed, and one warning message names the kind of problem and repeats nothing from the file. The
switch follows the README reminder's, with the checks a note gets added, and is not shared with it.

It is registered for Claude Code only, beside the README reminder in `hooks/claude-code-hooks.json`,
with the matcher `compact`, and its command ends in `exit 0` (see [Registration](#registration)).
Every compaction pays one launcher start, switched on or off. Measured on one macOS machine on
2026-12-16, one run each with the files in the file cache: the registered command took 0.026 s
switched off, over 200 notes as over 2,000; switched on, 0.035 s over 200 notes of about 11 KB and
0.083 s over 2,000 when no note names the session, so every note is read, and 0.026 s and 0.031 s
when the newest note is the session's own. A cold cache and Windows were not measured.

Tried on 2026-12-16 in headless Claude Code sessions with no tools: with the hook's first build in a
project folder, and with its second, before this build's last small fixes, in a linked worktree
whose note and switch file were in the main worktree. Asked after a manual `/compact`, the model
gave the note's path and its next step, which it could not name before the compaction; switched
off, the hook ran, printed nothing and exited 0. Not tried: an automatic compaction, an editor or
terminal session, the card of a note another session wrote in a live session, and Windows. Not
established: whether a session reads its notes less often with the card.

### The session counter

Each session is counted after it ended, with nobody asking: which tools, skills, commands, programs and
Workflow runs it used and how often, and its tokens. When a session opens, the hook starts in the
background ([Claude Code's hooks page](https://code.claude.com/docs/en/hooks#run-hooks-in-the-background)),
so the session does not wait for it; nor does its registration's `timeout` of 600 seconds stop it, because
Claude Code cancels no background command hook at its timeout. It looks for transcripts of the folder the session opens in,
and of the same folder in the repository's other worktrees, that changed after their session's newest
record and were quiet for 10 minutes, and writes one record for each to `.ai/usage/ledger.jsonl`, the
longest quiet first. A session changes when its helpers write too: Claude Code keeps their transcripts under
`<session>/subagents/` beside the session's own ([where Claude Code keeps
them](https://code.claude.com/docs/en/claude-directory#cleaned-up-automatically)). So the last session of a day is counted at the next start. A session that goes on after
its record is counted again, and the newer record replaces the older one for every reader. A start that is
stopped halfway, as at the end of a short headless run, keeps what it wrote, and the next start does the
rest. That rest can wait: a project that only ever runs short headless sessions (`claude -p`) may end each
run while the counter still reads the same long session, which goes first as the longest quiet, so that no
session after it is counted until a longer session runs there or the retrospective's sweep counts them. A
start with nothing to count writes nothing. One that finds the folder a stopped run left,
`.ai/tmp/usage-recorder/`, removes it as a count does, with the ignore file and the lock that a count places;
where git does not ignore the ledger, the folder stays, and git ignores it by its own ignore file. The first start after an update counts every session that Claude Code still keeps, by default those
of the last 30 days ([`cleanupPeriodDays`](https://code.claude.com/docs/en/settings-reference#cleanupperioddays)),
and in a busy project it works for some minutes.

**Git worktrees.** The sessions of all worktrees of a repository are counted together, in the ledger of its
main folder, because a worktree's own ledger goes when the worktree is removed. That takes in each worktree
that git lists and each one that `claude --worktree` made under `.claude/worktrees/`, also after Claude Code
removed it ([Claude Code's worktrees page](https://code.claude.com/docs/en/worktrees#clean-up-worktrees)). A worktree that
you placed elsewhere and removed before the next start is not counted, and the retrospective's sweep does
not find it either. Where the main folder holds no `.ai/`, a worktree counts its own sessions alone.
So does a start in a subfolder that the main folder lacks. A subfolder that you start Claude Code in counts
as a folder of its own: a start there counts its sessions, into the same ledger. A folder in no git repository
counts into the nearest folder above it that holds `.ai/`, as a hand-off there would: where your home folder
holds an `.ai/`, a session in a plain folder below it is counted in your home folder's ledger.

**One folder for two projects.** Claude Code keeps the transcripts of a folder in `projects/<project>/`,
named by its path with `-` for every sign but a letter or a digit ([where Claude Code keeps
them](https://code.claude.com/docs/en/sessions#where-transcripts-are-stored)). So two projects whose paths
differ only in signs, as `shop-api` and `shop_api`, share one folder of transcripts, and each counts the
sessions of both. Two limits follow from the same page. A name longer than 200 signs Claude Code cuts at 200
and ends with a hash of the path, and the counter does not cut it: such a folder is not found from another
worktree, so the sessions of a worktree placed elsewhere with a path that long are counted only by a start
in it, and so are those of a main folder with a path that long. And with
[`CLAUDE_CODE_PROJECT_DIR_NAME`](https://code.claude.com/docs/en/sessions#name-the-project-directory-yourself)
every project started under one configuration keeps its transcripts in one folder, so each counts the
sessions of all.

**Hook runs are not counted.** A transcript names a hook when it failed, was cancelled, refused a call or
added text, and after `Stop` hooks it holds a line that says how many ran; the kit has no `Stop` hook, and
every other hook that ran and said nothing leaves no trace there. The two guards keep
[a log of their own](#the-log-of-the-two-guards), which is not counted either.

**What is kept.** Counts, names, dates and ids, never message text or a path. A program's name is the first
word of a shell command as typed, without its path and its arguments; known forms of tokens and addresses
are left out. Git ignores the file: where a project set up by an older kit has no `.ai/usage/.gitignore`,
the hook places it. Where a link stands in the place of `.ai/`, or of a file or folder that the hook writes
in it, the hook counts nothing, because the link could lead out of the project. The hook shares nothing. **In
a team that shares its records (`share = true`), the next hand-off, task close, lessons run or sweep shares
these too: every session of this month and the last, also one that nobody closed.**

**Switch it off** for a project with one line in `.ai/kit-usage.toml`: `collect = false`. Then the hook
counts nothing, and a count already going stops before its next session. The line is read in one place, the
folder whose ledger takes the sessions: the repository's main folder, for all its worktrees, and in a team the
team project, for all its services. A line in a worktree or in a service of a team is not read. Do not make an
`.ai/` folder there for it: a folder whose `.ai/` holds that file becomes a project of its own, so its lessons,
its hand-offs and the records of its hand-offs and closes stay there, out of the main folder or the team
project, and can go with a worktree when it is removed. A hand-off, a sweep that somebody runs and the close of a task with a spec or a hand-off still
record; the close of a smaller task records nothing, so its sessions wait for a sweep. A file
that cannot be read counts as off. For yourself alone, leave that line uncommitted in your own copy
of the main folder or of the team project, or set Claude Code's `disableAllHooks` to `true` in your user settings. That switches off
every hook of every plugin, the kit's guard of the learnings store among them; and it does not hold in a
project whose own settings set it to `false`, nor for the hooks an administrator set
([Claude Code's hooks page](https://code.claude.com/docs/en/hooks#disable-or-remove-hooks)).

### Registration

A plugin update's new registration is not assumed to reach a window that is already open: restart
it. The plugin documentation says the running session keeps the versions it already loaded, that the
next session loads the update, and that `/reload-plugins` loads a change into a session that is
already open. The hooks reference says nothing about when a plugin's hooks file takes effect in an
open window, and loading these registrations with `/reload-plugins` was not tried here, so a new
session is the safe assumption.

The Codex manifest declares no hooks, which is not the same as no hooks for Codex. Codex's plugin
documentation says Codex "discovers `hooks/hooks.json` by default" when the plugin's manifest does
not define hooks, that it skips a plugin's hooks "until the user reviews and trusts the current hook
definition", and that it "also sets `CLAUDE_PLUGIN_ROOT` and `CLAUDE_PLUGIN_DATA` for compatibility
with existing plugin hooks". Every hook in `hooks/hooks.json` may therefore be offered to a Codex user;
the README reminder and the compaction card, in the Claude-only file, are not (see their sections). They have not been
run in Codex here, so whether they work there, with Codex's own tool names and payloads, is not
established. Codex's source, read on 2026-12-07 at release 0.174.0 and not run, says two things about the
memory-lesson hook. A handler key Codex does not know, such as that hook's `if` field, is dropped without
a message, so the file still loads and the other hooks are kept. And Codex names its edit tool
`apply_patch` and accepts `Write` and `Edit` as matcher names for it, so there the hook's launcher starts
after each edit and prints nothing, because the payload's tool is none of the three the hook answers.
Codex's hooks page, read on 2026-12-15 and not run, says the same of the learnings guard: a file edit
arrives as `apply_patch`, which the guard does not inspect, so on Codex it judges shell calls only and
nothing but `learning-consolidator`'s own stop for approval stands between a file edit and the
entries. It also says that a plugin update that changes a bundled script needs a new review, even
when the hook definition stays the same. [Hooks per host](#hooks-per-host) lists what is known for
each hook on each host.

Every registration fails open. Without care, a missing script (a moved plugin folder, an update that
renamed a file) makes Python exit 2, and the hooks reference says "Exit with code 2 to block the
action", so every call the matcher covers would be blocked. Each command is therefore a short launcher:
it checks that the script file exists and runs it with `runpy` when it does. With the script present,
its own output reaches the harness unchanged, and the launcher does nothing more. With the script
missing the command
exits 0 in sh, Git Bash and PowerShell, and says once per session and script that the hook does
nothing: one JSON object whose only field is a `systemMessage` that names the missing script's path
and says to start a new session, then to update or reinstall the plugin if the message comes back.
Later calls of that session for that script print nothing. What was said is kept as an empty folder,
named by a hash of the session id and the script's path, in the temporary folder (`TMPDIR`, else
`TEMP`, else `/tmp`; a relative value is read from the root of the file system, never from the
project), and the system's own cleanup removes it. When the payload holds no session id, or that
folder cannot be made, nothing is printed, as before this message existed: printing without the
folder would repeat it on every call. The launcher reads the payload to its end before it decides,
as every hook script does.

A script that is there and fails inside itself says so in the same way: exit 0, so the call goes on,
and once per session and script a `systemMessage` with the script's path and the kind of the error,
such as `KeyError`. The error's own text stays out, because it can quote the call. Without that
message a guard that judged nothing looks like a guard that found nothing. Two failures stay outside
it. A script that does not compile, or that breaks before it reads the payload, ends with exit 1 and
has no message of its own; behind a guard's command that is silent, and only
[`hook-check`](#after-an-update-of-the-host) names it. And `record_session_usage` runs in the background
and hands its child's output to nobody, so no message of its own could be seen.

The launcher runs under `python -P`, which keeps the working directory off the import
path: with `-c` alone, a file named `json.py` in the project would be run in place of the module. The
same flag keeps the script's own folder off the import path, so a hook script is one file that
imports only the standard library: a sibling module would not be found, the script would exit 1,
which blocks nothing, and the hook would go quiet. A test pins that for every hook script.

Each command starts that Python with `uv tool run --python "~=3.11" python -B -E -P -c`, followed by
the launcher. `uv tool run` ignores a `.venv`, a `.python-version`, a `uv.toml` and the `[tool.uv]`
table of a `pyproject.toml` in the folder the hook runs in, which is the session's current folder,
and in every folder above it. So neither a project nor a checkout that a session moved into with
`cd` chooses the Python that runs a hook, and a project whose uv settings ask for another uv version
does not make the guards refuse its calls; uv's own settings in your user folder still apply. `-E`
makes that Python ignore the `PYTHON*` variables. `tests/test_interpreter_traps.py` starts each
launcher in front of each of those files, with the form the hooks had before, `uv run`, as its
control. The form needs uv 0.5.26 or newer: an older uv reads `python` as a package to install,
finds none and exits 1, so the hooks guard nothing until uv is updated
([FAQ](../../docs/faq.md#a-session-starts-with-a-hook-error-python-was-not-found-in-the-package-registry)).

#### How a command ends

Before a tool call the exit code of a hook is an answer too. Claude Code's hooks page
([Exit code output](https://code.claude.com/docs/en/hooks#exit-code-output), read on 2027-01-01) says of
exit 0 that "Claude Code applies any JSON output fields your hook printed, and the action goes ahead
unless those fields block or deny it", of exit 2 that "Claude Code stops the action", and of any other
code that it is a "Non-blocking error". The two guards refuse by a JSON reply with exit 0, never by an
exit code. So behind the launcher their commands end with `exit 0`: whatever `uv`, Python or a script
ended with, only the reply of a guard stops a call. In sh, Git Bash and PowerShell that ending gives 0
also when `uv` was not found, was no program or was killed. The commands in
`hooks/claude-code-hooks.json` end so too: on `UserPromptSubmit` an exit 2 "rejects the prompt", and a
compaction needs no error beside the one at the start of the session.

The commands of `nudge_learnings_drain` and `remind_memory_lessons` end with `exit $LASTEXITCODE`
instead, which passes the last exit code on in POSIX shells (where the variable is empty and `exit`
reports the last command's status) and in PowerShell (whose `-Command` otherwise reports 1 where the
script exited 2). On their events, the start of a session and the moment after a write, an exit 2 blocks
nothing ([event by event](https://code.claude.com/docs/en/hooks#exit-code-2-behavior-per-event)), and
the first is where the terminal can show that `uv` does not work (below). A test holds each ending to its
event.

[Codex's hooks page](https://learn.chatgpt.com/docs/hooks), read the same day, gives both codes the same
meaning before a tool call: "Exit `0` with no output is treated as success", and a 2 refuses the call. Nothing
was run there. Another event or another host can read a code in its own way, so look it up before you register
a command for it.

Claude Code's page also has a form for a hook with no shell: when `args` is present, "`command` is resolved as
an executable and spawned directly with `args` as the argument vector, with no shell involved". Core does
not use it, and a test holds the keys of each hook. The exit code of `uv` would be the hook's again, so a
`uv` that ends with 2 would stop every call, and Codex's page names no `args` for a command.

#### When `uv` does not work

Not protected: `uv` itself. Without one that works no hook runs, and often nothing tells you. **To know
whether the hooks work here, run [`hook-check`](#after-an-update-of-the-host).** It starts each one and says
whether it answered. Where that command does not start, count the hooks as off: the shell's error or uv's
says why, and `uv --version` says whether `uv` is there and new enough, not whether it finds a Python.

A `uv` that is not on the `PATH` is a shell error, 127 in a POSIX shell and 0 in PowerShell, where `uv`
never set the `$LASTEXITCODE` that is passed on. A `uv` that starts but cannot do its job exits 2: no Python
3.11 or newer, a cache folder it cannot use and a configuration file of uv's own in your user folder that it
cannot read each gave exit 2 when tried; a project's uv files are not read. None of this stops an edit, a
shell call or a prompt: a test starts the commands of the guards, the README reminder and the compaction card
in each shell with a stand-in `uv` that exits 2. Up to release 1.6.0 the guards' commands passed that 2 on,
and every edit and shell call was refused until `uv` worked.

- **What is off while it lasts:** everything a hook does. The learnings guard refuses no removal of
  lessons, a project's shell-prefix rules refuse nothing, and no reminder comes.
- **What you see in the VS Code panel:** nothing. The part of the extension that draws the chat has no code
  for a hook that failed (read in version 2.1.358 on 2027-01-01; no session was started there). If you work in
  the panel, run `hook-check`, or have the session run it.
- **What you see in the terminal:** the error, at the start of a session (a new one, a resumed one, or after
  `/clear`), if `uv` gives up within the hook's 10 seconds, whether the nudge is switched on or not. The hooks
  page says of an exit 2 there: "You see the stderr under a `<hook name> hook failed` notice in the terminal
  transcript". In the saved transcript it was a record of type `hook_non_blocking_error`, and so was the exit
  1 of a `uv` too old.
- **Where the terminal shows nothing either:**
  - before an edit, a shell call or a prompt, because those commands end with 0;
  - in a session that is open when `uv` breaks, until the next start;
  - at the start of a forked session (`--fork-session`, `/fork`, `/branch`), for which the nudge is not
    registered;
  - when `uv` needs longer than the 10 seconds, as it can with no network;
  - on Windows without Git Bash, when `uv` is not found or is a file that Windows cannot start, because
    PowerShell passes a 0 on.

When uv has to fetch a Python and there is no network, or it does not answer, giving up can take longer than the
hooks' 10-second timeout. Claude Code then "cancels it and discards its output"
([Timeouts](https://code.claude.com/docs/en/hooks#timeouts), read on 2027-01-01), so uv's error is not shown,
and each edit and shell call goes through unchecked after a wait of up to 10 seconds. Tried that day on one
Windows computer with the command of a session's start: where the host name was not found, `uv` gave up after
6 to 14 seconds, in 18 of 36 starts too late; where the connection was refused, all 30 starts were too late.
Once you have a network, run `uv python install 3.11` in a terminal: then `uv` has its Python, and the hooks
need no network.

On Windows without Git Bash a guard that is stopped blocks the call: there, for a command hook before a tool
call, the hooks page says "only exit code 0 or 2 counts as this hook's verdict", and a hook that was stopped
gave none. A crash, a script that does not compile and a `uv` too old no longer fall under that rule, because a
guard's command ends with 0. The `onFailure` field (`"continue"` or `"block"`, Claude Code v2.1.295 or later)
says whether the action goes ahead when a hook fails; Core sets neither value, and choosing one is left to
whoever deploys it.
