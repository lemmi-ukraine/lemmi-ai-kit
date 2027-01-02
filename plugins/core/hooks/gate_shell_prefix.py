"""PreToolUse guard for the Bash and PowerShell tools: refuse the calls that move the persistent
working directory, start with a variable assignment, or shadow `cd` - in the projects that switch it on.

It is OFF until a project turns it on, and when it is on it refuses three families of call:

  MOVE        `cd`, `pushd`, `Set-Location` or `Push-Location` to an absolute, home, variable or
              otherwise unreadable target, wherever it sits in the command (after `&&`, `;` or a
              newline, in a loop, an `if` or a brace group, in the string that `eval` or
              `Invoke-Expression` runs), and `cd` with no target (home) or `-`. In PowerShell a
              target that comes through a pipe counts: a quoted text is read like an argument, and
              what a command puts out is unreadable.
  SHADOW      a function, `function` keyword or alias that redefines `cd`.
  ASSIGNMENT  a leading `NAME=value`, and its disguises `export`, `readonly`, `declare -x`,
              `typeset -x`, `env NAME=value` and, in PowerShell, `$env:NAME = value`.

One option of its own, `deny_misread_shell`, adds the commands whose wrong answer looks right (see
MISREAD SHELL below), and four more read what each command of the call is (see FOUR OPTIONS ON
COMMANDS below).

Why these. A prefix in front of the command defeats the permission rules that match on the bare
command, so every allow-listed command prompts again. And the Bash and PowerShell tools keep ONE
working directory across calls, so one move silently re-bases every later call in the session. A
refused shape is retried in a new disguise, which is why the shadows and the assignment disguises
are rules of their own and why every statement of the command is judged, not only the first.

THE SWITCH. `.ai/shell-prefix-hook.json` in the project folder: the kit project of
`CLAUDE_PROJECT_DIR` (`kit_folder`, a listed service's team project), or the `cwd` of the payload,
as it is, when the variable is absent. The file is read on every call, so nothing is cached, a
change needs no restart and no change to the plugin, and the state of the switch can be read from
the file without running anything. It is a JSON object, and every key is optional:

  enabled                      true switches the hook on. Absent or false: the hook does nothing at
                               all. Any value that is not a boolean makes the file unusable, as
                               below: one warning per call, and the call is allowed. (default false)
  deny_relative_cd             also refuse a relative target for `cd`, `pushd` and `chdir`.
                               `cd .` moves nowhere and stays allowed. (default false)
  deny_set_location            also refuse a relative target for `Set-Location`, `sl` and
                               `Push-Location`. (default false)
  deny_powershell_assignment   also refuse a leading `$name = value` in the PowerShell tool;
                               `$env:` assignments are always refused. (default false)
  deny_misread_shell           also refuse, in the Bash tool, a modifier letter after `$name:` and
                               `PIPESTATUS`, both in zsh only, and `$?` read straight after a
                               pipeline whose last command only passes text on. (default false)
  deny_stored_login            also refuse a command that puts a stored sign-in out. (default false)
  deny_inline_script           also refuse a script given to an interpreter as an argument or a
                               heredoc once it holds a quote, a backslash or a pattern, and
                               `python -` with nothing to read. (default false)
  deny_skipped_git_hook        also refuse a commit or a push that tells git to run no hook, where one
                               that could stop it is installed. (default false)
  allowed_forms                a list of {tool, folder, then}: the one call shape a strict project
                               lets through although it starts with `cd`. (default: none)
  deny_piped_check             a list of the project's build, test and publish commands, each a text
                               such as "uv run pytest": also refuse one of them piped into a filter.
                               (default: none)

Each option names the spelling it governs: PowerShell reads `cd` as an alias of `Set-Location`, so a
project that wants no relative moves at all sets both `deny_relative_cd` and `deny_set_location`.
Absolute, home, variable and unreadable targets are refused under every spelling, options or not.

An allowed form is `cd <folder> && <word> ...` where `tool` is Bash or PowerShell, `folder` is ONE
folder under the project root (relative, no `..`) and `then` lists the command words that may follow
the `&&`. The folder may be spelled as given or by its absolute path. Spellings are compared after
separators are normalised to `/`, a trailing slash is dropped and the case of a drive letter is
ignored; `..` is never resolved, so a target that contains it never matches, and nothing else is
resolved either (no symlinks, no `./`). A form matches only when the whole command starts with it;
every later statement is judged on its own, so `cd app-dir && build-tool test; cd /x` is refused.

Two projects, by configuration alone:

  lax     {"enabled": true}
  strict  {"enabled": true, "deny_relative_cd": true, "deny_set_location": true,
           "deny_powershell_assignment": true,
           "allowed_forms": [{"tool": "Bash", "folder": "app-dir", "then": ["build-tool"]}]}

A file the hook cannot use (not UTF-8 JSON, not an object, an unknown key, a value of the wrong type,
a form that is not well formed) never blocks a call and never passes in silence: the call is
allowed, nothing is judged, and one `systemMessage` per call says what is wrong with the file.

MISREAD SHELL. What `deny_misread_shell` refuses, each with a text of its own:

  in zsh         `$name:` and a modifier letter, bare or in double quotes. With ref=abc123, zsh makes
                 abc123ests/x of `"$ref:tests/x"`, and the git error that follows looks like a
                 missing file. The letters are a c e h l q r s t u A P Q, and f g w F, one or
                 more, when one of those follows. Every other letter passes, and so does
                 `"${name}:path"`.
  in every shell `$?` in the statement straight after a pipeline: it is the result of the last
                 command only, so `<command> | tail -5; echo $?` prints 0 for a command that failed.
                 Only a last command that passes text on counts: tail, head, cat, cut, sed, tr,
                 sort (without its check option), uniq, tee and wc. That list is a starting value.
                 Before the pipe, a listed command and one that only prints (`echo`, `printf`,
                 `print`, `true`, `:`) have no failure to hide: `echo x | tr a b | tee f; echo $?`
                 passes.
  in zsh         `$PIPESTATUS` and `${PIPESTATUS[0]}`, which are empty there. zsh has `pipestatus`,
                 counted from 1, and a command that names it as well passes.

The shell is the one that the environment variable SHELL of the hook's own process names. Another
shell set for the Bash tool is not seen. A command that names `pipefail` may read `$?`, and so may
one that reads the pipeline's own list. Both can give 141 when the last command stops reading early, as
`head` and `sed 1q` do: that means only that the pipe was closed, and
`<command> > <file> 2>&1; rc=$?; echo "exit $rc"` gives the true result. The PowerShell tool is not judged
by this option, and a call that one of the three families refuses gets that text.

FOUR OPTIONS ON COMMANDS. They read the command words of the call in both tools, at any depth: in a
pipe, in parentheses, in a substitution inside double quotes. A text that only names such a command
passes: an argument, a message, a comment, the body of a heredoc that no interpreter reads. Before the
command word, assignments and the programs that only start another one (`sudo`, `env`, `timeout`,
`nohup`, `nice`, `exec`, `xargs`) are skipped.

  a stored login    git's own question to its helpers and a helper asked directly; the token of `gh`; the
                    files `.git-credentials`, `git/credentials`, `gh/hosts.yml` and `.netrc`, given to
                    a command that prints, searches or copies, or as its input; the keychain of macOS
                    when the secret is asked for; the keyring of Linux; in PowerShell the credential
                    module and the password vault of Windows. What uses a sign-in without showing it (a
                    push, `gh api`), changes one, or only says whether there is one passes, and so do a
                    search for the name of such a file, a count of its lines and a copy onto it. It is
                    judged before the three families, because their texts say to inline a value.
  an inline script  python, node, the sh family and PowerShell, also behind `uv run` and its like: the
                    text after `-c`, `-e`, `-p` or `-Command`, and a heredoc or here-string that the
                    interpreter reads as its script, also through a pipe. A pattern is one of `.*`,
                    `.+`, `[^` and `(?`. And `python -` that nothing feeds, with a text of its own: it
                    hangs until the call is cut off, or ends with 0 and has run nothing. The null
                    device and an empty heredoc feed nothing: on Windows Python takes that device for
                    a terminal and waits.
  a piped check     a listed command whose output goes into `tail`, `head`, `grep`, `sed`, `Select-Object`
                    or another command that passes text on or chooses lines. Options may stand between
                    its words, and `Out-String` between it and the filter. Its help, its version, a list
                    of its tests and a dry run pass, and so does a call that reads the result itself: one
                    that names `pipefail`, or `$LASTEXITCODE` without `-First`.
  a skipped git hook  `git commit` with `--no-verify` or `-n`, also among other letters, `git push` with
                    `--no-verify`, and either one with `-c core.hooksPath=` and another folder than the one
                    in force. Only where a hook that this passes over is there and can run: `pre-commit` or
                    `commit-msg` for a commit, `pre-push` for a push. It is looked for in the repository of
                    the folder in which the shell stands, or that each `-C` leads to: in the folder that the
                    repository's own settings name, else in `hooks` of its git folder, which its linked
                    worktrees share. Files are read and no program is started; what cannot be read lets the
                    call pass. `git push -n` is a dry run and runs the hook.

TURNING IT ON OR OFF. A hook wired into a settings file reached windows that were already open, on
their next call, in one recorded case in another consumer: the delay was not timed, and for a plugin
registration it is unmeasured. So flip the switch when no peer session is mid-task. The hooks
reference says: "Direct edits to hooks in settings files are normally picked up automatically by the
file watcher." It gives no delay, and it says nothing about when a plugin's own hooks file reaches a
window that is already open. This design differs in the part that matters: the switch file is read
on every call, so turning it on or off reaches every window that already has the hook registered on
its next shell call. A window that does not have the hook registered yet loads the registration in
a new session. The plugin documentation says that a running session keeps the versions it already
loaded and that `/reload-plugins` loads a change into a session that is already open; loading these
registrations that way was not tried here.

WHAT THE REGISTRATION AND THE SCRIPT FOLLOW

  1. Registered through the runtime path variable `${CLAUDE_PLUGIN_ROOT}`, in double quotes, never
     through a machine path.
  2. A fail-open registration: the registered command is a short launcher that checks that the
     script file exists and runs it with `runpy`. A missing script is then
     an allow: exit 0 in sh, Git Bash and PowerShell, with one `systemMessage` per session that
     names the script, or no output when the payload holds no session id or the marker that keeps
     it to one cannot be made. Python's own exit 2 for a file it cannot open is read by the harness
     as a block, and so is the 2 of a `uv` that cannot do its job: the command ends with `exit 0`, so
     that only this script's reply refuses a call. The launcher runs under `python -P`,
     which keeps the working directory off the import path: with `-c` alone, a project file named
     like a standard module (`json.py`) would be run in its place. The flag also keeps the
     script's own folder off the import path, so a hook script is one file that imports only the
     standard library: a sibling module would not be found, the script would exit 1, which blocks
     nothing, and the hook would go quiet. A test pins that for each hook script.
  3. The decision is a JSON reply on stdout with exit 0, never an exit code.
  4. Stdin is read as bytes and decoded as UTF-8 with errors replaced, so a console code page
     changes nothing.
  5. A denial names remedies that work (inline the value; write multi-step logic to a script file
     and run that; use the interpreter's own UTF-8 switch instead of an environment variable; pass
     a directory as an argument, `git -C <dir>` or an absolute path, instead of `cd`) and never
     recommends setting a variable in an earlier call, which does not survive to the next one.
     There is one text per rule family, and their openings tell them apart.

WHAT IT DELIBERATELY DOES NOT BLOCK. Each limit below is pinned by a row of the shape table in the
test file, so closing one is a visible change. They are accepted limits, not oversights.

ALLOWED relative-cd: `cd backend`, `cd ..` and `Set-Location ..` move the persistent directory too.
  What was measured as a habit was the absolute and home-anchored move, and a relative move is how
  most real work starts, so the default leaves it alone. The two options refuse it.
ALLOWED cd-dot: `cd .` changes nothing.
ALLOWED subshell-cd: `(cd /x && ls)`, `$(cd /x && pwd)` and backticks run in a subshell, so the
  persistent directory is unchanged.
ALLOWED background-cd: `cd /x &` runs in a background subshell.
ALLOWED pipeline-segment: every segment of a Bash pipeline runs in a subshell, so `cd /x | cat` and
  `echo hi | cd /x` leave the directory alone. (`shopt -s lastpipe` keeps the last segment in the
  current shell and is not read. PowerShell pipelines share one runspace, and there a mover IS judged.)
ALLOWED brace-argument: a brace is a group delimiter only in command position, so in
  `echo } cd /x` the `cd` is an argument of echo.
ALLOWED not-an-assignment: `1A=b ls` and `a.b=c ls` are not assignments in a POSIX shell (a name
  cannot start with a digit or hold a dot), so the assignment text would describe something that
  did not happen.
ALLOWED set-builtin: `set -e; ls` sets a shell option, not a variable, and options do not persist
  between calls.
ALLOWED later-assignment: `ls && FOO=bar cmd` and a PowerShell `ls; $env:X = 1`. Only a LEADING word
  defeats a permission rule that matches on the bare command; an assignment after the first command
  leaves that command's own prefix intact.
ALLOWED subshell-assignment: `( X=1 ls )`. A prefix assignment is scoped to its one command, and
  inside parentheses it never reaches the persistent shell; the first word of the string is `(`.
ALLOWED group-assignment: `{ X=1 ls; }`, the same for a brace group.
ALLOWED ps-local-variable: `$x = 1; ls` and `$ErrorActionPreference = 'Stop'` are how an ordinary
  PowerShell script begins and no harm was measured for them, so they stay allowed until a project
  turns on `deny_powershell_assignment`. With it on, only a leading `$name = value` is read: a
  multiple assignment (`$a, $b = 1, 2`), `Set-Variable` and `New-Variable` still pass.
ALLOWED ps-bare-set-location: `Set-Location` with no target, or with only switches, stays where it is.
ALLOWED eval-string: the string given to `eval`, `Invoke-Expression` or `iex` runs in the persistent
  shell, so a move or a shadow in it is refused, up to three strings deep. What the string takes from
  a variable or from the output of a command is not known here: `eval "$(printf 'cd /x')"` and
  `iex $move` pass. (`bash -c "cd /x"` runs a child process and is harmless.)
ALLOWED sourced-script: `source x.sh` and `. x.sh` run a file this hook does not open.
ALLOWED variable-held-command: a mover whose command word is a variable, as in `"$c" /x`, is not read.
ALLOWED other-mover-spelling: `popd`, `Pop-Location`, a PowerShell alias made with `Set-Alias`, and
  every other spelling that reaches a mover are not read. Among them: in PowerShell, `cd` glued to
  a backslash or to two dots (a move to the drive root or up one level), and a parameter that is
  abbreviated and bound to its value by a colon (`Set-Location -Pat:<path>`; with a space before
  the value the path is read). A shadow made with `Set-Alias` is likewise not read, nor is one
  made with a scope prefix (`function global:cd`) or by redefining `Set-Location` itself, and
  `declare -f cd` and `unalias cd` print or remove a definition, so they are not shadows.
ALLOWED ansi-c-target: a `cd` target quoted in the ANSI-C style that writes its slash as an escape
  sequence is read with the backslashes dropped, so it looks relative.
ALLOWED non-heredoc-shift: `echo $[1<<2]` is a shift inside the legacy arithmetic expansion, but
  outside `(( ))` and `$(( ))` the scanner reads `<<2` as the start of a heredoc, and the body of a
  heredoc is data until its marker line, so a `cd` on a later line is not seen. (An unquoted
  `let x=1<<2` IS a heredoc to the shell as well, and hides the later lines from the shell too.) The
  check of `deny_misread_shell` knows a shift in `$(( ))` only, because `((` can also open a group in a
  group: after `(( f = 1 << 2 ))` it does not see the later lines, where a `cd` is still seen.
ALLOWED unread-leading-assignment: the assignment rule reads the first word of the text, after any
  comments and, in Bash, after a bare `true` or `:` that ends in `;`, `&&` or a newline. Another
  assignment that is the real first word of the command passes: one after `: note;`, one after `time`
  or `sudo`, one inside `env -S '...'`, and, in PowerShell, one inside parentheses
  (`($env:X = 1); ls`) or made with `Set-Item Env:X 1`. (`command FOO=1 ls` is not an assignment:
  `command` looks `FOO=1` up as a command name.)
ALLOWED wrapped-disguise: the assignment rule reads the first word of the text as it is written, so
  any disguise reached through a path, `command`, `builtin` or a backslash passes:
  `/usr/bin/env X=1 cmd`, `command env X=1 cmd`, `command export A=1; make`,
  `builtin export A=1; make`, `\\export A=1; make` and `command declare -x A=1; make` each do what
  the refused spelling without the wrapper does. A backslash before `cd` is read through, because
  the move rule reads words with their quoting removed (`\\cd /x` is refused), while a backslash
  before `export` is not. Like the `time` and `sudo` shapes above, each is one rephrase away from a
  refused call.
ALLOWED ps-mover-not-first-word: a PowerShell mover is read only as the first word of a statement
  (after `&` and opening parentheses), so one that is not passes: after an assignment
  (`$null = Set-Location <dir>`, which `deny_powershell_assignment` refuses as an assignment),
  inside a cast (`[void](Set-Location <dir>)`), as the parenthesised argument of another command
  (`Write-Output (Set-Location <dir>)`) and in the condition of an `if`. Each of them does move
  the location; finding a mover anywhere inside an expression would take a parser, which this
  small core is not.
ALLOWED continuation-context: a backslash before a newline is removed from the text before it is
  read, wherever it sits, so two shapes that a shell reads differently pass: a comment that ends
  in a backslash (the shell ends the comment at the newline and runs the next line) and an escaped
  backslash before a newline (the shell does not continue the line). In PowerShell the same two
  with a backtick: a comment that ends in one, and a doubled one before a newline.
ALLOWED misread-in-script: `bash x.sh` and `source x.sh` run a file this hook does not open.
ALLOWED misread-in-string: `eval 'git show $ref:tests/x'`, `bash -c 'make | tail; echo $?'` and, in
  double quotes, `bash -c "make | tail; echo \\$?"`. The commands in a string are text here, whatever
  runs it later. What the calling shell itself reads in double quotes, such as `$name:`, is judged.
ALLOWED misread-in-heredoc: zsh reads modifiers in the body of a heredoc with a bare tag too, but a
  heredoc's body is data to this hook.
ALLOWED misread-other-form: `$list[1]:tests`, `$@:tests` and `$?:tests` lose text in the same way. So can
  an F or a W before a character that comes again later in the word: `$ref:Web/etc` becomes `abc123c`,
  and `$ref:Fixtures/i.py` is an error.
ALLOWED misread-later-status: `{ make | tail; }; echo $?`, the same after parentheses, a loop or an
  `if`, `$?` after an assignment from a pipeline (`ls; x=$(make | tail -1); echo $?`), and `$?` after
  a substitution in one statement, as in `make | tail; echo "$(date) $?"`. In an `else` or `elif`
  branch `$?` is the result of the condition, so it passes, also when the condition is a pipeline.
ALLOWED misread-missed-status: three spellings of the `$?` mistake are not seen. In
  `make | tail; echo "$((1+1)) s, exit $?"` the sum is taken for a substitution, which would set `$?`
  anew. In `make | tr -d '}'; echo $?` the brace in single quotes is taken for the end of a group. In
  `for ((i=0;i<3;i++)) do make | tail; echo $?; done`, with no `;` before `do`, the first pipeline is
  taken for one with a loop before the pipe.
ALLOWED misread-last-command: a pipeline that ends in a command outside the list passes, a listed one
  given by its path (`/usr/bin/tail`), after an assignment (`LC_ALL=C sort`) or in a group too.
ALLOWED misread-listed-first: `cat f | tail; echo $?` prints 0 when `f` is missing. A listed command
  before the pipe is taken to pass text on there too.
ALLOWED misread-compound: a group, parentheses, a loop or an `if` before the pipe is not judged, as in
  `(cd x && make) | tail; echo $?`. Its result is that of the last command that ran in it, and in
  `(make; echo done) | tee f` that one has no failure to hide.
ALLOWED misread-case: a command that holds the word `esac`, or zsh's `case $x {`, anywhere, a quoted
  text included, is not judged at all. A `)` that ends a pattern closes nothing, and telling it from
  one that does would take a parser.
ALLOWED misread-named-pipefail: the word `pipefail` or `pipestatus` anywhere in the command, a quoted
  text included, lets its `$?` pass.
ALLOWED login-in-program: a program that a session writes and then starts by its path reads whatever it
  wants, and in one recorded case a stored login was taken exactly so. The option reads command words, so
  it sees neither that nor a string given to `bash -c` or `eval`, nor a script in the command, nor what
  `cmd /c` starts.
ALLOWED login-other-reader: a program outside the list that opens such a file, as in
  `yq . ~/.config/gh/hosts.yml`, and a method of .NET, as in `[IO.File]::ReadAllText(<file>)`.
ALLOWED login-of-another-tool: the token that a cloud tool or a secret manager prints. Some projects
  build on such a call, and the list holds the logins of git and of the system only.
ALLOWED command-not-placed: a command with a `case`, or with quotes that do not pair, is not read by the
  four options, for the reason given at misread-case.
ALLOWED inline-not-listed: `perl -e`, `ruby -e`, `awk` and `sed` are everyday one-liners, and an
  interpreter that another program starts (`docker exec app python -c ...`, `ssh`) is not looked for.
ALLOWED inline-from-a-command: `echo "print('x')" | python -` hands over what a command prints.
ALLOWED inline-other-form: `powershell "<script>"` without `-Command`, which Windows PowerShell runs all the
  same, `powershell -Command { <script> }`, and a heredoc for `uv run -`.
ALLOWED unfed-other-form: `python` alone, `node -` and `bash -`. No session was seen to hang in one, and
  after `bash -` a file may follow. And a `python -` beside a loop or a group that something feeds passes,
  for the hook does not look whether it stands inside; so does one in a Bash call that defines a function,
  holds `exec` with a file, `>(` or a shift in `(( ))`. Nor are these seen: `uv tool run`, `uvx`,
  `uv --quiet run` and `conda run` before it, a heredoc with nothing but a comment, `: | python -`,
  `$null | python -` and an empty here-string of PowerShell.
ALLOWED piped-to-a-program: `pytest | python count.py` ends in a program with an answer of its own.
ALLOWED piped-through-another: `pytest | ts | tail`. Only the command right before the filter is looked at.
ALLOWED piped-group: `(ls; pytest) | tail`, and the same for braces, a loop or an `if` before the pipe.
ALLOWED skipped-other-command: `git merge --no-verify`, and the same for `am` and `rebase`; an alias, as in
  `git ci -n`; `git commit-tree`, which runs no hook at all; and a commit in a string that `bash -c`, `eval`,
  `iex`, `cmd /c` or `Start-Process` runs, or behind a program that is not in the list above (`stdbuf`).
ALLOWED skipped-by-a-switch: the variable of a hook manager (`HUSKY=0`, `SKIP=...`), which only the
  assignment rule refuses, and only as the first word; `git config core.hooksPath <folder>`, in the same
  call or an earlier one; the same setting out of a variable (`--config-env`, `GIT_CONFIG_COUNT`); and the
  option itself out of a variable, an array or braces (`git commit $o`, `git @o`, `git commit {-n,-m,x}`).
ALLOWED skipped-folder-not-known: after a `cd` in the same call the folder before it is asked, `git -C "$dir"`
  names a folder that is not known here, and `--git-dir` is not read. On Windows a folder on another
  computer that the call or the repository's own files name is not opened, because nobody has allowed the
  call yet.
ALLOWED skipped-hook-not-seen: a hook that newer gits read from their settings (`hook.<name>.command`), and a
  hooks folder that is named in the person's global settings, in an included file, in the settings of one
  worktree only, or on a line that also holds a comment or the name of its section.

REFUSED meant-modifier: `echo $file:t` is a correct zsh command. From the text it cannot be told from
  a path that begins with the letter, and the denial names the spelling that is told: `${file:t}`,
  without quotes, because `"${list:t}"` joins an array first and gives the last name only.
REFUSED meant-last-status: `make | tee f; echo $?` where the result of `tee` is what is meant, or a
  command before the pipe that cannot fail but is not known here (`seq 3 | tail -1`, or `echo` after a
  redirect: `2>/dev/null echo x | tee f`). It is written like the mistake. A command that names
  `pipefail`, or reads the pipeline's own list, passes.
REFUSED status-after-or: `a && b | tail || echo $?` is a correct way to read the result of `a`: when `a`
  fails, no pipeline runs. The hook does not look at the `&&`, because `cd x && make | tail || echo $?`
  is written the same way and says nothing when `make` fails. The denial's reason is not true of this
  command, but a remedy it names is right for both: `set -o pipefail; a && b | tail || echo $?` passes
  and prints the result of the one that failed. `if a; then b | tail; else echo $?; fi` passes too, and
  tells of `a` only.
REFUSED misread-rare-form: `"$(echo ${x%)} '$ref:tests')"`, where the lone `)` is taken for the end of
  the substitution, and `else(echo $?)` with no space, where the word `else` is not seen.
REFUSED inline-unbroken: `python -c 'print("ok")'` comes through whole in a POSIX shell. Which quote
  survives depends on the shell, the system and the quotes around it, so none is told apart. So is
  `powershell -Command .\\build.ps1`, for its backslash: the denial names `-File`, which passes.
REFUSED unfed-fed-from-afar: `cat x.py | { date; python -; }`, where the pipe leads to the group and not
  to the interpreter, and `python - <&3`.
REFUSED piped-kept: `pytest | tee log` keeps every line, but the call still ends with the result of
  `tee`. With `set -o pipefail` in front it passes.
REFUSED skipped-idle-hook: some tools put a hook there for every event, and one that has nothing to do
  counts like one that checks. The same call without the option passes, so nothing is lost.
REFUSED emulated-shell: after `emulate sh` or `setopt ksh_arrays` zsh reads no modifier without
  braces, and the hook does not follow options.
REFUSED ps-job-block: `Start-Job { Set-Location /x }` runs its block in another process, so the
  persistent location is unchanged, but a script block is judged like any other statement list.
REFUSED ps-escape-letter-in-name: in a command word PowerShell reads a backtick before one of its
  escape letters as a control character (in Windows PowerShell 5.1: `0`, `a`, `b`, `f`, `n`, `r`,
  `t` and `v`), so a backtick before the `a` of `Set-Location` leaves a name that is no command,
  and nothing moves. The hook drops every backtick alike, reads `Set-Location` and refuses a call
  that would not have run. A backtick before any other letter is only dropped, by both.
REFUSED unexecuted-code: `function f { cd /x; }`, `f() { cd /x; }` and `if false; then cd /x; fi`
  only define a function or name a branch that never runs, so nothing moves, but their bodies are
  judged like any other statement: the hook cannot tell a body that is never run from one that is.
REFUSED glued-hash-after-paren: `(true)#x; cd /x` and `echo a)#x; cd /x`. After the `)` that closes
  a subshell a shell reads `#` as the start of a comment (and a lone `)` after a word is a syntax
  error), so the `cd` never runs. The hook reads `#` as a comment only at the start of a word, and
  the word goes on after the `)` of `$( )`, `$(( ))` and `<( )`, where a glued `#` is NOT a comment
  and the `cd` after it does run. The scanner does not tell the two kinds of `)` apart, so it
  judges the `cd` and refuses.

Other limits, without a row of their own: the lexer reads quotes, comments, heredocs, here-strings,
parentheses, braces and line continuation, and it is not a parser, so a construct it does not model
(a double quote nested inside `$( )` inside double quotes, a `${...}` that holds a separator) can
hide a later statement. An allowed folder spelled with a Git Bash drive prefix (`/c/...`) is refused,
and the denial text names the spellings that are accepted. The hook cannot tell a `cd` that was never
run (a function body that is never called, a branch that is not taken) from one that was.
A line of any length is judged in full: the scan is linear in its length, so there is no length limit
to guess at. Runs of the words that only introduce a command (`!`, `if`, `time -p`, PowerShell's `&`
and bare parentheses) were once read by slicing a list per word, which made them quadratic; a test
pins them.

Contract: reads the PreToolUse payload on stdin and prints either one JSON object (a deny decision, or
a warning when the switch file is unusable) or nothing. It exits 0 in every case, and a payload it
cannot use, or a bug in the scanner, is an allow: a guard that crashes must not block unrelated work. A
bug says so once a session (`own_error`). After the reply it leaves a line in the project's
`.ai/tmp/hooks.log` (`leave_a_line`): for each refusal and each bug, and once a day for a session whose
call it let through or whose switch file it could not use. While it is switched off it leaves none.
"""

