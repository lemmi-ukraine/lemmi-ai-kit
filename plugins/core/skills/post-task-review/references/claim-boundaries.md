# Claim boundaries — four ways correct reasoning produced a wrong conclusion

Every case here was **right about everything it examined**. That is what makes the family dangerous:
re-reading the reasoning *confirms* it, so a second pass over the same material can never falsify it.
Only enumerating the thing that was never examined does.

None of these is a carelessness failure. Each was produced by a careful pass.

---

## 1. "A and B are impossible, therefore C" is only sound if A, B, C is the COMPLETE set

**Measured.** A new refusal helper needed a home. `endpoints.py` imports `reconnection.py`, so
hosting it in either creates an import cycle — **true**. The conclusion drawn was that a standalone
module was necessary, and one was written, with a docstring explaining the cycle as its
justification.

There was a third candidate that was never enumerated: `lifecycle.py` is imported by **both** routes
and imports neither, so it had no cycle at all — and "close a socket after telling the client why" is
connection lifecycle, which that class already owns. The operator caught it in review with one
question: *"why is it not part of a class?"* **The fix deleted a file rather than adding one.**

> Whenever a constraint eliminates candidates, **write the candidate list down before concluding**,
> and say how you know it is complete. For import-cycle questions the mechanical version is cheap:
> for each module both callers already import, check whether it imports either caller back.

Generalises past imports to any *"X is impossible, so I built Y"* reasoning. The sentence is only as
strong as the enumeration behind it, and **a justification that survives re-reading is not thereby a
complete one.**

## 2. Two independent derivations agreeing confirms the CLAIM, not its SCOPE

**Measured.** A layer was dispatched with a hard instruction: two reviews had
independently derived that one of the algorithm's inputs was process-local, so *"treat it as fact
and not as a question to re-open"*. Both derivations were correct. The instruction to trust them was
right.

Both examined **the value that prompted the question** and neither enumerated the algorithm's other
inputs. The consuming function takes **three** things per stream — the payload, the event anchors,
and the segment lengths — and **two** were missing, not one:

- the anchors lived on an in-memory service attribute that the handover object does not carry,
  reaching disk only at finalize — so a takeover discards the entire pre-drop timeline;
- restarting the timer re-origins the clock at the takeover instant, persisted in no column.

Those matter **more** than the segment lengths — anchors decide *where* a slice goes, lengths only
how long it is. And the second review's proposed escape hatch (*"reconstruct it from the per-item
object sizes, which is available"*) was itself unreachable: the storage protocol has **no listing
operation at all**.

> When a dispatch pins a finding as confirmed-by-two-sources, trust the finding and **still enumerate
> the consumer's full input set yourself**. The cheap mechanical version: open the function the work
> must satisfy and list its parameters *before* reading any review about it.

Independent agreement raises confidence in a proposition and says nothing about whether the
proposition is the whole question. **A review's suggested remedy is a claim too** — "available" was
asserted about a capability that does not exist.

**Two records count as two only if neither was written from the other and they do not share one
blind spot**, however many agree: ask how each was made before counting it as independent. Seen once
each: a marks list written from a file that came from the research brief agrees with the brief by
construction, so their cross-check proves nothing and the independent check is the built text; and
three instruments that all read one test runner's collection agreed that a set of test files never
ran in CI, though a wrapper test ran each in its own process, so search the tests for a file's path
or glob before calling it unguarded.

## 3. A stated limitation that would change the conclusion must gate it, not merely accompany it

**Measured.** A cohort result was computed on an extracted numeric field present on **40%** of
records. The report stated that coverage explicitly — and still made the result its headline, and
carried it into a request document sent to **another team**.

That team's reviewer replied with exactly that objection: the field is sparse, and only **5 of 22**
records in the cohort driving the finding carried it. Re-measured with a 93%-coverage estimator, the
effect **collapsed from ~1.6 to ~0.4 and reversed direction** in the clean cohort.

The caveat was present, accurate, and adjacent to the claim — and it changed nothing about how the
claim was weighted or where it travelled. **An external reviewer applied my own stated number against
me, which is the tell that the number was decorative in my hands.**

> Writing a limitation down is cheap and feels like rigour. It is not the same as letting the
> limitation gate the confidence language, the headline position, or the decision to publish. If a
> result rests on a partially-covered field, check that field's coverage **inside the subgroup
> driving the finding** and put THAT number in the headline sentence, not the overall one.

