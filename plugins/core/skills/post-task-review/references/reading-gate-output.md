# Reading a gate's output — how a correct check produced a wrong verdict

The rule: *a gate's verdict is its own whole log, never an exit code alone and never what a filter let
through.* This file is the next layer down — cases where the log **was** read, in full, and the
verdict was still wrong, because the instrument or its framing was faulty.

All are measured. Some cost real work: two nearly voided clean runs, one nearly licensed a deletion.

---

## 1. `git diff HEAD --stat` is not a stable fingerprint — its BARS rescale

A test run that you will report needs a snapshot of the changed files before it and one after it: when
the two differ, the verdict is void, because the run read files that somebody was changing. Taken with
`git diff HEAD --stat`, that snapshot misleads.

`--stat` renders a **proportional histogram scaled to the largest change in the set**. Growing one
unrelated file rescales the bar on every other row:

```
connection_manager.py | 219 ++++++++++      # before
connection_manager.py | 219 +++++++++       # after — same 219, narrower bar
```

**Measured**: appending learnings entries during a 6-minute integration run took
`.ai/learnings.md` from 440 → 505 insertions, which rescaled every bar. A naive `diff` of the two
snapshots reported those rows as changed, and the rule as written **voids a green 441-pass run**. The
numeric columns were identical for every `backend/` and `tests/` path; the entire +65 delta was one
file the suite never opens.

> **Use `git diff HEAD --numstat`** — raw counts, no bars — or scope the compare to the paths the
> suite actually reads. When snapshots do differ, diff the **numeric columns** before voiding
> anything. A bar-width difference is not a torn tree.

**The second instrument in the same incident also failed:** an mtime check using `st_ctime` as "run
start" printed a window of `21:15:19 -> 17:39:15` — start *after* end. On Windows `st_ctime` is
**creation** time. For "was this file touched during the window", anchor on the **mtime of a file
written by the launching command**, never `st_ctime`.

## 2. "Every reviewed file still matches the SHA" does not validate a suite verdict

The standard torn-tree check — *did any file in my diff change?* — is necessary and **not
sufficient**, because a test's inputs are not limited to the change under review.

**Measured.** A per-file `git diff --quiet <sha> -- <path>` showed **18 of 19** reviewed files
still byte-matched, so `ruff` and `basedpyright` stayed valid. But the pytest batch included an
env-parity test that reads two build manifests **from disk** via module-level `Path` constants — and
one of those manifests was the single file that differed, because another session had checked out a
different branch mid-run.

That parity test **passed** — against a different branch's manifest — and would have been quoted as a
green gate. **A passing gate on the wrong input is the silent failure in the worst direction.**

> Before quoting a suite result in a contended checkout, ask **what each test READS**, not only which
> files the change touched. For any test reading a repo file from disk, re-derive the result from the
> committed blob (`git show <sha>:<path>`) rather than trusting the on-disk run.

## 3. A gate can run against a state that PREDATES the artifact it judges

**Measured.** A whole-tree hand-off lint (263 files, ~3 min) was reported as
*"exit 1, 89 findings, of which zero name this file"* — and that claim was repeated inside a tracked
review report. The scan had **started before the handoff was written**. It never saw the file.

**The tell was unavailable by construction:** a file with no findings emits **no output line at
all**, so "my filename is absent" is equally consistent with *clean* and with *never scanned*, and no
grep over the output can separate them. Re-running against the file as it actually existed produced
**3 ERRORs, all mine**.

> Never report a long-running gate that started before your last edit to the thing it judges — note
> the start time relative to the write, or re-run. **For any gate whose clean result is SILENT,
> prove reach with the DELTA across runs** (89 → 86, exactly the three findings fixed, contract count
> unchanged at 171/263), never with the absence of your own filename.

Sibling of the stale-Docker-image trap, with the difference that matters: there, grepping the log for
a test the change ADDED works, because a present test emits a line. Here the clean case is silent, so
the equivalent grep fails in both directions.