import json
import os
import re
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

CONFIG_PARTS = (".ai", "shell-prefix-hook.json")
CONFIG_KEYS = (
    "enabled",
    "deny_relative_cd",
    "deny_set_location",
    "deny_powershell_assignment",
    "deny_misread_shell",
    "deny_stored_login",
    "deny_inline_script",
    "deny_skipped_git_hook",
    "allowed_forms",
    "deny_piped_check",
)
_FLAG_KEYS = CONFIG_KEYS[:-2]  # the last two are lists
_FORM_KEYS = frozenset({"tool", "folder", "then"})
_TOOLS = ("Bash", "PowerShell")

MOVE = "move"
SHADOW = "shadow"
ASSIGN = "assign"
MODIFIER = "modifier"
STATUS = "status"
PIPESTATUS = "pipestatus"
LOGIN = "login"
INLINE = "inline"
UNFED = "unfed"
PIPED = "piped"
SKIP = "skip"

_TEXTS = {
    MOVE: (
        "Do not move the shell's working directory (cd, pushd, Set-Location, Push-Location: "
        "wherever they sit in the command). The Bash and PowerShell tools keep ONE working "
        "directory across calls, so one move silently re-bases every later call in the session, "
        "and a prefix in front of the command defeats the permission rules that match on the bare "
        "command. Name the directory where it is used instead: git -C <dir>, an absolute path "
        "argument, or the command's own directory option; read other trees with the Read, Glob and "
        "Grep tools and absolute paths. For several steps, write them to a script file and run "
        "that."
    ),
    SHADOW: (
        "Do not redefine, alias or replace cd to get past this hook. A shadowed cd leaves the "
        "path in the command and hides the move this hook exists to stop. Name the directory "
        "where it is used instead: git -C <dir>, an absolute path argument, or the Read, Glob and "
        "Grep tools with absolute paths."
    ),
    ASSIGN: (
        "Drop the leading variable assignment (NAME=value, export NAME=value, env NAME=value, "
        "$env:NAME = value, a throwaway assignment of any name, and in the PowerShell tool a "
        "$name = value where this project denies those). A prefix in front of the command defeats "
        "the permission rules that match on the bare command, so every allow-listed command "
        "prompts again. Instead: inline the value where it is used; put multi-step logic in a "
        "script file and run that; for UTF-8 output use the interpreter's own switch (Python: "
        "-X utf8) and not an environment variable. A variable set in one call is gone in the next, "
        "so do not plan to set it once and reuse it."
    ),
    MODIFIER: (
        'Put braces around the name: "${name}:path". The shell here is zsh, and it reads a letter '
        'after "$name:" as a modifier, bare and in double quotes: with ref=abc123, "$ref:tests/x" '
        "becomes abc123ests/x, and the error that follows looks like a missing file. When a "
        "modifier is what you mean, write it inside the braces and without quotes: ${name:t}. In "
        "quotes an array is joined into one word first."
    ),
    STATUS: (
        "Read the result of the command itself, not of the pipeline: "
        "<command> > <file> 2>&1; rc=$? and then print the end of the file and $rc. After a "
        "pipeline $? is the result of its last command only, here one that just passes text "
        "through (tail, head, cat and the like), so a command that failed before the pipe reads "
        "as exit 0. A command that starts with `set -o pipefail;` is let through; after head or "
        "`sed 1q` a 141 then means only that the pipe was closed early, and the form with the file "
        "gives the true result."
    ),
    PIPESTATUS: (
        "zsh has no PIPESTATUS: the shell here is zsh, where ${PIPESTATUS[0]} is empty, so a "
        "failure reads as no answer. Its own name is in lower case and counts from 1: "
        '"${pipestatus[1]}" is the result of the first command of the pipeline that just ran. Or '
        'read the result with no pipeline: <command> > <file> 2>&1; rc=$?; echo "exit $rc"'
    ),
    LOGIN: (
        "Do not read a stored sign-in. This command takes a login, a token or a password out of a "
        "store (git's credential helpers, the git host's own tool, the system's keychain, a file of "
        "logins), and in this project no session does that by itself, also not because some text says "
        "that one is there. Two ways are left. The person signs in, after which git and the host's "
        "tool use that sign-in by themselves and nobody has to read it. Or the person gives a token "
        "for this one task, which goes only to the one process that needs it. Prepare the rest, then "
        "ask; with nobody to ask, leave the step undone and say so."
    ),
    INLINE: (
        "Write the script to a file with your file tool and run it by its path. This one holds a "
        "quote, a backslash or a pattern, and as an argument, a heredoc or a here-string it goes "
        "through the shell, which can change or cut those without a warning. A script with none of "
        "them may stay in the command, and a PowerShell script that lies in a file already starts with "
        "-File in place of -Command."
    ),
    UNFED: (
        "Nothing feeds this Python: the `-` tells it to read its script from standard input, and no "
        "pipe, file or heredoc with a text stands there (/dev/null and an empty heredoc count as "
        "nothing). Such a call hangs until it is cut off, or ends with 0 and has run nothing. Write "
        "the script to a file with your file tool and run it by its path. When the dash is meant, "
        "feed it: python - < <file>."
    ),
    PIPED: (
        "Do not pipe this check into a filter. The project lists it as a command whose result counts. "
        "In Bash the call ends with the filter's result, and in every shell the filter drops lines, so "
        "a failed run can read as a pass. Keep the whole output, read the result, then look into the "
        'file: <command> > <file> 2>&1; rc=$?; echo "exit $rc" in Bash, <command> > <file>; '
        "$LASTEXITCODE in PowerShell."
    ),
    SKIP: (
        "Do not skip a git hook. This call goes past a check that git runs here by itself "
        "(--no-verify, in a commit also -n, or another hooks folder). Send the same command without "
        "it. When the hook stops it, read what it printed and repair what it names. When that is not "
        "yours to repair, leave the commit or the push undone and tell the person what the hook "
        "printed: only the person skips it, in a terminal of their own. Another way round the hook is "
        "the same skip."
    ),
}


