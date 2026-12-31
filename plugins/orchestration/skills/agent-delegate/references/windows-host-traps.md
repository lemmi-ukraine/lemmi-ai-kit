# Traps of a Windows computer's shells

What Git Bash and Windows PowerShell 5.1 do that a Mac or Linux user does not expect. Each entry opens
with the symptom and ends with the cure. Read it before shell work on Windows. The traps of one
project's computers stand in that project's `.ai/host-rules.md`.

Each form below was run on 2026-12-30, the failing one and the cure, on Windows 11 with Git 2.55 (bash
5.3), PowerShell 5.1 and Python 3.13. After an update of one of them, run a form again before you rely
on it.

## Git Bash

Before it starts a program built for Windows (git, python, docker, curl), this shell rewrites each
argument that resembles a POSIX path. The tools it brings along (`grep`, `sed`, `printf`) are spared.

- **A search finds nothing, or a program is given `.../Program Files/Git/app`:** an argument that opens
  with a slash, or has one after `=`, was turned into a path. `git grep -F -e "/orders"` found 0 of 2
  lines and exited 1, as an honest miss does. Hand git the pattern through a pipe
  (`printf '%s\n' "/orders" | git grep -F -f -`), or put `MSYS_NO_PATHCONV=1` before that one command,
  in a script file.
- **`fatal: cannot change to '/c/...'`:** `MSYS_NO_PATHCONV=1` holds for every argument, so `/c/...` stays
  as typed too. Never export it, and write a path with its drive letter and a colon.
- **`ambiguous argument 'origin\dev;.github\x.yml'`:** a branch with a slash, a colon and a path that opens
  with a dot was read as a list of two paths. Write `origin/dev:./.github/x.yml`, from the
  repository's top folder.
- **A program reads `.../Program Files/Git/api/v1` from a variable you set to `/api/v1`:** exported
  variables are turned too. Export `MSYS2_ENV_CONV_EXCL=<NAME>` beside it.
- **A bracket list with a character outside ASCII** (`[×✓]`, `[é]`) finds too little or too much: with
  `LANG` and `LC_ALL` unset it matches one byte of the character. `^ +[×✓] (adds|keeps)`, a test's pass
  or fail line, found 0 of 2, and `[é]` found a line that holds only `è`. Match the whole character, with
  `grep -F -e '×' -e '✓'` or `(×|✓)`. `LC_ALL=C.UTF-8` mends `grep` and not `git grep`.
- **`tar: Cannot open: Input/output error`** for an archive given with its drive letter: tar takes `C:` for
  another computer. Add `--force-local`.
- **`grep -c $'\r'` says 2 for two lines with no carriage return:** it counts every line. Let `tr` keep
  nothing else and count what is left: `tr -dc '\r' < "$file" | wc --bytes`.
- **A link shows the old text:** `ln -s` made a copy, and `test -L` says no. Edit the original, and never
  test a rule about links with it.
- **`Filename too long`, and a clone with files missing:** a path ends at 259 characters. Clone into a
  shorter folder, or with `git clone -c core.longpaths=true`.

## Python and bash from another program

- **`UnicodeEncodeError: 'charmap' codec`:** into a pipe Python writes the system's old code page. Start
  it with `-X utf8`.
- **`python -` never ends:** with nothing piped in it waits for a person, behind `< /dev/null` too,
  which Python takes for a terminal there. Write the script to a file.
- **`WSL ... execvpe(/bin/bash) failed`, or another Linux than you meant:** a Windows program that starts
  `bash` by its bare name finds the one of WSL in System32 first. Start Git's by its path, such as
  `.../Program Files/Git/bin/bash.exe`.

## Windows PowerShell 5.1

What it writes, reads and pipes:

- **`>` writes UTF-16, two bytes a letter;** `Set-Content` writes the old code page and a `?` for each
  letter that has none there; `Set-Content -Encoding utf8` puts a byte-order mark first. For plain UTF-8:
  `[IO.File]::WriteAllText($path, $text, (New-Object Text.UTF8Encoding $false))`, with a whole path.
- **`é` comes back as two letters:** `Get-Content` reads UTF-8 without a mark as the old code page. Add
  `-Encoding utf8`. A `.ps1` file is read the same way: keep its text ASCII, or save it with a mark.
- **A pipe or `>` changes a program's output:** the text is decoded, and written with other line ends. A
  blob of 8 bytes became 22, and its hash another. Let `cmd /c "a | b"` or `cmd /c "a > file"` join
  two programs, or use Git Bash.
- **`{"a": 1}` arrives as `{a: 1}`:** double quotes inside an argument are lost on the way to a program.
  Hand the text over in a file.
- **`"$ref:tests/x"` is `/x`:** a name and a colon are read as a drive. Write `"${ref}:tests/x"`.
- **`ConvertTo-Json` prints `System.Collections.Hashtable`** below the second level. Give `-Depth`.
- **`Get-Content` or `Test-Path` misses a path with brackets** (`[id]`): use `-LiteralPath`.

How a command ended:

- **An empty `ExitCode`:** after `Start-Process -PassThru` with `-NoNewWindow` or a redirect. Add `-Wait`, or
  read `$p.Handle` once right after the start.
- **`-File x.ps1` ends with 0 although a program in it failed:** end the script with
  `exit $LASTEXITCODE`.
- **`$?` is `False` after a program that ended with 0:** `2>&1` makes an error of each line on its error
  stream, and with `$ErrorActionPreference = 'Stop'` the first one ends the script. Read `$LASTEXITCODE`,
  and leave `2>&1` out.
- **`&&` is a parser error:** write `a; if ($LASTEXITCODE -eq 0) { b }`.
- **`curl -s` fails:** `curl` is another name for `Invoke-WebRequest`. Write `curl.exe`.