A caveat beside a bold claim is read as a footnote by every downstream consumer — including the ones
who forward it.

## 4. A suite failure localises itself; do not generalise it onto a different surface

**Measured.** The unit suite reported a `NameError` and an `ImportError` raised by another
session's in-flight edits. The conclusion drawn was *"the checkout does not import"* — so the
mandated service restart was recorded as **blocked**, and that reason was written into the result
hand-off as a fact for the next reader.

Every one of those errors was raised while pytest **COLLECTED a test module**, and every module it
named lived under `tests/`. **Not one came from the application package.** The one-line check never
run:

```bash
python -c "import <the app's entry module>"    # exit 0, and it did
```

The restart was never blocked, and the hand-off would have told the next session *"do not restart,
the tree is broken"* — an instruction manufactured from an inference, in the exact slot the contract
reserves for **verified state**. The tell was in the output all along: pytest prints
`ERROR collecting <path>` and names the importing module, and every path it named was under `tests/`.

> Before converting suite output into a claim about a **different** surface — the app imports, the
> container will boot, the migration will run — run that surface's own one-line check. They are
> seconds each.

**And note which row this was.** *"Blocked"* in a step inventory is the state most likely to be
inferred rather than measured, **because it is the row that excuses you from doing the work.** It
needs its evidence command attached at the moment it is written.

---

## The common guard

Three of the four were produced by a pass that was internally sound. So the question that catches
this family is not *"is my reasoning correct?"* — it was, every time — but:

**"What did I not look at, and how do I know the list is complete?"**

Write the enumeration down next to the conclusion. If you cannot say how you know it is exhaustive,
the conclusion is a hypothesis wearing a conclusion's grammar.

---

## Four shorter cases: a status word or a figure stood in for what it summarises

Each of these was true of what it examined. The gap is between that and what it was taken to cover.

- **A suite "stands in" for a file's verification only after you have grepped which switches its
  tests pass.** If every test passes the same mode flag, the branch behind the other values was
  never run, however many tests are green. List the flag's values in the tests before you write
  "covered by the suite".
- **A drafted commit message copies figures from the run that existed when it was written.** A
  count of tests, files or findings belongs to one run, and the run that gates the commit is a
  later one. Compare every figure in the draft with the final log before committing.
- **A mutant that survives may be equivalent.** Trace why it survived before adding a test: the
  mutated code may guard nothing the program can reach, and deleting it is then the fix, unless
  another version you support needs it. Report kills per version, and name each equivalent mutant with
  its reason before you call a test weak: 10 of 10 died on FastAPI 0.166.0 and 9 of 10 on 0.115.6,
  which flattens included routers itself, so the mutant "no flatten" changes nothing there. A mutation
  runner needs, in the same run, an unmutated control (it must pass) and an old-wording control, the
  text the change replaced (it must fail). Its "applied" line proves only that the needle occurs
  once, so a needle that drifted onto a different construct "applies" and the mutant survives for
  the wrong reason.
- **A lint's pass is its summary line, not the word PASSED.** The kit's hand-off lint covers a
  folder and prints `--- handoffs: N finding(s), M file(s) ---` and then `LINT PASSED`, and it
  prints PASSED over zero files as well: pointed at an empty project folder it reads
  `--- handoffs: 0 finding(s), 0 file(s) ---` and exits 0. A pass is 0 findings and M equal to the
  number of files you meant to lint. (The ledger lints take one file, print no count, and refuse a
  missing file with an error.)

## More ways a figure, a population or a set stood in for the whole

Each of these was true of what it examined, as above, and each was seen once, in a project that
uses the kit. The gap is between that and what it was taken to cover.

- **A number you worked out by reading a printout is a typed number.** A command shown beside a
  figure is evidence only if it was run and its output is what you wrote. A sum made in your head
  over a list of rows is typed, and so is a value copied from the wrong line of a printout that
  shows several similar values; nothing about either looks remembered, so a review passes it. Have
  the script print the one value you will quote, with its label, and copy that line.
- **A figure check reads the digits, not the words around them.** Write out the number that each
  fraction, range and "times" states, and name those phrases in the reviewer's brief, because no
  script reads them: a script held 0.349 and 0.509 and stayed green over "a third and a half of",
  which says five sixths.