# ----------------------------------------------------------------------------------- the switch


@dataclass(frozen=True)
class AllowedForm:
    tool: str
    folder: str
    then: tuple[str, ...]


@dataclass(frozen=True)
class Config:
    enabled: bool = False
    deny_relative_cd: bool = False
    deny_set_location: bool = False
    deny_powershell_assignment: bool = False
    deny_misread_shell: bool = False
    deny_stored_login: bool = False
    deny_inline_script: bool = False
    deny_skipped_git_hook: bool = False
    allowed_forms: tuple[AllowedForm, ...] = ()
    deny_piped_check: tuple[tuple[str, ...], ...] = ()


_DRIVE = re.compile(r"[A-Za-z]:")


def _normalize(path: str) -> str:
    """Separators as `/`, no trailing slash, a lower-case drive letter. Nothing else is resolved."""
    text = path.replace("\\", "/")
    if len(text) > 1:
        text = text.rstrip("/") or "/"
    if _DRIVE.match(text):
        text = text[0].lower() + text[1:]
    return text


def _plain_folder(value: object) -> bool:
    """A relative folder under the project root: no drive, no leading separator or `~`, no `..`."""
    if not isinstance(value, str) or not value.strip():
        return False
    if value[0] in "/\\~" or _DRIVE.match(value) or "$" in value or "`" in value:
        return False
    segments = value.replace("\\", "/").split("/")
    return ".." not in segments and _normalize(value) not in (".", "")


def _plain_word(value: object) -> bool:
    return (
        isinstance(value, str) and bool(value) and not any(c.isspace() for c in value)
    )


def _validate_forms(raw: object, problems: list[str]) -> tuple[AllowedForm, ...]:
    if not isinstance(raw, list):
        problems.append("allowed_forms must be a list")
        return ()
    forms: list[AllowedForm] = []
    for index, item in enumerate(raw):
        label = f"allowed_forms[{index}]"
        if not isinstance(item, dict) or set(item) != _FORM_KEYS:
            problems.append(
                f"{label} must be an object with exactly the keys tool, folder and then"
            )
            continue
        tool, folder, then = item["tool"], item["folder"], item["then"]
        complete = True
        if tool not in _TOOLS:
            problems.append(f"{label}.tool must be Bash or PowerShell")
            complete = False
        if not _plain_folder(folder):
            problems.append(
                f"{label}.folder must be a relative folder under the project root, without .."
            )
            complete = False
        if not (
            isinstance(then, list) and then and all(_plain_word(word) for word in then)
        ):
            problems.append(f"{label}.then must be a non-empty list of command words")
            complete = False
        if complete:
            forms.append(AllowedForm(tool, _normalize(folder), tuple(then)))
    return tuple(forms)


def _validate_checks(raw: object, problems: list[str]) -> tuple[tuple[str, ...], ...]:
    """The listed commands, each as its words."""
    if not isinstance(raw, list) or not all(
        isinstance(item, str) and item.strip() for item in raw
    ):
        problems.append(f"{CONFIG_KEYS[-1]} must be a list of commands")
        return ()
    return tuple(tuple(item.split()) for item in raw)


def _validate(data: object) -> tuple[Config | None, list[str]]:
    if not isinstance(data, dict):
        return None, ["the top level must be a JSON object"]
    fields = {str(key): value for key, value in data.items()}
    problems: list[str] = []
    unknown = sorted(key for key in fields if key not in CONFIG_KEYS)
    if unknown:
        problems.append("unknown key(s): " + ", ".join(unknown[:5]))
    flags: dict[str, bool] = {}
    for key in _FLAG_KEYS:
        value = fields.get(key, False)
        if not isinstance(value, bool):
            problems.append(f"{key} must be true or false")
        flags[key] = value is True
    forms = _validate_forms(fields.get("allowed_forms", []), problems)
    checks = _validate_checks(fields.get(CONFIG_KEYS[-1], []), problems)
    if problems:
        return None, problems
    return Config(allowed_forms=forms, deny_piped_check=checks, **flags), []


def load_config(project_dir: str) -> tuple[Config | None, list[str]]:
    """The project's switch file as a Config, (None, []) when there is none, (None, problems) when it
    cannot be used. Read on every call."""
    path = os.path.join(project_dir, *CONFIG_PARTS)
    try:
        raw = _kp_bytes(path, None)  # no wait for a writer when it is a named pipe
    except (FileNotFoundError, NotADirectoryError):
        return None, []
    except OSError as error:
        return None, [f"it cannot be read ({type(error).__name__})"]
    if raw is None:
        return None, ["it cannot be read (not a regular file)"]
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return None, ["it is not UTF-8 text"]
    except RecursionError:
        return None, ["it is nested too deeply"]
    except ValueError as error:
        return None, [f"it is not valid JSON ({str(error)[:80]})"]
    return _validate(data)


# --------------------------------------------------------------------------------------- the lexer

# A backslash before a newline continues a command; so does a backtick in PowerShell.
_CONTINUATION = re.compile(r"\\\r?\n")
_CONTINUATION_POWERSHELL = re.compile(r"`\r?\n")

# Bash. One pass, every alternative linear: a token is matched at a position and consumed, and the
# alternatives that scan ahead (quotes) fail at most once per kind, because a failed quote means no
# closing quote exists after it. A `#` starts a comment only at the start of a word: after
# whitespace, a separator or `(`. After `)` it does not, because the word goes on after the `)` of
# `$( )`, `$(( ))` and `<( )`.
_BASH_TOKEN = re.compile(
    r"""
      (?P<ansic>\$'(?:\\.|[^'\\])*')
    | (?P<sq>'[^']*')
    | (?P<dq>"(?:\\.|[^"\\])*")
    | (?P<bt>`[^`]*`)
    | (?P<heredoc><<-?[ \t]*(?:(?P<quote>['"])(?P<qtag>[^'"\n]*)(?P=quote)|\\?(?P<tag>[^\s;&|()<>'"\\]+)))
    | (?P<comment>(?<![^\s;&|(])\#[^\n]*)
    | (?P<redirect>[0-9]*[<>]+&?[0-9-]*|&>>?)
    | (?P<fndef>\(\s*\))
    | (?P<open>\$?\(+)
    | (?P<close>\)+)
    | (?P<sep>&&|\|\||[;&|\n])
    | (?P<space>[ \t\r\f\v]+)
    | (?P<word>(?:\\.|\$(?!')|[^\s;&|()'"`<>\\$])+)
    | (?P<rest>.)
    """,
    re.VERBOSE | re.DOTALL,
)

# PowerShell: braces always delimit script blocks, `&` is the call operator (a word), the escape
# character is the backtick and a quote is doubled to escape it. A here-string or a block comment
# is only OPENED here; its end is found with `str.find` in the loop, so an unterminated one costs
# one pass over the rest of the text and not one pass per opener.
_POWERSHELL_TOKEN = re.compile(
    r"""
      (?P<herestart>@['"][ \t]*\r?\n)
    | (?P<blockcomment><\#)
    | (?P<comment>(?<![^\s;|(){}])\#[^\n]*)
    | (?P<sq>'(?:[^']|'')*')
    | (?P<dq>"(?:`.|""|[^"`])*")
    | (?P<sep>&&|\|\||[;|{}\n])
    | (?P<space>[ \t\r\f\v]+)
    | (?P<word>(?:`.|[^\s;|{}'"`])+)
    | (?P<rest>.)
    """,
    re.VERBOSE | re.DOTALL,
)

_PIECES = frozenset({"sq", "dq", "bt", "word", "rest", "ansic"})
_BASH_ESCAPE = re.compile(r"\\(.)", re.DOTALL)
_BASH_DQ_ESCAPE = re.compile(r'\\([\\"$`\n])')
_POWERSHELL_ESCAPE = re.compile(r"`(.)", re.DOTALL)
_IN_A_STRING = re.compile(r"(?<!`)\$\(((?:[^()]|\([^()]*\))+)\)")

# Words that only introduce the command that follows them.
_BASH_PREFIXES = frozenset(
    {
        "time",
        "command",
        "builtin",
        "!",
        "if",
        "then",
        "else",
        "elif",
        "do",
        "while",
        "until",
    }
)
_WITH_OPTIONS = frozenset({"time", "command", "builtin"})
# `command -v cd` and `command -pV cd` say what a name is and run nothing.
_LOOKUP_OPTION = re.compile(r"-\w*[vV]")


def _unquote(kind: str, text: str, powershell: bool) -> str:
    """The value of one piece of a word, so `cd "$R"` reads as the target `$R`."""
    if kind == "sq":
        return text[1:-1].replace("''", "'") if powershell else text[1:-1]
    if kind == "dq":
        inner = text[1:-1]
        if powershell:
            return _POWERSHELL_ESCAPE.sub(r"\1", inner).replace('""', '"')
        return _BASH_DQ_ESCAPE.sub(r"\1", inner)
    if kind == "bt":
        return text
    if kind == "ansic":
        return _BASH_ESCAPE.sub(r"\1", text[2:-1])
    return (_POWERSHELL_ESCAPE if powershell else _BASH_ESCAPE).sub(r"\1", text)


def _group_position(words: list[str]) -> bool:
    """After these words of its statement a Bash brace is a group delimiter. Read from the last word: an
    argument ends the search at once, so a long run of braces costs no more than its length."""
    return all(word in _BASH_PREFIXES for word in reversed(words)) or (
        len(words) == 2 and words[0] == "function"
    )


@dataclass
class _Statement:
    """One simple command: its words, whether it runs in the persistent shell, and the token that
    ended it (`&&`, `;`, a newline, `()` for the head of a function definition, and so on).
    `fed`: a pipe leads into it. `quoted`: it is nothing but one quoted text. `strings`: the places of
    the words that hold a quoted text, each with the word as code: NUL for each quoted character.
    `texts`: the here-strings of PowerShell in it."""

    words: list[str]
    persistent: bool
    end: str
    fed: bool
    quoted: bool
    strings: dict[int, str]
    texts: list[str]


class _Scanner:
    """Collects the statements of one command string, one token at a time."""

    def __init__(self, powershell: bool) -> None:
        self.powershell = powershell
        self.found: list[_Statement] = []
        self.words: list[str] = []
        self.pieces: list[str] = []
        self.code: list[str] = []  # in PowerShell the pieces, quoted characters as NUL
        self.depth = 0  # parentheses open: above 0 is a subshell or a substitution
        self.started_at_depth = 0
        self.arith_depth = (
            0  # inside `$(( ))` or `(( ))`: the depth it opened at, else 0
        )
        self.piped = False  # a pipe leads into the next statement
        self.fed = False  # and into this one
        self.quoted = False  # the text read last is one quoted text, and the only word
        self.strings: dict[int, str] = {}
        self.texts: list[str] = []
        self.substitutions: list[str] = []  # what a string of PowerShell runs in `$( )`

    def add_piece(self, kind: str | None, value: str) -> None:
        string = kind in ("sq", "dq")
        self.quoted = string and not self.pieces and not self.words
        if string:
            self.strings[len(self.words)] = ""
        self.pieces.append(value)
        if self.powershell:
            self.code.append("\0" * len(value) if string else value)

    def end_word(self) -> None:
        if not self.pieces:
            return
        word, self.pieces = "".join(self.pieces), []
        if self.powershell:
            if len(self.words) in self.strings:
                self.strings[len(self.words)] = "".join(self.code)
            self.code = []
        # In command position a Bash brace is a group delimiter that stays in this shell.
        if word in ("{", "}") and not self.powershell and _group_position(self.words):
            self.end_statement(word)
            return
        if not self.words:
            self.started_at_depth = self.depth
            self.fed, self.piped = self.piped, False
        self.words.append(word)

    def end_statement(self, end: str, subshell: bool = False) -> None:
        self.end_word()
        if self.words:
            # every segment of a Bash pipeline runs in a subshell; PowerShell's share one runspace
            persistent = self.started_at_depth == 0 and not (
                subshell or (self.fed and not self.powershell)
            )
            self.found.append(
                _Statement(
                    self.words,
                    persistent,
                    end,
                    self.fed,
                    self.quoted,
                    self.strings,
                    self.texts,
                )
            )
            self.words, self.strings, self.texts = [], {}, []

    def open_paren(self, token: str) -> None:
        self.end_statement("(")
        self.depth += token.count("(")
        if token.count("(") >= 2:
            self.arith_depth = self.depth

    def close_paren(self, token: str) -> None:
        self.end_statement(")")
        self.depth = max(0, self.depth - len(token))
        if self.depth < self.arith_depth:
            self.arith_depth = 0

    def separator(self, token: str) -> None:
        # `cmd &` and every segment of `a | b` run in a subshell in Bash; PowerShell pipelines
        # and background jobs are not modelled.
        self.end_statement(token, subshell=not self.powershell and token in ("&", "|"))
        if token == "|":
            self.piped = True


def _skip_heredoc_bodies(text: str, pos: int, pending: list[tuple[str, bool]]) -> int:
    """Move past the bodies of the heredocs opened on the line that just ended: their text is data."""
    for tag, strip_tabs in pending:
        while pos < len(text):
            eol = text.find("\n", pos)
            line_end = len(text) if eol == -1 else eol
            line = text[pos:line_end].rstrip(" \t\r")
            pos = len(text) if eol == -1 else eol + 1
            if (line.lstrip("\t") if strip_tabs else line) == tag:
                break
    return pos


