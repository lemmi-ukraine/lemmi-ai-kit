# Delta mode: the old pins, what moved, and which rows are judged again

Delta mode answers one question: since the old analysis, what changed in the source and in the
target, and which verdicts move because of it. It re-judges only what moved, so its cost follows
the size of the change, not the size of the source. Every command below reads; none writes outside
the new run's folder, and none runs the source. It has three forms, by where the old pin comes from:
an old run folder of this pack, a report written by hand, or the source's release tags (section 7).

## 0. The new run folder

Hosted by `prior-art-review`, its phase 1 makes the folder. Alone, make it the same way before
anything else: `<run root>/<slug>/<YYYY-MM-DD>-<mode>/`, the mode `delta` (`releases` for a release
window), the run root `.specs/` when git ignores it or no repository holds the folder and
`.prior-art/` otherwise, as prior-art-review's SKILL.md, "The run folder", chooses it; a new folder,
never the old run's, with `scope.md` and `CHECKPOINT.md` as prior-art-review's
[run-protocol.md](../../prior-art-review/references/run-protocol.md) gives them, the source acquired
and pinned as [source-kinds.md](../../practice-inventory/references/source-kinds.md) says, the target
pinned and indexed as [target-index.md](../../practice-fit/references/target-index.md) says.

## 1. Reading the old pins

The pin forms are those of the catalogue ([catalogue-format.md](../../practice-fit/references/catalogue-format.md)):
a commit of 7 to 40 hex characters; `snapshot:sha256:<12 hex>` for a harness or a team's
configuration (always a copy, git repository or not); `fetched:<YYYY-MM-DD> sha256:<12 hex>` for a
text source.

- **A run folder of this pack.** Take `Source pin` and `Target pin` from the old `catalogue.md`'s
  `Field | Value` table: the rows were judged at those. Read the same two in the old `scope.md`,
  comparing the pins themselves: a `scope.md` cell's text up to its first `;` (its `Target pin`
  cell adds the last fetch time after one). If the two files disagree, record both and stop: which
  pin the rows rest on is the old run's fact, and guessing it makes every later figure wrong.
- **A report written by hand** (an analysis made before this pack). Find the lines that state the
  source commit and the target commit, usually in a method, provenance or limits section, and quote
  each with its path and line in the new `scope.md`. Where the report names more than one commit for
  a side, ask the owner which one the findings were read at. Turn the report's suggestions into a
  reference list in the format of [scoring.md](scoring.md), section 1, `rescan/reference.md`: in delta
  mode it is the "known before" list of section 4, and the same file serves a later score.
- **Release tags**: section 7.
- **Neither gives both pins**: the delta cannot be measured. Say so in the run's checkpoint, change
  nothing in the old folder or report, and offer a fresh run.

## 2. The source's changes between the pins

**A repository.** The clone holds full history (no `--depth`), made as
[source-kinds.md](../../practice-inventory/references/source-kinds.md) says. Run, in order:

```bash
git -C "<clone>" rev-parse --is-shallow-repository      # must print false; true means unread, not missing
git -C "<clone>" cat-file -e "<old pin>^{commit}"       # non-zero exit: the old pin is gone (stop)
git -C "<clone>" merge-base --is-ancestor "<old pin>" "<new pin>"   # exit 0: an ancestor; 1: not (the host reports it)
git -C "<clone>" rev-list --count "<old pin>..<new pin>"
git -C "<clone>" log --format='%h %ad %s' --date=short "<old pin>..<new pin>" > "<tmp>/log.txt"   # scanned, then read
git -C "<clone>" diff --name-status -M "<old pin>" "<new pin>"
```

- A shallow clone makes the old pin look missing for the wrong reason: fetch the history, then
  check again.
- An old pin that is not an ancestor of the new one (a rewritten history) still has a valid diff,
  but its log range misleads: use the diff, and say in `delta.md` that the history was rewritten.
