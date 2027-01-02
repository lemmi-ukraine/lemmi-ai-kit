# Fixture design — the half `probe_checker.py` cannot do for you

`probe_checker.py` answers one question: *given these two fixtures, can the checker see?* It cannot
tell you whether the fixtures model anything real. Every failure below produced a **green probe** on
a **wrong instrument**, and each was measured on a real instrument (sections 12 to 15 once each, in
a project that uses the kit).

Read this at the moment you write a checker, not at the gate that has already been driven by its
output.

---

Take the sections that match your situation, more than one if more than one fits:

| When | Read |
|---|---|
| you write a checker's positive and negative fixtures, a redactor's or secret detector's above all | [§1](#1-a-negative-fixture-must-resemble-the-target-and-still-pass) |
| your checker has a pure part and a part that reads an external system, or you type its fixture data by hand | [§2](#2-the-probe-certifies-the-half-you-pointed-it-at--usually-the-wrong-half) |
| you pin a fixture to a file a fix will change, write a word list and its fixture together, or check a written file against its writer | [§3](#3-two-ways-a-fixture-silently-comes-to-agree-with-its-author) |
| a file lints clean and the checker opens only files that carry a marker, your checker has a file list, an exemption or things it cannot judge, gives one verdict over several things, or a failed run exits 0 | [§4](#4-a-marker-gated-checker-returns-a-silent-zero-for-the-files-it-never-opened) |
| your tool matches source text, reads a list another tool wrote or prints line numbers (line endings, odd white space, paths) | [§5](#5-a-tool-that-matches-source-text-must-normalise-line-endings-first) |
| you search for a thing a person named | [§6](#6-a-compound-pattern-encodes-two-guesses-at-once-and-fails-silently-while-returning-results) |
| your check takes two or more roots and `probe_checker.py` must probe it | [§7](#7-fixtures-must-be-files-so-a-multi-root-check-can-only-probe-one-root) |
| `probe_checker.py` reports over-matching, or your checker prints a count or a summary line | [§8](#8-the-probes-counting-unit-is-output-lines-and-a-mismatch-accuses-the-innocent-party) |
| a test sets inputs by hand, counts sum suspiciously exactly, or a hand run and the probe disagree | [§9](#9-a-fixture-must-model-the-real-confounder-not-a-stub-of-it) |
| your guard runs `grep` or `git` and reads its exit code or count, or the shell may rewrite an argument | [§10](#10-a-shell-tool-that-cannot-parse-its-pattern-exits-2-and-rc--0-reads-as-no-match) |
| a script replaces text in a file (CRLF, a second run, hand-wrapped prose, a table row), or copies a source back before a build | [§11](#11-a-scripted-replacement-spliced-into-a-crlf-file-silently-makes-it-mixed-ending) |
| on Windows, `git apply` outside a repository, a Python script or an agent's edit tool writes files | [§11a](#11a-two-windows-writers-turn-an-lf-file-into-crlf-without-a-sign) |
| your checker scans one span of a file (a block, a section, a command's lines) | [§12](#12-a-probe-certifies-the-matcher-never-the-region) |
| your pattern can hit text that only mentions the thing (a documented absence, a comment) | [§13](#13-a-checker-keyed-on-text-cannot-tell-a-mention-from-a-use) |
| you compare names between two sets and are about to act on the first count | [§14](#14-a-probe-tests-detection-not-normalisation) |
| you sweep prose for a stale phrase, or check that numbers are carried over | [§15](#15-two-sweeps-that-cannot-see-what-they-certify-the-wrap-and-the-number) |
| you change a guard, a gate, a refusal or code that imitates another program, and must prove its verdicts and its tests | [§16](#16-a-replay-tests-a-guards-verdicts-a-mutant-tests-its-tests) |
| a guard relies on a scope, order, count or uniqueness rule, compares lists or records, or writes a baseline | [§17](#17-every-behaviour-a-guard-relies-on-needs-a-plant-that-only-that-behaviour-catches) |
| your scan walks files or links, parses by hand, matches by pattern or compares signatures, and reads clean | [§18](#18-more-shapes-that-read-clean-while-blind-each-needing-a-plant-of-its-own) |
| you rebase onto a moved fixture or layout, or fix commits below the tip | [§19](#19-a-rebase-and-fixes-found-after-the-commits-are-built) |

---

## 1. A negative fixture must RESEMBLE the target and still pass

"Something unrelated" proves nothing. The negative's whole job is to sit one step away from the
positive, so that a pattern which over-reaches gets caught.
After any edit to a clean fixture, a rename included, run the bare pattern over it: where a filter is
what keeps the fixture clean, the pattern must still match, or the test stays green with the filter
removed.

**Measured.** `session-retrospective`'s extractor aborted with exit 3:

```
possible secret leak: matched /sk-[A-Za-z0-9_\-]{16,}/ -> sk-content-reduction-spec
```

That is the tail of a real branch name ending in `...-spec`, matched at
`...subta|sk-content-reduction-spec` because the pattern had **no left word boundary**. It was the
only `sk-` match in a 191-session corpus — a 100% false-positive rate.

The same pattern sat in two places and failed in **opposite directions at once**:

| Where | Mode | Damage |
|---|---|---|
| `LEAK_PATTERNS` | fail-closed | halted the pipeline, exit 3 |
| `REDACTIONS` | **fail-silent** | rewrote **119** real `.specs/` paths to `subta[REDACTED_KEY]` |

The redaction half is the dangerous one: no error, no signal, and an analyst reading those
transcripts sees mangled paths it cannot cite. A sibling pattern `\b[A-Fa-f0-9]{32,}\b` did the same
to **170** git SHAs and sha256 digests — this repo's primary citation anchors.

The existing tests could not catch it because their clean fixture was the literal string
`"all findings redacted"` — a trivial non-match exercising no boundary. **There was a positive
control and no resembling negative one.**

**The repair of a checker is a fact about the language or the tool,** never a name out of the case that
was reported. That case and a close twin of it become fixtures, and the old and the new output are
compared on a project that did not report it.

Whatever real text holds (links, code spans, tables) belongs in a text checker's clean fixture. A check
for drive-letter paths, `[A-Za-z]:[\\/]`, passed a probe whose clean fixtures held no link, then refused
the first real text that cited a URL, because the pattern also matches inside `https://` (seen once, in
a project that uses the kit). Once a letter before it and a second slash after it are ruled out,
`(?<![A-Za-z])[A-Za-z]:(?:\\|/)(?!/)`, the link passes and a drive path with either slash is still
found. Run a new checker once on real input before its answer counts (section 16, the bullet on a new
refusal), and keep what it got wrong as a fixture.

**A positive must resemble the target too:** plant the defect on a line shaped like its real lines,
ids included; a filter that drops typical lines only lowers counts, so no negative catches it. A
`grep -v` tail over task-id prefixes such as `BUG-` or `TECH-` hides nearly every line of a log
whose lines all carry one, and only a positive written like those lines loses its match and shows
it.

**Plant one positive for each form the input really takes, not only the ordinary one.** For a
credential check these are a bold label, a table row, `-u user:pass`, a URL that carries a password,
a value glued to its flag, a `netrc` line, a percent-escaped value, and a token of letters or of
digits only, with `max_tokens: 4096` as the case that must pass: a check that caught every
`KEY=value` missed the first four, and a missed form prints the secret. Redact to the value's end,
not to the pattern's. In a redaction's test, search the output for any three-character piece of the
planted value: 17 of 20 once stayed while all whole-value tests passed. Fire every shape of the
program's longest list of token forms at each place that prints text somebody else wrote, and when a
filter is given a new word shape, fire its known positives again with the new leading form in front.
Shapes times places is a grid: write both lists down once, have a program build one small case for each
pair, and name each wrong cell. A pair that makes no sense stands there too, with the reason.

**When a whole class gets past a checker, read its clean examples before its failing ones.** A clean
example records what somebody once decided should be silent, so it can hold the miss itself: a planted
rule printed `3 of 3 examples right`, and one of the three was the very sentence it should have found.

## 2. The probe certifies the half you pointed it at — usually the wrong half

The split that makes code probeable is the same split that decides what gets probed. The **pure**
half is easy to fixture, so it gets the fixture; the **network-adjacent** half carrying the external
system's actual semantics gets none.

**Measured.** A PR-state gate script was split into `evaluate()` (verdict logic) and
`fetch()` (three GitHub REST calls plus a digest step). `evaluate()` probed
`positive=3 negative=0 verdict=CAN-SEE`. The digest inside `fetch()` was never reached by any
fixture — and it was wrong: it applied `in_reply_to_id` inline-reply detection uniformly to all three
endpoints, but only `pulls/{n}/comments` carries that field. Every review summary body and every
PR-level comment came back `answered=False`, **including a bare APPROVE with an empty body**. A live
run over the r2 stack would have been a wall of false UNANSWERED findings on 2 of 3 surfaces.

The probe's PASS was true and irrelevant.

**So:** ask *which function would be wrong if I misunderstood the external system*, and put the seam
**there** — e.g. a pure `digest_surface(name, raw_items)` fed **RAW recorded payloads**, never
records you hand-digested. A fixture whose field values you typed yourself can only confirm what you
already believed. **State in the probe stamp which functions the fixtures actually reach.** Save a
captured run with neutral names and paths of the same shape in place of the machine's and the person's (a
drive path stays one, a blank stays a blank): the checker has to say the same of both.

## 3. Two ways a fixture silently comes to agree with its author

Both happened to the same checker within one hour.

**DECAY — the fixture stops modelling anything, and SUCCESS is the trigger.** The positive fixture
for a "cited-as-durable but untracked" check cited `tasks/TECH-r2-layer5-review.md`, chosen precisely
*because* it was untracked. The commit that **fixed** the defect tracked that report, so the probe
went `CAN-SEE` → `UNUSABLE` **inside the commit that fixed the thing it detects**.

> **Pin a positive fixture to something the fix cannot change.** Here: a permanently gitignored path,
> which reports UNTRACKED where the directory exists and DOES NOT EXIST in a fresh clone — a finding
> either way. And **re-run every probe after the commit that fixes what it detects.**

**SHARED PROVENANCE — it never tested anything.** The checker's durability-phrase list
(`Durable report`, `Full analysis`, …) was written from the same head as the fixture, so they matched
by construction. Grepping the corpus for citation-shaped lines the pattern could **not** see returned
`Topology:` (×4), `Gate record:` (×2), `Source analysis:` (×2) and the whole decision/side/own-record
family. Adding the measured phrases took the live finding count **16 → 51**, with zero false
positives across all 21 distinct cited paths.

> **Derive any word or phrase list by grepping the corpus for what the pattern MISSES — invert the
> match — before trusting a clean reading. Never write the list and the fixture in one pass.**

**A check can share its program's omissions in the same way.** A check of a written file states what
that file's reader needs, never "equal to what the writer composes": a status read `ready` while no
session loaded the rules, because both left out the same line. Prove the file once with the program
that reads it. Key a second check on what the first cannot tell apart: a merge tool's proof and its
test both counted lines, and both passed an entry filed under the wrong date.

**An example that leans on a live file goes stale when that file grows,** so freeze a copy for it. One
that adds a value to a live file stops working once the file holds the value: the self-test then calls
the checker blind although nothing in it changed. Read a failed self-test by the names of what failed, as
`2 of 3 right` stays the same line when one fault goes and another comes.

**A test loads the pattern from the file that ships it.** With a copy typed into the test, the test
passed while the pattern in the program missed the same line.

A green probe means the fixture and the code agree. It says nothing about whether either agrees with
the world.

## 4. A marker-gated checker returns a silent zero for the files it never opened

A marker-gated file linter carries two traps that compose, and they fail in **opposite**
directions. Both were measured on the linter this kit's `lint` subcommand replaced:

1. It printed `LINT FAILED (102 finding(s))` and **exited 0**. That is the inverse of the usual
   shape (`All checks passed!` alongside exit 1), so a reader primed for that direction is not
   protected. **The text is the verdict; the exit code is not.**
2. Its hand-off check returned an empty list before any rule ran, for any file lacking the literal
   `handoff-contract:` marker. A newly-written hand-off scored **zero findings because it was never
   opened.**

The only evidence distinguishing "clean" from "never read" is the summary's own
`[N/252 file(s) under contract]` counter: adding the marker moved it **163 → 164**, and only then
did the zero mean anything.

> When linting a file you just wrote: **grep the output for your own filename AND check the
> under-contract counter rose by one.** Treat "my file is absent from the findings" as UNREAD until
> the counter proves otherwise. Generalises to any opt-in-gated checker — the files it skips are
> precisely the set a new artifact belongs to.

**A checker without a marker owes the same numbers.** A test named for every published file read 43 of
144 and passed. So a checker that you write prints, and its test holds:

- **How many files it read, against a floor,** and the names of a few that must stay in scope. A floor
  and not the exact number, which breaks with each new file. Before you borrow another scan's file
  list or move a scan to a new tree, read what the list leaves out. Two scans whose counts are added up
  share no file, or one hit counts twice.
- **How many things of its kind each file holds, and how many of them it could judge.** A version check
  printed `0 bad, 1 file read` over four versions of which its pattern could read two; both bad ones
  were among the rest. For a comparison these are three numbers, matched, differed and skipped: one
  script had all four controls right and had matched 29 of 163 claims.
- **What each exemption hides today, beside its reason.** A file exempted for one known hit printed 0
  findings before and after a second, new one went into it.

**A verdict over several things is an account, and it passes only when nothing is left on either side.**
Write down for each input what it owes, then what was shown for it. What is owed and not shown fails, and
so does what was shown and nobody owes. The number that is owed comes from outside the list under
judgement: this kit's release checker held the changes, items and waivers of a report to such a number,
but until 2027-01-01 not its criteria, and a trial report still passed with any one of seven of its
eight criteria gone. A file that was read whole and holds nothing of its kind says so in words, because a
bare 0 is also what a reader prints that understood nothing.

## 5. A tool that MATCHES source text must normalise line endings first

Not only tools that write. **Measured:** a fail-before harness (revert one fix, run the
one test meant to catch it, assert it FAILS) used LF triple-quoted anchors against a repo whose
`.py` files are CRLF on disk. First run scored **3 of 7**, four cases reporting
`SKIPPED - anchor not found`.

Nothing was wrong with the fixes or the tests. Normalising both sides took it to **9/9**.

The output was a plausible verdict about the work ("four fixes unproven") and no error of the tool.

> **Assert that every anchor resolves BEFORE running any case.** That is the shape to build in from
> the start, and it would have caught this immediately.

A shell loader is a reader too. A list file that another tool rewrote with CRLF reached `read -r id`
with its carriage returns, so every name built from it ended in `\r` and the build stopped on a
message naming a file that exists, while the Python readers of the same file split on whitespace and
were unaffected. Strip the carriage return at every shell read of a file another tool may rewrite
(`${id//$'\r'/}` or `tr -d '\r'`), and fire the loader once at a CRLF copy before trusting it.
Python's text-mode stdout on Windows ends each line with CRLF too, and `mapfile -t` strips only the
LF: every path in one 27-file list kept a carriage return and named no file, so the patch tool
reported all 27 as deleted and stopped at an empty patch, and a run with any file left to diff would
have written a patch deleting every file it named. Pipe such output through `tr -d '\r'` (or have
the script write its lines with `newline="\n"`), check that the list is not empty, and rehearse the
build script on a known tree before the run that counts.

A tool that prints line numbers splits at `\n`, `\r\n` and a lone `\r` only: `str.splitlines()` also
breaks at U+2028, NEL and a form feed, so its number is not the one in the reader's editor. Call a
line blank with `[ \t]*`, because `strip()` also removes U+00A0 and U+3000. A list that one tool
writes line by line and another reads is split the same way in both (`newline=""` with
`split("\n")`, or a NUL between items). Resolve a path from an untrusted tree with `strict=True`,
catch `OSError` and `RuntimeError`, and exit 2: without `strict` a name too long does not raise
there but in the later `is_file()`, and a loop of links raises on Python 3.11 and not on 3.13.

## 6. A compound pattern encodes two guesses at once, and fails silently while returning results

**Measured.** The operator said *"extend our test assistant mode"*. The search pattern was
`test.assistant|assistant.mode|test_mode`. Measured after the fact: **0 hits** in the feature
directory actually named `testbed_assistant`, **5+** in an unrelated one named `<other>_test`.

The real feature is `testbed_assistant` — "test**bed_**assistant" — so a `.` between "test" and
"assistant" could never match it, while `test_mode` happened to hit the other directory. The pattern
did not merely miss; it **actively redirected to a plausible neighbour**, and a full round of
analysis plus a "this is the wrong vehicle, here is what to do instead" recommendation was built on
it.

```bash
grep -rli 'assistant' <source root> --include=*.py    # 6 files, all the right feature
```

> **When the human names a thing, search for their literal distinctive token first** — no compound,
> no separator guess. The tell that should have stopped it: every hit was in a feature whose name
> does not contain the operator's word "assistant" at all.
> **If none of your matches contain the user's actual word, you have found something else.**
> Cheap guard: before reasoning from a located feature, confirm its directory name contains the term
> the human used.

---

## 7. Fixtures must be FILES, so a multi-root check can only probe one root

`probe_checker.py` asserts that `--positive` and `--negative` are **files** before it runs anything,
and it substitutes a single `{file}` into `--cmd`. A check whose real invocation takes *two* roots —
`--join <TREE_A> <TREE_B>`, a corpus-vs-corpus comparison — therefore cannot be probed with two
directory fixtures. It fails before the checker is ever called.

The fix is a design constraint on the *check*, adopted early rather than discovered late:

- Keep exactly **one** argument as the probed `{file}` — a single small fixture file — and bake the
  other roots into the `--cmd` string as fixed paths.
- Make the check accept **either a directory or a single file** for that argument, so the probe can
  point it at one small file while the real invocation still passes a whole tree.

Verified shape: making the second root of a `--join` accept a bare file as well as a directory let
two single-file fixtures (one routed, one unrouted) serve as the probe pair against a fixed shared
first root.

The general point: **a check that cannot be probed is a check you will end up trusting unprobed.**
Probe-ability is a design property, so decide it when you write the signature, not when the gate
refuses your fixtures.

## 8. The probe's counting unit is OUTPUT LINES, and a mismatch accuses the innocent party

`probe_checker.py` counts your checker's **output lines**, with one exception: when the whole output
is ONE bare integer (what `grep -c PATTERN {file}` prints), it reads that integer as the count. A
`grep -c` checker therefore probes correctly with no flag: a clean file prints `0` and reads as 0.
Output that is more than that one number is counted by lines, so two shapes of correct checker
probe as `UNUSABLE / OVER-MATCHING`:

- **A checker that prints an unconditional summary** (`TOTAL: n`, a per-file header) adds a line to
  every run, including the clean one, so the clean fixture reads 1, not 0.
- **A checker that prints its count beside other lines** (a header, then the number) is no longer
  one bare integer, so its lines are counted and the clean fixture reads 2, not 0.

The fix is **`--count-mode grep-c`**, which sums the bare integers on stdout instead of counting
lines. It suits the second shape. It does not suit the first: no line is a bare integer, so the
positive reads 0 and the verdict flips to BLIND. There, make the checker print nothing when it
finds nothing. `--count-mode lines` forces the line reading back.

**The trap is that the FAIL is a true statement about the wrong quantity, and it points at the
innocent party**: it accuses the *pattern* of over-matching when the defect is the *counting unit*,
and sends you to rewrite a correct pattern. So the report shows the first line it counted on the
negative fixture: read that line before you believe an OVER-MATCHING verdict, and when it does not
settle it, run the checker there by hand and look at all it printed. The same hand
run on the planted fixture, every finding it prints read first, is where an `--expect-positive-exact`
count comes from: one plant can trip several findings, so a count written by hand fails a checker
that works, and a count adopted unread pins a blind spot as the expected count.

## 9. A fixture must model the real confounder, not a stub of it

Separate instances, all but the first of which produced a confidently wrong number:

- **A test that sets several arguments by hand can run a state the program never reaches.** Find
  where the real caller gets each one, and break together those that share a source: a test broke a
  catalogue but still passed in its names, and a mutant that skips the check when the names are
  unknown survived.
- **When you write the format AND the checker, the negative fixture must come from the format's own
  mandated forms.** A "diagram-only fact" check flagged `WarnSent` and `EndPending` — ordinary
  two-word `stateDiagram-v2` state names, the exact form *the template mandates for lifecycles*. A
  stub negative would never have contained them.
- **A fixture the shell could not actually write reads as "the checker is blind".**
  `printf 'foo \\n --flag\n'` emits the literal characters `\` and `n`, not a backslash-newline, so
  the fixture had no continued line and the checker correctly reported nothing. Verify the fixture
  contains what you think (`cat -et`; the macOS `cat` refuses `-A`) before believing the probe.
- **A self-probe that tests an instrument's REACH passes while the instrument is wrong.** A parser
  reported six overlaps across five session pairs — every one an artifact — and would have refuted a
  purpose-built audit that found none. Reach and correctness are different questions.
- **A category table whose counts sum EXACTLY to the population size is evidence of first-match-wins
  accounting, not of coverage.** One report read 279 / 29 / 9 / **0** / **0**, recommended deleting
  the two zero tokens as dead vocabulary, and defended the zeros as "read, not blind" because its
  probe returned all five at 1 each. Overlapping categories cannot sum to the population.
- **The probe substitutes the fixture path as a native path string.** A checker receiving `{file}`
  through `awk -v` gets its escape sequences processed — on a backslash-separated path every component
  starting with `t`, `v`, `r`, `n`, `b`, `f` is mangled silently. If a checker's hand run and probe
  run disagree, suspect the path before the pattern.

## 10. A shell tool that cannot parse its pattern exits 2, and `rc != 0` reads as "no match"

A `grep` that receives a mangled pattern (measured: a POSIX-emulation `grep` invoked from a native
Python stripped the backslashes, so a backslash-escaped ERE arrived unbalanced) exits **2** on every
call with `Unmatched ( or \(`. Guards written as

```python
if res.returncode == 0 and res.stdout.strip():   # WRONG: rc 2 is silently "no match"
```

make a broken command and an honest zero indistinguishable — and the failure direction is always
"reports clean". Treat `rc >= 2` as an ERROR, never as a negative result, and assert `res.stderr` is
empty. Prefer Python's own `re` over shelling out when the pattern needs escapes at all.

The shell can also rewrite an argument before the tool sees it. Git Bash turned
`origin/main:.github/workflows/ci.yaml` (a slash before the colon, a dot after it) into
`origin\main;.github\workflows\ci.yaml`, which git refused as an ambiguous argument, and a count
printed beside that error read 0; `HEAD:.github/...`, `HEAD:./docs/...` and `origin/main:docs/...`
passed unchanged. Write a `./` after the colon (`origin/main:./.github/workflows/ci.yaml`
passes unchanged with no variable), or run the probe from a script (a Python `subprocess` call is not
rewritten). Do not export `MSYS_NO_PATHCONV=1` for the whole call: with conversion off, a POSIX
`/c/...` path reaches a native Windows program unchanged, so all 10 commands of one batch failed, and
a suite run that began with the export failed 15 tests that passed in a shell without it. If the
variable is needed anyway, scope it to the one git command, write every path argument in that
command in drive form (the drive letter, a colon, forward slashes) and not the POSIX `/c/...` form,
never run a test suite from a shell that has it exported, and read a count printed beside an error
line as the error's count, not a zero. The null device is such a path too: with the variable set,
`curl -o /dev/null` ended with 23 and 0 bytes on a file it could read, and with 0 as `-o NUL`.

## 11. A scripted replacement spliced into a CRLF file silently makes it mixed-ending

§5 covers matching. This is the write path: a Python `"""..."""` literal carries `\n`, so splicing
it into a pure-CRLF file lands an LF island inside it — a 44-line island landed this way with no gate
failing. What catches it is an assertion, not care: measure the OUTPUT endings against the MEASURED
input in the same script, immediately before the write.

```python
raw = open(P, "rb").read()
crlf_in = raw.count(b"\r\n"); lf_in = raw.count(b"\n") - crlf_in
...                                  # build `out`
crlf_out = out.count(b"\r\n"); lf_out = out.count(b"\n") - crlf_out
assert (crlf_out > 0) == (crlf_in > 0) and (lf_out > 0) == (lf_in > 0), "ending mix changed"
assert out.count(b"\r") - crlf_out == raw.count(b"\r") - crlf_in, "half of a CRLF pair left"
```

The last line sees what the one above it cannot. Seen once: a script that cut two CRLF files at the
index of the anchor `\r\n## Heading` plus 1 left the CR and lost the LF, each anchor having hit once and
the dry run passing.

**The obvious repair is itself a trap.** `.replace("\r\n", "\n").replace("\n", "\r\n")` normalises
the *whole file*, so a script written to change two strings rewrites every line — the whole-file
rewrite hazard wearing the clothes of a fix. Normalise only the replacement text, never the document.
And measure in BYTES: a `grep -c $'\r$'` census can degrade to a bare end-of-line anchor under some
shells and report every file as 100% CRLF unconditionally.

**A re-run is the other trap.** A replace-once item whose old text is still inside its new text (the
same sentence plus one more) matches again once applied, so a second run appends the addition again:
one item of sixteen did, and only the second run showed it. Before testing the old text, test
whether the new text stands in the old block's place, between the same neighbouring lines: a script
that searched the whole file answered `already`, exit 0, for a block that another task had changed.
Plant that case, an altered old block with the new text elsewhere, before you trust a clean exit.
Run every edit script twice before it lands, expecting the second run to report nothing to do. Write
a fix round's edits as a script of their own: a reworded edit, once applied, reads as neither
applied nor applicable.

**Hand-wrapped prose has no single width.** Find the region to replace by its words, whitespace
folded, keep the lines before the first changed word byte for byte, re-wrap only from that line on,
then check the width of the added lines. A script that looked for the old lines by re-wrapping them at
100 columns matched 1 of 4 regions of text wrapped by hand at 98 to 100, and wrote nothing; by words
all 4 matched, and the next round's 3.

**Judge an edit by its result: the new text once in its right place, the old text gone there.** A count
of replacements or of changed lines shows neither. "1 changed line" was right for a `timeout` set in
the wrong section, and two replacements on one line show as one. In a table, anchor on the whole row up
to its last `|` and count the cells of each changed row: a new row put in behind `| B2 |` reported 1 of 1
replaced and left rows of 1 and 5 cells in a table of 3.

**Give a source that you copy back a new time (`touch`).** A build that compares times skips it: after
`cp -p` of an older file `dotnet build` ended with 0, and the program still ran the code from before.

## 11a. Two Windows writers turn an LF file into CRLF without a sign

A Windows write path can change the ending of every line of a file that was LF throughout, and
print nothing to say so. Two of them:

- **`git apply` outside a repository** applies the system-level `core.autocrlf=true` that Git for
  Windows sets by default (nothing was set globally), so both patched files came out CRLF. The
  next diffs rewrote the whole of each (275 and 811 CR bytes), a check that each patch reproduced
  its stage still passed, and a full gate run had started when the added-lines leak scan gave it
  away: a surface of 1,134 added lines for about 110 real ones. Pass
  `-c core.autocrlf=false -c core.safecrlf=false` on every `git apply` outside a repository.
- **Python's `write_text`** in text mode writes each newline as `os.linesep`, and `read_text` turns
  CRLF into LF, so scripted edits rewrote 11 LF files as CRLF, found only when a diff against a
  backup showed every line changed (`1,316c1,339`). In a script that edits repository files, read
  bytes as well as write them: `p.write_bytes(p.read_bytes().replace(old, new))`, with `old` and `new`
  in the file's own line ends. After `read_text` there is nothing left to keep: a file with 3 carriage
  returns had 0 once `write_bytes` or `newline="\n"` had written it, and 3 when both sides were bytes.

An agent's edit tools have ways of their own (Claude Code 2.1.358, 2026-12-30). Edit keeps a file's
CRLF. Write takes the line ends of its call, so a CRLF file written over with LF text is LF afterwards.
Both strip spaces and tabs at line ends, except in `.md` and `.mdx`, and say only that the file was
updated: write a patch or a tab-separated table with a script.

Where such a script writes matters on every system. Opening the target for writing empties it before a
character is encoded: `write_text` with one character that the encoding lacks raised its error and left
0 of 90 bytes (Python 3.13, 2026-12-29), and a full disk can end the same way. So encode the whole text
first, write the bytes to a new file beside the target, copy the target's mode to it (`shutil.copymode`)
and swap it in with `os.replace`, all at the target's real path, else a link is lost and a hook no longer
starts; when the disk is full, stop and leave every original as it is.

After a scripted write on Windows, count the file's CR bytes with a byte read, as §11 does, before
diffing or gating, and for a patch print each file's added and removed lines next to the change you
expect.

## 12. A probe certifies the matcher, never the region

A checker that scans a span of a file (one block, one section, the lines of one command) can pass
both fixtures and still read the wrong span. The probe saw the pattern match where the fixture put
the defect; nothing in it asked which part of the file the checker looks at, and the green stamp is
what stops the reader asking. Section 2 is the same failure seen from the code side.

- Before probing, ask what the checker would return if it were pointed at the wrong region, and
  choose a positive fixture that only the correct region can see.
- End a scan region on a token the defect cannot move. A region that ends where the rule under test
  stops holding cannot see that rule break.
- Keep one fixture whose defect sits at the boundary of the region and whose target lies beyond it.
- Where a check first picks lines and then judges them, let the picker match the shortest text that
  makes a line a candidate, and keep the strictness in the judge: an unpicked line passes unjudged.
  Plant the rewrites a maintainer would make: three reviews of one test each found one it missed.
- A check over deploy files starts from a list of every flag, key and file that can fill the environment (a
  flag for one variable, one for a file, one for a secret, a block in a compose file), and is proved on one
  of the less obvious ones: a check that knows the common flag alone calls the others clean.
- Run a pattern for a language inside a document (a diagram, a code sample) over its fenced blocks only,
  and say so in the result, "2 calls, within the fences": over the whole page a legend's `A --> B` made
  it 3.

Seen once, in a project that uses the kit: a checker ended its region at the first line without a
trailing backslash, scanned part of a continued command, and reported a hidden comment as fine; its
probe had passed, because the positive fixture put the defect on that first line.

## 13. A checker keyed on text cannot tell a mention from a use

A broken-reference checker cannot tell a live pointer from a documented absence: a line that says a
file does not exist, or a fixture named for a path that is meant to be missing, reads as a dangling
reference. A checker keyed on a command's text flags the comment that documents the command. In
both, the text of the thing appears where it is being talked about, not used.

- Read the citation's context before counting a hit, and set apart any hit whose surrounding text
  asserts the absence rather than the path.
- Put a benign mention in the negative fixture (a documented absence, a comment that names the
  command), so a matcher that cannot tell the two apart fails its probe.
- Prefer a structural rule (which token is the command, which line is a comment) to a text match,
  and keep two mutation controls: one offending insertion that must be flagged and one benign
  mention that must not.

## 14. A probe tests detection, not normalisation

A probe shows that the checker can see its fixtures, and the fixtures are written in the spelling
the checker expects. A sweep that compares tokens between two sets (the names in a document against
the names in the code) can pass its probe and still report real tokens as missing because the
spelling differs: case, a hyphen against an underscore, a plural, a trailing mark.

- Before acting on the count of the first real run, classify a sample of its findings by hand and
  name each class. A finding that is only a spelling difference is a defect in the checker's
  normalisation, not a token missing from the corpus.
- Draw one fixture from the corpus itself, so that at least one case carries the corpus's own
  spelling.

## 15. Two sweeps that cannot see what they certify: the wrap and the number

- **A line-at-a-time sweep cannot see a phrase the markdown wrap splits.** A stale-phrase sweep that
  prints only benign hits can be blind to the one occurrence that matters, because a line break
  falls inside it. Sweep paragraphs as well as lines (fold whitespace before matching), and run the
  sweep over the pre-fix copy of the text first: the stale phrase is in that copy, so the sweep must
  find it there, and a later fix cannot change that known positive (section 3).
- **A presence-only sweep of tokens cannot check numbers.** A number is present whether or not it
  is right. Set aside the numbers under three digits (they turn up in any document, so their
  presence proves nothing), resolve each remaining number by what it counts, in which file, from
  which command, and report "N checkable, N carried" beside the sweep, never "all resolve".

## 16. A replay tests a guard's verdicts; a mutant tests its tests

A guard's table of shapes is written from the same picture of the input as the guard itself, so it
shares the guard's blind spots, and a clean run over that table proves neither half.

- **Replay recorded real input through the old and the new guard, and diff the verdicts.** A shell
  guard that passed its own table of 27 shapes was replayed over 1,216 real commands that name its
  file: the replay found a pattern that took 11 seconds on a 25 KB line, a `py` word matching
  inside `.py` file names and three new false denials of read-only PowerShell, and running about
  1,000 commands for real in sandboxes then found a dozen shapes the patterns could not see.
- **A clean replay or random probe speaks only for the shapes its input holds.** List the shapes the
  input can take and count each in the sample: a count of zero is untested. A merge tool resolved
  every recorded conflict, then got 15 of 467 wrong on commit pairs nobody had merged. Feed it such
  pairs, and build inputs from parts, so that the right answer is known without the tool. For a
  random probe, name the state that would refute the claim and show that the generator reaches it,
  by a run on a script made wrong on purpose that must count some: one that only damaged rows
  reported 0, and one more kind of damage gave 7 in 4,000.
- **Change each saved case by program in ways that mean nothing, and expect the old verdict:** other line
  ends, a paragraph wrapped anew, an unrelated section above, padded table columns, a list indented by one
  level. That gives many new cases and asks for no new answer. A verdict that moves was right by accident,
  or the tool wants a form that its help has to name: over two gates of this kit 8 of 52 such runs moved,
  each from a yes to a refusal (2027-01-01).
- **Run a new refusal over the project's own valid files, and a new tool over a real project, before
  a reader sees it.** A matcher that ignored spaces refused 88 of 400 real commits, because "reports
  entry" holds `sentry`; a test runner passed 33 tests and two readers and failed every project
  whose tests use `tmp_path`. For a name matcher, make up entries that are or contain ordinary
  words, and read every hit before it may refuse. When a check starts to read a new kind of content,
  run it on random bytes of a real file's size and on real files of that kind, and keep one case of
  that size as a test. Build the fixture project with the common fixtures (`tmp_path`,
  `monkeypatch`, parameters, skips, a conftest file), not as the smallest project that passes.
- **Fire a stop rule at every case it catches, not only at the one it was written for,** and give every
  reason wherever a text explains the stop. A rule for a folder path too long to walk also stopped at a
  folder the session may not search, which the finding behind it had not named.
- **After you narrow a rule to cut false alarms, plant the likeliest typo of what it guards:** one rule,
  so narrowed, let the plural of its key pass in silence.
- **Mutate the guard, one rule branch at a time, to test its tests.** A replay of about 75,000
  recorded commands with no false denial said nothing about whether the tests would notice a rule
  change: 293 mutants of the same hook and its launcher left 48 survivors, 9 of them on plausible
  shapes. Give each plausible survivor a row that fails without its branch, and keep a planted kill
  and a planted no-op as controls; the next round's 20 mutants all died. Tests that pass on the right
  code say little here: of 40 wrong versions of four finished changes, proposed by fresh readers who had
  not seen the assertions, every test let 25 through.
- **Take the evidence of a run that really passed away, one piece at a time.** A program leaves out a
  line, a cell, a file, a record or an argument of the call, keeps the file times, and runs the gate on
  each variant. Each has to be refused, or named, for its own reason. Read every one that still passes,
  also where a count in the output moved: it is a finding, unless the piece was no evidence (a title, an
  empty line) or the gate's help names it as a limit. Two gates of this kit with 1,125 test
  cases of their own let three pieces go (2027-01-01): a criterion of a report, all that a reader wrote
  beside the verdict, and a changed file that the call did not name.
- **Give each part of a condition a mutant of its own, beside the revert of the whole change.** Drop
  each half of an `and`, widen each value test, move each boundary by one: a revert failed all 6 new
  tests while 2 of 4 part mutants survived them. Drop each normalising call too, with a plant that
  only that call handles: a suffix for an anchored match, a character before and one after the value
  for a pattern that searches anywhere, another time zone, a link for a resolved path, the other
  case for a folded one.
- **Read each mutant's verdict from the runner's summary line, never from its exit code alone, and
  run the controls first.** A bare `bash` started from a Python subprocess on Windows resolved to a
  WSL launcher stub, so no test ran and the stub still exited 1, which an exit-code classifier
  counts as a kill; the control that an unmutated copy must pass exposed it before any verdict was
  used. Start a shell from a subprocess by its full path. The last line of stdout and stderr merged
  is no verdict either: the order of the two follows buffering, so a library warning printed after
  the marker read as a failure. Judge a child interpreter by its exit code plus a marker it prints
  to stdout, read the two streams apart, and keep a control that must fail (a child that exits 1,
  or never prints the marker). A shell tool whose zero reads as clean is the other case: section 10
  still asserts an empty stderr there.
  `mutant_run.py` ([fix-rounds.md](fix-rounds.md), note 2a) runs pytest only, so a probe kit over
  prose has a runner of its own: make it print the tail of a failed control's stderr. One that printed
  stdout only showed `controls 8 of 8 (exit 1); mutants 1` and no reason, because the failed assertion
  (an anchor that a fix had reworded) went to stderr. Update such a kit's anchors in the same round as
  the fix that moves its text.
- **A test of a refusal asserts the refuser's own message, not only its exit code, and is shown red
  where the behaviour is missing before its green is trusted.** Two tests of a new script's "could
  not measure" refusals, written before the script, asserted exit 2 and empty stdout, and both
  passed on the parent commit: Python exits 2 with nothing on stdout when it cannot open the script.
  Asserting the script's own message turned them red there and green with the script.
- **Compare code that imitates another program with that program, on random input.** Print the seed,
  and run a weakened copy that the comparison must catch: on 200 random histories, git's own object
  list showed that a push check had missed 5 credentials. What a page looks like when rendered is
  judged by a second renderer, never by the checker under test. A brief for such code names the
  program and asks for this comparison.
  Port a second reader of one format from the first one's code, with the prose as the index, and pin
  each point with a test: a port built from the text alone diverged on four things that only the code
  said (the list of block starts, where a run with only a header counts, the indent of a closing
  fence, `<!-->`). An undefined "block start" is where a port fails open, so a text that says a script
  can be built from it alone lists every class it names.

## 17. Every behaviour a guard relies on needs a plant that only that behaviour catches

A guard can pass while a behaviour it depends on (its scope, an order, a count, a lead match, a
uniqueness check) goes untested. A mutant that removes the behaviour then survives, and the
survivor names the plant that is missing.

- **Assert that a planted variant differs from the original and that a reader without the step
  under test cannot read it.** A re-wrap helper replaced by an identity function left every re-wrap
  case green, because nothing asserted that the plant differed from the text, and a citation plant
  was read by the bare pattern's own `\s*`, so removing the fold under test changed no verdict.
  The plant must still differ after the code's own normalisation: one that moved a cut's end onto
  the space a final strip removes changed nothing, so plant on a character the code keeps.
  Where the plants are cut at run time from a real line, pick that line by its shape (for a printed
  command: one run, no option beyond its wrapper's), never the first one the check judges, and fail
  when none is left. Assert that each plant differs from the line, is judged and fails: "is judged"
  catches a picker that was narrowed, "differs" a replacement that stopped matching after a rewording.
  Try each form the check accepts on that same line: two accepted forms turned the test red there (one
  replacement no longer applied, another cut too much) and passed on a later line.
  Read a plant's bytes back after writing it: escapes typed into a tool argument have arrived changed
  (a typed `\u00a0` as the bytes C2 A0, recorded twice and not reproduced by a later probe; a typed
  double backslash as one, inside a quoted shell heredoc, 2026-11-28).
- **For a rule over several files or records, plant the match between two that disagree with it, and
  each bad value once with nothing good beside it.** Then fire a mutant for each wrong reading
  (first only, last only, every one): a match that sorted last let "last only" pass. Put a record
  without the field before the one that carries it, or a mutant that reads the first record only
  survives.
- **Compare a field with the set of values it may hold, never only with the one bad value you
  know:** plant a blank and a value outside the set too, and fire a rule of the form "every row is
  X" at a table with no rows.
- **Plant a fixture that only that behaviour rejects, and assert the property the guard needs, not
  that "something changed".** A lead match loosened from `startswith` to `in`, a fourth table
  column and a section cutter that returned the whole text each stayed green until a mutation
  round, and a uniqueness safety net that no reachable input triggered survived its own deletion
  until a test planted a real collision.
- **Two layers of one guard hide each other's mutant.** With a type check before a file is opened
  and an `fstat` after it, a test that asserts only the refusal passes with either one removed.
  Assert by message which layer refused, and mutate both at once to show the pair is tested. Before
  you break the second layer, run the whole guard on the plant: its output must name that layer, or
  the plant tests the first one. Where no message says which layer acted, break each alone against a
  stand-in in which the other does not work. Give a guard that only a race reaches a race test: a driver
  process sets an audit or profile hook (`sys.addaudithook`, `sys.setprofile`), runs the unchanged script
  with `runpy`, changes the file at that exact moment and asserts that the hook fired. Name layers that
  cover each other in a comment, so that nobody drops one.
- **A tool that writes the snapshot a later "unchanged since" guard compares with writes it last,**
  after its own checks pass. Test it with a second run that stops: the first run's snapshot must be
  unchanged, or the guard lets a stale text overwrite someone's edit.
  List who else can write such a baseline again (a resume, a second caller, a repair), and test three
  states: what it lists changed, changed and changed back, and the baseline itself deleted. A list of
  copied files written again at a resume matched the changed folder; left alone, it matched the first
  state although a file had changed and changed back in between; each printed `changed: nothing` over
  a wrong row. Deleting the list was the one safe answer, since a run with no list costs only a second
  reading, and the rule for a missing list stands beside the rule for a present one: a session that
  found none put one back, and the wrong verdict with it.
- **Give each parametrized table a stated size that a test of its own asserts.** pytest reports an
  emptied table as one skip and the suite stays green, while a count inside the parametrized test
  runs once per row and cannot see a dropped one. Read an unexpected skip as a possibly empty
  table, and assert unique keys where rows are keyed.
- **Fire a test that forbids a class of text in a block at the empty block first.** A line that
  shows the block is there counts only when the code under test prints it: in one test the caller
  printed it, so an emptied block passed.
- **A control line that must print is a promise about every layout.** Before its silence may void a
  result, fire it at a path of one part, with several checkouts of one repository and with no remote,
  and say in the text what replaces the pattern there. A search for the last two parts of a checkout's
  path found `~/work/kit` and missed `~/kit`: there the two parts are the user's name and the folder,
  and a path written with `~` does not hold the name. A clean run on such a machine would have been
  declared void. "The checkout" of the same text was one of 49 worktrees.
- **A check that two lists or tables agree compares both directions and plants one positive on each
  side; a self-test whose plants all sit on one side certifies half of the claim.** A checker that
  held each NFR row of a test plan equal to the same row of its test cases compared one direction
  only (a case the cases' row names and the test plan's row does not), and its self-test planted
  only that side (a case dropped from a row), so it printed 0 problems and 38 of 38 plants caught
  while 8 of the 20 test-plan rows named 18 cases that the cases' rows no longer did. With the
  reverse direction added and a plant on the other side (a case added to a row), it reported the
  same 18 on the saved pre-fix copy, where the old check had printed 0, so fire a newly added
  direction at a real earlier state as well as at a plant.
- **A comparison or search over several kinds of thing needs an error planted in each kind, and a
  count for each in the record.** A table check with one control skipped a whole kind of record and
  still reported 0 differences; one cell for three searches was filled in after a single one. When a
  fix adds a command to a text that a replay backs, make the replay read it and stop when the count
  of commands changes.

## 18. More shapes that read clean while blind, each needing a plant of its own

A probe certifies a checker against the fixtures it is given, so a checker blind to a shape its
positive fixture lacks still reads CAN-SEE. Another such shape, a phrase the markdown wrap splits,
is in section 15.

- **A scan given a file as its root can open nothing.** `Path.rglob` on a file yields nothing, so a
  scan over five named files reported a clean zero. Fire the scan at a file as well as at a folder,
  and print the files read beside the hits. Make a scan exit non-zero on a hit before you chain it
  to a commit (`scan && commit`).
- **A walk that follows links ends with one link back to its own folder and never with two.** Keep the
  (device, inode) pairs of the folders visited, and plant two links back to one folder, not one: with
  one, `os.walk(followlinks=True)` stops by itself at the system's limit (33 folders on macOS), so a
  test with one loop passes; with two every level doubles, and it had visited 200,000 folders after 16
  seconds. Two folders can share a pair on some file systems (Python 3.11 on ReFS), so have the walk
  name each folder it skips for its pair.
- **A hand-written reader passes silently where it drops input, not where it raises.** List each
  such place (a line filtered by indent, a header pattern that misses), then raise there or plant a
  shape that reaches it: an unpinned action passed a pin check this way. Write its docstring as the
  list of shapes tried, the silent ones named, never "raises on any other shape".
  A reader of somebody else's settings that looks up the names it knows and ignores the rest drops
  input too: `decison="forbidden"` was listed as `allow`, the default and the most permissive value,
  and of a `decision` given twice the last one counted (`ast.parse` takes a repeated keyword; only the
  compiler refuses it). Check the names against the documented set, call an entry unread when it has
  an unknown, a repeated, a positional or a `**` argument, and plant one of each.
- **An exclusion that may stand anywhere in the match is tested in the program, not by a lookahead.** A
  lookahead that fails only moves the start along: `(?i)(?!their)\b\w+\b.*\bgaps\b`, meant to pass over
  "Their systems have many gaps", matched from "systems" on. Search the excluded word in the line that
  matched, only in the part where it would excuse the hit, with two examples for each exclusion: one that
  must stay silent, and one that holds the word elsewhere and must still be flagged. Over the whole line,
  `The plan has gaps; their review is done` fell silent too.
- **A script that keeps files inside what it measures reads its own leftovers.** One counted 1, wrote
  its result beside its input and counted 2 on the next run. Another knew 3 of 3 names from a file that
  its author's first run had left, and in a clean copy printed `0 of 0, clean`. Try it from a clean copy,
  twice.
- **A manifest whose rows are patterns matches whole folders.** A row such as
  `tasks/<prefix>-<name>.md`, once it serves as a matcher in a set difference against the live
  tree, covers every file it fits, so a file nobody listed passes as listed. Compare names, not
  patterns: pin each row to a real name, and plant one unlisted file in each folder the manifest
  covers.
- **A signature check that reads only the lines that start a definition cannot see a parameter
  added on a continuation line.** Compare the parsed argument lists of both versions by qualified
  name, and plant a parameter added on a continuation line in the positive fixture: one such
  checker passed its probe because its positive planted only definition-line changes, and then
  missed 2 of 3 real signature changes.
- **A pattern with `.*` between a guard and the command it guards shows that both are on the line, not
  that one gates the other.** In a form check over a printed shell line, spell out what may stand
  between the parts, compare the count of wrapped runs with the count of all runs on the line, and
  plant a line whose parts are all present and gate nothing.
  `grep -q ... SKILL.md && true; env -i ...` passed, and so did a second, unwrapped run after a
  wrapped one, because the search stopped at the first match; with the one allowed insert named (a git
  listing that ends in `&&`) and the counts compared, both failed and all 36 real lines still passed.

## 19. A rebase, and fixes found after the commits are built

- **A rebase onto a main that moved a fixture or a layout breaks test plants and leaves location
  sentences false, with no conflict in either.** Run every test file that reads the moved fixture,
  grep the branch's added prose for every phrase that names the old place (the loose label as well
  as the precise sentence), adapt the tests to the new default layout, and parametrize one
  end-to-end case over both layouts.
- **Fixes that touch commits below the tip, when each file belongs to one commit:** edit copies of
  the files at the old tip with replacements that each must occur exactly once, write every output
  only after all of them passed, rebuild each commit from the base with the file set it owns, and
  write each message from its old one the same way. Split an edit by commit for a file two commits
  touch.