def _statements(text: str, powershell: bool) -> list[_Statement]:
    return _scan(text, powershell).found


def _scan(text: str, powershell: bool) -> _Scanner:
    token = _POWERSHELL_TOKEN if powershell else _BASH_TOKEN
    scan = _Scanner(powershell)
    pending: list[tuple[str, bool]] = []
    pos, size = 0, len(text)
    while pos < size:
        match = token.match(text, pos)
        if (
            match is None
        ):  # cannot happen: the last alternative takes any single character
            pos += 1
            continue
        kind, piece, pos = match.lastgroup, match.group(), match.end()
        if kind in _PIECES:
            scan.add_piece(kind, _unquote(kind, piece, powershell))
            if powershell and kind == "dq":
                scan.substitutions += _IN_A_STRING.findall(piece)
            continue
        scan.end_word()
        if kind == "herestart":
            # the text up to the closing marker is data; an unterminated one runs to the end
            closing = "\n" + piece[1] + "@"
            found = text.find(closing, pos)
            body = text[pos : size if found == -1 else found]
            scan.texts.append(body)
            if piece[1] == '"':
                scan.substitutions += _IN_A_STRING.findall(body)
            pos = size if found == -1 else found + len(closing)
            # a here-string given to a mover is an unreadable target
            scan.add_piece(kind, _UNREADABLE)
        elif kind == "blockcomment":
            found = text.find("#>", pos)
            pos = size if found == -1 else found + 2
        elif kind == "heredoc":
            if (
                scan.arith_depth
            ):  # `$(( a << n ))` is a shift, not a heredoc: lex what follows `<<`
                pos = match.start() + 2
                continue
            tag = match.group("tag")
            pending.append(
                (
                    tag if tag is not None else match.group("qtag"),
                    piece.startswith("<<-"),
                )
            )
        elif kind == "open":
            scan.open_paren(piece)
        elif kind == "close":
            scan.close_paren(piece)
        elif kind == "fndef":
            scan.end_statement("()")
        elif kind == "sep":
            scan.separator(piece)
            if piece == "\n" and pending:
                pos, pending = _skip_heredoc_bodies(text, pos, pending), []
    scan.end_statement("")
    return scan


# ------------------------------------------------------------------------------------- the rules

_BASH_MOVERS = frozenset({"cd", "pushd"})
_POWERSHELL_MOVERS = frozenset(
    {"set-location", "sl", "push-location", "cd", "chdir", "pushd"}
)
# The spellings `deny_set_location` governs; every other mover is governed by `deny_relative_cd`.
_SET_LOCATION_WORDS = frozenset({"set-location", "sl", "push-location"})
_POWERSHELL_PATH_PARAMETERS = frozenset({"-path", "-literalpath", "-pspath"})
# A target that is not relative: a drive, `~`, a slash of either kind, a variable or a substitution.
_NOT_RELATIVE = re.compile(r"[A-Za-z]:|[~/\\$`]")
# PowerShell only: a target that is no plain path. A name and a colon is a provider path (`HKLM:`,
# `Env:`); a leading `@` is an array expression or a splat; a leading `(` is an expression.
_POWERSHELL_UNREADABLE = re.compile(r"[@(]|[^:]*:")
_UNREADABLE = "@"  # stands for a target that this hook cannot know
# `(cd x)`, `$(cd x)` and `@(cd x)`: the opening that is not part of the command word itself.
_POWERSHELL_OPEN = re.compile(r"(?:[$@]?\()+")


def _strip_open(word: str) -> str:
    opening = _POWERSHELL_OPEN.match(word)
    return word[opening.end() :] if opening else word


def _skip_options(prefix: str, words: list[str], index: int) -> int | None:
    """The index of the first word after `time`, `command` or `builtin` and its options, counting from
    `index`; None when it runs nothing. Walks by index: slicing the list once per word would make a
    long run of options cost the square of its length."""
    while index < len(words) and words[index].startswith("-") and words[index] != "-":
        option = words[index]
        index += 1
        if prefix == "command" and _LOOKUP_OPTION.match(option):
            return None
        if option == "--":
            break
    return index


def _skip_prefixes(words: list[str], powershell: bool) -> list[str]:
    """The command's own words, after the keywords and wrappers that only introduce it. The words are
    walked by index and cut once at the end, so the cost grows with their number and not its square."""
    index = 0
    if powershell:
        while index < len(words) and (
            words[index] == "&" or not _strip_open(words[index])
        ):
            index += 1
        if index == len(words):
            return []
        return [_strip_open(words[index]), *words[index + 1 :]]
    while index < len(words) and words[index] in _BASH_PREFIXES:
        prefix = words[index]
        index += 1
        if prefix in _WITH_OPTIONS:
            skipped = _skip_options(prefix, words, index)
            if skipped is None:
                return []
            index = skipped
    return words[index:]


def _target_of(args: list[str], powershell: bool) -> str | None:
    """The path a mover is given, skipping options (`cd -P /x`, `Set-Location -Path /x`). `--` ends
    the options: the word after it is the target even when it starts with a dash."""
    remaining = iter(args)
    for arg in remaining:
        if powershell:
            name, colon, value = arg.partition(
                ":"
            )  # `-Path:/x` binds the value in one word
            if name.lower() in _POWERSHELL_PATH_PARAMETERS:
                return value if colon and value else next(remaining, None)
        if arg == "-":
            return arg
        if arg == "--":
            return next(remaining, None)
        if arg.startswith("-") and len(arg) > 1:
            continue
        return arg
    return None


def _move_rule(
    words: list[str], config: Config, powershell: bool, piped: str | None = None
) -> str | None:
    """The name of the rule that refuses this simple command, or None. `piped`: what a PowerShell pipe
    leads into it, which is the target when none is written."""
    command = words[0].lower() if powershell else words[0]
    if command not in (_POWERSHELL_MOVERS if powershell else _BASH_MOVERS):
        return None
    target = _target_of(words[1:], powershell) or piped
    if target is None:
        return (
            None if powershell else "bare-cd"
        )  # a bare `cd` goes home; a bare Set-Location stays
    if target == "-" or _NOT_RELATIVE.match(target):
        return "absolute-cd"
    if powershell and _POWERSHELL_UNREADABLE.match(target):
        return "absolute-cd"
    if target in (".", "./"):
        return None
    if command in _SET_LOCATION_WORDS:
        return "relative-set-location" if config.deny_set_location else None
    return "relative-cd" if config.deny_relative_cd else None


def _is_shadow(words: list[str], end: str, powershell: bool) -> bool:
    first = words[0].lower() if powershell else words[0]
    if first == "function" and len(words) > 1:
        return (words[1].lower() if powershell else words[1]) == "cd"
    if end == "()" and words == ["cd"]:
        return True  # `cd() { :; }` and `cd () { :; }`
    return first == "alias" and any(word.startswith("cd=") for word in words[1:])


_EVALS = frozenset({"invoke-expression", "iex"})
_STRINGS_DEEP = 3  # each string is read once more, so the depth bounds the cost


def _string_it_runs(
    words: list[str], powershell: bool, piped: str | None
) -> str | None:
    """The text that `eval` or `Invoke-Expression` runs in this shell; None for another command. A run of
    evals is walked by index: a string for each would cost the square of its length."""
    index = 1
    if powershell:
        if words[0].lower() not in _EVALS:
            return None
        if words[1:2] and words[1].lower() == "-command":
            index = 2
        return " ".join(words[index:]) or piped
    if words[0] != "eval":
        return None
    while index < len(words) and words[index] == "eval":
        index += 1
    return " ".join(words[index:])


def _move_or_shadow(
    statements: list[_Statement],
    config: Config,
    powershell: bool,
    exempt_first: bool = False,
    depth: int = 0,
) -> tuple[str, str] | None:
    """The first statement of the persistent shell that moves it or shadows `cd`: (family, rule)."""
    for index, statement in enumerate(statements):
        if not statement.persistent:
            continue
        words = _skip_prefixes(statement.words, powershell)
        if not words:
            continue
        if _is_shadow(words, statement.end, powershell):
            return SHADOW, "shadow"
        if index == 0 and exempt_first:
            continue
        piped = None
        if statement.fed:
            before = statements[index - 1]
            readable = before.quoted and before.end == "|"
            piped = before.words[0] if readable else _UNREADABLE
        rule = _move_rule(words, config, powershell, piped)
        if rule:
            return MOVE, rule
        string = _string_it_runs(words, powershell, piped)
        if string and depth < _STRINGS_DEEP:
            inside = _statements(string, powershell)
            found = _move_or_shadow(inside, config, powershell, depth=depth + 1)
            if found:
                return found
    return None


# Leading assignments are read from the start of the command, so the shapes that look like one inside
# a subshell or a group (`( X=1 ls )`, `{ X=1 ls; }`) are not leading ones. A comment and a statement
# that does nothing may stand before it.
_NOTHING_BEFORE = re.compile(
    r"\s*(?:\#[^\n]*|(?:true|:)(?:[ \t]*(?:;|&&|\r?\n)|[ \t]+(?=\#)))"
)
_NOTHING_BEFORE_POWERSHELL = re.compile(r"\s*(?:\#[^\n]*|<\#.*?\#>)", re.DOTALL)
_ASSIGNMENT_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
_NON_SPACE = re.compile(r"\S+")
_POWERSHELL_ENV = re.compile(
    r"\s*(?:\$env:[A-Za-z_][A-Za-z0-9_]*|\$\{env:[^}]+\})\s*(?:[-+*/%]|\?\?)?=",
    re.IGNORECASE,
)
_POWERSHELL_VARIABLE = re.compile(
    r"\s*(?:\[[^\]\n]*\]\s*)?\$(?:(?:script|global|local|private|using):)?[A-Za-z_][A-Za-z0-9_]*"
    r"\s*(?:[-+*/%]|\?\?)?=(?!=)",
    re.IGNORECASE,
)
_ENV_OPTIONS_WITH_ARGUMENT = frozenset(
    {"-u", "-C", "-S", "-a", "--unset", "--chdir", "--split-string", "--argv0"}
)


def _first_operand_is_assignment(tokens: list[str]) -> bool:
    return bool(tokens) and _ASSIGNMENT_WORD.match(tokens[0]) is not None


_DISGUISES = frozenset({"export", "readonly", "declare", "typeset", "env"})


def _leading_assignment(text: str, powershell: bool, config: Config) -> str | None:
    """The name of the rule when the command STARTS with an assignment or a disguise of one."""
    nothing = _NOTHING_BEFORE_POWERSHELL if powershell else _NOTHING_BEFORE
    start = 0
    while skipped := nothing.match(text, start):
        start = skipped.end()
    text = text[start:]
    first = _NON_SPACE.search(text)
    if first is None:
        return None
    head = first.group()
    if _ASSIGNMENT_WORD.match(head):
        return "assignment"
    # the words after the head are read only for the few heads that can carry an assignment
    rest = (
        [match.group() for match in _NON_SPACE.finditer(text, first.end())]
        if head in _DISGUISES
        else []
    )
    if head in ("export", "readonly"):
        operands = [token for token in rest if not token.startswith("-")]
        return "export" if _first_operand_is_assignment(operands) else None
    if head in ("declare", "typeset"):
        options = [token for token in rest if token.startswith("-")]
        exporting = any(
            "x" in option[1:] and option[1:].isalpha() for option in options
        )
        operands = [token for token in rest if not token.startswith("-")]
        return (
            "declare" if exporting and _first_operand_is_assignment(operands) else None
        )
    if head == "env":
        skip = False
        for index, token in enumerate(rest):
            if skip:
                skip = False
            elif token in _ENV_OPTIONS_WITH_ARGUMENT:
                skip = True
            elif not token.startswith("-"):
                return "env" if _first_operand_is_assignment(rest[index:]) else None
        return None
    if powershell:
        if _POWERSHELL_ENV.match(text):
            return "powershell-env"
        if config.deny_powershell_assignment and _POWERSHELL_VARIABLE.match(text):
            return "powershell-variable"
    return None


def _same_folder(target: str, folder: str, project_dir: str) -> bool:
    """The target spelled as the folder, or as the project folder's absolute path to it."""
    spelled = _normalize(target)
    if ".." in spelled.split("/"):
        return False
    return spelled in (folder, _normalize(project_dir) + "/" + folder)


_LEADING_CD = re.compile(r"\s*cd\s", re.IGNORECASE)


def _form_exempts_first(
    text: str, statements: list[_Statement], tool: str, config: Config, project_dir: str
) -> bool:
    """Is the first statement the `cd <folder>` of an allowed form, followed by `&& <listed word>`?"""
    powershell = tool == "PowerShell"
    if not config.allowed_forms or len(statements) < 2:
        return False
    if _LEADING_CD.match(text) is None:
        return False
    first, second = statements[0], statements[1]
    if not first.persistent or first.end != "&&" or len(first.words) != 2:
        return False
    if (first.words[0].lower() if powershell else first.words[0]) != "cd":
        return False
    return any(
        form.tool == tool
        and second.words[0] in form.then
        and _same_folder(first.words[1], form.folder, project_dir)
        for form in config.allowed_forms
    )


# ------------------------------------------------------- the commands whose answer is misread

# The letters zsh takes for a modifier after `$name:`. Any run of the second set takes the modifier
# after it along (`$ref:feature/x` loses `fe`, `$ref:fwupd/x` loses `fwu`). A test proves each of them
# with a real zsh.
_ZSH_MODIFIERS = "acehlqrstuAPQ"
_ZSH_MODIFIER_PREFIXES = "fgwF"
# The commands that only pass text through, so their result says nothing about the pipeline. A
# starting value: `grep`, `diff`, `cmp`, `xargs`, `test`, `git` and an interpreter answer with it.
_PASS_THROUGH = frozenset(
    {"tail", "head", "cat", "cut", "sed", "tr", "sort", "uniq", "tee", "wc"}
)
# Before a pipe: the commands whose own result nobody asks for, so the pipe hides nothing.
_NOTHING_TO_HIDE = _PASS_THROUGH | {"echo", "printf", "print", "true", ":"}
# The words that begin or end a compound command and are still the first word of a statement when its
# pipe comes, as in `for ((;;)) do echo x | tee f` or zsh's `if [[ -n $x ]] { echo x | tee f }`.
_COMPOUND = frozenset(
    {"[[", "}", "done", "end", "fi", "for", "foreach", "function", "repeat"}
)
# After these `$?` is not the result of the pipeline before: the body of a function runs later, an
# `else` or an `elif` follows the condition, and the last three set it anew.
_STATUS_ANEW = frozenset({"function", "else", "elif", "repeat", "]]", "}"})
_SORT_CHECK = re.compile(r"-\w*[cC]|--check")  # `sort -c` answers with its result
_READS = rf"""
      (?P<escaped>\\.|\$\$)
    | (?P<modifier>\$(?:[A-Za-z_][A-Za-z0-9_]*|[0-9]+):[{_ZSH_MODIFIER_PREFIXES}]*[{_ZSH_MODIFIERS}])
    | (?P<status>\$(?:\?|\{{\?\}}))
    | (?P<pipestatus>\$\{{?\#?PIPESTATUS(?![A-Za-z0-9_]))
"""
_READ = re.compile(_READS, re.VERBOSE | re.DOTALL)
_QUOTED_TOKEN = re.compile(
    _READS
    + r"""
    | (?P<close>")
    | (?P<open>\$\(+)
    | (?P<rest>[^"\\$`]+|.)
""",
    re.VERBOSE | re.DOTALL,
)
_BACKTICKS = re.compile(r"`((?:\\.|[^`\\])*)`", re.DOTALL)
_BACKTICKS_ESCAPE = re.compile(r"\\([\\`$\"])")
_LOST = "lost"  # the answer of a reader that lost its place in the text
_CASE = re.compile(r"\besac\b|\bcase\s+\S+\s+\{")  # the second is a spelling of zsh
_PIPELINE_RESULT_IS_READ = re.compile(r"pipe_?fail|pipestatus", re.IGNORECASE)