A gate's saved result is the same trap held in a file: a claim about the tree at its capture, and
nothing in it says the tree has moved on since. Capture each gate for the record once, after the
last write to what it measures (cheap checks may still run mid-stream). Before a report quotes or
republishes the number, `find <measured paths> -type f -newer <result file>` must print nothing; a
git operation that rewrites a file makes the result read stale, which costs only a re-run. For
committed work, write `git rev-parse 'HEAD^{tree}'` beside the result and compare it with the tree
now. On a mismatch re-run the gate, never re-read the saved result: it only confirms the old tree.
For the checks of your own task a script compares the files for you: [recording-checks.md](recording-checks.md).

A stopped run can hold a verdict too. Before you call one unfinished, read the `F` and `E` marks in
its progress lines and name those tests: a run stopped at 69% had shown three failures at 21%, and
three reviews followed before anyone read them.

**A check in a second clone can judge the wrong commit.** Measured: the commits to check sat on the
working clone's detached HEAD, so `git fetch <remote>` in the checking clone brought nothing (it
fetches branches), and `git switch --detach <commit>` failed unseen, its output lost to `/dev/null`.
Two later scripts built, linted and tested the previous head and exited 0. Only the log showed it: 143
tests where 151 were due, a format step with no file, and the script's line saying the commit
to check "is an ancestor: NO".

> A check in another clone stops unless `git rev-parse HEAD` prints the commit it was asked for.
> Fetch a detached tip by name first (`git fetch <remote> HEAD`), and compare the run's test count
> and context lines with what that commit should give before you quote the exit code.

## 4. An `||`-chained redirect can skip its fallback and produce a false data-loss alarm

```bash
git diff > /tmp/x.patch 2>/dev/null || git diff > <fallback>/y.patch   # WRONG
```