- **Probe the claims that something is there as hard as the claims that something is absent.** An
  absence claim ("no row covers it") feels risky, so it gets probes and one-by-one reads, while the
  presence claims of the same document get none. A false presence claim closes a gap that is still
  open; a false absence claim reports one that is not there and costs a recheck. Say which
  population each probe covered, because one combined number hides the asymmetry.
  A folder's name is such a claim, not its content: `ls -d .cursor .agents` became "they keep host
  rules", told to the operator, while one folder held only plan files, the other only a marketplace
  file, and one of the repositories did not use the kit at all. List what the folder holds
  (`find <dir> -maxdepth 2`) and check that the repository uses the kit
  (`grep -c lemmi-ai-kit AGENTS.md`), or report that the folder is there and no more.
- **Editing the entries stales a document's own summary, and every check that walks the entries is
  blind to it.** Id uniqueness, required fields, row resolution and a backup-to-live diff all
  iterate entries; a header count, a histogram or a status table above them is prose. After any
  per-entry edit, re-derive every count and status above the entries, from the entries.
- **A claim about what was already documented is only as good as its stated corpus.** Derive the
  corpus from the project's own statement of where such notes live (the homes its instructions file
  names), not from the files you happened to open, and print the corpus size beside any share or
  novelty claim. A narrower corpus than the project's own list makes "not written down before" look
  stronger than it is.