def _passes_through(words: list[str]) -> bool:
    """A `}` among the words ends a group in zsh, and then this was not the statement's only command."""
    if not words or words[0] not in _PASS_THROUGH or "}" in words:
        return False
    return words[0] != "sort" or not any(map(_SORT_CHECK.match, words[1:]))


def _hides_a_failure(words: list[str], before: bool) -> bool:
    """Does a pipe after this command hide a failure, its own or one from `before` it in the pipeline?
    A compound command is not judged, nor what is piped into it: its result is that of the last command
    that ran in it, which the text does not settle. The command's name is the first word that is no
    assignment, without its path."""
    name = next((word for word in words if not _ASSIGNMENT_WORD.match(word)), "")
    if name in _COMPOUND or name.startswith("("):
        return False
    return before or os.path.basename(name) not in _NOTHING_TO_HIDE


@dataclass
class _Command:
    """One command of a call, at any depth, for the options that ask what a command is: its words with
    their quoting removed and without redirects, the files it is fed from, and the heredocs and
    here-strings given to it; then the words and the texts of the command that a pipe leads from."""

    words: list[str]
    files: list[str]
    texts: list[str]
    words_before: list[str]
    texts_before: list[str]


# The marks of a redirect among the words: no argument of a command can hold a NUL byte.
_INTO, _FROM, _GIVEN = "\0>", "\0<", "\0<<<"


def _command(marked: list[str], texts: list[str], before: _Command | None) -> _Command:
    words: list[str] = []
    files: list[str] = []
    into: dict[str, list[str]] = {_INTO: [], _FROM: files, _GIVEN: texts}
    target = words
    for word in marked:
        if word in into:
            target = into[word]
        else:
            target.append(word)
            target = words
    if before is None:
        return _Command(words, files, texts, [], [])
    return _Command(words, files, texts, before.words, before.texts)


@dataclass
class _Level:
    """One nesting level of a Bash command: a double-quoted string, or the statements at the top or
    between parentheses. `hides`: the pipeline being read holds a command that can fail unseen.
    `passed`: `$?` is, here, the result of such a pipeline, ended by a pass-through command.
    `pieces` and `words` hold a string as its opening quote only; `values` holds what each word says,
    and the marks of redirects. `commands`: the list that every level of one call adds to, None when
    nobody asks for them."""

    commands: list[_Command] | None
    quoted: bool = False
    arithmetic: bool = False
    passed: bool = False
    hides: bool = False
    pieces: list[str] = field(default_factory=list)
    words: list[str] = field(default_factory=list)
    said: list[str] = field(default_factory=list)
    values: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    before: _Command | None = None

    def add(self, piece: str, said: str) -> None:
        self.pieces.append(piece)
        self.said.append(said)

    def end_word(self) -> None:
        if not self.pieces:
            return
        word, self.pieces = "".join(self.pieces), []
        value, self.said = "".join(self.said), []
        if word in _STATUS_ANEW:
            self.passed = False
        if word == "{" and _group_position(self.words):
            # a group begins, and with it a pipeline of its own
            self.words, self.values, self.hides = [], [], False
            return
        self.words.append(word)
        self.values.append(value)

    def end_statement(self, end: str) -> None:
        self.end_word()
        if not self.words:  # `|&`, or a line break after `|` or `&&`
            return
        words = _skip_prefixes(self.words, powershell=False)
        if self.commands is not None:
            marked = self.values[len(self.words) - len(words) :]
            command = _command(marked, self.texts, self.before)
            self.commands.append(command)
            self.before = command if end == "|" else None
        self.words, self.values, self.texts = [], [], []
        self.passed = self.hides and end not in ("|", "&") and _passes_through(words)
        self.hides = end == "|" and _hides_a_failure(words, self.hides)


class _MisreadScanner:
    """Finds the first read of a value that is not what it looks like. It uses the tokens and the
    heredoc reader of the scanner above, and unlike it follows a double-quoted string into the
    `$( )` inside: `"$(cat <<'EOF' ... EOF )"` is how a commit message is written, and its text must
    not be read as code. Quotes that do not pair mean that it lost its place, and a `case` would make it
    lose its place, for the `)` after a pattern closes nothing: then nothing is refused. With `collect`
    it fills `commands` with every command of the call, and empties it when it has lost its place."""

    def __init__(self, text: str, zsh: bool, collect: bool = False) -> None:
        self.text = text
        self.zsh_modifiers = zsh
        self.zsh_pipestatus = zsh and "pipestatus" not in text
        self.status = _PIPELINE_RESULT_IS_READ.search(text) is None
        self.commands: list[_Command] = []
        self.collects = self.commands if collect else None
        self.levels = [_Level(self.collects)]
        self.found: str | None = None
        self.opened: list[list[str]] = []  # the texts that a heredoc's body belongs to

    def _statements_level(self) -> _Level:
        """The innermost level that holds statements: a string always stands directly on one."""
        return self.levels[-2] if self.levels[-1].quoted else self.levels[-1]

    def _read(self, kind: str | None) -> None:
        if self.found is not None:
            return
        if (
            (kind == MODIFIER and self.zsh_modifiers)
            or (kind == PIPESTATUS and self.zsh_pipestatus)
            or (kind == STATUS and self.status and self._statements_level().passed)
        ):
            self.found = kind

    def _open(self, token: str, end: int) -> None:
        outer = self._statements_level()
        outer.add(token, token)
        depth = token.count("(")
        # `((` can also open a group in a group, where a heredoc is no shift: only `$((` counts
        dollar = end > depth and self.text[end - depth - 1] == "$"
        arithmetic = outer.arithmetic or (depth >= 2 and dollar)
        for _ in range(depth):
            self.levels.append(
                _Level(self.collects, arithmetic=arithmetic, passed=outer.passed)
            )

    def _close(self) -> None:
        self.levels[-1].end_statement(")")
        if len(self.levels) > 1:
            self.levels.pop()
        # what ran between the parentheses has set `$?` anew
        self._statements_level().passed = False

    def _backticks(self, pos: int) -> int | None:
        match = _BACKTICKS.match(self.text, pos)
        if match is None:
            return None
        inside = _BACKTICKS_ESCAPE.sub(r"\1", match.group(1))
        inner = _MisreadScanner(inside, self.zsh_modifiers, self.collects is not None)
        inner.zsh_pipestatus, inner.status = self.zsh_pipestatus, self.status
        level = self._statements_level()
        inner.levels[0].passed = level.passed
        found = inner.run()
        self.found = self.found or found
        self.commands += inner.commands
        level.add("`", match.group())
        level.passed = False
        return match.end()

    def _in_string(self, pos: int) -> int:
        match = _QUOTED_TOKEN.match(self.text, pos)
        if match is None:  # cannot happen: the last alternative takes any character
            return pos + 1
        if match.lastgroup == "close":
            self.levels.pop()
        elif match.lastgroup == "open":
            self._open(match.group(), match.end())
        else:
            self._read(match.lastgroup)
            if self.collects is not None:
                said = _BASH_DQ_ESCAPE.sub(r"\1", match.group())
                self._statements_level().said.append(said)
        return match.end()

    def _in_statements(self, pos: int, pending: list[tuple[str, bool]]) -> int | None:
        match = _BASH_TOKEN.match(self.text, pos)
        if match is None:  # cannot happen, as above
            return pos + 1
        level = self.levels[-1]
        kind, piece = match.lastgroup, match.group()
        if kind == "rest" and piece == "'":
            return None
        if kind in _PIECES:
            if kind == "word":
                for read in _READ.finditer(piece):
                    self._read(read.lastgroup)
            value = _unquote(str(kind), piece, powershell=False)
            level.add(value, value)
        elif kind == "open":
            self._open(piece, match.end())
        elif kind == "close":
            # The whole run at once, or its length would cost the square; but once a string is
            # open again, the next `)` is text of that string.
            end = match.start()
            while end < match.end() and not self.levels[-1].quoted:
                self._close()
                end += 1
            return end
        elif kind == "heredoc" and level.arithmetic:
            return match.start() + 2
        else:
            level.end_word()
            if kind == "fndef":  # what follows is the function's body
                level.end_statement(piece)
            elif kind == "redirect" and piece[-1] in "<>":
                into = _INTO if piece[-1] == ">" else _FROM
                level.values.append(_GIVEN if piece.endswith("<<<") else into)
            elif kind == "heredoc":
                self.opened.append(level.texts)
                tag = match.group("tag")
                pending.append(
                    (
                        tag if tag is not None else match.group("qtag"),
                        piece.startswith("<<-"),
                    )
                )
            elif kind == "sep":
                level.end_statement(piece)
                if piece == "\n" and pending:
                    end = match.end()
                    for tag, texts in zip(pending, self.opened, strict=True):
                        start = end
                        end = _skip_heredoc_bodies(self.text, start, [tag])
                        body = self.text[start:end].rstrip()
                        texts.append(body.removesuffix(tag[0]))
                    pending.clear()
                    self.opened.clear()
                    return end
        return match.end()

    def run(self) -> str | None:
        found = self._read_through()
        if found is _LOST:
            self.commands.clear()
            return None
        return found

    def _read_through(self) -> str | None:
        if _CASE.search(self.text):
            return _LOST
        pos: int | None = 0
        pending: list[tuple[str, bool]] = []
        while pos is not None and pos < len(self.text):
            if self.text[pos] == "`":
                pos = self._backticks(pos)
            elif self.levels[-1].quoted:
                pos = self._in_string(pos)
            elif self.text[pos] == '"':
                self.levels[-1].add('"', "")
                self.levels.append(_Level(self.collects, quoted=True))
                pos += 1
            else:
                pos = self._in_statements(pos, pending)
        if pos is None or any(level.quoted for level in self.levels):
            return _LOST
        for level in reversed(self.levels):
            level.end_statement("")
        return self.found


# -------------------------------------------- the options that ask what each command of a call is

# Where a command begins inside a PowerShell statement: after `=`, and after an opening parenthesis.
_POWERSHELL_ASSIGNED = re.compile(r"\$[\w:{}.]+\+?=(?!=)")
_ONE_TEXT = (["Out-String"], ["out-string"])  # it only joins what the pipe brings


def _until_closed(word: str, code: str) -> str:
    """`word` up to the parenthesis that closes what it stands in: a member or an index follows, as in
    `(Get-Item x).Name`. `code`: the word with its quoted characters masked."""
    closed = code.find(")")
    return word if closed < 0 else word[:closed]


def _powershell_commands(text: str) -> list[_Command]:
    """Every command of a PowerShell call, as `_MisreadScanner.commands` holds those of Bash."""
    scan = _scan(text, powershell=True)
    commands: list[_Command] = []
    before: _Command | None = None
    for statement in scan.found:
        if not statement.fed:
            before = None
        elif before is None:  # the pipe comes out of a script block
            before = _Command(["}"], [], [], [], [])
        parts: list[list[str]] = [[]]
        for index, word in enumerate(statement.words):
            code = statement.strings.get(index, word)
            if assigned := _POWERSHELL_ASSIGNED.match(code):
                word, code = word[assigned.end() :], code[assigned.end() :]
                parts.append([])
            elif code in ("=", "+="):
                word = code = ""
                parts.append([])
            opened = code.rfind("(") + 1
            if opened:
                before_it = _until_closed(word[:opened], code[:opened])
                parts[-1].append(before_it.strip("$@("))
                parts.append([])
            parts[-1].append(_until_closed(word[opened:], code[opened:]))
        for part in parts:
            words = _skip_prefixes([word for word in part if word], powershell=True)
            marked = [_INTO if re.fullmatch(r"[\d*]?>>?", w) else w for w in words]
            if marked:
                commands.append(_command(marked, statement.texts, before))
        if not commands or statement.end != "|":
            before = None
        elif before is None or commands[-1].words[:1] not in _ONE_TEXT:
            before = commands[-1]
    for inside in scan.substitutions:  # each is shorter than its string
        commands += _powershell_commands(inside)
    return commands


# Programs that only start the one after them, each with its options whose value is a word of its own.
# All options are skipped, and so is a number or a duration.
_CARRIERS: dict[str, frozenset[str]] = {
    "sudo": frozenset({"-u", "--user", "-g", "--group", "-p", "-D"}),
    "env": _ENV_OPTIONS_WITH_ARGUMENT,
    "timeout": frozenset({"-s", "--signal"}),
    "xargs": frozenset({"-I", "-d", "-a", "-E"}),
    "exec": frozenset({"-a"}),
    "nohup": frozenset(),
    "nice": frozenset(),
}
_DURATION = re.compile(r"\d+(?:\.\d+)?[smhd]?")


def _program(word: str) -> str:
    """The name of a program without its path, its case and `.exe`."""
    name = word.replace("\\", "/").rpartition("/")[2]
    return name.lower().removesuffix(".exe")


def _own_words(words: list[str]) -> list[str]:
    """The words of the program that does the work, after assignments and carriers."""
    index = 0
    while index < len(words):
        if (valued := _CARRIERS.get(_program(words[index]))) is not None:
            index += 1
            while index < len(words) and (
                words[index].startswith("-") or _DURATION.fullmatch(words[index])
            ):
                index += 2 if words[index] in valued else 1
        elif _ASSIGNMENT_WORD.match(words[index]):
            index += 1
        else:
            break
    return words[index:]


# deny_stored_login. The files hold logins as text: git's, the one of gh, and netrc.
_LOGIN_FILE = re.compile(
    r"(?:^|[/\\])(?:\.git-credentials|\.?config[/\\]git[/\\]credentials"
    r"|(?:gh|github cli)[/\\]hosts\.yml|[._]netrc)$",
    re.IGNORECASE,
)
_PRINTS_A_FILE = frozenset(
    [
        "cat",
        "bat",
        "less",
        "more",
        "head",
        "tail",
        "tac",
        "nl",
        "strings",
        "base64",
        "xxd",
        "od",
        "cut",
        "sort",
        "get-content",
        "gc",
        "type",
    ]
)
_COPIES_A_FILE = frozenset({"cp", "scp", "copy-item"})
# What searches a file, each with two sets of letters: the options that take a value, and those with which
# it shows nothing of the file (a count, a yes or no, a change in place). PowerShell's has whole words.
_SEARCHES_A_FILE = {
    **dict.fromkeys(("grep", "egrep", "fgrep"), ("ABCDdefm", "Lclq")),
    "rg": ("ABCEMTdefgjmrt", "clq"),
    "sed": ("efl", "i"),
    "awk": ("Fefv", ""),
    **dict.fromkeys(("select-string", "sls", "findstr"), ("", "")),
}
_SEARCH_WORDS_WITH_VALUE = frozenset(
    [
        "--include",
        "--exclude",
        "--exclude-dir",
        "--glob",
        "--iglob",
        "--type",
        "--type-not",
        "--regexp",
        "--file",
        "--expression",
        "--max-count",
        "--max-depth",
        "--color",
        "-pattern",
        "-include",
        "-exclude",
        "-encoding",
        "-context",
    ]
)
_VALUE_MARK = re.compile(r"[=:]")
_GIVES_THE_PATTERN = frozenset(
    {"--regexp", "--file", "--expression", "-pattern", "/c", "/g"}
)
_SHOWS_NOTHING = frozenset(
    [
        "--quiet",
        "--silent",
        "--count",
        "--files-with-matches",
        "--files-without-match",
        "--in-place",
        "-quiet",
    ]
)
_GIT_OPTIONS_WITH_ARGUMENT = frozenset(
    {
        "-C",
        "-c",
        "--git-dir",
        "--work-tree",
        "--namespace",
        "--attr-source",
        "--config-env",
    }
)
_WINDOWS_STORE = "windows.security.credentials.passwordvault"