- Commit messages in the log are the source's own record of why things changed; a change whose
  message names a revert, a removal or a fix is a lesson the source learned, for the area readers.

**A harness or a team's configuration** (always a copy, git repository or not). Compare the new
run's `harness-files.sha256`, each file with its SHA-256 digest, against the old run folder's, if it
holds one whose own digest (`shasum -a 256`) starts with the old pin's 12 characters: added, removed
and changed files follow from the two lists. A file the new copy skipped (a link, a file in a git
folder: `<tmp>/lists/<scope>/skipped.txt`) is unread, not removed. If either list is missing (a resume
deletes the new run's when the folder changed), or the old one is not the old pin's, which files
changed cannot be told: every file an old row cites is read again,
and `delta.md` says the delta was taken per row, not per file.

**A text source.** Fetch it again and compare the digest. Equal: nothing changed. Different: the old
text was not kept (only its digest), so the whole text is read again and every row of it is
re-judged.

**Scan before reading.** Before any changed or added file is read, by the coordinator or an agent,
run practice-inventory's hidden-text scan over the source at the new pin (its whole clone, harness
copy or fetched text), with the command and exit codes its SKILL.md gives in its scan step, its
`--hits-file` in the temporary folder (`<tmp>/scan-hits.txt`). The scan prints at most 20 hits for
one path, and rewrites the named file on every run with this run's hits, all of them (empty when
there are none): record its path in `scope.md` and read every hit from it, never only the printed
ones. A hit line is `<path>:<line>:<column> U+XXXX <NAME>`, the name `<control>` for a control
character (an escape U+001B, a carriage return U+000D in mid-line, a backspace U+0008), which hides
text only in a terminal: read that line with a file tool, never by printing it. A tag character
that stands for an ASCII character prints as `U+E00xx TAG CHARACTER`, never which one. Hits and skipped
files go into the new `scope.md`. A scan that could not finish leaves the changed files
unread and listed so; they are never read unscanned. Text that git holds outside the files (the log
between the pins, tag names and tag messages) is written into files in the temporary folder, as the
`log.txt` line above and section 7 do, and scanned the same way before anyone reads it.

**By area.** Give each changed path the letter of the old run's `map.md` area that holds it. A path
no area holds reads `unmapped` only until it is placed, before any reader starts: in the map's one
area when it has only one, else in one new area with the next free letter after the map's last,
which takes them all (`added since the old pin`); its letter goes into the Area cell and the new area
into this run's `map.md`, as prior-art-review's run-protocol.md, phase 3, says. From a report or in
a release window there is no old `map.md`: the pilot maps the changed files into areas first, and
its new `map.md` gives them. Readers start only when every row's Area equals one of `map.md`'s
letters exactly; the gate of that phase checks it and stops the run with each row that does not (a
blank cell, a letter the map lacks, `unmapped`). Write `rescan/source-changes.md`:

```markdown
| Path | Change | Area | Old rows citing it |
|---|---|---|---|
| hooks/pre_commit.py | changed | B | B.04, B.11 |
| docs/new-guide.md | added | E | |
```

