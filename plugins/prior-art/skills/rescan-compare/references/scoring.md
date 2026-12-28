# Score mode: inputs, blindness, matching, judging and the scorer

Score mode measures an analysis against an earlier one of the same source. It keeps three things
apart that a single "how many old findings did it reproduce" number mixes up: what the new run found
of what the owner confirmed (recall), whether its new findings hold (blind precision), and how large
the pool both runs drew from may be (a rough bound). The earlier analysis is an incomplete pool: a
new finding it lacks is unjudged, not false, and recall against it overstates how complete either
run is.

## 1. The input files (this file owns the contract)

All inputs are markdown files in the new run's `rescan/` folder, one table each at the margin, found
by its exact header. Other text in the file is ignored, and so is a table in a fenced block at the
margin, or a table with a header of its own (one that holds half or fewer of the file's header
columns); a table line outside its table, a second table with the file's header, a table whose
header holds more than half of its columns, such a table or a row of its width in a list item, an
indented block, a block quote or an HTML comment, and any other line of two or more `|` that no table
and no fenced block at the margin holds, is a problem (section 7), because a row read nowhere would
change a figure in silence.

| File | Header | Rules |
|---|---|---|
| reference list | `\| Ref \| Title \| Confirmed \|` | Ref unique; Confirmed `yes` (built, in full or in part), `no` (suggested, not decided), `rejected` (owner decided against it, or closed it after measuring) |
| new findings | `\| New \| Title \|` | New unique |
| mapping | `\| New \| Ref \|` | every New id once; Ref a list separated by `, `, or `-` for none |
| judgments | `\| Item \| Verdict \|` | Verdict `valid`, `invalid` or `unsure`; below the table, one line `<Item>: <reason>` per judged item, the planted one among them (section 6) |
| key | `\| Item \| New \|` | New a new-finding id or `CONTROL`, exactly one `CONTROL` row |
| inputs (optional) | `\| Ref \| Input \|` | Ref an item marked `yes`, once; Input what the item rests on that the blind run does not get, never empty |

- Files: `rescan/reference.md`, `rescan/new.md`, `rescan/mapping.md`, `rescan/judgments.md`,
  `rescan/key.md`, the optional `rescan/inputs.md`, which the scorer finds by itself beside the
  reference list, and the sheet the judge reads, `rescan/sheet.md` (section 6).
- An id is never empty and holds no comma, which the mapping's lists split on. `-` is the mapping's
  mark for none and `CONTROL` the key's mark for the planted finding; neither is an id.
- A cell holds no line break; a `|` inside a cell is written `\|`, and the scorer reads `\|` as part
  of the cell, as GitHub-flavoured Markdown does.
- **Confirmed marks come from records, and the owner confirms them.** The default rule, until the
  owner sets another: an item built in full or in part (a commit, a merged or open pull request) is
  `yes`; an item closed at a gate, deferred or parked by a ruling, or dropped after a measurement is
  `rejected`, and such a ruling outranks a spec written for the item that was never built; every
  other item is `no`. When the records do not settle an item, mark it `no`: a wrong `yes` inflates
  the headline figure. With no item marked `no`, recall over `yes` and `no` repeats the headline;
  say so in `score.md`.
- **Reference ids** are written `<old slug>#<id>` (for example `example-tool-lessons#S07`), so the
  contamination search in section 3 cannot hit a short id by chance.
- **What the old analysis examined and rejected** (a report's list of practices it looked at and
  turned down) joins the list as `rejected` rows, ids `<old slug>#X1` and on: a new finding that
  proposes one again is then counted in "rejected items matched", not judged blind as new.
- **Every target the old analysis read.** Like for like needs them all at their old pins. An item
  that needs a target the new run did not read is left out of the list and named in `score.md` with
  its reason, never counted as a miss.
- **Every other input the old analysis read**: issue and pull-request threads, hosted pages,
  projects that use the target. Before the blind run starts, list each in `score-scope.md`, say
  whether the run will get it (by default it gets the source's clone or copy, the target export and
  the work-in-flight file, nothing else), and name the items that rest only on what it will not get. In
  doubt, count an item as reachable: each one listed that the run then misses raises the figure.
  Write the `yes` items among them to `inputs.md`, beside the reference list, one row an item, the
  Input cell naming everything out of the run's reach that the item rests on. They stay in the
  reference list too: the headline counts them as before, and the scorer prints recall over the
  other `yes` items on the line below it (section 7). A pass mark is set on the headline, never on
  that second figure. With no such item, write no file.
- **`inputs.md` counts only when it is older than the run.** Its writer knows the old findings, and
  once the misses are known, any of them can be called out of reach. After the run closed, print the
  file's last change where it was written, `date -u -r <inputs.md> +%FT%TZ` (macOS and Linux), and
  set it beside the Started time of phase 1 in the run's `CHECKPOINT.md`. Earlier: copy the file to
  `rescan/inputs.md`, and give both times in the Limits row of `score.md`. Not earlier (a row added
  or changed after the start makes it so), or one of the times cannot be read: keep the file out of
  `rescan/`, so that the scorer prints the headline alone, work out no reachable figure by hand, and
  say why in `score.md`; the list can serve the next blind run, when it is in place before that one
  starts. A problem or a cannot-measure line that the scorer prints for the copy is repaired there
  from what `score-scope.md` says, when that file's last change is earlier than the start too, and
  `score.md` names the repair; no item joins the list that way. The two times catch an honest slip,
  not a forged date.