def _searched(name: str, rest: list[str]) -> list[str]:
    """The files that a search shows something of. Its pattern is no file, nor is the value of another
    option."""
    valued, silent = _SEARCHES_A_FILE[name]
    files: list[str] = []
    operands: list[str] = []
    given = False  # an option gives the pattern, so no operand is one
    windows = not valued and ("/" if name == "findstr" else "-")
    words = iter(rest)
    for word in words:
        if word == "--":
            operands += words
        elif word.startswith("--") or (windows and word.startswith(windows)):
            option, *value = _VALUE_MARK.split(word.lower(), maxsplit=1)
            if option in _SHOWS_NOTHING:
                return []
            given = given or option in _GIVES_THE_PATTERN
            if option in _POWERSHELL_PATH_PARAMETERS:
                files.append("".join(value) or next(words, ""))
            elif option in _SEARCH_WORDS_WITH_VALUE and not value:
                next(words, "")
        elif word.startswith("-"):
            for at, letter in enumerate(word[1:], 2):
                if letter in silent:
                    return []
                if letter in valued:
                    given = given or letter in "ef"
                    if at == len(word):
                        next(words, "")
                    break
        else:
            operands.append(word)
    return files + operands[0 if given else 1 :]


def _copied(rest: list[str]) -> list[str]:
    """The files that a copy reads: not the last one, which it writes, where no option names its target."""
    files: list[str] = []
    named = False
    words = iter(rest)
    for word in words:
        if word.lower().startswith("-dest"):
            named = True
            next(words, "")
        elif word.startswith(("-t", "--target")):
            named = True
        elif not word.startswith("-"):
            files.append(word)
    return files if named or len(files) == 1 else files[:-1]


def _reads_a_login(command: _Command) -> bool:
    """Does this command put a stored sign-in out? One that uses it (a push), changes it or says whether
    there is one does not."""
    if any(map(_LOGIN_FILE.search, command.files)):
        return True
    words = _own_words(command.words)
    if not words:
        return False
    name, rest = _program(words[0]), words[1:]
    if name == "git":
        index = 0
        while index < len(rest) and rest[index].startswith("-"):
            index += 2 if rest[index] in _GIT_OPTIONS_WITH_ARGUMENT else 1
        name, rest = "git-" + "".join(rest[index : index + 1]), rest[index + 1 :]
    operands = [word for word in rest if not word.startswith("-")]
    if name.startswith("git-credential"):
        return "fill" in operands or "get" in operands
    if name == "gh":
        asked = operands[:2]
        shows = "-t" in rest or "--show-token" in rest
        return (
            asked == ["auth", "token"]
            or operands[:3] == ["auth", "git-credential", "get"]
            or (asked == ["auth", "status"] and shows)
        )
    if name == "security":
        shows = any(word.startswith(("-w", "-g", "-d")) for word in rest)
        asks = ("find-generic-password", "find-internet-password", "dump-keychain")
        return shows and rest[0] in asks
    if name == "secret-tool":
        return rest[:1] in (["lookup"], ["search"])
    if name == "get-storedcredential":
        return True
    if name == "new-object" or words[0].startswith("["):
        return any(_WINDOWS_STORE in word.lower() for word in words)
    if name in _SEARCHES_A_FILE:
        rest = _searched(name, rest)
    elif name in _COPIES_A_FILE:
        rest = _copied(rest)
    elif name not in _PRINTS_A_FILE:
        return False
    return any(map(_LOGIN_FILE.search, rest))


# deny_inline_script. A starting value: `perl -e`, `ruby -e`, `awk` and `sed` are everyday one-liners.
_INTERPRETER = re.compile(
    r"(?P<python>(?:python|pypy)[\d.]*w?|py)|(?P<node>node|nodejs)"
    r"|(?P<sh>bash|sh|zsh|dash|ksh)|(?P<powershell>pwsh|powershell)"
)
_RUNNERS = frozenset(
    {"uv", "poetry", "pipenv", "pdm", "hatch"}
)  # `<runner> run python`
_BREAKS = re.compile(r"""['"`\\]|\.[*+]|\[\^|\(\?""")
# What gives the script, with the script in the same word or in the next one.
_GIVES_A_SCRIPT = {
    "python": re.compile(r"-[bBdEiIOPqRsSuvx]*c(?P<glued>.*)", re.DOTALL),
    "node": re.compile(r"(?:-e|-p|-pe|--eval|--print)(?:=(?P<glued>.*))?\Z", re.DOTALL),
    "sh": re.compile(r"-[A-Za-z]*c(?P<glued>)\Z"),
    "powershell": re.compile(r"-c(?:o|om[a-z]*)?(?P<glued>)\Z", re.IGNORECASE),
}
_TAKES_AN_ARGUMENT = {
    "python": re.compile(r"-[XW]\Z|--check-hash-based-pycs\Z"),
    "node": re.compile(r"-[rC]\Z|--(?:require|import|loader|conditions)\Z"),
    "sh": re.compile(r"-[A-Za-z]*[oO]\Z|--(?:rcfile|init-file)\Z"),
    "powershell": re.compile(
        r"-(?:ex|ep|o|in|w|v|settings|psc|config|cu)[a-z]*\Z", re.IGNORECASE
    ),
}
# After these the interpreter runs a file or a module, and the rest is not its own.
_RUNS_A_FILE = {
    "python": re.compile(r"-[bBdEiIOPqRsSuvx]*m"),
    "powershell": re.compile(r"-(?:f|enc|ec|e\Z)", re.IGNORECASE),
}


def _interpreter(words: list[str]) -> tuple[str, list[str]]:
    """The kind of interpreter that these words start, "" for none, and its arguments."""
    if words and _program(words[0]) in _RUNNERS and words[1:2] == ["run"]:
        value = False  # the word before is an option, so this one can be its value
        for index, word in enumerate(words[2:], 2):
            if _INTERPRETER.fullmatch(_program(word)):
                words = words[index:]
                break
            if not word.startswith("-") and not value:
                break
            value = word.startswith("-")
    kind = _INTERPRETER.fullmatch(_program(words[0])) if words else None
    return (str(kind.lastgroup), words[1:]) if kind else ("", [])


_NOTHING = "\0"  # the answer for a `python -` that nothing feeds: no script can hold this character
_NULL_DEVICES = frozenset({"/dev/null", "nul"})
# What follows one of these feeds the whole group, and what `exec` opens the rest of the call.
_FEEDS_MORE = frozenset({"}", "done", "fi", "exec"})
# Bash: a function, which its caller can feed; `>(python -)`; and a shift in `(( ))`, which the scanner
# takes for the first heredoc, so that the one after it looks empty.
_FEEDS_FROM_AFAR = re.compile(r"(?:\bfunction\s+\S+|\(\s*\))\s*[{(]|>\(|\(\([^()\n]*<<")


def _is_fed(command: _Command) -> bool:
    if command.words_before or any(text.strip() for text in command.texts):
        return True
    return any(file.lower() not in _NULL_DEVICES for file in command.files)


def _feeds_more_than_itself(command: _Command) -> bool:
    first = command.words[0] if command.words else ""
    return (first in _FEEDS_MORE or first.startswith("(")) and _is_fed(command)


def _inline_script(command: _Command) -> str:
    """The script that this command hands to an interpreter as text, "" for none."""
    kind, rest = _interpreter(_own_words(command.words))
    if not kind:
        return ""
    index = 0
    while index < len(rest) and rest[index].startswith("-") and rest[index] != "-":
        word = rest[index]
        index += 1
        if given := _GIVES_A_SCRIPT[kind].match(word):
            script = given.group("glued") or " ".join(rest[index : index + 1])
            if kind == "powershell":
                script = " ".join(rest[index:])
            # a here-string of PowerShell stands beside the words
            return "\n".join(command.texts) if script == _UNREADABLE else script
        if kind in _RUNS_A_FILE and _RUNS_A_FILE[kind].match(word):
            return ""
        if _TAKES_AN_ARGUMENT[kind].match(word):
            index += 1
    if rest[index:] and rest[index] != "-":
        return ""  # a file, and what follows is given to it
    if kind == "python" and rest[index:] and not _is_fed(command):
        return _NOTHING
    return "\n".join([*command.texts, *command.texts_before])


# deny_piped_check. The filters are the commands that pass text on, and those that choose lines.
_FILTERS = (
    _PASS_THROUGH
    | frozenset(_SEARCHES_A_FILE)
    | frozenset(
        [
            "less",
            "more",
            "select-object",
            "select",
            "where-object",
            "where",
            "?",
            "measure-object",
            "measure",
        ]
    )
)
# What only asks: for the help, the version or a list of the tests, or what a run would do.
_ONLY_ASKS = frozenset(
    [
        "--help",
        "-h",
        "--version",
        "-V",
        "--collect-only",
        "--co",
        "--fixtures",
        "--markers",
        "--listTests",
        "--list-tests",
        "--dry-run",
    ]
)
_CUTS_SHORT = re.compile(r"-f(?:i[a-z]*)?\Z", re.IGNORECASE)  # `-First` ends the check


def _is_listed(words: list[str], checks: tuple[tuple[str, ...], ...]) -> bool:
    """Do these words start one of the listed commands? Options, with a value of their own, may stand
    between its words. A command that only asks has no result, unless it is listed as it stands."""
    if not words:
        return False
    asks = _ONLY_ASKS.intersection(words)
    for check in checks:
        if _program(words[0]) != _program(check[0]) or asks.difference(check):
            continue
        left, value = list(check[:0:-1]), False
        for word in words[1:]:
            if not left:
                break
            option = word.startswith("-")
            if word == left[-1]:
                left.pop()
                value = False
            elif option or value:
                value = option
            else:
                break
        if not left:
            return True
    return False


def _hides_a_check(
    command: _Command, checks: tuple[tuple[str, ...], ...], code_is_read: bool
) -> bool:
    """Is this a filter behind a listed command? `code_is_read`: the call names `$LASTEXITCODE`, which
    keeps the command's own result unless the filter ended it early."""
    if not command.words_before or not checks:
        return False
    words = _own_words(command.words)
    if not words or _program(words[0]) not in _FILTERS:
        return False
    if code_is_read and not any(map(_CUTS_SHORT.match, words)):
        return False
    return _is_listed(_own_words(command.words_before), checks)


# deny_skipped_git_hook. The hooks that can stop each command, and the options by which git passes over them.
_GIT_HOOKS = {"commit": ("pre-commit", "commit-msg"), "push": ("pre-push",)}
_NO_VERIFY = "--no-verify"
_LEAST = len("--no-veri")  # git takes the beginning of an option that no other one has
# A word of `git commit` with letters for options. The value of the first that takes one is the rest of the word,
# or for `next` the word behind it. A text that begins with a dash is no such word.
_COMMIT_LETTERS = re.compile(
    r"-(?P<plain>[^\W\d_mFCctuS]*)(?:(?P<next>[mFCct])|[mFCctuS].*)?", re.DOTALL
)
_HOOKS_SETTING = "core.hookspath"
# A line of a git settings file that names the hooks folder, whatever the section above it: no other has this key.
_HOOKS_PATH = re.compile(
    r"^[ \t]*hookspath[ \t]*=([^\r\n]*)", re.IGNORECASE | re.MULTILINE
)
_SETTINGS_BYTES = 1024 * 1024
_GIT_BASH_DRIVE = re.compile(r"\A/([A-Za-z])(?=/|\Z)")
# A folder on another computer. Windows hands it the person's name and a proof of the password when it is opened,
# and this hook runs before anybody has allowed the call.
_ELSEWHERE = re.compile(r"[/\\]{2}")


def _has_no_verify(words: list[str], commit: bool) -> bool:
    """Whether the words behind `git commit` or `git push` hold the option that skips the hooks. A letter in
    the value of another one is none, as in `-m -n` and `-uno`."""
    rest = iter(words)
    for word in rest:
        if word == "--":
            return False
        if word.startswith("--"):
            if len(word) >= _LEAST and _NO_VERIFY.startswith(word):
                return True
        elif commit and (letters := _COMMIT_LETTERS.fullmatch(word)):
            if "n" in letters["plain"]:
                return True
            if letters["next"]:
                next(rest, "")
    return False


def _leads_elsewhere(path: str, top: str) -> bool:
    """Whether `path` lies on another computer although the repository at `top` does not."""
    here = _ELSEWHERE.match(top) is None
    return os.name == "nt" and here and _ELSEWHERE.match(path) is not None


def _hooks_folder(folder: str) -> tuple[str, str] | None:
    """The top of the repository that holds `folder`, and the folder in which git looks for its hooks; None
    when it cannot be told. A linked worktree and a submodule have a file `.git` that leads to the git folder."""
    top = os.path.abspath(folder)
    while not _kp_marks(top, ".git"):
        up = os.path.dirname(top)
        if up == top:
            return None
        top = up
    git = os.path.join(top, ".git")
    if os.path.isfile(git):
        pointer = _kp_bytes(git, _KP_POINTER_BYTES)
        if pointer is None or not pointer.startswith(_KP_POINTER):
            return None
        named = pointer.removeprefix(_KP_POINTER).rstrip(b"\r\n")
        git = os.path.join(top, os.fsdecode(named))
        if _leads_elsewhere(git, top):
            return None
        shared = os.path.join(git, "commondir")
        if os.path.isfile(shared):
            held = _kp_bytes(shared, _KP_POINTER_BYTES) or b""
            git = os.path.join(git, os.fsdecode(held.rstrip(b"\r\n")))
            if _leads_elsewhere(git, top):
                return None
    settings = _kp_bytes(os.path.join(git, "config"), _SETTINGS_BYTES) or b""
    paths = _HOOKS_PATH.findall(settings.decode("utf-8", errors="replace"))
    if not paths:
        return top, os.path.join(git, "hooks")
    path = paths[-1].strip().strip('"').replace("\\\\", "\\")
    place = os.path.join(top, os.path.expanduser(path))
    return None if _leads_elsewhere(place, top) else (top, place)


def _skipped_hooks(command: _Command, start: str) -> list[str]:
    """The git hooks that this command, sent in the folder `start`, tells git to pass over although they are
    installed: none for another command, and none when the repository cannot be read."""
    words = _own_words(command.words)
    if not words or _program(words[0]) != "git":
        return []
    folder, other, index = start, None, 1
    while index < len(words) and words[index].startswith("-"):
        option, value = words[index], "".join(words[index + 1 : index + 2])
        if option == "-C":
            if "$" in value or "`" in value:
                return []
            if os.name == "nt":
                if _ELSEWHERE.match(value):
                    return []
                value = _GIT_BASH_DRIVE.sub(r"\1:/", value, count=1)
            folder = os.path.join(folder, os.path.expanduser(value))
        elif option == "-c" and value.lower().startswith(_HOOKS_SETTING):
            other = value.partition("=")[2]
        index += 2 if option in _GIT_OPTIONS_WITH_ARGUMENT else 1
    name = "".join(words[index : index + 1])
    if name not in _GIT_HOOKS:
        return []
    skips = _has_no_verify(words[index + 1 :], name == "commit")
    if not skips and other is None:
        return []
    try:
        found = _hooks_folder(folder)
        if found is None:
            return []
        top, place = found
        if not skips and _kp_same(os.path.join(top, other or ""), place):
            return []  # the folder that is in force
        return [
            hook
            for hook in _GIT_HOOKS[name]
            if os.path.isfile(path := os.path.join(place, hook))
            and os.access(path, os.X_OK)
        ]
    except (OSError, ValueError):  # ValueError: bytes that are no path
        return []