**Measured**, verifying that ~1600 lines of another session's restored work were intact. The first
redirect trivially succeeded (writing to `/tmp`, which the project's conventions already avoid), so
the `||` fallback never ran — and the subsequent `diff` compared against a **stale**
`y.patch` from an earlier step, reporting **"DIFFERS"** on a real data-loss check. Caught only by
manually re-running a single unambiguous redirect.

> Never use an `||`-chained redirect inside a data-integrity or restoration check. One branch
> succeeding *for the wrong reason* silently invalidates the comparison. Use one plain redirect per
> check and diff against a known-good baseline directly.

## 5. Comparing a git blob to a working-tree file is a LINE-ENDING test, not a content test

`git show <ref>:<path>` returns the blob **as stored**. What is stored follows `.gitattributes` or
`core.autocrlf` and can differ per file (`git ls-files --eol` prints each file's index and
working-tree endings). The working-tree copy is in the checkout form, and so is a `git archive`
export, so an export is a disk side like the working tree. A `sha256sum` of blob and disk copy
therefore differs for the files whose line endings were converted, whatever their content, and not
for the rest.

**Measured**: verifying 22 archived files were byte-identical to what git held reported
**0 identical / 22 problems**. The archive was perfect. The same false alarm fired **three times in
one session** — on an archive, on a PR body repair, and on a `git show`-based doc comparison.

The verdict reads as catastrophic — *every* file wrong — which is exactly the shape that prompts a
panicked re-do of correct work.

> **Compare blob ids, two hashes per file**, each against `git rev-parse <tree-ish>:<path>`:
> `git hash-object --path=<path> <file>` (the input filter the repository applies to that path) and
> `git hash-object --no-filters <file>` (the raw bytes). The file equals the blob when either id
> matches. A blob stored with LF matches the first; one stored with CRLF can match only the second,
> because `hash-object` converts line endings that git leaves alone in a file already stored with
> CRLF (`git ls-files --eol` shows which). Print the denominator.
>
> To compare text instead, normalise (`tr -d '\r'`) whenever one side comes from git and the other
> from disk, and **treat an all-files-differ result as an instrument fault until proven otherwise.**
> The strongest content proof needs no hashing at all: `git apply --check --reverse <patch>` against
> the tree (passed for 23 uncommitted files across five rebases).

---

## 6. A zero with no denominator cannot be distinguished from a gate that never ran

This is the cheapest fix in this file and the most frequently needed. **Always print the
denominator beside the zero.**

```text
0 findings                      <- unreadable: clean? or nothing scanned?
0 findings across 344 files     <- a verdict
```

Measured instances, all of which read as a clean pass:

- A gate output file of **zero bytes** scored `PASS`, on the evidence `EXITCODE=0, FILEBYTES=0` —
  inside a *verification* agent whose own prompt required it to read the file it had redirected.
- A **marker-gated** linter returned `[]` for a file it never opened, because the file lacked the
  opt-in marker. The silence read exactly like a pass. Several sessions reported "lint-clean" for
  files the linter had not reached.
- A directory lint that scans **alphabetically** and exceeds its timeout reported clean for every
  file after the cutoff.
- A redirected command that died with `Argument list too long` was read as "zero hits" — and
  published.

The remedy generalises past linting: any instrument reporting an absence should report the size of
the set it searched. A zero over an unstated population is not a finding, it is an **unread**
result. Six corollaries:

- **A probe cannot see a *missing* input.** Pair every manifest or inventory check with a
  set-difference against the live tree — otherwise the check silently passes on the files nobody
  listed.
- **A failure counter cannot see a case that never ran.** Give a hand-written test script a declared
  number of cases and fail when the verdicts printed differ from it: a stray quote swallowed two
  cases, and the run still ended `failed cases: 0`. When you copy a test script, compare its case
  ids with the verdict lines before you trust its summary.
- **Exclude yourself from your own measurement, and say so.** An instrument whose output lands
  inside the corpus it measures will find itself. One recorded sweep recursed into its own growing
  output file, reached **34 GB**, and exhausted the disk. A record that says a word stands nowhere
  ends that absence itself: the same search printed 0 files before it was written and 1 after, so
  leave the record out of the search.
- **A GitHub API reply that lacks the expected key is cannot-measure, never an empty list.** A
  rate-limited reply read as "0 runs" because a one-liner defaulted the missing list to empty:
  print the reply's status and message, check one known-present object first, and use an
  authenticated call for anything a decision rests on.
- **Say the count you expect before the run, and where it comes from.** Read first, any number looks
  right: the 143 tests of section 3 were a fault only beside the 151 that were due.
- **A count that ends the work is taken a second way:** by another tool, or from the other side, such as
  the files on the disk against the rows of the list. The same command run twice repeats its own fault.

---

## 7. Concrete command traps — each one ran and answered a different question

Measured instances. Every row below produced a confident wrong answer, most of them one that drove a decision,
the rest when the command was tried on purpose for this table. What the shells of
a Windows computer do besides stands in `references/windows-host-traps.md` of the `agent-delegate`
skill (Orchestration pack).

| Command shape | What you think it does | What it does |
|---|---|---|
| `grep -E 'a\|b'` | alternation | `\|` inside `-E` is a **literal pipe**; `-E` wants a bare `\|`. Four "0 files untracked" results in one sweep were silent zeros |
| `git grep 'def name\b'`, plain or with `-E` | word-boundary match | whether `\b` is read depends on the build: a plain one once reported **29 real tests ABSENT**, and Apple Git 2.54 finds 0 files with `-E` where the plain form finds 44. Use `-P`, or `-w -F 'def name'`, and fire it at a name you know is there first |
| `git grep <pat> HEAD` | searches your fix | searches the **commit**, so your just-applied worktree fix reads as still-broken |
| `git grep <pat>` (no rev) | searches the committed tree | searches the **worktree**, so a "has it landed?" gate passes on a peer's uncommitted edit |
| `git grep -n "<symbol>"` or `git diff --name-only --no-renames HEAD` as the sweep of a task's files | every reader, every changed file | **tracked** files only: a file the task created and has not added is invisible to both, so the sweep is silent about the files you wrote. `git grep -n --untracked` adds them and still skips ignored files; `git ls-files --others --exclude-standard` lists them. Git refuses `--untracked` with a revision, so a ref-based "did it land?" grep stays as it is. Every sweep for readers of a symbol, a claim or an old name counts untracked files (the Untracked-dependency check reads the tracked tree on purpose). Say which form ran next to the count |
| `git status -- <service>/<file>` or `git diff --name-only HEAD` at the root of a workspace that holds other repositories | nothing printed: the file is clean | git exits 0 and never names a changed file of a repository inside the folder (ignored or not), of a submodule (`git diff --name-only HEAD` prints the submodule's folder, never the file) or of a worktree in an ignored folder: `Safe to close: yes` stood over an uncommitted file. Find the nearest folder above the file that holds a `.git`, run `git -C <that folder>` there, and still ask the outer git for its own files. A script that does this refuses by name what it cannot measure (a pattern or a link that can reach another repository) and is tested with a dirty service, a pattern beside a deleted file, a link, `.` and a clean service that nothing ignores: two rounds of fixes that measured every form each brought a new false yes |
| `grep -r -- "$p" DIR --include='*.md'` | restricts to the glob | the `--include` after the path is ignored; it searches **everything**. The giveaway is on **stderr** |
| `grep -v -F -f <old hits> <new hits>` | the hits that are new | `-F -f` matches each old line as a **substring**, so it also drops every new line that contains an old one: a rewrapped sentence vanished and the count was one short. Compare whole lines: add `-x`, or run `comm -13` on the two files sorted |
| a plain `grep` for a word that a fix removed | whether the word is gone | it also finds longer words that stay (twice in one task, each cleared only by reading `grep -o`), and a count you put down to such a longer word can hide that the removed one is still there. Search with `grep -w`, first in the version that still held the word (the old count must come back), and print the substring count beside the word count |
| `git diff --stat` (one number) | insertions | that number is **added + removed**. Use `--numstat` for any count you write down |
| `git diff \| grep -c '^@@'` | the number of edits | the number of **hunks**: two edits a few lines apart share one under the default three lines of context. Count changed lines with `--numstat`, or diff with `-U0` and count hunks, and name which |
| `grep -c '^[-+][^-+]'` over a diff | the changed lines, file headers left out | it also drops every changed line whose own text starts with `-` or `+`: a removed Markdown bullet `- x` prints as `-- x` and an added one as `+- x`, and both count 0. Test the first character against `+` and `-` as a tuple (a substring test counts the empty string after the last newline: `"" in "+-"` is True in Python), drop the two file-header lines by position, before the first `@@`, not by pattern (a removed `-- x` prints as `--- x`), and prove the filter on a known removed bullet |
| a pattern for a line's start (`^[\|] [0-9]`) over `git diff` output, or a check that reads a hunk header's line number | the changed lines that start so; the place of the insertion | every content line of a diff opens with `+`, `-` or a space, so the pattern never matches: it printed 0 on a diff that changed a table row, where `^[-+][\|] [0-9]` printed 2. A hunk header under the default three lines of context starts three lines above the insertion, so such a check passes `-U0`. Fire both at a planted change before you trust a zero |
| the added and removed counts of two diff tools | one pair of numbers | each tool aligns lines its own way, so the counts can differ while the net (added minus removed) is the same: the lines `a b a` changed to `b c a` count +1 -1 in git and +2 -2 in Python's difflib. Re-check with the same tool or by the net; writing the command beside the count is the rule in [figures-in-a-record.md](figures-in-a-record.md) |
| `git diff --stat` (paths) | full paths | long paths are **abbreviated** with `...`, so grepping its output for a directory reports "only READMEs changed" for exactly the deep files you were looking for |
| `git branch --format='%(refname:short)'` before and after the work, to show that no branch was added | the branches | in a clone on a detached HEAD it also lists `(HEAD detached at <id>)`, so the two lists can differ with no branch added. `git for-each-ref --format='%(refname:short)' refs/heads` lists branches only |
| `git log -- <path> --invert-grep --grep=X` | excludes X | flags after `--` are **pathspecs**, so it counts instead of excluding |
| `git log --since=@<T> --stat <branch>`, or `git log -1 --before=@<T> <branch>` (`<T>` in epoch seconds) | what the branch gained since T; the commit it held at T | the first prints no files for a merge and drops side commits older than T: it listed 0 files where the diff of the two tips listed 113. The second walks every ancestor by date, and named a side branch's commit that was not on the branch then. Take the commit at T with `git log -1 --first-parent --before=@<T> <branch>`, and what the branch gained with `git diff --stat=200 <that commit> <later commit>` (without a width `--stat` shortens long paths). Test both with a side branch committed before T and merged after it. Commit dates are not landing dates: after a fast-forward or a rebase the form names a commit the branch did not hold at T, so read the branch's reflog (`git reflog show <branch>`) or the host's merge record |
| `gh pr list --json number --jq length` | the number of open pull requests | it stops at **30** and says nothing: it read 30 while 41 were open. Pass a bound above any likely count (`--limit 1000`) wherever you count or list them, and print the lowest and highest number beside the count |
| `git rev-parse --verify "<short>^{commit}"` as the check before `git tag --contains <short>` or `git branch --contains <short>` | the second command reads the same commit | `^{commit}` picks the commit among the objects that share a short id, and the second command refuses the bare id: it exits 129 with nothing on stdout, which reads as "no tag holds it". Give every git command that takes a cited commit `<id>^{commit}`, or the full id the first one printed, and read each command's own exit code. Test such a path with a built collision: hash blob bodies until the first 4 digits match, then write that one with `git hash-object -w --stdin` |
| `$?` or `PIPESTATUS` read late | the command's status | it is the status of what ran last: the last command of a pipe, a second `$(...)` on the same line, an `if` that ran no branch (0), and in zsh `PIPESTATUS` is empty (the array there is `pipestatus`). Write `cmd > out.txt 2>&1; rc=$?; echo "exit $rc"` in one call: without the `echo` the call itself ends with 0 and prints nothing. In a loop keep each `rc` and count the runs that gave no verdict, because a comparison of two files that did not open can print "same" |
| `grep -c '^FAILED' run.log`, or a search for the closing line, in a log written with colours | the failed tests | colour codes stand at the line's start and between its words, so both searches printed 0 beside exit 1 and one failed test. Switch the runner's colours off for a log (`pytest --color=no`) |
| a report option (`node --test --test-reporter=junit --test-reporter-destination=out.xml`) | the report comes on top of the usual output | it takes its place: with a failed test the screen stayed empty, and behind `\| tail -3` the exit code was 0. Name the usual reporter beside it (`--test-reporter=spec --test-reporter-destination=stdout`), and read a command's help before the first use of an option |
| `command not found` (exit 127) | the tool is not installed | it is not on this shell's path: `pytest` was not found where `python -m pytest --version` of the project's environment answered. Look behind the project's runner and in the install folder first |
| a second start of a service that runs already | the new code answers | both may run: on Windows a second Python web server took the same port without an error, and the first one answered three requests of three with the old page. Read which processes listen on the port and since when, or ask for something that only the new code can answer |
| an edit tool, a phrase at a line's end replaced by nothing | the phrase goes | the line break went with it, the next line was joined on, and the tool reported success. Replace the phrase together with the words before it, by those words |
| a comment line inside a command that goes on by backslashes | the line is skipped and the command goes on | it ends the command there: `show --one \`, a line `# --two is off`, then `--three` ran `show --one` alone, and `--three` was looked up as a command of its own (exit 127). Put the comment above the whole command |
| `subprocess.run(cmd, capture_output=True, text=True)` in Python, with no encoding named | the other program's text | it is decoded with the computer's own encoding, cp1252 on many Windows machines: one long dash came back as three other characters, and a comparison of two versions showed 176 lost lines where 14 had changed. Take the output as bytes and decode it as UTF-8, or as what that program writes |
| `cmd > out.log` (long run) | you will see the error | Python buffers stdout, so a hang and a crash look **identical** from outside. Use unbuffered output or check the process |
| `python -I` on Windows, printing a non-ASCII hit | the environment variable that sets Python's I/O encoding still applies | it is ignored, so a scanner printing a non-ASCII hit on the cp1252 console crashed, and the crash's exit 1 read exactly like the scanner's "blocked" verdict. Reconfigure stdout to UTF-8 inside the script, and fire the control before trusting the exit code |
| `ls <path> 2>&1 \| grep <pat>` in a DoD | proves presence | the *error text* contains the path, so absence reports as success |
| `grep -n <word> <file> && <next step>`, or the same in a script with `set -e`, where no hit is the good answer | the next step runs once the word is gone | grep exits 1 on no hit, so the next step never ran. `grep -rn <word> <paths> 2>/dev/null \|\| echo clean` errs the other way: it said clean for two paths that do not exist. Give the search a command of its own, keep its error output, and read the code: 1 is no hit, 2 is a search that failed. A script with `set -e` ends at that command, so put it inside an `if` there: `if grep -n <word> <file>; then echo "still there"; else echo "code $?"; fi` |
| `<generator> \| tee api.json`, or `<generator> > api.json`, over a file that is there | a failed run leaves the old file | the shell empties the file before the generator has done anything: it could not reach its server, and the pipe exited 0 over 0 bytes. Write to a new file and move it into place only when the generator itself exits 0 and the new file is not empty |
| `curl -sf <url>` as the test that a service is up | it fails only when nothing answers | it also fails on every status from 400 on: a running server that answered 404 gave exit 22 and no output. `curl -s -o <file> -w '%{http_code}' <url>` prints the status: any status means that something answers there; 502, 503 and 504 can come from a gateway whose service is down. `000` means no HTTP answer, and curl's exit code says why (7: nobody listens) |
| `check \| tail -5; echo "All checks pass"` | the last line is the check's verdict | it is typed, and stands there whatever the check says: it followed `2 checks failed`, with exit 0. Print the check's own code instead (`cmd > log 2>&1; rc=$?; echo "exit $rc"`) |
| `wc -w` over a text in another alphabet | its words | without a UTF-8 locale it counted 2 of 7 words, only those in Latin letters. A Python script file that reads the text as UTF-8 and prints `len(text.split())` counted 7 |
| `str.index("## Heading")` | finds the heading | matches the **prose that mentions** the heading first — silently duplicated a 166 KB document |
| a `\b` written into generated file **content** | a regex boundary | arrives at the next reader as the **BACKSPACE escape** (`0x08`), putting invisible bytes into a committed file |
| a syntax-only check of SQL that another person will run (a parser, an EXPLAIN that plans but never executes, a dry run) | the query is validated | it is syntax-clean, not validated: the engine decides what a pattern means. In a PostgreSQL regular expression `\b` is a backspace and `\y` is the word boundary, so a query written with `\b` parses, runs and matches nothing. SQL handed to someone else is validated only by executing it, as written and then widened, on a throwaway database of the target's major version, built by the project's own migrations up to the revision production stands on (a later one gives it a column that production lacks), with known-positive and known-negative rows |
| an italic-span regex over markdown | italics | swallows every **bold** span too, so a citation audit can report a whole document as uncited |
| `awk -F'\|'`, or a `grep` for lines that open with an id, over a Markdown table | the fields and the rows of that table | an escaped pipe in a cell moves every later field by one: a printed command that read the fourth field told a writer to delete a valid row. Drop the escapes first (`gsub(/\\[\|]/, "")`) and fire the command at a row that holds one. It also takes the rows of every other table of the file that open with an id: 98 ids for 90 catalogue rows, 8 of them from a merge-record table. Set a flag at the table's own header row, clear it at the first line that is no table row, and plant a second table whose rows open with an id. Where the project's checker prints the count, take it from there: a `grep` gave 17 suggestions where the checker's line gave 8 |
| a single-quoted heredoc holding `\\` | literal backslashes | the Bash tool still mangles them, so a Python script silently stops matching. Write the script to a **file** |
| `grep -c $'\r'` in Git Bash | the carriage returns in a file | it reported 714, 491 and 597 carriage returns in three ledgers where Python counted 0 in each, and the files were LF throughout (`git ls-files --eol` read w/lf): a number from one instrument nearly sent a correct file through a line-ending rewrite. `grep -c '\r$'` errs the other way: it printed 0 for a file with 3. Count bytes with Python, and write such text with the file-writing tool, because shell-quoted text, a `python -c` string for one, loses its escapes silently |
| `grep` on a wide table row | the whole line | the harness may print `[Omitted long matching line]`; read the span with one file read rather than one read per line |
| the tests of a compiled project, after a source file was put back or swapped for an older one that kept its time (`cp -p`, a restored backup) | they judge the file that lies there | a build that goes by file times skips a file older than its last output, so the program from before ran: in a small .NET project 3 of 3 checks passed on it, and 2 of 3 failed once the file's time was renewed. Renew the time (`touch`) or force the build (`dotnet build --no-incremental`), then ask for an outcome that only the swapped code gives |

The general rule underneath all of them: **run the command against a case whose answer you already
know before you trust it on a case whose answer you don't.** Every row here would have been caught
by a single known-positive/known-negative pair.

---

## 8. A red gate says nothing about your change until you know what the base shows

**Measured.** A suite read `5 failed, 298 passed` on two layers of a change. Run by
themselves on the unmodified base, those five failed too, for one reason: each launches the app as a
subprocess, which on that host did not answer its health check
inside 90 seconds. The base also failed the same 7
script tests as every layer, printed the same 5 type warnings, and its documentation gates held
findings of their own. So "the suite is green" and "the gate is clean" could not be met literally.

> Before you write either, run the named failing tests, or the gate, on the unmodified base (for a
> layer of a stack, its own tip before the change). Run them alone: the five took 8 minutes, the
> whole suite about 14, so do not rerun a suite to learn this. Note each failure's id. To compare
> two tips, match those ids, or the finding texts once you strip line numbers, ages and commit ids;
> report `pre-existing: N, new: M`. The criterion a change can meet is: no finding that its base did not
> show.

---

## 9. A result can be none

- **"0 warnings" from a compiled project may mean that nothing was compiled.** The same `dotnet build` run twice
  over one unused variable said 1 warning, then 0, both with exit 0. Take a count of warnings from a full build
  (`--no-incremental` gave the 1 again), and for "no new warnings" from one of the base as well.
- **"No new warnings" compares two lists, not two totals:** one warning gone hides one that came. Match them by
  file, code and message, and compare how often each stands there: one file can hold the same warning twice. Leave the
  line number out, because an edit above moves it. The comparison counts only
  when your script read every warning line of both logs, its number for each log is the tool's own total, and it
  reported a warning that you planted.

---

## The shape they share

In every case the command ran, exited as designed, and printed a true statement — about something
other than the question being asked. So the guard is not "read the log"; it is **state which question
the command answers, next to the number it produces**, and check that it is the question you have.

Case 6 is the same shape seen from the other side: when the number is a **zero**, the question it
answers is "how many did you find *in what*?" — and a zero that omits the second half has not
answered it.