- **"Every file the citations point at" is not "every file in the write set".** A check that starts
  from what is already known to be relevant (the files a sentence cites, the files a search matched)
  cannot ask what else lives in the directory you were told you own. When the write set is a
  directory (a skill's tree, a fixtures folder, a references folder), list it once near the end and
  ask of each file whether this change made it wrong.
- **A count with no command beside it cannot be reproduced.** Write the exact command next to every
  count: the revision, `-F` or `-E`, the path filter, the exclusions. The flags change the number:
  under `-E` a `.` matches any character, so a dotted name also matches its underscored sibling,
  where `-F` matches the literal only. A count written from a prose list of the symbols searched can
  match neither form.
- **A zero for a character is a zero for one way of writing it.** A search for the long dash itself
  found none in a component that shows two on the screen, because the source writes them `\u2014`.
  Search the character (its pattern read from a file, so that no shell layer changes it), then each
  escape form whole: `\uXXXX`, `\u{XXXX}`, `&name;`, `&#NNNN;` and `&#xHHHH;`. Only a bare name takes
  a word boundary (ignoring case, `mdash` also matched `fromDasharray`): `grep -w` on `\u2014` or
  `&mdash;` misses it where a letter follows. Print one count per form with the number of files
  searched, and say which forms you searched. Do not build the sweep from the visible phrases: four of
  them matched 10 of 11 lines, because code puts one of the texts together.
- **A count that mixes two kinds says nothing about either, so report each kind apart.** What a text's
  printed steps do is one, what its reader is likely to do next another: together they read as 47 leaks
  where the printed steps made 10. A value that is present is one, a value that a program acts on another:
  of 15 frontmatter values left in one copy, 13 were live for one YAML parser and 2 for none.
- **A claim about another skill is checked in its text and by running it, not from a reading of its
  prose.** Three review rounds each found claims about other skills written from their prose, not
  their code. Before you write what another skill writes, reads or classifies, grep that skill for
  the file's name, run its script on a planted layout and cite the line; re-derive a fact about the
  kit's own workflows or skills from the committed text, `git show HEAD:<path>`, at the moment you
  write it (a plan written from
  memory said a workflow has two approval gates when it has one). A git count has the same gap: run
  it from the repository root, or with `git -C <root>`, and print its scan surface
  (`git ls-files .specs` run inside `.specs/` found no tracked spec file; from the root the count was
  21 by `git ls-files` and by `git ls-tree`).

## Claims that outran their evidence

- **A measured runtime behaviour holds for the versions it was measured on.** State them, and
  measure every supported version that is installed before a comment, a changelog line or a test
  docstring says it: `chr(0x80000000)` raises OverflowError on 3.11 and 3.12 and ValueError on 3.13.
  Measure the oldest release the text's readers may run too, in a throwaway environment
  (`uv tool run --from 'pytest==8.3.*' pytest`), or write that older ones were not measured: the
  pytest option `strict_xfail` passed every probe on 9.1.1, and 8.3 only warns about it, so a fixed
  defect stays green. Choose the form that holds on every version or name the exception, and fire
  the probe again when a ruling rewords the sentence. For a tool with no package, build the old
  release from its source archive, checksum checked, in a scratch folder: a script that imitates it
  serves only the test suite. An environment made by copying an old release's files over a newer
  install runs the newer install's dependencies: label it so in every result.
- **A quoted timing names what its clock covered, with the worst state measured beside it.** A
  runbook gave 80 to 87 s for a data fix's seven commands at a million orders; the clock had started
  before the test harness copied its database (27 s), and the commands took 53 to 58 s. The rollback
  was quoted at 16 s a command, its fresh state; after three rolled-back attempts, with no vacuum, the
  same command took 26 s of a 30 s timeout. A retry of the fix was called "as fast as the first" and
  had never been timed at that size. In a runbook, a commit message or a status line, name what was
  timed (one command, all of them, a boot, a copy), and measure a claim about a retry or a concurrent
  start or hedge it ("can be slower"). Every builder's gate had passed, because the errors sat in the
  records: give the reviewer the log each figure cites and ask it to recompute the figure.
- **When a record states a verdict, name who gave it in the first line written** ("the run's own
  reader judged ..."): summaries copy that line, not its source, and one record's reader was later
  quoted as an independent judge.
- **When a change adds a check and its reason is a count, run the built check over the same evidence
  before the count goes into an entry.** A search counts a name, and the sentence claims a property:
  counts of citations of `AGENTS.md` were written up as citations of paths that two trees share, and
  the check found 0 of those in two of five plans.
- **Where the unit of a limit is not settled, a measurement gives both readings.** A cap of 4 agents a
  wave and a bar of 4 a run gave one run that kept the rule two verdicts, since the rule's own two
  waves, with a pilot, a writer and a critic, allow 11 agents (1 + 4 + 4 + 1 + 1). Print the figure in
  both units, say which limit each one meets, and leave the choice to the owner of the limit, never to
  the reading that passes.
- **A summary of several commits generalises one commit's proof.** Before handing over a pull
  request text or a changelog entry, read each "every", "each", "both" and "any" against the commits
  and cases it covers, one at a time, and write a per-commit proof as per-commit sentences: readers
  corrected five such sentences in two texts.
- **A known limit is a claim.** At the tip, plant the stated shape and a neighbour one blank line,
  column or place away, and try any remedy it names on that gap: three limits took four corrections,
  because each plant met the condition that the sentence left out. When a fix resolves a limit, keep
  what it did not reach as a limit of its own. Fire a limit again before you copy it into another page,
  since a later commit may have closed it, and read what it implies ("not yet run on Windows" says that
  it ran elsewhere). Name each plant after the sentence it fires, so that
  a clause with no plant shows. For "X keeps Y out", plant the kind nearest to what X lets in; for
  "a check skips Z", first search the tree for a real Z and run the check on it, then plant Z in
  every spelling the rule accepts (`-c`, `-mjson.tool`, `-Im`); for a rule over a collection, the
  empty one.
- **Rate a non-regular-file hazard (a FIFO, a device or a socket in a file's place) by what can
  deliver one:** a local process (a FIFO, a socket), a commit (git stores no FIFO, but a committed
  symlink can point at a device), or nothing (an ignored path the kit writes itself). Count the
  path's readers too: a tracked file that many readers share needs one shared safe-read helper, not
  a guard in one command, and a hazard only a local user can create, with an interruptible effect,
  is Minor.
- **Two measured cases that differ in more than one factor credit none of them.** Name every factor
  that differs beside the figures, or give the figures alone, and before you write "where X" check
  that X's own size can explain the gap: a cap on returns was credited with a threefold gap that the
  uncapped returns were too small to explain. When you correct one measured figure of a sentence,
  measure its other figures again on the same input, or drop them.
- **A range from a few runs reads as a property of the change, and the next run contradicts it,**
  because on a loaded machine the runs differ by more than the effect. Report a timing check that
  passes as "within the N ms limit" with the number of sets, keep the values of each set in the log,
  and quote no range in a changelog, a hand-over or a pull request body: 3 sets gave -0.5 to +0.7 ms,
  and a reviewer's 6 on the same machine -0.3 to +1.9 ms, against a limit of 3 ms; the verdict held
  and the range did not. Where a page does sum up measured results with a range (a README), each run's
  own figure stands beside it, so that the reader sees how many runs it rests on and which gave each
  end.