def judge(
    command: str,
    tool: str,
    config: Config,
    project_dir: str,
    zsh: bool = False,
    folder: str = "",
) -> tuple[str, str] | None:
    """What the hook says about `command`: (family, rule) to deny, None to allow. The switch is not
    read here; `decide` reads it. `zsh`: the Bash tool's shell is zsh. `folder`: where that shell stands,
    else `project_dir`."""
    powershell = tool == "PowerShell"
    text = (_CONTINUATION_POWERSHELL if powershell else _CONTINUATION).sub("", command)
    commands: list[_Command] = []
    if (
        config.deny_stored_login
        or config.deny_inline_script
        or config.deny_piped_check
        or config.deny_skipped_git_hook
    ):
        if powershell:
            commands = _powershell_commands(text)
        else:
            scanner = _MisreadScanner(text, zsh, collect=True)
            scanner.run()
            commands = scanner.commands
    if config.deny_stored_login and any(map(_reads_a_login, commands)):
        return LOGIN, LOGIN
    rule = _leading_assignment(text, powershell, config)
    if rule:
        return ASSIGN, rule
    statements = _statements(text, powershell)
    exempt = _form_exempts_first(text, statements, tool, config, project_dir)
    found = _move_or_shadow(statements, config, powershell, exempt)
    if found:
        return found
    if config.deny_misread_shell and not powershell:
        misread = _MisreadScanner(text, zsh).run()
        if misread:
            return misread, misread
    checks = config.deny_piped_check
    if checks and _PIPELINE_RESULT_IS_READ.search(text):
        checks = ()
    code_is_read = powershell and "lastexitcode" in text.lower()
    fed_elsewhere = any(map(_feeds_more_than_itself, commands)) or (
        not powershell and _FEEDS_FROM_AFAR.search(text) is not None
    )
    for one in commands:
        script = _inline_script(one) if config.deny_inline_script else ""
        if _BREAKS.search(script):
            return INLINE, INLINE
        if script == _NOTHING and not fed_elsewhere:
            return UNFED, UNFED
        if _hides_a_check(one, checks, code_is_read):
            return PIPED, PIPED
        if config.deny_skipped_git_hook:
            hooks = _skipped_hooks(one, folder or project_dir)
            if hooks:
                return SKIP, " and ".join(hooks)
    return None


# ----------------------------------------------------------------------------------- the reply


def _forms_sentence(
    config: Config, tool: str, project_dir: str, session_dir: str
) -> str:
    """The forms `tool` may use. A form's folder lies under `project_dir`: a session that started in
    another folder cannot reach it by its relative path, so it is offered the absolute one alone,
    quoted, since that path can hold a space."""
    forms = [form for form in config.allowed_forms if form.tool == tool]
    if not forms:
        return ""
    root = project_dir.rstrip("/\\")
    allowed = "; ".join(
        f'cd "{root}/{form.folder}" && {" or ".join(form.then)} ...'
        if project_dir != session_dir
        else f"cd {form.folder} && {' or '.join(form.then)} ... (the folder spelled {form.folder} or {root}/{form.folder})"
        for form in forms
    )
    return f" This project allows only: {allowed}."


def _warning(problems: list[str]) -> str:
    text = "; ".join(problems)[:600]
    return (
        f"shell-prefix hook: {'/'.join(CONFIG_PARTS)} is not usable ({text}); this call was not judged. "
        "Fix the file, or delete it to switch the hook off."
    )


# --- kit project: begin ---------------------------------------------------------------------------
# A copy of the support CLI's lemmi_ai_kit.workspace.kit_project, byte for byte the same in every
# standalone file that holds this block (skill scripts and hooks), each of which imports only the
# standard library. tests/test_kit_project.py names them, holds them equal to one another and their
# answers equal to the support CLI's. Edit all of them together, or none.
class KitProjectUnknown(Exception):
    """The kit project cannot be measured: `path` names what could not be read, `what` says why.
    Which project a session's lessons and usage belong in is then unknown."""

    def __init__(self, path: str, what: str) -> None:
        super().__init__(f"{path}: could not measure: {what}")
        self.path = path
        self.what = what


# A line: its number from 1, its text, and whether it is fenced.
_KpLine = tuple[int, str, bool]
_KP_MAP_PARTS = (".ai", "team-map.md")
_KP_COLUMNS = (
    "Service",
    "Owner",
    "Language",
    "Rules file",
    "Test command",
    "Produces",
    "Consumes",
)
_KP_NOT_OPENED = "it resolves outside the workspace or cannot be resolved; not opened"
_KP_MAP_BYTES = 4 * 1024 * 1024  # workspace.MAP_BYTES
_KP_POINTER = b"gitdir: "  # workspace.GIT_POINTER
_KP_POINTER_BYTES = 64 * 1024  # workspace.GIT_POINTER_BYTES
# The patterns of workspace.MARKER_RE and spec_tables' fence, delimiter-row and cell readers, kept
# as text and compiled by `re`'s own cache, so no file gains a compiled pattern of its own.
_KP_MARKER = r"\s*<!--\s*lemmi-ai-kit:(?P<edge>begin|end)\s+(?P<id>[A-Za-z0-9_-]+)(?:\s.*?)?-->\s*"
_KP_FENCE = r"\s*(?P<run>`{3,}+(?!.*`)|~{3,})(?P<rest>.*)"
_KP_DELIMITER = r"\s*(?:\|\s*)?:?-+:?\s*(?:\|\s*:?-+:?\s*)*(?:\|\s*)?"
_KP_PIPE = r"(?<!\\)\|"
# The working folders of a `.ai/`, and what macOS writes in a folder opened in Finder
# (workspace.WORKING_FOLDERS, workspace.FINDER_FILE).
_KP_WORKING = frozenset({"handoffs", "retrospectives", "tasks", "tmp"})
_KP_FINDER = ".DS_Store"


def _kp_marks(folder: str, entry: str) -> bool:
    """Whether `folder`'s `.ai` or `.git` entry marks it a project: `.ai` a folder, `.git` a
    folder or a worktree's file (checks.marks_a_project)."""
    path = os.path.join(folder, entry)
    return os.path.isdir(path) or (entry == ".git" and os.path.isfile(path))


def _kp_own(folder: str) -> bool:
    """Whether `folder` holds a `.ai/` folder of its own for rules 1 and 2: one that is empty,
    cannot be listed, or holds a name besides `.DS_Store` that is no working folder. One that
    holds only working folders is passed over (workspace._working_only)."""
    if not _kp_marks(folder, ".ai"):
        return False
    try:
        with os.scandir(os.path.join(folder, ".ai")) as entries:
            names = {entry.name for entry in entries} - {_KP_FINDER}
    except OSError:
        return True
    return not names or not names <= _KP_WORKING


def _kp_bytes(opened: str, limit: int | None) -> bytes | None:
    """The bytes of the file at `opened` when it is a regular file of at most `limit` bytes (any
    size with no limit), else None: opened without waiting and statted open, so a named pipe or
    a device never holds a hook, and read no further than one byte past `limit`
    (workspace._bytes_within). OSError when it cannot be opened or read."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(opened, flags)
    try:
        if os.fstat(descriptor).st_mode & 0o170000 != 0o100000:  # not stat.S_ISREG
            return None
        with open(descriptor, "rb", closefd=False) as handle:
            data = handle.read(-1 if limit is None else limit + 1)
    finally:
        os.close(descriptor)
    return data if limit is None or len(data) <= limit else None


def _kp_seen(path: str, named: str) -> bool:
    """Whether anything sits at `path`, a link not followed; could not measure naming `named` when
    the system refuses to say."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"it could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return True


def _kp_is_file(path: str, named: str) -> bool:
    """Whether `path` is a regular file, links followed; could not measure naming `named`."""
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return os.path.isfile(path)


def _kp_is_link(path: str) -> bool:
    """A symlink, or on Windows a junction (stat.IO_REPARSE_TAG_MOUNT_POINT)."""
    if os.path.islink(path):
        return True
    if sys.platform == "win32":
        try:
            return os.lstat(path).st_reparse_tag == 0xA0000003
        except OSError:
            return False
    return False


def _kp_same(first: str, second: str) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(
        os.path.abspath(second)
    )


def _kp_within(path: str, root: str) -> bool:
    path, root = os.path.normcase(path), os.path.normcase(root)
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # another drive
        return False


def _kp_guard(workspace: str, path: str) -> str | None:
    """`path` resolved, when it stays inside `workspace` read lexically and after its links are
    followed; None when it leaves (workspace.guard)."""
    root = os.path.normpath(os.path.abspath(workspace))
    lexical = os.path.normpath(os.path.join(root, path))
    if not _kp_within(lexical, root):
        return None
    try:
        resolved = os.path.realpath(lexical)
        real_root = os.path.realpath(root)
    except (OSError, ValueError):
        return None
    return resolved if _kp_within(resolved, real_root) else None


def _kp_fence(text: str) -> tuple[str, str] | None:
    match = re.fullmatch(_KP_FENCE, text)
    return None if match is None else (match["run"], match["rest"].strip())


def _kp_closes(run: str, opening: str) -> bool:
    return run[0] == opening[0] and len(run) >= len(opening)


def _kp_spans(texts: list[str]) -> list[tuple[int, int | None]]:
    """The fenced blocks among `texts`, each its opening index and its closing one, None for a
    block that runs to the end (spec_tables._fence_spans)."""
    spans: list[tuple[int, int | None]] = []
    opened: tuple[int, str] | None = None
    for index, text in enumerate(texts):
        fence = _kp_fence(text)
        if fence is None:
            continue
        if opened is None:
            opened = (index, fence[0])
        elif _kp_closes(fence[0], opened[1]) and not fence[1]:
            spans.append((opened[0], index))
            opened = None
    if opened is not None:
        spans.append((opened[0], None))
    return spans


def _kp_refuse_open_fences(path: str, texts: list[str]) -> None:
    for first, last in _kp_spans(texts):
        if last is None:
            raise KitProjectUnknown(path, "a code block that is never closed")
        opening = _kp_fence(texts[first])
        for text in texts[first + 1 : last]:
            inner = _kp_fence(text)
            if opening and inner and _kp_closes(inner[0], opening[0]):
                why = "a code block that holds the opening fence of another block"
                raise KitProjectUnknown(path, why)


def _kp_read(path: str, opened: str, markdown: bool) -> list[_KpLine]:
    """The lines of the file at `opened`, named `path`: could not measure when it cannot be read
    or is not UTF-8 text, and for a Markdown file when a code block cannot be closed
    (spec_tables.read_document)."""
    try:
        data = _kp_bytes(opened, None)
    except FileNotFoundError:
        raise KitProjectUnknown(path, "the file is absent") from None
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(path, why) from None
    if data is None:
        raise KitProjectUnknown(path, "the file is no regular file; not read")
    body = data.removeprefix(b"\xef\xbb\xbf")
    if b"\0" in body:
        why = "the file holds a NUL character, so it is not UTF-8 text"
        raise KitProjectUnknown(path, why)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise KitProjectUnknown(path, "the file is not UTF-8 text") from None
    texts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if texts and not texts[-1]:
        texts.pop()
    if markdown:
        _kp_refuse_open_fences(path, texts)
    fenced = [False] * len(texts)
    for first, last in _kp_spans(texts):
        for index in range(first, len(texts) if last is None else last + 1):
            fenced[index] = True
    return [
        (number, line, mark)
        for number, (line, mark) in enumerate(zip(texts, fenced, strict=True), start=1)
    ]


def _kp_blocks(path: str, lines: list[_KpLine], block: str) -> list[list[_KpLine]]:
    """The bodies of every `block` block of `lines`; could not measure for a broken marker
    (workspace.blocks_in)."""
    found: list[list[_KpLine]] = []
    opened: int | None = None
    for number, text, fenced in lines:
        match = None if fenced else re.fullmatch(_KP_MARKER, text)
        if match is None or match["id"] != block:
            continue
        if match["edge"] == "begin":
            if opened is not None:
                why = f"a second begin marker of {block} before the end of the one at line {opened}"
                raise KitProjectUnknown(path, why)
            opened = number
            continue
        if opened is None:
            why = f"an end marker of {block} with no begin marker"
            raise KitProjectUnknown(path, why)
        found.append(lines[opened : number - 1])
        opened = None
    if opened is not None:
        raise KitProjectUnknown(path, f"a begin marker of {block} with no end marker")
    return found


def _kp_marked_blocks(workspace: str, path: str, block: str) -> list[list[_KpLine]]:
    """Every `block` block of the Markdown file at `path`; none when it is absent or no regular
    file (workspace.marked_blocks)."""
    if not _kp_seen(path, path):
        return []
    guarded = _kp_guard(workspace, path)
    if guarded is None:
        raise KitProjectUnknown(path, _KP_NOT_OPENED)
    if not _kp_is_file(guarded, path):
        return []
    return _kp_blocks(path, _kp_read(path, guarded, True), block)


def _kp_cells(text: str) -> list[str]:
    stripped = text.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(_KP_PIPE, stripped)]


def _kp_is_row(line: _KpLine) -> bool:
    return not line[2] and "|" in line[1] and bool(line[1].strip())


def _kp_piped(line: _KpLine) -> bool:
    return line[1].lstrip().startswith("|")


def _kp_is_folder_name(name: str) -> bool:
    return bool(name) and name not in (".", "..") and not ({"/", "\\"} & set(name))


def _kp_values(cell: str) -> list[str]:
    """The values of a list cell, split at each comma outside parentheses
    (spec_tables.split_values with the empty token `-`)."""
    text = cell.strip()
    if not text or text == "-":
        return []
    values: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "," and depth == 0:
            values.append("".join(current).strip())
            current = []
            continue
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        current.append(char)
    values.append("".join(current).strip())
    return values


def _kp_table_starts(lines: list[_KpLine]) -> list[int]:
    starts: list[int] = []
    index = 0
    while index + 1 < len(lines):
        header, delimiter = lines[index], lines[index + 1]
        if (
            _kp_is_row(header)
            and _kp_is_row(delimiter)
            and re.fullmatch(_KP_DELIMITER, delimiter[1])
        ):
            starts.append(index)
            index += 2
            while index < len(lines) and _kp_is_row(lines[index]):
                index += 1
            continue
        index += 1
    return starts


def _kp_table(path: str, body: list[_KpLine]) -> tuple[list[str], list[list[str]]]:
    """The columns and the rows of the one table in a `team-map` block's body, with every refusal
    of the table reader (spec_tables.read_table)."""
    starts = _kp_table_starts(body)
    if len(starts) != 1:
        why = "no table" if not starts else "a second table"
        raise KitProjectUnknown(path, f"{why} under the team-map block")
    columns = _kp_cells(body[starts[0]][1])
    if len(_kp_cells(body[starts[0] + 1][1])) != len(columns):
        why = "the table under the team-map block has a delimiter row unlike its header"
        raise KitProjectUnknown(path, why)
    if len(set(columns)) != len(columns):
        why = "the table under the team-map block repeats a column"
        raise KitProjectUnknown(path, why)
    missing = [column for column in _KP_COLUMNS if column not in columns]
    if missing:
        why = f"the table under the team-map block has no {', '.join(missing)} column"
        raise KitProjectUnknown(path, why)
    rows: list[list[str]] = []
    after = starts[0] + 2
    while after < len(body) and _kp_is_row(body[after]):
        cells = _kp_cells(body[after][1])
        if len(cells) != len(columns):
            why = f"a row of the table under the team-map block has {len(cells)} cells"
            raise KitProjectUnknown(path, why)
        rows.append(cells)
        after += 1
    piped = all(_kp_piped(line) for line in body[starts[0] : after])
    for line in body[after:]:
        if _kp_is_row(line) and (_kp_piped(line) or not piped):
            why = "a row after the end of the table under the team-map block"
            raise KitProjectUnknown(path, why)
    return columns, rows


def _kp_services(path: str, body: list[_KpLine]) -> frozenset[str]:
    """The services a `team-map` block's table lists whose names each name one folder, with every
    refusal of the team map's reader (spec_tables.read_team_map_table)."""
    columns, rows = _kp_table(path, body)
    names: set[str] = set()
    for cells in rows:
        row = dict(zip(columns, cells, strict=True))
        service = row["Service"]
        if service in ("", "-") or "," in service:
            why = "the team-map block: a Service cell is empty or names more than one value"
            raise KitProjectUnknown(path, why)
        if "" in _kp_values(row["Produces"]) or "" in _kp_values(row["Consumes"]):
            why = "the team-map block: a list cell holds an empty value between two commas"
            raise KitProjectUnknown(path, why)
        if _kp_is_folder_name(service):
            names.add(service)
    return frozenset(names)