- **The old analysis's start**, `<start>` below, in seconds since 1970, comes from a record that a
  later edit or copy cannot move: the earliest of the start the old run recorded in its own log (the
  Started cell of phase 1 in `CHECKPOINT.md`'s Phase times), the first commit time of any of its
  files, and the earliest time its text gives for its own work (started, read or written), never the
  date of a release, a commit or a document it cites. A file's birth time is no such record: an edit
  that replaces the file, or a copy, resets it. A record that gives only a date counts as that
  date's 00:00:00 UTC, which errs toward an earlier pin. With no such record, the score stops before
  the export: no blind run is started, and `score-scope.md` says why.
- **The old target pin** is the commit the old analysis records as read; a tag it records is the
  commit that tag names. A date, a branch, or a version that a manifest carries from commit to
  commit is not a pin: the newest of the commits it spans may already hold an item built from the
  analysis. Given only those, the pin is the main branch's commit at `<start>`,
  `git -C <target> log -1 --first-parent --format=%H --before=@<start> origin/<main branch>`
  (`<main branch>` alone where the checkout has no `origin`; `--first-parent` keeps out a side
  branch's commit merged later), and the Limits row of `score.md` names the date used and the pin as
  chosen.
- **An item the old target pin already holds** leaves the list before the export goes out, named
  with that reason in `score-scope.md`, and in `score.md` once the run has closed. Decide it by
  content, never by ancestry, which a squash or rebase merge hides: search the pin for the item's
  own symbols or words, `git -C <target> grep -n -i -F -e '<a symbol or phrase of the item>' <pin>`
  (in single quotes: an item's text can hold a `$` or a backtick; choose a phrase with no
  apostrophe), and read each hit against the item (the same underlying change, section 5). Then
  read every tracked text file that gained lines
  between the main branch's commit at `<start>` and the pin, listed by
  `git -C <target> diff --stat=200 <that commit> <pin>` (changelogs, release notes, lessons stores
  and dated research records above all; nothing is listed when the pin was chosen at `<start>`): a
  line that describes an item, named or not, holds it, and older lines were in front of the old
  analysis too. Last, run section 3's patterns file (written now and kept for that search, fired
  first at its control) over the whole export, `grep -rIl -i -F -f <patterns file> <export>`, with
  the scan surface beside the hits (`find <export> -type f | wc -l`); a hit goes into
  `score-scope.md`, and recall is an upper figure, as for a hit in the installed plugins
  (section 2). The export is never edited to hide one: a file taken out changes what the two runs
  are compared against.

## 2. Blindness: the analysis run being scored

Two parties take part, and they are kept apart:

- **The scoring coordinator** knows the old analysis. Started as
  `prior-art-review <source> --score <reference list>`, it writes the reference list and the score's
  scope file, prepares the blind run's inputs and stops; it runs score mode after the run has closed.
- **The blind coordinator** runs the analysis (`prior-art-review --score`). It has not read the old
  report, the reference list or anything built from them, and it starts where none of them can
  reach it: a fresh session, or a sub-agent, whose working folder holds none of them and whose
  project memory and instruction files do not summarise the old analysis. A memory note that names
  the old analysis counts as reading it, so a host that loads a project's memory into every session
  started in its folder gets a working folder outside that project. A sub-agent inherits its parent
  session's working folder, instruction files and project memory, so a sub-agent qualifies only when
  the session that starts it was itself started in such a folder; prior-art-review's run protocol,
  Score, makes and checks that folder (the run home).
- **The engineer who answers the run's questions** answers only what each question asks, names no
  old finding, slug or path, and adds nothing unasked; `score.md` lists every question and the
  answer given. An engineer who cannot keep to that lets the questions take their defaults.

The rules:

1. **The score's scope file**, `score-scope.md`, is written by the scoring coordinator before the
   run, in a fresh `mktemp -d` folder outside every project, beside the reference list: the old
   analysis's slug and the slugs of the initiatives built from it, the old run folder's or the old
   report's path, the reference list's path, the old pins, the items section 1 left out of the list
   with the reason of each, every other input the old analysis read with the items that rest only on
   what the run will not get (section 1), and the work-in-flight items left out under rule 5. Both
   files, and `inputs.md` where section 1 asks for one, stay there until the run has closed.
2. Nothing in `score-scope.md` but the two old pins, and no reference id, appears in any brief or in
   the run's `scope.md` or `CHECKPOINT.md`; the pins are what the run sits at (rule 4). `scope.md`
   says only "score mode: blind; the withheld paths are known to the scoring coordinator". Every
   brief says to read only the source clone, the target export and the run folder.
3. The step of a first run that lists earlier runs on the same source is skipped.
4. Both sides sit at the old pins, for a like-for-like recall: the source at the old source pin, the
   target as a `git archive` export of the old target commit into a fresh `mktemp -d` folder (no new
   worktree), made by the scoring coordinator and handed over by path. The export holds no history:
   neither the blind run nor the judge (section 6) clones, fetches or opens a checkout of the
   target, or reads its remote (its pull requests, issues, releases, web pages or any other network
   call on it). Its history and its pages, before the pin or after it, can name what the old
   analysis proposed or what was built from it. Section 3 searches the transcripts for such a read;
   section 1 says how the old target pin is chosen, and which items leave the list before the
   export goes out.
5. **Work in flight is taken as of the old target pin's commit time**, never its date, and every
   time is compared in seconds since 1970, never as printed dates, whose formats and zones differ:
   the cut is `git -C <target> log -1 --format=%ct <old target pin>`. A ref is listed only when its
   commit time (`git -C <target> log -1 --format=%ct <ref>`) is below the cut, and an untracked spec
   or task file only when its birth time is (`stat -f %B <file>` on macOS, `stat -c %W <file>` on
   Linux; a file whose birth time cannot be read, or reads `0`, cannot be dated and is left out).
   Anything built from the old analysis, any path or ref that holds a slug of `score-scope.md`, is
   left out whatever its time. The scoring coordinator builds this list and hands it to the blind
   coordinator as the run's work-in-flight file; what it left out is named in `score-scope.md` only.
   Nothing about the same source made after that time is listed or read.
6. A second run against the target's current tip ("does it notice what exists now") is a different
   question; it is never scored against this reference list.

Where a rule could not hold (the blind coordinator had read the old report, a memory note named it),
`score.md` says which, and recall is reported as an upper figure, never as the run's recall.

**The installed kit is a limit of its own.** The blind session loads the host's installed kit, which
may already hold what the old analysis's suggestions built, and no folder choice keeps it out. The
scoring coordinator writes into `score-scope.md` the installed packs' versions and any hit of the
contamination patterns in the installed plugin folders (prior-art-review's run protocol, Score,
step 5). `score.md` carries both into its Limits row: a hit there makes recall an upper figure; with
none, the versions are named as a limit of the method, because a kit that already ships an item lets
the blind run find it by reading the target rather than the source.

**While another scored run of the same source is possible, every text of a fix built from a score
names the missed findings by class, never the job or the answer:** "two scored findings about a job
the source does for its users". That holds for the skill text of a pack, which the blind session
loads with the installed kit, and, where the fix lands in the target's repository, for its changelog,
its `.ai/` ledgers and its lessons, which the export holds once the target pin includes the fix's
commit. Check each text with a whole-word search for the scored jobs and answers, fired first at a
copy that still names them.

## 3. The contamination search (after the run closed, before matching)

Run it before anything of the run is deleted: it must read the run's `briefs/`, `scope.md` and
`CHECKPOINT.md`, because the briefs are where a leak starts. A run folder whose `briefs/` is gone
leaves their blindness unknown: write "blindness of briefs not checked" in `score.md` and report
recall as void.

Write the patterns, one per line, to a file in a fresh `mktemp -d` folder; no line may be empty,
because an empty pattern matches every line:

- every slug of `score-scope.md`, bare: an agent that read the old analysis cites it by a relative
  path, and every such path holds the slug;
- the old report's and the reference list's file names each with its parent folder
  (`<old slug>/report.md`), and each full path as it was given;
- the old run folder's path with a trailing `/`;
- every Ref id, and the id of every item section 1 left out of the list.

The control is a file in another fresh `mktemp -d` folder with one planted line per class, written
the way a leaking agent writes: a relative citation (`../.specs/<old slug>/report.md, S01`, with
the old analysis's own run root, `.specs/` or `.prior-art/`, and file), a bare
slug of an initiative built from the old analysis, and one Ref id. Run, from the new run's folder:

```bash
grep -n -i -F -f <patterns file> <control file>     # must print all three control lines
find . -type f \( -not -path './rescan/*' -o -path './rescan/plan-as-written.md' \) -not -name score.md | sort   # the scan surface
grep -rn -i -F -f <patterns file> --exclude-dir=rescan --exclude=score.md .
grep -n -i -F -f <patterns file> rescan/plan-as-written.md               # the blind run's own copy
```

The surface must list the run's `briefs/` files, `scope.md` and `CHECKPOINT.md`, and with them, where
the run kept it, `rescan/plan-as-written.md` (the surface command's `-o -path` clause lists it, the last
command searches it). It is the one file of `rescan/` the blind run wrote, and the new findings are
taken from it (section 4), so a leak there that plan-critic's fixes later removed from `plan.md` would
otherwise stand behind recall unseen. A run that kept no such copy skips the last command, says so in
`score.md`, and takes its list from `plan.md`, which the search before it covers. Whenever a side is
given another file to read, go through the two `--exclude` options again: a file they leave out, as they
do this copy, is read unsearched until a command of its own searches it. Where the host keeps
a transcript of the blind coordinator's session (a session log, a sub-agent's log), search it with the
same patterns file; a transcript that cannot be found is written in `score.md` as not searched.

**A read of the target's remote or checkout** breaks rule 4 of section 2 and need name no slug, so
search each transcript twice more. First for the target's checkouts, its worktrees among them
(`git -C <target> worktree list` names those): each one's full path, and its last two path parts
(`work/kit`), which a path written as `~/work/kit` or `$HOME/work/kit` still holds (for a checkout
directly in the home folder, `~/kit` and `$HOME/kit` instead). On Windows leave the drive letter out
of the full path and write each of these patterns three ways, with `/`, with `\` and with `\\`, the
last as a JSON log writes a backslash. A blind run is handed the export
only, so every line that names a checkout is one to read.
Then for the remote: write a second patterns file with its URL, with and without `.git`, and its
`<owner>/<repo>` name; a target with no remote skips this search, and `score.md` says so. Fire each
search at a control file first, holding four planted lines: a read tool's call on a file of the
checkout by its full path, and one by a path that starts with `~`, both of which the first search
must print; a `gh pr list --repo <owner>/<repo>`, which the second must print; and a `git clone` of
the source's URL, which neither may print.

Both searches look for the target's names alone, never for a name beside a list of commands, and you
sort the hits. A list of git and `gh` words beside the name dropped 8 of the 14 remote reads that held
the name in one piece, among them a web search, a browser's navigate, `git remote add` and a Python
`urlopen`; the name alone printed all 14. When you change either search, plant one line per kind of
tool: a control with one kind only had passed a form that printed 4 of 12 planted reads.

```bash
grep -n -i -F -e '<checkout path>' -e '<its last two parts>' <file>   # a pair per checkout
grep -n -i -F -f <remote patterns> <file>
```

Read every line they print from a transcript: a command or a tool call the run made against the
target is contamination, as below; text a file read or write carried (a `scope.md` Target row, a
`blind-start.md` row) is not. A read can also name neither: a tool that takes the owner and the
repository as two fields, a relative path from the checkout's parent, a fetch from a remote added
earlier. So list the tools the transcript names, and read the calls of each one that reaches the
network or changes folder. A transcript that cannot be found is written in `score.md` as not
searched, and the Blindness row says that these searches, too, did not run.

A hit is contamination: list each with its path and line in `score.md`, and report recall as void;
precision may still be judged. A search that could not run (grep's exit 2), a control line that
printed no hit, or a surface without those files means the run's blindness is unknown, which is void
as well.

## 4. The new findings list

`rescan/new.md` holds the new run's findings in the same unit as the reference list. A reference list
of suggestions (every analysis written by hand is one) takes the new plan's Suggestions table: `New`
is `N` and the suggestion's number, `Title` its line. A reference list of catalogue rows takes the new
catalogue's planning rows: `New` is the row id, `Title` its Practice cell. Never compare suggestions
with rows: one suggestion groups several rows, and the counts stop meaning anything. Take the
Suggestions table from `rescan/plan-as-written.md`, the plan as its writer left it, which the blind run
copies there before phase 7 (prior-art-review's run-protocol.md, the blind run, step 3); only when the
run kept no such copy take `plan.md`, and say in `score.md` that the plan-critic fixes and the owner's
answers may have changed its Suggestions table.

## 5. Matching

The matcher, an agent on the strong model, reads both lists whole, and for context the old analysis'
text of each reference item and each new finding's block in the file section 4 took the list from
(`rescan/plan-as-written.md`, else `plan.md`; its brief names that file), because the fixes after
phase 7 may have added, merged or renumbered suggestions in the other. It writes
`rescan/mapping.md`:

- **Same underlying change.** A new finding covers a reference item when building the one would
  deliver the substance of the other: the same mechanism, in the same place of the target, even
  when worded, sized or split differently. Same topic with a different change is no match; neither
  is a prerequisite of the other.
- **Many-to-one and one-to-many.** A new finding may cover several reference items (list them all),
  and several new findings may cover one item.
- **Every new finding once**, with `-` when it covers none.
- **Below the table, after a blank line**, one line per matched row: why it matches, at most 25
  words, so the owner can check the mapping in minutes. Write them as lines, never as a table: the
  scorer reads a line right after a table as one more row, and a reasons table invites a header
  close to the mapping's. A correction the owner makes is written into the file with the date.
- **After the reason lines, the missed items whose gap a new finding names.** For an item marked
  `yes` that no row covers, when a new finding names its gap (the same thing missing or wrong in the
  target, as both texts state it) but proposes another change, one line:
  `Same gap as <Ref>, another remedy in <New>: <why, at most 25 words>`. Several such findings share
  the item's line, separated by `, `; a finding that fits two items stands in both lines. The
  finding's own row does not change, whether it holds `-` or another item. An item that a row covers
  gets no line, because it is found; one marked `no` or `rejected` gets none either, because the
  lines are read beside the recall over `yes`. With no such item, the one line `Same gap: none`
  shows that the matcher looked. The matcher writes these lines with the table, before the judging
  sheet exists, and no verdict changes one. They hold no `|`, and the scorer reads none of them.

Synthetic calibration: "add a pre-commit check that blocks a plan id in shipped code" covers "guard
against plan ids leaking into published files" (same mechanism, same place); "write a checklist for
reviewers" does not cover "add a reviewer bot" (same topic, different change). "Count the plan ids in
the published files" does not cover that guard either: it names the same gap, with another remedy.

## 6. The judging sheet and the judge

**The sheet**, `rescan/sheet.md`:

```markdown
| Item | Claim | Evidence |
|---|---|---|
| J1 | <one line, copied as below, about as long as the others> | <citations at the pins> |
```

- The items are the new-only findings (mapping `-`) and one planted false finding, shuffled, then
  labelled `J1`, `J2` and so on in the shuffled order. With no new-only finding there is nothing to
  judge: score without `--judgments` and `--key`.
- One claim line each, with its citations in the catalogue's citation forms, in two halves copied
  from the finding and cut to about the length of the others, never reworded: what the source does
  (a suggestion block's Source mechanism, without its forces and grades, or a catalogue row's
  Practice and Source evidence cells, in the same file as its row of `new.md`, section 4), then the
  change the finding proposes (its Title in `new.md`; for a catalogue row, its Action cell and the
  gap its Reason names), which is not always to adopt the mechanism: it can be to measure first, or
  to adapt one part. Read each
  line against that text before the sheet goes out: a line written from memory can claim a mechanism
  or a change the run never named, and the judge then tests a claim nobody made. No prose, no tier,
  no cost, nothing that tells one run, one writer or the planted item from the rest.
- **The planted false finding** is written for this source by the scoring coordinator: it has the
  same two halves in the same form, a cut phrase among cut phrases, and cites a real file at the
  source pin, but that file does not do what the claim says.
  Prove it false by command at the pin (for example a search of the cited file that finds no trace
  of the mechanism) and keep the command and its output for `score.md`, before the sheet goes out.
- **The key**, `| Item | New |` with `CONTROL` for the planted item, is written to a fresh
  `mktemp -d` folder outside the working directory and stays out of the judge's reach. After the
  judgments are in, copy it to `rescan/key.md`, so the score can be run again, and list the
  temporary folder for deletion.

**Handing the sheet over.** Copy `sheet.md` alone into a fresh `mktemp -d` folder that holds nothing
else; the judge reads it there and writes `judgments.md` there, and the scoring coordinator copies
the judgments into `rescan/` afterwards. The judge's brief names that folder, the source clone and
the target export, and no path inside the run folder. A judge that could open `new.md` or `plan.md`
would find the planted finding by elimination: it is the one item with no counterpart there.

**The judge** is the owner, or an agent on a model other than the one that wrote the findings (the
new run's `CHECKPOINT.md` agents table names it), because a model favours text it wrote. It reads the
sheet, the source at its pin and the target at its pin, and never the reference list, the mapping,
the key, the old run or any run label. An agent judge starts where none of these, and not the run
folder, is in its working folder: a sub-agent inherits its parent session's working folder,
instruction files and project memory, so it may judge only when that session's folder holds none of
them; otherwise the judge is a fresh session started in the sheet's folder. It writes
`judgments.md`:

| Verdict | When |
|---|---|
| `valid` | the claim holds at the cited lines, and the change it proposes is worth having for the target and not already there |
| `invalid` | the claim is false at the pin, the target already has it, or it has no value for the target |
| `unsure` | the cited evidence does not settle it |

One line of reason per item goes below the table, after a blank line, as lines and not as a table
(section 5 says why): `<Item>: <reason>`, alone or as a list item; the scorer also takes the label
in emphasis or code marks (`**J1**:`) and a dash with a space on each side for the colon, and counts
only lines a reader sees (none in a fence or HTML comment it finds; limits: section 7). It checks
that every judged item has one, the planted item among them, and voids precision without
(`precision: not computed (missing reasons)`, exit 2): send the file back to the judge for them. It
cannot check what a reason says, so before scoring read the reason line for the planted item:
unless it names the mechanism missing at the cited file, the judge did not test the claim, and
`score.md` reports precision void with that reason, whatever the scorer printed. Before scoring,
too, run section 3's searches on the judge's transcript, where the host keeps one: its patterns file
with the new run's slug, the run folder's path, and the key folder's path and last part added (a path
alone misses a read written with `~` or as a relative path), the checkouts, and the remote. First
plant one read of each added term in the control, and every one must print: the blind run's patterns
alone printed 0 of 3 planted reads of the judge's secrets, which the score would have recorded as
searched with 0 hits; with the two folders added they printed 3 of 3. Before you reuse a search on
any other party, write down what that party must not see, and add it.
Contamination in the judge's transcript voids precision and the bound, not recall, and the Judge row
says for each search how many lines it printed and how many of them are contamination, or why it did
not run.

**A failed control** (the planted finding judged `valid` or `unsure`) voids that judge's precision.
The second round is a new shuffle, new labels and a new planted finding, in `sheet-2.md`, `key-2.md`
and `judgments-2.md`; the first round's files and its scorer output stay. The second judge is the
owner, or one more agent only with the engineer's word and its token estimate, recorded in the agents
table: score mode's two agents are the matcher and the first judge.

## 7. The scorer

`scripts/score_rescan.py`, run from the skill's own folder with every path absolute (`<new run
folder>` is the new run's absolute folder):

```bash
(cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: rescan-compare$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/score_rescan.py" \
  --reference "<new run folder>/rescan/reference.md" --new "<new run folder>/rescan/new.md" \
  --mapping "<new run folder>/rescan/mapping.md" \
  --judgments "<new run folder>/rescan/judgments.md" --key "<new run folder>/rescan/key.md")
```

It uses the Python standard library only and starts no program. `--judgments` and `--key` go
together or not at all. The line moves into the skill's folder and runs the scorer in Python's
isolated mode (`-I -S`), with only the search path and the home folder passed on
(`env -i PATH="$PATH" HOME="$HOME"`). This file read by path leaves `${CLAUDE_SKILL_DIR}` as written:
put the skill's installed folder in its place; left empty, `cd "/"` lands where no `SKILL.md` is and
the name check stops the line before uv runs, even in a folder that holds a `SKILL.md` of this
name. Where uv is absent, run the same line with `python3 -B -E -I -S` (3.11 or later) in place of
`uv tool run --python "~=3.11" python -B -E -I -S`. A path given relative would name a file in the skill's
folder, so the scorer prints `cannot measure`, reads nothing and exits 2 (the exit-2 list below).
The optional `rescan/inputs.md` is no argument: the scorer reads it when the reference list's folder
holds it, and otherwise prints nothing about it.

- **Recall** over the items marked `yes`, then over those marked `yes` or `no`, each `m of n` with
  the missed ids; an item counts as found when any mapping row lists it.
- **Recall over the reachable `yes` items**, only with an `inputs.md` (section 1), on the line below
  the headline: `recall over reachable yes: 3 of 4 (left out: S04, S06; found anyway, not counted
  here: S04)`. Read the two together: the headline says how much of the confirmed work came back,
  this one how much of what the run had the inputs for. A prediction about recall names which of the
  two decides it. The file alone sets which items it counts,
  so an item listed there that the run found all the same is in neither of its numbers: the line
  names it, and the headline, here 4 of 6, counts it. Then read what that finding cites and say so in
  `score.md`: the item did not rest only on that input, or the run read something it was not given:
  look in its transcripts for the call that read it. If the run did read a listed input, that way or
  because the engineer allowed it, every item that rests on it was in reach: say in `score.md` that
  this line does not hold. Otherwise a listed item the run missed is no miss of the pack: only a run
  that is given that input can find it, so do not look for the item in the new run's catalogue.
- **Rejected items matched**, `m of n` with their ids, outside every recall figure.
- **New findings**: all, matched, new-only, judged, unjudged. A new-only finding without a verdict
  is unjudged and never counted false. When the key gives it an item and the scorer read no
  judgments row for that item, a line after the bound names both,
  `key items with no judgments row read: J2 (N5)`. It is no problem and moves no figure, but
  precision then rests on fewer findings than the sheet asked about. Read the problem and
  cannot-measure lines first: one may name the cause (a third cell, a mistyped item), and a failed
  control needs a second round (section 6), not this judge. Then, if the judge wrote the row, repair
  it or move it into the table; if not, send the file back to the judge, once, for every sheet item
  short of its row or its reason line, by label alone, the planted one too (this line leaves it out;
  `control: not judged` shows it has no row). Still short of a reason line, precision is void,
  whatever the scorer prints. Then score again. With both files read, an unjudged finding that
  neither this line nor a problem accounts for has no item in the key that the scorer read.
- **Precision** over the judged new-only findings, `valid of valid+invalid`, with the `unsure` count
  beside it; `not computed (0 new findings)` when the new findings list is empty, which may be a run
  that found nothing or a `new.md` never filled, so an empty list is a cannot-measure line too (exit
  2): fill it from the plan's Suggestions table, or say in `score.md` that the run found nothing;
  `not computed (missing reasons)` when a judged item has no reason line (section 6).
- **The control**: `refuted` when every `CONTROL` item is judged `invalid`.
- **The two-run bound**, `n1 x n2 / m` as a fraction and rounded half up, where n1 is the
  reference items marked `yes` or `no`, m those matched, and n2 is m plus the new-only findings
  judged `valid`. It is the Lincoln-Petersen estimate of the whole pool from two independent runs.
  Not computable with no judgments, a void precision or m of 0; not computed while any new-only
  finding is unjudged or judged `unsure`, because either would weigh as an invalid one: it prints
  `not computed (<n> unjudged)`, or `not computed (<n> unjudged, <u> unsure)`. The two counts are
  disjoint: `<n>` is the new-findings line's unjudged count (no verdict at all), `<u>` the findings
  judged `unsure`.

Reading it: two runs of one method share blind spots, and capture-recapture with few inspectors
tends to come out low, so read the bound as a floor, never a ceiling. n1 counts the old run's items
whether or not anyone judged them, while n2 counts only new findings a judge called `valid`.

**Strict reading**, the pack's shared text, which practice-fit's checker follows too. A guard never
fails open. `\n`, `\r\n` and a lone `\r` each end a line; nothing else does (a U+2028 or U+0085
stays inside its line). Fenced code follows CommonMark: three or more backticks or tildes, after at
most three spaces, open a fence (a backtick opener's info string holds no backtick), and a line of
the same character, at least as long and holding nothing else, closes it; nothing in a fence is
read. The reading tracks no list item, so it takes a fence's container as practice-fit's checker
does: a fence ends at a line indented less than its opener (the list item holding it ended) or
behind fewer quote markers, a closing line stands left of the opener or at most three columns past
it, and a fence-like line in an HTML block (CommonMark 4.6, from its start to its end condition)
opens none.
An HTML comment runs from a line opening with `<!--` to the first line holding `-->`, counted from
the opener's own `--` (so `<!-->` and `<!--->` close on their line), and renders as nothing; what
follows `-->` on its line is no part of it. In an indented block a `<!--` first on its line, at most
three columns past the block's least indentation and outside a fence or an HTML block, opens one
too, as practice-fit's checker reads it: inside a list item a renderer opens it there, and it runs
to its `-->` past the item's less indented lines, so a table in it is never read as the file's. A
line indented four or more columns (spaces and tabs only) opens an indented block after a blank
line, a heading, a thematic break, a closed fence or comment, or four columns past the first line of
the table it follows (it ends that table); never after paragraph text; the block runs while lines
stay indented or blank. At the margin it is code,
inside a list item the item's content, where a renderer shows a table, so it is never skipped: an
indented block, a block quote and an HTML comment are read as nested lines. A fence inside counts
only at most three columns past the region's least indentation (a list item's content starts at or
before it) or past the line's last quote marker, and never in an HTML block; it ends with its
container as above, and one still open where the region ends leaves the lines read inside it judged.
A table is a header line, a separator line, and the lines below them whose first visible character
is `|`, at the margin; only a space and a tab indent a line, so a `|` behind anything else (a
format character, a mark, a control, a no-break, ideographic or other Unicode space) is read as a
table line and reported. Inside a cell `\|` is a literal pipe.

**The backstop.** The container rules guess what the file does not state, and a wrong guess can end
a fence that a renderer keeps open, after which the renderer's closing line opens a fence for the
reading and hides the next table. So after the reading, every line holding two or more unescaped
`|` must be a line of a table the reading saw (the file's, another at the margin, with or without
leading pipes), of a run nested in a region, or of a line already reported, or stand inside a
closed fenced block at the margin, read with no container or HTML rule at all (only a closing line
after at most three spaces ends it). Any other line is a problem naming its line. It accepts these
false alarms, each a line of two `|` or more: a fenced example inside a list item or a block quote;
table pipes in prose or a code span; a quote marker behind a no-break space. Put an example in a
fenced block at the margin. These shapes are known limits, not false alarms: the reading and the
backstop both miss them, and no problem is printed. A fence opened on a list item's marker line
(`1. ```text`) is seen by neither, so a row of the item after the fence's closer can be hidden
from both and is not read. A fence set one to three columns in, outside a list item, is ended by
the reading at the next line indented less than it, as the checker ends it, where a renderer
keeps it open: a table inside it is read as data, and the backstop does not report it, because
the reading placed it. A two-column table with no `|` at its line ends holds one `|` a line: in a
block quote, or in a list item four or more columns in below a blank line, it is neither read nor
reported. A draft that is the file's only table can be read as data, though a renderer shows no
table, inside an HTML block other than a comment (`<details>` with no blank line above the table),
or in a fence with no blank line between it and a line above that is only a tag (`<br>`). The scorer
can miss a fence or a comment opened four or more columns in or on a list item's marker line, and a
comment opened after text on its line: a reason line in any of them counts, and in the first two
places a draft can be read as data. Keep a fence unindented, off a list item's marker line and below
a blank line, and a table, a draft of one or a reason line out of every shape named here.

Problems, exit 1, each printed as `<file>:<line>: <message>`, with the figures above them marked
`figures provisional: <n> problems below`: an id that the file it points into does not hold (a
mapping's New or Ref, a key's New, a judgment's Item, a Ref of `inputs.md`); in `inputs.md` also an
item not marked `yes`, an Input that is empty or `-` (a word such as `none`, another dash, `&nbsp;`,
`<br>` or an HTML comment is not caught: read the cells), and a table with no row (a faulty row
leaves its item among the reachable ones, but of a repeated id the first row with two cells counts);
a duplicate or empty id; a `Confirmed` or
`Verdict` value outside its vocabulary; a new finding missing from the mapping; an empty Ref cell,
`-` among ids, or one id twice in a Ref list; a row whose cell count differs from its header; an id
that holds a comma or is a reserved mark; a key item that names a finding the mapping matches to a
reference item; one finding on two sheet items; a second `CONTROL` row. And each breach of the
strict reading, never dropped:

- a line outside code that starts with `|` and is in no table;
- a line whose `|` stands behind anything but spaces and tabs: a format character (U+200B, U+FEFF,
  which a concatenated file can carry), a mark with no base (U+034F, a variation selector), a
  control, an unassigned code point, a Hangul filler, the braille blank U+2800, or a space a renderer
  does not count as indentation (U+00A0, U+3000, U+2028); the row is still read;
- a line whose first visible character only looks like `|` (U+FF5C, U+00A6, U+2758, a box-drawing
  vertical such as U+2502, and the like);
- each line right after a table that a renderer reads as one more row: anything up to the next blank
  line, line that opens an indented block, or block start, whether it holds a `|` without starting
  with one, is a `|` row cut off by such a line, or is text. The block starts, after at most three
  spaces, are practice-fit's checker's: `#` to `######` then a space or the line's end; `>`; `-`,
  `+` or `*`, or one to nine digits and `.` or `)`, then a space or the line's end; a fence opener;
  a thematic break; and an HTML block as CommonMark 4.6 starts one. So `-x | y |` or `#tag | y |`
  is one more row;
- a separator line with another number of cells than its header;
- a second table with the file's header (the first is read), with a separator line or without;
- a table whose header holds more than half of the file's header columns, in any order, compared
  without HTML tags (entities decoded), link targets, invisible characters, markup, punctuation,
  case or spacing, a column counting as held when its words equal, hold or are part of the
  expected column's (`**Ref**`, `<b>Ref</b>`, `Ref.`, `Ref id`, `| Ref | Confirmed | Title |`,
  `| Ref | Title |`); one that holds half or fewer, such as a reasons table `| New | Why |` beside
  `| New | Ref |`, is a table of its own and ignored;
- a table written without leading pipes, which GitHub renders, under the file's header or one
  that holds more than half of its columns; when only its separator line lacks the `|`, that line
  is named;
- in an indented block, a block quote or an HTML comment: a table whose header is the file's or
  holds more than half of its columns (a nested table with a header of its own is left alone), named
  at its header line; and, with no separator line, each `|` line with as many cells as the file's
  header, which could be one of its rows. A row on a comment's closing line counts its cells up to
  `-->`. A fenced example inside is no nested table, but its lines meet the backstop;
- each line the backstop finds: two or more unescaped `|` outside every table and nested run the
  reading saw, every reported line, and every closed fenced block at the margin.

One cause is reported once: a key item whose finding the mapping already faulted adds no second
problem.

An unknown Ref id in the mapping or in `inputs.md` can be a row the reference table lost: look for a
problem in `reference.md` first; if it has none, the id is mistyped, and is corrected from the
reference list (for `inputs.md`, from `score-scope.md`, as section 1 says). Never remove a mapping
entry to make the scorer pass.

Cannot measure, exit 2, which takes precedence: a path argument given relative (each is named,
nothing is read, no figure is printed); an input that is missing, a folder, a symlink loop,
a name too long, unreadable or not UTF-8, or with a fence or an HTML comment never closed, or that
holds no table with its header at the margin (the line names every table seen, with its line, says
which one is close or written without leading pipes, and where a nested one sits); the file's
first line with its header having no separator line under it (a later one is a second table);
no reference item marked `yes` (the headline), or none
marked `yes` or `no` (including an empty list); every item marked `yes` listed in `inputs.md` (the
reachable figure alone); a new findings list with no row; judgments with no
`CONTROL` row in the key; the
control judged `valid` or `unsure`, or left unjudged; a judged item with no reason line; judgments
given and no new-only finding judged `valid` or `invalid`; an error the scorer did not foresee
(`cannot measure: the scorer stopped on ...`, never a traceback); an interpreter older than 3.11
(`stopped: Python 3.11 or later is needed`, nothing read or printed: install Python 3.11 or later,
then run the line again; if the same stop prints again, put `<that Python's path> -B -E -I -S` in
place of `python3 -B -E -I -S`). The figures that can still be
computed are printed: an unreadable judgments or key file voids precision and the bound and leaves
recall standing; an `inputs.md` that is there and unreadable voids the reachable figure alone; an
unreadable reference, new or mapping file leaves the problems not checked.

Every printed line writes a character a reader does not see, but the space, as a backslash-u
escape (`E\u200b1`), so an id holding one never reads as the id it imitates.

Where it differs from the shared text, on purpose: it also reports a table written without leading
pipes and a line whose first character only looks like `|`; it reports every line after a table up
to a blank line or block start, not the first only; it sets a link's target aside in a header; it
reads one table a file, so no table is exempt from the comparison; and it runs the backstop, which
practice-fit's checker did not run when this was written, because the container rules alone let a
table pass behind a fence a renderer closes elsewhere.

## 8. The `score.md` format

````markdown
# Score: <slug>

| Field | Value |
|---|---|
| Reference | <old run folder or report>: <n> items (yes <n>, no <n>, rejected <n>); left out: <each item section 1 leaves out, with its reason (a target not read, or held at the old target pin), or none> |
| New run | <run folder>; source pin <pin>; target pin <pin> |
| Blind coordinator | <a fresh session or a sub-agent, its working folder outside the project; or which rule could not hold> |
| Questions | <each question the run asked and the answer given, or the defaults taken; or none> |
| Blindness | contamination search: <n> hits in <n> files of <n> scanned (briefs, scope.md, CHECKPOINT.md and rescan/plan-as-written.md among them, or "no plan-as-written copy kept"); control: <3 of 3 lines hit>; transcript: <for the patterns, the checkouts and the remote each, the lines printed and how many of them are contamination; or which did not run, and why> |
| Limits | installed kit: <packs and versions from score-scope.md>; <hits in the installed plugin folders or the target export, so recall is an upper figure; or none>; old target pin: <recorded by the old analysis, or chosen at <the start used and the record it comes from> (section 1)>; inputs.md: <none; or its last change and the run's start, and any row repaired in the copy; or kept out, and why> |
| Matcher | <model, or the owner> |
| Judge | <model, or the owner>; planted finding proven false by `<command>`; its reason line names the missing mechanism: <yes or no>; transcript: <for the patterns, the checkouts and the remote each, the lines printed and how many of them are contamination; or which did not run, and why> |
| Scorer exit | <0, 1 or 2> |
| Metric check | `/lemmi-ai-kit-operations:metric-validity-check`: <not run, so these figures decide nothing yet; or its verdict> |

## Figures

```text
<the scorer's standard output, verbatim>
```

## Reading them

- <recall: valid, an upper figure, or void with the hits listed>
- Same gap, another remedy: <the count from the command below this format, and each such missed item with its finding, then "these items stay missed"; or none; or not looked for; or void with recall>. Never add this count to recall.
- <recall over reachable yes, beside the headline: each item found anyway, and how the run reached it; or does not hold: the run read <input>; or no inputs.md; or void with recall>
- <rejected items matched: proposed again with the same evidence, or with a new reason>
- <unjudged new-only findings: how many, and why they were not judged>
- <the bound: rough and likely low, beside the counts it came from>
````

**The same-gap count** is the number of missed items whose gap a new finding names with another
remedy, one line each in the mapping (section 5):

```bash
grep -c '^Same gap as ' "<new run folder>/rescan/mapping.md"
```

Before you take it, read every line that holds `Same gap` against the `missed` list of the
`recall over yes` line: take out a line whose item is not in it, give each item one line of its own,
starting at the margin with "Same gap as " and no mark before it, and write `Same gap: none` if you
took out the last one. Where the matcher looked, an item that a later correction of the mapping or
of a `Confirmed` mark made a miss gets its line now, if a new finding names its gap, and that line
replaces a `Same gap: none`. A 0 comes with exit 1, and means none only when the file holds
`Same gap: none`; with neither, write "not looked for": a miss then says nothing about its gap. For
an item with a line, compare the two changes. For any other item of that list, but for one that
`rescan/inputs.md` lists and the run could not reach (section 7), once the matcher looked, no new
finding names the gap: look in the new run's `catalogue.md` for the row that judged it away, or for
no row at all. Search its Kit evidence column too, not only the Practice text: the row nearest to an old
item may name the item's job only there.

## 9. Three worked examples (synthetic)

A source, "example-tool", was analysed by hand at commit `a1b2c3d`; the target at `0f1e2d3`. Its
report made 10 suggestions; the owner's records mark 6 `yes` (S01 to S06), 3 `no` (S07 to S09), 1
`rejected` (S10). A new run at the same pins, blind, made 9 suggestions. The ids are shortened here;
in the files they read `example-tool-lessons#S01` and so on.

**Simple: recall over what the owner confirmed.** The matcher maps N1 to S01, N2 and N6 both to S02,
N3 to "S03, S04", N4 to S07 (a `no`), N5 to S10 (the rejected one), and N7 to N9 to `-`. The scorer
prints `recall over yes: 4 of 6 (missed: S05, S06)`, `recall over yes and no: 5 of 9 (missed: S05,
S06, S08, S09)` and `rejected items matched: 1 of 1 (S10)`. The headline is 4 of 6; the rejected
match is read for whether the new run gave a new reason.

**Typical: blind precision with a planted finding.** The sheet holds N7, N8, N9 and one planted
claim that a cited hook "retries a failed push three times", where a search of that file at the pin
shows no retry. Another model judges: two `valid`, one `invalid`, the planted one `invalid`, its
reason line saying the hook holds no retry loop. The scorer prints `precision over judged new-only:
2 of 3 (valid of valid+invalid); unsure: 0` and `control: refuted (judged invalid)`. Had the planted
claim come back `valid`, it would print that precision cannot be measured, and exit 2.

**Complex: the two-run bound.** n1 = 9 (items marked `yes` or `no`), m = 5 matched, n2 = 5 + 2 valid
new-only = 7. The scorer prints `two-run bound (rough): n1 x n2 / m = 9 x 7 / 5 = 63/5, about 13`: the
two runs together suggest a pool of at least about 13 changes worth making, of which they found 11
between them (n1 + n2 - m). Two runs are too few for this to be accurate, and two runs of one method
tend to give a low figure, so `score.md` sets it beside the counts and never reports it alone. Had
N9 been left off the sheet, the scorer would print `two-run bound (rough): not computed (1
unjudged)`.