(E is the new area, after the old map's A to D.)

`Change` is one of `added`, `changed`, `removed`, `renamed` (with `old -> new` in the path cell),
taken from the diff's status letters. "Old rows citing it" stays empty when there are no old rows.
Derive the counts per area from this table by command when `delta.md` is written; never type them.

## 3. The target's changes between the pins

```bash
git -C <target> diff --name-status -M <old target pin> <new target pin>
```

When either target pin is a snapshot (an installed kit, a plain folder), this command cannot compare
the two, and no run keeps a target's file list. Equal pins: no file changed. Otherwise which files
changed cannot be told: write every target path that an old row's Kit evidence cites into
`rescan/target-changes.md` as `changed`, so that rules 2 and 4 of section 4 select those rows, and say
in `delta.md`, under Not compared, that the target was not compared file by file.

Then the work in flight: build the new list as `practice-fit`'s
[target-index.md](../../practice-fit/references/target-index.md) says, and set it beside the old
`scope.md`'s list. A branch or pull request that merged, closed or started, and a spec or task that
opened or closed, is a change. Write `rescan/target-changes.md`:

```markdown
| Path or ref | Change | Old rows citing it |
|---|---|---|
| skills/review/SKILL.md | changed | A.02, C.07 |
| branch:feature/example | merged | D.03 |
```

## 4. Which rows are judged again

**From an old run folder.** A row of the old catalogue is re-judged when at least one of these
holds:

1. a path in its Source evidence is `changed`, `removed` or `renamed`, or the text source's digest
   moved;
2. a path in its Kit evidence is `changed`, `removed` or `renamed`;
3. its Kit evidence names a `pr:`, `branch:` or `spec:` whose state changed;
4. its kit status is `absent` and a search of its `searched:` phrasings at the new target pin finds
   a hit, or its kit status is `partial` and the target changed in the files its Kit evidence cites
   or in the folders that hold them. Run every such search: the target may have built the practice
   since, and an `absent` row has no path that a diff could show moving;
5. its action is `defer` or `reject` and its Reopen trigger is met, read against the two change
   lists and the target index at the new pins, or cannot be decided from them (a trigger about an
   outside event, or about a file the row does not cite). The latter is selected with "trigger not
   decidable" in its Why cell: the trigger is the row's own record of when it becomes relevant.

A `commit:`, `issue:` or `pr:` citation in Source evidence names a fixed record and does not move.
A row that meets none of the five keeps its old verdict: it is counted, not listed. The selected
and the kept rows add up to the old row count; check that sum before re-judging.

**From a report written by hand.** A report holds no evidence cells to re-check, so its items cannot
be told apart by whether their evidence moved, and they are not re-judged one by one. Instead:

1. the source's changes between the report's pins are listed as section 2 says, and the target's
   as section 3 says, with "Old rows citing it" empty;
2. the pilot maps the changed files into areas, and the area readers judge those areas fresh at the
   new pins, as a first run would: rows only for mechanisms the change added or changed, a mechanism
   it removed as a lesson with its `commit:` citation;
3. the report's items are the "known before" list: a new row that restates one is still judged on
   its own evidence, and its `delta.md` row's Why cell starts `known before: <ref id>`, so the plan
   shows it as a repeat of a decided item, not as a new idea; it is proposed again only with a reason
   the report did not have;
4. `delta.md`'s "Not compared" says that the report's items whose files did not change were not
   re-checked.

**New mechanisms.** Added files, and changed files that no old row cites, are inventoried with
`practice-inventory`. A new row's id continues its area's numbering after the highest old id (A.48
after A.47); a new area takes the next free letter. A new row whose mechanism was already there at
the old pin, which the old run missed, is still `new`, and its Why cell opens `missed at the old
pin: <path>:<lines>`, read at the old pin as section 6 says, so a reader of this file does not take
it for an addition. Where the old content was not kept (a harness, a team's configuration, a text),
the cell opens `old pin: not kept`, or `old pin: no file` when section 2's two file lists show the
cited file as added.

**Moved lines.** A changed file's cited line may hold something else now. Re-read the mechanism at
the new pin and cite it there; never carry an old line number into the new catalogue.

## 5. What the new run folder holds

- `catalogue.md`: the re-judged rows (whether their verdict moved or held) and the new rows, with
  the new pins in the header, checked with `check_catalogue.py --stage verdicts` (and `--plan` once
  the plan exists). Rows that were not re-judged stay only in the old run, so the checker's coverage
  rule reads this rescan's planning rows and no others.
- `plan.md`: written by `extension-plan` for that catalogue's planning rows; its Method and limits
  section names the old plan, because the unchanged suggestions still live there.
- `delta.md`, in the format below.
- `rescan/source-changes.md` and `rescan/target-changes.md`, from sections 2 and 3.

## 6. The `delta.md` format

```markdown
# Delta: <slug>

| Field | Value |
|---|---|
| Old run | <old run folder or report, relative to the project root; or "none: release window"> |
| Source | <repository, harness or text>: <locator> |
| Source pins | <old pin> -> <new pin> |
| Source history | <commits between the pins, or "rewritten: old pin not an ancestor", or "per row: no file list kept"> |
| Target | <locator> (<packs or "all">) |
| Target pins | <old pin> -> <new pin>; one pin in a release window |
| Old rows | <n> |
| Re-judged | <n> (verdict moved <n>, held <n>) |
| Kept, evidence did not move | <n> |
| New rows | <n> |
| Removed rows | <n> |

## Rows

| Id | Change | Old kit status | Old action | New kit status | New action | Evidence that moved | Why |
|---|---|---|---|---|---|---|---|
| A.03 | changed | absent | adapt | have | keep | kit: skills/review/SKILL.md | the target added the same check since the old pin, read at the cited line; covers: skills/review/SKILL.md:40-52 the staged diff the source's check reads |
| B.04 | changed | partial | adapt | partial | adapt | source: hooks/pre_commit.py | the hook was refactored; the mechanism and the gap are the same, so the verdict holds |
| B.12 | new | | | absent | measure | source: hooks/post_merge.py | added after the old pin; no test shows it in use |
| C.02 | removed | partial | adapt | | | source: lib/cache.py | the source deleted the mechanism; its commit message says why |

## Source changes by area

| Area | Added | Changed | Removed | Renamed |
|---|---|---|---|---|

## Not compared

<unread surfaces, a history that could not be fetched, a file list that was not kept, an area left
unread after two stops, a report's items whose files did not change; or "nothing">
```

`Change` values, the same in every form (`added` is the file-change table's value, never a row's):
`new` (a mechanism the old pin did not have; from an old run folder, one no old row has, section
4's "New mechanisms"), `changed` (from an old run folder: section 4 selected
it, so it was judged again, the old and new verdicts side by side showing whether the verdict moved
or held; from a report or in a release window: the mechanism existed at the old pin and changed
since), `removed` (the source no longer has it). From a report and in a release window, where every
row is judged fresh, a removed mechanism is a lesson: its Id is `lesson <n>` from its area file
(`lesson <area letter> <n>` when two areas have that number) and its verdict cells are empty; the
old columns are empty, `Old rows` is the report's item count (0 in a release window), and
`Re-judged` and `Kept` read 0.

**New or changed, from a report or in a release window, where no old row decides it.** The rule is
about the mechanism, read at the old pin, never about the share of lines the change added:

- `new`: the mechanism did not exist at the old pin. Its file was not there
  (`git -C "<clone>" cat-file -e "<old pin>:<path>"` exits non-zero), or the file was there and held
  nothing that does what the row describes (`git -C "<clone>" show "<old pin>:<path>"`, read).
- `changed`: the mechanism existed at the old pin, and its behaviour or its files changed since: a
  rewrite, a fix, a removed or added step, or a move to another file with the behaviour kept.

The Why cell opens with what that reading found, so a reviewer can repeat it: `old pin: no file`,
`old pin: <path> holds no <mechanism>`, or `old pin: <path>:<lines>`, the lines that did it then.
One of each, in a release window: the row for the hook in `hooks/post_merge.py` is `new`, because
the window added that file and no other file ran a hook after a merge (`old pin: no file`); the row
for the pre-commit hook is `changed`, because it existed at the old pin in `hooks/pre_commit.py` and
the window refactored it (`old pin: hooks/pre_commit.py:12-40`). So a new function in a file that
existed is `new`, and a mechanism moved whole into a new file is `changed`.

The rows above are a synthetic example; every value in a real `delta.md` comes from the change lists
and the re-judged catalogue. A row whose new kit status is `have` or `better` ends its Why with the
`covers:` clause of its catalogue row, copied as written there (practice-fit's
[catalogue-format.md](../../practice-fit/references/catalogue-format.md)).

## 7. A release window

A delta with no earlier run, for `prior-art-review --releases <N>` (the latest N releases of a
repository): its old pin comes from the tags. A harness or a text source has no releases: the run
stops. The window and its releases are shown in the phase-1 reply before any agent starts. The
skill's `scripts/test_release_window.py` runs this section's commands on scratch repositories, one
case for each shape below.

1. **The default branch.** In the full clone (a shallow clone is fetched in full first; a history
   that still cannot be read stops the run, saying the window cannot be measured, never that there
   are no releases), the first of these that names a branch that resolves is the default branch, and
   `scope.md` says which one it was:

   ```bash
   git -C "<clone>" rev-parse --is-shallow-repository                # must print false
   git -C "<clone>" symbolic-ref --short refs/remotes/origin/HEAD    # the remote's default branch
   git -C "<clone>" symbolic-ref --short HEAD                        # else the branch the clone checked out
   git -C "<clone>" rev-parse --verify --quiet "<name>^{commit}"     # each name above must resolve; else
                                                                   # origin/HEAD, main, origin/main,
                                                                   # master, origin/master, in that order
   ```

   `symbolic-ref --short HEAD` also prints a branch with no commit yet (a copy made by `git init` and
   `git fetch`), so a name counts only once `rev-parse` resolves it. None resolves: stop, saying the
   window cannot be measured because the default branch cannot be read, never that there are no
   releases. A name from the fallback list is a guess, not the remote's word: the phase-1 reply names
   the branch and says it was guessed, for the engineer to confirm or correct before any agent starts.
2. **Tags, then releases.** List every tag first and resolve each; a tag whose commit does not
   resolve (a tag on a tree or a blob) is listed in `scope.md` and left out. `--merged` drops such a
   tag without a word, so it never runs first:

   ```bash
   git -C "<clone>" tag > "<tmp>/tags.txt"                             # every tag; scanned, then read
   git -C "<clone>" rev-parse --verify --quiet "<tag>^{commit}"      # exit 1: listed and left out
   git -C "<clone>" log --date-order --simplify-by-decoration --decorate-refs=refs/tags/ \
     --format='%H %ct %cI %D' "<default branch>" > "<tmp>/tagged.txt"  # keep the lines holding "tag: "
   git -C "<clone>" tag --no-merged "<default branch>"                 # the tags cut from other branches
   git -C "<clone>" tag -l --format='%(refname:short) %(creatordate:iso-strict)' "<tag>"
   git -C "<clone>" cat-file -t "<tag>"                              # tag: annotated; commit: lightweight
   ```

   Both files are scanned for hidden text, as section 2 says, before anyone reads them. Each line of
   `tagged.txt` that holds `tag: ` is one commit the default branch reaches, with its commit time in
   seconds, the same time readable, and every tag on it, newest commit first; a line without `tag: `
   (the first commit and merge commits are printed so) is dropped. A tag reads as a version after an
   optional `v`: two or three numeric parts (`1.4`, `v1.4.2`; `1.4` counts as `1.4.0`); one with a
   pre-release suffix (`-rc.1`, `-beta`, `-preview.1`) counts only when the engineer named
   pre-releases.

   **A release is a commit**: a line holding at least one tag that counts as a version. Several such
   tags on one commit are one release, named by the highest version with the `v` dropped (`v1.4.0`
   and `1.4.0` on one commit are the release `1.4.0`). Two tags of one version on different commits:
   the later commit (by commit time) is that version's release, and the tag on the other commit does
   not count; it is listed in `scope.md` and in the plan's Method and limits. Releases are ordered
   by commit time, newest first, ties by version, higher first, comparing the seconds, never the
   readable times, whose zones differ; never by `git tag --sort=-v:refname`, which orders by the
   prefix as well (run on this kit's own tags it listed `v0.1.0-preview.1` above `1.3.0`).
   `scope.md` lists the version order beside the date order; where the two disagree inside the
   window, say so there and in the phase-1 reply, and the check of step 3 decides whether the run
   goes on. A tag's own date, its `creatordate` (the tagger
   date of an annotated tag, the committer date of a lightweight one), is listed beside its release.

   Worked case (synthetic): `1.3.0` on commit a; annotated `v1.4.0` and lightweight `1.4.0` both on
   commit b; `1.5.0` on commit c. The releases are `1.5.0` (c), `1.4.0` (b, both tags listed), `1.3.0`
   (a). `--releases 1` gives old pin b, new pin c; `--releases 2` gives old pin a, new pin c, and the
   Releases table holds `1.5.0` and `1.4.0`. Counting each tag as a release instead would put
   `v1.4.0` and `1.4.0` in two places: with only a and b tagged, `--releases 1` gives a window from b
   to b with no change in it, and with c added `--releases 2` starts at b and loses `1.4.0`'s changes.
3. **The window.** New pin: the newest release's commit. Old pin: the commit of the release N places
   older, the newest counted as 0, so the window holds exactly the N newest releases. Check that it
   does before the window is shown:

   ```bash
   git -C "<clone>" merge-base --is-ancestor "<old pin>" "<new pin>"     # exit 1: the scope question
   git -C "<clone>" tag --merged "<new pin>" --no-merged "<old pin>" > "<tmp>/window-tags.txt"
   git -C "<clone>" log --first-parent --simplify-by-decoration --decorate-refs=refs/tags/ \
     --format='%H %ct %cI %D' "<default branch>" > "<tmp>/first-parent.txt"
   ```

   Both files are scanned for hidden text, as section 2 says, before anyone reads them. The window
   holds what it claims when the first command exits 0 and the releases that `window-tags.txt`
   names (a release is named by any of its tags) are exactly the window's N. Passed or failed,
   `scope.md` records, beside the releases, the check in one line, so a check that found nothing
   reads apart from one that did not run, for example `window check: old pin an ancestor: yes;
   window-tags.txt names the window's 2 releases and no other; ties: none`. A failed check writes
   `no` for the ancestor, the releases `window-tags.txt` names beside the window's, or the window's
   it does not name; two releases of one commit time among the window's, the old pin's and the next
   older one's (a tie there decides the old pin) write `ties: <release> = <release> at <seconds>`,
   the higher version first. When the check fails, a release was
   tagged out of commit order: a maintenance release merged forward into the default branch after a
   newer mainline release is the newest by commit time, and the window would run backwards, listing
   the mainline's newer files as removed; one merged earlier, as the old pin, makes the window hold
   releases it does not list. Then the run asks the one scope question, never reading the window as
   a rewritten history: the releases in date order, in version order and in first-parent order (the
   lines of `first-parent.txt` that hold `tag: `, which leave out a release merged in from another
   branch) side by side, and the engineer picks the window's two releases; `scope.md` records the
   three orders and the choice. The picked pair goes through this step's commands again before any
   agent starts: its old pin must be an ancestor of its new pin (else the question is asked again),
   and the window's releases are then the releases its `window-tags.txt` names (never the N newest
   by date), N their count, ordered as step 2 orders them. The run's `Source pin` is the new pin; the
   catalogue's optional header field `Source window` reads `<old release> (<old pin>) -> <new
   release> (<new pin>), <N> releases`, each release by its name as step 2 gives it (`1.4.0`, not
   its tag `v1.4.0`); `scope.md` lists the N releases with name, every tag on it, date and commit.

   **A newer release cut from another branch.** A version tag that step 2's `--no-merged` command
   printed and that is newer than the window's newest release is outside the window. Say so in the
   phase-1 reply and list that branch's commits up to the tag: step 4 names such releases only when
   the default branch holds too few, so otherwise the report looks complete without the newest one.
   Cite what stands only on that branch by its commit (`commit:<hex>`), never by a line, because the
   plan check reads each line at the pin.
4. **Too few, off the branch, or no version.** The window never uses a commit the default branch
   does not reach. The three cases do not overlap; which one holds follows from `tagged.txt`:
   - **At least one release, but fewer than N+1 (M of them)**: the one scope question lists every
     release tag of the clone, marks those `--no-merged` prints (releases cut from branches), and
     offers the M-1 releases between the M reachable ones (only when M is at least 2; the old pin is
     then the oldest reachable release's commit) or a cold scan at the newest reachable release.
   - **Tags on the default branch, but no release** (no tag counts as a version, or every one is a
     pre-release the engineer did not name): the one scope question shows the newest tags by date
     and asks which of them name releases; the answer gives the releases, and too few is answered
     as above.
   - **No tag at all on the default branch** (no line of `tagged.txt` holds `tag: `): stop and offer
     a cold scan.
5. **Release notes.** An annotated tag's message, `git -C "<clone>" tag -l --format='%(contents)'
   "<tag>" > "<tmp>/notes-<release>.txt"`, written to a file and scanned for hidden text, as section 2
   says, before anyone reads it; a lightweight tag has none, and the same command then prints its
   commit's message, which is not release notes (on this kit's own lightweight tags it printed a
   merge subject). Then the changelog and release-note files the window changed. A hosted release
   page is read only on the engineer's word, saved to the temporary folder and scanned before any
   agent reads it.
6. **The changes.** Section 2's repository commands between the old and the new pin, into
   `rescan/source-changes.md`, with the pilot's new `map.md` giving the areas. Sections 3 and 4 do
   not apply: there are no old rows. The area readers write rows only for mechanisms the window added
   or changed, each citing the window commit that did it (step 7 credits the row by it); a mechanism
   it removed is a lesson with its `commit:` citation.
7. **`delta.md`, release-window form.** The section 6 format with `Old run` `none: release window`,
   `Target pins` one pin, `Old rows`, `Re-judged` and `Kept` 0, Change `new`, `changed` or
   `removed` (a removed mechanism's Id `lesson <n>`), and one more section:

   ```markdown
   ## Releases

   | Release | Date | Commit | Notes read from | Rows |
   |---|---|---|---|---|
   | 2.4.0 | 2026-03-02 | 4e5f6a7 | tag message; CHANGELOG.md | A.02, B.05 |
   ```

   Rows are the ids credited to the release by a commit their Source evidence cites
   (`commit:<hex>`): catalogue ids, and a removed mechanism's lesson id as `## Rows` writes it,
   credited the same way.
   Read each cited commit with these two commands; the second prints tag names, which are
   `tags.txt`'s, scanned in step 2:

   ```bash
   git -C "<clone>" rev-parse --verify --quiet "<cited commit>^{commit}"  # exit 1: credits nothing
   git -C "<clone>" tag --contains "<cited commit>^{commit}"              # the tags that hold it
   ```

   A commit that a tag of the old pin's release holds came before the window and credits nothing.
   Any other tag that names no window release (not a version, a pre-release not named, a tag step 2
   set aside, a release outside the window) is ignored, and a commit no window release holds
   credits nothing. Any other commit is credited to the oldest window release that one of its tags
   holds: the one whose line stands lowest in `tagged.txt`, whatever the dates say, because
   `--date-order` prints no commit above one that descends from it, while a commit can be dated
   before its parent. So a maintenance release cut from an older one keeps its own commits, and the
   newest release is never credited with a commit an older one of the window holds. (A release
   outside the window, such as one cut from a branch never merged, may have shipped it before.) A row
   is credited once to each release that is the oldest to hold one of its commits. A row none of
   whose commits is credited (none cited, none in the window, or none that resolves) goes on one line
   under the table, `Not credited: <ids>` (or `Not credited: none`), and in the plan a block that
   holds such a row says `release not credited: <ids>` beside the releases it names, so the block is
   not read as adding nothing elsewhere. Release is the release's name, Date its commit date. Every
   count is derived by command, never typed.