def _kp_names_listed(lines: list[_KpLine]) -> frozenset[str]:
    """The service names `lines` list, read leniently (workspace._names_listed)."""
    rows = [line[1] for line in lines if _kp_is_row(line)]
    header = next(
        (index for index, row in enumerate(rows) if "Service" in _kp_cells(row)), None
    )
    if header is None:
        return frozenset()
    column = _kp_cells(rows[header]).index("Service")
    names: set[str] = set()
    for row in rows[header + 1 :]:
        cells = _kp_cells(row)
        if re.fullmatch(_KP_DELIMITER, row) or column >= len(cells):
            continue
        if _kp_is_folder_name(cells[column]):
            names.add(cells[column])
    return frozenset(names)


def _kp_map_read_whole(parent: str, map_file: str) -> frozenset[str]:
    """The services of the map file `map_file` at `parent`, read with every refusal of the kit,
    a file with no `team-map` block or with two refused too (workspace._map_read_whole)."""
    blocks = _kp_marked_blocks(parent, map_file, "team-map")
    if len(blocks) != 1:
        why = f"the map file holds {len(blocks)} team-map blocks; it needs exactly one"
        raise KitProjectUnknown(map_file, why)
    return _kp_services(map_file, blocks[0])


def _kp_names_read_leniently(parent: str, map_file: str) -> frozenset[str]:
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        return frozenset()
    try:
        return _kp_names_listed(_kp_read(map_file, guarded, False))
    except KitProjectUnknown:
        return frozenset()


def _kp_has_repository(folder: str, services: frozenset[str]) -> bool:
    return any(os.path.lexists(os.path.join(folder, name, ".git")) for name in services)


def _kp_counts_at(parent: str, tracked: str, services: frozenset[str]) -> bool:
    """Whether a map at `tracked` listing `services` counts at `parent` (workspace._counts_at)."""
    if _kp_same(tracked, parent):
        return True
    return _kp_has_repository(parent, services) and not _kp_has_repository(
        tracked, services
    )


_KpJudged = tuple[tuple[str, frozenset[str]] | None, KitProjectUnknown | None]


def _kp_judged(parent: str, map_file: str) -> _KpJudged:
    """A map that reads and counts at `parent`, as its tracked location and services; or the
    refusal of a map of which nothing reads, as an entry that cannot be read; or neither. A map
    the kit refuses whose names, read leniently, count at `parent` raises its refusal
    (workspace._judged_map)."""
    tracked = os.path.dirname(os.path.dirname(map_file))
    try:
        services = _kp_map_read_whole(parent, map_file)
    except KitProjectUnknown as refusal:
        names = _kp_names_read_leniently(parent, map_file)
        if _kp_counts_at(parent, tracked, names):
            raise
        return (None, None) if names else (None, refusal)
    if not _kp_counts_at(parent, tracked, services):
        return None, None
    return (tracked, services), None


def _kp_folders_in(parent: str) -> list[str]:
    """The folders directly inside `parent` in name order, a dot-entry and a link never among them
    (workspace._folders_in)."""
    try:
        with os.scandir(parent) as entries:
            found = [
                entry.path
                for entry in entries
                if not entry.name.startswith(".")
                and entry.is_dir(follow_symlinks=False)
                and not _kp_is_link(entry.path)
            ]
    except OSError as error:
        why = f"the folder could not be listed ({type(error).__name__})"
        raise KitProjectUnknown(parent, why) from None
    return sorted(found, key=lambda path: os.path.normcase(os.path.basename(path)))


def _kp_map_file_of(parent: str, folder: str) -> str | None:
    """The map file of `folder` (`parent`, or a repository directly inside it), read whole, or None;
    could not measure for the entry, its `.ai/` or its map file, and for a map file that is no
    regular file or holds more than `_KP_MAP_BYTES` (workspace._map_file_of)."""
    kit = os.path.join(folder, ".ai")
    map_file = os.path.join(folder, *_KP_MAP_PARTS)
    if folder != parent and not _kp_seen(os.path.join(folder, ".git"), folder):
        return None
    if not _kp_seen(kit, folder) or not _kp_seen(map_file, kit):
        return None
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        raise KitProjectUnknown(map_file, _KP_NOT_OPENED)
    try:
        data = _kp_bytes(guarded, _KP_MAP_BYTES)
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(map_file, why) from None
    if data is None:
        why = f"the file is no regular file of at most {_KP_MAP_BYTES} bytes; not read"
        raise KitProjectUnknown(map_file, why)
    return map_file


def _kp_claude_holds_team_block(folder: str) -> bool:
    """Whether `folder`'s `CLAUDE.md` holds a `team-block` marker outside a code fence; a broken one
    counts (workspace._claude_holds_team_block)."""
    path = os.path.join(folder, "CLAUDE.md")
    try:
        guarded = _kp_guard(folder, path) if _kp_seen(path, path) else None
        if guarded is None or not _kp_is_file(guarded, path):
            return False
        lines = _kp_read(path, guarded, True)
    except KitProjectUnknown:
        return False
    try:
        return bool(_kp_blocks(path, lines, "team-block"))
    except KitProjectUnknown:
        return True


def _kp_listing(repository: str) -> str | None:
    """Rule 2: the tracked location of the one map at `repository`'s parent that counts there and
    lists its folder name (workspace.listing_team_project)."""
    parent = os.path.dirname(repository)
    if parent == repository:
        return None
    maps: list[str] = []
    unread: list[KitProjectUnknown] = []
    try:
        folders = [parent, *_kp_folders_in(parent)]
    except KitProjectUnknown as problem:
        unread.append(problem)
        folders = [parent]
    for folder in folders:
        try:
            found = _kp_map_file_of(parent, folder)
        except KitProjectUnknown as problem:
            unread.append(problem)
            continue
        if found is not None:
            maps.append(found)
    judged = [_kp_judged(parent, map_file) for map_file in maps]
    counting = [found for found, _ in judged if found is not None]
    unread += [problem for _, problem in judged if problem is not None]
    if unread and (
        counting
        or os.path.isdir(os.path.join(parent, ".ai"))
        or _kp_claude_holds_team_block(parent)
    ):
        raise unread[0]
    name = os.path.basename(repository)
    listing = [tracked for tracked, services in counting if name in services]
    if len(listing) > 1:
        files = " and ".join(
            os.path.join(tracked, *_KP_MAP_PARTS) for tracked in listing
        )
        why = f"{len(listing)} team maps list {name} as a service, {files}; no map is picked"
        raise KitProjectUnknown(os.path.join(listing[0], *_KP_MAP_PARTS), why)
    return listing[0] if listing else None


def _kp_main_worktree(top: str) -> str | None:
    """The main folder of the repository that `top` is a linked worktree of, read from its `.git`
    file and the `commondir` file that one leads to; None, never an error, for anything else
    (workspace.main_worktree)."""
    try:
        named = _kp_bytes(os.path.join(top, ".git"), _KP_POINTER_BYTES)
        if named is None or not named.startswith(_KP_POINTER):
            return None
        own = os.path.join(
            top, os.fsdecode(named.removeprefix(_KP_POINTER).rstrip(b"\r\n"))
        )
        shared = _kp_bytes(os.path.join(own, "commondir"), _KP_POINTER_BYTES)
        if shared is None:
            return None
        common = os.path.realpath(
            os.path.join(own, os.fsdecode(shared.rstrip(b"\r\n")))
        )
    except (OSError, ValueError):  # ValueError: bytes that are no path
        return None
    return os.path.dirname(common) if os.path.basename(common) == ".git" else None


def _kp_find_project_root(chain: list[str]) -> str | None:
    """The nearest folder of `chain` holding `.ai/`, else `.git` (checks.find_project_root)."""
    for entry in (".ai", ".git"):
        for folder in chain:
            if _kp_marks(folder, entry):
                return folder
    return None


def kit_project(folder: str) -> str | None:
    """The folder whose `.ai/` the lessons and usage of a session at `folder` belong in, resolved,
    with `T` the git top, the nearest folder from `folder` up holding `.git`: (1) the nearest folder
    from `folder` up to `T` holding a `.ai/` of its own (`_kp_own`); (2) the tracked location of
    the one team map at `T`'s parent that counts there and lists `T`'s folder name, or, when none
    does and `T` is a linked worktree whose main folder holds no `.ai/` of its own, the same of
    its main folder; (3) else the nearest
    folder from `folder` up holding `.ai/`, else `.git`. None when no folder up holds either. Raises
    KitProjectUnknown where the support CLI's could not measure."""
    chain = [os.path.realpath(folder)]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    top = next((up for up in chain if _kp_marks(up, ".git")), None)
    if top is None:
        return _kp_find_project_root(chain)
    own = next((up for up in chain[: chain.index(top) + 1] if _kp_own(up)), None)
    if own is not None:
        return own
    found = _kp_listing(top)
    if found is None:
        main = _kp_main_worktree(top)
        if main is not None and not _kp_own(main):
            found = _kp_listing(main)
    return found or _kp_find_project_root(chain)


def kit_folder(folder: str, launched: str | None) -> str:
    """The folder a hook reads its `.ai/` files in: `kit_project(folder)` when `folder` is
    `launched`, the folder `CLAUDE_PROJECT_DIR` names, where the session started. Otherwise
    `folder` as given: a payload's `cwd`, which is where the shell stands now, is read as before;
    and so is `folder` when its kit project is the same place, when no folder up holds `.ai/` or
    `.git`, or when it cannot be measured or fails: a hook never blocks or goes quiet for its own
    failure."""
    if not launched or folder != launched:
        return folder
    try:
        found = kit_project(folder)
    except Exception:
        return folder
    if found is None or found == os.path.realpath(folder):
        return folder
    return found


# --- kit project: end -----------------------------------------------------------------------------


def decide(
    raw: bytes, environ: Mapping[str, str], seen: dict[str, str] | None = None
) -> str:
    """The text to print on stdout for one payload: a deny reply, a warning, or nothing at all. `seen` is
    handed what `leave_a_line` needs, and nothing of it while the hook is switched off."""
    seen = {} if seen is None else seen
    try:
        payload: Any = json.loads(raw.decode("utf-8-sig", errors="replace"))
        tool = payload["tool_name"]
        command = payload["tool_input"]["command"]
    except Exception:  # fail open: a payload that cannot be read is an allow
        return ""
    if tool not in _TOOLS or not isinstance(command, str):
        return ""
    project = environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd")
    if not isinstance(project, str) or not project:
        return ""
    launched = environ.get("CLAUDE_PROJECT_DIR")
    # The folder whose switch file is read is also the one its forms' folders lie under.
    root = kit_folder(project, launched)
    seen.update(folder=root, session=str(payload.get("session_id") or ""))
    config, problems = load_config(root)
    if problems:
        seen["outcome"] = UNUSABLE
        return json.dumps({"systemMessage": _warning(problems)})
    if config is None or not config.enabled:
        return ""
    seen["outcome"] = LET_THROUGH
    zsh = os.path.basename(environ.get("SHELL") or "") == "zsh"
    stands = payload.get("cwd")
    folder = stands if isinstance(stands, str) else project
    found = judge(command, tool, config, root, zsh, folder)
    if found is None:
        return ""
    family = found[0]
    reason = _TEXTS[family] + (
        _forms_sentence(config, tool, root, project) if family == MOVE else ""
    )
    seen["outcome"] = f"refused ({family})"
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason
                + (f" Installed here: {found[1]}." if family == SKIP else ""),
            }
        }
    )


# --- own error: begin ---
# These lines stand in each hook script that can speak, and tests/test_hook_registration.py holds them
# equal: a hook script is one file that imports nothing of the kit.
def own_error(raw: bytes, error: Exception) -> str:
    """The reply when this script itself fails: the launcher's message for a missing script, so that a
    hook that judged nothing does not look like a clean pass. Once a session, kept by an empty folder in
    the temporary one; "" when the payload names no session or that folder cannot be made, for the
    message would then come with every call. It names the kind of the error only: its text can quote the
    call."""
    try:
        import hashlib  # not at the top: it takes 20 to 40 ms, and every call would pay that

        session = json.loads(raw.decode("utf-8-sig", errors="replace"))["session_id"]
        mark = hashlib.sha256((session + __file__).encode()).hexdigest()
        folder = os.environ.get("TMPDIR") or os.environ.get("TEMP") or "/tmp"
        os.mkdir(os.path.join("/", folder, f"lemmi-ai-kit-failed-hook-{mark}"))
    except Exception:
        return ""
    return json.dumps(
        {
            "systemMessage": "lemmi-ai-kit-core: this hook did nothing, because its script failed "
            f"({type(error).__name__}). Start a new session; if this message comes back, update or "
            f"reinstall the plugin. Failed: {__file__}"
        }
    )


# --- own error: end ---


# --- hook log: begin ---
# These lines stand in both guards, and tests/test_hook_log.py holds them equal: a hook script is one file that
# imports nothing of the kit.
LOG_PARTS = (".ai", "tmp", "hooks.log")
LOG_BYTES = 64 * 1024  # a longer file becomes hooks.log.1, in the place of an older one
LET_THROUGH, UNUSABLE = "let through", "switch file not usable"


def leave_a_line(seen: dict[str, str]) -> None:
    """One line in `.ai/tmp/hooks.log` of the project on what this call came to, `seen["outcome"]`, so that
    `hook-check` can say when the client last called this guard: the time, the guard, the outcome, the first
    characters of the session's id and the processor time of this process; no word of the call. That a call was
    let through is noted once a day for each session. The answer is out by then, so whatever fails here is passed
    over. No line where that folder is not there, where it or `.ai/` is a link, which can lead out of the project,
    and none where something else than a plain file stands in the log's place, a link too. Nor one in a folder
    without the `.gitignore` of set-up: git would list the log, and a commit could take it along."""
    try:
        outcome = seen.get("outcome")
        if not outcome:
            return
        launched = os.environ.get("CLAUDE_PROJECT_DIR")
        folder = seen.get("folder") or kit_folder(launched or os.getcwd(), launched)
        path = os.path.join(folder, *LOG_PARTS)
        place = os.path.dirname(path)
        if not os.path.isdir(place) or any(
            map(_kp_is_link, (place, os.path.dirname(place)))
        ):
            return
        if not os.path.isfile(os.path.join(place, ".gitignore")):
            return
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        guard = os.path.basename(__file__).removesuffix(".py")
        named = "".join(each for each in seen.get("session", "")[:8] if each.isalnum())
        said = f" {guard}: {outcome}, session {named or '-'}, "
        if os.path.lexists(path):
            found = os.lstat(path)
            if found.st_mode & 0o170000 != 0o100000:  # not stat.S_ISREG
                return
            if found.st_size > LOG_BYTES:
                os.replace(path, path + ".1")
            elif outcome in (LET_THROUGH, UNUSABLE):
                held = (_kp_bytes(path, None) or b"").decode("ascii", "replace")
                lines = held.splitlines()
                if any(line[:10] == now[:10] and said in line for line in lines):
                    return
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
        line = f"{now}{said}{round(time.process_time() * 1000)} ms\n"
        descriptor = os.open(path, flags, 0o666)
        try:
            os.write(descriptor, line.encode("ascii", "replace"))
        finally:
            os.close(descriptor)
    except Exception:
        return


# --- hook log: end ---


def main() -> None:
    raw = b""
    seen: dict[str, str] = {}
    try:
        raw = sys.stdin.buffer.read()
        out = decide(raw, os.environ, seen)
    except Exception as error:  # fail open: a bug here must never block unrelated work
        out = own_error(raw, error)
        seen["outcome"] = f"failed ({type(error).__name__})"
    if out:
        sys.stdout.write(out)  # ASCII only: json.dumps escapes everything else
        sys.stdout.flush()
    leave_a_line(seen)


if __name__ == "__main__":
    main()
